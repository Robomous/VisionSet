"""The upgrade matrix: a workspace each published beta wrote, opened by this build.

The fixtures were written by each tag's own code (``tests/fixtures/workspaces/README.md``);
this module only reads them. beta.1 and beta.2 stamp 12 of the numbering 0.0.1b3 replaced
and are converted on the way; ``tests/kernel/test_pre_baseline_conversion.py`` holds the
converter's own tests.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from tests.cli._flow import RENDERING, run, runner
from tests.fixtures import workspace_state as state
from tests.fixtures.released_workspaces import (
    DRIFTED_INDEX,
    ReleasedWorkspace,
    drift,
    png,
    released_workspaces,
    sha256,
    split_workspaces,
)
from tests.kernel.test_workspace_activation import FAULTS, _failing_statement

from visionset.cli.main import app
from visionset.kernel import (
    BackupDestinationRefused,
    BackupVerificationFailed,
    RestoreDestinationRefused,
    VisionSetError,
    WorkspaceBusy,
    WorkspaceCorrupt,
    WorkspaceDiskFull,
    WorkspaceFormatTooNew,
    WorkspaceNotWritable,
    WorkspaceRecoveryNotNeeded,
    WorkspaceSchemaMismatch,
)
from visionset.kernel.adapters import (
    SqliteDatabaseArchive,
    SqliteMetadataStore,
    sqlite_database_archive,
    sqlite_metadata_store,
    workspace_bridge,
)
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.domain import BboxGeometry, WorkspaceOutcome
from visionset.kernel.services import (
    BACKUPS_DIRNAME,
    WORKSPACE_ENV_VAR,
    BackupService,
    DatasetService,
    IngestService,
    ProjectService,
    ReleaseService,
    SourceService,
    WorkspaceService,
)

RELEASED_TAGS = (
    "v0.0.1-beta.1",
    "v0.0.1-beta.2",
    "v0.0.1-beta.3",
    "v0.0.1-beta.4",
    "v0.0.1-beta.5",
    "v0.0.1-beta.6",
    "v0.1.0",
    "v0.2.0",
    "v0.3.0",
    "v0.3.1",
    "v0.4.0",
    "v0.4.1",
)

HEAD, HEAD_FORMAT = FORMATS[-1]

RELEASE_TAG = re.compile(r"v\d+\.\d+\.\d+(-beta\.\d+)?")

FIXTURES = {fixture.tag: fixture for fixture in released_workspaces()}
EVERY = [pytest.param(FIXTURES[tag], id=tag) for tag in RELEASED_TAGS]
BEHIND = [param for param in EVERY if param.values[0].format_version < HEAD_FORMAT]


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


def _stamp(root: Path) -> int | None:
    return SqliteDatabaseArchive().format_version(root / "visionset.db")


def _dump(root: Path) -> list[str]:
    connection = sqlite3.connect(root / "visionset.db")
    try:
        return list(connection.iterdump())
    finally:
        connection.close()


def _blob_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((root / "blobs").rglob("*"))
        if path.is_file()
    }


def _backups(root: Path) -> list[Path]:
    backups = root / BACKUPS_DIRNAME
    return sorted(backups.iterdir()) if backups.is_dir() else []


def _read_back(root: Path) -> dict[str, object]:
    """What the services say the workspace holds, in the expectations file's terms."""
    with WorkspaceService.open(root) as workspace:
        (project,) = ProjectService(workspace).list()
        dataset = ProjectService(workspace).get_dataset(project.id)
        datasets = DatasetService(workspace)
        assets = datasets.assets(dataset.id)
        with workspace.unit_of_work() as uow:
            stored = uow.assets.list(project.id)
        annotations = []
        for asset in assets:
            for annotation in datasets.annotations_for(dataset.id, asset.id):
                geometry = annotation.geometry
                assert isinstance(geometry, BboxGeometry)
                annotations.append(
                    {
                        "content_hash": asset.content_hash,
                        "label_class": annotation.label_class,
                        "bbox": [geometry.x, geometry.y, geometry.width, geometry.height],
                        "occluded": annotation.attributes["occluded"],
                    }
                )
        releases = ReleaseService(workspace)
        published = releases.list(dataset.id)
        for release in published:
            assert releases.verify(release.id).ok
        return {
            "project": project.name,
            "assets": sorted(asset.content_hash for asset in stored),
            "dataset_assets": sorted(asset.content_hash for asset in assets),
            "annotations": sorted(annotations, key=lambda a: (a["content_hash"], a["bbox"])),
            "releases": [
                {"tag": release.tag, "manifest_hash": release.manifest_hash}
                for release in published
            ],
        }


def _expected(fixture: ReleasedWorkspace) -> dict[str, Any]:
    return {
        key: fixture.expected[key] for key in ("project", "assets", "dataset_assets", "annotations")
    } | {
        "releases": [
            {"tag": release["tag"], "manifest_hash": release["manifest_hash"]}
            for release in fixture.expected["releases"]
        ]
    }


Materialize = Callable[..., Path]


@pytest.fixture
def materialize(tmp_path: Path) -> Materialize:
    def build(fixture: ReleasedWorkspace, name: str = "ws", *, wal: bool = False) -> Path:
        return fixture.materialize(tmp_path / name, wal=wal)

    return build


# --- the fixtures themselves ------------------------------------------------------


def test_every_published_beta_has_a_fixture() -> None:
    assert sorted(FIXTURES) == sorted(RELEASED_TAGS)


def _published_tags() -> list[str]:
    try:
        listed = subprocess.run(
            ["git", "tag", "--list", "v*"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return sorted(tag for tag in listed.split() if RELEASE_TAG.fullmatch(tag))


def test_every_published_tag_has_a_fixture() -> None:
    tags = _published_tags()
    if not tags:
        pytest.skip("no release tags in this checkout (a clone without tags)")
    assert not [tag for tag in tags if tag not in FIXTURES], (
        "a release was published without a workspace fixture. Build one from that tag as "
        "tests/fixtures/workspaces/README.md describes and add it to RELEASED_TAGS"
    )


@pytest.mark.parametrize("fixture", EVERY)
def test_the_png_writer_still_draws_the_bytes_the_beta_stored(fixture: ReleasedWorkspace) -> None:
    drawn = sorted(sha256(png(seed)) for seed in fixture.expected["image_seeds"])
    assert drawn == fixture.expected["assets"], (
        "tests/fixtures/released_workspaces.py:png no longer produces the bytes the betas "
        "ingested, so the fixtures' blobs cannot be redrawn. Restore the writer; never "
        "regenerate the fixtures to match it"
    )
    for digest, text in fixture.expected["text_blobs"].items():
        assert sha256(text.encode("utf-8")) == digest


@pytest.mark.parametrize("fixture", EVERY)
def test_a_fixture_is_stamped_as_its_beta_wrote_it(
    fixture: ReleasedWorkspace, materialize: Materialize
) -> None:
    root = materialize(fixture)
    assert _stamp(root) == fixture.format_version
    assert WorkspaceService.backups().verify(root).ok


# --- a beta this build upgrades ------------------------------------------------------


@pytest.mark.parametrize("fixture", EVERY)
def test_a_beta_workspace_opens_current_with_its_data_intact(
    fixture: ReleasedWorkspace, materialize: Materialize
) -> None:
    root = materialize(fixture)
    blobs = _blob_hashes(root)

    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    assert _stamp(root) == HEAD_FORMAT
    assert _read_back(root) == _expected(fixture)
    assert _blob_hashes(root) == blobs
    assert all(path.endswith(digest) for path, digest in blobs.items())
    report = WorkspaceService.backups().verify(root)
    assert report.ok, report


@pytest.mark.parametrize(
    "fixture", [pytest.param(FIXTURES[tag], id=tag) for tag in ("v0.0.1-beta.1", "v0.0.1-beta.3")]
)
def test_a_beta_left_in_wal_mode_upgrades_and_its_backup_holds_the_log(
    fixture: ReleasedWorkspace, materialize: Materialize, tmp_path: Path
) -> None:
    original = materialize(fixture, "original")
    root = materialize(fixture, wal=True)
    assert (root / "visionset.db-wal").stat().st_size > 0

    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    assert _read_back(root) == _expected(fixture)
    (taken,) = _backups(root)
    assert WorkspaceService.backups().verify(taken).ok
    WorkspaceService.backups().restore(taken, tmp_path / "restored")
    assert _dump(tmp_path / "restored") == _dump(original)


@pytest.mark.parametrize("fixture", EVERY)
def test_a_pre_migration_backup_is_taken_exactly_when_the_beta_is_behind(
    fixture: ReleasedWorkspace, materialize: Materialize
) -> None:
    root = materialize(fixture)
    WorkspaceService.open(root).close()

    if fixture.format_version == HEAD_FORMAT:
        assert not (root / BACKUPS_DIRNAME).exists()
        return
    (taken,) = _backups(root)
    assert taken.name.startswith(f"pre-migration-v{fixture.format_version}-to-v{HEAD_FORMAT}-")
    report = WorkspaceService.backups().verify(taken)
    assert report.ok, report
    assert report.format_version == fixture.format_version


@pytest.mark.parametrize("fixture", BEHIND)
def test_the_pre_migration_backup_restores_the_beta_workspace(
    fixture: ReleasedWorkspace, materialize: Materialize, tmp_path: Path
) -> None:
    original = materialize(fixture, "original")
    root = materialize(fixture)
    WorkspaceService.open(root).close()
    (taken,) = _backups(root)

    restored = tmp_path / "restored"
    summary = WorkspaceService.backups().restore(taken, restored)
    assert summary.format_version == fixture.format_version
    assert summary.migrates_on_open is True
    assert _stamp(restored) == fixture.format_version
    assert _dump(restored) == _dump(original)
    assert _blob_hashes(restored) == _blob_hashes(original)

    assert _read_back(restored) == _expected(fixture)
    assert _stamp(restored) == HEAD_FORMAT
    assert len(_backups(restored)) == 1


@pytest.mark.parametrize("fixture", EVERY)
def test_an_upgraded_beta_takes_new_writes_and_reopens_without_another_backup(
    fixture: ReleasedWorkspace, materialize: Materialize, tmp_path: Path
) -> None:
    root = materialize(fixture)
    WorkspaceService.open(root).close()
    backups = _backups(root)
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    (incoming / "after-upgrade.png").write_bytes(png(99))

    with WorkspaceService.open(root) as workspace:
        (project,) = ProjectService(workspace).list()
        ingest = IngestService(workspace)
        source = SourceService(workspace).register_images(project.id, incoming)
        result = ingest.ingest(source.id, batch_name="after-upgrade")
        assert [asset.content_hash for asset in result.assets] == [sha256(png(99))]
        filled = ingest.backfill_thumbnails(project.id)
        assert len(filled.filled) == len(fixture.expected["assets"])
        assert not filled.missing and not filled.unreadable

    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    assert _backups(root) == backups
    assert WorkspaceService.backups().verify(root).ok


@pytest.mark.parametrize("fixture", BEHIND)
def test_a_failed_pre_migration_backup_leaves_the_beta_unmigrated(
    fixture: ReleasedWorkspace, materialize: Materialize
) -> None:
    root = materialize(fixture)
    before = _dump(root)
    (root / BACKUPS_DIRNAME).write_text("occupied")

    with pytest.raises(BackupDestinationRefused) as refused:
        WorkspaceService.open(root)
    assert "that backup failed, so the workspace was left unchanged" in str(refused.value)
    assert "a file is where a directory" in str(refused.value)
    assert _stamp(root) == fixture.format_version
    assert _dump(root) == before


# --- a workspace from a later build ---------------------------------------------------


@pytest.mark.parametrize("fixture", EVERY)
def test_a_workspace_stamped_ahead_is_refused_unchanged_and_unbacked_up(
    fixture: ReleasedWorkspace, materialize: Materialize
) -> None:
    root = materialize(fixture)
    connection = sqlite3.connect(root / "visionset.db")
    with connection:
        connection.execute(f"UPDATE {META_TABLE} SET format_version = ?", (HEAD_FORMAT + 1,))
    connection.close()
    before = {path: path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}

    with pytest.raises(WorkspaceFormatTooNew, match="written either by a later VisionSet"):
        WorkspaceService.open(root)
    after = {path: path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}
    assert after == before
    assert not (root / BACKUPS_DIRNAME).exists()


# --- a workspace this build cannot upgrade ------------------------------------------------


def _drop(root: Path, statement: str) -> None:
    connection = sqlite3.connect(root / "visionset.db")
    with connection:
        connection.execute(statement)
    connection.close()


@pytest.mark.parametrize(
    ("tag", "statement", "named"),
    [
        pytest.param("v0.0.1-beta.1", "DROP TABLE token", "missing table token", id="pre-baseline"),
        pytest.param(
            "v0.0.1-beta.3", "DROP TABLE ingest_job", "no such table: ingest_job", id="baseline"
        ),
    ],
)
def test_a_workspace_that_cannot_be_upgraded_is_refused_before_any_backup(
    materialize: Materialize, tag: str, statement: str, named: str
) -> None:
    fixture = FIXTURES[tag]
    root = materialize(fixture)
    _drop(root, statement)
    before = _dump(root)

    for _ in range(2):
        with pytest.raises(WorkspaceSchemaMismatch, match=named) as refused:
            WorkspaceService.open(root)
        assert "Nothing was" in str(refused.value)
    assert not (root / BACKUPS_DIRNAME).exists()
    assert _stamp(root) == fixture.format_version
    assert _dump(root) == before


# --- through the CLI --------------------------------------------------------------------


def test_the_cli_upgrades_a_beta_and_verifies_its_pre_migration_backup(
    materialize: Materialize,
) -> None:
    fixture = FIXTURES["v0.0.1-beta.4"]
    root = materialize(fixture)

    listed = run(root, "project", "list")
    assert listed.exit_code == 0, listed.output
    assert fixture.expected["project"] in listed.stdout
    (taken,) = _backups(root)

    verified = runner.invoke(app, ["workspace", "verify", str(taken), "--json"], env=RENDERING)
    assert verified.exit_code == 0, verified.output
    document = json.loads(verified.stdout)
    assert (document["ok"], document["subject"]) == (True, "backup")
    assert document["format_version"] == fixture.format_version


def test_the_cli_names_the_refusal_of_a_damaged_beta(materialize: Materialize) -> None:
    root = materialize(FIXTURES["v0.0.1-beta.1"])
    _drop(root, "DROP TABLE token")
    result = run(root, "project", "list", "--json")
    assert result.exit_code == 1
    error = json.loads(result.stdout)["error"]
    assert error["code"] == "WORKSPACE_SCHEMA_MISMATCH"
    assert "0.0.1b1 and 0.0.1b2" in error["message"]
    assert not (root / BACKUPS_DIRNAME).exists()


# --- the cutover matrix: a populated workspace through the upgrade, a restore and a failure ----

BEFORE_ALEMBIC = [pytest.param(FIXTURES[tag], id=tag) for tag in ("v0.1.0", "v0.2.0")]
#: Behind by the revisions that analytics reads: 46 to 50.
MANAGED = pytest.param({one.tag: one for one in split_workspaces()}["v0.3.1"], id="v0.3.1")
CUTOVER = [*BEFORE_ALEMBIC, MANAGED]
#: The Alembic revision each release stamped; one not named here stamped none.
RELEASED_REVISIONS = {
    "v0.3.0": "b7d20c4e81fa",
    "v0.3.1": "b7d20c4e81fa",
    "v0.4.0": "c9d2e61b7f35",
    "v0.4.1": "c9d2e61b7f35",
}
HEAD_MARKERS = ([(HEAD,)], [(1, HEAD_FORMAT)])
#: Each fails just before its statement, once every earlier revision has written.
REVISION_FAULTS = {
    "the evidence marks": "CREATE TABLE dataset_evidence_mark",
    "the ingest inputs": "CREATE TABLE ingest_input",
    "the deleted batches' record": "CREATE TABLE worked_in_deleted_batch",
    "the last revision write": f"UPDATE alembic_version SET version_num='{HEAD}'",
}
MANAGED_FAULTS = [
    *REVISION_FAULTS,
    "the format_version write",
    "the schema check in the transaction",
    "the backup",
]
INTERRUPTED = [
    *(
        pytest.param(*fixture.values, fault, id=f"{fixture.id}-{fault}")
        for fixture in BEFORE_ALEMBIC
        for fault in [*sorted(FAULTS), "the backup"]
    ),
    *(pytest.param(*MANAGED.values, fault, id=f"v0.3.1-{fault}") for fault in MANAGED_FAULTS),
]


@contextmanager
def _injected(fault: str, monkeypatch: pytest.MonkeyPatch, db: Path) -> Iterator[type[Exception]]:
    if fault in REVISION_FAULTS:
        with _failing_statement(monkeypatch, REVISION_FAULTS[fault]) as raised:
            yield raised
        return
    if fault != "the backup":
        with FAULTS[fault](monkeypatch, db) as raised:
            yield raised
        return

    def full(*_: object, **__: object) -> None:
        raise WorkspaceDiskFull("injected: the backup's disk is full")

    monkeypatch.setattr(SqliteDatabaseArchive, "snapshot", full)
    yield WorkspaceDiskFull


def _reference_constraints(tmp_path: Path) -> dict[str, object]:
    root = tmp_path / "reference"
    WorkspaceService.init(root).close()
    return state.constraints(root)


def _released_markers(fixture: ReleasedWorkspace) -> state.Markers:
    revision = RELEASED_REVISIONS.get(fixture.tag)
    return None if revision is None else [(revision,)], [(1, fixture.format_version)]


def _rows(root: Path, within: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """Every row but the two markers', which ``state.markers`` reads."""
    return {
        table: rows
        for table, rows in state.rows(root, within).items()
        if table != "alembic_version"
    }


def _assert_untouched(root: Path, fixture: ReleasedWorkspace, before: dict[str, Any]) -> None:
    assert state.markers(root) == _released_markers(fixture)
    assert state.dump(root) == before["dump"]
    assert state.blob_hashes(root) == before["blobs"]
    assert state.constraints(root) == before["constraints"]


def _snapshot(root: Path) -> dict[str, Any]:
    return {
        "constraints": state.constraints(root),
        "dump": state.dump(root),
        "blobs": state.blob_hashes(root),
        "rows": _rows(root),
        "columns": state.columns(root),
    }


def _assert_upgraded_intact(
    root: Path, fixture: ReleasedWorkspace, before: dict[str, Any], reference: object
) -> None:
    assert state.markers(root) == HEAD_MARKERS
    assert state.blob_hashes(root) == before["blobs"]
    assert state.integrity(root) == ([], [("ok",)])
    assert state.constraints(root) == reference
    assert _read_back(root) == _expected(fixture)


@pytest.mark.parametrize("fixture", CUTOVER)
def test_a_released_workspace_upgrades_with_content_blobs_constraints_and_markers(
    fixture: ReleasedWorkspace, materialize: Materialize, tmp_path: Path
) -> None:
    root = materialize(fixture)
    before = _snapshot(root)
    assert state.markers(root) == _released_markers(fixture)

    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT

    _assert_upgraded_intact(root, fixture, before, _reference_constraints(tmp_path))
    assert _rows(root, before["columns"]) == before["rows"], (
        "the upgrade altered a row it was not meant to touch"
    )
    owned = _rows(root, {"dataset": ["id"], "dataset_evidence_mark": ["dataset_id"]})
    assert owned["dataset_evidence_mark"] == owned["dataset"] != []


@pytest.mark.parametrize("fixture", CUTOVER)
def test_the_published_release_still_verifies_after_the_upgrade(
    fixture: ReleasedWorkspace, materialize: Materialize
) -> None:
    root = materialize(fixture)
    assert state.markers(root) == _released_markers(fixture)
    WorkspaceService.open(root).close()
    assert state.markers(root) == HEAD_MARKERS

    with WorkspaceService.open(root) as workspace:
        (project,) = ProjectService(workspace).list()
        dataset = ProjectService(workspace).get_dataset(project.id)
        releases = ReleaseService(workspace)
        published = releases.list(dataset.id)
        assert [(r.tag, r.manifest_hash) for r in published] == [
            (r["tag"], r["manifest_hash"]) for r in fixture.expected["releases"]
        ]
        for release in published:
            assert releases.verify(release.id).ok
            assert release.manifest_hash in state.blob_hashes(root).values()


def test_a_fresh_workspace_is_created_at_the_head_and_repeats_nothing(tmp_path: Path) -> None:
    root = tmp_path / "fresh"
    with WorkspaceService.init(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    assert state.markers(root) == HEAD_MARKERS
    assert state.integrity(root) == ([], [("ok",)])
    created = state.dump(root)

    for _ in range(2):
        with WorkspaceService.open(root) as workspace:
            assert workspace.format_version == HEAD_FORMAT
    assert state.dump(root) == created
    assert _backups(root) == []


@pytest.mark.parametrize("fixture", CUTOVER)
def test_a_second_open_does_no_work(
    fixture: ReleasedWorkspace, materialize: Materialize, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = materialize(fixture)
    assert state.markers(root) == _released_markers(fixture)
    WorkspaceService.open(root).close()
    assert state.markers(root) == HEAD_MARKERS
    upgraded = state.dump(root)
    blobs = state.blob_hashes(root)
    backups = _backups(root)
    assert len(backups) == 1

    written: list[str] = []
    real = SqliteMetadataStore.__init__

    def record(_conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
        words = statement.split()
        if words and words[0].upper() not in {"SELECT", "PRAGMA", "BEGIN", "COMMIT", "ROLLBACK"}:
            written.append(" ".join(words))

    def init(self: SqliteMetadataStore, *args: Any, **kwargs: Any) -> None:
        real(self, *args, **kwargs)
        event.listen(self.engine, "before_cursor_execute", record)

    monkeypatch.setattr(SqliteMetadataStore, "__init__", init)
    for _ in range(3):
        with WorkspaceService.open(root) as workspace:
            assert workspace.format_version == HEAD_FORMAT
    monkeypatch.undo()

    assert written == [], "an open at the head wrote"
    assert state.dump(root) == upgraded
    assert state.markers(root) == HEAD_MARKERS
    assert state.blob_hashes(root) == blobs
    assert _backups(root) == backups


@pytest.mark.parametrize("fixture", CUTOVER)
def test_a_write_after_the_upgrade_survives_a_reopen_beside_the_released_content(
    fixture: ReleasedWorkspace, materialize: Materialize, tmp_path: Path
) -> None:
    root = materialize(fixture)
    before = _snapshot(root)
    assert state.markers(root) == _released_markers(fixture)
    WorkspaceService.open(root).close()
    assert state.markers(root) == HEAD_MARKERS
    backups = _backups(root)
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    (incoming / "after-upgrade.png").write_bytes(png(99))

    with WorkspaceService.open(root) as workspace:
        (project,) = ProjectService(workspace).list()
        source = SourceService(workspace).register_images(project.id, incoming)
        IngestService(workspace).ingest(source.id, batch_name="after-upgrade")

    read = _read_back(root)
    expected = _expected(fixture)
    assert read["annotations"] == expected["annotations"]
    assert read["releases"] == expected["releases"]
    assert read["assets"] == sorted([*expected["assets"], sha256(png(99))])
    assert state.markers(root) == HEAD_MARKERS
    assert state.integrity(root) == ([], [("ok",)])
    assert state.constraints(root) == _reference_constraints(tmp_path)
    after = state.blob_hashes(root)
    assert {path: after[path] for path in before["blobs"]} == before["blobs"]
    assert _backups(root) == backups


@pytest.mark.parametrize("fixture", CUTOVER)
def test_the_pre_upgrade_backup_restores_the_released_workspace_and_upgrades_again(
    fixture: ReleasedWorkspace, materialize: Materialize, tmp_path: Path
) -> None:
    root = materialize(fixture)
    before = _snapshot(root)
    WorkspaceService.open(root).close()
    (taken,) = _backups(root)
    assert WorkspaceService.backups().verify(taken).ok

    restored = tmp_path / "restored"
    summary = WorkspaceService.backups().restore(taken, restored)

    assert summary.format_version == fixture.format_version
    assert summary.migrates_on_open is True
    _assert_untouched(restored, fixture, before)
    assert _rows(restored) == before["rows"]

    with WorkspaceService.open(restored) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    _assert_upgraded_intact(restored, fixture, before, _reference_constraints(tmp_path))
    assert _rows(restored, before["columns"]) == before["rows"]


@pytest.mark.parametrize(("fixture", "fault"), INTERRUPTED)
def test_an_interrupted_upgrade_leaves_the_released_workspace_whole_and_a_retry_completes(
    fixture: ReleasedWorkspace,
    fault: str,
    materialize: Materialize,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = materialize(fixture)
    before = _snapshot(root)
    reference = _reference_constraints(tmp_path)

    with (
        _injected(fault, monkeypatch, root / "visionset.db") as raised,
        pytest.raises(raised, match="injected"),
    ):
        WorkspaceService.open(root)
    monkeypatch.undo()

    _assert_untouched(root, fixture, before)
    assert _rows(root) == before["rows"]

    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    _assert_upgraded_intact(root, fixture, before, reference)
    assert _rows(root, before["columns"]) == before["rows"]
    settled = state.dump(root)
    taken = len(_backups(root))
    WorkspaceService.open(root).close()
    assert state.dump(root) == settled
    assert len(_backups(root)) == taken


# --- checking a workspace, and recovering one whose schema drifted --------------------------


def _script(root: Path, script: str) -> Path:
    connection = sqlite3.connect(root / "visionset.db")
    try:
        connection.executescript(script)
    finally:
        connection.close()
    return root


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _rewritten(table: str, old: str, new: str) -> str:
    return (
        "PRAGMA writable_schema = ON;"
        f"UPDATE sqlite_master SET sql = replace(sql, '{old}', '{new}') WHERE name = '{table}';"
    )


_DUPLICATE_SOURCE = (
    f"DROP INDEX {DRIFTED_INDEX};"
    "CREATE TEMP TABLE twin AS SELECT * FROM source LIMIT 1;"
    "UPDATE twin SET id = lower(hex(randomblob(16)));"
    "INSERT INTO source SELECT * FROM twin;"
)


def test_a_check_says_what_opening_would_do_and_writes_nothing(
    materialize: Materialize, tmp_path: Path
) -> None:
    fixture = FIXTURES["v0.2.0"]
    current = materialize(fixture, "current")
    WorkspaceService.open(current).close()
    expected = {
        current: (WorkspaceOutcome.CURRENT, HEAD_FORMAT),
        materialize(fixture, "behind"): (WorkspaceOutcome.UPGRADABLE, 37),
        drift(materialize(fixture, "drifted")): (WorkspaceOutcome.RECOVERABLE, 37),
    }
    for root, (outcome, stamp) in expected.items():
        before = _files(root)
        report = WorkspaceService.backups().check(root)
        assert (report.outcome, report.format_version) == (outcome, stamp)
        assert report.latest_format_version == HEAD_FORMAT
        assert report.opens is (outcome is not WorkspaceOutcome.RECOVERABLE)
        assert (report.refusal is None) is report.opens
        assert _files(root) == before

    assert report.differences[:2] == (
        "table 'source' has column 'image_scales', which it does not declare",
        f"index '{DRIFTED_INDEX}' of table 'source' differs",
    )
    assert report.repairs == (
        "drop column 'image_scales' of table 'source', NULL in every row",
        f"rebuild index '{DRIFTED_INDEX}' of table 'source'",
    )
    assert report.blockers == ()


_REFUSED_FILES: dict[str, tuple[str, type[VisionSetError], str]] = {
    "future": (
        f"UPDATE {META_TABLE} SET format_version = {HEAD_FORMAT + 1};",
        WorkspaceFormatTooNew,
        "newer than this VisionSet understands",
    ),
    "a managed stamp with no revision": (
        f"UPDATE {META_TABLE} SET format_version = 41;",
        WorkspaceSchemaMismatch,
        "records no revision",
    ),
    "a stamp that is not a number": (
        f"UPDATE {META_TABLE} SET format_version = 'x';",
        WorkspaceCorrupt,
        "cannot be told",
    ),
}


@pytest.mark.parametrize(
    ("script", "error", "said"), _REFUSED_FILES.values(), ids=_REFUSED_FILES.keys()
)
def test_a_file_its_markers_refuse_keeps_that_refusal_in_check_and_recover(
    materialize: Materialize, tmp_path: Path, script: str, error: type[VisionSetError], said: str
) -> None:
    root = _script(drift(materialize(FIXTURES["v0.2.0"])), script)
    before = _files(root)
    report = WorkspaceService.backups().check(root)
    assert (report.outcome, report.repairs) == (WorkspaceOutcome.REFUSED, ())
    assert said in str(report.refusal)
    with pytest.raises(error, match=said) as refused:
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert str(refused.value) == report.refusal
    assert _files(root) == before
    assert [path.name for path in tmp_path.iterdir()] == ["ws"]


def test_a_file_that_is_no_database_is_refused_by_check(materialize: Materialize) -> None:
    root = materialize(FIXTURES["v0.2.0"])
    (root / "visionset.db").write_bytes(b"not a database" * 1000)
    report = WorkspaceService.backups().check(root)
    assert (report.outcome, report.format_version) == (WorkspaceOutcome.REFUSED, None)
    assert "not a database" in str(report.refusal)


def test_a_check_of_a_file_at_the_head_lists_every_gap(
    materialize: Materialize, tmp_path: Path
) -> None:
    root = materialize(FIXTURES["v0.2.0"])
    WorkspaceService.open(root).close()
    _script(root, "ALTER TABLE project DROP COLUMN description; DROP TABLE token;")
    report = WorkspaceService.backups().check(root)
    assert report.outcome is WorkspaceOutcome.REFUSED
    assert report.differences == (
        "table 'project' is missing column 'description'",
        "table 'token' is missing",
    )
    with pytest.raises(WorkspaceSchemaMismatch, match="description"):
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def _a_file(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
    path.write_text("a file")


_TIMED = _rewritten("frame_occurrence", "timestamp FLOAT", "timestamp FLOAT NOT NULL")

_UNOPENABLE: dict[str, tuple[str, Callable[[Path], object], str]] = {
    "a link under blobs": (
        "v0.2.0",
        lambda root: (root / "blobs" / "elsewhere").symlink_to(root),
        "symbolic link",
    ),
    "blobs is a file": ("v0.2.0", lambda root: _a_file(root / "blobs"), "is not a directory"),
    "backups is a file": ("v0.2.0", lambda root: _a_file(root / "backups"), "is not a directory"),
    "a malformed workspace id": (
        "v0.2.0",
        lambda root: _script(root, "UPDATE workspace SET id = 'x';"),
        "badly formed hexadecimal UUID",
    ),
    "malformed JSON a legacy step reads": (
        "v0.0.1-beta.3",
        lambda root: _script(root, "UPDATE ingest_job SET failures = 'x';"),
        "JSONDecodeError",
    ),
    "a virtual table without its module": (
        "v0.2.0",
        lambda root: _script(
            root,
            "PRAGMA writable_schema = ON; INSERT INTO sqlite_master VALUES "
            "('table', 'vt', 'vt', 0, 'CREATE VIRTUAL TABLE vt USING absent()');",
        ),
        "no such module",
    ),
}


@pytest.mark.parametrize(("tag", "harm", "said"), _UNOPENABLE.values(), ids=_UNOPENABLE.keys())
def test_a_check_refuses_whatever_an_open_would_fail_on(
    materialize: Materialize, tag: str, harm: Callable[[Path], object], said: str
) -> None:
    root = materialize(FIXTURES[tag])
    harm(root)
    report = WorkspaceService.backups().check(root)
    assert report.outcome is WorkspaceOutcome.REFUSED
    assert said in str(report.refusal)
    with pytest.raises(Exception):  # noqa: B017 - some of these escape an open untranslated
        WorkspaceService.open(root)


def _swap_for_a_link(path: Path, to: Path) -> None:
    if path.exists():
        path.rename(path.with_name(f"{path.name}-moved"))
    path.symlink_to(to)


def _first_blob(root: Path) -> Path:
    return root / sorted(_blob_hashes(root))[0]


def _published_export(root: Path) -> Path:
    (root / "exports" / "coco").mkdir(parents=True)
    (root / "exports" / "coco" / "a.json").write_text("{}")
    return root / "exports" / "coco"


_AS_A_USER = pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root reads whatever the mode says"
)

_UNWHOLE = [
    pytest.param(harm, said, id=name, marks=marks)
    for name, marks, harm, said in (
        (
            "an unreadable blob directory",
            _AS_A_USER,
            lambda root: _first_blob(root).parent.chmod(0),
            "cannot be read (Permission denied)",
        ),
        (
            "an unreadable blob",
            _AS_A_USER,
            lambda root: _first_blob(root).chmod(0),
            "cannot be read (Permission denied)",
        ),
        (
            "an unreadable export directory",
            _AS_A_USER,
            lambda root: _published_export(root).chmod(0),
            "cannot be read (Permission denied)",
        ),
        (
            "blobs is a dangling link",
            (),
            lambda root: _swap_for_a_link(root / "blobs", root / "unmounted"),
            "is a symbolic link or not a directory",
        ),
        (
            "exports is a link",
            (),
            lambda root: _swap_for_a_link(root / "exports", root / "blobs"),
            "is a symbolic link or not a directory",
        ),
        (
            "blobs is a file",
            (),
            lambda root: _a_file(root / "blobs"),
            "is a symbolic link or not a directory",
        ),
        (
            "a link under blobs",
            (),
            lambda root: (root / "blobs" / "elsewhere").symlink_to(root),
            "holds a symbolic link",
        ),
        (
            "a missing blob",
            (),
            lambda root: _first_blob(root).unlink(),
            "1 blob(s) the database names are missing",
        ),
    )
]


@pytest.fixture
def readable_again(tmp_path: Path) -> Iterator[None]:
    yield
    for directory, dirnames, filenames in os.walk(tmp_path):
        for name in [*dirnames, *filenames]:
            path = Path(directory) / name
            if not path.is_symlink():
                path.chmod(0o755)


@pytest.mark.usefixtures("readable_again")
@pytest.mark.parametrize(("harm", "said"), _UNWHOLE)
def test_a_workspace_whose_files_cannot_all_be_copied_is_not_recovered(
    materialize: Materialize, tmp_path: Path, harm: Callable[[Path], object], said: str
) -> None:
    root = drift(materialize(FIXTURES["v0.2.0"]))
    harm(root)
    report = WorkspaceService.backups().check(root)
    assert (report.outcome, report.repairs) == (WorkspaceOutcome.REFUSED, ())
    assert "image_scales" in str(report.refusal)
    assert [said in blocker for blocker in report.blockers] == [True]
    with pytest.raises(WorkspaceCorrupt) as refused:
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert (str(refused.value),) == report.blockers
    assert [path.name for path in tmp_path.iterdir()] == ["ws"]


def test_a_drifted_workspace_that_would_not_open_once_repaired_is_not_recovered(
    materialize: Materialize, tmp_path: Path
) -> None:
    root = _script(drift(materialize(FIXTURES["v0.2.0"])), "UPDATE workspace SET id = 'x';")
    assert WorkspaceService.backups().check(root).outcome is WorkspaceOutcome.REFUSED
    with pytest.raises(WorkspaceSchemaMismatch, match="badly formed hexadecimal UUID"):
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_a_blob_that_vanishes_during_a_recovery_refuses_it(
    materialize: Materialize, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = drift(materialize(FIXTURES["v0.2.0"]))
    fill = BackupService._fill_files

    def without_one(self: BackupService, *args: Any, **kwargs: Any) -> Any:
        _first_blob(root).unlink()
        return fill(self, *args, **kwargs)

    monkeypatch.setattr(BackupService, "_fill_files", without_one)
    with pytest.raises(WorkspaceCorrupt, match="workspace verify"):
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert [path.name for path in tmp_path.iterdir()] == ["ws"]


@_AS_A_USER
@pytest.mark.usefixtures("readable_again")
def test_a_backup_refuses_an_unreadable_directory_but_keeps_what_a_missing_blob_leaves(
    materialize: Materialize, tmp_path: Path
) -> None:
    root = materialize(FIXTURES["v0.2.0"])
    _first_blob(root).unlink()
    backups = WorkspaceService.backups()
    backups.backup(root, tmp_path / "partial")
    assert len(backups.verify(tmp_path / "partial").missing) == 1
    _first_blob(root).parent.chmod(0)
    with pytest.raises(WorkspaceCorrupt, match="cannot be read"):
        backups.backup(root, tmp_path / "out")
    assert not (tmp_path / "out").exists()


@_AS_A_USER
@pytest.mark.usefixtures("readable_again")
def test_only_an_unreadable_directory_that_could_hold_content_stops_an_open(
    materialize: Materialize,
) -> None:
    root = materialize(FIXTURES["v0.2.0"])
    (root / "blobs" / "lost+found").mkdir(mode=0)
    export = _published_export(root)
    export.chmod(0)
    assert "exports/coco cannot be read" in str(WorkspaceService.backups().check(root).refusal)
    with pytest.raises(WorkspaceCorrupt, match="exports/coco cannot be read"):
        WorkspaceService.open(root)
    export.chmod(0o755)
    assert WorkspaceService.backups().check(root).outcome is WorkspaceOutcome.UPGRADABLE
    WorkspaceService.open(root).close()


@pytest.mark.parametrize(("value", "shown"), [("x'00ff'", r"b'\x00\xff'"), ("''", "''")])
def test_a_blob_name_that_is_no_digest_is_shown_as_it_is_stored(
    materialize: Materialize, value: str, shown: str
) -> None:
    root = drift(materialize(FIXTURES["v0.2.0"]))
    _first_blob(root).unlink()
    _script(root, f"UPDATE asset SET thumbnail_hash = {value} WHERE rowid = 1;")
    (blocker,) = WorkspaceService.backups().check(root).blockers
    assert blocker.startswith("2 blob(s)")
    assert shown in blocker


class _Damaged(SqliteDatabaseArchive):
    def integrity(self, db_path: Path, *, quick: bool = False) -> str:
        return "row 1 missing from index"


class _Full(SqliteDatabaseArchive):
    def recover(self, db_path: Path, *, named: Path) -> Any:
        raise WorkspaceDiskFull("the workspace")


class _Refused(SqliteDatabaseArchive):
    def recover(self, db_path: Path, *, named: Path) -> Any:
        raise WorkspaceNotWritable("the workspace")


def test_a_damaged_snapshot_is_neither_upgraded_nor_recovered(
    materialize: Materialize, tmp_path: Path
) -> None:
    backups = BackupService(_Damaged())
    behind = materialize(FIXTURES["v0.2.0"], "behind")
    assert "quick check" in str(backups.check(behind).refusal)
    root = drift(materialize(FIXTURES["v0.2.0"]))
    assert "quick check" in "".join(backups.check(root).blockers)
    with pytest.raises(BackupVerificationFailed, match="quick check"):
        backups.recover(root, tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    ("archive", "error"), [(_Full, WorkspaceDiskFull), (_Refused, WorkspaceNotWritable)]
)
def test_a_fault_on_the_copy_names_where_the_copy_is(
    materialize: Materialize,
    tmp_path: Path,
    archive: type[SqliteDatabaseArchive],
    error: type[VisionSetError],
) -> None:
    root = drift(materialize(FIXTURES["v0.2.0"]))
    with pytest.raises(error, match="the temporary directory"):
        BackupService(archive()).check(root)
    with pytest.raises(error, match="the recovery destination"):
        BackupService(archive()).recover(root, tmp_path / "out")


def test_a_drifted_workspace_is_recovered_with_every_row_and_blob(
    materialize: Materialize, tmp_path: Path
) -> None:
    fixture = FIXTURES["v0.2.0"]
    pristine = materialize(fixture, "pristine")
    root = drift(materialize(fixture))
    odd = 'we\'ird ""x'
    _script(
        root,
        f"""
        ALTER TABLE project ADD COLUMN "{odd}" JSON;
        CREATE INDEX "an ""extra"" one" ON project ("{odd}");
        DROP INDEX ix_source_project_id;
        """,
    )
    rows, before = _snapshot(pristine), _files(root)

    summary = WorkspaceService.backups().recover(root, tmp_path / "out")

    assert _files(root) == before
    assert summary.path == str((tmp_path / "out").resolve())
    assert (summary.source_format_version, summary.format_version) == (37, HEAD_FORMAT)
    assert len(summary.repairs) == 5
    out = _files(tmp_path / "out")
    assert set(out) == {"visionset.db", *_blob_hashes(root)}
    assert (summary.files, summary.bytes) == (len(out), sum(map(len, out.values())))
    _assert_upgraded_intact(tmp_path / "out", fixture, rows, _reference_constraints(tmp_path))
    assert state.rows(tmp_path / "out", rows["columns"]) == rows["rows"]
    assert _backups(tmp_path / "out") == []


def _hot_journal(root: Path, killed: Path) -> Path:
    """A workspace whose writer died mid-commit: only its rollback journal undoes the rest."""
    _script(root, "UPDATE project SET name = 'committed';")
    connection = sqlite3.connect(root / "visionset.db", isolation_level=None)
    try:
        connection.execute("PRAGMA cache_size = 1")
        connection.execute("BEGIN")
        connection.execute("UPDATE project SET name = 'uncommitted'")
        connection.execute("CREATE TABLE filler (x)")
        connection.execute(
            "INSERT INTO filler WITH RECURSIVE n (i) AS "
            "(SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 100) "
            "SELECT randomblob(3000) FROM n"
        )
        shutil.copytree(root, killed)
    finally:
        connection.close()
    assert (killed / "visionset.db-journal").read_bytes()[:1] != b"\0"
    return killed


def _logged(root: Path, killed: Path) -> Path:
    connection = sqlite3.connect(root / "visionset.db")
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA wal_autocheckpoint = 0")
        connection.execute("UPDATE project SET name = 'committed'")
        connection.commit()
        shutil.copytree(root, killed)
    finally:
        connection.close()
    (killed / "visionset.db-shm").unlink()
    return killed


def _logged_behind_a_link(root: Path, killed: Path) -> Path:
    _logged(root, killed)
    elsewhere = killed / "elsewhere"
    elsewhere.mkdir()
    for name in ("visionset.db", "visionset.db-wal"):
        (killed / name).rename(elsewhere / name)
    (killed / "visionset.db").symlink_to(elsewhere / "visionset.db")
    return killed


def _logged_and_read_only(root: Path, killed: Path) -> Path:
    _logged(root, killed)
    for name in ("visionset.db", "visionset.db-wal", "."):
        (killed / name).chmod(0o555)
    return killed


def _closed_and_read_only(root: Path, killed: Path) -> Path:
    _script(root, "PRAGMA journal_mode = WAL; UPDATE project SET name = 'committed';")
    root.rename(killed)
    for name in ("visionset.db", "."):
        (killed / name).chmod(0o555)
    return killed


@pytest.mark.usefixtures("readable_again")
@pytest.mark.parametrize(
    "leave",
    [
        _hot_journal,
        _logged,
        _logged_behind_a_link,
        pytest.param(_logged_and_read_only, marks=_AS_A_USER),
        pytest.param(_closed_and_read_only, marks=_AS_A_USER),
    ],
)
def test_check_and_recover_read_what_was_committed_and_leave_the_source_as_it_was(
    materialize: Materialize, tmp_path: Path, leave: Callable[[Path, Path], Path]
) -> None:
    root = leave(drift(materialize(FIXTURES["v0.2.0"], "built")), tmp_path / "killed")
    before = _files(root)
    assert WorkspaceService.backups().check(root).outcome is WorkspaceOutcome.RECOVERABLE
    WorkspaceService.backups().recover(root, tmp_path / "out")
    assert {name: held for name, held in _files(root).items() if "-shm" not in name} == before
    with WorkspaceService.open(tmp_path / "out") as workspace:
        assert [one.name for one in ProjectService(workspace).list()] == ["committed"]


@pytest.mark.parametrize("dies", [False, True])
def test_a_writer_that_dies_during_the_snapshot_keeps_its_log(
    materialize: Materialize, monkeypatch: pytest.MonkeyPatch, dies: bool
) -> None:
    root = _script(drift(materialize(FIXTURES["v0.2.0"])), "PRAGMA journal_mode = WAL;")
    copy = sqlite_database_archive._copy_online
    left: dict[str, bytes] = {}

    def then_a_writer(source: sqlite3.Connection, target: Path) -> None:
        copy(source, target)
        if dies:
            writer = (
                "import os, sqlite3, sys; c = sqlite3.connect(sys.argv[1]);"
                "c.execute(\"UPDATE project SET name = 'late'\"); c.commit(); os._exit(0)"
            )
            subprocess.run([sys.executable, "-c", writer, root / "visionset.db"], check=True)
        left.update(_files(root))

    monkeypatch.setattr(sqlite_database_archive, "_copy_online", then_a_writer)
    before = _files(root)
    WorkspaceService.backups().check(root)
    after = _files(root)
    if dies:
        assert left["visionset.db-wal"]
        assert {n: b for n, b in after.items() if "-shm" not in n} == {
            n: b for n, b in left.items() if "-shm" not in n
        }
    else:
        assert after == before


def test_a_database_that_vanishes_before_its_files_are_copied_is_not_an_empty_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sqlite_database_archive, "_PAUSE", 0)
    with pytest.raises(WorkspaceBusy, match="kept changing"):
        SqliteDatabaseArchive().capture(
            tmp_path / "visionset.db", tmp_path / "copy.db", where="here", action="copying"
        )


@pytest.mark.parametrize("changes", [1, 99])
def test_a_source_that_changes_while_its_files_are_copied_is_copied_again_or_refused(
    materialize: Materialize, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changes: int
) -> None:
    root = _hot_journal(drift(materialize(FIXTURES["v0.2.0"], "built")), tmp_path / "killed")
    left = iter(range(changes))
    copy = sqlite_database_archive._copy_bytes

    def disturbed(path: Path, *args: Any, **kwargs: Any) -> str:
        digest = copy(path, *args, **kwargs)
        if path.name.endswith("-journal") and next(left, None) is not None:
            with (root / "visionset.db").open("ab") as writer:
                writer.write(b"\0" * 4096)
        return digest

    monkeypatch.setattr(sqlite_database_archive, "_copy_bytes", disturbed)
    monkeypatch.setattr(sqlite_database_archive, "_PAUSE", 0)
    if changes == 1:
        assert WorkspaceService.backups().check(root).outcome is WorkspaceOutcome.RECOVERABLE
    else:
        with pytest.raises(WorkspaceBusy, match="kept changing"):
            WorkspaceService.backups().check(root)


_BLOCKED = {
    "an undeclared column with a value": (
        "UPDATE source SET image_scales = '[1]';",
        "column 'image_scales' of table 'source' is not declared and holds a value in 1 row",
    ),
    "an oddly named column with a value": (
        """ALTER TABLE project ADD COLUMN "it's ""x" JSON; UPDATE project SET "it's ""x" = 0;""",
        "holds a value in 1 row",
    ),
    "an undeclared column SQLite cannot drop": (
        "ALTER TABLE project ADD COLUMN owner JSON;"
        "CREATE VIEW owners AS SELECT owner FROM project;",
        "SQLite cannot drop it",
    ),
    "an extra table": ("CREATE TABLE scratch (id INTEGER);", "table 'scratch' is not part of it"),
    "a missing table": ("DROP TABLE token;", "table 'token' is missing"),
    "a missing column": (
        "ALTER TABLE project DROP COLUMN description;",
        "table 'project' is missing column 'description'",
    ),
    "an altered column": (
        _rewritten("project", "description VARCHAR", "description INTEGER"),
        "column 'description' of table 'project' differs",
    ),
    "columns in another order": (
        _rewritten(
            "project",
            "description VARCHAR, \n\tcreated_at VARCHAR,",
            "created_at VARCHAR, \n\tdescription VARCHAR,",
        ),
        "the column order of table 'project' differs",
    ),
    "an altered foreign key": (
        _rewritten(
            "project",
            "REFERENCES workspace (id) ON DELETE CASCADE",
            "REFERENCES workspace (id)",
        ),
        "the foreign keys of table 'project' differs",
    ),
    "a trigger": (
        "CREATE TRIGGER wipe AFTER INSERT ON project BEGIN DELETE FROM project; END;",
        "trigger 'wipe' is not part of it",
    ),
    "a trigger under a reserved name": (
        "CREATE TRIGGER wipe AFTER INSERT ON project BEGIN DELETE FROM project; END;"
        "PRAGMA writable_schema = ON; UPDATE sqlite_master SET name = 'sqlite_wipe', "
        "sql = replace(sql, 'wipe', 'sqlite_wipe') WHERE name = 'wipe';",
        "trigger 'sqlite_wipe' is not part of it",
    ),
    "an undeclared column that cannot be read": (
        "ALTER TABLE project ADD COLUMN g GENERATED ALWAYS AS (json_extract(name, '$.a'));",
        "column 'g' of table 'project' is not declared and cannot be read",
    ),
    "a view": ("CREATE VIEW extra_view AS SELECT 1;", "view 'extra_view' is not part of it"),
    "rows a unique index refuses": (
        _DUPLICATE_SOURCE,
        f"index '{DRIFTED_INDEX}' of table 'source' cannot be rebuilt over the rows it holds",
    ),
}


@pytest.mark.parametrize(("script", "named"), _BLOCKED.values(), ids=_BLOCKED.keys())
def test_a_difference_recovery_may_not_repair_refuses_it_and_publishes_nothing(
    materialize: Materialize, tmp_path: Path, script: str, named: str
) -> None:
    root = _script(drift(materialize(FIXTURES["v0.2.0"])), script)
    before = _files(root)

    report = WorkspaceService.backups().check(root)
    assert (report.outcome, report.repairs) == (WorkspaceOutcome.REFUSED, ())
    assert any(named in blocker for blocker in report.blockers), report.blockers

    with pytest.raises(WorkspaceSchemaMismatch) as refused:
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert all(blocker in str(refused.value) for blocker in report.blockers)
    assert _files(root) == before
    assert [path.name for path in tmp_path.iterdir()] == ["ws"]


def test_every_blocking_difference_is_named_at_once(materialize: Materialize) -> None:
    root = _script(
        drift(materialize(FIXTURES["v0.2.0"])),
        "CREATE TABLE scratch (id INTEGER); CREATE VIEW extra_view AS SELECT 1;"
        "UPDATE source SET image_scales = '[1]';",
    )
    blockers = "; ".join(WorkspaceService.backups().check(root).blockers)
    for named in ("'scratch'", "'extra_view'", "'image_scales'"):
        assert named in blockers


_TRACKED = (
    "INSERT INTO track SELECT id, source_id, 'sign', NULL FROM asset LIMIT 1;"
    "INSERT INTO track_observation SELECT a.id, t.id, o.id, a.id"
    " FROM annotation a, track t, frame_occurrence o LIMIT 1;"
)


def _before_the_rebuild(materialize: Materialize, script: str = "", stamp: int = 25) -> Path:
    """A workspace whose ``frame_occurrence`` migration 26 is yet to rebuild."""
    tracks = "DROP TABLE track_observation; DROP TABLE track;" if stamp == 24 else _TRACKED
    return _script(
        materialize(FIXTURES["v0.0.1-beta.5"]),
        f"UPDATE {META_TABLE} SET format_version = {stamp};"
        "INSERT INTO frame_occurrence SELECT id, source_id, 0, 1.5, id FROM asset LIMIT 1;"
        + tracks
        + script
        + _TIMED,
    )


def _rebuilt_rows(root: Path) -> list[list[tuple[object, ...]]]:
    connection = sqlite3.connect(root / "visionset.db")
    try:
        held = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN"
            " ('frame_occurrence', 'track', 'track_observation') ORDER BY name"
        ).fetchall()
        return [
            rows
            for (table,) in held
            if (rows := connection.execute(f"SELECT * FROM {table}").fetchall())
        ]
    finally:
        connection.close()


def _assert_open_refuses_before_the_rebuild(root: Path) -> None:
    before = _files(root)
    with pytest.raises(WorkspaceSchemaMismatch, match="its schema is not that format's"):
        WorkspaceService.open(root)
    assert _files(root) == before
    assert not (root / BACKUPS_DIRNAME).exists()


@pytest.mark.parametrize("stamp", [24, 25])
def test_an_unmodified_workspace_upgrades_through_the_rebuild_with_every_row(
    materialize: Materialize, stamp: int
) -> None:
    root = _before_the_rebuild(materialize, stamp=stamp)
    before = _rebuilt_rows(root)
    assert len(before) == (1 if stamp == 24 else 3)
    assert WorkspaceService.backups().check(root).outcome is WorkspaceOutcome.UPGRADABLE
    WorkspaceService.open(root).close()
    assert _stamp(root) == HEAD_FORMAT
    assert _rebuilt_rows(root) == before


_NO_OBSERVATION_INDEX = (
    "DROP INDEX ix_track_observation_track_id; DROP INDEX ix_track_observation_occurrence_id;"
)


@pytest.mark.parametrize(
    ("stamp", "script"),
    [
        pytest.param(
            20,
            "DROP TABLE track_observation; DROP TABLE track;"
            "DROP INDEX ix_frame_occurrence_source_id; DROP INDEX ix_frame_occurrence_asset_id;",
            id="frame_occurrence without its indexes",
        ),
        pytest.param(24, _NO_OBSERVATION_INDEX, id="track_observation without its indexes"),
        pytest.param(24, "DROP TABLE track_observation;", id="track without track_observation"),
        pytest.param(
            20,
            "DROP TABLE track_observation; DROP TABLE track;"
            "UPDATE source SET kind = 'video';"
            "UPDATE asset SET frame_index = rowid - 1, frame_timestamp = rowid;",
            id="a backfill partly done",
        ),
    ],
)
def test_an_interrupted_upgrade_to_the_rebuilt_tables_still_completes(
    materialize: Materialize, stamp: int, script: str
) -> None:
    root = _before_the_rebuild(
        materialize, f"{script}UPDATE {META_TABLE} SET format_version = {stamp};"
    )
    before = _rebuilt_rows(root)
    assert WorkspaceService.backups().check(root).outcome is WorkspaceOutcome.UPGRADABLE
    WorkspaceService.open(root).close()
    after = _rebuilt_rows(root)
    assert len(after) == len(before)
    assert all(row in kept for rows, kept in zip(before, after, strict=True) for row in rows)
    assert ("frame_index" in script) == (after != before)


def test_a_missing_index_no_rebuild_restores_is_refused_after_the_legacy_steps(
    materialize: Materialize,
) -> None:
    root = _script(
        materialize(FIXTURES["v0.0.1-beta.5"]),
        _NO_OBSERVATION_INDEX + f"UPDATE {META_TABLE} SET format_version = 25;",
    )
    with pytest.raises(WorkspaceSchemaMismatch, match="after the legacy migrations"):
        WorkspaceService.open(root)
    assert WorkspaceService.backups().check(root).outcome is WorkspaceOutcome.RECOVERABLE


_EXTRA = "ALTER TABLE frame_occurrence ADD COLUMN extra JSON;"
_FILLED = _EXTRA + "UPDATE frame_occurrence SET extra = 'kept';"
_NO_TABLE = "DROP TABLE annotation_job_asset;"
_BAD_JSON = "UPDATE annotation_schema SET classes = 'x';"


@pytest.mark.parametrize(
    ("script", "named"),
    [
        pytest.param(_EXTRA + _NO_TABLE, ("annotation_job_asset",), id="a missing table"),
        pytest.param(
            _FILLED + _NO_TABLE,
            ("holds a value", "annotation_job_asset"),
            id="a value and a missing table",
        ),
        pytest.param(
            _FILLED + _BAD_JSON, ("holds a value", "JSONDecodeError"), id="a value and corrupt JSON"
        ),
    ],
)
def test_a_later_failure_is_a_blocker_beside_the_refusal_of_an_open(
    materialize: Materialize, tmp_path: Path, script: str, named: tuple[str, ...]
) -> None:
    root = _before_the_rebuild(materialize, script)
    _assert_open_refuses_before_the_rebuild(root)
    report = WorkspaceService.backups().check(root)
    assert report.outcome is WorkspaceOutcome.REFUSED
    assert "its schema is not that format's" in str(report.refusal)
    for one in named:
        assert any(one in blocker for blocker in report.blockers), report.blockers
    assert str(root) in report.blockers[-1]
    with pytest.raises(WorkspaceSchemaMismatch, match=named[-1]):
        WorkspaceService.backups().recover(root, tmp_path / "out")


@pytest.mark.parametrize("version", ["v0.0.1-beta.5", "v0.2.0"])
@pytest.mark.parametrize(
    ("row", "named"),
    [
        pytest.param("name = CAST(x'ff00' AS TEXT)", "Could not decode", id="undecodable name"),
        pytest.param("id = 'x'", "ValueError", id="malformed id"),
    ],
)
def test_an_unreadable_workspace_row_is_a_blocker_beside_the_drift(
    materialize: Materialize, version: str, row: str, named: str
) -> None:
    root = _script(
        materialize(FIXTURES[version]),
        f"ALTER TABLE source ADD COLUMN stray TEXT; UPDATE workspace SET {row};",
    )
    before = (root / "visionset.db").read_bytes()
    report = WorkspaceService.backups().check(root)
    assert report.outcome is WorkspaceOutcome.REFUSED
    assert any("column 'stray'" in one for one in report.differences), report.differences
    assert len(report.blockers) == 1 and named in report.blockers[0], report.blockers
    assert "column 'stray'" in str(report.refusal)
    assert report.repairs == ()
    assert (root / "visionset.db").read_bytes() == before


def _in_a_legacy_step(monkeypatch: pytest.MonkeyPatch, fail: Callable[..., Any]) -> None:
    monkeypatch.setattr(workspace_bridge, "run_legacy_steps", fail)


def _in_the_repair(monkeypatch: pytest.MonkeyPatch, fail: Callable[..., Any]) -> None:
    monkeypatch.setattr(workspace_bridge, "_repair", fail)


def _in_the_row_read(monkeypatch: pytest.MonkeyPatch, fail: Callable[..., Any]) -> None:
    monkeypatch.setattr(sqlite_metadata_store, "SqlUnitOfWork", fail)


@pytest.mark.parametrize(
    ("where", "name", "error"),
    [
        (_in_a_legacy_step, "SQLITE_IOERR_WRITE", WorkspaceCorrupt),
        (_in_the_repair, "SQLITE_IOERR_WRITE", WorkspaceCorrupt),
        (_in_the_row_read, "SQLITE_IOERR_READ", WorkspaceCorrupt),
        (_in_the_row_read, "SQLITE_FULL", WorkspaceDiskFull),
        (_in_the_row_read, "SQLITE_BUSY", WorkspaceBusy),
        (_in_the_row_read, "SQLITE_READONLY", WorkspaceNotWritable),
        (_in_the_row_read, None, WorkspaceCorrupt),
    ],
)
def test_a_storage_error_during_a_recovery_is_not_a_blocker(
    materialize: Materialize,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    where: Callable[[pytest.MonkeyPatch, Callable[..., Any]], None],
    name: str | None,
    error: type[VisionSetError],
) -> None:
    root = _before_the_rebuild(materialize, _EXTRA)

    def fail(*_: object) -> None:
        injected = sqlite3.OperationalError("injected")
        if name is not None:
            injected.sqlite_errorcode = getattr(sqlite3, name)
            injected.sqlite_errorname = name
        raise OperationalError("SELECT 1", None, injected)

    where(monkeypatch, fail)
    with pytest.raises(error):
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert [path.name for path in tmp_path.iterdir()] == ["ws"]


_LOST_IN_THE_REBUILD = {
    "a value": (
        "ALTER TABLE frame_occurrence ADD COLUMN extra JSON;"
        "UPDATE frame_occurrence SET extra = 'kept';",
        "column 'extra' of table 'frame_occurrence' is not declared and holds a value",
    ),
    "a value in a table named in another case": (
        "ALTER TABLE frame_occurrence ADD COLUMN extra JSON;"
        "UPDATE frame_occurrence SET extra = 'kept';"
        "ALTER TABLE frame_occurrence RENAME TO moved;"
        "ALTER TABLE moved RENAME TO Frame_Occurrence;",
        "table 'Frame_Occurrence' is not part of it",
    ),
    "a trigger": (
        "CREATE TRIGGER wipe AFTER INSERT ON frame_occurrence BEGIN DELETE FROM project; END;",
        "trigger 'wipe' is not part of it",
    ),
    "a column of another type": (
        _rewritten("frame_occurrence", "position INTEGER", "position TEXT"),
        "column 'position' of table 'frame_occurrence' differs",
    ),
    "a timestamp of another type": (
        _rewritten("frame_occurrence", "timestamp FLOAT", "timestamp TEXT NOT NULL"),
        "column 'timestamp' of table 'frame_occurrence' differs",
    ),
    "a trigger under a reserved name on a table named in another case": (
        "CREATE TRIGGER wipe AFTER INSERT ON Track_Observation BEGIN DELETE FROM project; END;"
        "PRAGMA writable_schema = ON; UPDATE sqlite_master SET name = 'sqlite_wipe', "
        "tbl_name = 'Track_Observation', sql = replace(sql, 'wipe', 'sqlite_wipe') "
        "WHERE name = 'wipe';",
        "trigger 'sqlite_wipe' is not part of it",
    ),
    "a value in track_observation": (
        "ALTER TABLE track_observation ADD COLUMN extra JSON;"
        "UPDATE track_observation SET extra = 'kept';",
        "column 'extra' of table 'track_observation' is not declared and holds a value",
    ),
    "a missing unique constraint": (
        _rewritten(
            "frame_occurrence",
            "CONSTRAINT uq_frame_occurrence_source_position UNIQUE (source_id, position), ",
            "",
        )
        + "DELETE FROM sqlite_master WHERE name = 'sqlite_autoindex_frame_occurrence_2';",
        "table 'frame_occurrence' is missing index 'sqlite_autoindex_frame_occurrence_2'",
    ),
    "a missing column the legacy steps read": (
        "ALTER TABLE frame_occurrence RENAME COLUMN timestamp TO ts;",
        "table 'frame_occurrence' is missing column 'timestamp'",
    ),
    "a missing column the legacy steps copy": (
        "ALTER TABLE frame_occurrence RENAME COLUMN position TO place;",
        "table 'frame_occurrence' is missing column 'position'",
    ),
}


@pytest.mark.parametrize(
    ("script", "named"), _LOST_IN_THE_REBUILD.values(), ids=_LOST_IN_THE_REBUILD.keys()
)
def test_what_a_legacy_step_would_discard_with_its_table_refuses_open_and_recovery(
    materialize: Materialize, tmp_path: Path, script: str, named: str
) -> None:
    root = _before_the_rebuild(materialize, script)
    _assert_open_refuses_before_the_rebuild(root)
    report = WorkspaceService.backups().check(root)
    assert report.outcome is WorkspaceOutcome.REFUSED
    assert "its schema is not that format's" in str(report.refusal)
    assert any(named in blocker for blocker in report.blockers), report.blockers
    with pytest.raises(WorkspaceSchemaMismatch, match=re.escape(named)):
        WorkspaceService.backups().recover(root, tmp_path / "out")


@pytest.mark.parametrize("stamp", [24, 25])
@pytest.mark.parametrize(
    ("script", "repair"),
    [
        pytest.param(
            "ALTER TABLE frame_occurrence ADD COLUMN extra JSON;",
            "drop column 'extra' of table 'frame_occurrence', NULL in every row",
            id="an empty column",
        ),
        pytest.param(
            "CREATE INDEX mine ON frame_occurrence (position);",
            "drop index 'mine' of table 'frame_occurrence'",
            id="an undeclared index",
        ),
    ],
)
def test_what_recovery_may_repair_before_the_rebuild_still_refuses_open(
    materialize: Materialize, tmp_path: Path, script: str, repair: str, stamp: int
) -> None:
    root = _before_the_rebuild(materialize, stamp=stamp)
    rows = _rebuilt_rows(root)
    _script(root, script)
    _assert_open_refuses_before_the_rebuild(root)
    report = WorkspaceService.backups().check(root)
    assert (report.outcome, report.repairs) == (WorkspaceOutcome.RECOVERABLE, (repair,))
    WorkspaceService.backups().recover(root, tmp_path / "out")
    assert _rebuilt_rows(tmp_path / "out") == rows


def test_what_a_legacy_step_drops_with_its_table_is_reported_as_a_repair(
    materialize: Materialize, tmp_path: Path
) -> None:
    root = drift(
        _before_the_rebuild(
            materialize,
            "ALTER TABLE frame_occurrence ADD COLUMN extra JSON;"
            "CREATE INDEX mine ON frame_occurrence (position);",
        )
    )
    report = WorkspaceService.backups().check(root)
    assert report.repairs[:2] == (
        "drop index 'mine' of table 'frame_occurrence'",
        "drop column 'extra' of table 'frame_occurrence', NULL in every row",
    )
    summary = WorkspaceService.backups().recover(root, tmp_path / "out")
    assert summary.repairs == report.repairs
    assert not any("timestamp" in one for one in report.differences)


def test_a_schema_still_incomplete_after_the_upgrade_is_not_recovered(
    materialize: Materialize, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = drift(materialize(FIXTURES["v0.2.0"]))
    monkeypatch.setattr(sqlite_metadata_store, "_first_gap", lambda _: "table 'x' is missing")
    with pytest.raises(WorkspaceSchemaMismatch):
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert [path.name for path in tmp_path.iterdir()] == ["ws"]


def test_a_legacy_step_that_fails_refuses_recovery_with_its_own_message(
    materialize: Materialize, tmp_path: Path
) -> None:
    root = materialize(FIXTURES["v0.0.1-beta.3"])
    _drop(root, "DROP TABLE ingest_job")
    assert WorkspaceService.backups().check(root).outcome is WorkspaceOutcome.REFUSED
    with pytest.raises(WorkspaceSchemaMismatch, match="no such table: ingest_job"):
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert [path.name for path in tmp_path.iterdir()] == ["ws"]


def test_a_workspace_that_opens_is_not_recovered(materialize: Materialize, tmp_path: Path) -> None:
    root = materialize(FIXTURES["v0.2.0"])
    for upgraded in (False, True):
        if upgraded:
            WorkspaceService.open(root).close()
        with pytest.raises(WorkspaceRecoveryNotNeeded, match="Open it"):
            WorkspaceService.backups().recover(root, tmp_path / "out")
        assert [path.name for path in tmp_path.iterdir()] == ["ws"]


def test_a_recovery_writes_only_into_a_fresh_directory_outside_its_source(
    materialize: Materialize, tmp_path: Path
) -> None:
    root = drift(materialize(FIXTURES["v0.2.0"]))
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "mine").write_text("mine")
    before = _files(tmp_path)
    for destination, said in ((occupied, "not empty"), (root / "out", "inside the workspace")):
        with pytest.raises(RestoreDestinationRefused, match=said):
            WorkspaceService.backups().recover(root, destination)
    assert _files(tmp_path) == before


@pytest.mark.parametrize("write", ["backup", "recover", "restore"])
def test_a_destination_inside_under_a_name_in_another_case_is_refused(
    materialize: Materialize, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, write: str
) -> None:
    root = drift(materialize(FIXTURES["v0.2.0"]))
    if write == "restore":
        WorkspaceService.backups().backup(root, tmp_path / "kept")
        root = tmp_path / "kept"
    alias = root.with_name(root.name.upper())
    if not alias.exists():
        # What a file system that ignores case answers, on one that does not.
        monkeypatch.setattr(
            Path, "samefile", lambda one, other: str(one).lower() == str(other).lower()
        )
    before = _files(tmp_path)
    with pytest.raises((BackupDestinationRefused, RestoreDestinationRefused), match="inside the"):
        getattr(WorkspaceService.backups(), write)(root, alias / "out")
    assert _files(tmp_path) == before


def test_a_refused_recovery_removes_only_the_empty_parents_it_made(
    materialize: Materialize, tmp_path: Path
) -> None:
    root = materialize(FIXTURES["v0.2.0"])
    (tmp_path / "mine").mkdir()
    with pytest.raises(WorkspaceRecoveryNotNeeded):
        WorkspaceService.backups().recover(root, tmp_path / "mine" / "a" / "b" / "out")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["mine", "ws"]
    assert list((tmp_path / "mine").iterdir()) == []


def test_a_damaged_blob_refuses_a_recovery_and_leaves_no_staging(
    materialize: Materialize, tmp_path: Path
) -> None:
    root = drift(materialize(FIXTURES["v0.2.0"]))
    (root / sorted(_blob_hashes(root))[0]).write_bytes(b"damaged")
    with pytest.raises(BackupVerificationFailed, match="no recovered workspace was kept"):
        WorkspaceService.backups().recover(root, tmp_path / "out")
    assert [path.name for path in tmp_path.iterdir()] == ["ws"]


def test_a_schema_refusal_on_open_points_to_the_check(materialize: Materialize) -> None:
    root = drift(materialize(FIXTURES["v0.2.0"]))
    with pytest.raises(WorkspaceSchemaMismatch, match="visionset workspace check"):
        WorkspaceService.open(root)
    assert "workspace check" not in str(WorkspaceService.backups().check(root).refusal)
