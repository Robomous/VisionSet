# usage: from visionset.kernel.domain import DerivedResultKey, PublishOutcome
"""What identifies an answer kept only to give it sooner, and what storing one came to.

The key names everything the answer was computed from. Two answers with equal keys are the
same answer, so a stored one is never compared against a clock: evidence that moved gives
another key, and the old answer is simply not found.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

_Name = Annotated[str, Field(min_length=1)]


class DerivedResultKey(BaseModel):
    """The full identity of one derived answer.

    ``revisions`` names each piece of evidence read and the digest or id it had, such as
    ``{"evidence": ..., "vectors": ...}``. It must hold everything the answer read that the
    other fields do not cover: what is left out can change without the key changing.
    Given as a mapping or as pairs, and kept as sorted pairs, so the order given does not
    matter and the key cannot be changed through it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    workspace_id: UUID
    project_id: UUID
    subject_kind: _Name
    subject_id: _Name
    revisions: tuple[tuple[_Name, _Name], ...] = Field(min_length=1)
    params_hash: str = Field(pattern=r"\A[0-9a-f]{64}\z")
    algorithm: _Name
    algorithm_version: int = Field(ge=1)
    #: The model's identity including its revision, or null when no model was read.
    model: _Name | None = None

    @field_validator("revisions", mode="before")
    @classmethod
    def _pairs(cls, value: Any) -> Any:
        return tuple(value.items()) if isinstance(value, Mapping) else value

    @field_validator("revisions")
    @classmethod
    def _sorted_and_unique(cls, value: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
        if len({name for name, _ in value}) != len(value):
            raise ValueError("a revision is named once")
        return tuple(sorted(value))

    @property
    def canonical_json(self) -> str:
        """The one spelling of this key: sorted names, no whitespace, revisions as an object."""
        document = {**self.model_dump(mode="json"), "revisions": dict(self.revisions)}
        return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.canonical_json.encode("utf-8")).hexdigest()


class PublishOutcome(StrEnum):
    """What became of an answer offered to a derived-result store. Only ``stored`` kept it."""

    STORED = "stored"
    #: The evidence moved while the answer was computed.
    SUPERSEDED = "superseded"
    #: Larger than one entry, or than the whole budget, may be.
    TOO_LARGE = "too_large"
    #: Busy, full, refused by the file system, or the workspace is gone.
    UNAVAILABLE = "unavailable"


class DerivedResultUsage(BaseModel):
    """How many answers a store holds, the bytes they take on disk, and the most they may."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    entries: int = Field(ge=0)
    bytes: int = Field(ge=0)
    max_bytes: int = Field(gt=0)
