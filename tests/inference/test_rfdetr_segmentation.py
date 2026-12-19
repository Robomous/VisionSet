"""RF-DETR-Seg: what it declares and admits, how it reads a forward pass, and where its masks land.

Nothing here downloads weights. Post-processing runs on hand-written tensors; the
forward-pass cases drive the real ``RfDetrImageProcessor`` with a model double, and
one builds a tiny randomly initialised ``RfDetrForInstanceSegmentation`` and reads
it back through the real loader. Exported masks are decoded by a reference decoder
written here from the published COCO run-length format, not by the domain's own.
"""

from __future__ import annotations

import io
import json
import math
from collections.abc import Iterator, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from tests.fixtures.local_inference import require_local_inference
from tests.fixtures.media import write_exif_rotated_image
from tests.kernel.test_annotation_conformance import Fixture

from visionset.formats.coco import CocoExporter
from visionset.inference import DEFAULT_MINIMUM_CONFIDENCE, evidence, manifests, propose
from visionset.inference.families import declared_family
from visionset.inference.prelabel import OutputSelection, resolve_offers
from visionset.inference.rfdetr_provider import (
    CURATED,
    RF_DETR_FAMILIES,
    RF_DETR_FAMILY,
    RF_DETR_SEG_FAMILY,
    RfDetrDetector,
    RfDetrProvider,
    RfDetrSegmenter,
    instance_regions,
    require_detection_checkpoint,
    require_segmentation_checkpoint,
    selected_pairs,
    vocabulary,
)
from visionset.kernel.domain import (
    AcceptIntent,
    AdmissionState,
    AssetProgress,
    ClassListPrompt,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    InferenceProvenance,
    LabelClass,
    MaskGeometry,
    ModelCapability,
    NoPrompt,
    PointPrompt,
    Precision,
    PredictedRegion,
    PredictionRequest,
    PredictionTarget,
    Prompt,
    ServedFamily,
    Task,
    TextPrompt,
)
from visionset.kernel.errors import (
    GeometryNotProduced,
    InferenceConnectionNotRunnable,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.services import InferenceConnectionService, ProposalService

SEG = RF_DETR_FAMILIES[RF_DETR_SEG_FAMILY]
DETECTION = RF_DETR_FAMILIES[RF_DETR_FAMILY]

PINNED = {
    "Roboflow/rf-detr-seg-nano": (
        "472badbc863609789ce1f69311244c670bdfd2b9",
        134376252,
        "769bf8c0d180f3a4d0dc7fedfbfe561023d1b00754e669b6aac16d713b8c4050",
    ),
    "Roboflow/rf-detr-seg-small": (
        "f4dbd7b1421861b638a68ceb50dbde7d64395307",
        134910788,
        "1cfe10da7c4f13453d4ebb061f73e856fbbf563ca2e09d9035e0826d7c982a5b",
    ),
    "Roboflow/rf-detr-seg-medium": (
        "f9bac6edd3c55fb39f765c3425464dccfde0d503",
        142846748,
        "0b1656792d51e2ecfaa49434248c0093bac883f9b75723e04a1ba23f45666d64",
    ),
    "Roboflow/rf-detr-seg-large": (
        "ae012d516cf1fedb21df93fb384debe15df68f29",
        144917628,
        "bbb71fab0e669e4f31a38fbbc44eced73ba1217ea2e731565897b1b7620cddf1",
    ),
    "Roboflow/rf-detr-seg-xlarge": (
        "f8279a8b62d262ccea3d901485a71a84235c38ae",
        152527660,
        "e719925256a05c3963c8d1bfc23b0d0c2b6f63661bbceaefc644d1a5c0e987bd",
    ),
    "Roboflow/rf-detr-seg-xxlarge": (
        "4a183fe0213deba48a862e16d9e8a69b176cf3df",
        154665780,
        "8d3bc9de5bf7a8bed9e6aa6fc5b29446ae8c01b1ffa9236bb4160b078523ac49",
    ),
}

NOT_ADMITTED = ("Roboflow/rf-detr-seg-preview", "Roboflow/rf-detr-segmentation")
"""The deprecated preview segmenter, and an unversioned repository holding its bytes."""


def reference_decode(counts: str, height: int, width: int) -> list[list[int]]:
    """COCO's compressed RLE, decoded from the published format into ``rows[y][x]``."""
    runs: list[int] = []
    position = 0
    while position < len(counts):
        value = shift = 0
        more = True
        while more:
            group = ord(counts[position]) - 48
            value |= (group & 0x1F) << (5 * shift)
            more = bool(group & 0x20)
            position += 1
            shift += 1
            if not more and group & 0x10:
                value |= -1 << (5 * shift)
        if len(runs) > 2:
            value += runs[-2]
        runs.append(value)
    column_major: list[int] = []
    for index, run in enumerate(runs):
        column_major.extend([index % 2] * run)
    assert len(column_major) == height * width
    return [[column_major[x * height + y] for x in range(width)] for y in range(height)]


def lit(mask: MaskGeometry) -> set[tuple[int, int]]:
    height, width = mask.size
    rows = reference_decode(mask.counts, height, width)
    return {(x, y) for y in range(height) for x in range(width) if rows[y][x]}


# --- declaration and admission -------------------------------------------------


def test_the_segmentation_family_offers_masks_from_a_class_list_and_nothing_else() -> None:
    assert set(RfDetrProvider.families) == {RF_DETR_FAMILY, RF_DETR_SEG_FAMILY}
    (offer,) = SEG.offers
    assert (offer.task, offer.prompt, offer.produces) == (
        Task.SEGMENT,
        ModelCapability.CLASS_LIST,
        frozenset({GeometryType.MASK}),
    )
    (detect,) = DETECTION.offers
    assert detect.task is Task.DETECT
    assert detect.produces == frozenset({GeometryType.BBOX})


def test_it_curates_the_six_apache_segmentation_checkpoints_at_their_commits() -> None:
    seg = {entry.model_id: entry for entry in CURATED if entry.family == RF_DETR_SEG_FAMILY}
    assert {model_id: entry.model_revision for model_id, entry in seg.items()} == {
        model_id: pinned[0] for model_id, pinned in PINNED.items()
    }
    assert not {entry.model_id for entry in CURATED} & set(NOT_ADMITTED)
    for entry in seg.values():
        assert entry.admission.state is AdmissionState.ADMITTED, entry.admission.reason


@pytest.mark.parametrize("model_id", sorted(PINNED))
def test_each_manifest_pins_the_published_weights_under_the_segmentation_adapter(
    model_id: str,
) -> None:
    revision, size, digest = PINNED[model_id]
    manifest = manifests.manifest_for(model_id, revision)
    assert manifest is not None
    assert manifest.adapter.name == RF_DETR_SEG_FAMILY
    assert [(offer.task, offer.prompt) for offer in manifest.offers] == [
        (Task.SEGMENT, ModelCapability.CLASS_LIST)
    ]
    files = {one.path: one for one in manifest.files}
    assert set(files) == {"config.json", "preprocessor_config.json", "model.safetensors"}
    assert (files["model.safetensors"].size, files["model.safetensors"].sha256) == (size, digest)


def test_neither_the_preview_nor_the_umbrella_repository_has_a_manifest() -> None:
    declared = {model_id for model_id, _ in manifests._declared()}
    assert {model_id for model_id in declared if "rf-detr-seg" in model_id} == set(PINNED)
    assert not declared & set(NOT_ADMITTED)


def test_the_weights_licence_is_the_card_at_the_pinned_commit_and_the_readme_is_provenance() -> (
    None
):
    model_id = "Roboflow/rf-detr-seg-xlarge"
    revision = PINNED[model_id][0]
    found = evidence.rf_detr_seg(model_id, revision, "XLarge")
    (card,) = found.weights_license
    assert (card.revision, card.license) == (revision, "Apache-2.0")
    assert card.source == f"https://huggingface.co/{model_id}/blob/{revision}/README.md"
    readme = [item for item in found.provenance if "README.md#license" in item.source]
    assert readme and "every size (Nano through 2XLarge)" in readme[0].note
    (lineage,) = found.training_data
    assert lineage.note.startswith(evidence.LINEAGE_CAVEAT)
    assert "SAM 2" in lineage.note


@pytest.mark.parametrize("size", ["Preview", "nano", "Base", "Atto"])
def test_the_segmentation_evidence_builder_refuses_a_size_outside_the_six(size: str) -> None:
    with pytest.raises(ValueError, match="not an Apache-2.0 RF-DETR-Seg size"):
        evidence.rf_detr_seg("Roboflow/rf-detr-seg-x", "0" * 40, size)


@pytest.mark.parametrize("size", ["XLarge", "2XLarge"])
def test_the_detection_builder_still_refuses_the_platform_licensed_sizes(size: str) -> None:
    with pytest.raises(ValueError, match="not an Apache-2.0 RF-DETR detection size"):
        evidence.rf_detr("Roboflow/rf-detr-xlarge", "0" * 40, size)


# --- which family a config is, and which runner it gets ------------------------


def test_the_architecture_a_config_declares_picks_the_family() -> None:
    assert declared_family("rf_detr", ["RfDetrForInstanceSegmentation"]) == RF_DETR_SEG_FAMILY
    assert declared_family("rf_detr", ["RfDetrForObjectDetection"]) == RF_DETR_FAMILY
    assert declared_family("rf_detr", None) == RF_DETR_FAMILY
    assert declared_family("sam2", ["Sam2Model"]) == "sam2"


def a_connection(model_id: str = "Roboflow/rf-detr-seg-nano") -> InferenceConnection:
    return InferenceConnection(
        name="seg",
        connection_type=ConnectionType.LOCAL,
        model_id=model_id,
        model_revision=PINNED["Roboflow/rf-detr-seg-nano"][0],
        device="cpu",
        precision=Precision.FP32,
    )


def test_the_family_builds_its_own_runner() -> None:
    provider = RfDetrProvider()
    seg = provider.build(a_connection(), family=RF_DETR_SEG_FAMILY, workspace_root=Path("."))
    detect = provider.build(a_connection(), family=RF_DETR_FAMILY, workspace_root=Path("."))
    assert type(seg) is RfDetrSegmenter
    assert type(detect) is RfDetrDetector


def test_each_gate_refuses_the_other_head() -> None:
    seg = SimpleNamespace(architectures=["RfDetrForInstanceSegmentation"])
    detect = SimpleNamespace(architectures=["RfDetrForObjectDetection"])
    with pytest.raises(InferenceConnectionNotRunnable, match="segmentation checkpoint"):
        require_segmentation_checkpoint(detect, model_ref="m@r")
    with pytest.raises(InferenceConnectionNotRunnable, match="detection checkpoint"):
        require_detection_checkpoint(seg, model_ref="m@r")
    require_segmentation_checkpoint(seg, model_ref="m@r")


@pytest.mark.parametrize(
    ("family", "selection", "refused"),
    [
        (SEG, OutputSelection(task=Task.DETECT), UnsupportedTask),
        (SEG, OutputSelection(geometries=frozenset({GeometryType.POLYGON})), GeometryNotProduced),
        (SEG, OutputSelection(geometries=frozenset({GeometryType.BBOX})), GeometryNotProduced),
        (SEG, OutputSelection(prompt=ModelCapability.TEXT_DETECT), UnsupportedPrompt),
        (DETECTION, OutputSelection(task=Task.SEGMENT), UnsupportedTask),
        (
            DETECTION,
            OutputSelection(geometries=frozenset({GeometryType.MASK})),
            GeometryNotProduced,
        ),
    ],
)
def test_a_question_the_family_does_not_answer_is_refused_before_anything_is_built(
    family: ServedFamily, selection: OutputSelection, refused: type[Exception]
) -> None:
    with pytest.raises(refused):
        resolve_offers(family, selection, connection_name="seg")


def test_an_unnarrowed_run_asks_for_masks_by_class_list() -> None:
    resolved = resolve_offers(SEG, OutputSelection(), connection_name="seg")
    assert (resolved.prompt, resolved.produces, resolved.tasks) == (
        ModelCapability.CLASS_LIST,
        frozenset({GeometryType.MASK}),
        (Task.SEGMENT,),
    )


class _Unloadable(RfDetrSegmenter):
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


@pytest.mark.parametrize(
    "prompt",
    [TextPrompt(phrases=("cat",)), PointPrompt(positive=((1.0, 1.0),)), NoPrompt()],
    ids=["text", "points", "none"],
)
def test_the_runner_refuses_every_other_prompt_before_loading(prompt: Prompt) -> None:
    with pytest.raises(UnsupportedPrompt, match="a class list"):
        list(_Unloadable("m", "a" * 40, device="cpu", precision=None).predict(a_request(prompt)))


@pytest.mark.parametrize(
    "extra",
    [
        {"task": Task.DETECT},
        {"geometries": frozenset({GeometryType.POLYGON})},
        {"geometries": frozenset({GeometryType.BBOX})},
    ],
    ids=["detect", "polygon", "bbox"],
)
def test_the_runner_refuses_another_task_or_shape_before_loading(extra: dict[str, Any]) -> None:
    runner = _Unloadable("m", "a" * 40, device="cpu", precision=None)
    with pytest.raises((UnsupportedTask, GeometryNotProduced)):
        list(runner.predict(a_request(ClassListPrompt(classes=("cat",)), **extra)))


# --- selection and masks, on hand-written tensors ------------------------------

#: Index k is COCO category k; 0 and 12 are the head's ``N/A`` slots.
WANTED = {1: "person", 17: "cat"}
WIDTH, HEIGHT = 200, 120


def logits_of(queries: int, scored: dict[tuple[int, int], float]) -> Any:
    import torch

    logits = torch.full((queries, 91), -20.0)
    for (query, category), value in scored.items():
        logits[query, category] = value
    return logits


def full_size(*shapes: set[tuple[int, int]], width: int = WIDTH, height: int = HEIGHT) -> Any:
    """Mask logits already at the picture's size: +10 on each shape's pixels, -10 elsewhere."""
    import torch

    planes = torch.full((len(shapes), height, width), -10.0)
    for index, pixels in enumerate(shapes):
        for x, y in pixels:
            planes[index, y, x] = 10.0
    return planes


def regions_of(
    pairs: Sequence[tuple[int, int, float]], planes: Any, **extra: Any
) -> tuple[PredictedRegion, ...]:
    import torch

    height, width = extra.pop("size", (HEIGHT, WIDTH))
    return instance_regions(
        pairs,
        planes,
        wanted=extra.pop("wanted", WANTED),
        width=width,
        height=height,
        minimum_confidence=extra.pop("minimum_confidence", 0.3),
        torch=torch,
    )


RING = {(x, y) for x in range(20, 80) for y in range(10, 70)} - {
    (x, y) for x in range(35, 60) for y in range(25, 50)
}
"""A square with a square hole in it."""
BLOB = {(x, y) for x in range(150, 170) for y in range(90, 110)}
"""A piece of the same instance nowhere near the first."""
OVERLAP = {(x, y) for x in range(60, 120) for y in range(40, 100)}
"""A second instance whose top-left corner covers part of the ring."""


def test_unasked_categories_are_masked_out_before_the_top_k() -> None:
    """Every query scores a near-certain car; the weak cat on query 7 is still selected."""
    require_local_inference()
    import torch

    logits = logits_of(10, {(query, 3): 10.0 for query in range(10)} | {(7, 17): 1.0})
    pairs = selected_pairs(logits, wanted=WANTED, torch=torch)
    assert len(pairs) == 10
    assert pairs[0][:2] == (7, 17)
    assert pairs[0][2] == pytest.approx(torch.sigmoid(torch.tensor(1.0)).item())
    assert all(category in WANTED for _, category, _ in pairs)


def test_one_query_under_two_categories_is_two_pairs_and_ties_go_to_the_lower_query() -> None:
    require_local_inference()
    import torch

    logits = logits_of(4, {(2, 1): 3.0, (2, 17): 3.0, (0, 17): 3.0, (3, 1): 5.0})
    pairs = selected_pairs(logits, wanted=WANTED, torch=torch)
    assert [(query, category) for query, category, _ in pairs] == [(3, 1), (0, 17), (2, 1), (2, 17)]


def test_holes_and_separate_pieces_survive_into_the_rle_exactly() -> None:
    require_local_inference()

    (region,) = regions_of([(0, 17, 0.9)], full_size(RING | BLOB))

    assert isinstance(region.geometry, MaskGeometry)
    assert region.geometry.size == (HEIGHT, WIDTH)
    assert lit(region.geometry) == RING | BLOB
    assert (region.label, region.confidence) == ("cat", 0.9)


def test_overlapping_instances_stay_two_and_both_keep_the_shared_pixels() -> None:
    require_local_inference()

    first, second = regions_of([(1, 1, 0.9), (0, 1, 0.8)], full_size(RING, OVERLAP))

    assert lit(first.geometry) == OVERLAP
    assert lit(second.geometry) == RING
    shared = RING & OVERLAP
    assert shared and shared <= lit(first.geometry) & lit(second.geometry)


def test_the_same_query_under_two_categories_is_two_regions_with_one_mask() -> None:
    require_local_inference()

    person, cat = regions_of([(0, 1, 0.9), (0, 17, 0.7)], full_size(RING))

    assert (person.label, cat.label) == ("person", "cat")
    assert person.geometry == cat.geometry


def test_the_floor_is_inclusive_and_empty_unasked_or_non_finite_pairs_are_dropped() -> None:
    require_local_inference()

    kept = regions_of(
        [(0, 1, 0.3), (0, 1, 0.29999), (1, 1, 0.9), (0, 3, 0.95), (0, 0, 0.95), (0, 17, math.nan)],
        full_size(RING, set()),
    )

    assert [(region.label, region.confidence) for region in kept] == [("person", 0.3)]


def test_each_axis_is_inverted_by_its_own_side_of_a_non_square_picture() -> None:
    """A 30 x 30 mask over the squashed square, lifted to a 210 x 120 picture.

    A full-height band over source columns 10..19 must cover exactly columns
    70..139, and a full-width band over source rows 5..14 exactly rows 20..59. A
    swapped axis would scale columns by 4 and rows by 7.
    """
    require_local_inference()
    import torch

    planes = torch.full((2, 30, 30), -10.0)
    planes[0, :, 10:20] = 10.0
    planes[1, 5:15, :] = 10.0

    columns, rows = regions_of([(0, 1, 0.9), (1, 17, 0.8)], planes, size=(120, 210))

    assert columns.geometry.size == rows.geometry.size == (120, 210)
    assert lit(columns.geometry) == {(x, y) for x in range(70, 140) for y in range(120)}
    assert lit(rows.geometry) == {(x, y) for x in range(210) for y in range(20, 60)}


# --- the forward pass, with the real processor ----------------------------------


class _Model:
    """Answers the hand-written outputs whatever it is shown, and checks the input."""

    def __init__(self, logits: Any, masks: Any, side: int) -> None:
        self.logits, self.masks, self.side = logits, masks, side

    def __call__(self, **inputs: Any) -> Any:
        assert tuple(inputs["pixel_values"].shape) == (1, 3, self.side, self.side)
        return SimpleNamespace(
            logits=self.logits[None], pred_boxes=None, pred_masks=self.masks[None]
        )


def a_segmenter(model: Any, labels: dict[int, str] | None = None) -> RfDetrSegmenter:
    import transformers

    processor = transformers.RfDetrImageProcessor(size={"height": model.side, "width": model.side})
    head = {index: f"class{index}" for index in range(91)} | {
        0: "N/A",
        12: "N/A",
        1: "person",
        3: "car",
        17: "cat",
    }
    runner = RfDetrSegmenter("Roboflow/rf-detr-seg-nano", "a" * 40, device="cpu", precision=None)
    runner._loaded = (processor, model, "cpu", False, vocabulary(labels or head))
    return runner


def test_a_forward_pass_answers_masks_at_the_pictures_own_size() -> None:
    require_local_inference()

    logits = logits_of(3, {(0, 17): 2.0, (1, 3): 9.0, (2, 1): -3.0})
    segmenter = a_segmenter(_Model(logits, full_size(RING | BLOB, OVERLAP, RING), side=32))
    buffer = io.BytesIO()
    Image.new("RGB", (WIDTH, HEIGHT), (120, 30, 200)).save(buffer, format="PNG")
    request = a_request(ClassListPrompt(classes=("Cat",)), minimum_confidence=0.5)
    request = request.model_copy(
        update={
            "targets": (
                PredictionTarget(
                    asset_id=uuid4(), content=buffer.getvalue(), media_type="image/png"
                ),
            )
        }
    )

    (answer,) = list(segmenter.predict(request))

    (region,) = answer.regions
    assert region.label == "Cat"
    assert lit(region.geometry) == RING | BLOB
    assert answer.model_ref == f"Roboflow/rf-detr-seg-nano@{'a' * 40}"


def test_a_rotated_photograph_is_answered_in_the_frame_the_asset_was_measured_in(
    tmp_path: Path,
) -> None:
    """Orientation 6: a 32 x 24 file is a 24 x 32 asset, so its mask is 32 high."""
    require_local_inference()
    import torch

    path = write_exif_rotated_image(tmp_path / "turned.jpg", size=(32, 24))
    planes = torch.full((1, 32, 24), 10.0)
    segmenter = a_segmenter(_Model(logits_of(1, {(0, 1): 5.0}), planes, side=16))
    request = a_request(ClassListPrompt(classes=("person",))).model_copy(
        update={
            "targets": (
                PredictionTarget(
                    asset_id=uuid4(), content=path.read_bytes(), media_type="image/jpeg"
                ),
            )
        }
    )

    (answer,) = list(segmenter.predict(request))

    (region,) = answer.regions
    assert isinstance(region.geometry, MaskGeometry)
    assert region.geometry.size == (32, 24)


def _tiny_checkpoint(directory: Path) -> Path:
    """A randomly initialised ``RfDetrForInstanceSegmentation``, small enough for CI."""
    import transformers

    backbone = transformers.RfDetrDinov2Config(
        hidden_size=24,
        num_attention_heads=2,
        num_hidden_layers=4,
        mlp_ratio=4,
        patch_size=12,
        image_size=48,
        num_windows=1,
        out_features=["stage1", "stage2", "stage3", "stage4"],
        window_block_indexes=[0, 2],
        reshape_hidden_states=True,
    )
    config = transformers.RfDetrConfig(
        backbone_config=backbone,
        architectures=["RfDetrForInstanceSegmentation"],
        d_model=32,
        decoder_layers=1,
        decoder_ffn_dim=32,
        decoder_self_attention_heads=2,
        decoder_cross_attention_heads=2,
        num_queries=6,
        group_detr=1,
        num_feature_levels=1,
        projector_scale_factors=[1.0],
        id2label={index: f"class{index}" for index in range(91)},
    )
    import torch

    torch.manual_seed(0)
    transformers.RfDetrForInstanceSegmentation(config).save_pretrained(directory)
    transformers.RfDetrImageProcessor(size={"height": 48, "width": 48}).save_pretrained(directory)
    return directory


def test_a_real_checkpoint_loads_and_matches_the_librarys_own_post_processing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every category asked, so the selection is the library's and the masks must equal its."""
    require_local_inference()
    import torch
    import transformers

    from visionset.inference import rfdetr_provider

    checkpoint = _tiny_checkpoint(tmp_path / "seg")
    monkeypatch.setattr(rfdetr_provider, "require_safetensors_snapshot", lambda *_: None)
    seen: dict[str, Any] = {}
    forward = transformers.RfDetrForInstanceSegmentation.forward

    def spy(self: Any, *args: Any, **kwargs: Any) -> Any:
        seen["outputs"] = forward(self, *args, **kwargs)
        return seen["outputs"]

    monkeypatch.setattr(transformers.RfDetrForInstanceSegmentation, "forward", spy)
    image = io.BytesIO()
    Image.new("RGB", (40, 24), (90, 160, 30)).save(image, format="PNG")
    target = PredictionTarget(asset_id=uuid4(), content=image.getvalue(), media_type="image/png")
    classes = tuple(f"class{index}" for index in range(91))
    request = PredictionRequest(
        targets=(target,), prompt=ClassListPrompt(classes=classes), minimum_confidence=0.0
    )

    (answer,) = list(
        RfDetrSegmenter(str(checkpoint), "main", device="cpu", precision=None).predict(request)
    )

    processor = transformers.RfDetrImageProcessor.from_pretrained(str(checkpoint))
    (expected,) = processor.post_process_instance_segmentation(
        seen["outputs"], threshold=-1.0, target_sizes=[(24, 40)], return_binary_maps=True
    )
    assert len(answer.regions) >= 2
    assert [(region.label, round(region.confidence, 5)) for region in answer.regions] == [
        (f"class{one['label_id']}", round(one["score"], 5)) for one in expected["segments_info"]
    ]
    for region, binary in zip(answer.regions, expected["segmentation"], strict=True):
        assert isinstance(region.geometry, MaskGeometry)
        rows = reference_decode(region.geometry.counts, 24, 40)
        assert torch.equal(torch.tensor(rows, dtype=torch.bool), binary)

    with pytest.raises(InferenceConnectionNotRunnable, match="RfDetrForInstanceSegmentation"):
        list(RfDetrDetector(str(checkpoint), "main", device="cpu", precision=None).predict(request))


# --- proposed, accepted, released and exported ----------------------------------

ROOM = (32, 24)
"""The conformance fixture's picture: ``tests.fixtures.media.DEFAULT_IMAGE_SIZE``."""
CAT = LabelClass(name="cat", geometries=(GeometryType.MASK,))
DOG = LabelClass(name="dog", geometries=(GeometryType.MASK,))
CAT_PIXELS = {(x, y) for x in range(2, 16) for y in range(2, 16)} - {
    (x, y) for x in range(6, 10) for y in range(6, 10)
} | {(x, y) for x in range(26, 30) for y in range(18, 22)}
DOG_PIXELS = {(x, y) for x in range(12, 24) for y in range(8, 20)}


class _SegmenterPool:
    """Serves the segmentation family and runs a real :class:`RfDetrSegmenter`."""

    def __init__(self, runner: RfDetrSegmenter) -> None:
        self.runner = runner

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        return SEG

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> RfDetrSegmenter:
        return self.runner


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, images=1, classes=[CAT, DOG])
    yield fixture
    fixture.close()


def test_a_proposed_mask_is_accepted_released_and_exported_pixel_for_pixel(
    world: Fixture, tmp_path: Path
) -> None:
    require_local_inference()
    (asset_id,) = world.assets
    width, height = ROOM
    (asset,) = world.batches.assets(world.batch_id)
    assert (asset.width, asset.height) == ROOM
    assert CAT_PIXELS & DOG_PIXELS
    job = world.working()
    labels = {0: "N/A", 17: "cat", 18: "dog"}
    model = _Model(
        logits_of(2, {(0, 17): 4.0, (1, 18): 3.0}),
        full_size(CAT_PIXELS, DOG_PIXELS, width=width, height=height),
        side=16,
    )
    connection = InferenceConnectionService(world.workspace).create(
        "seg",
        connection_type=ConnectionType.HTTP,
        model_id="Roboflow/rf-detr-seg-nano",
        model_revision=PINNED["Roboflow/rf-detr-seg-nano"][0],
        endpoint_url="http://localhost:9",
    )

    proposed = propose(
        world.workspace,
        job_id=job.id,
        asset_id=asset_id,
        connection_id=connection.id,
        pool=_SegmenterPool(a_segmenter(model, labels)),  # type: ignore[arg-type]
    )

    by_class = {one.label_class: one for one in proposed.proposals}
    assert set(by_class) == {"cat", "dog"}
    accepted = ProposalService(world.workspace).accept(
        job.id, proposed.origin, list(by_class.values()), intent=AcceptIntent.REVIEWED
    )
    assert len(accepted.written) == 2
    stored = {one.label_class: one for one in world.annotations.for_asset(job.id, asset_id)}
    for one in stored.values():
        assert one.provenance == "model"
        assert one.inference == InferenceProvenance(
            model_id="Roboflow/rf-detr-seg-nano",
            model_revision=PINNED["Roboflow/rf-detr-seg-nano"][0],
            task=Task.SEGMENT,
            prompt=ModelCapability.CLASS_LIST,
            runtime="http",
            minimum_confidence=DEFAULT_MINIMUM_CONFIDENCE,
        )
    assert lit(stored["cat"].geometry) == CAT_PIXELS
    assert lit(stored["dog"].geometry) == DOG_PIXELS

    world.jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
    world.close_out(job)
    release = world.releases.publish(world.dataset_id, "v1")
    out = tmp_path / "coco"
    world.releases.export(release.id, CocoExporter(), out, allow_lossy=True)

    exported: dict[str, set[tuple[int, int]]] = {}
    for path in out.rglob("*.json"):
        document = json.loads(path.read_text())
        if not (isinstance(document, dict) and "annotations" in document):
            continue
        names = {one["id"]: one["name"] for one in document["categories"]}
        for item in document["annotations"]:
            rle = item["segmentation"]
            assert rle["size"] == [height, width]
            rows = reference_decode(rle["counts"], height, width)
            exported[names[item["category_id"]]] = {
                (x, y) for y in range(height) for x in range(width) if rows[y][x]
            }
    assert exported == {"cat": CAT_PIXELS, "dog": DOG_PIXELS}
