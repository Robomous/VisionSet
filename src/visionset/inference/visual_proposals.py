# usage: from visionset.inference import propose_from_examples
"""Asking a model for more of what a class's reviewed examples show, writing nothing.

The visual-prompt twin of :func:`~visionset.inference.propose`. The prompt is
not words but the positive entries of each class's example bank: regions a
person confirmed, on other images. Each entry is held by reference, so the bank
is read as a snapshot whose evidence must still stand, and an asset is never
prompted with its own examples. The answer is :class:`Proposal` values accepted
through :meth:`~visionset.kernel.services.ProposalService.accept` like any other;
nothing is stored here.

Whether the connection's model takes a visual prompt is judged on what it
declares, before the job, the bank or a runner is touched.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from uuid import UUID

from visionset.inference.prelabel import require_detectable_schema
from visionset.inference.providers import ProviderPool, resident
from visionset.kernel.domain import (
    MAXIMUM_REGION_EXEMPLARS,
    Asset,
    ExampleBankEntry,
    Geometry,
    GeometryType,
    ModelCapability,
    PositiveExampleRef,
    PredictionRequest,
    PredictionTarget,
    Proposal,
    ProposalOrigin,
    RegionExemplar,
    RegionExtraction,
    RegionPrompt,
    media_type_of,
    offers_answering,
    proposal_id,
    region_crop,
    require_image,
    shapes_of,
)
from visionset.kernel.domain.already_labeled import matching_stored_labels
from visionset.kernel.domain.embedding import THREE_DIMENSIONAL_GEOMETRIES
from visionset.kernel.domain.geometry import geometry_intersects_asset
from visionset.kernel.errors import (
    AssetNotInJob,
    EmbeddingInvalid,
    GeometryNotProduced,
    LabelClassNotInSchema,
    UnsupportedPrompt,
)
from visionset.kernel.ports import ModelProvider
from visionset.kernel.services import (
    AnnotationService,
    ExampleBankService,
    InferenceConnectionService,
    IngestService,
    JobService,
    WorkspaceService,
)

_EXACT_REGION = RegionExtraction(context_margin=0.0, min_side=1, square=False)
_NO_PIXEL_GEOMETRIES = THREE_DIMENSIONAL_GEOMETRIES | {GeometryType.CLASSIFICATION_TAG}


@dataclass(frozen=True, slots=True)
class VisualProposalSet:
    """What a model proposed for one image from example regions, and what prompted it."""

    origin: ProposalOrigin
    proposals: tuple[Proposal, ...]
    #: The bank entries the model was shown, in prompt order.
    exemplars: tuple[PositiveExampleRef, ...]
    #: Each asked class's bank revision, as snapshotted.
    bank_revisions: Mapping[str, str] = field(default_factory=dict)
    #: Positives on the asset itself, or on an image of the same content.
    entries_held_out: int = 0
    #: Positives with no pixels to show: a tag, a 3D shape, or an empty mask.
    entries_without_region: int = 0
    #: Positives past each class's even share of :data:`MAXIMUM_REGION_EXEMPLARS`.
    entries_unused: int = 0
    #: Regions whose label names no asked class, or whose shape the class does not take.
    regions_discarded: int = 0
    #: Regions with no overlap with a measured asset.
    regions_out_of_bounds: int = 0
    #: ``ProposalSet.already_labeled``.
    already_labeled: tuple[UUID, ...] = ()


def propose_from_examples(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    asset_id: UUID,
    connection_id: UUID,
    label_classes: Sequence[str],
    minimum_confidence: float = 0.0,
    pool: ProviderPool | None = None,
) -> VisualProposalSet:
    """What the connection's model finds on one asset of a job, prompted by example regions.

    Each class in ``label_classes`` is prompted with the positives of its bank in
    the batch's pinned schema version, in bank order, each class taking an
    even share of :data:`MAXIMUM_REGION_EXEMPLARS`. A region is proposed only under a
    class asked, in a shape it admits; ``confidence`` is the model's own score,
    uncalibrated. Proposal ids derive from the origin, whose ``prompt`` is
    ``visual_prompt``.

    Raises:
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        UnsupportedPrompt: the model declares no ``visual_prompt`` offer, no class or
            more than :data:`MAXIMUM_REGION_EXEMPLARS` classes are asked, or an asked
            class has no positive with a region to show.
        JobNotFound: no such job in this workspace.
        BatchNotInAnnotation: the job's batch is not open for annotation.
        JobFinished: the job is completed.
        AssetNotInJob: the asset is not one the job carries.
        WorkspaceCorrupt: the batch is open but pinned no schema version.
        SchemaHasNoDetectableClass: no class of the pinned schema can be asked.
        LabelClassNotInSchema: an asked class is not in the pinned schema.
        GeometryNotProduced: an asked class admits no shape the model answers in.
        ExampleBankStale: an entry of an asked class's bank no longer stands.
        UnsupportedMedia: the asset is not an image.
    """
    connection = InferenceConnectionService(workspace).get(connection_id)
    resolved = resident() if pool is None else pool
    offers = offers_answering(
        "regions",
        resolved.served(connection, workspace_root=workspace.root).offers,
        connection_name=connection.name,
    )
    asked = tuple(dict.fromkeys(label_classes))
    if not 0 < len(asked) <= MAXIMUM_REGION_EXEMPLARS:
        raise UnsupportedPrompt(
            f"name from 1 to {MAXIMUM_REGION_EXEMPLARS} classes whose examples prompt the "
            f"model, not {len(asked)}"
        )
    quota = MAXIMUM_REGION_EXEMPLARS // len(asked)
    produces = shapes_of(offers)
    tasks = tuple(sorted({offer.task for offer in offers}, key=lambda task: task.value))
    job, batch = JobService(workspace).require_pre_labelable(job_id)
    if asset_id not in job.progress:
        raise AssetNotInJob(f"asset {asset_id} is not in job {job.id}; propose for one it carries")
    schema = require_detectable_schema(workspace, batch, produces, tasks)
    declared = {one.name: one for one in schema.classes}
    admits: dict[str, frozenset[GeometryType]] = {}
    for name in asked:
        if name not in declared:
            raise LabelClassNotInSchema(
                f"class {name!r} is not in schema version {schema.version}; ask for one it declares"
            )
        admits[name] = frozenset(declared[name].geometries) & produces
        if not admits[name]:
            raise GeometryNotProduced(
                f"class {name!r} admits none of the shapes this model answers in; ask for a "
                "class that does"
            )

    ingest = IngestService(workspace)
    asset = require_image(ingest.asset(batch.project_id, asset_id))
    banks = ExampleBankService(workspace)
    chosen: list[tuple[str, ExampleBankEntry, Asset, tuple[float, float, float, float]]] = []
    revisions: dict[str, str] = {}
    held_out = without_region = unused = 0
    for name in asked:
        bank = banks.snapshot(batch.project_id, schema.version, name)
        revisions[name] = bank.revision
        usable = 0
        for entry in bank.positives:
            if entry.example.asset_id == asset.id or entry.asset_content_hash == asset.content_hash:
                held_out += 1
                continue
            geometry = entry.example.geometry
            if geometry is None or geometry.type in _NO_PIXEL_GEOMETRIES:
                without_region += 1
                continue
            if usable == quota:
                unused += 1
                continue
            source = ingest.asset(batch.project_id, entry.example.asset_id)
            box = _box(geometry, source)
            if box is None:
                without_region += 1
                continue
            usable += 1
            chosen.append((name, entry, source, box))
        if not usable:
            raise UnsupportedPrompt(
                f"the bank of {name!r} holds no reviewed example with a region on another "
                "image to show the model; bank one, then ask again"
            )

    exemplars = []
    for name, entry, source, box in chosen:
        assert entry.example.annotation_id is not None
        with ingest.open_content(source) as handle:
            content = handle.read()
        exemplars.append(
            RegionExemplar(
                label=name,
                reference=PositiveExampleRef(
                    occurrence_id=entry.example.occurrence_id,
                    annotation_id=entry.example.annotation_id,
                ),
                content=content,
                media_type=media_type_of(source.format),
                box=box,
            )
        )

    # Built last: every refusal above is answered without loading a model.
    runner = resolved.get(connection, workspace_root=workspace.root)
    if not isinstance(runner, ModelProvider):
        raise UnsupportedPrompt(
            f"connection {connection.name!r} declares visual_prompt but runs no model that "
            "predicts; it cannot be asked with example regions"
        )
    with ingest.open_content(asset) as handle:
        content = handle.read()
    task = tasks[0] if len(tasks) == 1 else None
    request = PredictionRequest(
        targets=(
            PredictionTarget(
                asset_id=asset.id, content=content, media_type=media_type_of(asset.format)
            ),
        ),
        prompt=RegionPrompt(exemplars=tuple(exemplars)),
        minimum_confidence=minimum_confidence,
        task=task,
    )
    answer = next(iter(runner.predict(request)), None)
    origin = ProposalOrigin(
        job_id=job.id,
        asset_id=asset.id,
        content_hash=asset.content_hash,
        schema_version=schema.version,
        connection_id=connection.id,
        model_id=connection.model_id,
        model_revision=connection.model_revision,
        model_ref=(
            answer.model_ref if answer is not None else str(getattr(runner, "model_ref", ""))
        ),
        prompt=ModelCapability.VISUAL_PROMPT,
        task=task,
        runtime=connection.recorded_runtime,
        minimum_confidence=minimum_confidence,
    )
    proposals: dict[UUID, Proposal] = {}
    discarded = out_of_bounds = 0
    for region in answer.regions if answer is not None else ():
        if region.confidence < minimum_confidence:
            continue
        if region.label not in admits or region.geometry.type not in admits[region.label]:
            discarded += 1
            continue
        if not geometry_intersects_asset(region.geometry, width=asset.width, height=asset.height):
            out_of_bounds += 1
            continue
        produced_by = next(
            (offer.task for offer in offers if region.geometry.type in offer.produces), None
        )
        identity = proposal_id(
            origin,
            label_class=region.label,
            confidence=region.confidence,
            geometry=region.geometry,
            task=produced_by,
        )
        proposals.setdefault(
            identity,
            Proposal(
                id=identity,
                label_class=region.label,
                confidence=region.confidence,
                geometry=region.geometry,
                task=produced_by,
                label=region.label,
            ),
        )
    return VisualProposalSet(
        origin=origin,
        proposals=tuple(proposals.values()),
        exemplars=tuple(one.reference for one in exemplars),
        bank_revisions=revisions,
        entries_held_out=held_out,
        entries_without_region=without_region,
        entries_unused=unused,
        regions_discarded=discarded,
        regions_out_of_bounds=out_of_bounds,
        already_labeled=matching_stored_labels(
            proposals.values(), AnnotationService(workspace).for_asset(job.id, asset.id)
        ),
    )


def _box(geometry: Geometry, source: Asset) -> tuple[float, float, float, float] | None:
    if source.modality != "image" or source.width is None or source.height is None:
        return None
    try:
        crop = region_crop(
            geometry, width=source.width, height=source.height, extraction=_EXACT_REGION
        )
    except EmbeddingInvalid:
        return None
    if crop.width <= 0 or crop.height <= 0:
        return None
    return (float(crop.x), float(crop.y), float(crop.width), float(crop.height))
