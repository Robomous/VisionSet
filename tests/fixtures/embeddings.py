"""A stand-in for the SigLIP 2 driver: a vector is a function of its key, every request recorded."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from hashlib import sha256
from typing import Any

from visionset.kernel.domain import (
    EmbeddingKey,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingVector,
)
from visionset.kernel.errors import InferenceConnectionNotSetUp

MODEL = EmbeddingModel(
    model_id="google/siglip2-base-patch16-224", revision="a" * 40, preprocessing_hash="p"
)


class FakeEmbedder:
    model = MODEL

    def __init__(self, *, missing_weights: bool = False) -> None:
        self.requests: list[EmbeddingRequest] = []
        self.missing_weights = missing_weights

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        self.requests.append(request)
        if self.missing_weights:
            raise InferenceConnectionNotSetUp("the weights are not in the Hugging Face cache")
        for key in request.expected_keys():
            digest = sha256(key.encode()).digest()
            yield EmbeddingResult(
                EmbeddingKey(key), EmbeddingVector.of(digest[i] / 255 for i in range(4))
            )


def session_of(fake: FakeEmbedder) -> Callable[..., AbstractContextManager[FakeEmbedder]]:
    @contextmanager
    def session(workspace: Any, **options: Any) -> Iterator[FakeEmbedder]:
        yield fake

    return session
