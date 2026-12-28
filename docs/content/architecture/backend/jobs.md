# jobs

[`src/visionset/jobs/`](../../../../src/visionset/jobs/) holds the handlers for work
such as ingest, export, weight download, integrity checks, pre-labeling,
image measurement, vector comparison and thumbnail backfill. The REST API queues that work for a worker. Some CLI commands
and MCP tools run the same work inline.

## Launch and poll

```mermaid
sequenceDiagram
    participant C as Client
    participant R as REST API
    participant Q as JobQueue (SQLite)
    participant W as worker process
    participant H as handler

    C->>R: POST …/export
    R->>R: refuse what a request can refuse
    R->>Q: enqueue
    R-->>C: 202 + Location
    Q->>W: spawn
    W->>H: run
    H->>Q: progress, then a result
    loop until settled
        C->>R: GET /background-jobs/{id}
        R->>Q: read job
        Q-->>R: state and progress
        R-->>C: state, processed / total
    end
```

The export route checks consent before enqueueing, so the caller receives a
409 from the launch request. The worker checks consent again when it runs the
export.

**There is no generic launch route.** Nothing creates a job by naming a type and a
payload: an export is launched from `POST /releases/{id}/export`, an ingest from
`POST /sources/{id}/ingest-jobs`. A generic endpoint would be a remote-code
surface with a token in front of it, and the payloads are internal contracts that
would become public the day one shipped.

## One live pre-label run per job

```mermaid
sequenceDiagram
    participant S as a surface (REST, CLI, MCP)
    participant R as prelabel_run
    participant Q as JobQueue (SQLite)
    participant X as uq_job_live_pre_label

    S->>R: prepare_*_launch: preflight the whole selection
    R-->>S: any refusal, before a provider or a row
    S->>R: enqueue_or_join (REST) or run_launch (inline)
    R->>Q: add_live(row for job J)
    Q->>X: insert
    alt J has no live run
        X-->>Q: accepted
        Q-->>R: the new row
    else J already has a live run
        X-->>Q: refused
        Q-->>R: None
        R->>Q: read the live row
        alt asked the same way
            R-->>S: joined: the live row (REST), or wait then report joined (inline)
        else asked differently
            R-->>S: PRE_LABEL_RUN_CONFLICT
        end
    end
```

The index is the arbiter, not a read followed by an insert, so it holds across the server, the
CLI and MCP on one workspace file. Who holds a live row, and how a stale one is recovered, is the
next section.

## Run ownership, recovery and the fence

A `running` pre-label row names its owner in `worker` as
`<kind>:<host>:<pid>:<start>:<machine>`: `inline` for a CLI or MCP run, written `running` from
the start, and `dispatcher` for a server's claim. `start` is the process's start time (clock
ticks from `/proc` on Linux, the creation time on Windows), so a reused pid is not mistaken for
the owner. `machine` is a pid space, not a hostname: on Linux the boot id with the pid
namespace. The row id is the run's identity. A replacement run is always a new row, and the
state machine never moves a settled row back to `running`.

What can be proven about the owner has three answers, read by
[`process_owner.liveness`](../../../../src/visionset/kernel/adapters/process_owner.py) and
published as `pre_label_run.owner_liveness` while the row runs:

| Liveness | When | What settles the row |
| --- | --- | --- |
| `alive` | the pid runs on this machine and its recorded start time matches | nothing; `cancel_pre_label` stops it at its next frame |
| `gone` | the pid is not running on this machine, or a different process holds it now | the next launch over the job, or a server's start-up sweep, settles it `failed` |
| `unknown` | another machine, a worker spelled another way, a probe the platform refused, or a tag with no start time (no `/proc`, as on macOS), whose running pid may have been reused | an explicit abandon a person asks for; a `dispatcher` row, also a server's start-up sweep |

`unknown` is never read as dead by a launch, and an inline row reading it is never swept. A
`dispatcher` row is swept unless its owner is provably `alive`: one server owns a workspace's
dispatcher, so a claim naming another boot or container is that server's previous incarnation.
The bare `dispatcher` and `NULL` workers older builds wrote are still settled by the start-up
sweep, as they always were. The sweep settles each orphan with the same guarded write, so a row
somebody abandoned meanwhile keeps what they wrote, and a replacement the live-run index refuses
is dropped rather than rolling the sweep back.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> queued: enqueue (REST)
    [*] --> running: add_live (inline)
    queued --> running: claim, worker = dispatcher:host:pid:start:machine
    queued --> cancelled: cancel
    running --> succeeded: finish, guarded on worker
    running --> cancelled: finish after a cancel, guarded on worker
    running --> failed: owner gone, settled by the next launch or start-up sweep
    running --> failed: abandon (run id, owner, confirm), owner not provably alive
    failed --> [*]
    succeeded --> [*]
    cancelled --> [*]
```

**Explicit recovery.** `JobService.abandon_pre_label_run(job_id, run_id=, owner=, confirm=)`
is the one implementation. REST exposes it as `POST /jobs/{job_id}/pre-label/abandon`; the CLI
as `visionset job abandon-pre-label`. It is scoped to what the caller read: the run id and the
owner string. It refuses `PRE_LABEL_RUN_STALE` when either no longer matches the job's running
run, including a queued run (cancel settles that) and a settled one. It refuses
`PRE_LABEL_RUN_OWNER_ALIVE` when the owner is provably running here, and `CONFIRMATION_REQUIRED`
without `confirm`. Otherwise one guarded `UPDATE … WHERE id AND state = 'running' AND worker =
:owner` settles the row `failed` with `error_code` `PRE_LABEL_RUN_ABANDONED`. Of two concurrent
abandons exactly one lands, and the other is refused stale. Nothing is killed or re-queued, and
every frame the run entered stays `pre_labeled`. The next launch is a new row over what is still
unlabeled. MCP does not offer it: an agent-supplied flag is not a person's consent, so the three
codes' MCP hints tell the agent to ask the operator.

```mermaid
sequenceDiagram
    participant O as operator
    participant S as JobService
    participant Q as job row (SQLite)
    participant P as run (still alive elsewhere)
    participant A as annotations

    O->>S: abandon(run id, owner, confirm)
    S->>Q: UPDATE … WHERE state = running AND worker = owner
    Q-->>S: 1 row: failed, PRE_LABEL_RUN_ABANDONED
    P->>A: enter_unreviewed(fence = row id + worker)
    A->>Q: first statement: UPDATE … WHERE state = running AND worker = worker
    Q-->>A: 0 rows
    A-->>P: PRE_LABEL_RUN_SUPERSEDED, nothing written
    P->>Q: finish(guarded on worker): refused, the failed row stands
    Note over P: its report says failed, never completed,<br/>and a handed-back row is never re-queued
```

**The fence.** Each frame's write opens its transaction with that guarded no-op `UPDATE` on the
run's own row, before any read, so it takes SQLite's write lock on a fresh snapshot. A row
settled under its run therefore refuses the run's next frame with `PRE_LABEL_RUN_SUPERSEDED`, and
the run stops there. A skipped frame (`ASSET_NOT_WRITABLE`) never swallows it. A settled row
also refuses the run's receipt (`finish` is guarded on the worker) and its progress writes, so a
superseded run never overwrites the terminal row or re-queues itself.

**The supported boundary.** One workspace on one machine and one pid space. The fence is
enforced by the shared SQLite file, so it holds for every process writing that file, but nothing
here is a distributed lock: no guarantee is made for a workspace shared across machines, and a
worker running a build older than the fence writes without it. A dispatcher stopped and started
again inside one live server process does not sweep the rows that process claimed before, since
they still read `alive`; only a new server process does. Windows liveness goes through
`OpenProcess` and `GetProcessTimes`. Only mocked probes verify it; it has not run on real
Windows.

## Pre-label cancellation and restart

```mermaid
sequenceDiagram
    participant C as Client
    participant Q as JobQueue (SQLite)
    participant W as worker process
    participant P as pre_label loop
    participant A as annotations (one frame per transaction)

    W->>P: run row 1
    loop each unannotated frame
        P->>P: should_stop?
        P->>A: enter_unreviewed (frame becomes pre_labeled)
    end
    C->>Q: request_cancel(row 1)
    P->>Q: should_stop reads cancel
    P-->>W: stopped between frames
    W->>Q: row 1 cancelled
    Note over A: frames written so far stay,<br/>the rest are untouched
    Note over W,Q: or the process dies: row 1 stays running
    Q->>Q: sweep_orphans at next start: row 1's owner gone, so failed,<br/>idempotent so row 2 queued
    W->>P: run row 2
    P->>A: only frames still unannotated with no labels
    P-->>W: succeeded; reviewed frames never touched
```

Cancel is read between frames, never inside a forward pass, so a frame is either written whole
or not at all. A restart is a new row, not the old one resumed.

## Where it sits

`visionset.jobs` may not import `visionset.server`, `visionset.cli`,
`visionset.mcp`, `fastapi`, `typer` or `uvicorn` - the `Job handlers are below the
surfaces` contract.

The reason is sharper than layering. A handler runs in a worker the dispatcher
started with `spawn`, so the child imports whatever the handler names. If it named
`visionset.server`, the child would re-execute that module's `app = create_app()`
and build a **second application** - with its own workspace handle and its own
dispatcher - inside a worker.

The kernel, in turn, may not import `visionset.jobs`: a handler resolves a format
plugin, so `jobs` imports `formats`, and a kernel that could reach a handler could
reach a plugin through it. It is also what keeps `SqliteJobQueue` unable to resolve
a job type, which is why `UnknownJobType` is raised outside the kernel.

`visionset.jobs` imports `visionset.tracking` to record each execution attempt as a
run, and never the reverse: tracking knows nothing about jobs, and what crosses into
a worker is the tracking settings, not a client. See
[experiment tracking](../../tracking.md#background-jobs).

## Related

[`docs/content/background-jobs.md`](../../background-jobs.md) is the executor itself: the
`JobQueue` port, the SQLite queue, the dispatcher, and the handler contract. It is
a different thing from [`docs/content/jobs.md`](../../jobs.md), which is *human* annotation
work. [`docs/content/performance.md`](../../performance.md) measures what the ingest and export
handlers cost, and what recovering from a killed worker costs.
