"""Ingest jobs and the browser's video-import session, which only the SDK and REST offer.

The CLI and MCP run an ingest synchronously and decode a clip themselves, so they have no job to
read back, resume, or session to stream into (`cli-synchronous-ingest`, `mcp-no-poll`,
`mcp-video-import` in `_coverage.py`).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import shutil
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4

from tests.fixtures.media import write_image
from tests.surfaces._scenario import KERNEL_AND_HTTP, Scenario
from tests.surfaces._surfaces import Outcome, ok, plain
from tests.surfaces._world import DRAFT, World, write_folder

from visionset import wire
from visionset.kernel.domain import (
    IncomingFrame,
    TimeRange,
    VideoImport,
    VideoMetadata,
)
from visionset.kernel.services import (
    BatchService,
    DatasetService,
    IngestService,
    JobService,
    SourceService,
    VideoImportService,
    WorkspaceService,
)

FRAME_SIZE = (32, 24)
METADATA = {
    "width": FRAME_SIZE[0],
    "height": FRAME_SIZE[1],
    "fps": 10.0,
    "duration_seconds": 4.0,
    "codec": "h264",
}
EXPECTED = 4
_SESSION_CLOCKS = {"started_at", "updated_at"}


def _ref(world: World, one: str | None) -> UUID:
    return uuid4() if one in (None, "unknown") else world.named[one]


def _first_source(world: World) -> UUID:
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        return SourceService(workspace).list(world.project_id)[0].id


def named_run(world: World) -> None:
    source = _first_source(world)
    with WorkspaceService.open(world.root) as workspace:
        (job,) = IngestService(workspace).list(source)
    world.named["source"] = source
    world.named["run"] = job.id


def _second_source(world: World, layout: str, name: str) -> UUID:
    assert world.project_id is not None
    directory = write_folder(world.root.parent / name, layout)
    with WorkspaceService.open(world.root) as workspace:
        source = SourceService(workspace).register_images(
            world.project_id, directory, display_name=name
        )
    world.named[name] = source.id
    return source.id


def with_pending_run(world: World) -> None:
    """The first run done, and a second source with a run asked for and not started."""
    named_run(world)
    source = _second_source(world, "fresh", "later")
    with WorkspaceService.open(world.root) as workspace:
        job = IngestService(workspace).enqueue(source, batch_name="later-batch")
    world.named["pending-run"] = job.id


def with_mixed_run(world: World) -> None:
    """A finished run that skipped a file that is not an image and found a duplicate."""
    named_run(world)
    source = _second_source(world, "mixed", "mixed")
    with WorkspaceService.open(world.root) as workspace:
        result = IngestService(workspace).ingest(source, batch_name="mixed-batch")
    world.named["mixed-run"] = result.job_id


def with_failed_run(world: World) -> None:
    """A run that could not reach its folder and said so on the row, the folder back in place."""
    named_run(world)
    source = _second_source(world, "fresh", "lost")
    directory = world.root.parent / "lost"
    with WorkspaceService.open(world.root) as workspace:
        ingest = IngestService(workspace)
        job = ingest.enqueue(source, batch_name="lost-batch")
        shutil.rmtree(directory)
        with contextlib.suppress(Exception):
            ingest.resume(job.id)
        assert ingest.get(job.id).state.value == "failed"
    write_folder(directory, "fresh")
    world.named["failed-run"] = job.id


def _counts(world: World) -> dict[str, Any]:
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        batches = BatchService(workspace).list(world.project_id)
        return {
            "assets": len(IngestService(workspace).assets(world.project_id)),
            "batches": sorted(b.name for b in batches),
            "sources": sorted(s.name for s in SourceService(workspace).list(world.project_id)),
        }


def _run_doc(document: dict[str, Any]) -> dict[str, Any]:
    return {
        **document,
        "failures": sorted(
            (f["name"].rsplit("/", 1)[-1], f["kind"], f["reason"]) for f in document["failures"]
        ),
    }


class _Runs:
    """The three ingest-job verbs over one ``_run_call(op, ...)`` per surface."""

    def _ran(self: Any, op: str, one: str | None) -> Outcome:
        job = _ref(self.world, one)
        answered = self._run_call(op, job)
        if "refused" in answered:
            return answered
        if op == "list":
            return ok(
                page=self._scrub(
                    {"items": [_run_doc(i) for i in answered["items"]], "total": answered["total"]}
                )
            )
        stored = self._run_call("get", job)
        return ok(job=self._scrub(_run_doc(stored)), project=_counts(self.world))

    def ingest_job_list(self, source: str = "source") -> Outcome:
        return self._ran("list", source)

    def ingest_job_get(self, job: str = "run") -> Outcome:
        job_id = _ref(self.world, job)
        found = self._run_call("get", job_id)
        if "refused" in found:
            return found
        return ok(job=self._scrub(_run_doc(found)))

    def ingest_job_resume(self, job: str = "run") -> Outcome:
        return self._ran("resume", job)


def _frame(seed: int, size: tuple[int, int] = FRAME_SIZE) -> bytes:
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as scratch:
        return write_image(Path(scratch) / "frame.jpg", size=size, seed=seed).read_bytes()


def _descriptor(spec: dict[str, Any], fps: float = 1.0) -> dict[str, Any]:
    size = spec.get("size", FRAME_SIZE)
    return {
        "ordinal": spec["ordinal"],
        "requested_timestamp": spec.get("requested_timestamp", spec["ordinal"] / fps),
        "source_timestamp": spec.get("source_timestamp"),
        "width": size[0],
        "height": size[1],
    }


def _session_doc(session: VideoImport) -> dict[str, Any]:
    return {
        "id": str(session.id),
        "project_id": str(session.project_id),
        "source_id": str(session.source_id),
        "state": session.state.value,
        "expected_frame_count": session.expected_frame_count,
        "received_frame_count": session.received_frame_count,
        "batch_id": None if session.batch_id is None else str(session.batch_id),
    }


def _destination(world: World, which: str | None) -> UUID | None:
    if which is None:
        return None
    if which == "unknown":
        return uuid4()
    return world.draft_id if which == "draft" else world.batch_id


def _selection(body: dict[str, Any]) -> dict[str, Any]:
    return {
        "extraction_fps": body.get("extraction_fps", 1.0),
        "ranges": [TimeRange(**r) for r in body.get("ranges", [])],
        "scale_percent": body.get("scale_percent", 100),
    }


def _start_body(world: World, body: dict[str, Any]) -> dict[str, Any]:
    destination = _destination(world, body.get("batch"))
    sent = {k: v for k, v in body.items() if k not in {"batch", "project"}}
    return {
        "display_name": "drive.mp4",
        "metadata": METADATA,
        **sent,
        **({} if destination is None else {"batch_id": str(destination)}),
    }


def with_session(frames: tuple[int, ...] = (), end: str | None = None, **start: Any) -> Any:
    """A session opened through the kernel, ``frames`` staged, then committed or aborted."""

    def prepare(world: World) -> None:
        assert world.project_id is not None
        destination = _destination(world, start.get("batch"))
        with WorkspaceService.open(world.root) as workspace:
            service = VideoImportService(workspace)
            session = service.start(
                world.project_id,
                display_name="drive.mp4",
                metadata=VideoMetadata(**METADATA),
                batch_id=destination,
                batch_name=start.get("batch_name"),
                group_label=start.get("group_label"),
                **_selection(start),
            )
            if frames:
                service.append_frames(
                    session.id,
                    [
                        IncomingFrame(**_descriptor({"ordinal": n}), content=BytesIO(_frame(n)))
                        for n in frames
                    ],
                )
            if end == "commit":
                service.commit(session.id)
            elif end == "abort":
                service.abort(session.id)
        world.named["import"] = session.id
        world.named["import-source"] = session.source_id

    return prepare


def _import_assets(world: World) -> dict[str, Any]:
    """Every frame a session turned into an asset, by position, and the bytes they hold."""
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        found = [
            a
            for a in IngestService(workspace).assets(world.project_id)
            if a.frame_index is not None
        ]
    found.sort(key=lambda a: a.frame_index or 0)
    return {
        "frames": [(a.frame_index, round(a.frame_timestamp or 0.0, 6)) for a in found],
        "digest": hashlib.sha256("".join(a.content_hash for a in found).encode()).hexdigest(),
    }


def _import_source(world: World, source_id: str) -> dict[str, Any]:
    with WorkspaceService.open(world.root) as workspace:
        return plain(wire.source(SourceService(workspace).get(UUID(source_id))))


class _Imports:
    """The five video-import verbs over one ``_import_call(op, ...)`` per surface."""

    def _session(self: Any, document: dict[str, Any]) -> dict[str, Any]:
        return self._scrub({k: v for k, v in document.items() if k not in _SESSION_CLOCKS})

    def video_import_start(self, **body: Any) -> Outcome:
        project = (
            _ref(self.world, body.get("project")) if "project" in body else self.world.project_id
        )
        answered = self._import_call("start", project, _start_body(self.world, body))
        if "refused" in answered:
            return answered
        source = _import_source(self.world, answered["source_id"])
        source.pop("registered_at")
        return ok(
            session=self._session(answered),
            source=self._scrub(source),
            project=_counts(self.world),
        )

    def video_import_get(self, session: str = "import") -> Outcome:
        answered = self._import_call("get", _ref(self.world, session), None)
        if "refused" in answered:
            return answered
        return ok(session=self._session(answered))

    def video_import_append(self, frames: list[dict[str, Any]], session: str = "import") -> Outcome:
        one = _ref(self.world, session)
        answered = self._import_call("append", one, frames)
        if "refused" in answered:
            return answered
        return ok(session=self._session(answered), project=_counts(self.world))

    def video_import_commit(self, session: str = "import", *, again: bool = False) -> Outcome:
        one = _ref(self.world, session)
        answered = self._import_call("commit", one, None)
        if "refused" in answered:
            return answered
        if again:
            answered = self._import_call("commit", one, None)
        stored = self._import_call("get", one, None)
        return ok(
            batch=self._scrub(answered),
            session=self._session(stored),
            assets=_import_assets(self.world),
            project=_counts(self.world),
        )

    def video_import_abort(self, session: str = "import", *, again: bool = False) -> Outcome:
        one = _ref(self.world, session)
        answered = self._import_call("abort", one, None)
        if "refused" in answered:
            return answered
        if again:
            answered = self._import_call("abort", one, None)
        stored = self._import_call("get", one, None)
        source = _import_source(self.world, stored["source_id"])
        source.pop("registered_at")
        return ok(
            session=self._session(stored),
            source=self._scrub(source),
            assets=_import_assets(self.world),
            project=_counts(self.world),
        )


class SdkRuns(_Runs, _Imports):
    def _run_call(self: Any, op: str, one: UUID) -> Any:
        def act(ws: WorkspaceService) -> Any:
            ingest = IngestService(ws)
            if op == "list":
                found = ingest.list(one)
                return {"items": [plain(wire.ingest_job(j)) for j in found], "total": len(found)}
            if op == "resume":
                ingest.resume(one)
            return plain(wire.ingest_job(ingest.get(one)))

        return self._try(act)

    def _import_call(self: Any, op: str, one: UUID, payload: Any) -> Any:
        def act(ws: WorkspaceService) -> Any:
            service = VideoImportService(ws)
            if op == "start":
                body = payload
                return _session_doc(
                    service.start(
                        one,
                        display_name=body["display_name"],
                        metadata=VideoMetadata(**body["metadata"]),
                        batch_id=None if "batch_id" not in body else UUID(body["batch_id"]),
                        **{
                            k: body[k]
                            for k in ("batch_name", "group_label", "materializer")
                            if k in body
                        },
                        extraction_fps=body.get("extraction_fps", 1.0),
                        ranges=[TimeRange(**r) for r in body.get("ranges", [])],
                        scale_percent=body.get("scale_percent", 100),
                    )
                )
            if op == "get":
                return _session_doc(service.get(one))
            if op == "append":
                chunk = [
                    IncomingFrame(
                        **_descriptor(spec),
                        content=BytesIO(_frame(spec["seed"], spec.get("size", FRAME_SIZE))),
                    )
                    for spec in payload
                ]
                return _session_doc(service.append_frames(one, chunk))
            if op == "abort":
                service.abort(one)
                return {}
            batch = service.commit(one)
            batches = BatchService(ws)
            return plain(
                wire.batch(
                    batch,
                    JobService(ws).batch_progress(batch.id),
                    promoted=DatasetService(ws).promoted_asset_ids(batch.project_id),
                    pre_labeled=batches.latest_pre_label_job(batch.id),
                    modalities=batches.modalities(batch.project_id).get(batch.id, ()),
                )
            )

        return self._try(act)


class RestRuns(_Runs, _Imports):
    def _run_call(self: Any, op: str, one: UUID) -> Any:
        if op == "list":
            return self._answer(self.client.get(f"/sources/{one}/ingest-jobs"), 200)
        if op == "resume":
            answered = self._answer(self.client.post(f"/ingest-jobs/{one}/resume"), 202)
            if "refused" in answered:
                return answered
        return self._answer(self.client.get(f"/ingest-jobs/{one}"), 200)

    def _import_call(self: Any, op: str, one: UUID, payload: Any) -> Any:
        if op == "start":
            return self._answer(
                self.client.post(f"/projects/{one}/video-imports", json=payload), 201
            )
        if op == "get":
            return self._answer(self.client.get(f"/video-imports/{one}"), 200)
        if op == "append":
            return self._answer(
                self.client.post(
                    f"/video-imports/{one}/frames",
                    files=[
                        (
                            "files",
                            (
                                f"{n}.jpg",
                                _frame(s["seed"], s.get("size", FRAME_SIZE)),
                                "image/jpeg",
                            ),
                        )
                        for n, s in enumerate(payload)
                    ],
                    data={"descriptors": json.dumps([_descriptor(s) for s in payload])},
                ),
                200,
            )
        if op == "abort":
            return self._answer(self.client.delete(f"/video-imports/{one}"), 204)
        return self._answer(self.client.post(f"/video-imports/{one}/commit"), 200)


def _frames(*ordinals: int, **over: Any) -> list[dict[str, Any]]:
    return [{"ordinal": n, "seed": n, **over} for n in ordinals]


_ENDED = ("commit", "abort")
SURFACES = KERNEL_AND_HTTP

SCENARIOS: tuple[Scenario, ...] = (
    Scenario("ingest-job-list", "open", "ingest_job_list", {}, SURFACES, prepare=named_run),
    Scenario(
        "ingest-job-list-with-a-run-not-started",
        "open",
        "ingest_job_list",
        {"source": "later"},
        SURFACES,
        prepare=with_pending_run,
    ),
    Scenario(
        "ingest-job-list-with-failures",
        "open",
        "ingest_job_list",
        {"source": "mixed"},
        SURFACES,
        prepare=with_mixed_run,
    ),
    Scenario(
        "ingest-job-list-unknown-source",
        "open",
        "ingest_job_list",
        {"source": "unknown"},
        SURFACES,
        refusal="SOURCE_NOT_FOUND",
    ),
    Scenario("ingest-job-get-completed", "open", "ingest_job_get", {}, SURFACES, prepare=named_run),
    Scenario(
        "ingest-job-get-pending",
        "open",
        "ingest_job_get",
        {"job": "pending-run"},
        SURFACES,
        prepare=with_pending_run,
    ),
    Scenario(
        "ingest-job-get-with-failures",
        "open",
        "ingest_job_get",
        {"job": "mixed-run"},
        SURFACES,
        prepare=with_mixed_run,
    ),
    Scenario(
        "ingest-job-get-failed",
        "open",
        "ingest_job_get",
        {"job": "failed-run"},
        SURFACES,
        prepare=with_failed_run,
    ),
    Scenario(
        "ingest-job-get-unknown",
        "open",
        "ingest_job_get",
        {"job": "unknown"},
        SURFACES,
        refusal="INGEST_JOB_NOT_FOUND",
    ),
    Scenario(
        "ingest-job-resume-pending",
        "open",
        "ingest_job_resume",
        {"job": "pending-run"},
        SURFACES,
        prepare=with_pending_run,
    ),
    Scenario(
        "ingest-job-resume-failed",
        "open",
        "ingest_job_resume",
        {"job": "failed-run"},
        SURFACES,
        prepare=with_failed_run,
    ),
    Scenario(
        "ingest-job-resume-completed",
        "open",
        "ingest_job_resume",
        {},
        SURFACES,
        prepare=named_run,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "ingest-job-resume-unknown",
        "open",
        "ingest_job_resume",
        {"job": "unknown"},
        SURFACES,
        refusal="INGEST_JOB_NOT_FOUND",
    ),
    Scenario("video-import-start", "open", "video_import_start", {}, SURFACES),
    Scenario(
        "video-import-start-with-a-cut-a-name-and-a-group",
        "open",
        "video_import_start",
        {
            "ranges": [{"start_seconds": 1.0, "end_seconds": 3.0}],
            "scale_percent": 50,
            "batch_name": "clip",
            "group_label": "drive-1",
            "materializer": "mediabunny/1.56.1",
        },
        SURFACES,
    ),
    Scenario(
        "video-import-start-into-a-draft",
        DRAFT,
        "video_import_start",
        {"batch": "draft"},
        SURFACES,
    ),
    Scenario(
        "video-import-start-into-an-approved-batch",
        "open",
        "video_import_start",
        {"batch": "batch"},
        SURFACES,
        refusal="BATCH_NOT_EDITABLE",
    ),
    Scenario(
        "video-import-start-into-an-unknown-batch",
        "open",
        "video_import_start",
        {"batch": "unknown"},
        SURFACES,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "video-import-start-with-a-blank-batch-name",
        "open",
        "video_import_start",
        {"batch_name": "  "},
        SURFACES,
        refusal="INVALID_NAME",
    ),
    Scenario(
        "video-import-start-in-an-unknown-project",
        "open",
        "video_import_start",
        {"project": "unknown"},
        SURFACES,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "video-import-get-open",
        "open",
        "video_import_get",
        {},
        SURFACES,
        prepare=with_session(frames=(0, 1)),
    ),
    Scenario(
        "video-import-get-committed",
        "open",
        "video_import_get",
        {},
        SURFACES,
        prepare=with_session(frames=(0, 1, 2, 3), end="commit"),
    ),
    Scenario(
        "video-import-get-aborted",
        "open",
        "video_import_get",
        {},
        SURFACES,
        prepare=with_session(frames=(0,), end="abort"),
    ),
    Scenario(
        "video-import-get-unknown",
        "open",
        "video_import_get",
        {"session": "unknown"},
        SURFACES,
        refusal="VIDEO_IMPORT_NOT_FOUND",
    ),
    Scenario(
        "video-import-append",
        "open",
        "video_import_append",
        {"frames": _frames(0, 1)},
        SURFACES,
        prepare=with_session(),
    ),
    Scenario(
        "video-import-append-resends-a-staged-frame",
        "open",
        "video_import_append",
        {"frames": _frames(0, 1)},
        SURFACES,
        prepare=with_session(frames=(0,)),
    ),
    Scenario(
        "video-import-append-conflicting-bytes",
        "open",
        "video_import_append",
        {"frames": [{"ordinal": 0, "seed": 99}]},
        SURFACES,
        prepare=with_session(frames=(0,)),
        refusal="FRAME_CONTENT_CONFLICT",
    ),
    Scenario(
        "video-import-append-outside-the-cut",
        "open",
        "video_import_append",
        {"frames": _frames(0)},
        SURFACES,
        prepare=with_session(ranges=[{"start_seconds": 2.0, "end_seconds": 4.0}]),
        refusal="FRAME_ORDINAL_OUT_OF_RANGE",
    ),
    Scenario(
        "video-import-append-off-the-grid",
        "open",
        "video_import_append",
        {"frames": [{"ordinal": 1, "seed": 1, "requested_timestamp": 1.5}]},
        SURFACES,
        prepare=with_session(),
        refusal="FRAME_TIMESTAMP_OFF_GRID",
    ),
    Scenario(
        "video-import-append-another-size",
        "open",
        "video_import_append",
        {"frames": [{"ordinal": 0, "seed": 0, "size": (16, 12)}]},
        SURFACES,
        prepare=with_session(),
        refusal="UNSUPPORTED_MEDIA",
    ),
    Scenario(
        "video-import-append-to-an-aborted-session",
        "open",
        "video_import_append",
        {"frames": _frames(1)},
        SURFACES,
        prepare=with_session(frames=(0,), end="abort"),
        refusal="VIDEO_IMPORT_NOT_OPEN",
    ),
    Scenario(
        "video-import-append-to-a-committed-session",
        "open",
        "video_import_append",
        {"frames": _frames(1)},
        SURFACES,
        prepare=with_session(frames=(0, 1, 2, 3), end="commit"),
        refusal="VIDEO_IMPORT_NOT_OPEN",
    ),
    Scenario(
        "video-import-append-unknown",
        "open",
        "video_import_append",
        {"frames": _frames(0), "session": "unknown"},
        SURFACES,
        refusal="VIDEO_IMPORT_NOT_FOUND",
    ),
    Scenario(
        "video-import-commit",
        "open",
        "video_import_commit",
        {},
        SURFACES,
        prepare=with_session(frames=(0, 1, 2, 3)),
    ),
    Scenario(
        "video-import-commit-twice",
        "open",
        "video_import_commit",
        {"again": True},
        SURFACES,
        prepare=with_session(frames=(0, 1, 2, 3)),
    ),
    Scenario(
        "video-import-commit-into-a-draft",
        DRAFT,
        "video_import_commit",
        {},
        SURFACES,
        prepare=with_session(frames=(0, 1, 2, 3), batch="draft"),
    ),
    Scenario(
        "video-import-commit-with-a-named-batch",
        "open",
        "video_import_commit",
        {},
        SURFACES,
        prepare=with_session(
            frames=(1, 2), batch_name="clip", ranges=[{"start_seconds": 1.0, "end_seconds": 3.0}]
        ),
    ),
    Scenario(
        "video-import-commit-incomplete",
        "open",
        "video_import_commit",
        {},
        SURFACES,
        prepare=with_session(frames=(0, 1)),
        refusal="VIDEO_IMPORT_INCOMPLETE",
    ),
    Scenario(
        "video-import-commit-aborted",
        "open",
        "video_import_commit",
        {},
        SURFACES,
        prepare=with_session(frames=(0,), end="abort"),
        refusal="VIDEO_IMPORT_NOT_OPEN",
    ),
    Scenario(
        "video-import-commit-unknown",
        "open",
        "video_import_commit",
        {"session": "unknown"},
        SURFACES,
        refusal="VIDEO_IMPORT_NOT_FOUND",
    ),
    Scenario(
        "video-import-abort",
        "open",
        "video_import_abort",
        {},
        SURFACES,
        prepare=with_session(frames=(0, 1)),
    ),
    Scenario(
        "video-import-abort-twice",
        "open",
        "video_import_abort",
        {"again": True},
        SURFACES,
        prepare=with_session(frames=(0,)),
    ),
    Scenario(
        "video-import-abort-committed",
        "open",
        "video_import_abort",
        {},
        SURFACES,
        prepare=with_session(frames=(0, 1, 2, 3), end="commit"),
        refusal="VIDEO_IMPORT_NOT_OPEN",
    ),
    Scenario(
        "video-import-abort-unknown",
        "open",
        "video_import_abort",
        {"session": "unknown"},
        SURFACES,
        refusal="VIDEO_IMPORT_NOT_FOUND",
    ),
)
