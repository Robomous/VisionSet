"""Mask to geometry: the whole pipeline, driven with literals.

No torch anywhere here, which is the point of ``masks`` being written over plain
sequences: the part of a segmentation adapter that can be wrong about *shape* is
provable on any machine, and the part that needs a GPU is the part that produces
the booleans rather than the part that reads them.

The four steps are tested one at a time and then together, because each of them
can be wrong in a way the next one hides — a hole left open still yields a
plausible outline, and a piece wrongly dropped still yields a plausible polygon
of whatever survived.
"""

from __future__ import annotations

import math
from itertools import pairwise

import pytest

from visionset.inference import masks
from visionset.inference.masks import (
    MAXIMUM_CLOSING_RADIUS,
    MINIMUM_FRAGMENT_SHARE,
    MINIMUM_TOLERANCE,
    Shaped,
    bbox_from,
    closing_radius,
    components,
    contour,
    filled,
    outline,
    polygon_at,
    shapes_from,
    simplified,
    smoothed,
    spans,
)
from visionset.kernel.domain import (
    BboxGeometry,
    GeometryType,
    PolygonGeometry,
)

POLYGON_ONLY = [GeometryType.POLYGON]
BOX_ONLY = [GeometryType.BBOX]
BOTH = [GeometryType.POLYGON, GeometryType.BBOX]


def disc(radius: int, *, width: int | None = None, height: int | None = None) -> list[list[bool]]:
    """A filled circle: the stand-in for an organic shape, and what the band was written for."""
    width = width or 2 * radius + 8
    height = height or 2 * radius + 8
    cx, cy = width // 2, height // 2
    return [
        [(x - cx) ** 2 + (y - cy) ** 2 <= radius * radius for x in range(width)]
        for y in range(height)
    ]


def blob(radius: int, lobes: int) -> list[list[bool]]:
    """A lobed disc: an outline whose curvature keeps changing."""
    import math

    width = height = 2 * radius + 12
    cx, cy = width // 2, height // 2
    return [
        [
            ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            <= radius * (1.0 + 0.18 * math.sin(math.atan2(y - cy, x - cx) * lobes))
            for x in range(width)
        ]
        for y in range(height)
    ]


def rect(
    x0: int, y0: int, x1: int, y1: int, *, width: int = 100, height: int = 100
) -> list[list[bool]]:
    return [[x0 <= x <= x1 and y0 <= y <= y1 for x in range(width)] for y in range(height)]


def empty(size: int = 10) -> list[list[bool]]:
    return [[False] * size for _ in range(size)]


def lit(mask: list[list[bool]]) -> int:
    return sum(sum(1 for cell in row if cell) for row in mask)


def _gap_between(one: tuple[float, float], other: tuple[float, float]) -> float:
    return ((one[0] - other[0]) ** 2 + (one[1] - other[1]) ** 2) ** 0.5


def distance_to_ring(point: tuple[float, float], ring: list[tuple[float, float]]) -> float:
    """How far a point is from the closed polyline through ``ring``.

    Its own arithmetic, not the module's: a check sharing it would share its mistakes.
    """
    px, py = point
    found = []
    for (sx, sy), (ex, ey) in zip(ring, [*ring[1:], ring[0]], strict=True):
        dx, dy = ex - sx, ey - sy
        length = dx * dx + dy * dy
        along = ((px - sx) * dx + (py - sy) * dy) / length if length else 0.0
        along = min(1.0, max(0.0, along))
        found.append(math.hypot(px - sx - along * dx, py - sy - along * dy))
    return min(found)


def stroke(
    start: tuple[int, int], end: tuple[int, int], *, width: int, size: int
) -> list[list[bool]]:
    """A straight line ``width`` pixels wide."""
    return [
        [distance_to_ring((x + 0.5, y + 0.5), [start, end]) <= width / 2 for x in range(size)]
        for y in range(size)
    ]


# --- the extent ---------------------------------------------------------------


def test_a_box_is_the_pixels_outer_edge() -> None:
    """Inclusive of the last lit pixel, so a 30-wide run is 30 wide and not 29."""
    assert bbox_from(rect(10, 20, 39, 49)) == BboxGeometry(x=10.0, y=20.0, width=30.0, height=30.0)


def test_one_lit_pixel_is_a_box_one_unit_across() -> None:
    """Not zero-area: the domain refuses that, and one pixel is a real thing to point at."""
    assert bbox_from(rect(5, 5, 5, 5)) == BboxGeometry(x=5.0, y=5.0, width=1.0, height=1.0)


def test_an_empty_mask_has_no_box() -> None:
    """A click on sky is an ordinary thing to do, and None is what it answers."""
    assert bbox_from(empty()) is None
    assert spans(empty()) == []


# --- step 1: which pieces ------------------------------------------------------


def speckled() -> list[list[int]]:
    """The repro: a 1-px speck in the topmost row, a 36-px object below-left.

    The speck owns the topmost-leftmost lit pixel, which is where the tracer
    starts from when nothing points it anywhere — so a click on the object used
    to lose to a single stray pixel.
    """
    mask = [[0] * 10 for _ in range(10)]
    mask[0][9] = 1  # 1-px speck, topmost row
    for y in range(3, 9):
        for x in range(1, 7):
            mask[y][x] = 1  # the real object, 36 px
    return mask


def islands() -> list[list[int]]:
    """Two solid squares of known area: 25 px on the left, 16 px on the right."""
    mask = [[0] * 24 for _ in range(12)]
    for y in range(2, 7):
        for x in range(1, 6):
            mask[y][x] = 1  # 5x5 = 25
    for y in range(3, 7):
        for x in range(14, 18):
            mask[y][x] = 1  # 4x4 = 16
    return mask


def test_one_piece_is_the_piece_under_the_click() -> None:
    """The first symptom this rule was written for: a shape from somewhere nobody clicked."""
    pieces = components(speckled(), at=[(3.0, 5.0)])
    assert len(pieces) == 1
    assert (pieces[0].x, pieces[0].y) == (1, 3)
    assert lit(list(pieces[0].mask)) == 36, "the 36-px object, not the 1-px speck"


def test_a_click_just_off_the_piece_falls_back_to_the_nearest_one() -> None:
    """A mask need not cover the exact pixel clicked, and that is not a refusal.

    The fallback is nearest-to-the-point rather than topmost-leftmost: the speck
    is nearer the top of the frame, the object is nearer the click.
    """
    pieces = components(speckled(), at=[(0.0, 5.0)])  # one pixel left of the object
    assert (pieces[0].x, pieces[0].y) == (1, 3)


def test_nearest_piece_compares_squared_distances_without_a_square_root_tie() -> None:
    """The smaller geometric distance wins even when its square roots round equal.

    These two one-pixel pieces are separate survivors. Their squared distances
    from the in-frame point differ by one ulp, while their square roots can
    round equal on a platform. Comparing the squared values keeps the answer
    the actual nearer piece rather than letting a libm tie fall back to reading
    order.
    """
    mask = [[0] * 64 for _ in range(64)]
    mask[12][11] = 1
    mask[26][44] = 1

    pieces = components(mask, at=[(27.660028289416932, 18.62279046066009)])

    assert (pieces[0].x, pieces[0].y) == (44, 26)


def test_a_speck_under_a_second_point_stays_dropped() -> None:
    pieces = components(speckled(), at=[(9.0, 0.0), (3.0, 5.0)])
    assert (pieces[0].x, pieces[0].y) == (1, 3)
    assert lit(pieces[0].mask) == 36


def tied() -> list[list[int]]:
    """Two five-pixel components, rooted at run indices 3 and 8.

    The row of specks is what puts the roots at those indices, and a set holding
    them iterates ``[8, 3]``, so an answer that leaned on set order would show.
    """
    mask = [[0] * 30 for _ in range(7)]
    for x in (0, 4, 8, 12, 16, 20, 24):
        mask[0][x] = 1  # run indices 0..6
    mask[1][0] = 1  # run index 7, joins the component rooted at 0
    mask[1][2] = 1  # run index 8, a new component
    for y in (1, 2, 3, 4):
        mask[y][12] = 1  # the component rooted at run index 3
    for y in (2, 3, 4, 5):
        mask[y][2] = 1  # the component rooted at run index 8
    return mask


def test_two_equal_pieces_that_stay_apart_are_settled_by_reading_order() -> None:
    one = components(tied(), at=[(12.0, 2.0), (2.0, 3.0)])
    assert one[0].x == 12
    assert components(tied(), at=[(2.0, 3.0), (12.0, 2.0)]) == one


def crossed() -> list[list[bool]]:
    """Two 40 px squares with a 10 px strip between them, as a rail leaves an object."""
    return [
        [20 <= x < 60 and (10 <= y < 50 or 60 <= y < 100) for x in range(80)] for y in range(110)
    ]


def rows_of(shaped: list[Shaped]) -> tuple[float, float]:
    (shape,) = shaped
    assert isinstance(shape.geometry, PolygonGeometry)
    ys = [y for _, y in shape.geometry.points]
    return min(ys), max(ys)


@pytest.mark.parametrize(
    ("at", "rows"),
    [
        ([(40.0, 30.0)], (10, 50)),
        ([(40.0, 80.0)], (60, 100)),
        ([(40.0, 30.0), (40.0, 80.0)], (10, 100)),
    ],
)
def test_a_polygon_covers_every_piece_that_was_clicked(
    at: list[tuple[float, float]], rows: tuple[int, int]
) -> None:
    shaped = shapes_from(crossed(), allowed=POLYGON_ONLY, at=at)
    assert rows_of(shaped) == pytest.approx(rows, abs=0.5)


def test_joining_fills_the_strip_and_nothing_beside_it() -> None:
    (piece,) = components(crossed(), at=[(40.0, 30.0), (40.0, 80.0)])
    assert (piece.x, piece.y) == (20, 10)
    assert lit(piece.mask) == 40 * 90


def in_rows(*spans: tuple[int, int]) -> list[list[bool]]:
    """One 40 px wide piece per span of rows, in a column."""
    return [
        [20 <= x < 60 and any(top <= y < bottom for top, bottom in spans) for x in range(80)]
        for y in range(max(bottom for _, bottom in spans) + 10)
    ]


@pytest.mark.parametrize(
    ("spans", "rows"),
    [
        (((10, 50), (90, 130)), (10, 130)),
        (((10, 50), (91, 131)), (10, 50)),
        (((10, 50), (300, 345)), (300, 345)),
    ],
    ids=["as-far-as-the-piece-is-long", "one-pixel-further", "far-apart-keeps-the-largest"],
)
def test_pieces_further_apart_than_they_are_long_are_not_joined(
    spans: tuple[tuple[int, int], tuple[int, int]], rows: tuple[int, int]
) -> None:
    at = [(40.0, top + 20.0) for top, _ in spans]
    assert rows_of(shapes_from(in_rows(*spans), allowed=POLYGON_ONLY, at=at)) == pytest.approx(
        rows, abs=0.5
    )


def test_a_piece_nobody_clicked_is_not_crossed() -> None:
    mask = in_rows((10, 50), (60, 100), (110, 151))
    shaped = shapes_from(mask, allowed=POLYGON_ONLY, at=[(40.0, 30.0), (40.0, 130.0)])
    assert rows_of(shaped) == pytest.approx((110, 151), abs=0.5)


def test_a_piece_nobody_clicked_is_not_surrounded() -> None:
    mask = in_rows((10, 50), (80, 120))
    for y in range(58, 72):
        mask[y][30:45] = [True] * 15
    (shape,) = shapes_from(mask, allowed=POLYGON_ONLY, at=[(40.0, 30.0), (40.0, 100.0)])
    assert isinstance(shape.geometry, PolygonGeometry)
    points = shape.geometry.points
    assert (min(y for _, y in points), max(y for _, y in points)) == pytest.approx(
        (10, 120), abs=0.5
    )
    crossings = sum(
        (y0 > 65) != (y1 > 65) and x0 + (65 - y0) * (x1 - x0) / (y1 - y0) < 37
        for (x0, y0), (x1, y1) in pairwise([*points, points[0]])
    )
    assert crossings % 2 == 0


def test_without_a_point_the_noise_filter_still_answers_with_the_object() -> None:
    """Nothing outside a point prompt has an opinion — but the speck is gone first.

    The topmost-leftmost rule only ever ran over pieces that survived, and a 1-px
    speck against a 36-px object does not. What used to need a click to beat the
    speck no longer needs one (#557).
    """
    pieces = components(speckled())
    assert len(pieces) == 1
    assert lit(list(pieces[0].mask)) == 36
    assert (pieces[0].x, pieces[0].y) == (1, 3)


def test_every_surviving_piece_comes_back_biggest_first_behind_the_pointed_at_one() -> None:
    pieces = components(islands())
    assert [lit(list(piece.mask)) for piece in pieces] == [25, 16], "biggest first"
    assert [(piece.x, piece.y) for piece in pieces] == [(1, 2), (14, 3)]


def test_the_piece_under_the_click_leads_even_when_it_is_not_the_biggest() -> None:
    """The ordering the two geometries both read: head for a polygon, all of it for a box."""
    pieces = components(islands(), at=[(15.0, 4.0)])
    assert [lit(list(piece.mask)) for piece in pieces] == [16, 25]


def test_a_piece_is_kept_when_it_clears_the_share() -> None:
    """The other side of the same rule, so the threshold is not merely "drop small things"."""
    assert 25 * MINIMUM_FRAGMENT_SHARE <= 16
    assert len(components(islands())) == 2


def test_an_empty_mask_has_no_pieces() -> None:
    assert components(empty(), at=[(5.0, 5.0)]) == []
    assert components(empty()) == []


# --- step 2: closing the gaps --------------------------------------------------


def notched(depth: int, size: int = 64) -> list[list[bool]]:
    """A solid square with a one-row bite ``depth`` pixels deep, cut in from the right.

    64 on a side by default, because the reach is a share of the piece's own area
    and a 13-px square is under the floor where it works out at nothing.
    """
    mask = [[True] * size for _ in range(size)]
    for x in range(size - depth, size):
        mask[size // 2][x] = False
    return mask


def test_a_narrow_notch_is_closed_and_the_outline_gets_simpler() -> None:
    """The gap that actually shows, and the reason this step is a close.

    A segmenter bites small notches out of an edge, and every one of them is a
    detour the traced boundary has to make. Closing bridges them, and the contour
    comes back the shape somebody meant.
    """
    mask = notched(2)
    after = filled(mask)
    assert lit([list(row) for row in after]) > lit(mask)
    assert len(contour(after)) < len(contour(mask))


def test_a_bay_wider_than_the_reach_is_kept() -> None:
    """Concavity at that scale is shape rather than noise, and it survives untouched."""
    mask = [[True] * 64 for _ in range(64)]
    for y in range(28, 36):
        for x in range(56, 64):
            mask[y][x] = False
    assert filled(mask) is mask


def test_closing_never_moves_the_extent() -> None:
    """Why the close is declared for a polygon and does nothing to a box.

    A close only ever adds pixels whose whole neighbourhood was already reachable,
    so it cannot push an edge outward. The applicability table says the same
    thing; this is the behaviour under it.
    """
    mask = notched(2)
    assert bbox_from(filled(mask)) == bbox_from(mask)


def test_the_reach_scales_with_the_piece_rather_than_the_frame() -> None:
    """One default, every size — the property an absolute pixel count cannot have."""
    small = closing_radius(rect(0, 0, 63, 63, width=64, height=64))
    large = closing_radius(rect(0, 0, 199, 199, width=200, height=200))
    assert small < large


def test_the_reach_stops_at_the_cap_however_large_the_piece() -> None:
    """A gap wider than a few pixels is shape, and the pass costs a step per unit.

    Uncapped this worked out at 22 on a 4K frame — 44 bitset passes on the path
    somebody is waiting on after a click, to bridge gaps that were never there.
    """
    huge = closing_radius(rect(0, 0, 799, 799, width=800, height=800))
    assert huge == MAXIMUM_CLOSING_RADIUS


def test_a_piece_too_small_to_have_artefacts_is_closed_not_at_all() -> None:
    """Rounded down, so the smallest shapes keep every feature they have."""
    tiny = rect(0, 0, 11, 11, width=12, height=12)
    assert closing_radius(tiny) == 0
    assert filled(tiny) is tiny


def test_an_enclosed_hole_is_closed_in_the_mask_and_invisible_in_the_shape() -> None:
    """Both halves of the finding, written down where somebody will meet it again.

    A close does fill a small enclosed hole. What it cannot do is change the
    answer, because boundary tracing walks the *outer* ring and a polygon is one
    ring with no interior. This is why the step is a close rather than the flood
    fill of enclosed regions it was first written as: that version moved 336 lit
    pixels to 400 and left the traced outline byte-identical.
    """
    piece = components(holed(2))[0]
    after = filled(piece.mask)
    assert lit(list(piece.mask)) == 64 * 64 - 4
    assert lit([list(row) for row in after]) == 64 * 64
    assert outline(piece.mask) == outline(after), "the hole was never on the outer ring"


def holed(hole: int) -> list[list[bool]]:
    """A 64x64 square with a centred square hole ``hole`` pixels on a side.

    64 rather than 20 for :func:`notched`'s reason: the reach is a share of the
    piece's area, so a small square is under the floor where it reaches nothing.
    """
    low = 32 - hole // 2
    return [
        [
            5 <= x <= 68
            and 5 <= y <= 68
            and not (low <= x - 5 < low + hole and low <= y - 5 < low + hole)
            for x in range(80)
        ]
        for y in range(80)
    ]


# --- step 3: the canonical contour ---------------------------------------------


def test_the_outline_is_the_pixels_edges_not_their_centres() -> None:
    """A lone pixel is its unit square: the boundary of the mask, not a path through it."""
    assert outline(rect(3, 3, 3, 3)) == [(3.0, 3.0), (4.0, 3.0), (4.0, 4.0), (3.0, 4.0)]


def test_the_outline_walks_every_corner_of_the_ring_once() -> None:
    traced = outline(rect(10, 10, 20, 20))
    assert traced[0] == (10.0, 10.0)
    assert len(traced) == 44  # the perimeter of an 11x11 square, in unit edges
    assert len(set(traced)) == len(traced)


def test_two_pixels_touching_only_at_a_corner_are_one_ring() -> None:
    """The trace agrees with the 8-connected pieces `components` builds.

    At the pinch the walk turns onto the other pixel rather than closing round the
    first, so the corner is visited twice and both squares are on the one ring.
    """
    mask = [[False] * 5 for _ in range(5)]
    mask[1][1] = True
    mask[2][2] = True
    traced = outline(mask)
    assert len(traced) == 8
    assert len(set(traced)) == 7


def test_an_enclosed_hole_does_not_reach_the_outline() -> None:
    mask = rect(2, 2, 9, 9, width=12, height=12)
    for y in range(4, 8):
        for x in range(4, 8):
            mask[y][x] = False
    assert outline(mask) == outline(rect(2, 2, 9, 9, width=12, height=12))


def test_smoothing_cuts_every_corner_by_a_quarter_of_its_edges() -> None:
    square = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
    assert smoothed(square) == [
        (1.0, 0.0),
        (3.0, 0.0),
        (4.0, 1.0),
        (4.0, 3.0),
        (3.0, 4.0),
        (1.0, 4.0),
        (0.0, 3.0),
        (0.0, 1.0),
    ]


def test_smoothing_never_leaves_the_ring_it_was_given() -> None:
    ring = outline(disc(20))
    for point in smoothed(ring):
        assert distance_to_ring(point, ring) <= 0.5


def test_smoothing_leaves_anything_shorter_than_a_ring_alone() -> None:
    pair = [(0.0, 0.0), (1.0, 1.0)]
    assert smoothed(pair) == pair


def test_the_contour_is_the_smoothed_trace_reduced_at_the_floor() -> None:
    """The definition, asserted as a definition rather than described.

    Simplification is not nested, so the editor and this module can only be
    proved to agree when both start from the same points. That makes the
    quarter-pixel reduction part of what a contour *is*.
    """
    mask = rect(10, 10, 20, 20)
    assert contour(mask) == simplified(smoothed(outline(mask)), tolerance=MINIMUM_TOLERANCE)


def test_a_square_keeps_its_corners_to_within_half_a_pixel() -> None:
    """Smoothing works on unit edges, so a real corner moves by a fraction of a pixel."""
    traced = contour(rect(10, 10, 60, 60))
    assert len(traced) <= 9
    for corner in ((10.0, 10.0), (61.0, 10.0), (61.0, 61.0), (10.0, 61.0)):
        assert min(_gap_between(corner, point) for point in traced) <= 0.5


def test_a_staircase_becomes_one_straight_edge() -> None:
    triangle = [[x <= y for x in range(40)] for y in range(40)]
    polygon = polygon_at(contour(triangle), tolerance=1.0)
    assert polygon is not None
    assert len(polygon.points) == 3


def test_an_empty_mask_has_no_contour() -> None:
    assert contour(empty()) == []


# --- step 4: simplification ----------------------------------------------------


def test_simplification_keeps_the_corners_and_drops_the_straight_runs() -> None:
    line = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0), (3.0, 1.0)]
    assert simplified(line, tolerance=0.5) == [(0.0, 0.0), (3.0, 0.0), (3.0, 1.0)]


def test_a_point_past_the_end_of_the_line_is_kept() -> None:
    """Close to the endless line through the ends, and 5 px from the segment between them."""
    line = [(0.0, 0.0), (10.0, 0.1), (5.0, 0.0)]
    assert simplified(line, tolerance=1.0) == line


def test_a_bigger_tolerance_keeps_less() -> None:
    bumpy = [(float(x), 1.0 if x % 2 else 0.0) for x in range(20)]
    assert len(simplified(bumpy, tolerance=0.1)) > len(simplified(bumpy, tolerance=2.0))


def test_a_contour_too_thin_to_be_a_polygon_is_refused() -> None:
    """Two points are a line. The domain wants three, and a caller wants a shape worth accepting."""
    assert polygon_at([(0.0, 0.0), (1.0, 0.0)]) is None
    assert polygon_at([]) is None
    assert polygon_at([(3.0, 3.0), (9.0, 3.0), (3.0, 3.0)], tolerance=1.0) is None


TOLERANCES = [0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0]


def test_every_contour_point_is_within_the_tolerance_of_the_polygon() -> None:
    """The promise the setting makes, asserted as a bound rather than a count."""
    for shape in [
        "disc",
        "blob",
        "rectangle",
    ]:
        if shape == "rectangle":
            mask = rect(10, 10, 60, 60)
        else:
            mask = disc(250) if shape == "disc" else blob(250, 7)
        traced = contour(filled(mask))
        for tolerance in TOLERANCES:
            polygon = polygon_at(traced, tolerance=tolerance)
            assert polygon is not None
            for point in traced:
                assert distance_to_ring(point, polygon.points) <= tolerance + 1e-9, tolerance


@pytest.mark.parametrize("width", [1, 2, 3])
@pytest.mark.parametrize(
    ("start", "end"),
    [((4, 3), (10, 37)), ((28, 3), (37, 37)), ((37, 3), (3, 30)), ((4, 20), (37, 20))],
)
def test_a_thin_object_keeps_the_promise_too(
    start: tuple[int, int], end: tuple[int, int], width: int
) -> None:
    traced = contour(stroke(start, end, width=width, size=42))
    for tolerance in TOLERANCES:
        polygon = polygon_at(traced, tolerance=tolerance)
        if polygon is not None:
            for point in traced:
                assert distance_to_ring(point, polygon.points) <= tolerance + 1e-9, tolerance


def test_dropping_the_last_vertex_does_not_move_the_outline_past_the_tolerance() -> None:
    """The dropped vertex is within reach of the new edge here; a point before it is not."""
    traced = contour(stroke((4, 3), (28, 37), width=3, size=42))
    for tolerance in TOLERANCES:
        polygon = polygon_at(traced, tolerance=tolerance)
        assert polygon is not None
        assert max(distance_to_ring(point, polygon.points) for point in traced) <= tolerance + 1e-9


@pytest.mark.parametrize("width", [2, 3])
def test_a_long_thin_object_has_a_polygon_at_a_tolerance_wider_than_it(width: int) -> None:
    found = shapes_from(
        stroke((100, 10), (10, 100), width=width, size=110), allowed=POLYGON_ONLY, tolerance=4.0
    )
    assert len(found) == 1


def test_a_tighter_tolerance_keeps_more_of_the_outline() -> None:
    traced = contour(disc(250))
    counts = [len(polygon_at(traced, tolerance=t).points) for t in (8.0, 2.0, 1.0, 0.5)]  # type: ignore[union-attr]
    assert counts == sorted(counts)
    assert counts[0] < counts[-1]


def test_a_large_smooth_object_at_one_pixel_is_no_longer_a_handful_of_vertices() -> None:
    polygon = polygon_at(contour(disc(250)), tolerance=1.0)
    assert polygon is not None
    assert len(polygon.points) > 40


def test_a_rectangle_comes_back_as_its_four_corners() -> None:
    """The closing artifact, pinned.

    Douglas-Peucker pins the last point of what it is given, and what it is given
    is a ring cut open at an arbitrary corner — so the final vertex is pinned for
    a reason that stops being true once the ring closes. This asserts the
    near-duplicate is gone, which an equality check on first-versus-last would
    never catch, because it is not a duplicate.
    """
    polygon = polygon_at(contour(rect(10, 10, 60, 60)), tolerance=1.0)
    assert polygon is not None
    assert polygon.points == [(10.25, 10.0), (60.75, 10.0), (61.0, 60.75), (10.25, 61.0)]


# --- the whole pipeline, and the kinds a class admits --------------------------


def test_a_polygon_stands_where_polygons_are_allowed() -> None:
    shaped = shapes_from(speckled(), allowed=BOTH, at=[(3.0, 5.0)])
    assert len(shaped) == 1
    assert shaped[0].geometry == PolygonGeometry(
        points=[(1.25, 3.0), (6.75, 3.0), (7.0, 8.75), (1.25, 9.0)]
    )


def test_a_polygon_carries_the_contour_it_was_reduced_from() -> None:
    """What lets the editor re-simplify without asking again."""
    shaped = shapes_from(speckled(), allowed=POLYGON_ONLY, at=[(3.0, 5.0)])
    assert shaped[0].contour == tuple(contour_in_asset())


def contour_in_asset() -> list[tuple[float, float]]:
    piece = components(speckled(), at=[(3.0, 5.0)])[0]
    return [(x + piece.x, y + piece.y) for x, y in contour(piece.mask)]


def test_a_box_class_gets_the_extent_and_not_a_reduced_outlines_corners() -> None:
    """The branch after hole filling, which is what keeps the tolerance off a box."""
    shaped = shapes_from(speckled(), allowed=BOX_ONLY, at=[(3.0, 5.0)])
    assert len(shaped) == 1
    assert shaped[0].geometry == BboxGeometry(x=1.0, y=3.0, width=6.0, height=6.0)
    assert shaped[0].contour == (), "there is nothing for a client to re-derive"


def test_a_box_does_not_move_when_the_tolerance_does() -> None:
    """ "Applies to polygon only", asserted as behaviour rather than as a table row."""
    for tolerance in TOLERANCES:
        shaped = shapes_from(disc(40), allowed=BOX_ONLY, tolerance=tolerance)
        assert shaped[0].geometry == shapes_from(disc(40), allowed=BOX_ONLY)[0].geometry


def test_a_class_admitting_neither_is_offered_nothing() -> None:
    """The gesture is not offered for a tag-only class at all."""
    assert shapes_from(speckled(), allowed=[GeometryType.CLASSIFICATION_TAG]) == []


def test_a_two_pixel_piece_is_its_own_small_rectangle() -> None:
    """Nothing is widened and nothing is demoted: the smallest piece is still a polygon.

    Tracing along the pixels' edges gives every non-empty piece four corners, so
    the noise filter is what guards against specks and degeneracy never has to.
    Asserted at the floor because a tolerance coarser than the object is entitled
    to flatten it — a two-pixel thing is a pixel tall.
    """
    shaped = shapes_from(rect(10, 10, 11, 10), allowed=BOTH, tolerance=MINIMUM_TOLERANCE)
    assert len(shaped) == 1
    polygon = shaped[0].geometry
    assert isinstance(polygon, PolygonGeometry)
    assert len(polygon.points) == 4
    corners = ((10.0, 10.0), (12.0, 10.0), (12.0, 11.0), (10.0, 11.0))
    for point in polygon.points:
        assert min(_gap_between(point, corner) for corner in corners) <= 0.5


def test_a_polygon_is_the_piece_that_was_clicked_and_only_that_piece() -> None:
    """A click asks about one object, so a polygon class gets one outline."""
    shaped = shapes_from(islands(), allowed=POLYGON_ONLY, at=[(3.0, 4.0)])
    assert len(shaped) == 1
    assert shaped[0].geometry.type is GeometryType.POLYGON


def test_a_box_is_one_union_over_every_surviving_piece() -> None:
    """Decision 4: an occluded object is one thing, however many pieces it arrives in.

    `islands()` is 25 px at (1,2) and 16 px at (14,3) — a railing's worth apart.
    Largest-only would cut the object off at the occlusion; a box per piece would
    annotate it twice. One box covers both.
    """
    shaped = shapes_from(islands(), allowed=BOX_ONLY, at=[(3.0, 4.0)])
    assert len(shaped) == 1
    assert shaped[0].geometry == BboxGeometry(x=1.0, y=2.0, width=17.0, height=5.0)


def test_the_union_leaves_out_the_specks_the_noise_filter_dropped() -> None:
    """The other half of the same rule: a union of everything would follow speckle.

    `speckled()` is a 36-px object at (1,3) and a 1-px speck at (9,0). The speck
    is under the share, so the box stops at the object rather than stretching to
    the corner of the frame.
    """
    shaped = shapes_from(speckled(), allowed=BOX_ONLY, at=[(3.0, 5.0)])
    assert shaped[0].geometry == BboxGeometry(x=1.0, y=3.0, width=6.0, height=6.0)


def test_a_box_never_pays_for_the_close_at_all(monkeypatch: pytest.MonkeyPatch) -> None:
    """A performance rule with no behavioural signature, so it is asserted structurally.

    A close only ever adds pixels whose neighbourhood was already reachable, so
    it cannot move an extent — which is exactly why skipping it for a box is safe
    and exactly why no assertion about the *box* could ever notice the skip. So
    the assertion is that the step is not reached: at 4K it was twelve bitset
    passes per click, thrown away (#557).
    """
    monkeypatch.setattr(masks, "filled", lambda mask: pytest.fail("a box class ran the close"))
    shaped = shapes_from(islands(), allowed=BOX_ONLY, at=[(3.0, 4.0)])

    assert shaped[0].geometry == BboxGeometry(x=1.0, y=2.0, width=17.0, height=5.0)


def test_closing_a_notch_reaches_the_polygon_and_leaves_the_box_alone() -> None:
    """Both halves at once, because each is how the other's mistake stays hidden.

    The reach is fixed now, so the comparison is against a piece small enough to
    fall under it rather than against a setting of zero.
    """
    ragged = shapes_from(notched(2, size=40), allowed=POLYGON_ONLY)
    smoothed = shapes_from(notched(2, size=64), allowed=POLYGON_ONLY)
    assert closing_radius(notched(2, size=40)) == 0, "under the reach: nothing bridged"
    assert closing_radius(notched(2, size=64)) >= 1, "over it: the notch is bridged"
    assert len(ragged[0].contour) > len(smoothed[0].contour)
    assert shapes_from(notched(2, size=64), allowed=BOX_ONLY)[0].geometry == shapes_from(
        notched(2, size=40), allowed=BOX_ONLY
    )[0].geometry.model_copy(update={"width": 64.0, "height": 64.0})


def test_a_mask_with_nothing_in_it_proposes_nothing() -> None:
    assert shapes_from(empty(), allowed=BOTH, at=[(5.0, 5.0)]) == []


# --- the two spellings of a row ------------------------------------------------
#
# The adapter hands rows over as `bytes`, because converting a 4K mask into boxed
# booleans cost more than the pipeline it fed. These tests are what make that
# safe: the rule is that a row is a sequence of integers where a lit pixel is
# truthy, and `bytes` and a list of booleans are two spellings of it rather than
# two types. Everything above reads a mask through `len` and `index` alone, and
# both answer those identically — so if any of it ever reaches for `is True`, or
# for a method only a list has, these go red.


def in_bytes(mask: list[list[bool]] | list[list[int]]) -> list[bytes]:
    """The same mask, spelled the way the adapter spells it.

    The assertion is not decoration. Every test below compares this against the
    grid it came from, so a helper that quietly returned its argument would make
    all of them compare a call to itself and pass without a buffer ever reaching
    the pipeline — which is what a mutation run found them doing.
    """
    rows = [bytes(row) for row in mask]
    assert all(isinstance(row, bytes) for row in rows), "the point is the buffer"
    return rows


def test_bytes_rows_and_boolean_rows_propose_the_same_shapes() -> None:
    """The whole pipeline, over a mask holding several pieces and a prompt."""
    for allowed in [
        BOTH,
        BOX_ONLY,
        POLYGON_ONLY,
    ]:
        at = [(3.0, 5.0)]
        assert shapes_from(in_bytes(speckled()), allowed=allowed, at=at) == shapes_from(
            speckled(), allowed=allowed, at=at
        )


def test_bytes_rows_survive_the_close_that_rebuilds_the_mask() -> None:
    """The one step that hands a *different* spelling to the step after it.

    ``filled`` returns lists of booleans whatever it was given, so a bytes-row
    mask changes representation halfway down the pipeline. That is fine and it is
    load-bearing that it is fine, because it is the only place the two spellings
    meet inside one call — which is exactly the seam a mask carried as an array
    would not have survived.
    """
    notch = notched(2, size=64)
    assert closing_radius(in_bytes(notch)) >= 1, "the fixture must reach the close"
    assert shapes_from(in_bytes(notch), allowed=POLYGON_ONLY) == shapes_from(
        notch, allowed=POLYGON_ONLY
    )


def test_the_row_scans_agree_before_anything_is_shaped() -> None:
    """``spans`` and ``runs`` directly, so a failure names the scan and not the shape."""
    grid = speckled()
    assert masks.runs(in_bytes(grid)) == masks.runs(grid)
    assert spans(in_bytes(grid)) == spans(grid)
    assert bbox_from(in_bytes(grid)) == bbox_from(grid)


def test_an_empty_bytes_row_mask_proposes_nothing() -> None:
    """``index`` raising is how an unlit row is detected, and ``bytes`` raises the same."""
    assert shapes_from(in_bytes(empty()), allowed=BOTH, at=[(5.0, 5.0)]) == []
