"""The suggest route: what it refuses, in what order, and what a suggestion looks like.

The model is a stand-in — running a real segmenter is neither a unit test nor a
thing CI should do — but everything else on the path is shipped code: the route,
the orchestration, the narrowing to what the class admits, and the error
translation.

The connection refusals deliberately send no asset at all. That is not a
shortcut: the orchestration resolves the connection *before* it looks the asset
up, precisely so somebody part-way through setting a connection up is told about
the connection rather than about an asset that was never the problem. These tests
are what holds that order in place. The bounds refusals are the one group that
needs a real asset, because a size is what they are asked against.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.endpoint import serving_endpoint
from tests.fixtures.local_inference import without_the_extra
from tests.fixtures.media import write_image
from tests.fixtures.point_clouds import write_scans
from tests.server._api import api_client
from tests.server._flow import a_box, asset_ids, open_job, project_with_schema
from tests.server._jobs import InlineDispatcher

from visionset.inference import suggestions as suggestions_module
from visionset.inference import weights as weights_module
from visionset.kernel.domain import (
    AssetSegmentation,
    DownloadSize,
    ScanFrame,
    SegmentedMask,
)
from visionset.kernel.errors import InferenceOutOfMemory
from visionset.kernel.services import IngestService, SourceService
from visionset.server.routes import inference as inference_routes

ASSET_WIDTH = 32
ASSET_HEIGHT = 24
"""What ``write_image`` makes, and therefore the frame every mask here lives in."""


@pytest.fixture(autouse=True)
def downloadable(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Let a connection genuinely reach ``ready`` without a network or the extra.

    The seams ``test_inference`` already uses: the install checks of the route and
    of the download, and the one function that would touch the network. Everything between them —
    the gate, the ordering, the write that records the connection ready — is the
    shipped code, so a connection that says it is ready here got there the way a
    real one does. Without this the helper below would quietly leave every
    connection ``not_set_up`` and the happy-path tests would be passing on a
    stub that hid a 409.
    """
    monkeypatch.setattr(inference_routes, "require_local_inference", lambda: None)
    monkeypatch.setattr(weights_module, "download", lambda connection, *, on_bytes=None: tmp_path)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    # The third seam, and the same rule: reading a published size is a hub
    # request, so leaving it real would reach the network on a machine carrying
    # the extra and quietly not on one without it.
    monkeypatch.setattr(
        weights_module,
        "download_size",
        lambda model_id, model_revision: DownloadSize(
            model_id=model_id,
            model_revision=model_revision,
            total_bytes=4_000_000_000,
            file_count=2,
        ),
    )


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture()
def project(client: TestClient) -> str:
    return project_with_schema(
        client,
        "suggesting",
        classes=[
            {"name": "thing", "geometries": ["bbox", "polygon"]},
            {"name": "tag", "geometries": ["classification_tag"]},
        ],
    )


def a_connection(
    client: TestClient,
    *,
    kind: str = "local",
    ready: bool = True,
    endpoint_url: str | None = None,
) -> str:
    body: dict[str, Any] = (
        {
            "name": f"c-{uuid4().hex[:6]}",
            "connection_type": "local",
            "model_id": "some/segmenter",
            "model_revision": "abc123",
            "device": "cpu",
            "precision": "fp32",
        }
        if kind == "local"
        else {
            "name": f"c-{uuid4().hex[:6]}",
            "connection_type": "http",
            "model_id": "some/model",
            "model_revision": "v1",
            "endpoint_url": endpoint_url or "https://example.invalid/predict",
        }
    )
    made = client.post("/inference/connections", json=body).json()
    if kind == "local" and ready:
        queued = client.post(f"/inference/connections/{made['id']}/download")
        assert queued.status_code == 202, queued.text
        assert (
            client.get(f"/inference/connections/{made['id']}").json()["setup_state"] == "ready"
        ), "the helper must leave a connection genuinely ready, not merely asked"
    return str(made["id"])


def an_asset(
    client: TestClient,
    runner: InlineDispatcher,
    project: str,
    tmp_path: Path,
    *,
    size: tuple[int, int] = (ASSET_WIDTH, ASSET_HEIGHT),
) -> str:
    write_image(tmp_path / "one.png", size=size)
    with (tmp_path / "one.png").open("rb") as handle:
        source = client.post(
            f"/projects/{project}/sources/images",
            files=[("files", ("one.png", handle, "image/png"))],
        ).json()
    client.post(f"/sources/{source['id']}/ingest-jobs", json={})
    runner.wait()
    return str(client.get(f"/projects/{project}/assets").json()["items"][0]["id"])


def ask(
    client: TestClient,
    *,
    project: str,
    asset: str,
    connection: str,
    allowed: list[str] | None = None,
    positive: list[dict[str, float]] | None = None,
    negative: list[dict[str, float]] | None = None,
    **parameters: Any,
) -> Any:
    return client.post(
        "/inference/suggest",
        json={
            "project_id": project,
            "asset_id": asset,
            "connection_id": connection,
            # Inside the fixture asset, which ``write_image`` makes 32 by 24 —
            # a default off the picture would make every happy path here a
            # bounds refusal rather than the answer it is asserting on.
            "positive": [{"x": 16.0, "y": 12.0}] if positive is None else positive,
            "negative": negative or [],
            "allowed_geometries": ["polygon"] if allowed is None else allowed,
            **parameters,
        },
    )


def block(x0: int, y0: int, x1: int, y1: int) -> list[list[bool]]:
    """A solid rectangle of lit pixels in the fixture asset's own frame."""
    return [
        [x0 <= x <= x1 and y0 <= y <= y1 for x in range(ASSET_WIDTH)] for y in range(ASSET_HEIGHT)
    ]


#: Big enough that the quarter-pixel tolerance floor is not what decides the vertex
#: count. On the ordinary fixture asset every tolerance step lands on the floor
#: and answers 20 vertices, which reports a working control and a dead one
#: identically.
ROOMY = (200, 200)


def disc(radius: int = 70, frame: tuple[int, int] = ROOMY) -> list[list[bool]]:
    """A filled circle — a shape whose vertex count actually moves with tolerance."""
    width, height = frame
    cx, cy = width // 2, height // 2
    return [
        [(x - cx) ** 2 + (y - cy) ** 2 <= radius * radius for x in range(width)]
        for y in range(height)
    ]


def two_blocks() -> list[list[bool]]:
    """Two separated rectangles, so ``fragments`` has something to tell apart."""
    grid = block(2, 3, 8, 9)
    for y in range(14, 21):
        for x in range(18, 25):
            grid[y][x] = True
    return grid


def scripted(
    monkeypatch: pytest.MonkeyPatch, mask: list[list[bool]], score: float = 0.82
) -> list[Any]:
    """Install a segmenter that answers with exactly that mask.

    A mask rather than a shape, because that is where the port stops now: every
    choice about which pieces become geometry, how their gaps are closed and how
    many vertices survive is made by shipped code on this side of it, which is
    what these tests are exercising.
    """
    asked: list[Any] = []

    class Segmenter:
        model_ref = "some/segmenter@abc123"

        def segment(self, request: Any) -> Any:
            asked.append(request)
            yield AssetSegmentation(
                asset_id=request.targets[0].asset_id,
                model_ref=self.model_ref,
                segments=(SegmentedMask(mask=mask, score=score),),
            )

    class Pool:
        def get(self, connection: Any, *, workspace_root: Path) -> Any:
            return Segmenter()

    monkeypatch.setattr(suggestions_module, "resident", Pool)
    return asked


@pytest.fixture()
def answering(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """A segmenter that answers from a script, installed where the route resolves one."""
    return scripted(monkeypatch, block(2, 3, 12, 9))


# --- refusals, and their order ------------------------------------------------


def test_a_connection_that_cannot_answer_is_refused_before_the_asset_is_looked_up(
    client: TestClient, project: str
) -> None:
    """Every request here names an asset that does not exist, and none is told about it:
    somebody part-way through setting a connection up should hear about the connection.
    409 rather than 500, because a state change — a download, or asking the endpoint —
    makes the identical request succeed."""
    for connection, status, code, remedy in (
        (str(uuid4()), 404, "INFERENCE_CONNECTION_NOT_FOUND", ""),
        (
            a_connection(client, ready=False),
            409,
            "INFERENCE_CONNECTION_NOT_SET_UP",
            "download_weights",
        ),
        (
            a_connection(client, kind="http"),
            409,
            "INFERENCE_CONNECTION_NOT_SET_UP",
            "test_endpoint",
        ),
    ):
        answer = ask(client, project=project, asset=str(uuid4()), connection=connection)
        assert answer.status_code == status
        assert answer.json()["code"] == code
        assert remedy in answer.json()["message"]


def test_a_request_the_contract_refuses_is_unprocessable_and_asks_no_model(
    client: TestClient, runner: InlineDispatcher, project: str, tmp_path: Path, answering: list[Any]
) -> None:
    """A gesture is the one call a client is most likely to grow a field on, and accepting
    one this build does not implement would answer 200 having ignored it. The retired
    settings (#557) are unknown fields too, so a client still sending one is told plainly.
    Everything else about the request is good, so only the named fault can refuse it."""
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)
    refusals: list[dict[str, Any]] = [
        # Negatives refine an answer; they cannot be the whole of a question.
        {"positive": []},
        {"allowed": []},
        {"threshold": 0.5},
        {"positive": [{"x": 16.0, "y": 12.0, "z": 1.0}]},
        {"fill_holes": 0.5},
        {"fragments": "all"},
        {"detail": "fine"},
        # Out of range is refused, never clamped.
        {"tolerance": 0.1},
        {"tolerance": 17},
    ]
    for fault in refusals:
        answer = ask(client, project=project, asset=asset, connection=connection, **fault)
        assert answer.status_code == 422, fault
        assert answer.json()["code"] == "VALIDATION_ERROR"
    assert answering == []


# --- a point that is not on the asset -----------------------------------------
#
# The fixture asset is 32 by 24. These are the refusals the browser's own hit
# test cannot cover, because no browser is involved: a script composing
# coordinates reaches the same route.


def test_a_point_off_the_asset_is_refused_as_prose_and_the_far_edge_is_still_on_it(
    client: TestClient, runner: InlineDispatcher, project: str, tmp_path: Path, answering: list[Any]
) -> None:
    """A caller with no picture in front of it debugs from the sentence alone, so it carries
    both halves: the coordinate that was sent, and the size that would have accepted one.

    The inclusive far edge is the half that agrees with the editor's hit test. If the
    server ever became exclusive, a press the editor allows on the last row of pixels
    would start answering 422 and the two would disagree about the same click.
    """
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)

    past = ask(
        client,
        project=project,
        asset=asset,
        connection=connection,
        positive=[{"x": 900.0, "y": 700.0}],
    )
    assert past.status_code == 422, past.text
    body = past.json()
    assert body["code"] == "PROMPT_POINT_OUT_OF_BOUNDS"
    assert "900" in body["message"] and "700" in body["message"]
    assert "32" in body["message"] and "24" in body["message"]
    assert body["detail"] is None

    negative = ask(
        client,
        project=project,
        asset=asset,
        connection=connection,
        positive=[{"x": 16.0, "y": 12.0}],
        negative=[{"x": -4.0, "y": 12.0}],
    )
    assert negative.json()["code"] == "PROMPT_POINT_OUT_OF_BOUNDS"
    assert not answering, "one bad point is not dropped so the rest can be answered"

    edge = ask(
        client,
        project=project,
        asset=asset,
        connection=connection,
        positive=[{"x": 32.0, "y": 24.0}],
    )
    assert edge.status_code == 200, edge.text
    assert edge.json()["regions"] != []
    assert answering[0].prompt.positive == ((32.0, 24.0),)


def test_an_unknown_asset_is_still_named_before_its_bounds_are(
    client: TestClient, project: str, answering: list[Any]
) -> None:
    """A missing asset has no size, so the 404 comes first and says so.

    The refusal order the orchestration documents, extended one step: telling a
    caller its coordinates are out of bounds on an asset that does not exist
    would be an answer about the wrong problem.
    """
    connection = a_connection(client)

    answer = ask(
        client,
        project=project,
        asset=str(uuid4()),
        connection=connection,
        positive=[{"x": 900.0, "y": 700.0}],
    )

    assert answer.status_code == 404
    assert answer.json()["code"] == "ASSET_NOT_FOUND"


@without_the_extra
def test_without_the_runtime_suggesting_is_refused_and_manual_labeling_is_not(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    connection = a_connection(client)
    batch_id, job_id = open_job(client, runner, tmp_path, images=1)
    (asset,) = asset_ids(client, batch_id)
    project = client.get(f"/batches/{batch_id}").json()["project_id"]

    refused = ask(client, project=project, asset=asset, connection=connection)
    assert refused.status_code == 500, refused.text
    assert refused.json()["code"] == "LOCAL_INFERENCE_UNAVAILABLE"

    written = client.post(f"/jobs/{job_id}/annotations", json=[a_box(asset)])
    assert written.status_code == 201, written.text
    (stored,) = written.json()["items"]
    edited = client.patch(
        f"/jobs/{job_id}/annotations",
        json=[
            {
                "id": stored["id"],
                "label_class": "sign",
                "attributes": {"occluded": False},
                "provenance": "human",
                "geometry": {"type": "bbox", "x": 2.0, "y": 2.0, "width": 9.0, "height": 9.0},
            }
        ],
    )
    assert edited.status_code == 200, edited.text
    assert client.get(f"/inference/connections/{connection}").status_code == 200
    assert client.get("/inference/connections").status_code == 200


# --- the answer ---------------------------------------------------------------


def test_a_click_comes_back_as_a_polygon_with_everything_the_editor_renders(
    client: TestClient, runner: InlineDispatcher, project: str, tmp_path: Path, answering: list[Any]
) -> None:
    """A suggestion is a proposal: accepting it is a separate write, so asking stores nothing.

    Every parameter is optional and `applied` says what was actually given, so a client
    that sent nothing can still render the controls at their positions. The contour is
    what lets the editor re-run the tolerance locally. The provider is handed bytes, not a
    path: a hosted one shares no filesystem.
    """
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)
    before = client.get(f"/projects/{project}/assets/{asset}").json()

    body = ask(
        client,
        project=project,
        asset=asset,
        connection=connection,
        negative=[{"x": 3.0, "y": 4.0}],
    ).json()

    assert body["model_ref"] == "some/segmenter@abc123"
    assert body["confidence"] == pytest.approx(0.82)
    (region,) = body["regions"]
    assert region["geometry"]["type"] == "polygon"
    assert region["geometry"]["points"] == [[2.25, 3.0], [12.75, 3.0], [13.0, 9.75], [2.25, 10.0]]
    assert len(region["contour"]) >= len(region["geometry"]["points"])
    assert region["contour"][0] == [2.25, 3.0], "the traced boundary, in the asset's own pixels"
    assert body["parameters"] == ["tolerance"]
    assert body["applied"] == {"tolerance": 1.0}
    assert client.get(f"/projects/{project}/assets/{asset}").json() == before

    (target,) = answering[0].targets
    assert isinstance(target.content, bytes) and target.content[:4] == b"\x89PNG"
    assert target.media_type == "image/png"
    assert answering[0].prompt.positive == ((16.0, 12.0),)
    assert answering[0].prompt.negative == ((3.0, 4.0),)

    coarse = ask(client, project=project, asset=asset, connection=connection, tolerance=4.0)
    assert coarse.json()["applied"] == {"tolerance": 4.0}


def test_a_click_says_whether_its_shape_restates_a_stored_label_of_the_class_named(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    batch, job = open_job(
        client,
        runner,
        tmp_path,
        images=1,
        classes=[
            {"name": "thing", "geometries": ["bbox", "polygon"]},
            {"name": "other", "geometries": ["bbox"]},
        ],
    )
    asset = asset_ids(client, batch)[0]
    connection = a_connection(client)
    project = client.get(f"/batches/{batch}").json()["project_id"]

    def clicked(**extra: Any) -> Any:
        return ask(
            client,
            project=project,
            asset=asset,
            connection=connection,
            allowed=["bbox"],
            positive=[{"x": 6.0, "y": 6.0}],
            **extra,
        ).json()["regions"]

    scripted(monkeypatch, block(2, 3, 12, 9))
    (fresh,) = clicked(label_class="thing")
    assert fresh["already_labeled"] is False
    label = a_box(asset, label_class="thing", attributes={}, geometry=fresh["geometry"])
    labels = f"/jobs/{job}/assets/{asset}/annotations"
    assert client.post(f"/jobs/{job}/annotations", json=[label]).status_code == 201
    before = client.get(labels).json()

    assert [one["already_labeled"] for one in clicked(label_class="thing")] == [True]
    assert [one["already_labeled"] for one in clicked(label_class="other")] == [False]
    assert [one["already_labeled"] for one in clicked()] == [None]
    scripted(monkeypatch, block(2, 3, 20, 18))
    assert [one["already_labeled"] for one in clicked(label_class="thing")] == [False]
    assert client.get(labels).json() == before


@pytest.mark.parametrize(
    ("label_class", "allowed"), [("boat", ["bbox"]), ("tag", ["bbox"])], ids=["unknown", "shape"]
)
def test_a_class_that_could_not_hold_the_shape_is_refused(
    client: TestClient,
    runner: InlineDispatcher,
    project: str,
    tmp_path: Path,
    answering: list[Any],
    label_class: str,
    allowed: list[str],
) -> None:
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)

    refused = ask(
        client,
        project=project,
        asset=asset,
        connection=connection,
        allowed=allowed,
        label_class=label_class,
    )

    assert refused.status_code == 422, refused.text
    assert refused.json()["code"] == "GEOMETRY_NOT_PRODUCED"
    assert answering == []


def test_a_tested_http_connection_suggests_through_its_endpoint(
    client: TestClient, runner: InlineDispatcher, project: str, tmp_path: Path
) -> None:
    """The one place the whole path — route, resolution, remote runner, mask
    pipeline — is proven over a real HTTP round trip rather than a scripted pool."""
    with serving_endpoint(capability="point_suggest") as endpoint:
        connection = a_connection(client, kind="http", endpoint_url=endpoint.url)
        tested = client.post(f"/inference/connections/{connection}/test-endpoint")
        assert tested.status_code == 200, tested.text
        asset = an_asset(client, runner, project, tmp_path)

        # Inside the fixture endpoint's lit rectangle, (2, 2) to (10, 10).
        answer = ask(
            client,
            project=project,
            asset=asset,
            connection=connection,
            positive=[{"x": 5.0, "y": 5.0}],
        )
        assert answer.status_code == 200, answer.text
        body = answer.json()

    assert body["model_ref"] == "fake/remote@1"
    (region,) = body["regions"]
    assert region["geometry"]["type"] == "polygon"


def test_a_class_that_holds_no_polygon_is_offered_only_what_it_can_hold(
    client: TestClient, runner: InlineDispatcher, project: str, tmp_path: Path, answering: list[Any]
) -> None:
    """A box class gets the outline's extent and a tag class gets nothing, which is not an
    error — the gesture simply has nothing to propose. Neither has a parameter to adjust:
    a client works none of this out, and an empty list is what tells it to render none.
    """
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)

    body = ask(client, project=project, asset=asset, connection=connection, allowed=["bbox"]).json()
    (region,) = body["regions"]
    assert region["geometry"] == {
        "type": "bbox",
        "x": 2.0,
        "y": 3.0,
        "width": 11.0,
        "height": 7.0,
    }
    assert region["contour"] == [], "a box is an extent, not something reduced from a contour"
    assert body["parameters"] == []

    tag = ask(
        client,
        project=project,
        asset=asset,
        connection=connection,
        allowed=["classification_tag"],
    ).json()
    assert tag["regions"] == []
    assert tag["parameters"] == []
    assert tag["model_ref"] == "some/segmenter@abc123", "still says who was asked"


# --- the parameters, and what the answer declares about them -------------------


def test_a_coarser_setting_comes_back_with_no_more_vertices(
    client: TestClient,
    runner: InlineDispatcher,
    project: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The tolerance reaching the shape at all, over HTTP.

    A disc rather than the rectangle the other tests use: a rectangle is four
    corners at every setting, so it would report a working control and a dead one
    identically.
    """
    scripted(monkeypatch, disc())
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path, size=ROOMY)

    counts = [
        len(
            ask(client, project=project, asset=asset, connection=connection, tolerance=t).json()[
                "regions"
            ][0]["geometry"]["points"]
        )
        for t in (8.0, 2.0, 0.5)
    ]
    assert counts[0] < counts[1] < counts[2], counts


def test_a_split_mask_is_one_polygon_and_one_union_box(
    client: TestClient,
    runner: InlineDispatcher,
    project: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Decision 4 over HTTP: a click asks about one object, however it arrived.

    A polygon class gets the piece under the click; a box class gets one box over
    both, because a mask in two pieces is nearly always one object seen around an
    occlusion.
    """
    scripted(monkeypatch, two_blocks())
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)

    outlined = ask(client, project=project, asset=asset, connection=connection).json()
    boxed = ask(
        client, project=project, asset=asset, connection=connection, allowed=["bbox"]
    ).json()

    assert len(outlined["regions"]) == 1
    assert len(boxed["regions"]) == 1
    box = boxed["regions"][0]["geometry"]
    outline = outlined["regions"][0]["geometry"]["points"]
    assert box["width"] > max(x for x, _ in outline) - min(x for x, _ in outline), (
        "the box spans both pieces, so it is wider than the piece the outline traced"
    )


# --- when the machine cannot carry it ----------------------------------------


def starving(monkeypatch: pytest.MonkeyPatch, failure: Exception) -> None:
    """Install a segmenter that dies of ``failure`` when it is asked.

    Built against ``PointSegmenter.segment`` rather than from memory, and the
    positive path of the same double is what every other test in this file
    exercises — so a fake that raises on entry cannot make an absence assertion
    here pass vacuously.
    """

    class Starved:
        model_ref = "facebook/sam3@3c879f3"

        def segment(self, request: Any) -> Any:
            raise failure

    class Pool:
        def get(self, connection: Any, *, workspace_root: Path) -> Any:
            return Starved()

    monkeypatch.setattr(suggestions_module, "resident", Pool)


def test_a_device_that_ran_out_of_memory_is_answered_with_what_to_do(
    client: TestClient,
    runner: InlineDispatcher,
    project: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The whole point of the refusal: a sentence somebody can act on.

    A person who meets this can pick a smaller model, move the connection to the
    CPU, or free the device — and none of those is reachable from an opaque 500
    naming an incident id.
    """
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)
    starving(
        monkeypatch,
        InferenceOutOfMemory(
            "running facebook/sam3@3c879f3 on cuda ran out of memory. Choose a smaller "
            "model, set this connection's device to 'cpu', or free cuda and try again."
        ),
    )

    answer = ask(client, project=project, asset=asset, connection=connection)
    body = answer.json()

    assert answer.status_code == 500
    assert body["code"] == "INFERENCE_OUT_OF_MEMORY"
    assert "smaller model" in body["message"]
    assert "cuda" in body["message"]
    # `expose_message` chooses which message is published; it never suppresses
    # `detail`, so a 5xx stays tracked in the log under the same id. What the
    # refusal must not do is make somebody read that id instead of the remedy.
    assert "incident" not in body["message"].casefold()
    assert "Traceback" not in body["message"]
    assert body["detail"]["incident_id"], "a 5xx stays traceable in the log"


def test_a_failure_that_is_not_an_allocation_failure_is_not_dressed_up_as_one(
    client: TestClient,
    runner: InlineDispatcher,
    project: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The other half of the contract, and the reason the rule is narrow.

    A defect reaches the boundary as itself and is answered as an internal error
    with an incident id — which ``tests/server/test_errors.py`` proves is what
    the boundary does with one. What is proved here is that nothing on the way
    quietly renamed it "out of memory".
    """
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)
    starving(monkeypatch, RuntimeError("expected scalar type Half but found Float"))

    with pytest.raises(RuntimeError, match="scalar type"):
        ask(client, project=project, asset=asset, connection=connection)


def test_a_point_cloud_asset_has_no_pixels_to_click(
    client: TestClient, project: str, tmp_path: Path, answering: list[Any]
) -> None:
    connection = a_connection(client)
    workspace = client.app.state.workspace_handle.get()  # type: ignore[attr-defined]
    source = SourceService(workspace).register_point_clouds(
        UUID(project), write_scans(tmp_path / "scans"), frame=ScanFrame.LIDAR_FLU
    )
    scan = IngestService(workspace).ingest(source.id).assets[0]

    answer = ask(client, project=project, asset=str(scan.id), connection=connection)

    assert answer.status_code == 422, answer.text
    assert answer.json()["code"] == "UNSUPPORTED_MEDIA"
    assert answering == []


def a_box_only_project(client: TestClient) -> str:
    return project_with_schema(client, "boxes", classes=[{"name": "thing", "geometries": ["bbox"]}])


def test_a_shape_no_class_admits_is_refused_rather_than_answered(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, answering: list[Any]
) -> None:
    """Widening ``allowed_geometries`` past the schema is the bypass this refuses."""
    project = a_box_only_project(client)
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)

    refused = ask(
        client, project=project, asset=asset, connection=connection, allowed=["bbox", "polygon"]
    )

    assert refused.status_code == 422, refused.text
    assert refused.json()["code"] == "GEOMETRY_NOT_PRODUCED"
    assert answering == [], "the model must not run for a request the schema would refuse"
    compatible = ask(client, project=project, asset=asset, connection=connection, allowed=["bbox"])
    assert compatible.status_code == 200, compatible.text


def test_a_project_without_a_schema_has_nothing_to_suggest_against(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, answering: list[Any]
) -> None:
    project = str(client.post("/projects", json={"name": "bare"}).json()["id"])
    connection = a_connection(client)
    asset = an_asset(client, runner, project, tmp_path)

    refused = ask(client, project=project, asset=asset, connection=connection)

    assert refused.status_code == 404, refused.text
    assert refused.json()["code"] == "SCHEMA_NOT_FOUND"
    assert answering == []


def test_a_batch_pin_keeps_its_own_shapes_after_the_schema_narrows(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path, answering: list[Any]
) -> None:
    """The editor judges work against the pin, so the pin's shapes stay suggestible."""
    batch_id, _ = open_job(
        client,
        runner,
        tmp_path,
        images=1,
        classes=[{"name": "thing", "geometries": ["polygon"]}],
    )
    project = client.get(f"/batches/{batch_id}").json()["project_id"]
    narrowed = client.post(
        f"/projects/{project}/schema/versions",
        json={"classes": [{"name": "thing", "geometries": ["bbox"]}]},
        params={"allow_destructive": True},
    )
    assert narrowed.status_code == 201, narrowed.text
    connection = a_connection(client)
    asset = asset_ids(client, batch_id)[0]

    pinned = ask(client, project=project, asset=asset, connection=connection, allowed=["polygon"])

    assert pinned.status_code == 200, pinned.text
