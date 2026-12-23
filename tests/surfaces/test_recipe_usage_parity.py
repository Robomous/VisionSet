"""A recipe is used by every succeeded export that applied it, whichever door ran it."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call
from tests.server._api import served_app
from tests.server._jobs import InlineDispatcher
from tests.surfaces._world import PROJECT, TAG, World, build

from visionset.kernel.domain import (
    EXPORT_JOB_TYPE,
    BackgroundJobState,
    RecipeSpec,
)
from visionset.kernel.services import (
    PreprocessingRecipeService,
    TokenService,
    WorkspaceService,
)

LETTERBOX: dict[str, Any] = {
    "target": "yolo11",
    "steps": [{"kind": "resize", "strategy": "letterbox", "width": 64, "height": 64}],
    "variants_per_asset": 0,
}

Door = Callable[[World, Path, str], None]


def _world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    world = build(tmp_path / "ws", "released")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        PreprocessingRecipeService(workspace).create(
            world.project_id, "lb", RecipeSpec.model_validate(LETTERBOX)
        )
    return world


def _rest(world: World, out: Path, recipe: str) -> None:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create("recipe-usage").secret
    app = served_app(world.root, dispatcher=InlineDispatcher())
    with TestClient(app, headers={"Authorization": f"Bearer {secret}"}) as client:
        answer = client.post(
            f"/releases/{world.release_id}/export", params={"format": "dummy", "recipe": recipe}
        )
    assert answer.status_code == 202, answer.text


def _cli(world: World, out: Path, recipe: str) -> None:
    done = cli_run(
        world.root, "export", "-p", PROJECT, "--release", TAG, "--format", "dummy",
        "--out", str(out), "--recipe", recipe,
    )  # fmt: skip
    assert done.exit_code == 0, done.output


def _mcp(world: World, out: Path, recipe: str) -> None:
    result = call(
        "export_release", project=PROJECT, tag=TAG, format="dummy", dest=str(out), recipe=recipe
    )
    assert not result.is_error
    assert result.structured_content is not None
    assert "error" not in result.structured_content, result.structured_content


DOORS: dict[str, Door] = {"rest": _rest, "cli": _cli, "mcp": _mcp}


def _usage(world: World) -> dict[str, Any]:
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        found = PreprocessingRecipeService(workspace).usage(world.project_id)
        rows = workspace.job_queue.list(types={EXPORT_JOB_TYPE})
    return {
        "used_by": {name: use.model_dump(mode="json") for name, use in found.items()},
        "rows": [(row.type, row.state.value) for row in rows],
    }


def _expected(world: World, count: int) -> dict[str, Any]:
    return {
        "used_by": {
            "lb": {
                "export_count": count,
                "release_id": str(world.release_id),
                "release_tag": TAG,
                "target": None,
                "format": "dummy",
            }
        },
        "rows": [(EXPORT_JOB_TYPE, BackgroundJobState.SUCCEEDED.value)] * count,
    }


def test_one_export_through_any_door_is_one_more_use_of_its_recipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world(tmp_path, monkeypatch)

    for count, (name, door) in enumerate(DOORS.items(), start=1):
        door(world, tmp_path / name, "lb")
        assert _usage(world) == _expected(world, count), name


@pytest.mark.parametrize("door", ["cli", "mcp"])
def test_a_refused_inline_export_leaves_no_row_and_no_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, door: str
) -> None:
    world = _world(tmp_path, monkeypatch)
    blocker = tmp_path / "occupied"
    blocker.write_text(json.dumps({}))

    with pytest.raises(AssertionError):
        DOORS[door](world, blocker, "lb")

    assert _usage(world) == {"used_by": {}, "rows": []}
