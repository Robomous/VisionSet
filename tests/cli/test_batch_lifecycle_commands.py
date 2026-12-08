"""``batch create/show/repin/add-assets/remove-assets/delete`` and ``job show/assign``."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest
from tests.cli._flow import (
    SCHEMA_DOCUMENT,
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
from tests.fixtures.media import write_images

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


def _schema(tmp_path: Path, name: str, classes: list[dict]) -> Path:
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps({"classes": classes}), encoding="utf-8")
    return path


SIGN = SCHEMA_DOCUMENT["classes"][0]
LANE = {"name": "lane", "geometries": ["polyline"]}


def _other_project_asset(root: Path, tmp_path: Path) -> str:
    schemad_project(root, tmp_path, "elsewhere")
    folder = tmp_path / "elsewhere-images"
    write_images(folder, count=1, first_seed=99)
    other = ok(root, "ingest", str(folder), "--project", "elsewhere", "--batch-name", "o")
    return _asset_ids(root, other)[0]


def test_create_makes_a_draft_from_chosen_assets(root: Path, tmp_path: Path) -> None:
    name, source = ingested_batch(root, tmp_path)
    chosen = _asset_ids(root, source)[:2]

    document = payload(
        root,
        "batch",
        "create",
        "-p",
        name,
        "--name",
        "curated",
        "--asset",
        chosen[0],
        "--asset",
        chosen[1],
    )

    assert (document["state"], document["asset_count"], document["jobs"]) == ("draft", 2, [])
    assert sorted(_asset_ids(root, document["id"])) == sorted(chosen)


def test_create_prints_only_the_id_on_stdout(root: Path, tmp_path: Path) -> None:
    name = schemad_project(root, tmp_path)
    batch = ok(root, "batch", "create", "-p", name, "--name", "empty")
    assert payload(root, "batch", "show", batch)["asset_count"] == 0


def test_create_refuses_an_unknown_asset_and_writes_nothing(root: Path, tmp_path: Path) -> None:
    name = schemad_project(root, tmp_path)
    refusal = _refusal(root, "batch", "create", "-p", name, "--name", "x", "--asset", str(uuid4()))
    assert refusal["code"] == "ASSET_NOT_FOUND"
    assert "x" not in ok(root, "batch", "list", "-p", name)


def test_show_reports_the_pin_progress_and_jobs(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path, jobs_of=3)

    document = payload(root, "batch", "show", batch)

    assert document["schema_version"] == 1
    assert document["state"] == "in_annotation"
    assert [j["asset_count"] for j in document["jobs"]] == [3, 3]
    text = ok(root, "batch", "show", batch)
    assert "Schema version: 1" in text
    assert all(job in text for job in jobs_of(root, batch))


def test_show_of_an_unknown_batch_is_refused(root: Path) -> None:
    assert _refusal(root, "batch", "show", str(uuid4()))["code"] == "BATCH_NOT_FOUND"


def test_repin_after_an_additive_change_changes_nothing(root: Path, tmp_path: Path) -> None:
    name, batch = started_batch(root, tmp_path)
    ok(root, "schema", "apply", str(_schema(tmp_path, "wider", [SIGN, LANE])), "-p", name)
    assert payload(root, "batch", "show", batch)["schema_version"] == 2

    document = payload(root, "batch", "repin", batch)

    assert document["schema_version"] == 2


def test_repin_refuses_a_narrowing_until_allowed(root: Path, tmp_path: Path) -> None:
    name, batch = started_batch(root, tmp_path)
    ok(
        root,
        "schema",
        "apply",
        str(_schema(tmp_path, "narrow", [LANE])),
        "-p",
        name,
        "--allow-destructive",
    )

    refusal = _refusal(root, "batch", "repin", batch)
    assert refusal["code"] == "DESTRUCTIVE_SCHEMA_CHANGE"
    assert payload(root, "batch", "show", batch)["schema_version"] == 1

    assert payload(root, "batch", "repin", batch, "--allow-destructive")["schema_version"] == 2


def test_repin_of_a_draft_or_completed_batch_is_refused(root: Path, tmp_path: Path) -> None:
    _, draft = ingested_batch(root, tmp_path)
    assert _refusal(root, "batch", "repin", draft)["code"] == "INVALID_TRANSITION"


def test_repin_of_a_completed_batch_is_refused(tmp_path: Path) -> None:
    root = workspace(tmp_path)
    _, batch = completed_batch(root, tmp_path)
    assert _refusal(root, "batch", "repin", batch)["code"] == "INVALID_TRANSITION"


def test_add_and_remove_edit_a_draft_without_touching_assets(root: Path, tmp_path: Path) -> None:
    name, source = ingested_batch(root, tmp_path)
    ids = _asset_ids(root, source)
    draft = ok(root, "batch", "create", "-p", name, "--name", "d", "--asset", ids[0])

    added = payload(root, "batch", "add-assets", draft, "--asset", ids[0], "--asset", ids[1])
    assert (added["changed"], added["asset_count"]) == ([ids[1]], 2)

    removed = payload(root, "batch", "remove-assets", draft, "--asset", ids[0], "--asset", ids[5])
    assert (removed["changed"], removed["asset_count"]) == ([ids[0]], 1)

    assert len(_asset_ids(root, source)) == 6


def test_add_refuses_a_foreign_asset_and_writes_nothing(root: Path, tmp_path: Path) -> None:
    name, source = ingested_batch(root, tmp_path)
    ids = _asset_ids(root, source)
    draft = ok(root, "batch", "create", "-p", name, "--name", "d")
    foreign = _other_project_asset(root, tmp_path)

    refusal = _refusal(root, "batch", "add-assets", draft, "--asset", ids[0], "--asset", foreign)

    assert refusal["code"] == "ASSET_NOT_FOUND"
    assert payload(root, "batch", "show", draft)["asset_count"] == 0


def test_membership_is_closed_after_approval(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    one = _asset_ids(root, batch)[0]
    for verb in ("add-assets", "remove-assets"):
        assert _refusal(root, "batch", verb, batch, "--asset", one)["code"] == "BATCH_NOT_EDITABLE"


def test_delete_without_yes_cannot_ask_and_deletes_nothing(root: Path, tmp_path: Path) -> None:
    name, batch = ingested_batch(root, tmp_path)

    result = run(root, "batch", "delete", batch)

    assert result.exit_code != 0
    assert batch in ok(root, "batch", "list", "-p", name)


def test_delete_asks_and_a_yes_answer_deletes_the_batch_only(root: Path, tmp_path: Path) -> None:
    name, batch = ingested_batch(root, tmp_path)
    from tests.cli._flow import runner

    from visionset.cli.main import app

    answered = runner.invoke(app, ["batch", "delete", batch, "-w", str(root)], input="y\n")
    assert answered.exit_code == 0, answered.output
    assert batch not in ok(root, "batch", "list", "-p", name)
    assert ok(root, "project", "list")


def test_delete_yes_reports_a_receipt_and_keeps_the_assets(root: Path, tmp_path: Path) -> None:
    name, source = ingested_batch(root, tmp_path)
    ids = _asset_ids(root, source)
    other = ok(root, "batch", "create", "-p", name, "--name", "o", "--asset", ids[0])

    receipt = payload(root, "batch", "delete", source, "--yes")

    assert receipt["deleted"]["id"] == source
    assert _asset_ids(root, other) == [ids[0]]
    assert _refusal(root, "batch", "show", source)["code"] == "BATCH_NOT_FOUND"


def test_a_completed_batch_cannot_be_deleted_even_with_yes(tmp_path: Path) -> None:
    root = workspace(tmp_path)
    _, batch = completed_batch(root, tmp_path)

    assert _refusal(root, "batch", "delete", batch, "--yes")["code"] == "BATCH_IMMUTABLE"
    assert _refusal(root, "batch", "delete", batch)["code"] == "BATCH_IMMUTABLE"
    with WorkspaceService.open(root) as service:
        assert BatchService(service).list(next(iter(_projects(service)))) != []


def _projects(service: WorkspaceService) -> list:
    from visionset.kernel.services import ProjectService

    return [p.id for p in ProjectService(service).list()]


def test_assets_paginate_deterministically(root: Path, tmp_path: Path) -> None:
    _, batch = ingested_batch(root, tmp_path)
    everything = _asset_ids(root, batch)

    first = payload(root, "batch", "assets", batch, "--limit", "4")
    second = payload(root, "batch", "assets", batch, "--limit", "4", "--offset", "4")
    past = payload(root, "batch", "assets", batch, "--offset", "99")

    assert (first["total"], second["total"], past["total"]) == (6, 6, 6)
    assert [a["id"] for a in first["items"]] + [a["id"] for a in second["items"]] == everything
    assert past["items"] == []


def test_assets_sort_confidence_and_bad_bounds(root: Path, tmp_path: Path) -> None:
    _, batch = ingested_batch(root, tmp_path)
    by_confidence = payload(root, "batch", "assets", batch, "--sort", "confidence")
    assert [a["id"] for a in by_confidence["items"]] == _asset_ids(root, batch)
    assert run(root, "batch", "assets", batch, "--limit", "0").exit_code == 2
    assert run(root, "batch", "assets", batch, "--sort", "alphabetical").exit_code == 2


def test_job_show_reads_the_job_with_its_pin_and_counts(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    (job,) = jobs_of(root, batch)

    document = payload(root, "job", "show", job)

    assert document["id"] == job
    assert document["batch_id"] == batch
    assert (document["batch_state"], document["schema_version"]) == ("in_annotation", 1)
    assert document["progress"]["unannotated"] == 6
    assert "Schema version: 1" in ok(root, "job", "show", job)


def test_job_show_of_an_unknown_job_is_refused(root: Path) -> None:
    assert _refusal(root, "job", "show", str(uuid4()))["code"] == "JOB_NOT_FOUND"


def test_job_assign_sets_and_clears(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    (job,) = jobs_of(root, batch)

    assert payload(root, "job", "assign", job, "--assignee", "  ana ")["assignee"] == "ana"
    assert payload(root, "job", "show", job)["assignee"] == "ana"
    assert payload(root, "job", "assign", job, "--clear")["assignee"] is None


def test_job_assign_needs_exactly_one_of_name_or_clear(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    (job,) = jobs_of(root, batch)
    assert run(root, "job", "assign", job).exit_code == 2
    assert run(root, "job", "assign", job, "--assignee", "a", "--clear").exit_code == 2


def test_job_assign_is_legal_on_a_completed_batch(tmp_path: Path) -> None:
    root = workspace(tmp_path)
    _, batch = completed_batch(root, tmp_path)
    (job,) = jobs_of(root, batch)
    assert payload(root, "job", "assign", job, "--assignee", "ana")["assignee"] == "ana"
