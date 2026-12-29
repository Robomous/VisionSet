"""``visionset workspace backup | verify | restore | check | recover``, against a real workspace."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from click.testing import Result
from tests.cli._flow import RENDERING, ingested_batch, ok, run, runner, workspace
from tests.fixtures.released_workspaces import drift, released_workspaces

from visionset.cli.main import app
from visionset.kernel.adapters import SqliteDatabaseArchive
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.domain import BACKUP_MANIFEST_FILENAME
from visionset.kernel.domain.layout import blob_path
from visionset.kernel.services import BACKUPS_DIRNAME, WORKSPACE_ENV_VAR, WorkspaceService


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    created = workspace(tmp_path)
    ingested_batch(created, tmp_path)
    return created


def _restore(*argv: str) -> Result:
    return runner.invoke(app, ["workspace", "restore", *argv], env=RENDERING)


def _released(root: Path) -> Path:
    (fixture,) = [one for one in released_workspaces() if one.tag == "v0.2.0"]
    return fixture.materialize(root)


def _flip_a_blob(backup: Path) -> Path:
    archive, db = SqliteDatabaseArchive(), backup / "visionset.db"
    blob = backup / blob_path(min(archive.referenced_blobs(db) - archive.preview_blobs(db)))
    content = bytearray(blob.read_bytes())
    content[0] ^= 0xFF
    blob.write_bytes(bytes(content))
    return blob


def test_backup_prints_the_directory_it_wrote(root: Path, tmp_path: Path) -> None:
    printed = ok(root, "workspace", "backup", str(tmp_path / "backup"))
    assert printed == str((tmp_path / "backup").resolve())
    assert (tmp_path / "backup" / BACKUP_MANIFEST_FILENAME).is_file()


def test_backup_json_is_the_summary(root: Path, tmp_path: Path) -> None:
    result = run(root, "workspace", "backup", str(tmp_path / "backup"), "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["format_version"] == FORMATS[-1][1]
    assert document["files"] == len(
        json.loads((tmp_path / "backup" / BACKUP_MANIFEST_FILENAME).read_text())["files"]
    )


def test_a_backup_inside_the_workspace_is_refused_with_its_code(root: Path) -> None:
    result = run(root, "workspace", "backup", str(root / "inside"), "--json")
    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "BACKUP_DESTINATION_REFUSED"
    assert not (root / "inside").exists()


def test_verify_answers_with_its_exit_code(root: Path, tmp_path: Path) -> None:
    backup = tmp_path / "backup"
    ok(root, "workspace", "backup", str(backup))
    assert run(root, "workspace", "verify", str(backup)).exit_code == 0

    blob = _flip_a_blob(backup)
    result = run(root, "workspace", "verify", str(backup))
    assert result.exit_code == 1
    assert f"changed: {blob.relative_to(backup).as_posix()}" in result.stderr

    document = json.loads(run(root, "workspace", "verify", str(backup), "--json").stdout)
    assert document["ok"] is False
    assert document["subject"] == "backup"


def test_verify_with_no_path_checks_the_workspace_without_migrating_it(
    root: Path, tmp_path: Path
) -> None:
    connection = sqlite3.connect(root / "visionset.db")
    with connection:
        connection.execute("DROP TABLE track_observation")
        connection.execute("DROP TABLE track")
        connection.execute(f"UPDATE {META_TABLE} SET format_version = 24")
    connection.close()

    result = run(root, "workspace", "verify", "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert (document["subject"], document["format_version"]) == ("workspace", 24)
    assert SqliteDatabaseArchive().format_version(root / "visionset.db") == 24
    assert not (root / BACKUPS_DIRNAME).exists()


def test_restore_writes_a_workspace_that_opens(root: Path, tmp_path: Path) -> None:
    backup = tmp_path / "backup"
    ok(root, "workspace", "backup", str(backup))
    result = _restore(str(backup), str(tmp_path / "restored"))
    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == str((tmp_path / "restored").resolve())
    WorkspaceService.open(tmp_path / "restored").close()


def test_restore_refuses_a_destination_that_holds_anything(root: Path, tmp_path: Path) -> None:
    backup = tmp_path / "backup"
    ok(root, "workspace", "backup", str(backup))
    result = _restore(str(backup), str(root), "--json")
    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "RESTORE_DESTINATION_REFUSED"


def test_restore_refuses_a_damaged_backup_and_writes_nothing(root: Path, tmp_path: Path) -> None:
    backup = tmp_path / "backup"
    ok(root, "workspace", "backup", str(backup))
    _flip_a_blob(backup)
    result = _restore(str(backup), str(tmp_path / "restored"), "--json")
    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "BACKUP_VERIFICATION_FAILED"
    assert not (tmp_path / "restored").exists()


def test_check_answers_with_its_exit_code(root: Path) -> None:
    opens = run(root, "workspace", "check")
    assert opens.exit_code == 0, opens.output
    assert opens.stdout == ""
    assert "current" in opens.stderr

    drifted = drift(_released(root.parent / "drifted"))
    result = run(root, "workspace", "check", str(drifted))
    assert result.exit_code == 1
    assert "recover would: drop column 'image_scales'" in result.stderr
    assert f"visionset workspace recover {drifted} " in result.stderr

    result = run(root, "workspace", "check", str(drifted), "--json")
    assert result.exit_code == 1
    document = json.loads(result.stdout)
    assert (document["outcome"], document["opens"]) == ("recoverable", False)


def test_recover_prints_the_directory_it_wrote_and_it_opens(tmp_path: Path) -> None:
    drifted, out = drift(_released(tmp_path / "drifted")), tmp_path / "out"
    result = runner.invoke(app, ["workspace", "recover", str(drifted), str(out)], env=RENDERING)
    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == str(out.resolve())
    assert "repaired: drop column 'image_scales'" in result.stderr
    assert "upgrade-matrix" in ok(out, "project", "list")


def test_recover_refuses_a_workspace_that_opens_with_its_code(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["workspace", "recover", str(_released(tmp_path / "ws")), str(tmp_path / "out"), "--json"],
        env=RENDERING,
    )
    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "WORKSPACE_RECOVERY_NOT_NEEDED"
    assert not (tmp_path / "out").exists()


def test_a_backup_warns_of_a_missing_file_and_restore_needs_partial(
    root: Path, tmp_path: Path
) -> None:
    named = SqliteDatabaseArchive().referenced_blobs(root / "visionset.db")
    previews = SqliteDatabaseArchive().preview_blobs(root / "visionset.db")
    lost = blob_path(min(named - previews))
    (root / lost).unlink()
    backup = tmp_path / "backup"

    taken = run(root, "workspace", "backup", str(backup))
    assert taken.exit_code == 0
    assert "WARNING" in taken.stderr
    assert f"missing: {lost}" in taken.stderr
    assert taken.stdout.strip() == str(backup.resolve())

    assert _restore(str(backup), str(tmp_path / "restored")).exit_code == 1
    restored = _restore(str(backup), str(tmp_path / "restored"), "--partial", "--json")
    assert restored.exit_code == 0
    assert json.loads(restored.stdout)["missing"] == [lost]
