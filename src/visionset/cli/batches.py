# usage: from visionset.cli.batches import batch_app
"""``visionset batch`` — the lifecycle, and the gate into the trunk.

``list`` and ``assets``, then the one-way walk ``approve`` → ``start`` →
``complete``, then ``promote``; ``finish`` closes the jobs and the batch in one
transaction, and ``pre-label`` invokes shared inference inline, because a
terminal has no dispatcher.

**A composed flag is two of those calls behind one command, never a new
transition.** ``approve --start`` and ``complete --promote`` make the first
call, and on its success the second; ``ingest --start`` reaches in here for the
same two. Each step commits on its own, so a refused second step leaves the
first one's state in place and the output names it — the kernel's own
``start`` requires only ``approved``, and ``promote`` only ``completed``, which
is what makes the pair safe to chain without any new rule.

``correct`` opens a correction draft over a completed batch.

``create``, ``show``, ``rename``, ``repin``, ``add-assets``, ``remove-assets`` and
``delete`` are one ``BatchService`` call each. ``delete`` asks unless ``--yes``; it lets the
kernel refuse a completed batch first, so no question is asked about a remedy that does not
exist.

``--jobs-of N`` is the ``BySize`` partition, and no flag spells ``BySegments``.
That variant's own docstring says the caller has already decided the split, and
the only caller that ever holds an exact partition is a program — which has the
SDK and the API. It is also the one partition that can be *wrong*, with four
distinct refusals; asking somebody to type tuples of UUIDs past a shell's quoting
is a way to meet all four. If it is ever wanted it arrives as ``--segments
FILE.json`` and nothing here moves.

``promote`` lives under ``batch`` rather than under a dataset group because
``DatasetService.promote`` takes a *batch* id and derives the dataset from it —
the same reason its route hangs off ``/batches/{id}``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, Final
from uuid import UUID

import typer

from visionset import wire
from visionset.cli._errors import EXIT_DOMAIN_ERROR
from visionset.cli._output import NEVER, JsonOption, document, note, row, table, widths
from visionset.cli._progress import Progress
from visionset.cli._resolve import ProjectOption
from visionset.cli._shapes import CompletedBatch, FinishedBatch
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.inference import ConnectionArgument
from visionset.inference import (
    PreLabelExcludedClass,
    PreLabelExclusionReason,
    PreLabelFanOutReport,
    PreLabelJobReport,
    PreLabelJobStatus,
    PreLabelOutcome,
    PreLabelParameters,
    PreLabelPlan,
    geometry_selection,
    named_prompt,
    named_task,
    prepare_batch_launch,
    run_launch,
    shapes_prose,
    workspace_embedder,
)
from visionset.inference.prelabel_statistics import PreLabelStatistics
from visionset.jobs.inline import Surface, pre_label_observer
from visionset.kernel import ConfirmationRequired, VisionSetError
from visionset.kernel.domain import (
    IMPLEMENTED_GEOMETRIES,
    PROFILE_DEFAULT_SAMPLES,
    PROFILE_MAX_SAMPLES,
    SETTLED_PROGRESS,
    AnalyticsEmbeddingModel,
    AssetProgress,
    AssetSort,
    Batch,
    BySize,
    DatasetActor,
    GeometryType,
    IngestBatchProfile,
    LabelPolicy,
    Partition,
)
from visionset.kernel.services import (
    BatchService,
    DatasetService,
    InferenceConnectionService,
    IngestProfileService,
    JobService,
    ProjectService,
    WorkspaceService,
)
from visionset.wire import ingest_profile as wire_profile
from visionset.wire import shapes

batch_app = typer.Typer(help="Move batches through the annotation lifecycle.", no_args_is_help=True)

BatchArgument = Annotated[UUID, typer.Argument(help="The batch, by id.")]
"""The batch a command acts on. Ids only — batch names are not unique.

Module-level for the ``get_type_hints`` reason ``WorkspaceOption`` is.
"""

GeometryOption = Annotated[
    list[GeometryType] | None,
    typer.Option(
        "--geometry",
        help="Write only this shape of what the model answers; repeat for several. Omit for "
        "every shape the model produces. A shape the model does not produce is refused. "
        f"Implemented: {', '.join(sorted(g.value for g in IMPLEMENTED_GEOMETRIES))}.",
    ),
]
"""Which of the model's shapes a pre-label run writes. Shared by both launches.

Module-level for the ``get_type_hints`` reason ``WorkspaceOption`` is.
"""

TaskOption = Annotated[
    str | None,
    typer.Option(
        "--task",
        help="Run this one of the model's tasks (detect, segment, classify, ...). Omit for "
        "the offers a schema-prompted run has always used. A task the model does not offer "
        "is refused before any model loads.",
    ),
]
"""Which of the model's offered tasks a run asks for. Shared by every launch and plan."""

PromptOption = Annotated[
    str | None,
    typer.Option(
        "--prompt",
        help="How the schema is asked: text_detect (class names as words), class_list "
        "(names from the model's closed class list) or unprompted (nothing asked). Omit "
        "to let the model's offers decide.",
    ),
]
"""How a schema-prompted run asks. Shared by every launch and plan."""

MinimumConfidenceOption = Annotated[
    float | None,
    typer.Option(
        "--minimum-confidence",
        min=0.0,
        max=1.0,
        help="The floor a prediction must clear to be written, in [0, 1]. Omit for 0.35, or "
        "0.001 for a run that only classifies: tag scores are raw image-text similarities, "
        "not probabilities.",
    ),
]
"""The floor a run or a proposal applies. Shared by every launch and ``inference propose``."""

ClassMinimumConfidenceOption = Annotated[
    list[str] | None,
    typer.Option(
        "--class-minimum-confidence",
        metavar="CLASS=FLOOR",
        help="A floor of its own for one schema class, replacing --minimum-confidence for "
        "that class only; repeat for several. FLOOR is in [0, 1] and is a cut on an "
        "uncalibrated model score, not a probability: a score equal to it is kept. Nothing "
        "is accepted by it: a run leaves what clears it pre_labeled for review, and a "
        "proposal is stored only by inference accept. A class the schema lacks, or the run "
        "does not write, is refused before any model loads.",
    ),
]
"""Per-class floors. Shared by every launch and ``inference propose``."""


def class_floors_of(values: list[str] | None) -> dict[str, float] | None:
    """``CLASS=FLOOR`` options as the map a run takes; unset, ``None``."""
    if not values:
        return None
    floors: dict[str, float] = {}
    for value in values:
        name, separator, raw = value.rpartition("=")
        if not separator or not name:
            raise typer.BadParameter(
                f"{value!r} is not CLASS=FLOOR", param_hint="--class-minimum-confidence"
            )
        try:
            floor = float(raw)
        except ValueError:
            raise typer.BadParameter(
                f"the floor for {name!r} is {raw!r}, not a number",
                param_hint="--class-minimum-confidence",
            ) from None
        if name in floors:
            raise typer.BadParameter(
                f"class {name!r} is given two floors", param_hint="--class-minimum-confidence"
            )
        floors[name] = floor
    return floors


LabelPolicyOption = Annotated[
    LabelPolicy,
    typer.Option(
        "--label-policy",
        help="multi_label tags every class at or above the floor; single_label tags at most "
        "the top-scoring one. single_label is refused unless the run only classifies.",
    ),
]
"""How many whole-image tags a frame gets. Shared by every launch and ``inference propose``."""


_COLUMNS: Final = (
    "ID",
    "NAME",
    "STATE",
    "SCHEMA",
    "ASSETS",
    "PRE_LABELED",
    "ANNOTATED",
    "SETTLED",
)

_NO_SCHEMA: Final = "-"
"""What a draft shows: approval is what pins a version, and only ``repin`` moves it."""


def _echo(batch_id: UUID, state: str, json_out: bool, payload: Mapping[str, object]) -> None:
    """One shape for a lifecycle move: the batch, or a line and its id."""
    if json_out:
        document(payload)
        return
    note(f"Batch {batch_id} is now {state}.")
    typer.echo(str(batch_id))


def batch_document(service: WorkspaceService, batch: Batch) -> shapes.Batch:
    """One batch as ``--json`` prints it, with its progress and its trunk membership read."""
    counts = JobService(service).batch_progress(batch.id)
    batches = BatchService(service)
    return wire.batch(
        batch,
        counts,
        promoted=DatasetService(service).promoted_asset_ids(batch.project_id),
        pre_labeled=batches.latest_pre_label_job(batch.id),
        modalities=batches.modalities(batch.project_id).get(batch.id, ()),
    )


def batch_detail_document(service: WorkspaceService, batch: Batch) -> dict[str, Any]:
    """The batch with its jobs, as MCP's ``get_batch`` carries it."""
    batches = BatchService(service)
    runs = JobService(service).pre_label_runs()
    return {
        **batch_document(service, batch),
        "jobs": [
            wire.job(j, batch_id=batch.id, batch_state=batch.state, pre_labeled=runs.get(j.id))
            for j in batches.jobs(batch.id)
        ],
    }


def approved_note(service: WorkspaceService, approved: Batch) -> None:
    """The line approval prints: the pin, and how many jobs it cut."""
    job_count = len(BatchService(service).jobs(approved.id))
    note(
        f"Approved batch {approved.name!r} against schema version "
        f"{approved.schema_version}, in {job_count} job(s)."
    )


@contextmanager
def second_step(step: str, batch_id: UUID, state: str) -> Iterator[None]:
    """A later step of a composed command: a refusal says where the batch stands.

    The earlier step has already committed, so the refusal's sentence alone would
    leave a reader guessing whether anything moved.
    """
    try:
        yield
    except VisionSetError:
        note(f"The {step} step refused; batch {batch_id} is {state}.")
        raise


def start_after_approval(service: WorkspaceService, approved: Batch) -> Batch:
    """The ``start`` half of a composed approval, for ``approve --start`` and ``ingest --start``."""
    with second_step("start", approved.id, approved.state.value):
        return BatchService(service).start(approved.id)


@batch_app.command("list")
def batch_list(
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List a project's batches with where their assets have got to."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        batch_service = BatchService(service)
        batches = batch_service.list(resolved.id)
        jobs = JobService(service)
        # One progress read per batch, which is exactly what the REST listing
        # does. The counts are the point of the listing: a batch's name and state
        # do not say whether anybody has started on it.
        counts = [jobs.batch_progress(batch.id) for batch in batches]
        promoted = DatasetService(service).promoted_asset_ids(resolved.id)
        # One queue read for the whole listing rather than one per batch — the
        # same cost model REST's listing uses.
        pre_label_runs = batch_service.pre_label_runs()
        modalities = batch_service.modalities(resolved.id)
    if json_out:
        document(
            wire.page(
                [
                    wire.batch(
                        b,
                        c,
                        promoted=promoted,
                        pre_labeled=pre_label_runs.get(b.id),
                        modalities=modalities.get(b.id, ()),
                    )
                    for b, c in zip(batches, counts, strict=True)
                ]
            )
        )
        return
    table(
        _COLUMNS,
        [
            (
                str(batch.id),
                batch.name,
                batch.state.value,
                _NO_SCHEMA if batch.schema_version is None else str(batch.schema_version),
                str(len(batch.asset_ids)),
                str(count[AssetProgress.PRE_LABELED]),
                str(count[AssetProgress.ANNOTATED]),
                str(sum(count[state] for state in SETTLED_PROGRESS)),
            )
            for batch, count in zip(batches, counts, strict=True)
        ],
    )
    if not batches:
        note(f"Project {resolved.name!r} has no batches yet.")


_ASSET_COLUMNS: Final = ("ID", "PROGRESS", "JOB", "ANNOTATIONS", "BULK_CONFIRMED")


@batch_app.command("assets")
def batch_assets(
    batch: BatchArgument,
    job: Annotated[
        UUID | None,
        typer.Option("--job", help="Keep only the assets this job carries."),
    ] = None,
    progress: Annotated[
        list[AssetProgress] | None,
        typer.Option(
            "--progress",
            help="Keep only assets in this state; repeat for several.",
        ),
    ] = None,
    sort: Annotated[
        AssetSort,
        typer.Option(
            "--sort",
            help="membership is stored order; confidence is lowest model confidence first, "
            "unscored last.",
        ),
    ] = AssetSort.MEMBERSHIP,
    limit: Annotated[
        int | None,
        typer.Option("--limit", min=1, help="How many assets to return. All from --offset on."),
    ] = None,
    offset: Annotated[int, typer.Option("--offset", min=0, help="How many assets to skip.")] = 0,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List a batch's assets with the job and progress each carries.

    What `job mark` takes: an asset left `pre_labeled`, `skipped` or
    `review_pending` is found here by `--progress`. A draft has no jobs, so its
    assets show no job and no progress, and either filter matches nothing there.
    """
    with opened_workspace(workspace) as service:
        batch_service = BatchService(service)
        found = batch_service.get(batch)
        placed, total = batch_service.asset_page(
            batch,
            job=job,
            progress=frozenset(progress) if progress else None,
            sort=sort,
            limit=limit,
            offset=offset,
        )
    if json_out:
        document(
            {
                "items": [
                    wire.batch_asset(
                        one.asset,
                        job_id=one.job_id,
                        job_state=one.job_state,
                        progress=one.progress,
                        batch_state=found.state,
                        summary=one.summary,
                        observed=one.observed,
                        bulk_confirmed=one.bulk_confirmed,
                    )
                    for one in placed
                ],
                "total": total,
            }
        )
        return
    table(
        _ASSET_COLUMNS,
        [
            (
                str(one.asset.id),
                "-" if one.progress is None else one.progress.value,
                "-" if one.job_id is None else str(one.job_id),
                str(one.summary.count),
                "yes" if one.bulk_confirmed else "-",
            )
            for one in placed
        ],
    )
    tally = Counter(one.progress for one in placed if one.progress is not None)
    if tally:
        note(
            f"{len(placed)} asset(s): "
            + ", ".join(f"{tally[state]} {state.value}" for state in AssetProgress if tally[state])
            + "."
        )


@batch_app.command("create")
def batch_create(
    project: ProjectOption,
    name: Annotated[str, typer.Option("--name", help="What to call the batch.")],
    asset: Annotated[
        list[UUID] | None,
        typer.Option(
            "--asset",
            help="An asset of the project to put in; repeat for several. Omit for an empty draft.",
        ),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Start a draft batch over chosen assets of a project.

    The batch is a draft, so `batch add-assets` and `batch remove-assets` still edit it
    and `batch approve` is what freezes it. An empty draft is legal; approving one is not.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        created = BatchService(service).create(resolved.id, name, asset or [])
        payload = batch_detail_document(service, created)
    _echo(created.id, created.state.value, json_out, payload)


@batch_app.command("show")
def batch_show(
    batch: BatchArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Show one batch: its state, schema pin, progress and jobs."""
    with opened_workspace(workspace) as service:
        found = BatchService(service).get(batch)
        payload = batch_detail_document(service, found)
        counts = JobService(service).batch_progress(found.id)
        jobs = BatchService(service).jobs(found.id)
    if json_out:
        document(payload)
        return
    typer.echo(f"Batch {found.id}  {found.name!r}")
    typer.echo(f"State: {found.state.value}")
    typer.echo(
        "Schema version: "
        + (_NO_SCHEMA if found.schema_version is None else str(found.schema_version))
    )
    typer.echo(f"Assets: {len(found.asset_ids)}")
    typer.echo(
        "Progress: " + ", ".join(f"{counts[state]} {state.value}" for state in AssetProgress)
    )
    table(
        ("JOB", "STATE", "ASSETS", "ASSIGNEE"),
        [(str(j.id), j.state.value, str(len(j.progress)), j.assignee or _NO_SCHEMA) for j in jobs],
    )
    if not jobs:
        note("No jobs yet; approve the batch to cut them.")


@batch_app.command("profile")
def batch_profile(
    batch: BatchArgument,
    max_samples: Annotated[
        int,
        typer.Option(
            "--max-samples", min=1, max=PROFILE_MAX_SAMPLES, help="Most ids any one list shows."
        ),
    ] = PROFILE_DEFAULT_SAMPLES,
    embedding_model: Annotated[
        AnalyticsEmbeddingModel | None,
        typer.Option("--model", help="Whose stored vectors: curated. Omitted, no vector is read."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Show what is known of a batch before it is annotated or promoted. Reads only."""
    with opened_workspace(workspace) as service:
        model = None if embedding_model is None else workspace_embedder(service).model
        found = IngestProfileService(service).batch(batch, model=model, max_samples=max_samples)
    if json_out:
        document(wire_profile.batch_profile(found))
        return
    _print_profile(found)


def _print_profile(found: IngestBatchProfile) -> None:
    held, sizes = found.batch, found.batch.dimensions
    typer.echo(f"Batch {found.batch_id}  {found.batch_name!r}  {found.batch_state.value}")
    typer.echo(f"Revision: {found.revision}")
    typer.echo(
        f"Assets: {held.assets} ({held.images} image(s), {held.point_clouds} point cloud(s)), "
        f"{held.occurrences} frame position(s) on {held.occurrence_assets} asset(s)"
    )
    if held.formats:
        typer.echo(
            "Formats: "
            + ", ".join(
                f"{one.count} {'not recorded' if one.format is None else one.format.value}"
                for one in held.formats
            )
        )
    if sizes.sizes:
        typer.echo(
            "Sizes: "
            + ", ".join(f"{one.count} at {one.width}x{one.height}" for one in sizes.sizes)
            + (f", {sizes.other} other" if sizes.other else "")
        )
    if sizes.unrecorded:
        typer.echo(f"Size not recorded: {sizes.unrecorded}")
    arrival, labels, project = found.arrival, found.labels, found.project
    typer.echo(
        f"Arrival: {arrival.new} new, {arrival.reused} reused, {arrival.unknown} not recorded"
    )
    typer.echo(
        f"Labels: {labels.labeled} labeled, {labels.reviewed_empty} reviewed empty, "
        f"{labels.unreviewed} unreviewed; {labels.skipped} skipped"
    )
    typer.echo(f"Note: {labels.note}")
    pixels = found.pixels
    typer.echo(
        f"Pixel evidence: {pixels.status.value}, {pixels.measured} of {pixels.total} measured"
    )
    for signal in pixels.signals:
        typer.echo(f"  {signal.code}: {signal.count}")
    if found.diversity is not None:
        vectors = found.diversity
        groups = "not compared" if vectors.group_count is None else str(vectors.group_count)
        typer.echo(
            f"Vectors: {vectors.status.value}, {vectors.current} current, {vectors.stale} stale, "
            f"{vectors.missing} missing; near-duplicate groups: {groups}"
        )
        if vectors.reason is not None:
            typer.echo(f"  {vectors.reason}")
    for gap in found.gaps:
        if gap.count:
            typer.echo(f"Gap {gap.code.value}: {gap.count}")
    typer.echo(f"Sources ({found.sources.total}):")
    table(
        ("ID", "KIND", "NAME", "FIRST SEEN", "SEEN"),
        [
            (str(one.id), one.kind.value, one.name, str(one.first_seen), str(one.seen))
            for one in found.sources.items
        ],
    )
    typer.echo(f"Attempts ({found.attempts.total}):")
    table(
        ("ID", "KIND", "STATE"),
        [(str(one.id), one.kind.value, one.state.value) for one in found.attempts.items],
    )
    typer.echo(
        f"Whole project: {project.assets} asset(s), {project.batches} batch(es), "
        f"{project.sources} source(s); {project.also_in_other_batches} of this batch's assets "
        "are in other batches"
    )


@batch_app.command("rename")
def batch_rename(
    batch: BatchArgument,
    name: Annotated[str, typer.Option("--name", help="What to call the batch from now on.")],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Give a batch a new name, in any state, completed included.

    Nothing else changes: the id, state, schema pin, assets, jobs and progress stay
    as they are, and so does every published release. Names need not be unique.
    """
    with opened_workspace(workspace) as service:
        renamed = BatchService(service).rename(batch, name)
        payload = batch_detail_document(service, renamed)
    if json_out:
        document(payload)
        return
    note(f"Batch {renamed.id} is now called {renamed.name!r}.")
    typer.echo(str(renamed.id))


@batch_app.command("repin")
def batch_repin(
    batch: BatchArgument,
    allow_destructive: Annotated[
        bool,
        typer.Option(
            "--allow-destructive",
            help="Proceed although the active schema version narrows what the pin allowed. "
            "Never overrides a refusal because the batch holds annotations the change would break.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Move an open batch's schema pin onto the project's current active version.

    Additive changes go through. A narrowing one is refused with
    DESTRUCTIVE_SCHEMA_CHANGE until `--allow-destructive`; one that would orphan
    annotations in this batch is SCHEMA_CHANGE_WOULD_ORPHAN and no flag lifts it.
    Legal only while the batch is approved or in_annotation.
    """
    with opened_workspace(workspace) as service:
        repinned = BatchService(service).repin(batch, allow_destructive=allow_destructive)
        payload = batch_detail_document(service, repinned)
    if json_out:
        document(payload)
        return
    note(f"Batch {repinned.id} is pinned to schema version {repinned.schema_version}.")
    typer.echo(str(repinned.id))


def _membership(
    batch: UUID, assets: list[UUID], json_out: bool, workspace: Path | None, *, add: bool
) -> None:
    with opened_workspace(workspace) as service:
        batches = BatchService(service)
        change = batches.add_assets(batch, assets) if add else batches.remove_assets(batch, assets)
        payload = {
            **batch_detail_document(service, change.batch),
            "changed": [str(one) for one in change.changed],
        }
    if json_out:
        document(payload)
        return
    verb = "Added" if add else "Removed"
    note(f"{verb} {len(change.changed)} of {len(assets)} asset(s) in batch {change.batch.id}.")
    for one in change.changed:
        typer.echo(str(one))


@batch_app.command("add-assets")
def batch_add_assets(
    batch: BatchArgument,
    asset: Annotated[
        list[UUID],
        typer.Option("--asset", help="An asset of the batch's project; repeat for several."),
    ],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Put assets into a draft batch. Adding one it already holds changes nothing.

    All or nothing: an id that is not an asset of the batch's project refuses the
    whole call. Only a draft is editable.
    """
    _membership(batch, asset, json_out, workspace, add=True)


@batch_app.command("remove-assets")
def batch_remove_assets(
    batch: BatchArgument,
    asset: Annotated[
        list[UUID],
        typer.Option("--asset", help="An asset to take out; repeat for several."),
    ],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Take assets out of a draft batch. The assets themselves are not deleted.

    They stay in the project and in every other batch that carries them; only this
    batch stops listing them. An id the batch does not hold is ignored.
    """
    _membership(batch, asset, json_out, workspace, add=False)


@batch_app.command("delete")
def batch_delete(
    batch: BatchArgument,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask.")] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Delete a batch, its jobs, and the assets nothing else uses.

    An asset is deleted permanently, with its annotations, unless another batch or
    the dataset holds it or a published release names it. A completed batch cannot be
    deleted, with or without `--yes`. Without `--yes` this states the numbers and asks
    first, and a non-interactive caller that cannot ask deletes nothing.
    """
    with opened_workspace(workspace) as service:
        batches = BatchService(service)
        found = batches.get(batch)
        receipt = batch_detail_document(service, found)
        if not yes:
            # The kernel checks the lifecycle before it asks for confirmation, so a
            # completed batch is refused here without ever prompting for a remedy
            # that does not exist.
            try:
                batches.delete(batch, confirm=False)
            except ConfirmationRequired:
                if json_out:
                    raise
                typer.confirm(
                    f"Delete batch {found.name!r}? This destroys its jobs and their progress, "
                    f"and {batches.deletion(batch).describe()}.",
                    abort=True,
                )
        deletion = batches.delete(batch, confirm=True)
    if json_out:
        document({"deleted": receipt, **deletion.model_dump()})
        return
    note(f"Deleted batch {found.name!r}: {deletion.report()}.")
    typer.echo(str(found.id))


@batch_app.command("approve")
def batch_approve(
    batch: BatchArgument,
    jobs_of: Annotated[
        int | None,
        typer.Option(
            "--jobs-of",
            min=1,
            help="Cut into jobs of this many assets. Default: one job for the whole batch.",
        ),
    ] = None,
    start: Annotated[
        bool,
        typer.Option(
            "--start",
            help="Also open the batch for annotation once it is approved, as `batch start` would.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Freeze a batch's membership, pin the schema, and cut it into jobs.

    Approval is one-way. There is no route back to `draft`, because the jobs are
    already partitioned against the pinned schema version — and a later
    `schema apply` does not move that pin.

    `--start` follows with `batch start`. Approval is committed before the start
    is attempted, so a start that is refused leaves an approved batch, and the
    output says so.
    """
    # ``min=1`` rather than a check in the body: ``BySize.size`` is ``gt=0``, and
    # a pydantic ``ValidationError`` from constructing one is not a
    # ``VisionSetError``, so Click has to refuse zero before the domain sees it.
    partition: Partition | None = None if jobs_of is None else BySize(size=jobs_of)
    with opened_workspace(workspace) as service:
        approved = BatchService(service).approve(batch, partition)
        if not json_out:
            approved_note(service, approved)
        final = start_after_approval(service, approved) if start else approved
        payload = batch_document(service, final)
    if json_out:
        document(payload)
        return
    if start:
        note(f"Batch {final.id} is now {final.state.value}.")
    typer.echo(str(final.id))


@batch_app.command("start")
def batch_start(
    batch: BatchArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Open an approved batch for annotation."""
    with opened_workspace(workspace) as service:
        started = BatchService(service).start(batch)
        payload = batch_document(service, started)
    _echo(started.id, started.state.value, json_out, payload)


#: How each reason a class is left out of the prompt reads at a terminal.
#: Short, because they are joined inside a parenthesis beside the class name.
_EXCLUSION_PROSE: Final = {
    PreLabelExclusionReason.NO_PRODUCIBLE_GEOMETRY: "no shape this model produces",
    PreLabelExclusionReason.REQUIRED_ATTRIBUTE: "requires an attribute a prediction cannot supply",
    PreLabelExclusionReason.NAME_COLLISION: "reads as the same word as another class",
    PreLabelExclusionReason.INCOMPATIBLE_SKELETON: "names other joints than the pose model",
    PreLabelExclusionReason.NOT_A_TEXT_CLASS: "designates no transcription",
}


def _exclusion_prose(reason: PreLabelExclusionReason, one: PreLabelExcludedClass) -> str:
    prose = _EXCLUSION_PROSE[reason]
    if reason is PreLabelExclusionReason.NAME_COLLISION:
        return f"{prose}: {', '.join(one.conflicts_with)}"
    return prose


def announce_plan(plan: PreLabelPlan) -> None:
    """Say what the run is about to ask for, and what it is leaving out.

    Printed before the first forward pass because that is when it is still
    actionable: a run that asks for two of a schema's five classes labels
    nothing under the other three, and afterwards there is only the silence to
    explain.
    """
    if not plan.schema_pinned:
        note(
            f"Provisional: the batch is a draft, so this plan uses the active schema version "
            f"{plan.schema_version}; approval pins the version active then, and pre-labeling "
            "needs the batch approved and started."
        )
    note(
        f"Asking for {len(plan.asked)} class(es): {', '.join(plan.asked)}; "
        f"what it finds lands as {shapes_prose(plan.produces)}."
    )
    if not plan.excluded:
        return
    left_out = "; ".join(
        f"{one.name} ({', '.join(_exclusion_prose(reason, one) for reason in one.reasons)})"
        for one in plan.excluded
    )
    note(f"Not asking for {len(plan.excluded)} class(es): {left_out}.")


def announce_join(_batch: Batch, job_id: UUID, run_id: UUID, owner: str) -> None:
    """Say which run this command is waiting on, and who holds it, before the wait."""
    note(
        f"Job {job_id}: waiting for pre-label run {run_id}, already under way ({owner}). "
        "A run a server's dispatcher holds is waited on until that server finishes it or "
        "restarts; interrupting stops this wait, not the run."
    )


def _item_wire(item: PreLabelJobReport) -> dict[str, Any]:
    return {
        "batch_id": str(item.batch.id),
        "batch_name": item.batch.name,
        "job_id": str(item.job_id),
        "status": item.status.value,
        "joined": item.joined,
        "run_id": str(item.run_id) if item.run_id else None,
        "error": asdict(item.error) if item.error else None,
        "outcome": _outcome_wire(item.outcome) if item.outcome else None,
    }


def _outcome_wire(outcome: PreLabelOutcome) -> dict[str, Any]:
    body = asdict(outcome)
    body["statistics"] = outcome.statistics.to_json() if outcome.statistics else None
    del body["fingerprint"]
    return body


def report_wire(report: PreLabelFanOutReport) -> dict[str, Any]:
    """The one ``--json`` document of every pre-label command: each job, the counts, the total."""
    return {
        "items": [_item_wire(item) for item in report.items],
        "counts": {status.value: count for status, count in report.counts.items()},
        "annotations_written": report.annotations_written,
        "stopped": report.stopped,
        "statistics": [
            {
                "project_id": str(project_id),
                **statistics.to_json(),
                "confidence": statistics.confidence.to_json(),
            }
            for project_id, statistics in report.statistics_by_project.items()
        ],
        "statistics_unavailable": report.statistics_unavailable,
    }


def _confidence_cell(value: float | None) -> str:
    return NEVER if value is None else f"{value:.2f}"


def statistics_lines(statistics: PreLabelStatistics) -> list[str]:
    """A class table for stderr; ``table`` itself would put it on stdout."""
    total = statistics.annotations
    columns = ["class", "annotations", "share", "geometry", "conf-min", "conf-mean", "conf-max"]
    rows = [
        [
            entry.label_class,
            str(entry.annotations),
            f"{entry.annotations * 100 / total:.0f}%",
            ", ".join(f"{kind} {count}" for kind, count in entry.geometries) or NEVER,
            _confidence_cell(entry.confidence.minimum),
            _confidence_cell(entry.confidence.mean),
            _confidence_cell(entry.confidence.maximum),
        ]
        for entry in statistics.classes
    ]
    column_widths = widths(columns, rows)
    return [row(cells, column_widths) for cells in (columns, *rows)]


def _say_statistics(statistics: PreLabelStatistics | None, indent: str = "  ") -> None:
    if statistics is None:
        note(f"{indent}Statistics not recorded (this run predates per-class statistics).")
        return
    if not statistics.classes:
        note(f"{indent}No annotations written.")
        return
    for line in statistics_lines(statistics):
        note(f"{indent}{line}")
    unknown = statistics.confidence.unknown
    caveat = "Confidence is the model's own score, not a calibrated probability"
    if unknown:
        caveat += f"; {unknown} annotation(s) carry none"
    note(f"{indent}{caveat}.")


def _say_project_statistics(report: PreLabelFanOutReport) -> None:
    for statistics in report.statistics_by_project.values():
        note("All batches:")
        _say_statistics(statistics)
    if report.statistics_unavailable:
        note(
            f"Statistics not recorded for {report.statistics_unavailable} job(s) "
            "(runs that predate per-class statistics)."
        )


def _outcome_prose(outcome: PreLabelOutcome, lead: str = "Pre-labeled") -> str:
    replaced = (
        f", replaced {outcome.annotations_replaced} earlier model label(s)"
        if outcome.annotations_replaced
        else ""
    )
    protected = (
        f", passed over {outcome.assets_protected} frame(s) confirmed in another batch"
        if outcome.assets_protected
        else ""
    )
    return (
        f"{lead} {outcome.assets_labeled} asset(s), "
        f"wrote {outcome.annotations_written} annotation(s){replaced}{protected}."
    )


def finish_pre_label(
    report: PreLabelFanOutReport, *, json_out: bool, per_batch: bool = False
) -> None:
    """Render a launch's report whole, then answer a failed job as the error it was.

    The report is printed before the failure is raised so a partial launch still
    says what ran, what failed and what was never attempted. Under ``--json`` the
    report stays the only document on stdout, so the failure is its job's
    ``error`` and the exit status rather than a second ``{"error": ...}`` document.
    """
    if json_out:
        document(report_wire(report))
        failed = report.failure
        if failed is not None:
            note(failed.error.message if failed.error else "the pre-label run failed")
            raise typer.Exit(EXIT_DOMAIN_ERROR)
    else:
        for item in report.items:
            where = f"Batch {item.batch.name!r} job {item.job_id}" if per_batch else None
            if item.status is PreLabelJobStatus.SKIPPED:
                note(f"{where or f'Job {item.job_id}'}: skipped.")
            elif item.status is PreLabelJobStatus.FAILED:
                code = f" ({item.error.code})" if item.error and item.error.code else ""
                # The failure raised below prints its own reason; say it once.
                reason = (
                    f": {item.error.message}" if item.error and item is not report.failure else "."
                )
                note(f"{where or f'Job {item.job_id}'}: failed{code}{reason}")
            elif item.status is PreLabelJobStatus.CANCELLED:
                note(f"{where or f'Job {item.job_id}'}: cancelled.")
            elif item.outcome is not None:
                joined = (
                    " (joined a run already under way)"
                    if item.status is PreLabelJobStatus.JOINED
                    else " (ran a queued run another caller launched)"
                    if item.joined
                    else ""
                )
                if where:
                    note(f"{where}: {_outcome_prose(item.outcome, 'pre-labeled')}{joined}")
                else:
                    note(f"{_outcome_prose(item.outcome)}{joined}")
                if not per_batch:
                    _say_statistics(item.outcome.statistics)
        if per_batch:
            _say_project_statistics(report)
        if not report.items:
            note("No open job to pre-label.")
        elif per_batch:
            note(
                f"Pre-labeled {len({i.batch.id for i in report.items})} batch(es), "
                f"wrote {report.annotations_written} annotation(s)."
            )
        if report.failure is None:
            typer.echo(str(report.annotations_written))
    report.raise_for_failure()


@batch_app.command("pre-label")
def batch_pre_label(
    batch: BatchArgument,
    connection: ConnectionArgument,
    minimum_confidence: MinimumConfidenceOption = None,
    class_minimum_confidence: ClassMinimumConfidenceOption = None,
    label_policy: LabelPolicyOption = LabelPolicy.MULTI_LABEL,
    replace_model_labels: Annotated[
        bool,
        typer.Option(
            "--replace-model-labels",
            help="Also rewrite the model labels on frames still pre-labeled (nobody has "
            "touched them). Frames anyone edited, confirmed or skipped in this batch are "
            "never affected. Cannot be undone.",
        ),
    ] = False,
    geometry: GeometryOption = None,
    task: TaskOption = None,
    prompt: PromptOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Ask a model to label every untouched asset in every open job of a batch.

    This blocks because a terminal has no dispatcher to claim an enqueued run.
    """
    with opened_workspace(workspace) as service:
        launch = prepare_batch_launch(
            service,
            batch,
            PreLabelParameters(
                connection_id=InferenceConnectionService(service).resolve(connection).id,
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_floors_of(class_minimum_confidence),
                replace_model_labels=replace_model_labels,
                geometries=geometry_selection(geometry),
                task=named_task(task),
                prompt=named_prompt(prompt),
                label_policy=label_policy,
            ),
        )
        with Progress() as progress:
            report = run_launch(
                service,
                launch,
                on_plan=progress.interrupting(
                    lambda _batch, index, plan: announce_plan(plan) if index == 0 else None
                ),
                on_progress=lambda _batch, done, total: progress.update(None, done, total),
                on_join=progress.interrupting(announce_join),
                observer=pre_label_observer(Surface.CLI),
            )
    finish_pre_label(report, json_out=json_out)


PromoteOption = Annotated[
    bool,
    typer.Option(
        "--promote",
        help="Also move the finished assets into the dataset once the batch is closed, as "
        "`batch promote` would.",
    ),
]


@batch_app.command("complete")
def batch_complete(
    batch: BatchArgument,
    promote: PromoteOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Close a batch, once every one of its jobs is complete.

    Derived means recomputed, not automatic: this reads the jobs and refuses
    while any is outstanding. `batch finish` closes the jobs too.

    `--promote` follows with `batch promote`. With `--json` the document is then
    `{"batch": …, "promoted": …}` — the closed batch beside the page of assets
    that entered the dataset — and stdout otherwise stays the batch id alone.
    """
    with opened_workspace(workspace) as service:
        completed = BatchService(service).complete(batch)
        if not json_out:
            note(f"Batch {completed.id} is now {completed.state.value}.")
        entered = _promoted(service, completed, quiet=json_out) if promote else None
        payload = batch_document(service, completed)
    if json_out:
        if entered is None:
            document(payload)
        else:
            both: CompletedBatch = {"batch": payload, "promoted": entered}
            document(both)
        return
    typer.echo(str(completed.id))


@batch_app.command("correct")
def batch_correct(
    batch: BatchArgument,
    name: Annotated[str, typer.Option("--name", help="What to call the correction batch.")],
    asset: Annotated[
        list[UUID] | None,
        typer.Option(
            "--asset",
            help="An asset of the parent to correct; repeat for several. Omit for all of them.",
        ),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Open a draft batch that corrects a completed one.

    A completed batch has no way back, so this is how settled work changes: a new
    draft over the same assets that records the batch it corrects. Approve it
    afterwards, which pins the project's active schema.
    """
    with opened_workspace(workspace) as service:
        created = BatchService(service).create_correction(batch, name, asset or [])
        payload = batch_document(service, created)
    _echo(created.id, created.state.value, json_out, payload)


@batch_app.command("finish")
def batch_finish(
    batch: BatchArgument,
    promote: PromoteOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Complete every unfinished job of a batch, then the batch, in one step.

    Accepted exactly when the batch declares `complete`: it is in annotation and
    every asset is settled. Either every job and the batch close, or nothing
    does.

    `--promote` follows with `batch promote`. With `--json` the document is
    `{"batch": …, "jobs_completed": …}`, plus `"promoted": …` under `--promote`;
    stdout otherwise stays the batch id alone.
    """
    with opened_workspace(workspace) as service:
        finished = BatchService(service).finish(batch)
        completed = finished.batch
        if not json_out:
            closing = finished.jobs_completed
            note(
                f"Batch {completed.id} is now {completed.state.value}, "
                f"closing {closing} job(s) with it."
            )
        entered = _promoted(service, completed, quiet=json_out) if promote else None
        payload = batch_document(service, completed)
    if json_out:
        body: FinishedBatch = {"batch": payload, "jobs_completed": finished.jobs_completed}
        if entered is not None:
            body["promoted"] = entered
        document(body)
        return
    typer.echo(str(completed.id))


def _promoted(
    service: WorkspaceService, completed: Batch, *, quiet: bool
) -> shapes.Page[shapes.Asset]:
    """The promote step behind `--promote`, reported as `batch promote` would."""
    with second_step("promote", completed.id, completed.state.value):
        entered = DatasetService(service).promote(completed.id, actor=DatasetActor.CLI)
    if not quiet:
        note(f"Promoted {len(entered)} asset(s) into the dataset.")
    return wire.page([wire.asset(a) for a in entered])


@batch_app.command("promote")
def batch_promote(
    batch: BatchArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Move a completed batch's finished assets into the project's dataset.

    A union against what is already there, so promoting twice adds nothing and
    logs nothing. Only `annotated` and `accepted` assets travel — a `skipped` one
    was a decision, and it is honoured.
    """
    with opened_workspace(workspace) as service:
        promoted = DatasetService(service).promote(batch, actor=DatasetActor.CLI)
    if json_out:
        document(wire.page([wire.asset(a) for a in promoted]))
        return
    note(f"Promoted {len(promoted)} asset(s) into the dataset.")
    for asset in promoted:
        typer.echo(str(asset.id))
