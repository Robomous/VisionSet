"""Where a project's assets sit in its sequences, read once per source.

The publish path and the dataset's stats both read it here, so what the stats
call a sequence is what a split by sequence cuts.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Literal
from uuid import UUID

from visionset.kernel.domain import (
    ManifestClipFrame,
    ManifestOccurrence,
    ManifestSource,
    SourceKind,
)
from visionset.kernel.ports import UnitOfWork


def clip_frames_of(
    uow: UnitOfWork, project_ids: set[UUID]
) -> dict[UUID, tuple[ManifestClipFrame, ...]]:
    """Every video position each asset of these projects was drawn at, keyed by asset id."""
    found: dict[UUID, list[ManifestClipFrame]] = {}
    for project_id in project_ids:
        for source in uow.sources.list(project_id):
            if source.kind is not SourceKind.VIDEO:
                continue
            for one in uow.frame_occurrences.list(source.id):
                found.setdefault(one.asset_id, []).append(
                    ManifestClipFrame(
                        source_id=source.id, position=one.position, timestamp=one.timestamp
                    )
                )
    return {asset_id: tuple(frames) for asset_id, frames in found.items()}


def manifest_sources_of(
    uow: UnitOfWork, project_id: UUID, held: Collection[UUID]
) -> tuple[ManifestSource, ...]:
    """Each imported sequence of the project, with the occurrences of the ``held`` assets.

    A source none of whose occurrences is held is not listed.
    """
    listed = []
    for source in uow.sources.list(project_id):
        if source.kind is SourceKind.IMAGE_SEQUENCE:
            kind: Literal["image_sequence", "point_cloud_sequence"] = "image_sequence"
        elif source.kind is SourceKind.POINT_CLOUD_SEQUENCE:
            kind = "point_cloud_sequence"
        else:
            continue
        occurrences = tuple(
            ManifestOccurrence(
                position=one.position, timestamp=one.timestamp, asset_id=one.asset_id
            )
            for one in uow.frame_occurrences.list(source.id)
            if one.asset_id in held
        )
        if occurrences:
            listed.append(ManifestSource(source_id=source.id, kind=kind, occurrences=occurrences))
    return tuple(listed)
