"""Behavioral parity scenarios for the `tracks` operation family (#1627).

Every scenario starts on the clip world of ``tests/fixtures/tracks.py``: one six-frame clip
cut into two jobs (positions 0-2 in ``job-a``, 3-5 in ``job-b``) and a ``track`` observing
positions 0 and 1. Each verb answers with the track document the surface returned and, beside
it, the clip's tracks and annotations read back through the kernel, so a write that reached
the store differently on one surface (a dropped observation, a class left unrewritten, a
track left behind by a refused start) changes the outcome.
"""

from __future__ import annotations

import json
from typing import Any, Final
from uuid import UUID, uuid4

from tests.fixtures.tracks import _box, _import_clip, track_world
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import Outcome, Surface, ok, plain
from tests.surfaces._world import World

from visionset import wire
from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION, record_tracking_run
from visionset.kernel.domain import AssetProgress, SequenceRange
from visionset.kernel.services import (
    AnnotationService,
    InferenceConnectionService,
    JobService,
    SourceService,
    TrackService,
    WorkspaceService,
)

REST_CLI_MCP: Final = ("rest", "cli", "mcp")
FRAME_JOB: Final = {0: "job-a", 1: "job-a", 2: "job-a", 3: "job-b", 4: "job-b", 5: "job-b"}


def _clip(world: World) -> None:
    clip = track_world(world.root, world.root.parent)
    world.project_id = UUID(clip.project_id)
    world.batch_id = UUID(clip.batch)
    world.assets = [UUID(one) for one in clip.assets]
    named = {
        "source": clip.source,
        "batch": clip.batch,
        "stills": clip.stills,
        "track": clip.track,
        "job-a": clip.jobs[0],
        "job-b": clip.jobs[1],
        "box-0": clip.observed[0],
        "box-1": clip.observed[1],
        "spare-2": clip.spare[2],
        "spare-3": clip.spare[3],
        "van-2": clip.van,
        **{f"occ-{n}": one for n, one in enumerate(clip.occurrences)},
    }
    world.named.update({key: UUID(value) for key, value in named.items()})


def _peers(world: World) -> None:
    """Three more tracks beside ``track``: ``other`` (car, ``ext-7``, at 2), ``van-track`` (van,
    at 2) and ``dup`` (car, at 1, an occurrence ``track`` already observes)."""
    _clip(world)
    job_a = world.named["job-a"]
    with WorkspaceService.open(world.root) as workspace:
        tracks = TrackService(workspace)
        other = tracks.create(world.named["source"], "car", external_id="ext-7").track
        tracks.observe(job_a, other.id, world.named["occ-2"], world.named["spare-2"])
        van = tracks.start(job_a, world.named["occ-2"], world.named["van-2"]).track
        job = JobService(workspace).get(job_a)
        extra = _box(AnnotationService(workspace), job, world.assets[1], "car")
        dup = tracks.start(job_a, world.named["occ-1"], extra).track
    world.named.update({"other": other.id, "van-track": van.id, "dup": dup.id, "dup-box": extra})


def _under_review(world: World) -> None:
    """The assets at positions 1 and 2 are with a reviewer, so job-a may not write them."""
    _clip(world)
    with WorkspaceService.open(world.root) as workspace:
        for position in (1, 2):
            JobService(workspace).mark(
                world.named["job-a"], world.assets[position], AssetProgress.REVIEW_PENDING
            )


def _repeat(world: World) -> None:
    """A second clip of the project: positions 0 and 1 repeat the first frame's bytes, 2 is
    the first clip's frame 3. Its batch holds neither asset ``track`` observes."""
    _clip(world)
    with WorkspaceService.open(world.root) as workspace:
        batch, source = _import_clip(workspace, world.project_id, "repeat", [0, 0, 3])
        first = SourceService(workspace).occurrences(source)[0]
    world.named.update(
        {"repeat-source": source, "repeat-batch": batch.id, "repeat-occurrence": first.id}
    )


def _detector(world: World) -> None:
    from tests.cli._flow import ok as cli_ok

    _clip(world)
    cli_ok(
        world.root,
        *("inference", "create", "multi", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", STUB_MULTI_REVISION, "--device", "cpu", "--precision", "fp32"),
    )
    cli_ok(world.root, "inference", "download", "multi")
    with WorkspaceService.open(world.root) as workspace:
        world.named["connection"] = InferenceConnectionService(workspace).get_by_name("multi").id


def _proposed(world: World) -> None:
    """A finished tracking run over positions 4 and 5 of job-b: nothing stored yet."""
    _detector(world)
    with WorkspaceService.open(world.root) as workspace:
        run, _ = record_tracking_run(
            workspace,
            job_id=world.named["job-b"],
            connection_id=world.named["connection"],
            sequence=SequenceRange(source_id=world.named["source"], start=4, end=5),
        )
    world.named["run"] = run


def _accepted(world: World) -> None:
    _proposed(world)
    with WorkspaceService.open(world.root) as workspace:
        found = TrackService(workspace).proposals(world.named["job-b"], world.named["run"])
        TrackService(workspace).accept_proposals(
            world.named["job-b"], found.proposals.origin, list(found.proposals.tracks)
        )


def _settled_since(world: World) -> None:
    """The run is read, then the frame at position 5 is skipped."""
    _proposed(world)
    with WorkspaceService.open(world.root) as workspace:
        JobService(workspace).mark(world.named["job-b"], world.assets[5], AssetProgress.SKIPPED)


def _stale(world: World) -> None:
    """The run is read, then the connection it was made with is deleted."""
    _proposed(world)
    with WorkspaceService.open(world.root) as workspace:
        InferenceConnectionService(workspace).delete(world.named["connection"])


def _ref(surface: Surface, name: str | None) -> UUID | None:
    if name is None:
        return None
    return uuid4() if name == "unknown" else surface.world.named[name]


def _id(surface: Surface, name: str) -> str:
    found = _ref(surface, name)
    assert found is not None
    return str(found)


def _state(surface: Surface) -> dict[str, Any]:
    """The clip's tracks and annotations as the store holds them, read the same for every door."""
    world, names = surface.world, surface.names
    with WorkspaceService.open(world.root) as workspace:
        details = TrackService(workspace).list(world.named["source"])
        annotations: list[dict[str, Any]] = []
        for index, asset in enumerate(world.assets):
            job = world.named[FRAME_JOB[index]]
            for k, found in enumerate(AnnotationService(workspace).for_asset(job, asset)):
                names.setdefault(str(found.id), f"<new-box-{index}-{k}>")
                annotations.append(plain(wire.annotation(found)))
    for index, detail in enumerate(details):
        names.setdefault(str(detail.track.id), f"<track-{index}>")
    return {
        "tracks": [plain(wire.track(detail)) for detail in details],
        "annotations": annotations,
    }


def _done(surface: Surface, **documents: Any) -> Outcome:
    state = _state(surface)
    return ok(
        **{key: surface._scrub(value) for key, value in documents.items()},
        state=surface._scrub(state),
    )


def _failed(surface: Surface, outcome: Outcome) -> Outcome:
    return {**outcome, "state": surface._scrub(_state(surface))}


def _is_refusal(answer: Any) -> bool:
    return isinstance(answer, dict) and "refused" in answer


def _proposed_document(surface: Surface, run: str) -> dict[str, Any]:
    world = surface.world
    with WorkspaceService.open(world.root) as workspace:
        found = TrackService(workspace).proposals(world.named["job-b"], world.named[run])
    return plain(wire.track_proposal_run(found.run_id, found.proposals))


def _edited(document: dict[str, Any], edit: str | None) -> dict[str, Any]:
    if edit == "relabel":
        document["tracks"][0]["label_class"] = "van"
    return document


def _sdk_track(surface: Any, act: Any) -> Outcome:
    def run(workspace: WorkspaceService) -> Outcome:
        found = act(TrackService(workspace))
        document = plain(wire.track(found)) if hasattr(found, "track") else found
        return {"ok": {"document": document}}

    outcome = surface._try(run)
    if "ok" not in outcome:
        return _failed(surface, outcome)
    return _done(surface, track=outcome["ok"]["document"])


class SdkVerbs:
    def track_occurrences(self, source: str) -> Outcome:
        def act(workspace: WorkspaceService) -> Outcome:
            found = SourceService(workspace).occurrences(UUID(_id(self, source)))
            return ok(page=self._scrub(plain(wire.page([wire.frame_occurrence(o) for o in found]))))

        return self._try(act)

    def track_list(self, source: str) -> Outcome:
        def act(workspace: WorkspaceService) -> Outcome:
            found = TrackService(workspace).list(UUID(_id(self, source)))
            return ok(page=self._scrub(plain(wire.page([wire.track(t) for t in found]))))

        return self._try(act)

    def track_get(self, track: str) -> Outcome:
        def act(workspace: WorkspaceService) -> Outcome:
            found = TrackService(workspace).get(UUID(_id(self, track)))
            return ok(track=self._scrub(plain(wire.track(found))))

        return self._try(act)

    def track_status(self, track: str, batch: str) -> Outcome:
        def act(workspace: WorkspaceService) -> Outcome:
            found = TrackService(workspace).status(UUID(_id(self, track)), UUID(_id(self, batch)))
            return ok(status=self._scrub(plain(wire.track_status(found))))

        return self._try(act)

    def track_create(self, source: str, label_class: str, external_id: str | None) -> Outcome:
        return _sdk_track(
            self,
            lambda tracks: tracks.create(
                UUID(_id(self, source)), label_class, external_id=external_id
            ),
        )

    def track_start(self, job: str, occurrence: str, annotation: str) -> Outcome:
        return _sdk_track(
            self,
            lambda tracks: tracks.start(
                UUID(_id(self, job)), UUID(_id(self, occurrence)), UUID(_id(self, annotation))
            ),
        )

    def track_observe(self, job: str, track: str, occurrence: str, annotation: str) -> Outcome:
        return _sdk_track(
            self,
            lambda tracks: tracks.observe(
                UUID(_id(self, job)),
                UUID(_id(self, track)),
                UUID(_id(self, occurrence)),
                UUID(_id(self, annotation)),
            ),
        )

    def track_unobserve(self, job: str, track: str, occurrence: str) -> Outcome:
        return _sdk_track(
            self,
            lambda tracks: tracks.unobserve(
                UUID(_id(self, job)), UUID(_id(self, track)), UUID(_id(self, occurrence))
            ),
        )

    def track_unobserve_many(self, job: str, track: str, occurrences: list[str]) -> Outcome:
        return _sdk_track(
            self,
            lambda tracks: tracks.unobserve_many(
                UUID(_id(self, job)),
                UUID(_id(self, track)),
                [UUID(_id(self, one)) for one in occurrences],
            ),
        )

    def track_set_class(self, job: str, track: str, label_class: str) -> Outcome:
        return _sdk_track(
            self,
            lambda tracks: tracks.change_class(
                UUID(_id(self, job)), UUID(_id(self, track)), label_class
            ),
        )

    def track_merge(self, job: str, track: str, absorbed: str) -> Outcome:
        return _sdk_track(
            self,
            lambda tracks: tracks.merge(
                UUID(_id(self, job)), UUID(_id(self, track)), UUID(_id(self, absorbed))
            ),
        )

    def track_split(self, job: str, track: str, occurrence: str) -> Outcome:
        def run(workspace: WorkspaceService) -> Outcome:
            kept, created = TrackService(workspace).split(
                UUID(_id(self, job)), UUID(_id(self, track)), UUID(_id(self, occurrence))
            )
            return {"ok": {"document": plain(wire.track_split(kept, created))}}

        outcome = self._try(run)
        if "ok" not in outcome:
            return _failed(self, outcome)
        return _done(self, split=outcome["ok"]["document"])

    def track_delete(self, job: str, track: str, with_annotations: bool) -> Outcome:
        def run(workspace: WorkspaceService) -> Outcome:
            tracks = TrackService(workspace)
            job_id, track_id = UUID(_id(self, job)), UUID(_id(self, track))
            if with_annotations:
                removed = tracks.delete_with_annotations(job_id, track_id)
            else:
                tracks.delete(job_id, track_id)
                removed = 0
            return {"ok": {"document": plain(wire.track_deletion(track_id, removed))}}

        outcome = self._try(run)
        if "ok" not in outcome:
            return _failed(self, outcome)
        return _done(self, deletion=outcome["ok"]["document"])

    def track_proposals(self, job: str, run: str | None) -> Outcome:
        def act(workspace: WorkspaceService) -> Outcome:
            found = TrackService(workspace).proposals(UUID(_id(self, job)), _ref(self, run))
            return ok(
                proposals=self._scrub(plain(wire.track_proposal_run(found.run_id, found.proposals)))
            )

        return self._try(act)

    def track_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        document = _edited(_proposed_document(self, run), edit)

        def run_accept(workspace: WorkspaceService) -> Outcome:
            accepted = TrackService(workspace).accept_proposals(
                UUID(_id(self, job)),
                wire.track_proposal_origin_from(document["origin"]),
                wire.track_proposals_from(document["tracks"]),
            )
            return {"ok": {"document": plain(wire.track_proposal_acceptance(accepted))}}

        outcome = self._try(run_accept)
        if "ok" not in outcome:
            return _failed(self, outcome)
        return _done(self, accepted=outcome["ok"]["document"])


class RestVerbs:
    def _rest(self, response: Any, expected: int, shape: Any = None) -> Outcome:
        answer = self._answer(response, expected)
        if _is_refusal(answer):
            return _failed(self, answer)
        return shape(answer)

    def track_occurrences(self, source: str) -> Outcome:
        answer = self._answer(self.client.get(f"/sources/{_id(self, source)}/occurrences"), 200)
        if _is_refusal(answer):
            return answer
        return ok(page=self._scrub(answer))

    def track_list(self, source: str) -> Outcome:
        answer = self._answer(self.client.get(f"/sources/{_id(self, source)}/tracks"), 200)
        if _is_refusal(answer):
            return answer
        return ok(page=self._scrub(answer))

    def track_get(self, track: str) -> Outcome:
        answer = self._answer(self.client.get(f"/tracks/{_id(self, track)}"), 200)
        if _is_refusal(answer):
            return answer
        return ok(track=self._scrub(answer))

    def track_status(self, track: str, batch: str) -> Outcome:
        answer = self._answer(
            self.client.get(
                f"/tracks/{_id(self, track)}/status", params={"batch_id": _id(self, batch)}
            ),
            200,
        )
        if _is_refusal(answer):
            return answer
        return ok(status=self._scrub(answer))

    def track_create(self, source: str, label_class: str, external_id: str | None) -> Outcome:
        response = self.client.post(
            f"/sources/{_id(self, source)}/tracks",
            json={"label_class": label_class, "external_id": external_id},
        )
        return self._rest(response, 201, lambda doc: _done(self, track=doc))

    def track_start(self, job: str, occurrence: str, annotation: str) -> Outcome:
        response = self.client.post(
            f"/jobs/{_id(self, job)}/tracks",
            json={"occurrence_id": _id(self, occurrence), "annotation_id": _id(self, annotation)},
        )
        return self._rest(response, 201, lambda doc: _done(self, track=doc))

    def track_observe(self, job: str, track: str, occurrence: str, annotation: str) -> Outcome:
        response = self.client.post(
            f"/jobs/{_id(self, job)}/tracks/{_id(self, track)}/observations",
            json={"occurrence_id": _id(self, occurrence), "annotation_id": _id(self, annotation)},
        )
        return self._rest(response, 201, lambda doc: _done(self, track=doc))

    def track_unobserve(self, job: str, track: str, occurrence: str) -> Outcome:
        # REST answers 204 with no body: the track is read back through GET /tracks/{id}.
        response = self.client.delete(
            f"/jobs/{_id(self, job)}/tracks/{_id(self, track)}/observations/{_id(self, occurrence)}"
        )

        def shape(_: Any) -> Outcome:
            doc = self.client.get(f"/tracks/{_id(self, track)}").json()
            return _done(self, track=doc)

        return self._rest(response, 204, shape)

    def track_unobserve_many(self, job: str, track: str, occurrences: list[str]) -> Outcome:
        response = self.client.post(
            f"/jobs/{_id(self, job)}/tracks/{_id(self, track)}/unobserve",
            json={"occurrence_ids": [_id(self, one) for one in occurrences]},
        )
        return self._rest(response, 200, lambda doc: _done(self, track=doc))

    def track_set_class(self, job: str, track: str, label_class: str) -> Outcome:
        response = self.client.put(
            f"/jobs/{_id(self, job)}/tracks/{_id(self, track)}/class",
            json={"label_class": label_class},
        )
        return self._rest(response, 200, lambda doc: _done(self, track=doc))

    def track_merge(self, job: str, track: str, absorbed: str) -> Outcome:
        response = self.client.post(
            f"/jobs/{_id(self, job)}/tracks/{_id(self, track)}/merge",
            json={"track_id": _id(self, absorbed)},
        )
        return self._rest(response, 200, lambda doc: _done(self, track=doc))

    def track_split(self, job: str, track: str, occurrence: str) -> Outcome:
        response = self.client.post(
            f"/jobs/{_id(self, job)}/tracks/{_id(self, track)}/split",
            json={"occurrence_id": _id(self, occurrence)},
        )
        return self._rest(response, 200, lambda doc: _done(self, split=doc))

    def track_delete(self, job: str, track: str, with_annotations: bool) -> Outcome:
        before = len(_state(self)["annotations"])
        response = self.client.delete(
            f"/jobs/{_id(self, job)}/tracks/{_id(self, track)}",
            params={"with_annotations": str(with_annotations).lower()},
        )

        # REST answers 204: the count is what the store lost.
        def shape(_: Any) -> Outcome:
            removed = before - len(_state(self)["annotations"])
            return _done(self, deletion=wire.track_deletion(UUID(_id(self, track)), removed))

        return self._rest(response, 204, shape)

    def track_propose(
        self, job: str, connection: str, source: str, start: int, end: int, mode: str
    ) -> Outcome:
        response = self.client.post(
            f"/jobs/{_id(self, job)}/track-proposals",
            json={
                "connection_id": _id(self, connection),
                "source_id": _id(self, source),
                "start": start,
                "end": end,
                "mode": mode,
            },
        )
        answer = self._answer(response, 202)
        if _is_refusal(answer):
            return _failed(self, answer)
        run = answer["id"]
        self.names[run] = "<run>"
        read = self._answer(self.client.get(f"/jobs/{_id(self, job)}/track-proposals/{run}"), 200)
        return _done(self, proposals={"run_id": run, **read})

    def track_proposals(self, job: str, run: str | None) -> Outcome:
        run_id = _id(self, run or "run")
        answer = self._answer(
            self.client.get(f"/jobs/{_id(self, job)}/track-proposals/{run_id}"), 200
        )
        if _is_refusal(answer):
            return answer
        return ok(proposals=self._scrub({"run_id": run_id, **answer}))

    def track_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        document = _edited(_proposed_document(self, run), edit)
        response = self.client.post(
            f"/jobs/{_id(self, job)}/track-proposals/accept",
            json={"origin": document["origin"], "tracks": document["tracks"]},
        )
        return self._rest(response, 200, lambda doc: _done(self, accepted=doc))


class CliVerbs:
    def _cli(self, argv: tuple[str, ...], shape: Any) -> Outcome:
        code, body = self._run(*argv)
        if code != 0:
            return _failed(self, self._fold(code, body, shape))
        return shape(body)

    def _read(self, argv: tuple[str, ...], key: str) -> Outcome:
        code, body = self._run(*argv)
        return self._fold(code, body, lambda doc: ok(**{key: self._scrub(doc)}))

    def track_occurrences(self, source: str) -> Outcome:
        return self._read(("track", "occurrences", "--source", _id(self, source)), "page")

    def track_list(self, source: str) -> Outcome:
        return self._read(("track", "list", "--source", _id(self, source)), "page")

    def track_get(self, track: str) -> Outcome:
        return self._read(("track", "show", _id(self, track)), "track")

    def track_status(self, track: str, batch: str) -> Outcome:
        return self._read(
            ("track", "status", _id(self, track), "--batch", _id(self, batch)), "status"
        )

    def track_create(self, source: str, label_class: str, external_id: str | None) -> Outcome:
        flags = [] if external_id is None else ["--external-id", external_id]
        argv = ("track", "create", "--source", _id(self, source), "--class", label_class, *flags)
        return self._cli(argv, lambda doc: _done(self, track=doc))

    def track_start(self, job: str, occurrence: str, annotation: str) -> Outcome:
        argv = (
            *("track", "start", "--job", _id(self, job)),
            *("--occurrence", _id(self, occurrence), "--annotation", _id(self, annotation)),
        )
        return self._cli(argv, lambda doc: _done(self, track=doc))

    def track_observe(self, job: str, track: str, occurrence: str, annotation: str) -> Outcome:
        argv = (
            *("track", "observe", _id(self, track), "--job", _id(self, job)),
            *("--occurrence", _id(self, occurrence), "--annotation", _id(self, annotation)),
        )
        return self._cli(argv, lambda doc: _done(self, track=doc))

    def track_unobserve(self, job: str, track: str, occurrence: str) -> Outcome:
        return self.track_unobserve_many(job, track, [occurrence])

    def track_unobserve_many(self, job: str, track: str, occurrences: list[str]) -> Outcome:
        argv = (
            *("track", "unobserve", _id(self, track), "--job", _id(self, job)),
            *(arg for one in occurrences for arg in ("--occurrence", _id(self, one))),
        )
        return self._cli(argv, lambda doc: _done(self, track=doc))

    def track_set_class(self, job: str, track: str, label_class: str) -> Outcome:
        argv = (
            "track",
            "set-class",
            _id(self, track),
            "--job",
            _id(self, job),
            "--class",
            label_class,
        )
        return self._cli(argv, lambda doc: _done(self, track=doc))

    def track_merge(self, job: str, track: str, absorbed: str) -> Outcome:
        argv = ("track", "merge", _id(self, track), _id(self, absorbed), "--job", _id(self, job))
        return self._cli(argv, lambda doc: _done(self, track=doc))

    def track_split(self, job: str, track: str, occurrence: str) -> Outcome:
        argv = (
            *("track", "split", _id(self, track), "--job", _id(self, job)),
            *("--occurrence", _id(self, occurrence)),
        )
        return self._cli(argv, lambda doc: _done(self, split=doc))

    def track_delete(self, job: str, track: str, with_annotations: bool) -> Outcome:
        flag = ["--with-annotations"] if with_annotations else []
        argv = ("track", "delete", _id(self, track), "--job", _id(self, job), *flag)
        return self._cli(argv, lambda doc: _done(self, deletion=doc))

    def track_propose(
        self, job: str, connection: str, source: str, start: int, end: int, mode: str
    ) -> Outcome:
        argv = (
            *("track", "propose", _id(self, job), "--connection", _id(self, connection)),
            *("--source", _id(self, source), "--start", str(start), "--end", str(end)),
            *("--mode", mode),
        )

        def shape(doc: dict[str, Any]) -> Outcome:
            self.names[doc["run_id"]] = "<run>"
            return _done(self, proposals=doc)

        return self._cli(argv, shape)

    def track_proposals(self, job: str, run: str | None) -> Outcome:
        flags = [] if run is None else ["--run", _id(self, run)]
        return self._read(("track", "proposals", _id(self, job), *flags), "proposals")

    def track_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        document = _edited(_proposed_document(self, run), edit)
        target = self.scratch / "proposed.json"
        target.write_text(json.dumps(document), encoding="utf-8")
        argv = ("track", "accept-proposals", _id(self, job), str(target))
        return self._cli(argv, lambda doc: _done(self, accepted=doc))


class McpVerbs:
    def _mcp(self, tool: str, shape: Any, **arguments: Any) -> Outcome:
        result = self._fold(tool, lambda doc: doc, **arguments)
        if _is_refusal(result):
            return _failed(self, result)
        return shape(result)

    def _read(self, tool: str, key: str, **arguments: Any) -> Outcome:
        return self._fold(tool, lambda doc: ok(**{key: self._scrub(doc)}), **arguments)

    def track_occurrences(self, source: str) -> Outcome:
        return self._read("list_frame_occurrences", "page", source_id=_id(self, source))

    def track_list(self, source: str) -> Outcome:
        return self._read("list_tracks", "page", source_id=_id(self, source))

    def track_get(self, track: str) -> Outcome:
        return self._read("get_track", "track", track_id=_id(self, track))

    def track_status(self, track: str, batch: str) -> Outcome:
        return self._read(
            "get_track_status", "status", track_id=_id(self, track), batch_id=_id(self, batch)
        )

    def track_create(self, source: str, label_class: str, external_id: str | None) -> Outcome:
        extra = {} if external_id is None else {"external_id": external_id}
        return self._mcp(
            "create_track",
            lambda doc: _done(self, track=doc),
            source_id=_id(self, source),
            label_class=label_class,
            **extra,
        )

    def track_start(self, job: str, occurrence: str, annotation: str) -> Outcome:
        return self._mcp(
            "start_track",
            lambda doc: _done(self, track=doc),
            job_id=_id(self, job),
            occurrence_id=_id(self, occurrence),
            annotation_id=_id(self, annotation),
        )

    def track_observe(self, job: str, track: str, occurrence: str, annotation: str) -> Outcome:
        return self._mcp(
            "observe_track",
            lambda doc: _done(self, track=doc),
            job_id=_id(self, job),
            track_id=_id(self, track),
            occurrence_id=_id(self, occurrence),
            annotation_id=_id(self, annotation),
        )

    def track_unobserve(self, job: str, track: str, occurrence: str) -> Outcome:
        return self._mcp(
            "unobserve_track",
            lambda doc: _done(self, track=doc),
            job_id=_id(self, job),
            track_id=_id(self, track),
            occurrence_id=_id(self, occurrence),
        )

    def track_unobserve_many(self, job: str, track: str, occurrences: list[str]) -> Outcome:
        return self._mcp(
            "unobserve_tracks",
            lambda doc: _done(self, track=doc),
            job_id=_id(self, job),
            track_id=_id(self, track),
            occurrence_ids=[_id(self, one) for one in occurrences],
        )

    def track_set_class(self, job: str, track: str, label_class: str) -> Outcome:
        return self._mcp(
            "set_track_class",
            lambda doc: _done(self, track=doc),
            job_id=_id(self, job),
            track_id=_id(self, track),
            label_class=label_class,
        )

    def track_merge(self, job: str, track: str, absorbed: str) -> Outcome:
        return self._mcp(
            "merge_tracks",
            lambda doc: _done(self, track=doc),
            job_id=_id(self, job),
            track_id=_id(self, track),
            absorbed_track_id=_id(self, absorbed),
        )

    def track_split(self, job: str, track: str, occurrence: str) -> Outcome:
        return self._mcp(
            "split_track",
            lambda doc: _done(self, split=doc),
            job_id=_id(self, job),
            track_id=_id(self, track),
            occurrence_id=_id(self, occurrence),
        )

    def track_delete(self, job: str, track: str, with_annotations: bool) -> Outcome:
        return self._mcp(
            "delete_track",
            lambda doc: _done(self, deletion=doc),
            job_id=_id(self, job),
            track_id=_id(self, track),
            with_annotations=with_annotations,
        )

    def track_propose(
        self, job: str, connection: str, source: str, start: int, end: int, mode: str
    ) -> Outcome:
        def shape(doc: dict[str, Any]) -> Outcome:
            self.names[doc["run_id"]] = "<run>"
            return _done(self, proposals=doc)

        return self._mcp(
            "propose_tracks",
            shape,
            job_id=_id(self, job),
            connection=_id(self, connection),
            source_id=_id(self, source),
            start=start,
            end=end,
            mode=mode,
        )

    def track_proposals(self, job: str, run: str | None) -> Outcome:
        extra = {} if run is None else {"run_id": _id(self, run)}
        return self._read("get_track_proposals", "proposals", job_id=_id(self, job), **extra)

    def track_accept(self, job: str, run: str, edit: str | None) -> Outcome:
        document = _edited(_proposed_document(self, run), edit)
        return self._mcp(
            "accept_track_proposals",
            lambda doc: _done(self, accepted=doc),
            job_id=_id(self, job),
            origin=document["origin"],
            tracks=document["tracks"],
        )


JOB_A: Final = "job-a"


def _scenario(
    name: str,
    verb: str,
    arguments: dict[str, Any],
    *,
    prepare: Any = _clip,
    refusal: str | None = None,
    surfaces: tuple[str, ...] = ALL,
    expected: dict[str, Any] | None = None,
) -> Scenario:
    return Scenario(
        f"tracks-{name}",
        "empty",
        verb,
        arguments,
        surfaces,
        refusal=refusal,
        expected=expected or {},
        prepare=prepare,
    )


def _write(job: str = JOB_A, **arguments: Any) -> dict[str, Any]:
    return {"job": job, **arguments}


SCENARIOS: tuple[Scenario, ...] = (
    _scenario("occurrences", "track_occurrences", {"source": "source"}),
    _scenario(
        "occurrences-of-a-repeating-clip",
        "track_occurrences",
        {"source": "repeat-source"},
        prepare=_repeat,
    ),
    _scenario("occurrences-of-stills", "track_occurrences", {"source": "stills"}),
    _scenario(
        "occurrences-unknown-source",
        "track_occurrences",
        {"source": "unknown"},
        refusal="SOURCE_NOT_FOUND",
    ),
    _scenario("list", "track_list", {"source": "source"}, prepare=_peers),
    _scenario("list-empty", "track_list", {"source": "repeat-source"}, prepare=_repeat),
    _scenario(
        "list-unknown-source", "track_list", {"source": "unknown"}, refusal="SOURCE_NOT_FOUND"
    ),
    _scenario("get", "track_get", {"track": "track"}),
    _scenario("get-unknown", "track_get", {"track": "unknown"}, refusal="TRACK_NOT_FOUND"),
    _scenario(
        "status", "track_status", {"track": "track", "batch": "batch"}, prepare=_under_review
    ),
    _scenario(
        "status-outside-the-batch",
        "track_status",
        {"track": "track", "batch": "repeat-batch"},
        prepare=_repeat,
    ),
    _scenario(
        "status-unknown-track",
        "track_status",
        {"track": "unknown", "batch": "batch"},
        refusal="TRACK_NOT_FOUND",
    ),
    _scenario(
        "status-unknown-batch",
        "track_status",
        {"track": "track", "batch": "unknown"},
        refusal="BATCH_NOT_FOUND",
    ),
    _scenario(
        "create",
        "track_create",
        {"source": "source", "label_class": "van", "external_id": "bus-1"},
    ),
    _scenario(
        "create-without-external-id",
        "track_create",
        {"source": "source", "label_class": "car", "external_id": None},
    ),
    _scenario(
        "create-external-id-taken",
        "track_create",
        {"source": "source", "label_class": "car", "external_id": "ext-7"},
        prepare=_peers,
        refusal="TRACK_EXTERNAL_ID_TAKEN",
    ),
    _scenario(
        "create-class-not-in-schema",
        "track_create",
        {"source": "source", "label_class": "truck", "external_id": None},
        refusal="LABEL_CLASS_NOT_IN_SCHEMA",
    ),
    _scenario(
        "create-blank-class",
        "track_create",
        {"source": "source", "label_class": " ", "external_id": None},
        refusal="INVALID_NAME",
    ),
    _scenario(
        "create-on-stills",
        "track_create",
        {"source": "stills", "label_class": "car", "external_id": None},
        refusal="SOURCE_NOT_SEQUENCE",
    ),
    _scenario(
        "create-unknown-source",
        "track_create",
        {"source": "unknown", "label_class": "car", "external_id": None},
        refusal="SOURCE_NOT_FOUND",
    ),
    _scenario("start", "track_start", _write(occurrence="occ-2", annotation="van-2")),
    _scenario(
        "start-annotation-already-observed",
        "track_start",
        _write(occurrence="occ-0", annotation="box-0"),
        refusal="ANNOTATION_ALREADY_OBSERVED",
    ),
    _scenario(
        "start-annotation-elsewhere",
        "track_start",
        _write(occurrence="occ-0", annotation="spare-2"),
        refusal="ANNOTATION_NOT_AT_OCCURRENCE",
    ),
    _scenario(
        "start-asset-not-in-job",
        "track_start",
        _write(occurrence="occ-3", annotation="spare-3"),
        refusal="ASSET_NOT_IN_JOB",
    ),
    _scenario(
        "start-asset-not-writable",
        "track_start",
        _write(occurrence="occ-2", annotation="van-2"),
        prepare=_under_review,
        refusal="ASSET_NOT_WRITABLE",
    ),
    _scenario(
        "start-unknown-job",
        "track_start",
        _write("unknown", occurrence="occ-2", annotation="van-2"),
        refusal="JOB_NOT_FOUND",
    ),
    _scenario(
        "start-unknown-occurrence",
        "track_start",
        _write(occurrence="unknown", annotation="van-2"),
        refusal="FRAME_OCCURRENCE_NOT_FOUND",
    ),
    _scenario(
        "start-unknown-annotation",
        "track_start",
        _write(occurrence="occ-2", annotation="unknown"),
        refusal="ANNOTATION_NOT_FOUND",
    ),
    _scenario(
        "observe", "track_observe", _write(track="track", occurrence="occ-2", annotation="spare-2")
    ),
    _scenario(
        "observe-class-mismatch",
        "track_observe",
        _write(track="track", occurrence="occ-2", annotation="van-2"),
        refusal="TRACK_CLASS_MISMATCH",
    ),
    _scenario(
        "observe-occurrence-already-observed",
        "track_observe",
        _write(track="track", occurrence="occ-1", annotation="dup-box"),
        prepare=_peers,
        refusal="OCCURRENCE_ALREADY_OBSERVED",
    ),
    _scenario(
        "observe-annotation-already-observed",
        "track_observe",
        _write(track="track", occurrence="occ-2", annotation="spare-2"),
        prepare=_peers,
        refusal="ANNOTATION_ALREADY_OBSERVED",
    ),
    _scenario(
        "observe-annotation-elsewhere",
        "track_observe",
        _write(track="track", occurrence="occ-2", annotation="box-0"),
        refusal="ANNOTATION_NOT_AT_OCCURRENCE",
    ),
    _scenario(
        "observe-asset-not-in-job",
        "track_observe",
        _write(track="track", occurrence="occ-3", annotation="spare-3"),
        refusal="ASSET_NOT_IN_JOB",
    ),
    _scenario(
        "observe-asset-not-writable",
        "track_observe",
        _write(track="track", occurrence="occ-2", annotation="spare-2"),
        prepare=_under_review,
        refusal="ASSET_NOT_WRITABLE",
    ),
    _scenario(
        "observe-unknown-track",
        "track_observe",
        _write(track="unknown", occurrence="occ-2", annotation="spare-2"),
        refusal="TRACK_NOT_FOUND",
    ),
    _scenario(
        "observe-unknown-occurrence",
        "track_observe",
        _write(track="track", occurrence="unknown", annotation="spare-2"),
        refusal="FRAME_OCCURRENCE_NOT_FOUND",
    ),
    _scenario(
        "observe-unknown-annotation",
        "track_observe",
        _write(track="track", occurrence="occ-2", annotation="unknown"),
        refusal="ANNOTATION_NOT_FOUND",
    ),
    _scenario(
        "unobserve",
        "track_unobserve",
        _write(track="track", occurrence="occ-1"),
        expected={"track.observations.0.annotation_id": "<box-0>"},
    ),
    _scenario(
        "unobserve-not-observed",
        "track_unobserve",
        _write(track="track", occurrence="occ-2"),
        refusal="OBSERVATION_NOT_FOUND",
    ),
    _scenario(
        "unobserve-asset-not-writable",
        "track_unobserve",
        _write(track="track", occurrence="occ-1"),
        prepare=_under_review,
        refusal="ASSET_NOT_WRITABLE",
    ),
    _scenario(
        "unobserve-unknown-track",
        "track_unobserve",
        _write(track="unknown", occurrence="occ-1"),
        refusal="TRACK_NOT_FOUND",
    ),
    _scenario(
        "unobserve-asset-not-in-job",
        "track_unobserve",
        _write("job-b", track="track", occurrence="occ-1"),
        refusal="ASSET_NOT_IN_JOB",
    ),
    _scenario(
        "unobserve-many",
        "track_unobserve_many",
        _write(track="track", occurrences=["occ-0", "occ-1", "occ-0"]),
    ),
    _scenario(
        "unobserve-many-is-all-or-none",
        "track_unobserve_many",
        _write(track="track", occurrences=["occ-0", "occ-2"]),
        refusal="OBSERVATION_NOT_FOUND",
    ),
    _scenario(
        "unobserve-many-asset-not-writable",
        "track_unobserve_many",
        _write(track="track", occurrences=["occ-0", "occ-1"]),
        prepare=_under_review,
        refusal="ASSET_NOT_WRITABLE",
    ),
    _scenario(
        "unobserve-many-unknown-track",
        "track_unobserve_many",
        _write(track="unknown", occurrences=["occ-0"]),
        refusal="TRACK_NOT_FOUND",
    ),
    _scenario(
        "unobserve-many-unknown-job",
        "track_unobserve_many",
        _write("unknown", track="track", occurrences=["occ-0"]),
        refusal="JOB_NOT_FOUND",
    ),
    _scenario(
        "set-class",
        "track_set_class",
        _write(track="track", label_class="van"),
        expected={"track.label_class": "van"},
    ),
    _scenario("set-class-same", "track_set_class", _write(track="track", label_class="car")),
    _scenario(
        "set-class-not-in-schema",
        "track_set_class",
        _write(track="track", label_class="truck"),
        refusal="LABEL_CLASS_NOT_IN_SCHEMA",
    ),
    _scenario(
        "set-class-asset-not-in-job",
        "track_set_class",
        _write("job-b", track="track", label_class="van"),
        refusal="ASSET_NOT_IN_JOB",
    ),
    _scenario(
        "set-class-asset-not-writable",
        "track_set_class",
        _write(track="track", label_class="van"),
        prepare=_under_review,
        refusal="ASSET_NOT_WRITABLE",
    ),
    _scenario(
        "set-class-unknown-track",
        "track_set_class",
        _write(track="unknown", label_class="van"),
        refusal="TRACK_NOT_FOUND",
    ),
    _scenario(
        "merge",
        "track_merge",
        _write(track="track", absorbed="other"),
        prepare=_peers,
        expected={"track.external_id": "ext-7", "track.observations.2.annotation_id": "<spare-2>"},
    ),
    _scenario(
        "merge-the-later-track-first",
        "track_merge",
        _write(track="other", absorbed="track"),
        prepare=_peers,
    ),
    _scenario(
        "merge-with-itself",
        "track_merge",
        _write(track="track", absorbed="track"),
        prepare=_peers,
        refusal="TRACK_MERGE_WITH_ITSELF",
    ),
    _scenario(
        "merge-class-mismatch",
        "track_merge",
        _write(track="track", absorbed="van-track"),
        prepare=_peers,
        refusal="TRACK_CLASS_MISMATCH",
    ),
    _scenario(
        "merge-overlapping-occurrences",
        "track_merge",
        _write(track="track", absorbed="dup"),
        prepare=_peers,
        refusal="OCCURRENCE_ALREADY_OBSERVED",
    ),
    _scenario(
        "merge-asset-not-in-job",
        "track_merge",
        _write("job-b", track="track", absorbed="other"),
        prepare=_peers,
        refusal="ASSET_NOT_IN_JOB",
    ),
    _scenario(
        "merge-unknown-absorbed",
        "track_merge",
        _write(track="track", absorbed="unknown"),
        refusal="TRACK_NOT_FOUND",
    ),
    _scenario(
        "merge-unknown-track",
        "track_merge",
        _write(track="unknown", absorbed="track"),
        refusal="TRACK_NOT_FOUND",
    ),
    _scenario(
        "split",
        "track_split",
        _write(track="track", occurrence="occ-1"),
        expected={"split.created.observations.0.position": 1},
    ),
    _scenario(
        "split-at-the-first-observation",
        "track_split",
        _write(track="track", occurrence="occ-0"),
        refusal="TRACK_SPLIT_EMPTY",
    ),
    _scenario(
        "split-with-nothing-after",
        "track_split",
        _write(track="track", occurrence="occ-2"),
        refusal="TRACK_SPLIT_EMPTY",
    ),
    _scenario(
        "split-unknown-occurrence",
        "track_split",
        _write(track="track", occurrence="unknown"),
        refusal="FRAME_OCCURRENCE_NOT_FOUND",
    ),
    _scenario(
        "split-unknown-track",
        "track_split",
        _write(track="unknown", occurrence="occ-1"),
        refusal="TRACK_NOT_FOUND",
    ),
    _scenario(
        "split-asset-not-in-job",
        "track_split",
        _write("job-b", track="track", occurrence="occ-1"),
        refusal="ASSET_NOT_IN_JOB",
    ),
    _scenario(
        "split-asset-not-writable",
        "track_split",
        _write(track="track", occurrence="occ-1"),
        prepare=_under_review,
        refusal="ASSET_NOT_WRITABLE",
    ),
    _scenario(
        "split-occurrence-of-another-source",
        "track_split",
        _write(track="track", occurrence="repeat-occurrence"),
        prepare=_repeat,
        refusal="TRACK_SOURCE_MISMATCH",
    ),
    _scenario(
        "delete-keeps-the-annotations",
        "track_delete",
        _write(track="track", with_annotations=False),
        expected={"deletion.track_id": "<track>", "deletion.annotations_deleted": 0},
    ),
    _scenario(
        "delete-with-the-annotations",
        "track_delete",
        _write(track="track", with_annotations=True),
    ),
    _scenario(
        "delete-asset-not-in-job",
        "track_delete",
        _write("job-b", track="track", with_annotations=False),
        refusal="ASSET_NOT_IN_JOB",
    ),
    _scenario(
        "delete-asset-not-writable",
        "track_delete",
        _write(track="track", with_annotations=True),
        prepare=_under_review,
        refusal="ASSET_NOT_WRITABLE",
    ),
    _scenario(
        "delete-unknown-track",
        "track_delete",
        _write(track="unknown", with_annotations=False),
        refusal="TRACK_NOT_FOUND",
    ),
    _scenario(
        "delete-unknown-job",
        "track_delete",
        _write("unknown", track="track", with_annotations=False),
        refusal="JOB_NOT_FOUND",
    ),
    _scenario(
        "propose",
        "track_propose",
        {
            "job": "job-b",
            "connection": "connection",
            "source": "source",
            "start": 4,
            "end": 5,
            "mode": "detection_association",
        },
        prepare=_detector,
        surfaces=REST_CLI_MCP,
    ),
    _scenario(
        "propose-mask-propagation",
        "track_propose",
        {
            "job": "job-b",
            "connection": "connection",
            "source": "source",
            "start": 4,
            "end": 5,
            "mode": "mask_propagation",
        },
        prepare=_detector,
        refusal="TRACKING_MODE_UNSUPPORTED",
        surfaces=REST_CLI_MCP,
    ),
    _scenario(
        "propose-range-beyond-the-clip",
        "track_propose",
        {
            "job": "job-b",
            "connection": "connection",
            "source": "source",
            "start": 4,
            "end": 99,
            "mode": "detection_association",
        },
        prepare=_detector,
        refusal="INVALID_SEQUENCE_RANGE",
        surfaces=REST_CLI_MCP,
    ),
    _scenario(
        "propose-unknown-connection",
        "track_propose",
        {
            "job": "job-b",
            "connection": "unknown",
            "source": "source",
            "start": 4,
            "end": 5,
            "mode": "detection_association",
        },
        prepare=_detector,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
        surfaces=REST_CLI_MCP,
    ),
    _scenario(
        "propose-unknown-job",
        "track_propose",
        {
            "job": "unknown",
            "connection": "connection",
            "source": "source",
            "start": 4,
            "end": 5,
            "mode": "detection_association",
        },
        prepare=_detector,
        refusal="JOB_NOT_FOUND",
        surfaces=REST_CLI_MCP,
    ),
    _scenario(
        "propose-on-stills",
        "track_propose",
        {
            "job": "job-b",
            "connection": "connection",
            "source": "stills",
            "start": 0,
            "end": 1,
            "mode": "detection_association",
        },
        prepare=_detector,
        refusal="SOURCE_NOT_SEQUENCE",
        surfaces=REST_CLI_MCP,
    ),
    _scenario("proposals", "track_proposals", {"job": "job-b", "run": "run"}, prepare=_proposed),
    _scenario(
        "proposals-newest-run",
        "track_proposals",
        {"job": "job-b", "run": None},
        prepare=_proposed,
    ),
    _scenario(
        "proposals-run-of-another-job",
        "track_proposals",
        {"job": "job-a", "run": "run"},
        prepare=_proposed,
        refusal="BACKGROUND_JOB_NOT_FOUND",
    ),
    _scenario(
        "proposals-unknown-run",
        "track_proposals",
        {"job": "job-b", "run": "unknown"},
        prepare=_proposed,
        refusal="BACKGROUND_JOB_NOT_FOUND",
    ),
    _scenario(
        "accept",
        "track_accept",
        {"job": "job-b", "run": "run", "edit": None},
        prepare=_proposed,
        expected={"accepted.annotations_written": 2, "accepted.already_accepted": 0},
    ),
    _scenario(
        "accept-again",
        "track_accept",
        {"job": "job-b", "run": "run", "edit": None},
        prepare=_accepted,
    ),
    _scenario(
        "accept-edited-track",
        "track_accept",
        {"job": "job-b", "run": "run", "edit": "relabel"},
        prepare=_proposed,
        refusal="PROPOSAL_MISMATCH",
    ),
    _scenario(
        "accept-after-the-connection-is-gone",
        "track_accept",
        {"job": "job-b", "run": "run", "edit": None},
        prepare=_stale,
        refusal="PROPOSAL_STALE",
    ),
    _scenario(
        "accept-a-frame-settled-since",
        "track_accept",
        {"job": "job-b", "run": "run", "edit": None},
        prepare=_settled_since,
        refusal="ASSET_NOT_WRITABLE",
    ),
)
