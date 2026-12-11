# usage: from visionset.kernel.ports import DepthEstimator
"""Asking a model how far away every pixel of an image is, in metres.

The fourth model port. A depth model is asked nothing - its request's prompt is
``NoPrompt`` - and answers with a raster rather than regions, so it shares no
answer type with the other three. What comes back is metres on each target's
own pixel grid: an adapter whose network answers at another resolution resamples
inside itself, and its adapter version names that conversion. Anything not on
the asset's grid is refused when it is attached, never resampled there.

The dual test of the other ports applies: the request is per batch, the answer
is an iterator, and the values are plain numbers.
"""

from collections.abc import Iterator
from typing import Protocol, runtime_checkable

from visionset.kernel.domain import AssetDepthEstimate, PredictionRequest


@runtime_checkable
class DepthEstimator(Protocol):
    """Something that can be asked for the metric z-depth of every pixel of an image."""

    def estimate_depth(self, request: PredictionRequest) -> Iterator[AssetDepthEstimate]:
        """Answer for each target in the request, in the order asked.

        Exactly one answer per target. The request's prompt is ``NoPrompt``; any
        other prompt kind is refused with ``UnsupportedPrompt``.

        Raises:
            VisionSetError: the estimator cannot serve this request. It **must**
                raise from this tree rather than letting an implementation
                library's own exception out.
        """
        ...
