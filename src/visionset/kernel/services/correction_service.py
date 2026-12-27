# usage: from visionset.kernel.services import CorrectionService
"""Send an analytics selection to correction: one draft batch per original batch.

A selection token names assets of a dataset or a release, which may come from several batches,
while a correction batch has one parent. :meth:`CorrectionService.create` therefore cuts one
correction per batch whose promotion put the assets in the dataset, by the same rules as
:meth:`BatchService.create_correction`, and counts by reason every asset it leaves out.
:meth:`CorrectionService.plan` answers the same derivation and writes nothing.

Composition follows ``docs/content/workspaces.md``: this service takes an open
:class:`WorkspaceService` and nothing else.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

from visionset.kernel.domain import (
    Batch,
    BatchState,
    CorrectionLeftOut,
    CorrectionLeftOutReason,
    CorrectionPlan,
    CreatedCorrections,
    PlannedCorrection,
    correction_names,
    normalize_name,
)
from visionset.kernel.errors import NothingToCorrect
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.analytics_service import AnalyticsService
from visionset.kernel.services.batch_service import correction_of
from visionset.kernel.services.dataset_service import (
    DatasetService,
    member_asset_ids_of,
    promoting_batches_of,
)
from visionset.kernel.services.workspace_service import WorkspaceService


@dataclass(frozen=True, slots=True)
class _Derived:
    #: Each correction, not stored yet, beside the batch it corrects.
    corrections: tuple[tuple[Batch, Batch], ...]
    left_out: tuple[CorrectionLeftOut, ...]


class CorrectionService:
    """Plan and create the corrections of an analytics selection."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._analytics = AnalyticsService(workspace)
        self._datasets = DatasetService(workspace)

    def plan(self, token: str, name: str) -> CorrectionPlan:
        """What :meth:`create` would make of this selection now. Writes nothing.

        A selection with nothing to correct is a plan with no batches and ``can_create`` false,
        not a refusal.

        Raises:
            InvalidName: the name is blank once stripped, too long or holds a control character.
            AnalyticsTokenInvalid: the token is malformed, altered or not answerable.
            AnalyticsScopeUnsupported: the token names a ``view`` scope, or is a preview's: an
                ingest attempt, a batch, a proposed split or an export is not corrected.
            AnalyticsSelectionStale: the evidence moved since the token was minted.
            DatasetNotFound: no such dataset in this workspace.
            ReleaseNotFound: no such release in this workspace.
            EmbeddingNotFound: a vector listed for a member was removed before it was read.
            WorkspaceCorrupt: the selection's evidence is unreadable.
            InvalidTransition: a batch recorded as an asset's promotion is not ``completed``.
            AssetNotInBatch: a batch recorded as an asset's promotion does not carry it.
        """
        wanted = normalize_name(name, what="batch")
        dataset_id, chosen = self._analytics.selected_assets(token)
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            derived = self._derive(uow, dataset_id, chosen, wanted)
        return CorrectionPlan(
            asset_count=len(chosen),
            batches=tuple(
                PlannedCorrection(
                    parent_batch_id=parent.id,
                    parent_name=parent.name,
                    name=correction.name,
                    asset_count=len(correction.asset_ids),
                )
                for parent, correction in derived.corrections
            ),
            left_out=derived.left_out,
        )

    def create(self, token: str, name: str) -> CreatedCorrections:
        """Create every correction :meth:`plan` describes, or none of them.

        The token is resolved first. What may be corrected is then judged again under the write
        lock the batches are written in, so two overlapping calls cannot both take an asset: the
        second finds it in an open batch. Each batch is an ordinary draft; no release is written.

        Raises:
            NothingToCorrect: every selected asset is left out, or the selection is empty.

            And as :meth:`plan`.
        """
        wanted = normalize_name(name, what="batch")
        dataset_id, chosen = self._analytics.selected_assets(token)
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            derived = self._derive(uow, dataset_id, chosen, wanted)
            if not derived.corrections:
                raise NothingToCorrect(_refusal(derived.left_out))
            return CreatedCorrections(
                batches=tuple(uow.batches.add(one) for _, one in derived.corrections),
                left_out=derived.left_out,
            )

    def _derive(
        self, uow: UnitOfWork, dataset_id: UUID, chosen: Iterable[UUID], name: str
    ) -> _Derived:
        dataset = self._datasets.require_dataset(uow, dataset_id)
        members = member_asset_ids_of(uow, dataset)
        promoted_by = promoting_batches_of(uow, dataset)
        batches = {batch.id: batch for batch in uow.batches.list(dataset.project_id)}
        in_open = {
            asset_id
            for batch in batches.values()
            if batch.state is not BatchState.COMPLETED
            for asset_id in batch.asset_ids
        }
        left_out: Counter[CorrectionLeftOutReason] = Counter()
        corrected: dict[UUID, set[UUID]] = {}
        for asset_id in chosen:
            original = promoted_by.get(asset_id)
            if asset_id not in members:
                left_out[CorrectionLeftOutReason.NOT_IN_DATASET] += 1
            elif original is None or original not in batches:
                left_out[CorrectionLeftOutReason.NO_ORIGINAL_BATCH] += 1
            elif asset_id in in_open:
                left_out[CorrectionLeftOutReason.IN_OPEN_BATCH] += 1
            else:
                corrected.setdefault(original, set()).add(asset_id)
        parents = [batch for batch in batches.values() if batch.id in corrected]
        names = correction_names(name, [parent.name for parent in parents]) if parents else ()
        return _Derived(
            corrections=tuple(
                (parent, correction_of(parent, one, _in_order(parent, corrected[parent.id])))
                for parent, one in zip(parents, names, strict=True)
            ),
            left_out=tuple(
                CorrectionLeftOut(reason=reason, asset_count=left_out[reason])
                for reason in CorrectionLeftOutReason
                if left_out[reason]
            ),
        )


def _in_order(parent: Batch, asset_ids: set[UUID]) -> list[UUID]:
    """The ids in the parent's order; one it does not carry is kept last, to be refused."""
    carried = [asset_id for asset_id in parent.asset_ids if asset_id in asset_ids]
    return carried + sorted(asset_ids.difference(carried), key=str)


def _refusal(left_out: tuple[CorrectionLeftOut, ...]) -> str:
    if not left_out:
        return "the selection holds no assets, so there is nothing to correct"
    why = ", ".join(f"{one.reason.value}: {one.asset_count}" for one in left_out)
    return f"no asset of the selection can be corrected ({why})"
