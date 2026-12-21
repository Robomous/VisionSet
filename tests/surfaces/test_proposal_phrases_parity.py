"""A phrased proposal's origin records its phrases, and every door accepts it back (#1961).

Each door proposes with a phrase, then accepts the proposals with the origin it was
handed, so the phrases must survive that door's own origin input: a door that drops
them derives other ids and refuses its own proposals.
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
from tests.surfaces.test_pre_label_class_floors_parity import SCORE, _connection, _Pool
from tests.surfaces.test_pre_label_class_floors_parity import world as world  # noqa: PLC0414

import visionset.inference.proposals as proposals_module
from visionset.kernel.domain import AssetPrediction, BboxGeometry, PredictedRegion
from visionset.kernel.services import AnnotationService, TokenService, WorkspaceService

PHRASE = "traffic sign"

Outcome = tuple[Any, set[str], set[str]]
"""The origin's phrases, the ids proposed, and the ids the acceptance stored."""


class _PhrasedPool(_Pool):
    def predict(self, request: Any) -> Any:
        region = PredictedRegion(
            label=request.prompt.phrases[0],
            confidence=SCORE,
            geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
        )
        return (
            AssetPrediction(
                asset_id=target.asset_id, model_ref="acme/detector@abc123", regions=(region,)
            )
            for target in request.targets
        )


@pytest.fixture(autouse=True)
def _scripted_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proposals_module, "resident", lambda: _PhrasedPool())


def _stored(world: World) -> set[str]:
    assert world.job_id is not None
    with WorkspaceService.open(world.root) as workspace:
        return {
            str(one.id)
            for one in AnnotationService(workspace).for_asset(world.job_id, world.assets[0])
        }


def _outcome(world: World, proposed: dict[str, Any]) -> Outcome:
    return (
        proposed["origin"]["phrases"],
        {one["id"] for one in proposed["proposals"]},
        _stored(world),
    )


def _rest(world: World, connection: UUID) -> Outcome:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create("parity").secret
    base = f"/jobs/{world.job_id}/assets/{world.assets[0]}/proposals"
    with TestClient(
        served_app(world.root), headers={"Authorization": f"Bearer {secret}"}
    ) as client:
        response = client.post(
            base, json={"connection_id": str(connection), "phrases": {PHRASE: "sign"}}
        )
        assert response.status_code == 200, response.json()
        proposed = response.json()
        accepted = client.post(
            f"{base}/accept",
            json={"origin": proposed["origin"], "proposals": proposed["proposals"]},
        )
        assert accepted.status_code == 200, accepted.json()
    return _outcome(world, proposed)


def _cli(world: World, connection: UUID) -> Outcome:
    result = cli_run(
        world.root,
        *("inference", "propose", str(world.job_id), str(world.assets[0]), str(connection)),
        f"--phrase={PHRASE}=sign",
        "--json",
    )
    assert result.exit_code == 0, result.stdout
    proposed = json.loads(result.stdout)
    document = world.root.parent / "proposed.json"
    document.write_text(json.dumps(proposed), encoding="utf-8")
    accepted = cli_run(world.root, "inference", "accept", str(document), "--json")
    assert accepted.exit_code == 0, accepted.stdout
    return _outcome(world, proposed)


def _mcp(world: World, connection: UUID) -> Outcome:
    result = call(
        "propose_annotations",
        job_id=str(world.job_id),
        asset_id=str(world.assets[0]),
        connection=str(connection),
        phrases={PHRASE: "sign"},
    )
    proposed = result.structured_content
    assert proposed is not None and "error" not in proposed, proposed
    accepted = call(
        "accept_proposals",
        job_id=str(world.job_id),
        origin=proposed["origin"],
        proposals=proposed["proposals"],
    )
    assert accepted.structured_content is not None
    assert "error" not in accepted.structured_content, accepted.structured_content
    return _outcome(world, proposed)


DOORS: dict[str, Callable[[World, UUID], Outcome]] = {"rest": _rest, "cli": _cli, "mcp": _mcp}


@pytest.mark.parametrize("door", DOORS)
def test_a_phrased_proposal_is_accepted_under_the_id_its_phrases_derive(
    door: str, world: World
) -> None:
    phrases, proposed, stored = DOORS[door](world, _connection(world))

    assert phrases == {PHRASE: "sign"}
    assert len(proposed) == 1
    assert stored == proposed
