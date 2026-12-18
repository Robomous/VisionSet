"""Review queues: ranking supplied candidates by uncertainty, diversity and coverage."""

from __future__ import annotations

import json
import math
import random
from collections.abc import Iterator, Sequence
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from tests.fixtures.samples import MISSING_ANNOTATION_REPORT, SUSPECT_ANNOTATION_REPORT
from tests.kernel.test_embedding_outliers import MODEL as VECTOR_MODEL
from tests.kernel.test_embedding_outliers import Vectors
from tests.kernel.test_missing_annotations import World, _box

from visionset import wire
from visionset.kernel import AssetNotInDataset, DatasetNotFound, InvalidReviewQueueParameters
from visionset.kernel.domain import (
    MissingAnnotationReport,
    ReviewCandidate,
    ReviewEvidence,
    ReviewQueue,
    ReviewQueueParameters,
    ReviewWeights,
    SuspectAnnotationReport,
    UncertaintyMethod,
    UncertaintySource,
    annotation_revision,
    review_evidence,
)
from visionset.kernel.domain.review_queue import (
    READ_ONLY_NOTE,
    DistanceBasis,
    PlacedCandidate,
    build_review_queue,
    uncertainty_of,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.services import BatchService, JobService, QualityService


def _candidate(
    key: str, unit: int = 1, label_class: str = "car", **evidence: object
) -> ReviewCandidate:
    return ReviewCandidate.model_validate(
        {"key": key, "kind": "custom", "unit_id": UUID(int=unit), "label_class": label_class}
        | evidence
    )


def _placed(
    candidate: ReviewCandidate, sequence: int | None = None, asset: int | None = None
) -> PlacedCandidate:
    return PlacedCandidate(
        candidate,
        UUID(int=asset) if asset is not None else candidate.unit_id,
        None if sequence is None else UUID(int=1000 + sequence),
        None,
    )


def _queue(
    placed: Sequence[PlacedCandidate],
    parameters: ReviewQueueParameters | None = None,
    *,
    reviewed: Sequence[str] = (),
    reopen: Sequence[str] = (),
    reopen_all: bool = False,
    vectors: dict[UUID, tuple[float, ...]] | None = None,
    gone: Sequence[str] = (),
) -> ReviewQueue:
    return build_review_queue(
        subject_id="dataset",
        evidence=ReviewEvidence(
            candidates=tuple(one.candidate for one in placed),
            reviewed=tuple(reviewed),
            reopen=tuple(reopen),
            reopen_all=reopen_all,
        ),
        parameters=parameters or ReviewQueueParameters(),
        placed=placed,
        gone=gone,
        vectors=vectors or {},
    )


def _keys(queue: ReviewQueue) -> list[str]:
    return [one.key for one in queue.items]


UNCERTAIN = ReviewQueueParameters(weights=ReviewWeights(uncertainty=1, diversity=0, coverage=0))
DIVERSE = ReviewQueueParameters(weights=ReviewWeights(uncertainty=0, diversity=1, coverage=0))
COVERING = ReviewQueueParameters(weights=ReviewWeights(uncertainty=0, diversity=0, coverage=1))


def test_entropy_and_margin_are_used_only_for_a_full_distribution() -> None:
    flat = _candidate("flat", probabilities={"car": 0.25, "van": 0.25, "bike": 0.25, "bus": 0.25})
    sure = _candidate("sure", probabilities={"car": 0.9, "van": 0.1})

    assert uncertainty_of(flat, UncertaintyMethod.ENTROPY).value == pytest.approx(1.0)
    assert uncertainty_of(flat, UncertaintyMethod.MARGIN).value == pytest.approx(1.0)
    entropy = -(0.9 * math.log(0.9) + 0.1 * math.log(0.1)) / math.log(2)
    assert uncertainty_of(sure, UncertaintyMethod.ENTROPY).value == pytest.approx(entropy)
    assert uncertainty_of(sure, UncertaintyMethod.MARGIN).value == pytest.approx(0.2)
    assert uncertainty_of(sure, UncertaintyMethod.MARGIN).source is UncertaintySource.MARGIN


def test_without_a_distribution_the_proxies_are_tried_in_order() -> None:
    both = _candidate("both", disagreement=0.7, confidence=0.2)
    confident = _candidate("confident", confidence=0.8)
    bare = _candidate("bare")

    assert uncertainty_of(both, UncertaintyMethod.ENTROPY).value == 0.7
    assert uncertainty_of(both, UncertaintyMethod.ENTROPY).source is UncertaintySource.DISAGREEMENT
    assert uncertainty_of(confident, UncertaintyMethod.ENTROPY).value == pytest.approx(0.2)
    assert uncertainty_of(confident, UncertaintyMethod.ENTROPY).source is (
        UncertaintySource.CONFIDENCE
    )
    assert uncertainty_of(bare, UncertaintyMethod.ENTROPY).source is UncertaintySource.NONE

    queue = _queue([_placed(one) for one in (both, confident, bare)])
    assert queue.uncertainty_sources == {
        "entropy": 0,
        "margin": 0,
        "disagreement": 1,
        "confidence": 1,
        "none": 1,
    }


def test_uncertainty_alone_ranks_by_the_raw_value_min_max_normalized() -> None:
    placed = [
        _placed(_candidate(f"k{n}", disagreement=value)) for n, value in enumerate([0.2, 0.9, 0.5])
    ]

    queue = _queue(placed, UNCERTAIN)

    assert _keys(queue) == ["k1", "k2", "k0"]
    assert [one.components.uncertainty for one in queue.items] == [1.0, 0.4286, 0.0]
    assert [one.uncertainty for one in queue.items] == [0.9, 0.5, 0.2]
    assert [one.score for one in queue.items] == [1.0, 0.4286, 0.0]


def test_equal_uncertainty_normalizes_to_zero() -> None:
    queue = _queue([_placed(_candidate(f"k{n}", disagreement=0.6)) for n in range(3)], UNCERTAIN)
    assert {one.components.uncertainty for one in queue.items} == {0.0}
    noisy = _queue(
        [
            _placed(_candidate("a", disagreement=0.7225221516688661)),
            _placed(_candidate("b", disagreement=0.7225221516688662)),
        ],
        UNCERTAIN,
    )
    assert {one.components.uncertainty for one in noisy.items} == {0.0}


def test_diversity_alone_is_greedy_k_center_over_the_vectors() -> None:
    vectors = {
        UUID(int=1): (1.0, 0.0),
        UUID(int=2): (0.0, 1.0),
        UUID(int=3): (-1.0, 0.0),
        UUID(int=4): (math.sqrt(0.5), math.sqrt(0.5)),
    }
    placed = [_placed(_candidate(f"a{n}", unit=n)) for n in range(1, 5)]

    queue = _queue(placed, DIVERSE, vectors=vectors)

    def apart(left: str, right: str) -> float:
        one, other = vectors[UUID(int=int(left[1:]))], vectors[UUID(int=int(right[1:]))]
        return max(0.0, 1.0 - sum(a * b for a, b in zip(one, other, strict=True))) / 2.0

    first, *rest = queue.items
    assert first.distance is None and first.distance_basis is None
    assert all(one.distance_basis is DistanceBasis.VECTOR for one in rest)
    chosen = [first.key]
    for one in rest:
        open_ = [key for key in ("a1", "a2", "a3", "a4") if key not in chosen]
        reach = {key: min(apart(key, done) for done in chosen) for key in open_}
        assert one.distance == round(max(reach.values()), 4)
        assert reach[one.key] == max(reach.values())
        chosen.append(one.key)
    assert queue.vectors == 4


def test_without_vectors_the_distance_is_categorical() -> None:
    placed = [
        _placed(_candidate("same", unit=1)),
        _placed(_candidate("other-class", unit=1, label_class="van")),
        _placed(_candidate("other-asset", unit=2)),
    ]

    queue = _queue(placed, ReviewQueueParameters(size=3, seed=0))

    distances = {one.key: one.distance for one in queue.items[1:]}
    assert all(one.distance_basis in (None, DistanceBasis.CATEGORICAL) for one in queue.items)
    assert set(distances.values()) <= {round(1 / 3, 4), round(2 / 3, 4), 1.0}


def test_coverage_prefers_a_class_and_a_sequence_the_queue_lacks() -> None:
    placed = [
        _placed(_candidate("car-a", unit=1), sequence=1),
        _placed(_candidate("car-b", unit=2), sequence=1),
        _placed(_candidate("van-a", unit=3, label_class="van"), sequence=1),
        _placed(_candidate("car-c", unit=4), sequence=2),
    ]

    queue = _queue(placed, COVERING.model_copy(update={"size": 3}))

    second, third = queue.items[1], queue.items[2]
    assert queue.items[0].adds_class and queue.items[0].adds_group
    assert {second.key, third.key} >= {"van-a", "car-c"} - {queue.items[0].key}
    assert second.components.coverage == 1.0


def test_caps_hold_a_class_and_a_sequence_and_say_so() -> None:
    placed = [_placed(_candidate(f"car{n}", unit=n), sequence=1) for n in range(1, 5)]
    placed.append(_placed(_candidate("van", unit=9, label_class="van"), sequence=2))

    by_class = _queue(placed, ReviewQueueParameters(size=5, max_per_class=2))
    by_sequence = _queue(placed, ReviewQueueParameters(size=5, max_per_sequence=1))

    assert sum(one.label_class == "car" for one in by_class.items) == 2
    assert (by_class.queued, by_class.remaining, by_class.held_by_quota) == (3, 2, 2)
    assert [one.sequence_id for one in by_sequence.items].count(UUID(int=1001)) == 1
    assert by_sequence.held_by_quota == 3


def test_a_queue_stopped_by_size_holds_nothing_by_quota() -> None:
    placed = [_placed(_candidate(f"k{n}", unit=n)) for n in range(1, 6)]
    queue = _queue(placed, ReviewQueueParameters(size=2, max_per_class=4))
    assert (queue.queued, queue.remaining, queue.held_by_quota) == (2, 3, 0)


def test_ties_go_to_the_seeded_order_and_are_recorded() -> None:
    placed = [_placed(_candidate(f"k{n}", unit=1)) for n in range(6)]

    orders = {seed: _keys(_queue(placed, ReviewQueueParameters(seed=seed))) for seed in range(8)}

    assert orders[3] == _keys(_queue(placed, ReviewQueueParameters(seed=3)))
    assert len({tuple(one) for one in orders.values()}) > 1
    queue = _queue(placed, ReviewQueueParameters(seed=3))
    assert queue.items[0].tied and queue.ties >= 1
    assert "tied, ordered by seed 3" in queue.items[0].reason


def test_reviewed_candidates_are_left_out_unless_reopened() -> None:
    placed = [_placed(_candidate(f"k{n}", unit=n, disagreement=0.1 * n)) for n in range(1, 5)]

    closed = _queue(placed, reviewed=["k4", "k2"])
    one_back = _queue(placed, reviewed=["k4", "k2"], reopen=["k4"])
    all_back = _queue(placed, reviewed=["k4", "k2"], reopen_all=True)

    assert set(_keys(closed)) == {"k1", "k3"}
    assert (closed.reviewed_excluded, closed.eligible, closed.reopened) == (2, 2, 0)
    assert set(_keys(one_back)) == {"k1", "k3", "k4"}
    reopened = next(one for one in one_back.items if one.key == "k4")
    assert reopened.reopened and "reopened after review" in reopened.reason
    assert (all_back.reviewed_excluded, all_back.reopened) == (0, 2)


def test_reopening_a_key_that_was_not_reviewed_is_refused() -> None:
    with pytest.raises(ValidationError, match="not reviewed"):
        ReviewEvidence(candidates=(_candidate("k"),), reopen=("k",))


def test_gone_candidates_are_counted_and_never_queued() -> None:
    queue = _queue([_placed(_candidate("kept"))], gone=["stale"])
    assert (queue.candidates, queue.gone, queue.queued) == (2, 1, 1)


@pytest.mark.parametrize(
    "given",
    [
        {"size": 0},
        {"size": 501},
        {"seed": -1},
        {"seed": 2**31},
        {"max_per_class": 0},
        {"max_per_sequence": 0},
        {"uncertainty_weight": -0.1},
        {"diversity_weight": math.inf},
        {"coverage_weight": math.nan},
        {"coverage_weight": 1000.5},
        {"uncertainty_weight": 0.0, "diversity_weight": 0.0, "coverage_weight": 0.0},
    ],
)
def test_invalid_parameters_are_refused_with_a_coded_error(given: dict[str, object]) -> None:
    with pytest.raises(InvalidReviewQueueParameters):
        ReviewQueueParameters.overriding(**given)  # type: ignore[arg-type]
    assert ERROR_CODES[InvalidReviewQueueParameters] == "INVALID_REVIEW_QUEUE_PARAMETERS"


def test_parameter_edges_are_allowed_and_omitted_ones_take_defaults() -> None:
    edges = ReviewQueueParameters.overriding(
        size=500, seed=2**31 - 1, max_per_class=1, uncertainty_weight=0.0, coverage_weight=1000.0
    )
    assert edges.weights == ReviewWeights(uncertainty=0.0, diversity=1.0, coverage=1000.0)
    assert ReviewQueueParameters.overriding() == ReviewQueueParameters()
    defaults = ReviewQueueParameters()
    assert (defaults.size, defaults.seed, defaults.uncertainty) == (
        50,
        0,
        UncertaintyMethod.ENTROPY,
    )


@pytest.mark.parametrize(
    "evidence",
    [
        {"probabilities": {"car": 1.0}},
        {"probabilities": {"car": 0.5, "van": 0.4}},
        {"probabilities": {"car": 1.2, "van": -0.2}},
        {"probabilities": {"": 0.5, "van": 0.5}},
        {"disagreement": 1.5},
        {"confidence": -0.1},
        {"disagreement": math.nan},
        {"kind": ""},
        {"unknown": 1},
    ],
)
def test_malformed_candidates_are_a_validation_error(evidence: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _candidate("k", **evidence)


def test_a_distribution_within_the_tolerance_is_full() -> None:
    assert _candidate("k", probabilities={"car": 0.6, "van": 0.4005}).probabilities


def test_candidate_keys_must_be_distinct() -> None:
    with pytest.raises(ValidationError, match="distinct"):
        ReviewEvidence(candidates=(_candidate("k"), _candidate("k", unit=2)))


def test_the_same_inputs_give_the_same_queue_in_any_order() -> None:
    rng = random.Random(1782)
    placed = [
        _placed(
            _candidate(
                f"k{n}", unit=n % 7, label_class=("car", "van")[n % 2], disagreement=rng.random()
            ),
            sequence=n % 3,
        )
        for n in range(40)
    ]
    expected = _queue(placed, ReviewQueueParameters(size=15, seed=4))
    shuffled = list(placed)
    rng.shuffle(shuffled)
    again = _queue(shuffled, ReviewQueueParameters(size=15, seed=4))

    assert again == expected
    assert expected.evidence_revision == again.evidence_revision


def test_the_revisions_move_with_the_evidence_and_the_workspace() -> None:
    base = [_placed(_candidate("k", disagreement=0.5))]
    changed = [_placed(_candidate("k", disagreement=0.6))]
    relabeled = [PlacedCandidate(base[0].candidate, base[0].asset_id, None, "b" * 64)]

    queue = _queue(base)
    assert _queue(changed).evidence_revision != queue.evidence_revision
    assert _queue(changed).workspace_revision == queue.workspace_revision
    assert _queue(relabeled).workspace_revision != queue.workspace_revision
    assert _queue(relabeled).evidence_revision == queue.evidence_revision


def test_every_item_explains_itself_and_the_queue_says_it_changes_nothing() -> None:
    queue = _queue(
        [_placed(_candidate("k", probabilities={"car": 0.5, "van": 0.5}, reason="from a model"))]
    )
    (item,) = queue.items
    assert item.reason.startswith("Uncertainty 1.00 from normalized entropy of 2 class")
    assert item.reason.endswith("A candidate to review, not a confirmed error.")
    assert item.evidence == "from a model"
    assert queue.note == READ_ONLY_NOTE


def test_suspect_and_missing_reports_become_candidates() -> None:
    evidence = review_evidence(
        suspect=SUSPECT_ANNOTATION_REPORT,
        missing=MISSING_ANNOTATION_REPORT,
        candidates=[_candidate("own")],
    )

    kinds = sorted(one.kind for one in evidence.candidates)
    assert kinds == sorted(
        ["custom"]
        + [f"suspect_{one.kind.value}" for one in SUSPECT_ANNOTATION_REPORT.findings]
        + ["missing", "missing_reviewed_negative"]
    )
    negative = next(one for one in evidence.candidates if one.kind == "missing_reviewed_negative")
    assert evidence.reviewed == (negative.key,)
    finding = SUSPECT_ANNOTATION_REPORT.findings[0]
    from_finding = next(
        one for one in evidence.candidates if one.annotation_id == finding.annotation_id
    )
    assert (from_finding.unit_id, from_finding.disagreement) == (finding.unit_id, finding.score)
    assert [one.name for one in evidence.sources] == ["suspect_annotations", "missing_annotations"]
    reopened = review_evidence(missing=MISSING_ANNOTATION_REPORT, reopen=[negative.key])
    assert reopened.reopen == (negative.key,)


def test_a_report_read_back_from_its_json_is_the_same_evidence() -> None:
    suspect = SuspectAnnotationReport.model_validate(
        json.loads(json.dumps(wire.suspect_annotation_report(SUSPECT_ANNOTATION_REPORT)))
    )
    missing = MissingAnnotationReport.model_validate(
        json.loads(json.dumps(wire.missing_annotation_report(MISSING_ANNOTATION_REPORT)))
    )
    assert review_evidence(suspect=suspect, missing=missing) == review_evidence(
        suspect=SUSPECT_ANNOTATION_REPORT, missing=MISSING_ANNOTATION_REPORT
    )


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def _rank(world: World, *candidates: ReviewCandidate, **given: object) -> ReviewQueue:
    return QualityService(world.workspace).rank_review_queue(
        world.dataset_id,
        ReviewEvidence(candidates=candidates),
        ReviewQueueParameters(**given),  # type: ignore[arg-type]
    )


def test_the_service_places_candidates_by_occurrence_and_sequence(world: World) -> None:
    _, (first, second) = world.clip([4, 4])
    _, (still,) = world.clip([7])
    world.join(first.asset_id, still.asset_id)
    label = world.label(first.asset_id, "car", _box(4))

    queue = _rank(
        world,
        _candidate("on-occurrence", disagreement=0.9).model_copy(
            update={"unit_id": second.id, "annotation_id": label.id}
        ),
        _candidate("on-asset", disagreement=0.2).model_copy(update={"unit_id": still.asset_id}),
    )

    items = {one.key: one for one in queue.items}
    assert items["on-occurrence"].unit_id == second.id
    assert items["on-occurrence"].asset_id == first.asset_id
    assert items["on-occurrence"].sequence_id == second.source_id
    assert items["on-occurrence"].annotation_revision == annotation_revision(label)
    assert items["on-asset"].sequence_id == still.source_id
    assert queue.vector_reason and queue.vectors == 0 and queue.embedding_model is None


def test_a_candidate_whose_label_is_gone_is_counted(world: World) -> None:
    _, (frame,) = world.clip([1])
    world.join(frame.asset_id)
    label = world.label(frame.asset_id, "car", _box(4))
    candidate = _candidate("about-a-label").model_copy(
        update={"unit_id": frame.asset_id, "annotation_id": label.id}
    )
    assert _rank(world, candidate).queued == 1
    with world.workspace.unit_of_work() as uow:
        uow.annotations.delete(label.id)

    queue = _rank(world, candidate)

    assert (queue.gone, queue.queued) == (1, 0)


def test_the_queue_reads_only(world: World) -> None:
    batch_id, (labeled, empty) = world.clip([0, 1])
    world.join(labeled.asset_id, empty.asset_id)
    label = world.label(labeled.asset_id, "car", _box(4))
    batches = BatchService(world.workspace)
    batches.approve(batch_id, None)
    batches.start(batch_id)
    (job,) = batches.jobs(batch_id)
    JobService(world.workspace).start(job.id)

    def state() -> object:
        with world.workspace.unit_of_work() as uow:
            return (
                [list(uow.annotations.list(one.asset_id)) for one in (labeled, empty)],
                uow.annotation_jobs.get(job.id),
                uow.batches.get(batch_id),
                sorted(one.asset_id for one in uow.dataset_members.list(world.dataset_id)),
            )

    before = state()
    queue = _rank(
        world,
        _candidate("a", disagreement=0.9).model_copy(
            update={"unit_id": labeled.asset_id, "annotation_id": label.id}
        ),
        _candidate("b", confidence=0.3).model_copy(update={"unit_id": empty.id}),
    )
    assert queue.queued == 2
    assert state() == before


def test_a_unit_outside_the_dataset_is_refused(world: World) -> None:
    _, (member,) = world.clip([0])
    world.join(member.asset_id)
    _, (stray,) = world.clip([9])
    for unit_id in (uuid4(), stray.asset_id, stray.id):
        with pytest.raises(AssetNotInDataset):
            _rank(world, _candidate("k").model_copy(update={"unit_id": unit_id}))


def test_an_unknown_dataset_is_refused(world: World) -> None:
    with pytest.raises(DatasetNotFound):
        QualityService(world.workspace).rank_review_queue(uuid4())


def test_an_empty_queue_is_a_queue(world: World) -> None:
    queue = QualityService(world.workspace).rank_review_queue(world.dataset_id)
    assert (queue.candidates, queue.queued, queue.items) == (0, 0, ())


@pytest.fixture
def trunk(tmp_path: Path) -> Iterator[Vectors]:
    made = Vectors(tmp_path)
    yield made
    made.workspace.close()


def test_stored_vectors_measure_diversity(trunk: Vectors) -> None:
    trunk.put({"east": [1.0, 0.0, 0.0], "east2": [0.99, 0.01, 0.0], "north": [0.0, 1.0, 0.0]})
    trunk.add("bare", None)

    def evidence(*names: str) -> ReviewEvidence:
        return ReviewEvidence(
            candidates=tuple(
                _candidate(name).model_copy(update={"unit_id": trunk.ids[name]}) for name in names
            )
        )

    service = QualityService(trunk.workspace)
    stored = evidence("east", "east2", "north")
    two = DIVERSE.model_copy(update={"size": 2})

    queue = service.rank_review_queue(trunk.dataset_id, stored, two, embedding_model=VECTOR_MODEL)

    assert queue.embedding_model == VECTOR_MODEL
    assert (queue.vectors, queue.vector_reason) == (3, None)
    assert queue.items[1].distance_basis is DistanceBasis.VECTOR
    first, second = queue.items
    assert "north" in {first.key, second.key}
    assert second.distance is not None and second.distance > 0.49
    without = service.rank_review_queue(trunk.dataset_id, stored, two)
    assert (without.vectors, without.embedding_model) == (0, None)
    assert without.workspace_revision != queue.workspace_revision

    mixed = service.rank_review_queue(
        trunk.dataset_id,
        evidence("east", "east2", "north", "bare"),
        DIVERSE,
        embedding_model=VECTOR_MODEL,
    )
    assert all(one.distance_basis is DistanceBasis.CATEGORICAL for one in mixed.items[1:])
    assert mixed.vectors == 0
    assert mixed.vector_reason is not None and "1 eligible candidate" in mixed.vector_reason
