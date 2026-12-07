# usage: from visionset.kernel.ports import KeypointEstimator
"""Asking a model where one person's joints are, given a box around them.

The third model port, beside ``ModelProvider`` and ``PointSegmenter``, and for the
same reason as the second: a top-down pose model is asked a different question.
It does not find people, it is told where they are, so it answers a
``BoxPrompt`` with exactly one pose per box, in box order. The position of an
answer is what says which box it belongs to.

**The joints are declared, not discovered.** ``joints`` names what each answer's
points are, in order, and is known without loading anything, so a caller can
refuse a schema whose keypoint spec names other joints before any model runs.

The port stops at the joints and the model's own per-joint scores. Which class
a pose is written as, whether its spec matches, and what a score means for a
reviewer are decided above this line, once, for every estimator.

The dual test of the other two ports applies: the request is per batch, the
answer is an iterator, and the values are plain numbers, so a runner in this
process and a service across a network implement the same shape.
"""

from collections.abc import Iterator
from typing import Protocol, runtime_checkable

from visionset.kernel.domain import AssetPoses, PredictionRequest


@runtime_checkable
class KeypointEstimator(Protocol):
    """Something that can be asked where the joints of each boxed person are."""

    #: The joints every pose names, in the order its points are answered.
    joints: tuple[str, ...]

    def estimate(self, request: PredictionRequest) -> Iterator[AssetPoses]:
        """Answer for each target in the request, one pose per box in box order.

        Exactly one answer per target. The request's prompt is a ``BoxPrompt``;
        any other prompt kind is refused with ``UnsupportedPrompt``.

        Raises:
            VisionSetError: the estimator cannot serve this request. It **must**
                raise from this tree rather than letting an implementation
                library's own exception out.
        """
        ...
