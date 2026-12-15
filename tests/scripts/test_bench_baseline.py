"""The benchmark harness measures what it says, on data it generates.

The default suite runs the `quick` profile's image scenarios, each in its own
child process, and checks the report rather than the speed: every scenario
present, every count right, bounds wide enough that only a broken harness or an
order-of-magnitude regression trips them. `VISIONSET_BENCH=1` adds the
sequence and point-cloud datasets.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from scripts.bench_baseline import IMAGE_SCENARIOS, PROFILES, compare, main

QUICK = PROFILES["quick"]
WALL_BOUND_S = 30.0
RSS_BOUND_MB = 1024.0


def _run(tmp_path: Path, *extra: str) -> dict[str, Any]:
    stem = tmp_path / "report"
    code = main(
        ["--profile", "quick", "--workdir", str(tmp_path / "work"), "--report", str(stem), *extra]
    )
    assert code == 0
    assert stem.with_suffix(".md").read_text().count("| images-small |") == len(IMAGE_SCENARIOS)
    report: dict[str, Any] = json.loads(stem.with_suffix(".json").read_text())
    assert not (tmp_path / "work" / "data").exists()
    return report


def _scaled(report: dict[str, Any], factor: float) -> dict[str, Any]:
    scaled: dict[str, Any] = json.loads(json.dumps(report))
    for row in scaled["results"]:
        row["wall_s"] *= factor
        row["peak_rss_mb"] *= factor
    return scaled


def _bounded(report: dict[str, Any]) -> None:
    for row in report["results"]:
        assert 0 < row["wall_s"] < WALL_BOUND_S, row
        assert 0 < row["startup_rss_mb"] <= row["peak_rss_mb"] < RSS_BOUND_MB, row
        assert row["peak_disk_mb"] >= row["final_disk_mb"], row


def test_the_quick_image_scenarios_run_and_report(tmp_path: Path) -> None:
    report = _run(tmp_path, "--only", "images")

    env = report["environment"]
    assert env["python"] and env["cpu"] and env["logical_cpus"]
    [dataset] = report["datasets"]
    assert dataset["items"] == QUICK.images[0]
    assert dataset["labels"] == 3 * QUICK.images[0]
    rows = {row["scenario"]: row for row in report["results"]}
    assert tuple(rows) == IMAGE_SCENARIOS
    _bounded(report)

    assert rows["import"]["details"]["annotations"] == dataset["labels"]
    assert rows["curate"]["details"]["promoted"] == dataset["items"]
    assert sum(rows["verify"]["details"]["folds"]) == dataset["items"]
    augmented = rows["assess"]["details"]["augmented_files"]
    assert rows["export-recipe"]["details"]["images"] == dataset["items"] + augmented
    analytics = rows["analytics"]["details"]
    for timed in ("query", "drill_down", "compare"):
        assert analytics[timed]["samples"] == analytics["samples"] > 0, analytics
        assert analytics[f"{timed}_bytes"] > 0, analytics
    assert analytics["decoded_images"] == {
        "status": "available",
        "measured": dataset["items"],
        "reason": None,
    }
    assert "compared_vectors" not in analytics
    recovery = rows["recovery"]["details"]
    assert recovery["orphans"] == 1
    assert 0 < recovery["killed_at_processed"] < dataset["items"]
    assert recovery["recovered_assets"] == dataset["items"]
    assert recovery["stray_temp_files"] == 0


@pytest.mark.skipif(not os.environ.get("VISIONSET_BENCH"), reason="VISIONSET_BENCH is not set")
def test_the_whole_quick_profile_runs(tmp_path: Path) -> None:
    report = _run(tmp_path)

    names = {(row["dataset"], row["scenario"]) for row in report["results"]}
    assert ("sequence", "export") in names
    assert ("scans", "points") in names
    _bounded(report)
    baseline = tmp_path / "baseline.json"
    baseline.write_text(json.dumps(_scaled(report, 2.0)))
    assert compare(report, baseline, 3.0) == []
    baseline.write_text(json.dumps(_scaled(report, 0.1)))
    code = main(
        [
            "--profile",
            "quick",
            "--workdir",
            str(tmp_path / "work2"),
            "--report",
            str(tmp_path / "second"),
            "--only",
            "images",
            "--scenarios",
            "ingest",
            "--compare",
            str(baseline),
        ]
    )
    assert code == 1
    with pytest.raises(SystemExit):
        main(["--report", str(baseline), "--compare", str(baseline)])


def test_compare_names_a_scenario_over_its_headroom(tmp_path: Path) -> None:
    row = {"dataset": "images-small", "items": 10, "scenario": "ingest"}
    baseline = {"results": [{**row, "wall_s": 1.0, "peak_rss_mb": 100.0}]}
    (tmp_path / "old.json").write_text(json.dumps(baseline))

    within = {"results": [{**row, "wall_s": 2.9, "peak_rss_mb": 290.0}]}
    over = {"results": [{**row, "wall_s": 3.1, "peak_rss_mb": 100.0}]}
    resized = {"results": [{**row, "items": 20, "wall_s": 9.0, "peak_rss_mb": 900.0}]}

    assert compare(within, tmp_path / "old.json", 3.0) == []
    assert compare(over, tmp_path / "old.json", 3.0) == [
        "images-small/ingest wall_s 3.1 > 3.0 x 1.0"
    ]
    assert compare(resized, tmp_path / "old.json", 3.0) == []


def test_compare_fails_a_baseline_scenario_the_run_lacks(tmp_path: Path) -> None:
    row = {"dataset": "images-small", "items": 10, "wall_s": 1.0, "peak_rss_mb": 100.0}
    baseline = {
        "results": [{**row, "scenario": "ingest"}, {**row, "scenario": "import"}],
    }
    (tmp_path / "old.json").write_text(json.dumps(baseline))
    report = {
        "datasets": [{"name": "images-small", "items": 10}],
        "results": [{**row, "scenario": "ingest"}],
    }

    missing = ["images-small/import is in the baseline and missing from this run"]
    assert compare(report, tmp_path / "old.json", 3.0) == missing
    assert compare(report, tmp_path / "old.json", 3.0, {"ingest"}) == []
    assert compare({**report, "datasets": []}, tmp_path / "old.json", 3.0) == []
