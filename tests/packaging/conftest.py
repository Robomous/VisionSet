from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from tests.packaging._wheel import wheel_path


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
