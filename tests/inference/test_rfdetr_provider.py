"""The RF-DETR driver: what it declares, what it admits, and how it reads a forward pass.

Nothing here downloads weights. The pure post-processing runs on literals; the
one case that needs the runtime drives the real ``RfDetrImageProcessor`` with a
model double whose logits are written by hand.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from tests.fixtures.local_inference import require_local_inference

from visionset.inference import evidence, manifests
from visionset.inference.registry import registered
from visionset.inference.rfdetr_provider import (
    CURATED,
    RF_DETR_FAMILY,
    RfDetrDetector,
    RfDetrProvider,
    asked_categories,
    closed_set_regions,
    require_detection_checkpoint,
    vocabulary,
)
from visionset.kernel.domain import (
    AdmissionState,
    ArtifactManifest,
    BboxGeometry,
    ClassListPrompt,
    CuratedModel,
    Evidence,
    EvidenceVerdict,
    GeometryType,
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

PINNED = {
    "Roboflow/rf-detr-nano": (
        "9f201577d9415f0378084748d27e68586e6b3600",
        121926336,
        "497b1dbcc8f9d115b806fb82d140d7e22e5b5c3fba45abefef39dd4f99c1f737",
    ),
    "Roboflow/rf-detr-small": (
        "3bdc465063270f99769da5a1b4c00c68bd2d439d",
        128504496,
        "2bfab2fa5f5fcc4870e756c8dc8d2d5acca3a68ffcc0f7e84972661873eb5a1d",
    ),
    "Roboflow/rf-detr-medium": (
        "1b5b672408f86dd38e05dd3cf3f2e0834e545a59",
        134812328,
        "e52098adc46969794fbdd16e0548a62b81ba0c0f4b14392676edba50be9a69f6",
    ),
    "Roboflow/rf-detr-large": (
        "f62f7dd5252b61097cbace33886045816dadbde9",
        135795376,
        "1ec604598aea748627eb5755a9989f3c80839fc7fb977a91bfba107ee76fcd7d",
    ),
}

NOT_ADMITTED = (
    "Roboflow/rf-detr-atto",
    "Roboflow/rf-detr-femto",
    "Roboflow/rf-detr-pico",
    "Roboflow/rf-detr-xlarge",
    "Roboflow/rf-detr-2xlarge",
    "Roboflow/rf-detr-base",
)
"""PML 1.0 sizes, and the older base whose licence was never verified.

The segmentation checkpoints are curated under their own family, and held by
``test_rfdetr_segmentation``."""

#: The COCO head's labels: index k is COCO category k, and the gaps are ``N/A``.
COCO_HEAD: dict[int, str] = {
    0: "N/A",
    1: "person",
    3: "car",
    10: "traffic light",
    12: "N/A",
    17: "cat",
    32: "tie",
    83: "N/A",
}


def test_the_driver_is_registered_under_its_own_id() -> None:
    assert isinstance(registered().providers["rf-detr"], RfDetrProvider)


def test_it_declares_one_offer_detect_from_a_class_list_in_boxes() -> None:
    (offer,) = RfDetrProvider.families[RF_DETR_FAMILY].offers
    assert (offer.task, offer.prompt, offer.produces) == (
        Task.DETECT,
        ModelCapability.CLASS_LIST,
        frozenset({GeometryType.BBOX}),
    )


def test_it_curates_exactly_the_four_apache_detection_checkpoints_at_their_commits() -> None:
    detection = [entry for entry in CURATED if entry.family == RF_DETR_FAMILY]
    assert {entry.model_id: entry.model_revision for entry in detection} == {
        model_id: pinned[0] for model_id, pinned in PINNED.items()
    }
    assert not {entry.model_id for entry in CURATED} & set(NOT_ADMITTED)
    for entry in detection:
        assert entry.admission.state is AdmissionState.ADMITTED, entry.admission.reason


@pytest.mark.parametrize("model_id", sorted(PINNED))
def test_each_manifest_pins_the_published_weights(model_id: str) -> None:
    revision, size, digest = PINNED[model_id]
    manifest = manifests.manifest_for(model_id, revision)
    assert manifest is not None
    assert manifest.adapter.name == RF_DETR_FAMILY
    assert [(offer.task, offer.prompt) for offer in manifest.offers] == [
        (Task.DETECT, ModelCapability.CLASS_LIST)
    ]
    files = {one.path: one for one in manifest.files}
    assert set(files) == {"config.json", "preprocessor_config.json", "model.safetensors"}
    assert (files["model.safetensors"].size, files["model.safetensors"].sha256) == (size, digest)


def test_no_other_checkpoint_of_the_family_has_a_manifest() -> None:
    declared = {model_id for model_id, _ in manifests._declared()}
    family = {
        model_id
        for model_id in declared
        if "rf-detr" in model_id.lower() and "rf-detr-seg" not in model_id.lower()
    }
    assert family == set(PINNED)
    assert not declared & set(NOT_ADMITTED)


def test_another_revision_of_a_curated_checkpoint_has_no_manifest() -> None:
    assert manifests.manifest_for("Roboflow/rf-detr-nano", "1" * 40) is None


def test_a_moving_pointer_cannot_be_curated() -> None:
    with pytest.raises(ValueError):
        CuratedModel(
            model_id="Roboflow/rf-detr-nano",
            model_revision="main",
            family=RF_DETR_FAMILY,
            hint="nano",
        )


def test_the_same_evidence_under_the_platform_licence_is_not_admitted() -> None:
    """What keeps a PML size out: its weights licence is not a permissive one."""
    model_id, (revision, _, _) = "Roboflow/rf-detr-xlarge", PINNED["Roboflow/rf-detr-large"]
    admitted = evidence.rf_detr(model_id, revision, "Large")
    pml = Evidence(
        source=f"https://huggingface.co/{model_id}/blob/{revision}/LICENSE",
        revision=revision,
        verified_on=evidence.RFDETR_READ_ON,
        verdict=EvidenceVerdict.PERMITTED,
        license="LicenseRef-Roboflow-PML-1.0",
        note="Roboflow Platform Model License 1.0",
    )
    swapped = admitted.model_copy(update={"weights_license": (pml,)})
    entry = CuratedModel(
        model_id=model_id,
        model_revision=revision,
        family=RF_DETR_FAMILY,
        hint="xlarge",
        evidence=swapped,
    )

    assert entry.admission.state is not AdmissionState.ADMITTED
    raw = manifests._declared()[("Roboflow/rf-detr-large", revision)]
    with pytest.raises(ValueError, match="marked curated"):
        ArtifactManifest.model_validate({**raw, "model_id": model_id, "evidence": swapped})


def test_the_evidence_builder_refuses_a_size_outside_the_apache_four() -> None:
    for size in [
        "XLarge",
        "2XLarge",
        "Atto",
        "Femto",
        "Pico",
        "Base",
        "nano",
    ]:
        with pytest.raises(ValueError, match="not an Apache-2.0"):
            evidence.rf_detr("Roboflow/rf-detr-x", "0" * 40, size)


# --- the class mapping ---------------------------------------------------------


def test_the_vocabulary_leaves_out_every_na_slot() -> None:
    known = vocabulary(COCO_HEAD)
    assert "n/a" not in known
    assert set(known.values()) == {1, 3, 10, 17, 32}


def test_a_schema_class_maps_by_its_normalised_name_and_keeps_its_spelling() -> None:
    wanted = asked_categories(
        ("Traffic_Light", "Tie", "rectangle", "car", "CAR"),
        vocabulary(COCO_HEAD),
        model_ref="m@r",
    )
    assert wanted == {10: "Traffic_Light", 32: "Tie", 3: "car"}


def test_a_class_list_naming_no_category_is_refused() -> None:
    for classes in [
        ("rectangle",),
        ("N/A",),
        ("cats",),
        ("motorbike",),
    ]:
        with pytest.raises(UnsupportedPrompt, match="5 categories its checkpoint names") as raised:
            asked_categories(classes, vocabulary(COCO_HEAD), model_ref="m@r")
        assert "COCO" not in str(raised.value)
        assert "'person', 'car', 'traffic light'" in str(raised.value)


def test_a_custom_head_is_refused_in_its_own_labels() -> None:
    custom = vocabulary({0: "N/A", 1: "pallet", 2: "forklift"})
    with pytest.raises(UnsupportedPrompt, match="'pallet', 'forklift'"):
        asked_categories(("person",), custom, model_ref="m@r")


# --- post-processing -----------------------------------------------------------

WANTED = {1: "person", 17: "cat"}


def regions(
    boxes: list[list[float]],
    scores: list[float],
    categories: list[int],
    *,
    width: int = 800,
    height: int = 400,
    minimum_confidence: float = 0.3,
) -> list[tuple[str, float, tuple[float, float, float, float]]]:
    found = closed_set_regions(
        boxes,
        scores,
        categories,
        wanted=WANTED,
        width=width,
        height=height,
        minimum_confidence=minimum_confidence,
    )
    out = []
    for region in found:
        assert isinstance(region.geometry, BboxGeometry)
        box = region.geometry
        out.append((region.label, region.confidence, (box.x, box.y, box.width, box.height)))
    return out


def test_each_axis_is_scaled_by_its_own_side_of_a_non_square_image() -> None:
    assert regions([[0.25, 0.5, 0.75, 1.0]], [0.9], [1]) == [
        ("person", 0.9, (200.0, 200.0, 400.0, 200.0))
    ]


def test_a_box_past_the_edge_is_clamped_to_the_image() -> None:
    assert regions([[-0.1, -0.2, 1.05, 1.5]], [0.9], [17]) == [
        ("cat", 0.9, (0.0, 0.0, 800.0, 400.0))
    ]


def test_a_box_wholly_outside_or_empty_is_dropped() -> None:
    assert regions([[1.1, 0.1, 1.3, 0.2], [0.5, 0.5, 0.5, 0.9]], [0.9, 0.9], [1, 1]) == []


def test_na_slots_and_unasked_categories_never_become_regions() -> None:
    boxes = [[0.1, 0.1, 0.2, 0.2]] * 4
    assert regions(boxes, [0.99, 0.99, 0.99, 0.5], [0, 12, 3, 1]) == [
        ("person", 0.5, pytest.approx((80.0, 40.0, 80.0, 40.0)))
    ]


def test_the_score_floor_is_inclusive_and_drops_what_is_below_it() -> None:
    boxes = [[0.1, 0.1, 0.2, 0.2]] * 3
    kept = regions(boxes, [0.3, 0.29999, 0.31], [1, 1, 17])
    assert [(label, score) for label, score, _ in kept] == [("cat", 0.31), ("person", 0.3)]


def test_overlapping_boxes_of_one_class_both_survive() -> None:
    """No suppression: the two boxes overlap at IoU 0.9 and both are answered."""
    kept = regions([[0.1, 0.1, 0.5, 0.5], [0.12, 0.1, 0.52, 0.5]], [0.8, 0.9], [1, 1])
    assert [score for _, score, _ in kept] == [0.9, 0.8]


def test_a_non_finite_box_or_score_is_dropped() -> None:
    assert regions([[math.nan, 0.1, 0.2, 0.2], [0.1, 0.1, 0.2, 0.2]], [0.9, math.inf], [1, 1]) == []


# --- refusals ------------------------------------------------------------------


class _Unloadable(RfDetrDetector):
    def _load(self) -> Any:
        raise AssertionError("a refusal must come before the model is loaded")


def a_request(prompt: Prompt, **extra: Any) -> PredictionRequest:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 6)).save(buffer, format="PNG")
    return PredictionRequest(
        targets=(
            PredictionTarget(asset_id=uuid4(), content=buffer.getvalue(), media_type="image/png"),
        ),
        prompt=prompt,
        **extra,
    )


def a_detector() -> RfDetrDetector:
    return _Unloadable("Roboflow/rf-detr-nano", "a" * 40, device="cpu", precision="fp32")


def test_every_other_prompt_kind_is_refused_naming_the_class_list() -> None:
    for prompt in [
        TextPrompt(phrases=("cat",)),
        PointPrompt(positive=((1.0, 1.0),)),
        NoPrompt(),
    ]:
        with pytest.raises(UnsupportedPrompt, match="a class list"):
            list(a_detector().predict(a_request(prompt)))


def test_another_task_is_refused() -> None:
    with pytest.raises(UnsupportedTask):
        list(a_detector().predict(a_request(ClassListPrompt(classes=("cat",)), task=Task.SEGMENT)))


def test_a_selection_without_boxes_is_refused() -> None:
    request = a_request(
        ClassListPrompt(classes=("cat",)), geometries=frozenset({GeometryType.POLYGON})
    )
    with pytest.raises(GeometryNotProduced):
        list(a_detector().predict(request))


def test_the_detection_gate_does_not_run_a_segmentation_checkpoint() -> None:
    with pytest.raises(InferenceConnectionNotRunnable, match="RfDetrForInstanceSegmentation"):
        require_detection_checkpoint(
            SimpleNamespace(architectures=["RfDetrForInstanceSegmentation"]), model_ref="m@r"
        )
    require_detection_checkpoint(
        SimpleNamespace(architectures=["RfDetrForObjectDetection"]), model_ref="m@r"
    )


# --- the forward pass, with the runtime ----------------------------------------


def test_a_forward_pass_masks_unasked_categories_before_the_top_k(tmp_path: Path) -> None:
    """Real processor and post-processor; the logits are written by hand.

    Every query scores a near-certain ``car`` that nobody asked for, and query 7
    a weaker ``cat``. Without the mask the 300 car pairs fill the top 300 and the
    cat is never selected.
    """
    require_local_inference()
    import torch
    import transformers

    queries, slots = 300, 91
    logits = torch.full((1, queries, slots), -20.0)
    logits[0, :, 3] = 10.0
    logits[0, :, 12] = 10.0
    logits[0, 7, 17] = 1.0
    boxes = torch.tensor([0.5, 0.5, 0.5, 0.5]).repeat(1, queries, 1)
    boxes[0, 7] = torch.tensor([0.25, 0.75, 0.5, 0.5])

    class Model:
        def __call__(self, **inputs: Any) -> Any:
            assert tuple(inputs["pixel_values"].shape) == (1, 3, 32, 32)
            return SimpleNamespace(logits=logits, pred_boxes=boxes)

    processor = transformers.RfDetrImageProcessor(size={"height": 32, "width": 32})
    labels = {index: f"class{index}" for index in range(slots)} | COCO_HEAD
    detector = RfDetrDetector("Roboflow/rf-detr-nano", "a" * 40, device="cpu", precision="fp32")
    detector._loaded = (processor, Model(), "cpu", False, vocabulary(labels))

    (answer,) = list(
        detector.predict(
            a_request(ClassListPrompt(classes=("Cat",)), minimum_confidence=0.5).model_copy(
                update={"targets": (a_target(tmp_path, width=200, height=100),)}
            )
        )
    )

    (region,) = answer.regions
    assert region.label == "Cat"
    assert region.confidence == pytest.approx(torch.sigmoid(torch.tensor(1.0)).item())
    assert region.geometry == BboxGeometry(x=0.0, y=50.0, width=100.0, height=50.0)
    assert answer.model_ref == f"Roboflow/rf-detr-nano@{'a' * 40}"


def a_target(tmp_path: Path, *, width: int, height: int) -> PredictionTarget:
    path = tmp_path / "wide.png"
    Image.new("RGB", (width, height), (120, 30, 200)).save(path)
    return PredictionTarget(asset_id=uuid4(), content=path.read_bytes(), media_type="image/png")
