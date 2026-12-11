"""The immutable description of one model artifact: what it is, byte for byte.

One shape covers a Hugging Face checkpoint and an ONNX conversion of one. A
manifest pins its identity so that nothing in it can move, lists every file with
its size and SHA-256, names the questions it has been verified to answer and the
runtimes it was verified on, and carries the admission evidence its verdict is
derived from.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Hashable, Iterable
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from visionset.kernel.domain.admission import AdmissionEvidence, AdmissionVerdict, admission_verdict
from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.inference import COMMIT_PATTERN, MOVING_REVISIONS
from visionset.kernel.domain.offers import ModelCapability, require_recognition_pairing

SHA256_PATTERN: Final = re.compile(r"[0-9a-f]{64}")
"""Matched with ``fullmatch``, so a trailing newline is not a digest."""

ARTIFACT_SUFFIXES: Final = frozenset({".safetensors", ".onnx", ".json", ".txt", ".model"})
"""What a manifest may list: weights in a format that loads no code, and data files.

Everything :data:`visionset.inference.checkpoints.NOT_FETCHED` refuses to fetch is
outside this set, and so is anything executable; a manifest cannot make a file
acceptable that the downloader would not fetch.
"""

_ONNX_DIGEST_PREFIX: Final = 12


class ArtifactKind(StrEnum):
    #: A checkpoint run by a local driver, read from the Hugging Face cache.
    CHECKPOINT = "checkpoint"
    #: An ONNX conversion of a checkpoint, run by ONNX Runtime.
    ONNX = "onnx"


class ArtifactFile(BaseModel):
    """One file of an artifact, by the bytes it must hash to."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Relative to the artifact's root, ``/``-separated.
    path: str
    size: int = Field(gt=0)
    sha256: str

    @field_validator("path")
    @classmethod
    def _is_a_listed_kind_inside_the_root(cls, value: str) -> str:
        value = unicodedata.normalize("NFC", value)
        if (
            not value
            or value != str(PurePosixPath(value))
            or value.startswith("/")
            or ".." in PurePosixPath(value).parts
            or any(char in "\\:" or unicodedata.category(char).startswith("C") for char in value)
        ):
            raise ValueError(
                f"a file path is a normalised path relative to the artifact root, not {value!r}"
            )
        if PurePosixPath(value).suffix.lower() not in ARTIFACT_SUFFIXES:
            raise ValueError(
                f"{value!r} is not a kind of file a manifest may list: weights are "
                f"safetensors or onnx, and nothing executable is listed "
                f"(accepted: {', '.join(sorted(ARTIFACT_SUFFIXES))})"
            )
        return value

    @field_validator("sha256")
    @classmethod
    def _is_a_whole_digest(cls, value: str) -> str:
        if not SHA256_PATTERN.fullmatch(value):
            raise ValueError("sha256 is 64 lower-case hexadecimal characters")
        return value


def _commit(value: str, field: str) -> str:
    if not COMMIT_PATTERN.fullmatch(value):
        moving = " (a branch)" if value.strip().lower() in MOVING_REVISIONS else ""
        raise ValueError(
            f"{field} must be a whole 40-character commit hash, not {value!r}{moving}; "
            "a manifest pinned to anything that can move describes nothing"
        )
    return value


class ArtifactSource(BaseModel):
    """The repository the artifact's weights were published in, at a commit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    repository: str = Field(min_length=1)
    revision: str

    @field_validator("revision")
    @classmethod
    def _is_a_commit(cls, value: str) -> str:
        return _commit(value, "source.revision")


class AdapterRef(BaseModel):
    """The adapter that turns requests into this artifact's inputs and back.

    ``version`` is the adapter's contract revision, raised when its pre- or
    post-processing changes, so a manifest verified against one does not vouch
    for the next.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1)
    version: int = Field(ge=1)


class VerifiedOffer(BaseModel):
    """One ``(task, prompt)`` question the artifact was verified to answer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    task: Task
    prompt: ModelCapability

    @model_validator(mode="after")
    def _depth_is_asked_nothing(self) -> Self:
        if self.task is Task.DEPTH and self.prompt is not ModelCapability.UNPROMPTED:
            raise ValueError("a depth offer is asked nothing: its prompt is unprompted")
        require_recognition_pairing(self.task, self.prompt)
        return self


TensorType = Literal["float32", "float16", "int64", "int32", "uint8", "bool"]


class TensorSpec(BaseModel):
    """One graph input or output. A dimension is a size or a symbolic name."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1)
    dtype: TensorType
    shape: tuple[int | str, ...]

    @field_validator("shape")
    @classmethod
    def _dimensions_are_sizes_or_names(cls, value: tuple[int | str, ...]) -> tuple[int | str, ...]:
        for dim in value:
            if isinstance(dim, int) and dim < 1 or isinstance(dim, str) and not dim.strip():
                raise ValueError(f"a dimension is a positive size or a symbolic name, not {dim!r}")
        return value


class OnnxGraph(BaseModel):
    """The signature of one ``.onnx`` file of the artifact."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    file: str
    inputs: tuple[TensorSpec, ...] = Field(min_length=1)
    outputs: tuple[TensorSpec, ...] = Field(min_length=1)


class ConversionProvenance(BaseModel):
    """What the ONNX graphs were converted from, and with what."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The checkpoint file inside :attr:`ArtifactManifest.source` that was converted,
    #: by path, size and digest. Any format: it is read once, at conversion, by
    #: the exporter, and never by VisionSet.
    checkpoint_path: str = Field(min_length=1)
    checkpoint_size: int = Field(gt=0)
    checkpoint_sha256: str
    tool: str = Field(min_length=1)
    tool_version: str = Field(min_length=1)
    #: The script that drove the conversion, as a path in this repository.
    exporter: str = Field(min_length=1)

    @field_validator("checkpoint_sha256")
    @classmethod
    def _is_a_whole_digest(cls, value: str) -> str:
        if not SHA256_PATTERN.fullmatch(value):
            raise ValueError("checkpoint_sha256 is 64 lower-case hexadecimal characters")
        return value


ExecutionProvider = Literal["wasm", "webgpu", "cpu", "cuda"]


class OnnxSpec(BaseModel):
    """What an ONNX artifact needs from the runtime that loads it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    opset: int = Field(ge=1)
    dtype: TensorType
    #: The execution providers the artifact was verified on, not every one that
    #: could load it.
    execution_providers: tuple[ExecutionProvider, ...] = Field(min_length=1)
    graphs: tuple[OnnxGraph, ...] = Field(min_length=1)
    conversion: ConversionProvenance


def content_revision(files: Iterable[ArtifactFile]) -> str:
    """An ONNX artifact's revision: the first twelve hex digits of each file's
    SHA-256, in listed order.

    A name, not a guarantee: integrity rests on the full digests in
    :attr:`ArtifactManifest.files`, which every download is checked against.
    """
    return "-".join(file.sha256[:_ONNX_DIGEST_PREFIX] for file in files)


class ArtifactManifest(BaseModel):
    """One immutable artifact, and the evidence its admission is derived from.

    A checkpoint's revision is its commit. An ONNX artifact's revision is
    :func:`content_revision` of its files, and the commit lives on
    :attr:`source`, the checkpoint it was converted from.

    ``curated`` is a claim that the artifact may appear in a curated offering,
    and a manifest that makes it is refused unless its evidence admits it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: str = Field(min_length=1)
    revision: str
    kind: ArtifactKind
    source: ArtifactSource
    files: tuple[ArtifactFile, ...] = Field(min_length=1)
    adapter: AdapterRef
    offers: tuple[VerifiedOffer, ...] = Field(min_length=1)
    #: Where the offers were verified on real weights: ``cpu``, ``cuda``,
    #: ``browser``. Empty when no run has been recorded, which is a statement and
    #: not a gap: nothing here is ever read as verification that did not happen.
    runtimes: tuple[str, ...]
    #: Limits a caller must respect, by name, such as ``max_points``.
    constraints: dict[str, int | bool | str] = Field(default_factory=dict)
    onnx: OnnxSpec | None = None
    evidence: AdmissionEvidence
    curated: bool

    @property
    def admission(self) -> AdmissionVerdict:
        return admission_verdict(self.evidence, revision=self.source.revision)

    @model_validator(mode="after")
    def _is_immutable_and_whole(self) -> Self:
        paths = [file.path for file in self.files]
        _distinct(paths, "file path")
        _distinct(((offer.task, offer.prompt) for offer in self.offers), "offer")
        _distinct(self.runtimes, "runtime")
        if self.kind is ArtifactKind.CHECKPOINT:
            self._is_a_checkpoint(paths)
        else:
            self._is_an_onnx_conversion(paths)
        if self.curated and not self.admission.curatable:
            raise ValueError(
                f"{self.model_id} at {self.revision} is marked curated but its admission is "
                f"{self.admission.state.value} ({self.admission.reason})"
            )
        return self

    def _is_a_checkpoint(self, paths: list[str]) -> None:
        _commit(self.revision, "revision")
        if self.source.revision != self.revision:
            raise ValueError("a checkpoint's source revision is its own revision")
        if self.onnx is not None or any(_suffix(path) == ".onnx" for path in paths):
            raise ValueError("a checkpoint manifest lists no ONNX graph")
        if not any(_suffix(path) == ".safetensors" for path in paths):
            raise ValueError("a checkpoint manifest lists its safetensors weights")

    def _is_an_onnx_conversion(self, paths: list[str]) -> None:
        if any(offer.task is Task.DEPTH for offer in self.offers):
            raise ValueError(
                "a converted artifact is never verified for depth: depth is admitted per "
                "curated checkpoint on evidence that it is metric, and no converted runtime "
                "attaches a depth map"
            )
        if self.onnx is None:
            raise ValueError("an ONNX manifest states its opset, graphs and conversion")
        expected = content_revision(self.files)
        if self.revision != expected:
            raise ValueError(
                f"an ONNX artifact's revision is derived from its files: {expected!r}, "
                f"not {self.revision!r}"
            )
        graphs = [graph.file for graph in self.onnx.graphs]
        _distinct(graphs, "graph")
        onnx_files = sorted(path for path in paths if _suffix(path) == ".onnx")
        if sorted(graphs) != onnx_files:
            raise ValueError("every .onnx file has exactly one graph signature, and no other does")
        if any(_suffix(path) == ".safetensors" for path in paths):
            raise ValueError("an ONNX manifest lists the converted graphs, not the checkpoint")


def _suffix(path: str) -> str:
    return PurePosixPath(path).suffix.lower()


def _distinct(values: Iterable[Hashable], what: str) -> None:
    seen: set[Hashable] = set()
    for value in values:
        if value in seen:
            raise ValueError(f"duplicate {what}: {value!r}")
        seen.add(value)


def require_distinct_identities(model_ids: Iterable[str]) -> None:
    """Refuse a catalog listing one model twice.

    A checkpoint answering several questions is one entry carrying several
    offers, so a model id that repeats is one identity split across lists.

    Raises:
        ValueError: a model id appears more than once.
    """
    _distinct((model_id.casefold() for model_id in model_ids), "model identity")
