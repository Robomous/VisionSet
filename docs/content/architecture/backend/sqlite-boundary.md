# SQLite boundary

SQLite is the only database engine VisionSet supports in 0.3.0. This page inventories what the
persistence layer takes from SQLite, so that a later engine has a list to answer instead of a
codebase to read. It adds no engine, no driver and no connection option; the selection and
admission rules are the [dialect boundary](../../persistence.md#dialect-boundary).

## Where the boundary is

Every SQLite-specific construct lives in
[`kernel/adapters/`](../../../../src/visionset/kernel/adapters/). Nothing outside that package
imports `sqlite3`, SQLAlchemy or Alembic, or spells a SQLite function, pragma or catalog table; a
test in `tests/architecture/` scans for both. The frozen revisions and the legacy migration chain
under that package keep their SQLite spelling by design and are never edited.

## What is SQLite-specific

| Construct | Where | What it does |
| --- | --- | --- |
| Filtered unique index on a JSON expression | `_tables.py` (`ANNOTATION_TAG_UNIQUE`) | One classification tag per asset and class; other geometries are excluded by the predicate. |
| Filtered unique index on a JSON expression | `_tables.py` (`PRE_LABEL_LIVE_UNIQUE`) | One live pre-labeling run per annotation job; the loser of a race gets a refused insert. |
| Unique index over `coalesce(json_extract(...))` terms | `_tables.py` (`SOURCE_ORIGIN_UNIQUE`) | One origin is one source; the coalesce makes a missing key collide. |
| `COLLATE NOCASE` unique indexes | `_tables.py` (project, token and connection names) | ASCII case-insensitive uniqueness; the services handle the rest of Unicode. |
| `json_extract` and `json_each` in queries | `sqlite_metadata_store.py` (orphan guards) | Which annotations a schema narrowing would orphan; attribute keys go through `json_each` because a JSON path cannot quote a `"`. |
| `rowid` ordering | `sqlite_metadata_store.py`, `_tables.py` | Insertion order for lists and a tie-break for equal timestamps. |
| `INSERT ... ON CONFLICT` through the SQLite dialect | `_mappers.py`, `sqlite_metadata_store.py` | Idempotent inserts and an upsert. |
| `PRAGMA foreign_keys` and `busy_timeout` | `sqlite_metadata_store.py` | Per-connection posture; foreign keys are off in SQLite until asked. |
| `PRAGMA journal_mode = WAL` | `sqlite_metadata_store.py` (`initialize`) | Set once, outside the migration transaction, after the too-new check. |
| Write lock by a no-op `UPDATE`, snapshot by `BEGIN` | `sqlite_metadata_store.py` (`hold_writes`, `read_snapshot`) | Takes the lock now rather than at the first real write. |
| Online backup API | `sqlite_database_archive.py`, `sqlite_metadata_store.py` | A consistent copy that includes the write-ahead log, for backups and the upgrade rehearsal. |
| `PRAGMA integrity_check` and `quick_check` | `sqlite_database_archive.py` | Backup verification and the pre-migration snapshot check. |
| `mode=ro`, `immutable=1`, `query_only` | `sqlite_database_archive.py` | Inspecting a database without writing sidecars. |
| `sqlite_master` | `sqlite_database_archive.py`, `revision_runner.py`, `sqlite_metadata_store.py` | Catalog reads. |
| Authorizer denying `journal_mode`, `foreign_keys`, `locking_mode`, `ATTACH` and transaction control | `revision_runner.py` | Keeps a revision from changing the posture the runner relies on. |
| Extended result names (`SQLITE_BUSY*`, `SQLITE_FULL`, `SQLITE_READONLY*`) | `sqlite_metadata_store.py`, `sqlite_database_archive.py` | Translation into `WorkspaceBusy`, `WorkspaceDiskFull` and `WorkspaceNotWritable`. |
| `flock` on the workspace directory | `directory_reservation.py` | Not a database construct: a filesystem lock guarding the file lifecycle. |
| Process identity of a running job's owner | `process_owner.py` | Not a database construct; it reads `/proc` or the OS. |

The index rows name `_tables.py`, the current declaration. The DDL a fresh file runs today comes
from the frozen legacy chain (`_legacy_tables.py`), which carries the same indexes; the tests
below run against what a fresh file gets.

All of it is already behind the adapters package, so nothing was moved for 0.3.0. The two
adapter-private modules that carry the most (`_tables.py` and `sqlite_metadata_store.py`) are
where a second engine's equivalents would plug in.

## What a second engine has to answer

None of this is decided. Each cell is the open question, not a plan.

| Need | PostgreSQL | MySQL and MariaDB |
| --- | --- | --- |
| JSON extraction | `jsonb` operators and `jsonb_each`; the stored column would have to be `jsonb`, and number and boolean comparison differs from `json_each`. | `JSON_EXTRACT` and `JSON_TABLE`; JSON strings come back quoted unless unquoted. |
| Partial unique indexes | `CREATE UNIQUE INDEX ... WHERE` exists. | No partial indexes; a generated column would be needed. |
| Expression unique indexes | Supported. | Functional key parts, version-dependent. |
| Case-insensitive names | `citext` or a `lower()` index; `NOCASE` is ASCII-only, so the folding differs. | Collation-dependent, and Unicode-aware by default, so the folding differs. |
| Write lock, snapshot reads | `SELECT ... FOR UPDATE` or an advisory lock; `BEGIN IMMEDIATE` has no equivalent. | `FOR UPDATE`; isolation levels differ. |
| Transactional DDL | Yes. | No, so the engine is refused. |
| Foreign keys | Always enforced. | Always enforced on InnoDB. |
| Journal and WAL | The server owns it; no per-file setting. | The server owns it. |
| Online backup and the upgrade rehearsal | `pg_dump` or a template database; a copy is not a file. | `mysqldump` or a clone; a copy is not a file. |
| Integrity checks | `amcheck` and checksums; no single answer equal to `integrity_check`. | `CHECK TABLE`. |
| Ordering by insertion | No `rowid`; an explicit sequence or timestamp. | No `rowid`; an auto-increment key. |
| Error translation | SQLSTATE. | Error numbers and SQLSTATE. |
| UUIDs, timestamps, booleans | Native types; the text mapping would change. | Native types or text; the mapping would change. |

## What the tests pin

[`tests/kernel/test_sqlite_specific_behavior.py`](../../../../tests/kernel/test_sqlite_specific_behavior.py)
runs on real SQLite files. It checks that each filtered or expression unique index refuses a
duplicate and admits what its predicate excludes, that the orphan predicate answers present,
missing, null, nested and non-string attribute values, that the integrity check finds damaged
and truncated files, and that a snapshot taken over uncheckpointed write-ahead-log content equals
its source in schema and rows.
