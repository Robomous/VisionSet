"""The OWLv2 and OWL-ViT driver: what it declares, what it admits, and how it reads a forward pass.

Nothing here downloads weights. The coordinate restoration and the query rules run
on literals; the forward-pass cases drive the real OWL image processors with a
model double whose logits and boxes are written by hand.
"""

from __future__ import annotations

import io
import math
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from tests.fixtures.local_inference import require_local_inference

from visionset.inference import manifests
from visionset.inference.checkpoints import publishes_safetensors, require_safetensors
from visionset.inference.owl_provider import (
    CURATED,
    OWL_FAMILIES,
    OWLV2_FAMILY,
    OWLVIT_FAMILY,
    QUERY_TOKENS,
    OwlDetector,
    OwlProvider,
    owl_regions,
    queries_of,
    require_detection_head,
    require_short_queries,
)
from visionset.inference.registry import registered
from visionset.inference.rfdetr_provider import RF_DETR_FAMILIES, RF_DETR_SEG_FAMILY
from visionset.inference.siglip_provider import SIGLIP_FAMILIES
from visionset.inference.transformers_provider import DINO_FAMILIES
from visionset.kernel.domain import (
    AdmissionState,
    BboxGeometry,
    ClassListPrompt,
    GeometryType,
    ModelCapability,
    NoPrompt,
    PointPrompt,
    PredictionRequest,
    PredictionTarget,
    Prompt,
    ServedCapability,
    Task,
    TextPrompt,
)
from visionset.kernel.errors import (
    GeometryNotProduced,
    InferenceConnectionNotRunnable,
    InferenceSecurityRestricted,
    UnsupportedPrompt,
    UnsupportedTask,
)

PINNED = {
    "google/owlv2-base-patch16-ensemble": (
        "cfd3195ba4ea9592eec887ded089f4c08eff231d",
        OWLV2_FAMILY,
        619918824,
        "e1e130b9e404cf91a75ad45644c1da9d7fa5284085eecc864266a6923efb99e7",
    ),
    "google/owlvit-base-patch32": (
        "cbc355fb364588351c5d51c7f74465e8e7ec6f72",
        OWLVIT_FAMILY,
        612983940,
        "4dbe0399f0b7d7c8dddf1535a98769cc30743bebc877aea681998c8d984ce52b",
    ),
}

OWLVIT_LARGE = "google/owlvit-large-patch14"
OWLVIT_LARGE_REVISION = "faf39bb4c1f3ff75544daacd5fd327e9101ecff7"
OWLVIT_LARGE_LISTING = (
    ".gitattributes",
    "README.md",
    "config.json",
    "merges.txt",
    "preprocessor_config.json",
    "pytorch_model.bin",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "vocab.json",
)
"""The Hub tree of ``google/owlvit-large-patch14`` at its pinned commit, read on 2026-12-05."""

DETECT_WORDS_IN_BOXES = ServedCapability(
    task=Task.DETECT, prompt=ModelCapability.TEXT_DETECT, produces=frozenset({GeometryType.BBOX})
)


# --- declaration and admission ---------------------------------------------------


def test_the_driver_is_registered_under_its_own_id() -> None:
    assert isinstance(registered().providers["owl"], OwlProvider)


@pytest.mark.parametrize("family", [OWLV2_FAMILY, OWLVIT_FAMILY])
def test_each_family_declares_one_offer_detect_from_words_in_boxes(family: str) -> None:
    assert OwlProvider.families[family].offers == (DETECT_WORDS_IN_BOXES,)


def test_it_serves_exactly_the_two_owl_families() -> None:
    assert set(OWL_FAMILIES) == {OWLV2_FAMILY, OWLVIT_FAMILY}


def test_the_other_drivers_offers_are_unchanged() -> None:
    assert set(DINO_FAMILIES) == {"grounding-dino", "mm-grounding-dino"}
    assert all(one.offers == (DETECT_WORDS_IN_BOXES,) for one in DINO_FAMILIES.values())
    assert RF_DETR_FAMILIES["rf_detr"].offers == (
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.CLASS_LIST,
            produces=frozenset({GeometryType.BBOX}),
        ),
    )
    assert RF_DETR_FAMILIES[RF_DETR_SEG_FAMILY].offers == (
        ServedCapability(
            task=Task.SEGMENT,
            prompt=ModelCapability.CLASS_LIST,
            produces=frozenset({GeometryType.MASK}),
        ),
    )
    assert SIGLIP_FAMILIES["siglip"].offers == (
        ServedCapability(
            task=Task.CLASSIFY,
            prompt=ModelCapability.TEXT_DETECT,
            produces=frozenset({GeometryType.CLASSIFICATION_TAG}),
        ),
    )


def test_it_curates_exactly_the_two_admitted_checkpoints_at_their_commits() -> None:
    assert {entry.model_id: (entry.model_revision, entry.family) for entry in CURATED} == {
        model_id: pinned[:2] for model_id, pinned in PINNED.items()
    }
    for entry in CURATED:
        assert entry.admission.state is AdmissionState.ADMITTED, entry.admission.reason


@pytest.mark.parametrize("model_id", sorted(PINNED))
def test_its_own_evidence_was_read_at_the_pinned_commit_on_the_day(model_id: str) -> None:
    (entry,) = [one for one in CURATED if one.model_id == model_id]
    assert entry.evidence is not None
    own = (
        *entry.evidence.weights_license,
        *entry.evidence.base_model,
        *entry.evidence.training_data,
        *entry.evidence.provenance,
        *entry.evidence.integrity,
    )
    assert own
    assert {one.verified_on for one in own} == {date(2026, 12, 5)}
    (weights,) = entry.evidence.weights_license
    assert (weights.revision, weights.license) == (entry.model_revision, "Apache-2.0")
    assert entry.model_revision in weights.source


@pytest.mark.parametrize("model_id", sorted(PINNED))
def test_each_manifest_pins_the_published_safetensors_weights(model_id: str) -> None:
    revision, family, size, digest = PINNED[model_id]
    manifest = manifests.manifest_for(model_id, revision)
    assert manifest is not None
    assert manifest.adapter.name == family
    assert [(offer.task, offer.prompt) for offer in manifest.offers] == [
        (Task.DETECT, ModelCapability.TEXT_DETECT)
    ]
    files = {one.path: one for one in manifest.files}
    assert {"config.json", "preprocessor_config.json", "vocab.json", "merges.txt"} <= set(files)
    assert not any(path.endswith(".bin") for path in files)
    assert (files["model.safetensors"].size, files["model.safetensors"].sha256) == (size, digest)


def test_no_other_owl_checkpoint_has_a_manifest() -> None:
    declared = {model_id for model_id, _ in manifests._declared()}
    assert {model_id for model_id in declared if "owl" in model_id} == set(PINNED)


def test_owlvit_large_is_refused_by_the_safetensors_policy_and_not_curated() -> None:
    """Apache-2.0, but only ``pytorch_model.bin``: torch.load is never reached for it."""
    assert not publishes_safetensors(OWLVIT_LARGE_LISTING)
    with pytest.raises(InferenceSecurityRestricted, match="safetensors"):
        require_safetensors(OWLVIT_LARGE_LISTING, OWLVIT_LARGE, OWLVIT_LARGE_REVISION)
    assert OWLVIT_LARGE not in {entry.model_id for entry in CURATED}
    assert manifests.manifest_for(OWLVIT_LARGE, OWLVIT_LARGE_REVISION) is None


def test_another_revision_of_a_curated_checkpoint_has_no_manifest() -> None:
    assert manifests.manifest_for("google/owlv2-base-patch16-ensemble", "1" * 40) is None


# --- the queries -----------------------------------------------------------------


def test_each_query_keeps_the_spelling_asked_and_reads_its_normalised_text() -> None:
    assert queries_of(("Traffic_Light", " dog "), model_ref="m@r") == (
        ("Traffic_Light", "traffic light"),
        (" dog ", "dog"),
    )


def test_phrases_equal_after_casefolding_are_one_query_under_the_first_spelling() -> None:
    assert queries_of(("Cat", "cat", "CAT "), model_ref="m@r") == (("Cat", "cat"),)


def test_two_phrases_reading_as_one_text_are_refused_rather_than_merged() -> None:
    with pytest.raises(UnsupportedPrompt, match="same text"):
        queries_of(("traffic_light", "traffic light"), model_ref="m@r")


def test_blank_phrases_are_dropped_and_all_blank_is_refused() -> None:
    assert queries_of(("", "dog", "  "), model_ref="m@r") == (("dog", "dog"),)
    with pytest.raises(UnsupportedPrompt, match="blank"):
        queries_of(("", "   "), model_ref="m@r")


def test_a_query_longer_than_the_text_tower_is_refused_not_truncated() -> None:
    queries = (("dog", "dog"), ("a very long phrase", "a very long phrase"))
    require_short_queries(queries, [3, QUERY_TOKENS], model_ref="m@r")
    with pytest.raises(UnsupportedPrompt, match="'a very long phrase' is 17"):
        require_short_queries(queries, [3, QUERY_TOKENS + 1], model_ref="m@r")


# --- coordinates -----------------------------------------------------------------


def regions(
    boxes: list[list[float]],
    scores: list[float],
    *,
    padded: bool,
    width: int = 200,
    height: int = 100,
    floor: float = 0.1,
    iou: float | None = None,
    queries: list[int] | None = None,
) -> list[tuple[str, float, BboxGeometry]]:
    found = owl_regions(
        boxes,
        scores,
        queries if queries is not None else [0] * len(boxes),
        labels=["Cat", "dog"],
        width=width,
        height=height,
        padded=padded,
        minimum_confidence=floor,
        iou_threshold=iou,
    )
    return [(one.label, one.confidence, one.geometry) for one in found]  # type: ignore[misc]


def test_owlv2_scales_both_axes_by_the_longer_side_of_a_wide_image() -> None:
    """Padded to 200 x 200 at the bottom, so y scales by 200, not by the height of 100."""
    assert regions([[0.25, 0.25, 0.1, 0.1]], [0.9], padded=True) == [
        ("Cat", 0.9, BboxGeometry(x=40.0, y=40.0, width=20.0, height=20.0))
    ]


def test_owlv2_scales_both_axes_by_the_longer_side_of_a_tall_image() -> None:
    assert regions([[0.25, 0.25, 0.1, 0.1]], [0.9], padded=True, width=100, height=200) == [
        ("Cat", 0.9, BboxGeometry(x=40.0, y=40.0, width=20.0, height=20.0))
    ]


def test_owlvit_scales_each_axis_by_its_own_side() -> None:
    assert regions([[0.25, 0.25, 0.1, 0.1]], [0.9], padded=False) == [
        ("Cat", 0.9, BboxGeometry(x=40.0, y=20.0, width=20.0, height=10.0))
    ]


def test_an_owlv2_box_reaching_into_the_padding_is_clipped_to_the_picture() -> None:
    assert regions([[0.5, 0.5, 0.2, 0.2]], [0.9], padded=True) == [
        ("Cat", 0.9, BboxGeometry(x=80.0, y=80.0, width=40.0, height=20.0))
    ]


def test_an_owlv2_box_wholly_in_the_padding_is_dropped() -> None:
    assert regions([[0.5, 0.8, 0.2, 0.2]], [0.9], padded=True) == []


def test_a_box_past_the_edge_is_clipped_and_an_empty_one_dropped() -> None:
    assert regions([[0.0, 0.5, 0.2, 0.2], [0.5, 0.5, 0.0, 0.2]], [0.9, 0.9], padded=False) == [
        ("Cat", 0.9, BboxGeometry(x=0.0, y=40.0, width=20.0, height=20.0))
    ]


def test_the_score_floor_is_inclusive_and_drops_what_is_below_it() -> None:
    kept = regions(
        [[0.25, 0.25, 0.1, 0.1], [0.75, 0.5, 0.1, 0.1]], [0.3, 0.29], padded=False, floor=0.3
    )
    assert [score for _, score, _ in kept] == [0.3]


def test_a_non_finite_box_or_score_is_dropped() -> None:
    boxes = [[math.nan, 0.5, 0.1, 0.1], [0.5, 0.5, 0.1, 0.1]]
    assert regions(boxes, [0.9, math.inf], padded=False) == []


def test_each_box_answers_under_the_one_query_it_scored_highest() -> None:
    found = regions(
        [[0.25, 0.25, 0.1, 0.1], [0.75, 0.5, 0.1, 0.1]], [0.5, 0.8], padded=False, queries=[1, 0]
    )
    assert [(label, score) for label, score, _ in found] == [("Cat", 0.8), ("dog", 0.5)]


def test_overlapping_boxes_are_suppressed_across_queries_when_asked() -> None:
    boxes = [[0.5, 0.5, 0.4, 0.4], [0.51, 0.5, 0.4, 0.4]]
    assert len(regions(boxes, [0.9, 0.8], padded=False, queries=[0, 1])) == 2
    (kept,) = regions(boxes, [0.9, 0.8], padded=False, queries=[0, 1], iou=0.5)
    assert kept[:2] == ("Cat", 0.9)


# --- refusals ---------------------------------------------------------------------


class _Unloadable(OwlDetector):
    def _ready_processor(self) -> Any:
        raise AssertionError("a refusal must come before anything is loaded")

    def _ready_model(self) -> Any:
        raise AssertionError("a refusal must come before the weights are loaded")


def a_request(prompt: Prompt, *, size: tuple[int, int] = (8, 6), **extra: Any) -> PredictionRequest:
    buffer = io.BytesIO()
    Image.new("RGB", size, (120, 30, 200)).save(buffer, format="PNG")
    return PredictionRequest(
        targets=(
            PredictionTarget(asset_id=uuid4(), content=buffer.getvalue(), media_type="image/png"),
        ),
        prompt=prompt,
        **extra,
    )


def a_detector(family: str = OWLV2_FAMILY) -> OwlDetector:
    return _Unloadable(
        "google/owlv2-base-patch16-ensemble",
        "a" * 40,
        family=family,
        device="cpu",
        precision="fp32",
    )


@pytest.mark.parametrize(
    "prompt",
    [ClassListPrompt(classes=("cat",)), PointPrompt(positive=((1.0, 1.0),)), NoPrompt()],
    ids=["class-list", "points", "none"],
)
def test_every_other_prompt_kind_is_refused_naming_text_prompts(prompt: Prompt) -> None:
    with pytest.raises(UnsupportedPrompt, match="text prompts"):
        list(a_detector().predict(a_request(prompt)))


@pytest.mark.parametrize(
    "task", [Task.SEGMENT, Task.CLASSIFY, Task.POSE, Task.OBB, Task.SEMANTIC, Task.DEPTH]
)
def test_another_task_is_refused_before_loading(task: Task) -> None:
    with pytest.raises(UnsupportedTask):
        list(a_detector().predict(a_request(TextPrompt(phrases=("cat",)), task=task)))


def test_a_selection_without_boxes_is_refused_before_loading() -> None:
    request = a_request(TextPrompt(phrases=("cat",)), geometries=frozenset({GeometryType.MASK}))
    with pytest.raises(GeometryNotProduced):
        list(a_detector().predict(request))


def test_an_all_blank_prompt_is_refused_before_loading() -> None:
    with pytest.raises(UnsupportedPrompt, match="blank"):
        list(a_detector().predict(a_request(TextPrompt(phrases=(" ",)))))


def test_an_unknown_family_is_not_built() -> None:
    with pytest.raises(ValueError, match="not an OWL family"):
        OwlDetector("m", "a" * 40, family="grounding-dino", device="cpu", precision=None)


@pytest.mark.parametrize("family", [OWLV2_FAMILY, OWLVIT_FAMILY])
def test_the_load_gate_runs_only_the_familys_detection_head(family: str) -> None:
    other = "OwlViTForObjectDetection" if family == OWLV2_FAMILY else "Owlv2ForObjectDetection"
    for refused in ([other], ["Owlv2Model"], ["OwlViTModel"]):
        with pytest.raises(InferenceConnectionNotRunnable):
            require_detection_head(
                SimpleNamespace(architectures=refused), family=family, model_ref="m@r"
            )
    own = "Owlv2ForObjectDetection" if family == OWLV2_FAMILY else "OwlViTForObjectDetection"
    require_detection_head(SimpleNamespace(architectures=[own]), family=family, model_ref="m@r")
    require_detection_head(SimpleNamespace(architectures=None), family=family, model_ref="m@r")


# --- the forward pass, with the runtime -------------------------------------------


def assert_box(found: Any, expected: BboxGeometry) -> None:
    """Equal within float32 rounding of the model's box tensor."""
    assert isinstance(found, BboxGeometry)
    for key in ("x", "y", "width", "height"):
        assert getattr(found, key) == pytest.approx(getattr(expected, key), abs=1e-4), key


class _WeightsUnloadable(OwlDetector):
    def _ready_model(self) -> Any:
        raise AssertionError("an over-long phrase must be refused before the weights load")


class _Tokenizer:
    """Counts one token per word, plus the start and end tokens."""

    def __call__(self, texts: list[str], **_: Any) -> dict[str, list[list[int]]]:
        return {"input_ids": [[1] * (len(text.split()) + 2) for text in texts]}


class _Processor:
    """The real OWL image processor behind a tokenizer that needs no vocabulary."""

    def __init__(self, image_processor: Any) -> None:
        self.image_processor = image_processor
        self.tokenizer = _Tokenizer()
        self.texts: list[list[str]] = []

    def __call__(self, *, text: list[list[str]], images: Any, **_: Any) -> Any:
        import torch
        import transformers

        self.texts.append(text[0])
        pixels = self.image_processor(images=images, return_tensors="pt")["pixel_values"]
        ids = torch.ones((len(text[0]), QUERY_TOKENS), dtype=torch.long)
        return transformers.BatchFeature({"pixel_values": pixels, "input_ids": ids})


class _Model:
    def __init__(self, logits: Any, boxes: Any, side: int) -> None:
        self.logits, self.boxes, self.side = logits, boxes, side

    def __call__(self, **inputs: Any) -> Any:
        assert tuple(inputs["pixel_values"].shape) == (1, 3, self.side, self.side)
        return SimpleNamespace(logits=self.logits, pred_boxes=self.boxes)


def a_loaded(family: str, logits: Any, boxes: Any) -> tuple[OwlDetector, _Processor]:
    import transformers

    side = 32
    if family == OWLV2_FAMILY:
        image_processor = transformers.Owlv2ImageProcessor(size={"height": side, "width": side})
    else:
        image_processor = transformers.OwlViTImageProcessor(
            size={"height": side, "width": side}, crop_size={"height": side, "width": side}
        )
    processor = _Processor(image_processor)
    detector = OwlDetector("google/owl", "a" * 40, family=family, device="cpu", precision="fp32")
    detector._processor = processor
    detector._loaded = (_Model(logits, boxes, side), "cpu", False)
    return detector, processor


@pytest.mark.parametrize(
    ("family", "expected"),
    [
        (OWLV2_FAMILY, BboxGeometry(x=40.0, y=40.0, width=20.0, height=20.0)),
        (OWLVIT_FAMILY, BboxGeometry(x=40.0, y=20.0, width=20.0, height=10.0)),
    ],
)
def test_a_forward_pass_restores_the_familys_own_pixels(
    family: str, expected: BboxGeometry
) -> None:
    """A 200 x 100 picture; the box is written in the processed square's coordinates."""
    require_local_inference()
    import torch

    logits = torch.full((1, 4, 2), -10.0)
    logits[0, 2, 1] = 2.0
    boxes = torch.tensor([0.5, 0.5, 0.1, 0.1]).repeat(1, 4, 1)
    boxes[0, 2] = torch.tensor([0.25, 0.25, 0.1, 0.1])
    detector, processor = a_loaded(family, logits, boxes)

    (answer,) = list(
        detector.predict(
            a_request(
                TextPrompt(phrases=("Cat", "Remote_Control")),
                size=(200, 100),
                minimum_confidence=0.1,
            )
        )
    )

    assert processor.texts == [["cat", "remote control"]]
    (region,) = answer.regions
    assert region.label == "Remote_Control"
    assert region.confidence == pytest.approx(torch.sigmoid(torch.tensor(2.0)).item())
    assert_box(region.geometry, expected)
    assert answer.model_ref == f"google/owl@{'a' * 40}"


def test_a_phrase_that_matches_nothing_yields_no_detections() -> None:
    require_local_inference()
    import torch

    logits = torch.full((1, 4, 1), -4.0)
    boxes = torch.tensor([0.5, 0.5, 0.2, 0.2]).repeat(1, 4, 1)
    detector, _ = a_loaded(OWLV2_FAMILY, logits, boxes)
    (answer,) = list(
        detector.predict(
            a_request(TextPrompt(phrases=("giraffe",)), size=(200, 100), minimum_confidence=0.1)
        )
    )
    assert answer.regions == ()


def test_an_over_long_phrase_is_refused_before_the_weights_load() -> None:
    require_local_inference()
    import transformers

    detector = _WeightsUnloadable(
        "google/owl", "a" * 40, family=OWLV2_FAMILY, device="cpu", precision=None
    )
    detector._processor = _Processor(transformers.Owlv2ImageProcessor())
    long_phrase = " ".join(["word"] * (QUERY_TOKENS - 1))
    with pytest.raises(UnsupportedPrompt, match=f"is {QUERY_TOKENS + 1}"):
        list(detector.predict(a_request(TextPrompt(phrases=("cat", long_phrase)))))


def test_an_exif_rotated_picture_is_read_as_displayed(tmp_path: Path) -> None:
    """Stored 100 x 200 with orientation 6, displayed 200 x 100: the asset's own frame."""
    require_local_inference()
    import torch

    logits = torch.full((1, 1, 1), 5.0)
    boxes = torch.tensor([[[0.25, 0.25, 0.1, 0.1]]])
    detector, _ = a_loaded(OWLVIT_FAMILY, logits, boxes)
    exif = Image.Exif()
    exif[0x0112] = 6
    path = tmp_path / "rotated.jpg"
    Image.new("RGB", (100, 200), (10, 200, 30)).save(path, exif=exif)
    target = PredictionTarget(asset_id=uuid4(), content=path.read_bytes(), media_type="image/jpeg")
    request = a_request(TextPrompt(phrases=("cat",))).model_copy(update={"targets": (target,)})
    (answer,) = list(detector.predict(request))
    (region,) = answer.regions
    assert_box(region.geometry, BboxGeometry(x=40.0, y=20.0, width=20.0, height=10.0))
