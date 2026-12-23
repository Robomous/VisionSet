# usage: from visionset.kernel.domain import CorrectionPlan
"""Sending an analytics selection to correction: what would be created, and what is left out.

A selection can span several batches while a correction batch has one parent, so it becomes one
correction batch per original batch. The decision is recorded in
``docs/content/architecture/decisions/a-selection-is-corrected-per-original-batch.md``.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.batch import Batch
from visionset.kernel.domain.names import NAME_MAX_LENGTH, derived_name


class CorrectionLeftOutReason(StrEnum):
    """Why a selected asset gets no correction, in the order the reasons are tried."""

    NOT_IN_DATASET = "not_in_dataset"
    NO_ORIGINAL_BATCH = "no_original_batch"
    IN_OPEN_BATCH = "in_open_batch"


class CorrectionLeftOut(BaseModel):
    """How many selected assets one reason leaves out."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: CorrectionLeftOutReason
    asset_count: int = Field(ge=1)


class PlannedCorrection(BaseModel):
    """One correction batch that would be created, and the batch it would correct."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    parent_batch_id: UUID
    parent_name: str
    name: str
    asset_count: int = Field(ge=1)


class CorrectionPlan(BaseModel):
    """What sending a selection to correction would create, and what it would leave out.

    ``asset_count`` is the whole selection: every asset is in one batch or under one reason.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_count: int = Field(ge=0)
    batches: tuple[PlannedCorrection, ...]
    left_out: tuple[CorrectionLeftOut, ...]

    @property
    def can_create(self) -> bool:
        """Whether creating these corrections would be accepted as things stand."""
        return bool(self.batches)


class CreatedCorrections(BaseModel):
    """The correction batches a selection became, and what it left out."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    batches: tuple[Batch, ...]
    left_out: tuple[CorrectionLeftOut, ...]


def correction_names(name: str, parent_names: Sequence[str]) -> tuple[str, ...]:
    """A distinct batch name per parent: ``name`` alone for one, with the parent's for several.

    The parent's part is what gives way to ``NAME_MAX_LENGTH``. Names that still coincide are
    numbered.
    """
    if len(parent_names) == 1:
        return (name,)
    taken: set[str] = set()
    names = []
    for parent_name in parent_names:
        base = derived_name(f"{name} - {parent_name}", what="batch")
        chosen, number = base, 1
        while chosen.casefold() in taken:
            number += 1
            mark = f" ({number})"
            chosen = f"{base[: NAME_MAX_LENGTH - len(mark)].rstrip()}{mark}"
        taken.add(chosen.casefold())
        names.append(chosen)
    return tuple(names)
