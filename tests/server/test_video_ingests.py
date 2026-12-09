"""Uploading a clip for this server to decode: a job to poll, and an upload that never outlives it.

What the use case does with the session is `tests/kernel/test_video_ingest_service.py`;
here it is the wire — 202 and the job, the refusals made before a job exists, the
staged clip removed however the request or the job ends, and cancellation.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.video_decoder import IDENTITY, MISSING_PROGRAM, FakeDecoder, real_clip
from tests.server._api import api_client
from tests.server._jobs import InlineDispatcher, ManualDispatcher
from tests.server._openapi import operations

from visionset.jobs import video_ingest as handler
from visionset.kernel.domain import VideoImportState
from visionset.kernel.errors import VideoNotDecodable
from visionset.kernel.services import WorkspaceService
from visionset.server.main import app
from visionset.server.routes import video_ingests
from visionset.server.uploads import (
    CLIP_GRACE_S,
    UPLOADS_DIRNAME,
    sweep_clips,
    sweep_unused_clips,
    sweep_uploads,
)
from visionset.video.ffmpeg_decoder import PROGRAMS

ROUTE = "/projects/{project_id}/video-ingests"


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return tmp_path / "ws"


@pytest.fixture()
def dispatcher() -> ManualDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(root: Path, dispatcher: ManualDispatcher) -> Iterator[TestClient]:
    with api_client(root, dispatcher=dispatcher) as made:
        yield made


@pytest.fixture()
def project(client: TestClient) -> str:
    response = client.post("/projects", json={"name": "road-signs"})
    assert response.status_code == 201, response.text
    project_id: str = response.json()["id"]
    return project_id


def _with_decoder(monkeypatch: pytest.MonkeyPatch, decoder: FakeDecoder) -> FakeDecoder:
    monkeypatch.setattr(video_ingests, "default_decoder", lambda: decoder)
    monkeypatch.setattr(handler, "default_decoder", lambda: decoder)
    return decoder


def _upload(client: TestClient, project: str, content: bytes = b"a clip", **fields: Any) -> Any:
    return client.post(
        ROUTE.format(project_id=project),
        files={"file": ("drive.mp4", content, "video/mp4")},
        data={key: str(value) for key, value in fields.items()},
    )


def _staged(root: Path) -> list[str]:
    uploads = root / UPLOADS_DIRNAME
    return sorted(p.name for p in uploads.iterdir()) if uploads.is_dir() else []


def _imports(root: Path, project: str) -> list[VideoImportState]:
    with WorkspaceService.open(root) as workspace, workspace.unit_of_work() as uow:
        return [session.state for session in uow.video_imports.list(UUID(project))]


def _batches(root: Path, project: str) -> int:
    with WorkspaceService.open(root) as workspace, workspace.unit_of_work() as uow:
        return len(uow.batches.list(UUID(project)))


def test_a_clip_is_decoded_as_a_job_and_the_upload_is_removed(
    client: TestClient, project: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_decoder(monkeypatch, FakeDecoder())

    launched = _upload(client, project, fps=2, start_seconds=1, end_seconds=5, scale=50)

    assert launched.status_code == 202, launched.text
    assert launched.headers["Location"] == f"/background-jobs/{launched.json()['id']}"
    job = client.get(launched.headers["Location"]).json()
    assert job["state"] == "succeeded", job
    assert job["type"] == "video.ingest"
    assert (job["processed"], job["total"]) == (8, 8)
    assert job["result"]["frame_count"] == 8
    assert job["result"]["materializer"] == IDENTITY.materializer
    assert job["result"]["cancelled"] is False
    assert _imports(root, project) == [VideoImportState.COMMITTED]
    assert _staged(root) == []


def test_the_job_result_reports_shared_frames_with_earlier_sources(
    client: TestClient, project: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_decoder(monkeypatch, FakeDecoder(by_time=True))

    def result_of(**fields: Any) -> Any:
        launched = _upload(client, project, **fields)
        assert launched.status_code == 202, launched.text
        return client.get(launched.headers["Location"]).json()["result"]

    first = result_of(fps=1)
    second = result_of(fps=2)

    assert first["overlap"]["source_count"] == 0
    overlap = second["overlap"]
    assert (overlap["shared_assets"], overlap["distinct_assets"]) == (6, 12)
    assert overlap["sources"] == [
        {"source_id": first["source_id"], "name": "drive.mp4", "shared_assets": 6}
    ]


def test_a_job_that_fails_still_removes_the_upload(
    client: TestClient, project: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_decoder(monkeypatch, FakeDecoder(fail_after=3))

    launched = _upload(client, project)

    job = client.get(f"/background-jobs/{launched.json()['id']}").json()
    assert job["state"] == "failed", job
    assert job["error_code"] == "VIDEO_DECODE_FAILED"
    assert _imports(root, project) == [VideoImportState.ABORTED]
    assert _staged(root) == []


def test_a_target_refused_by_the_session_fails_the_job_with_its_code(
    client: TestClient, project: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_decoder(monkeypatch, FakeDecoder())

    launched = _upload(client, project, batch_name="   ")

    job = client.get(f"/background-jobs/{launched.json()['id']}").json()
    assert (job["state"], job["error_code"]) == ("failed", "INVALID_NAME")
    assert _imports(root, project) == []
    assert _staged(root) == []


def test_a_missing_ffmpeg_is_refused_before_a_job_exists(
    client: TestClient, project: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VISIONSET_FFMPEG", MISSING_PROGRAM)

    response = _upload(client, project)

    assert response.status_code == 500
    error = response.json()
    assert error["code"] == "VIDEO_DECODER_UNAVAILABLE"
    assert "VISIONSET_FFMPEG" in error["message"]
    assert MISSING_PROGRAM not in error["message"]
    assert client.get("/background-jobs").json()["total"] == 0
    assert _staged(root) == []


def test_a_file_the_decoder_cannot_read_is_refused_and_removed(
    client: TestClient, project: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_decoder(monkeypatch, FakeDecoder(undecodable=True))

    response = _upload(client, project)

    assert response.status_code == 422
    assert response.json()["code"] == "VIDEO_NOT_DECODABLE"
    assert _staged(root) == []


@pytest.mark.parametrize(
    "fields",
    [
        {"start_seconds": 3, "end_seconds": 2},
        {"start_seconds": 6},
        {"fps": 0},
        {"scale": 101},
        {"start_seconds": -1},
        {"fps": "inf"},
        {"fps": 1_000_000},
    ],
    ids=[
        "end-before-start",
        "start-past-the-end",
        "zero-rate",
        "scale-over-100",
        "negative",
        "infinite-rate",
        "too-many-frames",
    ],
)
def test_an_unusable_selection_is_a_validation_error(
    client: TestClient,
    project: str,
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    fields: dict[str, Any],
) -> None:
    _with_decoder(monkeypatch, FakeDecoder())

    response = _upload(client, project, **fields)

    assert response.status_code == 422, response.text
    expected = "VIDEO_IMPORT_TOO_LARGE" if fields.get("fps") == 1_000_000 else "VALIDATION_ERROR"
    assert response.json()["code"] == expected
    assert "extraction_fps" not in response.text
    assert client.get("/background-jobs").json()["total"] == 0
    assert _staged(root) == []


def _sources(client: TestClient, project: str) -> list[dict[str, Any]]:
    response = client.get(f"/projects/{project}/sources")
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def test_ranges_and_counts_are_decoded_and_published_on_the_source(
    client: TestClient, project: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_decoder(monkeypatch, FakeDecoder())

    grid = _upload(client, project, fps=2, ranges='[{"start_seconds": 4}, {"end_seconds": 1}]')
    counted = _upload(
        client,
        project,
        ranges='[{"start_seconds": 3, "end_seconds": 5, "count": 5},'
        ' {"start_seconds": 0, "end_seconds": 2, "count": 20}]',
    )
    whole = _upload(client, project, sample_count=9)

    results = [
        client.get(f"/background-jobs/{r.json()['id']}").json() for r in (grid, counted, whole)
    ]
    assert [job["result"]["frame_count"] for job in results] == [6, 25, 9]
    videos = sorted(
        (s["video"] for s in _sources(client, project)), key=lambda v: sum(v["sample_counts"])
    )
    assert [(v["extraction_fps"], v["sample_counts"]) for v in videos] == [
        (2, []),
        (None, [9]),
        (None, [20, 5]),
    ]
    assert videos[2]["ranges"] == [
        {"start_seconds": 0, "end_seconds": 2},
        {"start_seconds": 3, "end_seconds": 5},
    ]
    assert _staged(root) == []


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"ranges": '[{"end_seconds": 2}]', "start_seconds": 1}, "cannot be combined with ranges"),
        ({"ranges": '[{"end_seconds": 2}]', "sample_count": 3}, "cannot be combined with ranges"),
        ({"sample_count": 3, "fps": 2}, "rate cannot be combined with sample counts"),
        ({"sample_count": 3, "end_seconds": 2}, "cannot be combined with sample counts"),
        (
            {"ranges": '[{"end_seconds": 2, "count": 3}, {"start_seconds": 3}]'},
            "every range needs a sample count or none",
        ),
        (
            {"ranges": '[{"end_seconds": 3, "count": 3}, {"start_seconds": 2, "count": 2}]'},
            "overlap",
        ),
        ({"ranges": '[{"start_seconds": 2, "end_seconds": 9, "count": 2}]'}, "past the clip's end"),
        ({"ranges": '[{"count": 2.5}]'}, "valid integer"),
        ({"ranges": '[{"count": 0}]'}, "greater than or equal to 1"),
        ({"ranges": '[{"start_seconds": 3, "end_seconds": 1}]'}, "must end after it starts"),
        ({"ranges": "0:20"}, "Invalid JSON"),
        ({"sample_count": 0}, "greater than or equal to 1"),
        ({"sample_count": 2.5}, "valid integer"),
    ],
)
def test_contradictory_sampling_is_refused_before_a_job_exists(
    client: TestClient,
    project: str,
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    fields: dict[str, Any],
    message: str,
) -> None:
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    response = _upload(client, project, **fields)

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert message in response.text
    assert decoder.extracted == 0
    assert client.get("/background-jobs").json()["total"] == 0
    assert _staged(root) == []


def test_counts_over_the_import_limit_are_refused_before_a_job_exists(
    client: TestClient, project: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_decoder(monkeypatch, FakeDecoder())

    response = _upload(client, project, sample_count=1_000_000)

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "VIDEO_IMPORT_TOO_LARGE"
    assert client.get("/background-jobs").json()["total"] == 0
    assert _staged(root) == []


def test_an_unknown_project_is_refused_and_nothing_is_staged(
    client: TestClient, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_decoder(monkeypatch, FakeDecoder())

    response = _upload(client, "00000000-0000-4000-8000-000000000000")

    assert response.status_code == 404
    assert response.json()["code"] == "PROJECT_NOT_FOUND"
    assert _staged(root) == []


def test_cancelling_a_running_job_aborts_the_import(
    client: TestClient, project: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def cancel(extracted: int) -> None:
        if extracted == 5:
            with WorkspaceService.open(root) as workspace:
                [running] = workspace.job_queue.list(states=None)
                workspace.job_queue.request_cancel(running.id)

    decoder = _with_decoder(monkeypatch, FakeDecoder(on_frame=cancel))

    launched = _upload(client, project, fps=5)

    job = client.get(f"/background-jobs/{launched.json()['id']}").json()
    assert job["state"] == "cancelled", job
    assert job["cancel_requested"] is True
    assert decoder.extracted < 30
    assert decoder.closed
    assert _imports(root, project) == [VideoImportState.ABORTED]
    assert _batches(root, project) == 0
    assert _staged(root) == []


def test_a_job_cancelled_before_it_ran_has_its_upload_swept_and_a_queued_one_kept(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decoder = _with_decoder(monkeypatch, FakeDecoder())
    manual = ManualDispatcher()
    with api_client(root, dispatcher=manual) as client:
        project = client.post("/projects", json={"name": "p"}).json()["id"]
        cancelled = _upload(client, project).json()["id"]
        client.post(f"/background-jobs/{cancelled}/cancel")
        queued = _upload(client, project).json()["id"]
        staged = _staged(root)
        later = time.time() + CLIP_GRACE_S + 1
        with WorkspaceService.open(root) as workspace:
            assert sweep_uploads(root, older_than_s=0) == 0
            assert sweep_unused_clips(workspace, now=later) == 1
            [kept] = _staged(root)
        manual.run()
        job = client.get(f"/background-jobs/{queued}").json()

    assert len(staged) == 2
    assert kept.startswith(handler.STAGING_PREFIX)
    assert job["state"] == "succeeded", job
    assert len(decoder.requests) == 1
    assert _staged(root) == []


def test_a_clip_no_job_names_is_kept_while_its_request_may_still_queue_it(root: Path) -> None:
    orphan = root / UPLOADS_DIRNAME / f"{handler.STAGING_PREFIX}{'a' * 32}"
    orphan.mkdir(parents=True)
    (orphan / "drive.mp4").write_bytes(b"x")

    assert sweep_clips(root, frozenset()) == 0
    assert sweep_clips(root, frozenset(), now=time.time() + CLIP_GRACE_S + 1) == 1
    assert _staged(root) == []


@pytest.mark.parametrize(
    "relative",
    [
        "../../etc/passwd",
        "uploads/abc/clip.mp4",
        "/etc/passwd",
        "uploads/.video-zz/x",
        f"uploads/.video-{'a' * 32}/..",
        f"uploads/.video-{'a' * 32}/a/b",
    ],
)
def test_the_handler_reads_only_a_clip_the_route_staged(root: Path, relative: str) -> None:
    with pytest.raises(VideoNotDecodable):
        handler.staged_clip(root, relative)


def test_the_route_takes_no_path_and_no_url() -> None:
    spec = app.openapi()
    [operation] = [
        op for path, method, op in operations(spec) if path == ROUTE and method == "post"
    ]
    schema = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
    name = schema["$ref"].rsplit("/", 1)[-1]
    fields = set(spec["components"]["schemas"][name]["properties"])

    assert fields == {
        "file",
        "fps",
        "start_seconds",
        "end_seconds",
        "ranges",
        "sample_count",
        "scale",
        "batch_name",
        "group_label",
    }


def test_a_real_clip_with_the_system_ffmpeg(
    client: TestClient, project: str, root: Path, tmp_path: Path
) -> None:
    clip = real_clip(tmp_path / "clips")

    launched = _upload(client, project, content=clip.read_bytes(), fps=2)

    job = client.get(f"/background-jobs/{launched.json()['id']}").json()
    assert job["state"] == "succeeded", job
    assert job["result"]["frame_count"] == 8
    assert job["result"]["materializer"].startswith(f"{PROGRAMS[0]}/")
    assert _staged(root) == []
