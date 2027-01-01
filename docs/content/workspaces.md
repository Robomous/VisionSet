# Workspaces

A workspace is a directory containing VisionSet's metadata and media. The CLI, browser app,
and API operate on the workspace you open. SDK callers use `WorkspaceService` to open it and
connect to its database and blob store.

```
<root>/
  visionset.db      the metadata store — its presence is what makes a directory a workspace
  visionset.db-wal  SQLite's write-ahead log — present only while the workspace is open
  visionset.db-shm  its shared-memory index — likewise
  blobs/            FilesystemBlobStore root, sharded <hh>/<hh>/<hash>
  uploads/          written only by the REST server — see below
  exports/          likewise
  backups/          the backups `open` takes before a migration - never deleted
  derived/          answers that can be computed again - absent until one is stored
```

Nothing the kernel writes is outside the first four entries, `backups/`, which `open` fills
before it migrates a workspace (see [Backup, verify and restore](#backup-verify-and-restore)), and
`derived/`.
The other two belong to somebody else: `uploads/` and `exports/` belong to the [REST API](api.md), for the same
underlying reason: HTTP has bytes where the kernel has paths.

Model weights are not in a workspace at all. They live in the standard Hugging Face cache of the
user running VisionSet, shared by every workspace on the machine, and a workspace records only
which model and pinned revision each connection uses - see
[fetching weights](inference.md#fetching-weights) and the decision
[weights belong to the user, not the workspace](architecture/decisions/weights-belong-to-the-user-not-the-workspace.md).
A workspace from an earlier pre-release build may still hold a `models/` directory; nothing reads
it any more, and [removing it](inference.md#populating-the-cache-and-the-old-per-workspace-cache)
is your explicit step.

`derived/results.sqlite` keeps answers only so they can be given sooner. It holds at most 512 MiB,
drops the oldest answers to stay within that, and is safe to delete at any time. A
[measurement pass](quality.md#keeping-measurements) fills it with image measurements, and
[comparing a scope's vectors](analytics.md#comparing-a-large-scopes-vectors) keeps which pairs are
near-duplicates there. See
[a stored analytics answer is disposable](architecture/decisions/a-stored-analytics-answer-is-disposable.md).

`uploads/` is where multipart uploads are staged, named by a digest of the part set, so that
`SourceService` - which registers a source by *path* - has a path to be given. A part larger than
4 GiB, or a request over 16 GiB or 100,000 files, is refused as
`UPLOAD_TOO_LARGE` (HTTP 413) and leaves nothing under `uploads/`. A declared `Content-Length` over 16 GiB is refused before the body is read; a
chunked body, which declares none, is counted as it arrives and refused once it passes 16 GiB, so
the source-upload routes never spool more than that for one request. A part over its cap is refused while it is staged, and
the partial copy is removed.

`exports/<release_id>/<format>/` holds a format plugin's last output, and each
`<format>-<digest>.zip` beside it is an archive `GET /background-jobs/{job_id}/artifact` streams back. The kernel does not choose
the location: `ReleaseService.export` writes into whatever directory it is handed, and this one
is chosen by the export *handler* (`visionset/jobs/export.py`) - since #328 an export runs in a
worker rather than in the request, and the handler is the caller that has to turn the result
into something a later request can serve. It never writes at those paths: the output is built in
`exports/<release_id>/.tmp-<format>-<token>/` and a zip beside it. The directory is swapped in
first, the old one kept aside until the new one is in place, and the zip is renamed into place
last as the commit point. The zip - what the download serves and the job result names - is
therefore always a whole archive, and a failed run leaves the earlier zips and the directory.
A zip is named by a digest of the files in it, so exports that differ in target, recipe or class
selection never share one, and repeating an export replaces its zip with an equal one. The
directory is shared by every export of the format: the last run wins, and nothing serves it.
Concurrent exports use different temp names and need no lock. A `<format>.zip` is the archive of an
export run before zips were named this way; it still downloads and is never overwritten. A process killed between the directory's two renames leaves no
directory at the final path, the old one surviving as `.tmp-<format>-<token>.old`; any kill
leaves `.tmp-` entries that nothing lists or serves; a server removes those a day after their
last change when it starts, restoring a retired export directory instead when it is the only copy (see [persistence.md](persistence.md#temporary-files-a-killed-process-leaves-behind)).
Replacing the directory is safe precisely because the path is built out of the workspace root,
a release id and a format name.

The kernel neither writes nor reads either, `open` simply tolerates them the way it tolerates
anything else beside the database and `blobs/`, and the CLI and MCP surfaces create neither -
they already hold real paths. Like blobs, staged uploads and finished exports are never
deleted: a workspace grows with what was offered to it and with what was asked of it, not only
with what it kept.

**That "never" is a decision, not an unwritten TODO.** Finished staged uploads, finished exports and
blobs have no TTL, no size cap and no sweeper, and none is planned for the OSS product. Only the
leftovers of a killed process are swept, once 24 hours old: the `.staging-` and `.parts-` directories
of an upload, the `.tmp-` leftovers of an export and the `.put-` temporaries of a blob write. The disk belongs to the
user, and a local-first tool that deleted their staged uploads or their exported training set on
a schedule they never chose would be taking an action they cannot undo. What that costs is
honest - a workspace only grows, by one archive for each distinct export - and the remedy is `rm`, which is safe for `uploads/`,
`exports/` and `derived/` because all three are reproducible, and is *not* safe for `blobs/`, which is
the data. A job whose archive was deleted answers that it is no longer on disk; see
[how to remove old archives](releases.md#over-http).

The store runs in **WAL mode**, which is why the two sidecars are
part of the format: `close()` checkpoints them into `visionset.db` and removes them, so a
workspace at rest is still just the database and the blobs - but a workspace that is *open*,
or one whose process was killed, is all four entries.

**Copying a workspace that is open loses committed data** if you take only `visionset.db`.
Everything written since the last checkpoint lives in `visionset.db-wal` until then. Use
`visionset workspace backup`, which takes a consistent snapshot of an open workspace; or close
the workspace first, or copy all three files together.

Four of the ports have no line in that layout, and that is the point: the [event
bus](events.md) is in-process, the [media processor](media.md) is a decoder, and the
[auth provider](auth.md) and the [job queue](background-jobs.md) both read a table inside the
database above, so none of them leaves anything behind. They are composed here anyway, because a
workspace is what services are handed and every port has to arrive with it. One of each per open
workspace, built by `event_bus_factory`, `image_processor_factory`,
`auth_provider_factory` and `job_queue_factory` — never a module-level singleton, which two
workspaces open at once must not share.

There used to be a fifth port here, `VideoProcessor`, backed by `FfmpegVideoProcessor`. It is
gone with no replacement composed in its place: the kernel decodes no video itself, a
`VIDEO` source is a receipt for frames a client already materialized, and `VideoImportService`
reaches only `image_processor` - the same port an image-directory ingest uses. A server-side clip
is decoded through a different port, `VideoDecoder`, which a surface hands to `VideoIngestService`
rather than the workspace composing it; see
[media.md](media.md).

`auth_provider_factory` is the one that takes arguments: `(metadata_store, workspace_id)`, because
it is the first port derived from another rather than from the path. No kernel service uses it -
it exists for the surfaces above - and it is composed here anyway, because the alternative is a
delivery module naming a kernel adapter.

A new port is appended **last** to `WorkspaceService.__init__`, never inserted: `init` and `open`
bind those arguments positionally, so a parameter added in the middle silently re-binds every one
after it.

`WorkspaceService` is the only place in the kernel that names `SqliteMetadataStore`,
`FilesystemBlobStore`, `InProcessEventBus`, `PillowImageProcessor`,
`StoredTokenAuthProvider`, `SqliteJobQueue` or `SqliteDatabaseArchive` (the read-only view of
the database file that `BackupService` and the pre-migration backup use).
Everything above it — later
surface, the CLI, MCP — gets an open service and reaches the ports through it, so swapping
an adapter is a change to two functions and to nowhere else.

## Creating and opening

```python
from visionset.kernel.services import ProjectService, WorkspaceService

with WorkspaceService.init("./road-signs") as workspace:  # name defaults to "road-signs"
    ProjectService(workspace).create("Speed limits")

with WorkspaceService.open("./road-signs") as workspace:
    print(ProjectService(workspace).list())
```

`WorkspaceService` holds the workspace-level rules but creates nothing inside it: projects
come from [`ProjectService`](projects.md), so that a project can never exist without the
dataset it is supposed to be created with.

`init` and `open` are classmethods rather than work done in `__init__` for a concrete
reason: **both default adapters `mkdir` in their constructor**, so "this directory must be
empty" and "this must already be a workspace" can only be decided *before* a store object
exists. `__init__` stays the injection seam - hand it ports and it touches no filesystem.
The keyword-only `metadata_store_factory` / `blob_store_factory` arguments carry the
defaults, because the default depends on the path and so cannot be an ordinary constructor
default.

Paths are normalized once, with `expanduser().resolve()`. `workspace.root` is therefore
always absolute, and a workspace reached through a symlink is not mistaken for a different
place.

### `init` - checks in order, first match wins

| Condition | Result |
| --- | --- |
| path exists and is not a directory | `WorkspaceNotEmpty` |
| `visionset.db` present | `WorkspaceAlreadyExists` |
| directory is not empty | `WorkspaceNotEmpty`, naming up to three entries it found |
| path missing | created, with parents |
| another VisionSet holds the directory, such as a second `init` of it | `WorkspaceBusy`, and nothing is written; the directory is locked exclusively from here until `init` returns or has undone its work |
| all clear | database → `initialize()` → `blobs/` → one `workspace` row |
| the database has tables when `initialize()` classifies it, or gained them before it took the write lock | `WorkspaceAlreadyExists`, and nothing is removed: the file is the other creator's |

The already-a-workspace check runs *before* the emptiness check on purpose: a workspace
directory is also non-empty, and "open it instead" is the useful message.

Emptiness is strict — a stray `.DS_Store` is enough to refuse. That matches the contract
literally and keeps `init` from ever writing into, say, a git repository root. A friendlier
rule may yet earn its keep at the terminal, where somebody is standing in a directory
rather than passing a path; `visionset init` settled the neighbouring question the other
way, and [At a terminal](#at-a-terminal) below has it — with no path it means *here*, never
the resolver's answer, because the resolver walks upward and `init` must not.

`initialize()` creates the schema in one transaction under `BEGIN IMMEDIATE`, once that
transaction has seen the file still table-less. If `initialize()` fails, it removes the
database only if it made the file itself and, under the file's exclusive lock, finds it still
table-less or holding the schema it just committed: another init waiting for the write lock
may have given the file its own schema once this one rolled back. If anything fails after
`initialize()` returns, `init` removes what it created and nothing else: the whole directory
if `init` made it, otherwise just the database and `blobs/`. A directory `init` made and left
empty is removed either way. "Fails safely" means a directory that already held something is
never touched, and neither is a database someone else gave a schema.

A new workspace carries both markers - the baseline revision in `alembic_version` and the
head's `format_version` - and the same schema an upgraded one ends up with.

### `open` - the decision table

| Condition | Result |
| --- | --- |
| does not exist / is not a directory | `NotAWorkspace` (the message distinguishes the two) |
| no `visionset.db` - empty directory, unrelated directory, or `visionset.db` is itself a directory | `NotAWorkspace` |
| holds `backup-manifest.json` - it is a backup | `NotAWorkspace` - "restore it first"; opening would change it and break its manifest |
| `blobs` exists but is not a directory | `WorkspaceCorrupt` |
| the database is not readable as SQLite | `WorkspaceCorrupt` |
| `format_version` is `UNINITIALIZED` | `WorkspaceCorrupt` - "carries no VisionSet schema" |
| the markers refuse it - see [the states](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md#the-states) | `WorkspaceCorrupt` (several marker rows, or `workspace` rows ≠ 1 - "expected exactly one"), `WorkspaceFormatTooNew` (a format or revision newer than this build), or `WorkspaceSchemaMismatch` (markers that disagree); nothing is written, and no backup is taken |
| at the head, its tables differ from the head's | `WorkspaceSchemaMismatch`, before the journal mode is set, so the file is not written |
| at the head, its `workspace` row holds a value that cannot be read | `WorkspaceCorrupt`, naming the database and the cause; the file is not written |
| at the head | opened; the only write is the journal mode, and no lock beyond SQLite's own is taken |
| behind the head | rehearsed on a copy, then the writer exclusion, a backup into `backups/`, and the upgrade in one transaction; opened |
| the rehearsal refuses | what the upgrade would have raised, before any backup is written: `WorkspaceSchemaMismatch` (the schema is not the one the stamp names, including a 0.0.1b1 or 0.0.1b2 file whose tables differ from what those builds wrote), `WorkspaceCorrupt` (such a file fails its quick check or a foreign key, or the upgraded copy's `workspace` row holds a value that cannot be read), `WorkspaceBusy` (the copy waited out the busy timeout), or `WorkspaceDiskFull` / `WorkspaceNotWritable` naming the temporary directory |
| another VisionSet holds the workspace directory, another connection has the database open, or the markers changed since they were classified | `WorkspaceBusy`, before the backup and before any write: an upgrade runs only while nothing else has the workspace open |
| that backup fails | its own error, saying the backup before the migration failed, and nothing is migrated: `WorkspaceDiskFull`, `WorkspaceNotWritable`, `WorkspaceBusy`, `WorkspaceCorrupt` (an unreadable database, or a symbolic link under `blobs/` or `exports/`), `BackupVerificationFailed` (the snapshot fails its quick check) or `BackupDestinationRefused` |
| `blobs/` missing | recreated; not an error |

A `WorkspaceSchemaMismatch` raised here also names `visionset workspace check`, which reports every
difference and whether the workspace can be
[recovered into a new directory](recovery.md#a-workspace-whose-schema-drifted).

Two orderings in that table are load-bearing:

- **The `UNINITIALIZED` check precedes `initialize()`.** SQLite treats a zero-length file as
  a valid empty database, so without this check `open` would happily create a VisionSet
  schema inside any unrelated file that happens to be named `visionset.db`. `open` creates,
  migrates, and repairs - but it never *initializes*.
- **`open` creates nothing when it refuses.** Every check that decides "is this a workspace"
  runs before an adapter exists, because constructing one would `mkdir`.

A missing `blobs/` is repaired rather than rejected: zip archives and git both drop empty
directories, so its absence says nothing about the workspace's health.

**Older workspaces are migrated, not refused** — that is what the frozen legacy list and the
revision chain are for. A workspace behind the head is first rehearsed and backed up, then runs
whatever is pending - legacy steps, the bridge that stamps the baseline revision, and the
revisions above it - in place and on the way in. See
[persistence.md](persistence.md#migrations-and-format_version) for the list itself and for the
rules a new entry has to satisfy. An in-place upgrade leaves a workspace the older build can no
longer open, so `open` keeps the old generation in
`backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/` and refuses to migrate when it cannot. The
backup is taken in `open` rather than by one surface, because the browser, REST, the CLI and MCP
all open workspaces the same way - see
[A workspace backup is a verified directory](architecture/decisions/a-workspace-backup-is-a-verified-directory.md).
A fresh `init` and a workspace that is already current take no backup.

### What `open` writes, and in what order

Every write `open` makes to an older workspace comes after every check that could refuse it, and
the upgrade itself is one transaction. The order is the one
[A workspace database has one revision and one format](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md#the-order-of-a-write)
fixes:

```mermaid
sequenceDiagram
    participant C as caller (any surface)
    participant O as WorkspaceService.open
    participant T as temporary copy, outside the workspace
    participant B as backups/
    participant D as visionset.db

    C->>O: open(path)
    O->>O: layout checks, creating nothing
    O->>D: classify both markers from one read-only snapshot
    alt refused (too new, inconsistent, not one workspace row)
        O-->>C: the refusal, file unchanged
    else at the head
        O->>D: compare the schema with the head's, still read-only
        O->>D: PRAGMA journal_mode = WAL, the only write
    else behind the head
        O->>T: copy the database and its WAL under a read lock
        T->>T: run the upgrade on the copy, then delete it
        Note over O,T: a refusal here is raised and nothing in the workspace was written
        O->>D: writer exclusion: lock the directory, require no other connection, re-read the markers
        Note over O,D: anything else holding the workspace is WorkspaceBusy, and nothing was written
        O->>B: build a hidden staging directory: database snapshot, linked blobs and exports, manifest last
        B->>B: rename it to pre-migration-v(old)-to-v(new)-(time)-(suffix)
        Note over O,B: if the backup fails it is raised and the workspace stays at its old generation
        O->>D: PRAGMA journal_mode = WAL, the first write to the file
        O->>D: BEGIN IMMEDIATE in exclusive locking mode, re-read the markers
        O->>D: legacy steps, bridge, revisions, schema compared with the head's, COMMIT
        O->>O: release the writer exclusion
    end
    O->>D: read the one workspace row
    O-->>C: an open WorkspaceService
```

A failure inside the upgrade transaction rolls the whole generation back, both markers with
it, and the pre-migration backup is still there; the next open repeats the rehearsal and takes
another backup before trying again. What to do with each refusal is in
[Recovering a workspace](recovery.md#when-open-refuses).

How the writer exclusion tells that something else has the workspace open, and where it cannot,
is in [Concurrency, plainly](#concurrency-plainly).

### `root` is authoritative, `root_dir` is advisory

`workspace.root` is the path you opened. `Workspace.root_dir` records where the workspace
*last* was, and `open` deliberately does not rewrite it when a directory has moved: writing
on open would break opening a workspace on a read-only mount - a shared dataset over NFS, a
read-only bind mount in a container - and would make `open` non-idempotent for no invariant
gain. Read `root`; treat `root_dir` as a possibly-stale hint.

## Which workspace, when nobody said

`init` and `open` are handed a path. Deciding *which* path is a separate question, and it has one
answer for every surface: `resolve_workspace_root(explicit=None)`, beside `DB_FILENAME` in
`kernel/services/workspace_service.py`. It lives there because it is the same fact read from the
other end - the database file is what marks a directory as a workspace, and this is what goes
looking for the mark. It cannot live in either caller: import-linter forbids `visionset.server`
importing `visionset.cli`, so the rule the two share has to sit above both.

Precedence, first match wins:

| | Source | Walks up? |
| --- | --- | --- |
| 1 | `explicit` - the CLI's `--workspace` / `-w` | no |
| 2 | `VISIONSET_WORKSPACE`, when set to something non-empty | no |
| 3 | the nearest directory at or above the working directory holding a `visionset.db` | **yes** |
| 4 | the working directory | - |

A server started by import string has no argv, so it reaches only 2, 3 and 4. When
`visionset server` started it, it reaches only 2: that command resolves through all four branches,
opens the result,
and then *states* it in `VISIONSET_WORKSPACE` - one decision, made once, at the surface a person is
standing at. It has to travel that way rather than as an argument, because `create_app()` takes no
parameters and `--reload` runs the application in a separate process.

**The MCP server is the same story with a different reason.** `visionset mcp` resolves through all
four branches and states the answer, so the child it spawns reaches only 2; the child takes no
arguments because stdin and stdout are the transport and there is nowhere else to put one. An MCP
client that spawns `visionset` directly sets `VISIONSET_WORKSPACE` in the server entry's own `env`;
see [mcp.md](mcp.md).

**How long a workspace stays open differs by surface, deliberately.** The HTTP server builds one
handle in `create_app()` and keeps it for the process's life, because it is one long-lived reader
of many requests. The CLI and the MCP server open and close per command and per *tool call*: there
is then no module-level state to tear down between tests, and - since SQLite has one writer - a
stdio server that held the file between calls would keep `visionset server` and a second agent out
of a workspace nobody is using. `close()` checkpoints the WAL, so neither leaves a `visionset.db-wal`
behind.

**Only case 3 walks, and that asymmetry is the whole rule.** A flag and an environment variable are
somebody *stating* which workspace. If the stated directory holds none, walking to its parent and
quietly minting a credential into whatever workspace lives up there is the worst thing this
function could do. Git draws the line in the same place - discovery walks up, `--git-dir` and
`GIT_DIR` do not - and for the same reason.

**Finding nothing is not an error here.** This names a directory; `open` owns "is this a
workspace?" and already raises `NotAWorkspace` naming the path it was given. A refusal here would
be two errors for one condition, and would make the function non-total for the server, which calls
it inside a lazily opened handle that expects exactly one failure mode.

**Nothing is normalized.** `_resolved` is the one place a path becomes canonical and it runs inside
`init`/`open`; expanding `~` twice is how two spellings of one workspace start looking like two
workspaces.

An empty `VISIONSET_WORKSPACE` falls through to case 3 rather than resolving to `Path("")`, because
a shell cannot tell `VISIONSET_WORKSPACE=` from an unset variable.

## At a terminal

```bash
visionset init ./datasets/robots          # or `visionset init` for the working directory
```

Three decisions worth stating, because they are the opposite of every other command's:

- **A positional `PATH`, not `--workspace`.** Every other command takes a workspace that exists;
  this one names where to make one. The flag would read as "operate on this", which is not what is
  being said.
- **It does not use `resolve_workspace_root`.** Walking upward to find a place to *create*
  something is precisely the failure mode the resolver's precedence argues against - and here it
  would be irreversible, since the answer is a new workspace in somebody else's directory rather
  than a command that touched the wrong one. It does not read `$VISIONSET_WORKSPACE` either.
- **It closes the workspace it just made.** `WorkspaceService.init` hands one back *open*; a command
  that returned without closing would strand `visionset.db-wal` beside it for the next reader to
  recover.

The root goes to stdout alone, so `WS=$(visionset init ./robots)` is exactly the path - resolved,
which is the useful answer when you typed `.`. `WorkspaceNotEmpty` and `WorkspaceAlreadyExists` both
arrive as one sentence at exit 1, and neither earns a hint: their own messages already name the
remedy.

## `format_version` lives in one place

The database is the sole authority. `_visionset_meta.format_version` says which generation of the
schema a file holds, and `alembic_version` says which revision; both live inside the file they
describe and are written in the one transaction that changes the schema. There is no sidecar marker
file, because a second copy of one fact is a second thing to keep in sync by hand, and a
migration interrupted between the two would leave `open` guessing which to believe. A file whose
two markers disagree is refused, not guessed at (see
[the states](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md#the-states)).

If a marker is ever wanted for ergonomics - say, for a `visionset` command that walks up
parent directories the way `git` does - the constraint to preserve is that it must be
**content-free** (existence only, no version inside) and **tolerated when absent**, or the
drift problem comes straight back.

## Project names

Unique per workspace, ignoring case and surrounding whitespace. Enforced twice, and both
halves are necessary:

- **The unique index** `uq_project_workspace_name` on `project (workspace_id, name COLLATE
  NOCASE)` is the *guarantee*. It holds across processes, across service bugs, and across
  any future code path that forgets to ask.
- **`WorkspaceService.require_project_name`** is the *error message*. It runs inside the
  caller's unit of work, before the insert.

The pre-check is not redundancy. A constraint violation ends the transaction it happened in
 - SQLAlchemy refuses further work on it - so a service cannot insert first and translate the
failure into a friendly domain error afterwards. Any caller that needs `ProjectNameTaken`
*and* an atomic multi-row write (creating a project together with its dataset, for example)
must check first. That is why `require_project_name` takes the caller's `uow` instead of
opening its own.

Normalization, and where each layer applies:

| Rule | Where |
| --- | --- |
| NFC normalization, outer whitespace stripped | service, on the way in - this is the stored form |
| case-insensitive comparison (Unicode `casefold`) | service |
| case-insensitive comparison (ASCII, `COLLATE NOCASE`) | the index |
| blank name rejected (`InvalidName`) | service |
| longer than 255 characters, or holding a control character, tab, line break or [unpaired surrogate](annotations.md#text-is-encodable-as-utf-8-on-every-surface), rejected (`InvalidName`) | service, on write only |

NFC matters concretely: macOS filesystems hand out decomposed strings, so `café` typed in
Finder and `café` typed in a terminal are different byte sequences that must not become two
projects. Internal whitespace is left alone - `road signs` and `road  signs` are distinct,
because collapsing runs of spaces would rewrite the user's input for no invariant.

The length and control-character rules hold for every name the kernel stores - project,
batch, source, token, inference connection, assignee - and apply when a name is written, never
when a stored one is read or looked up, so a name stored before the rule existed still loads
and still resolves. 255 is the common ceiling on a filename and the wire's own limit on a
name; a control character or line break would split a row of every listing that prints it.

The two comparison rules differ in reach (Unicode vs ASCII), and that split is deliberate:
the index catches the collision users actually make at the storage layer, while the service
has the full normalized string in hand and can be stricter. The service is never *looser*
than the index, so nothing slips through.

`require_project_name(uow, name, exclude=project_id)` lets a rename keep its own name.

## Concurrency, plainly

One SQLite file in **WAL mode**, a **5 s `busy_timeout`** on every connection, one engine per
open `WorkspaceService`, and a cross-process lock only while a workspace is being upgraded.

**Guaranteed, under any number of processes:** a workspace can never contain two `project`
rows whose names are equal under ASCII case folding. That holds because the guarantee is an
index evaluated inside SQLite's write transaction, not the service's `SELECT`. Every write
is a transaction, so no half-finished operation can be observed.

**Readers never block, and are never blocked.** That is what WAL buys, and it is why the store
uses it: a background ingest holding a write transaction does not stall the
request handlers reading beside it. A reader sees the last committed state, not the writer's
work in progress.

**Writers are serialized, and wait up to `busy_timeout` for their turn.** SQLite permits one
writer at a time regardless of journal mode. A write that waits the timeout out raises
`WorkspaceBusy` - a domain error, translated in the adapter like every other (see
[persistence.md](persistence.md#connection-posture)), and transient: the remedy is to retry.
It is deliberately *not* `WorkspaceCorrupt`, which is
where the adapter files the failures retrying cannot fix.

**Still not guaranteed:** which error the loser of a name race sees. Two processes can both
pass the pre-check; then either the second insert hits the index and raises
`ConstraintViolated` - a caller re-raises that as `ProjectNameTaken`, so user-visible
behavior stays correct - or one of them waits out the timeout and gets `WorkspaceBusy`. Both
are honest answers, and both are now domain errors.

Opening the same path twice yields two independent engines with no shared cache and no
in-process lock: **VisionSet is single-writer by convention, not by enforcement.** A long
write transaction is therefore still a thing to avoid rather than a thing the store defends
against - which is why, for example, `IngestService` reads, hashes and probes each file
*outside* the transaction that records it, committing between items rather than across them.
`busy_timeout` shortens the window; it does not make holding a transaction across a decode
acceptable.

Two hardenings remain untaken, and one of them is declined rather than merely pending.
`BEGIN IMMEDIATE` for write transactions would make every contended write wait instead of
ever failing fast - but `unit_of_work()` serves reads and writes alike, with no read-only
variant, so an immediate transaction would take the write lock for *every* read and serialize
exactly the concurrency WAL was adopted for. It stays off unless the unit of work grows a
read-only form. An advisory lock file, which would turn "single-writer by convention" into
enforcement, is still open.

**An upgrade is the exception: it runs alone.** Opening a workspace behind the head is refused
`WorkspaceBusy`, before the backup and before any write, while anything else has it open. Three
things say so:

- the workspace directory is locked exclusively, without waiting, for the whole upgrade, so a
  second VisionSet upgrading the same workspace, or one holding an export reservation inside it,
  is refused. The lock creates no file and is released by the operating system when the process
  ends, however it ends;
- SQLite itself is asked whether any other connection has the database open: every connection to
  a WAL database keeps a shared lock on the file for as long as it is open, idle or not and
  whichever build opened it, so a connection that cannot take an exclusive lock within the busy
  timeout has company. An open `WorkspaceService` keeps one idle connection for its whole life for
  this reason;
- the upgrade transaction runs in exclusive locking mode, so a connection to the WAL database
  opened while the backup was being taken, and that has read it since, is refused too; one that
  has not read it yet holds no lock and is not seen. The markers are read again under the lock.

The limits are SQLite's and the platform's. A database still in rollback-journal mode keeps no
lock while idle, so an older build holding one open between statements is not seen - every
VisionSet build switches a workspace to WAL when it opens it. On Windows there is no directory
lock, and on a network file system the lock may not be granted; both are logged and the upgrade
relies on SQLite's locking alone, which a network file system does not make reliable either. A
workspace belongs on a local disk.

### One server per workspace

The supported model is **one server process per workspace**. It is documented, not enforced, and
that is a limitation of this release: there is no lock file, lease or heartbeat, and adding one is
an architectural decision that has not been taken, not an oversight - so the consequence of
ignoring it is stated here. When a server starts, the job dispatcher settles
every background job still marked `running` as failed ("left running by a previous process"),
because in the supported model such a row can only belong to a process that is gone. A second
server started on the same workspace cannot tell a live job of the first from a dead one, so
**it fails the first server's running jobs** while those workers carry on; their later writes
then meet rows already settled. Two servers on one workspace is therefore unsupported, not merely
slow.

If you started a second one: stop it, then re-run whatever the first server's jobs were doing
(an export or ingest that reports `failed` after the restart is re-run, not repaired). The CLI
and MCP surfaces open the workspace directly beside a running server and are fine for short
reads and writes - the 5 s busy timeout absorbs the contention - but they do not run the
dispatcher, so they never settle another process's jobs.

## When a write fails

A full disk is `WORKSPACE_DISK_FULL` and a refused write is `WORKSPACE_NOT_WRITABLE`; neither is
corruption, and the recovery steps are in
[persistence.md](persistence.md#when-a-write-fails-disk-full-and-permissions). Every recovery
procedure - backup, restore, rolling an upgrade back, interrupted work and the leftovers it leaves -
is collected in [Recovering a workspace](recovery.md).

## Backup, verify and restore

A backup is a directory, and nothing but files:

```
<backup>/
  visionset.db           a consistent snapshot, without -wal or -shm
  blobs/                 every blob, at the same sharded paths
  exports/               the exports tree
  backup-manifest.json   written last: manifest_version, the VisionSet version, the
                         workspace's format_version, created_at (UTC), and every file's
                         relative path, size and SHA-256
```

| | CLI | MCP |
| --- | --- | --- |
| Back up the workspace | `visionset workspace backup DEST` | `backup_workspace` |
| Check a backup, or a workspace | `visionset workspace verify [PATH]` | `verify_workspace` |
| Restore into a fresh directory | `visionset workspace restore BACKUP DEST` | `restore_workspace` |
| Say whether this build opens a workspace | `visionset workspace check [PATH]` | - |
| Recover a drifted workspace into a fresh directory | `visionset workspace recover SOURCE DEST` | - |

SDK callers use `WorkspaceService.backups()`, a `BackupService` composed with the default database adapter. There is no REST route: a backup reads and writes directories
on the machine that holds the workspace, which is a host-level operation (see
[surfaces.md](surfaces.md#intended-limits)).

**Backup.** Safe while a server is running: the database is copied with SQLite's online backup
API on a connection that takes SQLite's locks, so the snapshot is consistent and includes what
the write-ahead log holds, and the copy must pass `PRAGMA quick_check` before the manifest is
written (`BACKUP_VERIFICATION_FAILED` otherwise). That connection may create `-wal`/`-shm`
beside a closed workspace for the length of the copy and removes them when it closes. The
workspace is not opened and not migrated, so a workspace this build would migrate can be backed
up as it is. Every blob copied is checked against the digest it is named for, and a damaged one
refuses the backup, naming it. A blob the database names that the workspace no longer holds does not:
the backup is written, and its summary lists the blob under `missing`, or under `missing_previews`
when only a preview names it. Left out, because none of it is workspace content: `uploads/`
(staging, reproducible from the upload), a pre-release `models/` directory (obsolete weights;
current weights are in the user's Hugging Face cache and are never in a backup),
`.ui-session`, `backups/`, `derived/` (answers that can be computed again), and the temporaries a killed writer leaves (`blobs/.put-*` and the
export job's `exports/<release>/.tmp-*`). The one exception is a retired export directory,
`.tmp-<format>-<token>.old`, when no `<format>/` sits beside it: a kill between an export's two
renames left it as the only copy, so it is backed up, and a server's start-up sweep renames it back
in the restored workspace. An export file an export job replaces while the backup runs is left out.
A symbolic link, or something that cannot be read, anywhere under `blobs/` or `exports/` refuses
the backup with `WORKSPACE_CORRUPT` rather than being silently skipped - replace the link with the
files it points at, or make the directory readable. An unreadable directory in `blobs/` that is
not one of its two-digit shards, such as a volume's `lost+found`, holds no blob and is ignored. A backup directory
is not a workspace and cannot be backed up as one. The destination must
not exist or must be an empty directory, and must not be inside the workspace. The backup is
built in a hidden sibling of the destination, `.<name>.tmp-<32 hex>`, and renamed into place
last, so an interrupted backup never leaves something that looks complete. A backup that fails
removes that sibling; one whose process is killed leaves it, and nothing sweeps it (see
[Recovering a workspace](recovery.md#leftovers-nothing-removes)). A full disk or a refused write at the
destination is `WORKSPACE_DISK_FULL` or `WORKSPACE_NOT_WRITABLE`, naming the destination; any
other refusal of the destination is `BACKUP_DESTINATION_REFUSED`.

**Verify.** Given a backup, every file is re-hashed against the manifest. Given a workspace,
every blob is re-hashed against the digest it is named for, every blob the database names is
looked for, and the database runs `PRAGMA integrity_check` - on a read-only connection, so the
workspace is neither migrated nor written, and a closed workspace gains no `-wal` or `-shm`. A
closed workspace is read without taking a lock, so a server that starts writing during the check
can make it report damage that is not there; run it again to tell. A backup's manifest names only
`visionset.db`, a blob at its sharded path, or a file under `exports/`, each once - anything else
makes the manifest unreadable - and every blob the backup's database refers to has to be in it.
The answer is a report - `missing`, `mismatched`, `unexpected`, `database` and a derived `ok` -
never a refusal; `visionset workspace verify` exits 1 when `ok` is false. Only input that
cannot be read at all refuses: a path that is neither (`NOT_A_WORKSPACE`), or a manifest that is
not one (`BACKUP_VERIFICATION_FAILED`).

**Restore.** The backup is verified first, and any finding but a missing or damaged preview refuses
the restore with `BACKUP_VERIFICATION_FAILED` before anything is written. A preview can be rendered
again with `visionset backfill-thumbnails` while its image is there, so such a one is left out and
listed under `missing_previews`. `--partial` (`partial` over MCP and in the SDK) also leaves out any
other missing or damaged blob or export, whether that happened before the backup or since, and lists
it under `missing` or `mismatched`. A damaged file stays in the backup. Keep those lists: the
restored workspace lacks the files, and `verify` on it finds the missing blobs but does not check
exports. A file the manifest does not list, one that cannot be read or is a symbolic link, and a
missing or damaged database refuse a partial restore as well. A backup taken by a later VisionSet is
`WORKSPACE_FORMAT_TOO_NEW`. The destination must not exist or must be empty
(`RESTORE_DESTINATION_REFUSED`): a restore never overwrites a workspace, including the one the
backup came from - restore beside it, then swap the directories yourself. Each file is re-hashed as
it is copied, and the result is built in the same kind of hidden sibling and renamed into place
last. An older backup is restored as it is, and migrates the first time it is opened, after its own
pre-migration backup.

**`backups/` is never pruned.** Like blobs and exports, nothing deletes a pre-migration backup:
whether an old generation is still needed is the user's call. In those backups, blobs and
published exports are hard links to the workspace's own files where the file system allows (a
copy where it does not), so they cost the disk little beyond the database snapshot - and they
share that disk's fate. A linked blob is not read when the backup is taken, so one that was already
damaged, or is damaged in place later, is damaged in the backup too: `verify` reports it, and a
partial restore leaves it out. Linking an export is safe because an export job replaces a published
export by renaming a new one into place, never by rewriting its files. A command run from inside a
backup finds the backup, not a workspace, and is refused. A pre-migration backup protects against a migration;
`visionset workspace backup` to another disk protects against losing the disk.

**Check and recover.** `check` copies the database to the system's temporary directory and rehearses
the open there; `recover` runs the same code on a snapshot in the destination's hidden sibling, then
copies blobs and exports as a backup does and renames it into place. The result is a workspace
with no manifest. Neither writes the workspace it reads. What recovery may repair is in
[recovery.md](recovery.md#a-workspace-whose-schema-drifted).

## How later services are composed

`WorkspaceService` is the handle every other service depends on. `ProjectService` is the
first of them, and the shape it takes is the shape the rest take:

```python
class ProjectService:
    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace

    def create(self, name: str, description: str | None = None) -> Project:
        with self._workspace.unit_of_work() as uow:  # one transaction per operation
            resolved = self._workspace.require_project_name(uow, name)
            project = uow.projects.add(
                Project(
                    workspace_id=self._workspace.workspace_id,
                    name=resolved,
                    description=description,
                )
            )
            uow.datasets.add(Dataset(project_id=project.id, name=resolved))
            return project
```

Four habits that keep the boundary honest:

- Take a `WorkspaceService`, not a store and a path. One dependency, and it carries the
  workspace-level rules with it.
- One `unit_of_work()` per operation, and do the whole operation inside it.
- Reach the ports through the handle - `workspace.metadata_store`, `workspace.blob_store`,
  `workspace.event_bus`, `workspace.image_processor`,
  `workspace.auth_provider`, `workspace.job_queue`. No service other than `workspace_service`
  should name `SqliteMetadataStore`, `FilesystemBlobStore`, `InProcessEventBus`,
  `PillowImageProcessor`, `StoredTokenAuthProvider` or `SqliteJobQueue`
  — if a second one does, the composition point has stopped being single.
- Publish [events](events.md) *after* the `unit_of_work()` block, never inside it. An
  announcement is about work that committed, and a subscriber that raises must have nothing
  left to roll back.
