"""``visionset annotation``: the semantic writes, and their equivalence with MCP's."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from tests.cli._flow import jobs_of, ok, plain, run, started_batch, usage_error, workspace
from tests.mcp._flow import call, error
from tests.mcp._flow import payload as mcp_payload
from typer.testing import CliRunner

from visionset.cli.main import app

BBOX = {"type": "bbox", "x": 1.0, "y": 2.0, "width": 8.0, "height": 6.0}
POLYGON = {"type": "polygon", "points": [[1, 1], [9, 1], [5, 8]]}


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


@pytest.fixture()
def opened(root: Path, tmp_path: Path) -> tuple[str, list[str]]:
    _, batch = started_batch(root, tmp_path)
    (job,) = jobs_of(root, batch)
    listing = ok(root, "job", "next", job, "-n", "10").splitlines()[1:]
    return job, [line.split()[0] for line in listing]


def _label(asset: str, **overrides: Any) -> dict[str, Any]:
    body = {
        "asset_id": asset,
        "label_class": "sign",
        "geometry": BBOX,
        "provenance": "model",
        "model_ref": "probe@1",
        "confidence": 0.9,
    }
    return {**body, **overrides}


def _file(tmp_path: Path, body: Any) -> str:
    path = tmp_path / "payload.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    return str(path)


def _json(root: Path, *argv: str) -> dict[str, Any]:
    result = run(root, *argv, "--json")
    assert result.exit_code == 0, result.output
    document: dict[str, Any] = json.loads(result.stdout)
    return document


def _refusal(root: Path, *argv: str) -> dict[str, Any]:
    result = run(root, *argv, "--json")
    assert result.exit_code == 1, result.output
    error: dict[str, Any] = json.loads(result.stdout)["error"]
    return error


def test_a_label_is_added_listed_updated_and_deleted(
    root: Path, tmp_path: Path, opened: tuple[str, list[str]]
) -> None:
    job, (asset, *_) = opened
    written = _json(root, "annotation", "add", job, _file(tmp_path, [_label(asset)]))
    assert written["total"] == 1
    (label,) = written["items"]
    assert label["schema_version"] == 1
    assert label["geometry"] == BBOX

    assert _json(root, "annotation", "list", job, asset) == written
    assert asset in ok(root, "annotation", "list", job, asset)

    edit = {k: label[k] for k in ("label_class", "provenance", "model_ref", "confidence")}
    wider = {**BBOX, "width": 20.0}
    edited = _json(
        root,
        "annotation",
        "update",
        job,
        _file(tmp_path, [{**edit, "id": label["id"], "geometry": wider}]),
    )
    assert edited["items"][0]["geometry"] == wider
    assert edited["items"][0]["id"] == label["id"]
    (stored,) = _json(root, "annotation", "list", job, asset)["items"]
    assert stored["geometry"] == wider
    assert stored["asset_id"] == asset
    assert edited["items"][0]["asset_id"] == asset

    assert _json(root, "annotation", "delete", job, label["id"]) == {"deleted": 1}
    assert _json(root, "annotation", "list", job, asset) == {"items": [], "total": 0}


def test_an_update_keeps_the_stored_model_ref_and_refuses_another(
    root: Path, tmp_path: Path, opened: tuple[str, list[str]]
) -> None:
    job, (asset, *_) = opened
    (label,) = _json(root, "annotation", "add", job, _file(tmp_path, [_label(asset)]))["items"]
    edit = {"id": label["id"], "label_class": "sign", "geometry": BBOX, "provenance": "model"}

    refused = _refusal(
        root, "annotation", "update", job, _file(tmp_path, [{**edit, "model_ref": "other@2"}])
    )
    assert refused["code"] == "INVALID_ANNOTATION"

    (kept,) = _json(root, "annotation", "update", job, _file(tmp_path, [edit]))["items"]
    assert (kept["model_ref"], kept["confidence"]) == ("probe@1", 0.9)


def test_a_payload_can_arrive_on_stdin(root: Path, opened: tuple[str, list[str]]) -> None:
    job, (asset, *_) = opened
    result = CliRunner().invoke(
        app,
        ["annotation", "add", job, "-", "--json", "--workspace", str(root)],
        input=json.dumps([_label(asset)]),
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["total"] == 1


def test_a_geometry_the_pinned_schema_does_not_allow_is_refused_and_nothing_lands(
    root: Path, tmp_path: Path, opened: tuple[str, list[str]]
) -> None:
    job, (asset, other, *_) = opened
    bad = _file(tmp_path, [_label(asset), _label(other, geometry=POLYGON)])
    refused = _refusal(root, "annotation", "add", job, bad)
    assert refused["code"] == "DISALLOWED_GEOMETRY"
    assert _json(root, "annotation", "list", job, asset)["total"] == 0


def test_a_label_on_a_settled_asset_is_refused(
    root: Path, tmp_path: Path, opened: tuple[str, list[str]]
) -> None:
    job, (asset, *_) = opened
    ok(root, "job", "start", job)
    ok(root, "job", "mark", job, asset, "--progress", "skipped")
    refused = _refusal(root, "annotation", "add", job, _file(tmp_path, [_label(asset)]))
    assert refused["code"] == "ASSET_NOT_WRITABLE"


def test_a_malformed_payload_is_a_usage_error_naming_the_item(
    root: Path, tmp_path: Path, opened: tuple[str, list[str]]
) -> None:
    job, (asset, *_) = opened
    result = run(root, "annotation", "add", job, _file(tmp_path, [_label(asset), {"x": 1}]))
    assert result.exit_code == 2
    assert "1.asset_id" in usage_error(result)

    flat = _label(asset, geometry={**BBOX, "width": 0})
    zero = run(root, "annotation", "add", job, _file(tmp_path, [_label(asset), flat]))
    assert zero.exit_code == 2
    assert "1.geometry.bbox.width: Input should be greater than 0" in usage_error(zero)

    unreadable = run(root, "annotation", "add", job, str(tmp_path / "missing.json"))
    assert unreadable.exit_code == 2
    assert "not readable JSON" in plain(usage_error(unreadable))


def test_an_empty_array_is_a_no_op(
    root: Path, tmp_path: Path, opened: tuple[str, list[str]]
) -> None:
    job, (asset, *_) = opened
    state = _json(root, "job", "progress", job)

    assert _json(root, "annotation", "add", job, _file(tmp_path, [])) == {"items": [], "total": 0}

    assert _json(root, "job", "progress", job) == state
    assert _json(root, "annotation", "list", job, asset)["total"] == 0
    unknown = _refusal(root, "annotation", "add", str(uuid4()), _file(tmp_path, []))
    assert unknown["code"] == "JOB_NOT_FOUND"


def test_the_cli_and_mcp_write_the_same_outcome_for_the_same_payload(
    root: Path,
    tmp_path: Path,
    opened: tuple[str, list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, (first, second, *_) = opened
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(root))

    via_cli = _json(root, "annotation", "add", job, _file(tmp_path, [_label(first)]))
    via_mcp = mcp_payload(call("add_annotations", job_id=job, annotations=[_label(second)]))
    assert via_mcp.pop("job_started") is True

    def normal(page: dict[str, Any]) -> dict[str, Any]:
        (item,) = page["items"]
        return {
            **{k: v for k, v in item.items() if k not in {"id", "asset_id"}},
            "total": page["total"],
        }

    assert normal(via_cli) == normal(via_mcp)

    listed = mcp_payload(call("list_asset_annotations", job_id=job, asset_id=first))
    assert listed == _json(root, "annotation", "list", job, first)

    mcp_refusal = error(
        call("add_annotations", job_id=job, annotations=[_label(first, geometry=POLYGON)])
    )
    cli_refusal = _refusal(
        root, "annotation", "add", job, _file(tmp_path, [_label(first, geometry=POLYGON)])
    )
    assert cli_refusal["code"] == mcp_refusal["code"]


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_a_non_finite_coordinate_is_refused_before_anything_is_stored(
    root: Path, tmp_path: Path, opened: tuple[str, list[str]], literal: str
) -> None:
    job, (asset, *_) = opened
    body = json.dumps([_label(asset)]).replace('"x": 1.0', f'"x": {literal}')
    assert literal in body
    path = tmp_path / "nonfinite.json"
    path.write_text(body, encoding="utf-8")
    result = run(root, "annotation", "add", job, str(path), "--json")
    assert result.exit_code == 2
    assert json.loads(result.stdout)["error"]["code"] == "USAGE_ERROR"
    assert _json(root, "annotation", "list", job, asset)["total"] == 0


def test_stdin_must_be_utf_8_and_not_a_terminal(
    root: Path, opened: tuple[str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    job, _ = opened
    argv = ["annotation", "add", job, "-", "--workspace", str(root)]
    latin = CliRunner().invoke(app, argv, input=b"[\xff]")
    assert latin.exit_code == 2
    assert "not readable JSON" in plain(latin.output)

    monkeypatch.setattr("visionset.cli.annotations._stdin_is_terminal", lambda: True)
    tty = CliRunner().invoke(app, argv, input=b"[]")
    assert tty.exit_code == 2
    assert "stdin is a terminal" in " ".join(plain(tty.output).split())


def test_every_write_into_a_completed_job_is_refused_as_job_finished(
    root: Path,
    tmp_path: Path,
    opened: tuple[str, list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, (asset, *rest) = opened
    ok(root, "job", "start", job)
    label = _json(root, "annotation", "add", job, _file(tmp_path, [_label(asset)]))["items"][0]
    for other in rest:
        ok(root, "job", "mark", job, other, "--progress", "skipped")
    ok(root, "job", "complete", job)

    edit = {k: label[k] for k in ("id", "label_class", "geometry", "provenance", "model_ref")}
    refusals = [
        _refusal(root, "annotation", "add", job, _file(tmp_path, [_label(asset)])),
        _refusal(root, "annotation", "update", job, _file(tmp_path, [edit])),
        _refusal(root, "annotation", "delete", job, label["id"]),
    ]

    assert [r["code"] for r in refusals] == ["JOB_FINISHED"] * 3
    assert _json(root, "annotation", "list", job, asset)["items"] == [label]
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(root))
    mcp_refusal = error(call("delete_annotations", job_id=job, annotation_ids=[label["id"]]))
    assert mcp_refusal["code"] == "JOB_FINISHED"
