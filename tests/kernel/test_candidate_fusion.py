from __future__ import annotations

from uuid import UUID

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    Annotation,
    BboxGeometry,
    ClassificationGeometry,
    FusionCandidate,
    FusionDisposition,
    FusionMode,
    FusionOutcome,
    FusionPolicy,
    PolygonGeometry,
    fuse_candidates,
)


def box(x: float, y: float, size: float = 10.0) -> BboxGeometry:
    return BboxGeometry(x=x, y=y, width=size, height=size)


def candidate(
    key: str, x: float, y: float, confidence: float, label_class: str = "car"
) -> FusionCandidate:
    return FusionCandidate(
        key=key, label_class=label_class, confidence=confidence, geometry=box(x, y)
    )


def reviewed(x: float, y: float, label_class: str = "car") -> Annotation:
    return Annotation(
        asset_id=UUID(int=1),
        label_class=label_class,
        schema_version=1,
        geometry=box(x, y),
        provenance="human",
    )


def dispositions(outcome: FusionOutcome) -> dict[str, FusionDisposition]:
    return {decision.candidate: decision.disposition for decision in outcome.decisions}


def test_duplicates_collapse_and_distinct_objects_survive() -> None:
    outcome = fuse_candidates(
        [
            candidate("a", 0, 0, 0.8),
            candidate("b", 1, 0, 0.9),
            candidate("c", 50, 50, 0.4),
        ]
    )

    assert [kept.key for kept in outcome.kept] == ["b", "c"]
    assert outcome.kept[0].members == ("b", "a")
    assert outcome.kept[0].geometry == box(1, 0)
    suppressed = next(d for d in outcome.decisions if d.candidate == "a")
    assert suppressed.disposition is FusionDisposition.SUPPRESSED
    assert suppressed.by == "b"
    assert suppressed.iou == pytest.approx(90 / 110)
    assert suppressed.threshold == 0.5
    assert dispositions(outcome)["c"] is FusionDisposition.KEPT


def test_classes_are_kept_apart_unless_class_awareness_is_off() -> None:
    pair = [candidate("car", 0, 0, 0.9), candidate("truck", 1, 0, 0.8, label_class="truck")]

    assert len(fuse_candidates(pair).kept) == 2
    merged = fuse_candidates(pair, policy=FusionPolicy(class_aware=False))
    assert [kept.key for kept in merged.kept] == ["car"]


def test_shapes_of_different_types_are_never_compared() -> None:
    polygon = FusionCandidate(
        key="p",
        label_class="car",
        confidence=0.5,
        geometry=PolygonGeometry(points=[(0, 0), (10, 0), (10, 10), (0, 10)]),
    )

    outcome = fuse_candidates([candidate("b", 0, 0, 0.9), polygon])

    assert {kept.key for kept in outcome.kept} == {"b", "p"}


def test_a_shape_with_no_extent_is_always_kept() -> None:
    tags = [
        FusionCandidate(key=k, label_class="car", confidence=0.5, geometry=ClassificationGeometry())
        for k in ("t1", "t2")
    ]

    assert len(fuse_candidates(tags).kept) == 2


def test_a_class_threshold_replaces_the_run_threshold() -> None:
    pair = [candidate("a", 0, 0, 0.9), candidate("b", 3, 0, 0.8)]  # IoU 70/130

    assert len(fuse_candidates(pair).kept) == 1
    strict = FusionPolicy(class_iou_threshold={"car": 0.6})
    outcome = fuse_candidates(pair, policy=strict)
    assert len(outcome.kept) == 2


def test_fuse_mode_weights_box_corners_by_confidence() -> None:
    outcome = fuse_candidates(
        [candidate("a", 0, 0, 0.75), candidate("b", 2, 0, 0.25)],
        policy=FusionPolicy(mode=FusionMode.FUSE),
    )

    (kept,) = outcome.kept
    assert kept.key == "a"
    assert kept.confidence == 0.75
    assert kept.geometry == BboxGeometry(x=0.5, y=0.0, width=10.0, height=10.0)
    assert dispositions(outcome) == {
        "a": FusionDisposition.FUSED,
        "b": FusionDisposition.SUPPRESSED,
    }


def test_shapes_other_than_boxes_are_never_deduplicated() -> None:
    # Bounding-box IoU 0.81, yet the two triangles share no area.
    first = PolygonGeometry(points=[(0, 0), (10, 0), (10, 10)])
    second = PolygonGeometry(points=[(0, 1), (0, 10), (9, 10)])
    outcome = fuse_candidates(
        [
            FusionCandidate(key="a", label_class="car", confidence=0.9, geometry=first),
            FusionCandidate(key="b", label_class="car", confidence=0.8, geometry=second),
        ],
        annotations=[reviewed(0, 0).model_copy(update={"geometry": first})],
        policy=FusionPolicy(mode=FusionMode.FUSE),
    )

    assert [(k.key, k.geometry) for k in outcome.kept] == [("a", first), ("b", second)]
    assert set(dispositions(outcome).values()) == {FusionDisposition.KEPT}


def test_touching_boxes_share_no_area_and_are_kept_even_at_zero() -> None:
    touching = [candidate("a", 0, 0, 0.9), candidate("b", 10, 0, 0.8)]

    assert len(fuse_candidates(touching, policy=FusionPolicy(iou_threshold=0.0)).kept) == 2


def test_a_candidate_repeating_an_existing_label_is_covered_and_the_label_untouched() -> None:
    label = reviewed(0, 0)
    elsewhere = reviewed(0, 0, label_class="truck")

    outcome = fuse_candidates(
        [candidate("dup", 1, 0, 0.99), candidate("new", 50, 50, 0.5)],
        annotations=[label, elsewhere],
    )

    assert [kept.key for kept in outcome.kept] == ["new"]
    covered = outcome.decisions[0]
    assert (covered.candidate, covered.disposition, covered.by) == (
        "dup",
        FusionDisposition.COVERED,
        str(label.id),
    )
    assert {d.by for d in outcome.decisions} <= {None, str(label.id)}


def test_a_covered_candidate_absorbs_nothing() -> None:
    outcome = fuse_candidates(
        [candidate("dup", 3, 0, 0.9), candidate("near", 6, 0, 0.8)],
        annotations=[reviewed(0, 0)],
    )

    assert [kept.key for kept in outcome.kept] == ["near"]


def test_the_outcome_does_not_depend_on_input_order() -> None:
    tied = [
        candidate("x", 1, 0, 0.7),
        candidate("y", 0, 0, 0.7),
        candidate("z", 40, 0, 0.7),
        candidate("w", 0, 1, 0.7, label_class="bus"),
    ]

    outcomes = {fuse_candidates(order).model_dump_json() for order in (tied, tied[::-1])}

    assert len(outcomes) == 1
    # Equal confidence: class name, then top, then left decide.
    assert [kept.key for kept in fuse_candidates(tied).kept] == ["w", "y", "z"]


def test_repeated_keys_are_refused() -> None:
    with pytest.raises(ValueError, match="repeated: \\['a'\\]"):
        fuse_candidates([candidate("a", 0, 0, 0.9), candidate("a", 50, 50, 0.9)])


def test_an_invalid_policy_is_refused() -> None:
    for policy in (
        {"iou_threshold": 1.5},
        {"iou_threshold": float("nan")},
        {"class_iou_threshold": {"car": -0.1}},
        {"mode": "average"},
        {"unknown": True},
    ):
        with pytest.raises(ValidationError):
            FusionPolicy.model_validate(policy)
            pytest.fail(f"{policy!r} was accepted")


def test_an_empty_input_is_an_empty_outcome() -> None:
    outcome = fuse_candidates([], annotations=[reviewed(0, 0)])

    assert outcome.kept == () and outcome.decisions == ()


def test_threshold_one_merges_nothing_and_zero_merges_any_overlap() -> None:
    same = [candidate("a", 0, 0, 0.9), candidate("b", 0, 0, 0.8), candidate("c", 9, 9, 0.7)]

    assert len(fuse_candidates(same, policy=FusionPolicy(iou_threshold=1.0)).kept) == 3
    assert len(fuse_candidates(same, policy=FusionPolicy(iou_threshold=0.0)).kept) == 1


def test_annotation_ids_are_compared_in_id_order() -> None:
    first = reviewed(0, 0).model_copy(update={"id": UUID(int=2)})
    second = reviewed(0, 0).model_copy(update={"id": UUID(int=1)})

    outcome = fuse_candidates([candidate("a", 0, 0, 0.9)], annotations=[first, second])

    assert outcome.decisions[0].by == str(UUID(int=1))
