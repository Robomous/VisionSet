"""One auditable record per curated checkpoint and runtime, derived and never written down.

:func:`admission_records` reads what is already recorded - a curated entry's
evidence and verdict, and the artifact manifest that pins its files - and states
it per runtime. Nothing here is measured: the byte count is the sum of the sizes
the manifest lists. A runtime the manifest records no run on is stated as having
no evidence, and its runtime verdict is pending, never assumed to pass. A question
the entry's family declares that its manifest does not offer is a finding: it
would be served without having been verified.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Final

from pydantic import BaseModel, ConfigDict

from visionset.kernel.domain.admission import (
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
) -> tuple[AdmissionRecord, ...]:
    """One record per entry and runtime, in entry order.

    ``manifests`` is keyed by ``(model_id, revision)``. Each entry gets a record
    for every runtime in ``runtimes`` and for every runtime its manifest records
    beyond them, so no recorded run is dropped. ``families`` is keyed by family
    name; an entry whose family it lacks declares nothing.

    Raises:
        ValueError: a manifest's model id, revision or source revision is not its
            entry's, so its files describe another artifact.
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
        if entry.evidence is None:
            weights_license = EvidenceVerdict.UNKNOWN
            licenses: tuple[str, ...] = ()
        else:
            weights_license = axis_verdicts(entry.evidence, revision=weights_revision)[
                "weights_license"
            ]
            licenses = tuple(
                item.license for item in entry.evidence.weights_license if item.license is not None
            )
        files = manifest.files if manifest is not None else ()
        offered = frozenset(
            (offer.task, offer.prompt) for offer in (manifest.offers if manifest else ())
        )
        family = families.get(entry.family)
        declared = frozenset(offer.key for offer in (family.offers if family else ()))
        recorded = manifest.runtimes if manifest is not None else ()
        for runtime in (*wanted, *(one for one in recorded if one not in wanted)):
            records.append(
                AdmissionRecord(
                    model_id=entry.model_id,
                    revision=entry.model_revision,
                    runtime=runtime,
                    verdict=entry.admission,
                    weights_license=weights_license,
                    weights_licenses=licenses,
                    has_manifest=manifest is not None,
                    file_count=len(files),
                    all_files_pinned=bool(files)
                    and all(SHA256_PATTERN.fullmatch(one.sha256) for one in files),
                    formats=frozenset(_format(one.path) for one in files),
                    weight_bytes=sum(
                        one.size for one in files if _format(one.path) in WEIGHT_FORMATS
                    ),
                    runtime_evidence=RuntimeEvidence.RECORDED
                    if runtime in recorded
                    else RuntimeEvidence.NONE,
                    offered=offered,
                    declared=declared,
                )
            )
    return tuple(records)
