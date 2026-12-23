"""``get_asset_image`` — the acceptance walk for "an agent can see what it annotates".

The claim under test is not "bytes came back" but "the numbers beside the bytes
say which frame to write coordinates in". A preview whose ``scale`` were wrong
would produce annotations that are individually plausible and uniformly wrong.
"""

from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path

import pytest
from PIL import Image as PillowImage
from tests.fixtures.media import write_images
from tests.fixtures.point_clouds import write_scans
from tests.mcp._flow import call, error, ingested, payload, schema

from visionset.kernel.domain import ImageFormat, ScanFrame
from visionset.kernel.ports import DEFAULT_THUMBNAIL_MAX_EDGE, THUMBNAIL_FORMAT
from visionset.kernel.services import (
    IngestService,
    ProjectService,
    SourceService,
    WorkspaceService,
)
from visionset.mcp.assets import SUFFIXES


def _image_block(result: object) -> object:
    blocks = [b for b in result.content if b.type == "image"]  # type: ignore[attr-defined]
    assert len(blocks) == 1, result.content  # type: ignore[attr-defined]
    return blocks[0]


def _first_asset(named: str, batch_id: str) -> str:
    listed = payload(call("list_batch_assets", batch_id=batch_id))
    return str(listed["items"][0]["id"])


def test_a_preview_comes_back_as_image_content_with_the_rows_own_dimensions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, batch_id = ingested(monkeypatch, tmp_path, count=1)
    asset_id = _first_asset(named, batch_id)
    listed = payload(call("list_batch_assets", batch_id=batch_id))["items"][0]

    result = call("get_asset_image", project=named, asset_id=asset_id)
    assert not result.is_error
    block = _image_block(result)
    assert block.mime_type == "image/jpeg"  # type: ignore[attr-defined]

    meta = result.structured_content
    assert meta is not None
    # The acceptance criterion: the dimensions the tool reports match the Asset row.
    assert (meta["width"], meta["height"]) == (listed["width"], listed["height"])
    assert meta["content_hash"] == listed["content_hash"]
    assert meta["resolution"] == "thumbnail"
    # The measurements also travel as text, for a client that forwards `content`
    # alone: without `scale` an unscaled preview coordinate is silently wrong.
    texts = _text_blocks(result)
    assert json.loads(texts[0]) == meta
    assert "native_x = x *" in texts[1]
    with PillowImage.open(io.BytesIO(base64.b64decode(block.data))) as opened:  # type: ignore[attr-defined]
        assert opened.size == (meta["image_width"], meta["image_height"])
        assert opened.format == "JPEG"


def _text_blocks(result: object) -> list[str]:
    return [b.text for b in result.content if getattr(b, "type", "") == "text"]  # type: ignore[attr-defined]


def _preview_of(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, size: tuple[int, int], *, full: bool = False
) -> tuple[object, dict[str, object], tuple[int, int]]:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "odd", count=1, size=size)
    batch_id = payload(call("ingest", project=named, path=str(tmp_path / "odd")))["batch_id"]
    result = call(
        "get_asset_image", project=named, asset_id=_first_asset(named, batch_id), full=full
    )
    meta = result.structured_content
    assert meta is not None
    with PillowImage.open(io.BytesIO(base64.b64decode(_image_block(result).data))) as opened:  # type: ignore[attr-defined]
        return result, meta, opened.size


@pytest.mark.parametrize("native", [(1000, 333), (333, 1000)])
def test_each_axis_is_converted_by_its_own_factor_measured_from_the_encoded_preview(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    native: tuple[int, int],
) -> None:
    result, meta, decoded = _preview_of(monkeypatch, tmp_path, native)

    assert (meta["width"], meta["height"]) == native
    assert (meta["image_width"], meta["image_height"]) == decoded
    assert max(decoded) == DEFAULT_THUMBNAIL_MAX_EDGE
    assert meta["scale_x"] == pytest.approx(native[0] / decoded[0])
    assert meta["scale_y"] == pytest.approx(native[1] / decoded[1])
    assert meta["scale_x"] != pytest.approx(meta["scale_y"], rel=1e-9)
    # The far preview corner lands exactly on the asset's far corner; one shared
    # factor would miss it on the axis it was not measured from.
    assert decoded[0] * meta["scale_x"] == pytest.approx(native[0])
    assert decoded[1] * meta["scale_y"] == pytest.approx(native[1])
    # Legacy alias: the horizontal factor, unchanged in value from before.
    assert meta["scale"] == meta["scale_x"]
    assert decoded[1] * meta["scale"] != pytest.approx(native[1])
    # A client that forwards only text still gets both factors.
    texts = _text_blocks(result)
    assert json.loads(texts[0]) == meta
    assert len(texts) == 2
    assert f"native_x = x * {meta['scale_x']!r}" in texts[1]
    assert f"native_y = y * {meta['scale_y']!r}" in texts[1]


def test_full_resolution_and_unresized_images_map_by_one_on_both_axes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, full, _ = _preview_of(monkeypatch, tmp_path / "a", (1000, 333), full=True)
    assert (full["scale"], full["scale_x"], full["scale_y"]) == (1.0, 1.0, 1.0)
    _, small, decoded = _preview_of(monkeypatch, tmp_path / "b", (97, 51))
    assert decoded == (97, 51)
    assert (small["scale"], small["scale_x"], small["scale_y"]) == (1.0, 1.0, 1.0)


def test_asking_for_full_resolution_returns_the_original_bytes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "big", count=1, size=(400, 300))
    batch_id = payload(call("ingest", project=named, path=str(tmp_path / "big")))["batch_id"]
    asset_id = _first_asset(named, batch_id)

    result = call("get_asset_image", project=named, asset_id=asset_id, full=True)
    block = _image_block(result)
    assert block.mime_type == "image/png"  # type: ignore[attr-defined]
    meta = result.structured_content
    assert meta is not None
    assert meta["resolution"] == "full"
    assert (meta["image_width"], meta["image_height"]) == (400, 300)
    assert meta["scale"] == 1.0
    with PillowImage.open(io.BytesIO(base64.b64decode(block.data))) as opened:  # type: ignore[attr-defined]
        assert opened.size == (400, 300)


def test_a_missing_preview_names_the_tool_that_renders_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from visionset.kernel.services import ProjectService, WorkspaceService

    root = tmp_path / "ws"
    named, batch_id = ingested(monkeypatch, tmp_path, count=1)
    asset_id = _first_asset(named, batch_id)
    with WorkspaceService.open(root) as service:
        project_id = ProjectService(service).get_by_name(named).id
        with service.unit_of_work() as uow:
            asset = uow.assets.list(project_id)[0]
            uow.assets.update(asset.model_copy(update={"thumbnail_hash": None}))

    refusal = error(call("get_asset_image", project=named, asset_id=asset_id))
    assert "backfill_thumbnails" in (refusal["hint"] or "")
    assert "full=true" in (refusal["hint"] or "")
    # And the remedy it names actually works.
    payload(call("backfill_thumbnails", project=named))
    assert not call("get_asset_image", project=named, asset_id=asset_id).is_error


def test_every_image_format_has_a_media_type() -> None:
    # The `ProgressCounts` bargain: a format added to the enum without an entry
    # fails here rather than crashing one download in a thousand, or serving the
    # bytes under the wrong type.
    assert set(SUFFIXES) == set(ImageFormat)
    assert SUFFIXES[THUMBNAIL_FORMAT] == "jpeg"


def test_an_asset_with_no_recorded_format_still_carries_its_measurements_as_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace
    from uuid import uuid4

    from visionset.mcp import assets

    class _Ingest:
        def __init__(self, _workspace: object) -> None:
            pass

        def open_content(self, _asset: object) -> io.BytesIO:
            return io.BytesIO(b"raw")

    monkeypatch.setattr(assets, "IngestService", _Ingest)
    asset = SimpleNamespace(id=uuid4(), width=40, height=30, format=None, content_hash="h")
    result = assets._original(object(), asset)  # type: ignore[arg-type]
    measured = json.loads(result.content[-1].text)
    assert measured["asset_id"] == str(asset.id)
    assert measured["scale"] == 1.0
    assert (measured["image_width"], measured["image_height"]) == (40, 30)


def _scan(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[str, str]:
    named = schema(monkeypatch, tmp_path)
    root = Path(os.environ["VISIONSET_WORKSPACE"])
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name(named)
        source = SourceService(service).register_point_clouds(
            project.id, write_scans(tmp_path / "scans"), frame=ScanFrame.LIDAR_FLU
        )
        run = IngestService(service).ingest(source.id)
    return named, str(run.assets[0].id)


def test_a_scan_is_previewed_from_above_with_no_pixel_frame(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, asset_id = _scan(monkeypatch, tmp_path)

    result = call("get_asset_image", project=named, asset_id=asset_id)

    assert _image_block(result).mime_type == "image/jpeg"  # type: ignore[attr-defined]
    meta = result.structured_content
    assert meta is not None
    assert (meta["width"], meta["height"], meta["scale"]) == (None, None, None)
    assert (meta["scale_x"], meta["scale_y"]) == (None, None)
    assert _text_blocks(result) == [json.dumps(meta, indent=2)]
    envelope = error(call("get_asset_image", project=named, asset_id=asset_id, full=True))
    assert envelope["code"] == "UNSUPPORTED_MEDIA"
