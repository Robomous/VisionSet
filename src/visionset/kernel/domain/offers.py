# usage: from visionset.kernel.domain import ServedCapability, ModelCapability
"""The unit a model is offered in: one task, its prompt, its shapes, its input.

A family's ``offers`` are tuples of these and never independent sets, so a family
answering boxes for words and masks for a point does not also answer boxes for a
point. Whether a tuple is valid at all is :data:`TASK_GEOMETRIES`; whether one
answers a caller's question is ``compatibility``'s.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.schema import GeometryType
from visionset.kernel.domain.vocabulary import OpenVocabulary


# A vocabulary of its own because neither `ConnectionType` nor
# `ConnectionSetupState` answers the question. One says where a model runs and the
# other whether its weights arrived; both are silent about whether this model answers the
# question a caller is about to put to it. A tool offered without that check is a
# tool that works by being lucky, and the editor shipped exactly that: it picked
# the first `ready` connection, sent point prompts to a text-prompted detector,
# and let the server refuse them one click at a time.
#
# **The prompt, not the answer.** A region comes back either way, so naming the
# output would collapse the two members and lose the only distinction that decides
# whether a request can be made at all.
#
# Declared here and **mapped to model families outside**: which `model_type`
# values a build can serve is a fact about which drivers are installed, and the
# kernel has no view of that. Each driver declares its own families and the
# offers each one answers.
#
# The reasoning is a comment because this enum is *published*: FastAPI copies a
# docstring verbatim into `openapi.json`, where RST markup ships as literal
# backticks and internal rationale ships as API documentation. The docstring is
# the sentence a client should read, on `ConnectionAction`'s terms.
class ModelCapability(OpenVocabulary):
    """What a connection's model can be asked for: the kind of prompt it takes."""

    #: Give me the thing under these points.
    POINT_SUGGEST = "point_suggest"
    #: Find everything these words name.
    TEXT_DETECT = "text_detect"
    #: Find these of the classes the model already knows.
    CLASS_LIST = "class_list"
    #: Answer about the whole image, asked nothing.
    UNPROMPTED = "unprompted"
    #: Give me the thing inside each of these boxes.
    BOX_SUGGEST = "box_suggest"
    #: Read every piece of text on the image, each as a region and its transcription.
    TEXT_RECOGNIZE = "text_recognize"
    #: Find more of what these reviewed example regions show.
    VISUAL_PROMPT = "visual_prompt"


OfferKey = tuple[Task, ModelCapability]
"""What identifies an offer within a family: a task and the prompt it is asked with."""

TASK_GEOMETRIES: Final[Mapping[Task, frozenset[GeometryType]]] = {
    Task.DETECT: frozenset({GeometryType.BBOX}),
    Task.SEGMENT: frozenset({GeometryType.POLYGON, GeometryType.MASK}),
    Task.OBB: frozenset({GeometryType.OBB}),
    Task.POSE: frozenset({GeometryType.KEYPOINTS}),
    Task.CLASSIFY: frozenset({GeometryType.CLASSIFICATION_TAG}),
    Task.SEMANTIC: frozenset({GeometryType.MASK}),
    Task.TEXT_RECOGNIZE: frozenset({GeometryType.BBOX, GeometryType.OBB, GeometryType.POLYGON}),
}
"""The shapes each task answered by annotations may answer in.

With :data:`RASTER_TASKS`, the whole of what is offerable: a member ``Task``
gains later is refused until one of the two names it.
"""

RASTER_TASKS: Final[frozenset[Task]] = frozenset({Task.DEPTH})
"""The tasks answered by a raster attached to the asset, never by annotations.

Such an offer produces no shape and is asked nothing. Declaring one is not
admission: a ``depth`` offer reaches a connection only for a curated checkpoint
declared metric on evidence (``CuratedModel.depth_admission``), because a
relative or inverse depth is never a label.
"""

LEGACY_TASK_OF: Final[Mapping[GeometryType, Task]] = {
    GeometryType.BBOX: Task.DETECT,
    GeometryType.POLYGON: Task.SEGMENT,
    GeometryType.MASK: Task.SEGMENT,
    GeometryType.OBB: Task.OBB,
    GeometryType.KEYPOINTS: Task.POSE,
    GeometryType.CLASSIFICATION_TAG: Task.CLASSIFY,
}
"""Which task a legacy ``produces`` shape is partitioned into.

``mask`` goes to ``segment``: a legacy declaration answered per prompted object,
and ``semantic`` is never inferred. A shape absent here has no offerable task, so
a legacy declaration naming it is refused rather than partitioned.
"""


class ServedCapability(BaseModel):
    """One question a model answers: a task, its prompt, its shapes, its input."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    task: Task
    prompt: ModelCapability
    #: Empty exactly when the task is one of :data:`RASTER_TASKS`.
    produces: frozenset[GeometryType] = frozenset()
    modality: Literal["image"] = "image"

    @model_validator(mode="after")
    def _shapes_belong_to_the_task(self) -> ServedCapability:
        if self.task in RASTER_TASKS:
            if self.produces:
                raise ValueError(
                    f"a {self.task.value} offer answers with a raster on the asset, not "
                    f"{_listed(self.produces)}"
                )
            if self.prompt is not ModelCapability.UNPROMPTED:
                raise ValueError(
                    f"a {self.task.value} offer is asked nothing, not {self.prompt.value}"
                )
            return self
        allowed = TASK_GEOMETRIES.get(self.task)
        if allowed is None:
            raise ValueError(f"{self.task.value!r} is not a task a model may be offered for")
        if not self.produces:
            raise ValueError(f"a {self.task.value} offer answers in at least one shape")
        stray = self.produces - allowed
        if stray:
            raise ValueError(
                f"a {self.task.value} offer answers in {_listed(allowed)}, not {_listed(stray)}"
            )
        require_recognition_pairing(self.task, self.prompt)
        return self

    @property
    def key(self) -> OfferKey:
        return (self.task, self.prompt)


def require_recognition_pairing(task: Task, prompt: ModelCapability) -> None:
    """Recognition is offered with its own prompt, and that prompt with nothing else.

    ``text_detect`` finds regions named by words and reads no string, so it never
    answers ``text_recognize``, whatever the shapes.

    Raises:
        ValueError: ``text_recognize`` paired with another prompt, or the prompt with another task.
    """
    recognizing = task is Task.TEXT_RECOGNIZE
    if recognizing != (prompt is ModelCapability.TEXT_RECOGNIZE):
        raise ValueError(
            f"a {task.value} offer is not asked with {prompt.value}: text_recognize is the "
            "one task read with the text_recognize prompt, and text_detect only finds regions"
        )


def legacy_offers(
    capability: ModelCapability, produces: Iterable[GeometryType]
) -> tuple[ServedCapability, ...]:
    """A single-prompt declaration partitioned by task: no shape added, none lost.

    Only for shapes some task answers in; ``polyline``, ``cuboid_3d`` and
    ``polyline_3d`` have none, and a declaration naming one is refused.

    Raises:
        ValueError: a value that is not a shape, or a shape no offerable task answers in.
    """
    by_task: dict[Task, set[GeometryType]] = {}
    for raw in produces:
        shape = GeometryType(raw)
        task = LEGACY_TASK_OF.get(shape)
        if task is None:
            raise ValueError(f"{shape.value!r} is not a shape any offerable task answers in")
        by_task.setdefault(task, set()).add(shape)
    return tuple(
        ServedCapability(task=task, prompt=capability, produces=frozenset(shapes))
        for task, shapes in by_task.items()
    )


def canonical_offers(offers: Iterable[ServedCapability]) -> tuple[ServedCapability, ...]:
    """Offers in one order, each ``(task, prompt)`` once.

    Raises:
        ValueError: two offers share a key, so the family would answer one question twice.
    """
    ordered = tuple(sorted(offers, key=lambda one: (one.task.value, one.prompt.value)))
    keys = [one.key for one in ordered]
    if len(set(keys)) != len(keys):
        raise ValueError("each (task, prompt) pair is offered once; merge the shapes into one")
    return ordered


def _listed(shapes: Iterable[GeometryType]) -> str:
    return ", ".join(sorted(shape.value for shape in shapes))
