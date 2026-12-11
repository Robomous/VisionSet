"""Report how close a built wheel is to the size ceiling `tests/packaging` enforces.

Never fails on size: the ceiling is `test_wheel.py`'s to enforce. This prints the
growth picture a reviewer needs, to the job summary when `GITHUB_STEP_SUMMARY` is set,
and raises a `::warning::` annotation when the headroom is under `WARN_BELOW_PERCENT`.

    python scripts/wheel_size_report.py dist/visionset-*.whl
"""

from __future__ import annotations

import ast
import os
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CEILING_SOURCE = REPO_ROOT / "tests" / "packaging" / "test_wheel.py"
WARN_BELOW_PERCENT = 1.0
TOP_DIRECTORIES = 10


def _evaluate(node: ast.expr) -> int | str:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, str)):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(left, int) and isinstance(right, int):
            return left * right
    raise ValueError(f"unsupported constant expression: {ast.unparse(node)}")


def read_constant(source: Path, name: str) -> int | str:
    """Evaluate the module-level constant ``name`` without importing the test module."""
    for node in ast.parse(source.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            return _evaluate(node.value)
    raise LookupError(f"{source} defines no {name}")


def measure(wheel: Path, ort_prefix: str) -> tuple[int, int, dict[str, int]]:
    """Return the counted bytes, the ORT payload bytes and the counted bytes per directory."""
    counted = 0
    ort = 0
    by_directory: dict[str, int] = defaultdict(int)
    with zipfile.ZipFile(wheel) as archive:
        for entry in archive.infolist():
            if entry.filename.startswith(ort_prefix):
                ort += entry.compress_size
                continue
            counted += entry.compress_size
            parts = entry.filename.split("/")
            depth = 3 if parts[:2] == ["visionset", "_static"] else 2
            by_directory["/".join(parts[:depth]) if len(parts) > depth else parts[0]] += (
                entry.compress_size
            )
    return counted, ort, dict(by_directory)


def render(wheel: Path, source: Path = CEILING_SOURCE) -> tuple[str, float]:
    ceiling = int(read_constant(source, "MAX_WHEEL_BYTES"))
    ort_ceiling = int(read_constant(source, "MAX_ORT_BYTES"))
    ort_prefix = str(read_constant(source, "ORT_PREFIX"))
    counted, ort, by_directory = measure(wheel, ort_prefix)
    headroom = ceiling - counted
    percent = headroom / ceiling * 100
    lines = [
        f"### Wheel size: `{wheel.name}`",
        "",
        "| | Bytes | KiB |",
        "| --- | ---: | ---: |",
        f"| Counted (without `{ort_prefix}`) | {counted:,} | {counted / 1024:,.1f} |",
        f"| Ceiling (`MAX_WHEEL_BYTES`) | {ceiling:,} | {ceiling / 1024:,.1f} |",
        f"| Headroom | {headroom:,} ({percent:.1f}%) | {headroom / 1024:,.1f} |",
        f"| ORT payload (ceiling {ort_ceiling:,}) | {ort:,} | {ort / 1024:,.1f} |",
        "",
        "| Largest directories (compressed) | Bytes | Share |",
        "| --- | ---: | ---: |",
    ]
    largest = sorted(by_directory.items(), key=lambda item: -item[1])[:TOP_DIRECTORIES]
    lines += [f"| `{name}` | {size:,} | {size / counted * 100:.1f}% |" for name, size in largest]
    if percent < WARN_BELOW_PERCENT:
        print(
            f"::warning::the wheel has {headroom:,} bytes ({percent:.1f}%) of headroom under "
            "MAX_WHEEL_BYTES; re-base the ceiling during release preparation (#1809)"
        )
    return "\n".join(lines) + "\n", percent


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    report, _ = render(Path(argv[1]))
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
