# usage: from visionset.kernel.domain.ring_area import covered_area
"""The area a closed ring of vertices covers.

:func:`shoelace_area` is exact for a ring that does not cross itself, and wrong for
one that does: the lobes of a bow-tie wind in opposite directions and cancel.
:func:`covered_area` is the area inside the ring under the even-odd rule, the one
:func:`~visionset.kernel.domain.raster_mask.rasterize_polygon` lights pixels by, and is
the shoelace area to the last bit whenever the two agree.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from fractions import Fraction
from itertools import groupby, pairwise
from math import fsum, isfinite

Point = tuple[float, float]
#: An edge's extent along the sweep and across it, its place in the ring, and its ends.
_Edge = tuple[float, float, float, float, int, Point, Point]

#: Above the rounding error of a two-by-two determinant of coordinate differences.
_SIDE_ERROR = 1e-15
#: The shoelace sum's own rounding error, relative to the largest coordinates.
_ROUNDING = 1e-12


def shoelace_area(points: Sequence[Point]) -> float:
    """The unsigned shoelace area, whichever way the ring winds."""
    total = 0.0
    for index, (x1, y1) in enumerate(points):
        x2, y2 = points[(index + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2


def covered_area(points: Sequence[Point], *, shoelace: float | None = None) -> float:
    """The area inside the ring under the even-odd rule, crossings included.

    ``shoelace`` is the caller's own unsigned shoelace area, given back as it is wherever
    the two agree: summing in another way can differ in the last bit.
    """
    if shoelace is None:
        shoelace = shoelace_area(points)
    if not isfinite(shoelace):
        return shoelace
    ring = [point for point, _ in groupby(points)]
    if not _meets_itself(ring):
        return shoelace
    covered = _even_odd_area([(Fraction(x), Fraction(y)) for x, y in ring])
    rounding = _ROUNDING * max(abs(x) for x, _ in ring) * max(abs(y) for _, y in ring)
    return shoelace if abs(covered - shoelace) <= rounding else covered


def _meets_itself(ring: list[Point]) -> bool:
    """Whether two edges that are not neighbours cross or touch, decided exactly."""
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring = ring[:-1]
    count = len(ring)
    if count < 4:
        return False
    closed = [*ring, ring[0]]
    xs, ys = [x for x, _ in ring], [y for _, y in ring]
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    climbed = sum(abs(y1 - y0) for (_, y0), (_, y1) in pairwise(closed))
    crossed = sum(abs(x1 - x0) for (x0, _), (x1, _) in pairwise(closed))
    # Sweeping along the axis fewer edges overlap on keeps the active list short.
    if climbed * width > crossed * height:
        closed = [(y, x) for x, y in closed]
    edges: list[_Edge] = sorted(
        (min(a[1], b[1]), max(a[1], b[1]), min(a[0], b[0]), max(a[0], b[0]), index, a, b)
        for index, (a, b) in enumerate(pairwise(closed))
    )
    active: list[_Edge] = []
    for edge in edges:
        low, _, left, right, index, a, b = edge
        active = [other for other in active if other[1] >= low]
        for _, _, other_left, other_right, other_index, c, d in active:
            if other_left > right or other_right < left:
                continue
            if abs(index - other_index) in (1, count - 1):
                continue
            if _side(a, b, c) * _side(a, b, d) <= 0 and _side(c, d, a) * _side(c, d, b) <= 0:
                return True
        active.append(edge)
    return False


def _side(a: Point, b: Point, point: Point) -> int:
    """Which side of the line ``a`` to ``b`` the point is on: -1, 0 or 1, exactly."""
    left = (b[0] - a[0]) * (point[1] - a[1])
    right = (b[1] - a[1]) * (point[0] - a[0])
    rough = left - right
    if abs(rough) > _SIDE_ERROR * (abs(left) + abs(right)):
        return 1 if rough > 0 else -1
    ax, ay = Fraction(a[0]), Fraction(a[1])
    exact = (Fraction(b[0]) - ax) * (Fraction(point[1]) - ay)
    exact -= (Fraction(b[1]) - ay) * (Fraction(point[0]) - ax)
    return (exact > 0) - (exact < 0)


def _even_odd_area(ring: Sequence[tuple[Fraction, Fraction]]) -> float:
    """The even-odd area, summed over the horizontal slabs between consecutive vertices.

    Edges are ordered, matched and crossed exactly, so a ring that only retraces itself
    is exactly 0. Only the sum is rounded: its exact denominator grows with every vertex.
    """
    edges = sorted(
        (min(a, b, key=lambda p: p[1]), max(a, b, key=lambda p: p[1]))
        for a, b in pairwise([*ring, ring[0]])
        if a[1] != b[1]
    )
    edges.sort(key=lambda edge: edge[0][1])
    levels = sorted({y for _, y in ring})
    parts: list[float] = []
    waiting = 0
    active: list[tuple[tuple[Fraction, Fraction], Fraction, Fraction]] = []
    for top, bottom in pairwise(levels):
        active = [edge for edge in active if edge[2] > top]
        while waiting < len(edges) and edges[waiting][0][1] == top:
            start, end = edges[waiting]
            active.append((start, (end[0] - start[0]) / (end[1] - start[1]), end[1]))
            waiting += 1
        spans = [(x + (top - y) * slope, x + (bottom - y) * slope) for (x, y), slope, _ in active]
        parts.extend(_slab_parts(spans, bottom - top))
    return fsum(parts)


def _slab_parts(spans: list[tuple[Fraction, Fraction]], height: Fraction) -> Iterator[float]:
    """The signed areas left of each line crossing a slab, which sum to its even-odd area.

    Each line is given by its positions at the slab's two ends.
    """
    # Coincident lines cancel in pairs, so any two left cross at one level at most.
    lines = [span for span, same in groupby(sorted(spans)) if len(list(same)) % 2]
    crossings: list[list[Fraction]] = [[] for _ in lines]
    order: list[int] = []
    for index, (top, bottom) in enumerate(lines):
        place = len(order)
        while place and lines[order[place - 1]][1] > bottom:
            place -= 1
            other = order[place]
            gap = top - lines[other][0]
            level = gap / (gap + lines[other][1] - bottom)
            crossings[index].append(level)
            crossings[other].append(level)
        order.insert(place, index)
    for index, (top, bottom) in enumerate(lines):
        sign = 1 if index % 2 else -1
        start = Fraction(0)
        # A line swaps between opening and closing the inside wherever it crosses another.
        for end in [*sorted(crossings[index]), Fraction(1)]:
            middle = top + (bottom - top) * (start + end) / 2
            yield sign * float(height * (end - start) * middle)
            sign, start = -sign, end
