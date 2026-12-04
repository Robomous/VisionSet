"""The admission policy: admitted only on permissive evidence for every axis.

Every test but the first asserts something that is *not* admitted, because the
failure this policy exists to prevent is a checkpoint admitted on evidence that
does not say what the verdict claims.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    NVIDIA_CUDA,
    AdmissionEvidence,
    AdmissionState,
    CuratedModel,
    Evidence,
    EvidenceVerdict,
    admission_verdict,
    license_verdict,
)

REVISION = "b7320756a13354e7530a63935656d35b2f91a290"
AXES = tuple(AdmissionEvidence.model_fields)


def item(verdict: str = "permitted", **overrides: object) -> Evidence:
    fields: dict[str, object] = {
        "source": "https://example.org/LICENSE",
        "revision": REVISION,
        "verified_on": date(2026, 12, 3),
        "verdict": verdict,
        "license": "Apache-2.0",
    }
    fields.update(overrides)
    return Evidence.model_validate(fields)


def evidence(**axes: tuple[Evidence, ...]) -> AdmissionEvidence:
    fields: dict[str, tuple[Evidence, ...]] = {axis: (item(),) for axis in AXES}
    fields.update(axes)
    return AdmissionEvidence(**fields)


def state(record: AdmissionEvidence) -> AdmissionState:
    return admission_verdict(record, revision=REVISION).state


def test_permissive_evidence_on_every_axis_is_admitted() -> None:
    """Without this, a policy that admitted nothing would pass the file."""
    verdict = admission_verdict(evidence(), revision=REVISION)
    assert verdict.state is AdmissionState.ADMITTED
    assert verdict.curatable


@pytest.mark.parametrize(
    "spelling",
    ["Apache-2.0", "apache-2.0", " APACHE-2.0\n", "MIT", "BSD-3-Clause", "(MIT AND ISC)"],
)
def test_case_and_surrounding_whitespace_are_not_part_of_an_spdx_id(spelling: str) -> None:
    assert license_verdict(spelling) is EvidenceVerdict.PERMITTED


@pytest.mark.parametrize(
    "spelling",
    [
        pytest.param(None, id="none"),
        pytest.param("", id="empty"),
        pytest.param("   ", id="blank"),
        pytest.param("other", id="the Hub's other"),
        pytest.param("Apache 2.0", id="not an SPDX id"),
        pytest.param("Apache-2.0+", id="a suffix"),
        pytest.param("MIT​", id="a zero-width space"),
        pytest.param("unknown", id="unknown"),
        pytest.param("MIT AND other", id="an unknown term"),
        pytest.param("SAM License", id="a custom licence by name"),
    ],
)
def test_a_licence_nobody_can_name_is_unknown(spelling: str | None) -> None:
    assert license_verdict(spelling) is EvidenceVerdict.UNKNOWN


@pytest.mark.parametrize(
    "spelling",
    [
        "GPL-3.0-only",
        "AGPL-3.0-or-later",
        "LGPL-2.1",
        "CC-BY-NC-4.0",
        "cc-by-nc-sa-4.0",
        "CC-BY-SA-4.0",
        "CC-BY-ND-4.0",
        "creativeml-openrail-m",
        "llama3",
        "BUSL-1.1",
        "MIT AND GPL-2.0",
        "MIT OR GPL-2.0",
    ],
)
def test_copyleft_non_commercial_and_use_restricted_licences_are_restricted(
    spelling: str,
) -> None:
    assert license_verdict(spelling) is EvidenceVerdict.RESTRICTED


@pytest.mark.parametrize("axis", AXES)
def test_an_axis_with_nothing_recorded_leaves_the_checkpoint_pending(axis: str) -> None:
    verdict = admission_verdict(evidence(**{axis: ()}), revision=REVISION)
    assert verdict.state is AdmissionState.PENDING
    assert verdict.reason is not None and axis in verdict.reason


@pytest.mark.parametrize("axis", AXES)
def test_one_unknown_axis_is_pending_and_never_admitted(axis: str) -> None:
    assert state(evidence(**{axis: (item("unknown"),)})) is AdmissionState.PENDING


@pytest.mark.parametrize("axis", AXES)
def test_one_restricted_axis_denies_and_outranks_unknown(axis: str) -> None:
    other = next(name for name in AXES if name != axis)
    record = evidence(**{axis: (item("restricted"),), other: ()})
    verdict = admission_verdict(record, revision=REVISION)
    assert verdict.state is AdmissionState.DENIED
    assert verdict.reason is not None and axis in verdict.reason


def test_the_strictest_item_of_an_axis_decides_it() -> None:
    record = evidence(runtime_dependencies=(item(), item("restricted", license="MIT"), item()))
    assert state(record) is AdmissionState.DENIED


@pytest.mark.parametrize(
    "axis", ["implementation_license", "weights_license", "runtime_dependencies"]
)
@pytest.mark.parametrize("license", [None, "other", "Apache 2.0"])
def test_a_licence_axis_recorded_permitted_without_a_permissive_licence_is_pending(
    axis: str, license: str | None
) -> None:
    """The recorded word is not trusted over the licence it was recorded for."""
    record = evidence(**{axis: (item("permitted", license=license),)})
    assert state(record) is AdmissionState.PENDING


def test_a_restrictive_licence_recorded_on_any_axis_restricts_it() -> None:
    record = evidence(base_model=(item("permitted", license="CC-BY-NC-4.0"),))
    assert state(record) is AdmissionState.DENIED


def test_a_licence_is_not_needed_where_the_axis_is_not_a_licence() -> None:
    record = evidence(provenance=(item("permitted", license=None),))
    assert state(record) is AdmissionState.ADMITTED


def test_the_code_licence_is_never_read_as_the_weights_licence() -> None:
    """A permissive implementation beside a weights axis with nothing on it."""
    record = evidence(implementation_license=(item(),), weights_license=())
    verdict = admission_verdict(record, revision=REVISION)
    assert verdict.state is AdmissionState.PENDING
    assert verdict.reason is not None and "weights_license" in verdict.reason


def test_weights_evidence_read_at_another_revision_is_stale() -> None:
    record = evidence(weights_license=(item(revision="0" * 40),))
    assert state(record) is AdmissionState.PENDING


@pytest.mark.parametrize("missing", ["source", "revision", "verified_on", "verdict"])
def test_evidence_states_its_source_revision_date_and_verdict(missing: str) -> None:
    fields = item().model_dump()
    del fields[missing]
    with pytest.raises(ValidationError):
        Evidence.model_validate(fields)


@pytest.mark.parametrize("verdict", ["Permitted", "approved", "", "yes"])
def test_a_verdict_outside_the_vocabulary_is_refused(verdict: str) -> None:
    with pytest.raises(ValidationError):
        item(verdict)


def test_every_axis_must_be_stated_even_if_empty() -> None:
    fields = {axis: () for axis in AXES if axis != "training_data"}
    with pytest.raises(ValidationError, match="training_data"):
        AdmissionEvidence(**fields)  # type: ignore[arg-type]


def test_a_curated_entry_without_evidence_is_unreviewed() -> None:
    entry = CuratedModel(
        model_id="acme/segmenter", model_revision=REVISION, family="acme", hint="a plugin's entry"
    )
    assert entry.admission.state is AdmissionState.UNREVIEWED
    assert not entry.admission.curatable


def test_a_curated_entry_is_judged_at_its_own_revision() -> None:
    stale = evidence(weights_license=(item(revision="0" * 40),))
    entry = CuratedModel(
        model_id="acme/segmenter",
        model_revision=REVISION,
        family="acme",
        hint="a plugin's entry",
        evidence=stale,
    )
    assert entry.admission.state is AdmissionState.PENDING


NVIDIA = "LicenseRef-NVIDIA-Proprietary"
CUDA_WHEEL = "https://pypi.org/project/nvidia-cublas/13.1.0.3/"


@pytest.mark.parametrize(
    "spelling",
    ["MIT-CMU", "CC0-1.0", "BSD-1-Clause", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"],
)
def test_the_policys_permissive_dependency_licences_are_permitted(spelling: str) -> None:
    assert license_verdict(spelling) is EvidenceVerdict.PERMITTED


def test_the_cuda_exception_admits_nvidias_licence_as_a_runtime_dependency() -> None:
    cuda = item("permitted", license=NVIDIA, exception=NVIDIA_CUDA, source=CUDA_WHEEL)
    assert state(evidence(runtime_dependencies=(cuda,))) is AdmissionState.ADMITTED
    unmarked = cuda.model_copy(update={"exception": None})
    assert state(evidence(runtime_dependencies=(unmarked,))) is AdmissionState.PENDING


@pytest.mark.parametrize("axis", [axis for axis in AXES if axis != "runtime_dependencies"])
def test_the_cuda_exception_is_honoured_on_the_runtime_axis_only(axis: str) -> None:
    cuda = item("permitted", license=NVIDIA, exception=NVIDIA_CUDA, source=CUDA_WHEEL)
    assert state(evidence(**{axis: (cuda,)})) is AdmissionState.PENDING


@pytest.mark.parametrize("license", ["CC-BY-NC-4.0", "SAM License", "MIT AND other"])
def test_the_cuda_exception_permits_no_other_licence(license: str) -> None:
    marked = item("permitted", license=license, exception=NVIDIA_CUDA, source=CUDA_WHEEL)
    assert state(evidence(runtime_dependencies=(marked,))) is not AdmissionState.ADMITTED


def test_an_exception_outside_the_approved_categories_is_refused() -> None:
    with pytest.raises(ValidationError):
        item(license=NVIDIA, exception="nvidia", source=CUDA_WHEEL)


@pytest.mark.parametrize(
    "source",
    [
        "https://example.org/LICENSE",
        "https://pypi.org/project/torch/2.15.0/",
        "https://pypi.org/project/not-nvidia-cublas/1.0/",
        "https://evil.example/https://pypi.org/project/nvidia-cublas/1.0/",
    ],
)
def test_the_cuda_exception_is_refused_on_a_package_that_is_not_nvidias(source: str) -> None:
    with pytest.raises(ValidationError, match="nvidia-cuda exception"):
        item(license=NVIDIA, exception=NVIDIA_CUDA, source=source)


def test_evidence_cannot_be_verified_in_the_future() -> None:
    with pytest.raises(ValidationError, match="future date"):
        item(verified_on=date.today() + timedelta(days=1))
