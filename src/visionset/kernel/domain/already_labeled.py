# usage: from visionset.kernel.domain.already_labeled import matching_stored_labels
"""Which proposals restate a label the asset already carries.

A proposal matches a stored label of the same class and the same geometry type
when the two overlap by at least :data:`ALREADY_LABELED_OVERLAP`. The threshold is
strict on purpose: distinct objects of one class may overlap heavily and must
still be offered. Geometry no metric measures (a rotated box, a polyline, a pose,
a degenerate shape) matches only when it is equal.

A match is a statement, not a refusal: nothing here stops an acceptance.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from functools import cached_property
from typing import Final
from uuid import UUID

from visionset.kernel.domain.annotation import Annotation
from visionset.kernel.domain.geometry import Geometry, MaskGeometry, PolygonGeometry, mask_runs
from visionset.kernel.domain.prediction_comparison import (
    METRIC_GEOMETRY,
    GeometryMetric,
    measurable,
    overlap,
)
from visionset.kernel.domain.proposals import Proposal
from visionset.kernel.domain.raster_mask import rasterize_polygon
from visionset.kernel.domain.rle import runs_area, runs_bounds
from visionset.kernel.domain.schema import GeometryType

ALREADY_LABELED_OVERLAP: Final = 0.95
"""The least overlap, inclusive, at which a proposal restates a stored label of its class."""

_METRIC_OF: Final = {geometry: metric for metric, geometry in METRIC_GEOMETRY.items()}


class _Shape:
    """A geometry with the bounds that rule a pair out before its pixels are compared."""

    def __init__(self, geometry: Geometry) -> None:
        self.geometry = geometry
        self.metric: GeometryMetric | None = _METRIC_OF.get(GeometryType(geometry.type))

    @cached_property
    def measurable(self) -> bool:
        return self.metric is not None and measurable(self.metric, self.geometry)

    @cached_property
    def _runs(self) -> tuple[int, ...]:
        assert isinstance(self.geometry, MaskGeometry)
        return mask_runs(self.geometry)

    @cached_property
    def bounds(self) -> tuple[int, int, int, int]:
        """``(x0, y0, x1, y1)`` holding every pixel the shape lights, ends exclusive."""
        if isinstance(self.geometry, MaskGeometry):
            return runs_bounds(self._runs, self.geometry.size[0]) or (0, 0, 0, 0)
        assert isinstance(self.geometry, PolygonGeometry)
        xs = [x for x, _ in self.geometry.points]
        ys = [y for _, y in self.geometry.points]
        return math.floor(min(xs)), math.floor(min(ys)), math.ceil(max(xs)), math.ceil(max(ys))

    @cached_property
    def pixels(self) -> tuple[int, int]:
        """The fewest and most pixels the shape can light, wherever its frame starts."""
        if isinstance(self.geometry, MaskGeometry):
            area = runs_area(self._runs)
            return area, area
        assert isinstance(self.geometry, PolygonGeometry)
        left, top, right, bottom = self.bounds
        moved = [(x - left, y - top) for x, y in self.geometry.points]
        lit = rasterize_polygon(
            PolygonGeometry(points=moved), height=bottom - top + 1, width=right - left + 1
        )
        area = runs_area(mask_runs(lit))
        # Moving the frame rounds the vertices again, which can only change pixels whose
        # centre lies on an edge, and an edge passes at most this many centres.
        slack = sum(
            math.ceil(abs(x1 - x0) + abs(y1 - y0)) + 2
            for (x0, y0), (x1, y1) in zip(moved, moved[1:] + moved[:1], strict=True)
        )
        return max(area - slack, 0), area + slack


def _may_match(first: _Shape, second: _Shape) -> bool:
    """``False`` only when the overlap is certain to fall short of the threshold."""
    if first.metric is GeometryMetric.BOX_IOU:
        return True
    a, b = first.bounds, second.bounds
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return False
    shared = min(width * height, first.pixels[1], second.pixels[1])
    union = max(first.pixels[0], second.pixels[0])
    return union == 0 or shared / union >= ALREADY_LABELED_OVERLAP


def _overlaps(proposed: _Shape, stored: _Shape) -> bool:
    if proposed.metric is None or not (proposed.measurable and stored.measurable):
        return False
    if not _may_match(proposed, stored):
        return False
    measured = overlap(proposed.metric, proposed.geometry, stored.geometry)
    return measured is not None and measured >= ALREADY_LABELED_OVERLAP


def _restates_any(proposed: _Shape, stored: Sequence[_Shape]) -> bool:
    # Equality first over all of them: it spares a repeated run every pixel comparison.
    return any(proposed.geometry == one.geometry for one in stored) or any(
        _overlaps(proposed, one) for one in stored
    )


def matching_positions(
    shapes: Iterable[tuple[str, Geometry]], stored: Iterable[Annotation]
) -> tuple[int, ...]:
    """The positions of the ``(label_class, geometry)`` pairs that restate one of ``stored``.

    ``stored`` is the labels of the shapes' own asset, whoever wrote them.
    """
    labels: defaultdict[tuple[str, str], list[_Shape]] = defaultdict(list)
    for one in stored:
        labels[one.label_class, one.geometry.type].append(_Shape(one.geometry))
    matched: list[int] = []
    for position, (label_class, geometry) in enumerate(shapes):
        rivals = labels.get((label_class, geometry.type))
        if rivals is None:
            continue
        if _restates_any(_Shape(geometry), rivals):
            matched.append(position)
    return tuple(matched)


def matching_stored_labels(
    proposals: Iterable[Proposal], stored: Iterable[Annotation]
) -> tuple[UUID, ...]:
    """The ids of the proposals that restate one of ``stored``, in proposal order."""
    listed = tuple(proposals)
    matched = matching_positions(((one.label_class, one.geometry) for one in listed), stored)
    return tuple(listed[position].id for position in matched)
