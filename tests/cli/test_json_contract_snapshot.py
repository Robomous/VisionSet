"""What ``--json`` really prints conforms to the committed contract in ``cli_json.json``.

The contract is generated from the type each command's accounting entry names; these tests
run the commands and hold their documents — a success, an empty listing, a coded refusal —
to the committed schema rather than to a schema generated now, so a projection and its
type that drift together still fail here.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from functools import cache
from pathlib import Path
from typing import Any

import jsonschema
from tests.cli._flow import (
    ingested_batch,
    ok,
    run,
    runner,
    schemad_project,
    started_batch,
    workspace,
)

from visionset.cli.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT: dict[str, Any] = json.loads(
    (REPO_ROOT / "tests" / "fixtures" / "public_surface" / "cli_json.json").read_text(
        encoding="utf-8"
    )
)
UNPINNED_KINDS = {"transport", "unstructured", "undeclared"}


@cache
def _validator(command: str | None) -> Any:
    """One schema's validator; `check_schema` over the shared definitions is the slow part."""
    schema = CONTRACT["refusal"] if command is None else CONTRACT["commands"][command]["result"]
    _check_definitions()
    whole = {**schema, "$defs": CONTRACT["$defs"]}
    kind = jsonschema.validators.validator_for(whole)
    kind.check_schema(schema)
    return kind(whole)


@cache
def _check_definitions() -> None:
    definitions = {"$defs": CONTRACT["$defs"]}
    jsonschema.validators.validator_for(definitions).check_schema(definitions)


def conforms(command: str, document: dict[str, Any]) -> None:
    """Validate a printed document against its committed contract, a refusal against its own."""
    _validator(None if set(document) == {"error"} else command).validate(document)


def printed(root: Path, *argv: str, exit_code: int = 0) -> dict[str, Any]:
    result = run(root, *argv, "--json")
    assert result.exit_code == exit_code, result.output
    document: dict[str, Any] = json.loads(result.stdout)
    return document


def check(root: Path, command: str, *arguments: str, exit_code: int = 0) -> dict[str, Any]:
    document = printed(root, *command.split(), *arguments, exit_code=exit_code)
    conforms(command, document)
    return document


def test_every_json_command_is_accounted_for_and_every_exemption_says_why() -> None:
    spec = importlib.util.spec_from_file_location(
        "export_public_surface", REPO_ROOT / "scripts" / "export_public_surface.py"
    )
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = script
    spec.loader.exec_module(script)

    assert sorted(CONTRACT["commands"]) == script.json_commands()
    for name, entry in CONTRACT["commands"].items():
        assert ("result" in entry) != ("unpinned" in entry), name
        if "unpinned" in entry:
            assert entry["unpinned"] in UNPINNED_KINDS, name
            assert entry["reason"].strip(), name


def test_empty_listings_and_coded_refusals_conform(tmp_path: Path) -> None:
    root = workspace(tmp_path)

    assert check(root, "project list") == {"items": [], "total": 0}
    assert check(root, "token list") == {"items": [], "total": 0}
    assert check(root, "inference list") == {"items": [], "total": 0}
    assert check(root, "background-job list") == {"items": [], "total": 0}
    for argv, code, exit_code in (
        (("project", "show", "nowhere"), "PROJECT_NOT_FOUND", 1),
        (("release", "manifest", "v9", "--project", "nowhere"), "PROJECT_NOT_FOUND", 1),
        (("project", "create", "roads", "--no-such-option"), "USAGE_ERROR", 2),
    ):
        document = printed(root, *argv, exit_code=exit_code)
        conforms(" ".join(argv[:2]), document)
        assert document["error"]["code"] == code

    ok(root, "project", "create", "unshaped")
    document = check(root, "schema show", "--project", "unshaped", exit_code=1)
    assert document["error"]["code"] == "SCHEMA_NOT_FOUND"

    name = schemad_project(root, tmp_path)
    for command, arguments in (
        ("batch list", ("--project", name)),
        ("release list", ("--project", name)),
        ("recipe list", ("--project", name)),
        ("source list", (name,)),
        ("asset list", (name,)),
        ("dataset changes", ("--project", name)),
    ):
        assert check(root, command, *arguments)["items"] == [], command


def test_catalogs_conform() -> None:
    for command in ("format list", "geometry list", "target list"):
        result = runner.invoke(app, [*command.split(), "--json"])
        assert result.exit_code == 0, result.output
        conforms(command, json.loads(result.stdout))


def test_a_walk_up_the_lifecycle_conforms(tmp_path: Path) -> None:
    root = workspace(tmp_path)
    created = check(root, "project create", "roads")
    check(root, "project show", created["id"])
    check(root, "project update", "roads", "--description", "signs")
    name, batch = ingested_batch(root, tmp_path)
    check(root, "schema show", "--project", name)
    check(root, "schema list", "--project", name)
    check(root, "batch show", batch)
    check(root, "batch assets", batch)
    asset = check(root, "asset list", name)["items"][0]["id"]
    check(root, "asset show", name, asset)
    check(root, "asset content", name, asset, "--output", str(tmp_path / "copy.bin"))
    check(root, "batch approve", batch)
    check(root, "batch start", batch)
    job = check(root, "job list", "--batch", batch)["items"][0]["id"]
    check(root, "job show", job)
    check(root, "job start", job)
    check(root, "job next", job)
    assert check(root, "annotation list", job, asset)["items"] == []
    check(root, "project progress", name)
    check(root, "project stats", name)
    check(root, "dataset show", "--project", name)
    check(root, "dataset stats", "--project", name)
    check(root, "token create", "--name", "ci")


def test_completing_with_promotion_conforms(tmp_path: Path) -> None:
    root = workspace(tmp_path)
    _name, batch = started_batch(root, tmp_path)
    for job in [j["id"] for j in printed(root, "job", "list", "--batch", batch)["items"]]:
        ok(root, "job", "start", job)
        for asset in printed(root, "job", "next", job, "-n", "100")["items"]:
            ok(root, "job", "mark", job, asset["id"], "--progress", "annotated")
        ok(root, "job", "complete", job)

    both = check(root, "batch complete", batch, "--promote")

    assert set(both) == {"batch", "promoted"}
