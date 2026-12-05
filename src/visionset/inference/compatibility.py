"""What the schema in force for an asset lets a suggestion or a detection be answered in.

A caller sends the shapes it wants; the server decides whether the schema would
accept them. The request is a claim about the caller's state, never an authority
over it, so a direct call that widens it is refused here rather than answered in
a kind the write path would go on to refuse.

The schemas in force are the project's active version and the version pinned by
every batch that holds the asset: the editor judges work against the pin, and a
batch approved earlier keeps its own.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from visionset.inference.prelabel import shapes_prose
from visionset.kernel.domain import AnnotationSchema, GeometryType
from visionset.kernel.errors import GeometryNotProduced
from visionset.kernel.services import BatchService, SchemaService, WorkspaceService


def schemas_in_force(
    workspace: WorkspaceService, project_id: UUID, asset_id: UUID
) -> Sequence[AnnotationSchema]:
    """The active schema and each version pinned by a batch holding this asset.

    Raises:
        ProjectNotFound: no such project in this workspace.
        SchemaNotFound: the project has no schema, so nothing could be written.
    """
    schemas = SchemaService(workspace)
    active = schemas.get_active(project_id)
    found = {active.version: active}
    for batch in BatchService(workspace).holding(asset_id):
        pinned = batch.schema_version
        if batch.project_id == project_id and pinned is not None and pinned not in found:
            found[pinned] = schemas.get(project_id, pinned)
    return tuple(found.values())


def require_suggestible(
    schemas: Sequence[AnnotationSchema], allowed: Sequence[GeometryType]
) -> None:
    """Refuse a point suggestion in a shape no class of any schema in force admits.

    Raises:
        GeometryNotProduced: ``allowed`` names a shape outside every class.
    """
    admitted = frozenset(
        geometry
        for schema in schemas
        for label_class in schema.classes
        for geometry in label_class.geometries
    )
    outside = frozenset(allowed) - admitted
    if outside:
        raise GeometryNotProduced(
            f"this project's schema admits {shapes_prose(admitted) or 'no shapes'}, and the "
            f"request asks for {shapes_prose(outside)}; send only shapes a class admits"
        )


def require_detectable(
    schemas: Sequence[AnnotationSchema], label_class: str, allowed: Sequence[GeometryType]
) -> None:
    """Refuse a detection for a class no schema in force declares, or in a shape it does not admit.

    Raises:
        GeometryNotProduced: the class is not declared, or ``allowed`` names a
            shape outside that class.
    """
    declared = [
        member for schema in schemas for member in schema.classes if member.name == label_class
    ]
    if not declared:
        raise GeometryNotProduced(
            f"the schema declares no class {label_class!r}; detect only for a class it declares"
        )
    admitted = frozenset(geometry for member in declared for geometry in member.geometries)
    outside = frozenset(allowed) - admitted
    if outside:
        raise GeometryNotProduced(
            f"class {label_class!r} admits {shapes_prose(admitted) or 'no shapes'}, and the "
            f"request asks for {shapes_prose(outside)}; send only shapes the class admits"
        )
