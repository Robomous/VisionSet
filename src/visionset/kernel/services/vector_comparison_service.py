# usage: from visionset.kernel.services import VectorComparisonService
"""Compare every current vector of a scope once and keep which pairs are near, as a derived result.

One entry per set of vectors, named by the members, their embedding keys and the vectors' own
content, so a trunk and a release holding the same vectors share it, and a vector added, dropped
or replaced is simply not found. Pairs are kept rather than groups: ``diversity`` and
``split_leakage`` group whichever of the vectors their filters and folds leave.

Reading never writes: :meth:`VectorComparisonService.kept` and
:meth:`~VectorComparisonService.status` answer from what is there. Only
:meth:`~VectorComparisonService.compare` keeps anything, once, at the end.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from pydantic import JsonValue

from visionset.kernel.adapters.exact_block_comparer import ExactBlockComparer
from visionset.kernel.domain import (
    LIVE_JOB_STATES,
    VECTOR_COMPARISON_JOB_TYPE,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    BackgroundJob,
    DerivedResultKey,
    EmbeddingModel,
    PublishOutcome,
    StoredEmbedding,
    VectorComparisonRun,
    VectorComparisonStatus,
)
from visionset.kernel.domain.analytics import (
    ANALYTICS_MAX_BACKGROUND_VECTORS,
    ANALYTICS_NEAR_DUPLICATE_COSINE,
)
from visionset.kernel.domain.near_pairs import NearPairs
from visionset.kernel.errors import EmbeddingInvalid, VectorComparisonSuperseded, WorkspaceBusy
from visionset.kernel.ports import VectorBlockComparer
from visionset.kernel.services._analytics_similarity import NEAR_DUPLICATE_VERSION, Judged, judge
from visionset.kernel.services._near_pairs import find_near_pairs
from visionset.kernel.services._scope_evidence import refuse_reserved
from visionset.kernel.services.dataset_service import DatasetService, assets_of
from visionset.kernel.services.embedding_service import read_stored
from visionset.kernel.services.release_service import ReleaseService
from visionset.kernel.services.workspace_service import WorkspaceService

SCOPE_KEY: Final = "scope"
MODEL_KEY: Final = "model"
REVISION_KEY: Final = "revision"

_ALGORITHM: Final = "near_duplicate_pairs"


@dataclass(frozen=True)
class HeldVectors:
    """The descriptors of the vectors a workspace's assets hold."""

    workspace: WorkspaceService

    def held(self, asset_ids: Sequence[UUID]) -> dict[UUID, list[StoredEmbedding]]:
        with self.workspace.unit_of_work() as uow:
            return uow.embeddings.for_assets(asset_ids)


class _Stopped(Exception):
    """The run was asked to stop while its vectors were listed again."""


@dataclass(frozen=True)
class _StoppableVectors(HeldVectors):
    should_stop: Callable[[], bool]

    def held(self, asset_ids: Sequence[UUID]) -> dict[UUID, list[StoredEmbedding]]:
        if self.should_stop():
            raise _Stopped
        return super().held(asset_ids)


@dataclass(frozen=True)
class _Content:
    asset_id: UUID
    content_hash: str


@dataclass(frozen=True)
class _Vectors:
    project_id: UUID
    judged: Judged

    @property
    def revision(self) -> str:
        return self.judged.revision


class VectorComparisonService:
    """Kept vector comparisons of one workspace: read them, make them, and queue making them."""

    def __init__(
        self, workspace: WorkspaceService, *, comparer: VectorBlockComparer | None = None
    ) -> None:
        self._workspace = workspace
        self._comparer = comparer or ExactBlockComparer()
        self._datasets = DatasetService(workspace)
        self._releases = ReleaseService(workspace)

    def kept(self, project_id: UUID, judged: Judged, model: EmbeddingModel) -> NearPairs | None:
        """The kept comparison of exactly these current vectors, or ``None``. Writes nothing."""
        payload = self._workspace.derived_results.get(self._key(project_id, judged, model))
        found = None if payload is None else NearPairs.from_bytes(payload)
        if found is None or set(found.asset_ids) != judged.current.keys():
            return None
        return found

    def status(self, scope: AnalyticsScopeRef, model: EmbeddingModel) -> VectorComparisonStatus:
        """How many vectors the scope has now, and whether their comparison is kept. Reads only.

        Raises:
            AnalyticsScopeUnsupported: the scope kind is ``view``.
            DatasetNotFound: no such dataset in this workspace.
            ReleaseNotFound: no such release in this workspace.
            WorkspaceCorrupt: a member names an asset that is not stored, or a manifest is
                unreadable.
        """
        found = self._vectors(scope, model)
        named = _payload(scope, model)
        jobs = self._workspace.job_queue.list(types={VECTOR_COMPARISON_JOB_TYPE})
        return VectorComparisonStatus(
            scope=scope,
            model=model,
            revision=found.revision,
            vectors=len(found.judged.current),
            stale=found.judged.stale,
            missing=found.judged.missing,
            max_vectors=ANALYTICS_MAX_BACKGROUND_VECTORS,
            compared=self.kept(found.project_id, found.judged, model) is not None,
            job=next((one for one in jobs if named.items() <= one.payload.items()), None),
        )

    def launch(self, scope: AnalyticsScopeRef, model: EmbeddingModel) -> BackgroundJob:
        """Queue a comparison of the scope's vectors as they are now, or answer the live one.

        One live comparison per scope, model and revision: the look and the insert hold the
        workspace's write lock, so two callers get one row. One that was asked to stop does not
        count, and neither does one for other vectors, which stops by itself.

        Raises:
            AnalyticsScopeUnsupported: the scope kind is ``view``.
            DatasetNotFound: no such dataset in this workspace.
            EmbeddingInvalid: more current vectors than ``ANALYTICS_MAX_BACKGROUND_VECTORS``.
            ReleaseNotFound: no such release in this workspace.
            WorkspaceCorrupt: a member names an asset that is not stored, or a manifest is
                unreadable.
        """
        found = self._vectors(scope, model)
        _require_comparable(found.judged)
        payload = {**_payload(scope, model), REVISION_KEY: found.revision}
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            for job in uow.jobs.list():
                if (
                    job.type == VECTOR_COMPARISON_JOB_TYPE
                    and job.state in LIVE_JOB_STATES
                    and not job.cancel_requested
                    and job.payload == payload
                ):
                    return job
            return uow.jobs.add(
                BackgroundJob(type=VECTOR_COMPARISON_JOB_TYPE, payload=payload, idempotent=True)
            )

    def compare(
        self,
        scope: AnalyticsScopeRef,
        model: EmbeddingModel,
        *,
        revision: str | None = None,
        on_progress: Callable[[int, int], None] | None = None,
        should_stop: Callable[[], bool] = lambda: False,
        still_held: Callable[[], bool] = lambda: True,
    ) -> VectorComparisonRun:
        """Compare every two current vectors of the scope and keep which are near-duplicates.

        Vectors already compared are not compared again. The comparison is kept once, at the end,
        after the scope's vectors and ``still_held`` are read again; a run that is stopped, fails
        or is killed keeps nothing, and running again gives the same bytes. ``should_stop`` is
        asked between vectors read, between blocks compared and, until the comparison is stored,
        while the scope's vectors are listed again. ``on_progress`` is told how many
        pairs are compared and how many there are.

        Raises:
            AnalyticsScopeUnsupported: the scope kind is ``view``.
            DatasetNotFound: no such dataset in this workspace.
            EmbeddingInvalid: more current vectors than ``ANALYTICS_MAX_BACKGROUND_VECTORS``,
                decided before any is read.
            ReleaseNotFound: no such release in this workspace.
            VectorComparisonSuperseded: the scope's vectors are not those of ``revision``, or
                changed during the run, or ``still_held`` said no.
            WorkspaceBusy: the comparison could not be stored, twice in a row.
            WorkspaceCorrupt: a member names an asset that is not stored, a manifest is
                unreadable, or a vector's blob is gone or does not match its descriptor.
        """
        found = self._vectors(scope, model)
        if revision is not None and revision != found.revision:
            raise _superseded(scope)
        _require_comparable(found.judged)
        done = 0

        def report(pairs: int, total: int) -> None:
            nonlocal done
            done = pairs
            if on_progress is not None:
                on_progress(pairs, total)

        def run(*, reused: bool = False, stopped: bool = False) -> VectorComparisonRun:
            return VectorComparisonRun(
                scope=scope,
                revision=found.revision,
                vectors=len(found.judged.current),
                stale=found.judged.stale,
                missing=found.judged.missing,
                pairs=done,
                reused=reused,
                stopped_early=stopped,
            )

        kept = self.kept(found.project_id, found.judged, model)
        if kept is not None:
            report(kept.compared, kept.compared)
            return run(reused=True)
        pairs = find_near_pairs(
            self._read(found.judged),
            ANALYTICS_NEAR_DUPLICATE_COSINE,
            self._comparer,
            on_progress=report,
            should_stop=should_stop,
        )
        if pairs is None or should_stop():
            return run(stopped=True)

        def current() -> bool:
            held = self._vectors(scope, model, _StoppableVectors(self._workspace, should_stop))
            if should_stop():
                raise _Stopped
            return still_held() and held.revision == found.revision

        try:
            self._keep(
                scope,
                self._key(found.project_id, found.judged, model),
                pairs.to_bytes(),
                current,
            )
        except _Stopped:
            return run(stopped=True)
        return run()

    def _keep(
        self,
        scope: AnalyticsScopeRef,
        key: DerivedResultKey,
        payload: bytes,
        current: Callable[[], bool],
    ) -> None:
        store = self._workspace.derived_results
        outcome = store.publish(key, payload, still_current=current)
        if outcome is PublishOutcome.UNAVAILABLE:
            outcome = store.publish(key, payload, still_current=current)
        if outcome is PublishOutcome.SUPERSEDED:
            raise _superseded(scope)
        if outcome is not PublishOutcome.STORED:
            raise WorkspaceBusy(
                f"the vector comparison could not be stored ({outcome}); check the free space in "
                "the workspace folder and start the comparison again"
            )

    def _read(self, judged: Judged) -> Iterator[tuple[UUID, Sequence[float]]]:
        blobs = self._workspace.blob_store
        for asset_id, descriptor in sorted(judged.current.items()):
            yield asset_id, read_stored(blobs, descriptor).values

    def _vectors(
        self, scope: AnalyticsScopeRef, model: EmbeddingModel, source: HeldVectors | None = None
    ) -> _Vectors:
        refuse_reserved(scope.kind)
        if scope.kind is AnalyticsScopeKind.DATASET:
            with self._workspace.unit_of_work() as uow:
                dataset = self._datasets.require_dataset(uow, scope.id)
                members = [_Content(one.id, one.content_hash) for one in assets_of(uow, dataset)]
        else:
            release = self._releases.get(scope.id)
            dataset = self._datasets.get(release.dataset_id)
            members = [
                _Content(one.asset_id, one.content_hash)
                for one in self._releases.manifest(release.id).assets
            ]
        return _Vectors(
            dataset.project_id, judge(source or HeldVectors(self._workspace), members, model)
        )

    def _key(self, project_id: UUID, judged: Judged, model: EmbeddingModel) -> DerivedResultKey:
        revision = judged.revision
        return DerivedResultKey(
            workspace_id=self._workspace.workspace.id,
            project_id=project_id,
            subject_kind="vector_set",
            subject_id=revision,
            revisions={"vectors": revision},  # type: ignore[arg-type]
            params_hash=hashlib.sha256(
                _canonical({"min_cosine": ANALYTICS_NEAR_DUPLICATE_COSINE}).encode("utf-8")
            ).hexdigest(),
            algorithm=_ALGORITHM,
            algorithm_version=NEAR_DUPLICATE_VERSION,
            model=_canonical(model.model_dump(mode="json")),
        )


def _payload(scope: AnalyticsScopeRef, model: EmbeddingModel) -> dict[str, JsonValue]:
    return {SCOPE_KEY: scope.model_dump(mode="json"), MODEL_KEY: model.model_dump(mode="json")}


def _canonical(document: dict[str, JsonValue]) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":"))


def _require_comparable(judged: Judged) -> None:
    if len(judged.current) > ANALYTICS_MAX_BACKGROUND_VECTORS:
        raise EmbeddingInvalid(
            f"{len(judged.current)} current vectors exceed the "
            f"{ANALYTICS_MAX_BACKGROUND_VECTORS} one comparison takes, so none was read; compare a "
            "smaller dataset or release"
        )


def _superseded(scope: AnalyticsScopeRef) -> VectorComparisonSuperseded:
    return VectorComparisonSuperseded(
        f"{scope.kind} {scope.id} no longer holds the vectors this comparison was started for, or "
        "its job was settled; nothing was kept, so start it again"
    )
