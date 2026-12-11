# usage: from visionset.inference import recognition_admission_of, without_unadmitted_recognition
"""Text recognition from a model: the per-checkpoint gate.

**A family may declare ``text_recognize``; a checkpoint is offered it only on
evidence.** Whether a checkpoint's weights may be offered at all is a fact about
one exact revision - its licence, its training data, the integrity of the files -
and a recognizer is no exception. So a ``text_recognize`` offer reaches a
connection only when its exact model and revision are a curated entry whose
admission is ``admitted``, every axis of its evidence permissive, and only for a
local connection, which runs the files that revision pins. An endpoint says what
it likes about itself, so an ``http`` connection is never offered recognition.

Unknown, pending, unreviewed and restricted checkpoints stay unavailable: an
unverified weight is never approximated as admitted. This module holds the
gate; which checkpoints pass it is the evidence a provider declares.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from visionset.inference.registry import registered
from visionset.kernel.domain import (
    AdmissionState,
    AdmissionVerdict,
    ConnectionType,
    InferenceConnection,
    ServedCapability,
    Task,
    strictest,
)
from visionset.kernel.ports import Provider


def recognition_admission_of(
    connection: InferenceConnection, providers: Mapping[str, Provider] | None = None
) -> AdmissionVerdict:
    """Whether this connection's exact checkpoint may be offered for ``text_recognize``."""
    if connection.connection_type is not ConnectionType.LOCAL:
        return AdmissionVerdict(
            state=AdmissionState.DENIED,
            reason="an endpoint's own account of its output is not evidence about its weights",
        )
    installed = registered().providers if providers is None else providers
    entries = [
        entry
        for provider in installed.values()
        for entry in provider.curated
        if entry.model_id == connection.model_id
        and entry.model_revision == connection.model_revision
        and entry.family == connection.model_family
        and _offers_recognition(provider, entry.family)
    ]
    if not entries:
        return AdmissionVerdict(
            state=AdmissionState.UNREVIEWED,
            reason="only a curated checkpoint admitted on evidence is offered text recognition",
        )
    return strictest(*(entry.admission for entry in entries))


def without_unadmitted_recognition(
    connection: InferenceConnection,
    offers: Sequence[ServedCapability],
    providers: Mapping[str, Provider] | None = None,
) -> tuple[ServedCapability, ...]:
    """``offers`` less a ``text_recognize`` offer this checkpoint is not admitted for."""
    if not any(offer.task is Task.TEXT_RECOGNIZE for offer in offers):
        return tuple(offers)
    if recognition_admission_of(connection, providers).state is AdmissionState.ADMITTED:
        return tuple(offers)
    return tuple(offer for offer in offers if offer.task is not Task.TEXT_RECOGNIZE)


def _offers_recognition(provider: Provider, family: str) -> bool:
    declared = provider.families.get(family)
    return declared is not None and any(
        offer.task is Task.TEXT_RECOGNIZE for offer in declared.offers
    )
