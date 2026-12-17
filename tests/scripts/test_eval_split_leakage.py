"""The split-leakage evaluation labels and counts pairs as it says, on a model-free baseline."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from scripts.eval_split_leakage import images, label, markdown, run, score


def test_the_same_seed_draws_the_same_images_and_each_is_distinct() -> None:
    first, again = images(0, 3), images(0, 3)

    assert first == again
    assert sorted(first) == ["crop", "frame-0", "frame-1", "frame-2", "reencode", "sibling"]
    assert len(set(first.values())) == 6
    assert images(1, 3)["frame-0"] != first["frame-0"]


def test_pairs_are_labeled_by_scene_and_sibling() -> None:
    assert label((0, "frame-0"), (0, "crop")) == "leak"
    assert label((0, "frame-1"), (0, "sibling")) == "hard"
    assert label((0, "frame-0"), (1, "frame-0")) == "easy"


def test_only_pairs_across_folds_are_judged() -> None:
    a, b, c, s = uuid4(), uuid4(), uuid4(), uuid4()
    truth = {a: (0, "frame-0"), b: (0, "frame-1"), c: (0, "crop"), s: (0, "sibling")}
    folds = {a: "train", b: "train", c: "val", s: "test"}

    found = score(truth, folds, {frozenset((a, c)), frozenset((c, s))})

    assert (found["leaks"], found["hard_negatives"], found["easy_negatives"]) == (2, 3, 0)
    assert (found["true_positives"], found["false_positives_hard"]) == (1, 1)
    assert (found["precision"], found["recall"], found["asset_recall"]) == (0.5, 0.5, 0.6667)
    assert found["recall_by_pair"] == {"crop~frame": 0.5}


def test_a_run_over_a_real_release_scores_every_threshold(tmp_path: Path) -> None:
    outcome = run(3, 3, (0.9, 0.99), 5, "pixels", "cpu", tmp_path)
    again = run(3, 3, (0.9, 0.99), 5, "pixels", "cpu", tmp_path)

    assert outcome["images"] == 18 and sum(outcome["folds"].values()) == 18
    assert [row["threshold"] for row in outcome["rows"]] == [0.9, 0.99]

    def timeless(rows: list[dict[str, object]]) -> list[dict[str, object]]:
        return [{k: v for k, v in row.items() if k != "report_s"} for row in rows]

    assert timeless(outcome["rows"]) == timeless(again["rows"])
    for row in outcome["rows"]:
        assert row["near_duplicate_status"] == "computed" and row["vectors"] == 18
        assert row["false_positives_easy"] == 0
    assert "| 0.99 |" in markdown(outcome)
    assert list(tmp_path.iterdir()) == []


def test_without_an_embedder_only_sequences_are_evidence(tmp_path: Path) -> None:
    outcome = run(2, 4, (0.95,), 5, "none", "cpu", tmp_path)

    (row,) = outcome["rows"]
    assert outcome["model"] is None
    assert (row["near_duplicate_status"], row["near_duplicate"]) == ("model_absent", 0)
    assert row["precision"] in (1.0, None)
    assert row["findings"] == row["shared_sequence"]
