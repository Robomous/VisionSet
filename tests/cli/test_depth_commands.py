"""``visionset depth``: an image asset's depth map at a terminal (#1714)."""

from __future__ import annotations

import json
import struct
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from tests.cli._flow import ingested_batch, payload, run, usage_error, workspace

from visionset.kernel.domain import DEPTH_MAGIC
from visionset.kernel.services import IngestService, ProjectService, WorkspaceService

WIDTH, HEIGHT = 32, 24


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


@pytest.fixture()
def rig(root: Path, tmp_path: Path) -> tuple[str, str]:
    name, _ = ingested_batch(root, tmp_path)
    opened = WorkspaceService.open(root)
    project = ProjectService(opened).resolve(name)
    asset = IngestService(opened).assets(project.id)[0]
    opened.close()
    return name, str(asset.id)


def _vsdepth(tmp_path: Path, value: float = 2.0) -> Path:
    path = tmp_path / "depth.vsdepth"
    count = WIDTH * HEIGHT
    path.write_bytes(
        struct.pack("<8sII", DEPTH_MAGIC, WIDTH, HEIGHT)
        + struct.pack(f"<{count}f", *[value] * count)
    )
    return path


def _png16(tmp_path: Path) -> Path:
    path = tmp_path / "depth.png"
    counts = [0, *([2500] * (WIDTH * HEIGHT - 1))]
    out = BytesIO()
    Image.frombytes("I;16", (WIDTH, HEIGHT), struct.pack(f"<{len(counts)}H", *counts)).save(
        out, format="PNG"
    )
    path.write_bytes(out.getvalue())
    return path


def test_a_depth_map_round_trips_and_exports_the_stored_bytes(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig
    source = _vsdepth(tmp_path)

    attached = payload(
        root, "depth", "set", str(source), "-p", name, "--asset", asset, "--source", "stereo"
    )
    shown = payload(root, "depth", "show", "-p", name, "--asset", asset)
    out = tmp_path / "out.vsdepth"
    exported = payload(root, "depth", "export", str(out), "-p", name, "--asset", asset)

    assert attached["losses"] == []
    assert attached["depth"] == shown == exported
    assert (shown["valid_pixel_count"], shown["min_depth_m"], shown["source"]) == (
        768,
        2.0,
        "stereo",
    )
    assert out.read_bytes() == source.read_bytes()

    cleared = payload(root, "depth", "clear", "-p", name, "--asset", asset)
    assert cleared == {"asset_id": asset, "removed": True}
    again = payload(root, "depth", "clear", "-p", name, "--asset", asset)
    assert again["removed"] is False


def test_counts_print_the_conversion_they_took(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig
    argv = ["depth", "set", str(_png16(tmp_path)), "-p", name, "--asset", asset]

    result = run(root, *argv, "--scale", "0.002", "--invalid-value", "0")

    assert result.exit_code == 0, result.output
    assert "767 valid pixel(s), 5 to 5 m" in result.stdout
    assert "Converted (integer_counts)" in result.stderr
    assert "0.002" in result.stderr


def test_counts_without_a_scale_are_refused(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig

    result = run(
        root, "depth", "set", str(_png16(tmp_path)), "-p", name, "--asset", asset, "--json"
    )

    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "DEPTH_MAP_INVALID"


def test_a_ray_map_without_a_calibration_is_refused(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig
    argv = ["depth", "set", str(_vsdepth(tmp_path)), "-p", name, "--asset", asset]

    result = run(root, *argv, "--convention", "ray", "--json")

    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "CALIBRATION_MISSING"


def test_export_never_overwrites_a_file(root: Path, tmp_path: Path, rig: tuple[str, str]) -> None:
    name, asset = rig
    payload(root, "depth", "set", str(_vsdepth(tmp_path)), "-p", name, "--asset", asset)
    taken = tmp_path / "taken.vsdepth"
    taken.write_bytes(b"keep me")

    result = run(root, "depth", "export", str(taken), "-p", name, "--asset", asset)

    assert result.exit_code == 2
    assert "already exists" in usage_error(result)
    assert taken.read_bytes() == b"keep me"


def test_show_without_a_map_is_refused(root: Path, rig: tuple[str, str]) -> None:
    name, asset = rig

    result = run(root, "depth", "show", "-p", name, "--asset", asset, "--json")

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "DEPTH_NOT_FOUND"
