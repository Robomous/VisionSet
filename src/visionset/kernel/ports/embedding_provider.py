# usage: from visionset.kernel.ports import EmbeddingProvider, TextEmbeddingProvider
"""Asking a model for the vector of an asset or of a region of one.

A port of its own, not a variant of ``predict``: what comes back is a vector, not
a label, and it is stored, never written to the dataset. The request names the
model and each asset once, with the regions wanted of it, so an adapter prepares
an asset a single time however many regions it is asked about.

The dual test of the other ports applies: the request is per batch, the answer is
an iterator, and the values are plain numbers.

:class:`TextEmbeddingProvider` is the text side of a paired image/text encoder, a port of
its own so that the image path stays as it is: one short query in, one vector out, in the
space of the image vectors its pair names. Nothing it reads is stored.
"""

from collections.abc import Iterator
from typing import Protocol, runtime_checkable

from visionset.kernel.domain import (
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingVector,
    TextEncoderPair,
)


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Something that can be asked for embeddings of assets and regions."""

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        """Answer for each key of ``request.expected_keys()``, in that order.

        Exactly one result per requested input, each carrying the key it answers.
        It never writes: storing the vectors is the service's. The service stores
        nothing until every answer is in and valid, so whatever the provider raises,
        a refusal or any other exception, leaves nothing written.

        Raises:
            VisionSetError: the provider cannot serve this request. It **must**
                raise from this tree rather than letting an implementation
                library's own exception out.
        """
        ...


@runtime_checkable
class TextEmbeddingProvider(Protocol):
    """The text side of a paired image/text encoder."""

    @property
    def pair(self) -> TextEncoderPair:
        """Its text identity, the image vectors it is comparable with, and its admission.

        Known without loading any weights.
        """
        ...

    def embed_text(self, text: str) -> EmbeddingVector:
        """The vector of ``text`` in the space of ``pair.image``.

        It never writes and never keeps the text.

        Raises:
            TextQueryInvalid: the text is not one the encoder reads, such as one longer
                than its token window; it is never truncated.
            VisionSetError: the provider cannot serve this request. It **must**
                raise from this tree rather than letting an implementation
                library's own exception out.
        """
        ...
