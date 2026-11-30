# usage: from visionset.cli.datasets import dataset_app
"""``visionset dataset`` - reading a project's dataset.

One command, ``quality``. It exits 0 whenever the report was produced, whatever it
found: the findings are the answer, and the report's counts are what a script
branches on. A non-zero exit means the command itself failed.
"""

from __future__ import annotations

import typer

from visionset.cli._output import JsonOption
from visionset.cli._quality import print_quality
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.kernel.services import ProjectService, QualityService

dataset_app = typer.Typer(help="Read a project's dataset.", no_args_is_help=True)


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
