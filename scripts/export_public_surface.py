"""Write the committed snapshots of the public SDK, CLI and MCP surfaces.

Each snapshot lists names and shapes only, never prose: the point is that a rename, a removal
or a narrowed type cannot reach a release without the diff showing up in review. The policy
that diff is judged by is `docs/content/compatibility.md`. REST is already pinned by the
generated `openapi.json`.

Usage:

    uv run python scripts/export_public_surface.py            # write the three files
    uv run python scripts/export_public_surface.py --check     # fail if any is stale
"""

from __future__ import annotations

import enum
import inspect
import json
import sys
from pathlib import Path
from typing import Any

import anyio
import typer
from mcp.client import Client

from visionset.cli.main import app
from visionset.kernel import error_codes, errors
from visionset.kernel import services as services_package
from visionset.mcp.main import DESTRUCTIVE_TOOLS, build_server

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "tests" / "fixtures" / "public_surface"

SURFACES = ("sdk", "cli", "mcp")


def _annotation(value: Any) -> str | None:
    if value is inspect.Parameter.empty:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, type):
        module = value.__module__.replace("pathlib._local", "pathlib")
        return value.__qualname__ if module == "builtins" else f"{module}.{value.__qualname__}"
    return str(value).replace("typing.", "").replace("pathlib._local.", "pathlib.")


def _default(value: Any) -> str | None:
    if value is inspect.Parameter.empty:
        return None
    if isinstance(value, Path):
        return f"Path({value.name!r})"
    text = repr(value)
    if " at 0x" in text:
        return f"<{type(value).__name__}>"
    return text


def _signature(function: Any) -> dict[str, Any]:
    signature = inspect.signature(function)
    return {
        "parameters": [
            {
                "name": parameter.name,
                "kind": parameter.kind.name,
                "annotation": _annotation(parameter.annotation),
                "default": _default(parameter.default),
            }
            for parameter in signature.parameters.values()
        ],
        "returns": _annotation(signature.return_annotation),
    }


def _public_members(cls: type) -> dict[str, Any]:
    members: dict[str, Any] = {}
    for name, member in inspect.getmembers(cls):
        if name.startswith("_"):
            continue
        raw = inspect.getattr_static(cls, name)
        if isinstance(raw, property):
            members[name] = {"kind": "property"}
        elif callable(member) and not isinstance(member, type):
            members[name] = {"kind": "method", **_signature(member)}
    return members


def sdk() -> dict[str, Any]:
    service_classes = {
        name: {
            "bases": [base.__qualname__ for base in cls.__bases__],
            "constructor": _signature(cls),
            "members": _public_members(cls),
        }
        for name in services_package.__all__
        if isinstance(cls := getattr(services_package, name), type)
    }
    constants = {
        name: repr(getattr(services_package, name))
        for name in services_package.__all__
        if isinstance(getattr(services_package, name), str)
    }
    functions = {
        name: _signature(function)
        for name in services_package.__all__
        if inspect.isfunction(function := getattr(services_package, name))
    }
    error_classes = {
        name: [base.__qualname__ for base in cls.__bases__]
        for name, cls in inspect.getmembers(errors, inspect.isclass)
        if cls.__module__ == errors.__name__ and not name.startswith("_")
    }
    codes = {cls.__qualname__: code for cls, code in error_codes.ERROR_CODES.items()}
    return {
        "services": service_classes,
        "service_constants": constants,
        "service_functions": functions,
        "error_classes": error_classes,
        "error_codes": codes,
        "error_code_functions": {
            name: _signature(function)
            for name, function in inspect.getmembers(error_codes, inspect.isfunction)
            if not name.startswith("_") and function.__module__ == error_codes.__name__
        },
    }


def _parameter(parameter: Any) -> dict[str, Any]:
    default = parameter.default
    annotation = parameter.type_descriptor.annotation
    entry: dict[str, Any] = {
        "name": parameter.name,
        "kind": parameter.param_type_name,
        "opts": sorted(parameter.opts),
        "secondary_opts": sorted(parameter.secondary_opts),
        "type": _annotation(annotation),
        "required": parameter.required,
        "multiple": parameter.multiple,
        "nargs": parameter.nargs,
        "default": "<callable>" if callable(default) else _default(default),
        "envvar": parameter.envvar,
        "is_flag": getattr(parameter, "is_flag", False),
        "hidden": getattr(parameter, "hidden", False),
    }
    if isinstance(annotation, type) and issubclass(annotation, enum.Enum):
        entry["choices"] = sorted(str(member.value) for member in annotation)
    return entry


def cli() -> dict[str, Any]:
    commands: dict[str, Any] = {}

    def walk(command: Any, path: tuple[str, ...]) -> None:
        if path:
            commands[" ".join(path)] = {
                "group": hasattr(command, "commands"),
                "hidden": command.hidden,
                "parameters": sorted(
                    (_parameter(p) for p in command.params), key=lambda p: str(p["name"])
                ),
            }
        for name, child in sorted(getattr(command, "commands", {}).items()):
            walk(child, (*path, name))

    root = typer.main.get_command(app)
    walk(root, ())
    return {
        "root_parameters": sorted(
            (_parameter(p) for p in root.params), key=lambda p: str(p["name"])
        ),
        "commands": commands,
    }


def _tools(allow_destructive: bool) -> dict[str, Any]:
    async def go() -> dict[str, Any]:
        async with Client(build_server(allow_destructive=allow_destructive)) as client:
            return {tool.name: tool for tool in (await client.list_tools()).tools}

    return anyio.run(go)


def mcp() -> dict[str, Any]:
    everything = _tools(True)
    destructive = {function.__name__ for function, _ in DESTRUCTIVE_TOOLS}
    return {
        "tools": {
            name: {
                "destructive": name in destructive,
                "annotations": (
                    tool.annotations.model_dump(mode="json", exclude_none=True)
                    if tool.annotations
                    else None
                ),
                "input_schema": _strip_prose(tool.input_schema),
                "output_fields": _output_fields(tool.output_schema),
            }
            for name, tool in sorted(everything.items())
        }
    }


def _output_fields(schema: Any) -> dict[str, Any] | None:
    """Top-level result keys only; the nested shapes would push the file past the size ceiling."""
    if not schema:
        return None
    return {
        "properties": sorted(schema.get("properties", {})),
        "required": sorted(schema.get("required", [])),
    }


def _strip_prose(schema: Any) -> Any:
    if isinstance(schema, dict):
        return {
            key: _strip_prose(value)
            for key, value in sorted(schema.items())
            if key not in {"description", "title"}
        }
    if isinstance(schema, list):
        return [_strip_prose(item) for item in schema]
    return schema


EXPANDED_DEPTH = {"sdk": 4, "cli": 2, "mcp": 2}


def _dump(value: Any, depth: int, indent: int = 0) -> str:
    """Pretty-print down to `depth`, then one line per value, so a diff names what changed."""
    if depth == 0 or not isinstance(value, dict | list) or not value:
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    pad = "  " * (indent + 1)
    if isinstance(value, dict):
        rows = [
            f"{pad}{json.dumps(key, ensure_ascii=False)}: {_dump(item, depth - 1, indent + 1)}"
            for key, item in sorted(value.items())
        ]
        return "{\n" + ",\n".join(rows) + f"\n{'  ' * indent}}}"
    rows = [f"{pad}{_dump(item, depth - 1, indent + 1)}" for item in value]
    return "[\n" + ",\n".join(rows) + f"\n{'  ' * indent}]"


def render(surface: str) -> str:
    snapshot = {"sdk": sdk, "cli": cli, "mcp": mcp}[surface]()
    return _dump(snapshot, EXPANDED_DEPTH[surface]) + "\n"


def main(argv: list[str]) -> int:
    check = "--check" in argv
    stale = []
    for surface in SURFACES:
        path = OUTPUT_DIR / f"{surface}.json"
        rendered = render(surface)
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != rendered:
                stale.append(path.relative_to(REPO_ROOT))
        else:
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            path.write_text(rendered, encoding="utf-8")
            print(f"wrote {path.relative_to(REPO_ROOT)}")
    if stale:
        print(
            f"stale: {', '.join(map(str, stale))} - run "
            "`uv run python scripts/export_public_surface.py` and commit the result.",
            file=sys.stderr,
        )
        return 1
    if check:
        print("the public surface snapshots match.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
