"""Readiness from the shared Hub cache: what is available now, and an offline set-up.

Every case lays down a genuine cache layout in the test's own isolated cache (the
root conftest's ``hub_cache``) and runs the real library in offline mode with its
transfer function replaced by a failure, so nothing here can reach a network or
move a byte.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.local_inference import require_local_inference

from visionset.inference import download_size, fetch_weights, known_sizes, weights_cache_of
from visionset.inference.availability import snapshot_inventory
from visionset.inference.digests import Digest, PublishedDigest, record_digests
from visionset.inference.hub_cache import digest_records_dir
from visionset.inference.snapshot_guard import record_damage
from visionset.kernel.domain import (
    ConnectionSetupState,
    ConnectionType,
    WeightsAvailability,
)
from visionset.kernel.errors import WeightsIncomplete, WeightsUnverifiable
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

MODEL = "acme/segmenter"
COMMIT = "a" * 40
CONFIG = json.dumps({"model_type": "sam2"})
WEIGHTS = b"\0" * 4096


@pytest.fixture(autouse=True)
def offline_hub(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, int | None]]:
    require_local_inference()
    constants = importlib.import_module("huggingface_hub.constants")
    transfers = importlib.import_module("huggingface_hub.file_download")
    monkeypatch.setattr(constants, "HF_HUB_OFFLINE", True)

    def _no_transfer(*_: object, **__: object) -> Any:
        raise AssertionError("a cached snapshot was transferred again")

    monkeypatch.setattr(transfers, "_download_to_tmp_and_move", _no_transfer)
    known_sizes().clear()
    return []


def repository(cache: Path) -> Path:
    return cache / "models--acme--segmenter"


def write_tree(cache: Path, files: dict[str, int], commit: str = COMMIT) -> None:
    trees = repository(cache) / "trees"
    trees.mkdir(parents=True, exist_ok=True)
    listing = {name: {"size": size, "blob_id": "0" * 40} for name, size in files.items()}
    (trees / f"{commit}.json").write_text(json.dumps({"format_version": 1, "files": listing}))


def write_file(cache: Path, name: str, content: bytes, commit: str = COMMIT) -> Path:
    """One file the way the library stores it: a blob, and a snapshot symlink to it."""
    blob = repository(cache) / "blobs" / f"{name.replace('.', '-')}-blob"
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(content)
    link = repository(cache) / "snapshots" / commit / name
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(blob)
    return blob


def complete(cache: Path) -> tuple[Path, Path]:
    write_tree(cache, {"config.json": len(CONFIG), "model.safetensors": len(WEIGHTS)})
    return (
        write_file(cache, "config.json", CONFIG.encode()),
        write_file(cache, "model.safetensors", WEIGHTS),
    )


def a_local(workspace: WorkspaceService, name: str = "local") -> Any:
    return InferenceConnectionService(workspace).create(
        name,
        connection_type=ConnectionType.LOCAL,
        model_id=MODEL,
        model_revision=COMMIT,
        device="cpu",
        precision="fp32",
    )


def test_a_complete_snapshot_is_available_with_its_size_from_local_evidence(
    hub_cache: Path,
) -> None:
    complete(hub_cache)
    found = snapshot_inventory(MODEL, COMMIT)
    assert found.status is WeightsAvailability.AVAILABLE
    assert (found.files_expected, found.files_missing) == (2, 0)
    assert found.bytes_cached == found.bytes_total == len(CONFIG) + len(WEIGHTS)


def test_a_listed_file_that_is_absent_makes_the_snapshot_incomplete(hub_cache: Path) -> None:
    write_tree(hub_cache, {"config.json": len(CONFIG), "model.safetensors": len(WEIGHTS)})
    write_file(hub_cache, "config.json", CONFIG.encode())
    found = snapshot_inventory(MODEL, COMMIT)
    assert found.status is WeightsAvailability.INCOMPLETE
    assert found.files_missing == 1
    assert found.bytes_cached == len(CONFIG)


def test_nothing_in_the_cache_is_missing(hub_cache: Path) -> None:
    assert snapshot_inventory(MODEL, COMMIT).status is WeightsAvailability.MISSING


def test_files_with_no_listing_anywhere_are_unverified_not_available(hub_cache: Path) -> None:
    write_file(hub_cache, "config.json", CONFIG.encode())
    found = snapshot_inventory(MODEL, COMMIT)
    assert found.status is WeightsAvailability.UNVERIFIED
    assert found.files_expected is None


def test_a_recorded_digest_listing_is_evidence_of_completeness(hub_cache: Path) -> None:
    write_file(hub_cache, "config.json", CONFIG.encode())
    record_digests(
        digest_records_dir(),
        MODEL,
        COMMIT,
        (PublishedDigest("config.json", Digest.GIT_OID, "0" * 40),),
    )
    assert snapshot_inventory(MODEL, COMMIT).status is WeightsAvailability.AVAILABLE


def test_a_standing_damage_verdict_outranks_completeness(hub_cache: Path) -> None:
    complete(hub_cache)
    record_damage(MODEL, COMMIT, (PublishedDigest("model.safetensors", Digest.SHA256, "f" * 64),))
    found = snapshot_inventory(MODEL, COMMIT)
    assert found.status is WeightsAvailability.DAMAGED
    assert found.files_damaged == 1


def test_an_evicted_blob_is_seen_as_missing(hub_cache: Path) -> None:
    _, weights = complete(hub_cache)
    weights.unlink()
    assert snapshot_inventory(MODEL, COMMIT).status is WeightsAvailability.INCOMPLETE


def test_the_size_of_a_cached_revision_is_read_offline_and_needs_nothing(
    hub_cache: Path,
) -> None:
    complete(hub_cache)
    size = download_size(MODEL, COMMIT)
    assert size.total_bytes == size.cached_bytes == len(CONFIG) + len(WEIGHTS)
    assert size.needed_bytes == 0


def test_two_workspaces_set_up_offline_from_one_complete_snapshot_transferring_nothing(
    tmp_path: Path, hub_cache: Path
) -> None:
    complete(hub_cache)
    for root in (tmp_path / "first", tmp_path / "second"):
        progress: list[tuple[int, int | None]] = []
        with WorkspaceService.init(root, name=root.name) as workspace:
            made = a_local(workspace)
            assert weights_cache_of(made).status is WeightsAvailability.AVAILABLE  # type: ignore[union-attr]
            ready = fetch_weights(
                workspace,
                made.id,
                on_bytes=lambda done, total, seen=progress: seen.append((done, total)),
            )
        assert ready.setup_state is ConnectionSetupState.READY
        assert ready.model_family == "sam2"
        assert progress and all(pair == (0, 0) for pair in progress)


def test_an_incomplete_snapshot_offline_is_refused_naming_what_is_missing(
    tmp_path: Path, hub_cache: Path
) -> None:
    write_tree(hub_cache, {"config.json": len(CONFIG), "model.safetensors": len(WEIGHTS)})
    write_file(hub_cache, "config.json", CONFIG.encode())
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        made = a_local(workspace)
        with pytest.raises(WeightsIncomplete, match=r"model\.safetensors.*HF_HUB_OFFLINE"):
            fetch_weights(workspace, made.id)
        assert InferenceConnectionService(workspace).get(made.id).setup_state is (
            ConnectionSetupState.NOT_SET_UP
        )


def test_an_unlisted_snapshot_offline_is_refused_as_unverifiable(
    tmp_path: Path, hub_cache: Path
) -> None:
    write_file(hub_cache, "config.json", CONFIG.encode())
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        made = a_local(workspace)
        with pytest.raises(WeightsUnverifiable, match="cannot be shown to be complete"):
            fetch_weights(workspace, made.id)
        assert InferenceConnectionService(workspace).get(made.id).setup_state is (
            ConnectionSetupState.NOT_SET_UP
        )


def test_a_ready_connection_whose_cache_was_evicted_recovers_through_explicit_setup(
    tmp_path: Path, hub_cache: Path
) -> None:
    config, weights = complete(hub_cache)
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        connections = InferenceConnectionService(workspace)
        made = a_local(workspace)
        fetch_weights(workspace, made.id)
        weights.unlink()

        stale = connections.get(made.id)
        assert stale.setup_state is ConnectionSetupState.READY
        assert weights_cache_of(stale).status is WeightsAvailability.INCOMPLETE  # type: ignore[union-attr]
        with pytest.raises(WeightsIncomplete):
            fetch_weights(workspace, made.id)
        after = connections.get(made.id)
        assert (after.model_id, after.model_revision) == (MODEL, COMMIT)

        weights.write_bytes(WEIGHTS)
        recovered = fetch_weights(workspace, made.id)
    assert recovered.setup_state is ConnectionSetupState.READY
    assert weights_cache_of(recovered).status is WeightsAvailability.AVAILABLE  # type: ignore[union-attr]
    assert config.exists()
