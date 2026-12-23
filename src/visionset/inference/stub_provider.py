# usage: from visionset.inference import STUB_MODEL_ID, StubSegmenter
"""A point segmenter that runs everywhere and predicts nothing.

**Why a shipped no-op rather than a test fixture.** The whole path between a
click in the editor and a shape in the document — the connection lifecycle, the
route, the wire shapes, the suggest panel's states — could not be exercised
against a real server on a pull request, because the models that answer a point
prompt are gigabytes and one of them is gated. A fixture cannot close that: the
browser suite drives a real ``visionset server`` in its own process, where no
test double can be injected. So the stand-in has to be something the shipped
distribution can actually resolve.

**It is reachable by naming it and it is not offered.** Nothing in the curated
catalogue lists this id, so nobody choosing a model is shown a segmenter that
cannot segment; typing it works, which is what the suite needs and what anybody
diagnosing their own setup can use to ask *is the path working, or is it the
model?*. The omission from the catalogue is deliberate rather than an oversight,
which is why it is written down here.

**It needs no weights and no runtime**, and both of those are load-bearing
rather than convenient. No weights means the connection reaches ``ready``
without a network call, so the suite stays hermetic and the "VisionSet downloads
nothing on its own" promise is untouched. No runtime means the browser job does
not install two gigabytes of CUDA wheels to click a button — this module imports
nothing from the optional extra, and :func:`visionset.inference.providers._local`
resolves it *before* the runtime check for exactly that reason.

**What it answers is derived from the prompt, not fixed.** A square centred on
the click, so a suite can assert that the shape came back *where it asked* rather
than only that something came back — a stand-in answering a constant would pass
a pipeline that ignored the prompt entirely.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator, Mapping
from io import BytesIO
from pathlib import Path
from types import TracebackType
from typing import Final
from uuid import UUID

from PIL import Image

from visionset.kernel.domain import (
    AssetPrediction,
    AssetSegmentation,
    BboxGeometry,
    BoxPrompt,
    ClassificationGeometry,
    ClassListPrompt,
    CuratedModel,
    DownloadSize,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    NoPrompt,
    OccurrencePrediction,
    PointPrompt,
    PredictedRegion,
    PredictionRequest,
    PropagatedRegion,
    RegionPrompt,
    SegmentedMask,
    SequenceFrame,
    SequenceRequest,
    SequenceSeed,
    ServedCapability,
    ServedFamily,
    Task,
    TextPrompt,
    WeightsAvailability,
    WeightsCache,
)
from visionset.kernel.errors import InvalidSequenceRequest, UnsupportedPrompt

STUB_MODEL_ID: Final = "visionset/stub-segmenter"
"""The reserved model id that resolves to this, rather than to the hub.

Under the ``visionset/`` namespace deliberately: it is this build's own, it
names nothing published, and a reader who meets it in a connection list can tell
at a glance that it did not come from anywhere else.
"""

STUB_FAMILY: Final = "visionset_stub"
"""The ``model_type`` this build records for such a connection.

Recorded rather than read, because there is no config to read it from. It is a
family in the sense that matters to everything downstream — it is what
``capabilities_of`` turns into ``point_suggest``, which is what makes the editor
offer the suggest tool at all.
"""

STUB_MULTI_REVISION: Final = "multitask"
"""The revision of the stand-in that answers several questions instead of one.

The same reserved model id, so everything that treats the stand-in specially —
no weights, no runtime — treats this one the same way; the revision is what
picks the family, as a revision picks a checkpoint.
"""

STUB_MULTI_FAMILY: Final = "visionset_stub_multi"
"""The family of the multi-task stand-in: disjoint offers under three prompt kinds."""

STUB_TEXT_REVISION: Final = "text-detector"
"""The revision of the stand-in that finds a box for every phrase it is asked."""

STUB_TEXT_FAMILY: Final = "visionset_stub_text"
"""The family of the text-prompted stand-in: boxes for words, and nothing else."""

STUB_VISUAL_REVISION: Final = "visual-prompt"
"""The revision of the stand-in that answers reviewed example regions."""

STUB_VISUAL_FAMILY: Final = "visionset_stub_visual"
"""The family of the visually prompted stand-in: boxes for example regions, and nothing else."""

STUB_SEQUENCE_REVISION: Final = "sequence"
"""The revision of the stand-in that also carries seeds through a run of frames.

It keeps :data:`STUB_FAMILY`: no offer declares a sequence session, so the
revision alone decides which runner is built, as it does for a SAM 2.1 checkpoint.
"""

SEQUENCE_FRAME_SECONDS: Final = 0.5
"""How long the sequence stand-in takes over one frame.

An instant answer would settle every run before anybody could cancel it.
"""

STUB_CLASSES: Final = ("car", "person", "sign")
"""The closed vocabulary the multi-task stand-in answers in, as a closed-set model would."""

SQUARE_FRACTION: Final = 6
"""How much of the picture a suggestion covers: one sixth of its shorter edge.

Proportional rather than a pixel count, so the answer is the same shape on a
thumbnail and on a 4K frame. Large enough that a browser can see it and click
it; small enough to sit inside the picture at any sane click.
"""

SCORE: Final = 0.99
"""Confident, so that no caller's ``minimum_confidence`` filters it out.

A stand-in that were sometimes filtered would make a suite's failures depend on
a default somebody is free to change.
"""


def stub_family_of(connection: InferenceConnection) -> str:
    """Which stand-in family a connection to the reserved model id resolves to."""
    if connection.model_revision == STUB_MULTI_REVISION:
        return STUB_MULTI_FAMILY
    if connection.model_revision == STUB_TEXT_REVISION:
        return STUB_TEXT_FAMILY
    if connection.model_revision == STUB_VISUAL_REVISION:
        return STUB_VISUAL_FAMILY
    return STUB_FAMILY


class StubSegmenter:
    """Implements the ``PointSegmenter`` port structurally; predicts nothing."""

    def __init__(self, *, connection_name: str) -> None:
        self._connection_name = connection_name

    @property
    def model_ref(self) -> str:
        """What an answer says produced it.

        The real adapters spell this ``model_id@revision``; this keeps the shape
        so that anything rendering or recording a provenance string is exercised
        the same way, and makes plain in the same breath that no model ran.
        """
        return f"{STUB_MODEL_ID}@stub"

    #: Whether a box prompt is answered; the multi-task stand-in declares no box offer.
    takes_boxes: bool = True

    def segment(self, request: PredictionRequest) -> Iterator[AssetSegmentation]:
        """One square per target, centred on the first positive point; or one per box.

        A box prompt is answered with the box itself, filled and clamped to the
        picture, one per box in box order.

        Raises:
            UnsupportedPrompt: the request asks with words. Refused in the real
                adapter's own vocabulary, because a stand-in whose refusals
                differ from the thing it stands in for would let a client handle
                one and not the other.
        """
        prompt = request.prompt
        if isinstance(prompt, BoxPrompt) and self.takes_boxes:
            for target in request.targets:
                with Image.open(BytesIO(target.content)) as image:
                    size = (image.width, image.height)
                yield AssetSegmentation(
                    asset_id=target.asset_id,
                    model_ref=self.model_ref,
                    segments=tuple(
                        SegmentedMask(mask=_filled(size, box=box), score=SCORE)
                        for box in prompt.boxes
                    ),
                )
            return
        if not isinstance(prompt, PointPrompt):
            takes = "point prompts and box prompts" if self.takes_boxes else "point prompts"
            raise UnsupportedPrompt(
                f"{self.model_ref} answers {takes}; it was asked with "
                f"{prompt.kind!r}, which it has no way to interpret"
            )
        # ``positive`` carries ``min_length=1``, so there is always somewhere to
        # centre on and no empty-prompt branch to write. Reading the first one
        # rather than a centroid keeps the answer obvious to a caller checking
        # where its click landed.
        at = prompt.positive[0]
        for target in request.targets:
            with Image.open(BytesIO(target.content)) as image:
                size = (image.width, image.height)
            yield AssetSegmentation(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                segments=(SegmentedMask(mask=_square(size, at=at), score=SCORE),),
            )


class StubTextDetector:
    """Implements ``ModelProvider``: one box per phrase asked, whatever the words say.

    The text-prompted half of a detector-and-segmenter pipeline, end to end
    without a model. Each phrase gets a square laid out left to right, so a suite
    can tell which phrase a box answered.
    """

    def __init__(self, *, connection_name: str) -> None:
        self._connection_name = connection_name

    @property
    def model_ref(self) -> str:
        return f"{STUB_MODEL_ID}@{STUB_TEXT_REVISION}"

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        """A square under each phrase, in phrase order.

        Raises:
            UnsupportedPrompt: the request asks with anything but words.
        """
        prompt = request.prompt
        if not isinstance(prompt, TextPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} answers text prompts; it was asked with "
                f"{prompt.kind!r}, which it has no way to interpret"
            )
        for target in request.targets:
            with Image.open(BytesIO(target.content)) as image:
                width, height = image.width, image.height
            yield AssetPrediction(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                regions=_laid_out(prompt.phrases, width=width, height=height),
            )


class StubVisualDetector:
    """Implements ``ModelProvider``: one box per example region, where the example sat.

    Each answer is the exemplar's own box, clipped to the target and labelled as
    the exemplar is, so a suite can tell which example a box answered.
    """

    def __init__(self, *, connection_name: str) -> None:
        self._connection_name = connection_name

    @property
    def model_ref(self) -> str:
        return f"{STUB_MODEL_ID}@{STUB_VISUAL_REVISION}"

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        """A box under each exemplar's label, in exemplar order.

        Raises:
            UnsupportedPrompt: the request asks with anything but region prompts.
        """
        prompt = request.prompt
        if not isinstance(prompt, RegionPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} answers region prompts; it was asked with "
                f"{prompt.kind!r}, which it has no way to interpret"
            )
        for target in request.targets:
            with Image.open(BytesIO(target.content)) as image:
                width, height = image.width, image.height
            regions = []
            for exemplar in prompt.exemplars:
                x, y, box_width, box_height = exemplar.box
                left, top = min(max(x, 0.0), float(width)), min(max(y, 0.0), float(height))
                right = min(x + box_width, float(width))
                bottom = min(y + box_height, float(height))
                if right > left and bottom > top:
                    regions.append(
                        PredictedRegion(
                            label=exemplar.label,
                            confidence=SCORE,
                            geometry=BboxGeometry(
                                x=left, y=top, width=right - left, height=bottom - top
                            ),
                        )
                    )
            yield AssetPrediction(
                asset_id=target.asset_id, model_ref=self.model_ref, regions=tuple(regions)
            )


class StubSequenceSegmenter(StubSegmenter):
    """The default stand-in, which also implements ``SequenceSegmenter``."""

    def __init__(
        self, *, connection_name: str, frame_seconds: float = SEQUENCE_FRAME_SECONDS
    ) -> None:
        super().__init__(connection_name=connection_name)
        self._frame_seconds = frame_seconds

    @property
    def model_ref(self) -> str:
        return f"{STUB_MODEL_ID}@{STUB_SEQUENCE_REVISION}"

    def open_session(self, request: SequenceRequest) -> StubSequenceSession:
        """A session over ``request``, which has nothing to load."""
        return StubSequenceSession(
            request, model_ref=self.model_ref, frame_seconds=self._frame_seconds
        )


class StubSequenceSession:
    """Repeats each object's nearest seed on every frame, clipped to that frame."""

    def __init__(self, request: SequenceRequest, *, model_ref: str, frame_seconds: float) -> None:
        self._request = request
        self._model_ref = model_ref
        self._frame_seconds = frame_seconds
        self._stop = threading.Event()
        self._entered = False

    def __enter__(self) -> StubSequenceSession:
        self._entered = True
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._entered = False

    @property
    def cancelled(self) -> bool:
        return self._stop.is_set()

    def cancel(self) -> None:
        self._stop.set()

    def reset(self) -> None:
        self._stop.clear()

    def propagate(self) -> Iterator[OccurrencePrediction]:
        """One answer per frame, in the request's order.

        Raises:
            InvalidSequenceRequest: the session was not entered.
        """
        if not self._entered:
            raise InvalidSequenceRequest("a sequence session answers only once it is entered")
        position = {one.occurrence.id: one.occurrence.position for one in self._request.frames}
        for frame in self._request.frames:
            if self._stop.wait(self._frame_seconds):
                return
            at = frame.occurrence.position
            nearest: dict[UUID, SequenceSeed] = {}
            for seed in sorted(
                self._request.seeds, key=lambda one: abs(position[one.occurrence_id] - at)
            ):
                nearest.setdefault(seed.object_id, seed)
            regions = (_carried(seed, frame) for seed in nearest.values())
            yield OccurrencePrediction(
                occurrence_id=frame.occurrence.id,
                asset_id=frame.occurrence.asset_id,
                model_ref=self._model_ref,
                regions=tuple(one for one in regions if one is not None),
            )


def _carried(seed: SequenceSeed, frame: SequenceFrame) -> PropagatedRegion | None:
    """The seed's own shape on ``frame``, or nothing where the frame has no room for it."""
    geometry = seed.geometry
    if isinstance(geometry, BboxGeometry):
        right = min(geometry.x + geometry.width, float(frame.width))
        bottom = min(geometry.y + geometry.height, float(frame.height))
        if right <= geometry.x or bottom <= geometry.y:
            return None
        geometry = BboxGeometry(
            x=geometry.x, y=geometry.y, width=right - geometry.x, height=bottom - geometry.y
        )
    elif geometry.size != (frame.height, frame.width):
        return None
    return PropagatedRegion(
        object_id=seed.object_id,
        region=PredictedRegion(label=seed.label, confidence=SCORE, geometry=geometry),
    )


def _laid_out(names: tuple[str, ...], *, width: int, height: int) -> tuple[PredictedRegion, ...]:
    step = width / (len(names) + 1)
    side = max(1.0, min(width, height) / SQUARE_FRACTION)
    return tuple(
        PredictedRegion(
            label=name,
            confidence=SCORE,
            geometry=BboxGeometry(
                x=min(step * index, width - side), y=0.0, width=side, height=side
            ),
        )
        for index, name in enumerate(names, start=1)
    )


class StubMultiTask(StubSegmenter):
    """A point segmenter that also detects from a class list and tags unprompted.

    Implements ``ModelProvider`` beside ``PointSegmenter``, which is what makes
    the closed-set and no-prompt request kinds reachable end to end without a
    real model. Every answer is derived from the prompt and the picture's size,
    so a suite can tell which question was asked by what came back.
    """

    takes_boxes = False

    @property
    def model_ref(self) -> str:
        return f"{STUB_MODEL_ID}@{STUB_MULTI_REVISION}"

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        """Boxes for the asked classes it knows, or one tag for the whole picture.

        Raises:
            UnsupportedPrompt: the request asks with words or points, which this
                answers through ``segment`` or not at all.
        """
        prompt = request.prompt
        if isinstance(prompt, ClassListPrompt):
            known = tuple(name for name in prompt.classes if name.casefold() in STUB_CLASSES)
        elif not isinstance(prompt, NoPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} predicts from a class list or from nothing; it was asked "
                f"with {prompt.kind!r}, which it has no way to interpret"
            )
        for target in request.targets:
            with Image.open(BytesIO(target.content)) as image:
                width, height = image.width, image.height
            if isinstance(prompt, NoPrompt):
                regions: tuple[PredictedRegion, ...] = (
                    PredictedRegion(
                        label=STUB_CLASSES[0], confidence=SCORE, geometry=ClassificationGeometry()
                    ),
                )
            else:
                regions = _laid_out(known, width=width, height=height)
            yield AssetPrediction(
                asset_id=target.asset_id, model_ref=self.model_ref, regions=regions
            )


def _square(size: tuple[int, int], *, at: tuple[float, float]) -> list[list[bool]]:
    """A filled square around ``at``, clamped to the picture.

    Clamped rather than refused: the route above has already established that
    the point lies on the asset, so the only thing left to handle is a click near
    an edge, where the honest answer is the part of the square that exists.
    """
    width, height = size
    half = max(2, min(width, height) // (SQUARE_FRACTION * 2))
    x, y = int(at[0]), int(at[1])
    left, right = max(0, x - half), min(width, x + half)
    top, bottom = max(0, y - half), min(height, y + half)
    lit = [left <= column < right for column in range(width)]
    dark = [False] * width
    # One list per row and the two row shapes built once: a megapixel of
    # freshly allocated booleans is what the port asks for, and there is no
    # reason for every dark row to be a different object.
    return [lit if top <= row < bottom else dark for row in range(height)]


def _filled(size: tuple[int, int], *, box: tuple[float, float, float, float]) -> list[list[bool]]:
    """The box, filled and clamped to the picture."""
    width, height = size
    x, y, box_width, box_height = box
    left, right = max(0, int(x)), min(width, int(x + box_width))
    top, bottom = max(0, int(y)), min(height, int(y + box_height))
    lit = [left <= column < right for column in range(width)]
    dark = [False] * width
    return [lit if top <= row < bottom else dark for row in range(height)]


STUB_FAMILIES: Final[Mapping[str, ServedFamily]] = {
    STUB_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.SEGMENT,
                prompt=ModelCapability.POINT_SUGGEST,
                produces=frozenset({GeometryType.POLYGON}),
            ),
            ServedCapability(
                task=Task.DETECT,
                prompt=ModelCapability.POINT_SUGGEST,
                produces=frozenset({GeometryType.BBOX}),
            ),
            ServedCapability(
                task=Task.SEGMENT,
                prompt=ModelCapability.BOX_SUGGEST,
                produces=frozenset({GeometryType.POLYGON}),
            ),
        )
    ),
    STUB_MULTI_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.DETECT,
                prompt=ModelCapability.CLASS_LIST,
                produces=frozenset({GeometryType.BBOX}),
            ),
            ServedCapability(
                task=Task.CLASSIFY,
                prompt=ModelCapability.UNPROMPTED,
                produces=frozenset({GeometryType.CLASSIFICATION_TAG}),
            ),
            ServedCapability(
                task=Task.SEGMENT,
                prompt=ModelCapability.POINT_SUGGEST,
                produces=frozenset({GeometryType.POLYGON}),
            ),
        )
    ),
    STUB_TEXT_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.DETECT,
                prompt=ModelCapability.TEXT_DETECT,
                produces=frozenset({GeometryType.BBOX}),
            ),
        )
    ),
    STUB_VISUAL_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.DETECT,
                prompt=ModelCapability.VISUAL_PROMPT,
                produces=frozenset({GeometryType.BBOX}),
            ),
        )
    ),
}
"""The families no checkpoint declares.

It is recorded on a connection rather than read from a config, because there is no
config. Declaring it here is what makes a stub connection answer ``point_suggest``,
and that answer is what makes the editor offer the suggest tool. Its mask goes
through the same conversion a real segmenter's does, so it answers in the same
two shapes.

``visionset_stub_multi`` is the multi-task stand-in: boxes for a closed class
list, a tag for no prompt, a polygon for a point — three questions whose outputs
never cross, which is the shape the offer tuples exist to declare.

``visionset_stub_text`` finds a box for every phrase it is asked, so it and the
point stand-in, which also outlines a box, run a detector-and-segmenter pipeline
end to end.

``visionset_stub_visual`` answers reviewed example regions with boxes, which is
what makes the visual-prompt path reachable without a model that serves it.
"""


class StubProvider:
    """The driver for this build's own no-op segmenter.

    It satisfies ``WeightsSource`` while fetching nothing, which is the whole
    point: a stub connection reaches ``ready`` through the same action every other
    connection does, so the lifecycle a suite exercises is the real lifecycle.
    """

    provider_id: Final = "stub"
    families: Final = STUB_FAMILIES
    curated: Final[tuple[CuratedModel, ...]] = ()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> StubSegmenter | StubTextDetector | StubVisualDetector:
        if family == STUB_MULTI_FAMILY:
            return StubMultiTask(connection_name=connection.name)
        if family == STUB_TEXT_FAMILY:
            return StubTextDetector(connection_name=connection.name)
        if family == STUB_VISUAL_FAMILY:
            return StubVisualDetector(connection_name=connection.name)
        if connection.model_revision == STUB_SEQUENCE_REVISION:
            return StubSequenceSegmenter(connection_name=connection.name)
        return StubSegmenter(connection_name=connection.name)

    def price(self, model_id: str, model_revision: str) -> DownloadSize:
        """Nothing to fetch, so nothing to pay — stated rather than refused.

        A refusal here would make the form unable to show a size for a connection
        it is perfectly able to create.
        """
        return DownloadSize(
            model_id=model_id, model_revision=model_revision, total_bytes=0, file_count=0
        )

    def family_of(self, connection: InferenceConnection) -> str:
        """Known without reading anything: there are no files to read."""
        return stub_family_of(connection)

    def inventory(self, connection: InferenceConnection) -> WeightsCache:
        """Nothing to hold, so always complete."""
        return WeightsCache(status=WeightsAvailability.AVAILABLE, files_expected=0, bytes_total=0)

    def fetch(
        self,
        connection: InferenceConnection,
        *,
        on_bytes: Callable[[int], None] | None = None,
    ) -> None:
        """Fetches nothing and reports nothing, so the state flip is the whole run."""
        return None
