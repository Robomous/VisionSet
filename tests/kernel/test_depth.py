"""Depth maps (#1714): the encoding, the descriptor, `DepthService`, and what a release freezes."""

from __future__ import annotations

import struct
from array import array
from io import BytesIO
from math import inf, isnan, nan
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_point_cloud_modality import SCAN
from tests.kernel.test_release_service import Fixture
from tests.kernel.test_release_tracks import _asset

from visionset.kernel import (
    AssetNotFound,
    ConstraintViolated,
    DepthMapInvalid,
    DepthNotApplicable,
    DepthNotFound,
    DepthResolutionMismatch,
    InvalidName,
    ProjectNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.adapters import SqliteDatabaseArchive
from visionset.kernel.domain import (
    DEPTH_HEADER_SIZE,
    DEPTH_MAGIC,
    DEPTH_MANIFEST_VERSION,
    DEPTH_ORIGIN_MANIFEST_VERSION,
    MANIFEST_VERSION,
    SEQUENCE_SPLIT_MANIFEST_VERSION,
    TEXT_MANIFEST_VERSION,
    Annotation,
    Asset,
    AssetDepth,
    BboxGeometry,
    DepthRaster,
    LabelClass,
    Manifest,
    ManifestAsset,
    ManifestDepth,
    canonical_bytes,
    decode_depth,
    encode_depth,
    manifest_version_for,
    sha256_hex,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    DepthService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    WorkspaceService,
)


def _raster(width: int = 4, height: int = 3, fill: float = 2.5) -> DepthRaster:
    return DepthRaster(width=width, height=height, values=array("f", [fill]) * (width * height))


def _encoded(width: int, height: int, samples: list[float]) -> bytes:
    return struct.pack("<8sII", DEPTH_MAGIC, width, height) + struct.pack(
        f"<{len(samples)}f", *samples
    )


# --- the encoding -------------------------------------------------------------


def test_the_encoding_is_the_magic_the_size_and_little_endian_float32_row_major() -> None:
    raster = DepthRaster.of(2, 2, [1.0, 2.0, nan, 4.5])

    data = encode_depth(raster)

    assert data[:8] == b"VSDEPTH1"
    assert struct.unpack_from("<II", data, 8) == (2, 2)
    assert len(data) == DEPTH_HEADER_SIZE + 4 * 4
    assert struct.unpack_from("<4f", data, DEPTH_HEADER_SIZE)[:2] == (1.0, 2.0)
    assert struct.unpack_from("<f", data, DEPTH_HEADER_SIZE + 12) == (4.5,)


def test_a_map_round_trips_through_its_bytes() -> None:
    raster = DepthRaster.of(3, 2, [0.5, 1.25, nan, 80.0, 3.0, 0.001])

    back = decode_depth(encode_depth(raster))

    assert (back.width, back.height) == (3, 2)
    assert encode_depth(back) == encode_depth(raster)
    assert [round(v, 6) for v in back.values if not isnan(v)] == [0.5, 1.25, 80.0, 3.0, 0.001]
    assert (back.valid_pixel_count, back.min_depth_m, back.max_depth_m) == (
        5,
        pytest.approx(0.001),
        80.0,
    )


def test_every_invalid_pixel_is_stored_as_one_nan_so_equal_maps_are_equal_bytes() -> None:
    by_infinity = _encoded(2, 1, [inf, 3.0])
    by_negative_nan = _encoded(2, 1, [-nan, 3.0])
    by_nan = _encoded(2, 1, [nan, 3.0])

    stored = {encode_depth(decode_depth(data)) for data in (by_infinity, by_negative_nan, by_nan)}

    assert len(stored) == 1
    assert decode_depth(by_infinity).valid_pixel_count == 1


def test_a_zero_or_negative_pixel_is_refused_and_named() -> None:
    for value in (
        0.0,
        -0.0,
        -1.5,
        -1e-30,
    ):
        with pytest.raises(DepthMapInvalid, match=r"pixel \(1, 1\)"):
            DepthRaster.of(2, 2, [1.0, 1.0, 1.0, value])
            pytest.fail(f"{value!r} was accepted")
        with pytest.raises(DepthMapInvalid, match=r"pixel \(1, 1\)"):
            decode_depth(_encoded(2, 2, [1.0, 1.0, 1.0, value]))
            pytest.fail(f"{value!r} was accepted")


def test_a_value_float32_rounds_to_zero_is_refused_as_zero() -> None:
    with pytest.raises(DepthMapInvalid, match="positive"):
        DepthRaster.of(1, 1, [1e-50])


def test_a_finite_value_float32_cannot_hold_is_refused_rather_than_read_as_invalid() -> None:
    with pytest.raises(DepthMapInvalid, match="float32"):
        DepthRaster.of(2, 1, [1.0, 1e40])


def test_an_all_invalid_map_is_a_map_with_no_range() -> None:
    raster = DepthRaster.of(2, 2, [nan, inf, -inf, nan])

    assert (raster.valid_pixel_count, raster.min_depth_m, raster.max_depth_m) == (0, None, None)
    assert decode_depth(encode_depth(raster)).valid_pixel_count == 0


def test_bytes_that_do_not_describe_their_own_samples_are_refused() -> None:
    for data, message in (
        (b"VSDEPTH", "header"),
        (b"VSDEPTH2" + struct.pack("<II", 1, 1) + struct.pack("<f", 1.0), "starts with"),
        (_encoded(2, 2, [1.0, 1.0, 1.0]), "16 bytes of samples, not 12"),
        (_encoded(2, 2, [1.0, 1.0, 1.0, 1.0]) + b"\x00", "16 bytes of samples, not 17"),
        (_encoded(0, 3, []), "width is a positive integer"),
    ):
        with pytest.raises(DepthMapInvalid, match=message):
            decode_depth(data)
            pytest.fail(f"{(data, message)!r} was accepted")


def test_a_raster_whose_samples_are_not_its_size_is_refused() -> None:
    with pytest.raises(DepthMapInvalid, match="6 samples, not 5"):
        DepthRaster(width=3, height=2, values=array("f", [1.0] * 5))
    with pytest.raises(DepthMapInvalid, match="float32"):
        DepthRaster(width=1, height=1, values=array("d", [1.0]))


def test_a_raster_owns_its_samples() -> None:
    given = array("f", [1.0, 2.0])
    raster = DepthRaster(width=2, height=1, values=given)

    given[0] = -5.0

    assert raster.values[0] == 1.0


# --- the descriptor and its manifest copy ------------------------------------


def _descriptor(**changes: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "asset_id": uuid4(),
        "content_hash": "d" * 64,
        "width": 4,
        "height": 3,
        "valid_pixel_count": 12,
        "min_depth_m": 1.0,
        "max_depth_m": 9.0,
        "origin": "imported",
        "created_at": "2026-12-10T00:00:00+00:00",
    }
    return fields | changes


def test_a_descriptor_range_agrees_with_its_count() -> None:
    for changes in (
        {"valid_pixel_count": 13},
        {"valid_pixel_count": 0},
        {"min_depth_m": None},
        {"min_depth_m": 10.0},
        {"min_depth_m": 0.0},
        {"max_depth_m": inf},
    ):
        AssetDepth.model_validate(_descriptor())
        with pytest.raises(ValidationError):
            AssetDepth.model_validate(_descriptor(**changes))
            pytest.fail(f"{changes!r} was accepted")


def test_a_blank_source_is_no_source() -> None:
    assert AssetDepth.model_validate(_descriptor(source="  ")).source is None
    assert AssetDepth.model_validate(_descriptor(source=" lidar ")).source == "lidar"


def _with_depth(seed: int = 1) -> Manifest:
    asset = _asset(seed, 0).model_copy(
        update={
            "depth": ManifestDepth(
                content_hash="e" * 64, valid_pixel_count=3, min_depth_m=1.0, max_depth_m=2.0
            )
        }
    )
    return Manifest(
        manifest_version=manifest_version_for((asset,)), schema_version=1, assets=(asset,)
    )


def test_a_release_holding_depth_is_version_16_and_one_without_keeps_its_version() -> None:
    plain = _asset(1, 1)
    with_depth = _with_depth().assets[0]

    assert DEPTH_MANIFEST_VERSION == SEQUENCE_SPLIT_MANIFEST_VERSION + 1 == 16
    assert DEPTH_ORIGIN_MANIFEST_VERSION == DEPTH_MANIFEST_VERSION + 1
    assert MANIFEST_VERSION == TEXT_MANIFEST_VERSION == DEPTH_ORIGIN_MANIFEST_VERSION + 1
    assert manifest_version_for((plain,)) == 3
    assert manifest_version_for((plain, with_depth)) == DEPTH_MANIFEST_VERSION


def test_a_document_without_depth_does_not_spell_the_key() -> None:
    document = Manifest(schema_version=1, manifest_version=3, assets=(_asset(1, 1),))

    assert b"depth" not in canonical_bytes(document)
    assert b'"depth":{"content_hash"' in canonical_bytes(_with_depth())
    assert b'"source"' not in canonical_bytes(_with_depth())


def test_an_older_version_cannot_carry_depth() -> None:
    asset = _with_depth().assets[0]
    with pytest.raises(ValidationError, match="need version 16|needs version 16"):
        Manifest(manifest_version=15, schema_version=1, assets=(asset,))


def test_a_depth_copy_round_trips_through_the_document() -> None:
    document = _with_depth()

    assert Manifest.model_validate_json(canonical_bytes(document)) == document


def test_only_an_image_with_a_pixel_size_carries_depth() -> None:
    depth = ManifestDepth(
        content_hash="e" * 64, valid_pixel_count=0, min_depth_m=None, max_depth_m=None
    )
    fields = _asset(1, 0).model_dump()
    ManifestAsset.model_validate(fields | {"depth": depth})
    with pytest.raises(ValidationError, match="pixel size"):
        ManifestAsset.model_validate(fields | {"width": None, "depth": depth})
    overfull = ManifestDepth(
        content_hash="e" * 64, valid_pixel_count=16 * 12 + 1, min_depth_m=1.0, max_depth_m=1.0
    )
    with pytest.raises(ValidationError, match="valid depth pixels"):
        ManifestAsset.model_validate(fields | {"depth": overfull})


# --- DepthService ------------------------------------------------------------


class Rig:
    """A project with one 4x3 image, one point cloud, and the depth service."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "ws"
        self.workspace = WorkspaceService.init(self.root)
        self.project = ProjectService(self.workspace).create("rig")
        self.depths = DepthService(self.workspace)
        with self.workspace.unit_of_work() as uow:
            self.image = uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    content_hash=self.workspace.blob_store.put(BytesIO(b"image")),
                    uri="/tmp/image.png",
                    width=4,
                    height=3,
                )
            )
            self.scan = uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    modality="point_cloud",
                    content_hash=self.workspace.blob_store.put(BytesIO(b"scan")),
                    uri="/tmp/scan.pcd",
                    point_cloud=_SCAN,
                )
            )

    def blob_path(self, content_hash: str) -> Path:
        return self.root / "blobs" / content_hash[:2] / content_hash[2:4] / content_hash

    def close(self) -> None:
        self.workspace.close()


_SCAN = SCAN


@pytest.fixture()
def rig(tmp_path: Path) -> object:
    made = Rig(tmp_path)
    yield made
    made.close()


def test_attaching_stores_the_canonical_blob_and_the_descriptor(rig: Rig) -> None:
    data = _encoded(4, 3, [inf, *([2.0] * 10), 7.5])

    stored = rig.depths.attach(rig.project.id, rig.image.id, data, source=" stereo ").depth

    assert stored.content_hash == sha256_hex(encode_depth(decode_depth(data)))
    assert rig.workspace.blob_store.exists(stored.content_hash)
    assert (stored.width, stored.height, stored.valid_pixel_count) == (4, 3, 11)
    assert (stored.min_depth_m, stored.max_depth_m, stored.source) == (2.0, 7.5, "stereo")
    assert rig.depths.get(rig.project.id, rig.image.id) == stored
    assert encode_depth(rig.depths.read(rig.project.id, rig.image.id)) == encode_depth(
        decode_depth(data)
    )


def test_attaching_again_replaces_the_one_map(rig: Rig) -> None:
    rig.depths.attach(rig.project.id, rig.image.id, _raster(fill=2.0))
    second = rig.depths.attach(
        rig.project.id, rig.image.id, _raster(fill=3.0), source="lidar"
    ).depth

    assert rig.depths.get(rig.project.id, rig.image.id) == second
    with rig.workspace.unit_of_work() as uow:
        assert uow.asset_depths.get(rig.image.id) == second


def test_a_map_of_another_size_is_refused(rig: Rig) -> None:
    with pytest.raises(DepthResolutionMismatch, match="4x3.*3x4"):
        rig.depths.attach(rig.project.id, rig.image.id, _raster(width=3, height=4))
    with pytest.raises(DepthNotFound):
        rig.depths.get(rig.project.id, rig.image.id)


def test_a_point_cloud_carries_no_depth_map(rig: Rig) -> None:
    with pytest.raises(DepthNotApplicable):
        rig.depths.attach(rig.project.id, rig.scan.id, _raster())


def test_invalid_bytes_are_refused_before_anything_is_stored(rig: Rig) -> None:
    with pytest.raises(DepthMapInvalid):
        rig.depths.attach(rig.project.id, rig.image.id, _encoded(4, 3, [1.0] * 11 + [0.0]))
    with pytest.raises(DepthNotFound):
        rig.depths.get(rig.project.id, rig.image.id)


def test_an_overlong_source_is_refused_as_a_name(rig: Rig) -> None:
    with pytest.raises(InvalidName):
        rig.depths.attach(rig.project.id, rig.image.id, _raster(), source="x" * 201)
    assert rig.depths.attach(rig.project.id, rig.image.id, _raster(), source="x" * 200).depth.source


def test_an_asset_is_addressed_through_its_own_project(rig: Rig) -> None:
    other = ProjectService(rig.workspace).create("other")
    with pytest.raises(AssetNotFound):
        rig.depths.attach(other.id, rig.image.id, _raster())
    with pytest.raises(ProjectNotFound):
        rig.depths.get(uuid4(), rig.image.id)


def test_removing_deletes_the_row_and_keeps_the_blob(rig: Rig) -> None:
    stored = rig.depths.attach(rig.project.id, rig.image.id, _raster()).depth

    assert rig.depths.remove(rig.project.id, rig.image.id) is True
    assert rig.depths.remove(rig.project.id, rig.image.id) is False
    with pytest.raises(DepthNotFound):
        rig.depths.read(rig.project.id, rig.image.id)
    assert rig.workspace.blob_store.exists(stored.content_hash)


def test_removing_the_asset_removes_its_depth(rig: Rig) -> None:
    rig.depths.attach(rig.project.id, rig.image.id, _raster())

    with rig.workspace.unit_of_work() as uow:
        uow.assets.delete(rig.image.id)
    with rig.workspace.unit_of_work() as uow:
        assert uow.asset_depths.get(rig.image.id) is None
    with rig.workspace.metadata_store.engine.connect() as connection:  # type: ignore[attr-defined]
        assert connection.execute(text("select count(*) from asset_depth")).scalar_one() == 0


def test_a_descriptor_for_an_asset_that_is_not_stored_is_a_constraint(rig: Rig) -> None:
    orphan = AssetDepth.model_validate(_descriptor(asset_id=uuid4()))
    with pytest.raises(ConstraintViolated), rig.workspace.unit_of_work() as uow:
        uow.asset_depths.put(orphan)


def test_reading_a_tampered_blob_reports_the_workspace_corrupt(rig: Rig) -> None:
    stored = rig.depths.attach(rig.project.id, rig.image.id, _raster()).depth
    path = rig.blob_path(stored.content_hash)
    path.chmod(0o644)
    path.write_bytes(encode_depth(_raster(fill=9.0)))

    with pytest.raises(WorkspaceCorrupt, match="no longer matches"):
        rig.depths.read(rig.project.id, rig.image.id)
    path.unlink()
    with pytest.raises(WorkspaceCorrupt, match="not in the blob store"):
        rig.depths.read(rig.project.id, rig.image.id)


def test_workspace_verify_and_backup_see_the_depth_blob(rig: Rig, tmp_path: Path) -> None:
    stored = rig.depths.attach(rig.project.id, rig.image.id, _raster(), source="lidar").depth
    rig.close()
    db = rig.root / "visionset.db"
    assert stored.content_hash in SqliteDatabaseArchive().referenced_blobs(db)

    backup = tmp_path / "backup"
    WorkspaceService.backups().backup(rig.root, backup)
    restored = tmp_path / "restored"
    WorkspaceService.backups().restore(backup, restored)
    with WorkspaceService.open(restored) as workspace:
        depths = DepthService(workspace)
        assert depths.get(rig.project.id, rig.image.id) == stored
        assert encode_depth(depths.read(rig.project.id, rig.image.id)) == encode_depth(_raster())

    rig.blob_path(stored.content_hash).unlink()
    report = WorkspaceService.backups().verify(rig.root)
    assert any(stored.content_hash in path for path in report.missing)
    rig.workspace = WorkspaceService.open(rig.root)


# --- releases ----------------------------------------------------------------


def _published_with_depth(fixture: Fixture) -> tuple[UUID, UUID, AssetDepth]:
    dataset_id = fixture.ready()
    asset_id = fixture.asset_ids[0]
    depth = (
        DepthService(fixture.workspace)
        .attach(fixture.project.id, asset_id, _raster(640, 480, 4.0), source="lidar")
        .depth
    )
    return fixture.releases.publish(dataset_id, "v1").id, asset_id, depth


def test_a_release_freezes_the_depth_an_asset_carries(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=2)
    release_id, asset_id, depth = _published_with_depth(fixture)

    manifest = fixture.releases.manifest(release_id)
    (carrying,) = [asset for asset in manifest.assets if asset.depth is not None]
    assert manifest.manifest_version == DEPTH_ORIGIN_MANIFEST_VERSION
    assert carrying.asset_id == asset_id
    assert carrying.depth == ManifestDepth.of(depth)
    report = fixture.releases.verify(release_id)
    assert report.ok
    assert report.checked == 3
    fixture.close()


def test_publishing_reads_every_depth_descriptor_in_one_statement(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=3)
    dataset_id = fixture.ready()
    DepthService(fixture.workspace).attach(
        fixture.project.id, fixture.asset_ids[1], _raster(640, 480, 4.0)
    )

    with executed_statements() as statements:
        release = fixture.releases.publish(dataset_id, "v1")

    depth_reads = [one for one in statements if one.lstrip().startswith("SELECT asset_depth.")]
    assert len(depth_reads) == 1
    carrying = [a.asset_id for a in fixture.releases.manifest(release.id).assets if a.depth]
    assert carrying == [fixture.asset_ids[1]]
    fixture.close()


def test_a_release_without_depth_is_the_document_it_always_was(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=2)
    dataset_id = fixture.ready()
    before = fixture.releases.publish(dataset_id, "before")

    depths = DepthService(fixture.workspace)
    depths.attach(fixture.project.id, fixture.asset_ids[0], _raster(640, 480))
    depths.remove(fixture.project.id, fixture.asset_ids[0])
    after = fixture.releases.publish(dataset_id, "after")

    assert after.manifest_hash == before.manifest_hash
    assert fixture.releases.manifest(before.id).manifest_version == 3
    assert b"depth" not in fixture.blob_path(before.manifest_hash).read_bytes()
    fixture.close()


DEPTH_FREE_RELEASE_HASH = "498aed55079ede47f4c84dcfa91f596fff3e6b203206e5524bdacbd676ee9a07"


def test_a_depth_free_release_publishes_the_bytes_it_did_before_depth_existed(
    tmp_path: Path,
) -> None:
    """Golden, published by the build before #1714 from the same fixed workspace."""
    workspace = WorkspaceService.init(tmp_path / "ws")
    project = ProjectService(workspace).create("golden")
    SchemaService(workspace).create_version(
        project.id, [LabelClass(name="sign", geometries=["bbox"])]
    )
    ids = []
    for index in range(3):
        content_hash = workspace.blob_store.put(BytesIO(f"golden-{index}".encode()))
        with workspace.unit_of_work() as uow:
            asset = Asset(
                id=UUID(int=index + 1),
                project_id=project.id,
                content_hash=content_hash,
                uri=f"/in/{index}.png",
                width=640,
                height=480,
            )
            ids.append(uow.assets.add(asset).id)
    batches = BatchService(workspace)
    batch = batches.create(project.id, "b", ids)
    batches.approve(batch.id)
    (job,) = batches.jobs(batch.id)
    batches.start(batch.id)
    JobService(workspace).start(job.id)
    for index, asset_id in enumerate(ids):
        box = BboxGeometry(x=1.0 + index, y=2.0, width=30.0, height=40.0)
        AnnotationService(workspace).add(
            job.id,
            [
                Annotation(
                    id=UUID(int=100 + index),
                    asset_id=asset_id,
                    label_class="sign",
                    schema_version=1,
                    geometry=box,
                    provenance="human",
                )
            ],
        )
    JobService(workspace).complete(job.id)
    batches.complete(batch.id)
    DatasetService(workspace).promote(batch.id)
    releases = ReleaseService(workspace)

    release = releases.publish(ProjectService(workspace).get_dataset(project.id).id, "v1")

    assert release.manifest_hash == DEPTH_FREE_RELEASE_HASH
    assert releases.manifest(release.id).manifest_version == 3
    workspace.close()


def test_changing_the_live_depth_leaves_a_published_release_alone(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=2)
    release_id, asset_id, depth = _published_with_depth(fixture)
    frozen = canonical_bytes(fixture.releases.manifest(release_id))

    depths = DepthService(fixture.workspace)
    depths.attach(fixture.project.id, asset_id, _raster(640, 480, 9.0))
    depths.remove(fixture.project.id, asset_id)

    assert canonical_bytes(fixture.releases.manifest(release_id)) == frozen
    assert fixture.releases.verify(release_id).ok
    assert fixture.workspace.blob_store.exists(depth.content_hash)
    fixture.close()


def test_verify_finds_a_missing_and_a_corrupt_depth_blob(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=2)
    release_id, _, depth = _published_with_depth(fixture)
    path = fixture.blob_path(depth.content_hash)
    saved = path.read_bytes()

    path.chmod(0o644)
    path.write_bytes(encode_depth(_raster(640, 480, 5.0)))
    corrupt = fixture.releases.verify(release_id)
    assert (corrupt.corrupt, corrupt.missing, corrupt.ok) == ((depth.content_hash,), (), False)

    path.unlink()
    missing = fixture.releases.verify(release_id)
    assert (missing.missing, missing.corrupt, missing.ok) == ((depth.content_hash,), (), False)

    path.write_bytes(saved)
    assert fixture.releases.verify(release_id).ok
    fixture.close()
