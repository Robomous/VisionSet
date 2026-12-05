"""The SigLIP 2 driver: what it declares, what it admits, and how it scores labels.

Nothing here downloads weights. The pure scoring runs on literals; the forward
pass runs a tiny randomly initialised ``SiglipModel`` with the real image
processor, and a tokenizer double that records what it was asked to read.
"""

from __future__ import annotations

import io
import math
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from tests.fixtures.local_inference import require_local_inference

from visionset.inference import manifests
from visionset.inference.registry import registered
from visionset.inference.siglip_provider import (
    CURATED,
    PROMPT_TEMPLATE,
    SIGLIP_FAMILY,
    TEXT_TOKENS,
    SiglipClassifier,
    SiglipProvider,
    distinct_labels,
    model_text,
    require_dual_encoder,
    require_gemma_tokenizer,
    siglip_score,
    tags,
)
from visionset.kernel.domain import (
    AdmissionState,
    ClassificationGeometry,
    ClassListPrompt,
    GeometryType,
    LabelPolicy,
    ModelCapability,
    NoPrompt,
    PointPrompt,
    PredictionRequest,
    PredictionTarget,
    Prompt,
    Task,
    TextPrompt,
)
from visionset.kernel.errors import (
    GeometryNotProduced,
    InferenceConnectionNotRunnable,
    UnsupportedPrompt,
    UnsupportedTask,
)

MODEL_ID = "google/siglip2-base-patch16-224"
REVISION = "75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2"
PINNED = {
    "config.json": (253, "fe8b5fe6d5734360678fd71c11c21e1ea3364bd8598d34295d9206335973ffd7"),
    "model.safetensors": (
        1500800904,
        "612923381c76ec5a9bed335d1c48827e3f2e506ac31b044b63b2031fadee6a0b",
    ),
    "preprocessor_config.json": (
        394,
        "9b36b57ebaf20f09bf4c22100ccc21877ea6bfe5aead0c00c59f8af8ccefacfc",
    ),
    "special_tokens_map.json": (
        636,
        "baec30ea10906f16adb8c18af7a34023002c1746542612b8b41c9f09e1351351",
    ),
    "tokenizer.json": (
        34363039,
        "cb9140fae3ac5122c972d37adf83e1248471a38147ad76f8215c8872c6fd8322",
    ),
    "tokenizer.model": (
        4241003,
        "61a7b147390c64585d6c3543dd6fc636906c9af3865a5548f27f31aee1d4c8e2",
    ),
    "tokenizer_config.json": (
        47164,
        "14afe629fe4959b9e0d51e1852b8d9f7ad074f90a1a7125a4fcdd17f06e78fc8",
    ),
}


def test_the_driver_is_registered_under_its_own_id() -> None:
    assert isinstance(registered().providers["siglip"], SiglipProvider)


def test_it_declares_one_offer_classify_from_words_in_tags() -> None:
    (offer,) = SiglipProvider.families[SIGLIP_FAMILY].offers
    assert (offer.task, offer.prompt, offer.produces) == (
        Task.CLASSIFY,
        ModelCapability.TEXT_DETECT,
        frozenset({GeometryType.CLASSIFICATION_TAG}),
    )


def test_it_curates_the_base_checkpoint_at_its_commit_and_admits_it() -> None:
    (entry,) = CURATED
    assert (entry.model_id, entry.model_revision, entry.family) == (
        MODEL_ID,
        REVISION,
        SIGLIP_FAMILY,
    )
    assert entry.admission.state is AdmissionState.ADMITTED, entry.admission.reason
    assert [item.license for item in entry.evidence.weights_license] == ["Apache-2.0"]


def test_the_manifest_pins_every_file_the_checkpoint_is_loaded_from() -> None:
    manifest = manifests.manifest_for(MODEL_ID, REVISION)
    assert manifest is not None
    assert manifest.adapter.name == SIGLIP_FAMILY
    assert [(offer.task, offer.prompt) for offer in manifest.offers] == [
        (Task.CLASSIFY, ModelCapability.TEXT_DETECT)
    ]
    assert {one.path: (one.size, one.sha256) for one in manifest.files} == PINNED


def test_another_revision_has_no_manifest() -> None:
    assert manifests.manifest_for(MODEL_ID, "1" * 40) is None


# --- scoring -------------------------------------------------------------------


def test_the_score_is_the_sigmoid_of_the_scaled_and_shifted_cosine() -> None:
    assert siglip_score(0.0, logit_scale=0.0, logit_bias=0.0) == 0.5
    assert siglip_score(0.1, logit_scale=math.log(100.0), logit_bias=-10.0) == pytest.approx(0.5)
    assert siglip_score(0.2, logit_scale=math.log(10.0), logit_bias=-1.0) == pytest.approx(
        1 / (1 + math.exp(-1.0))
    )
    assert siglip_score(-0.3, logit_scale=math.log(10.0), logit_bias=0.0) == pytest.approx(
        1 / (1 + math.exp(3.0))
    )


def test_the_score_saturates_without_overflowing() -> None:
    assert siglip_score(1.0, logit_scale=math.log(1e4), logit_bias=0.0) == 1.0
    assert siglip_score(-1.0, logit_scale=math.log(1e4), logit_bias=0.0) == 0.0


LABELS = ("cat", "dog", "bird")


def tagged(
    scores: list[float], *, policy: LabelPolicy, floor: float = 0.3
) -> list[tuple[str, float]]:
    found = tags(LABELS, scores, policy=policy, minimum_confidence=floor)
    assert all(isinstance(one.geometry, ClassificationGeometry) for one in found)
    return [(one.label, one.confidence) for one in found]


def test_multi_label_tags_every_label_at_or_above_the_floor_highest_first() -> None:
    assert tagged([0.3, 0.29999, 0.8], policy=LabelPolicy.MULTI_LABEL) == [
        ("bird", 0.8),
        ("cat", 0.3),
    ]


def test_single_label_tags_only_the_top_label() -> None:
    assert tagged([0.6, 0.9, 0.8], policy=LabelPolicy.SINGLE_LABEL) == [("dog", 0.9)]


def test_single_label_tags_nothing_when_the_top_label_is_below_the_floor() -> None:
    assert tagged([0.1, 0.2, 0.25], policy=LabelPolicy.SINGLE_LABEL) == []


def test_ties_go_to_the_label_asked_first() -> None:
    assert tagged([0.5, 0.7, 0.7], policy=LabelPolicy.SINGLE_LABEL) == [("dog", 0.7)]
    assert tagged([0.7, 0.5, 0.7], policy=LabelPolicy.MULTI_LABEL) == [
        ("cat", 0.7),
        ("bird", 0.7),
        ("dog", 0.5),
    ]


def test_a_score_that_is_not_finite_is_never_a_tag() -> None:
    assert tagged([math.nan, 0.4, math.inf], policy=LabelPolicy.SINGLE_LABEL) == [("dog", 0.4)]


def test_the_default_policy_is_multi_label() -> None:
    request = a_request(TextPrompt(phrases=("cat",)))
    assert request.label_policy is LabelPolicy.MULTI_LABEL


# --- the labels ----------------------------------------------------------------


def test_case_and_separator_variants_of_one_label_are_asked_once_under_the_first_spelling() -> None:
    assert distinct_labels(("Traffic_Light", "cat", "traffic light", "CAT", "  ", "dog")) == (
        "Traffic_Light",
        "cat",
        "dog",
    )


def test_the_model_reads_the_normalized_label_in_the_template_in_lower_case() -> None:
    assert PROMPT_TEMPLATE == "this is a photo of {label}."
    assert model_text("Traffic_Light") == "this is a photo of traffic light."


# --- refusals ------------------------------------------------------------------


class _Unloadable(SiglipClassifier):
    def _load(self) -> Any:
        raise AssertionError("a refusal must come before the model is loaded")


def a_request(prompt: Prompt, *, images: int = 1, **extra: Any) -> PredictionRequest:
    targets = []
    for shade in range(images):
        buffer = io.BytesIO()
        Image.new("RGB", (40, 24), (shade * 13 % 256, 255 - shade * 13 % 256, 90)).save(
            buffer, format="PNG"
        )
        targets.append(
            PredictionTarget(asset_id=uuid4(), content=buffer.getvalue(), media_type="image/png")
        )
    return PredictionRequest(targets=tuple(targets), prompt=prompt, **extra)


def a_classifier() -> SiglipClassifier:
    return _Unloadable(MODEL_ID, REVISION, device="cpu", precision="fp32")


@pytest.mark.parametrize(
    "prompt",
    [ClassListPrompt(classes=("cat",)), PointPrompt(positive=((1.0, 1.0),)), NoPrompt()],
    ids=["classes", "points", "none"],
)
def test_every_other_prompt_kind_is_refused_naming_text_prompts(prompt: Prompt) -> None:
    with pytest.raises(UnsupportedPrompt, match="text prompts"):
        list(a_classifier().predict(a_request(prompt)))


@pytest.mark.parametrize("task", [Task.DETECT, Task.SEGMENT])
def test_another_task_is_refused(task: Task) -> None:
    with pytest.raises(UnsupportedTask, match="classify only"):
        list(a_classifier().predict(a_request(TextPrompt(phrases=("cat",)), task=task)))


def test_a_selection_without_tags_is_refused() -> None:
    request = a_request(TextPrompt(phrases=("cat",)), geometries=frozenset({GeometryType.BBOX}))
    with pytest.raises(GeometryNotProduced):
        list(a_classifier().predict(request))


def test_a_prompt_of_blank_phrases_is_refused() -> None:
    with pytest.raises(UnsupportedPrompt, match="blank"):
        list(a_classifier().predict(a_request(TextPrompt(phrases=(" ", "_")))))


def test_the_load_gate_runs_the_dual_encoder_only() -> None:
    with pytest.raises(InferenceConnectionNotRunnable, match="SiglipForImageClassification"):
        require_dual_encoder(
            SimpleNamespace(architectures=["SiglipForImageClassification"]), model_ref="m@r"
        )
    require_dual_encoder(SimpleNamespace(architectures=["SiglipModel"]), model_ref="m@r")
    require_dual_encoder(SimpleNamespace(architectures=None), model_ref="m@r")


def test_the_load_gate_refuses_siglip_1s_tokenizer() -> None:
    class SiglipTokenizer:
        pass

    class GemmaTokenizer:
        pass

    with pytest.raises(InferenceConnectionNotRunnable, match="SiglipTokenizer"):
        require_gemma_tokenizer(SiglipTokenizer(), model_ref="m@r")
    require_gemma_tokenizer(GemmaTokenizer(), model_ref="m@r")


# --- the forward pass, with the runtime ----------------------------------------


class _Tokens(dict[str, Any]):
    def to(self, device: str) -> _Tokens:
        return _Tokens({key: value.to(device) for key, value in self.items()})


class GemmaTokenizer:
    """Reads each text as its own fixed ids, and records every call."""

    def __init__(self, torch: Any) -> None:
        self._torch = torch
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def __call__(self, texts: list[str], **options: Any) -> _Tokens:
        self.calls.append((list(texts), options))
        rows = []
        for text in texts:
            ids = [3 + (ord(char) % 90) for char in text][: TEXT_TOKENS - 1] + [1]
            rows.append(ids + [0] * (TEXT_TOKENS - len(ids)))
        return _Tokens(input_ids=self._torch.tensor(rows))


def a_loaded_classifier() -> tuple[SiglipClassifier, Any, GemmaTokenizer, Any]:
    require_local_inference()
    import torch
    import transformers

    torch.manual_seed(0)
    config = transformers.SiglipConfig(
        text_config={
            "vocab_size": 100,
            "hidden_size": 16,
            "intermediate_size": 32,
            "num_hidden_layers": 1,
            "num_attention_heads": 2,
            "max_position_embeddings": TEXT_TOKENS,
        },
        vision_config={
            "image_size": 32,
            "patch_size": 16,
            "hidden_size": 16,
            "intermediate_size": 32,
            "num_hidden_layers": 1,
            "num_attention_heads": 2,
        },
    )
    model = transformers.SiglipModel(config).eval()
    with torch.no_grad():
        model.logit_scale.fill_(math.log(10.0))
        model.logit_bias.fill_(-1.0)
    processor = transformers.SiglipImageProcessor(size={"height": 32, "width": 32})
    tokenizer = GemmaTokenizer(torch)
    classifier = SiglipClassifier(MODEL_ID, REVISION, device="cpu", precision="fp32")
    classifier._loaded = (tokenizer, processor, model, "cpu", False)
    return classifier, model, tokenizer, processor


def reference_scores(model: Any, tokenizer: Any, processor: Any, request: PredictionRequest) -> Any:
    """What ``SiglipModel``'s own forward pass says, for the texts the runner reads."""
    import torch

    assert isinstance(request.prompt, TextPrompt)
    texts = [model_text(label) for label in distinct_labels(request.prompt.phrases)]
    images = [Image.open(io.BytesIO(target.content)).convert("RGB") for target in request.targets]
    with torch.no_grad():
        out = model(
            input_ids=tokenizer(texts)["input_ids"],
            pixel_values=processor(images=images, return_tensors="pt")["pixel_values"],
        )
    return torch.sigmoid(out.logits_per_image)


def test_the_scores_are_siglip_models_own_for_every_image_and_label() -> None:
    classifier, model, tokenizer, processor = a_loaded_classifier()
    request = a_request(TextPrompt(phrases=("Cat", "dog", "bird")), images=3)

    answers = list(classifier.predict(request))

    expected = reference_scores(model, tokenizer, processor, request)
    assert [answer.asset_id for answer in answers] == [one.asset_id for one in request.targets]
    for answer, row in zip(answers, expected.tolist(), strict=True):
        assert answer.model_ref == f"{MODEL_ID}@{REVISION}"
        by_label = {region.label: region.confidence for region in answer.regions}
        assert by_label == pytest.approx(dict(zip(("Cat", "dog", "bird"), row, strict=True)))


def test_the_text_is_tokenized_lower_case_to_exactly_64_tokens_once_per_label_set() -> None:
    classifier, _, tokenizer, _ = a_loaded_classifier()
    request = a_request(TextPrompt(phrases=("Cat", "CAT", "Hot_Dog")), images=2)

    list(classifier.predict(request))
    list(classifier.predict(request))

    ((texts, options),) = tokenizer.calls
    assert texts == ["this is a photo of cat.", "this is a photo of hot dog."]
    assert options["padding"] == "max_length"
    assert options["max_length"] == TEXT_TOKENS
    assert options["truncation"] is True


def test_a_label_asked_twice_is_tagged_once_under_its_first_spelling() -> None:
    classifier, _, _, _ = a_loaded_classifier()

    (answer,) = list(classifier.predict(a_request(TextPrompt(phrases=("Cat", "cat", "CAT")))))

    assert [region.label for region in answer.regions] == ["Cat"]


def test_single_label_answers_the_top_scoring_label_of_the_real_forward_pass() -> None:
    classifier, model, tokenizer, processor = a_loaded_classifier()
    phrases = ("cat", "dog", "bird", "fish")
    request = a_request(
        TextPrompt(phrases=phrases), images=2, label_policy=LabelPolicy.SINGLE_LABEL
    )

    answers = list(classifier.predict(request))

    expected = reference_scores(model, tokenizer, processor, request).tolist()
    for answer, row in zip(answers, expected, strict=True):
        (region,) = answer.regions
        assert region.label == phrases[row.index(max(row))]


def test_the_floor_drops_labels_scoring_below_it() -> None:
    classifier, model, tokenizer, processor = a_loaded_classifier()
    phrases = ("cat", "dog", "bird", "fish")
    probe = a_request(TextPrompt(phrases=phrases))
    (row,) = reference_scores(model, tokenizer, processor, probe).tolist()
    floor = sorted(row)[2]

    (answer,) = list(classifier.predict(probe.model_copy(update={"minimum_confidence": floor})))

    assert {region.label for region in answer.regions} == {
        label for label, score in zip(phrases, row, strict=True) if score >= floor
    }
    assert len(answer.regions) == 2


def test_more_images_than_one_batch_are_each_answered_once_in_order() -> None:
    classifier, _, _, _ = a_loaded_classifier()
    request = a_request(TextPrompt(phrases=("cat",)), images=17)

    first = list(classifier.predict(request))
    again = list(classifier.predict(request))

    assert [one.asset_id for one in first] == [one.asset_id for one in request.targets]
    assert first == again


def test_one_classifier_asked_two_label_sets_scores_each_against_its_own_labels() -> None:
    classifier, model, tokenizer, processor = a_loaded_classifier()
    first = a_request(TextPrompt(phrases=("cat", "dog")), images=2)
    second = a_request(TextPrompt(phrases=("bird", "fish")), images=2)

    for request in (first, second, first):
        answers = list(classifier.predict(request))
        expected = reference_scores(model, tokenizer, processor, request)
        labels = distinct_labels(request.prompt.phrases)
        for answer, row in zip(answers, expected.tolist(), strict=True):
            by_label = {region.label: region.confidence for region in answer.regions}
            assert by_label == pytest.approx(dict(zip(labels, row, strict=True)))
