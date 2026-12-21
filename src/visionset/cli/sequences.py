# usage: from visionset.cli.sequences import sequence_app
"""``visionset sequence`` - one object carried from confirmed keyframes through a sequence.

Its own group rather than more ``track`` commands: every command here is a call of
``visionset.inference.SequenceLabeling``, which proposes labels for one object from its
keyframes, where ``track propose`` links a detector's boxes into tracks.

``propose`` runs inline and records its run, as ``track propose`` does, so ``show``,
``cancel``, ``review`` and ``accept`` take the run id or the document it printed.
``refresh`` takes that document after a keyframe correction and records a run of its
own. Nothing is written to the dataset except by ``accept``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Any, Final
from uuid import UUID

import typer

from visionset.cli._errors import domain_errors
from visionset.cli._interrupt import interrupt_cancels
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.inference import (
    SequenceLabeling,
    keyframe_propose_request,
    keyframe_refresh_request,
    record_refresh_run,
    record_sequence_run,
)
from visionset.kernel import InvalidSequenceRange, ProposalMismatch
from visionset.kernel.domain import (
    PropagationDirection,
    PropagationOrigin,
    PropagationProposal,
    SequenceOutcome,
    SequenceRun,
)
from visionset.kernel.services import InferenceConnectionService
from visionset.wire import sequence as wire_sequence

sequence_app = typer.Typer(
    help="Carry one object from its confirmed keyframes through a sequence, then accept some.",
    no_args_is_help=True,
)

JobArgument = Annotated[UUID, typer.Argument(help="The annotation job, by id.")]
RunArgument = Annotated[UUID, typer.Argument(help="The propose or refresh run, by id.")]
DocumentArgument = Annotated[
    str,
    typer.Argument(
        metavar="FILE",
        help="A `sequence propose`, `refresh` or `show` --json document, or -.",
    ),
]
OnlyOption = Annotated[
    list[UUID] | None,
    typer.Option("--only", help="Only this proposal, by id; repeat for several."),
]

#: Exit status of a run cancelled before it answered every frame: a failure, in the
#: CLI's three-code contract, though the answered frames' proposals are printed.
EXIT_CANCELLED: Final = 1

_PROPOSAL_COLUMNS: Final = ("ID", "POSITION", "OCCURRENCE", "RANK", "CONFIDENCE")
_STATUS_COLUMNS: Final = ("ID", "POSITION", "STATUS", "REASONS")
_NONE: Final = "-"


def _seed(value: str) -> tuple[UUID, UUID]:
    occurrence, _, annotation = value.partition(":")
    try:
        return UUID(occurrence), UUID(annotation)
    except ValueError:
        raise typer.BadParameter(
            f"{value!r} is not OCCURRENCE_ID:ANNOTATION_ID", param_hint="--seed"
        ) from None


@sequence_app.command("propose")
def sequence_propose(
    job: JobArgument,
    connection: Annotated[str, typer.Option("--connection", help="The connection, by name or id.")],
    source: Annotated[
        UUID, typer.Option("--source", help="The video or image-sequence source, by id.")
    ],
    start: Annotated[int, typer.Option("--start", min=0, help="The first position.")],
    end: Annotated[int, typer.Option("--end", min=0, help="The last position, inclusive.")],
    direction: Annotated[
        PropagationDirection,
        typer.Option("--direction", help="Which way from each seed. Required: no default."),
    ],
    seed: Annotated[
        list[str] | None,
        typer.Option(
            "--seed",
            metavar="OCCURRENCE_ID:ANNOTATION_ID",
            help="A confirmed label of the object at one occurrence; repeat for several.",
        ),
    ] = None,
    runtime: Annotated[
        str | None,
        typer.Option("--runtime", help="The driver the connection must record."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Propose where the object is in a range of a sequence. Writes nothing to the dataset.

    The run is recorded under a run id, which `sequence show` reads and `sequence cancel`
    stops from another terminal. Ctrl-C stops it too: the answered frames' proposals
    are kept and printed, and the exit status is 1. Save `--json` output to a file and
    pass it to `sequence review` or `sequence accept`.
    """
    seeds = [_seed(one) for one in seed or []]
    with opened_workspace(workspace) as service:
        request = keyframe_propose_request(
            service,
            job_id=job,
            connection_id=InferenceConnectionService(service).resolve(connection).id,
            source_id=source,
            start=start,
            end=end,
            seeds=seeds,
            direction=direction,
            runtime=runtime,
        )
        with interrupt_cancels(
            "Cancelling at the next frame; the proposals answered so far are kept. "
            "Press Ctrl-C again to interrupt now."
        ) as should_stop:
            run = record_sequence_run(
                service,
                request,
                on_recorded=lambda run_id: note(f"Sequence run {run_id}."),
                on_progress=lambda progress: note(
                    f"Propagating {progress.done}/{progress.total} frame(s)."
                ),
                should_stop=should_stop,
            )
    _print_run(run, json_out=json_out)
    if run.result is not None and run.result.outcome is SequenceOutcome.CANCELLED:
        note(
            f"Cancelled: {run.result.unanswered} frame(s) unanswered; "
            "the answered frames' proposals are kept."
        )
        raise typer.Exit(code=EXIT_CANCELLED)


@sequence_app.command("refresh")
def sequence_refresh(
    job: JobArgument,
    source: DocumentArgument,
    seed: Annotated[
        list[str] | None,
        typer.Option(
            "--seed",
            metavar="OCCURRENCE_ID:ANNOTATION_ID",
            help="A keyframe of the object as it is now; repeat for every one.",
        ),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Recompute a run after a keyframe correction, only where it changed. Writes nothing.

    Pass the run's `--json` document and every keyframe of the object as it is now.
    Only the frames the correction affects are rerun; the other proposals are carried
    under the new run. Recorded and cancelled like `sequence propose`, and Ctrl-C keeps
    the answered frames' proposals and exits 1.
    """
    origin, proposals = _selected(source, None)
    seeds = [_seed(one) for one in seed or []]
    with opened_workspace(workspace) as service:
        request = keyframe_refresh_request(
            service, job_id=job, origin=origin, proposals=proposals, seeds=seeds
        )
        with interrupt_cancels(
            "Cancelling at the next frame; the proposals answered so far are kept. "
            "Press Ctrl-C again to interrupt now."
        ) as should_stop:
            run = record_refresh_run(
                service,
                request,
                on_recorded=lambda run_id: note(f"Sequence refresh run {run_id}."),
                on_progress=lambda progress: note(
                    f"Propagating {progress.done}/{progress.total} frame(s)."
                ),
                should_stop=should_stop,
            )
    _print_run(run, json_out=json_out)
    if run.result is not None and run.result.outcome is SequenceOutcome.CANCELLED:
        note(
            f"Cancelled: {run.result.unanswered} frame(s) unanswered; "
            "the answered frames' proposals are kept."
        )
        raise typer.Exit(code=EXIT_CANCELLED)


@sequence_app.command("show")
def sequence_show(
    job: JobArgument,
    run: RunArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Read where a propose or refresh run stands, and its proposals once it ended."""
    with opened_workspace(workspace) as service:
        found = SequenceLabeling(service).run(job, run)
    _print_run(found, json_out=json_out)


@sequence_app.command("cancel")
def sequence_cancel(
    job: JobArgument,
    run: RunArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Stop a propose or refresh run, wherever it runs. Answered frames' proposals are kept.

    A queued run is cancelled outright; a running one stops at its next frame, so
    read it again with `sequence show`. A run that already ended is left as it is.
    """
    with opened_workspace(workspace) as service:
        found = SequenceLabeling(service).cancel(job, run)
    _print_run(found, json_out=json_out)


@sequence_app.command("review")
def sequence_review(
    job: JobArgument,
    source: DocumentArgument,
    only: OnlyOption = None,
    rejected: Annotated[
        list[UUID] | None,
        typer.Option("--rejected", help="A proposal you hold as rejected; never stored."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Read each proposal's status: pending, accepted, rejected or stale. Writes nothing.

    A stale proposal lists the causes found, such as `seed_edited` or `overtaken`.
    """
    origin, proposals = _selected(source, only)
    with opened_workspace(workspace) as service:
        states = SequenceLabeling(service).review(
            {"job_id": job, "origin": origin, "proposals": proposals, "rejected": rejected or []}
        )
    if json_out:
        document(wire_sequence.review(states))
        return
    table(
        _STATUS_COLUMNS,
        [
            (
                str(one.proposal.id),
                str(one.proposal.position),
                one.status.value,
                ",".join(reason.value for reason in one.reasons) or _NONE,
            )
            for one in states
        ],
    )


@sequence_app.command("accept")
def sequence_accept(
    job: JobArgument,
    source: DocumentArgument,
    only: OnlyOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Store the document's proposals, or the `--only` ones, as reviewed labels. All or none.

    One made against a seed, a schema pin, a connection or a frame that has since
    changed is refused as stale; one already stored is not written twice.
    """
    origin, proposals = _selected(source, only)
    with opened_workspace(workspace) as service:
        accepted = SequenceLabeling(service).accept(
            {"job_id": job, "origin": origin, "proposals": proposals}
        )
    if json_out:
        document(wire_sequence.acceptance(accepted))
        return
    note(
        f"Stored {len(accepted.written)} label(s); "
        f"{accepted.already_accepted} proposal(s) already stored."
    )


def _print_run(run: SequenceRun, *, json_out: bool) -> None:
    if json_out:
        document(wire_sequence.run(run))
        return
    progress = _NONE if run.progress is None else f"{run.progress.done}/{run.progress.total}"
    note(f"Run {run.id}: {run.state.value}, {progress} frame(s).")
    if run.error_code is not None:
        note(f"Failed: {run.error_code}.")
    if run.result is None:
        return
    proposed = run.result.proposals
    table(
        _PROPOSAL_COLUMNS,
        [
            (
                str(one.id),
                str(one.position),
                str(one.occurrence_id),
                str(one.rank),
                f"{one.confidence:.3f}",
            )
            for one in proposed.proposals
        ],
    )
    note(
        f"{run.result.outcome.value}: {len(proposed.proposals)} proposal(s) over "
        f"{proposed.frames_run} frame(s), {len(proposed.skipped)} skipped. Nothing written."
    )
    if run.refresh is not None:
        note(
            f"Refreshed: {len(run.refresh.affected)} frame(s) affected, "
            f"{len(run.refresh.carried)} proposal(s) carried, "
            f"{len(run.refresh.superseded)} superseded."
        )


def _selected(
    source: str, only: list[UUID] | None
) -> tuple[PropagationOrigin, list[PropagationProposal]]:
    try:
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
        loaded: Any = json.loads(text)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(f"{source} is not readable JSON: {exc}") from exc
    held = (
        loaded.get("proposals") if isinstance(loaded, dict) and "origin" not in loaded else loaded
    )
    if not isinstance(held, dict) or not isinstance(held.get("proposals"), list):
        raise typer.BadParameter(f"{source} holds no proposals of a sequence run")
    try:
        origin = wire_sequence.origin_from(held.get("origin") or {})
        proposals = wire_sequence.proposals_from(held["proposals"])
    except (ValueError, InvalidSequenceRange) as exc:
        with domain_errors():
            raise ProposalMismatch(f"the proposals do not parse as proposed: {exc}") from None
    if only is not None:
        wanted = set(only)
        proposals = [one for one in proposals if one.id in wanted]
        missing = wanted - {one.id for one in proposals}
        if missing:
            raise typer.BadParameter(
                f"not in the document: {', '.join(sorted(str(one) for one in missing))}"
            )
    return origin, proposals
