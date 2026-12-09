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
from visionset.server.routes import _prelabel as prelabel_routes
from visionset.server.routes import inference as inference_routes

#: A plain box class with no required attribute, so it is exactly what
#: `detectable_classes` admits — unlike `_flow.SIGN`, whose required `occluded`
#: is the other refusal this suite proves.
DETECTABLE = {"name": "sign", "geometries": ["bbox"]}
#: A box class demanding an attribute a model's answer never carries.
ATTRIBUTE_GATED = {
    "name": "sign",
    "geometries": ["bbox"],
    "attributes": [{"name": "occluded", "kind": "boolean", "required": True}],
}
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
    monkeypatch.setattr(prelabel_routes, "require_local_inference", lambda: None)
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
def attribute_gated_batch(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> OpenBatch:
    """Every class admits `bbox`, but each one also demands an attribute — the
    second reason `detectable_classes` excludes a class, proved on its own."""
    return _open_batch(client, runner, tmp_path, monkeypatch, classes=[ATTRIBUTE_GATED])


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


def test_pre_labeling_answers_202_and_points_at_the_job(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "minimum_confidence": 0.35},
    )

    assert response.status_code == 202, response.text
    assert response.json()["items"][0]["job"]["type"] == "annotation.pre_label"


def test_pre_labeling_a_job_answers_202_and_points_at_the_job(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.post(
        f"/jobs/{in_annotation_batch.job_id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "minimum_confidence": 0.35},
    )
    assert response.status_code == 202, response.text
    assert response.headers["location"] == f"/background-jobs/{response.json()['id']}"


def test_the_job_remembers_its_run(client: TestClient, in_annotation_batch: OpenBatch) -> None:
    launched = client.post(
        f"/jobs/{in_annotation_batch.job_id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id},
    ).json()
    job = client.get(f"/jobs/{in_annotation_batch.job_id}").json()
    assert job["pre_label_run"]["job_id"] == launched["id"]
    assert job["pre_label_run"]["annotation_job_id"] == in_annotation_batch.job_id
    listed = client.get(f"/batches/{in_annotation_batch.id}/jobs").json()["items"][0]
    assert listed["pre_label_run"]["job_id"] == launched["id"]


def test_an_open_job_declares_pre_label_and_a_finished_one_does_not(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    job_id = in_annotation_batch.job_id
    assert "pre_label" in client.get(f"/jobs/{job_id}").json()["allowed_actions"]

    for asset in client.get(f"/batches/{in_annotation_batch.id}/assets").json()["items"]:
        client.put(f"/jobs/{job_id}/assets/{asset['id']}/progress", json={"progress": "skipped"})
    assert client.post(f"/jobs/{job_id}/start").status_code == 200
    assert client.post(f"/jobs/{job_id}/complete").status_code == 200

    assert "pre_label" not in client.get(f"/jobs/{job_id}").json()["allowed_actions"]


def test_a_finished_job_is_refused_and_queues_nothing(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    job_id = in_annotation_batch.job_id
    for asset in client.get(f"/batches/{in_annotation_batch.id}/assets").json()["items"]:
        client.put(f"/jobs/{job_id}/assets/{asset['id']}/progress", json={"progress": "skipped"})
    assert client.post(f"/jobs/{job_id}/start").status_code == 200
    assert client.post(f"/jobs/{job_id}/complete").status_code == 200
    before = _pre_label_job_count(client)

    response = client.post(
        f"/jobs/{job_id}/pre-label", json={"connection_id": in_annotation_batch.connection_id}
    )

    assert response.status_code == 409
    assert response.json()["code"] == "JOB_FINISHED"
    assert _pre_label_job_count(client) == before


def test_the_batch_launch_fans_out_one_row_per_open_job(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id},
    )
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["annotation_job_id"] == in_annotation_batch.job_id
    assert body["items"][0]["batch_id"] == in_annotation_batch.id
    assert body["items"][0]["joined"] is False


def test_asking_twice_joins_the_run_already_in_flight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second request arriving while the first run is still queued gets that
    run's id back rather than a second job — proved with a dispatcher that never
    settles a job on its own, so the first launch is still `queued` when the
    second request asks."""
    manual = ManualDispatcher()
    with api_client(tmp_path / "ws", dispatcher=manual) as client:
        manual.bind(client.app.state.workspace_handle)
        monkeypatch.setattr(inference_routes, "require_local_inference", lambda: None)
        monkeypatch.setattr(prelabel_routes, "require_local_inference", lambda: None)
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
        batch = _open_batch(client, manual, tmp_path, monkeypatch, classes=[DETECTABLE])

        body = {"connection_id": batch.connection_id}
        first = client.post(f"/batches/{batch.id}/pre-label", json=body)
        second = client.post(f"/batches/{batch.id}/pre-label", json=body)

        assert first.status_code == second.status_code == 202
        assert first.json()["items"][0]["job"]["id"] == second.json()["items"][0]["job"]["id"]
        assert second.json()["items"][0]["joined"] is True
        assert _pre_label_job_count(client) == 1


def test_an_in_annotation_batch_declares_the_action(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.get(f"/batches/{in_annotation_batch.id}")

    assert "pre_label" in response.json()["allowed_actions"]


# --- the batch remembers the run, after the page that launched it is gone --------


def test_a_batch_with_no_pre_label_run_reports_none(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.get(f"/batches/{in_annotation_batch.id}")

    assert response.json()["pre_label_run"] is None


def test_a_settled_run_is_readable_with_no_job_id_of_its_own(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    """The whole feature: a dialog reopened holding no job id can still say what
    happened, because the batch itself carries its most recent run.

    The launch has no real weights behind it here, so the run settles `failed`
    — which is exactly the outcome this proves reaches the batch: `job_id`,
    `state` and the handler's own `error` sentence, none of them invented.
    """
    launched = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "minimum_confidence": 0.35},
    ).json()

    reopened = client.get(f"/batches/{in_annotation_batch.id}").json()

    run = reopened["pre_label_run"]
    assert run is not None
    assert run["job_id"] == launched["items"][0]["job"]["id"]
    assert run["state"] == "failed"
    assert run["error"]
    assert run["annotations_replaced"] is None
    assert run["assets_protected"] is None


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


def test_the_replace_flag_defaults_off_and_reaches_the_run_when_set(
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


def test_an_unknown_request_field_is_still_refused(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "replace": True},
    )
    assert response.status_code == 422
    assert _pre_label_job_count(client) == 0


def test_the_project_listing_carries_the_run_too(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    """The listing and the single-batch read agree, at the one-query cost model
    `promoted_asset_ids` already pays for `promoted_asset_count`."""
    client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "minimum_confidence": 0.35},
    )

    listing = client.get(f"/projects/{in_annotation_batch.project_id}/batches").json()
    row = next(item for item in listing["items"] if item["id"] == in_annotation_batch.id)

    assert row["pre_label_run"] is not None
    assert row["pre_label_run"]["state"] == "failed"


def test_a_draft_batch_does_not_declare_the_action(
    client: TestClient, draft_batch: OpenBatch
) -> None:
    response = client.get(f"/batches/{draft_batch.id}")

    assert "pre_label" not in response.json()["allowed_actions"]


# --- refusals, and that none of them creates a job -------------------------------


def test_a_batch_that_is_not_being_annotated_is_refused_and_queues_nothing(
    client: TestClient, draft_batch: OpenBatch
) -> None:
    response = client.post(
        f"/batches/{draft_batch.id}/pre-label",
        json={"connection_id": draft_batch.connection_id},
    )

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "BATCH_NOT_IN_ANNOTATION"
    assert body["message"]
    assert _pre_label_job_count(client) == 0


# --- the plan a launch would run -------------------------------------------------


def test_the_plan_names_the_prompt_and_every_class_left_out_of_it(
    client: TestClient, mixed_batch: OpenBatch
) -> None:
    """Both lists, in the schema's own order, and both reasons where both hold.

    `crossing` carries two: told only that it admits no box, somebody adds one
    and watches it stay absent.
    """
    response = client.get(
        f"/batches/{mixed_batch.id}/pre-label",
        params={"connection_id": mixed_batch.connection_id},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["schema_version"] == 1
    assert body["asked_classes"] == ["sign", "post"]
    assert body["excluded_classes"] == [
        {"name": "lane", "reasons": ["no_producible_geometry"], "conflicts_with": []},
        {
            "name": "crossing",
            "reasons": ["no_producible_geometry", "required_attribute"],
            "conflicts_with": [],
        },
    ]


def test_the_plan_needs_a_connection_and_names_what_it_writes(
    client: TestClient, mixed_batch: OpenBatch
) -> None:
    """The narrowing is the schema read against one model's shapes, so the plan
    says which shapes those are — and reading it still queues nothing."""
    body = client.get(
        f"/batches/{mixed_batch.id}/pre-label",
        params={"connection_id": mixed_batch.connection_id},
    ).json()

    assert body["asked_classes"] == ["sign", "post"]
    assert body["produces"] == ["bbox"]
    assert _pre_label_job_count(client) == 0


def test_the_plan_names_every_shape_a_multi_shape_model_produces(
    client: TestClient,
    runner: InlineDispatcher,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every other test in this file resolves through ``grounding-dino``, whose
    ``produces`` is a single shape; a model declaring two proves the route
    reports the whole set, not one it happens to have exercised so far."""
    batch = _open_batch(
        client,
        runner,
        tmp_path,
        monkeypatch,
        classes=[POLYGON_ONLY],
        family="text_detect",
        capability="text_detect",
    )

    response = client.get(
        f"/batches/{batch.id}/pre-label",
        params={"connection_id": batch.connection_id},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["produces"] == ["bbox", "polygon"]
    assert body["asked_classes"] == [POLYGON_ONLY["name"]]
    assert body["excluded_classes"] == []


def test_the_plan_without_a_connection_is_a_validation_error(
    client: TestClient, mixed_batch: OpenBatch
) -> None:
    assert client.get(f"/batches/{mixed_batch.id}/pre-label").status_code == 422


def test_the_plan_refuses_a_point_prompt_connection(
    client: TestClient, in_annotation_batch: OpenBatch, segmenter_connection: str
) -> None:
    """The plan and the launch refuse on the same terms, so reading one and then
    pressing the other gets one set of answers."""
    response = client.get(
        f"/batches/{in_annotation_batch.id}/pre-label",
        params={"connection_id": segmenter_connection},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "UNSUPPORTED_PROMPT"


def test_the_plan_refuses_a_not_set_up_connection(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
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

    response = client.get(
        f"/batches/{in_annotation_batch.id}/pre-label",
        params={"connection_id": made["id"]},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
    # REST keeps the kernel's own action name; only MCP speaks in tool names.
    assert "run its download_weights action first" in response.json()["message"]


def test_the_plan_of_an_unknown_connection_is_not_found(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.get(
        f"/batches/{in_annotation_batch.id}/pre-label",
        params={"connection_id": str(uuid4())},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "INFERENCE_CONNECTION_NOT_FOUND"


def test_a_wholly_askable_schema_leaves_nothing_out(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.get(
        f"/batches/{in_annotation_batch.id}/pre-label",
        params={"connection_id": in_annotation_batch.connection_id},
    )

    assert response.status_code == 200, response.text
    assert response.json()["excluded_classes"] == []


def test_the_plan_refuses_a_schema_with_no_box_class(
    client: TestClient, polygon_only_batch: OpenBatch
) -> None:
    """Refused rather than answered with an empty prompt.

    Pre-labeling this batch is impossible, not merely unproductive, and the
    launch says so with this same code — so the dialog can stop before the press
    rather than after it.
    """
    response = client.get(
        f"/batches/{polygon_only_batch.id}/pre-label",
        params={"connection_id": polygon_only_batch.connection_id},
    )

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "SCHEMA_HAS_NO_DETECTABLE_CLASS"
    assert body["message"]


def test_the_plan_of_a_draft_is_provisional_and_its_launch_is_refused(
    client: TestClient, draft_batch: OpenBatch
) -> None:
    before = _pre_label_job_count(client)

    plan = client.get(
        f"/batches/{draft_batch.id}/pre-label",
        params={"connection_id": draft_batch.connection_id},
    )
    launch = client.post(
        f"/batches/{draft_batch.id}/pre-label",
        json={"connection_id": draft_batch.connection_id},
    )

    assert plan.status_code == 200, plan.text
    assert (plan.json()["asked_classes"], plan.json()["schema_pinned"]) == (["sign"], False)
    assert launch.status_code == 409
    assert launch.json()["code"] == "BATCH_NOT_IN_ANNOTATION"
    assert client.get(f"/batches/{draft_batch.id}").json()["state"] == "draft"
    assert _pre_label_job_count(client) == before


def test_the_plan_of_an_approved_batch_reads_its_pin(
    client: TestClient, approved_batch: OpenBatch
) -> None:
    response = client.get(
        f"/batches/{approved_batch.id}/pre-label",
        params={"connection_id": approved_batch.connection_id},
    )

    assert response.status_code == 200, response.text
    assert (response.json()["schema_version"], response.json()["schema_pinned"]) == (1, True)


def _completed(client: TestClient, batch: OpenBatch) -> None:
    for asset in client.get(f"/batches/{batch.id}/assets").json()["items"]:
        client.put(
            f"/jobs/{batch.job_id}/assets/{asset['id']}/progress", json={"progress": "skipped"}
        )
    assert client.post(f"/jobs/{batch.job_id}/start").status_code == 200
    assert client.post(f"/jobs/{batch.job_id}/complete").status_code == 200
    assert client.post(f"/batches/{batch.id}/complete").status_code == 200


def test_the_plan_refuses_a_completed_batch(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    _completed(client, in_annotation_batch)

    response = client.get(
        f"/batches/{in_annotation_batch.id}/pre-label",
        params={"connection_id": in_annotation_batch.connection_id},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "BATCH_NOT_IN_ANNOTATION"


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
    connection = _not_set_up(client)

    unknown = client.get(f"/batches/{uuid4()}/pre-label", params={"connection_id": connection})
    _completed(client, in_annotation_batch)
    completed = client.get(
        f"/batches/{in_annotation_batch.id}/pre-label", params={"connection_id": connection}
    )

    assert unknown.json()["code"] == "BATCH_NOT_FOUND"
    assert completed.json()["code"] == "BATCH_NOT_IN_ANNOTATION"


def test_a_draft_plan_needs_the_connection_set_up(
    client: TestClient, draft_batch: OpenBatch
) -> None:
    response = client.get(
        f"/batches/{draft_batch.id}/pre-label", params={"connection_id": _not_set_up(client)}
    )

    assert response.status_code == 409
    assert response.json()["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"


def test_the_plan_of_an_unknown_batch_is_not_found(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.get(
        f"/batches/{uuid4()}/pre-label",
        params={"connection_id": in_annotation_batch.connection_id},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "BATCH_NOT_FOUND"


def test_a_point_prompt_connection_is_refused_before_a_job_exists(
    client: TestClient, in_annotation_batch: OpenBatch, segmenter_connection: str
) -> None:
    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": segmenter_connection},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "UNSUPPORTED_PROMPT"
    assert body["message"]
    assert _pre_label_job_count(client) == 0


def test_a_schema_with_no_box_class_is_refused_before_a_job_exists(
    client: TestClient, polygon_only_batch: OpenBatch
) -> None:
    response = client.post(
        f"/batches/{polygon_only_batch.id}/pre-label",
        json={"connection_id": polygon_only_batch.connection_id},
    )

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "SCHEMA_HAS_NO_DETECTABLE_CLASS"
    assert body["message"]
    assert _pre_label_job_count(client) == 0


def test_a_schema_whose_box_class_requires_an_attribute_is_refused_before_a_job_exists(
    client: TestClient, attribute_gated_batch: OpenBatch
) -> None:
    """The refusal `detectable_classes` grew a second reason for: a bare
    prediction can never carry the attribute value this class demands."""
    response = client.post(
        f"/batches/{attribute_gated_batch.id}/pre-label",
        json={"connection_id": attribute_gated_batch.connection_id},
    )

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "SCHEMA_HAS_NO_DETECTABLE_CLASS"
    assert body["message"]
    assert _pre_label_job_count(client) == 0


def test_a_not_set_up_connection_is_refused_before_a_job_exists(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    """A connection that answers words but has no weights yet must not be told
    it answers places — `setup_state` is checked before the capability read,
    which is empty on a connection nobody has downloaded weights for."""
    body = {
        "name": f"c-{uuid4().hex[:8]}",
        "connection_type": "local",
        "model_id": "some/grounding-dino",
        "model_revision": "v1",
        "device": "cpu",
        "precision": "fp32",
    }
    made = client.post("/inference/connections", json=body).json()

    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": made["id"]},
    )

    assert response.status_code == 409
    body_out = response.json()
    assert body_out["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
    assert body_out["message"]
    assert _pre_label_job_count(client) == 0


def test_a_pose_model_is_refused_pointing_at_the_detector_and_pose_pair(
    client: TestClient, in_annotation_batch: OpenBatch, pose_connection: str
) -> None:
    """The plan and the launch both refuse a pose model alone, and neither enqueues."""
    planned = client.get(
        f"/batches/{in_annotation_batch.id}/pre-label",
        params={"connection_id": pose_connection},
    )
    launched = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": pose_connection},
    )

    for response in (planned, launched):
        assert response.status_code == 422, response.text
        body = response.json()
        assert body["code"] == "UNSUPPORTED_PROMPT"
        assert "detector and pose model pair" in body["message"]
        assert "pose_connection_id" in body["message"]
    assert _pre_label_job_count(client) == 0


def test_the_connection_is_refused_before_the_batch_state(
    client: TestClient, approved_batch: OpenBatch, segmenter_connection: str
) -> None:
    """An approved-but-not-started batch and a point-prompt connection are both
    wrong at once. The connection's refusal wins — the same order `pre_label`
    itself checks in — so REST and MCP never disagree about which of the two
    reasons a caller gets back."""
    response = client.post(
        f"/batches/{approved_batch.id}/pre-label",
        json={"connection_id": segmenter_connection},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "UNSUPPORTED_PROMPT"
    assert _pre_label_job_count(client) == 0


def test_an_unknown_batch_is_not_found(client: TestClient) -> None:
    response = client.post(f"/batches/{uuid4()}/pre-label", json={"connection_id": str(uuid4())})

    assert response.status_code == 404


def test_a_confidence_outside_the_unit_interval_is_a_validation_error(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "minimum_confidence": 1.5},
    )

    assert response.status_code == 422
    assert _pre_label_job_count(client) == 0


def test_an_http_connection_that_answers_words_is_not_gated_on_the_local_runtime(
    client: TestClient, in_annotation_batch: OpenBatch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The runtime gate is about a model that would load *here*; an endpoint loads nothing here."""

    def _never() -> None:
        raise AssertionError("the local runtime must not be demanded for an http connection")

    monkeypatch.setattr(prelabel_routes, "require_local_inference", _never)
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


def test_an_http_connection_nobody_asked_is_refused_with_the_action_that_asks(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    made = client.post(
        "/inference/connections",
        json={
            "name": "remote-detector",
            "connection_type": "http",
            "model_id": "acme/detector",
            "model_revision": "v1",
            "endpoint_url": "https://example.invalid/predict",
        },
    ).json()
    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": made["id"]},
    )
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
    assert "test_endpoint" in response.json()["message"]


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


def test_the_project_launch_fans_out_one_row_per_open_batch(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, in_annotation_batch: OpenBatch
) -> None:
    second = _another_open_batch(client, runner, tmp_path, in_annotation_batch.project_id)
    before = _pre_label_job_count(client)

    response = _launch(client, in_annotation_batch.project_id, in_annotation_batch.connection_id)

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
    assert _pre_label_job_count(client) == before + 2


def test_a_named_selection_launches_only_those_batches(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, in_annotation_batch: OpenBatch
) -> None:
    second = _another_open_batch(client, runner, tmp_path, in_annotation_batch.project_id)

    response = _launch(
        client,
        in_annotation_batch.project_id,
        in_annotation_batch.connection_id,
        batch_ids=[second],
    )

    assert response.status_code == 202, response.text
    assert [item["batch_id"] for item in response.json()["items"]] == [second]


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


def test_an_equivalent_job_launch_joins_the_live_row(
    held: tuple[TestClient, OpenBatch, ManualDispatcher],
) -> None:
    client, batch, manual = held
    body = {"connection_id": batch.connection_id, "replace_model_labels": True}

    first = client.post(f"/jobs/{batch.job_id}/pre-label", json=body)
    second = client.post(f"/jobs/{batch.job_id}/pre-label", json=body)

    assert first.status_code == second.status_code == 202
    assert first.json()["id"] == second.json()["id"]
    assert _pre_label_job_count(client) == 1


def test_a_job_launch_with_another_replace_flag_is_a_conflict_and_leaves_the_run_alone(
    held: tuple[TestClient, OpenBatch, ManualDispatcher],
) -> None:
    client, batch, manual = held
    first = client.post(
        f"/jobs/{batch.job_id}/pre-label", json={"connection_id": batch.connection_id}
    )
    before = _live_run(client, batch.job_id)

    second = client.post(
        f"/jobs/{batch.job_id}/pre-label",
        json={"connection_id": batch.connection_id, "replace_model_labels": True},
    )

    assert second.status_code == 409, second.text
    assert second.json()["code"] == "PRE_LABEL_RUN_CONFLICT"
    assert _pre_label_job_count(client) == 1
    assert _live_run(client, batch.job_id) == before
    assert before["id"] == first.json()["id"]


def test_a_batch_launch_with_another_connection_is_a_conflict_and_leaves_the_run_alone(
    held: tuple[TestClient, OpenBatch, ManualDispatcher], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, batch, manual = held
    other = _connection(client, manual, monkeypatch, family="owlv2", capability="text_detect")
    assert (
        client.post(
            f"/batches/{batch.id}/pre-label", json={"connection_id": batch.connection_id}
        ).status_code
        == 202
    )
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


def test_a_named_draft_is_409_and_creates_no_job(
    client: TestClient, draft_batch: OpenBatch
) -> None:
    before = _pre_label_job_count(client)

    response = _launch(
        client, draft_batch.project_id, draft_batch.connection_id, batch_ids=[draft_batch.id]
    )

    assert response.status_code == 409, response.text
    assert response.json()["code"] == "BATCH_NOT_IN_ANNOTATION"
    assert _pre_label_job_count(client) == before


def test_a_project_with_no_open_batch_is_409(client: TestClient, draft_batch: OpenBatch) -> None:
    response = _launch(client, draft_batch.project_id, draft_batch.connection_id)

    assert response.status_code == 409, response.text
    assert response.json()["code"] == "BATCH_NOT_IN_ANNOTATION"
    assert "no batch open for annotation" in response.json()["message"]


def test_an_empty_batch_list_is_409_by_its_own_sentence(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = _launch(
        client, in_annotation_batch.project_id, in_annotation_batch.connection_id, batch_ids=[]
    )

    assert response.status_code == 409, response.text
    assert response.json()["code"] == "BATCH_NOT_IN_ANNOTATION"
    assert "no batch named" in response.json()["message"]


def test_one_undetectable_pin_refuses_the_whole_request_naming_the_batch(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, polygon_only_batch: OpenBatch
) -> None:
    """A project-wide request is refused whole, not partly launched: the row the
    caller did not get is the one they cannot find out about afterwards."""
    before = _pre_label_job_count(client)
    lanes = client.get(f"/batches/{polygon_only_batch.id}").json()["name"]

    response = _launch(client, polygon_only_batch.project_id, polygon_only_batch.connection_id)

    assert response.status_code == 409, response.text
    assert response.json()["code"] == "SCHEMA_HAS_NO_DETECTABLE_CLASS"
    assert f"batch {lanes!r}" in response.json()["message"]
    assert _pre_label_job_count(client) == before


def test_a_polygon_only_pin_is_accepted_by_a_model_that_also_produces_polygons(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pin `test_one_undetectable_pin_refuses_the_whole_request_naming_the_batch`
    refuses against a box-only model is accepted here against one that also
    produces polygons — the fan-out reads the connection's own `produces`,
    not a shape every other fixture in this file happens to share."""
    batch = _open_batch(
        client,
        runner,
        tmp_path,
        monkeypatch,
        classes=[POLYGON_ONLY],
        family="text_detect",
        capability="text_detect",
    )
    before = _pre_label_job_count(client)

    response = _launch(client, batch.project_id, batch.connection_id)

    assert response.status_code == 202, response.text
    assert [item["batch_id"] for item in response.json()["items"]] == [batch.id]
    assert _pre_label_job_count(client) == before + 1


def test_the_project_launch_shares_the_connection_gate(
    client: TestClient, in_annotation_batch: OpenBatch, segmenter_connection: str
) -> None:
    response = _launch(client, in_annotation_batch.project_id, segmenter_connection)

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "UNSUPPORTED_PROMPT"


def test_the_project_launch_refuses_an_unknown_field(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = _launch(
        client, in_annotation_batch.project_id, in_annotation_batch.connection_id, batch_id="x"
    )

    assert response.status_code == 422, response.text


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


def test_the_plan_refuses_a_selection_the_model_does_not_produce(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    response = client.get(
        f"/batches/{in_annotation_batch.id}/pre-label",
        params={"connection_id": in_annotation_batch.connection_id, "geometries": ["polygon"]},
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "GEOMETRY_NOT_PRODUCED"
    assert "a polygon" in response.json()["message"]
    assert "a box" in response.json()["message"]


def test_a_launch_with_a_selection_outside_produces_is_refused_and_queues_nothing(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    before = _pre_label_job_count(client)

    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "geometries": ["polygon"]},
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "GEOMETRY_NOT_PRODUCED"
    assert _pre_label_job_count(client) == before


def test_a_launch_with_an_empty_selection_is_a_validation_error(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    before = _pre_label_job_count(client)

    response = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "geometries": []},
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert _pre_label_job_count(client) == before


def test_the_selection_reaches_the_run_and_its_absence_means_every_shape(
    client: TestClient, in_annotation_batch: OpenBatch, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, Any] = {}
    _faking_the_run(monkeypatch, captured)

    plain = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id},
    )
    assert plain.status_code == 202, plain.text
    assert captured["geometries"] is None

    selected = client.post(
        f"/batches/{in_annotation_batch.id}/pre-label",
        json={"connection_id": in_annotation_batch.connection_id, "geometries": ["bbox"]},
    )
    assert selected.status_code == 202, selected.text
    assert captured["geometries"] == frozenset({GeometryType.BBOX})


@pytest.mark.parametrize(("family", "produces"), TEXT_DETECT_FAMILIES)
def test_selecting_everything_a_family_produces_is_the_same_run_as_selecting_nothing(
    client: TestClient,
    runner: InlineDispatcher,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    family: str,
    produces: frozenset[GeometryType],
) -> None:
    """`None` and the full declared set are one plan, for every family this
    build answers words with — so the default is today's behaviour on each."""
    batch = _open_batch(
        client,
        runner,
        tmp_path,
        monkeypatch,
        classes=[DETECTABLE, POLYGON_ONLY, TAG_ONLY],
        family=family,
        capability="text_detect",
    )
    every = sorted(shape.value for shape in produces)

    unselected = client.get(
        f"/batches/{batch.id}/pre-label", params={"connection_id": batch.connection_id}
    )
    selected = client.get(
        f"/batches/{batch.id}/pre-label",
        params={"connection_id": batch.connection_id, "geometries": every},
    )

    assert unselected.status_code == 200, unselected.text
    assert selected.status_code == 200, selected.text
    assert selected.json() == unselected.json()
    assert selected.json()["produces"] == every


def test_the_project_launch_carries_the_selection_to_every_row(
    client: TestClient,
    runner: InlineDispatcher,
    tmp_path: Path,
    in_annotation_batch: OpenBatch,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}
    _faking_the_run(monkeypatch, captured)
    _another_open_batch(client, runner, tmp_path, in_annotation_batch.project_id)

    response = _launch(
        client,
        in_annotation_batch.project_id,
        in_annotation_batch.connection_id,
        geometries=["bbox"],
    )

    assert response.status_code == 202, response.text
    assert response.json()["total"] == 2
    assert captured["geometries"] == frozenset({GeometryType.BBOX})


def test_the_project_launch_refuses_a_selection_outside_produces_whole(
    client: TestClient, in_annotation_batch: OpenBatch
) -> None:
    before = _pre_label_job_count(client)

    response = _launch(
        client,
        in_annotation_batch.project_id,
        in_annotation_batch.connection_id,
        geometries=["polygon"],
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "GEOMETRY_NOT_PRODUCED"
    assert _pre_label_job_count(client) == before


def test_the_project_launch_narrows_the_selection_gate_to_the_selected_shapes(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A polygon-only pin is accepted by a two-shape model — until boxes alone
    are selected, when the same pin has nowhere to hold an answer."""
    batch = _open_batch(
        client,
        runner,
        tmp_path,
        monkeypatch,
        classes=[POLYGON_ONLY],
        family="text_detect",
        capability="text_detect",
    )
    before = _pre_label_job_count(client)

    response = _launch(client, batch.project_id, batch.connection_id, geometries=["bbox"])

    assert response.status_code == 409, response.text
    assert response.json()["code"] == "SCHEMA_HAS_NO_DETECTABLE_CLASS"
    assert "a box can be written as" in response.json()["message"]
    assert _pre_label_job_count(client) == before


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


def test_the_job_shows_the_running_runs_owner_and_what_is_known_of_it(
    client: TestClient, in_annotation_batch: OpenBatch, tmp_path: Path
) -> None:
    run_id = _running(tmp_path / "ws", in_annotation_batch, ELSEWHERE)

    seen = client.get(f"/jobs/{in_annotation_batch.job_id}").json()["pre_label_run"]

    assert (seen["job_id"], seen["owner"], seen["owner_liveness"]) == (
        run_id,
        ELSEWHERE,
        "unknown",
    )


def test_abandoning_without_confirm_is_refused_and_changes_nothing(
    client: TestClient, in_annotation_batch: OpenBatch, tmp_path: Path
) -> None:
    run_id = _running(tmp_path / "ws", in_annotation_batch, ELSEWHERE)

    for params in ({}, {"confirm": False}):
        refused = _abandon(client, in_annotation_batch, run_id, ELSEWHERE, **params)
        assert refused.status_code == 409, refused.text
        assert refused.json()["code"] == "CONFIRMATION_REQUIRED"
    still = client.get(f"/jobs/{in_annotation_batch.job_id}").json()["pre_label_run"]
    assert (still["state"], still["owner"]) == ("running", ELSEWHERE)


def test_a_confirm_in_the_body_is_not_a_confirmation(
    client: TestClient, in_annotation_batch: OpenBatch, tmp_path: Path
) -> None:
    run_id = _running(tmp_path / "ws", in_annotation_batch, ELSEWHERE)

    answer = client.post(
        f"/jobs/{in_annotation_batch.job_id}/pre-label/abandon",
        json={"run_id": run_id, "owner": ELSEWHERE, "confirm": True},
    )

    assert answer.status_code == 422, answer.text
    assert answer.json()["code"] == "VALIDATION_ERROR"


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
