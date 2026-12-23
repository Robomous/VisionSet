"""The Hub cache every local model operation shares, resolved by the installed library.

Weights belong to the runtime user's Hugging Face cache, not to a workspace. The
real-library cases lay down a genuine cache layout in this test's isolated cache
(the root conftest's ``hub_cache``) and run with the library in offline mode, so
reuse is proved without a network and without touching the operator's cache.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.local_inference import require_local_inference, without_the_extra

from visionset.inference import _extra, fetch_weights, hub_cache_dir
from visionset.inference import hub_cache as hub_cache_module
from visionset.inference import weights as weights_module
from visionset.inference.hub_cache import digest_records_dir
from visionset.kernel.domain import ConnectionSetupState, ConnectionType
from visionset.kernel.errors import LocalInferenceUnavailable, WeightsIncomplete
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

MODEL = "acme/segmenter"
FIRST = "1" * 40
SECOND = "2" * 40


def a_snapshot(cache: Path, commit: str, declaring: str) -> Path:
    """A complete snapshot with the tree listing a real snapshot download writes beside it."""
    repository = cache / "models--acme--segmenter"
    snapshot = repository / "snapshots" / commit
    snapshot.mkdir(parents=True, exist_ok=True)
    config = json.dumps({"model_type": declaring})
    (snapshot / "config.json").write_text(config)
    (snapshot / "model.safetensors").write_bytes(b"\0" * 8)
    (repository / "trees").mkdir(exist_ok=True)
    (repository / "trees" / f"{commit}.json").write_text(
        json.dumps(
            {
                "format_version": 1,
                "files": {
                    "config.json": {"size": len(config), "blob_id": "0" * 40},
                    "model.safetensors": {"size": 8, "blob_id": "1" * 40},
                },
            }
        )
    )
    return snapshot


@pytest.fixture()
def offline_hub(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real library, unable to reach the network or transfer a file."""
    require_local_inference()
    constants = importlib.import_module("huggingface_hub.constants")
    transfers = importlib.import_module("huggingface_hub.file_download")
    monkeypatch.setattr(constants, "HF_HUB_OFFLINE", True)

    def _no_transfer(*_: object, **__: object) -> Any:
        raise AssertionError("a cached snapshot was transferred again")

    monkeypatch.setattr(transfers, "_download_to_tmp_and_move", _no_transfer)


def a_local(workspace: WorkspaceService, revision: str, name: str = "local") -> Any:
    return InferenceConnectionService(workspace).create(
        name,
        connection_type=ConnectionType.LOCAL,
        model_id=MODEL,
        model_revision=revision,
        device="cpu",
        precision="fp32",
    )


def workspace_files(root: Path) -> list[Path]:
    return [one for one in root.rglob("*") if one.is_symlink() or one.name == "models"]


def test_the_cache_is_the_one_the_library_resolves(hub_cache: Path) -> None:
    assert hub_cache_dir() == hub_cache


def test_digest_records_live_outside_the_hub_cache_and_are_keyed_by_it(
    hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = digest_records_dir()
    assert not first.is_relative_to(hub_cache)
    assert "models--" not in str(first)

    sibling = hub_cache.parent / "other-hub"
    monkeypatch.setattr(hub_cache_module, "hub_cache_dir", lambda: sibling)
    assert digest_records_dir() != first


@without_the_extra
def test_without_the_library_there_is_no_cache_to_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hub_cache_module, "imported", _extra.imported)
    with pytest.raises(LocalInferenceUnavailable, match=re.escape(_extra.INSTALL_COMMAND)):
        hub_cache_dir()


def test_a_fresh_process_honours_the_native_cache_environment(tmp_path: Path) -> None:
    """What a restart sees: the library reads its environment at import."""
    for case0, (environment, expected) in enumerate(
        [
            ({"HF_HUB_CACHE": "{root}/custom-hub"}, "{root}/custom-hub"),
            ({"HF_HOME": "{root}/home"}, "{root}/home/hub"),
            ({"XDG_CACHE_HOME": "{root}/xdg"}, "{root}/xdg/huggingface/hub"),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        require_local_inference()
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in {"HF_HUB_CACHE", "HF_HOME", "XDG_CACHE_HOME", "HUGGINGFACE_HUB_CACHE"}
        }
        env.update({key: value.format(root=case_dir) for key, value in environment.items()})
        printed = subprocess.run(
            [
                sys.executable,
                "-c",
                "from visionset.inference import hub_cache_dir; print(hub_cache_dir())",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        assert printed == expected.format(root=case_dir)


def test_two_workspaces_at_one_revision_resolve_one_cached_snapshot_with_no_transfer(
    tmp_path: Path, hub_cache: Path, offline_hub: None
) -> None:
    snapshot = a_snapshot(hub_cache, FIRST, "sam2")
    resolved: list[Path] = []
    real_download = weights_module.download

    def _spying(connection: Any, **kwargs: Any) -> Path:
        landed = real_download(connection, **kwargs)
        resolved.append(landed)
        return landed

    roots = (tmp_path / "first", tmp_path / "second")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(weights_module, "download", _spying)
        for root in roots:
            with WorkspaceService.init(root, name=root.name) as workspace:
                ready = fetch_weights(workspace, a_local(workspace, FIRST).id)
                assert ready.setup_state is ConnectionSetupState.READY
                assert ready.model_family == "sam2"

    assert resolved == [snapshot, snapshot]
    for root in roots:
        assert workspace_files(root) == []


def test_different_pinned_revisions_resolve_to_their_own_snapshots(
    tmp_path: Path, hub_cache: Path, offline_hub: None
) -> None:
    a_snapshot(hub_cache, FIRST, "sam2")
    a_snapshot(hub_cache, SECOND, "grounding-dino")
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        first = fetch_weights(workspace, a_local(workspace, FIRST, "first").id)
        second = fetch_weights(workspace, a_local(workspace, SECOND, "second").id)

    assert (first.model_family, second.model_family) == ("sam2", "grounding-dino")


def test_a_revision_the_cache_does_not_hold_is_not_made_ready_offline(
    tmp_path: Path, hub_cache: Path, offline_hub: None
) -> None:
    a_snapshot(hub_cache, FIRST, "sam2")
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        made = a_local(workspace, SECOND)
        with pytest.raises(WeightsIncomplete, match="hf download"):
            fetch_weights(workspace, made.id)
        state = InferenceConnectionService(workspace).get(made.id).setup_state
    assert state is ConnectionSetupState.NOT_SET_UP
