"""What releases, analytics and history say of a released workspace once this build upgrades it.

The workspaces are those under ``tests/fixtures/workspaces/split/``. Each one's own release
published its splits and recorded the folds; the counts here are written out from the README
beside them, so neither is worked out by the code under test.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.released_workspaces import ReleasedWorkspace, png, sha256, split_workspaces
from tests.fixtures.workspace_state import rows
from tests.kernel.test_analytics_refresh import _TOTAL, _answers, _kept, _refresh
from tests.kernel.test_derived_result_store import _garbage, _key, _other_format, _put
from tests.kernel.test_embedding import MODEL

from visionset.kernel.adapters import SqliteDerivedResultStore
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.domain import (
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    AssetReview,
    BatchGapCode,
    EvidenceStatus,
    IngestItemCounts,
    NotRecordedReason,
)
from visionset.kernel.services import (
    BACKUPS_DIRNAME,
    AnalyticsService,
    BatchService,
    DatasetService,
    ImageMeasurementService,
    IngestProfileService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)

HEAD_FORMAT = FORMATS[-1][1]

SPLIT = {fixture.tag: fixture for fixture in split_workspaces()}
EVERY = [pytest.param(fixture, id=tag) for tag, fixture in SPLIT.items()]

#: Labels in each fold, read off the seeds: one ``sign`` on each labeled image, and a ``light``
#: on seeds 1, 3 and 9.
FOLD_LABELS = {
    "by-asset": {"train": 8, "val": 3, "test": 3},
    "by-group": {"train": 5, "val": 8, "test": 1},
}
CLASS_COUNTS = {
    "v0.0.1-beta.1": {"sign": 11, "light": 3},
    "v0.1.0": {"sign": 10, "light": 3},
    "v0.3.1": {"sign": 10, "light": 3},
}

Open = Callable[[ReleasedWorkspace], WorkspaceService]


@pytest.fixture
def upgraded(tmp_path: Path) -> Iterator[Open]:
    opened: list[WorkspaceService] = []

    def build(fixture: ReleasedWorkspace) -> WorkspaceService:
        opened.append(WorkspaceService.open(fixture.materialize(tmp_path / "ws")))
        assert opened[-1].format_version == HEAD_FORMAT
        return opened[-1]

    yield build
    for workspace in opened:
        workspace.close()


def _dataset(workspace: WorkspaceService) -> UUID:
    (project,) = ProjectService(workspace).list()
    return ProjectService(workspace).get_dataset(project.id).id


def _ask(
    workspace: WorkspaceService,
    metric: AnalyticsMetric,
    group_by: AnalyticsGroupBy | None = None,
    *,
    release: UUID | None = None,
    fold: str | None = None,
) -> AnalyticsResult:
    kind = AnalyticsScopeKind.DATASET if release is None else AnalyticsScopeKind.RELEASE
    return AnalyticsService(workspace).query(
        AnalyticsQuery(
            scope=AnalyticsScopeRef(kind=kind, id=release or _dataset(workspace)),
            metric=metric,
            group_by=group_by,
            filters=AnalyticsFilters(splits=() if fold is None else (fold,)),
        )
    )


def _counts(result: AnalyticsResult) -> dict[str, float]:
    assert result.status is AnalyticsStatus.AVAILABLE, result.reason
    return {bucket.key: bucket.value for bucket in result.buckets}


def _class_counts(workspace: WorkspaceService) -> dict[str, float]:
    return _counts(_ask(workspace, AnalyticsMetric.CLASS_COUNTS, AnalyticsGroupBy.CLASS))


def _seeds(workspace: WorkspaceService, result: AnalyticsResult) -> dict[str, list[int]]:
    """The images behind each bucket, by the seed that draws them."""
    drawn = {sha256(png(seed)): seed for seed in range(1, 15)}
    held = {
        asset.id: drawn[asset.content_hash]
        for asset in DatasetService(workspace).assets(_dataset(workspace))
    }
    service = AnalyticsService(workspace)
    return {
        bucket.key: sorted(held[one] for one in service.selected_assets(bucket.selection.token)[1])
        for bucket in result.buckets
        if bucket.selection is not None
    }


# --- releases -----------------------------------------------------------------------------------


@pytest.mark.parametrize("fixture", EVERY)
def test_an_upgrade_keeps_each_manifest_and_every_fold_the_release_assigned(
    fixture: ReleasedWorkspace, upgraded: Open, tmp_path: Path
) -> None:
    recorded = fixture.expected["releases"]
    workspace = upgraded(fixture)

    releases = ReleaseService(workspace)
    published = {one.tag: one for one in releases.list(_dataset(workspace))}
    assert sorted(published) == sorted(one["tag"] for one in recorded)
    for one in recorded:
        release, digest = published[one["tag"]], one["manifest_hash"]
        stored = tmp_path / "ws" / "blobs" / digest[:2] / digest[2:4] / digest
        assert release.manifest_hash == digest == sha256(stored.read_bytes())
        assert stored.read_text("utf-8") == fixture.expected["text_blobs"][digest]
        assert releases.verify(release.id).ok

        content = {a.asset_id: a.content_hash for a in releases.manifest(release.id).assets}
        assignment = releases.assignment(release.id)
        by_service = {
            content[asset_id]: fold
            for fold in ("train", "val", "test")
            for asset_id in getattr(assignment, fold)
        }
        assert by_service == one["folds"]

        by_analytics = {}
        for fold in ("train", "val", "test"):
            found = _ask(
                workspace, AnalyticsMetric.OBJECT_COUNT_HISTOGRAM, release=release.id, fold=fold
            )
            assert found.selection is not None
            _, chosen = AnalyticsService(workspace).selected_assets(found.selection.token)
            by_analytics |= {content[asset_id]: fold for asset_id in chosen}
        assert by_analytics == one["folds"]
        labels = _ask(
            workspace,
            AnalyticsMetric.SPLIT_BREAKDOWN,
            AnalyticsGroupBy.SPLIT,
            release=release.id,
        )
        assert _counts(labels) == FOLD_LABELS[one["tag"]]


# --- stored answers -----------------------------------------------------------------------------


def test_a_restored_backup_holds_no_stored_answer_and_gives_and_stores_the_same_ones(
    upgraded: Open, tmp_path: Path
) -> None:
    workspace = upgraded(SPLIT["v0.3.1"])
    dataset = _dataset(workspace)
    assert _kept(workspace, dataset)[0] == 0
    _refresh(workspace, dataset)
    assert _kept(workspace, dataset) == (_TOTAL, True)
    assert (tmp_path / "ws" / "derived" / "results.sqlite").is_file()
    answers = _answers(workspace, dataset)

    backups = WorkspaceService.backups()
    backups.backup(tmp_path / "ws", tmp_path / "taken")
    backups.restore(tmp_path / "taken", tmp_path / "restored")
    assert not (tmp_path / "taken" / "derived").exists()
    assert not (tmp_path / "restored" / "derived").exists()

    with WorkspaceService.open(tmp_path / "restored") as restored:
        assert _kept(restored, dataset)[0] == 0
        assert _answers(restored, dataset) == answers
        assert _class_counts(restored) == CLASS_COUNTS["v0.3.1"]
        assert not (tmp_path / "restored" / "derived").exists()

        _refresh(restored, dataset)
        assert _kept(restored, dataset) == (_TOTAL, True)
        assert _answers(restored, dataset) == answers
        assert _class_counts(restored) == CLASS_COUNTS["v0.3.1"]


@pytest.mark.parametrize("written", [_garbage, _other_format])
def test_an_unreadable_derived_file_beside_an_old_workspace_changes_no_answer(
    written: Callable[[Path], None], tmp_path: Path
) -> None:
    fixture = SPLIT["v0.1.0"]
    root = fixture.materialize(tmp_path / "ws")
    derived = root / "derived" / "results.sqlite"
    _put(SqliteDerivedResultStore(derived.parent), _key(), b"from before")
    written(derived)
    before = derived.read_bytes()

    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT
        (taken,) = (root / BACKUPS_DIRNAME).iterdir()
        assert not (taken / "derived").exists()
        dataset = _dataset(workspace)
        assert _kept(workspace, dataset)[0] == 0
        assert _class_counts(workspace) == CLASS_COUNTS[fixture.tag]
        assert derived.read_bytes() == before

        _refresh(workspace, dataset)
        assert _kept(workspace, dataset) == (_TOTAL, True)
        assert workspace.derived_results.get(_key()) is None
        assert _class_counts(workspace) == CLASS_COUNTS[fixture.tag]


# --- what was never recorded ----------------------------------------------------------------------


@pytest.mark.parametrize("fixture", EVERY)
def test_an_ingest_from_before_items_were_recorded_reads_as_an_older_run_not_as_zero(
    fixture: ReleasedWorkspace, upgraded: Open, tmp_path: Path
) -> None:
    workspace = upgraded(fixture)
    profiles = IngestProfileService(workspace)
    jobs = [UUID(row[0]) for row in rows(tmp_path / "ws", {"ingest_job": ["id"]})["ingest_job"]]

    read = []
    for job in jobs:
        profile = profiles.attempt(job)
        assert profile.items == IngestItemCounts(
            recorded=False,
            not_recorded_reason=NotRecordedReason.OLDER_RUN,
            total=None,
            new=None,
            reused=None,
            repeated=None,
            unique_assets=None,
            assets_deleted_since=None,
        )
        page = profiles.inputs(job)
        assert (page.recorded, page.not_recorded_reason) == (False, NotRecordedReason.OLDER_RUN)
        read.append(profile.entries.read)
    assert sorted(read) == [2, 2, 2, 2, 3, 3]


@pytest.mark.parametrize(
    ("fixture", "gaps", "labels"),
    [
        pytest.param(SPLIT["v0.0.1-beta.1"], (12, 12), (10, 1, 1), id="v0.0.1-beta.1"),
        pytest.param(SPLIT["v0.1.0"], (0, 2), (9, 1, 2), id="v0.1.0"),
        pytest.param(SPLIT["v0.3.1"], (0, 2), (9, 1, 2), id="v0.3.1"),
    ],
)
def test_a_batch_profile_says_what_an_older_version_never_recorded(
    fixture: ReleasedWorkspace,
    gaps: tuple[int, int],
    labels: tuple[int, int, int],
    upgraded: Open,
) -> None:
    workspace = upgraded(fixture)
    (project,) = ProjectService(workspace).list()
    (batch,) = [one for one in BatchService(workspace).list(project.id) if one.name == "work"]
    profiles = IngestProfileService(workspace)
    profile = profiles.batch(batch.id, model=MODEL)

    arrival = profile.arrival
    assert (arrival.new, arrival.reused, arrival.unknown) == (0, 0, 12)
    pixels = profile.pixels
    assert (pixels.status, pixels.total) == (EvidenceStatus.MISSING, 12)
    assert (pixels.measured, pixels.unmeasured) == (0, 12)
    assert profile.diversity is not None
    assert profile.diversity.status is EvidenceStatus.MISSING
    assert (profile.diversity.current, profile.diversity.missing) == (0, 12)
    found = {gap.code: gap.count for gap in profile.gaps}
    assert (found[BatchGapCode.NO_ARRIVAL_TIME], found[BatchGapCode.NO_CAPTURE_GROUP]) == gaps
    judged = profile.labels
    assert (judged.labeled, judged.reviewed_empty, judged.unreviewed) == labels

    ImageMeasurementService(workspace).measure(_dataset(workspace))
    pixels = profiles.batch(batch.id).pixels
    assert (pixels.status, pixels.measured, pixels.unmeasured) == (EvidenceStatus.PARTIAL, 11, 1)


@pytest.mark.parametrize(
    ("fixture", "negatives", "emptied"),
    [
        # Its later batch was deleted, and with it every record of who judged seeds 13 and 14.
        pytest.param(
            SPLIT["v0.0.1-beta.1"],
            {"reviewed_empty": [5], "unreviewed_empty": [14]},
            [],
            id="v0.0.1-beta.1",
        ),
        *(
            pytest.param(
                SPLIT[tag],
                {"reviewed_empty": [5, 14], "unreviewed_empty": [12]},
                [12],
                id=tag,
            )
            for tag in ("v0.1.0", "v0.3.1")
        ),
    ],
)
def test_an_unlabeled_member_is_reviewed_or_emptied_only_where_the_old_version_recorded_it(
    fixture: ReleasedWorkspace,
    negatives: dict[str, list[int]],
    emptied: list[int],
    upgraded: Open,
) -> None:
    workspace = upgraded(fixture)
    assert _class_counts(workspace) == CLASS_COUNTS[fixture.tag]
    found = _ask(workspace, AnalyticsMetric.REVIEWED_NEGATIVES)
    assert _seeds(workspace, found) == negatives

    status = _counts(_ask(workspace, AnalyticsMetric.REVIEW_STATUS_BREAKDOWN))
    assert status == {
        AssetReview.LABELED: sum(CLASS_COUNTS[fixture.tag].values()) - 3,
        AssetReview.REVIEWED_EMPTY: len(negatives["reviewed_empty"]),
        AssetReview.UNREVIEWED: len(negatives["unreviewed_empty"]),
    }

    members = {
        asset.id: asset.content_hash
        for asset in DatasetService(workspace).assets(_dataset(workspace))
    }
    with workspace.unit_of_work() as uow:
        named = {members[one.asset_id] for one in uow.emptied_without_review(members)}
    assert named == {sha256(png(seed)) for seed in emptied}
