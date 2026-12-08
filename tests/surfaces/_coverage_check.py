"""Compare the declared surface coverage with what the surfaces actually offer.

`violations` is a pure function of its inputs so the enforcement tests can feed it a
mutated world (a new route, a renamed command, a stale row) and watch it object, without
building a second application.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import typer.main
from tests.surfaces._coverage import (
    LIMITS,
    OPERATIONS,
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

DOCS = Path(__file__).resolve().parents[2] / "docs" / "content"
SURFACES = ("rest", "cli", "mcp")


@dataclass(frozen=True)
class Live:
    """What the running code offers right now."""

    rest: frozenset[str]
    cli: frozenset[str]
    mcp: frozenset[str]


@dataclass(frozen=True)
class ScenarioRuns:
    """verb -> the surfaces some scenario runs it on (the SDK is not a compared surface)."""

    surfaces: Mapping[str, frozenset[str]]


def live_rest() -> frozenset[str]:
    from visionset.server.main import create_app

    return frozenset(
        operation["operationId"]
        for methods in create_app().openapi()["paths"].values()
        for operation in methods.values()
    )


def live_cli() -> frozenset[str]:
    from visionset.cli.main import app

    found: set[str] = set()

    def walk(command: Any, path: tuple[str, ...]) -> None:
        children = getattr(command, "commands", None)
        if not children:
            found.add(" ".join(path))
            return
        for name, child in children.items():
            walk(child, (*path, name))

    for name, child in typer.main.get_command(app).commands.items():  # type: ignore[attr-defined]
        walk(child, (name,))
    return frozenset(found)


def live_mcp() -> frozenset[str]:
    from visionset.mcp.main import DESTRUCTIVE_TOOLS, TOOLS

    return frozenset(tool.__name__ for tool, _ in TOOLS + DESTRUCTIVE_TOOLS)


def live() -> Live:
    return Live(live_rest(), live_cli(), live_mcp())


def _read_doc(doc: str) -> str:
    return (DOCS / doc).read_text(encoding="utf-8")


def stance(key: str, operation: Operation, surface: str) -> Stance:
    if surface == "rest":
        return operation.rest if operation.rest is not None else Offered(key)
    return operation.cli if surface == "cli" else operation.mcp


def offered_on(key: str, operation: Operation) -> set[str]:
    return {s for s in SURFACES if isinstance(stance(key, operation, s), Offered)}


def violations(
    found: Live,
    runs: ScenarioRuns,
    operations: Mapping[str, Operation] = OPERATIONS,
    limits: Mapping[str, Limit] = LIMITS,
    read_doc: Callable[[str], str] = _read_doc,
) -> list[str]:
    out: list[str] = []
    out += [f"undeclared REST operation: {op}" for op in sorted(found.rest - operations.keys())]

    claimed = {"cli": set[str](), "mcp": set[str]()}
    used_limits: set[str] = set()
    live_by_surface = {"rest": found.rest, "cli": found.cli, "mcp": found.mcp}

    for key, operation in sorted(operations.items()):
        if operation.rest is None and key not in found.rest:
            out.append(f"stale row {key}: no such REST operation any more")
        if operation.rest is not None and key in found.rest:
            out.append(f"{key} is a REST operation but its row declares REST absent")

        for surface in SURFACES:
            declared = stance(key, operation, surface)
            if isinstance(declared, Offered):
                if surface != "rest" and declared.name not in live_by_surface[surface]:
                    out.append(f"{key}: {surface} offers no {declared.name!r} any more")
                if surface != "rest":
                    claimed[surface].add(declared.name)
                if declared.narrowed_by is not None:
                    used_limits.add(declared.narrowed_by)
                    if declared.narrowed_by not in limits:
                        out.append(f"{key}: unknown limit {declared.narrowed_by!r}")
            elif isinstance(declared, Intended):
                used_limits.add(declared.limit)
                if declared.limit not in limits:
                    out.append(f"{key}: unknown limit {declared.limit!r} on {surface}")
            elif isinstance(declared, Tracked) and declared.issue <= 0:
                out.append(f"{key}: {surface} gap names no issue")
            elif isinstance(declared, NotApplicable) and not declared.reason.strip():
                out.append(f"{key}: {surface} is not applicable with no reason")

        out += _parity(key, operation, runs)

    for surface in ("cli", "mcp"):
        for name in sorted(live_by_surface[surface] - claimed[surface]):
            out.append(f"unclassified {surface} entry: {name!r} belongs to no operation")

    verbs = {
        v for op in operations.values() if isinstance(op.parity, Verified) for v in op.parity.verbs
    }
    out += [
        f"scenario verb {v!r} verifies no operation" for v in sorted(runs.surfaces.keys() - verbs)
    ]

    for name, limit in sorted(limits.items()):
        if name not in used_limits:
            out.append(f"limit {name!r} is declared but no row uses it")
        if not limit.reason.strip():
            out.append(f"limit {name!r} has no reason")
        if limit.sentence not in read_doc(limit.doc):
            out.append(
                f"docs/content/{limit.doc} no longer states limit {name!r}: {limit.sentence!r}"
            )
    return out


def _parity(key: str, operation: Operation, runs: ScenarioRuns) -> list[str]:
    offered = offered_on(key, operation)
    parity = operation.parity
    if len(offered) < 2:
        return [f"{key}: one surface offers it, so there is nothing to compare"] if parity else []
    if parity is None:
        return [f"{key}: offered on {sorted(offered)} with no parity declaration"]
    if isinstance(parity, Pending):
        return [f"{key}: pending parity names no issue"] if parity.issue <= 0 else []
    assert isinstance(parity, Verified)
    out: list[str] = []
    ran: set[str] = set()
    for verb in parity.verbs:
        if verb not in runs.surfaces:
            out.append(f"{key}: verified by {verb!r}, which no scenario runs")
        ran |= runs.surfaces.get(verb, frozenset())
    ran -= {"sdk"}
    for surface in sorted(offered - ran):
        out.append(f"{key}: declared verified but no scenario runs it on {surface}")
    for surface in sorted(ran - offered):
        out.append(f"{key}: a scenario runs it on {surface}, which the row says is not offered")
    return out


def statistics(found: Live, operations: Mapping[str, Operation] = OPERATIONS) -> dict[str, int]:
    count: dict[str, int] = {"rest operations": len(found.rest)}
    for key, op in operations.items():
        for surface in SURFACES:
            kind = type(stance(key, op, surface)).__name__.lower()
            count[f"{surface} {kind}"] = count.get(f"{surface} {kind}", 0) + 1
        if isinstance(op.parity, (Verified, Pending)):
            name = type(op.parity).__name__.lower()
            count[f"parity {name}"] = count.get(f"parity {name}", 0) + 1
    return dict(sorted(count.items()))
