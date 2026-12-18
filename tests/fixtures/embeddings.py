"""Stand-ins for the SigLIP 2 driver: a vector is a function of its key or its text, every
request recorded."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from hashlib import sha256
from typing import Any

from visionset.kernel.domain import (
    AdmissionState,
    EmbeddingKey,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingVector,
    TextEncoderPair,
)
from visionset.kernel.errors import InferenceConnectionNotSetUp, TextQueryInvalid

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


TEXT_TOKENS = 64


class FakeTextEncoder:
    """The text side paired with :data:`MODEL`, or with ``image``; one word is one token."""

    def __init__(self, *, image: EmbeddingModel = MODEL, missing_weights: bool = False) -> None:
        self.pair = TextEncoderPair(
            text=image.model_copy(update={"preprocessing_hash": "text-p"}),
            image=image,
            admission=AdmissionState.ADMITTED,
        )
        self.missing_weights = missing_weights
        self.asked: list[str] = []

    def embed_text(self, text: str) -> EmbeddingVector:
        self.asked.append(text)
        if self.missing_weights:
            raise InferenceConnectionNotSetUp("the weights are not in the Hugging Face cache")
        if len(text.split()) + 1 > TEXT_TOKENS:
            raise TextQueryInvalid(f"a text query is at most {TEXT_TOKENS} tokens")
        digest = sha256(" ".join(text.split()).lower().encode()).digest()
        return EmbeddingVector.of(digest[i] / 255 for i in range(4))


def text_session_of(
    fake: FakeTextEncoder,
) -> Callable[..., AbstractContextManager[FakeTextEncoder]]:
    @contextmanager
    def session(**options: Any) -> Iterator[FakeTextEncoder]:
        yield fake

    return session
