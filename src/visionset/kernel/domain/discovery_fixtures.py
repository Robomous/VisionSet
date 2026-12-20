# usage: from visionset.kernel.domain.discovery_fixtures import DiscoveryFixture, judge
"""Verified fixtures for evaluating missing-object discovery, and the rules that score against them.

A fixture is a manifest of values: where it came from, its licence, how each image is
partitioned, and every reference object with whether anyone independently verified it. It
holds no media and runs no model. Two partitions exist: ``adaptive`` images may feed example
banks and calibration, ``held_out`` images are only ever scored, so
:meth:`DiscoveryFixture.assert_isolated` refuses any group, source or content hash that
reaches both sides and raises the sequence benchmark's ``BenchmarkLeakage``.

The declared denominators must equal what the references say, a held-out image must be
complete (every object in it is a reference) and may carry no unverified reference.
:func:`judge` applies the matching rule to one prediction and answers ``ambiguous`` rather
than guessing when a reference is itself contested, two references tie, or the overlap sits
within a stated band of the threshold; ambiguous predictions are outside every denominator.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from enum import StrEnum
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.geometry import BboxGeometry, Geometry
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.domain.prediction_comparison import GeometryMetric, overlap
from visionset.kernel.domain.schema import GeometryType
from visionset.kernel.domain.sequence_benchmark import BenchmarkLeakage

DISCOVERY_FIXTURE_VERSION: Final = 1
"""Bumped when a field is removed, renamed or changes meaning."""

_HEX = r"^[0-9a-f]{64}$"
_STRICT = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
_METRIC_OF: Final = {
    GeometryType.BBOX: GeometryMetric.BOX_IOU,
    GeometryType.MASK: GeometryMetric.MASK_IOU,
    GeometryType.POLYGON: GeometryMetric.POLYGON_IOU,
}


class FixtureInvalid(ValueError):
    """A manifest contradicts itself: a denominator, a completeness or verification rule."""


class Partition(StrEnum):
    ADAPTIVE = "adaptive"
    HELD_OUT = "held_out"


class Scenario(StrEnum):
    DENSE = "dense"
    SPARSE = "sparse"
    SMALL = "small"
    OCCLUDED = "occluded"


class Verification(StrEnum):
    #: A second, independent pass agreed with the reference.
    VERIFIED = "verified"
    #: Nobody checked it.
    UNVERIFIED = "unverified"
    #: The checkers disagreed or could not tell; it is never a hit nor a miss.
    AMBIGUOUS = "ambiguous"


class Outcome(StrEnum):
    MATCH = "match"
    UNMATCHED = "unmatched"
    AMBIGUOUS = "ambiguous"
    IGNORED = "ignored"
    NEGATIVE = "negative"


class Provenance(BaseModel):
    """Where the fixture's images and references came from. Only licensed or synthetic data."""

    model_config = _STRICT

    origin: str = Field(pattern="^(synthetic|public)$")
    licence: str = Field(min_length=1)
    description: str = Field(min_length=1)
    #: The generator's seed; required for a synthetic fixture so it can be rebuilt exactly.
    seed: int | None = None
    #: Where a public dataset is published; required for a public fixture.
    source_url: str | None = None

    @model_validator(mode="after")
    def _reproducible(self) -> Provenance:
        if self.origin == "synthetic" and self.seed is None:
            raise FixtureInvalid("a synthetic fixture records its seed")
        if self.origin == "public" and not self.source_url:
            raise FixtureInvalid("a public fixture records where it is published")
        return self


class FixtureRegion(BaseModel):
    """A region a person stated something about; ``label_class`` ``None`` means every class."""

    model_config = _STRICT

    bbox: BboxGeometry
    label_class: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)


class FixtureReference(BaseModel):
    """One object in an image; ``geometry`` is ``None`` for a box, else the mask or polygon."""

    model_config = _STRICT

    id: str = Field(min_length=1)
    label_class: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    kind: GeometryType
    bbox: BboxGeometry
    geometry: Geometry | None = None
    verification: Verification
    #: Who or what checked it; required exactly when it is verified.
    verified_by: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> FixtureReference:
        if self.kind not in _METRIC_OF:
            raise FixtureInvalid(f"reference {self.id!r}: {self.kind} is not a scored geometry")
        if self.kind is GeometryType.BBOX:
            if self.geometry is not None:
                raise FixtureInvalid(f"reference {self.id!r}: a box carries no other geometry")
        elif self.geometry is None or self.geometry.type is not self.kind:
            raise FixtureInvalid(f"reference {self.id!r}: it needs a {self.kind} geometry")
        if (self.verification is Verification.VERIFIED) != (self.verified_by is not None):
            raise FixtureInvalid(
                f"reference {self.id!r}: only a verified reference names a verifier"
            )
        return self

    def shape(self) -> Geometry:
        return self.geometry if self.geometry is not None else self.bbox


class FixtureImage(BaseModel):
    """One image: its identity, partition and what is in it."""

    model_config = _STRICT

    name: str = Field(min_length=1)
    #: Images of one clip or scene share a group; a group belongs to one partition.
    group: str = Field(min_length=1)
    source_id: UUID
    content_hash: str = Field(pattern=_HEX)
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    partition: Partition
    scenarios: tuple[Scenario, ...] = ()
    #: Every object in the image is a reference. An incomplete image cannot be held out.
    complete: bool
    references: tuple[FixtureReference, ...] = ()
    ignored: tuple[FixtureRegion, ...] = ()
    negatives: tuple[FixtureRegion, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> FixtureImage:
        ids = [one.id for one in self.references]
        if len(ids) != len(set(ids)):
            raise FixtureInvalid(f"image {self.name!r}: reference ids must be distinct")
        if Scenario.DENSE in self.scenarios and Scenario.SPARSE in self.scenarios:
            raise FixtureInvalid(f"image {self.name!r}: dense and sparse exclude each other")
        if self.partition is Partition.HELD_OUT:
            if not self.complete:
                raise FixtureInvalid(f"image {self.name!r}: a held-out image must be complete")
            if any(one.verification is Verification.UNVERIFIED for one in self.references):
                raise FixtureInvalid(
                    f"image {self.name!r}: a held-out image has no unverified reference"
                )
        return self


class PartitionCount(BaseModel):
    """The denominators of one partition. ``scored`` is what recall is measured over."""

    model_config = _STRICT

    images: int = Field(ge=0)
    references: int = Field(ge=0)
    verified: int = Field(ge=0)
    ambiguous: int = Field(ge=0)
    unverified: int = Field(ge=0)

    @property
    def scored(self) -> int:
        return self.verified


class MatchingRule(BaseModel):
    """How a prediction meets a reference, stated once for the whole fixture."""

    model_config = _STRICT

    class_aware: bool = True
    iou_threshold: float = Field(default=0.5, gt=0.0, le=1.0)
    #: An overlap this far below the threshold is ambiguous, not a miss.
    threshold_band: float = Field(default=0.05, ge=0.0, lt=1.0)
    #: Two references whose overlaps differ by at most this are a tie.
    tie_margin: float = Field(default=0.02, ge=0.0, lt=1.0)
    #: A region holds a prediction when this share of its box lies inside it.
    region_cover: float = Field(default=0.5, gt=0.0, le=1.0)


class DiscoveryFixture(BaseModel):
    """A reproducible evaluation fixture: its provenance, rule, images and denominators."""

    model_config = _STRICT

    version: int = DISCOVERY_FIXTURE_VERSION
    id: str = Field(min_length=1)
    provenance: Provenance
    rule: MatchingRule = Field(default_factory=MatchingRule)
    images: tuple[FixtureImage, ...] = Field(min_length=1)
    denominators: dict[Partition, PartitionCount]

    @model_validator(mode="after")
    def _consistent(self) -> DiscoveryFixture:
        if self.version != DISCOVERY_FIXTURE_VERSION:
            raise FixtureInvalid(
                f"fixture version {self.version} is not {DISCOVERY_FIXTURE_VERSION}"
            )
        names = [one.name for one in self.images]
        if len(names) != len(set(names)):
            raise FixtureInvalid("image names must be distinct")
        computed = self.counts()
        if self.denominators != computed:
            raise FixtureInvalid(
                f"declared denominators {_dump(self.denominators)} are not the manifest's "
                f"{_dump(computed)}"
            )
        return self

    def counts(self) -> dict[Partition, PartitionCount]:
        counts: dict[Partition, PartitionCount] = {}
        for partition in Partition:
            images = [one for one in self.images if one.partition is partition]
            states = Counter(ref.verification for one in images for ref in one.references)
            counts[partition] = PartitionCount(
                images=len(images),
                references=sum(states.values()),
                verified=states[Verification.VERIFIED],
                ambiguous=states[Verification.AMBIGUOUS],
                unverified=states[Verification.UNVERIFIED],
            )
        return counts

    def images_in(self, partition: Partition) -> tuple[FixtureImage, ...]:
        return tuple(one for one in self.images if one.partition is partition)

    def assert_isolated(self) -> None:
        """Refuse held-out images that share a group, a source or bytes with an adaptive one.

        Images on one side may share a group, a source or bytes; only the two sides are compared,
        and groups compare case-insensitively.

        Raises:
            BenchmarkLeakage: naming the two images and what they share.
            FixtureInvalid: the fixture has no held-out image.
        """
        held_out = self.images_in(Partition.HELD_OUT)
        if not held_out:
            raise FixtureInvalid("a fixture needs at least one held-out image")
        adaptive = self.images_in(Partition.ADAPTIVE)
        keys: dict[tuple[str, object], FixtureImage] = {}
        for one in adaptive:
            for key in _keys(one):
                keys.setdefault(key, one)
        for one in held_out:
            for key in _keys(one):
                other = keys.get(key)
                if other is not None:
                    raise BenchmarkLeakage(
                        f"held-out image {one.name!r} and adaptive image {other.name!r} share a "
                        f"{key[0]} ({key[1]}); an image belongs to one side of the split"
                    )


def _keys(one: FixtureImage) -> list[tuple[str, object]]:
    return [
        ("group", one.group.casefold()),
        ("source", one.source_id),
        ("content hash", one.content_hash),
    ]


def _dump(counts: dict[Partition, PartitionCount]) -> str:
    return str({key.value: value.model_dump() for key, value in counts.items()})


class Judgement(BaseModel):
    model_config = _STRICT

    outcome: Outcome
    reference_id: str | None = None
    overlap: float = 0.0
    #: Why the outcome is ambiguous: ``reference``, ``tie`` or ``threshold``.
    reason: str | None = None


def _inside(box: BboxGeometry, region: BboxGeometry) -> float:
    width = min(box.x + box.width, region.x + region.width) - max(box.x, region.x)
    height = min(box.y + box.height, region.y + region.height) - max(box.y, region.y)
    if width <= 0.0 or height <= 0.0:
        return 0.0
    return width * height / (box.width * box.height)


def _held(
    regions: Sequence[FixtureRegion], label_class: str, bbox: BboxGeometry, cover: float
) -> bool:
    return any(
        region.label_class in (None, label_class) and _inside(bbox, region.bbox) >= cover
        for region in regions
    )


def judge(
    rule: MatchingRule,
    image: FixtureImage,
    label_class: str,
    bbox: BboxGeometry,
    geometry: Geometry | None = None,
) -> Judgement:
    """Decide what one prediction on ``image`` is under ``rule``.

    A mask or polygon reference is measured under its own metric against a prediction of the same
    geometry, and by box IoU against its extent otherwise. The
    best overlap at or above the threshold is a ``match``, unless that reference is itself
    ambiguous or a second reference is within ``tie_margin`` of it (and within the band), in
    which case the answer is ``ambiguous``. An overlap within ``threshold_band`` below the
    threshold is ``ambiguous`` too. Otherwise the prediction is ``ignored`` or ``negative``
    when a stated region holds it, and ``unmatched`` when nothing does.
    """
    shape: Geometry = geometry if geometry is not None else bbox
    scored: list[tuple[float, FixtureReference]] = []
    for reference in image.references:
        if rule.class_aware and reference.label_class != label_class:
            continue
        value = overlap(_METRIC_OF[reference.kind], reference.shape(), shape)
        if value is None:
            value = overlap(GeometryMetric.BOX_IOU, reference.bbox, bbox)
        if value is not None and value > 0.0:
            scored.append((value, reference))
    scored.sort(key=lambda pair: (-pair[0], pair[1].id))
    if scored:
        best, reference = scored[0]
        if best >= rule.iou_threshold:
            reason = None
            if reference.verification is Verification.AMBIGUOUS:
                reason = "reference"
            elif (
                len(scored) > 1
                and scored[1][0] >= rule.iou_threshold - rule.threshold_band
                and (best - scored[1][0] <= rule.tie_margin)
            ):
                reason = "tie"
            if reason is not None:
                return Judgement(
                    outcome=Outcome.AMBIGUOUS,
                    reference_id=reference.id,
                    overlap=best,
                    reason=reason,
                )
            return Judgement(outcome=Outcome.MATCH, reference_id=reference.id, overlap=best)
        if best >= rule.iou_threshold - rule.threshold_band:
            return Judgement(
                outcome=Outcome.AMBIGUOUS,
                reference_id=reference.id,
                overlap=best,
                reason="threshold",
            )
    if _held(image.ignored, label_class, bbox, rule.region_cover):
        return Judgement(outcome=Outcome.IGNORED)
    if _held(image.negatives, label_class, bbox, rule.region_cover):
        return Judgement(outcome=Outcome.NEGATIVE)
    return Judgement(outcome=Outcome.UNMATCHED)


__all__ = [
    "DISCOVERY_FIXTURE_VERSION",
    "DiscoveryFixture",
    "FixtureImage",
    "FixtureInvalid",
    "FixtureReference",
    "FixtureRegion",
    "Judgement",
    "MatchingRule",
    "Outcome",
    "Partition",
    "PartitionCount",
    "Provenance",
    "Scenario",
    "Verification",
    "judge",
]
