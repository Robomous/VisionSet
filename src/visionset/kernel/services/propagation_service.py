# usage: from visionset.kernel.services.propagation_service import PropagationService
"""One object carried from confirmed keyframes: planned, proposed as values, accepted by a person.

``plan`` reads the seeds, the range, the job's progress and the frames' assets
from one snapshot, refuses what cannot run, and writes nothing. It runs no model:
``visionset.inference.propose_propagation`` builds the runner through the runtime
gate, asks its sequence session, and hands the answers to ``proposals``, which is
pure.

``review`` reads the status of proposals already made, from one snapshot, and
writes nothing: a stored label is ``accepted``; a proposal whose origin or frame
no longer holds is ``stale``; one the caller holds as rejected is ``rejected``;
the rest are ``pending``.

``plan_refresh`` reads a correction to a run's keyframes - a seed edited, deleted
or added, or a label accepted from the run and edited since, which it adds as a
seed - and narrows a new plan to the occurrences it affects; ``refreshed``
reruns nothing and is pure: it ranks the new answers and carries every other
proposal under the new origin. ``superseded`` is what a run polls so it stops once
a seed it was planned against moves.

``accept`` stores the selected proposals through ``add``, all or none, only if
each is unchanged and still current. Seeds and every other stored label are never
edited, replaced or deleted, and accepting the same proposal twice finds it there.

Composition follows ``InterpolationService``: an open ``WorkspaceService`` and nothing
else.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from visionset.kernel.domain import (
    MAX_SEQUENCE_SEEDS,
    Annotation,
    AnnotationJob,
    AnnotationOperation,
    Asset,
    Batch,
    BboxGeometry,
    DerivationKind,
    FrameOccurrence,
    GeometryType,
    InferenceConnection,
    InferenceProvenance,
    Keyframe,
    MaskGeometry,
    OccurrencePrediction,
    PropagationDirection,
    PropagationOrigin,
    PropagationProposal,
    PropagationProposalSet,
    PropagationRefresh,
    ProposalStaleReason,
    ProposalStatus,
    ProposalVerdict,
    SeedGeometry,
    SequenceRange,
    SkippedOccurrence,
    SourceKind,
    Task,
    affected_occurrences,
    annotation_revision,
    derived,
    edited_since_derived,
    keyframe_seed,
    occurrences_in,
    propagation_proposal_id,
    propagation_proposal_matches,
    propagation_reach,
    proposal_status,
    rank_seeds,
    require_image,
    seed_object_id,
    seed_order,
)
from visionset.kernel.domain.geometry import clipped_to_asset, geometry_intersects_asset
from visionset.kernel.domain.sequence_session import require_seed_on_frame
from visionset.kernel.errors import (
    AnnotationNotAtOccurrence,
    AnnotationNotFound,
    AssetNotInJob,
    AssetNotJudged,
    AssetNotWritable,
    FrameOccurrenceNotFound,
    InvalidSequenceRange,
    InvalidSequenceRequest,
    KeyframeClassMismatch,
    KeyframeSourceMismatch,
    ProposalMismatch,
    ProposalStale,
    SequenceLimitExceeded,
    SourceNotFound,
    SourceNotSequence,
    UnsupportedMedia,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services._occurrence_judgment import (
    require_judged_asset,
    require_keyframe_asset,
    require_keyframe_at_occurrence,
)
from visionset.kernel.services.annotation_service import AnnotationService
from visionset.kernel.services.job_service import JobService
from visionset.kernel.services.workspace_service import WorkspaceService

_SEEDABLE = frozenset({GeometryType.BBOX, GeometryType.MASK})
_TASK_OF = {
    GeometryType.BBOX: Task.DETECT,
    GeometryType.MASK: Task.SEGMENT,
    GeometryType.POLYGON: Task.SEGMENT,
}
_SEED_GONE = (
    ProposalStale,
    AnnotationNotFound,
    AnnotationNotAtOccurrence,
    AssetNotInJob,
    AssetNotJudged,
    AssetNotWritable,
    FrameOccurrenceNotFound,
)


@dataclass(frozen=True, slots=True)
class PropagationPlan:
    """Everything a session needs, resolved and refused before a model is built."""

    job_id: UUID
    sequence: SequenceRange
    direction: PropagationDirection
    schema_version: int
    label_class: str
    #: Ascending by position, then annotation id.
    seeds: tuple[Keyframe, ...]
    #: Each seed's annotation, by :func:`seed_object_id`.
    seed_labels: Mapping[UUID, Annotation]
    #: Each seed's mask, or its box clipped to its frame, by :func:`seed_object_id`.
    seed_geometries: Mapping[UUID, SeedGeometry]
    admits: frozenset[GeometryType]
    #: The contiguous occurrences the session is asked about; empty when nothing can be proposed.
    frames: tuple[FrameOccurrence, ...]
    #: The occurrences each seed proposes at, by :func:`seed_object_id`.
    reach: Mapping[UUID, tuple[FrameOccurrence, ...]]
    assets: Mapping[UUID, Asset]
    #: Each frame asset's ``(width, height)``.
    sizes: Mapping[UUID, tuple[int, int]]
    skipped: tuple[SkippedOccurrence, ...]
    #: Confirmed labels of the class in the range that are not seeds, ascending.
    known: tuple[UUID, ...] = ()
    #: The corrected runs' keyframes that are no longer seeds, ascending.
    earlier_seeds: tuple[UUID, ...] = ()

    @property
    def running_seeds(self) -> tuple[Keyframe, ...]:
        """The seeds that reach at least one occurrence."""
        return tuple(seed for seed in self.seeds if self.reach[seed_object_id(seed)])


@dataclass(frozen=True, slots=True)
class PropagationRefreshPlan:
    """A correction to a run's keyframes, resolved and refused before a model is built."""

    #: The new seeds, with each seed's reach narrowed to the affected occurrences.
    plan: PropagationPlan
    model_ref: str
    affected: tuple[FrameOccurrence, ...]
    #: The old proposals outside the affected window that still stand.
    carried: tuple[PropagationProposal, ...]
    superseded: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class PropagationAcceptance:
    """What an acceptance wrote, and how many of the selected proposals were already stored."""

    written: tuple[Annotation, ...]
    already_accepted: int


class PropagationService:
    """Plan, review and accept one object propagated from confirmed keyframes."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._jobs = JobService(workspace)
        self._annotations = AnnotationService(workspace)

    def plan(
        self,
        job_id: UUID,
        seeds: Sequence[Keyframe],
        sequence: SequenceRange,
        direction: PropagationDirection,
    ) -> PropagationPlan:
        """What carrying ``seeds`` through ``sequence`` in ``direction`` asks; nothing is written.

        The seeds are keyframes as :class:`KeyframeService` read them, all of one
        object: one class, one source, inside the range. Each is read again here.

        Raises:
            InvalidSequenceRequest: no seed, a seed named twice, or a seed that is
                not a box or a mask.
            SequenceLimitExceeded: more seeds than one session takes.
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            WorkspaceCorrupt: the job's task group is gone, the open batch has no
                pinned schema version, or a frame's asset is missing or unsized.
            SourceNotFound: no such source in the job's project.
            SourceNotSequence: the source is not a video or an image sequence.
            UnsupportedMedia: the source is a point-cloud sequence.
            InvalidSequenceRange: an end is not a held position, the range is too
                long, or a seed lies outside it.
            FrameOccurrenceNotFound: a seed's occurrence is not in the job's project.
            KeyframeSourceMismatch: a seed is an occurrence of another source.
            AnnotationNotFound: a seed's annotation is gone.
            AnnotationNotAtOccurrence: a seed's annotation sits on another asset.
            AssetNotInJob: the job does not carry a seed's asset.
            AssetNotJudged: a seed's asset is ``unannotated`` or ``pre_labeled``.
            AssetNotWritable: a seed's asset was skipped.
            ProposalStale: a seed's label changed since it was read.
            KeyframeClassMismatch: the seeds are of two classes.
            PromptPointOutOfBounds: a seed that reaches an occurrence is a box with
                no area on its frame, or a mask of another size.
        """
        return self._plan(job_id, seeds, sequence, direction)

    def _plan(
        self,
        job_id: UUID,
        seeds: Sequence[Keyframe],
        sequence: SequenceRange,
        direction: PropagationDirection,
        correcting: PropagationOrigin | None = None,
    ) -> PropagationPlan:
        ordered = _require_seed_list(seeds)
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            job = self._jobs.require_job(uow, job_id)
            batch = self._jobs.require_open_batch(uow, job)
            self._jobs.require_open_job(job)
            schema_version = _pinned(batch)
            occurrences = _range(uow, batch.project_id, sequence)
            # Same snapshot as `known`, or a correction landing between two reads is swallowed.
            # A moved class or version is refused by `plan_refresh`, ahead of any correction.
            if correcting is not None and (schema_version, ordered[0].label_class) == (
                correcting.schema_version,
                correcting.label_class,
            ):
                added = _corrections(uow, self._annotations, job, occurrences, correcting, ordered)
                ordered = _require_seed_list([*ordered, *added])
            labels = _seed_labels(uow, self._annotations, job, batch.project_id, sequence, ordered)
            for seed in ordered:
                if seed.occurrence_id not in {one.id for one in occurrences}:
                    raise InvalidSequenceRange(
                        f"seed {seed.occurrence_id} at position {seed.position} is outside "
                        f"positions {sequence.start}..{sequence.end}"
                    )
            reached = propagation_reach(occurrences, ordered, direction)
            reach: dict[UUID, tuple[FrameOccurrence, ...]] = {}
            skipped: dict[UUID, SkippedOccurrence] = {}
            for object_id, walk in reached.items():
                proposable: list[FrameOccurrence] = []
                for occurrence in walk:
                    if _proposable(job, occurrence):
                        proposable.append(occurrence)
                    else:
                        skipped[occurrence.id] = _skipped(job, occurrence)
                reach[object_id] = tuple(proposable)
            frames = _window(occurrences, ordered, reach)
            assets = _assets(uow, frames)
            label_class = ordered[0].label_class
            seed_ids = {seed.annotation_id for seed in ordered}
            earlier = (correcting.lineage if correcting else frozenset()) - seed_ids
            others = _others(uow, job, occurrences, label_class, ordered, earlier)
            known = sorted({one.annotation_id for one in others}, key=str)
        schema = self._annotations.pinned_schema(batch)
        admits = next(
            (frozenset(one.geometries) for one in schema.classes if one.name == label_class),
            frozenset(),
        )
        sizes = {key: _size(asset) for key, asset in assets.items()}
        geometries = {key: _seed_geometry(label) for key, label in labels.items()}
        for seed in ordered:
            key = seed_object_id(seed)
            if reach[key]:
                size = sizes[labels[key].asset_id]
                geometries[key] = _on_frame(seed.occurrence_id, geometries[key], size)
        return PropagationPlan(
            job_id=job.id,
            sequence=sequence,
            direction=direction,
            schema_version=schema_version,
            label_class=label_class,
            seeds=ordered,
            seed_labels=labels,
            seed_geometries=geometries,
            admits=admits,
            frames=frames,
            reach=reach,
            assets=assets,
            sizes=sizes,
            skipped=tuple(sorted(skipped.values(), key=lambda one: one.position)),
            known=tuple(known),
            earlier_seeds=tuple(sorted(earlier, key=str)),
        )

    @staticmethod
    def origin(
        plan: PropagationPlan, connection: InferenceConnection, model_ref: str
    ) -> PropagationOrigin:
        """The origin a run of ``connection`` over ``plan`` is made against."""
        return PropagationOrigin(
            job_id=plan.job_id,
            sequence=plan.sequence,
            direction=plan.direction,
            schema_version=plan.schema_version,
            label_class=plan.label_class,
            seeds=plan.seeds,
            connection_id=connection.id,
            model_id=connection.model_id,
            model_revision=connection.model_revision,
            model_ref=model_ref,
            runtime=connection.recorded_runtime,
            known=plan.known,
            earlier_seeds=plan.earlier_seeds,
        )

    @staticmethod
    def proposals(
        plan: PropagationPlan,
        origin: PropagationOrigin,
        answers: Sequence[OccurrencePrediction],
    ) -> PropagationProposalSet:
        """The proposals ``answers`` give for ``plan``, ranked where seeds overlap; pure.

        An answer about a seed is kept only at an occurrence that seed reaches, in a
        geometry the class admits, touching the frame.
        """
        by_occurrence = {answer.occurrence_id: answer for answer in answers}
        reaching: dict[UUID, list[Keyframe]] = {}
        for seed in plan.seeds:
            for occurrence in plan.reach[seed_object_id(seed)]:
                reaching.setdefault(occurrence.id, []).append(seed)
        proposals: list[PropagationProposal] = []
        discarded = 0
        for occurrence in plan.frames:
            answer = by_occurrence.get(occurrence.id)
            seeds = reaching.get(occurrence.id)
            if answer is None or not seeds:
                continue
            asset = plan.assets[occurrence.asset_id]
            regions = {one.object_id: one.region for one in answer.regions}
            rank = 0
            for seed in rank_seeds(occurrence.position, seeds):
                region = regions.get(seed_object_id(seed))
                if region is None:
                    continue
                geometry = region.geometry
                if geometry.type not in plan.admits or not geometry_intersects_asset(
                    geometry, width=asset.width, height=asset.height
                ):
                    discarded += 1
                    continue
                attributes = dict(plan.seed_labels[seed_object_id(seed)].attributes)
                proposals.append(
                    PropagationProposal(
                        id=propagation_proposal_id(
                            origin,
                            occurrence_id=occurrence.id,
                            position=occurrence.position,
                            asset_id=occurrence.asset_id,
                            content_hash=asset.content_hash,
                            seed_annotation_id=seed.annotation_id,
                            seed_occurrence_id=seed.occurrence_id,
                            rank=rank,
                            confidence=region.confidence,
                            geometry=geometry,
                            attributes=attributes,
                        ),
                        occurrence_id=occurrence.id,
                        position=occurrence.position,
                        asset_id=occurrence.asset_id,
                        content_hash=asset.content_hash,
                        seed_annotation_id=seed.annotation_id,
                        seed_occurrence_id=seed.occurrence_id,
                        rank=rank,
                        confidence=region.confidence,
                        geometry=geometry,
                        attributes=attributes,
                    )
                )
                rank += 1
        return PropagationProposalSet(
            origin=origin,
            proposals=tuple(proposals),
            skipped=plan.skipped,
            discarded=discarded,
            frames_run=len(answers),
        )

    def superseded(self, plan: PropagationPlan) -> bool:
        """Whether ``plan`` no longer holds: a seed is gone, moved or no longer judged, or a
        label of the class confirmed since it was made changes where a seed reaches.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            job = self._jobs.require_job(uow, plan.job_id)
            batch = self._jobs.require_open_batch(uow, job)
            try:
                for seed in plan.seeds:
                    _seed_label(
                        uow, self._annotations, job, batch.project_id, plan.sequence.source_id, seed
                    )
                overtaken = _overtaken(
                    uow,
                    job,
                    plan.sequence,
                    plan.direction,
                    plan.label_class,
                    plan.seeds,
                    plan.known,
                    plan.earlier_seeds,
                )
            except (*_SEED_GONE, InvalidSequenceRange):
                return True
        return any(one.id in overtaken for walk in plan.reach.values() for one in walk)

    def plan_refresh(
        self,
        job_id: UUID,
        origin: PropagationOrigin,
        proposals: Sequence[PropagationProposal],
        seeds: Sequence[Keyframe],
    ) -> PropagationRefreshPlan:
        """What rerunning ``origin`` after a correction asks; nothing is written.

        ``seeds`` are the object's keyframes now, as :class:`KeyframeService` read
        them after the correction, carried over the origin's range and direction.
        A label of the class accepted from the run, edited since and still on a
        judged frame is added to them, named or not.
        The affected occurrences are those whose ranked seeds differ from the
        origin's; each seed's reach is narrowed to them, so a session is asked only
        from a seed that reaches one to the farthest it reaches. Of ``proposals``,
        one already stored is left out, one at an unaffected occurrence its seed
        still reaches is carried, and the rest are superseded.

        Raises:
            ProposalMismatch: ``origin`` names another job, or a proposal is not,
                unchanged, one proposed against it.
            KeyframeClassMismatch: the seeds are of another class than the origin's.
            ProposalStale: the pinned version or the connection's model, revision
                or driver moved since the origin was made, or the range no longer
                holds one of the origin's seeds.
            Every refusal of :meth:`plan` for ``seeds``.
        """
        distinct = _distinct(proposals)
        _require_recognised(job_id, origin, distinct)
        plan = self._plan(job_id, seeds, origin.sequence, origin.direction, correcting=origin)
        if plan.label_class != origin.label_class:
            raise KeyframeClassMismatch(
                f"the seeds are {plan.label_class!r} and the run was {origin.label_class!r}; "
                "recompute one object, of one class"
            )
        if plan.schema_version != origin.schema_version:
            raise ProposalStale(
                f"the batch is pinned to schema version {plan.schema_version}, and the run was "
                f"made against version {origin.schema_version}; propose again"
            )
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            _require_model_current(uow, origin)
            occurrences = occurrences_in(
                uow.frame_occurrences.list(origin.sequence.source_id), origin.sequence
            )
            stored = _stored_ids(uow, distinct)
        held = {one.id for one in occurrences}
        if any(seed.occurrence_id not in held for seed in origin.seeds):
            raise ProposalStale("the run's range no longer holds every seed it had; propose again")

        affected = affected_occurrences(occurrences, origin.seeds, plan.seeds, origin.direction)
        changed = {one.id for one in affected}
        reach = {
            key: tuple(one for one in walk if one.id in changed) for key, walk in plan.reach.items()
        }
        reachable = {
            (seed.annotation_id, seed.occurrence_id): {
                one.id for one in plan.reach[seed_object_id(seed)]
            }
            for seed in plan.seeds
        }
        carried: list[PropagationProposal] = []
        superseded: list[UUID] = []
        for proposal in distinct:
            if proposal.id in stored:
                continue
            seed = (proposal.seed_annotation_id, proposal.seed_occurrence_id)
            if proposal.occurrence_id not in changed and proposal.occurrence_id in reachable.get(
                seed, set()
            ):
                carried.append(proposal)
            else:
                superseded.append(proposal.id)
        return PropagationRefreshPlan(
            plan=replace(plan, reach=reach, frames=_window(occurrences, plan.seeds, reach)),
            model_ref=origin.model_ref,
            affected=affected,
            carried=tuple(carried),
            superseded=tuple(superseded),
        )

    @classmethod
    def refreshed(
        cls,
        refresh: PropagationRefreshPlan,
        origin: PropagationOrigin,
        answers: Sequence[OccurrencePrediction],
    ) -> PropagationRefresh:
        """The rerun's proposals and the carried ones, all against ``origin``; pure.

        Raises:
            ProposalStale: a proposal is carried and the rerun's model reference is not
                the one the carried proposals were made by.
        """
        if refresh.carried and origin.model_ref != refresh.model_ref:
            raise ProposalStale(
                f"the connection now resolves to {origin.model_ref!r} and the run was made by "
                f"{refresh.model_ref!r}, so the frames not rerun cannot keep their answers; "
                "propose again"
            )
        fresh = cls.proposals(refresh.plan, origin, answers)
        carried = {old.id: _reissued(origin, old) for old in refresh.carried}
        return PropagationRefresh(
            proposals=fresh.model_copy(
                update={
                    "proposals": tuple(
                        sorted(
                            (*fresh.proposals, *carried.values()),
                            key=lambda one: (one.position, one.rank),
                        )
                    )
                }
            ),
            affected=tuple(one.id for one in refresh.affected),
            carried={old: new.id for old, new in carried.items()},
            superseded=refresh.superseded,
        )

    def accept(
        self,
        job_id: UUID,
        origin: PropagationOrigin,
        proposals: Sequence[PropagationProposal],
    ) -> PropagationAcceptance:
        """Store the selected proposals as reviewed model labels on their assets, all or none.

        Each proposal must be unchanged from what was proposed against ``origin``,
        at an occurrence its seed reaches in the origin's range and direction, with
        a rank no better than its seed's place there, at most one per asset, and
        still current: every seed's label at the revision named, the batch's pinned
        version, the connection's model, revision and recorded driver, each
        occurrence and its asset's content, a frame progress that takes a label, and
        no label already propagated onto the asset from any of the same or earlier seeds. Each
        is written through ``add`` under its proposal id with ``provenance="model"``,
        its inference record and its derivation (every seed, the occurrence, the
        algorithm, the direction and the rank), so its asset lands ``annotated``.
        One already stored counts as accepted and is not written again.

        Raises:
            ProposalMismatch: no proposal was selected, ``origin`` names another
                job, a proposal is not, unchanged, one proposed against it, is not
                where its seed reaches or claims a better rank than its seed has
                there, or two are on one asset.
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone, or the open batch has
                no pinned schema version.
            BatchNotFound: the batch is not in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            ProposalStale: a seed's label, the pinned version, the connection, an
                occurrence, an asset's content or a frame's progress moved, the
                range no longer holds the seeds, or the asset already holds a label
                propagated from one of these seeds or an earlier one.
            FrameOccurrenceNotFound: a seed's occurrence is gone.
            AnnotationNotFound: a seed's annotation is gone.
            AnnotationNotAtOccurrence: a seed's annotation sits on another asset.
            AssetNotInJob: the job does not carry a seed's asset.
            AssetNotJudged: a seed's asset is ``unannotated`` or ``pre_labeled``.
            AssetNotWritable: a seed's asset was skipped.
            InvalidAnnotation: a proposal does not satisfy the pinned version.
            StaleWrite: an asset moved between this call's read and its write.
        """
        selected = _distinct(proposals)
        if not selected:
            raise ProposalMismatch("no proposal was selected; select at least one to accept")
        _require_recognised(job_id, origin, selected)
        occupied: set[UUID] = set()
        for proposal in selected:
            if proposal.asset_id in occupied:
                raise ProposalMismatch(
                    f"two proposals are selected on asset {proposal.asset_id}; "
                    "accept one answer per frame"
                )
            occupied.add(proposal.asset_id)

        with self._workspace.unit_of_work() as uow:
            job, batch = self._jobs.require_writable_job(uow, job_id)
            self._jobs.hold_open_job(uow, job)
            assets = {one.asset_id for one in selected} | {s.asset_id for s in origin.seeds}
            job = self._jobs.with_progress(uow, job, assets)
            _require_origin_current(uow, self._annotations, job, batch, origin)
            _require_in_reach(uow, origin, selected)
            stored = _stored_ids(uow, selected)
            fresh = [one for one in selected if one.id not in stored]
            overtaken = _origin_overtaken(uow, job, origin) if fresh else set()
            for proposal in fresh:
                _require_proposal_current(uow, job, origin, proposal, overtaken)
            labels = [_annotation(origin, one) for one in fresh]
            written = self._annotations.add_accepted_in(uow, job, batch, labels) if labels else []

        if written:
            self._annotations.announce(job.id, batch.id, AnnotationOperation.ADD, written)
        return PropagationAcceptance(
            written=tuple(written), already_accepted=len(selected) - len(fresh)
        )

    def review(
        self,
        job_id: UUID,
        origin: PropagationOrigin,
        proposals: Sequence[PropagationProposal],
        rejected: Collection[UUID] = (),
    ) -> tuple[ProposalVerdict, ...]:
        """Where each distinct proposal stands, in input order; nothing is written or stored.

        ``accepted`` when a label is stored under the proposal's id, which wins over
        every other status. Otherwise ``stale`` when anything :meth:`accept` would
        refuse as ``PROPOSAL_STALE`` holds, or a seed is gone, moved or no longer
        judged; ``rejected`` when its id is in ``rejected``; else ``pending``. A
        rejection is the caller's and is never stored. A ``stale`` verdict names
        the causes found, in :class:`ProposalStaleReason` order: a seed names only
        the first of its rules it fails, and ``overtaken`` is not worked out once
        the range changed.

        Raises:
            ProposalMismatch: ``origin`` names another job, or a proposal is not,
                unchanged, one proposed against it, or is not where its seed reaches.
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone, or the open batch has
                no pinned schema version.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
        """
        distinct = _distinct(proposals)
        _require_recognised(job_id, origin, distinct)
        held = set(rejected)

        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            job = self._jobs.require_job(uow, job_id)
            batch = self._jobs.require_open_batch(uow, job)
            self._jobs.require_open_job(job)
            _pinned(batch)
            stored = _stored_ids(uow, distinct)
            shared = _origin_stale_reasons(uow, self._annotations, job, batch, origin, distinct)
            overtaken = (
                set()
                if ProposalStaleReason.RANGE_CHANGED in shared
                else _origin_overtaken(uow, job, origin)
            )
            reasons = {
                one.id: _in_order(
                    {*shared, *_proposal_stale_reasons(uow, job, origin, one, overtaken)}
                )
                for one in distinct
            }

        verdicts = []
        for one in distinct:
            status = proposal_status(
                accepted=one.id in stored, stale=bool(reasons[one.id]), rejected=one.id in held
            )
            stale = reasons[one.id] if status is ProposalStatus.STALE else ()
            verdicts.append(ProposalVerdict(one.id, status, stale))
        return tuple(verdicts)


def _require_seed_list(seeds: Sequence[Keyframe]) -> tuple[Keyframe, ...]:
    if not seeds:
        raise InvalidSequenceRequest("a propagation is seeded by at least one keyframe")
    if len(seeds) > MAX_SEQUENCE_SEEDS:
        raise SequenceLimitExceeded(f"{len(seeds)} seeds is over the limit of {MAX_SEQUENCE_SEEDS}")
    named = [(seed.occurrence_id, seed.annotation_id) for seed in seeds]
    if len(set(named)) != len(named):
        raise InvalidSequenceRequest("a keyframe is named twice among the seeds")
    for seed in seeds:
        if seed.geometry_type not in _SEEDABLE:
            raise InvalidSequenceRequest(
                f"a {seed.geometry_type.value} keyframe cannot seed a propagation; only a box "
                "or a mask does"
            )
    return tuple(sorted(seeds, key=seed_order))


def _pinned(batch: Batch) -> int:
    if batch.schema_version is None:
        raise WorkspaceCorrupt(f"open batch {batch.id} has no pinned schema version")
    return batch.schema_version


def _range(
    uow: UnitOfWork, project_id: UUID, sequence: SequenceRange
) -> tuple[FrameOccurrence, ...]:
    source = uow.sources.get(sequence.source_id)
    if source is None or source.project_id != project_id:
        raise SourceNotFound(f"no source {sequence.source_id} in project {project_id}")
    if source.kind is SourceKind.POINT_CLOUD_SEQUENCE:
        raise UnsupportedMedia(
            f"source {source.id} is a point-cloud sequence, and propagation reads pixels"
        )
    if source.kind not in (SourceKind.VIDEO, SourceKind.IMAGE_SEQUENCE):
        raise SourceNotSequence(
            f"source {source.id} is a {source.kind.value}, and only a video or an image "
            "sequence has ordered frames to propagate through"
        )
    return occurrences_in(uow.frame_occurrences.list(source.id), sequence)


def _occurrence(uow: UnitOfWork, project_id: UUID, occurrence_id: UUID) -> FrameOccurrence:
    occurrence = uow.frame_occurrences.get(occurrence_id)
    source = None if occurrence is None else uow.sources.get(occurrence.source_id)
    if occurrence is None or source is None or source.project_id != project_id:
        raise FrameOccurrenceNotFound(
            f"no frame occurrence {occurrence_id} in project {project_id}"
        )
    return occurrence


def _seed_label(
    uow: UnitOfWork,
    annotations: AnnotationService,
    job: AnnotationJob,
    project_id: UUID,
    source_id: UUID,
    seed: Keyframe,
) -> Annotation:
    occurrence = _occurrence(uow, project_id, seed.occurrence_id)
    if occurrence.source_id != source_id:
        raise KeyframeSourceMismatch(
            f"seed occurrence {occurrence.id} belongs to source {occurrence.source_id}, and "
            f"the range to source {source_id}; propagate through one sequence"
        )
    annotation = annotations.require_annotation(uow, seed.annotation_id)
    require_keyframe_at_occurrence(job, occurrence, annotation)
    if annotation_revision(annotation) != seed.revision:
        raise ProposalStale(
            f"annotation {annotation.id} changed since keyframe {seed.occurrence_id} was "
            "read; read the keyframe again"
        )
    return annotation


def _seed_labels(
    uow: UnitOfWork,
    annotations: AnnotationService,
    job: AnnotationJob,
    project_id: UUID,
    sequence: SequenceRange,
    seeds: Sequence[Keyframe],
) -> dict[UUID, Annotation]:
    labels: dict[UUID, Annotation] = {}
    for seed in seeds:
        label = _seed_label(uow, annotations, job, project_id, sequence.source_id, seed)
        if label.label_class != seeds[0].label_class:
            raise KeyframeClassMismatch(
                f"annotation {label.id} is {label.label_class!r} and the first seed is "
                f"{seeds[0].label_class!r}; propagate one object, of one class"
            )
        labels[seed_object_id(seed)] = label
    return labels


def _proposable(job: AnnotationJob, occurrence: FrameOccurrence) -> bool:
    try:
        require_judged_asset(job, occurrence.asset_id)
    except (AssetNotInJob, AssetNotWritable, AssetNotJudged):
        return False
    return True


def _skipped(job: AnnotationJob, occurrence: FrameOccurrence) -> SkippedOccurrence:
    return SkippedOccurrence(
        occurrence_id=occurrence.id,
        position=occurrence.position,
        asset_id=occurrence.asset_id,
        progress=job.progress.get(occurrence.asset_id),
    )


def _window(
    occurrences: Sequence[FrameOccurrence],
    seeds: Sequence[Keyframe],
    reach: Mapping[UUID, tuple[FrameOccurrence, ...]],
) -> tuple[FrameOccurrence, ...]:
    positions: list[int] = []
    for seed in seeds:
        walk = reach[seed_object_id(seed)]
        if walk:
            positions.extend((seed.position, walk[0].position, walk[-1].position))
    if not positions:
        return ()
    low, high = min(positions), max(positions)
    return tuple(one for one in occurrences if low <= one.position <= high)


def _assets(uow: UnitOfWork, frames: Sequence[FrameOccurrence]) -> dict[UUID, Asset]:
    assets: dict[UUID, Asset] = {}
    for occurrence in frames:
        if occurrence.asset_id in assets:
            continue
        asset = uow.assets.get(occurrence.asset_id)
        if asset is None:
            raise WorkspaceCorrupt(
                f"occurrence {occurrence.id} points at asset {occurrence.asset_id}, "
                "which does not exist"
            )
        assets[asset.id] = require_image(asset)
    return assets


def _size(asset: Asset) -> tuple[int, int]:
    if asset.width is None or asset.height is None:
        raise WorkspaceCorrupt(f"image asset {asset.id} records no pixel size")
    return asset.width, asset.height


def _seed_geometry(label: Annotation) -> SeedGeometry:
    geometry = label.geometry
    if not isinstance(geometry, BboxGeometry | MaskGeometry):
        raise InvalidSequenceRequest(
            f"a {geometry.type.value} keyframe cannot seed a propagation; only a box or a mask does"
        )
    return geometry


def _on_frame(occurrence_id: UUID, geometry: SeedGeometry, size: tuple[int, int]) -> SeedGeometry:
    width, height = size
    if isinstance(geometry, BboxGeometry):
        geometry = clipped_to_asset(geometry, width=width, height=height) or geometry
    require_seed_on_frame(occurrence_id, geometry, width=width, height=height)
    return geometry


def _distinct(proposals: Sequence[PropagationProposal]) -> list[PropagationProposal]:
    return list({proposal.id: proposal for proposal in proposals}.values())


def _require_recognised(
    job_id: UUID, origin: PropagationOrigin, proposals: list[PropagationProposal]
) -> None:
    if origin.job_id != job_id:
        raise ProposalMismatch(
            f"these proposals were made for job {origin.job_id}, not job {job_id}; "
            "accept them in the job they were proposed for"
        )
    seeds = {(seed.annotation_id, seed.occurrence_id) for seed in origin.seeds}
    for proposal in proposals:
        if (
            proposal.seed_annotation_id,
            proposal.seed_occurrence_id,
        ) not in seeds or not propagation_proposal_matches(origin, proposal):
            raise ProposalMismatch(
                f"proposal {proposal.id} is not one that was proposed against this origin; "
                "accept proposals unchanged and edit the labels afterwards, or propose again"
            )


def _stored_ids(uow: UnitOfWork, proposals: Sequence[PropagationProposal]) -> set[UUID]:
    return {
        annotation.id
        for asset_id in {proposal.asset_id for proposal in proposals}
        for annotation in uow.annotations.list(asset_id)
    }


def _require_origin_current(
    uow: UnitOfWork,
    annotations: AnnotationService,
    job: AnnotationJob,
    batch: Batch,
    origin: PropagationOrigin,
) -> None:
    if batch.schema_version != origin.schema_version:
        raise ProposalStale(
            f"batch {batch.name!r} is pinned to schema version {batch.schema_version}, and "
            f"these proposals were made against version {origin.schema_version}; propose again"
        )
    for seed in origin.seeds:
        _seed_label(uow, annotations, job, batch.project_id, origin.sequence.source_id, seed)
    _require_model_current(uow, origin)


def _require_model_current(uow: UnitOfWork, origin: PropagationOrigin) -> None:
    connection = uow.inference_connections.get(origin.connection_id)
    if connection is None:
        raise ProposalStale(
            f"connection {origin.connection_id} no longer exists, so the model these "
            "proposals came from cannot be confirmed; propose again"
        )
    if (connection.model_id, connection.model_revision, connection.recorded_runtime) != (
        origin.model_id,
        origin.model_revision,
        origin.runtime,
    ):
        raise ProposalStale(
            f"connection {connection.name!r} no longer runs the model these proposals came "
            f"from ({origin.model_id}@{origin.model_revision}); propose again"
        )


def _require_proposal_current(
    uow: UnitOfWork,
    job: AnnotationJob,
    origin: PropagationOrigin,
    proposal: PropagationProposal,
    overtaken: set[UUID],
) -> None:
    reasons = _proposal_stale_reasons(uow, job, origin, proposal, overtaken)
    if not reasons:
        return
    reason = reasons[0]
    if reason is ProposalStaleReason.FRAME_CHANGED:
        message = (
            f"occurrence {proposal.occurrence_id} is gone or its asset's content changed "
            "since this proposal was made; propose again"
        )
    elif reason is ProposalStaleReason.FRAME_SETTLED:
        message = (
            f"the frame at position {proposal.position} no longer takes a label in this job; "
            "propose again"
        )
    elif reason is ProposalStaleReason.OVERTAKEN:
        message = (
            f"a label of {origin.label_class!r} confirmed since this run changes where its seeds "
            f"reach at position {proposal.position}; recompute with the keyframes as they are now"
        )
    else:
        message = (
            f"asset {proposal.asset_id} already holds a label propagated from a "
            "keyframe of this object; this answer stays a suggestion"
        )
    raise ProposalStale(message)


def _proposal_stale_reasons(
    uow: UnitOfWork,
    job: AnnotationJob,
    origin: PropagationOrigin,
    proposal: PropagationProposal,
    overtaken: set[UUID],
) -> list[ProposalStaleReason]:
    """The causes, in :class:`ProposalStaleReason` order, that ``proposal`` alone is stale."""
    reasons: list[ProposalStaleReason] = []
    occurrence = uow.frame_occurrences.get(proposal.occurrence_id)
    asset = uow.assets.get(proposal.asset_id)
    if (
        occurrence is None
        or occurrence.source_id != origin.sequence.source_id
        or (occurrence.position, occurrence.asset_id) != (proposal.position, proposal.asset_id)
        or asset is None
        or asset.content_hash != proposal.content_hash
    ):
        reasons.append(ProposalStaleReason.FRAME_CHANGED)
    if occurrence is not None and not _proposable(job, occurrence):
        reasons.append(ProposalStaleReason.FRAME_SETTLED)
    if proposal.occurrence_id in overtaken:
        reasons.append(ProposalStaleReason.OVERTAKEN)
    for label in uow.annotations.list(proposal.asset_id):
        record = label.derivation
        if (
            label.id != proposal.id
            and record is not None
            and record.kind is DerivationKind.PROPAGATION
            and origin.lineage & {seed.annotation_id for seed in record.seeds}
        ):
            reasons.append(ProposalStaleReason.ALREADY_PROPAGATED)
            break
    return reasons


def _origin_stale_reasons(
    uow: UnitOfWork,
    annotations: AnnotationService,
    job: AnnotationJob,
    batch: Batch,
    origin: PropagationOrigin,
    proposals: Sequence[PropagationProposal],
) -> set[ProposalStaleReason]:
    """The causes found that make each of ``origin``'s proposals stale, as ``accept`` checks.

    Each seed contributes the first of its rules it fails.

    Raises:
        ProposalMismatch: a proposal is off its seed's reach, as :func:`_require_in_reach`.
    """
    reasons: set[ProposalStaleReason] = set()
    try:
        _require_in_reach(uow, origin, proposals)
    except ProposalStale:
        reasons.add(ProposalStaleReason.RANGE_CHANGED)
    if batch.schema_version != origin.schema_version:
        reasons.add(ProposalStaleReason.SCHEMA_CHANGED)
    for seed in origin.seeds:
        try:
            _seed_label(uow, annotations, job, batch.project_id, origin.sequence.source_id, seed)
        except ProposalStale:
            reasons.add(ProposalStaleReason.SEED_EDITED)
        except (AnnotationNotFound, AnnotationNotAtOccurrence, FrameOccurrenceNotFound):
            reasons.add(ProposalStaleReason.SEED_DELETED)
        except (AssetNotInJob, AssetNotJudged, AssetNotWritable):
            reasons.add(ProposalStaleReason.SEED_UNJUDGED)
    try:
        _require_model_current(uow, origin)
    except ProposalStale:
        reasons.add(ProposalStaleReason.MODEL_CHANGED)
    return reasons


def _in_order(reasons: Collection[ProposalStaleReason]) -> tuple[ProposalStaleReason, ...]:
    return tuple(one for one in ProposalStaleReason if one in reasons)


def _require_in_reach(
    uow: UnitOfWork, origin: PropagationOrigin, proposals: Sequence[PropagationProposal]
) -> None:
    """Refuse a proposal its seed does not reach in the origin's range and direction.

    Raises:
        ProposalStale: the range no longer holds its ends or the seeds' occurrences.
        ProposalMismatch: a proposal is off its seed's reach, or claims a rank
            better than its seed's place among the seeds reaching that occurrence.
    """
    sequence = origin.sequence
    try:
        occurrences = occurrences_in(uow.frame_occurrences.list(sequence.source_id), sequence)
    except InvalidSequenceRange as error:
        raise ProposalStale(f"the origin's range no longer holds: {error}") from error
    held = {one.id for one in occurrences}
    if any(seed.occurrence_id not in held for seed in origin.seeds):
        raise ProposalStale("the origin's range no longer holds every seed; propose again")
    reach = propagation_reach(occurrences, origin.seeds, origin.direction)
    reaching: dict[UUID, list[Keyframe]] = {}
    for seed in origin.seeds:
        for occurrence in reach[seed_object_id(seed)]:
            reaching.setdefault(occurrence.id, []).append(seed)
    for proposal in proposals:
        ranked = rank_seeds(proposal.position, reaching.get(proposal.occurrence_id, []))
        place = next(
            (
                at
                for at, seed in enumerate(ranked)
                if (seed.annotation_id, seed.occurrence_id)
                == (proposal.seed_annotation_id, proposal.seed_occurrence_id)
            ),
            None,
        )
        if place is None or proposal.rank > place:
            raise ProposalMismatch(
                f"proposal {proposal.id} at position {proposal.position} is not where its seed "
                f"reaches {origin.direction.value} in positions {sequence.start}..{sequence.end}, "
                "or claims a rank its seed does not hold there; propose again"
            )


def _others(
    uow: UnitOfWork,
    job: AnnotationJob,
    occurrences: Sequence[FrameOccurrence],
    label_class: str,
    seeds: Sequence[Keyframe],
    earlier_seeds: Collection[UUID],
) -> list[Keyframe]:
    """Confirmed labels of ``label_class`` at ``occurrences`` that are not ``seeds``.

    A label propagated from one of the seeds, or an earlier one, and not edited since is
    the object's own answer, not a correction, and is left out.
    """
    seed_ids = {seed.annotation_id for seed in seeds}
    lineage = seed_ids.union(earlier_seeds)
    labels: dict[UUID, list[Annotation]] = {}
    found: list[Keyframe] = []
    for occurrence in occurrences:
        try:
            require_keyframe_asset(job, occurrence.asset_id)
        except (AssetNotInJob, AssetNotJudged, AssetNotWritable):
            continue
        if occurrence.asset_id not in labels:
            labels[occurrence.asset_id] = uow.annotations.list(occurrence.asset_id)
        for label in labels[occurrence.asset_id]:
            record = label.derivation
            if label.label_class != label_class or label.id in seed_ids:
                continue
            if (
                record is not None
                and record.kind is DerivationKind.PROPAGATION
                and lineage & {seed.annotation_id for seed in record.seeds}
                and not edited_since_derived(label)
            ):
                continue
            found.append(
                Keyframe(
                    source_id=occurrence.source_id,
                    occurrence_id=occurrence.id,
                    position=occurrence.position,
                    asset_id=occurrence.asset_id,
                    annotation_id=label.id,
                    label_class=label.label_class,
                    geometry_type=label.geometry.type,
                    revision=annotation_revision(label),
                )
            )
    return found


def _corrections(
    uow: UnitOfWork,
    annotations: AnnotationService,
    job: AnnotationJob,
    occurrences: Sequence[FrameOccurrence],
    origin: PropagationOrigin,
    seeds: Sequence[Keyframe],
) -> list[Keyframe]:
    """The labels accepted from ``origin``'s lineage and edited since, one keyframe each.

    One in ``origin.known`` or already among ``seeds`` is left out; one that was
    already a seed of ``origin`` is not, so leaving it out of ``seeds`` cannot drop it.
    """
    found: dict[UUID, Keyframe] = {}
    for one in _others(uow, job, occurrences, origin.label_class, seeds, origin.earlier_seeds):
        if one.annotation_id in origin.known:
            continue
        label = annotations.require_annotation(uow, one.annotation_id)
        record = label.derivation
        if (
            record is None
            or record.kind is not DerivationKind.PROPAGATION
            or not origin.lineage & {seed.annotation_id for seed in record.seeds}
            or not edited_since_derived(label)
        ):
            continue
        if one.annotation_id not in found or one.occurrence_id == record.occurrence_id:
            found[one.annotation_id] = one
    return list(found.values())


def _overtaken(
    uow: UnitOfWork,
    job: AnnotationJob,
    sequence: SequenceRange,
    direction: PropagationDirection,
    label_class: str,
    seeds: Sequence[Keyframe],
    known: Collection[UUID],
    earlier_seeds: Collection[UUID],
) -> set[UUID]:
    """The occurrences whose reach a label confirmed since ``known`` was read changes.

    Raises:
        InvalidSequenceRange: the range no longer holds its ends.
    """
    occurrences = occurrences_in(uow.frame_occurrences.list(sequence.source_id), sequence)
    job = JobService.with_progress(uow, job, {one.asset_id for one in occurrences})
    added = [
        one
        for one in _others(uow, job, occurrences, label_class, seeds, earlier_seeds)
        if one.annotation_id not in known
    ]
    if not added:
        return set()
    return {one.id for one in affected_occurrences(occurrences, seeds, [*seeds, *added], direction)}


def _origin_overtaken(uow: UnitOfWork, job: AnnotationJob, origin: PropagationOrigin) -> set[UUID]:
    return _overtaken(
        uow,
        job,
        origin.sequence,
        origin.direction,
        origin.label_class,
        origin.seeds,
        set(origin.known),
        origin.earlier_seeds,
    )


def _reissued(origin: PropagationOrigin, proposal: PropagationProposal) -> PropagationProposal:
    fields = {name: getattr(proposal, name) for name in type(proposal).model_fields if name != "id"}
    return proposal.model_copy(update={"id": propagation_proposal_id(origin, **fields)})


def _annotation(origin: PropagationOrigin, proposal: PropagationProposal) -> Annotation:
    label = Annotation(
        id=proposal.id,
        asset_id=proposal.asset_id,
        label_class=origin.label_class,
        schema_version=origin.schema_version,
        geometry=proposal.geometry,
        attributes=dict(proposal.attributes),
        provenance="model",
        model_ref=origin.model_ref,
        confidence=proposal.confidence,
        inference=InferenceProvenance(
            model_id=origin.model_id,
            model_revision=origin.model_revision,
            task=_TASK_OF.get(proposal.geometry.type),
            runtime=origin.runtime,
        ),
    )
    return derived(
        label,
        kind=DerivationKind.PROPAGATION,
        proposal_id=proposal.id,
        occurrence_id=proposal.occurrence_id,
        seeds=tuple(keyframe_seed(seed) for seed in origin.seeds),
        algorithm=origin.algorithm,
        parameters={"direction": origin.direction.value, "rank": proposal.rank},
    )
