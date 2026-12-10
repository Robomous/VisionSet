"""A recipe at export: what the plugin is handed, what the reader answers, what the report says.

Drivers are doubles here — the kernel takes instances and does geometry, and a
driver that appends a marker to the bytes is enough to prove which step ran
over which variant. Real pixels are ``tests/formats``' business.
"""

from __future__ import annotations

import gc
import json
import os
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from types import FunctionType, ModuleType
from uuid import UUID, uuid4, uuid5

import pytest
from tests.kernel.test_release_service import SIGN, Fixture, _box

from visionset.kernel.domain import (
    OBJECTS_VERSION,
    VARIANT_ID_NAMESPACE,
    Annotation,
    AugmentOp,
    AugmentStep,
    BboxGeometry,
    ClassExportStatus,
    ClassificationGeometry,
    ExportDriver,
    ExportStepOutcome,
    ExportStepSkip,
    ExportTarget,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAsset,
    PolylineGeometry,
    PreprocessingHints,
    RecipeSpec,
    Release,
    ReplayOutcome,
    ResizeStep,
    ResizeStrategy,
    SplitRecipe,
    Step,
    StepDraw,
    StepSkipReason,
    TargetFamily,
    Task,
    assign_split,
    read_export_report,
    recipe_hash,
    replay_export_report,
    transform_manifest,
    variant_content_hash,
    variant_seed,
)
from visionset.kernel.errors import (
    AugmentationRequiresSplit,
    LossyExportNotConsented,
    PreprocessingDriverNotFound,
    PreprocessingStepUnsupportedGeometry,
)
from visionset.kernel.ports import ContentReader
from visionset.kernel.services import EXPORT_REPORT_FILENAME, export_environment
from visionset.kernel.services.release_service import _RecordingReader

SPLIT = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=7)
RESIZE = ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=640, height=640)
LETTERBOX = RecipeSpec(target="yolo11", steps=(RESIZE,))
AUGMENTED = RecipeSpec(
    target=None,
    steps=(RESIZE, AugmentStep(op=AugmentOp.HFLIP), AugmentStep(op=AugmentOp.ROT90)),
    variants_per_asset=2,
)


class MarkingDriver:
    """Appends ``|<kind>:<variant>`` to the bytes, so the export shows what ran."""

    step_kinds = frozenset({"resize", "augment"})

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def apply(self, step: Step, image: bytes, *, seed: bytes, variant: int) -> bytes:
        self.calls.append((step.kind, variant))
        return image + f"|{step.kind}:{variant}".encode()


def drivers_of(driver: MarkingDriver) -> dict[str, MarkingDriver]:
    return {"resize": driver, "augment": driver}


class ImageWriter:
    """Writes every manifest asset's bytes under its content key, and a label per asset."""

    format_name = "image-writer"
    lossy = False
    supported_geometries = frozenset(GeometryType)
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})
    targets = frozenset(
        {
            ExportTarget(
                name="image-writer",
                label="image-writer",
                family=TargetFamily.OTHER,
                tasks=frozenset(),
                supported_geometries=frozenset(GeometryType),
                hints=PreprocessingHints(
                    recommended_size=None,
                    recommended_strategy=None,
                    trainer_resizes=True,
                    augmentation_common=False,
                ),
            )
        }
    )

    def __init__(self) -> None:
        self.handed: Manifest | None = None

    def export(
        self, release: Release, manifest: Manifest, dest: Path, *, content: ContentReader
    ) -> None:
        self.handed = manifest
        (dest / "images").mkdir()
        (dest / "labels").mkdir()
        for asset in manifest.assets:
            with content(asset.content_hash) as stream:
                (dest / "images" / f"{asset.content_hash}.bin").write_bytes(stream.read())
            (dest / "labels" / f"{asset.content_hash}.txt").write_text(
                "\n".join(str(annotation.id) for annotation in asset.annotations)
            )


class RenamingWriter(ImageWriter):
    """Names its images by position, so the report has to find them by digest."""

    format_name = "renaming-writer"

    def export(
        self, release: Release, manifest: Manifest, dest: Path, *, content: ContentReader
    ) -> None:
        self.handed = manifest
        (dest / "images").mkdir()
        for index, asset in enumerate(manifest.assets):
            with content(asset.content_hash) as stream:
                (dest / "images" / f"{index:04d}.bin").write_bytes(stream.read())


def _report(dest: Path) -> dict:
    return json.loads((dest / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))


def _published(fixture: Fixture, *, split: SplitRecipe | None):
    return fixture.releases.publish(fixture.ready(), "v1", split=split)


def test_without_a_recipe_nothing_about_the_export_moves(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)
    dest = tmp_path / "out"
    plugin = ImageWriter()

    result = fixture.releases.export(release.id, plugin, dest)

    manifest = fixture.releases.manifest(release.id)
    assert plugin.handed == manifest
    assert result.preprocessing is None
    assert (result.source_file_count, result.augmented_file_count) == (5, 0)
    assert (result.source_annotation_count, result.augmented_annotation_count) == (5, 0)
    assert _report(dest)["preprocessing"] is None
    fixture.close()


def test_a_resize_recipe_transforms_every_base_image_under_its_own_name(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)
    dest = tmp_path / "out"
    plugin, driver = ImageWriter(), MarkingDriver()

    result = fixture.releases.export(
        release.id, plugin, dest, recipe=LETTERBOX, recipe_name="lb", drivers=drivers_of(driver)
    )

    manifest = fixture.releases.manifest(release.id)
    assert plugin.handed is not None
    assert [a.content_hash for a in plugin.handed.assets] == [
        a.content_hash for a in manifest.assets
    ]
    assert {(a.width, a.height) for a in plugin.handed.assets} == {(640, 640)}
    for asset in manifest.assets:
        written = (dest / "images" / f"{asset.content_hash}.bin").read_bytes()
        assert written == fixture.blob_path(asset.content_hash).read_bytes() + b"|resize:0"
    assert driver.calls == [("resize", 0)] * 5
    assert result.preprocessing is not None
    assert result.preprocessing.recipe_name == "lb"
    assert result.preprocessing.spec == LETTERBOX
    assert result.preprocessing.recipe_hash == recipe_hash(LETTERBOX)
    assert result.preprocessing.pillow_version
    assert [(row.file, row.variant) for row in result.preprocessing.mapping] == sorted(
        (f"images/{asset.content_hash}.bin", 0) for asset in manifest.assets
    )
    assert (result.source_file_count, result.augmented_file_count) == (5, 0)
    assert result.file_count == 10
    fixture.close()


def test_augmentation_writes_variants_for_the_train_fold_under_aug_keys(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)
    dest = tmp_path / "out"
    plugin, driver = ImageWriter(), MarkingDriver()

    result = fixture.releases.export(
        release.id, plugin, dest, recipe=AUGMENTED, drivers=drivers_of(driver)
    )

    manifest = fixture.releases.manifest(release.id)
    folds = fixture.releases.assignment(release.id)
    assert plugin.handed is not None
    train = {asset.content_hash for asset in manifest.assets if asset.asset_id in folds.train}
    expected_keys = sorted(
        [asset.content_hash for asset in manifest.assets]
        + [f"{content_hash}-aug{k}" for content_hash in train for k in (1, 2)]
    )
    assert sorted(a.content_hash for a in plugin.handed.assets) == expected_keys
    # A variant keeps its source's asset id and gets derived annotation ids.
    by_key = {a.content_hash: a for a in plugin.handed.assets}
    source = next(a for a in manifest.assets if a.content_hash in train)
    variant = by_key[f"{source.content_hash}-aug1"]
    assert variant.asset_id == source.asset_id
    assert [a.id for a in variant.annotations] == [
        uuid5(VARIANT_ID_NAMESPACE, f"{a.id}-aug1") for a in source.annotations
    ]
    # The variant's bytes went through the resize and both augmentations.
    written = (dest / "images" / f"{source.content_hash}-aug1.bin").read_bytes()
    assert written == (
        fixture.blob_path(source.content_hash).read_bytes() + b"|resize:1|augment:1|augment:1"
    )
    assert (result.source_file_count, result.augmented_file_count) == (5, 2 * len(train))
    assert result.source_annotation_count == 5
    assert result.augmented_annotation_count == 2 * len(train)
    assert result.file_count == result.source_file_count + result.augmented_file_count + len(
        expected_keys
    )
    assert result.preprocessing is not None
    assert {row.variant for row in result.preprocessing.mapping} == {0, 1, 2}
    report = _report(dest)
    assert report["preprocessing"]["recipe_hash"] == recipe_hash(AUGMENTED)
    assert len(report["preprocessing"]["mapping"]) == len(expected_keys)
    fixture.close()


def test_augmentation_against_a_release_without_a_split_is_refused_at_every_stage(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)
    dest = tmp_path / "out"
    plugin, driver = ImageWriter(), MarkingDriver()

    with pytest.raises(AugmentationRequiresSplit):
        fixture.releases.check_export(release.id, plugin, recipe=AUGMENTED)
    with pytest.raises(AugmentationRequiresSplit):
        fixture.releases.require_export_consent(
            release.id, plugin, allow_lossy=False, recipe=AUGMENTED
        )
    with pytest.raises(AugmentationRequiresSplit):
        fixture.releases.export(
            release.id, plugin, dest, recipe=AUGMENTED, drivers=drivers_of(driver)
        )
    assert not dest.exists()
    assert driver.calls == []
    fixture.close()


def test_consent_is_asked_before_any_step_runs(tmp_path: Path) -> None:
    class Lossy(ImageWriter):
        format_name = "lossy-writer"
        lossy = True

    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)
    driver = MarkingDriver()

    with pytest.raises(LossyExportNotConsented):
        fixture.releases.export(
            release.id, Lossy(), tmp_path / "out", recipe=LETTERBOX, drivers=drivers_of(driver)
        )
    assert driver.calls == []
    fixture.close()


def test_a_missing_driver_is_refused_by_kind(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)

    with pytest.raises(PreprocessingDriverNotFound) as caught:
        fixture.releases.export(
            release.id, ImageWriter(), tmp_path / "out", recipe=LETTERBOX, drivers={}
        )
    assert "'resize'" in str(caught.value)
    fixture.close()


def _polyline(asset_id: UUID) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class="lane",
        schema_version=1,
        geometry=PolylineGeometry(points=[(0.0, 0.0), (10.0, 20.0)]),
        provenance="human",
    )


BOXES_ONLY_TARGET = ExportTarget(
    name="boxes-only",
    label="Boxes only",
    family=TargetFamily.OTHER,
    tasks=frozenset({Task.DETECT}),
    supported_geometries=frozenset({GeometryType.BBOX}),
    hints=PreprocessingHints(
        recommended_size=None,
        recommended_strategy=None,
        trainer_resizes=True,
        augmentation_common=False,
    ),
)


def test_a_geometry_the_target_drops_never_reaches_a_step_that_refuses_it(
    tmp_path: Path,
) -> None:
    """Narrowing runs before the transform: a dropped polyline cannot make rot90 refuse."""
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(
        fixture.project.id, [SIGN, LabelClass(name="lane", geometries=(GeometryType.POLYLINE,))]
    )
    batch = fixture.batches.create(fixture.project.id, "mixed", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for asset_id in fixture.asset_ids:
        fixture.annotations.add(job.id, [_box(asset_id), _polyline(asset_id)])
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    release = fixture.releases.publish(fixture.dataset_id, "v1", split=SPLIT)
    rot90 = RecipeSpec(target=None, steps=(AugmentStep(op=AugmentOp.ROT90),), variants_per_asset=1)
    plugin = ImageWriter()

    with pytest.raises(PreprocessingStepUnsupportedGeometry) as caught:
        fixture.releases.check_export(release.id, plugin, recipe=rot90)
    assert (caught.value.step, caught.value.geometry) == ("rot90", "polyline")

    fixture.releases.check_export(release.id, plugin, target=BOXES_ONLY_TARGET, recipe=rot90)
    result = fixture.releases.export(
        release.id,
        plugin,
        tmp_path / "out",
        allow_lossy=True,
        target=BOXES_ONLY_TARGET,
        recipe=rot90,
        drivers=drivers_of(MarkingDriver()),
    )
    assert plugin.handed is not None
    assert {a.geometry.type for asset in plugin.handed.assets for a in asset.annotations} == {
        "bbox"
    }
    assert result.augmented_file_count == len(fixture.releases.assignment(release.id).train)
    fixture.close()


def test_the_check_report_is_the_same_document_with_or_without_a_recipe(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)
    plugin = ImageWriter()
    assert fixture.releases.check_export(release.id, plugin) == fixture.releases.check_export(
        release.id, plugin, recipe=AUGMENTED
    )
    fixture.close()


def test_a_plugin_naming_files_its_own_way_is_traced_by_digest(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)
    dest = tmp_path / "out"

    result = fixture.releases.export(
        release.id, RenamingWriter(), dest, recipe=AUGMENTED, drivers=drivers_of(MarkingDriver())
    )

    assert result.preprocessing is not None
    mapping = result.preprocessing.mapping
    assert len(mapping) == result.source_file_count + result.augmented_file_count
    for row in mapping:
        assert row.file.startswith("images/")
        assert (dest / row.file).is_file()
    assert len({row.file for row in mapping}) == len(mapping)
    fixture.close()


# --- a cropping resize: drops behind consent, counted in both reports ---------

#: 640×480 assets onto 480×480 at scale 1: 80 pixels off each side, so every
#: fixture box (x 1..31) lands wholly off the canvas.
FILL_AWAY = RecipeSpec(
    target=None, steps=(ResizeStep(strategy=ResizeStrategy.FILL, width=480, height=480),)
)
#: 10 pixels off each side: every box keeps 21 of its 30 pixels of width.
CROP_DOWN = RecipeSpec(
    target=None,
    steps=(ResizeStep(strategy=ResizeStrategy.CENTER_CROP, width=620, height=480),),
)


def _rows(report: dict) -> list[tuple[str, int, str | None]]:
    return [
        (one["status"], one["annotations"], one["cropped_by"])
        for one in report["classes"]
        if one["label_class"] == "sign"
    ]


class LossyWriter(ImageWriter):
    format_name = "lossy-writer"
    lossy = True


SCENE = LabelClass(name="scene", geometries=(GeometryType.CLASSIFICATION_TAG,))
CENTRED = BboxGeometry(x=300.0, y=200.0, width=40.0, height=40.0)


def _annotation(asset_id: UUID, label_class: str, geometry) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=geometry,
        provenance="human",
    )


def _released(fixture: Fixture, classes: list[LabelClass], labels) -> Release:
    """A release whose every asset carries ``labels(asset_id)``."""
    fixture.schemas.create_version(fixture.project.id, classes)
    batch = fixture.batches.create(fixture.project.id, "labelled", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for asset_id in fixture.asset_ids:
        fixture.annotations.add(job.id, labels(asset_id))
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    return fixture.releases.publish(fixture.dataset_id, "v1")


def test_a_crop_that_drops_labels_is_refused_before_anything_is_written(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)
    dest = tmp_path / "out"
    plugin, driver = ImageWriter(), MarkingDriver()

    with pytest.raises(LossyExportNotConsented) as caught:
        fixture.releases.require_export_consent(
            release.id, plugin, allow_lossy=False, recipe=FILL_AWAY
        )
    assert caught.value.compatibility.excluded_annotations == 5
    assert "after a fill resize" in str(caught.value)
    with pytest.raises(LossyExportNotConsented):
        fixture.releases.export(
            release.id, plugin, dest, recipe=FILL_AWAY, drivers=drivers_of(driver)
        )
    assert not dest.exists()
    assert driver.calls == []
    assert plugin.handed is None
    fixture.close()


@pytest.mark.parametrize(("recipe", "excluded", "degraded"), [(FILL_AWAY, 5, 0), (CROP_DOWN, 0, 5)])
def test_a_lossy_format_is_refused_with_the_crop_loss_in_its_report(
    tmp_path: Path, recipe: RecipeSpec, excluded: int, degraded: int
) -> None:
    """The report consent is asked over is the report the export writes."""
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)
    dest = tmp_path / "out"

    with pytest.raises(LossyExportNotConsented) as caught:
        fixture.releases.require_export_consent(
            release.id, LossyWriter(), allow_lossy=False, recipe=recipe
        )
    refused = caught.value.compatibility
    checked = fixture.releases.check_export(release.id, LossyWriter(), recipe=recipe)
    result = fixture.releases.export(
        release.id,
        LossyWriter(),
        dest,
        allow_lossy=True,
        recipe=recipe,
        drivers=drivers_of(MarkingDriver()),
    )

    assert (refused.excluded_annotations, refused.degraded_annotations) == (excluded, degraded)
    assert not refused.compatible
    assert refused == checked == result.compatibility
    assert _report(dest)["excluded_annotations"] == excluded
    fixture.close()


def test_a_format_loss_and_a_crop_loss_are_refused_in_one_report(tmp_path: Path) -> None:
    class BoxesOnly(ImageWriter):
        format_name = "boxes-only-writer"
        supported_geometries = frozenset({GeometryType.BBOX})

    fixture = Fixture(tmp_path)
    release = _released(
        fixture,
        [SIGN, SCENE],
        lambda asset_id: [_box(asset_id), _annotation(asset_id, "scene", ClassificationGeometry())],
    )

    with pytest.raises(LossyExportNotConsented) as caught:
        fixture.releases.require_export_consent(
            release.id, BoxesOnly(), allow_lossy=False, recipe=CROP_DOWN
        )

    refused = caught.value.compatibility
    assert (refused.excluded_annotations, refused.degraded_annotations) == (5, 5)
    assert refused == fixture.releases.check_export(release.id, BoxesOnly(), recipe=CROP_DOWN)
    fixture.close()


@pytest.mark.parametrize("allow_lossy", [False, True])
def test_a_recipe_refusal_answers_before_an_unconsented_format_loss(
    tmp_path: Path, allow_lossy: bool
) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)

    with pytest.raises(AugmentationRequiresSplit):
        fixture.releases.require_export_consent(
            release.id, LossyWriter(), allow_lossy=allow_lossy, recipe=AUGMENTED
        )
    fixture.close()


def test_a_crop_that_drops_every_label_of_a_class_reports_it_dropped(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)
    dest = tmp_path / "out"
    plugin = ImageWriter()

    checked = fixture.releases.check_export(release.id, plugin, recipe=FILL_AWAY)
    result = fixture.releases.export(
        release.id,
        plugin,
        dest,
        allow_lossy=True,
        recipe=FILL_AWAY,
        drivers=drivers_of(MarkingDriver()),
    )

    assert not checked.compatible
    assert (checked.excluded_annotations, checked.excluded_assets) == (5, 5)
    assert checked.degraded_annotations == 0
    assert result.compatibility == checked
    report = _report(dest)
    assert report["excluded_annotations"] == 5
    assert _rows(report) == [("dropped", 5, "fill")]
    (row,) = [one for one in report["classes"] if one["label_class"] == "sign"]
    assert row["reason"] == "the fill resize cuts these 5 off the canvas"
    assert (
        report["preprocessing"]["dropped_annotations"],
        report["preprocessing"]["clipped_annotations"],
    ) == (5, 0)
    assert plugin.handed is not None
    assert all(asset.annotations == () for asset in plugin.handed.assets)
    assert result.source_annotation_count == 0
    fixture.close()


def test_a_crop_that_cuts_labels_down_reports_them_degraded(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)
    dest = tmp_path / "out"

    with pytest.raises(LossyExportNotConsented) as caught:
        fixture.releases.require_export_consent(
            release.id, ImageWriter(), allow_lossy=False, recipe=CROP_DOWN
        )
    assert caught.value.compatibility.degraded_annotations == 5
    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        dest,
        allow_lossy=True,
        recipe=CROP_DOWN,
        drivers=drivers_of(MarkingDriver()),
    )

    assert (result.compatibility.degraded_annotations, result.compatibility.degraded_assets) == (
        5,
        5,
    )
    assert result.compatibility.excluded_annotations == 0
    report = _report(dest)
    assert _rows(report) == [("degraded", 5, "center_crop")]
    assert (
        report["preprocessing"]["dropped_annotations"],
        report["preprocessing"]["clipped_annotations"],
    ) == (0, 5)
    assert result.source_annotation_count == 5
    fixture.close()


def test_a_class_the_crop_partly_drops_splits_into_a_row_per_outcome(tmp_path: Path) -> None:
    """Summed by status, the rows say what the totals say: 5 kept, 5 cut away."""
    fixture = Fixture(tmp_path)
    release = _released(
        fixture, [SIGN], lambda asset_id: [_box(asset_id), _annotation(asset_id, "sign", CENTRED)]
    )

    report = fixture.releases.check_export(release.id, ImageWriter(), recipe=FILL_AWAY)

    assert [
        (row.status, row.annotations, row.assets, row.cropped_by) for row in report.classes
    ] == [
        (ClassExportStatus.SUPPORTED, 5, 5, None),
        (ClassExportStatus.DROPPED, 5, 5, ResizeStrategy.FILL),
    ]
    assert [(row.label_class, row.annotations) for row in report.excluded] == [("sign", 5)]
    assert (report.excluded_annotations, report.degraded_annotations) == (5, 0)
    fixture.close()


def test_a_solitary_geometry_is_carried_when_the_crop_takes_its_company(tmp_path: Path) -> None:
    """Every box cut away leaves the plugin tags alone, which it then writes."""

    class TagsWhenAlone(ImageWriter):
        format_name = "tags-when-alone"
        solitary_geometries = frozenset({GeometryType.CLASSIFICATION_TAG})

    fixture = Fixture(tmp_path)
    release = _released(
        fixture,
        [SIGN, SCENE],
        lambda asset_id: [_box(asset_id), _annotation(asset_id, "scene", ClassificationGeometry())],
    )

    def scene(report) -> list[ClassExportStatus]:
        return [row.status for row in report.classes if row.label_class == "scene"]

    assert scene(fixture.releases.check_export(release.id, TagsWhenAlone())) == [
        ClassExportStatus.DROPPED
    ]
    assert scene(fixture.releases.check_export(release.id, TagsWhenAlone(), recipe=FILL_AWAY)) == [
        ClassExportStatus.SUPPORTED
    ]
    fixture.close()


def test_a_polyline_is_refused_by_a_crop_and_carried_by_a_letterbox(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(
        fixture.project.id, [SIGN, LabelClass(name="lane", geometries=(GeometryType.POLYLINE,))]
    )
    batch = fixture.batches.create(fixture.project.id, "lanes", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for asset_id in fixture.asset_ids:
        fixture.annotations.add(job.id, [_polyline(asset_id)])
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    release = fixture.releases.publish(fixture.dataset_id, "v1")

    with pytest.raises(PreprocessingStepUnsupportedGeometry) as caught:
        fixture.releases.check_export(release.id, ImageWriter(), recipe=CROP_DOWN)
    assert (caught.value.step, caught.value.geometry) == ("resize", "polyline")
    assert fixture.releases.check_export(release.id, ImageWriter(), recipe=LETTERBOX).compatible
    fixture.close()


#: The corner box of every asset: any turn about the centre carries the corner
#: of the canvas off it, so every variant cuts this box down or away.
CORNER = BboxGeometry(x=0.0, y=0.0, width=60.0, height=40.0)
ROTATE = RecipeSpec(
    target=None,
    steps=(AugmentStep(op=AugmentOp.ROTATE, params={"max_degrees": 30.0}),),
    variants_per_asset=2,
)


def _cornered(fixture: Fixture) -> Release:
    fixture.schemas.create_version(fixture.project.id, [SIGN])
    batch = fixture.batches.create(fixture.project.id, "corners", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for asset_id in fixture.asset_ids:
        fixture.annotations.add(
            job.id, [_annotation(asset_id, "sign", CORNER), _annotation(asset_id, "sign", CENTRED)]
        )
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    return fixture.releases.publish(fixture.dataset_id, "v1", split=SPLIT)


def test_a_rotate_asks_consent_for_what_it_cuts_and_reports_the_variant_copies(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = _cornered(fixture)
    dest = tmp_path / "out"

    with pytest.raises(LossyExportNotConsented, match="with its rotate augmentation") as caught:
        fixture.releases.require_export_consent(
            release.id, ImageWriter(), allow_lossy=False, recipe=ROTATE
        )
    checked = fixture.releases.check_export(release.id, ImageWriter(), recipe=ROTATE)
    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        dest,
        allow_lossy=True,
        recipe=ROTATE,
        drivers=drivers_of(MarkingDriver()),
    )

    assert caught.value.compatibility == checked == result.compatibility
    assert not checked.compatible
    report = _report(dest)
    rows = [
        (one["status"], one["annotations"], one["cropped_by"], one["augmented_by"])
        for one in report["classes"]
        if one["label_class"] == "sign"
    ]
    base, *cut = rows
    assert base == ("supported", 10, None, None)
    assert cut and all(row[3] == "rotate" and row[2] is None for row in cut)
    dropped = sum(row[1] for row in cut if row[0] == "dropped")
    clipped = sum(row[1] for row in cut if row[0] == "degraded")
    preprocessing = report["preprocessing"]
    assert (
        preprocessing["augment_dropped_annotations"],
        preprocessing["augment_clipped_annotations"],
    ) == (dropped, clipped)
    assert (preprocessing["dropped_annotations"], preprocessing["clipped_annotations"]) == (0, 0)
    manifest = fixture.releases.manifest(release.id)
    train = len(assign_split(SPLIT, manifest.assets).train)
    assert dropped + clipped == 2 * train
    assert (report["excluded_annotations"], report["degraded_annotations"]) == (dropped, clipped)
    fixture.close()


def test_a_lossless_spatial_recipe_needs_no_consent(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _cornered(fixture)
    vflip = RecipeSpec(target=None, steps=(AugmentStep(op=AugmentOp.VFLIP),), variants_per_asset=2)

    report = fixture.releases.check_export(release.id, ImageWriter(), recipe=vflip)

    assert report.compatible
    assert all(one.augmented_by is None for one in report.classes)
    fixture.close()


class PolygonWriter(ImageWriter):
    """Writes no box: every label of the cornered release is the format's to drop."""

    format_name = "polygon-writer"
    supported_geometries = frozenset({GeometryType.POLYGON})


def test_a_turn_adds_no_loss_for_a_label_the_format_never_writes(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _cornered(fixture)

    plain = fixture.releases.check_export(release.id, PolygonWriter())
    rotated = fixture.releases.check_export(release.id, PolygonWriter(), recipe=ROTATE)

    assert (plain.excluded_annotations, plain.degraded_annotations) == (10, 0)
    assert (rotated.excluded_annotations, rotated.degraded_annotations) == (10, 0)
    assert all(one.augmented_by is None for one in rotated.classes)
    fixture.close()


# --- the report's record of the run: plans, sources, drivers, steps -----------


class DrawingDriver:
    """Takes ``draw`` and logs every one it was handed, keyed by the seed it came with."""

    step_kinds = frozenset({"resize", "augment"})
    version = "9.9"

    def __init__(self) -> None:
        self.draws: dict[tuple[bytes, int], list[StepDraw]] = {}

    def apply(
        self,
        step: Step,
        image: bytes,
        *,
        seed: bytes,
        variant: int,
        draw: StepDraw | None = None,
    ) -> bytes:
        if draw is not None:
            self.draws.setdefault((seed, variant), []).append(draw)
        return image + f"|{step.kind}:{variant}".encode()


SPATIAL = RecipeSpec(
    target=None,
    steps=(
        RESIZE,
        AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST, amount=0.4),
        AugmentStep(op=AugmentOp.ROT90),
    ),
    variants_per_asset=3,
)


def test_the_report_records_exactly_the_plans_the_transform_used(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)
    driver = DrawingDriver()

    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        tmp_path / "out",
        recipe=SPATIAL,
        drivers={"resize": driver, "augment": driver},
    )

    manifest = fixture.releases.manifest(release.id)
    view = transform_manifest(manifest, SPATIAL, fixture.releases.assignment(release.id))
    preprocessing = result.preprocessing
    assert preprocessing is not None
    assert [(plan.content_hash, plan.variant) for plan in preprocessing.plans] == sorted(
        (file.content_hash, file.variant) for file in view.files if file.variant > 0
    )
    assert preprocessing.plans
    for plan in preprocessing.plans:
        seed = variant_seed(recipe_hash(SPATIAL), plan.content_hash, plan.variant)
        assert driver.draws[(seed, plan.variant)] == list(plan.draws)
    assert len(driver.draws) == len(preprocessing.plans)
    fixture.close()


def test_the_report_names_the_sources_drivers_and_steps_of_the_run(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)
    driver = DrawingDriver()

    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        tmp_path / "out",
        recipe=SPATIAL,
        drivers={"resize": driver, "augment": driver},
    )

    manifest = fixture.releases.manifest(release.id)
    preprocessing = result.preprocessing
    assert preprocessing is not None
    assert [(one.content_hash, one.asset_ids) for one in preprocessing.sources] == sorted(
        (asset.content_hash, (asset.asset_id,)) for asset in manifest.assets
    )
    name = f"{DrawingDriver.__module__}.{DrawingDriver.__qualname__}"
    assert preprocessing.drivers == (
        ExportDriver(step_kind="augment", name=name, version="9.9"),
        ExportDriver(step_kind="resize", name=name, version="9.9"),
    )
    bases, variants = result.source_file_count, result.augmented_file_count
    assert variants > 0
    skipped = (ExportStepSkip(reason=StepSkipReason.BASE_IMAGE, images=bases),)
    assert preprocessing.steps == (
        ExportStepOutcome(index=0, kind="resize", name="resize", applied=bases + variants),
        ExportStepOutcome(
            index=1,
            kind="augment",
            name="brightness_contrast",
            version=1,
            applied=variants,
            skipped=skipped,
        ),
        ExportStepOutcome(
            index=2, kind="augment", name="rot90", version=1, applied=variants, skipped=skipped
        ),
    )
    fixture.close()


def test_the_report_on_disk_reads_back_into_the_result(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)
    dest = tmp_path / "out"

    result = fixture.releases.export(
        release.id, ImageWriter(), dest, recipe=SPATIAL, drivers=drivers_of(MarkingDriver())
    )

    report = read_export_report((dest / EXPORT_REPORT_FILENAME).read_bytes())
    # No plan of SPATIAL reads labels, so the export writes the version it always did.
    assert report.report_version == 3 == OBJECTS_VERSION - 1
    assert report.compatibility == result.compatibility
    assert report.preprocessing == result.preprocessing
    fixture.close()


def test_an_export_replays_as_a_match_only_in_its_own_environment(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)
    dest = tmp_path / "out"
    drivers = drivers_of(MarkingDriver())

    fixture.releases.export(release.id, ImageWriter(), dest, recipe=SPATIAL, drivers=drivers)

    report = read_export_report((dest / EXPORT_REPORT_FILENAME).read_bytes())
    here = export_environment(drivers)
    replayed = replay_export_report(report, here)
    assert replayed.outcome is ReplayOutcome.MATCH
    assert replayed.plans_checked == len(report.preprocessing.plans) > 0
    elsewhere = replay_export_report(report, here.model_copy(update={"pillow_version": "0.0.1"}))
    assert elsewhere.outcome is ReplayOutcome.ENVIRONMENT_DIFFERS
    fixture.close()


def test_exporting_twice_writes_the_same_report(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)
    first, second = tmp_path / "one", tmp_path / "two"

    for dest in (first, second):
        fixture.releases.export(
            release.id, ImageWriter(), dest, recipe=SPATIAL, drivers=drivers_of(DrawingDriver())
        )

    assert (first / EXPORT_REPORT_FILENAME).read_bytes() == (
        second / EXPORT_REPORT_FILENAME
    ).read_bytes()
    fixture.close()


def test_a_resize_only_recipe_records_no_plans(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)

    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        tmp_path / "out",
        recipe=LETTERBOX,
        drivers=drivers_of(MarkingDriver()),
    )

    assert result.preprocessing is not None
    assert result.preprocessing.plans == ()
    assert result.preprocessing.steps == (
        ExportStepOutcome(index=0, kind="resize", name="resize", applied=5),
    )
    assert [one.step_kind for one in result.preprocessing.drivers] == ["resize"]
    fixture.close()


class SkippingWriter(ImageWriter):
    """Writes every asset but the first and its variants, so one source is never read."""

    format_name = "skipping-writer"

    def export(
        self, release: Release, manifest: Manifest, dest: Path, *, content: ContentReader
    ) -> None:
        first = manifest.assets[0].content_hash
        kept = tuple(one for one in manifest.assets if not one.content_hash.startswith(first))
        super().export(release, manifest.model_copy(update={"assets": kept}), dest, content=content)


def test_the_report_names_only_the_sources_the_export_read(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)

    result = fixture.releases.export(
        release.id,
        SkippingWriter(),
        tmp_path / "out",
        recipe=SPATIAL,
        drivers=drivers_of(MarkingDriver()),
    )

    manifest = fixture.releases.manifest(release.id)
    skipped = manifest.assets[0].content_hash
    assert result.preprocessing is not None
    assert [one.content_hash for one in result.preprocessing.sources] == sorted(
        asset.content_hash for asset in manifest.assets if asset.content_hash != skipped
    )
    assert all(plan.content_hash != skipped for plan in result.preprocessing.plans)
    fixture.close()


_EXPORT_IN_A_FRESH_PROCESS = """
import sys
from pathlib import Path
from uuid import UUID
from tests.kernel.test_export_seam import SPATIAL, DrawingDriver, ImageWriter
from visionset.kernel.services import ReleaseService, WorkspaceService

workspace = WorkspaceService.open(sys.argv[1])
driver = DrawingDriver()
ReleaseService(workspace).export(
    UUID(sys.argv[2]),
    ImageWriter(),
    Path(sys.argv[3]),
    recipe=SPATIAL,
    drivers={"resize": driver, "augment": driver},
)
workspace.close()
"""


def test_exports_in_processes_with_different_hash_seeds_write_the_same_report(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=SPLIT)
    root = fixture.root
    fixture.close()
    repo = Path(__file__).resolve().parents[2]

    reports = []
    for seed in ("1", "2"):
        dest = tmp_path / f"out-{seed}"
        subprocess.run(
            [
                sys.executable,
                "-c",
                _EXPORT_IN_A_FRESH_PROCESS,
                str(root),
                str(release.id),
                str(dest),
            ],
            check=True,
            cwd=repo,
            env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(repo)},
        )
        reports.append((dest / EXPORT_REPORT_FILENAME).read_bytes())

    assert reports[0] == reports[1]
    assert read_export_report(reports[0]).preprocessing is not None


# --- the recording reader itself ---------------------------------------------


class _Blobs:
    def __init__(self, size: int) -> None:
        self._size = size

    def get(self, content_hash: str) -> BytesIO:
        return BytesIO(content_hash.encode()[:1] * self._size)


class _Inflating:
    """Returns a large image for every step, as a real resize to 4K would."""

    step_kinds = frozenset({"resize", "augment"})

    def apply(
        self,
        step: Step,
        image: bytes,
        *,
        seed: bytes,
        variant: int,
        draw: StepDraw | None = None,
    ) -> bytes:
        return seed[:1] * 200_000


def _manifest(*assets: tuple[str, UUID]) -> Manifest:
    # Constructed rather than validated: a validated manifest sorts its assets,
    # and the reader must not lean on the order it is handed.
    return Manifest.model_construct(
        schema_version=1,
        classes=(),
        assets=tuple(
            ManifestAsset(asset_id=asset_id, content_hash=content_hash, uri=f"/data/{index}.png")
            for index, (content_hash, asset_id) in enumerate(assets)
        ),
    )


def _bytes_reachable(root: object) -> int:
    seen: set[int] = set()
    stack = [root]
    largest = 0
    while stack:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, bytes | bytearray):
            largest = max(largest, len(item))
            continue
        if isinstance(item, type | ModuleType | FunctionType):
            continue
        stack.extend(gc.get_referents(item))
    return largest


def test_the_reader_keeps_no_image_bytes_once_a_read_is_handed_over() -> None:
    hashes = [f"{index:064x}" for index in range(4)]
    reader = _RecordingReader(_manifest(*((one, uuid4()) for one in hashes)), _Blobs(50_000))
    reader.transform(AUGMENTED, {"resize": _Inflating(), "augment": _Inflating()})

    for content_hash in hashes:
        for variant in range(AUGMENTED.variants_per_asset + 1):
            reader.read(variant_content_hash(content_hash, variant)).close()

    assert _bytes_reachable(reader._produced) < 1_000
    assert _bytes_reachable(reader._applied_by) < 1_000


def test_plans_are_ordered_numerically_by_variant() -> None:
    content_hash = "ab" * 32
    # The grammar caps variants at 8; ten are built past it to reach a two-digit key.
    spec = RecipeSpec.model_construct(
        target=None, steps=(AugmentStep(op=AugmentOp.HFLIP),), variants_per_asset=10
    )
    reader = _RecordingReader(_manifest((content_hash, uuid4())), _Blobs(8))
    reader.transform(spec, {"augment": MarkingDriver()})
    keys = [variant_content_hash(content_hash, variant) for variant in (10, 2, 1, 9, 3)]
    for key in keys:
        reader.read(key).close()

    assert [plan.variant for plan in reader.plans(keys)] == [1, 2, 3, 9, 10]


def test_assets_sharing_bytes_are_named_together_in_id_order() -> None:
    content_hash = "cd" * 32
    low, high = UUID(int=1), UUID(int=2)
    reader = _RecordingReader(_manifest((content_hash, high), (content_hash, low)), _Blobs(8))
    reader.transform(LETTERBOX, {"resize": MarkingDriver()})
    reader.read(content_hash).close()

    (source,) = reader.sources([content_hash])
    assert source.asset_ids == (low, high)


class _BrokenVersion(MarkingDriver):
    @property
    def version(self) -> str:
        raise RuntimeError("a third-party property that raises")


def test_a_driver_whose_version_raises_is_recorded_without_one(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = _published(fixture, split=None)

    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        tmp_path / "out",
        recipe=LETTERBOX,
        drivers=drivers_of(_BrokenVersion()),
    )

    assert result.preprocessing is not None
    (driver,) = result.preprocessing.drivers
    assert (driver.step_kind, driver.version) == ("resize", None)
    assert driver.name.endswith("._BrokenVersion")
    fixture.close()


#: The whole canvas: every hole lands on it and none can hide half of it, so each
#: variant copy is hidden in part and kept; the centred box may be hidden past keeping.
WHOLE = BboxGeometry(x=0.0, y=0.0, width=640.0, height=480.0)
DROPOUT = RecipeSpec(
    target=None,
    steps=(AugmentStep(op=AugmentOp.COARSE_DROPOUT, params={"max_size": 0.5}),),
    variants_per_asset=2,
)


def test_coarse_dropout_counts_the_same_hidden_copies_before_and_after_writing(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN])
    batch = fixture.batches.create(fixture.project.id, "hidden", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for asset_id in fixture.asset_ids:
        fixture.annotations.add(
            job.id, [_annotation(asset_id, "sign", WHOLE), _annotation(asset_id, "sign", CENTRED)]
        )
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    release = fixture.releases.publish(fixture.dataset_id, "v1", split=SPLIT)
    dest = tmp_path / "out"

    with pytest.raises(LossyExportNotConsented, match="coarse_dropout augmentation") as caught:
        fixture.releases.require_export_consent(
            release.id, ImageWriter(), allow_lossy=False, recipe=DROPOUT
        )
    checked = fixture.releases.check_export(release.id, ImageWriter(), recipe=DROPOUT)
    assessed = fixture.releases.assess_recipe(release.id, ImageWriter(), DROPOUT)
    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        dest,
        allow_lossy=True,
        recipe=DROPOUT,
        drivers=drivers_of(MarkingDriver()),
    )

    assert caught.value.compatibility == checked == result.compatibility
    report = _report(dest)
    hidden = [
        (one["status"], one["annotations"], one["reason"])
        for one in report["classes"]
        if one["augmented_by"] == "coarse_dropout"
    ]
    dropped = sum(count for status, count, _ in hidden if status == "dropped")
    clipped = sum(count for status, count, _ in hidden if status == "degraded")
    train = len(assign_split(SPLIT, fixture.releases.manifest(release.id).assets).train)
    assert clipped >= 2 * train
    assert all("hides" in reason for _, _, reason in hidden)
    preprocessing = report["preprocessing"]
    assert assessed.counts is not None
    assert (
        preprocessing["augment_dropped_annotations"],
        preprocessing["augment_clipped_annotations"],
    ) == (dropped, clipped)
    assert (assessed.counts.augment_dropped_labels, assessed.counts.augment_clipped_labels) == (
        dropped,
        clipped,
    )
    fixture.close()


FOGGED = RecipeSpec(target=None, steps=(AugmentStep(op=AugmentOp.FOG),), variants_per_asset=2)


def test_fog_asks_consent_for_every_hazed_tag_and_leaves_boxes_alone(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, SCENE])
    batch = fixture.batches.create(fixture.project.id, "hazed", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for asset_id in fixture.asset_ids:
        fixture.annotations.add(
            job.id, [_box(asset_id), _annotation(asset_id, "scene", ClassificationGeometry())]
        )
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    release = fixture.releases.publish(fixture.dataset_id, "v1", split=SPLIT)
    dest = tmp_path / "out"

    with pytest.raises(LossyExportNotConsented, match="fog augmentation") as caught:
        fixture.releases.require_export_consent(
            release.id, ImageWriter(), allow_lossy=False, recipe=FOGGED
        )
    assessed = fixture.releases.assess_recipe(release.id, ImageWriter(), FOGGED)
    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        dest,
        allow_lossy=True,
        recipe=FOGGED,
        drivers=drivers_of(MarkingDriver()),
    )

    assert caught.value.compatibility == result.compatibility
    train = len(assign_split(SPLIT, fixture.releases.manifest(release.id).assets).train)
    hazed = [
        (one["label_class"], one["status"], one["annotations"], one["reason"])
        for one in _report(dest)["classes"]
        if one["augmented_by"] == "fog"
    ]
    assert [(name, status, count) for name, status, count, _ in hazed] == [
        ("scene", "degraded", 2 * train)
    ]
    assert "hazes" in hazed[0][3]
    assert assessed.counts is not None
    assert (assessed.counts.augment_dropped_labels, assessed.counts.augment_clipped_labels) == (
        0,
        2 * train,
    )
    fixture.close()


#: A move, a zoom and a crop, which between them cut the whole-canvas box on
#: most variants and leave the centred one alone or cut it away.
MOVED = RecipeSpec(
    target=None,
    steps=(
        AugmentStep(op=AugmentOp.TRANSLATE, params={"max_translate": 0.4}),
        AugmentStep(op=AugmentOp.ZOOM, params={"max_zoom": 0.5}),
        AugmentStep(op=AugmentOp.RANDOM_CROP, params={"min_size": 0.3}),
    ),
    variants_per_asset=3,
)


def test_the_affine_ops_count_the_same_cuts_before_writing_after_it_and_on_replay(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN])
    batch = fixture.batches.create(fixture.project.id, "moved", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for asset_id in fixture.asset_ids:
        fixture.annotations.add(
            job.id, [_annotation(asset_id, "sign", WHOLE), _annotation(asset_id, "sign", CENTRED)]
        )
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    release = fixture.releases.publish(fixture.dataset_id, "v1", split=SPLIT)
    dest = tmp_path / "out"
    drivers = drivers_of(MarkingDriver())

    with pytest.raises(LossyExportNotConsented, match="translate augmentation"):
        fixture.releases.require_export_consent(
            release.id, ImageWriter(), allow_lossy=False, recipe=MOVED
        )
    checked = fixture.releases.check_export(release.id, ImageWriter(), recipe=MOVED)
    assessed = fixture.releases.assess_recipe(release.id, ImageWriter(), MOVED)
    result = fixture.releases.export(
        release.id, ImageWriter(), dest, allow_lossy=True, recipe=MOVED, drivers=drivers
    )

    assert checked == result.compatibility
    report = read_export_report((dest / EXPORT_REPORT_FILENAME).read_bytes())
    assert report.preprocessing == result.preprocessing
    assert report.preprocessing is not None
    assert assessed.counts is not None
    assert (
        report.preprocessing.augment_dropped_annotations,
        report.preprocessing.augment_clipped_annotations,
    ) == (assessed.counts.augment_dropped_labels, assessed.counts.augment_clipped_labels)
    assert assessed.counts.augment_clipped_labels > 0
    assert {type(draw).__name__ for plan in report.preprocessing.plans for draw in plan.draws} == {
        "TranslateDraw",
        "ZoomDraw",
        "RandomCropDraw",
    }
    replayed = replay_export_report(report, export_environment(drivers))
    assert replayed.outcome is ReplayOutcome.MATCH
    assert replayed.plans_checked == len(report.preprocessing.plans) > 0
    fixture.close()
