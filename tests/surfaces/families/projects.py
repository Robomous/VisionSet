"""Behavioral parity scenarios for the `projects` operation family (#1627)."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID, uuid4

from tests.cli._flow import RENDERING, _rich_rendering, runner
from tests.mcp._flow import call as mcp_call
from tests.surfaces._scenario import ALL, KERNEL_AND_HTTP, NO_MCP, Scenario
from tests.surfaces._surfaces import Outcome, ok, plain
from tests.surfaces._world import PROJECT, World

from visionset import wire
from visionset.cli.main import app
from visionset.kernel.services import (
    JobService,
    ProjectService,
    SummaryService,
    WorkspaceService,
)
from visionset.server.models import HomeOut

UNKNOWN = "no-such-project"
NO_SDK = ("rest", "cli", "mcp")


def clockless(value: Any) -> Any:
    """``value`` with each ``*_at`` clock reduced to whether it was set; clocks differ per run."""
    if isinstance(value, dict):
        return {
            k: ("<time>" if v is not None else None) if k.endswith("_at") else clockless(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [clockless(item) for item in value]
    return value


def project_id(world: World, project: str) -> UUID:
    return uuid4() if project == "unknown" else _known(world)


def _known(world: World) -> UUID:
    assert world.project_id is not None
    return world.project_id


def project_name(project: str) -> str:
    return UNKNOWN if project == "unknown" else PROJECT


def other_project(world: World) -> None:
    with WorkspaceService.open(world.root) as workspace:
        created = ProjectService(workspace).create("Night-Drive", "after dark")
    world.named["other"] = created.id


def stored_projects(world: World) -> list[dict[str, Any]]:
    """Every project the workspace holds now, with its dataset, read through the kernel."""
    with WorkspaceService.open(world.root) as workspace:
        service = ProjectService(workspace)
        return [
            {
                "project": plain(wire.project(one, service.preview(one.id))),
                "dataset": plain(wire.dataset(service.get_dataset(one.id))),
            }
            for one in service.list()
        ]


def _view(self: Any, **fields: Any) -> Outcome:
    return self._scrub(ok(**clockless(plain(fields))))


@contextmanager
def _environment(variables: dict[str, str]) -> Iterator[None]:
    before = {k: os.environ.get(k) for k in variables}
    os.environ.update(variables)
    try:
        yield
    finally:
        for key, value in before.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _cli_bare(*argv: str) -> tuple[int, Any]:
    with _rich_rendering():
        result = runner.invoke(app, [*argv, "--json"], env=RENDERING, color=True)
    return result.exit_code, json.loads(result.stdout)


class SdkVerbs:
    def home_get(self: Any) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            document = json.loads(HomeOut.of(SummaryService(ws).summary()).model_dump_json())
            return _view(self, **document)

        return self._try(act)

    def project_list(self: Any) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            service = ProjectService(ws)
            previews, digests = service.previews(), service.digests()
            items = [
                wire.project_list_item(p, previews.get(p.id), digests[p.id])
                for p in service.list()
                if p.id in digests
            ]
            return _view(self, **wire.page(items))

        return self._try(act)

    def project_create(self: Any, name: str, description: str | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            created = ProjectService(ws).create(name, description)
            return _view(
                self, project=wire.project(created, None), stored=stored_projects(self.world)
            )

        return self._try(act)

    def project_get(self: Any, project: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            service = ProjectService(ws)
            found = service.get(project_id(self.world, project))
            return _view(self, project=wire.project(found, service.preview(found.id)))

        return self._try(act)

    def project_update(
        self: Any, project: str, name: str | None, description: str | None
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            service = ProjectService(ws)
            updated = service.update(
                project_id(self.world, project), name=name, description=description
            )
            return _view(
                self,
                project=wire.project(updated, service.preview(updated.id)),
                stored=stored_projects(self.world),
            )

        return self._try(act)

    def project_delete(self: Any, project: str, confirm: bool) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            ProjectService(ws).delete(project_id(self.world, project), confirm=confirm)
            return _view(self, deleted=True, stored=stored_projects(self.world))

        return self._try(act)

    def project_stats(self: Any, project: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            stats = ProjectService(ws).stats(project_id(self.world, project))
            return _view(self, **wire.project_stats(stats))

        return self._try(act)

    def project_progress(self: Any, project: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            counts = JobService(ws).project_progress(project_id(self.world, project))
            return _view(self, **wire.progress_counts(counts))

        return self._try(act)


class RestVerbs:
    def home_get(self: Any) -> Outcome:
        answer = self._answer(self.client.get("/home"), 200)
        return self._fold(answer, lambda body: _view(self, **body))

    def settings_get(self: Any, environment: dict[str, str]) -> Outcome:
        with _environment(environment):
            answer = self._answer(self.client.get("/settings"), 200)
        return self._fold(answer, lambda body: _view(self, **body))

    def project_list(self: Any) -> Outcome:
        answer = self._answer(self.client.get("/projects"), 200)
        return self._fold(answer, lambda body: _view(self, **body))

    def project_create(self: Any, name: str, description: str | None) -> Outcome:
        response = self.client.post("/projects", json={"name": name, "description": description})
        return self._fold(
            self._answer(response, 201),
            lambda body: _view(self, project=body, stored=stored_projects(self.world)),
        )

    def project_get(self: Any, project: str) -> Outcome:
        response = self.client.get(f"/projects/{project_id(self.world, project)}")
        return self._fold(self._answer(response, 200), lambda body: _view(self, project=body))

    def project_update(
        self: Any, project: str, name: str | None, description: str | None
    ) -> Outcome:
        response = self.client.patch(
            f"/projects/{project_id(self.world, project)}",
            json={"name": name, "description": description},
        )
        return self._fold(
            self._answer(response, 200),
            lambda body: _view(self, project=body, stored=stored_projects(self.world)),
        )

    def project_delete(self: Any, project: str, confirm: bool) -> Outcome:
        response = self.client.delete(
            f"/projects/{project_id(self.world, project)}", params={"confirm": confirm}
        )
        return self._fold(
            self._answer(response, 204),
            lambda _: _view(self, deleted=True, stored=stored_projects(self.world)),
        )

    def project_stats(self: Any, project: str) -> Outcome:
        response = self.client.get(f"/projects/{project_id(self.world, project)}/stats")
        return self._fold(self._answer(response, 200), lambda body: _view(self, **body))

    def project_progress(self: Any, project: str) -> Outcome:
        response = self.client.get(f"/projects/{project_id(self.world, project)}/progress")
        return self._fold(self._answer(response, 200), lambda body: _view(self, **body))


class CliVerbs:
    def settings_get(self: Any, environment: dict[str, str]) -> Outcome:
        with _environment(environment):
            code, body = _cli_bare("settings")
        return self._fold(code, body, lambda found: _view(self, **found))

    def project_list(self: Any) -> Outcome:
        code, body = self._run("project", "list")
        return self._fold(code, body, lambda found: _view(self, **found))

    def project_create(self: Any, name: str, description: str | None) -> Outcome:
        flags = [] if description is None else ["--description", description]
        code, body = self._run("project", "create", name, *flags)
        return self._fold(
            code, body, lambda found: _view(self, project=found, stored=stored_projects(self.world))
        )

    def project_get(self: Any, project: str) -> Outcome:
        code, body = self._run("project", "show", project_name(project))
        return self._fold(code, body, lambda found: _view(self, project=found))

    def project_update(
        self: Any, project: str, name: str | None, description: str | None
    ) -> Outcome:
        flags = [
            *([] if name is None else ["--name", name]),
            *([] if description is None else ["--description", description]),
        ]
        code, body = self._run("project", "update", project_name(project), *flags)
        return self._fold(
            code, body, lambda found: _view(self, project=found, stored=stored_projects(self.world))
        )

    def project_delete(self: Any, project: str, confirm: bool) -> Outcome:
        flags = ["--yes"] if confirm else []
        code, body = self._run("project", "delete", project_name(project), *flags)
        return self._fold(
            code, body, lambda _: _view(self, deleted=True, stored=stored_projects(self.world))
        )

    def project_stats(self: Any, project: str) -> Outcome:
        code, body = self._run("project", "stats", project_name(project))
        return self._fold(code, body, lambda found: _view(self, **found))

    def project_progress(self: Any, project: str) -> Outcome:
        code, body = self._run("project", "progress", project_name(project))
        return self._fold(code, body, lambda found: _view(self, **found))


class McpVerbs:
    def settings_get(self: Any, environment: dict[str, str]) -> Outcome:
        with _environment(environment):
            result = mcp_call("get_workspace_settings")
        assert not result.is_error and result.structured_content is not None
        return _view(self, **result.structured_content)

    def project_list(self: Any) -> Outcome:
        return self._fold("list_projects", lambda body: _view(self, **body))

    def project_create(self: Any, name: str, description: str | None) -> Outcome:
        def shape(body: dict[str, Any]) -> Outcome:
            stored = stored_projects(self.world)
            # MCP answers with the new project's dataset beside it; the kernel's own is compared.
            assert [body["dataset"]] == [
                one["dataset"] for one in stored if one["project"]["id"] == body["project"]["id"]
            ]
            return _view(self, project=body["project"], stored=stored)

        return self._fold("create_project", shape, name=name, description=description)

    def project_get(self: Any, project: str) -> Outcome:
        def shape(body: dict[str, Any]) -> Outcome:
            # `get_project` folds the dataset and the progress counts into one answer; the
            # project is what the other doors state, and `project_progress` compares the counts.
            return _view(self, project=body["project"])

        return self._fold("get_project", shape, project=project_name(project))

    def project_update(
        self: Any, project: str, name: str | None, description: str | None
    ) -> Outcome:
        arguments = {
            k: v for k, v in {"name": name, "description": description}.items() if v is not None
        }
        return self._fold(
            "update_project",
            lambda body: _view(self, project=body, stored=stored_projects(self.world)),
            project=project_name(project),
            **arguments,
        )

    def project_delete(self: Any, project: str, confirm: bool) -> Outcome:
        return self._fold(
            "delete_project",
            lambda _: _view(self, deleted=True, stored=stored_projects(self.world)),
            destructive=True,
            project=project_name(project),
            confirm=confirm,
        )

    def project_progress(self: Any, project: str) -> Outcome:
        # No tool of its own: `get_project` carries the counts as `progress`.
        return self._fold(
            "get_project",
            lambda body: _view(self, **body["progress"]),
            project=project_name(project),
        )


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("home-of-an-empty-workspace", "empty", "home_get", {}, KERNEL_AND_HTTP),
    Scenario("home-resumes-the-open-batch", "open", "home_get", {}, KERNEL_AND_HTTP),
    Scenario(
        "home-with-two-projects",
        "released",
        "home_get",
        {},
        KERNEL_AND_HTTP,
        prepare=other_project,
    ),
    Scenario("settings-default", "empty", "settings_get", {"environment": {}}, NO_SDK),
    Scenario(
        "settings-tuned",
        "empty",
        "settings_get",
        {"environment": {"VISIONSET_JOB_WORKERS": "3"}},
        NO_SDK,
    ),
    Scenario("projects-listed-empty", "empty", "project_list", {}, ALL),
    Scenario("projects-listed-one", "open", "project_list", {}, ALL),
    Scenario(
        "projects-listed-two-in-creation-order",
        "released",
        "project_list",
        {},
        ALL,
        prepare=other_project,
    ),
    Scenario(
        "project-created",
        "empty",
        "project_create",
        {"name": "Night-Drive", "description": "after dark"},
        ALL,
    ),
    Scenario(
        "project-created-beside-another",
        "project",
        "project_create",
        {"name": "Night-Drive", "description": None},
        ALL,
    ),
    Scenario(
        "project-created-name-taken-ignoring-case",
        "project",
        "project_create",
        {"name": "Road-Signs", "description": None},
        ALL,
        refusal="PROJECT_NAME_TAKEN",
    ),
    Scenario(
        "project-created-blank-name",
        "empty",
        "project_create",
        {"name": "  ", "description": None},
        ALL,
        refusal="INVALID_NAME",
    ),
    Scenario("project-read", "open", "project_get", {"project": "known"}, ALL),
    Scenario("project-read-without-preview", "project", "project_get", {"project": "known"}, ALL),
    Scenario(
        "project-read-unknown",
        "project",
        "project_get",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "project-renamed",
        "released",
        "project_update",
        {"project": "known", "name": "Highway-Signs", "description": None},
        ALL,
        prepare=other_project,
    ),
    Scenario(
        "project-described",
        "project",
        "project_update",
        {"project": "known", "name": None, "description": "stop signs"},
        ALL,
    ),
    Scenario(
        "project-description-cleared",
        "project",
        "project_update",
        {"project": "known", "name": None, "description": ""},
        ALL,
        prepare=lambda world: _describe(world, "to be cleared"),
    ),
    Scenario(
        "project-renamed-onto-another-ignoring-case",
        "project",
        "project_update",
        {"project": "known", "name": "NIGHT-drive", "description": "kept"},
        ALL,
        refusal="PROJECT_NAME_TAKEN",
        prepare=other_project,
    ),
    Scenario(
        "project-renamed-blank",
        "project",
        "project_update",
        {"project": "known", "name": " ", "description": None},
        ALL,
        refusal="INVALID_NAME",
    ),
    Scenario(
        "project-updated-unknown",
        "project",
        "project_update",
        {"project": "unknown", "name": "x", "description": None},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "project-deleted-with-everything-under-it",
        "released",
        "project_delete",
        {"project": "known", "confirm": True},
        ALL,
        prepare=other_project,
    ),
    Scenario(
        "project-delete-needs-confirmation",
        "released",
        "project_delete",
        {"project": "known", "confirm": False},
        ALL,
        refusal="CONFIRMATION_REQUIRED",
    ),
    Scenario(
        "project-deleted-unknown",
        "project",
        "project_delete",
        {"project": "unknown", "confirm": True},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "project-stats-before-any-schema", "project", "project_stats", {"project": "known"}, NO_MCP
    ),
    Scenario(
        "project-stats-of-an-open-batch", "open", "project_stats", {"project": "known"}, NO_MCP
    ),
    Scenario(
        "project-stats-of-annotated-assets",
        "promoted",
        "project_stats",
        {"project": "known"},
        NO_MCP,
    ),
    Scenario(
        "project-stats-unknown",
        "project",
        "project_stats",
        {"project": "unknown"},
        NO_MCP,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "project-progress-of-nothing", "project", "project_progress", {"project": "known"}, ALL
    ),
    Scenario(
        "project-progress-of-an-open-batch", "open", "project_progress", {"project": "known"}, ALL
    ),
    Scenario(
        "project-progress-after-promotion",
        "promoted",
        "project_progress",
        {"project": "known"},
        ALL,
    ),
    Scenario(
        "project-progress-with-skipped-work",
        "messy",
        "project_progress",
        {"project": "known"},
        ALL,
    ),
    Scenario(
        "project-progress-unknown",
        "project",
        "project_progress",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
)


def _describe(world: World, text: str) -> None:
    with WorkspaceService.open(world.root) as workspace:
        ProjectService(workspace).update(_known(world), description=text)
