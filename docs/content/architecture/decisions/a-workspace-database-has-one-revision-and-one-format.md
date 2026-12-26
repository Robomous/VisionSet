# A workspace database has one revision and one format

Status: **accepted** ([#1859](https://github.com/Robomous/VisionSet/issues/1859), under the epic
[#1858](https://github.com/Robomous/VisionSet/issues/1858)). This page is the contract the epic's
later issues implemented. It was written before the cutover, so "today" and "(today)" below mark
what held then, some of which still does; [persistence](../../persistence.md#migrations-and-format_version)
and [Recovering a workspace](../../recovery.md#upgrading) describe the behavior now in force.

Two markers live in one SQLite file: `_visionset_meta.format_version`, which every
VisionSet build reads, and `alembic_version.version_num`, which only builds that carry Alembic
read. This page fixes how they relate, so that no build - older or newer - changes the schema or
data of a file whose markers it cannot account for.

## Terms

- **L, the final legacy generation**: the last entry of `MIGRATIONS` merged before the baseline
  revision lands. It is 40 (`class_example_bank_entry`, #1857): #1861 froze the chain there and
  maps the baseline to 41. 0.2.0 shipped format 37; 38 to 40 first ship in 0.3.0.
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
  every revision is distinguishable to every build of `main`. A build of an unmerged branch that
  appended its own legacy generation `L + 1` would take a baseline file as its own; that is
  what the freeze below prevents. Formats 1 to L belong to the legacy chain forever, and no
  revision maps to one of them.
- **L is derived, never written down.** #1861 pins it with a test: the legacy chain's length
  equals L, and the baseline maps to `MIGRATIONS[-1].version + 1`, with L read from the list
  rather than a literal, so a legacy migration merged after the freeze fails that test.
- **Both markers move in the same transaction.** Every commit that advances `alembic_version`
  also writes `format_version = map(revision)`. There is no committed state in which one marker
  has moved and the other has not.
- **`_visionset_meta` stays one row**, `id = 1`, with an integer `format_version`, for every build,
  legacy and managed alike.
- **A revision is immutable once merged to `main`**, not only once released, for the reason a merged legacy migration is never
  edited today: a workspace stamped at it will never run it again.

Why `L + 1` for the baseline, although it changes no schema: the format is the only marker a
pre-Alembic build reads, and it refuses a file stamped above its own `P` with
`WORKSPACE_FORMAT_TOO_NEW`. A baseline stamped L would look current to a pre-Alembic build at L,
which would open and write a managed file as though it were legacy. The format is the one fence
such a build respects.

What each build does, in both directions:

| Build | Legacy file (format ≤ L, no `alembic_version`) | Managed file, format ≤ the build's highest | Managed file, format above the build's highest |
| --- | --- | --- | --- |
| Pre-Alembic, highest format P ≤ L | at or below P: migrates along the legacy chain, as today, and stays legacy; above P: `WORKSPACE_FORMAT_TOO_NEW` | none: every managed format exceeds L ≥ P | `WORKSPACE_FORMAT_TOO_NEW`. From 0.0.1b5 the refusal comes before anything is written; 0.0.1b1 to 0.0.1b4 switch the file to WAL first, rewriting the journal-mode header bytes and nothing else |
| Managed, head format Fh | bridged and upgraded to its head ([cutover](#cutover)) | upgraded to its head, or opened as it is at the head | `WORKSPACE_FORMAT_TOO_NEW` (rule d), unchanged |

A file without `alembic_version` stamped above L is not legacy: at or below Fh it is
inconsistent (rule f), above Fh it is future (rule d).

`format_version` stays the only version any surface shows: backup names
(`pre-migration-v<old>-to-v<new>-…`), the backup manifest, the restore summary and the too-new
refusal all keep reading it, and `latest_format_version` becomes Fh. The revision id is the
adapter's private ledger; this decision adds it to no public surface.

## The states

**Absent** - no `visionset.db` - is where `init` starts, and the only state it acts on. Every
existing file, a zero-byte or table-less one included, is refused by `init` with
`WORKSPACE_ALREADY_EXISTS`, and a directory holding anything else is `WORKSPACE_NOT_EMPTY`
(both today). `open` refuses an absent file with `NOT_A_WORKSPACE` (today).

An existing file is classified from evidence read in one read transaction, so the evidence is a
single snapshot. The connection is read-write with `PRAGMA query_only = ON`, as the backup's
snapshot connection is today - never `mode=ro`, which leaves `-wal` and `-shm` behind on a WAL
database, and never `immutable=1`, which skips the write-ahead log's content. Classification
issues no DDL, no stamp and no journal-mode change. What SQLite itself does - replaying or
checkpointing an existing `-wal` file, and removing the sidecars when the last connection closes -
is not a VisionSet write.

Before the database, the opener meets what `WorkspaceService.open` already checks, in this order
(all today): no directory, or not a directory, is `NOT_A_WORKSPACE`; a directory holding a backup
manifest is `NOT_A_WORKSPACE`, because opening would change it; no `visionset.db` is
`NOT_A_WORKSPACE`; `blobs/` that is not a directory is `WORKSPACE_CORRUPT`. Then:

1. Reading can fail as today: among others, a file SQLite cannot read is `WORKSPACE_CORRUPT`,
   one held past the busy timeout is `WORKSPACE_BUSY`, and a storage fault is
   `WORKSPACE_NOT_WRITABLE` or `WORKSPACE_DISK_FULL`.
2. Read the table names, every row of `_visionset_meta`, every row of `alembic_version`, and the
   number of rows in `workspace`.
3. Decide, first match wins:

| # | Evidence | State | Refusal |
| --- | --- | --- | --- |
| a | no table at all | **empty** | `open`: `WORKSPACE_CORRUPT`, open never creates (today) |
| b | `_visionset_meta` absent, other tables present (with or without `alembic_version`) | **inconsistent** | `WORKSPACE_CORRUPT`, no VisionSet schema (today) |
| c | `_visionset_meta` holds other than exactly one row, `id = 1`, with an integer `format_version` | **inconsistent** | `WORKSPACE_CORRUPT` |
| c2 | `workspace` holds other than exactly one row | **inconsistent** | `WORKSPACE_CORRUPT` |
| d | format above Fh, whatever else the file holds | **future** | `WORKSPACE_FORMAT_TOO_NEW` (today, against `FORMAT_VERSION`) |
| e | no `alembic_version`, format ≤ L | **legacy** | none yet; see below |
| f | no `alembic_version`, format above L | **inconsistent** | `WORKSPACE_SCHEMA_MISMATCH` |
| g | `alembic_version` holds other than exactly one row | **inconsistent** | `WORKSPACE_CORRUPT` |
| h | its revision is not in this build's table | **inconsistent** | `WORKSPACE_SCHEMA_MISMATCH` |
| i | its revision maps to a format other than the stamp | **inconsistent** | `WORKSPACE_SCHEMA_MISMATCH` |
| j | otherwise: one known revision whose mapped format is the stamp | **managed**, at head or behind | none yet; see below |

Rule c is new: today zero rows is already `WORKSPACE_CORRUPT`, but several rows make the store's
read raise an untranslated SQLAlchemy error, and the archive reads whichever row comes first.
Rule c2 moves today's check forward: `open` refuses a file without exactly one `workspace` row
only after the rehearsal, the backup, the journal-mode switch and the committed migration.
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
head's metadata; a missing table or column is **inconsistent**, `WORKSPACE_SCHEMA_MISMATCH`,
raised before the journal mode is touched. Today that comparison runs after the journal-mode
switch, so a refused file in rollback-journal mode - a restored backup is one, because a backup's
snapshot is written in that mode - has its header rewritten before the refusal.

No new error code is needed: a damaged or absent ledger is `WORKSPACE_CORRUPT`, a ledger that
names a schema the file does not hold is `WORKSPACE_SCHEMA_MISMATCH`, and a later build's file is
`WORKSPACE_FORMAT_TOO_NEW`. The other refusals an open raises today - `WORKSPACE_BUSY`,
`WORKSPACE_DISK_FULL`, `WORKSPACE_NOT_WRITABLE`, `BACKUP_DESTINATION_REFUSED` and
`BACKUP_VERIFICATION_FAILED`, from the rehearsal and the backup - are unchanged. An inconsistent
workspace is never repaired, restamped or "adopted" where it is: the one repair there is writes a
new workspace ([recovery into a new directory](#recovery-into-a-new-directory)).

```mermaid
stateDiagram-v2
    direction LR
    Absent --> Managed: init runs every revision
    Legacy --> Managed: open rehearses, backs up, bridges, upgrades
    Managed --> Managed: open upgrades to its head
    Legacy --> Inconsistent: the rehearsal refuses
    Managed --> Inconsistent: the rehearsal or the schema check refuses
    Inconsistent --> Inconsistent: refused, unchanged
    Future --> Future: refused, unchanged
```

## Refusal before any write

Every refusal above happens on the read-only classification or the rehearsal, so it comes before
the pre-migration backup, before the journal mode is set, before any DDL and before any stamp. A
refused open leaves the workspace's schema, data and markers as they were. Today two refusals
come after a write: the at-head schema check, after the journal-mode switch, and the
`workspace`-row check, after the whole migration; rules c2 and the at-head check above move both
earlier. Retrying a refusal never fills `backups/`.

**An open at the head writes one thing at most.** After classification and the read-only schema
check, it sets the journal mode to WAL, which rewrites the header of a file still in
rollback-journal mode, such as a restored backup (today). That is the only write an at-head open
makes.

## The order of a write

For an open that has to upgrade:

1. classify, and refuse as above;
2. rehearse on a copy outside the workspace (today);
3. obtain the writer exclusion #1863 defines, so no other process writes to the workspace from
   here to the commit;
4. take the verified pre-migration backup - if it fails, nothing is migrated and the backup's own
   error is raised (today);
5. set the journal mode, outside any transaction (today);
6. `BEGIN IMMEDIATE`, taking the write lock before reading anything the decision rests on;
7. read the markers again. If they are now this build's head, commit nothing. If they differ in
   any other way from what step 1 read, roll back and refuse with `WORKSPACE_BUSY`: what would be
   upgraded is not what was rehearsed and backed up. There is no automatic restart; opening again
   starts from step 1;
8. run what is pending: the missing legacy steps and the bridge for a legacy file, then the
   revisions up to the head, with `alembic_version` and `format_version` written as
   [below](#ownership-of-the-transaction);
9. compare the schema with the head's metadata, inside the transaction, so a shortfall rolls the
   whole upgrade back (today the check runs after the commit);
10. `COMMIT`.

For `init`, on an absent file: steps 5 and 6, then step 7 requires the file `init` itself created
to be still table-less (otherwise `WORKSPACE_ALREADY_EXISTS`), then steps 8 to 10 from the
baseline. **A refused `init` removes nothing.** Today a failed `init` removes `visionset.db`,
its sidecars and `blobs/`, or the whole directory it created; that undo may run only for a
failure after this `init`'s own transaction began creating the schema, never for a refusal at
step 7, whose file belongs to whoever won.

The whole pending chain - legacy steps, bridge and revisions - is **one transaction**, as the
legacy chain is today: a file is either at its old markers or at the head, never at an
intermediate point no backup was taken for. Today two openers racing on one file are safe only
as a side effect of the legacy idempotency rule; revisions are not required to be idempotent, so
step 7 is what keeps a revision from running twice.

## Ownership of the transaction

- **The kernel's persistence adapter owns the engine, the connection and the transaction.** It
  issues `BEGIN IMMEDIATE`, `COMMIT` and `ROLLBACK`; pysqlite's habit of opening a transaction
  only before DML is why the `BEGIN` is explicit (today). Alembic never gets a second engine or a
  connection of its own.
- **Alembic is configured on the connection after `BEGIN IMMEDIATE`.** Alembic decides at
  configuration whether the connection is already in a transaction, and only then makes its own
  transaction handling a no-op. Configured earlier, Alembic's SQLite dialect, which declares DDL
  non-transactional, begins and commits a transaction per revision. The flag it reads is
  SQLAlchemy's, which an autobegun connection sets without SQLite holding a transaction, so the
  adapter's own `BEGIN IMMEDIATE` is what makes the transaction real.
- **Alembic's version bookkeeping counts as the adapter's write.** Alembic creates
  `alembic_version` and updates it after every revision itself, inside that transaction. The
  adapter writes `format_version` in the same transaction - after each revision or once before
  the commit, #1860's choice - so at the commit both markers name the head. A test in which the
  second of two pending revisions fails must find the first revision's changes and both markers
  rolled back, by reading the database, not a flag.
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
- rebuild a table from reflection. SQLAlchemy cannot reflect an expression or partial index -
  `uq_source_project_kind_path_fps_ranges_scale` and `uq_annotation_asset_classification` are
  two - so a rebuild from reflection, Alembic's batch mode included, drops them silently. A
  rebuild names its full pinned table and re-creates every index from its own text;
- drop or rebuild a table without counting and preserving its dependent rows. Every connection
  sets `PRAGMA foreign_keys = ON`, under which `DROP TABLE` cascades silently (today's rule,
  [the frozen legacy chain](../../persistence.md#the-frozen-legacy-chain));
- write `_visionset_meta` or `alembic_version` from its own code;
- read anything but the database: no blob, file, environment variable, network or model cache;
- define a downgrade. There is none to run.

**Foreign keys stay on for the whole chain.** SQLite's documented table-rebuild procedure turns
them off and runs `PRAGMA foreign_key_check` before the commit. That is ruled out: the switch
cannot happen inside a transaction, so it would cover every step of the chain, and the frozen
legacy steps run in that same transaction and rely on cascades - migration 32 deletes an
annotation and its track observation goes with it. A rebuild copies the dependent rows aside and
back instead, as migration 26 does.

SQLite runs `ALTER TABLE`, `CREATE` and `DROP` inside a transaction and rolls them back with it,
which is what lets the chain be one transaction. Its limits are the statements listed above and
`ALTER TABLE`'s narrow vocabulary, which is why rebuilds exist at all.

## Rollback is a restore

- **No downgrade revisions, and no repair in place.** A file moves forward or is refused, and a
  repair only ever produces [a new workspace](#recovery-into-a-new-directory). The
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
  if step 5 switched a rollback-journal file to WAL.

## Recovery into a new directory

An amendment to the original decision, which allowed no repair at all. A legacy file whose markers
are sound can still be refused because its schema drifted, for example by a build that was never
released. `visionset workspace check` diagnoses it, and `visionset workspace recover` writes a new
workspace from it, within these limits:

- **The source is only read.** Recovery works on a consistent snapshot in a hidden sibling of a
  fresh destination and renames it into place last, as a restore does. A refusal publishes nothing
  and removes the parent directories it created. The snapshot is SQLite's online backup under a
  read lock wherever SQLite can read the file without writing to it. Where it cannot - a rollback
  journal to replay, or a directory it cannot write - the database, its log and its journal are
  copied as files and SQLite settles the copy. That copy is accepted only if the identity, times
  and bytes of every file are the same after it as before; it is then what a crash at that moment
  would have left, which SQLite recovers. Otherwise it is retried, then refused `WORKSPACE_BUSY`.
- **Only a file classified legacy (rule e) is recovered.** A future file, and one its markers make
  empty or inconsistent, keeps its refusal; so does a managed one whose schema has a gap. A file
  that opens needs no recovery and is refused one.
- **One transaction does all of it:** the pending legacy steps, the repair, the comparison with the
  frozen generation-L schema, the baseline stamp and the revisions to the head. Nothing is stamped
  unless that comparison finds no difference.
- **The repair may lose nothing.** It may drop a column generation L does not declare when every
  row holds `NULL` in it, and drop or rebuild an index that is not generation L's. Every other
  difference refuses the recovery and is named: an undeclared column holding any value, a value or
  trigger a legacy step would discard, an extra or missing table, a missing or altered column, the
  column order, a foreign key, a trigger, a view, and rows that a rebuilt unique index refuses.
  Legacy migration 26 rebuilds `frame_occurrence` and `track_observation`, so on a file stamped
  before it those two are compared, and repaired or refused, before the legacy steps run.
- **No file is left out.** A recovery is refused `WORKSPACE_CORRUPT` when `blobs/` or `exports/` is
  a link or not a directory, holds a link or something unreadable, or lacks a blob the database
  names. The copied blobs are compared with those names again before the result is published.

A check rehearses the same code on a temporary copy and looks for the same missing or unreadable
files. It does not hash blobs, so a damaged one is found only by the recovery or by a verify.

## Transitions

Restore always writes a fresh directory, so it never changes the workspace it came from; its row
says what the restored copy is. `P` is a pre-Alembic build's highest format.

| Event | Absent | Empty | Legacy | Managed, behind | Managed, at head | Inconsistent | Future |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Open, managed build | `NOT_A_WORKSPACE` | `WORKSPACE_CORRUPT`; unchanged | rehearse, back up, upgrade (rows below) | rehearse, back up, upgrade | schema checked read-only; opens; at most the WAL switch is written | refused with its code; unchanged | `WORKSPACE_FORMAT_TOO_NEW`; unchanged |
| Open, pre-Alembic build | `NOT_A_WORKSPACE` | `WORKSPACE_CORRUPT`; unchanged | today's behavior: migrates along the legacy chain if its format ≤ P, else `WORKSPACE_FORMAT_TOO_NEW` | `WORKSPACE_FORMAT_TOO_NEW`; 0.0.1b1 to 0.0.1b4 rewrite the journal-mode header first | the same | today's checks only: `WORKSPACE_FORMAT_TOO_NEW` if its format exceeds P; otherwise it may migrate the legacy part, and the file stays inconsistent | `WORKSPACE_FORMAT_TOO_NEW`; as for a managed file |
| `init` | creates the file and runs every revision from the baseline in one transaction: **managed, at head**; `WORKSPACE_NOT_EMPTY` if the directory holds anything | `WORKSPACE_ALREADY_EXISTS`; unchanged | `WORKSPACE_ALREADY_EXISTS` | `WORKSPACE_ALREADY_EXISTS` | `WORKSPACE_ALREADY_EXISTS` | `WORKSPACE_ALREADY_EXISTS` | `WORKSPACE_ALREADY_EXISTS` |
| Restore of a backup in this state | none exists: every backup holds a stamped database | none exists: a backup refuses a database without a stamp, `WORKSPACE_CORRUPT` | restored as legacy; upgrades on its next open, after its own backup | restored as it is; upgrades on its next open | restored as it is, in rollback-journal mode; its first open switches it to WAL | restored as it is if its manifest verifies; its open is refused | `WORKSPACE_FORMAT_TOO_NEW` (its manifest format exceeds Fh); nothing written |
| Upgrade succeeds | (inside `init`) **managed, at head** | never starts | **managed, at head**; both markers in one commit; backup kept | **managed, at head**; backup kept | nothing pending; no transaction opened | never starts | never starts |
| Upgrade fails | rolled back; `init` removes only what it created | never starts | rolled back: still **legacy** at its old stamp; backup kept; the cause raised | rolled back: still **behind** at its old markers; backup kept; the cause raised | nothing to fail | never starts | never starts |
| Crash mid-upgrade | the uncommitted schema is discarded and a table-less file is left: **empty** (today) | never starts | SQLite discards the uncommitted transaction: still **legacy**; backup kept; the next open repeats rehearsal, backup and upgrade | the same: still **behind** | nothing to interrupt | never starts | never starts |
| Concurrent open | two `init`s: one wins; the other is refused `WORKSPACE_ALREADY_EXISTS` or `WORKSPACE_NOT_EMPTY` and removes nothing | both refused | the writer exclusion admits one upgrade; the other is refused `WORKSPACE_BUSY`, or, arriving after the commit, finds the head and writes nothing | the same | both open; at most one WAL switch | both refused | both refused |

An upgrade is refused `WORKSPACE_BUSY`, with nothing migrated, while another process - a running
server, a long CLI command - has the workspace open. The exclusion is #1863's, and so is how
another process is detected on SQLite ([follow-up notes](#follow-up-notes-for-the-blocked-issues)).
An open at the head takes no exclusion, as today.

## Cutover

- **A legacy file enters the chain through the bridge, and only there.** The bridge (#1862)
  validates first with the checks the legacy chain already has - the pre-baseline conversion and
  its census, the missing legacy steps, then a comparison against the frozen generation-L schema -
  and then writes `alembic_version` at the baseline revision and `format_version = L + 1` in the
  same transaction as everything before it. It transforms no data and issues no DDL of its own:
  everything it vouches for was done by the legacy steps or was already there. Migration 26 rebuilds
  `frame_occurrence` and `track_observation` from their declared columns, so on a file stamped
  before it those two tables, and any trigger on them, are also compared before the legacy steps
  run; a difference is refused `WORKSPACE_SCHEMA_MISMATCH`, because the later comparison could no
  longer see it. A declared index that is only absent is not refused there: an interrupted upgrade
  leaves that, and the rebuild creates the index. If nothing is rebuilt, the later comparison
  still refuses it.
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
  Migrations 2 to L stay idempotent, for the reason they are today: migration 1 creates the whole
  generation-L schema, which already holds what each of them adds.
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

## Decisions

Recorded with this page ([#1859](https://github.com/Robomous/VisionSet/issues/1859)). Changing one
is an amendment to this page, not an implementation detail. The three marked *decided default*
are settled for 0.3.0 too; their wording, and anything else #1862 and #1863 implement, may be
refined there without amending this page.

- **The first managed format is 41**, `L + 1`, contiguous with the legacy numbers: the fence an
  older build reads needs only to be one above everything it knows.
- **0.3.0 opens every legacy generation directly**, 0.0.1b1 and 0.0.1b2 (stamp 12 of the earlier
  numbering), 0.1.0 and 0.2.0 included: a workspace written by one release opens in every later
  one ([compatibility](../../compatibility.md#persistence)).
- **An upgrade is refused `WORKSPACE_BUSY` while another process has the workspace open**: a
  process holding the older schema in mind must not see it change underneath it.
- **A revision is immutable once merged to `main`**: builds of `main` write workspaces too, and a
  workspace stamped at a revision never runs it again.
- **An inconsistent workspace is refused, and never repaired in place** (decided default,
  amended): where the markers disagree a repair would have to guess which is right, and the verified
  backup is the way back. Where they are sound and only a legacy schema drifted, nothing is
  guessed, and [recovery into a new directory](#recovery-into-a-new-directory) is allowed.
- **Refusal messages keep today's shape** (decided default): what was found, that nothing
  changed, and which build to use; #1862 and #1863 may refine the wording. A schema mismatch met
  while opening a workspace also names `visionset workspace check`.
- **Markers that changed under the lock refuse the upgrade `WORKSPACE_BUSY`, with no automatic
  restart** (decided default): the rehearsal and backup describe a state that no longer exists,
  and opening again redoes both.

## What this gives the blocked issues

| Issue | The clauses it implements |
| --- | --- |
| #1860 | [Ownership of the transaction](#ownership-of-the-transaction): packaged revisions, Alembic configured inside the adapter's transaction, both markers in it, no configuration, Alembic private to the adapter. |
| #1861 | L and the freeze with its test, the frozen generation-L metadata, the baseline revision at `L + 1`, the mapping table, and the fresh-equals-upgraded requirement ([cutover](#cutover)). |
| #1862 | Rules a to j of [the states](#the-states), the bridge, and "never restamp an inconsistent file". |
| #1863 | [The order of a write](#the-order-of-a-write), the writer exclusion, [refusal before any write](#refusal-before-any-write), [rollback is a restore](#rollback-is-a-restore), and `latest_format_version` = Fh for restore's check. |
| #1864 | The room described at the end of [cutover](#cutover). |
| #1866 | One head, a linear chain, a total and contiguous mapping, merged revisions immutable, and schema equality at every revision. |
| #1867 | Every cell of [transitions](#transitions) that an installed wheel can reach, comparing both markers. |

## Follow-up notes for the blocked issues

Notes for the issues that implement this contract. They are not part of #1859 and prescribe no
implementation beyond the contract above; each issue may meet a clause another way.

- **#1860**
  - a test in which the second of two pending revisions fails, reading the database to find the
    first revision's changes and both markers rolled back;
  - an import contract keeping `alembic`, and ideally `sqlalchemy`, inside the persistence
    adapter; today only the shared libraries are kept away from `sqlalchemy`;
  - a check that no revision imports `_tables`, the mappers or the domain;
  - the wheel installs Alembic's own `alembic` console command into the user's environment. It
    cannot reach a workspace without an `alembic.ini` or `env.py`, which VisionSet never provides;
    "no Alembic command" means no VisionSet surface exposes or documents one;
  - a revision that tries to end or escape the caller's transaction (`COMMIT`, `ROLLBACK`, `BEGIN`,
    or `RELEASE` of the caller's savepoint), or to change `journal_mode`, `foreign_keys` or
    `locking_mode`, is refused at run time by an authorizer on the caller's connection. After a
    denied commit through SQLAlchemy the transaction is invalid, and the caller's next call must be
    a rollback.
- **#1861**
  - a test pinning L from the legacy list, never a literal, and the baseline at
    `MIGRATIONS[-1].version + 1`;
  - mapping tests: total over the packaged chain, one head, contiguous from `L + 1`, and the
    head's format equal to `latest_format_version`. That last test is deferred until the runner
    is wired into opening a workspace (#1862, #1863): until then `latest_format_version` is L;
  - the frozen copy fixes the schema only. The legacy chain's data backfills still import live
    domain code, and the store's `_absent` and `_first_gap` still read `_tables`; both are left
    to the bridge and cutover issues.
- **#1862**
  - classification tests for rules a to j and c2: several `_visionset_meta` rows (today an
    untranslated error), several `alembic_version` rows, zero or several `workspace` rows, an
    unknown revision at a known format, and a file without `alembic_version` stamped above L;
  - given a revision the packaged chain does not know, the runner surfaces Alembic's own error;
    classification (rule h) is what turns that into `WORKSPACE_SCHEMA_MISMATCH` before any write;
  - a test that a table rebuild keeps the expression and partial indexes;
  - the table above puts c2 before d, so a later build's file whose `workspace` no longer holds
    exactly one row is refused as corrupt, not as too new. #1863 may revisit the order.
- **#1863**
  - **open point:** a way to detect, on SQLite, that another process has the workspace open, so
    an upgrade can be refused `WORKSPACE_BUSY` before it writes; WAL readers do not block a
    writer, so the write lock alone does not say it;
  - the writer exclusion obtained before the backup, `BEGIN IMMEDIATE`, and the marker re-check;
  - the at-head schema check moved before the journal-mode switch, the schema check inside the
    transaction, and the `workspace`-row check moved into classification;
  - `init` requiring a table-less file under the lock, and a refused `init` removing nothing;
  - optionally, the revision id recorded in the backup manifest beside the format;
  - Alembic logs `Context impl SQLiteImpl.` at `INFO`; keep it out of CLI output.
  - **as implemented:** the open point is met with what SQLite and the operating system already
    hold, and no lock file. (1) The workspace directory is locked with `flock(LOCK_EX | LOCK_NB)`
    from the writer exclusion until `COMMIT`; it conflicts with a second upgrader and with the
    shared directory reservations exports take, creates nothing, and is released by the kernel
    when the process dies. (2) Every connection to a WAL database keeps a shared lock on the file
    while it is open, idle or not and whichever build opened it, so a connection in exclusive
    locking mode that cannot read the file within the busy timeout means another opener: that is
    `WORKSPACE_BUSY`. An open workspace keeps one idle connection for its lifetime so it is seen.
    (3) The upgrade transaction itself runs in exclusive locking mode, so a WAL connection that
    opened the file between the check and `BEGIN IMMEDIATE` is refused too, but only once it has
    read the file: until then it holds no lock. (4) The markers are re-read under the exclusion
    and under the write lock; the `workspace`-row count is not among them, and a change to it
    after classification is caught by the row check `open` makes once the upgrade returns.
    (5) `init` holds the directory with the same lock until it returns or has undone its work, so
    a second `init` is `WORKSPACE_BUSY`; `initialize()` in its create-only mode refuses any file
    but a table-less one `WORKSPACE_ALREADY_EXISTS`, and a failed one removes the file only if it
    made it and, under the file's exclusive lock, finds it still table-less or holding the
    schema it committed, so where the directory lock is skipped a creator that won the write
    lock after a rollback keeps its schema. Failure modes: a crash releases both kinds of lock, and the rolled-back
    transaction leaves both markers as they were; a rollback-journal file holds no lock while
    idle, so an opener between statements on a file not yet switched to WAL is not seen; on
    Windows (no `flock`) and where a network file system refuses the lock, the directory lock is
    skipped with a warning and only SQLite's locking remains, which a network file system does
    not make reliable;
  - the revision id is not recorded in the backup manifest: the manifest forbids unknown fields,
    so adding one means a manifest version, and the record keeps the revision id private to the
    ledger. The manifest's `format_version` is the head's format.
- **#1864**: the transactional-DDL capability as a condition for any future engine.
- **#1868**: the persistence page, which said there was no Alembic, rewritten once the cutover
  landed, and the `migrations.py` module docstring with it.

## What this forbids

- a revision that commits, opens its own connection or engine, or runs outside the adapter's
  transaction, and an Alembic context configured before that transaction began;
- a format stamp and an `alembic_version` that move in different commits;
- a revision mapped to a format at or below L, two revisions sharing a format, a branch, or a
  merge revision;
- any write - backup, journal mode, DDL, stamp - before a file is classified and, where it will
  be upgraded, rehearsed; and an upgrade of markers other than the ones rehearsed and backed up;
- a refused `init` that removes anything;
- restamping, adopting or repairing an inconsistent file in place, or "upgrading" a future one;
- a recovery that writes to its source, publishes into a directory that holds anything, discards a
  value, or stamps a file that still differs from the frozen legacy schema;
- a downgrade revision, or any way back other than restoring a verified backup;
- a new legacy migration after the baseline revision lands, or a change to what a frozen one
  does;
- a revision that reads `_tables` or any other evolving metadata, rebuilds a table from
  reflection, or runs with foreign keys off;
- `alembic.ini`, a user-visible `env.py`, an Alembic command, or a connection option on any
  public surface.

## Why

A pre-Alembic build will never learn what `alembic_version` is, and it is already in users' hands.
The only lever on it is the format it reads, so the format has to rise the moment a file becomes
managed - and then has to keep meaning something, which is why every revision moves it and both
markers move together. Refusing on read-only evidence keeps the existing promise that a refused
open leaves the workspace as it was, and keeping the whole chain in one kernel-owned transaction
keeps the other existing promise, that a failed or interrupted upgrade leaves the file as it
was. Without a downgrade path the verified backup is the way back, so nothing may run without
one, and nothing may run on a state the backup does not hold.
