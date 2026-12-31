"""The quality report: golden datasets, false-positive guards and the single-owner rule.

Everything runs through the real services over a real workspace with ingested images, and the
report is compared with what the enforcing code does (publish, verify, the export rows), never with
a second implementation of the rule.
"""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.formats.test_coco_panoptic import CAR, HOLED, ROAD
from tests.formats.test_coco_panoptic import _annotation as _panoptic
from tests.formats.test_ultralytics import Fixture as PanopticFixture
from tests.kernel.test_annotation_conformance import (
    _CLASSES,
    ANNOTATED,
    SKIPPED,
    Fixture,
    _valid,
)

from visionset.formats.classification_dir import ClassificationDirExporter
from visionset.formats.coco import CocoExporter
from visionset.formats.coco_panoptic import CocoPanopticExporter
from visionset.formats.yolov5_yaml import Yolov5YamlExporter
from visionset.kernel import (
    CalibrationMissing,
    ReleaseHasDeletedLabels,
    ReleaseHasUnreviewedWork,
)
from visionset.kernel.domain import (
    EVIDENCE_CAP,
    Annotation,
    Asset,
    Cuboid3DGeometry,
    DatasetMember,
    LabelClass,
    ModalityCompatibility,
    QualityCode,
    QualityReport,
    QualityScope,
    QualitySeverity,
    Release,
    SplitRecipe,
    canonical_bytes,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.services import QualityService, ReleaseService
from visionset.kernel.services import quality_service as qs

SIGN_ONLY = [one for one in _CLASSES if one.name == "sign"]
SIGN_AND_LANE = [one for one in _CLASSES if one.name in {"sign", "lane"}]


def _codes(report: QualityReport, severity: QualitySeverity | None = None) -> list[str]:
    return [one.code for one in report.issues if severity is None or one.severity is severity]


def _issue(report: QualityReport, code: str):  # type: ignore[no-untyped-def]
    (found,) = [one for one in report.issues if one.code == code]
    return found


def _publishable(
    tmp_path: Path,
    *,
    images: int = 3,
    classes: list[LabelClass] = SIGN_ONLY,
    narrowed: bool = False,
) -> tuple[Fixture, list[UUID]]:
    """A dataset whose first images are labelled and whose last one is a reviewed negative.

    ``narrowed`` publishes a schema without ``sign`` after the batch pinned the old one, so the
    promoted labels are ones the active schema rejects.
    """
    fixture = Fixture(tmp_path, images=images, classes=classes)
    job = fixture.working()
    if narrowed:
        fixture.schemas.create_version(
            fixture.project.id,
            [one for one in classes if one.name != "sign"],
            allow_destructive=True,
        )
    *labelled, negative = fixture.assets
    for asset in labelled:
        fixture.annotations.add(job.id, [_valid(asset, "sign")])
    fixture.jobs.mark(job.id, negative, ANNOTATED)
    fixture.close_out(job)
    return fixture, list(fixture.assets)


def _quality(fixture: Fixture) -> QualityService:
    return QualityService(fixture.workspace)


def _add_member(fixture: Fixture, *, content_hash: str | None = None, size: bool = True) -> UUID:
    """A trunk member that no batch ever settled, optionally sharing another asset's bytes."""
    (template,) = [a for a in fixture.batches.assets(fixture.batch_id)][:1]
    with fixture.workspace.unit_of_work() as uow:
        asset = uow.assets.add(
            Asset(
                project_id=fixture.project.id,
                content_hash=content_hash or uuid4().hex + uuid4().hex,
                uri=f"/elsewhere/{uuid4().hex}.png",
                width=template.width if size else None,
                height=template.height if size else None,
            )
        )
        uow.dataset_members.add(DatasetMember(dataset_id=fixture.dataset_id, asset_id=asset.id))
    return asset.id


# --- golden clean ---------------------------------------------------------------------------


def test_a_clean_dataset_has_no_blocking_or_warning_issue_and_a_reviewed_negative_is_not_flagged(
    tmp_path: Path,
) -> None:
    fixture, assets = _publishable(tmp_path)
    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    assert report.scope is QualityScope.DRAFT
    assert report.assets == len(assets) == 3
    assert report.counts.blocking == 0
    assert report.counts.warning == 0
    assert "UNLABELED_ASSET" not in _codes(report)
    assert [(c.label_class, c.annotations, c.assets) for c in report.class_counts] == [
        ("sign", 2, 2)
    ]
    document = report.model_dump(mode="json")
    # No time in the body: two runs over the same content must be byte-identical.
    assert set(document) == {
        "version",
        "scope",
        "subject_id",
        "format",
        "target",
        "assets",
        "issues",
        "counts",
        "class_counts",
        "truncated",
        "limits",
    }
    assert document["version"] == 1
    fixture.close()


def test_a_clean_release_is_clean_and_a_target_with_full_support_adds_nothing(
    tmp_path: Path,
) -> None:
    fixture, _ = _publishable(tmp_path)
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    quality = _quality(fixture)

    plain = quality.assess_release(release.id)
    targeted = quality.assess_release(release.id, exporter=CocoExporter())

    assert plain.counts.blocking == plain.counts.warning == 0
    assert _codes(plain) == ["SPLIT_NOT_DEFINED"]
    assert targeted.scope is QualityScope.TARGET
    assert targeted.format == "coco"
    assert _codes(targeted) == ["SPLIT_NOT_DEFINED"]
    fixture.close()


# --- golden dirty ---------------------------------------------------------------------------


def test_a_dirty_draft_reports_exactly_the_seeded_defects(tmp_path: Path) -> None:
    fixture, assets = _publishable(tmp_path, classes=SIGN_AND_LANE, narrowed=True)
    unlabeled = _add_member(fixture)
    correction = fixture.batches.create_correction(fixture.batch_id, "fix", [])
    fix_job = fixture.working(correction.id)
    fixture.jobs.mark(fix_job.id, assets[0], SKIPPED)

    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    assert _codes(report) == [
        "ANNOTATION_SCHEMA_VIOLATION",
        "MEDIA_MISSING",
        "UNREVIEWED_WORK",
        "CLASS_WITHOUT_EXAMPLES",
        "UNLABELED_ASSET",
    ]
    by_code = {one.code: one for one in report.issues}
    assert by_code["ANNOTATION_SCHEMA_VIOLATION"].severity is QualitySeverity.BLOCKING
    assert by_code["ANNOTATION_SCHEMA_VIOLATION"].evidence == ("sign",)
    assert by_code["ANNOTATION_SCHEMA_VIOLATION"].count == 2
    assert by_code["ANNOTATION_SCHEMA_VIOLATION"].guard == "RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA"
    assert by_code["UNREVIEWED_WORK"].guard == "RELEASE_HAS_UNREVIEWED_WORK"
    assert by_code["UNREVIEWED_WORK"].consent == "allow_unreviewed"
    assert by_code["UNREVIEWED_WORK"].evidence == (str(assets[0]),)
    remedy = by_code["UNREVIEWED_WORK"].remedy
    assert "Complete or correct the open batches" in remedy
    assert by_code["MEDIA_MISSING"].evidence == (str(unlabeled),)
    assert by_code["MEDIA_MISSING"].guard is None
    assert by_code["UNLABELED_ASSET"].evidence == (str(unlabeled),)
    assert by_code["CLASS_WITHOUT_EXAMPLES"].evidence == ("lane",)
    assert (report.counts.blocking, report.counts.warning) == (3, 2)
    fixture.close()


def test_a_class_declared_but_never_used_is_a_warning_with_the_class_as_evidence(
    tmp_path: Path,
) -> None:
    fixture, _ = _publishable(tmp_path, classes=SIGN_AND_LANE)
    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    found = _issue(report, "CLASS_WITHOUT_EXAMPLES")
    assert found.severity is QualitySeverity.WARNING
    assert found.evidence == ("lane",)
    assert report.counts.blocking == 0

    # A release reads the class from the schema its manifest froze.
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    frozen = _issue(_quality(fixture).assess_release(release.id), "CLASS_WITHOUT_EXAMPLES")
    assert frozen.evidence == ("lane",)
    assert frozen.scope is QualityScope.RELEASE
    fixture.close()


def test_an_empty_dataset_is_blocking_and_enforced_by_the_empty_release_guard(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=1)
    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    found = _issue(report, "DATASET_EMPTY")
    assert found.severity is QualitySeverity.BLOCKING
    assert found.guard == "EMPTY_RELEASE"
    assert report.assets == 0
    fixture.close()


# --- false positives ------------------------------------------------------------------------


def test_skipped_assets_never_reach_the_trunk_and_so_are_never_reported(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=3, classes=SIGN_ONLY)
    job = fixture.working()
    kept, skipped, negative = fixture.assets
    fixture.annotations.add(job.id, [_valid(kept, "sign")])
    fixture.jobs.mark(job.id, skipped, SKIPPED)
    fixture.jobs.mark(job.id, negative, ANNOTATED)
    fixture.close_out(job)

    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    assert report.assets == 2
    assert report.counts.blocking == report.counts.warning == 0
    assert str(skipped) not in {e for one in report.issues for e in one.evidence}
    fixture.close()


def test_a_removed_member_is_not_counted_and_its_flag_goes_with_it(tmp_path: Path) -> None:
    fixture, _ = _publishable(tmp_path)
    stray = _add_member(fixture)
    flagged = _quality(fixture).assess_dataset(fixture.dataset_id)
    assert _issue(flagged, "UNLABELED_ASSET").evidence == (str(stray),)
    assert flagged.assets == 4

    fixture.datasets.remove_asset(fixture.dataset_id, stray)
    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    assert "UNLABELED_ASSET" not in _codes(report)
    assert report.assets == 3
    fixture.close()


def test_an_untouched_open_correction_is_not_unreviewed_work(tmp_path: Path) -> None:
    fixture, _ = _publishable(tmp_path)
    correction = fixture.batches.create_correction(fixture.batch_id, "fix", [])
    fixture.working(correction.id)

    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    assert "UNREVIEWED_WORK" not in _codes(report)
    fixture.close()


# --- one owner: the report and the publish guard agree --------------------------------------


@pytest.mark.parametrize("touch", [False, True])
def test_the_report_names_unreviewed_work_exactly_when_publish_refuses(
    tmp_path: Path, touch: bool
) -> None:
    fixture, assets = _publishable(tmp_path)
    correction = fixture.batches.create_correction(fixture.batch_id, "fix", [])
    fix_job = fixture.working(correction.id)
    if touch:
        fixture.jobs.mark(fix_job.id, assets[0], SKIPPED)
        fixture.jobs.mark(fix_job.id, assets[1], SKIPPED)
    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    try:
        fixture.releases.publish(fixture.dataset_id, "v1")
        refused = None
    except ReleaseHasUnreviewedWork as exc:
        refused = exc

    assert (refused is not None) == ("UNREVIEWED_WORK" in _codes(report))
    if refused is not None:
        found = _issue(report, "UNREVIEWED_WORK")
        assert found.count == refused.asset_total
        assert found.evidence_total == refused.asset_total
        assert found.guard == "RELEASE_HAS_UNREVIEWED_WORK"
    fixture.close()


def test_a_member_emptied_under_open_work_is_reported_with_the_guard_consent_never_lifts(
    tmp_path: Path,
) -> None:
    fixture, assets = _publishable(tmp_path)
    correction = fixture.batches.create_correction(fixture.batch_id, "fix", [])
    fix_job = fixture.working(correction.id)
    (victim,) = fixture.annotations.for_asset(fix_job.id, assets[0])
    fixture.annotations.delete(fix_job.id, [victim.id])
    fixture.jobs.mark(fix_job.id, assets[1], SKIPPED)

    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    emptied = _issue(report, "MEMBER_EMPTIED_UNDER_OPEN_WORK")
    assert emptied.guard == "RELEASE_HAS_DELETED_LABELS"
    assert emptied.consent is None
    assert emptied.evidence == (str(assets[0]),)
    unreviewed = _issue(report, "UNREVIEWED_WORK")
    assert unreviewed.consent == "allow_unreviewed"
    assert unreviewed.evidence == (str(assets[1]),)
    for consent in (False, True):
        with pytest.raises(ReleaseHasDeletedLabels) as refused:
            fixture.releases.publish(fixture.dataset_id, "v1", allow_unreviewed=consent)
        assert refused.value.asset_total == emptied.count
    fixture.close()


def test_the_report_names_a_schema_violation_exactly_when_publish_refuses(
    tmp_path: Path,
) -> None:
    from visionset.kernel import ReleaseContentWouldViolateSchema

    clean, _ = _publishable(tmp_path / "clean", classes=SIGN_AND_LANE)
    assert "ANNOTATION_SCHEMA_VIOLATION" not in _codes(
        _quality(clean).assess_dataset(clean.dataset_id)
    )
    clean.releases.publish(clean.dataset_id, "fine")
    clean.close()
    fixture, _ = _publishable(tmp_path / "bad", classes=SIGN_AND_LANE, narrowed=True)
    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    with pytest.raises(ReleaseContentWouldViolateSchema) as refused:
        fixture.releases.publish(fixture.dataset_id, "bad")
    found = _issue(report, "ANNOTATION_SCHEMA_VIOLATION")
    assert found.count == sum(one.annotations for one in refused.value.blockers)
    assert found.evidence == tuple(one.label_class for one in refused.value.blockers)
    fixture.close()


def test_the_unreviewed_evidence_is_capped_and_the_total_is_not(tmp_path: Path) -> None:
    count = EVIDENCE_CAP + 3
    fixture = Fixture(tmp_path, images=count, classes=SIGN_ONLY)
    job = fixture.working()
    for asset in fixture.assets:
        fixture.annotations.add(job.id, [_valid(asset, "sign")])
    fixture.close_out(job)
    correction = fixture.batches.create_correction(fixture.batch_id, "fix", [])
    fix_job = fixture.working(correction.id)
    for asset in fixture.assets:
        fixture.jobs.mark(fix_job.id, asset, SKIPPED)

    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    found = _issue(report, "UNREVIEWED_WORK")
    assert found.count == found.evidence_total == count
    assert len(found.evidence) == EVIDENCE_CAP
    assert found.truncated
    assert report.truncated
    assert list(found.evidence) == sorted(found.evidence)
    fixture.close()


# --- release scope: reads, never writes -----------------------------------------------------


def test_a_missing_blob_in_a_release_is_blocking_and_a_corrupt_one_is_not_missing(
    tmp_path: Path,
) -> None:
    fixture, _ = _publishable(tmp_path)
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    victim = fixture.releases.manifest(release.id).assets[0]
    path = fixture.root / "blobs" / victim.content_hash[:2] / victim.content_hash[2:4]
    blob = path / victim.content_hash

    blob.write_bytes(b"tampered")
    codes = _codes(_quality(fixture).assess_release(release.id))
    assert "MEDIA_CORRUPT" in codes
    assert "MEDIA_MISSING" not in codes

    blob.unlink()
    report = _quality(fixture).assess_release(release.id)
    found = _issue(report, "MEDIA_MISSING")
    assert found.severity is QualitySeverity.BLOCKING
    assert found.evidence == (str(victim.asset_id),)
    assert report.counts.blocking == 1
    assert not fixture.releases.verify(release.id).ok
    fixture.close()


def test_a_release_whose_manifest_is_gone_reports_only_the_manifest(tmp_path: Path) -> None:
    fixture, _ = _publishable(tmp_path)
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    h = release.manifest_hash
    (fixture.root / "blobs" / h[:2] / h[2:4] / h).unlink()

    report = _quality(fixture).assess_release(release.id)

    assert _codes(report) == ["MANIFEST_ALTERED"]
    assert report.counts.blocking == 1
    fixture.close()


def test_assessing_a_release_never_changes_it(tmp_path: Path) -> None:
    fixture, _ = _publishable(tmp_path)
    release = fixture.releases.publish(
        fixture.dataset_id, "v1", split=SplitRecipe(train=0.8, val=0.1, test=0.1)
    )
    before_bytes = fixture.workspace.blob_store.get(release.manifest_hash).read()
    before_row = fixture.releases.get(release.id)
    before_tree = sorted(p.relative_to(fixture.root) for p in (fixture.root / "blobs").rglob("*"))

    _quality(fixture).assess_release(release.id, exporter=Yolov5YamlExporter())
    _quality(fixture).assess_dataset(fixture.dataset_id)

    assert fixture.workspace.blob_store.get(release.manifest_hash).read() == before_bytes
    assert canonical_bytes(fixture.releases.manifest(release.id)) == before_bytes
    assert fixture.releases.get(release.id) == before_row
    assert sorted(p.relative_to(fixture.root) for p in (fixture.root / "blobs").rglob("*")) == (
        before_tree
    )
    fixture.close()


def test_an_empty_fold_and_too_few_units_are_two_split_warnings_with_two_remedies(
    tmp_path: Path,
) -> None:
    fixture, _ = _publishable(tmp_path, images=2)
    release = fixture.releases.publish(
        fixture.dataset_id, "v1", split=SplitRecipe(train=0.5, val=0.25, test=0.25)
    )
    warnings = fixture.releases.split_report(release.id).warnings
    assert [w.code for w in warnings].count("empty_fold") >= 1

    report = _quality(fixture).assess_release(release.id)

    empty = _issue(report, "SPLIT_EMPTY_FOLD")
    assert empty.severity is QualitySeverity.WARNING
    assert empty.count == len([w for w in warnings if w.code == "empty_fold"])
    assert len(empty.evidence) == empty.count
    assert set(empty.evidence) <= {"val", "test"}
    assert all(w.message in empty.message for w in warnings if w.code == "empty_fold")

    few = _issue(report, QualityCode.SPLIT_TOO_FEW_UNITS)
    assert few.severity is QualitySeverity.WARNING
    assert few.count == 1
    assert few.evidence == ()
    assert "2 unit(s) for 3 folds" in few.message
    assert few.remedy != empty.remedy
    fixture.close()


def test_an_export_writing_no_label_names_its_refusal_not_a_consent(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    first, second = fixture.assets
    fixture.annotations.add(job.id, [_valid(first, "lane"), _valid(second, "sign")])
    fixture.close_out(job)
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    exporter = ClassificationDirExporter()
    refusal = fixture.releases.check_export(release.id, exporter).refusal
    assert refusal is not None

    report = _quality(fixture).assess_release(release.id, exporter=exporter)

    found = _issue(report, "EXPORT_CLASS_DROPPED")
    assert (found.guard, found.consent) == ("EXPORT_SOURCE_UNREADABLE", None)
    _assert_refused(report, refusal)
    fixture.close()


def test_a_refusal_with_no_lost_label_is_blocking_on_its_own(tmp_path: Path) -> None:
    fixture = PanopticFixture(tmp_path / "origin", images=1, classes=(ROAD, CAR))
    fixture.label({0: [_panoptic("road", HOLED), _panoptic("car", HOLED)]})
    release_id = fixture.publish()
    exporter = CocoPanopticExporter()
    compatibility = fixture.releases.check_export(release_id, exporter)
    assert compatibility.compatible and compatibility.refusal is not None

    report = QualityService(fixture.workspace).assess_release(release_id, exporter=exporter)

    _assert_refused(report, compatibility.refusal)
    assert _codes(report, QualitySeverity.BLOCKING) == ["EXPORT_REFUSED"]
    fixture.close()


def _assert_refused(report: QualityReport, refusal: str) -> None:
    found = _issue(report, "EXPORT_REFUSED")
    assert (found.severity, found.scope) == (QualitySeverity.BLOCKING, QualityScope.TARGET)
    assert (found.count, found.message) == (1, refusal)
    assert (found.guard, found.consent) == ("EXPORT_SOURCE_UNREADABLE", None)


def test_target_scope_maps_the_export_rows_without_recomputing_them(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    first, second = fixture.assets
    fixture.annotations.add(job.id, [_valid(first, "lane"), _valid(second, "sign")])
    fixture.close_out(job)
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    exporter = Yolov5YamlExporter()
    compatibility = fixture.releases.check_export(release.id, exporter)

    report = _quality(fixture).assess_release(release.id, exporter=exporter)

    expected = {
        "EXPORT_CLASS_DROPPED": sum(one.annotations for one in compatibility.excluded),
        "EXPORT_CLASS_DEGRADED": sum(one.annotations for one in compatibility.degraded),
    }
    for code, total in expected.items():
        if total:
            found = _issue(report, code)
            assert found.count == total
            assert found.severity is QualitySeverity.WARNING
            assert found.scope is QualityScope.TARGET
            assert found.guard == "LOSSY_EXPORT_NOT_CONSENTED"
            assert found.consent == "allow_lossy"
        else:
            assert code not in _codes(report)
    assert any(expected.values())
    fixture.close()


# --- determinism ----------------------------------------------------------------------------


def test_two_runs_are_byte_identical_and_membership_order_does_not_matter(
    tmp_path: Path,
) -> None:
    fixture, assets = _publishable(tmp_path, classes=SIGN_AND_LANE)
    _add_member(fixture)
    quality = _quality(fixture)

    first = quality.assess_dataset(fixture.dataset_id)
    second = quality.assess_dataset(fixture.dataset_id)
    assert first.model_dump_json() == second.model_dump_json()

    with fixture.workspace.unit_of_work() as uow:
        members = uow.dataset_members.list(fixture.dataset_id)
        for member in members:
            uow.dataset_members.delete(member.id)
        for member in reversed(members):
            uow.dataset_members.add(
                DatasetMember(dataset_id=fixture.dataset_id, asset_id=member.asset_id)
            )
    third = quality.assess_dataset(fixture.dataset_id)

    assert third.model_dump_json() == first.model_dump_json()
    assert [(one.severity, one.code) for one in first.issues] == sorted(
        ((one.severity, one.code) for one in first.issues),
        key=lambda pair: (["blocking", "warning", "info"].index(pair[0].value), pair[1]),
    )
    fixture.close()


def test_identical_bytes_in_a_release_are_reported_once_with_the_hash_as_evidence(
    tmp_path: Path,
) -> None:
    fixture, _ = _publishable(tmp_path)
    original = fixture.releases.publish(fixture.dataset_id, "v1")
    manifest = fixture.releases.manifest(original.id)
    twin = manifest.assets[0].model_copy(update={"asset_id": uuid4()})
    forged = manifest.model_copy(update={"assets": (*manifest.assets, twin)})
    stored = fixture.workspace.blob_store.put(BytesIO(canonical_bytes(forged)))
    with fixture.workspace.unit_of_work() as uow:
        release = uow.releases.add(
            Release(
                dataset_id=fixture.dataset_id,
                tag="dup",
                manifest_hash=stored,
                schema_version=original.schema_version,
                asset_count=len(forged.assets),
                annotation_count=forged.annotation_count,
                visionset_version=original.visionset_version,
            )
        )

    report = _quality(fixture).assess_release(release.id)

    found = _issue(report, "DUPLICATE_CONTENT")
    assert found.severity is QualitySeverity.WARNING
    assert found.evidence == (manifest.assets[0].content_hash,)
    assert found.count == 1
    fixture.close()


def test_untagged_assets_are_reported_for_a_tag_per_directory_target(tmp_path: Path) -> None:
    fixture, _ = _publishable(tmp_path)
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    exporter = ClassificationDirExporter()
    compatibility = fixture.releases.check_export(release.id, exporter)

    report = _quality(fixture).assess_release(release.id, exporter=exporter)

    assert ("EXPORT_ASSETS_UNTAGGED" in _codes(report)) == (compatibility.untagged_assets > 0)
    fixture.close()


def test_a_skipped_member_nothing_settled_is_still_unlabeled(tmp_path: Path) -> None:
    fixture, _ = _publishable(tmp_path)
    stray = _add_member(fixture)
    batch = fixture.batches.create(fixture.project.id, "stray", [stray])
    job = fixture.working(batch.id)
    fixture.jobs.mark(job.id, stray, SKIPPED)

    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    assert _issue(report, "UNLABELED_ASSET").evidence == (str(stray),)
    fixture.close()


def test_a_project_with_no_schema_and_no_assets_reports_both_publish_refusals(
    tmp_path: Path,
) -> None:
    from visionset.kernel.services import ProjectService

    fixture, _ = _publishable(tmp_path)
    bare = ProjectService(fixture.workspace).create("bare")
    dataset = ProjectService(fixture.workspace).get_dataset(bare.id)

    report = _quality(fixture).assess_dataset(dataset.id)

    assert _codes(report) == ["DATASET_EMPTY", "SCHEMA_MISSING"]
    assert _issue(report, "SCHEMA_MISSING").guard == "SCHEMA_NOT_FOUND"
    fixture.close()


def test_a_3d_label_without_calibration_is_calibration_missing_and_publish_refuses(
    tmp_path: Path,
) -> None:
    fixture, assets = _publishable(tmp_path)
    with fixture.workspace.unit_of_work() as uow:
        uow.annotations.add(
            Annotation(
                asset_id=assets[0],
                label_class="sign",
                schema_version=1,
                geometry=Cuboid3DGeometry(center=(0.0, 0.0, 5.0), size=(1.0, 1.0, 1.0), yaw=0.0),
                provenance="human",
            )
        )

    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    found = _issue(report, "CALIBRATION_MISSING")
    assert found.severity is QualitySeverity.BLOCKING
    assert found.evidence == (str(assets[0]),)
    assert found.guard == "CALIBRATION_MISSING"
    with pytest.raises(CalibrationMissing):
        fixture.releases.publish(fixture.dataset_id, "v1")
    fixture.close()


def test_an_image_without_a_recorded_size_is_a_warning(tmp_path: Path) -> None:
    fixture, _ = _publishable(tmp_path)
    sizeless = _add_member(fixture, size=False)

    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    found = _issue(report, "ASSET_SIZE_MISSING")
    assert found.severity is QualitySeverity.WARNING
    assert found.evidence == (str(sizeless),)
    fixture.close()


def test_a_dataset_of_only_reviewed_negatives_has_no_annotations_and_no_unlabeled_asset(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=2, classes=SIGN_ONLY)
    job = fixture.working()
    for asset in fixture.assets:
        fixture.jobs.mark(job.id, asset, ANNOTATED)
    fixture.close_out(job)

    report = _quality(fixture).assess_dataset(fixture.dataset_id)

    assert _codes(report) == ["NO_ANNOTATIONS"]
    assert _issue(report, "NO_ANNOTATIONS").count == 2
    fixture.close()


def test_a_release_row_that_disagrees_with_its_manifest_is_a_cache_mismatch(
    tmp_path: Path,
) -> None:
    fixture, _ = _publishable(tmp_path)
    original = fixture.releases.publish(fixture.dataset_id, "v1")
    with fixture.workspace.unit_of_work() as uow:
        skewed = uow.releases.add(
            original.model_copy(update={"id": uuid4(), "tag": "skew", "asset_count": 99})
        )

    report = _quality(fixture).assess_release(skewed.id)

    found = _issue(report, "RELEASE_CACHE_MISMATCH")
    assert found.severity is QualitySeverity.WARNING
    assert found.count == len(fixture.releases.verify(skewed.id).cache_mismatches)
    fixture.close()


def test_a_modality_the_format_cannot_write_is_a_warning_guarded_by_lossy_consent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _publishable(tmp_path)
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    real = ReleaseService.check_export

    def lossy(self: ReleaseService, release_id: UUID, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        base = real(self, release_id, *args, **kwargs)  # type: ignore[arg-type]
        return base.model_copy(
            update={
                "dropped_modalities": (
                    ModalityCompatibility(
                        modality="point_cloud", assets=2, annotations=0, reason="not written"
                    ),
                )
            }
        )

    monkeypatch.setattr(ReleaseService, "check_export", lossy)

    report = _quality(fixture).assess_release(release.id, exporter=CocoExporter())

    found = _issue(report, "EXPORT_MODALITY_DROPPED")
    assert (found.count, found.evidence) == (2, ("point_cloud",))
    assert found.guard == "LOSSY_EXPORT_NOT_CONSENTED"
    assert found.consent == "allow_lossy"
    fixture.close()


def test_every_guard_and_consent_the_service_names_is_real() -> None:
    source = Path(qs.__file__).read_text()
    guards = set(re.findall(r'guard="([A-Z_]+)"', source))
    consents = set(re.findall(r'consent="([a-z_]+)"', source))

    assert guards
    assert guards <= set(ERROR_CODES.values())
    assert consents == {"allow_unreviewed", "allow_lossy"}
