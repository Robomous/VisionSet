"""``visionset recipe preview``: one asset through a spec, written as an image."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from PIL import Image
from tests.cli._flow import ingested_batch, payload, project, run, usage_error, workspace

from visionset import wire
from visionset.kernel.domain import RecipeSpec, ResizeStep, ResizeStrategy
from visionset.kernel.services import PreprocessingRecipeService, ProjectService, WorkspaceService
from visionset.preprocessing import registry as preprocessing_registry

RESIZE = ResizeStep(strategy=ResizeStrategy.STRETCH, width=32, height=48)


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


@pytest.fixture()
def rig(root: Path, tmp_path: Path) -> tuple[str, str]:
    name, _ = ingested_batch(root, tmp_path)
    return name, payload(root, "asset", "list", name)["items"][0]["id"]


def _args(name: str, asset: str, out: Path) -> list[str]:
    return [
        "recipe", "preview", "-p", name, "--asset", asset, "-o", str(out),
        "--resize", "stretch:32x48",
    ]  # fmt: skip


def _spec_file(tmp_path: Path, spec: RecipeSpec) -> Path:
    path = tmp_path / "spec.json"
    path.write_text(spec.model_dump_json(), encoding="utf-8")
    return path


def _rest_preview(root: Path, name: str, asset: str, spec: RecipeSpec) -> dict:
    opened = WorkspaceService.open(root)
    try:
        preview = PreprocessingRecipeService(opened).preview(
            ProjectService(opened).resolve(name).id,
            spec,
            UUID(asset),
            variant=0,
            drivers=preprocessing_registry.drivers(),
        )
    finally:
        opened.close()
    return dict(wire.preprocessing_preview(preview))


def test_preview_writes_the_image_and_the_wire_document(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig
    out = tmp_path / "out" / "preview.png"
    spec = RecipeSpec(target=None, steps=(RESIZE,))

    document = payload(
        root,
        "recipe",
        "preview",
        "-p",
        name,
        "--asset",
        asset,
        "-o",
        str(out),
        "--spec",
        str(_spec_file(tmp_path, spec)),
    )

    shown = _rest_preview(root, name, asset, spec)
    with Image.open(out) as image:
        assert image.size == (32, 48)
    assert base64.b64decode(shown.pop("image_base64")) == out.read_bytes()
    assert document.pop("path") == str(out)
    assert document.pop("bytes") == out.stat().st_size
    assert document == shown


def test_the_flag_form_equals_the_spec_file(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig
    by_flag = tmp_path / "flag.png"
    by_file = tmp_path / "file.png"

    payload(root, *_args(name, asset, by_flag))
    payload(
        root,
        "recipe",
        "preview",
        "-p",
        name,
        "--asset",
        asset,
        "-o",
        str(by_file),
        "--spec",
        str(_spec_file(tmp_path, RecipeSpec(target=None, steps=(RESIZE,)))),
    )

    assert by_flag.read_bytes() == by_file.read_bytes()


def test_without_output_it_is_a_usage_error(root: Path, rig: tuple[str, str]) -> None:
    name, asset = rig

    result = run(
        root, "recipe", "preview", "-p", name, "--asset", asset, "--resize", "stretch:32x48"
    )

    assert result.exit_code == 2
    assert "--output" in usage_error(result)


def test_an_unknown_asset_is_refused_and_writes_nothing(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, _ = rig
    out = tmp_path / "p.png"

    result = run(root, *_args(name, str(uuid4()), out), "--json")

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "ASSET_NOT_FOUND"
    assert not out.exists()


def test_an_asset_of_another_project_is_refused(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    _, asset = rig
    other = project(root, "elsewhere")

    result = run(root, *_args(other, asset, tmp_path / "p.png"), "--json")

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "ASSET_NOT_FOUND"


def test_a_variant_the_spec_does_not_make_is_a_usage_error(
    root: Path, tmp_path: Path, rig: tuple[str, str]
) -> None:
    name, asset = rig

    result = run(root, *_args(name, asset, tmp_path / "p.png"), "--variant", "1")

    assert result.exit_code == 2
    assert "variant 1" in usage_error(result)
