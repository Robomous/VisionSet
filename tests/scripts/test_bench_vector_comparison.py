"""The comparison benchmark measures what it says, on vectors small enough to run in seconds."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.bench_vector_comparison import (
    check_budgets,
    derive_budgets,
    environment,
    markdown,
    run,
)

COUNT = 40
DIMENSION = 16


def test_a_tiny_run_compares_every_pair_and_leaves_nothing(tmp_path: Path) -> None:
    outcome = run((COUNT,), (COUNT,), DIMENSION, tmp_path, runs=1, cancels=1, queries=1)

    assert [row["shape"] for row in outcome["rows"]] == ["random", "planted"]
    for row in (*outcome["rows"], *outcome["fallback_rows"]):
        assert row["pairs"] == COUNT * (COUNT - 1) // 2
        assert row["checked_against_exact_groups"] is True
    planted = outcome["rows"][1]
    assert planted["largest_group"] == 10 and planted["groups"] >= 1
    assert {"diversity_ms", "cancel_reading_ms", "cancel_comparing_ms"} <= set(planted)
    assert list(tmp_path.iterdir()) == []
    report = {"environment": environment(), "command": "test", **outcome}
    assert f"| {COUNT} | planted |" in markdown(report)


def _report(**row: Any) -> dict[str, Any]:
    measured = {
        "shape": "planted",
        "vectors": 10,
        "pairs": 45,
        "compare_ms": 100.0,
        "cancel_reading_ms": 2.0,
        "peak_rss_mb": 50.0,
        "answer_bytes": 1000,
        **row,
    }
    return {
        "environment": environment(),
        "generated_at": "now",
        "command": "test",
        "measurement": {},
        "rows": [measured],
    }


def test_budgets_are_derived_and_hold_their_own_baseline() -> None:
    budgets = derive_budgets(_report())

    assert budgets["tiers"]["10"]["budget"] == {
        "compare_ms": 300,
        "cancel_reading_ms": 100,
        "peak_rss_mb": 150,
        "answer_bytes": 1100,
    }
    assert check_budgets(_report(), budgets) == ([], [])


def test_a_breach_a_wrong_count_and_a_missing_size_are_each_named() -> None:
    budgets = derive_budgets(_report())

    slow, _ = check_budgets(_report(compare_ms=301.0), budgets)
    assert slow == ["10 vectors compare_ms: 301 is over 300"]
    short, _ = check_budgets(_report(pairs=44), budgets)
    assert short == ["10 vectors/planted: 44 pairs compared"]
    gone, _ = check_budgets(_report(vectors=11, pairs=55), budgets)
    assert gone == ["10 vectors is budgeted and missing from this run"]


def test_another_machine_is_held_to_counts_and_bytes_only() -> None:
    budgets = derive_budgets(_report())
    budgets["reference"]["cpu"] = "another"

    breaches, notes = check_budgets(_report(compare_ms=10_000.0, answer_bytes=1101), budgets)

    assert breaches == ["10 vectors answer_bytes: 1101 is over 1100"]
    assert len(notes) == 1
