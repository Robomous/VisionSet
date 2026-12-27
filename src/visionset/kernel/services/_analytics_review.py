# usage: from visionset.kernel.services import _analytics_review as review
"""Review analytics over stored labels: who judged them, what a model reported, what to look at.

Pure measures over the members ``AnalyticsService`` reads, answered as
:class:`~visionset.kernel.services._analytics_composition.Measured` and paged by the same
``answer``. Nothing here reads a store, runs a model or writes, and no prediction is weighed:
a metric that would need one is in the catalogue as unavailable. A label is ``verified`` when
``QualityService`` would call it judged, and ``unreviewed`` otherwise; a release does not
record who judged its labels or assets, so the metrics that need it are answered over a
dataset only.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Final
from uuid import UUID

from visionset.kernel.domain import (
    AnalyticsCoverage,
    AnalyticsDenominator,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsHistogram,
    AnalyticsMetric,
    AnalyticsScopeKind,
    AssetReview,
)
from visionset.kernel.domain.statistical_definitions import bin_index
from visionset.kernel.domain.suspect_annotations import SuspicionThresholds, duplicate_suspects
from visionset.kernel.services._analytics_composition import (
    LabelEvidence,
    Measure,
    Measured,
    MemberEvidence,
    _carrying,
    _in_splits,
    _matching,
)

VERIFIED: Final = "verified"
UNREVIEWED: Final = "unreviewed"
DUPLICATE: Final = "duplicate"
LOW_CONFIDENCE: Final = "low_confidence"
UNREVIEWED_MODEL: Final = "unreviewed_model"
REVIEWED_EMPTY: Final = "reviewed_empty"
UNREVIEWED_EMPTY: Final = "unreviewed_empty"
FILTERED_NEGATIVES: Final = (
    "a class or shape filter keeps only labeled assets, so none here is without labels"
)

_THRESHOLDS: Final = SuspicionThresholds()
#: An unreviewed model label reporting less than this is ``low_confidence``.
LOW_CONFIDENCE_BELOW: Final = _THRESHOLDS.min_confidence

NEEDS_PREDICTIONS: Final = (
    "needs predictions supplied by an explicit evaluation (job and predictions); none are stored"
)
CONFIDENCE_UNIT: Final = "model labels by reported confidence, not a calibrated probability"
_DATASET_ONLY: Final = frozenset(
    {
        AnalyticsMetric.LABEL_VERIFICATION,
        AnalyticsMetric.REVIEW_QUEUE,
        AnalyticsMetric.REVIEW_STATUS_BREAKDOWN,
        AnalyticsMetric.REVIEWED_NEGATIVES,
    }
)
_DATASET_ONLY_REASON: Final = (
    "a release does not record who judged its labels; query the dataset for review state"
)


def unanswerable(metric: AnalyticsMetric, kind: AnalyticsScopeKind) -> str | None:
    """Why ``metric`` cannot be answered over a ``kind`` scope, or ``None``."""
    if kind is AnalyticsScopeKind.RELEASE and metric in _DATASET_ONLY:
        return _DATASET_ONLY_REASON
    return None


def confidence_edges(bins: int) -> tuple[float, ...]:
    """``bins`` equal-width bins over [0, 1]: ``i / bins``. Each is closed below, the last above."""
    return tuple(index / bins for index in range(bins + 1))


def _kept(
    members: Sequence[MemberEvidence], filters: AnalyticsFilters
) -> Iterator[tuple[MemberEvidence, LabelEvidence]]:
    for member in _in_splits(members, filters):
        for label in _matching(member, filters):
            yield member, label


def _whole(members: Sequence[MemberEvidence]) -> AnalyticsCoverage:
    return AnalyticsCoverage(total=len(members), measured=len(members), missing=0, stale=0)


def label_verification(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    counts: dict[tuple[str, str], int] = {}
    assets: dict[tuple[str, str], set[UUID]] = {}
    for member, label in _kept(members, filters):
        key = label.provenance if group_by is AnalyticsGroupBy.PROVENANCE else label.label_class
        cell = (key, VERIFIED if label.reviewed else UNREVIEWED)
        counts[cell] = counts.get(cell, 0) + 1
        assets.setdefault(cell, set()).add(member.asset_id)
    cells = sorted(counts)
    ids = {cell: f"{cell[1]}/{cell[0]}" for cell in cells}
    return Measured(
        keys=tuple(ids[cell] for cell in cells),
        values={ids[cell]: counts[cell] for cell in cells},
        assets={ids[cell]: frozenset(assets[cell]) for cell in cells},
        denominators=(AnalyticsDenominator(name="labels", value=sum(counts.values())),),
        coverage=_whole(members),
        faceted={ids[cell]: cell for cell in cells},
    )


def confidence_distribution(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    edges = confidence_edges(bins)
    found: list[set[UUID]] = [set() for _ in range(bins)]
    counts = [0] * bins
    unscored = 0
    for member, label in _kept(members, filters):
        if label.provenance != "model":
            continue
        if label.confidence is None:
            unscored += 1
            continue
        index = bin_index(edges, label.confidence)
        counts[index] += 1
        found[index].add(member.asset_id)
    keys = tuple(str(index) for index in range(bins))
    scored = sum(counts)
    return Measured(
        keys=keys,
        values={key: counts[index] for index, key in enumerate(keys)},
        assets={key: frozenset(found[index]) for index, key in enumerate(keys)},
        denominators=(AnalyticsDenominator(name="scored model labels", value=scored),),
        coverage=AnalyticsCoverage(
            total=scored + unscored, measured=scored, missing=unscored, stale=0
        ),
        histogram=AnalyticsHistogram(edges=edges, counts=tuple(counts)),
    )


def review_queue(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    scores: dict[tuple[str, UUID], tuple[float, UUID]] = {}

    def note(reason: str, annotation_id: UUID, score: float, asset_id: UUID) -> None:
        rounded = round(score, 4)
        held = scores.get((reason, annotation_id))
        if held is None or rounded > held[0]:
            scores[reason, annotation_id] = (rounded, asset_id)

    grouped: dict[UUID, list[LabelEvidence]] = {}
    for member, label in _kept(members, filters):
        grouped.setdefault(member.asset_id, []).append(label)
    for asset_id, labels in grouped.items():
        live = [label.source for label in labels if label.source is not None]
        for finding in duplicate_suspects(asset_id, live, _THRESHOLDS):
            for one in (finding.annotation_id, finding.related_id):
                note(DUPLICATE, one, 2.0 + finding.score, asset_id)
        for label in labels:
            if label.provenance != "model" or label.reviewed is not False or label.source is None:
                continue
            confidence = label.confidence
            if confidence is not None and confidence < LOW_CONFIDENCE_BELOW:
                note(LOW_CONFIDENCE, label.source.id, 2.0 - confidence, asset_id)
            else:
                score = 1.0 if confidence is None else 1.0 - confidence
                note(UNREVIEWED_MODEL, label.source.id, score, asset_id)
    ranked = sorted(scores, key=lambda entry: (-scores[entry][0], str(entry[1]), entry[0]))
    ids = {entry: f"{entry[0]}/{entry[1]}" for entry in ranked}
    return Measured(
        keys=tuple(ids[entry] for entry in ranked),
        values={ids[entry]: scores[entry][0] for entry in ranked},
        assets={ids[entry]: frozenset({scores[entry][1]}) for entry in ranked},
        denominators=(AnalyticsDenominator(name="queued labels", value=len(ranked)),),
        coverage=_whole(members),
        faceted={ids[entry]: (str(entry[1]), entry[0]) for entry in ranked},
    )


def _assets_by_key(
    keys: Sequence[str], placed: Iterable[tuple[str, UUID]]
) -> dict[str, frozenset[UUID]]:
    found: dict[str, set[UUID]] = {key: set() for key in keys}
    for key, asset_id in placed:
        found[key].add(asset_id)
    return {key: frozenset(assets) for key, assets in found.items()}


def review_status_breakdown(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    population = _carrying(_in_splits(members, filters), filters)
    keys = tuple(status.value for status in AssetReview)
    assets = _assets_by_key(keys, ((str(one.review), one.asset_id) for one in population))
    return Measured(
        keys=keys,
        values={key: len(found) for key, found in assets.items()},
        assets=assets,
        denominators=(AnalyticsDenominator(name="assets", value=len(population)),),
        coverage=_whole(members),
    )


def reviewed_negatives(
    members: Sequence[MemberEvidence],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    bins: int,
) -> Measured:
    population = _carrying(_in_splits(members, filters), filters)
    unlabeled = [member for member in population if not member.labels]
    keys = (REVIEWED_EMPTY, UNREVIEWED_EMPTY)
    assets = _assets_by_key(
        keys,
        (
            (
                REVIEWED_EMPTY if one.review is AssetReview.REVIEWED_EMPTY else UNREVIEWED_EMPTY,
                one.asset_id,
            )
            for one in unlabeled
        ),
    )
    return Measured(
        keys=keys,
        values={key: len(found) for key, found in assets.items()},
        assets=assets,
        denominators=(
            AnalyticsDenominator(name="assets without labels", value=len(unlabeled)),
            AnalyticsDenominator(name="assets", value=len(population)),
        ),
        coverage=_whole(members),
        reason=FILTERED_NEGATIVES if filters.classes or filters.geometry_kinds else None,
    )


MEASURES: Final[Mapping[AnalyticsMetric, Measure]] = {
    AnalyticsMetric.LABEL_VERIFICATION: label_verification,
    AnalyticsMetric.CONFIDENCE_DISTRIBUTION: confidence_distribution,
    AnalyticsMetric.REVIEW_QUEUE: review_queue,
    AnalyticsMetric.REVIEW_STATUS_BREAKDOWN: review_status_breakdown,
    AnalyticsMetric.REVIEWED_NEGATIVES: reviewed_negatives,
}
