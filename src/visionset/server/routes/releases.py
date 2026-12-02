# usage: from visionset.server.routes import releases
"""Releases: freezing a dataset, checking one, and handing it to a format plugin.

Two routers, the ``sources.py`` split — publishing and listing hang off the
dataset, and a release is addressable on its own.

**The manifest download is raw bytes off the blob store**, not
``ReleaseService.manifest()`` re-serialized. A manifest is hash-pinned evidence
and the whole promise is that publishing twice from an unchanged dataset gives
byte-identical documents; parsing one and dumping it again would put this
build's JSON encoder between a client and the bytes the hash is *of*.

**Export is queued, not synchronous**: the caller gets a background-job row to
poll. The refusals a *request* can make are still made on the request, and only
the work moved. See ``export_release``.

The exporter is resolved *here* rather than in the kernel. ``ReleaseService``
takes an ``Exporter`` instance because import-linter forbids the kernel from
importing ``visionset.formats`` at all, so a delivery module is the only place a
name can become an implementation. Reaching it through a dependency rather than
a direct import is what lets a test substitute one.

Handlers are ``def``, not ``async def``, for the reason ``projects.py`` gives.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any, Final
from uuid import UUID

from fastapi import Depends, Query, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse

from visionset.formats.registry import pick
from visionset.jobs.export import JOB_TYPE as export_job_type
from visionset.jobs.export import payload_for as export_payload_for
from visionset.jobs.settings import export_budget
from visionset.kernel.domain import BackgroundJobSpec, ExportTarget, RecipeSpec
from visionset.kernel.ports import Exporter, resolve_target
from visionset.kernel.services import (
    PreprocessingRecipeService,
    QualityService,
    ReleaseService,
    WorkspaceService,
)
from visionset.server.dependencies import (
    DriversDep,
    ExportersDep,
    RunnerDep,
    WorkspaceDep,
    protected_router,
)
from visionset.server.errors import documented
from visionset.server.models import (
    BackgroundJobOut,
    ExportCompatibilityOut,
    QualityReportOut,
    RecipeAssessmentOut,
    RecipeSpecBody,
    ReleaseCreate,
    ReleaseOut,
    ReleasePage,
    ReleaseVerificationOut,
    SplitAssignmentOut,
    SplitReportOut,
)

project_router = protected_router(prefix="/datasets/{dataset_id}/releases", tags=["releases"])
router = protected_router(prefix="/releases", tags=["releases"])

#: A manifest is one JSON document that is already in memory-sized reach, but it
#: is streamed anyway — it names every asset and every label of a fifty-thousand
#: item release, and there is no size at which reading it whole becomes the right
#: answer for a route that only forwards it.
_MANIFEST_RESPONSE: Final[dict[int | str, dict[str, Any]]] = {
    200: {
        "content": {"application/json": {"schema": {}}},
        "description": "The canonical manifest document, byte for byte.",
    }
}

TargetQuery = Annotated[
    str | None,
    Query(description="An export target's name. `GET /export-targets` lists them."),
]

FormatQuery = Annotated[
    str | None,
    Query(description="An installed format's name. `GET /formats` lists them."),
]


@dataclass(frozen=True, slots=True)
class ExportAddress:
    """Which trainer or which format an export is for. Exactly one of the two."""

    target: str | None
    format: str | None


def _address(target: TargetQuery = None, format: FormatQuery = None) -> ExportAddress:
    """The pair, refused as a 422 ``VALIDATION_ERROR`` unless exactly one is given.

    A dependency rather than two loose parameters on each route, so the rule
    between them is stated once and refused in the shape every other malformed
    request answers with — ``loc`` is ``["query"]`` because neither name alone
    is the mistake.
    """
    if (target is None) == (format is None):
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ("query",),
                    "msg": "give exactly one of target and format",
                    "input": {"target": target, "format": format},
                }
            ]
        )
    return ExportAddress(target=target, format=format)


def _optional_address(target: TargetQuery = None, format: FormatQuery = None) -> ExportAddress:
    """The pair, refused as a 422 ``VALIDATION_ERROR`` when both are given; neither is allowed."""
    if target is not None and format is not None:
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ("query",),
                    "msg": "give at most one of target and format",
                    "input": {"target": target, "format": format},
                }
            ]
        )
    return ExportAddress(target=target, format=format)


AddressQuery = Annotated[ExportAddress, Depends(_address)]
OptionalAddressQuery = Annotated[ExportAddress, Depends(_optional_address)]

RecipeQuery = Annotated[
    str | None,
    Query(
        description=(
            "A pre-processing recipe of the release's project, by name. "
            "`GET /projects/{project_id}/preprocessing-recipes` lists them. "
            "Omit to apply no transform."
        )
    ),
]

#: A gate, so it is a query parameter and the route never pre-checks it — the
#: flag goes to the service and the kernel's own refusal carries the code. A
#: third word beside `confirm` and `allow_destructive` because it guards a third
#: thing: not destroying data, not narrowing a contract, but emitting an
#: incomplete copy of something that stays intact.
AllowLossyQuery = Annotated[
    bool,
    Query(description="Required when the format cannot carry everything the release holds."),
]


@project_router.post("", status_code=status.HTTP_201_CREATED, responses=documented(404, 409))
def publish_release(workspace: WorkspaceDep, dataset_id: UUID, body: ReleaseCreate) -> ReleaseOut:
    """Freeze the trunk as it stands into an immutable, named snapshot.

    What is frozen is the content: every member asset, every annotation on it as
    it was, and the schema version those labels were judged against. Deleting an
    annotation afterwards cannot reach backwards into a published release.

    Publishing twice from an unchanged dataset produces byte-identical manifests
    and therefore the same `manifest_hash`, because nothing time-, machine- or
    identity-specific goes inside the document. The tag, the timestamp and the
    build live on the release row instead.

    `split` is stored as a recipe, not materialized. `GET
    /releases/{release_id}/assignment` cuts the folds on demand, deterministically
    and from the frozen asset set. Fractions must sum to 1.0.

    Tags are unique per dataset and **case-sensitive**, like a git tag: `v1.0` and
    `V1.0` are two releases, and reusing one is 409 `RELEASE_TAG_TAKEN`; a blank
    tag is 422 `INVALID_NAME`. A dataset
    with no assets is 409 `EMPTY_RELEASE`; zero *annotations* is fine, since
    unlabeled images are legitimate training data. A split with `group_by: "sequence"`
    is 409 `SEQUENCE_SPLIT_REFUSED` when no asset sits in a sequence or its blocks
    leave a requested fold empty. A project with no schema is 404
    `SCHEMA_NOT_FOUND`, because there is no version to pin, and an unknown dataset
    is 404 `DATASET_NOT_FOUND`.

    One refusal is about the labels rather than about the request: an annotation
    carrying a coordinate canonical JSON cannot express — a NaN or an infinity —
    is 409 `UNSERIALIZABLE_MANIFEST`, and the message names it. Nothing is
    published, because writing that value as `null` would lose it silently and
    writing it as `NaN` would produce a manifest no other tool can read. The
    remedy is to correct the annotation and publish again.

    An open batch (any batch of the project that is not `completed`) that has saved work -
    an edit, a confirmation, a skip, a deletion, a track change or a model's proposal - on an
    asset the dataset holds is 409 `RELEASE_HAS_UNREVIEWED_WORK`, with the batches (at most 20,
    each with at most 20 asset ids) and the exact `batch_total` and `asset_total` in `detail`:
    the release would freeze labels nobody has reviewed. Finish and promote the batch, or send
    `allow_unreviewed: true` to snapshot that work as it stands. Draft, approved and untouched
    batches, and completed ones, never block. Finishing the batch lifts the guard even when a
    model proposal was skipped first; those labels then stay in the trunk as they stand.

    Whatever `allow_unreviewed` says, such a batch is 409 `RELEASE_HAS_DELETED_LABELS`, with
    the same `detail`, when it holds a member that carried a label when its job began and
    carries none now: the release would ship that asset as a negative nobody reviewed.
    Finish the batch to confirm the deletion, label the asset again, or remove it from the
    dataset. An asset that began with no labels is never refused this way.

    The active schema must also describe every annotation the release would
    freeze. Otherwise publishing is 409
    `RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA`, with per-class blockers in `detail`.
    Reconcile those annotations or restore a compatible active schema, then
    publish again.

    Every asset carrying a 3D label must have a calibration — its own, else its
    source's — which the release embeds beside it. Without one publishing is
    409 `CALIBRATION_MISSING`, and with one measured at another size than the
    asset it is 422 `CALIBRATION_RESOLUTION_MISMATCH`. A release with no 3D
    label embeds no calibration and is written as manifest version 3.

    A track observing an annotation the release copies is listed with those
    observations only, in source position order, and makes the release a
    manifest version 7. A release no track observes omits `tracks`.

    A release holding an asset of an image-sequence source lists that source
    with every occurrence whose asset it holds, as `sources`, and is a manifest
    version 9; so is one whose observed timing is unknown (`null`, not `0`).
    A point-cloud sequence is listed the same way with `kind`
    `point_cloud_sequence`, and makes the release a manifest version 11, as a
    track on a scan does. A release holding no sequenced asset omits `sources`.
    """
    release = ReleaseService(workspace).publish(
        dataset_id,
        body.tag,
        split=None if body.split is None else body.split.to_domain(),
        allow_unreviewed=body.allow_unreviewed,
    )
    return ReleaseOut.of(release)


@project_router.get("", responses=documented(404))
def list_releases(workspace: WorkspaceDep, dataset_id: UUID) -> ReleasePage:
    """Every release of that dataset, oldest first."""
    found = ReleaseService(workspace).list(dataset_id)
    return ReleasePage(items=[ReleaseOut.of(release) for release in found], total=len(found))


@router.get("/{release_id}", responses=documented(404))
def get_release(workspace: WorkspaceDep, release_id: UUID) -> ReleaseOut:
    """The release with that id.

    `schema_version`, `asset_count` and `annotation_count` are a read cache of
    facts that also live inside the manifest, kept out here so listing a
    dataset's releases does not open a blob per row. `verify` is what cross-checks
    them.
    """
    return ReleaseOut.of(ReleaseService(workspace).get(release_id))


@router.get(
    "/{release_id}/manifest",
    response_class=StreamingResponse,
    response_model=None,
    responses={**documented(404), **_MANIFEST_RESPONSE},
)
def get_release_manifest(workspace: WorkspaceDep, release_id: UUID) -> StreamingResponse:
    """The frozen document itself, byte for byte.

    Streamed straight off the blob store rather than parsed and re-serialized, so
    what arrives hashes to `manifest_hash` — which is the point of a hash-pinned
    artifact and would not survive a round trip through this build's JSON encoder.

    Cached forever and never revalidated: the document is named by its own digest,
    so these bytes cannot change. The `ETag` is that digest.
    """
    releases = ReleaseService(workspace)
    release = releases.get(release_id)
    return StreamingResponse(
        releases.open_manifest(release),
        media_type="application/json",
        headers={
            "ETag": f'"{release.manifest_hash}"',
            "Cache-Control": "public, max-age=31536000, immutable",
        },
    )


@router.get("/{release_id}/verify", responses=documented(404))
def verify_release(workspace: WorkspaceDep, release_id: UUID) -> ReleaseVerificationOut:
    """Re-read and re-hash everything this release names.

    A report rather than a verdict, because "is this still intact?" has more than
    two useful answers and somebody looking at a damaged workspace needs the list.
    `missing` and `corrupt` are never merged: a blob that is gone was deleted out
    from under us, while one whose bytes no longer hash to its own name was
    altered in place, and the remedies differ.

    `manifest_intact` is settled first. When it is false, `checked` is zero and
    every list is empty — an altered document is not an inventory worth walking.

    `cache_mismatches` is where the release row disagrees with the document it
    names. Anything in it is a bug in this build rather than damage.

    A GET because it changes nothing, but it is not free: it reads every blob the
    release names.
    """
    return ReleaseVerificationOut.of(ReleaseService(workspace).verify(release_id))


@router.get("/{release_id}/assignment", responses=documented(404))
def get_release_assignment(workspace: WorkspaceDep, release_id: UUID) -> SplitAssignmentOut:
    """Materialize the release's split recipe into train/val/test folds.

    Computed from the frozen manifest, never from the dataset as it stands today —
    reading live membership would let a curator change a published release's folds
    by editing the trunk afterwards.

    Deterministic, and keyed on each asset's *content hash* rather than its id, so
    identical bytes land in the same fold and cannot straddle a train/test
    boundary, and, when the recipe groups, identical bytes under two group labels
    join the two groups. The recipe is the manifest's own where the manifest
    carries one, so editing the release row cannot move a fold. Nothing is
    stored; asking twice gives the same answer.

    A release published without a recipe is 404 `NO_SPLIT_RECIPE`. That is not a
    defect in the release: no recipe means one undivided set, and answering
    all-train would be indistinguishable from a real recipe that said so. An
    unknown release is the other 404, `RELEASE_NOT_FOUND` — the code is what
    tells "there is no such release" from "that release divides into one fold".
    """
    return SplitAssignmentOut.of(ReleaseService(workspace).assignment(release_id))


@router.get("/{release_id}/split-report", responses=documented(404))
def get_release_split_report(workspace: WorkspaceDep, release_id: UUID) -> SplitReportOut:
    """Say what the release's split recipe cut, per fold, without listing any asset.

    Each of `train`, `val` and `test` reports its `assets`, its `units` (the
    groups and duplicate sets the recipe cut, which the requested fractions
    apply to), its `groups` (distinct group labels or sequence blocks, zero without grouping), its
    `annotations` per class name and the `requested` and `actual` fraction of
    assets. `actual` differs from `requested` whenever units are unequal in size.

    `warnings` are stable `code`s with a message, and never refuse anything:
    `too_few_units` and an `empty_fold`, a grouped recipe with `no_group_labels`
    or `partial_group_labels`, `labels_bridged` or `duplicates_merged` by
    identical bytes, a `class_missing_from_fold`, and under a sequence split
    `no_sequences`, `unsequenced_assets`, `blocks_bridged` or
    `sequence_boundaries`. The vocabulary is open, so
    a client must tolerate a code it does not know.

    Computed from the frozen manifest, over the same units as `assignment`.
    Near-duplicates, and correlated assets nobody declared a group for, cannot be
    detected and are not reported.

    A release published without a recipe is 404 `NO_SPLIT_RECIPE`; an unknown
    release is 404 `RELEASE_NOT_FOUND`.
    """
    return SplitReportOut.of(ReleaseService(workspace).split_report(release_id))


@router.get("/{release_id}/quality", responses=documented(404, 409))
def get_release_quality(
    workspace: WorkspaceDep,
    exporters: ExportersDep,
    release_id: UUID,
    address: OptionalAddressQuery,
) -> QualityReportOut:
    """The quality report for this frozen release, and for one export context when named.

    `target` or `format` (at most one, both is 422) makes it a `target` report with the known export
    loss. It re-reads every blob and never changes the release; its review-state findings read
    current batch records. An unknown release is 404 `RELEASE_NOT_FOUND`, an unknown format or
    target 404 `EXPORT_FORMAT_NOT_FOUND` or `EXPORT_TARGET_NOT_FOUND`.
    Codes and limits are in the quality report guide (`docs/content/quality.md`).
    """
    exporter = None
    target = None
    if address.target is not None or address.format is not None:
        exporter, target = _addressed(exporters, address)
    return QualityReportOut.of(
        QualityService(workspace).assess_release(release_id, exporter=exporter, target=target)
    )


@router.get("/{release_id}/export-compatibility", responses=documented(404, 409))
def check_export(
    workspace: WorkspaceDep,
    exporters: ExportersDep,
    drivers: DriversDep,
    release_id: UUID,
    address: AddressQuery,
    recipe: RecipeQuery = None,
) -> ExportCompatibilityOut:
    """Say what the named target or format would drop from this release, without writing anything.

    The pre-flight for `POST /releases/{release_id}/export`: same release, same
    address, same recipe, same document the export refuses with and writes into
    its own output. A client showing a consent dialog asks this first; one that
    would rather find out by being refused does not have to.

    `recipe` names a pre-processing recipe of the release's project, and the
    answer then includes whether that recipe can run over this release: a
    recipe that augments against a release published without a split is 409
    `AUGMENTATION_REQUIRES_SPLIT`, a step that cannot move a geometry the
    export would carry is 409 `PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY`, a step
    the target's task or the registry cannot vouch for over a label the export
    would carry is answered with `refusal` (below; `POST .../recipe-assessment`
    lists every offending step, class and geometry), and a step needing a source size
    the manifest never recorded, or any recipe on an export that writes scans,
    is 409 `EXPORT_SOURCE_UNREADABLE`, and a recipe export over the export budget
    (files or estimated size) is 409 `EXPORT_BUDGET_EXCEEDED`. An unknown recipe is 404
    `PREPROCESSING_RECIPE_NOT_FOUND`, and a step kind no installed driver
    applies is 500 `PREPROCESSING_DRIVER_NOT_FOUND`. A `fill` or `center_crop` resize is the
    one step that loses labels, and the report counts it: a label it cuts away
    is dropped and one it cuts down is degraded, and either needs
    `allow_lossy`.

    Exactly one of `target` and `format`. A target narrows its format to the
    geometries its trainer has a task for, so a report for `target=yolov10`
    can say `dropped` where one for `format=ultralytics` says `supported`;
    `target` on the report says which question it answers. An unknown target is
    404 `EXPORT_TARGET_NOT_FOUND`, an unknown format 404 `EXPORT_FORMAT_NOT_FOUND`,
    an unknown release 404 `RELEASE_NOT_FOUND`. A target two installed formats
    both declare is 500 `EXPORT_TARGET_CONFLICT`, a mis-set export budget variable
    is 500 `EXPORT_BUDGET_INVALID`, and a release whose manifest
    blob is gone is 500 `WORKSPACE_CORRUPT`; neither is something the request
    can fix.

    `compatible` is the release verdict. It is not the same question as the
    format's `lossy` flag, which `GET /formats` publishes: that is the format's
    blanket statement about everything a capability list cannot see, while this
    is about the labels *this* release actually holds. `consent_required` is the
    one answer to "will export refuse without `allow_lossy=true`": it is true
    when the release is not `compatible`, when `uncarried` names what its
    labels hold that a lossy format does not write (attributes, confidence,
    provenance, tracks, ...), or when a lossy format does not say what it loses.
    `refusal` is set, and `consent_required` false, when the export would write
    none of the release's labels, or the recipe has a step the target's task
    cannot serve: export refuses those with the same sentence, 409
    `EXPORT_SOURCE_UNREADABLE` or `AUGMENTATION_INCOMPATIBLE`, whatever the
    consent.

    A GET because it writes nothing and answers the same thing every time — a
    release is immutable, so this response is as stable as the release is.
    """
    exporter, target = _addressed(exporters, address)
    spec = _recipe_spec(workspace, release_id, recipe)
    return ExportCompatibilityOut.of(
        ReleaseService(workspace, export_budget()).check_export(
            release_id, exporter, target=target, recipe=spec, drivers=drivers
        )
    )


@router.post("/{release_id}/recipe-assessment", responses=documented(404))
def assess_recipe(
    workspace: WorkspaceDep,
    exporters: ExportersDep,
    drivers: DriversDep,
    release_id: UUID,
    address: AddressQuery,
    body: RecipeSpecBody,
) -> RecipeAssessmentOut:
    """Say what a draft recipe would do to this release, for one target or format.

    The body is the spec itself, saved or not, in the shape a recipe is stored
    with. The answer is every verdict the recipe receives over what the export
    would carry — per step, class, geometry and modality, with reasons — and
    then either the files an export of it would write (the images the format
    reads, augmented variants, each fold's images, and the labels a `fill` or
    `center_crop` resize cuts away or down) or the refusal that export would
    answer with instead, as its error `code` and `message`. The format is run
    over what the export would hand it, into a scratch directory removed
    afterwards, so a format that leaves an image out is counted without it,
    and a layout the format refuses is reported as the export job would fail.

    `estimated_bytes` in the counts is an estimate and not a count: the
    recorded sizes of the source blobs summed over the files written, null
    when one is missing. An export of more files, or an estimated size, than
    the export budget allows is a refusal with code `EXPORT_BUDGET_EXCEEDED`.

    A recipe problem is never an error status here. `refusal` is set exactly
    when an export of the same spec, with `allow_lossy=true`, would refuse it,
    and carries that refusal's code and message. Consent is not judged: an
    export without `allow_lossy` of a lossy format, or through a cropping
    resize, is refused for the loss before the recipe, and
    `GET /releases/{release_id}/export-compatibility` is that answer.

    Exactly one of `target` and `format`, as for export; both or neither is a
    422 `VALIDATION_ERROR`, and so is a spec that breaks the recipe grammar.
    An unknown release is 404 `RELEASE_NOT_FOUND`, an unknown target 404
    `EXPORT_TARGET_NOT_FOUND` and an unknown format 404
    `EXPORT_FORMAT_NOT_FOUND`. A target two installed formats both declare is
    500 `EXPORT_TARGET_CONFLICT`, a mis-set export budget variable is 500
    `EXPORT_BUDGET_INVALID`, and a release whose manifest blob is gone
    is 500 `WORKSPACE_CORRUPT`.

    A POST because a draft is a body and not a stored name; it writes nothing
    and answers the same thing every time for the same spec.
    """
    exporter, target = _addressed(exporters, address)
    return RecipeAssessmentOut.of(
        ReleaseService(workspace, export_budget()).assess_recipe(
            release_id, exporter, body.to_domain(), target=target, drivers=drivers
        )
    )


def _recipe_spec(
    workspace: WorkspaceService, release_id: UUID, name: str | None
) -> RecipeSpec | None:
    """The stored recipe's spec, resolved through the release's own project.

    Raises:
        ReleaseNotFound: no such release in this workspace.
        PreprocessingRecipeNotFound: the release's project has no recipe of
            that name.
    """
    if name is None:
        return None
    return PreprocessingRecipeService(workspace).for_release(release_id, name).spec


def _addressed(
    exporters: dict[str, Exporter], address: ExportAddress
) -> tuple[Exporter, ExportTarget | None]:
    """The exporter an address names, and the target when it named one.

    Through ``pick`` and ``resolve_target`` rather than by indexing: a
    ``KeyError`` is outside the ``VisionSetError`` tree and would answer 500 to
    a caller who mistyped a name.

    Raises:
        ExportFormatNotFound: ``format`` names nothing installed.
        ExportTargetNotFound: ``target`` names nothing any installed format declares.
        ExportTargetConflict: two installed formats declare ``target``.
    """
    if address.target is not None:
        return resolve_target(exporters, address.target)
    assert address.format is not None
    return pick(exporters, address.format)[0], None


@router.post(
    "/{release_id}/export",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404, 409),
)
def export_release(
    workspace: WorkspaceDep,
    exporters: ExportersDep,
    drivers: DriversDep,
    runner: RunnerDep,
    response: Response,
    release_id: UUID,
    address: AddressQuery,
    allow_lossy: AllowLossyQuery = False,
    recipe: RecipeQuery = None,
) -> BackgroundJobOut:
    """Queue the release for writing, and answer at once with the job to poll.

    **202, not 200, and this is a breaking change to this one endpoint.** It used
    to block until the exporter finished and answer with the archive. A real
    exporter walks every asset in a release and copies its bytes, which is
    minutes of work behind a request that has no way to report progress and every
    proxy's timeout in front of it. So this now follows the launch-and-poll
    contract the ingest routes have always used: poll
    `GET /background-jobs/{id}` — the `Location` header names it — until `state`
    is `succeeded`, then `GET /background-jobs/{id}/artifact` for the archive.

    **Exactly one of `target` and `format`.** A target is the model the
    release will train — `GET /export-targets` lists them — and resolves to
    the format that writes for it; a format addresses no trainer. Both or
    neither is a 422 `VALIDATION_ERROR`. An export addressed to a target
    carries only the geometries its trainer has a task for, and the report it
    writes names the target.

    **Everything a caller can be told now is still told now.** Which targets
    and formats exist is a property of this deployment, and an unknown name is
    404 `EXPORT_TARGET_NOT_FOUND` or 404 `EXPORT_FORMAT_NOT_FOUND` on this
    request. A format that cannot carry everything the release holds is 409
    `LOSSY_EXPORT_NOT_CONSENTED` on this request too, and retrying is the
    identical call plus `allow_lossy=true`. One that would write none of the
    release's labels is 409 `EXPORT_SOURCE_UNREADABLE` whatever `allow_lossy`
    says, naming what a target or format must carry instead. An unknown release is 404
    `RELEASE_NOT_FOUND`. None of these creates a job, so a caller holding a
    job id holds one that will run. A target two installed formats both
    declare is 500 `EXPORT_TARGET_CONFLICT`, a mis-set export budget variable is
    500 `EXPORT_BUDGET_INVALID`, and a release whose manifest blob
    is gone is 500 `WORKSPACE_CORRUPT`.

    **`recipe` applies a pre-processing recipe of the release's project**, by
    name, and the job carries the recipe as it stood when this request was
    made: editing or deleting the recipe afterwards changes nothing about the
    export. Whether the recipe can run is answered now, like consent — 409
    `AUGMENTATION_REQUIRES_SPLIT` for an augmenting recipe over a release
    published without a split, 409 `PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY`
    for a step that cannot move a geometry the export would carry, 409
    `AUGMENTATION_INCOMPATIBLE` for a step the target's task or the registry
    cannot vouch for over a label the export would carry, 409
    `EXPORT_SOURCE_UNREADABLE` for a step needing a source size the manifest
    never recorded or for any recipe on an export that writes scans, 409
    `EXPORT_BUDGET_EXCEEDED` for a recipe export over the export budget, 404
    `PREPROCESSING_RECIPE_NOT_FOUND` for a name the project does not have, and
    500 `PREPROCESSING_DRIVER_NOT_FOUND` for a step kind no installed driver
    applies. The
    report written into the output records the recipe, its hash, and which
    written file came from which asset.

    A POST because it does work and writes files, though it changes nothing a
    later read can see: the release is immutable, and re-exporting overwrites the
    previous archive.
    """
    exporter, target = _addressed(exporters, address)
    spec = _recipe_spec(workspace, release_id, recipe)
    # Synchronously, before the job exists: a refusal a request can make is a
    # refusal the request makes. Discovering the consent gate in a
    # worker would put a 409 on a row somebody has to go and read. The worker
    # checks again; that one is the guarantee, this one is the answer.
    ReleaseService(workspace, export_budget()).require_export_consent(
        release_id,
        exporter,
        allow_lossy=allow_lossy,
        target=target,
        recipe=spec,
        drivers=None if spec is None else drivers,
    )
    job = workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=export_job_type,
            payload=export_payload_for(
                release_id,
                exporter.format_name,
                target=None if target is None else target.name,
                allow_lossy=allow_lossy,
                recipe=None if spec is None else (recipe, spec),
            ),
            idempotent=True,
        )
    )
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{job.id}"
    return BackgroundJobOut.of(job)
