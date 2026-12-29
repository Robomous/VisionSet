"""Which dataset answers are kept, what names each one, and how it is found again.

Two kinds of entry in the workspace's derived results. An evidence entry is named by the
dataset's mark and holds the evidence digest that mark stands for. An answer entry is named by
that digest and the query's parameters, and holds the table the answer is paged from. So a query
finds its answer from the mark alone, and tokens and cursors are minted anew each time.

Every kept measure reads the members and labels the digest covers, and nothing else. One that
reads more needs a revision of its own in :meth:`KeptAnswers.answer_key`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from datetime import datetime
from functools import partial
from typing import Final, TypeVar
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from visionset import __version__
from visionset.kernel.domain import (
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Dataset,
    DerivedResultKey,
    EmbeddingModel,
    GeometryThresholds,
)
from visionset.kernel.services import _analytics_review as review
from visionset.kernel.services._analytics_composition import MEASURES as COMPOSITION
from visionset.kernel.services._analytics_composition import AnswerTable, Measure
from visionset.kernel.services._analytics_curation import curation_algorithm
from visionset.kernel.services._analytics_geometry import (
    GEOMETRY_GROUPINGS,
    GEOMETRY_VERSION,
    geometry_distribution,
)
from visionset.kernel.services._scope_evidence import EVIDENCE_VERSION
from visionset.kernel.services.workspace_service import WorkspaceService

#: Raise it with the shape or the meaning of :class:`KeptAnswer`.
PAYLOAD_VERSION: Final = 1

_Payload = TypeVar("_Payload", bound=BaseModel)
Kept = tuple[AnalyticsMetric, AnalyticsGroupBy | None]

#: Each metric and resolved grouping kept for a dataset, under the default filters, bins and
#: thresholds.
KEPT_QUERIES: Final[tuple[Kept, ...]] = (
    (AnalyticsMetric.CLASS_COUNTS, AnalyticsGroupBy.CLASS),
    (AnalyticsMetric.CLASS_COUNTS, AnalyticsGroupBy.GEOMETRY_KIND),
    (AnalyticsMetric.CLASS_DISTRIBUTION, AnalyticsGroupBy.CLASS),
    *((AnalyticsMetric.GEOMETRY_DISTRIBUTION, grouping) for grouping in GEOMETRY_GROUPINGS),
    (AnalyticsMetric.IMAGE_DIMENSIONS, AnalyticsGroupBy.WIDTH),
    (AnalyticsMetric.IMAGE_DIMENSIONS, AnalyticsGroupBy.HEIGHT),
    (AnalyticsMetric.IMAGE_DIMENSIONS, AnalyticsGroupBy.ASPECT_RATIO),
    (AnalyticsMetric.OBJECT_COUNT_HISTOGRAM, None),
    (AnalyticsMetric.SPATIAL_DISTRIBUTION, None),
    (AnalyticsMetric.REVIEW_STATUS_BREAKDOWN, None),
    (AnalyticsMetric.REVIEWED_NEGATIVES, None),
    (AnalyticsMetric.LABEL_VERIFICATION, AnalyticsGroupBy.CLASS),
    (AnalyticsMetric.LABEL_VERIFICATION, AnalyticsGroupBy.PROVENANCE),
    (AnalyticsMetric.CONFIDENCE_DISTRIBUTION, None),
)

_MEASURES: Final[Mapping[AnalyticsMetric, Measure]] = {**COMPOSITION, **review.MEASURES}
_ALGORITHM_VERSION: Final = 1
_NO_PARAMETERS: Final = hashlib.sha256(b"{}").hexdigest()


class KeptEvidence(BaseModel):
    """The evidence digest a dataset had at one mark."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    revision: str = Field(pattern=r"\A[0-9a-f]{64}\z")


class KeptAnswer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    computed_at: AwareDatetime
    table: AnswerTable


def measure_of(metric: AnalyticsMetric, flags: GeometryThresholds | None) -> Measure | None:
    if metric is AnalyticsMetric.GEOMETRY_DISTRIBUTION:
        return partial(geometry_distribution, thresholds=flags or GeometryThresholds())
    return _MEASURES.get(metric)


def version_of(metric: AnalyticsMetric) -> int:
    """The version of a metric :func:`measure_of` measures."""
    if metric is AnalyticsMetric.GEOMETRY_DISTRIBUTION:
        return GEOMETRY_VERSION
    return _ALGORITHM_VERSION


def flags_of(
    group_by: AnalyticsGroupBy | None, thresholds: GeometryThresholds
) -> GeometryThresholds | None:
    """The thresholds, for the one grouping that judges by them."""
    return thresholds if group_by is AnalyticsGroupBy.GEOMETRY_ANOMALY else None


def params_of(
    query: AnalyticsQuery,
    group_by: AnalyticsGroupBy | None,
    model: EmbeddingModel | None,
    flags: GeometryThresholds | None,
) -> str:
    return query.params_hash(group_by, curation_algorithm(group_by, model, flags))


def kept_query(dataset_id: UUID, kept: Kept) -> AnalyticsQuery:
    metric, group_by = kept
    scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=dataset_id)
    return AnalyticsQuery(scope=scope, metric=metric, group_by=group_by)


def kept_params(kept: Kept) -> str:
    query = kept_query(UUID(int=0), kept)
    flags = flags_of(kept[1], query.geometry_thresholds)
    return params_of(query, kept[1], None, flags)


class KeptAnswers:
    """The stored answers of one workspace. Reads only; anything unreadable is a miss."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace

    def revision(self, dataset: Dataset, mark: str | None) -> str | None:
        """The evidence digest the dataset has at ``mark``, or ``None`` when that is not known."""
        if mark is None:
            return None
        payload = self._workspace.derived_results.get(self.evidence_key(dataset, mark))
        found = None if payload is None else _read(KeptEvidence, payload)
        return None if found is None else found.revision

    def answers(
        self, dataset: Dataset, revision: str, wanted: Iterable[Kept] = KEPT_QUERIES
    ) -> dict[Kept, KeptAnswer]:
        """The ``wanted`` answers that are kept for this evidence digest."""
        keys = {self.answer_key(dataset, revision, kept): kept for kept in wanted}
        found: dict[Kept, KeptAnswer] = {}
        for key, payload in self._workspace.derived_results.get_many(keys).items():
            answer = _read(KeptAnswer, payload)
            if answer is not None:
                found[keys[key]] = answer
        return found

    def evidence_key(self, dataset: Dataset, mark: str) -> DerivedResultKey:
        return DerivedResultKey(
            workspace_id=self._workspace.workspace.id,
            project_id=dataset.project_id,
            subject_kind="dataset",
            subject_id=str(dataset.id),
            revisions={"mark": mark, "build": __version__},  # type: ignore[arg-type]
            params_hash=_NO_PARAMETERS,
            algorithm="dataset_evidence",
            algorithm_version=EVIDENCE_VERSION,
        )

    def answer_key(self, dataset: Dataset, revision: str, kept: Kept) -> DerivedResultKey:
        return DerivedResultKey(
            workspace_id=self._workspace.workspace.id,
            project_id=dataset.project_id,
            subject_kind="dataset",
            subject_id=str(dataset.id),
            revisions={  # type: ignore[arg-type]
                "evidence": revision,
                "build": __version__,
                "payload": str(PAYLOAD_VERSION),
            },
            params_hash=kept_params(kept),
            algorithm=str(kept[0]),
            algorithm_version=version_of(kept[0]),
        )


def oldest(answers: Iterable[KeptAnswer]) -> datetime | None:
    return min((one.computed_at for one in answers), default=None)


def _read(shape: type[_Payload], payload: bytes) -> _Payload | None:
    try:
        return shape.model_validate_json(payload, strict=True)
    except ValidationError:
        return None
