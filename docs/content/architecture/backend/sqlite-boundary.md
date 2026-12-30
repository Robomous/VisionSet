# SQLite boundary

SQLite is the only database engine VisionSet supports in 0.4.0. This page inventories what the
persistence layer takes from SQLite, so that a later engine has a list to answer instead of a
codebase to read. It adds no engine, no driver and no connection option; the selection and
admission rules are the [dialect boundary](../../persistence.md#dialect-boundary).

## Where the boundary is

Every SQL construct, driver import and SQLite error name is inside
[`kernel/adapters/`](../../../../src/visionset/kernel/adapters/). Nothing outside that package
imports `sqlite3`, SQLAlchemy or Alembic, or spells a SQLite function, pragma or catalog table; a
test in `tests/architecture/` scans for both. That is not the same as saying nothing SQLite-shaped
lives elsewhere: see [Outside the adapters package](#outside-the-adapters-package).

The frozen revisions and the legacy migration chain under that package keep their SQLite
spelling by design and are never edited.

## What is SQLite-specific, inside the adapters

The index rows name `_tables.py`, which declares the metadata. The DDL a fresh file runs today
comes from the frozen legacy chain (`_legacy_tables.py`), which carries the same indexes; the
tests below run against what a fresh file gets.

| Construct | Where | What it does |
| --- | --- | --- |
| Filtered unique index on a JSON expression | declared in `_tables.py` (`ANNOTATION_TAG_UNIQUE`); a fresh file gets it from `_legacy_tables.py` | One classification tag per asset and class; other geometries are excluded by the predicate. |
| Filtered unique index on a JSON expression | `_tables.py` (`PRE_LABEL_LIVE_UNIQUE`); a fresh file gets it from `_legacy_tables.py` | One live pre-labeling run per annotation job; the loser of a race gets a refused insert. |
| Unique index over `coalesce(json_extract(...))` terms | `_tables.py` (`SOURCE_ORIGIN_UNIQUE`); a fresh file gets it from `_legacy_tables.py` | One origin is one source; the coalesce makes a missing key collide. |
| `COLLATE NOCASE` unique indexes | `_tables.py` (project, token and connection names); `_legacy_tables.py` | ASCII case-insensitive uniqueness; the services handle the rest of Unicode. |
| `json_extract` and `json_each` in queries | `sqlite_metadata_store.py` (orphan guards), `migrations.py` | Which annotations a schema narrowing would orphan; attribute keys go through `json_each` because a JSON path cannot quote a `"`. |
| Row triggers calling `randomblob` | declared in `_tables.py` (`EVIDENCE_MARK_TRIGGERS`); a fresh file gets them from a revision | Move a dataset's evidence mark with any write its evidence depends on, whoever makes it. |
| `rowid` ordering | `sqlite_metadata_store.py` (job claim tie-break, source and occurrence listings), `migrations.py` (the pre-baseline conversion and the job migration) | Insertion order for lists and a tie-break for equal timestamps. |
| `INSERT ... ON CONFLICT` through the SQLite dialect | `_mappers.py`, `sqlite_metadata_store.py` | Idempotent inserts and an upsert, with a conflict target. |
| Error-message parsing | `sqlite_job_queue.py`, `sqlite_metadata_store.py` | The pre-label race loser is recognised by the index name inside the SQLite error text; busy, full and read-only fall back to wording (`is locked`, `disk is full`, `readonly database`) when a driver carries no result code. |
| `sqlite_job_queue.py` | the module | The job queue relies on the live-run index refusing a second insert, which it recognises by the index name. |
| Pre-baseline conversion | `migrations.py` | Runs on files written by 0.0.1b1 and b2: `PRAGMA quick_check`, `foreign_key_check`, `table_info`, `json_extract`, `rowid` and `CREATE TEMP TABLE`. Live, not historical. |
| `PRAGMA foreign_keys` and `busy_timeout` | `sqlite_metadata_store.py` | Per-connection posture; foreign keys are off in SQLite until asked. |
| `PRAGMA journal_mode = WAL` | `sqlite_metadata_store.py` (`initialize`) | Set once, outside the migration transaction, after the too-new check. |
| Plain `BEGIN` | `sqlite_metadata_store.py` (the upgrade, `read_snapshot`, `_copy_to`) | A workaround for pysqlite opening a transaction only before DML, so DDL would otherwise autocommit. |
| Write lock by a no-op `UPDATE`, snapshot by `BEGIN` | `sqlite_metadata_store.py` (`hold_writes`, `read_snapshot`) | Takes the write lock now rather than at the first real write. |
| Online backup API | `sqlite_database_archive.py`, `sqlite_metadata_store.py` | A consistent copy that includes the write-ahead log, for backups and the upgrade rehearsal. |
| `PRAGMA integrity_check` and `quick_check` | `sqlite_database_archive.py` | Backup verification (full) and the snapshot check before a backup is kept (quick). |
| `mode=ro`, `immutable=1`, `query_only` | `sqlite_database_archive.py` | Inspecting a database without writing sidecars. |
| `sqlite_master` | `sqlite_database_archive.py`, `revision_runner.py`, `sqlite_metadata_store.py` | Catalog reads. |
| Authorizer denying `journal_mode`, `foreign_keys`, `locking_mode`, `ATTACH` and transaction control | `revision_runner.py` | Keeps a revision from changing the posture the runner relies on. |
| Result names `SQLITE_BUSY*`, `SQLITE_LOCKED`, `SQLITE_FULL`, `SQLITE_READONLY*` | `sqlite_metadata_store.py`, `sqlite_database_archive.py` | Translation into `WorkspaceBusy`, `WorkspaceDiskFull` and `WorkspaceNotWritable`. |
| A second database file | `sqlite_derived_result_store.py` | `derived/results.sqlite` holds disposable answers in a file of its own: rollback journal, `auto_vacuum = FULL`, `synchronous = OFF`, `user_version` as its format, its size checked against a budget. It has no migrations, and a second engine need not replace it. |
| Result codes `SQLITE_CORRUPT`, `SQLITE_NOTADB` and `SQLITE_ERROR` | `sqlite_derived_result_store.py` | Tell a file to discard from one that is only busy. |
| `flock` on the workspace directory | `directory_reservation.py` | Not a database construct: a filesystem lock guarding the file lifecycle. |
| Process identity of a running job's owner | `process_owner.py` | Not a database construct; it reads `/proc` or the OS. |

Observation, not changed here: the read-only translation matches by exact name in the store
(`SQLITE_READONLY`, `_CANTLOCK`, `_DIRECTORY`) but by prefix in the archive, so
`SQLITE_READONLY_DBMOVED` is reported as not writable by a backup and as corruption by the store.

Observation, not changed here: the SQL orphan predicate and `OrphanGuard.matches` agreed on every
reachable guard shape, but a guard with both `unset=True` and an `option` would not have: SQL
reads it as `NOT EXISTS(key = attribute AND value = option)`, `matches` ignores the option. No
code builds that guard, and `OrphanGuard` now refuses to be constructed with both.

## Outside the adapters package

These SQLite facts are known to live outside the package. They are left for a later slice and
were not moved here; `tests/architecture/test_sqlite_stays_in_adapters.py` pins this exact set, so
a new one fails the test.

- **Sidecar file names.** `DB_SIDECAR_FILENAMES` in `kernel/domain/layout.py` names the `-wal`
  and `-shm` files, and `kernel/services/workspace_service.py` deletes them.
- **The integrity answer.** `DATABASE_OK` in `kernel/domain/backup.py` is `"ok"`, what
  `PRAGMA integrity_check` answers. It is used in `kernel/domain/backup.py` and
  `kernel/services/backup_service.py`, and `cli/workspaces.py` compares against a literal `"ok"`.
- **The concrete progress reporter.** `SqliteProgressReporter` is imported by `jobs/_worker.py`,
  `jobs/prelabel.py` (which also branches on `isinstance` to read its `fence`),
  `inference/prelabel_run.py` and `inference/tracking_run.py`.

## What a second engine has to answer

None of this is decided. Each cell is the open question, not a plan. Only SQLite is supported.

| Need | PostgreSQL | MySQL | MariaDB |
| --- | --- | --- | --- |
| JSON extraction | `->>` and `json_each` exist on `json` as well as `jsonb`; `jsonb` is preferable. Comparison of numbers and booleans against text differs from SQLite's `json_each`. | `JSON_EXTRACT` and `JSON_TABLE`; strings come back quoted unless unquoted. | `JSON_EXTRACT` and `JSON_TABLE`; JSON is an alias for text, with its own comparison rules. |
| Partial unique indexes | `CREATE UNIQUE INDEX ... WHERE` exists. | None; a functional key part such as `CASE WHEN ... THEN col END` (8.0.13 and later, NULLs distinct) or a generated column. | None; no functional key parts, so a generated column. |
| Expression unique indexes | Supported, on `json` too. | Functional key parts. | Not supported. |
| Case-insensitive names | `citext` or a `lower()` index; `NOCASE` is ASCII-only, so the folding differs. | Default `utf8mb4_0900_ai_ci` is accent- as well as case-insensitive, so the folding differs. | Collation-dependent and Unicode-aware, so the folding differs. |
| Write lock and snapshot reads | The no-op `UPDATE` in `hold_writes` ports unchanged. Snapshot reads map to `REPEATABLE READ`. | The no-op `UPDATE` ports; snapshot reads need `REPEATABLE READ`, the InnoDB default. | Same as MySQL. |
| Plain `BEGIN` workaround | Not needed: the driver does not defer. | Not needed. | Not needed. |
| Transactional DDL | Yes. | No, so the engine is refused. | No, so the engine is refused. |
| Foreign keys | Always enforced. | Always enforced on InnoDB. | Always enforced on InnoDB. |
| Journal and WAL | The server owns it; no per-file setting. | The server owns it. | The server owns it. |
| Online backup and the upgrade rehearsal | `pg_dump` or a template database; a copy is not a file. | `mysqldump` or a clone; a copy is not a file. | `mariadb-dump` or a physical backup; a copy is not a file. |
| Integrity checks | `amcheck` and checksums; no single answer equal to `integrity_check`. | `CHECK TABLE`. | `CHECK TABLE`. |
| Ordering by insertion | No `rowid`; an explicit sequence or timestamp. | No `rowid`; an auto-increment key. | No `rowid`; an auto-increment key. |
| Upserts | `ON CONFLICT` with a conflict target. | No `ON CONFLICT` and no conflict target: `ON DUPLICATE KEY UPDATE` or `INSERT IGNORE`. | Same as MySQL. |
| Error-message parsing | Parse nothing: SQLSTATE and the constraint name on the exception. | Error numbers; the key name is in the message. | Error numbers; the key name is in the message. |
| Authorizer | None; restrict a revision by role privileges instead. | None; privileges. | None; privileges. |
| Read-only open modes | A read-only transaction or role. | A read-only transaction or user. | Same as MySQL. |
| Error translation | SQLSTATE. | Error numbers and SQLSTATE. | Error numbers and SQLSTATE. |
| UUIDs, timestamps, booleans | Native types; the text mapping would change. | Native types or text; the mapping would change. | Native types or text; the mapping would change. |

## What the tests pin

[`tests/kernel/test_sqlite_specific_behavior.py`](../../../../tests/kernel/test_sqlite_specific_behavior.py)
runs on real SQLite files. It checks that each filtered or expression unique index refuses a
duplicate and admits what its predicate excludes, that the orphan predicate answers present,
missing, null, nested and non-string attribute values and agrees with `OrphanGuard.matches`, that
the full integrity check finds what the quick one does not and that damaged and truncated files
are detected, and that a snapshot taken over uncheckpointed write-ahead-log content equals its
source in schema and rows.
