"""``ingest`` / ``list_sources`` / ``backfill_thumbnails``.

``ingest`` is the one tool standing for two parity candidates, so what is
pinned here is chiefly that the refusals happen at this level rather than
reaching the kernel as tracebacks — and that a clip goes through the
video-import session, refuses hostile paths before anything runs, and stops
when the client cancels the call.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from uuid import UUID

import anyio
import pytest
from mcp.client import Client
from tests.fixtures.media import write_image, write_images, write_unsupported_file
from tests.fixtures.point_clouds import write_scans
from tests.fixtures.video_decoder import IDENTITY, MISSING_PROGRAM, FakeDecoder, real_clip
from tests.mcp._flow import SCHEMA_CLASSES, call, call_with_progress, error, payload, schema

from visionset.kernel.domain import VideoImportState
from visionset.kernel.services import IngestService, ProjectService, WorkspaceService
from visionset.mcp import sources
from visionset.mcp.main import server
from visionset.video.ffmpeg_decoder import PROGRAMS


def test_a_directory_of_stills_becomes_one_batch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=3)
    result = payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    assert result["created"] == 3
    assert result["deduplicated"] == 0
    assert result["failed"] == 0
    assert result["source"]["kind"] == "image_directory"
    assert result["batch_id"]


def test_a_frame_reads_the_directory_as_point_cloud_scans(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    scans = str(write_scans(tmp_path / "scans"))

    first = payload(call("ingest", project=named, path=scans, frame="camera_rdf"))
    again = payload(call("ingest", project=named, path=scans, frame="camera_rdf"))

    assert (first["source"]["kind"], first["source"]["frame"]) == (
        "point_cloud_directory",
        "camera_rdf",
    )
    assert (first["created"], first["failed"]) == (2, 0)
    assert first["batch_id"]
    assert again["source"]["id"] == first["source"]["id"]
    assert (again["created"], again["deduplicated"]) == (0, 2)
    with WorkspaceService.open(tmp_path / "ws") as service:
        project_id = ProjectService(service).get_by_name(named).id
        with service.unit_of_work() as uow:
            assert {asset.modality for asset in uow.assets.list(project_id)} == {"point_cloud"}


def test_without_a_frame_the_same_directory_is_still_images(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    scans = str(write_scans(tmp_path / "scans"))

    result = payload(call("ingest", project=named, path=scans))

    assert (result["source"]["kind"], result["source"]["frame"]) == ("image_directory", None)
    assert (result["created"], result["failed"]) == (0, 2)


def test_an_unknown_frame_is_refused_before_any_work(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    scans = str(write_scans(tmp_path / "scans"))

    result = call("ingest", project=named, path=scans, frame="lidar_up")

    assert result.is_error
    assert "lidar_up" in str(result.content)
    assert payload(call("list_sources", project=named))["total"] == 0


def test_the_run_id_is_not_called_job_id_because_no_tool_can_read_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Observed on a real agent run: `job_id` taken straight to `get_job`.

    It was refused, correctly and unhelpfully — the two words named different
    things and only one of them was reachable, since `get_ingest_job` was
    deliberately dropped. The id still travels, because it is what a support
    conversation about a run is about, but under a name that cannot be mistaken
    for the annotation job `approve_batch` has not cut yet.
    """
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=1)
    result = payload(call("ingest", project=named, path=str(tmp_path / "incoming")))

    assert "job_id" not in result
    assert UUID(result["ingest_job_id"])
    assert error(call("get_job", job_id=result["ingest_job_id"]))["message"]


def test_ingesting_the_same_directory_again_creates_nothing_new(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Registration is idempotent and content addressing does the rest, which is
    # exactly why there is no `resume_ingest` tool: re-running is the remedy.
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=2)
    first = payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    second = payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    assert second["created"] == 0
    assert second["deduplicated"] == 2
    assert second["source"]["id"] == first["source"]["id"]
    assert second["batch_id"] is None
    assert len(payload(call("list_batches", project=named))["items"]) == 1


def test_batch_id_adds_a_second_source_to_the_first_ones_batch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=3)
    write_images(tmp_path / "second", count=2, first_seed=100)
    first = payload(call("ingest", project=named, path=str(tmp_path / "incoming")))

    second = payload(
        call(
            "ingest",
            project=named,
            path=str(tmp_path / "second"),
            batch_id=first["batch_id"],
            source_name="Second pass",
        )
    )

    assert second["batch_id"] == first["batch_id"]
    assert second["created"] == 2
    assert second["source"]["name"] == "Second pass"
    assert second["source"]["id"] != first["source"]["id"]
    batch = payload(call("get_batch", batch_id=first["batch_id"]))
    assert batch["asset_count"] == 5
    assert len(payload(call("list_batches", project=named))["items"]) == 1


def test_batch_id_and_batch_name_are_alternatives(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=1)
    first = payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    write_images(tmp_path / "second", count=1, first_seed=100)

    refused = error(
        call(
            "ingest",
            project=named,
            path=str(tmp_path / "second"),
            batch_id=first["batch_id"],
            batch_name="other",
        )
    )

    assert "give one" in refused["message"]
    assert payload(call("get_batch", batch_id=first["batch_id"]))["asset_count"] == 1


def test_a_batch_of_another_project_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    payload(call("create_project", name="elsewhere"))
    write_images(tmp_path / "incoming", count=1)
    elsewhere = payload(call("ingest", project="elsewhere", path=str(tmp_path / "incoming")))
    write_images(tmp_path / "second", count=1, first_seed=100)

    refused = error(
        call(
            "ingest",
            project=named,
            path=str(tmp_path / "second"),
            batch_id=elsewhere["batch_id"],
        )
    )

    assert refused["code"] == "BATCH_NOT_FOUND"
    assert payload(call("get_batch", batch_id=elsewhere["batch_id"]))["asset_count"] == 1


def test_an_approved_batch_of_another_project_reads_as_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    payload(call("create_project", name="elsewhere"))
    payload(call("create_schema_version", project="elsewhere", classes=SCHEMA_CLASSES))
    write_images(tmp_path / "incoming", count=1)
    elsewhere = payload(call("ingest", project="elsewhere", path=str(tmp_path / "incoming")))
    payload(call("approve_batch", batch_id=elsewhere["batch_id"], start=True))
    write_images(tmp_path / "second", count=1, first_seed=100)

    refused = error(
        call(
            "ingest",
            project=named,
            path=str(tmp_path / "second"),
            batch_id=elsewhere["batch_id"],
        )
    )

    assert refused["code"] == "BATCH_NOT_FOUND"


def test_an_approved_batch_and_a_malformed_id_are_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=1)
    first = payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    payload(call("approve_batch", batch_id=first["batch_id"], start=True))
    write_images(tmp_path / "second", count=1, first_seed=100)
    path = str(tmp_path / "second")

    frozen = error(call("ingest", project=named, path=path, batch_id=first["batch_id"]))
    malformed = error(call("ingest", project=named, path=path, batch_id="not-a-uuid"))

    assert frozen["code"] == "BATCH_NOT_EDITABLE"
    assert malformed["code"] == "VALIDATION_ERROR"
    assert payload(call("get_batch", batch_id=first["batch_id"]))["asset_count"] == 1


def test_a_clip_joins_an_existing_batch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=1)
    first = payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    _with_decoder(monkeypatch, FakeDecoder())

    result = payload(
        call("ingest", project=named, path=str(clip), batch_id=first["batch_id"], fps=1)
    )

    assert result["batch_id"] == first["batch_id"]
    assert payload(call("get_batch", batch_id=first["batch_id"]))["asset_count"] > 1


def test_a_home_relative_path_is_expanded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=1)
    monkeypatch.setenv("HOME", str(tmp_path))
    result = payload(call("ingest", project=named, path="~/incoming"))
    assert result["created"] == 1


def test_a_file_that_is_not_an_image_is_reported_and_the_run_carries_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=2)
    write_unsupported_file(tmp_path / "incoming" / "notes.txt")
    result = payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    assert result["created"] == 2
    assert len(result["failures"]) == 1
    # `IngestFailure.name` is whatever the run's own loop was holding, which for a
    # directory walk is the full path rather than the basename. Worth knowing
    # rather than worth changing: unlike `Source.locator` and `Asset.uri`, which are
    # deliberately unpublished, this one already travels on the wire through
    # `IngestFailureOut` and is the same string the REST API and the CLI report.
    assert result["failures"][0]["name"].endswith("notes.txt")
    assert result["failures"][0]["kind"] == "unsupported"
    assert "notes.txt" not in result["failures"][0]["reason"]


def test_a_missing_path_is_refused_before_any_work(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # `canonical_path` resolves strictly and would raise FileNotFoundError, which
    # is outside the VisionSetError tree and would reach the client only as a
    # generic INTERNAL_ERROR.
    named = schema(monkeypatch, tmp_path)
    refusal = error(call("ingest", project=named, path=str(tmp_path / "nowhere")))
    assert "no such path" in refusal["message"]


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any directory")
def test_an_unreadable_directory_is_refused_with_the_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    locked = tmp_path / "locked"
    write_images(locked, count=1)
    locked.chmod(0)
    try:
        refusal = error(call("ingest", project=named, path=str(locked)))
    finally:
        locked.chmod(0o755)
    assert refusal["message"].startswith("permission denied")
    assert str(tmp_path) not in str(refusal)


def _with_decoder(monkeypatch: pytest.MonkeyPatch, decoder: FakeDecoder) -> FakeDecoder:
    monkeypatch.setattr(sources, "default_decoder", lambda: decoder)
    return decoder


def _imports(tmp_path: Path, named: str) -> list[VideoImportState]:
    with WorkspaceService.open(tmp_path / "ws") as service:
        project_id = ProjectService(service).get_by_name(named).id
        with service.unit_of_work() as uow:
            return [session.state for session in uow.video_imports.list(project_id)]


def test_a_clip_is_ingested_through_the_video_import_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    _with_decoder(monkeypatch, FakeDecoder())

    result, progress = call_with_progress(
        "ingest", project=named, path=str(clip), fps=2, start_seconds=1, end_seconds=5, scale=50
    )

    body = payload(result)
    assert body["frame_count"] == 8
    assert body["materializer"] == IDENTITY.materializer
    assert body["cancelled"] is False
    assert body["batch_id"]
    assert progress[-1][:2] == (8, 8)
    assert _imports(tmp_path, named) == [VideoImportState.COMMITTED]


def test_a_clip_ingest_reports_the_sources_it_shares_frames_with(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    _with_decoder(monkeypatch, FakeDecoder(by_time=True))

    first = payload(call("ingest", project=named, path=str(clip), fps=1))
    second = payload(call("ingest", project=named, path=str(clip), fps=2))

    assert first["overlap"]["source_count"] == 0
    overlap = second["overlap"]
    assert (overlap["shared_assets"], overlap["distinct_assets"]) == (6, 12)
    assert [s["source_id"] for s in overlap["sources"]] == [first["source_id"]]


def test_a_symlink_to_a_clip_is_read_as_the_clip(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    (tmp_path / "link.mp4").symlink_to(clip)
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    payload(call("ingest", project=named, path=str(tmp_path / "link.mp4")))

    assert decoder.requests[0].path == clip.resolve()


@pytest.mark.parametrize(
    "spelling", ["http://example.com/drive.mp4", "pipe:0", "concat:a.mp4|b.mp4", "file:/etc/hosts"]
)
def test_a_url_or_protocol_is_refused_before_anything_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, spelling: str
) -> None:
    named = schema(monkeypatch, tmp_path)
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    refusal = error(call("ingest", project=named, path=spelling))

    assert refusal["code"] == "VALIDATION_ERROR"
    assert "is a URL or protocol, not a path" in refusal["message"]
    assert decoder.requests == []
    assert _imports(tmp_path, named) == []


def test_a_fifo_is_neither_a_directory_nor_a_clip(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    fifo = tmp_path / "drive.mp4"
    os.mkfifo(fifo)
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    refusal = error(call("ingest", project=named, path=str(fifo)))

    assert refusal["code"] == "VALIDATION_ERROR"
    assert "neither a directory nor a regular file" in refusal["message"]
    assert decoder.requests == []


def test_an_unreadable_clip_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"never read")
    clip.chmod(0)
    decoder = _with_decoder(monkeypatch, FakeDecoder())
    try:
        refusal = error(call("ingest", project=named, path=str(clip)))
    finally:
        clip.chmod(0o644)

    assert refusal["message"].startswith("permission denied")
    assert decoder.requests == []


def test_a_missing_ffmpeg_is_the_kernels_refusal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"never read")
    monkeypatch.setenv("VISIONSET_FFMPEG", MISSING_PROGRAM)

    refusal = error(call("ingest", project=named, path=str(clip)))

    assert refusal["code"] == "VIDEO_DECODER_UNAVAILABLE"
    assert "VISIONSET_FFMPEG" in refusal["message"]
    assert _imports(tmp_path, named) == []


def test_an_empty_window_is_a_validation_refusal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    _with_decoder(monkeypatch, FakeDecoder())

    refusal = error(call("ingest", project=named, path=str(clip), start_seconds=3, end_seconds=2))

    assert refusal["code"] == "VALIDATION_ERROR"
    assert "must end after it starts" in refusal["message"]
    assert _imports(tmp_path, named) == []


def test_ranges_cut_the_rate_grid_and_counted_ranges_their_counts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    grid = payload(
        call(
            "ingest",
            project=named,
            path=str(clip),
            fps=2,
            ranges=[{"start_seconds": 4}, {"end_seconds": 1}],
        )
    )
    counted = payload(
        call(
            "ingest",
            project=named,
            path=str(clip),
            batch_name="counted",
            ranges=[
                {"start_seconds": 3, "end_seconds": 5, "count": 5},
                {"start_seconds": 0, "end_seconds": 2, "count": 20},
            ],
        )
    )
    whole = payload(call("ingest", project=named, path=str(clip), sample_count=9))

    assert (grid["frame_count"], counted["frame_count"], whole["frame_count"]) == (6, 25, 9)
    grid_cut, counted_cut, whole_cut = (request.selection for request in decoder.requests)
    assert grid_cut.extraction_fps == 2
    assert counted_cut.extraction_fps is None
    assert counted_cut.sample_counts == (20, 5)
    assert whole_cut.sample_counts == (9,)


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            {"ranges": [{"start_seconds": 0, "end_seconds": 2}], "start_seconds": 1},
            "cannot be combined with ranges",
        ),
        (
            {"ranges": [{"start_seconds": 0, "end_seconds": 2}], "sample_count": 3},
            "cannot be combined with ranges",
        ),
        ({"sample_count": 3, "fps": 2}, "rate cannot be combined with sample counts"),
        (
            {"ranges": [{"end_seconds": 2, "count": 3}, {"start_seconds": 3}]},
            "every range needs a sample count or none",
        ),
        (
            {"ranges": [{"end_seconds": 3, "count": 3}, {"start_seconds": 2, "count": 2}]},
            "overlap",
        ),
    ],
)
def test_contradictory_sampling_is_a_validation_refusal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, arguments: dict[str, object], message: str
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    refusal = error(call("ingest", project=named, path=str(clip), **arguments))

    assert refusal["code"] == "VALIDATION_ERROR"
    assert message in refusal["message"]
    assert decoder.extracted == 0
    assert _imports(tmp_path, named) == []


@pytest.mark.parametrize("count", [2.5, 0, "3"])
def test_a_count_that_is_not_a_positive_whole_number_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, count: object
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    ranged = call("ingest", project=named, path=str(clip), ranges=[{"count": count}])
    whole = call("ingest", project=named, path=str(clip), sample_count=count)

    assert ranged.is_error and whole.is_error
    assert decoder.requests == []
    assert _imports(tmp_path, named) == []


def test_cancelling_the_call_aborts_the_import(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    decoder = _with_decoder(monkeypatch, FakeDecoder(on_frame=lambda _: time.sleep(0.05)))

    async def go() -> None:
        async with Client(server) as client:
            with anyio.move_on_after(0.5):
                await client.call_tool("ingest", {"project": named, "path": str(clip), "fps": 10})

    anyio.run(go)

    assert decoder.closed
    assert decoder.extracted < 60
    assert _imports(tmp_path, named) == [VideoImportState.ABORTED]
    with WorkspaceService.open(tmp_path / "ws") as service:
        project_id = ProjectService(service).get_by_name(named).id
        with service.unit_of_work() as uow:
            assert uow.batches.list(project_id) == []


def test_a_real_clip_with_the_system_ffmpeg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    clip = real_clip(tmp_path / "clips")

    body = payload(call("ingest", project=named, path=str(clip), fps=2))

    assert body["frame_count"] == 8
    assert body["materializer"].startswith(f"{PROGRAMS[0]}/")


def test_a_lone_image_is_offered_to_the_decoder_and_refused_by_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    photo = write_image(tmp_path / "one.png")
    _with_decoder(monkeypatch, FakeDecoder(undecodable=True))

    assert error(call("ingest", project=named, path=str(photo)))["code"] == "VIDEO_NOT_DECODABLE"


def test_the_batch_can_be_named(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=1)
    result = payload(
        call("ingest", project=named, path=str(tmp_path / "incoming"), batch_name="first pass")
    )
    listed = payload(call("list_batches", project=named))
    assert [b["name"] for b in listed["items"]] == ["first pass"]
    assert listed["items"][0]["id"] == result["batch_id"]


def test_a_group_label_reaches_every_new_asset_and_the_asset_listing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=2)
    result = payload(
        call("ingest", project=named, path=str(tmp_path / "incoming"), group_label="drive-01")
    )
    assert result["group_label"] == "drive-01"
    assert result["kept_other_label"] == 0

    listed = payload(call("list_project_assets", project=named))
    assert {item["group_label"] for item in listed["items"]} == {"drive-01"}


def test_a_known_asset_keeps_its_group_and_is_counted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=2)
    call("ingest", project=named, path=str(tmp_path / "incoming"))
    result = payload(
        call(
            "ingest",
            project=named,
            path=str(tmp_path / "incoming"),
            group_label="drive-01",
            batch_name="again",
        )
    )
    assert result["created"] == 0
    assert result["kept_other_label"] == 2


def test_a_blank_group_label_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=1)

    refused = error(call("ingest", project=named, path=str(tmp_path / "incoming"), group_label=" "))

    assert refused["code"] == "INVALID_NAME"
    assert "capture group" in refused["message"]


def test_sources_are_listed_without_the_path_they_live_at(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=1)
    payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    listed = payload(call("list_sources", project=named))
    assert listed["total"] == 1
    # `name` is the last component only. The absolute path describes this machine's
    # disk and is not published anywhere.
    assert listed["items"][0]["name"] == "incoming"
    assert "path" not in listed["items"][0]


def test_backfill_reports_a_project_whose_previews_are_already_cached(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Ingest caches a preview for everything it writes, so the ordinary answer is
    # "nothing to do" — idempotent, and not an error.
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=2)
    payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    report = payload(call("backfill_thumbnails", project=named))
    assert report["examined"] == 0
    assert report["filled"] == []


def test_backfill_fills_a_preview_that_was_never_rendered(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "ws"
    named = schema(monkeypatch, tmp_path)
    write_images(tmp_path / "incoming", count=1)
    payload(call("ingest", project=named, path=str(tmp_path / "incoming")))
    # Clear the cached hash by hand — the state an asset written before the cache
    # existed is in, which is the only thing this tool is for.
    with WorkspaceService.open(root) as service:
        project_id = ProjectService(service).get_by_name(named).id
        with service.unit_of_work() as uow:
            asset = uow.assets.list(project_id)[0]
            uow.assets.update(asset.model_copy(update={"thumbnail_hash": None}))
    report = payload(call("backfill_thumbnails", project=named))
    assert report["examined"] == 1
    assert len(report["filled"]) == 1
    with WorkspaceService.open(root) as service:
        project_id = ProjectService(service).get_by_name(named).id
        refreshed = IngestService(service).asset(project_id, UUID(report["filled"][0]))
        assert refreshed.thumbnail_hash is not None
