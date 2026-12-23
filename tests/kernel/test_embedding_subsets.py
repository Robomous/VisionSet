"""A preview of a diverse subset of stored vectors: deterministic, constrained, read-only."""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.kernel.test_embedding import MODEL
from tests.kernel.test_embedding_evidence import Promoted
from tests.kernel.test_embedding_outliers import FAR, Vectors, _cluster

from visionset.kernel import InvalidSubsetParameters
from visionset.kernel.domain import (
    EmbeddingSubjectKind,
    EmbeddingSubsetReport,
    RegionExtraction,
    SubsetMethod,
    SubsetParameters,
    SubsetStatus,
    embedding_subsets,
)
from visionset.kernel.domain.embedding_outliers import OutlierSubject, cosine_distances, unit_of
from visionset.kernel.domain.embedding_representativeness import Draws, GroupedSubject
from visionset.kernel.domain.embedding_subsets import (
    _measure,
    _sample,
    _stratified,
    assess_subset,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.services import EmbeddingService, QualityService

AXES = ([1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0])


def _subject(n: int, values: list[float], group: str | None) -> GroupedSubject:
    return GroupedSubject(OutlierSubject(UUID(int=n + 1), None, None, f"k{n:03}", values), group)


def _blobs(sizes: tuple[int, ...], spread: float = 0.01, seed: int = 0) -> list[GroupedSubject]:
    rng = random.Random(seed)
    made: list[GroupedSubject] = []
    for scene, size in enumerate(sizes):
        for _ in range(size):
            values = [one + rng.gauss(0, spread) for one in AXES[scene]]
            made.append(_subject(len(made), values, None))
    return made


def _scene(report: EmbeddingSubsetReport, subjects: list[GroupedSubject]) -> list[int]:
    where = {one.subject.asset_id: at for at, one in enumerate(subjects)}
    return [where[pick.asset_id] for pick in report.picks]


def _preview(
    subjects: list[GroupedSubject],
    parameters: SubsetParameters,
    kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
) -> EmbeddingSubsetReport:
    return assess_subset(
        subject_id="d",
        model=MODEL,
        kind=kind,
        extraction=RegionExtraction(),
        parameters=parameters,
        current=subjects,
        missing=0,
        stale=0,
    )


def _classed(sizes: dict[str, int], seed: int = 0) -> list[GroupedSubject]:
    rng = random.Random(seed)
    made: list[GroupedSubject] = []
    for scene, (label, size) in enumerate(sizes.items()):
        for _ in range(size):
            values = [one + rng.gauss(0, 0.02) for one in AXES[scene]]
            made.append(_subject(len(made), values, label))
    return made


REGION = EmbeddingSubjectKind.REGION


def test_a_budget_of_four_reaches_each_of_four_scenes() -> None:
    for method in list(SubsetMethod):
        subjects = _blobs((10, 10, 10, 10))

        report = _preview(subjects, SubsetParameters(budget=4, method=method))

        assert report.status is SubsetStatus.JUDGED and report.selected == 4, method
        assert sorted(at // 10 for at in _scene(report, subjects)) == [0, 1, 2, 3], method
        assert report.quality is not None and report.quality.coverage_radius < 0.1, method


def test_kcenter_reaches_a_tiny_scene_whatever_the_seed() -> None:
    for seed in range(6):
        subjects = _blobs((30, 30, 30, 2))

        report = _preview(subjects, SubsetParameters(budget=4, seed=seed))

        assert sorted(min(at // 30, 3) for at in _scene(report, subjects)) == [0, 1, 2, 3], seed


def test_every_pick_is_ranked_and_kcenter_distances_never_grow() -> None:
    subjects = _blobs((12, 8, 6, 4), spread=0.05)

    report = _preview(subjects, SubsetParameters(budget=10))

    assert [pick.rank for pick in report.picks] == list(range(1, 11))
    first, *rest = report.picks
    assert first.distance is None and "first centre" in first.reason
    distances = [pick.distance for pick in rest]
    assert all(one is not None for one in distances)
    assert distances == sorted(distances, reverse=True)  # type: ignore[type-var]


def test_the_same_seed_and_inputs_give_the_same_selection_in_any_input_order() -> None:
    subjects = _blobs((15, 10, 8, 5), spread=0.08, seed=2)
    shuffled = subjects[:]
    random.Random(9).shuffle(shuffled)
    for method in SubsetMethod:
        given = SubsetParameters(budget=9, method=method, seed=4)

        first, second, other = (
            _preview(subjects, given),
            _preview(subjects, given),
            _preview(shuffled, given),
        )

        assert first.model_dump_json() == second.model_dump_json()
        assert [p.asset_id for p in first.picks] == [p.asset_id for p in other.picks]
        assert first.digest == other.digest


def test_the_seed_picks_the_first_centre_of_kcenter_and_is_ignored_by_facility() -> None:
    subjects = _blobs((15, 10, 8, 5), spread=0.08, seed=2)

    firsts = {
        _preview(subjects, SubsetParameters(budget=3, seed=seed)).picks[0].asset_id
        for seed in range(12)
    }
    facility = {
        tuple(
            p.asset_id
            for p in _preview(
                subjects, SubsetParameters(budget=3, method=SubsetMethod.FACILITY, seed=seed)
            ).picks
        )
        for seed in range(12)
    }

    assert len(firsts) > 1
    assert len(facility) == 1


def test_facility_location_goes_where_the_data_is_and_kcenter_goes_where_it_is_not() -> None:
    subjects = _blobs((20, 1))
    lone = subjects[-1].subject.asset_id
    crowd = {one.subject.asset_id for one in subjects[:20]}

    one = _preview(subjects, SubsetParameters(budget=1, method=SubsetMethod.FACILITY))
    two = _preview(subjects, SubsetParameters(budget=2, method=SubsetMethod.FACILITY))
    far = _preview(subjects, SubsetParameters(budget=2))

    assert one.picks[0].asset_id in crowd
    assert lone in {p.asset_id for p in two.picks}
    assert lone in {p.asset_id for p in far.picks}
    assert "coverage gain" in one.picks[0].reason


def _naive_facility(subjects: list[GroupedSubject], budget: int) -> list[UUID]:
    ordered = sorted(subjects, key=lambda one: one.subject.name)
    distance = cosine_distances([unit_of(one.subject.values) for one in ordered])
    similarity = [[1.0 - apart / 2.0 for apart in row] for row in distance]
    covered = [0.0] * len(ordered)
    chosen: list[int] = []
    for _ in range(budget):
        gains = {
            at: sum(
                max(0.0, similarity[at][other] - covered[other]) for other in range(len(ordered))
            )
            for at in range(len(ordered))
            if at not in chosen
        }
        best = max(gains, key=lambda at: (gains[at], -at))
        chosen.append(best)
        covered = [max(covered[other], similarity[best][other]) for other in range(len(ordered))]
    return [ordered[at].subject.asset_id for at in chosen]


def test_lazy_facility_location_chooses_what_the_exhaustive_greedy_chooses() -> None:
    for seed in (
        1,
        2,
        3,
    ):
        rng = random.Random(seed)
        subjects = [_subject(at, [rng.gauss(0, 1) for _ in range(5)], None) for at in range(45)]

        report = _preview(subjects, SubsetParameters(budget=14, method=SubsetMethod.FACILITY))

        assert [p.asset_id for p in report.picks] == _naive_facility(subjects, 14), seed


def test_lazy_facility_location_matches_the_exhaustive_greedy_on_antipodal_vectors() -> None:
    rng = random.Random(9)
    base = [[rng.gauss(0, 1) for _ in range(4)] for _ in range(8)]
    vectors = [*base, *([-value for value in one] for one in base), *AXES]
    subjects = [_subject(at, values, None) for at, values in enumerate(vectors)]

    report = _preview(subjects, SubsetParameters(budget=10, method=SubsetMethod.FACILITY))

    assert [p.asset_id for p in report.picks] == _naive_facility(subjects, 10)


def test_a_rare_class_is_protected_by_the_default_minimum() -> None:
    plain = SubsetParameters(budget=3, method=SubsetMethod.FACILITY, min_per_class=0)
    crowd = _classed({"common": 42})
    picked = set(_scene(_preview(crowd, plain, REGION), crowd))
    rare = [at for at in range(len(crowd)) if at not in picked][:2]
    subjects = [
        _subject(at, one.subject.values, "rare" if at in rare else "common")
        for at, one in enumerate(crowd)
    ]

    unprotected = _preview(subjects, plain, REGION)
    protected = _preview(subjects, SubsetParameters(budget=3, method=SubsetMethod.FACILITY), REGION)

    assert Counter(p.label_class for p in unprotected.picks)["rare"] == 0
    assert protected.parameters.min_per_class == 1
    assert Counter(p.label_class for p in protected.picks)["rare"] >= 1
    assert protected.picks[0].reason.startswith("class minimum of")


def test_a_minimum_gives_each_class_that_many_picks_before_the_rest_is_filled() -> None:
    subjects = _classed({"a": 20, "b": 20, "c": 3})

    report = _preview(subjects, SubsetParameters(budget=8, min_per_class=2), REGION)

    held = Counter(p.label_class for p in report.picks)
    assert held["a"] >= 2 and held["b"] >= 2 and held["c"] >= 2 and sum(held.values()) == 8
    assert {row.label: row.selected for row in report.classes} == dict(held)


def test_a_cap_stops_a_class_taking_more_than_its_share() -> None:
    subjects = _classed({"a": 30, "b": 10, "c": 10})

    report = _preview(
        subjects, SubsetParameters(budget=9, max_per_class=3, method=SubsetMethod.FACILITY), REGION
    )

    assert max(Counter(p.label_class for p in report.picks).values()) == 3
    assert report.selected == 9


def test_a_class_with_fewer_members_than_the_minimum_is_short_and_listed_first() -> None:
    subjects = _classed({"a": 12, "b": 12, "tiny": 1})

    report = _preview(subjects, SubsetParameters(budget=7, min_per_class=3), REGION)

    first, *rest = report.classes
    assert (first.label, first.members, first.selected, first.short) == ("tiny", 1, 1, True)
    assert not any(one.short for one in rest)
    assert [one.label for one in rest] == ["a", "b"]


def test_constraints_that_cannot_be_met_are_refused_naming_the_numbers() -> None:
    for given, needle in (
        (
            {"budget": 3, "min_per_class": 2},
            "min_per_class=2 over 3 class(es) needs 6 picks, more than budget=3",
        ),
        ({"budget": 40}, "budget=40 is more than the 9 comparable vectors"),
        (
            {"budget": 8, "max_per_class": 2},
            "max_per_class=2 over 3 class(es) allows 6 picks, fewer than budget=8",
        ),
    ):
        subjects = _classed({"a": 4, "b": 3, "c": 2})

        with pytest.raises(InvalidSubsetParameters) as caught:
            _preview(subjects, SubsetParameters(**given), REGION)
            pytest.fail(f"{(given, needle)!r} was accepted")

        assert needle in str(caught.value), (given, needle)


def test_parameters_out_of_range_or_contradicting_each_other_are_refused() -> None:
    for given in (
        {"budget": 0},
        {"budget": 501},
        {"budget": 3, "seed": -1},
        {"budget": 3, "seed": 2**31},
        {"budget": 3, "min_per_class": -1},
        {"budget": 3, "max_per_class": 0},
        {"budget": 3, "min_per_class": 4, "max_per_class": 2},
    ):
        with pytest.raises(InvalidSubsetParameters):
            SubsetParameters(**given)
            pytest.fail(f"{given!r} was accepted")


def test_the_error_is_a_coded_422_family_error() -> None:
    assert ERROR_CODES[InvalidSubsetParameters] == "INVALID_SUBSET_PARAMETERS"


def test_a_budget_missing_is_a_validation_error_not_a_default() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        SubsetParameters.overriding(method=SubsetMethod.FACILITY)


def test_class_constraints_need_region_vectors() -> None:
    subjects = _blobs((6, 6))

    for given in ({"min_per_class": 1}, {"max_per_class": 2}):
        with pytest.raises(InvalidSubsetParameters, match="kind region"):
            _preview(subjects, SubsetParameters(budget=3, **given))

    report = _preview(subjects, SubsetParameters(budget=3))
    assert report.parameters.min_per_class is None and report.classes == ()


def test_the_defaults_are_the_documented_ones() -> None:
    given = SubsetParameters(budget=5)

    assert (given.method, given.seed, given.min_per_class, given.max_per_class) == (
        SubsetMethod.KCENTER,
        0,
        None,
        None,
    )
    assert given.for_kind(REGION).min_per_class == 1
    assert embedding_subsets.REDUNDANCY_RADIUS == 0.1


def test_the_report_says_it_is_a_preview_and_nothing_applies_it() -> None:
    report = _preview(_blobs((6, 6)), SubsetParameters(budget=3))

    assert report.preview is True
    assert "nothing in the dataset was selected, moved, deleted or reassigned" in report.note
    assert "separate action this call does not offer" in report.note


def test_the_selection_is_measured_against_a_random_and_a_stratified_baseline() -> None:
    subjects = _classed({"a": 30, "b": 30, "c": 30, "d": 30})

    report = _preview(subjects, SubsetParameters(budget=4), REGION)
    asset = _preview(_blobs((10, 10)), SubsetParameters(budget=2))

    assert report.quality is not None and report.quality.name == "kcenter"
    assert [one.name for one in report.baselines] == ["random", "stratified"]
    assert (report.quality.classes_present, report.quality.classes_selected) == (4, 4)
    assert [one.name for one in asset.baselines] == ["random"]


def test_redundancy_is_the_share_of_picks_with_another_within_the_radius() -> None:
    twins = [[1.0, 0.0, 0.0], [1.0, 0.01, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    distance = cosine_distances([unit_of(one) for one in twins])

    near = _measure("x", [0, 1, 2], distance, [None] * 4)
    apart = _measure("x", [0, 2, 3], distance, [None] * 4)

    assert (near.redundancy, apart.redundancy) == (0.6667, 0.0)


def test_the_coverage_radius_is_the_worst_nearest_distance_and_the_mean_its_average() -> None:
    points = [[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]]
    distance = cosine_distances([unit_of(one) for one in points])

    measure = _measure("x", [0], distance, [None] * 3)

    assert measure.coverage_radius == 2.0
    assert measure.mean_distance == 1.0


def test_a_stratified_sample_gives_each_class_its_proportional_share() -> None:
    groups: list[str | None] = ["a"] * 6 + ["b"] * 3 + ["c"]

    picked = _stratified(groups, 5, Draws(0))

    assert Counter(groups[at] for at in picked) == {"a": 3, "b": 2}
    assert picked == _stratified(groups, 5, Draws(0))


def test_a_random_sample_is_distinct_sorted_and_repeatable() -> None:
    first = _sample(50, 12, Draws(5))

    assert first == sorted(set(first)) and len(first) == 12
    assert first == _sample(50, 12, Draws(5)) and first != _sample(50, 12, Draws(6))
    assert _sample(7, 7, Draws(1)) == list(range(7))


def test_a_budget_as_large_as_the_vectors_chooses_them_all() -> None:
    subjects = _blobs((4, 3))

    report = _preview(subjects, SubsetParameters(budget=7))

    assert sorted(_scene(report, subjects)) == list(range(7))
    assert report.quality is not None and report.quality.coverage_radius == 0.0


def test_exact_duplicates_do_not_break_the_selection() -> None:
    subjects = [_subject(at, AXES[at % 2], None) for at in range(8)]

    for method in SubsetMethod:
        report = _preview(subjects, SubsetParameters(budget=6, method=method))
        assert report.selected == 6 and len({p.asset_id for p in report.picks}) == 6


def test_every_tie_goes_to_the_lower_subject_name() -> None:
    twins = [_subject(at, AXES[0], None) for at in range(6)]

    facility = _preview(twins, SubsetParameters(budget=3, method=SubsetMethod.FACILITY))
    kcenter = _preview(twins, SubsetParameters(budget=4, seed=2))

    assert _scene(facility, twins) == [0, 1, 2]
    first, *rest = _scene(kcenter, twins)
    assert rest == [at for at in range(6) if at != first][:3]


def test_nothing_comparable_selects_nothing_and_says_why() -> None:
    zero = [_subject(0, [0.0, 0.0], None)]

    report = _preview(zero, SubsetParameters(budget=2))

    assert report.status is SubsetStatus.NOT_ENOUGH_VECTORS
    assert (report.current, report.unusable, report.compared, report.selected) == (1, 1, 0, 0)
    assert report.quality is None and report.baselines == () and report.reason


class Chosen(Vectors):
    def chosen(self, budget: int = 3, **given: object) -> EmbeddingSubsetReport:
        return QualityService(self.workspace).preview_embedding_subset(
            self.dataset_id,
            MODEL,
            SubsetParameters(budget=budget, **given),  # type: ignore[arg-type]
        )


@pytest.fixture
def trunk(tmp_path: Path) -> Iterator[Chosen]:
    made = Chosen(tmp_path)
    yield made
    made.workspace.close()


@pytest.fixture()
def promoted(tmp_path: Path) -> Iterator[Promoted]:
    made = Promoted(tmp_path)
    yield made
    made.close()


def _trunk_with_a_far_one(trunk: Chosen) -> None:
    trunk.put({f"c{n}": values for n, values in enumerate(_cluster(8))} | {"far": FAR})


def test_the_far_vector_is_recommended_and_the_picks_name_their_assets(trunk: Chosen) -> None:
    _trunk_with_a_far_one(trunk)

    report = trunk.chosen(2)

    assert report.status is SubsetStatus.JUDGED and report.kind is EmbeddingSubjectKind.ASSET
    assert trunk.ids["far"] in {p.asset_id for p in report.picks}
    assert all(p.annotation_id is None and p.occurrence_id is None for p in report.picks)
    assert (report.current, report.compared, report.stale, report.missing) == (9, 9, 0, 0)
    assert report.parameters == SubsetParameters(budget=2)
    assert (report.version, report.evidence_version) == (1, 1)


def test_members_without_a_vector_are_counted_as_missing(trunk: Chosen) -> None:
    _trunk_with_a_far_one(trunk)
    trunk.add("bare", None)

    assert trunk.chosen(2).missing == 1


def test_an_empty_dataset_selects_nothing(trunk: Chosen) -> None:
    report = trunk.chosen(2)

    assert report.status is SubsetStatus.NOT_ENOUGH_VECTORS
    assert (report.current, report.selected, report.picks) == (0, 0, ())


def test_a_budget_above_the_vectors_is_refused_with_the_numbers(trunk: Chosen) -> None:
    _trunk_with_a_far_one(trunk)

    with pytest.raises(InvalidSubsetParameters, match=r"budget=20 is more than the 9"):
        trunk.chosen(20)


def test_class_constraints_on_whole_image_vectors_are_refused_before_any_read(
    trunk: Chosen, monkeypatch: pytest.MonkeyPatch
) -> None:
    _trunk_with_a_far_one(trunk)

    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(EmbeddingService, "read", refuse)

    with pytest.raises(InvalidSubsetParameters, match="kind region"):
        trunk.chosen(3, min_per_class=1)


def test_more_vectors_than_the_bound_are_refused_before_any_read(
    trunk: Chosen, monkeypatch: pytest.MonkeyPatch
) -> None:
    trunk.put({f"v{n}": values for n, values in enumerate(_cluster(9))})
    monkeypatch.setattr(embedding_subsets, "OUTLIER_MAX_VECTORS", 8)

    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(EmbeddingService, "read", refuse)

    report = trunk.chosen(2)

    assert report.status is SubsetStatus.TOO_MANY_VECTORS
    assert report.reason == (
        "9 current vectors exceed the 8 one call chooses among, so none was read and nothing is "
        "selected"
    )
    assert (report.current, report.compared, report.picks) == (9, 0, ())


def test_the_preview_reads_only(trunk: Chosen) -> None:
    _trunk_with_a_far_one(trunk)
    root = trunk.workspace.root
    before = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

    trunk.chosen(3)
    trunk.chosen(4, method=SubsetMethod.FACILITY, seed=7)

    after = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}
    assert after.keys() == before.keys()
    assert all(after[p] == before[p] for p in before if p.suffix not in {".db-wal", ".db-shm"})


def test_stale_vectors_are_counted_and_never_chosen(trunk: Chosen) -> None:
    _trunk_with_a_far_one(trunk)
    other = MODEL.model_copy(update={"revision": "b" * 40})

    report = QualityService(trunk.workspace).preview_embedding_subset(
        trunk.dataset_id, other, SubsetParameters(budget=2)
    )

    assert (report.current, report.stale, report.selected) == (0, 9, 0)


def test_regions_are_chosen_by_class_with_one_pick_each_at_least(promoted: Promoted) -> None:
    promoted.embed_all()
    with promoted.workspace.unit_of_work() as uow:
        uow.annotations.update(promoted.loose.model_copy(update={"label_class": "other"}))

    report = promoted.quality.preview_embedding_subset(
        promoted.dataset_id, MODEL, SubsetParameters(budget=2), kind=REGION
    )

    assert report.kind is REGION and report.parameters.min_per_class == 1
    assert {p.label_class for p in report.picks} == {"sign", "other"}
    assert {p.annotation_id for p in report.picks} <= {
        *(box.id for box in promoted.boxes),
        promoted.loose.id,
    }
    assert all(p.annotation_id is not None for p in report.picks)
    assert {row.label: (row.members, row.selected) for row in report.classes} == {
        "sign": (2, 1),
        "other": (1, 1),
    }
    assert (report.current, report.compared, report.missing) == (3, 3, 0)


def test_a_region_without_a_vector_is_missing_and_a_short_class_is_reported(
    promoted: Promoted,
) -> None:
    from visionset.kernel.domain import EmbeddingSubject

    promoted.embed([EmbeddingSubject.of_region(box.id) for box in promoted.boxes])

    report = promoted.quality.preview_embedding_subset(
        promoted.dataset_id, MODEL, SubsetParameters(budget=2, min_per_class=3), kind=REGION
    )

    assert (report.current, report.missing) == (2, 1)
    (row,) = report.classes
    assert (row.label, row.members, row.selected, row.short) == ("sign", 2, 2, True)
