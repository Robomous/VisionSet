"""`get_depth`, `set_depth`, `clear_depth`: an agent attaching a depth map from a file (#1714)."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest
from tests.mcp._flow import call, error, ingested, payload

from visionset.kernel.domain import DEPTH_MAGIC

WIDTH, HEIGHT = 32, 24


@pytest.fixture()
def rig(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[str, str]:
    named, _ = ingested(monkeypatch, tmp_path, count=1)
    asset = payload(call("list_project_assets", project=named))["items"][0]["id"]
    return named, str(asset)


def _vsdepth(tmp_path: Path, value: float = 4.0) -> str:
    count = WIDTH * HEIGHT
    path = tmp_path / "depth.vsdepth"
    path.write_bytes(
        struct.pack("<8sII", DEPTH_MAGIC, WIDTH, HEIGHT)
        + struct.pack(f"<{count}f", *[value] * count)
    )
    return str(path)


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ("missing", "no such path: "),
        (".", "is not a file"),
        ("https://example.com/depth.png", "URL or protocol"),
    ],
    ids=["missing", "directory", "url"],
)
def test_a_path_that_is_no_file_is_refused_before_the_workspace_is_read(
    rig: tuple[str, str], tmp_path: Path, given: str, message: str
) -> None:
    named, asset_id = rig
    path = given if "://" in given else str(tmp_path / given)

    refused = error(call("set_depth", project=named, asset_id=asset_id, path=path))

    assert refused["code"] == "VALIDATION_ERROR"
    assert message in refused["message"]


def test_a_relative_path_is_named_resolved_in_a_refusal(
    rig: tuple[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named, asset_id = rig
    monkeypatch.chdir(tmp_path)

    refused = error(call("set_depth", project=named, asset_id=asset_id, path="missing"))

    assert refused["message"] == f"no such path: {tmp_path.resolve() / 'missing'}"


def test_a_file_that_fails_to_read_is_a_typed_refusal(
    rig: tuple[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named, asset_id = rig
    path = _vsdepth(tmp_path)

    def unreadable(self: Path) -> bytes:
        raise OSError(5, "Input/output error")

    monkeypatch.setattr(Path, "read_bytes", unreadable)
    refused = error(call("set_depth", project=named, asset_id=asset_id, path=path))

    assert refused["code"] == "VALIDATION_ERROR"
    assert "could not be read: Input/output error" in refused["message"]


def test_a_scale_for_metres_is_refused(rig: tuple[str, str], tmp_path: Path) -> None:
    named, asset_id = rig
    path = _vsdepth(tmp_path)

    refused = error(call("set_depth", project=named, asset_id=asset_id, path=path, scale=0.001))

    assert refused["code"] == "DEPTH_MAP_INVALID"
