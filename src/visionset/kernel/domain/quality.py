# usage: from visionset.kernel.domain import QualityReport, QualityIssue
"""The dataset quality report: a versioned, deterministic list of findings and who enforces each.

The report owns no validation of its own. Every check it names is a verdict some
other part of the kernel already reaches - the publish guards, ``verify``, the
export compatibility rows, the split report - read through the same function the
enforcing code calls, so the report and the guard cannot disagree. What is left
is report-only, and says so: ``guard`` is the error code of the refusal that
enforces an issue, or ``None``.

The body carries no time, so equal state gives equal bytes.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.dataset import ClassCount

QUALITY_REPORT_VERSION: Final = 1
"""Bumped when a code is removed, renamed or changes meaning. Adding a code does not bump it."""

EVIDENCE_CAP: Final = 20
"""Evidence ids listed per issue; ``evidence_total`` is always the true count."""


class QualitySeverity(StrEnum):
    """What an issue means for publishing and exporting."""

    #: Publish or export is refused, or its output cannot be trusted, until this is dealt with.
    BLOCKING = "blocking"
    #: Known coverage, metadata or export-loss problem. Nothing refuses on it.
    WARNING = "warning"
    #: A fact worth knowing, never a defect.
    INFO = "info"


class QualityScope(StrEnum):
    """Which artifact was judged, and where an issue was found."""

    #: A dataset's live trunk: what a publish would freeze.
    DRAFT = "draft"
    #: A published release: its frozen manifest, read-only.
    RELEASE = "release"
    #: A release judged for one export format or target.
    TARGET = "target"


_SEVERITY_ORDER: Final = {
    QualitySeverity.BLOCKING: 0,
    QualitySeverity.WARNING: 1,
    QualitySeverity.INFO: 2,
}


class QualityCode:
    """Every issue code of report version 1, in one place. The vocabulary is open to clients."""

    DATASET_EMPTY: Final = "DATASET_EMPTY"
    SCHEMA_MISSING: Final = "SCHEMA_MISSING"
    ANNOTATION_SCHEMA_VIOLATION: Final = "ANNOTATION_SCHEMA_VIOLATION"
    UNREVIEWED_WORK: Final = "UNREVIEWED_WORK"
    MEMBER_EMPTIED_UNDER_OPEN_WORK: Final = "MEMBER_EMPTIED_UNDER_OPEN_WORK"
    CALIBRATION_MISSING: Final = "CALIBRATION_MISSING"
    CALIBRATION_RESOLUTION_MISMATCH: Final = "CALIBRATION_RESOLUTION_MISMATCH"
    MEDIA_MISSING: Final = "MEDIA_MISSING"
    MEDIA_CORRUPT: Final = "MEDIA_CORRUPT"
    MANIFEST_ALTERED: Final = "MANIFEST_ALTERED"
    RELEASE_CACHE_MISMATCH: Final = "RELEASE_CACHE_MISMATCH"
    UNLABELED_ASSET: Final = "UNLABELED_ASSET"
    NO_ANNOTATIONS: Final = "NO_ANNOTATIONS"
    CLASS_WITHOUT_EXAMPLES: Final = "CLASS_WITHOUT_EXAMPLES"
    DUPLICATE_CONTENT: Final = "DUPLICATE_CONTENT"
    ASSET_SIZE_MISSING: Final = "ASSET_SIZE_MISSING"
    EXPORT_CLASS_DROPPED: Final = "EXPORT_CLASS_DROPPED"
    EXPORT_CLASS_DEGRADED: Final = "EXPORT_CLASS_DEGRADED"
    EXPORT_MODALITY_DROPPED: Final = "EXPORT_MODALITY_DROPPED"
    EXPORT_ASSETS_UNTAGGED: Final = "EXPORT_ASSETS_UNTAGGED"
    EXPORT_REFUSED: Final = "EXPORT_REFUSED"
    SPLIT_NOT_DEFINED: Final = "SPLIT_NOT_DEFINED"
    SPLIT_TOO_FEW_UNITS: Final = "SPLIT_TOO_FEW_UNITS"
    SPLIT_EMPTY_FOLD: Final = "SPLIT_EMPTY_FOLD"
    SPLIT_NO_GROUP_LABELS: Final = "SPLIT_NO_GROUP_LABELS"
    SPLIT_PARTIAL_GROUP_LABELS: Final = "SPLIT_PARTIAL_GROUP_LABELS"
    SPLIT_LABELS_BRIDGED: Final = "SPLIT_LABELS_BRIDGED"
    SPLIT_DUPLICATES_MERGED: Final = "SPLIT_DUPLICATES_MERGED"
    SPLIT_CLASS_MISSING_FROM_FOLD: Final = "SPLIT_CLASS_MISSING_FROM_FOLD"
    SPLIT_NO_SEQUENCES: Final = "SPLIT_NO_SEQUENCES"
    SPLIT_UNSEQUENCED_ASSETS: Final = "SPLIT_UNSEQUENCED_ASSETS"
    SPLIT_BLOCKS_BRIDGED: Final = "SPLIT_BLOCKS_BRIDGED"
    SPLIT_SEQUENCE_BOUNDARIES: Final = "SPLIT_SEQUENCE_BOUNDARIES"


class QualityIssue(BaseModel):
    """One finding.

    ``count`` is how many things the issue is about (assets, annotations, classes,
    by code) and ``evidence`` lists at most :data:`EVIDENCE_CAP` stable ids of
    them, sorted; ``evidence_total`` is how many there are. ``guard`` names the
    error code that refuses on this issue today, or ``None`` for a report-only
    check; ``consent`` names the flag that lets the guarded action proceed.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    severity: QualitySeverity
    scope: QualityScope
    message: str
    remedy: str
    count: int = Field(ge=0)
    evidence: tuple[str, ...] = ()
    evidence_total: int = Field(default=0, ge=0)
    guard: str | None = None
    consent: str | None = None

    @property
    def enforced(self) -> bool:
        """Whether a hard guard refuses on this issue, rather than the report alone saying so."""
        return self.guard is not None

    @property
    def truncated(self) -> bool:
        return self.evidence_total > len(self.evidence)


class QualityCounts(BaseModel):
    """Issues per severity."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    blocking: int = Field(default=0, ge=0)
    warning: int = Field(default=0, ge=0)
    info: int = Field(default=0, ge=0)


class QualityLimits(BaseModel):
    """What bounds the report, stated so a reader can tell a cut list from a whole one."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_per_issue: int = Field(default=EVIDENCE_CAP, ge=1)


class QualityReport(BaseModel):
    """What a dataset, a release or a release for one target looks like to a trainer.

    ``subject_id`` is the dataset's id for ``draft`` and the release's for
    ``release`` and ``target``. ``format`` and ``target`` name the export context
    of a ``target`` report and are ``None`` otherwise. ``truncated`` is true when
    any issue lists fewer ids than it has.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = QUALITY_REPORT_VERSION
    scope: QualityScope
    subject_id: str
    format: str | None = None
    target: str | None = None
    assets: int = Field(ge=0)
    issues: tuple[QualityIssue, ...] = ()
    counts: QualityCounts = QualityCounts()
    class_counts: tuple[ClassCount, ...] = ()
    truncated: bool = False
    limits: QualityLimits = QualityLimits()


def capped(ids: list[str]) -> tuple[tuple[str, ...], int]:
    """The first :data:`EVIDENCE_CAP` of the sorted distinct ids, and how many there were."""
    distinct = sorted(set(ids))
    return tuple(distinct[:EVIDENCE_CAP]), len(distinct)


def assemble(
    *,
    scope: QualityScope,
    subject_id: str,
    assets: int,
    issues: list[QualityIssue],
    class_counts: tuple[ClassCount, ...],
    format: str | None = None,
    target: str | None = None,
) -> QualityReport:
    """Order the issues, count them and settle ``truncated``: the one place a report is built."""
    ordered = tuple(
        sorted(issues, key=lambda one: (_SEVERITY_ORDER[one.severity], one.code, one.evidence))
    )
    return QualityReport(
        scope=scope,
        subject_id=subject_id,
        format=format,
        target=target,
        assets=assets,
        issues=ordered,
        counts=QualityCounts(
            blocking=sum(one.severity is QualitySeverity.BLOCKING for one in ordered),
            warning=sum(one.severity is QualitySeverity.WARNING for one in ordered),
            info=sum(one.severity is QualitySeverity.INFO for one in ordered),
        ),
        class_counts=tuple(sorted(class_counts, key=lambda one: one.label_class)),
        truncated=any(one.truncated for one in ordered),
    )
