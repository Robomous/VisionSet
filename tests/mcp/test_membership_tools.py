"""The bounded MCP reads of assets and releases: points, metadata, batches, membership."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from tests.fixtures.point_clouds import SCAN, pcd_ascii
from tests.mcp._flow import (
    call,
    error,
    ingested,
    payload,
    schema,
    tool_names,
    tool_schemas,
)
from tests.mcp.test_release_tools import promoted

from visionset.kernel.domain import ScanFrame
from visionset.kernel.services import (
    IngestService,
    ProjectService,
    SourceService,
    WorkspaceService,
)
from visionset.mcp.assets import MAX_POINTS


def _scan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, count: int = 3000, exact: bool = False
) -> tuple[str, str]:
    named = schema(monkeypatch, tmp_path)
    directory = tmp_path / "scans"
    directory.mkdir()
    points = (
        SCAN
        if exact
        else tuple((float(i % 100), float(i // 100), float(i % 7)) for i in range(count))
    )
    (directory / "big.pcd").write_bytes(pcd_ascii(points))
    root = Path(os.environ["VISIONSET_WORKSPACE"])
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name(named)
        source = SourceService(service).register_point_clouds(
            project.id, directory, frame=ScanFrame.LIDAR_FLU
        )
        run = IngestService(service).ingest(source.id)
    return named, str(run.assets[0].id)


def test_points_are_bounded_deterministic_and_carry_their_sampling(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, asset_id = _scan(monkeypatch, tmp_path, count=3000)

    first = payload(call("get_asset_points", project=named, asset_id=asset_id, max_points=1000))
    again = payload(call("get_asset_points", project=named, asset_id=asset_id, max_points=1000))

    assert first == again
    assert first["total_points"] == 3000
    assert first["stride"] == 3
    assert first["returned_points"] == len(first["points"]) == 1000
    assert first["max_points"] == 1000
    assert first["columns"] == ["x", "y", "z"]
    assert first["points"][1] == [3.0, 0.0, 3.0]
    assert first["point_cloud"]["point_count"] == 3000


def test_points_are_in_the_scans_own_frame_with_the_declared_axes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, asset_id = _scan(monkeypatch, tmp_path, exact=True)

    result = payload(call("get_asset_points", project=named, asset_id=asset_id))

    assert result["frame"] == "lidar_flu"
    assert result["stride"] == 1
    assert result["points"] == [list(point) for point in SCAN]


def test_the_point_count_is_capped_and_never_clamped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, asset_id = _scan(monkeypatch, tmp_path, exact=True)

    assert call(
        "get_asset_points", project=named, asset_id=asset_id, max_points=MAX_POINTS + 1
    ).is_error
    assert call("get_asset_points", project=named, asset_id=asset_id, max_points=10).is_error


def test_get_asset_returns_metadata_without_image_bytes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, batch_id = ingested(monkeypatch, tmp_path, count=2)
    listed = payload(call("list_batch_assets", batch_id=batch_id))["items"][0]

    result = call("get_asset", project=named, asset_id=listed["id"])

    assert not result.is_error
    assert all(block.type == "text" for block in result.content)
    meta = payload(result)
    assert meta["id"] == listed["id"]
    assert (meta["width"], meta["height"]) == (listed["width"], listed["height"])
    assert meta["source_id"] == listed["source_id"]
    assert meta["content_hash"] == listed["content_hash"]


SPLIT = {"train": 0.5, "val": 0.25, "test": 0.25, "seed": 7}


def test_release_assets_page_in_manifest_order_with_folds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=4)
    payload(call("publish_release", project=named, tag="v1", split=SPLIT))

    whole = payload(call("list_release_assets", project=named, tag="v1"))
    page = payload(call("list_release_assets", project=named, tag="v1", limit=2, offset=1))
    train = payload(call("list_release_assets", project=named, tag="v1", split="train"))

    assert whole["total"] == 4
    assert page == {"items": whole["items"][1:3], "total": 4}
    assert {row["split"] for row in whole["items"]} <= {"train", "val", "test"}
    assert train["items"] == [row for row in whole["items"] if row["split"] == "train"]
    assert train["total"] == len(train["items"])
    keys = [(row["content_hash"], row["asset_id"]) for row in whole["items"]]
    assert keys == sorted(keys)
    report = payload(call("get_split_report", project=named, tag="v1"))
    for fold in ("train", "val", "test"):
        assert sum(row["split"] == fold for row in whole["items"]) == report[fold]["assets"]
    assert all(row["annotation_count"] == 1 for row in whole["items"])


def test_release_assets_without_a_recipe_have_no_fold_and_refuse_a_split_filter(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)
    payload(call("publish_release", project=named, tag="v1"))

    rows = payload(call("list_release_assets", project=named, tag="v1"))["items"]

    assert [row["split"] for row in rows] == [None, None]
    assert error(call("list_release_assets", project=named, tag="v1", split="train"))["code"] == (
        "NO_SPLIT_RECIPE"
    )
    assert error(call("list_release_assets", project=named, tag="nope"))["message"]


def test_the_new_reads_are_registered_read_only() -> None:
    names = {
        "get_asset",
        "get_asset_points",
        "list_asset_batches",
        "list_release_assets",
        "list_asset_releases",
    }
    assert names <= set(tool_names())
    listed = tool_schemas()
    for name in names:
        assert listed[name].annotations is not None
        assert listed[name].annotations.read_only_hint is True
    assert names <= set(tool_names(allow_destructive=True))
