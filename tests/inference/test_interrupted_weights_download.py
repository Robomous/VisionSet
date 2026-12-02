# usage: uv run pytest tests/inference/test_interrupted_weights_download.py
"""A download that dies half-way, and a snapshot left cut short, end in a workspace
that is valid: never a ready connection over bad weights, and one retry from ready."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.inference.test_integrity import (
    COMMIT,
    CONFIG,
    WEIGHTS,
    FakeHub,
    FakeSibling,
    _snapshot,
    git_oid_of,
    sha256_of,
)

from visionset.inference import check_integrity, fetch_weights, hub_cache_dir
from visionset.inference import integrity as integrity_module
from visionset.inference import weights as weights_module
from visionset.inference.digests import recorded_digests
from visionset.inference.hub_cache import digest_records_dir
from visionset.kernel.domain import (
    ConnectionSetupState,
    ConnectionType,
    DownloadSize,
    InferenceConnection,
)
from visionset.kernel.errors import LocalInferenceUnavailable, WeightsDamaged
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

MODEL = "acme/sam"
DATA = {"model.safetensors": WEIGHTS, "config.json": CONFIG}


class TransferringHub(FakeHub):
    """A hub whose ``snapshot_download`` writes the cache the way the library does.

    A file in flight sits in ``blobs/<digest>.incomplete`` and is renamed to
    ``blobs/<digest>`` only once whole; a snapshot link appears after that. A
    transfer that dies leaves the ``.incomplete`` file and no link.
    """

    def __init__(self) -> None:
        super().__init__(
            {
                "model.safetensors": FakeSibling("model.safetensors", WEIGHTS, lfs=True),
                "config.json": FakeSibling("config.json", CONFIG, lfs=False),
            }
        )
        self.interrupt: str | None = None
        self.transfers = 0

    def snapshot_download(self, *, repo_id: str, revision: str, cache_dir: str) -> str:
        root = Path(cache_dir)
        snapshot = _snapshot(root, repo_id, COMMIT)
        blobs = snapshot.parent.parent / "blobs"
        blobs.mkdir(parents=True, exist_ok=True)
        snapshot.mkdir(parents=True, exist_ok=True)
        for name, data in DATA.items():
            lfs = name == "model.safetensors"
            blob = blobs / (sha256_of(data) if lfs else git_oid_of(data))
            partial = blobs / f"{blob.name}.incomplete"
            link = snapshot / name
            if not blob.exists():
                if name == self.interrupt:
                    partial.write_bytes(data[: len(data) // 2])
                    raise ConnectionError("connection reset by peer")
                partial.unlink(missing_ok=True)
                blob.write_bytes(data)
                self.transfers += 1
            if not link.exists():
                link.symlink_to(blob)
        return str(snapshot)


@pytest.fixture()
def workspace(tmp_path: Path) -> Iterator[WorkspaceService]:
    made = WorkspaceService.init(tmp_path / "ws", name="interrupted")
    try:
        yield made
    finally:
        made.close()


@pytest.fixture()
def hub(monkeypatch: pytest.MonkeyPatch) -> TransferringHub:
    made = TransferringHub()
    monkeypatch.setattr(weights_module, "imported", lambda _name: made)
    monkeypatch.setattr(integrity_module, "imported", lambda _name: made)
    monkeypatch.setattr(weights_module, "family_of", lambda *_, **__: "sam2")
    monkeypatch.setattr(
        weights_module,
        "download_size",
        lambda model_id, model_revision: DownloadSize(
            model_id=model_id,
            model_revision=model_revision,
            total_bytes=len(WEIGHTS) + len(CONFIG),
            file_count=2,
        ),
    )
    return made


def a_connection(workspace: WorkspaceService) -> InferenceConnection:
    return InferenceConnectionService(workspace).create(
        "local-sam",
        connection_type=ConnectionType.LOCAL,
        model_id=MODEL,
        model_revision=COMMIT,
        device="cpu",
        precision="fp32",
    )


def state_of(workspace: WorkspaceService, connection: InferenceConnection) -> Any:
    return InferenceConnectionService(workspace).get(connection.id).setup_state


def blobs_of() -> Path:
    return hub_cache_dir() / "models--acme--sam" / "blobs"


def test_a_transfer_that_dies_leaves_the_connection_unset_and_nothing_recorded(
    workspace: WorkspaceService, hub: TransferringHub
) -> None:
    made = a_connection(workspace)
    hub.interrupt = "model.safetensors"

    with pytest.raises(LocalInferenceUnavailable, match="connection reset by peer"):
        fetch_weights(workspace, made.id)

    assert state_of(workspace, made) is ConnectionSetupState.NOT_SET_UP
    assert recorded_digests(digest_records_dir(), MODEL, COMMIT) is None


def test_the_next_attempt_replaces_the_partial_file_and_the_connection_is_sound(
    workspace: WorkspaceService, hub: TransferringHub
) -> None:
    made = a_connection(workspace)
    hub.interrupt = "model.safetensors"
    with pytest.raises(LocalInferenceUnavailable):
        fetch_weights(workspace, made.id)

    hub.interrupt = None
    ready = fetch_weights(workspace, made.id)

    assert ready.setup_state is ConnectionSetupState.READY
    assert (_snapshot(hub_cache_dir(), MODEL, COMMIT) / "model.safetensors").read_bytes() == WEIGHTS
    assert recorded_digests(digest_records_dir(), MODEL, COMMIT) is not None
    assert check_integrity(workspace, made.id).files_checked == 2


def test_a_snapshot_cut_short_is_purged_by_the_check_and_repaired_by_the_next_download(
    workspace: WorkspaceService, hub: TransferringHub
) -> None:
    made = a_connection(workspace)
    fetch_weights(workspace, made.id)
    weights_blob = blobs_of() / sha256_of(WEIGHTS)
    weights_blob.write_bytes(WEIGHTS[: len(WEIGHTS) // 2])

    with pytest.raises(WeightsDamaged, match="model.safetensors"):
        check_integrity(workspace, made.id)

    assert state_of(workspace, made) is ConnectionSetupState.NOT_SET_UP
    assert not weights_blob.exists()

    fetch_weights(workspace, made.id)

    assert weights_blob.read_bytes() == WEIGHTS
    assert state_of(workspace, made) is ConnectionSetupState.READY
    assert check_integrity(workspace, made.id).files_checked == 2


def test_a_second_workspace_reuses_the_cached_snapshot_without_a_transfer(
    workspace: WorkspaceService, hub: TransferringHub, tmp_path: Path
) -> None:
    first = a_connection(workspace)
    fetch_weights(workspace, first.id)
    assert hub.transfers == 2

    with WorkspaceService.init(tmp_path / "other", name="other") as other:
        second = a_connection(other)
        ready = fetch_weights(other, second.id)
        assert ready.setup_state is ConnectionSetupState.READY
        assert check_integrity(other, second.id).files_checked == 2

    assert hub.transfers == 2, "the second workspace fetched weights the cache already held"
    for root in (workspace.root, tmp_path / "other"):
        assert not (root / "models").exists()
