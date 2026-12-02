"""The VisionSet lock over one snapshot of the shared cache, the damage verdict, and
the lifecycle operations that must never reach shared weights."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from tests.inference.test_integrity import COMMIT, CONFIG, WEIGHTS, _cache, tree_of

from visionset.inference.digests import Digest, PublishedDigest
from visionset.inference.hub_cache import metadata_dir
from visionset.inference.snapshot_guard import (
    clear_damage,
    lock_path,
    record_damage,
    recorded_damage,
    snapshot_lock,
    verdict_path,
    verdict_stamp,
)
from visionset.kernel.domain import ConnectionType
from visionset.kernel.services import (
    InferenceConnectionService,
    ProjectService,
    WorkspaceService,
)

_HOLDER = """
import os, sys
from types import SimpleNamespace
from visionset.inference import hub_cache
real = hub_cache.imported
def imported(name):
    if name == "huggingface_hub.constants":
        return SimpleNamespace(HF_HUB_CACHE=os.environ["HF_HUB_CACHE"])
    return real(name)
hub_cache.imported = imported
from visionset.inference.snapshot_guard import snapshot_lock
with snapshot_lock(sys.argv[1], sys.argv[2]):
    print("held", flush=True)
    sys.stdin.read()
"""

ONE = PublishedDigest(path="model.safetensors", digest=Digest.SHA256, value="0" * 64)


def test_the_lock_and_the_verdict_live_outside_the_hub_cache(hub_cache: Path) -> None:
    for path in (lock_path("acme/sam", COMMIT), verdict_path("acme/sam", COMMIT)):
        assert path.is_relative_to(metadata_dir())
        assert not path.is_relative_to(hub_cache)


def test_two_threads_on_one_snapshot_never_overlap() -> None:
    inside = 0
    overlapped = False
    guard = threading.Lock()

    def work() -> None:
        nonlocal inside, overlapped
        with snapshot_lock("acme/sam", COMMIT):
            with guard:
                inside += 1
                overlapped = overlapped or inside > 1
            time.sleep(0.05)
            with guard:
                inside -= 1

    threads = [threading.Thread(target=work) for _ in range(4)]
    for one in threads:
        one.start()
    for one in threads:
        one.join(timeout=30)
    assert not overlapped


def test_different_snapshots_do_not_wait_for_each_other() -> None:
    entered = threading.Event()

    def other() -> None:
        with snapshot_lock("acme/sam", "1" * 40):
            entered.set()

    with snapshot_lock("acme/sam", COMMIT):
        thread = threading.Thread(target=other)
        thread.start()
        assert entered.wait(timeout=10), "an unrelated revision waited on this one"
        thread.join(timeout=10)


def test_another_process_holding_the_snapshot_makes_this_one_wait() -> None:
    """Independent workspaces are independent processes; they serialise too."""
    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLDER, "acme/sam", COMMIT],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=dict(os.environ),
    )
    said: list[str] = []
    acquired = threading.Event()

    def take() -> None:
        with snapshot_lock("acme/sam", COMMIT, on_wait=said.append):
            acquired.set()

    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "held"
        thread = threading.Thread(target=take)
        thread.start()
        assert not acquired.wait(timeout=0.5), "the lock did not hold across processes"
        assert said and "waiting" in said[0]
        assert holder.stdin is not None
        holder.stdin.close()
        holder.wait(timeout=30)
        assert acquired.wait(timeout=10)
        thread.join(timeout=10)
    finally:
        holder.kill()
        holder.wait(timeout=30)


def test_a_verdict_round_trips_and_clears() -> None:
    assert recorded_damage("acme/sam", COMMIT) == ()
    assert verdict_stamp("acme/sam", COMMIT) is None
    record_damage("acme/sam", COMMIT, [ONE])
    first = verdict_stamp("acme/sam", COMMIT)
    assert recorded_damage("acme/sam", COMMIT) == (ONE,)
    assert recorded_damage("acme/sam", "1" * 40) == ()

    assert clear_damage("acme/sam", COMMIT) is not None
    assert recorded_damage("acme/sam", COMMIT) == ()
    assert verdict_stamp("acme/sam", COMMIT) not in (None, first)


def test_clearing_without_a_verdict_writes_nothing_unless_asked() -> None:
    assert clear_damage("acme/sam", COMMIT) is None
    assert verdict_stamp("acme/sam", COMMIT) is None
    assert clear_damage("acme/sam", COMMIT, always=True) is not None
    assert verdict_stamp("acme/sam", COMMIT) is not None


def test_an_unreadable_verdict_is_not_read_as_damage() -> None:
    target = verdict_path("acme/sam", COMMIT)
    target.parent.mkdir(parents=True)
    target.write_text("{not json")
    assert recorded_damage("acme/sam", COMMIT) == ()


def test_deleting_a_connection_a_project_or_a_workspace_leaves_shared_weights(
    hub_cache: Path, tmp_path: Path
) -> None:
    """Weights are the user's, shared with every workspace; no lifecycle reaches them."""
    _cache(
        hub_cache,
        "acme/sam",
        {"model.safetensors": WEIGHTS, "config.json": CONFIG},
        lfs={"model.safetensors"},
    )
    record_damage("acme/sam", COMMIT, [ONE])
    shared = tree_of(hub_cache.parent)

    root = tmp_path / "ws"
    with WorkspaceService.init(root, name="lifecycle") as workspace:
        connections = InferenceConnectionService(workspace)
        made = connections.create(
            "local-sam",
            connection_type=ConnectionType.LOCAL,
            model_id="acme/sam",
            model_revision=COMMIT,
            device="cpu",
            precision="fp32",
        )
        connections.record_weights_ready(made.id)
        connections.delete(made.id)
        projects = ProjectService(workspace)
        projects.delete(projects.create("doomed").id, confirm=True)
    shutil.rmtree(root)

    assert tree_of(hub_cache.parent) == shared
