# usage: from visionset.kernel.ports import TextRecognizer
"""Asking a model to read the text in an image: where each piece is, and what it says.

The fifth model port. A recognizer is asked nothing - its request's prompt is
``NoPrompt`` - and answers with regions that each carry a transcription, so it
shares no answer type with :class:`ModelProvider`, whose regions carry only a
label. ``text_detect`` is not this: it finds regions named by words and reads no
string.

The dual test of the other ports applies: the request is per batch, the answer
is an iterator, and the values are plain numbers and strings.
"""

from collections.abc import Iterator
from typing import Protocol, runtime_checkable

from visionset.kernel.domain import AssetRecognition, PredictionRequest


@runtime_checkable
class TextRecognizer(Protocol):
    """Something that can be asked to read the text in a batch of images."""

    def recognize(self, request: PredictionRequest) -> Iterator[AssetRecognition]:
        """Answer for each target in the request, in whatever order they finish.

        The request's prompt is ``NoPrompt``; any other prompt kind is refused
        with ``UnsupportedPrompt``. Every answer carries the ``model_ref`` that
        produced it.

        Raises:
            VisionSetError: the recognizer cannot serve this request. It **must**
                raise from this tree rather than letting an implementation
                library's own exception out.
        """
        ...
