# usage: from visionset.inference import RfDetrProvider
"""A ``ModelProvider`` that runs an RF-DETR COCO detector in this process.

**Closed set, boxes only.** An RF-DETR checkpoint answers in the 80 COCO
categories its head was trained on and in nothing else, so it is asked with a
:class:`~visionset.kernel.domain.ClassListPrompt` — the schema's class names — and
answers with boxes. Words, points and an empty prompt are refused before any
runtime is touched; a class list naming nothing the model knows is refused once
its vocabulary has been read.

**The class mapping is explicit and spelled out here.** A schema class matches a
model category when the two are equal after casefolding, with ``_`` and ``-``
read as spaces and runs of whitespace collapsed: ``traffic_light`` asks for
``traffic light``. Nothing else matches — no synonyms, no plural forms. A region
comes back labelled with the class name as the schema spells it, so the pre-label
run's own label-to-class mapping takes it as asked. The head's ``N/A`` slots
(index 0 and the ten COCO ids that were never assigned) are never a category and
never become a region.

**Post-processing follows the upstream predictor, not a DETR habit.** Sigmoid over
every query and category pair, the top 300 pairs, boxes scaled to the image per
axis (the processor squashes the picture to a square, so width and height scale
independently), clamped to the picture, then the score floor. No cross-box
suppression: the model is trained end to end with one-to-one matching, and
suppression would delete real neighbours. Categories nobody asked for are masked
out of the logits *before* the top 300 are taken, so a rare class asked alone is
not crowded out by a common one nobody wants.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final

from PIL import Image

from visionset.inference import _device, _fp16, _memory, evidence
from visionset.inference._extra import imported
from visionset.inference.availability import require_safetensors_snapshot
from visionset.inference.hub_cache import hub_cache_dir
from visionset.inference.weights import HuggingFaceWeights, not_cached
from visionset.kernel.domain import (
    AssetPrediction,
    BboxGeometry,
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
from visionset.kernel.errors import (
    GeometryNotProduced,
    InferenceConnectionNotRunnable,
    UnsupportedPrompt,
    UnsupportedTask,
)

RF_DETR_FAMILY: Final = "rf_detr"

DETECTION_ARCHITECTURE: Final = "RfDetrForObjectDetection"
"""The one architecture this driver loads. The segmentation checkpoints declare the
same ``model_type`` with ``RfDetrForInstanceSegmentation``, and are refused."""

NOT_A_CATEGORY: Final = "n/a"
"""How the COCO head names a slot that is no category, after :func:`normalized`."""

_SEPARATORS: Final = re.compile(r"[\s_-]+")


def normalized(name: str) -> str:
    """The spelling a schema class and a model category are compared in."""
    return _SEPARATORS.sub(" ", name.casefold()).strip()


def vocabulary(id2label: Mapping[int, str]) -> dict[str, int]:
    """The model's categories by normalized name, without the ``N/A`` slots."""
    return {
        normalized(label): int(index)
        for index, label in id2label.items()
        if normalized(label) != NOT_A_CATEGORY
    }


def asked_categories(
    classes: Sequence[str], known: Mapping[str, int], *, model_ref: str
) -> dict[int, str]:
    """Each model category asked for, to the class name it was asked under.

    The first class to claim a category keeps it, so the answer does not depend
    on anything but the order the schema lists its classes in.

    Raises:
        UnsupportedPrompt: no class names a category this model knows.
    """
    wanted: dict[int, str] = {}
    for name in classes:
        index = known.get(normalized(name))
        if index is not None:
            wanted.setdefault(index, name)
    if not wanted:
        examples = ", ".join(map(repr, sorted(known, key=known.__getitem__)[:3]))
        rename = f"name a class after one of them (for example {examples}), or " if known else ""
        raise UnsupportedPrompt(
            f"{model_ref} detects only the {len(known)} categories its checkpoint names, and "
            f"none of {', '.join(repr(name) for name in classes)} is one of them; {rename}"
            "use a connection whose model knows these classes"
        )
    return wanted


def closed_set_regions(
    boxes: Sequence[Sequence[float]],
    scores: Sequence[float],
    categories: Sequence[int],
    *,
    wanted: Mapping[int, str],
    width: int,
    height: int,
    minimum_confidence: float,
) -> tuple[PredictedRegion, ...]:
    """One image's selected detections as domain regions, in the image's own pixels.

    ``boxes`` are ``(x1, y1, x2, y2)`` normalised to ``[0, 1]`` of the processed
    square; scaling each axis by the image's own size undoes the squash. A box is
    clamped to the image and dropped when it is empty or not finite; a category
    nobody asked for — an ``N/A`` slot included — is dropped whatever its score.
    Sorted by confidence, highest first, and never suppressed.
    """
    regions = []
    for (x1, y1, x2, y2), score, category in zip(boxes, scores, categories, strict=True):
        label = wanted.get(int(category))
        if label is None or not math.isfinite(score) or score < minimum_confidence:
            continue
        corners = (x1 * width, y1 * height, x2 * width, y2 * height)
        if not all(math.isfinite(value) for value in corners):
            continue
        left, right = (min(max(value, 0.0), float(width)) for value in (corners[0], corners[2]))
        top, bottom = (min(max(value, 0.0), float(height)) for value in (corners[1], corners[3]))
        if right <= left or bottom <= top:
            continue
        regions.append(
            PredictedRegion(
                label=label,
                confidence=min(1.0, max(0.0, score)),
                geometry=BboxGeometry(x=left, y=top, width=right - left, height=bottom - top),
            )
        )
    return tuple(sorted(regions, key=lambda region: -region.confidence))


def require_detection_checkpoint(config: Any, *, model_ref: str) -> None:
    """Refuse a checkpoint of this family that is not the detection architecture.

    Raises:
        InferenceConnectionNotRunnable: the config declares another architecture.
    """
    declared = tuple(getattr(config, "architectures", None) or ())
    if DETECTION_ARCHITECTURE not in declared:
        raise InferenceConnectionNotRunnable(
            f"{model_ref} declares {', '.join(declared) or 'no architecture'}; the rf-detr "
            f"driver runs {DETECTION_ARCHITECTURE} checkpoints only, for boxes. Point the "
            "connection at an RF-DETR detection checkpoint"
        )


class RfDetrDetector:
    """Runs one RF-DETR checkpoint here, in this process, on this machine.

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
        self._loaded: tuple[Any, Any, str, bool, dict[str, int]] | None = None

    @property
    def model_ref(self) -> str:
        return f"{self._model_id}@{self._model_revision}"

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        """Boxes for the asked classes this model knows, one answer per target.

        Raises:
            UnsupportedPrompt: the request asks with words, points or nothing, or
                names no class among the model's categories.
            UnsupportedTask: the request names a task other than detection.
            GeometryNotProduced: the request asks for shapes and a box is not one.
            InferenceConnectionNotRunnable: the checkpoint is not the detection
                architecture.
            InferenceConnectionNotSetUp: its files are missing from the Hub cache.
            LocalInferenceUnavailable: the optional runtime is not installed.
        """
        prompt = request.prompt
        if not isinstance(prompt, ClassListPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} detects from a class list; it was asked with "
                f"{prompt.kind!r}, which it has no way to interpret"
            )
        if request.task is not None and request.task is not Task.DETECT:
            raise UnsupportedTask(
                f"{self.model_ref} answers detect only; it was asked for {request.task.value}"
            )
        if request.geometries is not None and GeometryType.BBOX not in request.geometries:
            raise GeometryNotProduced(
                f"{self.model_ref} answers in boxes only; it was asked for "
                f"{', '.join(sorted(shape.value for shape in request.geometries))}"
            )
        processor, model, device, half, known = self._ready()
        wanted = asked_categories(prompt.classes, known, model_ref=self.model_ref)
        torch = imported("torch")
        for target in request.targets:
            yield self._one(
                target,
                wanted=wanted,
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
        wanted: Mapping[int, str],
        processor: Any,
        model: Any,
        device: str,
        half: bool,
        torch: Any,
        minimum_confidence: float,
    ) -> AssetPrediction:
        with _memory.translated(torch, device=device, model_ref=self.model_ref):
            image = Image.open(BytesIO(target.content)).convert("RGB")
            inputs = processor(images=image, return_tensors="pt").to(device)
            with _fp16.forward_guard(torch, device_type=device.split(":")[0], half=half):
                outputs = model(**inputs)
            logits = outputs.logits.float()
            keep = torch.zeros(logits.shape[-1], dtype=torch.bool, device=logits.device)
            keep[list(wanted)] = True
            masked = SimpleNamespace(
                logits=logits.masked_fill(~keep, float("-inf")),
                pred_boxes=outputs.pred_boxes.float(),
            )
            # No target sizes: boxes stay normalised and are scaled per axis, and
            # clamped, in ``closed_set_regions``. A zero threshold keeps every
            # selected pair; the request's floor is applied there, inclusively.
            raw = processor.post_process_object_detection(masked, threshold=0.0)[0]
            width, height = image.size
            return AssetPrediction(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                regions=closed_set_regions(
                    [[float(value) for value in box] for box in raw["boxes"].tolist()],
                    [float(score) for score in raw["scores"].tolist()],
                    [int(label) for label in raw["labels"].tolist()],
                    wanted=wanted,
                    width=width,
                    height=height,
                    minimum_confidence=minimum_confidence,
                ),
            )

    def _ready(self) -> tuple[Any, Any, str, bool, dict[str, int]]:
        if self._loaded is None:
            self._loaded = self._load()
        return self._loaded

    def _load(self) -> tuple[Any, Any, str, bool, dict[str, int]]:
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
            require_detection_checkpoint(config, model_ref=self.model_ref)
            with _memory.translated(torch, device=device, model_ref=self.model_ref):
                processor = transformers.AutoImageProcessor.from_pretrained(
                    self._model_id, **common
                )
                model = transformers.AutoModelForObjectDetection.from_pretrained(
                    self._model_id,
                    config=config,
                    dtype=torch.float16 if half else torch.float32,
                    use_safetensors=True,
                    **common,
                )
                known = vocabulary(model.config.id2label)
                return processor, model.to(device).eval(), device, half, known
        except PermissionError:
            raise
        except OSError as exc:
            raise not_cached(self._connection_name, self.model_ref, exc) from exc


RF_DETR_FAMILIES: Final[Mapping[str, ServedFamily]] = {
    RF_DETR_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.DETECT,
                prompt=ModelCapability.CLASS_LIST,
                produces=frozenset({GeometryType.BBOX}),
            ),
        )
    ),
}
"""One family, one offer: detection from a class list, answered in boxes.

``rf_detr`` is the ``model_type`` the transformers-format checkpoints declare. The
segmentation checkpoints declare the same type with a mask head; none is curated,
and this driver never claims a mask.
"""


def _curated(size: str, model_id: str, revision: str, hint: str) -> CuratedModel:
    return CuratedModel(
        model_id=model_id,
        model_revision=revision,
        family=RF_DETR_FAMILY,
        hint=hint,
        evidence=evidence.rf_detr(model_id, revision, size),
    )


CURATED: Final[tuple[CuratedModel, ...]] = (
    _curated(
        "Nano",
        "Roboflow/rf-detr-nano",
        "9f201577d9415f0378084748d27e68586e6b3600",
        "nano — 384 px input, the fastest COCO detector here",
    ),
    _curated(
        "Small",
        "Roboflow/rf-detr-small",
        "3bdc465063270f99769da5a1b4c00c68bd2d439d",
        "small — 512 px input",
    ),
    _curated(
        "Medium",
        "Roboflow/rf-detr-medium",
        "1b5b672408f86dd38e05dd3cf3f2e0834e545a59",
        "medium — 576 px input",
    ),
    _curated(
        "Large",
        "Roboflow/rf-detr-large",
        "f62f7dd5252b61097cbace33886045816dadbde9",
        "large — 704 px input, the most accurate COCO detector here",
    ),
)
"""The four Apache-2.0 detection checkpoints, and nothing else of the family.

Atto, Femto, Pico, XL and 2XL are under the Roboflow Platform Model License and
ship in ``rfdetr[plus]``, not as open Hub repositories; they are neither offered
nor admitted. Another open RF-DETR detection repository typed in as a connection
is unreviewed, like any model this catalog does not list.
"""


class RfDetrProvider:
    """The driver for RF-DETR closed-set detectors that run on this machine."""

    provider_id: Final = "rf-detr"
    families: Final = RF_DETR_FAMILIES
    curated: Final = CURATED

    def __init__(self) -> None:
        self._weights = HuggingFaceWeights()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> RfDetrDetector:
        assert connection.device is not None
        return RfDetrDetector(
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
