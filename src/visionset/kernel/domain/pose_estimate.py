# usage: from visionset.kernel.domain import AssetPoses, EstimatedPose
"""What a keypoint estimator answers for each box it was given, before a schema reads it.

A top-down pose model is asked about one person at a time: a box goes in, an
ordered set of joints comes out. The order is the model's own, named by the
estimator's ``joints``; nothing here maps it onto a schema's keypoint spec, which
is the pipeline's job, and nothing here reorders it.

**A score is not a visibility.** ``scores`` are the model's per-joint numbers as
it produced them. They are not probabilities and they are not COCO's three
visibility states: a joint the model scores low may be plainly visible and
merely hard to place. So the pipeline never turns one into the other.

Frozen dataclasses rather than pydantic models, for ``SegmentedMask``'s reason:
the range on a score is a documented contract, and the values never reach a
caller unchecked, because the pipeline builds a validated ``KeypointsGeometry``
from them.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class EstimatedPose:
    """One person's joints, in the asset's native pixels and the estimator's joint order.

    ``points[i]`` is joint ``i`` of the estimator's ``joints`` and ``scores[i]`` the
    model's own number for it; both have exactly one entry per joint.
    """

    points: tuple[tuple[float, float], ...]
    scores: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class AssetPoses:
    """Every pose an estimator answered on one image, one per box, in box order.

    ``model_ref`` is on the answer for ``AssetSegmentation``'s reason: these arrive
    one at a time, and an answer that could not say what produced it would be a
    provenance with a footnote.
    """

    asset_id: UUID
    model_ref: str
    poses: tuple[EstimatedPose, ...] = ()
