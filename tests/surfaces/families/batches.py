"""Behavioral parity scenarios for the `batches` operation family (#1627)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

from tests.surfaces._scenario import ALL, NO_MCP, Scenario
from tests.surfaces._surfaces import Outcome, ok, plain
from tests.surfaces._world import LANE, PROJECT, SIGN, World, _label

from visionset import wire
from visionset.kernel.domain import (
    Annotation,
    AssetProgress,
    AssetSort,
    BboxGeometry,
    BySize,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    JobService,
    SchemaService,
    WorkspaceService,
)

_EXTRAS = ("jobs", "started", "promoted", "jobs_completed", "changed")
"""Fields a surface adds around the batch document; each is compared on its own."""


def _target(world: World, target: str) -> UUID:
    if target == "unknown":
        return uuid4()
    found = {"batch": world.batch_id, "draft": world.draft_id}.get(target) or world.named[target]
    return found


def _normal_batch(document: dict[str, Any]) -> dict[str, Any]:
    # MCP lists `delete` only when delete_batch is registered (docs/content/mcp.md,
    # "Actions with no matching tool"); the other surfaces list it, so it is dropped everywhere.
    actions = [a for a in document["allowed_actions"] if a != "delete"]
    kept = {k: v for k, v in document.items() if k not in _EXTRAS}
    return {**kept, "allowed_actions": actions}


def _normal_asset(document: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in document.items() if k != "ingested_at"}


def _normal_job(document: dict[str, Any]) -> dict[str, Any]:
    return dict(document)


def _sdk_batch(ws: WorkspaceService, batch: Any) -> dict[str, Any]:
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


def _sdk_jobs(ws: WorkspaceService, batch: Any) -> list[dict[str, Any]]:
    runs = JobService(ws).pre_label_runs()
    return [
        plain(wire.job(j, batch_id=batch.id, batch_state=batch.state, pre_labeled=runs.get(j.id)))
        for j in BatchService(ws).jobs(batch.id)
    ]


def _stored_in(ws: WorkspaceService, world: World, batch_id: UUID) -> dict[str, Any]:
    batches = BatchService(ws)
    batch = batches.get(batch_id)
    trunk = DatasetService(ws).promoted_asset_ids(batch.project_id)
    return {
        "state": batch.state.value,
        "schema_version": batch.schema_version,
        "parent": None if batch.parent_batch_id is None else str(batch.parent_batch_id),
        "members": [str(one) for one in batch.asset_ids],
        "jobs": [
            {
                "id": str(job.id),
                "state": job.state.value,
                "progress": [[str(a), p.value] for a, p in job.progress.items()],
            }
            for job in batches.jobs(batch_id)
        ],
        "trunk": [str(a) for a in world.assets if a in trunk],
    }


def _stored(world: World, batch_id: UUID) -> dict[str, Any]:
    with WorkspaceService.open(world.root) as ws:
        return _stored_in(ws, world, batch_id)


def _moved(driver: Any, document: dict[str, Any], **extra: Any) -> Outcome:
    fields = {
        "batch": _normal_batch(document),
        "stored": _stored(driver.world, UUID(document["id"])),
        **extra,
    }
    return ok(**driver._scrub(fields))


def _read(driver: Any, document: dict[str, Any], jobs: list[dict[str, Any]]) -> Outcome:
    fields = {"batch": _normal_batch(document), "jobs": [_normal_job(j) for j in jobs]}
    return ok(**driver._scrub(fields))


def _listing(driver: Any, items: list[dict[str, Any]], total: int, normal: Any) -> Outcome:
    return ok(**driver._scrub({"items": [normal(one) for one in items], "total": total}))


def _promoted(driver: Any, page: dict[str, Any], batch_id: UUID) -> Outcome:
    fields = {
        "items": [_normal_asset(one) for one in page["items"]],
        "total": page["total"],
        "stored": _stored(driver.world, batch_id),
    }
    return ok(**driver._scrub(fields))


def _refusal(answer: Any) -> bool:
    return "ok" in answer or "refused" in answer


def _page_of(
    world: World,
    *,
    target: str,
    progress: list[str] | None,
    sort: str,
    limit: int | None,
    offset: int,
    job: str | None,
) -> dict[str, Any]:
    job_id = {None: None, "own": world.job_id}.get(job) or (uuid4() if job else None)
    return {
        "batch": _target(world, target),
        "progress": progress,
        "sort": sort,
        "limit": limit,
        "offset": offset,
        "job": job_id,
    }


class SdkVerbs:
    world: Any
    _scrub: Any
    _ids: Any
    _try: Any

    def batch_list(self, project: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            project_id = uuid4() if project == "unknown" else self.world.project_id
            found = BatchService(ws).list(project_id)
            docs = [_sdk_batch(ws, b) for b in found]
            return _listing(self, docs, len(docs), _normal_batch)

        return self._try(act)

    def batch_show(self, target: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            batch = BatchService(ws).get(_target(self.world, target))
            return _read(self, _sdk_batch(ws, batch), _sdk_jobs(ws, batch))

        return self._try(act)

    def _sdk_move(self, move: Callable[[WorkspaceService], Any], **extra: Any) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            return _moved(self, _sdk_batch(ws, move(ws)), **extra)

        return self._try(act)

    def batch_approve(self, target: str, jobs_of: int | None) -> Outcome:
        partition = None if jobs_of is None else BySize(size=jobs_of)
        return self._sdk_move(
            lambda ws: BatchService(ws).approve(_target(self.world, target), partition)
        )

    def batch_approval_start(self, target: str) -> Outcome:
        def move(ws: WorkspaceService) -> Any:
            batches = BatchService(ws)
            approved = batches.approve(_target(self.world, target))
            return batches.start(approved.id)

        return self._sdk_move(move)

    def batch_start(self, target: str) -> Outcome:
        return self._sdk_move(lambda ws: BatchService(ws).start(_target(self.world, target)))

    def batch_repin(self, target: str, allow_destructive: bool) -> Outcome:
        return self._sdk_move(
            lambda ws: BatchService(ws).repin(
                _target(self.world, target),
                allow_destructive=allow_destructive,
            )
        )

    def batch_complete(self, target: str, promote: bool) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            completed = BatchService(ws).complete(_target(self.world, target))
            entered = DatasetService(ws).promote(completed.id) if promote else []
            return _moved(self, _sdk_batch(ws, completed), promoted=len(entered))

        return self._try(act)

    def batch_finish(self, target: str, promote: bool) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            finished = BatchService(ws).finish(_target(self.world, target))
            entered = DatasetService(ws).promote(finished.batch.id) if promote else []
            return _moved(
                self,
                _sdk_batch(ws, finished.batch),
                promoted=len(entered),
                jobs_completed=finished.jobs_completed,
            )

        return self._try(act)

    def batch_correct(self, target: str, name: str, assets: list[int | None] | None) -> Outcome:
        ids = [] if assets is None else self._ids(assets)
        return self._sdk_move(
            lambda ws: BatchService(ws).create_correction(_target(self.world, target), name, ids)
        )

    def batch_jobs(self, target: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            batch = BatchService(ws).get(_target(self.world, target))
            jobs = _sdk_jobs(ws, batch)
            return _listing(self, jobs, len(jobs), _normal_job)

        return self._try(act)

    def batch_assets(
        self,
        target: str,
        progress: list[str] | None,
        sort: str,
        limit: int | None,
        offset: int,
        job: str | None,
    ) -> Outcome:
        want = _page_of(
            self.world,
            target=target,
            progress=progress,
            sort=sort,
            limit=limit,
            offset=offset,
            job=job,
        )

        def act(ws: WorkspaceService) -> Outcome:
            batches = BatchService(ws)
            batch = batches.get(want["batch"])
            placed, total = batches.asset_page(
                want["batch"],
                job=want["job"],
                progress=None if progress is None else frozenset(map(AssetProgress, progress)),
                sort=AssetSort(sort),
                limit=limit,
                offset=offset,
            )
            items = [
                plain(
                    wire.batch_asset(
                        one.asset,
                        job_id=one.job_id,
                        job_state=one.job_state,
                        progress=one.progress,
                        batch_state=batch.state,
                        summary=one.summary,
                        observed=one.observed,
                        bulk_confirmed=one.bulk_confirmed,
                    )
                )
                for one in placed
            ]
            return _listing(self, items, total, _normal_asset)

        return self._try(act)

    def batch_promote(self, target: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            batch_id = _target(self.world, target)
            entered = DatasetService(ws).promote(batch_id)
            items = [_normal_asset(plain(wire.asset(a))) for a in entered]
            return ok(
                **self._scrub(
                    {
                        "items": items,
                        "total": len(items),
                        "stored": _stored_in(ws, self.world, batch_id),
                    }
                )
            )

        return self._try(act)


def _query(**fields: Any) -> dict[str, Any]:
    return {
        k: [str(x) for x in v] if isinstance(v, list) else v
        for k, v in fields.items()
        if v is not None
    }


class RestVerbs:
    world: Any
    _scrub: Any
    _ids: Any
    _answer: Any
    client: Any

    def _rest_batch(self, answer: Any, **extra: Any) -> Outcome:
        if _refusal(answer):
            return answer
        return _moved(self, answer, **extra)

    def _rest_post(self, target: str, action: str, status: int = 200, **kwargs: Any) -> Any:
        batch_id = _target(self.world, target)
        return self._answer(self.client.post(f"/batches/{batch_id}/{action}", **kwargs), status)

    def batch_list(self, project: str) -> Outcome:
        project_id = uuid4() if project == "unknown" else self.world.project_id
        answer = self._answer(self.client.get(f"/projects/{project_id}/batches"), 200)
        if _refusal(answer):
            return answer
        return _listing(self, answer["items"], answer["total"], _normal_batch)

    def batch_show(self, target: str) -> Outcome:
        batch_id = _target(self.world, target)
        answer = self._answer(self.client.get(f"/batches/{batch_id}"), 200)
        if _refusal(answer):
            return answer
        # REST serves a batch's jobs on their own route; the CLI and MCP embed them.
        jobs = self._answer(self.client.get(f"/batches/{batch_id}/jobs"), 200)
        return _read(self, answer, jobs["items"])

    def batch_approve(self, target: str, jobs_of: int | None) -> Outcome:
        body = None if jobs_of is None else {"partition": {"kind": "by_size", "size": jobs_of}}
        return self._rest_batch(self._rest_post(target, "approve", json=body))

    def batch_approval_start(self, target: str) -> Outcome:
        approved = self._rest_post(target, "approve")
        if _refusal(approved):
            return approved
        return self._rest_batch(self._rest_post(target, "start"))

    def batch_start(self, target: str) -> Outcome:
        return self._rest_batch(self._rest_post(target, "start"))

    def batch_repin(self, target: str, allow_destructive: bool) -> Outcome:
        return self._rest_batch(
            self._rest_post(target, "repin", params={"allow_destructive": allow_destructive})
        )

    def _rest_then_promote(
        self, target: str, closed: dict[str, Any], promote: bool
    ) -> tuple[dict[str, Any], int] | Outcome:
        if not promote:
            return closed, 0
        promoted = self._rest_post(target, "promote")
        if _refusal(promoted):
            return promoted
        # REST has no composed promote: the batch is read again so its document, like the CLI's
        # and MCP's, is the one after the dataset took the assets.
        batch_id = _target(self.world, target)
        return self.client.get(f"/batches/{batch_id}").json(), promoted["total"]

    def batch_complete(self, target: str, promote: bool) -> Outcome:
        answer = self._rest_post(target, "complete")
        if _refusal(answer):
            return answer
        then = self._rest_then_promote(target, answer, promote)
        if isinstance(then, dict):
            return then
        return _moved(self, then[0], promoted=then[1])

    def batch_finish(self, target: str, promote: bool) -> Outcome:
        answer = self._rest_post(target, "finish")
        if _refusal(answer):
            return answer
        then = self._rest_then_promote(target, answer["batch"], promote)
        if isinstance(then, dict):
            return then
        return _moved(self, then[0], promoted=then[1], jobs_completed=answer["jobs_completed"])

    def batch_correct(self, target: str, name: str, assets: list[int | None] | None) -> Outcome:
        ids = [] if assets is None else self._ids(assets)
        return self._rest_batch(
            self._rest_post(
                target,
                "corrections",
                201,
                json={"name": name, "asset_ids": [str(i) for i in ids]},
            )
        )

    def batch_jobs(self, target: str) -> Outcome:
        batch_id = _target(self.world, target)
        answer = self._answer(self.client.get(f"/batches/{batch_id}/jobs"), 200)
        if _refusal(answer):
            return answer
        return _listing(self, answer["items"], answer["total"], _normal_job)

    def batch_assets(
        self,
        target: str,
        progress: list[str] | None,
        sort: str,
        limit: int | None,
        offset: int,
        job: str | None,
    ) -> Outcome:
        want = _page_of(
            self.world,
            target=target,
            progress=progress,
            sort=sort,
            limit=limit,
            offset=offset,
            job=job,
        )
        params = _query(progress=progress, sort=sort, limit=limit, offset=offset, job=want["job"])
        response = self.client.get(f"/batches/{want['batch']}/assets", params=params)
        answer = self._answer(response, 200)
        if _refusal(answer):
            return answer
        return _listing(self, answer["items"], answer["total"], _normal_asset)

    def batch_promote(self, target: str) -> Outcome:
        batch_id = _target(self.world, target)
        answer = self._rest_post(target, "promote")
        if _refusal(answer):
            return answer
        return _promoted(self, answer, batch_id)


class CliVerbs:
    world: Any
    _scrub: Any
    _ids: Any
    _run: Any
    _fold: Any

    def _cli_batch(self, argv: list[str], pick: Callable[[Any], Any] = lambda b: b) -> Outcome:
        code, body = self._run(*argv)
        return self._fold(code, body, lambda b: _moved(self, pick(b)))

    def batch_list(self, project: str) -> Outcome:
        code, body = self._run(
            "batch", "list", "--project", "no-such-project" if project == "unknown" else PROJECT
        )
        return self._fold(
            code, body, lambda b: _listing(self, b["items"], b["total"], _normal_batch)
        )

    def batch_show(self, target: str) -> Outcome:
        code, body = self._run("batch", "show", str(_target(self.world, target)))
        return self._fold(code, body, lambda b: _read(self, b, b["jobs"]))

    def batch_approve(self, target: str, jobs_of: int | None) -> Outcome:
        flags = [] if jobs_of is None else ["--jobs-of", str(jobs_of)]
        return self._cli_batch(["batch", "approve", str(_target(self.world, target)), *flags])

    def batch_approval_start(self, target: str) -> Outcome:
        return self._cli_batch(["batch", "approve", str(_target(self.world, target)), "--start"])

    def batch_start(self, target: str) -> Outcome:
        return self._cli_batch(["batch", "start", str(_target(self.world, target))])

    def batch_repin(self, target: str, allow_destructive: bool) -> Outcome:
        flags = ["--allow-destructive"] if allow_destructive else []
        return self._cli_batch(["batch", "repin", str(_target(self.world, target)), *flags])

    def batch_complete(self, target: str, promote: bool) -> Outcome:
        flags = ["--promote"] if promote else []
        code, body = self._run("batch", "complete", str(_target(self.world, target)), *flags)

        def shape(found: dict[str, Any]) -> Outcome:
            if promote:
                return _moved(self, found["batch"], promoted=found["promoted"]["total"])
            return _moved(self, found, promoted=0)

        return self._fold(code, body, shape)

    def batch_finish(self, target: str, promote: bool) -> Outcome:
        flags = ["--promote"] if promote else []
        code, body = self._run("batch", "finish", str(_target(self.world, target)), *flags)
        return self._fold(
            code,
            body,
            lambda found: _moved(
                self,
                found["batch"],
                promoted=found["promoted"]["total"] if promote else 0,
                jobs_completed=found["jobs_completed"],
            ),
        )

    def batch_correct(self, target: str, name: str, assets: list[int | None] | None) -> Outcome:
        ids = [] if assets is None else self._ids(assets)
        flags = [f"--asset={one}" for one in ids]
        return self._cli_batch(
            ["batch", "correct", str(_target(self.world, target)), "--name", name, *flags]
        )

    def batch_jobs(self, target: str) -> Outcome:
        code, body = self._run("job", "list", "--batch", str(_target(self.world, target)))
        return self._fold(code, body, lambda b: _listing(self, b["items"], b["total"], _normal_job))

    def batch_assets(
        self,
        target: str,
        progress: list[str] | None,
        sort: str,
        limit: int | None,
        offset: int,
        job: str | None,
    ) -> Outcome:
        want = _page_of(
            self.world,
            target=target,
            progress=progress,
            sort=sort,
            limit=limit,
            offset=offset,
            job=job,
        )
        flags = [f"--progress={p}" for p in progress or []]
        flags += ["--sort", sort, "--offset", str(offset)]
        if limit is not None:
            flags += ["--limit", str(limit)]
        if want["job"] is not None:
            flags += ["--job", str(want["job"])]
        code, body = self._run("batch", "assets", str(want["batch"]), *flags)
        return self._fold(
            code, body, lambda b: _listing(self, b["items"], b["total"], _normal_asset)
        )

    def batch_promote(self, target: str) -> Outcome:
        batch_id = _target(self.world, target)
        code, body = self._run("batch", "promote", str(batch_id))
        return self._fold(
            code,
            body,
            lambda found: _promoted(self, found, batch_id),
        )


class McpVerbs:
    world: Any
    _scrub: Any
    _ids: Any
    _fold: Any

    def _mcp_batch(self, tool: str, target: str, **arguments: Any) -> Outcome:
        batch_id = str(_target(self.world, target))
        return self._fold(tool, lambda body: _moved(self, body), batch_id=batch_id, **arguments)

    def batch_list(self, project: str) -> Outcome:
        return self._fold(
            "list_batches",
            lambda b: _listing(self, b["items"], b["total"], _normal_batch),
            project="no-such-project" if project == "unknown" else PROJECT,
        )

    def batch_show(self, target: str) -> Outcome:
        return self._fold(
            "get_batch",
            lambda b: _read(self, b, b["jobs"]),
            batch_id=str(_target(self.world, target)),
        )

    def batch_approve(self, target: str, jobs_of: int | None) -> Outcome:
        arguments = {} if jobs_of is None else {"jobs_of": jobs_of}
        return self._mcp_batch("approve_batch", target, **arguments)

    def batch_approval_start(self, target: str) -> Outcome:
        return self._mcp_batch("approve_batch", target, start=True)

    def batch_start(self, target: str) -> Outcome:
        return self._mcp_batch("start_batch", target)

    def batch_repin(self, target: str, allow_destructive: bool) -> Outcome:
        return self._mcp_batch("repin_batch", target, allow_destructive=allow_destructive)

    def batch_complete(self, target: str, promote: bool) -> Outcome:
        return self._fold(
            "complete_batch",
            lambda b: _moved(self, b, promoted=b["promoted"]),
            batch_id=str(_target(self.world, target)),
            promote=promote,
        )

    def batch_finish(self, target: str, promote: bool) -> Outcome:
        return self._fold(
            "finish_batch",
            lambda b: _moved(self, b, promoted=b["promoted"], jobs_completed=b["jobs_completed"]),
            batch_id=str(_target(self.world, target)),
            promote=promote,
        )

    def batch_correct(self, target: str, name: str, assets: list[int | None] | None) -> Outcome:
        arguments: dict[str, Any] = {"name": name}
        if assets is not None:
            arguments["asset_ids"] = [str(one) for one in self._ids(assets)]
        return self._mcp_batch("create_correction_batch", target, **arguments)

    def batch_assets(
        self,
        target: str,
        progress: list[str] | None,
        sort: str,
        limit: int | None,
        offset: int,
        job: str | None,
    ) -> Outcome:
        want = _page_of(
            self.world,
            target=target,
            progress=progress,
            sort=sort,
            limit=limit,
            offset=offset,
            job=job,
        )
        arguments: dict[str, Any] = {"sort": sort, "offset": offset}
        if progress is not None:
            arguments["progress"] = progress
        if limit is not None:
            arguments["limit"] = limit
        if want["job"] is not None:
            arguments["job"] = str(want["job"])
        return self._fold(
            "list_batch_assets",
            lambda b: _listing(self, b["items"], b["total"], _normal_asset),
            batch_id=str(want["batch"]),
            **arguments,
        )

    def batch_promote(self, target: str) -> Outcome:
        batch_id = _target(self.world, target)
        return self._fold(
            "promote_batch",
            lambda found: _promoted(self, found, batch_id),
            batch_id=str(batch_id),
        )


def _annotate(world: World, indexes: list[int]) -> None:
    with WorkspaceService.open(world.root) as ws:
        AnnotationService(ws).add(
            world.job_id,
            [
                Annotation(
                    asset_id=world.assets[i],
                    label_class="sign",
                    schema_version=1,
                    geometry=BboxGeometry(x=1.0, y=2.0, width=10.0, height=8.0),
                    attributes={"occluded": False},
                    provenance="human",
                )
                for i in indexes
            ],
        )


def _settled(*, skip: list[int], finish_job: bool = False, close: bool = False) -> Any:
    """The open batch with assets 0 and 1 annotated and the ``skip`` ones skipped."""

    def prepare(world: World) -> None:
        _annotate(world, [i for i in range(3) if i not in skip])
        with WorkspaceService.open(world.root) as ws:
            jobs = JobService(ws)
            assert world.job_id is not None
            for i in skip:
                jobs.mark(world.job_id, world.assets[i], AssetProgress.SKIPPED)
            if finish_job or close:
                jobs.complete(world.job_id)
            if close:
                assert world.batch_id is not None
                BatchService(ws).complete(world.batch_id)

    return prepare


def _approved(world: World) -> None:
    with WorkspaceService.open(world.root) as ws:
        assert world.project_id is not None
        batches = BatchService(ws)
        made = batches.create(world.project_id, "waiting", world.assets)
        batches.approve(made.id)
        world.named["approved"] = made.id


def _empty_draft(world: World) -> None:
    with WorkspaceService.open(world.root) as ws:
        assert world.project_id is not None
        world.named["empty"] = BatchService(ws).create(world.project_id, "hollow", []).id


def _three_asset_draft(world: World) -> None:
    with WorkspaceService.open(world.root) as ws:
        assert world.draft_id is not None
        BatchService(ws).add_assets(world.draft_id, world.assets[1:])


def _split(world: World) -> None:
    with WorkspaceService.open(world.root) as ws:
        assert world.project_id is not None
        batches = BatchService(ws)
        made = batches.create(world.project_id, "split", world.assets)
        batches.approve(made.id, BySize(size=1))
        world.named["split"] = made.id


def _active_schema(*classes: dict[str, Any], destructive: bool = False) -> Callable[[World], None]:
    def prepare(world: World) -> None:
        with WorkspaceService.open(world.root) as ws:
            assert world.project_id is not None
            SchemaService(ws).create_version(
                world.project_id,
                [_label(c) for c in classes],
                allow_destructive=destructive,
            )

    return prepare


def _chain(*steps: Callable[[World], None]) -> Callable[[World], None]:
    def prepare(world: World) -> None:
        for step in steps:
            step(world)

    return prepare


_ADD_LANE = _active_schema(SIGN, LANE)
_DROP_SIGN = _active_schema(LANE, destructive=True)

_NONE: dict[str, Any] = {"progress": None, "sort": "membership", "limit": None, "offset": 0}


def _assets(target: str, job: str | None = None, **over: Any) -> dict[str, Any]:
    return {"target": target, "job": job, **{**_NONE, **over}}


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "batches-list-a-project",
        "draft",
        "batch_list",
        {"project": "known"},
        ALL,
        expected={"total": 2},
    ),
    Scenario("batches-list-empty-project", "schema", "batch_list", {"project": "known"}, ALL),
    Scenario(
        "batches-list-unknown-project",
        "open",
        "batch_list",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "batches-list-after-promotion",
        "promoted",
        "batch_list",
        {"project": "known"},
        ALL,
        expected={"total": 1},
    ),
    Scenario("batches-show-an-open-batch", "open", "batch_show", {"target": "batch"}, ALL),
    Scenario("batches-show-a-draft", "draft", "batch_show", {"target": "draft"}, ALL),
    Scenario(
        "batches-show-a-split-batch",
        "open",
        "batch_show",
        {"target": "split"},
        ALL,
        prepare=_split,
    ),
    Scenario(
        "batches-show-a-correction",
        "promoted",
        "batch_show",
        {"target": "child"},
        ALL,
        prepare=lambda w: _correction(w),
    ),
    Scenario(
        "batches-show-unknown",
        "open",
        "batch_show",
        {"target": "unknown"},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "batches-approve-a-draft",
        "draft",
        "batch_approve",
        {"target": "draft", "jobs_of": None},
        ALL,
        prepare=_three_asset_draft,
        expected={"batch.state": "approved", "stored.jobs.0.state": "pending"},
    ),
    Scenario(
        "batches-approve-cut-into-jobs",
        "draft",
        "batch_approve",
        {"target": "draft", "jobs_of": 2},
        ALL,
        prepare=_three_asset_draft,
    ),
    Scenario(
        "batches-approve-an-empty-draft",
        "open",
        "batch_approve",
        {"target": "empty", "jobs_of": None},
        ALL,
        refusal="EMPTY_BATCH",
        prepare=_empty_draft,
    ),
    Scenario(
        "batches-approve-an-open-batch",
        "open",
        "batch_approve",
        {"target": "batch", "jobs_of": None},
        ALL,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "batches-approve-unknown",
        "open",
        "batch_approve",
        {"target": "unknown", "jobs_of": None},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "batches-approve-and-start",
        "draft",
        "batch_approval_start",
        {"target": "draft"},
        ALL,
        prepare=_three_asset_draft,
    ),
    Scenario(
        "batches-approve-and-start-an-open-batch",
        "open",
        "batch_approval_start",
        {"target": "batch"},
        ALL,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "batches-start-an-approved-batch",
        "open",
        "batch_start",
        {"target": "approved"},
        ALL,
        prepare=_approved,
        expected={"batch.state": "in_annotation", "stored.state": "in_annotation"},
    ),
    Scenario(
        "batches-start-a-draft",
        "draft",
        "batch_start",
        {"target": "draft"},
        ALL,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "batches-start-an-open-batch",
        "open",
        "batch_start",
        {"target": "batch"},
        ALL,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "batches-start-unknown",
        "open",
        "batch_start",
        {"target": "unknown"},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "batches-repin-onto-an-additive-version",
        "open",
        "batch_repin",
        {"target": "batch", "allow_destructive": False},
        ALL,
        prepare=_ADD_LANE,
        expected={"batch.schema_version": 2, "stored.schema_version": 2},
    ),
    Scenario(
        "batches-repin-an-approved-batch",
        "open",
        "batch_repin",
        {"target": "approved", "allow_destructive": False},
        ALL,
        prepare=_chain(_approved, _ADD_LANE),
    ),
    Scenario(
        "batches-repin-onto-the-version-already-pinned",
        "open",
        "batch_repin",
        {"target": "batch", "allow_destructive": False},
        ALL,
    ),
    Scenario(
        "batches-repin-a-narrowing-version-needs-the-flag",
        "open",
        "batch_repin",
        {"target": "batch", "allow_destructive": False},
        ALL,
        refusal="DESTRUCTIVE_SCHEMA_CHANGE",
        prepare=_DROP_SIGN,
    ),
    Scenario(
        "batches-repin-a-narrowing-version-with-the-flag",
        "open",
        "batch_repin",
        {"target": "batch", "allow_destructive": True},
        ALL,
        prepare=_DROP_SIGN,
    ),
    Scenario(
        "batches-repin-would-orphan-labels",
        "open",
        "batch_repin",
        {"target": "batch", "allow_destructive": True},
        ALL,
        refusal="SCHEMA_CHANGE_WOULD_ORPHAN",
        prepare=lambda w: _orphaned(w),
    ),
    Scenario(
        "batches-repin-a-draft",
        "draft",
        "batch_repin",
        {"target": "draft", "allow_destructive": False},
        ALL,
        refusal="INVALID_TRANSITION",
        prepare=_ADD_LANE,
    ),
    Scenario(
        "batches-repin-a-completed-batch",
        "promoted",
        "batch_repin",
        {"target": "batch", "allow_destructive": False},
        ALL,
        refusal="INVALID_TRANSITION",
        prepare=_ADD_LANE,
    ),
    Scenario(
        "batches-repin-unknown",
        "open",
        "batch_repin",
        {"target": "unknown", "allow_destructive": False},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "batches-complete-a-finished-batch",
        "open",
        "batch_complete",
        {"target": "batch", "promote": False},
        ALL,
        prepare=_settled(skip=[], finish_job=True),
        expected={"batch.state": "completed", "promoted": 0},
    ),
    Scenario(
        "batches-complete-and-promote",
        "open",
        "batch_complete",
        {"target": "batch", "promote": True},
        ALL,
        expected={"promoted": 2},
        prepare=_settled(skip=[2], finish_job=True),
    ),
    Scenario(
        "batches-complete-with-an-open-job",
        "open",
        "batch_complete",
        {"target": "batch", "promote": False},
        ALL,
        refusal="BATCH_NOT_COMPLETE",
        prepare=_settled(skip=[]),
    ),
    Scenario(
        "batches-complete-a-draft",
        "draft",
        "batch_complete",
        {"target": "draft", "promote": False},
        ALL,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "batches-complete-a-completed-batch",
        "promoted",
        "batch_complete",
        {"target": "batch", "promote": False},
        ALL,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "batches-complete-unknown",
        "open",
        "batch_complete",
        {"target": "unknown", "promote": False},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "batches-finish-closes-the-open-job",
        "open",
        "batch_finish",
        {"target": "batch", "promote": False},
        ALL,
        expected={"jobs_completed": 1},
        prepare=_settled(skip=[]),
    ),
    Scenario(
        "batches-finish-and-promote",
        "open",
        "batch_finish",
        {"target": "batch", "promote": True},
        ALL,
        expected={"jobs_completed": 1, "promoted": 2},
        prepare=_settled(skip=[2]),
    ),
    Scenario(
        "batches-finish-with-an-unsettled-asset",
        "open",
        "batch_finish",
        {"target": "batch", "promote": False},
        ALL,
        refusal="BATCH_NOT_COMPLETE",
    ),
    Scenario(
        "batches-finish-a-draft",
        "draft",
        "batch_finish",
        {"target": "draft", "promote": False},
        ALL,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "batches-finish-unknown",
        "open",
        "batch_finish",
        {"target": "unknown", "promote": False},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "batches-correct-a-completed-batch",
        "promoted",
        "batch_correct",
        {"target": "batch", "name": "fix", "assets": None},
        ALL,
    ),
    Scenario(
        "batches-correct-a-subset",
        "promoted",
        "batch_correct",
        {"target": "batch", "name": "fix", "assets": [2]},
        ALL,
    ),
    Scenario(
        "batches-correct-an-asset-the-parent-never-carried",
        "promoted",
        "batch_correct",
        {"target": "batch", "name": "fix", "assets": [None]},
        ALL,
        refusal="ASSET_NOT_IN_BATCH",
    ),
    Scenario(
        "batches-correct-an-open-batch",
        "open",
        "batch_correct",
        {"target": "batch", "name": "fix", "assets": None},
        ALL,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "batches-correct-with-a-blank-name",
        "promoted",
        "batch_correct",
        {"target": "batch", "name": "   ", "assets": None},
        ALL,
        refusal="INVALID_NAME",
    ),
    Scenario(
        "batches-correct-unknown",
        "open",
        "batch_correct",
        {"target": "unknown", "name": "fix", "assets": None},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario("batches-jobs-of-an-open-batch", "open", "batch_jobs", {"target": "batch"}, NO_MCP),
    Scenario("batches-jobs-of-a-draft", "draft", "batch_jobs", {"target": "draft"}, NO_MCP),
    Scenario(
        "batches-jobs-in-segment-order",
        "open",
        "batch_jobs",
        {"target": "split"},
        NO_MCP,
        prepare=_split,
    ),
    Scenario(
        "batches-jobs-unknown",
        "open",
        "batch_jobs",
        {"target": "unknown"},
        NO_MCP,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario("batches-assets-in-membership-order", "open", "batch_assets", _assets("batch"), ALL),
    Scenario(
        "batches-assets-filtered-by-progress",
        "open",
        "batch_assets",
        _assets("batch", progress=["skipped"]),
        ALL,
        prepare=_settled(skip=[2]),
    ),
    Scenario(
        "batches-assets-paged",
        "open",
        "batch_assets",
        _assets("batch", limit=1, offset=1),
        ALL,
        expected={"total": 3},
    ),
    Scenario(
        "batches-assets-past-the-end",
        "open",
        "batch_assets",
        _assets("batch", offset=9),
        ALL,
        expected={"items": [], "total": 3},
    ),
    Scenario(
        "batches-assets-of-one-job",
        "open",
        "batch_assets",
        _assets("batch", job="own"),
        ALL,
    ),
    Scenario(
        "batches-assets-lowest-confidence-first",
        "pre_labeled",
        "batch_assets",
        _assets("batch", sort="confidence"),
        ALL,
    ),
    Scenario("batches-assets-of-a-draft", "draft", "batch_assets", _assets("draft"), ALL),
    Scenario(
        "batches-assets-of-a-draft-filtered",
        "draft",
        "batch_assets",
        _assets("draft", progress=["unannotated"]),
        ALL,
        expected={"items": [], "total": 0},
    ),
    Scenario(
        "batches-assets-unknown-batch",
        "open",
        "batch_assets",
        _assets("unknown"),
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "batches-assets-unknown-job",
        "open",
        "batch_assets",
        _assets("batch", job="unknown"),
        ALL,
        refusal="JOB_NOT_FOUND",
    ),
    Scenario(
        "batches-promote-a-closed-batch",
        "open",
        "batch_promote",
        {"target": "batch"},
        ALL,
        expected={"total": 2},
        prepare=_settled(skip=[2], close=True),
    ),
    Scenario(
        "batches-promote-twice-adds-nothing",
        "promoted",
        "batch_promote",
        {"target": "batch"},
        ALL,
        expected={"total": 0},
    ),
    Scenario(
        "batches-promote-an-open-batch",
        "open",
        "batch_promote",
        {"target": "batch"},
        ALL,
        refusal="BATCH_NOT_COMPLETE",
    ),
    Scenario(
        "batches-promote-a-draft",
        "draft",
        "batch_promote",
        {"target": "draft"},
        ALL,
        refusal="BATCH_NOT_COMPLETE",
    ),
    Scenario(
        "batches-promote-unknown",
        "open",
        "batch_promote",
        {"target": "unknown"},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
)


def _correction(world: World) -> None:
    with WorkspaceService.open(world.root) as ws:
        assert world.batch_id is not None
        world.named["child"] = (
            BatchService(ws).create_correction(world.batch_id, "fix", [world.assets[1]]).id
        )


def _orphaned(world: World) -> None:
    _DROP_SIGN(world)
    _annotate(world, [0])
