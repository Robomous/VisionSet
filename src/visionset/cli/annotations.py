# usage: from visionset.cli.annotations import annotation_app
"""``visionset annotation`` — the semantic annotation writes, for a script or an agent.

``list``, ``add``, ``update`` and ``delete`` call the same ``AnnotationService`` the
MCP tools and the REST routes call, so the schema pin, the reviewed-label rule and
every refusal are the service's and not restated here. Geometry is in the asset's
own pixels (metres, or the source's frame, for the 3D shapes), never normalized.

``add`` and ``update`` read a UTF-8 JSON array from a file, or from stdin when the path
is ``-`` (a terminal is refused): the items are ``AnnotationInput`` / ``AnnotationEdit``,
the models the MCP tools take. ``NaN`` and ``Infinity`` are refused. Each write is one
transaction, all or none, and a bad item is named by its position in the array, as
``1.geometry.bbox.width: Input should be greater than 0``.

**``add`` is for a person's or an agent's own deliberate labels.** Unattended model
output goes through ``pre-label``, or ``inference propose`` then ``inference accept``, which
record their own provenance and review state.

Three gates refuse a write, all in the service: the batch must be ``in_annotation``,
the asset's progress must allow a write (``ASSET_NOT_WRITABLE``), and the job must not
be completed (``JOB_FINISHED``).

**Unlike MCP, a write does not start a pending job.** The write gate accepts a
``pending`` job, and the CLI's job lifecycle stays explicit (``job start``).

**``delete`` asks for no confirmation**, as the kernel, REST and MCP do not: taking a
label off is the annotator's edit loop, and the guard is that a batch which is no
longer ``in_annotation`` refuses every write.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Annotated, Any, Final
from uuid import UUID

import typer
from pydantic import Field, TypeAdapter, ValidationError

from visionset import wire
from visionset.cli._errors import validation_summary
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.inference import offers_of
from visionset.kernel.domain import Annotation
from visionset.kernel.services import AnnotationService
from visionset.wire.inputs import AnnotationEdit, AnnotationInput

annotation_app = typer.Typer(help="List, add, update and delete annotations.", no_args_is_help=True)

JobArgument = Annotated[UUID, typer.Argument(help="The annotation job, by id.")]
PayloadArgument = Annotated[
    str, typer.Argument(help="A JSON file holding an array of annotations, or - for stdin.")
]
_COLUMNS: Final = ("ID", "ASSET", "CLASS", "GEOMETRY", "SCHEMA", "PROVENANCE")
_STDIN: Final = "-"

_INPUTS: Final = TypeAdapter(list[AnnotationInput])
_EDITS: Final = TypeAdapter(Annotated[list[AnnotationEdit], Field(min_length=1)])


def _stdin_is_terminal() -> bool:
    return sys.stdin.isatty()


def _finite(literal: str) -> float:
    value = float(literal)
    if not math.isfinite(value):
        raise ValueError(f"{literal} is not a finite number")
    return value


def _refuse_constant(name: str) -> float:
    raise ValueError(f"{name} is not valid JSON; coordinates must be finite")


def _read(source: str) -> Any:
    if source == _STDIN and _stdin_is_terminal():
        raise typer.BadParameter("- reads a JSON payload from stdin, but stdin is a terminal.")
    try:
        raw = sys.stdin.buffer.read() if source == _STDIN else Path(source).read_bytes()
        return json.loads(raw.decode("utf-8"), parse_float=_finite, parse_constant=_refuse_constant)
    except (OSError, ValueError) as exc:
        where = "stdin" if source == _STDIN else source
        raise typer.BadParameter(f"{where} is not readable JSON: {exc}") from exc


def _domain(adapter: TypeAdapter[Any], source: str) -> list[Annotation]:
    try:
        return [item.to_domain() for item in adapter.validate_python(_read(source))]
    except ValidationError as exc:
        raise typer.BadParameter(validation_summary(exc)) from exc


def _row(value: Annotation) -> tuple[str, ...]:
    return (
        str(value.id),
        str(value.asset_id),
        value.label_class,
        value.geometry.type,
        str(value.schema_version),
        value.provenance,
    )


def _print(found: list[Annotation], *, json_out: bool) -> None:
    if json_out:
        document(wire.page([wire.annotation(a) for a in found]))
        return
    table(_COLUMNS, [_row(a) for a in found])


@annotation_app.command("list")
def annotation_list(
    job: JobArgument,
    asset: Annotated[UUID, typer.Argument(help="The asset within that job, by id.")],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List the annotations already written on one asset of a job.

    Read this before editing: `update` and `delete` address annotations by id.
    """
    with opened_workspace(workspace) as service:
        found = AnnotationService(service).for_asset(job, asset)
    _print(found, json_out=json_out)


@annotation_app.command("add")
def annotation_add(
    job: JobArgument,
    payload: PayloadArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Write new annotations into a job, all or none.

    Each is judged against the schema version the job's batch pinned; the pinned
    version is stamped on what comes back. A model's label may name the connection
    that suggested it in suggested_by ({"connection_id", "prompt", "task"}, and a
    pipeline's "components" as its proposal origin named them); its model
    revision, task, prompt kind and driver are then recorded from that connection.
    One run in the client's browser says so in suggested_in_browser instead
    ({"prompt", "task"}), an unverified claim recorded from model_ref.
    Prints the written annotations.
    """
    try:
        inputs = _INPUTS.validate_python(_read(payload))
        domain = [item.to_domain() for item in inputs]
    except ValidationError as exc:
        raise typer.BadParameter(validation_summary(exc)) from exc
    with opened_workspace(workspace) as service:
        written = AnnotationService(service).add(
            job, domain, suggested_by=[item.source() for item in inputs], offers_of=offers_of
        )
    _print(written, json_out=json_out)


@annotation_app.command("update")
def annotation_update(
    job: JobArgument,
    payload: PayloadArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Replace existing annotations wholesale, each addressed by id, all or none.

    A whole-value replace: send every field you want to keep. Provenance must
    equal the stored one; model_ref and confidence are kept from it, so leave them
    out or send the stored values.
    """
    domain = _domain(_EDITS, payload)
    with opened_workspace(workspace) as service:
        written = AnnotationService(service).update(job, domain)
    _print(written, json_out=json_out)


@annotation_app.command("delete")
def annotation_delete(
    job: JobArgument,
    annotation_ids: Annotated[
        list[UUID], typer.Argument(help="The annotations to remove, by id. All or none.")
    ],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Remove annotations from a job, all or none. Asks for no confirmation."""
    with opened_workspace(workspace) as service:
        removed = AnnotationService(service).delete(job, annotation_ids)
    if json_out:
        document(wire.annotations_deleted(removed))
        return
    note(f"Deleted {removed} annotation(s).")
