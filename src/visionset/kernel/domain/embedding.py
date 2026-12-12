# usage: from visionset.kernel.domain import EmbeddingKey, EmbeddingVector, asset_embedding_key
"""Dataset embeddings: one float vector per subject, per model, kept beside the asset.

The decision is "Dataset embeddings are server-side vectors keyed by content" in
``docs/content/architecture/decisions/``. A subject is a whole asset or one region
of it. A vector is a derived value, never a label: it is stored, never edited, and
nothing here can change an annotation.

**The key is the identity.** :func:`asset_embedding_key` and
:func:`region_embedding_key` hash the subject kind, the asset's content hash, for a
region its annotation id, occurrence and geometry, and the model's id, revision and
preprocessing hash, each under :data:`EMBEDDING_KEY_DOMAIN`. Anything that changes
what the model would see changes the key, so a stale vector stops matching rather
than being deleted. The annotation id and the occurrence are in a region's key so
two occurrences of one track never share a vector.

**The stored bytes describe themselves**: the 8-byte magic :data:`EMBEDDING_MAGIC`,
the dimension as a little-endian ``uint32``, then ``dimension`` little-endian
``float32`` values. Equal vectors are equal bytes, so they share one blob.

Pure Python over :mod:`array`, because numpy is not a dependency of the kernel.
"""

from __future__ import annotations

import re
import struct
import sys
from array import array
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from math import isfinite
from typing import Final, NewType
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from visionset.kernel.domain.embedding_region import RegionCrop, RegionExtraction
from visionset.kernel.domain.geometry import Geometry
from visionset.kernel.domain.release import canonical_bytes, sha256_hex
from visionset.kernel.domain.schema import GeometryType
from visionset.kernel.errors import EmbeddingInvalid

EMBEDDING_MAGIC: Final = b"VSEMBED1"

EMBEDDING_KEY_DOMAIN: Final = b"visionset.embedding.v1\x00"

_HEADER: Final = struct.Struct("<8sI")

EMBEDDING_HEADER_SIZE: Final = _HEADER.size

_SAMPLE_SIZE: Final = 4

_BIG_ENDIAN: Final = sys.byteorder == "big"

MAX_EMBEDDING_FIELD_LENGTH: Final = 200

MAX_EMBEDDING_DIMENSION: Final = 16_384

MAX_EMBEDDING_SUBJECTS: Final = 10_000

EMBEDDING_TOLERANCE: Final = 1e-5
"""How far two vectors of one key may differ per component and still be the same embedding.

Used as an absolute and as a relative bound at once, ``|a - b| <= tol + tol * |b|`` (the
rule of ``numpy.isclose``), so vectors are not assumed to be normalised: a component of
magnitude 100 may differ by 1e-3. The absolute term is the repeat-parity bound the
repository's scripts hold a model to. The service itself is exact: a key already stored is
reused, never recomputed and compared.
"""

_PINNED_REVISION: Final = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")

THREE_DIMENSIONAL_GEOMETRIES: Final[frozenset[GeometryType]] = frozenset(
    {GeometryType.POLYLINE_3D, GeometryType.CUBOID_3D}
)

EmbeddingKey = NewType("EmbeddingKey", str)


class EmbeddingSubjectKind(StrEnum):
    ASSET = "asset"
    REGION = "region"


class EmbeddingModel(BaseModel):
    """What produced a vector: a model, the revision of its weights, and how pixels reached it.

    ``revision`` pins the weights: a 40-digit lowercase hex commit or a 64-digit
    lowercase hex SHA-256, never a branch or a tag such as ``main``, which would
    name different weights tomorrow under the same key.

    Raises:
        EmbeddingInvalid: the revision is not a pinned one.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: str = Field(min_length=1, max_length=MAX_EMBEDDING_FIELD_LENGTH)
    revision: str = Field(min_length=1, max_length=MAX_EMBEDDING_FIELD_LENGTH)
    preprocessing_hash: str = Field(min_length=1, max_length=MAX_EMBEDDING_FIELD_LENGTH)

    @field_validator("model_id", "revision", "preprocessing_hash", mode="before")
    @classmethod
    def _stripped(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    def model_post_init(self, __context: object) -> None:
        if _PINNED_REVISION.fullmatch(self.revision) is None:
            raise EmbeddingInvalid(
                f"a model revision is a 40-digit commit or a 64-digit sha256 in lowercase hex, "
                f"not {self.revision!r}"
            )


class EmbeddingSubject(BaseModel):
    """What is asked to be embedded: an asset, or one annotation's region.

    A region names its annotation, and its occurrence when the annotation belongs
    to a track, so the service can key it on both. The geometry and the asset are
    read from the annotation, never supplied.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: EmbeddingSubjectKind
    asset_id: UUID | None = None
    annotation_id: UUID | None = None
    occurrence_id: UUID | None = None

    @classmethod
    def of_asset(cls, asset_id: UUID) -> EmbeddingSubject:
        return cls(kind=EmbeddingSubjectKind.ASSET, asset_id=asset_id)

    @classmethod
    def of_region(cls, annotation_id: UUID, occurrence_id: UUID | None = None) -> EmbeddingSubject:
        return cls(
            kind=EmbeddingSubjectKind.REGION,
            annotation_id=annotation_id,
            occurrence_id=occurrence_id,
        )

    def model_post_init(self, __context: object) -> None:
        if self.kind is EmbeddingSubjectKind.ASSET:
            if self.asset_id is None or self.annotation_id or self.occurrence_id:
                raise EmbeddingInvalid("an asset subject names an asset and nothing else")
        elif self.annotation_id is None or self.asset_id is not None:
            raise EmbeddingInvalid(
                "a region subject names an annotation, and optionally an occurrence"
            )


class _KeyMaterial(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: EmbeddingSubjectKind
    content_hash: str
    annotation_id: UUID | None
    occurrence_id: UUID | None
    geometry_hash: str | None
    model_id: str
    revision: str
    preprocessing_hash: str


def _key(material: _KeyMaterial) -> EmbeddingKey:
    return EmbeddingKey(sha256_hex(EMBEDDING_KEY_DOMAIN + canonical_bytes(material)))


def region_geometry_hash(geometry: Geometry) -> str:
    return sha256_hex(EMBEDDING_KEY_DOMAIN + b"geometry\x00" + canonical_bytes(geometry))


def asset_embedding_key(content_hash: str, model: EmbeddingModel) -> EmbeddingKey:
    return _key(
        _KeyMaterial(
            kind=EmbeddingSubjectKind.ASSET,
            content_hash=content_hash,
            annotation_id=None,
            occurrence_id=None,
            geometry_hash=None,
            **model.model_dump(),
        )
    )


def region_embedding_key(
    content_hash: str,
    annotation_id: UUID,
    occurrence_id: UUID | None,
    geometry: Geometry,
    model: EmbeddingModel,
    extraction: RegionExtraction,
) -> EmbeddingKey:
    """The key of a region: its extraction rule is folded into the model's preprocessing."""
    identity = model.model_dump()
    identity["preprocessing_hash"] = sha256_hex(
        EMBEDDING_KEY_DOMAIN
        + b"region-preprocessing\x00"
        + model.preprocessing_hash.encode()
        + b"\x00"
        + extraction.canonical_hash().encode()
    )
    return _key(
        _KeyMaterial(
            kind=EmbeddingSubjectKind.REGION,
            content_hash=content_hash,
            annotation_id=annotation_id,
            occurrence_id=occurrence_id,
            geometry_hash=region_geometry_hash(geometry),
            **identity,
        )
    )


def embeddings_within_tolerance(
    left: EmbeddingVector, right: EmbeddingVector, *, tolerance: float = EMBEDDING_TOLERANCE
) -> bool:
    """Whether two vectors have one dimension and every component is within ``tolerance``.

    Absolute plus relative to ``right``: ``|a - b| <= tolerance + tolerance * |b|``.
    """
    return left.dimension == right.dimension and all(
        abs(a - b) <= tolerance + tolerance * abs(b)
        for a, b in zip(left.values, right.values, strict=True)
    )


@dataclass(frozen=True, slots=True)
class EmbeddingVector:
    """A validated vector: float32 values, finite, at least one, as many as ``dimension``.

    Construction copies the values, rounds every one to ``float32`` and writes
    negative zero as zero, so two vectors that are equal as stored are equal as
    bytes and the caller's own array is never touched or shared.

    Raises:
        EmbeddingInvalid: no values, more than :data:`MAX_EMBEDDING_DIMENSION`, a
            dimension that is not their count, or a value that is not finite once
            held as ``float32``.
    """

    dimension: int
    values: array[float]

    def __post_init__(self) -> None:
        if isinstance(self.dimension, bool) or not isinstance(self.dimension, int):
            raise EmbeddingInvalid(
                f"an embedding's dimension is an integer, not {self.dimension!r}"
            )
        if not isinstance(self.values, array) or self.values.typecode != "f":
            raise EmbeddingInvalid("an embedding's values are a float32 array")
        if len(self.values) < 1:
            raise EmbeddingInvalid("an embedding holds at least one value")
        if len(self.values) > MAX_EMBEDDING_DIMENSION:
            raise EmbeddingInvalid(
                f"an embedding holds at most {MAX_EMBEDDING_DIMENSION} values; "
                f"got {len(self.values)}"
            )
        if len(self.values) != self.dimension:
            raise EmbeddingInvalid(
                f"an embedding of dimension {self.dimension} holds {len(self.values)} value(s)"
            )
        held = array("f", self.values)
        for at, value in enumerate(held):
            if not isfinite(value):
                raise EmbeddingInvalid(f"value {at} of an embedding is {value!r}; it is finite")
            if value == 0.0:
                held[at] = 0.0
        object.__setattr__(self, "values", held)

    @classmethod
    def of(cls, values: Iterable[float]) -> EmbeddingVector:
        try:
            held = array("f", values)
        except (OverflowError, TypeError, ValueError) as exc:
            raise EmbeddingInvalid(f"an embedding's values are finite numbers: {exc}") from exc
        return cls(dimension=len(held), values=held)

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, EmbeddingVector)
            and self.dimension == other.dimension
            and self.values == other.values
        )

    def __hash__(self) -> int:
        return hash((self.dimension, self.values.tobytes()))


def encode_embedding(vector: EmbeddingVector) -> bytes:
    """The stored bytes of a vector: header, then little-endian ``float32`` values.

    The vector is validated again, because its array can be changed after it was
    built.

    Raises:
        EmbeddingInvalid: the vector no longer holds a valid embedding.
    """
    values = EmbeddingVector(dimension=vector.dimension, values=vector.values).values
    if _BIG_ENDIAN:
        values.byteswap()
    return _HEADER.pack(EMBEDDING_MAGIC, vector.dimension) + values.tobytes()


def decode_embedding(data: bytes) -> EmbeddingVector:
    """The vector stored bytes describe, validated as one built in memory is.

    Raises:
        EmbeddingInvalid: the bytes are shorter than the header, carry another
            magic, hold other than ``dimension`` values, or hold a non-finite one.
    """
    if len(data) < EMBEDDING_HEADER_SIZE:
        raise EmbeddingInvalid(
            f"an embedding starts with a {EMBEDDING_HEADER_SIZE}-byte header; "
            f"got {len(data)} byte(s)"
        )
    magic, dimension = _HEADER.unpack_from(data)
    if magic != EMBEDDING_MAGIC:
        raise EmbeddingInvalid(f"an embedding starts with {EMBEDDING_MAGIC!r}, not {magic!r}")
    expected = dimension * _SAMPLE_SIZE
    held = len(data) - EMBEDDING_HEADER_SIZE
    if held != expected:
        raise EmbeddingInvalid(
            f"an embedding of dimension {dimension} holds {expected} bytes of values, not {held}"
        )
    values = array("f")
    values.frombytes(data[EMBEDDING_HEADER_SIZE:])
    if _BIG_ENDIAN:
        values.byteswap()
    return EmbeddingVector(dimension=dimension, values=values)


class StoredEmbedding(BaseModel):
    """The descriptor of one stored vector; the values are the blob ``content_hash``.

    Identified by ``(key, asset_id)``. Within one project an asset's content hash
    is unique, so two assets share a key only across projects, and each carries
    its own descriptor.
    ``annotation_id`` and ``occurrence_id`` are set only for a region.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    kind: EmbeddingSubjectKind
    asset_id: UUID
    annotation_id: UUID | None = None
    occurrence_id: UUID | None = None
    model_id: str
    revision: str
    preprocessing_hash: str
    dimension: int = Field(ge=1)
    content_hash: str
    created_at: datetime


class EmbeddingStatus(StrEnum):
    COMPUTED = "computed"
    REUSED = "reused"
    EXCLUDED = "excluded"


class EmbeddingExclusion(StrEnum):
    NOT_CONFIRMED = "not_confirmed"
    NO_PIXELS = "no_pixels"


class EmbeddingOutcome(BaseModel):
    """What happened to one requested subject.

    An ``excluded`` subject has no ``key``: it never reached the provider and nothing was
    stored for it. ``reason`` is set only then.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    subject: EmbeddingSubject
    asset_id: UUID
    key: str | None
    status: EmbeddingStatus
    reason: EmbeddingExclusion | None = None


class EmbeddingReport(BaseModel):
    """What a request did, per subject in the order asked, with the counts."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    outcomes: tuple[EmbeddingOutcome, ...]

    @property
    def computed(self) -> int:
        return sum(item.status is EmbeddingStatus.COMPUTED for item in self.outcomes)

    @property
    def reused(self) -> int:
        return sum(item.status is EmbeddingStatus.REUSED for item in self.outcomes)

    @property
    def excluded(self) -> int:
        return sum(item.status is EmbeddingStatus.EXCLUDED for item in self.outcomes)


class EmbeddingListing(BaseModel):
    """A stored vector and whether its key is still the one its subject would get now.

    ``current`` is judged against a model and a region extraction: a vector of another
    model or rule, of an asset or annotation that changed, or of an annotation that is
    gone, is not current. It stays stored either way.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    embedding: StoredEmbedding
    current: bool


@dataclass(frozen=True, slots=True)
class RegionTarget:
    """A region a provider is asked to embed: its key, annotation, geometry and crop.

    ``crop`` is the window of the asset to read, and the mask inside it when the extraction
    masks; a driver applies it and does not derive another.
    """

    key: EmbeddingKey
    annotation_id: UUID
    occurrence_id: UUID | None
    geometry: Geometry
    crop: RegionCrop


@dataclass(frozen=True, slots=True)
class AssetTarget:
    """One asset a provider prepares once, and what it is asked of it.

    ``asset_key`` is ``None`` when only regions of the asset are wanted.
    """

    asset_id: UUID
    content_hash: str
    asset_key: EmbeddingKey | None
    regions: tuple[RegionTarget, ...]


@dataclass(frozen=True, slots=True)
class EmbeddingRequest:
    """A model and the assets to embed, each listed once.

    Answers are in ``expected_keys()`` order: for each asset in turn, the asset's own
    vector when ``asset_key`` is set, then each of its regions.
    """

    model: EmbeddingModel
    assets: tuple[AssetTarget, ...]

    def expected_keys(self) -> tuple[EmbeddingKey, ...]:
        found: list[EmbeddingKey] = []
        for target in self.assets:
            if target.asset_key is not None:
                found.append(target.asset_key)
            found.extend(region.key for region in target.regions)
        return tuple(found)


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    key: EmbeddingKey
    vector: EmbeddingVector
