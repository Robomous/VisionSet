"""``mosaic``: four train images on one canvas, the donors chosen from the variant's own seed."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from PIL import Image, ImageChops
from pydantic import ValidationError
from tests.kernel.test_export_seam import ImageWriter
from tests.kernel.test_preprocessing_recipe_service import _Pictured
from tests.kernel.test_release_service import SIGN

from visionset.kernel.domain import (
    Annotation,
    AugmentLoss,
    AugmentOp,
    AugmentStep,
    BalancePolicy,
    BboxGeometry,
    CarriedExport,
    CarriedLabels,
    CarriedModality,
    ClassBalance,
    GeometryType,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    ManifestOccurrence,
    ManifestSource,
    MosaicDonor,
    MosaicDraw,
    MosaicSnapshot,
    MosaicTile,
    PolygonGeometry,
    ReasonCode,
    RecipeSpec,
    ReplayOutcome,
    ResizeStep,
    ResizeStrategy,
    SplitAssignment,
    SplitRecipe,
    TransformedFile,
    TransformedView,
    plugin_manifest,
    read_export_report,
    resolve_augmentation,
    sample_step,
    select_donors,
    source_of_content_hash,
    transform_manifest,
    variant_seed,
)
from visionset.kernel.domain.preprocessing_transform import _mosaic_labels
from visionset.kernel.errors import (
    AugmentationDonorsInsufficient,
    AugmentationIncompatible,
    AugmentationPreviewUnsupported,
    AugmentationTracksUnsupported,
    LossyExportNotConsented,
    PreprocessingStepUnsupportedGeometry,
)
from visionset.kernel.services import (
    EXPORT_REPORT_FILENAME,
    PreprocessingRecipeService,
    export_environment,
)
from visionset.kernel.services.release_service import replay_export_report, transformed_bytes
from visionset.preprocessing.pillow import PillowAugmentDriver
from visionset.preprocessing.registry import drivers

WIDTH, HEIGHT = 200, 100
MOSAIC = AugmentStep(op=AugmentOp.MOSAIC)


def _spec(*steps: ResizeStep | AugmentStep, variants: int = 3) -> RecipeSpec:
    return RecipeSpec(target=None, steps=steps or (MOSAIC,), variants_per_asset=variants)


def _asset(content_hash: str, *geometries: BboxGeometry | PolygonGeometry) -> ManifestAsset:
    return ManifestAsset(
        asset_id=uuid4(),
        content_hash=content_hash,
        uri="/img/a.png",
        width=WIDTH,
        height=HEIGHT,
        annotations=tuple(
            ManifestAnnotation(
                id=uuid4(),
                label_class="thing",
                schema_version=1,
                geometry=geometry,
                provenance="human",
            )
            for geometry in geometries
        ),
    )


def _box(x: float = 20.0, y: float = 10.0) -> BboxGeometry:
    return BboxGeometry(x=x, y=y, width=60.0, height=40.0)


def _hash(index: int) -> str:
    return f"{index:02x}" * 32


def _view(
    train: list[ManifestAsset], held_out: list[ManifestAsset] = (), **manifest: object
) -> tuple[Manifest, list[TransformedFile]]:
    built = Manifest.model_construct(
        schema_version=1, classes=(), assets=(*train, *held_out), **manifest
    )
    folds = SplitAssignment(
        train=tuple(one.asset_id for one in train),
        val=tuple(one.asset_id for one in held_out),
    )
    view = transform_manifest(built, _spec(), folds)
    return built, [one for one in view.files if one.variant > 0]


# --- the donors ------------------------------------------------------------------------


def test_donors_are_other_train_images_never_held_out_ones_nor_the_base() -> None:
    train = [_asset(_hash(index), _box()) for index in range(5)]
    twin = _asset(_hash(0), _box(x=100.0))
    held_out = [_asset(_hash(index)) for index in range(10, 14)]
    built, variants = _view([*train, twin], held_out)

    train_hashes = {one.content_hash for one in train}
    origin = {
        str(annotation.id): asset for asset in built.assets for annotation in asset.annotations
    }
    assert len(variants) == 3 * 6
    for file in variants:
        assert file.plan is not None and file.plan.mosaic is not None
        donors = {one.content_hash for one in file.plan.mosaic.donors}
        assert len(donors) == 3 and donors <= train_hashes - {file.content_hash}
        sources = {origin[one.id.split("-mos")[0]].content_hash for one in file.annotations}
        assert sources <= donors | {file.content_hash}
        assert source_of_content_hash(file.key) == (file.content_hash, file.variant)
        assert f"-mos{file.plan.mosaic.digest()}-aug" in file.key
    # The twin shares its bytes and so its seed, its donors and its key, as one file.
    assert {one.key for one in variants if one.asset_id == train[0].asset_id} == {
        one.key for one in variants if one.asset_id == twin.asset_id
    }
    handed = plugin_manifest(built, TransformedView(files=tuple(variants)))
    ids = [one.id for asset in handed.assets for one in asset.annotations]
    assert len(ids) == len(set(ids))


def test_the_choice_never_depends_on_the_pool_order_or_the_held_out_folds() -> None:
    pool = [_hash(index) for index in range(1, 9)]
    seed = b"\x07" * 32
    assert select_donors(pool, MOSAIC, seed) == select_donors(pool[::-1], MOSAIC, seed)
    assert len(set(select_donors(pool, MOSAIC, seed))) == 3

    train = [_asset(_hash(index), _box()) for index in range(5)]
    _, alone = _view(train)
    _, beside = _view(train, [_asset(_hash(20), _box()), _asset(_hash(21))])
    assert [(one.key, one.annotations) for one in alone] == [
        (one.key, one.annotations) for one in beside
    ]


@pytest.mark.parametrize("distinct", [1, 3])
def test_a_train_fold_without_three_other_images_is_refused(distinct: int) -> None:
    train = [_asset(_hash(index), _box()) for index in range(distinct)]
    train.append(_asset(_hash(0), _box()))
    with pytest.raises(AugmentationDonorsInsufficient, match=f"holds {distinct} distinct"):
        _view(train, [_asset(_hash(index)) for index in range(10, 14)])


def test_four_distinct_train_images_are_enough() -> None:
    _, variants = _view([_asset(_hash(index), _box()) for index in range(4)])
    assert len(variants) == 12


def test_a_train_fold_holding_sequence_frames_is_refused_and_a_held_out_one_is_not() -> None:
    train = [_asset(_hash(index), _box()) for index in range(5)]
    held_out = [_asset(_hash(9))]

    def framed(asset: ManifestAsset) -> tuple[ManifestSource, ...]:
        occurrence = ManifestOccurrence(position=0, timestamp=None, asset_id=asset.asset_id)
        return (ManifestSource(source_id=uuid4(), occurrences=(occurrence,)),)

    with pytest.raises(AugmentationTracksUnsupported, match="frames of a sequence"):
        _view(train, held_out, sources=framed(train[2]))
    _view(train, held_out, sources=framed(held_out[0]))


def test_a_donor_carrying_a_polygon_is_refused() -> None:
    train = [_asset(_hash(index), _box()) for index in range(4)]
    train.append(_asset(_hash(4), PolygonGeometry(points=[(1.0, 1.0), (9.0, 1.0), (5.0, 8.0)])))
    with pytest.raises(PreprocessingStepUnsupportedGeometry, match="polygon"):
        _view(train)


# --- the labels ------------------------------------------------------------------------


def _tiled(*boxes: BboxGeometry, min_visible: float) -> tuple[list[object], list[bool]]:
    """The base's ``boxes`` through a draw whose base tile shows source x in [25, 75)."""
    donors = [MosaicDonor(content_hash=_hash(index), width=100, height=100) for index in (1, 2, 3)]
    snapshot = MosaicSnapshot(width=100, height=100, donors=tuple(donors))

    def tile(source: int, x: int, y: int, width: int, height: int) -> MosaicTile:
        return MosaicTile(
            source=source,
            x=x,
            y=y,
            width=width,
            height=height,
            scaled_width=100,
            scaled_height=100,
            crop_x=(100 - width) // 2,
            crop_y=(100 - height) // 2,
        )

    draw = MosaicDraw(
        centre_x=50,
        centre_y=100,
        tiles=(
            tile(0, 0, 0, 50, 100),
            tile(1, 50, 0, 50, 100),
            tile(2, 0, 100, 50, 0),
            tile(3, 50, 100, 50, 0),
        ),
    )
    base = [
        (
            ManifestAnnotation(
                id=uuid4(), label_class="thing", schema_version=1, geometry=box, provenance="human"
            ),
            box,
        )
        for box in boxes
    ]
    losses: dict[UUID, AugmentLoss] = {}
    kept = _mosaic_labels(
        [base, [], [], []], draw, snapshot, AugmentOp.MOSAIC, min_visible, losses=losses
    )
    return [geometry for _, geometry in kept], [loss.dropped for loss in losses.values()]


def test_a_box_keeps_min_visible_of_its_area_or_is_dropped() -> None:
    half = BboxGeometry(x=65.0, y=10.0, width=20.0, height=10.0)
    kept, losses = _tiled(half, min_visible=0.5)
    assert kept == [BboxGeometry(x=40.0, y=10.0, width=10.0, height=10.0)]
    assert losses == [False]

    kept, losses = _tiled(half, min_visible=0.5000001)
    assert kept == [] and losses == [True]


def test_clipped_and_dropped_boxes_are_counted_apart_and_a_whole_one_not_at_all() -> None:
    inside = BboxGeometry(x=30.0, y=30.0, width=10.0, height=10.0)
    cut = BboxGeometry(x=65.0, y=30.0, width=20.0, height=10.0)
    gone = BboxGeometry(x=80.0, y=30.0, width=10.0, height=10.0)
    kept, losses = _tiled(inside, cut, gone, min_visible=0.25)
    assert kept == [
        BboxGeometry(x=5.0, y=30.0, width=10.0, height=10.0),
        BboxGeometry(x=40.0, y=30.0, width=10.0, height=10.0),
    ]
    assert losses == [False, True]


# --- the recipe ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("steps", "reason"),
    [
        ((AugmentStep(op=AugmentOp.HFLIP), MOSAIC), "only a resize may precede it"),
        ((MOSAIC, AugmentStep(op=AugmentOp.ROTATE)), "mosaic and rotate cannot share"),
        ((MOSAIC, AugmentStep(op=AugmentOp.OBJECT_SAFE_CROP)), "object_safe_crop comes before"),
    ],
)
def test_mosaic_is_the_recipes_one_move_and_runs_first(
    steps: tuple[AugmentStep, ...], reason: str
) -> None:
    with pytest.raises(ValidationError, match=reason):
        RecipeSpec(target=None, steps=steps, variants_per_asset=1)


def test_a_resize_may_precede_it_and_pixel_value_steps_follow_it() -> None:
    RecipeSpec(
        target=None,
        steps=(
            ResizeStep(strategy=ResizeStrategy.STRETCH, width=32, height=32),
            MOSAIC,
            AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST),
            AugmentStep(op=AugmentOp.COARSE_DROPOUT),
        ),
        variants_per_asset=1,
    )


def test_a_balanced_mosaic_is_refused() -> None:
    with pytest.raises(ValidationError, match="four images' labels"):
        RecipeSpec(
            target=None,
            steps=(MOSAIC,),
            variants_per_asset=2,
            balance=ClassBalance(policy=BalancePolicy.UNIFORM),
        )


@pytest.mark.parametrize(("composites", "refused"), [(False, True), (True, False), (None, False)])
def test_a_format_that_writes_no_composite_refuses_it(
    composites: bool | None, refused: bool
) -> None:
    carried = CarriedExport(
        split=True,
        modalities=(CarriedModality(modality="image", assets=5, augmented=3),),
        labels=(
            CarriedLabels(
                label_class="thing",
                geometry=GeometryType.BBOX,
                modality="image",
                annotations=5,
                augmented=3,
            ),
        ),
    )
    resolution = resolve_augmentation(_spec(), carried, composites=composites)
    assert (ReasonCode.FORMAT_UNSUPPORTED in resolution.reasons()) is refused


# --- an export -------------------------------------------------------------------------


class _Composing(ImageWriter):
    writes_composites = True


class _Centred(_Pictured):
    """Eight real pictures, each holding one box, by default small enough at its centre that no
    tile cuts it."""

    def __init__(
        self, tmp_path: Path, box: tuple[float, float, float, float] = (31.0, 23.0, 2.0, 2.0)
    ) -> None:
        super().__init__(tmp_path, assets=8)
        self.box = box

    def ready(self) -> UUID:
        self.schemas.create_version(self.project.id, [SIGN])
        batch = self.batches.create(self.project.id, "centred", self.asset_ids)
        self.batches.approve(batch.id)
        (job,) = self.batches.jobs(batch.id)
        self.batches.start(batch.id)
        self.jobs.start(job.id)
        for asset_id in self.asset_ids:
            self.annotations.add(job.id, [_sign(asset_id, *self.box)])
        self.jobs.complete(job.id)
        self.batches.complete(batch.id)
        self.datasets.promote(batch.id)
        return self.dataset_id


def _sign(asset_id: UUID, x: float, y: float, width: float, height: float) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class="sign",
        schema_version=1,
        geometry=BboxGeometry(x=x, y=y, width=width, height=height),
        provenance="human",
    )


SPLIT = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=3)


def test_an_export_composes_train_images_and_its_report_replays(tmp_path: Path) -> None:
    fixture = _Pictured(tmp_path, assets=10)
    release = fixture.releases.publish(fixture.ready(), "v1", split=SPLIT)
    spec = _spec(ResizeStep(strategy=ResizeStrategy.STRETCH, width=40, height=40), MOSAIC)
    runs = []
    for name in ("one", "two"):
        plugin = _Composing()
        result = fixture.releases.export(
            release.id, plugin, tmp_path / name, allow_lossy=True, recipe=spec, drivers=drivers()
        )
        assert plugin.handed is not None and result.preprocessing is not None
        runs.append((plugin.handed, result.preprocessing))
    (handed, preprocessing), (again, repeated) = runs

    assert repeated.mapping == preprocessing.mapping
    assert [(one.content_hash, one.annotations) for one in again.assets] == [
        (one.content_hash, one.annotations) for one in handed.assets
    ]
    ids = [one.id for asset in handed.assets for one in asset.annotations]
    assert len(ids) == len(set(ids))

    with fixture.workspace.unit_of_work() as uow:
        hashes = {asset_id: uow.assets.get(asset_id).content_hash for asset_id in fixture.asset_ids}
    train = {hashes[one] for one in fixture.releases.assignment(release.id).train}
    variants = [row for row in preprocessing.mapping if row.variant > 0]
    assert len(variants) == 3 * len(train)
    plans = {
        (plan.content_hash, plan.mosaic_digest, plan.variant): plan for plan in preprocessing.plans
    }
    for row in variants:
        plan = plans[(row.source_content_hash, row.mosaic, row.variant)]
        assert plan.mosaic is not None
        assert {one.content_hash for one in plan.mosaic.donors} <= train - {row.source_content_hash}
        with Image.open(tmp_path / "one" / row.file) as written:
            assert written.size == (40, 40)

    report = read_export_report((tmp_path / "one" / EXPORT_REPORT_FILENAME).read_bytes())
    environment = export_environment(drivers())
    assert report.report_version == 6
    assert replay_export_report(report, environment).outcome is ReplayOutcome.MATCH

    first = preprocessing.plans[0]
    assert first.mosaic is not None
    held_out = next(iter(set(hashes.values()) - train))
    swapped = first.mosaic.model_copy(
        update={
            "donors": (
                first.mosaic.donors[0].model_copy(update={"content_hash": held_out}),
                *first.mosaic.donors[1:],
            )
        }
    )
    (draw,) = first.draws
    assert isinstance(draw, MosaicDraw)
    moved = draw.model_copy(update={"centre_x": draw.centre_x + 1})
    for tampered in (
        first.model_copy(update={"mosaic": swapped}),
        first.model_copy(update={"draws": (moved,)}),
    ):
        forged = report.model_copy(
            update={
                "preprocessing": preprocessing.model_copy(
                    update={"plans": (tampered, *preprocessing.plans[1:])}
                )
            }
        )
        assert replay_export_report(forged, environment).outcome is ReplayOutcome.MISMATCH
    fixture.close()


def test_consent_is_asked_when_a_tile_cuts_a_box_and_not_otherwise(tmp_path: Path) -> None:
    cutting = _Pictured(tmp_path / "cutting", assets=10)
    release = cutting.releases.publish(cutting.ready(), "v1", split=SPLIT)
    with pytest.raises(LossyExportNotConsented, match="mosaic augmentation") as refused:
        cutting.releases.export(
            release.id, _Composing(), tmp_path / "refused", recipe=_spec(), drivers=drivers()
        )
    assert not (tmp_path / "refused").exists()
    rows = [one for one in refused.value.compatibility.classes if one.augmented_by == "mosaic"]
    assert rows and {one.status.value for one in rows} <= {"dropped", "degraded"}
    cutting.close()

    centred = _Centred(tmp_path / "centred")
    release = centred.releases.publish(centred.ready(), "v1", split=SPLIT)
    result = centred.releases.export(
        release.id, _Composing(), tmp_path / "written", recipe=_spec(), drivers=drivers()
    )
    assert result.preprocessing is not None
    assert result.preprocessing.augment_dropped_annotations == 0
    assert result.preprocessing.augment_clipped_annotations == 0
    assert result.augmented_annotation_count == 4 * result.augmented_file_count
    centred.close()


#: A box over the whole 64 by 48 picture: every tile shows a centred part of it,
#: so a tile cuts it and never cuts it away.
WHOLE = (0.0, 0.0, 64.0, 48.0)


@pytest.mark.parametrize(
    ("min_visible", "status"),
    [(0.001, "degraded"), (1.0, "dropped")],
    ids=["clipped-only", "discarded-only"],
)
def test_a_clipped_box_and_a_discarded_one_each_need_consent_and_count_apart(
    tmp_path: Path, min_visible: float, status: str
) -> None:
    fixture = _Centred(tmp_path, box=WHOLE)
    release = fixture.releases.publish(fixture.ready(), "v1", split=SPLIT)
    spec = _spec(AugmentStep(op=AugmentOp.MOSAIC, params={"min_visible": min_visible}))

    with pytest.raises(LossyExportNotConsented, match="mosaic augmentation") as refused:
        fixture.releases.export(
            release.id, _Composing(), tmp_path / "refused", recipe=spec, drivers=drivers()
        )
    assert not (tmp_path / "refused").exists()
    rows = [one for one in refused.value.compatibility.classes if one.augmented_by == "mosaic"]
    assert rows and {one.status.value for one in rows} == {status}

    result = fixture.releases.export(
        release.id,
        _Composing(),
        tmp_path / "written",
        allow_lossy=True,
        recipe=spec,
        drivers=drivers(),
    )
    preprocessing = result.preprocessing
    assert preprocessing is not None
    counted = (preprocessing.augment_clipped_annotations, preprocessing.augment_dropped_annotations)
    if status == "degraded":
        # Every copy is cut and none falls under a thousandth of its area: clipped, never dropped.
        assert counted[0] > 0 and counted[1] == 0
    else:
        # Under a min_visible of 1 a cut copy is dropped, never kept clipped.
        assert counted[0] == 0 and counted[1] > 0
    fixture.close()


def test_a_format_without_composites_and_a_preview_of_a_variant_are_refused(
    tmp_path: Path,
) -> None:
    fixture = _Pictured(tmp_path, assets=10)
    release = fixture.releases.publish(fixture.ready(), "v1", split=SPLIT)
    with pytest.raises(AugmentationIncompatible, match="composes four train images"):
        fixture.releases.export(
            release.id,
            ImageWriter(),
            tmp_path / "out",
            allow_lossy=True,
            recipe=_spec(),
            drivers=drivers(),
        )
    assessment = fixture.releases.assess_recipe(
        release.id, ImageWriter(), _spec(), drivers=drivers()
    )
    assert assessment.refusal is not None
    assert assessment.refusal.code == "AUGMENTATION_INCOMPATIBLE"

    recipes = PreprocessingRecipeService(fixture.workspace)
    asset_id = fixture.asset_ids[0]
    with pytest.raises(AugmentationPreviewUnsupported, match="a preview shows one asset"):
        recipes.preview(fixture.project.id, _spec(), asset_id, variant=1, drivers=drivers())
    base = recipes.preview(fixture.project.id, _spec(), asset_id, variant=0, drivers=drivers())
    assert base.plan is None
    with Image.open(io.BytesIO(base.image)) as shown:
        assert shown.size == (64, 48)
    fixture.close()


def test_a_small_train_fold_is_refused_at_preflight_and_export_alike(tmp_path: Path) -> None:
    fixture = _Pictured(tmp_path, assets=5)
    release = fixture.releases.publish(fixture.ready(), "v1", split=SPLIT)
    assessment = fixture.releases.assess_recipe(
        release.id, _Composing(), _spec(), drivers=drivers()
    )
    assert assessment.refusal is not None
    assert assessment.refusal.code == "AUGMENTATION_DONORS_INSUFFICIENT"
    with pytest.raises(AugmentationDonorsInsufficient):
        fixture.releases.export(
            release.id,
            _Composing(),
            tmp_path / "out",
            allow_lossy=True,
            recipe=_spec(),
            drivers=drivers(),
        )
    assert not (tmp_path / "out").exists()
    fixture.close()


# --- the pixels ------------------------------------------------------------------------

#: Five train images of different sizes, each one colour with a white square its box marks.
PAINTED = tuple(
    zip(
        ((200, 100), (90, 160), (300, 300), (64, 48), (120, 80)),
        ((200, 0, 0), (0, 200, 0), (0, 0, 200), (200, 200, 0), (0, 200, 200)),
        strict=True,
    )
)


def _painted() -> tuple[Manifest, dict[str, bytes], dict[str, tuple[int, int, int]]]:
    blobs: dict[str, bytes] = {}
    colours: dict[str, tuple[int, int, int]] = {}
    assets = []
    for index, ((width, height), colour) in enumerate(PAINTED):
        square = (width // 3, height // 3, width // 3 + width // 4, height // 3 + height // 4)
        picture = Image.new("RGB", (width, height), colour)
        picture.paste((255, 255, 255), square)
        buffer = io.BytesIO()
        picture.save(buffer, "PNG")
        content_hash = _hash(index)
        blobs[content_hash], colours[content_hash] = buffer.getvalue(), colour
        box = BboxGeometry(
            x=square[0], y=square[1], width=square[2] - square[0], height=square[3] - square[1]
        )
        asset = _asset(content_hash, box)
        assets.append(asset.model_copy(update={"width": width, "height": height}))
    return (
        Manifest.model_construct(schema_version=1, classes=(), assets=tuple(assets)),
        blobs,
        colours,
    )


def _near(one: tuple[int, ...], other: tuple[int, ...]) -> bool:
    return max(abs(a - b) for a, b in zip(one, other, strict=True)) <= 30


def _white_within(picture: Image.Image, box: BboxGeometry) -> tuple[int, int, int, int] | None:
    """The bounds of the white pixels within three pixels of ``box``, in canvas pixels."""
    left, top = max(0, int(box.x) - 3), max(0, int(box.y) - 3)
    right = min(picture.width, int(box.x + box.width) + 4)
    bottom = min(picture.height, int(box.y + box.height) + 4)
    red, green, blue = picture.crop((left, top, right, bottom)).split()
    darkest = ImageChops.darker(ImageChops.darker(red, green), blue)
    bounds = darkest.point(lambda value: 255 if value > 200 else 0).getbbox()
    if bounds is None:
        return None
    return bounds[0] + left, bounds[1] + top, bounds[2] + left, bounds[3] + top


@pytest.mark.parametrize(
    "resize",
    [
        None,
        ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=160, height=96),
        ResizeStep(strategy=ResizeStrategy.STRETCH, width=97, height=61),
    ],
    ids=["none", "letterbox", "stretch"],
)
def test_every_tile_shows_its_own_source_where_the_labels_say(resize: ResizeStep | None) -> None:
    manifest, blobs, colours = _painted()
    step = AugmentStep(op=AugmentOp.MOSAIC, params={"min_visible": 0.01})
    spec = _spec(*((resize,) if resize else ()), step, variants=4)
    train = SplitAssignment(train=tuple(one.asset_id for one in manifest.assets))
    view = transform_manifest(manifest, spec, train)
    composed = [one for one in view.files if one.variant > 0]
    assert len(composed) == 4 * len(PAINTED)
    for file in composed:
        assert file.plan is not None and file.plan.mosaic is not None
        written = transformed_bytes(
            spec,
            drivers(),
            blobs[file.content_hash],
            content_hash=file.content_hash,
            variant=file.variant,
            plan=file.plan,
            donors=blobs.__getitem__,
        )
        with Image.open(io.BytesIO(written)) as opened:
            picture = opened.convert("RGB")
        assert picture.size == (file.width, file.height)

        sources = (file.content_hash, *(one.content_hash for one in file.plan.mosaic.donors))
        (draw,) = file.plan.draws
        assert isinstance(draw, MosaicDraw)
        for tile in draw.tiles:
            if tile.width == 0 or tile.height == 0:
                continue
            window = (tile.x, tile.y, tile.x + tile.width, tile.y + tile.height)
            shown = {colour for _, colour in picture.crop(window).getcolors(1 << 20) or ()}
            own = colours[sources[tile.source]]
            strangers = [colours[one] for one in sources if one != sources[tile.source]]
            assert not any(_near(one, other) for one in shown for other in strangers), tile
            assert any(_near(one, own) or min(one) > 200 for one in shown), tile

        for annotation in file.annotations:
            box = annotation.geometry
            assert isinstance(box, BboxGeometry)
            bounds = _white_within(picture, box)
            assert bounds is not None, (file.key, box)
            edges = (box.x, box.y, box.x + box.width, box.y + box.height)
            assert max(abs(a - b) for a, b in zip(bounds, edges, strict=True)) <= 1.5, (
                file.key,
                box,
                bounds,
            )


def test_a_long_thin_donor_is_resampled_only_where_its_tile_shows_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def png(width: int, height: int) -> bytes:
        buffer = io.BytesIO()
        Image.new("RGB", (width, height), (90, 30, 160)).save(buffer, "PNG")
        return buffer.getvalue()

    donors = (png(800, 1), png(1, 800), png(30, 30))
    snapshot = MosaicSnapshot(
        width=60,
        height=60,
        donors=(
            MosaicDonor(content_hash=_hash(1), width=800, height=1),
            MosaicDonor(content_hash=_hash(2), width=1, height=800),
            MosaicDonor(content_hash=_hash(3), width=30, height=30),
        ),
    )
    seed = variant_seed("recipe", _hash(0), 1)
    draw = sample_step(MOSAIC, seed, mosaic=snapshot)
    assert isinstance(draw, MosaicDraw)
    # Scaled whole to cover its tile, one donor would be over a hundred canvases.
    assert max(one.scaled_width * one.scaled_height for one in draw.tiles) > 100 * 60 * 60

    resized: list[tuple[int, int]] = []
    resize = Image.Image.resize

    def recording(image: Image.Image, size: tuple[int, int], *args: Any, **kwargs: Any) -> Any:
        resized.append(size)
        return resize(image, size, *args, **kwargs)

    monkeypatch.setattr(Image.Image, "resize", recording)
    written = PillowAugmentDriver().apply(
        MOSAIC, png(60, 60), seed=seed, variant=1, draw=draw, donors=donors
    )

    with Image.open(io.BytesIO(written)) as opened:
        assert opened.size == (60, 60)
    shown = [(one.width, one.height) for one in draw.tiles if one.width and one.height]
    assert sorted(resized) == sorted(shown)


#: A square canvas beside donors of three shapes, so a tile covered by the canvas's
#: size rather than its donor's would come out square.
SHAPED = MosaicSnapshot(
    width=100,
    height=100,
    donors=(
        MosaicDonor(content_hash=_hash(1), width=400, height=50),
        MosaicDonor(content_hash=_hash(2), width=50, height=400),
        MosaicDonor(content_hash=_hash(3), width=70, height=70),
    ),
)


def _draws(count: int) -> list[MosaicDraw]:
    draws = []
    for variant in range(1, count + 1):
        draw = sample_step(MOSAIC, variant_seed("recipe", _hash(0), variant), mosaic=SHAPED)
        assert isinstance(draw, MosaicDraw)
        draws.append(draw)
    return draws


def test_a_donors_tile_is_scaled_by_the_donors_own_shape() -> None:
    for draw in _draws(8):
        for tile in draw.tiles:
            if tile.source == 0 or not (tile.width and tile.height):
                continue
            donor = SHAPED.donors[tile.source - 1]
            width, height = donor.width, donor.height
            assert abs(tile.scaled_width * height - tile.scaled_height * width) <= width + height
            assert tile.scaled_width >= tile.width and tile.scaled_height >= tile.height


def test_each_image_reaches_every_quadrant_across_variants() -> None:
    placed = {source: set() for source in range(4)}
    for draw in _draws(40):
        for quadrant, tile in enumerate(draw.tiles):
            placed[tile.source].add(quadrant)
    assert all(quadrants == {0, 1, 2, 3} for quadrants in placed.values()), placed
