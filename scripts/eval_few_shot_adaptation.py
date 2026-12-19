"""Offline feasibility study: frozen embeddings against a light adapter, from a few labels.

On demand only: never wired into CI, and no training ever runs inside VisionSet. The question is
whether a few reviewed examples per class are better used by a **frozen** comparison (what the
class example bank does) or by a **light adapter** fitted on the same frozen vectors, and whether
fine-tuning the backbone is worth opening at all. Every method sees exactly the same shots.

- ``prototype``: the normalised mean of a class's shots, cosine to it. Frozen; nothing is fitted.
- ``knn1``: the cosine-nearest shot. Frozen.
- ``adapter``: a softmax regression on the frozen, L2-normalised vectors, fitted by full-batch
  gradient descent with a fixed step count, learning rate and ridge penalty. Deterministic.
- ``fine_tune``: never run. It is reported ``not_measured`` with the reason and, when the backbone
  size is given, the share of parameters it would train.

**Leakage-safe splits.** Examples carry a group id (a sequence or a source). A group is wholly in
training or wholly in test, every class keeps at least one group on each side, and a class's shots
are drawn one per group first, so near-duplicate frames of one sequence are not three shots. The
same study is also run under an ordinary random split of examples, and the accuracy it inflates
by is reported as ``leaky_gain`` for the frozen ``knn1``: the number that says why the group
split is the one that counts.

**Gate.** A method other than the frozen baseline is ``go`` only when, at some shot count, its
accuracy beats ``prototype`` on the same splits by more than ``--margin`` with the lower end of a
95% interval over the paired differences above zero. Otherwise it is ``no_go``. The recommendation
never starts training or deploys anything; ``go`` means "worth offering as an explicit, opt-in
action with its own evidence".

Data is synthetic by default and drawn from ``--seed``. ``--features FILE.npz`` measures real
vectors instead: arrays ``vectors`` (n, d), ``labels`` (n,) and ``groups`` (n,), exported by the
caller from their own embeddings; nothing is downloaded. ``--license`` is read with the kernel's
own admission rule::

    python scripts/eval_few_shot_adaptation.py [--seed 1751] [--features f.npz] \
        [--license apache-2.0] [--backbone-params 86000000] [--out study.json]
"""

from __future__ import annotations

import argparse
import json
import math
import resource
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SEED = 1751
SHOTS = (1, 3, 5, 10)
REPEATS = 20
MARGIN = 0.02
STEPS = 200
LEARNING_RATE = 2.0
RIDGE = 1e-3
TEST_GROUP_FRACTION = 0.4
Fit = Callable[[np.ndarray, np.ndarray, int], Callable[[np.ndarray], np.ndarray]]


@dataclass(frozen=True)
class Data:
    vectors: np.ndarray
    labels: np.ndarray
    groups: np.ndarray

    @property
    def classes(self) -> int:
        return int(self.labels.max()) + 1


def synthetic(
    seed: int,
    *,
    classes: int = 6,
    groups_per_class: int = 8,
    per_group: int = 6,
    dim: int = 32,
    separation: float = 0.5,
    group_shift: float = 0.8,
    noise: float = 0.6,
) -> Data:
    """Class centres plus a shift a whole group shares, so its frames are near-duplicates."""
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(classes, dim))
    centres /= np.linalg.norm(centres, axis=1, keepdims=True)
    vectors, labels, groups = [], [], []
    group = 0
    for label in range(classes):
        for _ in range(groups_per_class):
            shift = rng.normal(size=dim) * group_shift / math.sqrt(dim)
            for _ in range(per_group):
                vectors.append(
                    separation * centres[label]
                    + shift
                    + rng.normal(size=dim) * noise / math.sqrt(dim)
                )
                labels.append(label)
                groups.append(group)
            group += 1
    return Data(np.array(vectors), np.array(labels), np.array(groups))


def load(path: Path) -> Data:
    arrays = np.load(path)
    for name in ("vectors", "labels", "groups"):
        if name not in arrays:
            raise SystemExit(f"{path} has no array {name!r}")
    labels = np.unique(arrays["labels"], return_inverse=True)[1]
    return Data(np.asarray(arrays["vectors"], dtype=float), labels, np.asarray(arrays["groups"]))


def _unit(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-12)


def fit_prototype(x: np.ndarray, y: np.ndarray, classes: int):
    prototypes = _unit(np.array([_unit(x[y == c]).mean(axis=0) for c in range(classes)]))
    return lambda q: _unit(q) @ prototypes.T


def fit_knn1(x: np.ndarray, y: np.ndarray, classes: int):
    shots, labels = _unit(x), y

    def scores(q: np.ndarray) -> np.ndarray:
        similarity = _unit(q) @ shots.T
        out = np.full((len(q), classes), -np.inf)
        for c in range(classes):
            out[:, c] = similarity[:, labels == c].max(axis=1)
        return out

    return scores


def fit_adapter(x: np.ndarray, y: np.ndarray, classes: int):
    features = _unit(x)
    weights = np.zeros((features.shape[1], classes))
    bias = np.zeros(classes)
    onehot = np.eye(classes)[y]
    for _ in range(STEPS):
        logits = features @ weights + bias
        logits -= logits.max(axis=1, keepdims=True)
        probabilities = np.exp(logits)
        probabilities /= probabilities.sum(axis=1, keepdims=True)
        error = (probabilities - onehot) / len(features)
        weights -= LEARNING_RATE * (features.T @ error + RIDGE * weights)
        bias -= LEARNING_RATE * error.sum(axis=0)
    return lambda q: _unit(q) @ weights + bias


METHODS: dict[str, Fit] = {"prototype": fit_prototype, "knn1": fit_knn1, "adapter": fit_adapter}


def split_by_group(data: Data, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Train and test example indices with no group on both sides and every class on both."""
    train_groups: list[int] = []
    test_groups: list[int] = []
    for label in range(data.classes):
        groups = rng.permutation(np.unique(data.groups[data.labels == label]))
        cut = min(max(1, round(len(groups) * TEST_GROUP_FRACTION)), len(groups) - 1)
        test_groups += groups[:cut].tolist()
        train_groups += groups[cut:].tolist()
    train = np.flatnonzero(np.isin(data.groups, train_groups))
    test = np.flatnonzero(np.isin(data.groups, test_groups))
    return train, test


def draw_shots(data: Data, train: np.ndarray, shots: int, rng: np.random.Generator) -> np.ndarray:
    """``shots`` examples per class, one per group before any group gives a second."""
    chosen: list[int] = []
    for label in range(data.classes):
        pool = train[data.labels[train] == label]
        by_group: dict[Any, list[int]] = {}
        for index in rng.permutation(pool):
            by_group.setdefault(data.groups[index], []).append(int(index))
        ordered = list(by_group.values())
        taken: list[int] = []
        depth = 0
        while len(taken) < shots and any(len(one) > depth for one in ordered):
            for one in rng.permutation(len(ordered)):
                if len(ordered[one]) > depth and len(taken) < shots:
                    taken.append(ordered[one][depth])
            depth += 1
        chosen += taken
    return np.array(chosen)


def measure(truth: np.ndarray, predicted: np.ndarray, classes: int) -> tuple[float, float]:
    accuracy = float((truth == predicted).mean())
    f1 = []
    for c in range(classes):
        tp = float(((predicted == c) & (truth == c)).sum())
        fp = float(((predicted == c) & (truth != c)).sum())
        fn = float(((predicted != c) & (truth == c)).sum())
        f1.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return accuracy, float(np.mean(f1))


def interval(values: Sequence[float]) -> tuple[float, float]:
    """Mean and the half-width of a normal 95% interval over the repeats."""
    array = np.asarray(values, dtype=float)
    half = 1.96 * float(array.std(ddof=1)) / math.sqrt(len(array)) if len(array) > 1 else 0.0
    return float(array.mean()), half


def study(data: Data, seed: int = SEED, repeats: int = REPEATS, margin: float = MARGIN) -> dict:
    scores: dict[str, dict[int, list[tuple[float, float]]]] = {
        m: {s: [] for s in SHOTS} for m in METHODS
    }
    seconds: dict[str, float] = dict.fromkeys(METHODS, 0.0)
    leaky: list[float] = []
    for repeat in range(repeats):
        rng = np.random.default_rng([seed, repeat])
        train, test = split_by_group(data, rng)
        for shots in SHOTS:
            chosen = draw_shots(data, train, shots, rng)
            for name, fit in METHODS.items():
                started = time.perf_counter()
                model = fit(data.vectors[chosen], data.labels[chosen], data.classes)
                seconds[name] += time.perf_counter() - started
                predicted = model(data.vectors[test]).argmax(axis=1)
                scores[name][shots].append(measure(data.labels[test], predicted, data.classes))
        shuffled = rng.permutation(len(data.labels))
        cut = len(shuffled) // 2
        near_train, near_test = shuffled[:cut], shuffled[cut:]
        chosen = draw_shots(data, near_train, SHOTS[-1], rng)
        model = fit_knn1(data.vectors[chosen], data.labels[chosen], data.classes)
        leaky.append(
            measure(
                data.labels[near_test], model(data.vectors[near_test]).argmax(axis=1), data.classes
            )[0]
            - scores["knn1"][SHOTS[-1]][-1][0]
        )

    report: dict[str, Any] = {"seed": seed, "repeats": repeats, "margin": margin, "methods": {}}
    for name in METHODS:
        rows = []
        for shots in SHOTS:
            accuracy = interval([one[0] for one in scores[name][shots]])
            f1 = interval([one[1] for one in scores[name][shots]])
            row: dict[str, Any] = {
                "shots_per_class": shots,
                "labels": shots * data.classes,
                "accuracy": round(accuracy[0], 4),
                "accuracy_ci95": round(accuracy[1], 4),
                "macro_f1": round(f1[0], 4),
            }
            if name != "prototype":
                paired = [
                    a[0] - b[0]
                    for a, b in zip(scores[name][shots], scores["prototype"][shots], strict=True)
                ]
                mean, half = interval(paired)
                row["gain_over_prototype"] = round(mean, 4)
                row["gain_ci95"] = round(half, 4)
                row["beats_baseline"] = bool(mean - half > margin)
            rows.append(row)
        report["methods"][name] = {
            "rows": rows,
            "trainable_parameters": (
                0 if name != "adapter" else (data.vectors.shape[1] + 1) * data.classes
            ),
            "fitted": name == "adapter",
            "verdict": (
                "baseline"
                if name == "prototype"
                else "go"
                if any(row["beats_baseline"] for row in rows)
                else "no_go"
            ),
        }
    report["leaky_gain"] = round(float(np.mean(leaky)), 4)
    report["_seconds"] = {name: round(value, 4) for name, value in seconds.items()}
    return report


def fine_tune(backbone_parameters: int | None, license: str | None) -> dict[str, Any]:
    sys.path.insert(0, str(REPO_ROOT / "src"))
    from visionset.kernel.domain.admission import license_verdict

    return {
        "status": "not_measured",
        "reason": "needs backbone weights and a training runtime; nothing here trains",
        "verdict": "no_go",
        "license": license,
        "license_verdict": license_verdict(license).value,
        "backbone_parameters": backbone_parameters,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--repeats", type=int, default=REPEATS)
    parser.add_argument("--margin", type=float, default=MARGIN)
    parser.add_argument("--features", type=Path)
    parser.add_argument("--license")
    parser.add_argument("--backbone-params", type=int)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = load(args.features) if args.features else synthetic(args.seed)
    report = study(data, args.seed, args.repeats, args.margin)
    report["fine_tune"] = fine_tune(args.backbone_params, args.license)
    report["_peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    text = json.dumps(report, indent=2, sort_keys=True)
    if args.out:
        args.out.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
