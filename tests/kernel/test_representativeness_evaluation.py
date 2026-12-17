"""The representativeness evaluation of quality.md, run: seeded k-means medoids against a
density-peak alternative on synthetic clustered vectors with known scenes.

The table in `docs/content/quality.md#evaluation-protocol` is rendered here and must appear there
verbatim, so a change to a default or a measurement that moves a number fails until the page
says so.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final
from uuid import UUID

from tests.kernel.test_quality_signal_evaluation import MODEL, SEEDS, _direction, _near

from visionset.kernel.domain import EmbeddingSubjectKind, RegionExtraction
from visionset.kernel.domain.embedding_outliers import OutlierSubject, cosine_distances, unit_of
from visionset.kernel.domain.embedding_representativeness import (
    GroupedSubject,
    RepresentativenessParameters,
    assess_representativeness,
)

DOC: Final = Path(__file__).resolve().parents[2] / "docs" / "content" / "quality.md"
#: (members, per-coordinate spread) of each scene; the last is the minority.
SCENES: Final = ((60, 0.02), (60, 0.05), (40, 0.08), (8, 0.02))
MINORITY: Final = len(SCENES) - 1
RADIUS: Final = RepresentativenessParameters().coverage_radius


def _world(seed: int) -> tuple[list[list[float]], list[int]]:
    rng = random.Random(seed)
    vectors: list[list[float]] = []
    scenes: list[int] = []
    for scene, (size, spread) in enumerate(SCENES):
        centre = _direction(rng)
        for _ in range(size):
            vectors.append(_near(rng, centre, spread))
            scenes.append(scene)
    return vectors, scenes


def _kmeans_picks(vectors: list[list[float]], clusters: int) -> list[int]:
    subjects = [
        GroupedSubject(OutlierSubject(UUID(int=at + 1), None, None, f"v{at:04}", values), None)
        for at, values in enumerate(vectors)
    ]
    report = assess_representativeness(
        subject_id="synthetic",
        model=MODEL,
        kind=EmbeddingSubjectKind.ASSET,
        extraction=RegionExtraction(),
        parameters=RepresentativenessParameters(clusters=clusters),
        current=subjects,
        missing={},
        stale=0,
    )
    (group,) = report.groups
    return [one.medoid.asset_id.int - 1 for one in group.clusters]


def _density_peak_picks(vectors: list[list[float]], count: int) -> list[int]:
    """Density peaks: a point's density is the vectors within the coverage radius, its separation
    the distance to the nearest denser point (the farthest point for the densest); the peaks are
    the ``count`` points of largest density times separation."""
    distance = cosine_distances([unit_of(one) for one in vectors])
    size = len(vectors)
    density = [sum(apart <= RADIUS for apart in row) for row in distance]
    separation = []
    for one in range(size):
        denser = [
            distance[one][other]
            for other in range(size)
            if (density[other], -other) > (density[one], -one)
        ]
        separation.append(min(denser) if denser else max(distance[one]))
    ranked = sorted(range(size), key=lambda at: (-density[at] * separation[at], at))
    return ranked[:count]


def _measure(
    vectors: list[list[float]], scenes: Sequence[int], picks: list[int]
) -> tuple[int, int]:
    distance = cosine_distances([unit_of(one) for one in vectors])
    covered = sum(min(distance[at][pick] for pick in picks) <= RADIUS for at in range(len(vectors)))
    return len({scenes[pick] for pick in picks}), covered


def _row(name: str, picker: Callable[[list[list[float]], int], list[int]], count: int) -> str:
    hits = covered = total = minority = 0
    for seed in SEEDS:
        vectors, scenes = _world(seed)
        picks = picker(vectors, count)
        found, near = _measure(vectors, scenes, picks)
        hits += found
        covered += near
        total += len(vectors)
        minority += MINORITY in {scenes[pick] for pick in picks}
    return (
        f"| {name} | {count} | {hits} of {len(SCENES) * len(SEEDS)} | "
        f"{minority} of {len(SEEDS)} | {covered / total:.2f} |"
    )


def _rows() -> tuple[str, ...]:
    scenes = len(SCENES)
    return (
        _row("seeded k-means medoids", _kmeans_picks, scenes),
        _row("density peaks", _density_peak_picks, scenes),
        _row("seeded k-means medoids", _kmeans_picks, scenes - 1),
        _row("density peaks", _density_peak_picks, scenes - 1),
    )


ROWS: Final = (
    "| seeded k-means medoids | 4 | 12 of 12 | 3 of 3 | 1.00 |",
    "| density peaks | 4 | 9 of 12 | 0 of 3 | 0.95 |",
    "| seeded k-means medoids | 3 | 9 of 12 | 0 of 3 | 0.95 |",
    "| density peaks | 3 | 9 of 12 | 0 of 3 | 0.95 |",
)


def test_kmeans_medoids_reach_every_scene_when_the_count_is_right_and_density_peaks_do_not() -> (
    None
):
    kmeans, peaks, kmeans_short, _ = _rows()

    assert "12 of 12 | 3 of 3" in kmeans
    assert "12 of 12" not in peaks
    assert "0 of 3" in kmeans_short


def test_the_representativeness_numbers_are_the_documented_ones() -> None:
    assert _rows() == ROWS
    page = DOC.read_text(encoding="utf-8")
    assert all(row in page for row in ROWS)
