"""ReleaseService: freezing the trunk, and proving the freeze held.

Every release here is published through the real path — a batch approved,
annotated, completed and promoted — because the thing under test is what a
snapshot of *that* looks like, and a hand-written membership row would prove
nothing about it.

Tampering is done by writing to the blob file directly. That is the only way to
produce the fault ``verify`` exists to find: nothing in the kernel can corrupt a
blob, which is exactly why nothing in the kernel can be trusted to notice.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from visionset import __version__, wire
from visionset.kernel import (
    AugmentationRequiresSplit,
    ConfirmationRequired,
    DatasetNotFound,
    EmptyRelease,
    ExportDestinationNotEmpty,
    ExportDestinationRefused,
    ExportSourceUnreadable,
    InvalidName,
    LossyExportNotConsented,
    NoSplitRecipe,
    ProjectNotFound,
    ReleaseContentWouldViolateSchema,
    ReleaseNotFound,
    ReleaseTagTaken,
    SchemaNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.domain import (
    CONSENT_MANIFEST_VERSION,
    MANIFEST_VERSION,
    SPLIT_MANIFEST_VERSION,
    Annotation,
    AnnotationJob,
    Asset,
    AssetProgress,
    Attribute,
    AugmentOp,
    AugmentStep,
    BboxGeometry,
    ClassCount,
    ExportCompatibility,
    ExportTarget,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    PolygonGeometry,
    PreprocessingHints,
    RecipeSpec,
    Release,
    SplitAssignment,
    SplitRecipe,
    TargetFamily,
    Task,
    UnreviewedConsent,
    assign_split,
    canonical_bytes,
    read_export_report,
    sha256_hex,
)
from visionset.kernel.ports import ContentReader
from visionset.kernel.services import (
    EXPORT_REPORT_FILENAME,
    EXPORTS_DIRNAME,
    AnnotationService,
    BatchService,
    DatasetService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    WorkspaceService,
    release_service,
)
from visionset.kernel.services.release_service import _cache_mismatches, _compatibility

SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))
CAR = LabelClass(name="car", geometries=(GeometryType.BBOX,))
RECIPE = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=42)


class Fixture:
    """A workspace whose one batch can be walked to ``completed`` and promoted."""

    def __init__(self, tmp_path: Path, name: str = "ws", *, assets: int = 5) -> None:
        self.root = tmp_path / name
        self.workspace = WorkspaceService.init(self.root)
        self.projects = ProjectService(self.workspace)
        self.schemas = SchemaService(self.workspace)
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)
        self.annotations = AnnotationService(self.workspace)
        self.datasets = DatasetService(self.workspace)
        self.releases = ReleaseService(self.workspace)
        self.project = self.projects.create(f"{name}-project")
        self.asset_ids = [self._asset(f"{name}-{index}") for index in range(assets)]

    @property
    def dataset_id(self) -> UUID:
        return self.projects.get_dataset(self.project.id).id

    def _asset(self, seed: str) -> UUID:
        content_hash = self.workspace.blob_store.put(BytesIO(seed.encode()))
        with self.workspace.unit_of_work() as uow:
            return uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    content_hash=content_hash,
                    uri=f"/tmp/{seed}.png",
                    width=640,
                    height=480,
                )
            ).id

    def promote(self, asset_ids: list[UUID] | None = None, *, name: str = "first") -> AnnotationJob:
        """Take one batch all the way from draft to a promoted, labeled trunk."""
        chosen = self.asset_ids if asset_ids is None else asset_ids
        batch = self.batches.create(self.project.id, name, chosen)
        self.batches.approve(batch.id)
        (job,) = self.batches.jobs(batch.id)
        self.batches.start(batch.id)
        self.jobs.start(job.id)
        for asset_id in chosen:
            self.annotations.add(job.id, [_box(asset_id)])
        self.jobs.complete(job.id)
        self.batches.complete(batch.id)
        self.datasets.promote(batch.id)
        return job

    def ready(self) -> UUID:
        """A schema, a promoted batch, and the dataset id to publish from."""
        self.schemas.create_version(self.project.id, [SIGN])
        self.promote()
        return self.dataset_id

    def blob_path(self, content_hash: str) -> Path:
        return self.root / "blobs" / content_hash[:2] / content_hash[2:4] / content_hash

    def close(self) -> None:
        self.workspace.close()


def _box(asset_id: UUID) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class="sign",
        schema_version=1,
        geometry=BboxGeometry(x=1.0, y=2.0, width=30.0, height=40.0),
        provenance="human",
    )


def _promote_under_superseded_schema(
    fixture: Fixture,
    old_classes: list[LabelClass],
    active_classes: list[LabelClass],
    annotation: Annotation,
) -> None:
    """Promote one annotation written under v1 after v2 has become active."""
    fixture.schemas.create_version(fixture.project.id, old_classes)
    batch = fixture.batches.create(fixture.project.id, "v1 work", [annotation.asset_id])
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    fixture.schemas.create_version(fixture.project.id, active_classes, allow_destructive=True)
    fixture.annotations.add(job.id, [annotation])
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)


# --- what publishing freezes --------------------------------------------------


def test_publishing_writes_the_manifest_into_the_blob_store_and_points_at_it(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    assert fixture.workspace.blob_store.exists(release.manifest_hash)
    manifest = fixture.releases.manifest(release.id)
    assert isinstance(manifest, Manifest)
    assert fixture.blob_path(release.manifest_hash).read_bytes() == canonical_bytes(manifest)
    fixture.close()


def test_publishing_twice_from_an_unchanged_dataset_yields_byte_identical_manifests(
    tmp_path: Path,
) -> None:
    """The acceptance criterion, and a consequence of what the document omits."""
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    first = fixture.releases.publish(dataset_id, "v1")
    second = fixture.releases.publish(dataset_id, "v2")

    assert first.manifest_hash == second.manifest_hash
    assert canonical_bytes(fixture.releases.manifest(first.id)) == canonical_bytes(
        fixture.releases.manifest(second.id)
    )
    fixture.close()


def test_release_publication_refuses_content_not_described_by_the_active_schema(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    asset_id = fixture.asset_ids[0]
    _promote_under_superseded_schema(
        fixture,
        [SIGN, CAR],
        [SIGN],
        Annotation(
            asset_id=asset_id,
            label_class="car",
            schema_version=1,
            geometry=BboxGeometry(x=1.0, y=2.0, width=30.0, height=40.0),
            provenance="human",
        ),
    )

    with pytest.raises(ReleaseContentWouldViolateSchema) as caught:
        fixture.releases.publish(fixture.dataset_id, "v1")

    assert caught.value.blockers == (ClassCount(label_class="car", annotations=1, assets=1),)
    assert fixture.releases.list(fixture.dataset_id) == []
    fixture.close()


def test_release_publication_refuses_a_geometry_removed_from_the_active_class(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    asset_id = fixture.asset_ids[0]
    car_with_polygon = LabelClass(name="car", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
    _promote_under_superseded_schema(
        fixture,
        [SIGN, car_with_polygon],
        [SIGN, CAR],
        Annotation(
            asset_id=asset_id,
            label_class="car",
            schema_version=1,
            geometry=PolygonGeometry(points=[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]),
            provenance="human",
        ),
    )

    with pytest.raises(ReleaseContentWouldViolateSchema) as caught:
        fixture.releases.publish(fixture.dataset_id, "v1")

    assert caught.value.blockers == (ClassCount(label_class="car", annotations=1, assets=1),)
    assert fixture.releases.list(fixture.dataset_id) == []
    fixture.close()


def test_release_publication_refuses_an_attribute_removed_from_the_active_class(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    asset_id = fixture.asset_ids[0]
    car_with_attribute = LabelClass(
        name="car",
        geometries=(GeometryType.BBOX,),
        attributes=(Attribute(name="occluded", kind="boolean"),),
    )
    _promote_under_superseded_schema(
        fixture,
        [SIGN, car_with_attribute],
        [SIGN, CAR],
        Annotation(
            asset_id=asset_id,
            label_class="car",
            schema_version=1,
            geometry=BboxGeometry(x=1.0, y=2.0, width=30.0, height=40.0),
            attributes={"occluded": False},
            provenance="human",
        ),
    )

    with pytest.raises(ReleaseContentWouldViolateSchema) as caught:
        fixture.releases.publish(fixture.dataset_id, "v1")

    assert caught.value.blockers == (ClassCount(label_class="car", annotations=1, assets=1),)
    assert fixture.releases.list(fixture.dataset_id) == []
    fixture.close()


def test_publishing_twice_from_an_unchanged_dataset_reuses_the_one_manifest_blob(
    tmp_path: Path,
) -> None:
    """Content-addressed storage makes the byte-identity visible on disk."""
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    fixture.releases.publish(dataset_id, "v1")
    fixture.releases.publish(dataset_id, "v2")

    stored = {path.name for path in (fixture.root / "blobs").rglob("*") if path.is_file()}
    assert len(stored) == len(fixture.asset_ids) + 1  # the assets, and one manifest
    fixture.close()


def test_reading_a_legacy_manifest_with_an_undeclared_annotation_does_not_reapply_the_gate(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    manifest = fixture.releases.manifest(release.id)
    asset = manifest.assets[0]
    legacy_manifest = manifest.model_copy(
        update={
            "assets": (
                asset.model_copy(
                    update={
                        "annotations": (
                            ManifestAnnotation(
                                id=uuid4(),
                                label_class="car",
                                schema_version=1,
                                geometry=BboxGeometry(x=1.0, y=2.0, width=30.0, height=40.0),
                                provenance="human",
                            ),
                        )
                    }
                ),
            )
        }
    )
    manifest_hash = fixture.workspace.blob_store.put(BytesIO(canonical_bytes(legacy_manifest)))
    with fixture.workspace.unit_of_work() as uow:
        legacy = uow.releases.add(
            Release(
                dataset_id=fixture.dataset_id,
                tag="legacy",
                manifest_hash=manifest_hash,
                schema_version=legacy_manifest.schema_version,
                asset_count=len(legacy_manifest.assets),
                annotation_count=legacy_manifest.annotation_count,
                visionset_version=__version__,
            )
        )

    assert fixture.releases.manifest(legacy.id) == legacy_manifest
    assert fixture.releases.verify(legacy.id).ok
    fixture.close()


def test_a_release_records_the_date_and_the_visionset_version_that_made_it(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    before = datetime.now(UTC)
    release = fixture.releases.publish(fixture.ready(), "v1")

    assert release.visionset_version == __version__
    assert release.created_at.tzinfo is not None
    assert before <= release.created_at <= datetime.now(UTC)
    fixture.close()


def test_the_manifest_lists_every_promoted_asset_with_its_content_hash(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    manifest = fixture.releases.manifest(release.id)
    assert {asset.asset_id for asset in manifest.assets} == set(fixture.asset_ids)
    for asset in manifest.assets:
        assert fixture.workspace.blob_store.exists(asset.content_hash)
        assert asset.width == 640 and asset.height == 480
    assert release.asset_count == len(fixture.asset_ids)
    fixture.close()


def test_the_manifest_copies_the_annotations_rather_than_pointing_at_them(
    tmp_path: Path,
) -> None:
    """Labeling the same asset again afterwards must not reach into the release.

    A second batch over an asset already in the trunk is the only way to change
    its labels once the first batch closed — which is the point: the live set
    moves on, and the frozen one does not.
    """
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    release = fixture.releases.publish(dataset_id, "v1")
    assert release.annotation_count == len(fixture.asset_ids)

    frozen = fixture.releases.manifest(release.id)
    revisited = frozen.assets[0].asset_id
    (label,) = frozen.assets[0].annotations
    assert label.label_class == "sign"

    fixture.promote([revisited], name="second pass")
    later = fixture.releases.publish(dataset_id, "v2")
    assert later.annotation_count == len(fixture.asset_ids) + 1

    assert fixture.releases.manifest(release.id) == frozen
    assert fixture.releases.get(release.id).annotation_count == len(fixture.asset_ids)
    fixture.close()


def test_the_manifest_pins_the_schema_version_in_force_when_it_was_published(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    fixture.schemas.create_version(
        fixture.project.id, [SIGN, LabelClass(name="lane", geometries=(GeometryType.POLYGON,))]
    )
    release = fixture.releases.publish(dataset_id, "v1")

    manifest = fixture.releases.manifest(release.id)
    assert manifest.schema_version == 2
    assert {label_class.name for label_class in manifest.classes} == {"sign", "lane"}
    assert release.schema_version == 2
    fixture.close()


def test_curating_an_asset_out_of_the_trunk_leaves_a_published_manifest_alone(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    release = fixture.releases.publish(dataset_id, "v1")
    frozen = fixture.releases.manifest(release.id)

    fixture.datasets.remove_asset(dataset_id, fixture.asset_ids[0])
    assert len(fixture.datasets.assets(dataset_id)) == len(fixture.asset_ids) - 1
    assert fixture.releases.manifest(release.id) == frozen
    assert fixture.releases.get(release.id).asset_count == len(fixture.asset_ids)
    fixture.close()


def test_promoting_a_second_batch_does_not_change_an_earlier_release(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN])
    fixture.promote(fixture.asset_ids[:3], name="first")
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    assert release.asset_count == 3

    fixture.promote(fixture.asset_ids[3:], name="second")
    assert fixture.releases.manifest(release.id).assets != ()
    assert len(fixture.releases.manifest(release.id).assets) == 3
    assert (
        len(fixture.releases.manifest(fixture.releases.publish(fixture.dataset_id, "v2").id).assets)
        == 5
    )
    fixture.close()


# --- reading a release back by its tag ----------------------------------------


def test_a_release_reads_back_by_its_tag(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    assert fixture.releases.get_by_tag(fixture.dataset_id, "v1") == release
    fixture.close()


def test_a_tag_resolves_after_normalization(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    assert fixture.releases.get_by_tag(fixture.dataset_id, "  v1  ") == release
    fixture.close()


def test_a_tag_is_matched_case_sensitively(tmp_path: Path) -> None:
    # The opposite of ``ProjectService.get_by_name``, and deliberately so: a tag
    # is an identifier rather than a label somebody reads, and the unique index
    # compares it exactly. Both rules live beside the index that enforces them so
    # that no surface has to re-derive either.
    fixture = Fixture(tmp_path)
    upper = fixture.releases.publish(fixture.ready(), "V1")
    with pytest.raises(ReleaseNotFound):
        fixture.releases.get_by_tag(fixture.dataset_id, "v1")
    assert fixture.releases.get_by_tag(fixture.dataset_id, "V1") == upper
    fixture.close()


def test_a_release_resolves_through_a_project_id_or_name(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    assert fixture.releases.resolve(str(fixture.project.id), "v1") == release
    assert fixture.releases.resolve(fixture.project.name.upper(), "v1") == release
    fixture.close()


def test_resolving_a_release_names_the_missing_half(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.releases.publish(fixture.ready(), "v1")
    with pytest.raises(ProjectNotFound):
        fixture.releases.resolve("no-such-project", "v1")
    with pytest.raises(ReleaseNotFound):
        fixture.releases.resolve(fixture.project.name, "V1")
    fixture.close()


def test_getting_an_unknown_tag_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.releases.publish(fixture.ready(), "v1")
    with pytest.raises(ReleaseNotFound, match="no release tagged"):
        fixture.releases.get_by_tag(fixture.dataset_id, "v2")
    fixture.close()


@pytest.mark.parametrize("blank", ["", "   "])
def test_getting_a_blank_tag_is_refused_as_a_name(tmp_path: Path, blank: str) -> None:
    fixture = Fixture(tmp_path)
    fixture.releases.publish(fixture.ready(), "v1")
    with pytest.raises(InvalidName):
        fixture.releases.get_by_tag(fixture.dataset_id, blank)
    fixture.close()


def test_getting_a_tag_from_an_unknown_dataset_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.releases.publish(fixture.ready(), "v1")
    with pytest.raises(DatasetNotFound):
        fixture.releases.get_by_tag(uuid4(), "v1")
    fixture.close()


# --- what publishing refuses --------------------------------------------------


def test_publishing_a_dataset_with_nothing_in_it_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [SIGN])
    with pytest.raises(EmptyRelease, match="no assets"):
        fixture.releases.publish(fixture.dataset_id, "v1")
    fixture.close()


def test_publishing_from_a_project_that_has_no_schema_is_refused(tmp_path: Path) -> None:
    """The schema gate fires before the emptiness one, and an empty trunk proves it."""
    fixture = Fixture(tmp_path)
    with pytest.raises(SchemaNotFound):
        fixture.releases.publish(fixture.dataset_id, "v1")
    fixture.close()


def test_a_dataset_cannot_have_two_releases_under_one_tag(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    fixture.releases.publish(dataset_id, "v1")
    with pytest.raises(ReleaseTagTaken, match="already has a release tagged"):
        fixture.releases.publish(dataset_id, "v1")
    fixture.close()


def test_two_tags_differing_only_in_case_are_two_releases(tmp_path: Path) -> None:
    """A tag is an identifier, like a git tag — not a display name."""
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    fixture.releases.publish(dataset_id, "v1.0")
    assert fixture.releases.publish(dataset_id, "V1.0").tag == "V1.0"
    fixture.close()


def test_the_same_tag_in_two_datasets_is_two_different_releases(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    first = fixture.ready()

    other = fixture.projects.create("second-project")
    fixture.schemas.create_version(other.id, [SIGN])
    content_hash = fixture.workspace.blob_store.put(BytesIO(b"other"))
    with fixture.workspace.unit_of_work() as uow:
        asset = uow.assets.add(
            Asset(project_id=other.id, content_hash=content_hash, uri="/tmp/other.png")
        )
    batch = fixture.batches.create(other.id, "b", [asset.id])
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    fixture.jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    second = fixture.projects.get_dataset(other.id).id

    assert fixture.releases.publish(first, "v1").id != fixture.releases.publish(second, "v1").id
    fixture.close()


def test_a_release_tag_is_normalized_the_way_every_other_name_is(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    assert fixture.releases.publish(dataset_id, "  v1  ").tag == "v1"
    with pytest.raises(InvalidName):
        fixture.releases.publish(dataset_id, "   ")
    fixture.close()


def test_a_tag_that_would_be_a_path_is_refused_before_anything_is_written(
    tmp_path: Path,
) -> None:
    """#969: a tag can become a path component in an export."""
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    with pytest.raises(InvalidName, match="release tag"):
        fixture.releases.publish(dataset_id, "../../evil")
    assert fixture.releases.list(dataset_id) == []
    fixture.close()


def test_a_published_release_cannot_be_edited(tmp_path: Path) -> None:
    """The refusal is the type's; there is no service method here to guard."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    with pytest.raises(ValueError, match="frozen"):
        release.tag = "v2"  # type: ignore[misc]
    assert not hasattr(fixture.releases, "delete")
    assert not hasattr(fixture.releases, "update")
    fixture.close()


def test_publishing_does_not_take_a_confirmation(tmp_path: Path) -> None:
    """``confirm=`` guards destroying data, and publishing destroys nothing."""
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    try:
        fixture.releases.publish(dataset_id, "v1")
    except ConfirmationRequired:  # pragma: no cover - the point is that it does not
        pytest.fail("publishing asked for a confirmation it has no business asking for")
    fixture.close()


def test_publishing_writes_no_entry_into_the_dataset_change_log(tmp_path: Path) -> None:
    """The log records mutations of the trunk, and a release mutates nothing."""
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    before = len(fixture.datasets.changes(dataset_id))
    fixture.releases.publish(dataset_id, "v1")
    assert len(fixture.datasets.changes(dataset_id)) == before
    fixture.close()


# --- verification -------------------------------------------------------------


def test_verify_passes_for_a_release_nobody_has_touched(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    report = fixture.releases.verify(fixture.releases.publish(fixture.ready(), "v1").id)

    assert report.ok
    assert report.manifest_intact
    assert report.checked == len(fixture.asset_ids)
    assert report.missing == () and report.corrupt == () and report.cache_mismatches == ()
    fixture.close()


def test_verify_reports_a_tampered_asset_blob_as_corrupt(tmp_path: Path) -> None:
    """The acceptance criterion: a rewritten blob is caught, not assumed intact."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    victim = fixture.releases.manifest(release.id).assets[0].content_hash
    fixture.blob_path(victim).write_bytes(b"not what it says it is")

    report = fixture.releases.verify(release.id)
    assert not report.ok
    assert report.corrupt == (victim,)
    assert report.missing == ()
    assert report.checked == len(fixture.asset_ids)
    fixture.close()


def test_verify_reports_an_absent_asset_blob_as_missing_not_as_corrupt(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    victim = fixture.releases.manifest(release.id).assets[0].content_hash
    fixture.blob_path(victim).unlink()

    report = fixture.releases.verify(release.id)
    assert not report.ok
    assert report.missing == (victim,)
    assert report.corrupt == ()
    fixture.close()


def test_verify_reports_a_tampered_manifest_and_stops_before_trusting_it(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    fixture.blob_path(release.manifest_hash).write_bytes(b'{"schema_version": 1}')

    report = fixture.releases.verify(release.id)
    assert not report.ok
    assert not report.manifest_intact
    assert report.checked == 0
    assert report.missing == () and report.corrupt == ()
    fixture.close()


def test_reading_a_manifest_whose_blob_is_gone_is_corruption_not_a_file_error(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    fixture.blob_path(release.manifest_hash).unlink()

    with pytest.raises(WorkspaceCorrupt, match="not in the blob store"):
        fixture.releases.manifest(release.id)
    with pytest.raises(WorkspaceCorrupt):
        fixture.releases.verify(release.id)
    fixture.close()


def test_reading_a_manifest_that_is_not_a_manifest_is_corruption(tmp_path: Path) -> None:
    """A ``JSONDecodeError`` reaching a caller would break the kernel's vocabulary."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    fixture.blob_path(release.manifest_hash).write_bytes(b"not json at all")

    with pytest.raises(WorkspaceCorrupt, match="not a readable manifest"):
        fixture.releases.manifest(release.id)
    fixture.close()


def test_a_manifest_written_by_a_newer_build_is_refused_not_misread(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    document = json.loads(fixture.blob_path(release.manifest_hash).read_bytes())
    path = fixture.blob_path(release.manifest_hash)
    for future in (
        {"manifest_version": MANIFEST_VERSION + 1},
        {"a_field_from_the_future": []},
    ):
        path.write_bytes(json.dumps({**document, **future}).encode())
        with pytest.raises(WorkspaceCorrupt, match="not a readable manifest"):
            fixture.releases.manifest(release.id)
        with pytest.raises(WorkspaceCorrupt):
            fixture.releases.assignment(release.id)
        with pytest.raises(WorkspaceCorrupt):
            fixture.releases.split_report(release.id)
    fixture.close()


# --- the split ----------------------------------------------------------------


def test_the_split_is_taken_from_the_frozen_asset_set_not_from_the_trunk_today(
    tmp_path: Path,
) -> None:
    """Curating after publication must not move a published release's folds."""
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    release = fixture.releases.publish(dataset_id, "v1", split=RECIPE)
    before = fixture.releases.assignment(release.id)

    fixture.datasets.remove_asset(dataset_id, fixture.asset_ids[0])
    assert fixture.releases.assignment(release.id) == before
    everywhere = [*before.train, *before.val, *before.test]
    assert set(everywhere) == set(fixture.asset_ids)
    fixture.close()


def test_the_same_release_hands_back_the_same_split_every_time_it_is_asked(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    assert fixture.releases.assignment(release.id) == fixture.releases.assignment(release.id)
    fixture.close()


def test_two_releases_of_one_asset_set_under_one_seed_split_it_the_same_way(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    first = fixture.releases.publish(dataset_id, "v1", split=RECIPE)
    second = fixture.releases.publish(dataset_id, "v2", split=RECIPE)
    assert fixture.releases.assignment(first.id) == fixture.releases.assignment(second.id)
    fixture.close()


def test_a_release_published_without_a_recipe_has_no_split_to_give(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    assert release.split is None
    with pytest.raises(NoSplitRecipe, match="undivided"):
        fixture.releases.assignment(release.id)
    fixture.close()


def test_a_split_recipe_survives_the_round_trip_through_storage(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    assert fixture.releases.get(release.id).split == RECIPE
    fixture.close()


def _rewrite_split_on_the_row(fixture: Fixture, release: Release, split: str | None) -> None:
    store = fixture.workspace.metadata_store
    with store.engine.begin() as connection:  # type: ignore[attr-defined]
        connection.execute(
            text("update release set split = :split where id = :id"),
            {"split": "null" if split is None else split, "id": release.id.hex},
        )


def test_a_split_recipe_is_written_into_the_manifest(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    manifest = fixture.releases.manifest(release.id)
    assert manifest.split == RECIPE
    assert manifest.manifest_version == SPLIT_MANIFEST_VERSION
    fixture.close()


def test_a_release_without_a_recipe_writes_the_manifest_it_always_did(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    manifest = fixture.releases.manifest(release.id)
    assert manifest.manifest_version == 3
    assert b"split" not in fixture.blob_path(release.manifest_hash).read_bytes()
    fixture.close()


def test_publishing_twice_under_one_recipe_names_one_manifest_and_cuts_one_split(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    first = fixture.releases.publish(dataset_id, "v1", split=RECIPE)
    second = fixture.releases.publish(dataset_id, "v2", split=RECIPE)
    assert first.manifest_hash == second.manifest_hash
    assert fixture.releases.assignment(first.id) == fixture.releases.assignment(second.id)
    other = fixture.releases.publish(dataset_id, "v3", split=RECIPE.model_copy(update={"seed": 7}))
    assert other.manifest_hash != first.manifest_hash
    fixture.close()


def test_verify_reports_a_split_recipe_changed_on_the_row(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    tampered = '{"train": 0.2, "val": 0.2, "test": 0.6, "seed": 42}'
    _rewrite_split_on_the_row(fixture, release, tampered)

    report = fixture.releases.verify(release.id)
    assert not report.ok
    assert report.manifest_intact
    (mismatch,) = report.cache_mismatches
    assert mismatch.startswith("the release records split ")
    assert '"test":0.6' in mismatch and '"test":0.2' in mismatch
    fixture.close()


def test_verify_reports_a_split_recipe_removed_from_the_row(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    _rewrite_split_on_the_row(fixture, release, None)

    report = fixture.releases.verify(release.id)
    assert not report.ok
    assert report.cache_mismatches == (
        f"the release records split none, but its manifest says {canonical_bytes(RECIPE).decode()}",
    )
    fixture.close()


def test_a_manifest_older_than_the_recipe_cannot_contradict_the_rows_recipe(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    current = fixture.releases.manifest(release.id)
    legacy = current.model_copy(
        update={"manifest_version": SPLIT_MANIFEST_VERSION - 1, "split": None}
    )
    assert _cache_mismatches(release, legacy) == ()
    assert _cache_mismatches(release, current) == ()
    assert _cache_mismatches(release.model_copy(update={"split": None}), current) != ()
    fixture.close()


def test_a_consent_record_needs_its_version_and_its_row_count_must_agree(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    plain = fixture.releases.manifest(release.id)
    consent = UnreviewedConsent(asset_ids=(plain.assets[0].asset_id,))

    with pytest.raises(ValidationError, match=f"needs version {CONSENT_MANIFEST_VERSION}"):
        Manifest.model_validate(
            {
                **plain.model_dump(),
                "manifest_version": CONSENT_MANIFEST_VERSION - 1,
                "unreviewed_consent": consent,
            }
        )
    with pytest.raises(ValidationError):
        UnreviewedConsent(asset_ids=())
    consented = Manifest.model_validate(
        {
            **plain.model_dump(),
            "manifest_version": CONSENT_MANIFEST_VERSION,
            "unreviewed_consent": consent,
        }
    )
    assert _cache_mismatches(release, consented) == (
        "the release records unreviewed asset count 0, but its manifest says 1",
    )
    assert _cache_mismatches(release.model_copy(update={"unreviewed_asset_count": 1}), plain) != ()
    assert (
        _cache_mismatches(release.model_copy(update={"unreviewed_asset_count": 1}), consented) == ()
    )
    fixture.close()


class _KeepsAssignment:
    """An exporter that remembers the folds it was handed."""

    format_name = "keeps-assignment"
    lossy = False
    supported_geometries = frozenset(GeometryType)
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})

    def __init__(self) -> None:
        self.assignment: SplitAssignment | None = None

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None = None,
    ) -> None:
        self.assignment = assignment
        (dest / "marker.txt").write_text("x")


def test_a_recipe_rewritten_on_the_row_moves_neither_the_assignment_nor_an_exports_folds(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, assets=12)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    before = fixture.releases.assignment(release.id)
    report_before = fixture.releases.split_report(release.id)

    _rewrite_split_on_the_row(
        fixture, release, '{"train": 0.1, "val": 0.1, "test": 0.8, "seed": 9}'
    )
    assert fixture.releases.get(release.id).split != RECIPE
    assert fixture.releases.assignment(release.id) == before
    assert fixture.releases.split_report(release.id) == report_before
    exporter = _KeepsAssignment()
    fixture.releases.export(release.id, exporter, tmp_path / "out")
    assert exporter.assignment == before

    _rewrite_split_on_the_row(fixture, release, None)
    assert fixture.releases.assignment(release.id) == before
    fixture.close()


def test_a_manifest_older_than_the_recipe_is_cut_by_the_rows_recipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path, assets=12)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    expected = fixture.releases.assignment(release.id)
    legacy = fixture.releases.manifest(release.id).model_copy(
        update={"manifest_version": SPLIT_MANIFEST_VERSION - 1, "split": None}
    )
    monkeypatch.setattr(ReleaseService, "_read_manifest", lambda self, row: legacy)

    assert fixture.releases.assignment(release.id) == expected
    assert fixture.releases.split_report(release.id).recipe == RECIPE
    fixture.close()


def test_a_recipe_added_to_the_row_of_a_release_published_without_one_is_believed(
    tmp_path: Path,
) -> None:
    """Documented limit: a manifest below 13 cannot vouch for the row, so verify is silent.

    Changing this means changing the version convention, which is a maintainer's decision.
    """
    fixture = Fixture(tmp_path, assets=12)
    release = fixture.releases.publish(fixture.ready(), "v1")
    assert fixture.releases.manifest(release.id).manifest_version < SPLIT_MANIFEST_VERSION
    _rewrite_split_on_the_row(
        fixture, release, '{"train": 0.6, "val": 0.2, "test": 0.2, "seed": 42}'
    )

    assert fixture.releases.verify(release.id).ok
    assert fixture.releases.assignment(release.id) == assign_split(
        RECIPE, fixture.releases.manifest(release.id).assets
    )
    fixture.close()


def test_the_split_report_describes_the_folds_the_assignment_cuts(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=12)
    release = fixture.releases.publish(fixture.ready(), "v1", split=RECIPE)
    folds = fixture.releases.assignment(release.id)
    report = fixture.releases.split_report(release.id)

    assert report.recipe == RECIPE
    assert report.assets == 12
    for name in ("train", "val", "test"):
        fold = getattr(report, name)
        assert fold.assets == len(getattr(folds, name))
        assert fold.units == fold.assets
        assert fold.annotations == {"sign": fold.assets}
    assert report.warnings == ()
    fixture.close()


def test_the_split_report_warns_without_refusing_the_publish(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=2)
    release = fixture.releases.publish(
        fixture.ready(), "v1", split=SplitRecipe(train=0.8, val=0.1, test=0.1)
    )
    report = fixture.releases.split_report(release.id)
    assert [warning.code for warning in report.warnings] == [
        "too_few_units",
        "empty_fold",
        "empty_fold",
    ]
    fixture.close()


GROUPED_RECIPE = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=42, group_by="group_label")

# Scenes of unequal length and assets nobody gave a label: (content, group label).
# A project holds one asset per content hash, so bytes shared across labels are
# exercised in test_release_split_leakage.py over manifests directly.
_CAPTURE: tuple[tuple[str, str | None], ...] = (
    *((f"alpha/{n}", "alpha") for n in range(4)),
    *((f"beta/{n}", "beta") for n in range(3)),
    *((f"gamma/{n}", "gamma") for n in range(2)),
    *((f"delta/{n}", "delta") for n in range(5)),
    *((f"eps/{n}", "eps") for n in range(2)),
    *((f"zeta/{n}", "zeta") for n in range(3)),
    *((f"loose/{n}", None) for n in range(4)),
)


def _ingest(fixture: Fixture, capture: tuple[tuple[str, str | None], ...]) -> list[UUID]:
    ids = []
    for content, label in capture:
        content_hash = fixture.workspace.blob_store.put(BytesIO(content.encode()))
        with fixture.workspace.unit_of_work() as uow:
            ids.append(
                uow.assets.add(
                    Asset(
                        project_id=fixture.project.id,
                        content_hash=content_hash,
                        uri=f"/tmp/{content}.png",
                        width=640,
                        height=480,
                        group_label=label,
                    )
                ).id
            )
    return ids


def _published_capture(tmp_path: Path, name: str) -> tuple[Fixture, Release]:
    fixture = Fixture(tmp_path, name, assets=0)
    fixture.asset_ids = _ingest(fixture, _CAPTURE)
    release = fixture.releases.publish(fixture.ready(), "v1", split=GROUPED_RECIPE)
    return fixture, release


def _folds_by_content(
    fixture: Fixture, release: Release
) -> dict[str, list[tuple[str, str | None]]]:
    manifest = fixture.releases.manifest(release.id)
    by_id = {one.asset_id: (one.content_hash, one.group_label) for one in manifest.assets}
    folds = fixture.releases.assignment(release.id)
    return {
        name: sorted((by_id[i] for i in getattr(folds, name)), key=str)
        for name in ("train", "val", "test")
    }


def test_a_grouped_cut_through_the_real_publish_keeps_groups_and_bytes_whole(
    tmp_path: Path,
) -> None:
    fixture, release = _published_capture(tmp_path, "ws")
    manifest = fixture.releases.manifest(release.id)
    folds = fixture.releases.assignment(release.id)
    fold_of = {i: n for n in ("train", "val", "test") for i in getattr(folds, n)}
    seen: dict[str, set[str]] = {}
    for one in manifest.assets:
        seen.setdefault(f"bytes:{one.content_hash}", set()).add(fold_of[one.asset_id])
        if one.group_label is not None:
            seen.setdefault(f"label:{one.group_label}", set()).add(fold_of[one.asset_id])
    assert all(len(held) == 1 for held in seen.values()), seen

    report = fixture.releases.split_report(release.id)
    assert report.unlabelled_assets == 4
    assert report.bridged_labels == report.merged_by_content == 0
    assert sum(getattr(report, n).groups for n in ("train", "val", "test")) == 6
    codes = [warning.code for warning in report.warnings]
    assert codes == ["partial_group_labels"]
    assert "4 of 23 assets" in report.warnings[0].message
    fixture.close()


def test_a_re_ingest_into_a_fresh_workspace_reproduces_the_folds_by_content(
    tmp_path: Path,
) -> None:
    """Every id is new, so the snapshot is a different document; the folds are not."""
    first, one = _published_capture(tmp_path, "first")
    second, other = _published_capture(tmp_path, "second")
    assert not set(first.asset_ids) & set(second.asset_ids)
    assert _folds_by_content(first, one) == _folds_by_content(second, other)
    assert first.releases.split_report(one.id) == second.releases.split_report(other.id)

    assert one.manifest_hash != other.manifest_hash
    assert first.releases.verify(one.id).ok and second.releases.verify(other.id).ok
    first.close()
    second.close()


def test_publishing_the_same_content_again_names_the_same_snapshot_and_the_same_cut(
    tmp_path: Path,
) -> None:
    fixture, release = _published_capture(tmp_path, "ws")
    again = [
        fixture.releases.publish(fixture.dataset_id, tag, split=GROUPED_RECIPE)
        for tag in ("v2", "v3")
    ]
    for other in again:
        assert other.manifest_hash == release.manifest_hash
        assert fixture.releases.assignment(other.id) == fixture.releases.assignment(release.id)
        assert fixture.releases.split_report(other.id) == fixture.releases.split_report(release.id)
    fixture.close()


def test_a_later_release_leaves_an_earlier_manifest_byte_identical(tmp_path: Path) -> None:
    fixture, release = _published_capture(tmp_path, "ws")
    blob = fixture.blob_path(release.manifest_hash).read_bytes()
    folds = fixture.releases.assignment(release.id)

    extra = _ingest(fixture, (("late/0", "alpha"), ("late/1", "omega"), ("late/2", None)))
    fixture.promote(extra, name="second")
    later = fixture.releases.publish(
        fixture.dataset_id, "v2", split=GROUPED_RECIPE.model_copy(update={"seed": 7})
    )

    assert later.manifest_hash != release.manifest_hash
    assert fixture.blob_path(release.manifest_hash).read_bytes() == blob
    assert sha256_hex(blob) == release.manifest_hash
    assert fixture.releases.assignment(release.id) == folds
    assert fixture.releases.verify(release.id).ok
    fixture.close()


def test_a_manifest_older_than_the_recipe_still_reports_groups_and_the_new_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, release = _published_capture(tmp_path, "ws")
    expected = fixture.releases.split_report(release.id)
    legacy = fixture.releases.manifest(release.id).model_copy(
        update={"manifest_version": SPLIT_MANIFEST_VERSION - 1, "split": None}
    )
    monkeypatch.setattr(ReleaseService, "_read_manifest", lambda self, row: legacy)

    assert fixture.releases.split_report(release.id) == expected
    fixture.close()


def test_a_release_without_a_recipe_has_no_split_report(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    with pytest.raises(NoSplitRecipe, match="undivided"):
        fixture.releases.split_report(release.id)
    fixture.close()


# --- reading, scoping and lifecycle -------------------------------------------


def test_listing_a_datasets_releases_gives_them_oldest_first(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    for tag in ("v1", "v2", "v3"):
        fixture.releases.publish(dataset_id, tag)
    assert [release.tag for release in fixture.releases.list(dataset_id)] == ["v1", "v2", "v3"]
    fixture.close()


def test_a_dataset_with_no_releases_lists_nothing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    assert fixture.releases.list(fixture.dataset_id) == []
    fixture.close()


def test_a_release_id_that_is_not_stored_reads_as_missing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    with pytest.raises(ReleaseNotFound):
        fixture.releases.get(uuid4())
    fixture.close()


def test_another_workspaces_release_reads_as_missing(tmp_path: Path) -> None:
    """Not forbidden — the rule every cross-scope reference in the kernel follows."""
    here, there = Fixture(tmp_path, "here"), Fixture(tmp_path, "there")
    stranger = there.releases.publish(there.ready(), "v1")

    with pytest.raises(ReleaseNotFound):
        here.releases.get(stranger.id)
    with pytest.raises(DatasetNotFound):
        here.releases.list(there.dataset_id)
    here.close()
    there.close()


def test_deleting_the_project_takes_its_releases_with_it(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    dataset_id = fixture.ready()
    release = fixture.releases.publish(dataset_id, "v1")
    fixture.projects.delete(fixture.project.id, confirm=True)

    with pytest.raises(ReleaseNotFound):
        fixture.releases.get(release.id)
    fixture.close()


def test_a_manifest_blob_outlives_the_release_that_named_it(tmp_path: Path) -> None:
    """Blobs are never deleted; deleting metadata frees rows, not disk."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    fixture.projects.delete(fixture.project.id, confirm=True)
    assert fixture.workspace.blob_store.exists(release.manifest_hash)
    fixture.close()


# --- handing the snapshot to a format plugin ----------------------------------


class _Recording:
    """An exporter that writes two files and remembers what it was handed."""

    format_name = "recording"
    lossy = False
    #: The capability declaration. Everything, so this double's subject stays
    #: what it was rather than a geometry report nobody wrote this test for.
    supported_geometries = frozenset(GeometryType)
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})

    def __init__(self) -> None:
        self.calls: list[tuple[UUID, int, Path]] = []

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
    ) -> None:
        self.calls.append((release.id, len(manifest.assets), dest))
        (dest / "top.txt").write_text("x" * 10)
        # ``exist_ok`` because the port says so: ``dest`` may already hold an
        # earlier run's output, and the kernel will not delete under a path a
        # caller named.
        (dest / "nested").mkdir(exist_ok=True)
        (dest / "nested" / "deep.txt").write_text("y" * 5)


class _Lossy:
    """Declares itself lossy, so the consent gate has something to refuse."""

    format_name = "lossy"
    lossy = True
    #: The capability declaration. Everything, so this double's subject stays
    #: what it was rather than a geometry report nobody wrote this test for.
    supported_geometries = frozenset(GeometryType)
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})

    def __init__(self) -> None:
        self.called = False

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
    ) -> None:
        self.called = True
        (dest / "partial.txt").write_text("boxes only")


def test_export_hands_the_plugin_the_release_and_its_resolved_manifest(tmp_path: Path) -> None:
    """The manifest arrives beside the release, because a release only names one."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    exporter = _Recording()
    dest = tmp_path / "out"

    fixture.releases.export(release.id, exporter, dest)

    assert exporter.calls == [(release.id, len(fixture.asset_ids), dest)]
    fixture.close()


def test_export_creates_the_destination_it_was_given(tmp_path: Path) -> None:
    """Including its parents: a caller naming a nested path does not have to mkdir first."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    dest = tmp_path / "exports" / str(release.id) / "recording"

    fixture.releases.export(release.id, _Recording(), dest)

    assert (dest / "top.txt").is_file()
    fixture.close()


def test_export_counts_what_was_written_rather_than_asking_the_plugin(tmp_path: Path) -> None:
    """Walked with rglob, so an exporter using subdirectories is counted correctly."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    result = fixture.releases.export(release.id, _Recording(), tmp_path / "out")

    assert result.file_count == 2
    assert result.total_bytes == 15
    assert result.format_name == "recording"
    assert result.release_id == release.id
    assert result.directory == tmp_path / "out"
    fixture.close()


def test_an_exporter_that_writes_nothing_reports_zero(tmp_path: Path) -> None:
    """``DummyExporter``'s shape. Reporting zero is the honest answer, not a failure."""

    class _Silent:
        format_name = "silent"
        lossy = False
        #: The capability declaration. Everything, so this double's subject stays
        #: what it was rather than a geometry report nobody wrote this test for.
        supported_geometries = frozenset(GeometryType)
        degraded_geometries: frozenset[GeometryType] = frozenset()
        supported_modalities = frozenset({"image"})

        def export(
            self,
            release: Release,
            manifest: Manifest,
            dest: Path,
            *,
            content: ContentReader,
        ) -> None:
            return None

    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    result = fixture.releases.export(release.id, _Silent(), tmp_path / "out")

    assert (result.file_count, result.total_bytes) == (0, 0)
    fixture.close()


def test_a_lossy_format_is_refused_without_consent(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    exporter = _Lossy()

    with pytest.raises(LossyExportNotConsented, match="lossy"):
        fixture.releases.export(release.id, exporter, tmp_path / "out")
    fixture.close()


def test_a_refused_lossy_export_leaves_nothing_behind(tmp_path: Path) -> None:
    """Checked before anything is created, so a retry does not find a half-written run."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    exporter = _Lossy()
    dest = tmp_path / "out"

    with pytest.raises(LossyExportNotConsented):
        fixture.releases.export(release.id, exporter, dest)

    assert not dest.exists()
    assert exporter.called is False
    fixture.close()


def test_a_lossy_format_exports_once_the_caller_consents(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    result = fixture.releases.export(release.id, _Lossy(), tmp_path / "out", allow_lossy=True)

    assert result.file_count == 1
    fixture.close()


def test_consenting_to_loss_is_harmless_for_a_lossless_format(tmp_path: Path) -> None:
    """The flag permits, it does not request — so it changes nothing when nothing is lost."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    with_flag = fixture.releases.export(release.id, _Recording(), tmp_path / "a", allow_lossy=True)
    without = fixture.releases.export(release.id, _Recording(), tmp_path / "b")

    assert (with_flag.file_count, with_flag.total_bytes) == (
        without.file_count,
        without.total_bytes,
    )
    fixture.close()


def test_exporting_an_unknown_release_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    with pytest.raises(ReleaseNotFound):
        fixture.releases.export(uuid4(), _Recording(), tmp_path / "out")
    fixture.close()


def test_exporting_twice_into_one_directory_agrees_with_itself(tmp_path: Path) -> None:
    """Nothing is recorded, so a release is not changed by having been exported.

    Re-running into the same directory is the case the port's ``exist_ok`` note
    exists for, and here it is exercised rather than described.
    """
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    first = fixture.releases.export(release.id, _Recording(), tmp_path / "out")
    second = fixture.releases.export(
        release.id, _Recording(), tmp_path / "out", allow_non_empty=True
    )

    assert first == second
    assert fixture.releases.get(release.id) == release
    fixture.close()


def test_a_stale_file_in_the_destination_is_counted_and_not_deleted(tmp_path: Path) -> None:
    """The kernel does not empty a directory a caller named, and says so in the counts.

    Clearing it belongs to whoever owns the path — the REST route does exactly
    that, which is why its archive describes one run and this does not.
    """
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "left-over.txt").write_text("from an earlier format")

    result = fixture.releases.export(release.id, _Recording(), dest, allow_non_empty=True)

    assert result.file_count == 3
    assert (dest / "left-over.txt").is_file()
    fixture.close()


def test_export_reads_the_manifest_and_says_so_when_it_is_gone(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    fixture.blob_path(release.manifest_hash).unlink()

    with pytest.raises(WorkspaceCorrupt):
        fixture.releases.export(release.id, _Recording(), tmp_path / "out")
    fixture.close()


# --- the manifest as bytes, not as a parsed document --------------------------


def test_open_manifest_hands_back_exactly_what_the_hash_names(tmp_path: Path) -> None:
    """The byte-identical round trip: what comes out re-hashes to ``manifest_hash``."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    with fixture.releases.open_manifest(release) as stream:
        raw = stream.read()

    assert sha256_hex(raw) == release.manifest_hash
    assert raw == canonical_bytes(fixture.releases.manifest(release.id))
    fixture.close()


def test_open_manifest_says_the_workspace_is_damaged_when_the_blob_is_gone(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    fixture.blob_path(release.manifest_hash).unlink()

    with pytest.raises(WorkspaceCorrupt):
        fixture.releases.open_manifest(release)
    fixture.close()


# --- what a format would drop -------------------------------------------------


class _BoxesOnly:
    """Declares itself lossless and can only write boxes.

    The pair the compatibility report exists for. ``lossy`` is false, so nothing about the *format*
    asks for consent — everything that happens below happens because of what this
    particular release holds.
    """

    format_name = "boxes-only"
    lossy = False
    supported_geometries = frozenset({GeometryType.BBOX})
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
    ) -> None:
        (dest / "boxes.txt").write_text("ok", encoding="utf-8")


def _polygon(asset_id: UUID) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class="lane",
        schema_version=1,
        geometry=PolygonGeometry(points=[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]),
        provenance="human",
    )


def _mixed(fixture: Fixture) -> UUID:
    """A release holding boxes on every asset and polygons on the first two."""
    fixture.schemas.create_version(
        fixture.project.id, [SIGN, LabelClass(name="lane", geometries=(GeometryType.POLYGON,))]
    )
    batch = fixture.batches.create(fixture.project.id, "mixed", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for index, asset_id in enumerate(fixture.asset_ids):
        written = [_box(asset_id)] + ([_polygon(asset_id)] if index < 2 else [])
        fixture.annotations.add(job.id, written)
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    return fixture.dataset_id


def test_a_clean_report_names_every_class_with_its_counts(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    report = fixture.releases.check_export(release.id, _BoxesOnly())

    assert report.compatible
    assert (report.excluded_annotations, report.excluded_assets) == (0, 0)
    assert report.excluded == ()
    (sign,) = report.classes
    assert (sign.label_class, sign.supported, sign.annotations, sign.assets) == (
        "sign",
        True,
        5,
        5,
    )
    # Filled only where something is wrong. An empty string here would read as a
    # reason somebody forgot to write.
    assert sign.reason is None
    fixture.close()


def test_the_report_counts_annotations_and_assets_separately(tmp_path: Path) -> None:
    """Two polygons over two assets, out of five assets carrying boxes as well."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(_mixed(fixture), "v1")

    report = fixture.releases.check_export(release.id, _BoxesOnly())

    assert not report.compatible
    assert (report.excluded_annotations, report.excluded_assets) == (2, 2)
    (lane,) = report.excluded
    assert (lane.label_class, lane.annotations, lane.assets) == ("lane", 2, 2)
    assert lane.reason == "boxes-only cannot place a polygon and drops it"
    # Sorted by name, so two reports of one release are the same document.
    assert [one.label_class for one in report.classes] == ["lane", "sign"]
    fixture.close()


def test_a_class_nobody_used_excludes_nothing_however_unsupported(tmp_path: Path) -> None:
    """The report's least obvious property, and the one that keeps it honest.

    A schema declaring ``lane`` does not make every export of that project lossy.
    The row is still published, with its zero, because "this format cannot write
    polygons and you have none" is an answer somebody is looking for.
    """
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(
        fixture.project.id, [SIGN, LabelClass(name="lane", geometries=(GeometryType.POLYGON,))]
    )
    fixture.promote()
    release = fixture.releases.publish(fixture.dataset_id, "v1")

    report = fixture.releases.check_export(release.id, _BoxesOnly())

    assert report.compatible
    assert report.excluded == ()
    lane = next(one for one in report.classes if one.label_class == "lane")
    assert (lane.supported, lane.annotations, lane.assets) == (False, 0, 0)
    # Unsupported and harmless: the reason is still there, because the row is
    # about the format's capabilities and those do not depend on the data.
    assert lane.reason is not None
    fixture.close()


def test_check_export_writes_nothing_at_all(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(_mixed(fixture), "v1")
    dest = tmp_path / "out"

    fixture.releases.check_export(release.id, _BoxesOnly())

    assert not dest.exists()
    fixture.close()


def test_a_lossless_format_that_would_drop_a_class_is_still_refused(tmp_path: Path) -> None:
    """``lossy`` is a blanket claim, and this is about the data."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(_mixed(fixture), "v1")

    with pytest.raises(LossyExportNotConsented) as refusal:
        fixture.releases.export(release.id, _BoxesOnly(), tmp_path / "out")

    assert not (tmp_path / "out").exists()
    fixture.close()
    # The report travels on the refusal, so a caller can say what it is consenting
    # to without a second call.
    carried = refusal.value.compatibility
    assert isinstance(carried, ExportCompatibility)
    assert carried.excluded_annotations == 2
    assert [one.label_class for one in carried.excluded] == ["lane"]


def test_a_lossless_format_over_a_release_it_can_carry_needs_no_consent(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")

    result = fixture.releases.export(release.id, _BoxesOnly(), tmp_path / "out")

    assert result.compatibility.compatible
    fixture.close()


def test_consent_lets_the_incompatible_export_through(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(_mixed(fixture), "v1")

    result = fixture.releases.export(release.id, _BoxesOnly(), tmp_path / "out", allow_lossy=True)

    assert not result.compatibility.compatible
    assert result.compatibility.excluded_annotations == 2
    fixture.close()


def test_the_report_is_written_into_the_export_directory(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(_mixed(fixture), "v1")
    dest = tmp_path / "out"

    result = fixture.releases.export(release.id, _BoxesOnly(), dest, allow_lossy=True)

    written = json.loads((dest / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert written["compatible"] is False
    assert written["excluded_annotations"] == 2
    # Key-for-key what `visionset.wire` hands the CLI and MCP, and what
    # `ExportCompatibilityOut` puts on the API's refusal, plus the two keys the
    # file carries on its own: which recipe ran, `null` when none did, and the
    # report's version. One document, four places — the report format is stable
    # across all three, and it is the reason `format_name` carries a
    # serialization alias.
    assert written == {
        **wire.export_compatibility(result.compatibility),
        "preprocessing": None,
        # No plan read labels, so the export writes the version it always did.
        "report_version": 3,
    }
    fixture.close()


def test_the_report_parses_back_into_the_model_that_wrote_it(tmp_path: Path) -> None:
    """The alias has a way in as well as out, or the file would be write-only."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(_mixed(fixture), "v1")
    dest = tmp_path / "out"

    result = fixture.releases.export(release.id, _BoxesOnly(), dest, allow_lossy=True)

    report = read_export_report((dest / EXPORT_REPORT_FILENAME).read_bytes())
    assert report.compatibility == result.compatibility
    assert (report.report_version, report.preprocessing) == (3, None)
    fixture.close()


def test_the_report_is_not_counted_as_something_the_plugin_wrote(tmp_path: Path) -> None:
    """``file_count`` describes the exporter's output, so the kernel's own file is out."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    dest = tmp_path / "out"

    result = fixture.releases.export(release.id, _BoxesOnly(), dest)

    assert (dest / EXPORT_REPORT_FILENAME).is_file()
    assert result.file_count == 1
    fixture.close()


def test_exporting_twice_into_one_directory_still_agrees_with_itself(tmp_path: Path) -> None:
    """The other half of the exclusion: a report left by the first run is skipped."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    dest = tmp_path / "out"

    first = fixture.releases.export(release.id, _BoxesOnly(), dest)
    second = fixture.releases.export(release.id, _BoxesOnly(), dest, allow_non_empty=True)

    assert (first.file_count, first.total_bytes) == (second.file_count, second.total_bytes)
    fixture.close()


def test_a_report_is_computed_from_the_frozen_manifest_not_from_live_membership(
    tmp_path: Path,
) -> None:
    """An export describes a release, and a release is a snapshot.

    Curating an asset out of the trunk after publication must not move the answer:
    the whole property that lets one document be shown in a dialog, attached to a
    refusal and written into an output is that it is derived from the snapshot.
    """
    fixture = Fixture(tmp_path)
    dataset_id = _mixed(fixture)
    release = fixture.releases.publish(dataset_id, "v1")
    before = fixture.releases.check_export(release.id, _BoxesOnly())

    fixture.datasets.remove_asset(dataset_id, fixture.asset_ids[0])

    assert fixture.releases.check_export(release.id, _BoxesOnly()) == before
    fixture.close()


def test_checking_an_unknown_release_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    with pytest.raises(ReleaseNotFound):
        fixture.releases.check_export(uuid4(), _BoxesOnly())
    fixture.close()


# --- what a target takes away --------------------------------------------------


def _mixed_manifest(fixture: Fixture) -> tuple[Release, Manifest]:
    release = fixture.releases.publish(_mixed(fixture), "v1")
    return release, fixture.releases.manifest(release.id)


class _BoxesAndPolygons(_BoxesOnly):
    format_name = "boxes-and-polygons"
    supported_geometries = frozenset({GeometryType.BBOX, GeometryType.POLYGON})


def _narrow_target(geometries: frozenset[GeometryType]) -> ExportTarget:
    return ExportTarget(
        name="narrow",
        label="Narrow",
        family=TargetFamily.ULTRALYTICS_YOLO,
        tasks=frozenset({Task.DETECT}),
        supported_geometries=geometries,
        hints=PreprocessingHints(
            recommended_size=None,
            recommended_strategy=None,
            trainer_resizes=True,
            augmentation_common=False,
        ),
    )


def test_without_a_target_the_format_alone_is_judged(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release, manifest = _mixed_manifest(fixture)

    report = _compatibility(release, manifest, _BoxesAndPolygons())

    assert report.compatible
    assert report.excluded == ()
    fixture.close()


def test_a_target_not_carrying_a_geometry_the_format_writes_reports_it_dropped(
    tmp_path: Path,
) -> None:
    """The format writes polygons; the target's trainer has no task for them."""
    fixture = Fixture(tmp_path)
    release, manifest = _mixed_manifest(fixture)

    report = _compatibility(
        release, manifest, _BoxesAndPolygons(), _narrow_target(frozenset({GeometryType.BBOX}))
    )

    assert not report.compatible
    (lane,) = report.excluded
    assert (lane.label_class, lane.annotations, lane.assets) == ("lane", 2, 2)
    assert lane.reason == "Narrow does not accept a polygon, so the export drops it"
    assert report.degraded == ()
    fixture.close()


def test_a_target_carrying_everything_the_format_writes_changes_nothing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release, manifest = _mixed_manifest(fixture)
    everything = _narrow_target(frozenset({GeometryType.BBOX, GeometryType.POLYGON}))

    narrowed = _compatibility(release, manifest, _BoxesAndPolygons(), everything)

    # The verdict is the format's; only the name of the question changes.
    assert narrowed.target == "narrow"
    assert narrowed.model_copy(update={"target": None}) == _compatibility(
        release, manifest, _BoxesAndPolygons()
    )
    fixture.close()


def test_a_declared_geometry_no_annotation_can_carry_is_never_a_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A schema naming a roadmap geometry describes a trainer, not a loss."""
    # Every GeometryType is implemented today; narrow the set to keep the rule tested.
    monkeypatch.setattr(
        release_service,
        "IMPLEMENTED_GEOMETRIES",
        frozenset(GeometryType) - {GeometryType.KEYPOINTS},
    )
    fixture = Fixture(tmp_path)
    release, manifest = _mixed_manifest(fixture)
    widened = manifest.model_copy(
        update={
            "classes": tuple(
                one.model_copy(update={"geometries": (*one.geometries, GeometryType.KEYPOINTS)})
                if one.name == "sign"
                else one
                for one in manifest.classes
            )
        }
    )

    report = _compatibility(release, widened, _BoxesAndPolygons())

    assert {(one.label_class, one.geometry) for one in report.classes} == {
        ("sign", GeometryType.BBOX),
        ("lane", GeometryType.POLYGON),
    }
    fixture.close()


class _Narrowable(_BoxesAndPolygons):
    """Keeps the manifest it was handed, so a test can read what the plugin saw."""

    format_name = "narrowable"

    def __init__(self) -> None:
        self.seen: Manifest | None = None

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
    ) -> None:
        self.seen = manifest


def test_an_export_addressed_to_a_target_hands_the_plugin_only_what_it_carries(
    tmp_path: Path,
) -> None:
    """The port has no word for a target, so the drop the report promises is made here."""
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(_mixed(fixture), "v1")
    plugin = _Narrowable()

    result = fixture.releases.export(
        release.id,
        plugin,
        tmp_path / "out",
        allow_lossy=True,
        target=_narrow_target(frozenset({GeometryType.BBOX})),
    )

    assert plugin.seen is not None
    assert all(
        isinstance(one.geometry, BboxGeometry)
        for asset in plugin.seen.assets
        for one in asset.annotations
    )
    # The vocabulary is untouched: a class index is the frozen schema's.
    assert [one.name for one in plugin.seen.classes] == ["sign", "lane"]
    assert result.target == "narrow"
    assert result.compatibility.target == "narrow"
    (lane,) = result.compatibility.excluded
    assert lane.label_class == "lane"
    fixture.close()


def test_an_export_by_format_alone_hands_the_plugin_the_whole_manifest(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(_mixed(fixture), "v1")
    plugin = _Narrowable()

    result = fixture.releases.export(release.id, plugin, tmp_path / "out")

    assert plugin.seen == fixture.releases.manifest(release.id)
    assert result.target is None
    assert result.compatibility.target is None
    fixture.close()


def test_the_report_on_disk_names_the_target_it_answers_for(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(_mixed(fixture), "v1")
    dest = tmp_path / "out"

    fixture.releases.export(
        release.id,
        _BoxesAndPolygons(),
        dest,
        allow_lossy=True,
        target=_narrow_target(frozenset({GeometryType.BBOX})),
    )

    written = json.loads((dest / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert (written["format"], written["target"]) == ("boxes-and-polygons", "narrow")
    fixture.close()


# --- what an export refuses before writing anything ------------------------------


def test_export_refuses_a_blob_that_no_longer_matches_its_hash(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    victim = fixture.releases.manifest(release.id).assets[0].content_hash
    with fixture.blob_path(victim).open("ab") as blob:
        blob.write(b"\0")
    exporter = _Recording()
    dest = tmp_path / "out"

    with pytest.raises(ExportSourceUnreadable, match="no longer matches its content hash"):
        fixture.releases.export(release.id, exporter, dest)

    assert victim in str(fixture.releases.verify(release.id).corrupt)
    assert not dest.exists()
    assert exporter.calls == []
    fixture.close()


def test_export_refuses_a_missing_blob_before_writing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    victim = fixture.releases.manifest(release.id).assets[0].content_hash
    fixture.blob_path(victim).unlink()
    dest = tmp_path / "out"

    with pytest.raises(ExportSourceUnreadable, match="not in the blob store"):
        fixture.releases.export(release.id, _Recording(), dest)
    assert not dest.exists()
    fixture.close()


def test_export_refuses_a_relative_destination(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    for relative in (Path("out"), Path("~/out")):
        with pytest.raises(ExportDestinationRefused, match="absolute"):
            fixture.releases.export(release.id, _Recording(), relative)
    fixture.close()


def test_export_refuses_the_workspace_its_subtree_and_its_ancestors(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    for inside in (fixture.root, fixture.root / "blobs", fixture.root / "new" / "dir"):
        with pytest.raises(ExportDestinationRefused, match="inside the workspace"):
            fixture.releases.export(release.id, _Recording(), inside, allow_non_empty=True)
    for above in (tmp_path, Path(tmp_path.anchor)):
        with pytest.raises(ExportDestinationRefused, match="contains the workspace"):
            fixture.releases.export(release.id, _Recording(), above, allow_non_empty=True)
    assert not (fixture.root / "new").exists()
    assert not (fixture.root / "top.txt").exists()
    fixture.close()


def test_only_the_workspace_owned_export_writes_under_exports(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    dest = fixture.root / EXPORTS_DIRNAME / "one"

    with pytest.raises(ExportDestinationRefused, match="inside the workspace"):
        fixture.releases.export(release.id, _Recording(), dest)
    assert fixture.releases.export(release.id, _Recording(), dest, owned_by_workspace=True)
    again = fixture.releases.export(release.id, _Recording(), dest, owned_by_workspace=True)
    assert again.file_count == 2
    with pytest.raises(ExportDestinationRefused, match="not under the workspace's exports"):
        fixture.releases.export(
            release.id, _Recording(), tmp_path / "elsewhere", owned_by_workspace=True
        )
    fixture.close()


def _respelled(path: Path) -> Path:
    return path.with_name(path.name.swapcase())


def test_another_spelling_of_the_workspace_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    root = fixture.root.resolve()
    if not _respelled(root).exists():
        pytest.skip("the file system is case-sensitive")

    for inside in (_respelled(root) / "new", _respelled(root) / "blobs"):
        with pytest.raises(ExportDestinationRefused, match="inside the workspace"):
            fixture.releases.export(release.id, _Recording(), inside, allow_non_empty=True)
    with pytest.raises(ExportDestinationRefused, match="contains the workspace"):
        fixture.releases.export(
            release.id, _Recording(), _respelled(root.parent), allow_non_empty=True
        )
    assert not (root / "new").exists()
    fixture.close()


def test_a_symlink_into_the_workspace_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    link = tmp_path / "link"
    link.symlink_to(fixture.root, target_is_directory=True)

    with pytest.raises(ExportDestinationRefused, match="inside the workspace"):
        fixture.releases.export(release.id, _Recording(), link / "out")
    fixture.close()


def test_a_recipe_refusal_comes_before_the_destination_one(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "earlier.txt").write_text("x")
    augmenting = RecipeSpec(
        target=None, steps=(AugmentStep(op=AugmentOp.HFLIP),), variants_per_asset=1
    )

    with pytest.raises(AugmentationRequiresSplit):
        fixture.releases.export(release.id, _Recording(), occupied, recipe=augmenting)
    fixture.close()


def test_export_refuses_a_non_empty_destination_without_consent(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    dest = tmp_path / "out"
    fixture.releases.export(release.id, _Recording(), dest)
    exporter = _Recording()

    with pytest.raises(ExportDestinationNotEmpty, match="allow_non_empty"):
        fixture.releases.export(release.id, exporter, dest)
    assert exporter.calls == []
    fixture.close()


def test_export_refuses_a_file_and_an_uncreatable_destination(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1")
    a_file = tmp_path / "a-file"
    a_file.write_text("x")

    with pytest.raises(ExportDestinationRefused, match="is a file"):
        fixture.releases.export(release.id, _Recording(), a_file)
    with pytest.raises(ExportDestinationRefused, match="cannot create"):
        fixture.releases.export(release.id, _Recording(), a_file / "below")
    fixture.close()
