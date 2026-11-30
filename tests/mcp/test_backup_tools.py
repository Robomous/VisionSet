"""``backup_workspace``, ``verify_workspace`` and ``restore_workspace``, over the real server."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.mcp._flow import call, error, ingested, payload

from visionset.kernel.domain import BACKUP_MANIFEST_FILENAME
from visionset.kernel.services import WorkspaceService


@pytest.fixture
def root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    ingested(monkeypatch, tmp_path)
    return tmp_path / "ws"


def test_a_backup_verifies_and_restores_into_a_workspace_that_opens(
    root: Path, tmp_path: Path
) -> None:
    backup = tmp_path / "backup"
    summary = payload(call("backup_workspace", destination=str(backup)))
    assert summary["path"] == str(backup.resolve())
    assert (backup / BACKUP_MANIFEST_FILENAME).is_file()

    report = payload(call("verify_workspace", path=str(backup)))
    assert (report["ok"], report["subject"]) == (True, "backup")

    restored = payload(
        call("restore_workspace", backup=str(backup), destination=str(tmp_path / "restored"))
    )
    assert restored["migrates_on_open"] is False
    WorkspaceService.open(tmp_path / "restored").close()


def test_verify_with_no_path_checks_the_configured_workspace(root: Path) -> None:
    report = payload(call("verify_workspace"))
    assert (report["ok"], report["subject"]) == (True, "workspace")
    assert report["files_checked"] > 0


def test_verify_reports_damage_rather_than_refusing(root: Path, tmp_path: Path) -> None:
    backup = tmp_path / "backup"
    payload(call("backup_workspace", destination=str(backup)))
    (backup / "stray.txt").write_text("x")
    report = payload(call("verify_workspace", path=str(backup)))
    assert (report["ok"], report["unexpected"]) == (False, ["stray.txt"])


def test_a_backup_inside_the_workspace_is_refused(root: Path) -> None:
    refusal = error(call("backup_workspace", destination=str(root / "inside")))
    assert refusal["code"] == "BACKUP_DESTINATION_REFUSED"


def test_restore_never_writes_over_the_workspace(root: Path, tmp_path: Path) -> None:
    backup = tmp_path / "backup"
    payload(call("backup_workspace", destination=str(backup)))
    refusal = error(call("restore_workspace", backup=str(backup), destination=str(root)))
    assert refusal["code"] == "RESTORE_DESTINATION_REFUSED"


def test_a_relative_path_is_refused(root: Path) -> None:
    refusal = error(call("backup_workspace", destination="relative/backup"))
    assert refusal["code"] == "VALIDATION_ERROR"
