"""Dataset composition and annotation geometry metrics, as pure functions over analytics evidence.

Each measure takes the scope's members, the query's filters, its resolved grouping and its
bins, and answers a :class:`Measured`: ordered bucket keys, each bucket's value and the
exact assets it counted, its denominators and coverage. ``AnalyticsService`` pages it and
mints the tokens, and a selection re-runs the same measure, so a drill-down reaches exactly
the assets a bucket counted.

A track is never a unit here: every measure counts annotations, each one a label on one
asset (one frame), or assets.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Final, Protocol
from uuid import UUID

from visionset.kernel.domain import (
    AnalyticsBucket,
    AnalyticsCoverage,
    AnalyticsDenominator,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsHistogram,
    AnalyticsMetric,
    AnalyticsProvenance,
    AnalyticsResult,
    AnalyticsScope,
    AnalyticsStatus,
    Annotation,
    AssetReview,
    BboxGeometry,
    Geometry,
    GeometryType,
    KeypointsGeometry,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    SelectionRef,
    VertexVisibility,
    mask_enclosing_box,
    obb_corners,
)
from visionset.kernel.errors import AnalyticsTokenInvalid

FOLDS: Final = ("train", "val", "test")
#: Geometry with no pixel extent on the asset's image plane: never placed on the grid.
UNPLACEABLE: Final = frozenset(
    {GeometryType.CLASSIFICATION_TAG, GeometryType.CUBOID_3D, GeometryType.POLYLINE_3D}
)


class LabelEvidence(Protocol):
    @property
    def label_class(self) -> str: ...
    @property
    def geometry_kind(self) -> str: ...
    @property
    def geometry(self) -> Geometry: ...
    @property
    def provenance(self) -> str: ...
    @property
    def confidence(self) -> float | None: ...
    #: Whether a person judged the label; ``None`` where the scope does not record it.
    @property
    def reviewed(self) -> bool | None: ...
    #: The live label, where the scope has one.
    @property
    def source(self) -> Annotation | None: ...


class MemberEvidence(Protocol):
    @property
    def asset_id(self) -> UUID: ...
    @property
    def labels(self) -> Sequence[LabelEvidence]: ...
    @property
    def fold(self) -> str | None: ...
    @property
    def width(self) -> int | None: ...
    @property
    def height(self) -> int | None: ...
    @property
    def modality(self) -> str: ...
    #: How far a person judged the asset; ``None`` where the scope does not record it.
    @property
    def review(self) -> AssetReview | None: ...


@dataclass(frozen=True)
class Measured:
    keys: tuple[str, ...]
    values: Mapping[str, int | float]
    assets: Mapping[str, frozenset[UUID]]
    denominators: tuple[AnalyticsDenominator, ...]
    coverage: AnalyticsCoverage
    reason: str | None = None
    per_asset: Mapping[str, float | None] = field(default_factory=dict)
    histogram: AnalyticsHistogram | None = None
    #: A key's bucket ``key`` and ``facet`` when they are not the key itself and null.
    faceted: Mapping[str, tuple[str, str]] = field(default_factory=dict)

    def everything(self) -> frozenset[UUID]:
        return frozenset[UUID]().union(*self.assets.values())


Measure = Callable[
    [Sequence[MemberEvidence], AnalyticsFilters, AnalyticsGroupBy | None, int], Measured
]


def _in_splits(
    members: Sequence[MemberEvidence], filters: AnalyticsFilters
) -> list[MemberEvidence]:
    splits = set(filters.splits)
    return [member for member in members if not splits or member.fold in splits]


def _matching(member: MemberEvidence, filters: AnalyticsFilters) -> list[LabelEvidence]:
    classes = set(filters.classes)
    kinds = {str(kind) for kind in filters.geometry_kinds}
    return [
        label
        for label in member.labels
        if (not classes or label.label_class in classes)
        and (not kinds or label.geometry_kind in kinds)
    ]


def _coverage(total: int, measured: int) -> AnalyticsCoverage:
    return AnalyticsCoverage(total=total, measured=measured, missing=total - measured, stale=0)


def _ratio(value: int, of: int) -> float | None:
    return value / of if of else None


def _carrying(population: list[MemberEvidence], filters: AnalyticsFilters) -> list[MemberEvidence]:
    if not (filters.classes or filters.geometry_kinds):
        return population
    return [member for member in population if _matching(member, filters)]


def _tallied(missing: Mapping[str, int]) -> str | None:
    if not missing:
        return None
    return "; ".join(f"{count} {why}" for why, count in sorted(missing.items()))


def class_distribution(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    population = _in_splits(members, filters)
    values: dict[str, int] = {}
    assets: dict[str, set[UUID]] = {}
    for member in population:
        for label in _matching(member, filters):
            values[label.label_class] = values.get(label.label_class, 0) + 1
            assets.setdefault(label.label_class, set()).add(member.asset_id)
    keys = tuple(sorted(values))
    return Measured(
        keys=keys,
        values=values,
        assets={key: frozenset(found) for key, found in assets.items()},
        denominators=(
            AnalyticsDenominator(name="annotations", value=sum(values.values())),
            AnalyticsDenominator(name="assets", value=len(population)),
        ),
        coverage=_coverage(len(population), len(population)),
        per_asset={key: _ratio(values[key], len(population)) for key in keys},
    )


def split_breakdown(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    population = _carrying(_in_splits(members, filters), filters)
    keys = tuple(fold for fold in FOLDS if not filters.splits or fold in filters.splits)
    values = dict.fromkeys(keys, 0)
    assets: dict[str, set[UUID]] = {key: set() for key in keys}
    unassigned = 0
    for member in population:
        if member.fold not in values:
            unassigned += 1
            continue
        assets[member.fold].add(member.asset_id)
        values[member.fold] += len(_matching(member, filters))
    return Measured(
        keys=keys,
        values=values,
        assets={key: frozenset(found) for key, found in assets.items()},
        denominators=(
            AnalyticsDenominator(name="annotations", value=sum(values.values())),
            AnalyticsDenominator(name="assets", value=len(population) - unassigned),
        ),
        coverage=_coverage(len(population), len(population) - unassigned),
        reason=_tallied({"assets in no fold": unassigned} if unassigned else {}),
        per_asset={key: _ratio(values[key], len(assets[key])) for key in keys},
    )


def _dimension(member: MemberEvidence, group_by: AnalyticsGroupBy | None) -> float | None:
    if member.modality != "image" or member.width is None or member.height is None:
        return None
    if group_by is AnalyticsGroupBy.HEIGHT:
        return float(member.height)
    if group_by is AnalyticsGroupBy.ASPECT_RATIO:
        return member.width / member.height
    return float(member.width)


def histogram_edges(values: Sequence[float], bins: int) -> tuple[float, ...]:
    """``bins`` equal-width edges from the smallest value to the largest, both exact.

    All values equal span ``[v, v + 1]``. A value falls in ``[edge_i, edge_i+1)``, and the
    largest in the last bin.
    """
    low, high = min(values), max(values)
    if high == low:
        high = low + 1.0
    return (*(low + (high - low) * index / bins for index in range(bins)), high)


def _bin(edges: Sequence[float], value: float) -> int:
    return min(bisect_right(edges, value) - 1, len(edges) - 2)


def image_dimensions(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    population = _carrying(_in_splits(members, filters), filters)
    measured: list[tuple[UUID, float]] = []
    missing: dict[str, int] = {}
    for member in population:
        value = _dimension(member, group_by)
        if value is not None:
            measured.append((member.asset_id, value))
        elif member.modality != "image":
            why = f"{member.modality} asset(s) with no pixel size"
            missing[why] = missing.get(why, 0) + 1
        else:
            why = "image(s) with no recorded width and height"
            missing[why] = missing.get(why, 0) + 1
    histogram = None
    assets: dict[str, frozenset[UUID]] = {}
    if measured:
        edges = histogram_edges([value for _, value in measured], bins)
        found: list[set[UUID]] = [set() for _ in range(bins)]
        for asset_id, value in measured:
            found[_bin(edges, value)].add(asset_id)
        assets = {str(index): frozenset(one) for index, one in enumerate(found)}
        histogram = AnalyticsHistogram(edges=edges, counts=tuple(len(one) for one in found))
    keys = tuple(assets)
    return Measured(
        keys=keys,
        values={key: len(assets[key]) for key in keys},
        assets=assets,
        denominators=(AnalyticsDenominator(name="assets", value=len(measured)),),
        coverage=_coverage(len(population), len(measured)),
        reason=_tallied(missing),
        histogram=histogram,
    )


def object_count_histogram(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    population = _in_splits(members, filters)
    found: dict[int, set[UUID]] = {}
    for member in population:
        found.setdefault(len(_matching(member, filters)), set()).add(member.asset_id)
    keys = tuple(str(count) for count in sorted(found))
    return Measured(
        keys=keys,
        values={str(count): len(one) for count, one in found.items()},
        assets={str(count): frozenset(one) for count, one in found.items()},
        denominators=(AnalyticsDenominator(name="assets", value=len(population)),),
        coverage=_coverage(len(population), len(population)),
    )


def _placed(
    points: Sequence[tuple[float, float]], visibility: Sequence[VertexVisibility] | None
) -> list[tuple[float, float]]:
    if visibility is None:
        return list(points)
    return [
        point
        for point, state in zip(points, visibility, strict=True)
        if state is not VertexVisibility.UNLABELED
    ]


def extent(geometry: Geometry) -> tuple[float, float, float, float] | None:
    """``(x0, y0, x1, y1)`` in the asset's pixels; ``None`` for no labelled pixel or vertex."""
    match geometry:
        case BboxGeometry():
            return geometry.x, geometry.y, geometry.x + geometry.width, geometry.y + geometry.height
        case MaskGeometry():
            box = mask_enclosing_box(geometry)
            if box is None:
                return None
            return box.x, box.y, box.x + box.width, box.y + box.height
        case ObbGeometry():
            points: Sequence[tuple[float, float]] = obb_corners(geometry)
        case PolygonGeometry():
            points = geometry.points
        case PolylineGeometry() | KeypointsGeometry():
            points = _placed(geometry.points, geometry.visibility)
        case _:
            return None
    if not points:
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return min(xs), min(ys), max(xs), max(ys)


def _cell(low: float, high: float, size: int, bins: int) -> int | None:
    """The cell of the centre of ``[low, high]`` on an axis of ``size``, rounded once, exactly."""
    doubled = Fraction(low) + Fraction(high)
    if not 0 <= doubled <= 2 * size:
        return None
    return min(int(doubled * bins / (2 * size)), bins - 1)


def spatial_distribution(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    population = _in_splits(members, filters)
    found: dict[tuple[int, int], set[UUID]] = {}
    values: dict[tuple[int, int], int] = {}
    missing: dict[str, int] = {}
    considered = 0

    def skip(why: str) -> None:
        missing[why] = missing.get(why, 0) + 1

    for member in population:
        for label in _matching(member, filters):
            considered += 1
            if label.geometry_kind in UNPLACEABLE:
                skip(f"{label.geometry_kind} annotation(s) with no image-plane extent")
                continue
            width, height = member.width, member.height
            if member.modality != "image" or width is None or height is None:
                skip("annotation(s) on an asset with no recorded width and height")
                continue
            geometry = label.geometry
            if isinstance(geometry, MaskGeometry) and geometry.size != (height, width):
                skip("mask(s) whose size is not the asset's")
                continue
            box = extent(geometry)
            if box is None:
                skip("annotation(s) with no labelled pixel or vertex")
                continue
            row = _cell(box[1], box[3], height, bins)
            column = _cell(box[0], box[2], width, bins)
            if row is None or column is None:
                skip("annotation(s) centred outside the image")
                continue
            cell = (row, column)
            values[cell] = values.get(cell, 0) + 1
            found.setdefault(cell, set()).add(member.asset_id)
    cells = sorted(values)
    keys = tuple(f"{column},{row}" for row, column in cells)
    placed = sum(values.values())
    return Measured(
        keys=keys,
        values={f"{column},{row}": values[(row, column)] for row, column in cells},
        assets={f"{column},{row}": frozenset(found[(row, column)]) for row, column in cells},
        denominators=(AnalyticsDenominator(name="annotations", value=placed),),
        coverage=_coverage(considered, placed),
        reason=_tallied(missing),
    )


MEASURES: Final[Mapping[AnalyticsMetric, Measure]] = {
    AnalyticsMetric.CLASS_DISTRIBUTION: class_distribution,
    AnalyticsMetric.SPLIT_BREAKDOWN: split_breakdown,
    AnalyticsMetric.IMAGE_DIMENSIONS: image_dimensions,
    AnalyticsMetric.OBJECT_COUNT_HISTOGRAM: object_count_histogram,
    AnalyticsMetric.SPATIAL_DISTRIBUTION: spatial_distribution,
}


def page_after(keys: Sequence[str], after: str | None, limit: int) -> tuple[list[str], bool]:
    """The ``limit`` keys after ``after`` in the measure's own order, and whether more remain."""
    if after is None:
        start = 0
    elif after in keys:
        start = keys.index(after) + 1
    else:
        raise AnalyticsTokenInvalid("the cursor names no bucket of this query")
    remaining = keys[start:]
    return list(remaining[:limit]), len(remaining) > limit


def answer(
    measured: Measured,
    *,
    scope: AnalyticsScope,
    metric: AnalyticsMetric,
    unit: str,
    group_by: AnalyticsGroupBy | None,
    provenance: AnalyticsProvenance,
    after: str | None,
    limit: int,
    selection: Callable[[str | None, int], SelectionRef],
    cursor: Callable[[str], str],
) -> AnalyticsResult:
    """One page of ``measured`` as a result, every bucket and the whole carrying a selection."""
    page, more = page_after(measured.keys, after, limit)
    denominators = measured.denominators
    return AnalyticsResult(
        scope=scope,
        metric=metric,
        status=AnalyticsStatus.AVAILABLE,
        reason=measured.reason,
        unit=unit,
        group_by=group_by,
        denominator=denominators[0],
        denominators=denominators if len(denominators) > 1 else (),
        coverage=measured.coverage,
        provenance=provenance,
        buckets=tuple(
            AnalyticsBucket(
                key=measured.faceted[key][0] if key in measured.faceted else key,
                value=measured.values[key],
                assets=len(measured.assets[key]),
                per_asset=measured.per_asset.get(key),
                selection=selection(key, len(measured.assets[key])),
                facet=measured.faceted[key][1] if key in measured.faceted else None,
            )
            for key in page
        ),
        histogram=measured.histogram,
        next_cursor=cursor(page[-1]) if more else None,
        selection=selection(None, len(measured.everything())),
    )
