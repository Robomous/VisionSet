"""Curation and correction-to-release integrity through the SDK.

`test_annotation_conformance.py` already proves that skipped and pre-labeled assets stay out of the
trunk and that a reviewed-empty asset survives to an export; this adds the curation side: the
membership log, remove and re-promote, what a published release keeps, corrections over promoted
assets, project isolation, tracks, and the release guard over unreviewed correction work.

Everything runs through the real services over a real workspace with real ingested images.
"""

from __future__ import annotations

import inspect
import threading
import warnings
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from tests.fixtures.annotation_conformance import CLASSES
from tests.fixtures.media import write_image
from tests.kernel.test_annotation_conformance import (
    ANNOTATED,
    PRE_LABELED,
    SKIPPED,
    UNANNOTATED,
    Fixture,
    _model_label,
    _tree_bytes,
    _valid,
)
from tests.kernel.test_track_service import Clip, World

from visionset.formats.coco import CocoExporter
from visionset.kernel import (
    AssetNotFound,
    AssetNotInBatch,
    BatchNotComplete,
    ReleaseHasDeletedLabels,
    ReleaseHasUnreviewedWork,
)
from visionset.kernel.adapters import sqlite_metadata_store
from visionset.kernel.domain import (
    CONSENT_MANIFEST_VERSION,
    AnnotationJob,
    Batch,
    GeometryType,
    LabelClass,
    QualityCode,
    Release,
    SplitRecipe,
    UnreviewedConsent,
    canonical_bytes,
)
from visionset.kernel.error_codes import error_code, error_detail
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services import (
    DatasetService,
    IngestService,
    ProjectService,
    QualityService,
    ReleaseService,
    SourceService,
)
from visionset.kernel.services import release_service as rs


def _operations(fixture: Fixture) -> list[str]:
    return [change.operation for change in fixture.datasets.changes(fixture.dataset_id)]


def _labels(fixture: Fixture, release: Release) -> dict[UUID, list[dict[str, object]]]:
    return {
        asset.asset_id: sorted(
            (
                {"class": item.label_class, "attributes": item.attributes}
                for item in asset.annotations
            ),
            key=repr,
        )
        for asset in fixture.releases.manifest(release.id).assets
    }


def _correct(
    fixture: Fixture, name: str = "fix", assets: list[UUID] | None = None
) -> tuple[Batch, AnnotationJob]:
    correction = fixture.batches.create_correction(fixture.batch_id, name, assets or [])
    return correction, fixture.working(correction.id)


class _Frozen:
    """Everything observable about a published release, captured to compare after the fact."""

    def __init__(self, fixture: Fixture, release: Release, out: Path) -> None:
        self.fixture = fixture
        self.release = release
        self.manifest = fixture.releases.manifest(release.id)
        self.bytes = fixture.workspace.blob_store.get(release.manifest_hash).read()
        fixture.releases.export(release.id, CocoExporter(), out, allow_lossy=True)
        self.out = out
        self.tree = _tree_bytes(out)

    def assert_unchanged(self, scratch: Path) -> None:
        fixture, release = self.fixture, self.release
        reread = fixture.releases.get(release.id)
        assert reread.manifest_hash == release.manifest_hash
        assert reread.asset_count == release.asset_count
        assert reread.annotation_count == release.annotation_count
        assert fixture.releases.manifest(release.id) == self.manifest
        assert fixture.workspace.blob_store.get(release.manifest_hash).read() == self.bytes
        assert canonical_bytes(self.manifest) == self.bytes
        verdict = fixture.releases.verify(release.id)
        assert verdict.ok
        fixture.releases.export(release.id, CocoExporter(), scratch, allow_lossy=True)
        assert _tree_bytes(scratch) == self.tree


# --- promotion: one gate, a union, and a log that records only what changed ---


def test_promotion_waits_for_completion_and_a_repeat_adds_nothing_and_logs_nothing(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=4)
    job = fixture.working()
    labeled, empty, skipped, guessed = fixture.assets
    fixture.annotations.add(job.id, [_valid(labeled, "sign")])
    fixture.jobs.mark(job.id, empty, ANNOTATED)
    fixture.jobs.mark(job.id, skipped, SKIPPED)
    fixture.annotations.enter_unreviewed(job.id, [_model_label(guessed)])
    assert fixture.progress_of(job, guessed) is PRE_LABELED

    with pytest.raises(BatchNotComplete):
        fixture.datasets.promote(fixture.batch_id)
    assert _operations(fixture) == []

    fixture.annotations.update(
        job.id,
        [
            item.model_copy(update={"attributes": {"tier": "b"}})
            for item in fixture.annotations.for_asset(job.id, guessed)
        ],
    )
    fixture.jobs.complete(job.id)
    fixture.batches.complete(fixture.batch_id)
    first = fixture.datasets.promote(fixture.batch_id)

    assert [asset.id for asset in first] == [labeled, empty, guessed]
    assert fixture.datasets.promote(fixture.batch_id) == []
    assert fixture.datasets.promote(fixture.batch_id) == []
    (entry,) = fixture.datasets.changes(fixture.dataset_id)
    assert entry.operation == "promote"
    assert entry.subject_ids == [fixture.batch_id, labeled, empty, guessed]
    assert fixture.datasets.member_asset_ids(fixture.dataset_id) == {labeled, empty, guessed}
    fixture.close()


# --- remove and re-promote ---


def test_remove_then_re_promote_keeps_an_ordered_append_only_log_and_every_label(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    kept, dropped = fixture.assets
    (label,) = fixture.annotations.add(job.id, [_valid(dropped, "sign")])
    fixture.jobs.mark(job.id, kept, ANNOTATED)
    fixture.close_out(job)
    dataset_id = fixture.dataset_id
    before = list(fixture.datasets.changes(dataset_id))

    assert fixture.datasets.remove_asset(dataset_id, dropped) is True

    assert fixture.datasets.member_asset_ids(dataset_id) == {kept}
    assert fixture.annotations.get(label.id) == label
    assert [asset.id for asset in fixture.batches.assets(fixture.batch_id)] == [kept, dropped]
    assert fixture.datasets.remove_asset(dataset_id, dropped) is False
    assert fixture.datasets.remove_asset(dataset_id, dropped) is False
    assert _operations(fixture) == ["promote", "remove_asset"]

    back = fixture.datasets.promote(fixture.batch_id)

    assert [asset.id for asset in back] == [dropped]
    assert fixture.datasets.member_asset_ids(dataset_id) == {kept, dropped}
    log = fixture.datasets.changes(dataset_id)
    assert [change.operation for change in log] == ["promote", "remove_asset", "promote"]
    assert [change.subject_ids for change in log] == [
        [fixture.batch_id, kept, dropped],
        [dropped],
        [fixture.batch_id, dropped],
    ]
    assert log[: len(before)] == before
    assert [change.occurred_at for change in log] == sorted(change.occurred_at for change in log)
    assert fixture.annotations.get(label.id) == label
    assert fixture.datasets.annotations_for(dataset_id, dropped) == [label]
    fixture.close()


def test_removing_an_asset_needs_no_confirmation_today(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1)
    job = fixture.working()
    fixture.jobs.mark(job.id, fixture.assets[0], ANNOTATED)
    fixture.close_out(job)

    assert not any(
        "confirm" in name for name in inspect.signature(fixture.datasets.remove_asset).parameters
    )
    assert fixture.datasets.remove_asset(fixture.dataset_id, fixture.assets[0]) is True
    fixture.close()


# --- a published release is not reached by anything that follows it ---


def test_a_published_release_stays_byte_identical_through_curation_correction_and_v2(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=3)
    job = fixture.working()
    first, second, third = fixture.assets
    fixture.annotations.add(job.id, [_valid(first, "sign"), _valid(second, "lane")])
    fixture.jobs.mark(job.id, third, ANNOTATED)
    fixture.close_out(job)
    frozen = _Frozen(
        fixture, fixture.releases.publish(fixture.dataset_id, "v1"), tmp_path / "frozen"
    )
    dataset_id = fixture.dataset_id
    steps = 0

    def still_frozen() -> None:
        nonlocal steps
        steps += 1
        frozen.assert_unchanged(tmp_path / f"again-{steps}")

    fixture.datasets.remove_asset(dataset_id, second)
    still_frozen()
    fixture.datasets.promote(fixture.batch_id)
    still_frozen()

    correction, fix_job = _correct(fixture, assets=[first, second])
    fixture.annotations.delete(
        fix_job.id, [item.id for item in fixture.annotations.for_asset(fix_job.id, second)]
    )
    fixture.jobs.mark(fix_job.id, second, ANNOTATED)
    fixture.jobs.complete(fix_job.id)
    fixture.batches.complete(correction.id)
    log_length = len(fixture.datasets.changes(dataset_id))
    assert fixture.datasets.promote(correction.id) == []
    assert len(fixture.datasets.changes(dataset_id)) == log_length
    still_frozen()

    fixture.schemas.create_version(
        fixture.project.id,
        [
            *[LabelClass.model_validate(c) for c in CLASSES],
            LabelClass(name="extra", geometries=(GeometryType.BBOX,)),
        ],
    )
    still_frozen()

    fixture.datasets.remove_asset(dataset_id, first)
    v2 = fixture.releases.publish(dataset_id, "v2")

    assert v2.manifest_hash != frozen.release.manifest_hash
    assert v2.asset_count == 2
    assert v2.annotation_count == 0
    still_frozen()
    fixture.close()


# --- corrections over promoted assets: the trunk is a live projection ---


def test_a_correction_edit_delete_and_model_proposal_show_in_the_trunk_as_saved(
    tmp_path: Path,
) -> None:
    """The trunk is a live projection of open work: the settled policy."""
    fixture = Fixture(tmp_path, images=3)
    job = fixture.working()
    edited, deleted, proposed = fixture.assets
    fixture.annotations.add(
        job.id, [_valid(edited, "sign"), _valid(deleted, "sign"), _valid(deleted, "lane")]
    )
    fixture.jobs.mark(job.id, proposed, ANNOTATED)
    fixture.close_out(job)
    dataset_id = fixture.dataset_id

    correction, fix_job = _correct(fixture)
    (sign,) = fixture.annotations.for_asset(fix_job.id, edited)
    fixture.annotations.update(fix_job.id, [sign.model_copy(update={"attributes": {"tier": "b"}})])
    gone = next(
        item
        for item in fixture.annotations.for_asset(fix_job.id, deleted)
        if item.label_class == "lane"
    )
    fixture.annotations.delete(fix_job.id, [gone.id])
    fixture.annotations.enter_unreviewed(fix_job.id, [_model_label(proposed)])

    assert fixture.progress_of(fix_job, proposed) is PRE_LABELED
    assert [a.attributes for a in fixture.datasets.annotations_for(dataset_id, edited)] == [
        {"tier": "b"}
    ]
    assert [a.label_class for a in fixture.datasets.annotations_for(dataset_id, deleted)] == [
        "sign"
    ]
    proposal = fixture.datasets.annotations_for(dataset_id, proposed)
    assert [a.provenance for a in proposal] == ["model"]
    assert fixture.datasets.member_asset_ids(dataset_id) == set(fixture.assets)
    with pytest.raises(BatchNotComplete):
        fixture.datasets.promote(correction.id)
    fixture.close()


def test_promoting_in_one_project_never_touches_another_and_foreign_assets_cannot_enter(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    mine = fixture.assets
    fixture.annotations.add(job.id, [_valid(mine[0], "sign")])
    fixture.jobs.mark(job.id, mine[1], ANNOTATED)

    other = fixture.projects.create("other")
    fixture.schemas.create_version(other.id, [LabelClass.model_validate(c) for c in CLASSES])
    incoming = tmp_path / "other-incoming"
    incoming.mkdir()
    for index in range(2):
        write_image(incoming / f"o-{index}.png", seed=100 + index)
    source = SourceService(fixture.workspace).register_images(other.id, incoming)
    run = IngestService(fixture.workspace).ingest(source.id, batch_name="other")
    assert run.batch_id is not None
    theirs = [asset.id for asset in fixture.batches.assets(run.batch_id)]
    their_dataset = fixture.projects.get_dataset(other.id).id

    draft = fixture.batches.create(fixture.project.id, "draft")
    with pytest.raises(AssetNotFound):
        fixture.batches.add_assets(draft.id, [theirs[0]])
    with pytest.raises(AssetNotFound):
        fixture.batches.create(fixture.project.id, "mixed", [mine[0], theirs[0]])

    fixture.close_out(job)
    assert fixture.datasets.member_asset_ids(their_dataset) == frozenset()
    assert fixture.datasets.changes(their_dataset) == []

    their_job = fixture.working(run.batch_id)
    for asset_id in theirs:
        fixture.jobs.mark(their_job.id, asset_id, ANNOTATED)
    fixture.close_out(their_job, run.batch_id)
    mine_log = list(fixture.datasets.changes(fixture.dataset_id))
    theirs_log = list(fixture.datasets.changes(their_dataset))
    assert fixture.datasets.member_asset_ids(fixture.dataset_id) == set(mine)
    assert fixture.datasets.member_asset_ids(their_dataset) == set(theirs)

    assert fixture.datasets.remove_asset(fixture.dataset_id, theirs[0]) is False
    assert fixture.datasets.remove_asset(their_dataset, mine[0]) is False
    assert fixture.datasets.remove_asset(fixture.dataset_id, mine[0]) is True

    assert fixture.datasets.member_asset_ids(their_dataset) == set(theirs)
    assert fixture.datasets.changes(their_dataset) == theirs_log
    assert fixture.datasets.changes(fixture.dataset_id)[: len(mine_log)] == mine_log
    assert len(fixture.datasets.changes(fixture.dataset_id)) == len(mine_log) + 1
    fixture.close()


def test_a_correction_that_skips_a_promoted_asset_leaves_it_a_member_and_in_the_next_release(
    tmp_path: Path,
) -> None:
    """Pins CURRENT behavior: promotion only adds, so skipping in a correction removes nothing."""
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    kept, doubted = fixture.assets
    fixture.annotations.add(job.id, [_valid(kept, "sign"), _valid(doubted, "sign")])
    fixture.close_out(job)
    dataset_id = fixture.dataset_id
    correction, fix_job = _correct(fixture)

    fixture.jobs.mark(fix_job.id, doubted, SKIPPED)
    fixture.jobs.complete(fix_job.id)
    fixture.batches.complete(correction.id)
    log_length = len(fixture.datasets.changes(dataset_id))

    assert fixture.datasets.promote(correction.id) == []
    assert len(fixture.datasets.changes(dataset_id)) == log_length
    assert fixture.datasets.member_asset_ids(dataset_id) == {kept, doubted}
    release = fixture.releases.publish(dataset_id, "after-skip")
    assert release.asset_count == 2
    assert sorted(_labels(fixture, release)) == sorted(fixture.assets)
    fixture.close()


def test_promoting_a_correction_re_admits_an_asset_a_curator_removed(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    kept, removed = fixture.assets
    fixture.annotations.add(job.id, [_valid(kept, "sign"), _valid(removed, "sign")])
    fixture.close_out(job)
    dataset_id = fixture.dataset_id
    assert fixture.datasets.remove_asset(dataset_id, removed) is True
    correction, fix_job = _correct(fixture)
    fixture.jobs.mark(fix_job.id, kept, ANNOTATED)
    fixture.jobs.mark(fix_job.id, removed, ANNOTATED)
    fixture.jobs.complete(fix_job.id)
    fixture.batches.complete(correction.id)

    assert [asset.id for asset in fixture.datasets.promote(correction.id)] == [removed]

    assert fixture.datasets.member_asset_ids(dataset_id) == {kept, removed}
    assert _operations(fixture) == ["promote", "remove_asset", "promote"]
    fixture.close()


def test_a_correction_cannot_carry_an_asset_the_parent_never_had(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    fixture.annotations.add(job.id, [_valid(fixture.assets[0], "sign")])
    fixture.jobs.mark(job.id, fixture.assets[1], ANNOTATED)
    fixture.close_out(job)
    other = fixture.projects.create("other")
    fixture.schemas.create_version(other.id, [LabelClass.model_validate(c) for c in CLASSES])
    incoming = tmp_path / "other-incoming"
    incoming.mkdir()
    write_image(incoming / "o.png", seed=200)
    source = SourceService(fixture.workspace).register_images(other.id, incoming)
    run = IngestService(fixture.workspace).ingest(source.id, batch_name="other")
    assert run.batch_id is not None
    (foreign,) = [asset.id for asset in fixture.batches.assets(run.batch_id)]
    batches_before = len(fixture.batches.list(fixture.project.id))

    with pytest.raises(AssetNotInBatch):
        fixture.batches.create_correction(fixture.batch_id, "fix", [fixture.assets[0], foreign])

    assert len(fixture.batches.list(fixture.project.id)) == batches_before
    fixture.close()


# --- tracks survive membership changes ---


def test_a_removed_and_re_promoted_member_keeps_its_track_and_annotation_consistent(
    tmp_path: Path,
) -> None:
    world = World(tmp_path)
    clip = world.clip((0, 1, 2))
    (job,) = world.working(clip.batch_id)
    detail = world.observed(job, clip, [0, 1, 2])
    world.jobs.complete(job.id)
    world.batches.complete(clip.batch_id)
    datasets, releases = DatasetService(world.workspace), ReleaseService(world.workspace)
    datasets.promote(clip.batch_id)
    dataset_id = ProjectService(world.workspace).get_dataset(world.project.id).id
    middle = clip.at(1).asset_id

    def observed_positions(tag: str) -> list[int]:
        release = releases.publish(dataset_id, tag)
        manifest = releases.manifest(release.id)
        (track,) = manifest.tracks
        held = {a.id for asset in manifest.assets for a in asset.annotations}
        assert {o.annotation_id for o in track.observations} <= held
        assert {o.asset_id for o in track.observations} <= {a.asset_id for a in manifest.assets}
        return sorted(o.position for o in track.observations)

    assert observed_positions("full") == [0, 1, 2]

    assert datasets.remove_asset(dataset_id, middle)
    assert [o.position for o in world.tracks.get(detail.track.id).observations] == [0, 1, 2]
    assert observed_positions("gap") == [0, 2]

    assert [asset.id for asset in datasets.promote(clip.batch_id)] == [middle]
    assert observed_positions("back") == [0, 1, 2]
    world.workspace.close()


# --- THE GUARD: a release refuses unreviewed work in an open batch unless consented ---


def _promoted_pair(tmp_path: Path) -> Fixture:
    fixture = Fixture(tmp_path, images=3)
    job = fixture.working()
    edited, deleted, third = fixture.assets
    fixture.annotations.add(job.id, [_valid(edited, "sign"), _valid(deleted, "sign")])
    fixture.jobs.mark(job.id, third, ANNOTATED)
    fixture.close_out(job)
    return fixture


def _work_in_correction(fixture: Fixture) -> tuple[Batch, AnnotationJob]:
    edited, deleted, third = fixture.assets
    correction, fix_job = _correct(fixture)
    (sign,) = fixture.annotations.for_asset(fix_job.id, edited)
    fixture.annotations.update(fix_job.id, [sign.model_copy(update={"attributes": {"tier": "b"}})])
    (victim,) = fixture.annotations.for_asset(fix_job.id, deleted)
    fixture.annotations.delete(fix_job.id, [victim.id])
    fixture.annotations.add(fix_job.id, [_valid(deleted, "lane")])
    fixture.annotations.enter_unreviewed(fix_job.id, [_model_label(third)])
    assert fixture.progress_of(fix_job, third) is PRE_LABELED
    return correction, fix_job


def test_a_release_during_an_open_correction_with_saved_work_is_refused_and_writes_nothing(
    tmp_path: Path,
) -> None:
    fixture = _promoted_pair(tmp_path)
    dataset_id = fixture.dataset_id
    reviewed = fixture.releases.publish(dataset_id, "reviewed")
    correction, _ = _work_in_correction(fixture)
    assert fixture.batches.get(correction.id).state.value == "in_annotation"

    with pytest.raises(ReleaseHasUnreviewedWork) as refused:
        fixture.releases.publish(dataset_id, "during")

    detail = error_detail(refused.value)
    assert error_code(refused.value) == "RELEASE_HAS_UNREVIEWED_WORK"
    assert detail is not None
    assert detail["asset_total"] == 3
    (listed,) = detail["batches"]
    assert listed["batch_id"] == str(correction.id)
    assert listed["batch_name"] == "fix"
    assert listed["asset_count"] == 3
    assert sorted(listed["asset_ids"]) == sorted(str(asset) for asset in fixture.assets)
    assert [release.tag for release in fixture.releases.list(dataset_id)] == ["reviewed"]
    fixture.releases.publish(dataset_id, "again", allow_unreviewed=True)
    assert fixture.releases.verify(reviewed.id).ok
    fixture.close()


def test_the_unreviewed_asset_list_is_capped_and_the_total_is_not(tmp_path: Path) -> None:
    count = 23
    fixture = Fixture(tmp_path, images=count)
    job = fixture.working()
    for asset in fixture.assets:
        fixture.annotations.add(job.id, [_valid(asset, "sign")])
    fixture.close_out(job)
    _, fix_job = _correct(fixture)
    for asset in fixture.assets:
        fixture.jobs.mark(fix_job.id, asset, SKIPPED)

    with pytest.raises(ReleaseHasUnreviewedWork) as refused:
        fixture.releases.publish(fixture.dataset_id, "during")

    detail = error_detail(refused.value)
    assert detail is not None
    assert detail["asset_total"] == count
    (listed,) = detail["batches"]
    assert listed["asset_count"] == count
    assert len(listed["asset_ids"]) == 20

    consented = fixture.releases.publish(fixture.dataset_id, "during", allow_unreviewed=True)
    recorded = fixture.releases.manifest(consented.id).unreviewed_consent
    assert recorded is not None
    assert recorded.asset_ids == tuple(sorted(fixture.assets, key=str))
    assert consented.unreviewed_asset_count == count
    fixture.close()


def test_a_skip_alone_in_an_open_correction_blocks(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    _, fix_job = _correct(fixture)
    fixture.jobs.mark(fix_job.id, fixture.assets[0], SKIPPED)

    with pytest.raises(ReleaseHasUnreviewedWork):
        fixture.releases.publish(fixture.dataset_id, "during")
    fixture.close()


def test_consent_is_recorded_in_the_new_manifest_and_leaves_earlier_releases_byte_identical(
    tmp_path: Path,
) -> None:
    fixture = _promoted_pair(tmp_path)
    dataset_id = fixture.dataset_id
    edited, deleted, third = fixture.assets
    reviewed = fixture.releases.publish(dataset_id, "reviewed", allow_unreviewed=True)
    plain = fixture.releases.manifest(reviewed.id)
    assert plain.unreviewed_consent is None
    assert plain.manifest_version < CONSENT_MANIFEST_VERSION
    assert reviewed.unreviewed_asset_count == 0
    reviewed_frozen = _Frozen(fixture, reviewed, tmp_path / "reviewed")
    correction, fix_job = _work_in_correction(fixture)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        during = fixture.releases.publish(dataset_id, "during", allow_unreviewed=True)

    during_manifest = fixture.releases.manifest(during.id)
    assert during_manifest.manifest_version == CONSENT_MANIFEST_VERSION
    assert during_manifest.unreviewed_consent == UnreviewedConsent(
        asset_ids=(edited, deleted, third)
    )
    assert during.unreviewed_asset_count == 3
    assert fixture.releases.verify(during.id).ok
    reviewed_frozen.assert_unchanged(tmp_path / "reviewed-again")

    during_labels = _labels(fixture, during)
    assert during_labels[edited] == [{"class": "sign", "attributes": {"tier": "b"}}]
    assert during_labels[deleted] == [{"class": "lane", "attributes": {"tier": "a"}}]
    proposal = next(
        asset.annotations
        for asset in fixture.releases.manifest(during.id).assets
        if asset.asset_id == third
    )
    assert [(a.label_class, a.provenance) for a in proposal] == [("sign", "model")]
    assert _labels(fixture, reviewed) == {
        edited: [{"class": "sign", "attributes": {"tier": "a"}}],
        deleted: [{"class": "sign", "attributes": {"tier": "a"}}],
        third: [],
    }
    during_frozen = _Frozen(fixture, during, tmp_path / "during")

    fixture.jobs.mark(fix_job.id, deleted, ANNOTATED)
    fixture.jobs.mark(fix_job.id, third, ANNOTATED)
    fixture.jobs.complete(fix_job.id)
    fixture.batches.complete(correction.id)
    fixture.datasets.promote(correction.id)
    after = fixture.releases.publish(dataset_id, "after")

    assert fixture.releases.manifest(after.id) == during_manifest.model_copy(
        update={"manifest_version": plain.manifest_version, "unreviewed_consent": None}
    )
    assert after.unreviewed_asset_count == 0
    during_frozen.assert_unchanged(tmp_path / "during-again")
    reviewed_frozen.assert_unchanged(tmp_path / "reviewed-final")
    fixture.close()


def test_completing_the_correction_lifts_the_refusal_without_consent(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    dataset_id = fixture.dataset_id
    edited, deleted, third = fixture.assets
    correction, fix_job = _work_in_correction(fixture)
    with pytest.raises(ReleaseHasUnreviewedWork):
        fixture.releases.publish(dataset_id, "during")

    fixture.annotations.add(fix_job.id, [_valid(edited, "lane")])
    fixture.jobs.mark(fix_job.id, deleted, ANNOTATED)
    fixture.jobs.mark(fix_job.id, third, ANNOTATED)
    fixture.jobs.complete(fix_job.id)
    fixture.batches.complete(correction.id)
    after = fixture.releases.publish(dataset_id, "after")

    assert after.annotation_count == 4
    fixture.close()


# --- a member emptied under open work would ship as a reviewed negative: no consent lifts it ---


def test_a_member_emptied_in_an_open_correction_is_refused_even_with_consent(
    tmp_path: Path,
) -> None:
    fixture = _promoted_pair(tmp_path)
    dataset_id = fixture.dataset_id
    deleted = fixture.assets[1]
    fixture.releases.publish(dataset_id, "reviewed")
    correction, fix_job = _correct(fixture)
    (victim,) = fixture.annotations.for_asset(fix_job.id, deleted)
    fixture.annotations.delete(fix_job.id, [victim.id])

    for consent in (False, True):
        with pytest.raises(ReleaseHasDeletedLabels) as refused:
            fixture.releases.publish(dataset_id, "during", allow_unreviewed=consent)
        assert error_code(refused.value) == "RELEASE_HAS_DELETED_LABELS"
        assert error_detail(refused.value) == {
            "batches": [
                {
                    "batch_id": str(correction.id),
                    "batch_name": "fix",
                    "asset_count": 1,
                    "asset_ids": [str(deleted)],
                }
            ],
            "batch_total": 1,
            "asset_total": 1,
        }
    assert [release.tag for release in fixture.releases.list(dataset_id)] == ["reviewed"]

    fixture.jobs.mark(fix_job.id, deleted, ANNOTATED)
    fixture.jobs.mark(fix_job.id, fixture.assets[2], ANNOTATED)
    fixture.jobs.complete(fix_job.id)
    fixture.batches.complete(correction.id)
    after = fixture.releases.publish(dataset_id, "after")
    assert _labels(fixture, after)[deleted] == []
    fixture.close()


def test_reassigning_the_job_keeps_a_member_emptied_under_open_work_refused(
    tmp_path: Path,
) -> None:
    fixture = _promoted_pair(tmp_path)
    dataset_id = fixture.dataset_id
    deleted = fixture.assets[1]
    _, fix_job = _correct(fixture)
    (victim,) = fixture.annotations.for_asset(fix_job.id, deleted)
    fixture.annotations.delete(fix_job.id, [victim.id])

    fixture.jobs.assign(fix_job.id, "ada")
    fixture.jobs.assign(fix_job.id, None)

    for consent in (False, True):
        with pytest.raises(ReleaseHasDeletedLabels):
            fixture.releases.publish(dataset_id, "during", allow_unreviewed=consent)
    fixture.close()


def test_a_negative_cleared_again_releases_and_an_emptied_labeled_member_refuses(
    tmp_path: Path,
) -> None:
    """Identical in every stored fact but what each asset carried when the correction began."""
    fixture = _promoted_pair(tmp_path)
    dataset_id = fixture.dataset_id
    first_job = fixture.batches.jobs(fixture.batch_id)[0]
    _, deleted, negative = fixture.assets
    _, fix_job = _correct(fixture)
    (added,) = fixture.annotations.add(fix_job.id, [_valid(negative, "sign")])
    fixture.annotations.delete(fix_job.id, [added.id])
    (victim,) = fixture.annotations.for_asset(fix_job.id, deleted)
    fixture.annotations.delete(fix_job.id, [victim.id])

    with fixture.workspace.unit_of_work() as uow:
        for asset in (deleted, negative):
            assert fixture.progress_of(fix_job, asset) is UNANNOTATED
            assert uow.asset_touched(fix_job.id, asset) is not None
            assert fixture.progress_of(first_job, asset) is ANNOTATED
            assert fixture.datasets.annotations_for(dataset_id, asset) == []

    with pytest.raises(ReleaseHasDeletedLabels) as refused:
        fixture.releases.publish(dataset_id, "during", allow_unreviewed=True)
    detail = error_detail(refused.value)
    assert detail is not None
    assert detail["asset_total"] == 1
    assert detail["batches"][0]["asset_ids"] == [str(deleted)]

    fixture.annotations.add(fix_job.id, [_valid(deleted, "lane")])
    during = fixture.releases.publish(dataset_id, "during", allow_unreviewed=True)
    labels = _labels(fixture, during)
    assert labels[negative] == []
    assert labels[deleted] == [{"class": "lane", "attributes": {"tier": "a"}}]
    recorded = fixture.releases.manifest(during.id).unreviewed_consent
    assert recorded is not None
    assert set(recorded.asset_ids) == {deleted, negative}
    fixture.close()


# --- a member emptied by work that then settled nothing reads as unreviewed, not as a negative ---


def _empty_in_correction(
    fixture: Fixture, asset: UUID, name: str = "fix"
) -> tuple[Batch, AnnotationJob]:
    correction, job = _correct(fixture, name, [asset])
    fixture.annotations.delete(
        job.id, [one.id for one in fixture.annotations.for_asset(job.id, asset)]
    )
    return correction, job


def _complete(fixture: Fixture, batch: Batch, job: AnnotationJob) -> None:
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)


def _skipped(fixture: Fixture, asset: UUID, name: str = "fix") -> Batch:
    correction, job = _empty_in_correction(fixture, asset, name)
    fixture.jobs.mark(job.id, asset, SKIPPED)
    _complete(fixture, correction, job)
    return correction


def _deleted(fixture: Fixture, asset: UUID, name: str = "fix") -> Batch:
    correction, _ = _empty_in_correction(fixture, asset, name)
    fixture.batches.delete(correction.id, confirm=True)
    return correction


def _emptied(fixture: Fixture) -> set[UUID]:
    with fixture.workspace.unit_of_work() as uow:
        return {one.asset_id for one in uow.emptied_without_review(fixture.assets)}


@pytest.mark.parametrize("leave", [_skipped, _deleted])
def test_a_member_emptied_by_a_skipped_or_deleted_correction_needs_consent(
    tmp_path: Path, leave: Callable[[Fixture, UUID], Batch]
) -> None:
    fixture = _promoted_pair(tmp_path)
    dataset_id = fixture.dataset_id
    emptied = fixture.assets[1]
    quality = QualityService(fixture.workspace)
    recipe = SplitRecipe(train=1.0, val=0.0, test=0.0, seed=1)

    correction = leave(fixture, emptied)

    for refused_call in (
        lambda: fixture.releases.publish(dataset_id, "without"),
        lambda: fixture.releases.preview_split(dataset_id, recipe),
    ):
        with pytest.raises(ReleaseHasUnreviewedWork, match="'fix'.*settled them as empty") as said:
            refused_call()
        assert error_detail(said.value) == {
            "batches": [
                {
                    "batch_id": str(correction.id),
                    "batch_name": "fix",
                    "asset_count": 1,
                    "asset_ids": [str(emptied)],
                }
            ],
            "batch_total": 1,
            "asset_total": 1,
        }
    report = quality.assess_dataset(dataset_id)
    (issue,) = [one for one in report.issues if one.code is QualityCode.UNREVIEWED_WORK]
    assert (issue.count, issue.evidence) == (1, (str(emptied),))
    (unlabeled,) = [one for one in report.issues if one.code is QualityCode.UNLABELED_ASSET]
    assert unlabeled.evidence == (str(emptied),)
    assert quality.assess_missing_annotations(dataset_id).reviewed_empty_assets == 1

    preview = fixture.releases.preview_split(dataset_id, recipe, allow_unreviewed=True)
    release = fixture.releases.publish(dataset_id, "with", allow_unreviewed=True, split=recipe)
    assert fixture.releases.manifest(release.id).unreviewed_consent == UnreviewedConsent(
        asset_ids=(emptied,)
    )
    assert release.unreviewed_asset_count == preview.unreviewed_asset_count == 1
    balance = fixture.releases.split_report(release.id).balance
    assert (balance.train.negatives, balance.train.unreviewed) == (1, 1)
    fixture.close()


def test_open_work_and_an_emptied_member_are_refused_together_and_counted_once(
    tmp_path: Path,
) -> None:
    fixture = _promoted_pair(tmp_path)
    edited, emptied, third = fixture.assets
    skipped = _skipped(fixture, emptied)
    again, job = _correct(fixture, "again", [emptied, third])
    fixture.jobs.mark(job.id, third, SKIPPED)

    with pytest.raises(ReleaseHasUnreviewedWork, match=r"open batch\(es\) 'again', and 1") as said:
        fixture.releases.publish(fixture.dataset_id, "v1")
    assert (said.value.asset_total, said.value.batch_total) == (2, 2)

    fixture.jobs.mark(job.id, emptied, SKIPPED)
    with pytest.raises(ReleaseHasUnreviewedWork) as said:
        fixture.releases.publish(fixture.dataset_id, "v1")
    detail = error_detail(said.value)
    assert detail is not None
    assert (detail["asset_total"], detail["batch_total"]) == (2, 1)
    assert detail["batches"][0]["batch_id"] == str(again.id) != str(skipped.id)

    fixture.annotations.add(
        fixture.working(
            fixture.batches.create_correction(fixture.batch_id, "edit", [edited]).id
        ).id,
        [_valid(edited, "lane")],
    )
    release = fixture.releases.publish(fixture.dataset_id, "v1", allow_unreviewed=True)
    assert release.unreviewed_asset_count == 3
    fixture.close()


@pytest.mark.parametrize("leave", [_skipped, _deleted])
@pytest.mark.parametrize("settle", ["marked empty", "labeled again"])
def test_settling_an_emptied_member_in_a_later_correction_lifts_it(
    tmp_path: Path, leave: Callable[[Fixture, UUID], Batch], settle: str
) -> None:
    fixture = _promoted_pair(tmp_path)
    emptied = fixture.assets[1]
    leave(fixture, emptied)

    later, job = _correct(fixture, "later", [emptied])
    assert _emptied(fixture) == {emptied}, "a seeded row judges nothing"
    if settle == "marked empty":
        fixture.jobs.mark(job.id, emptied, ANNOTATED)
    else:
        fixture.annotations.add(job.id, [_valid(emptied, "lane")])
    assert _emptied(fixture) == set()
    _complete(fixture, later, job)

    release = fixture.releases.publish(fixture.dataset_id, "v1")
    assert fixture.releases.manifest(release.id).unreviewed_consent is None
    fixture.close()


@pytest.mark.parametrize("leave", [_skipped, _deleted])
def test_a_later_batch_that_only_skips_does_not_settle_an_emptied_member(
    tmp_path: Path, leave: Callable[[Fixture, UUID], Batch]
) -> None:
    fixture = _promoted_pair(tmp_path)
    emptied = fixture.assets[1]
    leave(fixture, emptied)
    later, job = _correct(fixture, "later", [emptied])
    fixture.jobs.mark(job.id, emptied, SKIPPED)
    _complete(fixture, later, job)

    with pytest.raises(ReleaseHasUnreviewedWork):
        fixture.releases.publish(fixture.dataset_id, "v1")
    fixture.close()


def test_a_batch_that_only_seeded_the_labels_does_not_settle_what_another_emptied(
    tmp_path: Path,
) -> None:
    fixture = _promoted_pair(tmp_path)
    emptied = fixture.assets[1]
    seeded, seeded_job = _correct(fixture, "seeded", [emptied])
    _skipped(fixture, emptied)
    assert fixture.progress_of(seeded_job, emptied) is ANNOTATED
    _complete(fixture, seeded, seeded_job)

    assert _emptied(fixture) == {emptied}
    fixture.close()


def test_only_an_emptied_member_is_unreviewed_work_once_its_batch_is_completed(
    tmp_path: Path,
) -> None:
    """A negative cleared again, and labels a skip left in place, need no consent."""
    fixture = _promoted_pair(tmp_path)
    labeled, _, negative = fixture.assets
    correction, job = _correct(fixture, "fix", [labeled, negative])
    (added,) = fixture.annotations.add(job.id, [_valid(negative, "sign")])
    fixture.annotations.delete(job.id, [added.id])
    for asset in (labeled, negative):
        fixture.jobs.mark(job.id, asset, SKIPPED)
    _complete(fixture, correction, job)

    assert _emptied(fixture) == set()
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    assert release.unreviewed_asset_count == 0
    fixture.close()


@pytest.mark.parametrize("leave", [_skipped, _deleted])
def test_a_removed_member_blocks_nothing_and_its_evidence_returns_with_it(
    tmp_path: Path, leave: Callable[[Fixture, UUID], Batch]
) -> None:
    fixture = _promoted_pair(tmp_path)
    dataset_id = fixture.dataset_id
    emptied = fixture.assets[1]
    fixture.datasets.remove_asset(dataset_id, emptied)
    leave(fixture, emptied)
    fixture.releases.publish(dataset_id, "out")

    fixture.datasets.promote(fixture.batch_id)

    with pytest.raises(ReleaseHasUnreviewedWork):
        fixture.releases.publish(dataset_id, "back")
    fixture.close()


def test_a_deleted_batch_needs_consent_only_for_the_asset_it_left_empty(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    labeled, emptied, negative = fixture.assets
    correction, job = _correct(fixture)
    (sign,) = fixture.annotations.for_asset(job.id, labeled)
    fixture.annotations.update(job.id, [sign.model_copy(update={"attributes": {"tier": "b"}})])
    (victim,) = fixture.annotations.for_asset(job.id, emptied)
    fixture.annotations.delete(job.id, [victim.id])
    fixture.jobs.mark(job.id, negative, SKIPPED)
    fixture.batches.delete(correction.id, confirm=True)
    assert _emptied(fixture) == {emptied}
    fixture.datasets.remove_asset(fixture.dataset_id, emptied)
    fixture.releases.publish(fixture.dataset_id, "edited")

    later, job = _empty_in_correction(fixture, labeled, "later")
    fixture.jobs.mark(job.id, labeled, ANNOTATED)
    _complete(fixture, later, job)

    release = fixture.releases.publish(fixture.dataset_id, "confirmed")
    assert release.unreviewed_asset_count == 0
    fixture.close()


@pytest.mark.parametrize("ending", ["skipped", "deleted"])
def test_a_label_added_between_does_not_hide_what_a_deleted_batch_emptied(
    tmp_path: Path, ending: str
) -> None:
    """The first correction goes while a second one's label is on the image it emptied."""
    fixture = _promoted_pair(tmp_path)
    emptied = fixture.assets[1]
    first, _ = _empty_in_correction(fixture, emptied, "first")
    second, job = _correct(fixture, "second", [emptied])
    (label,) = fixture.annotations.add(job.id, [_valid(emptied, "lane")])
    fixture.batches.delete(first.id, confirm=True)
    assert _emptied(fixture) == set()

    fixture.annotations.delete(job.id, [label.id])
    if ending == "skipped":
        fixture.jobs.mark(job.id, emptied, SKIPPED)
        _complete(fixture, second, job)
    else:
        fixture.batches.delete(second.id, confirm=True)

    with pytest.raises(ReleaseHasUnreviewedWork, match="'first'"):
        fixture.releases.publish(fixture.dataset_id, "v1")
    release = fixture.releases.publish(fixture.dataset_id, "v1", allow_unreviewed=True)
    assert fixture.releases.manifest(release.id).unreviewed_consent == UnreviewedConsent(
        asset_ids=(emptied,)
    )
    fixture.close()


@pytest.mark.parametrize("other", ["deleted", "open"])
def test_a_member_emptied_under_open_work_is_not_reported_as_unreviewed_work_too(
    tmp_path: Path, other: str
) -> None:
    fixture = _promoted_pair(tmp_path)
    emptied = fixture.assets[1]
    beside, beside_job = _correct(fixture, "beside", [emptied])
    _empty_in_correction(fixture, emptied, "open")
    if other == "deleted":
        fixture.jobs.mark(beside_job.id, emptied, UNANNOTATED)
        fixture.batches.delete(beside.id, confirm=True)
    else:
        _, late_job = _correct(fixture, "late", [emptied])
        fixture.jobs.mark(late_job.id, emptied, SKIPPED)

    issues = QualityService(fixture.workspace).assess_dataset(fixture.dataset_id).issues
    codes = [one.code for one in issues if str(emptied) in one.evidence]
    assert QualityCode.MEMBER_EMPTIED_UNDER_OPEN_WORK in codes
    assert QualityCode.UNREVIEWED_WORK not in codes
    for consent in (False, True):
        with pytest.raises(ReleaseHasDeletedLabels):
            fixture.releases.publish(fixture.dataset_id, "v1", allow_unreviewed=consent)
    fixture.close()


def test_evidence_is_read_for_more_assets_than_one_statement_binds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sqlite_metadata_store, "_ID_CHUNK", 1)
    fixture = _promoted_pair(tmp_path)
    for at, asset in enumerate(fixture.assets[:2]):
        _skipped(fixture, asset, f"fix {at}")
    assert _emptied(fixture) == set(fixture.assets[:2])
    fixture.close()


def test_a_draft_an_untouched_approved_correction_and_no_correction_do_not_block(
    tmp_path: Path,
) -> None:
    fixture = _promoted_pair(tmp_path)
    dataset_id = fixture.dataset_id
    fixture.releases.publish(dataset_id, "none")

    draft = fixture.batches.create_correction(fixture.batch_id, "draft")
    fixture.releases.publish(dataset_id, "draft")

    fixture.batches.approve(draft.id)
    fixture.releases.publish(dataset_id, "approved")

    fixture.batches.start(draft.id)
    (job,) = fixture.batches.jobs(draft.id)
    fixture.jobs.start(job.id)
    fixture.jobs.mark(job.id, fixture.assets[0], ANNOTATED)
    fixture.releases.publish(dataset_id, "restated")
    fixture.close()


def test_an_ordinary_open_batch_with_saved_work_over_a_member_blocks(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    edited = fixture.assets[0]
    batch = fixture.batches.create(fixture.project.id, "ordinary", [edited])
    assert batch.parent_batch_id is None
    job = fixture.working(batch.id)
    fixture.releases.publish(fixture.dataset_id, "untouched")
    (sign,) = fixture.annotations.for_asset(job.id, edited)
    fixture.annotations.update(job.id, [sign.model_copy(update={"attributes": {"tier": "b"}})])

    with pytest.raises(ReleaseHasUnreviewedWork) as refused:
        fixture.releases.publish(fixture.dataset_id, "during")

    detail = error_detail(refused.value)
    assert detail is not None
    (listed,) = detail["batches"]
    assert listed["batch_id"] == str(batch.id)
    assert listed["batch_name"] == "ordinary"
    assert [release.tag for release in fixture.releases.list(fixture.dataset_id)] == ["untouched"]
    fixture.close()


def test_work_in_an_open_batch_on_a_removed_member_does_not_block(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    edited = fixture.assets[0]
    _, fix_job = _correct(fixture, assets=[edited])
    fixture.jobs.mark(fix_job.id, edited, SKIPPED)
    with pytest.raises(ReleaseHasUnreviewedWork):
        fixture.releases.publish(fixture.dataset_id, "blocked")

    assert fixture.datasets.remove_asset(fixture.dataset_id, edited) is True

    release = fixture.releases.publish(fixture.dataset_id, "after-removal")
    assert release.asset_count == 2
    fixture.close()


def test_one_asset_in_two_open_batches_is_counted_once_in_the_total(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    shared = fixture.assets[0]
    for name in ("fix-a", "fix-b"):
        _, fix_job = _correct(fixture, name, [shared])
        fixture.jobs.mark(fix_job.id, shared, SKIPPED)

    with pytest.raises(ReleaseHasUnreviewedWork) as refused:
        fixture.releases.publish(fixture.dataset_id, "during")

    detail = error_detail(refused.value)
    assert detail is not None
    assert detail["asset_total"] == 1
    assert detail["batch_total"] == 2
    assert sorted(item["batch_name"] for item in detail["batches"]) == ["fix-a", "fix-b"]
    assert all(item["asset_count"] == 1 for item in detail["batches"])
    fixture.close()


def test_the_blocking_batch_list_is_capped_and_the_total_is_not(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    shared = fixture.assets[0]
    for index in range(23):
        batch = fixture.batches.create(fixture.project.id, f"open-{index}", [shared])
        job = fixture.working(batch.id)
        fixture.jobs.mark(job.id, shared, SKIPPED)

    with pytest.raises(ReleaseHasUnreviewedWork) as refused:
        fixture.releases.publish(fixture.dataset_id, "during")

    detail = error_detail(refused.value)
    assert detail is not None
    assert detail["batch_total"] == 23
    assert detail["asset_total"] == 1
    assert len(detail["batches"]) == 20
    assert str(refused.value).count("open-") == 20
    assert "3 more" in str(refused.value)
    fixture.close()


def test_an_edit_racing_the_guard_cannot_slip_into_an_unconsented_release(tmp_path: Path) -> None:
    fixture = _promoted_pair(tmp_path)
    edited = fixture.assets[0]
    _, fix_job = _correct(fixture)
    (sign,) = fixture.annotations.for_asset(fix_job.id, edited)
    failures: list[BaseException] = []

    def edit() -> None:
        try:
            fixture.annotations.update(
                fix_job.id, [sign.model_copy(update={"attributes": {"tier": "b"}})]
            )
        except BaseException as exc:  # noqa: BLE001
            failures.append(exc)

    racer = threading.Thread(target=edit)
    original = rs._unreviewed_consent
    held_during_publish: list[bool] = []

    def guard_then_edit(
        uow: UnitOfWork, dataset_id: UUID, *, allow_unreviewed: bool
    ) -> UnreviewedConsent | None:
        consent = original(uow, dataset_id, allow_unreviewed=allow_unreviewed)
        racer.start()
        racer.join(0.5)
        held_during_publish.append(racer.is_alive())
        return consent

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(rs, "_unreviewed_consent", guard_then_edit)
        release = fixture.releases.publish(fixture.dataset_id, "racy")
    racer.join(30)

    assert held_during_publish == [True]
    assert failures == []
    assert _labels(fixture, release)[edited] == [{"class": "sign", "attributes": {"tier": "a"}}]
    assert [a.attributes for a in fixture.datasets.annotations_for(fixture.dataset_id, edited)] == [
        {"tier": "b"}
    ]
    with pytest.raises(ReleaseHasUnreviewedWork):
        fixture.releases.publish(fixture.dataset_id, "after-the-edit")
    fixture.close()


# --- track edits are work too: each stamps the asset, so an open batch holding one blocks ---


def _promoted_clip(tmp_path: Path, shape: str) -> tuple[World, Clip, dict[str, Any]]:
    world = World(tmp_path)
    clip = world.clip((0, 1, 2))
    (job,) = world.working(clip.batch_id)
    state: dict[str, Any] = {}
    if shape in {"observe", "start"}:
        state["main"] = world.observed(job, clip, [0, 1]).track
        state["loose"] = world.box(job, clip.at(2).asset_id)
    elif shape == "merge":
        state["main"] = world.observed(job, clip, [0, 1]).track
        state["other"] = world.observed(job, clip, [2]).track
    else:
        state["main"] = world.observed(job, clip, [0, 1, 2]).track
    world.jobs.complete(job.id)
    world.batches.complete(clip.batch_id)
    DatasetService(world.workspace).promote(clip.batch_id)
    return world, clip, state


@pytest.mark.parametrize("operation", ["observe", "start", "unobserve", "merge", "split", "delete"])
def test_a_track_edit_in_an_open_batch_blocks_a_release(tmp_path: Path, operation: str) -> None:
    world, clip, state = _promoted_clip(tmp_path, operation)
    releases = ReleaseService(world.workspace)
    dataset_id = ProjectService(world.workspace).get_dataset(world.project.id).id
    batch = world.batches.create_correction(clip.batch_id, "track-fix")
    (fix_job,) = world.working(batch.id)
    releases.publish(dataset_id, "before")
    main = state["main"].id

    if operation == "observe":
        world.tracks.observe(fix_job.id, main, clip.at(2).id, state["loose"].id)
    elif operation == "start":
        world.tracks.start(fix_job.id, clip.at(2).id, state["loose"].id)
    elif operation == "unobserve":
        world.tracks.unobserve(fix_job.id, main, clip.at(1).id)
    elif operation == "merge":
        world.tracks.merge(fix_job.id, main, state["other"].id)
    elif operation == "split":
        world.tracks.split(fix_job.id, main, clip.at(1).id)
    else:
        world.tracks.delete(fix_job.id, main)

    with pytest.raises(ReleaseHasUnreviewedWork) as refused:
        releases.publish(dataset_id, "during")

    detail = error_detail(refused.value)
    assert detail is not None
    assert detail["batches"][0]["batch_id"] == str(batch.id)
    world.workspace.close()


def test_deleting_a_track_with_its_annotations_in_an_open_batch_refuses_even_with_consent(
    tmp_path: Path,
) -> None:
    world, clip, state = _promoted_clip(tmp_path, "delete")
    releases = ReleaseService(world.workspace)
    dataset_id = ProjectService(world.workspace).get_dataset(world.project.id).id
    batch = world.batches.create_correction(clip.batch_id, "track-fix")
    (fix_job,) = world.working(batch.id)

    world.tracks.delete_with_annotations(fix_job.id, state["main"].id)

    with pytest.raises(ReleaseHasDeletedLabels) as refused:
        releases.publish(dataset_id, "during", allow_unreviewed=True)
    detail = error_detail(refused.value)
    assert detail is not None
    assert detail["asset_total"] == 3
    assert detail["batches"][0]["batch_id"] == str(batch.id)
    world.workspace.close()


# --- an open job over a promoted asset gates nothing about the trunk or releases ---


def test_an_untouched_open_correction_job_does_not_block_remove_promote_or_publish(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    first, second = fixture.assets
    fixture.annotations.add(job.id, [_valid(first, "sign")])
    fixture.jobs.mark(job.id, second, ANNOTATED)
    fixture.close_out(job)
    dataset_id = fixture.dataset_id
    correction, fix_job = _correct(fixture)
    assert fixture.batches.get(correction.id).state.value == "in_annotation"

    assert fixture.datasets.remove_asset(dataset_id, first) is True
    assert fixture.datasets.member_asset_ids(dataset_id) == {second}
    (back,) = fixture.datasets.promote(fixture.batch_id)
    assert back.id == first
    release = fixture.releases.publish(dataset_id, "while-open")

    assert release.asset_count == 2
    assert fixture.batches.get(correction.id).state.value == "in_annotation"
    assert fixture.jobs.get(fix_job.id).state.value == "in_progress"
    with pytest.raises(BatchNotComplete):
        fixture.datasets.promote(correction.id)
    fixture.annotations.add(fix_job.id, [_valid(second, "lane")])
    assert [a.label_class for a in fixture.datasets.annotations_for(dataset_id, second)] == ["lane"]
    fixture.close()
