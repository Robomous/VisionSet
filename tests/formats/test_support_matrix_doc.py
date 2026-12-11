"""The support matrix cites tests and formats; this holds those citations to the repository.

It checks that what the page names exists, agrees with `verification.json`, and follows the
page's own definitions. Whether a claim is true is the release candidate's reconciliation.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
from datetime import date
from pathlib import Path

import pytest

from visionset.formats.matrix import format_matrix

ROOT = Path(__file__).resolve().parents[2]
DESCRIPTOR = ROOT / "src" / "visionset" / "formats" / "verification.json"
PAGE = ROOT / "docs" / "content" / "support-matrix.md"
LIMITATIONS = ROOT / "docs" / "content" / "limitations.md"

BASELINE_DECISION = "Ratified"
DEFERRAL_STATUS = "Approved future work"

PATH_TOKEN = re.compile(r"`((?:tests|frontend|src|scripts|docs)/[\w./-]+?)(?:::([\w]+))?`")
NAME = re.compile(r"^`([^`]+)`$")

# What each task stores, and on which modality, so a cited format can be held to it.
TASKS: dict[str, tuple[set[str], str]] = {
    "Classification, single and multi-label": ({"classification_tag"}, "image"),
    "Bounding-box detection": ({"bbox"}, "image"),
    "Oriented boxes": ({"obb"}, "image"),
    "Instance segmentation": ({"polygon", "mask"}, "image"),
    "Semantic segmentation": ({"mask"}, "image"),
    "Panoptic segmentation": ({"mask"}, "image"),
    "Keypoints and pose": ({"keypoints"}, "image"),
    "2D lanes": ({"polyline"}, "image"),
    "3D lanes": ({"polyline_3d"}, "point_cloud"),
    "Video tracking": ({"bbox", "obb", "polygon", "polyline"}, "image"),
    "Point-cloud 3D cuboids": ({"cuboid_3d"}, "point_cloud"),
    "Point-cloud 3D polylines": ({"polyline_3d"}, "point_cloud"),
    "Calibrated image 3D cuboids": ({"cuboid_3d"}, "image"),
    "Depth": (set(), "image"),
    "Text regions (OCR labeling)": ({"bbox", "obb", "polygon"}, "image"),
}
# Tasks stored as a per-asset raster rather than a geometry: a format carries one by
# declaring that it reads or writes that raster.
RASTER_TASKS: dict[str, str] = {"Depth": "depth"}


def _tables(text: str) -> list[list[dict[str, str]]]:
    tables: list[list[dict[str, str]]] = []
    block: list[list[str]] = []
    for line in [*text.splitlines(), ""]:
        if line.startswith("|"):
            block.append([cell.strip() for cell in line.strip().strip("|").split("|")])
            continue
        if len(block) > 2:
            header, *rows = block[:1] + block[2:]
            tables.append([dict(zip(header, row, strict=True)) for row in rows])
        block = []
    return tables


def _table(text: str, column: str) -> list[dict[str, str]]:
    (rows,) = [table for table in _tables(text) if column in table[0]]
    return rows


@pytest.fixture(scope="module")
def text() -> str:
    return PAGE.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def formats() -> dict[str, dict[str, dict[str, object] | None]]:
    return json.loads(DESCRIPTOR.read_text(encoding="utf-8"))["formats"]


@pytest.fixture(scope="module")
def categories(text: str) -> dict[str, bool]:
    return {row["Category"]: row["Used as a status"] == "yes" for row in _table(text, "Category")}


@pytest.fixture(scope="module")
def statuses(categories: dict[str, bool]) -> set[str]:
    return {name for name, used in categories.items() if used}


@pytest.fixture(scope="module")
def what(text: str) -> list[dict[str, str]]:
    return _table(text, "QA and validation")


@pytest.fixture(scope="module")
def evidence(text: str) -> list[dict[str, str]]:
    return _table(text, "Required baseline")


def _cited(cell: str) -> list[str]:
    """The formats a cell lists; `None`, with or without a reason, lists none."""
    if cell == "None" or cell.startswith("None:"):
        return []
    parts = [part.strip() for part in cell.split(",")]
    names = [NAME.match(part) for part in parts]
    assert all(names), f"not a list of formats: {cell}"
    return [match.group(1) for match in names if match]


def _readers(row: dict[str, str]) -> list[str]:
    return re.findall(r"`([^`]+)`", re.sub(r"\([^)]*\)", "", row["Independent reader"]))


def _geometries(entry: dict[str, object]) -> set[str]:
    return set(entry["geometries"]) | set(entry.get("degraded_geometries", []))  # type: ignore[call-overload]


def _node_exists(path: Path, node: str) -> bool:
    source = path.read_text(encoding="utf-8")
    if path.suffix == ".py":
        names = {
            n.name
            for n in ast.walk(ast.parse(source))
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        return node in names
    return node in source


def test_every_cited_test_and_spec_exists(text: str) -> None:
    cited = set(PATH_TOKEN.findall(text))
    assert cited
    missing = [
        path + (f"::{node}" if node else "")
        for path, node in sorted(cited)
        if not (ROOT / path).is_file() or (node and not _node_exists(ROOT / path, node))
    ]
    assert missing == []


def test_the_two_task_tables_list_the_same_tasks(
    what: list[dict[str, str]], evidence: list[dict[str, str]]
) -> None:
    assert [row["Task"] for row in what] == [row["Task"] for row in evidence] == list(TASKS)


@pytest.fixture(scope="module")
def rasters() -> dict[str, set[tuple[str, str]]]:
    """Per raster kind, the (format, direction) pairs whose plugin reads or writes it."""
    carried: dict[str, set[tuple[str, str]]] = {kind: set() for kind in RASTER_TASKS.values()}
    for row in format_matrix().rows:
        if row.depth is not None:
            carried["depth"].add((row.format, row.direction))
    return carried


def _carries(
    task: str,
    name: str,
    direction: str,
    entry: dict[str, object],
    rasters: dict[str, set[tuple[str, str]]],
) -> bool:
    geometries, _ = TASKS[task]
    if task in RASTER_TASKS:
        return (name, direction) in rasters[RASTER_TASKS[task]]
    return bool(_geometries(entry) & geometries)


def test_every_format_cell_names_a_format_that_carries_the_task(
    what: list[dict[str, str]],
    formats: dict[str, dict[str, dict[str, object] | None]],
    rasters: dict[str, set[tuple[str, str]]],
) -> None:
    wrong = []
    for row in what:
        for direction, column in (("import", "Import"), ("export", "Export")):
            for name in _cited(row[column]):
                entry = formats.get(name, {}).get(direction)
                if entry is None or not _carries(row["Task"], name, direction, entry, rasters):
                    wrong.append(f"{row['Task']}: {name} ({direction})")
    assert wrong == []


def test_a_none_cell_is_not_beside_a_format_that_carries_the_task(
    what: list[dict[str, str]],
    formats: dict[str, dict[str, dict[str, object] | None]],
    rasters: dict[str, set[tuple[str, str]]],
) -> None:
    contradicted = []
    for row in what:
        _, modality = TASKS[row["Task"]]
        for direction, column in (("import", "Import"), ("export", "Export")):
            if _cited(row[column]):
                continue
            for name, entry in formats.items():
                one = entry[direction]
                if (
                    one
                    and modality in one["modalities"]  # type: ignore[operator]
                    and _carries(row["Task"], name, direction, one, rasters)
                ):
                    contradicted.append(f"{row['Task']}: {name} ({direction})")
    assert contradicted == []


def test_every_raster_task_is_carried_by_some_installed_format(
    rasters: dict[str, set[tuple[str, str]]],
) -> None:
    assert all(rasters[kind] for kind in RASTER_TASKS.values())


def test_every_task_has_a_known_status_and_an_owner(
    evidence: list[dict[str, str]], statuses: set[str]
) -> None:
    for row in evidence:
        status = row["Status"]
        assert status in statuses, row["Task"]
        if status not in {"Unsupported", "Unverified"}:
            assert PATH_TOKEN.search(row["Validation owner"]), row["Task"]


def test_a_stable_task_has_an_export_a_reader_and_a_workflow(
    text: str,
    what: list[dict[str, str]],
    evidence: list[dict[str, str]],
    formats: dict[str, dict[str, dict[str, object] | None]],
) -> None:
    exports = {row["Task"]: _cited(row["Export"]) for row in what}
    workflows = {row["Task"] for row in _table(text, "Path")}
    stable = [row for row in evidence if row["Status"] == "Stable"]
    assert stable
    for row in stable:
        task = row["Task"]
        readers = _readers(row)
        assert exports[task], task
        assert readers, task
        assert task in workflows, task
    for row in evidence:
        for name in _readers(row):
            kinds = {
                e["kind"]
                for direction in ("import", "export")
                if (entry := formats[name][direction])
                for e in entry["evidence"]  # type: ignore[attr-defined]
            }
            assert "independent_reader" in kinds, f"{row['Task']}: {name}"


def test_a_baseline_task_below_stable_has_a_ratified_decision(
    text: str, evidence: list[dict[str, str]]
) -> None:
    decisions = {row["Item"]: row["Status"] for row in _table(text, "Evidence gap")}
    below = [
        row["Task"]
        for row in evidence
        if row["Required baseline"] == "yes" and row["Status"] != "Stable"
    ]
    assert below
    for task in below:
        matching = [status for item, status in decisions.items() if task.lower() in item.lower()]
        assert matching, f"{task} has no decision"
        assert matching == [BASELINE_DECISION], task
    assert set(decisions.values()) == {BASELINE_DECISION}


def test_no_decision_is_still_needed(text: str) -> None:
    assert not re.search(r"decision needed|awaiting a maintainer|proposed", text, re.IGNORECASE)


def test_every_deferral_is_approved_future_work_and_stated_publicly(text: str) -> None:
    deferrals = _table(text, "Stated in")
    limitations = LIMITATIONS.read_text(encoding="utf-8")
    assert deferrals
    for row in deferrals:
        assert row["Status"] == DEFERRAL_STATUS, row["Item"]
        issue = re.search(r"\(#(\d+)\)", row["Item"])
        assert issue, row["Item"]
        assert f"#{issue.group(1)}" in limitations, row["Item"]


def test_the_version_and_decision_date_are_well_formed(text: str) -> None:
    version = re.search(r"^\| Matrix version \| (\d+) \|$", text, re.MULTILINE)
    assert version is not None
    assert int(version.group(1)) >= 2
    decided = re.search(r"^\| Decided on \| (\d{4}-\d{2}-\d{2}) \|$", text, re.MULTILINE)
    assert decided is not None
    date.fromisoformat(decided.group(1))
    assert re.search(r"^\| Status \| Ratified\b", text, re.MULTILINE)


def test_platform_and_surface_rows_have_valid_statuses_and_sources(
    text: str, statuses: set[str], categories: dict[str, bool]
) -> None:
    platforms = _table(text, "Source")
    assert platforms
    for row in platforms:
        assert row["Status"] in statuses, row["Item"]
        assert row["Source"], row["Item"]
    surfaces = _table(text, "Browser")
    assert surfaces
    for row in surfaces:
        assert row["Status"] in categories, row["Capability"]
        assert PATH_TOKEN.search(row["Validation owner"]), row["Capability"]
        assert row["Why"], row["Capability"]


def test_the_pinned_commit_is_a_hash_in_the_repository(text: str) -> None:
    match = re.search(r"^\| Pinned commit \| `([^`]*)` \|$", text, re.MULTILINE)
    assert match is not None
    commit = match.group(1)
    assert re.fullmatch(r"[0-9a-f]{8}(?:[0-9a-f]{32})?", commit)

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)

    if git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("not a git checkout")
    if git("rev-parse", "--is-shallow-repository").stdout.strip() == "true":
        pytest.skip("a shallow clone does not hold the pinned commit")
    assert git("cat-file", "-e", f"{commit}^{{commit}}").returncode == 0
