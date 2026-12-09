"""Behavioral parity scenarios for the `connections` operation family (#1627).

Inference connections, the build's provider catalog, and the background queue the browser and the
CLI read. Nothing here touches a network or a model hub: weights, integrity reads, endpoint
answers and hub listings are replaced where the code reaches for them, the way the per-surface
suites do.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

from tests.cli._flow import run as cli_run
from tests.cli._flow import runner
from tests.mcp._flow import call as mcp_call
from tests.mcp._flow import call_destructive as mcp_call_destructive
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import Outcome, _envelope, ok, plain, refused
from tests.surfaces._world import World

from visionset import wire
from visionset.cli.main import app
from visionset.inference import http_provider as http_module
from visionset.inference import integrity as integrity_module
from visionset.inference import (
    read_connection,
    read_connections,
    weights_cache_of,
)
from visionset.inference import weights as weights_module
from visionset.inference.digests import Digest, PublishedDigest
from visionset.kernel.domain import (
    BackgroundJobOutcome,
    BackgroundJobSpec,
    BackgroundJobState,
    ConnectionType,
    DownloadSize,
)
from visionset.kernel.errors import (
    InferenceEndpointUnavailable,
    LocalInferenceUnavailable,
    WeightsDamaged,
)
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

LOCAL: dict[str, Any] = {
    "connection_type": "local",
    "model_id": "some/model",
    "model_revision": "abc123",
    "device": "cpu",
    "precision": "fp32",
}
REMOTE: dict[str, Any] = {
    "connection_type": "http",
    "model_id": "remote/detector",
    "model_revision": "v1",
    "endpoint_url": "http://127.0.0.1:9/describe",
}
FAMILY = "grounding-dino"
ANSWER: dict[str, Any] = {"model_ref": "remote/detector@v1", "capability": "text_detect"}
NO_SDK = ("rest", "cli", "mcp")
UNKNOWN = "nothing-here"
MISSING_ID = "unknown"

_CREATE_FLAGS = {
    "model_id": "--model",
    "model_revision": "--revision",
    "device": "--device",
    "precision": "--precision",
    "endpoint_url": "--endpoint",
    "provider_id": "--provider",
    "credential_env": "--credential-env",
    "origin": "--origin",
}


def _unstamped(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _unstamped(v) for k, v in value.items() if k != "updated_at"}
    if isinstance(value, list):
        return [_unstamped(one) for one in value]
    return value


_QUEUE_RUNS = ("download", "integrity_check")


def _stored(world: World, *, queue_runs: bool = True) -> list[dict[str, Any]]:
    """Every connection as the kernel reads it, the projection every surface answers with.

    ``queue_runs`` is the latest download and check read from the job queue.
    """
    with WorkspaceService.open(world.root) as workspace:
        readings = read_connections(workspace, InferenceConnectionService(workspace).list())
    shown = [_unstamped(plain(wire.connection_reading(one))) for one in readings]
    return (
        shown
        if queue_runs
        else [{k: v for k, v in one.items() if k not in _QUEUE_RUNS} for one in shown]
    )


def _connection_id(world: World, name: str) -> str | None:
    with WorkspaceService.open(world.root) as workspace:
        found = [c for c in InferenceConnectionService(workspace).list() if c.name == name]
    return str(found[0].id) if found else None


def _reference(world: World, ref: str) -> str:
    """The id of the connection a scenario names, or an id nothing holds."""
    return _connection_id(world, ref) or str(uuid4())


def _ref(world: World, ref: str, *, by_name: bool) -> str:
    if ref == MISSING_ID:
        return UNKNOWN if by_name else str(uuid4())
    return ref if by_name else _reference(world, ref)


def _answer(surface: Any, document: dict[str, Any] | None) -> Outcome:
    return ok(
        answered=None if document is None else surface._scrub(_unstamped(document)),
        stored=surface._scrub(_stored(surface.world)),
    )


def _page(surface: Any, page: dict[str, Any]) -> Outcome:
    return ok(
        items=surface._scrub(_unstamped(page["items"])),
        total=page["total"],
    )


def _removed(surface: Any) -> Outcome:
    return ok(stored=surface._scrub(_stored(surface.world)))


def _mcp_removed(surface: Any, body: dict[str, Any], connection_id: str) -> Outcome:
    assert body["deleted"]["id"] == connection_id, body
    return _removed(surface)


def _validation(outcome: Outcome) -> Outcome:
    """A value the kernel refuses is one code on every surface; the wording is the transport's."""
    found = outcome.get("refused")
    if found is not None and found["code"] == "VALIDATION_ERROR":
        return refused("VALIDATION_ERROR", None)
    return outcome


def _mcp(surface: Any, tool: str, shape: Callable[[Any], Outcome], **arguments: Any) -> Outcome:
    destructive = arguments.pop("destructive", False)
    result = (mcp_call_destructive if destructive else mcp_call)(tool, **arguments)
    assert not result.is_error, result.content
    body = result.structured_content
    assert body is not None
    if "error" in body:
        return _validation(_envelope(body, surface.names))
    return shape(body)


def _made(name: str, **fields: Any) -> Callable[[World], None]:
    def make(world: World) -> None:
        with WorkspaceService.open(world.root) as workspace:
            service = InferenceConnectionService(workspace)
            created = service.create(
                name,
                connection_type=ConnectionType(fields["connection_type"]),
                **{k: v for k, v in fields.items() if k != "connection_type"},
            )
        world.named[f"connection-{name}"] = created.id

    return make


def _ready(name: str, **fields: Any) -> Callable[[World], None]:
    def make(world: World) -> None:
        _made(name, **fields)(world)
        with WorkspaceService.open(world.root) as workspace:
            service = InferenceConnectionService(workspace)
            found = service.get_by_name(name)
            service.record_weights_ready(found.id, model_family=FAMILY)

    return make


def _tested(name: str) -> Callable[[World], None]:
    def make(world: World) -> None:
        with WorkspaceService.open(world.root) as workspace:
            service = InferenceConnectionService(workspace)
            service.record_endpoint_answer(
                service.get_by_name(name).id, model_family="text_detect", provider_id="http"
            )

    return make


def _together(*steps: Callable[[World], None]) -> Callable[[World], None]:
    def prepare(world: World) -> None:
        for step in steps:
            step(world)

    return prepare


def _still_damaged(*_: Any, **__: Any) -> None:
    """The one place a repair runs: it re-fetches, reads again and finds the files still wrong."""
    raise WeightsDamaged("the re-fetched files still do not match their published digests")


@contextmanager
def _offline(*, transfer: Exception | None = None) -> Iterator[None]:
    """A hub that is never asked: the transfer, the size and the family are answered in place."""

    def fetched(*_: Any, **__: Any) -> Path:
        if transfer is not None:
            raise transfer
        return Path("snapshot")

    with ExitStack() as stack:
        stack.enter_context(patch.object(weights_module, "download", fetched))
        stack.enter_context(patch.object(weights_module, "require", lambda: None))
        stack.enter_context(
            patch.object(
                weights_module,
                "download_size",
                lambda model_id, model_revision: DownloadSize(
                    model_id=model_id, model_revision=model_revision, total_bytes=10, file_count=1
                ),
            )
        )
        stack.enter_context(patch.object(weights_module, "family_of", lambda *_, **__: FAMILY))
        stack.enter_context(patch.object(weights_module, "repair_snapshot", _still_damaged))
        stack.enter_context(patch("visionset.server.routes.inference.require_local_inference"))
        yield


def _verification(*, damaged: bool = False) -> Any:
    digest = PublishedDigest(path="model.safetensors", digest=Digest.SHA256, value="0" * 64)
    return integrity_module.Verification(
        commit="c0ffee",
        files_checked=3,
        bytes_read=99,
        damaged=(digest,) if damaged else (),
        missing=(),
    )


@contextmanager
def _integrity(*, damaged: bool = False) -> Iterator[None]:
    """Every file of the snapshot read in place: three files, 99 bytes, intact or one damaged."""

    @contextmanager
    def unlocked(*_: Any, **__: Any) -> Iterator[None]:
        yield

    with ExitStack() as stack:
        stack.enter_context(
            patch.object(
                integrity_module, "verify_snapshot", lambda *_, **__: _verification(damaged=damaged)
            )
        )
        stack.enter_context(patch.object(integrity_module, "snapshot_lock", unlocked))
        stack.enter_context(patch.object(integrity_module, "record_damage", lambda *_, **__: None))
        stack.enter_context(patch.object(integrity_module, "clear_damage", lambda *_, **__: None))
        stack.enter_context(patch("visionset.server.routes.inference.require_local_inference"))
        yield


@contextmanager
def _endpoint(answer: dict[str, Any] | None) -> Iterator[None]:
    """An endpoint that answers the contract, or one that cannot be reached."""

    def exchange(*_: Any, **__: Any) -> dict[str, Any]:
        if answer is None:
            raise InferenceEndpointUnavailable("endpoint http://127.0.0.1:9/describe is down")
        return answer

    with patch.object(http_module, "_exchange", exchange):
        yield


def _hub(kind: str) -> Any:
    files = {
        "sized": [SimpleNamespace(rfilename="model.safetensors", size=10)],
        "pickled": [SimpleNamespace(rfilename="pytorch_model.bin", size=10)],
    }[kind]
    hub = SimpleNamespace(model_info=lambda *_, **__: SimpleNamespace(siblings=files))
    weights_module.known_sizes().clear()
    return patch.object(weights_module, "imported", lambda _name: hub)


def _without_incident(outcome: Outcome) -> Outcome:
    """The REST envelope's log correlation id is per request; only REST has a log to correlate."""
    found = outcome.get("refused")
    if found is not None and isinstance(found["detail"], dict):
        detail = {k: v for k, v in found["detail"].items() if k != "incident_id"}
        return refused(found["code"], detail)
    return outcome


def _size_fields(document: dict[str, Any]) -> Outcome:
    return ok(size=document)


def _create_flags(fields: dict[str, Any]) -> list[str]:
    return [
        arg
        for key, flag in _CREATE_FLAGS.items()
        if fields.get(key) is not None
        for arg in (flag, str(fields[key]))
    ]


def _run_fields(surface: Any, connection: str, result: dict[str, Any] | None = None) -> Outcome:
    """What a download or a check left, without the queue rows.

    The API queues a row for the browser to follow; the CLI and MCP run the operation inline and
    queue none (`surfaces.md`), so the connection's `download` and `integrity_check` readings
    are the one difference and everything else the run changed is compared.
    """
    return ok(
        connection=surface._scrub(connection),
        result=None if result is None else surface._scrub(result),
        stored=surface._scrub(_stored(surface.world, queue_runs=False)),
    )


def _plain_cli(*argv: str) -> tuple[int, Any]:
    """A command that opens no workspace takes no ``--workspace``."""
    result = runner.invoke(app, [*argv, "--json"])
    return result.exit_code, json.loads(result.stdout)


BACKGROUND = ("rest", "cli")
ARCHIVE = b"PK-archive-bytes"
_HINT = "; poll GET /background-jobs/"


def _background(world: World) -> None:
    """Five runs: with an archive, failed, with no file, with a removed file, and queued."""
    with WorkspaceService.open(world.root) as workspace:
        queue = workspace.job_queue
        archive = world.root / "exports" / "a.zip"
        archive.parent.mkdir(exist_ok=True)
        archive.write_bytes(ARCHIVE)

        def settled(name: str, outcome: BackgroundJobOutcome) -> None:
            job = queue.enqueue(BackgroundJobSpec(type="export.release", payload={}))
            queue.claim("parity", job_id=job.id)
            queue.finish(job.id, outcome)
            world.named[name] = job.id

        done = BackgroundJobState.SUCCEEDED
        settled("bg-done", BackgroundJobOutcome(state=done, result={"archive": "exports/a.zip"}))
        settled(
            "bg-failed",
            BackgroundJobOutcome(
                state=BackgroundJobState.FAILED, error="the disk is full", error_code="DISK_FULL"
            ),
        )
        settled("bg-bare", BackgroundJobOutcome(state=done, result={"n": 1}))
        settled("bg-gone", BackgroundJobOutcome(state=done, result={"archive": "exports/gone.zip"}))
        queued = queue.enqueue(BackgroundJobSpec(type="inference.download_weights", payload={}))
        world.named["bg-queued"] = queued.id


def _job_id(world: World, which: str) -> str:
    return str(uuid4()) if which == "unknown" else str(world.named[f"bg-{which}"])


def _unavailable(surface: Any, sentence: str) -> Outcome:
    """A file the job cannot hand over: the sentence is the kernel's, the framing the transport's.

    REST answers 404 or 409 and appends where to poll; the CLI reports a usage error, which Click
    prefixes with "Invalid value: ". Both carry the refusal's own sentence, which is compared.
    """
    kernel = sentence.removeprefix("Invalid value: ").split(_HINT)[0]
    return refused("ARTIFACT_UNAVAILABLE", surface._scrub(kernel))


def _jobs(surface: Any, page: dict[str, Any]) -> Outcome:
    return ok(items=surface._scrub(page["items"]), total=page["total"])


def _file(surface: Any, job: str, content: bytes) -> Outcome:
    return ok(
        job=surface._scrub(job),
        bytes=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
    )


class SdkVerbs:
    def connection_create(self, name: str, **fields: Any) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            created = InferenceConnectionService(ws).create(
                name,
                connection_type=ConnectionType(fields.pop("connection_type")),
                **fields,
            )
            return _answer(self, plain(wire.connection(created, cache=weights_cache_of(created))))

        return self._try(act)

    def connection_get(self, ref: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = InferenceConnectionService(ws).get(UUID(_ref(self.world, ref, by_name=False)))
            return _answer(self, plain(wire.connection_reading(read_connection(ws, found))))

        return self._try(act)

    def connection_list(self) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            readings = read_connections(ws, InferenceConnectionService(ws).list())
            return _page(
                self,
                {
                    "items": [plain(wire.connection_reading(r)) for r in readings],
                    "total": len(readings),
                },
            )

        return self._try(act)

    def connection_update(self, ref: str, **fields: Any) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            service = InferenceConnectionService(ws)
            edited = service.update(UUID(_ref(self.world, ref, by_name=False)), **fields)
            return _answer(self, plain(wire.connection_reading(read_connection(ws, edited))))

        return self._try(act)

    def connection_delete(self, ref: str, *, confirm: bool = True) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            service = InferenceConnectionService(ws)
            found = service.get(UUID(_ref(self.world, ref, by_name=False)))
            service.delete(found.id)
            return _removed(self)

        return self._try(act)


class RestVerbs:
    def _connection_path(self, *tail: str) -> str:
        return "/".join(["/inference/connections", *tail])

    def _job(self, response: Any) -> Outcome | None:
        """The finished run a 202 pointed at: its refusal if it failed, nothing if it succeeded."""
        answer = self._answer(response, 202)
        if "refused" in answer:
            return answer
        job = self.client.get(f"/background-jobs/{answer['id']}").json()
        if job["state"] != BackgroundJobState.SUCCEEDED.value:
            return refused(job["error_code"], None)
        return None

    def connection_create(self, name: str, **fields: Any) -> Outcome:
        response = self.client.post(self._connection_path(), json={"name": name, **fields})
        return _validation(self._fold(self._answer(response, 201), lambda b: _answer(self, b)))

    def connection_get(self, ref: str) -> Outcome:
        response = self.client.get(self._connection_path(_ref(self.world, ref, by_name=False)))
        return self._fold(self._answer(response, 200), lambda b: _answer(self, b))

    def connection_list(self) -> Outcome:
        response = self.client.get(self._connection_path())
        return self._fold(self._answer(response, 200), lambda b: _page(self, b))

    def connection_update(self, ref: str, **fields: Any) -> Outcome:
        response = self.client.patch(
            self._connection_path(_ref(self.world, ref, by_name=False)), json=fields
        )
        return _validation(self._fold(self._answer(response, 200), lambda b: _answer(self, b)))

    def connection_delete(self, ref: str, *, confirm: bool = True) -> Outcome:
        found = _ref(self.world, ref, by_name=False)
        response = self.client.delete(self._connection_path(found))
        return self._fold(self._answer(response, 204), lambda _: _removed(self))

    def _launched(self, response: Any) -> Outcome | dict[str, Any]:
        """The finished run a 202 pointed at, or the refusal the request or the run ended in."""
        answer = self._answer(response, 202)
        if "refused" in answer:
            return answer
        job = self.client.get(f"/background-jobs/{answer['id']}").json()
        if job["state"] != BackgroundJobState.SUCCEEDED.value:
            return refused(job["error_code"], None)
        return job

    def connection_download(
        self, ref: str, *, repair: bool = False, transfer_fails: bool = False
    ) -> Outcome:
        found = _ref(self.world, ref, by_name=False)
        failure = LocalInferenceUnavailable("the transfer failed") if transfer_fails else None
        with _offline(transfer=failure):
            response = self.client.post(
                self._connection_path(found, "download"), params={"repair": repair}
            )
            run = self._launched(response)
        return run if "refused" in run else _run_fields(self, found)

    def connection_check(self, ref: str, *, damaged: bool = False) -> Outcome:
        found = _ref(self.world, ref, by_name=False)
        with _integrity(damaged=damaged):
            run = self._launched(self.client.post(self._connection_path(found, "check-integrity")))
        return run if "refused" in run else _run_fields(self, found, run["result"])

    def connection_test_endpoint(self, ref: str, *, endpoint: str = "answers") -> Outcome:
        with _endpoint(ANSWER if endpoint == "answers" else None):
            response = self.client.post(
                self._connection_path(_ref(self.world, ref, by_name=False), "test-endpoint")
            )
        return self._fold(self._answer(response, 200), lambda b: _answer(self, b))

    def inference_size(self, model_id: str, model_revision: str, *, hub: str) -> Outcome:
        with _hub(hub):
            response = self.client.get(
                "/inference/download-size",
                params={"model_id": model_id, "model_revision": model_revision},
            )
        return _without_incident(self._fold(self._answer(response, 200), _size_fields))

    def inference_providers(self) -> Outcome:
        response = self.client.get("/inference/providers")
        return self._fold(self._answer(response, 200), lambda body: ok(listing=body))

    def background_job_get(self, which: str) -> Outcome:
        response = self.client.get(f"/background-jobs/{_job_id(self.world, which)}")
        return self._fold(self._answer(response, 200), lambda b: ok(job=self._scrub(b)))

    def background_job_list(self, states: list[str]) -> Outcome:
        response = self.client.get("/background-jobs", params={"state": states})
        return self._fold(self._answer(response, 200), lambda b: _jobs(self, b))

    def background_job_artifact(self, which: str) -> Outcome:
        job = _job_id(self.world, which)
        response = self.client.get(f"/background-jobs/{job}/artifact")
        if response.status_code == 200:
            return _file(self, job, response.content)
        body = response.json()
        failure = body.get("error", body)
        if failure.get("code") not in {"CONFLICT", "NOT_FOUND", None}:
            return _envelope(body, self.names)
        return _unavailable(self, failure.get("detail") or failure["message"])


class CliVerbs:
    def _connection_run(self, verb: str, ref: str, *argv: str) -> tuple[int, Any]:
        return self._run("inference", verb, _ref(self.world, ref, by_name=True), *argv)

    def connection_create(self, name: str, **fields: Any) -> Outcome:
        code, body = self._run(
            "inference", "create", name, "--type", fields["connection_type"], *_create_flags(fields)
        )
        return _validation(self._fold(code, body, lambda found: _answer(self, found)))

    def connection_get(self, ref: str) -> Outcome:
        code, body = self._connection_run("show", ref)
        return self._fold(code, body, lambda found: _answer(self, found))

    def connection_list(self) -> Outcome:
        code, body = self._run("inference", "list")
        return self._fold(code, body, lambda found: _page(self, found))

    def connection_update(self, ref: str, **fields: Any) -> Outcome:
        flags = [
            arg
            for key, value in fields.items()
            for arg in ("--name" if key == "name" else _CREATE_FLAGS[key], str(value))
        ]
        code, body = self._connection_run("update", ref, *flags)
        return _validation(self._fold(code, body, lambda found: _answer(self, found)))

    def connection_delete(self, ref: str, *, confirm: bool = True) -> Outcome:
        done = cli_run(self.world.root, "inference", "delete", ref, "--yes")
        assert done.exit_code == 0, done.output
        return _removed(self)

    def connection_download(
        self, ref: str, *, repair: bool = False, transfer_fails: bool = False
    ) -> Outcome:
        failure = LocalInferenceUnavailable("the transfer failed") if transfer_fails else None
        with _offline(transfer=failure):
            code, body = self._connection_run("download", ref, *(["--repair"] if repair else []))
        return self._fold(code, body, lambda found: _run_fields(self, found["id"]))

    def connection_check(self, ref: str, *, damaged: bool = False) -> Outcome:
        with _integrity(damaged=damaged):
            code, body = self._connection_run("check-integrity", ref)
        return self._fold(
            code, body, lambda found: _run_fields(self, found["connection_id"], found)
        )

    def connection_test_endpoint(self, ref: str, *, endpoint: str = "answers") -> Outcome:
        with _endpoint(ANSWER if endpoint == "answers" else None):
            code, body = self._connection_run("test-endpoint", ref)
        return self._fold(code, body, lambda found: _answer(self, found))

    def inference_size(self, model_id: str, model_revision: str, *, hub: str) -> Outcome:
        with _hub(hub):
            code, body = _plain_cli("inference", "size", model_id, "--revision", model_revision)
        return self._fold(code, body, _size_fields)

    def inference_providers(self) -> Outcome:
        code, body = _plain_cli("inference", "providers")
        return self._fold(code, body, lambda found: ok(listing=found))

    def background_job_get(self, which: str) -> Outcome:
        code, body = self._run("background-job", "show", _job_id(self.world, which))
        return self._fold(code, body, lambda found: ok(job=self._scrub(found)))

    def background_job_list(self, states: list[str]) -> Outcome:
        flags = [arg for state in states for arg in ("--state", state)]
        code, body = self._run("background-job", "list", *flags)
        return self._fold(code, body, lambda found: _jobs(self, found))

    def background_job_artifact(self, which: str) -> Outcome:
        job = _job_id(self.world, which)
        out = self.scratch / "artifact.bin"
        code, body = self._run("background-job", "artifact", job, "--out", str(out))
        if code == 2 and body["error"]["code"] == "USAGE_ERROR":
            return _unavailable(self, body["error"]["message"])
        return self._fold(code, body, lambda _: _file(self, job, out.read_bytes()))


class McpVerbs:
    def connection_create(self, name: str, **fields: Any) -> Outcome:
        return _mcp(
            self,
            "create_inference_connection",
            lambda body: _answer(self, body),
            name=name,
            **fields,
        )

    def connection_get(self, ref: str) -> Outcome:
        return _mcp(
            self,
            "get_inference_connection",
            lambda body: _answer(self, body),
            connection=_ref(self.world, ref, by_name=True),
        )

    def connection_list(self) -> Outcome:
        return _mcp(self, "list_inference_connections", lambda body: _page(self, body))

    def connection_update(self, ref: str, **fields: Any) -> Outcome:
        return _mcp(
            self,
            "update_inference_connection",
            lambda body: _answer(self, body),
            connection=_ref(self.world, ref, by_name=True),
            **fields,
        )

    def connection_delete(self, ref: str, *, confirm: bool = True) -> Outcome:
        existing = _ref(self.world, ref, by_name=False)
        return _mcp(
            self,
            "delete_inference_connection",
            lambda body: _mcp_removed(self, body, existing),
            destructive=True,
            connection=_ref(self.world, ref, by_name=True),
            confirm=confirm,
        )

    def connection_download(
        self, ref: str, *, repair: bool = False, transfer_fails: bool = False
    ) -> Outcome:
        failure = LocalInferenceUnavailable("the transfer failed") if transfer_fails else None
        with _offline(transfer=failure):
            return _mcp(
                self,
                "download_connection_weights",
                lambda body: _run_fields(self, body["id"]),
                connection=_ref(self.world, ref, by_name=True),
                repair=repair,
            )

    def connection_check(self, ref: str, *, damaged: bool = False) -> Outcome:
        with _integrity(damaged=damaged):
            return _mcp(
                self,
                "check_connection_integrity",
                lambda body: _run_fields(self, body["connection_id"], body),
                connection=_ref(self.world, ref, by_name=True),
            )

    def connection_test_endpoint(self, ref: str, *, endpoint: str = "answers") -> Outcome:
        with _endpoint(ANSWER if endpoint == "answers" else None):
            return _mcp(
                self,
                "test_inference_connection",
                lambda body: _answer(self, body),
                connection=_ref(self.world, ref, by_name=True),
            )

    def inference_size(self, model_id: str, model_revision: str, *, hub: str) -> Outcome:
        with _hub(hub):
            return _mcp(
                self,
                "model_download_size",
                _size_fields,
                model_id=model_id,
                model_revision=model_revision,
            )

    def inference_providers(self) -> Outcome:
        return _mcp(self, "list_providers", lambda body: ok(listing=body))


def _create(name: str, **fields: Any) -> dict[str, Any]:
    return {"name": name, **fields}


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "connection-create-local",
        "empty",
        "connection_create",
        _create("det", **LOCAL),
        ALL,
        expected={"answered.name": "det", "answered.connection_type": "local"},
    ),
    Scenario("connection-create-http", "empty", "connection_create", _create("web", **REMOTE), ALL),
    Scenario(
        "connection-create-with-provider",
        "empty",
        "connection_create",
        _create("det", **LOCAL, provider_id="transformers", origin="custom"),
        ALL,
    ),
    Scenario(
        "connection-create-name-taken",
        "empty",
        "connection_create",
        _create("DET", **LOCAL),
        ALL,
        refusal="INFERENCE_CONNECTION_NAME_TAKEN",
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-create-local-without-a-device",
        "empty",
        "connection_create",
        _create("det", connection_type="local", model_id="some/model", model_revision="abc"),
        ALL,
        refusal="INFERENCE_CONNECTION_INVALID",
    ),
    Scenario(
        "connection-create-http-without-an-endpoint",
        "empty",
        "connection_create",
        _create("web", connection_type="http", model_id="remote/detector", model_revision="v1"),
        ALL,
        refusal="INFERENCE_CONNECTION_INVALID",
    ),
    Scenario(
        "connection-get",
        "empty",
        "connection_get",
        {"ref": "web"},
        ALL,
        prepare=_together(_made("det", **LOCAL), _made("web", **REMOTE)),
    ),
    Scenario(
        "connection-get-ready",
        "empty",
        "connection_get",
        {"ref": "det"},
        ALL,
        prepare=_ready("det", **LOCAL),
    ),
    Scenario(
        "connection-get-unknown",
        "empty",
        "connection_get",
        {"ref": MISSING_ID},
        ALL,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
        prepare=_made("det", **LOCAL),
    ),
    Scenario("connection-list-empty", "empty", "connection_list", {}, ALL),
    Scenario(
        "connection-list",
        "empty",
        "connection_list",
        {},
        ALL,
        prepare=_together(_ready("det", **LOCAL), _made("web", **REMOTE)),
    ),
    Scenario(
        "connection-update-rename",
        "empty",
        "connection_update",
        {"ref": "det", "name": "renamed"},
        ALL,
        prepare=_together(_made("det", **LOCAL), _made("web", **REMOTE)),
        expected={"answered.name": "renamed", "answered.id": "<connection-det>"},
    ),
    Scenario(
        "connection-update-the-pinned-model",
        "empty",
        "connection_update",
        {"ref": "det", "model_id": "other/model", "model_revision": "def456"},
        ALL,
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-update-the-device",
        "empty",
        "connection_update",
        {"ref": "web", "endpoint_url": "http://127.0.0.1:9/other"},
        ALL,
        prepare=_made("web", **REMOTE),
        expected={"answered.endpoint_url": "http://127.0.0.1:9/other"},
    ),
    Scenario(
        "connection-update-name-taken",
        "empty",
        "connection_update",
        {"ref": "det", "name": "web"},
        ALL,
        refusal="INFERENCE_CONNECTION_NAME_TAKEN",
        prepare=_together(_made("det", **LOCAL), _made("web", **REMOTE)),
    ),
    Scenario(
        "connection-update-the-model-of-a-ready-connection",
        "empty",
        "connection_update",
        {"ref": "det", "model_id": "other/model"},
        ALL,
        refusal="INFERENCE_CONNECTION_MODEL_FIXED",
        prepare=_ready("det", **LOCAL),
    ),
    Scenario(
        "connection-update-unknown",
        "empty",
        "connection_update",
        {"ref": MISSING_ID, "name": "renamed"},
        ALL,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-delete",
        "empty",
        "connection_delete",
        {"ref": "det"},
        ALL,
        prepare=_together(_made("det", **LOCAL), _made("web", **REMOTE)),
        expected={"stored.0.id": "<connection-web>"},
    ),
    Scenario(
        "connection-delete-unknown",
        "empty",
        "connection_delete",
        {"ref": MISSING_ID},
        ("sdk", "rest", "mcp"),
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-delete-unconfirmed-mcp",
        "empty",
        "connection_delete",
        {"ref": "det", "confirm": False},
        ("mcp",),
        refusal="CONFIRMATION_REQUIRED",
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-download",
        "empty",
        "connection_download",
        {"ref": "det"},
        NO_SDK,
        prepare=_together(_made("det", **LOCAL), _made("web", **REMOTE)),
    ),
    Scenario(
        "connection-download-a-ready-connection-again",
        "empty",
        "connection_download",
        {"ref": "det"},
        NO_SDK,
        prepare=_ready("det", **LOCAL),
    ),
    Scenario(
        "connection-download-repair-that-does-not-heal",
        "empty",
        "connection_download",
        {"ref": "det", "repair": True},
        NO_SDK,
        refusal="WEIGHTS_DAMAGED",
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-download-transfer-fails",
        "empty",
        "connection_download",
        {"ref": "det", "transfer_fails": True},
        NO_SDK,
        refusal="LOCAL_INFERENCE_UNAVAILABLE",
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-download-an-http-connection",
        "empty",
        "connection_download",
        {"ref": "web"},
        NO_SDK,
        refusal="INFERENCE_CONNECTION_NOT_DOWNLOADABLE",
        prepare=_made("web", **REMOTE),
    ),
    Scenario(
        "connection-download-unknown",
        "empty",
        "connection_download",
        {"ref": MISSING_ID},
        NO_SDK,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-check-integrity",
        "empty",
        "connection_check",
        {"ref": "det"},
        NO_SDK,
        prepare=_together(_ready("det", **LOCAL), _made("web", **REMOTE)),
    ),
    Scenario(
        "connection-check-integrity-finds-damage",
        "empty",
        "connection_check",
        {"ref": "det", "damaged": True},
        NO_SDK,
        refusal="WEIGHTS_DAMAGED",
        prepare=_ready("det", **LOCAL),
    ),
    Scenario(
        "connection-check-integrity-before-the-download",
        "empty",
        "connection_check",
        {"ref": "det"},
        NO_SDK,
        refusal="INFERENCE_CONNECTION_NOT_CHECKABLE",
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-check-integrity-of-an-http-connection",
        "empty",
        "connection_check",
        {"ref": "web"},
        NO_SDK,
        refusal="INFERENCE_CONNECTION_NOT_CHECKABLE",
        prepare=_made("web", **REMOTE),
    ),
    Scenario(
        "connection-check-integrity-unknown",
        "empty",
        "connection_check",
        {"ref": MISSING_ID},
        NO_SDK,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
        prepare=_ready("det", **LOCAL),
    ),
    Scenario(
        "connection-test-endpoint",
        "empty",
        "connection_test_endpoint",
        {"ref": "web"},
        NO_SDK,
        prepare=_together(_made("web", **REMOTE), _made("det", **LOCAL)),
    ),
    Scenario(
        "connection-test-endpoint-answers-again",
        "empty",
        "connection_test_endpoint",
        {"ref": "web"},
        NO_SDK,
        prepare=_together(_made("web", **REMOTE), _tested("web")),
    ),
    Scenario(
        "connection-test-endpoint-unreachable",
        "empty",
        "connection_test_endpoint",
        {"ref": "web", "endpoint": "down"},
        NO_SDK,
        refusal="INFERENCE_ENDPOINT_UNAVAILABLE",
        prepare=_made("web", **REMOTE),
    ),
    Scenario(
        "connection-test-endpoint-of-a-local-connection",
        "empty",
        "connection_test_endpoint",
        {"ref": "det"},
        NO_SDK,
        refusal="INFERENCE_CONNECTION_NOT_TESTABLE",
        prepare=_made("det", **LOCAL),
    ),
    Scenario(
        "connection-test-endpoint-unknown",
        "empty",
        "connection_test_endpoint",
        {"ref": MISSING_ID},
        NO_SDK,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
        prepare=_made("web", **REMOTE),
    ),
    Scenario(
        "inference-size",
        "empty",
        "inference_size",
        {"model_id": "acme/detector", "model_revision": "r1", "hub": "sized"},
        NO_SDK,
    ),
    Scenario(
        "inference-size-without-safetensors",
        "empty",
        "inference_size",
        {"model_id": "acme/pickled", "model_revision": "r1", "hub": "pickled"},
        NO_SDK,
        refusal="INFERENCE_SECURITY_RESTRICTED",
    ),
    Scenario("inference-providers", "empty", "inference_providers", {}, NO_SDK),
    Scenario(
        "background-job-get",
        "empty",
        "background_job_get",
        {"which": "done"},
        BACKGROUND,
        prepare=_background,
    ),
    Scenario(
        "background-job-get-a-failed-run",
        "empty",
        "background_job_get",
        {"which": "failed"},
        BACKGROUND,
        prepare=_background,
    ),
    Scenario(
        "background-job-get-a-queued-run",
        "empty",
        "background_job_get",
        {"which": "queued"},
        BACKGROUND,
        prepare=_background,
    ),
    Scenario(
        "background-job-get-unknown",
        "empty",
        "background_job_get",
        {"which": "unknown"},
        BACKGROUND,
        refusal="BACKGROUND_JOB_NOT_FOUND",
        prepare=_background,
    ),
    Scenario(
        "background-job-list",
        "empty",
        "background_job_list",
        {"states": []},
        BACKGROUND,
        prepare=_background,
    ),
    Scenario(
        "background-job-list-by-state",
        "empty",
        "background_job_list",
        {"states": ["failed", "queued"]},
        BACKGROUND,
        prepare=_background,
    ),
    Scenario(
        "background-job-list-empty", "empty", "background_job_list", {"states": []}, BACKGROUND
    ),
    Scenario(
        "background-job-artifact",
        "empty",
        "background_job_artifact",
        {"which": "done"},
        BACKGROUND,
        prepare=_background,
    ),
    Scenario(
        "background-job-artifact-before-it-succeeded",
        "empty",
        "background_job_artifact",
        {"which": "queued"},
        BACKGROUND,
        refusal="ARTIFACT_UNAVAILABLE",
        prepare=_background,
    ),
    Scenario(
        "background-job-artifact-none-produced",
        "empty",
        "background_job_artifact",
        {"which": "bare"},
        BACKGROUND,
        refusal="ARTIFACT_UNAVAILABLE",
        prepare=_background,
    ),
    Scenario(
        "background-job-artifact-gone",
        "empty",
        "background_job_artifact",
        {"which": "gone"},
        BACKGROUND,
        refusal="ARTIFACT_UNAVAILABLE",
        prepare=_background,
    ),
    Scenario(
        "background-job-artifact-unknown",
        "empty",
        "background_job_artifact",
        {"which": "unknown"},
        BACKGROUND,
        refusal="BACKGROUND_JOB_NOT_FOUND",
        prepare=_background,
    ),
)
