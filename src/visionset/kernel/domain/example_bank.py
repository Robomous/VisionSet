# usage: from visionset.kernel.domain import ExampleBank, MAX_BANK_POSITIVES, example_bank_revision
"""The class example bank: the examples a person kept of one class, held by reference.

A bank is keyed by ``(project, schema_version, class)`` and holds the references
of at most ``MAX_BANK_POSITIVES`` positive and ``MAX_BANK_NEGATIVES`` negative
examples, as :mod:`visionset.kernel.domain.example` defines them. It stores keys
and revisions, never an embedding vector, a label's content or a clock reading,
so its revision is a function of what it holds.
"""

from __future__ import annotations

import hashlib
import json
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from visionset.kernel.domain.example import AnnotationExample, ExampleChange

MAX_BANK_POSITIVES: Final = 50
MAX_BANK_NEGATIVES: Final = 50


class BankEmbeddingRef(BaseModel):
    """The embedding of a positive's region at banking time; the vector stays in the store."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    model_id: str
    revision: str
    preprocessing_hash: str


class ExampleBankEntry(BaseModel):
    """One banked example, with the asset content and the embedding it was banked with."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    example: AnnotationExample
    asset_content_hash: str
    embedding: BankEmbeddingRef | None = None


def bank_entry_order(entry: ExampleBankEntry) -> tuple[str, int, str, str]:
    """Source, position, occurrence, then the example's key: a total order within a polarity."""
    _, discriminator = entry.example.key
    example = entry.example
    return str(example.source_id), example.position, str(example.occurrence_id), discriminator


class ExampleBank(BaseModel):
    """The entries of one class bank, each polarity in :func:`bank_entry_order`.

    Frozen by value: a bank read once never changes, whatever is banked after.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_id: UUID
    schema_version: int
    label_class: str
    positives: tuple[ExampleBankEntry, ...]
    negatives: tuple[ExampleBankEntry, ...]
    revision: str


def example_bank_revision(
    project_id: UUID,
    schema_version: int,
    label_class: str,
    positives: tuple[ExampleBankEntry, ...],
    negatives: tuple[ExampleBankEntry, ...],
) -> str:
    """The sha256 hex digest of a bank's scope and of what each entry holds.

    Each entry contributes its key, revision, asset content hash and embedding key.
    Entries are sorted by :func:`bank_entry_order` (source, position, occurrence id,
    then annotation id or negative revision) before hashing, so insertion order
    never shows.
    """

    def entries(held: tuple[ExampleBankEntry, ...]) -> list[list[str]]:
        return [
            [
                str(one.example.source_id),
                str(one.example.occurrence_id),
                str(one.example.annotation_id or ""),
                one.example.revision,
                one.asset_content_hash,
                "" if one.embedding is None else one.embedding.key,
            ]
            for one in sorted(held, key=bank_entry_order)
        ]

    canonical = json.dumps(
        {
            "project_id": str(project_id),
            "schema_version": schema_version,
            "label_class": label_class,
            "positives": entries(positives),
            "negatives": entries(negatives),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ExampleBankCheck(BaseModel):
    """Every banked entry whose evidence moved, in position order; empty when it still stands."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    bank_revision: str
    changes: tuple[ExampleChange, ...]

    @property
    def current(self) -> bool:
        return not self.changes
