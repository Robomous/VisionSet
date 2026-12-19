"""UperNet semantic segmentation: what it declares and admits, how it reads logits, where it writes.

Nothing here downloads weights. Post-processing runs on hand-written logits; the
forward-pass cases drive the real ``SegformerImageProcessor`` with a model double,
and one builds a tiny randomly initialised ``UperNetForSemanticSegmentation`` and
reads it back through the real loader. Exported class maps are decoded by the
segmentation-PNG tests' own zlib decoder, not by Pillow.
"""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from tests.fixtures.local_inference import require_local_inference
from tests.fixtures.media import write_exif_rotated_image
from tests.formats.test_segmentation_png import _decode_grey_png
from tests.inference.test_rfdetr_segmentation import lit
from tests.kernel.test_annotation_conformance import Fixture

from visionset.formats.segmentation_png import (
    DESCRIPTOR_FILENAME,
    SegmentationPngExporter,
    SegmentationPngImporter,
)
from visionset.inference import DEFAULT_MINIMUM_CONFIDENCE, evidence, manifests, pre_label, propose
from visionset.inference import upernet_provider as upernet
from visionset.inference.families import declared_family
from visionset.inference.prelabel import OutputSelection, resolve_offers
from visionset.inference.upernet_provider import (
    CURATED,
    UPERNET_FAMILIES,
    UPERNET_FAMILY,
    ClassMapping,
    UperNetProvider,
    UperNetSegmenter,
    class_mapping,
    require_semantic_checkpoint,
    semantic_regions,
)
from visionset.kernel.domain import (
    AcceptIntent,
    AdmissionState,
    AnnotationReplacement,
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
    PredictionRequest,
    PredictionTarget,
    Prompt,
    ServedFamily,
    Task,
    TextPrompt,
    split_class_map,
)
from visionset.kernel.domain.raster_mask import mask_from_rows
from visionset.kernel.errors import (
    GeometryNotProduced,
    InferenceConnectionNotRunnable,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.services import InferenceConnectionService, ProposalService

FAMILY = UPERNET_FAMILIES[UPERNET_FAMILY]

PINNED = {
    "openmmlab/upernet-convnext-tiny": (
        "876ffc56b819a829448f7e81e9f8606deef6fb65",
        241053050,
        "cd55b1d36c6602d34f8cd300d7f788ea0fa5c3ed928e9ac98f353ecb31c7fa1d",
    ),
    "openmmlab/upernet-convnext-base": (
        "13a9c410ff779f25236a8d24802d2742e4694e9c",
        488514240,
        "f6df328bee3434ec3ed0ea14dc2288290e641173423c05682f2b923f9f2bb8cb",
    ),
}

NOT_CURATED = (
    "openmmlab/upernet-convnext-small",
    "openmmlab/upernet-convnext-large",
    "openmmlab/upernet-convnext-xlarge",
    "nvidia/segformer-b0-finetuned-ade-512-512",
    "facebook/mask2former-swin-tiny-ade-semantic",
    "tue-mps/ade20k_semantic_eomt_large_512",
)
"""Bin-only sizes, an uncurated size, and the candidates the admission review set aside."""


# --- declaration and admission -------------------------------------------------


def test_the_family_offers_semantic_masks_from_a_class_list_and_nothing_else() -> None:
    assert set(UperNetProvider.families) == {UPERNET_FAMILY}
    assert UPERNET_FAMILY == "upernet.UperNetForSemanticSegmentation"
    (offer,) = FAMILY.offers
    assert (offer.task, offer.prompt, offer.produces) == (
        Task.SEMANTIC,
        ModelCapability.CLASS_LIST,
        frozenset({GeometryType.MASK}),
    )


def test_it_curates_the_two_safetensors_sizes_at_their_commits_and_both_are_admitted() -> None:
    assert {entry.model_id: entry.model_revision for entry in CURATED} == {
        model_id: pinned[0] for model_id, pinned in PINNED.items()
    }
    assert not {entry.model_id for entry in CURATED} & set(NOT_CURATED)
    for entry in CURATED:
        assert entry.family == UPERNET_FAMILY
        assert entry.admission.state is AdmissionState.ADMITTED, entry.admission.reason


@pytest.mark.parametrize("model_id", sorted(PINNED))
def test_each_manifest_pins_the_published_weights_under_the_semantic_adapter(
    model_id: str,
) -> None:
    revision, size, digest = PINNED[model_id]
    manifest = manifests.manifest_for(model_id, revision)
    assert manifest is not None
    assert manifest.curated is True
    assert manifest.adapter.name == UPERNET_FAMILY
    assert [(offer.task, offer.prompt) for offer in manifest.offers] == [
        (Task.SEMANTIC, ModelCapability.CLASS_LIST)
    ]
    files = {one.path: one for one in manifest.files}
    assert set(files) == {"config.json", "preprocessor_config.json", "model.safetensors"}
    assert (files["model.safetensors"].size, files["model.safetensors"].sha256) == (size, digest)


def test_the_weights_licence_is_the_card_at_the_pinned_commit_and_the_data_is_a_caveat() -> None:
    model_id = "openmmlab/upernet-convnext-tiny"
    revision = PINNED[model_id][0]
    found = evidence.upernet_convnext(model_id, revision, "tiny")
    (card,) = found.weights_license
    assert (card.revision, card.license) == (revision, "MIT")
    assert card.source == f"https://huggingface.co/{model_id}/blob/{revision}/README.md"
    (backbone,) = found.base_model
    assert backbone.license == "MIT" and "ImageNet-1k" in backbone.note
    ade20k, imagenet = found.training_data
    for item in (ade20k, imagenet):
        assert item.note.startswith(evidence.LINEAGE_CAVEAT)
    assert "ADE20K" in ade20k.note and "trained models" in ade20k.note
    assert "ImageNet-1k" in imagenet.note
    assert evidence.TORCHVISION in found.runtime_dependencies


@pytest.mark.parametrize("size", ["small", "large", "xlarge", "Tiny"])
def test_the_evidence_builder_refuses_a_size_outside_the_two(size: str) -> None:
    with pytest.raises(ValueError, match="not a curated UperNet ConvNeXt size"):
        evidence.upernet_convnext("openmmlab/upernet-convnext-x", "0" * 40, size)


# --- which family a config is ----------------------------------------------------


def test_the_architecture_a_config_declares_picks_the_family() -> None:
    assert declared_family("upernet", ["UperNetForSemanticSegmentation"]) == UPERNET_FAMILY
    assert declared_family("upernet", None) == "upernet"
    assert declared_family("upernet", ["UperNetForSomethingElse"]) == "upernet"


def test_the_gate_refuses_another_architecture() -> None:
    with pytest.raises(InferenceConnectionNotRunnable, match="UperNetForSemanticSegmentation"):
        require_semantic_checkpoint(
            SimpleNamespace(architectures=["SegformerForSemanticSegmentation"]), model_ref="m@r"
        )
    require_semantic_checkpoint(
        SimpleNamespace(architectures=["UperNetForSemanticSegmentation"]), model_ref="m@r"
    )


def a_connection() -> InferenceConnection:
    return InferenceConnection(
        name="semantic",
        connection_type=ConnectionType.LOCAL,
        model_id="openmmlab/upernet-convnext-tiny",
        model_revision=PINNED["openmmlab/upernet-convnext-tiny"][0],
        device="cpu",
        precision=Precision.FP32,
    )


def test_the_family_builds_its_runner() -> None:
    provider = UperNetProvider()
    runner = provider.build(a_connection(), family=UPERNET_FAMILY, workspace_root=Path("."))
    assert type(runner) is UperNetSegmenter


@pytest.mark.parametrize(
    ("selection", "refused"),
    [
        (OutputSelection(task=Task.SEGMENT), UnsupportedTask),
        (OutputSelection(task=Task.DETECT), UnsupportedTask),
        (OutputSelection(task=Task.CLASSIFY), UnsupportedTask),
        (OutputSelection(geometries=frozenset({GeometryType.POLYGON})), GeometryNotProduced),
        (OutputSelection(geometries=frozenset({GeometryType.BBOX})), GeometryNotProduced),
        (OutputSelection(prompt=ModelCapability.TEXT_DETECT), UnsupportedPrompt),
        (OutputSelection(prompt=ModelCapability.UNPROMPTED), UnsupportedPrompt),
    ],
)
def test_a_question_the_family_does_not_answer_is_refused_before_anything_is_built(
    selection: OutputSelection, refused: type[Exception]
) -> None:
    with pytest.raises(refused):
        resolve_offers(FAMILY, selection, connection_name="semantic")


def test_an_unnarrowed_run_asks_for_semantic_masks_by_class_list() -> None:
    resolved = resolve_offers(FAMILY, OutputSelection(), connection_name="semantic")
    assert (resolved.prompt, resolved.produces, resolved.tasks) == (
        ModelCapability.CLASS_LIST,
        frozenset({GeometryType.MASK}),
        (Task.SEMANTIC,),
    )
    assert resolved.task_of(GeometryType.MASK) is Task.SEMANTIC


class _Unloadable(UperNetSegmenter):
    def _load(self) -> Any:
        raise AssertionError("a refusal must come before the model is loaded")


def png_of(width: int, height: int, colour: tuple[int, int, int] = (90, 160, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, format="PNG")
    return buffer.getvalue()


def a_request(prompt: Prompt, content: bytes | None = None, **extra: Any) -> PredictionRequest:
    return PredictionRequest(
        targets=(
            PredictionTarget(
                asset_id=uuid4(), content=content or png_of(8, 6), media_type="image/png"
            ),
        ),
        prompt=prompt,
        **extra,
    )


@pytest.mark.parametrize(
    "prompt",
    [TextPrompt(phrases=("wall",)), PointPrompt(positive=((1.0, 1.0),)), NoPrompt()],
    ids=["text", "points", "none"],
)
def test_the_runner_refuses_every_other_prompt_before_loading(prompt: Prompt) -> None:
    with pytest.raises(UnsupportedPrompt, match="a class list"):
        list(_Unloadable("m", "a" * 40, device="cpu", precision=None).predict(a_request(prompt)))


@pytest.mark.parametrize(
    "extra",
    [
        {"task": Task.SEGMENT},
        {"task": Task.DETECT},
        {"geometries": frozenset({GeometryType.POLYGON})},
        {"geometries": frozenset({GeometryType.BBOX})},
    ],
    ids=["segment", "detect", "polygon", "bbox"],
)
def test_the_runner_refuses_another_task_or_shape_before_loading(extra: dict[str, Any]) -> None:
    runner = _Unloadable("m", "a" * 40, device="cpu", precision=None)
    with pytest.raises((UnsupportedTask, GeometryNotProduced)):
        list(runner.predict(a_request(ClassListPrompt(classes=("wall",)), **extra)))


# --- the class mapping ------------------------------------------------------------

ADE = {0: "wall", 1: "building, edifice", 2: "sky", 3: "bed ", 4: "traffic light", 5: "person"}


def test_a_class_matches_after_casefolding_and_with_separators_read_as_spaces() -> None:
    mapping = class_mapping(("Traffic_Light", "BED", "unicorn"), ADE, model_ref="m@r")
    assert mapping == ClassMapping(labels=("Traffic_Light", "BED"), slot_of={4: 1, 3: 2})


def test_a_comma_separated_label_answers_to_each_of_its_names() -> None:
    assert class_mapping(("edifice",), ADE, model_ref="m@r").slot_of == {1: 1}
    assert class_mapping(("building",), ADE, model_ref="m@r").slot_of == {1: 1}
    assert class_mapping(("building, edifice",), ADE, model_ref="m@r").slot_of == {1: 1}


def test_the_first_class_to_claim_a_category_keeps_it() -> None:
    mapping = class_mapping(("person", "Person", "wall"), ADE, model_ref="m@r")
    assert mapping == ClassMapping(labels=("person", "wall"), slot_of={5: 1, 0: 2})


def test_one_class_claims_every_category_that_names_it() -> None:
    labels = {0: "plant, flora", 1: "flower", 2: "potted plant, plant"}
    mapping = class_mapping(("plant",), labels, model_ref="m@r")
    assert mapping == ClassMapping(labels=("plant",), slot_of={0: 1, 2: 1})


def test_a_schema_naming_no_category_is_refused() -> None:
    with pytest.raises(UnsupportedPrompt, match="none of 'unicorn', 'griffin'"):
        class_mapping(("unicorn", "griffin"), ADE, model_ref="m@r")


# --- logits to masks, on hand-written tensors -------------------------------------


def reference_owner(logits: Any, mapping: ClassMapping, height: int, width: int) -> Any:
    """What ``transformers`` post-processing labels each pixel, as schema slots."""
    import torch

    resized = torch.nn.functional.interpolate(
        logits[None].float(), size=(height, width), mode="bilinear", align_corners=False
    )[0]
    lookup = torch.zeros(logits.shape[0], dtype=torch.long)
    for index, slot in mapping.slot_of.items():
        lookup[index] = slot
    return lookup[resized.argmax(dim=0)]


def owner_of(regions: Any, mapping: ClassMapping, height: int, width: int) -> list[list[int]]:
    owner = [[0] * width for _ in range(height)]
    for region in regions:
        assert isinstance(region.geometry, MaskGeometry)
        assert region.geometry.size == (height, width)
        slot = mapping.labels.index(region.label) + 1
        for x, y in lit(region.geometry):
            assert owner[y][x] == 0, "two masks own one pixel"
            owner[y][x] = slot
    return owner


@pytest.mark.parametrize(("height", "width"), [(37, 53), (5, 9), (24, 32), (64, 12)])
def test_the_logits_are_upsampled_to_the_native_size_before_the_argmax(
    height: int, width: int
) -> None:
    require_local_inference()
    import torch

    torch.manual_seed(height * width)
    logits = torch.randn(6, 16, 16) * 3
    mapping = class_mapping(("wall", "sky", "person"), ADE, model_ref="m@r")

    regions = semantic_regions(
        logits, mapping=mapping, width=width, height=height, minimum_confidence=0.0, torch=torch
    )

    expected = reference_owner(logits, mapping, height, width).tolist()
    assert owner_of(regions, mapping, height, width) == expected
    assert [region.label for region in regions] == [
        label for slot, label in enumerate(mapping.labels, 1) if any(slot in r for r in expected)
    ]


def test_banding_a_large_picture_does_not_change_one_pixel(monkeypatch: pytest.MonkeyPatch) -> None:
    require_local_inference()
    import torch

    torch.manual_seed(7)
    logits = torch.randn(6, 16, 16) * 3
    mapping = class_mapping(("wall", "sky", "person", "bed"), ADE, model_ref="m@r")
    whole = semantic_regions(
        logits, mapping=mapping, width=50, height=41, minimum_confidence=0.0, torch=torch
    )
    monkeypatch.setattr(upernet, "BAND_ELEMENTS", 6 * 50 * 3)
    banded = semantic_regions(
        logits, mapping=mapping, width=50, height=41, minimum_confidence=0.0, torch=torch
    )
    assert [(one.label, one.geometry) for one in banded] == [
        (one.label, one.geometry) for one in whole
    ]
    for one, other in zip(banded, whole, strict=True):
        assert one.confidence == pytest.approx(other.confidence, abs=1e-6)


def planes(height: int, width: int, regions: dict[int, set[tuple[int, int]]], *, base: int) -> Any:
    """``[6, height, width]`` logits: category ``base`` everywhere, each region's own where set."""
    import torch

    logits = torch.zeros(6, height, width)
    logits[base] = 5.0
    for category, pixels in regions.items():
        for x, y in pixels:
            logits[category, y, x] = 10.0
    return logits


H, W = 24, 32
SKY = {(x, y) for x in range(26, 32) for y in range(0, 4)}
PERSON = {(x, y) for x in range(10, 18) for y in range(8, 20)} - {(13, 12), (14, 12)}
WALL = {(x, y) for x in range(W) for y in range(H)} - SKY - PERSON


def test_masks_are_exclusive_and_a_pixel_no_class_claims_stays_unlabeled() -> None:
    """Sky wins its corner, wall is second there; the corner is not handed to wall."""
    require_local_inference()
    import torch

    logits = planes(H, W, {2: SKY, 5: PERSON}, base=0)
    mapping = class_mapping(("person", "wall"), ADE, model_ref="m@r")

    regions = semantic_regions(
        logits, mapping=mapping, width=W, height=H, minimum_confidence=0.0, torch=torch
    )

    by_label = {region.label: lit(region.geometry) for region in regions}
    assert [region.label for region in regions] == ["person", "wall"]
    assert by_label == {"person": PERSON, "wall": WALL}
    assert not (by_label["person"] | by_label["wall"]) & SKY


def test_the_masks_are_the_class_map_split_by_the_domain() -> None:
    require_local_inference()
    import torch

    logits = planes(H, W, {2: SKY, 5: PERSON}, base=0)
    mapping = class_mapping(("person", "wall", "sky"), ADE, model_ref="m@r")
    regions = semantic_regions(
        logits, mapping=mapping, width=W, height=H, minimum_confidence=0.0, torch=torch
    )
    values = [cell for row in owner_of(regions, mapping, H, W) for cell in row]
    split = split_class_map(values, height=H, width=W, ignore={0})
    assert [region.geometry for region in regions] == [split[slot] for slot in sorted(split)]


def test_confidence_is_the_mean_top_probability_and_the_floor_is_inclusive() -> None:
    require_local_inference()
    import math

    import torch

    logits = planes(H, W, {5: PERSON}, base=0)
    mapping = class_mapping(("person", "wall"), ADE, model_ref="m@r")
    every = semantic_regions(
        logits, mapping=mapping, width=W, height=H, minimum_confidence=0.0, torch=torch
    )
    person = next(region for region in every if region.label == "person")
    # Inside the person, logit 10 against one 5 and four 0s.
    expected = 1.0 / (1.0 + math.exp(-5.0) + 4 * math.exp(-10.0))
    assert person.confidence == pytest.approx(expected, abs=1e-6)

    kept = semantic_regions(
        logits,
        mapping=mapping,
        width=W,
        height=H,
        minimum_confidence=person.confidence,
        torch=torch,
    )
    assert "person" in {region.label for region in kept}
    above = semantic_regions(
        logits, mapping=mapping, width=W, height=H, minimum_confidence=0.9999, torch=torch
    )
    assert above == ()


# --- the forward pass, with the real processor ------------------------------------


class _Model:
    """Answers the hand-written logits whatever it is shown, and checks the input."""

    def __init__(self, logits: Any, side: int) -> None:
        self.logits, self.side = logits, side

    def __call__(self, **inputs: Any) -> Any:
        assert tuple(inputs["pixel_values"].shape) == (1, 3, self.side, self.side)
        return SimpleNamespace(logits=self.logits[None])


def a_segmenter(model: _Model, labels: dict[int, str] | None = None) -> UperNetSegmenter:
    import transformers

    processor = transformers.SegformerImageProcessor(
        size={"height": model.side, "width": model.side}
    )
    runner = UperNetSegmenter(
        "openmmlab/upernet-convnext-tiny", "a" * 40, device="cpu", precision=None
    )
    runner._loaded = (processor, model, "cpu", False, labels or ADE)
    return runner


def test_a_forward_pass_answers_masks_at_the_pictures_own_size() -> None:
    require_local_inference()

    segmenter = a_segmenter(_Model(planes(H, W, {2: SKY, 5: PERSON}, base=0), side=16))
    request = a_request(ClassListPrompt(classes=("Person", "WALL")), content=png_of(W, H))

    (answer,) = list(segmenter.predict(request))

    assert {region.label: lit(region.geometry) for region in answer.regions} == {
        "Person": PERSON,
        "WALL": WALL,
    }
    assert answer.model_ref == f"openmmlab/upernet-convnext-tiny@{'a' * 40}"


def test_a_rotated_photograph_is_answered_in_the_frame_the_asset_was_measured_in(
    tmp_path: Path,
) -> None:
    """Orientation 6: a 32 x 24 file is a 24 x 32 asset, so its mask is 32 high."""
    require_local_inference()
    import torch

    path = write_exif_rotated_image(tmp_path / "turned.jpg", size=(32, 24))
    segmenter = a_segmenter(_Model(torch.zeros(6, 16, 16), side=16))
    request = a_request(ClassListPrompt(classes=("wall",)), content=path.read_bytes())

    (answer,) = list(segmenter.predict(request))

    (region,) = answer.regions
    assert isinstance(region.geometry, MaskGeometry)
    assert region.geometry.size == (32, 24)


def _tiny_checkpoint(directory: Path, architectures: list[str]) -> Path:
    """A randomly initialised ``UperNetForSemanticSegmentation``, small enough for CI."""
    import torch
    import transformers

    backbone = transformers.ConvNextConfig(
        hidden_sizes=[8, 16, 24, 32],
        depths=[1, 1, 1, 1],
        out_features=["stage1", "stage2", "stage3", "stage4"],
    )
    config = transformers.UperNetConfig(
        backbone_config=backbone,
        hidden_size=16,
        use_auxiliary_head=False,
        id2label={index: f"class{index}" for index in range(5)},
    )
    torch.manual_seed(0)
    transformers.UperNetForSemanticSegmentation(config).save_pretrained(directory)
    transformers.SegformerImageProcessor(size={"height": 32, "width": 32}).save_pretrained(
        directory
    )
    written = json.loads((directory / "config.json").read_text())
    written["architectures"] = architectures
    (directory / "config.json").write_text(json.dumps(written))
    return directory


def test_a_real_checkpoint_loads_and_matches_the_librarys_own_post_processing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every category asked, so every pixel is owned and must carry the library's label."""
    require_local_inference()
    import torch
    import transformers

    checkpoint = _tiny_checkpoint(tmp_path / "upernet", ["UperNetForSemanticSegmentation"])
    monkeypatch.setattr(upernet, "require_safetensors_snapshot", lambda *_: None)
    seen: dict[str, Any] = {}
    forward = transformers.UperNetForSemanticSegmentation.forward

    def spy(self: Any, *args: Any, **kwargs: Any) -> Any:
        seen["outputs"] = forward(self, *args, **kwargs)
        return seen["outputs"]

    monkeypatch.setattr(transformers.UperNetForSemanticSegmentation, "forward", spy)
    request = a_request(
        ClassListPrompt(classes=tuple(f"class{index}" for index in range(5))),
        content=png_of(40, 24, (200, 40, 120)),
    )

    (answer,) = list(
        UperNetSegmenter(str(checkpoint), "main", device="cpu", precision=None).predict(request)
    )

    processor = transformers.SegformerImageProcessor.from_pretrained(str(checkpoint))
    (expected,) = processor.post_process_semantic_segmentation(
        seen["outputs"], target_sizes=[(24, 40)]
    )
    owner = torch.full((24, 40), -1)
    for region in answer.regions:
        for x, y in lit(region.geometry):
            assert owner[y, x] == -1
            owner[y, x] = int(region.label.removeprefix("class"))
    assert torch.equal(owner, expected)

    wrong = _tiny_checkpoint(tmp_path / "wrong", ["SegformerForSemanticSegmentation"])
    with pytest.raises(InferenceConnectionNotRunnable, match="UperNetForSemanticSegmentation"):
        list(UperNetSegmenter(str(wrong), "main", device="cpu", precision=None).predict(request))


# --- proposed, accepted, corrected, released, exported and read back --------------

ROOM = (32, 24)
"""The conformance fixture's picture: ``tests.fixtures.media.DEFAULT_IMAGE_SIZE``."""
FLOOR = LabelClass(name="Floor", geometries=(GeometryType.MASK,))
WALL_CLASS = LabelClass(name="wall", geometries=(GeometryType.MASK,))
PERSON_CLASS = LabelClass(name="person", geometries=(GeometryType.MASK,))
TREE = LabelClass(name="tree", geometries=(GeometryType.MASK,))
LABELS = {0: "wall", 1: "floor", 2: "sky", 3: "person"}
FLOOR_PIXELS = {(x, y) for x in range(W) for y in range(10, H)} - PERSON
WALL_PIXELS = {(x, y) for x in range(W) for y in range(10)} - PERSON - SKY


class _Pool:
    """Serves the UperNet family and runs a real :class:`UperNetSegmenter`."""

    def __init__(self, runner: UperNetSegmenter) -> None:
        self.runner = runner

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        return FAMILY

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> UperNetSegmenter:
        return self.runner


def room_logits() -> Any:
    import torch

    logits = torch.zeros(4, H, W)
    logits[0, :10, :] = 5.0
    logits[1, 10:, :] = 5.0
    for category, pixels in {2: SKY, 3: PERSON}.items():
        for x, y in pixels:
            logits[category, y, x] = 10.0
    return logits


def room_runner() -> UperNetSegmenter:
    return a_segmenter(_Model(room_logits(), side=16), LABELS)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, images=2, classes=[FLOOR, WALL_CLASS, PERSON_CLASS, TREE])
    yield fixture
    fixture.close()


def a_stored_connection(world: Fixture) -> InferenceConnection:
    return InferenceConnectionService(world.workspace).create(
        "semantic",
        connection_type=ConnectionType.HTTP,
        model_id="openmmlab/upernet-convnext-tiny",
        model_revision=PINNED["openmmlab/upernet-convnext-tiny"][0],
        endpoint_url="http://localhost:9",
    )


def rows_of(pixels: set[tuple[int, int]]) -> list[bytes]:
    width, height = ROOM
    return [bytes(1 if (x, y) in pixels else 0 for x in range(width)) for y in range(height)]


def test_semantic_masks_are_proposed_corrected_released_and_exported_as_a_class_map(
    world: Fixture, tmp_path: Path
) -> None:
    require_local_inference()
    first, second = world.assets
    assert (world.batches.assets(world.batch_id)[0].width, ROOM[1]) == ROOM
    job = world.working()
    connection = a_stored_connection(world)

    proposed = propose(
        world.workspace,
        job_id=job.id,
        asset_id=first,
        connection_id=connection.id,
        pool=_Pool(room_runner()),  # type: ignore[arg-type]
    )

    assert proposed.origin.prompt is ModelCapability.CLASS_LIST
    assert [one.label_class for one in proposed.proposals] == ["Floor", "wall", "person"]
    assert {one.task for one in proposed.proposals} == {Task.SEMANTIC}
    accepted = ProposalService(world.workspace).accept(
        job.id, proposed.origin, list(proposed.proposals), intent=AcceptIntent.REVIEWED
    )
    assert len(accepted.written) == 3
    stored = {one.label_class: one for one in world.annotations.for_asset(job.id, first)}
    for one in stored.values():
        assert one.provenance == "model"
        assert one.inference == InferenceProvenance(
            model_id="openmmlab/upernet-convnext-tiny",
            model_revision=PINNED["openmmlab/upernet-convnext-tiny"][0],
            task=Task.SEMANTIC,
            prompt=ModelCapability.CLASS_LIST,
            runtime="http",
            minimum_confidence=DEFAULT_MINIMUM_CONFIDENCE,
        )
    assert {name: lit(one.geometry) for name, one in stored.items()} == {
        "Floor": FLOOR_PIXELS,
        "wall": WALL_PIXELS,
        "person": PERSON,
    }

    # A correction through the ordinary edit path: a hole cut in the person, and a
    # strip painted over the wall, which this path does not take away from the wall.
    hole = {(x, y) for x in range(11, 14) for y in range(14, 17)}
    strip = {(x, y) for x in range(10, 18) for y in range(6, 8)}
    corrected = (PERSON - hole) | strip
    person = stored["person"]
    (edited,) = world.annotations.update(
        job.id,
        [
            AnnotationReplacement(
                id=person.id,
                label_class="person",
                geometry=mask_from_rows(rows_of(corrected)),
                provenance=person.provenance,
            )
        ],
    )
    assert lit(edited.geometry) == corrected
    assert edited.inference == person.inference

    outcome = pre_label(
        world.workspace,
        job_id=job.id,
        connection_id=connection.id,
        pool=_Pool(room_runner()),  # type: ignore[arg-type]
    )
    assert (outcome.assets_labeled, outcome.annotations_written) == (1, 3)
    assert {one.label_class for one in world.annotations.for_asset(job.id, second)} == {
        "Floor",
        "wall",
        "person",
    }
    assert lit(world.annotations.get(person.id).geometry) == corrected

    for asset_id in (first, second):
        world.jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
    world.close_out(job)
    release = world.releases.publish(world.dataset_id, "v1")
    out = tmp_path / "segmentation"
    world.releases.export(release.id, SegmentationPngExporter(), out, allow_lossy=True)

    descriptor = json.loads((out / DESCRIPTOR_FILENAME).read_text())
    assert descriptor["classes"] == {"1": "Floor", "2": "wall", "3": "person", "4": "tree"}
    assert (descriptor["background"], descriptor["ignore"]) == ([0], [])
    (overlap,) = descriptor["visionset"]["overlaps"]
    assert (overlap["pixels"], overlap["classes"]) == (len(strip), ["wall", "person"])

    width, height = ROOM
    expected_first = {}
    for y in range(height):
        for x in range(width):
            pixel = (x, y)
            if pixel in FLOOR_PIXELS:
                expected_first[pixel] = 1
            elif pixel in WALL_PIXELS:
                expected_first[pixel] = 2
            elif pixel in corrected:
                expected_first[pixel] = 3
            else:
                expected_first[pixel] = 0
    maps = {}
    for mask in sorted(out.rglob("masks/**/*.png")):
        (size, values) = _decode_grey_png(mask.read_bytes())
        assert size == (width, height)
        maps[mask.relative_to(out).as_posix()] = {
            (x, y): values[y * width + x] for y in range(height) for x in range(width)
        }
    assert maps[overlap["mask"]] == expected_first
    (other,) = (grid for name, grid in maps.items() if name != overlap["mask"])
    assert {pixel for pixel, value in other.items() if value == 0} == SKY
    assert {pixel for pixel, value in expected_first.items() if value == 0} == SKY | hole

    read = SegmentationPngImporter().read(out)
    assert [one.name for one in read.classes] == ["Floor", "wall", "person", "tree"]
    ids = {name: int(key) for key, name in descriptor["classes"].items()}
    assert len(read.images) == 2
    for image in read.images:
        assert (image.width, image.height) == ROOM
        grid = maps[f"masks/{image.path.parent.name}/{image.path.stem}.png"]
        assert {
            label.class_name: lit(label.geometry)
            for label in image.labels
            if isinstance(label.geometry, MaskGeometry)
        } == {
            name: {pixel for pixel, value in grid.items() if value == ids[name]}
            for name in ("Floor", "wall", "person")
        }


def test_a_stopped_run_writes_nothing_past_the_asset_it_stopped_at(world: Fixture) -> None:
    require_local_inference()
    job = world.working()
    connection = a_stored_connection(world)
    done: list[int] = []

    outcome = pre_label(
        world.workspace,
        job_id=job.id,
        connection_id=connection.id,
        on_progress=lambda finished, _total: done.append(finished),
        should_stop=lambda: bool(done) and done[-1] >= 1,
        pool=_Pool(room_runner()),  # type: ignore[arg-type]
    )

    assert outcome.stopped_early is True
    assert outcome.assets_labeled == 1
    labeled = [
        asset_id for asset_id in world.assets if world.annotations.for_asset(job.id, asset_id)
    ]
    assert len(labeled) == 1


def test_a_replacing_run_leaves_a_reviewed_frame_alone(world: Fixture) -> None:
    require_local_inference()
    first, second = world.assets
    job = world.working()
    connection = a_stored_connection(world)
    proposed = propose(
        world.workspace,
        job_id=job.id,
        asset_id=first,
        connection_id=connection.id,
        pool=_Pool(room_runner()),  # type: ignore[arg-type]
    )
    ProposalService(world.workspace).accept(
        job.id, proposed.origin, list(proposed.proposals), intent=AcceptIntent.REVIEWED
    )
    before = world.annotations.for_asset(job.id, first)
    pre_label(
        world.workspace,
        job_id=job.id,
        connection_id=connection.id,
        pool=_Pool(room_runner()),  # type: ignore[arg-type]
    )

    replaced = pre_label(
        world.workspace,
        job_id=job.id,
        connection_id=connection.id,
        replace_model_labels=True,
        pool=_Pool(room_runner()),  # type: ignore[arg-type]
    )

    assert (replaced.assets_considered, replaced.annotations_replaced) == (1, 3)
    assert world.annotations.for_asset(job.id, first) == before
    assert len(world.annotations.for_asset(job.id, second)) == 3
