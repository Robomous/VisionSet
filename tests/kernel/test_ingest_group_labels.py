"""A capture group declared at ingest: one call is one group, written once per asset."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.media import write_image, write_images
from tests.fixtures.point_clouds import write_scans

from visionset.kernel import InvalidName
from visionset.kernel.domain import (
    Annotation,
    Asset,
    BboxGeometry,
    GeometryType,
    LabelClass,
    ScanFrame,
    SplitRecipe,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    SourceService,
    WorkspaceService,
)


class Fixture:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.projects = ProjectService(self.workspace)
        self.sources = SourceService(self.workspace)
        self.ingest = IngestService(self.workspace)
        self.batches = BatchService(self.workspace)
        self.project = self.projects.create("rig")

    def clip(self, name: str, *, frames: int, first_seed: int) -> UUID:
        directory = self.tmp_path / name
        write_images(directory, count=frames, first_seed=first_seed)
        return self.sources.register_images(self.project.id, directory).id

    def assets(self) -> dict[UUID, Asset]:
        with self.workspace.unit_of_work() as uow:
            return {asset.id: asset for asset in uow.assets.list(self.project.id)}

    def blob_count(self) -> int:
        return sum(1 for path in (self.workspace.root / "blobs").rglob("*") if path.is_file())

    def close(self) -> None:
        self.workspace.close()


@pytest.fixture
def rig(tmp_path: Path) -> Fixture:
    fixture = Fixture(tmp_path)
    yield fixture
    fixture.close()


def test_an_undeclared_run_leaves_every_asset_ungrouped(rig: Fixture) -> None:
    result = rig.ingest.ingest(rig.clip("clip", frames=2, first_seed=0))

    assert result.group_label is None
    assert result.kept_other_label == 0
    assert rig.ingest.get(result.job_id).group_label is None
    assert {asset.group_label for asset in rig.assets().values()} == {None}


def test_a_declared_group_reaches_every_asset_the_run_creates_and_its_job(rig: Fixture) -> None:
    result = rig.ingest.ingest(rig.clip("clip", frames=3, first_seed=0), group_label="drive-01")

    assert result.group_label == "drive-01"
    assert result.created == 3
    assert result.kept_other_label == 0
    assert [asset.group_label for asset in result.assets] == ["drive-01"] * 3
    assert {asset.group_label for asset in rig.assets().values()} == {"drive-01"}
    assert rig.ingest.get(result.job_id).group_label == "drive-01"


def test_a_declared_group_is_stored_in_its_canonical_form(rig: Fixture) -> None:
    result = rig.ingest.ingest(rig.clip("clip", frames=1, first_seed=0), group_label="  drive 01 ")

    assert result.group_label == "drive 01"
    assert result.assets[0].group_label == "drive 01"


def test_an_invalid_group_is_refused_before_a_job_or_a_blob_exists(rig: Fixture) -> None:
    source_id = rig.clip("clip", frames=2, first_seed=0)
    for label in (
        "",
        "   ",
        "drive\n01",
        "tab\there",
        "x" * 256,
    ):
        with pytest.raises(InvalidName, match="capture group"):
            rig.ingest.ingest(source_id, group_label=label)
            pytest.fail(f"{label!r} was accepted")

        assert rig.ingest.list(source_id) == [], label
        assert rig.blob_count() == 0, label
        assert rig.assets() == {}, label


def test_an_asset_already_held_keeps_the_group_it_arrived_with(rig: Fixture) -> None:
    first = rig.ingest.ingest(rig.clip("first", frames=2, first_seed=0), group_label="drive-01")
    second_dir = rig.tmp_path / "second"
    write_image(second_dir / "shared.png", seed=0)
    write_image(second_dir / "fresh.png", seed=50)
    second_source = rig.sources.register_images(rig.project.id, second_dir)

    again = rig.ingest.ingest(second_source.id, group_label="drive-02")

    shared = next(asset for asset in first.assets if asset.uri.endswith("frame_000.png"))
    by_id = rig.assets()
    assert by_id[shared.id].group_label == "drive-01"
    assert again.created == 1 and again.deduplicated == 1
    assert again.kept_other_label == 1
    (fresh,) = again.created_asset_ids
    assert by_id[fresh].group_label == "drive-02"


def test_an_ungrouped_asset_is_not_grouped_by_a_later_sighting(rig: Fixture) -> None:
    rig.ingest.ingest(rig.clip("first", frames=2, first_seed=0))
    again_dir = rig.tmp_path / "again"
    write_images(again_dir, count=2, first_seed=0)
    again_source = rig.sources.register_images(rig.project.id, again_dir)

    again = rig.ingest.ingest(again_source.id, group_label="drive-01", batch_name="again")

    assert again.created == 0
    assert again.kept_other_label == 2
    assert {asset.group_label for asset in rig.assets().values()} == {None}


def test_a_repeat_within_the_run_counts_as_created_not_as_kept(rig: Fixture) -> None:
    directory = rig.tmp_path / "twins"
    write_image(directory / "a.png", seed=3)
    write_image(directory / "b.png", seed=3)
    source = rig.sources.register_images(rig.project.id, directory)

    result = rig.ingest.ingest(source.id, group_label="drive-01")

    assert result.created == 1 and result.deduplicated == 1
    assert result.kept_other_label == 0


def test_a_queued_run_applies_the_group_its_row_recorded(rig: Fixture) -> None:
    """The REST path: the row is written, then whoever picks it up resumes it."""
    job = rig.ingest.enqueue(rig.clip("clip", frames=2, first_seed=0), group_label="drive-01")
    assert job.group_label == "drive-01"

    result = rig.ingest.resume(job.id)

    assert {asset.group_label for asset in result.assets} == {"drive-01"}


def test_a_resumed_failed_run_keeps_its_group(rig: Fixture) -> None:
    source_id = rig.clip("clip", frames=2, first_seed=0)
    directory = rig.tmp_path / "clip"
    moved = rig.tmp_path / "moved"
    directory.rename(moved)
    with pytest.raises(FileNotFoundError):
        rig.ingest.ingest(source_id, group_label="drive-01")
    moved.rename(directory)
    (failed,) = rig.ingest.list(source_id)

    result = rig.ingest.resume(failed.id)

    assert {asset.group_label for asset in result.assets} == {"drive-01"}


def test_a_scan_run_groups_its_scans(rig: Fixture) -> None:
    directory = write_scans(rig.tmp_path / "scans")
    source = rig.sources.register_point_clouds(rig.project.id, directory, frame=ScanFrame.LIDAR_FLU)

    result = rig.ingest.ingest(source.id, group_label="sweep-01")

    assert result.created == 2
    assert {(a.modality, a.group_label) for a in result.assets} == {("point_cloud", "sweep-01")}


# --- through a real publish -----------------------------------------------------

SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))
CLIPS = {"clip-a": (7, 0), "clip-b": (6, 100)}
SEEDS = (0, 1, 2, 3, 5, 8, 13, 21, 42, 99)


def _promoted(rig: Fixture) -> UUID:
    """Ingest each clip in its own call, then annotate and promote every batch."""
    jobs = JobService(rig.workspace)
    annotations = AnnotationService(rig.workspace)
    datasets = DatasetService(rig.workspace)
    SchemaService(rig.workspace).create_version(rig.project.id, [SIGN])
    for label, (frames, first_seed) in CLIPS.items():
        result = rig.ingest.ingest(
            rig.clip(label, frames=frames, first_seed=first_seed), group_label=label
        )
        assert result.batch_id is not None
        rig.batches.approve(result.batch_id)
        (job,) = rig.batches.jobs(result.batch_id)
        rig.batches.start(result.batch_id)
        jobs.start(job.id)
        for asset_id in result.asset_ids:
            annotations.add(
                job.id,
                [
                    Annotation(
                        asset_id=asset_id,
                        label_class="sign",
                        schema_version=1,
                        geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
                        provenance="human",
                    )
                ],
            )
        jobs.complete(job.id)
        rig.batches.complete(result.batch_id)
        datasets.promote(result.batch_id)
    return rig.projects.get_dataset(rig.project.id).id


def _folds_per_clip(releases: ReleaseService, release_id: UUID) -> dict[str | None, set[str]]:
    manifest = releases.manifest(release_id)
    folds = releases.assignment(release_id)
    fold_of = {i: name for name in ("train", "val", "test") for i in getattr(folds, name)}
    held: dict[str | None, set[str]] = {}
    for asset in manifest.assets:
        held.setdefault(asset.group_label, set()).add(fold_of[asset.asset_id])
    return held


def test_two_clips_declared_at_ingest_never_span_folds_over_many_seeds(rig: Fixture) -> None:
    dataset_id = _promoted(rig)
    releases = ReleaseService(rig.workspace)
    spread_without_grouping = 0
    for seed in SEEDS:
        grouped = releases.publish(
            dataset_id,
            f"grouped-{seed}",
            split=SplitRecipe(train=0.6, val=0.2, test=0.2, seed=seed, group_by="group_label"),
        )
        held = _folds_per_clip(releases, grouped.id)
        assert set(held) == set(CLIPS), held
        assert all(len(folds) == 1 for folds in held.values()), (seed, held)
        report = releases.split_report(grouped.id)
        assert report.unlabelled_assets == 0
        assert sum(getattr(report, n).groups for n in ("train", "val", "test")) == 2

        loose = releases.publish(
            dataset_id,
            f"loose-{seed}",
            split=SplitRecipe(train=0.6, val=0.2, test=0.2, seed=seed),
        )
        spread_without_grouping += any(
            len(folds) > 1 for folds in _folds_per_clip(releases, loose.id).values()
        )
    assert spread_without_grouping > 0
