"""One auditable record per curated checkpoint and runtime, derived and never written down.

:func:`admission_records` reads what is already recorded - a curated entry's
evidence and verdict, and the artifact manifest that pins its files - and states
it per runtime. Nothing here is measured: the byte count is the sum of the sizes
the manifest lists, and a memory figure is one a recorded run measured, passed in
with its source, or the record says it was not measured. A runtime the manifest
records no run on is stated as having no evidence, and its runtime verdict is
pending, never assumed to pass. A question the entry's family declares that its
manifest does not offer is a finding: it would be served without having been
verified.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.admission import (
    AdmissionEvidence,
    AdmissionState,
    AdmissionVerdict,
    EvidenceVerdict,
    axis_verdicts,
    strictest,
)
from visionset.kernel.domain.artifact import ARTIFACT_SUFFIXES, SHA256_PATTERN, ArtifactManifest
from visionset.kernel.domain.inference import OFFERED_DEVICES, CuratedModel, ServedFamily
from visionset.kernel.domain.offers import OfferKey

WEIGHT_FORMATS: Final = frozenset({"safetensors", "onnx"})
"""Weight formats that load no code."""

DATA_FORMATS: Final = frozenset(suffix.removeprefix(".") for suffix in ARTIFACT_SUFFIXES) - (
    WEIGHT_FORMATS
)
"""Configuration, vocabulary and tokenizer files a manifest may list beside the weights."""

TRUSTED_FORMATS: Final = WEIGHT_FORMATS | DATA_FORMATS

PICKLE_FORMATS: Final = frozenset({"bin", "pt", "pth", "ckpt", "pkl", "pickle"})
"""Weight formats that may execute code when loaded. Never trusted."""


class RuntimeEvidence(StrEnum):
    #: The manifest records that its offers were verified on real weights here.
    RECORDED = "recorded"
    #: Nothing records a run on this runtime.
    NONE = "none"


class MemoryEvidence(StrEnum):
    MEASURED = "measured"
    NOT_MEASURED = "not measured"


class MemoryMeasurement(BaseModel):
    """The peak memory one recorded run measured for a checkpoint revision on a runtime."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    peak_mib: int = Field(gt=0)
    #: What the figure counts and how it was taken, e.g. the precision and the allocator.
    measured: str = Field(min_length=1)
    #: Where the run is recorded.
    source: str = Field(min_length=1)


MemoryKey = tuple[str, str, str]
"""``(model_id, revision, runtime)``: a figure measured at another revision or runtime
is not this record's."""


class AdmissionRecord(BaseModel):
    """What is recorded about one curated checkpoint revision on one runtime."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: str
    revision: str
    runtime: str
    #: The checkpoint's own verdict, the same one a curated list reads.
    verdict: AdmissionVerdict
    weights_license: EvidenceVerdict
    #: The licences the weights-licence evidence states, in recorded order.
    weights_licenses: tuple[str, ...]
    has_manifest: bool
    file_count: int
    #: Whether every listed file carries a whole SHA-256. False without a manifest.
    all_files_pinned: bool
    #: Lower-case suffixes of the listed files, without the dot.
    formats: frozenset[str]
    #: The listed sizes of the ``.safetensors`` and ``.onnx`` files, summed.
    weight_bytes: int
    runtime_evidence: RuntimeEvidence
    #: The ``(task, prompt)`` questions the manifest's ``offers`` were verified to
    #: answer. Empty without a manifest.
    offered: frozenset[OfferKey]
    #: The questions the entry's family declares: what a schema-prompted run, a
    #: pipeline stage or find-by-phrase is matched against. Suggest matches none.
    declared: frozenset[OfferKey]
    #: The peak a recorded run measured on this runtime, or ``None`` when none did.
    memory: MemoryMeasurement | None

    @property
    def memory_evidence(self) -> MemoryEvidence:
        return MemoryEvidence.NOT_MEASURED if self.memory is None else MemoryEvidence.MEASURED

    @property
    def unverified(self) -> frozenset[OfferKey]:
        """Questions the family declares and the manifest does not offer."""
        return self.declared - self.offered

    @property
    def runtime_verdict(self) -> AdmissionVerdict:
        """The verdict on this runtime: the checkpoint's, and at least pending without a
        recorded run. A denied checkpoint stays denied."""
        if self.runtime_evidence is RuntimeEvidence.RECORDED:
            return self.verdict
        return strictest(
            self.verdict,
            AdmissionVerdict(
                state=AdmissionState.PENDING,
                reason=f"no evidence for this runtime: {self.runtime}",
            ),
        )

    @property
    def findings(self) -> tuple[str, ...]:
        """Why this record could not back an admission: its files, or a question its family
        declares that its manifest does not offer. Empty when it can."""
        found: list[str] = []
        if not self.has_manifest:
            return ("no artifact manifest pins its files",)
        if self.file_count == 0:
            return ("the manifest lists no files",)
        if not self.all_files_pinned:
            found.append("a listed file has no whole SHA-256")
        untrusted = sorted(one or "(no suffix)" for one in self.formats - TRUSTED_FORMATS)
        if untrusted:
            found.append(f"untrusted file formats: {', '.join(untrusted)}")
        if not self.formats & WEIGHT_FORMATS:
            found.append("no weights in a trusted format")
        if self.weight_bytes <= 0:
            found.append("no pinned weight bytes")
        if not self.offered:
            found.append("the manifest offers no verified question")
        if not self.declared:
            found.append("its family declares no question")
        if self.unverified:
            found.append(f"declared but not offered: {', '.join(offer_names(self.unverified))}")
        return tuple(found)


def offer_names(offers: Iterable[OfferKey]) -> tuple[str, ...]:
    """``task: prompt`` per question, sorted."""
    return tuple(sorted(f"{task.value}: {prompt.value}" for task, prompt in offers))


def _format(path: str) -> str:
    return PurePosixPath(path).suffix.lower().removeprefix(".")


def admission_records(
    entries: Iterable[CuratedModel],
    manifests: Mapping[tuple[str, str], ArtifactManifest],
    families: Mapping[str, ServedFamily],
    *,
    runtimes: Iterable[str] = OFFERED_DEVICES,
    memory: Mapping[MemoryKey, MemoryMeasurement] | None = None,
) -> tuple[AdmissionRecord, ...]:
    """One record per entry and runtime, in entry order.

    ``manifests`` is keyed by ``(model_id, revision)``. Each entry gets a record
    for every runtime in ``runtimes`` and for every runtime its manifest records
    beyond them, so no recorded run is dropped. ``families`` is keyed by family
    name; an entry whose family it lacks declares nothing.

    Raises:
        ValueError: a manifest's model id, revision or source revision is not its
            entry's, so its files describe another artifact; or a memory figure
            names no record built here on a runtime its manifest records a run on.
    """
    wanted = tuple(runtimes)
    records: list[AdmissionRecord] = []
    for entry in entries:
        manifest = manifests.get((entry.model_id, entry.model_revision))
        weights_revision = entry.source_revision or entry.model_revision
        if manifest is not None and (
            manifest.model_id,
            manifest.revision,
            manifest.source.revision,
        ) != (entry.model_id, entry.model_revision, weights_revision):
            raise ValueError(
                f"the manifest for {entry.model_id} at {entry.model_revision} describes "
                f"{manifest.model_id} at {manifest.revision} "
                f"(source {manifest.source.revision})"
            )
        family = families.get(entry.family)
        recorded = manifest.runtimes if manifest is not None else ()
        records.extend(
            _records(
                model_id=entry.model_id,
                revision=entry.model_revision,
                verdict=entry.admission,
                evidence=entry.evidence,
                weights_revision=weights_revision,
                manifest=manifest,
                declared=frozenset(offer.key for offer in (family.offers if family else ())),
                runtimes=(*wanted, *(one for one in recorded if one not in wanted)),
                memory=memory or {},
            )
        )
    return _with_every_figure_placed(records, memory)


def manifest_admission_records(
    manifests: Iterable[ArtifactManifest],
    declared: Mapping[str, frozenset[OfferKey]],
    *,
    memory: Mapping[MemoryKey, MemoryMeasurement] | None = None,
) -> tuple[AdmissionRecord, ...]:
    """One record per runtime a manifest records, for an artifact no curated entry names.

    A browser model is one: its manifest is its whole admission, so the verdict is the
    manifest's own, read at its source revision. ``declared`` is keyed by model id and
    holds what the adapter that runs the artifact answers; an artifact it lacks declares
    nothing. A manifest that records no runtime yields no record, so nothing is enabled
    on a runtime without a recorded run.

    Raises:
        ValueError: a memory figure names no record built here on a runtime its manifest
            records a run on.
    """
    records: list[AdmissionRecord] = []
    for manifest in manifests:
        records.extend(
            _records(
                model_id=manifest.model_id,
                revision=manifest.revision,
                verdict=manifest.admission,
                evidence=manifest.evidence,
                weights_revision=manifest.source.revision,
                manifest=manifest,
                declared=declared.get(manifest.model_id, frozenset()),
                runtimes=manifest.runtimes,
                memory=memory or {},
            )
        )
    return _with_every_figure_placed(records, memory)


def _with_every_figure_placed(
    records: list[AdmissionRecord],
    memory: Mapping[MemoryKey, MemoryMeasurement] | None,
) -> tuple[AdmissionRecord, ...]:
    run = {
        (one.model_id, one.revision, one.runtime)
        for one in records
        if one.runtime_evidence is RuntimeEvidence.RECORDED
    }
    stray = sorted(set(memory or {}) - run)
    if stray:
        named = ", ".join(f"{model}@{revision} on {runtime}" for model, revision, runtime in stray)
        raise ValueError(f"a memory figure names no record with a recorded run: {named}")
    return tuple(records)


def _records(
    *,
    model_id: str,
    revision: str,
    verdict: AdmissionVerdict,
    evidence: AdmissionEvidence | None,
    weights_revision: str,
    manifest: ArtifactManifest | None,
    declared: frozenset[OfferKey],
    runtimes: Iterable[str],
    memory: Mapping[MemoryKey, MemoryMeasurement],
) -> list[AdmissionRecord]:
    if evidence is None:
        weights_license = EvidenceVerdict.UNKNOWN
        licenses: tuple[str, ...] = ()
    else:
        weights_license = axis_verdicts(evidence, revision=weights_revision)["weights_license"]
        licenses = tuple(
            item.license for item in evidence.weights_license if item.license is not None
        )
    files = manifest.files if manifest is not None else ()
    offered = frozenset(
        (offer.task, offer.prompt) for offer in (manifest.offers if manifest else ())
    )
    recorded = manifest.runtimes if manifest is not None else ()
    return [
        AdmissionRecord(
            model_id=model_id,
            revision=revision,
            runtime=runtime,
            verdict=verdict,
            weights_license=weights_license,
            weights_licenses=licenses,
            has_manifest=manifest is not None,
            file_count=len(files),
            all_files_pinned=bool(files)
            and all(SHA256_PATTERN.fullmatch(one.sha256) for one in files),
            formats=frozenset(_format(one.path) for one in files),
            weight_bytes=sum(one.size for one in files if _format(one.path) in WEIGHT_FORMATS),
            runtime_evidence=RuntimeEvidence.RECORDED
            if runtime in recorded
            else RuntimeEvidence.NONE,
            offered=offered,
            declared=declared,
            memory=memory.get((model_id, revision, runtime)),
        )
        for runtime in runtimes
    ]
