"""Every action the wire declares can actually be performed, on every surface.

## The gap this closes

`kernel/domain/capabilities.py` answers *what may be asked of this resource*, and
`tests/kernel/test_capabilities.py` proves that answer against the services over
the whole state square. Both drive Python, so neither can see whether anything
**outside** the SDK reaches the method a declaration promises — and under the
`ui-capabilities` contract a conforming client renders what the wire declares, so
an action nothing can perform obliges every client to offer a control that cannot
work.

That is not hypothetical: `edit_membership` was once declared on every draft with
no route to call, and `BatchAction.DELETE` was *withdrawn* rather than routed on
the explicit condition that the member returns in the same change as its
surfaces. This file is the measurement that makes such a condition checkable
rather than remembered.

## Computed, not asserted

The claim is **declared == reachable**, and the enumeration is what makes it one
rather than a list somebody kept up to date. `ACTIONS` is keyed by every member of
`BatchAction`, `JobAction` and `AssetAction` and checked for exact coverage of the
enums, so a new member with no operation fails here before it can reach a client.
Each entry names the REST operation that performs it, resolved against the generated
OpenAPI document by method, path and `operationId`.

The CLI and MCP columns are **not** a second table. They are read from the surface
coverage table (`tests/surfaces/_coverage.py`), which `test_surface_coverage.py`
already holds equal to the live Typer tree and MCP registry. An action must be
`Offered` there, or absent for a recorded reason (`Intended` with a documented limit,
or `Tracked` by an open issue); the exact sets of absences are pinned below, so a
sibling change that adds a command or tool has to update this file in the same
change, and nothing is silently absent.

## Where the correspondence is not one to one, and why that is fine

`AssetAction` folds six names (`skip`, `restore`, `confirm`, `submit_for_review`,
`accept`, `return_to_annotator`) onto one progress route, command and tool, which take
the target progress as an argument. Reaching that operation is reaching all six; whether
each *move* is legal is the kernel matrix's question, proven in
`tests/kernel/test_capabilities.py`. `JobAction.START` has **no** MCP tool, deliberately:
a job auto-starts on the first write, which `mcp.md` states. `BatchAction.DELETE` is
destructive, so its MCP tool exists only under `--allow-destructive`, which still counts
as reachable: absent-by-configuration is not absent.
"""

from __future__ import annotations

from enum import Enum
from typing import Final

from tests.surfaces import _coverage_check as coverage
from tests.surfaces._coverage import OPERATIONS, Intended, Offered, Tracked

from visionset.kernel.domain import AssetAction, BatchAction, JobAction
from visionset.server.main import create_app

#: Where each declared action is performed over REST: ``(operationId, method, path)``.
#:
#: The path is the route template as FastAPI holds it, so a moved path fails here
#: rather than being silently accepted — which is the point, since a client reading
#: `allowed_actions` has to know where to send the call. Two batch actions share
#: ``edit_membership``: adding and removing membership are one capability with two
#: directions; the tuple names the *removal* because that is the half the browser calls,
#: and the addition is asserted beside it below.
ACTIONS: Final[dict[Enum, tuple[str, str, str]]] = {
    BatchAction.APPROVE: ("approve_batch", "POST", "/batches/{batch_id}/approve"),
    BatchAction.START: ("start_batch", "POST", "/batches/{batch_id}/start"),
    BatchAction.COMPLETE: ("complete_batch", "POST", "/batches/{batch_id}/complete"),
    BatchAction.REPIN: ("repin_batch", "POST", "/batches/{batch_id}/repin"),
    BatchAction.PROMOTE: ("promote_batch", "POST", "/batches/{batch_id}/promote"),
    BatchAction.CREATE_CORRECTION: (
        "create_correction_batch",
        "POST",
        "/batches/{batch_id}/corrections",
    ),
    BatchAction.PRE_LABEL: ("pre_label_batch", "POST", "/batches/{batch_id}/pre-label"),
    BatchAction.EDIT_MEMBERSHIP: ("remove_batch_assets", "DELETE", "/batches/{batch_id}/assets"),
    BatchAction.RENAME: ("rename_batch", "PATCH", "/batches/{batch_id}"),
    BatchAction.DELETE: ("delete_batch", "DELETE", "/batches/{batch_id}"),
    JobAction.START: ("start_job", "POST", "/jobs/{job_id}/start"),
    JobAction.PRE_LABEL: ("pre_label_job", "POST", "/jobs/{job_id}/pre-label"),
    JobAction.COMPLETE: ("complete_job", "POST", "/jobs/{job_id}/complete"),
    AssetAction.ANNOTATE: ("add_annotations", "POST", "/jobs/{job_id}/annotations"),
    AssetAction.OBSERVE: (
        "observe_track",
        "POST",
        "/jobs/{job_id}/tracks/{track_id}/observations",
    ),
    **{
        move: ("set_asset_progress", "PUT", "/jobs/{job_id}/assets/{asset_id}/progress")
        for move in (
            AssetAction.SKIP,
            AssetAction.RESTORE,
            AssetAction.CONFIRM,
            AssetAction.SUBMIT_FOR_REVIEW,
            AssetAction.ACCEPT,
            AssetAction.RETURN_TO_ANNOTATOR,
        )
    },
}

#: The actions a surface does not offer today, each recorded in the coverage table with a
#: reason. Adding the command or tool empties its entry and must be done in the same change.
NO_CLI: Final[set[Enum]] = set()
NO_MCP: Final = {JobAction.START}


def _label(action: Enum) -> str:
    return f"{type(action).__name__}.{action.name}"


def _served() -> dict[str, tuple[str, str]]:
    """``operationId -> (METHOD, path)`` for everything the application publishes.

    Read off the generated OpenAPI document rather than by walking ``app.routes``: an
    included router is not flattened into ``APIRoute`` objects, so the attribute walk
    sees only the app's own four. The document is also the better subject — "reachable"
    for a client means *in the contract it was handed*, which is what `openapi.json` and
    the generated TypeScript client are both built from.
    """
    return {
        operation["operationId"]: (method.upper(), path)
        for path, methods in create_app().openapi()["paths"].items()
        for method, operation in methods.items()
    }


def test_every_declared_action_is_named_here() -> None:
    """The enumeration covers the enums, so a new member cannot skip this file."""
    assert set(ACTIONS) == set(BatchAction) | set(JobAction) | set(AssetAction)


def test_every_declared_action_has_a_route() -> None:
    served = _served()
    missing = {
        _label(action): (method, path)
        for action, (operation_id, method, path) in ACTIONS.items()
        if served.get(operation_id) != (method, path)
    }
    assert missing == {}


def test_every_declared_action_has_a_coverage_row() -> None:
    assert {op for op, _, _ in ACTIONS.values()} <= set(OPERATIONS)


def test_every_offered_command_and_tool_exists() -> None:
    live = coverage.live()
    missing = {}
    for action, (operation_id, _, _) in ACTIONS.items():
        row = OPERATIONS[operation_id]
        for surface, offered in (("cli", live.cli), ("mcp", live.mcp)):
            stance = row.cli if surface == "cli" else row.mcp
            if isinstance(stance, Offered) and stance.name not in offered:
                missing[(_label(action), surface)] = stance.name
    assert missing == {}


def _absent(surface: str) -> set[Enum]:
    return {
        action
        for action, (operation_id, _, _) in ACTIONS.items()
        if not isinstance(
            OPERATIONS[operation_id].cli if surface == "cli" else OPERATIONS[operation_id].mcp,
            Offered,
        )
    }


def test_the_cli_offers_every_action_but_the_recorded_ones() -> None:
    assert _absent("cli") == NO_CLI


def test_mcp_offers_every_action_but_the_recorded_one() -> None:
    assert _absent("mcp") == NO_MCP


def test_every_absence_has_a_recorded_reason() -> None:
    """Absent is either a documented limit or an issue; never merely not-applicable."""
    unrecorded = []
    for action, (operation_id, _, _) in ACTIONS.items():
        for stance in (OPERATIONS[operation_id].cli, OPERATIONS[operation_id].mcp):
            if not isinstance(stance, (Offered, Intended, Tracked)):
                unrecorded.append(_label(action))
    assert unrecorded == []


def test_membership_editing_reaches_both_of_its_directions() -> None:
    """The one action whose surface is a pair, so the tuple above cannot say it all."""
    assert _served()["add_batch_assets"] == ("POST", "/batches/{batch_id}/assets")
    assert isinstance(OPERATIONS["add_batch_assets"].mcp, Offered)
