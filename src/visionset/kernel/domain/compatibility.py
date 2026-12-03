# usage: from visionset.kernel.domain import CompatibilityQuestion, compatible_offers
"""Which questions a model answers: one relation over indivisible tuples.

A family declares ``offers``, each a :class:`ServedCapability` — a task, the prompt
it is asked with, the shapes it answers in and the input it reads. Sets never
cross a tuple's boundary, so a family answering boxes for words and masks for a
point does not also answer boxes for a point. Every task list, prompt list and
shape list a surface shows is a projection of :func:`compatible_offers`, and is
never recomputed from independent sets.

Admission, the runtime and the weights are separate verdicts. They travel on
:class:`CompatibilityReport` beside the offers and are never folded into them.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict

from visionset.kernel.domain.admission import AdmissionState, AdmissionVerdict
from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.inference import ServedFamily, WeightsAvailability
from visionset.kernel.domain.offers import (
    LEGACY_TASK_OF,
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
    "TASK_GEOMETRIES",
    "UNREVIEWED",
    "CompatibilityQuestion",
    "CompatibilityReason",
    "CompatibilityReport",
    "ModelCapability",
    "OfferKey",
    "RuntimeVerdict",
    "ServedCapability",
    "ServedFamily",
    "canonical_offers",
    "compatible_offers",
    "legacy_offers",
    "resolve_compatibility",
    "shapes_of",
]


class CompatibilityQuestion(BaseModel):
    """What a caller wants answered. ``None`` on an axis asks nothing of it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    task: Task | None = None
    prompt: ModelCapability | None = None
    geometries: frozenset[GeometryType] | None = None


def _matches(
    offer: ServedCapability,
    question: CompatibilityQuestion,
    narrowing: frozenset[OfferKey] | None,
) -> bool:
    if narrowing is not None and offer.key not in narrowing:
        return False
    if question.task is not None and offer.task is not question.task:
        return False
    if question.prompt is not None and offer.prompt is not question.prompt:
        return False
    return question.geometries is None or bool(offer.produces & question.geometries)


def compatible_offers(
    family: ServedFamily,
    question: CompatibilityQuestion,
    *,
    narrowing: frozenset[OfferKey] | None = None,
) -> tuple[ServedCapability, ...]:
    """The family's offers that answer ``question``, each whole.

    An offer matches when every axis the question names matches it, and it shares
    at least one shape with ``question.geometries``. ``narrowing`` keeps only the
    offers whose key it names; a key the family does not offer adds nothing.
    """
    return tuple(offer for offer in family.offers if _matches(offer, question, narrowing))


def shapes_of(offers: Iterable[ServedCapability]) -> frozenset[GeometryType]:
    """Every shape some of these offers answers in."""
    return frozenset(shape for offer in offers for shape in offer.produces)


class CompatibilityReason(StrEnum):
    """Why no offer answers the question."""

    #: The question names a task no model may be offered for, such as ``depth``.
    TASK_NOT_OFFERABLE = "task_not_offerable"
    #: The question pairs a task with shapes that task never answers in.
    GEOMETRY_NOT_FOR_TASK = "geometry_not_for_task"
    #: Nothing installed declares what this model answers.
    UNDECLARED = "undeclared"
    #: The model declares offers, and none answers the question.
    NO_MATCHING_OFFER = "no_matching_offer"
    #: The family answers the question, and this checkpoint's verified offers do not.
    NARROWED_OUT = "narrowed_out"


class RuntimeVerdict(BaseModel):
    """Whether this machine's runtime can run the model, as a listing reports it.

    ``device_checked`` says whether the connection's device was looked for. A
    listing never probes devices — that imports the runtime — so ``supported`` with
    ``device_checked`` false says the platform and versions allow it, and whether
    the device is present is decided when a run asks for it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    supported: bool
    device_checked: bool = False
    code: str | None = None
    reason: str | None = None


UNREVIEWED: Final = AdmissionVerdict(state=AdmissionState.UNREVIEWED)


class CompatibilityReport(BaseModel):
    """The offers that answer a question, and the verdicts read beside them.

    ``offers`` and ``reasons`` are the compatibility answer; ``admission``,
    ``runtime`` and ``weights`` each answer their own question and none is derived
    from another. ``runtime`` and ``weights`` are ``None`` where nobody assessed
    them — a pure kernel resolution, or a connection with nothing to hold.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    offers: tuple[ServedCapability, ...] = ()
    reasons: tuple[CompatibilityReason, ...] = ()
    admission: AdmissionVerdict = UNREVIEWED
    runtime: RuntimeVerdict | None = None
    weights: WeightsAvailability | None = None

    @property
    def compatible(self) -> bool:
        return bool(self.offers)

    @property
    def tasks(self) -> frozenset[Task]:
        return frozenset(offer.task for offer in self.offers)


def resolve_compatibility(
    family: ServedFamily | None,
    question: CompatibilityQuestion,
    *,
    narrowing: frozenset[OfferKey] | None = None,
    admission: AdmissionVerdict = UNREVIEWED,
) -> CompatibilityReport:
    """The offers answering ``question``, or the one reason none does.

    ``family`` is ``None`` when nothing declares what the model answers. The
    question is judged before the family, so an unanswerable question reads the
    same for every model.
    """
    reason = _unanswerable(family, question, narrowing)
    if reason is not None:
        return CompatibilityReport(reasons=(reason,), admission=admission)
    assert family is not None
    return CompatibilityReport(
        offers=compatible_offers(family, question, narrowing=narrowing), admission=admission
    )


def _unanswerable(
    family: ServedFamily | None,
    question: CompatibilityQuestion,
    narrowing: frozenset[OfferKey] | None,
) -> CompatibilityReason | None:
    if question.task is not None:
        allowed = TASK_GEOMETRIES.get(question.task)
        if allowed is None:
            return CompatibilityReason.TASK_NOT_OFFERABLE
        if question.geometries is not None and not allowed & question.geometries:
            return CompatibilityReason.GEOMETRY_NOT_FOR_TASK
    if family is None:
        return CompatibilityReason.UNDECLARED
    if not compatible_offers(family, question):
        return CompatibilityReason.NO_MATCHING_OFFER
    if not compatible_offers(family, question, narrowing=narrowing):
        return CompatibilityReason.NARROWED_OUT
    return None
