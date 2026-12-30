"""The coverage gate objects to each way the surfaces and their declarations can drift.

Each test feeds `violations` a small synthetic mutation of the live surfaces or of the
declared rows, so none builds a second application. A gate that cannot fail proves nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import pytest
from tests.surfaces import _coverage_check as check
from tests.surfaces._coverage import (
    EDITOR_SEQUENCE,
    LIMITS,
    OPERATIONS,
    SEQUENCE_OPERATIONS,
    SEQUENCE_SDK_ONLY,
    Intended,
    Limit,
    NotApplicable,
    Offered,
    Operation,
    Pending,
    Stance,
    Tracked,
    Verified,
)
from tests.surfaces._editor_fixture import route_of
from tests.surfaces._sdk_coverage import SDK_BINDINGS, Binding, Implements, Role, SdkOnly
from tests.surfaces.families import analytics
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
    assert "remove_dataset_asset: unknown limit 'curation' on mcp" in out


def test_verified_on_a_surface_no_scenario_runs_fails(live: check.Live) -> None:
    runs = dict(scenario_runs().surfaces)
    runs["batch_create"] = frozenset({"sdk", "rest", "cli"})
    out = check.violations(live, check.ScenarioRuns(runs), read_doc=read_doc)
    assert out == ["create_batch: declared verified but no scenario runs it on mcp"]


def test_an_analytics_scenario_that_skips_a_surface_fails() -> None:
    (one, *_) = [s for s in analytics.SCENARIOS if s.name == "analytics-class-counts"]
    assert check.scenario_gaps([one]) == []
    assert check.scenario_gaps([replace(one, surfaces=("sdk", "rest", "cli"))]) == [
        "scenario 'analytics-class-counts' skips mcp, which offers its operation"
    ]


def test_an_analytics_difference_naming_an_unknown_limit_fails(live: check.Live) -> None:
    missing = {k: v for k, v in LIMITS.items() if k != "analytics-judged-by-the-sdk"}
    out = check.violations(live, scenario_runs(), limits=missing, read_doc=read_doc)
    assert out == ["analytics: unknown limit 'analytics-judged-by-the-sdk'"]


def test_calling_an_unscenarioed_operation_verified_fails(live: check.Live) -> None:
    rows = {**OPERATIONS, "list_projects": replace(OPERATIONS["list_projects"])}
    rows["list_projects"] = replace(rows["list_projects"], parity=Verified(("ghost",)))
    out = check.violations(live, scenario_runs(), operations=rows, read_doc=read_doc)
    assert "list_projects: verified by 'ghost', which no scenario runs" in out


def test_an_offered_operation_with_no_parity_declaration_fails(live: check.Live) -> None:
    rows = {**OPERATIONS, "list_projects": replace(OPERATIONS["list_projects"], parity=None)}
    out = check.violations(live, scenario_runs(), operations=rows, read_doc=read_doc)
    assert (
        "list_projects: offered on ['cli', 'mcp', 'rest', 'sdk'] with no parity declaration" in out
    )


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
    runs["job_assign"] = frozenset({"sdk", "rest", "cli", "mcp"})
    out = check.violations(live, check.ScenarioRuns(runs), read_doc=read_doc)
    assert "assign_job: a scenario runs it on mcp, which the row says is not offered" in out


def test_an_offered_name_is_checked_against_the_live_surface(live: check.Live) -> None:
    rows = {
        **OPERATIONS,
        "list_projects": replace(OPERATIONS["list_projects"], cli=Offered("nope")),
    }
    out = check.violations(live, scenario_runs(), operations=rows, read_doc=read_doc)
    assert "list_projects: cli offers no 'nope' any more" in out


def _without(service: str, member: str) -> dict[str, dict[str, Binding]]:
    return {
        name: {m: b for m, b in members.items() if (name, m) != (service, member)}
        for name, members in SDK_BINDINGS.items()
    }


def _with(service: str, member: str, binding: Binding) -> dict[str, dict[str, Binding]]:
    return {
        name: {**members, **({member: binding} if name == service else {})}
        for name, members in SDK_BINDINGS.items()
    }


def test_a_new_public_sdk_method_with_no_classification_fails(live: check.Live) -> None:
    out = _found(live, sdk=live.sdk | {"ReleaseService.reconcile"})
    assert out == ["unclassified sdk member: ReleaseService.reconcile"]


def test_a_removed_sdk_method_leaves_a_stale_binding(live: check.Live) -> None:
    out = _found(live, sdk=live.sdk - {"BatchService.approve"})
    assert out == ["stale sdk binding BatchService.approve: no such public method any more"]


def test_a_renamed_sdk_method_fails_twice(live: check.Live) -> None:
    out = _found(live, sdk=(live.sdk - {"BatchService.approve"}) | {"BatchService.accept"})
    assert "stale sdk binding BatchService.approve: no such public method any more" in out
    assert "unclassified sdk member: BatchService.accept" in out


def test_a_new_sdk_service_fails_for_every_method(live: check.Live) -> None:
    out = _found(live, sdk=live.sdk | {"ArchiveService.run", "ArchiveService.stop"})
    assert out == [
        "unclassified sdk member: ArchiveService.run",
        "unclassified sdk member: ArchiveService.stop",
    ]


def test_a_binding_to_an_unknown_operation_is_stale(live: check.Live) -> None:
    bindings = _with("BatchService", "approve", Implements(("approve_everything",)))
    out = check.violations(live, scenario_runs(), read_doc=read_doc, bindings=bindings)
    assert "sdk BatchService.approve implements unknown operation 'approve_everything'" in out
    assert "approve_batch: no SDK member implements it and the row states no SDK stance" in out


def test_an_sdk_only_operation_cannot_be_silently_dropped(live: check.Live) -> None:
    bindings = _without("ReleaseService", "member_asset_ids")
    out = check.violations(live, scenario_runs(), read_doc=read_doc, bindings=bindings)
    assert out == ["unclassified sdk member: ReleaseService.member_asset_ids"]


def test_an_sdk_only_operation_needs_a_reason(live: check.Live) -> None:
    bindings = _with("ReleaseService", "member_asset_ids", SdkOnly(" "))
    out = check.violations(live, scenario_runs(), read_doc=read_doc, bindings=bindings)
    assert out == ["sdk ReleaseService.member_asset_ids is SDK-only with no reason"]


def test_a_helper_is_not_an_operation_so_it_cannot_satisfy_a_row(live: check.Live) -> None:
    bindings = _with("BatchService", "approve", Role("lookup"))
    out = check.violations(live, scenario_runs(), read_doc=read_doc, bindings=bindings)
    assert out == [
        "approve_batch: no SDK member implements it and the row states no SDK stance",
        "approve_batch: a scenario runs it on sdk, which the row says is not offered",
    ]


def test_an_sdk_stance_on_a_row_the_sdk_implements_fails(live: check.Live) -> None:
    from tests.surfaces._coverage import NotApplicable

    row = replace(OPERATIONS["approve_batch"], sdk=NotApplicable("claimed absent"))
    out = check.violations(
        live, scenario_runs(), operations={**OPERATIONS, "approve_batch": row}, read_doc=read_doc
    )
    assert out == [
        "approve_batch: bound to ('BatchService.approve',) yet its row states an SDK stance"
    ]


def test_a_new_generated_model_or_value_class_must_be_declared(live: check.Live) -> None:
    out = _found(live, sdk_data=live.sdk_data | {"NewResult"})
    assert out == ["unclassified sdk data class: NewResult"]


def test_a_vanished_data_class_is_stale(live: check.Live) -> None:
    out = _found(live, sdk_data=live.sdk_data - {"FinishedBatch"})
    assert out == ["stale sdk data class FinishedBatch: no such class"]


def test_verified_without_an_sdk_scenario_fails(live: check.Live) -> None:
    runs = dict(scenario_runs().surfaces)
    runs["batch_create"] = frozenset({"rest", "cli", "mcp"})
    out = check.violations(live, check.ScenarioRuns(runs), read_doc=read_doc)
    assert out == ["create_batch: declared verified but no scenario runs it on sdk"]


def test_a_destructive_tool_registered_by_default_fails(live: check.Live) -> None:
    out = _found(live, mcp_destructive=live.mcp_destructive - {"delete_project"})
    assert out == [
        "mcp tool 'delete_project' is declared destructive-only but is not registered that way"
    ]


def test_a_tool_that_became_destructive_only_must_be_declared(live: check.Live) -> None:
    out = _found(live, mcp_destructive=live.mcp_destructive | {"approve_batch"})
    assert out == ["mcp tool 'approve_batch' is registered destructive-only but is not declared so"]


def test_a_destructive_tool_missing_from_the_registry_fails(live: check.Live) -> None:
    out = _found(
        live,
        mcp=live.mcp - {"delete_batch"},
        mcp_destructive=live.mcp_destructive | {"ghost"},
    )
    assert "mcp destructive tool 'ghost' is not a registered tool" in out


def _sequence(
    live: check.Live,
    *,
    runs: check.ScenarioRuns | None = None,
    operations: Mapping[str, Operation] = OPERATIONS,
    keys: tuple[str, ...] = SEQUENCE_OPERATIONS,
    sdk_only: Mapping[str, str] = SEQUENCE_SDK_ONLY,
) -> list[str]:
    return check.sequence_violations(
        live, runs or scenario_runs(), operations, check.sdk_members(), keys, sdk_only
    )


def test_every_sequence_entry_on_every_surface_is_found(live: check.Live) -> None:
    surfaces = {surface for surface, _ in live.sequence}
    assert surfaces == {"sdk", "rest", "cli", "mcp"}
    assert _sequence(live) == []


def test_a_sequence_operation_left_pending_fails(live: check.Live) -> None:
    rows = {
        **OPERATIONS,
        "get_sequence_run": replace(OPERATIONS["get_sequence_run"], parity=Pending(1)),
    }
    out = check.violations(live, scenario_runs(), operations=rows, read_doc=read_doc)
    assert out == [
        f"sequence operation get_sequence_run: offered on {surface} with no scenario running it"
        for surface in ("cli", "mcp", "rest", "sdk")
    ] + ["scenario verb 'sequence_run' verifies no operation"]


def test_a_sequence_operation_one_surface_offers_still_needs_its_scenario(
    live: check.Live,
) -> None:
    row = replace(
        OPERATIONS["cancel_sequence_run"],
        parity=None,
        cli=NotApplicable("narrowed for the test"),
        rest=NotApplicable("narrowed for the test"),
    )
    out = _sequence(live, operations={**OPERATIONS, "cancel_sequence_run": row})
    assert "sequence operation cancel_sequence_run: offered on sdk with no scenario running it" in (
        out
    )


def test_a_tracked_gap_is_not_a_reason_for_a_sequence_operation(live: check.Live) -> None:
    row = replace(OPERATIONS["cancel_sequence_run"], mcp=Tracked(1))
    out = _sequence(live, operations={**OPERATIONS, "cancel_sequence_run": row})
    assert out == [
        "sequence operation cancel_sequence_run: mcp states neither a scenario nor a named reason"
    ]


def test_a_sequence_surface_with_no_scenario_fails(live: check.Live) -> None:
    runs = {**scenario_runs().surfaces, "sequence_cancel": frozenset({"rest", "cli"})}
    out = _sequence(live, runs=check.ScenarioRuns(runs))
    assert out == [
        "sequence operation cancel_sequence_run: offered on sdk with no scenario running it"
    ]


def test_a_new_sequence_entry_must_join_a_sequence_operation(live: check.Live) -> None:
    added = {
        ("cli", "sequence merge"),
        ("mcp", "merge_sequence"),
        ("sdk", "SequenceLabeling.merge"),
    }
    out = _sequence(replace(live, sequence=live.sequence | added))
    assert out == [
        "sequence entry cli 'sequence merge' belongs to no sequence operation",
        "sequence entry mcp 'merge_sequence' belongs to no sequence operation",
        "sequence entry sdk 'SequenceLabeling.merge' belongs to no sequence operation",
    ]


def test_a_sequence_entry_absorbed_by_another_row_still_fails(live: check.Live) -> None:
    keys = tuple(k for k in SEQUENCE_OPERATIONS if k != "get_sequence_run")
    out = _sequence(live, keys=keys)
    assert out == [
        "sequence entry cli 'sequence show' belongs to no sequence operation",
        "sequence entry mcp 'get_sequence_run' belongs to no sequence operation",
        "sequence entry rest 'get_sequence_run' belongs to no sequence operation",
        "sequence entry sdk 'SequenceLabeling.run' belongs to no sequence operation",
    ]


def test_a_vanished_sequence_sdk_member_is_stale(live: check.Live) -> None:
    gone = {("sdk", "SequenceLabeling.cancel"), ("sdk", "SequenceLabeling.check_refresh")}
    out = _sequence(replace(live, sequence=live.sequence - gone))
    assert out == [
        "sequence operation cancel_sequence_run: sdk offers no 'SequenceLabeling.cancel' any more",
        "sequence sdk-only SequenceLabeling.check_refresh: no such public method any more",
    ]


def test_a_sequence_sdk_only_member_needs_a_reason(live: check.Live) -> None:
    out = _sequence(live, sdk_only={**SEQUENCE_SDK_ONLY, "SequenceLabeling.check": " "})
    assert out == ["sequence sdk-only SequenceLabeling.check states no reason"]


REVIEW = ("POST", "/jobs/{job_id}/sequence-proposals/review")
RUN = ("GET", "/jobs/{job_id}/sequence-proposals/{run_id}")
CANCEL = ("POST", "/background-jobs/{job_id}/cancel")


def _editor(
    live: check.Live,
    *,
    rows: Mapping[str, Stance] = EDITOR_SEQUENCE,
    operations: Mapping[str, Operation] = OPERATIONS,
) -> list[str]:
    return check.editor_sequence_violations(
        live, operations, check.sdk_members(), SEQUENCE_OPERATIONS, rows, LIMITS
    )


def test_the_editor_sends_and_replays_every_sequence_operation(live: check.Live) -> None:
    assert {(method, path) for _, method, path in live.editor} >= {REVIEW, RUN, CANCEL}
    assert _editor(live) == []


def test_an_editor_hook_that_stops_sending_its_route_fails(live: check.Live) -> None:
    out = _editor(replace(live, editor=live.editor - {("useSequenceReview", *REVIEW)}))
    assert out == [
        "editor sequence operation review_sequence_proposals: hook 'useSequenceReview' does not"
        " send POST /jobs/{job_id}/sequence-proposals/review"
    ]


def test_an_editor_route_no_recorded_exchange_replays_fails(live: check.Live) -> None:
    out = _editor(replace(live, editor_replayed=live.editor_replayed - {CANCEL}))
    assert out == [
        "editor sequence operation cancel_sequence_run: no recorded exchange replays"
        " POST /background-jobs/{job_id}/cancel"
    ]


@pytest.mark.parametrize("gap", [None, Tracked(1)], ids=["absent", "tracked"])
def test_an_editor_row_states_a_hook_or_a_reason(live: check.Live, gap: Tracked | None) -> None:
    rows = {k: v for k, v in EDITOR_SEQUENCE.items() if k != "get_sequence_run"}
    if gap is not None:
        rows["get_sequence_run"] = gap
    assert _editor(live, rows=rows) == [
        "editor sequence operation get_sequence_run: the editor states neither a hook nor a"
        " named reason",
        "editor hook 'useSequenceRun' sends GET /jobs/{job_id}/sequence-proposals/{run_id},"
        " which no sequence row names it for",
    ]


def test_an_editor_limit_must_be_a_known_one(live: check.Live) -> None:
    rows = {**EDITOR_SEQUENCE, "get_sequence_run": Intended("no-such-limit")}
    assert _editor(live, rows=rows)[0] == (
        "editor sequence operation get_sequence_run: unknown limit 'no-such-limit'"
    )


def test_the_editor_cannot_offer_what_rest_does_not(live: check.Live) -> None:
    row = replace(OPERATIONS["cancel_sequence_run"], rest=NotApplicable("narrowed for the test"))
    out = _editor(live, operations={**OPERATIONS, "cancel_sequence_run": row})
    assert out == [
        "editor sequence operation cancel_sequence_run: the editor offers what REST does not"
    ]


def test_a_new_editor_hook_sending_a_sequence_route_must_be_named(live: check.Live) -> None:
    added = {("useRepropagate", "POST", "/jobs/{job_id}/sequence-proposals")}
    assert _editor(replace(live, editor=live.editor | added)) == [
        "editor hook 'useRepropagate' sends POST /jobs/{job_id}/sequence-proposals, which no"
        " sequence row names it for"
    ]


def test_the_editor_scan_reads_calls_and_const_hooks_and_ignores_comments(
    tmp_path: Path,
) -> None:
    source = tmp_path / "hooks.ts"
    source.write_text(
        "export const useArrow = () => client.PUT(`/c`);\n"
        "export function useFn() {\n"
        '  // client.POST("/a")\n'
        '  /* client.GET("/b") */\n'
        '  return client.GET("/d");\n'
        "}\n",
        encoding="utf-8",
    )
    assert check.live_editor((str(source),)) == {
        ("useArrow", "PUT", "/c"),
        ("useFn", "GET", "/d"),
    }


def test_a_recorded_path_resolves_to_its_most_literal_route() -> None:
    routes = [RUN, REVIEW, ("GET", "/jobs/{job_id}/sequence-proposals/review")]
    assert route_of("POST", "/jobs/<job-b>/sequence-proposals/review", routes) == REVIEW
    assert route_of("GET", "/jobs/<job-b>/sequence-proposals/<run>", routes) == RUN
    assert route_of("GET", "/jobs/<job-b>/sequence-proposals/review", routes) == (
        "GET",
        "/jobs/{job_id}/sequence-proposals/review",
    )
    assert route_of("DELETE", "/jobs/<job-b>/sequence-proposals/<run>", routes) is None
