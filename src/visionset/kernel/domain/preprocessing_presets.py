# usage: from visionset.kernel.domain import recipe_presets, recipe_preset
"""Ready-made recipes for common trainer tasks, to start a draft from.

A preset is an ordinary :class:`RecipeSpec` with a name and the tasks and label
kinds it was written for: every step is a registered ``(op, version)`` read from
:data:`AUGMENT_OPERATIONS`, validated by the spec model like any recipe, and a
test holds that the resolver supports every step over every kind for every task
it claims. Choosing one copies its spec into a draft; nothing remembers which
preset a saved recipe came from, and editing the catalog never alters a recipe.

The catalog leaves out what would quietly change a label's meaning or the
image's size for every class: no ``recolors`` op, because a class defined by its
colour would not survive one; no crop, because a crop sets the variant's size
and serves no classifier; ``coarse_dropout`` only last, after every op that can
cut; a lane preset only moves and zooms a little, because a lane a map cuts is
dropped whole and it mirrors nothing, because a lane is named for its side. No
preset balances: balancing runs only when a recipe asks for it.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict

from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.preprocessing import (
    AugmentOp,
    AugmentStep,
    RecipeSpec,
    ResizeStep,
)
from visionset.kernel.domain.preprocessing_compatibility import LabelKind


class RecipePreset(BaseModel):
    """One named starting point: a spec, and the tasks and label kinds it serves."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    title: str
    description: str
    tasks: tuple[Task, ...]
    kinds: tuple[LabelKind, ...]
    spec: RecipeSpec


def _step(op: AugmentOp, **params: float | int) -> AugmentStep:
    return AugmentStep(op=op, params=params)


def _spec(variants: int, *steps: AugmentStep) -> RecipeSpec:
    return RecipeSpec(target=None, steps=steps, variants_per_asset=variants)


_PAD_GREY: Final[int] = ResizeStep.model_fields["pad_value"].default

_TONE = (
    AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST, amount=0.2),
    _step(AugmentOp.GAMMA, max_gamma=1.3),
)

_D4_TASKS = (Task.CLASSIFY, Task.DETECT, Task.SEGMENT, Task.SEMANTIC, Task.OBB)
_D4_KINDS = (
    LabelKind.CLASSIFICATION,
    LabelKind.BBOX,
    LabelKind.OBB,
    LabelKind.POLYGON,
    LabelKind.MASK,
)

RECIPE_PRESETS: Final[tuple[RecipePreset, ...]] = (
    RecipePreset(
        name="classification",
        title="Classification",
        description=(
            "A mirror, a small turn and a zoom, with brightness, contrast and gamma. No crop: "
            "a crop can keep a window holding none of what the image's class names."
        ),
        tasks=(Task.CLASSIFY,),
        kinds=(LabelKind.CLASSIFICATION,),
        spec=_spec(
            2,
            AugmentStep(op=AugmentOp.HFLIP),
            AugmentStep(
                op=AugmentOp.ROTATE, version=2, params={"max_degrees": 10.0, "fill": _PAD_GREY}
            ),
            _step(AugmentOp.ZOOM, max_zoom=0.1, fill=_PAD_GREY),
            *_TONE,
        ),
    ),
    RecipePreset(
        name="detection",
        title="Object detection",
        description=(
            "A mirror, a move and a zoom, tone changes and a few holes punched last. A label "
            "the move or the holes cut too far is dropped and counted, and needs lossy consent."
        ),
        tasks=(Task.DETECT,),
        kinds=(LabelKind.BBOX,),
        spec=_spec(
            3,
            AugmentStep(op=AugmentOp.HFLIP),
            _step(AugmentOp.TRANSLATE, max_translate=0.1, fill=_PAD_GREY),
            _step(AugmentOp.ZOOM, max_zoom=0.2, fill=_PAD_GREY),
            *_TONE,
            _step(AugmentOp.COARSE_DROPOUT, holes=3, max_size=0.1),
        ),
    ),
    RecipePreset(
        name="segmentation",
        title="Segmentation",
        description=(
            "A mirror, a move and a zoom carried through polygons and masks, with tone "
            "changes. No holes: a polygon or mask kept over one would claim hidden pixels."
        ),
        tasks=(Task.SEGMENT, Task.SEMANTIC),
        kinds=(LabelKind.POLYGON, LabelKind.MASK),
        spec=_spec(
            2,
            AugmentStep(op=AugmentOp.HFLIP),
            _step(AugmentOp.TRANSLATE, max_translate=0.1, fill=_PAD_GREY),
            _step(AugmentOp.ZOOM, max_zoom=0.15, fill=_PAD_GREY),
            *_TONE,
        ),
    ),
    RecipePreset(
        name="oriented-detection",
        title="Oriented boxes",
        description=(
            "Both mirrors, quarter turns and a move, with tone changes. No shear and no "
            "resized crop: either turns a rotated box into a shape no rotated box is."
        ),
        tasks=(Task.OBB,),
        kinds=(LabelKind.OBB,),
        spec=_spec(
            3,
            AugmentStep(op=AugmentOp.HFLIP),
            AugmentStep(op=AugmentOp.VFLIP),
            AugmentStep(op=AugmentOp.ROT90),
            _step(AugmentOp.TRANSLATE, max_translate=0.1, fill=_PAD_GREY),
            *_TONE,
        ),
    ),
    RecipePreset(
        name="d4-rotations",
        title="Quarter turns",
        description=(
            "A quarter, half or three-quarter turn, never none: the three turns of a square. "
            "Not for pose or lanes, which refuse it."
        ),
        tasks=_D4_TASKS,
        kinds=_D4_KINDS,
        spec=_spec(2, AugmentStep(op=AugmentOp.ROT90)),
    ),
    RecipePreset(
        name="d4-reflections",
        title="Mirrors and quarter turns",
        description=(
            "A mirror, then a quarter, half or three-quarter turn: the three mirrors of a "
            "square that a flip alone does not make, never the image itself. Not for pose or lanes."
        ),
        tasks=_D4_TASKS,
        kinds=_D4_KINDS,
        spec=_spec(2, AugmentStep(op=AugmentOp.HFLIP), AugmentStep(op=AugmentOp.ROT90)),
    ),
    RecipePreset(
        name="pose",
        title="Pose",
        description=(
            "A move and a zoom, tone changes and holes punched last. No mirror or turn: no "
            "keypoint schema says which point becomes which, so neither can serve pose."
        ),
        tasks=(Task.POSE,),
        kinds=(LabelKind.KEYPOINTS,),
        spec=_spec(
            2,
            _step(AugmentOp.TRANSLATE, max_translate=0.1, fill=_PAD_GREY),
            _step(AugmentOp.ZOOM, max_zoom=0.15, fill=_PAD_GREY),
            *_TONE,
            _step(AugmentOp.COARSE_DROPOUT, holes=2, max_size=0.1),
        ),
    ),
    RecipePreset(
        name="lanes",
        title="Lanes",
        description=(
            "A small move and zoom, tone changes and a shadow. No mirror, because a lane is "
            "named for its side, and small bounds, because a lane the map cuts is dropped whole."
        ),
        tasks=(),
        kinds=(LabelKind.LANE,),
        spec=_spec(
            2,
            _step(AugmentOp.TRANSLATE, max_translate=0.03, fill=_PAD_GREY),
            _step(AugmentOp.ZOOM, max_zoom=0.05, fill=_PAD_GREY),
            *_TONE,
            _step(AugmentOp.SHADOW, max_strength=0.4),
        ),
    ),
    RecipePreset(
        name="camera",
        title="Camera conditions",
        description=(
            "Motion blur, sensor noise and JPEG compression, which move no label and suit any "
            "image task. Use it alone, or copy its steps into a task preset's draft."
        ),
        tasks=(Task.CLASSIFY, Task.DETECT, Task.SEGMENT, Task.SEMANTIC, Task.OBB, Task.POSE),
        kinds=(
            LabelKind.CLASSIFICATION,
            LabelKind.BBOX,
            LabelKind.OBB,
            LabelKind.POLYGON,
            LabelKind.MASK,
            LabelKind.LANE,
            LabelKind.KEYPOINTS,
        ),
        spec=_spec(
            2,
            _step(AugmentOp.MOTION_BLUR, max_length=7),
            _step(AugmentOp.NOISE, max_sigma=8.0),
            _step(AugmentOp.JPEG, min_quality=40),
        ),
    ),
)
"""The catalog, in the order a picker lists it. Names are unique, a test holds."""


def recipe_presets() -> tuple[RecipePreset, ...]:
    """Every preset, in catalog order."""
    return RECIPE_PRESETS


def recipe_preset(name: str) -> RecipePreset:
    """The preset of that name.

    Raises:
        ValueError: no preset carries that name.
    """
    found = next((one for one in RECIPE_PRESETS if one.name == name), None)
    if found is None:
        known = ", ".join(one.name for one in RECIPE_PRESETS)
        raise ValueError(f"no recipe preset is named {name!r}; the presets are {known}")
    return found
