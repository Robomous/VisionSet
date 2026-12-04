"""What the installed wheel refuses, and what it lets a caller ask for.

Three claims, each from `docs/content/` and each against a live `visionset server` or the
console script, from a directory that is not the repository:

- **REST auth** (`auth.md`): a protected route answers 401 `UNAUTHORIZED` without a bearer
  token or with one that is wrong or revoked, and 200 with the token `visionset token create`
  printed. `/health` stays public.
- **Import consent** (`import.md`): a dataset that would drop a label is refused with
  `IMPORT_NOT_CONSENTED` until the caller names the kind, by the CLI. REST offers no import
  (`import_dataset` on `rest` in `NOT_OFFERED`, `tests/surfaces/test_cross_surface_parity.py`),
  so there is nothing to compare there.
- **Cancellation** (`background-jobs.md`): an ingest run still queued behind a running one is
  cancelled outright by `POST /background-jobs/{id}/cancel`. MCP and the CLI offer no cancel.
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from tests.fixtures.coco_source import write_coco_source
from tests.fixtures.media import write_image
from tests.packaging._wheel import clean_env, console_script, wheel_path
from tests.packaging.test_installed_parity import issue_token
from tests.packaging.test_wheel import _free_port, _serving

wheel_path()

BUSY_IMAGES = 400


def _cli(installed: Path, cwd: Path, *argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(console_script(installed)), *argv],
        cwd=cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )


def _init(installed: Path, cwd: Path, root: Path) -> Path:
    result = _cli(installed, cwd, "init", str(root))
    assert result.returncode == 0, result.stderr
    return root


@pytest.fixture(scope="module")
def served(
    installed: Path, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[tuple[str, Path, Path]]:
    base = tmp_path_factory.mktemp("served")
    cwd = base / "elsewhere"
    cwd.mkdir()
    workspace = _init(installed, cwd, base / "ws")
    with _serving(installed, workspace, _free_port(), cwd) as url:
        yield url, workspace, cwd


def test_rest_refuses_a_missing_wrong_or_revoked_token_and_accepts_the_issued_one(
    installed: Path, served: tuple[str, Path, Path]
) -> None:
    url, workspace, cwd = served
    secret = issue_token(installed, cwd, workspace, "auth-flow")

    with httpx.Client(base_url=url, timeout=30) as client:
        assert client.get("/health").status_code == 200
        for headers in ({}, {"Authorization": "Bearer not-a-real-token"}):
            refused = client.get("/projects", headers=headers)
            assert refused.status_code == 401, headers
            assert refused.json()["code"] == "UNAUTHORIZED"
            assert refused.headers["www-authenticate"] == "Bearer"

        bearer = {"Authorization": f"Bearer {secret}"}
        assert client.get("/projects", headers=bearer).status_code == 200

        revoked = _cli(
            installed, cwd, "token", "revoke", "auth-flow", "--yes", "--workspace", str(workspace)
        )
        assert revoked.returncode == 0, revoked.stderr
        assert client.get("/projects", headers=bearer).status_code == 401


def test_a_lossy_import_is_refused_without_consent_and_accepted_with_it(
    installed: Path, foreign_cwd: Path, tmp_path: Path
) -> None:
    workspace = _init(installed, foreign_cwd, tmp_path / "ws")
    dataset = write_coco_source(tmp_path / "coco", lossy=True)
    common = ["--project", "road-signs", "--workspace", str(workspace), "--json"]
    created = _cli(installed, foreign_cwd, "project", "create", "road-signs", *common[2:])
    assert created.returncode == 0, created.stderr

    refused = _cli(installed, foreign_cwd, "import", "coco", str(dataset), *common)
    assert refused.returncode == 1
    assert '"IMPORT_NOT_CONSENTED"' in refused.stdout

    wrong_kind = _cli(
        installed, foreign_cwd, "import", "coco", str(dataset), "--consent-lossy", "image", *common
    )
    assert wrong_kind.returncode == 1
    assert '"IMPORT_NOT_CONSENTED"' in wrong_kind.stdout

    accepted = _cli(
        installed, foreign_cwd, "import", "coco", str(dataset), "--consent-lossy", "label", *common
    )
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
    assert list(foreign_cwd.iterdir()) == []


def _upload(client: httpx.Client, project_id: str, folder: Path) -> str:
    parts = [
        ("files", (path.name, path.read_bytes(), "application/octet-stream"))
        for path in sorted(folder.iterdir())
    ]
    response = client.post(f"/projects/{project_id}/sources/images", files=parts)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _launch(client: httpx.Client, source_id: str) -> dict[str, Any]:
    response = client.post(f"/sources/{source_id}/ingest-jobs", json={})
    assert response.status_code == 202, response.text
    return dict(response.json())


def _cancel_when_not_busy(client: httpx.Client, job_id: str, within: float = 60) -> httpx.Response:
    """Cancel writes the workspace, so a running ingest may answer WORKSPACE_BUSY (503): retry."""
    deadline = time.monotonic() + within
    while True:
        response = client.post(f"/background-jobs/{job_id}/cancel")
        if response.status_code != 503:
            return response
        assert response.json()["error"]["code"] == "WORKSPACE_BUSY", response.text
        remaining = deadline - time.monotonic()
        assert remaining > 0, f"cancel was still WORKSPACE_BUSY after {within}s"
        time.sleep(min(float(response.headers.get("Retry-After", 1)), remaining))


def test_a_job_queued_behind_a_running_one_is_cancelled_over_rest(
    installed: Path, served: tuple[str, Path, Path], tmp_path: Path
) -> None:
    """One worker runs one job, so the second launch is queued while the first is busy."""
    url, workspace, cwd = served
    secret = issue_token(installed, cwd, workspace, "cancel-flow")
    busy = tmp_path / "busy"
    for index in range(BUSY_IMAGES):
        write_image(busy / f"busy-{index}.png", seed=index)
    small = tmp_path / "small"
    write_image(small / "only.png", seed=10_000)

    with httpx.Client(
        base_url=url, headers={"Authorization": f"Bearer {secret}"}, timeout=60
    ) as client:
        project = client.post("/projects", json={"name": "cancel-me"}).json()["id"]
        first = _launch(client, _upload(client, project, busy))
        second = _launch(client, _upload(client, project, small))

        queued = client.get("/background-jobs", params={"state": "queued"}).json()["items"]
        (waiting,) = [job for job in queued if job["type"] == "ingest.resume"]
        cancelled = _cancel_when_not_busy(client, waiting["id"])
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["state"] == "cancelled"

        deadline = time.monotonic() + 120
        while client.get(f"/ingest-jobs/{first['id']}").json()["state"] != "completed":
            assert time.monotonic() < deadline
            time.sleep(0.2)
        assert client.get(f"/background-jobs/{waiting['id']}").json()["state"] == "cancelled"
        assert client.get(f"/ingest-jobs/{second['id']}").json()["state"] != "completed"
