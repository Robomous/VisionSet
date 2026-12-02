"""Registering a source over HTTP: upload, list, read, refuse.

`test_projects.py`'s shape — a two-line fixture over `_api.py`, assertions at
the wire (status and `code`), and a closing guard sweep. What the kernel does
with a source is `tests/kernel/test_source_service.py`; nothing here restates it.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.media import write_image
from tests.server._api import api_client

from visionset.server import uploads
from visionset.server.models import WIRE_TEXT_MAX_LENGTH
from visionset.server.routes import sources as sources_routes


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


def image_part(tmp_path: Path, name: str, seed: int = 0) -> tuple[str, tuple[str, bytes, str]]:
    path = write_image(tmp_path / "made" / name, seed=seed)
    return ("files", (name, path.read_bytes(), "image/png"))


def post_images(client: TestClient, project: str, *parts: Any) -> Any:
    return client.post(f"/projects/{project}/sources/images", files=list(parts))


# --- registering stills ------------------------------------------------------


def test_uploading_images_registers_a_directory_source(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    response = post_images(client, project, image_part(tmp_path, "a.png", 1))

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["kind"] == "image_directory"
    assert body["project_id"] == project
    assert body["video"] is None


def test_nothing_is_decoded_at_registration(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """A file that is not an image registers fine and is reported at ingest instead."""
    (tmp_path / "made").mkdir(parents=True, exist_ok=True)
    (tmp_path / "made" / "notes.txt").write_bytes(b"not an image")

    response = post_images(client, project, ("files", ("notes.txt", b"not an image", "text/plain")))

    assert response.status_code == 201, response.text


def test_uploading_the_same_images_again_returns_the_same_source(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """Staging is content-addressed and registration is idempotent on the path."""
    first = post_images(client, project, image_part(tmp_path, "a.png", 1))
    second = post_images(client, project, image_part(tmp_path, "a.png", 1))

    assert first.json()["id"] == second.json()["id"]


def test_a_traversing_filename_is_reduced_to_its_last_component(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    path = write_image(tmp_path / "made" / "a.png", seed=1)
    response = post_images(
        client, project, ("files", ("../../escaped.png", path.read_bytes(), "image/png"))
    )

    assert response.status_code == 201, response.text
    assert not (tmp_path / "escaped.png").exists()


def test_uploading_images_to_an_unknown_project_is_404(client: TestClient, tmp_path: Path) -> None:
    response = post_images(client, str(uuid4()), image_part(tmp_path, "a.png"))

    assert response.status_code == 404
    assert response.json()["code"] == "PROJECT_NOT_FOUND"


# --- the display name ---------------------------------------------------------


def test_a_stated_name_becomes_the_source_name(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    response = client.post(
        f"/projects/{project}/sources/images",
        files=[image_part(tmp_path, "a.png", 1)],
        data={"name": "dashcam morning run"},
    )

    assert response.status_code == 201, response.text
    assert response.json()["name"] == "dashcam morning run"


def test_an_unnamed_upload_is_still_called_by_its_staged_digest(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """The unnamed default, pinned as the default rather than fixed by stealth.

    Staging is content-addressed, so the directory an upload registers is named
    by a sha-256 digest — which is what an upload that states no name is called.
    Whether the UI *offers* a name is its business; the wire must not invent one.
    """
    response = post_images(client, project, image_part(tmp_path, "a.png", 1))

    assert response.status_code == 201, response.text
    name = response.json()["name"]
    assert len(name) == 64 and set(name) <= set("0123456789abcdef")


def test_reuploading_with_a_new_name_renames_the_same_source(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """Identity is the content-addressed path; the name is a label on it."""
    first = client.post(
        f"/projects/{project}/sources/images",
        files=[image_part(tmp_path, "a.png", 1)],
        data={"name": "one"},
    )
    second = client.post(
        f"/projects/{project}/sources/images",
        files=[image_part(tmp_path, "a.png", 1)],
        data={"name": "two"},
    )

    assert second.json()["id"] == first.json()["id"]
    assert second.json()["name"] == "two"


def test_a_nameless_reupload_keeps_the_stated_name(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    named = client.post(
        f"/projects/{project}/sources/images",
        files=[image_part(tmp_path, "a.png", 1)],
        data={"name": "kept"},
    )
    again = post_images(client, project, image_part(tmp_path, "a.png", 1))

    assert again.json()["id"] == named.json()["id"]
    assert again.json()["name"] == "kept"


def test_a_blank_name_is_422_with_the_kernel_wording(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """The rule: the domain refuses with a mapped error, so no wire validator
    restates it — the refusal below is ``InvalidName``'s own."""
    response = client.post(
        f"/projects/{project}/sources/images",
        files=[image_part(tmp_path, "a.png", 1)],
        data={"name": "   "},
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "INVALID_NAME"


def test_a_stated_name_is_bounded_at_the_wire(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    at_limit = client.post(
        f"/projects/{project}/sources/images",
        files=[image_part(tmp_path, "a.png", 1)],
        data={"name": "x" * WIRE_TEXT_MAX_LENGTH},
    )
    over = client.post(
        f"/projects/{project}/sources/images",
        files=[image_part(tmp_path, "b.png", 2)],
        data={"name": "x" * (WIRE_TEXT_MAX_LENGTH + 1)},
    )

    assert at_limit.status_code == 201, at_limit.text
    assert over.status_code == 422, over.text
    assert over.json()["code"] == "VALIDATION_ERROR"
    assert over.json()["detail"]["errors"][0]["type"] == "string_too_long"


# --- the route that used to take a clip --------------------------------------


def test_uploading_a_clip_is_gone_rather_than_deprecated(client: TestClient, project: str) -> None:
    """No source route takes a clip, and no shim pretends otherwise.

    A clip is a video import a client streams frames into — `test_video_imports.py`
    — or a video ingest — `test_video_ingests.py` — so the old upload route answers
    404 like any other path this API does not have.
    """
    response = client.post(
        f"/projects/{project}/sources/video",
        files={"file": ("drive.mp4", b"not a video either", "video/mp4")},
    )

    assert response.status_code == 404


# --- reading -----------------------------------------------------------------


def test_listing_a_project_with_no_sources_is_an_empty_page(
    client: TestClient, project: str
) -> None:
    response = client.get(f"/projects/{project}/sources")

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}


def test_listing_returns_every_source_of_that_project(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    post_images(client, project, image_part(tmp_path, "a.png", 1))
    post_images(client, project, image_part(tmp_path, "b.png", 2))

    body = client.get(f"/projects/{project}/sources").json()

    assert body["total"] == 2
    assert len(body["items"]) == 2


def test_reading_a_source_by_id(client: TestClient, project: str, tmp_path: Path) -> None:
    created = post_images(client, project, image_part(tmp_path, "a.png", 1)).json()

    response = client.get(f"/sources/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_a_source_never_publishes_its_path(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """It is a server-side path inside the workspace, and no client can use one."""
    body = post_images(client, project, image_part(tmp_path, "a.png", 1)).json()

    assert "path" not in body
    assert set(body) == {"id", "project_id", "kind", "name", "registered_at", "video", "frame"}


def test_reading_an_unknown_source_is_404(client: TestClient) -> None:
    response = client.get(f"/sources/{uuid4()}")

    assert response.status_code == 404
    assert response.json()["code"] == "SOURCE_NOT_FOUND"


def test_a_malformed_source_id_is_422_not_404(client: TestClient) -> None:
    response = client.get("/sources/not-a-uuid")

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_listing_sources_of_an_unknown_project_is_404(client: TestClient) -> None:
    response = client.get(f"/projects/{uuid4()}/sources")

    assert response.status_code == 404
    assert response.json()["code"] == "PROJECT_NOT_FOUND"


# --- the guard ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/projects/{project}/sources/images"),
        ("GET", "/projects/{project}/sources"),
        ("GET", "/sources/00000000-0000-0000-0000-000000000000"),
        ("POST", "/sources/00000000-0000-0000-0000-000000000000/ingest-jobs"),
        ("GET", "/sources/00000000-0000-0000-0000-000000000000/ingest-jobs"),
    ],
)
def test_every_source_route_refuses_a_request_with_no_token(
    client: TestClient, project: str, method: str, path: str
) -> None:
    response = client.request(method, path.format(project=project), headers={"Authorization": ""})

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


# --- the declared size --------------------------------------------------------


def test_a_declared_body_over_the_request_cap_is_refused_before_it_is_staged(
    client: TestClient, project: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", 64)
    staged: list[object] = []
    monkeypatch.setattr(sources_routes, "stage", lambda *args: staged.append(args))

    response = post_images(client, project, image_part(tmp_path, "a.png", 1))

    assert response.status_code == 413, response.text
    assert response.json()["code"] == "UPLOAD_TOO_LARGE"
    assert "a request may hold" in response.text
    assert staged == []


# --- the undeclared size ------------------------------------------------------

BOUNDARY = "visionset-test-boundary"


def multipart(name: str, content: bytes) -> bytes:
    return (
        (
            f"--{BOUNDARY}\r\n"
            f'Content-Disposition: form-data; name="files"; filename="{name}"\r\n'
            "Content-Type: image/png\r\n\r\n"
        ).encode()
        + content
        + f"\r\n--{BOUNDARY}--\r\n".encode()
    )


def post_chunked(client: TestClient, path: str, body: bytes) -> Any:
    def chunks() -> Iterator[bytes]:
        yield body

    return client.post(
        path,
        content=chunks(),
        headers={"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"},
    )


@pytest.mark.parametrize("kind", ["images", "point-clouds"])
def test_a_chunked_body_over_the_request_cap_is_413_and_leaves_nothing_staged(
    client: TestClient, project: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", 1024)
    staged: list[object] = []
    real_stage = sources_routes.stage

    def spy(*args: Any) -> Any:
        staged.append(args)
        return real_stage(*args)

    monkeypatch.setattr(sources_routes, "stage", spy)

    response = post_chunked(
        client, f"/projects/{project}/sources/{kind}", multipart("a.png", b"x" * 2048)
    )

    assert response.status_code == 413, response.text
    assert response.json()["code"] == "UPLOAD_TOO_LARGE"
    assert "content-length" not in response.request.headers
    assert staged == []
    uploads_root = tmp_path / "ws" / uploads.UPLOADS_DIRNAME
    assert not uploads_root.exists() or list(uploads_root.iterdir()) == []


def test_a_chunked_body_within_the_cap_still_registers(
    client: TestClient, project: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", 64 * 1024)
    png = write_image(tmp_path / "made" / "a.png", seed=3).read_bytes()

    response = post_chunked(client, f"/projects/{project}/sources/images", multipart("a.png", png))

    assert response.status_code == 201, response.text


def asgi_post(
    client: TestClient, path: str, messages: list[bytes], *, then: str = "end"
) -> tuple[list[dict[str, Any]], int]:
    """POST ``messages`` as separate body messages over raw ASGI, without a ``Content-Length``.

    ``then="disconnect"`` has the client vanish after the last message instead
    of ending the body. Answers what the app sent and how many body bytes it pulled.
    """
    pending = list(messages)
    pulled = 0
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        nonlocal pulled
        if not pending:
            return {"type": "http.disconnect"}
        body = pending.pop(0)
        pulled += len(body)
        more = bool(pending) or then == "disconnect"
        return {"type": "http.request", "body": body, "more_body": more}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "server": ("testserver", 80),
        "client": ("testclient", 50000),
        "headers": [
            (b"host", b"testserver"),
            (b"authorization", client.headers["Authorization"].encode()),
            (b"content-type", f"multipart/form-data; boundary={BOUNDARY}".encode()),
            (b"transfer-encoding", b"chunked"),
        ],
    }
    assert client.portal is not None
    client.portal.call(client.app, scope, receive, send)
    return sent, pulled


def test_a_chunked_body_is_not_read_past_the_cap(
    client: TestClient, project: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Driven over raw ASGI, because the test client hands the app its whole body at once.

    The body arrives a kilobyte per message, far more of it than the cap. The
    refusal has to come while it is still arriving: what was pulled from
    ``receive`` is what Starlette could have spooled.
    """
    cap = 4096
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", cap)
    piece = 1024
    head = multipart("a.png", b"")[: -len(f"\r\n--{BOUNDARY}--\r\n")]

    sent, pulled = asgi_post(
        client, f"/projects/{project}/sources/images", [head] + [b"x" * piece] * 256
    )

    assert sent[0]["type"] == "http.response.start"
    assert sent[0]["status"] == 413
    assert pulled <= cap + piece


# --- the cap's edges ------------------------------------------------------------


def png_body(tmp_path: Path) -> bytes:
    return multipart("a.png", write_image(tmp_path / "made" / "a.png", seed=5).read_bytes())


def test_a_chunked_body_of_exactly_the_cap_registers(
    client: TestClient, project: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = png_body(tmp_path)
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", len(body))

    response = post_chunked(client, f"/projects/{project}/sources/images", body)

    assert response.status_code == 201, response.text


def test_a_chunked_body_one_byte_over_the_cap_is_413(
    client: TestClient, project: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = png_body(tmp_path)
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", len(body) - 1)

    response = post_chunked(client, f"/projects/{project}/sources/images", body)

    assert response.status_code == 413, response.text
    assert response.json()["code"] == "UPLOAD_TOO_LARGE"


@pytest.mark.parametrize(("slack", "expected"), [(0, 201), (-1, 413)])
def test_a_declared_length_of_exactly_the_cap_is_accepted_and_one_more_is_413(
    client: TestClient,
    project: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    slack: int,
    expected: int,
) -> None:
    body = png_body(tmp_path)
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", len(body) + slack)

    response = client.post(
        f"/projects/{project}/sources/images",
        content=body,
        headers={"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"},
    )

    assert response.request.headers["content-length"] == str(len(body))
    assert response.status_code == expected, response.text


# --- a body that cannot be read -------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        b'--other\r\nContent-Disposition: form-data; name="files"\r\n\r\nxx\r\n--other--\r\n',
        b"\x00\x01 not multipart at all",
        f"--{BOUNDARY}\r\nnot a header line\r\n\r\nxx\r\n--{BOUNDARY}--\r\n".encode(),
    ],
    ids=["mismatched-boundary", "garbage", "malformed-part-header"],
)
def test_a_malformed_multipart_body_is_400_not_an_incident(
    client: TestClient, project: str, caplog: pytest.LogCaptureFixture, body: bytes
) -> None:
    with caplog.at_level("ERROR"):
        response = client.post(
            f"/projects/{project}/sources/images",
            content=body,
            headers={"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"},
        )

    assert response.status_code == 400, response.text
    assert response.json()["code"] == "BAD_REQUEST"
    assert "incident" not in caplog.text


def test_a_client_that_disconnects_mid_upload_is_not_a_500(
    client: TestClient, project: str, caplog: pytest.LogCaptureFixture
) -> None:
    head = multipart("a.png", b"")[: -len(f"\r\n--{BOUNDARY}--\r\n")]

    with caplog.at_level("ERROR"):
        sent, _ = asgi_post(
            client, f"/projects/{project}/sources/images", [head, b"x" * 64], then="disconnect"
        )

    assert sent[0]["status"] == 400
    assert "incident" not in caplog.text
