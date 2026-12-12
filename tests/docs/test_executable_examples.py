"""Documented examples that run, not only parse.

A Python fence directly below a ``<!-- runnable-example: NAME -->`` line is executed here, as
written, with the names its prose says it assumes bound to a synthetic clip in a fresh
workspace and a stand-in sequence model. Each name has one setup below, and every marker must
have one: a marker without a setup, or a setup no page uses any more, fails.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tests.docs._fences import REPO, Fence, extract_fences, tracked_markdown
from tests.fixtures.tracks import track_world
from tests.inference.test_propagation import Pool
from tests.server._api import api_workspace, served_app
from tests.server._jobs import InlineDispatcher

import visionset.inference.propagation as propagation_module
from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION
from visionset.kernel.domain import ConnectionType
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

MARKER = re.compile(r"^<!-- runnable-example: ([a-z0-9-]+) -->$")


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
            assert fence is not None and fence.info == "python", (
                f"{rel}:{number} marks no Python fence on the next line"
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


def sdk_wrote(names: dict[str, Any]) -> None:
    assert names["statuses"] == ["pending", "pending"]
    assert len(names["accepted"].written) == 2


def rest_wrote(names: dict[str, Any]) -> None:
    assert names["statuses"] == ["pending", "pending"]
    assert len(names["accepted"].json()["written"]) == 2


SETUPS: dict[str, tuple[Callable[..., Any], Callable[[dict[str, Any]], None]]] = {
    "sequence-sdk": (sdk_clip, sdk_wrote),
    "sequence-rest": (rest_clip, rest_wrote),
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
        code = compile(fence.body, fence.where, "exec")
        exec(code, names)
        check(names)
