"""A release holding only point-cloud scans exports through every installed format (#1232)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

import pytest
from tests.fixtures.exporting import export_or_refused
from tests.fixtures.nuscenes_source import build
from tests.formats.test_kitti_samples import Published, publish
from tests.formats.test_nuscenes_tracks import _scene

from visionset.formats.darknet import DarknetExporter
from visionset.formats.nuscenes import NuScenesImporter
from visionset.formats.registry import exporters
from visionset.formats.ultralytics import UltralyticsExporter
from visionset.formats.yolo_obb import YoloObbExporter
from visionset.formats.yolov5_yaml import Yolov5YamlExporter
from visionset.kernel.ports import Exporter, supported_modalities_of
from visionset.kernel.services import WorkspaceService


@pytest.fixture
def scans_only(tmp_path: Path) -> Iterator[Published]:
    with WorkspaceService.init(tmp_path / "ws") as workspace:
        src = build(tmp_path / "src", _scene("k0", "k1")).write(tmp_path / "src")
        yield publish(workspace, NuScenesImporter(), src)


@pytest.mark.parametrize(
    "exporter",
    [DarknetExporter(), UltralyticsExporter(), YoloObbExporter(), Yolov5YamlExporter()],
    ids=lambda exporter: exporter.format_name,
)
def test_a_yolo_dialect_handed_no_asset_writes_nothing(
    scans_only: Published, tmp_path: Path, exporter: Exporter
) -> None:
    """The plugin a scans-only release hands no asset writes no file and does not crash (#1232)."""
    releases = scans_only.releases
    release = releases.get(scans_only.release_id)
    manifest = releases.manifest(scans_only.release_id)
    dest = tmp_path / "out"
    dest.mkdir()

    exporter.export(
        release,
        manifest.model_copy(update={"assets": ()}),
        dest,
        content=_no_content,
        assignment=None,
    )

    assert list(dest.iterdir()) == []


@pytest.mark.parametrize("format_name", sorted(exporters()))
def test_every_installed_exporter_writes_a_scans_only_release_or_refuses_it(
    scans_only: Published, tmp_path: Path, format_name: str
) -> None:
    """A format that cannot open a scan would write none of the release's labels: refused."""
    exporter = exporters()[format_name]
    dest = tmp_path / "out"

    report = export_or_refused(scans_only.releases, scans_only.release_id, exporter, dest)

    opens_scans = "point_cloud" in supported_modalities_of(exporter)
    dropped = [(row.modality, row.assets, row.annotations) for row in report.dropped_modalities]
    assert dropped == ([] if opens_scans else [("point_cloud", 2, 3)])
    assert dest.exists() is opens_scans


def _no_content(content_hash: str) -> BinaryIO:
    raise AssertionError(f"read {content_hash} for a manifest holding no asset")
