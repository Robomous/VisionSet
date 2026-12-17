"""The subset evaluation of quality.md, run: k-center and facility location against a seeded random
and a class-stratified sample, on synthetic clustered scenes with known classes.

The tables in `docs/content/quality.md#evaluation-protocol` are rendered here and must appear there
verbatim, so a change to a default or a measurement that moves a number fails until the page says
so.
"""

from __future__ import annotations

import random
import time
from pathlib import Path
from typing import Final
from uuid import UUID

from tests.kernel.test_quality_signal_evaluation import MODEL, SEEDS, _direction, _near

from visionset.kernel.domain import (
    EmbeddingSubjectKind,
    EmbeddingSubsetReport,
    RegionExtraction,
    SubsetMethod,
    SubsetParameters,
)
from visionset.kernel.domain.embedding_outliers import OutlierSubject
from visionset.kernel.domain.embedding_representativeness import Draws, GroupedSubject
from visionset.kernel.domain.embedding_subsets import BASELINE_SALT, _sample, assess_subset

DOC: Final = Path(__file__).resolve().parents[2] / "docs" / "content" / "quality.md"
#: (class, members, per-coordinate spread) of each scene; the last is the rare one.
SCENES: Final = (("road", 60, 0.02), ("car", 60, 0.05), ("tree", 40, 0.08), ("sign", 8, 0.02))
BUDGETS: Final = (4, 8, 16)
OUTLIERS: Final = 4
OUTLIER_BUDGET: Final = 5
RUNTIME_VECTORS: Final = 500
RUNTIME_DIMENSION: Final = 768
RUNTIME_CEILING_SECONDS: Final = 30.0
REGION = EmbeddingSubjectKind.REGION
ASSET = EmbeddingSubjectKind.ASSET


def _world(seed: int, outliers: int = 0) -> tuple[list[list[float]], list[str | None]]:
    rng = random.Random(seed)
    vectors: list[list[float]] = []
    classes: list[str | None] = []
    for name, size, spread in SCENES:
        centre = _direction(rng)
        for _ in range(size):
            vectors.append(_near(rng, centre, spread))
            classes.append(name)
    for _ in range(outliers):
        vectors.append(_direction(rng))
        classes.append(None)
    return vectors, classes


def _report(
    vectors: list[list[float]],
    classes: list[str | None],
    parameters: SubsetParameters,
    kind: EmbeddingSubjectKind,
) -> EmbeddingSubsetReport:
    subjects = [
        GroupedSubject(OutlierSubject(UUID(int=at + 1), None, None, f"v{at:04}", values), label)
        for at, (values, label) in enumerate(zip(vectors, classes, strict=True))
    ]
    return assess_subset(
        subject_id="synthetic",
        model=MODEL,
        kind=kind,
        extraction=RegionExtraction(),
        parameters=parameters,
        current=subjects,
        missing=0,
        stale=0,
    )


def _quality_rows() -> tuple[str, ...]:
    rows: list[str] = []
    for budget in BUDGETS:
        sums: dict[str, list[float]] = {}
        for seed in SEEDS:
            vectors, classes = _world(seed)
            for method in SubsetMethod:
                report = _report(
                    vectors,
                    classes,
                    SubsetParameters(budget=budget, method=method, seed=seed),
                    REGION,
                )
                baselines = report.baselines if method is SubsetMethod.KCENTER else ()
                for one in (report.quality, *baselines):
                    assert one is not None
                    total = sums.setdefault(one.name, [0.0, 0.0, 0.0, 0.0])
                    total[0] += one.coverage_radius
                    total[1] += one.mean_distance
                    total[2] += one.classes_selected
                    total[3] += one.redundancy
        present = len(SCENES) * len(SEEDS)
        for name in ("kcenter", "facility", "random", "stratified"):
            radius, mean, classes_hit, twins = sums[name]
            rows.append(
                f"| {budget} | {name} | {radius / len(SEEDS):.2f} | {mean / len(SEEDS):.3f} | "
                f"{int(classes_hit)} of {present} | {twins / len(SEEDS):.2f} |"
            )
    return tuple(rows)


def _outlier_rows() -> tuple[str, ...]:
    hit = {"kcenter": 0, "facility": 0, "random": 0}
    for seed in SEEDS:
        vectors, classes = _world(seed, OUTLIERS)
        first_outlier = len(vectors) - OUTLIERS
        for method in SubsetMethod:
            report = _report(
                vectors,
                classes,
                SubsetParameters(budget=OUTLIER_BUDGET, method=method, seed=seed),
                ASSET,
            )
            hit[method.value] += sum(
                pick.asset_id.int - 1 >= first_outlier for pick in report.picks
            )
        sampled = _sample(len(vectors), OUTLIER_BUDGET, Draws(seed ^ BASELINE_SALT))
        hit["random"] += sum(at >= first_outlier for at in sampled)
    total = OUTLIERS * len(SEEDS)
    return tuple(
        f"| {name} | {hit[name]} of {total} |" for name in ("kcenter", "facility", "random")
    )


QUALITY_ROWS: Final = (
    "| 4 | kcenter | 0.26 | 0.075 | 12 of 12 | 0.00 |",
    "| 4 | facility | 0.20 | 0.059 | 12 of 12 | 0.00 |",
    "| 4 | random | 0.94 | 0.247 | 8 of 12 | 0.00 |",
    "| 4 | stratified | 0.87 | 0.103 | 9 of 12 | 0.50 |",
    "| 8 | kcenter | 0.19 | 0.062 | 12 of 12 | 0.00 |",
    "| 8 | facility | 0.18 | 0.046 | 12 of 12 | 0.33 |",
    "| 8 | random | 0.64 | 0.082 | 10 of 12 | 0.50 |",
    "| 8 | stratified | 0.85 | 0.095 | 9 of 12 | 0.75 |",
    "| 16 | kcenter | 0.15 | 0.051 | 12 of 12 | 0.00 |",
    "| 16 | facility | 0.14 | 0.038 | 12 of 12 | 0.50 |",
    "| 16 | random | 0.42 | 0.062 | 11 of 12 | 0.71 |",
    "| 16 | stratified | 0.19 | 0.048 | 12 of 12 | 0.69 |",
)
OUTLIER_ROWS: Final = (
    "| kcenter | 5 of 12 |",
    "| facility | 2 of 12 |",
    "| random | 0 of 12 |",
)


def test_the_subset_numbers_are_the_documented_ones() -> None:
    assert _quality_rows() == QUALITY_ROWS
    assert _outlier_rows() == OUTLIER_ROWS
    page = DOC.read_text(encoding="utf-8")
    assert all(row in page for row in (*QUALITY_ROWS, *OUTLIER_ROWS))


def test_the_selection_covers_the_data_better_than_chance_where_it_matters() -> None:
    wins = 0
    for seed in SEEDS:
        vectors, classes = _world(seed)
        report = _report(vectors, classes, SubsetParameters(budget=4, seed=seed), REGION)
        assert report.quality is not None
        wins += report.quality.coverage_radius < report.baselines[0].coverage_radius
        assert report.quality.classes_selected == len(SCENES)
    assert wins == len(SEEDS)


def test_a_500_vector_768_dimension_preview_stays_within_seconds() -> None:
    rng = random.Random(1)
    vectors = [[rng.gauss(0, 1) for _ in range(RUNTIME_DIMENSION)] for _ in range(RUNTIME_VECTORS)]
    classes: list[str | None] = [f"c{at % 8}" for at in range(RUNTIME_VECTORS)]
    started = time.perf_counter()
    reports = [
        _report(
            vectors,
            classes,
            SubsetParameters(budget=RUNTIME_VECTORS // 2, method=method),
            REGION,
        )
        for method in SubsetMethod
    ]
    elapsed = time.perf_counter() - started

    assert all(one.selected == RUNTIME_VECTORS // 2 for one in reports)
    assert elapsed < RUNTIME_CEILING_SECONDS
