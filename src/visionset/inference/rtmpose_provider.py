# usage: from visionset.inference import RtmPoseProvider
"""A ``KeypointEstimator`` that runs RTMPose-m on ONNX Runtime, here, in this process.

**Top-down, so told where people are.** RTMPose estimates one person per box: it
is asked with a :class:`~visionset.kernel.domain.BoxPrompt` and answers each box
with the 17 COCO joints in COCO's order. It finds nobody by itself, so its family
offers ``pose`` with ``box_suggest`` only and never ``detect``; the boxes come from
a separately declared detector (:mod:`visionset.inference.pose_pipeline`).

**The upstream pre- and post-processing, without the upstream framework.** The
checkpoint is OpenMMLab's RTMPose-m COCO 256x192, converted by this project to a
single ONNX graph that holds the network and nothing else, fetched from the model
host at a pinned content revision (:mod:`visionset.inference.pinned_artifacts`).
What mmpose does around it is done here, as its config states it:

- a box becomes a centre and a size, the size is widened to the input's 3:4
  aspect and padded by 1.25 (``GetBBoxCenterScale``, ``TopdownAffine``);
- the window is warped to 192 by 256 pixels, RGB, normalised by the ImageNet mean
  and standard deviation, with pixels outside the picture black;
- each joint's SimCC answer is decoded as the arg-max of its x and y vectors,
  divided by the split ratio 2.0, its score the smaller of the two maxima (DARK
  off), and the point is mapped back through the inverse of the warp.

Two departures, both stated: a joint whose score is not positive keeps its
arg-max position, where mmpose writes ``-1``, because every keypoint slot of a
label needs a coordinate; and flip-test averaging, which the upstream test config
enables, is not applied.

**A requested device is honoured or refused.** ``cpu`` runs on ONNX Runtime's CPU
provider. ``cuda`` needs the ``onnxruntime-gpu`` build and a CUDA provider that
actually loads; ONNX Runtime falls back to the CPU silently when the CUDA
libraries are missing, and that fallback is refused here rather than run.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from io import BytesIO
from pathlib import Path
from typing import Any, Final

from PIL import Image, ImageOps

from visionset.inference import evidence
from visionset.inference._extra import ONNX_CUDA_INSTALL, onnx_runtime
from visionset.inference.families import family_of
from visionset.inference.pinned_artifacts import (
    artifact_inventory,
    artifact_path,
    artifact_price,
    fetch_artifact,
    pinned_manifest,
)
from visionset.inference.snapshot_guard import recorded_damage
from visionset.kernel.domain import (
    CPU,
    CUDA,
    ArtifactManifest,
    AssetPoses,
    BoxPrompt,
    CuratedModel,
    DownloadSize,
    EstimatedPose,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    PredictionRequest,
    PredictionTarget,
    ServedCapability,
    ServedFamily,
    Task,
    WeightsAvailability,
    WeightsCache,
)
from visionset.kernel.errors import (
    GeometryNotProduced,
    InferenceConnectionNotRunnable,
    InferenceConnectionNotSetUp,
    InferenceDeviceUnavailable,
    InferenceOutOfMemory,
    ModelNotFound,
    UnsupportedPrompt,
    UnsupportedTask,
)

RTMPOSE_FAMILY: Final = "rtmpose"

COCO_KEYPOINTS: Final[tuple[str, ...]] = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
)
"""COCO's 17 person keypoints, in COCO's order: the order RTMPose answers in."""

INPUT_WIDTH: Final = 192
INPUT_HEIGHT: Final = 256
BOX_PADDING: Final = 1.25
SIMCC_SPLIT_RATIO: Final = 2.0
MEAN: Final = (123.675, 116.28, 103.53)
STD: Final = (58.395, 57.12, 57.375)
INPUT_NAME: Final = "input"
OUTPUT_NAMES: Final = ("simcc_x", "simcc_y")
CROPS_PER_RUN: Final = 16
"""How many people one ``run`` call carries, so a crowded picture is bounded in memory."""

RTMPOSE_MODEL_ID: Final = "robomous/rtmpose-m-coco-256x192"
RTMPOSE_REVISION: Final = "1a921cb472a6"
MMPOSE_COMMIT: Final = "759b39c13fea6ba094afc1fa932f51dc1b11cbf9"

Window = tuple[float, float, float, float]
"""``(centre_x, centre_y, width, height)`` of the region a crop samples, in native pixels."""


def crop_window(box: tuple[float, float, float, float]) -> Window:
    """The region a box is cropped from: its centre, widened to 3:4 and padded by 1.25.

    ``box`` is ``(x, y, width, height)``. The widening grows whichever side is
    short, so the person is never squashed; the padding then grows both.
    """
    x, y, width, height = box
    aspect = INPUT_WIDTH / INPUT_HEIGHT
    if width > height * aspect:
        height = width / aspect
    else:
        width = height * aspect
    return (x + box[2] / 2.0, y + box[3] / 2.0, width * BOX_PADDING, height * BOX_PADDING)


def to_crop(point: tuple[float, float], window: Window) -> tuple[float, float]:
    """Where a native-pixel point lands in the 192 by 256 crop of ``window``."""
    centre_x, centre_y, width, _ = window
    scale = INPUT_WIDTH / width
    return (
        (point[0] - centre_x) * scale + INPUT_WIDTH / 2.0,
        (point[1] - centre_y) * scale + INPUT_HEIGHT / 2.0,
    )


def to_native(point: tuple[float, float], window: Window) -> tuple[float, float]:
    """The inverse of :func:`to_crop`: a crop point back in native pixels."""
    centre_x, centre_y, width, _ = window
    scale = width / INPUT_WIDTH
    return (
        (point[0] - INPUT_WIDTH / 2.0) * scale + centre_x,
        (point[1] - INPUT_HEIGHT / 2.0) * scale + centre_y,
    )


def sampling_coefficients(window: Window) -> tuple[float, float, float, float, float, float]:
    """Pillow's affine coefficients for the crop: output pixel to input pixel.

    Pillow samples output pixel ``u`` at input ``a * (u + 0.5) + c`` in pixel-edge
    coordinates; the coefficients make that the input pixel :func:`to_native`
    names for ``u``, which is OpenCV's ``warpAffine`` convention, the one the model
    was trained under.
    """
    centre_x, centre_y, width, _ = window
    step = width / INPUT_WIDTH
    return (
        step,
        0.0,
        centre_x - (INPUT_WIDTH / 2.0 + 0.5) * step + 0.5,
        0.0,
        step,
        centre_y - (INPUT_HEIGHT / 2.0 + 0.5) * step + 0.5,
    )


def decode_simcc(
    simcc_x: Sequence[Sequence[float]], simcc_y: Sequence[Sequence[float]]
) -> tuple[tuple[tuple[float, float], ...], tuple[float, ...]]:
    """One person's joints in crop pixels, and each joint's score.

    ``simcc_x`` and ``simcc_y`` hold one vector per joint. A joint is at the
    arg-max of each vector divided by the split ratio, first maximum on a tie,
    and its score is the smaller of the two maxima.
    """
    points: list[tuple[float, float]] = []
    scores: list[float] = []
    for along_x, along_y in zip(simcc_x, simcc_y, strict=True):
        best_x = max(range(len(along_x)), key=along_x.__getitem__)
        best_y = max(range(len(along_y)), key=along_y.__getitem__)
        points.append((best_x / SIMCC_SPLIT_RATIO, best_y / SIMCC_SPLIT_RATIO))
        scores.append(float(min(along_x[best_x], along_y[best_y])))
    return tuple(points), tuple(scores)


RTMPOSE_FAMILIES: Final = {
    RTMPOSE_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.POSE,
                prompt=ModelCapability.BOX_SUGGEST,
                produces=frozenset({GeometryType.KEYPOINTS}),
            ),
        )
    ),
}
"""One family, one offer: COCO-17 keypoints for a person inside each box."""

CURATED: Final[tuple[CuratedModel, ...]] = (
    CuratedModel(
        model_id=RTMPOSE_MODEL_ID,
        model_revision=RTMPOSE_REVISION,
        source_revision=MMPOSE_COMMIT,
        family=RTMPOSE_FAMILY,
        hint="medium — 17 COCO body keypoints per person box, 256x192 input, ONNX Runtime",
        evidence=evidence.rtmpose(RTMPOSE_MODEL_ID, RTMPOSE_REVISION, MMPOSE_COMMIT),
    ),
)
"""OpenMMLab's RTMPose-m COCO 256x192, as this project's ONNX conversion of it.

Not offered: every other RTMPose size and input, the Body7 and AIC+COCO-trained
heads, and RTMW, none of which was reviewed here.
"""


class RtmPoseEstimator:
    """Runs the RTMPose-m conversion here, in this process, on this machine.

    Not thread safe, for the reason :class:`LocalTransformersProvider` gives.
    """

    joints: tuple[str, ...] = COCO_KEYPOINTS

    def __init__(
        self, model_id: str, model_revision: str, *, device: str, connection_name: str = ""
    ) -> None:
        self._model_id = model_id
        self._model_revision = model_revision
        self._device = device.strip().lower()
        self._connection_name = connection_name
        self._session: Any = None

    @property
    def model_ref(self) -> str:
        return f"{self._model_id}@{self._model_revision}"

    def estimate(self, request: PredictionRequest) -> Iterator[AssetPoses]:
        """One pose per box, in box order, one answer per target.

        Raises:
            UnsupportedPrompt: the request is not asked with box prompts.
            UnsupportedTask: the request names a task other than pose.
            GeometryNotProduced: the request asks for shapes and keypoints is not one.
            InferenceConnectionNotSetUp: the conversion's file is not on this machine.
            InferenceConnectionNotRunnable: nothing here pins that model and revision,
                or ONNX Runtime refused the graph.
            InferenceDeviceUnavailable: the connection's device is not usable by ONNX
                Runtime here.
            InferenceOutOfMemory: the device ran out of memory running the graph.
            LocalInferenceUnavailable: ONNX Runtime is not installed.
            BrokenRuntimeDependency: both ONNX Runtime builds are installed, or it
                will not import.
        """
        prompt = request.prompt
        if not isinstance(prompt, BoxPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} estimates a pose for each of a set of box prompts; it was "
                f"asked with {prompt.kind!r}, which it has no way to interpret"
            )
        if request.task is not None and request.task is not Task.POSE:
            raise UnsupportedTask(
                f"{self.model_ref} answers pose only; it was asked for {request.task.value}"
            )
        if request.geometries is not None and GeometryType.KEYPOINTS not in request.geometries:
            raise GeometryNotProduced(
                f"{self.model_ref} answers in keypoints only; it was asked for "
                f"{', '.join(sorted(shape.value for shape in request.geometries))}"
            )
        session = self._ready()
        for target in request.targets:
            yield AssetPoses(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                poses=self._poses(session, target, prompt.boxes),
            )

    def _poses(
        self,
        session: Any,
        target: PredictionTarget,
        boxes: Sequence[tuple[float, float, float, float]],
    ) -> tuple[EstimatedPose, ...]:
        import numpy as np

        image = ImageOps.exif_transpose(Image.open(BytesIO(target.content))).convert("RGB")
        windows = [crop_window(box) for box in boxes]
        mean = np.asarray(MEAN, dtype=np.float32)
        std = np.asarray(STD, dtype=np.float32)
        poses: list[EstimatedPose] = []
        for start in range(0, len(windows), CROPS_PER_RUN):
            chunk = windows[start : start + CROPS_PER_RUN]
            crops = np.stack(
                [
                    (
                        np.asarray(
                            image.transform(
                                (INPUT_WIDTH, INPUT_HEIGHT),
                                Image.Transform.AFFINE,
                                sampling_coefficients(window),
                                resample=Image.Resampling.BILINEAR,
                                fillcolor=(0, 0, 0),
                            ),
                            dtype=np.float32,
                        )
                        - mean
                    )
                    / std
                    for window in chunk
                ]
            ).transpose(0, 3, 1, 2)
            along_x, along_y = self._run(session, np.ascontiguousarray(crops))
            for index, window in enumerate(chunk):
                points, scores = decode_simcc(along_x[index].tolist(), along_y[index].tolist())
                poses.append(
                    EstimatedPose(
                        points=tuple(to_native(point, window) for point in points), scores=scores
                    )
                )
        return tuple(poses)

    def _run(self, session: Any, crops: Any) -> tuple[Any, Any]:
        try:
            along_x, along_y = session.run(list(OUTPUT_NAMES), {INPUT_NAME: crops})
        except Exception as exc:  # noqa: BLE001 — ONNX Runtime raises its own untyped errors
            text = str(exc).casefold()
            if "out of memory" in text or "failed to allocate" in text:
                raise InferenceOutOfMemory(
                    f"{self.model_ref} ran out of memory on {self._device}: {exc}. Ask about "
                    "fewer people at once, or run the connection on another device"
                ) from exc
            raise InferenceConnectionNotRunnable(
                f"ONNX Runtime could not run {self.model_ref}: {exc}"
            ) from exc
        return along_x, along_y

    def _ready(self) -> Any:
        if self._session is None:
            self._session = self._load()
        return self._session

    def _load(self) -> Any:
        manifest = _pinned(self._model_id, self._model_revision)
        graph = manifest.onnx.graphs[0].file if manifest.onnx is not None else ""
        path = artifact_path(manifest, graph)
        if path is None or artifact_inventory(manifest).status is not WeightsAvailability.AVAILABLE:
            raise InferenceConnectionNotSetUp(
                f"connection {self._connection_name!r} has no copy of {self.model_ref} on this "
                "machine; run its download_weights action first"
            )
        ort = onnx_runtime()
        providers = self._providers(ort)
        try:
            session = ort.InferenceSession(str(path), providers=providers)
        except Exception as exc:  # noqa: BLE001 — ONNX Runtime raises its own untyped errors
            raise InferenceConnectionNotRunnable(
                f"ONNX Runtime could not load {self.model_ref}: {exc}"
            ) from exc
        if self._device.startswith(CUDA) and "CUDAExecutionProvider" not in session.get_providers():
            raise InferenceDeviceUnavailable(
                f"connection {self._connection_name!r} runs on {self._device}, and ONNX Runtime "
                "could not start its CUDA provider here (its CUDA or cuDNN libraries did not "
                "load), so it would have run on the CPU. Install the CUDA build with "
                f"`{ONNX_CUDA_INSTALL}`, or set the connection's device to cpu"
            )
        return session

    def _providers(self, ort: Any) -> list[Any]:
        if self._device == CPU:
            return ["CPUExecutionProvider"]
        if self._device.startswith(CUDA):
            available = tuple(ort.get_available_providers())
            if "CUDAExecutionProvider" not in available:
                raise InferenceDeviceUnavailable(
                    f"connection {self._connection_name!r} runs on {self._device}, and the "
                    f"ONNX Runtime installed here offers {', '.join(available)}, no CUDA. "
                    f"Install the CUDA build with `{ONNX_CUDA_INSTALL}`, or set the connection's "
                    "device to cpu"
                )
            # The CUDA build's `[cuda,cudnn]` extras install the libraries as wheels,
            # which the dynamic loader finds only once ONNX Runtime preloads them.
            preload = getattr(ort, "preload_dlls", None)
            if preload is not None:
                preload()
            _, _, ordinal = self._device.partition(":")
            return [
                ("CUDAExecutionProvider", {"device_id": int(ordinal or 0)}),
                "CPUExecutionProvider",
            ]
        raise InferenceDeviceUnavailable(
            f"connection {self._connection_name!r} runs on {self._device}, and this model runs "
            "on ONNX Runtime here, which serves cpu and cuda only; set the connection's device "
            "to one of those"
        )


def _pinned(model_id: str, revision: str) -> ArtifactManifest:
    manifest = pinned_manifest(model_id, revision)
    if manifest is None:
        raise ModelNotFound(
            f"the rtmpose driver runs the curated conversion {RTMPOSE_MODEL_ID} at "
            f"{RTMPOSE_REVISION} only, and {model_id} at {revision} is not one it pins; point "
            "the connection at that model"
        )
    return manifest


class RtmPoseProvider:
    """The driver for RTMPose body keypoints on this machine, over ONNX Runtime."""

    provider_id: Final = "rtmpose"
    families: Final = RTMPOSE_FAMILIES
    curated: Final = CURATED

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> RtmPoseEstimator:
        return RtmPoseEstimator(
            connection.model_id,
            connection.model_revision,
            device=connection.device or CPU,
            connection_name=connection.name,
        )

    def price(self, model_id: str, model_revision: str) -> DownloadSize:
        return artifact_price(_pinned(model_id, model_revision))

    def family_of(self, connection: InferenceConnection) -> str:
        return family_of(connection)

    def inventory(self, connection: InferenceConnection) -> WeightsCache:
        manifest = pinned_manifest(connection.model_id, connection.model_revision)
        if manifest is None:
            return WeightsCache(status=WeightsAvailability.MISSING)
        damaged = recorded_damage(connection.model_id, connection.model_revision)
        return artifact_inventory(manifest, damaged=len(damaged))

    def fetch(
        self,
        connection: InferenceConnection,
        *,
        on_bytes: Callable[[int], None] | None = None,
    ) -> Path:
        return fetch_artifact(
            _pinned(connection.model_id, connection.model_revision), on_bytes=on_bytes
        )
