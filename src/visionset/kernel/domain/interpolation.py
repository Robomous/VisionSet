# usage: from visionset.kernel.domain import InterpolationProposal, interpolate_geometry
"""Geometry interpolated between two keyframes of one sequence, proposed and never stored.

**Deterministic and linear.** Between a keyframe at an earlier position and one
at a later position, every held occurrence strictly between them gets the
start's geometry moved a ``fraction`` of the way to the end's: each coordinate
is ``start + (end - start) * fraction``. Only an axis-aligned box into a box, and
keypoints into keypoints of the same count and visibility, are interpolated;
nothing else, a mask included, has a correspondence this rule could honour.

**Time, then position.** The fraction is read from the occurrences' recorded
timestamps when every occurrence of the span records one and they rise with
position, so a clip with variable frame timing is interpolated in time. Otherwise
it is read from the positions. Absent positions are gaps: they get no proposal
and only widen the distance between the ones that exist. Which reading was used
is recorded in the origin.

**A proposal carries its own proof**, as a model's does (``proposals.py``): its
id is derived from what it says and from :class:`InterpolationOrigin`, which
names both keyframes by occurrence, annotation and revision. The derived id
becomes the accepted annotation's id.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from enum import StrEnum
from itertools import pairwise
from typing import Final, cast
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.geometry import BboxGeometry, Geometry, KeypointsGeometry
from visionset.kernel.domain.keyframe import Keyframe
from visionset.kernel.domain.occurrence import FrameOccurrence
from visionset.kernel.domain.schema import AttributeValue, GeometryType
from visionset.kernel.domain.task import AssetProgress
from visionset.kernel.errors import KeyframesNotInterpolable

INTERPOLATION_NAMESPACE: Final = UUID("3d6a1f0e-8b27-5c49-a1e3-5f90c2b7d846")
"""The UUIDv5 namespace interpolated proposal ids are derived in. Changing it orphans every one."""

INTERPOLATION_ALGORITHM: Final = "linear_v1"
"""The interpolation rule a proposal was made by, recorded in its origin."""

INTERPOLABLE_GEOMETRIES: Final[frozenset[GeometryType]] = frozenset(
    {GeometryType.BBOX, GeometryType.KEYPOINTS}
)


class InterpolationTiming(StrEnum):
    """What a span's fractions were read from."""

    #: Seconds into the clip, as each occurrence recorded them.
    TIMESTAMP = "timestamp"
    #: Extraction-grid positions, when some occurrence of the span recorded no
    #: timestamp or the timestamps do not rise with position.
    POSITION = "position"


class InterpolationOrigin(BaseModel):
    """Everything an interpolation was made against. A change to any of it makes it stale."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: UUID
    source_id: UUID
    #: The schema version the job's batch was pinned to.
    schema_version: int = Field(ge=1)
    label_class: str
    start: Keyframe
    end: Keyframe
    timing: InterpolationTiming
    algorithm: str = INTERPOLATION_ALGORITHM


class InterpolationProposal(BaseModel):
    """The geometry proposed at one occurrence strictly between the two keyframes."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    #: The id the label is stored under when accepted.
    id: UUID
    occurrence_id: UUID
    position: int = Field(ge=0)
    asset_id: UUID
    #: The asset's stored content hash, so a proposal names the pixels it is for.
    content_hash: str
    #: How far from the start keyframe to the end one, strictly between 0 and 1.
    fraction: float = Field(gt=0.0, lt=1.0)
    #: In the asset's native pixel frame, like every stored geometry.
    geometry: Geometry
    #: The start keyframe's attributes, held unchanged until the end keyframe.
    attributes: dict[str, AttributeValue] = Field(default_factory=dict)


class SkippedOccurrence(BaseModel):
    """An occurrence between the keyframes that got no proposal, and its progress in the job."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    occurrence_id: UUID
    position: int = Field(ge=0)
    asset_id: UUID
    #: ``None`` when the job does not carry the asset.
    progress: AssetProgress | None = None


class InterpolationProposalSet(BaseModel):
    """What interpolating between two keyframes proposes, and the occurrences it passed over."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    origin: InterpolationOrigin
    proposals: tuple[InterpolationProposal, ...]
    skipped: tuple[SkippedOccurrence, ...] = ()


def require_interpolable(start: Geometry, end: Geometry) -> None:
    """Refuse two geometries that have no linear correspondence.

    Raises:
        KeyframesNotInterpolable: either is not a box or keypoints, they are of
            different types, or keypoints differ in count or visibility.
    """
    for one in (start, end):
        if one.type not in INTERPOLABLE_GEOMETRIES:
            raise KeyframesNotInterpolable(
                f"a {one.type.value} keyframe cannot be interpolated; only bbox and keypoints "
                "keyframes are, and a mask is never approximated"
            )
    if start.type is not end.type:
        raise KeyframesNotInterpolable(
            f"a {start.type.value} keyframe cannot be interpolated into a {end.type.value} one; "
            "both keyframes must carry the same geometry type"
        )
    if isinstance(start, KeypointsGeometry) and isinstance(end, KeypointsGeometry):
        if len(start.points) != len(end.points):
            raise KeyframesNotInterpolable(
                f"the keyframes carry {len(start.points)} and {len(end.points)} keypoints; "
                "keypoints are interpolated only between the same number of points"
            )
        if start.visibility != end.visibility:
            raise KeyframesNotInterpolable(
                "the keyframes' keypoints differ in visibility, so a point that appears or "
                "disappears between them would be invented; match the visibility first"
            )


def _toward(start: float, end: float, fraction: float) -> float:
    return start + (end - start) * fraction


def interpolate_geometry(start: Geometry, end: Geometry, fraction: float) -> Geometry:
    """``start`` moved ``fraction`` of the way to ``end``, coordinate by coordinate.

    Raises:
        KeyframesNotInterpolable: as :func:`require_interpolable`.
    """
    require_interpolable(start, end)
    if isinstance(start, KeypointsGeometry) and isinstance(end, KeypointsGeometry):
        return start.through(
            [
                (_toward(a[0], b[0], fraction), _toward(a[1], b[1], fraction))
                for a, b in zip(start.points, end.points, strict=True)
            ]
        )
    first, last = cast(BboxGeometry, start), cast(BboxGeometry, end)
    return BboxGeometry(
        x=_toward(first.x, last.x, fraction),
        y=_toward(first.y, last.y, fraction),
        width=_toward(first.width, last.width, fraction),
        height=_toward(first.height, last.height, fraction),
    )


def interpolation_timing(span: Sequence[FrameOccurrence]) -> InterpolationTiming:
    """What the fractions of ``span``, ascending by position, are read from."""
    stamps = [one.timestamp for one in span if one.timestamp is not None]
    if len(stamps) != len(span) or any(after <= before for before, after in pairwise(stamps)):
        return InterpolationTiming.POSITION
    return InterpolationTiming.TIMESTAMP


def _reading(occurrence: FrameOccurrence, timing: InterpolationTiming) -> float:
    if timing is InterpolationTiming.TIMESTAMP and occurrence.timestamp is not None:
        return occurrence.timestamp
    return float(occurrence.position)


def interpolation_fraction(
    start: FrameOccurrence,
    end: FrameOccurrence,
    at: FrameOccurrence,
    timing: InterpolationTiming,
) -> float:
    """How far ``at`` lies from ``start`` toward ``end``, read as ``timing`` says."""
    origin = _reading(start, timing)
    return (_reading(at, timing) - origin) / (_reading(end, timing) - origin)


def interpolation_proposal_id(
    origin: InterpolationOrigin,
    *,
    occurrence_id: UUID,
    position: int,
    asset_id: UUID,
    content_hash: str,
    fraction: float,
    geometry: Geometry,
    attributes: dict[str, AttributeValue],
) -> UUID:
    """The id an interpolated proposal with this content, made against this origin, has."""
    canonical = json.dumps(
        {
            "origin": origin.model_dump(mode="json"),
            "occurrence_id": str(occurrence_id),
            "position": position,
            "asset_id": str(asset_id),
            "content_hash": content_hash,
            "fraction": fraction,
            "geometry": geometry.model_dump(mode="json"),
            "attributes": attributes,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return uuid5(INTERPOLATION_NAMESPACE, canonical)


def interpolation_proposal_matches(
    origin: InterpolationOrigin, proposal: InterpolationProposal
) -> bool:
    """Whether ``proposal`` is, unchanged, one that was proposed against ``origin``."""
    return proposal.id == interpolation_proposal_id(
        origin,
        occurrence_id=proposal.occurrence_id,
        position=proposal.position,
        asset_id=proposal.asset_id,
        content_hash=proposal.content_hash,
        fraction=proposal.fraction,
        geometry=proposal.geometry,
        attributes=proposal.attributes,
    )
