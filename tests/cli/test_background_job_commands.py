"""``visionset background-job``: the queue read, and the one file a job leaves copied out."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.cli._flow import ok, payload, run, usage_error, workspace
from tests.cli._rest import rest_get

from visionset.kernel.domain import BackgroundJobOutcome, BackgroundJobSpec, BackgroundJobState
from visionset.kernel.services import WorkspaceService

TYPE = "cli.test"


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


def _enqueue(root: Path, *, settle: BackgroundJobOutcome | None = None) -> str:
    with WorkspaceService.open(root) as service:
        queue = service.job_queue
        job = queue.enqueue(BackgroundJobSpec(type=TYPE, payload={}))
        if settle is not None:
            queue.claim("test", job_id=job.id)
            queue.finish(job.id, settle)
    return str(job.id)


def _succeeded(root: Path, archive: str | None) -> str:
    result: dict[str, Any] = {} if archive is None else {"archive": archive}
    return _enqueue(
        root, settle=BackgroundJobOutcome(state=BackgroundJobState.SUCCEEDED, result=result)
    )


def _refusal(root: Path, *argv: str, code: int = 1) -> str:
    result = run(root, *argv)
    assert result.exit_code == code, result.output
    return usage_error(result) if code == 2 else result.output


def test_list_is_newest_first_and_equals_the_rest_page(root: Path) -> None:
    first = _enqueue(root)
    second = _succeeded(root, "exports/a.zip")

    listed = payload(root, "background-job", "list")

    assert [row["id"] for row in listed["items"]] == [second, first]
    assert listed == rest_get(root, "/background-jobs")
    assert ok(root, "background-job", "list").splitlines()[0].split()[:3] == ["ID", "TYPE", "STATE"]


def test_list_narrows_by_state(root: Path) -> None:
    _enqueue(root)
    done = _succeeded(root, None)

    only = payload(root, "background-job", "list", "--state", "succeeded")

    assert [row["id"] for row in only["items"]] == [done]
    assert only == rest_get(root, "/background-jobs", state="succeeded")


def test_show_equals_the_rest_job_and_an_unknown_id_is_typed(root: Path) -> None:
    job = _succeeded(root, "exports/a.zip")

    assert payload(root, "background-job", "show", job) == rest_get(root, f"/background-jobs/{job}")
    refused = run(root, "background-job", "show", str(uuid4()), "--json")
    assert refused.exit_code == 1
    assert json.loads(refused.stdout)["error"]["code"] == "BACKGROUND_JOB_NOT_FOUND"


def test_artifact_copies_the_archive_and_refuses_to_overwrite(root: Path, tmp_path: Path) -> None:
    (root / "exports").mkdir()
    (root / "exports" / "out.zip").write_bytes(b"zip-bytes")
    job = _succeeded(root, "exports/out.zip")
    out = tmp_path / "copy.zip"

    assert ok(root, "background-job", "artifact", job, "--out", str(out)) == str(out)
    assert out.read_bytes() == b"zip-bytes"

    again = _refusal(root, "background-job", "artifact", job, "--out", str(out), code=2)
    assert "already exists" in again
    assert out.read_bytes() == b"zip-bytes"


def test_artifact_refuses_a_job_that_has_not_succeeded(root: Path, tmp_path: Path) -> None:
    queued = _enqueue(root)
    failed = _enqueue(
        root, settle=BackgroundJobOutcome(state=BackgroundJobState.FAILED, error="boom")
    )
    out = tmp_path / "never.zip"

    for job in (queued, failed):
        message = _refusal(root, "background-job", "artifact", job, "--out", str(out), code=2)
        assert "has produced no artifact" in message
    assert not out.exists()


def test_artifact_refuses_a_missing_or_unnamed_file(root: Path, tmp_path: Path) -> None:
    out = tmp_path / "never.zip"
    for job in (_succeeded(root, None), _succeeded(root, "exports/gone.zip")):
        _refusal(root, "background-job", "artifact", job, "--out", str(out), code=2)
    assert not out.exists()


def test_artifact_refuses_a_path_outside_the_workspace(root: Path, tmp_path: Path) -> None:
    (root.parent / "secret.zip").write_bytes(b"secret")
    out = tmp_path / "never.zip"

    for escape in ("../secret.zip", str(root.parent / "secret.zip")):
        job = _succeeded(root, escape)
        message = _refusal(root, "background-job", "artifact", job, "--out", str(out), code=2)
        assert "no longer on disk" in message
        assert str(root.parent) not in message
    assert not out.exists()


def test_artifact_of_an_unknown_job_is_typed(root: Path) -> None:
    result = run(root, "background-job", "artifact", str(UUID(int=7)), "--json")
    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "BACKGROUND_JOB_NOT_FOUND"
