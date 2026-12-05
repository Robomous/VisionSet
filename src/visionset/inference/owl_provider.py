# usage: from visionset.inference import OwlProvider
"""A ``ModelProvider`` that runs OWLv2 and OWL-ViT open-vocabulary detectors in this process.

**Words in, boxes out, one phrase per query.** An OWL checkpoint reads each phrase
as its own text query and scores every predicted box against every query with a
sigmoid. A box answers under the query it scores highest, so a region's label is
always exactly one phrase that was asked — never two joined, which is what keeps
the pre-label run's phrase-to-class mapping exact. The score is that sigmoid, not
Grounding DINO's, and it is what ``minimum_confidence`` is compared against,
inclusively. Cross-box suppression follows the text-detection convention
(:mod:`~visionset.inference.nms`). A phrase that names nothing in the picture
scores low and yields no region; nothing is fabricated to fill the answer.

**The text each query reads.** Phrases that are the same after stripping and
casefolding are one query, under the first spelling asked — the pre-label run
already treats them as one class. The model reads the phrase lower case, with
``_`` and ``-`` as spaces (:func:`~visionset.inference.rfdetr_provider.normalized`),
bare, with no prompt template. Two different phrases that would read as the same
text are refused rather than merged, and so is a phrase longer than the 16 tokens
OWL's text tower has positions for: the processor would otherwise fail inside the
forward or the phrase would be cut short without anybody being told.

**Coordinates are restored per model.** Both models predict boxes as
``(cx, cy, w, h)`` in ``[0, 1]`` of the square they were fed. OWL-ViT squashes the
picture to that square, so each axis scales by its own side. OWLv2 first pads the
picture to a square at the bottom and right, so both axes scale by the *longer*
side and the box is then clipped to the real picture: scaling by the picture's
own sides would stretch every box on a non-square image. A box left empty or not
finite by the clip is dropped.

**Two families, guarded at load.** ``owlv2`` and ``owlvit`` are the ``model_type``
values the checkpoints declare. A config naming an architecture other than the
family's detection head is refused as not runnable. Image-guided (one-shot)
detection is not offered.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from io import BytesIO
from pathlib import Path
from typing import Any, Final

from PIL import Image, ImageOps

from visionset.inference import _device, _fp16, _memory, evidence
from visionset.inference._extra import imported
from visionset.inference.availability import require_safetensors_snapshot
from visionset.inference.hub_cache import hub_cache_dir
from visionset.inference.nms import DEFAULT_IOU_THRESHOLD, suppressed
from visionset.inference.rfdetr_provider import normalized
from visionset.inference.weights import HuggingFaceWeights, not_cached
from visionset.kernel.domain import (
    AssetPrediction,
    BboxGeometry,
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
    TextPrompt,
    WeightsCache,
)
from visionset.kernel.errors import (
    GeometryNotProduced,
    InferenceConnectionNotRunnable,
    UnsupportedPrompt,
    UnsupportedTask,
)

OWLV2_FAMILY: Final = "owlv2"
OWLVIT_FAMILY: Final = "owlvit"

DETECTION_ARCHITECTURES: Final[Mapping[str, str]] = {
    OWLV2_FAMILY: "Owlv2ForObjectDetection",
    OWLVIT_FAMILY: "OwlViTForObjectDetection",
}
"""The one architecture each family's config may name and still be run here."""

PADDED_FAMILIES: Final = frozenset({OWLV2_FAMILY})
"""Families whose processor pads the picture to a square before resizing it."""

QUERY_TOKENS: Final = 16
"""OWL's text length, start and end tokens included: its text tower has 16 positions."""


def queries_of(phrases: Sequence[str], *, model_ref: str) -> tuple[tuple[str, str], ...]:
    """Each distinct phrase, as ``(label, text)``: the spelling asked and what the model reads.

    Raises:
        UnsupportedPrompt: every phrase is blank, or two different phrases read as
            the same text.
    """
    labels: dict[str, str] = {}
    for phrase in phrases:
        key = phrase.strip().casefold()
        if key:
            labels.setdefault(key, phrase)
    if not labels:
        raise UnsupportedPrompt(
            f"{model_ref} detects what its text prompts name, and every phrase asked was "
            "blank; name at least one class"
        )
    readers: dict[str, str] = {}
    queries = []
    for label in labels.values():
        text = normalized(label)
        if text in readers:
            raise UnsupportedPrompt(
                f"{model_ref} would read {readers[text]!r} and {label!r} as the same text "
                f"({text!r}), so it could not tell their boxes apart; rename one of them"
            )
        readers[text] = label
        queries.append((label, text))
    return tuple(queries)


def require_short_queries(
    queries: Sequence[tuple[str, str]], token_counts: Sequence[int], *, model_ref: str
) -> None:
    """Refuse a query longer than OWL's text tower reads, rather than cut it short.

    Raises:
        UnsupportedPrompt: a query is more than :data:`QUERY_TOKENS` tokens long.
    """
    for (label, _), count in zip(queries, token_counts, strict=True):
        if count > QUERY_TOKENS:
            raise UnsupportedPrompt(
                f"{model_ref} reads at most {QUERY_TOKENS} tokens per phrase, start and end "
                f"included, and {label!r} is {count}; shorten it"
            )


def owl_regions(
    boxes: Sequence[Sequence[float]],
    scores: Sequence[float],
    queries: Sequence[int],
    *,
    labels: Sequence[str],
    width: int,
    height: int,
    padded: bool,
    minimum_confidence: float,
    iou_threshold: float | None,
) -> tuple[PredictedRegion, ...]:
    """One image's boxes as domain regions, in the picture's own pixels.

    ``boxes`` are ``(cx, cy, w, h)`` in ``[0, 1]`` of the processed square;
    ``queries`` is the index into ``labels`` each box scored highest on. With
    ``padded`` both axes scale by the longer side; without it each axis scales by
    its own. Every box is clipped to the picture; an empty or non-finite box and a
    score below the floor are dropped. ``iou_threshold`` of ``None`` disables
    suppression.
    """
    side_x, side_y = (max(width, height),) * 2 if padded else (width, height)
    regions = []
    for (cx, cy, w, h), score, query in zip(boxes, scores, queries, strict=True):
        if not math.isfinite(score) or score < minimum_confidence:
            continue
        corners = (
            (cx - w / 2) * side_x,
            (cy - h / 2) * side_y,
            (cx + w / 2) * side_x,
            (cy + h / 2) * side_y,
        )
        if not all(math.isfinite(value) for value in corners):
            continue
        left, right = (min(max(value, 0.0), float(width)) for value in (corners[0], corners[2]))
        top, bottom = (min(max(value, 0.0), float(height)) for value in (corners[1], corners[3]))
        if right <= left or bottom <= top:
            continue
        regions.append(
            PredictedRegion(
                label=labels[int(query)],
                confidence=min(1.0, max(0.0, score)),
                geometry=BboxGeometry(x=left, y=top, width=right - left, height=bottom - top),
            )
        )
    if iou_threshold is None:
        return tuple(sorted(regions, key=lambda region: -region.confidence))
    return suppressed(regions, iou_threshold=iou_threshold)


def require_detection_head(config: Any, *, family: str, model_ref: str) -> None:
    """Refuse a config naming a head other than the family's detector.

    Raises:
        InferenceConnectionNotRunnable: the config declares another architecture.
    """
    expected = DETECTION_ARCHITECTURES[family]
    declared = tuple(getattr(config, "architectures", None) or ())
    if declared and declared != (expected,):
        raise InferenceConnectionNotRunnable(
            f"{model_ref} declares {', '.join(declared)}; this connection's family runs "
            f"{expected} only, for text-prompted boxes. Point the connection at an "
            f"{family} detection checkpoint"
        )


class OwlDetector:
    """Runs one OWLv2 or OWL-ViT checkpoint here, in this process, on this machine.

    The processor is loaded before the model, so a prompt the tokenizer shows to
    be too long is refused without reading the weights. Not thread safe, for the
    reason :class:`~visionset.inference.LocalTransformersProvider` gives.
    """

    def __init__(
        self,
        model_id: str,
        model_revision: str,
        *,
        family: str,
        device: str,
        precision: str | None,
        connection_name: str = "",
        nms_iou_threshold: float | None = DEFAULT_IOU_THRESHOLD,
    ) -> None:
        if family not in DETECTION_ARCHITECTURES:
            raise ValueError(f"{family!r} is not an OWL family")
        self._model_id = model_id
        self._model_revision = model_revision
        self._family = family
        self._device = device
        self._precision = precision
        self._connection_name = connection_name
        self._nms_iou_threshold = nms_iou_threshold
        self._processor: Any = None
        self._loaded: tuple[Any, str, bool] | None = None

    @property
    def model_ref(self) -> str:
        return f"{self._model_id}@{self._model_revision}"

    def _common(self) -> dict[str, Any]:
        return {
            "revision": self._model_revision,
            "cache_dir": str(hub_cache_dir()),
            "local_files_only": True,
        }

    def _ready_processor(self) -> Any:
        if self._processor is None:
            transformers = imported("transformers")
            require_safetensors_snapshot(self._model_id, self._model_revision)
            try:
                config = transformers.AutoConfig.from_pretrained(self._model_id, **self._common())
                require_detection_head(config, family=self._family, model_ref=self.model_ref)
                self._processor = transformers.AutoProcessor.from_pretrained(
                    self._model_id, **self._common()
                )
            except PermissionError:
                raise
            except OSError as exc:
                raise not_cached(self._connection_name, self.model_ref, exc) from exc
        return self._processor

    def _ready_model(self) -> tuple[Any, str, bool]:
        if self._loaded is None:
            torch = imported("torch")
            transformers = imported("transformers")
            device, half = _device.resolved(
                torch,
                device=self._device,
                precision=self._precision,
                connection_name=self._connection_name,
            )
            require_safetensors_snapshot(self._model_id, self._model_revision)
            try:
                with _memory.translated(torch, device=device, model_ref=self.model_ref):
                    model = transformers.AutoModelForZeroShotObjectDetection.from_pretrained(
                        self._model_id,
                        dtype=torch.float16 if half else torch.float32,
                        use_safetensors=True,
                        **self._common(),
                    )
                    self._loaded = (model.to(device).eval(), device, half)
            except PermissionError:
                raise
            except OSError as exc:
                raise not_cached(self._connection_name, self.model_ref, exc) from exc
        return self._loaded

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        """Boxes for the asked phrases, one answer per target, in order.

        Raises:
            UnsupportedPrompt: the request asks with a class list, points or
                nothing; every phrase is blank; two phrases read as one text; or
                a phrase is longer than the text tower reads.
            UnsupportedTask: the request names a task other than detection.
            GeometryNotProduced: the request asks for shapes and a box is not one.
            InferenceConnectionNotRunnable: the checkpoint is not the family's
                detection head.
            InferenceConnectionNotSetUp: its files are missing from the Hub cache.
            LocalInferenceUnavailable: the optional runtime is not installed.
        """
        prompt = request.prompt
        if not isinstance(prompt, TextPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} detects from text prompts; it was asked with "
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
        queries = queries_of(prompt.phrases, model_ref=self.model_ref)
        processor = self._ready_processor()
        texts = [text for _, text in queries]
        counts = [len(ids) for ids in processor.tokenizer(texts, verbose=False)["input_ids"]]
        require_short_queries(queries, counts, model_ref=self.model_ref)
        model, device, half = self._ready_model()
        torch = imported("torch")
        labels = [label for label, _ in queries]
        for target in request.targets:
            yield self._one(
                target,
                texts=texts,
                labels=labels,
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
        texts: list[str],
        labels: list[str],
        processor: Any,
        model: Any,
        device: str,
        half: bool,
        torch: Any,
        minimum_confidence: float,
    ) -> AssetPrediction:
        with _memory.translated(torch, device=device, model_ref=self.model_ref):
            image = ImageOps.exif_transpose(Image.open(BytesIO(target.content))).convert("RGB")
            inputs = processor(
                text=[texts], images=image, truncation=False, return_tensors="pt"
            ).to(device)
            with _fp16.forward_guard(torch, device_type=device.split(":")[0], half=half):
                outputs = model(**inputs)
            probabilities = torch.sigmoid(outputs.logits[0].float())
            best, query = probabilities.max(dim=-1)
            keep = best >= minimum_confidence
            width, height = image.size
            return AssetPrediction(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                regions=owl_regions(
                    outputs.pred_boxes[0].float()[keep].tolist(),
                    best[keep].tolist(),
                    query[keep].tolist(),
                    labels=labels,
                    width=width,
                    height=height,
                    padded=self._family in PADDED_FAMILIES,
                    minimum_confidence=minimum_confidence,
                    iou_threshold=self._nms_iou_threshold,
                ),
            )


_DETECTS: Final = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.TEXT_DETECT,
            produces=frozenset({GeometryType.BBOX}),
        ),
    )
)

OWL_FAMILIES: Final[Mapping[str, ServedFamily]] = {
    OWLV2_FAMILY: _DETECTS,
    OWLVIT_FAMILY: _DETECTS,
}
"""Two families, one offer each: detection from free-text phrases, in boxes."""


CURATED: Final[tuple[CuratedModel, ...]] = (
    CuratedModel(
        model_id="google/owlv2-base-patch16-ensemble",
        model_revision="cfd3195ba4ea9592eec887ded089f4c08eff231d",
        family=OWLV2_FAMILY,
        hint="OWLv2 base — 960 px padded input, open-vocabulary boxes from class names",
        evidence=evidence.owlv2(
            "google/owlv2-base-patch16-ensemble", "cfd3195ba4ea9592eec887ded089f4c08eff231d"
        ),
    ),
    CuratedModel(
        model_id="google/owlvit-base-patch32",
        model_revision="cbc355fb364588351c5d51c7f74465e8e7ec6f72",
        family=OWLVIT_FAMILY,
        hint="OWL-ViT base — 768 px input, the faster and less accurate open-vocabulary boxes",
        evidence=evidence.owlvit(
            "google/owlvit-base-patch32", "cbc355fb364588351c5d51c7f74465e8e7ec6f72"
        ),
    ),
)
"""The Apache-2.0 OWLv2 B/16 ensemble and OWL-ViT B/32 checkpoints.

``google/owlvit-large-patch14`` is Apache-2.0 too, but publishes only
``pytorch_model.bin``; safetensors-only loading refuses it, and it is not offered.
Another OWL repository typed in as a connection is unreviewed, like any model this
catalog does not list.
"""


class OwlProvider:
    """The driver for OWLv2 and OWL-ViT open-vocabulary detection on this machine."""

    provider_id: Final = "owl"
    families: Final = OWL_FAMILIES
    curated: Final = CURATED

    def __init__(self) -> None:
        self._weights = HuggingFaceWeights()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> OwlDetector:
        assert connection.device is not None
        return OwlDetector(
            connection.model_id,
            connection.model_revision,
            family=family,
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
