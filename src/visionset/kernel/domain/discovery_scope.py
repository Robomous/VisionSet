# usage: from visionset.kernel.domain import DiscoveryScope, ScopedMissingReport
"""Where on-demand missing-object discovery may look, and what a run's answer is bound to.

A scope is one asset, a whole batch, a selection inside a batch, or a published release. It
resolves to units - asset ids and frame occurrences, the units a missing-annotation report
already weighs - and to a :class:`DiscoveryMode`: ``editable`` when the scope is an open batch
whose suggestions a person can act on in place, ``diagnostic`` when it is settled or frozen
work, which is corrected only through a correction batch. Discovery writes nothing in either.

A run is stateless. ``scope_revision`` digests what was read (the scope, its mode, the batch
state, the schema pin, the units, and each asset's labels and review); ``evidence_revision``
digests what was supplied. Equal revisions give an equal report.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from visionset.kernel.domain.batch import BatchState
from visionset.kernel.domain.missing_annotations import (
    AssetReview,
    MissingAnnotationReport,
    MissingEvidence,
    MissingThresholds,
)

MAX_DISCOVERY_UNITS: Final = 10_000
"""Asset ids, and separately occurrence ids, one scope names at most."""


class DiscoveryScopeKind(StrEnum):
    #: One asset of a project, wholly or at the occurrences named.
    ASSET = "asset"
    #: Every member of a batch.
    BATCH = "batch"
    #: Assets and frame occurrences inside one batch.
    SELECTION = "selection"
    #: The members of a published release, as frozen.
    RELEASE = "release"


class DiscoveryMode(StrEnum):
    #: An open batch: a person can label what is found in the batch itself.
    EDITABLE = "editable"
    #: Settled or frozen work: what is found is corrected through a correction batch.
    DIAGNOSTIC = "diagnostic"


DISCOVERY_MODES: Final[Mapping[BatchState, DiscoveryMode | None]] = {
    BatchState.DRAFT: None,
    BatchState.APPROVED: DiscoveryMode.EDITABLE,
    BatchState.IN_ANNOTATION: DiscoveryMode.EDITABLE,
    BatchState.COMPLETED: DiscoveryMode.DIAGNOSTIC,
}
"""What discovery in a batch of each state is; ``None`` refuses it.

A ``draft`` has no schema pin to judge a prediction's class against. Written out for every
state, so a new ``BatchState`` has to be classified rather than inherit an answer.
"""


def _canonical(value: tuple[UUID, ...]) -> tuple[UUID, ...]:
    return tuple(sorted(set(value)))


class DiscoveryScope(BaseModel):
    """Where one discovery run looks. Build one with the class methods.

    Raises:
        ValidationError: a field the kind does not take, or a required one missing.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: DiscoveryScopeKind
    asset_id: UUID | None = None
    batch_id: UUID | None = None
    release_id: UUID | None = None
    asset_ids: tuple[UUID, ...] = Field(default=(), max_length=MAX_DISCOVERY_UNITS)
    occurrence_ids: tuple[UUID, ...] = Field(default=(), max_length=MAX_DISCOVERY_UNITS)

    @field_validator("asset_ids", "occurrence_ids")
    @classmethod
    def _sorted(cls, value: tuple[UUID, ...]) -> tuple[UUID, ...]:
        return _canonical(value)

    @model_validator(mode="after")
    def _shaped(self) -> DiscoveryScope:
        takes = {
            DiscoveryScopeKind.ASSET: {"asset_id", "occurrence_ids"},
            DiscoveryScopeKind.BATCH: {"batch_id"},
            DiscoveryScopeKind.SELECTION: {"batch_id", "asset_ids", "occurrence_ids"},
            DiscoveryScopeKind.RELEASE: {"release_id"},
        }[self.kind]
        needs = {
            DiscoveryScopeKind.ASSET: "asset_id",
            DiscoveryScopeKind.BATCH: "batch_id",
            DiscoveryScopeKind.SELECTION: "batch_id",
            DiscoveryScopeKind.RELEASE: "release_id",
        }[self.kind]
        if getattr(self, needs) is None:
            raise ValueError(f"a {self.kind} scope needs {needs}")
        given = {
            name
            for name in ("asset_id", "batch_id", "release_id", "asset_ids", "occurrence_ids")
            if getattr(self, name) not in (None, ())
        }
        stray = sorted(given - takes)
        if stray:
            raise ValueError(f"a {self.kind} scope takes no {', '.join(stray)}")
        return self

    @classmethod
    def asset(cls, asset_id: UUID, occurrence_ids: Sequence[UUID] = ()) -> DiscoveryScope:
        return cls(
            kind=DiscoveryScopeKind.ASSET, asset_id=asset_id, occurrence_ids=tuple(occurrence_ids)
        )

    @classmethod
    def batch(cls, batch_id: UUID) -> DiscoveryScope:
        return cls(kind=DiscoveryScopeKind.BATCH, batch_id=batch_id)

    @classmethod
    def selection(
        cls,
        batch_id: UUID,
        asset_ids: Sequence[UUID] = (),
        occurrence_ids: Sequence[UUID] = (),
    ) -> DiscoveryScope:
        return cls(
            kind=DiscoveryScopeKind.SELECTION,
            batch_id=batch_id,
            asset_ids=tuple(asset_ids),
            occurrence_ids=tuple(occurrence_ids),
        )

    @classmethod
    def release(cls, release_id: UUID) -> DiscoveryScope:
        return cls(kind=DiscoveryScopeKind.RELEASE, release_id=release_id)


class ScopedMissingReport(BaseModel):
    """A missing-annotation report over one scope, and the revisions it is bound to.

    ``report`` weighs only the evidence naming a unit of the scope; ``outside_scope`` counts the
    predictions, negatives and ignored regions that named any other unit and were not weighed.
    ``schema_version`` is the pin a prediction's class was checked against.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: DiscoveryScope
    mode: DiscoveryMode
    project_id: UUID
    schema_version: int = Field(ge=1)
    scope_revision: str
    evidence_revision: str
    outside_scope: int = Field(ge=0)
    report: MissingAnnotationReport


@dataclass(frozen=True)
class ScopedAsset:
    """What a scope revision reads of one asset: its review and each label's identity."""

    asset_id: UUID
    review: AssetReview
    #: ``(annotation id, annotation revision, provenance, confidence)`` per label.
    labels: tuple[tuple[str, str, str, float | None], ...]


def _sha256(document: object) -> str:
    return hashlib.sha256(
        json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def discovery_scope_revision(
    *,
    scope: DiscoveryScope,
    mode: DiscoveryMode,
    batch_state: BatchState | None,
    schema_version: int,
    frozen_as: str | None,
    assets: Sequence[ScopedAsset],
    occurrences: Mapping[UUID, UUID],
) -> str:
    """The digest of everything a scoped run read; ``frozen_as`` is a release's manifest hash."""
    return _sha256(
        {
            "scope": scope.model_dump(mode="json"),
            "mode": mode.value,
            "batch_state": None if batch_state is None else batch_state.value,
            "schema_version": schema_version,
            "frozen_as": frozen_as,
            "assets": sorted(
                [str(one.asset_id), one.review.value, sorted(list(label) for label in one.labels)]
                for one in assets
            ),
            "occurrences": sorted([str(key), str(value)] for key, value in occurrences.items()),
        }
    )


def discovery_evidence_revision(evidence: MissingEvidence, thresholds: MissingThresholds) -> str:
    """The digest of the supplied evidence and thresholds, independent of input order."""
    return _sha256(
        {"evidence": evidence.digest(), "thresholds": thresholds.model_dump(mode="json")}
    )
