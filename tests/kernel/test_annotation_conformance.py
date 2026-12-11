"""2D annotation conformance through the SDK: what a label must satisfy, what a settled one may do.

The REST twin (`tests/server/test_annotation_conformance_routes.py`) drives the same payloads from
`tests/fixtures/annotation_conformance.py` and asserts the same refusal codes, so the two
surfaces cannot disagree about an invariant without one of the pair failing.

Everything runs through the real services over a real workspace with real ingested images,
because the exports read the blobs and a hand-built row would prove nothing about them.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import TypeAdapter, ValidationError
from tests.fixtures.annotation_conformance import (
    CLASSES,
    REFUSALS,
    SHAPES,
    SPATIAL,
    VALIDATION,
    moved,
    shape,
)
from tests.fixtures.exporting import export_or_refused
from tests.fixtures.media import write_image
from tests.formats.test_report_agreement import COUNTERS, DEPTH_ONLY, LANE_COUNTERS

from visionset.formats.coco import CocoExporter
from visionset.formats.registry import exporters
from visionset.formats.ultralytics import UltralyticsExporter
from visionset.formats.yolo_obb import YoloObbExporter
from visionset.kernel import (
    AnnotationNotFound,
    BatchImmutable,
    BatchNotComplete,
    BatchNotInAnnotation,
    DisallowedGeometry,
    ExportSourceUnreadable,
    InvalidTransition,
    JobFinished,
    JobNotComplete,
    LabelClassNotInSchema,
    LossyExportNotConsented,
    ReleaseContentWouldViolateSchema,
    SchemaChangeWouldOrphan,
)
from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    AssetProgress,
    ClassExportStatus,
    Geometry,
    GeometryType,
    LabelClass,
    ObbGeometry,
    ReleaseVerification,
    canonical_bytes,
    obb_corners,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.ports import resolve_target
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    SourceService,
    WorkspaceService,
)

UNANNOTATED = AssetProgress.UNANNOTATED
ANNOTATED = AssetProgress.ANNOTATED
SKIPPED = AssetProgress.SKIPPED
PRE_LABELED = AssetProgress.PRE_LABELED
REVIEW_PENDING = AssetProgress.REVIEW_PENDING
ACCEPTED = AssetProgress.ACCEPTED

_GEOMETRY = TypeAdapter(Geometry)
_CLASSES = [LabelClass.model_validate(item) for item in CLASSES]
_CLASS_OF_TYPE = {document["type"]: name for name, document in SHAPES.items() if name != "unicorn"}


class Fixture:
    """A project with the conformance schema and one ingested batch of real images."""

    def __init__(
        self,
        tmp_path: Path,
        *,
        images: int = 3,
        classes: Sequence[LabelClass] = tuple(_CLASSES),
    ) -> None:
        self.root = tmp_path / "ws"
        self.workspace = WorkspaceService.init(self.root)
        self.projects = ProjectService(self.workspace)
        self.schemas = SchemaService(self.workspace)
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)
        self.annotations = AnnotationService(self.workspace)
        self.datasets = DatasetService(self.workspace)
        self.releases = ReleaseService(self.workspace)
        self.project = ProjectService(self.workspace).create("conformance")
        self.schemas.create_version(self.project.id, list(classes))
        incoming = tmp_path / "incoming"
        incoming.mkdir()
        for index in range(images):
            write_image(incoming / f"still-{index}.png", seed=index)
        source = SourceService(self.workspace).register_images(self.project.id, incoming)
        run = IngestService(self.workspace).ingest(source.id, batch_name="first")
        assert run.batch_id is not None
        self.batch_id: UUID = run.batch_id
        self.assets: list[UUID] = [asset.id for asset in self.batches.assets(self.batch_id)]

    @property
    def dataset_id(self) -> UUID:
        return self.projects.get_dataset(self.project.id).id

    def working(self, batch_id: UUID | None = None) -> AnnotationJob:
        """Approve, open and start the batch's one job."""
        chosen = self.batch_id if batch_id is None else batch_id
        self.batches.approve(chosen)
        (job,) = self.batches.jobs(chosen)
        self.batches.start(chosen)
        self.jobs.start(job.id)
        return self.jobs.get(job.id)

    def close_out(self, job: AnnotationJob, batch_id: UUID | None = None) -> None:
        chosen = self.batch_id if batch_id is None else batch_id
        self.jobs.complete(job.id)
        self.batches.complete(chosen)
        self.datasets.promote(chosen)

    def progress_of(self, job: AnnotationJob, asset_id: UUID) -> AssetProgress:
        return self.jobs.get(job.id).progress[asset_id]

    def close(self) -> None:
        self.workspace.close()


def _annotation(asset_id: UUID, document: Mapping[str, Any], *, version: int = 1) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class=document["label_class"],
        schema_version=version,
        geometry=_GEOMETRY.validate_python(document["geometry"]),
        attributes=document["attributes"],
        provenance="human",
    )


def _valid(asset_id: UUID, label_class: str, **overrides: Any) -> Annotation:
    document = {
        "label_class": label_class,
        "geometry": shape(label_class),
        "attributes": {"tier": "a"},
        **overrides,
    }
    return _annotation(asset_id, document)


def _code_of(attempt: Callable[[], object]) -> str | None:
    """The published code of what ``attempt`` refuses with, or None if it did not refuse."""
    try:
        attempt()
    except ValidationError:
        return VALIDATION
    except Exception as exc:
        code = error_code(exc)
        assert code is not None, f"{type(exc).__name__} has no published code"
        return code
    return None


def _base_class(label_class: str, overrides: Mapping[str, Any]) -> str:
    if label_class in SHAPES:
        return label_class
    return _CLASS_OF_TYPE[overrides["geometry"]["type"]]


def _close(left: object, right: object) -> None:
    """Equal as documents, with floats compared to a tolerance."""
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        assert left.keys() == right.keys()
        for key in left:
            _close(left[key], right[key])
    elif isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        assert len(left) == len(right)
        for one, other in zip(left, right, strict=True):
            _close(one, other)
    elif isinstance(left, float) or isinstance(right, float):
        assert left == pytest.approx(right, abs=1e-6)
    else:
        assert left == right


def _geometry_of(annotation: Annotation) -> dict[str, Any]:
    return annotation.geometry.model_dump(mode="json")


# --- the schema is the contract, for every 2D geometry ---


def test_every_declared_class_accepts_its_own_valid_shape(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]

    written = fixture.annotations.add(job.id, [_valid(asset_id, name) for name in SHAPES])

    assert {item.label_class for item in written} == set(SHAPES)
    assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.close()


@pytest.mark.parametrize(
    ("label_class", "overrides", "code"),
    [pytest.param(*case[1:], id=case[0]) for case in REFUSALS],
)
def test_an_invalid_annotation_is_refused_with_its_published_code_and_nothing_is_stored(
    tmp_path: Path, label_class: str, overrides: dict[str, Any], code: str
) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    document = {
        "label_class": label_class,
        "geometry": shape(_base_class(label_class, overrides)),
        "attributes": {"tier": "a"},
        **overrides,
    }

    assert _code_of(lambda: fixture.annotations.add(job.id, [_annotation(asset_id, document)])) == (
        code
    )

    assert fixture.annotations.for_asset(job.id, asset_id) == []
    assert fixture.progress_of(job, asset_id) is UNANNOTATED
    fixture.close()


@pytest.mark.parametrize(
    ("label_class", "overrides", "code"),
    [pytest.param(*case[1:], id=case[0]) for case in REFUSALS],
)
def test_an_edit_into_an_invalid_annotation_is_refused_and_the_stored_one_is_unchanged(
    tmp_path: Path, label_class: str, overrides: dict[str, Any], code: str
) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    (stored,) = fixture.annotations.add(
        job.id, [_valid(asset_id, _base_class(label_class, overrides))]
    )
    document = {
        "label_class": label_class,
        "geometry": shape(_base_class(label_class, overrides)),
        "attributes": {"tier": "a"},
        **overrides,
    }

    def edit() -> object:
        replacement = _annotation(asset_id, document).model_copy(update={"id": stored.id})
        return fixture.annotations.update(job.id, [replacement])

    assert _code_of(edit) == code

    assert fixture.annotations.for_asset(job.id, asset_id) == [stored]
    fixture.close()


def test_a_bulk_write_with_one_bad_label_stores_none_of_them(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    first, second = fixture.assets[:2]

    with pytest.raises(DisallowedGeometry):
        fixture.annotations.add(
            job.id,
            [
                _valid(first, "sign"),
                _valid(second, "lane", geometry=shape("sign")),
            ],
        )

    assert fixture.annotations.for_asset(job.id, first) == []
    assert fixture.annotations.for_asset(job.id, second) == []
    assert fixture.progress_of(job, first) is UNANNOTATED
    fixture.close()


def test_a_bulk_edit_with_one_bad_label_changes_none_of_them(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    first, second = fixture.assets[:2]
    stored = fixture.annotations.add(job.id, [_valid(first, "sign"), _valid(second, "sign")])
    good = stored[0].model_copy(update={"attributes": {"tier": "b"}})
    bad = stored[1].model_copy(update={"attributes": {}})

    assert _code_of(lambda: fixture.annotations.update(job.id, [good, bad])) == (
        "MISSING_REQUIRED_ATTRIBUTE"
    )

    assert fixture.annotations.for_asset(job.id, first) == [stored[0]]
    assert fixture.annotations.for_asset(job.id, second) == [stored[1]]
    fixture.close()


def test_a_bulk_delete_naming_an_unknown_id_removes_nothing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    (stored,) = fixture.annotations.add(job.id, [_valid(fixture.assets[0], "sign")])

    with pytest.raises(AnnotationNotFound):
        fixture.annotations.delete(job.id, [stored.id, uuid4()])

    assert fixture.annotations.for_asset(job.id, fixture.assets[0]) == [stored]
    fixture.close()


def test_a_box_straddling_the_frame_edge_is_stored_not_refused(tmp_path: Path) -> None:
    """Only a shape with no overlap at all is out of frame; a clipped one is the exporter's job."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    edge = moved(shape("sign"), 28.0, 0.0)

    (written,) = fixture.annotations.add(job.id, [_valid(fixture.assets[0], "sign", geometry=edge)])

    assert _geometry_of(written)["x"] == pytest.approx(30.0)
    fixture.close()


def test_a_classification_tag_has_no_frame_to_fall_outside_of() -> None:
    assert "tag" in SHAPES
    assert "tag" not in SPATIAL


_COMMON_FAULTS = (
    "missing-required-attribute",
    "attribute-outside-its-options",
    "undeclared-attribute",
    "carrying-the-geometry-of",
    "shape-under-a-class-the-schema-lacks",
)


@pytest.mark.parametrize("name", sorted(SHAPES))
def test_every_2d_geometry_has_each_common_refusal_and_a_shape_fault_of_its_own(
    name: str,
) -> None:
    """The REST twin runs the same table, so a geometry missing here is unchecked at both doors."""
    ids = {case[0] for case in REFUSALS}
    for fault in _COMMON_FAULTS:
        assert any(one.startswith(f"{name}-{fault}") for one in ids), (name, fault)
    own = [
        case
        for case in REFUSALS
        if case[1] == name and case[3] == VALIDATION and "geometry" in case[2]
    ]
    assert own, f"no shape-level fault of {name} is driven through both doors"
    if name in SPATIAL:
        assert any(
            case[1] == name and case[3] == "ANNOTATION_GEOMETRY_OUT_OF_BOUNDS" for case in REFUSALS
        )


# --- a label is not a review: empty and unreviewed are different facts ---


def _yolo_label_files(root: Path) -> list[Path]:
    return sorted((root / "labels").rglob("*.txt"))


def test_an_asset_reviewed_as_empty_is_promoted_and_released_but_a_skipped_one_is_not(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=3)
    job = fixture.working()
    labeled, empty, skipped = fixture.assets
    fixture.annotations.add(job.id, [_valid(labeled, "sign")])
    fixture.jobs.mark(job.id, empty, ANNOTATED)
    fixture.jobs.mark(job.id, skipped, SKIPPED)

    fixture.close_out(job)

    assert fixture.datasets.member_asset_ids(fixture.dataset_id) == {labeled, empty}
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    manifest = fixture.releases.manifest(release.id)
    assert release.asset_count == 2
    assert sorted(len(asset.annotations) for asset in manifest.assets) == [0, 1]
    out = tmp_path / "yolo"
    fixture.releases.export(release.id, UltralyticsExporter(), out, allow_lossy=True)
    contents = sorted(path.read_text(encoding="utf-8") for path in _yolo_label_files(out))
    assert len(contents) == 2
    assert contents[0] == ""
    assert contents[1].startswith("1 ")
    fixture.close()


def test_a_release_holding_only_skipped_work_has_nothing_to_publish(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1)
    job = fixture.working()
    fixture.jobs.mark(job.id, fixture.assets[0], SKIPPED)

    fixture.close_out(job)

    assert fixture.datasets.member_asset_ids(fixture.dataset_id) == frozenset()
    fixture.close()


def _model_label(asset_id: UUID) -> Annotation:
    return _valid(asset_id, "sign").model_copy(
        update={"provenance": "model", "model_ref": "detector@1", "confidence": 0.9}
    )


def test_a_pre_labeled_asset_blocks_completion_and_never_reaches_the_trunk(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    guessed, judged = fixture.assets
    fixture.annotations.enter_unreviewed(job.id, [_model_label(guessed)])
    fixture.annotations.add(job.id, [_valid(judged, "sign")])
    assert fixture.progress_of(job, guessed) is PRE_LABELED

    with pytest.raises(JobNotComplete):
        fixture.jobs.complete(job.id)
    with pytest.raises(BatchNotComplete):
        fixture.datasets.promote(fixture.batch_id)

    assert fixture.datasets.member_asset_ids(fixture.dataset_id) == frozenset()
    fixture.close()


def test_a_pre_labeled_asset_that_is_skipped_leaves_its_model_labels_out_of_the_release(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    guessed, judged = fixture.assets
    fixture.annotations.enter_unreviewed(job.id, [_model_label(guessed)])
    fixture.annotations.add(job.id, [_valid(judged, "sign")])
    fixture.jobs.mark(job.id, guessed, SKIPPED)

    fixture.close_out(job)

    assert fixture.datasets.member_asset_ids(fixture.dataset_id) == {judged}
    manifest = fixture.releases.manifest(fixture.releases.publish(fixture.dataset_id, "v1").id)
    assert {
        annotation.provenance for asset in manifest.assets for annotation in asset.annotations
    } == {"human"}
    fixture.close()


def test_correcting_a_pre_labeled_asset_is_what_makes_it_promotable(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1)
    job = fixture.working()
    (asset_id,) = fixture.assets
    (guess,) = fixture.annotations.enter_unreviewed(job.id, [_model_label(asset_id)])

    fixture.annotations.update(job.id, [guess.model_copy(update={"attributes": {"tier": "b"}})])

    assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.close_out(job)
    assert fixture.datasets.member_asset_ids(fixture.dataset_id) == {asset_id}
    fixture.close()


def test_a_rejected_pre_label_is_gone_from_the_release_and_unreviewed_is_not_reviewed_empty(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=4)
    job = fixture.working()
    kept, rejected, abandoned, undecided = fixture.assets
    guesses = {
        asset_id: fixture.annotations.enter_unreviewed(job.id, [_model_label(asset_id)])[0]
        for asset_id in fixture.assets
    }
    fixture.annotations.update(
        job.id, [guesses[kept].model_copy(update={"attributes": {"tier": "b"}})]
    )

    for asset_id in (rejected, abandoned):
        fixture.annotations.delete(job.id, [guesses[asset_id].id])
        assert fixture.progress_of(job, asset_id) is UNANNOTATED
        assert fixture.annotations.for_asset(job.id, asset_id) == []
    assert fixture.progress_of(job, undecided) is PRE_LABELED

    with pytest.raises(JobNotComplete):
        fixture.jobs.complete(job.id)

    fixture.jobs.mark(job.id, rejected, ANNOTATED)
    fixture.jobs.mark(job.id, abandoned, SKIPPED)
    fixture.jobs.mark(job.id, undecided, SKIPPED)
    fixture.close_out(job)

    assert fixture.datasets.member_asset_ids(fixture.dataset_id) == {kept, rejected}
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    manifest = fixture.releases.manifest(release.id)
    by_asset = {asset.asset_id: asset.annotations for asset in manifest.assets}
    assert [annotation.id for annotation in by_asset[kept]] == [guesses[kept].id]
    assert not by_asset[rejected]
    assert release.annotation_count == 1
    fixture.close()


def test_a_rejected_pre_label_can_be_replaced_by_a_hand_drawn_label(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1)
    job = fixture.working()
    (asset_id,) = fixture.assets
    (guess,) = fixture.annotations.enter_unreviewed(job.id, [_model_label(asset_id)])
    fixture.annotations.delete(job.id, [guess.id])

    (drawn,) = fixture.annotations.add(job.id, [_valid(asset_id, "lane")])

    assert fixture.progress_of(job, asset_id) is ANNOTATED
    assert [item.id for item in fixture.annotations.for_asset(job.id, asset_id)] == [drawn.id]
    fixture.close_out(job)
    manifest = fixture.releases.manifest(fixture.releases.publish(fixture.dataset_id, "v1").id)
    ((published,),) = (asset.annotations for asset in manifest.assets)
    assert published.id == drawn.id
    assert published.provenance == "human"
    fixture.close()


def test_two_open_batches_over_one_asset_keep_their_own_progress(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=2)
    labeled, skipped = fixture.assets
    beside = fixture.batches.create(fixture.project.id, "beside", [labeled, skipped])
    job_a = fixture.working()
    job_b = fixture.working(beside.id)

    fixture.annotations.add(job_a.id, [_valid(labeled, "sign")])
    fixture.jobs.mark(job_a.id, skipped, SKIPPED)

    assert fixture.progress_of(job_a, labeled) is ANNOTATED
    assert fixture.progress_of(job_a, skipped) is SKIPPED
    assert fixture.progress_of(job_b, labeled) is UNANNOTATED
    assert fixture.progress_of(job_b, skipped) is UNANNOTATED

    fixture.close_out(job_a)

    assert fixture.batches.get(beside.id).state.value == "in_annotation"
    assert fixture.progress_of(job_b, labeled) is UNANNOTATED
    assert fixture.progress_of(job_b, skipped) is UNANNOTATED
    with pytest.raises(JobNotComplete):
        fixture.jobs.complete(job_b.id)
    fixture.close()


# --- review: return to the annotator, accept, and what each state forbids ---


def _writes(fixture: Fixture, job: AnnotationJob, asset_id: UUID, stored: Annotation) -> list[Any]:
    """The three writes, each as a callable, against one asset."""
    return [
        lambda: fixture.annotations.add(job.id, [_valid(asset_id, "sign")]),
        lambda: fixture.annotations.update(
            job.id, [stored.model_copy(update={"attributes": {"tier": "b"}})]
        ),
        lambda: fixture.annotations.delete(job.id, [stored.id]),
    ]


def test_returning_a_reviewed_asset_keeps_its_labels_and_makes_it_writable_again(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    (stored,) = fixture.annotations.add(job.id, [_valid(asset_id, "sign")])
    fixture.jobs.mark(job.id, asset_id, REVIEW_PENDING)

    for write in _writes(fixture, job, asset_id, stored):
        assert _code_of(write) == "ASSET_NOT_WRITABLE"
    assert fixture.annotations.for_asset(job.id, asset_id) == [stored]

    fixture.jobs.mark(job.id, asset_id, ANNOTATED)

    assert fixture.progress_of(job, asset_id) is ANNOTATED
    assert fixture.annotations.for_asset(job.id, asset_id) == [stored]
    (second,) = fixture.annotations.add(job.id, [_valid(asset_id, "lane")])
    assert {item.id for item in fixture.annotations.for_asset(job.id, asset_id)} == {
        stored.id,
        second.id,
    }
    fixture.annotations.delete(job.id, [second.id])
    fixture.close()


def test_an_asset_awaiting_review_blocks_the_job_until_it_is_decided(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1)
    job = fixture.working()
    (asset_id,) = fixture.assets
    fixture.annotations.add(job.id, [_valid(asset_id, "sign")])
    fixture.jobs.mark(job.id, asset_id, REVIEW_PENDING)

    with pytest.raises(JobNotComplete):
        fixture.jobs.complete(job.id)

    fixture.jobs.mark(job.id, asset_id, ACCEPTED)
    fixture.close_out(job)
    assert fixture.datasets.member_asset_ids(fixture.dataset_id) == {asset_id}
    fixture.close()


def test_an_accepted_asset_is_read_only_and_cannot_be_reopened(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    (stored,) = fixture.annotations.add(job.id, [_valid(asset_id, "sign")])
    fixture.jobs.mark(job.id, asset_id, REVIEW_PENDING)
    fixture.jobs.mark(job.id, asset_id, ACCEPTED)

    for write in _writes(fixture, job, asset_id, stored):
        assert _code_of(write) == "ASSET_NOT_WRITABLE"
    for back in (ANNOTATED, REVIEW_PENDING, UNANNOTATED, SKIPPED):
        with pytest.raises(InvalidTransition):
            fixture.jobs.mark(job.id, asset_id, back)

    assert fixture.annotations.for_asset(job.id, asset_id) == [stored]
    fixture.close()


def test_a_skipped_asset_is_read_only_until_it_is_restored(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    (stored,) = fixture.annotations.add(job.id, [_valid(asset_id, "sign")])
    fixture.jobs.mark(job.id, asset_id, SKIPPED)

    for write in _writes(fixture, job, asset_id, stored):
        assert _code_of(write) == "ASSET_NOT_WRITABLE"

    fixture.jobs.mark(job.id, asset_id, UNANNOTATED)
    fixture.annotations.delete(job.id, [stored.id])
    assert fixture.annotations.for_asset(job.id, asset_id) == []
    fixture.close()


def test_a_completed_batch_refuses_every_write_and_cannot_be_deleted_even_with_confirm(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    (stored,) = fixture.annotations.add(job.id, [_valid(asset_id, "sign")])
    for other in fixture.assets[1:]:
        fixture.jobs.mark(job.id, other, ANNOTATED)
    fixture.close_out(job)

    for write in _writes(fixture, job, asset_id, stored):
        assert _code_of(write) in {"BATCH_NOT_IN_ANNOTATION", "JOB_FINISHED"}
    with pytest.raises(BatchNotInAnnotation):
        fixture.jobs.mark(job.id, asset_id, SKIPPED)
    with pytest.raises(BatchImmutable):
        fixture.batches.delete(fixture.batch_id, confirm=True)
    with pytest.raises(BatchImmutable):
        fixture.batches.delete(fixture.batch_id)

    assert fixture.annotations.for_asset(job.id, asset_id) == [stored]
    assert fixture.batches.get(fixture.batch_id).state.value == "completed"
    fixture.close()


def test_a_finished_job_in_an_open_batch_refuses_writes_with_its_own_code(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1)
    job = fixture.working()
    (asset_id,) = fixture.assets
    (stored,) = fixture.annotations.add(job.id, [_valid(asset_id, "sign")])
    fixture.jobs.complete(job.id)

    for write in _writes(fixture, job, asset_id, stored):
        with pytest.raises(JobFinished):
            write()
    fixture.close()


# --- mixed geometries on one asset ---


def _mixed(fixture: Fixture, job: AnnotationJob, asset_id: UUID) -> dict[str, Annotation]:
    written = fixture.annotations.add(job.id, [_valid(asset_id, name) for name in SHAPES])
    return {item.label_class: item for item in written}


def test_every_2d_geometry_on_one_asset_reads_back_as_it_was_written(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    written = _mixed(fixture, job, asset_id)

    fixture.close()
    reopened = WorkspaceService.open(fixture.root)
    read = {
        item.label_class: item for item in AnnotationService(reopened).for_asset(job.id, asset_id)
    }
    reopened.close()

    assert read.keys() == written.keys() == set(SHAPES)
    for name in SHAPES:
        assert read[name] == written[name]
        _close(_geometry_of(read[name]), shape(name))
        assert read[name].attributes == {"tier": "a"}


def test_every_2d_geometry_survives_an_edit_and_a_delete_beside_the_others(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    written = _mixed(fixture, job, asset_id)

    shifted = {
        name: written[name].model_copy(
            update={"geometry": _GEOMETRY.validate_python(moved(shape(name), 1.0, 1.0))}
        )
        for name in SPATIAL
        if name != "road"
    }
    fixture.annotations.update(job.id, list(shifted.values()))
    after_edit = {
        item.label_class: item for item in fixture.annotations.for_asset(job.id, asset_id)
    }

    for name, expected in shifted.items():
        _close(_geometry_of(after_edit[name]), _geometry_of(expected))
    assert after_edit["tag"] == written["tag"]
    assert after_edit["road"] == written["road"]

    gone = ["sign", "plate", "lane", "road", "face"]
    fixture.annotations.delete(job.id, [written[name].id for name in gone])
    assert {item.label_class for item in fixture.annotations.for_asset(job.id, asset_id)} == {
        "tag",
        "centerline",
    }
    fixture.close()


def test_a_mixed_asset_exports_each_geometry_with_its_coordinates(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1)
    job = fixture.working()
    _mixed(fixture, job, fixture.assets[0])
    fixture.close_out(job)
    release = fixture.releases.publish(fixture.dataset_id, "v1")

    out = tmp_path / "coco"
    fixture.releases.export(release.id, CocoExporter(), out, allow_lossy=True)
    coco_file = out / "annotations" / "instances_train.json"
    document = json.loads(coco_file.read_text(encoding="utf-8"))
    names = {category["id"]: category["name"] for category in document["categories"]}
    exported = {names[row["category_id"]]: row for row in document["annotations"]}

    assert set(exported) == {"sign", "lane", "road", "face"}
    sign = shape("sign")
    _close(exported["sign"]["bbox"], [sign["x"], sign["y"], sign["width"], sign["height"]])
    _close([exported["lane"]["segmentation"][0]], [sum(shape("lane")["points"], [])])
    assert exported["road"]["segmentation"]["size"] == [24, 32]
    _close(
        exported["face"]["keypoints"][:2],
        shape("face")["points"][0],
    )

    obb_out = tmp_path / "obb"
    fixture.releases.export(release.id, YoloObbExporter(), obb_out, allow_lossy=True)
    (row,) = [
        line.split()
        for path in (obb_out / "labels").rglob("*.txt")
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    assert len(row) == 9
    expected = sorted(
        (x / 32, y / 24) for x, y in obb_corners(ObbGeometry.model_validate(shape("plate")))
    )
    got = sorted((float(x), float(y)) for x, y in zip(row[1::2], row[2::2], strict=True))
    for (gx, gy), (ex, ey) in zip(got, expected, strict=True):
        assert gx == pytest.approx(ex, abs=1e-5)
        assert gy == pytest.approx(ey, abs=1e-5)
    fixture.close()


# --- an older release is never changed by what comes after it ---


def _tree_bytes(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_publishing_after_a_correction_and_a_new_schema_version_leaves_the_older_release_intact(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    asset_id = fixture.assets[0]
    fixture.annotations.add(job.id, [_valid(asset_id, "sign")])
    fixture.jobs.mark(job.id, fixture.assets[1], ANNOTATED)
    fixture.close_out(job)
    first = fixture.releases.publish(fixture.dataset_id, "v1")
    manifest_before = fixture.releases.manifest(first.id)
    blob = fixture.workspace.blob_store
    bytes_before = blob.get(first.manifest_hash).read()
    exported_before = tmp_path / "before"
    fixture.releases.export(first.id, CocoExporter(), exported_before, allow_lossy=True)
    snapshot = _tree_bytes(exported_before)

    fixture.schemas.create_version(
        fixture.project.id, [*_CLASSES, LabelClass(name="extra", geometries=(GeometryType.BBOX,))]
    )
    correction = fixture.batches.create_correction(fixture.batch_id, "fix", [asset_id])
    fix_job = fixture.working(correction.id)
    (current,) = fixture.annotations.for_asset(fix_job.id, asset_id)
    fixture.annotations.update(
        fix_job.id, [current.model_copy(update={"attributes": {"tier": "b"}})]
    )
    fixture.annotations.add(fix_job.id, [_valid(asset_id, "lane")])
    fixture.close_out(fix_job, correction.id)
    second = fixture.releases.publish(fixture.dataset_id, "v2")

    assert second.manifest_hash != first.manifest_hash
    assert second.schema_version == 2
    assert second.annotation_count == 2
    again = fixture.releases.get(first.id)
    assert again.manifest_hash == first.manifest_hash
    assert again.schema_version == 1
    assert again.annotation_count == 1
    assert blob.get(first.manifest_hash).read() == bytes_before
    assert fixture.releases.manifest(first.id) == manifest_before
    assert canonical_bytes(fixture.releases.manifest(first.id)) == bytes_before
    verdict = fixture.releases.verify(first.id)
    assert isinstance(verdict, ReleaseVerification)
    assert verdict.manifest_intact
    assert not verdict.missing
    assert not verdict.corrupt
    assert verdict.ok
    assert _tree_bytes(exported_before) == snapshot
    exported_after = tmp_path / "after"
    fixture.releases.export(first.id, CocoExporter(), exported_after, allow_lossy=True)
    assert _tree_bytes(exported_after) == snapshot
    fixture.close()


@pytest.mark.parametrize(("label_class", "format_name"), [("plate", "yolo-obb"), ("face", "coco")])
def test_a_label_deleted_in_a_correction_leaves_the_next_release_and_not_the_earlier_one(
    tmp_path: Path, label_class: str, format_name: str
) -> None:
    fixture = Fixture(tmp_path, images=1)
    job = fixture.working()
    (asset_id,) = fixture.assets
    kept, target = fixture.annotations.add(
        job.id, [_valid(asset_id, "sign"), _valid(asset_id, label_class)]
    )
    fixture.close_out(job)
    first = fixture.releases.publish(fixture.dataset_id, "v1")
    bytes_before = fixture.workspace.blob_store.get(first.manifest_hash).read()
    plugin = exporters()[format_name]
    before = tmp_path / "before"
    fixture.releases.export(first.id, plugin, before, allow_lossy=True)
    snapshot = _tree_bytes(before)
    assert COUNTERS[format_name](before)[label_class] == 1

    correction = fixture.batches.create_correction(fixture.batch_id, "fix", [asset_id])
    fix_job = fixture.working(correction.id)
    fixture.annotations.delete(fix_job.id, [target.id])
    assert fixture.annotations.for_asset(fix_job.id, asset_id) == [kept]
    fixture.close_out(fix_job, correction.id)
    second = fixture.releases.publish(fixture.dataset_id, "v2")
    fixture.close()

    reopened = WorkspaceService.open(fixture.root)
    annotations = AnnotationService(reopened)
    releases = ReleaseService(reopened)
    assert annotations.for_asset(fix_job.id, asset_id) == [kept]
    with pytest.raises(AnnotationNotFound):
        annotations.get(target.id)
    held = [one for asset in releases.manifest(second.id).assets for one in asset.annotations]
    assert [one.id for one in held] == [kept.id]
    after = tmp_path / "after"
    export_or_refused(releases, second.id, plugin, after)
    assert after.exists() is (format_name != "yolo-obb")
    assert (COUNTERS[format_name](after) if after.exists() else {}).get(label_class, 0) == 0

    assert reopened.blob_store.get(first.manifest_hash).read() == bytes_before
    assert canonical_bytes(releases.manifest(first.id)) == bytes_before
    assert target.id in {
        one.id for asset in releases.manifest(first.id).assets for one in asset.annotations
    }
    assert releases.verify(first.id).ok
    again = tmp_path / "again"
    releases.export(first.id, plugin, again, allow_lossy=True)
    assert _tree_bytes(again) == snapshot
    reopened.close()


# --- every 2D geometry on one asset, through every exporter ---

#: Formats that write a label only where a track observes it; nothing in the mixed asset is tracked.
_TRACK_ONLY = frozenset({"cvat-video", "mot"})
#: Formats that write scans only, so an image asset reaches none of them.
_SCAN_ONLY = frozenset({"kitti"})
#: Formats that would write none of the mixed asset's labels, refused whatever the consent.
_TEXT_ONLY = frozenset({"icdar2015"})
_WRITING_NONE = frozenset({"cvat-video", "kitti", "mot"}) | _TEXT_ONLY | DEPTH_ONLY
#: Formats that refuse the mixed release outright, before writing, and the documented reason.
_REFUSING = {
    "tusimple": "not sorted by ascending Y",
    "ultralytics": "pose export writes keypoints labels only",
}
_SHIPPED = sorted(
    name
    for name, plugin in exporters().items()
    if type(plugin).__module__.startswith("visionset.formats.")
)
_GEOMETRY_OF_CLASS = {name: GeometryType(document["type"]) for name, document in SHAPES.items()}


def _released_mixed(fixture: Fixture) -> UUID:
    job = fixture.working()
    _mixed(fixture, job, fixture.assets[0])
    fixture.close_out(job)
    return fixture.releases.publish(fixture.dataset_id, "v1").id


def _documented_status(format_name: str, label_class: str) -> ClassExportStatus:
    plugin = exporters()[format_name]
    geometry = _GEOMETRY_OF_CLASS[label_class]
    if format_name in _TRACK_ONLY | _SCAN_ONLY | DEPTH_ONLY | _TEXT_ONLY:
        return ClassExportStatus.DROPPED
    if geometry in plugin.supported_geometries:
        return ClassExportStatus.SUPPORTED
    if geometry in plugin.degraded_geometries:
        return ClassExportStatus.DEGRADED
    return ClassExportStatus.DROPPED


def _written(format_name: str, dest: Path) -> dict[str, int]:
    if not dest.exists():
        return {}
    if format_name in LANE_COUNTERS:
        return {"centerline": LANE_COUNTERS[format_name](dest)}
    if format_name in _SCAN_ONLY | DEPTH_ONLY:
        return {}
    return dict(COUNTERS[format_name](dest))


def test_every_shipped_exporter_is_classified_for_the_mixed_asset() -> None:
    assert set(_SHIPPED) == (set(COUNTERS) | set(LANE_COUNTERS) | _SCAN_ONLY | DEPTH_ONLY)
    assert set(_REFUSING) <= set(_SHIPPED)


@pytest.mark.parametrize("format_name", _SHIPPED)
def test_a_mixed_asset_is_refused_by_every_exporter_without_lossy_consent(
    tmp_path: Path, format_name: str
) -> None:
    fixture = Fixture(tmp_path, images=1)
    release_id = _released_mixed(fixture)
    dest = tmp_path / "out"

    refusal = ExportSourceUnreadable if format_name in _WRITING_NONE else LossyExportNotConsented
    with pytest.raises(refusal):
        fixture.releases.export(release_id, exporters()[format_name], dest)

    assert not dest.exists()
    fixture.close()


@pytest.mark.parametrize("format_name", sorted(set(_SHIPPED) - set(_REFUSING)))
def test_a_mixed_asset_exports_what_each_format_declares_and_drops_the_rest(
    tmp_path: Path, format_name: str
) -> None:
    fixture = Fixture(tmp_path, images=1)
    release_id = _released_mixed(fixture)
    dest = tmp_path / "out"

    report = export_or_refused(fixture.releases, release_id, exporters()[format_name], dest)
    written = _written(format_name, dest)
    fixture.close()

    assert dest.exists() is (format_name not in _WRITING_NONE)
    statuses = {one.label_class: one.status for one in report.classes}
    assert statuses == {name: _documented_status(format_name, name) for name in SHAPES}
    expected = 0 if format_name in _SCAN_ONLY else 1
    assert {one.label_class: one.annotations for one in report.classes} == dict.fromkeys(
        SHAPES, expected
    )
    for one in report.classes:
        if one.status is ClassExportStatus.DROPPED:
            assert written.get(one.label_class, 0) == 0, one.label_class
        else:
            assert written.get(one.label_class, 0) == 1, one.label_class
    assert report.excluded_annotations == sum(
        status is ClassExportStatus.DROPPED for status in statuses.values()
    )
    assert not report.compatible


@pytest.mark.parametrize("format_name", sorted(_REFUSING))
def test_a_mixed_asset_is_refused_by_a_format_with_no_layout_for_it(
    tmp_path: Path, format_name: str
) -> None:
    fixture = Fixture(tmp_path, images=1)
    release_id = _released_mixed(fixture)
    dest = tmp_path / "out"

    with pytest.raises(ExportSourceUnreadable) as refused:
        fixture.releases.export(release_id, exporters()[format_name], dest, allow_lossy=True)
    fixture.close()

    assert _REFUSING[format_name] in str(refused.value)
    assert [path for path in dest.rglob("*") if path.is_file() and path.suffix != ".png"] == []


def test_a_mixed_asset_exports_to_ultralytics_through_a_target_without_pose(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=1)
    release_id = _released_mixed(fixture)
    plugin, target = resolve_target(exporters(), "yolov5")
    dest = tmp_path / "out"

    report = fixture.releases.export(
        release_id, plugin, dest, allow_lossy=True, target=target
    ).compatibility
    written = COUNTERS["ultralytics"](dest)
    fixture.close()

    kept = {
        one.label_class for one in report.classes if one.status is not ClassExportStatus.DROPPED
    }
    assert kept == {"sign", "lane"}
    assert dict(written) == {"sign": 1, "lane": 1}


# --- schema versions: the pin is what an annotation was judged against ---


def test_a_widening_version_moves_the_open_batch_but_not_the_labels_already_written(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    first, second = fixture.assets[:2]
    (early,) = fixture.annotations.add(job.id, [_valid(first, "sign")])
    assert early.schema_version == 1

    fixture.schemas.create_version(
        fixture.project.id, [*_CLASSES, LabelClass(name="extra", geometries=(GeometryType.BBOX,))]
    )
    (late,) = fixture.annotations.add(
        job.id, [_valid(second, "sign").model_copy(update={"schema_version": 1})]
    )

    assert fixture.annotations.get(early.id).schema_version == 1
    assert late.schema_version == fixture.batches.get(fixture.batch_id).schema_version == 2
    fixture.close()


def test_a_narrowing_version_leaves_the_open_batch_on_its_pin_and_the_release_catches_it(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=1)
    job = fixture.working()
    (asset_id,) = fixture.assets
    narrower = [item for item in _CLASSES if item.name != "lane"]

    published = fixture.schemas.create_version(fixture.project.id, narrower, allow_destructive=True)
    assert published.published.version == 2
    assert fixture.batches.get(fixture.batch_id).schema_version == 1
    (written,) = fixture.annotations.add(job.id, [_valid(asset_id, "lane")])
    assert written.schema_version == 1
    fixture.close_out(job)

    with pytest.raises(ReleaseContentWouldViolateSchema) as refused:
        fixture.releases.publish(fixture.dataset_id, "v1")

    assert [(item.label_class, item.annotations) for item in refused.value.blockers] == [
        ("lane", 1)
    ]
    assert fixture.releases.list(fixture.dataset_id) == []
    fixture.close()


def test_a_batch_approved_after_a_narrowing_cannot_write_the_dropped_class(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    narrower = [item for item in _CLASSES if item.name != "lane"]
    fixture.schemas.create_version(fixture.project.id, narrower, allow_destructive=True)
    job = fixture.working()

    with pytest.raises(LabelClassNotInSchema):
        fixture.annotations.add(
            job.id, [_valid(fixture.assets[0], "lane").model_copy(update={"schema_version": 2})]
        )
    fixture.close()


def test_a_class_with_annotations_cannot_be_dropped_by_any_flag(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    fixture.annotations.add(job.id, [_valid(fixture.assets[0], "lane")])
    narrower = [item for item in _CLASSES if item.name != "lane"]

    with pytest.raises(SchemaChangeWouldOrphan):
        fixture.schemas.create_version(fixture.project.id, narrower, allow_destructive=True)
    fixture.close()
