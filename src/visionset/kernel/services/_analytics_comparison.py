"""Whether two analytics answers compare, and how their buckets moved, as pure functions.

Each side was answered by the ordinary query, unchanged. Nothing here re-measures, re-bins or
reconciles: a difference that makes a bucket-for-bucket reading misleading is reported as an
incompatibility, and every delta is then withheld.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, Final

from visionset.kernel.domain import (
    AnalyticsDelta,
    AnalyticsIncompatibility,
    AnalyticsMetric,
    AnalyticsResult,
    AnalyticsStatus,
)

#: Metrics whose bucket values rank items rather than count them: no delta means anything.
UNCOMPARABLE: Final = frozenset({AnalyticsMetric.REVIEW_QUEUE})


@dataclass(frozen=True)
class SideFacts:
    """What a side's scope declares beyond its answer: its schema and whether it has folds."""

    schema_version: int | None
    classes: tuple[str, ...]
    has_folds: bool


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def incompatibilities(
    baseline: AnalyticsResult,
    proposed: AnalyticsResult,
    baseline_facts: SideFacts,
    proposed_facts: SideFacts,
    *,
    uses_folds: bool,
) -> tuple[AnalyticsIncompatibility, ...]:
    """Every reason the two answers cannot be read bucket for bucket, in a fixed order.

    Folds on one side only are a reason only when ``uses_folds``: the question reads folds.
    """
    found: list[AnalyticsIncompatibility] = []
    if baseline.metric in UNCOMPARABLE:
        found.append(
            AnalyticsIncompatibility(
                field="metric", baseline=str(baseline.metric), proposed=str(proposed.metric)
            )
        )

    def differ(field: str, read: Callable[[Any], Any], left: Any, right: Any) -> None:
        mine, theirs = read(left), read(right)
        if mine != theirs:
            found.append(
                AnalyticsIncompatibility(field=field, baseline=_text(mine), proposed=_text(theirs))
            )

    both = (baseline.status, proposed.status) == (AnalyticsStatus.AVAILABLE,) * 2
    if not both:
        found.append(
            AnalyticsIncompatibility(
                field="status", baseline=str(baseline.status), proposed=str(proposed.status)
            )
        )
    differ("schema_version", lambda one: one.schema_version, baseline_facts, proposed_facts)
    differ("classes", lambda one: sorted(one.classes), baseline_facts, proposed_facts)
    if uses_folds:
        differ("folds", lambda one: one.has_folds, baseline_facts, proposed_facts)
    if both:
        for name in ("params_hash", "version", "thresholds", "embedding_model"):
            differ(f"provenance.{name}", partial(_provenance, name=name), baseline, proposed)
        differ("denominators", _denominator_names, baseline, proposed)
        differ(
            "histogram.edges",
            lambda one: None if one.histogram is None else list(one.histogram.edges),
            baseline,
            proposed,
        )
    if _partial(baseline) or _partial(proposed):
        found.append(
            AnalyticsIncompatibility(
                field="coverage", baseline=_coverage(baseline), proposed=_coverage(proposed)
            )
        )
    return tuple(found)


def _provenance(result: AnalyticsResult, name: str) -> Any:
    if result.provenance is None:
        return None
    value = getattr(result.provenance, name)
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value


def _denominator_names(result: AnalyticsResult) -> list[str]:
    named = result.denominators or (() if result.denominator is None else (result.denominator,))
    return [one.name for one in named]


def _partial(result: AnalyticsResult) -> bool:
    return result.coverage is not None and result.coverage.measured < result.coverage.total


def _coverage(result: AnalyticsResult) -> str | None:
    if result.coverage is None:
        return None
    return f"{result.coverage.measured}/{result.coverage.total}"


def _order(key: str) -> tuple[int, int, str]:
    return (0, int(key), key) if key.isdecimal() else (1, 0, key)


def deltas(
    baseline: AnalyticsResult, proposed: AnalyticsResult, *, compatible: bool
) -> tuple[AnalyticsDelta, ...]:
    """One row per bucket key and facet on either side, whole-number keys first in numeric order."""
    mine = {(one.key, one.facet): one.value for one in baseline.buckets}
    theirs = {(one.key, one.facet): one.value for one in proposed.buckets}
    rows = []
    for key, facet in sorted(
        mine.keys() | theirs.keys(), key=lambda cell: (_order(cell[0]), cell[1] or "")
    ):
        left, right = mine.get((key, facet)), theirs.get((key, facet))
        delta = right - left if compatible and left is not None and right is not None else None
        rows.append(
            AnalyticsDelta(key=key, facet=facet, baseline=left, proposed=right, delta=delta)
        )
    return tuple(rows)
