"""The committed response contracts catch what live-against-live validation cannot.

`tests/mcp/test_registration.py` validates a real result against the schema the server
publishes *today*, so an implementation and its schema that change together pass it. These
tests change the live sources — a published output schema, a wire type, a projection — and
show that regenerating `mcp_outputs.json` or `cli_json.json` no longer matches the committed
file, while prose-only edits still do.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Annotated, Any

import jsonschema
import pytest
import typer
from pydantic import Field, TypeAdapter
from tests.cli._flow import run
from tests.cli._flow import workspace as cli_workspace
from tests.mcp._flow import _call
from tests.mcp._flow import workspace as mcp_workspace
from typing_extensions import TypedDict

from visionset import wire
from visionset.cli._output import JsonOption
from visionset.mcp import projects as mcp_projects
from visionset.mcp.main import build_server
from visionset.wire import shapes

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "export_public_surface.py"


@pytest.fixture(scope="module")
def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("export_public_surface", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _committed(script: ModuleType, surface: str) -> str:
    return (script.OUTPUT_DIR / f"{surface}.json").read_text(encoding="utf-8")


def _contract(script: ModuleType, surface: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(_committed(script, surface))
    return loaded


def _with_output(script: ModuleType, monkeypatch: pytest.MonkeyPatch, tool: str, edit: Any) -> None:
    """Make the live registration publish `tool` with `edit` applied to its output schema."""
    live = script._tools

    def tools(allow_destructive: bool) -> dict[str, Any]:
        found = live(allow_destructive)
        schema = copy.deepcopy(found[tool].output_schema)
        edit(schema)
        found[tool] = found[tool].model_copy(update={"output_schema": schema})
        return found

    monkeypatch.setattr(script, "_tools", tools)


def test_the_committed_mcp_contract_pins_nested_shapes(script: ModuleType) -> None:
    contract = _contract(script, "mcp_outputs")
    project = contract["$defs"]["Project"]

    assert project["properties"]["created_at"] == {"anyOf": [{"type": "null"}, {"type": "string"}]}
    assert "description" in project["properties"], "a property named description is contract"
    assert "description" in project["required"]
    assert contract["tools"]["create_project"]["result"]["anyOf"] == [
        {"$ref": "#/$defs/ProjectCreated"},
        {"$ref": "#/$defs/Refusal"},
    ]
    assert contract["tools"]["delete_batch"]["registered_by_default"] is False


def test_an_input_property_named_description_is_pinned(script: ModuleType) -> None:
    tools = _contract(script, "mcp")["tools"]

    assert "description" in tools["create_project"]["input_schema"]["properties"]


def test_a_nested_type_change_in_an_mcp_output_fails_the_gate(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    def narrow(schema: dict[str, Any]) -> None:
        schema["$defs"]["Project"]["properties"]["created_at"] = {"type": "integer"}

    _with_output(script, monkeypatch, "create_project", narrow)

    assert script.render("mcp_outputs") != _committed(script, "mcp_outputs")


def test_a_dropped_required_field_in_an_mcp_output_fails_the_gate(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    def loosen(schema: dict[str, Any]) -> None:
        schema["$defs"]["Dataset"]["required"].remove("project_id")

    _with_output(script, monkeypatch, "create_project", loosen)

    assert script.render("mcp_outputs") != _committed(script, "mcp_outputs")


def test_a_changed_list_item_in_an_mcp_output_fails_the_gate(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    def retype(schema: dict[str, Any]) -> None:
        page = next(name for name in schema["$defs"] if name.startswith("Page_"))
        schema["$defs"][page]["properties"]["items"]["items"] = {"type": "string"}

    _with_output(script, monkeypatch, "list_projects", retype)

    assert script.render("mcp_outputs") != _committed(script, "mcp_outputs")


def test_prose_and_order_alone_do_not_change_the_mcp_contract(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    def reword(schema: dict[str, Any]) -> None:
        schema["description"] = "Reworded."
        schema["title"] = "Another title"
        schema["anyOf"].reverse()
        for body in schema["$defs"].values():
            body["description"] = "A nested sentence."
            body["examples"] = [{"anything": True}]
            body.get("required", []).reverse()
            for field in body.get("properties", {}).values():
                field["title"] = "Reworded field"
                field["description"] = "A field sentence."
                if "items" in field:
                    field["items"]["description"] = "An item sentence."

    _with_output(script, monkeypatch, "list_projects", reword)

    assert script.render("mcp_outputs") == _committed(script, "mcp_outputs")


class _NarrowedProject(TypedDict):
    id: str
    name: str
    description: str | None
    thumbnail_asset_id: str | None
    thumbnail_hash: str | None
    created_at: int


_NarrowedProject.__name__ = _NarrowedProject.__qualname__ = "Project"


class _NarrowedProjectCreated(TypedDict):
    project: _NarrowedProject
    dataset: shapes.Dataset


_NarrowedProjectCreated.__name__ = _NarrowedProjectCreated.__qualname__ = "ProjectCreated"


class _NumberedRefusalBody(TypedDict):
    code: int
    message: str
    detail: dict[str, Any] | None


class _NumberedRefusal(TypedDict):
    error: _NumberedRefusalBody


def _narrowed_projection(monkeypatch: pytest.MonkeyPatch) -> None:
    """The implementation half: `wire.project` now answers `created_at` as an integer."""
    live = wire.project

    def project(value: Any, preview: Any) -> dict[str, Any]:
        return {**live(value, preview), "created_at": 0}

    monkeypatch.setattr(wire, "project", project)


def test_an_mcp_result_and_its_schema_drifting_together_are_still_caught(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mcp_workspace(monkeypatch, tmp_path)
    _narrowed_projection(monkeypatch)
    monkeypatch.setattr(mcp_projects, "ProjectCreated", _NarrowedProjectCreated)

    result = _call(build_server(allow_destructive=False), "create_project", {"name": "roads"})

    # Live against live agrees: the client validated the result against the drifted schema.
    assert not result.is_error, result.content
    assert result.structured_content is not None
    assert result.structured_content["project"]["created_at"] == 0
    # The committed baseline does not.
    assert script.render("mcp_outputs") != _committed(script, "mcp_outputs")
    committed = _contract(script, "mcp_outputs")
    schema = {**committed["tools"]["create_project"]["result"], "$defs": committed["$defs"]}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(result.structured_content, schema)


def test_a_cli_json_shape_change_fails_the_gate(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(script.CLI_JSON, "project create", _NarrowedProject)

    assert script.render("cli_json") != _committed(script, "cli_json")


def test_a_cli_refusal_shape_change_fails_the_gate(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(script, "CLI_REFUSAL", _NumberedRefusal)

    assert script.render("cli_json") != _committed(script, "cli_json")


def test_prose_alone_does_not_change_the_cli_contract(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    hints = shapes.Project.__annotations__
    monkeypatch.setattr(shapes.Project, "__doc__", "A description is not contract.")
    monkeypatch.setitem(hints, "id", Annotated[str, Field(description="Its id.", title="Id")])
    monkeypatch.setitem(
        hints, "description", Annotated[str | None, Field(description="What it is for.")]
    )
    raw = TypeAdapter(shapes.Project).json_schema()
    assert raw["description"] == "A description is not contract."
    assert raw["properties"]["id"]["description"] == "Its id."

    assert script.render("cli_json") == _committed(script, "cli_json")


def test_a_cli_document_and_its_type_drifting_together_are_still_caught(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = cli_workspace(tmp_path)
    _narrowed_projection(monkeypatch)
    monkeypatch.setitem(script.CLI_JSON, "project create", _NarrowedProject)

    printed = json.loads(run(root, "project", "create", "roads", "--json").stdout)
    fresh = script.cli_json()
    committed = _contract(script, "cli_json")

    jsonschema.validate(
        printed, {**fresh["commands"]["project create"]["result"], "$defs": fresh["$defs"]}
    )
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            printed,
            {**committed["commands"]["project create"]["result"], "$defs": committed["$defs"]},
        )
    assert script.render("cli_json") != _committed(script, "cli_json")


def test_a_json_command_missing_from_the_accounting_fails_generation_and_check(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delitem(script.CLI_JSON, "project create")

    with pytest.raises(
        script.UnaccountedCommands, match=r"missing from CLI_JSON: \['project create'\]"
    ):
        script.cli_json()
    assert script.main(["--check"]) == 1


def test_a_new_json_command_is_found_by_walking_the_tree(
    script: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    extended = typer.Typer()

    @extended.command("brand-new")
    def brand_new(json_out: JsonOption = False) -> None:
        """A command nobody has accounted for."""

    @extended.command("plain")
    def plain() -> None:
        """A command without --json, which needs no entry."""

    monkeypatch.setattr(script, "app", extended)

    assert script.json_commands() == ["brand-new"]
    with pytest.raises(script.UnaccountedCommands, match=r"missing from CLI_JSON: \['brand-new'\]"):
        script.cli_json()


def test_two_shapes_sharing_a_name_are_pooled_apart(script: ModuleType) -> None:
    pool: dict[str, Any] = {}
    first = {"$defs": {"Item": {"type": "string"}}, "$ref": "#/$defs/Item"}
    second = {"$defs": {"Item": {"type": "integer"}}, "items": {"$ref": "#/$defs/Item"}}

    assert script._pooled(first, pool) == {"$ref": "#/$defs/Item"}
    renamed = script._pooled(second, pool)["items"]["$ref"].removeprefix("#/$defs/")

    assert renamed.startswith("Item~")
    assert pool == {"Item": {"type": "string"}, renamed: {"type": "integer"}}
