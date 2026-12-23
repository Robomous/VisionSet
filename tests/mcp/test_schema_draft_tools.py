"""The draft as an agent meets it: compose over several calls, publish once."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.mcp import _flow

from visionset.kernel.errors import SchemaDraftNotFound
from visionset.mcp import schemas


@pytest.fixture
def project(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> str:
    """A workspace with one project in it. Returns the project name."""
    return _flow.project(monkeypatch, tmp_path)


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


def test_based_on_and_its_clear_together_are_refused(project) -> None:
    result = _flow.call(
        "set_schema_draft", project=project, classes=[], based_on=1, clear_based_on=True
    )
    assert not result.is_error
    assert result.structured_content["error"]["code"] == "VALIDATION_ERROR"
    with pytest.raises(SchemaDraftNotFound):
        schemas.get_schema_draft(project)
