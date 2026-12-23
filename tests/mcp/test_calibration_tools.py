"""`get_calibration`, `set_calibration`, `clear_calibration` — the agent's round trip."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.mcp._flow import call, error, ingested, payload


def _ids(named: str) -> tuple[str, str]:
    source = payload(call("list_sources", project=named))["items"][0]["id"]
    asset = payload(call("list_project_assets", project=named))["items"][0]["id"]
    return str(source), str(asset)


@pytest.fixture()
def rig(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[str, str, str]:
    named, _ = ingested(monkeypatch, tmp_path, count=1)
    return (named, *_ids(named))


@pytest.mark.parametrize("targets", [{}, {"source_id": "x", "asset_id": "y"}])
def test_exactly_one_target_is_required(rig: tuple[str, str, str], targets: Any) -> None:
    named, _, _ = rig
    assert error(call("get_calibration", project=named, **targets))["code"] == "VALIDATION_ERROR"


def test_a_source_of_another_project_reads_as_missing(rig: tuple[str, str, str]) -> None:
    named, source_id, _ = rig
    payload(call("create_project", name="elsewhere"))
    refused = error(call("get_calibration", project="elsewhere", source_id=source_id))
    assert refused["code"] == "SOURCE_NOT_FOUND"
