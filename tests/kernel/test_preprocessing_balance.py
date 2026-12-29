"""Class balancing: per-image variant counts planned from the manifest and the spec alone."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    AugmentOp,
    AugmentStep,
    BalancePolicy,
    BboxGeometry,
    ClassBalance,
    ClassificationGeometry,
    Geometry,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    RecipeSpec,
    SplitAssignment,
    canonical_bytes,
    plan_balance,
    recipe_hash,
    transform_manifest,
    variant_counts,
)
from visionset.kernel.services.release_service import _balanced_over, _variant_counts

BOX = BboxGeometry(x=10.0, y=20.0, width=30.0, height=40.0)


def _asset(content_hash: str, *classes: str, geometry: Geometry = BOX) -> ManifestAsset:
    return ManifestAsset(
        asset_id=uuid4(),
        content_hash=content_hash,
        uri=f"/img/{content_hash}.jpg",
        width=100,
        height=200,
        annotations=tuple(
            ManifestAnnotation(
                id=uuid4(),
                label_class=name,
                schema_version=1,
                geometry=geometry,
                provenance="human",
            )
            for name in classes
        ),
    )


CAR3 = _asset("a1", "car", "car", "car")
CAR2 = _asset("a2", "car", "car")
MIXED = _asset("a3", "person", "car")
PERSON = _asset("a4", "person")
HELD_OUT = _asset("a5", *["person"] * 5)
EMPTY = _asset("a6")
TRAIN = (CAR3, CAR2, MIXED, PERSON, EMPTY)
FOLDS = SplitAssignment(train=tuple(a.asset_id for a in TRAIN), val=(HELD_OUT.asset_id,))
MANIFEST = Manifest(
    schema_version=1,
    classes=tuple(
        LabelClass(name=name, geometries=("bbox",)) for name in ("car", "person", "bike")
    ),
    assets=(*TRAIN, HELD_OUT),
)


def _spec(balance: ClassBalance | None, variants: int = 4) -> RecipeSpec:
    return RecipeSpec(
        target=None,
        steps=(AugmentStep(op=AugmentOp.HFLIP),),
        variants_per_asset=variants,
        balance=balance,
    )


def _counts(spec: RecipeSpec, manifest: Manifest = MANIFEST) -> dict[UUID, int]:
    return dict(variant_counts(manifest, spec, FOLDS))


def _classes(spec: RecipeSpec) -> dict[str, tuple[int, int, int | None]]:
    plan = plan_balance(MANIFEST, spec, FOLDS)
    assert plan is not None
    return {one.label_class: (one.before, one.after, one.target) for one in plan.report.classes}


UNIFORM = ClassBalance(policy=BalancePolicy.UNIFORM)


def test_uniform_raises_the_rare_class_through_the_images_it_drives() -> None:
    spec = _spec(UNIFORM)
    assert _counts(spec) == {MIXED.asset_id: 2, PERSON.asset_id: 2}
    plan = plan_balance(MANIFEST, spec, FOLDS)
    assert plan is not None
    assert (plan.report.variants, plan.report.images) == (4, 2)


def test_co_occurring_classes_are_inflated_and_reported() -> None:
    assert _classes(_spec(UNIFORM)) == {
        "car": (6, 8, 6),
        "person": (2, 6, 6),
        "bike": (0, 0, 6),
    }


def test_an_absent_class_gains_nothing_and_is_reported() -> None:
    spec = _spec(ClassBalance(policy=BalancePolicy.CLASS_TARGET, targets={"bike": 5, "person": 3}))
    assert _counts(spec) == {MIXED.asset_id: 1}
    classes = _classes(spec)
    assert classes["bike"] == (0, 0, 5)
    assert classes["person"] == (2, 3, 3)
    assert classes["car"] == (6, 7, None)


def test_variants_per_asset_caps_each_image_and_max_variants_the_export() -> None:
    assert _counts(_spec(UNIFORM, variants=1)) == {MIXED.asset_id: 1, PERSON.asset_id: 1}
    capped = ClassBalance(policy=BalancePolicy.UNIFORM, max_variants=1)
    assert _counts(_spec(capped)) == {MIXED.asset_id: 1}
    assert _classes(_spec(capped))["person"] == (2, 3, 6)


def test_validation_and_test_images_are_never_counted_or_given_variants() -> None:
    counts = _counts(_spec(UNIFORM))
    assert HELD_OUT.asset_id not in counts
    assert _classes(_spec(UNIFORM))["person"][0] == 2
    view = transform_manifest(MANIFEST, _spec(UNIFORM), FOLDS)
    held = [file for file in view.files if file.asset_id == HELD_OUT.asset_id]
    assert [(file.variant, file.fold) for file in held] == [(0, "val")]


def test_the_transform_writes_the_planned_variants_and_every_base_unchanged() -> None:
    balanced = transform_manifest(MANIFEST, _spec(UNIFORM), FOLDS)
    plain = transform_manifest(MANIFEST, _spec(None), FOLDS)
    written = [(file.asset_id, file.variant) for file in balanced.files if file.variant]
    assert written == [
        (MIXED.asset_id, 1),
        (MIXED.asset_id, 2),
        (PERSON.asset_id, 1),
        (PERSON.asset_id, 2),
    ]
    assert [file for file in balanced.files if file.variant == 0] == [
        file for file in plain.files if file.variant == 0
    ]
    assert plain.augmented_file_count == len(TRAIN) * 4


def test_the_plan_reads_the_manifest_in_its_canonical_order_and_nothing_else() -> None:
    early = _asset("a0", "person")
    manifest = Manifest(
        schema_version=1, classes=MANIFEST.classes, assets=(PERSON, MIXED, CAR3, early)
    )
    folds = SplitAssignment(train=tuple(a.asset_id for a in (MIXED, CAR3, PERSON, early)))
    spec = _spec(ClassBalance(policy=BalancePolicy.UNIFORM, max_variants=1))
    rebuilt = Manifest.model_validate_json(canonical_bytes(manifest))

    assert dict(variant_counts(manifest, spec, folds)) == {early.asset_id: 1}
    assert plan_balance(rebuilt, spec, folds) == plan_balance(manifest, spec, folds)


def test_a_balance_counts_and_plans_only_the_labels_the_format_writes() -> None:
    tags = _asset("a7", *["scene"] * 10, geometry=ClassificationGeometry())
    tagged = Manifest(schema_version=1, classes=MANIFEST.classes, assets=(*MANIFEST.assets, tags))
    folds = FOLDS.model_copy(update={"train": (*FOLDS.train, tags.asset_id)})
    boxes_only = SimpleNamespace(
        supported_geometries=frozenset({GeometryType.BBOX}), degraded_geometries=frozenset()
    )
    spec = _spec(UNIFORM)

    counted = _variant_counts(tagged, boxes_only, spec, folds)  # type: ignore[arg-type]
    plan = plan_balance(_balanced_over(tagged, boxes_only), spec, folds)  # type: ignore[arg-type]

    assert dict(counted) == _counts(spec)
    assert plan is not None
    assert [(one.label_class, one.before, one.target) for one in plan.report.classes] == [
        ("car", 6, 6),
        ("person", 2, 6),
        ("bike", 0, 6),
    ]


def test_no_balance_gives_every_train_image_the_same_count() -> None:
    assert plan_balance(MANIFEST, _spec(None), FOLDS) is None
    assert _counts(_spec(None)) == {asset.asset_id: 4 for asset in TRAIN}


def test_an_absent_balance_leaves_the_canonical_bytes_and_hash_alone() -> None:
    spec = _spec(None)
    assert b"balance" not in canonical_bytes(spec)
    rebuilt = RecipeSpec.model_validate(
        {"target": None, "steps": [{"kind": "augment", "op": "hflip"}], "variants_per_asset": 4}
    )
    assert recipe_hash(rebuilt) == recipe_hash(spec)
    assert recipe_hash(_spec(UNIFORM)) != recipe_hash(spec)
    assert canonical_bytes(_spec(UNIFORM)).startswith(b'{"balance":{"policy":"uniform"},"steps"')


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ({"policy": "uniform", "targets": {"car": 3}}, "names no targets"),
        ({"policy": "class_target"}, "at least one class"),
        ({"policy": "class_target", "targets": {"": 3}}, "not an empty string"),
        ({"policy": "class_target", "targets": {"x\ud800": 3}}, "unpaired Unicode surrogate"),
        ({"policy": "class_target", "targets": {"car": 0}}, "greater than or equal to 1"),
        ({"policy": "uniform", "max_variants": 0}, "greater than or equal to 1"),
    ],
)
def test_a_balance_that_cannot_mean_anything_is_refused(
    document: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        ClassBalance.model_validate(document)


def test_a_balance_without_variants_is_refused() -> None:
    with pytest.raises(ValidationError, match="variants_per_asset 0 allows none"):
        RecipeSpec(target=None, steps=(), variants_per_asset=0, balance=UNIFORM)
