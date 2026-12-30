# usage: from visionset.kernel.domain import BatchScopeRequest, PreviewScope, PreviewUnit
"""Populations that are neither a dataset nor a release, and the tokens that name them.

An ingest attempt, a batch before promotion, a proposed split and an effective export are each
their own scope kind. None is an :class:`~visionset.kernel.domain.AnalyticsScopeKind`, no metric
runs over one, and a preview token never reads as a selection token or the other way round.
"""

from __future__ import annotations

import json
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from visionset.kernel.domain.analytics import decode_token, encode_token
from visionset.kernel.domain.class_selection import ClassSelection
from visionset.kernel.domain.ingest import IngestFailureKind
from visionset.kernel.domain.preprocessing import RecipeSpec
from visionset.kernel.domain.release import SplitFold, SplitRecipe
from visionset.kernel.domain.task import AssetProgress


class PreviewScopeKind(StrEnum):
    """What a preview scope reads."""

    INGEST = "ingest"
    BATCH = "batch"
    SPLIT = "split"
    EXPORT = "export"


class PreviewUnit(StrEnum):
    """What a preview scope counts; no two of these are interchangeable."""

    #: One item an ingest attempt was offered, which may never have become an asset.
    FILE_ENTRY = "file_entry"
    #: One content of the project, however many files or frames showed it.
    ASSET = "asset"
    #: One position of one sequence. A repeated frame is one asset and several of these.
    OCCURRENCE = "occurrence"
    ANNOTATION = "annotation"
    #: One image an export hands its format to write, by source asset and variant.
    DERIVED_SAMPLE = "derived_sample"


#: The units a proposed split has members in.
SplitPreviewUnit = Literal[PreviewUnit.ASSET, PreviewUnit.OCCURRENCE, PreviewUnit.ANNOTATION]


class IngestScopeRequest(BaseModel):
    """The current attempt of one ingest job."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal[PreviewScopeKind.INGEST] = PreviewScopeKind.INGEST
    job_id: UUID


class BatchScopeRequest(BaseModel):
    """One batch as it stands, in any state."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal[PreviewScopeKind.BATCH] = PreviewScopeKind.BATCH
    batch_id: UUID


class SplitScopeRequest(BaseModel):
    """What publishing a dataset under a recipe would cut now."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal[PreviewScopeKind.SPLIT] = PreviewScopeKind.SPLIT
    dataset_id: UUID
    recipe: SplitRecipe
    allow_unreviewed: bool = False


class ExportScopeRequest(BaseModel):
    """What exporting a release would write, for one format and everything that narrows it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal[PreviewScopeKind.EXPORT] = PreviewScopeKind.EXPORT
    release_id: UUID
    format_name: str
    target: str | None = None
    recipe: RecipeSpec | None = None
    class_selection: ClassSelection | None = None

    @model_validator(mode="after")
    def _text_encodes(self) -> ExportScopeRequest:
        # A lone surrogate is a valid str that no digest can be taken of.
        try:
            json.dumps(self.model_dump(mode="json"), ensure_ascii=False).encode("utf-8")
        except UnicodeEncodeError as unencodable:
            raise ValueError("the request holds text that is not valid Unicode") from unencodable
        return self


PreviewScopeRequest = Annotated[
    IngestScopeRequest | BatchScopeRequest | SplitScopeRequest | ExportScopeRequest,
    Field(discriminator="kind"),
]


class PreviewUnitCount(BaseModel):
    """One unit of a scope: a count of its members, or why it has none to give.

    ``count`` is ``None`` exactly when the unit is unavailable, so a zero was always measured.
    An available unit may carry a ``reason`` too, saying what its count leaves out.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit: PreviewUnit
    count: int | None = Field(default=None, ge=0)
    #: Members known to exist that no record names, so they are not in ``count`` or on a page.
    unlisted: int = Field(default=0, ge=0)
    reason: str | None = None

    @property
    def available(self) -> bool:
        return self.count is not None

    @model_validator(mode="after")
    def _unavailable_says_why(self) -> PreviewUnitCount:
        if self.count is None and not self.reason:
            raise ValueError("an unavailable unit needs a reason")
        return self


class PreviewScope(BaseModel):
    """One preview scope: every unit's count, and the token that names its exact members."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    request: PreviewScopeRequest
    project_id: UUID
    #: A digest of what was read and of what decides the population. Never a release's id.
    evidence_revision: str = Field(min_length=1)
    computed_at: datetime
    #: The schema version the labels are judged against; ``None`` when nothing is pinned.
    schema_version: int | None = Field(default=None, ge=1)
    #: One entry per :class:`PreviewUnit`, in its order.
    units: tuple[PreviewUnitCount, ...]
    notes: tuple[str, ...] = ()
    #: ``None`` when the request is too large for a token; ``token_reason`` then says so.
    token: str | None = None
    token_reason: str | None = None

    def unit(self, unit: PreviewUnit) -> PreviewUnitCount:
        return next(one for one in self.units if one.unit is unit)


class FileEntryMember(BaseModel):
    """An entry an ingest attempt reported. It has no id: ``position`` tells namesakes apart."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit: Literal[PreviewUnit.FILE_ENTRY] = PreviewUnit.FILE_ENTRY
    #: Its place in the attempt's report, not in the directory the attempt read.
    position: int = Field(ge=0)
    name: str
    kind: IngestFailureKind
    reason: str


class AssetMember(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    unit: Literal[PreviewUnit.ASSET] = PreviewUnit.ASSET
    asset_id: UUID
    fold: SplitFold | None = None
    #: How far this batch's own job got; ``None`` outside a batch, or before it has jobs.
    progress: AssetProgress | None = None
    #: Whether a person judged it in this batch, and whether that progress is one a promotion
    #: takes. ``None`` where ``progress`` is.
    reviewed: bool | None = None
    promotable: bool | None = None


class OccurrenceMember(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    unit: Literal[PreviewUnit.OCCURRENCE] = PreviewUnit.OCCURRENCE
    occurrence_id: UUID
    asset_id: UUID
    source_id: UUID
    position: int = Field(ge=0)
    fold: SplitFold | None = None


class AnnotationMember(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    unit: Literal[PreviewUnit.ANNOTATION] = PreviewUnit.ANNOTATION
    annotation_id: UUID
    asset_id: UUID
    label_class: str
    fold: SplitFold | None = None


class DerivedSampleMember(BaseModel):
    """One image an export would write. Its bytes do not exist yet, so neither does their hash."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit: Literal[PreviewUnit.DERIVED_SAMPLE] = PreviewUnit.DERIVED_SAMPLE
    asset_id: UUID
    source_content_hash: str
    #: 0 is the source image, resized or not; augmented variants count from 1.
    variant: int = Field(ge=0)
    fold: SplitFold | None = None


PreviewMember = Annotated[
    FileEntryMember | AssetMember | OccurrenceMember | AnnotationMember | DerivedSampleMember,
    Field(discriminator="unit"),
]


class PreviewMemberPage(BaseModel):
    """``total`` counts every member of the unit, whatever the window."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit: PreviewUnit
    items: tuple[PreviewMember, ...]
    total: int = Field(ge=0)


class PreviewTokenPayload(BaseModel):
    """What a preview token carries: the request to answer again, and the revision it saw."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Present in no selection token, which is what tells the two apart.
    preview: Literal[1] = 1
    revision: str = Field(min_length=1)
    request: PreviewScopeRequest


def preview_token(payload: PreviewTokenPayload) -> str:
    return encode_token(payload.model_dump(mode="json"))


def read_preview_token(token: str) -> PreviewTokenPayload | None:
    """The payload of a preview token, or ``None`` for anything else, a selection token included."""
    document = decode_token(token)
    if not isinstance(document, dict) or "preview" not in document:
        return None
    try:
        return PreviewTokenPayload.model_validate(document)
    except ValidationError:
        return None
