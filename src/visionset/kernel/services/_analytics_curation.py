"""The curation metrics: image-signal and duplicate counts, and cross-split content leakage.

Nothing here scores anything. Image signals are ``QualityService.measure_images`` under the
default thresholds, and a duplicate group is ``content_groups``, the grouping the release
quality report names ``DUPLICATE_CONTENT`` by. A leaking group is one of those groups whose
assets sit in more than one fold of the release's own assignment. Reads only, and decodes
pixels only for the buckets that are image signals.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any, Final, Protocol
from uuid import UUID

from visionset.kernel.domain import (
    AnalyticsCoverage,
    AnalyticsDenominator,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsMode,
    ImageSignalThresholds,
    QualityCode,
)
from visionset.kernel.domain.analytics import ANALYTICS_MAX_DECODED_IMAGES
from visionset.kernel.domain.image_signals import IMAGE_SIGNALS_VERSION
from visionset.kernel.services.quality_service import QualityService, content_groups

CURATION_GROUPINGS: Final = frozenset({AnalyticsGroupBy.ISSUE, AnalyticsGroupBy.SPLIT_PAIR})
_FOLD_ORDER: Final = ("train", "val", "test")
_LEAKAGE_VERSION: Final = 1
_MEASURES_PIXELS: Final = (
    "quality_issue_counts decodes every image to measure it, which is not stored evidence; "
    "query with mode=compute"
)


class _Label(Protocol):
    @property
    def label_class(self) -> str: ...
    @property
    def geometry_kind(self) -> str: ...


class _Member(Protocol):
    @property
    def asset_id(self) -> UUID: ...
    @property
    def labels(self) -> Sequence[_Label]: ...
    @property
    def fold(self) -> str | None: ...
    @property
    def content_hash(self) -> str: ...
    @property
    def modality(self) -> str: ...


@dataclass(frozen=True)
class Curated:
    counts: dict[str, int]
    assets: dict[str, set[UUID]]
    denominator: AnalyticsDenominator
    coverage: AnalyticsCoverage
    thresholds: dict[str, float] | None
    version: int
    #: Set, with nothing measured, when the scope holds more images than a query decodes.
    refusal: str | None = None


def curation_refusal(group_by: AnalyticsGroupBy | None, mode: AnalyticsMode) -> str | None:
    """Why this grouping cannot be answered in this mode, or ``None``."""
    if group_by is AnalyticsGroupBy.ISSUE and mode is AnalyticsMode.READ:
        return _MEASURES_PIXELS
    return None


def curation_algorithm(group_by: AnalyticsGroupBy | None) -> dict[str, Any] | None:
    """What a grouping judges by beyond the query: its thresholds and algorithm version."""
    if group_by is not AnalyticsGroupBy.ISSUE:
        return None
    return {"thresholds": _thresholds(ImageSignalThresholds()), "version": IMAGE_SIGNALS_VERSION}


def curation_digest(group_by: AnalyticsGroupBy | None) -> str | None:
    """A digest of :func:`curation_algorithm`, bound into the selection tokens it mints."""
    algorithm = curation_algorithm(group_by)
    if algorithm is None:
        return None
    body = json.dumps(algorithm, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def measure_curation(
    quality: QualityService,
    members: Iterable[_Member],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    only: str | None = None,
) -> Curated | None:
    """The buckets of a curation grouping, or ``None`` for any other grouping.

    ``only`` names the one bucket a caller needs; every bucket is measured when it is
    ``None``. The duplicate bucket alone decodes no image.
    """
    if group_by not in CURATION_GROUPINGS:
        return None
    scope = list(members)
    chosen = [one for one in scope if _admitted(one, filters)]
    if group_by is AnalyticsGroupBy.ISSUE:
        return _issues(quality, scope, chosen, pixels=only != QualityCode.DUPLICATE_CONTENT)
    return _leakage(scope, chosen)


def _admitted(member: _Member, filters: AnalyticsFilters) -> bool:
    if filters.splits and member.fold not in filters.splits:
        return False
    if not filters.classes and not filters.geometry_kinds:
        return True
    kinds = {str(kind) for kind in filters.geometry_kinds}
    return any(
        (not filters.classes or label.label_class in filters.classes)
        and (not kinds or label.geometry_kind in kinds)
        for label in member.labels
    )


def _thresholds(limits: ImageSignalThresholds) -> dict[str, float]:
    return {name: float(value) for name, value in limits.model_dump().items()}


def _issues(
    quality: QualityService,
    scope: Sequence[_Member],
    members: Sequence[_Member],
    *,
    pixels: bool,
) -> Curated:
    limits = ImageSignalThresholds()
    images = sorted(
        (str(one.asset_id), one.content_hash) for one in members if one.modality == "image"
    )
    if pixels and len(images) > ANALYTICS_MAX_DECODED_IMAGES:
        return Curated(
            counts={},
            assets={},
            denominator=AnalyticsDenominator(name="assets", value=len(members)),
            coverage=AnalyticsCoverage(total=len(scope), measured=0, missing=0, stale=0),
            thresholds=_thresholds(limits),
            version=IMAGE_SIGNALS_VERSION,
            refusal=f"scope too large: {len(images)} images exceed the "
            f"{ANALYTICS_MAX_DECODED_IMAGES} an analytics query decodes; narrow it with class, "
            "geometry or split filters",
        )
    measured, findings = quality.measure_images(images, limits) if pixels else (0, [])
    assets: dict[str, set[UUID]] = {}
    counts: dict[str, int] = {}
    for asset_id, code, _, _ in findings:
        assets.setdefault(code, set()).add(UUID(asset_id))
        counts[code] = counts.get(code, 0) + 1
    groups = content_groups((one.asset_id, one.content_hash) for one in members)
    if groups:
        counts[QualityCode.DUPLICATE_CONTENT] = len(groups)
        assets[QualityCode.DUPLICATE_CONTENT] = {i for ids in groups.values() for i in ids}
    return Curated(
        counts=counts,
        assets=assets,
        denominator=AnalyticsDenominator(name="assets", value=len(members)),
        coverage=AnalyticsCoverage(
            total=len(scope),
            measured=measured,
            missing=len(images) - measured if pixels else 0,
            stale=0,
        ),
        thresholds=_thresholds(limits),
        version=IMAGE_SIGNALS_VERSION,
    )


def _leakage(scope: Sequence[_Member], members: Sequence[_Member]) -> Curated:
    fold_of = {one.asset_id: one.fold for one in members if one.fold is not None}
    folded = [one for one in members if one.asset_id in fold_of]
    counts: dict[str, int] = {}
    assets: dict[str, set[UUID]] = {}
    for ids in content_groups((one.asset_id, one.content_hash) for one in folded).values():
        folds = sorted({fold_of[i] for i in ids}, key=_fold_rank)
        for left, right in combinations(folds, 2):
            key = f"{left}:{right}"
            counts[key] = counts.get(key, 0) + 1
            assets.setdefault(key, set()).update(i for i in ids if fold_of[i] in (left, right))
    return Curated(
        counts=counts,
        assets=assets,
        denominator=AnalyticsDenominator(
            name="groups", value=len({one.content_hash for one in folded})
        ),
        coverage=AnalyticsCoverage(total=len(scope), measured=len(scope), missing=0, stale=0),
        thresholds=None,
        version=_LEAKAGE_VERSION,
    )


def _fold_rank(fold: str) -> int:
    return _FOLD_ORDER.index(fold) if fold in _FOLD_ORDER else len(_FOLD_ORDER)
