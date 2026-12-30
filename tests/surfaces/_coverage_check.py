"""Compare the declared surface coverage with what the surfaces actually offer.

`violations` is a pure function of its inputs so the enforcement tests can feed it a
mutated world (a new route, a renamed command, a stale row) and watch it object, without
building a second application.
"""

from __future__ import annotations

import importlib.util
import inspect
import json
import re
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import typer.main
from scripts.export_wire_fixtures import SEQUENCES_PATH
from tests.surfaces._coverage import (
    ANALYTICS_LIMITS,
    EDITOR_SEQUENCE,
    EDITOR_SOURCES,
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
from tests.surfaces._editor_fixture import replayed_routes
from tests.surfaces._scenario import Scenario
from tests.surfaces._sdk_coverage import (
    DATA_CLASSES,
    FUNCTIONS,
    MCP_DESTRUCTIVE,
    SDK_BINDINGS,
    Binding,
    Implements,
    Role,
    SdkOnly,
)

SURFACES = ("sdk", "rest", "cli", "mcp")
REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "export_public_surface.py"


@dataclass(frozen=True)
class Live:
    """What the running code offers right now.

    ``sdk`` holds ``Service.method`` for every public method of a service class; the generated
    models and value classes are in ``sdk_data``. ``mcp`` is every registered tool and
    ``mcp_destructive`` the subset that exists only when the server is started to allow it.
    ``sequence`` is every ``(surface, name)`` of sequence auto-labeling: the routes under
    ``/sequence-proposals``, the ``sequence`` commands, the tools of ``visionset.mcp.sequences``
    and the public methods of ``SequenceLabeling``. ``rest_routes`` is every
    ``(operationId, METHOD, path)``; ``editor`` every ``(hook, METHOD, path)`` a hook in
    ``EDITOR_SOURCES`` sends, and ``editor_replayed`` every ``(METHOD, path)`` route the committed
    editor fixture replays.
    """

    rest: frozenset[str]
    cli: frozenset[str]
    mcp: frozenset[str]
    sdk: frozenset[str] = frozenset()
    sdk_data: frozenset[str] = frozenset()
    mcp_destructive: frozenset[str] = frozenset()
    sequence: frozenset[tuple[str, str]] = frozenset()
    rest_routes: frozenset[tuple[str, str, str]] = frozenset()
    editor: frozenset[tuple[str, str, str]] = frozenset()
    editor_replayed: frozenset[tuple[str, str]] = frozenset()


@dataclass(frozen=True)
class ScenarioRuns:
    """verb -> the surfaces some scenario runs it on, the SDK included."""

    surfaces: Mapping[str, frozenset[str]]


def _openapi_paths() -> dict[str, Any]:
    from visionset.server.main import create_app

    paths: dict[str, Any] = create_app().openapi()["paths"]
    return paths


def live_rest(paths: Mapping[str, Any] | None = None) -> frozenset[str]:
    return frozenset(
        operation["operationId"]
        for methods in (paths or _openapi_paths()).values()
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


def live_mcp() -> tuple[frozenset[str], frozenset[str]]:
    from visionset.mcp.main import DESTRUCTIVE_TOOLS, TOOLS

    destructive = frozenset(tool.__name__ for tool, _ in DESTRUCTIVE_TOOLS)
    return frozenset(tool.__name__ for tool, _ in TOOLS) | destructive, destructive


def live_sdk() -> tuple[frozenset[str], frozenset[str]]:
    spec = importlib.util.spec_from_file_location("export_public_surface", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    methods: set[str] = set()
    data: set[str] = set()
    snapshot = module.sdk()
    methods |= {f"{FUNCTIONS}.{name}" for name in snapshot["service_functions"]}
    for name, service in snapshot["services"].items():
        found = {m for m, member in service["members"].items() if member["kind"] == "method"}
        if not found or "model_validate" in found:
            data.add(name)
        else:
            methods |= {f"{name}.{m}" for m in found}
    return frozenset(methods), frozenset(data)


def live_sequence(paths: Mapping[str, Any], cli: frozenset[str]) -> frozenset[tuple[str, str]]:
    from visionset.inference import SequenceLabeling
    from visionset.mcp.main import DESTRUCTIVE_TOOLS, TOOLS

    found = {
        ("rest", operation["operationId"])
        for path, methods in paths.items()
        if "/sequence-proposals" in path
        for operation in methods.values()
    }
    found |= {("cli", name) for name in cli if name.split()[0] == "sequence"}
    found |= {
        ("mcp", tool.__name__)
        for tool, _ in (*TOOLS, *DESTRUCTIVE_TOOLS)
        if tool.__module__ == "visionset.mcp.sequences"
    }
    found |= {
        ("sdk", f"SequenceLabeling.{name}")
        for name, _ in inspect.getmembers(SequenceLabeling, inspect.isfunction)
        if not name.startswith("_")
    }
    return frozenset(found)


def live_rest_routes(paths: Mapping[str, Any]) -> frozenset[tuple[str, str, str]]:
    return frozenset(
        (operation["operationId"], method.upper(), path)
        for path, methods in paths.items()
        for method, operation in methods.items()
    )


_HOOK = re.compile(r"^export (?:function|const) (\w+)", re.MULTILINE)
_CALL = re.compile(r"client\.(GET|POST|PUT|PATCH|DELETE)\(\s*[\"'`]([^\"'`]+)[\"'`]")
_COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)


def live_editor(sources: tuple[str, ...] = EDITOR_SOURCES) -> frozenset[tuple[str, str, str]]:
    found: set[tuple[str, str, str]] = set()
    for source in sources:
        text = _COMMENT.sub("", (REPO_ROOT / source).read_text(encoding="utf-8"))
        hooks = list(_HOOK.finditer(text))
        for hook, after in zip(hooks, [*hooks[1:], None], strict=True):
            body = text[hook.end() : after.start() if after else len(text)]
            found |= {(hook.group(1), m.group(1), m.group(2)) for m in _CALL.finditer(body)}
    return frozenset(found)


def live_editor_replayed(
    routes: frozenset[tuple[str, str, str]],
) -> frozenset[tuple[str, str]]:
    fixture = json.loads((REPO_ROOT / SEQUENCES_PATH).read_text(encoding="utf-8"))
    return replayed_routes(fixture, ((method, path) for _, method, path in routes))


def live() -> Live:
    paths = _openapi_paths()
    cli = live_cli()
    mcp, destructive = live_mcp()
    sdk, data = live_sdk()
    routes = live_rest_routes(paths)
    return Live(
        live_rest(paths),
        cli,
        mcp,
        sdk,
        data,
        destructive,
        live_sequence(paths, cli),
        routes,
        live_editor(),
        live_editor_replayed(routes),
    )


def sdk_members(
    bindings: Mapping[str, Mapping[str, Binding]] = SDK_BINDINGS,
) -> dict[str, tuple[str, ...]]:
    """Operation row -> the SDK members that implement it."""
    out: dict[str, list[str]] = {}
    for service, members in bindings.items():
        for member, binding in members.items():
            if isinstance(binding, Implements):
                for key in binding.keys:
                    out.setdefault(key, []).append(f"{service}.{member}")
    return {key: tuple(found) for key, found in out.items()}


def stance(
    key: str, operation: Operation, surface: str, bound: Mapping[str, tuple[str, ...]]
) -> Stance | None:
    if surface == "rest":
        return operation.rest if operation.rest is not None else Offered(key)
    if surface == "sdk":
        return Offered(", ".join(bound[key])) if key in bound else operation.sdk
    return operation.cli if surface == "cli" else operation.mcp


def offered_on(key: str, operation: Operation, bound: Mapping[str, tuple[str, ...]]) -> set[str]:
    return {s for s in SURFACES if isinstance(stance(key, operation, s, bound), Offered)}


def violations(
    found: Live,
    runs: ScenarioRuns,
    operations: Mapping[str, Operation] = OPERATIONS,
    limits: Mapping[str, Limit] = LIMITS,
    *,
    read_doc: Callable[[str], str],
    bindings: Mapping[str, Mapping[str, Binding]] = SDK_BINDINGS,
    destructive: frozenset[str] = MCP_DESTRUCTIVE,
    data_classes: frozenset[str] = DATA_CLASSES,
    sequence_operations: tuple[str, ...] = SEQUENCE_OPERATIONS,
    sequence_sdk_only: Mapping[str, str] = SEQUENCE_SDK_ONLY,
    editor_rows: Mapping[str, Stance] = EDITOR_SEQUENCE,
) -> list[str]:
    out: list[str] = []
    out += [f"undeclared REST operation: {op}" for op in sorted(found.rest - operations.keys())]
    bound = sdk_members(bindings)
    out += _sdk_violations(found, operations, bindings, bound, data_classes)
    out += _mcp_exposure_violations(found, destructive)
    out += sequence_violations(
        found, runs, operations, bound, sequence_operations, sequence_sdk_only
    )
    out += editor_sequence_violations(
        found, operations, bound, sequence_operations, editor_rows, limits
    )

    claimed = {"cli": set[str](), "mcp": set[str]()}
    used_limits: set[str] = set(ANALYTICS_LIMITS)
    out += [f"analytics: unknown limit {name!r}" for name in sorted(ANALYTICS_LIMITS - set(limits))]
    live_by_surface = {"rest": found.rest, "cli": found.cli, "mcp": found.mcp}

    for key, operation in sorted(operations.items()):
        if operation.rest is None and key not in found.rest:
            out.append(f"stale row {key}: no such REST operation any more")
        if operation.rest is not None and key in found.rest:
            out.append(f"{key} is a REST operation but its row declares REST absent")

        for surface in SURFACES:
            declared = stance(key, operation, surface, bound)
            if declared is None:
                continue
            if isinstance(declared, Offered):
                if surface in claimed and declared.name not in live_by_surface[surface]:
                    out.append(f"{key}: {surface} offers no {declared.name!r} any more")
                if surface in claimed:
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

        out += _parity(key, operation, runs, bound)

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
            out.append(f"{limit.doc} no longer states limit {name!r}: {limit.sentence!r}")
    return out


def _sdk_violations(
    found: Live,
    operations: Mapping[str, Operation],
    bindings: Mapping[str, Mapping[str, Binding]],
    bound: Mapping[str, tuple[str, ...]],
    data_classes: frozenset[str],
) -> list[str]:
    out: list[str] = []
    declared = {
        f"{service}.{member}" for service, members in bindings.items() for member in members
    }
    out += [f"unclassified sdk member: {m}" for m in sorted(found.sdk - declared)]
    out += [
        f"stale sdk binding {m}: no such public method any more"
        for m in sorted(declared - found.sdk)
    ]
    out += [f"unclassified sdk data class: {c}" for c in sorted(found.sdk_data - data_classes)]
    out += [
        f"stale sdk data class {c}: no such class" for c in sorted(data_classes - found.sdk_data)
    ]
    for service, members in sorted(bindings.items()):
        for member, binding in sorted(members.items()):
            if isinstance(binding, Implements):
                if not binding.keys:
                    out.append(f"sdk {service}.{member} implements no operation")
                out += [
                    f"sdk {service}.{member} implements unknown operation {k!r}"
                    for k in binding.keys
                    if k not in operations
                ]
            elif isinstance(binding, SdkOnly) and not binding.reason.strip():
                out.append(f"sdk {service}.{member} is SDK-only with no reason")
            elif not isinstance(binding, (Implements, SdkOnly, Role)):
                out.append(f"sdk {service}.{member} has an unknown binding")
    for key, operation in sorted(operations.items()):
        if key in bound and operation.sdk is not None:
            out.append(f"{key}: bound to {bound[key]} yet its row states an SDK stance")
        if key not in bound and operation.sdk is None:
            out.append(f"{key}: no SDK member implements it and the row states no SDK stance")
    return out


def _mcp_exposure_violations(found: Live, destructive: frozenset[str]) -> list[str]:
    out: list[str] = []
    out += [
        f"mcp tool {n!r} is declared destructive-only but is not registered that way"
        for n in sorted(destructive - found.mcp_destructive)
    ]
    out += [
        f"mcp tool {n!r} is registered destructive-only but is not declared so"
        for n in sorted(found.mcp_destructive - destructive)
    ]
    out += [
        f"mcp destructive tool {n!r} is not a registered tool"
        for n in sorted(found.mcp_destructive - found.mcp)
    ]
    return out


def sequence_violations(
    found: Live,
    runs: ScenarioRuns,
    operations: Mapping[str, Operation],
    bound: Mapping[str, tuple[str, ...]],
    keys: tuple[str, ...],
    sdk_only: Mapping[str, str],
) -> list[str]:
    """Every sequence entry a surface offers runs in a scenario there, or states a reason.

    Stricter than the general rule: a `Pending` parity or a `Tracked` gap is not a reason, an
    operation one surface offers still needs its scenario, and a live sequence entry that no
    sequence row claims fails even when another row absorbs it.
    """
    out: list[str] = []
    claimed: set[tuple[str, str]] = set()
    for key in keys:
        operation = operations.get(key)
        if operation is None:
            out.append(f"sequence operation {key}: no such row")
            continue
        offered: set[str] = set()
        for surface in SURFACES:
            declared = stance(key, operation, surface, bound)
            if isinstance(declared, Offered):
                offered.add(surface)
                names = declared.name.split(", ") if surface == "sdk" else [declared.name]
                claimed |= {(surface, name) for name in names}
                if surface == "sdk":
                    out += [
                        f"sequence operation {key}: sdk offers no {name!r} any more"
                        for name in names
                        if ("sdk", name) not in found.sequence
                    ]
            elif not isinstance(declared, (Intended, NotApplicable)):
                out.append(
                    f"sequence operation {key}: {surface} states neither a scenario"
                    " nor a named reason"
                )
        parity = operation.parity
        ran: set[str] = set()
        if isinstance(parity, Verified):
            for verb in parity.verbs:
                ran |= runs.surfaces.get(verb, frozenset())
        out += [
            f"sequence operation {key}: offered on {surface} with no scenario running it"
            for surface in sorted(offered - ran)
        ]
    for member, reason in sorted(sdk_only.items()):
        if ("sdk", member) not in found.sequence:
            out.append(f"sequence sdk-only {member}: no such public method any more")
        if not reason.strip():
            out.append(f"sequence sdk-only {member} states no reason")
    unclaimed = found.sequence - claimed - {("sdk", member) for member in sdk_only}
    out += [
        f"sequence entry {surface} {name!r} belongs to no sequence operation"
        for surface, name in sorted(unclaimed)
    ]
    return out


def editor_sequence_violations(
    found: Live,
    operations: Mapping[str, Operation],
    bound: Mapping[str, tuple[str, ...]],
    keys: tuple[str, ...],
    editor_rows: Mapping[str, Stance],
    limits: Mapping[str, Limit],
) -> list[str]:
    """The editor sends each sequence row's REST request from the hook it names, and replays it.

    A row the editor offers names the hook that sends exactly that row's REST route, and the
    route is among the exchanges the editor fixture replays; any other row names a limit or a
    reason. The editor cannot offer what REST does not, and a hook in ``EDITOR_SOURCES`` that
    sends a sequence route no row names it for fails.
    """
    out: list[str] = []
    routes = {operation_id: (method, path) for operation_id, method, path in found.rest_routes}
    sequence_routes: set[tuple[str, str]] = set()
    claimed: set[tuple[str, str, str]] = set()
    for key in keys:
        operation = operations.get(key)
        if operation is None:
            continue
        rest = stance(key, operation, "rest", bound)
        route = routes.get(rest.name) if isinstance(rest, Offered) else None
        if route is not None:
            sequence_routes.add(route)
        declared = editor_rows.get(key)
        if isinstance(declared, Offered):
            if route is None:
                out.append(f"editor sequence operation {key}: the editor offers what REST does not")
                continue
            claimed.add((declared.name, *route))
            if (declared.name, *route) not in found.editor:
                out.append(
                    f"editor sequence operation {key}: hook {declared.name!r} does not send"
                    f" {' '.join(route)}"
                )
            if route not in found.editor_replayed:
                out.append(
                    f"editor sequence operation {key}: no recorded exchange replays"
                    f" {' '.join(route)}"
                )
        elif isinstance(declared, Intended):
            if declared.limit not in limits:
                out.append(f"editor sequence operation {key}: unknown limit {declared.limit!r}")
        elif not isinstance(declared, NotApplicable):
            out.append(
                f"editor sequence operation {key}: the editor states neither a hook nor a"
                " named reason"
            )
    out += [
        f"editor hook {hook!r} sends {method} {path}, which no sequence row names it for"
        for hook, method, path in sorted(found.editor)
        if (method, path) in sequence_routes and (hook, method, path) not in claimed
    ]
    return out


def _parity(
    key: str, operation: Operation, runs: ScenarioRuns, bound: Mapping[str, tuple[str, ...]]
) -> list[str]:
    offered = offered_on(key, operation, bound)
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
    for surface in sorted(offered - ran):
        out.append(f"{key}: declared verified but no scenario runs it on {surface}")
    for surface in sorted(ran - offered):
        out.append(f"{key}: a scenario runs it on {surface}, which the row says is not offered")
    return out


def scenario_gaps(
    scenarios: Iterable[Scenario],
    operations: Mapping[str, Operation] = OPERATIONS,
    bindings: Mapping[str, Mapping[str, Binding]] = SDK_BINDINGS,
) -> list[str]:
    """Scenarios that skip a surface their operation is offered on.

    `violations` asks that some scenario of a verb runs on each surface; this asks it of each one,
    so a case a surface answers differently cannot be left out without a row saying so.
    """
    bound = sdk_members(bindings)
    offered = {
        verb: offered_on(key, operation, bound)
        for key, operation in operations.items()
        if isinstance(operation.parity, Verified)
        for verb in operation.parity.verbs
    }
    return [
        f"scenario {one.name!r} skips {surface}, which offers its operation"
        for one in scenarios
        for surface in sorted(offered.get(one.verb, set()) - set(one.surfaces))
    ]


def statistics(
    found: Live,
    operations: Mapping[str, Operation] = OPERATIONS,
    bindings: Mapping[str, Mapping[str, Binding]] = SDK_BINDINGS,
) -> dict[str, int]:
    bound = sdk_members(bindings)
    count: dict[str, int] = {"rest operations": len(found.rest)}
    for key, op in operations.items():
        for surface in SURFACES:
            declared = stance(key, op, surface, bound)
            kind = type(declared).__name__.lower()
            count[f"{surface} {kind}"] = count.get(f"{surface} {kind}", 0) + 1
        if isinstance(op.parity, (Verified, Pending)):
            name = type(op.parity).__name__.lower()
            count[f"parity {name}"] = count.get(f"parity {name}", 0) + 1
    for binding in (b for members in bindings.values() for b in members.values()):
        kind = binding.kind if isinstance(binding, Role) else type(binding).__name__.lower()
        label = f"sdk member {kind}"
        count[label] = count.get(label, 0) + 1
    return dict(sorted(count.items()))
