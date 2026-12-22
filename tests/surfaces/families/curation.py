"""Behavioral parity scenarios for saved curation views (#1783).

Each surface runs on its own freshly built world, so ids, digests and the evidence they hash
differ between surfaces by construction: a digest is compared by presence, and items as a set
in key order, since an asset-ordered list follows ids that are random per world.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from tests.mcp._flow import call as mcp_call
from tests.mcp._flow import call_destructive as mcp_call_destructive
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import Outcome, _envelope, ok, plain, refused
from tests.surfaces._world import PROJECT, World
from tests.surfaces.families.embeddings import FakeEmbedder

from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    CurationItemStatus,
    CurationViewKind,
    CurationViewMode,
    CurationViewSpec,
    EmbeddingSubject,
)
from visionset.kernel.services import CurationViewService, EmbeddingService, WorkspaceService
from visionset.wire import curation as wire_curation
from visionset.wire.curation import CurationSpecInput

CLASSES: dict[str, Any] = {"parameters": {"metric": "class_counts"}}
_DIGESTS = {"spec_digest", "result_digest"}


def _known(world: World, project: str) -> Any:
    assert world.project_id is not None
    return uuid4() if project == "unknown" else world.project_id


def _scope(world: World, release: bool) -> AnalyticsScopeRef:
    if release:
        assert world.release_id is not None
        return AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=world.release_id)
    assert world.dataset_id is not None
    return AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=world.dataset_id)


def _build(
    ws: WorkspaceService, world: World, kind: str, spec: dict[str, Any], release: bool
) -> CurationViewSpec:
    given = CurationSpecInput.model_validate(spec)
    return given.to_spec(
        CurationViewKind(kind), _scope(world, release), workspace_embedder(ws).model
    )


def _with_curated_vectors(world: World) -> None:
    with WorkspaceService.open(world.root) as ws:
        EmbeddingService(ws).embed(
            world.project_id,
            [EmbeddingSubject.of_asset(one) for one in world.assets],
            workspace_embedder(ws).model,
            FakeEmbedder(),
        )


def _view(name: str, kind: str, spec: dict[str, Any], *, mode: str = "query") -> Any:
    def make(world: World) -> None:
        assert world.project_id is not None
        with WorkspaceService.open(world.root) as ws:
            made = CurationViewService(ws).create(
                world.project_id,
                name,
                _build(ws, world, kind, spec, False),
                mode=CurationViewMode(mode),
            )
        world.named[f"view-{name}"] = made.view.id

    return make


def _key(world: World, name: str, position: int | None) -> str:
    if position is None:
        return "no-such-item"
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as ws:
        items = CurationViewService(ws).show(world.project_id, name, limit=500).items
    return items[position].key


def _digest(value: Any) -> Any:
    return None if value is None else "<digest>"


def _revision(document: dict[str, Any]) -> dict[str, Any]:
    shaped = {k: (_digest(v) if k in _DIGESTS else v) for k, v in document.items()}
    evidence = document["evidence"]
    shaped["evidence"] = None if evidence is None else {k: "<digest>" for k in evidence}
    return shaped


def _stable_view(document: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in document.items() if k != "updated_at"}


def _item(document: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in document.items() if k not in {"position", "status_at"}}


def _stored(world: World) -> list[dict[str, Any]]:
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as ws:
        views = CurationViewService(ws).list(world.project_id)
    return [{"name": one.name, "revisions": one.revisions} for one in views]


def _state(surface: Any, document: dict[str, Any]) -> Outcome:
    return ok(
        answered=surface._scrub(
            {"view": _stable_view(document["view"]), "revision": _revision(document["revision"])}
        ),
        stored=_stored(surface.world),
    )


def _detail(surface: Any, document: dict[str, Any]) -> Outcome:
    items = sorted(
        (surface._scrub(_item(one)) for one in document["items"]), key=lambda one: one["key"]
    )
    return ok(
        view=surface._scrub(_stable_view(document["view"])),
        revision=surface._scrub(_revision(document["revision"])),
        freshness=document["freshness"],
        evidence=[
            {**one, "stored": _digest(one["stored"]), "current": _digest(one["current"])}
            for one in document["evidence"]
        ],
        counts=document["counts"],
        items=items,
        total=document["total"],
    )


def _page(surface: Any, document: dict[str, Any]) -> Outcome:
    return ok(
        items=surface._scrub([_stable_view(one) for one in document["items"]]),
        total=document["total"],
    )


def _item_outcome(surface: Any, document: dict[str, Any]) -> Outcome:
    """The item, less the asset it names: which asset sorts first follows the world's ids."""
    world = surface.world
    with WorkspaceService.open(world.root) as ws:
        held = CurationViewService(ws).show(world.project_id, "signs", limit=1)
    return ok(
        item={k: document[k] for k in ("group", "score", "status")},
        named_asset=document["asset_id"] in {str(one) for one in world.assets},
        counts={status.value: count for status, count in held.counts.items()},
    )


def _removed(surface: Any, document: dict[str, Any]) -> Outcome:
    return ok(removed=surface._scrub(_stable_view(document)), stored=_stored(surface.world))


class SdkVerbs:
    def curation_create(
        self,
        name: str,
        kind: str,
        *,
        spec: dict[str, Any] | None = None,
        release: bool = False,
        mode: str = "query",
        project: str = "known",
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            built = _build(ws, self.world, kind, spec or {}, release)
            made = CurationViewService(ws).create(
                _known(self.world, project), name, built, mode=CurationViewMode(mode)
            )
            return _state(self, plain(wire_curation.state(made)))

        return self._try(act)

    def curation_list(self, *, project: str = "known") -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = CurationViewService(ws).list(_known(self.world, project))
            return _page(self, plain(wire_curation.view_page(found)))

        return self._try(act)

    def curation_show(
        self, name: str, *, revision: int | None = None, status: str | None = None
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = CurationViewService(ws).show(
                _known(self.world, "known"),
                name,
                revision=revision,
                status=None if status is None else CurationItemStatus(status),
            )
            return _detail(self, plain(wire_curation.detail(found)))

        return self._try(act)

    def curation_revise(
        self,
        name: str,
        kind: str,
        *,
        spec: dict[str, Any] | None = None,
        release: bool = False,
        mode: str = "query",
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            built = _build(ws, self.world, kind, spec or {}, release)
            revised = CurationViewService(ws).revise(
                _known(self.world, "known"), name, built, mode=CurationViewMode(mode)
            )
            return _state(self, plain(wire_curation.state(revised)))

        return self._try(act)

    def curation_run(self, name: str) -> Outcome:
        return self._try(
            lambda ws: _state(
                self,
                plain(
                    wire_curation.state(CurationViewService(ws).run(self.world.project_id, name))
                ),
            )
        )

    def curation_freeze(self, name: str) -> Outcome:
        return self._try(
            lambda ws: _state(
                self,
                plain(
                    wire_curation.state(CurationViewService(ws).freeze(self.world.project_id, name))
                ),
            )
        )

    def curation_status(self, name: str, status: str, *, position: int | None = 0) -> Outcome:
        key = _key(self.world, name, position)

        def act(ws: WorkspaceService) -> Outcome:
            found = CurationViewService(ws).set_item_status(
                self.world.project_id, name, key, CurationItemStatus(status)
            )
            return _item_outcome(self, plain(wire_curation.item(found)))

        return self._try(act)

    def curation_delete(self, name: str, *, confirm: bool = True) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            removed = CurationViewService(ws).delete(self.world.project_id, name)
            return _removed(self, plain(wire_curation.view(removed)))

        return self._try(act)


class RestVerbs:
    def _views(self, project: str = "known", *rest: str) -> str:
        return "/".join([f"/projects/{_known(self.world, project)}/curation-views", *rest])

    def _body(
        self, kind: str, spec: dict[str, Any] | None, release: bool, mode: str
    ) -> dict[str, Any]:
        scope = _scope(self.world, release)
        return {
            "mode": mode,
            "spec": {
                **(spec or {}),
                "kind": kind,
                "scope": {"kind": scope.kind.value, "id": str(scope.id)},
            },
        }

    def curation_create(
        self,
        name: str,
        kind: str,
        *,
        spec: dict[str, Any] | None = None,
        release: bool = False,
        mode: str = "query",
        project: str = "known",
    ) -> Outcome:
        body = {"name": name, **self._body(kind, spec, release, mode)}
        response = self.client.post(self._views(project), json=body)
        return self._fold(self._answer(response, 201), lambda found: _state(self, found))

    def curation_list(self, *, project: str = "known") -> Outcome:
        response = self.client.get(self._views(project))
        return self._fold(self._answer(response, 200), lambda found: _page(self, found))

    def curation_show(
        self, name: str, *, revision: int | None = None, status: str | None = None
    ) -> Outcome:
        params = {k: v for k, v in {"revision": revision, "status": status}.items() if v}
        response = self.client.get(self._views("known", name), params=params)
        return self._fold(self._answer(response, 200), lambda found: _detail(self, found))

    def curation_revise(
        self,
        name: str,
        kind: str,
        *,
        spec: dict[str, Any] | None = None,
        release: bool = False,
        mode: str = "query",
    ) -> Outcome:
        response = self.client.put(
            self._views("known", name), json=self._body(kind, spec, release, mode)
        )
        return self._fold(self._answer(response, 200), lambda found: _state(self, found))

    def curation_run(self, name: str) -> Outcome:
        response = self.client.post(self._views("known", name, "run"))
        return self._fold(self._answer(response, 200), lambda found: _state(self, found))

    def curation_freeze(self, name: str) -> Outcome:
        response = self.client.post(self._views("known", name, "freeze"))
        return self._fold(self._answer(response, 200), lambda found: _state(self, found))

    def curation_status(self, name: str, status: str, *, position: int | None = 0) -> Outcome:
        key = _key(self.world, name, position)
        response = self.client.post(
            self._views("known", name, "item-status"), json={"key": key, "status": status}
        )
        return self._fold(self._answer(response, 200), lambda found: _item_outcome(self, found))

    def curation_delete(self, name: str, *, confirm: bool = True) -> Outcome:
        assert self.world.project_id is not None
        with WorkspaceService.open(self.world.root) as ws:
            try:
                held = plain(
                    wire_curation.view(
                        CurationViewService(ws).show(self.world.project_id, name).view
                    )
                )
            except Exception:  # noqa: BLE001 - the route's own refusal is what is compared
                held = None
        response = self.client.delete(self._views("known", name))
        return self._fold(self._answer(response, 204), lambda _: _removed(self, held or {}))


class CliVerbs:
    def _curation(self, verb: str, *argv: str, project: str = "known") -> tuple[int, Any]:
        return self._run(
            "curation",
            "view",
            verb,
            *argv,
            "--project",
            "no-such-project" if project == "unknown" else PROJECT,
        )

    def _spec_flags(
        self, kind: str, spec: dict[str, Any] | None, release: bool, mode: str
    ) -> list[str]:
        flags = ["--kind", kind]
        if spec:
            path = self.scratch / f"curation-spec-{uuid4().hex[:6]}.json"
            path.write_text(json.dumps(spec), encoding="utf-8")
            flags += ["--spec", str(path)]
        if release:
            flags += ["--release", "v1"]
        if mode == "frozen":
            flags.append("--frozen")
        return flags

    def curation_create(
        self,
        name: str,
        kind: str,
        *,
        spec: dict[str, Any] | None = None,
        release: bool = False,
        mode: str = "query",
        project: str = "known",
    ) -> Outcome:
        code, body = self._curation(
            "create", name, *self._spec_flags(kind, spec, release, mode), project=project
        )
        return self._fold(code, body, lambda found: _state(self, found))

    def curation_list(self, *, project: str = "known") -> Outcome:
        code, body = self._curation("list", project=project)
        return self._fold(code, body, lambda found: _page(self, found))

    def curation_show(
        self, name: str, *, revision: int | None = None, status: str | None = None
    ) -> Outcome:
        flags = [] if revision is None else ["--revision", str(revision)]
        flags += [] if status is None else ["--status", status]
        code, body = self._curation("show", name, *flags)
        return self._fold(code, body, lambda found: _detail(self, found))

    def curation_revise(
        self,
        name: str,
        kind: str,
        *,
        spec: dict[str, Any] | None = None,
        release: bool = False,
        mode: str = "query",
    ) -> Outcome:
        code, body = self._curation("revise", name, *self._spec_flags(kind, spec, release, mode))
        return self._fold(code, body, lambda found: _state(self, found))

    def curation_run(self, name: str) -> Outcome:
        code, body = self._curation("run", name)
        return self._fold(code, body, lambda found: _state(self, found))

    def curation_freeze(self, name: str) -> Outcome:
        code, body = self._curation("freeze", name)
        return self._fold(code, body, lambda found: _state(self, found))

    def curation_status(self, name: str, status: str, *, position: int | None = 0) -> Outcome:
        code, body = self._curation("status", name, _key(self.world, name, position), status)
        return self._fold(code, body, lambda found: _item_outcome(self, found))

    def curation_delete(self, name: str, *, confirm: bool = True) -> Outcome:
        code, body = self._curation("delete", name, *(["--yes"] if confirm else []))
        return self._fold(code, body, lambda found: _removed(self, found["deleted"]))


class McpVerbs:
    def _call(
        self, tool: str, shape: Any, *, destructive: bool = False, **arguments: Any
    ) -> Outcome:
        result = (mcp_call_destructive if destructive else mcp_call)(tool, **arguments)
        if result.is_error:
            assert "validation error" in result.content[0].text, result.content
            return refused("VALIDATION_ERROR", None)
        body = result.structured_content
        assert body is not None
        return _envelope(body, self.names) if "error" in body else shape(body)

    def curation_create(
        self,
        name: str,
        kind: str,
        *,
        spec: dict[str, Any] | None = None,
        release: bool = False,
        mode: str = "query",
        project: str = "known",
    ) -> Outcome:
        return self._call(
            "create_curation_view",
            lambda found: _state(self, found),
            project="no-such-project" if project == "unknown" else PROJECT,
            name=name,
            kind=kind,
            tag="v1" if release else None,
            spec=spec,
            mode=mode,
        )

    def curation_list(self, *, project: str = "known") -> Outcome:
        return self._call(
            "list_curation_views",
            lambda found: _page(self, found),
            project="no-such-project" if project == "unknown" else PROJECT,
        )

    def curation_show(
        self, name: str, *, revision: int | None = None, status: str | None = None
    ) -> Outcome:
        return self._call(
            "get_curation_view",
            lambda found: _detail(self, found),
            project=PROJECT,
            name=name,
            revision=revision,
            status=status,
        )

    def curation_revise(
        self,
        name: str,
        kind: str,
        *,
        spec: dict[str, Any] | None = None,
        release: bool = False,
        mode: str = "query",
    ) -> Outcome:
        return self._call(
            "revise_curation_view",
            lambda found: _state(self, found),
            project=PROJECT,
            name=name,
            kind=kind,
            tag="v1" if release else None,
            spec=spec,
            mode=mode,
        )

    def curation_run(self, name: str) -> Outcome:
        return self._call(
            "run_curation_view", lambda found: _state(self, found), project=PROJECT, name=name
        )

    def curation_freeze(self, name: str) -> Outcome:
        return self._call(
            "freeze_curation_view", lambda found: _state(self, found), project=PROJECT, name=name
        )

    def curation_status(self, name: str, status: str, *, position: int | None = 0) -> Outcome:
        return self._call(
            "set_curation_item_status",
            lambda found: _item_outcome(self, found),
            project=PROJECT,
            name=name,
            key=_key(self.world, name, position),
            status=status,
        )

    def curation_delete(self, name: str, *, confirm: bool = True) -> Outcome:
        return self._call(
            "delete_curation_view",
            lambda found: _removed(self, found["deleted"]),
            destructive=True,
            project=PROJECT,
            name=name,
            confirm=confirm,
        )


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "curation-create-query",
        "released",
        "curation_create",
        {"name": "queue", "kind": "review_queue"},
        ALL,
        expected={
            "answered.revision.number": 1,
            "answered.revision.evidence": None,
            "answered.revision.spec.weights.duplicate": 1.0,
            "stored.0.name": "queue",
        },
    ),
    Scenario(
        "curation-create-frozen-selection",
        "released",
        "curation_create",
        {"name": "signs", "kind": "analytics_selection", "spec": CLASSES, "mode": "frozen"},
        ALL,
        expected={"answered.revision.items": 3, "answered.revision.mode": "frozen"},
    ),
    Scenario(
        "curation-create-over-release",
        "released",
        "curation_create",
        {"name": "rel", "kind": "analytics_selection", "spec": CLASSES, "release": True},
        ALL,
        expected={"answered.revision.spec.scope.kind": "release"},
    ),
    Scenario(
        "curation-create-name-taken",
        "released",
        "curation_create",
        {"name": "queue", "kind": "review_queue"},
        ALL,
        refusal="CURATION_VIEW_NAME_TAKEN",
        prepare=_view("queue", "review_queue", {}),
    ),
    Scenario(
        "curation-create-bad-name",
        "released",
        "curation_create",
        {"name": "Bad Name", "kind": "review_queue"},
        ALL,
        refusal="INVALID_NAME",
    ),
    Scenario(
        "curation-create-unknown-project",
        "released",
        "curation_create",
        {"name": "queue", "kind": "review_queue", "project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "curation-create-spec-refused",
        "released",
        "curation_create",
        {"name": "queue", "kind": "review_queue", "release": True},
        ALL,
        refusal="CURATION_VIEW_SPEC_INVALID",
    ),
    Scenario(
        "curation-create-unknown-parameter",
        "released",
        "curation_create",
        {"name": "sel", "kind": "analytics_selection", "spec": {"parameters": {"nope": 1}}},
        ALL,
        refusal="CURATION_VIEW_SPEC_INVALID",
    ),
    Scenario(
        "curation-create-leakage-without-a-model",
        "released",
        "curation_create",
        {"name": "leaks", "kind": "split_leakage", "release": True},
        ALL,
        refusal="CURATION_VIEW_SPEC_INVALID",
    ),
    Scenario(
        "curation-create-near-duplicates-never-compared",
        "released",
        "curation_create",
        {"name": "dups", "kind": "near_duplicates", "mode": "frozen"},
        ALL,
        refusal="CURATION_VIEW_SPEC_INVALID",
    ),
    Scenario(
        "curation-create-frozen-near-duplicates",
        "released",
        "curation_create",
        {"name": "dups", "kind": "near_duplicates", "mode": "frozen"},
        ALL,
        prepare=_with_curated_vectors,
        expected={
            "answered.revision.coverage.vectors": 3,
            "answered.revision.coverage.unembedded": 0,
        },
    ),
    Scenario(
        "curation-list",
        "released",
        "curation_list",
        {},
        ALL,
        prepare=_view("queue", "review_queue", {}),
        expected={"total": 1},
    ),
    Scenario(
        "curation-list-unknown-project",
        "released",
        "curation_list",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "curation-show-frozen",
        "released",
        "curation_show",
        {"name": "signs"},
        ALL,
        prepare=_view("signs", "analytics_selection", CLASSES, mode="frozen"),
        expected={"freshness": "fresh", "total": 3, "counts.pending": 3},
    ),
    Scenario(
        "curation-show-never-run",
        "released",
        "curation_show",
        {"name": "queue"},
        ALL,
        prepare=_view("queue", "review_queue", {}),
        expected={"freshness": "missing", "total": 0},
    ),
    Scenario(
        "curation-show-unknown",
        "released",
        "curation_show",
        {"name": "nope"},
        ALL,
        refusal="CURATION_VIEW_NOT_FOUND",
    ),
    Scenario(
        "curation-show-unknown-revision",
        "released",
        "curation_show",
        {"name": "queue", "revision": 4},
        ALL,
        refusal="CURATION_VIEW_NOT_FOUND",
        prepare=_view("queue", "review_queue", {}),
    ),
    Scenario(
        "curation-revise",
        "released",
        "curation_revise",
        {"name": "queue", "kind": "review_queue", "spec": {"weights": {"duplicate": 0}}},
        ALL,
        prepare=_view("queue", "review_queue", {}),
        expected={"answered.revision.number": 2, "answered.revision.spec.weights.duplicate": 0.0},
    ),
    Scenario(
        "curation-revise-unknown",
        "released",
        "curation_revise",
        {"name": "nope", "kind": "review_queue"},
        ALL,
        refusal="CURATION_VIEW_NOT_FOUND",
    ),
    Scenario(
        "curation-run",
        "released",
        "curation_run",
        {"name": "signs"},
        ALL,
        prepare=_view("signs", "analytics_selection", CLASSES),
        expected={"answered.revision.number": 2, "answered.revision.items": 3},
    ),
    Scenario(
        "curation-run-frozen",
        "released",
        "curation_run",
        {"name": "signs"},
        ALL,
        refusal="CURATION_VIEW_FROZEN",
        prepare=_view("signs", "analytics_selection", CLASSES, mode="frozen"),
    ),
    Scenario(
        "curation-freeze",
        "released",
        "curation_freeze",
        {"name": "signs"},
        ALL,
        prepare=_view("signs", "analytics_selection", CLASSES, mode="frozen"),
        expected={"answered.revision.number": 2, "answered.revision.mode": "frozen"},
    ),
    Scenario(
        "curation-status",
        "released",
        "curation_status",
        {"name": "signs", "status": "reviewed"},
        ALL,
        prepare=_view("signs", "analytics_selection", CLASSES, mode="frozen"),
        expected={"item.status": "reviewed", "named_asset": True, "counts.reviewed": 1},
    ),
    Scenario(
        "curation-status-unknown-key",
        "released",
        "curation_status",
        {"name": "signs", "status": "skipped", "position": None},
        ALL,
        refusal="CURATION_ITEM_NOT_FOUND",
        prepare=_view("signs", "analytics_selection", CLASSES, mode="frozen"),
    ),
    Scenario(
        "curation-delete",
        "released",
        "curation_delete",
        {"name": "signs"},
        ALL,
        prepare=_view("signs", "analytics_selection", CLASSES, mode="frozen"),
        expected={"removed.name": "signs", "stored": []},
    ),
    Scenario(
        "curation-delete-unknown",
        "released",
        "curation_delete",
        {"name": "nope"},
        ALL,
        refusal="CURATION_VIEW_NOT_FOUND",
    ),
    Scenario(
        "curation-delete-unconfirmed-mcp",
        "released",
        "curation_delete",
        {"name": "signs", "confirm": False},
        ("mcp",),
        refusal="CONFIRMATION_REQUIRED",
        prepare=_view("signs", "analytics_selection", CLASSES, mode="frozen"),
    ),
)
