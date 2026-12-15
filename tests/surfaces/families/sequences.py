"""Behavioral parity scenarios for sequence auto-labeling (#1765, #1766, #1767).

Every scenario starts on the clip world of ``tests/fixtures/tracks.py`` with a set-up
connection, and seeds the object from the spare box at position 3 of ``job-b``. The
session is ``tests.inference.test_propagation``'s deterministic one, so each surface
proposes the same boxes. REST queues the run and its inline dispatcher runs it; the CLI
and MCP run it inline and record it. Each verb answers with the run document, or the
review or acceptance, beside the clip's tracks and annotations read back through the
kernel, so a write that reached the store on one surface only changes the outcome.

The SDK row is ``SequenceLabeling``, outside the governed services, so no scenario runs
on the SDK surface.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Final
from unittest import mock

from tests.inference.test_propagation import Pool
from tests.surfaces._scenario import Scenario
from tests.surfaces._surfaces import Outcome, Surface, plain
from tests.surfaces._world import World
from tests.surfaces.families.tracks import _detector, _done, _failed, _id, _is_refusal

import visionset.inference.propagation as propagation_module
from visionset.inference import SequenceLabeling, keyframe_propose_request, record_sequence_run
from visionset.kernel.domain import SEQUENCE_PROPOSAL_JOB_TYPE, BackgroundJobSpec, ConnectionType
from visionset.kernel.services import InferenceConnectionService, WorkspaceService
from visionset.wire import sequence as wire_sequence

REST_CLI_MCP: Final = ("rest", "cli", "mcp")
REST_CLI: Final = ("rest", "cli")
JOB: Final = "job-b"
SEED: Final = ("occ-3", "spare-3")


@contextmanager
def _sessions() -> Iterator[None]:
    with mock.patch.object(propagation_module, "resident", Pool):
        yield


def _request(world: World) -> Any:
    with WorkspaceService.open(world.root) as workspace:
        return keyframe_propose_request(
            workspace,
            job_id=world.named[JOB],
            connection_id=world.named["connection"],
            source_id=world.named["source"],
            start=3,
            end=5,
            seeds=[(world.named[SEED[0]], world.named[SEED[1]])],
            direction="forward",
        )


def _proposed(world: World) -> None:
    """A finished propose run over positions 3 to 5 of job-b: nothing stored yet."""
    _detector(world)
    request = _request(world)
    with WorkspaceService.open(world.root) as workspace:
        run = record_sequence_run(workspace, request, pool=Pool())  # type: ignore[arg-type]
    world.named["run"] = run.id


def _unasked(world: World) -> None:
    """Beside the set-up connection, an ``http`` one whose endpoint was never asked."""
    _detector(world)
    with WorkspaceService.open(world.root) as workspace:
        world.named["unasked"] = (
            InferenceConnectionService(workspace)
            .create(
                "unasked",
                connection_type=ConnectionType.HTTP,
                model_id="acme/video",
                model_revision="r1",
                endpoint_url="http://localhost:9",
            )
            .id
        )


def _queued(world: World) -> None:
    """A propose run queued on job-b that nothing will claim."""
    _detector(world)
    request = _request(world)
    with WorkspaceService.open(world.root) as workspace:
        row = workspace.job_queue.enqueue(
            BackgroundJobSpec(
                type=SEQUENCE_PROPOSAL_JOB_TYPE,
                payload=request.model_dump(mode="json"),
                idempotent=True,
            )
        )
    world.named["run"] = row.id


def _stale(world: World) -> None:
    """The run is read, then the connection it was made with is deleted."""
    _proposed(world)
    with WorkspaceService.open(world.root) as workspace:
        InferenceConnectionService(workspace).delete(world.named["connection"])


def _held(surface: Surface, run: str) -> dict[str, Any]:
    world = surface.world
    with WorkspaceService.open(world.root) as workspace:
        found = SequenceLabeling(workspace).run(world.named[JOB], world.named[run])
    document = plain(wire_sequence.run(found))
    held: dict[str, Any] = document["proposals"]
    return held


def _selection(surface: Surface, run: str, edit: str | None) -> dict[str, Any]:
    held = _held(surface, run)
    if edit == "confidence":
        held["proposals"][0]["confidence"] = 0.99
    return held


def _rejected(surface: Surface, run: str, rejected: list[int]) -> list[str]:
    proposals = _held(surface, run)["proposals"]
    return [proposals[index]["id"] for index in rejected]


def _run_named(surface: Surface, shape_key: str) -> Any:
    def shape(document: dict[str, Any]) -> Outcome:
        surface.names[document["id"]] = "<run>"
        return _done(surface, **{shape_key: document})

    return shape


class SdkVerbs:
    """None: ``SequenceLabeling`` is outside the governed SDK services."""


class RestVerbs:
    def _rest(self, response: Any, expected: int, shape: Any) -> Outcome:
        answer = self._answer(response, expected)
        if _is_refusal(answer):
            return _failed(self, answer)
        return shape(answer)

    def sequence_propose(
        self,
        job: str,
        connection: str,
        start: int,
        end: int,
        seeds: list[list[str]],
        direction: str,
    ) -> Outcome:
        body = {
            "connection_id": _id(self, connection),
            "source_id": _id(self, "source"),
            "start": start,
            "end": end,
            "seeds": [
                {"occurrence_id": _id(self, occurrence), "annotation_id": _id(self, annotation)}
                for occurrence, annotation in seeds
            ],
            "direction": direction,
        }
        with _sessions():
            answer = self._answer(
                self.client.post(f"/jobs/{_id(self, job)}/sequence-proposals", json=body), 202
            )
        if _is_refusal(answer):
            return _failed(self, answer)
        read = self.client.get(f"/jobs/{_id(self, job)}/sequence-proposals/{answer['id']}")
        return self._rest(read, 200, _run_named(self, "run"))

    def sequence_run(self, job: str, run: str) -> Outcome:
        response = self.client.get(f"/jobs/{_id(self, job)}/sequence-proposals/{_id(self, run)}")
        return self._rest(response, 200, lambda doc: _done(self, run=doc))

    def sequence_cancel(self, job: str, run: str) -> Outcome:
        cancelled = self._answer(self.client.post(f"/background-jobs/{_id(self, run)}/cancel"), 200)
        if _is_refusal(cancelled):
            return _failed(self, cancelled)
        return self.sequence_run(job, run)

    def sequence_review(self, job: str, run: str, rejected: list[int]) -> Outcome:
        held = _held(self, run)
        response = self.client.post(
            f"/jobs/{_id(self, job)}/sequence-proposals/review",
            json={
                "origin": held["origin"],
                "proposals": held["proposals"],
                "rejected": _rejected(self, run, rejected),
            },
        )
        return self._rest(response, 200, lambda doc: _done(self, review=doc))

    def sequence_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        held = _selection(self, run, edit)
        response = self.client.post(
            f"/jobs/{_id(self, job)}/sequence-proposals/accept",
            json={"origin": held["origin"], "proposals": held["proposals"]},
        )
        return self._rest(response, 200, lambda doc: _done(self, accepted=doc))


class CliVerbs:
    def _sequence(self, argv: tuple[str, ...], shape: Any) -> Outcome:
        code, body = self._run(*argv)
        if code != 0:
            return _failed(self, self._fold(code, body, shape))
        return shape(body)

    def _document(self, held: dict[str, Any]) -> str:
        target = self.scratch / "sequence-run.json"
        target.write_text(json.dumps(held), encoding="utf-8")
        return str(target)

    def sequence_propose(
        self,
        job: str,
        connection: str,
        start: int,
        end: int,
        seeds: list[list[str]],
        direction: str,
    ) -> Outcome:
        argv = (
            *("sequence", "propose", _id(self, job), "--connection", _id(self, connection)),
            *("--source", _id(self, "source"), "--start", str(start), "--end", str(end)),
            *(
                arg
                for occurrence, annotation in seeds
                for arg in ("--seed", f"{_id(self, occurrence)}:{_id(self, annotation)}")
            ),
            *("--direction", direction),
        )
        with _sessions():
            return self._sequence(argv, _run_named(self, "run"))

    def sequence_run(self, job: str, run: str) -> Outcome:
        argv = ("sequence", "show", _id(self, job), _id(self, run))
        return self._sequence(argv, lambda doc: _done(self, run=doc))

    def sequence_cancel(self, job: str, run: str) -> Outcome:
        argv = ("sequence", "cancel", _id(self, job), _id(self, run))
        return self._sequence(argv, lambda doc: _done(self, run=doc))

    def sequence_review(self, job: str, run: str, rejected: list[int]) -> Outcome:
        flags = [arg for one in _rejected(self, run, rejected) for arg in ("--rejected", one)]
        document = self._document(_held(self, run))
        argv = ("sequence", "review", _id(self, job), document, *flags)
        return self._sequence(argv, lambda doc: _done(self, review=doc))

    def sequence_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        document = self._document(_selection(self, run, edit))
        argv = ("sequence", "accept", _id(self, job), document)
        return self._sequence(argv, lambda doc: _done(self, accepted=doc))


class McpVerbs:
    def _sequence(self, tool: str, shape: Any, **arguments: Any) -> Outcome:
        result = self._fold(tool, lambda doc: doc, **arguments)
        if _is_refusal(result):
            return _failed(self, result)
        return shape(result)

    def sequence_propose(
        self,
        job: str,
        connection: str,
        start: int,
        end: int,
        seeds: list[list[str]],
        direction: str,
    ) -> Outcome:
        with _sessions():
            return self._sequence(
                "propose_sequence",
                _run_named(self, "run"),
                job_id=_id(self, job),
                connection=_id(self, connection),
                source_id=_id(self, "source"),
                start=start,
                end=end,
                seeds=[
                    {"occurrence_id": _id(self, occurrence), "annotation_id": _id(self, annotation)}
                    for occurrence, annotation in seeds
                ],
                direction=direction,
            )

    def sequence_run(self, job: str, run: str) -> Outcome:
        return self._sequence(
            "get_sequence_run",
            lambda doc: _done(self, run=doc),
            job_id=_id(self, job),
            run_id=_id(self, run),
        )

    def sequence_review(self, job: str, run: str, rejected: list[int]) -> Outcome:
        held = _held(self, run)
        return self._sequence(
            "review_sequence_proposals",
            lambda doc: _done(self, review=doc),
            job_id=_id(self, job),
            origin=held["origin"],
            proposals=held["proposals"],
            rejected=_rejected(self, run, rejected),
        )

    def sequence_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        held = _selection(self, run, edit)
        return self._sequence(
            "accept_sequence_proposals",
            lambda doc: _done(self, accepted=doc),
            job_id=_id(self, job),
            origin=held["origin"],
            proposals=held["proposals"],
        )


def _scenario(
    name: str,
    verb: str,
    arguments: dict[str, Any],
    *,
    prepare: Any = _detector,
    refusal: str | None = None,
    surfaces: tuple[str, ...] = REST_CLI_MCP,
    expected: dict[str, Any] | None = None,
) -> Scenario:
    return Scenario(
        f"sequences-{name}",
        "empty",
        verb,
        arguments,
        surfaces,
        refusal=refusal,
        expected=expected or {},
        prepare=prepare,
    )


def _propose(**overrides: Any) -> dict[str, Any]:
    return {
        "job": JOB,
        "connection": "connection",
        "start": 3,
        "end": 5,
        "seeds": [list(SEED)],
        "direction": "forward",
        **overrides,
    }


SCENARIOS: tuple[Scenario, ...] = (
    _scenario(
        "propose",
        "sequence_propose",
        _propose(),
        expected={
            "run.state": "succeeded",
            "run.outcome": "completed",
            "run.done": 3,
            "run.proposals.proposals.0.position": 4,
            "run.proposals.proposals.1.position": 5,
        },
    ),
    _scenario(
        "propose-backward-reaches-nothing",
        "sequence_propose",
        _propose(direction="backward"),
        expected={"run.outcome": "completed", "run.proposals.proposals": []},
    ),
    _scenario(
        "propose-reversed-range",
        "sequence_propose",
        _propose(start=5, end=3),
        refusal="INVALID_SEQUENCE_RANGE",
    ),
    _scenario(
        "propose-no-seed",
        "sequence_propose",
        _propose(seeds=[]),
        refusal="INVALID_SEQUENCE_REQUEST",
    ),
    _scenario(
        "propose-seed-outside-the-job",
        "sequence_propose",
        _propose(seeds=[["occ-2", "spare-2"]], start=2),
        refusal="ASSET_NOT_IN_JOB",
    ),
    _scenario(
        "propose-unknown-connection",
        "sequence_propose",
        _propose(connection="unknown"),
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
    ),
    _scenario(
        "propose-connection-not-set-up",
        "sequence_propose",
        _propose(connection="unasked"),
        prepare=_unasked,
        refusal="INFERENCE_CONNECTION_NOT_SET_UP",
    ),
    _scenario(
        "propose-no-seed-connection-not-set-up",
        "sequence_propose",
        _propose(connection="unasked", seeds=[]),
        prepare=_unasked,
        refusal="INFERENCE_CONNECTION_NOT_SET_UP",
    ),
    _scenario(
        "run",
        "sequence_run",
        {"job": JOB, "run": "run"},
        prepare=_proposed,
        expected={"run.state": "succeeded", "run.unanswered": 0},
    ),
    _scenario(
        "run-of-another-job",
        "sequence_run",
        {"job": "job-a", "run": "run"},
        prepare=_proposed,
        refusal="BACKGROUND_JOB_NOT_FOUND",
    ),
    _scenario(
        "run-unknown",
        "sequence_run",
        {"job": JOB, "run": "unknown"},
        prepare=_proposed,
        refusal="BACKGROUND_JOB_NOT_FOUND",
    ),
    _scenario(
        "cancel-queued",
        "sequence_cancel",
        {"job": JOB, "run": "run"},
        prepare=_queued,
        surfaces=REST_CLI,
        expected={"run.state": "cancelled", "run.proposals": None},
    ),
    _scenario(
        "cancel-settled-is-unchanged",
        "sequence_cancel",
        {"job": JOB, "run": "run"},
        prepare=_proposed,
        surfaces=REST_CLI,
        expected={"run.state": "succeeded", "run.outcome": "completed"},
    ),
    _scenario(
        "cancel-unknown",
        "sequence_cancel",
        {"job": JOB, "run": "unknown"},
        prepare=_proposed,
        surfaces=REST_CLI,
        refusal="BACKGROUND_JOB_NOT_FOUND",
    ),
    _scenario(
        "review",
        "sequence_review",
        {"job": JOB, "run": "run", "rejected": [1]},
        prepare=_proposed,
        expected={"review.proposals.0.status": "pending", "review.proposals.1.status": "rejected"},
    ),
    _scenario(
        "review-stale",
        "sequence_review",
        {"job": JOB, "run": "run", "rejected": []},
        prepare=_stale,
        expected={"review.proposals.0.status": "stale"},
    ),
    _scenario(
        "accept",
        "sequence_accept",
        {"job": JOB, "run": "run", "edit": None},
        prepare=_proposed,
        expected={"accepted.already_accepted": 0},
    ),
    _scenario(
        "accept-edited",
        "sequence_accept",
        {"job": JOB, "run": "run", "edit": "confidence"},
        prepare=_proposed,
        refusal="PROPOSAL_MISMATCH",
    ),
    _scenario(
        "accept-other-job",
        "sequence_accept",
        {"job": "job-a", "run": "run", "edit": None},
        prepare=_proposed,
        refusal="PROPOSAL_MISMATCH",
    ),
    _scenario(
        "accept-stale",
        "sequence_accept",
        {"job": JOB, "run": "run", "edit": None},
        prepare=_stale,
        refusal="PROPOSAL_STALE",
    ),
)
