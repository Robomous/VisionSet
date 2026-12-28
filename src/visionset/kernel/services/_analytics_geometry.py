# usage: from visionset.kernel.services._analytics_geometry import geometry_distribution
"""Object size and shape over analytics evidence: histograms, quantiles and advisory flags.

One pure measure in the pattern of ``_analytics_composition``, whose ``Measured`` it answers.
``docs/content/statistical-definitions.md`` defines every value: a shape is measured by the box
that encloses it, in the asset's pixels and unclipped, and nothing is rounded before it is binned
or judged. A label that cannot be measured is left out and named, never read as a zero.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final
from uuid import UUID

from visionset.kernel.domain import (
    ANALYTICS_MAX_QUANTILE_ROWS,
    GEOMETRY_FRAME_TOLERANCE_PX,
    AnalyticsDenominator,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsHistogram,
    AnalyticsQuantiles,
    BboxGeometry,
    GeometryThresholds,
    MaskGeometry,
    SplitFold,
    mask_area,
)
from visionset.kernel.domain.statistical_definitions import bin_index, histogram_edges, quantile
from visionset.kernel.services._analytics_composition import (
    UNPLACEABLE,
    LabelEvidence,
    Measured,
    MemberEvidence,
    _coverage,
    _in_splits,
    _matching,
    _tallied,
    extent,
)

GEOMETRY_VERSION: Final = 1
#: What ``geometry_distribution`` measures, first the default.
GEOMETRY_GROUPINGS: Final = (
    AnalyticsGroupBy.RELATIVE_BOX_AREA,
    AnalyticsGroupBy.WIDTH,
    AnalyticsGroupBy.HEIGHT,
    AnalyticsGroupBy.ASPECT_RATIO,
    AnalyticsGroupBy.MASK_AREA,
    AnalyticsGroupBy.GEOMETRY_ANOMALY,
)
TINY: Final = "tiny"
EXTREME_ASPECT_RATIO: Final = "extreme_aspect_ratio"
ZERO_SIDE: Final = "zero_side"
OUTSIDE_IMAGE: Final = "outside_image"
ANOMALIES: Final = (TINY, EXTREME_ASPECT_RATIO, ZERO_SIDE, OUTSIDE_IMAGE)

_FOLDS: Final[tuple[SplitFold, ...]] = ("train", "val", "test")
_UNSIZED: Final = "on an asset with no recorded width and height"
_EMPTY: Final = "with no labelled pixel or vertex"
_NOT_FINITE: Final = "whose measure is not finite"


def anomaly_thresholds(thresholds: GeometryThresholds) -> dict[str, float]:
    return {**thresholds.model_dump(), "frame_tolerance_px": GEOMETRY_FRAME_TOLERANCE_PX}


@dataclass(frozen=True)
class _Box:
    x0: float
    y0: float
    x1: float
    y1: float
    width: float
    height: float


@dataclass(frozen=True)
class _Unmeasured:
    why: str


@dataclass
class _Cell:
    values: list[float] = field(default_factory=list)
    assets: set[UUID] = field(default_factory=set)
    missing: int = 0


def _size(member: MemberEvidence) -> tuple[int, int] | None:
    if member.modality != "image" or member.width is None or member.height is None:
        return None
    return member.width, member.height


def _unread_mask(member: MemberEvidence, geometry: MaskGeometry) -> _Unmeasured | None:
    size = _size(member)
    if size is None:
        return _Unmeasured(_UNSIZED)
    if geometry.size != (size[1], size[0]):
        return _Unmeasured("whose size is not the asset's")
    return None


def _box(member: MemberEvidence, label: LabelEvidence) -> _Box | _Unmeasured:
    geometry = label.geometry
    if label.geometry_kind in UNPLACEABLE:
        return _Unmeasured("with no image-plane extent")
    if isinstance(geometry, MaskGeometry):
        unread = _unread_mask(member, geometry)
        if unread is not None:
            return unread
    found = extent(geometry)
    if found is None:
        return _Unmeasured(_EMPTY)
    x0, y0, x1, y1 = found
    if isinstance(geometry, BboxGeometry):
        # Its stored sides: x + width - x would round them.
        return _Box(x0, y0, x1, y1, geometry.width, geometry.height)
    return _Box(x0, y0, x1, y1, x1 - x0, y1 - y0)


def _relative_area(member: MemberEvidence, box: _Box) -> float | _Unmeasured:
    size = _size(member)
    if size is None:
        return _Unmeasured(_UNSIZED)
    return _finite(box.width * box.height / (size[0] * size[1]))


def _finite(value: float) -> float | _Unmeasured:
    return value if math.isfinite(value) else _Unmeasured(_NOT_FINITE)


def _value(
    member: MemberEvidence, label: LabelEvidence, group_by: AnalyticsGroupBy | None
) -> float | _Unmeasured:
    geometry = label.geometry
    if group_by is AnalyticsGroupBy.MASK_AREA:
        assert isinstance(geometry, MaskGeometry)
        return _unread_mask(member, geometry) or float(mask_area(geometry)) or _Unmeasured(_EMPTY)
    box = _box(member, label)
    if isinstance(box, _Unmeasured):
        return box
    if group_by is AnalyticsGroupBy.WIDTH:
        return _finite(box.width)
    if group_by is AnalyticsGroupBy.HEIGHT:
        return _finite(box.height)
    if group_by is AnalyticsGroupBy.ASPECT_RATIO:
        if box.height == 0:
            return _Unmeasured("with zero height")
        return _finite(box.width / box.height)
    return _relative_area(member, box)


def _anomalies(
    member: MemberEvidence, label: LabelEvidence, thresholds: GeometryThresholds
) -> tuple[str, ...] | _Unmeasured:
    box = _box(member, label)
    if isinstance(box, _Unmeasured):
        return box
    area = _relative_area(member, box)
    if isinstance(area, _Unmeasured):
        return area
    size = _size(member)
    assert size is not None
    short, long = sorted((box.width, box.height))
    reach = GEOMETRY_FRAME_TOLERANCE_PX
    flagged = {
        TINY: short > 0 and area < thresholds.min_relative_area,
        EXTREME_ASPECT_RATIO: short > 0 and long > thresholds.max_aspect_ratio * short,
        ZERO_SIDE: short == 0,
        OUTSIDE_IMAGE: min(box.x0, box.y0) < -reach
        or box.x1 > size[0] + reach
        or box.y1 > size[1] + reach,
    }
    return tuple(name for name in ANOMALIES if flagged[name])


def geometry_distribution(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
    *,
    thresholds: GeometryThresholds,
) -> Measured:
    """One measure of every matching label, or how many labels each anomaly flags.

    ``mask_area`` considers masks only: the other labels are named in ``reason``, not missing.
    """
    left_out: dict[str, int] = {}
    counts = dict.fromkeys(ANOMALIES, 0)
    flagged: dict[str, set[UUID]] = {name: set() for name in ANOMALIES}
    cells: dict[tuple[str | None, str | None], _Cell] = {(None, None): _Cell()}
    placed: list[tuple[UUID, float]] = []
    considered = measured = 0

    def leave(kind: str, why: str) -> None:
        reason = f"{kind} annotation(s) {why}"
        left_out[reason] = left_out.get(reason, 0) + 1

    for member in _in_splits(members, filters):
        for label in _matching(member, filters):
            if group_by is AnalyticsGroupBy.MASK_AREA and not isinstance(
                label.geometry, MaskGeometry
            ):
                leave(label.geometry_kind, "that are not masks")
                continue
            considered += 1
            if group_by is AnalyticsGroupBy.GEOMETRY_ANOMALY:
                found = _anomalies(member, label, thresholds)
                if isinstance(found, _Unmeasured):
                    leave(label.geometry_kind, found.why)
                    continue
                measured += 1
                for name in found:
                    counts[name] += 1
                    flagged[name].add(member.asset_id)
                continue
            value = _value(member, label, group_by)
            folds = {None, member.fold}
            held = [
                cells.setdefault((name, fold), _Cell())
                for name in (None, label.label_class)
                for fold in folds
            ]
            if isinstance(value, _Unmeasured):
                leave(label.geometry_kind, value.why)
                for cell in held:
                    cell.missing += 1
                continue
            measured += 1
            placed.append((member.asset_id, value))
            for cell in held:
                cell.values.append(value)
                cell.assets.add(member.asset_id)

    denominators = (AnalyticsDenominator(name="annotations", value=measured),)
    coverage = _coverage(considered, measured)
    if group_by is AnalyticsGroupBy.GEOMETRY_ANOMALY:
        return Measured(
            keys=ANOMALIES,
            values=counts,
            assets={name: frozenset(found) for name, found in flagged.items()},
            denominators=denominators,
            coverage=coverage,
            reason=_tallied(left_out),
        )
    folded = any(member.fold is not None for member in members)
    folds_shown = [
        fold for fold in _FOLDS if folded and (not filters.splits or fold in filters.splits)
    ]
    quantiles, rows = _quantiles(cells, folds_shown)
    values: dict[str, int] = {}
    assets: dict[str, frozenset[UUID]] = {}
    histogram = None
    if placed:
        edges = histogram_edges([value for _, value in placed], bins)
        held_by: list[set[UUID]] = [set() for _ in range(bins)]
        tally = [0] * bins
        for asset_id, value in placed:
            index = bin_index(edges, value)
            tally[index] += 1
            held_by[index].add(asset_id)
        values = {str(index): count for index, count in enumerate(tally)}
        assets = {str(index): frozenset(one) for index, one in enumerate(held_by)}
        histogram = AnalyticsHistogram(edges=edges, counts=tuple(tally))
    return Measured(
        keys=tuple(values),
        values=values,
        assets=assets,
        denominators=denominators,
        coverage=coverage,
        reason=_tallied(left_out),
        histogram=histogram,
        quantiles=quantiles,
        quantile_rows=rows,
    )


def _quantiles(
    cells: dict[tuple[str | None, str | None], _Cell], folds: Sequence[SplitFold]
) -> tuple[tuple[AnalyticsQuantiles, ...], int]:
    """The first ``ANALYTICS_MAX_QUANTILE_ROWS`` rows, and how many there are."""
    classes = sorted(
        (name for name, fold in cells if name is not None and fold is None),
        key=lambda name: (-len(cells[name, None].values), name),
    )
    shown: list[tuple[str | None, SplitFold | None]] = [
        (name, fold) for name in (None, *classes) for fold in (None, *folds)
    ]
    rows = []
    for name, fold in shown[:ANALYTICS_MAX_QUANTILE_ROWS]:
        cell = cells.get((name, fold)) or _Cell()
        ordered = sorted(cell.values)
        rows.append(
            AnalyticsQuantiles(
                label_class=name,
                split=fold,
                annotations=len(ordered),
                missing=cell.missing,
                assets=len(cell.assets),
                p5=quantile(ordered, 5),
                p25=quantile(ordered, 25),
                p50=quantile(ordered, 50),
                p75=quantile(ordered, 75),
                p95=quantile(ordered, 95),
            )
        )
    return tuple(rows), len(shown)
