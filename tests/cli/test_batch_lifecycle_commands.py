"""``batch create/show/rename/repin/add-assets/remove-assets/delete`` and ``job show/assign``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.cli._flow import (
    completed_batch,
    ingested_batch,
    jobs_of,
    ok,
    payload,
    run,
    schemad_project,
    started_batch,
    workspace,
)

from visionset.kernel.services import WORKSPACE_ENV_VAR, BatchService, WorkspaceService


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


def _refusal(root: Path, *argv: str) -> dict:
    result = run(root, *argv, "--json")
    assert result.exit_code == 1, result.output
    return json.loads(result.stdout)["error"]


def _asset_ids(root: Path, batch: str) -> list[str]:
    return [a["id"] for a in payload(root, "batch", "assets", batch)["items"]]


def test_create_prints_only_the_id_on_stdout(root: Path, tmp_path: Path) -> None:
    name = schemad_project(root, tmp_path)
    batch = ok(root, "batch", "create", "-p", name, "--name", "empty")
    assert payload(root, "batch", "show", batch)["asset_count"] == 0


def test_show_reports_the_pin_progress_and_jobs(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path, jobs_of=3)

    document = payload(root, "batch", "show", batch)

    assert document["schema_version"] == 1
    assert document["state"] == "in_annotation"
    assert [j["asset_count"] for j in document["jobs"]] == [3, 3]
    text = ok(root, "batch", "show", batch)
    assert "Schema version: 1" in text
    assert all(job in text for job in jobs_of(root, batch))


def test_rename_prints_only_the_id_and_json_is_the_batch(root: Path, tmp_path: Path) -> None:
    _, batch = ingested_batch(root, tmp_path)

    result = run(root, "batch", "rename", batch, "--name", "Morning drive")
    assert (result.exit_code, result.stdout) == (0, f"{batch}\n")
    assert "'Morning drive'" in result.stderr
    renamed = payload(root, "batch", "rename", batch, "--name", "Evening drive")
    assert renamed == payload(root, "batch", "show", batch)
    assert renamed["name"] == "Evening drive"
    assert run(root, "batch", "rename", batch).exit_code == 2


def test_delete_asks_and_only_a_yes_answer_deletes_the_batch(root: Path, tmp_path: Path) -> None:
    name, batch = ingested_batch(root, tmp_path)

    assert run(root, "batch", "delete", batch).exit_code != 0
    assert batch in ok(root, "batch", "list", "-p", name)

    answered = run(root, "batch", "delete", batch, input="y\n")
    assert answered.exit_code == 0, answered.output
    assert "permanently deletes 6 assets and 0 annotations." in answered.output
    assert "6 assets and 0 annotations deleted, 0 assets kept" in answered.output
    assert batch not in ok(root, "batch", "list", "-p", name)
    assert ok(root, "project", "list")


def test_delete_yes_reports_a_receipt_and_keeps_a_shared_asset(root: Path, tmp_path: Path) -> None:
    name, source = ingested_batch(root, tmp_path)
    ids = _asset_ids(root, source)
    other = ok(root, "batch", "create", "-p", name, "--name", "o", "--asset", ids[0])

    receipt = payload(root, "batch", "delete", source, "--yes")

    assert receipt.pop("deleted")["id"] == source
    assert receipt == {
        "assets_deleted": len(ids) - 1,
        "assets_kept": 1,
        "annotations_deleted": 0,
    }
    assert _asset_ids(root, other) == [ids[0]]
    assert _refusal(root, "batch", "show", source)["code"] == "BATCH_NOT_FOUND"


def test_a_completed_batch_cannot_be_deleted_but_its_job_can_be_assigned(
    tmp_path: Path,
) -> None:
    root = workspace(tmp_path)
    _, batch = completed_batch(root, tmp_path)

    assert _refusal(root, "batch", "delete", batch, "--yes")["code"] == "BATCH_IMMUTABLE"
    assert _refusal(root, "batch", "delete", batch)["code"] == "BATCH_IMMUTABLE"
    with WorkspaceService.open(root) as service:
        assert BatchService(service).list(next(iter(_projects(service)))) != []
    (job,) = jobs_of(root, batch)
    assert payload(root, "job", "assign", job, "--assignee", "ana")["assignee"] == "ana"


def _projects(service: WorkspaceService) -> list:
    from visionset.kernel.services import ProjectService

    return [p.id for p in ProjectService(service).list()]


def test_assets_sort_confidence_and_bad_bounds(root: Path, tmp_path: Path) -> None:
    _, batch = ingested_batch(root, tmp_path)
    by_confidence = payload(root, "batch", "assets", batch, "--sort", "confidence")
    assert [a["id"] for a in by_confidence["items"]] == _asset_ids(root, batch)
    assert run(root, "batch", "assets", batch, "--limit", "0").exit_code == 2
    assert run(root, "batch", "assets", batch, "--sort", "alphabetical").exit_code == 2


def test_job_show_prints_its_pin_and_assign_needs_exactly_one_of_name_or_clear(
    root: Path, tmp_path: Path
) -> None:
    _, batch = started_batch(root, tmp_path)
    (job,) = jobs_of(root, batch)
    assert "Schema version: 1" in ok(root, "job", "show", job)
    assert run(root, "job", "assign", job).exit_code == 2
    assert run(root, "job", "assign", job, "--assignee", "a", "--clear").exit_code == 2
