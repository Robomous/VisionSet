# usage: from visionset.mcp import annotations
"""Annotation tools: the writes that make an agent an annotator rather than an operator.

**Two input models, in ``visionset.wire.inputs`` and shared with the CLI.** Everywhere else
a domain model goes straight into the signature; ``Annotation`` cannot, because
it requires ``schema_version`` and the service *overwrites* whatever it is given
with the version its batch pinned. A required field whose value is discarded is a
lie in the input schema, and an agent that reasoned about which version to send
would be reasoning about nothing. So ``AnnotationInput`` omits it, exactly as
``AnnotationCreate`` does on the wire, and the geometry is still the domain's own
union.

All three writes **start the job they are addressed to**, if nobody has, and say
so in ``job_started`` — the reasoning is in ``_autostart``. The start is part of
the write's transaction, so a refused write leaves the job as it was. The gate is
still the batch being ``in_annotation``, which is what refuses when the write is
not allowed at all.

All three writes are **one transaction and all-or-nothing**: a batch of ten
annotations with one bad geometry writes none of them. When that happens the
refusal carries ``index``, the position in the list you sent — which is
recoverable nowhere else, because nothing landed for the caller to count from.

``delete_annotations`` has **no ``confirm``**, and that is deliberate rather than
an oversight. Deleting a box is the annotator edit loop, not a destructive
operation; the guard is the batch gate, which refuses every write once a batch is
no longer open. It is one of the few methods in the kernel exempted
from ``confirm``, and the exemption is written down in the error's own docstring.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import ConfigDict, Field, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.inference import offers_of
from visionset.kernel.services import AnnotationService
from visionset.mcp._autostart import autostarting
from visionset.mcp._errors import from_arguments
from visionset.mcp._resolve import identifier
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes
from visionset.wire.inputs import AnnotationEdit, AnnotationInput

JobRef = Annotated[str, Field(description="The annotation job the write belongs to, by id.")]
"""Module-level for the ``inspect.signature`` reason."""


closed = with_config(ConfigDict(extra="forbid"))


@closed
class AnnotationsWritten(TypedDict):
    items: list[shapes.Annotation]
    total: int
    job_started: bool


@closed
class AnnotationsDeleted(shapes.AnnotationsDeleted):
    job_started: bool


def list_asset_annotations(
    job_id: JobRef,
    asset_id: Annotated[str, Field(description="The asset within that job, by id.")],
) -> shapes.Page[shapes.Annotation]:
    """List the annotations already written on one asset of a job.

    Read this before editing: `update_annotations` and `delete_annotations` both
    address annotations by `id`, and this is where the ids come from. An asset
    with nothing on it yet is an empty list, not an error.
    """
    with opened_workspace() as workspace:
        found = AnnotationService(workspace).for_asset(
            identifier(job_id, what="job_id"), identifier(asset_id, what="asset_id")
        )
    return wire.page([wire.annotation(a) for a in found])


def add_annotations(
    job_id: JobRef,
    annotations: Annotated[
        list[AnnotationInput],
        Field(description="The labels to write. All are written, or none are."),
    ],
) -> AnnotationsWritten:
    """Write new annotations into a job. All succeed together or none are written.

    Each is judged against the schema version the job's batch pinned: the class
    must be declared there, the geometry must be the one that class is bound to,
    every required attribute must be present, and no attribute the class does not
    declare is allowed. Coordinates are the asset's own pixels — if you read the
    image through `get_asset_image` at preview size, multiply by the `scale` it
    returned before writing.

    Set `provenance` to `model` and give `model_ref` for anything you inferred;
    that is what lets a human reviewer tell your work from theirs later.

    Writing an annotation moves its asset to `annotated` on its own, and starts
    the job if nobody had — `job_started` in the answer says whether that
    happened, so you never have to mark a job as being worked on yourself. A
    refused write starts nothing.
    An empty list writes nothing, starts nothing and answers `total: 0`; the job
    must still exist and its batch be `in_annotation`.
    Refuses if the job's batch is not `in_annotation`, and if any single item is
    bad the refusal names its position in `index` — nothing was written, so that
    position is the only thing that identifies it.

    A polyline may carry `visibility`, one integer per point: 0 unlabeled, 1
    occluded, 2 visible. Omit it when unknown; never send `null`.

    Details: visionset://annotation-geometry
    """
    with from_arguments():
        domain = [a.to_domain() for a in annotations]
        sources = [a.source() for a in annotations]
    with opened_workspace() as workspace:
        resolved = identifier(job_id, what="job_id")
        with autostarting(workspace, resolved) as start:
            written = AnnotationService(workspace).add(
                resolved, domain, suggested_by=sources, offers_of=offers_of
            )
    return {**wire.page([wire.annotation(a) for a in written]), "job_started": start.started}


def update_annotations(
    job_id: JobRef,
    annotations: Annotated[
        list[AnnotationEdit],
        Field(description="The replacements, each addressed by id. All or none.", min_length=1),
    ],
) -> AnnotationsWritten:
    """Replace existing annotations wholesale. All succeed together or none are written.

    A whole-value replace, not a patch: what you send is what the annotation
    becomes, so send every field you want to keep. Do not send `asset_id`: an
    annotation cannot move to another asset, and a call that sends it is refused.
    The schema version is re-stamped from the batch's pin. Who made the label cannot
    be changed either:
    send the `provenance` `list_asset_annotations` returned. `model_ref` and
    `confidence` are kept from the stored annotation, so leave them out or send
    the stored values; a model's box you adjust is still the model's. A different
    `provenance`, `model_ref` or `confidence` is refused as `INVALID_ANNOTATION`.

    The geometry is replaced whole too: a polyline sent without `visibility`
    loses the stored one, so resend it — one state per point — to keep it.

    An annotation a track observes keeps the track's class: changing it is
    refused as `TRACK_CLASS_MISMATCH`; use `set_track_class` to rename the
    track and every annotation it observes together. It keeps the track's
    geometry type too: changing it is refused as `TRACK_GEOMETRY_MISMATCH`.

    Same validation and the same all-or-nothing rule as `add_annotations`, and
    the same `job_started` in the answer.

    Details: visionset://annotation-geometry
    """
    with from_arguments():
        domain = [a.to_domain() for a in annotations]
    with opened_workspace() as workspace:
        resolved = identifier(job_id, what="job_id")
        with autostarting(workspace, resolved) as start:
            written = AnnotationService(workspace).update(resolved, domain)
    return {**wire.page([wire.annotation(a) for a in written]), "job_started": start.started}


def delete_annotations(
    job_id: JobRef,
    annotation_ids: Annotated[
        list[str],
        Field(description="The annotations to remove, by id. All or none.", min_length=1),
    ],
) -> AnnotationsDeleted:
    """Remove annotations from a job. All succeed together or none are removed.

    No confirmation is required, unlike `delete_project`: deleting a label is the
    ordinary edit loop, and the guard is that a batch which is no longer
    `in_annotation` refuses every write. Removing every annotation from an asset
    moves it back to `unannotated`. Only the ids you list are removed, and nothing
    undoes it: ask the person before removing labels you did not write in this task.

    A repeated id counts once, and the refusal for an unknown one blames the
    position you gave it rather than a deduplicated offset. Like the other two
    writes, this starts the job if nobody had, and reports it in `job_started`.
    """
    with opened_workspace() as workspace:
        resolved = identifier(job_id, what="job_id")
        with autostarting(workspace, resolved) as start:
            removed = AnnotationService(workspace).delete(
                resolved,
                [identifier(a, what="annotation_ids") for a in annotation_ids],
            )
    return {"deleted": removed, "job_started": start.started}
