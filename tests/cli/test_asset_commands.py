"""``visionset asset``: a project's assets and the bytes behind them, at a terminal."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.cli._flow import (
    ingested_batch,
    ok,
    payload,
    project,
    published_release,
    run,
    usage_error,
    workspace,
)
from tests.fixtures.point_clouds import write_scans

from visionset import wire
from visionset.cli import assets as assets_module
from visionset.kernel import ThumbnailNotCached
from visionset.kernel.services import BatchService, IngestService, ProjectService, WorkspaceService


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


@pytest.fixture()
def rig(root: Path, tmp_path: Path) -> tuple[str, str]:
    name, _ = ingested_batch(root, tmp_path)
    return name, payload(root, "asset", "list", name)["items"][0]["id"]


def _ids(root: Path, name: str, *extra: str) -> list[str]:
    return [one["id"] for one in payload(root, "asset", "list", name, *extra)["items"]]


def test_list_prints_the_wire_page(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)

    document = payload(root, "asset", "list", name)

    opened = WorkspaceService.open(root)
    found = IngestService(opened).assets(ProjectService(opened).resolve(name).id)
    opened.close()
    assert document == {"items": [wire.asset(one) for one in found], "total": len(found)}
    assert document["total"] == 6


def test_list_pages_deterministically(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)
    everything = _ids(root, name)

    first = payload(root, "asset", "list", name, "--limit", "4")
    second = _ids(root, name, "--limit", "4", "--offset", "4")

    assert [one["id"] for one in first["items"]] == everything[:4]
    assert first["total"] == 6
    assert second == everything[4:]
    assert _ids(root, name) == everything


def test_an_offset_past_the_end_is_an_empty_page(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)

    assert payload(root, "asset", "list", name, "--offset", "50") == {"items": [], "total": 6}


def test_an_empty_project_lists_a_header_and_says_so(root: Path) -> None:
    name = project(root)

    result = run(root, "asset", "list", name)

    assert result.exit_code == 0, result.output
    assert len(result.stdout.splitlines()) == 1
    assert "No assets" in result.stderr
    assert payload(root, "asset", "list", name) == {"items": [], "total": 0}


def test_list_narrows_to_one_source(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)
    source = payload(root, "source", "list", name)["items"][0]["id"]

    assert _ids(root, name, "--source", source) == _ids(root, name)


def test_a_source_of_another_project_is_refused(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)
    other = project(root, "elsewhere")
    source = payload(root, "source", "list", name)["items"][0]["id"]

    result = run(root, "asset", "list", other, "--source", source, "--json")

    assert result.exit_code == 1
    assert '"SOURCE_NOT_FOUND"' in result.stdout


def test_show_prints_the_wire_document(root: Path, rig: tuple[str, str]) -> None:
    name, asset = rig

    shown = payload(root, "asset", "show", name, asset)

    assert shown["id"] == asset
    assert shown["modality"] == "image"
    assert ok(root, "asset", "show", name, asset).splitlines()[1].split()[0] == asset


def test_show_of_an_unknown_asset_is_refused(root: Path, rig: tuple[str, str]) -> None:
    name, _ = rig

    result = run(root, "asset", "show", name, str(uuid4()), "--json")

    assert result.exit_code == 1
    assert '"ASSET_NOT_FOUND"' in result.stdout


def test_an_asset_of_another_project_is_refused(root: Path, rig: tuple[str, str]) -> None:
    _, asset = rig
    other = project(root, "elsewhere")

    for command in ("show", "batches"):
        result = run(root, "asset", command, other, asset, "--json")
        assert result.exit_code == 1
        assert '"ASSET_NOT_FOUND"' in result.stdout


def test_batches_lists_what_holds_the_asset(root: Path, rig: tuple[str, str]) -> None:
    name, asset = rig

    document = payload(root, "asset", "batches", name, asset)
    listed = payload(root, "batch", "list", "-p", name)

    assert document["total"] == 1
    assert document["items"] == listed["items"]


def test_batches_of_an_asset_in_none_is_an_empty_page(root: Path, tmp_path: Path) -> None:
    name, batch = ingested_batch(root, tmp_path)
    ids = _ids(root, name)
    opened = WorkspaceService.open(root)
    BatchService(opened).remove_assets(UUID(batch), [UUID(ids[0])])
    opened.close()

    assert payload(root, "asset", "batches", name, ids[0]) == {"items": [], "total": 0}


def test_content_is_byte_identical_to_the_ingested_file(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig
    out = tmp_path / "out" / "frame.bin"

    document = payload(root, "asset", "content", name, asset, "--output", str(out))

    written = out.read_bytes()
    originals = {
        hashlib.sha256(p.read_bytes()).hexdigest(): p for p in (tmp_path / "incoming").iterdir()
    }
    assert hashlib.sha256(written).hexdigest() in originals
    assert document["path"] == str(out)
    assert document["bytes"] == len(written)
    assert document["media_type"].startswith("image/")
    assert document["asset_id"] == asset


def test_content_names_the_file_on_stdout_without_json(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig
    out = tmp_path / "frame.png"

    assert ok(root, "asset", "content", name, asset, "-o", str(out)) == str(out)
    assert out.stat().st_size > 0


def test_content_without_output_is_a_usage_error(root: Path, rig: tuple[str, str]) -> None:
    name, asset = rig

    result = run(root, "asset", "content", name, asset)

    assert result.exit_code == 2
    assert "--output" in usage_error(result)


def test_output_dash_streams_to_stdout(root: Path, tmp_path: Path, rig: tuple[str, str]) -> None:
    name, asset = rig
    out = tmp_path / "copy"
    ok(root, "asset", "content", name, asset, "--output", str(out))

    result = run(root, "asset", "content", name, asset, "--output", "-")

    assert result.exit_code == 0, result.output
    assert result.stdout_bytes == out.read_bytes()


def test_output_dash_is_refused_beside_json(root: Path, rig: tuple[str, str]) -> None:
    name, asset = rig

    result = run(root, "asset", "content", name, asset, "--output", "-", "--json")

    assert result.exit_code == 2


def test_output_dash_is_refused_on_a_terminal(
    root: Path, rig: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    name, asset = rig
    monkeypatch.setattr(assets_module, "_stdout_is_terminal", lambda: True)

    result = run(root, "asset", "content", name, asset, "--output", "-")

    assert result.exit_code == 2
    assert "terminal" in usage_error(result)


def test_a_failed_copy_leaves_no_file(root: Path, rig: tuple[str, str], tmp_path: Path) -> None:
    name, asset = rig
    out = tmp_path / "frame.png"
    out.write_bytes(b"keep")

    def explode(source: object, target: object) -> int:
        raise OSError("disk full")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(assets_module, "_copy", explode)
        result = run(root, "asset", "content", name, asset, "--output", str(out))

    assert result.exit_code == 1
    assert out.read_bytes() == b"keep"
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".frame")] == []


def test_the_copy_reads_in_bounded_chunks() -> None:
    sizes: list[int] = []

    class Stream(io.BytesIO):
        def read(self, size: int | None = -1) -> bytes:
            assert size is not None and size > 0
            sizes.append(size)
            return super().read(size)

    sink = io.BytesIO()
    total = assets_module._copy(Stream(b"x" * (3 * assets_module._CHUNK + 5)), sink)  # noqa: SLF001

    assert total == len(sink.getvalue()) == 3 * assets_module._CHUNK + 5  # noqa: SLF001
    assert set(sizes) == {assets_module._CHUNK}  # noqa: SLF001


def test_thumbnail_writes_the_cached_jpeg(root: Path, tmp_path: Path, rig: tuple[str, str]) -> None:
    name, asset = rig
    out = tmp_path / "thumb.jpg"

    document = payload(root, "asset", "thumbnail", name, asset, "--output", str(out))

    assert document["media_type"] == "image/jpeg"
    assert out.read_bytes()[:2] == b"\xff\xd8"
    assert document["bytes"] == out.stat().st_size


def test_an_uncached_thumbnail_is_refused(
    root: Path, tmp_path: Path, rig: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    name, asset = rig

    def refuse(self: IngestService, found: object) -> None:
        raise ThumbnailNotCached("no preview")

    monkeypatch.setattr(IngestService, "open_thumbnail", refuse)

    result = run(root, "asset", "thumbnail", name, asset, "-o", str(tmp_path / "t.jpg"), "--json")

    assert result.exit_code == 1
    assert '"THUMBNAIL_NOT_CACHED"' in result.stdout
    assert not (tmp_path / "t.jpg").exists()


def test_points_writes_the_vspc_buffer(root: Path, tmp_path: Path) -> None:
    name = project(root)
    ok(
        root,
        "ingest",
        str(write_scans(tmp_path / "scans")),
        "-p",
        name,
        "--point-clouds",
        "camera_rdf",
    )
    asset = payload(root, "asset", "list", name)["items"][0]["id"]
    out = tmp_path / "scan.vspc"

    document = payload(root, "asset", "points", name, asset, "--output", str(out))

    opened = WorkspaceService.open(root)
    expected = (
        IngestService(opened).points(ProjectService(opened).resolve(name).id, UUID(asset)).encode()
    )
    opened.close()
    assert out.read_bytes() == expected
    assert out.read_bytes()[:4] == b"VSPC"
    assert document["media_type"] == "application/octet-stream"
    assert document["bytes"] == len(expected)


def test_points_of_an_image_is_refused(root: Path, tmp_path: Path, rig: tuple[str, str]) -> None:
    name, asset = rig

    result = run(root, "asset", "points", name, asset, "-o", str(tmp_path / "p"), "--json")

    assert result.exit_code == 1
    assert '"ASSET_NOT_FOUND"' in result.stdout


def test_points_budget_outside_the_range_is_a_usage_error(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig

    result = run(
        root, "asset", "points", name, asset, "-o", str(tmp_path / "p"), "--max-points", "1"
    )

    assert result.exit_code == 2


def test_json_refusals_are_machine_readable(root: Path, rig: tuple[str, str]) -> None:
    name, _ = rig
    result = run(root, "asset", "show", name, str(uuid4()), "--json")

    assert json.loads(result.stdout)["error"]["code"] == "ASSET_NOT_FOUND"


def test_releases_lists_the_release_that_froze_the_asset(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    asset = payload(root, "asset", "list", name)["items"][0]["id"]

    listed = payload(root, "asset", "releases", name, asset)
    published = payload(root, "release", "list", "--project", name)

    assert listed["items"] == published["items"]
    assert [one["tag"] for one in listed["items"]] == ["v1.0"]


def test_releases_of_an_unreleased_asset_is_an_empty_page(root: Path, rig: tuple[str, str]) -> None:
    name, asset = rig

    assert payload(root, "asset", "releases", name, asset)["items"] == []


def test_releases_of_an_unknown_asset_is_refused(root: Path, rig: tuple[str, str]) -> None:
    name, _ = rig

    result = run(root, "asset", "releases", name, str(uuid4()), "--json")

    assert result.exit_code == 1
    assert '"ASSET_NOT_FOUND"' in result.stdout
