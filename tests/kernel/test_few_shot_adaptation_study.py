"""The few-shot adaptation study of #1751: leakage-safe splits and a deterministic gate."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "eval_few_shot_adaptation.py"
_SPEC = importlib.util.spec_from_file_location("eval_few_shot_adaptation", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
study = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = study
_SPEC.loader.exec_module(study)


def test_a_group_is_wholly_on_one_side_and_every_class_is_on_both() -> None:
    data = study.synthetic(7)
    for seed in range(5):
        train, test = study.split_by_group(data, np.random.default_rng(seed))
        assert not set(data.groups[train]) & set(data.groups[test])
        assert set(data.labels[train]) == set(data.labels[test]) == set(range(data.classes))


def test_shots_come_one_per_group_before_any_group_gives_a_second() -> None:
    data = study.synthetic(7)
    train, _ = study.split_by_group(data, np.random.default_rng(1))
    rng = np.random.default_rng(2)
    shots = study.draw_shots(data, train, 3, rng)
    assert len(shots) == 3 * data.classes
    for label in range(data.classes):
        groups = data.groups[shots[data.labels[shots] == label]]
        assert len(set(groups)) == 3
    many = study.draw_shots(data, train, 100, rng)
    assert set(many) <= set(train)


def test_the_same_seed_gives_the_same_report_and_an_ordinary_split_inflates() -> None:
    data = study.synthetic(3)
    first = study.study(data, seed=5, repeats=3)
    second = study.study(data, seed=5, repeats=3)
    first.pop("_seconds")
    second.pop("_seconds")
    assert first == second
    assert first["leaky_gain"] > 0.1


def test_the_gate_needs_a_paired_gain_over_the_margin() -> None:
    data = study.synthetic(3)
    assert study.study(data, repeats=3, margin=1.0)["methods"]["adapter"]["verdict"] == "no_go"
    lax = study.study(data, repeats=3, margin=-1.0)["methods"]
    assert lax["adapter"]["verdict"] == "go"
    assert lax["prototype"]["verdict"] == "baseline"
    assert lax["adapter"]["trainable_parameters"] == (data.vectors.shape[1] + 1) * data.classes
    assert lax["knn1"]["trainable_parameters"] == 0


def test_fine_tuning_is_never_measured_and_its_licence_is_read_by_the_admission_rule() -> None:
    assert study.fine_tune(None, "apache-2.0")["license_verdict"] == "permitted"
    assert study.fine_tune(None, "gemma")["license_verdict"] == "restricted"
    one = study.fine_tune(1, None)
    assert (one["status"], one["verdict"], one["license_verdict"]) == (
        "not_measured",
        "no_go",
        "unknown",
    )


def test_real_vectors_are_read_from_named_arrays(tmp_path: Path) -> None:
    data = study.synthetic(1)
    good = tmp_path / "f.npz"
    np.savez(good, vectors=data.vectors, labels=data.labels + 10, groups=data.groups)
    assert study.load(good).classes == data.classes
    bad = tmp_path / "b.npz"
    np.savez(bad, vectors=data.vectors)
    with pytest.raises(SystemExit):
        study.load(bad)
