"""The coverage gate objects to each way the surfaces and their declarations can drift.

Each test feeds `violations` a small synthetic mutation of the live surfaces or of the
declared rows, so none builds a second application. A gate that cannot fail proves nothing.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.surfaces import _coverage_check as check
from tests.surfaces._coverage import LIMITS, OPERATIONS, Limit, Offered, Pending, Verified
from tests.surfaces.test_surface_coverage import read_doc, scenario_runs


@pytest.fixture(scope="module")
def live() -> check.Live:
    return check.live()


def _found(live: check.Live, **changes: frozenset[str]) -> list[str]:
    return check.violations(replace(live, **changes), scenario_runs(), read_doc=read_doc)


def test_the_unmutated_surfaces_are_clean(live: check.Live) -> None:
    assert _found(live) == []


def test_a_new_undeclared_rest_operation_fails(live: check.Live) -> None:
    out = _found(live, rest=live.rest | {"archive_project"})
    assert out == ["undeclared REST operation: archive_project"]


def test_a_removed_rest_operation_leaves_a_stale_row(live: check.Live) -> None:
    out = _found(live, rest=live.rest - {"get_project"})
    assert "stale row get_project: no such REST operation any more" in out


def test_a_removed_cli_command_fails(live: check.Live) -> None:
    out = _found(live, cli=live.cli - {"batch approve"})
    assert "approve_batch: cli offers no 'batch approve' any more" in out


def test_a_renamed_cli_command_fails_twice(live: check.Live) -> None:
    out = _found(live, cli=(live.cli - {"batch approve"}) | {"batch accept"})
    assert "approve_batch: cli offers no 'batch approve' any more" in out
    assert "unclassified cli entry: 'batch accept' belongs to no operation" in out


def test_a_removed_mcp_tool_fails(live: check.Live) -> None:
    out = _found(live, mcp=live.mcp - {"approve_batch"})
    assert "approve_batch: mcp offers no 'approve_batch' any more" in out


def test_a_renamed_mcp_tool_fails_twice(live: check.Live) -> None:
    out = _found(live, mcp=(live.mcp - {"approve_batch"}) | {"accept_batch"})
    assert "approve_batch: mcp offers no 'approve_batch' any more" in out
    assert "unclassified mcp entry: 'accept_batch' belongs to no operation" in out


def test_a_new_tool_for_a_declared_gap_is_not_silently_absorbed(live: check.Live) -> None:
    out = _found(live, mcp=live.mcp | {"remove_dataset_asset"})
    assert "unclassified mcp entry: 'remove_dataset_asset' belongs to no operation" in out


def test_a_gap_whose_documented_sentence_disappears_fails(live: check.Live) -> None:
    out = check.violations(live, scenario_runs(), read_doc=lambda _doc: "")
    assert len(out) == len(LIMITS)
    assert all("no longer states limit" in line for line in out)


def test_a_gap_with_no_reason_fails(live: check.Live) -> None:
    blank = {**LIMITS, "curation": Limit("surfaces.md", LIMITS["curation"].sentence, " ")}
    out = check.violations(live, scenario_runs(), limits=blank, read_doc=read_doc)
    assert out == ["limit 'curation' has no reason"]


def test_a_limit_no_row_uses_is_stale(live: check.Live) -> None:
    extra = {**LIMITS, "orphan": Limit("surfaces.md", "Intended limits", "unused")}
    out = check.violations(live, scenario_runs(), limits=extra, read_doc=read_doc)
    assert out == ["limit 'orphan' is declared but no row uses it"]


def test_a_row_naming_an_unknown_limit_fails(live: check.Live) -> None:
    missing = {k: v for k, v in LIMITS.items() if k != "curation"}
    out = check.violations(live, scenario_runs(), limits=missing, read_doc=read_doc)
    assert "remove_dataset_asset: unknown limit 'curation' on cli" in out


def test_verified_on_a_surface_no_scenario_runs_fails(live: check.Live) -> None:
    runs = dict(scenario_runs().surfaces)
    runs["batch_create"] = frozenset({"sdk", "rest"})
    out = check.violations(live, check.ScenarioRuns(runs), read_doc=read_doc)
    assert out == ["create_batch: declared verified but no scenario runs it on mcp"]


def test_calling_an_unscenarioed_operation_verified_fails(live: check.Live) -> None:
    rows = {**OPERATIONS, "list_projects": replace(OPERATIONS["list_projects"])}
    rows["list_projects"] = replace(rows["list_projects"], parity=Verified(("ghost",)))
    out = check.violations(live, scenario_runs(), operations=rows, read_doc=read_doc)
    assert "list_projects: verified by 'ghost', which no scenario runs" in out


def test_an_offered_operation_with_no_parity_declaration_fails(live: check.Live) -> None:
    rows = {**OPERATIONS, "list_projects": replace(OPERATIONS["list_projects"], parity=None)}
    out = check.violations(live, scenario_runs(), operations=rows, read_doc=read_doc)
    assert "list_projects: offered on ['cli', 'mcp', 'rest'] with no parity declaration" in out


def test_a_parity_declaration_on_a_single_surface_fails(live: check.Live) -> None:
    rows = {**OPERATIONS, "health": replace(OPERATIONS["health"], parity=Pending(1))}
    out = check.violations(live, scenario_runs(), operations=rows, read_doc=read_doc)
    assert "health: one surface offers it, so there is nothing to compare" in out


def test_a_scenario_that_verifies_nothing_fails(live: check.Live) -> None:
    runs = {**scenario_runs().surfaces, "orphan_verb": frozenset({"rest"})}
    out = check.violations(live, check.ScenarioRuns(runs), read_doc=read_doc)
    assert "scenario verb 'orphan_verb' verifies no operation" in out


def test_a_scenario_on_a_surface_declared_not_offered_fails(live: check.Live) -> None:
    runs = dict(scenario_runs().surfaces)
    runs["batch_create"] = frozenset({"sdk", "rest", "mcp", "cli"})
    out = check.violations(live, check.ScenarioRuns(runs), read_doc=read_doc)
    assert "create_batch: a scenario runs it on cli, which the row says is not offered" in out


def test_an_offered_name_is_checked_against_the_live_surface(live: check.Live) -> None:
    rows = {
        **OPERATIONS,
        "list_projects": replace(OPERATIONS["list_projects"], cli=Offered("nope")),
    }
    out = check.violations(live, scenario_runs(), operations=rows, read_doc=read_doc)
    assert "list_projects: cli offers no 'nope' any more" in out
