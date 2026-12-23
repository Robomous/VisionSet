# usage: from visionset.kernel.services import ProposalService
"""Accepting proposals a model made for one image: some of them, atomically, or none.

Proposals live with the caller (see ``kernel/domain/proposals.py``), so this is
the only place they meet the store. An acceptance is one transaction through one
of the two existing doors — ``add`` when a person stands behind it,
``enter_unreviewed`` when nobody does — so the rules those doors enforce (the
pinned schema, writable progress, an untouched frame for unattended labels)
are the rules an acceptance obeys, and nothing is ever replaced or deleted.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from visionset.kernel.domain import (
    AcceptIntent,
    Annotation,
    AnnotationOperation,
    Batch,
    DerivationKind,
    InferenceProvenance,
    Proposal,
    ProposalOrigin,
    derived,
    proposal_matches,
)
from visionset.kernel.errors import ProposalMismatch, ProposalStale
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.annotation_service import AnnotationService
from visionset.kernel.services.job_service import JobService
from visionset.kernel.services.workspace_service import WorkspaceService


@dataclass(frozen=True, slots=True)
class ProposalAcceptance:
    """What an acceptance wrote, and how many of the selected proposals were already stored."""

    written: tuple[Annotation, ...]
    already_accepted: int


class ProposalService:
    """The one write a proposal set reaches the store through."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._jobs = JobService(workspace)
        self._annotations = AnnotationService(workspace)

    def accept(
        self,
        job_id: UUID,
        origin: ProposalOrigin,
        proposals: Sequence[Proposal],
        *,
        intent: AcceptIntent = AcceptIntent.UNREVIEWED,
    ) -> ProposalAcceptance:
        """Store the selected proposals as model labels on their asset, all or none.

        Each proposal must be unchanged from what was proposed against
        ``origin``, and ``origin`` must still describe the store: the asset's
        content, the batch's pinned schema version, and the connection's model,
        revision and recorded driver. A proposal already stored under its id
        counts as accepted and is not written again, so repeating an acceptance
        writes nothing.

        Each label records how it was made — the origin's model and revision,
        prompt kind and runtime, the proposal's task, and the score floor it
        cleared (its class's floor, else the run's) — and the proposal it was
        accepted from, in the same write. A proposal scored by similarity is held to
        the floor its own ``scoring`` names instead, and its label records that rule.
        Clearing a floor accepts nothing: only this call stores a proposal.

        ``intent`` says who stands behind it. ``reviewed`` writes through
        ``add`` and the asset lands ``annotated``, beside whatever is already on
        it; ``unreviewed`` writes through ``enter_unreviewed`` and lands
        ``pre_labeled``, only on an asset nothing has touched. Neither replaces
        or deletes a stored label.

        Raises:
            ProposalMismatch: no proposal was selected, ``origin`` names another
                job, or a proposal is not, unchanged, one proposed against it, or
                scores below the floor recorded for it.
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone, or the open batch
                has no pinned schema version.
            BatchNotFound: the batch is not in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            ProposalStale: the asset's content, the pinned schema version, or the
                connection's model, revision or recorded driver changed, or the
                connection is gone.
            AssetNotInJob: the asset is not one the job carries.
            AssetNotWritable: the asset's progress says labeling is over, or an
                ``unreviewed`` acceptance meets an asset somebody has touched, or one
                another batch judged (``confirmed_elsewhere``).
            InvalidAnnotation: a proposal does not satisfy the pinned version.
            CalibrationMissing: a 3D label names an asset with no calibration.
            CalibrationResolutionMismatch: a 3D label's calibration is another size.
            StaleWrite: the asset moved between this call's read and its write.
        """
        selected = list({proposal.id: proposal for proposal in proposals}.values())
        _require_recognised(job_id, origin, selected)

        with self._workspace.unit_of_work() as uow:
            if intent is AcceptIntent.REVIEWED:
                job, batch = self._jobs.require_writable_job(uow, job_id)
                self._jobs.hold_open_job(uow, job)
                job = self._jobs.with_progress(uow, job, (origin.asset_id,))
            else:
                job = self._jobs.require_job(uow, job_id)
                batch = self._jobs.require_open_batch(uow, job)
                self._jobs.hold_open_job(uow, job)
            _require_current(uow, origin, batch)

            stored = {annotation.id for annotation in uow.annotations.list(origin.asset_id)}
            fresh = [_annotation(origin, one) for one in selected if one.id not in stored]
            written: list[Annotation] = []
            if fresh and intent is AcceptIntent.REVIEWED:
                written = self._annotations.add_accepted_in(uow, job, batch, fresh)
            elif fresh:
                written, _ = self._annotations.enter_accepted_unreviewed_in(uow, job, batch, fresh)

        if written:
            self._annotations.announce(job.id, batch.id, AnnotationOperation.ADD, written)
        return ProposalAcceptance(
            written=tuple(written), already_accepted=len(selected) - len(fresh)
        )


def _require_recognised(job_id: UUID, origin: ProposalOrigin, proposals: list[Proposal]) -> None:
    if not proposals:
        raise ProposalMismatch("no proposal was selected; select at least one to accept")
    if origin.job_id != job_id:
        raise ProposalMismatch(
            f"these proposals were made for job {origin.job_id}, not job {job_id}; "
            "accept them in the job they were proposed for"
        )
    for proposal in proposals:
        if not proposal_matches(origin, proposal):
            raise ProposalMismatch(
                f"proposal {proposal.id} is not one that was proposed against this origin; "
                "accept proposals unchanged and edit the labels afterwards, or propose again"
            )
        floor = proposal.floor_in(origin)
        if floor is not None and proposal.confidence < floor:
            raise ProposalMismatch(
                f"proposal {proposal.id} scores {proposal.confidence}, below the floor of "
                f"{floor} recorded for class {proposal.label_class!r}, so it was "
                "not proposed against this origin; propose again"
            )


def _require_stages_current(uow: UnitOfWork, origin: ProposalOrigin) -> None:
    for stage in origin.components:
        component = stage.component
        connection = uow.inference_connections.get(stage.connection_id)
        if connection is None:
            raise ProposalStale(
                f"connection {stage.connection_id} ran the {component.role.value} of these "
                "proposals and no longer exists, so they cannot be confirmed; propose again"
            )
        if (
            connection.model_id,
            connection.model_revision,
            connection.recorded_runtime,
        ) != (component.model_id, component.model_revision, component.runtime):
            raise ProposalStale(
                f"connection {connection.name!r} no longer runs the {component.role.value} "
                f"these proposals came from ({component.model_id}@{component.model_revision}); "
                "propose again"
            )


def _require_current(uow: UnitOfWork, origin: ProposalOrigin, batch: Batch) -> None:
    asset = uow.assets.get(origin.asset_id)
    if asset is None or asset.content_hash != origin.content_hash:
        raise ProposalStale(
            f"asset {origin.asset_id} is not the image these proposals were made for any "
            "more; propose again"
        )
    if batch.schema_version != origin.schema_version:
        raise ProposalStale(
            f"batch {batch.name!r} is pinned to schema version {batch.schema_version}, and "
            f"these proposals were made against version {origin.schema_version}; propose again"
        )
    connection = uow.inference_connections.get(origin.connection_id)
    if connection is None:
        raise ProposalStale(
            f"connection {origin.connection_id} no longer exists, so the model these "
            "proposals came from cannot be confirmed; propose again"
        )
    if (connection.model_id, connection.model_revision) != (
        origin.model_id,
        origin.model_revision,
    ):
        raise ProposalStale(
            f"connection {connection.name!r} now runs {connection.model_id}@"
            f"{connection.model_revision}, and these proposals came from {origin.model_id}@"
            f"{origin.model_revision}; propose again"
        )
    if connection.recorded_runtime != origin.runtime:
        raise ProposalStale(
            f"connection {connection.name!r} now runs through "
            f"{connection.recorded_runtime or 'no recorded driver'}, and these proposals "
            f"came through {origin.runtime or 'no recorded driver'}; propose again"
        )
    _require_stages_current(uow, origin)


def _annotation(origin: ProposalOrigin, proposal: Proposal) -> Annotation:
    label = Annotation(
        id=proposal.id,
        asset_id=origin.asset_id,
        label_class=proposal.label_class,
        schema_version=origin.schema_version,
        geometry=proposal.geometry,
        provenance="model",
        model_ref=origin.model_ref,
        confidence=proposal.confidence,
        inference=InferenceProvenance(
            model_id=origin.model_id,
            model_revision=origin.model_revision,
            task=proposal.task,
            prompt=origin.prompt,
            runtime=origin.runtime,
            minimum_confidence=proposal.floor_in(origin),
            components=tuple(stage.component for stage in origin.components),
        ),
    )
    scoring = proposal.scoring
    return derived(
        label,
        kind=DerivationKind.MODEL_PROPOSAL,
        proposal_id=proposal.id,
        algorithm=None if scoring is None else scoring.algorithm,
        parameters=None if scoring is None else {"min_score": scoring.min_score},
    )
