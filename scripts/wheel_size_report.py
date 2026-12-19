"""Report how close a built wheel is to the size ceiling `tests/packaging` enforces.

Never fails on size: the ceiling is `test_wheel.py`'s to enforce. This prints the
growth picture a reviewer needs, to the job summary when `GITHUB_STEP_SUMMARY` is set,
and raises a `::warning::` annotation when the headroom is under `WARN_BELOW_PERCENT`.

    python scripts/wheel_size_report.py dist/visionset-*.whl [--baseline main-wheel.whl]

With `--baseline`, the report also shows how much the wheel grew against the wheel built from
`main`, in total and per directory.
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
TOP_CHANGES = 5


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


def growth_lines(
    counted: int, by_directory: dict[str, int], baseline: Path, ort_prefix: str
) -> list[str]:
    base_counted, _, base_directories = measure(baseline, ort_prefix)
    delta = counted - base_counted
    changes = {
        name: by_directory.get(name, 0) - base_directories.get(name, 0)
        for name in by_directory.keys() | base_directories.keys()
    }
    moved = sorted((item for item in changes.items() if item[1]), key=lambda item: -abs(item[1]))[
        :TOP_CHANGES
    ]
    lines = [
        "",
        f"Growth against `{baseline.name}` (built from `main`): **{delta:+,} bytes** "
        f"({delta / base_counted * 100:+.2f}%), counted part {base_counted:,} to {counted:,}.",
    ]
    if moved:
        lines += [
            "",
            "| Largest changes (compressed) | Bytes |",
            "| --- | ---: |",
            *(f"| `{name}` | {change:+,} |" for name, change in moved),
        ]
    return lines


def render(
    wheel: Path, source: Path = CEILING_SOURCE, baseline: Path | None = None
) -> tuple[str, float]:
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
    if baseline is not None:
        lines += growth_lines(counted, by_directory, baseline, ort_prefix)
    if percent < WARN_BELOW_PERCENT:
        print(
            f"::warning::the wheel has {headroom:,} bytes ({percent:.1f}%) of headroom under "
            "MAX_WHEEL_BYTES; re-base the ceiling during release preparation (#1809)"
        )
    return "\n".join(lines) + "\n", percent


def main(argv: list[str]) -> int:
    args = argv[1:]
    baseline = None
    if len(args) == 3 and args[1] == "--baseline":
        baseline = Path(args.pop())
        args.pop()
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    report, _ = render(Path(args[0]), baseline=baseline)
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
