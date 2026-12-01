"""``object_safe_crop``: a window chosen from the labels, a variant keyed by what it read."""

from __future__ import annotations

import hashlib
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from tests.fixtures.media import write_image
from tests.kernel.test_export_seam import ImageWriter
from tests.kernel.test_preprocessing_recipe_service import _Pictured
from tests.kernel.test_release_service import SIGN, _box

from visionset.kernel.domain import (
    Annotation,
    AugmentOp,
    AugmentStep,
    BboxGeometry,
    ClassificationGeometry,
    ExportBudget,
    ExportReport,
    Geometry,
    GeometryType,
    KeypointsGeometry,
    LabelClass,
    LabelKind,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    MaskGeometry,
    ObjectSafeCropDraw,
    PolygonGeometry,
    RecipeSpec,
    ReplayOutcome,
    ResizeStep,
    ResizeStrategy,
    SplitAssignment,
    SplitRecipe,
    TransformedFile,
    TransformedView,
    Verdict,
    augmentation_matrix,
    crop_rect,
    draw_values,
    mask_from_bitmap,
    object_snapshot,
    plugin_manifest,
    read_export_report,
    recipe_hash,
    replay_export_report,
    sample_plan,
    source_of_content_hash,
    transform_manifest,
)
from visionset.kernel.errors import ExportBudgetExceeded, PreprocessingStepUnsupportedGeometry
from visionset.kernel.services import (
    EXPORT_REPORT_FILENAME,
    PreprocessingRecipeService,
    export_environment,
)
from visionset.kernel.services.release_service import (
    _Budgeted,
    _RecordingReader,
    _require_within_budget,
)
from visionset.preprocessing.registry import drivers

WIDTH, HEIGHT = 200, 100
CONTENT = "ab" * 32


def _safe(**params: float) -> AugmentStep:
    return AugmentStep(op=AugmentOp.OBJECT_SAFE_CROP, params=params)


def _spec(*steps: ResizeStep | AugmentStep, variants: int = 8) -> RecipeSpec:
    return RecipeSpec(target=None, steps=steps, variants_per_asset=variants)


def _asset(
    *geometries: Geometry, content_hash: str = CONTENT, ids: list[UUID] | None = None
) -> ManifestAsset:
    return ManifestAsset(
        asset_id=uuid4(),
        content_hash=content_hash,
        uri="/img/a.png",
        width=WIDTH,
        height=HEIGHT,
        annotations=tuple(
            ManifestAnnotation(
                id=uuid4() if ids is None else ids[index],
                label_class="thing",
                schema_version=1,
                geometry=geometry,
                provenance="human",
            )
            for index, geometry in enumerate(geometries)
        ),
    )


def _variants(spec: RecipeSpec, *assets: ManifestAsset) -> list[TransformedFile]:
    view = transform_manifest(
        Manifest.model_construct(schema_version=1, classes=(), assets=assets),
        spec,
        SplitAssignment(train=tuple(one.asset_id for one in assets)),
    )
    return [one for one in view.files if one.variant > 0]


def _draw(file: TransformedFile) -> ObjectSafeCropDraw:
    assert file.plan is not None
    (draw,) = file.plan.draws
    assert isinstance(draw, ObjectSafeCropDraw)
    return draw


def _mask(left: int, top: int, right: int, bottom: int) -> MaskGeometry:
    bitmap = bytearray(WIDTH * HEIGHT)
    for y in range(top, bottom):
        for x in range(left, right):
            bitmap[y * WIDTH + x] = 1
    return mask_from_bitmap(bitmap, height=HEIGHT, width=WIDTH)


# --- the window ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "geometries",
    [
        (BboxGeometry(x=150.5, y=60.25, width=30.0, height=20.5),),
        (PolygonGeometry(points=[(10.0, 10.0), (40.0, 12.0), (25.0, 44.0)]),),
        (_mask(120, 5, 160, 35),),
        (KeypointsGeometry(points=[(180.0, 90.0), (190.0, 95.0)]),),
        (
            BboxGeometry(x=0.0, y=0.0, width=190.0, height=95.0),
            BboxGeometry(x=170.0, y=70.0, width=8.0, height=6.0),
        ),
    ],
    ids=["box", "polygon", "mask", "keypoints", "a-big-and-a-small-box"],
)
def test_every_seeded_window_holds_its_object_whole_and_the_transform_keeps_it_uncut(
    geometries: tuple[Geometry, ...],
) -> None:
    assets = [_asset(*geometries, content_hash=f"{index:064x}") for index in range(25)]
    files = _variants(_spec(_safe(min_size=0.3)), *assets)

    assert len(files) == 200
    for file in files:
        draw = _draw(file)
        assert file.plan is not None and file.plan.objects is not None
        assert draw.target is not None and draw.objects == len(geometries)
        left, top, right, bottom = file.plan.objects.boxes[draw.target - 1]
        window = crop_rect(draw.window, WIDTH, HEIGHT)
        assert window[0] <= left and window[1] <= top
        assert right <= window[2] and bottom <= window[3]
        assert (file.width, file.height) == (window[2] - window[0], window[3] - window[1])
        cut = {loss.annotation_id for loss in file.augment_losses}
        assert any(UUID(one.id.split("-aug")[0]) not in cut for one in file.annotations)


def test_an_object_no_drawn_window_can_hold_widens_the_first_window_to_hold_it() -> None:
    whole = BboxGeometry(x=0.0, y=0.0, width=WIDTH, height=HEIGHT)

    (file,) = _variants(_spec(_safe(min_size=0.5), variants=1), _asset(whole))

    draw = _draw(file)
    assert (draw.fallback, draw.target) == ("widened", 1)
    assert crop_rect(draw.window, WIDTH, HEIGHT) == (0, 0, WIDTH, HEIGHT)
    assert file.augment_losses == ()
    assert draw_values(draw)["fallback"] == "widened"


@pytest.mark.parametrize(
    "outside",
    [
        BboxGeometry(x=-5.0, y=10.0, width=20.0, height=20.0),
        BboxGeometry(x=-30.0, y=-30.0, width=20.0, height=20.0),
    ],
    ids=["partly-off", "wholly-off"],
)
def test_a_label_off_the_image_is_no_object_any_window_can_hold(outside: BboxGeometry) -> None:
    asset = ManifestAsset(
        asset_id=uuid4(),
        content_hash=CONTENT,
        uri="/img/a.png",
        width=100,
        height=100,
        annotations=(
            ManifestAnnotation(
                id=uuid4(),
                label_class="thing",
                schema_version=1,
                geometry=outside,
                provenance="human",
            ),
        ),
    )
    spec = _spec(_safe(min_size=0.3))

    files = _variants(spec, asset)

    snapshot = object_snapshot(asset, spec)
    assert snapshot is not None and snapshot.boxes == ()
    for file in files:
        draw = _draw(file)
        assert (draw.fallback, draw.objects, draw.target) == ("no_objects", 0, None)


def test_an_image_with_no_objects_falls_back_to_a_centred_window_and_says_so() -> None:
    asset = _asset()
    spec = _spec(_safe(min_size=0.5))

    first, again = _variants(spec, asset), _variants(spec, asset)

    assert [one.plan for one in first] == [one.plan for one in again]
    for file in first:
        draw = _draw(file)
        assert (draw.fallback, draw.objects, draw.target) == ("no_objects", 0, None)
        left, top, right, bottom = crop_rect(draw.window, WIDTH, HEIGHT)
        assert abs(left - (WIDTH - right)) <= 1 and abs(top - (HEIGHT - bottom)) <= 1
        values = draw_values(draw)
        assert values["fallback"] == "no_objects" and "target" not in values


def test_the_plan_reads_the_labels_as_a_set_not_in_the_order_they_were_written() -> None:
    small = BboxGeometry(x=10.0, y=10.0, width=20.0, height=20.0)
    wide = PolygonGeometry(points=[(100.0, 40.0), (180.0, 40.0), (140.0, 90.0)])
    spec = _spec(_safe())
    # A manifest asset orders its labels by id, so fixed ids make the two really disagree.
    ids = [UUID(int=1), UUID(int=2)]
    one, other = _asset(small, wide, ids=ids), _asset(wide, small, ids=ids)
    assert [a.geometry for a in one.annotations] != [a.geometry for a in other.annotations]

    forward = _variants(spec, one)
    backward = _variants(spec, other)

    assert [one.plan for one in forward] == [one.plan for one in backward]
    assert [one.key for one in forward] == [one.key for one in backward]


# --- identity --------------------------------------------------------------------------


def test_one_image_under_two_labellings_is_two_variants_with_two_keys() -> None:
    left = _asset(BboxGeometry(x=5.0, y=5.0, width=20.0, height=20.0))
    right = _asset(BboxGeometry(x=170.0, y=70.0, width=20.0, height=20.0))
    files = _variants(_spec(_safe(), variants=2), left, right)

    by_asset = {
        asset.asset_id: [one for one in files if one.asset_id == asset.asset_id]
        for asset in (left, right)
    }
    one, other = by_asset[left.asset_id], by_asset[right.asset_id]
    assert [file.key for file in one] != [file.key for file in other]
    for k, (mine, theirs) in enumerate(zip(one, other, strict=True), start=1):
        assert mine.plan is not None and theirs.plan is not None
        assert mine.plan.seed() != theirs.plan.seed()
        assert mine.plan.draws != theirs.plan.draws
        assert source_of_content_hash(mine.key) == (CONTENT, k)
        assert mine.key.startswith(f"{CONTENT}-obj") and mine.key.endswith(f"-aug{k}")
    handed = plugin_manifest(
        Manifest.model_construct(schema_version=1, classes=(), assets=(left, right)),
        _view(left, right),
    )
    variant_keys = [asset.content_hash for asset in handed.assets if "-aug" in asset.content_hash]
    assert len(set(variant_keys)) == len(variant_keys) == 4


def _view(*assets: ManifestAsset) -> TransformedView:
    return transform_manifest(
        Manifest.model_construct(schema_version=1, classes=(), assets=assets),
        _spec(_safe(), variants=2),
        SplitAssignment(train=tuple(one.asset_id for one in assets)),
    )


def test_the_key_and_the_seed_carry_the_snapshot_digest_and_nothing_else_moves_them() -> None:
    box = BboxGeometry(x=40.0, y=20.0, width=20.0, height=20.0)
    renamed = _asset(box)
    relabelled = _asset(box)
    relabelled = relabelled.model_copy(
        update={
            "annotations": tuple(
                one.model_copy(update={"label_class": "other"}) for one in relabelled.annotations
            )
        }
    )
    moved = _asset(BboxGeometry(x=41.0, y=20.0, width=20.0, height=20.0))
    spec = _spec(_safe(), variants=1)
    snapshots = [object_snapshot(one, spec) for one in (renamed, relabelled, moved)]

    assert snapshots[0] is not None and snapshots[2] is not None
    assert snapshots[0] == snapshots[1]
    assert snapshots[0].digest() != snapshots[2].digest()
    (same,), (also,), (other,) = (_variants(spec, one) for one in (renamed, relabelled, moved))
    assert same.key == also.key == f"{CONTENT}-obj{snapshots[0].digest()[:16]}-aug1"
    assert other.key == f"{CONTENT}-obj{snapshots[2].digest()[:16]}-aug1"
    expected_seed = hashlib.sha256(
        f"{recipe_hash(spec)}:{CONTENT}:{snapshots[0].digest()}:1".encode()
    ).digest()
    assert same.plan is not None and same.plan.seed() == expected_seed


def test_a_recipe_that_reads_no_labels_keeps_its_seed_its_key_and_its_plan_bytes() -> None:
    spec = _spec(AugmentStep(op=AugmentOp.RANDOM_CROP), variants=2)
    labelled = _asset(BboxGeometry(x=5.0, y=5.0, width=20.0, height=20.0))
    other = _asset(BboxGeometry(x=150.0, y=60.0, width=20.0, height=20.0))

    files = _variants(spec, labelled, other)

    assert object_snapshot(labelled, spec) is None
    for file in files:
        assert file.plan is not None and file.plan.objects is None
        assert file.key == f"{CONTENT}-aug{file.variant}"
        assert (
            file.plan.seed()
            == hashlib.sha256(f"{recipe_hash(spec)}:{CONTENT}:{file.variant}".encode()).digest()
        )
        assert "objects" not in json.loads(file.plan.model_dump_json())
    assert [one.plan for one in files[:2]] == [one.plan for one in files[2:]]


# --- refusals --------------------------------------------------------------------------


def test_an_image_level_tag_is_refused_and_no_classifier_is_served() -> None:
    with pytest.raises(PreprocessingStepUnsupportedGeometry) as caught:
        _variants(_spec(_safe()), _asset(ClassificationGeometry()))
    assert caught.value.geometry == "classification_tag"

    cells = {(one.kind, one.op): one for one in augmentation_matrix(None)}
    assert cells[(LabelKind.CLASSIFICATION, "object_safe_crop")].verdict is Verdict.REFUSED
    assert cells[(LabelKind.BBOX, "object_safe_crop")].verdict is Verdict.CONDITIONAL


def test_a_step_that_moves_labels_before_it_is_refused_and_one_after_it_is_not() -> None:
    with pytest.raises(ValidationError, match="object_safe_crop comes before hflip"):
        _spec(AugmentStep(op=AugmentOp.HFLIP), _safe())
    _spec(AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST), _safe(), AugmentStep(op=AugmentOp.HFLIP))
    _spec(_safe(), AugmentStep(op=AugmentOp.ZOOM), AugmentStep(op=AugmentOp.COARSE_DROPOUT))


def test_two_assets_sharing_an_image_count_once_per_labelling_in_the_budget() -> None:
    def budget(max_files: int, *assets: ManifestAsset) -> None:
        _require_within_budget(
            Manifest.model_construct(schema_version=1, classes=(), assets=assets),
            ImageWriter(),
            _spec(_safe(), variants=2),
            SplitAssignment(train=tuple(one.asset_id for one in assets)),
            _Budgeted(ExportBudget(max_files=max_files), _Sized()),  # type: ignore[arg-type]
        )

    box = BboxGeometry(x=5.0, y=5.0, width=20.0, height=20.0)
    moved = BboxGeometry(x=170.0, y=70.0, width=20.0, height=20.0)
    # One base image and two variants per labelling: identical labels share them.
    budget(3, _asset(box), _asset(box))
    with pytest.raises(ExportBudgetExceeded) as caught:
        budget(4, _asset(box), _asset(moved))
    assert caught.value.files == 5


class _Sized:
    def size(self, content_hash: str) -> int:
        return 1


def test_a_plan_is_never_sampled_without_the_labels_it_reads() -> None:
    with pytest.raises(ValueError, match="no snapshot"):
        sample_plan(_spec(_safe()), content_hash=CONTENT, variant=1)


# --- the export seam -------------------------------------------------------------------


class _OneImage:
    def __init__(self, image: bytes) -> None:
        self._image = image

    def get(self, content_hash: str) -> BytesIO:
        return BytesIO(self._image)


def test_the_reader_hands_each_labelling_of_one_image_its_own_pixels(tmp_path: Path) -> None:
    image = write_image(tmp_path / "one.png", size=(WIDTH, HEIGHT), seed=4).read_bytes()
    left = _asset(BboxGeometry(x=5.0, y=5.0, width=20.0, height=20.0))
    right = _asset(BboxGeometry(x=170.0, y=70.0, width=20.0, height=20.0))
    manifest = Manifest.model_construct(schema_version=1, classes=(), assets=(left, right))
    spec = _spec(_safe(min_size=0.3), variants=1)
    view = transform_manifest(
        manifest, spec, SplitAssignment(train=(left.asset_id, right.asset_id))
    )
    reader = _RecordingReader(manifest, _OneImage(image))  # type: ignore[arg-type]
    reader.transform(spec, drivers(), {one.key: one.plan for one in view.files if one.plan})

    keys = [one.key for one in view.files if one.variant == 1]
    pixels = [reader.read(key).read() for key in keys]

    assert len(set(keys)) == 2 and pixels[0] != pixels[1]
    plans = reader.plans(keys)
    assert {plan.objects_digest for plan in plans} == {
        one.plan.objects.digest() for one in view.files if one.plan and one.plan.objects
    }


def test_preview_is_the_export_and_preflight_counts_what_the_export_writes(
    tmp_path: Path,
) -> None:
    fixture = _Pictured(tmp_path)
    release = fixture.releases.publish(
        fixture.ready(), "v1", split=SplitRecipe(train=0.6, val=0.2, test=0.2, seed=3)
    )
    spec = _spec(
        ResizeStep(strategy=ResizeStrategy.FILL, width=48, height=48),
        _safe(min_size=0.4),
        AugmentStep(op=AugmentOp.HFLIP),
        variants=2,
    )
    plugin = ImageWriter()
    assessment = fixture.releases.assess_recipe(release.id, ImageWriter(), spec, drivers=drivers())
    dest = tmp_path / "out"
    result = fixture.releases.export(
        release.id, plugin, dest, allow_lossy=True, recipe=spec, drivers=drivers()
    )

    preprocessing = result.preprocessing
    assert preprocessing is not None and plugin.handed is not None and assessment.counts is not None
    assert (assessment.counts.source_files, assessment.counts.augmented_files) == (
        result.source_file_count,
        result.augmented_file_count,
    )
    assert (
        assessment.counts.augment_dropped_labels,
        assessment.counts.augment_clipped_labels,
    ) == (preprocessing.augment_dropped_annotations, preprocessing.augment_clipped_annotations)
    written = {(row.source_content_hash, row.variant): row for row in preprocessing.mapping}
    plans = {(plan.content_hash, plan.variant): plan for plan in preprocessing.plans}
    handed = {asset.content_hash: asset for asset in plugin.handed.assets}
    recipes = PreprocessingRecipeService(fixture.workspace)
    train = fixture.releases.assignment(release.id).train
    assert train
    for asset_id in train:
        for k in (1, 2):
            preview = recipes.preview(
                fixture.project.id, spec, asset_id, variant=k, drivers=drivers()
            )
            row, plan = written[(preview.content_hash, k)], plans[(preview.content_hash, k)]
            assert preview.plan is not None and preview.plan.objects is not None
            assert row.objects == plan.objects_digest == preview.plan.objects.digest()
            assert sha256(preview.image).hexdigest() == row.exported_sha256
            assert preview.plan.draws == plan.draws
            key = f"{preview.content_hash}-obj{row.objects[:16]}-aug{k}"
            assert [one.geometry for one in preview.annotations] == [
                one.geometry for one in handed[key].annotations
            ]
    report = read_export_report((dest / EXPORT_REPORT_FILENAME).read_bytes())
    assert report.report_version == 4
    assert (
        replay_export_report(report, export_environment(drivers())).outcome is ReplayOutcome.MATCH
    )
    tampered = report.model_copy(
        update={
            "preprocessing": preprocessing.model_copy(
                update={
                    "plans": tuple(
                        one.model_copy(update={"objects": None}) for one in preprocessing.plans
                    )
                }
            )
        }
    )
    assert replay_export_report(tampered, export_environment(drivers())).outcome is (
        ReplayOutcome.MISMATCH
    )
    assert ExportReport.written(result.compatibility, None).report_version == 3
    fixture.close()


class _BoxesOnly(ImageWriter):
    targets = frozenset(
        {
            target.model_copy(
                update={
                    "name": "boxes-only",
                    "supported_geometries": frozenset({GeometryType.BBOX}),
                }
            )
            for target in ImageWriter.targets
        }
    )


class _BoxesBesidePolygons(_Pictured):
    def ready(self) -> UUID:
        self.schemas.create_version(
            self.project.id, [SIGN, LabelClass(name="lane", geometries=(GeometryType.POLYGON,))]
        )
        batch = self.batches.create(self.project.id, "mixed", self.asset_ids)
        self.batches.approve(batch.id)
        (job,) = self.batches.jobs(batch.id)
        self.batches.start(batch.id)
        self.jobs.start(job.id)
        for asset_id in self.asset_ids:
            self.annotations.add(job.id, [_box(asset_id), _lane(asset_id)])
        self.jobs.complete(job.id)
        self.batches.complete(batch.id)
        self.datasets.promote(batch.id)
        return self.dataset_id


def _lane(asset_id: UUID) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class="lane",
        schema_version=1,
        geometry=PolygonGeometry(points=[(40.0, 5.0), (60.0, 5.0), (50.0, 20.0)]),
        provenance="human",
    )


def test_a_preview_for_a_target_reads_the_labels_the_export_to_it_carries(
    tmp_path: Path,
) -> None:
    fixture = _BoxesBesidePolygons(tmp_path)
    release = fixture.releases.publish(
        fixture.ready(), "v1", split=SplitRecipe(train=0.6, val=0.2, test=0.2, seed=3)
    )
    plugin = _BoxesOnly()
    (target,) = plugin.targets
    spec = _spec(_safe(min_size=0.4), variants=2)
    result = fixture.releases.export(
        release.id,
        plugin,
        tmp_path / "out",
        allow_lossy=True,
        target=target,
        recipe=spec,
        drivers=drivers(),
    )

    preprocessing = result.preprocessing
    assert preprocessing is not None and plugin.handed is not None
    written = {(row.source_content_hash, row.variant): row for row in preprocessing.mapping}
    recipes = PreprocessingRecipeService(fixture.workspace)
    train = fixture.releases.assignment(release.id).train
    assert train
    for asset_id in train:
        for k in (1, 2):
            narrowed, everything = (
                recipes.preview(
                    fixture.project.id, spec, asset_id, variant=k, drivers=drivers(), target=one
                )
                for one in (target, None)
            )
            row = written[(narrowed.content_hash, k)]
            assert narrowed.plan is not None and everything.plan is not None
            assert narrowed.plan.objects is not None and everything.plan.objects is not None
            assert row.objects == narrowed.plan.objects.digest()
            assert everything.plan.objects.digest() != row.objects
            assert sha256(narrowed.image).hexdigest() == row.exported_sha256
            assert {one.geometry.type for one in narrowed.annotations} <= {GeometryType.BBOX}
    fixture.close()
