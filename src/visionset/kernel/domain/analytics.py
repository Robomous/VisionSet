# usage: from visionset.kernel.domain import AnalyticsQuery, AnalyticsResult, SelectionRef
"""Dataset analytics: one query and evidence contract shared by every metric.

A query names a scope (a dataset's trunk or a release), one metric and its knobs;
a result says what was measured, over what, by which algorithm and at which
evidence revision, and hands back stateless selection tokens that resolve to the
occurrences behind a bucket. ``ANALYTICS_SCHEMA_VERSION`` only grows additively
within 0.x.

The enums below travel on the wire as themselves, so their docstrings are written
for a client reading the contract.
"""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from visionset.kernel.domain.embedding import EmbeddingModel
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.domain.release import SplitFold
from visionset.kernel.domain.schema import GeometryType

ANALYTICS_SCHEMA_VERSION = 1
ANALYTICS_MIN_BINS = 2
ANALYTICS_MAX_BINS = 64
ANALYTICS_DEFAULT_BINS = 20
ANALYTICS_MAX_LIMIT = 200
ANALYTICS_DEFAULT_LIMIT = 50
#: Classes one filter may name. With the name ceiling it is what bounds a selection token.
ANALYTICS_MAX_FILTER_CLASSES = 16
#: The longest token or cursor accepted; anything longer is refused unread.
ANALYTICS_MAX_TOKEN_LENGTH = 8192
#: Selection tokens one token may nest, itself included: a comparison's side token may nest
#: one fewer, so every token the comparison mints still resolves.
ANALYTICS_MAX_SELECTION_DEPTH = 3
#: Images one query or drill-down page may decode, counted after its filters.
ANALYTICS_MAX_DECODED_IMAGES = 1000
#: Vectors one query or drill-down page may compare, counted after its filters, when no
#: comparison of the scope's vectors is kept. Every pair is compared in pure Python, so the time
#: grows with the square of this.
ANALYTICS_MAX_COMPARED_VECTORS = 500
#: Vectors one kept comparison takes. A query then groups any number of them.
ANALYTICS_MAX_BACKGROUND_VECTORS = 10_000
#: The cosine at or above which two asset vectors are near-duplicates.
ANALYTICS_NEAR_DUPLICATE_COSINE = 0.95
#: The quantile rows one result returns; ``quantile_rows`` says how many there are.
ANALYTICS_MAX_QUANTILE_ROWS = 200
#: How far a box may pass an image edge and still count as inside: it absorbs the rounding of a
#: rotated or a normalized shape.
GEOMETRY_FRAME_TOLERANCE_PX = 0.01
_TOKEN_DIGEST_HEX = 32


class AnalyticsScopeKind(StrEnum):
    """What an analytics query reads. `view` is reserved and refused."""

    DATASET = "dataset"
    RELEASE = "release"
    VIEW = "view"


class AnalyticsMetric(StrEnum):
    """A metric in the analytics catalogue."""

    CLASS_COUNTS = "class_counts"
    GEOMETRY_DISTRIBUTION = "geometry_distribution"
    QUALITY_ISSUE_COUNTS = "quality_issue_counts"
    DIVERSITY = "diversity"
    SPLIT_LEAKAGE = "split_leakage"
    DISAGREEMENT = "disagreement"
    COMPARISON = "comparison"
    CLASS_DISTRIBUTION = "class_distribution"
    SPLIT_BREAKDOWN = "split_breakdown"
    IMAGE_DIMENSIONS = "image_dimensions"
    OBJECT_COUNT_HISTOGRAM = "object_count_histogram"
    SPATIAL_DISTRIBUTION = "spatial_distribution"
    REVIEW_STATUS_BREAKDOWN = "review_status_breakdown"
    REVIEWED_NEGATIVES = "reviewed_negatives"
    LABEL_VERIFICATION = "label_verification"
    CONFIDENCE_DISTRIBUTION = "confidence_distribution"
    REVIEW_QUEUE = "review_queue"
    CLASS_CONFUSION = "class_confusion"
    PRECISION_RECALL = "precision_recall"
    IMAGE_QUALITY_DISTRIBUTION = "image_quality_distribution"
    EMBEDDING_SCORE_DISTRIBUTION = "embedding_score_distribution"


class AnalyticsGroupBy(StrEnum):
    """The one dimension a metric's buckets are keyed by."""

    CLASS = "class"
    GEOMETRY_KIND = "geometry_kind"
    SPLIT = "split"
    WIDTH = "width"
    HEIGHT = "height"
    ASPECT_RATIO = "aspect_ratio"
    ISSUE = "issue"
    SPLIT_PAIR = "split_pair"
    SIMILARITY = "similarity"
    PROVENANCE = "provenance"
    SHARPNESS = "sharpness"
    BRIGHTNESS = "brightness"
    CONTRAST = "contrast"
    CLIPPED_FRACTION = "clipped_fraction"
    SHORT_EDGE = "short_edge"
    UNIQUENESS = "uniqueness"
    REPRESENTATIVENESS = "representativeness"
    OUTLIER_SCORE = "outlier_score"
    RELATIVE_BOX_AREA = "relative_box_area"
    MASK_AREA = "mask_area"
    GEOMETRY_ANOMALY = "geometry_anomaly"


class AnalyticsMode(StrEnum):
    """`read` uses stored evidence only; `compute` may derive from it. Neither infers or writes."""

    READ = "read"
    COMPUTE = "compute"


class AnalyticsEmbeddingModel(StrEnum):
    """The embedding model a client names: `curated` is the workspace's curated model."""

    CURATED = "curated"


class AnalyticsStatus(StrEnum):
    """Whether a result could be measured; `unavailable` and `stale` carry a reason."""

    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    STALE = "stale"


class AnalyticsScopeRef(BaseModel):
    """The scope a query names."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: AnalyticsScopeKind
    id: UUID


class AnalyticsScope(BaseModel):
    """The scope a result was measured over, and the evidence revision it saw."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: AnalyticsScopeKind
    id: UUID
    #: A release's own id for a release; a digest of the trunk's members and labels for a dataset.
    #: A query that compared stored vectors appends ``+`` and a digest of the vectors it read.
    evidence_revision: str = Field(min_length=1)
    computed_at: datetime


class AnalyticsFilters(BaseModel):
    """Narrow what is counted. An empty list does not filter."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    classes: tuple[str, ...] = Field(default=(), max_length=ANALYTICS_MAX_FILTER_CLASSES)
    geometry_kinds: tuple[GeometryType, ...] = Field(default=(), max_length=len(GeometryType))
    splits: tuple[SplitFold, ...] = Field(default=(), max_length=3)

    @field_validator("classes")
    @classmethod
    def _bounded_names(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not 1 <= len(name) <= NAME_MAX_LENGTH for name in value):
            raise ValueError(f"a class filter is 1 to {NAME_MAX_LENGTH} characters")
        return tuple(sorted(set(value)))

    @field_validator("geometry_kinds", "splits")
    @classmethod
    def _canonical(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(sorted(set(value)))


class GeometryThresholds(BaseModel):
    """What `geometry_anomaly` flags: a value beyond a threshold, never one equal to it."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    #: ``tiny`` is an enclosing box covering less of the asset than this.
    min_relative_area: float = Field(default=0.001, ge=0.0, le=1.0)
    #: ``extreme_aspect_ratio`` is a long side more than this many times the short one.
    max_aspect_ratio: float = Field(default=10.0, ge=1.0, le=1000.0)


class AnalyticsQuery(BaseModel):
    """One metric over one scope."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: AnalyticsScopeRef
    metric: AnalyticsMetric
    filters: AnalyticsFilters = AnalyticsFilters()
    group_by: AnalyticsGroupBy | None = None
    bins: int = Field(default=ANALYTICS_DEFAULT_BINS, ge=ANALYTICS_MIN_BINS, le=ANALYTICS_MAX_BINS)
    limit: int = Field(default=ANALYTICS_DEFAULT_LIMIT, ge=1, le=ANALYTICS_MAX_LIMIT)
    cursor: str | None = None
    mode: AnalyticsMode = AnalyticsMode.READ
    #: The model whose stored asset vectors similarity metrics compare.
    embedding_model: EmbeddingModel | None = None
    #: What ``geometry_anomaly`` flags by; every other grouping ignores it.
    geometry_thresholds: GeometryThresholds = GeometryThresholds()

    def params_hash(
        self, group_by: AnalyticsGroupBy | None, algorithm: dict[str, Any] | None = None
    ) -> str:
        """A digest of the knobs that shape the answer, with ``group_by`` as resolved.

        ``algorithm`` is what a metric judges by beyond the query, such as its thresholds
        and version, so a change to it invalidates cursors minted before.
        """
        document: dict[str, Any] = {
            "filters": self.filters.model_dump(mode="json"),
            "group_by": None if group_by is None else str(group_by),
            "bins": self.bins,
        }
        if algorithm is not None:
            document["algorithm"] = algorithm
        return _digest(document)


class AnalyticsDenominator(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    value: int = Field(ge=0)


class AnalyticsCoverage(BaseModel):
    """Of what a metric considered: how many were measured, missing or stale.

    It counts assets for most metrics, annotations for `spatial_distribution` and
    `geometry_distribution` (masks only for `mask_area`), model labels for
    `confidence_distribution`, and vectors for `diversity`, `embedding_score_distribution` and
    `split_leakage` with a model, whatever the metric's `unit` says.
    Where it counts assets, ``total`` is every asset in the scope, whatever the filters.
    ``measured`` is every asset for a metric read from labels, folds or content hashes; for
    ``quality_issue_counts`` and ``image_quality_distribution`` it is the images decoded among the
    assets the filters keep, and ``missing`` the images there whose media is missing or does not
    decode.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    total: int = Field(ge=0)
    measured: int = Field(ge=0)
    missing: int = Field(ge=0)
    stale: int = Field(ge=0)


class AnalyticsProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    algorithm: str
    version: int = Field(ge=1)
    params_hash: str
    #: The thresholds the algorithm judged by, for a metric that has any.
    thresholds: dict[str, float] | None = None
    #: The model whose stored vectors were compared, for a metric that reads them.
    embedding_model: EmbeddingModel | None = None


class AnalyticsHistogram(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    edges: tuple[float, ...]
    counts: tuple[int, ...]


class AnalyticsQuantiles(BaseModel):
    """The quantiles of one class and fold, null for every class or every fold together.

    ``annotations`` were measured, on ``assets`` distinct assets, and ``missing`` were left out.
    A quantile is ``None`` when nothing was measured.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    label_class: str | None = None
    split: SplitFold | None = None
    annotations: int = Field(ge=0)
    missing: int = Field(ge=0)
    assets: int = Field(ge=0)
    p5: float | None = None
    p25: float | None = None
    p50: float | None = None
    p75: float | None = None
    p95: float | None = None


class SelectionRef(BaseModel):
    """A stateless token naming the occurrences behind a bucket. Not an authorization."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    token: str
    assets: int = Field(ge=0)


class AnalyticsBucket(BaseModel):
    """One bucket. ``facet`` is a second key a metric splits buckets by, null when it has none."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    value: int | float
    assets: int = Field(ge=0)
    #: ``value`` per asset of the population the metric's documentation names, when it has one.
    per_asset: float | None = None
    selection: SelectionRef
    facet: str | None = None


class AnalyticsResult(BaseModel):
    """What one query measured, over what, by which algorithm, and how completely."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: int = ANALYTICS_SCHEMA_VERSION
    scope: AnalyticsScope
    metric: AnalyticsMetric
    status: AnalyticsStatus
    reason: str | None = None
    unit: str | None = None
    group_by: AnalyticsGroupBy | None = None
    denominator: AnalyticsDenominator | None = None
    #: Every denominator a metric reports, ``denominator`` first, when it has more than one.
    denominators: tuple[AnalyticsDenominator, ...] = ()
    coverage: AnalyticsCoverage | None = None
    provenance: AnalyticsProvenance | None = None
    buckets: tuple[AnalyticsBucket, ...] = ()
    histogram: AnalyticsHistogram | None = None
    #: The same rows on every page: at most ``ANALYTICS_MAX_QUANTILE_ROWS`` of the
    #: ``quantile_rows`` there are.
    quantiles: tuple[AnalyticsQuantiles, ...] = ()
    quantile_rows: int = Field(default=0, ge=0)
    next_cursor: str | None = None
    selection: SelectionRef | None = None


class AnalyticsMetricInfo(BaseModel):
    """One catalogue entry: what a metric measures in, how it groups, and whether it is served."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: AnalyticsMetric
    unit: str
    group_by: tuple[AnalyticsGroupBy, ...]
    available: bool
    reason: str | None = None


class OccurrenceRef(BaseModel):
    """An asset, and the frame occurrence it was seen at, with its source and position there.

    The last three are ``None`` together for an asset in no clip or sequence.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    occurrence_id: UUID | None = None
    source_id: UUID | None = None
    position: int | None = Field(default=None, ge=0)


class OccurrencePage(BaseModel):
    """``total`` counts every occurrence behind the selection, ``assets`` the assets they show."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    items: tuple[OccurrenceRef, ...]
    total: int = Field(ge=0)
    assets: int = Field(ge=0)


class SelectionPayload(BaseModel):
    """What a selection token carries: enough to re-derive its occurrences statelessly."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    v: int = 1
    kind: AnalyticsScopeKind
    id: UUID
    revision: str
    metric: AnalyticsMetric
    group_by: AnalyticsGroupBy | None
    bucket: str | None
    filters: AnalyticsFilters
    bins: int | None = Field(
        default=None,
        ge=ANALYTICS_MIN_BINS,
        le=ANALYTICS_MAX_BINS,
        exclude_if=lambda value: value is None,
    )
    #: The algorithm digest a metric with thresholds or a versioned algorithm was judged by.
    algorithm: str | None = Field(default=None, exclude_if=lambda value: value is None)
    embedding_model: EmbeddingModel | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    #: A digest of the stored vectors a similarity bucket compared.
    vectors: str | None = Field(default=None, exclude_if=lambda value: value is None)
    #: A digest of every image an image-measurement bucket binned, and its value.
    measured: str | None = Field(default=None, exclude_if=lambda value: value is None)
    #: The thresholds a geometry-anomaly bucket was flagged by.
    geometry_thresholds: GeometryThresholds | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    #: The selection token a comparison side narrowed this scope's members to.
    within: str | None = Field(default=None, exclude_if=lambda value: value is None)


def _canonical_bytes(document: Any) -> bytes:
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _digest(document: Any) -> str:
    return hashlib.sha256(_canonical_bytes(document)).hexdigest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def encode_token(document: Any) -> str:
    """``base64url(canonical JSON).digest``: tamper-evident, not secret."""
    body = _canonical_bytes(document)
    return f"{_b64(body)}.{hashlib.sha256(body).hexdigest()[:_TOKEN_DIGEST_HEX]}"


def decode_token(token: str) -> Any | None:
    """The document ``token`` carries, or ``None`` when it is malformed, too long, or altered."""
    if len(token) > ANALYTICS_MAX_TOKEN_LENGTH:
        return None
    body_text, _, digest = token.partition(".")
    try:
        body = _unb64(body_text)
    except ValueError:
        return None
    if hashlib.sha256(body).hexdigest()[:_TOKEN_DIGEST_HEX] != digest:
        return None
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        return None


def selection_token(payload: SelectionPayload) -> str:
    return encode_token(payload.model_dump(mode="json"))


def read_selection(token: str) -> SelectionPayload | None:
    document = decode_token(token)
    if document is None:
        return None
    try:
        return SelectionPayload.model_validate(document)
    except ValidationError:
        return None
