"""Behavioral parity scenarios for the `schemas` operation family (#1627)."""

from __future__ import annotations

import json
from typing import Any

from tests.cli._flow import run as cli_run
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import Outcome, ok
from tests.surfaces._world import LANE, SIGN, World
from tests.surfaces.families.projects import (
    _cli_bare,
    _known,
    _view,
    project_id,
    project_name,
)

from visionset import wire
from visionset.kernel.domain import (
    DraftLabelClass,
    LabelClass,
    SchemaProvenance,
)
from visionset.kernel.services import (
    SchemaDraftService,
    SchemaService,
    WorkspaceService,
)

PLAIN_SIGN: dict[str, Any] = {"name": "sign", "geometries": ["bbox"]}
BLANK: dict[str, Any] = {"name": "", "geometries": []}


def stored_versions(world: World) -> list[Any]:
    """Every schema version the project holds now, read through the kernel."""
    with WorkspaceService.open(world.root) as workspace:
        return [
            wire.schema_version(v) for v in SchemaService(workspace).list_versions(_known(world))
        ]


def stored_drafts(world: World) -> dict[str, Any]:
    """The project's draft of each kind now, or ``None``, read through the kernel."""
    with WorkspaceService.open(world.root) as workspace:
        drafts = SchemaDraftService(workspace)
        found = {kind: drafts.get(_known(world), kind) for kind in SchemaProvenance}
    return {kind.value: None if d is None else wire.schema_draft(d) for kind, d in found.items()}


def _versions(world: World) -> None:
    """Versions 2 (a class added) and 3 (a class dropped) on top of the world's first."""
    with WorkspaceService.open(world.root) as workspace:
        schemas = SchemaService(workspace)
        schemas.create_version(
            _known(world),
            [LabelClass.model_validate(SIGN), LabelClass.model_validate(LANE)],
            description="add lane",
            provenance=SchemaProvenance.ANNOTATION,
        )
        schemas.create_version(
            _known(world),
            [LabelClass.model_validate(LANE)],
            description="sign is gone",
            allow_destructive=True,
        )


def _draft(
    classes: list[dict[str, Any]],
    *,
    kind: str = "curated",
    note: str = "",
    based_on: int | None = None,
) -> Any:
    def prepare(world: World) -> None:
        with WorkspaceService.open(world.root) as workspace:
            SchemaDraftService(workspace).save(
                _known(world),
                SchemaProvenance(kind),
                classes=[DraftLabelClass.model_validate(c) for c in classes],
                note=note,
                based_on=based_on,
            )

    return prepare


def _both_kinds(world: World) -> None:
    _draft(EXTENDED, note="curated")(world)
    _draft([SIGN], kind="annotation")(world)


def _draft_kwargs(based_on: int | None, clear_based_on: bool) -> dict[str, Any]:
    if based_on is not None:
        return {"based_on": based_on}
    return {"based_on": None} if clear_based_on else {}


def _classes_file(self: Any, classes: list[dict[str, Any]]) -> str:
    document = self.scratch / "classes.json"
    document.write_text(json.dumps({"classes": classes}), encoding="utf-8")
    return str(document)


def _page(found: list[Any], limit: int | None, offset: int) -> list[Any]:
    """Paging is the adapters' own: the service returns every blocking frame."""
    return found[offset : None if limit is None else offset + limit]


class SdkVerbs:
    def schema_list(self: Any, project: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            versions = SchemaService(ws).list_versions(project_id(self.world, project))
            return _view(self, **wire.page([wire.schema_version(v) for v in versions]))

        return self._try(act)

    def schema_get_version(self: Any, project: str, version: int) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = SchemaService(ws).get(project_id(self.world, project), version)
            return _view(self, schema=wire.schema_version(found))

        return self._try(act)

    def schema_get_active(self: Any, project: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = SchemaService(ws).get_active(project_id(self.world, project))
            return _view(self, schema=wire.schema_version(found))

        return self._try(act)

    def schema_compare(self: Any, project: str, from_version: int, to_version: int) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            diff = SchemaService(ws).compare(
                project_id(self.world, project), from_version, to_version
            )
            return _view(self, **wire.schema_diff(diff))

        return self._try(act)

    def schema_preview(self: Any, project: str, classes: list[dict[str, Any]]) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            proposal = [LabelClass.model_validate(c) for c in classes]
            preview = SchemaService(ws).preview(project_id(self.world, project), proposal)
            return _view(self, **wire.schema_change_preview(preview))

        return self._try(act)

    def schema_blocking(
        self: Any, project: str, classes: list[dict[str, Any]], limit: int | None, offset: int
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            proposal = [LabelClass.model_validate(c) for c in classes]
            found = SchemaService(ws).blocking_assets(project_id(self.world, project), proposal)
            items = [wire.blocking_asset(one) for one in _page(list(found), limit, offset)]
            return _view(self, items=items, total=len(found))

        return self._try(act)

    def draft_get(self: Any, project: str, kind: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = SchemaDraftService(ws).require(
                project_id(self.world, project), SchemaProvenance(kind)
            )
            return _view(self, draft=wire.schema_draft(found))

        return self._try(act)

    def draft_save(
        self: Any,
        project: str,
        kind: str,
        classes: list[dict[str, Any]],
        note: str,
        revision: int | None,
        based_on: int | None,
        clear_based_on: bool,
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            saved = SchemaDraftService(ws).save(
                project_id(self.world, project),
                SchemaProvenance(kind),
                classes=[DraftLabelClass.model_validate(c) for c in classes],
                note=note,
                expected_revision=revision,
                **_draft_kwargs(based_on, clear_based_on),
            )
            return _view(self, draft=wire.schema_draft(saved), stored=stored_drafts(self.world))

        return self._try(act)

    def draft_discard(self: Any, project: str, kind: str, times: int) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            for _ in range(times):
                SchemaDraftService(ws).discard(
                    project_id(self.world, project), SchemaProvenance(kind)
                )
            return _view(self, stored=stored_drafts(self.world))

        return self._try(act)

    def draft_publish(
        self: Any, project: str, kind: str, revision: int, allow_destructive: bool
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            published = SchemaDraftService(ws).publish(
                project_id(self.world, project),
                SchemaProvenance(kind),
                expected_revision=revision,
                allow_destructive=allow_destructive,
            )
            return _view(
                self,
                **wire.schema_publication(published),
                versions=stored_versions(self.world),
                stored=stored_drafts(self.world),
            )

        return self._try(act)


class RestVerbs:
    def geometry_list(self: Any) -> Outcome:
        answer = self._answer(self.client.get("/geometries"), 200)
        return self._fold(answer, lambda body: _view(self, **body))

    def schema_list(self: Any, project: str) -> Outcome:
        response = self.client.get(f"/projects/{project_id(self.world, project)}/schema/versions")
        return self._fold(self._answer(response, 200), lambda body: _view(self, **body))

    def schema_get_version(self: Any, project: str, version: int) -> Outcome:
        response = self.client.get(
            f"/projects/{project_id(self.world, project)}/schema/versions/{version}"
        )
        return self._fold(self._answer(response, 200), lambda body: _view(self, schema=body))

    def schema_get_active(self: Any, project: str) -> Outcome:
        response = self.client.get(f"/projects/{project_id(self.world, project)}/schema")
        return self._fold(self._answer(response, 200), lambda body: _view(self, schema=body))

    def schema_compare(self: Any, project: str, from_version: int, to_version: int) -> Outcome:
        response = self.client.get(
            f"/projects/{project_id(self.world, project)}/schema/compare",
            params={"from": from_version, "to": to_version},
        )
        return self._fold(self._answer(response, 200), lambda body: _view(self, **body))

    def schema_preview(self: Any, project: str, classes: list[dict[str, Any]]) -> Outcome:
        response = self.client.post(
            f"/projects/{project_id(self.world, project)}/schema/preview",
            json={"classes": classes},
        )
        return self._fold(self._answer(response, 200), lambda body: _view(self, **body))

    def schema_blocking(
        self: Any, project: str, classes: list[dict[str, Any]], limit: int | None, offset: int
    ) -> Outcome:
        params = {"offset": offset, **({} if limit is None else {"limit": limit})}
        response = self.client.post(
            f"/projects/{project_id(self.world, project)}/schema/blocking-assets",
            params=params,
            json={"classes": classes},
        )
        return self._fold(self._answer(response, 200), lambda body: _view(self, **body))

    def draft_get(self: Any, project: str, kind: str) -> Outcome:
        response = self.client.get(
            f"/projects/{project_id(self.world, project)}/schema/drafts/{kind}"
        )
        return self._fold(self._answer(response, 200), lambda body: _view(self, draft=body))

    def draft_save(
        self: Any,
        project: str,
        kind: str,
        classes: list[dict[str, Any]],
        note: str,
        revision: int | None,
        based_on: int | None,
        clear_based_on: bool,
    ) -> Outcome:
        body: dict[str, Any] = {"classes": classes, "note": note, "revision": revision}
        body.update(_draft_kwargs(based_on, clear_based_on))
        response = self.client.put(
            f"/projects/{project_id(self.world, project)}/schema/drafts/{kind}", json=body
        )
        return self._fold(
            self._answer(response, 200),
            lambda found: _view(self, draft=found, stored=stored_drafts(self.world)),
        )

    def draft_discard(self: Any, project: str, kind: str, times: int) -> Outcome:
        for _ in range(times):
            response = self.client.delete(
                f"/projects/{project_id(self.world, project)}/schema/drafts/{kind}"
            )
            answer = self._answer(response, 204)
            if "refused" in answer:
                return answer
        return _view(self, stored=stored_drafts(self.world))

    def draft_publish(
        self: Any, project: str, kind: str, revision: int, allow_destructive: bool
    ) -> Outcome:
        response = self.client.post(
            f"/projects/{project_id(self.world, project)}/schema/drafts/{kind}/publish",
            params={"allow_destructive": allow_destructive},
            json={"revision": revision},
        )
        return self._fold(
            self._answer(response, 201),
            lambda found: _view(
                self,
                **found,
                versions=stored_versions(self.world),
                stored=stored_drafts(self.world),
            ),
        )


class CliVerbs:
    def geometry_list(self: Any) -> Outcome:
        code, body = _cli_bare("geometry", "list")
        return self._fold(code, body, lambda found: _view(self, **found))

    def schema_list(self: Any, project: str) -> Outcome:
        code, body = self._run("schema", "list", "--project", project_name(project))
        return self._fold(code, body, lambda found: _view(self, **found))

    def schema_get_version(self: Any, project: str, version: int) -> Outcome:
        code, body = self._run(
            "schema", "show", "--project", project_name(project), "--version", str(version)
        )
        return self._fold(code, body, lambda found: _view(self, schema=found))

    def schema_get_active(self: Any, project: str) -> Outcome:
        code, body = self._run("schema", "show", "--project", project_name(project))
        return self._fold(code, body, lambda found: _view(self, schema=found))

    def schema_compare(self: Any, project: str, from_version: int, to_version: int) -> Outcome:
        code, body = self._run(
            "schema",
            "compare",
            str(from_version),
            str(to_version),
            "--project",
            project_name(project),
        )
        return self._fold(code, body, lambda found: _view(self, **found))

    def schema_preview(self: Any, project: str, classes: list[dict[str, Any]]) -> Outcome:
        code, body = self._run(
            "schema", "preview", _classes_file(self, classes), "--project", project_name(project)
        )
        return self._fold(code, body, lambda found: _view(self, **found))

    def schema_blocking(
        self: Any, project: str, classes: list[dict[str, Any]], limit: int | None, offset: int
    ) -> Outcome:
        flags = ["--offset", str(offset), *([] if limit is None else ["--limit", str(limit)])]
        code, body = self._run(
            "schema",
            "blocking-assets",
            _classes_file(self, classes),
            "--project",
            project_name(project),
            *flags,
        )
        return self._fold(code, body, lambda found: _view(self, **found))

    def draft_get(self: Any, project: str, kind: str) -> Outcome:
        code, body = self._run(
            "schema", "draft", "show", "--project", project_name(project), "--kind", kind
        )
        return self._fold(code, body, lambda found: _view(self, draft=found))

    def draft_save(
        self: Any,
        project: str,
        kind: str,
        classes: list[dict[str, Any]],
        note: str,
        revision: int | None,
        based_on: int | None,
        clear_based_on: bool,
    ) -> Outcome:
        flags = [
            *(["--revision", str(revision)] if revision is not None else []),
            *(["--based-on", str(based_on)] if based_on is not None else []),
            *(["--clear-based-on"] if clear_based_on else []),
        ]
        code, body = self._run(
            "schema",
            "draft",
            "set",
            _classes_file(self, classes),
            "--project",
            project_name(project),
            "--kind",
            kind,
            "--note",
            note,
            *flags,
        )
        return self._fold(
            code, body, lambda found: _view(self, draft=found, stored=stored_drafts(self.world))
        )

    def draft_discard(self: Any, project: str, kind: str, times: int) -> Outcome:
        # `schema draft clear` has no `--json`: success is the exit code, and what it did is read
        # back through the kernel. A refusal there is only a sentence on stderr, so no scenario
        # sends the CLI one (see test_schemas_identity).
        for _ in range(times):
            result = cli_run(
                self.world.root,
                "schema",
                "draft",
                "clear",
                "--project",
                project_name(project),
                "--kind",
                kind,
            )
            assert result.exit_code == 0, result.output
        return _view(self, stored=stored_drafts(self.world))

    def draft_publish(
        self: Any, project: str, kind: str, revision: int, allow_destructive: bool
    ) -> Outcome:
        flags = ["--allow-destructive"] if allow_destructive else []
        code, body = self._run(
            "schema",
            "draft",
            "publish",
            "--project",
            project_name(project),
            "--kind",
            kind,
            "--revision",
            str(revision),
            *flags,
        )
        return self._fold(
            code,
            body,
            lambda found: _view(
                self,
                **found,
                versions=stored_versions(self.world),
                stored=stored_drafts(self.world),
            ),
        )


class McpVerbs:
    def geometry_list(self: Any) -> Outcome:
        return self._fold("list_geometries", lambda body: _view(self, **body))

    def schema_get_version(self: Any, project: str, version: int) -> Outcome:
        # `get_schema` also names the active and the available versions; the version itself is
        # what the other doors state, and `schema_get_active` compares the active one.
        return self._fold(
            "get_schema",
            lambda body: _view(self, schema=body["schema"]),
            project=project_name(project),
            version=version,
        )

    def schema_get_active(self: Any, project: str) -> Outcome:
        return self._fold(
            "get_schema",
            lambda body: _view(self, schema=body["schema"]),
            project=project_name(project),
        )

    def schema_compare(self: Any, project: str, from_version: int, to_version: int) -> Outcome:
        return self._fold(
            "compare_schema_versions",
            lambda body: _view(self, **body),
            project=project_name(project),
            from_version=from_version,
            to_version=to_version,
        )

    def schema_preview(self: Any, project: str, classes: list[dict[str, Any]]) -> Outcome:
        return self._fold(
            "preview_schema_change",
            lambda body: _view(self, **body),
            project=project_name(project),
            classes=classes,
        )

    def schema_blocking(
        self: Any, project: str, classes: list[dict[str, Any]], limit: int | None, offset: int
    ) -> Outcome:
        arguments = {"offset": offset, **({} if limit is None else {"limit": limit})}
        return self._fold(
            "list_blocking_assets",
            lambda body: _view(self, **body),
            project=project_name(project),
            classes=classes,
            **arguments,
        )

    def draft_get(self: Any, project: str, kind: str) -> Outcome:
        return self._fold(
            "get_schema_draft",
            lambda body: _view(self, draft=body),
            project=project_name(project),
            kind=kind,
        )

    def draft_save(
        self: Any,
        project: str,
        kind: str,
        classes: list[dict[str, Any]],
        note: str,
        revision: int | None,
        based_on: int | None,
        clear_based_on: bool,
    ) -> Outcome:
        optional = {
            k: v
            for k, v in {
                "revision": revision,
                "based_on": based_on,
                "clear_based_on": clear_based_on or None,
            }.items()
            if v is not None
        }
        return self._fold(
            "set_schema_draft",
            lambda body: _view(self, draft=body, stored=stored_drafts(self.world)),
            project=project_name(project),
            kind=kind,
            classes=classes,
            note=note,
            **optional,
        )

    def draft_discard(self: Any, project: str, kind: str, times: int) -> Outcome:
        # `clear_schema_draft` answers whether a draft was there; REST answers 204 either way,
        # so the state left behind, read through the kernel, is what is compared.
        for _ in range(times):
            answer = self._fold(
                "clear_schema_draft",
                lambda body: ok(cleared=body["cleared"]),
                project=project_name(project),
                kind=kind,
            )
            if "refused" in answer:
                return answer
        return _view(self, stored=stored_drafts(self.world))

    def draft_publish(
        self: Any, project: str, kind: str, revision: int, allow_destructive: bool
    ) -> Outcome:
        return self._fold(
            "publish_schema_draft",
            lambda body: _view(
                self, **body, versions=stored_versions(self.world), stored=stored_drafts(self.world)
            ),
            project=project_name(project),
            kind=kind,
            revision=revision,
            allow_destructive=allow_destructive,
        )


NO_LIST = ("sdk", "rest", "cli")
EXTENDED = [SIGN, LANE]
DROP_SIGN = [LANE]
NARROWED = [PLAIN_SIGN]
GONE = "unknown"
KNOWN = "known"


def _s(name: str, stage: str, verb: str, surfaces: tuple[str, ...], **arguments: Any) -> Scenario:
    refusal = arguments.pop("refusal", None)
    prepare = arguments.pop("prepare", None)
    return Scenario(name, stage, verb, arguments, surfaces, refusal=refusal, prepare=prepare)


def _save(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "project": KNOWN,
        "kind": "curated",
        "classes": EXTENDED,
        "note": "",
        "revision": None,
        "based_on": None,
        "clear_based_on": False,
    }
    return base | overrides


def _publish(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "project": KNOWN,
        "kind": "curated",
        "revision": 1,
        "allow_destructive": False,
    }
    return base | overrides


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("geometries-listed", "empty", "geometry_list", {}, ("rest", "cli", "mcp")),
    _s(
        "schema-versions-listed", "schema", "schema_list", NO_LIST, project=KNOWN, prepare=_versions
    ),
    _s("schema-versions-listed-one", "schema", "schema_list", NO_LIST, project=KNOWN),
    _s("schema-versions-listed-before-any", "project", "schema_list", NO_LIST, project=KNOWN),
    _s(
        "schema-versions-listed-unknown-project",
        "project",
        "schema_list",
        NO_LIST,
        project=GONE,
        refusal="PROJECT_NOT_FOUND",
    ),
    _s(
        "schema-version-read",
        "schema",
        "schema_get_version",
        ALL,
        project=KNOWN,
        version=2,
        prepare=_versions,
    ),
    _s(
        "schema-version-read-first",
        "schema",
        "schema_get_version",
        ALL,
        project=KNOWN,
        version=1,
        prepare=_versions,
    ),
    _s(
        "schema-version-read-missing",
        "schema",
        "schema_get_version",
        ALL,
        project=KNOWN,
        version=9,
        refusal="SCHEMA_NOT_FOUND",
    ),
    _s(
        "schema-version-read-unknown-project",
        "schema",
        "schema_get_version",
        ALL,
        project=GONE,
        version=1,
        refusal="PROJECT_NOT_FOUND",
    ),
    _s("active-schema-read", "schema", "schema_get_active", ALL, project=KNOWN),
    _s(
        "active-schema-is-the-newest",
        "schema",
        "schema_get_active",
        ALL,
        project=KNOWN,
        prepare=_versions,
    ),
    _s(
        "active-schema-read-before-any",
        "project",
        "schema_get_active",
        ALL,
        project=KNOWN,
        refusal="SCHEMA_NOT_FOUND",
    ),
    _s(
        "active-schema-read-unknown-project",
        "schema",
        "schema_get_active",
        ALL,
        project=GONE,
        refusal="PROJECT_NOT_FOUND",
    ),
    _s(
        "schema-compared-additive",
        "schema",
        "schema_compare",
        ALL,
        project=KNOWN,
        from_version=1,
        to_version=2,
        prepare=_versions,
    ),
    _s(
        "schema-compared-destructive",
        "schema",
        "schema_compare",
        ALL,
        project=KNOWN,
        from_version=2,
        to_version=3,
        prepare=_versions,
    ),
    _s(
        "schema-compared-backwards",
        "schema",
        "schema_compare",
        ALL,
        project=KNOWN,
        from_version=3,
        to_version=1,
        prepare=_versions,
    ),
    _s(
        "schema-compared-with-itself",
        "schema",
        "schema_compare",
        ALL,
        project=KNOWN,
        from_version=1,
        to_version=1,
    ),
    _s(
        "schema-compared-missing-version",
        "schema",
        "schema_compare",
        ALL,
        project=KNOWN,
        from_version=1,
        to_version=9,
        refusal="SCHEMA_NOT_FOUND",
    ),
    _s(
        "schema-compared-unknown-project",
        "schema",
        "schema_compare",
        ALL,
        project=GONE,
        from_version=1,
        to_version=1,
        refusal="PROJECT_NOT_FOUND",
    ),
    _s(
        "schema-previewed-additive",
        "schema",
        "schema_preview",
        ALL,
        project=KNOWN,
        classes=EXTENDED,
    ),
    _s(
        "schema-previewed-narrowing",
        "schema",
        "schema_preview",
        ALL,
        project=KNOWN,
        classes=NARROWED,
    ),
    _s(
        "schema-previewed-orphaning-annotations",
        "promoted",
        "schema_preview",
        ALL,
        project=KNOWN,
        classes=DROP_SIGN,
    ),
    _s(
        "schema-previewed-unchanged",
        "promoted",
        "schema_preview",
        ALL,
        project=KNOWN,
        classes=[SIGN],
    ),
    _s(
        "schema-previewed-unknown-project",
        "schema",
        "schema_preview",
        ALL,
        project=GONE,
        classes=[SIGN],
        refusal="PROJECT_NOT_FOUND",
    ),
    _s(
        "blocking-assets-listed",
        "promoted",
        "schema_blocking",
        ALL,
        project=KNOWN,
        classes=DROP_SIGN,
        limit=None,
        offset=0,
    ),
    _s(
        "blocking-assets-paged",
        "promoted",
        "schema_blocking",
        ALL,
        project=KNOWN,
        classes=DROP_SIGN,
        limit=2,
        offset=1,
    ),
    _s(
        "blocking-assets-past-the-end",
        "promoted",
        "schema_blocking",
        ALL,
        project=KNOWN,
        classes=DROP_SIGN,
        limit=2,
        offset=5,
    ),
    _s(
        "blocking-assets-of-an-additive-proposal",
        "promoted",
        "schema_blocking",
        ALL,
        project=KNOWN,
        classes=EXTENDED,
        limit=None,
        offset=0,
    ),
    _s(
        "blocking-assets-unknown-project",
        "promoted",
        "schema_blocking",
        ALL,
        project=GONE,
        classes=DROP_SIGN,
        limit=None,
        offset=0,
        refusal="PROJECT_NOT_FOUND",
    ),
    _s(
        "draft-read-saved",
        "schema",
        "draft_get",
        ALL,
        project=KNOWN,
        kind="curated",
        prepare=_draft(EXTENDED, note="add lane", based_on=1),
    ),
    _s(
        "draft-read-none",
        "schema",
        "draft_get",
        ALL,
        project=KNOWN,
        kind="curated",
        refusal="SCHEMA_DRAFT_NOT_FOUND",
    ),
    _s(
        "draft-read-of-the-other-kind",
        "schema",
        "draft_get",
        ALL,
        project=KNOWN,
        kind="annotation",
        refusal="SCHEMA_DRAFT_NOT_FOUND",
        prepare=_draft(EXTENDED),
    ),
    _s(
        "draft-read-unknown-project",
        "schema",
        "draft_get",
        ALL,
        project=GONE,
        kind="curated",
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario("draft-created", "schema", "draft_save", _save(note="add lane", based_on=1), ALL),
    Scenario(
        "draft-created-of-the-annotation-kind",
        "schema",
        "draft_save",
        _save(kind="annotation"),
        ALL,
    ),
    Scenario(
        "draft-created-beside-the-other-kind",
        "schema",
        "draft_save",
        _save(kind="annotation", classes=[SIGN]),
        ALL,
        prepare=_draft(EXTENDED, note="curated"),
    ),
    Scenario(
        "draft-created-incomplete",
        "schema",
        "draft_save",
        _save(classes=[BLANK, LANE]),
        ALL,
    ),
    Scenario(
        "draft-overwritten-keeps-its-based-on",
        "schema",
        "draft_save",
        _save(revision=1, classes=[LANE], note="second"),
        ALL,
        prepare=_draft(EXTENDED, based_on=1),
    ),
    Scenario(
        "draft-overwritten-moves-its-based-on",
        "schema",
        "draft_save",
        _save(revision=1, based_on=2),
        ALL,
        prepare=_draft(EXTENDED, based_on=1),
    ),
    Scenario(
        "draft-overwritten-clears-its-based-on",
        "schema",
        "draft_save",
        _save(revision=1, clear_based_on=True),
        ALL,
        prepare=_draft(EXTENDED, based_on=1),
    ),
    Scenario(
        "draft-create-over-an-existing-one",
        "schema",
        "draft_save",
        _save(),
        ALL,
        refusal="STALE_WRITE",
        prepare=_draft(EXTENDED),
    ),
    Scenario(
        "draft-overwrite-of-a-stale-revision",
        "schema",
        "draft_save",
        _save(revision=7),
        ALL,
        refusal="STALE_WRITE",
        prepare=_draft(EXTENDED),
    ),
    Scenario(
        "draft-saved-unknown-project",
        "schema",
        "draft_save",
        _save(project=GONE),
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "draft-discarded",
        "schema",
        "draft_discard",
        {"project": KNOWN, "kind": "curated", "times": 1},
        ALL,
        prepare=_draft(EXTENDED),
    ),
    Scenario(
        "draft-discarded-twice",
        "schema",
        "draft_discard",
        {"project": KNOWN, "kind": "curated", "times": 2},
        ALL,
        prepare=_draft(EXTENDED),
    ),
    Scenario(
        "draft-discarded-when-there-is-none",
        "schema",
        "draft_discard",
        {"project": KNOWN, "kind": "curated", "times": 1},
        ALL,
    ),
    Scenario(
        "draft-discard-leaves-the-other-kind",
        "schema",
        "draft_discard",
        {"project": KNOWN, "kind": "annotation", "times": 1},
        ALL,
        prepare=_both_kinds,
    ),
    Scenario(
        "draft-discarded-unknown-project",
        "schema",
        "draft_discard",
        {"project": GONE, "kind": "curated", "times": 1},
        ("sdk", "rest", "mcp"),
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "draft-published-onto-the-open-batch",
        "open",
        "draft_publish",
        _publish(),
        ALL,
        prepare=_draft(EXTENDED, note="add lane", based_on=1),
    ),
    Scenario(
        "draft-published-as-annotation-work",
        "schema",
        "draft_publish",
        _publish(kind="annotation"),
        ALL,
        prepare=_draft(EXTENDED, kind="annotation", note="needed mid-labeling"),
    ),
    Scenario(
        "draft-published-unchanged",
        "schema",
        "draft_publish",
        _publish(),
        ALL,
        prepare=_draft([SIGN]),
    ),
    Scenario(
        "draft-published-narrowing-needs-consent",
        "schema",
        "draft_publish",
        _publish(),
        ALL,
        refusal="DESTRUCTIVE_SCHEMA_CHANGE",
        prepare=_draft(NARROWED),
    ),
    Scenario(
        "draft-published-narrowing-with-consent",
        "schema",
        "draft_publish",
        _publish(allow_destructive=True),
        ALL,
        prepare=_draft(NARROWED),
    ),
    Scenario(
        "draft-published-orphaning-annotations",
        "promoted",
        "draft_publish",
        _publish(allow_destructive=True),
        ALL,
        refusal="SCHEMA_CHANGE_WOULD_ORPHAN",
        prepare=_draft(DROP_SIGN),
    ),
    Scenario(
        "draft-published-with-an-unfinished-class",
        "schema",
        "draft_publish",
        _publish(),
        ALL,
        refusal="INVALID_SCHEMA",
        prepare=_draft([BLANK]),
    ),
    Scenario(
        "draft-published-at-a-stale-revision",
        "schema",
        "draft_publish",
        _publish(revision=4),
        ALL,
        refusal="STALE_WRITE",
        prepare=_draft(EXTENDED),
    ),
    Scenario(
        "draft-published-with-none-saved",
        "schema",
        "draft_publish",
        _publish(),
        ALL,
        refusal="SCHEMA_DRAFT_NOT_FOUND",
    ),
    Scenario(
        "draft-published-unknown-project",
        "schema",
        "draft_publish",
        _publish(project=GONE),
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
)
