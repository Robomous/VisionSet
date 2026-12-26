"""Which proposals restate a stored label: same class, same shape type, nearly the same place."""

from __future__ import annotations

from uuid import UUID

import pytest

from visionset.kernel.domain import (
    Annotation,
    BboxGeometry,
    KeypointsGeometry,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    Proposal,
)
from visionset.kernel.domain import already_labeled as rule
from visionset.kernel.domain.already_labeled import matching_stored_labels
from visionset.kernel.domain.geometry import Geometry
from visionset.kernel.domain.prediction_comparison import METRIC_GEOMETRY, overlap
from visionset.kernel.domain.raster_mask import rasterize_polygon
from visionset.kernel.domain.schema import GeometryType


def _matches(proposed: Geometry, stored: Geometry, *, stored_class: str = "car") -> bool:
    proposal = Proposal(id=UUID(int=1), label_class="car", confidence=0.5, geometry=proposed)
    label = Annotation(
        id=UUID(int=2),
        asset_id=UUID(int=0),
        label_class=stored_class,
        schema_version=1,
        geometry=stored,
        provenance="human",
    )
    return matching_stored_labels([proposal], [label]) == (proposal.id,)


def _box(width: float, *, x: float = 0) -> BboxGeometry:
    return BboxGeometry(x=x, y=0, width=width, height=100)


def _ring(width: float, *, x: float = 0) -> PolygonGeometry:
    return PolygonGeometry(points=[(x, 0), (x + width, 0), (x + width, 100), (x, 100)])


def _mask(width: float, *, x: float = 0) -> MaskGeometry:
    return rasterize_polygon(_ring(width, x=x), height=120, width=300)


@pytest.mark.parametrize("shape", [_box, _ring, _mask])
def test_the_threshold_is_inclusive_and_holds_for_every_measured_shape(shape) -> None:  # type: ignore[no-untyped-def]
    assert _matches(shape(100), shape(100))
    assert _matches(shape(95), shape(100))
    assert _matches(shape(100), shape(95))
    assert not _matches(shape(94), shape(100))
    assert not _matches(shape(100, x=20), shape(100))
    assert not _matches(shape(100, x=150), shape(100))


def test_another_class_or_another_shape_type_at_the_same_place_is_not_a_match() -> None:
    assert not _matches(_box(100), _box(100), stored_class="truck")
    assert not _matches(_box(100), _ring(100))


@pytest.mark.parametrize(
    ("same", "moved"),
    [
        (
            ObbGeometry(cx=50, cy=50, width=40, height=20, angle=0.3),
            ObbGeometry(cx=50, cy=50, width=40, height=20, angle=0.3001),
        ),
        (
            PolylineGeometry(points=[(0, 0), (10, 10)]),
            PolylineGeometry(points=[(0, 0), (10, 10.001)]),
        ),
        (
            KeypointsGeometry(points=[(0, 0), (10, 10)]),
            KeypointsGeometry(points=[(0, 0), (10, 10.001)]),
        ),
        # A polygon with no area is measured by nothing.
        (
            PolygonGeometry(points=[(0, 0), (10, 10), (20, 20)]),
            PolygonGeometry(points=[(0, 0), (10, 10), (20, 20.001)]),
        ),
    ],
)
def test_a_shape_nothing_measures_matches_only_when_equal(same: Geometry, moved: Geometry) -> None:
    assert _matches(same.model_copy(deep=True), same)
    assert not _matches(moved, same)


def test_matches_are_named_in_proposal_order_and_one_label_may_answer_for_several() -> None:
    shapes = [_box(100, x=500), _box(100), _box(100, x=300), _box(99)]
    proposals = [
        Proposal(id=UUID(int=9 - n), label_class="car", confidence=0.5, geometry=shape)
        for n, shape in enumerate(shapes)
    ]
    stored = [
        Annotation(
            asset_id=UUID(int=0),
            label_class="car",
            schema_version=1,
            geometry=shape,
            provenance="human",
        )
        for shape in (_box(100), _box(100, x=500))
    ]
    assert matching_stored_labels(proposals, stored) == (
        proposals[0].id,
        proposals[1].id,
        proposals[3].id,
    )
    assert matching_stored_labels(proposals, []) == ()


def test_ruling_a_pair_out_early_never_changes_the_answer() -> None:
    corners = [-3.5, 0.0, 0.5, 1 / 3, 2.0]
    rings = [
        PolygonGeometry(points=[(x, y), (x + side, y + 0.5), (x + side / 2, y + side)])
        for x in corners
        for y in (-1.5, 0.25)
        for side in (3.0, 20.0, 20.5)
    ]
    masks: list[Geometry] = [
        rasterize_polygon(_ring(width, x=x), height=100, width=60)
        for x in (0, 1, 2)
        for width in (20, 21, 40)
    ]
    for shapes, kind in ((rings, GeometryType.POLYGON), (masks, GeometryType.MASK)):
        (metric,) = [one for one, measured in METRIC_GEOMETRY.items() if measured is kind]
        for first in shapes:
            for second in shapes:
                measured = overlap(metric, first, second)
                expected = measured is not None and measured >= rule.ALREADY_LABELED_OVERLAP
                assert _matches(first, second) is (expected or first == second)


def test_shapes_of_unlike_size_are_never_compared_pixel_by_pixel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def compared(*_: object) -> float:
        raise AssertionError("the pair was compared")

    monkeypatch.setattr(rule, "overlap", compared)
    assert not _matches(_ring(100), _ring(50))
    assert not _matches(_mask(100), _mask(50))
    assert not _matches(_ring(100), _ring(100, x=20))
