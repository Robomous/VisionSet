# usage: from visionset.kernel.domain import transform_manifest, plugin_manifest
"""What a recipe does to a manifest's geometry, worked out without a pixel.

The kernel owns every coordinate an export writes: the pixel driver moves
bytes, this module moves annotations, and the two agree because both read the
same arithmetic — :func:`letterbox_fit` is the single spelling of where
letterboxed content lands, and each variant's draws are one
:class:`~visionset.kernel.domain.preprocessing_plan.VariantPlan`, the value
the pixel driver reads too. :func:`transform_manifest`
produces a :class:`TransformedView`: one entry per file the export will write,
with the transformed size, the transformed labels, and where the bytes come
from. It is a view over the manifest, never a manifest — the manifest's shape
is a hash-pinned contract and this document is derived and transient.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import pi, radians
from typing import Final, Literal, NamedTuple, assert_never
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.affine import Affine, PlaneMap, rotation_about_centre
from visionset.kernel.domain.annotation import Provenance
from visionset.kernel.domain.calibration import geometry_needs_calibration
from visionset.kernel.domain.depth import ManifestDepth
from visionset.kernel.domain.export_target import ResizeStrategy
from visionset.kernel.domain.geometry import (
    BboxGeometry,
    ClassificationGeometry,
    Cuboid3DGeometry,
    Geometry,
    KeypointsGeometry,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    Polyline3DGeometry,
    PolylineGeometry,
    VertexVisibility,
    mask_area,
    mask_enclosing_box,
    obb_corners,
)
from visionset.kernel.domain.preprocessing import (
    CROPPING_STRATEGIES,
    SHOWCASE_SEED,
    THREE_D,
    AugmentOp,
    AugmentStep,
    RecipeSpec,
    ResizeStep,
    recipe_hash,
    variant_seed,
)
from visionset.kernel.domain.preprocessing_balance import variant_counts
from visionset.kernel.domain.preprocessing_plan import (
    MOSAIC_DONORS,
    AutocontrastDraw,
    BrightnessContrastDraw,
    ChannelShiftDraw,
    ChromaticAberrationDraw,
    CoarseDropoutDraw,
    DownscaleDraw,
    FogDraw,
    GammaDraw,
    GaussianBlurDraw,
    GrayscaleDraw,
    HflipDraw,
    HueSaturationDraw,
    JpegDraw,
    MosaicDonor,
    MosaicDraw,
    MosaicSnapshot,
    MotionBlurDraw,
    NoiseDraw,
    ObjectBox,
    ObjectSafeCropDraw,
    ObjectSnapshot,
    PerspectiveDraw,
    RandomCropDraw,
    RandomResizedCropDraw,
    Rot90Draw,
    RotateDraw,
    ShadowDraw,
    ShearDraw,
    SpatialMap,
    TranslateDraw,
    VariantPlan,
    VflipDraw,
    VignetteDraw,
    ZoomDraw,
    dropout_rects,
    mosaic_visible,
    sample_plan,
    select_donors,
    spatial_map,
)
from visionset.kernel.domain.raster_mask import (
    mask_bitmap,
    mask_centres_carried,
    mask_flipped_vertically,
    mask_from_bitmap,
    mask_mirrored,
    mask_resampled,
    mask_rotated_once,
    mask_transformed,
)
from visionset.kernel.domain.release import (
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    SplitAssignment,
    manifest_within,
)
from visionset.kernel.domain.ring_area import covered_area
from visionset.kernel.domain.schema import AttributeValue, GeometryType
from visionset.kernel.errors import (
    AugmentationDonorsInsufficient,
    AugmentationRequiresSplit,
    AugmentationTracksUnsupported,
    ExportSourceUnreadable,
    PreprocessingStepUnsupportedGeometry,
)

Fold = Literal["train", "val", "test"]

#: What separates a source content hash from a variant index in the key an
#: augmented file is read and named under: ``<hash>-aug<k>``. A content hash
#: is hexadecimal, so the marker cannot occur inside one.
VARIANT_MARKER: Final = "-aug"

#: What follows a source content hash in the key of a variant whose plan read
#: the labels: ``<hash>-obj<digest>-aug<k>``, ``<digest>`` its
#: :class:`ObjectSnapshot`'s whole digest, so one image under two different
#: labels is two files.
OBJECTS_MARKER: Final = "-obj"

#: What follows a source content hash in the key of a variant composed with
#: other images: ``<hash>-mos<digest>-aug<k>``, ``<digest>`` its
#: :class:`MosaicSnapshot`'s whole digest.
MOSAIC_MARKER: Final = "-mos"

#: The namespace a variant's annotation id is derived in. A manifest annotation
#: id is a UUID, and ``"{id}-aug{k}"`` is not one, so the manifest handed to a
#: plugin carries ``uuid5(namespace, "{id}-aug{k}")`` — derived, not drawn, so
#: two exports of one release agree on every id.
VARIANT_ID_NAMESPACE: Final = uuid5(NAMESPACE_URL, "visionset:preprocessing:variant")


#: The share of a label's area a crop must leave for the label to be kept.
#: Measured against the label as scaled onto the canvas, before the crop;
#: below it the label is dropped rather than written as a sliver. A ``rotate``
#: keeps a label by the same share, measured against the turned label.
CROP_KEEP_FRACTION: Final = 0.5

# Below this many square pixels a clipped polygon piece is a line or a point.
_DEGENERATE_AREA: Final = 1e-9

# A coordinate this close to a crop edge is on it, so float noise from the
# scale never marks an untouched label as clipped.
_EDGE_TOLERANCE: Final = 1e-9

Point = tuple[float, float]
Rect = tuple[int, int, int, int]


class CanvasFit(BaseModel):
    """Where uniformly scaled content lands on a fixed-size canvas.

    The reference arithmetic for both sides of the export seam, for every
    strategy that keeps the aspect ratio: the geometry transform reads it to
    place annotations and the pixel driver reads the same values to place
    pixels, so neither can be half a pixel off the other. ``scale`` is
    ``min(W'/W, H'/H)`` for ``letterbox``, ``max(W'/W, H'/H)`` for ``fill`` and
    ``1`` for ``center_crop``; the content is ``round(W·scale)`` by
    ``round(H·scale)``; each offset is the integer-floored half of
    ``target − content``. An offset is negative where the content overflows
    the canvas, and what lies outside the canvas is cropped away.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    scale: float = Field(gt=0.0)
    content_width: int = Field(ge=0)
    content_height: int = Field(ge=0)
    offset_x: int
    offset_y: int


LetterboxFit = CanvasFit
"""The name :func:`letterbox_fit` answered with before ``fill`` and ``center_crop``."""


def canvas_fit(
    width: int,
    height: int,
    *,
    strategy: ResizeStrategy,
    target_width: int,
    target_height: int,
) -> CanvasFit:
    """Place ``width × height`` content on a ``target`` canvas by one strategy.

    Raises:
        ValueError: ``stretch``, which scales each axis on its own and so has
            no single fit.
    """
    match strategy:
        case ResizeStrategy.LETTERBOX:
            scale = min(target_width / width, target_height / height)
        case ResizeStrategy.FILL:
            scale = max(target_width / width, target_height / height)
        case ResizeStrategy.CENTER_CROP:
            scale = 1.0
        case ResizeStrategy.STRETCH:
            raise ValueError("stretch scales each axis on its own and has no canvas fit")
        case _:
            assert_never(strategy)
    content_width = round(width * scale)
    content_height = round(height * scale)
    return CanvasFit(
        scale=scale,
        content_width=content_width,
        content_height=content_height,
        offset_x=(target_width - content_width) // 2,
        offset_y=(target_height - content_height) // 2,
    )


def letterbox_fit(width: int, height: int, *, target_width: int, target_height: int) -> CanvasFit:
    """Fit ``width × height`` content onto a ``target`` canvas, aspect kept."""
    return canvas_fit(
        width,
        height,
        strategy=ResizeStrategy.LETTERBOX,
        target_width=target_width,
        target_height=target_height,
    )


class TransformedAnnotation(BaseModel):
    """One label as an export writes it, placed on the transformed image.

    A ``ManifestAnnotation`` with its geometry moved and its identity widened:
    variant 0 keeps the annotation's own id, and variant ``k`` carries
    ``"{id}-aug{k}"``, so every label in the output traces to the manifest
    annotation it came from; a composed variant's labels come from four images
    and carry ``"{id}-mos{k}-{base asset id}"``, so one donor's label placed in
    two bases' variants, even two holding the same bytes, is two labels. Class,
    attributes, provenance, model reference and confidence are copied as they
    stood.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    label_class: str
    schema_version: int = Field(ge=1)
    geometry: Geometry
    attributes: dict[str, AttributeValue] = Field(default_factory=dict)
    provenance: Provenance
    model_ref: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class AugmentLoss(BaseModel):
    """One label a lossy augmentation cut away (``dropped``) or cut down and kept, on one variant.

    ``annotation_id`` is the manifest annotation the variant's copy came from
    and ``op`` the step that cut it. A copy cut down by one step and cut away by
    a later one is recorded once, as dropped by the later step. An ``obscures``
    op keeps an image-level tag whole and records it as kept, because its class
    may name the visibility the op changed.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    annotation_id: UUID
    op: AugmentOp
    dropped: bool


def _empty(value: tuple[AugmentLoss, ...]) -> bool:
    return not value


class TransformedFile(BaseModel):
    """One image an export will write, and everything to write on and about it.

    ``content_hash`` stays the *source* image's: the transformed bytes do not
    exist yet, and this row is the instruction the pixel driver produces them
    from. ``variant`` 0 is the base image; augmented variants count from 1.
    ``width`` and ``height`` are the transformed size — ``None`` only where
    the manifest never recorded a size and no resize step decides one.

    ``dropped`` names the manifest annotations a cropping resize cut away —
    nothing, or less than :data:`CROP_KEEP_FRACTION` of the label, was left on
    the canvas — and ``clipped`` the ones it cut down and kept; a dropped
    label is absent from ``annotations``. Every variant of an image repeats
    its base image's two. ``augment_losses`` is what a lossy augmentation cut
    from this variant alone, beyond the resize; it is left out of the
    serialized file while empty. ``plan`` is the plan a variant's labels were
    moved by, the one the pixel driver applies too, and is never serialized.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    content_hash: str
    variant: int = Field(ge=0)
    fold: Fold | None
    width: int | None
    height: int | None
    annotations: tuple[TransformedAnnotation, ...] = ()
    dropped: tuple[UUID, ...] = ()
    clipped: tuple[UUID, ...] = ()
    augment_losses: tuple[AugmentLoss, ...] = Field(default=(), exclude_if=_empty)
    plan: VariantPlan | None = Field(default=None, exclude=True)

    @property
    def key(self) -> str:
        """The content key the export reads and names this file under."""
        objects = None if self.plan is None else self.plan.objects
        mosaic = None if self.plan is None else self.plan.mosaic
        return variant_content_hash(
            self.content_hash,
            self.variant,
            None if objects is None else objects.digest(),
            None if mosaic is None else mosaic.digest(),
        )


class TransformedView(BaseModel):
    """What one recipe does to one manifest, per file the export will write.

    Files keep the manifest's canonical asset order, each asset's base image
    first and its variants after it in ascending ``variant`` — so the view is
    as deterministic as the manifest it was derived from.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    files: tuple[TransformedFile, ...] = ()

    @property
    def source_file_count(self) -> int:
        """How many base images the export writes — one per manifest asset."""
        return sum(1 for file in self.files if file.variant == 0)

    @property
    def augmented_file_count(self) -> int:
        """How many augmented variants the export writes, across all assets."""
        return sum(1 for file in self.files if file.variant > 0)

    @property
    def dropped_count(self) -> int:
        """How many of the release's own labels a cropping resize cut away."""
        return sum(len(file.dropped) for file in self.files if file.variant == 0)

    @property
    def clipped_count(self) -> int:
        """How many of the release's own labels a cropping resize cut down and kept."""
        return sum(len(file.clipped) for file in self.files if file.variant == 0)

    @property
    def augment_dropped_count(self) -> int:
        """How many variant copies of labels a lossy augmentation cut away, across all variants."""
        return sum(loss.dropped for file in self.files for loss in file.augment_losses)

    @property
    def augment_clipped_count(self) -> int:
        """How many variant copies of labels an augmentation cut down, or hazed, and kept."""
        return sum(not loss.dropped for file in self.files for loss in file.augment_losses)


class PreviewLoss(BaseModel):
    """A label a step cut away (``dropped``), or cut down, hid or hazed, on the shown image.

    ``step`` is the step's name: ``resize`` for a cropping resize, which every
    image of the asset loses alike, or the augmentation's op, which affected
    this variant alone; ``fog`` keeps an image-level tag whole under a haze.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    annotation_id: UUID
    label_class: str
    step: str
    dropped: bool


class PreprocessingPreview(BaseModel):
    """One asset through a recipe, rendered for a person to look at.

    ``image`` is the transformed bytes — the same bytes an export would write
    for that variant, capped to a preview size — and ``annotations`` are placed
    on them. ``media_type`` says what the bytes are encoded as.

    ``width``/``height`` are the rendered size and ``export_width``/
    ``export_height`` the size the export writes, before the cap;
    ``original_width``/``original_height`` are the size the asset recorded,
    null when it recorded none. ``frame_index`` and ``source_name`` say where
    the sample came from — a frame of a clip, from a named source — and are
    null for a still or an asset that predates source tracking.

    ``content_hash``, ``recipe_hash`` and ``variant`` are the key an export
    report records the variant's plan under. ``plan`` is what the variant drew,
    ``None`` for the base image; with ``showcase`` set it is every step at its
    declared strength, which no export writes. ``losses`` names the labels the
    steps cut away or down on this image.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    variant: int = Field(ge=0)
    width: int | None
    height: int | None
    original_width: int | None = None
    original_height: int | None = None
    frame_index: int | None = Field(default=None, ge=0)
    source_name: str | None = None
    annotations: tuple[TransformedAnnotation, ...] = ()
    image: bytes
    media_type: str
    content_hash: str
    recipe_hash: str
    showcase: bool = False
    plan: VariantPlan | None = None
    export_width: int | None
    export_height: int | None
    losses: tuple[PreviewLoss, ...] = ()

    @property
    def downsampled(self) -> bool:
        """Whether the image was shrunk to fit the preview cap, so it is not the export's bytes."""
        return (self.width, self.height) != (self.export_width, self.export_height)


def transform_manifest(
    manifest: Manifest,
    spec: RecipeSpec,
    folds: SplitAssignment | None,
    *,
    showcase: bool = False,
    counts: Mapping[UUID, int] | None = None,
) -> TransformedView:
    """Every file one recipe makes of one manifest, geometry included.

    Augmented variants are generated for ``train``-fold assets only — a model
    must never validate on a variant of an image it trained on — so a spec
    that augments requires ``folds``. How many each gets is
    :func:`variant_counts`: ``variants_per_asset``, or what a balance plans.
    ``counts`` replaces that plan for a caller that holds one of its own: a
    preview asks for every variant a single image could get. Base images are emitted for every asset
    whatever its fold, resized when the spec says so.

    Each variant's draws are its :func:`sample_plan`, carried on the file as
    the value the pixel driver reads. A recipe holding a step that reads
    labels samples it from the asset's :func:`object_snapshot` too, read once
    per asset. A recipe holding a step that composes images samples it from a
    :class:`MosaicSnapshot` too: three other images of the train fold, chosen
    per variant by :func:`select_donors` from the variant's own seed, and their
    labels are placed beside the base's. ``showcase`` samples every plan from
    :data:`SHOWCASE_SEED`, so each augmentation lands at its declared strength
    rather than one draw of it — a preview's way of showing what a step does.
    An export never sets it.

    Raises:
        AugmentationRequiresSplit: the spec asks for variants and ``folds`` is
            ``None`` — the release was published without a split recipe.
        PreprocessingStepUnsupportedGeometry: a step met a geometry outside
            its ``supported_geometries`` — ``rot90`` over a polyline, whose
            point order carries meaning relative to the frame's axes, or any
            pixel-moving step over a 3D label.
        ExportSourceUnreadable: a step needs the source image's dimensions and
            the manifest never recorded them.
        AugmentationDonorsInsufficient: a step composes images and the train
            fold holds fewer than three beside an image it augments.
        AugmentationTracksUnsupported: a step composes images and a train
            image is a frame a track observes or a sequence holds.
    """
    if spec.variants_per_asset >= 1 and folds is None:
        raise AugmentationRequiresSplit(
            f"the recipe asks for {spec.variants_per_asset} augmented variant(s) per asset "
            "and this release has no split recipe, so there is no train fold to augment; "
            "publish a release with a split recipe, or export with a recipe that does not "
            "augment"
        )
    fold_of = _fold_of(folds)
    spec_hash = recipe_hash(spec)
    resize = next((step for step in spec.steps if isinstance(step, ResizeStep)), None)
    augments = tuple(step for step in spec.steps if isinstance(step, AugmentStep))
    if counts is None:
        counts = variant_counts(manifest, spec, folds)
    donors = _donor_pool(manifest, spec, fold_of, counts)
    files: list[TransformedFile] = []
    for asset in manifest.assets:
        fold = fold_of.get(asset.asset_id)
        files.append(_base_file(asset, resize, fold))
        variants = counts.get(asset.asset_id, 0) if fold == "train" else 0
        objects = object_snapshot(asset, spec) if variants else None
        for k in range(1, variants + 1):
            plan = sample_plan(
                spec,
                content_hash=asset.content_hash,
                variant=k,
                showcase=showcase,
                spec_hash=spec_hash,
                objects=objects,
                mosaic=None
                if donors is None
                else donors.snapshot(asset, resize, spec_hash, k, showcase=showcase),
            )
            files.append(_variant_file(asset, resize, augments, plan, donors))
    return TransformedView(files=tuple(files))


class _DonorPool(NamedTuple):
    """The train images a step that composes them may read, one asset per content hash."""

    step: AugmentStep
    assets: Mapping[str, ManifestAsset]

    def snapshot(
        self,
        asset: ManifestAsset,
        resize: ResizeStep | None,
        spec_hash: str,
        variant: int,
        *,
        showcase: bool = False,
    ) -> MosaicSnapshot:
        """The donors variant ``variant`` of ``asset`` composes, chosen from its own seed."""
        seed = SHOWCASE_SEED if showcase else variant_seed(spec_hash, asset.content_hash, variant)
        pool = [content_hash for content_hash in self.assets if content_hash != asset.content_hash]
        width, height = _canvas(asset, resize, self.step.name)
        first, second, third = (
            MosaicDonor(content_hash=content_hash, width=size[0], height=size[1])
            for content_hash in select_donors(pool, self.step, seed)
            for size in (_canvas(self.assets[content_hash], resize, self.step.name),)
        )
        return MosaicSnapshot(width=width, height=height, donors=(first, second, third))


def _canvas(asset: ManifestAsset, resize: ResizeStep | None, step: str) -> tuple[int, int]:
    if resize is not None:
        return resize.width, resize.height
    return _dimensions(asset, step)


def _donor_pool(
    manifest: Manifest, spec: RecipeSpec, fold_of: Mapping[UUID, Fold], counts: Mapping[UUID, int]
) -> _DonorPool | None:
    """The train images a recipe's composing step reads, or ``None`` for a recipe with none.

    Each distinct content hash of the train fold, held by the first of its
    assets in the manifest's canonical order, whose labels it carries.

    Raises:
        AugmentationTracksUnsupported: a train image is a frame of a sequence.
        AugmentationDonorsInsufficient: an image the recipe augments has fewer
            than three others in the train fold.
    """
    step = next(
        (one for one in spec.steps if isinstance(one, AugmentStep) and one.operation.reads_donors),
        None,
    )
    if step is None:
        return None
    train = [asset for asset in manifest.assets if fold_of.get(asset.asset_id) == "train"]
    held = {asset.asset_id for asset in train}
    sequenced = {one.asset_id for track in manifest.tracks for one in track.observations} | {
        one.asset_id for source in manifest.sources for one in source.occurrences
    }
    framed = sorted(sequenced & held, key=str)
    if framed:
        raise AugmentationTracksUnsupported(
            f"{step.name} composes four train images into one, and {len(framed)} train "
            f"image(s) are frames of a sequence (asset {framed[0]} first), whose track and "
            f"frame identity a composed image cannot keep; export without {step.name}, or "
            "from a release whose train fold holds no sequence frames"
        )
    assets: dict[str, ManifestAsset] = {}
    for asset in train:
        assets.setdefault(asset.content_hash, asset)
    beside = max(len(assets) - 1, 0)
    if any(counts.get(asset.asset_id, 0) for asset in train) and beside < MOSAIC_DONORS:
        raise AugmentationDonorsInsufficient(
            f"{step.name} composes each train image with {MOSAIC_DONORS} other train images, "
            f"and the train fold holds {len(assets)} distinct image(s), so {beside} beside "
            f"each; publish a release whose train fold holds at least {MOSAIC_DONORS + 1} "
            f"distinct images, or export without {step.name}"
        )
    return _DonorPool(step, assets)


def object_snapshot(asset: ManifestAsset, spec: RecipeSpec) -> ObjectSnapshot | None:
    """``asset``'s labels as the step of ``spec`` that reads them sees them, or ``None``.

    ``None`` for a recipe no step of which reads labels. Otherwise the labels
    where the resize left them - where such a step runs, since a recipe
    holding one moves no label before it - each as its bounding box: a box's
    own, the corners of a rotated box, every vertex of a polygon or path,
    every keypoint with a position, a mask's foreground pixels. Only a label
    lying wholly on the canvas is an object: one partly off it is never whole.

    Raises:
        PreprocessingStepUnsupportedGeometry: the resize or the reading step
            cannot carry a geometry the asset holds.
        ExportSourceUnreadable: the canvas size is unknown, because the
            manifest never recorded one and no resize decides it.
    """
    reader = next(
        (
            step
            for step in spec.steps
            if isinstance(step, AugmentStep) and step.operation.reads_labels
        ),
        None,
    )
    if reader is None:
        return None
    resize = next((step for step in spec.steps if isinstance(step, ResizeStep)), None)
    placed = _placed(asset, resize)
    _refuse_unsupported(asset, reader, [geometry for _, geometry in placed.labels])
    width, height = _known_size(placed.width, placed.height, asset, reader.name)
    boxes = (_on_canvas_box(_object_box(geometry), width, height) for _, geometry in placed.labels)
    return ObjectSnapshot(
        width=width, height=height, boxes=tuple(box for box in boxes if box is not None)
    )


def _on_canvas_box(box: ObjectBox | None, width: int, height: int) -> ObjectBox | None:
    """``box`` when it lies wholly on the canvas, clamped of float noise; ``None`` otherwise.

    A label already partly off the image cannot be held whole by any window, so
    it is not an object the step can keep.
    """
    if box is None:
        return None
    left, top, right, bottom = box
    if not (on_canvas(left, top, width, height) and on_canvas(right, bottom, width, height)):
        return None
    return (
        min(max(left, 0.0), width),
        min(max(top, 0.0), height),
        min(max(right, 0.0), width),
        min(max(bottom, 0.0), height),
    )


def _object_box(geometry: Geometry) -> ObjectBox | None:
    match geometry:
        case BboxGeometry():
            right, bottom = geometry.x + geometry.width, geometry.y + geometry.height
            return (geometry.x, geometry.y, right, bottom)
        case ObbGeometry():
            points: list[Point] = list(obb_corners(geometry))
        case PolygonGeometry():
            points = list(geometry.points)
        case KeypointsGeometry() | PolylineGeometry():
            points = (
                list(geometry.points)
                if geometry.visibility is None
                else [
                    point
                    for point, seen in zip(geometry.points, geometry.visibility, strict=True)
                    if seen is not VertexVisibility.UNLABELED
                ]
            )
        case MaskGeometry():
            box = mask_enclosing_box(geometry)
            if box is None:
                return None
            return (box.x, box.y, box.x + box.width, box.y + box.height)
        case ClassificationGeometry() | Polyline3DGeometry() | Cuboid3DGeometry():
            return None
        case _:
            assert_never(geometry)
    if not points:
        return None
    xs, ys = [x for x, _ in points], [y for _, y in points]
    return (min(xs), min(ys), max(xs), max(ys))


def _fold_of(folds: SplitAssignment | None) -> dict[UUID, Fold]:
    if folds is None:
        return {}
    by_asset: dict[UUID, Fold] = {}
    for asset_id in folds.train:
        by_asset[asset_id] = "train"
    for asset_id in folds.val:
        by_asset[asset_id] = "val"
    for asset_id in folds.test:
        by_asset[asset_id] = "test"
    return by_asset


class _Placed(NamedTuple):
    labels: list[tuple[ManifestAnnotation, Geometry]]
    width: int | None
    height: int | None
    dropped: tuple[UUID, ...] = ()
    clipped: tuple[UUID, ...] = ()


def _placed(asset: ManifestAsset, resize: ResizeStep | None) -> _Placed:
    labels = [(annotation, annotation.geometry) for annotation in asset.annotations]
    if resize is None:
        return _Placed(labels, asset.width, asset.height)
    return _resized(asset, resize, labels)


def _base_file(
    asset: ManifestAsset, resize: ResizeStep | None, fold: Fold | None
) -> TransformedFile:
    placed = _placed(asset, resize)
    return TransformedFile(
        asset_id=asset.asset_id,
        content_hash=asset.content_hash,
        variant=0,
        fold=fold,
        width=placed.width,
        height=placed.height,
        annotations=tuple(
            _copied(annotation, geometry, str(annotation.id))
            for annotation, geometry in placed.labels
        ),
        dropped=placed.dropped,
        clipped=placed.clipped,
    )


def _variant_file(
    asset: ManifestAsset,
    resize: ResizeStep | None,
    augments: tuple[AugmentStep, ...],
    plan: VariantPlan,
    donors: _DonorPool | None = None,
) -> TransformedFile:
    variant = plan.variant
    placed = _placed(asset, resize)
    labels = list(placed.labels)
    width, height = placed.width, placed.height
    losses: dict[UUID, AugmentLoss] = {}
    for step in augments:
        geometries = [geometry for _, geometry in labels]
        _refuse_unsupported(asset, step, geometries)
        moves = _any_coordinates(geometries)
        match plan.draw_for(step):
            case HflipDraw():
                if moves:
                    mirror_width = float(_known_width(width, asset, step.name))
                    labels = [(one, _mirrored(geometry, mirror_width)) for one, geometry in labels]
            case VflipDraw():
                if moves:
                    flip_height = float(_known_size(width, height, asset, step.name)[1])
                    labels = [
                        (one, _flipped_vertically(geometry, flip_height))
                        for one, geometry in labels
                    ]
            case Rot90Draw(quarter_turns=turns):
                for _ in range(turns):
                    if moves:
                        turn_width = float(_known_width(width, asset, step.name))
                        labels = [
                            (one, _rotated_once(geometry, turn_width)) for one, geometry in labels
                        ]
                    width, height = height, width
            case RotateDraw(degrees=degrees):
                if moves:
                    width, height = _known_size(width, height, asset, step.name)
                    labels = _turned_labels(labels, step.op, degrees, width, height, losses=losses)
            case (
                TranslateDraw()
                | ZoomDraw()
                | ShearDraw()
                | RandomCropDraw()
                | RandomResizedCropDraw()
                | ObjectSafeCropDraw()
                | PerspectiveDraw()
            ) as spatial:
                if moves or (width is not None and height is not None):
                    width, height = _known_size(width, height, asset, step.name)
                    mapped = spatial_map(spatial, width, height)
                    labels = _mapped_labels(labels, step.op, mapped, losses=losses)
                    width, height = mapped.width, mapped.height
            case MosaicDraw() as mosaic:
                assert plan.mosaic is not None and donors is not None
                sources = [labels]
                for donor in plan.mosaic.donors:
                    held = donors.assets[donor.content_hash]
                    carried = _placed(held, resize).labels
                    _refuse_unsupported(held, step, [geometry for _, geometry in carried])
                    sources.append(carried)
                labels = _mosaic_labels(
                    sources, mosaic, plan.mosaic, step.op, mosaic_visible(step), losses=losses
                )
                width, height = plan.mosaic.width, plan.mosaic.height
            case CoarseDropoutDraw() as dropout:
                if moves:
                    width, height = _known_size(width, height, asset, step.name)
                    labels = _occluded_labels(
                        labels,
                        step.op,
                        dropout_rects(dropout, width, height),
                        (width, height),
                        losses=losses,
                    )
            case (
                BrightnessContrastDraw()
                | HueSaturationDraw()
                | GammaDraw()
                | GrayscaleDraw()
                | ChannelShiftDraw()
                | AutocontrastDraw()
                | GaussianBlurDraw()
                | MotionBlurDraw()
                | NoiseDraw()
                | JpegDraw()
                | DownscaleDraw()
                | ShadowDraw()
                | VignetteDraw()
                | ChromaticAberrationDraw()
            ):
                pass
            case FogDraw():
                _obscured_tags(labels, step.op, losses=losses)
            case unreachable:
                assert_never(unreachable)
    return TransformedFile(
        asset_id=asset.asset_id,
        content_hash=asset.content_hash,
        variant=variant,
        fold="train",
        width=width,
        height=height,
        annotations=tuple(
            _copied(
                annotation,
                geometry,
                f"{annotation.id}-aug{variant}"
                if plan.mosaic is None
                else f"{annotation.id}-mos{variant}-{asset.asset_id}",
            )
            for annotation, geometry in labels
        ),
        dropped=placed.dropped,
        clipped=placed.clipped,
        augment_losses=tuple(losses.values()),
        plan=plan,
    )


def _mosaic_labels(
    sources: Sequence[list[tuple[ManifestAnnotation, Geometry]]],
    draw: MosaicDraw,
    snapshot: MosaicSnapshot,
    op: AugmentOp,
    min_visible: float,
    *,
    losses: dict[UUID, AugmentLoss],
) -> list[tuple[ManifestAnnotation, Geometry]]:
    """Every source's boxes on its tile: scaled exactly as its pixels are, cut at the tile.

    A box is kept when at least ``min_visible`` of its area, scaled onto the
    canvas, lies on its tile, and is then clipped to the tile and reported cut
    if the tile's edge took any of it; otherwise it is dropped.
    """
    kept: list[tuple[ManifestAnnotation, Geometry]] = []
    for tile in draw.tiles:
        source_width, source_height = snapshot.size_of(tile.source)
        scale = (tile.scaled_width / source_width, tile.scaled_height / source_height)
        offset = (float(tile.x - tile.crop_x), float(tile.y - tile.crop_y))
        edges = (tile.x, tile.y, tile.x + tile.width, tile.y + tile.height)
        for annotation, geometry in sources[tile.source]:
            if not isinstance(geometry, BboxGeometry):
                raise AssertionError(f"no mosaic carries a {geometry.type.value}")
            placed = _tiled_box(geometry, scale, offset, edges, min_visible)
            if placed is None:
                losses[annotation.id] = AugmentLoss(
                    annotation_id=annotation.id, op=op, dropped=True
                )
                continue
            box, cut = placed
            if cut:
                losses[annotation.id] = AugmentLoss(
                    annotation_id=annotation.id, op=op, dropped=False
                )
            kept.append((annotation, box))
    return kept


def _tiled_box(
    box: BboxGeometry,
    scale: tuple[float, float],
    offset: tuple[float, float],
    edges: Rect,
    min_visible: float,
) -> tuple[BboxGeometry, bool] | None:
    """``box`` scaled and moved onto its tile and clipped to it, and whether the tile cut it.

    ``None`` when less than ``min_visible`` of its area is left, or a box of
    no area lies off the tile.
    """
    left, top = box.x * scale[0] + offset[0], box.y * scale[1] + offset[1]
    right = (box.x + box.width) * scale[0] + offset[0]
    bottom = (box.y + box.height) * scale[1] + offset[1]
    near_x, near_y, far_x, far_y = edges
    cut = (
        left < near_x - _EDGE_TOLERANCE
        or top < near_y - _EDGE_TOLERANCE
        or right > far_x + _EDGE_TOLERANCE
        or bottom > far_y + _EDGE_TOLERANCE
    )
    kept_left, kept_top = min(max(left, near_x), far_x), min(max(top, near_y), far_y)
    kept_right, kept_bottom = min(max(right, near_x), far_x), min(max(bottom, near_y), far_y)
    full = (right - left) * (bottom - top)
    visible = (kept_right - kept_left) * (kept_bottom - kept_top)
    if full > 0 and (visible <= 0 or visible < min_visible * full):
        return None
    if full <= 0 and cut:
        return None
    kept = BboxGeometry(
        x=kept_left, y=kept_top, width=kept_right - kept_left, height=kept_bottom - kept_top
    )
    return kept, cut


def _turned_labels(
    labels: list[tuple[ManifestAnnotation, Geometry]],
    op: AugmentOp,
    degrees: float,
    width: int,
    height: int,
    *,
    losses: dict[UUID, AugmentLoss],
) -> list[tuple[ManifestAnnotation, Geometry]]:
    turn = rotation_about_centre(width, height, degrees)
    mapped = SpatialMap(turn, width, height, (1.0, radians(degrees)), False)
    # rotate v1 is registered as it was, its splatted masks unchecked for a shared pixel.
    return _mapped_labels(labels, op, mapped, losses=losses, exclusive=False)


def _mapped_labels(
    labels: list[tuple[ManifestAnnotation, Geometry]],
    op: AugmentOp,
    mapped: SpatialMap,
    *,
    losses: dict[UUID, AugmentLoss],
    exclusive: bool = True,
) -> list[tuple[ManifestAnnotation, Geometry]]:
    kept: list[tuple[ManifestAnnotation, Geometry]] = []
    splatted: set[UUID] = set()
    for annotation, geometry in labels:
        if isinstance(geometry, MaskGeometry):
            moved, cut, splat = _mask_carried(
                geometry, mapped.transform, mapped.width, mapped.height
            )
            turned: Geometry | None = moved
            if splat:
                splatted.add(annotation.id)
        else:
            turned, cut = _carried(geometry, mapped)
        if turned is None:
            losses[annotation.id] = AugmentLoss(annotation_id=annotation.id, op=op, dropped=True)
            continue
        if cut and annotation.id not in losses:
            losses[annotation.id] = AugmentLoss(annotation_id=annotation.id, op=op, dropped=False)
        kept.append((annotation, turned))
    if not exclusive or not splatted:
        return kept
    unshared, lost = _unshared(kept, splatted)
    for annotation_id in lost:
        losses[annotation_id] = AugmentLoss(annotation_id=annotation_id, op=op, dropped=True)
    return unshared


def _unshared(
    labels: list[tuple[ManifestAnnotation, Geometry]], splatted: set[UUID]
) -> tuple[list[tuple[ManifestAnnotation, Geometry]], list[UUID]]:
    """The labels with every splatted mask cut down to pixels no other mask of the image holds.

    A resample never gives one output pixel to two masks, since each reads the
    one source pixel under its centre; a mask written as its carried centres
    can land on a pixel another mask holds. That pixel stays the resampled
    mask's, an earlier splat keeps it from a later one, and a splat left with
    nothing is dropped.
    """
    claimed = 0
    for annotation, geometry in labels:
        if isinstance(geometry, MaskGeometry) and annotation.id not in splatted:
            claimed |= int.from_bytes(mask_bitmap(geometry), "big")
    kept: list[tuple[ManifestAnnotation, Geometry]] = []
    lost: list[UUID] = []
    for annotation, geometry in labels:
        if isinstance(geometry, MaskGeometry) and annotation.id in splatted:
            height, width = geometry.size
            total = height * width
            own = int.from_bytes(mask_bitmap(geometry), "big") & ~claimed
            if own == 0:
                lost.append(annotation.id)
                continue
            claimed |= own
            geometry = mask_from_bitmap(own.to_bytes(total, "big"), height=height, width=width)
        kept.append((annotation, geometry))
    return kept, lost


def _occluded_labels(
    labels: list[tuple[ManifestAnnotation, Geometry]],
    op: AugmentOp,
    rects: Sequence[Rect],
    canvas: tuple[int, int],
    *,
    losses: dict[UUID, AugmentLoss],
) -> list[tuple[ManifestAnnotation, Geometry]]:
    kept: list[tuple[ManifestAnnotation, Geometry]] = []
    for annotation, geometry in labels:
        survives, hidden = _occluded(geometry, rects, canvas)
        if not survives:
            losses[annotation.id] = AugmentLoss(annotation_id=annotation.id, op=op, dropped=True)
            continue
        if hidden and annotation.id not in losses:
            losses[annotation.id] = AugmentLoss(annotation_id=annotation.id, op=op, dropped=False)
        kept.append((annotation, geometry))
    return kept


def _obscured_tags(
    labels: list[tuple[ManifestAnnotation, Geometry]],
    op: AugmentOp,
    *,
    losses: dict[UUID, AugmentLoss],
) -> None:
    """Record every image-level tag kept under a haze, whose class may name the weather it hid."""
    for annotation, geometry in labels:
        if isinstance(geometry, ClassificationGeometry) and annotation.id not in losses:
            losses[annotation.id] = AugmentLoss(annotation_id=annotation.id, op=op, dropped=False)


def _occluded(
    geometry: Geometry, rects: Sequence[Rect], canvas: tuple[int, int]
) -> tuple[bool, bool]:
    """Whether a label survives the filled ``rects``, and whether they hid any of it.

    A label is never moved or reshaped: it is kept as it was annotated, or
    dropped. The rules, per geometry:

    - a **box** or **rotated box** is dropped when the rectangles hide more than
      :data:`CROP_KEEP_FRACTION` of its area on the canvas - their union,
      measured exactly, against the part of the label the picture shows -
      and otherwise kept whole and reported hidden in part when they cover any
      of it. Nothing marks which part of a kept label is visible;
    - **keypoints** are kept only wholly visible: a point judged visible, or one
      with no visibility recorded, that a rectangle covers would now be
      occluded, and rewriting a visibility is not something a step does, so the
      annotation is dropped. A point already ``occluded`` or ``unlabeled``
      makes no new claim and never drops one.
    """
    match geometry:
        case BboxGeometry():
            right, bottom = geometry.x + geometry.width, geometry.y + geometry.height
            ring: list[Point] = [
                (geometry.x, geometry.y),
                (right, geometry.y),
                (right, bottom),
                (geometry.x, bottom),
            ]
            return _area_survives(ring, rects, canvas)
        case ObbGeometry():
            return _area_survives(list(obb_corners(geometry)), rects, canvas)
        case KeypointsGeometry():
            judged = (
                geometry.points
                if geometry.visibility is None
                else [
                    point
                    for point, seen in zip(geometry.points, geometry.visibility, strict=True)
                    if seen is VertexVisibility.VISIBLE
                ]
            )
            hidden = any(_in_rect(point, rect) for point in judged for rect in rects)
            return not hidden, hidden
        case _:
            raise AssertionError(f"no occluding step judges a {geometry.type.value}")


def _area_survives(
    ring: list[Point], rects: Sequence[Rect], canvas: tuple[int, int]
) -> tuple[bool, bool]:
    shown = clip_ring(ring, float(canvas[0]), float(canvas[1]))
    area = sum(abs(_ring_area(piece)) for piece in shown)
    covered = sum(_covered_area(piece, rects) for piece in shown)
    if area <= _DEGENERATE_AREA or covered <= _DEGENERATE_AREA:
        return True, False
    return area - covered >= CROP_KEEP_FRACTION * area, True


def _covered_area(ring: list[Point], rects: Sequence[Rect]) -> float:
    """The area of ``ring`` the union of ``rects`` covers, exactly.

    The union is cut into the disjoint cells of the grid every rectangle edge
    draws, so an overlap of two rectangles is never counted twice; the ring is
    clipped to each covered cell the way a crop clips one to the canvas.
    """
    low_x, high_x = min(x for x, _ in ring), max(x for x, _ in ring)
    low_y, high_y = min(y for _, y in ring), max(y for _, y in ring)
    near = [
        rect
        for rect in rects
        if rect[0] < high_x and rect[2] > low_x and rect[1] < high_y and rect[3] > low_y
    ]
    if not near:
        return 0.0
    xs = sorted({edge for rect in near for edge in (rect[0], rect[2])})
    ys = sorted({edge for rect in near for edge in (rect[1], rect[3])})
    covered = 0.0
    for left, right in zip(xs, xs[1:], strict=False):
        for top, bottom in zip(ys, ys[1:], strict=False):
            if not any(
                rect[0] <= left and right <= rect[2] and rect[1] <= top and bottom <= rect[3]
                for rect in near
            ):
                continue
            shifted = [(x - left, y - top) for x, y in ring]
            covered += sum(
                abs(_ring_area(piece))
                for piece in clip_ring(shifted, float(right - left), float(bottom - top))
            )
    return covered


def _in_rect(point: Point, rect: Rect) -> bool:
    x, y = point
    return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]


def _resized(
    asset: ManifestAsset, step: ResizeStep, labels: list[tuple[ManifestAnnotation, Geometry]]
) -> _Placed:
    _refuse_unsupported(asset, step, [geometry for _, geometry in labels])
    if not _any_coordinates([geometry for _, geometry in labels]):
        return _Placed(labels, step.width, step.height)
    source_width, source_height = _dimensions(asset, step.kind)
    if step.strategy is ResizeStrategy.STRETCH:
        scale_x = step.width / source_width
        scale_y = step.height / source_height
        offset_x = offset_y = 0.0
    else:
        fit = canvas_fit(
            source_width,
            source_height,
            strategy=step.strategy,
            target_width=step.width,
            target_height=step.height,
        )
        scale_x = scale_y = fit.scale
        offset_x, offset_y = float(fit.offset_x), float(fit.offset_y)
    placement = Affine(scale_x, 0.0, offset_x, 0.0, scale_y, offset_y)
    kept: list[tuple[ManifestAnnotation, Geometry]] = []
    dropped: list[UUID] = []
    clipped: list[UUID] = []
    splatted: set[UUID] = set()
    for annotation, geometry in labels:
        cut: Geometry | None
        if isinstance(geometry, MaskGeometry):
            cut, was_clipped, splat = _mask_carried(geometry, placement, step.width, step.height)
            if splat:
                splatted.add(annotation.id)
        else:
            moved = _scaled(geometry, scale_x, scale_y, offset_x, offset_y)
            if step.strategy not in CROPPING_STRATEGIES:
                kept.append((annotation, moved))
                continue
            cut, was_clipped = _cropped(moved, float(step.width), float(step.height))
        if cut is None:
            dropped.append(annotation.id)
            continue
        if was_clipped:
            clipped.append(annotation.id)
        kept.append((annotation, cut))
    if splatted:
        kept, lost = _unshared(kept, splatted)
        dropped.extend(lost)
        clipped = [one for one in clipped if one not in lost]
    return _Placed(kept, step.width, step.height, tuple(dropped), tuple(clipped))


def _copied(
    annotation: ManifestAnnotation, geometry: Geometry, identifier: str
) -> TransformedAnnotation:
    return TransformedAnnotation(
        id=identifier,
        label_class=annotation.label_class,
        schema_version=annotation.schema_version,
        geometry=geometry,
        attributes=dict(annotation.attributes),
        provenance=annotation.provenance,
        model_ref=annotation.model_ref,
        confidence=annotation.confidence,
    )


def _refuse_unsupported(
    asset: ManifestAsset, step: ResizeStep | AugmentStep, geometries: Sequence[Geometry]
) -> None:
    for geometry in geometries:
        if geometry.type not in step.supported_geometries:
            raise PreprocessingStepUnsupportedGeometry(
                f"the {step.name!r} step cannot transform a {geometry.type.value} (asset "
                f"{asset.asset_id} carries one). Remove the step, or export a release "
                f"without {geometry.type.value} labels",
                step=step.name,
                geometry=geometry.type.value,
                asset_id=str(asset.asset_id),
            )


def _dimensions(asset: ManifestAsset, step: str) -> tuple[int, int]:
    if asset.width is None or asset.height is None:
        raise ExportSourceUnreadable(
            f"asset {asset.asset_id} (content {asset.content_hash}) records no pixel "
            f"dimensions, and the {step!r} step cannot place its annotations without them; "
            "re-ingest the asset and publish a new release"
        )
    return asset.width, asset.height


def _known_width(width: int | None, asset: ManifestAsset, step: str) -> int:
    if width is None:
        return _dimensions(asset, step)[0]
    return width


def _known_size(
    width: int | None, height: int | None, asset: ManifestAsset, step: str
) -> tuple[int, int]:
    if width is None or height is None:
        return _dimensions(asset, step)
    return width, height


def _any_coordinates(geometries: Sequence[Geometry]) -> bool:
    return any(not isinstance(geometry, ClassificationGeometry) for geometry in geometries)


def _scaled(
    geometry: Geometry, scale_x: float, scale_y: float, offset_x: float, offset_y: float
) -> Geometry:
    match geometry:
        case ClassificationGeometry():
            return geometry
        case BboxGeometry():
            return BboxGeometry(
                x=geometry.x * scale_x + offset_x,
                y=geometry.y * scale_y + offset_y,
                width=geometry.width * scale_x,
                height=geometry.height * scale_y,
            )
        case ObbGeometry():
            if scale_x != scale_y:
                raise AssertionError("no step scales a rotated box's axes apart")
            return ObbGeometry(
                cx=geometry.cx * scale_x + offset_x,
                cy=geometry.cy * scale_y + offset_y,
                width=geometry.width * scale_x,
                height=geometry.height * scale_x,
                angle=geometry.angle,
            )
        case PolygonGeometry():
            return PolygonGeometry(
                points=[
                    (x * scale_x + offset_x, y * scale_y + offset_y) for x, y in geometry.points
                ]
            )
        case PolylineGeometry() | KeypointsGeometry():
            return geometry.through(
                [(x * scale_x + offset_x, y * scale_y + offset_y) for x, y in geometry.points]
            )
        case Polyline3DGeometry() | Cuboid3DGeometry():
            raise _unreachable_3d(geometry)
        case MaskGeometry():
            raise AssertionError("no resize step transforms a mask")
        case _:
            assert_never(geometry)


def _cropped(geometry: Geometry, width: float, height: float) -> tuple[Geometry | None, bool]:
    """The label as the ``width × height`` canvas keeps it, and whether it was cut.

    A box is clipped to the canvas. A polygon is clipped to it too, and when
    the cut leaves several separate pieces only the largest by area is kept.
    Either is dropped — ``None`` — when nothing is left on the canvas or what
    is left is less than :data:`CROP_KEEP_FRACTION` of its area before the cut.
    A label wholly on the canvas comes back as it was, uncut. Classification
    has no coordinates and always passes; every other geometry is refused by
    the cropping strategies' ``supported_geometries`` before it gets here.
    """
    match geometry:
        case ClassificationGeometry():
            return geometry, False
        case BboxGeometry():
            return _cropped_box(geometry, width, height)
        case PolygonGeometry():
            return _cropped_polygon(geometry, width, height)
        case (
            ObbGeometry()
            | PolylineGeometry()
            | KeypointsGeometry()
            | Polyline3DGeometry()
            | Cuboid3DGeometry()
            | MaskGeometry()
        ):
            raise AssertionError(f"no cropping resize transforms a {geometry.type.value}")
        case _:
            assert_never(geometry)


def on_canvas(x: float, y: float, width: float, height: float) -> bool:
    """Whether a point is on the canvas or its edge, float noise aside."""
    return (
        -_EDGE_TOLERANCE <= x <= width + _EDGE_TOLERANCE
        and -_EDGE_TOLERANCE <= y <= height + _EDGE_TOLERANCE
    )


def _cropped_box(
    box: BboxGeometry, width: float, height: float
) -> tuple[BboxGeometry | None, bool]:
    right, bottom = box.x + box.width, box.y + box.height
    if on_canvas(box.x, box.y, width, height) and on_canvas(right, bottom, width, height):
        return box, False
    left, top = max(box.x, 0.0), max(box.y, 0.0)
    right, bottom = min(right, width), min(bottom, height)
    if right <= left or bottom <= top:
        return None, True
    if (right - left) * (bottom - top) < CROP_KEEP_FRACTION * box.width * box.height:
        return None, True
    return BboxGeometry(x=left, y=top, width=right - left, height=bottom - top), True


def _cropped_polygon(
    polygon: PolygonGeometry, width: float, height: float
) -> tuple[PolygonGeometry | None, bool]:
    if all(on_canvas(x, y, width, height) for x, y in polygon.points):
        return polygon, False
    pieces = [
        (area, piece)
        for piece in clip_ring(list(polygon.points), width, height)
        if (area := _even_odd_area(piece)) > _DEGENERATE_AREA
    ]
    if not pieces:
        return None, True
    area, largest = max(pieces, key=lambda sized: sized[0])
    if area < CROP_KEEP_FRACTION * _even_odd_area(polygon.points):
        return None, True
    return PolygonGeometry(points=largest), True


def _even_odd_area(points: Sequence[Point]) -> float:
    return covered_area(points, shoelace=abs(_ring_area(points)))


def _ring_area(points: Sequence[Point]) -> float:
    """The signed shoelace area of a ring: positive when counter-clockwise in y-up axes."""
    return 0.5 * sum(
        x0 * y1 - x1 * y0
        for (x0, y0), (x1, y1) in zip(points, [*points[1:], points[0]], strict=True)
    )


def clip_ring(points: list[Point], width: float, height: float) -> list[list[Point]]:
    """The separate pieces of a ring that lie on the ``width × height`` canvas.

    The ring is split against each canvas edge in turn. Each split pairs the
    places the ring crosses that edge in order along it, which is what keeps
    two pieces of a concave ring apart rather than joining them along the
    edge the way a single Sutherland–Hodgman pass does. A run of vertices
    along a canvas edge is reduced to its two ends, which removes the zero-area
    spike a source edge lying on the canvas edge would leave. Pieces without
    three distinct points are left out.
    """
    rings = [points]
    edges = ((0, 0.0, True), (0, width, False), (1, 0.0, True), (1, height, False))
    for axis, bound, keep_above in edges:
        rings = [piece for ring in rings for piece in _split(ring, axis, bound, keep_above)]
    pieces = (_edge_runs_ended(_distinct(ring), edges) for ring in rings)
    return [ring for ring in pieces if len(ring) >= 3]


def _edge_runs_ended(ring: list[Point], edges: Sequence[tuple[int, float, bool]]) -> list[Point]:
    """The ring without any vertex whose neighbours lie on the same canvas edge with it."""
    ring = list(ring)
    removed = True
    while removed and len(ring) >= 3:
        removed = False
        for index, point in enumerate(ring):
            before, after = ring[index - 1], ring[(index + 1) % len(ring)]
            if any(before[axis] == point[axis] == after[axis] == bound for axis, bound, _ in edges):
                del ring[index]
                removed = True
                break
    return _distinct(ring)


def _split(ring: list[Point], axis: int, bound: float, keep_above: bool) -> list[list[Point]]:
    def inside(point: Point) -> float:
        distance = point[axis] - bound
        return distance if keep_above else -distance

    values = [inside(point) for point in ring]
    if all(value >= 0 for value in values):
        return [ring]
    if all(value <= 0 for value in values):
        return []
    start = next(index for index, value in enumerate(values) if value < 0)
    ring = ring[start:] + ring[:start]
    values = values[start:] + values[:start]

    def crossing(p: Point, q: Point, vp: float, vq: float) -> Point:
        if vp == 0:
            return p
        if vq == 0:
            return q
        t = vp / (vp - vq)
        along = p[1 - axis] + t * (q[1 - axis] - p[1 - axis])
        return (bound, along) if axis == 0 else (along, bound)

    chains: list[list[Point]] = []
    current: list[Point] = []
    for index, (p, vp) in enumerate(zip(ring, values, strict=True)):
        q, vq = ring[(index + 1) % len(ring)], values[(index + 1) % len(ring)]
        if vp < 0:
            if vq >= 0:
                current = [crossing(p, q, vp, vq)]
            continue
        current.append(p)
        if vq < 0:
            current.append(crossing(p, q, vp, vq))
            chains.append(current)
    # A chain that only touches the edge encloses nothing on this side of it.
    chains = [chain for chain in chains if any(inside(point) > 0 for point in chain)]
    if not chains:
        return []
    return _joined(chains, axis) or [[point for chain in chains for point in chain]]


def _joined(chains: list[list[Point]], axis: int) -> list[list[Point]] | None:
    """Close each chain onto the next along the edge, or ``None`` if they do not pair.

    Along the edge, the ring's entries and exits alternate in a fixed order
    for a simple ring, and each consecutive (entry, exit) pair bounds one
    stretch of the edge inside the ring; a chain's exit joins the entry it is
    paired with. A ring that touches itself on the edge, or crosses itself,
    can break that order, and the caller then falls back to one ring.
    """
    events = sorted(
        [(chain[0][1 - axis], 0, index) for index, chain in enumerate(chains)]
        + [(chain[-1][1 - axis], 1, index) for index, chain in enumerate(chains)],
        key=lambda event: event[0],
    )
    ordered: list[tuple[float, int, int]] = []
    expected = events[0][1]
    while events:
        tied = [event for event in events if event[0] == events[0][0]]
        chosen = next((event for event in tied if event[1] == expected), tied[0])
        events.remove(chosen)
        ordered.append(chosen)
        expected = 1 - chosen[1]
    following: dict[int, int] = {}
    for opening, closing in zip(ordered[::2], ordered[1::2], strict=True):
        if opening[1] == closing[1]:
            return None
        exit_event, entry_event = (opening, closing) if opening[1] == 1 else (closing, opening)
        following[exit_event[2]] = entry_event[2]
    rings: list[list[Point]] = []
    seen: set[int] = set()
    for first in range(len(chains)):
        if first in seen:
            continue
        ring: list[Point] = []
        index = first
        while index not in seen:
            seen.add(index)
            ring.extend(chains[index])
            index = following[index]
        if index != first:
            return None
        rings.append(ring)
    return rings


def _distinct(ring: list[Point]) -> list[Point]:
    kept: list[Point] = []
    for point in ring:
        if not kept or point != kept[-1]:
            kept.append(point)
    while len(kept) > 1 and kept[0] == kept[-1]:
        kept.pop()
    return kept


def _mirrored(geometry: Geometry, width: float) -> Geometry:
    match geometry:
        case ClassificationGeometry():
            return geometry
        case BboxGeometry():
            return BboxGeometry(
                x=width - geometry.x - geometry.width,
                y=geometry.y,
                width=geometry.width,
                height=geometry.height,
            )
        case ObbGeometry():
            return ObbGeometry(
                cx=width - geometry.cx,
                cy=geometry.cy,
                width=geometry.width,
                height=geometry.height,
                angle=-geometry.angle,
            )
        case PolygonGeometry():
            return PolygonGeometry(points=[(width - x, y) for x, y in geometry.points])
        case PolylineGeometry() | KeypointsGeometry():
            return geometry.through([(width - x, y) for x, y in geometry.points])
        case MaskGeometry():
            return mask_mirrored(geometry)
        case Polyline3DGeometry() | Cuboid3DGeometry():
            raise _unreachable_3d(geometry)
        case _:
            assert_never(geometry)


def _rotated_once(geometry: Geometry, width: float) -> Geometry:
    """One counter-clockwise quarter turn: ``(x, y)`` lands at ``(y, W - x)``.

    Counter-clockwise because that is what the pixel side's ``ROTATE_90``
    means, and the two must turn the same way. A box's corners rotate and the
    result is rebuilt axis-aligned, which is exact at a quarter turn. A rotated
    box's centre moves the same way and its width side turns from ``angle`` to
    ``angle - pi/2``. A mask's pixels turn the same way, exactly, and its size
    swaps.
    """
    match geometry:
        case ClassificationGeometry():
            return geometry
        case BboxGeometry():
            return BboxGeometry(
                x=geometry.y,
                y=width - geometry.x - geometry.width,
                width=geometry.height,
                height=geometry.width,
            )
        case ObbGeometry():
            return ObbGeometry(
                cx=geometry.cy,
                cy=width - geometry.cx,
                width=geometry.width,
                height=geometry.height,
                angle=geometry.angle - pi / 2,
            )
        case PolygonGeometry():
            return PolygonGeometry(points=[(y, width - x) for x, y in geometry.points])
        case PolylineGeometry() | KeypointsGeometry():
            return geometry.through([(y, width - x) for x, y in geometry.points])
        case MaskGeometry():
            return mask_rotated_once(geometry)
        case Polyline3DGeometry() | Cuboid3DGeometry():
            raise _unreachable_3d(geometry)
        case _:
            assert_never(geometry)


def _flipped_vertically(geometry: Geometry, height: float) -> Geometry:
    """The mirror top to bottom: ``(x, y)`` lands at ``(x, H - y)``, exactly.

    A rotated box's centre moves the same way and its width side's direction
    ``(cos a, sin a)`` becomes ``(cos a, -sin a)``, so ``angle`` becomes
    ``-angle``. A mask's rows reverse, exactly.
    """
    match geometry:
        case ClassificationGeometry():
            return geometry
        case BboxGeometry():
            return BboxGeometry(
                x=geometry.x,
                y=height - geometry.y - geometry.height,
                width=geometry.width,
                height=geometry.height,
            )
        case ObbGeometry():
            return ObbGeometry(
                cx=geometry.cx,
                cy=height - geometry.cy,
                width=geometry.width,
                height=geometry.height,
                angle=-geometry.angle,
            )
        case PolygonGeometry():
            return PolygonGeometry(points=[(x, height - y) for x, y in geometry.points])
        case PolylineGeometry() | KeypointsGeometry():
            return geometry.through([(x, height - y) for x, y in geometry.points])
        case MaskGeometry():
            return mask_flipped_vertically(geometry)
        case Polyline3DGeometry() | Cuboid3DGeometry():
            raise _unreachable_3d(geometry)
        case _:
            assert_never(geometry)


def _carried(geometry: Geometry, mapped: SpatialMap) -> tuple[Geometry | None, bool]:
    """One label through an affine or projective map of the canvas, and whether the map cut it.

    ``None`` means the map cut the label away. Every spatial step after the
    quarter turn and the flips - a turn, a move, a zoom, a shear, a crop, a
    perspective warp - is one :class:`SpatialMap`, and the rules are the same
    for each, per geometry (a perspective warp declares no box of either kind):

    - a **box** maps its four corners and is refitted to the axis-aligned box
      holding them — exact for a move, a zoom and a crop, looser than the
      object for a turn or a shear, which is the operation's declared cost and
      not counted as a cut — then clipped to the canvas like a cropping resize
      clips one: cut when the refitted box leaves the canvas, dropped when less
      than :data:`CROP_KEEP_FRACTION` of it is left;
    - a **rotated box** maps exactly — centre moved, sides scaled by the map's
      one factor, ``angle`` minus its turn — and is kept only whole: a rotated
      rectangle cut by the canvas edge is no longer a rectangle, so one with a
      corner off the canvas is dropped. A map that is not a similarity never
      reaches one: its step does not declare the geometry;
    - a **polygon** maps its vertices, exact under a projective map too, which
      keeps every edge straight, and is clipped to the canvas as a crop
      clips one: of several pieces the largest is kept, and it is dropped when
      that piece is less than :data:`CROP_KEEP_FRACTION` of the mapped polygon;
    - **keypoints** and a **polyline** map exactly, in their own order, and are
      kept only whole: a point carried off the canvas keeps its slot, and
      nothing in the map can say whether it became occluded or unlabeled, nor
      which piece of a cut path is the lane, so the annotation is dropped. A
      point marked ``unlabeled`` has no position to lose and never drops one,
      and every visibility is carried as it was;
    - a **mask** is resampled nearest-neighbour onto the output canvas, so it
      stays one label's pixels, its uncovered pixels background. What the map
      cuts is judged by the foreground pixels' own centres, never by the
      resampled area: it is cut when one is carried off the canvas and dropped
      when fewer than :data:`CROP_KEEP_FRACTION` of them stay on it. A mask
      whose resample lights nothing although its centres stay on the canvas — a
      lone pixel between two sample points — is written as the pixels under its
      carried centres instead.

    Every coordinate kept lies on the canvas: float noise within
    :data:`_EDGE_TOLERANCE` of an edge is clamped onto it.
    """
    turn, width, height = mapped.transform, float(mapped.width), float(mapped.height)
    match geometry:
        case ClassificationGeometry():
            return geometry, False
        case BboxGeometry():
            return _turned_box(geometry, turn, width, height)
        case ObbGeometry():
            if mapped.similarity is None:
                raise AssertionError("no step that shears or stretches transforms a rotated box")
            scale, radians_turned = mapped.similarity
            cx, cy = turn((geometry.cx, geometry.cy))
            turned = ObbGeometry(
                cx=cx,
                cy=cy,
                width=geometry.width * scale,
                height=geometry.height * scale,
                angle=geometry.angle - radians_turned,
            )
            if all(on_canvas(x, y, width, height) for x, y in obb_corners(turned)):
                return turned, False
            return None, True
        case PolygonGeometry():
            moved = PolygonGeometry(points=[turn(point) for point in geometry.points])
            cut_polygon, was_cut = _cropped_polygon(moved, width, height)
            if cut_polygon is None:
                return None, True
            return PolygonGeometry(points=_clamped(cut_polygon.points, width, height)), was_cut
        case KeypointsGeometry() | PolylineGeometry():
            points = [turn(point) for point in geometry.points]
            judged = (
                points
                if geometry.visibility is None
                else [
                    point
                    for point, seen in zip(points, geometry.visibility, strict=True)
                    if seen is not VertexVisibility.UNLABELED
                ]
            )
            if not all(on_canvas(x, y, width, height) for x, y in judged):
                return None, True
            return geometry.through(_clamped(points, width, height)), False
        case MaskGeometry():
            moved_mask, mask_cut, _ = _mask_carried(geometry, turn, mapped.width, mapped.height)
            return moved_mask, mask_cut
        case Polyline3DGeometry() | Cuboid3DGeometry():
            raise _unreachable_3d(geometry)
        case _:
            assert_never(geometry)


def _mask_carried(
    geometry: MaskGeometry, transform: PlaneMap, width: int, height: int
) -> tuple[MaskGeometry | None, bool, bool]:
    """The mask through ``transform``, whether it was cut, and whether it is its carried centres."""
    before = mask_area(geometry)
    carried, off = mask_centres_carried(geometry, transform, height=height, width=width)
    if before - off < CROP_KEEP_FRACTION * before:
        return None, True, False
    moved = mask_transformed(geometry, transform, height=height, width=width)
    if mask_area(moved) == 0 and before > off:
        return carried, off > 0, True
    return moved, off > 0, False


def _turned_box(
    box: BboxGeometry, turn: PlaneMap, width: float, height: float
) -> tuple[BboxGeometry | None, bool]:
    corners = [
        turn(corner)
        for corner in (
            (box.x, box.y),
            (box.x + box.width, box.y),
            (box.x + box.width, box.y + box.height),
            (box.x, box.y + box.height),
        )
    ]
    left, right = min(x for x, _ in corners), max(x for x, _ in corners)
    top, bottom = min(y for _, y in corners), max(y for _, y in corners)
    cut = not (on_canvas(left, top, width, height) and on_canvas(right, bottom, width, height))
    full = (right - left) * (bottom - top)
    left, top = max(left, 0.0), max(top, 0.0)
    right, bottom = min(right, width), min(bottom, height)
    if right <= left or bottom <= top:
        return None, True
    if cut and (right - left) * (bottom - top) < CROP_KEEP_FRACTION * full:
        return None, True
    return BboxGeometry(x=left, y=top, width=right - left, height=bottom - top), cut


def _clamped(points: Sequence[Point], width: float, height: float) -> list[Point]:
    return [(min(max(x, 0.0), width), min(max(y, 0.0), height)) for x, y in points]


def _unreachable_3d(geometry: Polyline3DGeometry | Cuboid3DGeometry) -> AssertionError:
    # The step tables keep every 3D type out of a pixel-moving step and
    # `fit_within` passes them by, so reaching this means a caller and the
    # arithmetic disagree about which coordinates are pixels.
    return AssertionError(f"no pixel-moving step transforms a {geometry.type.value}")


def variant_content_hash(
    content_hash: str, variant: int, objects: str | None = None, mosaic: str | None = None
) -> str:
    """The key an exported file is read and named under.

    Variant 0 is the source hash itself, so a base image keeps its
    original-hash-derived name; variant ``k`` is ``"{hash}-aug{k}"``, which is
    both the name on disk and what the export's content reader resolves. A
    variant whose plan read the labels passes ``objects``, its snapshot's
    digest, and is ``"{hash}-obj{digest}-aug{k}"``; one composed with other
    images passes ``mosaic``, its donors' digest, and is
    ``"{hash}-mos{digest}-aug{k}"``.
    """
    if variant == 0:
        return content_hash
    if objects is not None:
        return f"{content_hash}{OBJECTS_MARKER}{objects}{VARIANT_MARKER}{variant}"
    if mosaic is not None:
        return f"{content_hash}{MOSAIC_MARKER}{mosaic}{VARIANT_MARKER}{variant}"
    return f"{content_hash}{VARIANT_MARKER}{variant}"


def source_of_content_hash(key: str) -> tuple[str, int]:
    """The source hash and variant index a content key was built from."""
    head, marker, tail = key.rpartition(VARIANT_MARKER)
    if not (marker and tail.isdigit()):
        return key, 0
    for tag_marker in (OBJECTS_MARKER, MOSAIC_MARKER):
        source, tagged, tag = head.rpartition(tag_marker)
        if tagged and tag and all(c in "0123456789abcdef" for c in tag):
            return source, int(tail)
    return head, int(tail)


def plugin_manifest(
    manifest: Manifest,
    view: TransformedView,
    depths: Mapping[str, ManifestDepth] | None = None,
) -> Manifest:
    """The view as the manifest a plugin is handed: one asset per file to write.

    The port speaks manifests and content hashes and has no word for a variant,
    so each transformed file becomes a manifest asset. Its ``asset_id`` stays
    the source's — which is what keeps a variant in its source's fold when the
    plugin recomputes folds — and its ``content_hash`` is
    :func:`variant_content_hash`, distinct per variant so the plugin names and
    reads each file on its own. ``uri`` and ``group_label`` are copied from the
    source; ``width`` and ``height`` are the transformed size. Classes stay the manifest's. A file
    still carrying a 3D label carries its source's calibration, which only a
    step that leaves the pixels where they are lets through. Tracks keep only
    the observations whose annotation a variant-0 file still carries, and sources
    the occurrences of the assets it still holds. ``depths`` holds each file's
    depth map by its key, already carried through the recipe; a file it does
    not name is handed without one.
    """
    sources = {asset.asset_id: asset for asset in manifest.assets}
    assets = tuple(
        ManifestAsset(
            asset_id=file.asset_id,
            content_hash=file.key,
            uri=sources[file.asset_id].uri,
            width=file.width,
            height=file.height,
            annotations=tuple(
                _manifest_annotation(annotation, file.variant) for annotation in file.annotations
            ),
            calibration=(
                sources[file.asset_id].calibration
                if any(
                    geometry_needs_calibration(a.geometry, modality=sources[file.asset_id].modality)
                    for a in file.annotations
                )
                else None
            ),
            group_label=sources[file.asset_id].group_label,
            depth=None if depths is None else depths.get(file.key),
        )
        for file in view.files
    )
    return manifest_within(manifest, assets)


def _manifest_annotation(annotation: TransformedAnnotation, variant: int) -> ManifestAnnotation:
    return ManifestAnnotation(
        id=UUID(annotation.id) if variant == 0 else uuid5(VARIANT_ID_NAMESPACE, annotation.id),
        label_class=annotation.label_class,
        schema_version=annotation.schema_version,
        geometry=annotation.geometry,
        attributes=dict(annotation.attributes),
        provenance=annotation.provenance,
        model_ref=annotation.model_ref,
        confidence=annotation.confidence,
    )


def fit_within(file: TransformedFile, max_edge: int) -> TransformedFile:
    """The file scaled so its longer edge is at most ``max_edge``, aspect kept.

    A preview's size cap, applied as the stretch arithmetic the export uses so
    the annotations land where a resize driver asked for the same size would
    put the pixels. A file already within the cap, or one with no recorded
    size, is returned as it is. A 3D label is in metres, not pixels, so the
    cap leaves it as it is too. A rotated box is scaled by the cap's one
    ratio on both axes, so it stays a rectangle; the rounding of the capped
    size can leave it under half a pixel from the pixels on the short axis. A
    mask is resampled to the capped size nearest-neighbour, which is lossy and
    is why no export resize carries one.
    """
    if file.width is None or file.height is None or max(file.width, file.height) <= max_edge:
        return file
    scale = max_edge / max(file.width, file.height)
    width, height = max(1, round(file.width * scale)), max(1, round(file.height * scale))
    return file.model_copy(
        update={
            "width": width,
            "height": height,
            "annotations": tuple(
                annotation
                if GeometryType(annotation.geometry.type) in THREE_D
                else annotation.model_copy(
                    update={
                        "geometry": mask_resampled(annotation.geometry, height=height, width=width)
                        if isinstance(annotation.geometry, MaskGeometry)
                        else _scaled(annotation.geometry, scale, scale, 0.0, 0.0)
                        if isinstance(annotation.geometry, ObbGeometry)
                        else _scaled(
                            annotation.geometry, width / file.width, height / file.height, 0.0, 0.0
                        )
                    }
                )
                for annotation in file.annotations
            ),
        }
    )
