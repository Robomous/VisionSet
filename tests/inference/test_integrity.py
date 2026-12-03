"""Re-reading a snapshot: which digest each file is checked against, what damage
costs it, and what a check that could not reach the hub is careful not to claim.

The hub is faked and the **cache is real**. That split is deliberate and it is
where this file earns its keep: the digests have to come from somewhere a test
can control, but the thing being read is a content-addressed directory of
blobs with symlinks pointing into it, shared with other workspaces and other
applications, and a check must leave every byte of it alone. So `_cache` builds
the layout `huggingface_hub` builds and the tests assert against files on disk.

`tests/kernel/test_capabilities.py` owns when the action is *offered*;
`tests/server/test_inference.py` drives it through the route and the job. This
file is the mechanism.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from visionset.inference import check_integrity
from visionset.inference import integrity as integrity_module
from visionset.inference import providers as providers_module
from visionset.inference.digests import record_digests, record_path, recorded_digests
from visionset.inference.hub_cache import digest_records_dir
from visionset.inference.integrity import Digest, digest_of, published_digests
from visionset.inference.providers import ProviderPool, provider_for
from visionset.inference.snapshot_guard import record_damage, recorded_damage, snapshot_lock
from visionset.kernel.domain import ConnectionSetupState, ConnectionType
from visionset.kernel.errors import (
    InferenceConnectionNotCheckable,
    InferenceConnectionNotFound,
    WeightsDamaged,
    WeightsIncomplete,
    WeightsUnverifiable,
)
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

COMMIT = "de431c4043854a71d8101e17995dfe596bf101a5"
"""The revision every connection here pins. A real-looking commit, because the
cache is addressed by one and a short string would not exercise the path."""

WEIGHTS = b"\x00\x01\x02" * 4096
"""Stands in for a checkpoint: LFS-tracked, so checked by sha256."""

CONFIG = b'{"model_type": "sam2"}\n'
"""Stands in for a config: not LFS-tracked, so checked by its git object id."""

EMPTY_BLOB_OID = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
"""git's object id for an empty file. A published constant, used as an oracle.

Any implementation of the git-object rule can be checked against this without
trusting a second copy of the rule written in this file — which is the whole
point of using it, since re-deriving the header here would only prove that two
identical mistakes agree.
"""

HELLO_BLOB_OID = "ce013625030ba8dba906f756967f9e9ca394464a"
"""git's object id for ``b"hello\\n"``. The same oracle, with a body."""


def _pointer(data: bytes) -> bytes:
    """The text git actually holds for an LFS-tracked file."""
    return b"version https://git-lfs.github.com/spec/v1\noid sha256:%s\nsize %d\n" % (
        sha256_of(data).encode(),
        len(data),
    )


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_oid_of(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


@pytest.fixture()
def workspace(tmp_path: Path) -> Iterator[WorkspaceService]:
    made = WorkspaceService.init(tmp_path / "ws", name="integrity")
    try:
        yield made
    finally:
        made.close()


@pytest.fixture()
def connections(workspace: WorkspaceService) -> InferenceConnectionService:
    return InferenceConnectionService(workspace)


def a_ready_local(connections: InferenceConnectionService, name: str = "local-sam") -> Any:
    """A local connection whose weights the workspace believes it already has."""
    made = connections.create(
        name,
        connection_type=ConnectionType.LOCAL,
        model_id="acme/sam",
        model_revision=COMMIT,
        device="cuda",
        precision="fp16",
    )
    return connections.record_weights_ready(made.id)


class FakeSibling:
    """One file of a revision, shaped the way ``model_info`` shapes one.

    ``lfs`` is a plain dict rather than the library's dataclass, which is the
    harder of the two for the code under test: ``BlobLfsInfo`` is a dataclass
    that also updates itself into a dict, so a reader that only knew about
    attributes would pass against the real object and fail here.
    """

    def __init__(self, name: str, data: bytes, *, lfs: bool) -> None:
        self.data = data
        self.rfilename = name
        self.size = len(data)
        self.lfs = {"sha256": sha256_of(data), "size": len(data)} if lfs else None
        # An LFS file's `blob_id` is the object id of its **pointer text**, not
        # of its contents — git only ever stored the pointer. Verified against
        # the hub on three real LFS files. Getting this right in the fixture is
        # what makes the wrong digest choice *fail*: an implementation checking
        # weights against `blob_id` would compare a hash of megabytes to a hash
        # of a hundred-odd bytes, which is exactly what would happen in
        # production and exactly what a fixture that reused the content's oid
        # would hide.
        self.blob_id = git_oid_of(_pointer(data) if lfs else data)


class FakeHub:
    """Enough of ``huggingface_hub`` for this module, and no more.

    ``try_to_load_from_cache`` resolves against the **real** directory the
    fixture built, rather than answering from a dict, so what the tests do to the
    disk is what the code under test sees.
    """

    def __init__(self, files: dict[str, FakeSibling], *, sha: str = COMMIT) -> None:
        self.files = files
        self.sha = sha
        self.lookups = 0
        self.fail: Exception | None = None
        self.refetched: list[tuple[str, str, str]] = []
        self.serves: dict[str, bytes] = {}
        """Bytes a re-fetch writes instead of the published ones — a hub serving bad data."""

    def model_info(self, model_id: str, *, revision: str, files_metadata: bool = False) -> Any:
        self.lookups += 1
        if self.fail is not None:
            raise self.fail
        assert files_metadata, "a check without per-file metadata has nothing to compare against"
        return type("FakeInfo", (), {"sha": self.sha, "siblings": list(self.files.values())})()

    def try_to_load_from_cache(
        self, *, repo_id: str, filename: str, cache_dir: str, revision: str
    ) -> str | None:
        candidate = _snapshot(Path(cache_dir), repo_id, revision) / filename
        # ``exists()`` follows the link, which is what makes a dangling entry —
        # a missing blob with its symlink still in place — read as absent.
        return str(candidate) if candidate.exists() else None

    def hf_hub_download(
        self, *, repo_id: str, filename: str, revision: str, cache_dir: str, force_download: bool
    ) -> str:
        """``force_download`` the way the library does it, modelled for repair.

        Verified against the locked library: the file is written to a temporary
        path under the blob's lock and moved over ``blobs/<etag>``; nothing else is
        removed, and the snapshot link is created only if it is missing.
        """
        assert force_download, "a repair that does not force re-serves the cached copy"
        self.refetched.append((repo_id, filename, revision))
        published = self.files[filename]
        etag = (published.lfs or {}).get("sha256") or published.blob_id
        folder = Path(cache_dir) / f"models--{repo_id.replace('/', '--')}"
        blob = folder / "blobs" / str(etag)
        blob.parent.mkdir(parents=True, exist_ok=True)
        tmp = blob.with_name(f"{blob.name}.tmp")
        tmp.write_bytes(self.serves.get(filename, published.data))
        os.replace(tmp, blob)
        link = _snapshot(Path(cache_dir), repo_id, revision) / filename
        if not link.exists() and not link.is_symlink():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(blob)
        return str(link)


def _snapshot(cache: Path, repo_id: str, commit: str) -> Path:
    """Where the library puts a revision's files. Verified against 1.26.0."""
    return cache / f"models--{repo_id.replace('/', '--')}" / "snapshots" / commit


def _cache(root: Path, repo_id: str, files: dict[str, bytes], lfs: set[str]) -> Path:
    """Build the cache layout the download library builds, for real.

    Blobs named by the digest that addresses them — sha256 for an LFS file, the
    git object id for anything else — and a snapshot directory of symlinks
    pointing at them. That naming is not decoration: it is why one re-fetched blob
    repairs every revision that shares it.
    """
    folder = root / f"models--{repo_id.replace('/', '--')}"
    blobs = folder / "blobs"
    snapshot = _snapshot(root, repo_id, COMMIT)
    blobs.mkdir(parents=True, exist_ok=True)
    snapshot.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        blob = blobs / (sha256_of(data) if name in lfs else git_oid_of(data))
        blob.write_bytes(data)
        link = snapshot / name
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(blob)
    return snapshot


@pytest.fixture()
def hub(monkeypatch: pytest.MonkeyPatch) -> FakeHub:
    """The fake in place of the real client, for every import in the module."""
    made = FakeHub(
        {
            "model.safetensors": FakeSibling("model.safetensors", WEIGHTS, lfs=True),
            "config.json": FakeSibling("config.json", CONFIG, lfs=False),
        }
    )
    monkeypatch.setattr(integrity_module, "imported", lambda _name: made)
    return made


@pytest.fixture()
def cached(hub_cache: Path) -> Path:
    """An intact snapshot on disk, matching what :data:`hub` publishes."""
    return _cache(
        hub_cache,
        "acme/sam",
        {"model.safetensors": WEIGHTS, "config.json": CONFIG},
        lfs={"model.safetensors"},
    )


# --- the digest mechanics -----------------------------------------------------


def test_the_git_object_id_is_the_one_git_itself_computes() -> None:
    """Checked against published constants, not against a second copy of the rule.

    The header — ``blob <length>\\0`` before the contents — is the whole
    difference between this and a plain SHA-1, and getting it wrong produces a
    digest that never matches an intact file. Two well-known object ids are the
    oracle, because re-deriving the rule here would only prove that two
    identical mistakes agree with each other.
    """
    assert git_oid_of(b"") == EMPTY_BLOB_OID
    assert git_oid_of(b"hello\n") == HELLO_BLOB_OID


def test_each_file_is_checked_against_the_digest_kind_the_hub_gave_for_it(hub: FakeHub) -> None:
    """The trap this feature is most likely to fall into, asserted directly.

    A revision carries both kinds side by side: the weights are LFS-tracked and
    carry a sha256, the config is an ordinary git object and carries only an
    object id. Choosing per repository rather than per file would check one of
    them against the wrong thing for ever.
    """
    published = {one.path: one for one in published_digests("acme/sam", COMMIT)}
    assert published["model.safetensors"].digest is Digest.SHA256
    assert published["model.safetensors"].value == sha256_of(WEIGHTS)
    assert published["config.json"].digest is Digest.GIT_OID
    assert published["config.json"].value == git_oid_of(CONFIG)


def test_a_config_hashed_the_weights_way_would_never_match(hub: FakeHub, cached: Path) -> None:
    """Why the selection has to be per file: the wrong kind fails on healthy bytes.

    This is the shape of the bug the feature is one line away from at all times
    — a check that reports damage over an intact snapshot, whose remedy then
    deletes it — so it is pinned rather than described.
    """
    config = cached / "config.json"
    as_published, _ = digest_of(config, Digest.GIT_OID)
    as_weights, _ = digest_of(config, Digest.SHA256)
    assert as_published == git_oid_of(CONFIG)
    assert as_weights != git_oid_of(CONFIG)


def test_a_digest_reports_the_bytes_it_read(hub: FakeHub, cached: Path) -> None:
    """The count comes from the read, never from what the listing claimed."""
    _, read = digest_of(cached / "model.safetensors", Digest.SHA256)
    assert read == len(WEIGHTS)


def test_a_file_the_hub_will_not_digest_is_refused_rather_than_skipped(hub: FakeHub) -> None:
    """Skipping one file would report "intact" about a snapshot nobody checked."""
    naked = FakeSibling("mystery.json", b"x", lfs=False)
    naked.blob_id = None
    hub.files["mystery.json"] = naked
    with pytest.raises(WeightsUnverifiable, match="no digest"):
        published_digests("acme/sam", COMMIT)


def test_a_file_in_a_format_never_fetched_is_neither_expected_nor_read(
    hub: FakeHub, cached: Path
) -> None:
    """A pickle checkpoint beside the safetensors is not downloaded, so a check
    neither demands a digest for it nor reads it."""
    naked = FakeSibling("pytorch_model.bin", b"x", lfs=False)
    naked.blob_id = None
    hub.files["pytorch_model.bin"] = naked
    assert {one.path for one in published_digests("acme/sam", COMMIT)} == {
        "model.safetensors",
        "config.json",
    }


# --- the intact path ----------------------------------------------------------


def test_an_intact_snapshot_leaves_the_connection_alone_and_says_what_it_read(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub, cached: Path
) -> None:
    """Success is no transition at all, plus the two numbers the job publishes."""
    made = a_ready_local(connections)
    report = check_integrity(workspace, made.id)
    assert report.files_checked == 2
    assert report.bytes_read == len(WEIGHTS) + len(CONFIG)
    assert connections.get(made.id).setup_state is ConnectionSetupState.READY
    assert (cached / "model.safetensors").exists()


def test_every_file_is_reported_as_it_is_read(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub, cached: Path
) -> None:
    """A real total, unlike the download — this loop knows how many are left."""
    seen: list[tuple[int, int]] = []
    check_integrity(
        workspace, a_ready_local(connections).id, on_file=lambda d, t: seen.append((d, t))
    )
    assert seen == [(1, 2), (2, 2)]


# --- damage, read-only ---------------------------------------------------------


def tree_of(root: Path) -> dict[str, tuple[str, bytes]]:
    """Every entry under ``root``: symlinks by target, files by content."""
    found: dict[str, tuple[str, bytes]] = {}
    for path in sorted(root.rglob("*")):
        key = str(path.relative_to(root))
        if path.is_symlink():
            found[key] = ("link", os.readlink(path).encode())
        elif path.is_file():
            found[key] = ("file", path.read_bytes())
        else:
            found[key] = ("dir", b"")
    return found


def test_one_wrong_byte_is_reported_by_name_and_nothing_is_removed(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub: FakeHub,
    cached: Path,
    hub_cache: Path,
) -> None:
    """The failure path over a real blob on a real disk: a verdict, never a deletion."""
    made = a_ready_local(connections)
    blob = Path(os.path.realpath(cached / "model.safetensors"))
    blob.write_bytes(WEIGHTS[:-1] + b"\xff")
    before = tree_of(hub_cache)

    with pytest.raises(WeightsDamaged, match="model.safetensors") as raised:
        check_integrity(workspace, made.id)

    assert "Nothing was removed" in str(raised.value)
    assert "repair" in str(raised.value)
    assert tree_of(hub_cache) == before, "a read-only check changed the shared cache"
    assert connections.get(made.id).setup_state is ConnectionSetupState.NOT_SET_UP
    assert [one.path for one in recorded_damage("acme/sam", COMMIT)] == ["model.safetensors"]


def test_an_intact_check_changes_nothing_in_the_shared_cache(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub: FakeHub,
    cached: Path,
    hub_cache: Path,
) -> None:
    made = a_ready_local(connections)
    before = tree_of(hub_cache)
    check_integrity(workspace, made.id)
    assert tree_of(hub_cache) == before
    assert recorded_damage("acme/sam", COMMIT) == ()


def test_a_file_that_is_simply_gone_is_incomplete_rather_than_damaged(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub: FakeHub,
    cached: Path,
    hub_cache: Path,
) -> None:
    """A distinct verdict: a plain download is the remedy, so nothing is recorded."""
    made = a_ready_local(connections)
    (cached / "config.json").unlink()
    before = tree_of(hub_cache)

    with pytest.raises(WeightsIncomplete, match="config.json"):
        check_integrity(workspace, made.id)

    assert tree_of(hub_cache) == before
    assert connections.get(made.id).setup_state is ConnectionSetupState.NOT_SET_UP
    assert recorded_damage("acme/sam", COMMIT) == ()


def test_partial_data_in_a_present_file_is_damage(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub, cached: Path
) -> None:
    """A file cut short is present and wrong, which is damage, not absence."""
    made = a_ready_local(connections)
    Path(os.path.realpath(cached / "model.safetensors")).write_bytes(WEIGHTS[: len(WEIGHTS) // 2])
    with pytest.raises(WeightsDamaged, match="model.safetensors"):
        check_integrity(workspace, made.id)


def test_the_verdict_is_recorded_before_the_connection_is_stood_down(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub: FakeHub,
    cached: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A crash between the two writes must leave a row every load already refuses."""
    made = a_ready_local(connections)
    Path(os.path.realpath(cached / "model.safetensors")).write_bytes(WEIGHTS[:-1] + b"\xff")

    seen: list[int] = []
    original = InferenceConnectionService.record_weights_missing

    def spy(self: InferenceConnectionService, connection_id: Any) -> Any:
        seen.append(len(recorded_damage("acme/sam", COMMIT)))
        return original(self, connection_id)

    monkeypatch.setattr(InferenceConnectionService, "record_weights_missing", spy)
    with pytest.raises(WeightsDamaged):
        check_integrity(workspace, made.id)
    assert seen == [1], "the connection was stood down before the verdict was recorded"


def test_a_passing_check_clears_a_standing_verdict(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub, cached: Path
) -> None:
    """Repaired elsewhere — by another workspace or another application."""
    made = a_ready_local(connections)
    record_damage("acme/sam", COMMIT, published_digests("acme/sam", COMMIT)[:1])
    check_integrity(workspace, made.id)
    assert recorded_damage("acme/sam", COMMIT) == ()


def test_checking_again_after_a_verdict_is_refused_rather_than_repeated(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub, cached: Path
) -> None:
    """The connection is `not_set_up` after the first verdict, where checking is not legal."""
    made = a_ready_local(connections)
    (cached / "config.json").unlink()
    with pytest.raises(WeightsIncomplete):
        check_integrity(workspace, made.id)
    with pytest.raises(InferenceConnectionNotCheckable, match="download"):
        check_integrity(workspace, made.id)


def test_a_verdict_drops_the_loaded_copies_of_that_snapshot_only(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub: FakeHub,
    cached: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pool = ProviderPool()
    monkeypatch.setattr(integrity_module, "resident", lambda: pool)
    monkeypatch.setattr(providers_module, "provider_for", lambda *_a, **_k: object())
    made = a_ready_local(connections)
    other = connections.record_weights_ready(
        connections.create(
            "other-model",
            connection_type=ConnectionType.LOCAL,
            model_id="acme/other",
            model_revision=COMMIT,
            device="cpu",
            precision="fp32",
        ).id
    )
    pool.get(made, workspace_root=workspace.root)
    pool.get(other, workspace_root=workspace.root)
    assert len(pool) == 2

    Path(os.path.realpath(cached / "model.safetensors")).write_bytes(b"rot")
    with pytest.raises(WeightsDamaged):
        check_integrity(workspace, made.id)

    assert len(pool) == 1
    builds = pool.builds
    pool.get(other, workspace_root=workspace.root)
    assert pool.builds == builds, "an unrelated model was dropped"


def test_a_verdict_written_anywhere_makes_a_held_provider_rebuild(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another process's verdict cannot call ``evict`` here; the key sees it instead."""
    pool = ProviderPool()
    monkeypatch.setattr(providers_module, "provider_for", lambda *_a, **_k: object())
    made = a_ready_local(connections)
    pool.get(made, workspace_root=workspace.root)
    pool.get(made, workspace_root=workspace.root)
    assert pool.builds == 1

    record_damage("acme/sam", COMMIT, ())
    pool.get(made, workspace_root=workspace.root)
    assert pool.builds == 2


def test_a_standing_verdict_refuses_to_load_in_every_workspace(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub: FakeHub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A ready row elsewhere does not get the damaged snapshot served silently."""
    monkeypatch.setattr(providers_module, "require", lambda: None)
    made = a_ready_local(connections)
    record_damage("acme/sam", COMMIT, published_digests("acme/sam", COMMIT)[:1])
    with pytest.raises(WeightsDamaged, match="repair"):
        provider_for(made, workspace_root=workspace.root)


def test_a_check_waits_for_another_operation_on_the_same_snapshot(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub: FakeHub,
    cached: Path,
) -> None:
    """A repair or download elsewhere holds the snapshot; the check reads nothing until it ends."""
    made = a_ready_local(connections)
    said: list[str] = []
    files: list[tuple[int, int]] = []
    done = threading.Event()

    def check() -> None:
        check_integrity(
            workspace, made.id, on_progress=said.append, on_file=lambda d, t: files.append((d, t))
        )
        done.set()

    with snapshot_lock("acme/sam", COMMIT):
        thread = threading.Thread(target=check)
        thread.start()
        deadline = time.monotonic() + 10
        while not said and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.2)
        assert files == [], "the check read files while another operation held the snapshot"
        assert any("waiting" in line for line in said)
    assert done.wait(timeout=30)
    thread.join(timeout=10)
    assert files == [(1, 2), (2, 2)]


# --- what is not a verdict ----------------------------------------------------


def test_a_hub_that_cannot_be_reached_is_unverifiable_and_changes_nothing(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub: FakeHub,
    cached: Path,
    hub_cache: Path,
) -> None:
    """An absence of evidence, kept apart from evidence of absence."""
    made = a_ready_local(connections)
    hub.fail = RuntimeError("name resolution failed")
    before = tree_of(hub_cache)

    with pytest.raises(WeightsUnverifiable, match="Nothing was"):
        check_integrity(workspace, made.id)

    assert connections.get(made.id).setup_state is ConnectionSetupState.READY
    assert tree_of(hub_cache) == before
    assert recorded_damage("acme/sam", COMMIT) == ()


# --- the digests recorded at download -----------------------------------------


def _record(workspace: WorkspaceService, hub: FakeHub) -> Path | None:
    return record_digests(
        digest_records_dir(), "acme/sam", COMMIT, published_digests("acme/sam", COMMIT)
    )


def test_a_recorded_snapshot_is_checked_without_the_hub(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub, cached: Path
) -> None:
    made = a_ready_local(connections)
    assert _record(workspace, hub) is not None
    hub.lookups = 0
    hub.fail = RuntimeError("offline")

    report = check_integrity(workspace, made.id)

    assert report.files_checked == 2
    assert hub.lookups == 0


def test_the_recorded_digest_wins_over_what_the_hub_lists_later(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub, cached: Path
) -> None:
    made = a_ready_local(connections)
    _record(workspace, hub)
    swapped = WEIGHTS[:-1] + b"\xff"
    Path(os.path.realpath(cached / "model.safetensors")).write_bytes(swapped)
    hub.files["model.safetensors"] = FakeSibling("model.safetensors", swapped, lfs=True)

    with pytest.raises(WeightsDamaged, match="model.safetensors"):
        check_integrity(workspace, made.id)


def test_a_record_is_written_once(workspace: WorkspaceService, hub: FakeHub) -> None:
    target = _record(workspace, hub)
    assert target is not None
    before = target.read_bytes()
    hub.files["config.json"] = FakeSibling("config.json", b"{}", lfs=False)
    assert _record(workspace, hub) == target
    assert target.read_bytes() == before


@pytest.mark.parametrize("path", ["../escape.bin", "/etc/passwd", "a\\b"])
def test_a_record_naming_a_path_outside_the_repository_is_ignored(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub: FakeHub,
    cached: Path,
    path: str,
) -> None:
    made = a_ready_local(connections)
    target = _record(workspace, hub)
    assert target is not None
    raw = json.loads(target.read_text())
    raw["files"][0]["path"] = path
    target.write_text(json.dumps(raw))
    assert recorded_digests(digest_records_dir(), "acme/sam", COMMIT) is None

    hub.lookups = 0
    said: list[str] = []
    check_integrity(workspace, made.id, on_progress=said.append)
    assert hub.lookups > 0, "an unusable record should fall back to the hub"
    assert any("could not be used" in line for line in said)
    assert not any("no digests were recorded" in line for line in said)


def test_a_missing_record_says_none_was_recorded(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub, cached: Path
) -> None:
    made = a_ready_local(connections)
    said: list[str] = []
    check_integrity(workspace, made.id, on_progress=said.append)
    assert any("no digests were recorded" in line for line in said)


def test_writing_a_record_leaves_no_partial_file(workspace: WorkspaceService, hub: FakeHub) -> None:
    target = _record(workspace, hub)
    assert target is not None
    assert [p.name for p in target.parent.iterdir()] == [target.name]


def test_no_record_for_a_revision_that_is_not_a_commit(tmp_path: Path) -> None:
    assert record_path(tmp_path, "acme/sam", "main") is None
    assert record_path(tmp_path, "../acme", COMMIT) is None
    assert record_digests(tmp_path, "acme/sam", "main", ()) is None


# --- the gate -----------------------------------------------------------------


def test_a_connection_whose_weights_never_arrived_has_nothing_to_check(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub
) -> None:
    """Refused, and the sentence names the download that would make it checkable."""
    made = connections.create(
        "unfetched",
        connection_type=ConnectionType.LOCAL,
        model_id="acme/sam",
        model_revision=COMMIT,
        device="cpu",
        precision="fp32",
    )
    with pytest.raises(InferenceConnectionNotCheckable, match="download them first"):
        check_integrity(workspace, made.id)
    assert hub.lookups == 0, "the hub was asked about a connection with nothing to check"


def test_an_http_connection_has_no_files_here_to_check(
    connections: InferenceConnectionService, workspace: WorkspaceService, hub: FakeHub
) -> None:
    """A different sentence, because it is a different remedy — there is none."""
    made = connections.create(
        "remote",
        connection_type=ConnectionType.HTTP,
        model_id="acme/sam",
        model_revision=COMMIT,
        endpoint_url="https://example.invalid/predict",
    )
    with pytest.raises(InferenceConnectionNotCheckable, match="runs elsewhere"):
        check_integrity(workspace, made.id)


def test_an_unknown_connection_is_not_found(workspace: WorkspaceService, hub: FakeHub) -> None:
    """The gate resolves before it decides, like every other one."""
    with pytest.raises(InferenceConnectionNotFound):
        check_integrity(workspace, uuid4())
