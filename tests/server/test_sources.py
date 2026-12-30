"""Registering a source over HTTP: upload, list, read, refuse.

`test_projects.py`'s shape — a two-line fixture over `_api.py`, assertions at
the wire (status and `code`), and a closing guard sweep. What the kernel does
with a source is `tests/kernel/test_source_service.py`; nothing here restates it.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from tempfile import SpooledTemporaryFile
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


def test_uploading_images_registers_a_directory_source_read_back_the_same(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """The path never travels: it is server-side, and no client can use one.

    An upload that states no name is called by the sha-256 digest of its staged directory,
    pinned as the default: whether the UI *offers* a name is its business, and the wire
    must not invent one. Nothing is decoded at registration either, so a file that is not
    an image registers fine and is reported at ingest instead.
    """
    empty = client.get(f"/projects/{project}/sources")
    assert (empty.status_code, empty.json()) == (200, {"items": [], "total": 0})

    response = post_images(client, project, image_part(tmp_path, "a.png", 1))

    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {"id", "project_id", "kind", "name", "registered_at", "video", "frame"}
    assert body["kind"] == "image_directory"
    assert body["project_id"] == project
    assert body["video"] is None
    assert len(body["name"]) == 64 and set(body["name"]) <= set("0123456789abcdef")
    read = client.get(f"/sources/{body['id']}")
    assert (read.status_code, read.json()) == (200, body)

    text = post_images(client, project, ("files", ("notes.txt", b"not an image", "text/plain")))
    assert text.status_code == 201, text.text
    listed = client.get(f"/projects/{project}/sources").json()
    assert listed["total"] == 2
    assert {item["id"] for item in listed["items"]} == {body["id"], text.json()["id"]}


def test_a_traversing_filename_is_reduced_to_its_last_component(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    path = write_image(tmp_path / "made" / "a.png", seed=1)
    response = post_images(
        client, project, ("files", ("../../escaped.png", path.read_bytes(), "image/png"))
    )

    assert response.status_code == 201, response.text
    assert not (tmp_path / "escaped.png").exists()


def test_a_source_or_project_that_does_not_exist_is_404_and_a_malformed_id_422(
    client: TestClient, tmp_path: Path
) -> None:
    for response, status, code in (
        (
            post_images(client, str(uuid4()), image_part(tmp_path, "a.png")),
            404,
            "PROJECT_NOT_FOUND",
        ),
        (client.get(f"/projects/{uuid4()}/sources"), 404, "PROJECT_NOT_FOUND"),
        (client.get(f"/sources/{uuid4()}"), 404, "SOURCE_NOT_FOUND"),
        (client.get("/sources/not-a-uuid"), 422, "VALIDATION_ERROR"),
    ):
        assert response.status_code == status
        assert response.json()["code"] == code


# --- the display name ---------------------------------------------------------


def test_a_stated_name_labels_the_one_source_its_images_are(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    """Identity is the content-addressed path; the name is a label on it. A blank one is
    refused by the kernel's own ``InvalidName``, so no wire validator restates it."""

    def upload(name: str | None) -> Any:
        return client.post(
            f"/projects/{project}/sources/images",
            files=[image_part(tmp_path, "a.png", 1)],
            data={} if name is None else {"name": name},
        )

    first = upload("dashcam morning run")
    assert first.status_code == 201, first.text
    assert first.json()["name"] == "dashcam morning run"
    renamed = upload("two").json()
    assert (renamed["id"], renamed["name"]) == (first.json()["id"], "two")
    nameless = upload(None).json()
    assert (nameless["id"], nameless["name"]) == (first.json()["id"], "two")

    blank = upload("   ")
    assert blank.status_code == 422, blank.text
    assert blank.json()["code"] == "INVALID_NAME"
    assert upload("x" * WIRE_TEXT_MAX_LENGTH).status_code == 201
    over = upload("x" * (WIRE_TEXT_MAX_LENGTH + 1))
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


# --- the guard ---------------------------------------------------------------


def test_every_source_route_refuses_a_request_with_no_token(
    client: TestClient, project: str
) -> None:
    one = "/sources/00000000-0000-0000-0000-000000000000"
    for method, path in (
        ("POST", f"/projects/{project}/sources/images"),
        ("GET", f"/projects/{project}/sources"),
        ("GET", one),
        ("POST", f"{one}/ingest-jobs"),
        ("GET", f"{one}/ingest-jobs"),
    ):
        response = client.request(method, path, headers={"Authorization": ""})
        assert response.status_code == 401, f"{method} {path}"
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


# --- the number of files --------------------------------------------------------


def text_parts(count: int) -> list[Any]:
    return [("files", (f"{n}.txt", f"part {n}".encode(), "text/plain")) for n in range(count)]


def staged_files(tmp_path: Path) -> dict[str, bytes]:
    root = tmp_path / "ws" / uploads.UPLOADS_DIRNAME
    return {path.name: path.read_bytes() for path in root.rglob("*") if path.is_file()}


def test_more_than_a_thousand_files_register_as_one_source(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    response = post_images(client, project, *text_parts(1001))

    assert response.status_code == 201, response.text
    assert client.get(f"/projects/{project}/sources").json()["total"] == 1
    assert staged_files(tmp_path) == {f"{n}.txt": f"part {n}".encode() for n in range(1001)}


@pytest.mark.parametrize("kind", ["images", "point-clouds"])
def test_the_file_cap_is_accepted_and_one_more_is_413_with_nothing_staged(
    client: TestClient, project: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    monkeypatch.setattr(uploads, "MAX_FILES_PER_REQUEST", 3)
    data = {"frame": "lidar_flu"} if kind == "point-clouds" else {}

    def post(count: int) -> Any:
        path = f"/projects/{project}/sources/{kind}"
        return client.post(path, files=text_parts(count), data=data)

    over = post(4)
    assert over.status_code == 413, over.text
    assert over.json()["code"] == "UPLOAD_TOO_LARGE"
    assert "3 files a request may hold" in over.json()["message"]
    assert staged_files(tmp_path) == {}

    exact = post(3)
    assert exact.status_code == 201, exact.text
    assert len(staged_files(tmp_path)) == 3


def test_the_spool_is_open_for_the_handler_and_closed_after_every_outcome(
    client: TestClient, project: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    spools: list[SpooledTemporaryFile[bytes]] = []

    class Recorded(SpooledTemporaryFile[bytes]):
        def __init__(self, max_size: int) -> None:
            super().__init__(max_size=max_size)
            spools.append(self)

    monkeypatch.setattr(uploads, "SpooledTemporaryFile", {bytes: Recorded})
    monkeypatch.setattr(uploads, "MAX_FILES_PER_REQUEST", 2)
    path = f"/projects/{project}/sources/images"

    assert post_images(client, project, *text_parts(2)).status_code == 201
    assert post_images(client, project, *text_parts(3)).status_code == 413
    assert post_chunked(client, path, b"not multipart").status_code == 400
    assert [spool.closed for spool in spools] == [True, True, True]


# --- a body that cannot be read -------------------------------------------------


def test_too_many_form_fields_are_still_400(client: TestClient, project: str) -> None:
    fields = {f"field-{n}": "x" for n in range(1001)}
    response = client.post(f"/projects/{project}/sources/images", files=text_parts(1), data=fields)

    assert response.status_code == 400, response.text
    assert "Too many fields" in response.text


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
