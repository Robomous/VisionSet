"""Per-class confidence floors on proposals, met alike at REST, the CLI and MCP (#1757).

Each door proposes, then accepts the proposals unchanged with the origin it was
handed, so the floors must survive that door's own origin input as well.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call
from tests.server._api import served_app
from tests.surfaces._world import World
from tests.surfaces.test_pre_label_class_floors_parity import (
    SCORE,
    _connection,
    _Pool,
    _stored,
)
from tests.surfaces.test_pre_label_class_floors_parity import world as world  # noqa: PLC0414

import visionset.inference.proposals as proposals_module
from visionset.inference import DEFAULT_MINIMUM_CONFIDENCE
from visionset.kernel.services import TokenService, WorkspaceService

Outcome = tuple[str | None, Any, set[float | None]]
"""The refusal's code, the origin's two floors, and the floors the accepted labels record."""


@pytest.fixture(autouse=True)
def _scripted_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proposals_module, "resident", lambda: _Pool())


def _floors(origin: dict[str, Any]) -> tuple[Any, Any]:
    return origin["minimum_confidence"], origin["class_minimum_confidence"]


def _rest(world: World, connection: UUID, floors: dict[str, float]) -> Outcome:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create("parity").secret
    base = f"/jobs/{world.job_id}/assets/{world.assets[0]}/proposals"
    with TestClient(
        served_app(world.root), headers={"Authorization": f"Bearer {secret}"}
    ) as client:
        response = client.post(
            base, json={"connection_id": str(connection), "class_minimum_confidence": floors}
        )
        if response.status_code != 200:
            return response.json()["code"], None, _stored(world)
        proposed = response.json()
        if proposed["proposals"]:
            accepted = client.post(
                f"{base}/accept",
                json={"origin": proposed["origin"], "proposals": proposed["proposals"]},
            )
            assert accepted.status_code == 200, accepted.json()
    return None, _floors(proposed["origin"]), _stored(world)


def _cli(world: World, connection: UUID, floors: dict[str, float]) -> Outcome:
    options = [f"--class-minimum-confidence={name}={floor}" for name, floor in floors.items()]
    result = cli_run(
        world.root,
        *("inference", "propose", str(world.job_id), str(world.assets[0]), str(connection)),
        *options,
        "--json",
    )
    proposed = json.loads(result.stdout)
    if result.exit_code != 0:
        return proposed["error"]["code"], None, _stored(world)
    if proposed["proposals"]:
        document = world.root.parent / "proposed.json"
        document.write_text(json.dumps(proposed), encoding="utf-8")
        accepted = cli_run(world.root, "inference", "accept", str(document), "--json")
        assert accepted.exit_code == 0, accepted.stdout
    return None, _floors(proposed["origin"]), _stored(world)


def _mcp(world: World, connection: UUID, floors: dict[str, float]) -> Outcome:
    result = call(
        "propose_annotations",
        job_id=str(world.job_id),
        asset_id=str(world.assets[0]),
        connection=str(connection),
        class_minimum_confidence=floors,
    )
    if result.is_error:
        text = "".join(getattr(part, "text", "") for part in result.content)
        assert "class_minimum_confidence" in text and "less than or equal to 1" in text, text
        return "REJECTED", None, _stored(world)
    assert result.structured_content is not None
    proposed = result.structured_content
    if "error" in proposed:
        return proposed["error"]["code"], None, _stored(world)
    if proposed["proposals"]:
        accepted = call(
            "accept_proposals",
            job_id=str(world.job_id),
            origin=proposed["origin"],
            proposals=proposed["proposals"],
        )
        assert accepted.structured_content is not None
        assert "error" not in accepted.structured_content, accepted.structured_content
    return None, _floors(proposed["origin"]), _stored(world)


DOORS: dict[str, Callable[[World, UUID, dict[str, float]], Outcome]] = {
    "rest": _rest,
    "cli": _cli,
    "mcp": _mcp,
}


@pytest.mark.parametrize("door", DOORS)
def test_a_proposal_at_its_class_floor_is_accepted_recording_that_floor(
    door: str, world: World
) -> None:
    assert DOORS[door](world, _connection(world), {"sign": SCORE}) == (
        None,
        (DEFAULT_MINIMUM_CONFIDENCE, {"sign": SCORE}),
        {SCORE},
    )


@pytest.mark.parametrize("door", DOORS)
def test_a_proposal_below_its_class_floor_is_not_proposed_and_is_not_an_error(
    door: str, world: World
) -> None:
    assert DOORS[door](world, _connection(world), {"sign": 0.91}) == (
        None,
        (DEFAULT_MINIMUM_CONFIDENCE, {"sign": 0.91}),
        set(),
    )


@pytest.mark.parametrize("door", DOORS)
def test_a_class_the_schema_lacks_is_refused(door: str, world: World) -> None:
    assert DOORS[door](world, _connection(world), {"plane": 0.5}) == (
        "LABEL_CLASS_NOT_IN_SCHEMA",
        None,
        set(),
    )


def test_a_floor_outside_the_unit_range_is_refused_at_every_door(world: World) -> None:
    connection = _connection(world)
    assert _cli(world, connection, {"sign": 1.5}) == ("INVALID_CONFIDENCE_FLOOR", None, set())
    assert _rest(world, connection, {"sign": 1.5}) == ("INVALID_CONFIDENCE_FLOOR", None, set())
    assert _mcp(world, connection, {"sign": 1.5}) == ("REJECTED", None, set())
