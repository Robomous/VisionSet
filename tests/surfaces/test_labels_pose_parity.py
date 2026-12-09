"""A detector-to-pose proposal is made and accepted the same way at every door that offers it.

The detector and the pose estimator are the scripted pair of #1613's per-surface tests, served
in place of the resident pool; the connections are the stub's, found by name in whatever
workspace a surface was handed.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from tests.inference._scripted_pose import (
    PERSON_BOX,
    Detector,
    person_class,
    reordered_person,
)
from tests.inference.test_pose_pipeline import PosePool
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._world import World
from tests.surfaces.families.labels import REST_AND_AGENTS
from tests.surfaces.test_cross_surface_parity import run_scenario

from visionset.inference import STUB_FAMILY, STUB_MODEL_ID, STUB_TEXT_FAMILY, STUB_TEXT_REVISION
from visionset.kernel.domain import (
    ConnectionSetupState,
    ConnectionType,
    InferenceConnection,
    LabelClass,
    ModelOrigin,
    Precision,
)
from visionset.kernel.services import BatchService, SchemaService, WorkspaceService

DETECTOR = "words"
ESTIMATOR = "poses"


class _NamedPool(PosePool):
    """`PosePool` finds its detector by id; every surface's workspace has its own ids."""

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> Any:
        self.detector_id = connection.id if connection.name == DETECTOR else self.detector_id
        return super().served(connection, workspace_root=workspace_root)

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> Any:
        self.detector_id = connection.id if connection.name == DETECTOR else self.detector_id
        return super().get(connection, workspace_root=workspace_root)


@pytest.fixture(autouse=True)
def _scripted_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    pool = _NamedPool(Detector("00000000-0000-0000-0000-000000000001"), regions=PERSON_BOX)  # type: ignore[arg-type]
    monkeypatch.setattr("visionset.inference.pose_pipeline.resident", lambda: pool)


def _pair(person: dict[str, Any]) -> Any:
    def prepare(world: World) -> None:
        assert world.project_id is not None and world.batch_id is not None
        now = datetime(2026, 12, 1, tzinfo=UTC)
        with WorkspaceService.open(world.root) as workspace:
            SchemaService(workspace).create_version(
                world.project_id, [LabelClass.model_validate(person)], allow_destructive=True
            )
            BatchService(workspace).repin(world.batch_id, allow_destructive=True)
            with workspace.unit_of_work() as uow:
                for name, revision, family in (
                    (DETECTOR, STUB_TEXT_REVISION, STUB_TEXT_FAMILY),
                    (ESTIMATOR, "stub", STUB_FAMILY),
                ):
                    added = uow.inference_connections.add(
                        InferenceConnection(
                            name=name,
                            connection_type=ConnectionType.LOCAL,
                            model_id=STUB_MODEL_ID,
                            model_revision=revision,
                            device="cpu",
                            precision=Precision.FP32,
                            model_family=family,
                            setup_state=ConnectionSetupState.READY,
                            origin=ModelOrigin.CUSTOM,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                    world.named["connection" if name == DETECTOR else "pose"] = added.id

    return prepare


PROPOSE = Scenario(
    "pose-propose",
    "open",
    "proposal_propose",
    {"second": "pose"},
    REST_AND_AGENTS,
    prepare=_pair(person_class()),
)
ACCEPT = Scenario(
    "pose-accept",
    "open",
    "proposal_accept",
    {"second": "pose", "intent": "reviewed"},
    ALL,
    prepare=_pair(person_class()),
)
MISMATCH = Scenario(
    "pose-skeleton-mismatch",
    "open",
    "proposal_propose",
    {"second": "pose"},
    REST_AND_AGENTS,
    prepare=_pair(reordered_person()),
    refusal="KEYPOINT_SKELETON_MISMATCH",
)


def _run(scenario: Scenario, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    outcomes = run_scenario(scenario, tmp_path, monkeypatch)
    reference = next(iter(outcomes.values()))
    for name, outcome in outcomes.items():
        assert outcome == reference, f"{name} differs"
    assert set(outcomes) == set(scenario.surfaces)
    return reference


def test_every_door_proposes_the_same_person_with_both_stages_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = _run(PROPOSE, tmp_path, monkeypatch)["ok"]

    (proposal,) = done["proposals"]
    assert (proposal["label_class"], proposal["geometry"]["type"]) == ("person", "keypoints")
    assert [(c["connection_id"], c["component"]["role"]) for c in done["origin"]["components"]] == [
        ("<connection>", "detector"),
        ("<pose>", "pose_estimator"),
    ]


def test_every_door_stores_the_person_under_the_proposed_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = _run(ACCEPT, tmp_path, monkeypatch)["ok"]

    (written,) = done["written"]
    assert [one["id"] for one in done["stored"]["annotations"]] == [written["id"]]
    assert [one["role"] for one in written["inference"]["components"]] == [
        "detector",
        "pose_estimator",
    ]
    assert done["stored"]["progress"] == ["annotated", "unannotated", "unannotated"]


def test_every_door_refuses_a_skeleton_the_model_does_not_share(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refused = _run(MISMATCH, tmp_path, monkeypatch)["refused"]

    assert refused["code"] == "KEYPOINT_SKELETON_MISMATCH"
