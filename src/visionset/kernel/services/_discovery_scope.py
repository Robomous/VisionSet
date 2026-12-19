"""Resolve a missing-object discovery scope to its units, mode and schema pin, reading only."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from uuid import UUID

from visionset.kernel.domain import (
    DISCOVERY_MODES,
    Annotation,
    AssetReview,
    BatchState,
    DiscoveryMode,
    DiscoveryScope,
    DiscoveryScopeKind,
    Manifest,
    Release,
)
from visionset.kernel.errors import (
    AssetNotFound,
    AssetNotInBatch,
    BatchNotFound,
    DiscoveryScopeNotReady,
    EmptyDiscoveryScope,
    FrameOccurrenceNotFound,
    ProjectNotFound,
    ReleaseNotFound,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.batch_service import BatchService
from visionset.kernel.services.workspace_service import WorkspaceService


@dataclass(frozen=True)
class FrozenRelease:
    """A release, its manifest and its project, read before the scope is resolved."""

    release: Release
    manifest: Manifest
    project_id: UUID


@dataclass(frozen=True)
class ResolvedScope:
    subject_id: str
    mode: DiscoveryMode
    batch_state: BatchState | None
    schema_version: int
    classes: frozenset[str]
    #: A release's manifest hash; ``None`` for live work.
    frozen_as: str | None
    #: Assets in scope at every occurrence of them.
    whole: frozenset[UUID]
    #: Frame occurrences named on their own, each to its asset.
    occurrences: Mapping[UUID, UUID]
    frames: Mapping[UUID, tuple[int, int]]
    #: A release's frozen labels and reviews; ``None`` for live work, read from the store.
    frozen: tuple[dict[UUID, list[Annotation]], dict[UUID, AssetReview]] | None = None

    @property
    def asset_ids(self) -> list[UUID]:
        return sorted(self.whole | set(self.occurrences.values()))


def resolve_scope(
    workspace: WorkspaceService,
    uow: UnitOfWork,
    project_id: UUID,
    scope: DiscoveryScope,
    frozen: FrozenRelease | None,
) -> ResolvedScope:
    """The scope's units, mode and pin, refusing a scope outside the project or not ready.

    Raises:
        ProjectNotFound: no such project in this workspace.
        AssetNotFound: an asset scope names an asset of no such project.
        FrameOccurrenceNotFound: an occurrence that does not exist, or is not the scoped asset's.
        BatchNotFound: no such batch in this project.
        AssetNotInBatch: a selection names an asset or occurrence its batch does not hold.
        ReleaseNotFound: no such release of this project's dataset.
        DiscoveryScopeNotReady: a draft batch, or an asset scope in a project with no schema.
        EmptyDiscoveryScope: a selection, or a batch, that names no unit.
    """
    project = uow.projects.get(project_id)
    if project is None or project.workspace_id != workspace.workspace_id:
        raise ProjectNotFound(f"no project {project_id} in workspace {workspace.workspace.name!r}")
    if scope.kind is DiscoveryScopeKind.ASSET:
        return _asset(uow, project_id, scope)
    if scope.kind is DiscoveryScopeKind.RELEASE:
        assert frozen is not None
        return _release(project_id, scope, frozen)
    return _batch(workspace, uow, project_id, scope)


def scope_units(
    uow: UnitOfWork, resolved: ResolvedScope, unit_ids: Collection[UUID]
) -> dict[UUID, UUID]:
    """Each named unit the scope holds, to its asset; a unit it does not hold is left out."""
    units: dict[UUID, UUID] = {}
    for unit_id in sorted(unit_ids):
        if unit_id in resolved.whole:
            units[unit_id] = unit_id
        elif unit_id in resolved.occurrences:
            units[unit_id] = resolved.occurrences[unit_id]
        else:
            occurrence = uow.frame_occurrences.get(unit_id)
            if occurrence is not None and occurrence.asset_id in resolved.whole:
                units[unit_id] = occurrence.asset_id
    return units


def _frames(uow: UnitOfWork, asset_ids: Collection[UUID]) -> dict[UUID, tuple[int, int]]:
    found: dict[UUID, tuple[int, int]] = {}
    for asset_id in sorted(asset_ids):
        asset = uow.assets.get(asset_id)
        if asset is not None and asset.width is not None and asset.height is not None:
            found[asset_id] = (asset.width, asset.height)
    return found


def _classes(uow: UnitOfWork, project_id: UUID, version: int | None) -> tuple[int, frozenset[str]]:
    versions = {one.version: one for one in uow.schemas.list(project_id)}
    pinned = max(versions, default=None) if version is None else version
    if pinned is None or pinned not in versions:
        raise DiscoveryScopeNotReady(f"project {project_id} has no schema to discover against")
    return pinned, frozenset(one.name for one in versions[pinned].classes)


def _asset(uow: UnitOfWork, project_id: UUID, scope: DiscoveryScope) -> ResolvedScope:
    assert scope.asset_id is not None
    asset = uow.assets.get(scope.asset_id)
    if asset is None or asset.project_id != project_id:
        raise AssetNotFound(f"no asset {scope.asset_id} in project {project_id}")
    occurrences: dict[UUID, UUID] = {}
    for occurrence_id in scope.occurrence_ids:
        occurrence = uow.frame_occurrences.get(occurrence_id)
        if occurrence is None or occurrence.asset_id != asset.id:
            raise FrameOccurrenceNotFound(
                f"asset {asset.id} has no frame occurrence {occurrence_id}"
            )
        occurrences[occurrence_id] = asset.id
    version, classes = _classes(uow, project_id, None)
    return ResolvedScope(
        subject_id=str(asset.id),
        mode=DiscoveryMode.DIAGNOSTIC,
        batch_state=None,
        schema_version=version,
        classes=classes,
        frozen_as=None,
        whole=frozenset() if occurrences else frozenset({asset.id}),
        occurrences=occurrences,
        frames=_frames(uow, [asset.id]),
    )


def _batch(
    workspace: WorkspaceService, uow: UnitOfWork, project_id: UUID, scope: DiscoveryScope
) -> ResolvedScope:
    assert scope.batch_id is not None
    batch = BatchService(workspace).require_batch(uow, scope.batch_id)
    if batch.project_id != project_id:
        raise BatchNotFound(f"no batch {scope.batch_id} in project {project_id}")
    mode = DISCOVERY_MODES[batch.state]
    if mode is None or batch.schema_version is None:
        raise DiscoveryScopeNotReady(
            f"batch {batch.name!r} is {batch.state} and pins no schema yet; approve it first"
        )
    members = frozenset(batch.asset_ids)
    whole = members
    occurrences: dict[UUID, UUID] = {}
    if scope.kind is DiscoveryScopeKind.SELECTION:
        if not scope.asset_ids and not scope.occurrence_ids:
            raise EmptyDiscoveryScope("the selection names no asset and no frame occurrence")
        stray = [one for one in scope.asset_ids if one not in members]
        if stray:
            raise AssetNotInBatch(f"batch {batch.name!r} does not hold asset {stray[0]}")
        for occurrence_id in scope.occurrence_ids:
            occurrence = uow.frame_occurrences.get(occurrence_id)
            if occurrence is None:
                raise FrameOccurrenceNotFound(f"no frame occurrence {occurrence_id}")
            if occurrence.asset_id not in members:
                raise AssetNotInBatch(
                    f"batch {batch.name!r} does not hold the asset of occurrence {occurrence_id}"
                )
            occurrences[occurrence_id] = occurrence.asset_id
        whole = frozenset(scope.asset_ids)
    if not whole and not occurrences:
        raise EmptyDiscoveryScope(f"batch {batch.name!r} holds no asset")
    version, classes = _classes(uow, project_id, batch.schema_version)
    return ResolvedScope(
        subject_id=str(batch.id),
        mode=mode,
        batch_state=batch.state,
        schema_version=version,
        classes=classes,
        frozen_as=None,
        whole=whole,
        occurrences=occurrences,
        frames=_frames(uow, whole | set(occurrences.values())),
    )


def _release(project_id: UUID, scope: DiscoveryScope, frozen: FrozenRelease) -> ResolvedScope:
    if frozen.project_id != project_id:
        raise ReleaseNotFound(f"no release {scope.release_id} in project {project_id}")
    manifest = frozen.manifest
    consented = (
        frozenset()
        if manifest.unreviewed_consent is None
        else frozenset(manifest.unreviewed_consent.asset_ids)
    )
    labels: dict[UUID, list[Annotation]] = {}
    reviews: dict[UUID, AssetReview] = {}
    frames: dict[UUID, tuple[int, int]] = {}
    for asset in manifest.assets:
        labels[asset.asset_id] = [
            Annotation(
                id=one.id,
                asset_id=asset.asset_id,
                label_class=one.label_class,
                schema_version=one.schema_version,
                geometry=one.geometry,
                attributes=dict(one.attributes),
                provenance=one.provenance,
                model_ref=one.model_ref,
                confidence=one.confidence,
            )
            for one in asset.annotations
        ]
        if asset.asset_id in consented:
            reviews[asset.asset_id] = AssetReview.UNREVIEWED
        elif asset.annotations:
            reviews[asset.asset_id] = AssetReview.LABELED
        else:
            reviews[asset.asset_id] = AssetReview.REVIEWED_EMPTY
        if asset.width is not None and asset.height is not None:
            frames[asset.asset_id] = (asset.width, asset.height)
    if not labels:
        raise EmptyDiscoveryScope(f"release {frozen.release.tag!r} holds no asset")
    return ResolvedScope(
        subject_id=str(frozen.release.id),
        mode=DiscoveryMode.DIAGNOSTIC,
        batch_state=None,
        schema_version=manifest.schema_version,
        classes=frozenset(one.name for one in manifest.classes),
        frozen_as=frozen.release.manifest_hash,
        whole=frozenset(labels),
        occurrences={},
        frames=frames,
        frozen=(labels, reviews),
    )
