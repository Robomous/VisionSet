"""``visionset asset``: a project's assets and the bytes behind them, at a terminal."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from uuid import UUID

import pytest
from tests.cli._flow import (
    ingested_batch,
    ok,
    payload,
    project,
    run,
    usage_error,
    workspace,
)
from tests.fixtures.point_clouds import write_scans

from visionset.cli import assets as assets_module
from visionset.kernel import ThumbnailNotCached
from visionset.kernel.services import IngestService, ProjectService, WorkspaceService


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


@pytest.fixture()
def rig(root: Path, tmp_path: Path) -> tuple[str, str]:
    name, _ = ingested_batch(root, tmp_path)
    return name, payload(root, "asset", "list", name)["items"][0]["id"]


def test_an_empty_project_lists_a_header_and_says_so(root: Path) -> None:
    name = project(root)

    result = run(root, "asset", "list", name)

    assert result.exit_code == 0, result.output
    assert len(result.stdout.splitlines()) == 1
    assert "No assets" in result.stderr
    assert payload(root, "asset", "list", name) == {"items": [], "total": 0}


def test_show_prints_the_wire_document(root: Path, rig: tuple[str, str]) -> None:
    name, asset = rig

    shown = payload(root, "asset", "show", name, asset)

    assert shown["id"] == asset
    assert shown["modality"] == "image"
    assert ok(root, "asset", "show", name, asset).splitlines()[1].split()[0] == asset


def test_content_is_byte_identical_to_the_ingested_file_wherever_it_is_written(
    root: Path, tmp_path: Path, rig: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    name, asset = rig
    out = tmp_path / "out" / "frame.bin"
    content = ("asset", "content", name, asset)

    document = payload(root, *content, "--output", str(out))

    written = out.read_bytes()
    originals = {
        hashlib.sha256(p.read_bytes()).hexdigest(): p for p in (tmp_path / "incoming").iterdir()
    }
    assert hashlib.sha256(written).hexdigest() in originals
    assert document["path"] == str(out)
    assert document["bytes"] == len(written)
    assert document["media_type"].startswith("image/")
    assert document["asset_id"] == asset

    named = tmp_path / "frame.png"
    assert ok(root, *content, "-o", str(named)) == str(named)
    assert named.stat().st_size > 0
    streamed = run(root, *content, "--output", "-")
    assert streamed.exit_code == 0, streamed.output
    assert streamed.stdout_bytes == written

    nowhere = run(root, *content)
    assert nowhere.exit_code == 2
    assert "--output" in usage_error(nowhere)
    assert run(root, *content, "--output", "-", "--json").exit_code == 2
    points = ("asset", "points", name, asset, "-o", str(tmp_path / "p"), "--max-points", "1")
    assert run(root, *points).exit_code == 2
    monkeypatch.setattr(assets_module, "_stdout_is_terminal", lambda: True)
    terminal = run(root, *content, "--output", "-")
    assert terminal.exit_code == 2
    assert "terminal" in usage_error(terminal)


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
