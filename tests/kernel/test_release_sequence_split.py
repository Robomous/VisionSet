"""A split grouped by sequence: neighbouring frames meet across folds only at block boundaries.

The regression this guards: a per-asset split of frames drawn from one clip puts
neighbours — near-duplicates — in train and in val/test, so validation numbers
are optimistic. Cutting each sequence into contiguous blocks keeps every block
in one fold, so the only neighbouring pairs in two folds are the pairs a block
boundary separates.
"""

from __future__ import annotations

import json
import random
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    SEQUENCE_SPLIT_MANIFEST_VERSION,
    SPLIT_MANIFEST_VERSION,
    Manifest,
    ManifestAsset,
    ManifestClipFrame,
    ManifestOccurrence,
    ManifestSource,
    SplitAssignment,
    SplitGrouping,
    SplitRecipe,
    assign_split,
    canonical_bytes,
    manifest_version_for,
    sequence_split_refusal,
    sha256_hex,
    split_report,
)

SEQUENCE = SplitGrouping.SEQUENCE


def _frame(clip: UUID, position: int, *, content: str | None = None) -> ManifestAsset:
    return ManifestAsset(
        asset_id=uuid4(),
        content_hash=sha256_hex((content or f"{clip}/{position}").encode()),
        uri=f"/data/{clip}-{position}.jpg",
        clip_frames=(ManifestClipFrame(source_id=clip, position=position, timestamp=position / 2),),
    )


def _clip(frames: int, *, clip: UUID | None = None) -> tuple[UUID, list[ManifestAsset]]:
    source = clip or uuid4()
    return source, [_frame(source, position) for position in range(frames)]


def _still(name: str) -> ManifestAsset:
    return ManifestAsset(
        asset_id=uuid4(), content_hash=sha256_hex(name.encode()), uri=f"/data/{name}.png"
    )


def _recipe(block: int = 10, *, seed: int = 0) -> SplitRecipe:
    return SplitRecipe(
        train=0.7, val=0.15, test=0.15, seed=seed, group_by=SEQUENCE, block_size=block
    )


def _fold_of(folds: SplitAssignment) -> dict[UUID, str]:
    return {
        asset_id: name
        for name, members in (("train", folds.train), ("val", folds.val), ("test", folds.test))
        for asset_id in members
    }


def _crossings(frames: list[ManifestAsset], folds: SplitAssignment) -> list[int]:
    """The later position of every neighbouring pair that sits in two folds, counted here."""
    fold_of = _fold_of(folds)
    ordered = sorted(frames, key=lambda one: one.clip_frames[0].position)
    return [
        after.clip_frames[0].position
        for before, after in zip(ordered, ordered[1:], strict=False)
        if fold_of[before.asset_id] != fold_of[after.asset_id]
    ]


# --- the recipe ---------------------------------------------------------------


def test_a_sequence_split_needs_a_block_size() -> None:
    with pytest.raises(ValidationError, match="needs a block_size"):
        SplitRecipe(train=0.7, val=0.15, test=0.15, group_by=SEQUENCE)


@pytest.mark.parametrize("group_by", [None, SplitGrouping.GROUP_LABEL])
def test_a_block_size_belongs_to_a_sequence_split_only(group_by: SplitGrouping | None) -> None:
    with pytest.raises(ValidationError, match="applies only"):
        SplitRecipe(train=0.7, val=0.15, test=0.15, group_by=group_by, block_size=5)


def test_a_block_size_is_positive() -> None:
    with pytest.raises(ValidationError):
        _recipe(block=0)


def test_a_recipe_without_a_block_size_serializes_as_before() -> None:
    plain = SplitRecipe(train=0.7, val=0.15, test=0.15)
    assert "block_size" not in plain.model_dump()
    assert _recipe(block=4).model_dump()["block_size"] == 4


# --- the cut ------------------------------------------------------------------


def test_one_clip_cut_per_asset_scatters_neighbours_across_folds() -> None:
    """The reported failure: an ordinary split of 95 consecutive frames."""
    _, frames = _clip(95)
    folds = assign_split(SplitRecipe(train=0.7, val=0.15, test=0.15), frames)
    assert len(_crossings(frames, folds)) > 20


def test_one_clip_cut_by_sequence_crosses_folds_only_at_block_boundaries() -> None:
    _, frames = _clip(95)
    folds = assign_split(_recipe(block=10), frames)
    crossings = _crossings(frames, folds)
    assert all(position % 10 == 0 for position in crossings)
    assert len(crossings) <= 9
    assert folds.train and folds.val and folds.test


def test_every_block_lands_whole_in_one_fold() -> None:
    _, frames = _clip(95)
    fold_of = _fold_of(assign_split(_recipe(block=10), frames))
    blocks: dict[int, set[str]] = {}
    for frame in frames:
        blocks.setdefault(frame.clip_frames[0].position // 10, set()).add(fold_of[frame.asset_id])
    assert all(len(folds) == 1 for folds in blocks.values())


def test_the_cut_does_not_depend_on_the_order_frames_arrive_in() -> None:
    _, frames = _clip(60)
    shuffled = list(frames)
    random.Random(7).shuffle(shuffled)
    assert assign_split(_recipe(block=6), frames) == assign_split(_recipe(block=6), shuffled)


def test_blocks_sit_on_the_source_grid_so_dropping_a_frame_moves_no_other_block() -> None:
    _, frames = _clip(60)
    before = _fold_of(assign_split(_recipe(block=6), frames))
    kept = [frame for frame in frames if frame.clip_frames[0].position != 13]
    after = _fold_of(assign_split(_recipe(block=6), kept))
    assert all(after[frame.asset_id] == before[frame.asset_id] for frame in kept)


def test_two_clips_are_cut_independently_and_reproducibly() -> None:
    clip_a, first = _clip(30)
    clip_b, second = _clip(30)
    folds = assign_split(_recipe(block=5, seed=3), first + second)
    assert folds == assign_split(_recipe(block=5, seed=3), second + first)
    assert all(position % 5 == 0 for position in _crossings(first, folds))
    assert all(position % 5 == 0 for position in _crossings(second, folds))


def test_an_imported_sequence_is_cut_by_its_listed_occurrences() -> None:
    source = uuid4()
    frames = [_still(f"scene/{position}") for position in range(40)]
    listed = ManifestSource(
        source_id=source,
        occurrences=tuple(
            ManifestOccurrence(position=position, timestamp=None, asset_id=frame.asset_id)
            for position, frame in enumerate(frames)
        ),
    )
    folds = assign_split(_recipe(block=8), frames, (listed,))
    fold_of = _fold_of(folds)
    for start in range(0, 40, 8):
        assert len({fold_of[frame.asset_id] for frame in frames[start : start + 8]}) == 1


def test_identical_bytes_join_the_blocks_they_appear_in() -> None:
    clip, frames = _clip(40)
    frames[3] = _frame(clip, 3, content="static")
    frames[33] = _frame(clip, 33, content="static")
    fold_of = _fold_of(assign_split(_recipe(block=10), frames))
    assert fold_of[frames[3].asset_id] == fold_of[frames[33].asset_id]
    report = split_report(_recipe(block=10), frames)
    assert "blocks_bridged" in {warning.code for warning in report.warnings}


def test_a_still_in_no_sequence_is_cut_on_its_own_and_reported() -> None:
    _, frames = _clip(40)
    report = split_report(_recipe(block=10), [*frames, _still("loose")])
    assert report.unlabelled_assets == 1
    assert "unsequenced_assets" in {warning.code for warning in report.warnings}


def test_the_report_counts_the_boundary_pairs_the_folds_hold() -> None:
    _, frames = _clip(95)
    folds = assign_split(_recipe(block=10), frames)
    report = split_report(_recipe(block=10), frames)
    by_code = {warning.code: warning.message for warning in report.warnings}
    assert by_code["sequence_boundaries"].startswith(f"{len(_crossings(frames, folds))} pair(s)")
    assert report.train.groups + report.val.groups + report.test.groups == 10


# --- refusing what cannot be cut honestly -----------------------------------


def test_a_long_enough_clip_is_not_refused() -> None:
    _, frames = _clip(95)
    assert sequence_split_refusal(_recipe(block=10), frames) is None


def test_a_clip_too_short_for_its_blocks_is_refused_naming_the_empty_fold() -> None:
    _, frames = _clip(12)
    refusal = sequence_split_refusal(_recipe(block=10), frames)
    assert refusal is not None
    assert "2 block(s)" in refusal.message and "empty" in refusal.message
    assert (refusal.reason, refusal.empty_folds) == ("empty_folds", ("val", "test"))
    assert (refusal.block_size, refusal.sequences, refusal.blocks, refusal.units) == (10, 1, 2, 2)


def test_a_release_with_no_sequence_is_refused() -> None:
    refusal = sequence_split_refusal(_recipe(block=10), [_still(str(index)) for index in range(9)])
    assert refusal is not None and "frame by frame" in refusal.message
    assert (refusal.reason, refusal.empty_folds) == ("no_sequence", ())


def test_other_recipes_are_never_refused_here() -> None:
    _, frames = _clip(2)
    assert sequence_split_refusal(SplitRecipe(train=0.7, val=0.15, test=0.15), frames) is None


# --- the manifest -------------------------------------------------------------


def test_clip_frames_and_a_sequence_recipe_need_the_new_manifest_version() -> None:
    _, frames = _clip(3)
    assert manifest_version_for(frames) == SEQUENCE_SPLIT_MANIFEST_VERSION
    stills = [_still("a")]
    assert manifest_version_for(stills, split=_recipe()) == SEQUENCE_SPLIT_MANIFEST_VERSION
    plain = SplitRecipe(train=1.0, val=0.0, test=0.0)
    assert manifest_version_for(stills, split=plain) == SPLIT_MANIFEST_VERSION


def test_an_asset_without_clip_frames_serializes_as_before() -> None:
    assert "clip_frames" not in json.loads(canonical_bytes(_still("a")))


def test_a_sequence_manifest_round_trips_with_its_recipe() -> None:
    _, frames = _clip(5)
    manifest = Manifest(
        manifest_version=SEQUENCE_SPLIT_MANIFEST_VERSION,
        schema_version=1,
        assets=tuple(frames),
        split=_recipe(block=2),
    )
    again = Manifest.model_validate_json(manifest.model_dump_json())
    assert again == manifest
    assert again.split is not None and again.split.block_size == 2


def test_an_asset_lists_one_clip_position_once() -> None:
    clip = uuid4()
    twice = ManifestClipFrame(source_id=clip, position=4)
    with pytest.raises(ValidationError, match="at most once"):
        ManifestAsset(asset_id=uuid4(), content_hash="h", uri="u", clip_frames=(twice, twice))


def test_an_older_manifest_version_cannot_carry_clip_frames_or_a_sequence_recipe() -> None:
    _, frames = _clip(3)
    with pytest.raises(ValidationError, match="need version 15"):
        Manifest(manifest_version=SPLIT_MANIFEST_VERSION, schema_version=1, assets=tuple(frames))
    with pytest.raises(ValidationError, match="need version 15"):
        Manifest(
            manifest_version=SPLIT_MANIFEST_VERSION,
            schema_version=1,
            assets=(_still("a"),),
            split=_recipe(),
        )


def test_repeated_frames_bridging_every_block_are_refused_for_what_they_are() -> None:
    clip, frames = _clip(95)
    for position in range(0, 95, 3):
        frames[position] = _frame(clip, position, content="static")
    refusal = sequence_split_refusal(_recipe(block=10), frames)
    assert refusal is not None and "identical bytes joined" in refusal.message
    assert refusal.joined_blocks == refusal.blocks == 10
