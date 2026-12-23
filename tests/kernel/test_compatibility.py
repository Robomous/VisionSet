"""The compatibility relation: tuples are indivisible, and nothing outside the table is offered."""

from __future__ import annotations

from itertools import chain, combinations, product
from typing import Final

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    RASTER_TASKS,
    TASK_GEOMETRIES,
    CompatibilityQuestion,
    GeometryType,
    ModelCapability,
    ServedCapability,
    ServedFamily,
    Task,
    compatible_offers,
    shapes_of,
)
from visionset.kernel.domain.offers import LEGACY_TASK_OF

D, S = Task.DETECT, Task.SEGMENT
POINT, TEXT = ModelCapability.POINT_SUGGEST, ModelCapability.TEXT_DETECT
BBOX, POLYGON, MASK = GeometryType.BBOX, GeometryType.POLYGON, GeometryType.MASK


def subsets(items: frozenset[GeometryType]) -> list[frozenset[GeometryType]]:
    ordered = sorted(items)
    return [
        frozenset(one)
        for one in chain.from_iterable(combinations(ordered, n) for n in range(1, len(ordered) + 1))
    ]


RECOGNIZE: Final = ModelCapability.TEXT_RECOGNIZE


def asked_with(task: Task) -> ModelCapability:
    return RECOGNIZE if task is Task.TEXT_RECOGNIZE else POINT


VALID_OFFERS: Final = tuple(
    ServedCapability(task=task, prompt=prompt, produces=shapes)
    for task, allowed in TASK_GEOMETRIES.items()
    for shapes in subsets(allowed)
    for prompt in ModelCapability
    if (task is Task.TEXT_RECOGNIZE) == (prompt is RECOGNIZE)
)

MULTI_TASK: Final = ServedFamily(
    offers=(
        ServedCapability(task=D, prompt=TEXT, produces=frozenset({BBOX})),
        ServedCapability(task=S, prompt=POINT, produces=frozenset({MASK})),
    )
)
"""Two questions with disjoint everything: boxes for words, masks for a point."""


def families(most: int) -> list[ServedFamily]:
    found = []
    for n in range(1, most + 1):
        for chosen in combinations(VALID_OFFERS, n):
            if len({one.key for one in chosen}) == n:
                found.append(ServedFamily(offers=chosen))
    return found


QUESTIONS: Final = tuple(
    CompatibilityQuestion(task=task, prompt=prompt, geometries=geometries)
    for task in (None, *TASK_GEOMETRIES)
    for prompt in (None, *ModelCapability)
    for geometries in (None, *(frozenset({shape}) for shape in GeometryType))
)


# --- the table ------------------------------------------------------------------


def test_an_offer_exists_exactly_where_the_table_pairs_its_task_and_shape() -> None:
    for task, shape in product(Task, GeometryType):
        raw = {"task": task, "prompt": asked_with(task), "produces": frozenset({shape})}
        if shape in TASK_GEOMETRIES.get(task, frozenset()):
            assert ServedCapability.model_validate(raw)
        else:
            with pytest.raises(ValidationError):
                pytest.fail(f"accepted {ServedCapability.model_validate(raw)}")


def test_text_recognition_and_its_prompt_are_only_ever_asked_together() -> None:
    for prompt in set(ModelCapability) - {RECOGNIZE}:
        with pytest.raises(ValidationError, match="text_detect only finds regions"):
            ServedCapability(
                task=Task.TEXT_RECOGNIZE, prompt=prompt, produces=frozenset({GeometryType.BBOX})
            )
    for task in set(Task) - {Task.TEXT_RECOGNIZE}:
        with pytest.raises(ValidationError):
            ServedCapability(task=task, prompt=RECOGNIZE, produces=frozenset({GeometryType.BBOX}))


def test_a_text_detector_does_not_satisfy_a_recognition_question() -> None:
    detector = ServedFamily(
        offers=(ServedCapability(task=D, prompt=TEXT, produces=frozenset({GeometryType.BBOX})),)
    )

    assert not compatible_offers(detector, CompatibilityQuestion(task=Task.TEXT_RECOGNIZE))
    assert not compatible_offers(detector, CompatibilityQuestion(prompt=RECOGNIZE))


def test_a_recognizer_is_offered_as_one_tuple_beside_a_detector() -> None:
    reader = ServedCapability(
        task=Task.TEXT_RECOGNIZE,
        prompt=RECOGNIZE,
        produces=frozenset({GeometryType.BBOX, GeometryType.POLYGON}),
    )
    family = ServedFamily(
        offers=(ServedCapability(task=D, prompt=TEXT, produces=frozenset({BBOX})), reader)
    )

    assert compatible_offers(family, CompatibilityQuestion(prompt=RECOGNIZE)) == (reader,)
    assert not compatible_offers(family, CompatibilityQuestion(task=D, prompt=RECOGNIZE))


DEPTH_OFFER: Final = ServedCapability(task=Task.DEPTH, prompt=ModelCapability.UNPROMPTED)


def test_depth_is_offered_only_as_a_raster_asked_nothing() -> None:
    assert Task.DEPTH in RASTER_TASKS
    assert Task.DEPTH not in TASK_GEOMETRIES
    assert DEPTH_OFFER.produces == frozenset()


def test_a_depth_offer_asked_with_a_prompt_or_answering_in_a_shape_is_refused() -> None:
    for prompt in set(ModelCapability) - {ModelCapability.UNPROMPTED}:
        with pytest.raises(ValidationError, match="asked nothing"):
            ServedCapability(task=Task.DEPTH, prompt=prompt)
    for shape in GeometryType:
        with pytest.raises(ValidationError, match="raster on the asset"):
            ServedCapability(
                task=Task.DEPTH, prompt=ModelCapability.UNPROMPTED, produces=frozenset({shape})
            )


def test_an_annotation_offer_with_no_shape_is_refused() -> None:
    for task in TASK_GEOMETRIES:
        with pytest.raises(ValidationError, match="at least one shape"):
            ServedCapability(task=task, prompt=ModelCapability.UNPROMPTED)


def test_a_question_naming_shapes_never_reaches_a_depth_offer() -> None:
    family = ServedFamily(offers=(DEPTH_OFFER, *MULTI_TASK.offers))
    for shapes in subsets(frozenset(GeometryType)):
        if len(shapes) > 2:
            break
        found = compatible_offers(family, CompatibilityQuestion(geometries=shapes))
        assert DEPTH_OFFER not in found
    assert compatible_offers(family, CompatibilityQuestion(task=Task.DEPTH)) == (DEPTH_OFFER,)


@pytest.mark.parametrize(
    "raw",
    [
        {"task": "tracking", "prompt": "point_suggest", "produces": ["bbox"]},
        {"task": "detect", "prompt": "box_prompt", "produces": ["bbox"]},
        {"task": "detect", "prompt": "text_detect", "produces": ["lidar"]},
        {"task": "detect", "prompt": "text_detect", "produces": []},
        {"task": "detect", "prompt": "text_detect", "produces": ["bbox"], "modality": "sequence"},
    ],
)
def test_an_offer_naming_anything_outside_the_vocabulary_is_refused(raw: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ServedCapability.model_validate(raw)


def test_a_family_offers_each_task_and_prompt_once() -> None:
    with pytest.raises(ValidationError, match="once"):
        ServedFamily(
            offers=(
                ServedCapability(task=S, prompt=POINT, produces=frozenset({POLYGON})),
                ServedCapability(task=S, prompt=POINT, produces=frozenset({MASK})),
            )
        )


def test_offers_and_a_single_prompt_declaration_are_not_mixed() -> None:
    with pytest.raises(ValidationError, match="not both"):
        ServedFamily.model_validate(
            {"offers": MULTI_TASK.offers, "capability": "text_detect", "produces": ["bbox"]}
        )


def test_declaration_order_does_not_make_two_families_differ() -> None:
    assert ServedFamily(offers=tuple(reversed(MULTI_TASK.offers))) == MULTI_TASK


# --- the legacy adapter ---------------------------------------------------------


def test_a_single_prompt_declaration_is_partitioned_losslessly() -> None:
    prompts = [one for one in ModelCapability if one is not RECOGNIZE]
    for prompt, produces in product(prompts, subsets(frozenset(LEGACY_TASK_OF))):
        family = ServedFamily(capability=prompt, produces=produces)

        assert shapes_of(family.offers) == produces
        assert family.prompts == (prompt,)
        assert sum(len(offer.produces) for offer in family.offers) == len(produces)
        for offer in family.offers:
            assert {LEGACY_TASK_OF[shape] for shape in offer.produces} == {offer.task}


def test_a_single_prompt_declaration_can_never_be_recognition() -> None:
    with pytest.raises(ValidationError, match="text_detect only finds regions"):
        ServedFamily(capability=RECOGNIZE, produces=frozenset({BBOX}))


def test_a_mixed_declaration_becomes_one_detect_and_one_segment_offer() -> None:
    family = ServedFamily(capability=POINT, produces=frozenset({BBOX, POLYGON}))

    assert family.offers == (
        ServedCapability(task=D, prompt=POINT, produces=frozenset({BBOX})),
        ServedCapability(task=S, prompt=POINT, produces=frozenset({POLYGON})),
    )


def test_a_legacy_shape_no_task_answers_in_is_refused_not_dropped() -> None:
    for shape in set(GeometryType) - set(LEGACY_TASK_OF):
        with pytest.raises(ValidationError):
            ServedFamily(capability=TEXT, produces=frozenset({BBOX, shape}))


def test_a_legacy_declaration_still_needs_a_shape_and_a_known_prompt() -> None:
    with pytest.raises(ValidationError):
        ServedFamily(capability=TEXT, produces=frozenset())
    with pytest.raises(ValidationError):
        ServedFamily.model_validate({"capability": "box_prompt", "produces": ["bbox"]})


# --- the relation ---------------------------------------------------------------


def test_no_family_implies_a_tuple_it_did_not_declare() -> None:
    """Every family of up to two valid offers, asked every question: whatever is
    answered is answered by one declared offer whole, and a fully named question is
    answered only where one declared offer holds all three of its axes."""
    for family in families(2):
        declared = set(family.offers)
        for question in QUESTIONS:
            answered = compatible_offers(family, question)
            assert set(answered) <= declared
            if question.task and question.prompt and question.geometries:
                (shape,) = question.geometries
                holds = any(
                    one.task is question.task
                    and one.prompt is question.prompt
                    and shape in one.produces
                    for one in family.offers
                )
                assert bool(answered) == holds, (family.offers, question)


@pytest.mark.parametrize(
    ("task", "prompt", "shape"),
    [(D, POINT, BBOX), (S, TEXT, MASK), (D, TEXT, MASK), (S, POINT, BBOX)],
)
def test_a_multi_task_model_answers_no_cross_product(
    task: Task, prompt: ModelCapability, shape: GeometryType
) -> None:
    question = CompatibilityQuestion(task=task, prompt=prompt, geometries=frozenset({shape}))
    assert compatible_offers(MULTI_TASK, question) == ()
    for partial in (
        CompatibilityQuestion(task=task, prompt=prompt),
        CompatibilityQuestion(prompt=prompt, geometries=frozenset({shape})),
    ):
        assert all(
            one.prompt is prompt and (partial.geometries is None or shape in one.produces)
            for one in compatible_offers(MULTI_TASK, partial)
        )
    assert compatible_offers(MULTI_TASK, CompatibilityQuestion(prompt=POINT)) == (
        MULTI_TASK.offers[1],
    )


def test_each_task_list_names_a_multi_task_checkpoint_once() -> None:
    checkpoints = {
        "acme/both@abc": MULTI_TASK,
        "acme/boxes@abc": ServedFamily(capability=TEXT, produces=frozenset({BBOX})),
    }
    lists = {
        task: [
            name
            for name, family in checkpoints.items()
            if compatible_offers(family, CompatibilityQuestion(task=task))
        ]
        for task in TASK_GEOMETRIES
    }

    assert lists[D] == ["acme/both@abc", "acme/boxes@abc"]
    assert lists[S] == ["acme/both@abc"]
    assert all(not names for task, names in lists.items() if task not in (D, S))


def test_a_question_no_declared_offer_holds_is_answered_by_nothing() -> None:
    for question in (
        CompatibilityQuestion(task=D, geometries=frozenset({MASK})),
        CompatibilityQuestion(task=S, geometries=frozenset({BBOX})),
        CompatibilityQuestion(task=D, prompt=POINT),
    ):
        assert compatible_offers(MULTI_TASK, question) == (), question


def test_the_task_table_is_the_one_the_provider_guide_publishes() -> None:
    assert {
        Task.DETECT: {BBOX},
        Task.SEGMENT: {POLYGON, MASK},
        Task.OBB: {GeometryType.OBB},
        Task.POSE: {GeometryType.KEYPOINTS},
        Task.CLASSIFY: {GeometryType.CLASSIFICATION_TAG},
        Task.SEMANTIC: {MASK},
        Task.TEXT_RECOGNIZE: {BBOX, GeometryType.OBB, POLYGON},
    } == TASK_GEOMETRIES
    assert LEGACY_TASK_OF == {
        BBOX: D,
        POLYGON: S,
        MASK: S,
        GeometryType.OBB: Task.OBB,
        GeometryType.KEYPOINTS: Task.POSE,
        GeometryType.CLASSIFICATION_TAG: Task.CLASSIFY,
    }


def test_a_question_naming_several_shapes_matches_an_offer_sharing_any() -> None:
    either = frozenset({BBOX, POLYGON})

    assert compatible_offers(MULTI_TASK, CompatibilityQuestion(geometries=either)) == (
        MULTI_TASK.offers[0],
    )
    assert (
        compatible_offers(MULTI_TASK, CompatibilityQuestion(geometries=frozenset({BBOX, MASK})))
        == MULTI_TASK.offers
    )


def test_the_legacy_accessors_read_a_single_prompt_family_and_refuse_a_mixed_one() -> None:
    single = ServedFamily(capability=POINT, produces=frozenset({BBOX, POLYGON}))

    assert single.capability is POINT
    assert single.produces == {BBOX, POLYGON}
    assert MULTI_TASK.produces == {BBOX, MASK}
    with pytest.raises(ValueError, match="read prompts or offers"):
        _ = MULTI_TASK.capability


@pytest.mark.parametrize("produces", [["nope"], "bbox", [None]], ids=["unknown", "string", "none"])
def test_a_legacy_shape_that_is_not_a_shape_is_a_validation_error(produces: object) -> None:
    with pytest.raises(ValidationError):
        ServedFamily.model_validate({"capability": "point_suggest", "produces": produces})
