"""Embedding uniqueness and representativeness: two read-only signals over stored vectors."""

from __future__ import annotations

import random
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError
from tests.kernel.test_embedding import MODEL
from tests.kernel.test_embedding_evidence import Promoted
from tests.kernel.test_embedding_outliers import FAR, Vectors, _cluster

from visionset.kernel import InvalidRepresentativenessParameters
from visionset.kernel.domain import (
    EVIDENCE_CAP,
    EmbeddingRepresentativenessReport,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    QualitySeverity,
    RegionExtraction,
    RepresentativenessGrouping,
    RepresentativenessParameters,
    RepresentativenessStatus,
    embedding_representativeness,
)
from visionset.kernel.domain.embedding_outliers import OutlierSubject, cosine_distances, unit_of
from visionset.kernel.domain.embedding_representativeness import (
    GroupedSubject,
    _dot,
    _moved,
    assess_representativeness,
    spherical_kmeans,
    uniqueness_scores,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.services import EmbeddingService, QualityService

BLOB_A = [1.0, 0.0, 0.0]
BLOB_B = [0.0, 1.0, 0.0]


def _blob(centre: list[float], count: int, seed: int) -> list[list[float]]:
    rng = random.Random(seed)
    return [[value + rng.gauss(0, 0.02) for value in centre] for _ in range(count)]


class Scored(Vectors):
    def scored(
        self, parameters: RepresentativenessParameters | None = None
    ) -> EmbeddingRepresentativenessReport:
        return QualityService(self.workspace).assess_embedding_representativeness(
            self.dataset_id, MODEL, parameters
        )


@pytest.fixture
def trunk(tmp_path: Path) -> Iterator[Scored]:
    made = Scored(tmp_path)
    yield made
    made.workspace.close()


@pytest.fixture()
def promoted(tmp_path: Path) -> Iterator[Promoted]:
    made = Promoted(tmp_path)
    yield made
    made.close()


def _two_blobs_and_one_far(trunk: Scored) -> None:
    trunk.put(
        {f"a{n}": values for n, values in enumerate(_blob(BLOB_A, 12, 1))}
        | {f"b{n}": values for n, values in enumerate(_blob(BLOB_B, 6, 2))}
        | {"far": [0.0, 0.0, 1.0]}
    )


def test_the_rarest_vector_is_listed_first_and_every_score_is_info(trunk: Scored) -> None:
    _two_blobs_and_one_far(trunk)

    report = trunk.scored()

    (group,) = report.groups
    assert report.status is RepresentativenessStatus.JUDGED and report.reason is None
    assert (report.current, report.compared, report.stale, report.missing) == (19, 19, 0, 0)
    assert group.label is None and group.compared == 19 and group.missing == 0
    top = group.most_unique[0]
    assert top.asset_id == trunk.ids["far"]
    assert top.severity is QualitySeverity.INFO
    assert top.uniqueness > 0.9 and "not a defect" in top.reason
    assert "not a defect" in group.least_represented[0].reason
    assert all(0.0 <= row.representativeness <= 1.0 for row in group.most_unique)


def test_the_least_represented_vector_is_the_one_farthest_from_its_medoid(trunk: Scored) -> None:
    _two_blobs_and_one_far(trunk)
    trunk.put({"opposite": [-1.0, 0.0, 0.0]})

    (group,) = trunk.scored(RepresentativenessParameters(clusters=1)).groups

    assert group.least_represented[0].asset_id == trunk.ids["opposite"]
    assert group.least_represented[0].representativeness < 0.05
    assert group.least_represented[0].cluster == 0


def test_a_vector_that_seeds_its_own_cluster_is_its_own_medoid_and_fully_representative(
    trunk: Scored,
) -> None:
    _two_blobs_and_one_far(trunk)

    (group,) = trunk.scored(RepresentativenessParameters(clusters=3)).groups

    far = next(row for row in group.most_unique if row.asset_id == trunk.ids["far"])
    assert far.representativeness == 1.0 and far.uniqueness > 0.9


def test_clusters_report_size_share_medoid_and_mean_distance_and_never_flag_a_minority(
    trunk: Scored,
) -> None:
    _two_blobs_and_one_far(trunk)

    (group,) = trunk.scored(RepresentativenessParameters(clusters=3)).groups

    assert sorted(one.size for one in group.clusters) == [1, 6, 12]
    assert sum(one.share for one in group.clusters) == pytest.approx(1.0, abs=1e-3)
    by_size = {one.size: one for one in group.clusters}
    assert by_size[12].medoid.key != by_size[6].medoid.key
    assert by_size[1].medoid.asset_id == trunk.ids["far"]
    assert by_size[1].mean_distance == 0
    assert by_size[1].medoid.representativeness == 1.0
    assert by_size[12].medoid.cluster == by_size[12].id
    assert 0 < by_size[12].mean_distance < 0.01
    assert all(one.medoid.severity is QualitySeverity.INFO for one in group.clusters)
    assert group.coverage == 1.0


def test_coverage_is_the_share_within_the_radius_of_some_medoid(trunk: Scored) -> None:
    _two_blobs_and_one_far(trunk)

    one_cluster = trunk.scored(RepresentativenessParameters(clusters=1)).groups[0]
    tiny = trunk.scored(RepresentativenessParameters(clusters=3, coverage_radius=0)).groups[0]

    assert one_cluster.coverage == pytest.approx(12 / 19, abs=0.05)
    assert tiny.coverage is not None and tiny.coverage < 0.2


def test_the_default_cluster_count_is_the_group_size_over_the_minimum_capped_at_eight(
    trunk: Scored,
) -> None:
    trunk.put({f"v{n:02}": values for n, values in enumerate(_blob(BLOB_A, 14, 3))})

    (small,) = trunk.scored().groups
    (many,) = trunk.scored(RepresentativenessParameters(min_group_size=2)).groups

    assert len(small.clusters) <= 14 // 5
    assert 2 <= len(many.clusters) <= 8


def test_an_explicit_cluster_count_is_capped_at_the_group_size(trunk: Scored) -> None:
    trunk.put({f"v{n}": [1.0, float(n), 0.0] for n in range(6)})

    (group,) = trunk.scored(RepresentativenessParameters(clusters=50)).groups

    assert len(group.clusters) == 6 and {one.size for one in group.clusters} == {1}


def test_exact_duplicates_score_zero_and_the_odd_one_out_does_not(trunk: Scored) -> None:
    trunk.put({f"d{n}": [1.0, 2.0, 3.0] for n in range(4)} | {"odd": FAR})

    (group,) = trunk.scored(RepresentativenessParameters(k=3, min_group_size=2)).groups

    rows = {row.asset_id: row for row in group.most_unique}
    assert group.most_unique[0].asset_id == trunk.ids["odd"]
    assert rows[trunk.ids["odd"]].uniqueness > 0
    assert [rows[trunk.ids[f"d{n}"]].uniqueness for n in range(4)] == [0.0] * 4


def test_a_vector_with_k_identical_twins_has_uniqueness_zero() -> None:
    distance = cosine_distances([unit_of([1.0, 0.0])] * 4 + [unit_of([0.0, 1.0])])

    scores = uniqueness_scores(distance, 3)

    assert scores[:4] == [0.0, 0.0, 0.0, 0.0] and scores[4] == 1.0


@pytest.mark.parametrize(
    "given",
    [
        {"k": 0},
        {"k": 51},
        {"clusters": 0},
        {"clusters": 51},
        {"min_group_size": 1},
        {"min_group_size": 501},
        {"coverage_radius": -0.1},
        {"coverage_radius": 2.5},
        {"coverage_radius": float("nan")},
        {"seed": -1},
        {"seed": 2**31},
    ],
)
def test_invalid_parameters_are_refused_with_a_coded_error(given: dict[str, float]) -> None:
    with pytest.raises(InvalidRepresentativenessParameters) as refused:
        RepresentativenessParameters(**given)  # type: ignore[arg-type]

    assert ERROR_CODES[type(refused.value)] == "INVALID_REPRESENTATIVENESS_PARAMETERS"
    assert next(iter(given)) in str(refused.value)


def test_an_unknown_grouping_is_a_validation_error() -> None:
    with pytest.raises(ValidationError):
        RepresentativenessParameters.overriding(group_by="split")


def test_the_defaults_are_the_documented_ones() -> None:
    given = RepresentativenessParameters()

    assert (given.k, given.clusters, given.min_group_size) == (5, None, 5)
    assert (given.coverage_radius, given.seed) == (0.3, 0)
    assert given.group_by is RepresentativenessGrouping.NONE


def test_a_group_below_its_minimum_is_not_scored_and_says_so(trunk: Scored) -> None:
    trunk.put({f"v{n}": values for n, values in enumerate(_cluster(4))})

    report = trunk.scored()

    assert report.status is RepresentativenessStatus.NOT_ENOUGH_VECTORS
    assert report.reason == "no group has the 6 comparable vectors needed: nothing is scored"
    assert (report.current, report.compared) == (4, 0)
    (group,) = report.groups
    assert group.status is RepresentativenessStatus.NOT_ENOUGH_VECTORS
    assert group.reason is not None and "at least 6 are needed" in group.reason
    assert group.clusters == () and group.coverage is None and group.most_unique == ()


def test_an_empty_dataset_has_no_group_and_is_not_scored(trunk: Scored) -> None:
    report = trunk.scored()

    assert report.status is RepresentativenessStatus.NOT_ENOUGH_VECTORS
    assert (report.current, report.missing, report.groups_total, report.groups) == (0, 0, 0, ())


def test_the_minimum_is_the_larger_of_min_group_size_and_k_plus_one(trunk: Scored) -> None:
    trunk.put({f"v{n}": values for n, values in enumerate(_cluster(8))})

    by_size = trunk.scored(RepresentativenessParameters(k=2, min_group_size=9))
    by_k = trunk.scored(RepresentativenessParameters(k=8, min_group_size=2))
    enough = trunk.scored(RepresentativenessParameters(k=7, min_group_size=8))

    assert by_size.status is by_k.status is RepresentativenessStatus.NOT_ENOUGH_VECTORS
    assert enough.status is RepresentativenessStatus.JUDGED


def test_stale_vectors_are_counted_and_never_scored(trunk: Scored) -> None:
    other = MODEL.model_copy(update={"revision": "c" * 40})
    trunk.put({f"v{n}": values for n, values in enumerate(_cluster(8))}, other)
    trunk.put({f"w{n}": values for n, values in enumerate(_cluster(8, seed=5))})

    report = trunk.scored()

    assert (report.current, report.stale, report.compared) == (8, 8, 8)


def test_zero_vectors_are_unusable_and_not_scored(trunk: Scored) -> None:
    trunk.put({f"v{n}": values for n, values in enumerate(_cluster(8))} | {"zero": [0.0] * 3})

    report = trunk.scored()

    assert (report.current, report.unusable, report.compared) == (9, 1, 8)


def test_members_without_a_current_vector_are_counted_as_missing(trunk: Scored) -> None:
    trunk.put({f"v{n}": values for n, values in enumerate(_cluster(8))})
    trunk.add("lonely", None)
    trunk.add("lonelier", None)

    report = trunk.scored()

    assert report.missing == 2 and report.groups[0].missing == 2
    assert (report.current, report.compared) == (8, 8)


def test_missing_is_reported_even_when_nothing_is_scored(trunk: Scored) -> None:
    trunk.add("lonely", None)

    report = trunk.scored()

    assert report.status is RepresentativenessStatus.NOT_ENOUGH_VECTORS
    assert report.missing == 1 and report.groups[0].missing == 1


def test_more_vectors_than_the_bound_are_refused_before_any_read(
    trunk: Scored, monkeypatch: pytest.MonkeyPatch
) -> None:
    trunk.put({f"v{n}": values for n, values in enumerate(_cluster(9))})
    trunk.add("lonely", None)
    monkeypatch.setattr(embedding_representativeness, "OUTLIER_MAX_VECTORS", 8)

    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(EmbeddingService, "read", refuse)

    report = trunk.scored()

    assert report.status is RepresentativenessStatus.TOO_MANY_VECTORS
    assert report.reason == (
        "9 current vectors exceed the 8 one call scores, so none was read and nothing is scored"
    )
    assert (report.current, report.compared, report.missing, report.groups) == (9, 0, 1, ())


def test_the_real_bound_scores_500_vectors_and_refuses_501_unread(
    trunk: Scored, monkeypatch: pytest.MonkeyPatch
) -> None:
    rng = random.Random(4)
    trunk.put({f"v{n:03}": [rng.uniform(-1, 1) for _ in range(3)] for n in range(500)})

    at = trunk.scored()
    trunk.put({"one-more": FAR})

    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(EmbeddingService, "read", refuse)
    over = trunk.scored()

    assert (at.status, at.current, at.compared) == (RepresentativenessStatus.JUDGED, 500, 500)
    assert len(at.groups[0].clusters) == 8
    assert over.status is RepresentativenessStatus.TOO_MANY_VECTORS and over.current == 501


def test_the_report_is_deterministic_for_a_seed_and_names_what_it_compared(
    trunk: Scored,
) -> None:
    _two_blobs_and_one_far(trunk)
    first, second = trunk.scored(), trunk.scored()
    assert first.model_dump_json() == second.model_dump_json()

    trunk.put({"late": FAR})
    assert trunk.scored().digest != first.digest


def test_the_report_reads_only(trunk: Scored) -> None:
    _two_blobs_and_one_far(trunk)
    root = trunk.workspace.root
    before = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

    trunk.scored()
    trunk.scored(RepresentativenessParameters(seed=7, clusters=4))

    after = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}
    assert after.keys() == before.keys()
    assert all(after[p] == before[p] for p in before if p.suffix not in {".db-wal", ".db-shm"})


def _grouped(vectors: list[list[float]], group: str | None = None) -> list[GroupedSubject]:
    return [
        GroupedSubject(OutlierSubject(UUID(int=n + 1), None, None, f"k{n:03}", values), group)
        for n, values in enumerate(vectors)
    ]


def _assess(
    subjects: list[GroupedSubject],
    parameters: RepresentativenessParameters,
    missing: dict[str | None, int] | None = None,
) -> EmbeddingRepresentativenessReport:
    return assess_representativeness(
        subject_id="d",
        model=MODEL,
        kind=EmbeddingSubjectKind.ASSET,
        extraction=RegionExtraction(),
        parameters=parameters,
        current=subjects,
        missing=missing or {},
        stale=0,
    )


def test_the_answer_does_not_depend_on_the_input_order() -> None:
    subjects = _grouped(_blob(BLOB_A, 10, 1) + _blob(BLOB_B, 10, 2))
    shuffled = list(subjects)
    random.Random(9).shuffle(shuffled)
    given = RepresentativenessParameters(clusters=2, seed=3)

    assert _assess(subjects, given) == _assess(shuffled, given)


def test_a_seed_picks_the_partition_and_the_same_seed_picks_it_again() -> None:
    vectors = _blob(BLOB_A, 15, 1) + _blob(BLOB_B, 15, 2) + _blob([0, 0, 1.0], 15, 3)
    units = [unit_of(one) for one in vectors]
    distance = cosine_distances(units)

    first = spherical_kmeans(units, distance, 3, seed=1)

    assert spherical_kmeans(units, distance, 3, seed=1) == first
    assert sorted(len(one) for one in first) == [15, 15, 15]
    assert [one[0] for one in first] == sorted(one[0] for one in first)


def test_identical_vectors_make_one_cluster_whatever_count_was_asked() -> None:
    units = [unit_of([1.0, 1.0])] * 6
    distance = cosine_distances(units)

    clusters = spherical_kmeans(units, distance, 3, seed=0)

    assert clusters == [[0, 1, 2, 3, 4, 5]]


def test_an_empty_cluster_is_reseeded_from_the_vector_farthest_from_its_own_centre() -> None:
    units = [unit_of(one) for one in ([1.0, 0.0], [0.8, 0.6], [0.0, 1.0], [0.28, 0.96])]
    centres = [unit_of(one) for one in ([1.0, 0.0], [0.0, 1.0], [-1.0, 0.0])]
    assigned = [0, 0, 1, 1]
    dots = [[_dot(one, centre) for centre in centres] for one in units]

    moved = _moved(units, dots, assigned, centres)

    assert moved[2] == units[1]
    assert moved[0] == pytest.approx(unit_of([1.8, 0.6]))
    assert moved[1] == pytest.approx(unit_of([0.28, 1.96]))


def test_two_empty_clusters_do_not_take_the_same_vector() -> None:
    units = [unit_of(one) for one in ([1.0, 0.0], [0.8, 0.6], [0.6, 0.8])]
    centres = [unit_of(one) for one in ([1.0, 0.0], [-1.0, 0.0], [0.0, -1.0])]
    dots = [[_dot(one, centre) for centre in centres] for one in units]

    moved = _moved(units, dots, [0, 0, 0], centres)

    assert moved[1] == units[2]
    assert moved[2] == units[1]


def test_a_cluster_whose_members_sum_to_zero_keeps_its_old_centre() -> None:
    units = [unit_of([1.0, 0.0]), unit_of([-1.0, 0.0])]
    centres = [unit_of([0.0, 1.0])]
    dots = [[_dot(one, centre) for centre in centres] for one in units]

    assert _moved(units, dots, [0, 0], centres) == centres


def test_lists_are_capped_and_the_counts_stay_exact() -> None:
    report = _assess(_grouped(_blob(BLOB_A, 30, 1)), RepresentativenessParameters(clusters=2))

    (group,) = report.groups
    assert group.compared == 30 and group.truncated and report.truncated
    assert len(group.most_unique) == len(group.least_represented) == EVIDENCE_CAP
    uniques = [one.uniqueness for one in group.most_unique]
    assert uniques == sorted(uniques, reverse=True)
    represent = [one.representativeness for one in group.least_represented]
    assert represent == sorted(represent)
    assert sum(one.size for one in group.clusters) == 30


def test_groups_are_judged_separately_largest_first_and_capped() -> None:
    subjects = [
        GroupedSubject(
            OutlierSubject(UUID(int=n * 100 + m + 1), None, None, f"k{n:02}{m}", values), f"g{n:02}"
        )
        for n in range(25)
        for m, values in enumerate(_blob(BLOB_A, 5 + (n == 3) * 2, n))
    ]

    report = _assess(subjects, RepresentativenessParameters(min_group_size=2, k=1))

    assert report.groups_total == 25 and len(report.groups) == EVIDENCE_CAP
    assert report.truncated and report.groups[0].label == "g03"
    assert report.compared == 5 * 25 + 2


def test_a_group_too_small_is_reported_beside_the_ones_judged() -> None:
    subjects = _grouped(_blob(BLOB_A, 8, 1), "big") + _grouped(_blob(BLOB_B, 2, 2), "small")
    subjects = [
        GroupedSubject(
            OutlierSubject(UUID(int=n + 1), None, None, f"k{n:03}", one.subject.values), one.group
        )
        for n, one in enumerate(subjects)
    ]

    report = _assess(subjects, RepresentativenessParameters(), {"small": 3, "gone": 1})

    labels = {one.label: one for one in report.groups}
    assert report.status is RepresentativenessStatus.JUDGED and report.reason is None
    assert labels["big"].status is RepresentativenessStatus.JUDGED
    assert labels["small"].status is RepresentativenessStatus.NOT_ENOUGH_VECTORS
    assert (labels["small"].missing, labels["gone"].missing, labels["gone"].compared) == (3, 1, 0)
    assert report.compared == 8 and report.missing == 4 and report.current == 10


def test_grouping_by_class_needs_region_vectors(trunk: Scored) -> None:
    trunk.put({f"v{n}": values for n, values in enumerate(_cluster(8))})

    with pytest.raises(InvalidRepresentativenessParameters, match="kind region"):
        trunk.scored(RepresentativenessParameters(group_by=RepresentativenessGrouping.LABEL_CLASS))


def test_region_vectors_are_scored_among_themselves_and_by_class(promoted: Promoted) -> None:
    promoted.embed_all()
    with promoted.workspace.unit_of_work() as uow:
        uow.annotations.update(promoted.loose.model_copy(update={"label_class": "other"}))
    plain = RepresentativenessParameters(k=1, min_group_size=2)
    by_class = RepresentativenessParameters(
        k=1, min_group_size=2, group_by=RepresentativenessGrouping.LABEL_CLASS
    )

    whole = promoted.quality.assess_embedding_representativeness(
        promoted.dataset_id, MODEL, plain, kind=EmbeddingSubjectKind.REGION
    )
    grouped = promoted.quality.assess_embedding_representativeness(
        promoted.dataset_id, MODEL, by_class, kind=EmbeddingSubjectKind.REGION
    )

    assert whole.kind is EmbeddingSubjectKind.REGION
    assert [one.label for one in whole.groups] == [None]
    assert (whole.current, whole.compared, whole.missing) == (3, 3, 0)
    assert {one.label: one.status for one in grouped.groups} == {
        "sign": RepresentativenessStatus.JUDGED,
        "other": RepresentativenessStatus.NOT_ENOUGH_VECTORS,
    }
    sign = next(one for one in grouped.groups if one.label == "sign")
    assert sign.compared == 2
    assert (
        grouped.compared == 2
        and grouped.parameters.group_by is RepresentativenessGrouping.LABEL_CLASS
    )
    assert {row.annotation_id for row in sign.most_unique} == {
        promoted.boxes[0].id,
        promoted.boxes[1].id,
    }
    assert all(row.asset_id == promoted.first.id for row in sign.most_unique)


def test_a_region_without_a_vector_is_missing_in_its_class(promoted: Promoted) -> None:
    promoted.embed([EmbeddingSubject.of_region(box.id) for box in promoted.boxes])
    by_class = RepresentativenessParameters(
        k=1, min_group_size=2, group_by=RepresentativenessGrouping.LABEL_CLASS
    )

    report = promoted.quality.assess_embedding_representativeness(
        promoted.dataset_id, MODEL, by_class, kind=EmbeddingSubjectKind.REGION
    )

    assert (report.current, report.missing) == (2, 1)
    assert report.groups[0].label == "sign" and report.groups[0].missing == 1
