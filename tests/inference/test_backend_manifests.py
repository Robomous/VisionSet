"""A curated revision's artifact manifest is what every weights consumer reads.

Readiness, the download size, the integrity check and the download itself answer
from the manifest, not from a Hub listing. The readiness, size and integrity cases
run the real library offline over a genuine cache layout in the test's isolated
cache, with no tree listing and no digest record, so only the manifest can answer.
"""

from __future__ import annotations

import hashlib
import importlib
import json
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tests.fixtures.local_inference import require_local_inference

from visionset.inference import download_size, evidence, known_sizes, manifests
from visionset.inference import weights as weights_module
from visionset.inference.availability import snapshot_inventory
from visionset.inference.digests import Digest, PublishedDigest, record_digests
from visionset.inference.hub_cache import digest_records_dir
from visionset.inference.integrity import IntegrityOutcome, verify_snapshot
from visionset.kernel.domain import ConnectionType, CuratedModel, WeightsAvailability
from visionset.kernel.errors import LocalInferenceUnavailable
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

MODEL = "acme/segmenter"
COMMIT = "a" * 40
CONFIG = json.dumps({"model_type": "sam2"}).encode()
WEIGHTS = b"\1" * 4096


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(autouse=True)
def curated(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    require_local_inference()
    raw = {
        "model_id": MODEL,
        "revision": COMMIT,
        "kind": "checkpoint",
        "source": {"repository": f"https://huggingface.co/{MODEL}", "revision": COMMIT},
        "files": [
            {"path": "config.json", "size": len(CONFIG), "sha256": sha256_of(CONFIG)},
            {"path": "model.safetensors", "size": len(WEIGHTS), "sha256": sha256_of(WEIGHTS)},
        ],
        "adapter": {"name": "sam2", "version": 1},
        "offers": [{"task": "segment", "prompt": "point_suggest"}],
        "runtimes": [],
        "constraints": {},
        "curated": True,
    }
    entry = CuratedModel(
        model_id=MODEL,
        model_revision=COMMIT,
        family="sam2",
        hint="a curated test checkpoint",
        evidence=evidence.sam2(MODEL, COMMIT),
    )
    monkeypatch.setattr(manifests, "_declared", lambda: {(MODEL, COMMIT): raw})
    monkeypatch.setattr(
        manifests, "_curated", lambda m, r: entry if (m, r) == (MODEL, COMMIT) else None
    )
    known_sizes().clear()
    return raw


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    constants = importlib.import_module("huggingface_hub.constants")
    transfers = importlib.import_module("huggingface_hub.file_download")
    monkeypatch.setattr(constants, "HF_HUB_OFFLINE", True)

    def _no_transfer(*_: object, **__: object) -> Any:
        raise AssertionError("nothing may be transferred")

    monkeypatch.setattr(transfers, "_download_to_tmp_and_move", _no_transfer)


def write_file(cache: Path, name: str, content: bytes) -> None:
    repository = cache / "models--acme--segmenter"
    blob = repository / "blobs" / f"{name.replace('.', '-')}-blob"
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(content)
    link = repository / "snapshots" / COMMIT / name
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(blob)


@pytest.mark.usefixtures("offline")
def test_a_cache_holding_the_manifests_files_is_ready_with_no_listing(hub_cache: Path) -> None:
    write_file(hub_cache, "config.json", CONFIG)
    write_file(hub_cache, "model.safetensors", WEIGHTS)
    write_file(hub_cache, "README.md", b"not listed, not needed")
    found = snapshot_inventory(MODEL, COMMIT)
    assert found.status is WeightsAvailability.AVAILABLE
    assert (found.files_expected, found.bytes_total) == (2, len(CONFIG) + len(WEIGHTS))


@pytest.mark.usefixtures("offline")
def test_a_cache_missing_a_manifest_file_is_incomplete(hub_cache: Path) -> None:
    write_file(hub_cache, "config.json", CONFIG)
    found = snapshot_inventory(MODEL, COMMIT)
    assert found.status is WeightsAvailability.INCOMPLETE
    assert found.files_missing == 1


@pytest.mark.usefixtures("offline", "hub_cache")
def test_the_download_size_is_the_manifests_without_a_hub() -> None:
    size = download_size(MODEL, COMMIT)
    assert (size.total_bytes, size.file_count) == (len(CONFIG) + len(WEIGHTS), 2)


@pytest.mark.usefixtures("offline")
def test_an_integrity_check_compares_against_the_manifests_digests(hub_cache: Path) -> None:
    write_file(hub_cache, "config.json", CONFIG)
    write_file(hub_cache, "model.safetensors", WEIGHTS)
    assert verify_snapshot(MODEL, COMMIT).damaged == ()

    blob = hub_cache / "models--acme--segmenter" / "blobs" / "model-safetensors-blob"
    blob.write_bytes(b"\2" * len(WEIGHTS))
    assert [one.path for one in verify_snapshot(MODEL, COMMIT).damaged] == ["model.safetensors"]


@pytest.mark.usefixtures("offline")
def test_a_small_file_is_held_to_the_manifests_sha256_not_a_git_object_id(hub_cache: Path) -> None:
    """The Hub publishes only a git object id for a non-LFS file; the manifest pins its
    plain SHA-256, so a check against the manifest hashes every file the same way."""
    manifest = manifests.manifest_for(MODEL, COMMIT)
    assert manifest is not None
    assert {one.digest for one in manifests.manifest_digests(manifest)} == {Digest.SHA256}
    write_file(hub_cache, "config.json", CONFIG)
    write_file(hub_cache, "model.safetensors", WEIGHTS)
    assert verify_snapshot(MODEL, COMMIT).outcome is IntegrityOutcome.INTACT

    blob = hub_cache / "models--acme--segmenter" / "blobs" / "config-json-blob"
    blob.write_bytes(CONFIG.replace(b"sam2", b"sam3"))
    found = verify_snapshot(MODEL, COMMIT)
    assert found.outcome is IntegrityOutcome.DAMAGED
    assert [one.path for one in found.damaged] == ["config.json"]


@pytest.mark.usefixtures("offline")
def test_a_listed_file_absent_from_the_cache_is_incomplete_not_damaged(hub_cache: Path) -> None:
    write_file(hub_cache, "config.json", CONFIG)
    found = verify_snapshot(MODEL, COMMIT)
    assert found.outcome is IntegrityOutcome.INCOMPLETE
    assert [one.path for one in found.missing] == ["model.safetensors"]
    assert found.damaged == ()
    assert (found.files_checked, found.bytes_read) == (2, len(CONFIG))


@pytest.mark.usefixtures("offline")
def test_a_file_the_manifest_does_not_list_is_neither_read_nor_counted(hub_cache: Path) -> None:
    write_file(hub_cache, "config.json", CONFIG)
    write_file(hub_cache, "model.safetensors", WEIGHTS)
    write_file(hub_cache, "extra.safetensors", b"\3" * 128)
    found = verify_snapshot(MODEL, COMMIT)
    assert found.outcome is IntegrityOutcome.INTACT
    assert (found.files_checked, found.bytes_read) == (2, len(CONFIG) + len(WEIGHTS))


@pytest.mark.usefixtures("offline")
def test_the_manifest_wins_over_a_digest_record_that_disagrees(hub_cache: Path) -> None:
    """A curated revision is checked against its manifest before any record, so a record
    written by some other download cannot vouch for bytes the manifest does not pin."""
    write_file(hub_cache, "config.json", CONFIG)
    write_file(hub_cache, "model.safetensors", WEIGHTS)
    forged = b"\4" * len(WEIGHTS)
    recorded = record_digests(
        digest_records_dir(),
        MODEL,
        COMMIT,
        (
            PublishedDigest(path="config.json", digest=Digest.SHA256, value=sha256_of(CONFIG)),
            PublishedDigest(
                path="model.safetensors", digest=Digest.SHA256, value=sha256_of(forged)
            ),
        ),
    )
    assert recorded is not None
    assert verify_snapshot(MODEL, COMMIT).outcome is IntegrityOutcome.INTACT

    blob = hub_cache / "models--acme--segmenter" / "blobs" / "model-safetensors-blob"
    blob.write_bytes(forged)
    assert [one.path for one in verify_snapshot(MODEL, COMMIT).damaged] == ["model.safetensors"]


class _Hub:
    """A hub that lists the revision as given and records what a download asks for."""

    def __init__(self, listed: dict[str, tuple[int, str | None]]) -> None:
        self.listed = listed
        self.downloads: list[dict[str, Any]] = []

    def model_info(self, *_: object, **__: object) -> Any:
        return SimpleNamespace(
            siblings=[
                SimpleNamespace(
                    rfilename=name,
                    size=size,
                    lfs=None if sha256 is None else {"sha256": sha256},
                )
                for name, (size, sha256) in self.listed.items()
            ]
        )

    def snapshot_download(self, **options: Any) -> str:
        self.downloads.append(options)
        return options["cache_dir"]

    @staticmethod
    def try_to_load_from_cache(**_: object) -> None:
        return None


@pytest.fixture
def connection(tmp_path: Path) -> Iterator[Any]:
    with WorkspaceService.init(tmp_path / "ws", name="ws") as workspace:
        yield InferenceConnectionService(workspace).create(
            "local",
            connection_type=ConnectionType.LOCAL,
            model_id=MODEL,
            model_revision=COMMIT,
            device="cpu",
            precision="fp32",
        )


def as_published() -> dict[str, tuple[int, str | None]]:
    return {
        "config.json": (len(CONFIG), None),
        "model.safetensors": (len(WEIGHTS), sha256_of(WEIGHTS)),
        "pytorch_model.bin": (len(WEIGHTS), sha256_of(b"pickle")),
        "README.md": (10, None),
    }


@pytest.mark.usefixtures("hub_cache")
def test_a_download_fetches_exactly_the_manifests_files(
    connection: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub = _Hub(as_published())
    monkeypatch.setattr(weights_module, "imported", lambda _name: hub)
    weights_module.download(connection)
    assert [one["allow_patterns"] for one in hub.downloads] == [
        ["config.json", "model.safetensors"]
    ]


@pytest.mark.usefixtures("hub_cache")
@pytest.mark.parametrize(
    "published",
    [
        pytest.param({"model.safetensors": (len(WEIGHTS), "0" * 64)}, id="another digest"),
        pytest.param({"config.json": (len(CONFIG) + 1, None)}, id="another size"),
    ],
)
def test_a_hub_that_contradicts_the_manifest_is_refused_before_anything_is_fetched(
    connection: Any, monkeypatch: pytest.MonkeyPatch, published: dict[str, tuple[int, str | None]]
) -> None:
    hub = _Hub(as_published() | published)
    monkeypatch.setattr(weights_module, "imported", lambda _name: hub)
    with pytest.raises(LocalInferenceUnavailable, match="artifact manifest"):
        weights_module.download(connection)
    assert hub.downloads == []


@pytest.mark.usefixtures("hub_cache")
def test_a_manifest_file_the_hub_does_not_list_is_refused(
    connection: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = as_published()
    del listed["config.json"]
    hub = _Hub(listed)
    monkeypatch.setattr(weights_module, "imported", lambda _name: hub)
    with pytest.raises(LocalInferenceUnavailable, match="config.json"):
        weights_module.download(connection)
    assert hub.downloads == []
