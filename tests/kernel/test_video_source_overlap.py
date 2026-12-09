"""Shared frames between sequence sources, reported when a clip is ingested.

Content deduplication is not source identity: a second extraction of a clip is a
second source whose occurrences point at some of the first one's assets. These
tests hold that the shared-frame report is read from those occurrences, counts
distinct assets rather than positions, stays inside one project, and changes
nothing about the sources, occurrences or batches it describes.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.video_decoder import FakeDecoder

from visionset.kernel.domain import (
    OVERLAP_SOURCES_SHOWN,
    FrameOccurrence,
    ManifestAsset,
    ManifestClipFrame,
    SplitGrouping,
    SplitRecipe,
    VideoIngestResult,
    assign_split,
    overlap_notes,
    split_report,
)
from visionset.kernel.errors import VideoDecodeFailed
from visionset.kernel.services import (
    BatchService,
    ProjectService,
    SourceService,
    VideoImportService,
    VideoIngestService,
    WorkspaceService,
)


class Fixture:
    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.project = ProjectService(self.workspace).create("clips")
        self.clip = tmp_path / "drive.mp4"
        self.clip.write_bytes(b"not read by the fake")

    def ingest(
        self,
        decoder: FakeDecoder | None = None,
        *,
        project_id: UUID | None = None,
        **options: object,
    ) -> VideoIngestResult:
        service = VideoIngestService(self.workspace, decoder or FakeDecoder(by_time=True))
        return service.ingest(project_id or self.project.id, self.clip, **options)  # type: ignore[arg-type]

    def occurrences(self, source_id: UUID) -> list[FrameOccurrence]:
        return SourceService(self.workspace).occurrences(source_id)

    def asset_count(self, project_id: UUID | None = None) -> int:
        with self.workspace.unit_of_work() as uow:
            return len(uow.assets.list(project_id or self.project.id))

    def batch_asset_count(self, batch_id: UUID | None) -> int:
        assert batch_id is not None
        return len(BatchService(self.workspace).assets(batch_id))

    def overlap(self, source_id: UUID):  # noqa: ANN201
        return SourceService(self.workspace).overlap(source_id)


@pytest.fixture
def fixture(tmp_path: Path) -> Generator[Fixture, None, None]:
    made = Fixture(tmp_path)
    yield made
    made.workspace.close()


def test_a_first_import_overlaps_nothing(fixture: Fixture) -> None:
    result = fixture.ingest(extraction_fps=1.0)

    overlap = result.overlap
    assert overlap is not None
    assert not overlap.overlaps
    assert (overlap.occurrences, overlap.distinct_assets) == (6, 6)
    assert (overlap.shared_assets, overlap.already_in_project, overlap.source_count) == (0, 0, 0)
    assert overlap_notes(overlap) == []


def test_reimporting_the_same_cut_shares_every_frame_and_adds_no_assets(fixture: Fixture) -> None:
    first = fixture.ingest(extraction_fps=1.0)
    again = fixture.ingest(extraction_fps=1.0)

    overlap = again.overlap
    assert overlap is not None
    assert (overlap.occurrences, overlap.distinct_assets, overlap.shared_assets) == (6, 6, 6)
    assert overlap.already_in_project == 6
    assert overlap.shared_fraction == 1.0
    assert [(s.source_id, s.shared_assets) for s in overlap.sources] == [(first.source_id, 6)]
    assert fixture.asset_count() == 6
    assert first.source_id != again.source_id
    assert first.batch_id != again.batch_id


def test_a_denser_extraction_shares_only_the_frames_both_drew(fixture: Fixture) -> None:
    sparse = fixture.ingest(extraction_fps=1.0)
    dense = fixture.ingest(extraction_fps=10.0)

    overlap = dense.overlap
    assert overlap is not None
    assert (overlap.occurrences, overlap.distinct_assets, overlap.shared_assets) == (60, 60, 6)
    assert overlap.shared_fraction == pytest.approx(0.1)
    assert fixture.asset_count() == 60
    earlier = fixture.overlap(sparse.source_id)
    assert (earlier.distinct_assets, earlier.shared_assets) == (6, 6)
    assert earlier.shared_fraction == 1.0


def test_sharing_frames_is_reported_for_unrelated_clips_without_calling_them_the_same(
    fixture: Fixture,
) -> None:
    fixture.ingest(FakeDecoder(), extraction_fps=1.0)
    other = fixture.ingest(FakeDecoder(by_time=True), extraction_fps=1.0)

    overlap = other.overlap
    assert overlap is not None
    assert overlap.shared_assets == 1
    text = " ".join(overlap_notes(overlap)).lower()
    assert "shared frames" in text
    assert "duplicate" not in text
    assert "same video" not in text


def test_a_source_repeating_one_image_is_not_overlap(fixture: Fixture) -> None:
    result = fixture.ingest(FakeDecoder(same_content=True), extraction_fps=1.0)

    overlap = result.overlap
    assert overlap is not None
    assert (overlap.occurrences, overlap.distinct_assets) == (6, 1)
    assert overlap.repeated_within_source == 5
    assert not overlap.overlaps
    assert fixture.asset_count() == 1
    assert len(fixture.occurrences(result.source_id)) == 6


def test_repeated_frames_count_once_toward_a_shared_total(fixture: Fixture) -> None:
    fixture.ingest(FakeDecoder(same_content=True), extraction_fps=1.0)
    again = fixture.ingest(FakeDecoder(same_content=True), extraction_fps=1.0)

    overlap = again.overlap
    assert overlap is not None
    assert (overlap.occurrences, overlap.distinct_assets, overlap.shared_assets) == (6, 1, 1)
    assert overlap.sources[0].shared_assets == 1


def test_one_import_overlapping_several_sources_names_each_with_its_own_count(
    fixture: Fixture,
) -> None:
    sparse = fixture.ingest(extraction_fps=1.0)
    half = fixture.ingest(extraction_fps=2.0)
    dense = fixture.ingest(extraction_fps=10.0)

    overlap = dense.overlap
    assert overlap is not None
    assert overlap.source_count == 2
    assert overlap.shared_assets == 12
    assert {s.source_id: s.shared_assets for s in overlap.sources} == {
        half.source_id: 12,
        sparse.source_id: 6,
    }
    assert overlap.sources[0].source_id == half.source_id


def test_the_report_names_a_bounded_number_of_sources(fixture: Fixture) -> None:
    for _ in range(OVERLAP_SOURCES_SHOWN + 2):
        fixture.ingest(extraction_fps=1.0)
    last = fixture.ingest(extraction_fps=1.0)

    overlap = last.overlap
    assert overlap is not None
    assert overlap.source_count == OVERLAP_SOURCES_SHOWN + 2
    assert len(overlap.sources) == OVERLAP_SOURCES_SHOWN
    assert overlap.omitted_sources == 2
    lines = overlap_notes(overlap)
    assert len(lines) == OVERLAP_SOURCES_SHOWN + 3
    assert "2 more" in lines[-2]


def test_another_projects_identical_frames_are_neither_counted_nor_named(
    fixture: Fixture,
) -> None:
    elsewhere = ProjectService(fixture.workspace).create("other")
    foreign = fixture.ingest(
        extraction_fps=1.0, project_id=elsewhere.id, display_name="secret-clip"
    )
    mine = fixture.ingest(extraction_fps=1.0)

    overlap = mine.overlap
    assert overlap is not None
    assert not overlap.overlaps
    assert overlap.already_in_project == 0
    assert fixture.asset_count() == 6
    assert fixture.asset_count(elsewhere.id) == 6
    assert "secret-clip" not in " ".join(overlap_notes(overlap))
    assert not fixture.overlap(foreign.source_id).overlaps


def test_a_repeated_commit_changes_nothing_and_the_report_is_stable(fixture: Fixture) -> None:
    fixture.ingest(extraction_fps=1.0)
    again = fixture.ingest(extraction_fps=2.0)
    before = fixture.overlap(again.source_id)
    assets = fixture.asset_count()
    occurrences = fixture.occurrences(again.source_id)

    batch = VideoImportService(fixture.workspace).commit(again.import_id)

    assert batch.id == again.batch_id
    assert fixture.overlap(again.source_id) == before
    assert fixture.asset_count() == assets
    assert fixture.occurrences(again.source_id) == occurrences
    assert again.overlap == before


def test_a_cancelled_import_reports_nothing_and_leaves_the_project_alone(fixture: Fixture) -> None:
    first = fixture.ingest(extraction_fps=1.0)
    before = fixture.overlap(first.source_id)

    cancelled = fixture.ingest(extraction_fps=1.0, should_stop=lambda: True)

    assert cancelled.cancelled
    assert cancelled.overlap is None
    assert cancelled.batch_id is None
    assert fixture.occurrences(cancelled.source_id) == []
    assert fixture.overlap(first.source_id) == before
    assert fixture.asset_count() == 6


def test_a_failed_decode_reports_nothing_and_leaves_the_project_alone(fixture: Fixture) -> None:
    first = fixture.ingest(extraction_fps=1.0)
    before = fixture.overlap(first.source_id)

    with pytest.raises(VideoDecodeFailed):
        fixture.ingest(FakeDecoder(by_time=True, fail_after=3), extraction_fps=1.0)

    assert fixture.overlap(first.source_id) == before
    assert fixture.asset_count() == 6


def test_a_draft_batch_target_gets_each_asset_once_while_overlap_is_still_reported(
    fixture: Fixture,
) -> None:
    first = fixture.ingest(extraction_fps=1.0)

    joined = fixture.ingest(extraction_fps=2.0, batch_id=first.batch_id)

    assert joined.batch_id == first.batch_id
    overlap = joined.overlap
    assert overlap is not None
    assert (overlap.shared_assets, overlap.distinct_assets) == (6, 12)
    assert fixture.batch_asset_count(first.batch_id) == 12


def test_imports_in_flight_together_each_see_the_other_once_both_have_committed(
    fixture: Fixture,
) -> None:
    inner: list[VideoIngestResult] = []

    def run_the_other_import(extracted: int) -> None:
        if extracted == 3 and not inner:
            inner.append(fixture.ingest(extraction_fps=2.0))

    outer = fixture.ingest(
        FakeDecoder(by_time=True, on_frame=run_the_other_import), extraction_fps=1.0
    )

    assert len(inner) == 1
    assert outer.overlap is not None
    assert outer.overlap.shared_assets == 6
    assert inner[0].overlap is not None
    assert not inner[0].overlap.overlaps
    assert fixture.overlap(inner[0].source_id).shared_assets == 6
    assert fixture.asset_count() == 12


def test_overlap_never_merges_sources_or_moves_occurrences(fixture: Fixture) -> None:
    first = fixture.ingest(extraction_fps=1.0)
    first_positions = [(o.position, o.asset_id) for o in fixture.occurrences(first.source_id)]

    second = fixture.ingest(extraction_fps=2.0)

    assert [(o.position, o.asset_id) for o in fixture.occurrences(first.source_id)] == (
        first_positions
    )
    second_positions = {o.position: o.asset_id for o in fixture.occurrences(second.source_id)}
    assert sorted(second_positions) == list(range(12))
    assert second_positions[0] == first_positions[0][1]
    assert second_positions[1] != first_positions[1][1]
    with fixture.workspace.unit_of_work() as uow:
        sources = uow.sources.list(fixture.project.id)
    assert {s.id for s in sources} == {first.source_id, second.source_id}
    assert first.batch_id != second.batch_id


def test_the_split_still_keeps_shared_frames_in_one_fold_and_says_the_blocks_were_bridged(
    fixture: Fixture,
) -> None:
    sparse = fixture.ingest(extraction_fps=1.0)
    dense = fixture.ingest(extraction_fps=10.0)
    assert dense.overlap is not None
    assert dense.overlap.shared_assets == 6

    frames: dict[UUID, ManifestAsset] = {}
    with fixture.workspace.unit_of_work() as uow:
        hashes = {a.id: a.content_hash for a in uow.assets.list(fixture.project.id)}
    for source_id in (sparse.source_id, dense.source_id):
        for occurrence in fixture.occurrences(source_id):
            held = frames.get(occurrence.asset_id)
            clip_frame = ManifestClipFrame(
                source_id=source_id, position=occurrence.position, timestamp=occurrence.timestamp
            )
            frames[occurrence.asset_id] = ManifestAsset(
                asset_id=occurrence.asset_id,
                content_hash=hashes[occurrence.asset_id],
                uri=f"/data/{occurrence.asset_id}.jpg",
                clip_frames=(*(held.clip_frames if held else ()), clip_frame),
            )
    assets = list(frames.values())
    recipe = SplitRecipe(
        train=0.7, val=0.15, test=0.15, seed=1, group_by=SplitGrouping.SEQUENCE, block_size=3
    )

    folds = assign_split(recipe, assets)
    fold_of = {
        asset_id: name
        for name, members in (("train", folds.train), ("val", folds.val), ("test", folds.test))
        for asset_id in members
    }

    shared = {a.asset_id for a in assets if len({f.source_id for f in a.clip_frames}) == 2}
    assert len(shared) == 6
    for asset in assets:
        if asset.asset_id not in shared:
            continue
        blocks = {(frame.source_id, frame.position // 3) for frame in asset.clip_frames}
        unit = {
            other.asset_id
            for other in assets
            if any((f.source_id, f.position // 3) in blocks for f in other.clip_frames)
        }
        assert len(unit) > 1
        assert len({fold_of[asset_id] for asset_id in unit}) == 1
    assert "blocks_bridged" in {w.code for w in split_report(recipe, assets).warnings}
