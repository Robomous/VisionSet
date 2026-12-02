"""Publishing with a split grouped by sequence, over frames a real video import committed."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.fixtures.video_decoder import FakeDecoder
from tests.kernel.test_release_tracks import Releasing

from visionset.kernel import SequenceSplitRefused
from visionset.kernel.domain import (
    SEQUENCE_SPLIT_MANIFEST_VERSION,
    CountedRange,
    SplitGrouping,
    SplitRecipe,
    canonical_bytes,
)
from visionset.kernel.services import VideoIngestService

BLOCKED = SplitRecipe(
    train=0.6, val=0.2, test=0.2, seed=1, group_by=SplitGrouping.SEQUENCE, block_size=5
)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Releasing]:
    made = Releasing(tmp_path)
    yield made
    made.workspace.close()


def _settled_clip(world: Releasing, frames: int) -> None:
    clip = world.clip(range(frames))
    (job,) = world.working(clip.batch_id)
    world.settle(job, clip.batch_id)


def test_a_sequence_split_freezes_each_frame_s_clip_position(world: Releasing) -> None:
    _settled_clip(world, 30)
    release = world.releases.publish(world.dataset_id, "v1", split=BLOCKED)
    manifest = world.releases.manifest(release.id)

    assert manifest.manifest_version == SEQUENCE_SPLIT_MANIFEST_VERSION
    assert manifest.split == BLOCKED
    positions = sorted(frame.position for asset in manifest.assets for frame in asset.clip_frames)
    assert positions == list(range(30))


def test_the_published_folds_cross_only_at_block_boundaries(world: Releasing) -> None:
    _settled_clip(world, 30)
    release = world.releases.publish(world.dataset_id, "v1", split=BLOCKED)
    manifest = world.releases.manifest(release.id)
    folds = world.releases.assignment(release.id)
    fold_of = {
        asset_id: name
        for name, members in (("train", folds.train), ("val", folds.val), ("test", folds.test))
        for asset_id in members
    }
    by_position = {
        frame.position: fold_of[asset.asset_id]
        for asset in manifest.assets
        for frame in asset.clip_frames
    }
    crossings = [p for p in range(1, 30) if by_position[p] != by_position[p - 1]]

    assert crossings and all(position % 5 == 0 for position in crossings)
    assert {"train", "val", "test"} == set(by_position.values())


def test_any_other_recipe_keeps_the_manifest_it_had(world: Releasing) -> None:
    _settled_clip(world, 6)
    plain = SplitRecipe(train=0.5, val=0.5, test=0.0)
    manifest = world.releases.manifest(
        world.releases.publish(world.dataset_id, "v1", split=plain).id
    )

    assert manifest.manifest_version < SEQUENCE_SPLIT_MANIFEST_VERSION
    assert "clip_frames" not in canonical_bytes(manifest).decode()


def test_a_clip_too_short_for_its_blocks_is_refused_and_nothing_is_published(
    world: Releasing,
) -> None:
    _settled_clip(world, 4)

    with pytest.raises(SequenceSplitRefused, match="empty"):
        world.releases.publish(world.dataset_id, "v1", split=BLOCKED)
    assert world.releases.list(world.dataset_id) == []


def test_the_split_report_counts_the_boundaries_it_published(world: Releasing) -> None:
    _settled_clip(world, 30)
    release = world.releases.publish(world.dataset_id, "v1", split=BLOCKED)
    report = world.releases.split_report(release.id)
    codes = {warning.code for warning in report.warnings}

    assert "sequence_boundaries" in codes
    assert report.train.groups + report.val.groups + report.test.groups == 6
    assert json.loads(report.model_dump_json())["recipe"]["block_size"] == 5


def test_a_counted_clip_splits_on_positions_that_keep_its_gaps_in_time_order(
    world: Releasing, tmp_path: Path
) -> None:
    clip = tmp_path / "drive.mp4"
    clip.write_bytes(b"not read by the fake")
    ingested = VideoIngestService(world.workspace, FakeDecoder()).ingest(
        world.project.id,
        clip,
        counts=[
            CountedRange(start_seconds=0.0, end_seconds=2.0, count=8),
            CountedRange(start_seconds=4.0, end_seconds=6.0, count=4),
        ],
    )
    assert ingested.batch_id is not None
    (job,) = world.working(ingested.batch_id)
    world.settle(job, ingested.batch_id)
    blocked = BLOCKED.model_copy(update={"block_size": 2})

    release = world.releases.publish(world.dataset_id, "v1", split=blocked)
    frames = sorted(
        (frame.position, frame.timestamp)
        for asset in world.releases.manifest(release.id).assets
        for frame in asset.clip_frames
    )

    assert [position for position, _ in frames] == [*range(8), 16, 17, 18, 19]
    timestamps = [timestamp for _, timestamp in frames]
    assert timestamps == sorted(timestamps)
    assert world.releases.split_report(release.id).train.groups > 0
