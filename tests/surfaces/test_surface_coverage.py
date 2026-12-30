"""Every public operation is accounted for on every surface, and parity is not overstated.

`_coverage.py` holds one row per operation; `_coverage_check.py` compares the rows with the
live OpenAPI document, Typer command tree and MCP registry. A new REST route, command or
tool with no row, a row whose target vanished, a documented limit whose sentence left the
docs, and an operation called verified that no scenario runs on one of its surfaces all
fail here.
"""

from __future__ import annotations

from pathlib import Path

from tests.surfaces import _coverage_check as check
from tests.surfaces._coverage import I_PARITY, OPERATIONS, Pending
from tests.surfaces._drivers import DRIVERS
from tests.surfaces._scenario import ALL
from tests.surfaces.families import analytics
from tests.surfaces.test_cross_surface_parity import SCENARIOS

DOCS = Path(__file__).resolve().parents[2] / "docs" / "content"


def read_doc(doc: str) -> str:
    return (DOCS / doc).read_text(encoding="utf-8")


def scenario_runs() -> check.ScenarioRuns:
    runs: dict[str, set[str]] = {}
    for scenario in SCENARIOS:
        runs.setdefault(scenario.verb, set()).update(scenario.surfaces)
    return check.ScenarioRuns({verb: frozenset(s) for verb, s in runs.items()})


def test_the_declared_coverage_matches_the_live_surfaces() -> None:
    assert check.violations(check.live(), scenario_runs(), read_doc=read_doc) == []


def test_a_driver_implements_a_verb_exactly_where_a_scenario_runs_it() -> None:
    runs = scenario_runs().surfaces
    for verb, surfaces in runs.items():
        for surface in ALL:
            assert hasattr(DRIVERS[surface], verb) is (surface in surfaces), (verb, surface)


def test_no_analytics_scenario_skips_a_surface_that_offers_its_operation() -> None:
    assert check.scenario_gaps(analytics.SCENARIOS) == []


def test_every_row_is_reachable_from_a_surface_that_exists() -> None:
    found = check.live()
    rest_rows = {key for key, op in OPERATIONS.items() if op.rest is None}
    assert rest_rows == found.rest


def test_no_row_is_left_pending_on_the_behavioral_parity_issue() -> None:
    owed = sorted(
        key
        for key, op in OPERATIONS.items()
        if isinstance(op.parity, Pending) and op.parity.issue == I_PARITY
    )
    assert owed == []
