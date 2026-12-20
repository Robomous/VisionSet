# usage: from visionset.kernel.domain import FusionCandidate, FusionPolicy, fuse_candidates
"""Class-aware overlap suppression and fusion over candidate predictions, with its evidence.

A model, a pipeline or several runs together can answer one object more than
once. This decides, over values and nothing else, which candidates stand for the
same object and what is kept for it, and records every decision so a reviewer can
see what was merged or suppressed, into what, at what overlap and threshold.

**Only candidates are ever dropped.** Labels already on the asset are read to
suppress a candidate that repeats one; the outcome has no way to name a label for
removal, so a reviewed annotation can never be lost here.

**Two candidates are one object when they share a class and a shape type and
their extents overlap by more than the threshold.** Overlap is the intersection
over union of :func:`~visionset.kernel.domain.extent_of`; a shape with no extent
is never compared and is always kept. Different shape types are never compared,
because a run that writes a box and a polygon for each region means both. With
``class_aware`` off, classes are compared across and the winner's class threshold
applies.

**The ranking is total and independent of input order:** confidence, highest
first, then class name, then the top and then the left of the extent, then the
geometry's canonical JSON, then the candidate key. Clusters form greedily in that
order against the winner's own geometry, and the outcome lists kept candidates in
that order.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from enum import StrEnum
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.annotation import Annotation
from visionset.kernel.domain.geometry import BboxGeometry, Geometry, extent_of
from visionset.kernel.domain.tracking import box_iou

DEFAULT_FUSION_IOU_THRESHOLD: Final = 0.5

_Threshold = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]


class FusionMode(StrEnum):
    """What one cluster of duplicates becomes."""

    #: The top-ranked candidate, unchanged; the rest are suppressed.
    SUPPRESS = "suppress"
    #: For boxes, one box whose corners are the members' confidence-weighted mean,
    #: at the winner's confidence; any other shape is kept as ``SUPPRESS`` keeps it.
    FUSE = "fuse"


class FusionPolicy(BaseModel):
    """How candidates are judged duplicates and what a cluster of them becomes.

    An overlap strictly greater than the threshold is a duplicate: ``0.0`` merges
    any touching pair, and ``1.0`` merges nothing.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: FusionMode = FusionMode.SUPPRESS
    iou_threshold: _Threshold = DEFAULT_FUSION_IOU_THRESHOLD
    #: Thresholds replacing ``iou_threshold`` for the classes named.
    class_iou_threshold: dict[str, _Threshold] = Field(default_factory=dict)
    class_aware: bool = True

    def threshold_for(self, label_class: str) -> float:
        """The threshold a cluster led by ``label_class`` merges at."""
        return self.class_iou_threshold.get(label_class, self.iou_threshold)


class FusionCandidate(BaseModel):
    """One candidate prediction, under a key unique among those fused together."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str = Field(min_length=1)
    label_class: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    #: In the asset's native pixel frame, like every stored geometry.
    geometry: Geometry


class FusionDisposition(StrEnum):
    """What happened to one candidate."""

    #: Kept as it was answered.
    KEPT = "kept"
    #: Kept as the representative of a cluster whose box was fused.
    FUSED = "fused"
    #: Dropped as a duplicate of a kept candidate, named in ``by``.
    SUPPRESSED = "suppressed"
    #: Dropped as a repeat of a label already on the asset, named in ``by``.
    COVERED = "covered"


class FusionDecision(BaseModel):
    """The evidence for one candidate: what became of it, because of what."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate: str
    disposition: FusionDisposition
    #: The kept candidate's key, or the existing annotation's id; ``None`` when kept.
    by: str | None = None
    #: The overlap with ``by``, which exceeded ``threshold``.
    iou: float | None = None
    threshold: float | None = None


class FusedCandidate(BaseModel):
    """One object the candidates name, and which candidates it absorbed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    label_class: str
    confidence: float = Field(ge=0.0, le=1.0)
    geometry: Geometry
    #: The cluster's keys in rank order, this one first.
    members: tuple[str, ...]


class FusionOutcome(BaseModel):
    """What survives, in rank order, and one decision per candidate in rank order."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    policy: FusionPolicy
    kept: tuple[FusedCandidate, ...]
    decisions: tuple[FusionDecision, ...]


def _rank_key(candidate: FusionCandidate) -> tuple[float, str, float, float, str, str]:
    extent = extent_of(candidate.geometry)
    top, left = (extent.y, extent.x) if extent is not None else (0.0, 0.0)
    canonical = json.dumps(
        candidate.geometry.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    )
    return (-candidate.confidence, candidate.label_class, top, left, canonical, candidate.key)


def _comparable(policy: FusionPolicy, one: str, other: str) -> bool:
    return not policy.class_aware or one == other


def _fused_box(members: Sequence[tuple[FusionCandidate, BboxGeometry]]) -> BboxGeometry:
    weights = [candidate.confidence for candidate, _ in members]
    total = sum(weights)
    if total == 0.0:
        weights, total = [1.0] * len(members), float(len(members))

    def mean(values: Sequence[float]) -> float:
        return sum(w * v for w, v in zip(weights, values, strict=True)) / total

    boxes = [box for _, box in members]
    left = mean([b.x for b in boxes])
    top = mean([b.y for b in boxes])
    right = mean([b.x + b.width for b in boxes])
    bottom = mean([b.y + b.height for b in boxes])
    return BboxGeometry(x=left, y=top, width=right - left, height=bottom - top)


def fuse_candidates(
    candidates: Sequence[FusionCandidate],
    *,
    annotations: Sequence[Annotation] = (),
    policy: FusionPolicy | None = None,
) -> FusionOutcome:
    """Deduplicate ``candidates`` against each other and against ``annotations``.

    ``annotations`` are the labels already on the asset. A candidate repeating
    one is ``COVERED`` by the first, in id order, that it overlaps beyond the
    threshold; the labels themselves are only read.

    Raises:
        ValueError: two candidates share a key.
    """
    policy = policy or FusionPolicy()
    keys = [candidate.key for candidate in candidates]
    if len(set(keys)) != len(keys):
        duplicated = sorted({key for key in keys if keys.count(key) > 1})
        raise ValueError(f"candidate keys must be unique; repeated: {duplicated}")

    existing = sorted(
        (
            (annotation, extent)
            for annotation in annotations
            if (extent := extent_of(annotation.geometry)) is not None
        ),
        key=lambda pair: str(pair[0].id),
    )
    ranked = sorted(candidates, key=_rank_key)
    decisions: dict[str, FusionDecision] = {}
    remaining: list[tuple[FusionCandidate, BboxGeometry | None]] = []

    for candidate in ranked:
        extent = extent_of(candidate.geometry)
        if extent is not None:
            threshold = policy.threshold_for(candidate.label_class)
            for annotation, other in existing:
                if annotation.geometry.type != candidate.geometry.type:
                    continue
                if not _comparable(policy, candidate.label_class, annotation.label_class):
                    continue
                iou = box_iou(extent, other)
                if iou > threshold:
                    decisions[candidate.key] = FusionDecision(
                        candidate=candidate.key,
                        disposition=FusionDisposition.COVERED,
                        by=str(annotation.id),
                        iou=iou,
                        threshold=threshold,
                    )
                    break
        if candidate.key not in decisions:
            remaining.append((candidate, extent))

    kept: list[FusedCandidate] = []
    absorbed: set[str] = set()
    for index, (winner, extent) in enumerate(remaining):
        if winner.key in absorbed:
            continue
        threshold = policy.threshold_for(winner.label_class)
        members: list[tuple[FusionCandidate, BboxGeometry]] = []
        if extent is not None:
            members.append((winner, extent))
            for member, member_extent in remaining[index + 1 :]:
                if (
                    member.key in absorbed
                    or member_extent is None
                    or member.geometry.type != winner.geometry.type
                    or not _comparable(policy, winner.label_class, member.label_class)
                ):
                    continue
                iou = box_iou(extent, member_extent)
                if iou > threshold:
                    absorbed.add(member.key)
                    members.append((member, member_extent))
                    decisions[member.key] = FusionDecision(
                        candidate=member.key,
                        disposition=FusionDisposition.SUPPRESSED,
                        by=winner.key,
                        iou=iou,
                        threshold=threshold,
                    )
        geometry: Geometry = winner.geometry
        disposition = FusionDisposition.KEPT
        if (
            policy.mode is FusionMode.FUSE
            and len(members) > 1
            and isinstance(winner.geometry, BboxGeometry)
        ):
            geometry = _fused_box(members)
            disposition = FusionDisposition.FUSED
        decisions[winner.key] = FusionDecision(candidate=winner.key, disposition=disposition)
        kept.append(
            FusedCandidate(
                key=winner.key,
                label_class=winner.label_class,
                confidence=winner.confidence,
                geometry=geometry,
                members=tuple(candidate.key for candidate, _ in members) or (winner.key,),
            )
        )

    return FusionOutcome(
        policy=policy,
        kept=tuple(kept),
        decisions=tuple(decisions[candidate.key] for candidate in ranked),
    )
