"""Safetensors weights only: what a download fetches, what a snapshot must hold, what loads.

A pickle-based checkpoint reaches ``torch.load``. Nothing here may fetch one, expect
one, or load one, and a revision that publishes only those is refused before any
file is fetched.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.local_inference import require_local_inference
from tests.inference.stubs import StubTorch

from visionset.inference import download, fetch_weights, known_sizes
from visionset.inference import sam_provider as sam_module
from visionset.inference import transformers_provider as dino_module
from visionset.inference import weights as weights_module
from visionset.inference.availability import require_safetensors_snapshot, snapshot_inventory
from visionset.inference.checkpoints import NOT_FETCHED, fetched
from visionset.inference.digests import Digest, PublishedDigest, record_digests, recorded_digests
from visionset.inference.hub_cache import digest_records_dir
from visionset.inference.integrity import IntegrityOutcome, verify_snapshot
from visionset.inference.sam_provider import LocalSamProvider
from visionset.inference.snapshot_guard import record_damage, recorded_damage
from visionset.inference.transformers_provider import LocalTransformersProvider
from visionset.kernel.domain import (
    ConnectionSetupState,
    ConnectionType,
    InferenceConnection,
    WeightsAvailability,
)
from visionset.kernel.error_codes import error_code, error_detail
from visionset.kernel.errors import InferenceSecurityRestricted
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

MODEL = "acme/segmenter"
COMMIT = "c" * 40
CONFIG = json.dumps({"model_type": "sam2"}).encode()
WEIGHTS = b"\0" * 64
PICKLE = b"\x80\x04K\x01."

SAM2_LISTING = (
    ".gitattributes",
    "MODEL_CARD.md",
    "config.json",
    "model.safetensors",
    "preprocessor_config.json",
    "processor_config.json",
    "sam2.1_hiera_t.yaml",
    "sam2.1_hiera_tiny.pt",
    "video_preprocessor_config.json",
    "pytorch_model.bin",
    "onnx/model.onnx",
    "tf_model.h5",
    "flax_model.msgpack",
    "tokenizer.json",
    "spiece.model",
    "model.safetensors.index.json",
)


class _Sibling:
    def __init__(self, name: str, size: int = 8) -> None:
        self.rfilename = name
        self.size = size
        self.lfs = None
        self.blob_id = "0" * 40


class _ListingHub:
    """Lists a revision; any attempt to fetch a file fails the test."""

    def __init__(self, names: tuple[str, ...]) -> None:
        self.names = names
        self.listed: list[dict[str, Any]] = []

    def model_info(self, repo_id: str, **kwargs: Any) -> Any:
        self.listed.append(kwargs)
        return type("Info", (), {"sha": COMMIT, "siblings": [_Sibling(n) for n in self.names]})()

    @staticmethod
    def snapshot_download(**_: object) -> str:
        raise AssertionError("a file was fetched")

    @staticmethod
    def hf_hub_download(**_: object) -> str:
        raise AssertionError("a file was fetched")

    @staticmethod
    def try_to_load_from_cache(**_: object) -> None:
        return None


def _connection(model_id: str = MODEL) -> InferenceConnection:
    return InferenceConnection(
        name="local",
        connection_type=ConnectionType.LOCAL,
        model_id=model_id,
        model_revision=COMMIT,
        device="cpu",
        precision="fp32",
    )


def _everything_under(root: Path) -> list[Path]:
    return [one for one in root.rglob("*") if one.is_file()] if root.exists() else []


# --- the one filter -------------------------------------------------------------


def test_the_filter_keeps_what_a_safetensors_load_needs_and_drops_every_other_format() -> None:
    kept = {name for name in SAM2_LISTING if fetched(name)}
    assert kept == {
        ".gitattributes",
        "MODEL_CARD.md",
        "config.json",
        "model.safetensors",
        "model.safetensors.index.json",
        "preprocessor_config.json",
        "processor_config.json",
        "sam2.1_hiera_t.yaml",
        "video_preprocessor_config.json",
        "tokenizer.json",
        "spiece.model",
    }
    assert not fetched("PYTORCH_MODEL.BIN")
    assert not fetched("sub\\dir\\weights.pth")


def test_the_download_filter_and_the_expected_file_set_are_the_same_filter() -> None:
    """What the library's own matcher skips under ``NOT_FETCHED`` is never expected."""
    require_local_inference()
    from huggingface_hub.utils import filter_repo_objects

    downloaded = set(filter_repo_objects(SAM2_LISTING, ignore_patterns=list(NOT_FETCHED)))
    expected = {name for name in SAM2_LISTING if fetched(name)}
    assert expected == downloaded


# --- refused before anything is fetched ----------------------------------------


@pytest.fixture()
def workspace(tmp_path: Path) -> Any:
    made = WorkspaceService.init(tmp_path / "ws", name="safetensors")
    try:
        yield made
    finally:
        made.close()


def test_a_revision_publishing_only_pickle_weights_is_refused_before_any_file_is_fetched(
    workspace: WorkspaceService, hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub = _ListingHub(("config.json", "pytorch_model.bin", "MODEL_CARD.md"))
    monkeypatch.setattr(weights_module, "imported", lambda _name: hub)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    known_sizes().clear()
    connections = InferenceConnectionService(workspace)
    made = connections.create(
        "local",
        connection_type=ConnectionType.LOCAL,
        model_id=MODEL,
        model_revision=COMMIT,
        device="cpu",
        precision="fp32",
    )

    with pytest.raises(InferenceSecurityRestricted) as refused:
        fetch_weights(workspace, made.id)

    assert error_code(refused.value) == "INFERENCE_SECURITY_RESTRICTED"
    detail = error_detail(refused.value)
    assert detail is not None
    assert (detail["reason"], detail["model"], detail["revision"]) == (
        "safetensors_required",
        MODEL,
        COMMIT,
    )
    assert "model.safetensors" in str(refused.value)
    assert connections.get(made.id).setup_state is ConnectionSetupState.NOT_SET_UP
    assert _everything_under(hub_cache) == []
    assert recorded_digests(digest_records_dir(), MODEL, COMMIT) is None


def test_a_direct_download_refuses_the_same_revision_without_fetching(
    hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub = _ListingHub(("config.json", "pytorch_model.bin"))
    monkeypatch.setattr(weights_module, "imported", lambda _name: hub)
    with pytest.raises(InferenceSecurityRestricted, match="no safetensors"):
        download(_connection())
    assert _everything_under(hub_cache) == []


class _FetchingHub(_ListingHub):
    def __init__(self, names: tuple[str, ...]) -> None:
        super().__init__(names)
        self.ignored: list[list[str]] = []

    def snapshot_download(  # type: ignore[override]
        self, *, repo_id: str, revision: str, cache_dir: str, ignore_patterns: list[str]
    ) -> str:
        self.ignored.append(ignore_patterns)
        return str(Path(cache_dir) / "snapshot")


def test_a_revision_with_both_formats_is_fetched_without_its_pickle_checkpoints(
    hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub = _FetchingHub(SAM2_LISTING)
    monkeypatch.setattr(weights_module, "imported", lambda _name: hub)
    download(_connection())
    (ignored,) = hub.ignored
    assert {"*.bin", "*.pt", "*.pth", "*.ckpt", "*.pkl", "*.msgpack", "*.h5", "*.onnx"} <= set(
        ignored
    )
    assert "*.safetensors" not in ignored and "*.json" not in ignored


# --- back-compat over a cache written before the filter -------------------------


@pytest.fixture()
def offline_hub(monkeypatch: pytest.MonkeyPatch) -> None:
    require_local_inference()
    constants = importlib.import_module("huggingface_hub.constants")
    transfers = importlib.import_module("huggingface_hub.file_download")
    monkeypatch.setattr(constants, "HF_HUB_OFFLINE", True)

    def _no_transfer(*_: object, **__: object) -> Any:
        raise AssertionError("a file was transferred")

    monkeypatch.setattr(transfers, "_download_to_tmp_and_move", _no_transfer)


def _repository(cache: Path) -> Path:
    return cache / "models--acme--segmenter"


def _tree(cache: Path, files: dict[str, bytes]) -> None:
    trees = _repository(cache) / "trees"
    trees.mkdir(parents=True, exist_ok=True)
    listing = {name: {"size": len(data), "blob_id": "0" * 40} for name, data in files.items()}
    (trees / f"{COMMIT}.json").write_text(json.dumps({"format_version": 1, "files": listing}))


def _file(cache: Path, name: str, data: bytes) -> None:
    blob = _repository(cache) / "blobs" / hashlib.sha256(name.encode() + data).hexdigest()
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(data)
    link = _repository(cache) / "snapshots" / COMMIT / name
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(blob)


PUBLISHED = {"config.json": CONFIG, "model.safetensors": WEIGHTS, "pytorch_model.bin": PICKLE}


@pytest.mark.usefixtures("offline_hub")
@pytest.mark.parametrize("held", [("config.json", "model.safetensors"), tuple(PUBLISHED)])
def test_a_snapshot_whose_listing_names_a_pickle_checkpoint_is_available_with_or_without_it(
    hub_cache: Path, held: tuple[str, ...]
) -> None:
    _tree(hub_cache, PUBLISHED)
    for name in held:
        _file(hub_cache, name, PUBLISHED[name])
    found = snapshot_inventory(MODEL, COMMIT)
    assert (found.status, found.files_expected, found.files_missing) == (
        WeightsAvailability.AVAILABLE,
        2,
        0,
    )


def _digest(name: str, data: bytes) -> PublishedDigest:
    if name == "config.json":
        oid = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        return PublishedDigest(path=name, digest=Digest.GIT_OID, value=oid)
    return PublishedDigest(path=name, digest=Digest.SHA256, value=hashlib.sha256(data).hexdigest())


@pytest.mark.usefixtures("offline_hub")
def test_a_digest_record_written_before_the_filter_verifies_intact_without_the_pickle(
    hub_cache: Path,
) -> None:
    record_digests(
        digest_records_dir(),
        MODEL,
        COMMIT,
        tuple(_digest(name, data) for name, data in PUBLISHED.items()),
    )
    _file(hub_cache, "config.json", CONFIG)
    _file(hub_cache, "model.safetensors", WEIGHTS)
    record = recorded_digests(digest_records_dir(), MODEL, COMMIT)
    assert record is not None
    assert {one.path for one in record.files} == {"config.json", "model.safetensors"}
    found = verify_snapshot(MODEL, COMMIT)
    assert (found.outcome, found.files_checked) == (IntegrityOutcome.INTACT, 2)


@pytest.mark.usefixtures("offline_hub")
def test_a_damage_verdict_against_only_a_pickle_checkpoint_does_not_stand() -> None:
    record_damage(MODEL, COMMIT, [_digest("pytorch_model.bin", b"other")])
    assert recorded_damage(MODEL, COMMIT) == ()
    record_damage(MODEL, COMMIT, [_digest("model.safetensors", b"other")])
    assert [one.path for one in recorded_damage(MODEL, COMMIT)] == ["model.safetensors"]


# --- the load ------------------------------------------------------------------


@pytest.mark.usefixtures("offline_hub")
def test_a_cached_snapshot_holding_only_a_pickle_checkpoint_is_refused_at_load(
    hub_cache: Path,
) -> None:
    _tree(hub_cache, {"config.json": CONFIG, "pytorch_model.bin": PICKLE})
    _file(hub_cache, "config.json", CONFIG)
    _file(hub_cache, "pytorch_model.bin", PICKLE)
    with pytest.raises(InferenceSecurityRestricted, match="no safetensors"):
        require_safetensors_snapshot(MODEL, COMMIT)


@pytest.mark.usefixtures("offline_hub")
def test_a_listed_pickle_checkpoint_without_a_listing_is_still_refused_at_load(
    hub_cache: Path,
) -> None:
    _file(hub_cache, "config.json", CONFIG)
    _file(hub_cache, "pytorch_model.bin", PICKLE)
    with pytest.raises(InferenceSecurityRestricted):
        require_safetensors_snapshot(MODEL, COMMIT)


@pytest.mark.usefixtures("offline_hub")
def test_a_snapshot_with_safetensors_or_with_nothing_yet_is_left_to_the_load(
    hub_cache: Path,
) -> None:
    require_safetensors_snapshot(MODEL, COMMIT)
    _tree(hub_cache, PUBLISHED)
    _file(hub_cache, "config.json", CONFIG)
    _file(hub_cache, "model.safetensors", WEIGHTS)
    _file(hub_cache, "pytorch_model.bin", PICKLE)
    require_safetensors_snapshot(MODEL, COMMIT)


class _Recorder:
    """A stand-in ``transformers`` recording every ``from_pretrained`` call."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, name: str) -> Any:
        recorder = self

        class _Loaded:
            def to(self, _: str) -> _Loaded:
                return self

            def eval(self) -> _Loaded:
                return self

        class _Class:
            @staticmethod
            def from_pretrained(model_id: str, **options: Any) -> _Loaded:
                recorder.calls.append((name, options))
                return _Loaded()

        return _Class


def _load_with(module: Any, provider: Any, monkeypatch: pytest.MonkeyPatch) -> _Recorder:
    recorder, torch = _Recorder(), StubTorch()
    monkeypatch.setattr(module, "imported", lambda name: torch if name == "torch" else recorder)
    provider._load()
    return recorder


@pytest.mark.parametrize(
    ("module", "provider"),
    [
        (
            sam_module,
            LocalSamProvider(
                MODEL, COMMIT, family="sam", device="cpu", precision=None, connection_name="l"
            ),
        ),
        (
            dino_module,
            LocalTransformersProvider(
                MODEL, COMMIT, device="cpu", precision=None, connection_name="l"
            ),
        ),
    ],
    ids=["sam", "grounding-dino"],
)
def test_every_model_load_asks_for_safetensors_only(
    module: Any, provider: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    require_local_inference()
    recorder = _load_with(module, provider, monkeypatch)
    model_calls = [opts for name, opts in recorder.calls if "Processor" not in name]
    assert model_calls
    assert all(opts["use_safetensors"] is True for opts in model_calls)
    assert all(opts["local_files_only"] is True for _, opts in recorder.calls)


@pytest.mark.usefixtures("offline_hub")
def test_an_adapter_refuses_a_pickle_only_snapshot_before_transformers_is_touched(
    hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tree(hub_cache, {"config.json": CONFIG, "pytorch_model.bin": PICKLE})
    _file(hub_cache, "config.json", CONFIG)
    _file(hub_cache, "pytorch_model.bin", PICKLE)
    provider = LocalSamProvider(
        MODEL, COMMIT, family="sam", device="cpu", precision=None, connection_name="l"
    )
    with pytest.raises(InferenceSecurityRestricted):
        _load_with(sam_module, provider, monkeypatch)


# --- against the real library ---------------------------------------------------


def _pickle_only(tmp_path: Path) -> Path:
    """The tiny real ``sam`` checkpoint, re-saved as ``pytorch_model.bin`` alone."""
    import torch
    from safetensors.torch import load_file
    from tests.inference.test_real_tensors import _tiny_slimsam

    directory = _tiny_slimsam(tmp_path / "safetensors")
    pickled = tmp_path / "pickled"
    shutil.copytree(directory, pickled)
    torch.save(load_file(str(pickled / "model.safetensors")), pickled / "pytorch_model.bin")
    (pickled / "model.safetensors").unlink()
    return pickled


def test_the_real_library_loads_a_safetensors_checkpoint_with_the_options_we_pass(
    tmp_path: Path,
) -> None:
    require_local_inference()
    from tests.inference.test_real_tensors import _tiny_slimsam
    from transformers import SamModel

    directory = _tiny_slimsam(tmp_path / "sam")
    assert (directory / "model.safetensors").is_file()
    loaded = SamModel.from_pretrained(str(directory), use_safetensors=True, local_files_only=True)
    assert sum(p.numel() for p in loaded.parameters()) > 0


def test_the_real_library_refuses_a_pickle_only_checkpoint_when_asked_for_safetensors(
    tmp_path: Path,
) -> None:
    require_local_inference()
    from transformers import SamModel

    pickled = _pickle_only(tmp_path)
    # Without the option the library reaches torch.load on the pickle.
    assert SamModel.from_pretrained(str(pickled), local_files_only=True) is not None
    with pytest.raises(OSError, match="safetensors"):
        SamModel.from_pretrained(str(pickled), use_safetensors=True, local_files_only=True)


def test_the_real_adapter_refuses_a_pickle_only_checkpoint(tmp_path: Path) -> None:
    require_local_inference()
    pickled = _pickle_only(tmp_path)
    provider = LocalSamProvider(
        str(pickled), "main", family="sam", device="cpu", precision=None, connection_name="l"
    )
    with pytest.raises(InferenceSecurityRestricted):
        provider._load()
