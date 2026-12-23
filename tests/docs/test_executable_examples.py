"""Documented examples that run, not only parse.

A Python or bash fence directly below a ``<!-- runnable-example: NAME -->`` line is executed
here, as written, with the names its prose says it assumes bound to a fresh synthetic workspace:
a clip and a stand-in sequence model for the sequence examples, the published dataset of
``examples/sdk_end_to_end.py`` for the curation ones. Python runs as a module body, and may
``await`` at the top level when its prose gives it an MCP client ``session``. Bash runs one
``visionset`` command per line through the CLI, in a scratch directory, with ``$NAME`` replaced
from its setup and ``> FILE`` capturing standard output, and the workspace named only by
``VISIONSET_WORKSPACE``; every command must exit 0. Each name has one setup below, and every
marker must have one: a marker without a setup, or a setup no page uses any more, fails.
"""

from __future__ import annotations

import ast
import inspect
import json
import re
import runpy
import shlex
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp.client import Client
from tests.cli._flow import ok, runner
from tests.docs._fences import REPO, Fence, extract_fences, tracked_markdown
from tests.examples.test_curation_reports_read_only import EXAMPLE, changed, snapshot
from tests.fixtures.tracks import track_world
from tests.inference.test_propagation import Pool
from tests.server._api import api_workspace, served_app
from tests.server._jobs import InlineDispatcher

import visionset.inference.propagation as propagation_module
from visionset.cli.main import app
from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION
from visionset.kernel.domain import ConnectionType, CurationFreshness, CurationItemStatus
from visionset.kernel.services import (
    CurationViewService,
    InferenceConnectionService,
    TokenService,
    WorkspaceService,
)
from visionset.mcp.main import server

MARKER = re.compile(r"^<!-- runnable-example: ([a-z0-9-]+) -->$")
RUNNABLE = {"python", "bash"}
VARIABLE = re.compile(r"\$(\w+)|\$\{(\w+)\}")


def marked() -> dict[str, Fence]:
    found: dict[str, Fence] = {}
    for rel in tracked_markdown():
        text = (REPO / rel).read_text(encoding="utf-8")
        lines = text.split("\n")
        fences = {fence.line: fence for fence in extract_fences(text, rel)}
        for number, line in enumerate(lines, start=1):
            match = MARKER.match(line)
            if match is None:
                continue
            fence = fences.get(number + 1)
            assert fence is not None and fence.info in RUNNABLE, (
                f"{rel}:{number} marks no Python or bash fence on the next line"
            )
            assert match[1] not in found, f"{rel}:{number} reuses the name {match[1]!r}"
            found[match[1]] = fence
    return found


@contextmanager
def sdk_clip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    world = track_world(root, tmp_path)
    pool = Pool()
    monkeypatch.setattr(propagation_module, "resident", lambda: pool)
    with WorkspaceService.open(root) as workspace:
        connection = InferenceConnectionService(workspace).create(
            "video",
            connection_type=ConnectionType.HTTP,
            model_id="acme/video",
            model_revision="r1",
            endpoint_url="http://localhost:9",
        )
        yield {
            "workspace": workspace,
            "job_id": UUID(world.jobs[1]),
            "connection_id": connection.id,
            "source_id": UUID(world.source),
            "seed_occurrence_id": UUID(world.occurrences[3]),
            "seed_annotation_id": UUID(world.spare[3]),
            "start": 3,
            "end": 5,
        }


@contextmanager
def rest_clip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    root = tmp_path / "ws"
    secret = api_workspace(root)
    world = track_world(root, tmp_path)
    pool = Pool()
    monkeypatch.setattr(propagation_module, "resident", lambda: pool)
    with TestClient(
        served_app(root, dispatcher=InlineDispatcher()),
        headers={"Authorization": f"Bearer {secret}"},
    ) as client:
        made = client.post(
            "/inference/connections",
            json={
                "name": "video",
                "connection_type": "local",
                "model_id": STUB_MODEL_ID,
                "model_revision": STUB_MULTI_REVISION,
                "device": "cpu",
                "precision": "fp32",
            },
        ).json()
        assert client.post(f"/inference/connections/{made['id']}/download").status_code == 202
        yield {
            "client": client,
            "job_id": world.jobs[1],
            "connection_id": made["id"],
            "source_id": world.source,
            "seed_occurrence_id": world.occurrences[3],
            "seed_annotation_id": world.spare[3],
            "start": 3,
            "end": 5,
        }


@contextmanager
def terminal_clip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(root))
    world = track_world(root, tmp_path)
    pool = Pool()
    monkeypatch.setattr(propagation_module, "resident", lambda: pool)
    ok(
        root,
        *("inference", "create", "video", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", STUB_MULTI_REVISION, "--device", "cpu", "--precision", "fp32"),
    )
    ok(root, "inference", "download", "video")
    folder = tmp_path / "cwd"
    folder.mkdir()
    monkeypatch.chdir(folder)
    yield {
        "root": root,
        "folder": folder,
        "job_id": world.jobs[1],
        "source_id": world.source,
        "seed_occurrence_id": world.occurrences[3],
        "seed_annotation_id": world.spare[3],
        "start": 3,
        "end": 5,
        "variables": {
            "JOB_ID": world.jobs[1],
            "SOURCE_ID": world.source,
            "OCCURRENCE_ID": world.occurrences[3],
            "ANNOTATION_ID": world.spare[3],
            "START": "3",
            "END": "5",
        },
    }


CURATION_SPEC = '{"parameters": {"metric": "class_counts"}}'


def _curation_world(root: Path) -> dict[str, Any]:
    summary = runpy.run_path(str(EXAMPLE))["main"](root)
    return {
        "root": root,
        "project_id": summary.project_id,
        "dataset_id": summary.dataset_id,
        "first_asset_id": min(summary.promoted_asset_ids, key=str),
        "before": snapshot(root),
    }


@contextmanager
def sdk_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    names = _curation_world(tmp_path / "ws")
    with WorkspaceService.open(names["root"]) as workspace:
        yield {**names, "workspace": workspace}


@contextmanager
def rest_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    root = tmp_path / "ws"
    names = _curation_world(root)
    with WorkspaceService.open(root) as workspace:
        secret = TokenService(workspace).create("examples").secret
    names["before"] = snapshot(root)
    with TestClient(
        served_app(root, dispatcher=InlineDispatcher()),
        headers={"Authorization": f"Bearer {secret}"},
    ) as client:
        yield {**names, "client": client}


@contextmanager
def terminal_dataset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    root = tmp_path / "ws"
    names = _curation_world(root)
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(root))
    folder = tmp_path / "cwd"
    folder.mkdir()
    assert f"`{CURATION_SPEC}`" in (REPO / "docs/content/curation.md").read_text(encoding="utf-8")
    (folder / "spec.json").write_text(CURATION_SPEC, encoding="utf-8")
    monkeypatch.chdir(folder)
    key = f"{names['first_asset_id']}/-"
    yield {
        **names,
        "folder": folder,
        "key": key,
        "variables": {"PROJECT": str(names["project_id"]), "ITEM_KEY": key},
    }


def run_python(fence: Fence, names: dict[str, Any]) -> None:
    code = compile(fence.body, fence.where, "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
    if not code.co_flags & inspect.CO_COROUTINE:
        exec(code, names)
        return

    async def go() -> None:
        async with Client(server) as session:
            names["session"] = session
            await eval(code, names)

    anyio.run(go)


def _expanded(line: str, variables: dict[str, str]) -> str:
    def value(match: re.Match[str]) -> str:
        name = match[1] or match[2]
        assert name in variables, f"the example uses ${name}, which its setup does not bind"
        return variables[name]

    return VARIABLE.sub(value, line)


def run_bash(fence: Fence, names: dict[str, Any]) -> None:
    for line in re.sub(r"\\\n\s*", " ", fence.body).split("\n"):
        tokens = shlex.split(_expanded(line, names["variables"]), comments=True)
        if not tokens:
            continue
        target = None
        if ">" in tokens:
            at = tokens.index(">")
            tokens, target = tokens[:at], tokens[at + 1]
        assert tokens[0] == "visionset", f"{fence.where}: only visionset commands run: {line!r}"
        result = runner.invoke(app, tokens[1:])
        assert result.exit_code == 0, f"{fence.where}: {line!r} exited {result.exit_code}"
        if target is not None:
            (names["folder"] / target).write_text(result.stdout, encoding="utf-8")


def sdk_wrote(names: dict[str, Any]) -> None:
    assert names["statuses"] == ["pending", "pending"]
    assert len(names["accepted"].written) == 2


def rest_wrote(names: dict[str, Any]) -> None:
    assert names["statuses"] == ["pending", "pending"]
    assert len(names["accepted"].json()["written"]) == 2


def cli_wrote(names: dict[str, Any]) -> None:
    proposed = json.loads((names["folder"] / "run.json").read_text(encoding="utf-8"))
    accepted = json.loads((names["folder"] / "accepted.json").read_text(encoding="utf-8"))
    assert [one["id"] for one in accepted["written"]] == [
        one["id"] for one in proposed["proposals"]["proposals"]
    ]
    assert len(accepted["written"]) == 2


def mcp_wrote(names: dict[str, Any]) -> None:
    assert names["statuses"] == ["pending", "pending"]
    assert len(names["accepted"]["written"]) == 2


def _reviewed_one(names: dict[str, Any], key: str) -> None:
    with WorkspaceService.open(names["root"]) as workspace:
        found = CurationViewService(workspace).show(names["project_id"], "every-class")
    assert found.items
    assert found.freshness is CurationFreshness.FRESH
    reviewed = [one.key for one in found.items if one.status is CurationItemStatus.REVIEWED]
    assert reviewed == [key]
    moved = changed(names["before"], snapshot(names["root"]))
    assert moved and all(table.startswith("curation_") for table in moved), moved


def curation_sdk_wrote(names: dict[str, Any]) -> None:
    shown = names["shown"]
    assert shown.freshness is CurationFreshness.FRESH
    _reviewed_one(names, shown.items[0].key)


def curation_answer_wrote(names: dict[str, Any]) -> None:
    shown = names["shown"]
    assert shown["freshness"] == "fresh"
    _reviewed_one(names, shown["items"][0]["key"])


def curation_cli_wrote(names: dict[str, Any]) -> None:
    shown = json.loads((names["folder"] / "pending.json").read_text(encoding="utf-8"))
    assert shown["freshness"] == "fresh"
    assert names["key"] in [one["key"] for one in shown["items"]]
    _reviewed_one(names, names["key"])


SETUPS: dict[str, tuple[Callable[..., Any], Callable[[dict[str, Any]], None]]] = {
    "sequence-sdk": (sdk_clip, sdk_wrote),
    "sequence-rest": (rest_clip, rest_wrote),
    "sequence-cli": (terminal_clip, cli_wrote),
    "sequence-mcp": (terminal_clip, mcp_wrote),
    "curation-sdk": (sdk_dataset, curation_sdk_wrote),
    "curation-rest": (rest_dataset, curation_answer_wrote),
    "curation-cli": (terminal_dataset, curation_cli_wrote),
    "curation-mcp": (terminal_dataset, curation_answer_wrote),
}
"""Example name -> the names it assumes, and what running it must have produced."""

EXAMPLES = marked()


def test_every_marked_example_has_a_setup_and_every_setup_an_example() -> None:
    assert set(EXAMPLES) == set(SETUPS)


@pytest.mark.parametrize("name", sorted(EXAMPLES))
def test_the_example_runs_as_written(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fence = EXAMPLES[name]
    setup, check = SETUPS[name]
    with setup(tmp_path, monkeypatch) as names:
        if fence.info == "bash":
            run_bash(fence, names)
        else:
            run_python(fence, names)
        check(names)
