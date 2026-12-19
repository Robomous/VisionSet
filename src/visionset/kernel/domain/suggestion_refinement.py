# usage: from visionset.kernel.domain import SuggestionRefinement, RefinementRequest
"""What a person's corrections changed in the suggestions of a class, as values.

A refinement scores the same candidates against the bank before and after a set of explicit
review decisions and reports the difference. Nothing here is a label: the bank only takes
examples a person confirmed or an explicit negative the caller names, so a model's own output
never becomes evidence, and the annotations the examples point at are not touched.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.example_suggestion import ExampleSuggestions
from visionset.kernel.domain.geometry import Geometry
from visionset.kernel.domain.proposals import ProposalOrigin

MAXIMUM_REFINEMENT_CANDIDATES: Final = 500
"""Candidates in one refinement, over all its assets; each asset is also held to
:data:`~visionset.kernel.domain.example_suggestion.MAXIMUM_SUGGESTION_CANDIDATES`."""


class SuggestionChangeKind(StrEnum):
    GAINED = "gained"
    LOST = "lost"
    RESCORED = "rescored"


class SuggestionChange(BaseModel):
    """One candidate region whose suggestion differs between the two banks.

    ``GAINED`` has no ``score_before`` (it was below ``min_score`` or absent), ``LOST`` has no
    ``score_after``, and ``RESCORED`` has both and they differ.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: SuggestionChangeKind
    geometry: Geometry
    score_before: float | None = None
    score_after: float | None = None


class RefinementRequest(BaseModel):
    """The candidates of one asset, made against the origin that names it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    origin: ProposalOrigin
    candidates: tuple[Geometry, ...]


class RefinedAsset(BaseModel):
    """One asset's suggestions under the bank before and under the bank after, best first."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    before: ExampleSuggestions
    after: ExampleSuggestions
    changes: tuple[SuggestionChange, ...]


class SuggestionRefinement(BaseModel):
    """The bank's move and what it did to each asset's suggestions.

    ``bank_revision_before == bank_revision_after`` when every decision was already in
    effect, and then no asset has a change. The counts are entries that actually moved:
    an example the bank already held, or a withdrawal of one it did not hold, counts nothing.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    bank_revision_before: str
    bank_revision_after: str
    positives_added: int = Field(ge=0)
    negatives_added: int = Field(ge=0)
    positives_withdrawn: int = Field(ge=0)
    negatives_withdrawn: int = Field(ge=0)
    assets: tuple[RefinedAsset, ...]
