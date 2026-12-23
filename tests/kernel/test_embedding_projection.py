"""A reproducible two-dimensional projection of stored vectors: seeded, bounded, read-only."""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.kernel.test_embedding import MODEL
from tests.kernel.test_embedding_evidence import Promoted
from tests.kernel.test_embedding_outliers import Vectors, _cluster

from visionset.kernel import InvalidProjectionParameters
from visionset.kernel.domain import (
    EmbeddingProjectionReport,
    EmbeddingSubjectKind,
    ProjectionParameters,
    ProjectionStatus,
    RegionExtraction,
)
from visionset.kernel.domain.embedding_outliers import OutlierSubject, cosine_distances, unit_of
from visionset.kernel.domain.embedding_projection import (
    assess_projection,
    sample_names,
    trustworthiness,
)
from visionset.kernel.domain.embedding_representativeness import GroupedSubject
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.services import EmbeddingService, QualityService

REGION = EmbeddingSubjectKind.REGION
ASSET = EmbeddingSubjectKind.ASSET
K3 = ProjectionParameters(k=3)


def _subject(n: int, values: list[float], group: str | None = None) -> GroupedSubject:
    return GroupedSubject(OutlierSubject(UUID(int=n + 1), None, None, f"k{n:03}", values), group)


def _blobs(count: int = 40, dimension: int = 6, seed: int = 0) -> list[GroupedSubject]:
    rng = random.Random(seed)
    centres = [[rng.gauss(0, 1) for _ in range(dimension)] for _ in range(3)]
    return [
        _subject(at, [one + rng.gauss(0, 0.05) for one in centres[at % 3]]) for at in range(count)
    ]


def _project(
    subjects: list[GroupedSubject],
    parameters: ProjectionParameters = K3,
    kind: EmbeddingSubjectKind = ASSET,
) -> EmbeddingProjectionReport:
    return assess_projection(
        subject_id="d",
        model=MODEL,
        kind=kind,
        extraction=RegionExtraction(),
        parameters=parameters,
        sampled=subjects,
        population=len(subjects),
        population_classes=Counter(one.group for one in subjects if one.group),
        missing=0,
        stale=0,
    )


def _plane(report: EmbeddingProjectionReport) -> dict[UUID, tuple[float, float]]:
    return {one.asset_id: (one.x, one.y) for one in report.points}


def test_the_defaults_are_the_documented_ones() -> None:
    assert ProjectionParameters().model_dump(mode="json") == {
        "method": "pca",
        "limit": 500,
        "k": 5,
        "seed": 0,
        "min_per_class": None,
    }
    assert ProjectionParameters().for_kind(REGION).min_per_class == 1
    assert ProjectionParameters.overriding(limit=None, seed=4) == ProjectionParameters(seed=4)


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({"limit": 2}, "limit must be between 3 and 500, not 2"),
        ({"limit": 501}, "limit must be between 3 and 500, not 501"),
        ({"k": 0}, "k must be between 1 and 50, not 0"),
        ({"k": 51}, "k must be between 1 and 50, not 51"),
        ({"seed": -1}, "seed must be between 0 and 2147483647, not -1"),
        ({"min_per_class": -1}, "min_per_class must be between 0 and 500, not -1"),
        ({"limit": 10, "k": 5}, "k=5 needs limit of at least 11, not 10"),
    ],
)
def test_parameters_out_of_range_are_refused_naming_the_numbers(
    given: dict[str, int], message: str
) -> None:
    with pytest.raises(InvalidProjectionParameters, match=message):
        ProjectionParameters(**given)


def test_a_class_minimum_needs_region_vectors() -> None:
    with pytest.raises(InvalidProjectionParameters, match="kind region"):
        ProjectionParameters(min_per_class=1).for_kind(ASSET)


def test_the_error_is_a_coded_422_family_error() -> None:
    assert ERROR_CODES[InvalidProjectionParameters] == "INVALID_PROJECTION_PARAMETERS"


@pytest.mark.parametrize("method", ["umap", ["pca"], 1])
def test_a_method_not_offered_is_refused_by_name(method: object) -> None:
    with pytest.raises(InvalidProjectionParameters, match="is not offered"):
        ProjectionParameters.model_validate({"method": method})


def test_the_same_input_and_seed_give_the_same_coordinates_in_any_input_order() -> None:
    subjects = _blobs()
    first = _project(subjects)
    again = _project(subjects)
    shuffled = _project(random.Random(1).sample(subjects, len(subjects)))

    assert first == again
    assert _plane(shuffled) == _plane(first)
    assert first.digest == shuffled.digest


def test_the_projection_does_not_depend_on_the_seed_when_nothing_is_sampled() -> None:
    subjects = _blobs()
    base = _plane(_project(subjects, ProjectionParameters(k=3, seed=0)))

    for seed in (1, 7, 12345):
        other = _plane(_project(subjects, ProjectionParameters(k=3, seed=seed)))
        assert all(math.dist(base[one], other[one]) < 1e-4 for one in base), (
            f"seed {seed} moved a point"
        )


def test_a_component_sign_is_fixed_so_its_largest_entry_is_positive() -> None:
    for seed in range(5):
        report = _project(_blobs(seed=seed))
        for axis in (0, 1):
            values = [(one.x, one.y)[axis] for one in report.points]
            assert values[max(range(len(values)), key=lambda at: abs(values[at]))] > 0


def test_vectors_on_a_plane_are_projected_exactly() -> None:
    rng = random.Random(5)
    subjects = [
        _subject(at, [math.cos(angle), math.sin(angle), 0.5, 0.5])
        for at, angle in enumerate(rng.uniform(0, 2 * math.pi) for _ in range(30))
    ]

    report = _project(subjects, ProjectionParameters(k=3))

    assert report.quality is not None
    assert sum(report.quality.explained_variance_ratio) == pytest.approx(1.0, abs=1e-3)
    assert report.quality.trustworthiness == 1.0
    assert report.quality.converged


def test_trustworthiness_is_one_for_a_faithful_layout_and_lower_for_a_scrambled_one() -> None:
    rng = random.Random(3)
    points = [(rng.random(), rng.random()) for _ in range(30)]
    units = [unit_of([x, y, 1.0]) for x, y in points]
    distance = cosine_distances(units)
    scrambled = random.Random(4).sample(points, len(points))

    assert trustworthiness(distance, points, 3) > 0.9
    assert trustworthiness(distance, scrambled, 3) < 0.7


def test_the_report_says_the_plane_is_not_a_similarity_and_that_it_changed_nothing() -> None:
    report = _project(_blobs())

    assert report.read_only
    assert "not similarity" in report.note and "changed" in report.note
    assert report.runtime.algorithm == "pca-gram-power-iteration/1"
    assert report.parameters == ProjectionParameters(k=3)
    assert (report.version, report.evidence_version) == (1, 1)


def test_every_point_names_its_subject_and_class() -> None:
    annotation, occurrence = UUID(int=900), UUID(int=901)
    rng = random.Random(0)
    subjects = [
        GroupedSubject(
            OutlierSubject(
                UUID(int=at + 1),
                annotation,
                occurrence,
                f"k{at}",
                [rng.gauss(0, 1) for _ in range(4)],
            ),
            "sign" if at % 2 else "car",
        )
        for at in range(12)
    ]

    report = _project(subjects, ProjectionParameters(k=3), REGION)

    assert {(p.annotation_id, p.occurrence_id) for p in report.points} == {(annotation, occurrence)}
    assert {p.label_class for p in report.points} == {"sign", "car"}
    assert {row.label: (row.members, row.projected) for row in report.classes} == {
        "car": (6, 6),
        "sign": (6, 6),
    }


def test_too_few_vectors_is_a_status_with_the_numbers_not_a_projection() -> None:
    report = _project(_blobs(count=6))

    assert report.status is ProjectionStatus.NOT_ENOUGH_VECTORS
    assert (
        report.reason
        == "6 comparable vector(s) is fewer than the 7 that k=3 needs to score a projection"
    )
    assert (report.points, report.quality) == ((), None)
    assert report.compared == 6


def test_vectors_pointing_the_same_way_have_nothing_to_project() -> None:
    report = _project([_subject(at, [1.0 + at, 2.0 + 2 * at, 3.0 + 3 * at]) for at in range(12)])

    assert report.status is ProjectionStatus.NOT_ENOUGH_VECTORS
    assert report.reason is not None and "same way" in report.reason


def test_zero_and_mismatched_vectors_are_unusable_and_not_projected() -> None:
    subjects = [*_blobs(count=12), _subject(50, [0.0] * 6), _subject(51, [1.0, 2.0])]

    report = _project(subjects)

    assert (report.sampled, report.unusable, report.compared) == (14, 2, 12)
    assert len(report.points) == 12


def test_the_digest_changes_with_the_inputs_and_not_with_their_order() -> None:
    subjects = _blobs()
    changed = [*subjects[:-1], _subject(99, subjects[-1].subject.values)]

    assert _project(changed).digest != _project(subjects).digest
    assert _project(subjects[::-1]).digest == _project(subjects).digest


def _entries(sizes: dict[str, int]) -> list[tuple[str, str | None]]:
    return [(f"{label}-{at:03}", label) for label, size in sizes.items() for at in range(size)]


def test_everything_is_projected_when_there_are_at_most_limit_vectors() -> None:
    entries = _entries({"a": 20})

    assert sample_names(entries, ProjectionParameters(limit=20, k=1)).names == {
        n for n, _ in entries
    }


def test_a_sample_is_limit_sized_seeded_and_independent_of_input_order() -> None:
    entries = _entries({"a": 200})
    parameters = ProjectionParameters(limit=50, seed=3)

    chosen = sample_names(entries, parameters).names

    assert len(chosen) == 50 and chosen <= {n for n, _ in entries}
    assert sample_names(list(reversed(entries)), parameters).names == chosen
    assert sample_names(entries, ProjectionParameters(limit=50, seed=4)).names != chosen


def test_a_rare_class_survives_sampling_whatever_the_seed_and_only_because_of_the_minimum() -> None:
    entries = _entries({"road": 300, "sign": 2})
    kept = {"with": 0, "without": 0}
    for seed in range(20):
        for name, minimum in (("with", 1), ("without", 0)):
            chosen = sample_names(
                entries, ProjectionParameters(limit=20, seed=seed, min_per_class=minimum)
            ).names
            kept[name] += any(one.startswith("sign") for one in chosen)

    assert kept["with"] == 20
    assert kept["without"] < 20


def test_class_minimums_above_the_limit_are_refused_with_the_numbers() -> None:
    entries = _entries({f"c{n}": 10 for n in range(8)})

    with pytest.raises(InvalidProjectionParameters, match=r"needs 24 vectors, more than limit=20"):
        sample_names(entries, ProjectionParameters(limit=20, k=1, min_per_class=3))


class Projected(Vectors):
    def projected(self, **given: object) -> EmbeddingProjectionReport:
        return QualityService(self.workspace).project_embeddings(
            self.dataset_id,
            MODEL,
            ProjectionParameters(**given),  # type: ignore[arg-type]
        )


@pytest.fixture
def trunk(tmp_path: Path) -> Iterator[Projected]:
    made = Projected(tmp_path)
    yield made
    made.workspace.close()


@pytest.fixture()
def promoted(tmp_path: Path) -> Iterator[Promoted]:
    made = Promoted(tmp_path)
    yield made
    made.close()


def test_stored_vectors_are_projected_and_each_point_names_its_asset(trunk: Projected) -> None:
    trunk.put({f"c{n}": values for n, values in enumerate(_cluster(9))})

    report = trunk.projected(k=2, limit=9)

    assert report.status is ProjectionStatus.PROJECTED and report.kind is ASSET
    assert {p.asset_id for p in report.points} == set(trunk.ids.values())
    assert (report.current, report.sampled, report.compared, report.stale, report.missing) == (
        9,
        9,
        9,
        0,
        0,
    )
    assert report.quality is not None and 0 < report.quality.trustworthiness <= 1


def test_members_without_a_vector_are_missing_and_stale_ones_are_never_projected(
    trunk: Projected,
) -> None:
    trunk.put({f"c{n}": values for n, values in enumerate(_cluster(9))})
    trunk.add("bare", None)
    other = MODEL.model_copy(update={"revision": "b" * 40})

    report = trunk.projected(k=2)
    stale = QualityService(trunk.workspace).project_embeddings(
        trunk.dataset_id, other, ProjectionParameters(k=2)
    )

    assert report.missing == 1
    assert (stale.current, stale.stale, stale.points) == (0, 9, ())


def test_only_the_sampled_vectors_are_read(
    trunk: Projected, monkeypatch: pytest.MonkeyPatch
) -> None:
    trunk.put({f"c{n}": values for n, values in enumerate(_cluster(12))})
    reads: list[str] = []
    original = EmbeddingService.read

    def counting(self: EmbeddingService, project_id: UUID, asset_id: UUID, key: str) -> object:
        reads.append(key)
        return original(self, project_id, asset_id, key)

    monkeypatch.setattr(EmbeddingService, "read", counting)

    report = trunk.projected(limit=5, k=2, seed=2)

    assert (report.current, report.sampled, len(report.points), len(reads)) == (12, 5, 5, 5)
    assert trunk.projected(limit=5, k=2, seed=2) == report


def test_a_class_minimum_on_whole_image_vectors_is_refused_before_any_read(
    trunk: Projected, monkeypatch: pytest.MonkeyPatch
) -> None:
    trunk.put({f"c{n}": values for n, values in enumerate(_cluster(9))})

    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(EmbeddingService, "read", refuse)

    with pytest.raises(InvalidProjectionParameters, match="kind region"):
        trunk.projected(min_per_class=1)


def test_the_projection_reads_only(trunk: Projected) -> None:
    trunk.put({f"c{n}": values for n, values in enumerate(_cluster(9))})
    root = trunk.workspace.root
    before = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

    trunk.projected(k=2)
    trunk.projected(limit=5, k=1, seed=9)

    after = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}
    assert after.keys() == before.keys()
    assert all(after[p] == before[p] for p in before if p.suffix not in {".db-wal", ".db-shm"})


def test_an_empty_dataset_projects_nothing(trunk: Projected) -> None:
    report = trunk.projected()

    assert report.status is ProjectionStatus.NOT_ENOUGH_VECTORS
    assert (report.current, report.points) == (0, ())


def _relabel_loose(promoted: Promoted, label: str) -> None:
    with promoted.workspace.unit_of_work() as uow:
        uow.annotations.update(promoted.loose.model_copy(update={"label_class": label}))


def test_region_points_map_back_to_their_annotations_occurrences_and_classes(
    promoted: Promoted,
) -> None:
    promoted.embed_all()
    _relabel_loose(promoted, "other")

    report = promoted.quality.project_embeddings(
        promoted.dataset_id, MODEL, ProjectionParameters(limit=3, k=1), kind=REGION
    )

    assert report.kind is REGION and report.parameters.min_per_class == 1
    assert report.status is ProjectionStatus.PROJECTED
    first, second = promoted.boxes
    assert {(p.annotation_id, p.occurrence_id, p.label_class) for p in report.points} == {
        (first.id, promoted.occurrences[0], "sign"),
        (second.id, promoted.occurrences[1], "sign"),
        (promoted.loose.id, None, "other"),
    }
    assert {p.occurrence_id for p in report.points} == {*promoted.occurrences, None}
    assert {row.label: (row.members, row.projected) for row in report.classes} == {
        "sign": (2, 2),
        "other": (1, 1),
    }
    assert report.guaranteed_classes == 2


def test_a_relabelled_region_makes_the_projection_stale(promoted: Promoted) -> None:
    promoted.embed_all()
    before = promoted.quality.project_embeddings(
        promoted.dataset_id, MODEL, ProjectionParameters(limit=3, k=1), kind=REGION
    )
    _relabel_loose(promoted, "other")

    after = promoted.quality.project_embeddings(
        promoted.dataset_id, MODEL, ProjectionParameters(limit=3, k=1), kind=REGION
    )

    assert before.points[0].key == after.points[0].key
    assert after.digest != before.digest


def test_a_region_digest_depends_on_the_class_and_an_asset_digest_on_nothing_else() -> None:
    subjects = _blobs(count=12)
    labelled = [GroupedSubject(one.subject, "a") for one in subjects]
    relabelled = [GroupedSubject(one.subject, "b") for one in subjects]
    parameters = ProjectionParameters(k=3)

    digests = {
        _project(labelled, parameters, REGION).digest,
        _project(relabelled, parameters, REGION).digest,
        _project(subjects, parameters).digest,
    }

    assert len(digests) == 3


def _crowd(promoted: Promoted, classes: dict[str, int]) -> None:
    """Extra confirmed boxes on the first asset, each with a vector, in the given classes."""
    from visionset.kernel.domain import Annotation, BboxGeometry
    from visionset.kernel.domain import EmbeddingSubject as Subject

    made = []
    with promoted.workspace.unit_of_work() as uow:
        for label, count in classes.items():
            for at in range(count):
                made.append(
                    uow.annotations.add(
                        Annotation(
                            asset_id=promoted.first.id,
                            label_class=label,
                            schema_version=1,
                            geometry=BboxGeometry(x=1.0 + at, y=1.0, width=2.0, height=2.0),
                            provenance="human",
                        )
                    )
                )
    promoted.embed([Subject.of_region(one.id) for one in made])


def test_a_region_sample_through_the_service_keeps_every_rare_class(promoted: Promoted) -> None:
    _crowd(promoted, {"sign": 14, "rare": 1, "scarce": 2})

    for seed in range(6):
        report = promoted.quality.project_embeddings(
            promoted.dataset_id,
            MODEL,
            ProjectionParameters(limit=6, k=2, seed=seed),
            kind=REGION,
        )

        assert (report.sampled, report.compared) == (6, 6)
        assert report.current > report.sampled
        shown = {row.label: row.projected for row in report.classes}
        assert shown["rare"] == 1 and shown["scarce"] >= 1 and sum(shown.values()) == 6
        assert report.guaranteed_classes == 3


def test_more_classes_than_the_limit_guarantee_a_seeded_subset_by_default(
    promoted: Promoted,
) -> None:
    _crowd(promoted, {f"c{n}": 2 for n in range(6)})
    parameters = ProjectionParameters(limit=3, k=1, seed=2)

    report = promoted.quality.project_embeddings(
        promoted.dataset_id, MODEL, parameters, kind=REGION
    )
    again = promoted.quality.project_embeddings(promoted.dataset_id, MODEL, parameters, kind=REGION)

    assert report.guaranteed_classes == 3 and len(report.classes) == 6
    assert report == again
    assert report.sampled == 3
    assert sum(1 for row in report.classes if row.projected) == 3


def test_an_explicit_minimum_that_does_not_fit_is_still_refused(promoted: Promoted) -> None:
    _crowd(promoted, {f"c{n}": 2 for n in range(6)})

    with pytest.raises(InvalidProjectionParameters, match=r"needs \d+ vectors, more than limit=3"):
        promoted.quality.project_embeddings(
            promoted.dataset_id,
            MODEL,
            ProjectionParameters(limit=3, k=1, min_per_class=1),
            kind=REGION,
        )


def test_the_default_minimum_over_more_classes_than_the_limit_is_a_seeded_subset() -> None:
    entries = _entries({f"c{n:03}": 3 for n in range(40)})
    parameters = ProjectionParameters(limit=10, k=1, min_per_class=1)

    first = sample_names(entries, parameters, strict=False)
    again = sample_names(list(reversed(entries)), parameters, strict=False)
    other = sample_names(
        entries, ProjectionParameters(limit=10, k=1, min_per_class=1, seed=1), strict=False
    )

    assert first == again
    assert first.guaranteed_classes == 10 and len(first.names) == 10
    assert len({name.split("-")[0] for name in first.names}) == 10
    assert other.names != first.names


def test_a_refusal_suggests_a_larger_limit_only_while_one_is_possible() -> None:
    entries = _entries({f"c{n:03}": 2 for n in range(600)})

    with pytest.raises(InvalidProjectionParameters) as at_the_bound:
        sample_names(entries, ProjectionParameters(limit=500, min_per_class=1))
    with pytest.raises(InvalidProjectionParameters) as below:
        sample_names(entries, ProjectionParameters(limit=100, min_per_class=1))

    assert "raise the limit" not in str(at_the_bound.value)
    assert "lower min_per_class" in str(at_the_bound.value)
    assert "raise the limit (at most 500)" in str(below.value)


def test_a_regular_polygon_has_no_unique_axes_and_is_not_reported_converged() -> None:
    def polygon(seed: int) -> EmbeddingProjectionReport:
        subjects = [
            _subject(at, [math.cos(a), math.sin(a), 0.5, 0.5])
            for at, a in enumerate(i * 2 * math.pi / 24 for i in range(24))
        ]
        return _project(subjects, ProjectionParameters(k=3, seed=seed))

    first, other = polygon(0), polygon(1)

    assert first.quality is not None and not first.quality.converged
    assert other.quality is not None and not other.quality.converged
    assert _plane(first) != _plane(other)


def test_three_orthogonal_vectors_are_ambiguous_too() -> None:
    subjects = [
        _subject(at, axis) for at, axis in enumerate(([1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]))
    ]

    report = _project(subjects, ProjectionParameters(limit=3, k=1))

    assert report.quality is not None and not report.quality.converged


def test_distinct_leading_variances_are_converged() -> None:
    report = _project(_blobs())

    assert report.quality is not None and report.quality.converged


def test_a_drawn_vector_that_cannot_be_compared_leaves_its_class_with_no_point() -> None:
    subjects = [
        *(_subject(at, [1.0, at * 0.1, (at % 3) * 0.2, 0.3], "big") for at in range(10)),
        _subject(20, [0.0] * 4, "rare"),
    ]

    report = _project(subjects, ProjectionParameters(k=3), REGION)

    assert (report.sampled, report.unusable, report.compared) == (11, 1, 10)
    assert {row.label: (row.members, row.projected) for row in report.classes} == {
        "big": (10, 10),
        "rare": (1, 0),
    }
