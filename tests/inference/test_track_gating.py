"""A gated tracking run: recorded in its origin, embedded per asset, accepted like any run."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from tests.inference.test_track_proposals import Clip, car

from visionset.kernel.domain import (
    Asset,
    AssociationGating,
    AssociationParameters,
    BboxGeometry,
)
from visionset.kernel.services import TrackService

#: Loose enough that the fixture's repeated bytes at position 4, a step back, still link.
GATED = AssociationParameters(iou_threshold=0.3, gating=AssociationGating())


class Embedder:
    def __init__(self) -> None:
        self.asked: list[tuple[Asset, int]] = []

    def __call__(
        self, asset: Asset, content: bytes, boxes: Sequence[BboxGeometry]
    ) -> list[list[float]]:
        assert content
        self.asked.append((asset, len(boxes)))
        return [[1.0, 0.0] for _ in boxes]


@pytest.fixture
def clip(tmp_path: Path) -> Iterator[Clip]:
    made = Clip(tmp_path)
    made.answer({0: (car(0.0),), 1: (car(0.5),), 2: (car(1.0),), 3: (car(1.5),), 5: (car(2.5),)})
    yield made
    made.workspace.close()


def test_a_gated_run_records_its_rule_and_is_accepted(clip: Clip) -> None:
    plain = clip.propose()
    embedder = Embedder()

    gated = clip.propose(parameters=GATED, appearance=embedder)

    assert gated.origin.algorithm == "greedy_gated_v1"
    assert gated.origin.parameters == GATED
    (track,) = gated.tracks
    assert [f.position for f in track.frames] == [0, 1, 2, 3, 4, 5]
    assert [f.annotation_id for f in track.frames] == [
        f.annotation_id for f in plain.tracks[0].frames
    ]
    assert track.id != plain.tracks[0].id
    assert len(embedder.asked) == 5, "a repeated asset is embedded once"
    assert clip.propose(parameters=GATED, appearance=Embedder()) == gated
    accepted = TrackService(clip.workspace).accept_proposals(
        clip.job_id, gated.origin, gated.tracks
    )
    assert accepted.tracks[0].track.id == track.id


def test_an_ungated_run_never_asks_for_appearance(clip: Clip) -> None:
    embedder = Embedder()

    proposed = clip.propose(appearance=embedder)

    assert embedder.asked == []
    assert proposed == clip.propose()
    assert proposed.origin.algorithm == "greedy_iou_v1"


def test_an_embedder_answering_the_wrong_count_is_refused(clip: Clip) -> None:
    def short(asset: Asset, content: bytes, boxes: Sequence[BboxGeometry]) -> list[list[float]]:
        return []

    with pytest.raises(ValueError, match="0 embeddings for 1 boxes"):
        clip.propose(parameters=GATED, appearance=short)
