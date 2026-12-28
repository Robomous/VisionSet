"""The curation metrics: image-signal and duplicate counts, and cross-split content leakage.

Nothing here scores anything. Image signals are ``QualityService.measure_images`` under the
default thresholds, kept measurements first, and a duplicate group is ``content_groups``, the
grouping the release quality report names ``DUPLICATE_CONTENT`` by. A leaking group is one of
those groups whose assets sit in more than one fold of the release's own assignment; with an
embedding model, a near-duplicate group of their stored vectors whose assets do too. Diversity
counts those near-duplicate groups and the assets in none. Reads only, decodes pixels only for the
buckets that are image signals, and reads vectors only for the buckets that compare them.
The score distributions (``_analytics_scores``) share the groupings' rules held here.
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
    AnalyticsHistogram,
    AnalyticsMode,
    EmbeddingModel,
    GeometryThresholds,
    ImageSignalThresholds,
    OutlierParameters,
    QualityCode,
    RepresentativenessParameters,
)
from visionset.kernel.domain.analytics import (
    ANALYTICS_MAX_DECODED_IMAGES,
    ANALYTICS_NEAR_DUPLICATE_COSINE,
)
from visionset.kernel.domain.embedding_outliers import EMBEDDING_OUTLIERS_VERSION
from visionset.kernel.domain.embedding_representativeness import (
    EMBEDDING_REPRESENTATIVENESS_VERSION,
)
from visionset.kernel.domain.image_signals import IMAGE_SIGNALS_VERSION
from visionset.kernel.domain.near_pairs import Compared
from visionset.kernel.services._analytics_geometry import GEOMETRY_VERSION, anomaly_thresholds
from visionset.kernel.services._analytics_similarity import (
    NEAR_DUPLICATE_VERSION,
    VectorSource,
    near_duplicates,
)
from visionset.kernel.services.image_measurement_service import KeptMeasurements
from visionset.kernel.services.quality_service import QualityService, content_groups

CURATION_GROUPINGS: Final = frozenset(
    {AnalyticsGroupBy.ISSUE, AnalyticsGroupBy.SPLIT_PAIR, AnalyticsGroupBy.SIMILARITY}
)
#: The image measurements ``image_quality_distribution`` bins, first the default.
IMAGE_SCORES: Final = (
    AnalyticsGroupBy.SHARPNESS,
    AnalyticsGroupBy.BRIGHTNESS,
    AnalyticsGroupBy.CONTRAST,
    AnalyticsGroupBy.CLIPPED_FRACTION,
    AnalyticsGroupBy.SHORT_EDGE,
)
#: The stored-vector scores ``embedding_score_distribution`` bins, first the default.
EMBEDDING_SCORES: Final = (
    AnalyticsGroupBy.UNIQUENESS,
    AnalyticsGroupBy.REPRESENTATIVENESS,
    AnalyticsGroupBy.OUTLIER_SCORE,
)
SCORE_GROUPINGS: Final = frozenset((*IMAGE_SCORES, *EMBEDDING_SCORES))
_DECODES: Final = frozenset({AnalyticsGroupBy.ISSUE, *IMAGE_SCORES})
_COMPARES: Final = frozenset(
    {AnalyticsGroupBy.SIMILARITY, AnalyticsGroupBy.SPLIT_PAIR, *EMBEDDING_SCORES}
)
NEAR_DUPLICATE: Final = "near_duplicate"
SINGLETON: Final = "singleton"
SIMILAR: Final = "similar:"
_NEEDS_MODEL: Final = (
    "{metric} compares stored embedding vectors; name the embedding model whose vectors to compare"
)
_FOLD_ORDER: Final = ("train", "val", "test")
_EMBEDDING_METRIC: Final = "embedding_score_distribution"
_LEAKAGE_VERSION: Final = 1
_NOT_MEASURED: Final = (
    "{pending} of {images} images have no kept measurement; query with mode=compute to decode "
    "them now, or measure the dataset's images first. An image that does not decode, or has left "
    "the dataset, never gets one"
)


class _Label(Protocol):
    @property
    def label_class(self) -> str: ...
    @property
    def geometry_kind(self) -> str: ...


class CuratedMember(Protocol):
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
    #: The buckets' own order, when it is not the keys sorted.
    order: tuple[str, ...] | None = None
    histogram: AnalyticsHistogram | None = None
    #: What an available answer left out, and why.
    reason: str | None = None
    #: A digest of the current vectors an available answer did not compare.
    uncompared: str | None = None
    #: A digest of every image measured and its value, for an image-measurement histogram.
    measured: str | None = None


def curation_refusal(
    group_by: AnalyticsGroupBy | None, model: EmbeddingModel | None = None
) -> str | None:
    """Why this grouping cannot be answered without a model, or ``None``."""
    if group_by is AnalyticsGroupBy.SIMILARITY and model is None:
        return _NEEDS_MODEL.format(metric="diversity")
    if group_by in EMBEDDING_SCORES and model is None:
        return _NEEDS_MODEL.format(metric=_EMBEDDING_METRIC)
    return None


def curation_algorithm(
    group_by: AnalyticsGroupBy | None,
    model: EmbeddingModel | None = None,
    geometry: GeometryThresholds | None = None,
) -> dict[str, Any] | None:
    """What a query judges by beyond its knobs: thresholds, algorithm versions and model."""
    algorithm: dict[str, Any]
    if group_by in _DECODES:
        algorithm = {
            "thresholds": thresholds_of(ImageSignalThresholds()),
            "version": IMAGE_SIGNALS_VERSION,
        }
    elif group_by is AnalyticsGroupBy.OUTLIER_SCORE:
        algorithm = {
            "parameters": OutlierParameters().model_dump(mode="json"),
            "version": EMBEDDING_OUTLIERS_VERSION,
        }
    elif group_by in EMBEDDING_SCORES:
        algorithm = {
            "parameters": RepresentativenessParameters().model_dump(mode="json"),
            "version": EMBEDDING_REPRESENTATIVENESS_VERSION,
        }
    elif group_by is AnalyticsGroupBy.GEOMETRY_ANOMALY:
        algorithm = {
            "thresholds": anomaly_thresholds(geometry or GeometryThresholds()),
            "version": GEOMETRY_VERSION,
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
    group_by: AnalyticsGroupBy | None,
    model: EmbeddingModel | None = None,
    geometry: GeometryThresholds | None = None,
) -> str | None:
    """A digest of :func:`curation_algorithm`, bound into the selection tokens it mints."""
    algorithm = curation_algorithm(group_by, model, geometry)
    if algorithm is None:
        return None
    body = json.dumps(algorithm, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def measure_curation(
    quality: QualityService,
    members: Iterable[CuratedMember],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    only: str | None = None,
    model: EmbeddingModel | None = None,
    vectors: VectorSource | None = None,
    *,
    project_id: UUID,
    mode: AnalyticsMode,
) -> Curated | None:
    """The buckets of a curation grouping, or ``None`` for any other grouping.

    ``only`` names the one bucket a caller needs; every bucket is measured when it is
    ``None``. The duplicate bucket alone decodes no image, and an exact-hash leakage bucket
    alone reads no vector.
    """
    if group_by not in CURATION_GROUPINGS:
        return None
    scope = list(members)
    chosen = [one for one in scope if admitted(one, filters)]
    if group_by is AnalyticsGroupBy.ISSUE:
        pixels = only != QualityCode.DUPLICATE_CONTENT
        return _issues(quality, scope, chosen, project_id, mode, pixels=pixels)
    if model is None or vectors is None:
        return None if group_by is AnalyticsGroupBy.SIMILARITY else _leakage(scope, chosen)
    if group_by is AnalyticsGroupBy.SIMILARITY:
        return _diversity(scope, chosen, model, vectors)
    if not reads_vectors(group_by, only):
        return _leakage(scope, chosen)
    return _leakage(scope, chosen, model, vectors)


def compares_vectors(group_by: AnalyticsGroupBy | None) -> bool:
    """Whether a named embedding model shapes this grouping; any other ignores it."""
    return group_by in _COMPARES


def reads_vectors(group_by: AnalyticsGroupBy | None, bucket: str | None) -> bool:
    """Whether resolving this bucket compares stored vectors."""
    if group_by is AnalyticsGroupBy.SIMILARITY or group_by in EMBEDDING_SCORES:
        return True
    return group_by is AnalyticsGroupBy.SPLIT_PAIR and (
        bucket is None or bucket.startswith(SIMILAR)
    )


def reads_pixels(group_by: AnalyticsGroupBy | None, bucket: str | None) -> bool:
    """Whether resolving this bucket decodes images; the duplicate bucket alone does not."""
    if group_by is AnalyticsGroupBy.ISSUE:
        return bucket != QualityCode.DUPLICATE_CONTENT
    return group_by in IMAGE_SCORES


def admitted(member: CuratedMember, filters: AnalyticsFilters) -> bool:
    """Whether a member is in the filters' splits and carries a label they keep, if they name
    classes or geometry kinds."""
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


def thresholds_of(limits: ImageSignalThresholds) -> dict[str, float]:
    return {name: float(value) for name, value in limits.model_dump().items()}


def undecodable_now(
    images: Sequence[tuple[str, str]], kept: KeptMeasurements, mode: AnalyticsMode
) -> str | None:
    """Why one query may not decode the images without a kept measurement, or ``None``."""
    pending = len(kept.pending(content for _, content in images))
    if pending and mode is AnalyticsMode.READ:
        return _NOT_MEASURED.format(pending=pending, images=len(images))
    if pending <= ANALYTICS_MAX_DECODED_IMAGES:
        return None
    return (
        f"scope too large: {pending} images exceed the {ANALYTICS_MAX_DECODED_IMAGES} an "
        "analytics query decodes; narrow it with class, geometry or split filters, or measure "
        "the dataset's images first"
    )


def _issues(
    quality: QualityService,
    scope: Sequence[CuratedMember],
    members: Sequence[CuratedMember],
    project_id: UUID,
    mode: AnalyticsMode,
    *,
    pixels: bool,
) -> Curated:
    limits = ImageSignalThresholds()
    images = sorted(
        (str(one.asset_id), one.content_hash) for one in members if one.modality == "image"
    )
    kept = quality.kept_measurements(project_id, images if pixels else ())
    refusal = undecodable_now(images, kept, mode) if pixels else None
    if refusal is not None:
        return Curated(
            counts={},
            assets={},
            denominator=AnalyticsDenominator(name="assets", value=len(members)),
            coverage=AnalyticsCoverage(total=len(scope), measured=0, missing=0, stale=0),
            thresholds=thresholds_of(limits),
            version=IMAGE_SIGNALS_VERSION,
            refusal=refusal,
        )
    measured, unmeasured, findings = quality.measure_images(images if pixels else (), limits, kept)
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
            missing=unmeasured.total,
            stale=0,
        ),
        thresholds=thresholds_of(limits),
        version=IMAGE_SIGNALS_VERSION,
        reason="; ".join(unmeasured.notes) or None,
    )


def _leakage(
    scope: Sequence[CuratedMember],
    members: Sequence[CuratedMember],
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
    digest = uncompared = reason = None
    if model is not None and vectors is not None:
        judged, compared = near_duplicates(vectors, folded, model)
        if isinstance(compared, Compared):
            digest = judged.digest
        else:
            uncompared = judged.digest
            reason = f"only identical content is counted, not near-duplicate vectors: {compared}"
            compared = Compared((), frozenset(), unusable=len(judged.current))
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
        vectors=digest,
        reason=reason,
        uncompared=uncompared,
    )


def _diversity(
    scope: Sequence[CuratedMember],
    members: Sequence[CuratedMember],
    model: EmbeddingModel,
    vectors: VectorSource,
) -> Curated:
    judged, compared = near_duplicates(vectors, members, model)
    if isinstance(compared, str):
        return _refused(scope, members, compared, model, judged.digest)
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
    scope: Sequence[CuratedMember],
    members: Sequence[CuratedMember],
    refusal: str,
    model: EmbeddingModel,
    digest: str,
) -> Curated:
    return refused_vectors(
        scope,
        members,
        refusal,
        model,
        digest,
        _near_duplicate_thresholds(),
        NEAR_DUPLICATE_VERSION,
    )


def refused_vectors(
    scope: Sequence[CuratedMember],
    members: Sequence[CuratedMember],
    refusal: str,
    model: EmbeddingModel,
    digest: str,
    thresholds: dict[str, float],
    version: int,
) -> Curated:
    """Nothing measured: the current vectors are too many to read."""
    return Curated(
        counts={},
        assets={},
        denominator=AnalyticsDenominator(name="assets", value=len(members)),
        coverage=AnalyticsCoverage(total=len(scope), measured=0, missing=0, stale=0),
        thresholds=thresholds,
        version=version,
        refusal=refusal,
        embedding_model=model,
        vectors=digest,
    )


def _near_duplicate_thresholds() -> dict[str, float]:
    return {"min_cosine": ANALYTICS_NEAR_DUPLICATE_COSINE}


def _fold_rank(fold: str) -> int:
    return _FOLD_ORDER.index(fold) if fold in _FOLD_ORDER else len(_FOLD_ORDER)
