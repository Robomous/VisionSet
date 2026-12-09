"""A refused write starts nothing: the MCP auto-start rides inside the write's transaction."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.mcp._flow import BBOX, call, error, ingested, open_batch, payload
from tests.mcp.test_job_tools import _seeded_correction
from tests.mcp.test_proposal_tools import CLASSES, _first_asset, _multi_task_connection

from visionset.kernel.domain import AssetProgress
from visionset.kernel.services import JobService, WorkspaceService


def _pending(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[str, str]:
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    return job_id, asset_id


def _state(job_id: str) -> str:
    return str(payload(call("get_job", job_id=job_id))["state"])


def _label(asset_id: str, label_class: str = "sign") -> dict[str, Any]:
    return {
        "asset_id": asset_id,
        "label_class": label_class,
        "geometry": BBOX,
        "provenance": "human",
    }


def _refused(result: Any, code: str) -> None:
    envelope = error(result)
    assert envelope["code"] == code, envelope
    assert "job_started" not in envelope


def _mark_unseen(tmp_path: Path, job_id: str, asset_id: str, *steps: AssetProgress) -> None:
    """Move an asset through the kernel directly, which starts no job."""
    workspace = WorkspaceService.open(tmp_path / "ws")
    try:
        for step in steps:
            JobService(workspace).mark(UUID(job_id), UUID(asset_id), step)
    finally:
        workspace.close()


def test_add_annotations_refused_for_a_bad_label_leaves_the_job_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, asset_id = _pending(monkeypatch, tmp_path)
    _refused(
        call("add_annotations", job_id=job_id, annotations=[_label(asset_id, "nope")]),
        "LABEL_CLASS_NOT_IN_SCHEMA",
    )
    assert _state(job_id) == "pending"


def test_add_annotations_on_an_accepted_asset_stays_refused_and_starts_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, asset_id = _pending(monkeypatch, tmp_path)
    _mark_unseen(
        tmp_path,
        job_id,
        asset_id,
        AssetProgress.ANNOTATED,
        AssetProgress.REVIEW_PENDING,
        AssetProgress.ACCEPTED,
    )
    _refused(
        call("add_annotations", job_id=job_id, annotations=[_label(asset_id)]),
        "ASSET_NOT_WRITABLE",
    )
    assert _state(job_id) == "pending"


def test_update_annotations_naming_no_stored_annotation_leaves_the_job_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, _ = _seeded_correction(monkeypatch, tmp_path)
    edit = {"id": str(uuid4()), "label_class": "sign", "geometry": BBOX, "provenance": "human"}
    _refused(
        call("update_annotations", job_id=job_id, annotations=[edit]),
        "ANNOTATION_NOT_FOUND",
    )
    assert _state(job_id) == "pending"


def test_delete_annotations_naming_no_stored_annotation_leaves_the_job_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, _ = _seeded_correction(monkeypatch, tmp_path)
    _refused(
        call("delete_annotations", job_id=job_id, annotation_ids=[str(uuid4())]),
        "ANNOTATION_NOT_FOUND",
    )
    assert _state(job_id) == "pending"


def test_set_asset_progress_refused_leaves_the_job_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, asset_id = _pending(monkeypatch, tmp_path)
    _refused(
        call("set_asset_progress", job_id=job_id, asset_id=asset_id, progress="accepted"),
        "INVALID_TRANSITION",
    )
    _refused(
        call("set_asset_progress", job_id=job_id, asset_id=str(uuid4()), progress="skipped"),
        "ASSET_NOT_IN_JOB",
    )
    assert _state(job_id) == "pending"


def test_set_asset_progress_to_the_state_already_held_starts_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, asset_id = _pending(monkeypatch, tmp_path)
    _mark_unseen(tmp_path, job_id, asset_id, AssetProgress.SKIPPED)
    marked = payload(
        call("set_asset_progress", job_id=job_id, asset_id=asset_id, progress="skipped")
    )
    assert marked["job_started"] is False
    assert _state(job_id) == "pending"


def test_complete_job_refused_as_unsettled_leaves_the_job_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job_id, _ = _pending(monkeypatch, tmp_path)
    _refused(call("complete_job", job_id=job_id), "JOB_NOT_COMPLETE")
    assert _state(job_id) == "pending"


def test_confirm_pre_labeled_in_a_batch_nobody_opened_starts_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id = ingested(monkeypatch, tmp_path, count=1)
    job_id = payload(call("approve_batch", batch_id=batch_id))["jobs"][0]["id"]
    _refused(call("confirm_pre_labeled", job_id=job_id), "BATCH_NOT_IN_ANNOTATION")
    assert _state(job_id) == "pending"


def test_accept_proposals_refused_leaves_the_job_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, classes=CLASSES)
    connection = _multi_task_connection()
    asset_id = _first_asset(batch_id)
    proposed = payload(
        call("propose_annotations", job_id=job_id, asset_id=asset_id, connection=connection)
    )
    _mark_unseen(tmp_path, job_id, asset_id, AssetProgress.SKIPPED)

    _refused(
        call(
            "accept_proposals",
            job_id=job_id,
            origin=proposed["origin"],
            proposals=proposed["proposals"],
        ),
        "ASSET_NOT_WRITABLE",
    )
    assert _state(job_id) == "pending"
