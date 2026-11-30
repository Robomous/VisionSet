"""What every module in this directory shares: which wheel, and how to run what it installed.

Opt-in locally, required in CI — see `test_wheel.py`'s docstring for why. Each test module
calls `wheel_path()` at import, so the skip and the missing-wheel error happen once per
module, before any fixture builds a venv.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

WHEEL_REQUIRED_ENV = "VISIONSET_REQUIRE_WHEEL"
WHEEL_ENV = "VISIONSET_WHEEL"

WHEEL_MISSING_HINT = (
    f"no wheel to test; run `bash scripts/build_dist.sh` first, or set {WHEEL_ENV} to one."
)

OPT_IN_HINT = (
    f"the wheel tests are opt-in: build one and run "
    f"`{WHEEL_REQUIRED_ENV}=1 uv run pytest tests/packaging`, or set {WHEEL_ENV} to a "
    f"wheel. They install into a fresh venv and start a server, which is a minute "
    f"nobody running the unit suite asked for."
)

REPO_ROOT = Path(__file__).resolve().parents[2]

VERSION = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()


def wheel_path() -> Path:
    """The wheel under test: named, or the newest in ``dist/``."""
    named = os.environ.get(WHEEL_ENV)
    if named:
        return Path(named)
    # **Opt-in even when `dist/` holds one.** A developer who built a wheel once
    # should not silently start paying a minute on every `uv run pytest`; and
    # `dist/` is git-ignored, so its contents are not a signal anybody chose.
    if os.environ.get(WHEEL_REQUIRED_ENV) != "1":
        pytest.skip(OPT_IN_HINT, allow_module_level=True)
    built = sorted((REPO_ROOT / "dist").glob("visionset-*.whl"))
    if not built:
        # The variable means "there is a wheel and you must test it", so its
        # absence here is an error rather than a skip — CI sets it, and a build
        # step that silently produced nothing must go red.
        raise RuntimeError(
            f"{WHEEL_MISSING_HINT} ({WHEEL_REQUIRED_ENV}=1 is set, so a missing "
            f"wheel is an error, not a skip.)"
        )
    return built[-1]


def clean_env() -> dict[str, str]:
    """The environment without PYTHONPATH, so nothing outside the venv is importable."""
    return {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}


def bin_dir(venv: Path) -> Path:
    return venv / ("Scripts" if sys.platform == "win32" else "bin")


def console_script(venv: Path) -> Path:
    return bin_dir(venv) / "visionset"


def interpreter(venv: Path) -> Path:
    return bin_dir(venv) / ("python.exe" if sys.platform == "win32" else "python")
