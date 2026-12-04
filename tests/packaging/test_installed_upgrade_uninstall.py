"""A reinstall and an uninstall of the wheel leave a workspace's data alone."""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from tests.packaging._wheel import VERSION, clean_env, console_script, wheel_path

WHEEL = wheel_path()


def _uv(*args: str) -> None:
    subprocess.run(["uv", *args], check=True, capture_output=True)


def _version(venv: Path, cwd: Path) -> str:
    result = subprocess.run(
        [str(console_script(venv)), "--version"],
        cwd=cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def _digests(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_reinstall_and_uninstall_leave_the_workspace_untouched(
    tmp_path: Path, locked_constraints: Path
) -> None:
    pinned = ("--constraint", str(locked_constraints))
    venv = tmp_path / "venv"
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _uv("venv", str(venv))
    _uv("pip", "install", "--no-cache", *pinned, "--python", str(venv), str(WHEEL))

    workspace = tmp_path / "ws"
    subprocess.run(
        [str(console_script(venv)), "init", str(workspace)],
        cwd=elsewhere,
        env=clean_env(),
        capture_output=True,
        check=True,
    )
    marker = workspace / "keep.txt"
    marker.write_text("data that outlives the install\n", encoding="utf-8")
    before = _digests(workspace)
    assert len(before) > 1

    _uv("pip", "install", "--no-cache", "--reinstall", *pinned, "--python", str(venv), str(WHEEL))
    assert VERSION in _version(venv, elsewhere)
    assert _digests(workspace) == before

    _uv("pip", "uninstall", "--python", str(venv), "visionset")
    assert not console_script(venv).exists()
    assert _digests(workspace) == before
