"""A depth map through the whole public SDK: attach, publish, export, back up, restore."""

from __future__ import annotations

import struct
from io import BytesIO
from math import isnan, nan
from pathlib import Path

from PIL import Image
from tests.formats.test_depth_formats import _tiff_floats

from visionset.formats.depth import DESCRIPTOR_FILENAME, DepthTiffExporter
from visionset.kernel.domain import (
    DEPTH_ORIGIN_MANIFEST_VERSION,
    Annotation,
    BboxGeometry,
    BySize,
    GeometryType,
    LabelClass,
    ManifestDepth,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    DepthService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    SourceService,
    WorkspaceService,
)

WIDTH, HEIGHT = 8, 6


def _picture(path: Path, shade: int) -> None:
    Image.new("RGB", (WIDTH, HEIGHT), (shade, 40, 90)).save(path)


def _metres_tiff() -> tuple[bytes, list[float]]:
    metres = [1.0 + 0.25 * index for index in range(WIDTH * HEIGHT)]
    metres[5] = nan
    image = Image.new("F", (WIDTH, HEIGHT))
    image.putdata(metres)
    buffer = BytesIO()
    image.save(buffer, format="TIFF")
    return buffer.getvalue(), metres


def _float32(values: list[float]) -> bytes:
    return struct.pack(f"<{len(values)}f", *values)


def _depth_files(dest: Path) -> dict[str, Path]:
    return {path.name: path for path in sorted((dest / "depth").glob("*/*.tiff"))}


def test_a_depth_map_survives_publish_export_backup_and_restore(tmp_path: Path) -> None:
    pictures = tmp_path / "pictures"
    pictures.mkdir()
    for index in range(3):
        _picture(pictures / f"frame-{index}.png", 60 + 50 * index)
    tiff_bytes, metres = _metres_tiff()

    root = tmp_path / "ws"
    with WorkspaceService.init(root) as workspace:
        project = ProjectService(workspace).create("depth")
        dataset_id = ProjectService(workspace).get_dataset(project.id).id
        SchemaService(workspace).create_version(
            project.id, (LabelClass(name="thing", geometries=(GeometryType.BBOX,)),)
        )
        source = SourceService(workspace).register_images(project.id, pictures)
        ingested = IngestService(workspace).ingest(source.id, batch_name="batch-001")

        assert ingested.batch_id is not None
        batches, jobs = BatchService(workspace), JobService(workspace)
        batch = batches.approve(ingested.batch_id, BySize(size=3))
        batches.start(batch.id)
        for job in batches.jobs(batch.id):
            jobs.start(job.id)
            for asset in jobs.next_pending(job.id, len(job.progress)):
                box = Annotation(
                    asset_id=asset.id,
                    label_class="thing",
                    schema_version=1,
                    provenance="human",
                    geometry=BboxGeometry(x=1.0, y=1.0, width=4.0, height=3.0),
                )
                AnnotationService(workspace).add(job.id, [box])
            jobs.complete(job.id)
        batches.complete(batch.id)
        DatasetService(workspace).promote(batch.id, actor="test")

        carrier = ingested.assets[0]
        attached = DepthService(workspace).attach(
            project.id, carrier.id, tiff_bytes, source="lidar"
        )
        stored = attached.depth

        releases = ReleaseService(workspace)
        release = releases.publish(dataset_id, "v1")
        manifest = releases.manifest(release.id)
        (carrying,) = [asset for asset in manifest.assets if asset.depth is not None]
        assert manifest.manifest_version == DEPTH_ORIGIN_MANIFEST_VERSION
        assert carrying.asset_id == carrier.id
        assert carrying.depth == ManifestDepth.of(stored)
        assert releases.verify(release.id).ok

        first = tmp_path / "export-1"
        releases.export(release.id, DepthTiffExporter(), first, allow_lossy=True)

    exported = _depth_files(first)
    assert len(exported) == 1
    (written,) = exported.values()
    width, height, samples = _tiff_floats(written)
    assert (width, height) == (WIDTH, HEIGHT)
    assert [isnan(value) for value in samples] == [isnan(value) for value in metres]
    assert _float32(samples) == _float32(metres)
    descriptor = (first / DESCRIPTOR_FILENAME).read_text()
    assert '"unit": "m"' in descriptor and '"axis": "z"' in descriptor

    backup = tmp_path / "backup"
    restored = tmp_path / "restored"
    WorkspaceService.backups().backup(root, backup)
    WorkspaceService.backups().restore(backup, restored)

    with WorkspaceService.open(restored) as workspace:
        releases = ReleaseService(workspace)
        assert releases.verify(release.id).ok
        second = tmp_path / "export-2"
        releases.export(release.id, DepthTiffExporter(), second, allow_lossy=True)

    again = _depth_files(second)
    assert again.keys() == exported.keys()
    for name, path in again.items():
        assert path.read_bytes() == exported[name].read_bytes()
