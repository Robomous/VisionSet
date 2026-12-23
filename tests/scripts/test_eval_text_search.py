"""The text-search evaluation draws, judges and scores as it says, without any model weights."""

from __future__ import annotations

import math
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from scripts.eval_text_search import (
    COLOURS,
    HEADER,
    Truth,
    chance,
    colour_share,
    combinations,
    dataset,
    judged,
    markdown,
    ndcg_at,
    run,
    score,
)

from visionset.inference.siglip_embedder import blob_reader
from visionset.kernel.domain import (
    AdmissionState,
    EmbeddingModel,
    EmbeddingResult,
    EmbeddingVector,
    TextEncoderPair,
)

QUERY = Truth("circle", "red", 2, "left")


def test_the_same_seed_draws_the_same_set_and_another_seed_another() -> None:
    bodies, truths, texts = dataset(1)
    again, _, _ = dataset(1)

    assert bodies == again
    assert dataset(1, seed=7)[0] != bodies
    assert len(bodies) == len(truths) == len(combinations()) == 72
    assert len(set(texts)) == 72
    assert "two red circles on the left" in texts
    assert "a yellow triangle on the right" in texts
    with Image.open(BytesIO(bodies[0])) as opened:
        assert opened.size == (224, 224)


def test_a_drawn_image_holds_its_colour_on_its_own_side_only() -> None:
    bodies, truths, _ = dataset(1)

    for body, truth in zip(bodies, truths, strict=True):
        with Image.open(BytesIO(body)) as opened:
            image = opened.convert("RGB")
        half = (0, 0, 112, 224) if truth.side == "right" else (112, 0, 224, 224)
        assert COLOURS[truth.colour] not in {
            pixel for pixel in image.crop(half).getcolors(65536) or ()
        }
        assert colour_share(body, COLOURS[truth.colour]) > 0.01


def test_relevance_is_the_query_s_combination_and_hard_negatives_differ_in_one_factor() -> None:
    _, truths, _ = dataset(2)

    relevant, hard = judged(truths, QUERY)

    assert {truths[at] for at in relevant} == {QUERY}
    assert len(relevant) == 2
    assert len(hard) == 2 * (3 + 2 + 2 + 1)
    assert Truth("circle", "blue", 2, "left") in {truths[at] for at in hard}
    assert Truth("circle", "red", 2, "right") in {truths[at] for at in hard}
    assert Truth("square", "blue", 2, "left") not in {truths[at] for at in hard}


def test_ndcg_counts_every_relevant_image_by_its_rank() -> None:
    assert ndcg_at([0, 1, 2], {0, 1}) == 1.0
    assert ndcg_at([2, 0, 1], {0, 1}) == pytest.approx(
        (1 / math.log2(3) + 1 / math.log2(4)) / (1 + 1 / math.log2(3))
    )
    assert ndcg_at([2, 3], {0}) == 0.0
    assert ndcg_at([*range(2, 12), 0], {0}) == 0.0


def test_a_perfect_ranking_scores_one_and_a_hard_negative_first_is_counted() -> None:
    truths = [QUERY, Truth("circle", "red", 2, "right"), Truth("square", "blue", 1, "left")]

    perfect = score([[0, 1, 2]], [QUERY], truths)
    swapped = score([[1, 0, 2]], [QUERY], truths)

    assert (perfect["recall@1"], perfect["ndcg@10"], perfect["hard_top1"]) == (1.0, 1.0, 0.0)
    assert (swapped["recall@1"], swapped["recall@5"], swapped["hard_top1"]) == (0.0, 1.0, 1.0)
    assert (swapped["colour"], swapped["shape"], swapped["count"], swapped["side"]) == (
        1.0,
        1.0,
        1.0,
        0.0,
    )


def test_chance_is_the_exact_expectation_of_a_random_ranking() -> None:
    _, truths, _ = dataset(2)
    queries = combinations()

    expected = chance(queries, truths)

    assert expected["recall@1"] == round(2 / 144, 4)
    assert expected["recall@10"] == round(1 - math.comb(142, 10) / math.comb(144, 10), 4)
    assert expected["hard_top1"] == round(16 / 144, 4)
    assert (expected["colour"], expected["shape"], expected["side"]) == (0.25, 0.3333, 0.5)


def test_the_pixel_floor_reads_the_colour_word_and_nothing_else(tmp_path: Path) -> None:
    outcome = run("pixels", 1, "cpu", tmp_path)

    assert (outcome["images"], outcome["queries"], outcome["prompt_template"]) == (72, 72, None)
    assert outcome["colour"] == 1.0
    assert outcome["recall@10"] < 1.0
    assert markdown(outcome).startswith("| pixels | 72 | 72 |")
    assert HEADER.splitlines()[0].count("|") == markdown(outcome).count("|")


IMAGE_MODEL = EmbeddingModel(model_id="test/colours", revision="0" * 40, preprocessing_hash="p")


class ColourEmbedder:
    """An image vector of its share of each named colour."""

    model = IMAGE_MODEL

    def __init__(self, read: Any) -> None:
        self.read = read

    def embed(self, request: Any) -> Iterator[EmbeddingResult]:
        for target in request.assets:
            body = self.read(target.content_hash)
            with Image.open(BytesIO(body)) as opened:
                image = opened.convert("RGB")
            pixels = {colour: count for count, colour in image.getcolors(65536) or ()}
            shares = [pixels.get(value, 0) + 1.0 for value in COLOURS.values()]
            yield EmbeddingResult(target.asset_key, EmbeddingVector.of(shares))


class ColourWordEncoder:
    """A text vector of one for the colour word it names."""

    pair = TextEncoderPair(
        text=IMAGE_MODEL.model_copy(update={"preprocessing_hash": "t"}),
        image=IMAGE_MODEL,
        admission=AdmissionState.ADMITTED,
    )

    def __init__(self) -> None:
        self.asked: list[str] = []

    def embed_text(self, text: str) -> EmbeddingVector:
        self.asked.append(text)
        return EmbeddingVector.of(float(name in text.split()) for name in COLOURS)


def test_the_sdk_path_ranks_every_query_through_a_text_search(tmp_path: Path) -> None:
    encoder = ColourWordEncoder()

    outcome = run(
        "siglip",
        1,
        "cpu",
        tmp_path,
        embedder=lambda workspace: ColourEmbedder(blob_reader(workspace)),
        encoder=lambda: encoder,
    )

    assert len(encoder.asked) == 72
    assert outcome["colour"] == 1.0
    assert outcome["recall@10"] < 1.0
    assert outcome["model"] == IMAGE_MODEL.model_dump(mode="json")
    assert outcome["text_model"]["preprocessing_hash"] == "t"
    assert list(tmp_path.iterdir()) == []
