# usage: from visionset.kernel.services.interpolation_service import InterpolationService
"""Interpolating geometry between two keyframes: proposed as values, accepted by a person.

``propose`` reads the two keyframes, the occurrences between them and the job's
progress from one snapshot and writes nothing. Each occurrence strictly between
the keyframes whose asset the job carries at a progress a track may observe
(``unannotated`` or ``annotated``) gets one proposal; the rest are reported as
skipped. The keyframes themselves are never proposed, edited or moved.

``review`` reads the status of proposals already made, from one snapshot, and
writes nothing: a stored label is ``accepted``, a proposal the keyframes no
longer give is ``stale``, one the caller holds as rejected is ``rejected``, and
the rest are ``pending``. Every proposal depends on both keyframes as seeds: one
edited or deleted makes stale exactly the proposals of the origins that name it,
and leaves every stored label as it is.

``accept`` derives the proposals again inside its own transaction and stores
the selected ones only if each is still exactly what interpolating the same
keyframes gives now, through ``add``, so the pinned schema, writable progress
and every other rule of a person's write hold. Nothing stored is replaced or
deleted, and accepting the same proposal twice finds it already there.

No model runs here, so no runtime admission is consulted, and an accepted label
is a person's: there is no unattended door for it.

Composition follows ``KeyframeService``: an open ``WorkspaceService`` and nothing
else.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID

from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    AnnotationOperation,
    DerivationKind,
    DerivationSeed,
    FrameOccurrence,
    InterpolationOrigin,
    InterpolationProposal,
    InterpolationProposalSet,
    Keyframe,
    ProposalVerdict,
    SequenceRange,
    SkippedOccurrence,
    annotation_revision,
    derived,
    interpolate_geometry,
    interpolation_fraction,
    interpolation_proposal_id,
    interpolation_proposal_matches,
    interpolation_timing,
    keyframe_seed,
    occurrences_in,
    proposal_status,
    require_interpolable,
    stale_dependents,
    stale_seeds,
)
from visionset.kernel.errors import (
    AssetNotInJob,
    AssetNotJudged,
    AssetNotWritable,
    FrameOccurrenceNotFound,
    InvalidSequenceRange,
    KeyframeClassMismatch,
    KeyframeSourceMismatch,
    ProposalMismatch,
    ProposalStale,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services._occurrence_judgment import (
    require_judged_asset,
    require_keyframe_at_occurrence,
)
from visionset.kernel.services.annotation_service import AnnotationService
from visionset.kernel.services.job_service import JobService
from visionset.kernel.services.workspace_service import WorkspaceService


@dataclass(frozen=True, slots=True)
class InterpolationAcceptance:
    """What an acceptance wrote, and how many of the selected proposals were already stored."""

    written: tuple[Annotation, ...]
    already_accepted: int


class InterpolationService:
    """Propose, review and accept geometry interpolated between two keyframes of one sequence."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._jobs = JobService(workspace)
        self._annotations = AnnotationService(workspace)

    def propose(self, job_id: UUID, start: Keyframe, end: Keyframe) -> InterpolationProposalSet:
        """What interpolating from ``start`` to ``end`` proposes, as values; nothing is written.

        The keyframes are named as :class:`KeyframeService` read them, and each is
        read again here: its annotation must still be at its occurrence, judged in
        this job, and of the revision named.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            WorkspaceCorrupt: the job's task group is gone, or the open batch has
                no pinned schema version.
            FrameOccurrenceNotFound: a keyframe's occurrence is not in the job's project.
            KeyframeSourceMismatch: the keyframes are occurrences of two sources.
            InvalidSequenceRange: ``start`` is not at an earlier position than ``end``,
                or the span covers more occurrences than one run may.
            AnnotationNotFound: a keyframe's annotation is gone.
            AnnotationNotAtOccurrence: a keyframe's annotation sits on another asset.
            AssetNotInJob: the job does not carry a keyframe's asset.
            AssetNotJudged: a keyframe's asset is ``unannotated`` or ``pre_labeled``.
            AssetNotWritable: a keyframe's asset was skipped.
            ProposalStale: a keyframe's label changed since it was read.
            KeyframeClassMismatch: the keyframes are of two classes.
            KeyframesNotInterpolable: their geometry has no linear correspondence.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            job = self._jobs.require_job(uow, job_id)
            batch = self._jobs.require_open_batch(uow, job)
            self._jobs.require_open_job(job)
            if batch.schema_version is None:
                raise WorkspaceCorrupt(f"open batch {batch.id} has no pinned schema version")
            return _derive(
                uow, self._annotations, job, batch.project_id, batch.schema_version, start, end
            )

    def accept(
        self,
        job_id: UUID,
        origin: InterpolationOrigin,
        proposals: Sequence[InterpolationProposal],
    ) -> InterpolationAcceptance:
        """Store the selected proposals as a person's labels on their assets, all or none.

        Each proposal must be unchanged from what was proposed against ``origin``,
        and interpolating the same keyframes now must give it again: the
        keyframes' labels, the batch's pinned version, each occurrence and its
        asset's content and progress are what they were. Each is written through
        ``add`` under its proposal id with ``provenance="human"``, so its asset
        lands ``annotated``, and records its derivation: both keyframes and their
        revisions, the occurrence, the algorithm, the timing and the fraction. A
        proposal already stored under its id counts as accepted and is not
        written again.

        Raises:
            ProposalMismatch: no proposal was selected, ``origin`` names another
                job, or a proposal is not, unchanged, one proposed against it.
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone, or the open batch has
                no pinned schema version.
            BatchNotFound: the batch is not in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            ProposalStale: a keyframe's annotation was edited or deleted, or
                interpolating the keyframes now gives another origin or does not
                give a selected proposal: the pinned version, an occurrence, an
                asset's content or a frame's progress moved.
            FrameOccurrenceNotFound: a keyframe's occurrence is gone.
            AnnotationNotAtOccurrence: a keyframe's annotation sits on another asset.
            AssetNotInJob: the job does not carry a keyframe's asset.
            AssetNotJudged: a keyframe's asset is ``unannotated`` or ``pre_labeled``.
            AssetNotWritable: a keyframe's asset was skipped, or a frame's progress
                says its labeling is over.
            KeyframeClassMismatch: a keyframe's label changed class.
            KeyframesNotInterpolable: a keyframe's geometry changed type.
            InvalidAnnotation: a proposal does not satisfy the pinned version.
            StaleWrite: an asset moved between this call's read and its write.
        """
        selected = _distinct(proposals)
        if not selected:
            raise ProposalMismatch("no proposal was selected; select at least one to accept")
        _require_recognised(job_id, origin, selected)

        with self._workspace.unit_of_work() as uow:
            job, batch = self._jobs.require_writable_job(uow, job_id)
            self._jobs.hold_open_job(uow, job)
            if batch.schema_version is None:
                raise WorkspaceCorrupt(f"open batch {batch.id} has no pinned schema version")
            changed = stale_seeds(_seeds(origin), _current(uow, origin))
            if changed:
                names = ", ".join(str(seed.annotation_id) for seed in changed)
                raise ProposalStale(
                    f"keyframe annotation {names} was edited or deleted since these proposals "
                    "were made; propose again"
                )
            span = _span(uow, batch.project_id, origin.start, origin.end)
            job = self._jobs.with_progress(uow, job, {one.asset_id for one in span})
            current = _derive(
                uow,
                self._annotations,
                job,
                batch.project_id,
                batch.schema_version,
                origin.start,
                origin.end,
            )
            if current.origin != origin:
                raise ProposalStale(
                    "the keyframes, the pinned schema version or the frames' timing changed "
                    "since these proposals were made; propose again"
                )
            now = {proposal.id for proposal in current.proposals}
            for proposal in selected:
                if proposal.id not in now:
                    raise ProposalStale(
                        f"occurrence {proposal.occurrence_id} no longer gets this proposal: "
                        "it is gone, its asset's content changed, or its progress no longer "
                        "takes a label; propose again"
                    )
            stored = _stored_ids(uow, selected)
            fresh = [_annotation(origin, one) for one in selected if one.id not in stored]
            written = self._annotations.add_accepted_in(uow, job, batch, fresh) if fresh else []

        if written:
            self._annotations.announce(job.id, batch.id, AnnotationOperation.ADD, written)
        return InterpolationAcceptance(
            written=tuple(written), already_accepted=len(selected) - len(fresh)
        )

    def review(
        self,
        job_id: UUID,
        origin: InterpolationOrigin,
        proposals: Sequence[InterpolationProposal],
        rejected: Collection[UUID] = (),
    ) -> tuple[ProposalVerdict, ...]:
        """Where each distinct proposal stands, in input order; nothing is written or stored.

        ``accepted`` when a label is already stored under the proposal's id, which
        wins over every other status and is never undone here. Otherwise ``stale``
        when a keyframe's annotation was edited or deleted, or interpolating the
        same keyframes now gives another origin or does not give the proposal,
        ``rejected`` when its id is in ``rejected``, else ``pending``. A rejection
        is the caller's: ``rejected`` is never stored, so a proposal left
        unselected by a partial acceptance is ``pending`` again.

        Raises:
            ProposalMismatch: ``origin`` names another job, or a proposal is not,
                unchanged, one proposed against it.
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone, or the open batch has
                no pinned schema version.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            FrameOccurrenceNotFound: a keyframe's occurrence is gone.
            KeyframeSourceMismatch: the keyframes are occurrences of two sources.
            InvalidSequenceRange: the origin's keyframes are not in order, or the
                span covers more occurrences than one run may.
            AnnotationNotAtOccurrence: a keyframe's annotation sits on another asset.
            AssetNotInJob: the job does not carry a keyframe's asset.
            AssetNotJudged: a keyframe's asset is ``unannotated`` or ``pre_labeled``.
            AssetNotWritable: a keyframe's asset was skipped.
            KeyframeClassMismatch: a keyframe's label changed class.
            KeyframesNotInterpolable: a keyframe's geometry changed type.
        """
        distinct = _distinct(proposals)
        _require_recognised(job_id, origin, distinct)
        held = set(rejected)

        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            job = self._jobs.require_job(uow, job_id)
            batch = self._jobs.require_open_batch(uow, job)
            self._jobs.require_open_job(job)
            if batch.schema_version is None:
                raise WorkspaceCorrupt(f"open batch {batch.id} has no pinned schema version")
            stored = _stored_ids(uow, distinct)
            seeds = _seeds(origin)
            stale = stale_dependents({one.id: seeds for one in distinct}, _current(uow, origin))
            derivable: set[UUID] = set()
            if not stale:
                try:
                    current = _derive(
                        uow,
                        self._annotations,
                        job,
                        batch.project_id,
                        batch.schema_version,
                        origin.start,
                        origin.end,
                    )
                except ProposalStale:
                    pass
                else:
                    if current.origin == origin:
                        derivable = {one.id for one in current.proposals}

        return tuple(
            ProposalVerdict(
                one.id,
                proposal_status(
                    accepted=one.id in stored,
                    stale=one.id in stale or one.id not in derivable,
                    rejected=one.id in held,
                ),
            )
            for one in distinct
        )


def _distinct(proposals: Sequence[InterpolationProposal]) -> list[InterpolationProposal]:
    return list({proposal.id: proposal for proposal in proposals}.values())


def _stored_ids(uow: UnitOfWork, proposals: Sequence[InterpolationProposal]) -> set[UUID]:
    return {
        annotation.id
        for asset_id in {proposal.asset_id for proposal in proposals}
        for annotation in uow.annotations.list(asset_id)
    }


def _seeds(origin: InterpolationOrigin) -> tuple[DerivationSeed, ...]:
    return (keyframe_seed(origin.start), keyframe_seed(origin.end))


def _current(uow: UnitOfWork, origin: InterpolationOrigin) -> dict[UUID, Annotation]:
    found = (uow.annotations.get(seed.annotation_id) for seed in _seeds(origin))
    return {annotation.id: annotation for annotation in found if annotation is not None}


def _span(
    uow: UnitOfWork, project_id: UUID, start: Keyframe, end: Keyframe
) -> tuple[FrameOccurrence, ...]:
    """The held occurrences from ``start``'s to ``end``'s, both included, by position."""
    first = _occurrence(uow, project_id, start.occurrence_id)
    last = _occurrence(uow, project_id, end.occurrence_id)
    if last.source_id != first.source_id:
        raise KeyframeSourceMismatch(
            f"occurrence {last.id} belongs to source {last.source_id}, and the start keyframe's "
            f"to source {first.source_id}; interpolate between keyframes of one sequence"
        )
    if last.position <= first.position:
        raise InvalidSequenceRange(
            f"the start keyframe is at position {first.position} and the end keyframe at "
            f"{last.position}; the start must be at an earlier position than the end"
        )
    return occurrences_in(
        uow.frame_occurrences.list(first.source_id),
        SequenceRange(source_id=first.source_id, start=first.position, end=last.position),
    )


def _occurrence(uow: UnitOfWork, project_id: UUID, occurrence_id: UUID) -> FrameOccurrence:
    occurrence = uow.frame_occurrences.get(occurrence_id)
    source = None if occurrence is None else uow.sources.get(occurrence.source_id)
    if occurrence is None or source is None or source.project_id != project_id:
        raise FrameOccurrenceNotFound(
            f"no frame occurrence {occurrence_id} in project {project_id}"
        )
    return occurrence


def _endpoint(
    uow: UnitOfWork,
    annotations: AnnotationService,
    job: AnnotationJob,
    occurrence: FrameOccurrence,
    keyframe: Keyframe,
) -> Annotation:
    annotation = annotations.require_annotation(uow, keyframe.annotation_id)
    require_keyframe_at_occurrence(job, occurrence, annotation)
    if annotation_revision(annotation) != keyframe.revision:
        raise ProposalStale(
            f"annotation {annotation.id} changed since keyframe {keyframe.occurrence_id} was "
            "read; read the keyframe again"
        )
    return annotation


def _derive(
    uow: UnitOfWork,
    annotations: AnnotationService,
    job: AnnotationJob,
    project_id: UUID,
    schema_version: int,
    start: Keyframe,
    end: Keyframe,
) -> InterpolationProposalSet:
    span = _span(uow, project_id, start, end)
    first, last = span[0], span[-1]
    first_label = _endpoint(uow, annotations, job, first, start)
    last_label = _endpoint(uow, annotations, job, last, end)
    if last_label.label_class != first_label.label_class:
        raise KeyframeClassMismatch(
            f"annotation {last_label.id} is {last_label.label_class!r} and the start keyframe "
            f"is {first_label.label_class!r}; interpolate between keyframes of one class"
        )
    require_interpolable(first_label.geometry, last_label.geometry)
    timing = interpolation_timing(span)
    origin = InterpolationOrigin(
        job_id=job.id,
        source_id=first.source_id,
        schema_version=schema_version,
        label_class=first_label.label_class,
        start=_keyframe(first, first_label),
        end=_keyframe(last, last_label),
        timing=timing,
    )
    proposals: list[InterpolationProposal] = []
    skipped: list[SkippedOccurrence] = []
    for occurrence in span[1:-1]:
        try:
            require_judged_asset(job, occurrence.asset_id)
        except (AssetNotInJob, AssetNotWritable, AssetNotJudged):
            skipped.append(
                SkippedOccurrence(
                    occurrence_id=occurrence.id,
                    position=occurrence.position,
                    asset_id=occurrence.asset_id,
                    progress=job.progress.get(occurrence.asset_id),
                )
            )
            continue
        asset = uow.assets.get(occurrence.asset_id)
        if asset is None:
            raise WorkspaceCorrupt(
                f"occurrence {occurrence.id} points at asset {occurrence.asset_id}, "
                "which does not exist"
            )
        fraction = interpolation_fraction(first, last, occurrence, timing)
        geometry = interpolate_geometry(first_label.geometry, last_label.geometry, fraction)
        attributes = dict(first_label.attributes)
        proposals.append(
            InterpolationProposal(
                id=interpolation_proposal_id(
                    origin,
                    occurrence_id=occurrence.id,
                    position=occurrence.position,
                    asset_id=occurrence.asset_id,
                    content_hash=asset.content_hash,
                    fraction=fraction,
                    geometry=geometry,
                    attributes=attributes,
                ),
                occurrence_id=occurrence.id,
                position=occurrence.position,
                asset_id=occurrence.asset_id,
                content_hash=asset.content_hash,
                fraction=fraction,
                geometry=geometry,
                attributes=attributes,
            )
        )
    return InterpolationProposalSet(
        origin=origin, proposals=tuple(proposals), skipped=tuple(skipped)
    )


def _keyframe(occurrence: FrameOccurrence, annotation: Annotation) -> Keyframe:
    return Keyframe(
        source_id=occurrence.source_id,
        occurrence_id=occurrence.id,
        position=occurrence.position,
        asset_id=occurrence.asset_id,
        annotation_id=annotation.id,
        label_class=annotation.label_class,
        geometry_type=annotation.geometry.type,
        revision=annotation_revision(annotation),
    )


def _require_recognised(
    job_id: UUID, origin: InterpolationOrigin, proposals: list[InterpolationProposal]
) -> None:
    if origin.job_id != job_id:
        raise ProposalMismatch(
            f"these proposals were made for job {origin.job_id}, not job {job_id}; "
            "accept them in the job they were proposed for"
        )
    for proposal in proposals:
        if not interpolation_proposal_matches(origin, proposal):
            raise ProposalMismatch(
                f"proposal {proposal.id} is not one that was proposed against this origin; "
                "accept proposals unchanged and edit the labels afterwards, or propose again"
            )


def _annotation(origin: InterpolationOrigin, proposal: InterpolationProposal) -> Annotation:
    label = Annotation(
        id=proposal.id,
        asset_id=proposal.asset_id,
        label_class=origin.label_class,
        schema_version=origin.schema_version,
        geometry=proposal.geometry,
        attributes=dict(proposal.attributes),
        provenance="human",
    )
    return derived(
        label,
        kind=DerivationKind.INTERPOLATION,
        proposal_id=proposal.id,
        occurrence_id=proposal.occurrence_id,
        seeds=_seeds(origin),
        algorithm=origin.algorithm,
        parameters={"timing": origin.timing.value, "fraction": proposal.fraction},
    )
