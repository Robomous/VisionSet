"""Depth from a model: offered per checkpoint on metric evidence, attached as a depth map (#1714).

The drivers here are stand-ins, so the gate and the path an answer takes are
exercised on both halves of the inference matrix and nothing below loads a
model; the one shipped depth driver has its own suite, ``test_tipsv2_depth``.
"""

from __future__ import annotations

from array import array
from collections.abc import Iterator, Mapping
from dataclasses import replace
from math import isnan
from pathlib import Path

import pytest
from tests.kernel.test_admission import REVISION, evidence, item
from tests.kernel.test_depth import Rig

from visionset.inference import (
    OutputSelection,
    ProviderPool,
    depth_admission_of,
    estimate_depth,
    offers_for,
    registry,
    resolve_offers,
)
from visionset.inference.registry import Discovery
from visionset.kernel import (
    DepthResolutionMismatch,
    DepthWouldReplaceSupplied,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.domain import (
    AdmissionState,
    AssetDepthEstimate,
    ConnectionSetupState,
    ConnectionType,
    CuratedModel,
    DepthDeclaration,
    DepthLoss,
    DepthLossKind,
    DepthOrigin,
    DepthRaster,
    DepthSemantics,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    NoPrompt,
    PredictionRequest,
    ServedCapability,
    ServedFamily,
    Task,
)
from visionset.kernel.ports import Provider, Runner

FAMILY = "acme_depth"
MODEL = "acme/depth-metric"
DEPTH = ServedCapability(task=Task.DEPTH, prompt=ModelCapability.UNPROMPTED)
DETECT = ServedCapability(
    task=Task.DETECT, prompt=ModelCapability.TEXT_DETECT, produces=frozenset({GeometryType.BBOX})
)


def declaration(semantics: DepthSemantics = DepthSemantics.METRIC) -> DepthDeclaration:
    return DepthDeclaration(
        semantics=semantics,
        evidence=item(
            source=f"https://huggingface.co/{MODEL}/blob/{REVISION}/config.json", license=None
        ),
    )


def curated(depth: DepthDeclaration | None) -> CuratedModel:
    return CuratedModel(
        model_id=MODEL,
        model_revision=REVISION,
        family=FAMILY,
        hint="a metric depth model",
        evidence=evidence(),
        depth=depth,
    )


class Estimator:
    def __init__(self, width: int, height: int, conversions: tuple[DepthLoss, ...] = ()) -> None:
        self.size = (width, height)
        self.conversions = conversions
        self.asked: list[PredictionRequest] = []

    def estimate_depth(self, request: PredictionRequest) -> Iterator[AssetDepthEstimate]:
        self.asked.append(request)
        width, height = self.size
        for target in request.targets:
            values = array("f", [1.5 + index for index in range(width * height)])
            yield AssetDepthEstimate(
                asset_id=target.asset_id,
                model_ref=f"{MODEL}@{REVISION}",
                depth=DepthRaster(width=width, height=height, values=values),
                conversions=self.conversions,
            )


class DepthDriver:
    provider_id = "test-depth"

    def __init__(
        self, depth: DepthDeclaration | None, offers: tuple[ServedCapability, ...] = (DEPTH,)
    ) -> None:
        self.families: Mapping[str, ServedFamily] = {FAMILY: ServedFamily(offers=offers)}
        self.curated = (curated(depth),)

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> Runner:
        return Estimator(4, 3)


class Pool(ProviderPool):
    def __init__(self, runner: object) -> None:
        super().__init__()
        self.runner = runner

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> Runner:
        return self.runner  # type: ignore[return-value]


def install(monkeypatch: pytest.MonkeyPatch, driver: Provider) -> None:
    monkeypatch.setattr(
        registry, "_REGISTERED", [Discovery(providers={driver.provider_id: driver}, skipped=())]
    )


def connection(**overrides: object) -> InferenceConnection:
    fields: dict[str, object] = {
        "name": "depth",
        "connection_type": ConnectionType.LOCAL,
        "model_id": MODEL,
        "model_revision": REVISION,
        "model_family": FAMILY,
        "setup_state": ConnectionSetupState.READY,
        "device": "cpu",
        "precision": "fp32",
    }
    fields.update(overrides)
    return InferenceConnection.model_validate(fields)


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.close()


def stored(rig: Rig, found: InferenceConnection) -> InferenceConnection:
    with rig.workspace.unit_of_work() as uow:
        return uow.inference_connections.add(found)


# --- the per-checkpoint gate --------------------------------------------------


def test_a_curated_metric_checkpoint_is_offered_depth(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, DepthDriver(declaration()))
    assert depth_admission_of(connection()).state is AdmissionState.ADMITTED
    assert offers_for(connection()) == (DEPTH,)


@pytest.mark.parametrize(
    ("depth", "state"),
    [
        (None, AdmissionState.PENDING),
        (declaration(DepthSemantics.RELATIVE), AdmissionState.DENIED),
        (declaration(DepthSemantics.INVERSE), AdmissionState.DENIED),
    ],
    ids=["undeclared", "relative", "inverse"],
)
def test_a_checkpoint_not_declared_metric_keeps_its_other_offers_and_loses_depth(
    monkeypatch: pytest.MonkeyPatch, depth: DepthDeclaration | None, state: AdmissionState
) -> None:
    install(monkeypatch, DepthDriver(depth, offers=(DEPTH, DETECT)))
    assert depth_admission_of(connection()).state is state
    assert offers_for(connection()) == (DETECT,)


@pytest.mark.parametrize(
    "overrides",
    [
        {"model_revision": "0" * 40},
        {"model_id": "acme/depth-typed-in"},
        {"model_family": "other"},
        {
            "connection_type": ConnectionType.HTTP,
            "endpoint_url": "https://example.invalid/v1",
            "provider_id": "test-depth",
            "device": None,
            "precision": None,
        },
    ],
    ids=["another revision", "another model", "another family", "an endpoint"],
)
def test_only_the_exact_local_checkpoint_is_offered_depth(
    monkeypatch: pytest.MonkeyPatch, overrides: dict[str, object]
) -> None:
    install(monkeypatch, DepthDriver(declaration(), offers=(DEPTH, DETECT)))
    elsewhere = connection(**overrides)
    assert depth_admission_of(elsewhere).state is not AdmissionState.ADMITTED
    assert DEPTH not in offers_for(elsewhere)


# --- pre-labeling never asks for depth ------------------------------------------


def test_a_pre_label_run_refuses_depth_even_when_admitted() -> None:
    family = ServedFamily(offers=(DEPTH, DETECT))
    with pytest.raises(UnsupportedTask, match="never with annotations"):
        resolve_offers(family, OutputSelection(task=Task.DEPTH), connection_name="depth")


def test_a_depth_only_model_cannot_pre_label() -> None:
    with pytest.raises(UnsupportedTask, match="never pre-labeled as annotations"):
        resolve_offers(ServedFamily(offers=(DEPTH,)), OutputSelection(), connection_name="depth")


@pytest.mark.parametrize("prompt", [None, ModelCapability.UNPROMPTED])
def test_a_run_asking_for_everything_leaves_the_depth_offer_out(
    prompt: ModelCapability | None,
) -> None:
    classify = ServedCapability(
        task=Task.CLASSIFY,
        prompt=ModelCapability.UNPROMPTED,
        produces=frozenset({GeometryType.CLASSIFICATION_TAG}),
    )
    resolved = resolve_offers(
        ServedFamily(offers=(DEPTH, classify)),
        OutputSelection(prompt=prompt),
        connection_name="depth",
    )
    assert resolved.offers == (classify,)
    assert resolved.tasks == (Task.CLASSIFY,)


def test_a_depth_offer_never_answers_for_a_model_that_labels_nothing_from_a_schema() -> None:
    """Without the depth offer set aside, ``unprompted`` would answer this pose model's
    run with a depth offer that writes no shape, rather than naming the pose pairing."""
    pose = ServedCapability(
        task=Task.POSE,
        prompt=ModelCapability.BOX_SUGGEST,
        produces=frozenset({GeometryType.KEYPOINTS}),
    )
    with pytest.raises(UnsupportedPrompt, match="runs a pose model"):
        resolve_offers(
            ServedFamily(offers=(DEPTH, pose)), OutputSelection(), connection_name="depth"
        )


# --- the answer becomes the asset's depth map -----------------------------------


def test_an_admitted_model_attaches_its_answer_as_the_depth_map(
    monkeypatch: pytest.MonkeyPatch, rig: Rig
) -> None:
    install(monkeypatch, DepthDriver(declaration()))
    found = stored(rig, connection())
    runner = Estimator(4, 3)
    attached = estimate_depth(
        rig.workspace,
        project_id=rig.project.id,
        asset_id=rig.image.id,
        connection_id=found.id,
        pool=Pool(runner),
    )
    assert attached.depth.source == f"{MODEL}@{REVISION}"
    assert attached.depth.origin is DepthOrigin.ESTIMATED
    assert attached.losses == ()
    assert (attached.depth.width, attached.depth.height) == (4, 3)
    assert list(rig.depths.read(rig.project.id, rig.image.id).values) == [
        1.5 + index for index in range(12)
    ]
    (asked,) = runner.asked
    assert asked.prompt == NoPrompt()
    assert asked.task is Task.DEPTH
    assert [target.asset_id for target in asked.targets] == [rig.image.id]


@pytest.mark.parametrize("held", [DepthOrigin.MEASURED, DepthOrigin.IMPORTED])
def test_an_estimate_over_a_supplied_map_is_refused_before_the_model_runs(
    monkeypatch: pytest.MonkeyPatch, rig: Rig, held: DepthOrigin
) -> None:
    install(monkeypatch, DepthDriver(declaration()))
    found = stored(rig, connection())
    supplied = DepthRaster(width=4, height=3, values=array("f", [9.0] * 12))
    rig.depths.attach(rig.project.id, rig.image.id, supplied, origin=held)
    runner = Estimator(4, 3)

    with pytest.raises(DepthWouldReplaceSupplied):
        estimate_depth(
            rig.workspace,
            project_id=rig.project.id,
            asset_id=rig.image.id,
            connection_id=found.id,
            pool=Pool(runner),
        )
    assert runner.asked == []
    assert rig.depths.get(rig.project.id, rig.image.id).origin is held

    replaced = estimate_depth(
        rig.workspace,
        project_id=rig.project.id,
        asset_id=rig.image.id,
        connection_id=found.id,
        pool=Pool(runner),
        replace_supplied=True,
    )
    assert replaced.depth.origin is DepthOrigin.ESTIMATED
    assert rig.depths.read(rig.project.id, rig.image.id).values[0] == 1.5


def test_an_answer_off_the_asset_grid_is_refused_not_resampled(
    monkeypatch: pytest.MonkeyPatch, rig: Rig
) -> None:
    install(monkeypatch, DepthDriver(declaration()))
    found = stored(rig, connection())
    with pytest.raises(DepthResolutionMismatch):
        estimate_depth(
            rig.workspace,
            project_id=rig.project.id,
            asset_id=rig.image.id,
            connection_id=found.id,
            pool=Pool(Estimator(8, 6)),
        )
    with rig.workspace.unit_of_work() as uow:
        assert uow.asset_depths.get(rig.image.id) is None


@pytest.mark.parametrize(
    "depth",
    [None, declaration(DepthSemantics.RELATIVE), declaration(DepthSemantics.INVERSE)],
    ids=["undeclared", "relative", "inverse"],
)
def test_a_model_not_admitted_for_depth_is_refused_before_it_runs(
    monkeypatch: pytest.MonkeyPatch, rig: Rig, depth: DepthDeclaration | None
) -> None:
    install(monkeypatch, DepthDriver(depth))
    found = stored(rig, connection())
    runner = Estimator(4, 3)
    with pytest.raises(UnsupportedTask, match="not admitted for depth"):
        estimate_depth(
            rig.workspace,
            project_id=rig.project.id,
            asset_id=rig.image.id,
            connection_id=found.id,
            pool=Pool(runner),
        )
    assert runner.asked == []
    with rig.workspace.unit_of_work() as uow:
        assert uow.asset_depths.get(rig.image.id) is None


def test_a_model_that_does_not_answer_depth_is_refused(
    monkeypatch: pytest.MonkeyPatch, rig: Rig
) -> None:
    install(monkeypatch, DepthDriver(declaration(), offers=(DETECT,)))
    found = stored(rig, connection())
    with pytest.raises(UnsupportedTask, match="does not answer depth"):
        estimate_depth(
            rig.workspace,
            project_id=rig.project.id,
            asset_id=rig.image.id,
            connection_id=found.id,
            pool=Pool(Estimator(4, 3)),
        )


def test_a_runner_that_is_not_a_depth_estimator_is_refused(
    monkeypatch: pytest.MonkeyPatch, rig: Rig
) -> None:
    install(monkeypatch, DepthDriver(declaration()))
    found = stored(rig, connection())
    with pytest.raises(UnsupportedTask, match="no depth estimator"):
        estimate_depth(
            rig.workspace,
            project_id=rig.project.id,
            asset_id=rig.image.id,
            connection_id=found.id,
            pool=Pool(object()),
        )


def test_invalid_pixels_in_an_answer_stay_invalid(
    monkeypatch: pytest.MonkeyPatch, rig: Rig
) -> None:
    class Holey(Estimator):
        def estimate_depth(self, request: PredictionRequest) -> Iterator[AssetDepthEstimate]:
            for answer in super().estimate_depth(request):
                values = array("f", answer.depth.values)
                values[0] = float("nan")
                yield AssetDepthEstimate(
                    asset_id=answer.asset_id,
                    model_ref=answer.model_ref,
                    depth=DepthRaster(width=4, height=3, values=values),
                )

    install(monkeypatch, DepthDriver(declaration()))
    found = stored(rig, connection())
    attached = estimate_depth(
        rig.workspace,
        project_id=rig.project.id,
        asset_id=rig.image.id,
        connection_id=found.id,
        pool=Pool(Holey(4, 3)),
    )
    assert attached.depth.valid_pixel_count == 11
    assert isnan(rig.depths.read(rig.project.id, rig.image.id).values[0])


def test_the_conversion_an_adapter_made_is_reported_with_the_attach(
    monkeypatch: pytest.MonkeyPatch, rig: Rig
) -> None:
    resampled = DepthLoss(kind=DepthLossKind.MODEL_RESAMPLED, reason="answered at 2 by 2")

    class Resampling(Estimator):
        def estimate_depth(self, request: PredictionRequest) -> Iterator[AssetDepthEstimate]:
            for answer in super().estimate_depth(request):
                yield replace(answer, conversions=(resampled,))

    install(monkeypatch, DepthDriver(declaration()))
    found = stored(rig, connection())
    attached = estimate_depth(
        rig.workspace,
        project_id=rig.project.id,
        asset_id=rig.image.id,
        connection_id=found.id,
        pool=Pool(Resampling(4, 3)),
    )
    assert attached.losses == (resampled,)
