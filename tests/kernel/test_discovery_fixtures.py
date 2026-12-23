"""Discovery fixtures: manifest validation, held-out isolation and the matching rule's ambiguity."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError
from scripts.build_discovery_fixture import build_fixture

from visionset.kernel.domain import BboxGeometry
from visionset.kernel.domain.discovery_fixtures import (
    DiscoveryFixture,
    FixtureImage,
    FixtureReference,
    FixtureRegion,
    MatchingRule,
    Outcome,
    Partition,
    Scenario,
    Verification,
    judge,
)
from visionset.kernel.domain.raster_mask import mask_from_rows
from visionset.kernel.domain.schema import GeometryType
from visionset.kernel.domain.sequence_benchmark import BenchmarkLeakage
from visionset.kernel.domain.tracking import box_iou

HASH = "{:064x}".format


def box(x: float, y: float, w: float = 50, h: float = 50) -> BboxGeometry:
    return BboxGeometry(x=x, y=y, width=w, height=h)


def ref(
    ident: str, bbox: BboxGeometry, state: Verification = Verification.VERIFIED, cls: str = "car"
) -> FixtureReference:
    return FixtureReference(
        id=ident,
        label_class=cls,
        kind=GeometryType.BBOX,
        bbox=bbox,
        verification=state,
        verified_by="check" if state is Verification.VERIFIED else None,
    )


def image(n: int, partition: Partition = Partition.HELD_OUT, **over: Any) -> FixtureImage:
    values: dict[str, Any] = {
        "name": f"i{n}",
        "group": f"g{n}",
        "source_id": UUID(int=n + 1),
        "content_hash": HASH(n + 1),
        "width": 640,
        "height": 480,
        "partition": partition,
        "complete": True,
        "references": (ref("a", box(0, 0)),),
    }
    values.update(over)
    return FixtureImage(**values)


def fixture(*images: FixtureImage, **over: Any) -> DiscoveryFixture:
    probe = DiscoveryFixture.model_construct(images=images)
    values: dict[str, Any] = {
        "id": "f",
        "provenance": {"origin": "synthetic", "licence": "CC0-1.0", "description": "d", "seed": 1},
        "images": images,
        "denominators": probe.counts(),
    }
    values.update(over)
    return DiscoveryFixture(**values)


def test_generated_fixture_is_deterministic_isolated_and_covers_every_scenario() -> None:
    first, again = build_fixture(), build_fixture()
    assert first.model_dump_json() == again.model_dump_json()
    assert build_fixture(seed=7).model_dump_json() != first.model_dump_json()
    first.assert_isolated()
    for partition in Partition:
        seen = {tag for one in first.images_in(partition) for tag in one.scenarios}
        assert seen == set(Scenario)
    held_out = first.denominators[Partition.HELD_OUT]
    assert held_out.unverified == 0 and held_out.ambiguous > 0
    assert held_out.references == held_out.verified + held_out.ambiguous
    assert first.denominators[Partition.ADAPTIVE].unverified > 0
    assert len(DiscoveryFixture.model_validate_json(first.model_dump_json()).images) == len(
        first.images
    )


def test_each_generated_scenario_has_the_content_its_tag_promises() -> None:
    for one in build_fixture().images:
        (tag,) = one.scenarios
        boxes = [r.bbox for r in one.references]
        if tag is Scenario.DENSE:
            assert len(boxes) >= 10
        elif tag is Scenario.SPARSE:
            assert 1 <= len(boxes) <= 2
        elif tag is Scenario.SMALL:
            assert all(max(b.width, b.height) < 20 for b in boxes)
        else:
            overlapping = [
                r
                for r in one.references
                if any(o is not r and box_iou(r.bbox, o.bbox) > 0 for o in one.references)
            ]
            assert len(overlapping) == len(boxes)
            assert any(r.verification is Verification.VERIFIED for r in overlapping[1::2])
            if one.partition is Partition.HELD_OUT:
                assert any(r.verification is Verification.AMBIGUOUS for r in overlapping)


def test_a_denominator_that_is_not_the_reference_count_is_refused() -> None:
    good = fixture(image(1))
    wrong = good.denominators[Partition.HELD_OUT].model_copy(update={"references": 5})
    with pytest.raises(ValidationError, match="denominators"):
        fixture(image(1), denominators={**good.denominators, Partition.HELD_OUT: wrong})


def test_a_held_out_image_that_is_not_trustworthy_is_refused() -> None:
    for over, match in (
        ({"complete": False}, "must be complete"),
        ({"references": (ref("a", box(0, 0), Verification.UNVERIFIED),)}, "unverified"),
        ({"references": (ref("a", box(0, 0)), ref("a", box(60, 0)))}, "distinct"),
        ({"scenarios": (Scenario.DENSE, Scenario.SPARSE)}, "exclude"),
    ):
        with pytest.raises(ValidationError, match=match):
            image(1, **over)
            pytest.fail(f"{(over, match)!r} was accepted")


def test_verification_and_geometry_must_agree_with_the_reference() -> None:
    with pytest.raises(ValidationError, match="verifier"):
        FixtureReference(
            id="a",
            label_class="car",
            kind=GeometryType.BBOX,
            bbox=box(0, 0),
            verification=Verification.UNVERIFIED,
            verified_by="me",
        )
    with pytest.raises(ValidationError, match="mask geometry"):
        FixtureReference(
            id="a",
            label_class="car",
            kind=GeometryType.MASK,
            bbox=box(0, 0),
            verification=Verification.UNVERIFIED,
        )
    masked = FixtureReference(
        id="a",
        label_class="car",
        kind=GeometryType.MASK,
        bbox=box(0, 0, 4, 4),
        geometry=mask_from_rows([[1] * 8 for _ in range(8)]),
        verification=Verification.UNVERIFIED,
    )
    assert masked.shape() is masked.geometry


def test_provenance_is_reproducible_or_cited() -> None:
    with pytest.raises(ValidationError, match="seed"):
        fixture(image(1), provenance={"origin": "synthetic", "licence": "x", "description": "d"})
    with pytest.raises(ValidationError, match="published"):
        fixture(image(1), provenance={"origin": "public", "licence": "x", "description": "d"})


def test_a_held_out_image_sharing_anything_with_an_adaptive_one_leaks() -> None:
    for shared, what in (
        ("group", "group"),
        ("source_id", "source"),
        ("content_hash", "content hash"),
    ):
        adaptive = image(1, Partition.ADAPTIVE)
        held = image(2, **{shared: getattr(adaptive, shared)})
        with pytest.raises(BenchmarkLeakage, match=f"share a {what}"):
            fixture(adaptive, held).assert_isolated()
            pytest.fail(f"{(shared, what)!r} was accepted")
        fixture(adaptive, image(2)).assert_isolated()


def test_groups_leak_regardless_of_case() -> None:
    with pytest.raises(BenchmarkLeakage, match="group"):
        fixture(
            image(1, Partition.ADAPTIVE, group="Scene"), image(2, group="scene")
        ).assert_isolated()


def test_sharing_within_one_side_is_not_leakage() -> None:
    fixture(
        image(1, Partition.ADAPTIVE, group="a", source_id=UUID(int=50)),
        image(2, Partition.ADAPTIVE, group="b", source_id=UUID(int=50)),
        image(3, group="h", source_id=UUID(int=60)),
        image(4, group="h", source_id=UUID(int=61)),
    ).assert_isolated()


def test_a_fixture_without_a_held_out_image_cannot_be_isolated() -> None:
    with pytest.raises(ValueError, match="held-out"):
        fixture(image(1, Partition.ADAPTIVE)).assert_isolated()


RULE = MatchingRule()


def test_a_prediction_matches_the_overlapping_reference_of_its_class() -> None:
    scene = image(1)
    hit = judge(RULE, scene, "car", box(2, 2))
    assert (hit.outcome, hit.reference_id) == (Outcome.MATCH, "a")
    assert judge(RULE, scene, "van", box(2, 2)).outcome is Outcome.UNMATCHED
    assert judge(MatchingRule(class_aware=False), scene, "van", box(2, 2)).outcome is Outcome.MATCH


def test_overlap_near_the_threshold_is_ambiguous_not_a_miss() -> None:
    scene = image(1, references=(ref("a", box(0, 0, 100, 100)),))
    assert judge(RULE, scene, "car", box(0, 0, 100, 100)).outcome is Outcome.MATCH
    assert judge(RULE, scene, "car", box(0, 0, 100, 48)).outcome is Outcome.AMBIGUOUS
    assert judge(RULE, scene, "car", box(0, 0, 100, 48)).reason == "threshold"
    assert judge(RULE, scene, "car", box(0, 0, 100, 30)).outcome is Outcome.UNMATCHED
    assert judge(MatchingRule(threshold_band=0.0), scene, "car", box(0, 0, 100, 48)).outcome is (
        Outcome.UNMATCHED
    )


def test_a_tie_between_two_references_is_ambiguous_unless_one_is_clearly_better() -> None:
    twins = image(1, references=(ref("a", box(0, 0, 100, 100)), ref("b", box(10, 0, 100, 100))))
    tied = judge(RULE, twins, "car", box(5, 0, 100, 100))
    assert (tied.outcome, tied.reason) == (Outcome.AMBIGUOUS, "tie")
    clear = judge(RULE, twins, "car", box(0, 0, 100, 100))
    assert (clear.outcome, clear.reference_id) == (Outcome.MATCH, "a")


def test_a_contested_reference_is_never_a_hit() -> None:
    scene = image(1, references=(ref("a", box(0, 0), Verification.AMBIGUOUS),))
    verdict = judge(RULE, scene, "car", box(0, 0))
    assert (verdict.outcome, verdict.reason) == (Outcome.AMBIGUOUS, "reference")


def test_ignored_and_negative_regions_hold_unmatched_predictions_only() -> None:
    scene = image(
        1,
        ignored=(FixtureRegion(bbox=box(200, 0, 100, 100)),),
        negatives=(FixtureRegion(bbox=box(400, 0, 100, 100), label_class="person"),),
    )
    assert judge(RULE, scene, "car", box(210, 10)).outcome is Outcome.IGNORED
    assert judge(RULE, scene, "person", box(410, 10)).outcome is Outcome.NEGATIVE
    assert judge(RULE, scene, "car", box(410, 10)).outcome is Outcome.UNMATCHED
    assert judge(RULE, scene, "car", box(0, 0)).outcome is Outcome.MATCH


def test_masks_are_matched_by_mask_iou_and_by_extent_for_a_box_prediction() -> None:
    rows = [[1 if 10 <= x < 40 and 10 <= y < 40 else 0 for x in range(64)] for y in range(64)]
    solid = mask_from_rows(rows)
    scene = image(
        1,
        references=(
            FixtureReference(
                id="m",
                label_class="car",
                kind=GeometryType.MASK,
                bbox=box(10, 10, 30, 30),
                geometry=solid,
                verification=Verification.VERIFIED,
                verified_by="check",
            ),
        ),
    )
    assert judge(RULE, scene, "car", box(10, 10, 30, 30), solid).outcome is Outcome.MATCH
    assert judge(RULE, scene, "car", box(10, 10, 30, 30)).outcome is Outcome.MATCH
    assert judge(RULE, scene, "car", box(10, 10, 30, 12)).outcome is Outcome.UNMATCHED
