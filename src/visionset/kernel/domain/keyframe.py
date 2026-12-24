# usage: from visionset.kernel.domain import Keyframe, annotation_revision
"""Keyframes: a judged annotation, read at one frame occurrence of a sequence.

A keyframe is derived, never stored. It points at an annotation that already
exists and says where in the sequence it is read and which content of it was
judged; nothing about it outlives the annotation.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from visionset.kernel.domain.annotation import Annotation
from visionset.kernel.domain.schema import GeometryType


def annotation_revision(annotation: Annotation) -> str:
    """The sha256 hex digest of what a reviewer judged about ``annotation``.

    Covers the class, the schema version, the geometry and the attributes. Left
    out: the id and the asset (identity, not content), and who or what made the
    label - provenance, model reference, confidence, inference record and job -
    because confirming a model's label as it stands does not change what was
    judged.
    """
    canonical = json.dumps(
        {
            "label_class": annotation.label_class,
            "schema_version": annotation.schema_version,
            "geometry": annotation.geometry.model_dump(mode="json"),
            "attributes": annotation.attributes,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def labels_revision(annotations: Iterable[Annotation]) -> str:
    """The sha256 hex digest of one frame's labels, in any order.

    Covers each label's content, who made it, and the proposal it was accepted
    from, which tells an accepted label from an identical one already there. Left
    out: the id, because undoing a delete stores the same label under a new one,
    and the schema version, because a repin restamps an edited label.
    """
    labels = sorted(
        [
            annotation_revision(one.model_copy(update={"schema_version": 0})),
            one.provenance,
            one.model_ref or "",
            repr(one.confidence),
            "" if one.derivation is None else str(one.derivation.proposal_id),
        ]
        for one in annotations
    )
    return hashlib.sha256(json.dumps(labels).encode("utf-8")).hexdigest()


class Keyframe(BaseModel):
    """An annotation at one occurrence of a sequence source, on an asset a person judged.

    "Judged" is what the asset's progress in the job said when the keyframe was read.

    Keyed by ``occurrence_id`` and ``annotation_id``: the same asset at two
    occurrences is two keyframes, each needing its own annotation.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: UUID
    occurrence_id: UUID
    position: int
    asset_id: UUID
    annotation_id: UUID
    label_class: str
    geometry_type: GeometryType
    revision: str
