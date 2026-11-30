# usage: from visionset.cli.workspaces import workspace_app
"""``visionset workspace`` — back up, verify and restore a whole workspace.

None of these opens the workspace, because opening migrates: a backup is most
useful of a workspace this build would migrate, and a verify must not change
what it checks. ``--workspace`` is resolved by the same rule every command uses,
and the directory it names is handed to ``BackupService`` as a path.

The path is the data: ``backup`` and ``restore`` print the directory they wrote,
alone on stdout, so ``B=$(visionset workspace backup /mnt/backups/today)`` is it.
``verify`` answers with its exit code, the way ``release verify`` does.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from visionset import wire
from visionset.cli._errors import EXIT_ANSWER_IS_NO, domain_errors
from visionset.cli._output import JsonOption, document, note
from visionset.cli._workspace import WorkspaceOption
from visionset.kernel.services import WorkspaceService, resolve_workspace_root

workspace_app = typer.Typer(help="Back up, verify and restore a workspace.", no_args_is_help=True)


def _size(count: int) -> str:
    if count < 1024:
        return f"{count} B"
    scaled = float(count)
    for unit in ("KB", "MB", "GB"):
        scaled /= 1024
        if scaled < 1024 or unit == "GB":
            break
    return f"{scaled:.1f} {unit}"


@workspace_app.command("backup")
def workspace_backup(
    destination: Annotated[
        Path,
        typer.Argument(help="Where to write the backup. Must not exist, or be empty."),
    ],
    workspace: WorkspaceOption = None,
    json_out: JsonOption = False,
) -> None:
    """Write a verifiable copy of the workspace to DESTINATION.

    Safe while a server is running on the workspace: the database is copied as
    one consistent snapshot. Uploads in progress, downloaded model weights and
    earlier backups are left out. Nothing is migrated.
    """
    with domain_errors():
        summary = WorkspaceService.backups().backup(resolve_workspace_root(workspace), destination)
    note(
        f"Backed up {summary.files} file(s), {_size(summary.bytes)}, "
        f"at format_version {summary.format_version}."
    )
    if json_out:
        document(wire.backup_summary(summary))
    else:
        typer.echo(summary.path)


@workspace_app.command("verify")
def workspace_verify(
    path: Annotated[
        Path | None,
        typer.Argument(
            help="A backup, or a workspace. Defaults to the workspace --workspace resolves."
        ),
    ] = None,
    workspace: WorkspaceOption = None,
    json_out: JsonOption = False,
) -> None:
    """Re-hash a backup against its manifest, or a workspace's blobs and database.

    Exits 0 when everything matches and **1 when anything does not**. Reads
    only: a workspace from an older VisionSet is checked as it is, not migrated.
    """
    target = path if path is not None else resolve_workspace_root(workspace)
    with domain_errors():
        report = WorkspaceService.backups().verify(target)
    if json_out:
        document(wire.workspace_verification(report))
    elif report.ok:
        note(f"The {report.subject.value} verifies: {report.files_checked} file(s) intact.")
    else:
        for label, paths in (
            ("missing", report.missing),
            ("changed", report.mismatched),
            ("unexpected", report.unexpected),
        ):
            for value in paths:
                note(f"  {label}: {value}")
        if report.database != "ok":
            note(f"  database: {report.database}")
    if not report.ok:
        raise typer.Exit(code=EXIT_ANSWER_IS_NO)


@workspace_app.command("restore")
def workspace_restore(
    backup: Annotated[Path, typer.Argument(help="The backup directory to restore.")],
    destination: Annotated[
        Path,
        typer.Argument(help="Where to put the restored workspace. Must not exist, or be empty."),
    ],
    json_out: JsonOption = False,
) -> None:
    """Restore BACKUP into the fresh directory DESTINATION.

    The backup is verified first and nothing is written if it does not match its
    manifest. Never overwrites a workspace: restore beside it, then swap.
    """
    with domain_errors():
        summary = WorkspaceService.backups().restore(backup, destination)
    note(f"Restored {summary.files} file(s), {_size(summary.bytes)}.")
    if summary.migrates_on_open:
        note(
            f"It is at format_version {summary.format_version}; opening it migrates it, "
            f"after backing it up into its backups/ directory."
        )
    if json_out:
        document(wire.restore_summary(summary))
    else:
        typer.echo(summary.path)
