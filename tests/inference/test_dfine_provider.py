"""The D-FINE driver: what it declares, what it admits, and how it reads a forward pass.

Nothing here downloads weights. The class mapping and the box post-processing are
RF-DETR's and are held by ``test_rfdetr_provider``; here they are driven through a
randomly initialised D-FINE checkpoint written to disk and loaded the way a
connection loads one, and compared with transformers' own post-processing.
"""

from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from tests.fixtures.local_inference import require_local_inference

from visionset.inference import evidence, manifests, rfdetr_provider
from visionset.inference.dfine_provider import (
    CURATED,
    D_FINE_FAMILY,
    DFineDetector,
    DFineProvider,
    require_dfine_detection_checkpoint,
)
from visionset.inference.registry import registered
from visionset.inference.rfdetr_provider import RfDetrDetector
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
    "ustc-community/dfine-small-coco": (
        "f79e65b5fbb33ceb9d3ebba042955d7410c608f8",
        41497620,
        "a144baff3a27bfd538fe37b11fa8d4fca5744b8c054b5301e7c699a1379cd18f",
    ),
    "ustc-community/dfine-medium-coco": (
        "4ab9f5e466432f4fcf9a9a023da6aa5ecc9c9829",
        78699728,
        "5a53154fb87af91ad1ca3081599f21423a5681c46b613e15f2ff556837b02634",
    ),
    "ustc-community/dfine-large-coco": (
        "aa8f8211545e4cff5adf52ea512f9ac74a9824ec",
        125618504,
        "4e9d77ba937ab6eb8537b183c1c05372262daaa552e7682d721417042e24a8dc",
    ),
    "ustc-community/dfine-xlarge-coco": (
        "ea4f6be7350bbe3c199ec6febc74168346cb5a68",
        251619400,
        "3ac6ea37c6c995ed65a10beeda703249e97aac1bb40bda18cfaa1c2f6cdca4c5",
    ),
}

NOT_ADMITTED = (
    "ustc-community/dfine-nano-coco",
    "ustc-community/dfine-small-obj365",
    "ustc-community/dfine-medium-obj365",
    "ustc-community/dfine-large-obj365",
    "ustc-community/dfine-xlarge-obj365",
    "ustc-community/dfine-small-obj2coco",
    "ustc-community/dfine-medium-obj2coco",
    "ustc-community/dfine-large-obj2coco-e25",
    "ustc-community/dfine-xlarge-obj2coco",
)
"""Every Objects365-derived repository, and the nano one, which is not reviewed."""


def test_the_driver_is_registered_under_its_own_id() -> None:
    assert isinstance(registered().providers["dfine"], DFineProvider)


def test_it_declares_one_offer_detect_from_a_class_list_in_boxes() -> None:
    assert set(DFineProvider.families) == {D_FINE_FAMILY}
    (offer,) = DFineProvider.families[D_FINE_FAMILY].offers
    assert (offer.task, offer.prompt, offer.produces) == (
        Task.DETECT,
        ModelCapability.CLASS_LIST,
        frozenset({GeometryType.BBOX}),
    )


def test_it_curates_exactly_the_four_coco_only_checkpoints_at_their_commits() -> None:
    assert {entry.model_id: entry.model_revision for entry in CURATED} == {
        model_id: pinned[0] for model_id, pinned in PINNED.items()
    }
    assert {entry.family for entry in CURATED} == {D_FINE_FAMILY}
    assert not {entry.model_id for entry in CURATED} & set(NOT_ADMITTED)
    for entry in CURATED:
        assert entry.admission.state is AdmissionState.ADMITTED, entry.admission.reason


@pytest.mark.parametrize("model_id", sorted(PINNED))
def test_each_manifest_pins_the_published_weights(model_id: str) -> None:
    revision, size, digest = PINNED[model_id]
    manifest = manifests.manifest_for(model_id, revision)
    assert manifest is not None
    assert manifest.adapter.name == D_FINE_FAMILY
    assert [(offer.task, offer.prompt) for offer in manifest.offers] == [
        (Task.DETECT, ModelCapability.CLASS_LIST)
    ]
    files = {one.path: one for one in manifest.files}
    assert set(files) == {"config.json", "preprocessor_config.json", "model.safetensors"}
    assert (files["model.safetensors"].size, files["model.safetensors"].sha256) == (size, digest)


def test_no_other_checkpoint_of_the_family_has_a_manifest() -> None:
    declared = {model_id for model_id, _ in manifests._declared()}
    assert {model_id for model_id in declared if "dfine" in model_id.lower()} == set(PINNED)
    assert not declared & set(NOT_ADMITTED)


def test_another_revision_of_a_curated_checkpoint_has_no_manifest() -> None:
    assert manifests.manifest_for("ustc-community/dfine-small-coco", "1" * 40) is None


def test_a_moving_pointer_cannot_be_curated() -> None:
    with pytest.raises(ValueError):
        CuratedModel(
            model_id="ustc-community/dfine-small-coco",
            model_revision="main",
            family=D_FINE_FAMILY,
            hint="small",
        )


@pytest.mark.parametrize(
    ("model_id", "size"),
    [
        ("ustc-community/dfine-small-obj365", "Small"),
        ("ustc-community/dfine-large-obj2coco-e25", "Large"),
        ("ustc-community/dfine-nano-coco", "Nano"),
        ("ustc-community/dfine-small-coco", "small"),
    ],
)
def test_the_evidence_builder_refuses_objects365_lineage_and_unreviewed_sizes(
    model_id: str, size: str
) -> None:
    with pytest.raises(ValueError, match="not a COCO-only D-FINE checkpoint"):
        evidence.d_fine(model_id, "0" * 40, size)


def test_weights_evidence_read_at_another_revision_leaves_the_entry_pending() -> None:
    """The maintainers' statement is not read at the checkpoint's commit, so it cannot
    stand in for the card; moved onto the weights axis it counts as unknown."""
    model_id = "ustc-community/dfine-small-coco"
    revision = PINNED[model_id][0]
    found = evidence.d_fine(model_id, revision, "Small")
    statement = next(item for item in found.provenance if "issues/357" in item.source)
    moved = found.model_copy(update={"weights_license": (statement,)})
    entry = CuratedModel(
        model_id=model_id, model_revision=revision, family=D_FINE_FAMILY, hint="s", evidence=moved
    )
    assert entry.admission.state is AdmissionState.PENDING
    assert "weights_license" in (entry.admission.reason or "")


def test_an_objects365_restricted_weights_licence_is_not_admitted() -> None:
    model_id = "ustc-community/dfine-small-obj2coco"
    revision = PINNED["ustc-community/dfine-small-coco"][0]
    admitted = evidence.d_fine("ustc-community/dfine-small-coco", revision, "Small")
    restricted = Evidence(
        source=f"https://huggingface.co/{model_id}/blob/{revision}/README.md",
        revision=revision,
        verified_on=evidence.DFINE_READ_ON,
        verdict=EvidenceVerdict.RESTRICTED,
        license="Apache-2.0",
        note="Objects365 lineage: not commercially cleared by the maintainers",
    )
    entry = CuratedModel(
        model_id=model_id,
        model_revision=revision,
        family=D_FINE_FAMILY,
        hint="obj2coco",
        evidence=admitted.model_copy(update={"training_data": (restricted,)}),
    )
    assert entry.admission.state is AdmissionState.DENIED
    raw = manifests._declared()[("ustc-community/dfine-small-coco", revision)]
    with pytest.raises(ValueError, match="marked curated"):
        ArtifactManifest.model_validate({**raw, "model_id": model_id, "evidence": entry.evidence})


# --- refusals ------------------------------------------------------------------


class _Unloadable(DFineDetector):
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


def a_detector() -> DFineDetector:
    return _Unloadable("ustc-community/dfine-small-coco", "a" * 40, device="cpu", precision="fp32")


@pytest.mark.parametrize(
    "prompt",
    [TextPrompt(phrases=("cat",)), PointPrompt(positive=((1.0, 1.0),)), NoPrompt()],
    ids=["text", "points", "none"],
)
def test_every_other_prompt_kind_is_refused_naming_the_class_list(prompt: Prompt) -> None:
    with pytest.raises(UnsupportedPrompt, match="a class list"):
        list(a_detector().predict(a_request(prompt)))


@pytest.mark.parametrize("task", [Task.SEGMENT, Task.CLASSIFY])
def test_another_task_is_refused(task: Task) -> None:
    with pytest.raises(UnsupportedTask, match="detect only"):
        list(a_detector().predict(a_request(ClassListPrompt(classes=("cat",)), task=task)))


@pytest.mark.parametrize("shape", [GeometryType.POLYGON, GeometryType.MASK, GeometryType.OBB])
def test_a_selection_without_boxes_is_refused(shape: GeometryType) -> None:
    request = a_request(ClassListPrompt(classes=("cat",)), geometries=frozenset({shape}))
    with pytest.raises(GeometryNotProduced, match="boxes only"):
        list(a_detector().predict(request))


def test_the_gate_runs_only_the_dfine_detection_architecture() -> None:
    with pytest.raises(InferenceConnectionNotRunnable, match="RfDetrForObjectDetection"):
        require_dfine_detection_checkpoint(
            SimpleNamespace(architectures=["RfDetrForObjectDetection"]), model_ref="m@r"
        )
    with pytest.raises(InferenceConnectionNotRunnable, match="no architecture"):
        require_dfine_detection_checkpoint(SimpleNamespace(architectures=None), model_ref="m@r")
    require_dfine_detection_checkpoint(
        SimpleNamespace(architectures=["DFineForObjectDetection"]), model_ref="m@r"
    )


# --- a real checkpoint, written and read back -----------------------------------

LABELS = {index: f"class{index}" for index in range(80)} | {57: "sofa", 60: "diningtable"}
"""The COCO head's 80 contiguous slots; two named as the published checkpoints spell them."""


def _tiny_checkpoint(directory: Path) -> Path:
    """A randomly initialised ``DFineForObjectDetection``, small enough for CI."""
    import torch
    import transformers

    backbone = transformers.HGNetV2Config(
        embedding_size=8,
        stem_channels=[3, 8, 8],
        stage_in_channels=[8, 16, 32, 64],
        stage_mid_channels=[8, 8, 16, 16],
        stage_out_channels=[16, 32, 64, 128],
        stage_num_blocks=[1, 1, 1, 1],
        stage_numb_of_layers=[1, 1, 1, 1],
        hidden_sizes=[16, 32, 64, 128],
        depths=[1, 1, 1, 1],
        out_features=["stage2", "stage3", "stage4"],
        use_learnable_affine_block=True,
    )
    config = transformers.DFineConfig(
        backbone_config=backbone,
        architectures=["DFineForObjectDetection"],
        encoder_in_channels=[32, 64, 128],
        encoder_hidden_dim=16,
        encoder_ffn_dim=16,
        encoder_attention_heads=2,
        d_model=16,
        decoder_in_channels=[16, 16, 16],
        decoder_ffn_dim=16,
        decoder_layers=2,
        decoder_attention_heads=2,
        num_queries=6,
        num_denoising=0,
        lqe_hidden_dim=8,
        id2label=LABELS,
    )
    torch.manual_seed(0)
    model = transformers.DFineForObjectDetection(config)
    with torch.no_grad():
        for name, parameter in model.named_parameters():
            if "class_embed" in name or "enc_score_head" in name:
                parameter.normal_(0.0, 1.0)
    model.save_pretrained(directory)
    transformers.RTDetrImageProcessor(
        size={"height": 64, "width": 64}, do_normalize=False
    ).save_pretrained(directory)
    return directory


def test_a_real_checkpoint_answers_as_transformers_post_processes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every category asked, so the selection is the library's and the boxes must equal
    its own, in the picture's pixels, after the squash to a square is undone per axis."""
    require_local_inference()
    import torch
    import transformers

    checkpoint = _tiny_checkpoint(tmp_path / "dfine")
    monkeypatch.setattr(rfdetr_provider, "require_safetensors_snapshot", lambda *_: None)
    seen: dict[str, Any] = {}
    forward = transformers.DFineForObjectDetection.forward

    def spy(self: Any, *args: Any, **kwargs: Any) -> Any:
        seen["outputs"] = forward(self, *args, **kwargs)
        seen["pixels"] = tuple(kwargs["pixel_values"].shape)
        return seen["outputs"]

    monkeypatch.setattr(transformers.DFineForObjectDetection, "forward", spy)
    width, height = 120, 40
    image = io.BytesIO()
    Image.new("RGB", (width, height), (90, 160, 30)).save(image, format="PNG")
    target = PredictionTarget(asset_id=uuid4(), content=image.getvalue(), media_type="image/png")
    request = PredictionRequest(
        targets=(target,),
        prompt=ClassListPrompt(classes=tuple(LABELS.values())),
        minimum_confidence=0.0,
    )

    (answer,) = list(
        DFineDetector(str(checkpoint), "main", device="cpu", precision=None).predict(request)
    )

    assert seen["pixels"] == (1, 3, 64, 64)
    processor = transformers.RTDetrImageProcessor.from_pretrained(str(checkpoint))
    (expected,) = processor.post_process_object_detection(
        seen["outputs"], threshold=0.0, target_sizes=[(height, width)]
    )
    assert len(answer.regions) == 6
    reference = sorted(
        zip(
            expected["scores"].tolist(),
            expected["labels"].tolist(),
            expected["boxes"].tolist(),
            strict=True,
        ),
        key=lambda row: -row[0],
    )
    for region, (score, label, (x1, y1, x2, y2)) in zip(answer.regions, reference, strict=True):
        assert region.label == LABELS[label]
        assert region.confidence == pytest.approx(score, abs=1e-6)
        left, top = max(x1, 0.0), max(y1, 0.0)
        right, bottom = min(x2, float(width)), min(y2, float(height))
        box = region.geometry
        assert isinstance(box, BboxGeometry)
        assert (box.x, box.y, box.width, box.height) == pytest.approx(
            (left, top, right - left, bottom - top), abs=1e-3
        )
    assert torch.isfinite(seen["outputs"].pred_boxes).all()


def test_a_class_is_matched_by_the_name_the_checkpoint_spells_and_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The published heads spell ``sofa`` and ``diningtable``; COCO's ``couch`` and
    ``dining table`` are other names, and there are no synonyms."""
    require_local_inference()
    checkpoint = _tiny_checkpoint(tmp_path / "dfine")
    monkeypatch.setattr(rfdetr_provider, "require_safetensors_snapshot", lambda *_: None)
    detector = DFineDetector(str(checkpoint), "main", device="cpu", precision=None)

    with pytest.raises(UnsupportedPrompt, match="80 categories its checkpoint names"):
        list(detector.predict(a_request(ClassListPrompt(classes=("couch", "dining table")))))
    (answer,) = list(
        detector.predict(
            a_request(
                ClassListPrompt(classes=("Sofa", "dining_table", "DiningTable")),
                minimum_confidence=0.0,
            )
        )
    )
    assert len(answer.regions) == 6
    assert {region.label for region in answer.regions} <= {"Sofa", "DiningTable"}


def test_another_family_s_runner_refuses_the_checkpoint_before_it_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    require_local_inference()
    checkpoint = _tiny_checkpoint(tmp_path / "dfine")
    monkeypatch.setattr(rfdetr_provider, "require_safetensors_snapshot", lambda *_: None)
    request = a_request(ClassListPrompt(classes=("sofa",)))
    with pytest.raises(
        InferenceConnectionNotRunnable, match="RfDetrForObjectDetection checkpoints"
    ):
        list(RfDetrDetector(str(checkpoint), "main", device="cpu", precision=None).predict(request))
