# usage: from visionset.kernel.services import SuggestionRefinementService
"""Refining a class's suggestions from a person's explicit review decisions.

A decision is one of four statements the caller makes about the bank of a class: a positive
a person confirmed, an explicit negative (a region that is not the class), and the withdrawal
of either. A rejected suggestion is **not** a negative by itself: dismissing a proposal changes
nothing here, and a region becomes a negative only when the caller names it as one. A model's
own output is never evidence, because the bank only takes confirmed frames (see
:class:`ExampleBankService`), and no annotation is written, edited or deleted.

:meth:`refine` scores the candidates against the bank the caller holds, applies the decisions
in one transaction that is refused if the bank moved, and scores the same candidates against
the new bank. Both scorings are deterministic, so the same bank, decisions and candidates
give the same refinement. Scoring an asset holds out the entries on that asset, so a
correction changes the suggestions of the *other* assets, which is what the caller passes.
"""

from __future__ import annotations

from collections.abc import Sequence

from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    MAXIMUM_REFINEMENT_CANDIDATES,
    EmbeddingModel,
    EmbeddingSubject,
    ExampleBank,
    ExampleBankEntry,
    ExampleSuggestions,
    NegativeExample,
    PositiveExampleRef,
    RefinedAsset,
    RefinementRequest,
    RegionExtraction,
    SuggestionChange,
    SuggestionChangeKind,
    SuggestionRefinement,
    region_geometry_hash,
)
from visionset.kernel.errors import SuggestionCandidatesExceeded
from visionset.kernel.ports import EmbeddingProvider
from visionset.kernel.services.embedding_service import EmbeddingService
from visionset.kernel.services.example_bank_service import ExampleBankService
from visionset.kernel.services.example_suggestion_service import ExampleSuggestionService
from visionset.kernel.services.workspace_service import WorkspaceService


class SuggestionRefinementService:
    """Apply review decisions to a class bank and report how its suggestions moved."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._banks = ExampleBankService(workspace)
        self._suggestions = ExampleSuggestionService(workspace)
        self._embeddings = EmbeddingService(workspace)

    def refine(
        self,
        bank: ExampleBank,
        requests: Sequence[RefinementRequest],
        *,
        min_score: float,
        model: EmbeddingModel,
        provider: EmbeddingProvider,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
        confirmed: Sequence[PositiveExampleRef] = (),
        negatives: Sequence[NegativeExample] = (),
        withdrawn_positives: Sequence[PositiveExampleRef] = (),
        withdrawn_negatives: Sequence[NegativeExample] = (),
    ) -> SuggestionRefinement:
        """Score ``requests`` under ``bank``, apply the decisions, and score them again.

        ``bank`` is a snapshot the caller holds; ``model`` and ``extraction`` are the ones its
        positives were embedded with. Each confirmed positive is embedded under them first (the
        stored vector is reused when there is one), so it counts in the new scoring. The decisions
        are then applied in one transaction, withdrawals first, and refused whole if the bank is
        no longer ``bank`` or a decision is not eligible. A decision the bank already reflects
        counts nothing. If the second scoring is refused, the decisions stay applied: the bank is
        read again to see where it stands.

        Raises:
            SuggestionCandidatesExceeded: more than ``MAXIMUM_REFINEMENT_CANDIDATES`` candidates
                in all, or more than one request's share of
                ``MAXIMUM_SUGGESTION_CANDIDATES``.
            ExampleBankStale: the bank moved or holds stale entries.
            ExampleBankNotEmbedded: no positive holds an embedding, before or after.
            ExampleModelMismatch: a positive was embedded by another model or region rule.
            EmbeddingInvalid: ``min_score`` is not in ``[0, 1]``.
            ExampleNotEligible: a confirmed positive is not on a person-confirmed frame, or is
                of another class or schema version.
            NegativeExampleContradicted: a negative coincides with a label of the class.
            ClassExampleBankFull: an addition would pass a limit the withdrawals did not clear.
            ProposalMismatch: an origin names another schema version than the bank's.
            ProposalStale: an asset is not the content its origin names.
        """
        total = sum(len(one.candidates) for one in requests)
        if total > MAXIMUM_REFINEMENT_CANDIDATES:
            raise SuggestionCandidatesExceeded(
                f"a refinement carries at most {MAXIMUM_REFINEMENT_CANDIDATES} candidates in "
                f"all; got {total}"
            )
        before = [
            self._score(bank, one, min_score, model, provider, extraction) for one in requests
        ]

        if confirmed:
            self._embeddings.embed(
                bank.project_id,
                [EmbeddingSubject.of_region(one.annotation_id) for one in confirmed],
                model,
                provider,
                extraction,
            )
        self._banks.revise(
            bank.project_id,
            bank.schema_version,
            bank.label_class,
            expected_revision=bank.revision,
            withdraw_positives=withdrawn_positives,
            withdraw_negatives=withdrawn_negatives,
            add_positives=confirmed,
            add_negatives=negatives,
            embedding_model=model,
            extraction=extraction,
        )
        current = self._banks.snapshot(bank.project_id, bank.schema_version, bank.label_class)
        assets = tuple(
            RefinedAsset(
                asset_id=request.origin.asset_id,
                before=prior,
                after=after,
                changes=_changes(prior, after),
            )
            for request, prior, after in (
                (
                    request,
                    prior,
                    self._score(current, request, min_score, model, provider, extraction),
                )
                for request, prior in zip(requests, before, strict=True)
            )
        )
        return SuggestionRefinement(
            bank_revision_before=bank.revision,
            bank_revision_after=current.revision,
            positives_added=_moved(current.positives, bank.positives),
            negatives_added=_moved(current.negatives, bank.negatives),
            positives_withdrawn=_moved(bank.positives, current.positives),
            negatives_withdrawn=_moved(bank.negatives, current.negatives),
            assets=assets,
        )

    def _score(
        self,
        bank: ExampleBank,
        request: RefinementRequest,
        min_score: float,
        model: EmbeddingModel,
        provider: EmbeddingProvider,
        extraction: RegionExtraction,
    ) -> ExampleSuggestions:
        return self._suggestions.suggest(
            request.origin,
            bank,
            request.candidates,
            min_score=min_score,
            model=model,
            provider=provider,
            extraction=extraction,
        )


def _moved(entries: Sequence[ExampleBankEntry], others: Sequence[ExampleBankEntry]) -> int:
    held = {(one.example.occurrence_id, one.example.key) for one in others}
    return sum(1 for one in entries if (one.example.occurrence_id, one.example.key) not in held)


def _changes(before: ExampleSuggestions, after: ExampleSuggestions) -> tuple[SuggestionChange, ...]:
    prior = {
        region_geometry_hash(one.proposal.geometry): one.proposal for one in before.suggestions
    }
    now = {region_geometry_hash(one.proposal.geometry): one.proposal for one in after.suggestions}
    changes: list[SuggestionChange] = []
    for key, proposal in now.items():
        if key not in prior:
            changes.append(
                SuggestionChange(
                    kind=SuggestionChangeKind.GAINED,
                    geometry=proposal.geometry,
                    score_after=proposal.confidence,
                )
            )
        elif prior[key].confidence != proposal.confidence:
            changes.append(
                SuggestionChange(
                    kind=SuggestionChangeKind.RESCORED,
                    geometry=proposal.geometry,
                    score_before=prior[key].confidence,
                    score_after=proposal.confidence,
                )
            )
    for key, proposal in prior.items():
        if key not in now:
            changes.append(
                SuggestionChange(
                    kind=SuggestionChangeKind.LOST,
                    geometry=proposal.geometry,
                    score_before=proposal.confidence,
                )
            )
    return tuple(changes)
