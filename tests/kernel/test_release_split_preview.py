"""``ReleaseService.preview_split``: the cut a publish would freeze, stored nowhere.

The contract is that a preview is the publish's own preflight and the publish's own report, with
every write left out. So the tests that matter compare it with a real publish of the same recipe,
and with a snapshot of every table and blob before and after.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from tests.kernel.test_curation_integrity import (
    _correct,
    _promoted_pair,
    _work_in_correction,
)
from tests.kernel.test_release_sequence_split_service import BLOCKED, _settled_clip
from tests.kernel.test_release_service import (
    _CAPTURE,
    GROUPED_RECIPE,
    RECIPE,
    SIGN,
    Fixture,
    _box,
    _ingest,
)
from tests.kernel.test_release_tracks import Releasing

from visionset.kernel import (
    EmptyRelease,
    ReleaseHasDeletedLabels,
    ReleaseHasUnreviewedWork,
    SchemaNotFound,
    SequenceSplitRefused,
)
from visionset.kernel.domain import (
    AssetProgress,
    DomainEvent,
    GeometryType,
    LabelClass,
    ReleasePublished,
    SplitGrouping,
    SplitPreview,
    SplitRecipe,
)
from visionset.kernel.services import DatasetService, WorkspaceService
from visionset.kernel.services import release_service as rs

CAR = LabelClass(name="car", geometries=(GeometryType.BBOX,))
BUS = LabelClass(name="bus", geometries=(GeometryType.BBOX,))
WIDE = SplitRecipe(train=0.8, val=0.1, test=0.1, seed=2)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Releasing]:
    made = Releasing(tmp_path)
    yield made
    made.workspace.close()


def _folds(fixture: Fixture | Releasing, release_id: UUID) -> tuple[int, int, int]:
    assignment = fixture.releases.assignment(release_id)
    return len(assignment.train), len(assignment.val), len(assignment.test)


def _fold_sizes(preview: SplitPreview) -> tuple[int, int, int]:
    report = preview.report
    return report.train.assets, report.val.assets, report.test.assets


def _state(fixture: Fixture | Releasing) -> dict[str, Any]:
    """Every row of every table, and every file under the blob store."""
    root = fixture.workspace.root
    rows: dict[str, list[tuple[Any, ...]]] = {}
    with fixture.workspace.metadata_store.engine.begin() as connection:  # type: ignore[attr-defined]
        tables = connection.execute(
            text("select name from sqlite_master where type = 'table' order by name")
        ).all()
        for (name,) in tables:
            rows[name] = [
                tuple(row) for row in connection.execute(text(f'select * from "{name}"')).all()
            ]
    blobs = sorted(
        str(path.relative_to(root)) for path in (Path(root) / "blobs").rglob("*") if path.is_file()
    )
    return {"rows": rows, "blobs": blobs}


def _rare_class(fixture: Fixture, *, rare: int) -> UUID:
    """Boxes on every asset, and a second class on the first ``rare`` of them."""
    fixture.schemas.create_version(fixture.project.id, [SIGN, CAR])
    batch = fixture.batches.create(fixture.project.id, "mixed", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for index, asset_id in enumerate(fixture.asset_ids):
        written = [_box(asset_id)]
        if index < rare:
            written.append(_box(asset_id).model_copy(update={"label_class": "car"}))
        fixture.annotations.add(job.id, written)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    return fixture.dataset_id


def _grouped_capture(tmp_path: Path, name: str = "ws") -> tuple[Fixture, UUID]:
    fixture = Fixture(tmp_path, name, assets=0)
    fixture.asset_ids = _ingest(fixture, _CAPTURE)
    return fixture, fixture.ready()


# --- what a preview says -----------------------------------------------------


def test_a_preview_describes_the_dataset_and_cuts_it_the_same_every_time(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=12)
    dataset_id = fixture.ready()

    preview = fixture.releases.preview_split(dataset_id, RECIPE)

    assert preview.dataset_id == dataset_id
    assert preview.project_id == fixture.project.id
    assert preview.schema_version == 1
    assert preview.asset_count == 12
    assert preview.annotation_count == 12
    assert preview.unreviewed_asset_count == 0
    assert preview.report.recipe == RECIPE
    assert preview.report.assets == 12
    assert sum(_fold_sizes(preview)) == 12
    assert preview.report.warnings == ()
    assert fixture.releases.preview_split(dataset_id, RECIPE) == preview
    assert fixture.releases.preview_split(dataset_id, RECIPE) == preview
    consented = fixture.releases.preview_split(dataset_id, RECIPE, allow_unreviewed=True)
    assert consented.unreviewed_asset_count == 0
    fixture.close()


def test_the_seed_decides_which_assets_land_where(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=30)
    dataset_id = fixture.ready()
    recipes = [RECIPE.model_copy(update={"seed": seed}) for seed in range(8)]

    previews = [fixture.releases.preview_split(dataset_id, recipe) for recipe in recipes]

    assert [preview.report.recipe.seed for preview in previews] == list(range(8))
    published = [
        fixture.releases.publish(dataset_id, f"s{seed}", split=recipe)
        for seed, recipe in enumerate(recipes)
    ]
    cuts = {
        (
            frozenset(fixture.releases.assignment(release.id).train),
            frozenset(fixture.releases.assignment(release.id).val),
        )
        for release in published
    }
    assert len(cuts) > 1
    fixture.close()


def test_a_class_a_fold_lacks_is_warned_about_and_not_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=64)
    dataset_id = _rare_class(fixture, rare=4)

    preview = fixture.releases.preview_split(dataset_id, WIDE)

    (warning,) = [w for w in preview.report.warnings if w.code == "class_missing_from_fold"]
    assert "'car'" in warning.message
    assert preview.asset_count == 64
    fixture.close()


def test_identical_bytes_are_reported_as_merged_the_way_a_release_reports_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A project cannot hold one hash twice, so the duplicate is added to the frozen assets."""
    fixture = Fixture(tmp_path, assets=10)
    dataset_id = fixture.ready()
    frozen = rs.frozen_assets

    def with_a_twin(uow: Any, assets: Any, **kwargs: Any) -> Any:
        listed = list(frozen(uow, assets, **kwargs))
        return (*listed, listed[0].model_copy(update={"asset_id": UUID(int=1)}))

    monkeypatch.setattr(rs, "frozen_assets", with_a_twin)

    preview = fixture.releases.preview_split(
        dataset_id, SplitRecipe(train=0.6, val=0.2, test=0.2, seed=1)
    )
    release = fixture.releases.publish(
        dataset_id, "v1", split=SplitRecipe(train=0.6, val=0.2, test=0.2, seed=1)
    )

    assert "duplicates_merged" in [w.code for w in preview.report.warnings]
    assert preview.report.merged_by_content == 1
    assert preview.report == fixture.releases.split_report(release.id)
    fixture.close()


def test_group_labels_keep_their_scenes_whole_in_a_preview(tmp_path: Path) -> None:
    fixture, dataset_id = _grouped_capture(tmp_path)

    preview = fixture.releases.preview_split(dataset_id, GROUPED_RECIPE)

    assert preview.asset_count == len(_CAPTURE)
    assert preview.report.unlabelled_assets == 4
    assert (
        sum(fold.groups for fold in (preview.report.train, preview.report.val))
        + (preview.report.test.groups)
        == 6
    )
    assert [w.code for w in preview.report.warnings] == ["partial_group_labels"]
    fixture.close()


def test_a_sequence_preview_reports_the_boundaries_for_each_block_size(world: Releasing) -> None:
    _settled_clip(world, 30)

    previews = {
        size: world.releases.preview_split(
            world.dataset_id, BLOCKED.model_copy(update={"block_size": size})
        )
        for size in (3, 5, 6)
    }

    for size, preview in previews.items():
        groups = sum(
            fold.groups for fold in (preview.report.train, preview.report.val, preview.report.test)
        )
        assert groups == 30 // size
        assert "sequence_boundaries" in [w.code for w in preview.report.warnings]
        assert preview.report.recipe.block_size == size
    assert previews[3].report != previews[6].report


# --- what a preview refuses --------------------------------------------------


def test_a_project_without_a_schema_or_without_assets_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    with pytest.raises(SchemaNotFound):
        fixture.releases.preview_split(fixture.dataset_id, RECIPE)

    fixture.schemas.create_version(fixture.project.id, [SIGN])
    with pytest.raises(EmptyRelease, match="no assets"):
        fixture.releases.preview_split(fixture.dataset_id, RECIPE)
    fixture.close()


def test_a_sequence_cut_over_stills_is_refused_as_a_publish_refuses_it(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    sequence = SplitRecipe(
        train=0.6, val=0.2, test=0.2, group_by=SplitGrouping.SEQUENCE, block_size=5
    )

    with pytest.raises(SequenceSplitRefused) as previewed:
        fixture.releases.preview_split(dataset_id, sequence)
    with pytest.raises(SequenceSplitRefused) as published:
        fixture.releases.publish(dataset_id, "v1", split=sequence)

    assert str(previewed.value) == str(published.value)
    fixture.close()


def test_a_clip_too_short_for_its_blocks_is_refused(world: Releasing) -> None:
    _settled_clip(world, 4)

    with pytest.raises(SequenceSplitRefused, match="empty"):
        world.releases.preview_split(world.dataset_id, BLOCKED)


def test_unreviewed_work_is_refused_then_allowed_with_consent(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    _work_in_correction(fixture)
    dataset_id = fixture.dataset_id

    with pytest.raises(ReleaseHasUnreviewedWork):
        fixture.releases.preview_split(dataset_id, RECIPE)
    preview = fixture.releases.preview_split(dataset_id, RECIPE, allow_unreviewed=True)
    release = fixture.releases.publish(dataset_id, "v1", split=RECIPE, allow_unreviewed=True)

    assert preview.unreviewed_asset_count == 3
    assert release.unreviewed_asset_count == preview.unreviewed_asset_count
    assert preview.report == fixture.releases.split_report(release.id)
    fixture.close()


def test_consent_does_not_lift_a_deleted_label_refusal(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    deleted = fixture.assets[1]
    _, fix_job = _correct(fixture)
    (victim,) = fixture.annotations.for_asset(fix_job.id, deleted)
    fixture.annotations.delete(fix_job.id, [victim.id])

    for consent in (False, True):
        with pytest.raises(ReleaseHasDeletedLabels):
            fixture.releases.preview_split(fixture.dataset_id, RECIPE, allow_unreviewed=consent)
    fixture.close()


# --- a preview is what a publish would then freeze ---------------------------


def _equivalence_cases(tmp_path: Path) -> list[tuple[str, Fixture | Releasing, UUID, SplitRecipe]]:
    plain = Fixture(tmp_path, "plain", assets=17)
    plain_id = plain.ready()
    grouped, grouped_id = _grouped_capture(tmp_path, "grouped")
    rare = Fixture(tmp_path, "rare", assets=64)
    rare_id = _rare_class(rare, rare=4)
    clip = Releasing(tmp_path / "clip")
    _settled_clip(clip, 30)
    return [
        ("plain", plain, plain_id, RECIPE),
        ("plain-lopsided", plain, plain_id, SplitRecipe(train=0.9, val=0.05, test=0.05, seed=9)),
        ("plain-two-folds", plain, plain_id, SplitRecipe(train=0.5, val=0.5, test=0.0, seed=4)),
        ("group_label", grouped, grouped_id, GROUPED_RECIPE),
        ("group_label-seed", grouped, grouped_id, GROUPED_RECIPE.model_copy(update={"seed": 11})),
        ("class-missing", rare, rare_id, WIDE),
        ("sequence", clip, clip.dataset_id, BLOCKED),
        ("sequence-small", clip, clip.dataset_id, BLOCKED.model_copy(update={"block_size": 2})),
    ]


def test_the_preview_is_the_report_of_the_release_published_under_the_same_recipe(
    tmp_path: Path,
) -> None:
    cases = _equivalence_cases(tmp_path)
    for index, (label, fixture, dataset_id, recipe) in enumerate(cases):
        preview = fixture.releases.preview_split(dataset_id, recipe)
        release = fixture.releases.publish(dataset_id, f"v{index}", split=recipe)

        assert preview.report == fixture.releases.split_report(release.id), label
        assert _fold_sizes(preview) == _folds(fixture, release.id), label
        assert preview.asset_count == release.asset_count, label
        assert preview.annotation_count == release.annotation_count, label
        assert preview.schema_version == release.schema_version, label
        assert preview.unreviewed_asset_count == release.unreviewed_asset_count, label
    for _, fixture, _, _ in cases:
        fixture.workspace.close()


def test_the_preview_counts_what_the_frozen_assignment_assigns(tmp_path: Path) -> None:
    fixture, dataset_id = _grouped_capture(tmp_path)
    preview = fixture.releases.preview_split(dataset_id, GROUPED_RECIPE)
    release = fixture.releases.publish(dataset_id, "v1", split=GROUPED_RECIPE)
    manifest = fixture.releases.manifest(release.id)
    assignment = fixture.releases.assignment(release.id)
    by_id = {asset.asset_id: asset for asset in manifest.assets}

    for name in ("train", "val", "test"):
        members = [by_id[asset_id] for asset_id in getattr(assignment, name)]
        fold = getattr(preview.report, name)
        assert fold.assets == len(members)
        assert fold.annotations == {
            label: sum(1 for a in members for x in a.annotations if x.label_class == label)
            for label in fold.annotations
        }
    fixture.close()


def _balanced(tmp_path: Path) -> Fixture:
    """Five promoted assets: sign sign car | sign | sign | reviewed empty | reviewed empty."""
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN, CAR, BUS])
    batch = fixture.batches.create(fixture.project.id, "first", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    first, second, third, *empty = fixture.asset_ids
    car = _box(first).model_copy(update={"label_class": "car"})
    fixture.annotations.add(job.id, [_box(first), _box(first), car, _box(second), _box(third)])
    for asset_id in empty:
        fixture.jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    return fixture


def test_the_balance_counts_reviewed_negatives_and_consented_work_apart(tmp_path: Path) -> None:
    fixture = _balanced(tmp_path)
    dataset_id = fixture.dataset_id
    whole = SplitRecipe(train=1.0, val=0.0, test=0.0)

    settled = fixture.releases.preview_split(dataset_id, whole).report.balance
    assert (settled.train.labeled, settled.train.negatives, settled.train.unreviewed) == (3, 2, 0)
    assert [
        (one.name, one.declared, one.train.annotations, one.train.assets, one.train.prevalence)
        for one in settled.classes
    ] == [("bus", True, 0, 0, 0.0), ("car", True, 1, 1, 1 / 5), ("sign", True, 4, 3, 3 / 5)]
    assert settled.train.annotation_imbalance.present_ratio == 4.0
    assert settled.train.asset_imbalance.present_ratio == 3.0
    assert settled.train.asset_imbalance.absent == ("bus",)

    (first_batch,) = fixture.batches.list(fixture.project.id)
    empty = fixture.asset_ids[-1]
    correction = fixture.batches.create_correction(first_batch.id, "again", [empty])
    fixture.batches.approve(correction.id)
    (job,) = fixture.batches.jobs(correction.id)
    fixture.batches.start(correction.id)
    fixture.jobs.start(job.id)
    fixture.jobs.mark(job.id, empty, AssetProgress.SKIPPED)

    preview = fixture.releases.preview_split(dataset_id, whole, allow_unreviewed=True)
    release = fixture.releases.publish(dataset_id, "v1", split=whole, allow_unreviewed=True)
    reopened = preview.report.balance
    assert (reopened.train.negatives, reopened.train.unreviewed, reopened.train.eligible) == (
        1,
        1,
        4,
    )
    assert [one.train.prevalence for one in reopened.classes] == [0.0, 1 / 4, 3 / 4]
    assert fixture.releases.split_report(release.id) == preview.report

    fixture.jobs.complete(job.id)
    fixture.batches.complete(correction.id)
    fixture.datasets.promote(correction.id)
    assert fixture.releases.split_report(release.id) == preview.report, "a release never moves"
    fixture.close()


# --- a preview stores nothing ------------------------------------------------


def test_a_preview_leaves_every_table_and_blob_as_it_found_them(tmp_path: Path) -> None:
    fixture, dataset_id = _grouped_capture(tmp_path)
    before = _state(fixture)
    changes = fixture.datasets.changes(dataset_id)
    announced: list[DomainEvent] = []
    fixture.workspace.event_bus.subscribe(DomainEvent, announced.append)

    for seed in range(3):
        fixture.releases.preview_split(dataset_id, GROUPED_RECIPE.model_copy(update={"seed": seed}))

    assert fixture.releases.list(dataset_id) == []
    assert _state(fixture) == before
    assert fixture.datasets.changes(dataset_id) == changes
    assert announced == []
    fixture.close()


def test_a_publish_does_change_the_snapshot_the_preview_is_held_to(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    before = _state(fixture)
    announced: list[ReleasePublished] = []
    fixture.workspace.event_bus.subscribe(ReleasePublished, announced.append)

    fixture.releases.publish(dataset_id, "v1", split=RECIPE)

    after = _state(fixture)
    assert after["rows"]["release"] != before["rows"]["release"]
    assert len(after["blobs"]) == len(before["blobs"]) + 1
    assert len(announced) == 1
    fixture.close()


def test_a_refused_preview_stores_nothing_either(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    _work_in_correction(fixture)
    before = _state(fixture)
    announced: list[DomainEvent] = []
    fixture.workspace.event_bus.subscribe(DomainEvent, announced.append)

    with pytest.raises(ReleaseHasUnreviewedWork):
        fixture.releases.preview_split(fixture.dataset_id, RECIPE)

    assert _state(fixture) == before
    assert announced == []
    fixture.close()


def test_a_sequence_preview_stores_nothing(world: Releasing) -> None:
    _settled_clip(world, 30)
    before = _state(world)

    world.releases.preview_split(world.dataset_id, BLOCKED)

    assert world.releases.list(world.dataset_id) == []
    assert _state(world) == before


# --- a preview and a publication do not get in each other's way --------------


def test_another_client_can_write_mid_preview_and_the_preview_keeps_what_it_started_from(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    expected = fixture.releases.preview_split(dataset_id, RECIPE)
    removed: list[bool] = []
    build = rs.prepared_manifest

    def while_another_client_writes(*args: Any, **kwargs: Any) -> Any:
        if not removed:
            other = WorkspaceService.open(fixture.workspace.root)
            try:
                removed.append(DatasetService(other).remove_asset(dataset_id, fixture.asset_ids[0]))
            finally:
                other.close()
        return build(*args, **kwargs)

    monkeypatch.setattr(rs, "prepared_manifest", while_another_client_writes)

    during = fixture.releases.preview_split(dataset_id, RECIPE)

    assert removed == [True]
    assert during == expected
    after = fixture.releases.preview_split(dataset_id, RECIPE)
    assert after.asset_count == expected.asset_count - 1
    assert after.evidence_revision != expected.evidence_revision
    fixture.close()


def test_a_preview_needs_no_free_tag(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    fixture.releases.publish(dataset_id, "v1", split=RECIPE)

    preview = fixture.releases.preview_split(dataset_id, RECIPE)

    assert preview.report == fixture.releases.split_report(
        fixture.releases.get_by_tag(dataset_id, "v1").id
    )
    fixture.close()


def test_publishing_after_previews_is_byte_identical_to_publishing_without_them(
    tmp_path: Path,
) -> None:
    fixture, dataset_id = _grouped_capture(tmp_path)
    alone = fixture.releases.publish(dataset_id, "v1", split=GROUPED_RECIPE)
    blob = fixture.workspace.blob_store.get(alone.manifest_hash).read()
    for seed in range(4):
        fixture.releases.preview_split(dataset_id, GROUPED_RECIPE.model_copy(update={"seed": seed}))
    fixture.releases.preview_split(dataset_id, GROUPED_RECIPE)

    after = fixture.releases.publish(dataset_id, "v2", split=GROUPED_RECIPE)

    assert after.manifest_hash == alone.manifest_hash
    assert fixture.workspace.blob_store.get(after.manifest_hash).read() == blob
    assert fixture.releases.assignment(after.id) == fixture.releases.assignment(alone.id)
    assert fixture.releases.verify(after.id).ok
    fixture.close()


def test_an_asset_emptied_by_a_correction_that_skipped_it_counts_as_unreviewed(
    tmp_path: Path,
) -> None:
    fixture = _promoted_pair(tmp_path)
    whole = SplitRecipe(train=1.0, val=0.0, test=0.0)
    before = fixture.releases.preview_split(fixture.dataset_id, whole).report.balance.train
    assert (before.labeled, before.negatives, before.unreviewed) == (2, 1, 0)
    _, emptied, _ = fixture.assets
    correction, job = _correct(fixture, assets=[emptied])
    (label,) = fixture.annotations.for_asset(job.id, emptied)
    fixture.annotations.delete(job.id, [label.id])
    fixture.jobs.mark(job.id, emptied, AssetProgress.SKIPPED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(correction.id)

    after = fixture.releases.preview_split(
        fixture.dataset_id, whole, allow_unreviewed=True
    ).report.balance.train

    assert (after.labeled, after.negatives, after.unreviewed) == (1, 1, 1)
    fixture.close()
