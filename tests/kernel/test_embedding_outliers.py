"""Embedding outliers: stored vectors unlike their neighbours, flagged as signals, read-only."""

from __future__ import annotations

import math
import random
from collections.abc import Iterator, Mapping
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from tests.kernel.test_analytics_similarity import Chosen
from tests.kernel.test_embedding import MODEL, REV2
from tests.kernel.test_embedding_evidence import Promoted
from tests.kernel.test_image_signals import Trunk

from visionset.kernel import DatasetNotFound, EmbeddingInvalid, InvalidOutlierParameters
from visionset.kernel.domain import (
    EVIDENCE_CAP,
    EmbeddingModel,
    EmbeddingOutlierReport,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    OutlierMethod,
    OutlierParameters,
    OutlierStatus,
    QualitySeverity,
    RegionExtraction,
    asset_embedding_key,
    embedding_outliers,
)
from visionset.kernel.domain.embedding_outliers import (
    OutlierSubject,
    assess_outliers,
    outlier_scores,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.services import EmbeddingService, QualityService

OTHER = MODEL.model_copy(update={"revision": REV2})


def _cluster(count: int, seed: int = 0, spread: float = 0.02) -> list[list[float]]:
    rng = random.Random(seed)
    return [
        [1.0 + rng.gauss(0, spread), rng.gauss(0, spread), rng.gauss(0, spread)]
        for _ in range(count)
    ]


FAR = [0.0, 0.0, 1.0]


class Vectors(Trunk):
    """A trunk whose assets hold whole-asset vectors chosen per asset."""

    def put(self, vectors: Mapping[str, list[float]], model: EmbeddingModel = MODEL) -> None:
        ids = {name: self.ids.get(name) or self.add(name, None) for name in vectors}
        with self.workspace.unit_of_work() as uow:
            hashes = {name: uow.assets.get(ids[name]).content_hash for name in vectors}  # type: ignore[union-attr]
        EmbeddingService(self.workspace).embed(
            self.project.id,
            [EmbeddingSubject.of_asset(ids[name]) for name in vectors],
            model,
            Chosen(
                {
                    asset_embedding_key(hashes[name], model): values
                    for name, values in vectors.items()
                }
            ),
        )

    def outliers(
        self, parameters: OutlierParameters | None = None, model=MODEL
    ) -> EmbeddingOutlierReport:
        return QualityService(self.workspace).assess_embedding_outliers(
            self.dataset_id, model, parameters
        )


@pytest.fixture
def trunk(tmp_path: Path) -> Iterator[Vectors]:
    made = Vectors(tmp_path)
    yield made
    made.workspace.close()


def _cluster_and_one_far(trunk: Vectors) -> None:
    trunk.put({f"c{n}": values for n, values in enumerate(_cluster(8))} | {"far": FAR})


def test_a_vector_unlike_its_neighbours_is_flagged_with_its_reason_and_scores(
    trunk: Vectors,
) -> None:
    _cluster_and_one_far(trunk)

    report = trunk.outliers()

    assert report.status is OutlierStatus.JUDGED and report.reason is None
    assert (report.current, report.compared, report.stale, report.unusable) == (9, 9, 0, 0)
    (row,) = report.outliers
    assert row.asset_id == trunk.ids["far"]
    assert (row.annotation_id, row.occurrence_id) == (None, None)
    assert row.severity is QualitySeverity.INFO
    assert row.score == row.lof > 1.5
    assert row.knn_distance > 0.9
    assert "local outlier factor" in row.reason and "not a confirmed defect" in row.reason
    assert report.flagged == 1 and not report.truncated
    assert report.model == MODEL and report.kind is EmbeddingSubjectKind.ASSET
    assert report.parameters == OutlierParameters()
    assert (report.version, report.evidence_version) == (1, 1)


def test_the_knn_method_flags_on_distance_and_says_so(trunk: Vectors) -> None:
    _cluster_and_one_far(trunk)

    report = trunk.outliers(OutlierParameters(method=OutlierMethod.KNN, max_knn_distance=0.5))

    (row,) = report.outliers
    assert row.asset_id == trunk.ids["far"] and row.score == row.knn_distance
    assert "mean cosine distance" in row.reason


def test_parameters_are_configurable(trunk: Vectors) -> None:
    _cluster_and_one_far(trunk)

    lenient = trunk.outliers(OutlierParameters.overriding(method="knn", max_knn_distance=2, k=None))
    everything = trunk.outliers(OutlierParameters(method=OutlierMethod.KNN, max_knn_distance=0))

    assert lenient.flagged == 0 and lenient.parameters.k == 5
    assert everything.flagged == 9


@pytest.mark.parametrize(
    "given",
    [
        {"k": 0},
        {"k": 51},
        {"max_lof": 0.99},
        {"max_lof": 101},
        {"max_lof": math.nan},
        {"max_knn_distance": -0.1},
        {"max_knn_distance": 2.5},
        {"max_knn_distance": math.inf},
    ],
)
def test_invalid_parameters_are_refused_with_a_coded_error(given: dict[str, float]) -> None:
    with pytest.raises(InvalidOutlierParameters) as caught:
        OutlierParameters.overriding(**given)
    assert ERROR_CODES[type(caught.value)] == "INVALID_OUTLIER_PARAMETERS"


def test_an_unknown_method_is_a_validation_error() -> None:
    with pytest.raises(ValidationError):
        OutlierParameters.overriding(method="isolation_forest")


def test_a_model_without_a_pinned_revision_is_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="revision"):
        EmbeddingModel(model_id="vit-b", revision="main", preprocessing_hash="p")


def test_an_unknown_dataset_is_refused(trunk: Vectors) -> None:
    with pytest.raises(DatasetNotFound):
        QualityService(trunk.workspace).assess_embedding_outliers(uuid4(), MODEL)


@pytest.mark.parametrize("count", [0, 1, 4])
def test_a_group_too_small_to_judge_flags_nothing(trunk: Vectors, count: int) -> None:
    trunk.put({f"c{n}": values for n, values in enumerate(_cluster(count))} | {"far": FAR})

    report = trunk.outliers()

    assert report.status is OutlierStatus.NOT_ENOUGH_VECTORS
    assert report.reason == (
        f"{count + 1} comparable vector(s) cannot be judged with k=5: at least 6 are needed, "
        "so nothing is flagged"
    )
    assert (report.flagged, report.outliers, report.compared) == (0, (), 0)
    assert report.current == count + 1


def test_k_plus_one_vectors_are_judged(trunk: Vectors) -> None:
    trunk.put({f"c{n}": values for n, values in enumerate(_cluster(2))} | {"far": FAR})

    report = trunk.outliers(OutlierParameters(k=2))

    assert report.status is OutlierStatus.JUDGED and report.compared == 3


def test_an_empty_dataset_is_too_small_to_judge(trunk: Vectors) -> None:
    report = trunk.outliers()
    assert report.status is OutlierStatus.NOT_ENOUGH_VECTORS
    assert (report.current, report.stale) == (0, 0)


def test_stale_vectors_are_counted_and_never_judged(trunk: Vectors) -> None:
    _cluster_and_one_far(trunk)
    trunk.put({"c0": FAR, "c1": FAR, "far": [0.0, 1.0, 0.0]}, OTHER)

    report = trunk.outliers()
    under_other = trunk.outliers(model=OTHER)

    assert (report.current, report.stale, report.compared) == (9, 3, 9)
    assert [row.asset_id for row in report.outliers] == [trunk.ids["far"]]
    assert (under_other.current, under_other.stale) == (3, 9)
    assert under_other.status is OutlierStatus.NOT_ENOUGH_VECTORS


def test_zero_and_minority_dimension_vectors_are_unusable_not_refused(trunk: Vectors) -> None:
    _cluster_and_one_far(trunk)
    trunk.put({"zero": [0.0, 0.0, 0.0]})
    trunk.put({"wide": [1.0, 0.0, 0.0, 0.0]})

    report = trunk.outliers()

    assert (report.current, report.unusable, report.compared) == (11, 2, 9)
    assert [row.asset_id for row in report.outliers] == [trunk.ids["far"]]


def test_more_vectors_than_the_bound_are_refused_before_any_read(
    trunk: Vectors, monkeypatch: pytest.MonkeyPatch
) -> None:
    _cluster_and_one_far(trunk)
    monkeypatch.setattr(embedding_outliers, "OUTLIER_MAX_VECTORS", 8)

    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(EmbeddingService, "read", refuse)

    report = trunk.outliers()

    assert report.status is OutlierStatus.TOO_MANY_VECTORS
    assert report.reason == (
        "9 current vectors exceed the 8 one call judges, so none was read and nothing is flagged"
    )
    assert (report.current, report.compared, report.flagged) == (9, 0, 0)


def test_the_real_bound_judges_500_vectors_and_refuses_501_unread(
    trunk: Vectors, monkeypatch: pytest.MonkeyPatch
) -> None:
    rng = random.Random(4)
    trunk.put({f"v{n:03}": [rng.uniform(-1, 1) for _ in range(3)] for n in range(500)})

    at = trunk.outliers()
    trunk.put({"one-more": FAR})

    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(EmbeddingService, "read", refuse)
    over = trunk.outliers()

    assert (at.status, at.current, at.compared) == (OutlierStatus.JUDGED, 500, 500)
    assert (over.status, over.current, over.compared) == (OutlierStatus.TOO_MANY_VECTORS, 501, 0)
    assert over.reason is not None and "501 current vectors exceed the 500" in over.reason


def test_the_report_reads_only(trunk: Vectors) -> None:
    _cluster_and_one_far(trunk)
    root = trunk.workspace.root
    before = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

    trunk.outliers()
    trunk.outliers(OutlierParameters(method=OutlierMethod.KNN, max_knn_distance=0))

    after = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}
    assert after.keys() == before.keys()
    assert all(after[p] == before[p] for p in before if p.suffix not in {".db-wal", ".db-shm"})


def test_the_report_is_deterministic_and_names_what_it_compared(trunk: Vectors) -> None:
    _cluster_and_one_far(trunk)
    first, second = trunk.outliers(), trunk.outliers()
    assert first.model_dump_json() == second.model_dump_json()

    trunk.put({"late": FAR})
    assert trunk.outliers().digest != first.digest


def _subjects(vectors: list[list[float]]) -> list[OutlierSubject]:
    return [
        OutlierSubject(UUID(int=n + 1), None, None, f"k{n:03}", values)
        for n, values in enumerate(vectors)
    ]


def _assess(
    subjects: list[OutlierSubject], parameters: OutlierParameters
) -> EmbeddingOutlierReport:
    return assess_outliers(
        subject_id="d",
        model=MODEL,
        kind=EmbeddingSubjectKind.ASSET,
        extraction=RegionExtraction(),
        parameters=parameters,
        current=subjects,
        stale=0,
    )


def test_a_score_exactly_at_its_threshold_is_not_flagged() -> None:
    orthogonal = _subjects([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])

    knn = _assess(orthogonal, OutlierParameters(method=OutlierMethod.KNN, k=1, max_knn_distance=1))
    lof = _assess(orthogonal, OutlierParameters(k=1, max_lof=1))

    assert knn.status is lof.status is OutlierStatus.JUDGED
    assert (knn.flagged, lof.flagged) == (0, 0)
    assert outlier_scores([one.values for one in orthogonal], 1)[0].lof == 1.0


def test_exact_duplicates_inflate_the_lof_of_their_near_twins() -> None:
    """A documented limit: k or more identical vectors have an almost infinite density, so a
    vector merely near them gets a huge LOF that outranks a real outlier."""
    rng = random.Random(0)
    cloud = [[rng.gauss(0, 1) + 3 for _ in range(4)] for _ in range(40)]
    far = [-3.0, 0.0, 0.0, 0.0]
    parameters = OutlierParameters()

    plain = _assess(_subjects([*cloud, far]), parameters)
    copied = _assess(_subjects([*cloud, far, *[cloud[0]] * 5]), parameters)

    assert plain.outliers[0].key == "k040"
    top = copied.outliers[0]
    assert top.key != "k040" and top.lof > 1e6 and top.knn_distance < 0.1
    assert "k040" in {row.key for row in copied.outliers}


def test_the_answer_does_not_depend_on_the_input_order() -> None:
    subjects = _subjects([*_cluster(12, seed=3), FAR, [0.0, 1.0, 0.0]])
    shuffled = subjects[:]
    random.Random(5).shuffle(shuffled)

    forward = _assess(subjects, OutlierParameters(k=3))
    backward = _assess(shuffled, OutlierParameters(k=3))

    assert forward == backward
    assert {row.key for row in forward.outliers[:2]} == {"k012", "k013"}


def test_the_list_is_capped_highest_score_first_and_the_count_stays_exact() -> None:
    rng = random.Random(1)
    spread = [[rng.uniform(-1, 1) for _ in range(3)] for _ in range(EVIDENCE_CAP + 5)]

    report = _assess(
        _subjects(spread), OutlierParameters(method=OutlierMethod.KNN, max_knn_distance=0)
    )

    assert report.flagged == EVIDENCE_CAP + 5 and report.truncated
    assert len(report.outliers) == EVIDENCE_CAP
    scores = [row.score for row in report.outliers]
    assert scores == sorted(scores, reverse=True)


def test_exact_duplicates_give_finite_scores() -> None:
    scores = outlier_scores([[1.0, 0.0]] * 4 + [[0.0, 1.0]], 3)

    assert all(math.isfinite(one.lof) and math.isfinite(one.knn_distance) for one in scores)
    assert scores[0].lof == pytest.approx(1.0)
    assert scores[4].lof > 1.5


@pytest.fixture
def promoted(tmp_path: Path) -> Iterator[Promoted]:
    made = Promoted(tmp_path)
    yield made
    made.close()


def test_region_vectors_are_judged_among_themselves_and_keep_their_occurrence(
    promoted: Promoted,
) -> None:
    promoted.embed_all()
    everything = OutlierParameters(method=OutlierMethod.KNN, max_knn_distance=0, k=2)

    regions = promoted.quality.assess_embedding_outliers(
        promoted.dataset_id, MODEL, everything, kind=EmbeddingSubjectKind.REGION
    )
    assets = promoted.quality.assess_embedding_outliers(
        promoted.dataset_id, MODEL, everything, kind=EmbeddingSubjectKind.ASSET
    )

    assert (regions.current, regions.compared, regions.kind) == (3, 3, EmbeddingSubjectKind.REGION)
    found = {row.annotation_id: row.occurrence_id for row in regions.outliers}
    assert found == {
        promoted.boxes[0].id: promoted.occurrences[0],
        promoted.boxes[1].id: promoted.occurrences[1],
        promoted.loose.id: None,
    }
    assert all(row.asset_id == promoted.first.id for row in regions.outliers)
    assert assets.current == 2
    assert assets.status is OutlierStatus.NOT_ENOUGH_VECTORS


def test_a_moved_region_is_stale_and_not_judged(promoted: Promoted) -> None:
    promoted.embed_all()
    with promoted.workspace.unit_of_work() as uow:
        geometry = promoted.loose.geometry.model_copy(update={"x": promoted.loose.geometry.x + 1})
        uow.annotations.update(promoted.loose.model_copy(update={"geometry": geometry}))

    report = promoted.quality.assess_embedding_outliers(
        promoted.dataset_id, MODEL, OutlierParameters(k=1), kind=EmbeddingSubjectKind.REGION
    )

    assert (report.current, report.stale) == (2, 1)
