# usage: from visionset.cli.proposals import inference_plan, inference_propose, pipeline_app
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
from visionset.cli._errors import domain_errors, validation_summary
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.batches import (
    BatchArgument,
    ClassMinimumConfidenceOption,
    GeometryOption,
    LabelPolicyOption,
    MinimumConfidenceOption,
    PromptOption,
    TaskOption,
    announce_plan,
    class_floors_of,
)
from visionset.cli.inference import ConnectionArgument
from visionset.inference import (
    geometry_selection,
    named_prompt,
    named_task,
    planned,
    propose,
    propose_pipeline,
    propose_pose_pipeline,
    propose_with_pipeline,
    require_one_composition,
    require_one_second_stage,
    require_phrases_alone,
    validate_pipeline,
)
from visionset.kernel.domain import (
    AcceptIntent,
    ComponentRole,
    GeometryType,
    LabelPolicy,
    PipelineSpec,
    Proposal,
    ProposalOrigin,
)
from visionset.kernel.services import (
    InferenceConnectionService,
    ProposalAcceptance,
    ProposalService,
)

_COLUMNS = ("ID", "CLASS", "LABEL", "CONFIDENCE", "SHAPE")

pipeline_app = typer.Typer(
    help="Check a pipeline specification before proposing through it.", no_args_is_help=True
)

PipelineFileArgument = Annotated[
    str,
    typer.Argument(help="A pipeline specification, a JSON file, or - for stdin."),
]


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

    Runs no model and writes nothing; the connection must be set up. A draft, approved or
    in-annotation batch can be planned. A draft's plan is provisional: it uses the active
    schema version, and approval may pin another. `batch pre-label` with the same options,
    once the batch is in annotation, asks under the schema pinned by then.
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
    label_class: Annotated[
        list[str] | None,
        typer.Option(
            "--class",
            help="Ask only for this class; repeat for several. Omit to ask every class the "
            "run can write.",
        ),
    ] = None,
    class_geometry: Annotated[
        list[str] | None,
        typer.Option(
            "--class-geometry",
            help="Narrow one class to some of its shapes, as CLASS=SHAPE[,SHAPE]; repeat "
            "for several classes. Classes not named keep every shape the run writes.",
        ),
    ] = None,
    minimum_confidence: MinimumConfidenceOption = None,
    class_minimum_confidence: ClassMinimumConfidenceOption = None,
    label_policy: LabelPolicyOption = LabelPolicy.MULTI_LABEL,
    phrase: Annotated[
        list[str] | None,
        typer.Option(
            "--phrase",
            help="Ask a class under words of your own, as PHRASE=CLASS; repeat for several. "
            "Classes with no phrase are asked under their own name. One text_detect model "
            "only, not with --segmenter, --pose or --pipeline.",
        ),
    ] = None,
    segmenter: Annotated[
        str | None,
        typer.Option(
            "--segmenter",
            help="A second connection, by name or id, that outlines each box CONNECTION "
            "finds: CONNECTION is then a text-prompted detector and this a segmenter "
            "taking box prompts. Omit to ask CONNECTION alone.",
        ),
    ] = None,
    pose: Annotated[
        str | None,
        typer.Option(
            "--pose",
            help="A second connection, by name or id, that estimates the joints of each "
            "person CONNECTION finds: CONNECTION is then a detector asked for the schema's "
            "keypoints classes and this a pose model taking box prompts. Not with --segmenter.",
        ),
    ] = None,
    pipeline: Annotated[
        str | None,
        typer.Option(
            "--pipeline",
            help="A pipeline specification, a JSON file or - for stdin, whose stages say "
            "what runs; CONNECTION must be its first stage's. Not with --segmenter or --pose.",
        ),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Ask a model what it would label on one asset, and print it. Writes nothing.

    Geometry is in the asset's native pixels. Save `--json` output to a file and
    pass it to `inference accept` to store some or all of it.
    """
    loaded = None if pipeline is None else _pipeline_document(pipeline)
    class_floors = class_floors_of(class_minimum_confidence)
    with opened_workspace(workspace) as service:
        connections = InferenceConnectionService(service)
        connection_id = connections.resolve(connection).id
        require_one_composition(loaded, segmenter, pose)
        require_one_second_stage(segmenter, pose)
        phrases = _phrases(phrase)
        require_phrases_alone(
            phrases, composed=loaded is not None or segmenter is not None or pose is not None
        )
        if loaded is not None:
            spec = PipelineSpec.read(loaded)
            proposed = propose_with_pipeline(
                service,
                job_id=job,
                asset_id=asset,
                pipeline=spec,
                connection_id=connection_id,
                task=named_task(task),
                prompt=named_prompt(prompt),
                geometries=geometry_selection(geometry),
                classes=label_class,
                class_geometries=_class_geometries(class_geometry),
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_floors,
                label_policy=label_policy,
            )
        elif pose is not None:
            proposed = propose_pose_pipeline(
                service,
                job_id=job,
                asset_id=asset,
                detector_connection_id=connection_id,
                pose_connection_id=connections.resolve(pose).id,
                task=named_task(task),
                prompt=named_prompt(prompt),
                geometries=geometry_selection(geometry),
                classes=label_class,
                class_geometries=_class_geometries(class_geometry),
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_floors,
                label_policy=label_policy,
            )
        elif segmenter is not None:
            proposed = propose_pipeline(
                service,
                job_id=job,
                asset_id=asset,
                detector_connection_id=connection_id,
                segmenter_connection_id=connections.resolve(segmenter).id,
                task=named_task(task),
                prompt=named_prompt(prompt),
                geometries=geometry_selection(geometry),
                classes=label_class,
                class_geometries=_class_geometries(class_geometry),
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_floors,
                label_policy=label_policy,
            )
        else:
            proposed = propose(
                service,
                job_id=job,
                asset_id=asset,
                connection_id=connection_id,
                task=named_task(task),
                prompt=named_prompt(prompt),
                geometries=geometry_selection(geometry),
                classes=label_class,
                class_geometries=_class_geometries(class_geometry),
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_floors,
                label_policy=label_policy,
                phrases=phrases,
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
    stages = proposed.origin.components
    author = stages[-1].component.role if stages else None
    unsegmented = (
        f"; {proposed.instances_unsegmented} detection(s) not outlined"
        if author is ComponentRole.SEGMENTER
        else f"; {proposed.instances_unsegmented} detection(s) given no pose"
        if author is ComponentRole.POSE_ESTIMATOR
        else ""
    )
    note(
        f"Proposed {len(proposed.proposals)}; discarded {proposed.regions_discarded} "
        f"unmappable, {proposed.regions_out_of_bounds} off-frame and "
        f"{proposed.regions_already_tagged} already-tagged region(s){unsegmented}. "
        f"{len(proposed.already_labeled)} match label(s) already on the asset. "
        "Nothing written."
    )


def inference_accept(
    source: Annotated[
        str,
        typer.Argument(help="A `inference propose --json` document, or - for stdin."),
    ],
    only: Annotated[
        list[UUID] | None,
        typer.Option(
            "--only",
            help="Accept only this proposal, by id; repeat for several. Also how to accept one "
            "that matches a label already on the asset.",
        ),
    ] = None,
    reviewed: Annotated[
        bool,
        typer.Option(
            "--reviewed",
            help="A person looked at these proposals and accepts them: the asset lands "
            "annotated. Only that person may pass it, never a script or agent on its own "
            "authority; it writes nothing an annotation write could not. Without it they "
            "enter an untouched asset as pre_labeled, as a pre-label run writes.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Store proposals from `inference propose`, all or none. Never replaces a stored label.

    An edited proposal is refused, and so is one made against pixels, a schema pin
    or a model revision that has since changed. A proposal still stored is not
    written again; one a person deleted is. Without `--reviewed` the asset must be
    untouched, so adding more proposals to an asset already accepted into is refused.

    Proposals the document lists in `already_labeled` match a label already on the asset
    and are left out, unless `--only` names them.
    """
    with domain_errors():
        origin, proposals, already_labeled = _read(source)
    left_out = 0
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
    if only is None:
        offered = len(proposals)
        proposals = [one for one in proposals if one.id not in already_labeled]
        left_out = offered - len(proposals)
    if left_out:
        note(
            f"Left out {left_out} proposal(s) matching label(s) already on the asset; "
            "name one with --only to store it as well."
        )
    if not proposals:
        if json_out:
            document(wire.proposal_acceptance(ProposalAcceptance(written=(), already_accepted=0)))
            return
        note("Stored nothing: every proposal matches a label already on the asset.")
        typer.echo("0")
        return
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


@pipeline_app.command("validate")
def inference_pipeline_validate(
    source: PipelineFileArgument,
    prompt: PromptOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Check a pipeline specification against this workspace's connections. Runs no model.

    The graph, then each stage's connection, pinned revision and declared offers.
    Prints the pipeline's content-derived id.
    """
    loaded = _pipeline_document(source)
    with opened_workspace(workspace) as service:
        validated = validate_pipeline(
            service, PipelineSpec.read(loaded), prompt=named_prompt(prompt)
        )
    if json_out:
        document(wire.pipeline_validation(validated))
        return
    table(
        ("STAGE", "ROLE", "CONNECTION", "MODEL", "REVISION"),
        [
            (stage.id, stage.role.value, one.name, one.model_id, one.model_revision)
            for stage, one in zip(validated.spec.stages, validated.connections, strict=True)
        ],
    )
    typer.echo(validated.pipeline_id)


def _pipeline_document(source: str) -> Any:
    try:
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
        return json.loads(text)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(f"{source} is not readable JSON: {exc}") from exc


def _read(source: str) -> tuple[ProposalOrigin, list[Proposal], frozenset[UUID]]:
    try:
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
        loaded: Any = json.loads(text)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(f"{source} is not readable JSON: {exc}") from exc
    if not isinstance(loaded, dict) or not isinstance(loaded.get("proposals"), list):
        raise typer.BadParameter(f"{source} is not an `inference propose --json` document")
    try:
        proposals = [Proposal.model_validate(one) for one in loaded["proposals"]]
    except ValidationError as exc:
        raise typer.BadParameter(validation_summary(exc)) from exc
    try:
        already_labeled = frozenset(UUID(one) for one in loaded.get("already_labeled", ()))
    except (TypeError, ValueError, AttributeError) as exc:
        raise typer.BadParameter(f"{source}: `already_labeled` is not a list of ids") from exc
    origin_raw = loaded.get("origin")
    if not isinstance(origin_raw, dict):
        raise typer.BadParameter(f"{source} has no `origin` object")
    return ProposalOrigin.read(origin_raw), proposals, already_labeled


def _class_geometries(values: list[str] | None) -> dict[str, frozenset[GeometryType]] | None:
    if values is None:
        return None
    chosen: dict[str, frozenset[GeometryType]] = {}
    for value in values:
        name, sep, shapes = value.partition("=")
        if not sep or not name or not shapes:
            raise typer.BadParameter(f"{value!r} is not CLASS=SHAPE[,SHAPE]")
        try:
            chosen[name] = frozenset(GeometryType(one) for one in shapes.split(","))
        except ValueError as exc:
            raise typer.BadParameter(f"{value!r} names an unknown shape: {exc}") from exc
    return chosen


def _phrases(values: list[str] | None) -> dict[str, str] | None:
    if not values:
        return None
    chosen: dict[str, str] = {}
    for value in values:
        phrase, sep, label_class = value.rpartition("=")
        if not sep or not phrase or not label_class:
            raise typer.BadParameter(f"{value!r} is not PHRASE=CLASS")
        if phrase in chosen:
            raise typer.BadParameter(f"the phrase {phrase!r} is given twice; give it once")
        chosen[phrase] = label_class
    return chosen
