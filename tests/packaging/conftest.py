from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from tests.packaging._wheel import REPO_ROOT, clean_env, console_script, wheel_path


@pytest.fixture(scope="session")
def installed(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The wheel, in a fresh virtual environment with nothing else in it.

    `--no-cache` so a previously built wheel of the same version cannot be served
    from uv's cache instead of this one — a version-stamping test that read a
    cached artifact would pass while testing the wrong bytes.

    Session-scoped so every module here shares one install; nothing writes into it.
    """
    root = tmp_path_factory.mktemp("clean-venv")
    venv = root / "venv"
    subprocess.run(["uv", "venv", str(venv)], check=True, capture_output=True)
    subprocess.run(
        ["uv", "pip", "install", "--no-cache", "--python", str(venv), str(wheel_path())],
        check=True,
        capture_output=True,
    )
    return venv


@pytest.fixture
def foreign_cwd(tmp_path: Path) -> Path:
    cwd = tmp_path / "elsewhere"
    cwd.mkdir()
    assert not cwd.resolve().is_relative_to(REPO_ROOT)
    return cwd


@pytest.fixture
def workspace(installed: Path, foreign_cwd: Path, tmp_path: Path) -> Path:
    root = tmp_path / "ws"
    result = subprocess.run(
        [str(console_script(installed)), "init", str(root)],
        cwd=foreign_cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return root
