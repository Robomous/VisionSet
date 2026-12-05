"""Whole-image tags through the schema-prompted paths: the classify floor, the label
policy, and never a second or competing tag."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.inference.test_prelabel import FakeModelProvider, Fixture
from tests.inference.test_proposals import OfferedPool

from visionset.inference import (
    DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE,
    DEFAULT_MINIMUM_CONFIDENCE,
    OutputSelection,
    detect,
    minimum_confidence_for,
    pre_label,
    pre_label_recorded,
    propose,
    resolve_offers,
)
from visionset.inference.prelabel import held_to_policy
from visionset.kernel import DuplicateClassificationTag, UnsupportedTask
from visionset.kernel.domain import (
    PRE_LABEL_CONFIDENCE_KEY,
    PRE_LABEL_JOB_TYPE,
    PRE_LABEL_LABEL_POLICY_KEY,
    AcceptIntent,
    Annotation,
    AssetPrediction,
    AssetProgress,
    BboxGeometry,
    ClassificationGeometry,
    GeometryType,
    InferenceConnection,
    LabelClass,
    LabelPolicy,
    ModelCapability,
    PredictedRegion,
    PredictionRequest,
    ServedCapability,
    ServedFamily,
    Task,
    pre_label_job_payload,
)
from visionset.kernel.services import ProposalService

CLASSIFIER = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.CLASSIFY,
            prompt=ModelCapability.TEXT_DETECT,
            produces=frozenset({GeometryType.CLASSIFICATION_TAG}),
        ),
    )
)
"""SigLIP 2's one offer: classify from words, in whole-image tags."""

DETECTOR = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.TEXT_DETECT,
            produces=frozenset({GeometryType.BBOX}),
        ),
    )
)

NIGHT = LabelClass(name="night", geometries=(GeometryType.CLASSIFICATION_TAG,))
RAIN = LabelClass(name="rain", geometries=(GeometryType.CLASSIFICATION_TAG,))
FOG = LabelClass(name="fog", geometries=(GeometryType.CLASSIFICATION_TAG,))


def _tag(label: str, confidence: float) -> PredictedRegion:
    return PredictedRegion(label=label, confidence=confidence, geometry=ClassificationGeometry())


SCORES = (_tag("rain", 0.02), _tag("night", 0.4), _tag("fog", 0.0005))
"""SigLIP-shaped scores: one strong, one weak but right, one absent."""


class RecordingProvider(FakeModelProvider):
    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        assert isinstance(self._pool, ClassifierPool)
        self._pool.asked.append(request)
        yield from super().predict(request)


class ClassifierPool(OfferedPool):
    def __init__(self, family: ServedFamily, **kwargs: object) -> None:
        super().__init__(family, **kwargs)
        self.asked: list[PredictionRequest] = []

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        return RecordingProvider(self)


@pytest.fixture
def tagged(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, "tags", classes=(NIGHT, RAIN, FOG))
    fixture.pool = ClassifierPool(CLASSIFIER, regions=SCORES, produces=frozenset())
    yield fixture
    fixture.close()


def _pool(fixture: Fixture) -> ClassifierPool:
    assert isinstance(fixture.pool, ClassifierPool)
    return fixture.pool


def _human_tag(fixture: Fixture, asset: UUID, label_class: str) -> None:
    fixture.annotations.add(
        fixture.job_id,
        [
            Annotation(
                asset_id=asset,
                label_class=label_class,
                schema_version=1,
                geometry=ClassificationGeometry(),
                provenance="human",
            )
        ],
    )


def _propose(fixture: Fixture, asset: UUID, **options: object):  # type: ignore[no-untyped-def]
    return propose(
        fixture.workspace,
        job_id=fixture.job_id,
        asset_id=asset,
        connection_id=fixture.connection.id,
        pool=fixture.pool,  # type: ignore[arg-type]
        **options,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("requested", "tasks", "expected"),
    [
        (None, (Task.CLASSIFY,), DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE),
        (None, (Task.DETECT,), DEFAULT_MINIMUM_CONFIDENCE),
        (None, (Task.CLASSIFY, Task.DETECT), DEFAULT_MINIMUM_CONFIDENCE),
        (None, (), DEFAULT_MINIMUM_CONFIDENCE),
        (0.5, (Task.CLASSIFY,), 0.5),
        (0.0, (Task.DETECT,), 0.0),
    ],
)
def test_the_classify_floor_applies_only_when_unset_and_the_run_only_classifies(
    requested: float | None, tasks: tuple[Task, ...], expected: float
) -> None:
    assert minimum_confidence_for(requested, tasks) == expected


def test_single_label_is_refused_for_a_run_that_finds_regions() -> None:
    with pytest.raises(UnsupportedTask, match="single_label"):
        resolve_offers(
            DETECTOR,
            OutputSelection(label_policy=LabelPolicy.SINGLE_LABEL),
            connection_name="dino",
        )
    resolved = resolve_offers(
        CLASSIFIER, OutputSelection(label_policy=LabelPolicy.SINGLE_LABEL), connection_name="sig"
    )
    assert resolved.tasks == (Task.CLASSIFY,)


def test_single_label_holds_a_model_to_one_tag_ties_to_the_first_and_leaves_regions() -> None:
    box = PredictedRegion(
        label="car", confidence=0.9, geometry=BboxGeometry(x=0, y=0, width=1, height=1)
    )
    regions = (_tag("a", 0.3), box, _tag("b", 0.7), _tag("c", 0.7))
    assert held_to_policy(regions, LabelPolicy.SINGLE_LABEL) == (box, regions[2])
    assert held_to_policy(regions, LabelPolicy.MULTI_LABEL) == regions


def test_a_proposal_of_a_classify_only_model_uses_the_classify_floor_by_default(
    tagged: Fixture,
) -> None:
    proposed = _propose(tagged, tagged.assets[0])

    (request,) = _pool(tagged).asked
    assert request.minimum_confidence == DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE
    assert request.label_policy is LabelPolicy.MULTI_LABEL
    assert [(one.label_class, one.task) for one in proposed.proposals] == [
        ("rain", Task.CLASSIFY),
        ("night", Task.CLASSIFY),
    ]


def test_a_floor_somebody_sets_is_the_floor_applied(tagged: Fixture) -> None:
    proposed = _propose(tagged, tagged.assets[0], minimum_confidence=0.35)
    assert _pool(tagged).asked[0].minimum_confidence == 0.35
    assert [one.label_class for one in proposed.proposals] == ["night"]


def test_single_label_proposes_only_the_top_tag_even_from_a_model_that_answers_more(
    tagged: Fixture,
) -> None:
    proposed = _propose(tagged, tagged.assets[0], label_policy=LabelPolicy.SINGLE_LABEL)

    assert _pool(tagged).asked[0].label_policy is LabelPolicy.SINGLE_LABEL
    assert [one.label_class for one in proposed.proposals] == ["night"]


def test_a_tag_the_asset_already_carries_is_not_proposed_again(tagged: Fixture) -> None:
    asset = tagged.assets[0]
    _human_tag(tagged, asset, "night")

    proposed = _propose(tagged, asset)

    assert [one.label_class for one in proposed.proposals] == ["rain"]
    assert proposed.regions_already_tagged == 1


def test_a_tag_a_model_already_wrote_is_not_proposed_again(tagged: Fixture) -> None:
    asset = tagged.assets[0]
    first = _propose(tagged, asset)
    ProposalService(tagged.workspace).accept(
        tagged.job_id, first.origin, first.proposals[:1], intent=AcceptIntent.REVIEWED
    )

    again = _propose(tagged, asset)

    assert [one.label_class for one in again.proposals] == ["night"]
    assert again.regions_already_tagged == 1


def test_single_label_proposes_nothing_on_an_asset_that_already_has_a_tag(
    tagged: Fixture,
) -> None:
    asset = tagged.assets[0]
    _human_tag(tagged, asset, "fog")

    proposed = _propose(tagged, asset, label_policy=LabelPolicy.SINGLE_LABEL)

    assert proposed.proposals == ()
    assert proposed.regions_already_tagged == 1
    assert [one.label_class for one in tagged.annotations_on(asset)] == ["fog"]


def test_accepting_a_tag_another_label_already_carries_is_refused_whole(tagged: Fixture) -> None:
    asset = tagged.assets[0]
    proposed = _propose(tagged, asset)
    _human_tag(tagged, asset, "night")

    with pytest.raises(DuplicateClassificationTag):
        ProposalService(tagged.workspace).accept(
            tagged.job_id, proposed.origin, proposed.proposals, intent=AcceptIntent.REVIEWED
        )
    assert [one.provenance for one in tagged.annotations_on(asset)] == ["human"]


def test_a_run_never_tags_a_frame_somebody_already_tagged(tagged: Fixture) -> None:
    touched, *untouched = tagged.assets
    _human_tag(tagged, touched, "night")

    outcome = pre_label(
        tagged.workspace,
        job_id=tagged.job_id,
        connection_id=tagged.connection.id,
        pool=tagged.pool,  # type: ignore[arg-type]
    )

    assert outcome.assets_labeled == len(untouched)
    assert [(one.label_class, one.provenance) for one in tagged.annotations_on(touched)] == [
        ("night", "human")
    ]
    assert tagged.job().progress[touched] is AssetProgress.ANNOTATED
    for asset in untouched:
        assert sorted(one.label_class for one in tagged.annotations_on(asset)) == ["night", "rain"]


def test_a_single_label_run_writes_one_tag_per_frame_and_records_the_floor_it_applied(
    tagged: Fixture,
) -> None:
    pre_label_recorded(
        tagged.workspace,
        job_id=tagged.job_id,
        connection_id=tagged.connection.id,
        label_policy=LabelPolicy.SINGLE_LABEL,
        pool=tagged.pool,  # type: ignore[arg-type]
    )

    for asset in tagged.assets:
        assert [one.label_class for one in tagged.annotations_on(asset)] == ["night"]
    with tagged.workspace.unit_of_work() as uow:
        (row,) = [one for one in uow.jobs.list() if one.type == PRE_LABEL_JOB_TYPE]
    assert row.payload[PRE_LABEL_CONFIDENCE_KEY] == DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE
    assert row.payload[PRE_LABEL_LABEL_POLICY_KEY] == "single_label"


def test_a_multi_label_payload_carries_no_policy_key() -> None:
    payload = pre_label_job_payload(
        UUID(int=1), UUID(int=2), UUID(int=3), 0.35, label_policy=LabelPolicy.MULTI_LABEL
    )
    assert PRE_LABEL_LABEL_POLICY_KEY not in payload


def test_a_single_label_run_of_a_detector_is_refused_before_a_runner_is_built(
    tagged: Fixture,
) -> None:
    pool = ClassifierPool(DETECTOR, regions=SCORES, produces=frozenset())
    with pytest.raises(UnsupportedTask):
        pre_label(
            tagged.workspace,
            job_id=tagged.job_id,
            connection_id=tagged.connection.id,
            label_policy=LabelPolicy.SINGLE_LABEL,
            pool=pool,  # type: ignore[arg-type]
        )
    assert pool.built == 0


def test_detect_all_refuses_a_classify_only_model_before_it_runs(tagged: Fixture) -> None:
    with pytest.raises(UnsupportedTask, match="classify only"):
        detect(
            tagged.workspace,
            project_id=tagged.project.id,
            asset_id=tagged.assets[0],
            connection_id=tagged.connection.id,
            label_class="night",
            allowed=(GeometryType.CLASSIFICATION_TAG,),
            pool=tagged.pool,  # type: ignore[arg-type]
        )
    assert _pool(tagged).asked == []
