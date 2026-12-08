# usage: from visionset.cli.datasets import dataset_app
"""``visionset dataset`` - reading and curating a project's dataset.

``quality`` exits 0 whenever the report was produced, whatever it found: the
findings are the answer, and the report's counts are what a script branches on.
A non-zero exit means the command itself failed.

The dataset is 1:1 with its project, so every command takes ``--project`` where
REST takes a dataset id. ``remove-asset`` is curation, not deletion, and has no
prompt for the reason ``DatasetService.remove_asset`` gives; ``changes`` reads
the log it appends to.
"""

from __future__ import annotations

from typing import Annotated, Final
from uuid import UUID

import typer

from visionset import wire
from visionset.cli._output import JsonOption, document, moment, note, table
from visionset.cli._quality import print_quality
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.kernel.domain import DatasetActor, DatasetChange
from visionset.kernel.services import DatasetService, ProjectService, QualityService

dataset_app = typer.Typer(help="Read and curate a project's dataset.", no_args_is_help=True)

CHANGES_PAGE: Final = 100
CHANGES_PAGE_MAX: Final = 1000

_CHANGE_COLUMNS: Final = ("OCCURRED", "OPERATION", "ACTOR", "SUBJECTS", "FIRST SUBJECT")


@dataset_app.command("quality")
def dataset_quality(
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Report what publishing this dataset, as it stands, would freeze and refuse.

    Issues are blocking, warning or info; each says whether a hard guard enforces
    it or only this report does. Reads metadata only and changes nothing. It
    cannot judge whether a label is right, find near-duplicates, or say whether
    content is safe to use.

    Exits 0 whenever the report was produced; the counts are the answer.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        report = QualityService(service).assess_dataset(dataset.id)
    print_quality(report, json_out=json_out)


@dataset_app.command("remove-asset")
def dataset_remove_asset(
    asset_id: Annotated[UUID, typer.Argument(help="The asset to take out of the dataset.")],
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Take one asset out of a project's dataset. Membership only.

    The asset, its annotations, its stored bytes and every release that already
    holds it stay as they were. An asset that was not a member changes nothing
    and is not an error. Re-promoting the batch it came from puts it back.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        removed = DatasetService(service).remove_asset(dataset.id, asset_id, actor=DatasetActor.CLI)
    if json_out:
        document(wire.dataset_asset_removal(dataset.id, asset_id, removed=removed))
        return
    if removed:
        note(f"Removed asset {asset_id} from {resolved.name!r}'s dataset.")
    else:
        note(f"Asset {asset_id} was not in {resolved.name!r}'s dataset; nothing changed.")


@dataset_app.command("changes")
def dataset_changes(
    project: ProjectOption,
    limit: Annotated[
        int,
        typer.Option(
            "--limit", min=1, max=CHANGES_PAGE_MAX, help="How many entries to show at most."
        ),
    ] = CHANGES_PAGE,
    offset: Annotated[int, typer.Option("--offset", min=0, help="How many to skip.")] = 0,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Read a project's dataset change log, oldest entry first.

    Append-only: every promote that added something and every removal that took
    something out, with the surface that did it. A page at a time; `total`
    counts the whole log.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        found = DatasetService(service).changes(dataset.id)
    shown = found[offset : offset + limit]
    if json_out:
        document({"items": [wire.dataset_change(one) for one in shown], "total": len(found)})
        return
    table(_CHANGE_COLUMNS, [_change_row(one) for one in shown])
    if not found:
        note(f"No changes to {resolved.name!r}'s dataset yet.")
    elif offset + len(shown) < len(found):
        note(
            f"Showing {len(shown)} of {len(found)}; "
            f"--offset {offset + len(shown)} for the next page."
        )


def _change_row(value: DatasetChange) -> tuple[str, str, str, str, str]:
    return (
        moment(value.occurred_at),
        value.operation,
        value.actor or "-",
        str(len(value.subject_ids)),
        str(value.subject_ids[0]) if value.subject_ids else "-",
    )
