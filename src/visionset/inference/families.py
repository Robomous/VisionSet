# usage: from visionset.inference import family_of, capabilities_of, offers_of, produces_of
"""What kind of model a connection points at, and what that lets it be asked.

Two questions with one answer between them. A model's family — the ``model_type``
its own config declares — decides which driver can run it, and the *same* fact
decides what a caller may ask it for. Neither is written here any more: each
installed driver declares the families it serves, the capability each one takes
and the shapes each answers in, in one mapping, so an adapter and its declaration
are the same edit.

**The family is read from the model, never guessed from its name.** A model id is
something somebody typed; the config is something the publisher wrote. Matching on
the id gives a confident answer for every model this build has never heard of,
and the wrongness is invisible until an adapter fails somewhere inside a forward
pass. Read *literally*, too: the string the config declares, not the string some
library agrees to recognise, because the drivers that can serve it are whatever
this installation has and no one library knows that set.

**The capability vocabulary is the kernel's, and it stays closed.** A driver maps
a family onto offers over ``ModelCapability`` and can never add a member, so the
set of things a connection can be asked grows only with a release that ships the
surface rendering it.

Every answer below is a projection of the family's offers: a prompt list and a
shape list read apart are never paired back up into a question.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

from visionset.inference._extra import imported
from visionset.inference.hub_cache import hub_cache_dir
from visionset.inference.pinned_artifacts import artifact_inventory, pinned_manifest
from visionset.inference.registry import declared, families_served, registered
from visionset.kernel.domain import (
    CompatibilityQuestion,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    ServedCapability,
    ServedFamily,
    WeightsAvailability,
    compatible_offers,
    shapes_of,
)

CONFIG_FILE: Final = "config.json"
"""The file in a snapshot that declares what the model is. The hub's own name for
it, and the one every published checkpoint carries."""

ARCHITECTURE_SEPARATOR: Final = "."
"""Joins a ``model_type`` to one of its architectures in a family name.

Neither ``:``, ``/`` nor ``;``, which spell an HTTP endpoint's offer-set family."""


def architecture_family(model_type: str, architecture: str) -> str:
    """The family of one head of a ``model_type`` that ships more than one."""
    return f"{model_type}{ARCHITECTURE_SEPARATOR}{architecture}"


def declared_family(model_type: str, architectures: object) -> str:
    """The family a config declaring that type and those architectures belongs to.

    Usually the ``model_type`` alone. Some publishers ship several heads under one
    type — RF-DETR's detector and its instance segmenter both declare ``rf_detr``
    — and those heads answer different questions, so a family that names only the
    type could not tell a caller, before a model is built, which one it may ask.
    Where an installed driver serves :func:`architecture_family` of the type and
    exactly one architecture the config lists, that is the family. Both halves are
    what the publisher wrote; nothing is inferred from a name.
    """
    if not model_type or not isinstance(architectures, list):
        return model_type
    served = families_served(registered().providers)
    named = {
        family
        for architecture in architectures
        if isinstance(architecture, str)
        and (family := architecture_family(model_type, architecture)) in served
    }
    return named.pop() if len(named) == 1 else model_type


WORDS: Final = CompatibilityQuestion(prompt=ModelCapability.TEXT_DETECT)
"""The question every words-to-regions path asks: detection and pre-labeling."""


def legacy_capability(declared: ServedFamily) -> ModelCapability:
    """The one prompt a single-capability field publishes for a family.

    For a single-prompt family it is that prompt. A family offering several has
    no honest single answer; this names the prompt of its first offer in the
    kernel's canonical order — offers sorted by task, then prompt, so for example
    a ``detect`` offer's prompt before a ``segment`` one's — and the family is
    published whole beside it, in ``offers``, which is what a client must read.
    """
    return declared.prompts[0]


def offers_of(model_family: str | None) -> tuple[ServedCapability, ...]:
    """The questions a model of that family answers. Empty when nothing is known.

    Three inputs collapse to nothing, and they are genuinely the same answer to a
    caller: ``None`` (nobody has read this connection's config), ``""`` (somebody
    read it and it declared nothing), and a family this build has no adapter
    for. In every one of them no request could be made with any confidence. What
    separates them is the *remedy*, and a remedy belongs to the surface that has
    room for a sentence — not to a vocabulary a client switches on.
    """
    found = declared(registered().providers, model_family or "")
    return () if found is None else found.offers


def capabilities_of(model_family: str | None) -> list[ModelCapability]:
    """Every prompt a model of that family can be asked with, each once."""
    return list(dict.fromkeys(offer.prompt for offer in offers_of(model_family)))


def produces_of(
    model_family: str | None, *, prompt: ModelCapability | None = None
) -> frozenset[GeometryType]:
    """The shapes a model of that family answers in — when asked with ``prompt``, if named."""
    found = declared(registered().providers, model_family or "")
    if found is None:
        return frozenset()
    return shapes_of(compatible_offers(found, CompatibilityQuestion(prompt=prompt)))


def family_of(connection: InferenceConnection) -> str:
    """The ``model_type`` the downloaded config declares, or ``""`` if it cannot say.

    Qualified by architecture where a driver serves one head of the type on its
    own; see :func:`declared_family`.

    Read from the Hub cache rather than from the network — ``local_files_only`` — for
    the same reason every other load in this package is: this product downloads
    weights when somebody asks it to and at no other time.

    An unreadable config answers ``""`` rather than raising: reading the files
    and deciding what to do about them are separate jobs, and this one only
    reports. ``""`` is not a family, so ``provider_for`` refuses it — the same
    answer it gives a type nobody here serves, because "the config says nothing"
    and "the config says something unknown" leave the resolver equally unable to
    pick an adapter honestly.

    **The declaration is read, not resolved.** ``AutoConfig`` would answer this
    question too, and it answers a narrower one: it can only name a type
    ``transformers`` itself registers, so a family an installed driver serves and
    ``transformers`` has never heard of comes back as ``""`` — the same answer as
    a config that says nothing. That turns a plugin's family into an unreadable
    one, and the refusal it produces tells somebody their downloaded files are
    damaged when the config in front of it declares exactly what they have.
    Discovery is open, so what is read here cannot be closed to the set one
    library knows.

    A curated ONNX conversion ships no config: its manifest pins the files by
    SHA-256 and names the adapter that reads them, so that name is the family
    once every file is here, and ``""`` before.

    Raises:
        LocalInferenceUnavailable: the optional runtime is not installed, so
            nothing here can read a config at all. Deliberately *not* folded into
            the ``""`` above: a build that cannot look has not looked, and a
            caller recording an answer must be able to tell that apart from a
            config that answered nothing.
    """
    pinned = pinned_manifest(connection.model_id, connection.model_revision)
    if pinned is not None:
        here = artifact_inventory(pinned).status is WeightsAvailability.AVAILABLE
        return pinned.adapter.name if here else ""
    hub = imported("huggingface_hub")
    cache_dir = hub_cache_dir()
    try:
        path = hub.try_to_load_from_cache(
            connection.model_id,
            CONFIG_FILE,
            cache_dir=str(cache_dir),
            revision=connection.model_revision,
        )
        # A miss is ``None`` and a known-absent file is a sentinel object; both
        # are "no config here", which is what the empty string says.
        if not isinstance(path, str):
            return ""
        declared = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — see the docstring: this is a fallback, not a handler
        return ""
    if not isinstance(declared, dict):
        return ""
    return declared_family(str(declared.get("model_type", "") or ""), declared.get("architectures"))
