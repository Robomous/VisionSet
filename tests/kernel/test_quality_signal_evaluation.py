"""The evaluation protocol of quality.md, run: precision and recall at the default settings.

Both halves use deterministic synthetic data with known labels. The tables in
`docs/content/quality.md#evaluation-protocol` are rendered here and must appear there verbatim,
so a change to a default or a measurement that moves a number fails until the page says so.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from pathlib import Path
from typing import Final
from uuid import UUID

from tests.fixtures.media import DEGRADATIONS, write_degraded_image, write_image

from visionset.kernel.adapters.pillow_image_signal_meter import PillowImageSignalMeter
from visionset.kernel.domain import (
    EmbeddingModel,
    EmbeddingSubjectKind,
    ImageSignalCode,
    ImageSignalThresholds,
    OutlierParameters,
    OutlierStatus,
    RegionExtraction,
)
from visionset.kernel.domain.embedding_outliers import (
    OutlierMethod,
    OutlierSubject,
    assess_outliers,
    judge_outliers,
    usable,
)
from visionset.kernel.domain.image_signals import judge

DOC: Final = Path(__file__).resolve().parents[2] / "docs" / "content" / "quality.md"
DIMENSION: Final = 32
SEEDS: Final = (1, 2, 3)
#: (members, per-coordinate spread) of the common scenes, tight to diffuse.
COMMON: Final = ((60, 0.01), (60, 0.03), (60, 0.08), (60, 0.15))
RARE_SCENES: Final = 3
RARE_SPREAD: Final = 0.02
GLOBAL_OUTLIERS: Final = 6
LOCAL_OUTLIERS: Final = 6
LOCAL_OFFSET: Final = 0.35

C = ImageSignalCode
EXPECTED: Final = {
    "blurred": C.IMAGE_BLURRY,
    "dark": C.IMAGE_UNDEREXPOSED,
    "bright": C.IMAGE_OVEREXPOSED,
    "flat": C.IMAGE_LOW_CONTRAST,
    "clipped": C.IMAGE_CLIPPED,
    "tiny": C.IMAGE_TOO_SMALL,
}


def _direction(rng: random.Random) -> list[float]:
    values = [rng.gauss(0, 1) for _ in range(DIMENSION)]
    norm = math.sqrt(sum(one * one for one in values))
    return [one / norm for one in values]


def _near(rng: random.Random, centre: Sequence[float], spread: float) -> list[float]:
    return [one + rng.gauss(0, spread) for one in centre]


def embedding_world(seed: int, rare_size: int) -> tuple[list[list[float]], list[str]]:
    """Common scenes of four densities, small rare scenes, and two kinds of injected outlier:
    global (a random direction) and local (a fixed step off one of the two tightest scenes)."""
    rng = random.Random(seed)
    vectors: list[list[float]] = []
    labels: list[str] = []
    centres = []
    for size, spread in COMMON:
        centre = _direction(rng)
        centres.append(centre)
        for _ in range(size):
            vectors.append(_near(rng, centre, spread))
            labels.append("common")
    for _ in range(RARE_SCENES):
        centre = _direction(rng)
        for _ in range(rare_size):
            vectors.append(_near(rng, centre, RARE_SPREAD))
            labels.append("rare")
    for _ in range(GLOBAL_OUTLIERS):
        vectors.append(_direction(rng))
        labels.append("global")
    for at in range(LOCAL_OUTLIERS):
        step = _direction(rng)
        vectors.append([c + LOCAL_OFFSET * s for c, s in zip(centres[at % 2], step, strict=True)])
        labels.append("local")
    return vectors, labels


MODEL: Final = EmbeddingModel(model_id="synthetic", revision="a" * 40, preprocessing_hash="p")


def _flagged(vectors: list[list[float]], parameters: OutlierParameters) -> list[bool]:
    """What the shipped report flags: the usable filter, the k + 1 gate, the scores, the rule."""
    subjects = [
        OutlierSubject(UUID(int=at + 1), None, None, f"v{at:04}", values)
        for at, values in enumerate(vectors)
    ]
    report = assess_outliers(
        subject_id="synthetic",
        model=MODEL,
        kind=EmbeddingSubjectKind.ASSET,
        extraction=RegionExtraction(),
        parameters=parameters,
        current=subjects,
        stale=0,
    )
    status, _, rows = judge_outliers(usable(subjects), parameters)
    assert report.status is status is OutlierStatus.JUDGED
    assert report.compared == len(vectors) and report.flagged == len(rows)
    named = {row.asset_id for row in rows}
    return [one.asset_id in named for one in subjects]


def _embedding_counts(method: OutlierMethod, rare_size: int) -> dict[str, int]:
    parameters = OutlierParameters(method=method)
    counts = dict.fromkeys(("global", "local", "outliers", "false", "rare", "rare_total"), 0)
    for seed in SEEDS:
        vectors, labels = embedding_world(seed, rare_size)
        for flag, label in zip(_flagged(vectors, parameters), labels, strict=True):
            counts["rare_total"] += label == "rare"
            counts["outliers"] += label in ("global", "local")
            if not flag:
                continue
            if label in ("global", "local"):
                counts[label] += 1
            else:
                counts["false"] += 1
                counts["rare"] += label == "rare"
    return counts


def _ratio(part: int, whole: int) -> str:
    return f"{part / whole:.2f}" if whole else "n/a"


def embedding_row(method: OutlierMethod) -> str:
    counts = _embedding_counts(method, rare_size=8)
    found = counts["global"] + counts["local"]
    given = OutlierParameters(method=method)
    threshold = (
        f"max_lof={given.max_lof:g}"
        if method is OutlierMethod.LOF
        else f"max_knn_distance={given.max_knn_distance:g}"
    )
    return (
        f"| `{method.value}` | k={given.k}, {threshold} | "
        f"{counts['global']} of {GLOBAL_OUTLIERS * len(SEEDS)} | "
        f"{counts['local']} of {LOCAL_OUTLIERS * len(SEEDS)} | {counts['false']} | "
        f"{_ratio(found, found + counts['false'])} | {_ratio(found, counts['outliers'])} |"
    )


def small_rare_row(method: OutlierMethod) -> str:
    counts = _embedding_counts(method, rare_size=3)
    return f"| `{method.value}` | {counts['rare']} of {counts['rare_total']} |"


def _images(root: Path) -> list[tuple[str, Path]]:
    made = [
        ("clean", write_image(root / f"clean-{seed}.png", size=(256, 192), seed=seed))
        for seed in range(20)
    ]
    for how in DEGRADATIONS:
        made.extend(
            (how, write_degraded_image(root / f"{how}-{seed}.png", how, seed=seed))
            for seed in range(4)
        )
    made.extend(("tiny", write_image(root / f"tiny-{seed}.png", seed=seed)) for seed in range(4))
    return made


def image_rows(root: Path) -> list[str]:
    meter, thresholds = PillowImageSignalMeter(), ImageSignalThresholds()
    raised: list[tuple[str, set[str]]] = []
    for label, path in _images(root):
        with path.open("rb") as stream:
            found = meter.measure(stream, name=path.name)
        raised.append((label, {code for _, code, _, _ in judge(label, found, thresholds)}))
    rows = []
    for label, code in EXPECTED.items():
        positives = [codes for one, codes in raised if one == label]
        hits = sum(code in codes for codes in positives)
        raised_by = [one for one, codes in raised if code in codes]
        rows.append(
            f"| {label} | `{code}` | {hits} of {len(positives)} | "
            f"{_ratio(hits, len(raised_by))} | {_ratio(hits, len(positives))} |"
        )
    clean = [codes for one, codes in raised if one == "clean"]
    degraded = [codes for one, codes in raised if one != "clean"]
    flagged = sum(bool(codes) for codes in degraded)
    false = sum(bool(codes) for codes in clean)
    rows.append(
        f"| any degradation | any code | {flagged} of {len(degraded)} | "
        f"{_ratio(flagged, flagged + false)} | {_ratio(flagged, len(degraded))} |"
    )
    return rows


def _documented() -> str:
    return DOC.read_text(encoding="utf-8")


EMBEDDING_ROWS: Final = (
    "| `lof` | k=5, max_lof=1.5 | 18 of 18 | 18 of 18 | 1 | 0.97 | 1.00 |",
    "| `knn` | k=5, max_knn_distance=0.5 | 18 of 18 | 0 of 18 | 0 | 1.00 | 0.50 |",
)
SMALL_RARE_ROWS: Final = (
    "| `lof` | 18 of 27 |",
    "| `knn` | 0 of 27 |",
)


def test_the_default_method_finds_global_and_local_outliers_and_spares_rare_scenes() -> None:
    lof = _embedding_counts(OutlierMethod.LOF, rare_size=8)
    knn = _embedding_counts(OutlierMethod.KNN, rare_size=8)

    assert OutlierParameters().method is OutlierMethod.LOF
    lof_found = lof["global"] + lof["local"]
    assert lof_found / (lof_found + lof["false"]) >= 0.95
    assert lof_found / lof["outliers"] >= 0.95
    assert lof["rare"] == 0
    assert knn["local"] == 0 and knn["global"] == GLOBAL_OUTLIERS * len(SEEDS)


def test_the_embedding_numbers_are_the_documented_ones() -> None:
    measured = tuple(embedding_row(method) for method in (OutlierMethod.LOF, OutlierMethod.KNN))
    small = tuple(small_rare_row(method) for method in (OutlierMethod.LOF, OutlierMethod.KNN))

    assert measured == EMBEDDING_ROWS
    assert small == SMALL_RARE_ROWS
    page = _documented()
    assert all(row in page for row in (*EMBEDDING_ROWS, *SMALL_RARE_ROWS))


IMAGE_ROWS: Final = (
    "| blurred | `IMAGE_BLURRY` | 4 of 4 | 0.36 | 1.00 |",
    "| dark | `IMAGE_UNDEREXPOSED` | 4 of 4 | 1.00 | 1.00 |",
    "| bright | `IMAGE_OVEREXPOSED` | 4 of 4 | 1.00 | 1.00 |",
    "| flat | `IMAGE_LOW_CONTRAST` | 4 of 4 | 0.33 | 1.00 |",
    "| clipped | `IMAGE_CLIPPED` | 4 of 4 | 1.00 | 1.00 |",
    "| tiny | `IMAGE_TOO_SMALL` | 4 of 4 | 1.00 | 1.00 |",
    "| any degradation | any code | 24 of 24 | 1.00 | 1.00 |",
)


def test_the_image_signal_numbers_are_the_documented_ones(tmp_path: Path) -> None:
    measured = tuple(image_rows(tmp_path))

    assert measured == IMAGE_ROWS
    page = _documented()
    assert all(row in page for row in IMAGE_ROWS)
