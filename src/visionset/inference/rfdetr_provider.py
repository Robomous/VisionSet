# usage: from visionset.inference import RfDetrProvider
"""A ``ModelProvider`` that runs RF-DETR COCO detectors and instance segmenters in this process.

**Closed set, one shape per head.** An RF-DETR checkpoint answers in the 80 COCO
categories its head was trained on and in nothing else, so it is asked with a
:class:`~visionset.kernel.domain.ClassListPrompt` — the schema's class names. A
detection checkpoint answers with boxes, a segmentation checkpoint with one
pixel mask per instance; the two declare the same ``model_type``, so the
segmenter is the architecture-qualified family ``rf_detr.RfDetrForInstanceSegmentation``
(see :func:`~visionset.inference.families.declared_family`). Words, points and an
empty prompt are refused before any runtime is touched; a class list naming
nothing the model knows is refused once its vocabulary has been read.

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

**A mask is one query's, at the picture's own size.** The segmenter takes the top
query-and-category pairs exactly as the detector does — as many as the model has
queries, which is the upstream predictor's ``num_select`` for every segmentation
size — then upsamples each selected query's mask logits bilinearly straight to the
picture's height and width and keeps the pixels above 0. That one resize undoes
the squash to a square per axis. Every pair is its own region: the same query
asked under two categories is two regions, two instances that overlap both keep
the shared pixels, and holes and separate pieces stay as the model drew them. An
empty mask is dropped. Regions come in score order, ties by query then category.
No polygon and no box is derived here; a box is the mask's enclosing box
wherever one is wanted.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final

from PIL import Image, ImageOps

from visionset.inference import _device, _fp16, _memory, evidence
from visionset.inference._extra import imported
from visionset.inference.availability import require_safetensors_snapshot
from visionset.inference.families import architecture_family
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
    MaskGeometry,
    ModelCapability,
    PredictedRegion,
    PredictionRequest,
    PredictionTarget,
    ServedCapability,
    ServedFamily,
    Task,
    WeightsCache,
)
from visionset.kernel.domain.rle import MaskEncodingError, check_mask_size, encode_counts
from visionset.kernel.errors import (
    GeometryNotProduced,
    InferenceConnectionNotRunnable,
    UnsupportedPrompt,
    UnsupportedTask,
)

RF_DETR_FAMILY: Final = "rf_detr"

DETECTION_ARCHITECTURE: Final = "RfDetrForObjectDetection"
"""The architecture the ``rf_detr`` family loads, for boxes."""

SEGMENTATION_ARCHITECTURE: Final = "RfDetrForInstanceSegmentation"
"""The architecture the segmentation family loads, for masks. It declares the same
``model_type`` as the detector, so its family is qualified by it."""

RF_DETR_SEG_FAMILY: Final = architecture_family(RF_DETR_FAMILY, SEGMENTATION_ARCHITECTURE)

MASK_LOGIT_THRESHOLD: Final = 0.0
"""A pixel is the instance's where its upsampled mask logit is above this, as upstream."""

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
            f"{model_ref} knows only the {len(known)} categories its checkpoint names, and "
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


def _require_architecture(config: Any, architecture: str, *, model_ref: str, what: str) -> None:
    declared = tuple(getattr(config, "architectures", None) or ())
    if architecture not in declared:
        raise InferenceConnectionNotRunnable(
            f"{model_ref} declares {', '.join(declared) or 'no architecture'}; this connection's "
            f"family runs {architecture} checkpoints only, for {what}. Point the connection at "
            f"an RF-DETR {'detection' if what == 'boxes' else 'segmentation'} checkpoint"
        )


def require_detection_checkpoint(config: Any, *, model_ref: str) -> None:
    """Refuse a checkpoint that is not the detection architecture.

    Raises:
        InferenceConnectionNotRunnable: the config declares another architecture.
    """
    _require_architecture(config, DETECTION_ARCHITECTURE, model_ref=model_ref, what="boxes")


def require_segmentation_checkpoint(config: Any, *, model_ref: str) -> None:
    """Refuse a checkpoint that is not the instance-segmentation architecture.

    Raises:
        InferenceConnectionNotRunnable: the config declares another architecture.
    """
    _require_architecture(config, SEGMENTATION_ARCHITECTURE, model_ref=model_ref, what="masks")


def selected_pairs(
    logits: Any, *, wanted: Mapping[int, str], torch: Any
) -> list[tuple[int, int, float]]:
    """One image's top ``(query, category, score)`` pairs, unasked categories masked first.

    ``logits`` is ``[queries, categories]``. As many pairs as there are queries are
    taken, by sigmoid score, highest first; a stable sort breaks ties by query,
    then category. A category nobody asked for scores nothing, so it is never
    taken over one somebody did.
    """
    queries, categories = logits.shape
    keep = torch.zeros(categories, dtype=torch.bool, device=logits.device)
    keep[list(wanted)] = True
    scores = logits.masked_fill(~keep, float("-inf")).sigmoid().flatten()
    order = torch.argsort(scores, descending=True, stable=True)[:queries]
    return [
        (int(index) // categories, int(index) % categories, float(score))
        for index, score in zip(order.tolist(), scores[order].tolist(), strict=True)
    ]


def mask_of(binary: Any, *, torch: Any) -> MaskGeometry | None:
    """A ``[height, width]`` boolean tensor as a mask, or ``None`` when it is empty."""
    height, width = (int(side) for side in binary.shape)
    column_major = binary.t().reshape(-1).to(device="cpu", dtype=torch.int8)
    if not bool(column_major.any()):
        return None
    edges = (torch.nonzero(column_major[1:] != column_major[:-1]).flatten() + 1).tolist()
    bounds = [0, *edges, height * width]
    runs = [end - start for start, end in zip(bounds, bounds[1:], strict=False)]
    if column_major[0]:
        runs.insert(0, 0)
    return MaskGeometry(size=(height, width), counts=encode_counts(runs))


def instance_regions(
    pairs: Sequence[tuple[int, int, float]],
    mask_logits: Any,
    *,
    wanted: Mapping[int, str],
    width: int,
    height: int,
    minimum_confidence: float,
    torch: Any,
) -> tuple[PredictedRegion, ...]:
    """One image's selected pairs as mask regions, in the image's own pixels.

    ``mask_logits`` is ``[queries, mask height, mask width]`` over the processed
    square. A pair below the floor, not finite, or of a category nobody asked for
    is dropped, and so is a mask with no pixel; the rest keep the order they came
    in. A query's mask is upsampled once however many categories select it.
    """
    upsampled: dict[int, MaskGeometry | None] = {}
    regions = []
    for query, category, score in pairs:
        label = wanted.get(category)
        if label is None or not math.isfinite(score) or score < minimum_confidence:
            continue
        if query not in upsampled:
            resized = torch.nn.functional.interpolate(
                mask_logits[query][None, None].float(),
                size=(height, width),
                mode="bilinear",
                align_corners=False,
            )[0, 0]
            upsampled[query] = mask_of(resized > MASK_LOGIT_THRESHOLD, torch=torch)
        mask = upsampled[query]
        if mask is None:
            continue
        regions.append(
            PredictedRegion(label=label, confidence=min(1.0, max(0.0, score)), geometry=mask)
        )
    return tuple(regions)


class _RfDetrRunner:
    """Loads one RF-DETR checkpoint of one architecture, once, here, in this process.

    Not thread safe, for the reason :class:`LocalTransformersProvider` gives.
    """

    _AUTO_CLASS: str = "AutoModelForObjectDetection"

    @staticmethod
    def _require_architecture(config: Any, *, model_ref: str) -> None:
        require_detection_checkpoint(config, model_ref=model_ref)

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
            self._require_architecture(config, model_ref=self.model_ref)
            with _memory.translated(torch, device=device, model_ref=self.model_ref):
                processor = transformers.AutoImageProcessor.from_pretrained(
                    self._model_id, **common
                )
                model = getattr(transformers, self._AUTO_CLASS).from_pretrained(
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


class RfDetrDetector(_RfDetrRunner):
    """Runs one RF-DETR detection checkpoint here, in this process, on this machine."""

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


class RfDetrSegmenter(_RfDetrRunner):
    """Runs one RF-DETR instance-segmentation checkpoint here, in this process."""

    _AUTO_CLASS = "AutoModelForInstanceSegmentation"

    @staticmethod
    def _require_architecture(config: Any, *, model_ref: str) -> None:
        require_segmentation_checkpoint(config, model_ref=model_ref)

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        """One mask per instance of the asked classes this model knows, one answer per target.

        Raises:
            UnsupportedPrompt: the request asks with words, points or nothing, or
                names no class among the model's categories.
            UnsupportedTask: the request names a task other than segmentation.
            GeometryNotProduced: the request asks for shapes and a mask is not
                one, or the picture is larger than a mask can be.
            InferenceConnectionNotRunnable: the checkpoint is not the
                instance-segmentation architecture.
            InferenceConnectionNotSetUp: its files are missing from the Hub cache.
            LocalInferenceUnavailable: the optional runtime is not installed.
        """
        prompt = request.prompt
        if not isinstance(prompt, ClassListPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} segments from a class list; it was asked with "
                f"{prompt.kind!r}, which it has no way to interpret"
            )
        if request.task is not None and request.task is not Task.SEGMENT:
            raise UnsupportedTask(
                f"{self.model_ref} answers segment only; it was asked for {request.task.value}"
            )
        if request.geometries is not None and GeometryType.MASK not in request.geometries:
            raise GeometryNotProduced(
                f"{self.model_ref} answers in masks only; it was asked for "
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
                regions=instance_regions(
                    selected_pairs(outputs.logits[0].float(), wanted=wanted, torch=torch),
                    outputs.pred_masks[0],
                    wanted=wanted,
                    width=width,
                    height=height,
                    minimum_confidence=minimum_confidence,
                    torch=torch,
                ),
            )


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
    RF_DETR_SEG_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.SEGMENT,
                prompt=ModelCapability.CLASS_LIST,
                produces=frozenset({GeometryType.MASK}),
            ),
        )
    ),
}
"""Two families, one offer each, both asked with a class list.

``rf_detr`` is the ``model_type`` the transformers-format checkpoints declare, and
alone it is the detector: detection, in boxes. The instance segmenters declare
the same type with ``RfDetrForInstanceSegmentation``, which qualifies their family:
segmentation, in masks. Neither claims the other's task, a polygon, or a semantic
or panoptic map.
"""


def _curated(size: str, model_id: str, revision: str, hint: str) -> CuratedModel:
    return CuratedModel(
        model_id=model_id,
        model_revision=revision,
        family=RF_DETR_FAMILY,
        hint=hint,
        evidence=evidence.rf_detr(model_id, revision, size),
    )


def _curated_seg(size: str, model_id: str, revision: str, hint: str) -> CuratedModel:
    return CuratedModel(
        model_id=model_id,
        model_revision=revision,
        family=RF_DETR_SEG_FAMILY,
        hint=hint,
        evidence=evidence.rf_detr_seg(model_id, revision, size),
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
    _curated_seg(
        "Nano",
        "Roboflow/rf-detr-seg-nano",
        "472badbc863609789ce1f69311244c670bdfd2b9",
        "seg nano — 312 px input, the fastest COCO instance masks here",
    ),
    _curated_seg(
        "Small",
        "Roboflow/rf-detr-seg-small",
        "f4dbd7b1421861b638a68ceb50dbde7d64395307",
        "seg small — 384 px input",
    ),
    _curated_seg(
        "Medium",
        "Roboflow/rf-detr-seg-medium",
        "f9bac6edd3c55fb39f765c3425464dccfde0d503",
        "seg medium — 432 px input",
    ),
    _curated_seg(
        "Large",
        "Roboflow/rf-detr-seg-large",
        "ae012d516cf1fedb21df93fb384debe15df68f29",
        "seg large — 504 px input",
    ),
    _curated_seg(
        "XLarge",
        "Roboflow/rf-detr-seg-xlarge",
        "f8279a8b62d262ccea3d901485a71a84235c38ae",
        "seg xlarge — 624 px input",
    ),
    _curated_seg(
        "2XLarge",
        "Roboflow/rf-detr-seg-xxlarge",
        "4a183fe0213deba48a862e16d9e8a69b176cf3df",
        "seg 2xlarge — 768 px input, the most accurate COCO instance masks here",
    ),
)
"""The four Apache-2.0 detection checkpoints and the six Apache-2.0 segmentation ones.

Atto, Femto, Pico, XL and 2XL *detection* are under the Roboflow Platform Model
License and ship in ``rfdetr[plus]``, not as open Hub repositories; they are
neither offered nor admitted. Every RF-DETR-Seg size is Apache-2.0. Not offered:
``rf-detr-seg-preview``, the deprecated preview segmenter, and
``rf-detr-segmentation``, an unversioned repository holding the same bytes as the
preview. Another open RF-DETR repository typed in as a connection is unreviewed,
like any model this catalog does not list.
"""


class RfDetrProvider:
    """The driver for RF-DETR closed-set detectors and instance segmenters on this machine."""

    provider_id: Final = "rf-detr"
    families: Final = RF_DETR_FAMILIES
    curated: Final = CURATED

    def __init__(self) -> None:
        self._weights = HuggingFaceWeights()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> RfDetrDetector | RfDetrSegmenter:
        assert connection.device is not None
        runner = RfDetrSegmenter if family == RF_DETR_SEG_FAMILY else RfDetrDetector
        return runner(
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
