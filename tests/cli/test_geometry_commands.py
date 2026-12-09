"""``visionset geometry list``: the shapes this build can annotate, as REST lists them."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.cli._flow import runner, workspace
from tests.cli._rest import rest_get

from visionset.cli.main import app
from visionset.kernel.domain import IMPLEMENTED_GEOMETRIES


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


def _list(*argv: str) -> str:
    result = runner.invoke(app, ["geometry", "list", *argv])
    assert result.exit_code == 0, result.output
    return result.stdout


def test_the_json_is_the_rest_page(root: Path) -> None:
    listed = json.loads(_list("--json"))

    assert listed == rest_get(root, "/geometries")
    assert [row["name"] for row in listed["items"]] == sorted(
        g.value for g in IMPLEMENTED_GEOMETRIES
    )


def test_the_table_names_each_geometry(root: Path) -> None:
    header, *rows = _list().splitlines()

    assert header.split() == ["NAME"]
    assert [row.strip() for row in rows] == sorted(g.value for g in IMPLEMENTED_GEOMETRIES)
