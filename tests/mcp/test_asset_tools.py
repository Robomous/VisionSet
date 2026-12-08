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


def test_the_bytes_decode_to_an_image_of_the_size_the_answer_claims(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Measured, never derived: the port caps an *edge*, so the preview's size is a
    # function of the aspect ratio and of whether it was smaller to begin with.
    named, batch_id = ingested(monkeypatch, tmp_path, count=1)
    result = call("get_asset_image", project=named, asset_id=_first_asset(named, batch_id))
    block = _image_block(result)
    with PillowImage.open(io.BytesIO(base64.b64decode(block.data))) as opened:  # type: ignore[attr-defined]
        assert opened.size == (
            result.structured_content["image_width"],  # type: ignore[index]
            result.structured_content["image_height"],  # type: ignore[index]
        )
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


@pytest.mark.parametrize(
    ("native", "differs"),
    [((1000, 333), True), ((333, 1000), True), ((2000, 37), True), ((1021, 509), True)],
)
def test_each_axis_is_converted_by_its_own_factor_measured_from_the_encoded_preview(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    native: tuple[int, int],
    differs: bool,
) -> None:
    result, meta, decoded = _preview_of(monkeypatch, tmp_path, native)

    assert (meta["width"], meta["height"]) == native
    assert (meta["image_width"], meta["image_height"]) == decoded
    assert decoded != native
    assert meta["scale_x"] == pytest.approx(native[0] / decoded[0])
    assert meta["scale_y"] == pytest.approx(native[1] / decoded[1])
    assert (meta["scale_x"] != pytest.approx(meta["scale_y"], rel=1e-9)) is differs
    # The far preview corner lands exactly on the asset's far corner; one shared
    # factor would miss it on the axis it was not measured from.
    assert decoded[0] * meta["scale_x"] == pytest.approx(native[0])
    assert decoded[1] * meta["scale_y"] == pytest.approx(native[1])
    # Legacy alias: the horizontal factor, unchanged in value from before.
    assert meta["scale"] == meta["scale_x"]
    wrong_edge = decoded[1] * meta["scale"]
    if native[1] != decoded[1] * native[0] / decoded[0]:
        assert wrong_edge != pytest.approx(native[1])


def test_a_known_preview_box_maps_to_the_native_extent_on_both_axes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, meta, decoded = _preview_of(monkeypatch, tmp_path, (1000, 333))
    # 1000x333 previews at 256 on the long edge; the whole preview is one box.
    assert decoded[0] == DEFAULT_THUMBNAIL_MAX_EDGE
    box = (0, 0, decoded[0], decoded[1])
    native_box = (
        box[0] * meta["scale_x"],
        box[1] * meta["scale_y"],
        box[2] * meta["scale_x"],
        box[3] * meta["scale_y"],
    )
    assert native_box == pytest.approx((0, 0, 1000, 333))


def test_the_text_block_states_both_factors_for_a_client_that_forwards_only_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, meta, _ = _preview_of(monkeypatch, tmp_path, (1000, 333))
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


def test_a_large_asset_is_previewed_smaller_and_the_scale_says_by_how_much(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The whole reason four numbers travel. An agent measuring a box on the
    # returned pixels has to multiply by `scale` to reach the frame annotations
    # live in, and nothing downstream could detect the mistake if it did not.
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "big", count=1, size=(1024, 512))
    batch_id = payload(call("ingest", project=named, path=str(tmp_path / "big")))["batch_id"]

    meta = call(
        "get_asset_image", project=named, asset_id=_first_asset(named, batch_id)
    ).structured_content
    assert meta is not None
    assert (meta["width"], meta["height"]) == (1024, 512)
    assert max(meta["image_width"], meta["image_height"]) == DEFAULT_THUMBNAIL_MAX_EDGE
    assert meta["scale"] == pytest.approx(1024 / meta["image_width"])
    assert meta["scale"] > 1


def test_an_asset_smaller_than_the_cap_is_never_enlarged_and_scales_by_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, batch_id = ingested(monkeypatch, tmp_path, count=1)
    meta = call(
        "get_asset_image", project=named, asset_id=_first_asset(named, batch_id)
    ).structured_content
    assert meta is not None
    assert (meta["image_width"], meta["image_height"]) == (meta["width"], meta["height"])
    assert meta["scale"] == 1.0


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


def test_an_unknown_asset_is_refused_in_the_envelope(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from uuid import uuid4

    named, _ = ingested(monkeypatch, tmp_path, count=1)
    assert error(call("get_asset_image", project=named, asset_id=str(uuid4())))["message"]


def test_a_malformed_asset_id_is_refused_before_the_kernel_sees_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, _ = ingested(monkeypatch, tmp_path, count=1)
    assert (
        "must be a UUID"
        in error(call("get_asset_image", project=named, asset_id="not-a-uuid"))["message"]
    )


def test_every_image_format_has_a_media_type() -> None:
    # The `ProgressCounts` bargain: a format added to the enum without an entry
    # fails here rather than crashing one download in a thousand, or serving the
    # bytes under the wrong type.
    assert set(SUFFIXES) == set(ImageFormat)
    assert SUFFIXES[THUMBNAIL_FORMAT] == "jpeg"


def test_the_description_states_the_cap_the_port_actually_pins() -> None:
    # The number is spelled out in the docstring because a docstring cannot be an
    # f-string. This is the tripwire that keeps the two in step.
    from visionset.mcp.assets import get_asset_image

    assert str(DEFAULT_THUMBNAIL_MAX_EDGE) in (get_asset_image.__doc__ or "")


def test_list_project_assets_includes_one_removed_from_its_batch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, batch_id = ingested(monkeypatch, tmp_path, count=3)
    members = payload(call("list_batch_assets", batch_id=batch_id))["items"]
    removed = str(members[0]["id"])
    call("remove_batch_assets", batch_id=batch_id, asset_ids=[removed])

    listed = payload(call("list_project_assets", project=named))

    assert listed["total"] == 3
    assert removed in {item["id"] for item in listed["items"]}
    assert removed not in {
        item["id"] for item in payload(call("list_batch_assets", batch_id=batch_id))["items"]
    }


def test_list_project_assets_pages_with_a_stable_total(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, _ = ingested(monkeypatch, tmp_path, count=3)
    everything = payload(call("list_project_assets", project=named))["items"]

    page = payload(call("list_project_assets", project=named, limit=2, offset=1))
    past = payload(call("list_project_assets", project=named, offset=9))

    assert page["total"] == 3
    assert page["items"] == everything[1:3]
    assert past == {"items": [], "total": 3}


def test_list_project_assets_puts_the_newest_ingest_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, first_batch = ingested(monkeypatch, tmp_path, count=2)
    write_images(tmp_path / "later", count=2, first_seed=100)
    second_batch = payload(call("ingest", project=named, path=str(tmp_path / "later")))["batch_id"]

    def ids(batch_id: str) -> set[str]:
        return {i["id"] for i in payload(call("list_batch_assets", batch_id=batch_id))["items"]}

    listed = [item["id"] for item in payload(call("list_project_assets", project=named))["items"]]

    assert set(listed[:2]) == ids(second_batch)
    assert set(listed[2:]) == ids(first_batch)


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


def test_a_scan_is_not_sent_in_full_as_an_image(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named, asset_id = _scan(monkeypatch, tmp_path)

    envelope = error(call("get_asset_image", project=named, asset_id=asset_id, full=True))

    assert envelope["code"] == "UNSUPPORTED_MEDIA"
