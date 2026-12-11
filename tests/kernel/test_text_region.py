"""A text region's reading: empty, unread and unreadable are three answers."""

from __future__ import annotations

from typing import Literal

import pytest

from visionset.kernel.domain import (
    Attribute,
    GeometryType,
    LabelClass,
    TextSpec,
    read_text_region,
)


def _word(
    legibility: str | None = "legible",
    kind: Literal["boolean", "select"] = "boolean",
    order: str | None = "order",
) -> LabelClass:
    attributes = [Attribute(name="text", kind="string")]
    if legibility is not None:
        attributes.append(
            Attribute(
                name=legibility, kind=kind, options=("yes", "no") if kind == "select" else None
            )
        )
    if order is not None:
        attributes.append(Attribute(name=order, kind="number"))
    return LabelClass(
        name="word",
        geometries=(GeometryType.OBB,),
        attributes=tuple(attributes),
        text=TextSpec(transcription="text", legibility=legibility, reading_order=order),
    )


def test_a_class_without_a_designation_has_no_reading() -> None:
    plain = LabelClass(name="car", geometries=(GeometryType.BBOX,))

    assert read_text_region(plain, {"text": "x"}) is None


def test_an_unread_region_needs_a_transcription() -> None:
    reading = read_text_region(_word(), {})

    assert reading is not None
    assert (reading.transcription, reading.legible, reading.reading_order) == (None, None, None)
    assert reading.needs_transcription


def test_an_empty_string_is_a_reading() -> None:
    reading = read_text_region(_word(), {"text": ""})

    assert reading is not None
    assert reading.transcription == ""
    assert not reading.needs_transcription
    assert not reading.unreadable


def test_an_unreadable_region_needs_no_transcription_and_is_not_an_empty_one() -> None:
    unreadable = read_text_region(_word(), {"legible": False})
    empty = read_text_region(_word(), {"text": "", "legible": True})

    assert unreadable is not None and empty is not None
    assert unreadable.unreadable and unreadable.transcription is None
    assert not unreadable.needs_transcription
    assert not empty.unreadable and empty.transcription == ""
    assert unreadable != empty


def test_an_unreadable_region_may_still_carry_a_transcription() -> None:
    reading = read_text_region(_word(), {"text": "ST", "legible": False})

    assert reading is not None
    assert reading.unreadable and reading.transcription == "ST"


@pytest.mark.parametrize("value", [3, 3.0])
def test_reading_order_is_a_number(value: float) -> None:
    reading = read_text_region(_word(), {"order": value})

    assert reading is not None
    assert reading.reading_order == 3.0


def test_a_boolean_is_never_a_reading_order() -> None:
    reading = read_text_region(_word(), {"order": True})

    assert reading is not None
    assert reading.reading_order is None


def test_a_select_legibility_names_no_unreadable_option() -> None:
    reading = read_text_region(_word(kind="select"), {"legible": "no"})

    assert reading is not None
    assert reading.legible is None
    assert reading.needs_transcription


def test_roles_the_class_does_not_designate_read_as_absent() -> None:
    reading = read_text_region(
        _word(legibility=None, order=None), {"text": "A", "legible": False, "order": 2}
    )

    assert reading is not None
    assert (reading.transcription, reading.legible, reading.reading_order) == ("A", None, None)
