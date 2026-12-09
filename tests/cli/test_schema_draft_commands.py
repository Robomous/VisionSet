"""``visionset schema draft`` — the sitting you can put down."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.cli._flow import ok, payload, run, usage_error, workspace

from visionset.kernel.services import WORKSPACE_ENV_VAR


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    root = workspace(tmp_path)
    ok(root, "project", "create", "road-signs")
    return root


def _document(tmp_path: Path, classes: list[dict]) -> Path:
    path = tmp_path / "draft.json"
    path.write_text(json.dumps({"classes": classes}), encoding="utf-8")
    return path


def test_show_on_a_project_with_no_draft_is_a_coded_refusal(root: Path) -> None:
    result = run(root, "schema", "draft", "show", "-p", "road-signs")
    assert result.exit_code == 1
    assert "no curated schema draft" in result.stderr.lower()
    refused = run(root, "schema", "draft", "show", "-p", "road-signs", "--json")
    assert refused.exit_code == 1
    assert json.loads(refused.stdout)["error"]["code"] == "SCHEMA_DRAFT_NOT_FOUND"


def test_set_then_show_round_trips_a_half_typed_class(root: Path, tmp_path: Path) -> None:
    document = _document(tmp_path, [{"name": "car"}, {"name": ""}])
    assert ok(root, "schema", "draft", "set", str(document), "-p", "road-signs")
    body = payload(root, "schema", "draft", "show", "-p", "road-signs")
    assert body["revision"] == 1
    assert [c["name"] for c in body["classes"]] == ["car", ""]


def test_set_twice_advances_the_revision(root: Path, tmp_path: Path) -> None:
    document = _document(tmp_path, [{"name": "car"}])
    ok(root, "schema", "draft", "set", str(document), "-p", "road-signs")
    ok(root, "schema", "draft", "set", str(document), "-p", "road-signs", "--revision", "1")
    body = payload(root, "schema", "draft", "show", "-p", "road-signs")
    assert body["revision"] == 2


def test_a_bare_set_against_an_existing_draft_is_refused_and_names_the_revision(
    root: Path, tmp_path: Path
) -> None:
    # A writer that never read a revision has, by definition, not seen what it
    # is about to overwrite — the draft is shared with nobody attributed to it,
    # so a quiet overwrite here is exactly the client the refusal exists to stop.
    document = _document(tmp_path, [{"name": "car"}])
    ok(root, "schema", "draft", "set", str(document), "-p", "road-signs")
    result = run(root, "schema", "draft", "set", str(document), "-p", "road-signs")
    assert result.exit_code != 0
    assert "already has a curated schema draft at revision 1" in result.stderr
    assert "None" not in result.stderr


def test_publish_creates_the_version_and_clears_the_draft(root: Path, tmp_path: Path) -> None:
    document = _document(tmp_path, [{"name": "car", "geometries": ["bbox"]}])
    ok(root, "schema", "draft", "set", str(document), "-p", "road-signs")
    result = run(root, "schema", "draft", "publish", "-p", "road-signs", "--revision", "1")
    assert result.exit_code == 0, result.output
    assert result.stdout.strip().endswith("1")
    refused = run(root, "schema", "draft", "show", "-p", "road-signs")
    assert refused.exit_code == 1
    assert "has no curated schema draft" in refused.stderr.lower()


def test_publishing_an_unfinished_class_fails_and_names_it(root: Path, tmp_path: Path) -> None:
    document = _document(tmp_path, [{"name": ""}])
    ok(root, "schema", "draft", "set", str(document), "-p", "road-signs")
    result = run(root, "schema", "draft", "publish", "-p", "road-signs", "--revision", "1")
    assert result.exit_code != 0
    assert "classes.0" in result.stdout + result.stderr


def test_clear_removes_it(root: Path, tmp_path: Path) -> None:
    document = _document(tmp_path, [{"name": "car"}])
    ok(root, "schema", "draft", "set", str(document), "-p", "road-signs")
    assert ok(root, "schema", "draft", "clear", "-p", "road-signs") == ""
    refused = run(root, "schema", "draft", "show", "-p", "road-signs")
    assert refused.exit_code == 1
    assert "has no curated schema draft" in refused.stderr.lower()


def test_publish_without_a_revision_is_a_usage_error_and_publishes_nothing(
    root: Path, tmp_path: Path
) -> None:
    document = _document(tmp_path, [{"name": "car", "geometries": ["bbox"]}])
    ok(root, "schema", "draft", "set", str(document), "-p", "road-signs")
    result = run(root, "schema", "draft", "publish", "-p", "road-signs")
    assert result.exit_code == 2
    assert "--revision" in usage_error(result)
    assert payload(root, "schema", "list", "-p", "road-signs")["items"] == []
    assert payload(root, "schema", "draft", "show", "-p", "road-signs")["revision"] == 1


def test_publish_naming_a_stale_revision_is_refused_and_publishes_nothing(
    root: Path, tmp_path: Path
) -> None:
    document = _document(tmp_path, [{"name": "car", "geometries": ["bbox"]}])
    ok(root, "schema", "draft", "set", str(document), "-p", "road-signs")
    ok(root, "schema", "draft", "set", str(document), "-p", "road-signs", "--revision", "1")
    result = run(
        root, "schema", "draft", "publish", "-p", "road-signs", "--revision", "1", "--json"
    )
    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "STALE_WRITE"
    assert payload(root, "schema", "list", "-p", "road-signs")["items"] == []
    assert payload(root, "schema", "draft", "show", "-p", "road-signs")["revision"] == 2


def test_based_on_is_recorded_kept_when_omitted_and_cleared_explicitly(
    root: Path, tmp_path: Path
) -> None:
    document = _document(tmp_path, [{"name": "car"}])
    created = payload(
        root, "schema", "draft", "set", str(document), "-p", "road-signs", "--based-on", "3"
    )
    assert created["based_on"] == 3
    kept = payload(
        root, "schema", "draft", "set", str(document), "-p", "road-signs", "--revision", "1"
    )
    assert kept["based_on"] == 3
    assert payload(root, "schema", "draft", "show", "-p", "road-signs")["based_on"] == 3
    moved = payload(
        root,
        "schema",
        "draft",
        "set",
        str(document),
        "-p",
        "road-signs",
        "--revision",
        "2",
        "--based-on",
        "4",
    )
    assert moved["based_on"] == 4
    cleared = payload(
        root,
        "schema",
        "draft",
        "set",
        str(document),
        "-p",
        "road-signs",
        "--revision",
        "3",
        "--clear-based-on",
    )
    assert cleared["based_on"] is None


def test_based_on_and_its_clear_together_are_a_usage_error(root: Path, tmp_path: Path) -> None:
    document = _document(tmp_path, [{"name": "car"}])
    result = run(
        root,
        "schema",
        "draft",
        "set",
        str(document),
        "-p",
        "road-signs",
        "--based-on",
        "1",
        "--clear-based-on",
    )
    assert result.exit_code == 2
    assert "at most one of --based-on and --clear-based-on" in usage_error(result)
    shown = run(root, "schema", "draft", "show", "-p", "road-signs")
    assert "has no curated schema draft" in shown.stderr
