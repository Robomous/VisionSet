"""Scoped missing-object discovery: eligibility, typed refusals, revisions and repeat runs."""

from __future__ import annotations

import random
from collections.abc import Iterator, Sequence
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from tests.kernel.test_missing_annotations import CAR, VAN, World, _box, _said

from visionset.kernel import (
    AssetNotFound,
    AssetNotInBatch,
    BatchNotFound,
    DiscoveryScopeNotReady,
    DiscoveryScopeStale,
    EmptyDiscoveryScope,
    FrameOccurrenceNotFound,
    LabelClassNotInSchema,
    ProjectNotFound,
    ReleaseNotFound,
)
from visionset.kernel.domain import (
    DISCOVERY_MODES,
    Annotation,
    AssetProgress,
    BatchState,
    DatasetMember,
    DiscoveryMode,
    DiscoveryScope,
    DiscoveryScopeKind,
    FrameOccurrence,
    GeometryType,
    LabelClass,
    MissingEvidence,
    MissingKind,
    MissingRegion,
    ScopedMissingReport,
    SuspectPrediction,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    JobService,
    ProjectService,
    QualityService,
    ReleaseService,
    SchemaService,
    WorkspaceService,
)

BUS = LabelClass(name="bus", geometries=(GeometryType.BBOX,))


class Scoped(World):
    """One clip batch of two frames: ``labeled`` holds a car, ``empty`` was confirmed empty."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        self.batch_id, (self.labeled, self.empty) = self.clip([0, 1])
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)

    def open(self) -> UUID:
        self.batches.approve(self.batch_id, None)
        self.batches.start(self.batch_id)
        (job,) = self.batches.jobs(self.batch_id)
        self.jobs.start(job.id)
        self.write(job.id, self.labeled, "car", 4)
        self.jobs.mark(job.id, self.empty.asset_id, AssetProgress.ANNOTATED)
        return job.id

    def write(self, job_id: UUID, at: FrameOccurrence, label_class: str, x: float) -> None:
        AnnotationService(self.workspace).add(
            job_id,
            [
                Annotation(
                    asset_id=at.asset_id,
                    label_class=label_class,
                    schema_version=1,
                    geometry=_box(x),
                    provenance="human",
                )
            ],
        )
        self.jobs.mark(job_id, at.asset_id, AssetProgress.ANNOTATED)

    def complete(self) -> None:
        self.open()
        self.batches.finish(self.batch_id)

    def discover(
        self,
        scope: DiscoveryScope,
        predictions: Sequence[SuspectPrediction] = (),
        *,
        negatives: Sequence[MissingRegion] = (),
        project_id: UUID | None = None,
        **expected: object,
    ) -> ScopedMissingReport:
        evidence = MissingEvidence(predictions=tuple(predictions), negatives=tuple(negatives))
        return QualityService(self.workspace).assess_scoped_missing_annotations(
            project_id or self.project.id,
            scope,
            evidence,
            **expected,  # type: ignore[arg-type]
        )

    def missed(self) -> list[SuspectPrediction]:
        return [
            _said(self.labeled.asset_id, "car", _box(40), n=1),
            _said(self.empty.asset_id, "car", _box(40), n=2),
        ]


@pytest.fixture
def scoped(tmp_path: Path) -> Iterator[Scoped]:
    made = Scoped(tmp_path)
    yield made
    made.workspace.close()


def test_every_batch_state_is_classified_and_only_a_draft_is_refused() -> None:
    assert set(DISCOVERY_MODES) == set(BatchState)
    assert [state for state, mode in DISCOVERY_MODES.items() if mode is None] == [BatchState.DRAFT]


def test_a_scope_takes_only_its_kinds_fields_and_is_canonical() -> None:
    first, second = UUID(int=2), UUID(int=1)
    assert DiscoveryScope.selection(uuid4(), [first, second, first]).asset_ids == (second, first)
    with pytest.raises(ValidationError):
        DiscoveryScope(kind=DiscoveryScopeKind.BATCH, batch_id=uuid4(), asset_ids=(first,))
    with pytest.raises(ValidationError):
        DiscoveryScope(kind=DiscoveryScopeKind.RELEASE)
    with pytest.raises(ValidationError):
        DiscoveryScope(kind=DiscoveryScopeKind.ASSET, asset_id=first, release_id=second)


def test_an_open_batch_is_editable_and_a_completed_one_diagnostic(scoped: Scoped) -> None:
    scoped.open()
    opened = scoped.discover(DiscoveryScope.batch(scoped.batch_id), scoped.missed())
    assert (opened.mode, opened.schema_version, opened.report.subject_id) == (
        DiscoveryMode.EDITABLE,
        1,
        str(scoped.batch_id),
    )
    assert [one.kind for one in opened.report.suggestions] == [
        MissingKind.MISSING,
        MissingKind.REVIEWED_NEGATIVE,
    ]
    scoped.batches.finish(scoped.batch_id)
    closed = scoped.discover(DiscoveryScope.batch(scoped.batch_id), scoped.missed())
    assert closed.mode is DiscoveryMode.DIAGNOSTIC
    assert closed.report == opened.report
    assert closed.scope_revision != opened.scope_revision


def test_a_lone_asset_is_diagnostic_and_judged_by_the_same_rule(scoped: Scoped) -> None:
    scoped.open()
    lone = scoped.discover(DiscoveryScope.asset(scoped.labeled.asset_id), scoped.missed())
    assert lone.mode is DiscoveryMode.DIAGNOSTIC
    assert (lone.report.count, lone.outside_scope, lone.report.labeled_assets) == (1, 1, 1)
    at = scoped.discover(
        DiscoveryScope.asset(scoped.labeled.asset_id, [scoped.labeled.id]),
        [_said(scoped.labeled.id, "car", _box(40), n=1)],
    )
    assert [one.unit_id for one in at.report.suggestions] == [scoped.labeled.id]


def test_a_release_is_diagnostic_on_its_frozen_labels_and_stays_unchanged(
    scoped: Scoped,
) -> None:
    scoped.complete()
    DatasetService(scoped.workspace).promote(scoped.batch_id)
    releases = ReleaseService(scoped.workspace)
    release = releases.publish(scoped.dataset_id, "v1")
    before = (releases.get(release.id), releases.manifest(release.id))
    with scoped.workspace.unit_of_work() as uow:
        (live,) = uow.annotations.list(scoped.labeled.asset_id)
        uow.annotations.delete(live.id)

    report = scoped.discover(DiscoveryScope.release(release.id), scoped.missed())
    assert report.mode is DiscoveryMode.DIAGNOSTIC
    assert report.report.subject_id == str(release.id)
    assert [(one.asset_id, one.kind) for one in report.report.suggestions] == [
        (scoped.labeled.asset_id, MissingKind.MISSING),
        (scoped.empty.asset_id, MissingKind.REVIEWED_NEGATIVE),
    ]
    assert (releases.get(release.id), releases.manifest(release.id)) == before
    assert releases.verify(release.id).ok


def test_out_of_project_and_out_of_workspace_scopes_read_as_not_found(
    scoped: Scoped, tmp_path: Path
) -> None:
    scoped.open()
    other = ProjectService(scoped.workspace).create("other")
    SchemaService(scoped.workspace).create_version(other.id, [CAR, VAN])
    foreign = WorkspaceService.init(tmp_path / "elsewhere")
    try:
        project = ProjectService(foreign).create("foreign")
        with pytest.raises(BatchNotFound):
            QualityService(foreign).assess_scoped_missing_annotations(
                project.id, DiscoveryScope.batch(scoped.batch_id)
            )
    finally:
        foreign.close()
    with pytest.raises(ProjectNotFound):
        scoped.discover(DiscoveryScope.batch(scoped.batch_id), project_id=uuid4())
    with pytest.raises(BatchNotFound):
        scoped.discover(DiscoveryScope.batch(scoped.batch_id), project_id=other.id)
    with pytest.raises(AssetNotFound):
        scoped.discover(DiscoveryScope.asset(scoped.labeled.asset_id), project_id=other.id)
    with pytest.raises(FrameOccurrenceNotFound):
        scoped.discover(DiscoveryScope.asset(scoped.labeled.asset_id, [scoped.empty.id]))
    with pytest.raises(ReleaseNotFound):
        scoped.discover(DiscoveryScope.release(uuid4()))


def test_a_release_of_another_project_reads_as_not_found(scoped: Scoped) -> None:
    other = ProjectService(scoped.workspace).create("other")
    SchemaService(scoped.workspace).create_version(other.id, [CAR, VAN])
    (frame,) = clip_in(scoped, other.id)
    other_dataset = ProjectService(scoped.workspace).get_dataset(other.id)
    with scoped.workspace.unit_of_work() as uow:
        uow.dataset_members.add(DatasetMember(dataset_id=other_dataset.id, asset_id=frame.asset_id))
    release = ReleaseService(scoped.workspace).publish(other_dataset.id, "v1")
    with pytest.raises(ReleaseNotFound):
        scoped.discover(DiscoveryScope.release(release.id))
    assert scoped.discover(DiscoveryScope.release(release.id), project_id=other.id).project_id == (
        other.id
    )


def clip_in(scoped: Scoped, project_id: UUID) -> list[FrameOccurrence]:
    home = scoped.project
    scoped.project = ProjectService(scoped.workspace).get(project_id)
    try:
        return scoped.clip([9])[1]
    finally:
        scoped.project = home


def test_a_selection_outside_its_batch_is_refused(scoped: Scoped) -> None:
    scoped.open()
    _, (stray,) = scoped.clip([9])
    with pytest.raises(AssetNotInBatch):
        scoped.discover(DiscoveryScope.selection(scoped.batch_id, [stray.asset_id]))
    with pytest.raises(FrameOccurrenceNotFound):
        scoped.discover(DiscoveryScope.selection(scoped.batch_id, occurrence_ids=[stray.id]))
    with pytest.raises(FrameOccurrenceNotFound):
        scoped.discover(DiscoveryScope.selection(scoped.batch_id, occurrence_ids=[uuid4()]))


def test_a_foreign_occurrence_and_an_unknown_one_are_indistinguishable(scoped: Scoped) -> None:
    scoped.open()
    other = ProjectService(scoped.workspace).create("other")
    SchemaService(scoped.workspace).create_version(other.id, [CAR, VAN])
    (foreign,) = clip_in(scoped, other.id)

    refused = []
    for occurrence_id in (foreign.id, uuid4()):
        with pytest.raises(FrameOccurrenceNotFound) as caught:
            scoped.discover(
                DiscoveryScope.selection(scoped.batch_id, occurrence_ids=[occurrence_id])
            )
        assert str(occurrence_id) not in str(caught.value)
        refused.append((ERROR_CODES[type(caught.value)], str(caught.value)))
    assert refused[0] == refused[1]


def test_evidence_outside_a_selection_is_counted_and_not_weighed(scoped: Scoped) -> None:
    scoped.open()
    _, (stray,) = scoped.clip([9])
    report = scoped.discover(
        DiscoveryScope.selection(scoped.batch_id, occurrence_ids=[scoped.labeled.id]),
        [
            *scoped.missed(),
            _said(stray.asset_id, "car", _box(40), n=3),
            _said(scoped.labeled.id, "car", _box(40), n=4),
        ],
        negatives=[MissingRegion(unit_id=scoped.empty.id)],
    )
    assert (report.outside_scope, report.report.predictions, report.report.negatives) == (4, 1, 0)
    assert [one.unit_id for one in report.report.suggestions] == [scoped.labeled.id]
    assert report.report.labeled_assets == 1


def test_a_draft_batch_is_not_ready(scoped: Scoped) -> None:
    for scope in (
        DiscoveryScope.batch(scoped.batch_id),
        DiscoveryScope.selection(scoped.batch_id, [scoped.labeled.asset_id]),
    ):
        with pytest.raises(DiscoveryScopeNotReady) as caught:
            scoped.discover(scope)
        assert ERROR_CODES[type(caught.value)] == "DISCOVERY_SCOPE_NOT_READY"


def test_an_empty_selection_is_refused_and_empty_evidence_is_an_empty_report(
    scoped: Scoped,
) -> None:
    scoped.open()
    with pytest.raises(EmptyDiscoveryScope) as caught:
        scoped.discover(DiscoveryScope.selection(scoped.batch_id))
    assert ERROR_CODES[type(caught.value)] == "EMPTY_DISCOVERY_SCOPE"
    report = scoped.discover(DiscoveryScope.batch(scoped.batch_id))
    assert (report.report.count, report.report.predictions, report.outside_scope) == (0, 0, 0)
    assert (report.report.labeled_assets, report.report.reviewed_empty_assets) == (1, 1)


def test_a_class_outside_the_pin_and_an_expected_pin_that_moved_are_refused(
    scoped: Scoped,
) -> None:
    scoped.complete()
    SchemaService(scoped.workspace).create_version(scoped.project.id, [CAR, VAN, BUS])
    bus = [_said(scoped.labeled.asset_id, "bus", _box(40), n=1)]
    with pytest.raises(LabelClassNotInSchema):
        scoped.discover(DiscoveryScope.batch(scoped.batch_id), bus)
    assert scoped.discover(DiscoveryScope.asset(scoped.labeled.asset_id), bus).schema_version == 2
    with pytest.raises(DiscoveryScopeStale) as caught:
        scoped.discover(DiscoveryScope.batch(scoped.batch_id), expected_schema_version=2)
    assert ERROR_CODES[type(caught.value)] == "DISCOVERY_SCOPE_STALE"
    scoped.discover(DiscoveryScope.batch(scoped.batch_id), expected_schema_version=1)


def test_repeated_discovery_is_byte_identical_in_any_input_order(scoped: Scoped) -> None:
    scoped.open()
    predictions = [
        _said(one.asset_id, label_class, _box(x), n=n, model=model)
        for n, (one, label_class, x, model) in enumerate(
            (one, label_class, x, model)
            for one in (scoped.labeled, scoped.empty)
            for label_class in ("car", "van")
            for x in (4, 30, 31)
            for model in ("a", "b")
        )
    ]
    first = scoped.discover(DiscoveryScope.batch(scoped.batch_id), predictions)
    shuffled = list(predictions)
    random.Random(3).shuffle(shuffled)
    again = scoped.discover(DiscoveryScope.batch(scoped.batch_id), shuffled)
    assert again.model_dump_json() == first.model_dump_json()


def test_an_accepted_suggestion_is_gone_and_moves_the_revision(scoped: Scoped) -> None:
    job_id = scoped.open()
    scope = DiscoveryScope.batch(scoped.batch_id)
    first = scoped.discover(scope, scoped.missed())
    assert first.report.missing_count == 1
    scoped.discover(scope, expected_revision=first.scope_revision)

    scoped.write(job_id, scoped.labeled, "car", 40)
    again = scoped.discover(scope, scoped.missed())
    assert (again.report.missing_count, again.report.tally.matched) == (0, 1)
    assert again.scope_revision != first.scope_revision
    assert again.evidence_revision == first.evidence_revision
    with pytest.raises(DiscoveryScopeStale):
        scoped.discover(scope, scoped.missed(), expected_revision=first.scope_revision)


def test_a_rejected_suggestion_passed_back_as_a_negative_reranks(scoped: Scoped) -> None:
    scoped.open()
    scope = DiscoveryScope.batch(scoped.batch_id)
    first = scoped.discover(scope, scoped.missed())
    rejected = MissingRegion(unit_id=scoped.labeled.asset_id, label_class="car", bbox=_box(40))
    again = scoped.discover(scope, scoped.missed(), negatives=[rejected])
    assert (again.report.missing_count, again.report.negative_count) == (0, 2)
    assert again.scope_revision == first.scope_revision
    assert again.evidence_revision != first.evidence_revision


def test_scoped_discovery_writes_nothing(scoped: Scoped) -> None:
    job_id = scoped.open()
    scoped.batches.finish(scoped.batch_id)
    DatasetService(scoped.workspace).promote(scoped.batch_id)
    release = ReleaseService(scoped.workspace).publish(scoped.dataset_id, "v1")

    def state() -> object:
        with scoped.workspace.unit_of_work() as uow:
            return (
                [
                    list(uow.annotations.list(one.asset_id))
                    for one in (scoped.labeled, scoped.empty)
                ],
                [uow.assets.get(one.asset_id) for one in (scoped.labeled, scoped.empty)],
                uow.annotation_jobs.get(job_id),
                uow.batches.get(scoped.batch_id),
                uow.datasets.list(),
                uow.dataset_members.list(scoped.dataset_id),
                uow.releases.list(),
            )

    before = state()
    for scope in (
        DiscoveryScope.batch(scoped.batch_id),
        DiscoveryScope.selection(scoped.batch_id, [scoped.labeled.asset_id]),
        DiscoveryScope.asset(scoped.empty.asset_id),
        DiscoveryScope.release(release.id),
    ):
        scoped.discover(scope, scoped.missed())
    assert state() == before
    assert ReleaseService(scoped.workspace).verify(release.id).ok


def _delete_label(scoped: Scoped, job_id: UUID) -> None:
    with scoped.workspace.unit_of_work() as uow:
        (label,) = uow.annotations.list(scoped.labeled.asset_id)
    AnnotationService(scoped.workspace).delete(job_id, [label.id])


def _change_review(scoped: Scoped, job_id: UUID) -> None:
    scoped.jobs.mark(job_id, scoped.empty.asset_id, AssetProgress.SKIPPED)


def _repin(scoped: Scoped, job_id: UUID) -> None:
    SchemaService(scoped.workspace).create_version(scoped.project.id, [CAR, VAN, BUS])
    scoped.batches.repin(scoped.batch_id)


def _change_membership(scoped: Scoped, job_id: UUID) -> None:
    _, (extra,) = scoped.clip([9])
    with scoped.workspace.unit_of_work() as uow:
        uow.add_batch_assets(scoped.batch_id, [extra.asset_id])


def _resize(scoped: Scoped, job_id: UUID) -> None:
    with scoped.workspace.unit_of_work() as uow:
        asset = uow.assets.get(scoped.labeled.asset_id)
        assert asset is not None
        uow.assets.update(asset.model_copy(update={"width": 640, "height": 480}))


def test_the_scope_revision_moves_with_what_a_run_read(scoped: Scoped) -> None:
    job_id = scoped.open()
    scope = DiscoveryScope.batch(scoped.batch_id)
    before = scoped.discover(scope)
    for change in (_delete_label, _change_review, _repin, _change_membership, _resize):
        change(scoped, job_id)
        with pytest.raises(DiscoveryScopeStale):
            scoped.discover(scope, expected_revision=before.scope_revision)
            pytest.fail(f"{change.__name__} went unnoticed")
        after = scoped.discover(scope)
        assert after.scope_revision != before.scope_revision, change.__name__
        before = after


def test_an_asset_scope_in_a_project_with_no_schema_is_not_ready(scoped: Scoped) -> None:
    bare = ProjectService(scoped.workspace).create("bare")
    (frame,) = clip_in(scoped, bare.id)
    with pytest.raises(DiscoveryScopeNotReady) as caught:
        scoped.discover(DiscoveryScope.asset(frame.asset_id), project_id=bare.id)
    assert ERROR_CODES[type(caught.value)] == "DISCOVERY_SCOPE_NOT_READY"
