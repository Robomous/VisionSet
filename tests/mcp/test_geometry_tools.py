"""`list_geometries` answers the same page the REST listing does."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.mcp._flow import call, payload, workspace

from visionset.kernel.domain import IMPLEMENTED_GEOMETRIES
from visionset.server.models import GeometryOut, GeometryPage


def test_the_listing_equals_the_rest_page(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    workspace(monkeypatch, tmp_path)
    rows = [GeometryOut(name=g) for g in sorted(IMPLEMENTED_GEOMETRIES)]
    rest = GeometryPage(items=rows, total=len(rows)).model_dump(mode="json")
    assert payload(call("list_geometries")) == rest
