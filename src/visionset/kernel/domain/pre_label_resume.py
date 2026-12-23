# usage: from visionset.kernel.domain import PreLabelRange, PreLabelFingerprint
"""What makes a pre-label run resumable: a bounded window over a job, and a record of its inputs.

**A range is a window over one job's assets, in the job's own order** — the
batch's ingest order, which ``AnnotationJob.progress`` is read back in. It is
positional rather than a list of ids so that a resumed run names the same window
without repeating it, and it is capped at :data:`MAX_PRE_LABEL_RANGE` so one run
stays a bounded amount of work. Inside the window the entry rule is unchanged:
only untouched assets are collected.

**A fingerprint is what a run was made against**, built the way
:class:`~visionset.kernel.domain.proposals.ProposalOrigin` is: a frozen value
whose assets part is a namespaced UUIDv5 over canonical JSON. A run records it
on its row before its first forward pass. Resuming is still just running again,
and a run that would resume an interrupted one under other inputs — another
schema version, model revision, floor, task, prompt, shape selection, label
policy, replacement or range, or a window whose assets changed — is refused
rather than mixing two runs' answers in one job.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Annotated, Any, Final
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.offers import ModelCapability
from visionset.kernel.domain.prediction import LabelPolicy
from visionset.kernel.domain.schema import GeometryType
from visionset.kernel.errors import InvalidPreLabelRange

MAX_PRE_LABEL_RANGE: Final = 1000
"""The most assets one ranged pre-label run's window may cover."""

PRE_LABEL_RANGE_KEY: Final = "asset_range"
"""The window a run is narrowed to, inside its payload. Absent means the whole job."""

PRE_LABEL_FINGERPRINT_KEY: Final = "fingerprint"
"""The inputs a run recorded, inside its row's ``result``."""

PRE_LABEL_WRITES_KEY: Final = "labels_committed"
"""Whether a run committed label changes, recorded in the same transaction as the labels."""

FINGERPRINT_NAMESPACE: Final = UUID("9dbba099-211b-4d77-896b-e1f397f62975")
"""The UUIDv5 namespace a window's asset digest is derived in. Changing it makes every
recorded fingerprint stale."""


class PreLabelRange(BaseModel):
    """Positions ``start`` to ``start + count - 1`` of a job's assets, in the job's order.

    Raises:
        InvalidPreLabelRange: ``start`` is negative, ``count`` is below one or
            above :data:`MAX_PRE_LABEL_RANGE`. Coded rather than a ``ValueError``,
            so no pydantic wrapper turns it into a validation error.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    start: int
    count: int

    @model_validator(mode="after")
    def _bounded(self) -> PreLabelRange:
        if self.start < 0:
            raise InvalidPreLabelRange(f"a range starts at position 0 or later, not {self.start}")
        if not 1 <= self.count <= MAX_PRE_LABEL_RANGE:
            raise InvalidPreLabelRange(
                f"a range covers 1 to {MAX_PRE_LABEL_RANGE} assets, not {self.count}"
            )
        return self

    @classmethod
    def read(cls, raw: object) -> PreLabelRange | None:
        """The range a payload carries, or ``None`` when it carries none."""
        if not isinstance(raw, Mapping):
            return None
        return cls(start=int(str(raw["start"])), count=int(str(raw["count"])))

    def to_json(self) -> dict[str, JsonValue]:
        return {"start": self.start, "count": self.count}


def assets_in_range(asset_ids: Sequence[UUID], window: PreLabelRange | None) -> tuple[UUID, ...]:
    """The job's assets ``window`` covers, in order; every one when there is no window.

    A window running past the job's last asset ends there.

    Raises:
        InvalidPreLabelRange: the window starts at or after the job's last position.
    """
    if window is None:
        return tuple(asset_ids)
    if window.start >= len(asset_ids):
        raise InvalidPreLabelRange(
            f"the job holds {len(asset_ids)} assets, at positions 0 to {len(asset_ids) - 1}; "
            f"a range starting at {window.start} covers none of them"
        )
    return tuple(asset_ids[window.start : window.start + window.count])


def window_digest(contents: Sequence[tuple[UUID, str]]) -> UUID:
    """The digest of a window's assets and the content each one holds, in order."""
    canonical = json.dumps(
        [[str(asset_id), content_hash] for asset_id, content_hash in contents],
        separators=(",", ":"),
    )
    return uuid5(FINGERPRINT_NAMESPACE, canonical)


class PreLabelFingerprint(BaseModel):
    """Everything a pre-label run's answers depend on, recorded before its first forward pass."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The schema version the job's batch was pinned to.
    schema_version: int = Field(ge=1)
    connection_id: UUID
    #: The connection's model and revision when the run started.
    model_id: str
    model_revision: str
    #: The run-wide floor, resolved.
    minimum_confidence: float = Field(ge=0.0, le=1.0)
    class_minimum_confidence: dict[str, Annotated[float, Field(ge=0.0, le=1.0)]] | None = None
    #: The offers' tasks, prompt kind and shapes as the connection resolved them.
    tasks: tuple[Task, ...]
    prompt: ModelCapability
    geometries: tuple[GeometryType, ...]
    label_policy: LabelPolicy
    replace_model_labels: bool
    asset_range: PreLabelRange | None = None
    #: :func:`window_digest` over the window's assets and their content hashes.
    assets: UUID

    @classmethod
    def read(cls, result: Mapping[str, Any]) -> PreLabelFingerprint | None:
        """The fingerprint a row's ``result`` records; ``None`` when it records none it can read."""
        raw = result.get(PRE_LABEL_FINGERPRINT_KEY)
        if not isinstance(raw, Mapping):
            return None
        try:
            return cls.model_validate(raw)
        except (ValueError, InvalidPreLabelRange):
            return None

    def to_json(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def differences(self, other: PreLabelFingerprint) -> tuple[str, ...]:
        """The inputs on which ``other`` differs from this one; empty when it would resume it."""
        mine, theirs = self.to_json(), other.to_json()
        return tuple(key for key in mine if mine[key] != theirs[key])
