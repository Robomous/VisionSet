"""The review-queue evaluation protocol: four orderings of one seeded synthetic candidate pool.

A seeded synthetic fixture of sequences, frames, classes and review candidates carries known
errors, simulated evidence (class distributions, disagreement scores and reported confidence)
and simulated whole-image vectors. The combined queue is compared with a seeded random order,
an uncertainty-only queue and a diversity-only queue on precision at K, error coverage and a
simulated correction effort. The numbers measure this fixture only; no real model, annotator or
dataset is involved, and nothing here says a model trained on the reviewed items improves. The
table in ``docs/content/quality.md#measured-on-a-synthetic-review-pool`` is rendered here and
must appear there verbatim.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from uuid import UUID

import pytest

from visionset.kernel.domain import (
    ReviewCandidate,
    ReviewEvidence,
    ReviewQueueParameters,
    ReviewWeights,
)
from visionset.kernel.domain.review_queue import PlacedCandidate, build_review_queue, tie_order

SEED: Final = 1782
DOC: Final = Path(__file__).resolve().parents[2] / "docs" / "content" / "quality.md"
CLASSES: Final = (("car", 0.5), ("person", 0.25), ("van", 0.15), ("bike", 0.1))
SEQUENCES: Final = 12
FRAMES: Final = 10
PER_FRAME: Final = 2
#: The sequence whose frames are near-duplicates and whose evidence is loud.
BURST: Final = 0
DIMENSION: Final = 16
SIZES: Final = (20, 40)
RANDOM_SEEDS: Final = 20

#: The simulated cost model, in arbitrary units: never measured annotator data.
REVIEW_COST: Final = 1.0
SWITCH_COST: Final = 0.5
FIX_COST: Final = {"suspect_class": 1.0, "suspect_geometry": 2.0, "missing": 3.0}


@dataclass(frozen=True)
class Truth:
    error: bool
    sequence: int


@dataclass(frozen=True)
class Pool:
    placed: tuple[PlacedCandidate, ...]
    truth: dict[str, Truth]
    vectors: dict[UUID, tuple[float, ...]]


def _uuid(rng: random.Random) -> UUID:
    return UUID(int=rng.getrandbits(128), version=4)


def _unit(values: list[float]) -> tuple[float, ...]:
    norm = math.sqrt(math.fsum(value * value for value in values))
    return tuple(value / norm for value in values)


def _distribution(rng: random.Random, label: str, low: float, high: float) -> dict[str, float]:
    names = [name for name, _ in CLASSES]
    peak = rng.uniform(low, high)
    rest = [rng.random() + 0.05 for _ in names[1:]]
    spread = [(1.0 - peak) * one / math.fsum(rest) for one in rest]
    others = [name for name in names if name != label]
    return {label: peak, **dict(zip(others, spread, strict=True))}


def synthesize(seed: int = SEED) -> Pool:
    """Twelve sequences of ten frames, two candidates a frame, about one in six an error.

    Sequence ``BURST`` is near-duplicate frames whose candidates all carry loud evidence and
    whose errors are one repeated mistake; elsewhere errors cluster by sequence and class.
    """
    rng = random.Random(seed)
    names = [name for name, _ in CLASSES]
    shares = [share for _, share in CLASSES]
    centres = [[rng.gauss(0.0, 1.0) for _ in range(DIMENSION)] for _ in range(SEQUENCES)]
    hard = {(rng.randrange(1, SEQUENCES), rng.choice(names)) for _ in range(6)}
    placed: list[PlacedCandidate] = []
    truth: dict[str, Truth] = {}
    vectors: dict[UUID, tuple[float, ...]] = {}
    for sequence in range(SEQUENCES):
        source = _uuid(rng)
        noise = 0.02 if sequence == BURST else 0.35
        for _ in range(FRAMES):
            asset = _uuid(rng)
            vectors[asset] = _unit([one + rng.gauss(0.0, noise) for one in centres[sequence]])
            for slot in range(PER_FRAME):
                label = "car" if sequence == BURST else rng.choices(names, shares)[0]
                rate = 0.7 if sequence == BURST else 0.45 if (sequence, label) in hard else 0.06
                error = rng.random() < rate
                kind = rng.choice(("suspect_class", "suspect_geometry", "missing"))
                key = f"s{sequence:02d}/{asset}/{slot}"
                evidence: dict[str, object] = {}
                form = rng.random()
                if sequence == BURST:
                    evidence["probabilities"] = _distribution(rng, label, 0.26, 0.32)
                elif form < 0.4:
                    bounds = (0.3, 0.75) if error else (0.45, 0.95)
                    evidence["probabilities"] = _distribution(rng, label, *bounds)
                elif form < 0.8:
                    bounds = (0.35, 0.95) if error else (0.05, 0.8)
                    evidence["disagreement"] = rng.uniform(*bounds)
                else:
                    bounds = (0.3, 0.8) if error else (0.45, 0.99)
                    evidence["confidence"] = rng.uniform(*bounds)
                candidate = ReviewCandidate.model_validate(
                    {
                        "key": key,
                        "kind": kind,
                        "unit_id": asset,
                        "label_class": label,
                        **evidence,
                    }
                )
                placed.append(PlacedCandidate(candidate, asset, source, None))
                truth[key] = Truth(error=error, sequence=sequence)
    return Pool(tuple(placed), truth, vectors)


def queue_of(pool: Pool, weights: ReviewWeights, size: int) -> list[str]:
    queue = build_review_queue(
        subject_id="evaluation",
        evidence=ReviewEvidence(candidates=tuple(one.candidate for one in pool.placed)),
        parameters=ReviewQueueParameters(size=size, weights=weights),
        placed=pool.placed,
        gone=[],
        vectors=pool.vectors,
    )
    return [one.key for one in queue.items]


def random_order(pool: Pool, seed: int, size: int) -> list[str]:
    keys = sorted(one.candidate.key for one in pool.placed)
    order = tie_order(len(keys), seed)
    return [key for _, key in sorted(zip(order, keys, strict=True))][:size]


def _clusters(pool: Pool, keys: list[str]) -> set[tuple[int, str]]:
    kinds = {one.candidate.key: one.candidate.label_class for one in pool.placed}
    return {(pool.truth[key].sequence, kinds[key]) for key in keys if pool.truth[key].error}


@dataclass(frozen=True)
class Scored:
    found: int
    clusters: int
    effort: float
    burst: int


def score(pool: Pool, keys: list[str]) -> Scored:
    """Errors found, error clusters (sequence and class) found, the simulated effort of working
    through the queue in order, and how many items come from the near-duplicate sequence."""
    kinds = {one.candidate.key: one.candidate.kind for one in pool.placed}
    effort, previous = 0.0, None
    for key in keys:
        effort += REVIEW_COST
        if previous is not None and pool.truth[key].sequence != pool.truth[previous].sequence:
            effort += SWITCH_COST
        if pool.truth[key].error:
            effort += FIX_COST[kinds[key]]
        previous = key
    return Scored(
        found=sum(pool.truth[key].error for key in keys),
        clusters=len(_clusters(pool, keys)),
        effort=effort,
        burst=sum(pool.truth[key].sequence == BURST for key in keys),
    )


Numbers = tuple[float, float, float, float]


def _numbers(pool: Pool, runs: list[Scored], size: int) -> Numbers:
    """Precision at ``size``, error coverage, simulated effort per error found, and the mean
    count of near-duplicate items, over ``runs`` of one ordering."""
    every = len(_clusters(pool, list(pool.truth)))
    found = sum(one.found for one in runs)
    return (
        round(found / (size * len(runs)), 4),
        round(math.fsum(one.clusters for one in runs) / (every * len(runs)), 4),
        round(math.fsum(one.effort for one in runs) / found, 4) if found else math.inf,
        round(math.fsum(one.burst for one in runs) / len(runs), 2),
    )


ORDERINGS: Final = {
    "uncertainty-only": ReviewWeights(uncertainty=1, diversity=0, coverage=0),
    "diversity-only": ReviewWeights(uncertainty=0, diversity=1, coverage=0),
    "combined": ReviewWeights(),
}


def evaluate(pool: Pool, size: int) -> dict[str, Numbers]:
    measured = {
        "random": _numbers(
            pool,
            [score(pool, random_order(pool, seed, size)) for seed in range(RANDOM_SEEDS)],
            size,
        )
    }
    for name, weights in ORDERINGS.items():
        measured[name] = _numbers(pool, [score(pool, queue_of(pool, weights, size))], size)
    return measured


#: Precision at K, error coverage, simulated effort per error found and items from the
#: near-duplicate sequence, by K and ordering; ``docs/content/quality.md`` records the same.
MEASURED: Final[dict[int, dict[str, Numbers]]] = {
    20: {
        "random": (0.1375, 0.1714, 12.4545, 1.95),
        "uncertainty-only": (0.6, 0.4286, 3.875, 12.0),
        "diversity-only": (0.05, 0.0714, 31.5, 1.0),
        "combined": (0.4, 0.5, 5.8125, 1.0),
    },
    40: {
        "random": (0.135, 0.3143, 12.662, 3.85),
        "uncertainty-only": (0.45, 0.5714, 4.9722, 18.0),
        "diversity-only": (0.075, 0.2143, 21.8333, 1.0),
        "combined": (0.3, 0.6429, 7.0417, 1.0),
    },
}
LABELS: Final = {
    "random": f"random (mean of {RANDOM_SEEDS} seeds)",
    "uncertainty-only": "uncertainty only (weights 1, 0, 0)",
    "diversity-only": "diversity only (weights 0, 1, 0)",
    "combined": "combined (defaults 1, 1, 1)",
}


def test_the_fixture_is_fixed() -> None:
    made = synthesize()
    assert made == synthesize()
    errors = [key for key, one in made.truth.items() if one.error]
    burst = [key for key in errors if made.truth[key].sequence == BURST]
    every = _clusters(made, list(made.truth))
    assert (len(made.placed), len(errors), len(burst), len(every)) == (240, 30, 9, 14)


@pytest.mark.parametrize("size", SIZES)
def test_the_orderings_measure_as_recorded(size: int) -> None:
    assert evaluate(synthesize(), size) == MEASURED[size]


def test_the_documented_table_is_the_measured_one() -> None:
    page = DOC.read_text(encoding="utf-8")
    for name, label in LABELS.items():
        cells = [label]
        for size in SIZES:
            precision, coverage, effort, burst = MEASURED[size][name]
            cells += [f"{precision}", f"{coverage}", f"{effort}", f"{burst:g}"]
        assert "| " + " | ".join(cells) + " |" in page, label


@pytest.mark.parametrize("size", SIZES)
def test_the_combined_queue_trades_precision_for_coverage(size: int) -> None:
    measured = evaluate(synthesize(), size)
    combined, alone = measured["combined"], measured["uncertainty-only"]
    assert combined[1] > alone[1]
    assert combined[0] < alone[0]
    assert combined[3] < alone[3]
    assert combined[0] > measured["random"][0] and combined[1] > measured["random"][1]


def test_uncertainty_alone_spends_the_queue_on_one_repeated_mistake() -> None:
    made = synthesize()
    alone = queue_of(made, ORDERINGS["uncertainty-only"], 20)
    there = [key for key in alone if made.truth[key].sequence == BURST]
    assert (len(there), sum(made.truth[key].error for key in there)) == (12, 6)


def test_the_queue_is_the_same_in_any_input_order() -> None:
    made = synthesize()
    shuffled = list(made.placed)
    random.Random(SEED).shuffle(shuffled)
    again = Pool(tuple(shuffled), made.truth, made.vectors)
    assert queue_of(again, ReviewWeights(), 40) == queue_of(made, ReviewWeights(), 40)


def test_evidence_with_no_signal_falls_to_chance() -> None:
    made = synthesize()
    rng = random.Random(SEED + 1)
    keys = list(made.truth)
    flips = [made.truth[key].error for key in keys]
    rng.shuffle(flips)
    blind = Pool(
        made.placed,
        {
            key: Truth(error, made.truth[key].sequence)
            for key, error in zip(keys, flips, strict=True)
        },
        made.vectors,
    )
    precision = _numbers(blind, [score(blind, queue_of(blind, ORDERINGS["combined"], 40))], 40)[0]
    chance = MEASURED[40]["random"][0]
    assert abs(precision - chance) < 0.1
    real = _numbers(made, [score(made, queue_of(made, ORDERINGS["combined"], 40))], 40)[0]
    assert precision < real
