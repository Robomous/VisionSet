"""The draft as an agent meets it: compose over several calls, publish once."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.mcp import _flow

from visionset.kernel.errors import SchemaDraftNotFound, StaleWrite
from visionset.mcp import schemas


@pytest.fixture
def project(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> str:
    """A workspace with one project in it. Returns the project name."""
    return _flow.project(monkeypatch, tmp_path)


def test_a_project_with_no_draft_is_refused_with_a_typed_error(project) -> None:
    with pytest.raises(SchemaDraftNotFound):
        schemas.get_schema_draft(project)


def test_set_then_get_round_trips(project) -> None:
    saved = schemas.set_schema_draft(project, classes=[{"name": "car"}])
    assert saved["revision"] == 1
    read = schemas.get_schema_draft(project)
    assert [c["name"] for c in read["classes"]] == ["car"]


def test_an_expired_revision_is_refused(project) -> None:
    schemas.set_schema_draft(project, classes=[{"name": "car"}])
    with pytest.raises(StaleWrite):
        schemas.set_schema_draft(project, classes=[{"name": "lane"}], revision=99)


def test_publish_creates_the_version_and_clears_the_draft(project) -> None:
    saved = schemas.set_schema_draft(
        project, classes=[{"name": "car", "geometries": ["bbox"]}], note="first"
    )
    published = schemas.publish_schema_draft(project, revision=saved["revision"])
    assert published["published"]["version"] == 1
    assert published["published"]["provenance"] == "curated"
    with pytest.raises(SchemaDraftNotFound):
        schemas.get_schema_draft(project)


def test_clear_removes_it(project) -> None:
    schemas.set_schema_draft(project, classes=[{"name": "car"}])
    schemas.clear_schema_draft(project)
    with pytest.raises(SchemaDraftNotFound):
        schemas.get_schema_draft(project)


def test_publish_naming_a_stale_revision_is_refused_and_publishes_nothing(project) -> None:
    car = [{"name": "car", "geometries": ["bbox"]}]
    _flow.call("set_schema_draft", project=project, classes=car)
    _flow.call("set_schema_draft", project=project, classes=car, revision=1)
    result = _flow.call("publish_schema_draft", project=project, revision=1)
    assert not result.is_error
    assert result.structured_content["error"]["code"] == "STALE_WRITE"
    assert schemas.get_schema_draft(project)["revision"] == 2


def test_publish_without_a_revision_is_refused_by_the_input_schema(project) -> None:
    schemas.set_schema_draft(project, classes=[{"name": "car", "geometries": ["bbox"]}])
    assert _flow.call("publish_schema_draft", project=project).is_error
    assert schemas.get_schema_draft(project)["revision"] == 1


@pytest.mark.parametrize("value", ["true", 1])
def test_publish_refuses_an_allow_destructive_that_is_not_a_boolean(project, value) -> None:
    schemas.set_schema_draft(project, classes=[{"name": "car", "geometries": ["bbox"]}])
    result = _flow.call(
        "publish_schema_draft", project=project, revision=1, allow_destructive=value
    )
    assert result.is_error
    assert schemas.get_schema_draft(project)["revision"] == 1


def test_based_on_is_recorded_kept_when_omitted_and_cleared_explicitly(project) -> None:
    created = _flow.call("set_schema_draft", project=project, classes=[], based_on=3)
    assert created.structured_content["based_on"] == 3
    kept = _flow.call("set_schema_draft", project=project, classes=[], revision=1)
    assert kept.structured_content["based_on"] == 3
    assert schemas.get_schema_draft(project)["based_on"] == 3
    nulled = _flow.call("set_schema_draft", project=project, classes=[], revision=2, based_on=None)
    assert nulled.structured_content["based_on"] == 3
    cleared = _flow.call(
        "set_schema_draft", project=project, classes=[], revision=3, clear_based_on=True
    )
    assert cleared.structured_content["based_on"] is None


def test_based_on_and_its_clear_together_are_refused(project) -> None:
    result = _flow.call(
        "set_schema_draft", project=project, classes=[], based_on=1, clear_based_on=True
    )
    assert not result.is_error
    assert result.structured_content["error"]["code"] == "VALIDATION_ERROR"
    with pytest.raises(SchemaDraftNotFound):
        schemas.get_schema_draft(project)
