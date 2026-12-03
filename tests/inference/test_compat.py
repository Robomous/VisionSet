# usage: uv run pytest tests/inference/test_compat.py
"""Assessing a connection: the kernel's relation over what its row recorded, and
three verdicts beside it that decide none of the offers."""

from __future__ import annotations

from pathlib import Path

import pytest

from visionset.inference import families as families_module
from visionset.inference import providers as providers_module
from visionset.inference.compat import assess
from visionset.inference.http_provider import offers_family
from visionset.inference.stub_provider import STUB_FAMILY, STUB_MODEL_ID
from visionset.kernel.domain import (
    AdmissionState,
    AdmissionVerdict,
    CompatibilityQuestion,
    CompatibilityReason,
    ConnectionSetupState,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    ServedCapability,
    Task,
    WeightsAvailability,
)

POINT, TEXT = ModelCapability.POINT_SUGGEST, ModelCapability.TEXT_DETECT
TWO_OFFERS = (
    ServedCapability(task=Task.DETECT, prompt=TEXT, produces=frozenset({GeometryType.BBOX})),
    ServedCapability(task=Task.SEGMENT, prompt=TEXT, produces=frozenset({GeometryType.MASK})),
)


@pytest.fixture(autouse=True)
def nothing_is_resolved_or_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolution builds runners and reads configs; an assessment does neither."""

    def refuse(*_: object, **__: object) -> None:
        raise AssertionError("an assessment resolved or read something")

    monkeypatch.setattr(providers_module, "resolve", refuse)
    monkeypatch.setattr(families_module, "family_of", refuse)


def stub(
    *, family: str | None = STUB_FAMILY, provider_id: str | None = "stub"
) -> InferenceConnection:
    return InferenceConnection(
        name="stub",
        connection_type=ConnectionType.LOCAL,
        model_id=STUB_MODEL_ID,
        model_revision="main",
        device="cpu",
        precision="fp32",
        setup_state=ConnectionSetupState.READY
        if family is not None
        else ConnectionSetupState.NOT_SET_UP,
        model_family=family,
        provider_id=provider_id,
    )


def hosted(family: str | None) -> InferenceConnection:
    return InferenceConnection(
        name="hosted",
        connection_type=ConnectionType.HTTP,
        model_id="acme/two",
        model_revision="v1",
        endpoint_url="http://127.0.0.1:9/",
        setup_state=ConnectionSetupState.READY,
        model_family=family,
    )


def test_a_ready_connection_is_offered_whole_with_every_verdict_beside_it(tmp_path: Path) -> None:
    report = assess(stub(), CompatibilityQuestion(task=Task.SEGMENT), workspace_root=tmp_path)

    assert [(one.task, one.prompt, one.produces) for one in report.offers] == [
        (Task.SEGMENT, POINT, frozenset({GeometryType.POLYGON}))
    ]
    assert report.reasons == ()
    assert report.admission.state is AdmissionState.UNREVIEWED
    assert report.runtime is not None and report.runtime.supported
    assert report.weights is WeightsAvailability.AVAILABLE


def test_a_connection_nobody_set_up_is_undeclared_and_still_reports_its_runtime(
    tmp_path: Path,
) -> None:
    report = assess(stub(family=None), CompatibilityQuestion(), workspace_root=tmp_path)

    assert report.offers == ()
    assert report.reasons == (CompatibilityReason.UNDECLARED,)
    assert report.runtime is not None


def test_a_recorded_driver_that_is_not_installed_declares_nothing(tmp_path: Path) -> None:
    report = assess(
        stub(provider_id="gone"), CompatibilityQuestion(task=Task.SEGMENT), workspace_root=tmp_path
    )

    assert report.reasons == (CompatibilityReason.UNDECLARED,)


@pytest.mark.parametrize(
    ("question", "offered", "reason"),
    [
        (CompatibilityQuestion(task=Task.DETECT), (Task.DETECT,), None),
        (CompatibilityQuestion(prompt=TEXT), (Task.DETECT, Task.SEGMENT), None),
        (CompatibilityQuestion(task=Task.DETECT, prompt=POINT), (), "no_matching_offer"),
        (
            CompatibilityQuestion(task=Task.DETECT, geometries=frozenset({GeometryType.MASK})),
            (),
            "geometry_not_for_task",
        ),
        (
            CompatibilityQuestion(
                prompt=TEXT, geometries=frozenset({GeometryType.MASK, GeometryType.OBB})
            ),
            (Task.SEGMENT,),
            None,
        ),
    ],
)
def test_a_negotiated_endpoint_answers_only_its_own_tuples(
    tmp_path: Path,
    question: CompatibilityQuestion,
    offered: tuple[Task, ...],
    reason: str | None,
) -> None:
    report = assess(hosted(offers_family(TWO_OFFERS)), question, workspace_root=tmp_path)

    assert tuple(one.task for one in report.offers) == offered
    assert report.reasons == (() if reason is None else (CompatibilityReason(reason),))
    assert report.runtime is not None and report.runtime.supported
    assert report.weights is None


def test_a_narrowing_removes_and_says_so(tmp_path: Path) -> None:
    report = assess(
        hosted(offers_family(TWO_OFFERS)),
        CompatibilityQuestion(task=Task.DETECT),
        workspace_root=tmp_path,
        narrowing=frozenset({(Task.SEGMENT, TEXT)}),
    )

    assert report.offers == ()
    assert report.reasons == (CompatibilityReason.NARROWED_OUT,)


def test_a_legacy_endpoint_is_assessed_through_the_same_adapter(tmp_path: Path) -> None:
    report = assess(
        hosted("text_detect"), CompatibilityQuestion(prompt=TEXT), workspace_root=tmp_path
    )

    assert {(one.task, one.produces) for one in report.offers} == {
        (Task.DETECT, frozenset({GeometryType.BBOX})),
        (Task.SEGMENT, frozenset({GeometryType.POLYGON})),
    }


def test_the_runtime_verdict_says_no_device_was_looked_for(tmp_path: Path) -> None:
    report = assess(stub(), CompatibilityQuestion(), workspace_root=tmp_path)

    assert report.runtime is not None and report.runtime.device_checked is False


def test_a_caller_holding_an_admission_verdict_passes_it_through(tmp_path: Path) -> None:
    denied = AdmissionVerdict(state=AdmissionState.DENIED, reason="weights licence")

    report = assess(
        stub(), CompatibilityQuestion(task=Task.SEGMENT), workspace_root=tmp_path, admission=denied
    )

    assert report.admission == denied
    assert report.compatible
