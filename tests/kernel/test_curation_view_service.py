"""Saved curation views (#1783): store, rerun, freeze, review and read them against evidence.

The world is ``tests/fixtures/curation.py``: placed vectors and labels, so every expected result
is the kernel computation the view wraps, called directly.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from tests.fixtures.curation import MODEL, VECTORS, CurationWorld, curation_world
from tests.kernel.test_track_service import World

from visionset.kernel import (
    CurationItemNotFound,
    CurationViewFrozen,
    CurationViewNameTaken,
    CurationViewNotFound,
    CurationViewSpecInvalid,
    DatasetNotFound,
    EmbeddingInvalid,
    InvalidName,
    InvalidSubsetParameters,
    ProjectNotFound,
    ReleaseNotFound,
    StaleWrite,
)
from visionset.kernel.domain import (
    AnalyticsQuery,
    Annotation,
    CurationCoverage,
    CurationFreshness,
    CurationItemStatus,
    CurationViewMode,
    CurationViewSpec,
    NearDuplicateQuery,
    PolygonGeometry,
    SplitLeakageQuery,
    SubsetParameters,
    canonical_bytes,
    normalize_curation_spec,
    spec_digest,
)
from visionset.kernel.services import (
    AnalyticsService,
    CurationViewService,
    DatasetService,
    ProjectService,
    QualityService,
    ReleaseService,
    _analytics_curation,
    curation_view_service,
    quality_service,
)
from visionset.kernel.services import _analytics_review as review

FROZEN = CurationViewMode.FROZEN


@pytest.fixture()
def world(tmp_path: Path) -> Iterator[CurationWorld]:
    made = curation_world(tmp_path)
    yield made
    made.workspace.close()


@pytest.fixture()
def views(world: CurationWorld) -> CurationViewService:
    return CurationViewService(world.workspace)


def _keys(views: CurationViewService, world: CurationWorld, name: str, **knobs: Any) -> list[str]:
    detail = views.show(world.project.id, name, limit=500, **knobs)
    return [item.key for item in detail.items]


def _statuses(detail: Any) -> dict[str, CurationFreshness]:
    return {check.component: check.status for check in detail.evidence}


# --- storing and reading -----------------------------------------------------------------


def test_a_query_view_is_stored_unrun_and_reads_as_missing_evidence(
    world: CurationWorld, views: CurationViewService
) -> None:
    state = views.create(world.project.id, "queue", world.spec("review_queue"))

    assert (state.view.name, state.view.revisions) == ("queue", 1)
    assert (state.revision.number, state.revision.mode, state.revision.items) == (1, "query", 0)
    assert state.revision.evidence is None and state.revision.result_digest is None
    detail = views.show(world.project.id, "queue")
    assert detail.freshness is CurationFreshness.MISSING
    assert _statuses(detail) == {"scope": "missing", "algorithm": "missing"}
    assert all(check.current is not None for check in detail.evidence)
    assert (detail.items, detail.total) == ((), 0)
    assert [one.name for one in views.list(world.project.id)] == ["queue"]


def test_a_saved_spec_restores_byte_for_byte_and_normalizing_it_again_changes_nothing(
    world: CurationWorld, views: CurationViewService
) -> None:
    asked = world.spec(
        "near_duplicates",
        thresholds={"similarity": 0.9},
        parameters={"candidates": 3, "limit": 20},
        sort="asset",
    )
    state = views.create(world.project.id, "dups", asked)
    stored = views.show(world.project.id, "dups").revision

    assert canonical_bytes(stored.spec) == canonical_bytes(state.revision.spec)
    assert stored.spec.thresholds == {"similarity": 0.9}
    assert stored.spec.parameters["candidates"] == 3 and stored.spec.sort == "asset"
    assert stored.spec.embedding_model == MODEL
    again = views.create(world.project.id, "dups-2", stored.spec)
    assert again.revision.spec_digest == stored.spec_digest
    assert canonical_bytes(again.revision.spec) == canonical_bytes(stored.spec)


def test_every_default_is_written_into_the_stored_spec(
    world: CurationWorld, views: CurationViewService
) -> None:
    state = views.create(
        world.project.id, "subset", world.spec("subset_preview", parameters={"budget": 2})
    )

    spec = state.revision.spec
    assert spec.seed == 0
    assert spec.parameters == {
        "budget": 2,
        "method": "kcenter",
        "min_per_class": None,
        "max_per_class": None,
        "subject": "asset",
        "context_margin": 0.1,
        "min_side": 32,
        "square": True,
        "mask_outside": False,
    }


# --- running each kind ---------------------------------------------------------------------


def test_an_analytics_selection_holds_the_occurrences_its_bucket_resolves_to(
    world: CurationWorld, views: CurationViewService
) -> None:
    spec = world.spec(
        "analytics_selection", parameters={"metric": "class_counts", "bucket": "thing"}
    )
    views.create(world.project.id, "things", spec)
    state = views.run(world.project.id, "things")

    analytics = AnalyticsService(world.workspace)
    result = analytics.query(
        AnalyticsQuery(scope=world.dataset(), metric="class_counts", group_by="class")
    )
    (bucket,) = result.buckets
    expected = analytics.resolve_selection(bucket.selection.token, limit=200).items
    detail = views.show(world.project.id, "things", limit=500)
    assert [(one.asset_id, one.occurrence_id) for one in detail.items] == [
        (ref.asset_id, ref.occurrence_id) for ref in expected
    ]
    assert state.revision.items == len(expected) == 7
    assert [one.position for one in detail.items] == list(range(7))


def _other_label(world: CurationWorld, name: str) -> None:
    with world.workspace.unit_of_work() as uow:
        uow.annotations.add(
            Annotation(
                asset_id=world.assets[name].id,
                label_class="other",
                schema_version=1,
                geometry=PolygonGeometry(points=[(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)]),
                provenance="human",
            )
        )


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"classes": ["other"]}, ["A", "D"]),
        ({"geometry_kinds": ["polygon"]}, ["A", "D"]),
        ({"classes": ["thing"], "geometry_kinds": ["polygon"]}, []),
    ],
)
def test_a_saved_filter_is_kept_and_applied_when_the_view_runs(
    world: CurationWorld,
    views: CurationViewService,
    filters: dict[str, list[str]],
    expected: list[str],
) -> None:
    _other_label(world, "A")
    _other_label(world, "D")
    spec = world.spec("analytics_selection", filters=filters, parameters={"metric": "class_counts"})
    views.create(world.project.id, "narrow", spec)
    views.run(world.project.id, "narrow")

    detail = CurationViewService(world.workspace).show(world.project.id, "narrow", limit=500)
    stored = detail.revision.spec.filters.model_dump(mode="json")
    assert {name: value for name, value in stored.items() if value} == filters
    assert sorted(world.name(item.asset_id) for item in detail.items) == expected


@pytest.mark.parametrize("split", ["train", "val", "test"])
def test_a_saved_split_filter_holds_only_that_folds_images(
    world: CurationWorld, views: CurationViewService, split: str
) -> None:
    spec = world.spec(
        "analytics_selection",
        release=True,
        filters={"splits": [split]},
        parameters={"metric": "class_counts", "bucket": "thing"},
    )
    views.create(world.project.id, "fold", spec)
    views.run(world.project.id, "fold")

    held = {item.asset_id for item in views.show(world.project.id, "fold", limit=500).items}
    fold = set(getattr(ReleaseService(world.workspace).assignment(world.release.id), split))
    assert held == fold
    assert 0 < len(fold) < len(world.assets)


def test_a_review_queue_ranks_by_weighted_score_and_names_each_label(
    world: CurationWorld, views: CurationViewService
) -> None:
    def ran(name: str, **fields: Any) -> Any:
        views.create(world.project.id, name, world.spec("review_queue", **fields))
        views.run(world.project.id, name)
        return views.show(world.project.id, name).items

    items = ran("queue")
    twin, box_c = world.extra["twin"].id, world.boxes["C"].id
    assert [(one.group, one.annotation_id, one.score) for one in items] == [
        ("duplicate", min(twin, box_c, key=str), 3.0),
        ("duplicate", max(twin, box_c, key=str), 3.0),
        ("low_confidence", world.extra["low"].id, 1.7),
        ("unreviewed_model", world.extra["unreviewed"].id, 0.25),
    ]
    assert [world.name(one.asset_id) for one in items] == ["C", "C", "A", "B"]

    weighted = ran("weighted", weights={"duplicate": 0, "unreviewed_model": 10})
    assert [(one.group, one.score) for one in weighted] == [
        ("unreviewed_model", 2.5),
        ("low_confidence", 1.7),
    ]

    by_asset = [str(one.asset_id) for one in ran("sorted", sort="asset")]
    assert by_asset == sorted(by_asset)


def test_a_subset_view_holds_the_previews_picks_in_order(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(
        world.project.id, "subset", world.spec("subset_preview", parameters={"budget": 3}, seed=7)
    )
    views.run(world.project.id, "subset")

    report = QualityService(world.workspace).preview_embedding_subset(
        world.dataset_id, MODEL, SubsetParameters(budget=3, seed=7)
    )
    items = views.show(world.project.id, "subset").items
    assert [one.asset_id for one in items] == [pick.asset_id for pick in report.picks]
    assert len(items) == 3


def test_a_near_duplicate_view_lists_each_groups_members(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "dups", world.spec("near_duplicates"))
    views.run(world.project.id, "dups")

    report = QualityService(world.workspace).assess_near_duplicates(
        world.project.id, NearDuplicateQuery(scope=world.dataset()), MODEL
    )
    items = views.show(world.project.id, "dups").items
    assert [one.asset_id for one in items] == [
        member.asset_id for group in report.groups for member in group.members
    ]
    assert sorted(world.name(one.asset_id) for one in items) == ["A", "B", "D", "E", "F"]
    assert {one.group for one in items} == {"near:1", "near:2"}


def test_a_split_leakage_view_lists_the_releases_cross_fold_pairs(
    world: CurationWorld, views: CurationViewService
) -> None:
    spec = world.spec("split_leakage", release=True, embedding_model=MODEL)
    views.create(world.project.id, "leaks", spec)
    views.run(world.project.id, "leaks")

    report = QualityService(world.workspace).assess_split_leakage(
        world.project.id, SplitLeakageQuery(scope=world.released()), MODEL
    )
    items = views.show(world.project.id, "leaks").items
    assert [(one.asset_id, one.related_asset_id, one.score) for one in items] == [
        (one.left.asset_id, one.right.asset_id, one.similarity) for one in report.findings
    ]
    assert [one.group for one in items] == [
        f"{a}:{b}" for a, b in (f.split_pair for f in report.findings)
    ]


# --- reproducibility -----------------------------------------------------------------------


def test_running_unchanged_evidence_twice_reproduces_the_result(
    world: CurationWorld, views: CurationViewService
) -> None:
    fields: dict[str, dict[str, Any]] = {
        "analytics_selection": {"parameters": {"metric": "class_counts"}},
        "review_queue": {},
        "subset_preview": {"parameters": {"budget": 3}},
        "near_duplicates": {},
        "split_leakage": {
            "release": True,
            "embedding_model": MODEL,
            "thresholds": {"similarity": 0.5},
        },
    }
    for kind, given in fields.items():
        name = kind.replace("_", "-")
        views.create(world.project.id, name, world.spec(kind, **given))
        first = views.run(world.project.id, name).revision
        second = views.run(world.project.id, name).revision
        frozen = views.freeze(world.project.id, name).revision

        assert (second.mode, frozen.mode) == (CurationViewMode.QUERY, FROZEN), kind
        assert first.spec == second.spec == frozen.spec, kind
        assert first.result_digest == second.result_digest == frozen.result_digest, kind
        assert first.evidence == second.evidence == frozen.evidence, kind
        assert first.items == second.items == frozen.items > 0, kind
        assert (first.number, second.number, frozen.number) == (2, 3, 4), kind
        assert [_keys(views, world, name, revision=n) for n in (2, 3)] == [
            _keys(views, world, name, revision=4)
        ] * 2, kind
        assert views.show(world.project.id, name).freshness is CurationFreshness.FRESH, kind


def test_a_revision_is_never_overwritten(world: CurationWorld, views: CurationViewService) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    first = views.run(world.project.id, "queue").revision
    revised = views.revise(
        world.project.id, "queue", world.spec("review_queue", weights={"duplicate": 0})
    )
    views.run(world.project.id, "queue")

    kept = views.show(world.project.id, "queue", revision=first.number)
    assert kept.revision == first
    assert len(kept.items) == 4
    assert revised.revision.number == 3 and revised.revision.evidence is None
    assert views.show(world.project.id, "queue").revision.number == 4
    assert views.list(world.project.id)[0].revisions == 4


# --- freshness: reading never recomputes ---------------------------------------------------


def test_a_label_added_or_removed_makes_the_scope_stale(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    views.run(world.project.id, "queue")
    before = views.show(world.project.id, "queue")

    added = world.label("D", provenance="model", confidence=0.1)
    after_add = views.show(world.project.id, "queue")
    with world.workspace.unit_of_work() as uow:
        uow.annotations.delete(added.id)
    restored = views.show(world.project.id, "queue")
    with world.workspace.unit_of_work() as uow:
        uow.annotations.delete(world.extra["low"].id)
    after_remove = views.show(world.project.id, "queue")

    assert before.freshness is CurationFreshness.FRESH
    assert _statuses(after_add) == {"scope": "stale", "algorithm": "fresh"}
    assert after_add.items == before.items
    assert restored.freshness is CurationFreshness.FRESH
    assert _statuses(after_remove)["scope"] is CurationFreshness.STALE
    assert after_remove.revision == before.revision


@pytest.mark.parametrize("kind", ["dataset", "release"])
def test_a_clip_reusing_a_frame_makes_a_view_stale_until_it_is_run_again(
    tmp_path: Path, kind: str
) -> None:
    clips = World(tmp_path)
    clip = clips.clip((0,))
    (job,) = clips.working(clip.batch_id)
    clips.box(job, clip.at(0).asset_id)
    clips.jobs.complete(job.id)
    clips.batches.complete(clip.batch_id)
    DatasetService(clips.workspace).promote(clip.batch_id)
    scope_id = ProjectService(clips.workspace).get_dataset(clips.project.id).id
    if kind == "release":
        scope_id = ReleaseService(clips.workspace).publish(scope_id, "v1").id
    views = CurationViewService(clips.workspace)
    spec = {
        "kind": "analytics_selection",
        "scope": {"kind": kind, "id": str(scope_id)},
        "parameters": {"metric": "class_counts", "bucket": "car"},
    }
    views.create(clips.project.id, "cars", CurationViewSpec.model_validate(spec))
    views.run(clips.project.id, "cars")
    before = views.show(clips.project.id, "cars")

    later = clips.clip((0, 1))
    after = views.show(clips.project.id, "cars")
    views.run(clips.project.id, "cars")
    rerun = views.show(clips.project.id, "cars")

    assert before.freshness is CurationFreshness.FRESH
    assert _statuses(after) == {"scope": "stale", "algorithm": "fresh"}
    assert rerun.freshness is CurationFreshness.FRESH
    assert {one.occurrence_id for one in rerun.items} == {clip.at(0).id, later.at(0).id}
    clips.workspace.close()


def test_a_stored_vector_makes_a_vector_view_stale_and_nothing_else(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "dups", world.spec("near_duplicates"))
    views.run(world.project.id, "dups")

    world.embed("U")
    detail = views.show(world.project.id, "dups")

    assert _statuses(detail) == {"scope": "fresh", "algorithm": "fresh", "vectors": "stale"}
    assert detail.freshness is CurationFreshness.STALE
    rerun = views.run(world.project.id, "dups")
    assert (
        rerun.revision.evidence
        != views.show(world.project.id, "dups", revision=2).revision.evidence
    )
    assert views.show(world.project.id, "dups").freshness is CurationFreshness.FRESH


def test_a_changed_threshold_is_stale_where_the_algorithm_judges_by_it(
    world: CurationWorld, views: CurationViewService, monkeypatch: pytest.MonkeyPatch
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    views.run(world.project.id, "queue")

    monkeypatch.setattr(review, "LOW_CONFIDENCE_BELOW", 0.4)
    detail = views.show(world.project.id, "queue")

    assert _statuses(detail) == {"scope": "fresh", "algorithm": "stale"}
    assert detail.items and detail.revision.items == 4


def test_a_geometry_anomaly_view_runs_by_the_thresholds_its_spec_carries(
    world: CurationWorld, views: CurationViewService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every box is 4x4 on a 20x20 asset, a relative area of 0.04."""
    usual = views.create(
        world.project.id, "usual", world.spec("analytics_selection", parameters=ANOMALIES)
    )
    assert usual.revision.spec.thresholds == {"min_relative_area": 0.001, "max_aspect_ratio": 10.0}
    assert views.run(world.project.id, "usual").revision.items == 0

    spec = world.spec(
        "analytics_selection",
        parameters={**ANOMALIES, "bucket": "tiny"},
        thresholds={"min_relative_area": 0.05},
    )
    stored = views.create(world.project.id, "loose", spec, mode=FROZEN)
    assert stored.revision.spec.thresholds == {"min_relative_area": 0.05, "max_aspect_ratio": 10.0}
    assert stored.revision.items == len(world.assets)
    assert normalize_curation_spec(stored.revision.spec) == stored.revision.spec

    monkeypatch.setattr(_analytics_curation, "GEOMETRY_VERSION", 2)
    detail = views.show(world.project.id, "loose")
    assert _statuses(detail) == {"scope": "fresh", "algorithm": "stale"}


def test_the_digest_of_a_spec_that_takes_no_thresholds_is_what_it_was() -> None:
    spec = CurationViewSpec.model_validate(
        {
            "kind": "analytics_selection",
            "scope": {"kind": "dataset", "id": str(UUID(int=0))},
            "parameters": {"metric": "class_counts", "group_by": "class"},
        }
    )
    assert spec_digest(normalize_curation_spec(spec)) == (
        "6bf074dd4d79d49d24982aa8c8040d6068d2680b1b5e0fa883ed0dcf737e0daf"
    )


def test_a_comparison_stored_before_unanswered_ones_were_refused_reads_as_stale(
    world: CurationWorld, views: CurationViewService
) -> None:
    with pytest.MonkeyPatch.context() as before:
        before.setattr(curation_view_service, "_COVERAGE_VERSION", 0)
        views.create(world.project.id, "dups", world.spec("near_duplicates"), mode=FROZEN)

    assert _statuses(views.show(world.project.id, "dups"))["algorithm"] is CurationFreshness.STALE


def test_a_revised_threshold_is_a_new_revision_with_no_evidence_yet(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "dups", world.spec("near_duplicates"))
    views.run(world.project.id, "dups")

    views.revise(
        world.project.id, "dups", world.spec("near_duplicates", thresholds={"similarity": 0.9})
    )
    latest = views.show(world.project.id, "dups")
    earlier = views.show(world.project.id, "dups", revision=2)

    assert latest.freshness is CurationFreshness.MISSING and latest.items == ()
    assert earlier.freshness is CurationFreshness.FRESH
    rerun = views.run(world.project.id, "dups")
    names = {world.name(one.asset_id) for one in views.show(world.project.id, "dups").items}
    assert names == {"A", "B", "C", "D", "E", "F"}
    assert rerun.revision.spec.thresholds == {"similarity": 0.9}


def test_showing_a_view_writes_nothing(world: CurationWorld, views: CurationViewService) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    views.run(world.project.id, "queue")
    path = world.workspace.root / "visionset.db"
    before = path.stat().st_mtime_ns, path.read_bytes()

    views.show(world.project.id, "queue")

    assert (path.stat().st_mtime_ns, path.read_bytes()) == before


# --- frozen views ----------------------------------------------------------------------------


def test_a_frozen_view_keeps_its_ids_while_the_evidence_moves(
    world: CurationWorld, views: CurationViewService
) -> None:
    created = views.create(world.project.id, "frozen", world.spec("review_queue"), mode=FROZEN)
    held = views.show(world.project.id, "frozen").items

    with world.workspace.unit_of_work() as uow:
        uow.annotations.delete(world.extra["low"].id)
    later = views.show(world.project.id, "frozen")

    assert created.revision.mode is FROZEN and created.revision.items == 4
    assert later.items == held and later.freshness is CurationFreshness.STALE
    with pytest.raises(CurationViewFrozen, match="frozen"):
        views.run(world.project.id, "frozen")
    refrozen = views.freeze(world.project.id, "frozen")
    assert refrozen.revision.items == 3 and refrozen.revision.number == 2


# --- review status ---------------------------------------------------------------------------


def test_a_review_status_is_recorded_counted_filtered_and_carried_to_the_next_run(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    views.run(world.project.id, "queue")
    first, second, *_ = views.show(world.project.id, "queue").items

    reviewed = views.set_item_status(
        world.project.id, "queue", first.key, CurationItemStatus.REVIEWED
    )
    views.set_item_status(world.project.id, "queue", second.key, CurationItemStatus.SKIPPED)
    detail = views.show(world.project.id, "queue")
    only = views.show(world.project.id, "queue", status=CurationItemStatus.REVIEWED)

    assert reviewed.status is CurationItemStatus.REVIEWED and reviewed.status_at is not None
    assert detail.counts == {"pending": 2, "reviewed": 1, "skipped": 1}
    assert [one.key for one in only.items] == [first.key] and only.total == 1
    views.run(world.project.id, "queue")
    carried = {one.key: one.status for one in views.show(world.project.id, "queue").items}
    assert carried[first.key] is CurationItemStatus.REVIEWED
    assert carried[second.key] is CurationItemStatus.SKIPPED
    views.set_item_status(
        world.project.id, "queue", first.key, CurationItemStatus.PENDING, revision=2
    )
    assert views.show(world.project.id, "queue", revision=2).counts["reviewed"] == 0


def test_a_review_status_writes_through_to_nothing_the_view_names(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    views.run(world.project.id, "queue")
    items = views.show(world.project.id, "queue").items
    labelled = {name: asset.id for name, asset in world.assets.items()}

    def snapshot() -> Any:
        with world.workspace.unit_of_work() as uow:
            labels = {name: uow.annotations.list(one) for name, one in labelled.items()}
            job = uow.annotation_jobs.get(world.job.id)
            batch = uow.batches.get(world.batch_id)
            release = uow.releases.get(world.release.id)
            progress = uow.progress_of(world.job.id, list(labelled.values()))
        members = DatasetService(world.workspace).stats(world.dataset_id)
        return labels, job, batch, release, progress, members

    before = snapshot()
    for one in items:
        views.set_item_status(world.project.id, "queue", one.key, CurationItemStatus.REVIEWED)

    assert snapshot() == before
    assert views.show(world.project.id, "queue").freshness is CurationFreshness.FRESH


# --- releases are never touched ------------------------------------------------------------


def test_a_view_over_a_release_leaves_the_release_and_its_manifest_as_they_were(
    world: CurationWorld, views: CurationViewService
) -> None:
    releases = ReleaseService(world.workspace)
    before = releases.get(world.release.id)
    with world.workspace.blob_store.get(before.manifest_hash) as stream:
        manifest = stream.read()

    leaks = world.spec("split_leakage", release=True, embedding_model=MODEL)
    views.create(world.project.id, "leaks", leaks, mode=FROZEN)
    views.create(world.project.id, "dups", world.spec("near_duplicates", release=True))
    views.run(world.project.id, "dups")
    for item in views.show(world.project.id, "leaks").items:
        views.set_item_status(world.project.id, "leaks", item.key, CurationItemStatus.REVIEWED)
    views.delete(world.project.id, "leaks")

    after = releases.get(world.release.id)
    assert after == before
    with world.workspace.blob_store.get(after.manifest_hash) as stream:
        assert stream.read() == manifest
    assert releases.verify(world.release.id).ok


# --- isolation -------------------------------------------------------------------------------


def test_another_projects_view_reads_as_not_found_everywhere(
    world: CurationWorld, views: CurationViewService
) -> None:
    other = CurationWorld(world.workspace, "other")
    views.create(other.project.id, "theirs", other.spec("review_queue"))

    calls = [
        lambda: views.show(world.project.id, "theirs"),
        lambda: views.run(world.project.id, "theirs"),
        lambda: views.freeze(world.project.id, "theirs"),
        lambda: views.revise(world.project.id, "theirs", world.spec("review_queue")),
        lambda: views.set_item_status(world.project.id, "theirs", "x", CurationItemStatus.REVIEWED),
        lambda: views.delete(world.project.id, "theirs"),
    ]
    for call in calls:
        with pytest.raises(CurationViewNotFound):
            call()
    assert views.list(world.project.id) == []
    assert [one.name for one in views.list(other.project.id)] == ["theirs"]


def test_a_spec_cannot_name_another_projects_dataset_or_release(
    world: CurationWorld, views: CurationViewService
) -> None:
    other = CurationWorld(world.workspace, "other")

    with pytest.raises(DatasetNotFound):
        views.create(world.project.id, "theirs", other.spec("review_queue"))
    with pytest.raises(ReleaseNotFound):
        views.create(
            world.project.id,
            "theirs",
            other.spec("split_leakage", release=True, embedding_model=MODEL),
        )
    views.create(world.project.id, "mine", world.spec("review_queue"))
    with pytest.raises(DatasetNotFound):
        views.revise(world.project.id, "mine", other.spec("review_queue"))
    assert views.show(world.project.id, "mine").view.revisions == 1


def test_an_unknown_project_is_refused(views: CurationViewService, world: CurationWorld) -> None:
    with pytest.raises(ProjectNotFound):
        views.list(uuid4())
    with pytest.raises(ProjectNotFound):
        views.create(uuid4(), "x", world.spec("review_queue"))


# --- deleting ------------------------------------------------------------------------------


def test_deleting_a_view_removes_its_revisions_and_items_and_nothing_else(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"), mode=FROZEN)
    with world.workspace.unit_of_work() as uow:
        labels_before = sum(len(uow.annotations.list(a.id)) for a in world.assets.values())

    removed = views.delete(world.project.id, "queue")

    assert removed.name == "queue"
    with world.workspace.unit_of_work() as uow:
        assert sum(len(uow.annotations.list(a.id)) for a in world.assets.values()) == labels_before
    with world.workspace.metadata_store.engine.connect() as connection:
        for table in ("curation_view", "curation_view_revision", "curation_view_item"):
            count = connection.exec_driver_sql(f"select count(*) from {table}").scalar_one()
            assert count == 0, table
    with pytest.raises(CurationViewNotFound):
        views.show(world.project.id, "queue")
    assert views.create(world.project.id, "queue", world.spec("review_queue")).revision.number == 1


def test_deleting_the_project_deletes_its_views(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"), mode=FROZEN)

    ProjectService(world.workspace).delete(world.project.id, confirm=True)

    with world.workspace.metadata_store.engine.connect() as connection:
        assert (
            connection.exec_driver_sql("select count(*) from curation_view_item").scalar_one() == 0
        )


# --- refusals ------------------------------------------------------------------------------


ANOMALIES: dict[str, Any] = {"metric": "geometry_distribution", "group_by": "geometry_anomaly"}

INVALID_SPECS: list[tuple[str, dict[str, Any], str]] = [
    ("review_queue", {"version": 2}, "spec version 2"),
    ("review_queue", {"release": True}, "reads a dataset, not a release"),
    ("split_leakage", {}, "reads a release, not a dataset"),
    ("near_duplicates", {"filters": {"classes": ["thing"]}}, "takes no class"),
    ("near_duplicates", {"seed": 3}, "takes no seed"),
    (
        "subset_preview",
        {"parameters": {"budget": 2}, "embedding_model": None},
        "needs an embedding model",
    ),
    ("review_queue", {"embedding_model": MODEL}, "reads no embedding model"),
    ("near_duplicates", {"parameters": {"bogus": 1}}, "unknown parameter bogus"),
    ("near_duplicates", {"thresholds": {"iou": 0.5}}, "unknown threshold iou"),
    ("review_queue", {"weights": {"other": 1}}, "unknown weight other"),
    ("analytics_selection", {}, "needs metric"),
    ("subset_preview", {}, "needs budget"),
    ("subset_preview", {"parameters": {"budget": 0}}, "budget must be between"),
    ("near_duplicates", {"thresholds": {"similarity": 0.2}}, "threshold"),
    ("near_duplicates", {"parameters": {"candidates": "ten"}}, "not an integer"),
    (
        "near_duplicates",
        {"parameters": {"min_side": 8}},
        "region rule applies to subject region",
    ),
    ("review_queue", {"weights": {"duplicate": -1}}, "a weight is between 0 and 100"),
    (
        "review_queue",
        {"weights": {"duplicate": 0, "low_confidence": 0, "unreviewed_model": 0}},
        "at least one reason",
    ),
    ("analytics_selection", {"parameters": {"metric": "comparison"}}, "not served"),
    (
        "analytics_selection",
        {"parameters": {"metric": "class_counts", "group_by": "issue"}},
        "cannot be grouped by issue",
    ),
    (
        "analytics_selection",
        {"parameters": {"metric": "class_counts", "bucket": 3}},
        "bucket key",
    ),
    *(
        ("analytics_selection", {"parameters": parameters, "thresholds": thresholds}, match)
        for parameters, thresholds, match in (
            (ANOMALIES, {"min_relative_area": 1.5}, "min_relative_area"),
            (ANOMALIES, {"max_aspect_ratio": 0.5}, "max_aspect_ratio"),
            (ANOMALIES, {"similarity": 0.5}, "unknown threshold similarity"),
            ({"metric": "geometry_distribution"}, {"min_relative_area": 0.1}, "unknown threshold"),
            (
                {"metric": "geometry_distribution", "group_by": "width"},
                {"max_aspect_ratio": 5.0},
                "unknown threshold",
            ),
            (
                {"metric": "class_counts", "group_by": "geometry_anomaly"},
                {"max_aspect_ratio": 5.0},
                "unknown threshold",
            ),
            ({"metric": "class_counts"}, {"min_relative_area": 0.1}, "unknown threshold"),
        )
    ),
    ("split_leakage", {"release": True, "parameters": {"evidence": []}}, "evidence"),
    (
        "analytics_selection",
        {"parameters": {"metric": "class_counts", "bucket": "x" * 256}},
        "1 to 255 characters",
    ),
]


def test_each_invalid_spec_is_refused_before_anything_is_stored(
    world: CurationWorld, views: CurationViewService
) -> None:
    for kind, fields, match in INVALID_SPECS:
        with pytest.raises(CurationViewSpecInvalid, match=match):
            views.create(world.project.id, "bad", world.spec(kind, **fields))
        assert views.list(world.project.id) == [], match


def test_a_value_the_spec_model_cannot_hold_is_a_validation_error(world: CurationWorld) -> None:
    with pytest.raises(ValidationError):
        world.spec("near_duplicates", thresholds={"similarity": float("nan")})
    with pytest.raises(ValidationError):
        world.spec("near_duplicates", extra=1)
    with pytest.raises(ValidationError):
        world.spec("clusters")


def test_a_name_that_is_not_a_slug_or_is_taken_is_refused(
    world: CurationWorld, views: CurationViewService
) -> None:
    for name in ("", "Has Caps", "with/slash", "x" * 65):
        with pytest.raises(InvalidName):
            views.create(world.project.id, name, world.spec("review_queue"))
    views.create(world.project.id, "queue", world.spec("review_queue"))
    with pytest.raises(CurationViewNameTaken):
        views.create(world.project.id, "queue", world.spec("near_duplicates"))


def test_an_unknown_revision_item_or_window_is_refused(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    with pytest.raises(CurationViewNotFound, match="no revision 9"):
        views.show(world.project.id, "queue", revision=9)
    with pytest.raises(CurationItemNotFound):
        views.set_item_status(world.project.id, "queue", "nope", CurationItemStatus.REVIEWED)
    with pytest.raises(ValidationError):
        views.show(world.project.id, "queue", limit=0)
    with pytest.raises(ValidationError):
        views.show(world.project.id, "queue", offset=-1)


def test_a_computation_that_cannot_answer_is_refused_and_stores_nothing(
    world: CurationWorld, views: CurationViewService
) -> None:
    spec = world.spec(
        "analytics_selection", parameters={"metric": "class_counts", "group_by": "split"}
    )
    views.create(world.project.id, "splits", spec)

    with pytest.raises(CurationViewSpecInvalid, match="the analytics answer is unavailable"):
        views.run(world.project.id, "splits")
    with pytest.raises(CurationViewSpecInvalid, match="subset preview chose nothing"):
        views.create(
            world.project.id,
            "regions",
            world.spec("subset_preview", parameters={"budget": 1, "subject": "region"}),
            mode=FROZEN,
        )
    with pytest.raises(InvalidSubsetParameters, match="more than the 6 comparable vectors"):
        views.create(
            world.project.id,
            "big",
            world.spec("subset_preview", parameters={"budget": 7}),
            mode=FROZEN,
        )
    assert views.show(world.project.id, "splits").view.revisions == 1
    assert [one.name for one in views.list(world.project.id)] == ["splits"]


BY_VECTOR: list[tuple[str, dict[str, Any]]] = [
    ("near_duplicates", {}),
    ("split_leakage", {}),
    ("analytics_selection", {"parameters": {"metric": "split_leakage"}}),
    ("analytics_selection", {"parameters": {"metric": "diversity", "group_by": "similarity"}}),
    ("analytics_selection", {"parameters": {"metric": "embedding_score_distribution"}}),
]


def test_a_comparison_with_no_vectors_is_refused_and_stores_nothing(
    world: CurationWorld, views: CurationViewService
) -> None:
    other = MODEL.model_copy(update={"revision": "b" * 64})
    for index, (kind, fields) in enumerate(BY_VECTOR):
        spec = world.spec(kind, release=True, embedding_model=other, **fields)
        views.create(world.project.id, f"asked-{index}", spec)

        for compute in (views.run, views.freeze):
            with pytest.raises(CurationViewSpecInvalid, match=r"not compared \(no_vectors\)"):
                compute(world.project.id, f"asked-{index}")
        with pytest.raises(CurationViewSpecInvalid, match="no_vectors"):
            views.create(world.project.id, "frozen", spec, mode=FROZEN)
    assert {one.name: one.revisions for one in views.list(world.project.id)} == {
        f"asked-{index}": 1 for index in range(len(BY_VECTOR))
    }


def test_an_analytics_selection_that_ignores_vectors_needs_none(
    world: CurationWorld, views: CurationViewService
) -> None:
    other = MODEL.model_copy(update={"revision": "b" * 64})
    for name, model in (("exact", None), ("ignored", other)):
        metric = "split_leakage" if model is None else "class_counts"
        spec = world.spec(
            "analytics_selection",
            release=True,
            embedding_model=model,
            parameters={"metric": metric},
        )
        stored = views.create(world.project.id, name, spec, mode=FROZEN)
        assert stored.revision.coverage is None


def test_a_near_duplicate_comparison_over_the_vector_limit_is_refused(
    world: CurationWorld, views: CurationViewService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(quality_service, "NEAR_DUPLICATE_MAX_VECTORS", 5)

    with pytest.raises(EmbeddingInvalid, match="at most 5 vectors"):
        views.create(world.project.id, "dups", world.spec("near_duplicates"), mode=FROZEN)
    assert views.list(world.project.id) == []


def test_a_vector_no_comparison_can_use_counts_as_absent(
    world: CurationWorld, views: CurationViewService
) -> None:
    world.provider.vectors = {
        **world.provider.vectors,
        world.assets["U"].id: (0.0,) * len(VECTORS["U"]),
    }
    world.embed("U")
    spec = world.spec("subset_preview", parameters={"budget": 3})

    stored = views.create(world.project.id, "zero", spec, mode=FROZEN)
    assert stored.revision.coverage == CurationCoverage(vectors=6, unembedded=1)


def test_a_split_leakage_comparison_over_the_vector_limit_is_refused(
    world: CurationWorld, views: CurationViewService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(quality_service, "NEAR_DUPLICATE_MAX_VECTORS", 5)
    spec = world.spec("split_leakage", release=True, embedding_model=MODEL)

    with pytest.raises(CurationViewSpecInvalid, match="too_many_vectors.*`evidence`"):
        views.create(world.project.id, "leaks", spec, mode=FROZEN)
    assert views.list(world.project.id) == []

    structural = {"evidence": ["exact_identity", "shared_sequence"]}
    kept = views.create(
        world.project.id,
        "leaks",
        world.spec("split_leakage", release=True, embedding_model=MODEL, parameters=structural),
        mode=FROZEN,
    )
    assert kept.revision.coverage is None


def test_split_leakage_by_near_duplicate_needs_a_model_and_the_other_kinds_do_not(
    world: CurationWorld, views: CurationViewService
) -> None:
    for evidence in (None, ["near_duplicate"]):
        parameters = {} if evidence is None else {"evidence": evidence}
        with pytest.raises(CurationViewSpecInvalid, match="exact_identity, shared_sequence"):
            views.create(
                world.project.id,
                "leaks",
                world.spec("split_leakage", release=True, parameters=parameters),
            )
    assert views.list(world.project.id) == []

    structural = {"evidence": ["exact_identity", "shared_sequence"]}
    kept = views.create(
        world.project.id,
        "leaks",
        world.spec("split_leakage", release=True, parameters=structural),
        mode=FROZEN,
    )
    assert (kept.revision.items, kept.revision.coverage) == (0, None)


def test_a_vector_view_keeps_how_many_assets_it_could_not_compare(
    world: CurationWorld, views: CurationViewService
) -> None:
    specs = {
        "near": world.spec("near_duplicates"),
        "leaks": world.spec("split_leakage", release=True, embedding_model=MODEL),
        "subset": world.spec("subset_preview", parameters={"budget": 3}),
        "diversity": world.spec(
            "analytics_selection",
            embedding_model=MODEL,
            parameters={"metric": "diversity", "group_by": "similarity"},
        ),
    }
    for name, spec in specs.items():
        views.create(world.project.id, name, spec, mode=FROZEN)
    world.embed("U")

    partial = CurationCoverage(vectors=6, unembedded=1)
    whole = CurationCoverage(vectors=7, unembedded=0)
    for name in specs:
        assert views.show(world.project.id, name).revision.coverage == partial, name
        assert views.freeze(world.project.id, name).revision.coverage == whole, name


def test_a_comparison_that_filled_its_candidates_says_so(
    world: CurationWorld, views: CurationViewService
) -> None:
    for name, kind in (("near", "near_duplicates"), ("leaks", "split_leakage")):
        spec = world.spec(
            kind,
            release=True,
            embedding_model=MODEL,
            parameters={"candidates": 1},
            thresholds={"similarity": 0.5},
        )
        coverage = views.create(world.project.id, name, spec, mode=FROZEN).revision.coverage

        assert coverage is not None and coverage.saturated > 0, kind


def test_a_result_over_the_item_bound_is_refused_not_truncated(
    world: CurationWorld, views: CurationViewService, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(curation_view_service, "CURATION_VIEW_MAX_ITEMS", 3)
    views.create(world.project.id, "queue", world.spec("review_queue"))

    with pytest.raises(CurationViewSpecInvalid, match="would hold 4 items, more than the 3"):
        views.run(world.project.id, "queue")
    assert views.show(world.project.id, "queue").view.revisions == 1


def test_a_run_racing_a_revision_is_refused_rather_than_reverting_the_spec(
    world: CurationWorld, views: CurationViewService, monkeypatch: pytest.MonkeyPatch
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    computing = CurationViewService._compute

    def revise_meanwhile(self: CurationViewService, *args: Any) -> Any:
        found = computing(self, *args)
        CurationViewService(world.workspace).revise(
            world.project.id, "queue", world.spec("review_queue", weights={"duplicate": 0})
        )
        return found

    monkeypatch.setattr(CurationViewService, "_compute", revise_meanwhile)
    with pytest.raises(StaleWrite, match="gained a revision after revision 1"):
        views.run(world.project.id, "queue")
    latest = views.show(world.project.id, "queue").revision
    assert latest.number == 2 and latest.spec.weights["duplicate"] == 0


# --- review status carried by when it was set ------------------------------------------------


def test_a_status_set_back_to_pending_stays_pending_on_the_next_run(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    views.run(world.project.id, "queue")
    key = views.show(world.project.id, "queue").items[0].key
    views.set_item_status(world.project.id, "queue", key, CurationItemStatus.REVIEWED)
    views.run(world.project.id, "queue")
    views.set_item_status(world.project.id, "queue", key, CurationItemStatus.PENDING)

    views.run(world.project.id, "queue")

    held = {one.key: one.status for one in views.show(world.project.id, "queue").items}
    assert held[key] is CurationItemStatus.PENDING
    assert views.show(world.project.id, "queue").counts[CurationItemStatus.REVIEWED] == 0


def test_the_status_set_last_is_carried_whichever_revision_it_was_set_on(
    world: CurationWorld, views: CurationViewService
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    views.run(world.project.id, "queue")
    views.run(world.project.id, "queue")
    key = views.show(world.project.id, "queue").items[0].key
    views.set_item_status(world.project.id, "queue", key, CurationItemStatus.REVIEWED, revision=3)
    views.set_item_status(world.project.id, "queue", key, CurationItemStatus.SKIPPED, revision=2)

    views.run(world.project.id, "queue")

    held = {one.key: one.status for one in views.show(world.project.id, "queue").items}
    assert held[key] is CurationItemStatus.SKIPPED
    untouched = [one for one in views.show(world.project.id, "queue").items if one.key != key]
    assert all(one.status_at is None for one in untouched)


# --- results are refused, never cut ----------------------------------------------------------


def test_a_near_duplicate_report_it_would_cut_is_refused(
    world: CurationWorld, views: CurationViewService
) -> None:
    report = QualityService(world.workspace).assess_near_duplicates(
        world.project.id, NearDuplicateQuery(scope=world.dataset(), limit=1), MODEL
    )
    assert report.groups_total == 2 and len(report.groups) == 1

    with pytest.raises(CurationViewSpecInvalid, match="found 0 exact and 2 near groups"):
        views.create(
            world.project.id,
            "dups",
            world.spec("near_duplicates", parameters={"limit": 1}),
            mode=CurationViewMode.FROZEN,
        )
    assert views.list(world.project.id) == []
    views.create(
        world.project.id,
        "dups",
        world.spec("near_duplicates", parameters={"limit": 2}),
        mode=CurationViewMode.FROZEN,
    )


def test_a_split_leakage_report_it_would_cut_is_refused(
    world: CurationWorld, views: CurationViewService
) -> None:
    loose = {"similarity": 0.5}
    report = QualityService(world.workspace).assess_split_leakage(
        world.project.id,
        SplitLeakageQuery(scope=world.released(), threshold=0.5, limit=1),
        MODEL,
    )
    assert report.findings_total > 1 and len(report.findings) == 1
    spec = world.spec(
        "split_leakage",
        release=True,
        embedding_model=MODEL,
        thresholds=loose,
        parameters={"limit": 1},
    )

    with pytest.raises(CurationViewSpecInvalid, match=f"found {report.findings_total} pairs"):
        views.create(world.project.id, "leaks", spec, mode=CurationViewMode.FROZEN)
    assert views.list(world.project.id) == []


def test_a_bucket_the_answer_does_not_hold_is_refused_not_stored_empty(
    world: CurationWorld, views: CurationViewService
) -> None:
    spec = world.spec(
        "analytics_selection", parameters={"metric": "class_counts", "bucket": "nothing"}
    )
    views.create(world.project.id, "none", spec)

    with pytest.raises(
        CurationViewSpecInvalid, match="has no bucket 'nothing'; its buckets are 'thing'"
    ):
        views.run(world.project.id, "none")
    assert views.show(world.project.id, "none").view.revisions == 1


# --- reading never computes, and a computation never outlives its evidence -------------------


_COMPUTATIONS = (
    (CurationViewService, "_compute"),
    (CurationViewService, "_selection"),
    (CurationViewService, "_review_queue"),
    (CurationViewService, "_subset"),
    (CurationViewService, "_near_duplicates"),
    (CurationViewService, "_split_leakage"),
    (AnalyticsService, "query_unpaged"),
    (QualityService, "preview_embedding_subset"),
    (QualityService, "assess_near_duplicates"),
    (QualityService, "assess_split_leakage"),
)


def test_reading_a_view_runs_no_computation(
    world: CurationWorld, views: CurationViewService, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = {
        "selection": world.spec("analytics_selection", parameters={"metric": "class_counts"}),
        "queue": world.spec("review_queue"),
        "subset": world.spec("subset_preview", parameters={"budget": 2}),
        "dups": world.spec("near_duplicates"),
        "leaks": world.spec("split_leakage", release=True, embedding_model=MODEL),
    }
    for name, spec in made.items():
        views.create(world.project.id, name, spec, mode=CurationViewMode.FROZEN)
        views.create(world.project.id, f"{name}-query", spec)
    world.label("D", provenance="model", confidence=0.1)
    world.embed("U")
    called: list[str] = []

    def refuse(name: str) -> Any:
        def recorded(*args: Any, **kwargs: Any) -> Any:
            called.append(name)
            raise AssertionError(f"{name} ran while a view was read")

        return recorded

    for owner, name in _COMPUTATIONS:
        monkeypatch.setattr(owner, name, refuse(name))

    listed = CurationViewService(world.workspace).list(world.project.id)
    shown = [
        CurationViewService(world.workspace).show(world.project.id, one.name) for one in listed
    ]

    assert called == []
    assert len(shown) == 10
    assert {one.view.name: one.freshness for one in shown if one.revision.mode is FROZEN} == {
        name: CurationFreshness.STALE for name in made
    }


def test_evidence_that_moves_during_a_computation_refuses_the_run(
    world: CurationWorld, views: CurationViewService, monkeypatch: pytest.MonkeyPatch
) -> None:
    views.create(world.project.id, "queue", world.spec("review_queue"))
    queue = CurationViewService._review_queue

    def label_meanwhile(self: CurationViewService, *args: Any) -> Any:
        found = queue(self, *args)
        world.label("D", provenance="model", confidence=0.1)
        return found

    monkeypatch.setattr(CurationViewService, "_review_queue", label_meanwhile)
    with pytest.raises(StaleWrite, match="changed while the view was computed"):
        CurationViewService(world.workspace).run(world.project.id, "queue")
    assert views.show(world.project.id, "queue").view.revisions == 1
