"""One folder of refused files reads the same through the CLI, REST and MCP.

A per-file refusal is a line in the run's report rather than an error response, so the
report's kind is the code a client branches on. Every surface reports the same name, kind
and reason for each file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import payload as cli_payload
from tests.cli._flow import project as cli_project
from tests.cli._flow import workspace as cli_workspace
from tests.fixtures.media import (
    write_empty_file,
    write_image,
    write_truncated_image,
    write_unsupported_file,
)
from tests.mcp._flow import call
from tests.mcp._flow import payload as mcp_payload
from tests.mcp._flow import project as mcp_project
from tests.server._api import api_client
from tests.server._jobs import InlineDispatcher

PROJECT = "road-signs"

Report = list[tuple[str, str, str]]


def _report(failures: list[dict[str, Any]]) -> Report:
    return sorted((Path(f["name"]).name, f["kind"], f["reason"]) for f in failures)


def through_cli(tmp_path: Path, folder: Path) -> Report:
    root = cli_workspace(tmp_path / "cli")
    cli_project(root, PROJECT)
    return _report(cli_payload(root, "ingest", str(folder), "-p", PROJECT)["failures"])


def through_rest(tmp_path: Path, folder: Path) -> Report:
    runner = InlineDispatcher()
    with api_client(tmp_path / "rest" / "ws", dispatcher=runner) as client:
        project_id = client.post("/projects", json={"name": PROJECT}).json()["id"]
        parts = [
            ("files", (path.name, path.read_bytes(), "application/octet-stream"))
            for path in sorted(folder.iterdir())
        ]
        source = client.post(f"/projects/{project_id}/sources/images", files=parts)
        assert source.status_code == 201, source.text
        job = client.post(f"/sources/{source.json()['id']}/ingest-jobs")
        assert job.status_code == 202, job.text
        runner.wait()
        polled = client.get(f"/ingest-jobs/{job.json()['id']}").json()
    assert polled["state"] == "completed"
    return _report(polled["failures"])


def through_mcp(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, folder: Path) -> Report:
    home = tmp_path / "mcp"
    home.mkdir()
    mcp_project(monkeypatch, home, name=PROJECT)
    return _report(mcp_payload(call("ingest", project=PROJECT, path=str(folder)))["failures"])


def test_every_surface_reports_the_same_refusals(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    folder = tmp_path / "incoming"
    write_image(folder / "good.png")
    write_truncated_image(folder / "corrupt.png", at="half")
    write_empty_file(folder / "empty.jpg")
    write_unsupported_file(folder / "notes.txt")

    cli = through_cli(tmp_path, folder)
    rest = through_rest(tmp_path, folder)
    mcp = through_mcp(monkeypatch, tmp_path, folder)

    assert [(name, kind) for name, kind, _ in cli] == [
        ("corrupt.png", "corrupt"),
        ("empty.jpg", "unsupported"),
        ("notes.txt", "unsupported"),
    ]
    assert rest == cli
    assert mcp == cli
