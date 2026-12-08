"""``visionset release show | manifest | assignment`` - reading a frozen release."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from tests.cli._flow import ok, payload, run
from tests.cli._rest import rest_get
from tests.surfaces import _world

from visionset.kernel.services import WORKSPACE_ENV_VAR, ReleaseService, WorkspaceService

PROJECT = _world.PROJECT
TAG = _world.TAG


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def released(tmp_path: Path) -> _world.World:
    return _world.build(tmp_path / "ws", "released")


def _service_manifest(world: _world.World) -> tuple[bytes, str]:
    assert world.release_id is not None
    with WorkspaceService.open(world.root) as service:
        releases = ReleaseService(service)
        release = releases.get(world.release_id)
        with releases.open_manifest(release) as blob:
            return blob.read(), release.manifest_hash


def _error(world: _world.World, *argv: str) -> str:
    result = run(world.root, *argv, "--json")
    assert result.exit_code == 1, result.output
    code: str = json.loads(result.stdout)["error"]["code"]
    return code


def test_show_equals_the_rest_release(released: _world.World) -> None:
    shown = payload(released.root, "release", "show", TAG, "-p", PROJECT)
    assert shown == rest_get(released.root, f"/releases/{released.release_id}")
    assert shown["tag"] == TAG


def test_manifest_on_stdout_is_the_stored_bytes(released: _world.World) -> None:
    stored, digest = _service_manifest(released)
    result = run(released.root, "release", "manifest", TAG, "-p", PROJECT)
    assert result.exit_code == 0, result.output
    assert result.stdout_bytes == stored
    assert hashlib.sha256(result.stdout_bytes).hexdigest() == digest


def test_manifest_output_writes_the_identical_bytes(released: _world.World, tmp_path: Path) -> None:
    stored, digest = _service_manifest(released)
    target = tmp_path / "out" / "manifest.json"
    target.parent.mkdir()
    result = run(released.root, "release", "manifest", TAG, "-p", PROJECT, "--output", str(target))
    assert result.exit_code == 0, result.output
    assert result.stdout == ""
    assert target.read_bytes() == stored
    assert hashlib.sha256(target.read_bytes()).hexdigest() == digest
    assert digest in result.stderr
    assert sorted(p.name for p in target.parent.iterdir()) == ["manifest.json"]


def test_manifest_output_refuses_to_overwrite(released: _world.World, tmp_path: Path) -> None:
    target = tmp_path / "manifest.json"
    target.write_text("precious")
    result = run(released.root, "release", "manifest", TAG, "-p", PROJECT, "-o", str(target))
    assert result.exit_code == 2, result.output
    assert target.read_text() == "precious"


def test_assignment_equals_rest_for_a_split_release(released: _world.World) -> None:
    ok(
        released.root,
        *(
            "release",
            "publish",
            "--tag",
            "v2",
            "-p",
            PROJECT,
            "--split",
            "0.6,0.2,0.2",
            "--seed",
            "3",
        ),
    )
    shown = payload(released.root, "release", "assignment", "v2", "-p", PROJECT)
    release = payload(released.root, "release", "show", "v2", "-p", PROJECT)
    assert shown == rest_get(released.root, f"/releases/{release['id']}/assignment")
    folds = shown["train"] + shown["val"] + shown["test"]
    assert sorted(folds) == sorted(str(a) for a in released.assets)
    assert shown == payload(released.root, "release", "assignment", "v2", "-p", PROJECT)


def test_assignment_without_a_recipe_is_refused(released: _world.World) -> None:
    assert _error(released, "release", "assignment", TAG, "-p", PROJECT) == "NO_SPLIT_RECIPE"


@pytest.mark.parametrize("command", ["show", "manifest", "assignment"])
def test_an_unknown_tag_exits_one(released: _world.World, command: str) -> None:
    assert _error(released, "release", command, "nope", "-p", PROJECT) == "RELEASE_NOT_FOUND"


@pytest.mark.parametrize("command", ["show", "manifest", "assignment"])
def test_a_release_of_another_project_is_not_found(released: _world.World, command: str) -> None:
    ok(released.root, "project", "create", "other")
    assert _error(released, "release", command, TAG, "-p", "other") == "RELEASE_NOT_FOUND"


def test_an_unknown_project_exits_one(released: _world.World) -> None:
    assert _error(released, "release", "show", TAG, "-p", "nope") == "PROJECT_NOT_FOUND"


def test_a_person_reads_a_table(released: _world.World) -> None:
    result = run(released.root, "release", "show", TAG, "-p", PROJECT)
    assert result.exit_code == 0 and TAG in result.stdout
