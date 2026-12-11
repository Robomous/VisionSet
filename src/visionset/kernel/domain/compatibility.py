# usage: from visionset.kernel.domain import CompatibilityQuestion, compatible_offers
"""Which questions a model answers: one relation over indivisible tuples.

A family declares ``offers``, each a :class:`ServedCapability` — a task, the prompt
it is asked with, the shapes it answers in and the input it reads. Sets never
cross a tuple's boundary, so a family answering boxes for words and masks for a
point does not also answer boxes for a point. Every task list, prompt list and
shape list a surface shows is a projection of :func:`compatible_offers`, and is
never recomputed from independent sets.

Admission, the runtime and the weights are not part of this relation; each has its
own owner, and a surface reads them beside the offers.
"""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict

from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.inference import ServedFamily
from visionset.kernel.domain.offers import (
    LEGACY_TASK_OF,
    RASTER_TASKS,
    TASK_GEOMETRIES,
    ModelCapability,
    OfferKey,
    ServedCapability,
    canonical_offers,
    legacy_offers,
)
from visionset.kernel.domain.schema import GeometryType

__all__ = [
    "LEGACY_TASK_OF",
    "RASTER_TASKS",
    "TASK_GEOMETRIES",
    "CompatibilityQuestion",
    "ModelCapability",
    "OfferKey",
    "ServedCapability",
    "ServedFamily",
    "canonical_offers",
    "compatible_offers",
    "legacy_offers",
    "shapes_of",
]


class CompatibilityQuestion(BaseModel):
    """What a caller wants answered. ``None`` on an axis asks nothing of it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    task: Task | None = None
    prompt: ModelCapability | None = None
    geometries: frozenset[GeometryType] | None = None


def _matches(offer: ServedCapability, question: CompatibilityQuestion) -> bool:
    if question.task is not None and offer.task is not question.task:
        return False
    if question.prompt is not None and offer.prompt is not question.prompt:
        return False
    return question.geometries is None or bool(offer.produces & question.geometries)


def compatible_offers(
    family: ServedFamily,
    question: CompatibilityQuestion,
) -> tuple[ServedCapability, ...]:
    """The family's offers that answer ``question``, each whole.

    An offer matches when every axis the question names matches it, and it shares
    at least one shape with ``question.geometries``.
    """
    return tuple(offer for offer in family.offers if _matches(offer, question))


def shapes_of(offers: Iterable[ServedCapability]) -> frozenset[GeometryType]:
    """Every shape some of these offers answers in."""
    return frozenset(shape for offer in offers for shape in offer.produces)
