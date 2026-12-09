"""``visionset ingest`` — one directory or one clip in, one batch out, and the report.

The things worth pinning: that a **clip goes through the video-import session**
with the system decoder, that Ctrl-C cancels it and aborts the import, that a
missing system decoder is the kernel's refusal, and that the failure modes which are
*not* ``VisionSetError`` — a missing path, a URL, a FIFO — are refused by Click at
exit 2 rather than reaching the kernel and printing a traceback.
"""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path
from uuid import UUID

import pytest
from tests.cli._flow import (
    ok,
    payload,
    run,
    schemad_project,
    stills,
    usage_error,
    workspace,
)
from tests.fixtures.media import write_images
from tests.fixtures.point_clouds import write_scans
from tests.fixtures.video_decoder import IDENTITY, MISSING_PROGRAM, FakeDecoder, real_clip

from visionset.cli import ingest as cli_ingest
from visionset.kernel.domain import IngestState, SourceKind, VideoImportState
from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    BatchService,
    IngestService,
    ProjectService,
    SourceService,
    WorkspaceService,
)
from visionset.video.ffmpeg_decoder import PROGRAMS
from visionset.wire import shapes


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    root = workspace(tmp_path)
    schemad_project(root, tmp_path)
    return root


def _sources(root: Path) -> list[SourceKind]:
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name("road-signs")
        return [s.kind for s in SourceService(service).list(project.id)]


def _batch_size(root: Path, batch: str) -> int:
    with WorkspaceService.open(root) as service:
        return len(BatchService(service).assets(UUID(batch)))


# --- a directory of stills ---------------------------------------------------


def test_the_batch_id_is_the_only_thing_on_stdout(root: Path, tmp_path: Path) -> None:
    result = run(root, "ingest", str(stills(tmp_path)), "-p", "road-signs")
    assert result.exit_code == 0, result.output
    assert "\n" not in result.stdout.strip()
    assert _batch_size(root, result.stdout.strip()) == 6


def test_a_directory_registers_as_an_image_source(root: Path, tmp_path: Path) -> None:
    ok(root, "ingest", str(stills(tmp_path)), "-p", "road-signs")
    assert _sources(root) == [SourceKind.IMAGE_DIRECTORY]


def test_the_batch_takes_the_sources_name_by_default(root: Path, tmp_path: Path) -> None:
    ok(root, "ingest", str(stills(tmp_path)), "-p", "road-signs")
    rows = ok(root, "batch", "list", "-p", "road-signs").splitlines()
    assert rows[1].split()[1] == "incoming"


def test_batch_name_overrides_it(root: Path, tmp_path: Path) -> None:
    ok(root, "ingest", str(stills(tmp_path)), "-p", "road-signs", "--batch-name", "day-one")
    rows = ok(root, "batch", "list", "-p", "road-signs").splitlines()
    assert rows[1].split()[1] == "day-one"


def _group_labels(root: Path) -> set[str | None]:
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name("road-signs")
        with service.unit_of_work() as uow:
            return {asset.group_label for asset in uow.assets.list(project.id)}


def test_group_label_declares_the_run_one_capture_group(root: Path, tmp_path: Path) -> None:
    document = payload(
        root, "ingest", str(stills(tmp_path)), "-p", "road-signs", "--group-label", "drive-01"
    )
    assert document["group_label"] == "drive-01"
    assert document["kept_other_label"] == 0
    assert _group_labels(root) == {"drive-01"}


def test_without_group_label_the_assets_carry_none(root: Path, tmp_path: Path) -> None:
    document = payload(root, "ingest", str(stills(tmp_path)), "-p", "road-signs")
    assert document["group_label"] is None
    assert _group_labels(root) == {None}


def test_a_known_asset_keeps_its_group_and_the_report_says_so(root: Path, tmp_path: Path) -> None:
    directory = stills(tmp_path)
    ok(root, "ingest", str(directory), "-p", "road-signs", "--group-label", "drive-01")

    result = run(
        root,
        "ingest",
        str(directory),
        "-p",
        "road-signs",
        "--group-label",
        "drive-02",
        "--batch-name",
        "again",
    )

    assert result.exit_code == 0, result.output
    assert "keep the capture group they arrived with rather than 'drive-02'" in result.stderr
    assert _group_labels(root) == {"drive-01"}


def test_a_blank_group_label_exits_one_before_any_asset(root: Path, tmp_path: Path) -> None:
    result = run(root, "ingest", str(stills(tmp_path)), "-p", "road-signs", "--group-label", " ")
    assert result.exit_code == 1, result.output
    assert "capture group" in result.stderr
    assert _group_labels(root) == set()


def test_a_file_that_is_not_an_image_is_reported_and_the_run_carries_on(
    root: Path, tmp_path: Path
) -> None:
    result = run(root, "ingest", str(stills(tmp_path, stray=True)), "-p", "road-signs")
    assert result.exit_code == 0, result.output
    assert "notes.txt" in result.stderr
    assert _batch_size(root, result.stdout.strip()) == 6


def test_json_carries_the_counts_and_the_failures(root: Path, tmp_path: Path) -> None:
    document = payload(root, "ingest", str(stills(tmp_path, stray=True)), "-p", "road-signs")
    assert document["created"] == 6
    assert document["deduplicated"] == 0
    assert document["failed"] == 1
    assert document["failures"][0]["kind"] == "unsupported"
    assert document["source"]["kind"] == "image_directory"


def test_ingesting_the_same_folder_twice_creates_no_new_assets(root: Path, tmp_path: Path) -> None:
    # Registration is idempotent and content addressing does the rest, which is
    # why an interrupted run needs no ``--resume``: you run the same line again.
    folder = stills(tmp_path)
    ok(root, "ingest", str(folder), "-p", "road-signs")
    document = payload(root, "ingest", str(folder), "-p", "road-signs")
    assert document["created"] == 0
    assert document["deduplicated"] == 6
    assert document["batch_id"] is None
    assert _sources(root) == [SourceKind.IMAGE_DIRECTORY]


def test_a_re_run_with_nothing_new_creates_no_batch_and_prints_no_id(
    root: Path, tmp_path: Path
) -> None:
    folder = stills(tmp_path)
    ok(root, "ingest", str(folder), "-p", "road-signs")

    again = run(root, "ingest", str(folder), "-p", "road-signs", "--start")

    assert again.exit_code == 0, again.output
    assert again.stdout == ""
    assert "no batch was created" in again.stderr
    assert "No batch to start." in again.stderr
    assert len(payload(root, "batch", "list", "-p", "road-signs")["items"]) == 1


# --- --start: ingest, approve, start, in one line ----------------------------


def _state(root: Path, name: str, batch: str) -> str:
    listed = {row["id"]: row for row in payload(root, "batch", "list", "-p", name)["items"]}
    return str(listed[batch]["state"])


def test_start_opens_the_batch_it_filled_and_reports_every_step(root: Path, tmp_path: Path) -> None:
    result = run(root, "ingest", str(stills(tmp_path)), "-p", "road-signs", "--start")

    assert result.exit_code == 0, result.output
    batch = result.stdout.strip()
    assert "\n" not in batch
    assert "Ingested 6 new and 0 already-known assets" in result.stderr
    assert "Approved batch 'incoming' against schema version 1, in 1 job(s)." in result.stderr
    assert f"Batch {batch} is now in_annotation." in result.stderr
    assert _state(root, "road-signs", batch) == "in_annotation"


def test_start_json_prints_the_started_batch(root: Path, tmp_path: Path) -> None:
    document = payload(root, "ingest", str(stills(tmp_path)), "-p", "road-signs", "--start")
    assert document["state"] == "in_annotation"
    assert document["schema_version"] == 1
    assert document["asset_count"] == 6
    assert _state(root, "road-signs", document["id"]) == "in_annotation"


def test_start_without_a_schema_names_the_step_that_refused_and_the_draft_it_left(
    root: Path, tmp_path: Path
) -> None:
    """The ingest has already committed when approve refuses, so the batch exists
    and the output has to say so — the refusal's sentence alone would leave a
    reader guessing whether anything was written."""
    ok(root, "project", "create", "bare")

    result = run(root, "ingest", str(stills(tmp_path)), "-p", "bare", "--start")

    assert result.exit_code == 1, result.output
    assert result.stdout == ""
    assert "Error:" in result.stderr
    listed = payload(root, "batch", "list", "-p", "bare")["items"]
    assert [b["state"] for b in listed] == ["draft"]
    assert f"The approve step refused; batch {listed[0]['id']} is draft." in result.stderr


# --- an existing batch and a named source -----------------------------------


def _second_folder(tmp_path: Path) -> Path:
    other = tmp_path / "second"
    write_images(other, count=2, first_seed=100)
    return other


def test_batch_id_adds_a_second_source_to_the_first_ones_batch(root: Path, tmp_path: Path) -> None:
    first = payload(root, "ingest", str(stills(tmp_path)), "-p", "road-signs")["batch_id"]

    second = payload(
        root,
        "ingest",
        str(_second_folder(tmp_path)),
        "-p",
        "road-signs",
        "--batch-id",
        first,
    )

    assert second["batch_id"] == first
    assert second["created"] == 2
    assert _batch_size(root, first) == 8


def test_batch_id_and_batch_name_are_alternatives(root: Path, tmp_path: Path) -> None:
    batch = ok(root, "ingest", str(stills(tmp_path)), "-p", "road-signs")

    result = run(
        root,
        "ingest",
        str(_second_folder(tmp_path)),
        "-p",
        "road-signs",
        "--batch-id",
        batch,
        "--batch-name",
        "other",
    )

    assert result.exit_code == 2, result.output
    assert "alternatives" in usage_error(result)
    assert _batch_size(root, batch) == 6


def test_a_batch_of_another_project_is_refused_before_any_asset(root: Path, tmp_path: Path) -> None:
    schemad_project(root, tmp_path, "other-project")
    foreign = ok(root, "ingest", str(stills(tmp_path)), "-p", "other-project")

    result = run(
        root,
        "ingest",
        str(_second_folder(tmp_path)),
        "-p",
        "road-signs",
        "--batch-id",
        foreign,
        "--json",
    )

    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "BATCH_NOT_FOUND"
    assert _batch_size(root, foreign) == 6


def test_an_approved_batch_is_refused(root: Path, tmp_path: Path) -> None:
    batch = ok(root, "ingest", str(stills(tmp_path)), "-p", "road-signs", "--start")

    result = run(
        root,
        "ingest",
        str(_second_folder(tmp_path)),
        "-p",
        "road-signs",
        "--batch-id",
        batch,
        "--json",
    )

    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "BATCH_NOT_EDITABLE"
    assert _batch_size(root, batch) == 6


def test_an_unknown_batch_is_refused(root: Path, tmp_path: Path) -> None:
    result = run(
        root,
        "ingest",
        str(stills(tmp_path)),
        "-p",
        "road-signs",
        "--batch-id",
        str(UUID(int=7)),
        "--json",
    )

    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "BATCH_NOT_FOUND"


def test_source_name_calls_the_source_and_names_the_default_batch(
    root: Path, tmp_path: Path
) -> None:
    document = payload(
        root, "ingest", str(stills(tmp_path)), "-p", "road-signs", "--source-name", "Morning drive"
    )

    assert document["source"]["name"] == "Morning drive"
    rows = ok(root, "batch", "list", "-p", "road-signs").splitlines()
    assert rows[1].split()[1] == "Morning"


# --- refusals Click has to make ----------------------------------------------


def test_a_path_that_is_not_there_exits_two(root: Path, tmp_path: Path) -> None:
    # ``canonical_path`` raises ``FileNotFoundError``, which is not a
    # ``VisionSetError`` and would print a traceback.
    result = run(root, "ingest", str(tmp_path / "absent"), "-p", "road-signs")
    assert result.exit_code == 2, result.output


def _with_decoder(monkeypatch: pytest.MonkeyPatch, decoder: FakeDecoder) -> FakeDecoder:
    monkeypatch.setattr(cli_ingest, "default_decoder", lambda: decoder)
    return decoder


def _imports(root: Path) -> list[VideoImportState]:
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name("road-signs")
        with service.unit_of_work() as uow:
            return [session.state for session in uow.video_imports.list(project.id)]


def test_a_clip_is_ingested_through_the_video_import_session(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    _with_decoder(monkeypatch, FakeDecoder())

    result = run(root, "ingest", str(clip), "-p", "road-signs", "--fps", "2", "--scale", "50")

    assert result.exit_code == 0, result.output
    batch = result.stdout.strip()
    assert _batch_size(root, batch) == 12
    assert f"Ingested 12 frame(s) into batch {batch}" in result.stderr
    assert IDENTITY.materializer in result.stderr
    assert _sources(root) == [SourceKind.VIDEO]
    assert _imports(root) == [VideoImportState.COMMITTED]


def test_a_clip_window_and_json_document(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    document = payload(
        root,
        "ingest",
        str(clip),
        "-p",
        "road-signs",
        "--start-seconds",
        "1",
        "--end-seconds",
        "3",
        "--batch-name",
        "window",
    )

    assert document["frame_count"] == 2
    assert document["materializer"] == IDENTITY.materializer
    assert document["cancelled"] is False
    assert set(document) == {
        "import_id",
        "source_id",
        "batch_id",
        "frame_count",
        "materializer",
        "cancelled",
        "overlap",
    }
    assert decoder.requests[0].selection.ranges[0].start_seconds == 1.0


def test_repeated_ranges_cut_the_rate_grid_without_the_gap(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    document = payload(
        root, "ingest", str(clip), "-p", "road-signs", "--fps", "2",
        "--range", "4:", "--range", ":1", "--range", "0.5:1.5",
    )  # fmt: skip

    assert document["frame_count"] == 3 + 4
    selection = decoder.requests[0].selection
    assert [(r.start_seconds, r.end_seconds) for r in selection.ranges] == [(0, 1.5), (4, 6)]
    assert selection.sample_counts == ()


def test_counted_ranges_draw_exactly_their_counts(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    result = run(
        root, "ingest", str(clip), "-p", "road-signs", "--range", "3:5@5", "--range", "0:2@20"
    )

    assert result.exit_code == 0, result.output
    assert _batch_size(root, result.stdout.strip()) == 25
    assert "into 25 sample(s)" in result.stderr
    selection = decoder.requests[0].selection
    assert selection.extraction_fps is None
    assert selection.sample_counts == (20, 5)
    assert [(r.start_seconds, r.end_seconds) for r in selection.ranges] == [(0, 2), (3, 5)]


def test_a_whole_clip_count(root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    document = payload(root, "ingest", str(clip), "-p", "road-signs", "--count", "9")

    assert document["frame_count"] == 9
    assert decoder.requests[0].selection.sample_counts == (9,)


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--range", "0:2", "--start-seconds", "1"], "cannot be combined with ranges"),
        (["--count", "4", "--range", "0:2"], "cannot be combined with ranges"),
        (["--count", "4", "--fps", "2"], "rate cannot be combined with sample counts"),
        (["--range", "0:2@4", "--fps", "2"], "rate cannot be combined with sample counts"),
        (["--range", "0:2@4", "--range", "3:4"], "every range needs a sample count or none"),
        (["--range", "0:2@4", "--end-seconds", "3"], "cannot be combined with sample counts"),
        (["--range", "0:2@2.5"], "must be a whole number"),
        (["--range", "0:2@-1"], "must be a whole number"),
        (["--range", "0:2@0"], "greater than or equal to 1"),
        (["--range", "two:3"], "must be numbers of seconds"),
        (["--range", "1-3"], "is not START:END"),
        (["--range", "3:1"], "must end after it starts"),
        (["--range", "0:3@3", "--range", "2:4@2"], "overlap"),
        (["--range", "5:9@3"], "ends past the clip's end"),
        (["--count", "0"], "--count"),
    ],
)
def test_contradictory_sampling_is_a_usage_error(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    message: str,
) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    result = run(root, "ingest", str(clip), "-p", "road-signs", *argv)

    assert result.exit_code == 2, result.output
    assert message in usage_error(result)
    assert decoder.extracted == 0
    assert _imports(root) == []


def test_ctrl_c_cancels_the_clip_and_aborts_the_import(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    before = signal.getsignal(signal.SIGINT)

    def interrupt(extracted: int) -> None:
        if extracted == 5:
            os.kill(os.getpid(), signal.SIGINT)

    decoder = _with_decoder(monkeypatch, FakeDecoder(on_frame=interrupt))

    result = run(root, "ingest", str(clip), "-p", "road-signs", "--fps", "5")

    assert result.exit_code == 1, result.output
    assert "Cancelled" in result.stderr
    assert result.stdout.strip() == ""
    assert decoder.closed
    assert decoder.extracted < 30
    assert _imports(root) == [VideoImportState.ABORTED]
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name("road-signs")
        assert BatchService(service).list(project.id) == []
    assert signal.getsignal(signal.SIGINT) is before


def _clip(tmp_path: Path) -> Path:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"read by the fake decoder only")
    return clip


def test_a_reimported_clip_says_which_sources_share_its_frames(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = _clip(tmp_path)
    _with_decoder(monkeypatch, FakeDecoder(by_time=True))
    first = payload(root, "ingest", str(clip), "-p", "road-signs", "--fps", "1")
    assert first["overlap"]["source_count"] == 0

    result = run(root, "ingest", str(clip), "-p", "road-signs", "--fps", "10")

    assert result.exit_code == 0, result.output
    assert "Shared frames: 6 of this source's 60 distinct frame(s) (10%)" in result.stderr
    assert f"({first['source_id']}): 6 shared" in result.stderr
    assert "visionset release split-preview" in result.stderr
    assert result.stderr.count("shared\n") == 1
    assert UUID(result.stdout.strip())


def test_a_clip_without_shared_frames_prints_no_overlap_note(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_decoder(monkeypatch, FakeDecoder(by_time=True))

    result = run(root, "ingest", str(_clip(tmp_path)), "-p", "road-signs", "--fps", "1")

    assert result.exit_code == 0, result.output
    assert "Shared frames" not in result.stderr


def test_the_json_document_carries_the_bounded_overlap_report(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = _clip(tmp_path)
    _with_decoder(monkeypatch, FakeDecoder(by_time=True))
    first = payload(root, "ingest", str(clip), "-p", "road-signs", "--fps", "1")

    second = payload(root, "ingest", str(clip), "-p", "road-signs", "--fps", "2")

    assert second["overlap"] == {
        "occurrences": 12,
        "distinct_assets": 12,
        "repeated_within_source": 0,
        "already_in_project": 6,
        "shared_assets": 6,
        "shared_fraction": 0.5,
        "source_count": 1,
        "sources": [{"source_id": first["source_id"], "name": "drive.mp4", "shared_assets": 6}],
        "omitted_sources": 0,
    }


def test_a_missing_ffmpeg_is_the_kernels_refusal(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"never read")
    monkeypatch.setenv("VISIONSET_FFMPEG", MISSING_PROGRAM)

    result = run(root, "ingest", str(clip), "-p", "road-signs", "--json")

    assert result.exit_code == 1, result.output
    error = json.loads(result.stdout)["error"]
    assert error["code"] == "VIDEO_DECODER_UNAVAILABLE"
    assert "VISIONSET_FFMPEG" in error["message"]
    assert "6.1 or newer" in error["message"]
    assert _imports(root) == []


@pytest.mark.parametrize("spelling", ["pipe:0", "concat:a.mp4|b.mp4", "file:drive.mp4"])
def test_a_protocol_spelling_is_refused_even_where_such_a_file_exists(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, spelling: str
) -> None:
    """A file literally named ``pipe:0`` in the working directory is still not read."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / spelling).write_bytes(b"never read")
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    result = run(root, "ingest", spelling, "-p", "road-signs")

    assert result.exit_code == 2, result.output
    assert "is a URL or protocol, not a file" in usage_error(result)
    assert decoder.requests == []
    assert _imports(root) == []


def test_a_fifo_is_neither_a_directory_nor_a_clip(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fifo = tmp_path / "drive.mp4"
    os.mkfifo(fifo)
    decoder = _with_decoder(monkeypatch, FakeDecoder())

    result = run(root, "ingest", str(fifo), "-p", "road-signs")

    assert result.exit_code == 2, result.output
    assert "neither a directory nor a regular file" in usage_error(result)
    assert decoder.requests == []


def test_a_lone_image_is_offered_to_the_decoder_and_refused_by_it(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    single = next(iter(sorted(stills(tmp_path).iterdir())))
    _with_decoder(monkeypatch, FakeDecoder(undecodable=True))

    result = run(root, "ingest", str(single), "-p", "road-signs", "--json")

    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "VIDEO_NOT_DECODABLE"


def test_point_clouds_read_a_directory_not_a_file(root: Path, tmp_path: Path) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"never read")

    result = run(root, "ingest", str(clip), "-p", "road-signs", "--point-clouds", "lidar_flu")

    assert result.exit_code == 2, result.output
    assert "--point-clouds reads a directory" in usage_error(result)


def test_a_real_clip_with_the_system_ffmpeg(root: Path, tmp_path: Path) -> None:
    clip = real_clip(tmp_path / "clips")

    document = payload(root, "ingest", str(clip), "-p", "road-signs", "--fps", "2")

    assert document["frame_count"] == 8
    assert document["materializer"].startswith(f"{PROGRAMS[0]}/")
    assert _imports(root) == [VideoImportState.COMMITTED]


def test_an_unknown_project_exits_one(root: Path, tmp_path: Path) -> None:
    result = run(root, "ingest", str(stills(tmp_path)), "-p", "nope")
    assert result.exit_code == 1, result.output
    assert result.stdout == ""


# --- the preview backfill ----------------------------------------------------


def test_backfill_reports_a_project_whose_previews_are_already_there(
    root: Path, tmp_path: Path
) -> None:
    # Ingest caches a preview per asset, so the backfill is a no-op — and its
    # report says examined 0 rather than pretending to have done work.
    ok(root, "ingest", str(stills(tmp_path)), "-p", "road-signs")
    document = payload(root, "backfill-thumbnails", "-p", "road-signs")
    assert document["examined"] == 0
    assert document["filled"] == []
    assert document["unreadable"] == []


def test_backfill_says_what_it_examined_on_stderr(root: Path, tmp_path: Path) -> None:
    ok(root, "ingest", str(stills(tmp_path)), "-p", "road-signs")
    result = run(root, "backfill-thumbnails", "-p", "road-signs")
    assert result.exit_code == 0, result.output
    assert "Examined 0 asset(s)" in result.stderr


# --- a directory of point-cloud scans -----------------------------------------


def test_point_clouds_register_a_scan_source_with_its_frame(root: Path, tmp_path: Path) -> None:
    scans = write_scans(tmp_path / "scans")
    document = payload(
        root, "ingest", str(scans), "-p", "road-signs", "--point-clouds", "camera_rdf"
    )

    assert document["source"]["kind"] == "point_cloud_directory"
    assert document["source"]["frame"] == "camera_rdf"
    assert (document["created"], document["failed"]) == (2, 0)
    assert _sources(root) == [SourceKind.POINT_CLOUD_DIRECTORY]


def test_an_unknown_frame_is_a_usage_error(root: Path, tmp_path: Path) -> None:
    scans = write_scans(tmp_path / "scans")
    result = run(root, "ingest", str(scans), "-p", "road-signs", "--point-clouds", "lidar_up")
    assert result.exit_code == 2
    assert "lidar_up" in usage_error(result)


# --- interruption and the shared result document ------------------------------


def test_repeated_ctrl_c_on_a_folder_settles_the_row_and_it_resumes(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = signal.getsignal(signal.SIGINT)
    real_fail = IngestService._fail

    def interrupted(self: IngestService, *_: object) -> None:
        os.kill(os.getpid(), signal.SIGINT)

    def second_ctrl_c_while_settling(self: IngestService, *args: object) -> None:
        os.kill(os.getpid(), signal.SIGINT)
        real_fail(self, *args)  # type: ignore[arg-type]

    monkeypatch.setattr(IngestService, "_store", interrupted)
    monkeypatch.setattr(IngestService, "_fail", second_ctrl_c_while_settling)

    result = run(root, "ingest", str(stills(tmp_path)), "-p", "road-signs")

    assert result.exit_code == 1, result.output
    assert "recorded as failed" in result.stderr
    assert result.stdout.strip() == ""
    assert signal.getsignal(signal.SIGINT) is before
    monkeypatch.undo()
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name("road-signs")
        [source] = SourceService(service).list(project.id)
        ingest = IngestService(service)
        [row] = ingest.list(source.id)
        assert row.state is IngestState.FAILED
        resumed = ingest.resume(row.id)
        assert resumed.created == 6
        assert ingest.get(row.id).state is IngestState.COMPLETED
        with service.unit_of_work() as uow:
            assert len(uow.assets.list(project.id)) == 6


def test_the_directory_json_is_the_shared_ingest_outcome(root: Path, tmp_path: Path) -> None:
    document = payload(root, "ingest", str(stills(tmp_path, stray=True)), "-p", "road-signs")

    assert set(document) == set(shapes.IngestOutcome.__annotations__)
    assert document["state"] == "completed"
    assert document["processed"] == document["total"] == 7
    assert document["batch_name"] is None
    assert UUID(document["ingest_job_id"])


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--fps", "0"], "extraction rate must be a positive number"),
        (["--fps", "-1"], "extraction rate must be a positive number"),
        (["--end-seconds", "0"], "end time must be a positive number"),
        (["--scale", "0"], "--scale"),
        (["--scale", "101"], "--scale"),
        (["--start-seconds", "-1"], "--start-seconds"),
    ],
)
def test_a_clip_option_outside_the_rest_bounds_is_a_usage_error(
    root: Path, tmp_path: Path, argv: list[str], message: str
) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"never decoded")

    result = run(root, "ingest", str(clip), "-p", "road-signs", *argv)

    assert result.exit_code == 2, result.output
    assert message in usage_error(result)
