# usage: uv run pytest tests/jobs/test_prelabel_interruptions.py
"""A pre-label run stopped, failed or killed part-way: what it leaves is whole frames,
and what runs next finishes the batch without touching what a person reviewed."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import Executor, Future
from typing import Any
from uuid import UUID

import pytest
from tests.inference.test_prelabel import Fixture, _open_over

import visionset.inference.prelabel as prelabel_engine
from visionset.inference.prelabel import pre_label
from visionset.jobs import JobRunner, prelabel
from visionset.jobs.runner import ORPHAN_REASON
from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    AssetProgress,
    BackgroundJob,
    BackgroundJobSpec,
    BackgroundJobState,
)

ASSETS = 4


class InlineExecutor(Executor):
    def submit(  # type: ignore[override]
        self, fn: Any, /, *args: Any, **kwargs: Any
    ) -> Future[Any]:
        future: Future[Any] = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as exc:  # noqa: BLE001 — mirrors a real pool
            future.set_exception(exc)
        return future


@pytest.fixture()
def world(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, asset_count=ASSETS)
    monkeypatch.setattr(prelabel_engine, "resident", lambda: fixture.pool)
    yield fixture
    fixture.close()


def enqueue(world: Fixture, *, replace: bool = False) -> BackgroundJob:
    return world.workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=PRE_LABEL_JOB_TYPE,
            payload=prelabel.payload_for(
                world.job_id,
                world.batch.id,
                world.connection.id,
                0.35,
                replace_model_labels=replace,
            ),
            idempotent=True,
        )
    )


def runner_of(world: Fixture) -> JobRunner:
    return JobRunner(
        world.workspace.job_queue,
        world.workspace.root,
        event_bus=world.workspace.event_bus,
        workers=1,
        progress_min_interval_s=0,
        executor_factory=lambda _: InlineExecutor(),
    )


def settled(world: Fixture, job: BackgroundJob) -> BackgroundJob:
    stored = world.workspace.job_queue.get(job.id)
    assert stored is not None
    return stored


def label_ids(world: Fixture) -> dict[UUID, list[UUID]]:
    return {a: [x.id for x in world.annotations_on(a)] for a in world.assets}


def the_nth_forward_pass(world: Fixture, nth: int, then: Any) -> None:
    seen: list[UUID] = []

    def hook(asset_id: UUID) -> None:
        seen.append(asset_id)
        if len(seen) == nth:
            then()

    world.pool.on_asset = hook


def test_a_cancel_during_a_forward_pass_lands_between_whole_frames(world: Fixture) -> None:
    queued = enqueue(world)
    the_nth_forward_pass(world, 2, lambda: world.workspace.job_queue.request_cancel(queued.id))

    runner_of(world).drain()

    assert settled(world, queued).state is BackgroundJobState.CANCELLED
    progress = world.job().progress
    done, untouched = world.assets[:2], world.assets[2:]
    assert [progress[a] for a in done] == [AssetProgress.PRE_LABELED] * 2
    assert [progress[a] for a in untouched] == [AssetProgress.UNANNOTATED] * 2
    assert [len(world.annotations_on(a)) for a in done] == [1, 1]
    assert [world.annotations_on(a) for a in untouched] == [[], []]


def test_a_forward_pass_that_raises_leaves_its_frame_unwritten_and_fails_the_row(
    world: Fixture,
) -> None:
    queued = enqueue(world)

    def explode() -> None:
        raise RuntimeError("the model fell over")

    the_nth_forward_pass(world, 2, explode)

    runner_of(world).drain()

    row = settled(world, queued)
    assert row.state is BackgroundJobState.FAILED
    assert "the model fell over" in (row.error or "")
    progress = world.job().progress
    assert progress[world.assets[0]] is AssetProgress.PRE_LABELED
    assert [progress[a] for a in world.assets[1:]] == [AssetProgress.UNANNOTATED] * 3
    assert [world.annotations_on(a) for a in world.assets[1:]] == [[], [], []]


def test_a_run_after_a_failed_one_finishes_the_batch_and_leaves_the_first_frame_alone(
    world: Fixture,
) -> None:
    enqueue(world)
    the_nth_forward_pass(world, 2, lambda: (_ for _ in ()).throw(RuntimeError("down")))
    runner_of(world).drain()
    first = label_ids(world)[world.assets[0]]

    world.pool.on_asset = None
    again = enqueue(world)
    runner_of(world).drain()

    assert settled(world, again).state is BackgroundJobState.SUCCEEDED
    assert label_ids(world)[world.assets[0]] == first
    assert [len(ids) for ids in label_ids(world).values()] == [1] * ASSETS


def a_crash_after(world: Fixture, frames: int, *, replace: bool = False) -> BackgroundJob:
    """The row a killed process leaves: claimed, running, ``frames`` frames written."""
    queued = enqueue(world, replace=replace)
    world.workspace.job_queue.claim("a-process-that-is-gone")
    stops = iter([False] * frames + [True])
    pre_label(
        world.workspace,
        job_id=world.job_id,
        connection_id=world.connection.id,
        should_stop=lambda: next(stops),
        pool=world.pool,
    )
    assert [world.job().progress[a] for a in world.assets[:frames]] == [
        AssetProgress.PRE_LABELED
    ] * frames
    return queued


def test_a_restart_collects_the_frames_the_dead_run_never_reached(world: Fixture) -> None:
    dead = a_crash_after(world, 2)
    world.jobs.mark(world.job_id, world.assets[0], AssetProgress.ANNOTATED)
    before = label_ids(world)

    world.workspace.job_queue.sweep_orphans(reason=ORPHAN_REASON)
    assert runner_of(world).drain() == 1

    assert settled(world, dead).state is BackgroundJobState.FAILED
    after = label_ids(world)
    assert after[world.assets[0]] == before[world.assets[0]]
    assert after[world.assets[1]] == before[world.assets[1]]
    assert [len(ids) for ids in after.values()] == [1] * ASSETS
    progress = world.job().progress
    assert progress[world.assets[0]] is AssetProgress.ANNOTATED
    assert [progress[a] for a in world.assets[1:]] == [AssetProgress.PRE_LABELED] * 3

    world.workspace.job_queue.sweep_orphans(reason=ORPHAN_REASON)
    assert runner_of(world).drain() == 0
    assert label_ids(world) == after


def test_a_replacing_restart_keeps_every_label_a_person_reviewed(world: Fixture) -> None:
    a_crash_after(world, 3, replace=True)
    reviewed_here, reviewed_elsewhere, unreviewed, fresh = world.assets
    world.jobs.mark(world.job_id, reviewed_here, AssetProgress.ANNOTATED)
    _, other = _open_over(world, "A", [reviewed_elsewhere])
    world.jobs.mark(other, reviewed_elsewhere, AssetProgress.ANNOTATED)
    before = label_ids(world)

    world.workspace.job_queue.sweep_orphans(reason=ORPHAN_REASON)
    assert runner_of(world).drain() == 1

    after = label_ids(world)
    assert after[reviewed_here] == before[reviewed_here]
    assert after[reviewed_elsewhere] == before[reviewed_elsewhere]
    assert after[unreviewed] != before[unreviewed]
    assert [len(ids) for ids in after.values()] == [1] * ASSETS
    assert world.job().progress[fresh] is AssetProgress.PRE_LABELED
