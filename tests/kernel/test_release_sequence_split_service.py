"""Publishing with a split grouped by sequence, over frames a real video import committed."""

from __future__ import annotations

import json
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.video_decoder import FakeDecoder
from tests.kernel.test_release_tracks import Releasing

from visionset.kernel import CurationViewSpecInvalid, SequenceSplitRefused
from visionset.kernel.domain import (
    SEQUENCE_SPLIT_MANIFEST_VERSION,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    CountedRange,
    CurationViewSpec,
    Release,
    SharedSequenceStatus,
    SplitGrouping,
    SplitLeakageQuery,
    SplitLeakageReport,
    SplitRecipe,
    canonical_bytes,
)
from visionset.kernel.error_codes import error_detail
from visionset.kernel.services import (
    CurationViewService,
    QualityService,
    SourceService,
    VideoIngestService,
)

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


def _leakage(world: Releasing, release: Release) -> SplitLeakageReport:
    scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
    return QualityService(world.workspace).assess_split_leakage(
        world.project.id, SplitLeakageQuery(scope=scope)
    )


def test_an_ungrouped_split_of_a_clip_reports_the_neighbours_it_cut_apart(
    world: Releasing,
) -> None:
    clip = world.clip(range(30))
    (job,) = world.working(clip.batch_id)
    world.settle(job, clip.batch_id)
    plain = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=1)
    release = world.releases.publish(world.dataset_id, "v1", split=plain)
    folds = world.releases.assignment(release.id)
    fold_of = {
        asset_id: name
        for name, members in (("train", folds.train), ("val", folds.val), ("test", folds.test))
        for asset_id in members
    }
    held = sorted(
        SourceService(world.workspace).occurrences(clip.source_id), key=lambda one: one.position
    )
    crossings = sum(
        fold_of[before.asset_id] != fold_of[after.asset_id] for before, after in pairwise(held)
    )

    report = _leakage(world, release)

    assert crossings > 0
    assert report.shared_sequence_total == crossings
    assert (report.shared_sequence_status, report.unplaced) == (SharedSequenceStatus.WORKSPACE, 0)
    blocked = world.releases.publish(world.dataset_id, "v2", split=BLOCKED)
    assert _leakage(world, blocked).shared_sequence_status is SharedSequenceStatus.MANIFEST


def test_a_frame_with_no_recorded_position_leaves_shared_sequences_not_determinable(
    world: Releasing,
) -> None:
    _settled_clip(world, 6)
    halves = SplitRecipe(train=0.5, val=0.5, test=0.0)
    release = world.releases.publish(world.dataset_id, "v1", split=halves)
    with world.workspace.unit_of_work() as uow:
        (source,) = uow.sources.list(world.project.id)
        uow.frame_occurrences.delete(uow.frame_occurrences.list(source.id)[0].id)
    views = CurationViewService(world.workspace)

    def spec(*evidence: str) -> CurationViewSpec:
        return CurationViewSpec.model_validate(
            {
                "kind": "split_leakage",
                "scope": {"kind": "release", "id": release.id},
                "parameters": {"evidence": list(evidence)},
            }
        )

    report = _leakage(world, release)

    assert (report.shared_sequence_status, report.unplaced) == (
        SharedSequenceStatus.NOT_DETERMINABLE,
        1,
    )
    views.create(world.project.id, "leaks", spec("shared_sequence"))
    with pytest.raises(CurationViewSpecInvalid, match="not_determinable.*`evidence`"):
        views.run(world.project.id, "leaks")
    views.create(world.project.id, "bytes", spec("exact_identity"))
    views.run(world.project.id, "bytes")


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


def _group_of(world: Releasing, asset_id: UUID, label: str) -> None:
    with world.workspace.unit_of_work() as uow:
        asset = uow.assets.get(asset_id)
        assert asset is not None
        uow.assets.update(asset.model_copy(update={"group_label": label}))


def test_the_dataset_counts_the_members_a_random_split_can_part_from_a_neighbour(
    world: Releasing,
) -> None:
    def counts() -> tuple[int, int, int]:
        stats = world.datasets.stats(world.dataset_id)
        return stats.asset_count, stats.sequenced_asset_count, stats.group_labelled_asset_count

    assert counts() == (0, 0, 0)
    # Four positions, three images: the repeated one is one member.
    clip = world.clip((0, 1, 2, 2))
    lone, still = world.clip((3,)), world.clip((4, 5))
    # Frames whose own video rows go away are plain images, until a sequence lists them.
    with world.workspace.unit_of_work() as uow:
        for one in uow.frame_occurrences.list(still.source_id):
            uow.frame_occurrences.delete(one.id)
    for made in (clip, lone, still):
        (job,) = world.working(made.batch_id)
        world.settle(job, made.batch_id)
    assert counts() == (6, 3, 0)

    sources = SourceService(world.workspace)
    with world.workspace.unit_of_work() as uow:
        sequence = sources.add_image_sequence_in(uow, world.project.id, "segment-1")
        sources.add_occurrences_in(
            uow, sequence, [(o.position, o.timestamp, o.asset_id) for o in still.occurrences]
        )
    assert counts() == (6, 5, 0)

    _group_of(world, lone.at(0).asset_id, "scene-1")
    assert counts() == (6, 5, 1)

    # A neighbour outside the dataset is not one a split can part.
    world.datasets.remove_asset(world.dataset_id, still.at(0).asset_id)
    assert counts() == (5, 3, 1)


def test_a_refused_sequence_split_carries_its_counts(world: Releasing) -> None:
    _settled_clip(world, 4)

    with pytest.raises(SequenceSplitRefused) as refused:
        world.releases.publish(world.dataset_id, "v1", split=BLOCKED)

    assert error_detail(refused.value) == {
        "reason": "empty_folds",
        "empty_folds": ["val", "test"],
        "block_size": 5,
        "sequences": 1,
        "blocks": 1,
        "joined_blocks": 0,
        "units": 1,
    }
