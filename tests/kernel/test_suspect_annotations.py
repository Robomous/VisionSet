"""Suspect annotations: injected errors outrank clean controls, read-only and deterministic."""

from __future__ import annotations

import math
import random
from collections.abc import Iterator, Sequence
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from PIL import Image
from pydantic import ValidationError

from visionset.kernel import AssetNotInDataset, DatasetNotFound, InvalidSuspicionThresholds
from visionset.kernel.domain import (
    EVIDENCE_CAP,
    MAX_SUSPECT_PREDICTIONS,
    Annotation,
    AnnotationJob,
    AssetProgress,
    BboxGeometry,
    DatasetMember,
    FrameOccurrence,
    GeometryType,
    IncomingFrame,
    LabelClass,
    PolygonGeometry,
    SuspectAnnotationReport,
    SuspectKind,
    SuspectPrediction,
    SuspectPredictions,
    SuspicionThresholds,
    VideoMetadata,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    JobService,
    ProjectService,
    QualityService,
    SchemaService,
    SourceService,
    VideoImportService,
    WorkspaceService,
)

SIZE = (64, 48)
CAR = LabelClass(name="car", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
VAN = LabelClass(name="van", geometries=(GeometryType.BBOX,))
MODEL = "acme/detector@abc123"


def _jpeg(seed: int) -> bytes:
    width, height = SIZE
    pixels = bytes(
        channel
        for y in range(height)
        for x in range(width)
        for channel in ((x * 7 + seed * 13) % 256, (y * 5 + seed * 29) % 256, (seed * 47) % 256)
    )
    buffer = BytesIO()
    Image.frombytes("RGB", SIZE, pixels).save(buffer, format="JPEG", quality=95)
    return buffer.getvalue()


def _box(x: float, y: float = 4.0, w: float = 20.0, h: float = 20.0) -> BboxGeometry:
    return BboxGeometry(x=x, y=y, width=w, height=h)


class World:
    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.projects = ProjectService(self.workspace)
        self.project = self.projects.create("suspects")
        self.dataset_id = self.projects.get_dataset(self.project.id).id
        SchemaService(self.workspace).create_version(self.project.id, [CAR, VAN])
        self.imports = VideoImportService(self.workspace)

    def clip(self, seeds: Sequence[int]) -> tuple[UUID, list[FrameOccurrence]]:
        session = self.imports.start(
            self.project.id,
            display_name=f"clip-{uuid4()}.webm",
            metadata=VideoMetadata(
                width=SIZE[0],
                height=SIZE[1],
                fps=30.0,
                duration_seconds=float(len(seeds)),
                codec="vp9",
            ),
            extraction_fps=1.0,
            materializer="mediabunny/1.56.1",
            batch_name=f"clip {uuid4()}",
        )
        self.imports.append_frames(
            session.id,
            [
                IncomingFrame(
                    ordinal=ordinal,
                    requested_timestamp=float(ordinal),
                    source_timestamp=None,
                    width=SIZE[0],
                    height=SIZE[1],
                    content=BytesIO(_jpeg(seed)),
                )
                for ordinal, seed in enumerate(seeds)
            ],
        )
        batch = self.imports.commit(session.id)
        source_id = self.imports.get(session.id).source_id
        occurrences = sorted(
            SourceService(self.workspace).occurrences(source_id), key=lambda one: one.position
        )
        return batch.id, occurrences

    def members(self, seeds: Sequence[int]) -> list[UUID]:
        """One trunk member per distinct seed, in seed order."""
        _, occurrences = self.clip(seeds)
        assets = list(dict.fromkeys(one.asset_id for one in occurrences))
        with self.workspace.unit_of_work() as uow:
            for asset_id in assets:
                member = DatasetMember(dataset_id=self.dataset_id, asset_id=asset_id)
                uow.dataset_members.add(member)
        return assets

    def label(
        self, asset_id: UUID, label_class: str, geometry: object, *, model: bool = False
    ) -> Annotation:
        with self.workspace.unit_of_work() as uow:
            return uow.annotations.add(
                Annotation(
                    asset_id=asset_id,
                    label_class=label_class,
                    schema_version=1,
                    geometry=geometry,  # type: ignore[arg-type]
                    provenance="model" if model else "human",
                    model_ref=MODEL if model else None,
                )
            )

    def report(
        self,
        predictions: Sequence[SuspectPrediction] = (),
        thresholds: SuspicionThresholds | None = None,
    ) -> SuspectAnnotationReport:
        return QualityService(self.workspace).assess_suspect_annotations(
            self.dataset_id, SuspectPredictions(predictions=tuple(predictions)), thresholds
        )


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def _said(
    unit_id: UUID,
    label_class: str,
    bbox: BboxGeometry,
    *,
    confidence: float | None = 0.9,
    model: str = MODEL,
    n: int | None = None,
) -> SuspectPrediction:
    return SuspectPrediction(
        model=model,
        id=uuid4() if n is None else UUID(int=n),
        unit_id=unit_id,
        label_class=label_class,
        bbox=bbox,
        confidence=confidence,
    )


class Fixture:
    """Three injected errors and three clean controls, one per asset."""

    def __init__(self, world: World) -> None:
        wrong, shifted, doubled, *clean = world.members(range(6))
        self.wrong_class = world.label(wrong, "car", _box(10))
        self.shifted = world.label(shifted, "car", _box(10))
        self.doubled = world.label(doubled, "car", _box(10))
        self.double = world.label(doubled, "car", _box(11))
        self.clean = [world.label(asset, "car", _box(10)) for asset in clean]
        self.predictions = [
            _said(wrong, "van", _box(10), n=1),
            # Overlap 10 x 20 of two 20 x 20 boxes: IoU 1/3, a match but a poor one.
            _said(shifted, "car", _box(20), n=2),
            _said(doubled, "car", _box(10), n=3),
            # One pixel off: IoU 19/21, a clean control.
            *(_said(one.asset_id, "car", _box(11), n=10 + i) for i, one in enumerate(self.clean)),
        ]
        self.first_double, self.second_double = sorted((self.doubled.id, self.double.id))
        self.injected = [self.first_double, self.wrong_class.id, self.shifted.id]


def test_injected_errors_are_flagged_and_clean_controls_are_not(world: World) -> None:
    fixture = Fixture(world)
    report = world.report(fixture.predictions)

    assert [one.annotation_id for one in report.findings] == fixture.injected
    assert [one.kind for one in report.findings] == [
        SuspectKind.DUPLICATE,
        SuspectKind.CLASS,
        SuspectKind.GEOMETRY,
    ]
    assert [one.score for one in report.findings] == [0.9048, 0.9, 0.6]
    assert (report.count, report.class_count, report.geometry_count, report.duplicate_count) == (
        3,
        1,
        1,
        1,
    )
    assert (report.annotations, report.unreviewed, report.unmeasured) == (7, 0, 0)
    assert (report.models, report.predictions, report.flagged) == ((MODEL,), 6, 3)


def test_injected_errors_rank_above_clean_controls_when_controls_are_scored(
    world: World,
) -> None:
    fixture = Fixture(world)
    strict = SuspicionThresholds(geometry_iou=1.0)
    report = world.report(fixture.predictions, strict)

    ranked = [one.annotation_id for one in report.findings]
    assert ranked[:3] == fixture.injected
    assert sorted(ranked[3:]) == sorted(one.id for one in fixture.clean)
    assert min(one.score for one in report.findings[:3]) > max(
        one.score for one in report.findings[3:]
    )
    assert report.findings == tuple(sorted(report.findings, key=lambda one: -one.score))


def test_each_finding_carries_reason_model_score_and_identity(world: World) -> None:
    fixture = Fixture(world)
    by_kind = {one.kind: one for one in world.report(fixture.predictions).findings}

    wrong = by_kind[SuspectKind.CLASS]
    assert (wrong.label_class, wrong.related_class, wrong.model) == ("car", "van", MODEL)
    assert (wrong.related_id, wrong.confidence, wrong.iou) == (UUID(int=1), 0.9, 1.0)
    assert wrong.asset_id == wrong.unit_id == fixture.wrong_class.asset_id
    assert "predicts van" in wrong.reason

    shifted = by_kind[SuspectKind.GEOMETRY]
    assert (shifted.related_id, shifted.iou, shifted.model) == (UUID(int=2), 0.3333, MODEL)

    doubled = by_kind[SuspectKind.DUPLICATE]
    assert (doubled.related_id, doubled.model, doubled.confidence) == (
        fixture.second_double,
        None,
        None,
    )
    assert doubled.unit_id == doubled.asset_id == fixture.doubled.asset_id
    for one in by_kind.values():
        assert one.reason.endswith("A suspicion, not a confirmed error.")
        assert 0.0 <= one.score <= 1.0


def test_the_report_reads_only(world: World) -> None:
    fixture = Fixture(world)

    def state() -> list[object]:
        with world.workspace.unit_of_work() as uow:
            members = uow.dataset_members.list(world.dataset_id)
            return [
                [one.model_dump() for one in uow.annotations.list(member.asset_id)]
                for member in members
            ]

    before = state()
    world.report(fixture.predictions)
    assert state() == before


def test_input_order_never_changes_the_report(world: World) -> None:
    fixture = Fixture(world)
    expected = world.report(fixture.predictions, SuspicionThresholds(geometry_iou=1.0))
    shuffled = list(fixture.predictions)
    random.Random(7).shuffle(shuffled)
    again = world.report(shuffled, SuspicionThresholds(geometry_iou=1.0))
    assert again == expected
    assert again.model_dump_json() == expected.model_dump_json()


def test_equal_scores_are_ranked_by_kind_then_annotation_id(world: World) -> None:
    first, second = world.members([0, 1])
    labels = sorted(
        [world.label(first, "car", _box(10)), world.label(second, "car", _box(10))],
        key=lambda one: one.id,
    )
    predictions = [_said(one.asset_id, "van", _box(10), confidence=0.8) for one in labels]
    report = world.report(predictions)
    assert [one.score for one in report.findings] == [0.8, 0.8]
    assert [one.annotation_id for one in report.findings] == [one.id for one in labels]


def test_evidence_is_capped_and_the_counts_stay_exact(world: World) -> None:
    (asset,) = world.members([0])
    for offset in range(EVIDENCE_CAP + 5):
        world.label(asset, "car", _box(10 + offset * 0.001))
    report = world.report()

    pairs = (EVIDENCE_CAP + 5) * (EVIDENCE_CAP + 4) // 2
    assert (report.count, report.duplicate_count) == (pairs, pairs)
    assert len(report.findings) == EVIDENCE_CAP
    assert report.truncated is True
    assert report.limits.evidence_per_issue == EVIDENCE_CAP
    assert report.flagged == EVIDENCE_CAP + 4


def test_without_predictions_only_duplicates_are_weighed(world: World) -> None:
    fixture = Fixture(world)
    report = world.report()
    assert [one.kind for one in report.findings] == [SuspectKind.DUPLICATE]
    assert (report.models, report.predictions) == ((), 0)
    assert QualityService(world.workspace).assess_suspect_annotations(world.dataset_id) == report
    assert fixture.first_double == report.findings[0].annotation_id


def test_a_duplicate_needs_the_same_class_and_enough_overlap(world: World) -> None:
    (asset,) = world.members([0])
    world.label(asset, "car", _box(10))
    world.label(asset, "van", _box(10))
    world.label(asset, "car", _box(25))
    assert world.report().count == 0
    assert world.report(thresholds=SuspicionThresholds(duplicate_iou=0.1)).count == 1


def test_low_or_missing_confidence_is_not_evidence(world: World) -> None:
    first, second = world.members([0, 1])
    world.label(first, "car", _box(10))
    world.label(second, "car", _box(10))
    predictions = [
        _said(first, "van", _box(10), confidence=0.49),
        _said(second, "van", _box(10), confidence=None),
    ]
    assert world.report(predictions).count == 0
    lenient = SuspicionThresholds(min_confidence=0.0)
    assert world.report(predictions, lenient).count == 1


def test_geometry_iou_cannot_measure_is_counted_and_never_flagged(world: World) -> None:
    (asset,) = world.members([0])
    polygon = PolygonGeometry(points=((10.0, 4.0), (30.0, 4.0), (30.0, 24.0), (10.0, 24.0)))
    world.label(asset, "car", polygon)
    world.label(asset, "car", polygon)
    report = world.report([_said(asset, "van", _box(10))])
    assert (report.annotations, report.unmeasured, report.count) == (2, 2, 0)


def _working(world: World, batch_id: UUID) -> AnnotationJob:
    batches = BatchService(world.workspace)
    batches.approve(batch_id, None)
    batches.start(batch_id)
    (job,) = batches.jobs(batch_id)
    JobService(world.workspace).start(job.id)
    return JobService(world.workspace).get(job.id)


def test_labels_nobody_judged_are_left_out(world: World) -> None:
    batch_id, occurrences = world.clip([0, 1])
    judged, pre_labeled = (one.asset_id for one in occurrences)
    job = _working(world, batch_id)
    annotations = AnnotationService(world.workspace)
    annotations.add(
        job.id,
        [
            Annotation(
                asset_id=judged,
                label_class="car",
                schema_version=1,
                geometry=_box(10),
                provenance="human",
            )
        ],
    )
    annotations.enter_unreviewed(
        job.id,
        [
            Annotation(
                asset_id=pre_labeled,
                label_class="car",
                schema_version=1,
                geometry=_box(10),
                provenance="model",
                model_ref=MODEL,
                confidence=0.6,
            )
        ],
    )
    assert JobService(world.workspace).get(job.id).progress[pre_labeled] is (
        AssetProgress.PRE_LABELED
    )
    with world.workspace.unit_of_work() as uow:
        for asset_id in (judged, pre_labeled):
            uow.dataset_members.add(DatasetMember(dataset_id=world.dataset_id, asset_id=asset_id))

    report = world.report([_said(judged, "van", _box(10)), _said(pre_labeled, "van", _box(10))])
    assert (report.annotations, report.unreviewed) == (1, 1)
    assert [one.asset_id for one in report.findings] == [judged]


def test_occurrence_identity_is_preserved(world: World) -> None:
    _, occurrences = world.clip([4, 4])
    first, second = occurrences
    assert first.asset_id == second.asset_id
    with world.workspace.unit_of_work() as uow:
        uow.dataset_members.add(DatasetMember(dataset_id=world.dataset_id, asset_id=first.asset_id))
    label = world.label(first.asset_id, "car", _box(10))

    report = world.report([_said(second.id, "van", _box(10))])
    (finding,) = report.findings
    assert (finding.annotation_id, finding.asset_id, finding.unit_id) == (
        label.id,
        first.asset_id,
        second.id,
    )


def test_each_model_is_its_own_evidence(world: World) -> None:
    (asset,) = world.members([0])
    world.label(asset, "car", _box(10))
    report = world.report(
        [
            _said(asset, "van", _box(10), model="b", n=1, confidence=0.7),
            _said(asset, "van", _box(10), model="a", n=1, confidence=0.7),
        ]
    )
    assert report.models == ("a", "b")
    assert [one.model for one in report.findings] == ["a", "b"]
    assert report.flagged == 1


def test_a_unit_outside_the_dataset_is_refused(world: World) -> None:
    (asset,) = world.members([0])
    _, (stray,) = world.clip([9])
    for unit_id in (uuid4(), stray.asset_id, stray.id):
        with pytest.raises(AssetNotInDataset):
            world.report([_said(unit_id, "car", _box(10))])
    world.report([_said(asset, "car", _box(10))])


def test_an_unknown_dataset_is_refused(world: World) -> None:
    with pytest.raises(DatasetNotFound):
        QualityService(world.workspace).assess_suspect_annotations(uuid4())


@pytest.mark.parametrize(
    "given",
    [
        {"min_confidence": -0.1},
        {"min_confidence": 1.5},
        {"min_confidence": math.nan},
        {"match_iou": 0.0},
        {"geometry_iou": 1.1},
        {"duplicate_iou": math.inf},
        {"duplicate_iou": 0.0},
        {"match_iou": 0.7, "geometry_iou": 0.5},
        {"match_iou": 0.6, "geometry_iou": 0.6},
    ],
)
def test_invalid_thresholds_are_refused_with_a_coded_error(given: dict[str, float]) -> None:
    with pytest.raises(InvalidSuspicionThresholds) as caught:
        SuspicionThresholds.overriding(**given)
    assert ERROR_CODES[type(caught.value)] == "INVALID_SUSPICION_THRESHOLDS"


def test_threshold_edges_are_allowed_and_omitted_ones_take_defaults() -> None:
    edges = SuspicionThresholds.overriding(
        min_confidence=0.0, match_iou=0.01, geometry_iou=1.0, duplicate_iou=1.0
    )
    assert (edges.min_confidence, edges.geometry_iou, edges.duplicate_iou) == (0.0, 1.0, 1.0)
    assert SuspicionThresholds.overriding(min_confidence=None) == SuspicionThresholds()


def test_a_prediction_id_repeated_within_a_model_is_refused() -> None:
    unit = uuid4()
    with pytest.raises(ValidationError):
        SuspectPredictions(predictions=(_said(unit, "car", _box(1), n=1),) * 2)
    SuspectPredictions(
        predictions=(
            _said(unit, "car", _box(1), n=1, model="a"),
            _said(unit, "car", _box(1), n=1, model="b"),
        )
    )


def test_labels_of_a_deleted_batch_stay_unreviewed(world: World) -> None:
    batch_id, (occurrence,) = world.clip([3])
    asset_id = occurrence.asset_id
    with world.workspace.unit_of_work() as uow:
        uow.dataset_members.add(DatasetMember(dataset_id=world.dataset_id, asset_id=asset_id))
    job = _working(world, batch_id)
    AnnotationService(world.workspace).enter_unreviewed(
        job.id,
        [
            Annotation(
                asset_id=asset_id,
                label_class="car",
                schema_version=1,
                geometry=_box(x),
                provenance="model",
                model_ref=MODEL,
                confidence=0.6,
            )
            for x in (10, 11)
        ],
    )
    assert world.report().unreviewed == 2
    BatchService(world.workspace).delete(batch_id, confirm=True)

    report = world.report([_said(asset_id, "van", _box(10))])
    assert (report.annotations, report.unreviewed, report.count) == (0, 2, 0)


def test_a_model_label_without_a_job_is_unreviewed(world: World) -> None:
    (asset,) = world.members([0])
    world.label(asset, "car", _box(10), model=True)
    world.label(asset, "car", _box(11), model=True)
    kept = world.label(asset, "car", _box(30))
    report = world.report([_said(asset, "van", _box(30))])
    assert (report.annotations, report.unreviewed) == (1, 2)
    assert [one.annotation_id for one in report.findings] == [kept.id]


def test_oversized_predictions_are_refused() -> None:
    unit = uuid4()
    for field in ("model", "label_class"):
        with pytest.raises(ValidationError):
            SuspectPrediction.model_validate(
                {**_said(unit, "car", _box(1)).model_dump(), field: "x" * 256}
            )
    SuspectPrediction.model_validate(
        {**_said(unit, "car", _box(1)).model_dump(), "model": "x" * 255}
    )
    one = _said(unit, "car", _box(1))
    too_many = tuple(
        one.model_copy(update={"id": UUID(int=n)}) for n in range(MAX_SUSPECT_PREDICTIONS + 1)
    )
    with pytest.raises(ValidationError):
        SuspectPredictions(predictions=too_many)
    SuspectPredictions(predictions=too_many[:MAX_SUSPECT_PREDICTIONS])
