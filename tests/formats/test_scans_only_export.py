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
from visionset.kernel.ports import supported_modalities_of
from visionset.kernel.services import WorkspaceService


@pytest.fixture(scope="module")
def scans_only(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Published]:
    tmp_path = tmp_path_factory.mktemp("scans")
    with WorkspaceService.init(tmp_path / "ws") as workspace:
        src = build(tmp_path / "src", _scene("k0", "k1")).write(tmp_path / "src")
        yield publish(workspace, NuScenesImporter(), src)


def test_a_yolo_dialect_handed_no_asset_writes_nothing(
    scans_only: Published, tmp_path: Path
) -> None:
    """The plugin a scans-only release hands no asset writes no file and does not crash (#1232)."""
    for case0, exporter in enumerate(
        [
            DarknetExporter(),
            UltralyticsExporter(),
            YoloObbExporter(),
            Yolov5YamlExporter(),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        releases = scans_only.releases
        release = releases.get(scans_only.release_id)
        manifest = releases.manifest(scans_only.release_id)
        dest = case_dir / "out"
        dest.mkdir()

        exporter.export(
            release,
            manifest.model_copy(update={"assets": ()}),
            dest,
            content=_no_content,
            assignment=None,
        )

        assert list(dest.iterdir()) == []


def test_every_installed_exporter_writes_a_scans_only_release_or_refuses_it(
    scans_only: Published, tmp_path: Path
) -> None:
    """A format that cannot open a scan would write none of the release's labels: refused."""
    for format_name, exporter in exporters().items():
        dest = tmp_path / f"out-{format_name}"

        report = export_or_refused(scans_only.releases, scans_only.release_id, exporter, dest)

        opens_scans = "point_cloud" in supported_modalities_of(exporter)
        dropped = [(row.modality, row.assets, row.annotations) for row in report.dropped_modalities]
        assert dropped == ([] if opens_scans else [("point_cloud", 2, 3)]), format_name
        assert dest.exists() is opens_scans, format_name


def _no_content(content_hash: str) -> BinaryIO:
    raise AssertionError(f"read {content_hash} for a manifest holding no asset")
