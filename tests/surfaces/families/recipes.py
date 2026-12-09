"""Behavioral parity scenarios for the `recipes` operation family (#1627)."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError
from tests.cli._flow import runner
from tests.mcp._flow import call as mcp_call
from tests.mcp._flow import call_destructive as mcp_call_destructive
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import Outcome, _envelope, ok, plain, refused
from tests.surfaces._world import PROJECT, World

from visionset import wire
from visionset.cli.main import app
from visionset.formats import registry
from visionset.kernel.domain import RecipeSpec
from visionset.kernel.ports import resolve_target
from visionset.kernel.services import PreprocessingRecipeService, WorkspaceService
from visionset.preprocessing import registry as preprocessing_registry

LETTERBOX: dict[str, Any] = {
    "target": None,
    "steps": [{"kind": "resize", "strategy": "letterbox", "width": 64, "height": 32}],
    "variants_per_asset": 0,
}
AUGMENTING: dict[str, Any] = {
    "target": None,
    "steps": [
        {"kind": "resize", "strategy": "stretch", "width": 64, "height": 64},
        {"kind": "augment", "op": "hflip", "amount": 0.2},
    ],
    "variants_per_asset": 2,
}
BROKEN: dict[str, Any] = {"target": None, "steps": [], "variants_per_asset": 3}


def _recipe(name: str, spec: dict[str, Any]) -> Any:
    def make(world: World) -> None:
        assert world.project_id is not None
        with WorkspaceService.open(world.root) as workspace:
            made = PreprocessingRecipeService(workspace).create(world.project_id, name, _spec(spec))
        world.named[f"recipe-{name}"] = made.id

    return make


def _stored(*recipes: Any) -> Any:
    def prepare(world: World) -> None:
        for recipe in recipes:
            recipe(world)

    return prepare


def _project(world: World, project: str) -> UUID:
    assert world.project_id is not None
    return uuid4() if project == "unknown" else world.project_id


def _stable(document: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in document.items() if k != "updated_at"}


def _state(world: World) -> list[dict[str, Any]]:
    """The project's recipes as the kernel holds them, read the same way on every surface."""
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        recipes = PreprocessingRecipeService(workspace)
        usage = recipes.usage(world.project_id)
        return [
            _stable(plain(wire.preprocessing_recipe(one, used_by=usage.get(one.name))))
            for one in recipes.list(world.project_id)
        ]


def _guard(act: Any) -> Any:
    def guarded(workspace: WorkspaceService) -> Outcome:
        try:
            return act(workspace)
        except ValidationError:
            return refused("VALIDATION_ERROR", None)

    return guarded


def _spec(document: dict[str, Any]) -> RecipeSpec:
    return RecipeSpec.model_validate(document)


def _validation(outcome: Outcome) -> Outcome:
    """A spec the grammar refuses is one code on every surface; its message is the transport's.

    REST lists the failing fields, the CLI prints a sentence, and MCP rejects the tool arguments
    before the tool runs (`mcp.md`: an argument the schema refuses is `isError`), so only the code
    is compared.
    """
    found = outcome.get("refused")
    if found is not None and found["code"] == "VALIDATION_ERROR":
        return refused("VALIDATION_ERROR", None)
    return outcome


def _mcp(
    surface: Any, tool: str, shape: Any, *, destructive: bool = False, **arguments: Any
) -> Outcome:
    result = (mcp_call_destructive if destructive else mcp_call)(tool, **arguments)
    if result.is_error:
        assert "validation error" in result.content[0].text, result.content
        return refused("VALIDATION_ERROR", None)
    body = result.structured_content
    assert body is not None
    if "error" in body:
        return _validation(_envelope(body, surface.names))
    return shape(body)


def _answer(surface: Any, document: dict[str, Any] | None) -> Outcome:
    return ok(
        answered=None if document is None else surface._scrub(_stable(document)),
        stored=surface._scrub(_state(surface.world)),
    )


def _page(surface: Any, page: dict[str, Any]) -> Outcome:
    return ok(items=surface._scrub([_stable(one) for one in page["items"]]), total=page["total"])


def _catalog_run(command: str) -> tuple[int, Any]:
    """A catalog command is a property of the build and takes no workspace."""
    result = runner.invoke(app, ["recipe", command, "--json"])
    return result.exit_code, json.loads(result.stdout)


def _catalog(page: dict[str, Any]) -> Outcome:
    return ok(items=page["items"], total=page["total"])


def _recipe_id(world: World, name: str) -> str | None:
    return next((one["id"] for one in _state(world) if one["name"] == name), None)


def _removed(surface: Any, name: str, recipe_id: str) -> Outcome:
    """A delete answers with the removed recipe's id on the CLI and MCP; REST's 204 has no body."""
    return ok(
        removed=surface._scrub({"name": name, "id": recipe_id}),
        stored=surface._scrub(_state(surface.world)),
    )


def _preview(surface: Any, document: dict[str, Any], image: bytes) -> Outcome:
    shown = {key: value for key, value in document.items() if key != "image_base64"}
    return ok(
        preview=surface._scrub(shown),
        image_sha256=hashlib.sha256(image).hexdigest(),
        image_bytes=len(image),
    )


def _asset_id(surface: Any, asset: int | None) -> UUID:
    return uuid4() if asset is None else surface._asset(asset)


def _spec_file(surface: Any, spec: dict[str, Any]) -> str:
    path = surface.scratch / "recipe-spec.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return str(path)


class SdkVerbs:
    def recipe_create(self, name: str, spec: dict[str, Any], *, project: str = "known") -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            recipes = PreprocessingRecipeService(ws)
            project_id = _project(self.world, project)
            made = recipes.create(project_id, name, _spec(spec))
            used = recipes.usage(project_id).get(made.name)
            return _answer(self, plain(wire.preprocessing_recipe(made, used_by=used)))

        return self._try(_guard(act))

    def recipe_get(self, name: str, *, project: str = "known") -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            recipes = PreprocessingRecipeService(ws)
            project_id = _project(self.world, project)
            found = recipes.get(project_id, name)
            used = recipes.usage(project_id).get(found.name)
            return _answer(self, plain(wire.preprocessing_recipe(found, used_by=used)))

        return self._try(act)

    def recipe_list(self, *, project: str = "known") -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            recipes = PreprocessingRecipeService(ws)
            project_id = _project(self.world, project)
            found = recipes.list(project_id)
            usage = recipes.usage(project_id)
            page = [plain(wire.preprocessing_recipe(r, used_by=usage.get(r.name))) for r in found]
            return ok(items=self._scrub([_stable(one) for one in page]), total=len(page))

        return self._try(act)

    def recipe_update(
        self, name: str, spec: dict[str, Any], *, rename: str | None = None, project: str = "known"
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            recipes = PreprocessingRecipeService(ws)
            project_id = _project(self.world, project)
            updated = recipes.update(project_id, name, spec=_spec(spec), new_name=rename)
            used = recipes.usage(project_id).get(updated.name)
            return _answer(self, plain(wire.preprocessing_recipe(updated, used_by=used)))

        return self._try(_guard(act))

    def recipe_delete(self, name: str, *, confirm: bool = True, project: str = "known") -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            removed = PreprocessingRecipeService(ws).delete(_project(self.world, project), name)
            return _removed(self, name, str(removed.id))

        return self._try(act)

    def recipe_preview(
        self,
        spec: dict[str, Any],
        *,
        asset: int | None = 0,
        variant: int = 0,
        showcase: bool = False,
        target: str | None = None,
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            assert self.world.project_id is not None
            preview = PreprocessingRecipeService(ws).preview(
                self.world.project_id,
                _spec(spec),
                _asset_id(self, asset),
                variant=variant,
                drivers=preprocessing_registry.drivers(),
                showcase=showcase,
                target=None if target is None else resolve_target(registry.exporters(), target)[1],
            )
            return _preview(self, plain(wire.preprocessing_preview(preview)), preview.image)

        return self._try(_guard(act))


class RestVerbs:
    def _recipe_path(self, project: str, *name: str) -> str:
        return "/".join([f"/projects/{_project(self.world, project)}/preprocessing-recipes", *name])

    def recipe_create(self, name: str, spec: dict[str, Any], *, project: str = "known") -> Outcome:
        response = self.client.post(self._recipe_path(project), json={"name": name, "spec": spec})
        return _validation(
            self._fold(self._answer(response, 201), lambda body: _answer(self, body))
        )

    def recipe_get(self, name: str, *, project: str = "known") -> Outcome:
        response = self.client.get(self._recipe_path(project, name))
        return self._fold(self._answer(response, 200), lambda body: _answer(self, body))

    def recipe_list(self, *, project: str = "known") -> Outcome:
        response = self.client.get(self._recipe_path(project))
        return self._fold(self._answer(response, 200), lambda body: _page(self, body))

    def recipe_update(
        self, name: str, spec: dict[str, Any], *, rename: str | None = None, project: str = "known"
    ) -> Outcome:
        response = self.client.put(
            self._recipe_path(project, name), json={"name": rename or name, "spec": spec}
        )
        return _validation(
            self._fold(self._answer(response, 200), lambda body: _answer(self, body))
        )

    def recipe_delete(self, name: str, *, confirm: bool = True, project: str = "known") -> Outcome:
        removed = _recipe_id(self.world, name)
        response = self.client.delete(self._recipe_path(project, name))
        return self._fold(self._answer(response, 204), lambda _: _removed(self, name, removed))

    def recipe_preview(
        self,
        spec: dict[str, Any],
        *,
        asset: int | None = 0,
        variant: int = 0,
        showcase: bool = False,
        target: str | None = None,
    ) -> Outcome:
        response = self.client.post(
            f"/projects/{self.world.project_id}/preprocessing-preview",
            json={
                "spec": spec,
                "asset_id": str(_asset_id(self, asset)),
                "variant": variant,
                "showcase": showcase,
                "target": target,
            },
        )
        return _validation(
            self._fold(
                self._answer(response, 200),
                lambda body: _preview(self, body, base64.b64decode(body["image_base64"])),
            )
        )

    def recipe_operations(self) -> Outcome:
        response = self.client.get("/augmentation-operations")
        return self._fold(self._answer(response, 200), lambda body: _catalog(body))

    def recipe_presets(self) -> Outcome:
        response = self.client.get("/recipe-presets")
        return self._fold(self._answer(response, 200), lambda body: _catalog(body))


class CliVerbs:
    def _recipe_run(self, verb: str, name: str, project: str, *argv: str) -> tuple[int, Any]:
        return self._run(
            "recipe",
            verb,
            name,
            "--project",
            "no-such-project" if project == "unknown" else PROJECT,
            *argv,
        )

    def recipe_create(self, name: str, spec: dict[str, Any], *, project: str = "known") -> Outcome:
        code, body = self._recipe_run("create", name, project, "--spec", _spec_file(self, spec))
        return _validation(self._fold(code, body, lambda found: _answer(self, found)))

    def recipe_get(self, name: str, *, project: str = "known") -> Outcome:
        code, body = self._recipe_run("show", name, project)
        return self._fold(code, body, lambda found: _answer(self, found))

    def recipe_list(self, *, project: str = "known") -> Outcome:
        code, body = self._run(
            "recipe", "list", "--project", "no-such-project" if project == "unknown" else PROJECT
        )
        return self._fold(code, body, lambda found: _page(self, found))

    def recipe_update(
        self, name: str, spec: dict[str, Any], *, rename: str | None = None, project: str = "known"
    ) -> Outcome:
        renamed = [] if rename is None else ["--rename", rename]
        code, body = self._recipe_run(
            "update", name, project, "--spec", _spec_file(self, spec), *renamed
        )
        return _validation(self._fold(code, body, lambda found: _answer(self, found)))

    def recipe_delete(self, name: str, *, confirm: bool = True, project: str = "known") -> Outcome:
        code, body = self._recipe_run("delete", name, project)
        return self._fold(code, body, lambda found: _removed(self, name, found["deleted"]["id"]))

    def recipe_preview(
        self,
        spec: dict[str, Any],
        *,
        asset: int | None = 0,
        variant: int = 0,
        showcase: bool = False,
        target: str | None = None,
    ) -> Outcome:
        output = self.scratch / "preview.png"
        code, body = self._run(
            "recipe",
            "preview",
            "--project",
            PROJECT,
            "--asset",
            str(_asset_id(self, asset)),
            "--output",
            str(output),
            "--spec",
            _spec_file(self, spec),
            "--variant",
            str(variant),
            *(["--showcase"] if showcase else []),
            *([] if target is None else ["--target", target]),
        )
        return _validation(
            self._fold(
                code,
                body,
                lambda found: _preview(
                    self,
                    {k: v for k, v in found.items() if k not in {"path", "bytes"}},
                    output.read_bytes(),
                ),
            )
        )

    def recipe_operations(self) -> Outcome:
        return self._fold(*_catalog_run("operations"), _catalog)

    def recipe_presets(self) -> Outcome:
        return self._fold(*_catalog_run("presets"), _catalog)


class McpVerbs:
    def recipe_create(self, name: str, spec: dict[str, Any], *, project: str = "known") -> Outcome:
        return _mcp(
            self,
            "create_preprocessing_recipe",
            lambda body: _answer(self, body),
            project="no-such-project" if project == "unknown" else PROJECT,
            name=name,
            spec=spec,
        )

    def recipe_get(self, name: str, *, project: str = "known") -> Outcome:
        return self._fold(
            "get_preprocessing_recipe",
            lambda body: _answer(self, body),
            project="no-such-project" if project == "unknown" else PROJECT,
            name=name,
        )

    def recipe_list(self, *, project: str = "known") -> Outcome:
        return self._fold(
            "list_preprocessing_recipes",
            lambda body: _page(self, body),
            project="no-such-project" if project == "unknown" else PROJECT,
        )

    def recipe_update(
        self, name: str, spec: dict[str, Any], *, rename: str | None = None, project: str = "known"
    ) -> Outcome:
        return _mcp(
            self,
            "update_preprocessing_recipe",
            lambda body: _answer(self, body),
            project="no-such-project" if project == "unknown" else PROJECT,
            name=name,
            spec=spec,
            new_name=rename,
        )

    def recipe_delete(self, name: str, *, confirm: bool = True, project: str = "known") -> Outcome:
        return self._fold(
            "delete_preprocessing_recipe",
            lambda body: _removed(self, name, body["deleted"]["id"]),
            destructive=True,
            project="no-such-project" if project == "unknown" else PROJECT,
            name=name,
            confirm=confirm,
        )

    def recipe_operations(self) -> Outcome:
        return self._fold("list_augmentation_operations", _catalog)

    def recipe_presets(self) -> Outcome:
        return self._fold("list_recipe_presets", _catalog)


PREVIEWING = ("sdk", "rest", "cli")
CATALOGS = ("rest", "cli", "mcp")


def _create(name: str, spec: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"name": name, "spec": spec, **extra}


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("recipe-operations", "empty", "recipe_operations", {}, CATALOGS),
    Scenario("recipe-presets", "empty", "recipe_presets", {}, CATALOGS),
    Scenario(
        "recipe-create",
        "project",
        "recipe_create",
        _create("lb", LETTERBOX),
        ALL,
        expected={"answered.name": "lb", "answered.spec.variants_per_asset": 0},
    ),
    Scenario(
        "recipe-create-augmenting", "project", "recipe_create", _create("aug", AUGMENTING), ALL
    ),
    Scenario(
        "recipe-create-name-taken",
        "project",
        "recipe_create",
        _create("lb", AUGMENTING),
        ALL,
        refusal="PREPROCESSING_RECIPE_NAME_TAKEN",
        prepare=_recipe("lb", LETTERBOX),
    ),
    Scenario(
        "recipe-create-bad-name",
        "project",
        "recipe_create",
        _create("Bad Name", LETTERBOX),
        ALL,
        refusal="INVALID_NAME",
    ),
    Scenario(
        "recipe-create-unknown-project",
        "project",
        "recipe_create",
        _create("lb", LETTERBOX, project="unknown"),
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "recipe-create-broken-spec",
        "project",
        "recipe_create",
        _create("lb", BROKEN),
        ALL,
        refusal="VALIDATION_ERROR",
    ),
    Scenario(
        "recipe-get",
        "project",
        "recipe_get",
        {"name": "aug"},
        ALL,
        prepare=_stored(_recipe("lb", LETTERBOX), _recipe("aug", AUGMENTING)),
    ),
    Scenario(
        "recipe-get-unknown",
        "project",
        "recipe_get",
        {"name": "nope"},
        ALL,
        refusal="PREPROCESSING_RECIPE_NOT_FOUND",
        prepare=_recipe("lb", LETTERBOX),
    ),
    Scenario(
        "recipe-get-unknown-project",
        "project",
        "recipe_get",
        {"name": "lb", "project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "recipe-list",
        "project",
        "recipe_list",
        {},
        ALL,
        prepare=_stored(_recipe("lb", LETTERBOX), _recipe("aug", AUGMENTING)),
    ),
    Scenario("recipe-list-empty", "project", "recipe_list", {}, ALL),
    Scenario(
        "recipe-list-unknown-project",
        "project",
        "recipe_list",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "recipe-update",
        "project",
        "recipe_update",
        {"name": "lb", "spec": AUGMENTING},
        ALL,
        prepare=_stored(_recipe("lb", LETTERBOX), _recipe("other", LETTERBOX)),
        expected={
            "answered.spec.variants_per_asset": 2,
            "answered.spec.steps.0.strategy": "stretch",
        },
    ),
    Scenario(
        "recipe-update-rename",
        "project",
        "recipe_update",
        {"name": "lb", "spec": AUGMENTING, "rename": "renamed"},
        ALL,
        prepare=_recipe("lb", LETTERBOX),
        expected={"answered.name": "renamed", "answered.id": "<recipe-lb>"},
    ),
    Scenario(
        "recipe-update-rename-taken",
        "project",
        "recipe_update",
        {"name": "lb", "spec": LETTERBOX, "rename": "other"},
        ALL,
        refusal="PREPROCESSING_RECIPE_NAME_TAKEN",
        prepare=_stored(_recipe("lb", LETTERBOX), _recipe("other", AUGMENTING)),
    ),
    Scenario(
        "recipe-update-bad-new-name",
        "project",
        "recipe_update",
        {"name": "lb", "spec": LETTERBOX, "rename": "Bad Name"},
        ALL,
        refusal="INVALID_NAME",
        prepare=_recipe("lb", LETTERBOX),
    ),
    Scenario(
        "recipe-update-unknown",
        "project",
        "recipe_update",
        {"name": "nope", "spec": LETTERBOX},
        ALL,
        refusal="PREPROCESSING_RECIPE_NOT_FOUND",
        prepare=_recipe("lb", LETTERBOX),
    ),
    Scenario(
        "recipe-update-broken-spec",
        "project",
        "recipe_update",
        {"name": "lb", "spec": BROKEN},
        ALL,
        refusal="VALIDATION_ERROR",
        prepare=_recipe("lb", LETTERBOX),
    ),
    Scenario(
        "recipe-delete",
        "project",
        "recipe_delete",
        {"name": "lb"},
        ALL,
        prepare=_stored(_recipe("lb", LETTERBOX), _recipe("aug", AUGMENTING)),
        expected={"removed": {"name": "lb", "id": "<recipe-lb>"}, "stored.0.name": "aug"},
    ),
    Scenario(
        "recipe-delete-unknown",
        "project",
        "recipe_delete",
        {"name": "nope"},
        ALL,
        refusal="PREPROCESSING_RECIPE_NOT_FOUND",
        prepare=_recipe("lb", LETTERBOX),
    ),
    Scenario(
        "recipe-delete-unknown-project",
        "project",
        "recipe_delete",
        {"name": "lb", "project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "recipe-delete-unconfirmed-mcp",
        "project",
        "recipe_delete",
        {"name": "lb", "confirm": False},
        ("mcp",),
        refusal="CONFIRMATION_REQUIRED",
        prepare=_recipe("lb", LETTERBOX),
    ),
    Scenario("recipe-preview-base", "promoted", "recipe_preview", {"spec": AUGMENTING}, PREVIEWING),
    Scenario(
        "recipe-preview-showcase-variant",
        "promoted",
        "recipe_preview",
        {"spec": AUGMENTING, "variant": 2, "showcase": True, "asset": 1},
        PREVIEWING,
    ),
    Scenario(
        "recipe-preview-unknown-asset",
        "promoted",
        "recipe_preview",
        {"spec": AUGMENTING, "asset": None},
        PREVIEWING,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "recipe-preview-unknown-target",
        "promoted",
        "recipe_preview",
        {"spec": LETTERBOX, "target": "no-such-target"},
        PREVIEWING,
        refusal="EXPORT_TARGET_NOT_FOUND",
    ),
    Scenario(
        "recipe-preview-broken-spec",
        "promoted",
        "recipe_preview",
        {"spec": BROKEN},
        PREVIEWING,
        refusal="VALIDATION_ERROR",
    ),
)
