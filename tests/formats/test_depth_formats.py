"""``depth-tiff``, ``kitti-depth`` and ``yolo-depth``: depth maps out of a release and back in.

The independent readers here share nothing with the exporters: the TIFF is
walked with :mod:`struct` and the PNG inflated with :mod:`zlib` and unfiltered
by hand, and the NPY is read as its header and raw bytes, so a value the
exporter wrote wrong cannot be read back as right by the same code. The 16-bit
scale is cross-checked without numpy, as plain integer arithmetic: a count
``c`` is ``c / 256`` metres, so a stored distance ``d`` must satisfy ``|c - 256 * d| <= 1/2``.
"""

from __future__ import annotations

import ast
import json
import struct
import zlib
from array import array
from math import isfinite, isnan, nan
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from tests.formats.test_ultralytics import Fixture, _box

from visionset.formats.depth import (
    DESCRIPTOR_FILENAME,
    DepthTiffExporter,
    DepthTiffImporter,
    KittiDepthExporter,
    KittiDepthImporter,
    YoloDepthExporter,
)
from visionset.formats.matrix import format_matrix
from visionset.formats.registry import exporters
from visionset.kernel.domain import (
    Asset,
    AssetDepth,
    AugmentOp,
    AugmentStep,
    DepthLossKind,
    DepthOrigin,
    DepthRaster,
    ExportFacet,
    ExportTarget,
    GeometryType,
    ImportConsent,
    ImportedDepth,
    ImportedImage,
    ImportLossKind,
    LabelClass,
    PreprocessingHints,
    RecipeSpec,
    ResizeStep,
    ResizeStrategy,
    SplitRecipe,
    TargetFamily,
    Task,
)
from visionset.kernel.errors import (
    AssetNotFound,
    DepthMapInvalid,
    DepthNotFound,
    DepthResolutionMismatch,
    ExportSourceUnreadable,
    ImportSourceUnreadable,
    InvalidExportTarget,
    LossyExportNotConsented,
)
from visionset.kernel.ports import validate_targets
from visionset.kernel.services import (
    BatchService,
    DepthService,
    ImportService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)
from visionset.preprocessing import registry as preprocessing_registry
from visionset.wire import export_format, export_target

WIDTH, HEIGHT = 64, 48
FAR = 300.0
NEAR = 0.001


def _raster(seed: int, *, extremes: bool = False) -> DepthRaster:
    values: list[float] = []
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if (x + 3 * y + seed) % 11 == 0:
                values.append(nan)
            else:
                values.append(0.25 + ((x * 7 + y * 13 + seed) % 997) * 0.0731)
    if extremes:
        values[1] = FAR
        values[2] = NEAR
    return DepthRaster.of(WIDTH, HEIGHT, values)


class Released:
    """A published release of three pictures, two carrying a depth map."""

    def __init__(
        self,
        tmp_path: Path,
        *,
        labelled: bool = False,
        extremes: bool = False,
        split: SplitRecipe | None = None,
    ) -> None:
        self.fixture = Fixture(tmp_path / "origin")
        self.fixture.label({0: [_box(x=4, y=4, width=10, height=10)]} if labelled else {})
        assets = self.fixture.batches.assets(self.fixture.batch_id)
        depth = DepthService(self.fixture.workspace)
        self.maps: dict[str, DepthRaster] = {}
        for index, asset in enumerate(assets[:2]):
            raster = _raster(index, extremes=extremes)
            if index:
                depth.attach(
                    self.fixture.project.id,
                    asset.id,
                    raster,
                    source="lidar",
                    origin=DepthOrigin.MEASURED,
                )
            else:
                depth.attach_estimate(self.fixture.project.id, asset.id, raster, source="model")
            self.maps[asset.content_hash] = raster
        self.plain = assets[2].content_hash
        self.release_id = self.fixture.publish(split=split)

    def close(self) -> None:
        self.fixture.close()


@pytest.fixture
def released(tmp_path: Path) -> Released:
    return Released(tmp_path)


# --- test-local readers, sharing nothing with the exporters ---------------------


def _tiff_floats(path: Path) -> tuple[int, int, list[float]]:
    """Width, height and float32 samples of a baseline uncompressed single-strip-or-more TIFF."""
    data = path.read_bytes()
    order = {b"II": "<", b"MM": ">"}[data[:2]]
    (magic, offset) = struct.unpack_from(f"{order}HI", data, 2)
    assert magic == 42
    (count,) = struct.unpack_from(f"{order}H", data, offset)
    tags: dict[int, list[int]] = {}
    sizes = {3: ("H", 2), 4: ("I", 4)}
    for index in range(count):
        tag, kind, n, value = struct.unpack_from(f"{order}HHI4s", data, offset + 2 + 12 * index)
        code, size = sizes[kind]
        if n * size <= 4:
            tags[tag] = list(struct.unpack_from(f"{order}{n}{code}", value))
        else:
            (pointer,) = struct.unpack(f"{order}I", value)
            tags[tag] = list(struct.unpack_from(f"{order}{n}{code}", data, pointer))
    width, height = tags[256][0], tags[257][0]
    assert tags[258] == [32], "32 bits per sample"
    assert tags[339] == [3], "IEEE floating point samples"
    assert tags.get(259, [1]) == [1], "uncompressed"
    assert tags.get(277, [1]) == [1], "one sample per pixel"
    raw = b"".join(
        data[start : start + length] for start, length in zip(tags[273], tags[279], strict=True)
    )
    return width, height, list(struct.unpack(f"{order}{width * height}f", raw))


def _png_counts(path: Path) -> tuple[int, int, list[int]]:
    """Width, height and 16-bit grey samples of a non-interlaced PNG."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at = 8
    idat = b""
    header = b""
    while at < len(data):
        (length,) = struct.unpack_from(">I", data, at)
        kind = data[at + 4 : at + 8]
        body = data[at + 8 : at + 8 + length]
        if kind == b"IHDR":
            header = body
        elif kind == b"IDAT":
            idat += body
        at += 12 + length
    width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", header)
    assert (depth, colour, interlace) == (16, 0, 0), "16-bit greyscale, not interlaced"
    raw = zlib.decompress(idat)
    stride = width * 2
    rows: list[bytearray] = []
    previous = bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride):
            left = line[i - 2] if i >= 2 else 0
            up = previous[i]
            upper_left = previous[i - 2] if i >= 2 else 0
            if kind == 1:
                line[i] = (line[i] + left) & 0xFF
            elif kind == 2:
                line[i] = (line[i] + up) & 0xFF
            elif kind == 3:
                line[i] = (line[i] + (left + up) // 2) & 0xFF
            elif kind == 4:
                p = left + up - upper_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - upper_left)
                predictor = left if pa <= pb and pa <= pc else up if pb <= pc else upper_left
                line[i] = (line[i] + predictor) & 0xFF
        rows.append(line)
        previous = line
    counts = [(row[2 * x] << 8) | row[2 * x + 1] for row in rows for x in range(width)]
    return width, height, counts


def _export(released: Released, exporter: object, dest: Path, **options: object) -> Path:
    released.fixture.releases.export(released.release_id, exporter, dest, **options)  # type: ignore[arg-type]
    return dest


# --- export ---------------------------------------------------------------------


def test_depth_tiff_writes_pictures_depth_maps_split_lists_and_a_descriptor(
    tmp_path: Path, released: Released
) -> None:
    dest = _export(released, DepthTiffExporter(), tmp_path / "out")
    released.close()

    descriptor = json.loads((dest / DESCRIPTOR_FILENAME).read_text())
    assert (descriptor["unit"], descriptor["axis"], descriptor["encoding"]) == ("m", "z", "float32")
    assert descriptor["invalid"] == "nan" and "scale" not in descriptor
    assert sorted(path.name for path in (dest / "depth" / "train").iterdir()) == sorted(
        f"{content_hash}.tiff" for content_hash in released.maps
    )
    assert len(list((dest / "images" / "train").iterdir())) == 3
    lines = (dest / "train.txt").read_text().splitlines()
    assert len(lines) == 3
    assert f"images/train/{released.plain}.png" in lines
    with_depth = [line.split() for line in lines if len(line.split()) == 2]
    assert sorted(depth for _, depth in with_depth) == sorted(
        f"depth/train/{content_hash}.tiff" for content_hash in released.maps
    )
    assert sorted(descriptor["sources"].values()) == ["lidar", "model"]
    assert descriptor["origins"] == {
        f"depth/train/{content_hash}.tiff": origin
        for content_hash, origin in zip(released.maps, ("estimated", "measured"), strict=True)
    }


def test_an_independent_tiff_reader_sees_the_stored_metres_bit_for_bit(
    tmp_path: Path, released: Released
) -> None:
    dest = _export(released, DepthTiffExporter(), tmp_path / "out")
    released.close()

    for content_hash, source in released.maps.items():
        width, height, samples = _tiff_floats(dest / "depth" / "train" / f"{content_hash}.tiff")
        assert (width, height) == (WIDTH, HEIGHT)
        assert [isnan(value) for value in samples] == [isnan(value) for value in source.values]
        assert array("f", samples).tobytes() == source.values.tobytes()


def test_an_independent_png_reader_sees_counts_of_a_256th_of_a_metre(tmp_path: Path) -> None:
    released = Released(tmp_path, extremes=True)
    dest = _export(released, KittiDepthExporter(), tmp_path / "out", allow_lossy=True)
    released.close()

    descriptor = json.loads((dest / DESCRIPTOR_FILENAME).read_text())
    assert (descriptor["encoding"], descriptor["scale"], descriptor["invalid"]) == (
        "uint16",
        1 / 256,
        0,
    )
    unrepresentable = descriptor["visionset"]["unrepresentable_pixels"]
    for content_hash, source in released.maps.items():
        where = f"depth/train/{content_hash}.png"
        width, height, counts = _png_counts(dest / where)
        assert (width, height) == (WIDTH, HEIGHT)
        dropped = 0
        for count, metres in zip(counts, source.values, strict=True):
            if not isfinite(metres):
                assert count == 0
            elif metres in (FAR, NEAR) or abs(metres - FAR) < 1e-3 or metres < 0.002:
                assert count == 0
                dropped += 1
            else:
                assert count >= 1
                # |c - 256 d| <= 1/2, kept integer-side: |2c - 512 d| <= 1.
                assert abs(2 * count - 512 * metres) <= 1 + 1e-9
        assert dropped == 2
        assert unrepresentable[where] == 2


# --- what the report says -------------------------------------------------------


def test_depth_tiff_carries_a_depth_release_whole_and_asks_nothing(released: Released) -> None:
    report = released.fixture.releases.check_export(released.release_id, DepthTiffExporter())
    released.close()

    assert report.uncarried == ()
    assert report.compatible and not report.consent_required


def test_kitti_depth_reports_the_precision_it_loses_and_asks_consent(tmp_path: Path) -> None:
    released = Released(tmp_path, extremes=True)
    releases = released.fixture.releases
    report = releases.check_export(released.release_id, KittiDepthExporter())

    assert report.uncarried == (ExportFacet.DEPTH_PRECISION,)
    assert report.consent_required
    assert any("1/256 m" in note for note in report.format_notes)
    assert any(note.startswith("2 depth map(s) hold a distance") for note in report.format_notes)
    with pytest.raises(LossyExportNotConsented) as refusal:
        releases.export(released.release_id, KittiDepthExporter(), tmp_path / "refused")
    assert refusal.value.compatibility == report
    assert not (tmp_path / "refused").exists()
    released.close()


def test_kitti_depth_names_no_out_of_range_map_when_none_is(released: Released) -> None:
    report = released.fixture.releases.check_export(released.release_id, KittiDepthExporter())
    released.close()

    assert len(report.format_notes) == 1


def test_a_format_writing_no_depth_reports_the_maps_uncarried_and_asks(tmp_path: Path) -> None:
    released = Released(tmp_path, labelled=True)
    releases = released.fixture.releases
    coco = exporters()["coco"]
    report = releases.check_export(released.release_id, coco)

    assert ExportFacet.DEPTH in report.uncarried
    assert report.consent_required
    with pytest.raises(LossyExportNotConsented):
        releases.export(released.release_id, coco, tmp_path / "refused")
    released.close()


def test_a_depth_format_is_not_refused_as_writing_no_label(tmp_path: Path) -> None:
    released = Released(tmp_path, labelled=True)
    releases = released.fixture.releases
    report = releases.check_export(released.release_id, DepthTiffExporter())

    assert report.refusal is None
    assert report.excluded_annotations == 1 and report.consent_required
    dest = tmp_path / "out"
    releases.export(released.release_id, DepthTiffExporter(), dest, allow_lossy=True)
    assert len(list((dest / "depth" / "train").iterdir())) == 2
    released.close()


ALL_TRAIN = SplitRecipe(train=1.0, val=0.0, test=0.0)


def _augmenting(*ops: AugmentOp, variants: int = 2) -> RecipeSpec:
    return RecipeSpec(
        target=None,
        steps=tuple(AugmentStep(op=op) for op in ops),
        variants_per_asset=variants,
    )


def _tiff_raster(path: Path) -> DepthRaster:
    width, height, samples = _tiff_floats(path)
    return DepthRaster.of(width, height, samples)


def test_a_resizing_recipe_carries_each_map_nearest_neighbour_and_asks_nothing(
    tmp_path: Path,
) -> None:
    released = Released(tmp_path)
    releases = released.fixture.releases
    recipe = RecipeSpec(
        target=None,
        steps=(ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=64, height=64),),
    )
    drivers = preprocessing_registry.drivers()
    report = releases.check_export(
        released.release_id, DepthTiffExporter(), recipe=recipe, drivers=drivers
    )

    assert report.uncarried == ()
    assert not report.consent_required
    assert any("nearest-neighbour" in note for note in report.format_notes)
    dest = tmp_path / "out"
    releases.export(released.release_id, DepthTiffExporter(), dest, recipe=recipe, drivers=drivers)
    released.close()

    for content_hash, source in released.maps.items():
        carried = _tiff_raster(dest / "depth" / "train" / f"{content_hash}.tiff")
        assert (carried.width, carried.height) == (64, 64)
        assert {v for v in carried.values if isfinite(v)} <= {
            v for v in source.values if isfinite(v)
        }
        assert all(isnan(value) for value in carried.values[:64]), "the letterbox pad is bare"


def test_each_variant_writes_its_own_map_moved_with_its_picture(tmp_path: Path) -> None:
    released = Released(tmp_path, split=ALL_TRAIN)
    recipe = _augmenting(AugmentOp.HFLIP)
    dest = _export(
        released,
        DepthTiffExporter(),
        tmp_path / "out",
        recipe=recipe,
        drivers=preprocessing_registry.drivers(),
    )
    released.close()

    depth = dest / "depth" / "train"
    for content_hash, source in released.maps.items():
        for k in (1, 2):
            mirrored = _tiff_raster(depth / f"{content_hash}-aug{k}.tiff")
            assert [
                mirrored.values[y * WIDTH + x] for y in range(HEIGHT) for x in range(WIDTH)
            ] == pytest.approx(
                [
                    source.values[y * WIDTH + WIDTH - 1 - x]
                    for y in range(HEIGHT)
                    for x in range(WIDTH)
                ],
                nan_ok=True,
            )
    assert sorted(path.name for path in depth.iterdir()) == sorted(
        f"{content_hash}{suffix}.tiff"
        for content_hash in released.maps
        for suffix in ("", "-aug1", "-aug2")
    )
    lines = (dest / "train.txt").read_text().splitlines()
    assert f"images/train/{released.plain}-aug1.png" in lines, "a picture without a map has none"


def test_the_same_recipe_writes_the_same_depth_bytes(tmp_path: Path) -> None:
    released = Released(tmp_path, split=ALL_TRAIN)
    recipe = _augmenting(AugmentOp.ROTATE, AugmentOp.RANDOM_RESIZED_CROP)
    drivers = preprocessing_registry.drivers()
    first = _export(
        released,
        DepthTiffExporter(),
        tmp_path / "a",
        recipe=recipe,
        drivers=drivers,
        allow_lossy=True,
    )
    second = _export(
        released,
        DepthTiffExporter(),
        tmp_path / "b",
        recipe=recipe,
        drivers=drivers,
        allow_lossy=True,
    )
    released.close()

    written = sorted((first / "depth" / "train").iterdir())
    assert len(written) == 6
    for path in written:
        assert path.read_bytes() == (second / "depth" / "train" / path.name).read_bytes()


def test_a_step_that_cannot_carry_a_map_drops_it_from_the_variants_and_asks(
    tmp_path: Path,
) -> None:
    released = Released(tmp_path, split=ALL_TRAIN)
    releases = released.fixture.releases
    recipe = _augmenting(AugmentOp.HFLIP, AugmentOp.PERSPECTIVE, variants=1)
    drivers = preprocessing_registry.drivers()
    report = releases.check_export(
        released.release_id, DepthTiffExporter(), recipe=recipe, drivers=drivers
    )

    assert report.uncarried == (ExportFacet.DEPTH,)
    assert report.consent_required
    assert any(
        note.startswith("perspective cannot carry a depth map") for note in report.format_notes
    )
    with pytest.raises(LossyExportNotConsented):
        releases.export(
            released.release_id,
            DepthTiffExporter(),
            tmp_path / "refused",
            recipe=recipe,
            drivers=drivers,
        )
    assert not (tmp_path / "refused").exists()
    dest = _export(
        released,
        DepthTiffExporter(),
        tmp_path / "out",
        recipe=recipe,
        drivers=drivers,
        allow_lossy=True,
    )
    released.close()

    assert sorted(path.name for path in (dest / "depth" / "train").iterdir()) == sorted(
        f"{content_hash}.tiff" for content_hash in released.maps
    )


def test_a_quantising_format_under_a_carrying_recipe_reports_precision_only(
    tmp_path: Path,
) -> None:
    released = Released(tmp_path, split=ALL_TRAIN)
    report = released.fixture.releases.check_export(
        released.release_id,
        KittiDepthExporter(),
        recipe=_augmenting(AugmentOp.VFLIP),
        drivers=preprocessing_registry.drivers(),
    )
    released.close()

    assert report.uncarried == (ExportFacet.DEPTH_PRECISION,)


def test_a_variant_s_map_read_is_not_counted_as_a_picture(tmp_path: Path) -> None:
    released = Released(tmp_path, split=ALL_TRAIN)
    progress: list[tuple[int, int]] = []
    result = released.fixture.releases.export(
        released.release_id,
        DepthTiffExporter(),
        tmp_path / "out",
        recipe=_augmenting(AugmentOp.HFLIP, variants=1),
        drivers=preprocessing_registry.drivers(),
        checkpoint=lambda done, total: progress.append((done, total)),
    )
    released.close()

    assert result.source_file_count + result.augmented_file_count == 6
    assert progress == [(done, 6) for done in range(6)]


def test_the_assessment_says_what_the_recipe_does_to_the_maps(tmp_path: Path) -> None:
    released = Released(tmp_path, split=ALL_TRAIN)
    releases = released.fixture.releases
    drivers = preprocessing_registry.drivers()
    recipe = RecipeSpec(
        target=None,
        steps=(
            ResizeStep(strategy=ResizeStrategy.STRETCH, width=64, height=64),
            AugmentStep(op=AugmentOp.HFLIP),
            AugmentStep(op=AugmentOp.NOISE),
            AugmentStep(op=AugmentOp.PERSPECTIVE),
        ),
        variants_per_asset=1,
    )
    carried = releases.assess_recipe(
        released.release_id, DepthTiffExporter(), recipe, drivers=drivers
    ).depth
    unwritten = releases.assess_recipe(
        released.release_id, exporters()["coco"], recipe, drivers=drivers
    ).depth
    released.close()

    assert carried is not None and unwritten is not None
    assert (carried.maps, carried.written) == (2, True)
    assert carried.resampled_by == ("resize", "hflip")
    assert carried.dropped_by == ("perspective",)
    assert (unwritten.maps, unwritten.written) == (2, False)


def test_a_depth_map_read_is_not_counted_as_a_picture(tmp_path: Path, released: Released) -> None:
    progress: list[tuple[int, int]] = []
    result = released.fixture.releases.export(
        released.release_id,
        DepthTiffExporter(),
        tmp_path / "out",
        checkpoint=lambda done, total: progress.append((done, total)),
    )
    released.close()

    assert result.source_file_count == 3
    assert progress == [(0, 3), (1, 3), (2, 3)]


def test_a_missing_depth_blob_refuses_the_export_before_writing(
    tmp_path: Path, released: Released
) -> None:
    content_hash = next(iter(released.maps))
    manifest = released.fixture.releases.manifest(released.release_id)
    (depth_hash,) = [
        asset.depth.content_hash
        for asset in manifest.assets
        if asset.content_hash == content_hash and asset.depth is not None
    ]
    (blob,) = [path for path in released.fixture.root.rglob(depth_hash) if path.is_file()]
    blob.unlink()
    dest = tmp_path / "out"
    progress: list[tuple[int, int]] = []

    with pytest.raises(ExportSourceUnreadable, match="the depth map of .* is not in the blob"):
        released.fixture.releases.export(
            released.release_id,
            DepthTiffExporter(),
            dest,
            checkpoint=lambda done, total: progress.append((done, total)),
        )
    assert progress == [] and not dest.exists()
    released.close()


def test_a_release_without_depth_exports_byte_for_byte_as_before_a_map_is_attached(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path / "origin")
    fixture.label({0: [_box(x=4, y=4, width=10, height=10)]})
    release_id = fixture.publish()
    installed = exporters()
    before = {
        name: fixture.releases.check_export(release_id, installed[name])
        for name in ("coco", "ultralytics", "voc")
    }
    for name in before:
        fixture.releases.export(
            release_id, installed[name], tmp_path / f"{name}-before", allow_lossy=True
        )

    asset = fixture.batches.assets(fixture.batch_id)[0]
    DepthService(fixture.workspace).attach(fixture.project.id, asset.id, _raster(0))
    for name, report in before.items():
        assert fixture.releases.check_export(release_id, installed[name]) == report
        assert ExportFacet.DEPTH not in report.uncarried
        fixture.releases.export(
            release_id, installed[name], tmp_path / f"{name}-after", allow_lossy=True
        )
        assert _tree(tmp_path / f"{name}-before") == _tree(tmp_path / f"{name}-after")
    fixture.close()


def _tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


# --- import ---------------------------------------------------------------------


class Target:
    """An empty project with a schema, to import into."""

    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "target")
        self.project = ProjectService(self.workspace).create("depth")
        SchemaService(self.workspace).create_version(
            self.project.id, [LabelClass(name="sign", geometries=(GeometryType.BBOX,))]
        )
        self.imports = ImportService(self.workspace)
        self.depth = DepthService(self.workspace)

    def assets(self) -> dict[str, Asset]:
        with self.workspace.unit_of_work() as uow:
            return {asset.content_hash: asset for asset in uow.assets.list(self.project.id)}

    def depth_or_none(self, asset: Asset) -> AssetDepth | None:
        try:
            return self.depth.get(self.project.id, asset.id)
        except DepthNotFound:
            return None

    def close(self) -> None:
        self.workspace.close()


def _target_project(tmp_path: Path) -> Target:
    return Target(tmp_path)


def test_depth_tiff_round_trips_exactly(tmp_path: Path, released: Released) -> None:
    dest = _export(released, DepthTiffExporter(), tmp_path / "out")
    released.close()
    target = _target_project(tmp_path)
    imports = target.imports

    plan = imports.inspect(target.project.id, DepthTiffImporter(), dest)
    assert plan.depth_maps == 2 and plan.depth_conversions == ()
    run = imports.commit(target.project.id, DepthTiffImporter(), dest)
    assert run.depth_maps_attached == 2

    depth = target.depth
    by_hash = target.assets()
    for content_hash, source in released.maps.items():
        stored = depth.read(target.project.id, by_hash[content_hash].id)
        assert stored.values.tobytes() == source.values.tobytes()
    sources = {
        depth.get(target.project.id, by_hash[content_hash].id).source
        for content_hash in released.maps
    }
    assert sources == {"model", "lidar"}
    origins = [
        depth.get(target.project.id, by_hash[content_hash].id).origin
        for content_hash in released.maps
    ]
    assert origins == [DepthOrigin.ESTIMATED, DepthOrigin.MEASURED]
    target.close()


def test_a_map_whose_descriptor_states_no_origin_is_imported(tmp_path: Path) -> None:
    src = _depth_source(tmp_path, {"unit": "m", "axis": "z", "encoding": "float32"}, _ones())
    target = _target_project(tmp_path)

    target.imports.commit(target.project.id, DepthTiffImporter(), src)

    (asset,) = target.assets().values()
    stored = target.depth_or_none(asset)
    assert stored is not None and stored.origin is DepthOrigin.IMPORTED
    target.close()


def test_depth_for_an_image_deleted_while_the_import_ran_is_refused_and_a_rerun_imports_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = _depth_source(tmp_path, {"unit": "m", "axis": "z", "encoding": "float32"}, _ones())
    target = _target_project(tmp_path)
    first = target.imports.commit(target.project.id, DepthTiffImporter(), src)
    (asset,) = target.assets().values()
    target.depth.remove(target.project.id, asset.id)
    staged = ImportService._staged_depths

    def deleted_after(self: ImportService, planned: Any) -> Any:
        found = staged(self, planned)
        monkeypatch.setattr(ImportService, "_staged_depths", staged)
        BatchService(target.workspace).delete(first.batch_id, confirm=True)
        return found

    monkeypatch.setattr(ImportService, "_staged_depths", deleted_after)
    with pytest.raises(AssetNotFound, match="run it again"):
        target.imports.commit(target.project.id, DepthTiffImporter(), src)
    assert target.assets() == {}

    again = target.imports.commit(target.project.id, DepthTiffImporter(), src)
    assert again.batch_id is not None and again.depth_maps_attached == 1
    target.close()


def test_kitti_depth_round_trips_within_half_a_count_and_reports_the_conversion(
    tmp_path: Path,
) -> None:
    released = Released(tmp_path, extremes=True)
    dest = _export(released, KittiDepthExporter(), tmp_path / "out", allow_lossy=True)
    released.close()
    target = _target_project(tmp_path)
    imports = target.imports

    plan = imports.inspect(target.project.id, KittiDepthImporter(), dest)
    (conversion,) = plan.depth_conversions
    assert conversion.kind is DepthLossKind.INTEGER_COUNTS
    run = imports.commit(target.project.id, KittiDepthImporter(), dest)
    assert run.depth_maps_attached == 2 and run.depth_conversions == plan.depth_conversions

    depth = target.depth
    by_hash = target.assets()
    for content_hash, source in released.maps.items():
        stored = depth.read(target.project.id, by_hash[content_hash].id)
        for back, original in zip(stored.values, source.values, strict=True):
            if not isfinite(original) or original in (FAR,) or original < 0.002:
                assert isnan(back)
            else:
                assert abs(back - original) <= 1 / 512 + 1e-6
    target.close()


def _depth_source(
    tmp_path: Path, descriptor: dict[str, object], samples: array[float], width: int = WIDTH
) -> Path:
    src = tmp_path / "source"
    (src / "images").mkdir(parents=True)
    (src / "depth").mkdir()
    Image.new("RGB", (WIDTH, HEIGHT), (10, 20, 30)).save(src / "images" / "a.png")
    Image.frombytes("F", (width, len(samples) // width), samples.tobytes()).save(
        src / "depth" / "a.tiff"
    )
    (src / DESCRIPTOR_FILENAME).write_text(json.dumps(descriptor))
    return src


def _ones(width: int = WIDTH) -> array[float]:
    return array("f", [1.0] * (width * HEIGHT))


_FLOAT = {"unit": "m", "axis": "z", "encoding": "float32", "invalid": "nan"}


def test_a_depth_map_not_the_size_of_its_picture_is_refused(tmp_path: Path) -> None:
    src = _depth_source(tmp_path, _FLOAT, _ones(WIDTH - 1), WIDTH - 1)
    target = _target_project(tmp_path)

    with pytest.raises(DepthResolutionMismatch, match="a.tiff"):
        target.imports.inspect(target.project.id, DepthTiffImporter(), src)
    target.close()


@pytest.mark.parametrize("bad", [0.0, -2.5])
def test_a_zero_or_negative_distance_is_refused(tmp_path: Path, bad: float) -> None:
    samples = _ones()
    samples[5] = bad
    src = _depth_source(tmp_path, _FLOAT, samples)
    target = _target_project(tmp_path)

    with pytest.raises(DepthMapInvalid, match="a distance is positive"):
        target.imports.inspect(target.project.id, DepthTiffImporter(), src)
    target.close()


def test_a_descriptor_that_is_not_metric_z_depth_is_refused(tmp_path: Path) -> None:
    for case0, (change, match) in enumerate(
        [
            ({"axis": "ray"}, "along each pixel's ray"),
            ({"unit": "mm"}, "not a valid descriptor"),
            ({"encoding": "uint16", "invalid": "nan"}, "cannot be NaN"),
            ({"scale": 0.001}, "take no scale"),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        src = _depth_source(case_dir, {**_FLOAT, **change}, _ones())

        with pytest.raises(ImportSourceUnreadable, match=match):
            DepthTiffImporter().read(src)


def test_a_source_without_a_descriptor_is_refused(tmp_path: Path) -> None:
    src = _depth_source(tmp_path, _FLOAT, _ones())
    (src / DESCRIPTOR_FILENAME).unlink()

    with pytest.raises(ImportSourceUnreadable, match="are not guessed"):
        DepthTiffImporter().read(src)


def test_kitti_depth_reads_the_known_scale_without_one_stated(tmp_path: Path) -> None:
    src = tmp_path / "source"
    (src / "images").mkdir(parents=True)
    (src / "depth").mkdir()
    Image.new("RGB", (2, 1), (1, 2, 3)).save(src / "images" / "a.png")
    Image.new("RGB", (2, 1), (4, 5, 6)).save(src / "images" / "b.png")
    counts = array("H", [0, 512])
    Image.frombytes("I;16", (2, 1), counts.tobytes()).save(src / "depth" / "a.png")
    Image.frombytes("I;16", (2, 1), counts.tobytes()).save(src / "depth" / "stray.png")
    (src / DESCRIPTOR_FILENAME).write_text(
        json.dumps({"unit": "m", "axis": "z", "encoding": "uint16"})
    )

    dataset = KittiDepthImporter().read(src)
    by_name = {str(image.path): image for image in dataset.images}
    depth = by_name["images/a.png"].depth
    assert depth is not None and (depth.scale, depth.invalid_value) == (1 / 256, 0)
    assert by_name["images/b.png"].depth is None
    (loss,) = dataset.losses
    assert (loss.subject, loss.count, loss.reason) == ("depth", 1, "a depth map with no picture")

    target = _target_project(tmp_path)
    run = target.imports.commit(
        target.project.id,
        KittiDepthImporter(),
        src,
        consent=ImportConsent(kinds=frozenset({ImportLossKind.LABEL})),
    )
    assert run.depth_maps_attached == 1
    with_depth = [
        asset for asset in target.assets().values() if target.depth_or_none(asset) is not None
    ]
    (asset,) = with_depth
    stored = target.depth.read(target.project.id, asset.id)
    assert isnan(stored.values[0]) and stored.values[1] == 2.0
    target.close()


# --- declarations ---------------------------------------------------------------


def test_the_depth_formats_declare_their_writing_on_every_surface() -> None:
    assert export_format(DepthTiffExporter())["depth"] == "exact"
    assert export_format(KittiDepthExporter())["depth"] == "quantised"
    assert export_format(exporters()["coco"])["depth"] is None
    (target,) = DepthTiffExporter().targets
    assert target.carries_depth and not target.supported_geometries
    assert export_target(target, DepthTiffExporter())["depth"] is True
    rows = {(row.format, row.direction): row.depth for row in format_matrix().rows}
    assert rows[("depth-tiff", "export")] == "exact"
    assert rows[("kitti-depth", "export")] == "quantised"
    assert rows[("depth-tiff", "import")] == "exact"
    assert rows[("kitti-depth", "import")] == "quantised"
    assert rows[("coco", "export")] is None


def test_a_target_carrying_depth_needs_an_exporter_that_writes_it() -> None:
    class Pretender:
        format_name = "pretender"
        lossy = True
        supported_geometries: frozenset[GeometryType] = frozenset()
        degraded_geometries: frozenset[GeometryType] = frozenset()
        targets = frozenset(
            {
                ExportTarget(
                    name="pretender",
                    label="pretender",
                    family=TargetFamily.OTHER,
                    tasks=frozenset(),
                    supported_geometries=frozenset(),
                    carries_depth=True,
                    hints=PreprocessingHints(
                        recommended_size=None,
                        recommended_strategy=None,
                        trainer_resizes=True,
                        augmentation_common=False,
                    ),
                )
            }
        )

        def export(self, *args: object, **kwargs: object) -> None: ...

    with pytest.raises(InvalidExportTarget, match="carrying depth maps"):
        validate_targets(Pretender())  # type: ignore[arg-type]


def test_a_run_writing_no_batch_still_attaches_the_depth_maps(tmp_path: Path) -> None:
    src = _depth_source(tmp_path, _FLOAT, _ones())
    held = src / "depth" / "a.tiff"
    aside = tmp_path / "a.tiff"
    held.rename(aside)
    target = _target_project(tmp_path)
    first = target.imports.commit(target.project.id, DepthTiffImporter(), src)
    assert first.batch_id is not None and first.depth_maps_attached == 0

    aside.rename(held)
    again = target.imports.commit(target.project.id, DepthTiffImporter(), src)
    assert again.batch_id is None and again.depth_maps_attached == 1
    (asset,) = target.assets().values()
    assert target.depth.read(target.project.id, asset.id).values.tobytes() == _ones().tobytes()
    target.close()


def test_a_repeated_picture_s_depth_map_goes_with_it_as_an_image_loss(tmp_path: Path) -> None:
    src = _depth_source(tmp_path, _FLOAT, _ones())
    (src / "images" / "b.png").write_bytes((src / "images" / "a.png").read_bytes())
    other = _ones()
    other[0] = 2.0
    Image.frombytes("F", (WIDTH, HEIGHT), other.tobytes()).save(src / "depth" / "b.tiff")
    target = _target_project(tmp_path)

    plan = target.imports.inspect(target.project.id, DepthTiffImporter(), src)
    (loss,) = plan.losses
    assert (loss.kind, loss.subject) == (ImportLossKind.IMAGE, "images/b.png")
    assert plan.depth_maps == 1
    run = target.imports.commit(
        target.project.id,
        DepthTiffImporter(),
        src,
        consent=ImportConsent(kinds=frozenset({ImportLossKind.IMAGE})),
    )
    (asset,) = target.assets().values()
    assert run.depth_maps_attached == 1
    assert target.depth.read(target.project.id, asset.id).values.tobytes() == _ones().tobytes()
    target.close()


def test_a_sequence_frame_repeating_a_picture_with_another_map_is_refused(tmp_path: Path) -> None:
    from visionset.kernel.services import import_service

    src = _depth_source(tmp_path, _FLOAT, _ones())
    other = _ones()
    other[0] = 2.0
    Image.frombytes("F", (WIDTH, HEIGHT), other.tobytes()).save(src / "depth" / "b.tiff")
    kept = ImportedImage(path="images/a.png", depth=ImportedDepth(path="depth/a.tiff"))
    probe = import_service._Probe(content_hash="x", width=WIDTH, height=HEIGHT, format=None)
    same = ImportedImage(path="images/b.png", depth=ImportedDepth(path="depth/a.tiff"))
    differing = ImportedImage(path="images/b.png", depth=ImportedDepth(path="depth/b.tiff"))
    root = src.resolve()

    found, _ = import_service._planned_depths(root, [kept], {kept.path: [same]}, {kept.path: probe})
    assert list(found) == [kept.path]
    with pytest.raises(ImportSourceUnreadable, match="two different depth maps"):
        import_service._planned_depths(root, [kept], {kept.path: [differing]}, {kept.path: probe})


@pytest.mark.parametrize(("far", "near", "named"), [(True, False, 1), (False, True, 1)])
def test_kitti_depth_names_a_map_out_of_range_at_either_end(
    tmp_path: Path, far: bool, near: bool, named: int
) -> None:
    fixture = Fixture(tmp_path / "origin")
    fixture.label({})
    asset = fixture.batches.assets(fixture.batch_id)[0]
    values = [1.0] * (WIDTH * HEIGHT)
    values[0] = FAR if far else 1.0
    values[1] = NEAR if near else 1.0
    DepthService(fixture.workspace).attach(
        fixture.project.id, asset.id, DepthRaster.of(WIDTH, HEIGHT, values)
    )
    report = fixture.releases.check_export(fixture.publish(), KittiDepthExporter())
    fixture.close()

    assert any(note.startswith(f"{named} depth map(s) hold") for note in report.format_notes)


def test_kitti_depth_says_nothing_of_depth_for_a_release_without_one(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path / "origin")
    fixture.label({})
    report = fixture.releases.check_export(fixture.publish(), KittiDepthExporter())
    fixture.close()

    assert report.format_notes == () and report.uncarried == ()


# --- yolo-depth -----------------------------------------------------------------


def _npy_floats(path: Path) -> tuple[tuple[int, int], bytes]:
    data = path.read_bytes()
    assert data[:8] == b"\x93NUMPY\x01\x00"
    (length,) = struct.unpack("<H", data[8:10])
    assert (10 + length) % 64 == 0
    header = ast.literal_eval(data[10 : 10 + length].decode("latin1"))
    assert (header["descr"], header["fortran_order"]) == ("<f4", False)
    return header["shape"], data[10 + length :]


def test_yolo_depth_writes_the_ultralytics_depth_layout(tmp_path: Path, released: Released) -> None:
    dest = _export(released, YoloDepthExporter(), tmp_path / "out")
    released.close()

    assert sorted(path.name for path in (dest / "depth" / "train").iterdir()) == sorted(
        f"{content_hash}.npy" for content_hash in released.maps
    )
    assert len(list((dest / "images" / "train").iterdir())) == 3
    assert not list(dest.glob("*.txt"))
    yaml_lines = (dest / "data.yaml").read_text().splitlines()
    assert yaml_lines[1:] == [
        "train: images/train",
        "val: images/train",
        "names:",
        "  0: depth",
    ]
    descriptor = json.loads((dest / DESCRIPTOR_FILENAME).read_text())
    assert (descriptor["format"], descriptor["encoding"], descriptor["invalid"]) == (
        "yolo-depth",
        "float32",
        "nan",
    )
    assert sorted(descriptor["origins"].values()) == ["estimated", "measured"]


def test_an_independent_npy_reader_sees_the_stored_metres_bit_for_bit(
    tmp_path: Path, released: Released
) -> None:
    dest = _export(released, YoloDepthExporter(), tmp_path / "out")
    released.close()

    for content_hash, source in released.maps.items():
        shape, samples = _npy_floats(dest / "depth" / "train" / f"{content_hash}.npy")
        assert shape == (HEIGHT, WIDTH)
        expected = array("f", source.values)
        if expected.itemsize == 4 and struct.pack("=f", 1.0) != struct.pack("<f", 1.0):
            expected.byteswap()
        assert samples == expected.tobytes()


def test_yolo_depth_names_each_fold_it_wrote_in_the_dataset_yaml(tmp_path: Path) -> None:
    released = Released(tmp_path, split=SplitRecipe(train=0.34, val=0.33, test=0.33, seed=1))
    dest = _export(released, YoloDepthExporter(), tmp_path / "out")
    released.close()

    folds = {path.name for path in (dest / "images").iterdir()}
    lines = (dest / "data.yaml").read_text().splitlines()
    for fold in ("train", "val", "test"):
        if fold in folds:
            assert f"{fold}: images/{fold}" in lines
    assert any(line.startswith("val: images/") for line in lines)


def test_yolo_depth_carries_a_depth_release_whole_and_asks_nothing(released: Released) -> None:
    report = released.fixture.releases.check_export(released.release_id, YoloDepthExporter())
    released.close()

    assert report.uncarried == ()
    assert report.compatible and not report.consent_required
    assert report.format_notes == (
        "1 picture(s) carry no depth map; they are written, and Ultralytics' depth trainer "
        "skips a picture with no map",
    )


def test_yolo_depth_names_a_map_ultralytics_counts_as_no_measurement(tmp_path: Path) -> None:
    released = Released(tmp_path, extremes=True)
    report = released.fixture.releases.check_export(released.release_id, YoloDepthExporter())
    released.close()

    assert not report.consent_required
    assert any(
        note.startswith("2 depth map(s) hold a distance of 0.001 m or less")
        for note in report.format_notes
    )


def test_the_yolo26_depth_target_is_the_one_trainer_that_lists_depth() -> None:
    targets = {target.name: target for target in YoloDepthExporter.targets}
    assert set(targets) == {"yolo-depth", "yolo26-depth"}
    assert (targets["yolo-depth"].family, targets["yolo-depth"].tasks) == (
        TargetFamily.OTHER,
        frozenset(),
    )
    trainer = targets["yolo26-depth"]
    assert (trainer.family, trainer.tasks) == (TargetFamily.ULTRALYTICS_YOLO, {Task.DEPTH})
    assert all(one.carries_depth and not one.supported_geometries for one in targets.values())
    validate_targets(YoloDepthExporter())
    assert export_format(YoloDepthExporter())["depth"] == "exact"
    listing = {
        target.name
        for plugin in exporters().values()
        for target in plugin.targets
        if Task.DEPTH in target.tasks
    }
    assert listing == {"yolo26-depth"}
