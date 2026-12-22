"""The SAM 2.1 parts that need no exported graph: bank assembly, and the gates themselves."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

np = pytest.importorskip("numpy")

from scripts.browser_models.sam21 import export, fixture, host_loop, parity  # noqa: E402


def test_the_clip_is_the_one_the_tolerances_were_measured_on() -> None:
    present, leaving = fixture.clips()
    assert len(present) == len(leaving) == fixture.NUM_FRAMES
    assert [i for i, frame in enumerate(leaving) if not frame.mask.any()] == [4, 5, 6, 7]


def test_the_bank_grows_with_the_frames_that_exist() -> None:
    frames, slots = host_loop.select_memories(1, 0, [])
    assert (frames, slots.tolist()) == ([0], [0])

    frames, slots = host_loop.select_memories(3, 0, [1, 2])
    assert (frames, slots.tolist()) == ([0, 1, 2], [0, 5, 6])


def test_the_bank_keeps_the_seed_and_the_six_nearest_frames() -> None:
    frames, slots = host_loop.select_memories(11, 0, range(1, 11))
    assert frames == [0, 5, 6, 7, 8, 9, 10]
    assert slots.tolist() == [0, 1, 2, 3, 4, 5, 6]


def test_the_bank_measures_distance_backwards_too() -> None:
    frames, slots = host_loop.select_memories(8, 11, [10, 9])
    assert (frames, slots.tolist()) == ([11, 10, 9], [0, 5, 6])


def test_pointer_offsets_are_scaled_by_the_clip_length_up_to_sixteen() -> None:
    frames, offsets = host_loop.select_pointers(3, 0, [1, 2], num_frames=12)
    assert frames == [0, 2, 1]
    assert offsets == pytest.approx([3 / 11, 1 / 11, 2 / 11])

    frames, offsets = host_loop.select_pointers(40, 0, range(1, 40), num_frames=100)
    assert frames == [0, *range(39, 24, -1)]
    assert offsets[0] == pytest.approx(40 / 15)
    assert offsets[-1] == pytest.approx(1.0)


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"mask": np.zeros((1024, 1024), dtype=bool)},
        {"points": ((1.0, 2.0),), "labels": (1, 0)},
        {"mask": np.ones((1024, 1024), dtype=bool), "points": ((1.0, 2.0),), "labels": (1,)},
    ],
    ids=["nothing", "empty mask", "label count", "both kinds"],
)
def test_a_seed_that_names_no_single_object_is_refused(arguments: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        host_loop.Seed(**arguments)


def _passing_comparison() -> dict[str, Any]:
    return {
        "max_abs_diff": dict.fromkeys(parity.SEQUENCE_TOLERANCES, 0.0),
        "lowest_frame_iou": 1.0,
        "fewest_lit_pixels": parity.MASK_PIXELS_MINIMUM,
        "absent_frames_upstream": [],
        "absent_frames": [],
    }


def test_every_sequence_gate_can_fail() -> None:
    assert parity.sequence_gate_failures("case", _passing_comparison()) == []

    for output, tolerance in parity.SEQUENCE_TOLERANCES.items():
        for bad in (tolerance * 1.01, float("nan")):
            comparison = _passing_comparison()
            comparison["max_abs_diff"][output] = bad
            (failure,) = parity.sequence_gate_failures("case", comparison)
            assert output in failure

    for key, bad in (
        ("lowest_frame_iou", 0.989),
        ("fewest_lit_pixels", parity.MASK_PIXELS_MINIMUM - 1),
        ("absent_frames_upstream", [4]),
        ("absent_frames", [4]),
    ):
        assert len(parity.sequence_gate_failures("case", _passing_comparison() | {key: bad})) == 1


def test_an_absent_object_is_compared_by_score_and_not_by_overlap() -> None:
    def result(score: float) -> host_loop.FrameResult:
        mask = np.full((1, 1, 256, 256), 1.0 if score > 0 else -1024.0, np.float32)
        return host_loop.FrameResult(mask, np.zeros(1), np.array([[score]]), np.zeros(1))

    leaves = {0: result(5.0), 1: result(-5.0)}
    comparison = parity.compare_sequences(leaves, leaves)
    assert parity.sequence_gate_failures("case", comparison, [1]) == []
    assert len(parity.sequence_gate_failures("case", comparison)) == 2

    stays = {0: result(5.0), 1: result(5.0)}
    failures = parity.sequence_gate_failures("case", parity.compare_sequences(leaves, stays), [1])
    assert any("absent_frames []" in failure for failure in failures)


def test_every_graph_output_is_gated_and_a_missing_one_fails() -> None:
    declared = {graph.name: {t.name for t in graph.outputs} for graph in export.GRAPHS}
    assert {name: set(outputs) for name, outputs in parity.GRAPH_TOLERANCES.items()} == declared

    exact = {name: dict.fromkeys(outputs, 0.0) for name, outputs in declared.items()}
    assert parity.graph_gate_failures(exact) == []
    exact["memory_encoder"]["memory_features"] = float("nan")
    del exact["mask_decoder"]["iou_prediction"]
    assert len(parity.graph_gate_failures(exact)) == 2


def test_a_nan_in_one_frame_reaches_the_comparison() -> None:
    def results(first: float) -> dict[int, host_loop.FrameResult]:
        return {
            frame: host_loop.FrameResult(*(np.full((1, 1), value, np.float32) for _ in range(4)))
            for frame, value in ((0, first), (1, 1.0))
        }

    comparison = parity.compare_sequences(results(1.0), results(float("nan")))
    assert len(parity.sequence_gate_failures("case", comparison)) >= 4


def test_only_a_passing_run_leaves_a_reference(tmp_path: Path) -> None:
    (tmp_path / "build-report.json").write_text("{}")
    result = {
        "clip_sha256": "x",
        "graphs": {},
        "cases": [],
        "reference_cases": [],
        "gate_failures": [],
    }

    def status() -> str:
        return json.loads((tmp_path / "build-report.json").read_text())["parity"]["status"]

    parity.write_results(tmp_path, result)
    assert status() == "pass"
    assert (tmp_path / "reference.json").exists()

    parity.withdraw_results(tmp_path)
    assert status() == "incomplete"
    assert not (tmp_path / "reference.json").exists()

    parity.write_results(tmp_path, result | {"gate_failures": ["broken"]})
    assert status() == "fail"
    assert not (tmp_path / "reference.json").exists()


def test_a_checkpoint_that_is_not_the_pinned_one_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkpoint = tmp_path / "model.pt"
    checkpoint.write_bytes(b"other")
    with pytest.raises(RuntimeError, match="size mismatch"):
        export.verify_checkpoint(checkpoint)
    monkeypatch.setattr(export, "CHECKPOINT_SIZE_BYTES", 5)
    with pytest.raises(RuntimeError, match="sha256 mismatch"):
        export.verify_checkpoint(checkpoint)
