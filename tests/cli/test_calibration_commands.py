"""``visionset calibration``: a source's camera, and one asset's override, at a terminal."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import ingested_batch, ok, payload, run, usage_error, workspace
from tests.fixtures.calibration import calibration_document

from visionset.kernel.services import (
    IngestService,
    ProjectService,
    SourceService,
    WorkspaceService,
)


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


@pytest.fixture()
def rig(root: Path, tmp_path: Path) -> tuple[str, str, str]:
    name, _ = ingested_batch(root, tmp_path)
    opened = WorkspaceService.open(root)
    project = ProjectService(opened).resolve(name)
    source = SourceService(opened).list(project.id)[0]
    asset = IngestService(opened).assets(project.id)[0]
    opened.close()
    return name, str(source.id), str(asset.id)


def _file(tmp_path: Path, document: dict[str, Any], name: str = "camera.json") -> str:
    path = tmp_path / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


def test_what_show_prints_is_what_set_reads(
    root: Path, tmp_path: Path, rig: tuple[str, str, str]
) -> None:
    name, source, asset = rig
    ok(
        root,
        "calibration",
        "set",
        _file(tmp_path, calibration_document()),
        "-p",
        name,
        "--source",
        source,
    )
    printed = payload(root, "calibration", "show", "-p", name, "--source", source)

    stated = payload(
        root,
        "calibration",
        "set",
        _file(tmp_path, printed["calibration"], "again.json"),
        "-p",
        name,
        "--asset",
        asset,
    )
    assert stated == {
        "asset_id": asset,
        "override": calibration_document(),
        "effective": calibration_document(),
    }
    said = ok(root, "calibration", "show", "-p", name, "--asset", asset)
    assert said.startswith(f"asset {asset}: override ")
    cleared = payload(root, "calibration", "clear", "-p", name, "--asset", asset)
    assert cleared["override"] is None
    assert cleared["effective"] == calibration_document()


def test_a_malformed_file_or_not_exactly_one_target_is_a_usage_error(
    root: Path, tmp_path: Path, rig: tuple[str, str, str]
) -> None:
    name, source, asset = rig
    for targets in ((), ("--source", source, "--asset", asset)):
        result = run(root, "calibration", "show", "-p", name, *targets)
        assert result.exit_code == 2
        assert "exactly one of --source and --asset" in usage_error(result)

    document = calibration_document()
    document["intrinsics"]["fx"] = 0
    result = run(
        root, "calibration", "set", _file(tmp_path, document), "-p", name, "--source", source
    )
    assert result.exit_code == 2
    assert "intrinsics.fx" in usage_error(result)
