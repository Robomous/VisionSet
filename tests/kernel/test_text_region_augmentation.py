"""A text region is augmented only by what cannot falsify its transcription."""

from __future__ import annotations

from uuid import uuid4

import pytest

from visionset.kernel.domain import (
    Attribute,
    AugmentationResolution,
    AugmentOp,
    AugmentStep,
    BboxGeometry,
    CarriedExport,
    CarriedLabels,
    CarriedModality,
    GeometryType,
    LabelClass,
    LabelKind,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    ObbGeometry,
    PolygonGeometry,
    ReasonCode,
    RecipeSpec,
    SplitAssignment,
    TextSpec,
    Verdict,
    augmentation_matrix,
    carried_by,
    resolve_augmentation,
    transform_manifest,
)

WORD = LabelClass(
    name="word",
    geometries=(GeometryType.BBOX, GeometryType.OBB, GeometryType.POLYGON),
    attributes=(
        Attribute(name="text", kind="string"),
        Attribute(name="legible", kind="boolean"),
    ),
    text=TextSpec(transcription="text", legibility="legible"),
)
SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))

FALSIFYING = (
    AugmentOp.HFLIP,
    AugmentOp.VFLIP,
    AugmentOp.ROT90,
    AugmentOp.ROTATE,
    AugmentOp.COARSE_DROPOUT,
)
HARMLESS = (
    AugmentOp.BRIGHTNESS_CONTRAST,
    AugmentOp.GAUSSIAN_BLUR,
    AugmentOp.NOISE,
    AugmentOp.JPEG,
    AugmentOp.TRANSLATE,
    AugmentOp.ZOOM,
)


def _carried(*labels: tuple[str, GeometryType, bool]) -> CarriedExport:
    return CarriedExport(
        split=True,
        modalities=(CarriedModality(modality="image", assets=2, augmented=2),),
        labels=tuple(
            CarriedLabels(
                label_class=name,
                geometry=geometry,
                modality="image",
                annotations=2,
                augmented=2,
                text=text,
            )
            for name, geometry, text in labels
        ),
    )


def _resolve(*ops: AugmentOp, carried: CarriedExport) -> AugmentationResolution:
    recipe = RecipeSpec(
        target=None, steps=tuple(AugmentStep(op=op) for op in ops), variants_per_asset=1
    )
    return resolve_augmentation(recipe, carried)


@pytest.mark.parametrize("geometry", [GeometryType.BBOX, GeometryType.OBB, GeometryType.POLYGON])
@pytest.mark.parametrize("op", FALSIFYING)
def test_an_operation_that_mirrors_turns_or_hides_is_refused_over_a_text_class(
    op: AugmentOp, geometry: GeometryType
) -> None:
    resolution = _resolve(op, carried=_carried(("word", geometry, True)))

    (entry,) = [one for one in resolution.refusals() if one.label_class == "word"]
    assert ReasonCode.SEMANTICS_UNREPRESENTABLE in entry.reasons
    assert "falsify the transcription" in entry.message


@pytest.mark.parametrize("op", FALSIFYING)
def test_the_same_operation_runs_over_a_plain_class_of_that_geometry(op: AugmentOp) -> None:
    resolution = _resolve(op, carried=_carried(("sign", GeometryType.BBOX, False)))

    assert ReasonCode.SEMANTICS_UNREPRESENTABLE not in resolution.reasons()


@pytest.mark.parametrize("op", HARMLESS)
def test_an_operation_that_cannot_falsify_runs_over_a_text_class(op: AugmentOp) -> None:
    resolution = _resolve(op, carried=_carried(("word", GeometryType.BBOX, True)))

    assert not resolution.refusals()


def test_a_recipe_mixing_both_is_refused_for_the_text_class_alone() -> None:
    resolution = _resolve(
        AugmentOp.HFLIP,
        AugmentOp.NOISE,
        carried=_carried(("word", GeometryType.BBOX, True), ("sign", GeometryType.BBOX, False)),
    )

    assert [(one.step, one.label_class) for one in resolution.refusals()] == [("hflip", "word")]


def test_a_cutting_operation_over_text_asks_for_consent_like_any_region() -> None:
    resolution = _resolve(AugmentOp.TRANSLATE, carried=_carried(("word", GeometryType.OBB, True)))

    (entry,) = resolution.entries
    assert entry.verdict is Verdict.CONDITIONAL


def test_the_published_text_row_is_the_box_row_with_falsifying_operations_refused() -> None:
    cells = {(one.kind, one.op): one for one in augmentation_matrix()}

    for op in FALSIFYING:
        cell = cells[LabelKind.TEXT, op.value]
        assert cell.verdict is Verdict.REFUSED
        assert ReasonCode.SEMANTICS_UNREPRESENTABLE in cell.reasons
    for op in HARMLESS:
        assert cells[LabelKind.TEXT, op.value].reasons == cells[LabelKind.BBOX, op.value].reasons
        assert cells[LabelKind.TEXT, op.value].verdict is not Verdict.REFUSED


def _manifest(geometry: BboxGeometry | ObbGeometry | PolygonGeometry) -> Manifest:
    asset = ManifestAsset(
        asset_id=uuid4(),
        content_hash="ab" * 32,
        uri="/img/ab.png",
        width=200,
        height=100,
        annotations=(
            ManifestAnnotation(
                id=uuid4(),
                label_class="word",
                schema_version=1,
                geometry=geometry,
                attributes={"text": "STOP", "legible": True},
                provenance="human",
            ),
        ),
    )
    return Manifest(schema_version=1, classes=(WORD,), assets=(asset,))


@pytest.mark.parametrize(
    "geometry",
    [
        BboxGeometry(x=40, y=30, width=60, height=20),
        ObbGeometry(cx=70, cy=40, width=60, height=20, angle=0.2),
        PolygonGeometry(points=[(40.0, 30.0), (100.0, 32.0), (98.0, 52.0), (41.0, 50.0)]),
    ],
)
@pytest.mark.parametrize("op", [AugmentOp.NOISE, AugmentOp.TRANSLATE])
def test_a_variant_keeps_the_transcription_legibility_and_asset_of_its_source(
    op: AugmentOp, geometry: BboxGeometry | ObbGeometry | PolygonGeometry
) -> None:
    manifest = _manifest(geometry)
    (source,) = manifest.assets
    recipe = RecipeSpec(target=None, steps=(AugmentStep(op=op),), variants_per_asset=2)
    assert carried_by(manifest, SplitAssignment(train=(source.asset_id,))).labels[0].text

    files = transform_manifest(manifest, recipe, SplitAssignment(train=(source.asset_id,)))

    variants = [one for one in files.files if one.variant > 0]
    assert len(variants) == 2
    for variant in variants:
        assert variant.asset_id == source.asset_id
        assert variant.annotations
        for annotation in variant.annotations:
            assert annotation.label_class == "word"
            assert annotation.attributes == {"text": "STOP", "legible": True}
            assert annotation.geometry.type == geometry.type
