# usage: from visionset.inference import depth_admission_of, estimate_depth, offers_for
"""Depth from a model: the per-checkpoint gate, and the path from an answer to a depth map.

**A family may declare ``depth``; a checkpoint is offered it only on evidence.**
Whether a model's output is metres or a relative depth is a fact about one
checkpoint, not about its architecture: one ``model_type`` ships both. So a
``depth`` offer reaches a connection only when its exact model and revision are a
curated entry whose depth admission is ``admitted`` - every licence axis
permissive and the output declared metric at that revision - and only for a
local connection, which runs the files that revision pins. An endpoint says what
it likes about itself, so an ``http`` connection is never offered depth.

**The answer is a depth map, never an annotation.** :func:`estimate_depth`
attaches it through ``DepthService`` with the model and its revision as the
source, on the asset's own grid: a raster of any other size is refused there
with ``DEPTH_RESOLUTION_MISMATCH``, not resampled.
"""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from visionset.inference.families import offers_of
from visionset.inference.providers import ProviderPool, resident
from visionset.inference.recognition import without_unadmitted_recognition
from visionset.inference.registry import registered
from visionset.kernel.domain import (
    AdmissionState,
    AdmissionVerdict,
    ConnectionType,
    DepthAttachment,
    InferenceConnection,
    NoPrompt,
    PredictionRequest,
    PredictionTarget,
    ServedCapability,
    Task,
    media_type_of,
    require_image,
    strictest,
)
from visionset.kernel.errors import UnsupportedTask
from visionset.kernel.ports import DepthEstimator, Provider
from visionset.kernel.services import (
    DepthService,
    InferenceConnectionService,
    IngestService,
    WorkspaceService,
)


def depth_admission_of(
    connection: InferenceConnection, providers: Mapping[str, Provider] | None = None
) -> AdmissionVerdict:
    """Whether this connection's exact checkpoint may be offered for ``depth``."""
    if connection.connection_type is not ConnectionType.LOCAL:
        return AdmissionVerdict(
            state=AdmissionState.DENIED,
            reason="an endpoint's own account of its output is not evidence that it is metric",
        )
    installed = registered().providers if providers is None else providers
    entries = [
        entry
        for provider in installed.values()
        for entry in provider.curated
        if entry.model_id == connection.model_id
        and entry.model_revision == connection.model_revision
        and entry.family == connection.model_family
        and _offers_depth(provider, entry.family)
    ]
    if not entries:
        return AdmissionVerdict(
            state=AdmissionState.UNREVIEWED,
            reason="only a curated checkpoint declared metric on evidence is offered for depth",
        )
    return strictest(*(entry.depth_admission for entry in entries))


def offers_for(
    connection: InferenceConnection, providers: Mapping[str, Provider] | None = None
) -> tuple[ServedCapability, ...]:
    """What this connection may be asked: its family's offers, less a ``depth`` or
    ``text_recognize`` offer its exact checkpoint is not admitted for."""
    offers = without_unadmitted_recognition(
        connection, offers_of(connection.model_family), providers
    )
    if not any(offer.task is Task.DEPTH for offer in offers):
        return offers
    if depth_admission_of(connection, providers).state is AdmissionState.ADMITTED:
        return offers
    return tuple(offer for offer in offers if offer.task is not Task.DEPTH)


def estimate_depth(
    workspace: WorkspaceService,
    *,
    project_id: UUID,
    asset_id: UUID,
    connection_id: UUID,
    pool: ProviderPool | None = None,
    replace_supplied: bool = False,
) -> DepthAttachment:
    """Ask the connection's model for the asset's depth, and attach it as its depth map.

    The map is recorded as ``estimated``, whatever the caller says. It replaces an
    estimate the asset carried; a measured or imported map is replaced only with
    ``replace_supplied``, and without it the refusal comes before any model runs.
    The result's ``losses`` start with the conversions the adapter reported,
    such as resampling its answer onto the asset's grid.

    Raises:
        InferenceConnectionNotFound: no such connection in this workspace.
        UnsupportedTask: the connection is not offered ``depth`` - its model does
            not answer it, or its exact checkpoint is not admitted for it.
        InferenceConnectionNotSetUp: a local connection whose weights are not here.
        InferenceConnectionNotRunnable: nothing in this build runs that model type.
        LocalInferenceUnavailable: the optional runtime is not installed.
        ProjectNotFound: no such project.
        AssetNotFound: no such asset in that project.
        UnsupportedMedia: the asset is a point cloud.
        DepthNotApplicable: the asset has no pixel size.
        DepthResolutionMismatch: the model answered off the asset's pixel grid.
        DepthWouldReplaceSupplied: the asset carries a measured or imported map
            and ``replace_supplied`` is not set.
    """
    connection = InferenceConnectionService(workspace).get(connection_id)
    if not any(offer.task is Task.DEPTH for offer in offers_for(connection)):
        verdict = depth_admission_of(connection)
        why = (
            "its model does not answer depth"
            if not any(offer.task is Task.DEPTH for offer in offers_of(connection.model_family))
            else f"its checkpoint is not admitted for depth ({verdict.reason})"
        )
        raise UnsupportedTask(
            f"connection {connection.name!r} is not offered depth: {why}; a relative or "
            "inverse depth is never attached as a depth map"
        )
    depths = DepthService(workspace)
    depths.require_estimate_may_replace(project_id, asset_id, replace_supplied=replace_supplied)
    runner = (pool if pool is not None else resident()).get(
        connection, workspace_root=workspace.root
    )
    if not isinstance(runner, DepthEstimator):
        raise UnsupportedTask(
            f"connection {connection.name!r} declares depth but its driver built no depth "
            "estimator for it"
        )
    ingest = IngestService(workspace)
    asset = require_image(ingest.asset(project_id, asset_id))
    with ingest.open_content(asset) as handle:
        content = handle.read()
    request = PredictionRequest(
        targets=(
            PredictionTarget(
                asset_id=asset.id, content=content, media_type=media_type_of(asset.format)
            ),
        ),
        prompt=NoPrompt(),
        task=Task.DEPTH,
    )
    answer = next(iter(runner.estimate_depth(request)), None)
    if answer is None or answer.asset_id != asset.id:
        raise UnsupportedTask(
            f"connection {connection.name!r} answered no depth for asset {asset.id}"
        )
    attached = depths.attach_estimate(
        project_id,
        asset.id,
        answer.depth,
        source=f"{connection.model_id}@{connection.model_revision}",
        replace_supplied=replace_supplied,
    )
    return DepthAttachment(depth=attached.depth, losses=answer.conversions + attached.losses)


def _offers_depth(provider: Provider, family: str) -> bool:
    declared = provider.families.get(family)
    return declared is not None and any(offer.task is Task.DEPTH for offer in declared.offers)
