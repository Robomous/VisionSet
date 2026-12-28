# usage: from visionset.kernel.services import ImageMeasurementService
"""Measure a dataset's images once and keep the measurements, in the workspace's derived results.

One entry per image content, named by the content, the meter's settings and the version of the
measurement, so a changed image, decoder or rule is simply not found and is measured again.
Thresholds are applied to a measurement later and are not part of its identity.

Reading never writes: :meth:`ImageMeasurementService.kept` and
:meth:`~ImageMeasurementService.status` answer from what is there. Only
:meth:`~ImageMeasurementService.measure` keeps anything: a measurement, or that the content has an
unsupported bit depth, which is as much a fact about it. An image that did not decode is tried
again by every pass, because its file may be put right.
"""

from __future__ import annotations

import hashlib
import io
import json
import random
import time
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from pydantic import ValidationError

from visionset.kernel.adapters.pillow_image_signal_meter import PillowImageSignalMeter
from visionset.kernel.domain import (
    IMAGE_MEASUREMENT_JOB_TYPE,
    IMAGE_SIGNALS_VERSION,
    LIVE_JOB_STATES,
    SIGNAL_EDGE,
    BackgroundJob,
    DerivedResultKey,
    ImageMeasurement,
    ImageMeasurementRun,
    ImageMeasurementStatus,
    PublishOutcome,
    UnmeasuredCounts,
    UnmeasuredReason,
)
from visionset.kernel.errors import ImageMeasurementSuperseded, MediaError, WorkspaceBusy
from visionset.kernel.ports import ImageSignalMeter
from visionset.kernel.services.dataset_service import DatasetService, assets_of
from visionset.kernel.services.workspace_service import WorkspaceService

DATASET_KEY: Final = "dataset_id"
REVISION_KEY: Final = "revision"

#: A pass keeps what it measured after this many images, or after this many seconds. Each time it
#: reads the dataset's images again, so the first is high enough for the second to decide.
CHECKPOINT_IMAGES: Final = 512
CHECKPOINT_SECONDS: Final = 5.0

_ALGORITHM: Final = "image_measurement"
_UNSUPPORTED: Final = b'{"unmeasured":"unsupported_bit_depth"}'


#: Reasons that say something about the file rather than the content it should hold.
_TRIED_AGAIN: Final = (UnmeasuredReason.MISSING_MEDIA, UnmeasuredReason.UNDECODABLE)


@dataclass(frozen=True)
class KeptMeasurements:
    """What is known of some contents without decoding any."""

    found: Mapping[str, ImageMeasurement]
    #: Contents with no file in the workspace, whatever was measured before.
    missing: frozenset[str]
    #: Contents already found to have a bit depth that is not measured.
    unsupported: frozenset[str] = frozenset()

    def of(self, content: str) -> ImageMeasurement | UnmeasuredReason | None:
        """The measurement, or why there will be none, or ``None`` if only a decode can say."""
        if content in self.missing:
            return UnmeasuredReason.MISSING_MEDIA
        if content in self.unsupported:
            return UnmeasuredReason.UNSUPPORTED_BIT_DEPTH
        return self.found.get(content)

    def pending(self, contents: Iterable[str]) -> list[str]:
        """The contents only a decode can say more about, in the order and number given."""
        return [one for one in contents if self.of(one) is None]


@dataclass(frozen=True)
class _Scope:
    project_id: UUID
    contents: tuple[str, ...]
    revision: str


class ImageMeasurementService:
    """Kept image measurements of one workspace: read them, make them, and queue making them."""

    def __init__(
        self, workspace: WorkspaceService, *, meter: ImageSignalMeter | None = None
    ) -> None:
        self._workspace = workspace
        self._meter = meter or PillowImageSignalMeter()
        self._datasets = DatasetService(workspace)
        settings = {**self._meter.settings, "edge": SIGNAL_EDGE}
        body = json.dumps(settings, sort_keys=True, separators=(",", ":"))
        self._settings = hashlib.sha256(body.encode("utf-8")).hexdigest()

    def kept(self, project_id: UUID, contents: Collection[str]) -> KeptMeasurements:
        """The measurements already kept for these content hashes. Decodes and writes nothing."""
        blobs = self._workspace.blob_store
        distinct = sorted(set(contents))
        missing = frozenset(one for one in distinct if not blobs.exists(one))
        keys = {self._key(project_id, one): one for one in distinct if one not in missing}
        found: dict[str, ImageMeasurement] = {}
        unsupported: set[str] = set()
        for key, payload in self._workspace.derived_results.get_many(keys).items():
            if payload == _UNSUPPORTED:
                unsupported.add(keys[key])
                continue
            try:
                found[keys[key]] = ImageMeasurement.model_validate_json(payload)
            except ValidationError:
                continue
        return KeptMeasurements(found=found, missing=missing, unsupported=frozenset(unsupported))

    def decode(
        self, content: str, *, name: str | None = None
    ) -> ImageMeasurement | UnmeasuredReason:
        """Measure one stored content now, or say why it cannot be. Keeps nothing.

        A file whose bytes are not the content it is stored as is ``undecodable``: it may well
        decode, but to another image.
        """
        try:
            with self._workspace.blob_store.get(content) as stream:
                data = stream.read()
        except FileNotFoundError:
            return UnmeasuredReason.MISSING_MEDIA
        except OSError:
            return UnmeasuredReason.UNDECODABLE
        if hashlib.sha256(data).hexdigest() != content:
            return UnmeasuredReason.UNDECODABLE
        try:
            return self._meter.measure(io.BytesIO(data), name=name)
        except (OSError, MediaError):
            return UnmeasuredReason.UNDECODABLE

    def status(self, dataset_id: UUID) -> ImageMeasurementStatus:
        """How much of the dataset is measured now, and its latest background pass. Reads only.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceCorrupt: a member names an asset that is not stored.
        """
        scope = self._scope(dataset_id)
        kept = self.kept(scope.project_id, scope.contents)
        jobs = self._workspace.job_queue.list(types={IMAGE_MEASUREMENT_JOB_TYPE})
        return ImageMeasurementStatus(
            dataset_id=dataset_id,
            revision=scope.revision,
            images=len(scope.contents),
            measured=len(kept.found),
            missing_media=len(kept.missing),
            unsupported_bit_depth=len(kept.unsupported),
            unmeasured=len(kept.pending(scope.contents)),
            job=next(
                (one for one in jobs if one.payload.get(DATASET_KEY) == str(dataset_id)), None
            ),
        )

    def launch(self, dataset_id: UUID) -> BackgroundJob:
        """Queue a pass over the dataset's images as they are now, or answer the live one.

        One live pass per dataset and revision: the look and the insert hold the workspace's
        write lock, so two callers get one row. A pass that was asked to stop does not count,
        and neither does one for other images, which stops by itself.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceCorrupt: a member names an asset that is not stored.
        """
        payload = {DATASET_KEY: str(dataset_id), REVISION_KEY: self._scope(dataset_id).revision}
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            for job in uow.jobs.list():
                if (
                    job.type == IMAGE_MEASUREMENT_JOB_TYPE
                    and job.state in LIVE_JOB_STATES
                    and not job.cancel_requested
                    and job.payload == payload
                ):
                    return job
            return uow.jobs.add(
                BackgroundJob(
                    type=IMAGE_MEASUREMENT_JOB_TYPE, payload=dict(payload), idempotent=True
                )
            )

    def measure(
        self,
        dataset_id: UUID,
        *,
        revision: str | None = None,
        limit: int | None = None,
        on_progress: Callable[[int, int, UnmeasuredCounts], None] | None = None,
        should_stop: Callable[[], bool] = lambda: False,
        still_held: Callable[[], bool] = lambda: True,
    ) -> ImageMeasurementRun:
        """Measure every image of the dataset that has no kept measurement, and keep each one.

        What is measured is kept every ``CHECKPOINT_IMAGES`` images or ``CHECKPOINT_SECONDS``
        seconds, so a pass that is stopped or killed loses at most that, and the next one
        starts from what is there. Just before keeping, the dataset's images and ``still_held``
        are read again. ``limit`` is the most images this pass settles for good; one that does not
        decode is not counted, so a repeated call always gets further. ``should_stop`` is asked
        between images; stopping keeps what was measured. ``on_progress`` is told how many
        images are settled, how many there are, and how many could not be measured.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            ImageMeasurementSuperseded: the dataset's images or the meter's settings are not
                those of ``revision``, or changed during the pass, or ``still_held`` said no.
            WorkspaceBusy: the measurements could not be stored, twice in a row.
            WorkspaceCorrupt: a member names an asset that is not stored.
        """
        scope = self._scope(dataset_id)
        if revision is not None and revision != scope.revision:
            raise _superseded(dataset_id)
        kept = self.kept(scope.project_id, scope.contents)
        pending = kept.pending(scope.contents)
        # Passes that run side by side meet different images, so each finds the other's work.
        random.shuffle(pending)
        reasons = dict.fromkeys(UnmeasuredReason, 0)
        reasons[UnmeasuredReason.MISSING_MEDIA] = len(kept.missing)
        reasons[UnmeasuredReason.UNSUPPORTED_BIT_DEPTH] = len(kept.unsupported)
        total = len(scope.contents)
        reused = len(kept.found)
        measured = 0
        spent = 0
        fresh: dict[str, ImageMeasurement | UnmeasuredReason] = {}
        stopped = False
        opened = time.monotonic()

        def settled() -> int:
            return reused + measured + sum(reasons.values())

        def unmeasured() -> UnmeasuredCounts:
            return UnmeasuredCounts(**{str(reason): count for reason, count in reasons.items()})

        def report() -> None:
            if on_progress is not None:
                on_progress(settled(), total, unmeasured())

        def current() -> bool:
            return still_held() and self._scope(dataset_id).revision == scope.revision

        def checkpoint() -> None:
            nonlocal opened
            self._keep(scope.project_id, dataset_id, fresh, current)
            fresh.clear()
            opened = time.monotonic()

        report()
        for index, content in enumerate(pending):
            if limit is not None and spent >= limit:
                break
            if should_stop():
                stopped = True
                break
            known = kept.of(content)
            found = known or self.decode(content)
            if isinstance(found, UnmeasuredReason):
                reasons[found] += 1
            elif known is None:
                measured += 1
            else:
                reused += 1
            if known is None and found not in _TRIED_AGAIN:
                fresh[content] = found
                spent += 1
            if len(fresh) >= CHECKPOINT_IMAGES or time.monotonic() - opened >= CHECKPOINT_SECONDS:
                checkpoint()
                # Another pass, such as a command beside the server, may have kept some of the rest.
                kept = self.kept(scope.project_id, pending[index + 1 :])
            report()
        checkpoint()
        return ImageMeasurementRun(
            dataset_id=dataset_id,
            revision=scope.revision,
            images=total,
            reused=reused,
            measured=measured,
            unmeasured=unmeasured(),
            remaining=total - settled(),
            stopped_early=stopped,
        )

    def _keep(
        self,
        project_id: UUID,
        dataset_id: UUID,
        fresh: Mapping[str, ImageMeasurement | UnmeasuredReason],
        current: Callable[[], bool],
    ) -> None:
        if not fresh:
            return
        entries = [
            (
                self._key(project_id, content),
                _UNSUPPORTED
                if isinstance(found, UnmeasuredReason)
                else found.model_dump_json().encode("utf-8"),
            )
            for content, found in fresh.items()
        ]
        store = self._workspace.derived_results
        outcome = store.publish_many(entries, still_current=current)
        if outcome is PublishOutcome.UNAVAILABLE:
            outcome = store.publish_many(entries, still_current=current)
        if outcome is PublishOutcome.SUPERSEDED:
            raise _superseded(dataset_id)
        if outcome is not PublishOutcome.STORED:
            raise WorkspaceBusy(
                f"the image measurements could not be stored ({outcome}); check the free space "
                "in the workspace folder and start the measurement again"
            )

    def _scope(self, dataset_id: UUID) -> _Scope:
        with self._workspace.unit_of_work() as uow:
            dataset = self._datasets.require_dataset(uow, dataset_id)
            members = assets_of(uow, dataset)
        contents = tuple(sorted({one.content_hash for one in members if one.modality == "image"}))
        digest = hashlib.sha256(f"{IMAGE_SIGNALS_VERSION}:{self._settings}".encode())
        for content in contents:
            digest.update(f"\n{content}".encode())
        return _Scope(dataset.project_id, contents, digest.hexdigest())

    def _key(self, project_id: UUID, content: str) -> DerivedResultKey:
        return DerivedResultKey(
            workspace_id=self._workspace.workspace.id,
            project_id=project_id,
            subject_kind="image",
            subject_id=content,
            revisions={"content": content},  # type: ignore[arg-type]
            params_hash=self._settings,
            algorithm=_ALGORITHM,
            algorithm_version=IMAGE_SIGNALS_VERSION,
        )


def _superseded(dataset_id: UUID) -> ImageMeasurementSuperseded:
    return ImageMeasurementSuperseded(
        f"dataset {dataset_id} no longer holds the images this measurement was started for, the "
        "decoder changed, or its job was settled; what it had already saved is reused, so start it "
        "again"
    )
