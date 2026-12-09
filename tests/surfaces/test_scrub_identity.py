"""`scrub` keeps which references are one entity and which are two."""

from __future__ import annotations

from uuid import uuid4

from tests.surfaces._surfaces import Names, scrub


def test_a_repeated_unknown_id_is_one_entity_and_a_second_is_another() -> None:
    a, b = str(uuid4()), str(uuid4())

    assert scrub({"x": [a, b, a]}) == {"x": ["<id-1>", "<id-2>", "<id-1>"]}


def test_a_collapsed_reference_does_not_compare_equal_to_a_distinct_one() -> None:
    a, b = str(uuid4()), str(uuid4())

    distinct = scrub({"parent": a, "child": b})
    collapsed = scrub({"parent": a, "child": a})

    assert distinct != collapsed


def test_a_swap_between_a_known_entity_and_an_unknown_one_is_visible() -> None:
    known, other = str(uuid4()), str(uuid4())
    names = Names({known: "<asset-0>"})

    assert scrub({"asset": known}, names) == {"asset": "<asset-0>"}
    assert scrub({"asset": other}, names) == {"asset": "<id-1>"}


def test_numbering_ignores_the_order_a_surface_writes_the_same_fields_in() -> None:
    a, b = str(uuid4()), str(uuid4())

    assert scrub({"first": a, "second": b}) == scrub({"second": b, "first": a})


def test_numbering_follows_one_names_object_across_fragments() -> None:
    a, b = str(uuid4()), str(uuid4())
    names = Names()

    assert scrub({"k": a}, names) == {"k": "<id-1>"}
    assert scrub({"k": b}, names) == {"k": "<id-2>"}
    assert scrub({"k": a}, names) == {"k": "<id-1>"}


def test_an_id_inside_a_longer_string_is_numbered_too() -> None:
    a = str(uuid4())

    assert scrub(f"asset {a} twice {a}") == "asset <id-1> twice <id-1>"
