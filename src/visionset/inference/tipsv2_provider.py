# usage: from visionset.inference import Tipsv2DepthProvider
"""A ``ModelProvider`` that estimates metric depth with TIPSv2's DPT depth head.

**Bounded by construction, asked nothing.** The head answers a normalised
weighted mean of bin centres spaced linearly between the config's ``min_depth``
and ``max_depth``, so every value is a positive distance within those bounds;
that the unit is metres comes from the training data, NYU Depth V2, not from
the architecture. Its family offers ``depth`` alone,
``unprompted``; whether a connection is offered it is still decided per
checkpoint, by the curated entry's depth evidence.

**Run by ``transformers``' own classes, never the repository's code.** The Hub
repository also ships remote code; the config is read and the model built with
``trust_remote_code=False``, and the manifest lists no code file, so none is
fetched.

**Resampled onto the asset's grid, and said so.** The processor resizes the
picture to the network's square input and the head answers at its own size. The
answer is resized bilinearly (``align_corners=False``), each axis on its own, to
the picture's own height and width, as the library's depth post-processing does.
A dense answer has no invalid pixel to blend, but a bilinear value between a
near and a far pixel is a distance neither measured, so every answer reports the
conversion as ``model_resampled``.
"""

from __future__ import annotations

from array import array
from collections.abc import Callable, Iterator, Mapping
from io import BytesIO
from pathlib import Path
from typing import Any, Final

from PIL import Image, ImageOps

from visionset.inference import _device, _fp16, _memory, evidence
from visionset.inference._extra import imported
from visionset.inference.availability import require_safetensors_snapshot
from visionset.inference.hub_cache import hub_cache_dir
from visionset.inference.weights import HuggingFaceWeights, not_cached
from visionset.kernel.domain import (
    AssetDepthEstimate,
    CuratedModel,
    DepthDeclaration,
    DepthLoss,
    DepthLossKind,
    DepthRaster,
    DepthSemantics,
    DownloadSize,
    InferenceConnection,
    ModelCapability,
    NoPrompt,
    PredictionRequest,
    PredictionTarget,
    ServedCapability,
    ServedFamily,
    Task,
    WeightsCache,
)
from visionset.kernel.errors import (
    InferenceConnectionNotRunnable,
    UnsupportedPrompt,
    UnsupportedTask,
)

TIPSV2_DPT_FAMILY: Final = "tipsv2_dpt"

DEPTH_CLASS: Final = "Tipsv2DptForDepthEstimation"


def require_depth_checkpoint(config: Any, *, model_ref: str) -> None:
    """Refuse a config that is not a TIPSv2 DPT checkpoint with metric depth bins.

    Raises:
        InferenceConnectionNotRunnable: another model type, or no depth bins in metres.
    """
    model_type = getattr(config, "model_type", None)
    if model_type != TIPSV2_DPT_FAMILY:
        raise InferenceConnectionNotRunnable(
            f"{model_ref} declares model type {model_type!r}; this connection's family runs "
            f"{TIPSV2_DPT_FAMILY} checkpoints only"
        )
    low, high = getattr(config, "min_depth", None), getattr(config, "max_depth", None)
    if not (isinstance(low, int | float) and isinstance(high, int | float) and 0 < low < high):
        raise InferenceConnectionNotRunnable(
            f"{model_ref} declares no depth bins in metres (min_depth {low!r}, max_depth "
            f"{high!r}); its answer could not be read as a distance"
        )


def require_every_weight(loading: Mapping[str, Any], *, model_ref: str) -> None:
    """Refuse a load that left a parameter of the depth model without its published tensor.

    ``from_pretrained`` only warns, and initialises such a parameter at random; a depth
    head with random weights still answers values inside its bins.

    Raises:
        InferenceConnectionNotRunnable: a weight is missing or has another shape.
    """
    absent = sorted(
        {*loading.get("missing_keys", ()), *(key for key, *_ in loading.get("mismatched_keys", ()))}
    )
    if absent:
        raise InferenceConnectionNotRunnable(
            f"{model_ref} left {len(absent)} weight(s) of the depth model unloaded or of "
            f"another shape (first: {absent[0]}); a depth map from it would be noise"
        )


def resampled(width: int, height: int, native: tuple[int, int]) -> tuple[DepthLoss, ...]:
    """The conversion an answer at ``native`` (width, height) made to reach the asset's grid."""
    native_width, native_height = native
    return (
        DepthLoss(
            kind=DepthLossKind.MODEL_RESAMPLED,
            reason=(
                f"the model answered at {native_width} by {native_height}; its metres were "
                f"resampled bilinearly to the picture's {width} by {height}, so a pixel on an "
                "edge between near and far may hold a distance between the two"
            ),
        ),
    )


def raster_of(depth: Any, *, torch: Any) -> DepthRaster:
    """A ``[height, width]`` tensor of metres as a validated raster."""
    height, width = depth.shape
    samples = array("f")
    samples.frombytes(depth.to("cpu", torch.float32).contiguous().numpy(force=True).tobytes())
    return DepthRaster(width=int(width), height=int(height), values=samples)


class Tipsv2DepthEstimator:
    """Loads one TIPSv2 DPT depth estimator, once, here, in this process.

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
        self._loaded: tuple[Any, Any, str, bool] | None = None

    @property
    def model_ref(self) -> str:
        return f"{self._model_id}@{self._model_revision}"

    def _ready(self) -> tuple[Any, Any, str, bool]:
        if self._loaded is None:
            self._loaded = self._load()
        return self._loaded

    def _load(self) -> tuple[Any, Any, str, bool]:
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
            "trust_remote_code": False,
        }
        require_safetensors_snapshot(self._model_id, self._model_revision)
        try:
            config = transformers.AutoConfig.from_pretrained(self._model_id, **common)
            require_depth_checkpoint(config, model_ref=self.model_ref)
            with _memory.translated(torch, device=device, model_ref=self.model_ref):
                processor = transformers.AutoImageProcessor.from_pretrained(
                    self._model_id, **common
                )
                model, loading = getattr(transformers, DEPTH_CLASS).from_pretrained(
                    self._model_id,
                    config=config,
                    dtype=torch.float16 if half else torch.float32,
                    use_safetensors=True,
                    output_loading_info=True,
                    **common,
                )
                require_every_weight(loading, model_ref=self.model_ref)
                return processor, model.to(device).eval(), device, half
        except PermissionError:
            raise
        except OSError as exc:
            raise not_cached(self._connection_name, self.model_ref, exc) from exc

    def estimate_depth(self, request: PredictionRequest) -> Iterator[AssetDepthEstimate]:
        """Metres on each target's own grid, one answer per target.

        Raises:
            UnsupportedPrompt: the request asks with anything but nothing.
            UnsupportedTask: the request names a task other than depth.
            InferenceConnectionNotRunnable: the checkpoint is not a TIPSv2 DPT one
                with depth bins in metres, leaves a weight unloaded, or answers a
                distance that is not a positive number.
            InferenceConnectionNotSetUp: its files are missing from the Hub cache.
            LocalInferenceUnavailable: the optional runtime is not installed.
        """
        if not isinstance(request.prompt, NoPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} estimates depth from nothing; it was asked with "
                f"{request.prompt.kind!r}, which it has no way to interpret"
            )
        if request.task is not None and request.task is not Task.DEPTH:
            raise UnsupportedTask(
                f"{self.model_ref} answers depth only; it was asked for {request.task.value}"
            )
        processor, model, device, half = self._ready()
        torch = imported("torch")
        for target in request.targets:
            yield self._one(
                target,
                processor=processor,
                model=model,
                device=device,
                half=half,
                torch=torch,
            )

    def _one(
        self,
        target: PredictionTarget,
        *,
        processor: Any,
        model: Any,
        device: str,
        half: bool,
        torch: Any,
    ) -> AssetDepthEstimate:
        with _memory.translated(torch, device=device, model_ref=self.model_ref):
            # The map must be exactly the asset's size, and ingest measures the
            # asset after applying its EXIF orientation.
            image = ImageOps.exif_transpose(Image.open(BytesIO(target.content))).convert("RGB")
            width, height = image.size
            inputs = processor(images=image, return_tensors="pt").to(device)
            with (
                torch.inference_mode(),
                _fp16.forward_guard(torch, device_type=device.split(":")[0], half=half),
            ):
                predicted = model(**inputs).predicted_depth.float()
                native = (int(predicted.shape[-1]), int(predicted.shape[-2]))
                depth = torch.nn.functional.interpolate(
                    predicted.reshape(1, 1, native[1], native[0]),
                    size=(height, width),
                    mode="bilinear",
                    align_corners=False,
                )[0, 0]
                if not bool(torch.isfinite(depth).all() and (depth > 0).all()):
                    raise InferenceConnectionNotRunnable(
                        f"{self.model_ref} answered a distance that is not a positive number; "
                        "nothing was attached"
                    )
            return AssetDepthEstimate(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                depth=raster_of(depth, torch=torch),
                conversions=resampled(width, height, native),
            )


TIPSV2_FAMILIES: Final[Mapping[str, ServedFamily]] = {
    TIPSV2_DPT_FAMILY: ServedFamily(
        offers=(ServedCapability(task=Task.DEPTH, prompt=ModelCapability.UNPROMPTED),)
    ),
}
"""One family, one offer: depth, asked nothing, answered as a raster.

The normals and segmentation heads in the same checkpoint are not offered.
"""

MODEL_ID: Final = "google/tipsv2-b14-dpt"
REVISION: Final = "da81b552538c453432e7a1efea39737c89580424"

CURATED: Final[tuple[CuratedModel, ...]] = (
    CuratedModel(
        model_id=MODEL_ID,
        model_revision=REVISION,
        family=TIPSV2_DPT_FAMILY,
        hint="TIPSv2 B/14 DPT — metric depth in metres, trained indoors on NYU Depth V2 (0-10 m)",
        evidence=evidence.tipsv2_dpt(MODEL_ID, REVISION),
        depth=DepthDeclaration(
            semantics=DepthSemantics.METRIC,
            evidence=evidence.tipsv2_dpt_depth(MODEL_ID, REVISION),
        ),
    ),
)
"""The one checkpoint admitted for depth: Apache-2.0 in Google's own organisation, its
head declared in metres at the pinned commit. The larger TIPSv2 DPT sizes are not
curated."""


class Tipsv2DepthProvider:
    """The driver for TIPSv2 DPT metric depth estimators on this machine."""

    provider_id: Final = "tipsv2"
    families: Final = TIPSV2_FAMILIES
    curated: Final = CURATED

    def __init__(self) -> None:
        self._weights = HuggingFaceWeights()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> Tipsv2DepthEstimator:
        assert connection.device is not None
        return Tipsv2DepthEstimator(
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
