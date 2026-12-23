"""The pre-label route: refusals before a job exists, and the launch-and-poll 202.

`tests/inference/test_prelabel.py` owns what a run actually writes; this is the
wire's own business — the status, the code a client branches on, and that a
refusal never leaves a row in the queue.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.endpoint import serving_endpoint
from tests.fixtures.media import write_image
from tests.server._api import api_client
from tests.server._flow import batch_from_ingest, project_with_schema
from tests.server._jobs import InlineDispatcher, ManualDispatcher

import visionset.inference.readiness as readiness_module
from visionset.inference import PreLabelOutcome
from visionset.inference import prelabel_run as prelabel_run_module
from visionset.inference import providers as providers_module
from visionset.inference import weights as weights_module
from visionset.inference.families import produces_of
from visionset.inference.registry import capabilities, registered
from visionset.jobs import prelabel as prelabel_handler
from visionset.kernel.adapters.process_owner import owner_tag
from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    BackgroundJob,
    BackgroundJobState,
    DownloadSize,
    GeometryType,
    ModelCapability,
)
from visionset.kernel.services import WorkspaceService
from visionset.server.routes import inference as inference_routes

#: A plain box class with no required attribute, so it is exactly what
#: `detectable_classes` admits — unlike `_flow.SIGN`, whose required `occluded`
#: is the other refusal this suite proves.
DETECTABLE = {"name": "sign", "geometries": ["bbox"]}
#: A box class demanding an attribute a model's answer never carries.
#: Nothing here admits `bbox`, so a schema of only this has nowhere for a
#: detection to land.
POLYGON_ONLY = {"name": "lane", "geometries": ["polygon"]}
#: A whole-image tag class: the one shape a classify-only family answers in.
TAG_ONLY = {"name": "night", "geometries": ["classification_tag"]}
#: A box class failing both tests at once: no `bbox` among its geometries *and*
#: an attribute it demands. Neither reason alone is the whole answer for it.
DOUBLY_EXCLUDED = {
    "name": "crossing",
    "geometries": ["polygon"],
    "attributes": [{"name": "painted", "kind": "boolean", "required": True}],
}
#: The ordinary schema — some classes a box can be written as, some not. The
#: partial case the plan exists for, since the total one is already refused.
MIXED = [DETECTABLE, POLYGON_ONLY, DOUBLY_EXCLUDED, {"name": "post", "geometries": ["bbox"]}]

FETCHED_BYTES = 4_000_000_000

#: Every family this build's drivers answer words for, with the shapes each
#: declares — what a selection is checked against, read off the registry so a
#: driver that starts producing a second shape is covered without an edit here.
TEXT_DETECT_FAMILIES: list[tuple[str, frozenset[GeometryType]]] = sorted(
    (family, produces_of(family, prompt=ModelCapability.TEXT_DETECT))
    for family, prompts in capabilities(registered().providers).items()
    if ModelCapability.TEXT_DETECT in prompts
)


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture(autouse=True)
def _local_setup_is_faked(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let a connection reach `ready` and declare a family, on no network and no extra.

    Three seams, all of them already this suite's precedent in
    `tests/server/test_inference.py`: the install check on both routes that make
    one — the weight download and pre-labeling itself — and the download's own
    runtime check, the transfer, and the size lookup a create form reads before
    anybody commits to a download.
    """
    monkeypatch.setattr(inference_routes, "require_local_inference", lambda: None)
    monkeypatch.setattr(readiness_module, "require_local_inference", lambda: None)
    monkeypatch.setattr(providers_module, "require", lambda: None)
    monkeypatch.setattr(providers_module, "family_of", lambda connection: connection.model_family)
    monkeypatch.setattr(weights_module, "download", lambda connection, *, on_bytes=None: None)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    monkeypatch.setattr(
        weights_module,
        "download_size",
        lambda model_id, model_revision: DownloadSize(
            model_id=model_id,
            model_revision=model_revision,
            total_bytes=FETCHED_BYTES,
            file_count=2,
        ),
    )


def _connection(
    client: TestClient,
    runner: InlineDispatcher | ManualDispatcher,
    monkeypatch: pytest.MonkeyPatch,
    *,
    family: str,
    capability: str,
    also: tuple[str, ...] = (),
) -> str:
    """A `ready` local connection whose model declares ``capability``, then ``also``.

    `fetch_weights` reads the config the moment the transfer finishes and
    records what it found on the same row — so the family this test wants has
    to be in place *before* the download runs, not after. Faked here rather
    than left real for `test_inference.py`'s reason: the real read needs the
    optional runtime this environment does not carry.

    ``runner.wait()`` rather than relying on ``wake()`` alone: a
    ``ManualDispatcher`` only counts a wake, so a caller that needs the
    connection genuinely `ready` before it goes on has to ask for the run
    itself, the way ``batch_from_ingest`` already does for an ingest.
    """
    monkeypatch.setattr(weights_module, "family_of", lambda *_, **__: family)
    body: dict[str, Any] = {
        "name": f"c-{uuid4().hex[:8]}",
        "connection_type": "local",
        "model_id": f"some/{family}",
        "model_revision": "v1",
        "device": "cpu",
        "precision": "fp32",
    }
    made = client.post("/inference/connections", json=body).json()
    connection_id = made["id"]
    queued = client.post(f"/inference/connections/{connection_id}/download")
    assert queued.status_code == 202, queued.text
    runner.wait()
    got = client.get(f"/inference/connections/{connection_id}").json()
    assert got["setup_state"] == "ready", got
    assert got["capabilities"] == [capability, *also], got
    return str(connection_id)


def _pre_label_job_count(client: TestClient) -> int:
    """How many pre-label jobs this workspace has ever queued.

    Not `total` from the listing: an ingest and a connection download both
    queue jobs of their own kind on the way to a batch this suite can use, so a
    caller proving *this* refusal created no job has to count its own kind.
    """
    items = client.get("/background-jobs").json()["items"]
    return sum(1 for item in items if item["type"] == "annotation.pre_label")


@dataclass(frozen=True)
class OpenBatch:
    project_id: str
    id: str
    connection_id: str
    #: The batch's first annotation job — empty for a batch nobody has approved,
    #: which has no jobs to name.
    job_id: str = ""


def _open_batch(
    client: TestClient,
    runner: InlineDispatcher | ManualDispatcher,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    classes: list[dict[str, Any]],
    family: str = "grounding-dino",
    capability: str = "text_detect",
) -> OpenBatch:
    """A batch open for annotation, pinned to ``classes``, paired with a
    text-detect connection ready to answer it."""
    project_id = project_with_schema(client, classes=classes)
    batch_id = batch_from_ingest(client, runner, tmp_path, project_id, images=3)
    connection_id = _connection(client, runner, monkeypatch, family=family, capability=capability)
    assert client.post(f"/batches/{batch_id}/approve").status_code == 200
    assert client.post(f"/batches/{batch_id}/start").status_code == 200
    return OpenBatch(
        project_id=project_id,
        id=batch_id,
        connection_id=connection_id,
        job_id=client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"],
    )


@pytest.fixture()
def in_annotation_batch(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> OpenBatch:
    return _open_batch(client, runner, tmp_path, monkeypatch, classes=[DETECTABLE])


@pytest.fixture()
def draft_batch(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> OpenBatch:
    project_id = project_with_schema(client, classes=[DETECTABLE])
    batch_id = batch_from_ingest(client, runner, tmp_path, project_id, images=3)
    connection_id = _connection(
        client, runner, monkeypatch, family="grounding-dino", capability="text_detect"
    )
    return OpenBatch(project_id=project_id, id=batch_id, connection_id=connection_id)


@pytest.fixture()
def polygon_only_batch(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> OpenBatch:
    return _open_batch(client, runner, tmp_path, monkeypatch, classes=[POLYGON_ONLY])


@pytest.fixture()
def mixed_batch(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> OpenBatch:
    """A schema a run can partly ask for — two classes in, two left out."""
    return _open_batch(client, runner, tmp_path, monkeypatch, classes=MIXED)


@pytest.fixture()
def approved_batch(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> OpenBatch:
    """Approved but not started — wrong for `pre_label` on batch state alone."""
    project_id = project_with_schema(client, classes=[DETECTABLE])
    batch_id = batch_from_ingest(client, runner, tmp_path, project_id, images=3)
    connection_id = _connection(
        client, runner, monkeypatch, family="grounding-dino", capability="text_detect"
    )
    assert client.post(f"/batches/{batch_id}/approve").status_code == 200
    return OpenBatch(project_id=project_id, id=batch_id, connection_id=connection_id)


@pytest.fixture()
def segmenter_connection(
    client: TestClient, runner: InlineDispatcher, monkeypatch: pytest.MonkeyPatch
) -> str:
    return _connection(
        client,
        runner,
        monkeypatch,
        family="visionset_stub",
        capability="point_suggest",
        also=("box_suggest",),
    )


@pytest.fixture
def pose_connection(
    client: TestClient, runner: InlineDispatcher, monkeypatch: pytest.MonkeyPatch
) -> str:
    return _connection(client, runner, monkeypatch, family="rtmpose", capability="box_suggest")


# --- the happy path -------------------------------------------------------------


def test_a_batch_launch_answers_202_and_the_batch_remembers_its_run(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    """A dialog reopened holding no job id can still say what happened.

    The launch has no real weights behind it here, so the run settles `failed`.
    """
    unrun = client.get(f"/batches/{in_annotation_batch.id}").json()
    assert "pre_label" in unrun["allowed_actions"]
    assert unrun["pre_label_run"] is None

    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "minimum_confidence": 0.35},
    )

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["total"] == 1
    (launched,) = body["items"]
    assert launched["job"]["type"] == "annotation.pre_label"
    assert launched["annotation_job_id"] == in_annotation_batch.job_id
    assert launched["batch_id"] == in_annotation_batch.id
    assert launched["joined"] is False

    run = client.get(f"/batches/{in_annotation_batch.id}").json()["pre_label_run"]
    assert run["job_id"] == launched["job"]["id"]
    assert run["state"] == "failed"
    assert run["error"]
    assert run["annotations_replaced"] is None
    assert run["assets_protected"] is None
    listing = client.get(f"/projects/{in_annotation_batch.project_id}/batches").json()
    row = next(item for item in listing["items"] if item["id"] == in_annotation_batch.id)
    assert row["pre_label_run"] == run


def test_a_job_launch_answers_202_points_at_the_job_and_is_remembered(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.post(
        f"/jobs/{in_annotation_batch.job_id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "minimum_confidence": 0.35},
    )

    assert response.status_code == 202, response.text
    launched = response.json()
    assert response.headers["location"] == f"/background-jobs/{launched['id']}"
    job = client.get(f"/jobs/{in_annotation_batch.job_id}").json()
    assert job["pre_label_run"]["job_id"] == launched["id"]
    assert job["pre_label_run"]["annotation_job_id"] == in_annotation_batch.job_id
    listed = client.get(f"/batches/{in_annotation_batch.id}/jobs").json()["items"][0]
    assert listed["pre_label_run"]["job_id"] == launched["id"]


def test_a_finished_job_stops_declaring_pre_label_and_is_refused(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    job_id = in_annotation_batch.job_id
    assert "pre_label" in client.get(f"/jobs/{job_id}").json()["allowed_actions"]
    for asset in client.get(f"/batches/{in_annotation_batch.id}/assets").json()["items"]:
        client.put(f"/jobs/{job_id}/assets/{asset['id']}/progress", json={"progress": "skipped"})
    assert client.post(f"/jobs/{job_id}/start").status_code == 200
    assert client.post(f"/jobs/{job_id}/complete").status_code == 200

    assert "pre_label" not in client.get(f"/jobs/{job_id}").json()["allowed_actions"]
    response = client.post(
        f"/jobs/{job_id}/pre-label", json={"connection_id": in_annotation_batch.connection_id}
    )

    assert response.status_code == 409
    assert response.json()["code"] == "JOB_FINISHED"
    assert _pre_label_job_count(client) == 0


# --- the batch remembers the run, after the page that launched it is gone --------


def _faking_the_run(monkeypatch: pytest.MonkeyPatch, captured: dict[str, Any]) -> None:
    """Stand in for `visionset.inference.pre_label` where the handler calls it, so a
    launch settles `succeeded` with a known outcome and records what it was asked."""

    def fake_pre_label(workspace: object, **kwargs: Any) -> PreLabelOutcome:
        captured.update(kwargs)
        return PreLabelOutcome(
            assets_considered=2,
            assets_labeled=2,
            annotations_written=2,
            model_ref="acme/detector@abc123",
            annotations_replaced=2,
            assets_protected=1,
        )

    monkeypatch.setattr(prelabel_handler, "pre_label", fake_pre_label)


def test_the_replace_flag_and_the_selection_reach_the_run_and_default_to_neither(
    client: TestClient, in_annotation_batch: OpenBatch, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, Any] = {}
    _faking_the_run(monkeypatch, captured)

    plain = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id},
    )
    assert plain.status_code == 202, plain.text
    assert captured["replace_model_labels"] is False
    assert captured["geometries"] is None

    selected = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "geometries": ["bbox"]},
    )
    assert selected.status_code == 202, selected.text
    assert captured["geometries"] == frozenset({GeometryType.BBOX})

    flagged = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "replace_model_labels": True},
    )
    assert flagged.status_code == 202, flagged.text
    flagged_row = flagged.json()["items"][0]["job"]["id"]
    assert flagged_row != plain.json()["items"][0]["job"]["id"]
    assert captured["replace_model_labels"] is True

    run = client.get(f"/batches/{in_annotation_batch.id}").json()["pre_label_run"]
    assert run["job_id"] == flagged_row
    assert run["state"] == "succeeded"
    assert run["annotations_replaced"] == 2
    assert run["assets_protected"] == 1


# --- refusals, and that none of them creates a job -------------------------------


# --- the plan a launch would run -------------------------------------------------


def test_the_plan_names_the_prompt_the_shapes_and_every_class_left_out_of_it(
    client: TestClient, mixed_batch: OpenBatch
) -> None:
    """Both lists, in the schema's own order, and both reasons where both hold.

    `crossing` carries two: told only that it admits no box, somebody adds one
    and watches it stay absent.
    """
    assert client.get(f"/batches/{mixed_batch.id}/pre-label").status_code == 422

    response = client.get(
        f"/batches/{mixed_batch.id}/pre-label",
        params={"connection_id": mixed_batch.connection_id},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["schema_version"] == 1
    assert body["produces"] == ["bbox"]
    assert body["asked_classes"] == ["sign", "post"]
    assert body["excluded_classes"] == [
        {"name": "lane", "reasons": ["no_producible_geometry"], "conflicts_with": []},
        {
            "name": "crossing",
            "reasons": ["no_producible_geometry", "required_attribute"],
            "conflicts_with": [],
        },
    ]
    assert _pre_label_job_count(client) == 0


def test_a_model_producing_two_shapes_is_planned_and_launched_by_its_own_set(
    client: TestClient,
    runner: InlineDispatcher,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A polygon-only pin is accepted by a model that also produces polygons, until
    boxes alone are selected and the same pin has nowhere to hold an answer."""
    batch = _open_batch(
        client,
        runner,
        tmp_path,
        monkeypatch,
        classes=[POLYGON_ONLY],
        family="text_detect",
        capability="text_detect",
    )

    plan = client.get(
        f"/batches/{batch.id}/pre-label",
        params={"connection_id": batch.connection_id},
    )
    assert plan.status_code == 200, plan.text
    body = plan.json()
    assert body["produces"] == ["bbox", "polygon"]
    assert body["asked_classes"] == [POLYGON_ONLY["name"]]
    assert body["excluded_classes"] == []

    narrowed = _launch(client, batch.project_id, batch.connection_id, geometries=["bbox"])
    assert narrowed.status_code == 409, narrowed.text
    assert narrowed.json()["code"] == "SCHEMA_HAS_NO_DETECTABLE_CLASS"
    assert "a box can be written as" in narrowed.json()["message"]
    assert _pre_label_job_count(client) == 0

    launched = _launch(client, batch.project_id, batch.connection_id)
    assert launched.status_code == 202, launched.text
    assert [item["batch_id"] for item in launched.json()["items"]] == [batch.id]
    assert _pre_label_job_count(client) == 1


def test_a_plan_and_every_launch_refuse_a_connection_on_the_same_terms(
    client: TestClient,
    in_annotation_batch: OpenBatch,
    segmenter_connection: str,
    pose_connection: str,
) -> None:
    """Reading a plan and then pressing its launch gets one set of answers, and no job.

    A connection without weights is told that rather than that it answers places:
    `setup_state` is checked before the capability read, which is empty until then.
    """
    unasked = client.post(
        "/inference/connections",
        json={
            "name": "remote-detector",
            "connection_type": "http",
            "model_id": "acme/detector",
            "model_revision": "v1",
            "endpoint_url": "https://example.invalid/predict",
        },
    ).json()["id"]
    refusals: list[tuple[str, int, str, tuple[str, ...]]] = [
        (segmenter_connection, 422, "UNSUPPORTED_PROMPT", ()),
        (
            pose_connection,
            422,
            "UNSUPPORTED_PROMPT",
            ("detector and pose model pair", "pose_connection_id"),
        ),
        # REST keeps the kernel's own action name; only MCP speaks in tool names.
        (
            _not_set_up(client),
            409,
            "INFERENCE_CONNECTION_NOT_SET_UP",
            ("run its download_weights action first",),
        ),
        (unasked, 409, "INFERENCE_CONNECTION_NOT_SET_UP", ("test_endpoint",)),
        (str(uuid4()), 404, "INFERENCE_CONNECTION_NOT_FOUND", ()),
    ]

    for connection_id, status, code, said in refusals:
        for response in (
            client.get(
                f"/batches/{in_annotation_batch.id}/pre-label",
                params={"connection_id": connection_id},
            ),
            client.post(
                f"/batches/{in_annotation_batch.id}/pre-label",
                json={"connection_id": connection_id},
            ),
            _launch(client, in_annotation_batch.project_id, connection_id),
        ):
            assert response.status_code == status, response.text
            assert response.json()["code"] == code
            assert response.json()["message"]
            for phrase in said:
                assert phrase in response.json()["message"]
    assert _pre_label_job_count(client) == 0


def test_a_schema_with_no_box_class_is_refused_by_the_plan_and_every_launch(
    client: TestClient, polygon_only_batch: OpenBatch
) -> None:
    """Impossible, not merely unproductive, so the plan refuses rather than answering
    an empty prompt; the project-wide launch is refused whole and names the batch."""
    target = f"/batches/{polygon_only_batch.id}/pre-label"
    connection = {"connection_id": polygon_only_batch.connection_id}
    lanes = client.get(f"/batches/{polygon_only_batch.id}").json()["name"]

    plan = client.get(target, params=connection)
    launch = client.post(target, json=connection)
    project = _launch(client, polygon_only_batch.project_id, polygon_only_batch.connection_id)

    for response in (plan, launch, project):
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "SCHEMA_HAS_NO_DETECTABLE_CLASS"
        assert response.json()["message"]
    assert f"batch {lanes!r}" in project.json()["message"]
    assert _pre_label_job_count(client) == 0


def test_the_plan_of_a_draft_is_provisional_and_every_launch_of_it_is_refused(
    client: TestClient, draft_batch: OpenBatch
) -> None:
    target = f"/batches/{draft_batch.id}/pre-label"
    connection = {"connection_id": draft_batch.connection_id}
    assert "pre_label" not in client.get(f"/batches/{draft_batch.id}").json()["allowed_actions"]

    plan = client.get(target, params=connection)
    unready = client.get(target, params={"connection_id": _not_set_up(client)})
    launch = client.post(target, json=connection)
    named = _launch(
        client, draft_batch.project_id, draft_batch.connection_id, batch_ids=[draft_batch.id]
    )
    whole = _launch(client, draft_batch.project_id, draft_batch.connection_id)

    assert plan.status_code == 200, plan.text
    assert (plan.json()["asked_classes"], plan.json()["schema_pinned"]) == (["sign"], False)
    assert unready.status_code == 409
    assert unready.json()["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
    for response in (launch, named, whole):
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "BATCH_NOT_IN_ANNOTATION"
        assert response.json()["message"]
    assert "no batch open for annotation" in whole.json()["message"]
    assert client.get(f"/batches/{draft_batch.id}").json()["state"] == "draft"
    assert _pre_label_job_count(client) == 0


def test_an_approved_batch_plans_from_its_pin_and_refuses_the_connection_before_its_state(
    client: TestClient, approved_batch: OpenBatch, segmenter_connection: str
) -> None:
    """The connection's refusal wins over the batch state, the order `pre_label` itself
    checks in, so REST and MCP never disagree about which reason a caller gets back."""
    plan = client.get(
        f"/batches/{approved_batch.id}/pre-label",
        params={"connection_id": approved_batch.connection_id},
    )
    launch = client.post(
        f"/batches/{approved_batch.id}/pre-label",
        json={"connection_id": segmenter_connection},
    )

    assert plan.status_code == 200, plan.text
    assert (plan.json()["schema_version"], plan.json()["schema_pinned"]) == (1, True)
    assert launch.status_code == 422
    assert launch.json()["code"] == "UNSUPPORTED_PROMPT"
    assert _pre_label_job_count(client) == 0


def _completed(client: TestClient, batch: OpenBatch) -> None:
    for asset in client.get(f"/batches/{batch.id}/assets").json()["items"]:
        client.put(
            f"/jobs/{batch.job_id}/assets/{asset['id']}/progress", json={"progress": "skipped"}
        )
    assert client.post(f"/jobs/{batch.job_id}/start").status_code == 200
    assert client.post(f"/jobs/{batch.job_id}/complete").status_code == 200
    assert client.post(f"/batches/{batch.id}/complete").status_code == 200


def _not_set_up(client: TestClient) -> str:
    made = client.post(
        "/inference/connections",
        json={
            "name": f"c-{uuid4().hex[:8]}",
            "connection_type": "local",
            "model_id": "some/grounding-dino",
            "model_revision": "v1",
            "device": "cpu",
            "precision": "fp32",
        },
    ).json()
    return str(made["id"])


def test_a_plan_refuses_the_batch_before_a_connection_without_weights(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    connections = (in_annotation_batch.connection_id, _not_set_up(client))
    _completed(client, in_annotation_batch)

    for connection in connections:
        params = {"connection_id": connection}
        unknown = client.get(f"/batches/{uuid4()}/pre-label", params=params)
        assert (unknown.status_code, unknown.json()["code"]) == (404, "BATCH_NOT_FOUND")
        completed = client.get(f"/batches/{in_annotation_batch.id}/pre-label", params=params)
        assert (completed.status_code, completed.json()["code"]) == (
            409,
            "BATCH_NOT_IN_ANNOTATION",
        )


def test_an_unknown_batch_is_not_found(client: TestClient) -> None:
    response = client.post(f"/batches/{uuid4()}/pre-label", json={"connection_id": str(uuid4())})

    assert response.status_code == 404


def test_a_launch_the_wire_or_the_model_cannot_hold_is_refused_before_a_job_exists(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    target = f"/batches/{in_annotation_batch.id}/pre-label"
    connection = {"connection_id": in_annotation_batch.connection_id}
    project = f"/projects/{in_annotation_batch.project_id}/batches/pre-label"

    for path, extra, code in (
        (target, {"minimum_confidence": 1.5}, "VALIDATION_ERROR"),
        (target, {"replace": True}, "VALIDATION_ERROR"),
        (target, {"geometries": []}, "VALIDATION_ERROR"),
        (target, {"geometries": ["polygon"]}, "GEOMETRY_NOT_PRODUCED"),
        (project, {"batch_id": "x"}, "VALIDATION_ERROR"),
        (project, {"geometries": ["polygon"]}, "GEOMETRY_NOT_PRODUCED"),
    ):
        response = client.post(path, json={**connection, **extra})
        assert response.status_code == 422, response.text
        assert response.json()["code"] == code
    empty = client.post(project, json={**connection, "batch_ids": []})
    assert empty.status_code == 409, empty.text
    assert empty.json()["code"] == "BATCH_NOT_IN_ANNOTATION"
    assert "no batch named" in empty.json()["message"]
    plan = client.get(target, params={**connection, "geometries": ["polygon"]})
    assert plan.status_code == 422, plan.text
    assert plan.json()["code"] == "GEOMETRY_NOT_PRODUCED"
    assert "a polygon" in plan.json()["message"]
    assert "a box" in plan.json()["message"]
    assert _pre_label_job_count(client) == 0


def test_an_http_connection_that_answers_words_is_not_gated_on_the_local_runtime(
    client: TestClient, in_annotation_batch: OpenBatch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The runtime gate is about a model that would load *here*; an endpoint loads nothing here."""

    def _never() -> None:
        raise AssertionError("the local runtime must not be demanded for an http connection")

    monkeypatch.setattr(readiness_module, "require_local_inference", _never)
    with serving_endpoint(capability="text_detect") as endpoint:
        made = client.post(
            "/inference/connections",
            json={
                "name": "remote-detector",
                "connection_type": "http",
                "model_id": "acme/detector",
                "model_revision": "v1",
                "endpoint_url": endpoint.url,
            },
        ).json()
        client.post(f"/inference/connections/{made['id']}/test-endpoint")
        response = client.post(
            f"/batches/{in_annotation_batch.id}/pre-label",
            json={"connection_id": made["id"]},
        )
    assert response.status_code == 202, response.text


# --- the project-wide launch ---------------------------------------------------


def _more_stills(
    tmp_path: Path, *, count: int, first_seed: int
) -> list[tuple[str, tuple[str, bytes, str]]]:
    """Multipart parts whose bytes differ from ``image_parts``'s: a second ingest of the
    same seeds would dedupe onto the first batch's assets."""
    return [
        (
            "files",
            (
                f"more-{index}.png",
                write_image(tmp_path / f"more-{index}.png", seed=first_seed + index).read_bytes(),
                "image/png",
            ),
        )
        for index in range(count)
    ]


def _another_open_batch(
    client: TestClient,
    runner: InlineDispatcher | ManualDispatcher,
    tmp_path: Path,
    project_id: str,
    *,
    first_seed: int = 100,
) -> str:
    source_id = client.post(
        f"/projects/{project_id}/sources/images",
        files=_more_stills(tmp_path, count=2, first_seed=first_seed),
    ).json()["id"]
    job = client.post(f"/sources/{source_id}/ingest-jobs").json()
    runner.wait()
    batch_id: str = client.get(f"/ingest-jobs/{job['id']}").json()["batch_id"]
    assert client.post(f"/batches/{batch_id}/approve").status_code == 200
    assert client.post(f"/batches/{batch_id}/start").status_code == 200
    return batch_id


def _launch(client: TestClient, project_id: str, connection_id: str, **extra: Any) -> Any:
    return client.post(
        f"/projects/{project_id}/batches/pre-label",
        json={"connection_id": connection_id, "minimum_confidence": 0.35, **extra},
    )


def test_the_project_launch_fans_out_one_row_per_open_or_named_batch(
    client: TestClient,
    runner: InlineDispatcher,
    tmp_path: Path,
    in_annotation_batch: OpenBatch,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}
    _faking_the_run(monkeypatch, captured)
    second = _another_open_batch(client, runner, tmp_path, in_annotation_batch.project_id)

    response = _launch(
        client,
        in_annotation_batch.project_id,
        in_annotation_batch.connection_id,
        geometries=["bbox"],
    )

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["total"] == 2
    assert [item["batch_id"] for item in body["items"]] == [in_annotation_batch.id, second]
    assert all(item["annotation_job_id"] for item in body["items"])
    assert all(item["job"]["type"] == "annotation.pre_label" for item in body["items"])
    assert all(item["joined"] is False for item in body["items"])
    assert {item["batch_name"] for item in body["items"]} == {
        client.get(f"/batches/{in_annotation_batch.id}").json()["name"],
        client.get(f"/batches/{second}").json()["name"],
    }
    assert captured["geometries"] == frozenset({GeometryType.BBOX})
    assert _pre_label_job_count(client) == 2

    named = _launch(
        client,
        in_annotation_batch.project_id,
        in_annotation_batch.connection_id,
        batch_ids=[second],
    )
    assert named.status_code == 202, named.text
    assert [item["batch_id"] for item in named.json()["items"]] == [second]


def test_asking_again_joins_the_rows_already_in_flight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manual = ManualDispatcher()
    with api_client(tmp_path / "ws", dispatcher=manual) as client:
        manual.bind(client.app.state.workspace_handle)
        batch = _open_batch(client, manual, tmp_path, monkeypatch, classes=[DETECTABLE])
        second = _another_open_batch(client, manual, tmp_path, batch.project_id)

        first = _launch(client, batch.project_id, batch.connection_id).json()
        again = _launch(client, batch.project_id, batch.connection_id).json()

        assert [item["job"]["id"] for item in again["items"]] == [
            item["job"]["id"] for item in first["items"]
        ]
        assert all(item["joined"] is True for item in again["items"])
        assert second in {item["batch_id"] for item in again["items"]}


@pytest.fixture()
def held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, OpenBatch, ManualDispatcher]]:
    """An open batch whose runs stay queued, so a live run is there for the next request to meet."""
    manual = ManualDispatcher()
    with api_client(tmp_path / "ws", dispatcher=manual) as client:
        manual.bind(client.app.state.workspace_handle)
        batch = _open_batch(client, manual, tmp_path, monkeypatch, classes=[DETECTABLE])
        yield client, batch, manual


def _live_run(client: TestClient, job_id: str) -> dict[str, Any]:
    items = client.get("/background-jobs").json()["items"]
    (run,) = (i for i in items if i["type"] == "annotation.pre_label")
    assert client.get(f"/jobs/{job_id}").json()["pre_label_run"]["job_id"] == run["id"]
    return run


def test_a_job_launch_joins_the_equivalent_live_run_and_conflicts_with_another_replace_flag(
    held: tuple[TestClient, OpenBatch, ManualDispatcher],
) -> None:
    client, batch, manual = held
    body = {"connection_id": batch.connection_id}
    first = client.post(f"/jobs/{batch.job_id}/pre-label", json=body)
    again = client.post(f"/jobs/{batch.job_id}/pre-label", json=body)
    assert first.status_code == again.status_code == 202
    assert first.json()["id"] == again.json()["id"]
    before = _live_run(client, batch.job_id)

    second = client.post(
        f"/jobs/{batch.job_id}/pre-label", json={**body, "replace_model_labels": True}
    )

    assert second.status_code == 409, second.text
    assert second.json()["code"] == "PRE_LABEL_RUN_CONFLICT"
    assert _pre_label_job_count(client) == 1
    assert _live_run(client, batch.job_id) == before
    assert before["id"] == first.json()["id"]


def test_a_batch_launch_joins_the_live_run_and_conflicts_with_another_connection(
    held: tuple[TestClient, OpenBatch, ManualDispatcher], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, batch, manual = held
    other = _connection(client, manual, monkeypatch, family="owlv2", capability="text_detect")
    body = {"connection_id": batch.connection_id}
    first = client.post(f"/batches/{batch.id}/pre-label", json=body)
    again = client.post(f"/batches/{batch.id}/pre-label", json=body)
    assert first.status_code == again.status_code == 202
    assert first.json()["items"][0]["job"]["id"] == again.json()["items"][0]["job"]["id"]
    assert again.json()["items"][0]["joined"] is True
    assert _pre_label_job_count(client) == 1
    before = _live_run(client, batch.job_id)

    second = client.post(f"/batches/{batch.id}/pre-label", json={"connection_id": other})

    assert second.status_code == 409, second.text
    assert second.json()["code"] == "PRE_LABEL_RUN_CONFLICT"
    assert _live_run(client, batch.job_id) == before


def test_a_conflict_in_one_batch_refuses_the_whole_project_launch_before_any_row(
    held: tuple[TestClient, OpenBatch, ManualDispatcher], tmp_path: Path
) -> None:
    client, batch, manual = held
    other_batch = _another_open_batch(client, manual, tmp_path, batch.project_id)
    other_job = client.get(f"/batches/{other_batch}/jobs").json()["items"][0]["id"]
    assert (
        client.post(
            f"/jobs/{other_job}/pre-label",
            json={
                "connection_id": batch.connection_id,
                "minimum_confidence": 0.35,
                "replace_model_labels": True,
            },
        ).status_code
        == 202
    )
    assert _pre_label_job_count(client) == 1

    response = _launch(client, batch.project_id, batch.connection_id)

    assert response.status_code == 409, response.text
    assert response.json()["code"] == "PRE_LABEL_RUN_CONFLICT"
    assert _pre_label_job_count(client) == 1


def test_a_conflict_met_after_the_check_reports_every_row_already_queued_and_wakes(
    held: tuple[TestClient, OpenBatch, ManualDispatcher],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, batch, manual = held
    other_batch = _another_open_batch(client, manual, tmp_path, batch.project_id)
    other_job = client.get(f"/batches/{other_batch}/jobs").json()["items"][0]["id"]
    assert (
        client.post(
            f"/jobs/{other_job}/pre-label",
            json={"connection_id": batch.connection_id, "replace_model_labels": True},
        ).status_code
        == 202
    )
    # The conflicting run is already there, so skipping the up-front check stands
    # in for one another caller starts between the check and the queueing.
    monkeypatch.setattr(prelabel_run_module, "_checked", lambda _workspace, launch: launch)
    wakes = manual.wakes

    response = _launch(client, batch.project_id, batch.connection_id)

    assert response.status_code == 409, response.text
    body = response.json()
    assert body["code"] == "PRE_LABEL_RUN_CONFLICT"
    (launched,) = body["detail"]["launched"]
    assert (launched["batch_id"], launched["annotation_job_id"], launched["joined"]) == (
        batch.id,
        batch.job_id,
        False,
    )
    run = client.get(f"/jobs/{batch.job_id}").json()["pre_label_run"]
    assert (run["job_id"], run["state"]) == (launched["job_id"], "queued")
    assert _pre_label_job_count(client) == 2
    assert manual.wakes == wakes + 1


def test_a_named_batch_of_another_project_is_404_and_creates_no_job(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, in_annotation_batch: OpenBatch
) -> None:
    other_project = project_with_schema(client, name="elsewhere", classes=[DETECTABLE])
    other_batch = batch_from_ingest(client, runner, tmp_path / "elsewhere", other_project, images=2)
    before = _pre_label_job_count(client)

    response = _launch(
        client,
        in_annotation_batch.project_id,
        in_annotation_batch.connection_id,
        batch_ids=[other_batch],
    )

    assert response.status_code == 404, response.text
    assert response.json()["code"] == "BATCH_NOT_FOUND"
    assert _pre_label_job_count(client) == before


# --- choosing which of the model's shapes a run writes ---------------------------


def test_the_plan_reports_the_selected_shapes_and_excludes_what_they_cannot_hold(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Boxes selected of a model answering both: `produces` is the effective set,
    and a polygon-only class is left out for want of a producible shape."""
    batch = _open_batch(
        client,
        runner,
        tmp_path,
        monkeypatch,
        classes=[DETECTABLE, POLYGON_ONLY],
        family="text_detect",
        capability="text_detect",
    )

    unselected = client.get(
        f"/batches/{batch.id}/pre-label", params={"connection_id": batch.connection_id}
    ).json()
    selected = client.get(
        f"/batches/{batch.id}/pre-label",
        params={"connection_id": batch.connection_id, "geometries": ["bbox"]},
    ).json()

    assert unselected["produces"] == ["bbox", "polygon"]
    assert unselected["asked_classes"] == ["sign", "lane"]
    assert selected["produces"] == ["bbox"]
    assert selected["asked_classes"] == ["sign"]
    assert selected["excluded_classes"] == [
        {"name": "lane", "reasons": ["no_producible_geometry"], "conflicts_with": []}
    ]
    assert _pre_label_job_count(client) == 0


def test_selecting_everything_a_family_produces_is_the_same_run_as_selecting_nothing(
    client: TestClient,
    runner: InlineDispatcher,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`None` and the full declared set are one plan, for every family this
    build answers words with — so the default is today's behaviour on each."""
    batch = _open_batch(
        client, runner, tmp_path, monkeypatch, classes=[DETECTABLE, POLYGON_ONLY, TAG_ONLY]
    )
    assert TEXT_DETECT_FAMILIES
    for family, produces in TEXT_DETECT_FAMILIES:
        connection_id = _connection(
            client, runner, monkeypatch, family=family, capability="text_detect"
        )
        every = sorted(shape.value for shape in produces)

        unselected = client.get(
            f"/batches/{batch.id}/pre-label", params={"connection_id": connection_id}
        )
        selected = client.get(
            f"/batches/{batch.id}/pre-label",
            params={"connection_id": connection_id, "geometries": every},
        )

        assert unselected.status_code == 200, unselected.text
        assert selected.status_code == 200, selected.text
        assert selected.json() == unselected.json(), family
        assert selected.json()["produces"] == every


def _tag(name: str) -> dict[str, Any]:
    return {"name": name, "geometries": ["classification_tag"]}


def test_every_launch_refuses_a_schema_whose_every_tag_class_collides_before_a_job_exists(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    batch = _open_batch(
        client,
        runner,
        tmp_path,
        monkeypatch,
        classes=[_tag("traffic_light"), _tag("traffic light")],
        family="siglip",
    )
    body = {"connection_id": batch.connection_id, "task": "classify"}

    launches = [
        client.post(f"/batches/{batch.id}/pre-label", json=body),
        client.post(f"/jobs/{batch.job_id}/pre-label", json=body),
        _launch(client, batch.project_id, batch.connection_id, task="classify"),
    ]

    for response in launches:
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "SCHEMA_HAS_NO_DETECTABLE_CLASS"
        assert "read as the same prompt word" in response.json()["message"]
    assert _pre_label_job_count(client) == 0


def test_every_launch_accepts_a_schema_whose_tag_classes_only_partly_collide(
    client: TestClient,
    runner: ManualDispatcher | InlineDispatcher,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    batch = _open_batch(
        client,
        runner,
        tmp_path,
        monkeypatch,
        classes=[_tag("traffic_light"), _tag("traffic light"), _tag("cat")],
        family="siglip",
    )
    monkeypatch.setattr(prelabel_handler, "pre_label", lambda *_, **__: PreLabelOutcome(0, 0, 0))

    batch_launch = client.post(
        f"/batches/{batch.id}/pre-label",
        json={"connection_id": batch.connection_id, "task": "classify"},
    )
    project_launch = _launch(client, batch.project_id, batch.connection_id, task="classify")

    assert batch_launch.status_code == 202, batch_launch.text
    assert project_launch.status_code == 202, project_launch.text


# --- abandoning a run nobody can show is alive ------------------------------------

ELSEWHERE = "inline:elsewhere:4242:1:another-machine"


def _running(root: Path, batch: OpenBatch, worker: str) -> str:
    with WorkspaceService.open(root) as workspace:
        row = workspace.job_queue.add_live(
            BackgroundJob(
                type=PRE_LABEL_JOB_TYPE,
                payload=prelabel_handler.payload_for(
                    UUID(batch.job_id), UUID(batch.id), UUID(batch.connection_id), 0.35
                ),
                state=BackgroundJobState.RUNNING,
                attempt=1,
                worker=worker,
                started_at=datetime.now(UTC),
            )
        )
    assert row is not None
    return str(row.id)


def _abandon(client: TestClient, batch: OpenBatch, run_id: str, owner: str, **params: Any) -> Any:
    return client.post(
        f"/jobs/{batch.job_id}/pre-label/abandon",
        params=params,
        json={"run_id": run_id, "owner": owner},
    )


def test_a_running_run_shows_its_owner_and_abandoning_needs_confirm_in_the_query(
    client: TestClient, in_annotation_batch: OpenBatch, tmp_path: Path
) -> None:
    run_id = _running(tmp_path / "ws", in_annotation_batch, ELSEWHERE)
    seen = client.get(f"/jobs/{in_annotation_batch.job_id}").json()["pre_label_run"]
    assert (seen["job_id"], seen["owner"], seen["owner_liveness"]) == (
        run_id,
        ELSEWHERE,
        "unknown",
    )

    for params in ({}, {"confirm": False}):
        refused = _abandon(client, in_annotation_batch, run_id, ELSEWHERE, **params)
        assert refused.status_code == 409, refused.text
        assert refused.json()["code"] == "CONFIRMATION_REQUIRED"
    in_the_body = client.post(
        f"/jobs/{in_annotation_batch.job_id}/pre-label/abandon",
        json={"run_id": run_id, "owner": ELSEWHERE, "confirm": True},
    )
    assert in_the_body.status_code == 422, in_the_body.text
    assert in_the_body.json()["code"] == "VALIDATION_ERROR"

    still = client.get(f"/jobs/{in_annotation_batch.job_id}").json()["pre_label_run"]
    assert (still["state"], still["owner"]) == ("running", ELSEWHERE)


def test_abandoning_a_run_owned_elsewhere_settles_it_and_answers_the_job(
    client: TestClient, in_annotation_batch: OpenBatch, tmp_path: Path
) -> None:
    run_id = _running(tmp_path / "ws", in_annotation_batch, ELSEWHERE)

    answer = _abandon(client, in_annotation_batch, run_id, ELSEWHERE, confirm=True)

    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["id"] == in_annotation_batch.job_id
    run = body["pre_label_run"]
    assert (run["job_id"], run["state"], run["error_code"]) == (
        run_id,
        "failed",
        "PRE_LABEL_RUN_ABANDONED",
    )
    assert (run["owner"], run["owner_liveness"]) == (None, None)
    assert ELSEWHERE in run["error"]
    assert client.get(f"/background-jobs/{run_id}").json()["state"] == "failed"


def test_abandoning_under_a_stale_reading_is_refused(
    client: TestClient, in_annotation_batch: OpenBatch, tmp_path: Path
) -> None:
    run_id = _running(tmp_path / "ws", in_annotation_batch, ELSEWHERE)

    for stale_run, owner in (
        (str(uuid4()), ELSEWHERE),
        (run_id, "inline:elsewhere:1:1:another-machine"),
    ):
        refused = _abandon(client, in_annotation_batch, stale_run, owner, confirm=True)
        assert refused.status_code == 409, refused.text
        assert refused.json()["code"] == "PRE_LABEL_RUN_STALE"
    assert _abandon(client, in_annotation_batch, run_id, ELSEWHERE, confirm=True).status_code == 200
    again = _abandon(client, in_annotation_batch, run_id, ELSEWHERE, confirm=True)
    assert again.status_code == 409
    assert again.json()["code"] == "PRE_LABEL_RUN_STALE"


def test_abandoning_a_run_whose_owner_is_alive_here_is_refused(
    client: TestClient, in_annotation_batch: OpenBatch, tmp_path: Path
) -> None:
    alive = owner_tag("inline")
    run_id = _running(tmp_path / "ws", in_annotation_batch, alive)

    refused = _abandon(client, in_annotation_batch, run_id, alive, confirm=True)

    assert refused.status_code == 409, refused.text
    assert refused.json()["code"] == "PRE_LABEL_RUN_OWNER_ALIVE"
    assert client.get(f"/background-jobs/{run_id}").json()["state"] == "running"


def test_abandoning_on_an_unknown_job_is_not_found(client: TestClient) -> None:
    answer = client.post(
        f"/jobs/{uuid4()}/pre-label/abandon",
        params={"confirm": True},
        json={"run_id": str(uuid4()), "owner": ELSEWHERE},
    )
    assert answer.status_code == 404
    assert answer.json()["code"] == "JOB_NOT_FOUND"
