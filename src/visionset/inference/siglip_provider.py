# usage: from visionset.inference import SiglipProvider
"""A ``ModelProvider`` that tags whole images with SigLIP 2, zero shot, in this process.

**Words in, one tag per label out.** A SigLIP dual encoder reads free text, so it
is asked with a :class:`~visionset.kernel.domain.TextPrompt` — the schema's class
names — and answers with :class:`~visionset.kernel.domain.ClassificationGeometry`
tags, never a region with coordinates. A class list, points and an empty prompt
are refused before any runtime is touched: there is no closed vocabulary to pick
from and no place on the image to answer about.

**Every label is scored on its own.** SigLIP is trained with a pairwise sigmoid,
so a label's score is ``sigmoid(exp(logit_scale) * cos(image, text) + logit_bias)``
and does not depend on which other labels were asked. That score is a raw
similarity squashed into ``[0, 1]``, **not a calibrated probability**: for an
arbitrary label set nothing makes it one, and none is invented here. It is what
``confidence`` carries and what ``minimum_confidence`` is compared against.

**Two label policies.** :attr:`~visionset.kernel.domain.LabelPolicy.MULTI_LABEL`
tags every label at or above the floor; ``SINGLE_LABEL`` tags at most one — the
highest-scoring label, if it reaches the floor. Ties go to the label the schema
lists first. Tags come highest score first, ties in schema order.

**The text the model reads is one fixed sentence around the label.** Labels that
spell the same class — equal after casefolding, with ``_`` and ``-`` read as
spaces and whitespace collapsed (:func:`~visionset.inference.names.normalized`)
— are one label, under the first spelling asked, so no class is tagged twice. The
model reads that normalized spelling in :data:`PROMPT_TEMPLATE`, lower case,
tokenized to exactly 64 tokens with ``max_length`` padding and an end-of-sequence
token and no beginning one: SigLIP 2 was trained on lower-cased text tokenized
that way, and the checkpoint's Gemma tokenizer does not lower-case by itself.
The template is the one Google's examples and the ``transformers`` pipeline use;
on real photographs it raised the right label's score over the bare label on
five images of six and left the wrong labels' near zero
(``docs/content/inference.md``).

**One family, guarded at load.** ``siglip`` is the ``model_type`` SigLIP 2's
checkpoint declares, and it declares no architecture. SigLIP 1 checkpoints and
fine-tuned closed-set heads (``SiglipForImageClassification``) declare the same
type, so the family alone cannot tell them apart. The load refuses, as not
runnable, a config naming any architecture other than ``SiglipModel`` and a
tokenizer that is not SigLIP 2's Gemma tokenizer; neither is run under a
SigLIP 2 contract it was not trained for.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence
from io import BytesIO
from pathlib import Path
from typing import Any, Final

from PIL import Image, ImageOps

from visionset.inference import _device, _fp16, _memory, evidence
from visionset.inference._extra import imported
from visionset.inference.availability import require_safetensors_snapshot
from visionset.inference.hub_cache import hub_cache_dir
from visionset.inference.names import normalized
from visionset.inference.weights import HuggingFaceWeights, not_cached
from visionset.kernel.domain import (
    AssetPrediction,
    ClassificationGeometry,
    CuratedModel,
    DownloadSize,
    GeometryType,
    InferenceConnection,
    LabelPolicy,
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

SIGLIP_FAMILY: Final = "siglip"

DUAL_ENCODER_ARCHITECTURE: Final = "SiglipModel"
"""The one architecture a ``siglip`` config may name and still be run here."""

PROMPT_TEMPLATE: Final = "this is a photo of {label}."
"""The one sentence every label is read in."""

TEXT_TOKENS: Final = 64
"""SigLIP 2's text length: every phrase is padded or truncated to exactly this."""

IMAGE_BATCH: Final = 16
"""How many images go through the vision tower in one forward pass."""


def model_text(label: str) -> str:
    """What the text tower reads for a label."""
    return PROMPT_TEMPLATE.format(label=normalized(label)).lower()


def distinct_labels(phrases: Sequence[str]) -> tuple[str, ...]:
    """The asked labels, each class once, under its first spelling, in the order asked.

    A label that normalizes to nothing names no class and is dropped.
    """
    seen: dict[str, str] = {}
    for phrase in phrases:
        key = normalized(phrase)
        if key:
            seen.setdefault(key, phrase)
    return tuple(seen.values())


def siglip_score(cosine: float, *, logit_scale: float, logit_bias: float) -> float:
    """``sigmoid(exp(logit_scale) * cosine + logit_bias)``; ``logit_scale`` is the stored log."""
    logit = math.exp(logit_scale) * cosine + logit_bias
    if logit >= 0:
        return 1.0 / (1.0 + math.exp(-logit))
    odds = math.exp(logit)
    return odds / (1.0 + odds)


def tags(
    labels: Sequence[str],
    scores: Sequence[float],
    *,
    policy: LabelPolicy,
    minimum_confidence: float,
) -> tuple[PredictedRegion, ...]:
    """One image's scores as whole-image tags, highest first, ties in label order.

    A score that is not finite or is below the floor is never a tag. Under
    ``SINGLE_LABEL`` only the top label can be one.
    """
    ranked = sorted(
        (
            (score, order, label)
            for order, (label, score) in enumerate(zip(labels, scores, strict=True))
            if math.isfinite(score)
        ),
        key=lambda one: (-one[0], one[1]),
    )
    if policy is LabelPolicy.SINGLE_LABEL:
        ranked = ranked[:1]
    return tuple(
        PredictedRegion(
            label=label,
            confidence=min(1.0, max(0.0, score)),
            geometry=ClassificationGeometry(),
        )
        for score, _, label in ranked
        if score >= minimum_confidence
    )


def require_dual_encoder(config: Any, *, model_ref: str) -> None:
    """Refuse a ``siglip`` config naming a head other than the dual encoder.

    Raises:
        InferenceConnectionNotRunnable: the config declares another architecture.
    """
    declared = tuple(getattr(config, "architectures", None) or ())
    if declared and declared != (DUAL_ENCODER_ARCHITECTURE,):
        raise InferenceConnectionNotRunnable(
            f"{model_ref} declares {', '.join(declared)}; this connection's family runs SigLIP 2 "
            f"image-text dual encoders ({DUAL_ENCODER_ARCHITECTURE}) only, for zero-shot tags. "
            "Point the connection at a SigLIP 2 checkpoint"
        )


def require_gemma_tokenizer(tokenizer: Any, *, model_ref: str) -> None:
    """Refuse a tokenizer that is not SigLIP 2's Gemma tokenizer.

    SigLIP 1 shares the ``siglip`` type with a different tokenizer and training text.

    Raises:
        InferenceConnectionNotRunnable: the tokenizer is another one.
    """
    name = type(tokenizer).__name__
    if not name.startswith(("Gemma", "Siglip2")):
        raise InferenceConnectionNotRunnable(
            f"{model_ref} ships a {name}; this connection's family runs SigLIP 2 checkpoints, "
            "whose tokenizer is Gemma's. A SigLIP 1 checkpoint is not run under SigLIP 2's text "
            "contract. Point the connection at a SigLIP 2 checkpoint"
        )


class SiglipClassifier:
    """Runs one SigLIP 2 checkpoint here, in this process, on this machine.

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
        self._loaded: tuple[Any, Any, Any, str, bool] | None = None
        self._texts: tuple[tuple[str, ...], Any] | None = None

    @property
    def model_ref(self) -> str:
        return f"{self._model_id}@{self._model_revision}"

    def loaded(self) -> tuple[Any, Any, Any, str, bool]:
        """The tokenizer, image processor and model, loaded once from the local Hub cache."""
        return self._ready()

    def _ready(self) -> tuple[Any, Any, Any, str, bool]:
        if self._loaded is None:
            self._loaded = self._load()
        return self._loaded

    def _load(self) -> tuple[Any, Any, Any, str, bool]:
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
            require_dual_encoder(config, model_ref=self.model_ref)
            try:
                tokenizer = transformers.AutoTokenizer.from_pretrained(self._model_id, **common)
            except (ImportError, ValueError) as exc:
                raise InferenceConnectionNotRunnable(
                    f"{self.model_ref} ships a tokenizer this installation cannot load ({exc}); "
                    "this connection's family runs SigLIP 2 checkpoints, whose Gemma tokenizer "
                    "loads from tokenizer.json. Point the connection at a SigLIP 2 checkpoint"
                ) from exc
            require_gemma_tokenizer(tokenizer, model_ref=self.model_ref)
            with _memory.translated(torch, device=device, model_ref=self.model_ref):
                processor = transformers.AutoImageProcessor.from_pretrained(
                    self._model_id, **common
                )
                model = transformers.AutoModel.from_pretrained(
                    self._model_id,
                    config=config,
                    dtype=torch.float16 if half else torch.float32,
                    use_safetensors=True,
                    **common,
                )
                return tokenizer, processor, model.to(device).eval(), device, half
        except PermissionError:
            raise
        except OSError as exc:
            raise not_cached(self._connection_name, self.model_ref, exc) from exc

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        """Whole-image tags for the asked labels, one answer per target, in order.

        Raises:
            UnsupportedPrompt: the request asks with a class list, points or
                nothing, or names no label.
            UnsupportedTask: the request names a task other than classification.
            GeometryNotProduced: the request asks for shapes and a tag is not one.
            InferenceConnectionNotRunnable: the checkpoint is not a SigLIP 2
                dual encoder.
            InferenceConnectionNotSetUp: its files are missing from the Hub cache.
            LocalInferenceUnavailable: the optional runtime is not installed.
        """
        prompt = request.prompt
        if not isinstance(prompt, TextPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} tags whole images from text prompts; it was asked with "
                f"{prompt.kind!r}, which it has no way to interpret"
            )
        if request.task is not None and request.task is not Task.CLASSIFY:
            raise UnsupportedTask(
                f"{self.model_ref} answers classify only; it was asked for {request.task.value}"
            )
        if (
            request.geometries is not None
            and GeometryType.CLASSIFICATION_TAG not in request.geometries
        ):
            raise GeometryNotProduced(
                f"{self.model_ref} answers in whole-image tags only; it was asked for "
                f"{', '.join(sorted(shape.value for shape in request.geometries))}"
            )
        labels = distinct_labels(prompt.phrases)
        if not labels:
            raise UnsupportedPrompt(
                f"{self.model_ref} tags images with the text prompts it is given, and every "
                "phrase asked was blank; name at least one class"
            )
        tokenizer, processor, model, device, half = self._ready()
        torch = imported("torch")
        texts = self._text_embeddings(labels, tokenizer, model, device, half, torch)
        for start in range(0, len(request.targets), IMAGE_BATCH):
            chunk = request.targets[start : start + IMAGE_BATCH]
            scores = self._scores(chunk, texts, processor, model, device, half, torch)
            for target, row in zip(chunk, scores, strict=True):
                yield AssetPrediction(
                    asset_id=target.asset_id,
                    model_ref=self.model_ref,
                    regions=tags(
                        labels,
                        row,
                        policy=request.label_policy,
                        minimum_confidence=request.minimum_confidence,
                    ),
                )

    def _text_embeddings(
        self,
        labels: tuple[str, ...],
        tokenizer: Any,
        model: Any,
        device: str,
        half: bool,
        torch: Any,
    ) -> Any:
        """The labels' unit text embeddings, encoded once per distinct label tuple."""
        cached = self._texts
        if cached is not None and cached[0] == labels:
            return cached[1]
        with _memory.translated(torch, device=device, model_ref=self.model_ref):
            tokens = tokenizer(
                [model_text(label) for label in labels],
                padding="max_length",
                max_length=TEXT_TOKENS,
                truncation=True,
                return_tensors="pt",
            ).to(device)
            with _fp16.forward_guard(torch, device_type=device.split(":")[0], half=half):
                embedded = model.get_text_features(**tokens).pooler_output.float()
            unit = embedded / embedded.norm(p=2, dim=-1, keepdim=True)
        self._texts = (labels, unit)
        return unit

    def _scores(
        self,
        targets: Sequence[PredictionTarget],
        texts: Any,
        processor: Any,
        model: Any,
        device: str,
        half: bool,
        torch: Any,
    ) -> list[list[float]]:
        """Each target's score for every label, as ``[target][label]``."""
        with _memory.translated(torch, device=device, model_ref=self.model_ref):
            images = [
                ImageOps.exif_transpose(Image.open(BytesIO(target.content))).convert("RGB")
                for target in targets
            ]
            inputs = processor(images=images, return_tensors="pt").to(device)
            with _fp16.forward_guard(torch, device_type=device.split(":")[0], half=half):
                embedded = model.get_image_features(**inputs).pooler_output.float()
            unit = embedded / embedded.norm(p=2, dim=-1, keepdim=True)
            logits = unit @ texts.t() * model.logit_scale.float().exp() + model.logit_bias.float()
            rows: list[list[float]] = torch.sigmoid(logits).cpu().tolist()
            return rows


SIGLIP_FAMILIES: Final[dict[str, ServedFamily]] = {
    SIGLIP_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.CLASSIFY,
                prompt=ModelCapability.TEXT_DETECT,
                produces=frozenset({GeometryType.CLASSIFICATION_TAG}),
            ),
        )
    ),
}
"""One family, one offer: classification from free-text labels, in whole-image tags.

``text_detect`` is the kernel's capability for a prompt of words the model reads;
the task, ``classify``, is what keeps it from being asked for regions."""


CURATED: Final[tuple[CuratedModel, ...]] = (
    CuratedModel(
        model_id="google/siglip2-base-patch16-224",
        model_revision="75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2",
        family=SIGLIP_FAMILY,
        hint="base — 224 px input, zero-shot whole-image tags from class names",
        evidence=evidence.siglip2(
            "google/siglip2-base-patch16-224", "75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2"
        ),
    ),
)
"""The Apache-2.0 SigLIP 2 base checkpoint, at a fixed 224 px resolution.

The NaFlex variants are another architecture (``siglip2``) with another processor,
and the larger sizes are not reviewed; neither is offered. Another SigLIP 2
repository typed in as a connection is unreviewed, like any model this catalog
does not list.
"""


class SiglipProvider:
    """The driver for SigLIP 2 zero-shot whole-image classification on this machine."""

    provider_id: Final = "siglip"
    families: Final = SIGLIP_FAMILIES
    curated: Final = CURATED

    def __init__(self) -> None:
        self._weights = HuggingFaceWeights()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> SiglipClassifier:
        assert connection.device is not None
        return SiglipClassifier(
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
