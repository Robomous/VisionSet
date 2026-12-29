"""Behavioral parity scenarios for the `sources` operation family (#1627).

Registering a scan directory, listing and reading sources, the camera calibration of a source
or of one asset, the ingest jobs of a source and the browser's video-import session.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

from tests.fixtures.calibration import calibration_document
from tests.fixtures.point_clouds import write_scans
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import PROJECT, Outcome, ok, plain
from tests.surfaces._world import World
from tests.surfaces.families import _ingest_runs as runs

from visionset import wire
from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    AnalyticsEmbeddingModel,
    Annotation,
    Calibration,
    IngestEntryOutcome,
    Polyline3DGeometry,
    ScanFrame,
)
from visionset.kernel.services import (
    CalibrationService,
    IngestProfileService,
    IngestService,
    SourceService,
    WorkspaceService,
)
from visionset.wire import ingest_profile as wire_profile

Prepare = Callable[[World], None]

PATH_3D = Polyline3DGeometry(points=[(0.0, 1.0, 5.0), (0.0, 1.0, 9.0)])


def ref(world: World, one: int | str | None) -> UUID:
    """An entity a scenario names: an asset by index, a registered name, or one nobody holds."""
    if one is None or one == "unknown":
        return uuid4()
    if isinstance(one, int):
        return world.assets[one]
    return world.named[one]


def project_ref(world: World, one: str | None) -> UUID:
    if one is None:
        assert world.project_id is not None
        return world.project_id
    return uuid4() if one == "unknown" else world.named[one]


def _name_source(world: World) -> None:
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        (source,) = SourceService(workspace).list(world.project_id)
    world.named["source"] = source.id


def add_scans(world: World) -> None:
    """A scan directory registered and ingested: ``<scans>``, ``<scan-0>`` and ``<scan-1>``."""
    assert world.project_id is not None
    directory = write_scans(world.root.parent / "scans")
    with WorkspaceService.open(world.root) as workspace:
        source = SourceService(workspace).register_point_clouds(
            world.project_id, directory, frame=ScanFrame.LIDAR_FLU, display_name="scans"
        )
        ingest = IngestService(workspace)
        ingest.ingest(source.id, batch_name="scans")
        found = ingest.assets(world.project_id, source_id=source.id)
    world.named["scans"] = source.id
    for index, asset in enumerate(found):
        world.named[f"scan-{index}"] = asset.id


def named_source(world: World) -> None:
    _name_source(world)


def with_scans(world: World) -> None:
    _name_source(world)
    add_scans(world)


def with_calibration(width: int = 32, height: int = 24, **kwargs: Any) -> Prepare:
    def prepare(world: World) -> None:
        _name_source(world)
        stated = Calibration.model_validate(
            calibration_document(width=width, height=height, **kwargs)
        )
        with WorkspaceService.open(world.root) as workspace:
            CalibrationService(workspace).set_source_calibration(world.named["source"], stated)

    return prepare


def with_override(**kwargs: Any) -> Prepare:
    def prepare(world: World) -> None:
        _name_source(world)
        stated = Calibration.model_validate(calibration_document(**kwargs))
        with WorkspaceService.open(world.root) as workspace:
            CalibrationService(workspace).set_asset_calibration(
                world.project_id, world.assets[0], stated
            )

    return prepare


def with_3d_label(base: Prepare) -> Prepare:
    """The first asset holds a 3D polyline drawn against whatever calibration ``base`` stated."""

    def prepare(world: World) -> None:
        base(world)
        with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
            uow.annotations.add(
                Annotation(
                    asset_id=world.assets[0],
                    label_class="lane",
                    schema_version=1,
                    geometry=PATH_3D,
                    provenance="human",
                )
            )

    return prepare


def _doc(value: Any) -> Any:
    """A wire document without the clock the surfaces stamp on a source."""
    if isinstance(value, dict):
        return {k: _doc(v) for k, v in value.items() if k != "registered_at"}
    if isinstance(value, list):
        return [_doc(v) for v in value]
    return value


def _sources_of(world: World) -> list[dict[str, Any]]:
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        return [plain(wire.source(s)) for s in SourceService(workspace).list(world.project_id)]


def _registered(
    surface: Any, answers: list[dict[str, Any]], *, extra: dict[str, Any] | None = None
) -> Outcome:
    return ok(
        returned=surface._scrub(_doc(answers)),
        sources=surface._scrub(_doc(_sources_of(surface.world))),
        **(extra or {}),
    )


BAD = {"width": 64, "height": 48}
SECOND = {"fx": 41.0}

_SCANS = ({"frame": "lidar_flu", "name": "scans"},)

SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "source-register-scans",
        "project",
        "source_register_points",
        {"registrations": [*_SCANS]},
        ALL,
    ),
    Scenario(
        "source-register-scans-again-with-another-frame-and-name",
        "project",
        "source_register_points",
        {
            "registrations": [
                {"frame": "lidar_flu", "name": "scans"},
                {"frame": "camera_rdf", "name": "front-lidar"},
            ]
        },
        ALL,
    ),
    Scenario(
        "source-register-scans-into-an-unknown-project",
        "project",
        "source_register_points",
        {"registrations": [*_SCANS], "project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "source-register-scans-with-a-blank-name",
        "project",
        "source_register_points",
        {"registrations": [{"frame": "lidar_flu", "name": "  "}]},
        ALL,
        refusal="INVALID_NAME",
    ),
    Scenario("source-list-images-and-scans", "open", "source_list", {}, ALL, prepare=with_scans),
    Scenario(
        "source-list-unknown-project",
        "open",
        "source_list",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "source-get-images", "open", "source_get", {}, ("sdk", "rest", "cli"), prepare=named_source
    ),
    Scenario(
        "source-get-unknown",
        "open",
        "source_get",
        {"source": "unknown"},
        ("sdk", "rest", "cli"),
        refusal="SOURCE_NOT_FOUND",
    ),
)


class _Calibration:
    """The six calibration verbs, written once over what each surface does with one request."""

    def _calibrated(
        self: Any, op: str, target: str, one: int | str | None, stated: dict[str, Any] | None
    ) -> Outcome:
        answered = self._calibration_call(op, target, ref(self.world, one), stated)
        if "refused" in answered:
            return answered
        stored = (
            answered
            if op == "get"
            else self._calibration_call("get", target, ref(self.world, one), None)
        )
        if "refused" in stored:
            return stored
        return ok(
            answered=self._scrub(answered) if op != "clear" else self._scrub(stored),
            stored=self._scrub(stored),
        )

    def calibration_source_get(self, source: str = "source") -> Outcome:
        return self._calibrated("get", "source", source, None)

    def calibration_source_set(
        self, calibration: dict[str, Any], source: str = "source"
    ) -> Outcome:
        return self._calibrated("set", "source", source, calibration)

    def calibration_source_clear(self, source: str = "source") -> Outcome:
        return self._calibrated("clear", "source", source, None)

    def calibration_asset_get(self, asset: int | str | None = 0) -> Outcome:
        return self._calibrated("get", "asset", asset, None)

    def calibration_asset_set(
        self, calibration: dict[str, Any], asset: int | str | None = 0
    ) -> Outcome:
        return self._calibrated("set", "asset", asset, calibration)

    def calibration_asset_clear(self, asset: int | str | None = 0) -> Outcome:
        return self._calibrated("clear", "asset", asset, None)


def _stated(**kwargs: Any) -> dict[str, Any]:
    return calibration_document(**kwargs)


_FIRST = with_calibration()

SCENARIOS += (
    Scenario(
        "calibration-source-none", "open", "calibration_source_get", {}, ALL, prepare=named_source
    ),
    Scenario(
        "calibration-source-stated", "open", "calibration_source_get", {}, ALL, prepare=_FIRST
    ),
    Scenario(
        "calibration-source-get-unknown",
        "open",
        "calibration_source_get",
        {"source": "unknown"},
        ALL,
        refusal="SOURCE_NOT_FOUND",
    ),
    Scenario(
        "calibration-source-set",
        "open",
        "calibration_source_set",
        {"calibration": _stated()},
        ALL,
        prepare=named_source,
    ),
    Scenario(
        "calibration-source-set-measured-at-another-size",
        "open",
        "calibration_source_set",
        {"calibration": _stated(**BAD)},
        ALL,
        prepare=named_source,
        refusal="CALIBRATION_RESOLUTION_MISMATCH",
    ),
    Scenario(
        "calibration-source-set-on-scans",
        "open",
        "calibration_source_set",
        {"calibration": _stated(), "source": "scans"},
        ALL,
        prepare=with_scans,
        refusal="CALIBRATION_NOT_APPLICABLE",
    ),
    Scenario(
        "calibration-source-set-unknown",
        "open",
        "calibration_source_set",
        {"calibration": _stated(), "source": "unknown"},
        ALL,
        refusal="SOURCE_NOT_FOUND",
    ),
    Scenario(
        "calibration-source-replace-under-a-3d-label",
        "open",
        "calibration_source_set",
        {"calibration": _stated(**SECOND)},
        ALL,
        prepare=with_3d_label(_FIRST),
        refusal="CALIBRATION_IN_USE",
    ),
    Scenario(
        "calibration-source-clear",
        "open",
        "calibration_source_clear",
        {},
        ALL,
        prepare=_FIRST,
    ),
    Scenario(
        "calibration-source-clear-under-a-3d-label",
        "open",
        "calibration_source_clear",
        {},
        ALL,
        prepare=with_3d_label(_FIRST),
        refusal="CALIBRATION_IN_USE",
    ),
    Scenario(
        "calibration-source-clear-unknown",
        "open",
        "calibration_source_clear",
        {"source": "unknown"},
        ALL,
        refusal="SOURCE_NOT_FOUND",
    ),
    Scenario(
        "calibration-asset-inherits", "open", "calibration_asset_get", {}, ALL, prepare=_FIRST
    ),
    Scenario(
        "calibration-asset-override-beats-the-source",
        "open",
        "calibration_asset_get",
        {},
        ALL,
        prepare=lambda w: (_FIRST(w), with_override(**SECOND)(w)),
    ),
    Scenario(
        "calibration-asset-get-unknown",
        "open",
        "calibration_asset_get",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "calibration-asset-set", "open", "calibration_asset_set", {"calibration": _stated()}, ALL
    ),
    Scenario(
        "calibration-asset-override-another-asset-untouched",
        "open",
        "calibration_asset_set",
        {"calibration": _stated(**SECOND), "asset": 1},
        ALL,
        prepare=_FIRST,
    ),
    Scenario(
        "calibration-asset-set-measured-at-another-size",
        "open",
        "calibration_asset_set",
        {"calibration": _stated(**BAD)},
        ALL,
        refusal="CALIBRATION_RESOLUTION_MISMATCH",
    ),
    Scenario(
        "calibration-asset-set-on-a-scan",
        "open",
        "calibration_asset_set",
        {"calibration": _stated(), "asset": "scan-0"},
        ALL,
        prepare=with_scans,
        refusal="CALIBRATION_NOT_APPLICABLE",
    ),
    Scenario(
        "calibration-asset-set-unknown",
        "open",
        "calibration_asset_set",
        {"calibration": _stated(), "asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "calibration-asset-override-under-a-3d-label",
        "open",
        "calibration_asset_set",
        {"calibration": _stated(**SECOND)},
        ALL,
        prepare=with_3d_label(_FIRST),
        refusal="CALIBRATION_IN_USE",
    ),
    Scenario(
        "calibration-asset-clear-falls-back-to-the-source",
        "open",
        "calibration_asset_clear",
        {},
        ALL,
        prepare=lambda w: (_FIRST(w), with_override(**SECOND)(w)),
    ),
    Scenario(
        "calibration-asset-clear-under-a-3d-label",
        "open",
        "calibration_asset_clear",
        {},
        ALL,
        prepare=with_3d_label(lambda w: (named_source(w), with_override()(w))),
        refusal="CALIBRATION_IN_USE",
    ),
    Scenario(
        "calibration-asset-clear-unknown",
        "open",
        "calibration_asset_clear",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
)


SCENARIOS += runs.SCENARIOS


def name_attempt(world: World) -> None:
    _name_source(world)
    with WorkspaceService.open(world.root) as workspace:
        (job,) = IngestService(workspace).list(world.named["source"])
    world.named["attempt"] = job.id


SCENARIOS += (
    Scenario(
        "ingest-profile",
        "open",
        "ingest_profile",
        {},
        ALL,
        expected={"items.recorded": True, "items.new": 3, "kind": "ingest_job"},
        prepare=name_attempt,
    ),
    Scenario(
        "ingest-profile-of-no-attempt",
        "open",
        "ingest_profile",
        {"attempt": "unknown"},
        ALL,
        refusal="INGEST_JOB_NOT_FOUND",
    ),
    Scenario(
        "ingest-inputs-page",
        "open",
        "ingest_inputs",
        {"outcome": "new", "limit": 2, "offset": 1},
        ALL,
        expected={"total": 3, "recorded": True},
        prepare=name_attempt,
    ),
    Scenario(
        "ingest-inputs-of-no-attempt",
        "open",
        "ingest_inputs",
        {"attempt": "unknown"},
        ALL,
        refusal="INGEST_JOB_NOT_FOUND",
    ),
    Scenario(
        "batch-profile",
        "open",
        "batch_profile",
        {},
        ALL,
        expected={"batch.assets": 3, "labels.unreviewed": 3, "diversity": None},
        prepare=name_attempt,
    ),
    Scenario(
        "batch-profile-with-vectors-asked",
        "open",
        "batch_profile",
        {"model": "curated", "max_samples": 1},
        ALL,
        expected={"diversity.status": "missing", "diversity.missing": 3},
        prepare=name_attempt,
    ),
    Scenario(
        "batch-profile-of-no-batch",
        "open",
        "batch_profile",
        {"batch": "unknown"},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
)


def _batch_ref(world: World, batch: str) -> UUID:
    if batch == "unknown":
        return uuid4()
    assert world.batch_id is not None
    return world.batch_id


def _profiled(surface: Any, document: dict[str, Any]) -> Outcome:
    """Without the revisions, digests over ids each workspace draws afresh."""
    if "revision" in document:
        document = {k: v for k, v in document.items() if k != "revision"}
        for part in ("pixels", "diversity"):
            if document[part] is not None:
                document[part] = {k: v for k, v in document[part].items() if k != "revision"}
    return ok(**surface._scrub(document))


class SdkVerbs(_Calibration, runs.SdkRuns):
    def _calibration_call(
        self: Any, op: str, target: str, one: UUID, stated: dict[str, Any] | None
    ) -> Any:
        def act(ws: WorkspaceService) -> Any:
            service = CalibrationService(ws)
            pid = self.world.project_id
            document = None if stated is None else Calibration.model_validate(stated)
            if target == "source":
                if op == "get":
                    return plain(wire.source_calibration(one, service.source_calibration(one)))
                if op == "set":
                    done = service.set_source_calibration(one, document)
                else:
                    done = service.clear_source_calibration(one)
                return plain(wire.source_calibration(done.id, done.calibration))
            if op == "get":
                found = service.asset_calibration(pid, one)
            elif op == "set":
                found = service.set_asset_calibration(pid, one, document)
            else:
                found = service.clear_asset_calibration(pid, one)
            return plain(wire.asset_calibration(found))

        return self._try(act)

    def source_register_points(
        self, registrations: list[dict[str, str]], *, project: str | None = None
    ) -> Outcome:
        directory = write_scans(self.scratch / "scans")

        def act(ws: WorkspaceService) -> Outcome:
            answers = [
                plain(
                    wire.source(
                        SourceService(ws).register_point_clouds(
                            project_ref(self.world, project),
                            directory,
                            frame=ScanFrame(one["frame"]),
                            display_name=one["name"],
                        )
                    )
                )
                for one in registrations
            ]
            return _registered(self, answers)

        return self._try(act)

    def ingest_profile(self, attempt: str = "attempt") -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = IngestProfileService(ws).attempt(ref(self.world, attempt))
            return _profiled(self, plain(wire_profile.attempt_profile(found)))

        return self._try(act)

    def ingest_inputs(
        self, attempt: str = "attempt", outcome: str | None = None, limit: int = 50, offset: int = 0
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = IngestProfileService(ws).inputs(
                ref(self.world, attempt),
                outcome=None if outcome is None else IngestEntryOutcome(outcome),
                limit=limit,
                offset=offset,
            )
            return _profiled(self, plain(wire_profile.input_page(found)))

        return self._try(act)

    def batch_profile(
        self, batch: str = "batch", model: str | None = None, max_samples: int = 5
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = IngestProfileService(ws).batch(
                _batch_ref(self.world, batch),
                model=None if model is None else workspace_embedder(ws).model,
                max_samples=max_samples,
            )
            return _profiled(self, plain(wire_profile.batch_profile(found)))

        return self._try(act)

    def source_list(self, *, project: str | None = None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = SourceService(ws).list(project_ref(self.world, project))
            return ok(page=self._scrub(_doc(plain(wire.page([wire.source(s) for s in found])))))

        return self._try(act)

    def source_get(self, source: str = "source") -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = SourceService(ws).get(ref(self.world, source))
            return ok(source=self._scrub(_doc(plain(wire.source(found)))))

        return self._try(act)


class RestVerbs(_Calibration, runs.RestRuns):
    def _calibration_call(
        self: Any, op: str, target: str, one: UUID, stated: dict[str, Any] | None
    ) -> Any:
        url = (
            f"/sources/{one}/calibration"
            if target == "source"
            else f"/projects/{self.world.project_id}/assets/{one}/calibration"
        )
        if op == "get":
            return self._answer(self.client.get(url), 200)
        if op == "set":
            return self._answer(self.client.put(url, json=stated), 200)
        return self._answer(self.client.delete(url), 204)

    def source_register_points(
        self, registrations: list[dict[str, str]], *, project: str | None = None
    ) -> Outcome:
        directory = write_scans(self.scratch / "scans")
        parts = [
            ("files", (path.name, path.read_bytes(), "application/octet-stream"))
            for path in sorted(directory.iterdir())
        ]
        answers = []
        for one in registrations:
            answer = self._answer(
                self.client.post(
                    f"/projects/{project_ref(self.world, project)}/sources/point-clouds",
                    files=parts,
                    data={"frame": one["frame"], "name": one["name"]},
                ),
                201,
            )
            if "refused" in answer:
                return answer
            answers.append(answer)
        return _registered(self, answers)

    def ingest_profile(self, attempt: str = "attempt") -> Outcome:
        url = f"/ingest-attempts/{ref(self.world, attempt)}/profile"
        answer = self._answer(self.client.get(url), 200)
        return self._fold(answer, lambda one: _profiled(self, one))

    def ingest_inputs(
        self, attempt: str = "attempt", outcome: str | None = None, limit: int = 50, offset: int = 0
    ) -> Outcome:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if outcome is not None:
            params["outcome"] = outcome
        url = f"/ingest-attempts/{ref(self.world, attempt)}/inputs"
        answer = self._answer(self.client.get(url, params=params), 200)
        return self._fold(answer, lambda one: _profiled(self, one))

    def batch_profile(
        self, batch: str = "batch", model: str | None = None, max_samples: int = 5
    ) -> Outcome:
        params: dict[str, Any] = {"max_samples": max_samples}
        if model is not None:
            params["embedding_model"] = AnalyticsEmbeddingModel(model).value
        url = f"/batches/{_batch_ref(self.world, batch)}/profile"
        answer = self._answer(self.client.get(url, params=params), 200)
        return self._fold(answer, lambda one: _profiled(self, one))

    def source_list(self, *, project: str | None = None) -> Outcome:
        answer = self._answer(
            self.client.get(f"/projects/{project_ref(self.world, project)}/sources"), 200
        )
        return self._fold(answer, lambda page: ok(page=self._scrub(_doc(page))))

    def source_get(self, source: str = "source") -> Outcome:
        answer = self._answer(self.client.get(f"/sources/{ref(self.world, source)}"), 200)
        return self._fold(answer, lambda one: ok(source=self._scrub(_doc(one))))


class CliVerbs(_Calibration):
    def _calibration_call(
        self: Any, op: str, target: str, one: UUID, stated: dict[str, Any] | None
    ) -> Any:
        flag = ["--source", str(one)] if target == "source" else ["--asset", str(one)]
        argv = ["calibration", "show" if op == "get" else op, "--project", PROJECT, *flag]
        if op == "set":
            document = self.scratch / "calibration.json"
            document.write_text(json.dumps(stated), encoding="utf-8")
            argv = ["calibration", "set", str(document), "--project", PROJECT, *flag]
        code, body = self._run(*argv)
        return self._fold(code, body, lambda found: found)

    def source_register_points(
        self, registrations: list[dict[str, str]], *, project: str | None = None
    ) -> Outcome:
        directory = write_scans(self.scratch / "scans")
        answers = []
        for one in registrations:
            code, body = self._run(
                "ingest",
                str(directory),
                "--project",
                str(project_ref(self.world, project)) if project else PROJECT,
                "--point-clouds",
                one["frame"],
                "--source-name",
                one["name"],
            )
            answer = self._fold(code, body, lambda found: found["source"])
            if "refused" in answer:
                return answer
            answers.append(answer)
        return _registered(self, answers)

    def ingest_profile(self, attempt: str = "attempt") -> Outcome:
        code, body = self._run("source", "ingest-profile", str(ref(self.world, attempt)))
        return self._fold(code, body, lambda one: _profiled(self, one))

    def ingest_inputs(
        self, attempt: str = "attempt", outcome: str | None = None, limit: int = 50, offset: int = 0
    ) -> Outcome:
        argv = ["source", "ingest-inputs", str(ref(self.world, attempt))]
        argv += ["--limit", str(limit), "--offset", str(offset)]
        if outcome is not None:
            argv += ["--outcome", outcome]
        code, body = self._run(*argv)
        return self._fold(code, body, lambda one: _profiled(self, one))

    def batch_profile(
        self, batch: str = "batch", model: str | None = None, max_samples: int = 5
    ) -> Outcome:
        argv = ["batch", "profile", str(_batch_ref(self.world, batch))]
        argv += ["--max-samples", str(max_samples)]
        if model is not None:
            argv += ["--model", model]
        code, body = self._run(*argv)
        return self._fold(code, body, lambda one: _profiled(self, one))

    def source_list(self, *, project: str | None = None) -> Outcome:
        code, body = self._run(
            "source", "list", str(project_ref(self.world, project)) if project else PROJECT
        )
        return self._fold(code, body, lambda page: ok(page=self._scrub(_doc(page))))

    def source_get(self, source: str = "source") -> Outcome:
        code, body = self._run("source", "show", PROJECT, str(ref(self.world, source)))
        return self._fold(code, body, lambda one: ok(source=self._scrub(_doc(one))))


class McpVerbs(_Calibration):
    def _calibration_call(
        self: Any, op: str, target: str, one: UUID, stated: dict[str, Any] | None
    ) -> Any:
        target_key = "source_id" if target == "source" else "asset_id"
        extra = {"calibration": stated} if op == "set" else {}
        return self._fold(
            f"{op}_calibration",
            lambda found: found,
            project=PROJECT,
            **{target_key: str(one)},
            **extra,
        )

    def source_register_points(
        self, registrations: list[dict[str, str]], *, project: str | None = None
    ) -> Outcome:
        directory = write_scans(self.scratch / "scans")
        answers = []
        for one in registrations:
            answer = self._fold(
                "ingest",
                lambda found: found["source"],
                project=str(project_ref(self.world, project)) if project else PROJECT,
                path=str(directory),
                frame=one["frame"],
                source_name=one["name"],
            )
            if "refused" in answer:
                return answer
            answers.append(answer)
        return _registered(self, answers)

    def ingest_profile(self, attempt: str = "attempt") -> Outcome:
        return self._fold(
            "get_ingest_profile",
            lambda one: _profiled(self, one),
            attempt_id=str(ref(self.world, attempt)),
        )

    def ingest_inputs(
        self, attempt: str = "attempt", outcome: str | None = None, limit: int = 50, offset: int = 0
    ) -> Outcome:
        return self._fold(
            "list_ingest_inputs",
            lambda one: _profiled(self, one),
            attempt_id=str(ref(self.world, attempt)),
            outcome=outcome,
            limit=limit,
            offset=offset,
        )

    def batch_profile(
        self, batch: str = "batch", model: str | None = None, max_samples: int = 5
    ) -> Outcome:
        return self._fold(
            "get_batch_profile",
            lambda one: _profiled(self, one),
            batch_id=str(_batch_ref(self.world, batch)),
            embedding_model=model,
            max_samples=max_samples,
        )

    def source_list(self, *, project: str | None = None) -> Outcome:
        return self._fold(
            "list_sources",
            lambda page: ok(page=self._scrub(_doc(page))),
            project=str(project_ref(self.world, project)) if project else PROJECT,
        )
