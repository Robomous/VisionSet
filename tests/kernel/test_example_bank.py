"""ExampleBankService: persisted per-class example banks that never follow the labels (#1748)."""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel import (
    AnnotationNotAtOccurrence,
    AnnotationNotFound,
    ClassExampleBankFull,
    DisallowedGeometry,
    ExampleBankStale,
    ExampleNotEligible,
    FrameOccurrenceNotFound,
    InvalidAnnotation,
    LabelClassNotInSchema,
    NegativeExampleContradicted,
    ProjectNotFound,
    SchemaNotFound,
)
from visionset.kernel.domain import (
    MAX_BANK_NEGATIVES,
    MAX_BANK_POSITIVES,
    Annotation,
    AnnotationExample,
    Asset,
    AssetProgress,
    BankEmbeddingRef,
    BboxGeometry,
    ClassificationGeometry,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingSubject,
    EmbeddingVector,
    ExampleBankEntry,
    ExampleChangeKind,
    ExamplePolarity,
    FrameOccurrence,
    GeometryType,
    LabelClass,
    NegativeExample,
    PolygonGeometry,
    PositiveExampleRef,
    RegionExtraction,
    Source,
    SourceKind,
    annotation_revision,
    example_bank_revision,
    region_embedding_key,
)
from visionset.kernel.services import (
    BatchService,
    EmbeddingService,
    ExampleBankService,
    JobService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)

MODEL = EmbeddingModel(model_id="vit-b", revision="a" * 40, preprocessing_hash="p1")
SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))
TREE = LabelClass(name="tree", geometries=(GeometryType.BBOX,))


def _box(x: float = 1.0, width: float = 2.0) -> BboxGeometry:
    return BboxGeometry(x=x, y=1.0, width=width, height=2.0)


class FakeProvider:
    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        for key in request.expected_keys():
            digest = sha256(key.encode()).digest()
            yield EmbeddingResult(key, EmbeddingVector.of(digest[at] / 255 for at in range(4)))


class Rig:
    """A project with ``count`` confirmed frames of one image sequence and no labels yet."""

    def __init__(self, tmp_path: Path, count: int = 3) -> None:
        self.root = tmp_path / "ws"
        self.workspace = WorkspaceService.init(self.root)
        self.project = ProjectService(self.workspace).create("rig")
        SchemaService(self.workspace).create_version(self.project.id, [SIGN, TREE])
        self.service = ExampleBankService(self.workspace)
        with self.workspace.unit_of_work() as uow:
            self.source = uow.sources.add(
                Source(project_id=self.project.id, kind=SourceKind.IMAGE_SEQUENCE, locator="seq")
            )
            self.assets: list[Asset] = []
            self.occurrences: list[FrameOccurrence] = []
            for position in range(count):
                asset = uow.assets.add(
                    Asset(
                        project_id=self.project.id,
                        content_hash=self.workspace.blob_store.put(
                            BytesIO(f"f{position}".encode())
                        ),
                        uri=f"/tmp/f{position}.png",
                        width=40,
                        height=40,
                    )
                )
                self.assets.append(asset)
                self.occurrences.append(
                    uow.frame_occurrences.add(
                        FrameOccurrence(
                            source_id=self.source.id,
                            position=position,
                            timestamp=None,
                            asset_id=asset.id,
                        )
                    )
                )
        self.confirm(*self.assets)

    def confirm(self, *assets: Asset) -> None:
        batches, jobs = BatchService(self.workspace), JobService(self.workspace)
        batch = batches.create(self.project.id, f"m-{uuid4()}", [a.id for a in assets])
        batches.approve(batch.id)
        batches.start(batch.id)
        job = batches.jobs(batch.id)[0]
        jobs.start(job.id)
        for asset in assets:
            jobs.mark(job.id, asset.id, AssetProgress.UNANNOTATED)
            jobs.mark(job.id, asset.id, AssetProgress.ANNOTATED)
        self.batch_id = batch.id

    def skip_later(self, asset: Asset) -> None:
        batches, jobs = BatchService(self.workspace), JobService(self.workspace)
        batch = batches.create(self.project.id, f"s-{uuid4()}", [asset.id])
        batches.approve(batch.id)
        batches.start(batch.id)
        job = batches.jobs(batch.id)[0]
        jobs.start(job.id)
        jobs.mark(job.id, asset.id, AssetProgress.SKIPPED)

    def label(
        self,
        at: int = 0,
        label_class: str = "sign",
        geometry: BboxGeometry | None = None,
        schema_version: int = 1,
    ) -> Annotation:
        with self.workspace.unit_of_work() as uow:
            return uow.annotations.add(
                Annotation(
                    asset_id=self.assets[at].id,
                    label_class=label_class,
                    schema_version=schema_version,
                    geometry=geometry or _box(),
                    provenance="human",
                )
            )

    def ref(self, at: int, annotation: Annotation) -> PositiveExampleRef:
        return PositiveExampleRef(
            occurrence_id=self.occurrences[at].id, annotation_id=annotation.id
        )

    def positive(self, at: int = 0, **kwargs) -> PositiveExampleRef:
        return self.ref(at, self.label(at, **kwargs))

    def negative(self, at: int = 0, geometry: BboxGeometry | None = None) -> NegativeExample:
        return NegativeExample(occurrence_id=self.occurrences[at].id, geometry=geometry)

    def add(self, **kwargs):
        return self.service.add(self.project.id, 1, "sign", **kwargs)

    def bank(self, version: int = 1, label_class: str = "sign"):
        return self.service.bank(self.project.id, version, label_class)

    def check(self):
        return self.service.check(self.project.id, 1, "sign")

    def snapshot(self):
        return self.service.snapshot(self.project.id, 1, "sign")

    def rows(self) -> int:
        with self.workspace.unit_of_work() as uow:
            return len(uow.example_banks.entries(self.project.id, 1, "sign"))


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.workspace.close()


def test_a_confirmed_annotation_is_banked_by_reference(rig: Rig) -> None:
    label = rig.label(0)

    bank = rig.add(positives=[rig.ref(0, label)])

    (entry,) = bank.positives
    assert bank.negatives == ()
    assert (bank.project_id, bank.schema_version, bank.label_class) == (rig.project.id, 1, "sign")
    example = entry.example
    assert example.polarity is ExamplePolarity.POSITIVE
    assert (example.annotation_id, example.occurrence_id) == (label.id, rig.occurrences[0].id)
    assert example.revision == annotation_revision(label)
    assert example.schema_version == 1 and example.label_class == "sign"
    assert entry.asset_content_hash == rig.assets[0].content_hash
    assert entry.embedding is None
    assert rig.bank() == bank


def test_an_explicit_negative_is_banked_keyed_by_its_geometry(rig: Rig) -> None:
    region = _box(20.0)
    bank = rig.add(negatives=[rig.negative(1, region), rig.negative(2)])

    assert bank.positives == ()
    assert {one.example.geometry for one in bank.negatives} == {region, None}
    assert all(one.example.annotation_id is None for one in bank.negatives)
    assert all(one.example.polarity is ExamplePolarity.NEGATIVE for one in bank.negatives)


def test_the_embedding_key_of_a_positive_is_recorded_when_the_vector_exists(rig: Rig) -> None:
    labelled = rig.label(0)
    plain = rig.label(1)
    EmbeddingService(rig.workspace).embed(
        rig.project.id, [EmbeddingSubject.of_region(labelled.id)], MODEL, FakeProvider()
    )

    bank = rig.add(positives=[rig.ref(0, labelled), rig.ref(1, plain)], embedding_model=MODEL)

    first, second = bank.positives
    expected = region_embedding_key(
        rig.assets[0].content_hash, labelled.id, None, labelled.geometry, MODEL, RegionExtraction()
    )
    assert first.embedding is not None and first.embedding.key == expected
    assert (first.embedding.model_id, first.embedding.revision) == ("vit-b", "a" * 40)
    assert first.embedding.preprocessing_hash == "p1"
    assert second.embedding is None


def test_no_embedding_is_recorded_without_a_model(rig: Rig) -> None:
    labelled = rig.label(0)
    EmbeddingService(rig.workspace).embed(
        rig.project.id, [EmbeddingSubject.of_region(labelled.id)], MODEL, FakeProvider()
    )

    (entry,) = rig.add(positives=[rig.ref(0, labelled)]).positives

    assert entry.embedding is None


# --- invalid input -----------------------------------------------------------


def test_an_unknown_project_schema_version_or_class_is_refused(rig: Rig) -> None:
    ref = rig.positive(0)
    with pytest.raises(ProjectNotFound):
        rig.service.add(uuid4(), 1, "sign", positives=[ref])
    with pytest.raises(SchemaNotFound):
        rig.service.add(rig.project.id, 9, "sign", positives=[ref])
    with pytest.raises(LabelClassNotInSchema):
        rig.service.add(rig.project.id, 1, "boat", positives=[ref])
    assert rig.rows() == 0


@pytest.mark.parametrize("read", ["bank", "check", "snapshot"])
def test_a_read_of_an_unknown_project_schema_version_or_class_is_refused(
    rig: Rig, read: str
) -> None:
    call = getattr(rig.service, read)
    with pytest.raises(ProjectNotFound):
        call(uuid4(), 1, "sign")
    with pytest.raises(SchemaNotFound):
        call(rig.project.id, 9, "sign")
    with pytest.raises(LabelClassNotInSchema):
        call(rig.project.id, 1, "boat")
    call(rig.project.id, 1, "sign")


def test_unknown_references_are_refused(rig: Rig) -> None:
    label = rig.label(0)
    with pytest.raises(FrameOccurrenceNotFound):
        rig.add(positives=[PositiveExampleRef(occurrence_id=uuid4(), annotation_id=label.id)])
    with pytest.raises(AnnotationNotFound):
        rig.add(
            positives=[
                PositiveExampleRef(occurrence_id=rig.occurrences[0].id, annotation_id=uuid4())
            ]
        )
    with pytest.raises(AnnotationNotAtOccurrence):
        rig.add(
            positives=[
                PositiveExampleRef(occurrence_id=rig.occurrences[1].id, annotation_id=label.id)
            ]
        )
    with pytest.raises(FrameOccurrenceNotFound):
        rig.add(negatives=[NegativeExample(occurrence_id=uuid4())])
    assert rig.rows() == 0


def test_an_annotation_of_another_class_or_schema_version_is_not_eligible(rig: Rig) -> None:
    other_class = rig.label(0, "tree")
    other_version = rig.label(1, schema_version=2)
    with pytest.raises(ExampleNotEligible):
        rig.add(positives=[rig.ref(0, other_class)])
    with pytest.raises(ExampleNotEligible):
        rig.add(positives=[rig.ref(1, other_version)])
    assert rig.rows() == 0


def test_a_frame_nobody_confirmed_is_not_eligible(rig: Rig) -> None:
    asset = rig.assets[2]
    rig.skip_later(asset)
    label = rig.label(2)

    with pytest.raises(ExampleNotEligible):
        rig.add(positives=[rig.ref(2, label)])
    with pytest.raises(ExampleNotEligible):
        rig.add(negatives=[rig.negative(2, _box(20.0))])


def test_a_frame_never_judged_is_not_eligible(tmp_path: Path) -> None:
    fresh = Rig(tmp_path / "x", count=1)
    try:
        with fresh.workspace.unit_of_work() as uow:
            lone = uow.assets.add(
                Asset(
                    project_id=fresh.project.id,
                    content_hash=fresh.workspace.blob_store.put(BytesIO(b"lone")),
                    uri="/tmp/lone.png",
                    width=40,
                    height=40,
                )
            )
            occurrence = uow.frame_occurrences.add(
                FrameOccurrence(
                    source_id=fresh.source.id, position=9, timestamp=None, asset_id=lone.id
                )
            )
        with pytest.raises(ExampleNotEligible):
            fresh.add(negatives=[NegativeExample(occurrence_id=occurrence.id)])
    finally:
        fresh.workspace.close()


def test_a_frame_a_job_holds_pre_labeled_is_excluded(rig: Rig) -> None:
    asset = rig.assets[1]
    with rig.workspace.unit_of_work() as uow:
        label = uow.annotations.add(
            Annotation(
                asset_id=asset.id,
                label_class="sign",
                schema_version=1,
                geometry=_box(),
                provenance="model",
                model_ref="acme/det@abc",
            )
        )
    rig.confirm(asset)
    rig.add(positives=[rig.ref(1, label)])
    rig.service.remove(rig.project.id, 1, "sign", positives=[rig.ref(1, label)])
    BatchService(rig.workspace).finish(rig.batch_id)
    batches = BatchService(rig.workspace)
    again = batches.create(rig.project.id, "again", [asset.id])
    batches.approve(again.id)
    batches.start(again.id)
    (job,) = batches.jobs(again.id)
    assert JobService(rig.workspace).get(job.id).progress[asset.id] is AssetProgress.PRE_LABELED

    with pytest.raises(ExampleNotEligible):
        rig.add(positives=[rig.ref(1, label)])


def test_a_negative_the_class_cannot_hold_or_a_label_covers_is_refused(rig: Rig) -> None:
    rig.label(0, geometry=_box(5.0))
    polygon = PolygonGeometry(points=[(0.0, 0.0), (5.0, 0.0), (5.0, 5.0)])
    with pytest.raises(DisallowedGeometry):
        rig.add(negatives=[rig.negative(1, polygon)])
    with pytest.raises(InvalidAnnotation):
        rig.add(negatives=[rig.negative(1, ClassificationGeometry())])
    with pytest.raises(NegativeExampleContradicted):
        rig.add(negatives=[rig.negative(0)])
    with pytest.raises(NegativeExampleContradicted):
        rig.add(negatives=[rig.negative(0, _box(5.0))])
    assert rig.rows() == 0


def test_an_add_that_fails_mid_write_leaves_no_entry_and_the_revision_unchanged(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    from visionset.kernel.adapters.sqlite_metadata_store import SqlExampleBankRepository

    held = rig.add(positives=[rig.positive(0)])
    refs = [rig.positive(1), rig.positive(2)]
    real = SqlExampleBankRepository.add
    calls: list[int] = []

    def fail_on_second(self, project_id, entry):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("disk went away")
        return real(self, project_id, entry)

    monkeypatch.setattr(SqlExampleBankRepository, "add", fail_on_second)

    with pytest.raises(RuntimeError):
        rig.add(positives=refs)

    assert len(calls) == 2
    assert rig.bank() == held
    assert rig.rows() == 1


def test_adding_nothing_changes_nothing(rig: Rig) -> None:
    before = rig.bank()
    assert rig.add() == before


# --- duplicates, limits, removal ---------------------------------------------


def test_adding_an_example_again_is_a_no_op_that_keeps_the_revision(rig: Rig) -> None:
    ref = rig.positive(0)
    negative = rig.negative(1, _box(20.0))
    first = rig.add(positives=[ref], negatives=[negative])

    again = rig.add(positives=[ref, ref], negatives=[negative, negative])

    assert again == first
    assert rig.rows() == 2


def test_the_limits_are_fifty_each() -> None:
    assert (MAX_BANK_POSITIVES, MAX_BANK_NEGATIVES) == (50, 50)


@pytest.fixture()
def wide(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path, count=MAX_BANK_POSITIVES + 2)
    yield made
    made.workspace.close()


def test_adding_past_the_positive_limit_is_refused_and_evicts_nothing(wide: Rig) -> None:
    refs = [wide.positive(at) for at in range(MAX_BANK_POSITIVES + 1)]
    full = wide.add(positives=refs[:MAX_BANK_POSITIVES])
    assert len(full.positives) == MAX_BANK_POSITIVES

    with pytest.raises(ClassExampleBankFull):
        wide.add(positives=[refs[MAX_BANK_POSITIVES]])

    assert wide.bank() == full
    assert wide.add(positives=[refs[0]]) == full
    wide.service.remove(wide.project.id, 1, "sign", positives=[refs[0]])
    assert len(wide.add(positives=[refs[MAX_BANK_POSITIVES]]).positives) == MAX_BANK_POSITIVES


def test_an_add_that_would_pass_the_limit_is_refused_whole(wide: Rig) -> None:
    refs = [wide.positive(at) for at in range(MAX_BANK_POSITIVES + 1)]
    held = wide.add(positives=refs[: MAX_BANK_POSITIVES - 1])

    with pytest.raises(ClassExampleBankFull):
        wide.add(positives=refs[MAX_BANK_POSITIVES - 1 :])

    assert wide.bank() == held


def test_adding_past_the_negative_limit_is_refused(rig: Rig) -> None:
    regions = [_box(1.0 + at * 0.1, width=1.0) for at in range(MAX_BANK_NEGATIVES + 1)]
    full = rig.add(negatives=[rig.negative(0, region) for region in regions[:MAX_BANK_NEGATIVES]])
    assert len(full.negatives) == MAX_BANK_NEGATIVES

    with pytest.raises(ClassExampleBankFull):
        rig.add(negatives=[rig.negative(0, regions[MAX_BANK_NEGATIVES])])

    assert rig.bank() == full
    assert len(rig.add(positives=[rig.positive(1)]).positives) == 1


def test_removal_is_explicit_and_skips_what_is_not_held(rig: Rig) -> None:
    keep, drop = rig.positive(0), rig.positive(1)
    negative = rig.negative(2, _box(20.0))
    rig.add(positives=[keep, drop], negatives=[negative])

    after = rig.service.remove(
        rig.project.id,
        1,
        "sign",
        positives=[drop, PositiveExampleRef(occurrence_id=uuid4(), annotation_id=uuid4())],
        negatives=[rig.negative(2, _box(21.0))],
    )

    assert [one.example.annotation_id for one in after.positives] == [keep.annotation_id]
    assert len(after.negatives) == 1
    assert len(rig.service.remove(rig.project.id, 1, "sign", negatives=[negative]).negatives) == 0


# --- revision ----------------------------------------------------------------


def test_the_revision_advances_with_each_change_and_returns_with_the_content(rig: Rig) -> None:
    one, two = rig.positive(0), rig.positive(1)
    empty = rig.bank().revision
    first = rig.add(positives=[one]).revision
    both = rig.add(positives=[two]).revision

    assert len({empty, first, both}) == 3
    assert rig.add(positives=[two]).revision == both
    assert rig.service.remove(rig.project.id, 1, "sign", positives=[two]).revision == first


def test_the_revision_does_not_depend_on_the_order_entries_were_added(rig: Rig) -> None:
    refs = [rig.positive(at) for at in range(3)]
    negatives = [rig.negative(at, _box(20.0)) for at in range(3)]
    forward = rig.add(positives=refs, negatives=negatives)
    rig.service.remove(rig.project.id, 1, "sign", positives=refs, negatives=negatives)
    for ref, negative in zip(reversed(refs), reversed(negatives), strict=True):
        backward = rig.add(positives=[ref], negatives=[negative])

    assert backward.revision == forward.revision
    assert backward == forward


def test_the_revision_function_sorts_its_entries() -> None:
    rig_entries = _entries()
    project = uuid4()
    forward = example_bank_revision(project, 1, "sign", rig_entries, ())
    reverse = example_bank_revision(project, 1, "sign", tuple(reversed(rig_entries)), ())

    assert forward == reverse
    assert forward != example_bank_revision(project, 1, "sign", rig_entries[:2], ())
    rehashed = (rig_entries[0].model_copy(update={"asset_content_hash": "other"}), *rig_entries[1:])
    ref = BankEmbeddingRef(key="k", model_id="m", revision="r", preprocessing_hash="p")
    embedded = (
        rig_entries[0].model_copy(update={"embedding": ref}),
        *rig_entries[1:],
    )
    assert forward != example_bank_revision(project, 1, "sign", rehashed, ())
    assert forward != example_bank_revision(project, 1, "sign", embedded, ())
    assert forward != example_bank_revision(uuid4(), 1, "sign", rig_entries, ())
    assert forward != example_bank_revision(project, 2, "sign", rig_entries, ())
    assert forward != example_bank_revision(project, 1, "tree", rig_entries, ())


def _entries():
    source = uuid4()
    made = []
    for position in (2, 0, 1):
        made.append(
            ExampleBankEntry(
                example=AnnotationExample(
                    polarity=ExamplePolarity.POSITIVE,
                    source_id=source,
                    occurrence_id=uuid4(),
                    position=position,
                    asset_id=uuid4(),
                    annotation_id=uuid4(),
                    label_class="sign",
                    schema_version=1,
                    geometry=_box(),
                    revision="r",
                ),
                asset_content_hash="h",
            )
        )
    return tuple(made)


# --- isolation ---------------------------------------------------------------


def test_banks_of_other_classes_schema_versions_and_projects_are_separate(rig: Rig) -> None:
    SchemaService(rig.workspace).create_version(
        rig.project.id, [SIGN, TREE, LabelClass(name="road", geometries=(GeometryType.BBOX,))]
    )
    sign = rig.positive(0)
    tree = rig.positive(1, label_class="tree")
    later = rig.positive(2, schema_version=2)
    rig.add(positives=[sign])
    rig.service.add(rig.project.id, 1, "tree", positives=[tree])
    rig.service.add(rig.project.id, 2, "sign", positives=[later])
    other = ProjectService(rig.workspace).create("other")
    SchemaService(rig.workspace).create_version(other.id, [SIGN])

    held = {(v, c): rig.bank(v, c) for v, c in ((1, "sign"), (1, "tree"), (2, "sign"), (2, "tree"))}

    assert [one.example.annotation_id for one in held[(1, "sign")].positives] == [
        sign.annotation_id
    ]
    assert [one.example.annotation_id for one in held[(1, "tree")].positives] == [
        tree.annotation_id
    ]
    assert [one.example.annotation_id for one in held[(2, "sign")].positives] == [
        later.annotation_id
    ]
    assert held[(2, "tree")].positives == ()
    assert len({bank.revision for bank in held.values()}) == 4
    assert rig.service.bank(other.id, 1, "sign").positives == ()
    with pytest.raises(ExampleNotEligible):
        rig.add(positives=[later])


def test_a_project_cannot_bank_another_projects_frames(rig: Rig) -> None:
    other = ProjectService(rig.workspace).create("other")
    SchemaService(rig.workspace).create_version(other.id, [SIGN])
    ref = rig.positive(0)

    with pytest.raises(FrameOccurrenceNotFound):
        rig.service.add(other.id, 1, "sign", positives=[ref])

    assert rig.service.bank(other.id, 1, "sign").positives == ()


def test_deleting_a_project_deletes_its_banks(rig: Rig) -> None:
    rig.add(positives=[rig.positive(0)], negatives=[rig.negative(1, _box(20.0))])
    ProjectService(rig.workspace).delete(rig.project.id, confirm=True)

    with rig.workspace.unit_of_work() as uow:
        assert uow.example_banks.entries(rig.project.id, 1, "sign") == []


# --- staleness ---------------------------------------------------------------


def test_an_edited_label_is_reported_and_the_bank_keeps_its_entry(rig: Rig) -> None:
    label = rig.label(0)
    held = rig.add(positives=[rig.ref(0, label)])
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.update(label.model_copy(update={"geometry": _box(9.0)}))

    check = rig.check()

    (change,) = check.changes
    assert change.kind is ExampleChangeKind.EDITED
    assert change.annotation_id == label.id
    assert change.held == annotation_revision(label) and change.current != change.held
    assert check.bank_revision == held.revision and not check.current
    assert rig.bank() == held
    with pytest.raises(ExampleBankStale):
        rig.snapshot()


def test_a_deleted_label_is_reported_and_never_dropped(rig: Rig) -> None:
    label = rig.label(0)
    held = rig.add(positives=[rig.ref(0, label)])
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.delete(label.id)

    (change,) = rig.check().changes

    assert change.kind is ExampleChangeKind.DELETED
    assert rig.bank() == held
    with pytest.raises(ExampleBankStale):
        rig.snapshot()
    removed = rig.service.remove(rig.project.id, 1, "sign", positives=[rig.ref(0, label)])
    assert removed.positives == () and rig.check().current


def test_a_frame_withdrawn_after_banking_is_reported(rig: Rig) -> None:
    label = rig.label(0)
    rig.add(positives=[rig.ref(0, label)], negatives=[rig.negative(1, _box(20.0))])
    rig.skip_later(rig.assets[0])
    rig.skip_later(rig.assets[1])

    kinds = {(one.polarity, one.kind) for one in rig.check().changes}

    assert kinds == {
        (ExamplePolarity.POSITIVE, ExampleChangeKind.WITHDRAWN),
        (ExamplePolarity.NEGATIVE, ExampleChangeKind.WITHDRAWN),
    }
    with pytest.raises(ExampleBankStale):
        rig.snapshot()


def test_a_label_drawn_over_a_banked_negative_contradicts_it(rig: Rig) -> None:
    rig.add(negatives=[rig.negative(1)])
    rig.label(1)

    (change,) = rig.check().changes

    assert change.kind is ExampleChangeKind.CONTRADICTED
    assert change.polarity is ExamplePolarity.NEGATIVE


def test_a_stale_snapshot_is_never_returned_and_removing_the_entry_clears_it(rig: Rig) -> None:
    good, stale = rig.positive(0), rig.label(1)
    rig.add(positives=[good, rig.ref(1, stale)])
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.delete(stale.id)
    with pytest.raises(ExampleBankStale):
        rig.snapshot()

    rig.service.remove(rig.project.id, 1, "sign", positives=[rig.ref(1, stale)])

    assert rig.snapshot() == rig.bank()


def test_a_snapshot_is_an_immutable_value(rig: Rig) -> None:
    first = rig.add(positives=[rig.positive(0)])
    snapshot = rig.snapshot()
    rig.add(positives=[rig.positive(1)])

    assert snapshot == first and snapshot.revision == first.revision
    assert rig.snapshot().revision != snapshot.revision
    with pytest.raises(ValidationError):
        snapshot.revision = "other"
    with pytest.raises(ValidationError):
        snapshot.positives[0].asset_content_hash = "other"
    assert isinstance(snapshot.positives, tuple)


def test_a_snapshot_lists_positives_in_source_position_order(rig: Rig) -> None:
    refs = [rig.positive(at) for at in (2, 0, 1)]
    rig.add(positives=refs)

    positions = [one.example.position for one in rig.snapshot().positives]

    assert positions == [0, 1, 2]


# --- concurrency -------------------------------------------------------------


def test_two_adds_at_the_limit_cannot_both_succeed(
    wide: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    from visionset.kernel.services import example_bank_service as module

    refs = [wide.positive(at) for at in range(MAX_BANK_POSITIVES + 1)]
    wide.add(positives=refs[: MAX_BANK_POSITIVES - 1])
    other = WorkspaceService.open(wide.root)
    services = [wide.service, ExampleBankService(other)]
    barrier = threading.Barrier(2)
    real = module._held

    def held_then_meet(*args, **kwargs):
        found = real(*args, **kwargs)
        with contextlib.suppress(threading.BrokenBarrierError):
            barrier.wait(timeout=0.5)
        return found

    monkeypatch.setattr(module, "_held", held_then_meet)
    outcomes: list[object] = [None, None]

    def run(at: int) -> None:
        try:
            services[at].add(
                wide.project.id, 1, "sign", positives=[refs[MAX_BANK_POSITIVES - 1 + at]]
            )
            outcomes[at] = "added"
        except Exception as exc:
            outcomes[at] = exc

    threads = [threading.Thread(target=run, args=(at,)) for at in (0, 1)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    other.close()

    assert not any(thread.is_alive() for thread in threads)
    assert sorted(type(one).__name__ if one != "added" else "added" for one in outcomes) == [
        "ClassExampleBankFull",
        "added",
    ]
    assert len(wide.bank().positives) == MAX_BANK_POSITIVES


# --- backup, restore, verify -------------------------------------------------


def test_the_banks_survive_a_backup_a_verify_and_a_restore(rig: Rig, tmp_path: Path) -> None:
    labelled = rig.label(0)
    EmbeddingService(rig.workspace).embed(
        rig.project.id, [EmbeddingSubject.of_region(labelled.id)], MODEL, FakeProvider()
    )
    held = rig.add(
        positives=[rig.ref(0, labelled)],
        negatives=[rig.negative(1, _box(20.0)), rig.negative(2)],
        embedding_model=MODEL,
    )
    rig.workspace.close()

    backup = tmp_path / "backup"
    WorkspaceService.backups().backup(rig.root, backup)
    assert WorkspaceService.backups().verify(backup).ok
    restored = tmp_path / "restored"
    WorkspaceService.backups().restore(backup, restored)

    with WorkspaceService.open(restored) as workspace:
        bank = ExampleBankService(workspace).bank(rig.project.id, 1, "sign")
        assert bank == held
        assert ExampleBankService(workspace).snapshot(rig.project.id, 1, "sign") == held
    rig.workspace = WorkspaceService.open(rig.root)


# --- one example per annotation; tracked occurrences; asset moves ------------


def _second_occurrence(rig: Rig, at: int = 0) -> FrameOccurrence:
    with rig.workspace.unit_of_work() as uow:
        return uow.frame_occurrences.add(
            FrameOccurrence(
                source_id=rig.source.id, position=50, timestamp=None, asset_id=rig.assets[at].id
            )
        )


def test_an_annotation_is_one_positive_however_many_occurrences_show_its_asset(rig: Rig) -> None:
    label = rig.label(0)
    other = _second_occurrence(rig)
    first = rig.add(positives=[rig.ref(0, label)])

    again = rig.add(positives=[PositiveExampleRef(occurrence_id=other.id, annotation_id=label.id)])

    assert again == first and rig.rows() == 1
    both = rig.service.remove(rig.project.id, 1, "sign", positives=[rig.ref(0, label)])
    assert both.positives == ()
    one_call = rig.add(
        positives=[
            PositiveExampleRef(occurrence_id=other.id, annotation_id=label.id),
            rig.ref(0, label),
        ]
    )
    assert [e.example.occurrence_id for e in one_call.positives] == [other.id]


def test_a_tracked_annotation_is_banked_only_at_the_occurrence_it_is_observed_at(rig: Rig) -> None:
    from visionset.kernel.domain import Track, TrackObservation

    label = rig.label(0)
    other = _second_occurrence(rig)
    with rig.workspace.unit_of_work() as uow:
        track = uow.tracks.add(Track(source_id=rig.source.id, label_class="sign"))
        uow.track_observations.add(
            TrackObservation(
                track_id=track.id, occurrence_id=rig.occurrences[0].id, annotation_id=label.id
            )
        )

    with pytest.raises(AnnotationNotAtOccurrence):
        rig.add(positives=[PositiveExampleRef(occurrence_id=other.id, annotation_id=label.id)])
    assert rig.rows() == 0

    (entry,) = rig.add(positives=[rig.ref(0, label)], embedding_model=MODEL).positives
    assert entry.example.occurrence_id == rig.occurrences[0].id


def test_a_negative_over_a_labeled_object_is_refused_only_for_an_equal_geometry(rig: Rig) -> None:
    rig.label(0, geometry=_box(5.0))

    shifted = rig.add(negatives=[rig.negative(0, _box(5.0 + 1e-9))])

    assert len(shifted.negatives) == 1


def test_a_frame_whose_asset_changed_is_reported_for_either_polarity(rig: Rig) -> None:
    label = rig.label(0)
    rig.add(positives=[rig.ref(0, label)], negatives=[rig.negative(1, _box(20.0))])
    with rig.workspace.unit_of_work() as uow:
        uow.frame_occurrences.update(
            rig.occurrences[1].model_copy(update={"asset_id": rig.assets[2].id})
        )
        uow.assets.update(rig.assets[0].model_copy(update={"content_hash": "f" * 64}))

    changes = rig.check().changes

    assert {(c.polarity, c.kind) for c in changes} == {
        (ExamplePolarity.POSITIVE, ExampleChangeKind.EDITED),
        (ExamplePolarity.NEGATIVE, ExampleChangeKind.EDITED),
    }
    by_polarity = {c.polarity: c for c in changes}
    assert by_polarity[ExamplePolarity.POSITIVE].current == "f" * 64
    assert by_polarity[ExamplePolarity.NEGATIVE].current == rig.assets[2].content_hash
    with pytest.raises(ExampleBankStale):
        rig.snapshot()


def test_a_label_provenance_change_alone_does_not_make_an_entry_stale(rig: Rig) -> None:
    label = rig.label(0)
    rig.add(positives=[rig.ref(0, label)])
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.update(
            label.model_copy(update={"provenance": "model", "model_ref": "acme/det@abc"})
        )

    assert rig.check().current
