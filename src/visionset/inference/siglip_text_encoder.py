# usage: from visionset.inference import SiglipTextEncoder, run_similarity_search, text_session
"""A ``TextEmbeddingProvider``: the text tower of the curated SigLIP 2 checkpoint, in this process.

**One pair, the curated one.** The text side is the text tower of the checkpoint whose image
tower embeds the stored vectors (:mod:`visionset.inference.siglip_embedder`): the same id, the
same pinned commit, admitted. Another id or revision, or a curated entry whose admission is not
``admitted``, is refused with ``TextEncoderUnsupported`` at construction, before any file is
read. :attr:`SiglipTextEncoder.pair` names the image vectors its text is comparable with, so a
search refuses to compare it with any other. Weights come from the local Hub cache only.

**What the model reads** (:data:`TEXT_PREPROCESSING_RULE`). The query is checked by the
kernel's :func:`~visionset.kernel.domain.checked_text`, trimmed, its whitespace runs collapsed
to one space, and lower-cased, because SigLIP 2 was trained on lower-cased text and its Gemma
tokenizer does not lower-case. **No prompt template** is applied: the classifier's
``this is a photo of {label}.`` frames a class name, and a retrieval query is already a
description. The tokenizer appends an end-of-sequence token and no beginning one; a query of
more than :data:`~visionset.inference.siglip_provider.TEXT_TOKENS` tokens is refused with
``TextQueryInvalid``, never truncated, and a shorter one is padded to that length as the model
was trained. The vector is ``get_text_features(...).pooler_output`` in float32, not normalised,
as the image side stores its own; cosine does not depend on the length.

**The text preprocessing hash** is the SHA-256 of the canonical JSON of the rule and the
SHA-256 of the checkpoint's ``tokenizer.json`` as the curated manifest pins it.

The text is held for one call and never stored or logged.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Final
from uuid import UUID

from visionset.inference import _memory, manifests
from visionset.inference._extra import imported
from visionset.inference.siglip_embedder import (
    DEFAULT_MODEL_ID,
    DEFAULT_REVISION,
    model_held,
    preprocessing_hash,
    shared_classifier,
)
from visionset.inference.siglip_provider import CURATED, TEXT_TOKENS, SiglipClassifier
from visionset.kernel.domain import (
    CPU,
    AdmissionState,
    EmbeddingModel,
    EmbeddingVector,
    SimilarityQuery,
    SimilarityResult,
    TextEncoderPair,
    TextSubject,
    checked_text,
)
from visionset.kernel.errors import (
    InferenceConnectionNotRunnable,
    InferenceConnectionNotSetUp,
    TextEncoderUnsupported,
    TextQueryInvalid,
)
from visionset.kernel.services import VectorIndexService, WorkspaceService

TOKENIZER_FILE: Final = "tokenizer.json"

TEXT_PREPROCESSING_RULE: Final = {
    "scheme": "visionset.siglip-text-query.v1",
    "normalise": "trimmed, whitespace runs collapsed to one space, lower-cased",
    "template": "none: the query is read as written",
    "tokenize": f"the checkpoint's tokenizer, end-of-sequence appended, padded to "
    f"{TEXT_TOKENS} tokens; more than {TEXT_TOKENS} refused, never truncated",
    "feature": "get_text_features pooler_output, float32, not normalised",
}
"""Every rule that decides what the text tower reads, beyond its tokenizer's own files."""


def text_preprocessing_hash(model_id: str, revision: str) -> str:
    """The text-side preprocessing identity of that pinned checkpoint, from its curated manifest.

    Raises:
        TextEncoderUnsupported: no curated manifest pins that checkpoint's tokenizer.
    """
    manifest = manifests.manifest_for(model_id, revision)
    pinned = None
    if manifest is not None:
        pinned = next((one.sha256 for one in manifest.files if one.path == TOKENIZER_FILE), None)
    if pinned is None:
        raise TextEncoderUnsupported(
            f"{model_id}@{revision} has no curated manifest pinning its {TOKENIZER_FILE}; "
            "only the curated SigLIP 2 checkpoint encodes text"
        )
    material = {"rule": TEXT_PREPROCESSING_RULE, "tokenizer_sha256": pinned}
    return hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def model_input(text: str) -> str:
    """What the tokenizer is given for a checked query."""
    return " ".join(text.split()).lower()


def _admitted_pair(model_id: str, revision: str) -> TextEncoderPair:
    entry = next(
        (one for one in CURATED if one.model_id == model_id and one.model_revision == revision),
        None,
    )
    if entry is None:
        raise TextEncoderUnsupported(
            f"{model_id}@{revision} is not a curated image/text pair; text is encoded with "
            f"{DEFAULT_MODEL_ID}@{DEFAULT_REVISION} only"
        )
    if entry.admission.state is not AdmissionState.ADMITTED:
        raise TextEncoderUnsupported(
            f"{model_id}@{revision} is not admitted ({entry.admission.state.value}): "
            f"{entry.admission.reason}"
        )
    return TextEncoderPair(
        text=EmbeddingModel(
            model_id=model_id,
            revision=revision,
            preprocessing_hash=text_preprocessing_hash(model_id, revision),
        ),
        image=EmbeddingModel(
            model_id=model_id,
            revision=revision,
            preprocessing_hash=preprocessing_hash(model_id, revision),
        ),
        admission=entry.admission.state,
    )


class SiglipTextEncoder:
    """Encodes a text query with the curated SigLIP 2 checkpoint's text tower, here.

    Not thread safe, for the reason :class:`SiglipClassifier` gives: use it through
    :func:`text_session`, which holds the shared model while it encodes.
    """

    def __init__(
        self,
        *,
        model_id: str = DEFAULT_MODEL_ID,
        revision: str = DEFAULT_REVISION,
        device: str = CPU,
        classifier: SiglipClassifier | None = None,
    ) -> None:
        self._pair = _admitted_pair(model_id, revision)
        if classifier is not None and classifier.model_ref != f"{model_id}@{revision}":
            raise TextEncoderUnsupported(
                f"the classifier given loads {classifier.model_ref}, not {model_id}@{revision}; "
                "a text encoder runs the checkpoint it declares"
            )
        self._classifier = classifier or SiglipClassifier(
            model_id, revision, device=device, precision=None
        )

    @property
    def pair(self) -> TextEncoderPair:
        return self._pair

    def embed_text(self, text: str) -> EmbeddingVector:
        """The query's vector in the space of the pair's stored image vectors.

        Raises:
            TextQueryInvalid: what :func:`checked_text` refuses, or more than
                :data:`TEXT_TOKENS` tokens.
            InferenceConnectionNotSetUp: the checkpoint's files are not in the Hub cache.
            InferenceConnectionNotRunnable: the checkpoint is not a SigLIP 2 dual encoder,
                or the classifier given runs in half precision.
            LocalInferenceUnavailable: the optional runtime is not installed.
        """
        prepared = model_input(checked_text(text))
        tokenizer, model, device = self._loaded()
        counted = len(tokenizer([prepared], truncation=False)["input_ids"][0])
        if counted > TEXT_TOKENS:
            raise TextQueryInvalid(
                f"a text query is at most {TEXT_TOKENS} tokens of the encoder's tokenizer, "
                f"end-of-sequence included; this one is {counted}, and it is never truncated"
            )
        torch = imported("torch")
        with _memory.translated(torch, device=device, model_ref=self._classifier.model_ref):
            tokens = tokenizer(
                [prepared],
                padding="max_length",
                max_length=TEXT_TOKENS,
                truncation=False,
                return_tensors="pt",
            ).to(device)
            with torch.inference_mode():
                features = model.get_text_features(**tokens).pooler_output.float()
            (row,) = features.cpu().tolist()
        return EmbeddingVector.of(row)

    def _loaded(self) -> tuple[Any, Any, str]:
        try:
            tokenizer, _, model, device, half = self._classifier.loaded()
        except InferenceConnectionNotSetUp as exc:
            raise InferenceConnectionNotSetUp(
                f"{self._classifier.model_ref} is not in the Hugging Face cache, and text "
                "search never downloads it; create a SigLIP inference connection for it, then "
                "run `visionset inference download <connection>`"
            ) from exc
        if half:
            raise InferenceConnectionNotRunnable(
                "the classifier given runs in half precision; text is encoded in float32"
            )
        return tokenizer, model, device


class HeldTextEncoder:
    """A text encoder that holds the shared model only while it encodes.

    The model is held one run at a time, image or text, so the rest of a search, reading
    stored vectors and refusing a bad cursor or an unknown project, never waits on it.
    """

    def __init__(self, encoder: SiglipTextEncoder) -> None:
        self._encoder = encoder

    @property
    def pair(self) -> TextEncoderPair:
        return self._encoder.pair

    def embed_text(self, text: str) -> EmbeddingVector:
        """What :meth:`SiglipTextEncoder.embed_text` answers, with the shared model held."""
        with model_held():
            return self._encoder.embed_text(text)


@contextmanager
def text_session(*, device: str = CPU) -> Iterator[HeldTextEncoder]:
    """The curated text encoder over this process's one shared model, held while it encodes."""
    yield HeldTextEncoder(SiglipTextEncoder(device=device, classifier=shared_classifier(device)))


def run_similarity_search(
    workspace: WorkspaceService,
    project_id: UUID,
    query: SimilarityQuery,
    model: EmbeddingModel,
    *,
    device: str = CPU,
) -> SimilarityResult:
    """:meth:`VectorIndexService.search`, with the curated text encoder for a text subject.

    A search by an asset or a region runs no model and holds nothing; a text search holds the
    shared model only while the text is encoded, after every other check has passed.

    Raises:
        VisionSetError: what :meth:`VectorIndexService.search` raises.
    """
    service = VectorIndexService(workspace)
    if not isinstance(query.subject, TextSubject):
        return service.search(project_id, query, model)
    with text_session(device=device) as encoder:
        return service.search(project_id, query, model, encoder=encoder)
