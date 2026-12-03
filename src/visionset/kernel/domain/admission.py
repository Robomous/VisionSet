"""Whether a checkpoint may be offered or run: the verdict, apart from what it can do.

The verdict is derived, never written down: :func:`admission_verdict` reads the
evidence recorded for one exact checkpoint revision, axis by axis, and only a
checkpoint whose every axis is permissive is admitted. A restricted axis denies it;
a missing or unknown one leaves it pending. Uncertainty is never approval.
"""

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AdmissionState(StrEnum):
    """What the project has decided about one exact checkpoint revision.

    ``unreviewed`` is what an existing connection or a typed-in model id has: it
    keeps running, and it is never offered in a curated list. ``pending`` is
    evidence still missing, and is never read as ``admitted``.
    """

    ADMITTED = "admitted"
    PENDING = "pending"
    DENIED = "denied"
    UNREVIEWED = "unreviewed"


class AdmissionVerdict(BaseModel):
    """One checkpoint revision's admission, with the sentence that explains it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: AdmissionState
    reason: str | None = None

    @property
    def curatable(self) -> bool:
        return self.state is AdmissionState.ADMITTED


class EvidenceVerdict(StrEnum):
    """What one piece of evidence says about one axis."""

    PERMITTED = "permitted"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


_SEVERITY: Final = {
    EvidenceVerdict.PERMITTED: 0,
    EvidenceVerdict.UNKNOWN: 1,
    EvidenceVerdict.RESTRICTED: 2,
}

PERMISSIVE_LICENSES: Final = frozenset(
    {
        "apache-2.0",
        "apache-2.0 with llvm-exception",
        "mit",
        "bsd-2-clause",
        "bsd-3-clause",
        "isc",
        "0bsd",
        "bsl-1.0",
        "zlib",
    }
)
"""SPDX identifiers, case-folded, that a licence-bearing axis may be admitted under.

Exact identifiers only: a spelling that is not an SPDX id (``Apache 2.0``) and the
Hub's ``other`` are each something a person has to read, so they are unknown. An
expression is permitted only when every one of its terms is, whichever operator
joins them.
"""

_RESTRICTED_LICENSE: Final = re.compile(
    r"^(a?gpl|lgpl|sspl|busl|eupl|osl|cc-by-nc|cc-by-sa|cc-by-nd|.*openrail|llama|gemma)"
)
"""Strong and weak copyleft, business-source, non-commercial, no-derivatives and
use-restricted families, recognised by SPDX prefix so that a refusal names them."""

_OPERATOR: Final = re.compile(r" (?:and|or) ")


def _term_verdict(term: str) -> EvidenceVerdict:
    if term in PERMISSIVE_LICENSES:
        return EvidenceVerdict.PERMITTED
    if _RESTRICTED_LICENSE.match(term):
        return EvidenceVerdict.RESTRICTED
    return EvidenceVerdict.UNKNOWN


def license_verdict(license: str | None) -> EvidenceVerdict:
    """What a licence identifier or SPDX expression alone permits.

    Case, surrounding whitespace and parentheses are not part of an SPDX id. Any
    restricted term restricts the whole; any unknown term leaves it unknown.
    """
    if license is None:
        return EvidenceVerdict.UNKNOWN
    spdx = " ".join(license.replace("(", " ").replace(")", " ").split()).casefold()
    if not spdx:
        return EvidenceVerdict.UNKNOWN
    verdicts = [_term_verdict(term) for term in _OPERATOR.split(spdx)]
    return max(verdicts, key=_SEVERITY.__getitem__)


class Relicense(BaseModel):
    """A base model's licensor granting a model derived from it under other terms.

    The base model's own licence stays recorded on the evidence item; this marker
    is the separate, cited statement that the licensor released the derived
    weights under :attr:`license`. It is honoured on the ``base_model`` axis only,
    and only when :attr:`license` is itself permissive.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    license: str = Field(min_length=1)


class Evidence(BaseModel):
    """One source read on one day at one revision, and what it was found to say."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Where it was read: a URL, or a reference a reader can follow to the same text.
    source: str
    #: The revision of :attr:`source` that was read: a commit, or a dated version.
    revision: str
    verified_on: date
    verdict: EvidenceVerdict
    #: The SPDX identifier the source states, or the licence's own name where it
    #: has none. Required for a licence axis to count as permitted.
    license: str | None = None
    note: str | None = None
    #: The base model's licensor relicensing the derived weights; see :class:`Relicense`.
    relicensed_by: Relicense | None = None

    @field_validator("source", "revision", "license", "note")
    @classmethod
    def _is_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("an evidence field that is given must not be blank")
        return value

    @field_validator("verified_on")
    @classmethod
    def _is_not_in_the_future(cls, value: date) -> date:
        if value > date.today():
            raise ValueError(f"evidence cannot have been verified on {value}, a future date")
        return value


LICENSE_AXES: Final = frozenset(
    {"implementation_license", "weights_license", "runtime_dependencies"}
)
"""The axes that are permitted only under a permissive :attr:`Evidence.license`."""


class AdmissionEvidence(BaseModel):
    """Everything recorded about one checkpoint revision, one field per axis.

    Every axis is required and none is derived from another: in particular the
    implementation's licence is never read as the weights' licence. An empty
    axis is a statement that nothing was found, and it leaves the checkpoint
    pending.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The code that runs the checkpoint.
    implementation_license: tuple[Evidence, ...]
    #: The checkpoint's own weights, read at the checkpoint's revision.
    weights_license: tuple[Evidence, ...]
    #: Terms a base model or a distillation teacher passes down.
    base_model: tuple[Evidence, ...]
    #: Terms and lineage of the data the weights were trained on.
    training_data: tuple[Evidence, ...]
    #: Licences of the libraries the checkpoint is run with.
    runtime_dependencies: tuple[Evidence, ...]
    #: Whether the artifact may be redistributed in the form it is served.
    redistribution: tuple[Evidence, ...]
    #: Who published the artifact, and that the pinned revision is theirs.
    provenance: tuple[Evidence, ...]
    #: How the artifact's bytes are checked.
    integrity: tuple[Evidence, ...]


def _item_verdict(axis: str, item: Evidence, revision: str) -> EvidenceVerdict:
    found = item.verdict
    license = item.license
    if axis == "base_model" and item.relicensed_by is not None:
        license = item.relicensed_by.license
    if axis in LICENSE_AXES or license is not None:
        found = max(found, license_verdict(license), key=_SEVERITY.__getitem__)
    if axis == "weights_license" and item.revision != revision:
        found = max(found, EvidenceVerdict.UNKNOWN, key=_SEVERITY.__getitem__)
    return found


def axis_verdicts(evidence: AdmissionEvidence, *, revision: str) -> dict[str, EvidenceVerdict]:
    """Each axis's verdict: the strictest of its items, ``unknown`` when it has none.

    ``revision`` is the revision the weights come from. Weights-licence evidence
    read at any other revision is stale and counts as unknown.
    """
    verdicts: dict[str, EvidenceVerdict] = {}
    for axis in AdmissionEvidence.model_fields:
        items: tuple[Evidence, ...] = getattr(evidence, axis)
        found = [_item_verdict(axis, item, revision) for item in items]
        verdicts[axis] = max(found, key=_SEVERITY.__getitem__, default=EvidenceVerdict.UNKNOWN)
    return verdicts


def admission_verdict(evidence: AdmissionEvidence, *, revision: str) -> AdmissionVerdict:
    """Admitted only when every axis is permitted; any restricted axis denies."""
    verdicts = axis_verdicts(evidence, revision=revision)
    restricted = [
        axis for axis, verdict in verdicts.items() if verdict is EvidenceVerdict.RESTRICTED
    ]
    if restricted:
        return AdmissionVerdict(
            state=AdmissionState.DENIED, reason=f"restricted: {', '.join(restricted)}"
        )
    unknown = [axis for axis, verdict in verdicts.items() if verdict is EvidenceVerdict.UNKNOWN]
    if unknown:
        return AdmissionVerdict(
            state=AdmissionState.PENDING,
            reason=f"no permissive evidence for: {', '.join(unknown)}",
        )
    return AdmissionVerdict(state=AdmissionState.ADMITTED)
