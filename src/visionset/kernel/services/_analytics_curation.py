"""The curation metrics: image-signal and duplicate counts, and cross-split content leakage.

Nothing here scores anything. Image signals are ``QualityService.measure_images`` under the
default thresholds, and a duplicate group is ``content_groups``, the grouping the release
quality report names ``DUPLICATE_CONTENT`` by. A leaking group is one of those groups whose
assets sit in more than one fold of the release's own assignment; with an embedding model,
a near-duplicate group of their stored vectors whose assets do too. Diversity counts those
near-duplicate groups and the assets in none. Reads only, decodes pixels only for the
buckets that are image signals, and reads vectors only for the buckets that compare them.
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
    EmbeddingModel,
    ImageSignalThresholds,
    QualityCode,
)
from visionset.kernel.domain.analytics import (
    ANALYTICS_MAX_DECODED_IMAGES,
    ANALYTICS_NEAR_DUPLICATE_COSINE,
)
from visionset.kernel.domain.image_signals import IMAGE_SIGNALS_VERSION
from visionset.kernel.services._analytics_similarity import (
    NEAR_DUPLICATE_VERSION,
    VectorSource,
    groups_of,
    judge,
    too_many,
)
from visionset.kernel.services.quality_service import QualityService, content_groups

CURATION_GROUPINGS: Final = frozenset(
    {AnalyticsGroupBy.ISSUE, AnalyticsGroupBy.SPLIT_PAIR, AnalyticsGroupBy.SIMILARITY}
)
NEAR_DUPLICATE: Final = "near_duplicate"
SINGLETON: Final = "singleton"
SIMILAR: Final = "similar:"
_NEEDS_MODEL: Final = (
    "diversity compares stored embedding vectors; name the embedding model whose vectors to compare"
)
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
    #: Set, with nothing measured, when the scope holds more than a query decodes or compares.
    refusal: str | None = None
    embedding_model: EmbeddingModel | None = None
    #: A digest of the current vectors compared, for a result that compared any.
    vectors: str | None = None


def curation_refusal(
    group_by: AnalyticsGroupBy | None, mode: AnalyticsMode, model: EmbeddingModel | None = None
) -> str | None:
    """Why this grouping cannot be answered in this mode or without a model, or ``None``."""
    if group_by is AnalyticsGroupBy.ISSUE and mode is AnalyticsMode.READ:
        return _MEASURES_PIXELS
    if group_by is AnalyticsGroupBy.SIMILARITY and model is None:
        return _NEEDS_MODEL
    return None


def curation_algorithm(
    group_by: AnalyticsGroupBy | None, model: EmbeddingModel | None = None
) -> dict[str, Any] | None:
    """What a query judges by beyond its knobs: thresholds, algorithm versions and model."""
    if group_by is AnalyticsGroupBy.ISSUE:
        algorithm: dict[str, Any] = {
            "thresholds": _thresholds(ImageSignalThresholds()),
            "version": IMAGE_SIGNALS_VERSION,
        }
    else:
        algorithm = {}
    if model is not None and compares_vectors(group_by):
        algorithm["model"] = model.model_dump(mode="json")
        algorithm["near_duplicate"] = {
            "min_cosine": ANALYTICS_NEAR_DUPLICATE_COSINE,
            "version": NEAR_DUPLICATE_VERSION,
        }
    return algorithm or None


def curation_digest(
    group_by: AnalyticsGroupBy | None, model: EmbeddingModel | None = None
) -> str | None:
    """A digest of :func:`curation_algorithm`, bound into the selection tokens it mints."""
    algorithm = curation_algorithm(group_by, model)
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
    model: EmbeddingModel | None = None,
    vectors: VectorSource | None = None,
) -> Curated | None:
    """The buckets of a curation grouping, or ``None`` for any other grouping.

    ``only`` names the one bucket a caller needs; every bucket is measured when it is
    ``None``. The duplicate bucket alone decodes no image, and an exact-hash leakage bucket
    alone reads no vector.
    """
    if group_by not in CURATION_GROUPINGS:
        return None
    scope = list(members)
    chosen = [one for one in scope if _admitted(one, filters)]
    if group_by is AnalyticsGroupBy.ISSUE:
        return _issues(quality, scope, chosen, pixels=only != QualityCode.DUPLICATE_CONTENT)
    if model is None or vectors is None:
        return None if group_by is AnalyticsGroupBy.SIMILARITY else _leakage(scope, chosen)
    if group_by is AnalyticsGroupBy.SIMILARITY:
        return _diversity(scope, chosen, model, vectors)
    if not reads_vectors(group_by, only):
        return _leakage(scope, chosen)
    return _leakage(scope, chosen, model, vectors)


def compares_vectors(group_by: AnalyticsGroupBy | None) -> bool:
    """Whether a named embedding model shapes this grouping; any other ignores it."""
    return group_by in (AnalyticsGroupBy.SIMILARITY, AnalyticsGroupBy.SPLIT_PAIR)


def reads_vectors(group_by: AnalyticsGroupBy | None, bucket: str | None) -> bool:
    """Whether resolving this bucket compares stored vectors."""
    if group_by is AnalyticsGroupBy.SIMILARITY:
        return True
    return group_by is AnalyticsGroupBy.SPLIT_PAIR and (
        bucket is None or bucket.startswith(SIMILAR)
    )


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


def _leakage(
    scope: Sequence[_Member],
    members: Sequence[_Member],
    model: EmbeddingModel | None = None,
    vectors: VectorSource | None = None,
) -> Curated:
    fold_of = {one.asset_id: one.fold for one in members if one.fold is not None}
    folded = [one for one in members if one.asset_id in fold_of]
    counts: dict[str, int] = {}
    assets: dict[str, set[UUID]] = {}

    def spread(prefix: str, ids: Sequence[UUID]) -> None:
        folds = sorted({fold_of[i] for i in ids}, key=_fold_rank)
        for left, right in combinations(folds, 2):
            key = f"{prefix}{left}:{right}"
            counts[key] = counts.get(key, 0) + 1
            assets.setdefault(key, set()).update(i for i in ids if fold_of[i] in (left, right))

    for ids in content_groups((one.asset_id, one.content_hash) for one in folded).values():
        spread("", ids)
    coverage = AnalyticsCoverage(total=len(scope), measured=len(scope), missing=0, stale=0)
    judged = None
    if model is not None and vectors is not None:
        judged = judge(vectors, folded, model)
        if refusal := too_many(judged):
            refusal += "; or drop embedding_model for the exact-hash buckets alone"
            return _refused(scope, members, refusal, model, judged.digest)
        compared = groups_of(vectors, judged)
        for group in compared.groups:
            spread(SIMILAR, group)
        coverage = AnalyticsCoverage(
            total=len(scope),
            measured=len(compared.usable),
            missing=judged.missing + compared.unusable,
            stale=judged.stale,
        )
    return Curated(
        counts=counts,
        assets=assets,
        denominator=AnalyticsDenominator(
            name="groups", value=len({one.content_hash for one in folded})
        ),
        coverage=coverage,
        thresholds=None if model is None else _near_duplicate_thresholds(),
        version=_LEAKAGE_VERSION,
        embedding_model=model,
        vectors=None if judged is None else judged.digest,
    )


def _diversity(
    scope: Sequence[_Member],
    members: Sequence[_Member],
    model: EmbeddingModel,
    vectors: VectorSource,
) -> Curated:
    judged = judge(vectors, members, model)
    if refusal := too_many(judged):
        return _refused(scope, members, refusal, model, judged.digest)
    compared = groups_of(vectors, judged)
    groups = compared.groups
    grouped = {asset_id for group in groups for asset_id in group}
    alone = set(compared.usable) - grouped
    counts: dict[str, int] = {}
    assets: dict[str, set[UUID]] = {}
    if groups:
        counts[NEAR_DUPLICATE] = len(groups)
        assets[NEAR_DUPLICATE] = grouped
    if alone:
        counts[SINGLETON] = len(alone)
        assets[SINGLETON] = alone
    return Curated(
        counts=counts,
        assets=assets,
        denominator=AnalyticsDenominator(name="assets", value=len(compared.usable)),
        coverage=AnalyticsCoverage(
            total=len(scope),
            measured=len(compared.usable),
            missing=judged.missing + compared.unusable,
            stale=judged.stale,
        ),
        thresholds=_near_duplicate_thresholds(),
        version=NEAR_DUPLICATE_VERSION,
        embedding_model=model,
        vectors=judged.digest,
    )


def _refused(
    scope: Sequence[_Member],
    members: Sequence[_Member],
    refusal: str,
    model: EmbeddingModel,
    digest: str,
) -> Curated:
    return Curated(
        counts={},
        assets={},
        denominator=AnalyticsDenominator(name="assets", value=len(members)),
        coverage=AnalyticsCoverage(total=len(scope), measured=0, missing=0, stale=0),
        thresholds=_near_duplicate_thresholds(),
        version=NEAR_DUPLICATE_VERSION,
        refusal=refusal,
        embedding_model=model,
        vectors=digest,
    )


def _near_duplicate_thresholds() -> dict[str, float]:
    return {"min_cosine": ANALYTICS_NEAR_DUPLICATE_COSINE}


def _fold_rank(fold: str) -> int:
    return _FOLD_ORDER.index(fold) if fold in _FOLD_ORDER else len(_FOLD_ORDER)
