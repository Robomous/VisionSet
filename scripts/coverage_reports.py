"""Check the coverage reports CI hands to SonarQube, and join the frontend's.

    python3 -m scripts.coverage_reports python <coverage.xml>
    python3 -m scripts.coverage_reports frontend <output.lcov> <shard directory>...

Standard library only: CI runs it on a bare interpreter. It fails on a missing or empty
report and on a path that is not a tracked file, because the scanner only warns about
either and then publishes the remainder as if it were everything.
"""

from __future__ import annotations

import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SHARDED_PACKAGE = "ui-core"


class ReportError(Exception):
    """A coverage report is missing, empty or names files the repository does not have."""


def tracked_files(root: Path) -> set[str]:
    listing = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True, text=True
    )
    return set(listing.stdout.split("\0")) - {""}


def _check(name: str, hits: dict[str, bool], tracked: set[str], prefix: str) -> None:
    strays = sorted(path for path in hits if path not in tracked or not path.startswith(prefix))
    if strays:
        raise ReportError(f"{name} names files that are not tracked under {prefix}: {strays[:5]}")
    if not any(hits.values()):
        raise ReportError(f"{name} records no covered line")


def check_python(report: Path, tracked: set[str]) -> int:
    """Return how many files the Cobertura report measures."""
    tree = ET.parse(report)
    sources = [source.text for source in tree.iterfind("./sources/source") if source.text]
    if sources:
        raise ReportError(f"{report} is relative to {sources}, not to the repository root")
    hits = {
        cls.attrib["filename"]: any(line.attrib["hits"] != "0" for line in cls.iter("line"))
        for cls in tree.iter("class")
    }
    _check(str(report), hits, tracked, "src/visionset/")
    return len(hits)


def join_frontend(output: Path, shards: list[Path], tracked: set[str]) -> int:
    """Concatenate every package's LCOV and return how many files it measures.

    The first shard runs every package and every shard runs part of `ui-core`. A file two
    shards measured keeps one record per shard; LCOV readers add those up.
    """
    packages = {
        path.split("/")[1]
        for path in tracked
        if path.startswith("frontend/") and path.count("/") == 2 and path.endswith("/package.json")
    }
    joined: list[str] = []
    measured: dict[str, bool] = {}
    for position, shard in enumerate(shards):
        reports = sorted(shard.glob("*/coverage/lcov.info"))
        found = {report.relative_to(shard).parts[0] for report in reports}
        expected = packages if position == 0 else {SHARDED_PACKAGE}
        if missing := sorted(expected - found):
            raise ReportError(f"{shard} holds no coverage report for {missing}")
        for report in reports:
            package = report.relative_to(shard).parts[0]
            text = report.read_text(encoding="utf-8")
            hits: dict[str, bool] = {}
            current = ""
            for line in text.splitlines():
                if line.startswith("SF:"):
                    current = line[3:]
                    hits[current] = False
                elif line.startswith("DA:") and line.split(",")[1] != "0":
                    hits[current] = True
            _check(str(report), hits, tracked, f"frontend/{package}/")
            measured.update(hits)
            joined.append(text if text.endswith("\n") else f"{text}\n")
    output.write_text("".join(joined), encoding="utf-8")
    return len(measured)


def main(argv: list[str]) -> int:
    tracked = tracked_files(Path.cwd())
    try:
        match argv:
            case ["python", report]:
                count = check_python(Path(report), tracked)
            case ["frontend", output, *shards] if shards:
                count = join_frontend(Path(output), [Path(shard) for shard in shards], tracked)
            case _:
                print(__doc__, file=sys.stderr)
                return 2
    except (ReportError, OSError, ET.ParseError) as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    print(f"{argv[0]}: {count} files measured")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
