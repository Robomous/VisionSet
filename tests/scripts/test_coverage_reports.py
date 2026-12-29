"""CI's check on the coverage reports SonarQube imports."""

from __future__ import annotations

from pathlib import Path

import pytest
from scripts.coverage_reports import SHARDED_PACKAGE, ReportError, check_python, join_frontend

TRACKED = {
    "src/visionset/a.py",
    "frontend/one/package.json",
    "frontend/one/src/index.ts",
    f"frontend/{SHARDED_PACKAGE}/package.json",
    f"frontend/{SHARDED_PACKAGE}/src/index.ts",
}


def _xml(path: Path, filename: str, *, source: str = "", hits: int = 1) -> Path:
    path.write_text(
        f"<coverage><sources><source>{source}</source></sources><packages><package><classes>"
        f'<class filename="{filename}"><lines><line number="1" hits="{hits}"/></lines></class>'
        "</classes></package></packages></coverage>"
    )
    return path


def _lcov(shard: Path, package: str, source: str, *, hits: int = 1) -> None:
    report = shard / package / "coverage" / "lcov.info"
    report.parent.mkdir(parents=True)
    report.write_text(f"TN:\nSF:{source}\nDA:1,{hits}\nend_of_record\n")


def test_a_python_report_on_tracked_files_passes(tmp_path: Path) -> None:
    assert check_python(_xml(tmp_path / "c.xml", "src/visionset/a.py"), TRACKED) == 1


@pytest.mark.parametrize(
    ("filename", "source", "hits", "reason"),
    [
        ("a.py", "", 1, "not tracked"),
        ("src/visionset/a.py", "/home/runner/work", 1, "not to the repository root"),
        ("src/visionset/a.py", "", 0, "no covered line"),
    ],
)
def test_a_python_report_sonar_would_misread_is_refused(
    tmp_path: Path, filename: str, source: str, hits: int, reason: str
) -> None:
    report = _xml(tmp_path / "c.xml", filename, source=source, hits=hits)
    with pytest.raises(ReportError, match=reason):
        check_python(report, TRACKED)


def test_every_shard_and_package_reaches_the_joined_report(tmp_path: Path) -> None:
    first, second, output = tmp_path / "1", tmp_path / "2", tmp_path / "out.lcov"
    _lcov(first, "one", "frontend/one/src/index.ts")
    _lcov(first, "ui-core", f"frontend/{SHARDED_PACKAGE}/src/index.ts")
    _lcov(second, "ui-core", f"frontend/{SHARDED_PACKAGE}/src/index.ts", hits=2)
    assert join_frontend(output, [first, second], TRACKED) == 2
    assert output.read_text().count(f"SF:frontend/{SHARDED_PACKAGE}/src/index.ts\n") == 2
    assert output.read_text().count("SF:frontend/one/src/index.ts\n") == 1


@pytest.mark.parametrize(
    ("first", "second", "missing"),
    [
        (["one"], ["ui-core"], "1 holds no coverage report for \\['ui-core'\\]"),
        (["ui-core"], ["ui-core"], "1 holds no coverage report for \\['one'\\]"),
        (["one", "ui-core"], [], "2 holds no coverage report for \\['ui-core'\\]"),
    ],
)
def test_a_shard_missing_its_part_is_refused(
    tmp_path: Path, first: list[str], second: list[str], missing: str
) -> None:
    for shard, packages in (("1", first), ("2", second)):
        for package in packages:
            _lcov(tmp_path / shard, package, f"frontend/{package}/src/index.ts")
    output = tmp_path / "out.lcov"
    with pytest.raises(ReportError, match=missing):
        join_frontend(output, [tmp_path / "1", tmp_path / "2"], TRACKED)
    assert not output.exists()


def test_a_package_relative_path_is_refused(tmp_path: Path) -> None:
    # Two packages both have a `src/index.ts`, so such a path could name either.
    _lcov(tmp_path / "1", "one", "src/index.ts")
    _lcov(tmp_path / "1", "ui-core", f"frontend/{SHARDED_PACKAGE}/src/index.ts")
    with pytest.raises(ReportError, match="not tracked"):
        join_frontend(tmp_path / "out.lcov", [tmp_path / "1"], TRACKED)
