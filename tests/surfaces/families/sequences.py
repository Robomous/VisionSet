"""Behavioral parity scenarios for sequence auto-labeling (#1765, #1766, #1767, #1763).

Every scenario starts on the clip world of ``tests/fixtures/tracks.py`` with a set-up
connection, and seeds the object from the spare box at position 3 of ``job-b``. The
session is ``tests.inference.test_propagation``'s deterministic one, so each surface
proposes the same boxes. REST queues the run and its inline dispatcher runs it; the CLI
and MCP run it inline and record it. Each verb answers with the run document, or the
review or acceptance, beside the clip's tracks and annotations read back through the
kernel, so a write that reached the store on one surface only changes the outcome. A
propose also answers every run recorded for the job, so a refusal that left a row on one
surface, or a failure settled differently, changes it too.

The SDK row is ``SequenceLabeling``, outside the governed services: it proposes through
``record_sequence_run``, which records the run as the CLI and MCP do and runs
``SequenceLabeling.check`` and ``propose``, and calls the other methods directly.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Final
from unittest import mock
from uuid import UUID

from tests.inference.test_propagation import Pool
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import Outcome, Surface, plain, refused
from tests.surfaces._world import World
from tests.surfaces.families.tracks import _detector, _done, _failed, _id, _is_refusal

import visionset.inference.propagation as propagation_module
from visionset.inference import (
    SequenceLabeling,
    keyframe_propose_request,
    keyframe_refresh_request,
    record_refresh_run,
    record_sequence_run,
)
from visionset.kernel.domain import (
    SEQUENCE_PROPOSAL_JOB_TYPE,
    SEQUENCE_REFRESH_JOB_TYPE,
    Annotation,
    BackgroundJobSpec,
    BboxGeometry,
    ConnectionType,
    PropagationOrigin,
    PropagationProposal,
)
from visionset.kernel.services import (
    AnnotationService,
    InferenceConnectionService,
    WorkspaceService,
)
from visionset.wire import sequence as wire_sequence

SDK_REST_CLI: Final = ("sdk", "rest", "cli")
JOB: Final = "job-b"
SEED: Final = ("occ-3", "spare-3")


@contextmanager
def _sessions(session: bool = True) -> Iterator[None]:
    """The deterministic session, or with ``session`` false the stub model, which has none."""
    if not session:
        yield
        return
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


def _seed_deleted(world: World) -> None:
    """The run is read, then the seed annotation it was made from is deleted."""
    _proposed(world)
    with WorkspaceService.open(world.root) as workspace:
        AnnotationService(workspace).delete(world.named[JOB], [world.named[SEED[1]]])


def _seed_moved(world: World) -> None:
    """The run is read, then the person moves the seed box it was made from."""
    _proposed(world)
    with WorkspaceService.open(world.root) as workspace:
        annotations = AnnotationService(workspace)
        (seed,) = [
            one
            for one in annotations.for_asset(world.named[JOB], world.assets[3])
            if one.id == world.named[SEED[1]]
        ]
        moved = seed.geometry.model_copy(update={"x": seed.geometry.x + 1.0})  # type: ignore[union-attr]
        annotations.update(world.named[JOB], [seed.model_copy(update={"geometry": moved})])


def _keyframe_added(world: World) -> None:
    """The run is read, then the person confirms the object at position 5 as a keyframe."""
    _proposed(world)
    with WorkspaceService.open(world.root) as workspace:
        (added,) = AnnotationService(workspace).add(
            world.named[JOB],
            [
                Annotation(
                    asset_id=world.assets[5],
                    label_class="car",
                    schema_version=1,
                    geometry=BboxGeometry(x=1.0, y=1.0, width=5.0, height=5.0),
                    provenance="human",
                )
            ],
        )
    world.named["added-5"] = added.id


def _recorded(surface: Surface, outcome: Outcome) -> Outcome:
    """``outcome`` beside every propose and refresh run recorded for the job, oldest first."""
    world = surface.world
    with WorkspaceService.open(world.root) as workspace:
        rows = workspace.job_queue.list(
            types=[SEQUENCE_PROPOSAL_JOB_TYPE, SEQUENCE_REFRESH_JOB_TYPE]
        )
        labeling = SequenceLabeling(workspace)
        runs = [
            labeling.run(world.named[JOB], row.id)
            for row in reversed(rows)
            if row.payload.get("job_id") == str(world.named[JOB])
        ]
    for k, run in enumerate(runs):
        if str(run.id) not in surface.names:
            taken = "<run>" in surface.names.values()
            surface.names[str(run.id)] = f"<run-{k}>" if taken else "<run>"
    return {**outcome, "runs": surface._scrub([plain(wire_sequence.run(r)) for r in runs])}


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


def _typed(
    surface: Surface, run: str, edit: str | None
) -> tuple[PropagationOrigin, list[PropagationProposal]]:
    world = surface.world
    with WorkspaceService.open(world.root) as workspace:
        found = SequenceLabeling(workspace).run(world.named[JOB], world.named[run])
    assert found.result is not None
    held = found.result.proposals
    proposals = list(held.proposals)
    if edit == "confidence":
        proposals[0] = proposals[0].model_copy(update={"confidence": 0.99})
    return held.origin, proposals


def _rejected(surface: Surface, run: str, rejected: list[int]) -> list[str]:
    proposals = _held(surface, run)["proposals"]
    return [proposals[index]["id"] for index in rejected]


def _run_named(surface: Surface, shape_key: str) -> Any:
    def shape(document: dict[str, Any]) -> Outcome:
        surface.names[document["id"]] = "<run>"
        return _done(surface, **{shape_key: document})

    return shape


def _seed_ids(surface: Surface, seeds: list[list[str]]) -> list[tuple[UUID, UUID]]:
    return [
        (UUID(_id(surface, occurrence)), UUID(_id(surface, annotation)))
        for occurrence, annotation in seeds
    ]


def _refresh_named(surface: Surface) -> Any:
    def shape(document: dict[str, Any]) -> Outcome:
        surface.names[document["id"]] = "<refresh>"
        return _done(surface, run=document)

    return shape


class SdkVerbs:
    def _sequence(self, act: Callable[[WorkspaceService], Any], shape: Any) -> Outcome:
        answer = self._try(lambda workspace: {"document": plain(act(workspace))})
        if _is_refusal(answer):
            return _failed(self, answer)
        return shape(answer["document"])

    def sequence_propose(
        self,
        job: str,
        connection: str,
        start: int,
        end: int,
        seeds: list[list[str]],
        direction: str,
        runtime: str | None = None,
        session: bool = True,
    ) -> Outcome:
        def act(workspace: WorkspaceService) -> Any:
            with _sessions(session):
                request = keyframe_propose_request(
                    workspace,
                    job_id=UUID(_id(self, job)),
                    connection_id=UUID(_id(self, connection)),
                    source_id=UUID(_id(self, "source")),
                    start=start,
                    end=end,
                    seeds=[
                        (UUID(_id(self, occurrence)), UUID(_id(self, annotation)))
                        for occurrence, annotation in seeds
                    ],
                    direction=direction,
                    runtime=runtime,
                )
                return wire_sequence.run(record_sequence_run(workspace, request))

        return _recorded(self, self._sequence(act, _run_named(self, "run")))

    def sequence_run(self, job: str, run: str) -> Outcome:
        return self._sequence(
            lambda workspace: wire_sequence.run(
                SequenceLabeling(workspace).run(UUID(_id(self, job)), UUID(_id(self, run)))
            ),
            lambda doc: _done(self, run=doc),
        )

    def sequence_cancel(self, job: str, run: str) -> Outcome:
        return self._sequence(
            lambda workspace: wire_sequence.run(
                SequenceLabeling(workspace).cancel(UUID(_id(self, job)), UUID(_id(self, run)))
            ),
            lambda doc: _done(self, run=doc),
        )

    def sequence_review(self, job: str, run: str, rejected: list[int]) -> Outcome:
        origin, proposals = _typed(self, run, None)
        return self._sequence(
            lambda workspace: wire_sequence.review(
                SequenceLabeling(workspace).review(
                    {
                        "job_id": UUID(_id(self, job)),
                        "origin": origin,
                        "proposals": proposals,
                        "rejected": _rejected(self, run, rejected),
                    }
                )
            ),
            lambda doc: _done(self, review=doc),
        )

    def sequence_refresh(
        self, job: str, run: str, seeds: list[list[str]], edit: str | None = None
    ) -> Outcome:
        origin, proposals = _typed(self, run, edit)

        def act(workspace: WorkspaceService) -> Any:
            with _sessions():
                request = keyframe_refresh_request(
                    workspace,
                    job_id=UUID(_id(self, job)),
                    origin=origin,
                    proposals=proposals,
                    seeds=_seed_ids(self, seeds),
                )
                return wire_sequence.run(record_refresh_run(workspace, request))

        return _recorded(self, self._sequence(act, _refresh_named(self)))

    def sequence_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        origin, proposals = _typed(self, run, edit)
        return self._sequence(
            lambda workspace: wire_sequence.acceptance(
                SequenceLabeling(workspace).accept(
                    {"job_id": UUID(_id(self, job)), "origin": origin, "proposals": proposals}
                )
            ),
            lambda doc: _done(self, accepted=doc),
        )


class RestVerbs:
    def _rest(self, response: Any, expected: int, shape: Any) -> Outcome:
        return self._fold_rest(self._answer(response, expected), shape)

    def _fold_rest(self, answer: Any, shape: Any) -> Outcome:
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
        runtime: str | None = None,
        session: bool = True,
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
            "runtime": runtime,
        }
        with _sessions(session):
            answer = self._answer(
                self.client.post(f"/jobs/{_id(self, job)}/sequence-proposals", json=body), 202
            )
        if _is_refusal(answer):
            return _recorded(self, _failed(self, answer))
        read = self._answer(
            self.client.get(f"/jobs/{_id(self, job)}/sequence-proposals/{answer['id']}"), 200
        )
        if not _is_refusal(read) and read["state"] == "failed":
            # A queued run fails on its row; the inline surfaces refuse the call with its code.
            return _recorded(self, _failed(self, refused(read["error_code"], None)))
        return _recorded(self, self._fold_rest(read, _run_named(self, "run")))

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

    def sequence_refresh(
        self, job: str, run: str, seeds: list[list[str]], edit: str | None = None
    ) -> Outcome:
        held = _selection(self, run, edit)
        body = {
            "origin": held["origin"],
            "proposals": held["proposals"],
            "seeds": [
                {"occurrence_id": str(occurrence), "annotation_id": str(annotation)}
                for occurrence, annotation in _seed_ids(self, seeds)
            ],
        }
        with _sessions():
            answer = self._answer(
                self.client.post(f"/jobs/{_id(self, job)}/sequence-proposals/refresh", json=body),
                202,
            )
        if _is_refusal(answer):
            return _recorded(self, _failed(self, answer))
        read = self._answer(
            self.client.get(f"/jobs/{_id(self, job)}/sequence-proposals/{answer['id']}"), 200
        )
        if not _is_refusal(read) and read["state"] == "failed":
            return _recorded(self, _failed(self, refused(read["error_code"], None)))
        return _recorded(self, self._fold_rest(read, _refresh_named(self)))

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
        runtime: str | None = None,
        session: bool = True,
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
            *(() if runtime is None else ("--runtime", runtime)),
        )
        with _sessions(session):
            return _recorded(self, self._sequence(argv, _run_named(self, "run")))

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

    def sequence_refresh(
        self, job: str, run: str, seeds: list[list[str]], edit: str | None = None
    ) -> Outcome:
        document = self._document(_selection(self, run, edit))
        flags = [
            arg
            for occurrence, annotation in _seed_ids(self, seeds)
            for arg in ("--seed", f"{occurrence}:{annotation}")
        ]
        argv = ("sequence", "refresh", _id(self, job), document, *flags)
        with _sessions():
            return _recorded(self, self._sequence(argv, _refresh_named(self)))

    def sequence_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        document = self._document(_selection(self, run, edit))
        argv = ("sequence", "accept", _id(self, job), document)
        return self._sequence(argv, lambda doc: _done(self, accepted=doc))


def _without_job_start(document: dict[str, Any]) -> dict[str, Any]:
    # ``job_started`` is MCP's alone (autostart on write); the other surfaces do not answer it.
    return {key: value for key, value in document.items() if key != "job_started"}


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
        runtime: str | None = None,
        session: bool = True,
    ) -> Outcome:
        with _sessions(session):
            outcome = self._sequence(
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
                runtime=runtime,
            )
        return _recorded(self, outcome)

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

    def sequence_refresh(
        self, job: str, run: str, seeds: list[list[str]], edit: str | None = None
    ) -> Outcome:
        held = _selection(self, run, edit)
        with _sessions():
            outcome = self._sequence(
                "refresh_sequence_proposals",
                _refresh_named(self),
                job_id=_id(self, job),
                origin=held["origin"],
                proposals=held["proposals"],
                seeds=[
                    {"occurrence_id": str(occurrence), "annotation_id": str(annotation)}
                    for occurrence, annotation in _seed_ids(self, seeds)
                ],
            )
        return _recorded(self, outcome)

    def sequence_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        held = _selection(self, run, edit)
        return self._sequence(
            "accept_sequence_proposals",
            lambda doc: _done(self, accepted=_without_job_start(doc)),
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
    surfaces: tuple[str, ...] = ALL,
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
        "propose-another-runtime-is-stale",
        "sequence_propose",
        _propose(runtime="another-driver"),
        refusal="PROPOSAL_STALE",
    ),
    _scenario(
        "propose-session-unsupported",
        "sequence_propose",
        _propose(session=False),
        refusal="SEQUENCE_SESSION_UNSUPPORTED",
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
        surfaces=SDK_REST_CLI,
        expected={"run.state": "cancelled", "run.proposals": None},
    ),
    _scenario(
        "cancel-settled-is-unchanged",
        "sequence_cancel",
        {"job": JOB, "run": "run"},
        prepare=_proposed,
        surfaces=SDK_REST_CLI,
        expected={"run.state": "succeeded", "run.outcome": "completed"},
    ),
    _scenario(
        "cancel-unknown",
        "sequence_cancel",
        {"job": JOB, "run": "unknown"},
        prepare=_proposed,
        surfaces=SDK_REST_CLI,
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
        expected={
            "review.proposals.0.status": "stale",
            "review.proposals.0.reasons": ["model_changed"],
        },
    ),
    _scenario(
        "review-seed-deleted",
        "sequence_review",
        {"job": JOB, "run": "run", "rejected": []},
        prepare=_seed_deleted,
        expected={
            "review.proposals.0.status": "stale",
            "review.proposals.1.reasons": ["seed_deleted"],
        },
    ),
    _scenario(
        "refresh-edited-seed",
        "sequence_refresh",
        {"job": JOB, "run": "run", "seeds": [list(SEED)]},
        prepare=_seed_moved,
        expected={
            "run.state": "succeeded",
            "run.proposals.proposals.0.position": 4,
            "run.refresh.affected": ["<occ-4>", "<occ-5>"],
            "run.refresh.carried": [],
        },
    ),
    _scenario(
        "refresh-added-keyframe-runs-no-model",
        "sequence_refresh",
        {"job": JOB, "run": "run", "seeds": [list(SEED), ["occ-5", "added-5"]]},
        prepare=_keyframe_added,
        expected={
            "run.state": "succeeded",
            "run.proposals.frames_run": 0,
            "run.proposals.proposals.0.position": 4,
            "run.refresh.affected": ["<occ-5>"],
        },
    ),
    _scenario(
        "refresh-no-seed",
        "sequence_refresh",
        {"job": JOB, "run": "run", "seeds": []},
        prepare=_seed_moved,
        refusal="INVALID_SEQUENCE_REQUEST",
    ),
    _scenario(
        "refresh-edited-proposal",
        "sequence_refresh",
        {"job": JOB, "run": "run", "seeds": [list(SEED)], "edit": "confidence"},
        prepare=_seed_moved,
        refusal="PROPOSAL_MISMATCH",
    ),
    _scenario(
        "refresh-seed-outside-the-job",
        "sequence_refresh",
        {"job": JOB, "run": "run", "seeds": [["occ-2", "van-2"]]},
        prepare=_seed_moved,
        refusal="ASSET_NOT_IN_JOB",
    ),
    _scenario(
        "refresh-connection-gone",
        "sequence_refresh",
        {"job": JOB, "run": "run", "seeds": [list(SEED)]},
        prepare=_stale,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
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
    _scenario(
        "accept-seed-deleted",
        "sequence_accept",
        {"job": JOB, "run": "run", "edit": None},
        prepare=_seed_deleted,
        refusal="ANNOTATION_NOT_FOUND",
    ),
)
