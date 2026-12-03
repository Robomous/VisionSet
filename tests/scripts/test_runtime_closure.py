"""The packages the without-runtime sync leaves out are the ones only the runtime needs."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / ".github" / "actions" / "sync-without-runtime" / "runtime_closure.py"

LOCK = """
version = 1

[[package]]
name = "visionset"
dependencies = [{ name = "click" }, { name = "torch" }]

[package.optional-dependencies]
mlflow = [{ name = "mlflow-skinny" }]

[package.dev-dependencies]
dev = [{ name = "pytest" }]

[[package]]
name = "click"

[[package]]
name = "pytest"

[[package]]
name = "mlflow-skinny"
dependencies = [{ name = "pyyaml" }]

[[package]]
name = "pyyaml"

[[package]]
name = "torch"
dependencies = [{ name = "pyyaml" }, { name = "sympy" }]

[[package]]
name = "sympy"
"""


def excluded(tmp_path: Path, lock: str) -> set[str]:
    path = tmp_path / "uv.lock"
    path.write_text(lock)
    out = subprocess.run(
        [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, check=True
    )
    return set(out.stdout.split())


def test_only_what_the_runtime_alone_needs_is_excluded(tmp_path: Path) -> None:
    assert excluded(tmp_path, LOCK) == {"torch", "sympy"}


def test_a_package_an_extra_needs_stays_installed(tmp_path: Path) -> None:
    assert "pyyaml" not in excluded(tmp_path, LOCK)
