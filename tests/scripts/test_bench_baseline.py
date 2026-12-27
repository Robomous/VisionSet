"""The benchmark harness measures what it says, on data it generates.

The default suite runs the `quick` profile's image scenarios, each in its own
child process, and checks the report rather than the speed: every scenario
present, every count right, bounds wide enough that only a broken harness or an
order-of-magnitude regression trips them. `VISIONSET_BENCH=1` adds the
sequence and point-cloud datasets.

Both runs hold the analytics operation counts to the committed budgets, at 12 and at 501
images, so a cost per asset cannot pass as a fixed one. Timings are not held here.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from scripts.bench_baseline import (
    ANALYTICS_OPERATIONS,
    IMAGE_SCENARIOS,
    PROFILES,
    analytics_counts,
    check_budgets,
    compare,
    count_breaches,
    derive_budgets,
    main,
    unmeasured,
)

BUDGETS = Path(__file__).resolve().parents[2] / "scripts" / "analytics_budgets.json"
QUICK = PROFILES["quick"]
QUICK_SCENARIOS = (*IMAGE_SCENARIOS, "analytics-counts")
WALL_BOUND_S = 30.0
RSS_BOUND_MB = 1024.0


def _run(tmp_path: Path, *extra: str) -> dict[str, Any]:
    stem = tmp_path / "report"
    code = main(
        ["--profile", "quick", "--workdir", str(tmp_path / "work"), "--report", str(stem), *extra]
    )
    assert code == 0
    assert stem.with_suffix(".md").read_text().count("| images-small |") == len(QUICK_SCENARIOS)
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


def _counts_as_budgeted(report: dict[str, Any], items: int) -> dict[str, dict[str, Any]]:
    [(size, counts)] = analytics_counts(report).items()
    assert (size, set(counts)) == (items, set(ANALYTICS_OPERATIONS))
    assert count_breaches(report, json.loads(BUDGETS.read_text())) == []
    return counts


def test_the_quick_image_scenarios_run_and_report(tmp_path: Path) -> None:
    report = _run(tmp_path, "--only", "images")

    env = report["environment"]
    assert env["python"] and env["cpu"] and env["logical_cpus"]
    [dataset] = report["datasets"]
    assert dataset["items"] == QUICK.images[0]
    assert dataset["labels"] == 3 * QUICK.images[0]
    rows = {row["scenario"]: row for row in report["results"]}
    assert tuple(rows) == QUICK_SCENARIOS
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
    _counts_as_budgeted(report, QUICK.images[0])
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


def test_analytics_counts_hold_past_a_chunk_and_the_vector_bound(tmp_path: Path) -> None:
    stem = tmp_path / "report"
    code = main(
        ["--profile", "analytics", "--images", "501", "--image-size", "64x48"]
        + ["--scenarios", "import,curate,publish,analytics-counts"]
        + ["--workdir", str(tmp_path / "work"), "--report", str(stem)]
    )
    assert code == 0
    report = json.loads(stem.with_suffix(".json").read_text())

    counts = _counts_as_budgeted(report, 501)
    assert counts["decoded_images"]["decodes"] == 501
    assert counts["compared_vectors"]["status"] == ["unavailable"]
    assert counts["overview"]["requests"] == 10 + 48 + 48


ENVIRONMENT = {"cpu": "Bench 1", "logical_cpus": 8, "os": "Linux 7.0.0", "python": "3.13.12"}
FIXED = {"fixed": 3, "per_asset": 2, "per_500_assets": 1, "per_first_page_asset": 0}
NONE = dict.fromkeys(FIXED, 0)


def _analytics_report(**changed: Any) -> dict[str, Any]:
    values = {"statements": 1005, "decodes": 0, "bytes": 1000, "ms": 100.0, "rss": 100.0} | changed
    timing = {"p50_ms": values["ms"], "p95_ms": values["ms"]}

    def row(scenario: str, details: dict[str, Any]) -> dict[str, Any]:
        rss = values["rss"]
        return {"items": 501, "scenario": scenario, "peak_rss_mb": rss, "details": details}

    counted = {name: values[name] for name in ("statements", "decodes", "bytes")}
    counted["statements"] += 2
    return {
        "environment": ENVIRONMENT | {"commit": "abc", "dirty": False},
        "generated_at": "now",
        "command": "bench",
        "measurement": {},
        "results": [
            row("analytics-counts", {"operations": {"query": counted}}),
            row("analytics-warm", {"query": timing}),
            row("analytics-cold", {"query": timing | {"peak_rss_mb": values["rss"]}}),
            row("analytics-jobs", {"cancel": timing}),
        ],
    }


def _budgets() -> dict[str, Any]:
    forms = {"query": [{"max_assets": None, "statements": FIXED, "decodes": NONE}]}
    return derive_budgets(_analytics_report(), forms)


def test_budgets_are_the_baseline_times_the_stated_headroom() -> None:
    budget = _budgets()["tiers"]["501"]["budget"]

    assert budget["query"]["warm_p95_ms"] == 300
    assert budget["analytics-warm"]["peak_rss_mb"] == 300
    assert budget["query"]["bytes"] == 1100
    small = derive_budgets(_analytics_report(ms=2.5), {})["tiers"]["501"]["budget"]
    assert small["cancel"]["p50_ms"] == 8


@pytest.mark.parametrize(
    ("changed", "breaches"),
    [
        ({}, []),
        ({"statements": 1006}, ["501 images/query statements 1008 > 1007"]),
        (
            {"statements": 1004},
            [
                "501 images/query statements 1006 is below its budget of 1007: "
                "lower the budget to record the improvement"
            ],
        ),
        ({"decodes": 1}, ["501 images/query decodes 1 > 0"]),
        ({"bytes": 1101}, ["501 images/query bytes 1101 > 1100"]),
        ({"rss": 301.0}, ["query peak_rss_mb", "analytics-warm peak_rss_mb", "analytics-jobs"]),
        (
            {"ms": 301.0},
            ["cold_p50", "cold_p95", "warm_p50", "warm_p95", "cancel p50", "cancel p95"],
        ),
    ],
)
def test_a_budget_breach_is_named(changed: dict[str, Any], breaches: list[str]) -> None:
    found, notes = check_budgets(_analytics_report(**changed), _budgets())

    assert notes == []
    assert len(found) == len(breaches), found
    for breach in breaches:
        assert any(breach in one for one in found), found


@pytest.mark.parametrize(
    "other",
    [{"cpu": "Bench 2"}, {"logical_cpus": 4}, {"os": "Darwin 25"}, {"python": "3.12.1"}],
)
def test_another_machine_is_held_to_counts_and_told_its_timings_were_not(
    other: dict[str, Any],
) -> None:
    report = _analytics_report(ms=9000.0, rss=9000.0, decodes=1, bytes=1101)
    report["environment"] |= other

    found, notes = check_budgets(report, _budgets())

    assert found == ["501 images/query decodes 1 > 0", "501 images/query bytes 1101 > 1100"]
    assert "NOT compared" in notes[0]


def test_a_patch_release_is_still_the_reference_machine() -> None:
    report = _analytics_report(ms=9000.0)
    report["environment"] |= {"os": "Linux 7.0.1", "python": "3.13.13"}

    found, notes = check_budgets(report, _budgets())

    assert len(found) == 6
    assert notes == []


def test_what_a_run_did_not_measure_is_a_breach() -> None:
    budgets = _budgets()
    partial = _analytics_report()
    del partial["results"][3]
    uncounted = _analytics_report()
    uncounted["results"][0]["details"]["operations"] = {}

    found, _ = check_budgets(partial, budgets)
    assert "501 images/cancel p50_ms is missing from this run" in found
    assert unmeasured(partial) == ["501 images/analytics-jobs did not run"]
    found, _ = check_budgets(uncounted, budgets)
    assert "501 images/query was not counted" in found
    found, _ = check_budgets({**partial, "results": []}, budgets)
    assert found == ["501 images is budgeted and missing from this run"]
    found, _ = check_budgets(_analytics_report(), {**budgets, "tiers": {}})
    assert found == ["the budgets file holds no tier: record one with --write-budgets"]
