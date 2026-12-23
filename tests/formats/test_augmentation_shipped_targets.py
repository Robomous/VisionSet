"""A shipped export target adds no refusal to its format alone, except keypoints under pose.

The resolver added a task dimension, and the shipped targets' task and geometry
sets were chosen so that it refuses nothing new for them. The one exception is a
keypoints label under a target that trains pose: a mirror or a turn cannot map
left to right, and the registry excludes pose from those steps. This pins that, so a
target or a registry edit that starts refusing a shipped export is a decision
somebody makes on purpose rather than a side effect.
"""

from __future__ import annotations

from visionset.formats.matrix import is_built_in
from visionset.formats.registry import exporters
from visionset.kernel.domain import (
    AugmentFamily,
    AugmentOp,
    AugmentStep,
    CarriedExport,
    CarriedLabels,
    CarriedModality,
    ExportTarget,
    GeometryType,
    ReasonCode,
    RecipeSpec,
    Task,
    augment_operations,
    resolve_augmentation,
)
from visionset.kernel.ports import supported_modalities_of

SHIPPED: tuple[tuple[str, ExportTarget, frozenset[str]], ...] = tuple(
    sorted(
        (
            (target.name, target, frozenset(supported_modalities_of(exporter)))
            for exporter in exporters().values()
            if is_built_in(exporter)
            for target in exporter.targets
        ),
        key=lambda row: row[0],
    )
)


def test_the_catalog_includes_targets_that_train_tasks() -> None:
    assert any(target.tasks for _, target, _ in SHIPPED)


def _assert_adds_no_refusal(name: str, target: ExportTarget, modalities: frozenset[str]) -> None:
    carried = CarriedExport(
        split=True,
        modalities=tuple(
            CarriedModality(modality=modality, assets=1, augmented=1)  # type: ignore[arg-type]
            for modality in sorted(modalities)
        ),
        labels=tuple(
            CarriedLabels(
                label_class=geometry.value,
                geometry=geometry,
                modality=modality,  # type: ignore[arg-type]
                annotations=1,
                augmented=1,
            )
            for geometry in sorted(target.supported_geometries)
            for modality in sorted(modalities)
        ),
    )
    for operation in augment_operations():
        recipe = RecipeSpec(
            target=None,
            steps=(AugmentStep(op=operation.op, version=operation.version),),
            variants_per_asset=1,
        )
        format_alone = resolve_augmentation(recipe, carried)
        addressed = resolve_augmentation(recipe, carried, target_tasks=target.tasks)
        gained = [one for one in addressed.refusals() if one not in format_alone.refusals()]
        assert all(
            (
                one.geometry is GeometryType.KEYPOINTS
                and _refusing(one.reasons) == (ReasonCode.TASK_UNSUPPORTED,)
                and Task.POSE in target.tasks
                and operation.family is AugmentFamily.SPATIAL
            )
            or (
                # coarse_dropout declares only detect, obb and pose, mosaic only
                # detect, a crop serves no classifier and perspective neither
                # detect nor obb, so a target training a task they leave out
                # refuses them by task.
                operation.op
                in {
                    AugmentOp.COARSE_DROPOUT,
                    AugmentOp.RANDOM_CROP,
                    AugmentOp.RANDOM_RESIZED_CROP,
                    AugmentOp.OBJECT_SAFE_CROP,
                    AugmentOp.MOSAIC,
                    AugmentOp.PERSPECTIVE,
                }
                and ReasonCode.TASK_UNSUPPORTED in one.reasons
                and not target.tasks <= set(operation.tasks)
            )
            for one in gained
        ), (name, operation.op, gained)
        # A lossy op's conditional entry over a label the target now refuses
        # becomes that refusal; every other condition is the format's own.
        refused_now = {(one.label_class, one.geometry) for one in gained}
        assert addressed.conditional() == tuple(
            one
            for one in format_alone.conditional()
            if (one.label_class, one.geometry) not in refused_now
        ), (name, operation.op)


def test_a_shipped_target_adds_no_refusal_to_any_registered_op() -> None:
    for name, target, modalities in SHIPPED:
        _assert_adds_no_refusal(name, target, modalities)


def _refusing(reasons: tuple[ReasonCode, ...]) -> tuple[ReasonCode, ...]:
    return tuple(one for one in reasons if one is not ReasonCode.LOSS_REQUIRES_CONSENT)
