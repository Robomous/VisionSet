"""A prompt point is a place on the asset, and the rule that holds it to that.

The frame is inclusive at both ends, so the cases that matter most here are the
four corners: a rule that excluded them would make the far edge of every image a
place where clicking silently did nothing, and the editor's own hit test — which
draws the boundary the same way — would then send a coordinate this refuses.
"""

from __future__ import annotations

import math
from typing import get_args
from uuid import uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel import (
    GeometryNotProduced,
    LabelClassNotInSchema,
    PromptPointOutOfBounds,
    UnsupportedPrompt,
)
from visionset.kernel.domain import (
    MAXIMUM_REGION_EXEMPLARS,
    PROMPT_CAPABILITIES,
    AnnotationSchema,
    BoxPrompt,
    GeometryType,
    LabelClass,
    ModelCapability,
    PointPrompt,
    PositiveExampleRef,
    PredictionRequest,
    Prompt,
    RegionExemplar,
    RegionPrompt,
    ServedCapability,
    Task,
    offers_answering,
    phrase_classes,
    require_boxes_on_asset,
    require_points_on_asset,
)


def _on(prompt: PointPrompt, *, width: int | None = 640, height: int | None = 480) -> None:
    require_points_on_asset(prompt, width=width, height=height)


# --- inside, including every edge ---------------------------------------------


def test_a_point_in_the_middle_is_on_the_asset() -> None:
    _on(PointPrompt(positive=((320.0, 240.0),)))


@pytest.mark.parametrize(
    "corner", [(0.0, 0.0), (640.0, 0.0), (0.0, 480.0), (640.0, 480.0)], ids=str
)
def test_every_corner_counts_as_on_the_asset(corner: tuple[float, float]) -> None:
    """Inclusive at both ends: the last row of pixels belongs to the picture."""
    _on(PointPrompt(positive=(corner,)))


def test_a_fractional_coordinate_is_fine() -> None:
    """A click is not obliged to land on a pixel, which is why these are floats."""
    _on(PointPrompt(positive=((0.5, 479.75),)))


# --- outside, on either axis and in either direction --------------------------


@pytest.mark.parametrize(
    "point", [(-0.5, 240.0), (640.5, 240.0), (320.0, -0.5), (320.0, 480.5)], ids=str
)
def test_a_point_past_any_edge_is_refused(point: tuple[float, float]) -> None:
    with pytest.raises(PromptPointOutOfBounds):
        _on(PointPrompt(positive=(point,)))


def test_the_refusal_names_the_coordinate_and_the_size() -> None:
    """What was sent and what would have been acceptable, both in the sentence.

    A caller composing coordinates in a script has no canvas to look at, so the
    message is the whole of what it gets to debug with.
    """
    with pytest.raises(PromptPointOutOfBounds) as raised:
        _on(PointPrompt(positive=((900.0, 700.0),)))
    said = str(raised.value)
    assert "900" in said and "700" in said
    assert "640" in said and "480" in said


def test_a_negative_point_is_checked_exactly_like_a_positive_one() -> None:
    """A *not that* pointing at nothing steers the answer as wrongly as a *this*."""
    with pytest.raises(PromptPointOutOfBounds) as raised:
        _on(PointPrompt(positive=((320.0, 240.0),), negative=((900.0, 240.0),)))
    assert "negative" in str(raised.value)


def test_one_bad_point_refuses_the_whole_gesture() -> None:
    """Not dropped: a prompt with a point removed is a different prompt."""
    with pytest.raises(PromptPointOutOfBounds):
        _on(PointPrompt(positive=((10.0, 10.0), (900.0, 10.0), (20.0, 20.0))))


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf], ids=["nan", "inf", "-inf"])
def test_a_non_finite_coordinate_is_not_on_anything(bad: float) -> None:
    """A prompt built past its own validation still falls out of the comparisons, and is refused."""
    with pytest.raises(PromptPointOutOfBounds):
        _on(PointPrompt.model_construct(positive=((bad, 240.0),), negative=()))


# --- an asset that never recorded its size ------------------------------------


@pytest.mark.parametrize(
    ("width", "height"),
    [(None, 480), (640, None), (None, None)],
    ids=["no-width", "no-height", "neither"],
)
def test_an_asset_of_unknown_size_is_not_checked(width: int | None, height: int | None) -> None:
    """There is nothing to check against, and refusing would punish the caller for it."""
    _on(PointPrompt(positive=((9_000.0, 9_000.0),)), width=width, height=height)


# --- boxes ----------------------------------------------------------------------


def test_a_box_filling_the_whole_frame_is_on_the_asset() -> None:
    require_boxes_on_asset(BoxPrompt(boxes=((0.0, 0.0, 640.0, 480.0),)), width=640, height=480)


@pytest.mark.parametrize(
    "box",
    [
        (-1.0, 0.0, 10.0, 10.0),
        (0.0, -0.5, 10.0, 10.0),
        (635.0, 0.0, 10.0, 10.0),
        (0.0, 475.0, 5.0, 6.0),
    ],
)
def test_a_box_reaching_past_any_edge_refuses_the_whole_prompt(
    box: tuple[float, float, float, float],
) -> None:
    prompt = BoxPrompt(boxes=((10.0, 10.0, 5.0, 5.0), box))
    with pytest.raises(PromptPointOutOfBounds, match="640 by 480"):
        require_boxes_on_asset(prompt, width=640, height=480)


def test_boxes_on_an_asset_of_unknown_size_are_not_checked() -> None:
    require_boxes_on_asset(BoxPrompt(boxes=((9000.0, 9000.0, 1.0, 1.0),)), width=None, height=None)


@pytest.mark.parametrize(
    "box",
    [
        (0.0, 0.0, 0.0, 5.0),
        (0.0, 0.0, 5.0, -1.0),
        (math.nan, 0.0, 5.0, 5.0),
        (0.0, 0.0, math.inf, 5.0),
    ],
)
def test_a_box_without_a_finite_positive_area_is_not_a_prompt(
    box: tuple[float, float, float, float],
) -> None:
    with pytest.raises(ValidationError):
        BoxPrompt(boxes=(box,))


def test_a_box_prompt_is_one_member_of_the_prompt_union() -> None:
    request = PredictionRequest.model_validate(
        {
            "targets": [{"asset_id": str(uuid4()), "content": b"x", "media_type": "image/png"}],
            "prompt": {"kind": "boxes", "boxes": [[1, 2, 3, 4]]},
        }
    )
    assert request.prompt == BoxPrompt(boxes=((1.0, 2.0, 3.0, 4.0),))


# --- region prompts ------------------------------------------------------------


def _exemplar(box: tuple[float, float, float, float] = (1.0, 2.0, 3.0, 4.0)) -> RegionExemplar:
    return RegionExemplar(
        label="sign",
        reference=PositiveExampleRef(occurrence_id=uuid4(), annotation_id=uuid4()),
        content=b"x",
        media_type="image/png",
        box=box,
    )


def test_a_region_prompt_is_one_member_of_the_prompt_union() -> None:
    exemplar = _exemplar()
    request = PredictionRequest.model_validate(
        {
            "targets": [{"asset_id": str(uuid4()), "content": b"x", "media_type": "image/png"}],
            "prompt": {"kind": "regions", "exemplars": [exemplar.model_dump()]},
        }
    )
    assert request.prompt == RegionPrompt(exemplars=(exemplar,))


@pytest.mark.parametrize("box", [(0.0, 0.0, 0.0, 5.0), (0.0, 0.0, 5.0, math.nan)])
def test_an_exemplar_without_a_finite_positive_area_is_refused(
    box: tuple[float, float, float, float],
) -> None:
    with pytest.raises(ValidationError):
        _exemplar(box)


@pytest.mark.parametrize("count", [0, MAXIMUM_REGION_EXEMPLARS + 1])
def test_a_region_prompt_carries_one_to_the_most_exemplars(count: int) -> None:
    with pytest.raises(ValidationError):
        RegionPrompt(exemplars=tuple(_exemplar() for _ in range(count)))


# --- which declared capability answers which prompt ---------------------------


def test_every_prompt_kind_is_answered_by_some_capability() -> None:
    kinds = {member.model_fields["kind"].default for member in get_args(get_args(Prompt)[0])}
    assert set(PROMPT_CAPABILITIES) == kinds
    assert set().union(*PROMPT_CAPABILITIES.values()) == set(ModelCapability)


def _offer(prompt: ModelCapability) -> ServedCapability:
    return ServedCapability(
        task=Task.DETECT, prompt=prompt, produces=frozenset({GeometryType.BBOX})
    )


def test_a_prompt_kind_the_model_declares_finds_its_offers() -> None:
    offers = (_offer(ModelCapability.TEXT_DETECT), _offer(ModelCapability.VISUAL_PROMPT))
    assert offers_answering("regions", offers, connection_name="c") == (offers[1],)


def test_a_prompt_kind_the_model_does_not_declare_is_refused_naming_what_it_takes() -> None:
    with pytest.raises(UnsupportedPrompt, match="visual_prompt.*text_detect"):
        offers_answering("regions", (_offer(ModelCapability.TEXT_DETECT),), connection_name="c")


# --- phrases mapped onto classes ----------------------------------------------

SCHEMA = AnnotationSchema(
    project_id=uuid4(),
    version=1,
    classes=[
        LabelClass(name="car", geometries=(GeometryType.BBOX,)),
        LabelClass(name="person", geometries=(GeometryType.BBOX,)),
        LabelClass(name="lane", geometries=(GeometryType.POLYGON,)),
    ],
)


def test_a_phrase_asks_for_its_class_and_every_other_class_keeps_its_name() -> None:
    assert phrase_classes({" automobile ": "car"}, SCHEMA, ("car", "person")) == {
        "automobile": "car",
        "person": "person",
    }


def test_several_phrases_may_ask_for_one_class() -> None:
    mapped = phrase_classes({"sedan": "car", "truck": "car"}, SCHEMA, ("car", "person"))
    assert mapped == {"sedan": "car", "truck": "car", "person": "person"}


def test_two_spellings_of_one_phrase_for_one_class_are_sent_once() -> None:
    mapped = phrase_classes({"Car": "car", "car": "car"}, SCHEMA, ("car", "person"))
    assert mapped == {"Car": "car", "person": "person"}


@pytest.mark.parametrize(
    ("phrases", "refusal"),
    [
        ({"bicycle": "bike"}, LabelClassNotInSchema),
        ({"road line": "lane"}, GeometryNotProduced),
        ({"  ": "car"}, UnsupportedPrompt),
        ({"": "giraffe"}, UnsupportedPrompt),
        ({"Person": "car"}, UnsupportedPrompt),
        ({"auto": "car", "AUTO": "person"}, UnsupportedPrompt),
    ],
    ids=[
        "unknown class",
        "class not asked",
        "blank",
        "blank before unknown class",
        "reads as another class",
        "one phrase two",
    ],
)
def test_a_phrase_mapping_the_schema_cannot_hold_is_refused(
    phrases: dict[str, str], refusal: type[Exception]
) -> None:
    with pytest.raises(refusal):
        phrase_classes(phrases, SCHEMA, ("car", "person"))
