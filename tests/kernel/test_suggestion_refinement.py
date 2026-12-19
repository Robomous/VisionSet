"""SuggestionRefinementService: corrections move the suggestions, reproducibly (#1750)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.kernel.test_example_bank import _box
from tests.kernel.test_example_suggestion import (
    EXTRACTION,
    MODEL,
    Scripted,
    Suggest,
    _embedder,
)

from visionset.kernel import (
    ExampleBankStale,
    ExampleNotEligible,
    NegativeExampleContradicted,
    SuggestionCandidatesExceeded,
)
from visionset.kernel.domain import (
    MAXIMUM_REFINEMENT_CANDIDATES,
    RefinementRequest,
    SuggestionChangeKind,
)
from visionset.kernel.services import SuggestionRefinementService


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[Suggest]:
    made = Suggest(tmp_path)
    yield made
    made.workspace.close()


CANDIDATES = (_box(5.0), _box(6.0), _box(7.0), _box(8.0))


def _refine(rig: Suggest, bank, embedder: Scripted, min_score: float = 0.5, **decisions):
    return SuggestionRefinementService(rig.workspace).refine(
        bank,
        [RefinementRequest(origin=rig.origin, candidates=CANDIDATES)],
        min_score=min_score,
        model=MODEL,
        provider=embedder,
        extraction=EXTRACTION,
        **decisions,
    )


def _kinds(result) -> dict[float, tuple]:
    return {
        one.geometry.x: (one.kind, one.score_before, one.score_after)
        for one in result.assets[0].changes
    }


def _stored(rig: Suggest, *labels) -> list:
    with rig.workspace.unit_of_work() as uow:
        return [uow.annotations.get(one.id) for one in labels]


def test_a_confirmed_example_gains_the_candidates_it_resembles(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    label = rig.label(2, "sign", _box(7.0))
    new = rig.ref(2, label)
    reviewed = _stored(rig, *rig.positives, label)

    result = _refine(rig, bank, embedder, confirmed=[new])

    assert _kinds(result) == {7.0: (SuggestionChangeKind.GAINED, None, 1.0)}
    assert result.positives_added == 1
    assert (result.negatives_added, result.positives_withdrawn, result.negatives_withdrawn) == (
        0,
        0,
        0,
    )
    assert result.bank_revision_before == bank.revision != result.bank_revision_after
    assert [one.proposal.geometry.x for one in result.assets[0].before.suggestions] == [
        5.0,
        8.0,
        6.0,
    ]
    assert _stored(rig, *rig.positives, label) == reviewed
    held = {
        one.example.annotation_id for one in rig.service.bank(rig.project.id, 1, "sign").positives
    }
    assert {one.id for one in rig.positives} | {new.annotation_id} == held


def test_an_explicit_negative_lowers_the_candidate_it_resembles(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)

    result = _refine(rig, bank, embedder, 0.3, negatives=[rig.negative(2, _box(6.0))])

    kind, before, after = _kinds(result)[6.0]
    assert kind is SuggestionChangeKind.RESCORED
    assert before == pytest.approx(0.707107, abs=1e-6)
    assert after == pytest.approx(0.414214, abs=1e-6)
    assert set(_kinds(result)) == {6.0}
    assert result.negatives_added == 1 and result.positives_added == 0


def test_withdrawing_a_positive_loses_what_only_it_supported(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    first = rig.ref(0, rig.positives[0])

    result = _refine(rig, bank, embedder, withdrawn_positives=[first])

    assert _kinds(result)[5.0] == (SuggestionChangeKind.LOST, 1.0, None)
    assert result.positives_withdrawn == 1


def test_no_decision_changes_nothing_and_a_dismissal_is_not_a_negative(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)

    result = _refine(rig, bank, embedder)

    assert result.bank_revision_before == result.bank_revision_after
    assert result.assets[0].changes == ()
    assert result.assets[0].before == result.assets[0].after


def test_the_refined_scoring_is_the_scoring_of_the_new_bank(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    new = rig.ref(2, rig.label(2, "sign", _box(7.0)))

    result = _refine(rig, bank, embedder, confirmed=[new])

    after_bank = rig.service.snapshot(rig.project.id, 1, "sign")
    again = rig.suggest(after_bank, list(CANDIDATES), embedder, min_score=0.5)
    assert again == result.assets[0].after
    assert after_bank.revision == result.bank_revision_after


def test_a_refused_decision_leaves_the_bank_as_it_was(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    other_class = rig.ref(2, rig.label(2, "tree", _box(7.0)))
    covered = rig.negative(0, _box(1.0))

    with pytest.raises(ExampleNotEligible):
        _refine(
            rig,
            bank,
            embedder,
            confirmed=[other_class],
            withdrawn_positives=[rig.ref(0, rig.positives[0])],
        )
    with pytest.raises(NegativeExampleContradicted):
        _refine(rig, bank, embedder, negatives=[covered])

    assert rig.service.bank(rig.project.id, 1, "sign") == bank


def test_a_bank_that_moved_is_refused_before_anything_is_written(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    rig.service.add(rig.project.id, 1, "sign", negatives=[rig.negative(2, _box(6.0))])

    with pytest.raises(ExampleBankStale):
        _refine(rig, bank, embedder, confirmed=[rig.ref(2, rig.label(2, "sign", _box(7.0)))])
    with pytest.raises(ExampleBankStale):
        rig.service.revise(
            rig.project.id, 1, "sign", expected_revision=bank.revision, add_negatives=[]
        )


def test_the_candidate_budget_is_over_all_assets(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    many = tuple(_box(float(x)) for x in range(MAXIMUM_REFINEMENT_CANDIDATES // 5 + 1))
    requests = [RefinementRequest(origin=rig.origin, candidates=many)] * 5
    asked = len(embedder.requests)

    with pytest.raises(SuggestionCandidatesExceeded):
        SuggestionRefinementService(rig.workspace).refine(
            bank, requests, min_score=0.5, model=MODEL, provider=embedder, extraction=EXTRACTION
        )
    assert len(embedder.requests) == asked
