# usage: from visionset.cli.proposals import inference_plan, inference_propose, inference_accept
"""``visionset inference plan|propose|accept`` — what a model would label, before it does.

``plan`` reads the plan a batch pre-label run would ask under. ``propose`` asks a
model about one asset and prints what it would write, writing nothing; its
``--json`` document is what ``accept`` reads back, whole or narrowed with
``--only``. Registered on ``inference_app`` from ``main`` because they need the
pre-label options ``batches`` defines, and ``batches`` imports ``inference``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

import typer
from pydantic import ValidationError

from visionset import wire
from visionset.cli._errors import validation_summary
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.batches import (
    BatchArgument,
    GeometryOption,
    PromptOption,
    TaskOption,
    announce_plan,
)
from visionset.cli.inference import ConnectionArgument
from visionset.inference import (
    DEFAULT_MINIMUM_CONFIDENCE,
    geometry_selection,
    named_prompt,
    named_task,
    planned,
    propose,
)
from visionset.kernel.domain import AcceptIntent, Proposal, ProposalOrigin
from visionset.kernel.services import InferenceConnectionService, ProposalService

_COLUMNS = ("ID", "CLASS", "LABEL", "CONFIDENCE", "SHAPE")


def inference_plan(
    batch: BatchArgument,
    connection: ConnectionArgument,
    geometry: GeometryOption = None,
    task: TaskOption = None,
    prompt: PromptOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Say what a pre-label run of a connection over a batch would ask, and in which shapes.

    Runs no model. `batch pre-label` with the same options runs exactly this plan.
    """
    with opened_workspace(workspace) as service:
        connection_id = InferenceConnectionService(service).resolve(connection).id
        plan = planned(
            service,
            batch_id=batch,
            connection_id=connection_id,
            geometries=geometry_selection(geometry),
            task=named_task(task),
            prompt=named_prompt(prompt),
        )
    if json_out:
        document(wire.pre_label_plan(plan))
        return
    announce_plan(plan)
    typer.echo(f"{plan.prompt.value} {','.join(task.value for task in plan.tasks)}")


def inference_propose(
    job: Annotated[UUID, typer.Argument(help="The job, by id.")],
    asset: Annotated[UUID, typer.Argument(help="The asset, by id. Must be in the job.")],
    connection: ConnectionArgument,
    geometry: GeometryOption = None,
    task: TaskOption = None,
    prompt: PromptOption = None,
    minimum_confidence: Annotated[
        float,
        typer.Option(
            "--minimum-confidence",
            min=0.0,
            max=1.0,
            help="The floor a proposal must clear, in [0, 1].",
        ),
    ] = DEFAULT_MINIMUM_CONFIDENCE,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Ask a model what it would label on one asset, and print it. Writes nothing.

    Geometry is in the asset's native pixels. Save `--json` output to a file and
    pass it to `inference accept` to store some or all of it.
    """
    with opened_workspace(workspace) as service:
        connection_id = InferenceConnectionService(service).resolve(connection).id
        proposed = propose(
            service,
            job_id=job,
            asset_id=asset,
            connection_id=connection_id,
            task=named_task(task),
            prompt=named_prompt(prompt),
            geometries=geometry_selection(geometry),
            minimum_confidence=minimum_confidence,
        )
    if json_out:
        document(wire.proposal_set(proposed))
        return
    announce_plan(proposed.plan)
    table(
        _COLUMNS,
        [
            (
                str(one.id),
                one.label_class,
                one.label or "-",
                f"{one.confidence:.2f}",
                one.geometry.type,
            )
            for one in proposed.proposals
        ],
    )
    note(
        f"Proposed {len(proposed.proposals)}; discarded {proposed.regions_discarded} "
        f"unmappable and {proposed.regions_out_of_bounds} off-frame region(s). Nothing written."
    )


def inference_accept(
    source: Annotated[
        str,
        typer.Argument(help="A `inference propose --json` document, or - for stdin."),
    ],
    only: Annotated[
        list[UUID] | None,
        typer.Option("--only", help="Accept only this proposal, by id; repeat for several."),
    ] = None,
    reviewed: Annotated[
        bool,
        typer.Option(
            "--reviewed",
            help="A person looked and accepts them: the asset lands annotated. Without it "
            "they enter an untouched asset as pre_labeled, as a pre-label run writes.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Store proposals from `inference propose`, all or none. Never replaces a stored label.

    An edited proposal is refused, and so is one made against pixels, a schema pin
    or a model revision that has since changed. Accepting twice stores once.
    """
    origin, proposals = _read(source)
    if only is not None:
        wanted = set(only)
        proposals = [one for one in proposals if one.id in wanted]
        missing = wanted - {one.id for one in proposals}
        if missing:
            raise typer.BadParameter(
                f"not in the document: {', '.join(sorted(str(one) for one in missing))}"
            )
    if not proposals:
        raise typer.BadParameter("no proposal to accept")
    intent = AcceptIntent.REVIEWED if reviewed else AcceptIntent.UNREVIEWED
    with opened_workspace(workspace) as service:
        accepted = ProposalService(service).accept(origin.job_id, origin, proposals, intent=intent)
    if json_out:
        document(wire.proposal_acceptance(accepted))
        return
    note(
        f"Stored {len(accepted.written)} annotation(s); {accepted.already_accepted} already stored."
    )
    typer.echo(str(len(accepted.written)))


def _read(source: str) -> tuple[ProposalOrigin, list[Proposal]]:
    try:
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
        loaded: Any = json.loads(text)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(f"{source} is not readable JSON: {exc}") from exc
    if not isinstance(loaded, dict) or not isinstance(loaded.get("proposals"), list):
        raise typer.BadParameter(f"{source} is not an `inference propose --json` document")
    try:
        origin = ProposalOrigin.model_validate(loaded.get("origin"))
        proposals = [Proposal.model_validate(one) for one in loaded["proposals"]]
    except ValidationError as exc:
        raise typer.BadParameter(validation_summary(exc)) from exc
    return origin, proposals
