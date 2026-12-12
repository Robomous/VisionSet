"""What the shared Hub cache holds of each curated catalog entry, on every surface.

Each case lays a genuine cache layout into the test's own isolated cache (the root
conftest's ``hub_cache``) and reads it through a driver that reports its cache the
way the in-tree ones do, through ``HuggingFaceWeights``. Sockets are refused
throughout, so a listing that reached for the network fails rather than waits.
"""

from __future__ import annotations

import importlib
import json
import os
import socket
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tests.cli._flow import runner
from tests.fixtures.local_inference import require_local_inference
from tests.server._api import api_client

from visionset import wire
from visionset.cli import inference as cli_inference
from visionset.cli.main import app
from visionset.inference import HuggingFaceWeights, curated_cache_of, runtime
from visionset.inference.digests import Digest, PublishedDigest
from visionset.inference.snapshot_guard import record_damage
from visionset.kernel.domain import (
    CuratedModel,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    ServedFamily,
    WeightsAvailability,
    WeightsCache,
)
from visionset.kernel.ports import Runner
from visionset.mcp import inference as mcp_inference
from visionset.server.dependencies import get_providers

MODEL = "acme/segmenter"
COMMIT = "a" * 40
CONFIG = json.dumps({"model_type": "acme_seg"}).encode()
WEIGHTS = b"\0" * 4096
TOTAL = len(CONFIG) + len(WEIGHTS)


class CachedProvider:
    """A driver that offers one curated entry and reports its cache like the shipped ones."""

    provider_id = "acme"
    families = {
        "acme_seg": ServedFamily(
            capability=ModelCapability.POINT_SUGGEST,
            produces=frozenset({GeometryType.POLYGON}),
        )
    }
    curated = (
        CuratedModel(model_id=MODEL, model_revision=COMMIT, family="acme_seg", hint="a segmenter"),
    )

    def __init__(self) -> None:
        self._weights = HuggingFaceWeights()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> Runner:
        raise AssertionError("the listing never builds a runner")

    def inventory(self, connection: InferenceConnection) -> WeightsCache:
        return self._weights.inventory(connection)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    require_local_inference()

    def _refused(*_: object, **__: object) -> Any:
        raise AssertionError("listing the catalog reached for the network")

    monkeypatch.setattr(socket.socket, "connect", _refused)
    monkeypatch.setattr(socket, "create_connection", _refused)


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


def reading() -> WeightsCache | None:
    provider = CachedProvider()
    return curated_cache_of(provider, provider.curated[0])


def test_a_complete_snapshot_is_available_with_nothing_left_to_fetch(hub_cache: Path) -> None:
    complete(hub_cache)
    found = reading()
    assert found is not None
    assert (found.status, found.bytes_total, found.bytes_needed) == (
        WeightsAvailability.AVAILABLE,
        TOTAL,
        0,
    )


def test_a_partial_snapshot_is_incomplete_and_needs_only_what_is_missing(
    hub_cache: Path,
) -> None:
    write_tree(hub_cache)
    write_file(hub_cache, "config.json", CONFIG)
    found = reading()
    assert found is not None
    assert found.status is WeightsAvailability.INCOMPLETE
    assert (found.files_missing, found.bytes_needed) == (1, len(WEIGHTS))


def test_a_listed_revision_with_nothing_cached_needs_all_of_it(hub_cache: Path) -> None:
    write_tree(hub_cache)
    found = reading()
    assert found is not None
    assert (found.status, found.bytes_needed) == (WeightsAvailability.MISSING, TOTAL)


def test_an_empty_cache_is_missing_and_cannot_say_how_much_to_fetch(hub_cache: Path) -> None:
    found = reading()
    assert found is not None
    assert (found.status, found.bytes_needed) == (WeightsAvailability.MISSING, None)


def test_files_nothing_lists_are_unverified_not_available(hub_cache: Path) -> None:
    write_file(hub_cache, "config.json", CONFIG)
    write_file(hub_cache, "model.safetensors", WEIGHTS)
    found = reading()
    assert found is not None
    assert (found.status, found.bytes_needed) == (WeightsAvailability.UNVERIFIED, None)


def test_a_damage_verdict_outranks_completeness_and_leaves_the_bytes_unknown(
    hub_cache: Path,
) -> None:
    complete(hub_cache)
    record_damage(MODEL, COMMIT, (PublishedDigest("model.safetensors", Digest.SHA256, "f" * 64),))
    found = reading()
    assert found is not None
    assert (found.status, found.bytes_needed) == (WeightsAvailability.DAMAGED, None)


def test_an_alternate_hub_cache_is_the_one_read(
    tmp_path: Path, hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    elsewhere = tmp_path / "custom-hub"
    complete(elsewhere)
    assert reading().status is WeightsAvailability.MISSING  # type: ignore[union-attr]
    monkeypatch.setenv("HF_HUB_CACHE", str(elsewhere))
    monkeypatch.setattr(
        importlib.import_module("huggingface_hub.constants"), "HF_HUB_CACHE", str(elsewhere)
    )
    assert reading().status is WeightsAvailability.AVAILABLE  # type: ignore[union-attr]


def test_a_listing_walks_nothing_outside_the_entry_it_reads(
    hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_file(hub_cache, "config.json", CONFIG)
    for other in range(20):
        (hub_cache / f"models--other--repo-{other}" / "snapshots").mkdir(parents=True)
    walked: list[Path] = []
    real = os.walk

    def _walk(top: Any, *args: Any, **kwargs: Any) -> Iterator[Any]:
        walked.append(Path(top))
        return real(top, *args, **kwargs)

    monkeypatch.setattr(os, "walk", _walk)
    reading()
    assert all(path.is_relative_to(repository(hub_cache)) for path in walked)


def test_a_driver_that_does_not_report_its_cache_reads_as_null() -> None:
    class Silent:
        provider_id = "silent"
        families = CachedProvider.families
        curated = CachedProvider.curated

    assert curated_cache_of(Silent(), Silent.curated[0]) is None  # type: ignore[arg-type]


# --- the three surfaces ---------------------------------------------------------


def only_entry(listing: Any) -> Any:
    (item,) = listing["items"]
    (entry,) = item["curated"]
    return entry


def test_rest_carries_the_reading_and_the_bytes_needed(tmp_path: Path, hub_cache: Path) -> None:
    write_tree(hub_cache)
    write_file(hub_cache, "config.json", CONFIG)
    with api_client(tmp_path / "ws") as client:
        client.app.dependency_overrides[get_providers] = lambda: {"acme": CachedProvider()}
        entry = only_entry(client.get("/inference/providers").json())
    assert entry["weights_cache"] == {
        "status": "incomplete",
        "files_expected": 2,
        "files_missing": 1,
        "files_damaged": 0,
        "bytes_cached": len(CONFIG),
        "bytes_total": TOTAL,
    }
    assert entry["bytes_needed"] == len(WEIGHTS)


def test_mcp_and_rest_answer_the_same_entry(
    tmp_path: Path, hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    complete(hub_cache)
    monkeypatch.setattr(
        mcp_inference, "registered", lambda: SimpleNamespace(providers={"acme": CachedProvider()})
    )
    from_mcp = only_entry(mcp_inference.list_providers())
    with api_client(tmp_path / "ws") as client:
        client.app.dependency_overrides[get_providers] = lambda: {"acme": CachedProvider()}
        from_rest = only_entry(client.get("/inference/providers").json())
    assert from_mcp == from_rest
    assert (from_mcp["weights_cache"]["status"], from_mcp["bytes_needed"]) == ("available", 0)


def test_the_cli_table_names_the_status_and_what_is_left_to_fetch(
    hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_tree(hub_cache)
    monkeypatch.setattr(
        cli_inference, "registered", lambda: SimpleNamespace(providers={"acme": CachedProvider()})
    )
    result = runner.invoke(app, ["inference", "providers"])
    assert result.exit_code == 0, result.output
    header, row = result.stdout.splitlines()
    assert "CACHE" in header.split()
    assert f"missing ({TOTAL} bytes to fetch)" in row
    document = json.loads(runner.invoke(app, ["inference", "providers", "--json"]).stdout)
    assert only_entry(document)["bytes_needed"] == TOTAL
    assert (
        only_entry(document)
        == wire.provider_listing({"acme": CachedProvider()}, runtime.listed())["items"][0][
            "curated"
        ][0]
    )
