"""An asset's content hash names its stored bytes from ingest through release and export.

One folder carries the shapes that could break the chain: an EXIF-rotated still, whose
orientation is applied on read and never baked into the bytes; the same bytes under two
names, which are one asset keeping the first sighting's origin; and a WEBP, which is stored as
the JPEG it is transcoded to, so its hash names that JPEG and not the file on disk. Frames
from a video import join the same batch and keep their source and position.
"""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

from PIL import Image
from tests.fixtures.media import (
    write_exif_rotated_image,
    write_image,
    write_image_in_unsupported_format,
)

from visionset.formats.registry import exporter
from visionset.kernel.domain import (
    Annotation,
    Asset,
    BboxGeometry,
    GeometryType,
    ImageFormat,
    IncomingFrame,
    LabelClass,
    SourceKind,
    VideoMetadata,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    SourceService,
    VideoImportService,
    WorkspaceService,
)

FRAME_SIZE = (16, 12)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _frame(ordinal: int) -> IncomingFrame:
    pixels = bytes(
        (ordinal * 40 + index) % 256 for index in range(FRAME_SIZE[0] * FRAME_SIZE[1] * 3)
    )
    buffer = BytesIO()
    Image.frombytes("RGB", FRAME_SIZE, pixels).save(buffer, format="JPEG", quality=95)
    return IncomingFrame(
        ordinal=ordinal,
        requested_timestamp=float(ordinal),
        source_timestamp=None,
        width=FRAME_SIZE[0],
        height=FRAME_SIZE[1],
        content=BytesIO(buffer.getvalue()),
    )


def test_every_released_and_exported_asset_is_the_bytes_its_hash_names(tmp_path: Path) -> None:
    stills = tmp_path / "stills"
    write_image(stills / "a.png", seed=1)
    write_image(stills / "b.jpg", seed=2)
    rotated = write_exif_rotated_image(stills / "c-rotated.jpg", seed=3)
    write_image(stills / "d-dup-1.png", seed=4)
    write_image(stills / "d-dup-2.png", seed=4)
    webp = write_image_in_unsupported_format(stills / "e.webp", seed=5, image_format="WEBP")

    with WorkspaceService.init(tmp_path / "ws") as workspace:
        project = ProjectService(workspace).create("hashes")
        SchemaService(workspace).create_version(
            project.id, [LabelClass(name="thing", geometries=(GeometryType.BBOX,))]
        )
        source = SourceService(workspace).register_images(project.id, stills)
        ingested = IngestService(workspace).ingest(source.id, batch_name="mixed")
        assert ingested.batch_id is not None
        assert (ingested.created, ingested.failed) == (5, 0)

        imports = VideoImportService(workspace)
        session = imports.start(
            project.id,
            display_name="clip.webm",
            metadata=VideoMetadata(
                width=FRAME_SIZE[0],
                height=FRAME_SIZE[1],
                fps=30.0,
                duration_seconds=3.0,
                codec="vp9",
            ),
            extraction_fps=1.0,
            batch_id=ingested.batch_id,
            materializer="test",
        )
        imports.append_frames(session.id, [_frame(0), _frame(1), _frame(2)])
        imports.commit(session.id)

        batches = BatchService(workspace)
        jobs = JobService(workspace)
        annotations = AnnotationService(workspace)
        batches.approve(ingested.batch_id)
        batches.start(ingested.batch_id)
        for job in batches.jobs(ingested.batch_id):
            jobs.start(job.id)
            for asset in jobs.next_pending(job.id, len(job.progress)):
                annotations.add(
                    job.id,
                    [
                        Annotation(
                            asset_id=asset.id,
                            label_class="thing",
                            schema_version=1,
                            geometry=BboxGeometry(x=1.0, y=1.0, width=4.0, height=4.0),
                            provenance="human",
                        )
                    ],
                )
            jobs.complete(job.id)
        batches.complete(ingested.batch_id)
        DatasetService(workspace).promote(ingested.batch_id)

        dataset = ProjectService(workspace).get_dataset(project.id)
        releases = ReleaseService(workspace)
        release = releases.publish(dataset.id, "v1")
        manifest = releases.manifest(release.id)
        assert releases.verify(release.id).ok

        with workspace.unit_of_work() as uow:
            stored: dict[str, Asset] = {
                asset.content_hash: asset for asset in uow.assets.list(project.id)
            }
            sources = {one.id: one for one in uow.sources.list(project.id)}
            occurrences = uow.frame_occurrences.list(session.source_id)

        assert len(manifest.assets) == len(stored) == 8
        for released in manifest.assets:
            with workspace.blob_store.get(released.content_hash) as blob:
                assert _sha256(blob.read()) == released.content_hash
            asset = stored[released.content_hash]
            assert (released.asset_id, released.uri) == (asset.id, asset.uri)
            assert (released.width, released.height) == (asset.width, asset.height)

        by_name = {Path(asset.uri.split("#")[0]).name: asset for asset in stored.values()}
        assert "d-dup-2.png" not in by_name
        assert by_name["d-dup-1.png"].source_id == source.id

        turned = by_name["c-rotated.jpg"]
        assert turned.content_hash == _sha256(rotated.read_bytes())
        assert (turned.width, turned.height) == (24, 32)

        converted = by_name["e.webp"]
        assert converted.format is ImageFormat.JPEG
        assert converted.content_hash != _sha256(webp.read_bytes())

        frames = sorted(
            (asset for asset in stored.values() if asset.frame_index is not None),
            key=lambda asset: asset.frame_index or 0,
        )
        assert [(f.frame_index, f.frame_timestamp) for f in frames] == [
            (0, 0.0),
            (1, 1.0),
            (2, 2.0),
        ]
        assert {f.source_id for f in frames} == {session.source_id}
        assert sources[session.source_id].kind is SourceKind.VIDEO
        assert [(o.position, o.asset_id) for o in occurrences] == [
            (f.frame_index, f.id) for f in frames
        ]

        dest = tmp_path / "export"
        releases.export(release.id, exporter("coco"), dest)
        written = {
            _sha256(path.read_bytes())
            for path in dest.rglob("*")
            if path.suffix.lower() in {".png", ".jpg", ".jpeg"}
        }
        assert written == set(stored)
