# usage: from visionset.cli.workspaces import workspace_app
"""``visionset workspace`` — back up, verify, restore, check and recover a whole workspace.

None of these opens the workspace, because opening migrates: a backup is most
useful of a workspace this build would migrate, and a verify must not change
what it checks. ``--workspace`` is resolved by the same rule every command uses,
and the directory it names is handed to ``BackupService`` as a path.

The path is the data: ``backup``, ``restore`` and ``recover`` print the directory they wrote,
alone on stdout, so ``B=$(visionset workspace backup /mnt/backups/today)`` is it.
``verify`` and ``check`` answer with their exit code, the way ``release verify`` does.
"""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Annotated

import typer

from visionset import wire
from visionset.cli._errors import EXIT_ANSWER_IS_NO, domain_errors
from visionset.cli._output import JsonOption, document, note
from visionset.cli._workspace import WorkspaceOption
from visionset.kernel.domain import WorkspaceCheck, WorkspaceOutcome
from visionset.kernel.services import WorkspaceService, resolve_workspace_root

workspace_app = typer.Typer(
    help="Back up, verify, restore, check and recover a workspace.", no_args_is_help=True
)


def _size(count: int) -> str:
    if count < 1024:
        return f"{count} B"
    scaled = float(count)
    for unit in ("KB", "MB", "GB"):
        scaled /= 1024
        if scaled < 1024 or unit == "GB":
            break
    return f"{scaled:.1f} {unit}"


def _note_missing(missing: tuple[str, ...], previews: tuple[str, ...]) -> None:
    for path in missing:
        note(f"  missing: {path}")
    if previews:
        note(
            f"{len(previews)} preview(s) are missing or damaged. `visionset backfill-thumbnails` "
            f"renders them again from the images that are still there."
        )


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
    earlier backups are left out. Nothing is migrated. An image the workspace
    lacks does not stop the backup; it is listed as missing.
    """
    with domain_errors():
        summary = WorkspaceService.backups().backup(resolve_workspace_root(workspace), destination)
    note(
        f"Backed up {summary.files} file(s), {_size(summary.bytes)}, "
        f"at format_version {summary.format_version}."
    )
    if summary.missing:
        note(
            f"WARNING: the workspace lacks {len(summary.missing)} file(s) its database names, "
            f"so this backup lacks them too. Restoring it needs --partial."
        )
    _note_missing(summary.missing, summary.missing_previews)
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
    partial: Annotated[
        bool,
        typer.Option(
            "--partial",
            help="Leave out files that are missing or damaged in the backup, and list them.",
        ),
    ] = False,
    json_out: JsonOption = False,
) -> None:
    """Restore BACKUP into the fresh directory DESTINATION.

    The backup is verified first and nothing is written if it does not match its
    manifest, except that a missing or damaged preview is listed and left out.
    --partial does the same for any missing or damaged image or export. Never
    overwrites a workspace: restore beside it, then swap.
    """
    with domain_errors():
        summary = WorkspaceService.backups().restore(backup, destination, partial=partial)
    note(f"Restored {summary.files} file(s), {_size(summary.bytes)}.")
    if summary.missing:
        note(f"WARNING: {len(summary.missing)} file(s) were missing from the backup.")
    if summary.mismatched:
        note(
            f"WARNING: {len(summary.mismatched)} file(s) were damaged in the backup and were "
            f"left out. The backup still holds them."
        )
    for path in summary.mismatched:
        note(f"  changed: {path}")
    _note_missing(summary.missing, summary.missing_previews)
    if summary.migrates_on_open:
        note(
            f"It is at format_version {summary.format_version}; opening it migrates it, "
            f"after backing it up into its backups/ directory."
        )
    if json_out:
        document(wire.restore_summary(summary))
    else:
        typer.echo(summary.path)


def _describe(report: WorkspaceCheck) -> None:
    held = (
        "no format_version that can be read"
        if report.format_version is None
        else f"format_version {report.format_version}"
    )
    note(f"{report.path} holds {held}; this VisionSet writes {report.latest_format_version}.")
    if report.outcome is WorkspaceOutcome.CURRENT:
        note("It is current and opens as it is.")
    elif report.outcome is WorkspaceOutcome.UPGRADABLE:
        note("It is upgradable: opening it backs it up into backups/, then upgrades it.")
    elif report.outcome is WorkspaceOutcome.RECOVERABLE:
        note("It is recoverable: this VisionSet refuses to open it, but can recover it.")
    else:
        note("It is refused: this VisionSet neither opens nor recovers it.")
    for label, lines in (
        ("difference", report.differences),
        ("recover would", report.repairs),
        ("blocks recovery", report.blockers),
    ):
        for line in lines:
            note(f"  {label}: {line}")
    if report.refusal is not None:
        note(f"  open refuses: {report.refusal}")
    if report.outcome is WorkspaceOutcome.RECOVERABLE:
        note(f"Run: visionset workspace recover {shlex.quote(report.path)} NEW_DIRECTORY")


@workspace_app.command("check")
def workspace_check(
    path: Annotated[
        Path | None,
        typer.Argument(help="A workspace. Defaults to the workspace --workspace resolves."),
    ] = None,
    workspace: WorkspaceOption = None,
    json_out: JsonOption = False,
) -> None:
    """Report whether this VisionSet can open a workspace, without opening it.

    Exits 0 when it opens, upgrading it if needed, and **1 when it does not**. Lists every
    schema difference found and what `workspace recover` would do. Rehearses on a temporary
    copy of the database and never writes the workspace. Blobs are `verify`'s to check.
    """
    with domain_errors():
        target = path if path is not None else resolve_workspace_root(workspace)
        report = WorkspaceService.backups().check(target)
    if json_out:
        document(wire.workspace_check(report))
    else:
        _describe(report)
    if not report.opens:
        raise typer.Exit(code=EXIT_ANSWER_IS_NO)


@workspace_app.command("recover")
def workspace_recover(
    source: Annotated[Path, typer.Argument(help="The workspace to recover. Never modified.")],
    destination: Annotated[
        Path,
        typer.Argument(help="Where to put the recovered workspace. Must not exist, or be empty."),
    ],
    json_out: JsonOption = False,
) -> None:
    """Recover SOURCE, whose schema drifted, into the fresh directory DESTINATION.

    Only drops undeclared columns that hold nothing and rebuilds indexes, then upgrades the
    copy. Any other difference refuses it and nothing is written. Run `workspace check`
    first to see what it would do.
    """
    with domain_errors():
        summary = WorkspaceService.backups().recover(source, destination)
    note(
        f"Recovered {summary.files} file(s), {_size(summary.bytes)}, from format_version "
        f"{summary.source_format_version} to {summary.format_version}."
    )
    for repair in summary.repairs:
        note(f"  repaired: {repair}")
    if json_out:
        document(wire.recovery_summary(summary))
    else:
        typer.echo(summary.path)
