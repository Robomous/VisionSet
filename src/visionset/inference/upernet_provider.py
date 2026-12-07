# usage: from visionset.inference import UperNetProvider
"""A ``ModelProvider`` that runs UperNet semantic segmenters in this process.

**Closed set, one owner per pixel.** An UperNet ADE20K checkpoint labels every
pixel with one of the 150 categories its head was trained on, so it is asked with
a :class:`~visionset.kernel.domain.ClassListPrompt` and answers ``semantic``: at
most one native-resolution mask per asked class, and no two masks share a pixel.
No instance is told apart, no polygon and no box is derived.

**The class mapping is explicit.** A model category's names are its whole label
and, where the label holds commas, each comma-separated part. A schema class
claims every category one of whose names equals it after
:func:`~visionset.inference.names.normalized` (casefold, ``_`` and ``-`` read as
spaces, whitespace collapsed); nothing else matches. A category claimed by two
schema classes goes to the one the schema lists first. A region is labelled with
the class name as the schema spells it.

**Unclaimed pixels stay unlabeled.** The argmax runs over every category the head
knows, never only the asked ones, so a pixel whose best category no schema class
claims belongs to no mask: it is never handed to the nearest asked class.

**Logits are upsampled, never labels.** The logits the model returns, at its
processed square, are resized bilinearly (``align_corners=False``) to the
picture's own height and width and the argmax is taken there, as the
``transformers`` semantic post-processing does; each axis scales on its own,
undoing the square resize. The resize runs in bands of rows so a large picture
does not hold every category's full-size logits at once. A region's confidence is
the mean, over its pixels, of the softmax probability of each pixel's top
category; a region under the floor is dropped and its pixels stay unlabeled.
Regions come in schema order.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Final

from PIL import Image, ImageOps

from visionset.inference import _device, _fp16, _memory, evidence
from visionset.inference._extra import imported
from visionset.inference.availability import require_safetensors_snapshot
from visionset.inference.families import architecture_family
from visionset.inference.hub_cache import hub_cache_dir
from visionset.inference.names import normalized
from visionset.inference.rfdetr_provider import mask_of
from visionset.inference.weights import HuggingFaceWeights, not_cached
from visionset.kernel.domain import (
    AssetPrediction,
    ClassListPrompt,
    CuratedModel,
    DownloadSize,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    PredictedRegion,
    PredictionRequest,
    PredictionTarget,
    ServedCapability,
    ServedFamily,
    Task,
    WeightsCache,
)
from visionset.kernel.domain.rle import MaskEncodingError, check_mask_size
from visionset.kernel.errors import (
    GeometryNotProduced,
    InferenceConnectionNotRunnable,
    UnsupportedPrompt,
    UnsupportedTask,
)

UPERNET_MODEL_TYPE: Final = "upernet"

SEMANTIC_ARCHITECTURE: Final = "UperNetForSemanticSegmentation"

UPERNET_FAMILY: Final = architecture_family(UPERNET_MODEL_TYPE, SEMANTIC_ARCHITECTURE)

BAND_ELEMENTS: Final = 1 << 25
"""How many upsampled logits one band of rows may hold, across every category."""


@dataclass(frozen=True, slots=True)
class ClassMapping:
    """Which schema class each claimed model category answers as.

    ``labels`` are the schema classes that claimed at least one category, in
    schema order; ``slot_of`` maps a category index to its class's 1-based
    position in ``labels``. Slot ``0`` is unlabeled.
    """

    labels: tuple[str, ...]
    slot_of: Mapping[int, int]


def category_names(label: str) -> frozenset[str]:
    """Every normalized name a model category answers to: the label and its comma parts."""
    parts = {normalized(label), *(normalized(part) for part in label.split(","))}
    return frozenset(part for part in parts if part)


def class_mapping(
    classes: Sequence[str], id2label: Mapping[int, str], *, model_ref: str
) -> ClassMapping:
    """The explicit mapping from the model's categories to the asked schema classes.

    Raises:
        UnsupportedPrompt: no class names a category this model knows.
    """
    names = {int(index): category_names(label) for index, label in id2label.items()}
    claimed: dict[int, str] = {}
    for name in classes:
        key = normalized(name)
        for index in sorted(names):
            if key and key in names[index]:
                claimed.setdefault(index, name)
    labels = tuple(name for name in dict.fromkeys(classes) if name in claimed.values())
    if not labels:
        examples = ", ".join(repr(id2label[index]) for index in sorted(names)[:3])
        rename = f"name a class after one of them (for example {examples}), or " if names else ""
        raise UnsupportedPrompt(
            f"{model_ref} knows only the {len(names)} categories its checkpoint names, and "
            f"none of {', '.join(repr(name) for name in classes)} is one of them; {rename}"
            "use a connection whose model knows these classes"
        )
    slot = {label: position for position, label in enumerate(labels, start=1)}
    return ClassMapping(
        labels=labels, slot_of={index: slot[name] for index, name in claimed.items()}
    )


def interpolation_weights(size_out: int, size_in: int, *, torch: Any, device: Any) -> Any:
    """``[size_out, size_in]`` bilinear weights, ``align_corners=False``, as ``interpolate``."""
    scale = size_in / size_out
    centres = torch.arange(size_out, device=device, dtype=torch.float64) + 0.5
    source = (centres * scale - 0.5).clamp(min=0.0)
    low = source.floor().long().clamp(max=size_in - 1)
    high = (low + 1).clamp(max=size_in - 1)
    upper = (source - low).to(torch.float32)
    weights = torch.zeros(size_out, size_in, device=device, dtype=torch.float32)
    rows = torch.arange(size_out, device=device)
    weights.index_put_((rows, low), 1.0 - upper, accumulate=True)
    weights.index_put_((rows, high), upper, accumulate=True)
    return weights


def semantic_regions(
    logits: Any,
    *,
    mapping: ClassMapping,
    width: int,
    height: int,
    minimum_confidence: float,
    torch: Any,
) -> tuple[PredictedRegion, ...]:
    """One picture's ``[categories, h, w]`` logits as exclusive masks at ``height`` x ``width``."""
    logits = logits.float()
    categories, rows_in, columns_in = logits.shape
    device = logits.device
    lookup = torch.zeros(categories, dtype=torch.long, device=device)
    for index, slot in mapping.slot_of.items():
        lookup[index] = slot
    slots = len(mapping.labels) + 1
    down = interpolation_weights(height, rows_in, torch=torch, device=device)
    across = interpolation_weights(width, columns_in, torch=torch, device=device).t()
    owner = torch.empty((height, width), dtype=torch.long, device=device)
    total = torch.zeros(slots, dtype=torch.float64, device=device)
    count = torch.zeros(slots, dtype=torch.long, device=device)
    band = max(1, BAND_ELEMENTS // (categories * width))
    for top in range(0, height, band):
        upsampled = torch.matmul(torch.matmul(down[top : top + band], logits), across)
        best, winner = upsampled.max(dim=0)
        probability = 1.0 / torch.exp(upsampled - best).sum(dim=0)
        owned = lookup[winner]
        owner[top : top + band] = owned
        flat = owned.flatten()
        total += torch.bincount(flat, weights=probability.flatten().double(), minlength=slots)
        count += torch.bincount(flat, minlength=slots)
    regions = []
    for slot, label in enumerate(mapping.labels, start=1):
        pixels = int(count[slot])
        if not pixels:
            continue
        confidence = float(total[slot]) / pixels
        if not math.isfinite(confidence) or confidence < minimum_confidence:
            continue
        mask = mask_of(owner == slot, torch=torch)
        if mask is None:
            continue
        regions.append(
            PredictedRegion(label=label, confidence=min(1.0, max(0.0, confidence)), geometry=mask)
        )
    return tuple(regions)


def require_semantic_checkpoint(config: Any, *, model_ref: str) -> None:
    """Refuse a checkpoint that is not the UperNet semantic-segmentation architecture.

    Raises:
        InferenceConnectionNotRunnable: the config declares another architecture.
    """
    declared = tuple(getattr(config, "architectures", None) or ())
    if SEMANTIC_ARCHITECTURE not in declared:
        raise InferenceConnectionNotRunnable(
            f"{model_ref} declares {', '.join(declared) or 'no architecture'}; this connection's "
            f"family runs {SEMANTIC_ARCHITECTURE} checkpoints only. Point the connection at an "
            "UperNet semantic segmentation checkpoint"
        )


class UperNetSegmenter:
    """Loads one UperNet semantic segmenter, once, here, in this process.

    Not thread safe, for the reason :class:`LocalTransformersProvider` gives.
    """

    def __init__(
        self,
        model_id: str,
        model_revision: str,
        *,
        device: str,
        precision: str | None,
        connection_name: str = "",
    ) -> None:
        self._model_id = model_id
        self._model_revision = model_revision
        self._device = device
        self._precision = precision
        self._connection_name = connection_name
        self._loaded: tuple[Any, Any, str, bool, dict[int, str]] | None = None

    @property
    def model_ref(self) -> str:
        return f"{self._model_id}@{self._model_revision}"

    def _ready(self) -> tuple[Any, Any, str, bool, dict[int, str]]:
        if self._loaded is None:
            self._loaded = self._load()
        return self._loaded

    def _load(self) -> tuple[Any, Any, str, bool, dict[int, str]]:
        torch = imported("torch")
        transformers = imported("transformers")
        device, half = _device.resolved(
            torch,
            device=self._device,
            precision=self._precision,
            connection_name=self._connection_name,
        )
        common = {
            "revision": self._model_revision,
            "cache_dir": str(hub_cache_dir()),
            "local_files_only": True,
        }
        require_safetensors_snapshot(self._model_id, self._model_revision)
        try:
            config = transformers.AutoConfig.from_pretrained(self._model_id, **common)
            require_semantic_checkpoint(config, model_ref=self.model_ref)
            with _memory.translated(torch, device=device, model_ref=self.model_ref):
                processor = transformers.AutoImageProcessor.from_pretrained(
                    self._model_id, **common
                )
                model = transformers.AutoModelForSemanticSegmentation.from_pretrained(
                    self._model_id,
                    config=config,
                    dtype=torch.float16 if half else torch.float32,
                    use_safetensors=True,
                    **common,
                )
                labels = {int(index): str(label) for index, label in model.config.id2label.items()}
                return processor, model.to(device).eval(), device, half, labels
        except PermissionError:
            raise
        except OSError as exc:
            raise not_cached(self._connection_name, self.model_ref, exc) from exc

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        """Exclusive masks for the asked classes this model knows, one answer per target.

        Raises:
            UnsupportedPrompt: the request asks with words, points or nothing, or
                names no class among the model's categories.
            UnsupportedTask: the request names a task other than semantic.
            GeometryNotProduced: the request asks for shapes and a mask is not
                one, or the picture is larger than a mask can be.
            InferenceConnectionNotRunnable: the checkpoint is not the UperNet
                semantic-segmentation architecture.
            InferenceConnectionNotSetUp: its files are missing from the Hub cache.
            LocalInferenceUnavailable: the optional runtime is not installed.
        """
        prompt = request.prompt
        if not isinstance(prompt, ClassListPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} segments from a class list; it was asked with "
                f"{prompt.kind!r}, which it has no way to interpret"
            )
        if request.task is not None and request.task is not Task.SEMANTIC:
            raise UnsupportedTask(
                f"{self.model_ref} answers semantic only; it was asked for {request.task.value}"
            )
        if request.geometries is not None and GeometryType.MASK not in request.geometries:
            raise GeometryNotProduced(
                f"{self.model_ref} answers in masks only; it was asked for "
                f"{', '.join(sorted(shape.value for shape in request.geometries))}"
            )
        processor, model, device, half, labels = self._ready()
        mapping = class_mapping(prompt.classes, labels, model_ref=self.model_ref)
        torch = imported("torch")
        for target in request.targets:
            yield self._one(
                target,
                mapping=mapping,
                processor=processor,
                model=model,
                device=device,
                half=half,
                torch=torch,
                minimum_confidence=request.minimum_confidence,
            )

    def _one(
        self,
        target: PredictionTarget,
        *,
        mapping: ClassMapping,
        processor: Any,
        model: Any,
        device: str,
        half: bool,
        torch: Any,
        minimum_confidence: float,
    ) -> AssetPrediction:
        with _memory.translated(torch, device=device, model_ref=self.model_ref):
            # A mask must be exactly the asset's size, and ingest measures the
            # asset after applying its EXIF orientation.
            image = ImageOps.exif_transpose(Image.open(BytesIO(target.content))).convert("RGB")
            width, height = image.size
            try:
                check_mask_size(height, width)
            except MaskEncodingError as exc:
                raise GeometryNotProduced(
                    f"{self.model_ref} cannot answer a {width} by {height} picture in masks: {exc}"
                ) from exc
            inputs = processor(images=image, return_tensors="pt").to(device)
            with _fp16.forward_guard(torch, device_type=device.split(":")[0], half=half):
                outputs = model(**inputs)
            return AssetPrediction(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                regions=semantic_regions(
                    outputs.logits[0],
                    mapping=mapping,
                    width=width,
                    height=height,
                    minimum_confidence=minimum_confidence,
                    torch=torch,
                ),
            )


UPERNET_FAMILIES: Final[Mapping[str, ServedFamily]] = {
    UPERNET_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.SEMANTIC,
                prompt=ModelCapability.CLASS_LIST,
                produces=frozenset({GeometryType.MASK}),
            ),
        )
    ),
}
"""One family, one offer: semantic, asked with a class list, in masks.

The family is ``upernet`` qualified by its architecture, the only head of that
type the checkpoints declare. It claims no instance segmentation, polygon or
panoptic answer.
"""


def _curated(size: str, model_id: str, revision: str, hint: str) -> CuratedModel:
    return CuratedModel(
        model_id=model_id,
        model_revision=revision,
        family=UPERNET_FAMILY,
        hint=hint,
        evidence=evidence.upernet_convnext(model_id, revision, size),
    )


CURATED: Final[tuple[CuratedModel, ...]] = (
    _curated(
        "tiny",
        "openmmlab/upernet-convnext-tiny",
        "876ffc56b819a829448f7e81e9f8606deef6fb65",
        "ConvNeXt tiny — 512 px input, ADE20K's 150 scene classes as exclusive masks",
    ),
    _curated(
        "base",
        "openmmlab/upernet-convnext-base",
        "13a9c410ff779f25236a8d24802d2742e4694e9c",
        "ConvNeXt base — 512 px input, the more accurate ADE20K semantic masks here",
    ),
)
"""The two MIT UperNet ConvNeXt checkpoints that publish safetensors weights.

``upernet-convnext-small`` and ``-large`` publish only ``pytorch_model.bin`` and
are not offered; ``-xlarge`` is not curated.
"""


class UperNetProvider:
    """The driver for UperNet closed-set semantic segmenters on this machine."""

    provider_id: Final = "upernet"
    families: Final = UPERNET_FAMILIES
    curated: Final = CURATED

    def __init__(self) -> None:
        self._weights = HuggingFaceWeights()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> UperNetSegmenter:
        assert connection.device is not None
        return UperNetSegmenter(
            connection.model_id,
            connection.model_revision,
            device=connection.device,
            precision=connection.precision,
            connection_name=connection.name,
        )

    def price(self, model_id: str, model_revision: str) -> DownloadSize:
        return self._weights.price(model_id, model_revision)

    def family_of(self, connection: InferenceConnection) -> str:
        return self._weights.family_of(connection)

    def inventory(self, connection: InferenceConnection) -> WeightsCache:
        return self._weights.inventory(connection)

    def fetch(
        self,
        connection: InferenceConnection,
        *,
        on_bytes: Callable[[int], None] | None = None,
    ) -> Path:
        return self._weights.fetch(connection, on_bytes=on_bytes)
