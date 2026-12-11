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


def test_apply_creates_version_one(root: Path, tmp_path: Path) -> None:
    assert ok(root, "schema", "apply", str(schema_file(tmp_path)), "-p", "road-signs") == "1"


def test_applying_the_same_document_again_adds_nothing(root: Path, tmp_path: Path) -> None:
    """Which is what makes this safe to leave in a provisioning script.

    The version already in force is what comes back, so the caller reads the same
    number twice rather than a history of versions that changed nothing.
    """
    file = schema_file(tmp_path)
    ok(root, "schema", "apply", str(file), "-p", "road-signs")
    assert ok(root, "schema", "apply", str(file), "-p", "road-signs") == "1"
    assert len(payload(root, "schema", "list", "-p", "road-signs")["items"]) == 1


def test_the_classes_survive_the_round_trip(root: Path, tmp_path: Path) -> None:
    # `--json` answers a publication since #381: the version, plus the open
    # batches that moved onto it.
    document = payload(root, "schema", "apply", str(schema_file(tmp_path)), "-p", "road-signs")
    version = document["published"]
    assert [c["name"] for c in version["classes"]] == ["sign"]
    assert version["classes"][0]["attributes"][0]["name"] == "occluded"
    # A fresh project has no batch to move, and empty is the ordinary answer.
    assert document["advanced_batches"] == []


def test_apply_records_the_version_as_curated(root: Path, tmp_path: Path) -> None:
    """Applying an authored document from a file is the curated act by construction.

    Asserted through ``--json`` rather than by reading the database, because the
    projection is what a caller can actually see — and it is the same field the
    REST wire publishes.
    """
    document = payload(root, "schema", "apply", str(schema_file(tmp_path)), "-p", "road-signs")
    assert document["published"]["provenance"] == "curated"
    assert document["published"]["description"] is None


def test_apply_records_the_description_and_provenance_it_is_given(
    root: Path, tmp_path: Path
) -> None:
    document = payload(
        root,
        "schema",
        "apply",
        str(schema_file(tmp_path)),
        "-p",
        "road-signs",
        "--description",
        "Adds sign for the night set",
        "--provenance",
        "annotation",
    )
    assert document["published"]["provenance"] == "annotation"
    assert document["published"]["description"] == "Adds sign for the night set"
    listed = payload(root, "schema", "list", "-p", "road-signs")["items"][0]
    assert listed["provenance"] == "annotation"
    assert listed["description"] == "Adds sign for the night set"


def test_apply_refuses_a_provenance_outside_the_domains_words(root: Path, tmp_path: Path) -> None:
    result = run(
        root,
        "schema",
        "apply",
        str(schema_file(tmp_path)),
        "-p",
        "road-signs",
        "--provenance",
        "model",
    )
    assert result.exit_code == 2
    assert "--provenance" in usage_error(result)
    assert payload(root, "schema", "list", "-p", "road-signs")["items"] == []


def test_the_same_document_is_a_valid_request_body(tmp_path: Path) -> None:
    # The cross-surface claim, tested rather than promised: one schema file works
    # against ``visionset schema apply`` and against
    # ``POST /projects/{id}/schema/versions``.
    SchemaVersionCreate.model_validate(SCHEMA_DOCUMENT)


# --- refusing a bad file: exit 2 ---------------------------------------------


def test_a_file_that_is_not_json_exits_two(root: Path, tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    result = run(root, "schema", "apply", str(path), "-p", "road-signs")
    assert result.exit_code == 2, result.output
    assert "not valid JSON" in usage_error(result)


def test_a_document_with_no_classes_key_exits_two(root: Path, tmp_path: Path) -> None:
    path = tmp_path / "empty.json"
    path.write_text(json.dumps({"labels": []}), encoding="utf-8")
    result = run(root, "schema", "apply", str(path), "-p", "road-signs")
    assert result.exit_code == 2, result.output
    # The whole phrase, not the bare word, and the reason is a coincidence worth
    # not depending on. The message interpolates ``file``, which is under
    # ``tmp_path``, which pytest names after this test — and ``"classes"`` is a
    # word in that name. It does not collide only because pytest truncates the
    # directory to **30 characters**, which lands on
    # ``test_a_document_with_no_classe0``, one character short. Rename the test,
    # or nest the file one directory deeper, and a one-word assertion starts
    # matching the path instead of the message with nothing to show for it.
    # ``test_a_select_with_no_options_…`` is the same rule falling the other way:
    # its truncation keeps ``options``, and its assertion was reading the path
    # (#535).
    assert 'must be an object with a "classes" list' in usage_error(result)


def test_a_file_that_is_not_there_exits_two(root: Path, tmp_path: Path) -> None:
    result = run(root, "schema", "apply", str(tmp_path / "absent.json"), "-p", "road-signs")
    assert result.exit_code == 2, result.output


def test_a_select_with_no_options_exits_two_in_the_domains_words(
    root: Path, tmp_path: Path
) -> None:
    # The document parses *through* ``LabelClass``, so the kernel's own validator
    # is what refuses — nothing about attributes is restated in the CLI.
    path = _document(
        tmp_path,
        [
            {
                "name": "sign",
                "geometries": ["bbox"],
                "attributes": [{"name": "condition", "kind": "select"}],
            }
        ],
    )
    result = run(root, "schema", "apply", str(path), "-p", "road-signs")
    assert result.exit_code == 2, result.output
    # The kernel's own wording, singular. ``"options"`` used to stand here and
    # passed for the wrong reason: pytest names ``tmp_path`` after the test, so
    # ``test_a_select_with_no_options_…`` was interpolated into the message and
    # matched — the assertion would have held with the CLI printing anything at
    # all, as long as it echoed the path back.
    assert "needs at least one option" in usage_error(result)


def test_a_blank_class_name_exits_two_and_says_where(root: Path, tmp_path: Path) -> None:
    path = _document(tmp_path, [{"name": "   ", "geometries": ["bbox"]}])
    result = run(root, "schema", "apply", str(path), "-p", "road-signs")
    assert result.exit_code == 2, result.output
    assert "classes.0.name" in usage_error(result)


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


def test_a_keypoint_spec_applies_and_lists_back_verbatim(root: Path, tmp_path: Path) -> None:
    path = _document(tmp_path, [{"name": "sign", "geometries": ["bbox"]}, _FACE])
    ok(root, "schema", "apply", str(path), "-p", "road-signs")

    (version,) = payload(root, "schema", "list", "-p", "road-signs")["items"]
    classes = {one["name"]: one for one in version["classes"]}

    assert classes["face"]["keypoints"] == _SPEC
    assert classes["sign"]["keypoints"] is None


def test_a_listed_class_applies_back_unchanged(root: Path, tmp_path: Path) -> None:
    # The ``--json`` class is also the input shape, so a printed spec re-applies as is.
    ok(root, "schema", "apply", str(_document(tmp_path, [_FACE])), "-p", "road-signs")
    (version,) = payload(root, "schema", "list", "-p", "road-signs")["items"]
    again = tmp_path / "again.json"
    again.write_text(json.dumps({"classes": version["classes"]}), encoding="utf-8")

    assert ok(root, "schema", "apply", str(again), "-p", "road-signs") == "1"


def test_an_invalid_keypoint_spec_exits_two_and_says_why(root: Path, tmp_path: Path) -> None:
    looped = {**_FACE, "keypoints": {"names": ["a", "b"], "skeleton": [[0, 1], [1, 0]]}}
    result = run(root, "schema", "apply", str(_document(tmp_path, [looped])), "-p", "road-signs")
    assert result.exit_code == 2, result.output
    assert "appears twice" in usage_error(result)


def test_a_draft_keeps_an_unfinished_keypoint_spec(root: Path, tmp_path: Path) -> None:
    unfinished = {"names": ["left_eye", ""], "skeleton": [[0, 3]]}
    path = _document(tmp_path, [{**_FACE, "keypoints": unfinished}])
    ok(root, "schema", "draft", "set", str(path), "-p", "road-signs")

    draft = payload(root, "schema", "draft", "show", "-p", "road-signs")

    assert draft["classes"][0]["keypoints"] == unfinished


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


def test_a_text_designation_applies_and_lists_back_verbatim(root: Path, tmp_path: Path) -> None:
    path = _document(tmp_path, [{"name": "sign", "geometries": ["bbox"]}, _WORD])
    ok(root, "schema", "apply", str(path), "-p", "road-signs")

    (version,) = payload(root, "schema", "list", "-p", "road-signs")["items"]
    classes = {one["name"]: one for one in version["classes"]}

    assert classes["word"]["text"] == _WORD["text"]
    assert classes["sign"]["text"] is None


def test_a_listed_text_class_applies_back_unchanged(root: Path, tmp_path: Path) -> None:
    ok(root, "schema", "apply", str(_document(tmp_path, [_WORD])), "-p", "road-signs")
    (version,) = payload(root, "schema", "list", "-p", "road-signs")["items"]
    again = tmp_path / "again.json"
    again.write_text(json.dumps({"classes": version["classes"]}), encoding="utf-8")

    assert ok(root, "schema", "apply", str(again), "-p", "road-signs") == "1"


def test_a_designation_naming_a_missing_attribute_exits_two_and_says_why(
    root: Path, tmp_path: Path
) -> None:
    broken = {**_WORD, "text": {"transcription": "reading"}}
    result = run(root, "schema", "apply", str(_document(tmp_path, [broken])), "-p", "road-signs")
    assert result.exit_code == 2, result.output
    assert "declares no such attribute" in usage_error(result)


def test_a_text_class_may_not_be_a_mask(root: Path, tmp_path: Path) -> None:
    broken = {**_WORD, "geometries": ["mask"]}
    result = run(root, "schema", "apply", str(_document(tmp_path, [broken])), "-p", "road-signs")
    assert result.exit_code == 2, result.output
    assert "bbox, obb or polygon only" in usage_error(result)


def test_a_draft_keeps_an_unfinished_text_designation(root: Path, tmp_path: Path) -> None:
    unfinished = {"transcription": "", "legibility": "legible"}
    path = _document(tmp_path, [{**_WORD, "text": unfinished}])
    ok(root, "schema", "draft", "set", str(path), "-p", "road-signs")

    draft = payload(root, "schema", "draft", "show", "-p", "road-signs")

    assert draft["classes"][0]["text"] == {**unfinished, "reading_order": None}


def test_dropping_a_designation_exits_one_until_the_flag(root: Path, tmp_path: Path) -> None:
    ok(root, "schema", "apply", str(_document(tmp_path, [_WORD])), "-p", "road-signs")
    bare = _document(tmp_path, [{**_WORD, "text": None}])

    refused = run(root, "schema", "apply", str(bare), "-p", "road-signs")

    assert refused.exit_code == 1, refused.output
    assert ok(root, "schema", "apply", str(bare), "-p", "road-signs", "--allow-destructive")


def test_inline_classes_carry_no_invented_designation(root: Path) -> None:
    ok(root, "schema", "apply", "-p", "road-signs", *_inline("word:obb"))
    (word,) = _classes(root)
    assert word["text"] is None


# --- refusing a narrowing change: exit 1, retryable with a flag ---------------


def test_removing_a_class_exits_one_until_the_flag(root: Path, tmp_path: Path) -> None:
    ok(root, "schema", "apply", str(schema_file(tmp_path)), "-p", "road-signs")
    narrowed = _document(tmp_path, [{"name": "lane", "geometries": ["bbox"]}])
    refused = run(root, "schema", "apply", str(narrowed), "-p", "road-signs")
    assert refused.exit_code == 1, refused.output
    assert ok(root, "schema", "apply", str(narrowed), "-p", "road-signs", "--allow-destructive")


# --- list --------------------------------------------------------------------


def test_list_is_empty_for_a_schemaless_project(root: Path) -> None:
    result = run(root, "schema", "list", "-p", "road-signs")
    assert result.stdout.splitlines() == ["VERSION  CLASSES  GEOMETRIES"]
    assert "no schema yet" in result.stderr


def test_list_names_each_versions_geometries(root: Path, tmp_path: Path) -> None:
    ok(root, "schema", "apply", str(schema_file(tmp_path)), "-p", "road-signs")
    rows = ok(root, "schema", "list", "-p", "road-signs").splitlines()
    assert rows[1].split() == ["1", "1", "bbox"]


def test_list_json_is_the_envelope(root: Path, tmp_path: Path) -> None:
    ok(root, "schema", "apply", str(schema_file(tmp_path)), "-p", "road-signs")
    document = payload(root, "schema", "list", "-p", "road-signs")
    assert document["total"] == 1
    assert document["items"][0]["version"] == 1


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


def test_blocking_assets_pages_with_a_stable_total(tmp_path: Path) -> None:
    root = workspace(tmp_path)
    name, _, _ = _orphaning_project(root, tmp_path)
    proposal = str(_lane_only(tmp_path))
    args = ("schema", "blocking-assets", proposal, "-p", name)

    everything = payload(root, *args)
    first = payload(root, *args, "--limit", "1")
    second = payload(root, *args, "--limit", "1", "--offset", "1")

    assert first["total"] == second["total"] == 2
    assert [first["items"][0], second["items"][0]] == everything["items"]
    assert payload(root, *args, "--offset", "9") == {"items": [], "total": 2}


def test_an_additive_proposal_blocks_nothing(tmp_path: Path) -> None:
    root = workspace(tmp_path)
    name, _, _ = _orphaning_project(root, tmp_path)

    listed = payload(root, "schema", "blocking-assets", str(schema_file(tmp_path)), "-p", name)

    assert listed == {"items": [], "total": 0}


# --- applying inline classes -------------------------------------------------


def _inline(*specs: str) -> list[str]:
    return [arg for spec in specs for arg in ("--class", spec)]


def _classes(root: Path) -> list[dict]:
    (version,) = payload(root, "schema", "list", "-p", "road-signs")["items"]
    return version["classes"]


def test_one_inline_class_defaults_to_a_bbox(root: Path) -> None:
    assert ok(root, "schema", "apply", "-p", "road-signs", *_inline("car")) == "1"
    (only,) = _classes(root)
    assert (only["name"], only["geometries"]) == ("car", ["bbox"])


def test_several_inline_classes_and_geometries(root: Path) -> None:
    ok(
        root,
        "schema",
        "apply",
        "-p",
        "road-signs",
        *_inline("car:bbox", "vehicle: obb , bbox", "lane:polyline"),
    )
    assert {c["name"]: c["geometries"] for c in _classes(root)} == {
        "car": ["bbox"],
        "vehicle": ["bbox", "obb"],
        "lane": ["polyline"],
    }


def test_a_quoted_name_keeps_its_spaces(root: Path) -> None:
    ok(root, "schema", "apply", "-p", "road-signs", *_inline("  traffic light :polygon"))
    assert [c["name"] for c in _classes(root)] == ["traffic light"]


def test_the_geometry_follows_the_last_colon(root: Path) -> None:
    result = run(root, "schema", "apply", "-p", "road-signs", *_inline("a:b"))
    assert result.exit_code == 2, result.output
    assert "unknown geometry 'b'" in usage_error(result)


@pytest.mark.parametrize(
    ("spec", "fragment"),
    [
        ("", "no class name"),
        (":bbox", "no class name"),
        ("  :bbox", "no class name"),
        ("car:", "empty geometry"),
        ("car:bbox,", "empty geometry"),
        ("car:,bbox", "empty geometry"),
        ("car:circle", "unknown geometry 'circle'"),
        ("car:BBOX", "unknown geometry 'BBOX'"),
    ],
)
def test_a_malformed_inline_class_exits_two_and_publishes_nothing(
    root: Path, spec: str, fragment: str
) -> None:
    result = run(root, "schema", "apply", "-p", "road-signs", *_inline("ok:bbox", spec))
    assert result.exit_code == 2, result.output
    assert fragment in usage_error(result)
    assert payload(root, "schema", "list", "-p", "road-signs")["items"] == []


def test_a_duplicate_inline_name_is_the_domains_refusal(root: Path) -> None:
    result = run(root, "schema", "apply", "-p", "road-signs", *_inline("car", "CAR:obb"))
    assert result.exit_code == 1, result.output
    assert payload(root, "schema", "list", "-p", "road-signs")["items"] == []


def test_inline_keypoints_carry_no_invented_spec(root: Path) -> None:
    ok(root, "schema", "apply", "-p", "road-signs", *_inline("face:keypoints"))
    (face,) = _classes(root)
    assert face["keypoints"] is None


def test_missing_input_exits_two(root: Path) -> None:
    result = run(root, "schema", "apply", "-p", "road-signs")
    assert result.exit_code == 2, result.output
    assert "--class" in usage_error(result)


def test_a_file_and_inline_classes_together_exit_two(root: Path, tmp_path: Path) -> None:
    result = run(
        root, "schema", "apply", str(schema_file(tmp_path)), "-p", "road-signs", *_inline("car")
    )
    assert result.exit_code == 2, result.output
    assert "not both" in usage_error(result)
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


def test_inline_application_is_idempotent_and_colors_are_stable(root: Path) -> None:
    first = payload(root, "schema", "apply", "-p", "road-signs", *_inline("car", "van:obb"))
    again = payload(root, "schema", "apply", "-p", "road-signs", *_inline("car", "van:obb"))
    assert again["published"]["version"] == first["published"]["version"] == 1
    assert again["published"]["classes"] == first["published"]["classes"]
    assert len(payload(root, "schema", "list", "-p", "road-signs")["items"]) == 1


def test_inline_records_description_and_provenance(root: Path) -> None:
    document = payload(
        root,
        "schema",
        "apply",
        "-p",
        "road-signs",
        *_inline("car"),
        "--description",
        "cars first",
        "--provenance",
        "annotation",
    )
    assert document["published"]["description"] == "cars first"
    assert document["published"]["provenance"] == "annotation"


def test_inline_narrowing_needs_the_flag(root: Path) -> None:
    ok(root, "schema", "apply", "-p", "road-signs", *_inline("car", "van"))
    refused = run(root, "schema", "apply", "-p", "road-signs", *_inline("car"))
    assert refused.exit_code == 1, refused.output
    assert ok(root, "schema", "apply", "-p", "road-signs", *_inline("car"), "--allow-destructive")


def test_inline_narrowing_cannot_orphan_annotations_even_with_the_flag(tmp_path: Path) -> None:
    root = workspace(tmp_path)
    name, _batch, _labeled = _orphaning_project(root, tmp_path)
    result = run(
        root, "schema", "apply", "-p", name, *_inline("lane:polyline"), "--allow-destructive"
    )
    assert result.exit_code == 1, result.output
    assert "annotation" in result.stderr
