"""The preset catalog: ordinary recipes, each resolving for every task and kind it claims."""

from __future__ import annotations

import pytest

from visionset.kernel.domain import (
    KIND_LABELS,
    RECIPE_PRESETS,
    AugmentOp,
    AugmentStep,
    CarriedExport,
    CarriedLabels,
    CarriedModality,
    LabelKind,
    RecipePreset,
    RecipeSpec,
    ResizeStep,
    ResizeStrategy,
    SemanticEffect,
    Task,
    Verdict,
    recipe_preset,
    resolve_augmentation,
    sample_plan,
)

PRESETS = {preset.name: preset for preset in RECIPE_PRESETS}


def _carried(preset: RecipePreset) -> CarriedExport:
    labels = []
    for kind in preset.kinds:
        label = KIND_LABELS[kind]
        assert label is not None, f"{preset.name} claims the gated kind {kind.value}"
        geometry, modality = label
        labels.append(
            CarriedLabels(
                label_class=kind.value,
                geometry=geometry,
                modality=modality,
                annotations=1,
                augmented=1,
            )
        )
    return CarriedExport(
        split=True,
        modalities=(CarriedModality(modality="image", assets=1, augmented=1),),
        labels=tuple(labels),
    )


def test_names_are_unique_and_every_preset_says_what_it_serves() -> None:
    assert len(PRESETS) == len(RECIPE_PRESETS)
    for preset in RECIPE_PRESETS:
        assert preset.kinds, preset.name
        assert preset.spec.balance is None, f"{preset.name} balances without being asked"
        assert preset.spec.variants_per_asset >= 1


@pytest.mark.parametrize("preset", RECIPE_PRESETS, ids=lambda one: one.name)
def test_every_preset_is_a_valid_recipe_that_resolves_for_what_it_claims(
    preset: RecipePreset,
) -> None:
    assert RecipeSpec.model_validate(preset.spec.model_dump(mode="json")) == preset.spec
    task_sets: list[frozenset[Task] | None] = [frozenset({task}) for task in preset.tasks] or [None]
    for tasks in task_sets:
        resolution = resolve_augmentation(preset.spec, _carried(preset), target_tasks=tasks)
        assert resolution.refusals() == (), [one.message for one in resolution.refusals()]
        assert all(one.verdict is not Verdict.REFUSED for one in resolution.entries)
    ops = []
    for step in preset.spec.steps:
        assert isinstance(step, AugmentStep)
        assert set(preset.tasks) <= set(step.operation.tasks), (preset.name, step.op)
        assert step.operation.semantics is not SemanticEffect.RECOLORS, (preset.name, step.op)
        ops.append(AugmentOp(step.op))
    assert not {AugmentOp.RANDOM_CROP, AugmentOp.RANDOM_RESIZED_CROP} & set(ops)
    if AugmentOp.COARSE_DROPOUT in ops:
        assert ops[-1] is AugmentOp.COARSE_DROPOUT


def test_the_lane_preset_keeps_its_moves_small_and_mirrors_nothing() -> None:
    lanes = PRESETS["lanes"]
    by_op = {step.op: step for step in lanes.spec.steps if isinstance(step, AugmentStep)}
    assert by_op[AugmentOp.TRANSLATE].parameter_value("max_translate") <= 0.05
    assert by_op[AugmentOp.ZOOM].parameter_value("max_zoom") <= 0.05
    assert all(
        step.operation.semantics is not SemanticEffect.MIRRORS
        for step in lanes.spec.steps
        if isinstance(step, AugmentStep)
    )


def test_the_presets_fill_moved_areas_with_the_letterbox_grey() -> None:
    grey = ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=64, height=64).pad_value
    fills = {
        (preset.name, step.op): step.params.get("fill")
        for preset in RECIPE_PRESETS
        for step in preset.spec.steps
        if isinstance(step, AugmentStep)
        and step.op in (AugmentOp.ROTATE, AugmentOp.TRANSLATE, AugmentOp.ZOOM)
    }
    assert ("classification", AugmentOp.ROTATE) in fills
    assert set(fills.values()) == {grey}, fills


def test_an_unknown_preset_names_the_catalog() -> None:
    with pytest.raises(ValueError, match="classification, detection"):
        recipe_preset("nope")
    assert recipe_preset("detection") is PRESETS["detection"]


def _d4_element(preset: RecipePreset, variant: int) -> tuple[int, int, int, int]:
    plan = sample_plan(preset.spec, content_hash=f"{variant:064x}", variant=1)
    matrix = (1, 0, 0, 1)
    for draw in plan.draws:
        if draw.op is AugmentOp.HFLIP:
            step = (-1, 0, 0, 1)
        else:
            assert draw.op is AugmentOp.ROT90
            step = {1: (0, -1, 1, 0), 2: (-1, 0, 0, -1), 3: (0, 1, -1, 0)}[draw.quarter_turns]
        a, b, c, d = matrix
        e, f, g, h = step
        matrix = (e * a + f * c, e * b + f * d, g * a + h * c, g * b + h * d)
    return matrix


def test_the_two_d4_presets_never_draw_the_identity_and_together_cover_six_elements() -> None:
    identity = (1, 0, 0, 1)
    seen = {name: set() for name in ("d4-rotations", "d4-reflections")}
    for name, elements in seen.items():
        for variant in range(200):
            elements.add(_d4_element(PRESETS[name], variant))
    assert identity not in seen["d4-rotations"] | seen["d4-reflections"]
    assert len(seen["d4-rotations"]) == 3
    assert len(seen["d4-reflections"]) == 3
    assert len(seen["d4-rotations"] | seen["d4-reflections"]) == 6
    assert (-1, 0, 0, 1) not in seen["d4-reflections"]


@pytest.mark.parametrize("name", ["d4-rotations", "d4-reflections"])
def test_the_d4_presets_are_refused_for_pose_and_lanes(name: str) -> None:
    preset = PRESETS[name]
    assert Task.POSE not in preset.tasks
    assert LabelKind.KEYPOINTS not in preset.kinds
    assert LabelKind.LANE not in preset.kinds
    for kind, tasks in ((LabelKind.KEYPOINTS, {Task.POSE}), (LabelKind.LANE, None)):
        claim = preset.model_copy(update={"kinds": (kind,)})
        resolution = resolve_augmentation(
            preset.spec, _carried(claim), target_tasks=None if tasks is None else frozenset(tasks)
        )
        assert resolution.refusals() != ()
