"""Dataset embeddings: the key, the vector value, and the service that keeps them (#1769)."""

from __future__ import annotations

from array import array
from collections.abc import Iterator
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from visionset.kernel import (
    AnnotationNotAtOccurrence,
    AnnotationNotFound,
    AssetNotFound,
    BatchNotFound,
    EmbeddingInvalid,
    EmbeddingNotFound,
    ProjectNotFound,
    UnsupportedMedia,
    WorkspaceCorrupt,
)
from visionset.kernel.adapters import SqliteDatabaseArchive
from visionset.kernel.domain import (
    EMBEDDING_TOLERANCE,
    MAX_EMBEDDING_DIMENSION,
    MAX_EMBEDDING_SUBJECTS,
    Annotation,
    Asset,
    AssetProgress,
    BboxGeometry,
    ClassificationGeometry,
    Cuboid3DGeometry,
    EmbeddingExclusion,
    EmbeddingKey,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingStatus,
    EmbeddingSubject,
    EmbeddingVector,
    FrameOccurrence,
    GeometryType,
    LabelClass,
    PointCloudBounds,
    PointCloudFormat,
    PointCloudMetadata,
    Polyline3DGeometry,
    RegionExtraction,
    Source,
    SourceKind,
    Track,
    TrackObservation,
    asset_embedding_key,
    decode_embedding,
    embeddings_within_tolerance,
    encode_embedding,
    mask_from_bitmap,
    region_crop,
    region_embedding_key,
)
from visionset.kernel.ports import EmbeddingProvider
from visionset.kernel.services import (
    BatchService,
    EmbeddingService,
    JobService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)

REV1 = "a" * 40
REV2 = "b" * 64
MODEL = EmbeddingModel(model_id="vit-b", revision=REV1, preprocessing_hash="p1")
EXTRACTION = RegionExtraction()


def _box(x: float = 1.0) -> BboxGeometry:
    return BboxGeometry(x=x, y=1.0, width=2.0, height=2.0)


class FakeProvider:
    """Deterministic: a vector is a function of the key alone, and every call is recorded."""

    def __init__(self, dimension: int = 4) -> None:
        self.dimension = dimension
        self.requests: list[EmbeddingRequest] = []

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        self.requests.append(request)
        for key in request.expected_keys():
            digest = sha256(key.encode()).digest()
            yield EmbeddingResult(
                key, EmbeddingVector.of(digest[at] / 255 for at in range(self.dimension))
            )

    @property
    def asked(self) -> list[EmbeddingKey]:
        return [key for request in self.requests for key in request.expected_keys()]


assert isinstance(FakeProvider(), EmbeddingProvider)


class Rig:
    """A project with two images, two occurrences of the first, and three boxes on it.

    The first two boxes are observed by one track, each at its own occurrence;
    the third is on no track.
    """

    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.project = ProjectService(self.workspace).create("rig")
        self.service = EmbeddingService(self.workspace)
        self.provider = FakeProvider()
        SchemaService(self.workspace).create_version(
            self.project.id, [LabelClass(name="sign", geometries=(GeometryType.BBOX,))]
        )
        with self.workspace.unit_of_work() as uow:
            self.first = self._asset(uow, b"first")
            self.second = self._asset(uow, b"second")
            source = uow.sources.add(
                Source(project_id=self.project.id, kind=SourceKind.IMAGE_SEQUENCE, locator="seq")
            )
            self.occurrences = [
                uow.frame_occurrences.add(
                    FrameOccurrence(
                        source_id=source.id,
                        position=position,
                        timestamp=None,
                        asset_id=self.first.id,
                    )
                ).id
                for position in range(2)
            ]
            self.boxes = [
                uow.annotations.add(self._annotation(self.first.id, x)) for x in (1.0, 5.0)
            ]
            self.loose = uow.annotations.add(self._annotation(self.first.id, 9.0))
            track = uow.tracks.add(Track(source_id=source.id, label_class="sign"))
            for box, occurrence_id in zip(self.boxes, self.occurrences, strict=True):
                uow.track_observations.add(
                    TrackObservation(
                        track_id=track.id, occurrence_id=occurrence_id, annotation_id=box.id
                    )
                )
        self.confirmation = self.confirm(self.first.id)

    def confirm(self, asset_id: UUID) -> UUID:
        return self.move(asset_id, AssetProgress.UNANNOTATED, AssetProgress.ANNOTATED)

    def _asset(self, uow, body: bytes) -> Asset:
        return uow.assets.add(
            Asset(
                project_id=self.project.id,
                content_hash=self.workspace.blob_store.put(BytesIO(body)),
                uri=f"/tmp/{body.decode()}.png",
                width=20,
                height=20,
            )
        )

    @staticmethod
    def _annotation(asset_id: UUID, x: float) -> Annotation:
        return Annotation(
            asset_id=asset_id,
            label_class="sign",
            schema_version=1,
            geometry=_box(x),
            provenance="human",
        )

    def embed(self, subjects, model: EmbeddingModel = MODEL, extraction=EXTRACTION):
        return self.service.embed(self.project.id, subjects, model, self.provider, extraction)

    def move(self, asset_id: UUID, *steps: AssetProgress) -> UUID:
        batches = BatchService(self.workspace)
        jobs = JobService(self.workspace)
        batch = batches.create(self.project.id, f"m-{uuid4()}", [asset_id])
        batches.approve(batch.id)
        batches.start(batch.id)
        job = batches.jobs(batch.id)[0]
        jobs.start(job.id)
        for step in steps:
            jobs.mark(job.id, asset_id, step)
        self.batch_id = batch.id
        return job.id

    def settle(self) -> None:
        BatchService(self.workspace).finish(self.batch_id)

    def annotate(self, asset_id: UUID, provenance: str = "human") -> Annotation:
        with self.workspace.unit_of_work() as uow:
            return uow.annotations.add(
                Annotation(
                    asset_id=asset_id,
                    label_class="sign",
                    schema_version=1,
                    geometry=_box(),
                    provenance=provenance,
                    model_ref="acme/det@abc" if provenance == "model" else None,
                )
            )

    def labels(self) -> list[tuple]:
        with self.workspace.unit_of_work() as uow:
            assets = uow.assets.list(self.project.id)
            annotations = [a for asset in assets for a in uow.annotations.list(asset.id)]
        return [assets, annotations]

    def close(self) -> None:
        self.workspace.close()


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.close()


def test_a_repeated_request_reuses_the_stored_vector_without_asking_the_provider(rig: Rig) -> None:
    subject = EmbeddingSubject.of_asset(rig.first.id)
    first = rig.embed([subject])
    stored = rig.service.read(rig.project.id, rig.first.id, first.outcomes[0].key)

    again = rig.embed([subject])

    assert (first.computed, first.reused) == (1, 0)
    assert (again.computed, again.reused) == (0, 1)
    assert again.outcomes[0].status is EmbeddingStatus.REUSED
    assert len(rig.provider.requests) == 1
    assert rig.service.read(rig.project.id, rig.first.id, again.outcomes[0].key) == stored


def test_duplicate_subjects_are_one_subject(rig: Rig) -> None:
    subject = EmbeddingSubject.of_asset(rig.first.id)
    report = rig.embed([subject, subject])
    assert len(report.outcomes) == 1
    assert len(rig.provider.asked) == 1


def test_an_asset_in_several_regions_is_handed_to_the_provider_once(rig: Rig) -> None:
    report = rig.embed(
        [
            EmbeddingSubject.of_asset(rig.first.id),
            EmbeddingSubject.of_region(rig.boxes[0].id),
            EmbeddingSubject.of_region(rig.boxes[1].id),
            EmbeddingSubject.of_asset(rig.second.id),
        ]
    )

    (request,) = rig.provider.requests
    assert [target.asset_id for target in request.assets] == [rig.first.id, rig.second.id]
    first, second = request.assets
    assert first.asset_key is not None and len(first.regions) == 2
    assert second.asset_key is not None and second.regions == ()
    assert report.computed == 4
    assert [outcome.key for outcome in report.outcomes] == [
        first.asset_key,
        first.regions[0].key,
        first.regions[1].key,
        second.asset_key,
    ]


def test_a_region_alone_asks_for_no_asset_vector(rig: Rig) -> None:
    rig.embed([EmbeddingSubject.of_region(rig.boxes[0].id)])
    (request,) = rig.provider.requests
    assert request.assets[0].asset_key is None


def test_a_changed_region_geometry_recomputes_only_that_region(rig: Rig) -> None:
    subjects = [
        EmbeddingSubject.of_asset(rig.first.id),
        EmbeddingSubject.of_asset(rig.second.id),
        EmbeddingSubject.of_region(rig.boxes[0].id),
        EmbeddingSubject.of_region(rig.boxes[1].id),
    ]
    rig.embed(subjects)
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.update(rig.boxes[0].model_copy(update={"geometry": _box(9.0)}))
    rig.provider.requests.clear()

    report = rig.embed(subjects)

    assert [outcome.status.value for outcome in report.outcomes] == [
        "reused",
        "reused",
        "computed",
        "reused",
    ]
    assert rig.provider.asked == [report.outcomes[2].key]


def test_a_changed_content_hash_recomputes_only_that_asset_and_its_regions(rig: Rig) -> None:
    subjects = [
        EmbeddingSubject.of_asset(rig.first.id),
        EmbeddingSubject.of_asset(rig.second.id),
        EmbeddingSubject.of_region(rig.boxes[0].id),
    ]
    before = rig.embed(subjects)
    replaced = rig.workspace.blob_store.put(BytesIO(b"first, retouched"))
    with rig.workspace.unit_of_work() as uow:
        uow.assets.update(rig.first.model_copy(update={"content_hash": replaced}))

    after = rig.embed(subjects)

    assert [outcome.status.value for outcome in after.outcomes] == [
        "computed",
        "reused",
        "computed",
    ]
    assert after.outcomes[1].key == before.outcomes[1].key
    assert after.outcomes[0].key != before.outcomes[0].key
    assert len(rig.service.list(rig.project.id, rig.first.id)) == 4


@pytest.mark.parametrize(
    "changed",
    [
        EmbeddingModel(model_id="vit-b", revision=REV2, preprocessing_hash="p1"),
        EmbeddingModel(model_id="vit-b", revision=REV1, preprocessing_hash="p2"),
        EmbeddingModel(model_id="vit-l", revision=REV1, preprocessing_hash="p1"),
    ],
)
def test_a_changed_model_identity_is_a_new_key_and_the_old_vector_stays_listed(
    rig: Rig, changed: EmbeddingModel
) -> None:
    subject = EmbeddingSubject.of_asset(rig.first.id)
    old = rig.embed([subject]).outcomes[0].key

    new = rig.embed([subject], changed).outcomes[0]

    assert new.status is EmbeddingStatus.COMPUTED and new.key != old
    held = {item.key: item for item in rig.service.list(rig.project.id, rig.first.id)}
    assert set(held) == {old, new.key}
    assert held[new.key].revision == changed.revision
    assert rig.service.read(rig.project.id, rig.first.id, old) is not None


def test_a_tracked_region_is_keyed_on_the_occurrence_its_track_observes_it_at(rig: Rig) -> None:
    report = rig.embed(
        [
            EmbeddingSubject.of_region(rig.boxes[0].id, rig.occurrences[0]),
            EmbeddingSubject.of_region(rig.boxes[0].id),
            EmbeddingSubject.of_region(rig.boxes[1].id),
            EmbeddingSubject.of_region(rig.loose.id),
        ]
    )

    keys = [outcome.key for outcome in report.outcomes]
    assert keys[0] == keys[1] and len(set(keys)) == 3
    assert len(rig.provider.asked) == 3
    held = {item.key: item for item in rig.service.list(rig.project.id, rig.first.id)}
    assert [held[key].occurrence_id for key in keys] == [
        rig.occurrences[0],
        rig.occurrences[0],
        rig.occurrences[1],
        None,
    ]


def test_an_occurrence_of_another_asset_is_refused(rig: Rig) -> None:
    with pytest.raises(EmbeddingInvalid, match="occurrence"):
        rig.embed([EmbeddingSubject.of_region(rig.boxes[0].id, uuid4())])


def test_an_occurrence_the_annotation_is_not_observed_at_is_refused(rig: Rig) -> None:
    with pytest.raises(AnnotationNotAtOccurrence):
        rig.embed([EmbeddingSubject.of_region(rig.boxes[0].id, rig.occurrences[1])])
    with pytest.raises(AnnotationNotAtOccurrence):
        rig.embed([EmbeddingSubject.of_region(rig.loose.id, rig.occurrences[0])])
    assert rig.provider.requests == []


def test_the_key_depends_on_every_part_of_the_subject() -> None:
    occurrence = uuid4()
    annotation = uuid4()
    base = region_embedding_key("h", annotation, occurrence, _box(), MODEL, EXTRACTION)
    assert base == region_embedding_key("h", annotation, occurrence, _box(), MODEL, EXTRACTION)
    variants = {
        region_embedding_key("g", annotation, occurrence, _box(), MODEL, EXTRACTION),
        region_embedding_key("h", uuid4(), occurrence, _box(), MODEL, EXTRACTION),
        region_embedding_key("h", annotation, uuid4(), _box(), MODEL, EXTRACTION),
        region_embedding_key("h", annotation, None, _box(), MODEL, EXTRACTION),
        region_embedding_key("h", annotation, occurrence, _box(2.0), MODEL, EXTRACTION),
        region_embedding_key(
            "h",
            annotation,
            occurrence,
            _box(),
            MODEL.model_copy(update={"revision": REV2}),
            EXTRACTION,
        ),
        region_embedding_key(
            "h",
            annotation,
            occurrence,
            _box(),
            MODEL.model_copy(update={"model_id": "vit-l"}),
            EXTRACTION,
        ),
        region_embedding_key(
            "h",
            annotation,
            occurrence,
            _box(),
            MODEL.model_copy(update={"preprocessing_hash": "p2"}),
            EXTRACTION,
        ),
        region_embedding_key(
            "h", annotation, occurrence, _box(), MODEL, RegionExtraction(context_margin=0.2)
        ),
        asset_embedding_key("h", MODEL),
    }
    assert base not in variants and len(variants) == 10


def test_equal_vectors_share_one_blob_and_read_back_exactly(rig: Rig) -> None:
    class Constant(FakeProvider):
        def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
            for key in request.expected_keys():
                yield EmbeddingResult(key, EmbeddingVector.of([0.25, -0.5, 1.5]))

    rig.provider = Constant()
    report = rig.embed(
        [EmbeddingSubject.of_asset(rig.first.id), EmbeddingSubject.of_asset(rig.second.id)]
    )

    hashes = {
        item.content_hash
        for asset in (rig.first, rig.second)
        for item in rig.service.list(rig.project.id, asset.id)
    }
    assert len(hashes) == 1
    vector = rig.service.read(rig.project.id, rig.first.id, report.outcomes[0].key)
    assert list(vector.values) == [0.25, -0.5, 1.5] and vector.dimension == 3


def test_a_blob_that_no_longer_hashes_to_its_name_is_corrupt(rig: Rig) -> None:
    key = rig.embed([EmbeddingSubject.of_asset(rig.first.id)]).outcomes[0].key
    (held,) = rig.service.list(rig.project.id, rig.first.id)
    path = (
        rig.workspace.root
        / "blobs"
        / held.content_hash[:2]
        / held.content_hash[2:4]
        / held.content_hash
    )
    path.write_bytes(b"tampered")
    with pytest.raises(WorkspaceCorrupt, match="content hash"):
        rig.service.read(rig.project.id, rig.first.id, key)


def test_reading_an_unknown_key_is_refused(rig: Rig) -> None:
    with pytest.raises(EmbeddingNotFound):
        rig.service.read(rig.project.id, rig.first.id, "0" * 64)


def test_unknown_subjects_and_empty_requests_are_refused_before_the_provider_runs(rig: Rig) -> None:
    with pytest.raises(EmbeddingInvalid):
        rig.embed([])
    with pytest.raises(AssetNotFound):
        rig.embed([EmbeddingSubject.of_asset(uuid4())])
    with pytest.raises(AnnotationNotFound):
        rig.embed([EmbeddingSubject.of_region(uuid4())])
    with pytest.raises(ProjectNotFound):
        rig.service.embed(uuid4(), [EmbeddingSubject.of_asset(rig.first.id)], MODEL, rig.provider)
    assert rig.provider.requests == []


def test_a_provider_that_answers_the_wrong_keys_stores_nothing(rig: Rig) -> None:
    class Wrong(FakeProvider):
        def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
            yield EmbeddingResult(EmbeddingKey("0" * 64), EmbeddingVector.of([1.0]))

    rig.provider = Wrong()
    with pytest.raises(EmbeddingInvalid):
        rig.embed([EmbeddingSubject.of_asset(rig.first.id)])
    assert rig.service.list(rig.project.id, rig.first.id) == ()


def test_embedding_never_changes_an_asset_or_an_annotation(rig: Rig) -> None:
    before = rig.labels()
    rig.embed(
        [
            EmbeddingSubject.of_asset(rig.first.id),
            EmbeddingSubject.of_region(rig.boxes[0].id, rig.occurrences[0]),
        ]
    )
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.update(rig.boxes[1].model_copy(update={"geometry": _box(7.0)}))
    rig.embed([EmbeddingSubject.of_region(rig.boxes[1].id)])
    assert rig.labels()[0] == before[0]
    assert [a.id for a in rig.labels()[1]] == [a.id for a in before[1]]
    assert rig.labels()[1][0] == before[1][0]


def test_the_label_tables_are_byte_identical_around_an_embedding(rig: Rig) -> None:
    def dump() -> dict[str, list]:
        with rig.workspace.unit_of_work() as uow:
            connection = uow._session.connection()
            return {
                table: connection.execute(text(f"select * from {table} order by 1")).all()
                for table in ("asset", "annotation", "frame_occurrence")
            }

    before = dump()
    rig.embed(
        [
            EmbeddingSubject.of_asset(rig.first.id),
            EmbeddingSubject.of_region(rig.boxes[0].id, rig.occurrences[0]),
        ]
    )
    assert dump() == before


@pytest.mark.parametrize(
    "values",
    [[], [float("nan")], [1.0, float("inf")], [float("-inf")], [1e39]],
)
def test_an_invalid_vector_is_refused(values: list[float]) -> None:
    with pytest.raises(EmbeddingInvalid):
        EmbeddingVector.of(values)


def test_a_vector_whose_dimension_is_not_its_length_is_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="dimension"):
        EmbeddingVector(dimension=3, values=array("f", [1.0, 2.0]))


def test_stored_bytes_are_little_endian_and_round_trip() -> None:
    vector = EmbeddingVector.of([1.0, -0.0, 2.5])
    data = encode_embedding(vector)
    assert data[:8] == b"VSEMBED1" and data[8:12] == (3).to_bytes(4, "little")
    assert data[12:16] == bytes.fromhex("0000803f")
    assert decode_embedding(data) == vector
    assert data == encode_embedding(EmbeddingVector.of([1.0, 0.0, 2.5]))


@pytest.mark.parametrize(
    "data",
    [b"", b"VSEMBED1", b"NOTMAGIC" + bytes(4), b"VSEMBED1" + (2).to_bytes(4, "little") + bytes(4)]
    + [b"VSEMBED1" + (0).to_bytes(4, "little")]
    + [b"VSEMBED1" + (1).to_bytes(4, "little") + bytes.fromhex("0000c07f")],
)
def test_malformed_stored_bytes_are_refused(data: bytes) -> None:
    with pytest.raises(EmbeddingInvalid):
        decode_embedding(data)


def test_a_blank_model_identity_is_refused() -> None:
    with pytest.raises(ValueError):
        EmbeddingModel(model_id=" ", revision=REV1, preprocessing_hash="p")


def test_a_subject_names_exactly_what_its_kind_needs() -> None:
    with pytest.raises(EmbeddingInvalid):
        EmbeddingSubject(kind="asset")
    with pytest.raises(EmbeddingInvalid):
        EmbeddingSubject(kind="region", asset_id=uuid4())


@pytest.mark.parametrize(
    "revision", ["main", "latest", "v1", "r1", "A" * 40, "a" * 39, "a" * 41, "a" * 63]
)
def test_an_unpinned_revision_is_refused(revision: str) -> None:
    with pytest.raises(EmbeddingInvalid, match="revision"):
        EmbeddingModel(model_id="m", revision=revision, preprocessing_hash="p")


def test_a_commit_and_a_sha256_are_pinned_revisions() -> None:
    assert EmbeddingModel(model_id="m", revision="0123456789abcdef" * 4, preprocessing_hash="p")
    assert EmbeddingModel(model_id="m", revision="a" * 40, preprocessing_hash="p")


def test_a_vector_does_not_share_the_array_it_was_built_from() -> None:
    held = array("f", [1.0, -0.0, 2.0])
    vector = EmbeddingVector(dimension=3, values=held)
    held[0] = 9.0
    assert list(vector.values) == [1.0, 0.0, 2.0]
    assert str(held[1]) == "-0.0"


def test_a_vector_changed_after_construction_is_refused_by_the_encoder() -> None:
    vector = EmbeddingVector.of([1.0, 2.0])
    vector.values[1] = float("nan")
    with pytest.raises(EmbeddingInvalid):
        encode_embedding(vector)


def test_a_vector_past_the_dimension_limit_is_refused() -> None:
    EmbeddingVector.of([0.5] * MAX_EMBEDDING_DIMENSION)
    with pytest.raises(EmbeddingInvalid, match="at most"):
        EmbeddingVector.of([0.5] * (MAX_EMBEDDING_DIMENSION + 1))


def test_a_provider_that_corrupts_a_vector_after_building_it_is_refused_and_nothing_is_stored(
    rig: Rig,
) -> None:
    class Corrupting(FakeProvider):
        def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
            for key in request.expected_keys():
                vector = EmbeddingVector.of([1.0, 2.0])
                vector.values[0] = float("nan")
                yield EmbeddingResult(key, vector)

    subject = EmbeddingSubject.of_asset(rig.first.id)
    rig.provider = Corrupting()
    with pytest.raises(EmbeddingInvalid):
        rig.embed([subject])
    assert rig.service.list(rig.project.id, rig.first.id) == ()

    rig.provider = FakeProvider()
    report = rig.embed([subject])
    assert report.computed == 1
    assert rig.service.read(rig.project.id, rig.first.id, report.outcomes[0].key).dimension == 4


def test_vectors_of_two_dimensions_for_one_model_are_refused(rig: Rig) -> None:
    class Mixed(FakeProvider):
        def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
            for size, key in enumerate(request.expected_keys(), start=1):
                yield EmbeddingResult(key, EmbeddingVector.of([1.0] * size))

    rig.provider = Mixed()
    with pytest.raises(EmbeddingInvalid, match="dimensions"):
        rig.embed(
            [EmbeddingSubject.of_asset(rig.first.id), EmbeddingSubject.of_asset(rig.second.id)]
        )
    assert rig.service.list(rig.project.id, rig.first.id) == ()


def test_a_request_with_too_many_subjects_is_refused_before_the_provider_runs(rig: Rig) -> None:
    subjects = [EmbeddingSubject.of_asset(uuid4()) for _ in range(MAX_EMBEDDING_SUBJECTS + 1)]
    with pytest.raises(EmbeddingInvalid, match="at most"):
        rig.embed(subjects)
    assert rig.provider.requests == []


def test_an_annotation_changed_while_its_embedding_was_computed_stores_nothing(rig: Rig) -> None:
    box = rig.boxes[0]

    class Racing(FakeProvider):
        def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
            with rig.workspace.unit_of_work() as uow:
                uow.annotations.update(box.model_copy(update={"geometry": _box(9.0)}))
            yield from super().embed(request)

    rig.provider = Racing()
    with pytest.raises(EmbeddingInvalid, match="changed while"):
        rig.embed([EmbeddingSubject.of_region(box.id)])
    assert rig.service.list(rig.project.id, rig.first.id) == ()


def test_a_provider_that_raises_anything_leaves_nothing_written(rig: Rig) -> None:
    class Failing(FakeProvider):
        def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
            yield from super().embed(request)
            raise RuntimeError("library failure")

    rig.provider = Failing()
    with pytest.raises(RuntimeError, match="library failure"):
        rig.embed([EmbeddingSubject.of_asset(rig.first.id)])
    assert rig.service.list(rig.project.id, rig.first.id) == ()


def test_a_three_dimensional_region_is_refused(rig: Rig) -> None:
    with rig.workspace.unit_of_work() as uow:
        cuboid = uow.annotations.add(
            rig.boxes[0].model_copy(
                update={
                    "id": uuid4(),
                    "geometry": Cuboid3DGeometry(
                        center=(1.0, 1.0, 5.0), size=(2.0, 1.0, 1.0), yaw=0.0
                    ),
                }
            )
        )
        path = uow.annotations.add(
            rig.boxes[0].model_copy(
                update={
                    "id": uuid4(),
                    "geometry": Polyline3DGeometry(points=[(0.0, 1.0, 0.0), (5.0, 1.0, 0.0)]),
                }
            )
        )
    for annotation in (cuboid, path):
        with pytest.raises(EmbeddingInvalid, match="no region of pixels"):
            rig.embed([EmbeddingSubject.of_region(annotation.id)])
    assert rig.provider.requests == []


def test_a_point_cloud_asset_and_its_regions_are_refused(rig: Rig) -> None:
    scan = Asset(
        project_id=rig.project.id,
        modality="point_cloud",
        content_hash=rig.workspace.blob_store.put(BytesIO(b"scan")),
        uri="/tmp/scan.pcd",
        point_cloud=PointCloudMetadata(
            format=PointCloudFormat.PCD,
            point_count=3,
            bounds=PointCloudBounds(minimum=(0.0, 0.0, 0.0), maximum=(1.0, 1.0, 1.0)),
            fields=("x", "y", "z"),
        ),
    )
    with rig.workspace.unit_of_work() as uow:
        uow.assets.add(scan)
        on_scan = uow.annotations.add(
            rig.boxes[0].model_copy(update={"id": uuid4(), "asset_id": scan.id})
        )
    with pytest.raises(UnsupportedMedia):
        rig.embed([EmbeddingSubject.of_asset(scan.id)])
    with pytest.raises(UnsupportedMedia):
        rig.embed([EmbeddingSubject.of_region(on_scan.id)])
    assert rig.provider.requests == []


def test_workspace_verify_and_backup_see_the_embedding_blob(rig: Rig, tmp_path: Path) -> None:
    report = rig.embed([EmbeddingSubject.of_asset(rig.first.id)])
    (held,) = rig.service.list(rig.project.id, rig.first.id)
    rig.close()
    db = rig.workspace.root / "visionset.db"
    assert held.content_hash in SqliteDatabaseArchive().referenced_blobs(db)

    backup = tmp_path / "backup"
    WorkspaceService.backups().backup(rig.workspace.root, backup)
    restored = tmp_path / "restored"
    WorkspaceService.backups().restore(backup, restored)
    with WorkspaceService.open(restored) as workspace:
        vector = EmbeddingService(workspace).read(
            rig.project.id, rig.first.id, report.outcomes[0].key
        )
    assert vector.dimension == 4

    blob = (
        rig.workspace.root
        / "blobs"
        / held.content_hash[:2]
        / held.content_hash[2:4]
        / held.content_hash
    )
    blob.unlink()
    verified = WorkspaceService.backups().verify(rig.workspace.root)
    assert any(held.content_hash in path for path in verified.missing)
    rig.workspace = WorkspaceService.open(rig.workspace.root)


def test_the_provider_is_handed_the_crop_it_must_read(rig: Rig) -> None:
    rig.embed([EmbeddingSubject.of_region(rig.boxes[0].id)])

    ((region,),) = [target.regions for target in rig.provider.requests[0].assets]
    assert region.crop == region_crop(_box(1.0), width=20, height=20, extraction=EXTRACTION)
    assert region.crop.mask_runs is None


def test_a_masking_extraction_hands_the_provider_the_region_inside_the_window(rig: Rig) -> None:
    rig.embed(
        [EmbeddingSubject.of_region(rig.boxes[0].id)],
        extraction=RegionExtraction(min_side=8, square=False, mask_outside=True),
    )

    ((region,),) = [target.regions for target in rig.provider.requests[0].assets]
    assert region.crop.mask_runs is not None
    assert sum(region.crop.mask_runs) == region.crop.width * region.crop.height


def test_a_changed_extraction_rule_is_a_new_key_and_recomputes(rig: Rig) -> None:
    subject = EmbeddingSubject.of_region(rig.boxes[0].id)
    first = rig.embed([subject])

    same = rig.embed([subject])
    other = rig.embed([subject], extraction=RegionExtraction(context_margin=0.3))

    assert (same.reused, other.computed) == (1, 1)
    assert other.outcomes[0].key != first.outcomes[0].key


def test_a_region_on_an_unconfirmed_asset_is_excluded_and_stores_nothing(rig: Rig) -> None:
    loose = rig.annotate(rig.second.id)

    report = rig.embed(
        [EmbeddingSubject.of_region(loose.id), EmbeddingSubject.of_region(rig.boxes[0].id)]
    )

    excluded, computed = report.outcomes
    assert excluded.status is EmbeddingStatus.EXCLUDED
    assert excluded.key is None and excluded.reason is EmbeddingExclusion.NOT_CONFIRMED
    assert computed.status is EmbeddingStatus.COMPUTED
    assert (report.excluded, report.computed) == (1, 1)
    assert rig.provider.asked == [computed.key]
    assert rig.service.list(rig.project.id, rig.second.id) == ()


def test_only_excluded_subjects_never_reach_the_provider(rig: Rig) -> None:
    loose = rig.annotate(rig.second.id)

    report = rig.embed([EmbeddingSubject.of_region(loose.id)])

    assert report.excluded == 1 and rig.provider.requests == []


@pytest.mark.parametrize(
    ("labeled_first", "steps"),
    [
        (True, ()),
        (False, (AssetProgress.SKIPPED,)),
        (False, (AssetProgress.UNANNOTATED,)),
        (True, (AssetProgress.SKIPPED,)),
    ],
    ids=["seeded-annotated-not-moved", "skipped", "untouched", "skipped-after-seeding"],
)
def test_assets_nobody_confirmed_are_not_eligible(rig: Rig, labeled_first, steps) -> None:
    label = rig.annotate(rig.second.id) if labeled_first else None
    rig.move(rig.second.id, *steps)
    label = label or rig.annotate(rig.second.id)

    report = rig.embed([EmbeddingSubject.of_region(label.id)])

    assert report.outcomes[0].status is EmbeddingStatus.EXCLUDED


def test_a_confirmation_a_completed_batch_settled_counts_without_a_stamp(rig: Rig) -> None:
    label = rig.annotate(rig.second.id)
    rig.move(rig.second.id)
    rig.settle()

    report = rig.embed([EmbeddingSubject.of_region(label.id)])

    assert report.outcomes[0].status is EmbeddingStatus.COMPUTED


def test_a_person_moving_the_asset_is_a_confirmation(rig: Rig) -> None:
    label = rig.annotate(rig.second.id)
    rig.move(rig.second.id, AssetProgress.UNANNOTATED, AssetProgress.ANNOTATED)

    report = rig.embed([EmbeddingSubject.of_region(label.id)])

    assert report.outcomes[0].status is EmbeddingStatus.COMPUTED


def test_a_later_write_in_another_batch_withdraws_an_older_confirmation(rig: Rig) -> None:
    label = rig.annotate(rig.second.id)
    rig.move(rig.second.id, AssetProgress.UNANNOTATED, AssetProgress.ANNOTATED)
    rig.move(rig.second.id, AssetProgress.SKIPPED)

    report = rig.embed([EmbeddingSubject.of_region(label.id)])

    assert report.outcomes[0].status is EmbeddingStatus.EXCLUDED


def test_a_confirmation_newer_than_the_other_batchs_write_stands(rig: Rig) -> None:
    label = rig.annotate(rig.second.id)
    rig.move(rig.second.id, AssetProgress.SKIPPED)
    rig.move(rig.second.id, AssetProgress.UNANNOTATED, AssetProgress.ANNOTATED)

    report = rig.embed([EmbeddingSubject.of_region(label.id)])

    assert report.outcomes[0].status is EmbeddingStatus.COMPUTED


def test_a_pre_labeled_asset_is_not_eligible_until_a_person_confirms_it(rig: Rig) -> None:
    from visionset.kernel.services import AnnotationService

    batches = BatchService(rig.workspace)
    jobs = JobService(rig.workspace)
    batch = batches.create(rig.project.id, "pl", [rig.second.id])
    batches.approve(batch.id)
    batches.start(batch.id)
    job = batches.jobs(batch.id)[0]
    jobs.start(job.id)
    (label,) = AnnotationService(rig.workspace).enter_unreviewed(
        job.id,
        [
            Annotation(
                asset_id=rig.second.id,
                label_class="sign",
                schema_version=1,
                geometry=_box(),
                provenance="model",
                model_ref="acme/det@abc",
            )
        ],
    )
    subject = EmbeddingSubject.of_region(label.id)

    before = rig.embed([subject])
    jobs.mark(job.id, rig.second.id, AssetProgress.ANNOTATED)
    after = rig.embed([subject])

    assert before.outcomes[0].status is EmbeddingStatus.EXCLUDED
    assert after.outcomes[0].status is EmbeddingStatus.COMPUTED


def test_a_model_label_written_after_a_completed_confirmation_is_excluded(rig: Rig) -> None:
    from visionset.kernel.services import AnnotationService

    confirmed = rig.annotate(rig.second.id)
    rig.move(rig.second.id, AssetProgress.UNANNOTATED, AssetProgress.ANNOTATED)
    rig.settle()
    batches = BatchService(rig.workspace)
    jobs = JobService(rig.workspace)
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.delete(confirmed.id)
    batch = batches.create(rig.project.id, "again", [rig.second.id])
    batches.approve(batch.id)
    batches.start(batch.id)
    job = batches.jobs(batch.id)[0]
    jobs.start(job.id)
    (label,) = AnnotationService(rig.workspace).enter_unreviewed(
        job.id,
        [
            Annotation(
                asset_id=rig.second.id,
                label_class="sign",
                schema_version=1,
                geometry=_box(),
                provenance="model",
                model_ref="acme/det@abc",
            )
        ],
    )
    subject = EmbeddingSubject.of_region(label.id)

    unreviewed = rig.embed([subject])
    jobs.mark(job.id, rig.second.id, AssetProgress.ANNOTATED)
    reviewed = rig.embed([subject])

    assert unreviewed.outcomes[0].status is EmbeddingStatus.EXCLUDED
    assert reviewed.outcomes[0].status is EmbeddingStatus.COMPUTED


def test_a_whole_asset_is_embedded_whether_or_not_it_was_confirmed(rig: Rig) -> None:
    report = rig.embed([EmbeddingSubject.of_asset(rig.second.id)])

    assert report.outcomes[0].status is EmbeddingStatus.COMPUTED


def test_confirmation_withdrawn_while_computing_stores_nothing(rig: Rig) -> None:
    class Withdrawing(FakeProvider):
        def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
            JobService(rig.workspace).mark(
                rig.confirmation, rig.first.id, AssetProgress.UNANNOTATED
            )
            yield from super().embed(request)

    rig.provider = Withdrawing()
    with pytest.raises(EmbeddingInvalid, match="changed while"):
        rig.embed([EmbeddingSubject.of_region(rig.boxes[0].id)])

    assert rig.service.list(rig.project.id, rig.first.id) == ()


def test_embed_confirmed_embeds_every_region_of_the_confirmed_assets_only(rig: Rig) -> None:
    rig.annotate(rig.second.id)

    report = rig.service.embed_confirmed(
        rig.project.id, MODEL, rig.provider, asset_ids=[rig.first.id, rig.second.id]
    )

    assert report.computed == 3 and report.excluded == 0
    assert {o.subject.annotation_id for o in report.outcomes} == {
        *(box.id for box in rig.boxes),
        rig.loose.id,
    }
    assert rig.service.list(rig.project.id, rig.second.id) == ()


def test_embed_confirmed_reuses_what_is_stored(rig: Rig) -> None:
    rig.service.embed_confirmed(rig.project.id, MODEL, rig.provider, asset_ids=[rig.first.id])

    again = rig.service.embed_confirmed(
        rig.project.id, MODEL, rig.provider, asset_ids=[rig.first.id]
    )

    assert (again.computed, again.reused) == (0, 3)


def test_embed_confirmed_reads_a_batch_by_its_members(rig: Rig) -> None:
    batch = BatchService(rig.workspace).create(rig.project.id, "all", [rig.first.id, rig.second.id])

    report = rig.service.embed_confirmed(rig.project.id, MODEL, rig.provider, batch_id=batch.id)

    assert report.computed == 3


def test_embed_confirmed_with_nothing_confirmed_is_an_empty_report(rig: Rig) -> None:
    rig.annotate(rig.second.id)

    report = rig.service.embed_confirmed(
        rig.project.id, MODEL, rig.provider, asset_ids=[rig.second.id]
    )

    assert report.outcomes == () and rig.provider.requests == []


def test_embed_confirmed_leaves_out_tags_and_3d_regions(rig: Rig) -> None:
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.add(
            Annotation(
                asset_id=rig.first.id,
                label_class="sign",
                schema_version=1,
                geometry=ClassificationGeometry(),
                provenance="human",
            )
        )

    report = rig.service.embed_confirmed(
        rig.project.id, MODEL, rig.provider, asset_ids=[rig.first.id]
    )

    assert report.computed == 3


def test_embed_confirmed_names_assets_or_a_batch_not_both_or_neither(rig: Rig) -> None:
    with pytest.raises(EmbeddingInvalid):
        rig.service.embed_confirmed(rig.project.id, MODEL, rig.provider)
    with pytest.raises(EmbeddingInvalid):
        rig.service.embed_confirmed(
            rig.project.id, MODEL, rig.provider, asset_ids=[rig.first.id], batch_id=uuid4()
        )


def test_a_geometry_edit_leaves_the_old_vector_stale_and_the_new_one_current(rig: Rig) -> None:
    subject = EmbeddingSubject.of_region(rig.boxes[0].id)
    old = rig.embed([subject]).outcomes[0].key
    listed = rig.service.listing(rig.project.id, rig.first.id, MODEL, EXTRACTION)
    assert [(item.embedding.key, item.current) for item in listed] == [(old, True)]

    with rig.workspace.unit_of_work() as uow:
        uow.annotations.update(rig.boxes[0].model_copy(update={"geometry": _box(9.0)}))
    assert [i.current for i in rig.service.listing(rig.project.id, rig.first.id, MODEL)] == [False]
    new = rig.embed([subject]).outcomes[0].key

    listed = rig.service.listing(rig.project.id, rig.first.id, MODEL, EXTRACTION)
    assert {item.embedding.key: item.current for item in listed} == {old: False, new: True}
    assert [row.key for row in rig.service.current(rig.project.id, rig.first.id, MODEL)] == [new]


def test_a_deleted_annotation_leaves_its_vector_stale_but_stored(rig: Rig) -> None:
    key = rig.embed([EmbeddingSubject.of_region(rig.loose.id)]).outcomes[0].key
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.delete(rig.loose.id)

    (item,) = rig.service.listing(rig.project.id, rig.first.id, MODEL)

    assert item.embedding.key == key and not item.current


def test_another_model_or_rule_makes_a_vector_stale(rig: Rig) -> None:
    rig.embed(
        [EmbeddingSubject.of_region(rig.boxes[0].id), EmbeddingSubject.of_asset(rig.first.id)]
    )
    other = MODEL.model_copy(update={"revision": REV2})

    under_other = rig.service.listing(rig.project.id, rig.first.id, other)
    under_rule = rig.service.listing(
        rig.project.id, rig.first.id, MODEL, RegionExtraction(context_margin=0.4)
    )

    assert [i.current for i in under_other] == [False, False]
    assert sorted(i.current for i in under_rule) == [False, True]


def test_the_tolerance_is_absolute_plus_relative() -> None:
    base = EmbeddingVector.of([1.0, -2.0, 100.0])

    def shifted(delta: float) -> EmbeddingVector:
        return EmbeddingVector.of([1.0 + delta, -2.0, 100.0])

    assert EMBEDDING_TOLERANCE == 1e-5
    assert embeddings_within_tolerance(shifted(1.9e-5), base)
    assert not embeddings_within_tolerance(shifted(2.2e-5), base)
    assert embeddings_within_tolerance(EmbeddingVector.of([1.0, -2.0, 100.0 + 9e-4]), base)
    assert not embeddings_within_tolerance(EmbeddingVector.of([1.0, -2.0, 100.0 + 1.2e-3]), base)
    assert not embeddings_within_tolerance(base, EmbeddingVector.of([1.0, -2.0]))
    assert embeddings_within_tolerance(shifted(0.1), base, tolerance=0.2)


@pytest.mark.parametrize(("offset", "same"), [(0.9e-5, True), (3e-5, False)])
def test_a_recomputed_vector_is_judged_by_the_declared_tolerance(
    rig: Rig, offset: float, same: bool
) -> None:
    class Offset(FakeProvider):
        def __init__(self, by: float) -> None:
            super().__init__()
            self.by = by

        def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
            for key in request.expected_keys():
                yield EmbeddingResult(
                    key, EmbeddingVector.of(v + self.by for v in (0.25, 0.5, 0.75, 1.0))
                )

    subject = EmbeddingSubject.of_region(rig.boxes[0].id)
    other = MODEL.model_copy(update={"revision": REV2})
    rig.provider = Offset(0.0)
    first = rig.embed([subject], MODEL).outcomes[0].key
    rig.provider = Offset(offset)
    second = rig.embed([subject], other).outcomes[0].key

    left = rig.service.read(rig.project.id, rig.first.id, first)
    right = rig.service.read(rig.project.id, rig.first.id, second)

    assert left != right or offset == 0
    assert embeddings_within_tolerance(right, left) is same


def test_embed_confirmed_reports_a_region_without_pixels_and_embeds_the_rest(rig: Rig) -> None:
    empty = mask_from_bitmap(bytes(400), height=20, width=20)
    with rig.workspace.unit_of_work() as uow:
        broken = uow.annotations.add(
            Annotation(
                asset_id=rig.first.id,
                label_class="sign",
                schema_version=1,
                geometry=empty,
                provenance="human",
            )
        )

    report = rig.service.embed_confirmed(
        rig.project.id, MODEL, rig.provider, asset_ids=[rig.first.id]
    )

    assert (report.computed, report.excluded) == (3, 1)
    (bad,) = [o for o in report.outcomes if o.status is EmbeddingStatus.EXCLUDED]
    assert bad.subject.annotation_id == broken.id and bad.key is None
    assert bad.reason is EmbeddingExclusion.NO_PIXELS


def test_embed_confirmed_refuses_more_regions_than_a_request_may_embed(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("visionset.kernel.services.embedding_service.MAX_EMBEDDING_SUBJECTS", 2)

    with pytest.raises(EmbeddingInvalid, match="at most 2"):
        rig.service.embed_confirmed(rig.project.id, MODEL, rig.provider, asset_ids=[rig.first.id])

    assert rig.provider.requests == []
    assert rig.service.listing(rig.project.id, rig.first.id, MODEL) == ()


def test_embed_confirmed_embeds_exactly_the_most_a_request_may(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("visionset.kernel.services.embedding_service.MAX_EMBEDDING_SUBJECTS", 3)

    report = rig.service.embed_confirmed(
        rig.project.id, MODEL, rig.provider, asset_ids=[rig.first.id]
    )

    assert report.computed == 3 and len(rig.provider.requests) == 1


def test_embed_confirmed_refuses_an_empty_list_of_assets(rig: Rig) -> None:
    with pytest.raises(EmbeddingInvalid, match="at least one asset"):
        rig.service.embed_confirmed(rig.project.id, MODEL, rig.provider, asset_ids=[])

    assert rig.provider.requests == []


def test_embed_confirmed_refuses_the_batch_of_another_project(rig: Rig) -> None:
    other = ProjectService(rig.workspace).create("other")
    foreign = BatchService(rig.workspace).create(other.id, "foreign")

    with pytest.raises(BatchNotFound):
        rig.service.embed_confirmed(rig.project.id, MODEL, rig.provider, batch_id=foreign.id)
    assert rig.provider.requests == []


def test_a_batch_cut_over_a_promoted_model_label_holds_it_unreviewed(rig: Rig) -> None:
    label = rig.annotate(rig.second.id, "model")
    rig.move(rig.second.id, AssetProgress.ANNOTATED)
    rig.settle()
    batches = BatchService(rig.workspace)
    again = batches.create(rig.project.id, "again", [rig.second.id])
    batches.approve(again.id)
    batches.start(again.id)
    (job,) = batches.jobs(again.id)
    assert (
        JobService(rig.workspace).get(job.id).progress[rig.second.id] is AssetProgress.PRE_LABELED
    )

    report = rig.embed([EmbeddingSubject.of_region(label.id)])

    assert report.outcomes[0].status is EmbeddingStatus.EXCLUDED
