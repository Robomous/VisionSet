# usage: registered as job type "annotation.pre_label"
"""The pre-labeling handler: ask a model about a job, and enter what it finds.

**A background job because of how long it is, not how complex.** A batch is
hundreds of images and each is a forward pass; a request that waited for them
would sit behind every proxy timeout between the browser and the server with no
way to report progress. So the route answers 202 and points at a row, which is
the launch-and-poll contract the download, integrity and export routes use.

**The work itself is one call**, and that is deliberate:
``visionset.inference.pre_label`` is the whole sequence, and it is the sequence a
command or a tool would run too. Two implementations of "what pre-labeling means"
is how a terminal and an API come to disagree about what a batch now contains.

**Idempotent, and the word is earned by the entry rule rather than by luck.** A
run writes only where nothing has been written, so an orphan re-enqueued after a
crash collects the assets the dead attempt never reached and leaves the rest
exactly as it found them.
"""

from __future__ import annotations

from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from pathlib import Path
from uuid import UUID

from pydantic import JsonValue

from visionset.inference import outcome_result, pre_label
from visionset.jobs.context import workspace_for
from visionset.jobs.registry import HandlerRef, register
from visionset.kernel.adapters.sqlite_progress_reporter import SqliteProgressReporter
from visionset.kernel.domain import (
    ANNOTATION_JOB_KEY,
    BATCH_JOB_KEY,
    CONNECTION_JOB_KEY,
    PRE_LABEL_CLASS_CONFIDENCE_KEY,
    PRE_LABEL_CONFIDENCE_KEY,
    PRE_LABEL_GEOMETRIES_KEY,
    PRE_LABEL_JOB_TYPE,
    PRE_LABEL_LABEL_POLICY_KEY,
    PRE_LABEL_PROMPT_KEY,
    PRE_LABEL_RANGE_KEY,
    PRE_LABEL_REPLACE_KEY,
    PRE_LABEL_TASK_KEY,
    GeometryType,
    LabelPolicy,
    ModelCapability,
    PreLabelRange,
    Task,
    pre_label_job_payload,
)
from visionset.kernel.ports import ProgressReporter

JOB_TYPE = PRE_LABEL_JOB_TYPE
"""This handler's type, taken from the domain rather than spelled here.

The type has a second reader: a batch finds its own run by it, so that a screen
can show a run it did not start. The kernel may not import this package, so the
constant lives there and this names it.
"""

HANDLER = register(
    HandlerRef(type=JOB_TYPE, func=f"{__name__}:run", idempotent=True, reports_stop=True)
)


def payload_for(
    job_id: UUID,
    batch_id: UUID,
    connection_id: UUID,
    minimum_confidence: float,
    replace_model_labels: bool = False,
    geometries: AbstractSet[GeometryType] | None = None,
    *,
    task: Task | None = None,
    prompt: ModelCapability | None = None,
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
    class_minimum_confidence: Mapping[str, float] | None = None,
    asset_range: PreLabelRange | None = None,
) -> dict[str, JsonValue]:
    """The payload this handler expects, built where the type is known."""
    return pre_label_job_payload(
        job_id,
        batch_id,
        connection_id,
        minimum_confidence,
        replace_model_labels,
        geometries,
        task=task,
        prompt=prompt,
        label_policy=label_policy,
        class_minimum_confidence=class_minimum_confidence,
        asset_range=asset_range,
    )


def run(
    workspace_root: Path,
    payload: dict[str, JsonValue],
    reporter: ProgressReporter,
) -> dict[str, JsonValue]:
    """Pre-label the named job's untouched assets and say what that came to.

    ``is_cancelled`` is consulted **both up front and passed through as
    should_stop**, which is where this differs from the transfer handlers: what
    follows is a loop over assets rather than one library call, and every
    iteration boundary is a point at which the last asset is committed and the
    next is untouched. Stopping there leaves the job partly pre-labeled, which is
    a coherent state precisely because one frame is one transaction.

    **What it reports is assets.** A job row's ``processed`` and ``total`` are an
    absolute count of whatever this run works in, and the total is known before
    the first forward pass because the asset set is derived up front.

    **An asset somebody starts working while this runs is skipped, not fatal.**
    The batch is open for annotation, so a person touching an asset mid-run is
    the ordinary case; the run passes it over and keeps going, and
    ``assets_skipped`` in the result says how many.

    **A region that could not be written as the class it named is discarded,
    not fatal either.** A text-prompted detector answers with decoded text
    rather than a choice from the prompt's phrases, so a merged answer is
    dropped before it is ever written; so is a shape the named class does not
    admit or the model never declared. ``regions_discarded`` in the result
    says how many.

    **A mapped region with no overlap with a measured asset is also discarded.**
    ``regions_out_of_bounds`` keeps that geometry refusal distinct from an
    unmappable model label.

    **Asked to replace, it also rewrites the frames it entered before.**
    ``replace_model_labels`` in the payload reaches every ``pre_labeled`` frame
    and supersedes its model labels, one frame per transaction; a row enqueued
    before the key existed runs unflagged. ``annotations_replaced`` in the
    result says how many labels went.

    **It writes the shapes the launch selected.** ``geometries`` in the payload
    narrows the run to those of the model's shapes; absent, or a row enqueued
    before the key existed, it writes every shape the model produces. ``task``
    and ``prompt``, when the launch named them, choose among the model's offers;
    absent, the run asks what it always asked. ``label_policy`` absent is
    ``multi_label``. ``class_minimum_confidence`` absent means no class has a floor of its own.
    ``asset_range`` absent is the whole job.

    **A resumed run is a run like any other.** Re-enqueued after a crash, it
    collects what is still untouched, and is refused ``PreLabelInputsStale``
    before its first forward pass when what it is made against is no longer
    what the interrupted run recorded.

    **It writes only while its claim holds.** The dispatcher's reporter carries
    the claim as a fence, and every frame's write checks it first, so a row
    abandoned or swept under this run stops it at its next frame with
    ``PreLabelRunSuperseded`` and nothing more written.
    """
    if reporter.is_cancelled():
        return {}
    named_job = payload.get(ANNOTATION_JOB_KEY)
    if named_job is None:
        raise ValueError(
            f"pre-label row carries no {ANNOTATION_JOB_KEY!r}; a row enqueued before the key "
            "existed names a batch but no job, and a run is entered into one job's assets"
        )
    job_id = UUID(str(named_job))
    batch_id = UUID(str(payload[BATCH_JOB_KEY]))
    connection_id = UUID(str(payload[CONNECTION_JOB_KEY]))
    minimum_confidence = float(str(payload[PRE_LABEL_CONFIDENCE_KEY]))
    replace_model_labels = bool(payload.get(PRE_LABEL_REPLACE_KEY, False))
    selected = payload.get(PRE_LABEL_GEOMETRIES_KEY)
    geometries = (
        None
        if not isinstance(selected, list)
        else frozenset(GeometryType(str(shape)) for shape in selected)
    )
    named_task = payload.get(PRE_LABEL_TASK_KEY)
    named_prompt = payload.get(PRE_LABEL_PROMPT_KEY)
    chosen: dict[str, Task | ModelCapability | LabelPolicy | PreLabelRange] = {}
    if named_task is not None:
        chosen["task"] = Task(str(named_task))
    if named_prompt is not None:
        chosen["prompt"] = ModelCapability(str(named_prompt))
    named_policy = payload.get(PRE_LABEL_LABEL_POLICY_KEY)
    if named_policy is not None:
        chosen["label_policy"] = LabelPolicy(str(named_policy))
    named_floors = payload.get(PRE_LABEL_CLASS_CONFIDENCE_KEY)
    if isinstance(named_floors, dict):
        chosen["class_minimum_confidence"] = {  # type: ignore[assignment]
            str(name): float(str(value)) for name, value in named_floors.items()
        }
    asset_range = PreLabelRange.read(payload.get(PRE_LABEL_RANGE_KEY))
    if asset_range is not None:
        chosen["asset_range"] = asset_range
    # Never a ``with``: the handle belongs to the worker and outlives this task.
    # See ``jobs/context.py``.
    workspace = workspace_for(workspace_root)
    fence = reporter.fence if isinstance(reporter, SqliteProgressReporter) else None
    outcome = pre_label(
        workspace,
        job_id=job_id,
        connection_id=connection_id,
        minimum_confidence=minimum_confidence,
        replace_model_labels=replace_model_labels,
        geometries=geometries,
        **chosen,  # type: ignore[arg-type]
        on_progress=lambda done, total: reporter.report(processed=done, total=total),
        should_stop=reporter.is_cancelled,
        fence=fence,
    )
    return outcome_result(outcome, job_id=job_id, batch_id=batch_id)
