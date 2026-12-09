# usage: from visionset.cli.tracks import track_app
"""``visionset track`` — one object followed through the frames of a sequence source.

``occurrences`` (of a source, or of an asset across sources), ``list``, ``show``,
``status`` and ``create`` read or start tracks; every other command names the job
acting with ``--job``, because a track write passes the same gates an annotation
write does and the job's write scope must hold every observation the operation
touches.

Ids only, as ``job``'s commands take them: tracks, occurrences and annotations
have no names, and each id comes off a previous command's stdout.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Any, Final
from uuid import UUID

import typer
from pydantic import ValidationError

from visionset import wire
from visionset.cli._errors import domain_errors, validation_summary
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.batches import MinimumConfidenceOption, PromptOption
from visionset.inference import named_prompt, record_tracking_run
from visionset.kernel import InvalidSequenceRange, ProposalMismatch, TrackProposalsNotReady
from visionset.kernel.domain import (
    MAX_ASSOCIATION_GAP,
    MAX_TRACKING_OCCURRENCES,
    AssetProgress,
    AssociationParameters,
    SequenceRange,
    TrackDetail,
    TrackingMode,
    TrackProposal,
    TrackProposalOrigin,
    TrackProposalSet,
)
from visionset.kernel.services import InferenceConnectionService, SourceService, TrackService

track_app = typer.Typer(
    help="Follow one object through the frames of a video or image sequence.", no_args_is_help=True
)

TrackArgument = Annotated[UUID, typer.Argument(help="The track, by id.")]
SourceOption = Annotated[
    UUID,
    typer.Option(
        "--source", help="The video, image-sequence or point-cloud-sequence source, by id."
    ),
]
JobOption = Annotated[UUID, typer.Option("--job", help="The annotation job acting, by id.")]
OccurrenceOption = Annotated[
    UUID, typer.Option("--occurrence", help="The frame occurrence, by id.")
]
ClassOption = Annotated[str, typer.Option("--class", help="The label class.")]

_OCCURRENCE_COLUMNS: Final = ("ID", "POSITION", "TIMESTAMP", "ASSET")
_ASSET_OCCURRENCE_COLUMNS: Final = ("ID", "SOURCE", "POSITION", "TIMESTAMP")
_TRACK_COLUMNS: Final = ("ID", "CLASS", "EXTERNAL_ID", "OBSERVATIONS", "FIRST", "LAST")
_OBSERVATION_COLUMNS: Final = ("POSITION", "TIMESTAMP", "OCCURRENCE", "ASSET", "ANNOTATION")
_STATUS_COLUMNS: Final = tuple(state.value.upper() for state in AssetProgress) + (
    "TOTAL",
    "OUTSIDE",
    "SETTLED",
)
_NONE: Final = "-"


def _track_row(detail: TrackDetail) -> tuple[str, ...]:
    frames = detail.observations
    return (
        str(detail.track.id),
        detail.track.label_class,
        detail.track.external_id or _NONE,
        str(len(frames)),
        str(frames[0].position) if frames else _NONE,
        str(frames[-1].position) if frames else _NONE,
    )


def _seconds(timestamp: float | None) -> str:
    return _NONE if timestamp is None else f"{timestamp:g}"


def _print_track(detail: TrackDetail, *, json_out: bool) -> None:
    if json_out:
        document(wire.track(detail))
        return
    table(_TRACK_COLUMNS, [_track_row(detail)])
    if detail.observations:
        typer.echo()
        table(
            _OBSERVATION_COLUMNS,
            [
                (
                    str(f.position),
                    _seconds(f.timestamp),
                    str(f.occurrence_id),
                    str(f.asset_id),
                    str(f.annotation_id),
                )
                for f in detail.observations
            ],
        )


@track_app.command("occurrences")
def track_occurrences(
    source: Annotated[
        UUID | None,
        typer.Option(
            "--source",
            help="The video, image-sequence or point-cloud-sequence source, by id. Or --asset.",
        ),
    ] = None,
    asset: Annotated[
        UUID | None,
        typer.Option("--asset", help="The asset, by id, across every source. Or --source."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List a source's frame occurrences in position order, or an asset's in every source."""
    if (source is None) == (asset is None):
        raise typer.BadParameter("Give exactly one of --source and --asset.")
    with opened_workspace(workspace) as service:
        sources = SourceService(service)
        if source is not None:
            found = sources.occurrences(source)
        elif asset is not None:
            found = sources.asset_occurrences(asset)
    if json_out:
        document(wire.page([wire.frame_occurrence(o) for o in found]))
        return
    if source is not None:
        table(
            _OCCURRENCE_COLUMNS,
            [(str(o.id), str(o.position), _seconds(o.timestamp), str(o.asset_id)) for o in found],
        )
        return
    table(
        _ASSET_OCCURRENCE_COLUMNS,
        [(str(o.id), str(o.source_id), str(o.position), _seconds(o.timestamp)) for o in found],
    )


@track_app.command("list")
def track_list(
    source: SourceOption, json_out: JsonOption = False, workspace: WorkspaceOption = None
) -> None:
    """List a source's tracks, in creation order."""
    with opened_workspace(workspace) as service:
        found = TrackService(service).list(source)
    if json_out:
        document(wire.page([wire.track(t) for t in found]))
        return
    table(_TRACK_COLUMNS, [_track_row(t) for t in found])


@track_app.command("show")
def track_show(
    track: TrackArgument, json_out: JsonOption = False, workspace: WorkspaceOption = None
) -> None:
    """Print a track and its observations, in position order."""
    with opened_workspace(workspace) as service:
        found = TrackService(service).get(track)
    _print_track(found, json_out=json_out)


@track_app.command("status")
def track_status(
    track: TrackArgument,
    batch: Annotated[UUID, typer.Option("--batch", help="The batch whose work to count.")],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Count a track's observations by the progress their assets hold in a batch.

    OUTSIDE counts observations on assets the batch does not hold. SETTLED is
    yes when the track has an observation, the batch holds every one, and each
    sits on a settled asset.
    """
    with opened_workspace(workspace) as service:
        found = TrackService(service).status(track, batch)
    if json_out:
        document(wire.track_status(found))
        return
    counts = wire.progress_counts(found.progress)
    table(
        _STATUS_COLUMNS,
        [
            (
                *(str(found.progress[state]) for state in AssetProgress),
                str(counts["total"]),
                str(found.outside),
                "yes" if found.settled else "no",
            )
        ],
    )


@track_app.command("create")
def track_create(
    source: SourceOption,
    label_class: ClassOption,
    external_id: Annotated[
        str | None,
        typer.Option("--external-id", help="An identity the track keeps, unique in the source."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Start an empty track on a sequence source, of a class the active schema declares."""
    with opened_workspace(workspace) as service:
        created = TrackService(service).create(source, label_class, external_id=external_id)
    if json_out:
        document(wire.track(created))
        return
    typer.echo(str(created.track.id))


@track_app.command("observe")
def track_observe(
    track: TrackArgument,
    job: JobOption,
    occurrence: OccurrenceOption,
    annotation: Annotated[
        UUID, typer.Option("--annotation", help="The annotation drawn at the occurrence, by id.")
    ],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Record that the track is seen at an occurrence, as an annotation drawn there.

    The annotation must sit on the occurrence's asset, carry the track's class
    and geometry type, and be a 2D label on an image or a cuboid_3d on a scan,
    and the job must carry that asset at a writable progress.
    """
    with opened_workspace(workspace) as service:
        found = TrackService(service).observe(job, track, occurrence, annotation)
    _print_track(found, json_out=json_out)


@track_app.command("start")
def track_start(
    job: JobOption,
    occurrence: OccurrenceOption,
    annotation: Annotated[
        UUID, typer.Option("--annotation", help="The annotation drawn at the occurrence, by id.")
    ],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Start a track of the annotation's class on the occurrence's source, observing it there.

    One write: a refused observation leaves no track behind. Every rule of
    creating a track and of observing holds.
    """
    with opened_workspace(workspace) as service:
        found = TrackService(service).start(job, occurrence, annotation)
    _print_track(found, json_out=json_out)


@track_app.command("unobserve")
def track_unobserve(
    track: TrackArgument,
    job: JobOption,
    occurrences: Annotated[
        list[UUID],
        typer.Option(
            "--occurrence",
            help="The frame occurrence, by id. Repeat it to remove several observations at once.",
        ),
    ],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Remove the track's observations at one or more occurrences. The annotations stay.

    Several `--occurrence` options are removed together, all or none: a refusal at
    any of them leaves the track as it was. A repeated occurrence counts once.
    """
    with opened_workspace(workspace) as service:
        found = TrackService(service).unobserve_many(job, track, occurrences)
    _print_track(found, json_out=json_out)


@track_app.command("set-class")
def track_set_class(
    track: TrackArgument,
    job: JobOption,
    label_class: ClassOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Give the track and every annotation it observes a new class, in one transaction."""
    with opened_workspace(workspace) as service:
        found = TrackService(service).change_class(job, track, label_class)
    _print_track(found, json_out=json_out)


@track_app.command("merge")
def track_merge(
    track: TrackArgument,
    absorbed: Annotated[UUID, typer.Argument(help="The track to absorb and delete, by id.")],
    job: JobOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Move every observation of ABSORBED onto TRACK, and delete ABSORBED.

    The tracks share a source, a class and a geometry type and observe disjoint
    occurrences.
    TRACK keeps its external id, and takes ABSORBED's when it has none.
    """
    with opened_workspace(workspace) as service:
        found = TrackService(service).merge(job, track, absorbed)
    _print_track(found, json_out=json_out)


@track_app.command("split")
def track_split(
    track: TrackArgument,
    job: JobOption,
    occurrence: OccurrenceOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Cut the track at an occurrence: it and every later observation move to a new track."""
    with opened_workspace(workspace) as service:
        kept, created = TrackService(service).split(job, track, occurrence)
    if json_out:
        document(wire.track_split(kept, created))
        return
    table(_TRACK_COLUMNS, [_track_row(kept), _track_row(created)])


@track_app.command("delete")
def track_delete(
    track: TrackArgument,
    job: JobOption,
    with_annotations: Annotated[
        bool,
        typer.Option("--with-annotations", help="Also delete every annotation it observes."),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Delete the track. Its annotations stay unless --with-annotations is given."""
    with opened_workspace(workspace) as service:
        tracks = TrackService(service)
        if with_annotations:
            removed = tracks.delete_with_annotations(job, track)
        else:
            tracks.delete(job, track)
            removed = 0
    if json_out:
        document(wire.track_deletion(track, removed))
        return
    note(f"Deleted track {track} and {removed} annotation(s).")


_PROPOSAL_COLUMNS: Final = ("ID", "CLASS", "FRAMES", "FIRST", "LAST")


@track_app.command("propose")
def track_propose(
    job: Annotated[
        UUID, typer.Argument(help="The job, by id. It must carry the sequence's assets.")
    ],
    connection: Annotated[
        str, typer.Option("--connection", help="The detector connection, by name or id.")
    ],
    source: SourceOption,
    start: Annotated[int, typer.Option("--start", min=0, help="The first position.")],
    end: Annotated[int, typer.Option("--end", min=0, help="The last position, inclusive.")],
    mode: Annotated[
        TrackingMode,
        typer.Option(
            "--mode",
            help="detection_association links a detector's boxes frame to frame; "
            "mask_propagation is named and refused.",
        ),
    ] = TrackingMode.DETECTION_ASSOCIATION,
    prompt: PromptOption = None,
    iou_threshold: Annotated[
        float,
        typer.Option(
            "--iou-threshold",
            min=0.0,
            max=1.0,
            help="The least overlap that continues a track.",
        ),
    ] = 0.5,
    max_gap: Annotated[
        int,
        typer.Option(
            "--max-gap",
            min=0,
            max=MAX_ASSOCIATION_GAP,
            help="Positions a track may be missing for.",
        ),
    ] = 2,
    min_track_length: Annotated[
        int,
        typer.Option(
            "--min-track-length",
            min=1,
            max=MAX_TRACKING_OCCURRENCES,
            help="Fewest frames a track may have.",
        ),
    ] = 1,
    min_confidence: MinimumConfidenceOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Ask a detector to follow objects through a range of a sequence. Writes no track.

    The run is recorded under a run id, so `track proposals` reads it again.

    Boxes of one class are linked frame to frame by overlap, deterministically; a
    position the detector found nothing at is a gap, never filled in. Save `--json`
    output to a file and pass it to `track accept-proposals` to store some or all.
    """
    if iou_threshold <= 0.0:
        raise typer.BadParameter("--iou-threshold must be above 0")
    with opened_workspace(workspace) as service:
        sequence = SequenceRange(source_id=source, start=start, end=end)
        connection_id = InferenceConnectionService(service).resolve(connection).id
        run_id, proposed = record_tracking_run(
            service,
            job_id=job,
            connection_id=connection_id,
            sequence=sequence,
            parameters=AssociationParameters(
                iou_threshold=iou_threshold, max_gap=max_gap, minimum_track_length=min_track_length
            ),
            mode=mode,
            prompt=named_prompt(prompt),
            minimum_confidence=min_confidence,
            on_progress=lambda done, total: note(f"Tracking {done}/{total} occurrence(s)."),
        )
    if proposed is None:
        with domain_errors():
            raise TrackProposalsNotReady(
                f"tracking run {run_id} was cancelled and proposed nothing; propose again"
            )
    if json_out:
        document(wire.track_proposal_run(run_id, proposed))
        return
    note(f"Tracking run {run_id}; read it again with `track proposals`.")
    _print_proposals(proposed)


def _print_proposals(proposed: TrackProposalSet) -> None:
    table(
        _PROPOSAL_COLUMNS,
        [
            (
                str(one.id),
                one.label_class,
                str(len(one.frames)),
                str(one.frames[0].position),
                str(one.frames[-1].position),
            )
            for one in proposed.tracks
        ],
    )
    stopped = (
        ""
        if proposed.stopped_at is None
        else f" Stopped before position {proposed.stopped_at}"
        f" ({proposed.stopped_progress.value if proposed.stopped_progress else 'not in the job'})."
    )
    note(
        f"Proposed {len(proposed.tracks)} track(s) over {proposed.frames_run} occurrence(s); "
        f"{proposed.detections_unlinked} detection(s) in no proposed track.{stopped} "
        "Nothing written."
    )


@track_app.command("proposals")
def track_proposals(
    job: Annotated[UUID, typer.Argument(help="The job, by id.")],
    run: Annotated[
        UUID | None,
        typer.Option("--run", help="The tracking run, by id. Default: the job's newest run."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Read the tracks a finished tracking run of the job proposed. Writes nothing.

    The JSON is the document `track accept-proposals` takes, with the run's id added.
    """
    with opened_workspace(workspace) as service:
        found = TrackService(service).proposals(job, run)
    if json_out:
        document(wire.track_proposal_run(found.run_id, found.proposals))
        return
    _print_proposals(found.proposals)


@track_app.command("accept-proposals")
def track_accept_proposals(
    job: Annotated[UUID, typer.Argument(help="The job, by id.")],
    source: Annotated[
        str,
        typer.Argument(metavar="FILE", help="A `track propose --json` document, or - for stdin."),
    ],
    only: Annotated[
        list[UUID] | None,
        typer.Option("--only", help="Accept only this proposed track, by id; repeat for several."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Store proposed tracks from `track propose`, all or none, as a person's acceptance.

    An edited track is refused, and so is one made against pixels, a schema pin or
    a model revision that has since changed. A track already stored is not written twice.
    """
    with domain_errors():
        origin, tracks = _read_proposals(source)
    if only is not None:
        wanted = set(only)
        tracks = [one for one in tracks if one.id in wanted]
        missing = wanted - {one.id for one in tracks}
        if missing:
            raise typer.BadParameter(
                f"not in the document: {', '.join(sorted(str(one) for one in missing))}"
            )
    if not tracks:
        raise typer.BadParameter("no track to accept")
    if origin.job_id != job:
        raise typer.BadParameter(f"the document was proposed for job {origin.job_id}, not {job}")
    with opened_workspace(workspace) as service:
        accepted = TrackService(service).accept_proposals(job, origin, tracks)
    if json_out:
        document(wire.track_proposal_acceptance(accepted))
        return
    table(_TRACK_COLUMNS, [_track_row(one) for one in accepted.tracks])
    note(
        f"Stored {accepted.annotations_written} annotation(s); "
        f"{accepted.already_accepted} track(s) already stored."
    )


def _read_proposals(source: str) -> tuple[TrackProposalOrigin, list[TrackProposal]]:
    try:
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
        loaded: Any = json.loads(text)
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(f"{source} is not readable JSON: {exc}") from exc
    if not isinstance(loaded, dict) or not isinstance(loaded.get("tracks"), list):
        raise typer.BadParameter(f"{source} is not a `track propose --json` document")
    try:
        return wire.track_proposal_origin_from(loaded.get("origin") or {}), (
            wire.track_proposals_from(loaded["tracks"])
        )
    except ValidationError as exc:
        raise typer.BadParameter(validation_summary(exc)) from exc
    except InvalidSequenceRange as exc:
        raise ProposalMismatch(f"the proposed tracks do not parse as proposed: {exc}") from None
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
