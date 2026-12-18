# usage: from visionset.kernel.domain import SimilarityQuery, SimilarityResult, SimilaritySubject
"""Similarity search: the dataset images or regions nearest one that is already embedded, or
nearest a text query.

A query names its subject by reference, an asset or an annotation of the project, never by
bytes: the subject's own current stored vector is the query vector. An asset is compared with
asset vectors and a region with region vectors, never across. The ranking is the exact vector
index's (``vector_index``): cosine in ``[-1, 1]``, higher is closer, ties by asset, annotation,
occurrence and key. Filters narrow the candidates before anything is ranked.

A text subject (:class:`TextSubject`) is encoded by the text side of a paired image/text
encoder (:class:`TextEncoderPair`) into the space of the stored image vectors it searches. Only
an admitted pair whose image side is the stored vectors' model is ever used: incompatible spaces
are never compared. The text is read once and echoed in the result; it is never stored.
"""

from __future__ import annotations

import unicodedata
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from visionset.kernel.domain.admission import AdmissionState
from visionset.kernel.domain.analytics import (
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_LIMIT,
    AnalyticsFilters,
    AnalyticsScopeRef,
)
from visionset.kernel.domain.embedding import EmbeddingModel, EmbeddingSubjectKind
from visionset.kernel.domain.embedding_region import DEFAULT_REGION_EXTRACTION, RegionExtraction
from visionset.kernel.domain.vector_index import VectorHit, VectorMetric
from visionset.kernel.errors import EmbeddingInvalid, TextEncoderUnsupported, TextQueryInvalid

SIMILARITY_DEFAULT_LIMIT: Final = ANALYTICS_DEFAULT_LIMIT
SIMILARITY_MAX_LIMIT: Final = ANALYTICS_MAX_LIMIT
#: The deepest rank a search pages to; a page that reaches it carries no cursor.
SIMILARITY_MAX_DEPTH: Final = 1000
SIMILARITY_SCORE: Final = (
    "cosine of the stored vectors, from -1 to 1; higher is closer, 1 is the same direction"
)
#: The longest text query, in characters, before the encoder's own token window is counted.
TEXT_QUERY_MAX_CHARS: Final = 300
#: The one language text search is evaluated in.
TEXT_QUERY_LANGUAGE: Final = "en"
TEXT_QUERY_LIMITS: Final = (
    "English only: other languages are not refused and not verified; at most "
    f"{TEXT_QUERY_MAX_CHARS} characters and the encoder's token window, never truncated; "
    "no control, format or line-separator characters; read lower-cased, with no prompt template"
)
_REFUSED_CATEGORIES: Final = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})


def checked_text(value: object) -> str:
    """``value`` trimmed, if it is a text query the encoder may read.

    Every character of ``value`` is checked before it is trimmed, so a leading or trailing tab,
    newline or invisible character is refused too, never trimmed away.

    Raises:
        TextQueryInvalid: not a string; holding a control (``Cc``), format (``Cf``: zero-width,
            byte-order and bidirectional marks), line or paragraph separator character or a
            lone surrogate; blank once trimmed; or longer than :data:`TEXT_QUERY_MAX_CHARS`.
    """
    if not isinstance(value, str):
        raise TextQueryInvalid(f"a text query is a string, not {type(value).__name__}")
    for at, char in enumerate(value):
        if unicodedata.category(char) in _REFUSED_CATEGORIES:
            raise TextQueryInvalid(
                f"a text query is plain, visible text on one line; character {at} is "
                f"U+{ord(char):04X}"
            )
    text = value.strip()
    if not text:
        raise TextQueryInvalid("a text query names something to find; it is blank")
    if len(text) > TEXT_QUERY_MAX_CHARS:
        raise TextQueryInvalid(
            f"a text query holds at most {TEXT_QUERY_MAX_CHARS} characters; it holds {len(text)}"
        )
    return text


class SimilaritySubject(BaseModel):
    """What a search is like: one asset, or one annotation's region.

    ``occurrence_id`` is a consistency check on a region: the frame occurrence its annotation
    is observed at now.

    Raises:
        EmbeddingInvalid: both or neither of ``asset_id`` and ``annotation_id``, or an
            ``occurrence_id`` without an annotation.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID | None = None
    annotation_id: UUID | None = None
    occurrence_id: UUID | None = None

    def model_post_init(self, __context: object) -> None:
        if (self.asset_id is None) == (self.annotation_id is None):
            raise EmbeddingInvalid("a search names one asset or one annotation, not both or none")
        if self.occurrence_id is not None and self.annotation_id is None:
            raise EmbeddingInvalid("an occurrence narrows an annotation's region, not an asset")

    @property
    def kind(self) -> EmbeddingSubjectKind:
        if self.asset_id is not None:
            return EmbeddingSubjectKind.ASSET
        return EmbeddingSubjectKind.REGION


class TextSubject(BaseModel):
    """What a text search is like: a description, and the kind of stored vector it ranks.

    Raises:
        TextQueryInvalid: what :func:`checked_text` refuses.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str
    kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET

    @field_validator("text", mode="before")
    @classmethod
    def _checked(cls, value: object) -> str:
        return checked_text(value)


class TextEncoderPair(BaseModel):
    """A paired image/text encoder: its text side, and the image space its text lands in.

    ``text`` keys the text side's own preprocessing; ``image`` is the stored vectors' model it
    is comparable with, and nothing else. Both sides are one checkpoint.

    Raises:
        TextEncoderUnsupported: the two sides name different checkpoints.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: EmbeddingModel
    image: EmbeddingModel
    admission: AdmissionState

    def model_post_init(self, __context: object) -> None:
        if (self.text.model_id, self.text.revision) != (self.image.model_id, self.image.revision):
            raise TextEncoderUnsupported(
                f"a text encoder's two sides are one checkpoint; text "
                f"{self.text.model_id}@{self.text.revision} and image "
                f"{self.image.model_id}@{self.image.revision} are not"
            )


class TextQueryEcho(BaseModel):
    """The text a search was asked with, and the identity of the text side that encoded it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str
    model: EmbeddingModel
    language: str = TEXT_QUERY_LANGUAGE
    limits: str = TEXT_QUERY_LIMITS


class SimilarityQuery(BaseModel):
    """One search: its subject, the scope and filters candidates must pass, and a page.

    ``scope`` is the project's dataset trunk when omitted. ``exclude_self`` drops the subject's
    own asset from an asset search, and the subject's own vector from a region search; a text
    subject has no self. ``extraction`` is the region rule, read only for a region search.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    subject: SimilaritySubject | TextSubject
    scope: AnalyticsScopeRef | None = None
    filters: AnalyticsFilters = AnalyticsFilters()
    exclude_self: bool = True
    extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION
    limit: int = Field(default=SIMILARITY_DEFAULT_LIMIT, ge=1, le=SIMILARITY_MAX_LIMIT)
    cursor: str | None = None

    @classmethod
    def checked(
        cls,
        asset_id: UUID | None = None,
        annotation_id: UUID | None = None,
        occurrence_id: UUID | None = None,
        text: object = None,
        kind: EmbeddingSubjectKind | None = None,
        **fields: Any,
    ) -> SimilarityQuery:
        """A query validated in the order every surface refuses in: its knobs, then its subject.

        A subject is an asset, an annotation, or a ``text`` with the ``kind`` of vector it ranks.

        Raises:
            ValidationError: a knob out of range or of the wrong shape.
            EmbeddingInvalid: what :class:`SimilaritySubject` refuses, a text named beside an
                asset, annotation or occurrence, or a ``kind`` without a text.
            TextQueryInvalid: what :class:`TextSubject` refuses.
        """
        knobs = cls.model_validate({"subject": _ANY_SUBJECT, **fields})
        subject: SimilaritySubject | TextSubject
        if text is not None:
            if asset_id is not None or annotation_id is not None or occurrence_id is not None:
                raise EmbeddingInvalid(
                    "a search names one asset, one annotation or one text, not a text and more"
                )
            subject = TextSubject(text=checked_text(text), kind=kind or EmbeddingSubjectKind.ASSET)
        else:
            if kind is not None:
                raise EmbeddingInvalid(
                    "kind chooses what a text search ranks; an asset or annotation sets its own"
                )
            subject = SimilaritySubject(
                asset_id=asset_id, annotation_id=annotation_id, occurrence_id=occurrence_id
            )
        return knobs.model_copy(update={"subject": subject})

    def params(self, scope: AnalyticsScopeRef, model: EmbeddingModel) -> dict[str, Any]:
        """Everything that shapes the ranking and the pages, ``scope`` as resolved."""
        region = self.subject.kind is EmbeddingSubjectKind.REGION
        return {
            "subject": self.subject.model_dump(mode="json"),
            "scope": scope.model_dump(mode="json"),
            "filters": self.filters.model_dump(mode="json"),
            "exclude_self": self.exclude_self,
            "extraction": self.extraction.model_dump(mode="json") if region else None,
            "model": model.model_dump(mode="json"),
            "limit": self.limit,
        }


_ANY_SUBJECT: Final = SimilaritySubject(asset_id=UUID(int=0))


class SimilarityResult(BaseModel):
    """One page of the candidates nearest the subject, best first.

    ``identity`` and ``version`` name the index that ranked them; ``size`` counts its
    vectors, all current, and ``considered`` those the scope, the filters and ``exclude_self``
    let through. ``evidence_revision`` is the scope's. ``text`` echoes a text query and the
    text side that encoded it, and is null for a search by an asset or a region.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    identity: str
    version: int
    metric: VectorMetric
    score: str = SIMILARITY_SCORE
    model: EmbeddingModel
    extraction: RegionExtraction | None
    subject_kind: EmbeddingSubjectKind
    text: TextQueryEcho | None = None
    scope: AnalyticsScopeRef
    evidence_revision: str
    size: int = Field(ge=0)
    considered: int = Field(ge=0)
    hits: tuple[VectorHit, ...]
    next_cursor: str | None = None
