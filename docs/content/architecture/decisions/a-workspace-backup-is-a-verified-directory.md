# A workspace backup is a verified directory

Status: **accepted** (#1319). A workspace backup is a plain directory whose manifest names every
file with its size and SHA-256, and `WorkspaceService.open` takes one before it migrates an older
workspace. Behaviour is documented in
[workspaces](../../workspaces.md#backup-verify-and-restore) and
[persistence](../../persistence.md#the-backup-before-a-migration), and the procedures in
[Recovering a workspace](../../recovery.md).

This supersedes the earlier note in [workspaces](../../workspaces.md#open---the-decision-table)
that backup-before-migrate belonged with the CLI. Every surface opens a workspace through the same
call, so a backup taken only by one surface would leave the browser, REST and MCP upgrading
without one.

## The rule

- **A backup is a directory, not an archive.** It holds `visionset.db`, `blobs/`, `exports/` and
  `backup-manifest.json`, at the same relative paths the workspace uses. Nothing in it needs
  VisionSet to read: `sha256sum` checks it, `cp` restores it.
- **The database is a snapshot, never a file copy.** It is taken with SQLite's online backup API
  on a read-only connection, so it is consistent and includes the write-ahead log of a workspace
  that is open in another process, and it is written without `-wal` or `-shm`.
- **The manifest is the commit point.** It names `manifest_version`, the VisionSet version, the
  workspace's `format_version`, `created_at` and every file; it is written last, and the
  directory is renamed into place after it. A directory without a manifest was never a finished
  backup.
- **A backup is never opened as a workspace.** `open` and `init` refuse a directory holding a
  manifest, and the upward search for a workspace stops at one, because opening would change its
  database and break the manifest.
- **Nothing is skipped silently.** A symbolic link under `blobs/` or `exports/` refuses the backup,
  and so does a blob that does not match its name, except in the backup `open` takes before a
  migration: that one links blobs without reading them, so `verify` is what finds a damaged one
  (#2341). A blob the workspace has already lost cannot be
  copied, so the backup is written without it and says so (#2340).
- **Only workspace content is in it.** `uploads/`, `models/`, `.ui-session`, `backups/`, `derived/`
  and the temporaries a killed writer leaves are not. `models/` is the obsolete pre-release weights cache;
  current weights are never in a workspace at all
  ([weights belong to the user, not the workspace](weights-belong-to-the-user-not-the-workspace.md)),
  so a backup holds the connections' pinned references and no weights.
- **A backup and a restore write only into a fresh directory.** Neither merges into, nor
  overwrites, anything; a backup is never written inside the workspace it copies.
- **A restore is verified before it writes.** Any mismatch refuses it, and a backup from a later
  VisionSet is refused. Only a missing or damaged file can be left out: a preview always, because it is
  rendered from its image, and any other blob or export when the caller asks for a partial restore.
  Damaged bytes are never written under a blob's name, and the result lists what was left out
  (#2340, #2341). An older one is restored as it is and migrates on its next open.
- **`open` backs up before it migrates, and does not migrate without the backup.** The backup goes
  into `backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/` with blobs and published
  exports hard-linked, and is never
  deleted automatically. The migration is rehearsed on a copy outside the workspace first, so a
  workspace this build cannot upgrade is refused before a backup is written, and a retried
  refusal never fills `backups/`.

## What this forbids

- a backup format that only VisionSet can read, such as a database dump or a custom archive;
- copying `visionset.db` as a file while the workspace may be open;
- restoring over an existing workspace, or "repairing" one in place from a backup;
- a migration that runs after its pre-migration backup failed;
- pruning `backups/` on a schedule, or treating it as workspace content in a later backup;
- a REST route that takes a backup or restore path, which would hand every token holder an
  arbitrary-directory read or write.

## Why

There is no downgrade path, so an in-place migration is one-way: the only way back is a copy of the
file from before it. A copy that can be checked without the tool that wrote it is one a user can
trust when that tool is the thing that broke. Hard links keep the pre-migration backup cheap,
because blobs and published exports are never rewritten in place and are most of a workspace; they also mean that backup lives and dies
with the disk, which is what `visionset workspace backup` to another disk is for.
