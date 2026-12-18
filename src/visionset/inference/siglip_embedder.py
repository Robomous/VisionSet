# usage: from visionset.inference import SiglipEmbedder
"""An ``EmbeddingProvider`` that embeds assets and regions with SigLIP 2, in this process.

**One checkpoint, the curated one.** The embedder runs the curated, admitted SigLIP 2
checkpoint at its pinned commit and nothing else: another id or revision, or a curated
entry whose admission is not ``admitted``, is refused at construction, before any file is
read. It loads through :class:`~visionset.inference.siglip_provider.SiglipClassifier`, so
the weights come from the local Hub cache only and a missing cache is the same
``InferenceConnectionNotSetUp`` refusal; nothing here ever downloads.

**The vector is the raw pooled image feature**, ``get_image_features(...).pooler_output``,
as the model produced it: not L2-normalised. Cosine similarity does not depend on the
length, a consumer that wants unit vectors divides by the norm, and storing the model's own
output keeps the stored bytes free of a second decision. The model runs in float32 in
``eval`` mode under ``torch.inference_mode``, whatever device it is on.

**What the model sees.** The image is decoded and turned upright by its EXIF orientation,
as classification does, then converted to RGB. A 16-bit greyscale PNG (Pillow ``I;16``, the
only 16-bit input ingest stores as it is) is first scaled to 8 bits over its full range,
``round(v / 257)``, so 65535 is 255 and nothing is clipped; there is no per-image contrast
stretch, so the vector depends on the pixels alone. A 16-bit RGB or RGBA PNG is converted by
Pillow itself, which drops the low byte. Bytes that decode to Pillow mode ``I`` or ``F`` have
no defined white and are refused; no stored asset does, so that refusal is a safeguard. A
region's pixels are exactly the kernel's window (:class:`~visionset.kernel.domain.RegionCrop`),
cut from that same 8-bit image: where the crop carries mask runs, the pixels outside the
region are set to :data:`NEUTRAL` before anything else; a window that is not square (an
asset smaller than the square window) is padded with :data:`NEUTRAL`, centred, to a square.
The image processor then resizes the result to the checkpoint's 224 px square and normalises
it. A whole asset is given to the processor as it is.

**The preprocessing hash** (:func:`preprocessing_hash`) is the SHA-256 of the canonical JSON
of :data:`PREPROCESSING_RULE` and the SHA-256 of the checkpoint's own
``preprocessor_config.json`` as the curated manifest pins it. The processor configuration is
thereby part of the identity without loading anything, and a change to any rule above is a new
``scheme`` and so a new key.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from importlib import import_module
from io import BytesIO
from typing import Any, Final

from PIL import Image, ImageOps

from visionset.inference import _memory, manifests
from visionset.inference._extra import imported
from visionset.inference.siglip_provider import CURATED, SiglipClassifier
from visionset.kernel.domain import (
    CPU,
    AdmissionState,
    AssetTarget,
    EmbeddingKey,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingVector,
    RegionCrop,
)
from visionset.kernel.domain.rle import bitmap_from_runs
from visionset.kernel.errors import (
    CorruptMedia,
    EmbeddingInvalid,
    InferenceConnectionNotRunnable,
    InferenceConnectionNotSetUp,
    UnsupportedMedia,
    WorkspaceCorrupt,
)
from visionset.kernel.services import WorkspaceService

DEFAULT_MODEL_ID: Final = CURATED[0].model_id

DEFAULT_REVISION: Final = CURATED[0].model_revision

IMAGE_BATCH: Final = 16
"""How many images go through the vision tower in one forward pass."""

PIXEL_BUDGET: Final = 16_000_000
"""Decoded pixels held before a forward pass, so a few huge images are not all held at once."""

NEUTRAL: Final = (128, 128, 128)
"""Mid grey: the processor's ``(x - 0.5) / 0.5`` normalisation maps 128 to about 0.004, not 0."""

PREPROCESSING_RULE: Final = {
    "scheme": "visionset.siglip-embedder.v2",
    "decode": "exif-transpose, rgb; 16-bit grey scaled to 8 bits by round(v / 257); "
    "32-bit integer and float refused",
    "region": "kernel window; mask outside set to neutral grey 128 when the crop has runs",
    "padding": "non-square window padded to a square with neutral grey 128, centred",
    "asset": "whole image, unpadded",
    "resize": "the checkpoint's image processor",
    "feature": "get_image_features pooler_output, float32, not normalised",
}
"""Every rule that decides what the model sees beyond the processor's own configuration."""

PREPROCESSOR_CONFIG: Final = "preprocessor_config.json"

SIXTEEN_BIT_GREY: Final = frozenset({"I;16", "I;16L", "I;16B", "I;16N"})

UNRANGED: Final = frozenset({"I", "F"})
"""Pillow modes whose samples have no defined white, so no 8-bit picture can be made of them."""


def preprocessing_hash(model_id: str, revision: str) -> str:
    """The preprocessing identity of that pinned checkpoint, derived from its curated manifest.

    Raises:
        InferenceConnectionNotRunnable: no curated manifest pins that checkpoint's
            image processor configuration.
    """
    manifest = manifests.manifest_for(model_id, revision)
    pinned = None
    if manifest is not None:
        pinned = next(
            (one.sha256 for one in manifest.files if one.path == PREPROCESSOR_CONFIG), None
        )
    if pinned is None:
        raise InferenceConnectionNotRunnable(
            f"{model_id}@{revision} has no curated manifest pinning its {PREPROCESSOR_CONFIG}; "
            "only the curated SigLIP 2 checkpoint is embedded"
        )
    material = {"rule": PREPROCESSING_RULE, "processor_config_sha256": pinned}
    return hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _require_admitted(model_id: str, revision: str) -> None:
    entry = next(
        (one for one in CURATED if one.model_id == model_id and one.model_revision == revision),
        None,
    )
    if entry is None:
        raise InferenceConnectionNotRunnable(
            f"{model_id}@{revision} is not a curated SigLIP 2 checkpoint; embeddings are "
            f"computed with {DEFAULT_MODEL_ID}@{DEFAULT_REVISION} only"
        )
    if entry.admission.state is not AdmissionState.ADMITTED:
        raise InferenceConnectionNotRunnable(
            f"{model_id}@{revision} is not admitted ({entry.admission.state.value}): "
            f"{entry.admission.reason}"
        )


def _decoded(content: bytes, *, label: str) -> Image.Image:
    try:
        image = ImageOps.exif_transpose(Image.open(BytesIO(content)))
        if image.mode in UNRANGED:
            raise UnsupportedMedia(
                f"it decodes to Pillow mode {image.mode!r}, "
                f"{'integer' if image.mode == 'I' else 'floating-point'} samples with no "
                "defined white; convert it to an 8-bit image or a 16-bit greyscale PNG",
                name=label,
            )
        return _eight_bit(image).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise CorruptMedia(f"{label} cannot be decoded as an image: {exc}") from exc


def _eight_bit(image: Image.Image) -> Image.Image:
    if image.mode not in SIXTEEN_BIT_GREY:
        return image
    np = import_module("numpy")
    samples = np.asarray(image).astype(np.uint32)
    return Image.fromarray(((samples + 128) // 257).astype(np.uint8))


def _masked(window: Image.Image, crop: RegionCrop, *, label: str) -> Image.Image:
    assert crop.mask_runs is not None
    if sum(crop.mask_runs) != crop.width * crop.height:
        raise EmbeddingInvalid(
            f"{label}: its mask covers {sum(crop.mask_runs)} pixel(s), not its "
            f"{crop.width}x{crop.height} window"
        )
    flags = bitmap_from_runs(crop.mask_runs).translate(bytes([0, 255]) + bytes(254))
    column_major = Image.frombytes("L", (crop.height, crop.width), bytes(flags))
    mask = column_major.transpose(Image.Transpose.TRANSPOSE)
    return Image.composite(window, Image.new("RGB", window.size, NEUTRAL), mask)


def _squared(window: Image.Image) -> Image.Image:
    side = max(window.size)
    if window.width == window.height:
        return window
    canvas = Image.new("RGB", (side, side), NEUTRAL)
    canvas.paste(window, ((side - window.width) // 2, (side - window.height) // 2))
    return canvas


def region_pixels(image: Image.Image, crop: RegionCrop, *, label: str) -> Image.Image:
    """The pixels the model is shown for a region: the kernel's window, masked, then squared.

    Raises:
        EmbeddingInvalid: the window is not inside the image, or its mask is not the
            window's size.
    """
    if (
        crop.x < 0
        or crop.y < 0
        or crop.width < 1
        or crop.height < 1
        or crop.x + crop.width > image.width
        or crop.y + crop.height > image.height
    ):
        raise EmbeddingInvalid(
            f"{label}: its {crop.width}x{crop.height} window at ({crop.x}, {crop.y}) is not "
            f"inside the {image.width}x{image.height} image"
        )
    window = image.crop((crop.x, crop.y, crop.x + crop.width, crop.y + crop.height))
    if crop.mask_runs is not None:
        window = _masked(window, crop, label=label)
    return _squared(window)


class SiglipEmbedder:
    """Embeds assets and regions with the curated SigLIP 2 checkpoint, here, on this machine.

    ``read_content`` returns an asset's own bytes by content hash. Not thread safe, for the
    reason :class:`SiglipClassifier` gives.
    """

    def __init__(
        self,
        read_content: Callable[[str], bytes],
        *,
        model_id: str = DEFAULT_MODEL_ID,
        revision: str = DEFAULT_REVISION,
        device: str = CPU,
        classifier: SiglipClassifier | None = None,
    ) -> None:
        _require_admitted(model_id, revision)
        self._read_content = read_content
        self._model = EmbeddingModel(
            model_id=model_id,
            revision=revision,
            preprocessing_hash=preprocessing_hash(model_id, revision),
        )
        if classifier is not None and classifier.model_ref != f"{model_id}@{revision}":
            raise InferenceConnectionNotRunnable(
                f"the classifier given loads {classifier.model_ref}, not "
                f"{model_id}@{revision}; an embedder runs the checkpoint it declares"
            )
        self._classifier = classifier or SiglipClassifier(
            model_id, revision, device=device, precision=None
        )

    @property
    def model(self) -> EmbeddingModel:
        """What this embedder's vectors are keyed under; known without loading any weights."""
        return self._model

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        """One vector per expected key, in order.

        Raises:
            EmbeddingInvalid: the request names another model, or a window outside its image.
            CorruptMedia: an asset's bytes do not decode.
            UnsupportedMedia: an asset decodes to Pillow mode ``I`` or ``F``, which no
                stored asset does.
            WorkspaceCorrupt: an asset's bytes are not in the blob store.
            InferenceConnectionNotSetUp: the checkpoint's files are not in the Hub cache.
            InferenceConnectionNotRunnable: the checkpoint is not a SigLIP 2 dual encoder.
            LocalInferenceUnavailable: the optional runtime is not installed.
        """
        if request.model != self._model:
            raise EmbeddingInvalid(
                f"this embedder produces {self._model.model_id}@{self._model.revision} "
                "vectors under its own preprocessing; the request names another model identity"
            )
        processor, model, device = self._loaded()
        torch = imported("torch")
        pending: list[tuple[EmbeddingKey, Image.Image]] = []
        held = 0
        for target in request.assets:
            for key, image in self._images(target):
                pending.append((key, image))
                held += image.width * image.height
                if len(pending) == IMAGE_BATCH or held >= PIXEL_BUDGET:
                    yield from self._flush(pending, processor, model, device, torch)
                    pending, held = [], 0
        yield from self._flush(pending, processor, model, device, torch)

    def _loaded(self) -> tuple[Any, Any, str]:
        try:
            _, processor, model, device, half = self._classifier.loaded()
        except InferenceConnectionNotSetUp as exc:
            raise InferenceConnectionNotSetUp(
                f"{self._model.model_id}@{self._model.revision} is not in the Hugging Face "
                "cache, and embedding never downloads it; create a SigLIP inference connection "
                "for it, then run `visionset inference download <connection>`"
            ) from exc
        if half:
            raise InferenceConnectionNotRunnable(
                "the classifier given runs in half precision; embeddings are computed in float32"
            )
        return processor, model, device

    def _images(self, target: AssetTarget) -> Iterator[tuple[EmbeddingKey, Image.Image]]:
        label = f"asset {target.asset_id}"
        try:
            content = self._read_content(target.content_hash)
        except FileNotFoundError as exc:
            raise WorkspaceCorrupt(f"{label} is not in the blob store") from exc
        image = _decoded(content, label=label)
        if target.asset_key is not None:
            yield target.asset_key, image
        for region in target.regions:
            yield (
                region.key,
                region_pixels(
                    image, region.crop, label=f"a region of {label} ({region.annotation_id})"
                ),
            )

    def _flush(
        self,
        pending: Sequence[tuple[EmbeddingKey, Image.Image]],
        processor: Any,
        model: Any,
        device: str,
        torch: Any,
    ) -> Iterator[EmbeddingResult]:
        if not pending:
            return
        with _memory.translated(torch, device=device, model_ref=self._classifier.model_ref):
            inputs = processor(images=[image for _, image in pending], return_tensors="pt")
            with torch.inference_mode():
                features = model.get_image_features(**inputs.to(device)).pooler_output.float()
            rows: list[list[float]] = features.cpu().tolist()
        for (key, _), row in zip(pending, rows, strict=True):
            yield EmbeddingResult(key=key, vector=EmbeddingVector.of(row))


def blob_reader(workspace: WorkspaceService) -> Callable[[str], bytes]:
    """An asset's own bytes by content hash, read from ``workspace``'s blob store."""

    def read(content_hash: str) -> bytes:
        with workspace.blob_store.get(content_hash) as stream:
            return stream.read()

    return read


_CLASSIFIERS: dict[tuple[str, str, str], SiglipClassifier] = {}
_RUN = threading.Lock()
_RUN_GUARD = threading.Lock()


def workspace_embedder(workspace: WorkspaceService, *, device: str = CPU) -> SiglipEmbedder:
    """The curated embedder over ``workspace``'s blob store, sharing this process's one model.

    Constructing it loads nothing. The shared classifier is not thread safe: run embeddings
    inside :func:`embedding_session`.
    """

    return SiglipEmbedder(
        blob_reader(workspace), device=device, classifier=shared_classifier(device)
    )


def shared_classifier(device: str = CPU) -> SiglipClassifier:
    """This process's one curated SigLIP 2 model on ``device``; constructing it loads nothing."""
    key = (DEFAULT_MODEL_ID, DEFAULT_REVISION, device)
    with _RUN_GUARD:
        classifier = _CLASSIFIERS.get(key)
        if classifier is None:
            classifier = SiglipClassifier(
                DEFAULT_MODEL_ID, DEFAULT_REVISION, device=device, precision=None
            )
            _CLASSIFIERS[key] = classifier
    return classifier


@contextmanager
def model_held() -> Iterator[None]:
    """The shared model, held by one run at a time, image or text."""
    with _RUN:
        yield


@contextmanager
def embedding_session(
    workspace: WorkspaceService, *, device: str = CPU
) -> Iterator[SiglipEmbedder]:
    """The shared embedder, held by one run at a time so concurrent requests never load twice."""
    with model_held():
        yield workspace_embedder(workspace, device=device)
