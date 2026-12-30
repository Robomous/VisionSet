"""What each surface publishes about the analytics requests and answers, read from live objects.

A request parameter becomes one `Param` under one name whatever a surface calls it, so its default,
vocabulary and bounds can be compared with the SDK's. A surface may leave a constraint unpublished
only where `_coverage.ANALYTICS_UNPUBLISHED` says so, and may never publish another one.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any, Final, get_args, get_type_hints

import typer.main
from pydantic import TypeAdapter
from tests.mcp._flow import tool_schemas
from tests.surfaces._coverage import (
    ANALYTICS_ABSENT,
    ANALYTICS_ELSEWHERE,
    ANALYTICS_UNPUBLISHED,
)

from visionset.cli.main import app
from visionset.kernel.domain import (
    AnalyticsComparison,
    AnalyticsComparisonQuery,
    AnalyticsEmbeddingModel,
    AnalyticsMetricInfo,
    AnalyticsQuery,
    AnalyticsResult,
    OccurrencePage,
)
from visionset.kernel.services import AnalyticsService
from visionset.kernel.services._scope_evidence import Window
from visionset.server.main import create_app
from visionset.wire import analytics as wire

Schema = Mapping[str, Any]
#: (operation, parameter, surface, aspect)
Key = tuple[str, str, str, str]
BOUNDS: Final = ("minimum", "maximum", "max_items")
ASPECTS: Final = ("default", "choices", *BOUNDS)

#: What a surface calls the scope, a side or a nested knob.
NAMES: Final[Mapping[str, str]] = {
    "dataset_id": "scope",
    "release_id": "scope",
    "release": "scope",
    "tag": "scope",
    "baseline_release": "baseline",
    "baseline_tag": "baseline",
    "baseline_selection": "baseline",
    "proposed_release": "proposed",
    "proposed_tag": "proposed",
    "proposed_selection": "proposed",
}
#: Parameters that name what to read. Each surface has its own idiom; the scenarios run them.
NAMING: Final = frozenset({"scope", "baseline", "proposed", "project", "token"})
#: How a command prints and which workspace it opens: every command has them.
CLI_ONLY: Final = frozenset({"json_out", "workspace", "help"})
_NESTED: Final = ("filters", "geometry_thresholds")


@dataclass(frozen=True)
class Param:
    required: bool
    default: Any = None
    choices: frozenset[str] | None = None
    minimum: float | None = None
    maximum: float | None = None
    max_items: int | None = None
    description: str = ""


Params = dict[str, Param]


def _resolved(schema: Schema, root: Schema) -> dict[str, Any]:
    """``schema`` with its reference followed and a nullable's other half taken."""
    found = dict(schema)
    while "$ref" in found or "anyOf" in found:
        if "$ref" in found:
            target: Any = root
            for part in found.pop("$ref").removeprefix("#/").split("/"):
                target = target[part]
            found = {**target, **found}
        else:
            (kept,) = [one for one in found.pop("anyOf") if one.get("type") != "null"]
            found = {**kept, **found}
    return found


def _param(schema: Schema, root: Schema, required: bool) -> Param:
    found = _resolved(schema, root)
    items = _resolved(found["items"], root) if found.get("type") == "array" else found
    default = found.get("default")
    return Param(
        required=required,
        # An omitted list and an empty one both filter nothing.
        default=[] if default is None and found.get("type") == "array" else default,
        choices=frozenset(items["enum"]) if "enum" in items else None,
        minimum=found.get("minimum"),
        maximum=found.get("maximum"),
        max_items=found.get("maxItems"),
        description=found.get("description", ""),
    )


def of_schema(schema: Schema, root: Schema | None = None) -> Params:
    root = root or schema
    found = _resolved(schema, root)
    out: Params = {}
    for name, one in found["properties"].items():
        if name in _NESTED:
            inner = _resolved(one, root)
            given = inner.get("default") or {}
            properties = {
                key: {**value, "default": given[key]} if key in given else value
                for key, value in inner["properties"].items()
            }
            out |= of_schema({**inner, "properties": properties}, root)
        else:
            out[NAMES.get(name, name)] = _param(one, root, name in found.get("required", ()))
    return out


def _sdk(operation: str) -> Params:
    if operation == "list_selection_occurrences":
        bounds = of_schema(Window.model_json_schema())
        out: Params = {}
        for name, one in inspect.signature(AnalyticsService.resolve_selection).parameters.items():
            if name != "self":
                required = one.default is inspect.Parameter.empty
                bound = bounds.get(name, Param(required))
                out[name] = Param(
                    required,
                    None if required else one.default,
                    minimum=bound.minimum,
                    maximum=bound.maximum,
                )
        return out
    if operation == "compare_analytics":
        return of_schema(AnalyticsComparisonQuery.model_json_schema())
    return of_schema(AnalyticsQuery.model_json_schema())


def _rest(operation: str, document: Schema) -> Params:
    (found,) = [
        one
        for methods in document["paths"].values()
        for one in methods.values()
        if one["operationId"] == operation
    ]
    out = {
        NAMES.get(one["name"], one["name"]): _param(one["schema"], document, one["required"])
        for one in found.get("parameters", ())
    }
    if "requestBody" in found:
        body = found["requestBody"]["content"]["application/json"]["schema"]
        out |= of_schema(body, document)
    return out


def _command(command: str) -> Any:
    at: Any = typer.main.get_command(app)
    for part in command.split():
        at = at.commands[part]
    return at


def flags(command: str) -> dict[str, str]:
    """The option a command takes each parameter as."""
    return {one.name: one.opts[0] for one in _command(command).params}


def _cli(command: str) -> Params:
    out: Params = {}
    for one in _command(command).params:
        if one.name in CLI_ONLY:
            continue
        default = one.default
        annotation = one.type_descriptor.annotation
        (item,) = get_args(annotation) or (annotation,)
        closed = isinstance(item, type) and issubclass(item, Enum)
        out[NAMES.get(one.name, one.name)] = Param(
            required=one.required,
            default=[] if one.multiple and default is None else getattr(default, "value", default),
            choices=frozenset(str(member.value) for member in item) if closed else None,
            minimum=one.min,
            maximum=one.max,
            description=getattr(one, "help", None) or "",
        )
    return out


#: REST operation -> the command and the tool that offer it.
OPERATIONS: Final[Mapping[str, tuple[str, str]]] = {
    "query_dataset_analytics": ("analytics query", "query_analytics"),
    "query_release_analytics": ("analytics query", "query_analytics"),
    "compare_analytics": ("analytics compare", "compare_analytics"),
    "list_selection_occurrences": ("analytics occurrences", "list_selection_occurrences"),
}


def requests() -> dict[str, dict[str, Params]]:
    """Operation -> surface -> what it takes."""
    document = create_app().openapi()
    tools = tool_schemas()
    return {
        operation: {
            "sdk": _sdk(operation),
            "rest": _rest(operation, document),
            "cli": _cli(command),
            "mcp": of_schema(tools[tool].input_schema),
        }
        for operation, (command, tool) in OPERATIONS.items()
    }


def request_violations(
    found: Mapping[str, Mapping[str, Params]],
    unpublished: Mapping[tuple[str, str, str], str] = ANALYTICS_UNPUBLISHED,
    absent: Mapping[Key, str] = ANALYTICS_ABSENT,
) -> list[str]:
    """Where a surface's request differs from the SDK's and no registry entry says it may."""
    out: list[str] = []
    used: set[Any] = set()
    for operation, by_surface in found.items():
        sdk = by_surface["sdk"]
        for surface, params in by_surface.items():
            out += [
                f"{operation}: {surface} takes {name!r}, which the SDK does not"
                for name in sorted(params.keys() - sdk.keys())
                if name not in NAMING
            ]
            for name, reference in sdk.items():
                where = f"{operation}: {surface} {name!r}"
                if name not in params:
                    key = (operation, name, surface, "absent")
                    used.add(key)
                    if key not in absent:
                        out.append(f"{where} is missing")
                    continue
                if name in NAMING:
                    continue
                param = params[name]
                if param.required is not reference.required:
                    out.append(f"{where} is required on one and not on the other")
                for aspect in ASPECTS:
                    wanted = getattr(reference, aspect)
                    if name == "embedding_model" and aspect == "choices":
                        wanted = frozenset(map(str, AnalyticsEmbeddingModel))
                    said = getattr(param, aspect)
                    if said == wanted and (aspect != "default" or type(said) is type(wanted)):
                        continue
                    if said is None and aspect != "default":
                        used.add((name, surface, aspect))
                        if (name, surface, aspect) in unpublished:
                            continue
                    out.append(f"{where} has {aspect} {_shown(said)}, not {_shown(wanted)}")
    stale = [*unpublished.keys() - used, *absent.keys() - used]
    out += [f"stale difference {entry}: the surfaces agree" for entry in sorted(stale)]
    return out


def _shown(value: Any) -> Any:
    return sorted(value) if isinstance(value, frozenset) else value


def unregistered(operations: Mapping[str, Any]) -> list[str]:
    """REST operations tagged `analytics` that neither this module nor a reason accounts for."""
    tagged = {
        one["operationId"]
        for methods in operations.values()
        for one in methods.values()
        if "analytics" in one.get("tags", ())
    }
    known = OPERATIONS.keys() | ANALYTICS_ELSEWHERE.keys()
    return [f"undeclared analytics operation: {one}" for one in sorted(tagged - known)] + [
        f"stale analytics operation: {one}" for one in sorted(known - tagged)
    ]


def unsaid_bounds(found: Mapping[str, Mapping[str, Params]]) -> list[str]:
    """Bounds a surface neither publishes nor names in the parameter's own description."""
    out: list[str] = []
    for operation, by_surface in found.items():
        for name, reference in by_surface["sdk"].items():
            bounded = (reference.minimum, reference.maximum)
            if None not in bounded:
                said = "{:g} to {:g}".format(*bounded)
            elif name == "classes":
                said = f"at most {reference.max_items}"
            else:
                continue
            for surface, params in by_surface.items():
                param = params[name]
                published = param.maximum is not None or param.max_items is not None
                if not published and said not in " ".join(param.description.split()):
                    out.append(f"{operation}: {surface} {name!r} does not say {said!r}")
    return out


def answer_violations(found: Mapping[str, Mapping[str, Mapping[str, frozenset[str]]]]) -> list[str]:
    """Fields a surface's answer lacks, adds or types otherwise than the SDK's."""
    return [
        f"{operation}: {surface} publishes {path!r} as {_shown(said.get(path))}, the SDK as "
        f"{_shown(by_surface['sdk'].get(path))}"
        for operation, by_surface in found.items()
        for surface, said in by_surface.items()
        for path in sorted(said.keys() | by_surface["sdk"].keys())
        if said.get(path) != by_surface["sdk"].get(path)
    ]


def fields(schema: Schema, root: Schema | None = None, path: str = "") -> dict[str, frozenset[str]]:
    """Every field of an answer by its dotted path, and the JSON types it may hold."""
    root = root or schema
    out: dict[str, frozenset[str]] = {}
    types: set[str] = set()

    def visit(one: Schema) -> None:
        if "$ref" in one:
            visit(_resolved({"$ref": one["$ref"]}, root))
        elif "anyOf" in one:
            for branch in one["anyOf"]:
                visit(branch)
        else:
            types.add(one["type"])
            for name, inner in one.get("properties", {}).items():
                out.update(fields(inner, root, f"{path}.{name}" if path else name))
            if "items" in one:
                out.update(fields(one["items"], root, f"{path}[]"))
            if isinstance(one.get("additionalProperties"), dict):
                out.update(fields(one["additionalProperties"], root, f"{path}{{}}"))

    visit(schema)
    return out | {path: frozenset(types)} if path else out


def _accepted(schema: Schema) -> Schema:
    """A tool's output schema without the refusal it may answer instead."""
    kept = [one for one in schema["anyOf"] if not one["$ref"].endswith("/Refusal")]
    assert len(kept) == len(schema["anyOf"]) - 1, schema["anyOf"]
    return {**schema, "anyOf": kept}


#: Operation -> the SDK model it answers with, and the projection the CLI prints it through.
ANSWERS: Final[Mapping[str, tuple[Any, Callable[..., Any]]]] = {
    "query_dataset_analytics": (AnalyticsResult, wire.result),
    "query_release_analytics": (AnalyticsResult, wire.result),
    "compare_analytics": (AnalyticsComparison, wire.comparison),
    "list_selection_occurrences": (OccurrencePage, wire.occurrence_page),
    "list_analytics_metrics": (tuple[AnalyticsMetricInfo, ...], wire.metric_page),
}


def answers() -> dict[str, dict[str, dict[str, frozenset[str]]]]:
    """Operation -> surface -> the fields its answer publishes."""
    document = create_app().openapi()
    tools = tool_schemas()
    out = {}
    for operation, (model, projection) in ANSWERS.items():
        (route,) = [
            one
            for methods in document["paths"].values()
            for one in methods.values()
            if one["operationId"] == operation
        ]
        tool = OPERATIONS[operation][1] if operation in OPERATIONS else operation
        sdk = fields(TypeAdapter(model).json_schema(mode="serialization"), path="items")
        if operation != "list_analytics_metrics":
            sdk = fields(TypeAdapter(model).json_schema(mode="serialization"))
        else:
            sdk["total"] = frozenset({"integer"})
        out[operation] = {
            "sdk": sdk,
            "rest": fields(
                route["responses"]["200"]["content"]["application/json"]["schema"], document
            ),
            "cli": fields(TypeAdapter(get_type_hints(projection)["return"]).json_schema()),
            "mcp": fields(_accepted(tools[tool].output_schema)),
        }
    return out
