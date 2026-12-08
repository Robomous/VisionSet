"""The bounded MCP reads of assets and releases: points, metadata, batches, membership."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.media import write_images
from tests.fixtures.point_clouds import SCAN, pcd_ascii
from tests.mcp._flow import (
    SCHEMA_CLASSES,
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
    DatasetService,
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


def test_points_refuse_an_image_and_another_projects_scan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, scan_id = _scan(monkeypatch, tmp_path)
    payload(call("create_project", name="other"))
    images = tmp_path / "pics"
    write_images(images, count=1)
    payload(call("create_schema_version", project="other", classes=SCHEMA_CLASSES))
    batch = payload(call("ingest", project="other", path=str(images)))["batch_id"]
    image_id = payload(call("list_batch_assets", batch_id=batch))["items"][0]["id"]

    assert error(call("get_asset_points", project="other", asset_id=image_id))["code"] == (
        "ASSET_NOT_FOUND"
    )
    assert error(call("get_asset_points", project="other", asset_id=scan_id))["code"] == (
        "ASSET_NOT_FOUND"
    )
    assert named != "other"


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


def test_list_project_assets_filters_by_source_with_filtered_totals_and_pages(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, _ = ingested(monkeypatch, tmp_path, count=3)
    write_images(tmp_path / "later", count=2, first_seed=100)
    payload(call("ingest", project=named, path=str(tmp_path / "later")))
    everything = payload(call("list_project_assets", project=named))["items"]
    sources = {item["source_id"] for item in everything}
    assert len(sources) == 2
    source = everything[0]["source_id"]
    expected = [item for item in everything if item["source_id"] == source]

    filtered = payload(call("list_project_assets", project=named, source_id=source))
    paged = payload(call("list_project_assets", project=named, source_id=source, limit=1, offset=1))

    assert filtered == {"items": expected, "total": len(expected)}
    assert paged == {"items": expected[1:2], "total": len(expected)}


def test_list_project_assets_refuses_another_projects_source(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, _ = ingested(monkeypatch, tmp_path, count=1)
    source = payload(call("list_project_assets", project=named))["items"][0]["source_id"]
    payload(call("create_project", name="other"))

    assert error(call("list_project_assets", project="other", source_id=source))["code"] == (
        "SOURCE_NOT_FOUND"
    )
    assert error(call("list_project_assets", project=named, source_id="nope"))["message"]


def test_list_asset_batches_names_every_batch_carrying_the_asset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, batch_id = ingested(monkeypatch, tmp_path, count=2)
    members = payload(call("list_batch_assets", batch_id=batch_id))["items"]
    held, lone = str(members[0]["id"]), str(members[1]["id"])
    call("remove_batch_assets", batch_id=batch_id, asset_ids=[lone])

    held_in = payload(call("list_asset_batches", project=named, asset_id=held))
    lone_in = payload(call("list_asset_batches", project=named, asset_id=lone))

    assert held_in["total"] == 1
    assert held_in["items"][0]["id"] == batch_id
    assert lone_in == {"items": [], "total": 0}
    assert error(call("list_asset_batches", project=named, asset_id="x"))["message"]


def test_list_asset_batches_refuses_another_projects_asset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, batch_id = ingested(monkeypatch, tmp_path, count=1)
    asset = payload(call("list_batch_assets", batch_id=batch_id))["items"][0]["id"]
    payload(call("create_project", name="other"))

    assert error(call("list_asset_batches", project="other", asset_id=asset))["code"] == (
        "ASSET_NOT_FOUND"
    )
    assert named != "other"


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


def _drop_from_dataset(named: str, asset_id: str) -> None:
    root = Path(os.environ["VISIONSET_WORKSPACE"])
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name(named)
        dataset = ProjectService(service).get_dataset(project.id)
        assert DatasetService(service).remove_asset(dataset.id, UUID(asset_id))


def test_asset_releases_name_only_the_releases_that_froze_the_asset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=3)
    ids = [row["id"] for row in payload(call("list_project_assets", project=named))["items"]]
    kept, dropped_later, never = ids
    _drop_from_dataset(named, never)
    payload(call("publish_release", project=named, tag="v1"))
    _drop_from_dataset(named, dropped_later)
    payload(call("publish_release", project=named, tag="v2"))

    def tags(asset: str) -> list[str]:
        found = payload(call("list_asset_releases", project=named, asset_id=asset))
        assert found["total"] == len(found["items"])
        return [row["tag"] for row in found["items"]]

    assert tags(kept) == ["v1", "v2"]
    assert tags(dropped_later) == ["v1"]
    assert tags(never) == []
    payload(call("create_project", name="other"))
    assert error(call("list_asset_releases", project="other", asset_id=kept))["code"] == (
        "ASSET_NOT_FOUND"
    )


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
