"""The SigLIP 2 text side: which pair it is, what its tower is asked to read, what it refuses.

Nothing here downloads weights or needs the local runtime. The tokenizer, the model and torch are
doubles at the classifier's loaded seam, so what is under test is this module's own reading of a
query; one test, gated on the runtime, runs a tiny randomly initialised ``SiglipModel`` to hold
that reading to the shape the real library answers in.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from tests.fixtures.local_inference import require_local_inference
from tests.inference.test_siglip_provider import MODEL_ID, REVISION, a_loaded_classifier

from visionset.inference import siglip_text_encoder
from visionset.inference.siglip_embedder import SiglipEmbedder, embedding_session
from visionset.inference.siglip_provider import TEXT_TOKENS, SiglipClassifier
from visionset.inference.siglip_text_encoder import (
    SiglipTextEncoder,
    run_similarity_search,
    text_preprocessing_hash,
    text_session,
)
from visionset.kernel.domain import (
    AdmissionState,
    AdmissionVerdict,
    EmbeddingModel,
    SimilarityQuery,
)
from visionset.kernel.errors import (
    AnalyticsTokenInvalid,
    InferenceConnectionNotRunnable,
    InferenceConnectionNotSetUp,
    ProjectNotFound,
    TextEncoderUnsupported,
    TextQueryInvalid,
)
from visionset.kernel.ports import TextEmbeddingProvider
from visionset.kernel.services import ProjectService, WorkspaceService


class _Tokens(dict[str, Any]):
    def to(self, device: str) -> _Tokens:
        return _Tokens({key: value.to(device) for key, value in self.items()})


class Rows:
    """A tensor double: the rows it holds, wherever it is moved and whatever it is cast to."""

    def __init__(self, rows: list[list[Any]]) -> None:
        self.rows = rows

    def to(self, device: str) -> Rows:
        return self

    def float(self) -> Rows:
        return self

    def cpu(self) -> Rows:
        return self

    def tolist(self) -> list[list[Any]]:
        return self.rows


class NoGrad:
    """The torch the encoder reaches for: a tensor constructor and an inference mode."""

    tensor = Rows

    @staticmethod
    @contextmanager
    def inference_mode() -> Iterator[None]:
        yield


class WordTokenizer:
    """One id per word and an end-of-sequence id, every call recorded."""

    def __init__(self, torch: Any = NoGrad) -> None:
        self._torch = torch
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def __call__(self, texts: list[str], **options: Any) -> Any:
        self.calls.append((list(texts), options))
        rows = [[3 + sum(map(ord, word)) % 90 for word in text.split()] + [1] for text in texts]
        if options.get("return_tensors") is None:
            return {"input_ids": rows}
        assert options["truncation"] is False
        width = options["max_length"]
        padded = [row + [0] * (width - len(row)) for row in rows]
        return _Tokens(input_ids=self._torch.tensor(padded))


class PooledModel:
    """A text tower double whose pooled feature is a function of the ids it was given."""

    def __init__(self) -> None:
        self.read: list[list[int]] = []

    def get_text_features(self, *, input_ids: Rows) -> Any:
        (row,) = input_ids.rows
        self.read.append(row)
        return SimpleNamespace(
            pooler_output=Rows([[float(sum(row)), -float(len(row)), float(row[0]) / 8]])
        )


def an_encoder(
    monkeypatch: pytest.MonkeyPatch, *, half: bool = False
) -> tuple[SiglipTextEncoder, PooledModel, WordTokenizer]:
    monkeypatch.setattr(siglip_text_encoder, "imported", lambda name: {"torch": NoGrad}[name])
    tokenizer, model = WordTokenizer(), PooledModel()
    classifier = SiglipClassifier(MODEL_ID, REVISION, device="cpu", precision=None)
    classifier._loaded = (tokenizer, None, model, "cpu", half)
    return SiglipTextEncoder(classifier=classifier), model, tokenizer


def words(count: int) -> str:
    return " ".join(["cat"] * count)


# --- identity ---------------------------------------------------------------------------


def test_the_port_is_implemented_and_its_image_side_is_the_embedders_own_model() -> None:
    encoder = SiglipTextEncoder()

    assert isinstance(encoder, TextEmbeddingProvider)
    assert encoder.pair.image == SiglipEmbedder(lambda _: b"").model
    assert encoder.pair.text == EmbeddingModel(
        model_id=MODEL_ID,
        revision=REVISION,
        preprocessing_hash=text_preprocessing_hash(MODEL_ID, REVISION),
    )
    assert encoder.pair.text.preprocessing_hash != encoder.pair.image.preprocessing_hash
    assert encoder.pair.admission is AdmissionState.ADMITTED


def test_the_text_hash_is_deterministic_and_pins_every_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = text_preprocessing_hash(MODEL_ID, REVISION)
    assert first == text_preprocessing_hash(MODEL_ID, REVISION)
    assert len(first) == 64
    monkeypatch.setattr(
        siglip_text_encoder,
        "TEXT_PREPROCESSING_RULE",
        {**siglip_text_encoder.TEXT_PREPROCESSING_RULE, "template": "a photo of {}"},
    )
    assert text_preprocessing_hash(MODEL_ID, REVISION) != first


def test_the_text_hash_follows_the_checkpoints_pinned_tokenizer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = text_preprocessing_hash(MODEL_ID, REVISION)
    real = siglip_text_encoder.manifests.manifest_for(MODEL_ID, REVISION)
    assert real is not None
    changed = SimpleNamespace(
        files=[
            SimpleNamespace(
                path=one.path, sha256="0" * 64 if one.path == "tokenizer.json" else one.sha256
            )
            for one in real.files
        ]
    )
    monkeypatch.setattr(siglip_text_encoder.manifests, "manifest_for", lambda *_: changed)
    assert text_preprocessing_hash(MODEL_ID, REVISION) != first
    unpinned = SimpleNamespace(files=[one for one in changed.files if one.path != "tokenizer.json"])
    monkeypatch.setattr(siglip_text_encoder.manifests, "manifest_for", lambda *_: unpinned)
    with pytest.raises(TextEncoderUnsupported, match="tokenizer.json"):
        text_preprocessing_hash(MODEL_ID, REVISION)


def test_another_checkpoint_is_refused_before_anything_is_read() -> None:
    with pytest.raises(TextEncoderUnsupported, match="not a curated image/text pair"):
        SiglipTextEncoder(model_id="google/siglip2-large-patch16-256")
    with pytest.raises(TextEncoderUnsupported, match="not a curated image/text pair"):
        SiglipTextEncoder(revision="1" * 40)


@pytest.mark.parametrize(
    "state", [AdmissionState.DENIED, AdmissionState.PENDING, AdmissionState.UNREVIEWED]
)
def test_an_unadmitted_curated_checkpoint_is_refused(
    monkeypatch: pytest.MonkeyPatch, state: AdmissionState
) -> None:
    unadmitted = SimpleNamespace(
        model_id=MODEL_ID,
        model_revision=REVISION,
        admission=AdmissionVerdict(state=state, reason="licence withdrawn"),
    )
    monkeypatch.setattr(siglip_text_encoder, "CURATED", (unadmitted,))
    with pytest.raises(TextEncoderUnsupported, match="licence withdrawn"):
        SiglipTextEncoder()


def test_a_classifier_for_another_checkpoint_is_refused_at_construction() -> None:
    classifier = SiglipClassifier("acme/other", "2" * 40, device="cpu", precision=None)
    with pytest.raises(TextEncoderUnsupported, match="acme/other"):
        SiglipTextEncoder(classifier=classifier)


# --- what the text tower reads ----------------------------------------------------------


def test_the_query_is_read_lower_cased_with_no_template_and_its_pooled_feature_kept_raw(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    encoder, model, tokenizer = an_encoder(monkeypatch)

    vector = encoder.embed_text("  A Red   Circle  on   GRASS ")

    counted, encoded = tokenizer.calls
    assert counted == (["a red circle on grass"], {"truncation": False})
    assert encoded == (
        ["a red circle on grass"],
        {
            "padding": "max_length",
            "max_length": TEXT_TOKENS,
            "truncation": False,
            "return_tensors": "pt",
        },
    )
    (read,) = model.read
    ids = tokenizer(["a red circle on grass"], truncation=False)["input_ids"][0]
    assert read == ids + [0] * (TEXT_TOKENS - len(ids))
    assert list(vector.values) == [float(sum(read)), -float(TEXT_TOKENS), float(read[0]) / 8]


def test_a_query_of_exactly_the_window_is_read_and_one_token_more_is_refused_untruncated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    encoder, model, tokenizer = an_encoder(monkeypatch)

    encoder.embed_text(words(TEXT_TOKENS - 1))
    assert len(model.read) == 1
    tokenizer.calls.clear()
    with pytest.raises(TextQueryInvalid, match=f"this one is {TEXT_TOKENS + 1}"):
        encoder.embed_text(words(TEXT_TOKENS))
    assert len(tokenizer.calls) == 1
    assert len(model.read) == 1


def test_the_real_text_tower_answers_in_the_shape_the_encoder_reads() -> None:
    require_local_inference()
    import torch

    classifier, model, _, processor = a_loaded_classifier()
    tokenizer = WordTokenizer(torch)
    classifier._loaded = (tokenizer, processor, model, "cpu", False)
    encoder = SiglipTextEncoder(classifier=classifier)

    vector = encoder.embed_text("A red circle")

    ids = tokenizer(["a red circle"], truncation=False)["input_ids"][0]
    padded = torch.tensor([ids + [0] * (TEXT_TOKENS - len(ids))])
    with torch.inference_mode():
        expected = model.get_text_features(input_ids=padded).pooler_output[0].tolist()
    assert list(vector.values) == pytest.approx(expected, abs=1e-6)


def test_an_unsupported_text_is_refused_before_the_model_is_loaded() -> None:
    for text in [
        "",
        "   ",
        "a\x00b",
        "line\nbreak",
        "x" * 301,
    ]:
        classifier = SiglipClassifier(MODEL_ID, REVISION, device="cpu", precision=None)

        def never() -> Any:
            raise AssertionError("the model was loaded")

        classifier.loaded = never  # type: ignore[method-assign]
        with pytest.raises(TextQueryInvalid):
            SiglipTextEncoder(classifier=classifier).embed_text(text)


def test_weights_missing_from_the_cache_are_a_refusal() -> None:
    classifier = SiglipClassifier(MODEL_ID, REVISION, device="cpu", precision=None)

    def missing() -> Any:
        raise InferenceConnectionNotSetUp("not cached")

    classifier.loaded = missing  # type: ignore[method-assign]
    with pytest.raises(InferenceConnectionNotSetUp, match="never downloads"):
        SiglipTextEncoder(classifier=classifier).embed_text("a cat")


def test_a_classifier_loaded_in_half_precision_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    encoder, model, _ = an_encoder(monkeypatch, half=True)
    with pytest.raises(InferenceConnectionNotRunnable, match="half precision"):
        encoder.embed_text("a cat")
    assert model.read == []


# --- sessions ---------------------------------------------------------------------------


def test_a_text_session_encodes_on_the_shared_model(monkeypatch: pytest.MonkeyPatch) -> None:
    from visionset.inference import siglip_embedder

    encoder, model, _ = an_encoder(monkeypatch)
    monkeypatch.setitem(
        siglip_embedder._CLASSIFIERS, (MODEL_ID, REVISION, "cpu"), encoder._classifier
    )
    with text_session() as held:
        assert isinstance(held, TextEmbeddingProvider)
        assert held.pair == encoder.pair
        assert held.embed_text("a cat") == encoder.embed_text("a cat")
    assert len(model.read) == 2


def test_text_encoding_and_embedding_sessions_never_overlap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from visionset.inference import siglip_embedder

    unloaded = SiglipClassifier(MODEL_ID, REVISION, device="cpu", precision=None)
    monkeypatch.setitem(siglip_embedder._CLASSIFIERS, (MODEL_ID, REVISION, "cpu"), unloaded)
    active = peak = 0
    guard = threading.Lock()

    def busy() -> None:
        nonlocal active, peak
        with guard:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with guard:
            active -= 1

    def encoding(self: Any, text: str) -> Any:
        busy()

    monkeypatch.setattr(SiglipTextEncoder, "embed_text", encoding)
    with WorkspaceService.init(tmp_path / "ws") as workspace:

        def embedding() -> None:
            with embedding_session(workspace):
                busy()

        def text() -> None:
            with text_session() as encoder:
                encoder.embed_text("a cat")

        threads = [threading.Thread(target=text if at % 2 else embedding) for at in range(6)]
        for one in threads:
            one.start()
        for one in threads:
            one.join()

    assert peak == 1


def test_a_text_search_waits_on_the_shared_model_only_to_encode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from visionset.inference import siglip_embedder

    def encoded(self: Any, text: str) -> Any:
        raise TextQueryInvalid("encoded")

    monkeypatch.setattr(SiglipTextEncoder, "embed_text", encoded)

    model = SiglipEmbedder(lambda _: b"").model
    answers: dict[str, BaseException] = {}
    with WorkspaceService.init(tmp_path / "ws") as workspace:
        project = ProjectService(workspace).create("held")

        def search(name: str, project_id: Any, **fields: Any) -> None:
            query = SimilarityQuery.checked(text="a cat", **fields)
            try:
                run_similarity_search(workspace, project_id, query, model)
            except BaseException as exc:
                answers[name] = exc

        with siglip_embedder.model_held():
            threads = [
                threading.Thread(
                    target=search, args=("cursor", project.id), kwargs={"cursor": "x"}
                ),
                threading.Thread(target=search, args=("project", uuid4())),
            ]
            for one in threads:
                one.start()
            for one in threads:
                one.join(timeout=10)
            assert not any(one.is_alive() for one in threads)
            encoding = threading.Thread(target=search, args=("encode", project.id))
            encoding.start()
            encoding.join(timeout=0.5)
            assert encoding.is_alive()
        encoding.join(timeout=30)

    assert isinstance(answers["cursor"], AnalyticsTokenInvalid)
    assert isinstance(answers["project"], ProjectNotFound)
    assert isinstance(answers["encode"], TextQueryInvalid)


def test_only_a_text_search_holds_the_text_encoder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []

    def session(**options: Any) -> Any:
        opened.append("text")
        raise TextEncoderUnsupported("held")

    monkeypatch.setattr(siglip_text_encoder, "text_session", session)
    model = SiglipEmbedder(lambda _: b"").model
    with WorkspaceService.init(tmp_path / "ws") as workspace:
        with pytest.raises(ProjectNotFound):
            run_similarity_search(
                workspace, uuid4(), SimilarityQuery.checked(asset_id=uuid4()), model
            )
        assert opened == []
        with pytest.raises(TextEncoderUnsupported, match="held"):
            run_similarity_search(workspace, uuid4(), SimilarityQuery.checked(text="a cat"), model)
    assert opened == ["text"]
