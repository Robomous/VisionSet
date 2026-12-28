# usage: from visionset.kernel.domain import ImageSignalReport, ImageSignalThresholds
"""Image-quality signals: measured facts about a trunk's pixels, never confirmed defects.

A signal says a measurement crossed a threshold the caller chose. Nothing is
rejected, removed or fixed; every signal is ``info``. Embedding outliers are a separate
report over stored vectors: :mod:`visionset.kernel.domain.embedding_outliers`.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from enum import StrEnum
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.job import BackgroundJob
from visionset.kernel.domain.quality import EVIDENCE_CAP, QualityLimits, QualitySeverity
from visionset.kernel.errors import InvalidImageSignalThresholds

IMAGE_SIGNALS_VERSION: Final = 2
"""Bumped when a code or a measurement is removed, renamed or changes meaning.

Version 2 reports pixels deeper than 8 bits that Pillow cannot scale down, such as 16-bit
greyscale, as unmeasured. Version 1 measured them as if every value above 255 were white.
"""

IMAGE_MEASUREMENT_JOB_TYPE: Final = "analytics.measure_images"
"""The background job that keeps every image measurement of a dataset."""

SIGNAL_EDGE: Final = 512
"""Pixel measurements use a grayscale copy no longer than this, so thresholds hold at any size."""


class ImageSignalCode:
    """Every signal code. The vocabulary is open to clients."""

    IMAGE_TOO_SMALL: Final = "IMAGE_TOO_SMALL"
    IMAGE_ASPECT_EXTREME: Final = "IMAGE_ASPECT_EXTREME"
    IMAGE_BLURRY: Final = "IMAGE_BLURRY"
    IMAGE_UNDEREXPOSED: Final = "IMAGE_UNDEREXPOSED"
    IMAGE_OVEREXPOSED: Final = "IMAGE_OVEREXPOSED"
    IMAGE_CLIPPED: Final = "IMAGE_CLIPPED"
    IMAGE_LOW_CONTRAST: Final = "IMAGE_LOW_CONTRAST"
    IMAGE_UNMEASURABLE: Final = "IMAGE_UNMEASURABLE"


# name -> (lowest allowed, highest allowed)
_RANGES: Final[dict[str, tuple[float, float]]] = {
    "min_short_edge": (1, 100_000),
    "max_aspect_ratio": (1.0, 1000.0),
    "min_sharpness": (0.0, 16_384.0),
    "min_brightness": (0.0, 255.0),
    "max_brightness": (0.0, 255.0),
    "max_clipped_fraction": (0.0, 1.0),
    "min_contrast": (0.0, 128.0),
}


class ImageSignalThresholds(BaseModel):
    """Where each measurement starts to count as a signal. Every field has a default.

    Raises:
        InvalidImageSignalThresholds: a value outside its range, not finite, or
            ``min_brightness`` not below ``max_brightness``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    min_short_edge: int = 64
    max_aspect_ratio: float = 4.0
    min_sharpness: float = 25.0
    min_brightness: float = 40.0
    max_brightness: float = 215.0
    max_clipped_fraction: float = 0.25
    min_contrast: float = 10.0

    @model_validator(mode="after")
    def _in_range(self) -> ImageSignalThresholds:
        for name, (low, high) in _RANGES.items():
            value = getattr(self, name)
            if not math.isfinite(value) or not low <= value <= high:
                raise InvalidImageSignalThresholds(
                    f"{name} must be between {low:g} and {high:g}, not {value}"
                )
        if self.min_brightness >= self.max_brightness:
            raise InvalidImageSignalThresholds(
                f"min_brightness ({self.min_brightness:g}) must be below "
                f"max_brightness ({self.max_brightness:g})"
            )
        return self

    @classmethod
    def overriding(cls, **given: float | int | None) -> ImageSignalThresholds:
        """The defaults, with every value the caller gave (``None`` means not given)."""
        return cls.model_validate(
            {name: value for name, value in given.items() if value is not None}
        )


class ImageMeasurement(BaseModel):
    """One image: size as displayed, the rest on the :data:`SIGNAL_EDGE` grayscale copy."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    width: int = Field(ge=1)
    height: int = Field(ge=1)
    sharpness: float = Field(ge=0)
    brightness: float = Field(ge=0, le=255)
    contrast: float = Field(ge=0)
    clipped_fraction: float = Field(ge=0, le=1)


class UnmeasuredReason(StrEnum):
    """Why an image has no measurement. The three have different remedies."""

    #: No file in the workspace has this content.
    MISSING_MEDIA = "missing_media"
    #: The file decodes to pixels that are not 8 bits a channel, which no threshold is set for.
    UNSUPPORTED_BIT_DEPTH = "unsupported_bit_depth"
    #: The file does not decode, or its bytes are not the content it is stored as.
    UNDECODABLE = "undecodable"


class UnmeasuredCounts(BaseModel):
    """How many images have no measurement, by reason."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    missing_media: int = Field(default=0, ge=0)
    unsupported_bit_depth: int = Field(default=0, ge=0)
    undecodable: int = Field(default=0, ge=0)

    @classmethod
    def of(cls, reasons: Iterable[UnmeasuredReason]) -> UnmeasuredCounts:
        counted = dict.fromkeys(UnmeasuredReason, 0)
        for reason in reasons:
            counted[reason] += 1
        return cls(**{str(reason): count for reason, count in counted.items()})

    @property
    def total(self) -> int:
        return self.missing_media + self.unsupported_bit_depth + self.undecodable

    @property
    def notes(self) -> tuple[str, ...]:
        """One phrase per reason that occurred."""
        phrases = (
            (self.missing_media, "image(s) whose media is missing"),
            (self.unsupported_bit_depth, "image(s) with an unsupported bit depth"),
            (self.undecodable, "image(s) that do not decode"),
        )
        return tuple(f"{count} {phrase}" for count, phrase in phrases if count)


class ImageMeasurementRun(BaseModel):
    """What one pass over a dataset's images came to. Every count is of distinct contents.

    ``reused`` were measured before this pass and ``measured`` by it. ``remaining`` were not
    reached, because the pass was stopped or limited.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_id: UUID
    revision: str
    images: int = Field(ge=0)
    reused: int = Field(ge=0)
    measured: int = Field(ge=0)
    unmeasured: UnmeasuredCounts = UnmeasuredCounts()
    remaining: int = Field(ge=0)
    stopped_early: bool = False


class ImageMeasurementStatus(BaseModel):
    """How much of a dataset has kept measurements now, and its latest background pass.

    Counts are of distinct contents, and ``images`` is the sum of the other four.
    ``unmeasured`` is what a pass would try: images none has reached, and images that did not
    decode.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_id: UUID
    revision: str
    version: int = IMAGE_SIGNALS_VERSION
    images: int = Field(ge=0)
    measured: int = Field(ge=0)
    missing_media: int = Field(ge=0)
    unsupported_bit_depth: int = Field(ge=0)
    unmeasured: int = Field(ge=0)
    job: BackgroundJob | None = None


class ImageSignalEvidence(BaseModel):
    """One flagged asset: what it measured and the threshold it crossed; null if unmeasured."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str
    measured: float | None = None
    threshold: float | None = None


class ImageSignal(BaseModel):
    """Every asset that raised one code. ``evidence`` is at most :data:`EVIDENCE_CAP` of them,
    sorted by asset id; ``count`` is how many there are."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    severity: Literal[QualitySeverity.INFO] = QualitySeverity.INFO
    message: str
    remedy: str
    count: int = Field(ge=0)
    evidence: tuple[ImageSignalEvidence, ...] = ()

    @property
    def truncated(self) -> bool:
        return self.count > len(self.evidence)


class ImageSignalReport(BaseModel):
    """The image signals of a dataset's trunk, read-only and without time.

    ``assets`` counts the members, ``measured`` the images measured, ``unmeasured`` the images
    that could not be, by reason, and ``skipped`` the members that are not images.
    ``flagged`` counts distinct assets with at least one signal.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = IMAGE_SIGNALS_VERSION
    subject_id: str
    assets: int = Field(ge=0)
    measured: int = Field(ge=0)
    unmeasured: UnmeasuredCounts = UnmeasuredCounts()
    skipped: int = Field(ge=0)
    flagged: int = Field(ge=0)
    thresholds: ImageSignalThresholds
    signals: tuple[ImageSignal, ...] = ()
    truncated: bool = False
    limits: QualityLimits = QualityLimits()


# code -> (message, remedy)
_WORDING: Final[dict[str, tuple[str, str]]] = {
    ImageSignalCode.IMAGE_TOO_SMALL: (
        "Images whose shorter edge is below min_short_edge.",
        "Check that small objects are still visible at this size.",
    ),
    ImageSignalCode.IMAGE_ASPECT_EXTREME: (
        "Images whose long edge is more than max_aspect_ratio times the short one.",
        "Check that a trainer's resize will not squash them.",
    ),
    ImageSignalCode.IMAGE_BLURRY: (
        "Images whose sharpness is below min_sharpness.",
        "Look at them; motion blur or focus may hide what the labels describe.",
    ),
    ImageSignalCode.IMAGE_UNDEREXPOSED: (
        "Images whose mean brightness is below min_brightness.",
        "Look at them; detail may be lost in the dark.",
    ),
    ImageSignalCode.IMAGE_OVEREXPOSED: (
        "Images whose mean brightness is above max_brightness.",
        "Look at them; detail may be washed out.",
    ),
    ImageSignalCode.IMAGE_CLIPPED: (
        "Images with more than max_clipped_fraction of pixels at pure black or white.",
        "Look at them; clipped regions carry no detail.",
    ),
    ImageSignalCode.IMAGE_LOW_CONTRAST: (
        "Images whose contrast is below min_contrast.",
        "Look at them; fog, glare or a flat scene may hide edges.",
    ),
    ImageSignalCode.IMAGE_UNMEASURABLE: (
        "Images whose media is missing, does not decode or has an unsupported bit depth, so "
        "nothing was measured.",
        "See unmeasured for how many of each; the quality report names missing and corrupt media.",
    ),
}

_NOT_A_DEFECT: Final = " A signal, not a confirmed defect."

Finding = tuple[str, str, float | None, float | None]
"""``(asset_id, code, measured, threshold)``."""


def judge(asset_id: str, found: ImageMeasurement, limits: ImageSignalThresholds) -> list[Finding]:
    """Every threshold this measurement crosses, with the measured value."""
    short, long = sorted((found.width, found.height))
    checks: tuple[tuple[str, float, float, bool], ...] = (
        (ImageSignalCode.IMAGE_TOO_SMALL, short, limits.min_short_edge, True),
        (ImageSignalCode.IMAGE_ASPECT_EXTREME, long / short, limits.max_aspect_ratio, False),
        (ImageSignalCode.IMAGE_BLURRY, found.sharpness, limits.min_sharpness, True),
        (ImageSignalCode.IMAGE_UNDEREXPOSED, found.brightness, limits.min_brightness, True),
        (ImageSignalCode.IMAGE_OVEREXPOSED, found.brightness, limits.max_brightness, False),
        (ImageSignalCode.IMAGE_CLIPPED, found.clipped_fraction, limits.max_clipped_fraction, False),
        (ImageSignalCode.IMAGE_LOW_CONTRAST, found.contrast, limits.min_contrast, True),
    )
    return [
        (asset_id, code, round(value, 4), float(limit))
        for code, value, limit, below in checks
        if (value < limit if below else value > limit)
    ]


def unmeasurable(asset_id: str) -> Finding:
    return (asset_id, ImageSignalCode.IMAGE_UNMEASURABLE, None, None)


def assemble_signals(
    *,
    subject_id: str,
    assets: int,
    measured: int,
    skipped: int,
    thresholds: ImageSignalThresholds,
    findings: list[Finding],
    unmeasured: UnmeasuredCounts | None = None,
) -> ImageSignalReport:
    """Group findings by code, sort and cap the evidence: the one place a report is built."""
    by_code: dict[str, list[ImageSignalEvidence]] = {}
    for asset_id, code, value, limit in sorted(findings, key=lambda one: (one[1], one[0])):
        by_code.setdefault(code, []).append(
            ImageSignalEvidence(asset_id=asset_id, measured=value, threshold=limit)
        )
    signals = tuple(
        ImageSignal(
            code=code,
            message=_WORDING[code][0] + _NOT_A_DEFECT,
            remedy=_WORDING[code][1],
            count=len(rows),
            evidence=tuple(rows[:EVIDENCE_CAP]),
        )
        for code, rows in by_code.items()
    )
    return ImageSignalReport(
        subject_id=subject_id,
        assets=assets,
        measured=measured,
        unmeasured=unmeasured or UnmeasuredCounts(),
        skipped=skipped,
        flagged=len({one[0] for one in findings}),
        thresholds=thresholds,
        signals=signals,
        truncated=any(one.truncated for one in signals),
    )
