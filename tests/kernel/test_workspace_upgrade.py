"""The upgrade matrix: a workspace each published beta wrote, opened by this build.

The fixtures were written by each tag's own code (``tests/fixtures/workspaces/README.md``);
this module only reads them. beta.1 and beta.2 stamp 12 of the numbering 0.0.1b3 replaced
and are converted on the way; ``tests/kernel/test_pre_baseline_conversion.py`` holds the
converter's own tests.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import subprocess
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event
from tests.cli._flow import RENDERING, run, runner
from tests.fixtures import workspace_state as state
from tests.fixtures.released_workspaces import (
    ReleasedWorkspace,
    png,
    released_workspaces,
    sha256,
)
from tests.kernel.test_workspace_activation import FAULTS

from visionset.cli.main import app
from visionset.kernel import (
    BackupDestinationRefused,
    WorkspaceDiskFull,
    WorkspaceFormatTooNew,
    WorkspaceSchemaMismatch,
)
from visionset.kernel.adapters import SqliteDatabaseArchive, SqliteMetadataStore
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.domain import BboxGeometry
from visionset.kernel.services import (
    BACKUPS_DIRNAME,
    WORKSPACE_ENV_VAR,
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


def _expected(fixture: ReleasedWorkspace) -> dict[str, object]:
    return {
        key: fixture.expected[key]
        for key in ("project", "assets", "dataset_assets", "annotations", "releases")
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

CUTOVER = [pytest.param(FIXTURES[tag], id=tag) for tag in ("v0.1.0", "v0.2.0")]
HEAD_MARKERS = ([(HEAD,)], [(1, HEAD_FORMAT)])
UPGRADE_FAULTS = [*sorted(FAULTS), "the backup"]


@contextmanager
def _injected(fault: str, monkeypatch: pytest.MonkeyPatch, db: Path) -> Iterator[type[Exception]]:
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


def _assert_untouched(root: Path, fixture: ReleasedWorkspace, before: dict[str, Any]) -> None:
    assert state.markers(root) == (None, [(1, fixture.format_version)])
    assert state.dump(root) == before["dump"]
    assert state.blob_hashes(root) == before["blobs"]
    assert state.constraints(root) == before["constraints"]


def _snapshot(root: Path) -> dict[str, Any]:
    return {
        "constraints": state.constraints(root),
        "dump": state.dump(root),
        "blobs": state.blob_hashes(root),
        "rows": state.rows(root),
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
    assert state.markers(root) == (None, [(1, fixture.format_version)])

    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT

    _assert_upgraded_intact(root, fixture, before, _reference_constraints(tmp_path))
    assert state.rows(root, before["columns"]) == before["rows"], (
        "the upgrade altered a row it was not meant to touch"
    )


@pytest.mark.parametrize("fixture", CUTOVER)
def test_the_published_release_still_verifies_after_the_upgrade(
    fixture: ReleasedWorkspace, materialize: Materialize
) -> None:
    root = materialize(fixture)
    assert state.markers(root) == (None, [(1, fixture.format_version)])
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
    assert state.markers(root) == (None, [(1, fixture.format_version)])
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
    assert state.markers(root) == (None, [(1, fixture.format_version)])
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
    assert state.rows(restored) == before["rows"]

    with WorkspaceService.open(restored) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    _assert_upgraded_intact(restored, fixture, before, _reference_constraints(tmp_path))
    assert state.rows(restored, before["columns"]) == before["rows"]


@pytest.mark.parametrize("fault", UPGRADE_FAULTS)
@pytest.mark.parametrize("fixture", CUTOVER)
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
    assert state.rows(root) == before["rows"]

    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    _assert_upgraded_intact(root, fixture, before, reference)
    assert state.rows(root, before["columns"]) == before["rows"]
    settled = state.dump(root)
    taken = len(_backups(root))
    WorkspaceService.open(root).close()
    assert state.dump(root) == settled
    assert len(_backups(root)) == taken
