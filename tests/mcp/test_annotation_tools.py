"""The three annotation writes and the read that supplies their ids.

The two things worth pinning hardest: every write is all-or-nothing, and when one
item is bad the refusal carries the position in the list the caller sent — which
is recoverable nowhere else, because nothing landed to count from.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from tests.mcp._flow import (
    BBOX,
    CENTERLINE,
    SCHEMA_CLASSES,
    call,
    error,
    open_batch,
    payload,
    tool_schemas,
)


def _label(asset_id: str, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "asset_id": asset_id,
        "label_class": "sign",
        "geometry": BBOX,
        "provenance": "model",
        "model_ref": "probe@1",
        "confidence": 0.9,
    }
    return {**body, **overrides}


def _job_with_assets(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    count: int = 2,
    classes: list[dict[str, Any]] | None = None,
) -> tuple[str, list[str]]:
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=count, classes=classes)
    assets = payload(call("next_pending_assets", job_id=job_id, count=count))["items"]
    return job_id, [a["id"] for a in assets]


def test_a_bad_item_refuses_the_whole_write_and_names_its_position(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, assets = _job_with_assets(monkeypatch, tmp_path)
    refusal = error(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                _label(assets[0]),
                _label(assets[1]),
                _label(assets[0], label_class="pedestrian"),
            ],
        )
    )
    assert refusal["index"] == 2
    # All-or-nothing: the two good ones did not land either, which is exactly why
    # the index is the only thing identifying the offending item.
    assert payload(call("list_asset_annotations", job_id=job_id, asset_id=assets[0]))["total"] == 0


def test_an_agent_can_write_per_vertex_visibility_and_read_it_back(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, assets = _job_with_assets(monkeypatch, tmp_path, classes=[*SCHEMA_CLASSES, CENTERLINE])
    lane = {"type": "polyline", "points": [[1, 2], [5, 9], [9, 20]]}

    written = payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                _label(assets[0], label_class="centerline", geometry=lane, attributes={}),
                _label(
                    assets[0],
                    label_class="centerline",
                    geometry={**lane, "visibility": [2, 1, 0]},
                    attributes={},
                ),
            ],
        )
    )

    geometries = sorted(
        (item["geometry"] for item in written["items"]), key=lambda g: "visibility" in g
    )
    assert "visibility" not in geometries[0]
    assert geometries[1]["visibility"] == [2, 1, 0]


def test_a_malformed_geometry_is_a_malformed_request_not_a_domain_refusal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The geometry models validate the tool's own arguments, so a bad one is `isError` with the
    reason, not the domain envelope a refused write uses (`docs/content/mcp.md`)."""
    job_id, assets = _job_with_assets(monkeypatch, tmp_path, classes=[*SCHEMA_CLASSES, CENTERLINE])
    points = [[1, 2], [5, 9], [9, 20]]

    def lane(**geometry: object) -> dict[str, Any]:
        return _label(
            assets[0],
            label_class="centerline",
            geometry={"type": "polyline", **geometry},
            attributes={},
        )

    malformed = [
        (lane(points=[[0, 0]]), "too_short"),
        (lane(points=points, visibility=[2]), "one state per point"),
        (lane(points=points, visibility=[True, 2, 2]), "integer 0, 1 or 2"),
        (lane(points=points, visibility=["2", 2, 2]), "integer 0, 1 or 2"),
        (lane(points=points, visibility=[1.0, 2, 2]), "integer 0, 1 or 2"),
        (lane(points=points, visibility=None), "never null"),
        (_label(assets[0], geometry={"x": 1.0, "y": 2.0, "width": 3.0, "height": 4.0}), "type"),
    ]
    for label, reason in malformed:
        result = call("add_annotations", job_id=job_id, annotations=[label])
        assert result.is_error, label
        assert reason in "".join(getattr(item, "text", "") for item in result.content), label


def test_an_attribute_the_class_does_not_declare_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, assets = _job_with_assets(monkeypatch, tmp_path)
    assert error(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[_label(assets[0], attributes={"colour": "red"})],
        )
    )["message"]


def test_provenance_model_without_a_reference_is_refused_with_the_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The domain model is built in the tool body, so its `ValidationError` reaches
    # `guarded` rather than argument parsing — and before the job is started.
    job_id, assets = _job_with_assets(monkeypatch, tmp_path)
    refusal = error(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[{**_label(assets[0]), "model_ref": None}],
        )
    )
    assert refusal["code"] == "VALIDATION_ERROR"
    assert refusal["message"] == "provenance='model' requires model_ref"
    assert refusal["detail"] is None
    assert payload(call("get_job", job_id=job_id))["state"] == "pending"


def test_an_update_replaces_the_whole_value_and_keeps_the_stored_asset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, assets = _job_with_assets(monkeypatch, tmp_path)
    written = payload(call("add_annotations", job_id=job_id, annotations=[_label(assets[0])]))
    annotation_id = written["items"][0]["id"]
    moved = {"type": "bbox", "x": 5.0, "y": 5.0, "width": 2.0, "height": 2.0}
    edit = {"id": annotation_id, "label_class": "sign", "geometry": moved}

    # Who made it is the stored row's fact: claiming otherwise is refused (#952)...
    refused = error(
        call("update_annotations", job_id=job_id, annotations=[{**edit, "provenance": "human"}])
    )
    assert (refused["code"], refused["index"]) == ("INVALID_ANNOTATION", 0)

    # ...so is naming another model, rather than being silently ignored...
    other = error(
        call(
            "update_annotations",
            job_id=job_id,
            annotations=[{**edit, "provenance": "model", "model_ref": "other@2"}],
        )
    )
    assert (other["code"], other["index"]) == ("INVALID_ANNOTATION", 0)

    # ...and left out, the model's own reference and score are kept.
    updated = payload(
        call("update_annotations", job_id=job_id, annotations=[{**edit, "provenance": "model"}])
    )
    assert updated["items"][0]["geometry"] == moved
    assert updated["items"][0]["provenance"] == "model"
    assert updated["items"][0]["model_ref"] == "probe@1"
    assert updated["items"][0]["confidence"] == 0.9
    assert updated["items"][0]["asset_id"] == assets[0]


def test_an_update_that_sends_asset_id_is_refused_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, assets = _job_with_assets(monkeypatch, tmp_path)
    written = payload(call("add_annotations", job_id=job_id, annotations=[_label(assets[0])]))
    stored = written["items"][0]
    moved = {"type": "bbox", "x": 5.0, "y": 5.0, "width": 2.0, "height": 2.0}
    edit = _label(assets[0], id=stored["id"], geometry=moved)

    refused = call("update_annotations", job_id=job_id, annotations=[edit])

    assert refused.is_error
    listed = payload(call("list_asset_annotations", job_id=job_id, asset_id=assets[0]))
    assert listed["items"] == [stored]
    described = " ".join(str(tool_schemas()["update_annotations"].description).split())
    assert "Do not send `asset_id`" in described


def test_a_repeated_id_counts_once_and_an_unknown_one_blames_its_own_position(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, assets = _job_with_assets(monkeypatch, tmp_path)
    written = payload(
        call("add_annotations", job_id=job_id, annotations=[_label(assets[0]), _label(assets[1])])
    )
    first, second = (a["id"] for a in written["items"])
    assert payload(
        call("delete_annotations", job_id=job_id, annotation_ids=[first, first, second])
    ) == {"deleted": 2, "job_started": False}

    written = payload(call("add_annotations", job_id=job_id, annotations=[_label(assets[0])]))
    stranger = str(uuid4())
    refusal = error(
        call(
            "delete_annotations",
            job_id=job_id,
            annotation_ids=[written["items"][0]["id"], stranger],
        )
    )
    assert refusal["index"] == 1


def test_an_empty_list_starts_nothing_and_is_refused_by_the_edits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Nothing to change is not a write: no `job_started: true` for a no-op."""
    job_id, assets = _job_with_assets(monkeypatch, tmp_path, count=1)

    assert call("update_annotations", job_id=job_id, annotations=[]).is_error
    assert call("delete_annotations", job_id=job_id, annotation_ids=[]).is_error
    written = payload(call("add_annotations", job_id=job_id, annotations=[]))

    assert written == {"items": [], "total": 0, "job_started": False}
    assert payload(call("get_job", job_id=job_id))["state"] == "pending"
    assert payload(call("list_asset_annotations", job_id=job_id, asset_id=assets[0]))["total"] == 0
    unknown = error(call("add_annotations", job_id=str(uuid4()), annotations=[]))
    assert unknown["code"] == "JOB_NOT_FOUND"
