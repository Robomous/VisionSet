"""``get_schema`` / ``preview_schema_change`` / ``create_schema_version``.

Also where the two consequences of taking domain models as parameters are pinned:
the domain's own validators refuse malformed input, and a discriminated union's
tag has to be spelled out even though the generated schema shows it as optional.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.mcp._flow import (
    BBOX,
    SCHEMA_CLASSES,
    call,
    error,
    open_batch,
    payload,
    project,
    schema,
    tool_schemas,
)

from visionset.kernel.domain import GeometryType
from visionset.kernel.services import schema_service

CAR_ONLY: list[dict[str, Any]] = [{"name": "car", "geometries": ["bbox"]}]
BOTH: list[dict[str, Any]] = [*SCHEMA_CLASSES, {"name": "car", "geometries": ["bbox"]}]


def test_get_schema_folds_the_version_listing_into_its_answer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    payload(call("create_schema_version", project=named, classes=BOTH))
    result = payload(call("get_schema", project=named))
    assert result["available_versions"] == [1, 2]
    assert result["active_version"] == 2
    assert {c["name"] for c in result["schema"]["classes"]} == {"sign", "car"}


def test_a_narrowing_change_is_refused_and_names_the_flag_that_allows_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    refusal = error(call("create_schema_version", project=named, classes=CAR_ONLY))
    assert refusal["retry_with"] == "allow_destructive"
    assert (
        payload(
            call("create_schema_version", project=named, classes=CAR_ONLY, allow_destructive=True)
        )["published"]["version"]
        == 2
    )


def test_a_change_that_would_orphan_annotations_offers_no_flag_at_all(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The distinction a machine-readable `code` was needed for, answered directly:
    # `allow_destructive` retries one of these and nothing retries the other. A
    # client branching on "it was a 409" would loop here forever.
    from tests.mcp._flow import BBOX, open_batch

    named, _, job_id = open_batch(monkeypatch, tmp_path)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": asset_id,
                    "label_class": "sign",
                    "geometry": BBOX,
                    "provenance": "human",
                }
            ],
        )
    )
    refusal = error(
        call("create_schema_version", project=named, classes=CAR_ONLY, allow_destructive=True)
    )
    assert refusal["retry_with"] is None


def test_a_class_bound_to_an_unimplemented_geometry_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Every member is implemented today, so the set is narrowed to keep the guard
    # reachable.
    monkeypatch.setattr(
        schema_service,
        "IMPLEMENTED_GEOMETRIES",
        frozenset(GeometryType) - {GeometryType.KEYPOINTS},
    )
    named = project(monkeypatch, tmp_path)
    refusal = error(
        call(
            "create_schema_version",
            project=named,
            classes=[{"name": "face", "geometries": ["keypoints"]}],
        )
    )
    assert refusal["code"] == "UNSUPPORTED_GEOMETRY"
    assert "keypoints" in refusal["message"]


def test_a_class_bound_to_keypoints_is_accepted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = project(monkeypatch, tmp_path)
    published = payload(
        call(
            "create_schema_version",
            project=named,
            classes=[{"name": "face", "geometries": ["keypoints"]}],
        )
    )
    (face,) = published["published"]["classes"]
    assert face["geometries"] == ["keypoints"]
    assert face["keypoints"] is None


def test_the_domain_refuses_a_malformed_class_before_the_body_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # `classes` is typed `list[LabelClass]`, so the domain's own validators run
    # during argument parsing. That is a malformed *request* rather than a domain
    # refusal, so it arrives as `isError` with pydantic's own message naming the
    # offending field — a deliberately different shape from the error envelope,
    # the same split the API makes between 422 and 409.
    named = project(monkeypatch, tmp_path)
    result = call(
        "create_schema_version", project=named, classes=[{"name": "  ", "geometries": ["bbox"]}]
    )
    assert result.is_error
    assert "classes.0.name" in result.content[0].text


def test_the_label_class_schema_reaches_the_agent_with_the_domain_docstrings() -> None:
    # The reason the domain model goes into the signature at all: MCPServer puts its
    # docstring into `$defs`, which is the best guidance an agent gets about what
    # a class is. A hand-written body would have thrown it away.
    definitions = tool_schemas()["create_schema_version"].input_schema["$defs"]
    assert "LabelClass" in definitions
    assert "Attribute" in definitions
    assert definitions["LabelClass"]["description"]


# --- the commit message, and when it was written ------------------------------


def test_a_version_carries_the_description_the_agent_wrote(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = project(monkeypatch, tmp_path)
    created = payload(
        call(
            "create_schema_version",
            project=named,
            classes=[{"name": "sign", "geometries": ["bbox"]}],
            description="the first contract",
        )
    )

    assert created["published"]["description"] == "the first contract"
    assert created["published"]["created_at"] is not None

    read = payload(call("get_schema", project=named))
    assert read["schema"]["description"] == "the first contract"

    bare = payload(
        call("create_schema_version", project=named, classes=BOTH, allow_destructive=True)
    )
    assert "description" in bare["published"]
    assert bare["published"]["description"] is None


# --- comparing two versions ---------------------------------------------------


def test_version_zero_is_a_malformed_request_rather_than_a_domain_refusal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`ge=1` on the parameter, the `jobs_of` precedent: the kernel never sees it."""
    named = project(monkeypatch, tmp_path)
    payload(call("create_schema_version", project=named, classes=SCHEMA_CLASSES))

    result = call("compare_schema_versions", project=named, from_version=0, to_version=1)

    assert result.is_error


# --- provenance: the agent's own answer, defaulted to the honest one ----------


def test_a_version_an_agent_publishes_is_curated_unless_it_says_otherwise(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An invented value is refused by the input schema: no layer below would, and a version is
    never edited, so it would be stored and unreadable forever."""
    named = schema(monkeypatch, tmp_path)

    assert call("create_schema_version", project=named, classes=BOTH, provenance="made up").is_error
    default = payload(call("create_schema_version", project=named, classes=BOTH))
    assert default["published"]["provenance"] == "curated"
    third = [*BOTH, {"name": "lamp", "geometries": ["bbox"]}]
    stated = payload(
        call("create_schema_version", project=named, classes=third, provenance="annotation")
    )
    assert stated["published"]["provenance"] == "annotation"


def _orphaning_project(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[str, str, list[str]]:
    named, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=3)
    assets = [
        a["id"] for a in payload(call("next_pending_assets", job_id=job_id, count=3))["items"]
    ]
    labels = [
        {"asset_id": asset, "label_class": "sign", "geometry": BBOX, "provenance": "human"}
        for asset in assets[:2]
    ]
    payload(call("add_annotations", job_id=job_id, annotations=labels))
    return named, batch_id, assets[:2]


def test_the_frames_behind_a_refused_change_are_listed_and_paged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, batch_id, labeled = _orphaning_project(monkeypatch, tmp_path)
    assert payload(call("preview_schema_change", project=named, classes=CAR_ONLY))["is_refused"]

    everything = payload(call("list_blocking_assets", project=named, classes=CAR_ONLY))
    assert everything["total"] == 2
    assert {item["asset"]["id"] for item in everything["items"]} == set(labeled)
    assert all(item["label_classes"] == ["sign"] for item in everything["items"])
    assert all(item["annotations"] == 1 for item in everything["items"])
    assert all(item["batch_ids"] == [batch_id] for item in everything["items"])

    first = payload(call("list_blocking_assets", project=named, classes=CAR_ONLY, limit=1))
    second = payload(
        call("list_blocking_assets", project=named, classes=CAR_ONLY, limit=1, offset=1)
    )
    assert first["total"] == second["total"] == 2
    assert [first["items"][0], second["items"][0]] == everything["items"]
    past = payload(call("list_blocking_assets", project=named, classes=CAR_ONLY, offset=5))
    assert past == {"items": [], "total": 2}
    additive = [*SCHEMA_CLASSES, {"name": "car", "geometries": ["bbox"]}]
    assert payload(call("list_blocking_assets", project=named, classes=additive)) == {
        "items": [],
        "total": 0,
    }


_WORD = {
    "name": "word",
    "geometries": ["obb"],
    "attributes": [
        {"name": "text", "kind": "string"},
        {"name": "legible", "kind": "boolean"},
    ],
    "text": {"transcription": "text", "legibility": "legible"},
}


def test_the_schema_carries_the_text_designation_and_null_without_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = project(monkeypatch, tmp_path)
    payload(call("create_schema_version", project=named, classes=[*SCHEMA_CLASSES, _WORD]))

    classes = {
        one["name"]: one for one in payload(call("get_schema", project=named))["schema"]["classes"]
    }

    assert classes["word"]["text"] == {
        "transcription": "text",
        "legibility": "legible",
        "reading_order": None,
    }
    assert all(classes[one["name"]]["text"] is None for one in SCHEMA_CLASSES)


def test_a_designation_naming_a_missing_attribute_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = project(monkeypatch, tmp_path)
    broken = {**_WORD, "text": {"transcription": "reading"}}

    result = call("create_schema_version", project=named, classes=[broken])

    assert result.is_error
    assert "declares no such attribute" in result.content[0].text


def test_a_draft_holds_an_unfinished_designation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = project(monkeypatch, tmp_path)
    unfinished = {"transcription": "", "legibility": "legible"}

    payload(call("set_schema_draft", project=named, classes=[{**_WORD, "text": unfinished}]))

    draft = payload(call("get_schema_draft", project=named))
    assert draft["classes"][0]["text"] == {**unfinished, "reading_order": None}
