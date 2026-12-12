# usage: from visionset.kernel.domain import derived, changed_seeds, stale_seeds
"""Recording how an accepted label was derived, and reading that record back later.

The record (:class:`~visionset.kernel.domain.annotation.Derivation`) is written
with the label, in the same transaction, and nothing rewrites it: an edit keeps
it, and a seed or model that changes afterwards leaves it saying what was used.
Reading it against the store *now* is what these helpers do; they change nothing.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from uuid import UUID

from visionset.kernel.domain.annotation import (
    Annotation,
    Derivation,
    DerivationKind,
    DerivationSeed,
    ParameterValue,
)
from visionset.kernel.domain.keyframe import Keyframe, annotation_revision


def keyframe_seed(keyframe: Keyframe) -> DerivationSeed:
    """The seed a keyframe is, as it was read."""
    return DerivationSeed(
        annotation_id=keyframe.annotation_id,
        occurrence_id=keyframe.occurrence_id,
        revision=keyframe.revision,
    )


def derived(
    annotation: Annotation,
    *,
    kind: DerivationKind,
    proposal_id: UUID,
    occurrence_id: UUID | None = None,
    seeds: Sequence[DerivationSeed] = (),
    algorithm: str | None = None,
    parameters: Mapping[str, ParameterValue] | None = None,
) -> Annotation:
    """``annotation`` carrying the record of how it was derived, its revision taken from it.

    Raises:
        ValueError: the record is malformed for its kind, or the annotation
            cannot carry it (an import, or a model's kind without ``inference``).
    """
    record = Derivation(
        kind=kind,
        proposal_id=proposal_id,
        occurrence_id=occurrence_id,
        seeds=tuple(seeds),
        algorithm=algorithm,
        parameters=dict(parameters or {}),
        revision=annotation_revision(annotation),
    )
    return Annotation.model_validate(dict(annotation) | {"derivation": record})


def edited_since_derived(annotation: Annotation) -> bool:
    """Whether what a reviewer would judge about ``annotation`` changed since it was derived.

    ``False`` for a label with no derivation record.
    """
    record = annotation.derivation
    return record is not None and annotation_revision(annotation) != record.revision


def changed_seeds(
    derivation: Derivation, current: Mapping[UUID, Annotation]
) -> tuple[DerivationSeed, ...]:
    """The seeds that are gone from ``current``, or no longer at the revision used.

    ``current`` maps annotation ids to the annotations as they are now; an id
    missing from it is a seed that was deleted.
    """
    return stale_seeds(derivation.seeds, current)


def stale_seeds(
    seeds: Iterable[DerivationSeed], current: Mapping[UUID, Annotation]
) -> tuple[DerivationSeed, ...]:
    """Of ``seeds``, those gone from ``current`` or no longer at the revision they were read at.

    The one comparison every dependency on reviewed evidence goes through, for a
    stored label's record and a pending proposal's seeds alike.
    """
    return tuple(
        seed
        for seed in seeds
        if (now := current.get(seed.annotation_id)) is None
        or annotation_revision(now) != seed.revision
    )
