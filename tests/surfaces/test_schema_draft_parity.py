"""The schema-authoring fields REST, the CLI and MCP all accept, compared as JSON.

One script per surface walks the same steps — a version carrying a description and
a provenance, a draft whose ``based_on`` is set, kept by a write that omits it and
cleared explicitly, and a publish naming a stale revision — and the scrubbed
answers must be identical.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call as mcp_call
from tests.server._jobs import ManualDispatcher
from tests.surfaces import _world as world_
from tests.surfaces._surfaces import rest_client, scrub
from tests.surfaces._world import PROJECT

from visionset.kernel.services import WORKSPACE_ENV_VAR

CAR = {"name": "car", "geometries": ["bbox"]}
DESCRIPTION = "Cars for the night set"

Step = dict[str, Any]


def _version(body: dict[str, Any]) -> Step:
    if "error" in body or "code" in body:
        return {"refused": body.get("error", body)["code"]}
    published = body["published"]
    return {key: published[key] for key in ("version", "description", "provenance")}


def _draft(body: dict[str, Any]) -> Step:
    if "error" in body or "code" in body:
        return {"refused": body.get("error", body)["code"]}
    return {key: body[key] for key in ("revision", "based_on", "note")}


def _rest(client: TestClient, world: world_.World) -> list[Step]:
    base = f"/projects/{world.project_id}/schema"
    drafts = f"{base}/drafts/curated"
    return [
        _version(
            client.post(
                f"{base}/versions",
                json={"classes": [CAR], "description": DESCRIPTION, "provenance": "annotation"},
            ).json()
        ),
        _draft(client.put(drafts, json={"classes": [CAR], "based_on": 1}).json()),
        _draft(client.put(drafts, json={"classes": [CAR], "revision": 1}).json()),
        _draft(client.get(drafts).json()),
        _draft(client.put(drafts, json={"classes": [CAR], "revision": 2, "based_on": None}).json()),
        _version(client.post(f"{drafts}/publish", json={"revision": 2}).json()),
        _version(client.post(f"{drafts}/publish", json={"revision": 3}).json()),
    ]


def _cli(world: world_.World, scratch: Path) -> list[Step]:
    document = scratch / "classes.json"
    document.write_text(json.dumps({"classes": [CAR]}), encoding="utf-8")

    def run(*argv: str) -> dict[str, Any]:
        result = cli_run(world.root, *argv, "--project", PROJECT, "--json")
        body: dict[str, Any] = json.loads(result.stdout)
        return body

    file = str(document)
    return [
        _version(
            run(
                "schema",
                "apply",
                file,
                "--description",
                DESCRIPTION,
                "--provenance",
                "annotation",
            )
        ),
        _draft(run("schema", "draft", "set", file, "--based-on", "1")),
        _draft(run("schema", "draft", "set", file, "--revision", "1")),
        _draft(run("schema", "draft", "show")),
        _draft(run("schema", "draft", "set", file, "--revision", "2", "--clear-based-on")),
        _version(run("schema", "draft", "publish", "--revision", "2")),
        _version(run("schema", "draft", "publish", "--revision", "3")),
    ]


def _mcp(world: world_.World, monkeypatch: pytest.MonkeyPatch) -> list[Step]:
    monkeypatch.setenv(WORKSPACE_ENV_VAR, str(world.root))

    def call(tool: str, **arguments: Any) -> dict[str, Any]:
        result = mcp_call(tool, project=PROJECT, **arguments)
        assert not result.is_error, result.content
        body = result.structured_content
        assert body is not None
        return body

    return [
        _version(
            call(
                "create_schema_version",
                classes=[CAR],
                description=DESCRIPTION,
                provenance="annotation",
            )
        ),
        _draft(call("set_schema_draft", classes=[CAR], based_on=1)),
        _draft(call("set_schema_draft", classes=[CAR], revision=1)),
        _draft(call("get_schema_draft")["draft"]),
        _draft(call("set_schema_draft", classes=[CAR], revision=2, clear_based_on=True)),
        _version(call("publish_schema_draft", revision=2)),
        _version(call("publish_schema_draft", revision=3)),
    ]


EXPECTED = [
    {"version": 1, "description": DESCRIPTION, "provenance": "annotation"},
    {"revision": 1, "based_on": 1, "note": ""},
    {"revision": 2, "based_on": 1, "note": ""},
    {"revision": 2, "based_on": 1, "note": ""},
    {"revision": 3, "based_on": None, "note": ""},
    {"refused": "STALE_WRITE"},
    # The draft repeats the contract already in force, so the version in force answers.
    {"version": 1, "description": DESCRIPTION, "provenance": "annotation"},
]


def test_every_surface_records_and_refuses_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)
    runs: dict[str, Callable[[world_.World, Path, ExitStack], list[Step]]] = {
        "rest": lambda world, _, stack: _rest(
            stack.enter_context(rest_client(world, ManualDispatcher())), world
        ),
        "cli": lambda world, scratch, _: _cli(world, scratch),
        "mcp": lambda world, _, __: _mcp(world, monkeypatch),
    }
    outcomes: dict[str, Any] = {}
    for name, walk in runs.items():
        base = tmp_path / name
        base.mkdir()
        world = world_.build(base / "ws", "project")
        with ExitStack() as stack:
            outcomes[name] = scrub(walk(world, base, stack))
    assert outcomes["rest"] == outcomes["cli"] == outcomes["mcp"] == EXPECTED
