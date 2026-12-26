"""The recipe assessment answers what pre-flight and export answer, without raising.

Every case here asks the assessment and the two raising paths the same question
and compares the answers: the resolution against ``recipe_compatibility``, the
refusal against what ``check_export`` and ``require_export_consent`` raise, and
the counts against what an export writes. Nothing here restates a rule.
"""

from __future__ import annotations

import tempfile
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from tests.fixtures.calibration import calibration
from tests.fixtures.exporting import WRITES_NO_LABEL, writes_no_label
from tests.formats.test_kitti_export import Released
from tests.formats.test_ultralytics import Fixture
from tests.kernel.test_export_seam import ImageWriter
from tests.kernel.test_point_cloud_ingest import Scans, _car
from tests.kernel.test_release_service import SIGN
from tests.kernel.test_release_service import Fixture as Bare

from visionset.formats.kitti import KittiExporter
from visionset.formats.registry import exporters
from visionset.formats.ultralytics import UltralyticsExporter
from visionset.kernel import (
    ExportSourceUnreadable,
    ReleaseNotFound,
    VisionSetError,
    WorkspaceCorrupt,
)
from visionset.kernel.domain import (
    GEOMETRY_TASKS,
    SPLIT_MANIFEST_VERSION,
    Annotation,
    Asset,
    AugmentationResolution,
    AugmentOp,
    AugmentOperation,
    AugmentStep,
    BboxGeometry,
    ClassExportStatus,
    ClassificationGeometry,
    Cuboid3DGeometry,
    ExportBudget,
    ExportTarget,
    GeometryType,
    KeypointsGeometry,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    PreprocessingHints,
    RecipeAssessment,
    RecipeCounts,
    RecipeRefusal,
    RecipeSpec,
    Release,
    ResizeStep,
    ResizeStrategy,
    SplitRecipe,
    TargetFamily,
    Task,
    augment_operations,
    canonical_bytes,
    rasterize_polygon,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.ports import ContentReader, Exporter, PreprocessingDriver
from visionset.kernel.services import CalibrationService, ReleaseService, WorkspaceService
from visionset.kernel.services.assessment_cache import AssessmentCache, DryRun
from visionset.kernel.services.release_service import _assessed, _assessment_key, _Budgeted
from visionset.preprocessing import registry as preprocessing_registry

SPLIT = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=7)

KINDS: dict[GeometryType, LabelClass] = {
    geometry: LabelClass(name=geometry.value, geometries=(geometry,))
    for geometry in (
        GeometryType.CLASSIFICATION_TAG,
        GeometryType.BBOX,
        GeometryType.OBB,
        GeometryType.POLYGON,
        GeometryType.MASK,
        GeometryType.POLYLINE,
        GeometryType.KEYPOINTS,
        GeometryType.CUBOID_3D,
    )
}

_TRIANGLE = PolygonGeometry(points=[(10.0, 10.0), (30.0, 10.0), (30.0, 30.0)])
GEOMETRIES = {
    GeometryType.CLASSIFICATION_TAG: ClassificationGeometry(),
    GeometryType.BBOX: BboxGeometry(x=2.0, y=2.0, width=60.0, height=20.0),
    GeometryType.OBB: ObbGeometry(cx=32.0, cy=24.0, width=10.0, height=6.0, angle=0.3),
    GeometryType.POLYGON: _TRIANGLE,
    GeometryType.MASK: rasterize_polygon(_TRIANGLE, height=48, width=64),
    GeometryType.POLYLINE: PolylineGeometry(points=[(1.0, 1.0), (40.0, 30.0)]),
    GeometryType.KEYPOINTS: KeypointsGeometry(points=[(10.0, 10.0), (20.0, 12.0)]),
    GeometryType.CUBOID_3D: Cuboid3DGeometry(
        center=(-40.0, 0.8, 0.5), size=(4.5, 1.9, 1.6), yaw=-2.75
    ),
}

OPS = tuple(
    RecipeSpec(
        target=None,
        steps=(AugmentStep(op=operation.op, version=operation.version),),
        variants_per_asset=2,
    )
    for operation in augment_operations()
)


def _judged_alike(operation: AugmentOperation) -> str:
    """Everything an operation declares that a refusal, a verdict or a count can read."""
    return operation.model_dump_json(exclude={"op", "version", "parameters"})


#: One recipe per distinct declaration: two operations declared alike are judged alike.
DISTINCT_OPS = tuple(
    {
        _judged_alike(operation): recipe
        for operation, recipe in zip(augment_operations(), OPS, strict=True)
    }.values()
)
RESIZES = tuple(
    RecipeSpec(target=None, steps=(ResizeStep(strategy=strategy, width=32, height=32),))
    for strategy in ResizeStrategy
)
EVERYTHING = RecipeSpec(
    target=None,
    steps=(
        ResizeStep(strategy=ResizeStrategy.FILL, width=48, height=32),
        # A step that reads labels reads them before anything moves them, and
        # coarse_dropout judges what it hides once, so it comes after every cut.
        # mosaic is a recipe's one move, so it is judged on its own in OPS.
        *(
            AugmentStep(op=operation.op, version=operation.version)
            for operation in sorted(
                {one.op: one for one in augment_operations()}.values(),
                key=lambda one: (not one.reads_labels, one.op is AugmentOp.COARSE_DROPOUT),
            )
            if not operation.reads_donors
        ),
    ),
    variants_per_asset=3,
)
RECIPES = (*DISTINCT_OPS, *RESIZES, EVERYTHING)


def _label(geometry: GeometryType) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class=geometry.value,
        schema_version=1,
        geometry=GEOMETRIES[geometry],
        provenance="human",
    )


class AllKinds(Fixture):
    """Ten images, each carrying one label of every image geometry, released twice."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path, images=10, classes=tuple(KINDS.values()))
        asset = self.ingest.assets(self.project.id)[0]
        assert asset.source_id is not None
        CalibrationService(self.workspace).set_source_calibration(
            asset.source_id, calibration(width=64, height=48)
        )
        self.label({position: [_label(kind) for kind in KINDS] for position in range(10)})
        self.split_id = self.publish("split", split=SPLIT)
        self.whole_id = self.publish("whole")


@pytest.fixture(scope="module")
def kinds(tmp_path_factory: pytest.TempPathFactory) -> Iterator[AllKinds]:
    fixture = AllKinds(tmp_path_factory.mktemp("kinds"))
    yield fixture
    fixture.close()


def _narrow(geometry: GeometryType, tasks: frozenset[Task]) -> ExportTarget:
    return ExportTarget(
        name=f"{geometry.value.replace('_', '-')}-{'-'.join(sorted(tasks)) or 'none'}",
        label="narrow",
        family=TargetFamily.OTHER,
        tasks=tasks,
        supported_geometries=frozenset({geometry}),
        hints=PreprocessingHints(
            recommended_size=None,
            recommended_strategy=None,
            trainer_resizes=True,
            augmentation_common=False,
        ),
    )


#: Every label kind alone, judged with no task, with each task its geometry
#: feeds, and with a task none of them feeds.
NARROW_TARGETS: tuple[ExportTarget | None, ...] = (
    None,
    *(
        _narrow(geometry, tasks)
        for geometry in KINDS
        for tasks in (
            frozenset(),
            *(frozenset({task}) for task in sorted(GEOMETRY_TASKS[geometry])),
            frozenset({Task.DEPTH}),
        )
    ),
)


def _drivers() -> dict[str, PreprocessingDriver]:
    return preprocessing_registry.drivers()


def _agrees(
    releases: ReleaseService,
    release_id: UUID,
    exporter: Exporter,
    recipe: RecipeSpec,
    target: ExportTarget | None,
    drivers: dict[str, PreprocessingDriver] | None,
) -> None:
    """Assert the assessment says exactly what the raising paths say."""
    assessment = releases.assess_recipe(
        release_id, exporter, recipe, target=target, drivers=drivers
    )
    assert assessment.resolution == releases.recipe_compatibility(
        release_id, exporter, recipe, target=target, drivers=drivers
    )
    assert assessment.target == (None if target is None else target.name)
    assert assessment.format_name == exporter.format_name
    if writes_no_label(releases.check_export(release_id, exporter, target=target)):
        # Refused before any recipe refusal, as the export refuses it, whatever the consent.
        assert assessment.refusal is not None
        assert assessment.refusal.code == "EXPORT_SOURCE_UNREADABLE"
        assert WRITES_NO_LABEL in assessment.refusal.message
        with pytest.raises(ExportSourceUnreadable) as consented:
            releases.require_export_consent(
                release_id,
                exporter,
                allow_lossy=True,
                target=target,
                recipe=recipe,
                drivers=drivers,
            )
        assert str(consented.value) == assessment.refusal.message
        return
    try:
        report = releases.check_export(
            release_id, exporter, target=target, recipe=recipe, drivers=drivers
        )
    except VisionSetError as checked:
        assert assessment.refusal == RecipeRefusal(
            code=error_code(checked) or "", message=str(checked)
        )
        assert assessment.counts is None
        with pytest.raises(type(checked)) as consented:
            releases.require_export_consent(
                release_id,
                exporter,
                allow_lossy=True,
                target=target,
                recipe=recipe,
                drivers=drivers,
            )
        assert str(consented.value) == str(checked)
        return
    if assessment.refusal is not None:
        # Pre-flight never runs the plugin; the export does, and refuses the same.
        with tempfile.TemporaryDirectory() as scratch, pytest.raises(VisionSetError) as exported:
            releases.export(
                release_id,
                exporter,
                Path(scratch) / "out",
                allow_lossy=True,
                target=target,
                recipe=recipe,
                drivers=drivers,
            )
        assert assessment.refusal == RecipeRefusal(
            code=error_code(exported.value) or "", message=str(exported.value)
        )
        return
    assert assessment.counts is not None
    releases.require_export_consent(
        release_id, exporter, allow_lossy=True, target=target, recipe=recipe, drivers=drivers
    )
    cut = {(row.label_class, row.geometry) for row in report.classes if row.cropped_by}
    assert cut <= {(one.label_class, one.geometry) for one in assessment.resolution.conditional()}
    if isinstance(exporter, ImageWriter):
        by_status = {
            status: sum(
                row.annotations
                for row in report.classes
                if row.cropped_by is not None and row.status is status
            )
            for status in (ClassExportStatus.DROPPED, ClassExportStatus.DEGRADED)
        }
        assert assessment.counts.dropped_labels == by_status[ClassExportStatus.DROPPED]
        assert assessment.counts.clipped_labels == by_status[ClassExportStatus.DEGRADED]


#: An undivided release differs in its folds, never by geometry or task: one target covers it.
JUDGED = (*((target, True) for target in NARROW_TARGETS), (None, False))


@pytest.mark.parametrize(
    ("target", "split"),
    JUDGED,
    ids=[
        f"{'format' if target is None else target.name}-{'split' if split else 'whole'}"
        for target, split in JUDGED
    ],
)
def test_the_assessment_agrees_with_preflight_for_every_label_kind_and_task(
    kinds: AllKinds, target: ExportTarget | None, split: bool
) -> None:
    release_id = kinds.split_id if split else kinds.whole_id
    for recipe in RECIPES:
        _agrees(kinds.releases, release_id, ImageWriter(), recipe, target, _drivers())


def _distinct_targets(exporter: Exporter) -> list[ExportTarget]:
    """One target per declaration a judgement reads; ``yolov8`` and ``yolo11`` declare the same."""
    return list(
        {
            (one.tasks, one.supported_geometries, one.carries_depth): one
            for one in sorted(exporter.targets, key=lambda one: one.name)
        }.values()
    )


SHIPPED = sorted(
    (
        (target, exporter)
        for exporter in exporters().values()
        for target in _distinct_targets(exporter)
    ),
    key=lambda pair: pair[0].name,
)


@pytest.mark.parametrize(
    ("target", "exporter"), SHIPPED, ids=[target.name for target, _ in SHIPPED]
)
def test_the_assessment_agrees_with_preflight_for_every_shipped_target(
    kinds: AllKinds, target: ExportTarget, exporter: Exporter
) -> None:
    for recipe in (*DISTINCT_OPS, EVERYTHING):
        _agrees(kinds.releases, kinds.split_id, exporter, recipe, target, _drivers())


@pytest.mark.parametrize(
    "drivers",
    [None, {}, {"resize": preprocessing_registry.drivers()["resize"]}],
    ids=["unjudged", "none-installed", "resize-only"],
)
def test_a_missing_driver_is_answered_as_preflight_answers_it(
    kinds: AllKinds, drivers: dict[str, PreprocessingDriver] | None
) -> None:
    for recipe in RECIPES:
        _agrees(kinds.releases, kinds.split_id, ImageWriter(), recipe, None, drivers)


def test_a_recipe_for_an_export_that_writes_scans_is_a_refusal_not_an_error(
    tmp_path: Path,
) -> None:
    released = Released(tmp_path, split=SPLIT)
    try:
        for recipe in RECIPES:
            _agrees(
                released.releases, released.release_id, KittiExporter(), recipe, None, _drivers()
            )
        assessment = released.releases.assess_recipe(
            released.release_id, KittiExporter(), RESIZES[0], drivers=_drivers()
        )
    finally:
        released.workspace.close()
    assert assessment.refusal is not None
    assert assessment.refusal.code == "EXPORT_SOURCE_UNREADABLE"


def test_a_missing_source_size_is_a_refusal_not_an_error(tmp_path: Path) -> None:
    fixture = Bare(tmp_path, assets=0)
    for index in range(4):
        content_hash = fixture.workspace.blob_store.put(BytesIO(f"unsized-{index}".encode()))
        with fixture.workspace.unit_of_work() as uow:
            fixture.asset_ids.append(
                uow.assets.add(
                    Asset(
                        project_id=fixture.project.id,
                        content_hash=content_hash,
                        uri=f"/tmp/unsized-{index}.png",
                    )
                ).id
            )
    fixture.schemas.create_version(fixture.project.id, [SIGN])
    fixture.promote()
    release = fixture.releases.publish(fixture.dataset_id, "v1", split=SPLIT)
    try:
        for recipe in RECIPES:
            _agrees(fixture.releases, release.id, ImageWriter(), recipe, None, _drivers())
        assessment = fixture.releases.assess_recipe(
            release.id, ImageWriter(), RESIZES[0], drivers=_drivers()
        )
    finally:
        fixture.close()
    assert assessment.refusal is not None
    assert assessment.refusal.code == "EXPORT_SOURCE_UNREADABLE"


# --- counts against what an export writes ------------------------------------


def _counted(
    releases: ReleaseService,
    release_id: UUID,
    exporter: Exporter,
    recipe: RecipeSpec,
    dest: Path,
    target: ExportTarget | None = None,
) -> None:
    """Assert the assessment counts what an export of the same recipe writes, fold by fold."""
    drivers = _drivers()
    assessment = releases.assess_recipe(
        release_id, exporter, recipe, target=target, drivers=drivers
    )
    try:
        result = releases.export(
            release_id,
            exporter,
            dest,
            allow_lossy=True,
            target=target,
            recipe=recipe,
            drivers=drivers,
        )
    except VisionSetError as refused:
        assert assessment.refusal == RecipeRefusal(
            code=error_code(refused) or "", message=str(refused)
        )
        return
    assert assessment.refusal is None
    counts = assessment.counts
    assert counts is not None
    assert (counts.source_files, counts.augmented_files) == (
        result.source_file_count,
        result.augmented_file_count,
    )
    assert result.preprocessing is not None
    assert counts.dropped_labels == result.preprocessing.dropped_annotations
    assert counts.clipped_labels == result.preprocessing.clipped_annotations
    folds = (counts.train_images, counts.val_images, counts.test_images)
    release = releases.get(release_id)
    if release.split is None:
        assert folds == (None, None, None)
        return
    assignment = releases.assignment(release_id)
    hashes = {asset.asset_id: asset.content_hash for asset in releases.manifest(release_id).assets}
    fold_of = {
        hashes[asset_id]: fold
        for fold, members in (
            ("train", assignment.train),
            ("val", assignment.val),
            ("test", assignment.test),
        )
        for asset_id in members
    }
    mapping = result.preprocessing.mapping
    if len(mapping) == result.source_file_count + result.augmented_file_count:
        written = [fold_of[row.source_content_hash] for row in mapping]
        assert folds == tuple(written.count(fold) for fold in ("train", "val", "test"))
    else:
        assert sum(one or 0 for one in folds) == (
            result.source_file_count + result.augmented_file_count
        )


@pytest.mark.parametrize("recipe", [*RESIZES, *OPS], ids=lambda one: str(one.steps[0].name))
def test_counts_equal_what_an_export_of_a_split_release_writes(
    kinds: AllKinds, recipe: RecipeSpec, tmp_path: Path
) -> None:
    box_only = _narrow(GeometryType.BBOX, frozenset())
    _counted(kinds.releases, kinds.split_id, ImageWriter(), recipe, tmp_path / "out", box_only)


@pytest.mark.parametrize("recipe", RESIZES, ids=lambda one: str(one.steps[0].strategy))
def test_counts_equal_what_an_export_of_an_unsplit_release_writes(
    kinds: AllKinds, recipe: RecipeSpec, tmp_path: Path
) -> None:
    box_only = _narrow(GeometryType.BBOX, frozenset())
    _counted(kinds.releases, kinds.whole_id, ImageWriter(), recipe, tmp_path / "out", box_only)


def test_counts_equal_a_real_formats_export_through_a_cropping_resize(
    kinds: AllKinds, tmp_path: Path
) -> None:
    target = _narrow(GeometryType.BBOX, frozenset({Task.DETECT}))
    _counted(
        kinds.releases, kinds.split_id, UltralyticsExporter(), EVERYTHING, tmp_path / "a", target
    )
    crop = RecipeSpec(
        target=None,
        steps=(ResizeStep(strategy=ResizeStrategy.CENTER_CROP, width=32, height=32),),
    )
    _counted(kinds.releases, kinds.split_id, UltralyticsExporter(), crop, tmp_path / "b", target)
    assessment = kinds.releases.assess_recipe(
        kinds.split_id, UltralyticsExporter(), crop, target=target, drivers=_drivers()
    )
    assert assessment.counts is not None
    assert assessment.counts.dropped_labels + assessment.counts.clipped_labels > 0


UNEVEN = SplitRecipe(train=0.5, val=0.3, test=0.2, seed=7)


class Sparse(Fixture):
    """Ten images, four labelled: boxes and a tag, a polygon, a tag alone; folds of unequal size."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path, images=10, classes=tuple(KINDS.values()))
        box, tag = _label(GeometryType.BBOX), _label(GeometryType.CLASSIFICATION_TAG)
        self.label(
            {
                0: [box, tag],
                1: [_label(GeometryType.BBOX), _label(GeometryType.CLASSIFICATION_TAG)],
                2: [_label(GeometryType.POLYGON)],
                3: [_label(GeometryType.CLASSIFICATION_TAG)],
            }
        )
        self.split_id = self.publish("split", split=UNEVEN)
        self.whole_id = self.publish("whole")


@pytest.fixture(scope="module")
def sparse(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Sparse]:
    fixture = Sparse(tmp_path_factory.mktemp("sparse"))
    yield fixture
    fixture.close()


def test_the_sparse_release_has_folds_of_three_sizes(sparse: Sparse) -> None:
    folds = sparse.releases.assignment(sparse.split_id)
    assert len({len(folds.train), len(folds.val), len(folds.test)}) == 3


FLIP = OPS[0]
CROP = RecipeSpec(
    target=None, steps=(ResizeStep(strategy=ResizeStrategy.CENTER_CROP, width=32, height=32),)
)
EMPTY = RecipeSpec(target=None, steps=())
#: Every format over both releases, and beside it each target that names a task or carries
#: less than its format writes; any other target is the format's own answer under a name.
EVERY_ADDRESS = [
    *((name, None, split) for name in sorted(exporters()) for split in (True, False)),
    *(
        (name, target, True)
        for name, exporter in sorted(exporters().items())
        for target in _distinct_targets(exporter)
        if target.tasks or target.supported_geometries != exporter.supported_geometries
    ),
]


@pytest.mark.parametrize(
    ("name", "target", "split"),
    EVERY_ADDRESS,
    ids=[
        f"{name}-{'format' if target is None else target.name}-{'split' if split else 'whole'}"
        for name, target, split in EVERY_ADDRESS
    ],
)
def test_counts_equal_what_every_shipped_format_writes(
    sparse: Sparse, name: str, target: ExportTarget | None, split: bool, tmp_path: Path
) -> None:
    release_id = sparse.split_id if split else sparse.whole_id
    for index, recipe in enumerate((FLIP, CROP, EMPTY, RESIZES[0])):
        exporter = exporters()[name]
        _counted(sparse.releases, release_id, exporter, recipe, tmp_path / str(index), target)


def test_counts_leave_out_an_asset_the_format_does_not_open(tmp_path: Path) -> None:
    scans = Scans(tmp_path)
    try:
        scans.read()
        scans.label_both({0: [_car()]})
        release_id = scans.publish(split=SPLIT)
        manifest = scans.releases.manifest(release_id)
        images = sum(1 for asset in manifest.assets if asset.modality == "image")
        assert images < len(manifest.assets)
        recipe = OPS[0]
        _counted(scans.releases, release_id, UltralyticsExporter(), recipe, tmp_path / "out")
        assessment = scans.releases.assess_recipe(
            release_id, UltralyticsExporter(), recipe, drivers=_drivers()
        )
    finally:
        scans.close()
    assert assessment.counts is not None
    assert assessment.counts.source_files == images


# --- what still raises --------------------------------------------------------


def test_an_unknown_release_still_raises(kinds: AllKinds) -> None:
    with pytest.raises(ReleaseNotFound):
        kinds.releases.assess_recipe(uuid4(), ImageWriter(), OPS[0], drivers=_drivers())


def test_a_corrupt_manifest_still_raises(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=2, classes=(KINDS[GeometryType.BBOX],))
    try:
        fixture.label({0: [_label(GeometryType.BBOX)]})
        release_id = fixture.publish()
        release = fixture.releases.get(release_id)
        blob = (
            fixture.root
            / "blobs"
            / release.manifest_hash[:2]
            / release.manifest_hash[2:4]
            / release.manifest_hash
        )
        blob.unlink()
        with pytest.raises(WorkspaceCorrupt):
            fixture.releases.assess_recipe(release_id, ImageWriter(), OPS[0], drivers=_drivers())
    finally:
        fixture.close()


def test_assessing_changes_nothing_about_the_release(kinds: AllKinds) -> None:
    before = kinds.releases.get(kinds.split_id)

    for recipe in RECIPES:
        kinds.releases.assess_recipe(kinds.split_id, ImageWriter(), recipe, drivers=_drivers())

    assert kinds.releases.get(kinds.split_id) == before
    assert kinds.releases.verify(kinds.split_id).ok


# --- the cache ----------------------------------------------------------------


class _CountingWriter(ImageWriter):
    format_name = "counting-writer"

    def __init__(self, delay: float = 0.0) -> None:
        super().__init__()
        self.runs = 0
        self._delay = delay

    def export(
        self, release: Release, manifest: Manifest, dest: Path, *, content: ContentReader
    ) -> None:
        self.runs += 1
        time.sleep(self._delay)
        super().export(release, manifest, dest, content=content)


class _OtherWriter(_CountingWriter):
    format_name = "other-writer"


def _assess(
    releases: ReleaseService,
    release_id: UUID,
    exporter: Exporter,
    recipe: RecipeSpec = FLIP,
    **kwargs: object,
) -> RecipeAssessment:
    kwargs.setdefault("drivers", _drivers())
    kwargs.setdefault("target", _narrow(GeometryType.BBOX, frozenset()))
    return releases.assess_recipe(release_id, exporter, recipe, **kwargs)  # type: ignore[arg-type]


def test_a_repeated_assessment_does_not_run_the_format_again(kinds: AllKinds) -> None:
    kinds.workspace.recipe_assessments.clear()
    writer = _CountingWriter()

    first = _assess(kinds.releases, kinds.split_id, writer)
    again = _assess(ReleaseService(kinds.workspace), kinds.split_id, writer)

    assert again == first
    assert first.counts is not None
    assert writer.runs == 1


def test_an_assessment_is_recomputed_when_any_input_it_reads_differs(kinds: AllKinds) -> None:
    kinds.workspace.recipe_assessments.clear()
    writer = _CountingWriter()
    _assess(kinds.releases, kinds.split_id, writer, RESIZES[0])
    differing: list[dict[str, object]] = [
        {"recipe": RESIZES[1]},
        {"target": _narrow(GeometryType.BBOX, frozenset({Task.DETECT}))},
        {"release_id": kinds.whole_id},
        {"exporter": _OtherWriter()},
    ]

    for change in differing:
        exporter = change.get("exporter", writer)
        before = exporter.runs  # type: ignore[attr-defined]
        arguments: dict[str, object] = {
            "release_id": kinds.split_id,
            "exporter": exporter,
            "recipe": RESIZES[0],
            **change,
        }
        _assess(kinds.releases, **arguments)  # type: ignore[arg-type]
        assert exporter.runs == before + 1, change  # type: ignore[attr-defined]


def test_the_drivers_and_the_budget_are_judged_on_every_call_beside_a_warm_entry(
    kinds: AllKinds,
) -> None:
    kinds.workspace.recipe_assessments.clear()
    writer = _CountingWriter()
    assert _assess(kinds.releases, kinds.split_id, writer).counts is not None

    undriven = _assess(kinds.releases, kinds.split_id, writer, drivers={})
    tight = ReleaseService(kinds.workspace, ExportBudget(max_files=1, max_bytes=10**9))
    over = _assess(tight, kinds.split_id, writer)

    assert undriven.refusal is not None
    assert undriven.refusal.code == "PREPROCESSING_DRIVER_NOT_FOUND"
    assert over.refusal is not None
    assert over.refusal.code == "EXPORT_BUDGET_EXCEEDED"
    assert writer.runs == 1


def test_a_blob_that_goes_missing_after_an_assessment_is_not_estimated_from_a_stale_size(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=2, classes=(KINDS[GeometryType.BBOX],))
    try:
        fixture.label({0: [_label(GeometryType.BBOX)]})
        release_id = fixture.publish()
        writer = _CountingWriter()
        warm = _assess(fixture.releases, release_id, writer, RESIZES[0])
        content_hash = fixture.releases.manifest(release_id).assets[0].content_hash
        (fixture.root / "blobs" / content_hash[:2] / content_hash[2:4] / content_hash).unlink()

        after = _assess(fixture.releases, release_id, writer, RESIZES[0])
    finally:
        fixture.close()

    assert warm.counts is not None
    assert warm.counts.estimated_bytes is not None
    assert after.counts is not None
    assert after.counts.estimated_bytes is None
    assert after.counts.source_files == warm.counts.source_files
    assert writer.runs == 1


def test_concurrent_identical_assessments_run_the_format_once(kinds: AllKinds) -> None:
    kinds.workspace.recipe_assessments.clear()
    writer = _CountingWriter(0.3)

    with ThreadPoolExecutor(max_workers=6) as pool:
        answers = list(
            pool.map(lambda _: _assess(kinds.releases, kinds.split_id, writer), range(6))
        )

    assert writer.runs == 1
    assert all(answer == answers[0] for answer in answers)


class _NoSizes:
    def size(self, content_hash: str) -> int:
        raise FileNotFoundError(content_hash)


def test_targets_of_one_name_and_different_geometries_do_not_share_an_entry(
    kinds: AllKinds,
) -> None:
    kinds.workspace.recipe_assessments.clear()
    writer = _CountingWriter()
    bbox_only = _narrow(GeometryType.BBOX, frozenset())
    polygon_only = bbox_only.model_copy(
        update={"supported_geometries": frozenset({GeometryType.POLYGON})}
    )

    _assess(kinds.releases, kinds.split_id, writer, RESIZES[0], target=bbox_only)
    _assess(kinds.releases, kinds.split_id, writer, RESIZES[0], target=polygon_only)

    assert polygon_only.name == bbox_only.name
    assert writer.runs == 2


def test_a_release_whose_row_split_alone_differs_does_not_share_an_entry() -> None:
    hashes = [f"{index:064x}" for index in range(8)]
    release, manifest = _large_manifest(hashes)
    older = manifest.model_copy(
        update={"manifest_version": SPLIT_MANIFEST_VERSION - 1, "split": None}
    )
    resplit = release.model_copy(
        update={"split": SplitRecipe(train=0.5, val=0.25, test=0.25, seed=9)}
    )
    unlimited = _Budgeted(ExportBudget(max_files=10**9, max_bytes=10**15), _NoSizes())  # type: ignore[arg-type]
    cache = AssessmentCache()
    writer = _CountingWriter()

    for one in (release, resplit):
        _assessed(one, older, writer, RESIZES[0], None, _drivers(), unlimited, cache)

    assert resplit.manifest_hash == release.manifest_hash
    assert resplit.id == release.id
    assert _assessment_key(release, writer, RESIZES[0], None) != _assessment_key(
        resplit, writer, RESIZES[0], None
    )
    assert writer.runs == 2


def _dry(sources: int = 0) -> DryRun:
    return DryRun(
        counts=RecipeCounts(source_files=0, augmented_files=0), sources=(("h", 1),) * sources
    )


def test_the_assessment_cache_is_bounded_and_keeps_no_error() -> None:
    cache = AssessmentCache(max_bytes=_dry(10).nbytes * 2, max_entries=2)
    for name in "abc":
        cache.get_or_run((name,), _dry)
    assert [("a",) in cache, ("b",) in cache, ("c",) in cache] == [False, True, True]

    cache.get_or_run(("big",), lambda: _dry(100))
    assert ("big",) not in cache
    assert cache.nbytes <= _dry(10).nbytes * 2

    def failing() -> DryRun:
        raise RuntimeError("not a recipe refusal")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            cache.get_or_run(("bad",), failing)
    assert ("bad",) not in cache

    cache.clear()
    assert len(cache) == 0
    assert cache.nbytes == 0


# --- cost ---------------------------------------------------------------------

#: Thousands of assets at the variants cap, through ``assess_recipe`` over a real
#: workspace: the manifest read and parsed from the blob store and every source blob
#: stat-ed. The cost is linear in the assets, so the measured run is a tenth of the
#: 20,000 that ``preprocessing.md`` records (18.8-19.6 s cold and 1.06-1.64 s repeated
#: on one desktop core; 78.9 s cold on a shared CI runner), and each bound is a tenth of
#: 4x that slowest figure: a guard against a regression in kind, not a benchmark. Processor
#: time, so a busy machine does not read as a slow assessment.
_LARGE_ASSETS = 20_000
_MEASURED_ASSETS = 2_000
_LARGE_COLD_BOUND_SECONDS = 30.0
_LARGE_WARM_BOUND_SECONDS = 2.5


def _large_manifest(hashes: Sequence[str] | None = None) -> tuple[Release, Manifest]:
    hashes = hashes or [f"{index:064x}" for index in range(_LARGE_ASSETS)]
    sign = LabelClass(name="sign", geometries=(GeometryType.BBOX,))
    assets = tuple(
        ManifestAsset(
            asset_id=uuid4(),
            content_hash=hashes[index],
            uri=f"/data/{index}.png",
            width=640,
            height=480,
            annotations=tuple(
                ManifestAnnotation(
                    id=uuid4(),
                    label_class="sign",
                    schema_version=1,
                    geometry=BboxGeometry(x=10.0 * box, y=20.0, width=40.0, height=30.0),
                    provenance="human",
                )
                for box in range(3)
            ),
        )
        for index in range(len(hashes))
    )
    manifest = Manifest(schema_version=1, classes=(sign,), assets=assets, split=SPLIT)
    release = Release(
        dataset_id=uuid4(),
        tag="large",
        manifest_hash="0" * 64,
        schema_version=1,
        asset_count=len(assets),
        annotation_count=3 * len(assets),
        split=SPLIT,
    )
    return release, manifest


def test_an_assessment_of_a_large_release_at_the_variants_cap_is_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = WorkspaceService.init(tmp_path / "ws")
    try:
        hashes = [
            workspace.blob_store.put(BytesIO(f"asset-{index}".encode()))
            for index in range(_MEASURED_ASSETS)
        ]
        release, manifest = _large_manifest(hashes)
        release = release.model_copy(
            update={"manifest_hash": workspace.blob_store.put(BytesIO(canonical_bytes(manifest)))}
        )
        monkeypatch.setattr(ReleaseService, "get", lambda self, release_id: release)
        releases = ReleaseService(workspace, ExportBudget(max_files=10**9, max_bytes=10**15))
        recipe = RecipeSpec(
            target=None,
            steps=(
                ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=640, height=640),
                *(
                    AugmentStep(op=operation.op, version=operation.version)
                    for operation in sorted(
                        {one.op: one for one in augment_operations()}.values(),
                        key=lambda one: (not one.reads_labels, one.op is AugmentOp.COARSE_DROPOUT),
                    )
                    # Every op that can carry the manifest's boxes; perspective refuses them.
                    if not operation.reads_donors and GeometryType.BBOX in operation.geometries
                ),
            ),
            variants_per_asset=8,
        )

        started = time.process_time()
        assessment = releases.assess_recipe(release.id, ImageWriter(), recipe, drivers=_drivers())
        cold = time.process_time() - started
        started = time.process_time()
        again = releases.assess_recipe(release.id, ImageWriter(), recipe, drivers=_drivers())
        warm = time.process_time() - started
    finally:
        workspace.close()

    assert assessment.counts is not None
    assert assessment.counts.source_files == _MEASURED_ASSETS
    assert assessment.counts.train_images is not None
    assert assessment.counts.augmented_files == 8 * (assessment.counts.train_images // 9)
    assert assessment.counts.estimated_bytes is not None
    assert again == assessment
    print(f"assessed {_MEASURED_ASSETS} assets at 8 variants: cold {cold:.2f}s, warm {warm:.3f}s")
    assert cold < _LARGE_COLD_BOUND_SECONDS
    assert warm < _LARGE_WARM_BOUND_SECONDS
    assert warm < cold / 10


def test_each_fold_is_counted_apart(sparse: Sparse) -> None:
    folds = sparse.releases.assignment(sparse.split_id)

    assessment = sparse.releases.assess_recipe(
        sparse.split_id, ImageWriter(), FLIP, drivers=_drivers()
    )

    assert assessment.counts is not None
    assert (
        assessment.counts.train_images,
        assessment.counts.val_images,
        assessment.counts.test_images,
    ) == (
        len(folds.train) * (1 + FLIP.variants_per_asset),
        len(folds.val),
        len(folds.test),
    )


@pytest.mark.parametrize("both", [True, False], ids=["both", "neither"])
def test_an_assessment_carries_counts_or_a_refusal_and_never_both(both: bool) -> None:
    counts = RecipeCounts(source_files=1, augmented_files=0)
    refusal = RecipeRefusal(code="EXPORT_SOURCE_UNREADABLE", message="no")
    with pytest.raises(ValidationError, match="either counts or a refusal"):
        RecipeAssessment(
            release_id=uuid4(),
            format_name="dummy",
            resolution=AugmentationResolution(entries=()),
            counts=counts if both else None,
            refusal=refusal if both else None,
        )
