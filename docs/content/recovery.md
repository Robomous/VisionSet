# Recovering a workspace

What to do when something has gone wrong with a workspace, or before something can: back it up,
check it, restore it, upgrade it and roll the upgrade back, and recover from a full disk, a refused
write, a damaged file or a process that was killed mid-operation. Each section says what VisionSet
does on its own and what is left to you. How each mechanism works is on the pages linked from it;
this page is the procedure.

VisionSet is local-first: one workspace directory on one machine, served by one server process.
Nothing here offers replication, failover or high availability.

## Before you touch a damaged workspace

1. **Stop everything that has it open** - the server, and any CLI or MCP process pointed at it.
2. **Copy the whole directory aside** with `cp -a`, including `visionset.db-wal` and
   `visionset.db-shm` if they exist. The write-ahead log holds committed data that is not in
   `visionset.db` yet, so copying the database alone loses it.
3. **Never delete `visionset.db-wal`**, and never delete anything under `blobs/`, which is the
   data.

There is no in-place repair. A damaged workspace is replaced by restoring a backup into a fresh
directory, never by writing over a workspace - see
[A workspace backup is a verified directory](architecture/decisions/a-workspace-backup-is-a-verified-directory.md).
A workspace that is intact but whose schema drifted can be
[recovered into a new directory](#a-workspace-whose-schema-drifted).

## Back up

```bash
visionset workspace backup /mnt/backups/road-signs-2026-11-30
```

MCP: `backup_workspace`. There is no REST route and no browser control: a backup reads and writes
directories on the machine that holds the workspace.

- Safe while a server is running. The database is copied as one consistent snapshot, write-ahead
  log included.
- The destination must not exist or must be empty, and must be outside the workspace. Put it on
  another disk: that is what protects against losing this one.
- The backup holds `visionset.db`, `blobs/`, `exports/` and `backup-manifest.json`. It leaves out
  `uploads/`, a pre-release `models/` directory, `.ui-session`, `backups/`, `derived/` and temporaries,
  none of which is workspace content. It has no staged uploads and no model weights, which live in the
  user's Hugging Face cache and never in a workspace: a restored workspace keeps every connection's
  pinned model and revision, and on a machine whose cache lacks them you set the connection up
  again ([fetching weights](inference.md#fetching-weights)).
- A file the workspace has already lost does not stop the backup. It is listed as `missing`, and
  restoring that backup needs `--partial`. A lost preview is listed apart, and never blocks a restore.
- It does not open or migrate the workspace, so it works on a workspace this build would migrate.

Details: [workspaces.md](workspaces.md#backup-verify-and-restore).

## Verify

```bash
visionset workspace verify /mnt/backups/road-signs-2026-11-30   # a backup
visionset workspace verify                                       # the current workspace
```

MCP: `verify_workspace`. A backup is re-hashed file by file against its manifest. A workspace has
every blob re-hashed against its name, every blob the database names looked for, and the database
run through `PRAGMA integrity_check`, on a read-only connection - nothing is migrated or written.

The answer is a report - `missing`, `mismatched`, `unexpected`, `database` and `ok` - and the CLI
**exits 1 when anything does not match**, so `verify ... && echo intact` works in a script. A
closed workspace is read without a lock, so a server that starts writing during the check can make
it report damage that is not there: run it again before acting on a finding.

## Restore

```bash
visionset workspace verify /mnt/backups/road-signs-2026-11-30
visionset workspace restore /mnt/backups/road-signs-2026-11-30 ~/datasets/road-signs-restored
```

MCP: `restore_workspace`. The backup is verified first and any finding but a missing or damaged
preview refuses the restore with `BACKUP_VERIFICATION_FAILED`, before anything is written. When
images or exports are missing or damaged in the backup, `visionset workspace restore --partial`
leaves them out, restores everything else and lists them. `visionset backfill-thumbnails` renders
missing previews again. The destination must not exist or must be empty
(`RESTORE_DESTINATION_REFUSED`), so a restore can never overwrite a workspace: restore beside it,
stop the server, then swap the two directories yourself. A backup taken by a later VisionSet is
`WORKSPACE_FORMAT_TOO_NEW`. A backup from an older one is restored as it is and migrates, after its
own pre-migration backup, the first time it is opened.

## Upgrading

Stop the server and install the new version. The first time it opens a workspace written by an
older one, it:

1. **rehearses the migration** on a copy of the database in the system's temporary directory, so a
   workspace it cannot upgrade is refused before anything is written to it;
2. **makes sure nothing else has it open** - a server, a CLI or MCP command, another program - and
   refuses with `WORKSPACE_BUSY` if something does;
3. **backs the workspace up** into
   `<workspace>/backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/`, with blobs and
   published exports hard-linked where the file system allows;
4. **migrates it in place**, in one transaction.

If any of these fails, the workspace is left at its old generation, unchanged. A failed migration
leaves its backup behind, and the next open takes another before it tries again. An older
VisionSet [refuses a migrated workspace](#opening-a-migrated-workspace-with-an-older-visionset).
Pre-migration backups are never deleted
automatically; delete one yourself once you no longer need to go back. Because its blobs are hard
links, it shares the workspace's disk: for a copy elsewhere, run `visionset workspace backup` after
installing the new version and before anything opens the workspace.

A workspace carries two markers, and the upgrade writes both in its one transaction:
`format_version` (in `_visionset_meta`), which every build reads, and the Alembic revision
(`alembic_version`), which a workspace written before the Alembic baseline does not have until it is
upgraded. The upgrade is drawn in [persistence.md](persistence.md#the-upgrade-start-to-finish).
Only SQLite is supported as the database.

Workspaces written by 0.0.1b1 to 0.0.1b6, by 0.1.0, by 0.2.0, by 0.3.0, by 0.3.1 and by 0.4.0 are
tested to upgrade, from fixtures rebuilt from each tag (`tests/kernel/test_workspace_upgrade.py`). Every
release in them keeps its manifest hash. Splits are tested with workspaces from 0.0.1b1, 0.1.0 and
0.3.1 (`tests/kernel/test_workspace_upgrade_history.py`): each asset stays in the fold that version
gave it.

What an older version never recorded reads as unknown, not as zero. An ingest from before
format 49 says that its items were not recorded, and an image without labels counts as reviewed only
when the workspace records that somebody settled it
([the rule and its limits](datasets.md#a-member-emptied-and-never-settled)).

The stamp in a backup's name and manifest says which build wrote it:

| Written by | `format_version` |
| --- | --- |
| 0.0.1b1, 0.0.1b2 | 12, of the numbering 0.0.1b3 replaced - converted when opened |
| 0.0.1b3 | 18 |
| 0.0.1b4 | 20 |
| 0.0.1b5 | 26 |
| 0.0.1b6 | 30 |
| 0.1.0 | 31 |
| 0.2.0 | 37 |
| 0.3.0, 0.3.1 | 45 |
| 0.4.0, 0.4.1 | 50 |

### From 0.1.0

Stop the server, install the new version, and open the workspace once. Migrations 32 to 40
after 0.1.0's generation 31 run after the rehearsal and the pre-migration backup, then the bridge
stamps the baseline revision and every revision above it runs. Migrations 38 to 40 are described
under [From 0.2.0](#from-020). Migrations 32 to 37:

- **32** deletes an annotation whose geometry holds a NaN or infinite number, with its track
  observation, and drops a non-finite attribute value or default. Nothing is repaired. A workspace
  written by 0.1.0 can hold such a value only if one was stored before the domain refused it, and
  the backup keeps the originals.
- **33** adds the table that records which model made a label, and leaves existing labels
  without a record.
- **34** adds the ordered stages of a composite label; existing rows read as no stages.
- **35** allows one live pre-labeling run per annotation job. A file that holds two for one job
  keeps the oldest `running` one (else the oldest `queued`) and settles the others with a reason,
  `cancelled` for a queued row and `failed` for a running one; the backup keeps the originals.
- **36** adds the table that holds the one depth map an image asset may carry. No earlier
  generation stored one, so nothing is backfilled.
- **37** records whether each depth map was measured, imported or estimated, and how many estimated
  maps a release left out. Each existing map is backfilled from its `source`: one shaped
  `<model_id>@<40 hex digits>` is what depth estimation wrote and becomes `estimated`; every other
  map becomes `imported`, since nobody declared it measured. A release row reads the excluded count
  as 0, which is true of every release published before.

Release manifests do not carry the model record, so migrations 33 and 34 move no manifest hash. A release that holds a depth map is written as manifest version 17; releases without one keep their version and bytes. To go back,
restore the pre-migration backup and install the build that wrote it, as below; `0.1.0` is
`python -m pip install "visionset==0.1.0"`.

### From 0.2.0

Stop the server, install the new version, and open the workspace once. A workspace written by 0.2.0
is stamped format 37 and has no `alembic_version` table. After the rehearsal and the pre-migration
backup, migrations 38 to 40 run, then the bridge stamps the baseline revision, then every revision
above it:

- **38** adds how a label accepted from a proposal was derived; existing labels read as not recorded.
- **39** adds the table that describes stored embeddings; nothing is backfilled.
- **40** adds the table that holds a class's example bank; nothing is backfilled.

The baseline revision is format 41 and changes no table. The revisions above it, to format 45, which 0.3.0 and 0.3.1 share:

- **42** adds the tables that hold [saved curation views](curation.md); nothing is backfilled.
- **43** adds the confidence floor a model label cleared; existing labels read as not recorded.
- **44** adds how much of its scope a saved view's vector comparison read; nothing is backfilled.
- **45** adds a record of the labels a pre-labeled frame held when proposals were accepted on it, so
  undoing the acceptance can return the frame to review; nothing is backfilled.

Both name the backup `pre-migration-v37-to-v45-...`. 0.4.0 and 0.4.1 go on to format 50, through the revisions
under [From 0.3.0 or 0.3.1](#from-030-or-031), and name it `pre-migration-v37-to-v50-...`.
To go back, restore it and install 0.2.0 as below.

### From 0.3.0 or 0.3.1

Stop the server, install the new version, and open the workspace once. 0.3.0 and 0.3.1 both write format 45. After the
rehearsal and the pre-migration backup, named `pre-migration-v45-to-v50-...`, these revisions run:

- **46** adds indexes that make deleting an asset fast; no row changes.
- **47** rewrites text holding half of a cut character, in label attributes, schemas, schema drafts,
  ingest reports and capture parameters, as a visible escape such as `\ud800`. The backup keeps the
  originals.
- **48** adds a mark that moves whenever a dataset's analytics evidence changes, so stored answers are
  not reused after it.
- **49** adds a record of every item an ingest or a video import read. Nothing is backfilled: an earlier
  run reports its items as not recorded.
- **50** adds a record of the images worked on in a batch that was then deleted. Nothing is backfilled.

0.3.0 and 0.3.1 refuse the migrated workspace. To go back, restore the backup and install the version
that wrote it, as below. To move only between 0.3.0 and 0.3.1, see
[From 0.3.0](#from-030).

### From 0.3.0

0.3.1 writes the same format, 45, so opening a 0.3.0 workspace migrates nothing and takes no backup.
Stop the server, install the new version and start it again.

0.3.0 can open the workspace again, with one exception. A [recipe](preprocessing.md) that uses version 2
of `rotate` is unknown to 0.3.0, and one such recipe stops it from reading any recipe of that project.
0.3.1 writes that version in the Classification preset and whenever *Tilt* is switched on in the
browser, whatever the corner color. Before going back, delete those recipes with 0.3.1.

### From 0.4.0

0.4.1 writes the same format, 50, so opening a 0.4.0 workspace migrates nothing and takes no backup.
Stop the server, install the new version and start it again. 0.4.0 can open the workspace again.

An export of a release published before the upgrade can differ from an earlier export of it, because
0.4.1 corrects how several formats write polygons and boxes. The release and its manifest hash do not
change.

### Rolling an upgrade back

The way back is the pre-migration backup. Work done after the upgrade is not in it.

```bash
# with the new version still installed: it has the restore command, and restoring does not migrate
visionset workspace verify ~/datasets/road-signs/backups/pre-migration-v20-to-v26-20261130T091500Z-1a2b3c4d
visionset workspace restore ~/datasets/road-signs/backups/pre-migration-v20-to-v26-20261130T091500Z-1a2b3c4d \
    ~/datasets/road-signs-v20

# then go back to the build that wrote format_version 20
python -m pip install --pre "visionset==0.0.1b4"
cd ~/datasets/road-signs-v20 && visionset server
```

If `verify` reports missing or changed images, the restore is refused until you add `--partial`, which
leaves those images out and lists them. The damaged files stay in the backup.

The restored workspace holds exactly the markers it had before the upgrade: the old
`format_version` and, for a workspace written before the Alembic baseline, no `alembic_version`
table. The build that wrote it opens it as it is, and the new build upgrades it again on its next
open, after another backup. The backup's name and manifest carry the old `format_version`; the
manifest's `visionset_version` is the build that took the backup, so choose the release to install
from the table above, not from that field.

Keep the migrated workspace until the restored one is confirmed to work. Opening the restored
directory with the new version again migrates it again, after another backup.

### Opening a migrated workspace with an older VisionSet

There is no downgrade, and an older build does not try one. It reads `format_version`, finds it
newer than it understands, and refuses with `WORKSPACE_FORMAT_TOO_NEW` before writing anything:

```text
workspace format_version 45 is newer than this VisionSet understands (max 37); it was written either
by a later VisionSet, which opening it needs, or by one whose generations were numbered differently,
which no build will open
```

The refusal writes nothing and takes no backup; a file left in WAL mode by an unclean shutdown may
still have its log read and checkpointed, which is SQLite's doing, not an upgrade. A new build
refuses a workspace that names a revision it does not ship, at a format it knows, with
`WORKSPACE_SCHEMA_MISMATCH`; the same code covers a stamp above the legacy range with no revision
recorded, and a revision whose format is not the stored one (the two markers disagree). Either way the remedy is to open it with the VisionSet that
wrote it or a later one, or to restore a backup taken before the migration, as above.

## When open refuses

A refusal on open leaves the workspace's data as it was. The CLI prints the message as its
one-line error and exits 1. Over REST, `WORKSPACE_BUSY`, `WORKSPACE_FORMAT_TOO_NEW`,
`WORKSPACE_SCHEMA_MISMATCH`, `WORKSPACE_DISK_FULL` and `WORKSPACE_NOT_WRITABLE` publish their
message; for the others the full message is in the server's log under the `incident_id` the response
carries ([api.md](api.md#the-5xx-contract)).

| Code | What it means | What to do |
| --- | --- | --- |
| `WORKSPACE_FORMAT_TOO_NEW` | A later VisionSet wrote it, or one that numbered its generations differently. The file is unchanged and no backup is taken. | Install the version that wrote it, or a later one; an older build refuses a migrated workspace this way ([details](#opening-a-migrated-workspace-with-an-older-visionset)). If the message says the numbering differs, no build will open it. |
| `WORKSPACE_SCHEMA_MISMATCH` | The schema is not the one its stamp names: a migration found a table or column missing, in a workspace below format 26, `frame_occurrence` or `track_observation` has an altered definition, or a column, index or trigger VisionSet does not declare, a 0.0.1b1 or 0.0.1b2 workspace holds tables or columns those builds did not write (or lacks ones they did), the conversion could not carry it intact, the stored revision is one this build does not ship, a stamp above the legacy range has no revision recorded, or the revision and the stamp disagree. Refused during the rehearsal, before any backup. | Keep using the build that wrote it, or create a new workspace and import the data again. The message names the first difference, and `visionset workspace check` all of them; if it reports the workspace recoverable, [recover it](#a-workspace-whose-schema-drifted) instead. |
| `WORKSPACE_CORRUPT` | The database is not readable, carries no VisionSet schema (no tables, or tables but no `_visionset_meta`), `_visionset_meta` is not exactly one row with an integer `format_version`, more than one revision is recorded, it does not hold exactly one workspace row, fails its quick check or a foreign key (a 0.0.1b1 or 0.0.1b2 file), or `blobs/` or `exports/` holds a symbolic link the backup will not follow. | See [A damaged workspace](#a-damaged-workspace). For a symbolic link, replace it with the files it points at. |
| `WORKSPACE_BUSY` | Another process held the database past the 5 s busy timeout while it was being copied for the rehearsal or the backup; or, for a workspace that needs upgrading, anything else had it open, or it changed while it was being opened. Nothing was written. | Stop the other process - a server, a long CLI command, another program holding the file - and open again. |
| `WORKSPACE_DISK_FULL`, `WORKSPACE_NOT_WRITABLE` | The rehearsal's temporary directory, or `backups/`, has no room or refuses writes. The message names which. | See [A full disk](#a-full-disk) and [A refused write](#a-refused-write). |
| `BACKUP_DESTINATION_REFUSED` | `backups/` is a file, or the backup's directory already exists. | Move the file named `backups` aside and open again. |
| `BACKUP_VERIFICATION_FAILED` | The pre-migration snapshot fails SQLite's quick check. No backup was kept and nothing was migrated. | Treat the workspace as damaged: [A damaged workspace](#a-damaged-workspace). |
| `NOT_A_WORKSPACE` | No `visionset.db`, or the directory is a backup. | Point at the workspace, or restore the backup first. |

## A workspace whose schema drifted

A build that was never released can leave a workspace with a column or an index no release
declares. Opening it is refused with `WORKSPACE_SCHEMA_MISMATCH`, although no data is damaged.

```bash
visionset workspace check ~/datasets/road-signs
visionset workspace recover ~/datasets/road-signs ~/datasets/road-signs-recovered
```

`check` never writes the workspace: it copies the database to the system's temporary directory and
tries the upgrade there. It exits 0 when this build opens the workspace and 1 when it does not, and
reports one outcome:

| Outcome | What it means | What to do |
| --- | --- | --- |
| `current` | It opens as it is. | Nothing. |
| `upgradable` | It opens, after a backup and an [upgrade](#upgrading). Another process holding it can still refuse that with `WORKSPACE_BUSY`. | Open it. |
| `recoverable` | It does not open, and every difference is one `recover` repairs. | Run `recover`. |
| `refused` | It does not open and cannot be recovered. The report gives the refusal and, for a drifted schema, each difference that blocks recovery. | Follow the refusal's row [above](#when-open-refuses). |

`recover` writes a new workspace and leaves the source as it was. It drops a column this build does
not declare only when every row holds `NULL` in it, and drops or rebuilds indexes that differ; then
it upgrades the copy to this build's format. Anything else - an undeclared column that holds a
value, an extra or missing table, a changed column, a trigger, rows that break a rebuilt unique
index - refuses the recovery with `WORKSPACE_SCHEMA_MISMATCH`, naming each, and publishes nothing.
A workspace that opens is refused with `WORKSPACE_RECOVERY_NOT_NEEDED`.

It copies what a [backup](#back-up) copies. Two things about the files refuse it:

- `WORKSPACE_CORRUPT`: a blob the database names is missing, or `blobs/` or `exports/` is a link, is
  not a directory, or holds something that cannot be read. `check` reports the same. Put the files
  back, from a backup if there is one, then try again.
- `BACKUP_VERIFICATION_FAILED`: a blob does not match its name. `check` does not hash blobs, so it
  does not report this.

`visionset workspace verify` lists every missing or damaged blob. The destination must not exist or must be empty, and must be outside the source. Keep the source until
the recovered workspace is confirmed to work.

Neither command needs to write the source, so a read-only copy or mount works. If the workspace was
killed while open, its write-ahead log or rollback journal is read and left as it was; SQLite may
create `visionset.db-shm` beside the database.

## A full disk

`WORKSPACE_DISK_FULL`. Nothing is damaged: the write that hit it was rolled back or its
half-written file removed. Free space on the disk the message names, then repeat the operation -
for a job, launch it again; for a failed ingest, resume it. Do not free space by deleting from
`blobs/`. `uploads/`, `exports/` and `derived/` are reproducible and safe to delete.

The upgrade rehearsal needs three times the size of the database and its write-ahead log free in
the system's temporary directory, not on the workspace's disk. When that is the disk that is full, free space there or
point `TMPDIR` at a larger one for the open.

A quota (`EDQUOT`) on the database file is reported by SQLite as a disk I/O error and arrives as
`WORKSPACE_CORRUPT`. If a workspace on a quota-limited volume reports corruption, check the quota
first. Details: [persistence.md](persistence.md#when-a-write-fails-disk-full-and-permissions).

## A refused write

`WORKSPACE_NOT_WRITABLE`: a permission error or a read-only file system. The message names the
part that refused - database, blob store, exports, uploads, a backup or restore destination, or the
temporary directory - and never a path. Make sure the user running VisionSet owns the workspace
and everything under it (`chown -R`), and that the volume is not mounted read-only, then repeat
the operation. Nothing is damaged.

## A damaged workspace

`WORKSPACE_CORRUPT` is the error for a workspace that cannot be used for a reason waiting will not
fix: an unreadable database, a disk I/O error, a schema that is not VisionSet's.

1. Do the three steps in [Before you touch a damaged workspace](#before-you-touch-a-damaged-workspace).
2. Run `visionset workspace verify` on it. It never refuses for damage; it reports which blobs are
   missing or changed and what `integrity_check` says about the database.
3. Verify your most recent backup, then restore it into a fresh directory and serve that one.
   Work done after the backup is lost; the report from step 2 says which blobs differ.

A pre-migration backup under `backups/` is a backup like any other and can be restored the same
way.

## Interrupted work

A process killed mid-operation never leaves a half-applied transaction, and never leaves a partly
written file at a path inside the workspace that VisionSet reads or serves. What it can leave, and the remedy:

| Interrupted | What is left | What to do |
| --- | --- | --- |
| A background job, by a server restart | The job row `failed` with "the server stopped while this job was running". An idempotent job - export, weight download, integrity check, thumbnail backfill, pre-labeling - is queued again as a new row automatically. | Nothing for those. For an ingest, see below. |
| A pre-label run, by its process being killed (an inline CLI or MCP run, or a server holding a dispatched one) | The row `running`, its `worker` naming the dead process as `<kind>:<host>:<pid>:<start>:<machine>`; the frames already entered stay `pre_labeled`. | Nothing when the process is provably gone on this machine: the next launch over the job, or the next server start, settles it `failed`, and a live owner's row is left alone. A server's dispatched run reading `unknown` is settled by the next server start too. When an inline run's `pre_label_run.owner_liveness` reads `unknown` (the row names another machine or process namespace, the platform refused the probe, or no start time was recorded), nothing settles it automatically: check that the process really is not running, then abandon it with `visionset job abandon-pre-label JOB_ID --run RUN_ID --owner OWNER` or `POST /jobs/{job_id}/pre-label/abandon?confirm=true`, giving the run id and owner exactly as read. That settles the row `failed` with `PRE_LABEL_RUN_ABANDONED`, kills nothing, and keeps every frame entered; the next launch resumes what is still unlabeled. Should the old run still be going, its next write is refused `PRE_LABEL_RUN_SUPERSEDED` and it stops. Until the row is settled, an equivalent launch waits for it and a different one is refused `PRE_LABEL_RUN_CONFLICT`. Supported for one workspace on one machine; see [the jobs architecture page](architecture/backend/jobs.md#run-ownership-recovery-and-the-fence). |
| A background job, by its worker being killed while the server runs | The job row `failed`, and any other job running in the pool at that moment `failed` too; no automatic retry. The server replaces the worker pool, so jobs launched or still queued afterwards run normally. | Launch the failed jobs again. No restart is needed. |
| A tracking run, when MLflow tracking is on | A run on the tracking server can stay `RUNNING`: its close is queued behind the job and is lost if the process is killed before it is sent. VisionSet tries once to close a run of a lost worker or a restarted server as `FAILED`. | Nothing in VisionSet. The job row is authoritative; treat a `RUNNING` run with no live job as abandoned. See [tracking](tracking.md#runs-left-open). |
| An ingest, by a crash | The `ingest_job` row stuck at `running`, which nothing resumes; blobs already stored, possibly assets in no batch. | Ingest the source again - the same `visionset ingest` line, `POST /sources/{id}/ingest-jobs`, or the browser. Nothing is created twice. See [ingest.md](ingest.md#what-a-run-that-fails-partway-leaves). |
| An ingest that failed (its row reads `failed`) | The run's counters and report where it stopped. | Fix the cause, then resume it on its own row: `POST /ingest-jobs/{id}/resume`, or **Resume** in the browser. |
| An export job | The previous zip and directory, untouched; `.tmp-` entries beside them. | Nothing after a restart, which re-queues it. Otherwise launch it again. The start-up sweep cleans the temporaries. |
| An export into your own directory (CLI `--out`, MCP `dest`) | A partly written directory. | Delete it, or choose a fresh one, and export again. |
| An upload | `uploads/.staging-<hex>` and `uploads/.parts-<hex>`. Nothing is registered over them. | Upload again. The next server start removes the leftovers once they are 24 hours old. |
| A server-side video ingest | An open video-import session holding staged frames, possibly `uploads/.video-<hex>` (REST), and a `visionset-video-` directory in the system temporary directory. No asset. | Ingest the clip again. The session is swept as abandoned after a day; the next video-ingest upload or server start removes a clip no queued job names; the temporary directory is the operating system's to clear. |
| Publishing a release, promoting a batch | Nothing: each is one transaction, rolled back. A publish may leave its manifest blob with no release naming it, which is harmless. | Repeat it. |
| A migration on open | Nothing: the migration transaction rolled back and the workspace keeps its old generation. The pre-migration backup may be there. | Open again. Another backup is taken first. |
| A pre-migration backup | A hidden staging directory under `backups/`; the workspace unmigrated. | Open again, and remove the staging directory. |
| `workspace backup`, `workspace restore` or `workspace recover` | A hidden `.<name>.tmp-<32 hex>` directory beside the destination; nothing at the destination. | Remove it and run the command again. |
| A video import | A session at `open`, holding what had arrived. | See [ingest.md](ingest.md#a-video-import-that-stops-halfway-leaves-a-session-not-a-partial-batch). |

## Leftovers nothing removes

When a server starts it removes the blob, export and upload temporaries a killed process left,
once nothing has touched them for 24 hours, and it renames a lone retired export directory back
([persistence.md](persistence.md#temporary-files-a-killed-process-leaves-behind)). Nothing removes
the entries below. Each is removed by its writer when that writer fails normally, so only a killed
process leaves one, and none of them is ever read as data. Delete them by hand once you are sure
the writer is not running.

| Entry | Where | Safe to delete when |
| --- | --- | --- |
| `.<name>.tmp-<32 hex>/` | beside a `workspace backup`, `workspace restore` or `workspace recover` destination | no backup, restore or recovery to that destination is running |
| `.pre-migration-v<old>-to-v<new>-<time>-<suffix>.tmp-<32 hex>/` | `<workspace>/backups/` | nothing is opening the workspace |
| `visionset-upgrade-check-*/` | the system's temporary directory (`$TMPDIR`, usually `/tmp`) | nothing is opening a workspace |
| `visionset-check-*/` | the system's temporary directory | no `workspace check` is running |

A hidden backup directory may even hold a manifest, if the kill came after it was written and
before the rename: it is still not a finished backup. Delete it and back up again rather than
renaming it into place.

Never delete `visionset.db-wal` or `visionset.db-shm`: they are part of an open workspace, and the
next open or close checkpoints them.

## Limits, stated

- **One server per workspace is documented, not enforced.** No lock file, lease or heartbeat
  stops a second `visionset server` on the same workspace, and its start-up sweep fails the first
  server's running jobs. Run one; if you started a second, stop it and launch the first one's jobs
  again. See [workspaces.md](workspaces.md#one-server-per-workspace).
- **No automatic retention.** Nothing deletes pre-migration backups, published exports, staged
  uploads or blobs.
- **No downgrade migration.** Going back is restoring a backup taken before the upgrade.
- **No repair in place.** A damaged workspace is replaced from a backup; one whose schema drifted
  is [recovered into a new directory](#a-workspace-whose-schema-drifted).
