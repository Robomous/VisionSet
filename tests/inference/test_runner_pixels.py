"""Every local runner hands its model the picture that was labeled.

Each runner is asked as a caller asks it, up to the call that hands the pixels to
the processor or the session. What the model answers is each driver's own test.
"""

from __future__ import annotations

import io
import struct
from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from tests.inference.stubs import StubTorch

from visionset.inference import (
    owl_provider,
    rfdetr_provider,
    sam_provider,
    siglip_provider,
    tipsv2_provider,
    transformers_provider,
    upernet_provider,
)
from visionset.inference.dfine_provider import DFineDetector
from visionset.inference.owl_provider import OwlDetector
from visionset.inference.rfdetr_provider import RfDetrDetector, RfDetrSegmenter
from visionset.inference.rtmpose_provider import MEAN, STD, RtmPoseEstimator
from visionset.inference.sam_provider import LocalSamProvider
from visionset.inference.sam_video import _decoded as decoded_frame
from visionset.inference.siglip_provider import SiglipClassifier
from visionset.inference.tipsv2_provider import Tipsv2DepthEstimator
from visionset.inference.transformers_provider import LocalTransformersProvider
from visionset.inference.upernet_provider import UperNetSegmenter
from visionset.kernel.domain import (
    BoxPrompt,
    ClassListPrompt,
    FrameOccurrence,
    NoPrompt,
    PointPrompt,
    PredictionRequest,
    PredictionTarget,
    Prompt,
    SequenceFrame,
    TextPrompt,
)
from visionset.kernel.errors import InferenceConnectionNotRunnable

SAMPLES = (0, 4095, 32768, 65535)
SHADES = [0, 16, 128, 255]


def grey_16(samples: tuple[int, ...] = SAMPLES) -> bytes:
    """A 16-bit greyscale PNG of one 8-pixel band per sample."""
    row = struct.pack(f"<{8 * len(samples)}H", *(one for one in samples for _ in range(8)))
    out = io.BytesIO()
    Image.frombytes("I;16", (8 * len(samples), 16), row * 16).save(out, format="PNG")
    return out.getvalue()


class _Handed(Exception):  # noqa: N818 - a signal, not an error
    """The pixels reached the model's side; nothing after that is under test."""

    def __init__(self, given: Any) -> None:
        super().__init__("handed over")
        self.given = given


class _Processor:
    @staticmethod
    def tokenizer(texts: list[str], **_: Any) -> dict[str, list[list[int]]]:
        return {"input_ids": [[0] for _ in texts]}

    def __call__(self, *, images: Any, **_: Any) -> Any:
        raise _Handed(images[0] if isinstance(images, list) else images)


OPTIONS: dict[str, Any] = {"device": "cpu", "precision": None}
WORDS = TextPrompt(phrases=("cat",))
CLASSES = ClassListPrompt(classes=("cat",))


def _owl() -> Any:
    runner = OwlDetector("m", "r", family=owl_provider.OWLVIT_FAMILY, **OPTIONS)
    runner._ready_processor = _Processor  # type: ignore[method-assign]
    runner._ready_model = lambda: (None, "cpu", False)  # type: ignore[method-assign]
    return runner.predict


def _siglip() -> Any:
    runner = SiglipClassifier("m", "r", **OPTIONS)
    runner._ready = lambda: (None, _Processor(), None, "cpu", False)  # type: ignore[method-assign]
    runner._text_embeddings = lambda *_: None  # type: ignore[method-assign]
    return runner.predict


def _with(runner: Any, *more: Any, ask: str = "predict") -> Any:
    runner._ready = lambda: (_Processor(), None, "cpu", False, *more)
    return getattr(runner, ask)


RUNNERS: dict[str, tuple[Any, Callable[[], Any], Prompt]] = {
    "grounding-dino": (
        transformers_provider,
        lambda: _with(LocalTransformersProvider("m", "r", **OPTIONS)),
        WORDS,
    ),
    "owl": (owl_provider, _owl, WORDS),
    "siglip": (siglip_provider, _siglip, WORDS),
    "rf-detr": (
        rfdetr_provider,
        lambda: _with(RfDetrDetector("m", "r", **OPTIONS), {"cat": 0}),
        CLASSES,
    ),
    "rf-detr-seg": (
        rfdetr_provider,
        lambda: _with(RfDetrSegmenter("m", "r", **OPTIONS), {"cat": 0}),
        CLASSES,
    ),
    "d-fine": (
        rfdetr_provider,
        lambda: _with(DFineDetector("m", "r", **OPTIONS), {"cat": 0}),
        CLASSES,
    ),
    "upernet": (
        upernet_provider,
        lambda: _with(UperNetSegmenter("m", "r", **OPTIONS), {0: "cat"}),
        CLASSES,
    ),
    "tipsv2": (
        tipsv2_provider,
        lambda: _with(Tipsv2DepthEstimator("m", "r", **OPTIONS), ask="estimate_depth"),
        NoPrompt(),
    ),
    "sam": (
        sam_provider,
        lambda: _with(LocalSamProvider("m", "r", family="sam2", **OPTIONS), ask="segment"),
        PointPrompt(positive=((4.0, 4.0),)),
    ),
}


def asked(prompt: Prompt, content: bytes) -> PredictionRequest:
    return PredictionRequest(
        targets=(PredictionTarget(asset_id=uuid4(), content=content, media_type="image/png"),),
        prompt=prompt,
    )


@pytest.mark.parametrize("name", RUNNERS)
def test_a_16_bit_greyscale_png_reaches_the_model_scaled_not_clipped(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    module, runner, prompt = RUNNERS[name]
    monkeypatch.setattr(module, "imported", lambda _: StubTorch())

    with pytest.raises(_Handed) as handed:
        list(runner()(asked(prompt, grey_16())))

    given = handed.value.given
    assert (given.mode, given.size) == ("RGB", (32, 16))
    assert [given.getpixel((4 + 8 * at, 8)) for at in range(4)] == [(v, v, v) for v in SHADES]


def test_a_16_bit_greyscale_png_reaches_the_pose_model_scaled_not_clipped() -> None:
    crops: list[Any] = []

    class Session:
        def run(self, _: list[str], feeds: dict[str, Any]) -> Any:
            crops.extend(feeds["input"])
            raise _Handed(None)

    estimator = RtmPoseEstimator("m", "r", device="cpu", connection_name="p")
    estimator._ready = Session  # type: ignore[assignment, method-assign]
    person = BoxPrompt(boxes=((8.0, 4.0, 8.0, 8.0),))

    with pytest.raises(InferenceConnectionNotRunnable, match="handed over"):
        list(estimator.estimate(asked(person, grey_16((32768,) * 4))))

    (crop,) = crops
    centre = crop[:, crop.shape[1] // 2, crop.shape[2] // 2]
    assert [
        float(value) * std + mean for value, mean, std in zip(centre, MEAN, STD, strict=True)
    ] == pytest.approx([128.0] * 3, abs=0.01)


def test_a_16_bit_greyscale_frame_reaches_the_video_model_scaled_not_clipped() -> None:
    frame = SequenceFrame(
        occurrence=FrameOccurrence(source_id=uuid4(), position=0, timestamp=None, asset_id=uuid4()),
        content=grey_16(),
        media_type="image/png",
        width=32,
        height=16,
    )

    given = decoded_frame(frame)

    assert [given.getpixel((4 + 8 * at, 8)) for at in range(4)] == [(v, v, v) for v in SHADES]
