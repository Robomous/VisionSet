"""A semantic-segmentation proposal is made and accepted the same way at REST, CLI and MCP.

The model is a real ``UperNetSegmenter`` over hand-written logits, served in place of the
resident pool; nothing is downloaded. A detect-only stand-in sits beside it in the same pool.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.fixtures.local_inference import require_local_inference
from tests.inference import test_upernet_semantic as upernet
from tests.inference.test_rfdetr_segmentation import lit
from tests.mcp._flow import call
from tests.server._api import served_app
from tests.surfaces._world import World, build

from visionset.inference import (
    DEFAULT_MINIMUM_CONFIDENCE,
    STUB_MODEL_ID,
    STUB_MULTI_FAMILY,
    STUB_MULTI_REVISION,
)
from visionset.inference import proposals as proposals_module
from visionset.inference.providers import resident
from visionset.kernel.domain import (
    AssetProgress,
    ConnectionSetupState,
    ConnectionType,
    InferenceConnection,
    MaskGeometry,
    ModelOrigin,
    Precision,
    Proposal,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    InferenceConnectionService,
    JobService,
    SchemaService,
    TokenService,
    WorkspaceService,
)

Document = dict[str, Any]
Outcome = tuple[str | None, Document | None]

SEMANTIC_MODEL = "openmmlab/upernet-convnext-tiny"
NATIVE = (24, 32)
EXPECTED = {
    "Floor": upernet.FLOOR_PIXELS,
    "wall": upernet.WALL_PIXELS,
    "person": upernet.PERSON,
}


class _Pools:
    """The scripted UperNet for the semantic connection, the real pool for any other."""

    def __init__(self) -> None:
        self.semantic = upernet._Pool(upernet.room_runner())
        self.other = resident()

    def _pool(self, connection: InferenceConnection) -> Any:
        return self.semantic if connection.model_id == SEMANTIC_MODEL else self.other

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> Any:
        return self._pool(connection).served(connection, workspace_root=workspace_root)

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> Any:
        return self._pool(connection).get(connection, workspace_root=workspace_root)


@pytest.fixture
def opened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    require_local_inference()
    world = build(tmp_path / "ws", "open")
    assert world.project_id is not None and world.batch_id is not None
    now = datetime(2026, 12, 1, tzinfo=UTC)
    with WorkspaceService.open(world.root) as workspace:
        SchemaService(workspace).create_version(
            world.project_id,
            [upernet.FLOOR, upernet.WALL_CLASS, upernet.PERSON_CLASS, upernet.TREE],
            allow_destructive=True,
        )
        BatchService(workspace).repin(world.batch_id, allow_destructive=True)
        InferenceConnectionService(workspace).create(
            "semantic",
            connection_type=ConnectionType.HTTP,
            model_id=SEMANTIC_MODEL,
            model_revision=upernet.PINNED[SEMANTIC_MODEL][0],
            endpoint_url="http://localhost:9",
        )
        with workspace.unit_of_work() as uow:
            uow.inference_connections.add(
                InferenceConnection(
                    name="detector",
                    connection_type=ConnectionType.LOCAL,
                    model_id=STUB_MODEL_ID,
                    model_revision=STUB_MULTI_REVISION,
                    device="cpu",
                    precision=Precision.FP32,
                    model_family=STUB_MULTI_FAMILY,
                    setup_state=ConnectionSetupState.READY,
                    origin=ModelOrigin.CUSTOM,
                    created_at=now,
                    updated_at=now,
                )
            )
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    pools = _Pools()
    monkeypatch.setattr(proposals_module, "resident", lambda: pools)
    return world


def _connection_id(world: World, name: str) -> str:
    with WorkspaceService.open(world.root) as workspace:
        return str(InferenceConnectionService(workspace).resolve(name).id)


def _rest(world: World) -> TestClient:
    with WorkspaceService.open(world.root) as workspace:
        tokens = TokenService(workspace)
        secret = tokens.create(f"parity-{len(tokens.list())}").secret
    return TestClient(served_app(world.root), headers={"Authorization": f"Bearer {secret}"})


def _rest_propose(world: World, connection: str, task: str | None) -> Outcome:
    body: Document = {"connection_id": _connection_id(world, connection)}
    if task is not None:
        body["task"] = task
    with _rest(world) as client:
        answer = client.post(f"/jobs/{world.job_id}/assets/{world.assets[0]}/proposals", json=body)
    if answer.status_code != 200:
        return answer.json()["code"], None
    return None, answer.json()


def _cli_propose(world: World, connection: str, task: str | None) -> Outcome:
    argv = ["inference", "propose", str(world.job_id), str(world.assets[0]), connection, "--json"]
    result = cli_run(world.root, *argv, *(["--task", task] if task else []))
    parsed = json.loads(result.stdout)
    if result.exit_code != 0:
        return parsed["error"]["code"], None
    return None, parsed


def _mcp_propose(world: World, connection: str, task: str | None) -> Outcome:
    arguments: Document = {
        "job_id": str(world.job_id),
        "asset_id": str(world.assets[0]),
        "connection": connection,
    }
    if task is not None:
        arguments["task"] = task
    result = call("propose_annotations", **arguments)
    assert not result.is_error and result.structured_content is not None
    if "error" in result.structured_content:
        return result.structured_content["error"]["code"], None
    return None, result.structured_content


def _rest_accept(world: World, document: Document, only: list[str]) -> Outcome:
    chosen = [one for one in document["proposals"] if one["id"] in only]
    url = f"/jobs/{world.job_id}/assets/{world.assets[0]}/proposals/accept"
    body = {"origin": document["origin"], "proposals": chosen, "intent": "reviewed"}
    with _rest(world) as client:
        answer = client.post(url, json=body)
    if answer.status_code != 200:
        return answer.json()["code"], None
    return None, answer.json()


def _cli_accept(world: World, document: Document, only: list[str]) -> Outcome:
    path = world.root.parent / "proposed.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    flags = [flag for one in only for flag in ("--only", one)]
    result = cli_run(world.root, "inference", "accept", str(path), *flags, "--reviewed", "--json")
    parsed = json.loads(result.stdout)
    if result.exit_code != 0:
        return parsed["error"]["code"], None
    return None, parsed


def _mcp_accept(world: World, document: Document, only: list[str]) -> Outcome:
    result = call(
        "accept_proposals",
        job_id=str(world.job_id),
        origin=document["origin"],
        proposals=[one for one in document["proposals"] if one["id"] in only],
        intent="reviewed",
    )
    assert not result.is_error and result.structured_content is not None
    if "error" in result.structured_content:
        return result.structured_content["error"]["code"], None
    return None, result.structured_content


DOORS: dict[str, tuple[Callable[..., Outcome], Callable[..., Outcome]]] = {
    "rest": (_rest_propose, _rest_accept),
    "cli": (_cli_propose, _cli_accept),
    "mcp": (_mcp_propose, _mcp_accept),
}


def _stored(world: World) -> tuple[list[Any], AssetProgress]:
    assert world.job_id is not None
    with WorkspaceService.open(world.root) as workspace:
        stored = AnnotationService(workspace).for_asset(world.job_id, world.assets[0])
        return stored, JobService(workspace).get(world.job_id).progress[world.assets[0]]


def _proposed(world: World, door: str, task: str | None = None) -> Document:
    refusal, document = DOORS[door][0](world, "semantic", task)
    assert refusal is None and document is not None
    return document


@pytest.mark.parametrize("door", DOORS)
def test_a_semantic_model_proposes_schema_classes_as_native_masks_and_writes_nothing(
    opened: World, door: str
) -> None:
    document = _proposed(opened, door)

    proposals = [Proposal.model_validate(one) for one in document["proposals"]]
    assert document["plan"]["prompt"] == "class_list"
    assert [one.label_class for one in proposals] == ["Floor", "wall", "person"]
    assert {one.task for one in proposals} == {"semantic"}
    for one in proposals:
        assert isinstance(one.geometry, MaskGeometry)
        assert one.geometry.size == NATIVE
        assert lit(one.geometry) == EXPECTED[one.label_class]
    assert _stored(opened) == ([], AssetProgress.UNANNOTATED)


@pytest.mark.parametrize("door", DOORS)
def test_the_semantic_task_asked_by_name_is_the_task_chosen_for_it(
    opened: World, door: str
) -> None:
    chosen = _proposed(opened, door)
    named = _proposed(opened, door, "semantic")

    def content(document: Document) -> list[tuple[Any, ...]]:
        return [
            (one["label_class"], one["task"], json.dumps(one["geometry"]))
            for one in document["proposals"]
        ]

    assert content(named) == content(chosen)
    assert (chosen["origin"]["task"], named["origin"]["task"]) == (None, "semantic")


@pytest.mark.parametrize("door", DOORS)
@pytest.mark.parametrize(
    ("connection", "task"),
    [("semantic", "detect"), ("semantic", "segment"), ("detector", "semantic")],
)
def test_a_task_the_model_has_no_offer_for_is_refused_with_its_code(
    opened: World, door: str, connection: str, task: str
) -> None:
    refusal, document = DOORS[door][0](opened, connection, task)

    assert (refusal, document) == ("UNSUPPORTED_TASK", None)
    assert _stored(opened) == ([], AssetProgress.UNANNOTATED)


@pytest.mark.parametrize("door", DOORS)
def test_a_chosen_subset_is_stored_with_the_proposals_identity_and_model_provenance(
    opened: World, door: str
) -> None:
    _, accept = DOORS[door]
    document = _proposed(opened, door)
    by_class = {one["label_class"]: one for one in document["proposals"]}
    chosen = [by_class["person"]["id"]]

    refusal, accepted = accept(opened, document, chosen)

    assert refusal is None and accepted is not None
    assert [one["id"] for one in accepted["written"]] == chosen
    stored, progress = _stored(opened)
    (person,) = stored
    assert progress is AssetProgress.ANNOTATED
    assert (str(person.id), person.label_class, person.provenance) == (
        chosen[0],
        "person",
        "model",
    )
    assert person.model_ref == document["origin"]["model_ref"]
    assert person.inference.model_dump(mode="json") == {
        "model_id": SEMANTIC_MODEL,
        "model_revision": upernet.PINNED[SEMANTIC_MODEL][0],
        "task": "semantic",
        "prompt": "class_list",
        "runtime": "http",
        "minimum_confidence": DEFAULT_MINIMUM_CONFIDENCE,
        "components": [],
    }
    assert isinstance(person.geometry, MaskGeometry)
    assert person.geometry.size == NATIVE
    assert lit(person.geometry) == upernet.PERSON

    rest = [one["id"] for one in document["proposals"] if one["id"] not in chosen]
    refusal, later = accept(opened, document, [one["id"] for one in document["proposals"]])
    assert refusal is None and later is not None
    assert (sorted(one["id"] for one in later["written"]), later["already_accepted"]) == (
        sorted(rest),
        1,
    )
    assert {str(one.id) for one in _stored(opened)[0]} == {
        one["id"] for one in document["proposals"]
    }


@pytest.mark.parametrize("door", DOORS)
def test_an_asset_stays_unwritten_when_a_chosen_proposal_was_edited(
    opened: World, door: str
) -> None:
    document = _proposed(opened, door)
    first, second, _ = document["proposals"]
    edited = {**document, "proposals": [first, {**second, "confidence": 0.5}]}

    refusal, accepted = DOORS[door][1](opened, edited, [first["id"], second["id"]])

    assert (refusal, accepted) == ("PROPOSAL_MISMATCH", None)
    assert _stored(opened) == ([], AssetProgress.UNANNOTATED)


def test_every_door_proposes_the_same_proposals(opened: World) -> None:
    ids = {door: [one["id"] for one in _proposed(opened, door)["proposals"]] for door in DOORS}

    assert ids["rest"] == ids["cli"] == ids["mcp"]
    assert UUID(ids["rest"][0])
