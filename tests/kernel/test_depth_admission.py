"""Depth admission: only a checkpoint declared metric on evidence at its revision (#1714).

A relative or inverse depth is never a label, so no evidence admits one; and a
metric claim that is missing, unread or read elsewhere leaves the entry pending.
"""

from __future__ import annotations

import pytest
from tests.kernel.test_admission import REVISION, evidence, item

from visionset.kernel.domain import (
    AdmissionState,
    AdmissionVerdict,
    CuratedModel,
    DepthDeclaration,
    DepthSemantics,
    depth_admission,
    strictest,
)

CONFIG = "https://huggingface.co/acme/depth/blob/{revision}/config.json"


def declared(
    semantics: DepthSemantics = DepthSemantics.METRIC,
    verdict: str = "permitted",
    revision: str = REVISION,
) -> DepthDeclaration:
    return DepthDeclaration(
        semantics=semantics,
        evidence=item(
            verdict, source=CONFIG.format(revision=revision), revision=revision, license=None
        ),
    )


def entry(depth: DepthDeclaration | None, **evidence_axes: object) -> CuratedModel:
    return CuratedModel(
        model_id="acme/depth",
        model_revision=REVISION,
        family="acme_depth",
        hint="a metric depth model",
        evidence=evidence(**evidence_axes),  # type: ignore[arg-type]
        depth=depth,
    )


def test_a_metric_output_read_at_the_revision_is_admitted() -> None:
    assert depth_admission(declared(), revision=REVISION).state is AdmissionState.ADMITTED
    assert entry(declared()).depth_admission.state is AdmissionState.ADMITTED
    assert entry(declared()).admission.state is AdmissionState.ADMITTED


@pytest.mark.parametrize("semantics", [DepthSemantics.RELATIVE, DepthSemantics.INVERSE])
def test_a_relative_or_inverse_output_is_denied_whatever_the_evidence(
    semantics: DepthSemantics,
) -> None:
    verdict = depth_admission(declared(semantics), revision=REVISION)
    assert verdict.state is AdmissionState.DENIED
    assert "never a depth label" in (verdict.reason or "")
    assert entry(declared(semantics)).admission.state is AdmissionState.DENIED


def test_no_declaration_leaves_depth_pending() -> None:
    assert depth_admission(None, revision=REVISION).state is AdmissionState.PENDING
    licensed = entry(None)
    assert licensed.admission.state is AdmissionState.ADMITTED
    assert licensed.depth_admission.state is AdmissionState.PENDING


def test_a_metric_claim_read_at_another_revision_is_pending() -> None:
    stale = declared(revision="0" * 40)
    assert depth_admission(stale, revision=REVISION).state is AdmissionState.PENDING
    assert entry(stale).admission.state is AdmissionState.PENDING


@pytest.mark.parametrize(
    ("verdict", "expected"),
    [("unknown", AdmissionState.PENDING), ("restricted", AdmissionState.DENIED)],
)
def test_a_metric_claim_not_found_permitted_is_not_admitted(
    verdict: str, expected: AdmissionState
) -> None:
    assert depth_admission(declared(verdict=verdict), revision=REVISION).state is expected


def test_a_metric_checkpoint_is_still_judged_on_its_licence() -> None:
    restricted = entry(declared(), weights_license=(item("restricted", license="CC-BY-NC-4.0"),))
    assert restricted.depth_admission.state is AdmissionState.DENIED
    assert restricted.admission.state is AdmissionState.DENIED
    unknown = entry(declared(), training_data=())
    assert unknown.admission.state is AdmissionState.PENDING


def test_an_entry_without_evidence_is_never_admitted_for_depth() -> None:
    bare = CuratedModel(
        model_id="acme/depth",
        model_revision=REVISION,
        family="acme_depth",
        hint="a metric depth model",
        depth=declared(),
    )
    assert bare.admission.state is AdmissionState.UNREVIEWED
    assert bare.depth_admission.state is AdmissionState.UNREVIEWED


def test_the_strictest_verdict_wins_and_keeps_its_reasons() -> None:
    admitted = AdmissionVerdict(state=AdmissionState.ADMITTED)
    pending = AdmissionVerdict(state=AdmissionState.PENDING, reason="a")
    denied = AdmissionVerdict(state=AdmissionState.DENIED, reason="b")
    also = AdmissionVerdict(state=AdmissionState.DENIED, reason="c")
    assert strictest(admitted, pending) == pending
    assert strictest(pending, denied, admitted, also) == AdmissionVerdict(
        state=AdmissionState.DENIED, reason="b; c"
    )
    assert strictest(admitted, admitted) == admitted
