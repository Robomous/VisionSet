"""An ICDAR 2015 import makes the same text class and regions at every door that imports."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import run as cli_run
from tests.fixtures.media import write_image
from tests.mcp._flow import call

from visionset.formats.registry import importers, pick_importer
from visionset.kernel.domain import ImportConsent
from visionset.kernel.services import (
    ImportService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)

NAME = "scene-text"
GROUND_TRUTH = (
    "37,11,46,11,46,13,37,13,Genaxis Theatre\n61,1,5,2,6,9,1,8,###\n9,9,19,9,19,19,9,19,\n"
)

Imported = tuple[list[tuple[str, dict[str, Any], dict[str, Any]]], Any]


def _source(root: Path) -> Path:
    write_image(root / "train" / "images" / "img_1.png", size=(64, 48), seed=3)
    gt = root / "train" / "gt" / "gt_img_1.txt"
    gt.parent.mkdir(parents=True)
    gt.write_text(GROUND_TRUTH, encoding="utf-8")
    return root


def _sdk(root: Path, source: Path) -> None:
    workspace = WorkspaceService.open(root)
    try:
        project = ProjectService(workspace).get_by_name(NAME)
        ImportService(workspace).commit(
            project.id,
            pick_importer(importers(), "icdar2015")[0],
            source,
            consent=ImportConsent(),
        )
    finally:
        workspace.close()


def _cli(root: Path, source: Path) -> None:
    result = cli_run(root, "import", "icdar2015", str(source), "--project", NAME, "--json")
    assert result.exit_code == 0, result.output


def _mcp(root: Path, source: Path) -> None:
    result = call("import_dataset", project=NAME, format="icdar2015", path=str(source))
    assert not result.is_error
    assert result.structured_content is not None
    assert "error" not in result.structured_content


DOORS: dict[str, Callable[[Path, Path], None]] = {"sdk": _sdk, "cli": _cli, "mcp": _mcp}


def _stored(root: Path) -> Imported:
    workspace = WorkspaceService.open(root)
    try:
        project = ProjectService(workspace).get_by_name(NAME)
        with workspace.unit_of_work() as uow:
            labels = sorted(
                (
                    (
                        label.label_class,
                        label.geometry.model_dump(mode="json"),
                        dict(label.attributes),
                    )
                    for asset in uow.assets.list(project.id)
                    for label in uow.annotations.list(asset.id)
                ),
                key=repr,
            )
        schema = SchemaService(workspace).get_active(project.id)
        return labels, [(one.name, one.text) for one in schema.classes]
    finally:
        workspace.close()


@pytest.fixture
def stored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], Imported]:
    source = _source(tmp_path / "source")

    def through(door: str) -> Imported:
        root = tmp_path / door
        workspace = WorkspaceService.init(root)
        try:
            ProjectService(workspace).create(NAME)
        finally:
            workspace.close()
        monkeypatch.setenv("VISIONSET_WORKSPACE", str(root))
        DOORS[door](root, source)
        return _stored(root)

    return through


def test_every_door_imports_the_same_regions_readings_and_designation(
    stored: Callable[[str], Imported],
) -> None:
    outcomes = {door: stored(door) for door in DOORS}

    assert outcomes["cli"] == outcomes["sdk"]
    assert outcomes["mcp"] == outcomes["sdk"]
    labels, classes = outcomes["sdk"]
    assert sorted(map(repr, (attributes for _, _, attributes in labels))) == sorted(
        map(
            repr,
            [
                {"text": "", "legible": True},
                {"legible": False},
                {"text": "Genaxis Theatre", "legible": True},
            ],
        )
    )
    ((name, designation),) = classes
    assert name == "word"
    assert designation is not None
    assert designation.transcription == "text"
