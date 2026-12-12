# A workspace database has one revision and one format

Status: **accepted** ([#1859](https://github.com/Robomous/VisionSet/issues/1859), under the epic
[#1858](https://github.com/Robomous/VisionSet/issues/1858)). This page is the contract the epic's
later issues implement. Today a workspace has only the numbered legacy chain described in
[persistence](../../persistence.md#migrations-and-format_version) - there is no Alembic and no
`alembic_version` table, and that page and [Recovering a workspace](../../recovery.md#upgrading)
stay the description of current behavior until the cutover lands. Each rule below is marked
where it already holds; everything else is prescribed.

Two markers will live in one SQLite file: `_visionset_meta.format_version`, which every
VisionSet build reads, and `alembic_version.version_num`, which only builds that carry Alembic
read. This page fixes how they relate, so that no build - older or newer - ever writes to a file
whose markers it cannot account for.

## Terms

- **L, the final legacy generation**: the last entry of `MIGRATIONS` merged before the baseline
  revision lands. It is 40 (`class_example_bank_entry`, #1857) at the time of writing, and #1861
  records the final value. 0.2.0 shipped format 37; 38 to 40 are unreleased.
- **A pre-Alembic build**: any build whose highest known format `P` is at most L. Every release up
  to 0.2.0 and every build of `main` before the cutover is one.
- **A managed build**: a build that carries the revision chain. Its **head** is the newest
  revision it ships, and **Fh** is the format the head maps to.
- **The baseline revision**: the first revision. On an empty database it creates exactly the
  schema of legacy generation L, from its own operations.

## One revision-to-format mapping

- **One table in code is the authority.** An ordered table of `(revision id, format_version)`
  inside the persistence adapter, beside the revisions. Nothing else - a revision file, a
  docstring, a backup manifest - states a revision's format.
- **It is total over the chain and one-way.** Every revision in the packaged chain appears in it
  exactly once; the format is read from the revision, never the other way. A format number
  never selects which revision to run.
- **The chain is linear.** One head, no branches and no merge revisions: two revisions written in
  parallel are resolved by re-parenting the one merged second, the way two appended legacy
  migrations are today.
- **Formats rise by one per revision, starting above L.** The baseline revision maps to `L + 1`
  (41 at the time of writing); each later revision maps to its parent's format plus one, so
  every revision is distinguishable to every build. Formats 1 to L belong to the legacy chain
  forever, and no revision maps to one of them.
- **Both markers move in the same transaction.** Every commit that advances `alembic_version`
  also writes `format_version = map(revision)`. There is no committed state in which one marker
  has moved and the other has not.
- **A merged revision is never edited**, for the reason a merged legacy migration is never
  edited today: a workspace stamped at it will never run it again.

Why `L + 1` for the baseline, although it changes no schema: the format is the only marker a
pre-Alembic build reads, and it refuses a file stamped above its own `P` with
`WORKSPACE_FORMAT_TOO_NEW` before it changes the journal mode or runs anything (this holds
today). A baseline stamped L would look current to a pre-Alembic build at L, which would open and
write a managed file as though it were legacy. The format is the one fence such a build respects.

What each build does, in both directions:

| Build | Legacy file, format ≤ its own | Legacy file, format above its own | Managed file, at or behind its head | Managed file, ahead of its head |
| --- | --- | --- | --- | --- |
| Pre-Alembic, highest format P ≤ L | migrates along the legacy chain, as today; the file stays legacy | `WORKSPACE_FORMAT_TOO_NEW`, unchanged (today) | `WORKSPACE_FORMAT_TOO_NEW`, unchanged: its format is above L ≥ P | `WORKSPACE_FORMAT_TOO_NEW`, unchanged |
| Managed, head format Fh | bridged and upgraded to its head ([cutover](#cutover)) | none exists: no legacy format exceeds L, and a file without `alembic_version` stamped above L is inconsistent (rule f below) | upgraded to its head, or opened as it is at the head | `WORKSPACE_FORMAT_TOO_NEW`, unchanged |

`format_version` stays the only version any surface shows: backup names
(`pre-migration-v<old>-to-v<new>-…`), the backup manifest, the restore summary and the too-new
refusal all keep reading it, and `latest_format_version` becomes Fh. The revision id is the
adapter's private ledger; this decision adds it to no public surface.

## The five states

A database is classified from evidence read on one read-only connection, inside one read
transaction so the evidence is a single snapshot. Classification writes nothing: no DDL, no
stamp, no journal-mode change. SQLite's own handling of an existing `-wal` file on read is not a
VisionSet write, as today.

Before the database, the opener meets what `WorkspaceService.open` already checks, in this order
(all today): no directory, or not a directory, is `NOT_A_WORKSPACE`; a directory holding a backup
manifest is `NOT_A_WORKSPACE`, because opening would change it; no `visionset.db` is
`NOT_A_WORKSPACE`; `blobs/` that is not a directory is `WORKSPACE_CORRUPT`. Then:

1. A file SQLite cannot read is `WORKSPACE_CORRUPT`; one held past the busy timeout is
   `WORKSPACE_BUSY`.
2. Read the table names, every row of `_visionset_meta`, and every row of `alembic_version`.
3. Decide, first match wins:

| # | Evidence | State | Refusal |
| --- | --- | --- | --- |
| a | no table at all | **empty** | `open`: `WORKSPACE_CORRUPT`, open never creates (today) |
| b | `_visionset_meta` absent, other tables present (with or without `alembic_version`) | **inconsistent** | `WORKSPACE_CORRUPT`, no VisionSet schema (today) |
| c | `_visionset_meta` holds other than exactly one row with an integer `format_version` | **inconsistent** | `WORKSPACE_CORRUPT` |
| d | format above Fh, whatever else the file holds | **future** | `WORKSPACE_FORMAT_TOO_NEW` (today, against `FORMAT_VERSION`) |
| e | no `alembic_version`, format ≤ L | **legacy** | none yet; see below |
| f | no `alembic_version`, format above L | **inconsistent** | `WORKSPACE_SCHEMA_MISMATCH` |
| g | `alembic_version` holds other than exactly one row | **inconsistent** | `WORKSPACE_CORRUPT` |
| h | its revision is not in this build's table | **inconsistent** | `WORKSPACE_SCHEMA_MISMATCH` |
| i | its revision maps to a format other than the stamp | **inconsistent** | `WORKSPACE_SCHEMA_MISMATCH` |
| j | otherwise: one known revision whose mapped format is the stamp | **managed**, at head or behind | none yet; see below |

Rule d precedes the revision rules on purpose: a later build may hold a revision this one has
never seen, and the format alone says it is later. An unknown revision at a format this build
*does* know (rule h) cannot be a later build's - it is a chain this build does not share, such as
a revision that existed only on an unmerged branch.

**Legacy** covers every file of the numbered chain: the 0.0.1b1 and 0.0.1b2 files stamped 12 of
the earlier numbering (recognized by their tables, as `is_pre_baseline` does today), and every
generation from 1 to L, which includes 0.1.0 (31) and 0.2.0 (37).

**The stamp is a claim, and it is checked before any write.** A file the open will write to -
legacy, or managed behind its head - is rehearsed on a copy outside the workspace first (today's
`check_upgrade`); whatever the real upgrade would raise, the rehearsal raises, and the state is
**inconsistent** with that refusal. A managed file at its head is compared, read-only, with the
schema its revision declares; a missing table or column is **inconsistent**,
`WORKSPACE_SCHEMA_MISMATCH`, raised before the journal mode is touched. (Today that comparison
runs after the journal-mode switch; for a file already in WAL mode the difference is nil.)

No new error code is needed: each refusal above is one the existing codes already name - a
damaged or absent ledger is `WORKSPACE_CORRUPT`, a ledger that names a schema the file does not
hold is `WORKSPACE_SCHEMA_MISMATCH`, and a later build's file is `WORKSPACE_FORMAT_TOO_NEW`. An
inconsistent workspace is never repaired, restamped or "adopted" automatically.

```mermaid
stateDiagram-v2
    direction LR
    Empty --> Managed: init runs every revision
    Legacy --> Managed: open rehearses, backs up, bridges, upgrades
    Managed --> Managed: open upgrades to its head
    Inconsistent --> Inconsistent: refused, unchanged
    Future --> Future: refused, unchanged
```

## Refusal before any write

Every refusal above happens on the read-only classification or the rehearsal, so it comes
before the pre-migration backup, before the journal mode is set, before any DDL and before any
stamp. A refused open leaves the workspace's bytes as they were (today, for every refusal but
the at-head schema check, which this decision moves earlier). Retrying a refusal never fills
`backups/`.

## The order of a write

For an open that has to write, and for `init`:

1. classify (read-only), and refuse as above;
2. rehearse on a copy outside the workspace (open only; today);
3. take the verified pre-migration backup (open only; today) - if it fails, nothing is migrated
   and the backup's own error is raised (today);
4. set the journal mode, outside any transaction (today);
5. `BEGIN IMMEDIATE`, taking the write lock before reading anything the decision rests on;
6. classify again under the lock. If the file is now at this build's head, commit nothing. If it
   is in any state other than the one step 1 found or a later point of the same chain, roll back
   and refuse with that state's code. `init` requires **empty** here, and is otherwise refused
   `WORKSPACE_ALREADY_EXISTS`;
7. run what is pending: the missing legacy steps and the bridge for a legacy file, then the
   revisions up to the head;
8. write both markers: `alembic_version` at the head and `format_version = Fh`;
9. compare the schema with the head's declaration, inside the transaction, so a shortfall rolls
   the whole upgrade back (today the check runs after the commit);
10. `COMMIT`.

The whole pending chain - legacy steps, bridge and revisions - is **one transaction**, as the
legacy chain is today: a file is either at its old markers or at the head, never at an
intermediate point no backup was taken for. Step 6 replaces what the legacy chain's
idempotency rule does today for two openers racing on one file; revisions need not be
idempotent, because none ever runs twice.

## Ownership of the transaction

- **The kernel's persistence adapter owns the engine, the connection and the transaction.** It
  issues `BEGIN IMMEDIATE`, `COMMIT` and `ROLLBACK`. Alembic runs on the connection it is handed,
  already inside that transaction: never a second engine, never a connection of its own, never
  an implicit or per-revision commit. Alembic's SQLite default, which treats DDL as
  non-transactional, does not apply; pysqlite's habit of opening a transaction only before DML is
  why the `BEGIN` is explicit (today).
- **Revisions are packaged resources of the persistence adapter**, resolved from the installed
  package. There is no `alembic.ini`, no `env.py` a user discovers or edits, no Alembic command
  in any VisionSet surface, and no user configuration of any kind. Authoring tooling for
  contributors is #1866's and never runs inside a workspace open.
- **Alembic and SQLAlchemy stay private to the adapter.** Neither appears in a port, a service, a
  surface or the SDK, and the adapter grows no public connection, URL or engine option.

**A revision may not:**

- begin, commit or roll back, or release a savepoint it did not create;
- issue a statement SQLite refuses or ignores inside a transaction: `PRAGMA journal_mode`,
  `PRAGMA foreign_keys`, `PRAGMA locking_mode`, `VACUUM`, `ATTACH` or `DETACH`;
- import `_tables`, the mappers, the domain or any other metadata that evolves. A revision pins
  the schema it operates on inside itself, so the next change to `_tables` cannot change what an
  old revision does;
- drop or rebuild a table without counting its dependent rows first. Under
  `PRAGMA foreign_keys = ON`, which every connection sets, `DROP TABLE` cascades silently; this
  applies to Alembic's copy-and-move batch mode as much as to hand-written DDL (today's rule,
  [appending a migration](../../persistence.md#appending-a-migration));
- write `_visionset_meta` or `alembic_version`, which only the adapter writes;
- read anything but the database: no blob, file, environment variable, network or model cache;
- define a downgrade. There is none to run.

SQLite runs `ALTER TABLE`, `CREATE` and `DROP` inside a transaction and rolls them back with it,
which is what lets the chain be one transaction. Its limits are the statements listed above and
`ALTER TABLE`'s narrow vocabulary, which is why rebuilds exist at all.

## Rollback is a restore

- **No downgrade revisions, and no repair in place.** A file moves forward or is refused. The
  rule in [compatibility](../../compatibility.md#persistence) - no downgrade, and an older build
  refuses a migrated file - stays true without change.
- **The way back is the pre-migration backup**, verified as
  [a workspace backup is a verified directory](a-workspace-backup-is-a-verified-directory.md)
  defines it: a snapshot through SQLite's online backup API that passes its quick check, every
  blob matching its name, a manifest written last naming every file's SHA-256, and a restore that
  re-verifies all of it before writing into a fresh directory.
- **No backup, no upgrade.** A backup that fails leaves the workspace unmigrated (today).
- **A failed upgrade leaves nothing.** The transaction rolls back and the file keeps the markers
  and data it had. What remains is by design: the kept pre-migration backup, and the journal mode
  if step 4 switched a rollback-journal file to WAL.

## Transitions

Restore always writes a fresh directory, so it never changes the workspace it came from; its cell
says what the restored copy is.

| Event | Empty | Legacy | Managed, behind | Managed, at head | Inconsistent | Future |
| --- | --- | --- | --- | --- | --- | --- |
| Open, managed build | refused `WORKSPACE_CORRUPT`; unchanged | rehearse, back up, then upgrade (rows below) | rehearse, back up, then upgrade | schema checked read-only; opens, nothing written | refused with its code; unchanged | refused `WORKSPACE_FORMAT_TOO_NEW`; unchanged |
| Open, pre-Alembic build | refused `WORKSPACE_CORRUPT`; unchanged | today's behavior: migrates along the legacy chain if its format ≤ P, else `WORKSPACE_FORMAT_TOO_NEW` | refused `WORKSPACE_FORMAT_TOO_NEW`; unchanged | refused `WORKSPACE_FORMAT_TOO_NEW`; unchanged | today's checks only: refused `WORKSPACE_FORMAT_TOO_NEW` if its format exceeds P; otherwise it may migrate the legacy part, and the file stays inconsistent | refused `WORKSPACE_FORMAT_TOO_NEW`; unchanged |
| `init` | creates the file and runs every revision from the baseline in one transaction: **managed, at head** | refused `WORKSPACE_ALREADY_EXISTS` | refused `WORKSPACE_ALREADY_EXISTS` | refused `WORKSPACE_ALREADY_EXISTS` | refused `WORKSPACE_ALREADY_EXISTS` | refused `WORKSPACE_ALREADY_EXISTS` |
| Restore of a backup in this state | none exists: a backup refuses a database without a stamp, `WORKSPACE_CORRUPT` | restored as legacy; upgrades on its next open, after its own backup | restored as it is; upgrades on its next open | restored as it is | restored as it is if its manifest verifies; its open is refused | refused `WORKSPACE_FORMAT_TOO_NEW` (its manifest format exceeds Fh); nothing written |
| Upgrade succeeds | (inside `init`) **managed, at head** | **managed, at head**; both markers in one commit; backup kept | **managed, at head**; backup kept | nothing pending; no transaction opened | never starts | never starts |
| Upgrade fails | rolled back, and `init` removes what it created; no workspace | rolled back: still **legacy** at its old stamp; backup kept; the cause raised | rolled back: still **behind** at its old markers; backup kept; the cause raised | nothing to fail | never starts | never starts |
| Crash mid-upgrade | the uncommitted schema is discarded; the file left behind is **empty**, refused by `open` (`WORKSPACE_CORRUPT`) and by `init` (`WORKSPACE_ALREADY_EXISTS`) until removed (today) | SQLite discards the uncommitted transaction: still **legacy**; backup kept; the next open repeats rehearsal, backup and upgrade | the same: still **behind** | nothing to interrupt | never starts | never starts |
| Concurrent open | a second `init` finds it no longer empty at step 6: `WORKSPACE_ALREADY_EXISTS` | each opener may rehearse and back up; upgrades serialize on the write lock, and the later one finds the head at step 6 and writes nothing; a lock not obtained within the busy timeout is `WORKSPACE_BUSY`, nothing migrated | the same | both open; nothing written | both refused | both refused |

An upgrade must also not commit under a process that already has the workspace open on the older
schema, such as a running server; how that exclusion is obtained is #1863's, and where it cannot
be obtained the open is refused `WORKSPACE_BUSY` with nothing migrated. A file that is opened and
needs no upgrade - managed at head - takes no exclusion, as today.

## Cutover

- **A legacy file enters the chain through the bridge, and only there.** The bridge (#1862)
  validates first with the checks the legacy chain already has - the pre-baseline conversion and
  its census, the missing legacy steps, then a comparison against the frozen generation-L schema
  - and then writes `alembic_version` at the baseline revision and `format_version = L + 1` in the
  same transaction as everything before it. It transforms no data and issues no DDL of its own:
  everything it vouches for was done by the legacy steps or was already there.
- **The legacy chain freezes at L.** From the commit that adds the baseline revision, `MIGRATIONS`
  takes no new entry, and every schema or data change - including the pending ones in #1770,
  #1758, #1782 and #1783 - arrives as a revision. If one of them merges a legacy migration before
  that commit, L is its number and the mapping starts one above it.
- **Frozen means frozen in behavior.** Migrations 1 to L and the pre-baseline conversion keep
  doing exactly what they do: the 0.0.1b1 to 0.1.0 upgrades, 0.1.0 to 0.2.0 (migrations 32 to 37,
  including 32's deletions, 35's settling and 37's backfill) and the 0.2.0 workspaces at format 37
  behave as today, proven by the released fixtures under `tests/fixtures/workspaces/`. The one
  permitted change is pinning what they read: today migration 1 is `create_all` of the evolving
  `_tables`, and later steps compile columns from it, so #1861 gives the legacy chain a frozen
  copy of the generation-L metadata, and the legacy schema check compares against that copy.
- **A fresh schema and an upgraded one are the same schema.** The baseline revision on an empty
  file, the legacy chain from empty to L, and every released fixture upgraded to L hold
  identical schemas - columns, defaults, constraints, foreign keys, and expression and partial
  indexes, which SQLAlchemy cannot reflect and SQLite's own `CREATE` text can. The same holds at
  every later revision: fresh to there, and bridged then upgraded to there.
- **SQLite is the only runtime in 0.3.0.** PostgreSQL and MySQL are out of scope. What #1864 has
  to keep room for, and nothing more: both markers are ordinary tables that classification reads
  through the catalog, and "the whole chain in one transaction" assumes transactional DDL, which
  PostgreSQL has and MySQL does not (its DDL commits implicitly), so a future engine without it
  cannot meet this contract as written.

## Conservative defaults

Four choices here are the cautious option rather than a settled preference. Changing one is an
amendment to this page, not an implementation detail:

- the baseline maps to `L + 1`, contiguous with the legacy numbers, rather than to a visibly
  separate range;
- an inconsistent workspace is refused, with no repair offered, automated or guided;
- every legacy generation, from the 0.0.1b1 stamp of 12 onward, keeps opening directly;
- refusals reuse the existing codes, and their messages keep today's shape: what was found, that
  nothing changed, and which build to use.

## What this gives the blocked issues

| Issue | The clauses it implements |
| --- | --- |
| #1860 | [Ownership of the transaction](#ownership-of-the-transaction): packaged revisions, injected connection, no configuration, Alembic private to the adapter. |
| #1861 | L and the freeze, the frozen generation-L metadata, the baseline revision at `L + 1`, the mapping table, and the fresh-equals-upgraded requirement ([cutover](#cutover)). |
| #1862 | Rules a to j of [the five states](#the-five-states), the bridge, and "never restamp an inconsistent file". |
| #1863 | [The order of a write](#the-order-of-a-write), [refusal before any write](#refusal-before-any-write), [rollback is a restore](#rollback-is-a-restore), writer exclusion, and `latest_format_version` = Fh for restore's check. |
| #1864 | The room described at the end of [cutover](#cutover). |
| #1866 | One head, a linear chain, a total and contiguous mapping, merged revisions immutable, and schema equality at every revision. |
| #1867 | Every cell of [transitions](#transitions) that an installed wheel can reach, comparing both markers. |

## What this forbids

- a revision that commits, opens its own connection or engine, or runs outside the adapter's
  transaction;
- a format stamp and an `alembic_version` that move in different commits;
- a revision mapped to a format at or below L, two revisions sharing a format, a branch, or a
  merge revision;
- any write - backup, journal mode, DDL, stamp - before a file is classified and, where it will
  be written, rehearsed;
- restamping, adopting or repairing an inconsistent file in place, or "upgrading" a future one;
- a downgrade revision, or any way back other than restoring a verified backup;
- a new legacy migration after the baseline revision lands, or a change to what a frozen one
  does;
- a revision that reads `_tables` or any other evolving metadata;
- `alembic.ini`, a user-visible `env.py`, an Alembic command, or a connection option on any
  public surface.

## Why

A pre-Alembic build will never learn what `alembic_version` is, and it is already in users' hands.
The only lever on it is the format it reads, so the format has to rise the moment a file becomes
managed - and then has to keep meaning something, which is why every revision moves it and both
markers move together. Refusing on read-only evidence keeps the existing promise that a refused
open writes nothing, and keeping the whole chain in one kernel-owned transaction keeps the other
existing promise, that a failed or interrupted upgrade leaves the file as it was. Without a
downgrade path the verified backup is the way back, so nothing may run without one.
