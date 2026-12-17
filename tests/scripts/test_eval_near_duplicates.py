"""The near-duplicate evaluation labels and counts pairs as it says, on a model-free baseline."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from scripts.eval_near_duplicates import images, label, markdown, run, score


def test_the_same_seed_draws_the_same_images_and_exact_is_the_base() -> None:
    first, again = images(0), images(0)

    assert first == again
    assert first["exact"] == first["base"]
    assert len({first[kind] for kind in ("base", "frame", "crop", "reencode", "sibling")}) == 5
    assert images(1)["base"] != first["base"]


def test_pairs_are_labeled_by_scene_and_sibling() -> None:
    assert label((0, "base"), (0, "crop")) == "positive"
    assert label((0, "frame"), (0, "sibling")) == "hard"
    assert label((0, "base"), (1, "base")) == "easy"


def test_precision_and_recall_count_what_was_predicted() -> None:
    base, crop, sibling, other = uuid4(), uuid4(), uuid4(), uuid4()
    truth = {base: (0, "base"), crop: (0, "crop"), sibling: (0, "sibling"), other: (1, "base")}

    found = score(truth, {frozenset((base, crop)), frozenset((base, sibling))})

    assert (found["positives"], found["hard_negatives"], found["easy_negatives"]) == (1, 2, 3)
    assert (found["true_positives"], found["false_positives_hard"]) == (1, 1)
    assert (found["precision"], found["recall"]) == (0.5, 1.0)
    assert found["recall_by_pair"] == {"base~crop": 1.0}


def test_a_run_over_a_real_workspace_scores_every_threshold(tmp_path: Path) -> None:
    outcome = run(3, (0.9, 0.99), 5, "pixels", "cpu", tmp_path)

    assert (outcome["images"], outcome["exact_deduplicated"]) == (15, 3)
    assert [row["threshold"] for row in outcome["rows"]] == [0.9, 0.99]
    for row in outcome["rows"]:
        assert (row["vectors"], row["positives"], row["hard_negatives"]) == (15, 18, 12)
        assert row["recall_by_pair"]["base~reencode"] == 1.0
    assert "| 0.99 |" in markdown(outcome)
    assert list(tmp_path.iterdir()) == []


def test_a_work_directory_that_does_not_exist_yet_is_made(tmp_path: Path) -> None:
    work = tmp_path / "not" / "yet"

    outcome = run(1, (0.99,), 2, "pixels", "cpu", work)

    assert outcome["images"] == 5 and work.is_dir() and list(work.iterdir()) == []
