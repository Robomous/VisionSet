# usage: from visionset.kernel.domain import ExampleSuggestions, MAXIMUM_SUGGESTION_CANDIDATES
"""Candidate regions of one image, scored against the reviewed examples of a class.

A detector localizes; the examples of a class bank re-rank and gate. Each candidate is
embedded the way the bank's positives were and scored by :data:`SUGGESTION_AGGREGATION`.
The score is a similarity to what a person kept, **not a probability and not calibrated**:
there is no default threshold, and the caller names ``min_score``.

The result is values only. A suggested proposal is an ordinary
:class:`~visionset.kernel.domain.proposals.Proposal` whose ``confidence`` is the score and
whose ``scoring`` names the rule and ``min_score``. Its id is derived against the origin the
caller supplied, so accepting it is the existing acceptance and nothing here is stored.
"""

from __future__ import annotations

from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.embedding import EmbeddingModel
from visionset.kernel.domain.proposals import Proposal

MAXIMUM_SUGGESTION_CANDIDATES: Final = 100

SUGGESTION_AGGREGATION: Final = "max_positive_cosine_less_negative_excess"
"""The score of a candidate: ``p`` is its greatest cosine similarity to a banked positive and
``n`` its greatest to a banked negative that has a region. The score is ``p`` without
negatives, else ``p - max(0, n - p)``: a negative only counts when it is nearer than every
positive. Clamped to ``[0, 1]`` and rounded to six decimals."""

SCORE_DIGITS: Final = 6


class SuggestionEvidence(BaseModel):
    """What one suggestion's score rests on."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    proposal_id: UUID
    positive_occurrence_id: UUID
    positive_annotation_id: UUID
    positive_asset_content_hash: str
    positive_similarity: float
    negative_similarity: float | None = None


class ExampleSuggestion(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    proposal: Proposal
    evidence: SuggestionEvidence


class SuggestionCounts(BaseModel):
    """Where each candidate went: ``candidates`` is the four discards plus ``embedded``, and
    ``embedded`` is ``below_min_score`` plus ``kept``. Entries of either polarity on the
    asset being scored are held out and counted in ``entries_excluded_same_asset``; positives with
    no embedding are counted in ``positives_without_embedding``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidates: int = Field(ge=0)
    duplicate: int = Field(ge=0)
    shape_not_admitted: int = Field(ge=0)
    out_of_bounds: int = Field(ge=0)
    no_pixels: int = Field(ge=0)
    embedded: int = Field(ge=0)
    below_min_score: int = Field(ge=0)
    kept: int = Field(ge=0)
    positives_compared: int = Field(ge=0)
    negatives_compared: int = Field(ge=0)
    negatives_without_region: int = Field(ge=0)
    entries_excluded_same_asset: int = Field(ge=0)
    positives_without_embedding: int = Field(ge=0)


class ExampleSuggestions(BaseModel):
    """The suggestions for one asset, best first, and the record of how they were made.

    Ranked by score, descending, then by the top and left of the region's crop window and
    the canonical JSON of its geometry. No clock or randomness is read.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    aggregation: str
    min_score: float = Field(ge=0.0, le=1.0)
    bank_revision: str
    model: EmbeddingModel
    extraction_hash: str
    counts: SuggestionCounts
    suggestions: tuple[ExampleSuggestion, ...]

    @property
    def proposals(self) -> tuple[Proposal, ...]:
        return tuple(one.proposal for one in self.suggestions)
