# usage: from visionset.kernel.domain import PredictionRequest, AssetPrediction
"""What a model is asked, and what it answers — in domain terms and nothing else.

These are the shapes :class:`~visionset.kernel.ports.ModelProvider` is written
over, and every one of them exists to keep a *tensor* out of that port's
signatures. A provider running in this process and a provider behind an HTTP
endpoint must be implementable against the identical protocol, so nothing here
may name a file, a device, a process, or an array library. That dual test applies
to the data here as much as to the port's methods.

**A request carries bytes, not a path.** The obvious spelling — hand the provider
an ``Asset`` and let it read the file — is exactly the one that fails the dual
test: a hosted provider has no filesystem in common with this machine, and a port
whose contract is "there is a file at this path" cannot be implemented remotely
at all. So the caller, which does have a ``BlobStore``, reads the bytes and the
port carries them. The cost is real (an image in memory per target) and it is the
right cost: it is what makes the same call work in both places.

**The invocation unit is a batch.** ``ModelProvider.predict`` used to take one
asset, which is simplest locally and worst remotely — a hosted service would pay
one round trip per image. A batch is the shape that serves both, and a local
provider is free to loop inside it. What size a batch should be is the caller's
question, not the port's: throughput was measured *decreasing* with batch size on
mixed-size images, so a caller on that profile sends one at a time, and one that
later measures otherwise sends more without any port change.

**Six ways to ask, and none is a model's API.** A prompt is words
(:class:`TextPrompt`), a place on the image (:class:`PointPrompt`), regions of it
(:class:`BoxPrompt`), names from the model's own closed class list
(:class:`ClassListPrompt`), reviewed example regions of other images
(:class:`RegionPrompt`), or nothing at all (:class:`NoPrompt`). That split
is about how a person expresses what they want, not about how any particular
architecture accepts it — the model-specific knobs (score thresholds per head,
tokenizer settings) stay in the adapter, and the only tuning the port carries is
:attr:`PredictionRequest.minimum_confidence`, which every model can honour.
A provider that cannot serve a prompt kind refuses it; it does not guess.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from visionset.kernel.domain.example import PositiveExampleRef
from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.geometry import Geometry
from visionset.kernel.domain.offers import TASK_GEOMETRIES, ModelCapability, ServedCapability
from visionset.kernel.domain.schema import GeometryType
from visionset.kernel.errors import PromptPointOutOfBounds, UnsupportedPrompt


class PredictionTarget(BaseModel):
    """One image a provider is being asked about, and the id to answer under.

    ``asset_id`` travels for correlation only. A provider must never treat it as
    something it can look up — it has no store, by design — and a caller must
    never assume answers come back in the order it sent them, which is why the
    id is on the answer too.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    #: The image itself. See the module docstring for why this is not a path.
    content: bytes
    #: What the bytes are, so a provider need not sniff them. An IANA media type
    #: — ``image/jpeg``, ``image/png`` — because that is the one spelling that
    #: means the same thing to a local decoder and to an HTTP body.
    media_type: str


class TextPrompt(BaseModel):
    """Find the things these words name.

    Each phrase is asked for independently and answers under itself, so the
    caller gets back the phrase it wrote rather than a class index it would have
    to map. Phrases are the *prompt*, never the schema: whether a returned label
    is a class this project declares is a question for the write gate, and
    nothing here consults a schema.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["text"] = "text"
    phrases: tuple[str, ...] = Field(min_length=1)


class PointPrompt(BaseModel):
    """Find the thing under these points.

    ``positive`` says *this*; ``negative`` says *not that* — the second is what
    lets somebody carve a hole out of an over-eager first answer without
    starting over. Coordinates are in the asset's native reference frame, the
    same as every geometry in this domain: pixels for an image, floats because
    a click is not obliged to land on one.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    kind: Literal["points"] = "points"
    positive: tuple[tuple[float, float], ...] = Field(min_length=1)
    negative: tuple[tuple[float, float], ...] = ()


def require_points_on_asset(prompt: PointPrompt, *, width: int | None, height: int | None) -> None:
    """Every point in the gesture is a place on that asset, or none of it is asked.

    A rule about the prompt rather than about the model, which is why it sits
    here beside :class:`PointPrompt` and not in any provider: a coordinate past
    the frame is meaningless to every model there will ever be, and the point of
    refusing it in one place is that no adapter has to remember to.

    **One bad point refuses the whole gesture.** Dropping it and answering the
    rest would answer a question the caller did not ask — a prompt with a point
    removed is a different prompt — and negatives are checked exactly like
    positives, because a *not that* pointing at nothing steers the answer just
    as wrongly as a *this* would.

    **The frame is inclusive at both ends.** The last row of pixels is part of
    the asset, and an exclusive rule would make the far edge a place where a
    press silently stopped working. The editor's own hit test draws the boundary
    the same way, and the two must agree or there is a coordinate one accepts
    and the other refuses. A non-finite coordinate falls out of the comparisons
    rather than being tested for, and is refused.

    An asset whose dimensions were never recorded is not checked. There is
    nothing to check against, and refusing every prompt on it would punish the
    caller for a gap in the asset's own metadata.

    Raises:
        PromptPointOutOfBounds: some point is not on an asset that size.
    """
    if width is None or height is None:
        return
    for which, points in (("positive", prompt.positive), ("negative", prompt.negative)):
        for x, y in points:
            if not (0.0 <= x <= width and 0.0 <= y <= height):
                raise PromptPointOutOfBounds(
                    f"the {which} point at ({x:g}, {y:g}) is not on this asset, which is "
                    f"{width} by {height} pixels; send coordinates with x in [0, {width}] "
                    f"and y in [0, {height}]"
                )


class BoxPrompt(BaseModel):
    """Find the thing inside each of these boxes, one answer per box.

    Each box is ``(x, y, width, height)``: the top-left corner and the size, in
    the asset's native pixels, which is :class:`~visionset.kernel.domain.BboxGeometry`'s
    convention. A segmenter answers a box prompt with exactly one segment per box,
    in the order the boxes were sent, so the position of an answer is what says
    which box it belongs to; a box it could not answer keeps its place with a
    mask holding no rows.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    kind: Literal["boxes"] = "boxes"
    boxes: tuple[tuple[float, float, float, float], ...] = Field(min_length=1)

    @field_validator("boxes")
    @classmethod
    def _every_box_has_an_area(
        cls, boxes: tuple[tuple[float, float, float, float], ...]
    ) -> tuple[tuple[float, float, float, float], ...]:
        for box in boxes:
            _require_area(box)
        return boxes


def _require_area(box: tuple[float, float, float, float]) -> None:
    x, y, width, height = box
    if not (width > 0.0 and height > 0.0):
        raise ValueError(
            f"the box at ({x:g}, {y:g}) is {width:g} by {height:g}; a box needs a "
            "positive width and height"
        )


def require_boxes_on_asset(prompt: BoxPrompt, *, width: int | None, height: int | None) -> None:
    """Every box in the prompt lies on that asset, or none of it is asked.

    :func:`require_points_on_asset`'s rule for the two corners of each box: the
    frame is inclusive at both ends, and an asset whose dimensions were never
    recorded is not checked.

    Raises:
        PromptPointOutOfBounds: some box reaches past an asset that size.
    """
    if width is None or height is None:
        return
    for x, y, box_width, box_height in prompt.boxes:
        right, bottom = x + box_width, y + box_height
        if not (0.0 <= x <= right <= width and 0.0 <= y <= bottom <= height):
            raise PromptPointOutOfBounds(
                f"the box from ({x:g}, {y:g}) to ({right:g}, {bottom:g}) is not on this "
                f"asset, which is {width} by {height} pixels; send boxes inside x in "
                f"[0, {width}] and y in [0, {height}]"
            )


class ClassListPrompt(BaseModel):
    """Find these, out of the closed list of classes the model was trained on.

    Unlike :class:`TextPrompt` the names are not free words a model reads: a
    closed-set model answers only in its own vocabulary, and a name it does not
    know is simply never answered. ``classes`` narrows what it reports, and its
    answers come back under the model's spelling, mapped onto a schema exactly as
    a phrase is.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["classes"] = "classes"
    classes: tuple[str, ...] = Field(min_length=1)


MAXIMUM_REGION_EXEMPLARS: Final = 16
"""The most example regions one region prompt carries; each is an image in memory."""


class RegionExemplar(BaseModel):
    """One reviewed region of a class, shown to the model as what to look for.

    ``content`` is the image the region was drawn on, carried as bytes for the
    reason a target is, and ``box`` is ``(x, y, width, height)`` on it in its
    native pixels. ``reference`` names the confirmed annotation at the occurrence
    the region was taken from, so every answer traces back to a person's judgment.
    A model answers a region it finds under the exemplar's ``label``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    label: str = Field(min_length=1)
    reference: PositiveExampleRef
    content: bytes
    media_type: str
    box: tuple[float, float, float, float]

    @field_validator("box")
    @classmethod
    def _box_has_an_area(
        cls, box: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        _require_area(box)
        return box


class RegionPrompt(BaseModel):
    """Find more of what these reviewed example regions show, on the targets.

    A visual prompt: the examples come from other images than the ones asked
    about, and several exemplars may share a label. Answers are proposals like
    any other; nothing here is written.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["regions"] = "regions"
    exemplars: tuple[RegionExemplar, ...] = Field(min_length=1, max_length=MAXIMUM_REGION_EXEMPLARS)


class NoPrompt(BaseModel):
    """Ask nothing: the model answers about the whole image on its own terms."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["none"] = "none"


Prompt = Annotated[
    TextPrompt | PointPrompt | ClassListPrompt | NoPrompt | BoxPrompt | RegionPrompt,
    Field(discriminator="kind"),
]
"""How a caller says what it is looking for.

Discriminated on ``kind`` for the reason ``Geometry`` is discriminated on
``type``: a further way of asking arrives as one model plus one name in this
union, and no existing payload stops parsing.
"""

PROMPT_CAPABILITIES: Final[Mapping[str, frozenset[ModelCapability]]] = {
    "text": frozenset({ModelCapability.TEXT_DETECT}),
    "points": frozenset({ModelCapability.POINT_SUGGEST}),
    "boxes": frozenset({ModelCapability.BOX_SUGGEST}),
    "classes": frozenset({ModelCapability.CLASS_LIST}),
    "none": frozenset({ModelCapability.UNPROMPTED, ModelCapability.TEXT_RECOGNIZE}),
    "regions": frozenset({ModelCapability.VISUAL_PROMPT}),
}
"""Which declared capabilities answer each prompt kind, as ``offers_answering`` reads it.

Pre-labeling and proposals choose their offer through ``resolve_offers`` instead."""


def offers_answering(
    kind: str, offers: Iterable[ServedCapability], *, connection_name: str
) -> tuple[ServedCapability, ...]:
    """The offers that answer a prompt of ``kind``, or the refusal, before any model is asked.

    Judged on what the connection's model declares, never on what a runner
    would do when handed the prompt, so the refusal costs no load.

    Raises:
        UnsupportedPrompt: no declared offer is asked with that kind of prompt.
    """
    offered = tuple(offers)
    answering = PROMPT_CAPABILITIES.get(kind, frozenset())
    found = tuple(offer for offer in offered if offer.prompt in answering)
    if not found:
        wanted = ", ".join(sorted(one.value for one in answering)) or "nothing known"
        taken = ", ".join(sorted({offer.prompt.value for offer in offered})) or "nothing"
        raise UnsupportedPrompt(
            f"connection {connection_name!r} runs a model that is not asked with a "
            f"{kind!r} prompt, which needs {wanted}; it is asked with {taken}"
        )
    return found


class LabelPolicy(StrEnum):
    """How many whole-image tags a classifier may answer per image.

    ``MULTI_LABEL`` answers every class scoring at least the floor.
    ``SINGLE_LABEL`` answers at most one: the highest-scoring class, only if it
    reaches the floor, ties going to the class asked first. A model that does
    not classify ignores it.
    """

    SINGLE_LABEL = "single_label"
    MULTI_LABEL = "multi_label"


class PredictionRequest(BaseModel):
    """One question, over one batch of images.

    Frozen, because a provider must not be able to edit what it was asked — and
    because a caller retrying a chunk after a failure needs the request it sent,
    not the one a failed attempt left behind.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    targets: tuple[PredictionTarget, ...] = Field(min_length=1)
    prompt: Prompt
    #: Answers below this are not worth returning. The one piece of tuning the
    #: port carries, because it is the one every model can honour: a score in
    #: [0, 1] compared against the same score the answer publishes. Per-head
    #: thresholds are an adapter's business and are not expressible here on
    #: purpose — a caller that could set them would be configuring a model
    #: through a port that is supposed to hide which model it is.
    minimum_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    #: The task the caller chose among the model's offers. ``None`` asks what a
    #: request always asked: whatever the prompt kind answers.
    task: Task | None = None
    #: The shapes the caller will keep. ``None`` keeps every shape the chosen
    #: offers produce. A provider may answer in fewer; it never needs to answer
    #: in more, since anything else is discarded before a write.
    geometries: frozenset[GeometryType] | None = Field(default=None, min_length=1)
    #: How many tags a classifier answers per image; see :class:`LabelPolicy`.
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL


class PredictedRegion(BaseModel):
    """One thing a model claims to have found.

    ``geometry`` is the domain's own union, so a detection and a segment are the
    same type here — a box variant and a polygon variant of one field, rather
    than two parallel result shapes that every caller would have to branch on.

    ``label`` is the phrase or class the model answered with, **as it said it**.
    Nothing here maps it onto a project's schema: that is the write gate's job,
    and doing it in the port would make a provider need a schema it has no way to
    have.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    geometry: Geometry


class AssetPrediction(BaseModel):
    """Everything a model found on one image, and which model found it.

    **Self-describing on purpose.** ``model_ref`` is on the answer rather than on
    the response as a whole because these arrive one at a time — ``predict``
    yields — so a caller may hold one of these long after the call that produced
    it, and an answer that could not say what produced it would be a provenance
    with a footnote.

    That string is the one an annotation carries: ``Annotation.model_ref``, copied
    onto the label at write time and denormalised on purpose, so deleting the
    connection it came from never breaks provenance. It is
    **not** an ``InferenceConnection.model_id`` — the connection names *which
    weights are configured*, and this names *what actually answered*.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    model_ref: str
    #: Empty is an ordinary answer and not a failure: a model asked for cats on a
    #: picture of a road has honestly found none.
    regions: tuple[PredictedRegion, ...] = ()


class RecognizedText(BaseModel):
    """One piece of text a recognizer read: where it is, and what it says.

    ``text`` is the transcription as read, possibly empty, which is a reading and
    never a statement that the region is unreadable; ``legible`` says that.
    Nothing here maps onto a schema class or attribute.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str
    confidence: float = Field(ge=0.0, le=1.0)
    geometry: Geometry
    legible: bool = True

    @field_validator("geometry")
    @classmethod
    def _is_a_text_region_shape(cls, value: Geometry) -> Geometry:
        if value.type not in TASK_GEOMETRIES[Task.TEXT_RECOGNIZE]:
            raise ValueError("a text region is a bbox, obb or polygon")
        return value


class AssetRecognition(BaseModel):
    """Everything a recognizer read on one image, and which model read it.

    ``model_ref`` is on the answer for :class:`AssetPrediction`'s reason.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    model_ref: str
    #: Empty is an ordinary answer: a picture with no text.
    texts: tuple[RecognizedText, ...] = ()
