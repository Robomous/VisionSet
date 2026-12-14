"""A new local connection is born ready when its pinned snapshot is already cached.

Each case lays a genuine cache layout into the test's own isolated cache (the root
conftest's ``hub_cache``) and runs the real library with the network online, its
sockets refused and its transfer function replaced by a failure, so a set-up that
reached for the network or moved a byte fails rather than passes.
"""

from __future__ import annotations

import importlib
import json
import socket
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import payload
from tests.cli._flow import workspace as cli_workspace
from tests.fixtures.local_inference import require_local_inference
from tests.mcp._flow import workspace as mcp_workspace
from tests.server._api import api_client

from visionset.inference import CachedSnapshotSetUp, known_sizes, weights_cache_of
from visionset.inference.digests import Digest, PublishedDigest, record_digests
from visionset.inference.hub_cache import digest_records_dir
from visionset.inference.snapshot_guard import record_damage, snapshot_lock
from visionset.kernel.domain import (
    ConnectionAction,
    ConnectionSetupState,
    ConnectionType,
    InferenceConnection,
    Precision,
    WeightsAvailability,
    WeightsCache,
    connection_actions,
)
from visionset.kernel.errors import LocalInferenceUnavailable
from visionset.kernel.services import InferenceConnectionService, WorkspaceService
from visionset.mcp import inference as mcp_inference

MODEL = "acme/segmenter"
COMMIT = "a" * 40
CONFIG = json.dumps({"model_type": "sam2"}).encode()
WEIGHTS = b"\0" * 4096


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Refuse every connection, and fail even where the caller swallowed the refusal."""
    require_local_inference()
    attempts: list[object] = []

    def _refused(*args: object, **__: object) -> Any:
        attempts.append(args)
        raise AssertionError("creating a connection reached for the network")

    monkeypatch.setattr(socket.socket, "connect", _refused)
    monkeypatch.setattr(socket, "create_connection", _refused)
    monkeypatch.setattr(
        importlib.import_module("huggingface_hub.file_download"),
        "_download_to_tmp_and_move",
        _refused,
    )
    known_sizes().clear()
    yield
    assert attempts == []


def repository(cache: Path) -> Path:
    return cache / "models--acme--segmenter"


def write_tree(cache: Path) -> None:
    trees = repository(cache) / "trees"
    trees.mkdir(parents=True, exist_ok=True)
    files = {"config.json": len(CONFIG), "model.safetensors": len(WEIGHTS)}
    listing = {name: {"size": size, "blob_id": "0" * 40} for name, size in files.items()}
    (trees / f"{COMMIT}.json").write_text(json.dumps({"format_version": 1, "files": listing}))


def write_file(cache: Path, name: str, content: bytes) -> None:
    blob = repository(cache) / "blobs" / f"{name.replace('.', '-')}-blob"
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(content)
    link = repository(cache) / "snapshots" / COMMIT / name
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(blob)


def complete(cache: Path) -> None:
    write_tree(cache)
    write_file(cache, "config.json", CONFIG)
    write_file(cache, "model.safetensors", WEIGHTS)


def created(
    workspace: WorkspaceService,
    name: str = "local",
    *,
    revision: str = COMMIT,
    provider_id: str | None = None,
) -> InferenceConnection:
    return InferenceConnectionService(workspace).create(
        name,
        connection_type=ConnectionType.LOCAL,
        model_id=MODEL,
        model_revision=revision,
        device="cpu",
        precision="fp32",
        provider_id=provider_id,
        set_up=CachedSnapshotSetUp(workspace),
    )


def test_a_complete_snapshot_is_set_up_at_creation_with_no_network(
    tmp_path: Path, hub_cache: Path
) -> None:
    complete(hub_cache)
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        made = created(workspace)
        stored = InferenceConnectionService(workspace).get(made.id)
    assert made.setup_state is stored.setup_state is ConnectionSetupState.READY
    assert (stored.model_id, stored.model_revision, stored.model_family) == (MODEL, COMMIT, "sam2")
    assert weights_cache_of(stored).status is WeightsAvailability.AVAILABLE  # type: ignore[union-attr]


def test_a_snapshot_proven_complete_by_recorded_digests_alone_asks_no_hub(
    tmp_path: Path, hub_cache: Path
) -> None:
    write_file(hub_cache, "config.json", CONFIG)
    write_file(hub_cache, "model.safetensors", WEIGHTS)
    record_digests(
        digest_records_dir(),
        MODEL,
        COMMIT,
        (
            PublishedDigest("config.json", Digest.GIT_OID, "0" * 40),
            PublishedDigest("model.safetensors", Digest.SHA256, "0" * 64),
        ),
    )
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        assert created(workspace).setup_state is ConnectionSetupState.READY


def test_the_same_complete_snapshot_is_set_up_on_an_offline_machine(
    tmp_path: Path, hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        importlib.import_module("huggingface_hub.constants"), "HF_HUB_OFFLINE", True
    )
    complete(hub_cache)
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        assert created(workspace).setup_state is ConnectionSetupState.READY


def test_two_workspaces_sharing_one_cache_are_both_born_ready(
    tmp_path: Path, hub_cache: Path
) -> None:
    complete(hub_cache)
    for root in (tmp_path / "first", tmp_path / "second"):
        with WorkspaceService.init(root, name=root.name) as workspace:
            assert created(workspace).setup_state is ConnectionSetupState.READY
    assert not (tmp_path / "first" / "models").exists()
    assert sorted(p.name for p in (repository(hub_cache) / "blobs").iterdir()) == [
        "config-json-blob",
        "model-safetensors-blob",
    ]


def partial(cache: Path) -> None:
    write_tree(cache)
    write_file(cache, "config.json", CONFIG)


def unverified(cache: Path) -> None:
    write_file(cache, "config.json", CONFIG)
    write_file(cache, "model.safetensors", WEIGHTS)


def damaged(cache: Path) -> None:
    complete(cache)
    record_damage(MODEL, COMMIT, (PublishedDigest("model.safetensors", Digest.SHA256, "f" * 64),))


def missing(cache: Path) -> None:
    return None


@pytest.mark.parametrize("offline", [False, True], ids=["online", "offline"])
@pytest.mark.parametrize(
    ("lay_down", "status"),
    [
        (missing, WeightsAvailability.MISSING),
        (partial, WeightsAvailability.INCOMPLETE),
        (unverified, WeightsAvailability.UNVERIFIED),
        (damaged, WeightsAvailability.DAMAGED),
    ],
    ids=["missing", "partial", "unverified", "damaged"],
)
def test_anything_short_of_available_is_born_not_set_up_and_still_downloadable(
    tmp_path: Path,
    hub_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    lay_down: Any,
    status: WeightsAvailability,
    offline: bool,
) -> None:
    monkeypatch.setattr(
        importlib.import_module("huggingface_hub.constants"), "HF_HUB_OFFLINE", offline
    )
    lay_down(hub_cache)
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        made = created(workspace)
    assert made.setup_state is ConnectionSetupState.NOT_SET_UP
    assert ConnectionAction.DOWNLOAD_WEIGHTS in connection_actions(
        made.setup_state, connection_type=made.connection_type
    )
    assert weights_cache_of(made).status is status  # type: ignore[union-attr]


def test_a_snapshot_another_operation_holds_is_not_waited_for(
    tmp_path: Path, hub_cache: Path
) -> None:
    complete(hub_cache)
    made: list[InferenceConnection] = []
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        with snapshot_lock(MODEL, COMMIT):
            creating = threading.Thread(target=lambda: made.append(created(workspace)))
            creating.start()
            creating.join(timeout=10)
            waited = creating.is_alive()
        creating.join()
    assert not waited, "creation waited on a snapshot lock another operation held"
    assert made[0].setup_state is ConnectionSetupState.NOT_SET_UP


def test_a_model_served_by_the_stand_in_driver_is_never_born_ready(
    tmp_path: Path, hub_cache: Path
) -> None:
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        made = created(workspace, provider_id="stub")
    assert made.setup_state is ConnectionSetupState.NOT_SET_UP


@pytest.mark.parametrize("revision", ["dev", "v1.0", "refs/pr/3"])
def test_a_revision_that_is_not_a_commit_keeps_the_explicit_download(
    tmp_path: Path, hub_cache: Path, revision: str
) -> None:
    complete(hub_cache)
    ref = repository(hub_cache) / "refs" / revision
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text(COMMIT)
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        made = created(workspace, revision=revision)
    assert made.setup_state is ConnectionSetupState.NOT_SET_UP


def test_without_a_cache_to_ask_a_local_connection_is_born_not_set_up(
    tmp_path: Path, hub_cache: Path
) -> None:
    complete(hub_cache)
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        made = InferenceConnectionService(workspace).create(
            "local",
            connection_type=ConnectionType.LOCAL,
            model_id=MODEL,
            model_revision=COMMIT,
            device="cpu",
            precision="fp32",
        )
    assert made.setup_state is ConnectionSetupState.NOT_SET_UP


class Refusing:
    def __init__(self, status: WeightsAvailability) -> None:
        self.status = status
        self.asked = 0

    def cached(self, connection: InferenceConnection) -> WeightsCache | None:
        return WeightsCache(status=self.status)

    def set_up_offline(self, connection: InferenceConnection) -> InferenceConnection:
        self.asked += 1
        raise LocalInferenceUnavailable("refused")


class Broken:
    def __init__(self, *, reading: bool) -> None:
        self.reading = reading

    def cached(self, connection: InferenceConnection) -> WeightsCache | None:
        if self.reading:
            raise OSError("the cache could not be read")
        return WeightsCache(status=WeightsAvailability.AVAILABLE)

    def set_up_offline(self, connection: InferenceConnection) -> InferenceConnection:
        raise RuntimeError("an unexpected failure")


@pytest.mark.parametrize("reading", [True, False], ids=["reading", "setting-up"])
def test_an_unexpected_failure_after_the_row_is_written_still_creates_it(
    tmp_path: Path, reading: bool
) -> None:
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        connections = InferenceConnectionService(workspace)
        made = connections.create(
            "local",
            connection_type=ConnectionType.LOCAL,
            model_id=MODEL,
            model_revision=COMMIT,
            device="cpu",
            precision="fp32",
            set_up=Broken(reading=reading),
        )
        assert [one.id for one in connections.list()] == [made.id]
    assert made.setup_state is ConnectionSetupState.NOT_SET_UP


def test_the_kernel_asks_only_for_an_available_snapshot_and_survives_a_refusal(
    tmp_path: Path,
) -> None:
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        connections = InferenceConnectionService(workspace)
        for index, status in enumerate(WeightsAvailability):
            set_up = Refusing(status)
            made = connections.create(
                f"local-{index}",
                connection_type=ConnectionType.LOCAL,
                model_id=MODEL,
                model_revision=COMMIT,
                device="cpu",
                precision="fp32",
                set_up=set_up,
            )
            assert made.setup_state is ConnectionSetupState.NOT_SET_UP
            assert set_up.asked == (status is WeightsAvailability.AVAILABLE)
        endpoint = Refusing(WeightsAvailability.AVAILABLE)
        connections.create(
            "remote",
            connection_type=ConnectionType.HTTP,
            model_id=MODEL,
            model_revision=COMMIT,
            endpoint_url="https://example.invalid/predict",
            set_up=endpoint,
        )
        assert endpoint.asked == 0


# --- the three surfaces ---------------------------------------------------------

BODY = {
    "name": "local",
    "connection_type": "local",
    "model_id": MODEL,
    "model_revision": COMMIT,
    "device": "cpu",
    "precision": "fp32",
}


def by_rest(tmp_path: Path) -> dict[str, Any]:
    with api_client(tmp_path / "rest") as client:
        response = client.post("/inference/connections", json=BODY)
    assert response.status_code == 201, response.text
    return dict(response.json())


def by_cli(tmp_path: Path) -> dict[str, Any]:
    root = cli_workspace(tmp_path / "cli")
    argv = ("--type", "local", "--model", MODEL, "--revision", COMMIT, "--device", "cpu")
    return payload(root, "inference", "create", "local", *argv, "--precision", "fp32")


def by_mcp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    mcp_workspace(monkeypatch, tmp_path / "mcp")
    made = mcp_inference.create_inference_connection(
        "local",
        ConnectionType.LOCAL,
        MODEL,
        COMMIT,
        device="cpu",
        precision=Precision.FP32,
    )
    return dict(made)


def surface_readings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    documents = [by_rest(tmp_path), by_cli(tmp_path), by_mcp(tmp_path, monkeypatch)]
    return [
        (
            one["setup_state"],
            "update_model" in one["allowed_actions"],
            one["weights_cache"]["status"],
        )
        for one in documents
    ]


def test_every_surface_creates_the_cached_connection_ready(
    tmp_path: Path, hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    complete(hub_cache)
    assert surface_readings(tmp_path, monkeypatch) == [("ready", False, "available")] * 3


def test_every_surface_leaves_a_partial_snapshot_not_set_up(
    tmp_path: Path, hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    partial(hub_cache)
    assert surface_readings(tmp_path, monkeypatch) == [("not_set_up", True, "incomplete")] * 3
