"""Per-class confidence floors on a pre-label run and on proposals (#1757)."""

from __future__ import annotations

import math
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.inference.test_classify_label_policy import CLASSIFIER, FOG, NIGHT, RAIN, ClassifierPool
from tests.inference.test_prelabel import (
    SIGN,
    FakeModelProvider,
    FakeProviderPool,
    Fixture,
    _region,
)

from visionset.inference import (
    DEFAULT_MINIMUM_CONFIDENCE,
    PreLabelParameters,
    ProposalSet,
    pre_label,
    pre_label_recorded,
    prepare_job_launch,
    propose,
)
from visionset.kernel import (
    InvalidConfidenceFloor,
    LabelClassNotInSchema,
    PreLabelRunConflict,
    ProposalMismatch,
)
from visionset.kernel.adapters._mappers import inference_provenance_id
from visionset.kernel.domain import (
    PRE_LABEL_CLASS_CONFIDENCE_KEY,
    PRE_LABEL_JOB_TYPE,
    AcceptIntent,
    AssetPrediction,
    AssetProgress,
    BackgroundJob,
    BboxGeometry,
    GeometryType,
    InferenceConnection,
    InferenceProvenance,
    LabelClass,
    LabelPolicy,
    ModelCapability,
    PredictedRegion,
    PredictionRequest,
    ProposalOrigin,
    Task,
    pre_label_job_payload,
    pre_label_run_differences,
    proposal_id,
)
from visionset.kernel.services import ProposalService
from visionset.wire import proposal_set

CAR = LabelClass(name="car", geometries=(GeometryType.BBOX,))
BUS = LabelClass(name="bus", geometries=(GeometryType.BBOX,))
TRAM = LabelClass(name="tram", geometries=(GeometryType.BBOX,))


class RecordingProvider(FakeModelProvider):
    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        assert isinstance(self._pool, RecordingPool)
        self._pool.asked.append(request)
        yield from super().predict(request)


class RecordingPool(FakeProviderPool):
    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self.asked: list[PredictionRequest] = []
        self.built = 0

    def get(self, connection: object, *, workspace_root: Path) -> object:
        self.built += 1
        return RecordingProvider(self)


def _fixture(tmp_path: Path, regions: tuple[PredictedRegion, ...]) -> Fixture:
    fixture = Fixture(tmp_path, "floors", classes=(CAR, BUS, TRAM, SIGN), asset_count=1)
    fixture.pool = RecordingPool(regions=regions)
    return fixture


def _written(fixture: Fixture, **options: object) -> dict[str, float | None]:
    pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,  # type: ignore[arg-type]
        **options,  # type: ignore[arg-type]
    )
    return {
        one.label_class: None if one.inference is None else one.inference.minimum_confidence
        for one in fixture.annotations_on(fixture.assets[0])
    }


@pytest.fixture
def detected(tmp_path: Path) -> Iterator[Fixture]:
    fixture = _fixture(tmp_path, (_region("car", 0.4), _region("bus", 0.7), _region("tram", 0.6)))
    yield fixture
    fixture.close()


def test_a_score_equal_to_its_class_floor_is_kept_and_below_it_is_not(tmp_path: Path) -> None:
    for case0, (score, floor, kept) in enumerate(
        [
            (0.6, 0.6, True),
            (0.6, 0.6000000001, False),
            (0.6, 0.5999999999, True),
            (0.0, 0.0, True),
            (1.0, 1.0, True),
            (0.9999, 1.0, False),
            (0.0, 0.0001, False),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        fixture = _fixture(case_dir, (_region("car", score),))
        try:
            written = _written(
                fixture, minimum_confidence=0.0, class_minimum_confidence={"car": floor}
            )
            assert ("car" in written) is kept
        finally:
            fixture.close()


def test_a_class_floor_replaces_the_run_floor_for_that_class_alone(detected: Fixture) -> None:
    written = _written(
        detected, minimum_confidence=0.5, class_minimum_confidence={"car": 0.3, "bus": 0.8}
    )
    assert written == {"car": 0.3, "tram": 0.5}


def test_the_model_is_asked_at_the_lowest_floor_in_play(detected: Fixture) -> None:
    _written(detected, minimum_confidence=0.5, class_minimum_confidence={"car": 0.3, "bus": 0.8})
    assert {one.minimum_confidence for one in detected.pool.asked} == {0.3}  # type: ignore[attr-defined]


def test_every_label_records_the_floor_that_admitted_it(detected: Fixture) -> None:
    written = _written(detected, minimum_confidence=0.35, class_minimum_confidence={"bus": 0.65})
    assert written == {"bus": 0.65, "car": 0.35, "tram": 0.35}


@pytest.mark.parametrize("floors", [None, {}])
def test_without_a_map_the_run_is_the_run_it_always_was(
    tmp_path: Path, floors: dict[str, float] | None
) -> None:
    fixture = _fixture(tmp_path, (_region("car", 0.4), _region("bus", 0.7), _region("tram", 0.6)))
    try:
        written = _written(fixture, minimum_confidence=0.5, class_minimum_confidence=floors)
        assert written == {"bus": 0.5, "tram": 0.5}
        assert {one.minimum_confidence for one in fixture.pool.asked} == {0.5}  # type: ignore[attr-defined]
    finally:
        fixture.close()


def test_a_class_without_a_floor_falls_back_to_the_default_floor(detected: Fixture) -> None:
    written = _written(detected, class_minimum_confidence={"bus": 0.9})
    assert written == {"car": 0.35, "tram": 0.35}


def test_an_unknown_class_is_refused_before_any_inference(detected: Fixture) -> None:
    with pytest.raises(LabelClassNotInSchema, match="'plane'"):
        _written(detected, class_minimum_confidence={"plane": 0.5})
    assert detected.pool.calls == 0  # type: ignore[attr-defined]
    assert detected.annotations_on(detected.assets[0]) == []


def test_a_class_the_run_does_not_write_is_refused(detected: Fixture) -> None:
    with pytest.raises(InvalidConfidenceFloor, match="'sign'"):
        _written(detected, class_minimum_confidence={"sign": 0.5})
    assert detected.pool.calls == 0  # type: ignore[attr-defined]


def test_a_floor_that_is_not_a_finite_score_in_unit_range_is_refused(detected: Fixture) -> None:
    for value in [
        -0.01,
        1.01,
        math.nan,
        math.inf,
        -math.inf,
        True,
        "0.5",
        None,
    ]:
        with pytest.raises(InvalidConfidenceFloor, match="'car'"):
            _written(detected, class_minimum_confidence={"car": value})
        assert detected.pool.calls == 0  # type: ignore[attr-defined]


def test_a_floor_applies_through_the_recorded_entry_point(detected: Fixture) -> None:
    pre_label_recorded(
        detected.workspace,
        job_id=detected.job_id,
        connection_id=detected.connection.id,
        minimum_confidence=0.5,
        class_minimum_confidence={"bus": 0.9},
        pool=detected.pool,  # type: ignore[arg-type]
    )
    assert {one.label_class for one in detected.annotations_on(detected.assets[0])} == {"tram"}


class TopFirstProvider(FakeModelProvider):
    """Applies ``label_policy`` the way SigLIP does: the top tag first, the floor after."""

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        for answer in super().predict(request):
            regions = sorted(answer.regions, key=lambda one: one.confidence, reverse=True)
            if request.label_policy is LabelPolicy.SINGLE_LABEL:
                regions = regions[:1]
            yield answer.model_copy(
                update={
                    "regions": [
                        one for one in regions if one.confidence >= request.minimum_confidence
                    ]
                }
            )


class TopFirstPool(ClassifierPool):
    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        return TopFirstProvider(self)


def test_single_label_chooses_among_the_tags_that_cleared_their_own_floor(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, "tags", classes=(NIGHT, RAIN, FOG), asset_count=1)
    fixture.pool = TopFirstPool(
        CLASSIFIER,
        regions=(
            PredictedRegion.model_validate(
                {"label": "rain", "confidence": 0.3, "geometry": {"type": "classification_tag"}}
            ),
            PredictedRegion.model_validate(
                {"label": "night", "confidence": 0.2, "geometry": {"type": "classification_tag"}}
            ),
        ),
        produces=frozenset(),
    )
    try:
        written = _written(
            fixture,
            minimum_confidence=0.1,
            label_policy=LabelPolicy.SINGLE_LABEL,
            class_minimum_confidence={"rain": 0.5},
        )
        assert written == {"night": 0.1}
    finally:
        fixture.close()


def test_the_floors_are_part_of_what_a_run_is_asked() -> None:
    job, batch, connection = UUID(int=1), UUID(int=2), UUID(int=3)
    plain = pre_label_job_payload(job, batch, connection, 0.35)
    floors = pre_label_job_payload(
        job, batch, connection, 0.35, class_minimum_confidence={"car": 0.6}
    )
    assert PRE_LABEL_CLASS_CONFIDENCE_KEY not in plain
    assert floors[PRE_LABEL_CLASS_CONFIDENCE_KEY] == {"car": 0.6}
    assert pre_label_run_differences(plain, floors) == (PRE_LABEL_CLASS_CONFIDENCE_KEY,)
    assert pre_label_run_differences(floors, plain) == (PRE_LABEL_CLASS_CONFIDENCE_KEY,)
    assert pre_label_run_differences(floors, floors) == ()
    other = pre_label_job_payload(
        job, batch, connection, 0.35, class_minimum_confidence={"car": 0.61}
    )
    assert pre_label_run_differences(floors, other) == (PRE_LABEL_CLASS_CONFIDENCE_KEY,)
    reordered = pre_label_job_payload(
        job, batch, connection, 0.35, class_minimum_confidence={"bus": 0.1, "car": 0.6}
    )
    swapped = pre_label_job_payload(
        job, batch, connection, 0.35, class_minimum_confidence={"car": 0.6, "bus": 0.1}
    )
    assert pre_label_run_differences(reordered, swapped) == ()
    assert pre_label_job_payload(job, batch, connection, 0.35, class_minimum_confidence={}) == plain


def _live(fixture: Fixture, floors: dict[str, float] | None) -> None:
    row = fixture.workspace.job_queue.add_live(
        BackgroundJob(
            type=PRE_LABEL_JOB_TYPE,
            payload=pre_label_job_payload(
                fixture.job_id,
                fixture.batch.id,
                fixture.connection.id,
                0.35,
                class_minimum_confidence=floors,
            ),
        )
    )
    assert row is not None


def _launch(fixture: Fixture, floors: dict[str, float] | None) -> None:
    prepare_job_launch(
        fixture.workspace,
        fixture.job_id,
        PreLabelParameters(fixture.connection.id, class_minimum_confidence=floors),
        pool=fixture.pool,  # type: ignore[arg-type]
    )


def test_an_identical_request_joins_the_live_run(detected: Fixture) -> None:
    _live(detected, {"car": 0.6})
    _launch(detected, {"car": 0.6})


def test_a_request_without_floors_joins_a_live_run_without_floors(detected: Fixture) -> None:
    _live(detected, None)
    _launch(detected, None)
    _launch(detected, {})


@pytest.mark.parametrize(
    ("live", "asked"),
    [
        ({"car": 0.6}, {"car": 0.7}),
        ({"car": 0.6}, None),
        (None, {"car": 0.6}),
        ({"car": 0.6}, {"car": 0.6, "bus": 0.2}),
    ],
)
def test_a_request_differing_only_in_floors_does_not_join_a_live_run(
    detected: Fixture, live: dict[str, float] | None, asked: dict[str, float] | None
) -> None:
    _live(detected, live)
    with pytest.raises(PreLabelRunConflict, match=PRE_LABEL_CLASS_CONFIDENCE_KEY):
        _launch(detected, asked)


def test_a_floor_naming_a_class_the_schema_lacks_is_refused_by_the_launch(
    detected: Fixture,
) -> None:
    with pytest.raises(LabelClassNotInSchema):
        _launch(detected, {"plane": 0.5})


def test_a_provenance_record_without_a_floor_keeps_its_stored_identity() -> None:
    base = InferenceProvenance(model_id="acme/detector", model_revision="abc123")
    assert inference_provenance_id(base) == UUID("a8a2f4ec-ad69-5b2c-b109-084e4537e6de")
    assert inference_provenance_id(base) != inference_provenance_id(
        base.model_copy(update={"minimum_confidence": 0.5})
    )


# --- proposals -----------------------------------------------------------------


def _proposed(fixture: Fixture, **options: object) -> ProposalSet:
    return propose(
        fixture.workspace,
        job_id=fixture.job_id,
        asset_id=fixture.assets[0],
        connection_id=fixture.connection.id,
        pool=fixture.pool,  # type: ignore[arg-type]
        **options,  # type: ignore[arg-type]
    )


def _floors_accepted(fixture: Fixture, proposed: ProposalSet) -> dict[str, float | None]:
    ProposalService(fixture.workspace).accept(fixture.job_id, proposed.origin, proposed.proposals)
    return {
        one.label_class: None if one.inference is None else one.inference.minimum_confidence
        for one in fixture.annotations_on(fixture.assets[0])
    }


def test_a_proposal_scoring_its_class_floor_is_proposed_and_one_below_it_is_not(
    tmp_path: Path,
) -> None:
    for case0, (score, floor, kept) in enumerate(
        [
            (0.6, 0.6, True),
            (0.6, 0.6000000001, False),
            (0.0, 0.0, True),
            (1.0, 1.0, True),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        fixture = _fixture(case_dir, (_region("car", score),))
        try:
            proposed = _proposed(
                fixture, minimum_confidence=0.0, class_minimum_confidence={"car": floor}
            )
            assert [one.label_class for one in proposed.proposals] == (["car"] if kept else [])
        finally:
            fixture.close()


def test_a_proposal_class_floor_replaces_the_run_floor_and_rides_in_the_origin(
    detected: Fixture,
) -> None:
    floors = {"car": 0.3, "bus": 0.8}
    proposed = _proposed(detected, minimum_confidence=0.5, class_minimum_confidence=floors)

    assert {one.label_class for one in proposed.proposals} == {"car", "tram"}
    assert {one.minimum_confidence for one in detected.pool.asked} == {0.3}  # type: ignore[attr-defined]
    assert (proposed.origin.minimum_confidence, proposed.origin.class_minimum_confidence) == (
        0.5,
        floors,
    )
    assert detected.annotations_on(detected.assets[0]) == []
    assert detected.job().progress[detected.assets[0]] is AssetProgress.UNANNOTATED
    assert _floors_accepted(detected, proposed) == {"car": 0.3, "tram": 0.5}


def test_an_uncalibrated_score_is_cut_as_given_and_never_named_a_probability(
    detected: Fixture,
) -> None:
    proposed = _proposed(detected, class_minimum_confidence={"bus": 0.65})

    assert {one.label_class: one.confidence for one in proposed.proposals} == {
        "car": 0.4,
        "bus": 0.7,
        "tram": 0.6,
    }
    assert proposed.origin.minimum_confidence == DEFAULT_MINIMUM_CONFIDENCE
    served = str(proposal_set(proposed)).casefold()
    assert "probab" not in served
    assert "calibrat" not in served
    assert _floors_accepted(detected, proposed) == {
        "bus": 0.65,
        "car": DEFAULT_MINIMUM_CONFIDENCE,
        "tram": DEFAULT_MINIMUM_CONFIDENCE,
    }
    assert {
        one.label_class: one.confidence for one in detected.annotations_on(detected.assets[0])
    } == {"car": 0.4, "bus": 0.7, "tram": 0.6}
    assert detected.job().progress[detected.assets[0]] is AssetProgress.PRE_LABELED


def test_a_proposal_floor_that_cannot_mean_what_it_says_is_refused_before_any_model_loads(
    detected: Fixture,
) -> None:
    for floors, error in [
        ({"plane": 0.5}, LabelClassNotInSchema),
        ({"sign": 0.5}, InvalidConfidenceFloor),
        ({"car": 1.01}, InvalidConfidenceFloor),
        ({"car": math.nan}, InvalidConfidenceFloor),
    ]:
        with pytest.raises(error):
            _proposed(detected, class_minimum_confidence=floors)
        assert detected.pool.built == 0  # type: ignore[attr-defined]
        assert detected.pool.asked == []  # type: ignore[attr-defined]


def test_an_origin_without_floors_or_phrases_derives_the_ids_it_always_has() -> None:
    origin = ProposalOrigin(
        job_id=UUID(int=10),
        asset_id=UUID(int=11),
        content_hash="a" * 64,
        schema_version=2,
        connection_id=UUID(int=1),
        model_id="acme/detector",
        model_revision="abc123",
        model_ref="acme/detector@abc123",
        prompt=ModelCapability.TEXT_DETECT,
        task=Task.DETECT,
        runtime="http",
    )
    made = {
        "label_class": "car",
        "confidence": 0.8,
        "geometry": BboxGeometry(x=1, y=2, width=3, height=4),
        "task": Task.DETECT,
    }

    assert str(proposal_id(origin, **made)) == "3709a6d4-7009-567e-94b6-1a9e72f83748"  # type: ignore[arg-type]
    assert proposal_id(origin, **made) != proposal_id(  # type: ignore[arg-type]
        origin.model_copy(update={"minimum_confidence": 0.0}), **made
    )
    assert proposal_id(origin, **made) != proposal_id(  # type: ignore[arg-type]
        origin.model_copy(update={"class_minimum_confidence": {"car": 0.8}}), **made
    )

    def phrased(phrases: dict[str, str]) -> UUID:
        return proposal_id(origin.model_copy(update={"phrases": phrases}), **made)  # type: ignore[arg-type]

    assert phrased({"automobile": "car", "bus": "bus"}) == phrased(
        {"bus": "bus", "automobile": "car"}
    )
    assert phrased({"automobile": "car"}) != phrased({"sedan": "car"})
    assert phrased({"car": "car"}) != proposal_id(origin, **made)  # type: ignore[arg-type]


def _reissued(proposed: ProposalSet, origin: ProposalOrigin) -> ProposalSet:
    return ProposalSet(
        origin=origin,
        plan=proposed.plan,
        proposals=tuple(
            one.model_copy(
                update={
                    "id": proposal_id(
                        origin,
                        label_class=one.label_class,
                        confidence=one.confidence,
                        geometry=one.geometry,
                        task=one.task,
                    )
                }
            )
            for one in proposed.proposals
        ),
    )


def test_an_origin_minted_before_floors_were_recorded_is_still_accepted(
    detected: Fixture,
) -> None:
    proposed = _proposed(detected)
    older = _reissued(
        proposed,
        proposed.origin.model_copy(
            update={"minimum_confidence": None, "class_minimum_confidence": None}
        ),
    )

    assert _floors_accepted(detected, older) == {"bus": None, "car": None, "tram": None}


def test_a_proposal_whose_origin_floor_was_changed_is_refused(detected: Fixture) -> None:
    proposed = _proposed(detected, class_minimum_confidence={"car": 0.3})
    service = ProposalService(detected.workspace)
    lowered = proposed.origin.model_copy(update={"class_minimum_confidence": {"car": 0.1}})
    with pytest.raises(ProposalMismatch):
        service.accept(detected.job_id, lowered, proposed.proposals)

    raised = _reissued(
        proposed, proposed.origin.model_copy(update={"class_minimum_confidence": {"car": 0.5}})
    )
    with pytest.raises(ProposalMismatch, match="below the floor"):
        service.accept(
            detected.job_id, raised.origin, raised.proposals, intent=AcceptIntent.REVIEWED
        )
    assert detected.annotations_on(detected.assets[0]) == []
