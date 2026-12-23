"""Importing a clip the server never sees: open a session, stream frames, commit or abort.

`test_sources.py`'s shape — a two-line fixture over `_api.py`, assertions at the
wire (status and `code`), and a closing guard sweep. What the service does with a
session is `tests/kernel/test_video_import_service.py`; nothing here restates it.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from starlette import formparsers
from tests.fixtures.media import write_image
from tests.server._api import api_client
from tests.server._openapi import operations

from visionset.kernel.services import VideoImportService
from visionset.kernel.services.video_import_service import MAX_OPEN_IMPORTS
from visionset.server.main import app
from visionset.server.models import WIRE_TEXT_MAX_LENGTH
from visionset.server.routes.video_imports import FRAMES_PER_REQUEST

FRAME_SIZE = (32, 24)

#: A four-second clip, which at the default rate of one frame a second is four
#: grid points — small enough that a test can fill a whole session.
METADATA = {
    "width": FRAME_SIZE[0],
    "height": FRAME_SIZE[1],
    "fps": 10.0,
    "duration_seconds": 4.0,
    "codec": "h264",
}
EXPECTED = 4


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws") as made:
        yield made


@pytest.fixture()
def project(client: TestClient) -> str:
    response = client.post("/projects", json={"name": "road-signs"})
    assert response.status_code == 201, response.text
    project_id: str = response.json()["id"]
    return project_id


def start(client: TestClient, project: str, **body: Any) -> Any:
    return client.post(
        f"/projects/{project}/video-imports",
        json={"display_name": "drive.mp4", "metadata": METADATA, **body},
    )


@pytest.fixture()
def session(client: TestClient, project: str) -> str:
    response = start(client, project)
    assert response.status_code == 201, response.text
    import_id: str = response.json()["id"]
    return import_id


def jpeg(tmp_path: Path, *, seed: int, size: tuple[int, int] = FRAME_SIZE) -> bytes:
    path = tmp_path / "made" / f"{seed}-{size[0]}x{size[1]}.jpg"
    return write_image(path, size=size, seed=seed).read_bytes()


#: The most one JPEG comment segment's payload may hold: the length field is two
#: bytes and counts itself.
_COMMENT_PAYLOAD = 0xFFFF - 2


def padded_jpeg(padding: int) -> bytes:
    """A frame of the ordinary geometry, made heavy by comment segments and nothing else.

    `COM` carries no image data, so every decoder skips it and the picture is
    exactly what an unpadded one would be — which is the point: the only thing
    wrong with this part is its size.
    """
    buffer = BytesIO()
    Image.new("RGB", FRAME_SIZE, (10, 20, 30)).save(buffer, format="JPEG", quality=95)
    body = buffer.getvalue()
    segments = b""
    while padding > 0:
        take = min(padding, _COMMENT_PAYLOAD)
        segments += b"\xff\xfe" + (take + 2).to_bytes(2, "big") + b"x" * take
        padding -= take
    return body[:2] + segments + body[2:]


def described(ordinal: int, **over: Any) -> dict[str, Any]:
    return {
        "ordinal": ordinal,
        "requested_timestamp": float(ordinal),
        "source_timestamp": None,
        "width": FRAME_SIZE[0],
        "height": FRAME_SIZE[1],
        **over,
    }


def post_frames(
    client: TestClient,
    import_id: str,
    parts: Sequence[bytes],
    descriptors: Sequence[dict[str, Any]] | str,
) -> Any:
    payload = descriptors if isinstance(descriptors, str) else json.dumps(list(descriptors))
    return client.post(
        f"/video-imports/{import_id}/frames",
        files=[
            ("files", (f"frame-{index}.jpg", part, "image/jpeg"))
            for index, part in enumerate(parts)
        ],
        data={"descriptors": payload},
    )


def approved_batch(client: TestClient, project: str, tmp_path: Path) -> str:
    """A batch past `draft`: frames imported into it, a schema published, then approved."""
    import_id = start(client, project, batch_name="already cut").json()["id"]
    send(client, import_id, tmp_path, *range(EXPECTED))
    batch_id: str = client.post(f"/video-imports/{import_id}/commit").json()["id"]
    client.post(
        f"/projects/{project}/schema/versions",
        json={"classes": [{"name": "thing", "geometries": ["bbox"]}]},
    )
    assert client.post(f"/batches/{batch_id}/approve").status_code == 200
    return batch_id


def send(client: TestClient, import_id: str, tmp_path: Path, *ordinals: int) -> Any:
    """Materialize and post one frame per ordinal, each with its own bytes."""
    return post_frames(
        client,
        import_id,
        [jpeg(tmp_path, seed=ordinal) for ordinal in ordinals],
        [described(ordinal) for ordinal in ordinals],
    )


# --- no video ever crosses the wire ------------------------------------------


def test_starting_an_import_takes_metadata_and_refuses_a_file(
    client: TestClient, project: str
) -> None:
    """The whole point of the session: the clip stays on the machine that has it."""
    response = client.post(
        f"/projects/{project}/video-imports",
        files={"file": ("drive.mp4", b"\x00\x00\x00 ftypisom", "video/mp4")},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_no_operation_in_the_contract_accepts_video_bytes() -> None:
    spec = app.openapi()

    accepting = [
        f"{method.upper()} {path} ({media})"
        for path, method, operation in operations(spec)
        for media in (operation.get("requestBody") or {}).get("content", {})
        if media.startswith("video/")
    ]

    assert accepting == []
    assert [path for path in spec["paths"] if path.endswith("/sources/video")] == []


# --- opening a session -------------------------------------------------------


def test_starting_an_import_opens_it_and_registers_a_video_source_of_its_own(
    client: TestClient, project: str
) -> None:
    response = start(client, project)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["project_id"] == project
    assert body["state"] == "open"
    # The server's own count over the declared selection, never the client's.
    assert body["expected_frame_count"] == EXPECTED
    assert body["received_frame_count"] == 0
    assert body["batch_id"] is None
    source = client.get(f"/sources/{body['source_id']}")
    assert source.status_code == 200
    assert source.json()["kind"] == "video"
    assert source.json()["video"]["extraction_fps"] == 1.0

    cut = start(
        client,
        project,
        materializer="mediabunny/1.56.1",
        extraction_fps=2,
        ranges=[
            {"start_seconds": 1.2, "end_seconds": 1.8},
            {"start_seconds": 0.2, "end_seconds": 1.5},
        ],
        scale_percent=50,
    ).json()
    assert cut["source_id"] != body["source_id"]
    video = client.get(f"/sources/{cut['source_id']}").json()["video"]
    assert video["ranges"] == [{"start_seconds": 0.2, "end_seconds": 1.8}]
    assert video["scale_percent"] == 50
    # A record no client can read is a record that cannot make anything legible.
    assert (video["materializer"], video["policy_version"]) == ("mediabunny/1.56.1", 1)


def test_an_import_that_cannot_be_started_is_refused_with_its_code(
    client: TestClient, project: str
) -> None:
    cases: list[tuple[dict[str, Any], int, str]] = [
        # Narrower than one interval at the rate: the kernel's bare ValueError never 500s.
        ({"ranges": [{"start_seconds": 0.5, "end_seconds": 0.6}]}, 422, "VALIDATION_ERROR"),
        # Every field in bounds, their product not: only the ceiling sees it.
        (
            {"metadata": {**METADATA, "duration_seconds": 1e18}, "extraction_fps": 1e5},
            422,
            "VIDEO_IMPORT_TOO_LARGE",
        ),
        ({"display_name": "   "}, 422, "INVALID_NAME"),
        ({"group_label": "   "}, 422, "INVALID_NAME"),
        # A body that names a batch and asks for a new one says two different things.
        ({"batch_id": str(uuid4()), "batch_name": "drive"}, 422, "VALIDATION_ERROR"),
        ({"batch_id": str(uuid4())}, 404, "BATCH_NOT_FOUND"),
    ]
    for body, status, code in cases:
        response = start(client, project, **body)
        assert response.status_code == status, response.text
        assert response.json()["code"] == code, body

    unknown = start(client, str(uuid4()))
    assert (unknown.status_code, unknown.json()["code"]) == (404, "PROJECT_NOT_FOUND")
    assert client.get(f"/projects/{project}/sources").json()["total"] == 0


def test_a_non_finite_number_in_the_body_is_422_rather_than_a_500(
    client: TestClient, project: str
) -> None:
    """`1e400` is valid JSON and parses to `inf`, which satisfies `gt=0`.

    Sent raw, because `json.dumps` refuses to write it: a client that is not
    Python's own serializer has no such scruple, and this is what such a body
    used to do — reach `expected_frames` and raise `OverflowError`, which is
    neither a kernel error nor a request error and so answers 500.
    """
    body = json.dumps({"display_name": "drive.mp4", "metadata": METADATA}).replace(
        '"duration_seconds": 4.0', '"duration_seconds": 1e400'
    )

    response = client.post(
        f"/projects/{project}/video-imports",
        content=body,
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_a_project_may_not_hold_more_open_sessions_than_the_cap(
    client: TestClient, project: str
) -> None:
    """Opening a session writes rows; without a cap that is an unbounded write."""
    for _ in range(MAX_OPEN_IMPORTS):
        assert start(client, project).status_code == 201

    response = start(client, project)

    assert response.status_code == 409, response.text
    assert response.json()["code"] == "TOO_MANY_OPEN_VIDEO_IMPORTS"


def test_a_frame_the_session_cannot_hold_is_refused_and_not_staged(
    client: TestClient, session: str, tmp_path: Path
) -> None:
    """The heavy part is a **valid** JPEG of exactly the geometry this session stores, made
    heavy by padding segments, so without the weight ceiling it is accepted:
    `FRAMES_PER_REQUEST` bounds how many parts arrive and never how big one is, and
    Starlette's `max_part_size` skips anything with a file behind it. That the refusal
    comes before the decode is `tests/kernel/test_video_import_service.py`'s.

    `requested_timestamp` is the ordinal's grid point, derived here and not taken: a body
    claiming 9000 used to be written straight onto the asset. A sample drawn for a grid
    point is the last one at or before it, never a later one, inside the clip or past it.
    """
    bigger = (FRAME_SIZE[0] * 2, FRAME_SIZE[1] * 2)
    png = write_image(tmp_path / "made" / "frame.png", size=FRAME_SIZE, seed=0).read_bytes()
    first, second = jpeg(tmp_path, seed=0), jpeg(tmp_path, seed=1)
    media, grid = "UNSUPPORTED_MEDIA", "FRAME_TIMESTAMP_OFF_GRID"
    for part, descriptor, code in (
        # Frame and descriptor agree; what they disagree with is the session.
        (
            jpeg(tmp_path, seed=0, size=bigger),
            described(0, width=bigger[0], height=bigger[1]),
            media,
        ),
        (padded_jpeg(200_000), described(0), media),
        (png, described(0), media),
        (b"not an image at all", described(0), media),
        (first, described(0, width=FRAME_SIZE[0] * 2), media),
        (second, described(1, requested_timestamp=9000.0), grid),
        (second, described(1, source_timestamp=1.5), grid),
        (second, described(1, source_timestamp=99.0), grid),
        (first, described(EXPECTED), "FRAME_ORDINAL_OUT_OF_RANGE"),
    ):
        response = post_frames(client, session, [part], [descriptor])
        assert response.status_code == 422, response.text
        assert response.json()["code"] == code, descriptor
    assert client.get(f"/video-imports/{session}").json()["received_frame_count"] == 0


def _declared_with(field: str, value: str) -> dict[str, Any]:
    if field == "codec":
        return {"metadata": {**METADATA, "codec": value}}
    return {field: value}


def test_a_declared_string_is_bounded_at_the_wire(client: TestClient, project: str) -> None:
    for field in ("display_name", "batch_name", "materializer", "codec", "group_label"):
        at_limit = start(client, project, **_declared_with(field, "x" * WIRE_TEXT_MAX_LENGTH))
        over = start(client, project, **_declared_with(field, "x" * (WIRE_TEXT_MAX_LENGTH + 1)))

        assert at_limit.status_code == 201, at_limit.text
        assert over.status_code == 422, over.text
        assert over.json()["code"] == "VALIDATION_ERROR"
        assert over.json()["detail"]["errors"][0]["type"] == "string_too_long"


def test_a_target_batch_past_draft_is_409_before_a_frame_is_decoded(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    response = start(client, project, batch_id=approved_batch(client, project, tmp_path))

    assert response.status_code == 409
    assert response.json()["code"] == "BATCH_NOT_EDITABLE"


# --- reading -----------------------------------------------------------------


def test_an_unknown_import_is_404_on_every_route(client: TestClient, tmp_path: Path) -> None:
    unknown = f"/video-imports/{uuid4()}"
    for response in (
        client.get(unknown),
        send(client, str(uuid4()), tmp_path, 0),
        client.post(f"{unknown}/commit"),
        client.delete(unknown),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == "VIDEO_IMPORT_NOT_FOUND"


# --- staging frames ----------------------------------------------------------


def test_appending_frames_advances_the_session_and_nothing_else(
    client: TestClient, project: str, session: str, tmp_path: Path
) -> None:
    """Nothing staged is an asset, which is the invariant the session exists for; a frame
    sent again is a retry rather than progress; and aborting leaves the project as it was."""
    appended = send(client, session, tmp_path, 0, 1)
    assert appended.status_code == 200, appended.text
    assert appended.json()["received_frame_count"] == 2
    assert appended.json()["state"] == "open"
    again = send(client, session, tmp_path, 1)
    assert again.status_code == 200, again.text
    assert again.json()["received_frame_count"] == 2

    other = post_frames(client, session, [jpeg(tmp_path, seed=99)], [described(0)])
    assert other.status_code == 409, other.text
    assert other.json()["code"] == "FRAME_CONTENT_CONFLICT"
    early = client.post(f"/video-imports/{session}/commit")
    assert early.status_code == 409, early.text
    assert early.json()["code"] == "VIDEO_IMPORT_INCOMPLETE"

    read = client.get(f"/video-imports/{session}")
    assert read.status_code == 200
    assert read.json()["received_frame_count"] == 2
    assert read.json()["expected_frame_count"] == EXPECTED

    def untouched() -> bool:
        listings = [client.get(f"/projects/{project}/{one}") for one in ("assets", "batches")]
        return [one.json()["total"] for one in listings] == [0, 0]

    assert untouched()
    for _ in range(2):
        response = client.delete(f"/video-imports/{session}")
        assert response.status_code == 204, response.text
    assert client.get(f"/video-imports/{session}").json()["state"] == "aborted"
    assert untouched()


# --- the chunk is bounded ----------------------------------------------------


def test_more_parts_than_the_cap_are_refused(
    client: TestClient, session: str, tmp_path: Path
) -> None:
    """A whole extraction in one request is what this route exists not to accept."""
    over = FRAMES_PER_REQUEST + 1
    frame = jpeg(tmp_path, seed=0)

    response = post_frames(
        client, session, [frame] * over, [described(index) for index in range(over)]
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert response.json()["detail"]["errors"][0]["loc"] == ["body", "files"]
    assert str(FRAMES_PER_REQUEST) in response.text


def test_the_part_past_the_cap_is_refused_before_it_is_spooled(
    client: TestClient, session: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The parser stops at the cap, rather than spooling every part for the handler to count."""
    spooled: list[object] = []
    real = formparsers.SpooledTemporaryFile

    def counting(*args: Any, **kwargs: Any) -> Any:
        spooled.append(None)
        return real(*args, **kwargs)

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", counting)
    appended: list[object] = []
    monkeypatch.setattr(
        VideoImportService, "append_frames", lambda *args, **kwargs: appended.append(args)
    )
    over = FRAMES_PER_REQUEST + 8
    frame = jpeg(tmp_path, seed=0)

    response = post_frames(
        client, session, [frame] * over, [described(index) for index in range(over)]
    )

    assert response.status_code == 422, response.text
    assert len(spooled) == FRAMES_PER_REQUEST
    assert appended == []


def test_exactly_the_cap_is_accepted_by_the_parser(
    client: TestClient, session: str, tmp_path: Path
) -> None:
    """At the cap the request reaches the session, which then judges the frames themselves."""
    frame = jpeg(tmp_path, seed=0)

    response = post_frames(
        client,
        session,
        [frame] * FRAMES_PER_REQUEST,
        [described(index) for index in range(FRAMES_PER_REQUEST)],
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "FRAME_ORDINAL_OUT_OF_RANGE"


def test_descriptors_that_do_not_describe_the_parts_are_refused(
    client: TestClient, session: str, tmp_path: Path
) -> None:
    frame, other = jpeg(tmp_path, seed=0), jpeg(tmp_path, seed=1)
    malformed = ("not json", '[{"ordinal": -1}]', '[{"ordinal": 0}]', '{"ordinal": 0}')
    responses = [post_frames(client, session, [frame], bad) for bad in malformed]
    responses.append(post_frames(client, session, [frame, other], [described(0)]))
    for response in responses:
        assert response.status_code == 422, response.text
        assert response.json()["code"] == "VALIDATION_ERROR"


# --- committing --------------------------------------------------------------


def test_committing_a_complete_import_answers_the_batch_it_made_and_closes_it(
    client: TestClient, project: str, session: str, tmp_path: Path
) -> None:
    """A client that retried a timed-out commit must not get a second batch."""
    send(client, session, tmp_path, *range(EXPECTED))

    response = client.post(f"/video-imports/{session}/commit")

    assert response.status_code == 200, response.text
    batch = response.json()
    assert batch["project_id"] == project
    assert batch["state"] == "draft"
    assert batch["asset_count"] == EXPECTED
    assert batch["name"] == "drive.mp4"
    assert client.get(f"/batches/{batch['id']}/assets").json()["total"] == EXPECTED

    again = client.post(f"/video-imports/{session}/commit")
    assert (again.status_code, again.json()["id"]) == (200, batch["id"])
    assert client.get(f"/projects/{project}/batches").json()["total"] == 1
    for refused in (
        send(client, session, tmp_path, 0),
        client.delete(f"/video-imports/{session}"),
    ):
        assert refused.status_code == 409, refused.text
        assert refused.json()["code"] == "VIDEO_IMPORT_NOT_OPEN"
    closed = client.get(f"/video-imports/{session}").json()
    assert closed["state"] == "committed"
    assert closed["batch_id"] == batch["id"]


def test_committing_adds_to_the_draft_the_import_named(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """The capability the old server-side video path had: join a batch already there."""
    first = start(client, project, batch_name="drive, morning").json()["id"]
    send(client, first, tmp_path, *range(EXPECTED))
    existing = client.post(f"/video-imports/{first}/commit").json()

    second = start(client, project, batch_id=existing["id"]).json()["id"]
    post_frames(
        client,
        second,
        [jpeg(tmp_path, seed=100 + ordinal) for ordinal in range(EXPECTED)],
        [described(ordinal) for ordinal in range(EXPECTED)],
    )
    batch = client.post(f"/video-imports/{second}/commit").json()

    assert batch["id"] == existing["id"]
    assert batch["name"] == "drive, morning"
    assert batch["asset_count"] == existing["asset_count"] + EXPECTED


def test_committing_into_a_deleted_target_batch_is_404(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """The contract this route publishes, which used to be false.

    `target_batch_id` carried `ON DELETE SET NULL`, so a deleted target read back
    as "nobody named one" and the commit invented a batch of its own — the one
    outcome nobody asked for, in place of the refusal documented here.
    """
    first = start(client, project, batch_name="drive, morning").json()["id"]
    send(client, first, tmp_path, *range(EXPECTED))
    existing = client.post(f"/video-imports/{first}/commit").json()["id"]

    second = start(client, project, batch_id=existing).json()["id"]
    post_frames(
        client,
        second,
        [jpeg(tmp_path, seed=200 + ordinal) for ordinal in range(EXPECTED)],
        [described(ordinal) for ordinal in range(EXPECTED)],
    )
    assert client.delete(f"/batches/{existing}?confirm=true").status_code == 204

    response = client.post(f"/video-imports/{second}/commit")

    assert response.status_code == 404, response.text
    assert response.json()["code"] == "BATCH_NOT_FOUND"
    assert client.get(f"/projects/{project}/batches").json()["total"] == 0


def test_a_clip_range_that_does_not_start_at_zero_is_importable(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """An ordinal is an extraction-grid index, not a position within the selection.

    The UI lets a range be dragged anywhere in the clip, and every such session
    was refused frame by frame — a 422 partway through a long decode.
    """
    import_id = start(
        client,
        project,
        ranges=[{"start_seconds": 2.0, "end_seconds": 4.0}],
    ).json()["id"]
    assert client.get(f"/video-imports/{import_id}").json()["expected_frame_count"] == 2

    # `0` is inside the count and outside a selection that starts at two seconds.
    outside = post_frames(client, import_id, [jpeg(tmp_path, seed=0)], [described(0)])
    assert outside.status_code == 422, outside.text
    assert outside.json()["code"] == "FRAME_ORDINAL_OUT_OF_RANGE"

    response = post_frames(
        client,
        import_id,
        [jpeg(tmp_path, seed=ordinal) for ordinal in (2, 3)],
        [described(ordinal) for ordinal in (2, 3)],
    )

    assert response.status_code == 200, response.text
    assert response.json()["received_frame_count"] == 2
    assert client.post(f"/video-imports/{import_id}/commit").status_code == 200


def test_a_video_source_cannot_be_asked_for_an_ingest_run(client: TestClient, project: str) -> None:
    """It answered `202` and then died on a bare `FileNotFoundError`, which is a 500.

    The batch it named came from the source's locator, which is the opaque
    `video-import:<uuid>` no wire model publishes.
    """
    import_id = start(client, project).json()["id"]
    source_id = client.get(f"/video-imports/{import_id}").json()["source_id"]

    response = client.post(f"/sources/{source_id}/ingest-jobs")

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "UNSUPPORTED_MEDIA"
    assert "video-import:" not in response.text
    assert client.get(f"/sources/{source_id}/ingest-jobs").json()["total"] == 0


# --- the guard ---------------------------------------------------------------


def test_every_video_import_route_refuses_a_request_with_no_token(
    client: TestClient, project: str
) -> None:
    one = f"/video-imports/{UUID(int=0)}"
    for method, path in (
        ("POST", f"/projects/{project}/video-imports"),
        ("GET", one),
        ("POST", f"{one}/frames"),
        ("POST", f"{one}/commit"),
        ("DELETE", one),
    ):
        response = client.request(method, path, headers={"Authorization": ""})
        assert response.status_code == 401, f"{method} {path}"
        assert response.json()["code"] == "UNAUTHORIZED"
