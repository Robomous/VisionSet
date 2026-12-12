# usage: from visionset.inference.sam_video import SEQUENCE_ADMITTED, LocalSam2VideoProvider
"""SAM 2.1 mask propagation: a sequence session, opened only on the admitted checkpoints.

Admission covers a checkpoint on a runtime path, so the point-prompt verdict on a SAM 2.1
checkpoint does not carry over to its video path. :data:`SEQUENCE_ADMITTED` names the
checkpoints, and the runtimes on each, whose video path passed the recorded spike
(``docs/content/architecture/backend/model-admission.md#sam-21-mask-propagation``). Every
other checkpoint gets the plain single-image runner, which ``require_sequence_segmenter``
refuses; an admitted checkpoint on a runtime it was not admitted on refuses to open a session.

Each seeded object runs alone in the one ``Sam2VideoInferenceSession``, reset between
objects: its seeds are conditioned first, then it is carried forward from its earliest
seed to the last frame and backward to the first. Answers are held as domain geometry
and yielded in the request's order once every object has run.
"""

from __future__ import annotations

import gc
import threading
from collections.abc import Iterator, Mapping
from io import BytesIO
from types import TracebackType
from typing import Any, Final
from uuid import UUID

from PIL import Image, ImageOps, UnidentifiedImageError

from visionset.inference import _fp16, _memory
from visionset.inference._extra import imported
from visionset.inference.rfdetr_provider import mask_of
from visionset.inference.sam_provider import LocalSamProvider
from visionset.kernel.domain import (
    BboxGeometry,
    MaskGeometry,
    OccurrencePrediction,
    PredictedRegion,
    PropagatedRegion,
    SequenceFrame,
    SequenceRequest,
    SequenceSeed,
)
from visionset.kernel.domain.rle import bitmap_from_runs, decode_counts
from visionset.kernel.errors import InvalidSequenceRequest, SequenceSessionUnsupported

CPU: Final = "cpu"
CUDA: Final = "cuda"
CUDA_FP16: Final = "cuda-fp16"
_EVERY_RUNTIME: Final = frozenset({CPU, CUDA, CUDA_FP16})

SEQUENCE_ADMITTED: Final[Mapping[tuple[str, str], frozenset[str]]] = {
    ("facebook/sam2.1-hiera-tiny", "de431c4043854a71d8101e17995dfe596bf101a5"): frozenset(
        {CPU, CUDA}
    ),
    ("facebook/sam2.1-hiera-small", "ee5bba1d82bb8749febdf90f45e84b687142ba03"): _EVERY_RUNTIME,
    ("facebook/sam2.1-hiera-base-plus", "b7320756a13354e7530a63935656d35b2f91a290"): (
        _EVERY_RUNTIME
    ),
    ("facebook/sam2.1-hiera-large", "665f8e2ad61cf5f53d65644ff27c8ee525124610"): _EVERY_RUNTIME,
}
"""Each ``(model_id, revision)`` whose video path passed the recorded spike, and where."""

VIDEO_FAMILIES: Final = frozenset({"sam2", "sam2_video"})


def opens_sessions(model_id: str, revision: str, family: str) -> bool:
    """Whether a connection on this checkpoint is built with a sequence session."""
    return family in VIDEO_FAMILIES and (model_id, revision) in SEQUENCE_ADMITTED


def runtime_of(device: str, precision: str | None) -> str:
    """The runtime a connection's device and precision run the video path on."""
    kind = device.strip().split(":")[0]
    if kind == CUDA:
        return CUDA_FP16 if _fp16.wants_half(precision) else CUDA
    return kind


class LocalSam2VideoProvider(LocalSamProvider):
    """The point-prompt runner, plus a sequence session on its checkpoint's video path.

    ``runtimes`` are the runtimes the session may open on; any other is refused.
    """

    def __init__(self, *args: Any, runtimes: frozenset[str], **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._runtimes = runtimes

    def open_session(self, request: SequenceRequest) -> Sam2VideoSession:
        """A session over ``request``; nothing loads until it is entered.

        Raises:
            SequenceSessionUnsupported: this checkpoint is not admitted for propagation on
                the connection's device and precision.
            InvalidSequenceRequest: one object is seeded with two labels or geometry types.
        """
        runtime = runtime_of(self._device, self._precision)
        if runtime not in self._runtimes:
            offered = ", ".join(sorted(self._runtimes)) or "none"
            raise SequenceSessionUnsupported(
                f"{self.model_ref} is admitted for propagation on {offered}, not {runtime}; "
                "change the connection's device or precision, or choose another checkpoint"
            )
        return Sam2VideoSession(self, request, _by_object(request.seeds))

    def _load_video(self) -> tuple[Any, Any, str, bool]:
        return self._load_pair("Sam2VideoProcessor", "Sam2VideoModel")


class Sam2VideoSession:
    """One request on one ``Sam2VideoModel``, released on every exit path."""

    def __init__(
        self,
        provider: LocalSam2VideoProvider,
        request: SequenceRequest,
        objects: dict[UUID, list[SequenceSeed]],
    ) -> None:
        self._provider = provider
        self._request = request
        self._objects = objects
        self._stop = threading.Event()
        self._held: _Held | None = None

    def __enter__(self) -> Sam2VideoSession:
        torch = imported("torch")
        for frame in self._request.frames:
            _decoded(frame).close()
        processor, model, device, half = self._provider._load_video()
        dtype = torch.float16 if half else torch.float32
        try:
            session = processor.init_video_session(
                inference_device=device, video_storage_device="cpu", dtype=dtype
            )
        except BaseException:
            del processor, model
            _release(torch, device)
            raise
        session.processed_frames = _Frames(self._request.frames, processor, dtype)
        self._held = _Held(torch, processor, model, device, half, session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        held, self._held = self._held, None
        if held is not None:
            # A traceback can keep a propagate frame, and its ``held``, alive; emptying
            # the holder is what frees the weights and the session state on every path.
            torch, device = held.torch, held.device
            held.empty()
            _release(torch, device)

    @property
    def cancelled(self) -> bool:
        return self._stop.is_set()

    def cancel(self) -> None:
        self._stop.set()

    def reset(self) -> None:
        self._stop.clear()
        if self._held is not None:
            self._held.session.reset_inference_session()

    def propagate(self) -> Iterator[OccurrencePrediction]:
        """One answer per frame, in order, after every seeded object has run.

        Raises:
            InvalidSequenceRequest: the session was not entered.
            InferenceOutOfMemory: the device or host ran out of memory.
        """
        held = self._held
        if held is None:
            raise InvalidSequenceRequest("a sequence session answers only once it is entered")
        found: list[dict[UUID, PropagatedRegion]] = [{} for _ in self._request.frames]
        for object_id, seeds in self._objects.items():
            if not self._carry(held, object_id, seeds, found):
                return
        model_ref = self._provider.model_ref
        for frame, regions in zip(self._request.frames, found, strict=True):
            if self.cancelled:
                return
            yield OccurrencePrediction(
                occurrence_id=frame.occurrence.id,
                asset_id=frame.occurrence.asset_id,
                model_ref=model_ref,
                regions=tuple(regions.values()),
            )

    def _carry(
        self,
        held: _Held,
        object_id: UUID,
        seeds: list[SequenceSeed],
        found: list[dict[UUID, PropagatedRegion]],
    ) -> bool:
        index = {frame.occurrence.id: at for at, frame in enumerate(self._request.frames)}
        held.session.reset_inference_session()
        placed = sorted(((index[one.occurrence_id], one) for one in seeds), key=lambda one: one[0])
        for at, seed in placed:
            self._seeded(held, at, seed)
        start = placed[0][0]
        steps = [(at, False) for at in range(start, len(found))]
        steps += [(at, True) for at in range(start - 1, -1, -1)]
        label, as_box = seeds[0].label, isinstance(seeds[0].geometry, BboxGeometry)
        for at, reverse in steps:
            if self.cancelled:
                return False
            frame = self._request.frames[at]
            output = self._step(held, at, reverse=reverse)
            region = _region(held, output, frame, label=label, as_box=as_box)
            del output
            if region is not None:
                found[at][object_id] = PropagatedRegion(object_id=object_id, region=region)
        return True

    def _seeded(self, held: _Held, at: int, seed: SequenceSeed) -> None:
        frame = self._request.frames[at]
        geometry = seed.geometry
        if isinstance(geometry, MaskGeometry):
            height, width = geometry.size
            column_major = bitmap_from_runs(decode_counts(geometry.counts, height, width))
            mask = held.torch.frombuffer(column_major, dtype=held.torch.uint8)
            prompt: dict[str, Any] = {"input_masks": mask.reshape(width, height).t().bool()}
        else:
            corners = [geometry.x, geometry.y, geometry.x + geometry.width]
            prompt = {"input_boxes": [[[*corners, geometry.y + geometry.height]]]}
        held.processor.add_inputs_to_inference_session(
            held.session,
            frame_idx=at,
            obj_ids=[1],
            original_size=(frame.height, frame.width),
            **prompt,
        )
        self._step(held, at, reverse=False)

    def _step(self, held: _Held, at: int, *, reverse: bool) -> Any:
        torch, device = held.torch, held.device
        with (
            _memory.translated(torch, device=device, model_ref=self._provider.model_ref),
            _fp16.forward_guard(torch, device_type=device.split(":")[0], half=held.half),
        ):
            return held.model(inference_session=held.session, frame_idx=at, reverse=reverse)


class _Frames:
    """The run's frames, decoded and resized on the CPU only when the model reads one.

    Holding every resized frame would cost 12 MiB of host memory a frame in fp32, 3.6 GiB
    over the longest run a request allows.
    """

    def __init__(self, frames: tuple[SequenceFrame, ...], processor: Any, dtype: Any) -> None:
        self._frames, self._processor, self._dtype = frames, processor, dtype

    def __len__(self) -> int:
        return len(self._frames)

    def __getitem__(self, at: int) -> Any:
        with _decoded(self._frames[at]) as image:
            resized = self._processor.video_processor(
                videos=[image], device="cpu", return_tensors="pt"
            )
        return resized.pixel_values_videos[0][0].to(dtype=self._dtype)


class _Held:
    __slots__ = ("device", "half", "model", "processor", "session", "torch")

    def __init__(
        self, torch: Any, processor: Any, model: Any, device: str, half: bool, session: Any
    ) -> None:
        self.torch, self.processor, self.model = torch, processor, model
        self.device, self.half, self.session = device, half, session

    def empty(self) -> None:
        self.processor = self.model = self.session = None


def _by_object(seeds: tuple[SequenceSeed, ...]) -> dict[UUID, list[SequenceSeed]]:
    grouped: dict[UUID, list[SequenceSeed]] = {}
    for seed in seeds:
        grouped.setdefault(seed.object_id, []).append(seed)
    for object_id, placed in grouped.items():
        if len({(seed.label, seed.geometry.type) for seed in placed}) > 1:
            raise InvalidSequenceRequest(
                f"object {object_id} is seeded with more than one label or geometry type"
            )
    return grouped


def _decoded(frame: SequenceFrame) -> Image.Image:
    try:
        image = ImageOps.exif_transpose(Image.open(BytesIO(frame.content))).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise InvalidSequenceRequest(
            f"occurrence {frame.occurrence.id} is not a decodable image"
        ) from exc
    if image.size != (frame.width, frame.height):
        raise InvalidSequenceRequest(
            f"occurrence {frame.occurrence.id} decodes to {image.width} by {image.height}, "
            f"not the {frame.width} by {frame.height} the request states"
        )
    return image


def _region(
    held: _Held, output: Any, frame: SequenceFrame, *, label: str, as_box: bool
) -> PredictedRegion | None:
    torch = held.torch
    lifted = held.processor.post_process_masks(
        [output.pred_masks], original_sizes=[[frame.height, frame.width]], binarize=False
    )[0]
    binary = lifted.reshape(-1, frame.height, frame.width)[0] > 0
    confidence = min(1.0, max(0.0, float(torch.sigmoid(output.object_score_logits.flatten()[0]))))
    if as_box:
        box = _box_of(binary, torch=torch)
        return (
            None
            if box is None
            else PredictedRegion(label=label, confidence=confidence, geometry=box)
        )
    mask = mask_of(binary, torch=torch)
    return (
        None if mask is None else PredictedRegion(label=label, confidence=confidence, geometry=mask)
    )


def _box_of(binary: Any, *, torch: Any) -> BboxGeometry | None:
    rows = torch.nonzero(binary.any(dim=1)).flatten().tolist()
    columns = torch.nonzero(binary.any(dim=0)).flatten().tolist()
    if not rows:
        return None
    x0, y0 = columns[0], rows[0]
    return BboxGeometry(x=x0, y=y0, width=columns[-1] + 1 - x0, height=rows[-1] + 1 - y0)


def _release(torch: Any, device: str) -> None:
    gc.collect()
    if device.startswith("cuda"):
        torch.cuda.empty_cache()
