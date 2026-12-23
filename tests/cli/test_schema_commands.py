"""``visionset schema apply`` — a JSON document, refused in the right place.

Three failure modes and three exit codes, which is the point of the module: a
file that is not JSON and a document the domain will not accept are **usage**
errors at exit 2, while a change the *project's history* refuses is a domain
error at exit 1. Only the last is a ``VisionSetError``, and only the last can be
retried with a flag.
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

import pytest
from tests.cli._flow import (
    SCHEMA_DOCUMENT,
    ok,
    payload,
    run,
    schema_file,
    started_batch,
    usage_error,
    workspace,
)

from visionset.kernel.domain import Annotation, BboxGeometry, GeometryType
from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    AnnotationService,
    BatchService,
    JobService,
    WorkspaceService,
    schema_service,
)
from visionset.server import models
from visionset.server.models import SchemaVersionCreate


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    root = workspace(tmp_path)
    ok(root, "project", "create", "road-signs")
    return root


def _document(tmp_path: Path, classes: list[dict]) -> Path:
    path = tmp_path / "custom.json"
    path.write_text(json.dumps({"classes": classes}), encoding="utf-8")
    return path


# --- applying ----------------------------------------------------------------


def test_apply_creates_a_version_once_and_narrows_only_with_the_flag(
    root: Path, tmp_path: Path
) -> None:
    empty = run(root, "schema", "list", "-p", "road-signs")
    assert empty.stdout.splitlines() == ["VERSION  CLASSES  GEOMETRIES"]
    assert "no schema yet" in empty.stderr

    apply = ("schema", "apply", str(schema_file(tmp_path)), "-p", "road-signs")
    refused = run(root, *apply, "--provenance", "model")
    assert refused.exit_code == 2
    assert "--provenance" in usage_error(refused)
    assert payload(root, "schema", "list", "-p", "road-signs")["items"] == []

    described = ("--description", "Adds sign for the night set", "--provenance", "annotation")
    document = payload(root, *apply, *described)
    version = document["published"]
    assert [c["name"] for c in version["classes"]] == ["sign"]
    assert version["classes"][0]["attributes"][0]["name"] == "occluded"
    assert version["provenance"] == "annotation"
    assert version["description"] == "Adds sign for the night set"
    # A fresh project has no batch to move, and empty is the ordinary answer.
    assert document["advanced_batches"] == []

    # Safe to leave in a provisioning script: the version already in force comes back.
    assert ok(root, *apply) == "1"
    (listed,) = payload(root, "schema", "list", "-p", "road-signs")["items"]
    assert listed["provenance"] == "annotation"
    assert listed["description"] == "Adds sign for the night set"
    rows = ok(root, "schema", "list", "-p", "road-signs").splitlines()
    assert rows[1].split() == ["1", "1", "bbox"]

    narrowed = _document(tmp_path, [{"name": "lane", "geometries": ["bbox"]}])
    refused = run(root, "schema", "apply", str(narrowed), "-p", "road-signs")
    assert refused.exit_code == 1, refused.output
    assert ok(root, "schema", "apply", str(narrowed), "-p", "road-signs", "--allow-destructive")


def test_the_same_document_is_a_valid_request_body(tmp_path: Path) -> None:
    # The cross-surface claim, tested rather than promised: one schema file works
    # against ``visionset schema apply`` and against
    # ``POST /projects/{id}/schema/versions``.
    SchemaVersionCreate.model_validate(SCHEMA_DOCUMENT)


# --- refusing a bad file: exit 2 ---------------------------------------------


def test_a_file_the_schema_cannot_be_read_from_exits_two_and_says_why(
    root: Path, tmp_path: Path
) -> None:
    # The document parses *through* ``LabelClass``, so the messages are the kernel's own.
    # Each one is matched as a whole phrase: the message echoes the file path, and pytest
    # names that path after this test (#535).
    select = {"name": "condition", "kind": "select"}
    path = tmp_path / "given.json"
    for text, message in (
        ("{not json", "not valid JSON"),
        (json.dumps({"labels": []}), 'must be an object with a "classes" list'),
        *(
            (json.dumps({"classes": [one]}), message)
            for one, message in (
                (
                    {"name": "sign", "geometries": ["bbox"], "attributes": [select]},
                    "needs at least one option",
                ),
                ({"name": "   ", "geometries": ["bbox"]}, "classes.0.name"),
                (
                    {**_FACE, "keypoints": {"names": ["a", "b"], "skeleton": [[0, 1], [1, 0]]}},
                    "appears twice",
                ),
                ({**_WORD, "text": {"transcription": "reading"}}, "declares no such attribute"),
                ({**_WORD, "geometries": ["mask"]}, "bbox, obb or polygon only"),
            )
        ),
    ):
        path.write_text(text, encoding="utf-8")
        result = run(root, "schema", "apply", str(path), "-p", "road-signs")
        assert result.exit_code == 2, result.output
        assert message in usage_error(result)

    absent = run(root, "schema", "apply", str(tmp_path / "absent.json"), "-p", "road-signs")
    assert absent.exit_code == 2, absent.output
    neither = run(root, "schema", "apply", "-p", "road-signs")
    assert neither.exit_code == 2, neither.output
    assert "--class" in usage_error(neither)
    file = str(schema_file(tmp_path))
    both = run(root, "schema", "apply", file, "-p", "road-signs", *_inline("car"))
    assert both.exit_code == 2, both.output
    assert "not both" in usage_error(both)
    assert payload(root, "schema", "list", "-p", "road-signs")["items"] == []


def test_an_unimplemented_geometry_exits_one(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A legal ``GeometryType`` member parses; it is the *service* that refuses one
    # with no implementation. A domain refusal, therefore exit 1. Every member is
    # implemented today, so the set is narrowed to keep the guard reachable.
    monkeypatch.setattr(
        schema_service,
        "IMPLEMENTED_GEOMETRIES",
        frozenset(GeometryType) - {GeometryType.KEYPOINTS},
    )
    path = _document(tmp_path, [{"name": "face", "geometries": ["keypoints"]}])
    result = run(root, "schema", "apply", str(path), "-p", "road-signs")
    assert result.exit_code == 1, result.output
    assert "no geometry implementation" in result.stderr


_SPEC = {"names": ["left_eye", "right_eye", "nose"], "skeleton": [[2, 0], [0, 1]]}
_FACE = {"name": "face", "geometries": ["keypoints"], "keypoints": _SPEC}


def test_keypoint_and_text_classes_list_back_verbatim_and_apply_back_unchanged(
    root: Path, tmp_path: Path
) -> None:
    sign = {"name": "sign", "geometries": ["bbox"]}
    apply = ("schema", "apply", str(_document(tmp_path, [sign, _FACE, _WORD])), "-p", "road-signs")
    ok(root, *apply)

    (version,) = payload(root, "schema", "list", "-p", "road-signs")["items"]
    classes = {one["name"]: one for one in version["classes"]}
    assert classes["face"]["keypoints"] == _SPEC
    assert classes["word"]["text"] == _WORD["text"]
    assert (classes["sign"]["keypoints"], classes["sign"]["text"]) == (None, None)

    # The ``--json`` class is also the input shape, so a printed spec re-applies as is.
    again = tmp_path / "again.json"
    again.write_text(json.dumps({"classes": version["classes"]}), encoding="utf-8")
    assert ok(root, "schema", "apply", str(again), "-p", "road-signs") == "1"

    # Dropping a designation is no narrowing, so it needs no flag.
    _document(tmp_path, [sign, _FACE, {**_WORD, "text": None}])
    assert ok(root, *apply) == "2"


def test_a_draft_keeps_unfinished_keypoints_and_text(root: Path, tmp_path: Path) -> None:
    keypoints = {"names": ["left_eye", ""], "skeleton": [[0, 3]]}
    text = {"transcription": "", "legibility": "legible"}
    path = _document(tmp_path, [{**_FACE, "keypoints": keypoints}, {**_WORD, "text": text}])
    ok(root, "schema", "draft", "set", str(path), "-p", "road-signs")

    face, word = payload(root, "schema", "draft", "show", "-p", "road-signs")["classes"]

    assert face["keypoints"] == keypoints
    assert word["text"] == {**text, "reading_order": None}


_WORD = {
    "name": "word",
    "geometries": ["obb"],
    "attributes": [
        {"name": "text", "kind": "string"},
        {"name": "legible", "kind": "boolean"},
        {"name": "order", "kind": "number"},
    ],
    "text": {"transcription": "text", "legibility": "legible", "reading_order": "order"},
}


# --- refusing a narrowing change: exit 1, retryable with a flag ---------------


# --- list --------------------------------------------------------------------


def _orphaning_project(root: Path, tmp_path: Path) -> tuple[str, str, list[str]]:
    name, batch = started_batch(root, tmp_path)
    with WorkspaceService.open(root) as service:
        (job,) = BatchService(service).jobs(UUID(batch))
        JobService(service).start(job.id)
        assets = list(BatchService(service).get(UUID(batch)).asset_ids)[:2]
        AnnotationService(service).add(
            job.id,
            [
                Annotation(
                    asset_id=asset,
                    label_class="sign",
                    schema_version=1,
                    geometry=BboxGeometry(x=1, y=2, width=30, height=40),
                    provenance="human",
                )
                for asset in assets
            ],
        )
    return name, batch, [str(a) for a in assets]


def _lane_only(tmp_path: Path) -> Path:
    return _document(tmp_path, [{"name": "lane", "geometries": ["polyline"]}])


def test_blocking_assets_lists_the_frames_a_narrowing_would_orphan(
    tmp_path: Path,
) -> None:
    root = workspace(tmp_path)
    name, batch, labeled = _orphaning_project(root, tmp_path)
    proposal = _lane_only(tmp_path)

    result = run(root, "schema", "blocking-assets", str(proposal), "-p", name)

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines()[0].split() == ["ASSET", "ANNOTATIONS", "CLASSES", "BATCHES"]
    rows = [line.split() for line in result.stdout.splitlines()[1:]]
    assert {row[0] for row in rows} == set(labeled)
    assert all(row[1:] == ["1", "sign", batch] for row in rows)

    listed = payload(root, "schema", "blocking-assets", str(proposal), "-p", name)
    assert listed["total"] == 2
    assert {item["asset"]["id"] for item in listed["items"]} == set(labeled)
    assert models.BlockingAssetPage.model_validate(listed).total == 2


# --- applying inline classes -------------------------------------------------


def _inline(*specs: str) -> list[str]:
    return [arg for spec in specs for arg in ("--class", spec)]


def _classes(root: Path) -> list[dict]:
    (version,) = payload(root, "schema", "list", "-p", "road-signs")["items"]
    return version["classes"]


def test_inline_classes_parse_names_and_geometries_and_invent_nothing(root: Path) -> None:
    specs = _inline(
        "car",
        "vehicle: obb , bbox",
        "lane:polyline",
        "  traffic light :polygon",
        "face:keypoints",
        "word:obb",
    )
    assert ok(root, "schema", "apply", "-p", "road-signs", *specs) == "1"
    classes = _classes(root)
    assert {c["name"]: c["geometries"] for c in classes} == {
        "car": ["bbox"],
        "vehicle": ["bbox", "obb"],
        "lane": ["polyline"],
        "traffic light": ["polygon"],
        "face": ["keypoints"],
        "word": ["obb"],
    }
    assert all((c["keypoints"], c["text"]) == (None, None) for c in classes)


def test_a_malformed_or_repeated_inline_class_publishes_nothing(root: Path) -> None:
    for spec, fragment in (
        ("", "no class name"),
        (":bbox", "no class name"),
        ("  :bbox", "no class name"),
        ("car:", "empty geometry"),
        ("car:bbox,", "empty geometry"),
        ("car:,bbox", "empty geometry"),
        ("car:circle", "unknown geometry 'circle'"),
        ("car:BBOX", "unknown geometry 'BBOX'"),
        ("a:b", "unknown geometry 'b'"),
    ):
        result = run(root, "schema", "apply", "-p", "road-signs", *_inline("ok:bbox", spec))
        assert result.exit_code == 2, (spec, result.output)
        assert fragment in usage_error(result), spec
    repeated = run(root, "schema", "apply", "-p", "road-signs", *_inline("car", "CAR:obb"))
    assert repeated.exit_code == 1, repeated.output
    assert payload(root, "schema", "list", "-p", "road-signs")["items"] == []


def test_inline_and_file_publish_the_same_version(root: Path, tmp_path: Path) -> None:
    ok(root, "project", "create", "other")
    path = _document(
        tmp_path,
        [{"name": "car", "geometries": ["bbox"]}, {"name": "van", "geometries": ["bbox", "obb"]}],
    )
    from_file = payload(root, "schema", "apply", str(path), "-p", "road-signs")
    from_flags = payload(root, "schema", "apply", "-p", "other", *_inline("car", "van:obb,bbox"))
    assert from_flags["published"]["classes"] == from_file["published"]["classes"]


def test_inline_narrowing_cannot_orphan_annotations_even_with_the_flag(tmp_path: Path) -> None:
    root = workspace(tmp_path)
    name, _batch, _labeled = _orphaning_project(root, tmp_path)
    result = run(
        root, "schema", "apply", "-p", name, *_inline("lane:polyline"), "--allow-destructive"
    )
    assert result.exit_code == 1, result.output
    assert "annotation" in result.stderr
