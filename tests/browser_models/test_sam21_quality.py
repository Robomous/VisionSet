"""The gates of the browser-against-server comparison, on masks that need no graph or browser."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("torch")

from scripts.browser_models.sam21 import export, quality  # noqa: E402

from scripts import verify_real_propagation as admission  # noqa: E402

Runs = dict[str, dict[str, list[Any]]]


@pytest.fixture(scope="module")
def truth() -> dict[str, dict[str, list[Any]]]:
    return {name: admission.fixture(name == "occluder")[1] for name in admission.SCENARIOS}


def _perfect(truth: dict[str, dict[str, list[Any]]]) -> Runs:
    return {
        scenario: {name: list(truth[scenario][s]) for name, (s, _, _) in admission.SEEDS.items()}
        for scenario in admission.SCENARIOS
    }


def _judge(run: Runs, server: Runs, truth: Any) -> list[str]:
    comparison = quality.compare(run, server, truth)
    return quality.gate_failures(
        [comparison] * quality.RUNS, quality.differing_pixels(run, run), non_finite=0
    )


def test_a_run_that_matches_everything_passes(truth: Any) -> None:
    assert _judge(_perfect(truth), _perfect(truth), truth) == []


def test_two_empty_masks_agree_and_one_does_not(truth: Any) -> None:
    ours, server = _perfect(truth), _perfect(truth)
    empty = np.zeros_like(server["occluder"]["square@8"][0])
    ours["occluder"]["square@8"][0] = empty
    scores = quality.compare(ours, server, truth)["occluder"]["square@8"]
    assert (scores["server_agreement"][0], scores["server_mask_iou"][0]) == (0.0, 0.0)
    assert scores["both_empty_frames"] == []

    server["occluder"]["square@8"][0] = empty
    scores = quality.compare(ours, server, truth)["occluder"]["square@8"]
    assert (scores["server_agreement"][0], scores["server_mask_iou"][0]) == (1.0, 1.0)
    assert scores["both_empty_frames"] == [0]


def test_the_summary_also_averages_without_the_frames_both_left_empty(truth: Any) -> None:
    ours, server = _perfect(truth), _perfect(truth)
    name = "square@8"
    empty = np.zeros_like(ours["occluder"][name][0])
    ours["occluder"][name][0] = server["occluder"][name][0] = empty
    ours["occluder"][name][1] = empty
    one = quality.summary(quality.compare(ours, server, truth))["occluder"][name]
    assert one["both_empty_frames"] == 1
    assert one["server_agreement"]["mean"] == pytest.approx(15 / 16, abs=1e-4)
    assert one["server_agreement_not_empty"]["mean"] == pytest.approx(14 / 15, abs=1e-4)


def test_a_mask_that_is_not_its_own_logits_lifted_is_counted() -> None:
    size = (admission.HEIGHT, admission.WIDTH)
    logits = {"motion": {"square@8": [np.full((256, 256), 3.0, np.float32), None]}}
    lit = {"motion": {"square@8": [np.ones(size, bool), None]}}
    assert quality.lift_differing_pixels(lit, logits) == 0
    lit["motion"]["square@8"][0][0, :5] = False
    assert quality.lift_differing_pixels(lit, logits) == 5


def test_a_box_seed_is_judged_as_boxes_and_its_mask_recorded(truth: Any) -> None:
    ours, server = _perfect(truth), _perfect(truth)
    x0, y0, x1, y1 = (int(v) for v in admission.box_of(server["motion"]["ellipse@8"][3]))
    filled = np.zeros_like(server["motion"]["ellipse@8"][3])
    filled[y0:y1, x0:x1] = True
    ours["motion"]["ellipse@8"][3] = filled
    scores = quality.compare(ours, server, truth)["motion"]["ellipse@8"]
    assert scores["server_agreement"][3] == 1.0
    assert scores["server_mask_iou"][3] < 0.9


def test_a_missing_frame_object_or_scenario_fails(truth: Any) -> None:
    for remove in (
        lambda run: run["motion"]["ellipse@0"].pop(),
        lambda run: run["motion"]["ellipse@0"].__setitem__(4, None),
        lambda run: run["occluder"].pop("square@8"),
        lambda run: run.pop("occluder"),
    ):
        ours = _perfect(truth)
        remove(ours)
        failures = _judge(ours, _perfect(truth), truth)
        assert any("not every frame was answered" in one for one in failures)
        assert any("not identical" in one for one in failures)


def _comparison() -> dict[str, Any]:
    frames = admission.FRAMES
    return {
        scenario: {
            name: {
                "seed_frame": seed,
                "truth_iou": [1.0] * frames,
                "server_agreement": [1.0] * frames,
            }
            for name, (_, seed, _) in admission.SEEDS.items()
        }
        for scenario in admission.SCENARIOS
    }


def _failures(comparison: dict[str, Any]) -> list[str]:
    return quality.gate_failures([_comparison(), comparison], 0, 0)


@pytest.mark.parametrize("name", admission.SEEDS)
@pytest.mark.parametrize("scenario", admission.SCENARIOS)
def test_every_score_gate_can_fail(scenario: str, name: str) -> None:
    assert _failures(_comparison()) == []
    seed = admission.SEEDS[name][1]
    other = (seed + 1) % admission.FRAMES

    for bad in (0.0, float("nan")):
        comparison = _comparison()
        comparison[scenario][name]["server_agreement"][seed] = bad
        assert any("seeded-frame agreement" in one for one in _failures(comparison))

        comparison = _comparison()
        comparison[scenario][name]["server_agreement"][other] = bad
        (failure,) = _failures(comparison)
        assert failure.startswith(f"run 2, {scenario}, {name}: mean server agreement")

    comparison = _comparison()
    comparison[scenario][name]["truth_iou"] = [admission.MEAN_IOU - 0.01] * admission.FRAMES
    low_mean = _failures(comparison)
    comparison = _comparison()
    comparison[scenario][name]["truth_iou"][other] = admission.MIN_IOU - 0.01
    low_frame = _failures(comparison)
    comparison = _comparison()
    comparison[scenario][name]["truth_iou"][other] = float("nan")
    not_a_number = _failures(comparison)
    if scenario == "motion":
        assert len(low_mean) == 1 and "mean IoU" in low_mean[0]
        assert len(low_frame) == 1 and "a frame IoU" in low_frame[0]
        assert len(not_a_number) == 2
    else:
        assert low_mean == low_frame == not_a_number == []


def test_the_run_gates_can_fail() -> None:
    both = [_comparison(), _comparison()]
    assert quality.gate_failures(both, 0, 0) == []
    for arguments, expected in (
        ((both[:1], 0, 0), "1 of 2 runs"),
        ((both, 1, 0), "not identical"),
        ((both, None, 0), "not identical"),
        ((both, 0, 1), "non-finite"),
        ((both, 0, None), "non-finite"),
        (([_comparison(), {}], 0, 0), "never compared"),
    ):
        assert any(expected in one for one in quality.gate_failures(*arguments)), expected


def test_graphs_that_are_not_vouched_for_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hashes = {"graph.onnx": {"size_bytes": 1, "sha256": "a"}}
    monkeypatch.setattr(export, "artifact_hashes", lambda _: hashes)
    with pytest.raises(SystemExit, match="missing"):
        quality.verified_graphs(tmp_path)
    for status, artifacts, expected in (
        ("fail", hashes, "not passed"),
        ("incomplete", hashes, "not passed"),
        ("pass", {}, "does not describe"),
    ):
        report = {"parity": {"status": status}, "artifacts": artifacts}
        (tmp_path / "build-report.json").write_text(json.dumps(report))
        with pytest.raises(SystemExit, match=expected):
            quality.verified_graphs(tmp_path)
    report = {"parity": {"status": "pass"}, "artifacts": hashes}
    (tmp_path / "build-report.json").write_text(json.dumps(report))
    assert quality.verified_graphs(tmp_path) == report
