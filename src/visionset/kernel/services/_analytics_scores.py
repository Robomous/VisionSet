"""Score distributions: one image measurement or one stored-vector score per asset, binned.

Nothing is scored here that a quality report does not score the same way. An image is measured
by ``QualityService.measurements``, the measurement the image-signal report judges. A vector's
uniqueness and representativeness are ``group_scores`` and its outlier score is
``scored_subjects`` (the local outlier factor), under the default parameters, over the
whole-asset vectors ``judge`` calls current, as ``diversity`` reads them. Bins are
``histogram_edges`` over the values measured. Images are counted against
``ANALYTICS_MAX_DECODED_IMAGES`` and current vectors against ``ANALYTICS_MAX_COMPARED_VECTORS``
before any blob is read, once the images with a kept measurement are set aside.

An embedding score is relative to the vectors it is scored among, and those are the vectors of
the scope the query reads, after its filters: a release, a class, geometry or split filter, or a
comparison side's token. The quality reports score the whole trunk, so a vector's score here
matches theirs only over the unfiltered trunk. An image measurement depends on its image alone.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from typing import Any, Final
from uuid import UUID

from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_BINS,
    AnalyticsCoverage,
    AnalyticsDenominator,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsHistogram,
    AnalyticsMode,
    EmbeddingModel,
    ImageMeasurement,
    ImageSignalThresholds,
    OutlierParameters,
    RepresentativenessParameters,
    UnmeasuredCounts,
    UnmeasuredReason,
)
from visionset.kernel.domain.embedding_outliers import (
    EMBEDDING_OUTLIERS_VERSION,
    OutlierSubject,
    method_score,
    scored_subjects,
    usable,
)
from visionset.kernel.domain.embedding_representativeness import (
    EMBEDDING_REPRESENTATIVENESS_VERSION,
    group_scores,
    not_enough,
)
from visionset.kernel.domain.image_signals import IMAGE_SIGNALS_VERSION
from visionset.kernel.domain.statistical_definitions import bin_index, histogram_edges
from visionset.kernel.services._analytics_curation import (
    EMBEDDING_SCORES,
    SCORE_GROUPINGS,
    Curated,
    CuratedMember,
    admitted,
    measure_curation,
    refused_vectors,
    thresholds_of,
    undecodable_now,
)
from visionset.kernel.services._analytics_similarity import VectorSource, judge, too_many
from visionset.kernel.services.quality_service import QualityService

_IMAGE_VALUES: Final[Mapping[AnalyticsGroupBy, Callable[[ImageMeasurement], float]]] = {
    AnalyticsGroupBy.SHARPNESS: lambda found: found.sharpness,
    AnalyticsGroupBy.BRIGHTNESS: lambda found: found.brightness,
    AnalyticsGroupBy.CONTRAST: lambda found: found.contrast,
    AnalyticsGroupBy.CLIPPED_FRACTION: lambda found: found.clipped_fraction,
    AnalyticsGroupBy.SHORT_EDGE: lambda found: float(min(found.width, found.height)),
}


def measure(
    quality: QualityService,
    members: Iterable[CuratedMember],
    filters: AnalyticsFilters,
    group_by: AnalyticsGroupBy | None,
    only: str | None = None,
    *,
    model: EmbeddingModel | None = None,
    vectors: VectorSource | None = None,
    bins: int = ANALYTICS_DEFAULT_BINS,
    project_id: UUID,
    mode: AnalyticsMode,
) -> Curated | None:
    """A score grouping's histogram, else :func:`measure_curation`'s answer.

    Every bin is measured whatever ``only`` names: a bin's edges depend on every value.
    """
    if group_by not in SCORE_GROUPINGS:
        return measure_curation(
            quality,
            members,
            filters,
            group_by,
            only,
            model,
            vectors,
            project_id=project_id,
            mode=mode,
        )
    scope = list(members)
    chosen = [one for one in scope if admitted(one, filters)]
    if group_by not in EMBEDDING_SCORES:
        return _image(quality, scope, chosen, group_by, bins, project_id, mode)
    if model is None or vectors is None:
        return None
    return _embedding(scope, chosen, group_by, bins, model, vectors)


def _image(
    quality: QualityService,
    scope: Sequence[CuratedMember],
    chosen: Sequence[CuratedMember],
    group_by: AnalyticsGroupBy,
    bins: int,
    project_id: UUID,
    mode: AnalyticsMode,
) -> Curated:
    thresholds = thresholds_of(ImageSignalThresholds())
    images = sorted(
        (str(one.asset_id), one.content_hash) for one in chosen if one.modality == "image"
    )
    kept = quality.kept_measurements(project_id, images)
    refusal = undecodable_now(images, kept, mode)
    if refusal is not None:
        return Curated(
            counts={},
            assets={},
            denominator=AnalyticsDenominator(name="assets", value=len(chosen)),
            coverage=AnalyticsCoverage(total=len(scope), measured=0, missing=0, stale=0),
            thresholds=thresholds,
            version=IMAGE_SIGNALS_VERSION,
            refusal=refusal,
        )
    value_of = _IMAGE_VALUES[group_by]
    values: dict[UUID, float] = {}
    reasons: list[UnmeasuredReason] = []
    for asset_id, found in quality.measurements(images, kept):
        if isinstance(found, UnmeasuredReason):
            reasons.append(found)
        else:
            values[UUID(asset_id)] = round(value_of(found), 4)
    unmeasured = UnmeasuredCounts.of(reasons)
    skipped = len(chosen) - len(images)
    notes = list(unmeasured.notes)
    if skipped:
        notes.append(f"{skipped} asset(s) that are not images")
    binned = _binned(
        values,
        bins,
        coverage=AnalyticsCoverage(
            total=len(scope), measured=len(values), missing=unmeasured.total, stale=0
        ),
        thresholds=thresholds,
        version=IMAGE_SIGNALS_VERSION,
        reason="; ".join(notes) or None,
    )
    lines = sorted(f"{asset_id}:{value!r}" for asset_id, value in values.items())
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    return replace(binned, measured=digest)


def _embedding(
    scope: Sequence[CuratedMember],
    chosen: Sequence[CuratedMember],
    group_by: AnalyticsGroupBy,
    bins: int,
    model: EmbeddingModel,
    vectors: VectorSource,
) -> Curated:
    outliers = OutlierParameters()
    represent = RepresentativenessParameters()
    scoring = group_by is AnalyticsGroupBy.OUTLIER_SCORE
    thresholds = _numbers(outliers.model_dump() if scoring else represent.model_dump())
    version = EMBEDDING_OUTLIERS_VERSION if scoring else EMBEDDING_REPRESENTATIVENESS_VERSION
    judged = judge(vectors, chosen, model)
    refusal = too_many(judged)
    if refusal is not None:
        return refused_vectors(scope, chosen, refusal, model, judged.digest, thresholds, version)
    subjects = [
        OutlierSubject(
            asset_id=asset_id,
            annotation_id=None,
            occurrence_id=None,
            key=row.key,
            values=vectors.read(asset_id, row.key).values,
        )
        for asset_id, row in sorted(judged.current.items(), key=lambda pair: str(pair[0]))
    ]
    comparable = sorted(usable(subjects), key=lambda one: one.name)
    values: dict[UUID, float] = {}
    if scoring:
        reason, scored = scored_subjects(comparable, outliers)
        reason = reason and reason.removesuffix("so nothing is flagged") + "so nothing is scored"
        values = {one.asset_id: round(method_score(found, outliers), 4) for one, found in scored}
    else:
        reason = not_enough(len(comparable), represent)
        if reason is None:
            found = group_scores(comparable, represent)
            column = found.unique if group_by is AnalyticsGroupBy.UNIQUENESS else found.represent
            values = {
                one.asset_id: round(value, 4) for one, value in zip(comparable, column, strict=True)
            }
    return _binned(
        values,
        bins,
        coverage=AnalyticsCoverage(
            total=len(scope),
            measured=len(values),
            missing=judged.missing + len(subjects) - len(comparable),
            stale=judged.stale,
        ),
        thresholds=thresholds,
        version=version,
        reason=reason,
        model=model,
        digest=judged.digest,
    )


def _numbers(parameters: Mapping[str, Any]) -> dict[str, float]:
    """The numeric parameters, as provenance thresholds; a name or an unset value is left out."""
    return {
        name: float(value)
        for name, value in parameters.items()
        if isinstance(value, int | float) and not isinstance(value, bool)
    }


def _binned(
    values: Mapping[UUID, float],
    bins: int,
    *,
    coverage: AnalyticsCoverage,
    thresholds: dict[str, float],
    version: int,
    reason: str | None,
    model: EmbeddingModel | None = None,
    digest: str | None = None,
) -> Curated:
    assets: dict[str, set[UUID]] = {}
    histogram = None
    if values:
        edges = histogram_edges(list(values.values()), bins)
        found: list[set[UUID]] = [set() for _ in range(bins)]
        for asset_id, value in values.items():
            found[bin_index(edges, value)].add(asset_id)
        assets = {str(index): one for index, one in enumerate(found)}
        histogram = AnalyticsHistogram(edges=edges, counts=tuple(len(one) for one in found))
    return Curated(
        counts={key: len(one) for key, one in assets.items()},
        assets=assets,
        denominator=AnalyticsDenominator(name="assets", value=len(values)),
        coverage=coverage,
        thresholds=thresholds,
        version=version,
        embedding_model=model,
        vectors=digest,
        order=tuple(assets),
        histogram=histogram,
        reason=reason,
    )
