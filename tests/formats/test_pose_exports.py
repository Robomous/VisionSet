"""COCO and YOLO pose exports of several people, decoded here with plain ``json`` and ``str``.

Nothing in this module reads an export through a VisionSet reader: each file is
parsed by hand against the format's own published layout, so a writer and a
reader that agree on a mistake cannot pass together. The people are
``tests.fixtures.pose``'s simulated ones, facing the camera, so a writer that
swapped left and right joints moves a coordinate these tests compare.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.fixtures.media import write_image
from tests.fixtures.pose import (
    COCO_NAMES,
    COCO_SKELETON,
    COMPLETE,
    HEIGHT,
    INCOMPLETE,
    PEOPLE,
    PERSON,
    PROPOSED,
    SIMULATED_MODEL_REF,
    SPARSE,
    WIDTH,
)

from visionset.formats.coco import ANNOTATIONS_DIRNAME, CocoExporter, CocoImporter
from visionset.formats.ultralytics import DATA_FILENAME, UltralyticsExporter
from visionset.kernel import LossyExportNotConsented
from visionset.kernel.domain import (
    Annotation,
    ImportConsent,
    ImportLossKind,
    KeypointsGeometry,
    VertexVisibility,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    ImportService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    SourceService,
    WorkspaceService,
)

V = VertexVisibility
SLOTS = len(COCO_NAMES)
#: Six decimals of a normalized coordinate, scaled back by the picture's longer side, with
#: room for the float error of the scale itself.
YOLO_TOLERANCE = 1e-6 * WIDTH
LEFT_RIGHT = [
    (COCO_NAMES.index(name), COCO_NAMES.index(name.replace("left_", "right_")))
    for name in COCO_NAMES
    if name.startswith("left_")
]


def _label(role: str) -> Annotation:
    confidence = PROPOSED.get(role)
    return Annotation(
        asset_id=uuid4(),
        label_class=PERSON.name,
        schema_version=1,
        geometry=PEOPLE[role],
        provenance="human" if confidence is None else "model",
        model_ref=None if confidence is None else SIMULATED_MODEL_REF,
        confidence=confidence,
    )


def _publish(workspace: WorkspaceService, project_id: UUID, batch_id: UUID) -> UUID:
    batches, jobs = BatchService(workspace), JobService(workspace)
    (job,) = batches.jobs(batch_id)
    jobs.complete(job.id)
    batches.complete(batch_id)
    DatasetService(workspace).promote(batch_id)
    dataset_id = ProjectService(workspace).get_dataset(project_id).id
    return ReleaseService(workspace).publish(dataset_id, "v1").id


@pytest.fixture
def released(tmp_path: Path) -> Iterator[tuple[WorkspaceService, UUID]]:
    """Three people on one picture and nobody on a second, published as one release."""
    workspace = WorkspaceService.init(tmp_path / "ws")
    project = ProjectService(workspace).create("people")
    SchemaService(workspace).create_version(project.id, [PERSON])
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    for index in range(2):
        write_image(incoming / f"still-{index}.png", size=(WIDTH, HEIGHT), seed=index)
    source = SourceService(workspace).register_images(project.id, incoming)
    run = IngestService(workspace).ingest(source.id, batch_name="first")
    assert run.batch_id is not None
    batches, jobs = BatchService(workspace), JobService(workspace)
    batches.approve(run.batch_id)
    (job,) = batches.jobs(run.batch_id)
    batches.start(run.batch_id)
    jobs.start(job.id)
    crowded, empty = batches.assets(run.batch_id)
    AnnotationService(workspace).add(
        job.id, [_label(role).model_copy(update={"asset_id": crowded.id}) for role in PEOPLE]
    )
    jobs.mark(job.id, empty.id, "annotated")
    release_id = _publish(workspace, project.id, run.batch_id)
    yield workspace, release_id
    workspace.close()


def _triplets(flat: list[Any]) -> list[tuple[float, float, int]]:
    assert len(flat) == 3 * SLOTS
    return [(flat[i], flat[i + 1], flat[i + 2]) for i in range(0, len(flat), 3)]


def _expected_triplets(geometry: KeypointsGeometry) -> list[tuple[float, float, int]]:
    states = geometry.visibility or (V.VISIBLE,) * SLOTS
    return [
        (0, 0, 0) if state is V.UNLABELED else (x, y, int(state))
        for (x, y), state in zip(geometry.points, states, strict=True)
    ]


def _assert_left_stays_left(points: list[tuple[float, float, int]]) -> None:
    for left, right in LEFT_RIGHT:
        if points[left][2] and points[right][2]:
            assert points[left][0] > points[right][0], (COCO_NAMES[left], COCO_NAMES[right])


def test_coco_writes_each_person_as_named_ordered_triplets_with_provenance(
    released: tuple[WorkspaceService, UUID], tmp_path: Path
) -> None:
    workspace, release_id = released
    dest = tmp_path / "coco"
    ReleaseService(workspace).export(release_id, CocoExporter(), dest)

    (document_path,) = sorted((dest / ANNOTATIONS_DIRNAME).glob("*.json"))
    document = json.loads(document_path.read_text(encoding="utf-8"))
    (category,) = document["categories"]
    assert category["name"] == "person"
    assert category["keypoints"] == list(COCO_NAMES)
    assert category["skeleton"] == [[a + 1, b + 1] for a, b in COCO_SKELETON]

    rows = sorted(document["annotations"], key=lambda row: row["keypoints"][0])
    assert {row["image_id"] for row in rows} == {rows[0]["image_id"]}
    assert len(rows) == 3
    for row, geometry in zip(rows, (COMPLETE, INCOMPLETE, SPARSE), strict=True):
        triplets = _triplets(row["keypoints"])
        assert triplets == _expected_triplets(geometry)
        assert row["num_keypoints"] == sum(1 for _, _, v in triplets if v > 0)
        _assert_left_stays_left(triplets)

    complete, incomplete, sparse = rows
    assert complete["num_keypoints"] == SLOTS
    assert incomplete["keypoints"][3 * COCO_NAMES.index("left_wrist") + 2] == 1
    assert incomplete["keypoints"][3 * COCO_NAMES.index("left_ankle") :][:3] == [0, 0, 0]
    assert sparse["num_keypoints"] == 7
    assert [row["visionset"]["provenance"] for row in rows] == ["human", "model", "model"]
    assert [row["visionset"]["model_ref"] for row in rows] == [
        None,
        SIMULATED_MODEL_REF,
        SIMULATED_MODEL_REF,
    ]
    assert [row["visionset"]["confidence"] for row in rows] == [
        None,
        PROPOSED["incomplete"],
        PROPOSED["sparse"],
    ]


def test_yolo_pose_writes_each_person_as_one_row_in_slot_order_without_flip_idx(
    released: tuple[WorkspaceService, UUID], tmp_path: Path
) -> None:
    workspace, release_id = released
    dest = tmp_path / "yolo"
    with pytest.raises(LossyExportNotConsented, match="keypoint names"):
        ReleaseService(workspace).export(release_id, UltralyticsExporter(), dest)
    ReleaseService(workspace).export(release_id, UltralyticsExporter(), dest, allow_lossy=True)

    descriptor = (dest / DATA_FILENAME).read_text(encoding="utf-8")
    assert f"kpt_shape: [{SLOTS}, 3]" in descriptor.splitlines()
    assert "flip_idx" not in descriptor

    files = {path.name: path.read_text(encoding="utf-8") for path in dest.rglob("labels/**/*.txt")}
    assert sorted(len(text.splitlines()) for text in files.values()) == [0, 3]
    (crowded,) = [text for text in files.values() if text]
    decoded = []
    for line in crowded.splitlines():
        fields = line.split()
        assert len(fields) == 5 + 3 * SLOTS
        assert fields[0] == "0"
        values = fields[5:]
        decoded.append(
            [
                (float(values[i]) * WIDTH, float(values[i + 1]) * HEIGHT, int(values[i + 2]))
                for i in range(0, len(values), 3)
            ]
        )
    decoded.sort(key=lambda person: person[0][0])

    for person, geometry in zip(decoded, (COMPLETE, INCOMPLETE, SPARSE), strict=True):
        expected = _expected_triplets(geometry)
        for (x, y, v), (ex, ey, ev) in zip(person, expected, strict=True):
            assert v == ev
            assert abs(x - ex) <= YOLO_TOLERANCE
            assert abs(y - ey) <= YOLO_TOLERANCE
        _assert_left_stays_left(person)
    assert [v for _, _, v in decoded[1]].count(0) == 2
    assert [v for _, _, v in decoded[1]].count(1) == 2


def _coco_source(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    """A COCO keypoints dataset written by hand, as a third-party tool would."""
    src = tmp_path / "source"
    write_image(src / "images" / "train2017" / "a.png", size=(WIDTH, HEIGHT), seed=7)
    rows = []
    for index, geometry in enumerate((COMPLETE, INCOMPLETE, SPARSE), start=1):
        flat = [value for triplet in _expected_triplets(geometry) for value in triplet]
        rows.append(
            {
                "id": index,
                "image_id": 1,
                "category_id": 1,
                "bbox": [0, 0, 1, 1],
                "area": 1,
                "iscrowd": 0,
                "keypoints": flat,
                "num_keypoints": sum(1 for v in flat[2::3] if v),
            }
        )
    document = {
        "images": [{"id": 1, "file_name": "a.png", "width": WIDTH, "height": HEIGHT}],
        "annotations": rows,
        "categories": [
            {
                "id": 1,
                "name": "person",
                "supercategory": "person",
                "keypoints": list(COCO_NAMES),
                "skeleton": [[a + 1, b + 1] for a, b in COCO_SKELETON],
            }
        ],
    }
    target = src / "annotations" / "person_keypoints_train2017.json"
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(document), encoding="utf-8")
    return src, document


def test_an_imported_coco_pose_dataset_exports_back_with_every_keypoint_unchanged(
    tmp_path: Path,
) -> None:
    src, original = _coco_source(tmp_path)
    workspace = WorkspaceService.init(tmp_path / "ws")
    project = ProjectService(workspace).create("imported")
    consent = ImportConsent(kinds=frozenset({ImportLossKind.GEOMETRY}))
    run = ImportService(workspace).commit(project.id, CocoImporter(), src, consent=consent)
    assert run.batch_id is not None
    (schema,) = SchemaService(workspace).list_versions(project.id)
    (person,) = schema.classes
    assert person.keypoints is not None
    assert person.keypoints.names == COCO_NAMES
    assert person.keypoints.skeleton == COCO_SKELETON

    batches, jobs = BatchService(workspace), JobService(workspace)
    (job,) = batches.jobs(run.batch_id)
    batches.start(run.batch_id)
    jobs.start(job.id)
    release_id = _publish(workspace, project.id, run.batch_id)
    dest = tmp_path / "exported"
    ReleaseService(workspace).export(release_id, CocoExporter(), dest)
    workspace.close()

    (document_path,) = sorted((dest / ANNOTATIONS_DIRNAME).glob("*.json"))
    exported = json.loads(document_path.read_text(encoding="utf-8"))
    (category,) = exported["categories"]
    assert (category["keypoints"], category["skeleton"]) == (
        original["categories"][0]["keypoints"],
        original["categories"][0]["skeleton"],
    )

    def keyed(rows: list[dict[str, Any]]) -> list[tuple[list[Any], int]]:
        return sorted(
            ((row["keypoints"], row["num_keypoints"]) for row in rows),
            key=lambda pair: pair[0][0],
        )

    assert keyed(exported["annotations"]) == keyed(original["annotations"])
