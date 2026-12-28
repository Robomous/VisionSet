"""Exact and near-duplicate evidence over stored embeddings (#1774).

Every vector is placed by hand at an angle, so each expected score is the cosine of an angle
worked out here rather than read back from the code under test. Image vectors:

- ``A`` at 0 degrees and ``B`` at 8 in the first plane, ``C`` at 20: A~B and B~C clear 0.95,
  A~C (cos 20 = 0.940) does not, so a chain.
- ``D`` at 0 degrees, ``E`` at +5 and ``F`` at -5 in the second plane: a three-way clique whose
  weakest pair is E~F at cos 10.
- ``U`` orthogonal to both planes: unrelated.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, datetime
from io import BytesIO
from itertools import permutations
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel import (
    AnalyticsScopeUnsupported,
    EmbeddingInvalid,
    ProjectNotFound,
    ReleaseNotFound,
)
from visionset.kernel.domain import (
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Annotation,
    Asset,
    AssetProgress,
    BboxGeometry,
    DatasetMember,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    EmbeddingVector,
    GeometryType,
    LabelClass,
    NearDuplicateQuery,
    NearDuplicateReport,
    Release,
    StoredEmbedding,
    canonical_bytes,
)
from visionset.kernel.domain.near_duplicates import anchored_groups, pair_of
from visionset.kernel.domain.vector_index import IndexedVector, VectorIndexSpec, index_entry
from visionset.kernel.services import (
    BatchService,
    DatasetService,
    EmbeddingService,
    JobService,
    ProjectService,
    QualityService,
    ReleaseService,
    SchemaService,
    WorkspaceService,
    quality_service,
    vector_index_service,
)

MODEL = EmbeddingModel(model_id="vit-b", revision="a" * 64, preprocessing_hash="p1")
NAMES = ("A", "B", "C", "D", "E", "F", "U")


def _at(plane: int, degrees: float) -> tuple[float, ...]:
    values = [0.0] * 5
    values[2 * plane] = math.cos(math.radians(degrees))
    values[2 * plane + 1] = math.sin(math.radians(degrees))
    return tuple(values)


VECTORS: dict[str, tuple[float, ...]] = {
    "A": _at(0, 0),
    "B": _at(0, 8),
    "C": _at(0, 20),
    "D": _at(1, 0),
    "E": _at(1, 5),
    "F": _at(1, -5),
    "U": (0.0, 0.0, 0.0, 0.0, 1.0),
}


def _cos(degrees: float) -> float:
    return math.cos(math.radians(degrees))


class ById:
    def __init__(self, vectors: Mapping[UUID, Sequence[float]]) -> None:
        self.vectors = vectors

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        for target in request.assets:
            if target.asset_key is not None:
                yield EmbeddingResult(
                    target.asset_key, EmbeddingVector.of(self.vectors[target.asset_id])
                )
            for region in target.regions:
                yield EmbeddingResult(
                    region.key, EmbeddingVector.of(self.vectors[region.annotation_id])
                )


class World:
    """Seven trunk images named as in ``VECTORS``, one box each, every image embedded."""

    def __init__(self, root: Path) -> None:
        self.workspace = WorkspaceService.init(root / "ws")
        self.project = ProjectService(self.workspace).create("dups")
        self.dataset_id = ProjectService(self.workspace).get_dataset(self.project.id).id
        SchemaService(self.workspace).create_version(
            self.project.id, [LabelClass(name="thing", geometries=(GeometryType.BBOX,))]
        )
        with self.workspace.unit_of_work() as uow:
            self.assets = {name: self._asset(uow, name) for name in NAMES}
            self.labels = {
                name: uow.annotations.add(
                    Annotation(
                        asset_id=asset.id,
                        label_class="thing",
                        schema_version=1,
                        geometry=BboxGeometry(x=1.0, y=1.0, width=4.0, height=4.0),
                        provenance="human",
                    )
                )
                for name, asset in self.assets.items()
            }
        ids = [asset.id for asset in self.assets.values()]
        batches = BatchService(self.workspace)
        batch = batches.create(self.project.id, "batch", ids)
        batches.approve(batch.id)
        batches.start(batch.id)
        (job,) = batches.jobs(batch.id)
        JobService(self.workspace).start(job.id)
        for asset_id in ids:
            JobService(self.workspace).mark(job.id, asset_id, AssetProgress.ANNOTATED)
        batches.finish(batch.id)
        DatasetService(self.workspace).promote(batch.id)
        vectors: dict[UUID, Sequence[float]] = {}
        for name, asset in self.assets.items():
            vectors[asset.id] = vectors[self.labels[name].id] = VECTORS[name]
        self.provider = ById(vectors)
        EmbeddingService(self.workspace).embed(
            self.project.id, [EmbeddingSubject.of_asset(one) for one in ids], MODEL, self.provider
        )

    def _asset(self, uow, name: str) -> Asset:  # type: ignore[no-untyped-def]
        return uow.assets.add(
            Asset(
                project_id=self.project.id,
                content_hash=self.workspace.blob_store.put(BytesIO(name.encode())),
                uri=f"/tmp/{name}.png",
                width=20,
                height=20,
            )
        )

    def report(self, **fields: object) -> NearDuplicateReport:
        query = NearDuplicateQuery.model_validate(fields)
        return QualityService(self.workspace).assess_near_duplicates(self.project.id, query, MODEL)

    def name(self, asset_id: UUID) -> str:
        return next(name for name, asset in self.assets.items() if asset.id == asset_id)

    def twin_release(self) -> tuple[Release, UUID]:
        """A release whose manifest repeats ``A``'s bytes under a new asset id."""
        releases = ReleaseService(self.workspace)
        original = releases.publish(self.dataset_id, "v1")
        manifest = releases.manifest(original.id)
        copied = next(a for a in manifest.assets if a.asset_id == self.assets["A"].id)
        twin = copied.model_copy(update={"asset_id": uuid4()})
        forged = manifest.model_copy(update={"assets": (*manifest.assets, twin)})
        stored = self.workspace.blob_store.put(BytesIO(canonical_bytes(forged)))
        with self.workspace.unit_of_work() as uow:
            release = uow.releases.add(
                original.model_copy(
                    update={
                        "id": uuid4(),
                        "tag": "twin",
                        "manifest_hash": stored,
                        "asset_count": len(forged.assets),
                    }
                )
            )
        return release, twin.asset_id


@pytest.fixture()
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def _groups(world: World, report: NearDuplicateReport) -> list[list[str]]:
    return [sorted(world.name(one.asset_id) for one in group.members) for group in report.groups]


def _named(world: World, pair: object) -> tuple[str, str]:
    left, right = pair.left.asset_id, pair.right.asset_id  # type: ignore[attr-defined]
    return tuple(sorted((world.name(left), world.name(right))))  # type: ignore[return-value]


def test_a_clique_is_a_group_and_a_chain_is_a_group_and_a_bridge(world: World) -> None:
    report = world.report()

    assert _groups(world, report) == [["D", "E", "F"], ["A", "B"]]
    clique, pair = report.groups
    assert clique.min_score == pytest.approx(_cos(10), abs=1e-6)
    assert clique.max_score == pytest.approx(_cos(5), abs=1e-6)
    assert len(clique.pairs) == 3 and not clique.chained
    assert pair.min_score == pair.max_score == pytest.approx(_cos(8), abs=1e-6)
    assert pair.chained
    (bridge,) = report.bridges
    assert _named(world, bridge) == ("B", "C")
    assert bridge.score == pytest.approx(_cos(12), abs=1e-6)
    assert (report.vectors, report.unembedded, report.saturated) == (7, 0, 0)
    assert (report.groups_total, report.bridges_total, report.truncated) == (2, 1, False)
    assert report.exact == () and report.exact_total == 0


def test_the_report_names_what_judged_it(world: World) -> None:
    report = world.report(threshold=0.9, candidates=3)

    assert (report.version, report.index_version, report.metric) == (1, 1, "cosine")
    assert (report.model, report.extraction, report.subject_kind) == (
        MODEL,
        None,
        EmbeddingSubjectKind.ASSET,
    )
    assert (report.threshold, report.candidates) == (0.9, 3)
    assert report.scope == AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=world.dataset_id)
    assert len(report.identity) == 64 and report.evidence_revision


def test_a_threshold_is_inclusive_and_a_lower_one_joins_the_chain(world: World) -> None:
    at_eight = world.report(threshold=_cos(8) - 1e-9)
    above_eight = world.report(threshold=_cos(8) + 1e-6)
    loose = world.report(threshold=0.9)

    assert ["A", "B"] in _groups(world, at_eight)
    assert ["A", "B"] not in _groups(world, above_eight)
    assert ["A", "B", "C"] in _groups(world, loose)
    assert all(not group.chained for group in loose.groups)


def test_identical_vectors_are_a_group_at_a_threshold_of_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("A", "B"):
        monkeypatch.setitem(VECTORS, name, (1.0, 1.0, 0.0, 0.0, 0.0))
    world = World(tmp_path)

    assert _groups(world, world.report(threshold=1.0)) == [["A", "B"]]
    world.workspace.close()


def test_a_bounded_retrieval_still_scores_every_pair_of_a_group(world: World) -> None:
    report = world.report(candidates=1)

    assert _groups(world, report) == [["D", "E", "F"], ["A", "B"]]
    names = {_named(world, one) for one in report.groups[0].pairs}
    assert names == {("D", "E"), ("D", "F"), ("E", "F")}
    assert report.groups[0].min_score == pytest.approx(_cos(10), abs=1e-6)
    assert report.saturated == 6


def test_exact_duplicates_are_found_by_digest_and_never_as_a_near_pair(world: World) -> None:
    release, twin = world.twin_release()
    scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)

    report = world.report(scope=scope)

    (exact,) = report.exact
    assert set(exact.asset_ids) == {world.assets["A"].id, twin}
    assert exact.content_hash == world.assets["A"].content_hash
    assert report.vectors == 7
    held = {one.asset_id for group in report.groups for one in group.members}
    assert len(held & {world.assets["A"].id, twin}) == 1
    assert all(pair.score < 1.0 - 1e-9 for group in report.groups for pair in group.pairs)


def test_unrelated_images_are_in_no_group_and_no_bridge(world: World) -> None:
    report = world.report()

    unrelated = world.assets["U"].id
    assert all(unrelated != one.asset_id for group in report.groups for one in group.members)
    assert all(unrelated not in (b.left.asset_id, b.right.asset_id) for b in report.bridges)


def test_the_answer_does_not_depend_on_the_order_vectors_are_given() -> None:
    spec = VectorIndexSpec.of(MODEL, EmbeddingSubjectKind.ASSET)
    ids = {name: UUID(int=at + 1) for at, name in enumerate(NAMES)}
    entries = [_entry(spec, name, ids[name]) for name in NAMES]
    by_name = {entry.key: entry for entry in entries}
    edges = {
        pair_of(by_name[a], by_name[b]): _cos(angle)
        for a, b, angle in (("A", "B", 8), ("B", "C", 12), ("D", "E", 5), ("D", "F", 5))
    }

    expected = anchored_groups(entries, edges, 0.95)
    backwards = dict(reversed(list(edges.items())))

    for order in permutations(entries):
        assert anchored_groups(list(order), backwards, 0.95) == expected
    groups, bridges = expected
    assert [members for members, _ in groups] == [["D", "E", "F"], ["A", "B"]]
    assert [pair for pair, _ in bridges] == [("B", "C")]


def _entry(spec: VectorIndexSpec, name: str, asset_id: UUID) -> IndexedVector:
    values = VECTORS[name]
    stored = StoredEmbedding(
        key=name,
        asset_id=asset_id,
        annotation_id=None,
        occurrence_id=None,
        kind=EmbeddingSubjectKind.ASSET,
        dimension=len(values),
        content_hash="h" * 64,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        **MODEL.model_dump(),
    )
    return index_entry(spec, stored, EmbeddingVector.of(values))


def test_limit_cuts_each_list_and_says_so(world: World) -> None:
    report = world.report(limit=1)

    assert len(report.groups) == 1 and report.groups_total == 2
    assert report.truncated


def test_a_vector_never_stored_is_counted_and_not_compared(world: World) -> None:
    with world.workspace.unit_of_work() as uow:
        extra = world._asset(uow, "late")
        uow.dataset_members.add(DatasetMember(dataset_id=world.dataset_id, asset_id=extra.id))

    report = world.report()

    assert (report.vectors, report.unembedded) == (7, 1)


def test_regions_are_grouped_by_their_own_vectors(world: World) -> None:
    EmbeddingService(world.workspace).embed(
        world.project.id,
        [EmbeddingSubject.of_region(label.id) for label in world.labels.values()],
        MODEL,
        world.provider,
    )

    report = world.report(kind="region")

    assert report.subject_kind is EmbeddingSubjectKind.REGION
    assert report.extraction is not None and report.exact == ()
    labels = [
        sorted(
            next(n for n, a in world.labels.items() if a.id == one.annotation_id)
            for one in g.members
        )
        for g in report.groups
    ]
    assert labels == [["D", "E", "F"], ["A", "B"]]
    assert report.vectors == 7


def test_nothing_is_written(world: World) -> None:
    def rows() -> tuple[object, ...]:
        with world.workspace.unit_of_work() as uow:
            ids = [asset.id for asset in world.assets.values()]
            held = uow.embeddings.for_assets(ids)
            return (
                sorted(str(one) for rows in held.values() for one in rows),
                sorted(str(one) for i in ids for one in uow.annotations.list(i)),
                sorted(str(one) for one in uow.assets.list(world.project.id)),
            )

    before = rows()
    world.report()
    world.report(kind="region", threshold=0.5)

    assert rows() == before


@pytest.mark.parametrize(
    "fields",
    [
        {"threshold": 0.49},
        {"threshold": 1.01},
        {"candidates": 0},
        {"candidates": 51},
        {"limit": 0},
        {"limit": 201},
        {"kind": "frame"},
        {"extraction": {"min_side": 0}},
        {"verdict": "delete"},
    ],
)
def test_a_query_out_of_range_is_refused_before_anything_is_read(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        NearDuplicateQuery.model_validate(fields)


def test_what_cannot_be_compared_is_refused(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    release = ReleaseService(world.workspace).publish(world.dataset_id, "v1")
    on_release = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
    stranger = ProjectService(world.workspace).create("elsewhere")
    quality = QualityService(world.workspace)

    with pytest.raises(EmbeddingInvalid, match="regions"):
        world.report(kind="region", scope=on_release)
    with pytest.raises(ProjectNotFound):
        quality.assess_near_duplicates(uuid4(), NearDuplicateQuery(), MODEL)
    with pytest.raises(ReleaseNotFound):
        quality.assess_near_duplicates(stranger.id, NearDuplicateQuery(scope=on_release), MODEL)
    with pytest.raises(AnalyticsScopeUnsupported):
        world.report(scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.VIEW, id=uuid4()))
    monkeypatch.setattr(quality_service, "NEAR_DUPLICATE_MAX_VECTORS", 6)
    with pytest.raises(EmbeddingInvalid, match="at most 6 vectors"):
        world.report()


def test_a_vector_is_not_saturated_when_every_other_vector_was_retrieved(
    world: World,
) -> None:
    keep = {world.assets[name].id for name in ("D", "E", "F")}
    with world.workspace.unit_of_work() as uow:
        for asset in world.assets.values():
            if asset.id not in keep:
                for member in uow.dataset_members.list(world.dataset_id):
                    if member.asset_id == asset.id:
                        uow.dataset_members.delete(member.id)

    report = world.report(threshold=0.9, candidates=2)

    assert _groups(world, report) == [["D", "E", "F"]]
    assert (report.vectors, report.saturated) == (3, 0)


def test_an_oversized_scope_is_refused_before_any_vector_is_read(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unread(*_: object) -> None:
        raise AssertionError("a blob was read")

    monkeypatch.setattr(quality_service, "NEAR_DUPLICATE_MAX_VECTORS", 6)
    monkeypatch.setattr(vector_index_service, "read_stored", unread)

    with pytest.raises(EmbeddingInvalid, match="at most 6 vectors"):
        world.report()
