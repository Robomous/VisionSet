"""Split and sequence leakage across a release's folds (#1778).

The world publishes nine images under a train/val/test recipe first, reads the folds the recipe
gave them, and only then places each image's vector and sequence position by its fold, so every
expected finding is derived here from the cut rather than read back from the code under test.
Vectors sit in 16 dimensions, each image on its own axis unless a role below places it:

- ``t0`` (train) at 0 degrees and ``v0`` (val) at 5 in the first plane: a near duplicate across
  folds, cos 5.
- ``t1`` at 0 and ``t2`` at -4 (both train) in the second plane: a near duplicate inside one
  fold, never a finding.
- ``s0`` (test) at +20 in the second plane: a legitimate look-alike, cos 20 = 0.940 to ``t1``
  and cos 24 to ``t2``, below the 0.95 threshold.

One image sequence holds ``t1`` at 0, ``t2`` at 1, ``v1`` at 2 and ``s1`` at 5, so ``t2``~``v1``
and ``v1``~``s1`` are neighbours across folds and ``t1``~``t2`` neighbours inside one. ``v0``
and ``s0`` share the group label ``scene``.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from io import BytesIO
from itertools import permutations
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel import (
    AnalyticsScopeUnsupported,
    DatasetNotFound,
    NoSplitRecipe,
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
    EmbeddingVector,
    GeometryType,
    LabelClass,
    ManifestAsset,
    ManifestOccurrence,
    ManifestSource,
    NearDuplicateStatus,
    Release,
    SplitFold,
    SplitLeakageEvidence,
    SplitLeakageQuery,
    SplitLeakageReport,
    SplitRecipe,
    canonical_bytes,
)
from visionset.kernel.domain.split_leakage import (
    assemble_leakage,
    oriented,
    sequences_of,
    structural_pairs,
)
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
)

MODEL = EmbeddingModel(model_id="vit-b", revision="a" * 64, preprocessing_hash="p1")
DIMENSION = 16
EXACT = SplitLeakageEvidence.EXACT_IDENTITY
SEQUENCE = SplitLeakageEvidence.SHARED_SEQUENCE
NEAR = SplitLeakageEvidence.NEAR_DUPLICATE


def _cos(degrees: float) -> float:
    return math.cos(math.radians(degrees))


def _axis(at: int) -> tuple[float, ...]:
    values = [0.0] * DIMENSION
    values[at] = 1.0
    return tuple(values)


def _at(plane: int, degrees: float) -> tuple[float, ...]:
    values = [0.0] * DIMENSION
    values[2 * plane] = math.cos(math.radians(degrees))
    values[2 * plane + 1] = math.sin(math.radians(degrees))
    return tuple(values)


class ById:
    def __init__(self, vectors: Mapping[UUID, Sequence[float]]) -> None:
        self.vectors = vectors

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        for target in request.assets:
            if target.asset_key is not None:
                yield EmbeddingResult(
                    target.asset_key, EmbeddingVector.of(self.vectors[target.asset_id])
                )


class World:
    """Nine promoted images, ``v1`` published with a recipe, and roles named by fold."""

    def __init__(self, root: Path) -> None:
        self.workspace = WorkspaceService.init(root / "ws")
        self.project = ProjectService(self.workspace).create("leaks")
        self.dataset_id = ProjectService(self.workspace).get_dataset(self.project.id).id
        SchemaService(self.workspace).create_version(
            self.project.id, [LabelClass(name="thing", geometries=(GeometryType.BBOX,))]
        )
        with self.workspace.unit_of_work() as uow:
            ids = [self._asset(uow, f"image-{at}").id for at in range(9)]
            for asset_id in ids:
                uow.annotations.add(
                    Annotation(
                        asset_id=asset_id,
                        label_class="thing",
                        schema_version=1,
                        geometry=BboxGeometry(x=1.0, y=1.0, width=4.0, height=4.0),
                        provenance="human",
                    )
                )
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
        releases = ReleaseService(self.workspace)
        self.plain = releases.publish(
            self.dataset_id, "v1", split=SplitRecipe(train=0.4, val=0.3, test=0.3)
        )
        assignment = releases.assignment(self.plain.id)
        self.folds: dict[UUID, SplitFold] = {}
        by_fold: dict[str, list[UUID]] = {}
        for fold in ("train", "val", "test"):
            members = sorted(getattr(assignment, fold), key=lambda one: one.int)
            by_fold[fold] = members
            self.folds.update(dict.fromkeys(members, fold))
        assert [len(by_fold[fold]) >= 2 for fold in ("val", "test")] == [True, True]
        assert len(by_fold["train"]) >= 3
        train, val, test = by_fold["train"], by_fold["val"], by_fold["test"]
        self.role = {
            "t0": train[0],
            "t1": train[1],
            "t2": train[2],
            "v0": val[0],
            "v1": val[1],
            "s0": test[0],
            "s1": test[1],
        }
        self.source_id = uuid4()
        self.release = self._sequenced(releases)
        vectors = {asset_id: _axis(at + 6) for at, asset_id in enumerate(ids)}
        placed = {"t0": (0, 0), "v0": (0, 5), "t1": (1, 0), "t2": (1, -4), "s0": (1, 20)}
        for name, (plane, degrees) in placed.items():
            vectors[self.role[name]] = _at(plane, degrees)
        self.provider = ById(vectors)
        self.ids = ids

    def embed(self) -> None:
        EmbeddingService(self.workspace).embed(
            self.project.id,
            [EmbeddingSubject.of_asset(one) for one in self.ids],
            MODEL,
            self.provider,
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

    def _sequenced(self, releases: ReleaseService) -> Release:
        """``v1`` again as ``seq``: one image sequence and the group label ``scene``."""
        manifest = releases.manifest(self.plain.id)
        labelled = {self.role["v0"], self.role["s0"]}
        assets = tuple(
            one.model_copy(update={"group_label": "scene"}) if one.asset_id in labelled else one
            for one in manifest.assets
        )
        source = ManifestSource(
            source_id=self.source_id,
            occurrences=tuple(
                ManifestOccurrence(position=position, timestamp=None, asset_id=self.role[name])
                for name, position in (("t1", 0), ("t2", 1), ("v1", 2), ("s1", 5))
            ),
        )
        return self.forge(
            manifest.model_copy(update={"assets": assets, "sources": (source,)}), "seq"
        )

    def forge(self, manifest: object, tag: str) -> Release:
        stored = self.workspace.blob_store.put(BytesIO(canonical_bytes(manifest)))  # type: ignore[arg-type]
        with self.workspace.unit_of_work() as uow:
            return uow.releases.add(
                self.plain.model_copy(
                    update={
                        "id": uuid4(),
                        "tag": tag,
                        "manifest_hash": stored,
                        "asset_count": len(manifest.assets),  # type: ignore[attr-defined]
                    }
                )
            )

    def report(
        self, model: EmbeddingModel | None = MODEL, release: Release | None = None, **fields: object
    ) -> SplitLeakageReport:
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=(release or self.release).id)
        query = SplitLeakageQuery.model_validate({"scope": scope, **fields})
        return QualityService(self.workspace).assess_split_leakage(self.project.id, query, model)

    def name(self, asset_id: UUID) -> str:
        return next((n for n, i in self.role.items() if i == asset_id), str(asset_id))

    def pairs(self, report: SplitLeakageReport) -> dict[tuple[str, str], tuple[str, ...]]:
        return {
            (self.name(one.left.asset_id), self.name(one.right.asset_id)): tuple(
                kind.value for kind in one.evidence
            )
            for one in report.findings
        }


@pytest.fixture()
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def test_adjacent_frames_across_folds_and_near_duplicates_are_found(world: World) -> None:
    world.embed()

    report = world.report()

    assert world.pairs(report) == {
        ("t0", "v0"): ("near_duplicate",),
        ("t2", "v1"): ("shared_sequence",),
        ("v1", "s1"): ("shared_sequence",),
        ("v0", "s0"): ("shared_sequence",),
    }
    near = next(one for one in report.findings if NEAR in one.evidence)
    assert near.split_pair == ("train", "val")
    assert near.similarity == pytest.approx(_cos(5), abs=1e-6)
    assert (near.left.fold, near.right.fold) == ("train", "val")
    boundary = next(one for one in report.findings if world.name(one.left.asset_id) == "t2")
    assert boundary.sequence is not None
    assert (boundary.sequence.source_id, boundary.sequence.left_position) == (world.source_id, 1)
    assert boundary.sequence.right_position == 2 and boundary.group_label is None
    assert boundary.similarity == pytest.approx(0.0, abs=1e-9)
    grouped = next(one for one in report.findings if world.name(one.left.asset_id) == "v0")
    assert (grouped.group_label, grouped.sequence, grouped.split_pair) == (
        "scene",
        None,
        ("val", "test"),
    )
    assert report.near_duplicate_status is NearDuplicateStatus.COMPUTED
    assert (report.assets, report.vectors, report.unembedded) == (9, 9, 0)
    assert (report.exact_identity_total, report.shared_sequence_total) == (0, 3)
    assert (report.near_duplicate_total, report.findings_total, report.truncated) == (1, 4, False)
    assert report.model == MODEL and report.identity is not None and len(report.identity) == 64


def test_same_fold_neighbours_and_near_duplicates_are_never_findings(world: World) -> None:
    world.embed()

    report = world.report(threshold=0.5, candidates=50)

    assert all(one.left.fold != one.right.fold for one in report.findings)
    assert all(one.split_pair == (one.left.fold, one.right.fold) for one in report.findings)
    assert ("t1", "t2") not in world.pairs(report)
    assert ("t2", "t1") not in world.pairs(report)


def test_a_legitimate_look_alike_below_the_threshold_is_not_a_near_duplicate(
    world: World,
) -> None:
    world.embed()

    strict = world.pairs(world.report())
    loose = world.pairs(world.report(threshold=0.93))
    weakest = min(
        one.similarity
        for one in world.report(threshold=0.93).findings
        if one.evidence == ("near_duplicate",) and one.similarity is not None
    )
    at_it = world.pairs(world.report(threshold=weakest))

    assert ("t1", "s0") not in strict and ("t2", "s0") not in strict
    assert loose[("t1", "s0")] == at_it[("t1", "s0")] == ("near_duplicate",)
    assert ("t2", "s0") not in loose


def test_without_a_model_the_sequence_evidence_stands_and_says_so(world: World) -> None:
    report = world.report(model=None)

    assert report.near_duplicate_status is NearDuplicateStatus.MODEL_ABSENT
    assert (report.model, report.identity, report.vectors) == (None, None, 0)
    assert world.pairs(report) == {
        ("t2", "v1"): ("shared_sequence",),
        ("v1", "s1"): ("shared_sequence",),
        ("v0", "s0"): ("shared_sequence",),
    }
    assert all(one.similarity is None for one in report.findings)


def test_before_any_vector_nothing_is_judged_by_vectors(world: World) -> None:
    report = world.report()

    assert report.near_duplicate_status is NearDuplicateStatus.NO_VECTORS
    assert (report.vectors, report.unembedded, report.near_duplicate_total) == (0, 9, 0)
    assert report.findings_total == 3


def test_too_many_vectors_are_not_compared_and_say_so(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.embed()
    monkeypatch.setattr(quality_service, "NEAR_DUPLICATE_MAX_VECTORS", 8)

    report = world.report()

    assert report.near_duplicate_status is NearDuplicateStatus.TOO_MANY_VECTORS
    assert (report.vectors, report.identity, report.near_duplicate_total) == (0, None, 0)
    assert report.findings_total == 3


def test_a_closer_neighbour_in_the_same_fold_never_takes_a_cross_fold_candidate(
    world: World,
) -> None:
    for name, degrees in (("t1", 0), ("t2", 1), ("s0", 3)):
        world.provider.vectors[world.role[name]] = _at(2, degrees)  # type: ignore[index]
    world.embed()

    report = world.report(candidates=1)

    found = world.pairs(report)
    assert found[("t1", "s0")] == ("near_duplicate",)
    assert found[("t2", "s0")] == ("near_duplicate",)
    assert ("t1", "t2") not in found
    assert report.saturated > 0


def test_the_report_is_deterministic_and_cut_in_order(world: World) -> None:
    world.embed()

    first, again = world.report(), world.report()
    cut = world.report(limit=1)

    assert first == again
    assert [world.name(one.left.asset_id) for one in first.findings][0] == "t2"
    assert cut.findings == first.findings[:1]
    assert (cut.findings_total, cut.shared_sequence_total, cut.truncated) == (4, 3, True)


def test_identical_bytes_share_a_fold_so_are_no_finding(world: World) -> None:
    manifest = ReleaseService(world.workspace).manifest(world.release.id)
    copied = next(one for one in manifest.assets if one.asset_id == world.role["t0"])
    twin = copied.model_copy(update={"asset_id": uuid4()})
    forged = world.forge(manifest.model_copy(update={"assets": (*manifest.assets, twin)}), "twin")
    world.embed()

    report = world.report(release=forged)

    assert report.exact_identity_total == 0
    both = {twin.asset_id, world.role["t0"]}
    assert all({one.left.asset_id, one.right.asset_id} != both for one in report.findings)
    (near,) = [one for one in report.findings if NEAR in one.evidence]
    assert near.left.asset_id == min(both, key=lambda one: one.int)
    assert report.vectors == 9


def test_nothing_is_written(world: World) -> None:
    world.embed()

    def rows() -> tuple[object, ...]:
        with world.workspace.unit_of_work() as uow:
            held = uow.embeddings.for_assets(world.ids)
            return (
                sorted(str(one) for rows in held.values() for one in rows),
                sorted(str(one) for i in world.ids for one in uow.annotations.list(i)),
                sorted(str(one) for one in uow.assets.list(world.project.id)),
                sorted(str(one) for one in uow.releases.list(world.dataset_id)),
            )

    before = rows()
    world.report()
    world.report(model=None, threshold=0.5)

    assert rows() == before


def test_what_has_no_folds_or_is_not_this_projects_is_refused(world: World) -> None:
    quality = QualityService(world.workspace)
    unsplit = ReleaseService(world.workspace).publish(world.dataset_id, "whole")
    stranger = ProjectService(world.workspace).create("elsewhere")
    elsewhere = ProjectService(world.workspace).get_dataset(stranger.id).id

    def scope(kind: AnalyticsScopeKind, id_: UUID) -> SplitLeakageQuery:
        return SplitLeakageQuery(scope=AnalyticsScopeRef(kind=kind, id=id_))

    with pytest.raises(NoSplitRecipe, match="no split folds"):
        quality.assess_split_leakage(
            world.project.id, scope(AnalyticsScopeKind.DATASET, world.dataset_id)
        )
    with pytest.raises(DatasetNotFound):
        quality.assess_split_leakage(world.project.id, scope(AnalyticsScopeKind.DATASET, elsewhere))
    with pytest.raises(NoSplitRecipe):
        quality.assess_split_leakage(
            world.project.id, scope(AnalyticsScopeKind.RELEASE, unsplit.id)
        )
    with pytest.raises(ReleaseNotFound):
        quality.assess_split_leakage(
            stranger.id, scope(AnalyticsScopeKind.RELEASE, world.release.id)
        )
    with pytest.raises(ReleaseNotFound):
        quality.assess_split_leakage(world.project.id, scope(AnalyticsScopeKind.RELEASE, uuid4()))
    with pytest.raises(ProjectNotFound):
        quality.assess_split_leakage(uuid4(), scope(AnalyticsScopeKind.RELEASE, world.release.id))
    with pytest.raises(AnalyticsScopeUnsupported):
        quality.assess_split_leakage(world.project.id, scope(AnalyticsScopeKind.VIEW, uuid4()))


_SCOPE = {"kind": "release", "id": str(uuid4())}


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"scope": _SCOPE, "threshold": 0.49},
        {"scope": _SCOPE, "threshold": 1.01},
        {"scope": _SCOPE, "candidates": 0},
        {"scope": _SCOPE, "candidates": 51},
        {"scope": _SCOPE, "limit": 0},
        {"scope": _SCOPE, "limit": 201},
        {"scope": {"kind": "fold", "id": str(uuid4())}},
        {"scope": _SCOPE, "reassign": True},
        {"scope": _SCOPE, "evidence": []},
        {"scope": _SCOPE, "evidence": ["near_duplicate", "lookalike"]},
    ],
)
def test_a_query_out_of_range_is_refused_before_anything_is_read(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SplitLeakageQuery.model_validate(fields)


def _manifest_asset(
    name: str, *, content: str | None = None, label: str | None = None
) -> ManifestAsset:
    return ManifestAsset(
        asset_id=UUID(int=int(name[1:]) + 1),
        content_hash=content or name * 8,
        uri=f"/tmp/{name}.png",
        group_label=label,
    )


def test_exact_identity_across_folds_is_named_and_ranked_first() -> None:
    a1, a2 = _manifest_asset("a1", content="same"), _manifest_asset("a2", content="same")
    b3, b4 = _manifest_asset("b3", label="g"), _manifest_asset("b4", label="g")
    assets = [a1, a2, b3, b4]
    folds: dict[UUID, SplitFold] = {
        a1.asset_id: "test",
        a2.asset_id: "train",
        b3.asset_id: "val",
        b4.asset_id: "test",
    }
    pairs = structural_pairs(assets, folds, {})

    findings = assemble_leakage(assets, folds, {}, pairs, lambda *_: None, 0.95)

    exact, grouped = findings
    assert (exact.left.asset_id, exact.right.asset_id) == (a2.asset_id, a1.asset_id)
    assert (exact.evidence, exact.split_pair) == ((EXACT,), ("train", "test"))
    assert (grouped.evidence, grouped.group_label) == ((SEQUENCE,), "g")


def test_a_pair_carries_every_kind_of_evidence_it_holds() -> None:
    left, right = _manifest_asset("a1"), _manifest_asset("a2")
    folds: dict[UUID, SplitFold] = {left.asset_id: "val", right.asset_id: "train"}
    source = ManifestSource(
        source_id=UUID(int=99),
        occurrences=(
            ManifestOccurrence(position=3, timestamp=None, asset_id=left.asset_id),
            ManifestOccurrence(position=4, timestamp=None, asset_id=right.asset_id),
        ),
    )
    sequences = sequences_of([left, right], [source])
    pairs = structural_pairs([left, right], folds, sequences)

    (finding,) = assemble_leakage([left, right], folds, sequences, pairs, lambda *_: 0.97, 0.95)

    assert finding.evidence == (SEQUENCE, NEAR)
    assert (finding.left.asset_id, finding.left.fold) == (right.asset_id, "train")
    assert finding.sequence is not None
    assert (finding.sequence.left_position, finding.sequence.right_position) == (4, 3)


def test_the_findings_do_not_depend_on_the_order_they_are_given() -> None:
    assets = [_manifest_asset(f"a{at}", label="g" if at % 2 else None) for at in range(6)]
    folds: dict[UUID, SplitFold] = {
        one.asset_id: ("train", "val", "test")[at % 3] for at, one in enumerate(assets)
    }
    source = ManifestSource(
        source_id=UUID(int=7),
        occurrences=tuple(
            ManifestOccurrence(position=at, timestamp=None, asset_id=one.asset_id)
            for at, one in enumerate(assets)
        ),
    )
    sequences = sequences_of(assets, [source])
    scores = {oriented(assets[0].asset_id, assets[4].asset_id, folds): 0.99}

    def score(left: UUID, right: UUID) -> float | None:
        return scores.get(oriented(left, right, folds), 0.1)

    pairs = structural_pairs(assets, folds, sequences) | set(scores)
    expected = assemble_leakage(assets, folds, sequences, pairs, score, 0.95)

    for order in permutations(assets):
        again = structural_pairs(list(order), folds, sequences_of(list(order), [source]))
        assert (
            assemble_leakage(list(order), folds, sequences, again | set(scores), score, 0.95)
            == expected
        )
    assert expected[0].evidence == (SEQUENCE, NEAR)
    assert len(expected) == 9


def test_the_evidence_filter_keeps_order_and_drops_repeats() -> None:
    query = SplitLeakageQuery.model_validate(
        {"scope": _SCOPE, "evidence": ["near_duplicate", "exact_identity", "near_duplicate"]}
    )

    assert query.evidence == (EXACT, NEAR)
    assert SplitLeakageQuery.model_validate({"scope": _SCOPE}).evidence == (EXACT, SEQUENCE, NEAR)


def test_a_near_duplicate_behind_a_long_sequence_is_reached_by_its_evidence(
    tmp_path: Path,
) -> None:
    """400 frames alternating train and val give 399 sequence findings, all ranked above a
    lone near-duplicate pair: the default limit, or the largest, never reaches it."""
    workspace = WorkspaceService.init(tmp_path / "ws")
    try:
        project = ProjectService(workspace).create("long")
        SchemaService(workspace).create_version(
            project.id, [LabelClass(name="thing", geometries=(GeometryType.BBOX,))]
        )
        dataset_id = ProjectService(workspace).get_dataset(project.id).id
        with workspace.unit_of_work() as uow:
            ids = [
                uow.assets.add(
                    Asset(
                        project_id=project.id,
                        content_hash=workspace.blob_store.put(BytesIO(f"f-{at}".encode())),
                        uri=f"/tmp/f-{at}.png",
                        width=8,
                        height=8,
                    )
                ).id
                for at in range(440)
            ]
            for asset_id in ids:
                uow.dataset_members.add(DatasetMember(dataset_id=dataset_id, asset_id=asset_id))
        releases = ReleaseService(workspace)
        plain = releases.publish(dataset_id, "v1", split=SplitRecipe(train=0.5, val=0.5, test=0.0))
        assignment = releases.assignment(plain.id)
        train = sorted(assignment.train, key=lambda one: one.int)
        val = sorted(assignment.val, key=lambda one: one.int)
        crop, copy = train.pop(), val.pop()
        frames = [one for pair in zip(train, val, strict=False) for one in pair][:400]
        assert len(frames) == 400
        manifest = releases.manifest(plain.id)
        source = ManifestSource(
            source_id=uuid4(),
            occurrences=tuple(
                ManifestOccurrence(position=at, timestamp=None, asset_id=one)
                for at, one in enumerate(frames)
            ),
        )
        forged = manifest.model_copy(update={"sources": (source,)})
        stored = workspace.blob_store.put(BytesIO(canonical_bytes(forged)))
        with workspace.unit_of_work() as uow:
            release = uow.releases.add(
                plain.model_copy(update={"id": uuid4(), "tag": "long", "manifest_hash": stored})
            )
        EmbeddingService(workspace).embed(
            project.id,
            [EmbeddingSubject.of_asset(crop), EmbeddingSubject.of_asset(copy)],
            MODEL,
            ById({crop: _at(0, 0), copy: _at(0, 1)}),
        )
        scope = {"kind": "release", "id": str(release.id)}
        quality = QualityService(workspace)

        def report(**fields: object) -> SplitLeakageReport:
            query = SplitLeakageQuery.model_validate({"scope": scope, "threshold": 0.999, **fields})
            return quality.assess_split_leakage(project.id, query, MODEL)

        hidden, widest = report(), report(limit=200)
        near = report(evidence=["near_duplicate"])
    finally:
        workspace.close()

    for cut in (hidden, widest):
        assert cut.truncated and cut.near_duplicate_total == 1
        assert all(NEAR not in one.evidence for one in cut.findings)
    assert hidden.shared_sequence_total == 399
    (found,) = near.findings
    assert (found.left.asset_id, found.right.asset_id, found.evidence) == (crop, copy, (NEAR,))
    assert found.similarity == pytest.approx(_cos(1), abs=1e-9)
    assert (near.findings_total, near.truncated, near.evidence) == (1, False, (NEAR,))
    assert (near.shared_sequence_total, near.near_duplicate_total) == (399, 1)


def test_the_lowest_asset_id_of_a_fold_speaks_for_its_group_label() -> None:
    low, high, other = (
        _manifest_asset("a1", label="g"),
        _manifest_asset("a2", label="g"),
        _manifest_asset("a3", label="g"),
    )
    folds: dict[UUID, SplitFold] = {
        low.asset_id: "train",
        high.asset_id: "train",
        other.asset_id: "val",
    }

    pairs = structural_pairs([low, high, other], folds, {})

    assert pairs == {(low.asset_id, other.asset_id)}


def test_a_pair_in_two_sequences_names_the_nearest_positions() -> None:
    left, right = _manifest_asset("a1"), _manifest_asset("a2")
    folds: dict[UUID, SplitFold] = {left.asset_id: "train", right.asset_id: "val"}
    far = ManifestSource(
        source_id=UUID(int=1),
        occurrences=(
            ManifestOccurrence(position=0, timestamp=None, asset_id=left.asset_id),
            ManifestOccurrence(position=5, timestamp=None, asset_id=right.asset_id),
        ),
    )
    near = ManifestSource(
        source_id=UUID(int=2),
        occurrences=(
            ManifestOccurrence(position=10, timestamp=None, asset_id=left.asset_id),
            ManifestOccurrence(position=11, timestamp=None, asset_id=right.asset_id),
        ),
    )
    sequences = sequences_of([left, right], [far, near])
    pairs = structural_pairs([left, right], folds, sequences)

    (finding,) = assemble_leakage([left, right], folds, sequences, pairs, lambda *_: None, 0.95)

    assert finding.sequence is not None
    assert (finding.sequence.source_id, finding.sequence.left_position) == (UUID(int=2), 10)
    assert finding.sequence.right_position == 11


def test_an_unscored_pair_falls_behind_every_scored_one_of_its_rank() -> None:
    first, second, third, fourth = (
        _manifest_asset(f"a{at}", label=f"g{at // 2}") for at in range(4)
    )
    assets = [first, second, third, fourth]
    folds: dict[UUID, SplitFold] = {
        first.asset_id: "train",
        second.asset_id: "val",
        third.asset_id: "val",
        fourth.asset_id: "test",
    }
    scored = oriented(third.asset_id, fourth.asset_id, folds)

    def score(left: UUID, right: UUID) -> float | None:
        return -0.5 if oriented(left, right, folds) == scored else None

    pairs = structural_pairs(assets, folds, {})
    ahead, behind = assemble_leakage(assets, folds, {}, pairs, score, 0.95)

    assert (ahead.left.asset_id, ahead.right.asset_id, ahead.similarity) == (
        third.asset_id,
        fourth.asset_id,
        -0.5,
    )
    assert (behind.left.asset_id, behind.similarity) == (first.asset_id, None)
