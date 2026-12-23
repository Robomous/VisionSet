"""The projection evaluation of quality.md, run: PCA against a seeded random layout on synthetic
clustered scenes with known classes, rare-class retention under sampling, and the cost of the bound.

The tables in `docs/content/quality.md#embedding-projections` are rendered here and must appear
there verbatim, so a change to a default or a measurement that moves a number fails until the page
says so.
"""

from __future__ import annotations

import math
import random
import time
import tracemalloc
from pathlib import Path
from typing import Final
from uuid import UUID

import pytest
from tests.kernel.test_quality_signal_evaluation import MODEL, SEEDS, _direction, _near

from visionset.kernel.domain import (
    EmbeddingProjectionReport,
    EmbeddingSubjectKind,
    ProjectionParameters,
    RegionExtraction,
    embedding_projection,
)
from visionset.kernel.domain.embedding_outliers import OutlierSubject, cosine_distances, unit_of
from visionset.kernel.domain.embedding_projection import (
    assess_projection,
    sample_names,
    trustworthiness,
)
from visionset.kernel.domain.embedding_representativeness import GroupedSubject

DOC: Final = Path(__file__).resolve().parents[2] / "docs" / "content" / "quality.md"
#: (class, members, per-coordinate spread) of each scene; the last is the rare one.
SCENES: Final = (("road", 60, 0.02), ("car", 60, 0.05), ("tree", 40, 0.08), ("sign", 8, 0.02))
RARE_SCENES: Final = (*SCENES[:3], ("sign", 3, 0.02))
LIMITS: Final = (40, 100, 168)
SAMPLING_LIMIT: Final = 30
SAMPLING_SEEDS: Final = tuple(range(1, 13))
RUNTIME_VECTORS: Final = 500
RUNTIME_DIMENSION: Final = 768
RUNTIME_CEILING_SECONDS: Final = 30.0
RUNTIME_CEILING_MIB: Final = 200
REGION = EmbeddingSubjectKind.REGION


def _world(seed: int, scenes: tuple[tuple[str, int, float], ...] = SCENES) -> list[GroupedSubject]:
    rng = random.Random(seed)
    subjects: list[GroupedSubject] = []
    for name, size, spread in scenes:
        centre = _direction(rng)
        for _ in range(size):
            subjects.append(
                GroupedSubject(
                    OutlierSubject(
                        UUID(int=len(subjects) + 1),
                        None,
                        None,
                        f"v{len(subjects):04}",
                        _near(rng, centre, spread),
                    ),
                    name,
                )
            )
    return subjects


def _project(
    subjects: list[GroupedSubject], parameters: ProjectionParameters
) -> tuple[EmbeddingProjectionReport, list[GroupedSubject]]:
    given = parameters.for_kind(REGION)
    names = sample_names([(one.subject.name, one.group) for one in subjects], given).names
    drawn = [one for one in subjects if one.subject.name in names]
    sizes: dict[str, int] = {}
    for one in subjects:
        assert one.group is not None
        sizes[one.group] = sizes.get(one.group, 0) + 1
    report = assess_projection(
        subject_id="synthetic",
        model=MODEL,
        kind=REGION,
        extraction=RegionExtraction(),
        parameters=given,
        sampled=drawn,
        population=len(subjects),
        population_classes=sizes,
        missing=0,
        stale=0,
    )
    return report, drawn


def _agreement(report: EmbeddingProjectionReport, drawn: list[GroupedSubject]) -> float:
    """The share of points whose nearest class centroid in the plane is their own class."""
    label = {one.subject.asset_id: one.group for one in drawn}
    members: dict[str | None, list[tuple[float, float]]] = {}
    for point in report.points:
        members.setdefault(label[point.asset_id], []).append((point.x, point.y))
    centres = {
        name: (
            math.fsum(x for x, _ in points) / len(points),
            math.fsum(y for _, y in points) / len(points),
        )
        for name, points in members.items()
    }
    right = sum(
        min(centres, key=lambda name: math.dist(centres[name], (point.x, point.y)))
        == label[point.asset_id]
        for point in report.points
    )
    return right / len(report.points)


def _random_layout(count: int, rng: random.Random) -> list[tuple[float, float]]:
    return [(rng.random(), rng.random()) for _ in range(count)]


def _quality_rows() -> tuple[str, ...]:
    rows: list[str] = []
    for limit in LIMITS:
        sums = [0.0, 0.0, 0.0, 0.0]
        sampled = 0
        for seed in SEEDS:
            subjects = _world(seed)
            report, drawn = _project(subjects, ProjectionParameters(limit=limit, seed=seed))
            assert report.quality is not None
            sampled = report.compared
            distance = cosine_distances([unit_of(one.subject.values) for one in drawn])
            chance = trustworthiness(
                distance, _random_layout(len(drawn), random.Random(seed)), report.quality.k
            )
            sums[0] += report.quality.trustworthiness
            sums[1] += chance
            sums[2] += sum(report.quality.explained_variance_ratio)
            sums[3] += _agreement(report, drawn)
        n = len(SEEDS)
        rows.append(
            f"| {limit} | {sampled} | {sums[0] / n:.3f} | {sums[1] / n:.3f} | {sums[2] / n:.3f} | "
            f"{sums[3] / n:.3f} |"
        )
    return tuple(rows)


def _sampling_rows() -> tuple[str, ...]:
    rows: list[str] = []
    for minimum in (1, 0):
        present = kept = 0
        for seed in SAMPLING_SEEDS:
            subjects = _world(seed, RARE_SCENES)
            names = sample_names(
                [(one.subject.name, one.group) for one in subjects],
                ProjectionParameters(limit=SAMPLING_LIMIT, seed=seed, min_per_class=minimum),
            ).names
            rare = sum(one.group == "sign" and one.subject.name in names for one in subjects)
            present += rare > 0
            kept += rare
        rows.append(
            f"| {minimum} | {present} of {len(SAMPLING_SEEDS)} | "
            f"{kept / len(SAMPLING_SEEDS):.2f} of 3 |"
        )
    return tuple(rows)


QUALITY_ROWS: Final = (
    "| 40 | 40 | 0.933 | 0.510 | 0.843 | 1.000 |",
    "| 100 | 100 | 0.904 | 0.513 | 0.814 | 1.000 |",
    "| 168 | 168 | 0.887 | 0.509 | 0.825 | 1.000 |",
)
SAMPLING_ROWS: Final = (
    "| 1 | 12 of 12 | 1.25 of 3 |",
    "| 0 | 6 of 12 | 0.58 of 3 |",
)


def test_the_projection_numbers_are_the_documented_ones() -> None:
    assert _quality_rows() == QUALITY_ROWS
    assert _sampling_rows() == SAMPLING_ROWS
    page = DOC.read_text(encoding="utf-8")
    assert all(row in page for row in (*QUALITY_ROWS, *SAMPLING_ROWS))


def test_pca_keeps_neighbourhoods_far_better_than_a_random_layout() -> None:
    for seed in SEEDS:
        report, drawn = _project(_world(seed), ProjectionParameters(seed=seed))
        assert report.quality is not None
        distance = cosine_distances([unit_of(one.subject.values) for one in drawn])
        chance = trustworthiness(
            distance, _random_layout(len(drawn), random.Random(seed)), report.quality.k
        )
        assert report.quality.trustworthiness > chance + 0.2
        assert _agreement(report, drawn) > 0.9


def test_the_same_seed_reproduces_exactly_and_another_start_stays_within_tolerance() -> None:
    subjects = _world(1)
    base, _ = _project(subjects, ProjectionParameters(seed=1))
    again, _ = _project(subjects, ProjectionParameters(seed=1))
    assert again.points == base.points

    # With nothing sampled the seed only picks the power-iteration start.
    other = {}
    for seed in (2, 3):
        report, _ = _project(subjects, ProjectionParameters(seed=seed))
        other[seed] = max(
            math.dist((a.x, a.y), (b.x, b.y))
            for a, b in zip(base.points, report.points, strict=True)
        )
    assert all(moved < 1e-4 for moved in other.values())


def _vectors(count: int, dimension: int) -> list[GroupedSubject]:
    rng = random.Random(1)
    return [
        GroupedSubject(
            OutlierSubject(
                UUID(int=at + 1),
                None,
                None,
                f"v{at:04}",
                [rng.gauss(0, 1) for _ in range(dimension)],
            ),
            f"c{at % 8}",
        )
        for at in range(count)
    ]


def test_a_500_vector_768_dimension_projection_stays_within_seconds() -> None:
    subjects = _vectors(RUNTIME_VECTORS, RUNTIME_DIMENSION)
    started = time.perf_counter()
    report, _ = _project(subjects, ProjectionParameters())
    elapsed = time.perf_counter() - started
    print(f"RUNTIME {elapsed:.1f}s {report.quality}")

    assert report.compared == RUNTIME_VECTORS
    assert elapsed < RUNTIME_CEILING_SECONDS


def test_a_500_vector_projection_holds_tens_of_mebibytes(monkeypatch: pytest.MonkeyPatch) -> None:
    # Every iteration drops the vector before it: the peak is the pairwise matrices, not the count.
    monkeypatch.setattr(embedding_projection, "POWER_ITERATIONS", 10)
    subjects = _vectors(RUNTIME_VECTORS, 32)
    tracemalloc.start()
    report, _ = _project(subjects, ProjectionParameters())
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"PEAK {peak / 2**20:.0f}MiB")

    assert report.compared == RUNTIME_VECTORS
    assert peak < RUNTIME_CEILING_MIB * 2**20
