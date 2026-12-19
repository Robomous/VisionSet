# usage: from visionset.jobs import JobRunner
"""The embedded dispatcher: one thread that claims, one pool that runs.

```
FastAPI process
 ├─ dispatcher thread ── claim() ── submit ── watch the future ── finish()
 └─ ProcessPoolExecutor(spawn, initializer=initialize_worker)
      each worker: logging to stderr + one open workspace per root
```

**A thread claims and a process runs, and the split is the whole design.**
Claiming is a SQLite statement measured in microseconds; running is a decode pass
over five thousand files or an exporter walking a manifest. Putting the second in
a thread is what `server/runner.py` did, and it is why this exists: CPU-bound work
in the API process competes with request handling for one GIL.

**``spawn``, pinned.** ``fork`` is disqualified rather than merely discouraged: the
metadata store keeps a live ``QueuePool`` connection, and a forked child that
inherits an open SQLite handle can corrupt the file. Pinning the context also makes
Linux behave like macOS and Windows — and like Python 3.14, where ``spawn`` becomes
the default — so the thing CI exercises is the thing a laptop runs.

**One worker by default, and that is a property of the store rather than a knob.**
`server/runner.py` argued this and was right: SQLite has one writer, and a run
writes progress as it goes. `VISIONSET_JOB_WORKERS` will take a larger number and
the contention then degrades to ``WorkspaceBusy`` — a 503 with ``Retry-After``,
which is defined behaviour — but the shipped default is one.

**Nothing is started at import, and nothing is started by construction.**
:meth:`start` is called from the application's lifespan, which is also the first
place a ``ProcessPoolExecutor`` may safely exist: building one at import time under
``spawn`` is how a child re-executes its parent's module and forks a second
application. :meth:`stop` runs in the lifespan's closing half, **before** the
workspace handle closes — the order `main.py` already documents, for the reason it
documents: a run in flight holds the workspace.
"""

from __future__ import annotations

import logging
import multiprocessing
import threading
from collections.abc import Callable
from concurrent.futures import BrokenExecutor, Executor, Future, ProcessPoolExecutor
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

from visionset.jobs._tracking import (
    RECONCILED_SERVER_RESTART,
    RECONCILED_WORKER_LOST,
    TAG_EXECUTION_ID,
    TAG_JOB_ID,
    AttemptTracking,
    reconcile,
)
from visionset.jobs._worker import WorkerResult, execute
from visionset.jobs.context import initialize_worker
from visionset.jobs.registry import resolve
from visionset.kernel.adapters.process_owner import DISPATCHER_KIND, owner_tag
from visionset.kernel.domain import (
    BackgroundJob,
    BackgroundJobFailed,
    BackgroundJobOutcome,
    BackgroundJobState,
    BackgroundJobSucceeded,
)
from visionset.kernel.errors import UnknownJobType, VisionSetError
from visionset.kernel.ports import EventBus, JobQueue
from visionset.tracking import TrackingSettings

_logger: Final = logging.getLogger(__name__)

#: How long the dispatcher sleeps when it finds nothing to claim.
#:
#: Half a second. An enqueue nudges the thread awake, so this interval only
#: governs the case nobody is watching — a job re-queued by the orphan sweep, or a
#: wake-up that raced a claim. Long enough to be free, short enough that the
#: fallback is never the thing a person waits on.
DEFAULT_POLL_INTERVAL_S: Final = 0.5

#: The default pool size. See the module docstring: a property of the store.
DEFAULT_WORKERS: Final = 1

#: The kind a dispatcher's claim names in ``worker`` before its host and process.
DISPATCHER_WORKER: Final = DISPATCHER_KIND

#: What a job's ``error`` says when the server died holding it.
ORPHAN_REASON: Final = "the server stopped while this job was running"


def _spawn_pool(workers: int) -> Executor:
    """The real executor. Its own function so a test can pass a different one."""
    return ProcessPoolExecutor(
        max_workers=workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=initialize_worker,
    )


class JobRunner:
    """Claims queued work and runs it in a pool, for the life of one application.

    ``executor_factory`` is the seam. The default builds the ``spawn`` pool above;
    a test passes something that runs inline, which is what keeps the dispatcher's
    own logic — claiming, settling, cancelling, announcing — testable without
    paying interpreter startup for every assertion. One integration test uses the
    real pool, because a seam that is never exercised is a seam that has drifted.
    """

    def __init__(
        self,
        queue: JobQueue,
        workspace_root: Path,
        *,
        event_bus: EventBus | None = None,
        workers: int = DEFAULT_WORKERS,
        poll_interval_s: float = DEFAULT_POLL_INTERVAL_S,
        progress_min_interval_s: float = 0.5,
        executor_factory: Callable[[int], Executor] | None = None,
        error_code: Callable[[BaseException], str | None] | None = None,
        tracking: TrackingSettings | None = None,
    ) -> None:
        self._queue = queue
        self._root = workspace_root
        self._events = event_bus
        #: Names the code a failure settles under — the same one the request
        #: path would answer for that exception. Handed in rather than looked
        #: up, because the table lives with the surface that publishes codes
        #: and this package imports no surface. ``None`` means nothing is named.
        self._error_code = error_code
        #: Whether each execution attempt opens a tracking run. Settings, never a
        #: tracker: a worker builds its own. ``None`` and disabled are the same.
        self._tracking = tracking if tracking is not None and tracking.mlflow_enabled else None
        self._workers = max(1, workers)
        self._poll_interval_s = poll_interval_s
        self._progress_min_interval_s = progress_min_interval_s
        self._executor_factory = executor_factory or _spawn_pool
        #: The ``worker`` every claim names: this process, so a row a crashed
        #: server held reads as gone and one a live server holds is never swept.
        self._worker = owner_tag(DISPATCHER_WORKER)

        self._executor: Executor | None = None
        #: Guards every swap of ``_executor``. Never held across a ``shutdown``.
        self._pool_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()
        #: Set by :meth:`wake` and by a finishing job, so the loop reacts at once
        #: instead of after an interval. Cleared at the top of every pass.
        self._nudge = threading.Event()
        #: How many jobs are in flight. A semaphore rather than a counter because
        #: the dispatcher must *block* on a full pool rather than spin: without it
        #: the loop would claim faster than the pool drains, and every claimed job
        #: would sit ``running`` in the database while queued in memory — which is
        #: precisely the state ``sweep_orphans`` cannot tell from a crash.
        self._slots = threading.Semaphore(self._workers)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """Sweep orphans, build the pool, and begin claiming. Idempotent.

        **The sweep happens before the first claim and before the pool exists**,
        which is what makes it exact: any row still ``running`` at this instant
        belongs to a process that is gone, because this process has not started
        one. See ``JobQueue.sweep_orphans`` for why that licenses shipping no
        lease column.
        """
        if self.running:
            return
        orphans = self._queue.sweep_orphans(reason=ORPHAN_REASON)
        if orphans:
            _logger.warning("settled %d job(s) left running by a previous process", len(orphans))
            for orphan in orphans:
                reconcile(self._tracking, {TAG_JOB_ID: str(orphan.id)}, RECONCILED_SERVER_RESTART)
        self._stopping.clear()
        with self._pool_lock:
            self._executor = self._executor_factory(self._workers)
        self._thread = threading.Thread(target=self._loop, name="visionset-dispatcher", daemon=True)
        self._thread.start()

    def wake(self) -> None:
        """Tell the dispatcher there may be work. Cheap, and safe to over-call.

        Called by whoever enqueues, so a launched job starts now rather than at
        the next poll. It is a hint and never a requirement: a runner that missed
        every nudge still drains the queue on its interval, which is what keeps
        the orphan sweep's re-enqueues from needing a caller.
        """
        self._nudge.set()

    def stop(self, *, timeout: float | None = None) -> None:
        """Stop claiming, drain what is in flight, and release the pool.

        ``wait=True``: a job already running holds the workspace, and pulling the
        store out from under it is what the lifespan's documented ordering exists
        to prevent. ``cancel_futures=True``: anything merely *queued* in the pool
        has not started, so dropping it is free — but note that it was already
        claimed, so it is ``running`` in the database and the next start's sweep
        is what settles it.
        """
        self._stopping.set()
        self._nudge.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=timeout)
        with self._pool_lock:
            executor, self._executor = self._executor, None
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)

    # --- the loop ----------------------------------------------------------

    def _loop(self) -> None:
        while not self._stopping.is_set():
            # Acquired *before* claiming, so a full pool never turns into rows
            # marked running with nothing running them.
            if not self._slots.acquire(timeout=self._poll_interval_s):
                continue
            if not self._claim_and_dispatch():
                self._wait()

    def _claim_and_dispatch(self) -> bool:
        """One pass with a slot already held. Returns whether a job was taken.

        The slot is released here when nothing was claimed, and by
        :meth:`_settle` when something was — so every acquire has exactly one
        release on every path, which is the property a leak here would break
        silently: the pool would look full forever and the dispatcher would
        stop claiming with no error anywhere.
        """
        job = None
        try:
            job = self._claim()
        finally:
            if job is None:
                self._slots.release()
        if job is None:
            return False
        self._dispatch(job)
        return True

    def drain(self) -> int:
        """Claim and run everything queued, on the **calling** thread. Returns the count.

        The synchronous face of :meth:`_loop`, and it exists for two callers that
        are the same shape: a test, which wants a job to have finished by the time
        the line after it runs, and a future ``visionset jobs run-once`` for a
        deployment that would rather schedule the process than host a dispatcher.

        With the default pool this still hands work to a worker and blocks on the
        slot coming back; with an inline executor it runs the handler here. Either
        way nothing is left in flight when it returns, because a slot is only
        released once a job has settled.

        It does **not** need :meth:`start`: no thread, no orphan sweep, no pool of
        its own beyond whatever the factory builds. A runner that has been started
        may still be drained, and the two simply compete for slots.
        """
        with self._pool_lock:
            if self._executor is None:
                self._executor = self._executor_factory(self._workers)
        taken = 0
        while True:
            self._slots.acquire()
            # Releases the slot itself when it claims nothing, so the loop leaves
            # holding none.
            if not self._claim_and_dispatch():
                break
            taken += 1
        # Everything dispatched above still holds a slot until it settles, so
        # taking all of them is how this waits without a sleep or a poll — the
        # discipline ``tests/kernel/test_concurrency.py`` set. They go straight
        # back, because a drained runner is a runner ready to claim again.
        for _ in range(self._workers):
            self._slots.acquire()
        for _ in range(self._workers):
            self._slots.release()
        return taken

    def _claim(self) -> BackgroundJob | None:
        if self._stopping.is_set():
            return None
        try:
            return self._queue.claim(self._worker)
        except VisionSetError:
            # A busy or damaged store. Logged at debug because contention is
            # ordinary here — the poll runs forever — and the remedy is the next
            # pass, which is already scheduled.
            _logger.debug("could not claim a job", exc_info=True)
            return None

    def _wait(self) -> None:
        self._nudge.wait(timeout=self._poll_interval_s)
        self._nudge.clear()

    def _dispatch(self, job: BackgroundJob) -> None:
        """Submit a claimed job, or settle it here if it can never run.

        An unknown type is settled **now** rather than submitted: sending it to a
        worker would spend an interpreter startup to reach the same conclusion,
        and the traceback would come back through a future instead of as the
        sentence ``UnknownJobType`` already writes.
        """
        try:
            ref = resolve(job.type)
        except UnknownJobType as exc:
            self._settle_failure(job, str(exc))
            self._slots.release()
            return

        executor = self._executor
        if executor is None:  # stopped between the claim and here
            self._slots.release()
            return
        tracking = self._attempt_tracking(job, ref.type)

        def submit(pool: Executor) -> Future[WorkerResult]:
            return pool.submit(
                execute,
                ref,
                self._root,
                job.id,
                dict(job.payload),
                self._progress_min_interval_s,
                tracking,
                job.worker,
            )

        try:
            try:
                future = submit(executor)
            except BrokenExecutor:
                # A worker died since the pool last ran anything. This job never
                # reached it, so it gets one try on a fresh pool before it fails.
                fresh = self._replace_broken_pool(executor)
                if fresh is None:
                    raise
                executor = fresh
                future = submit(executor)
        except (BrokenExecutor, RuntimeError) as exc:
            # RuntimeError is what an already-shut-down executor raises.
            self._settle_failure(job, f"the worker pool would not accept the job: {exc}")
            self._slots.release()
            return
        execution_id = None if tracking is None else tracking.execution_id
        future.add_done_callback(lambda done: self._settle(job, done, execution_id, executor))

    def _replace_broken_pool(self, broken: Executor) -> Executor | None:
        """Swap in a fresh pool if ``broken`` is still the current one; return the current pool.

        Identity, not state, decides: every future of a dead pool fails at once, and
        only the first of their callbacks may rebuild. Nothing is rebuilt once
        :meth:`stop` has begun. Returns ``None`` when there is no pool to submit to.
        """
        with self._pool_lock:
            if self._executor is not broken or self._stopping.is_set():
                return self._executor
            try:
                self._executor = self._executor_factory(self._workers)
            except Exception:  # noqa: BLE001 — the job fails as it would have without a rebuild
                _logger.exception("could not rebuild the worker pool")
                return None
            fresh = self._executor
        _logger.warning("a worker died; replaced the worker pool")
        if fresh is broken:
            return fresh
        # Off this thread: a done-callback of a broken ProcessPoolExecutor runs while
        # its manager thread holds the pool's non-reentrant shutdown lock.
        threading.Thread(
            target=broken.shutdown,
            kwargs={"wait": False, "cancel_futures": True},
            name="visionset-pool-retire",
            daemon=True,
        ).start()
        return fresh

    def _attempt_tracking(self, job: BackgroundJob, job_type: str) -> AttemptTracking | None:
        if self._tracking is None:
            return None
        try:
            return AttemptTracking(
                settings=self._tracking,
                execution_id=uuid4(),
                job_id=job.id,
                job_type=job_type,
                attempt=job.attempt,
            )
        except Exception:  # noqa: BLE001 — the job runs untracked rather than not at all
            _logger.warning("job %s runs untracked", job.id, exc_info=True)
            return None

    # --- settling ----------------------------------------------------------

    def _settle(
        self,
        job: BackgroundJob,
        future: Future[WorkerResult],
        execution_id: UUID | None = None,
        executor: Executor | None = None,
    ) -> None:
        """Turn a resolved future into a terminal row, then free the slot.

        Runs on whichever thread the executor completes on, so it must not raise:
        an exception escaping a done-callback is swallowed by
        ``concurrent.futures`` and logged nowhere useful, and the slot would leak
        with it. Hence the outer guard and the ``finally``.
        """
        try:
            self._record(job, future, execution_id, executor)
        except Exception:  # noqa: BLE001 — see the docstring
            _logger.exception("could not settle job %s", job.id)
        finally:
            self._slots.release()
            self._nudge.set()

    def _record(
        self,
        job: BackgroundJob,
        future: Future[WorkerResult],
        execution_id: UUID | None = None,
        executor: Executor | None = None,
    ) -> None:
        try:
            outcome = future.result()
        except Exception as exc:  # noqa: BLE001 — every failure is the job's
            # ``BrokenProcessPool`` lands here too, which is the whole crash story
            # for a worker killed mid-flight: the future raises, and the job is
            # failed on its own row rather than left claiming to run. The pool it
            # ran on is replaced, so the jobs after it still have somewhere to run.
            self._settle_failure(job, str(exc) or exc.__class__.__name__, self._code_for(exc))
            if isinstance(exc, BrokenExecutor):
                if execution_id is not None:
                    # The worker died before it could close its own run.
                    reconcile(
                        self._tracking,
                        {TAG_EXECUTION_ID: str(execution_id)},
                        RECONCILED_WORKER_LOST,
                    )
                if executor is not None:
                    self._replace_broken_pool(executor)
            return

        state = BackgroundJobState.CANCELLED if outcome.cancelled else BackgroundJobState.SUCCEEDED
        landed = self._finish(
            job,
            BackgroundJobOutcome(
                state=state,
                result=outcome.result,
                processed=outcome.processed,
                total=outcome.total,
                failures=outcome.failures,
            ),
        )
        if landed and state is BackgroundJobState.SUCCEEDED:
            self._announce(
                BackgroundJobSucceeded(
                    job_id=job.id,
                    job_type=job.type,
                    processed=outcome.processed,
                    result=outcome.result,
                )
            )

    def _code_for(self, exc: BaseException) -> str | None:
        return None if self._error_code is None else self._error_code(exc)

    def _settle_failure(self, job: BackgroundJob, error: str, code: str | None = None) -> None:
        if not self._finish(
            job, BackgroundJobOutcome(state=BackgroundJobState.FAILED, error=error, error_code=code)
        ):
            return
        self._announce(
            BackgroundJobFailed(job_id=job.id, job_type=job.type, error=error, attempt=job.attempt)
        )

    def _finish(self, job: BackgroundJob, outcome: BackgroundJobOutcome) -> bool:
        """Write ``outcome`` while this claim still holds the row; say whether it landed."""
        try:
            self._queue.finish(job.id, outcome, worker=job.worker)
        except VisionSetError:
            # The row was deleted, or is no longer running because a cancel or an
            # explicit abandon settled it first. Either way the work is over and
            # there is nothing left to write — losing the run over a missing
            # receipt would be the worse answer, which is the rule
            # ``_record_progress`` already states.
            _logger.warning(
                "job %s finished as %s but its row would not take it",
                job.id,
                outcome.state,
                exc_info=True,
            )
            return False
        return True

    def _announce(self, event: BackgroundJobSucceeded | BackgroundJobFailed) -> None:
        """Publish on the API process's bus. See the events' own docstrings.

        A handler runs in a worker, where the bus is a different object with no
        subscribers — so this is the one announcement about background work that
        an API-side subscriber can actually receive. ``occurred_at`` is stamped by
        the model, and this is a moment after the row committed, which is the
        after-the-commit rule every emitter in the kernel follows.
        """
        if self._events is None:
            return
        try:
            self._events.publish(event)
        except Exception:  # noqa: BLE001
            # The bus already guarantees a subscriber cannot break an emitter, so
            # reaching here means the bus itself failed. A settled job must not be
            # unsettled by an announcement about it.
            _logger.exception("could not announce %s for job %s", event.name, event.job_id)
