# usage: from visionset.server.signal_models import ImageSignalReportOut, SuspectAnnotationReportOut
"""The image-signal and suspect-annotation reports on the wire.

Beside ``models.py`` rather than in it, for the reason ``inference_models.py`` is: the
module is at its size ceiling. A class docstring ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from typing import Self
from uuid import UUID

from pydantic import BaseModel

from visionset.kernel.domain import (
    ImageMeasurementStatus,
    ImageSignal,
    ImageSignalReport,
    ImageSignalThresholds,
    QualitySeverity,
    SuspectAnnotationReport,
    SuspectFinding,
    UnmeasuredCounts,
)
from visionset.server.models import BackgroundJobOut, QualityLimitsOut


class ImageSignalEvidenceOut(BaseModel):
    """One flagged asset; `measured` and `threshold` are null when it could not be measured."""

    asset_id: str
    measured: float | None
    threshold: float | None


class ImageSignalOut(BaseModel):
    """Every asset that raised one code. Always `info`: a signal, not a confirmed defect."""

    code: str
    severity: QualitySeverity
    message: str
    remedy: str
    count: int
    evidence: list[ImageSignalEvidenceOut]
    truncated: bool

    @classmethod
    def of(cls, signal: ImageSignal) -> Self:
        return cls(
            code=signal.code,
            severity=signal.severity,
            message=signal.message,
            remedy=signal.remedy,
            count=signal.count,
            evidence=[
                ImageSignalEvidenceOut(
                    asset_id=one.asset_id, measured=one.measured, threshold=one.threshold
                )
                for one in signal.evidence
            ],
            truncated=signal.truncated,
        )


class ImageSignalThresholdsOut(BaseModel):
    """The thresholds a report was measured against."""

    min_short_edge: int
    max_aspect_ratio: float
    min_sharpness: float
    min_brightness: float
    max_brightness: float
    max_clipped_fraction: float
    min_contrast: float

    @classmethod
    def of(cls, thresholds: ImageSignalThresholds) -> Self:
        return cls(**thresholds.model_dump())


class UnmeasuredCountsOut(BaseModel):
    """How many images have no measurement, by reason."""

    missing_media: int
    unsupported_bit_depth: int
    undecodable: int

    @classmethod
    def of(cls, counts: UnmeasuredCounts) -> Self:
        return cls(**counts.model_dump())


class ImageMeasurementStatusOut(BaseModel):
    """How much of a dataset has kept image measurements now, and its latest background pass."""

    dataset_id: UUID
    revision: str
    version: int
    images: int
    measured: int
    missing_media: int
    unsupported_bit_depth: int
    unmeasured: int
    job: BackgroundJobOut | None

    @classmethod
    def of(cls, status: ImageMeasurementStatus) -> Self:
        return cls(
            dataset_id=status.dataset_id,
            revision=status.revision,
            version=status.version,
            images=status.images,
            measured=status.measured,
            missing_media=status.missing_media,
            unsupported_bit_depth=status.unsupported_bit_depth,
            unmeasured=status.unmeasured,
            job=None if status.job is None else BackgroundJobOut.of(status.job),
        )


class ImageSignalReportOut(BaseModel):
    """Image signals of a dataset's trunk. Read-only, deterministic, and without time."""

    version: int
    subject_id: str
    assets: int
    measured: int
    unmeasured: UnmeasuredCountsOut
    skipped: int
    flagged: int
    thresholds: ImageSignalThresholdsOut
    signals: list[ImageSignalOut]
    truncated: bool
    limits: QualityLimitsOut

    @classmethod
    def of(cls, report: ImageSignalReport) -> Self:
        return cls(
            version=report.version,
            subject_id=report.subject_id,
            assets=report.assets,
            measured=report.measured,
            unmeasured=UnmeasuredCountsOut.of(report.unmeasured),
            skipped=report.skipped,
            flagged=report.flagged,
            thresholds=ImageSignalThresholdsOut.of(report.thresholds),
            signals=[ImageSignalOut.of(one) for one in report.signals],
            truncated=report.truncated,
            limits=QualityLimitsOut(evidence_per_issue=report.limits.evidence_per_issue),
        )


class SuspectFindingOut(BaseModel):
    """A suspicion about one reviewed label, with its evidence; never a confirmed error."""

    kind: str
    score: float
    annotation_id: str
    asset_id: str
    unit_id: str
    label_class: str
    related_id: str
    related_class: str
    model: str | None
    iou: float
    confidence: float | None
    reason: str

    @classmethod
    def of(cls, finding: SuspectFinding) -> Self:
        return cls.model_validate(finding.model_dump(mode="json"))


class SuspicionThresholdsOut(BaseModel):
    min_confidence: float
    match_iou: float
    geometry_iou: float
    duplicate_iou: float


class SuspectAnnotationReportOut(BaseModel):
    """Suspect annotations of a dataset's trunk, highest score first. Read-only."""

    version: int
    subject_id: str
    annotations: int
    unreviewed: int
    unmeasured: int
    models: list[str]
    predictions: int
    thresholds: SuspicionThresholdsOut
    count: int
    class_count: int
    geometry_count: int
    duplicate_count: int
    flagged: int
    findings: list[SuspectFindingOut]
    truncated: bool
    limits: QualityLimitsOut

    @classmethod
    def of(cls, report: SuspectAnnotationReport) -> Self:
        return cls.model_validate(report.model_dump(mode="json"))
