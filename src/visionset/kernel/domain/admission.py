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
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, field_validator, model_validator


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
        "mit-cmu",
        "0bsd",
        "bsd-1-clause",
        "bsd-2-clause",
        "bsd-3-clause",
        "isc",
        "bsl-1.0",
        "zlib",
        "cc0-1.0",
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


def _term_verdict(term: str, also: frozenset[str]) -> EvidenceVerdict:
    if term in PERMISSIVE_LICENSES or term in also:
        return EvidenceVerdict.PERMITTED
    if _RESTRICTED_LICENSE.match(term):
        return EvidenceVerdict.RESTRICTED
    return EvidenceVerdict.UNKNOWN


def license_verdict(
    license: str | None, *, also_permitted: frozenset[str] = frozenset()
) -> EvidenceVerdict:
    """What a licence identifier or SPDX expression alone permits.

    Case, surrounding whitespace and parentheses are not part of an SPDX id. Any
    restricted term restricts the whole; any unknown term leaves it unknown.
    """
    if license is None:
        return EvidenceVerdict.UNKNOWN
    spdx = " ".join(license.replace("(", " ").replace(")", " ").split()).casefold()
    if not spdx:
        return EvidenceVerdict.UNKNOWN
    verdicts = [_term_verdict(term, also_permitted) for term in _OPERATOR.split(spdx)]
    return max(verdicts, key=_SEVERITY.__getitem__)


NVIDIA_CUDA: Final = "nvidia-cuda"
"""The one approved category exception: NVIDIA's CUDA runtime wheels.

Their licence is NVIDIA's own (``LicenseRef-NVIDIA-Proprietary``), which grants
use, not unrestricted redistribution. The exception admits them as a runtime
dependency a user installs; it says nothing about redistributing them, which
anything VisionSet itself publishes has to verify against NVIDIA's terms.
"""

CATEGORY_LICENSES: Final[dict[str, frozenset[str]]] = {
    NVIDIA_CUDA: frozenset({"licenseref-nvidia-proprietary"}),
}
"""The licences each category exception permits, and nothing else."""

CATEGORY_SOURCES: Final[dict[str, re.Pattern[str]]] = {
    NVIDIA_CUDA: re.compile(r"https://pypi\.org/project/(?:nvidia|cuda)-[a-z0-9][a-z0-9.-]*/.*"),
}
"""Where an item marked with each category exception may have been read.

A ``LicenseRef-`` identifier is a name any publisher can write, so the licence alone
does not show that a package is NVIDIA's CUDA; the source has to be one of its wheels.
"""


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
    #: An approved category exception the item is admitted under. Honoured on
    #: ``runtime_dependencies`` only, and only for the licences the category
    #: names (:data:`CATEGORY_LICENSES`).
    exception: Literal["nvidia-cuda"] | None = None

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

    @model_validator(mode="after")
    def _exception_names_its_category(self) -> Self:
        if self.exception is not None and not CATEGORY_SOURCES[self.exception].fullmatch(
            self.source
        ):
            raise ValueError(
                f"the {self.exception} exception covers that category's own packages, "
                f"and {self.source!r} is not one"
            )
        return self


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
    also: frozenset[str] = frozenset()
    if axis == "runtime_dependencies" and item.exception is not None:
        also = CATEGORY_LICENSES[item.exception]
    if axis in LICENSE_AXES or item.license is not None:
        found = max(
            found, license_verdict(item.license, also_permitted=also), key=_SEVERITY.__getitem__
        )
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


class DepthSemantics(StrEnum):
    """What the numbers a depth model answers with measure."""

    #: Z-depth in metres along the camera's forward axis: what a depth map stores.
    METRIC = "metric"
    #: Depth up to an unknown scale, and possibly an unknown shift.
    RELATIVE = "relative"
    #: Inverse depth or disparity, up to an unknown scale.
    INVERSE = "inverse"


class DepthDeclaration(BaseModel):
    """What one checkpoint's depth output measures, and where that was read."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    semantics: DepthSemantics
    #: The publisher's own statement, read at the checkpoint's revision: its
    #: config or model card. A ``permitted`` verdict means it was found to state
    #: :attr:`semantics`, not that a licence allows anything.
    evidence: Evidence


def depth_admission(declaration: DepthDeclaration | None, *, revision: str) -> AdmissionVerdict:
    """Whether a checkpoint's depth output may be attached as a depth map: the depth axis alone.

    Only a metric output is ever admitted, and only on evidence read at
    ``revision``, the revision the weights come from. A relative or inverse
    depth is denied outright, because it is never a label; a missing or stale
    statement leaves the checkpoint pending.
    """
    if declaration is None:
        return AdmissionVerdict(
            state=AdmissionState.PENDING,
            reason="no evidence of what its depth output measures",
        )
    if declaration.semantics is not DepthSemantics.METRIC:
        return AdmissionVerdict(
            state=AdmissionState.DENIED,
            reason=(
                f"its depth output is {declaration.semantics.value}, which is never a depth "
                "label: only z-depth in metres is"
            ),
        )
    evidence = declaration.evidence
    if evidence.verdict is EvidenceVerdict.RESTRICTED:
        return AdmissionVerdict(state=AdmissionState.DENIED, reason="restricted: depth_semantics")
    if evidence.verdict is not EvidenceVerdict.PERMITTED or evidence.revision != revision:
        return AdmissionVerdict(
            state=AdmissionState.PENDING,
            reason="no evidence read at this revision that its depth output is metric",
        )
    return AdmissionVerdict(state=AdmissionState.ADMITTED)


_STRICTNESS: Final = {
    AdmissionState.ADMITTED: 0,
    AdmissionState.UNREVIEWED: 1,
    AdmissionState.PENDING: 2,
    AdmissionState.DENIED: 3,
}


def strictest(*verdicts: AdmissionVerdict) -> AdmissionVerdict:
    """The verdict of several axes read together: the strictest state, its reasons joined."""
    state = max((one.state for one in verdicts), key=_STRICTNESS.__getitem__)
    reasons = [one.reason for one in verdicts if one.state is state and one.reason]
    return AdmissionVerdict(state=state, reason="; ".join(reasons) or None)
