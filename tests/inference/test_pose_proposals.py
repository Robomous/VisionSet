"""A model's pose proposal is reviewed, corrected and stored against the pinned skeleton."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.fixtures.pose import (
    COCO_NAMES,
    HEIGHT,
    INCOMPLETE,
    LOOSE,
    PERSON,
    PROPOSED,
    SPARSE,
    WIDTH,
)
from tests.inference.test_prelabel import Fixture
from tests.inference.test_proposals import OfferedPool

from visionset.inference import DEFAULT_MINIMUM_CONFIDENCE, propose
from visionset.inference.prelabel import pre_label
from visionset.inference.proposals import ProposalSet
from visionset.kernel import KeypointCountMismatch
from visionset.kernel.domain import (
    AcceptIntent,
    Annotation,
    GeometryType,
    InferenceProvenance,
    KeypointsGeometry,
    ModelCapability,
    PredictedRegion,
    ServedCapability,
    ServedFamily,
    Task,
    VertexVisibility,
)
from visionset.kernel.services import AnnotationService, ProposalService

V = VertexVisibility
POSES = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.POSE,
            prompt=ModelCapability.CLASS_LIST,
            produces=frozenset({GeometryType.KEYPOINTS}),
        ),
    )
)
HOW = InferenceProvenance(
    model_id="acme/detector",
    model_revision="abc123",
    task=Task.POSE,
    prompt=ModelCapability.CLASS_LIST,
    runtime="http",
    minimum_confidence=DEFAULT_MINIMUM_CONFIDENCE,
)


def _world(tmp_path: Path, *regions: PredictedRegion) -> Fixture:
    fixture = Fixture(
        tmp_path,
        classes=(PERSON, LOOSE),
        asset_size=(WIDTH, HEIGHT),
        regions=regions,
        produces=frozenset({GeometryType.KEYPOINTS}),
    )
    fixture.pool = OfferedPool(POSES, regions=fixture.pool.regions)
    return fixture


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Fixture]:
    fixture = _world(
        tmp_path,
        PredictedRegion(label="person", confidence=PROPOSED["incomplete"], geometry=INCOMPLETE),
        PredictedRegion(label="person", confidence=PROPOSED["sparse"], geometry=SPARSE),
    )
    yield fixture
    fixture.close()


def _propose(world: Fixture) -> ProposalSet:
    return propose(
        world.workspace,
        job_id=world.job_id,
        asset_id=world.assets[0],
        connection_id=world.connection.id,
        pool=world.pool,  # type: ignore[arg-type]
    )


def test_two_people_are_proposed_with_every_slot_in_order_and_nothing_written(
    world: Fixture,
) -> None:
    proposed = _propose(world)

    assert [(one.label_class, one.geometry, one.task) for one in proposed.proposals] == [
        ("person", INCOMPLETE, Task.POSE),
        ("person", SPARSE, Task.POSE),
    ]
    assert [one.confidence for one in proposed.proposals] == list(PROPOSED.values())
    assert world.annotations_on(world.assets[0]) == []


def test_one_accepted_pose_keeps_its_slots_states_and_provenance_through_a_correction(
    world: Fixture,
) -> None:
    asset = world.assets[0]
    proposed = _propose(world)
    first = proposed.proposals[0]

    ProposalService(world.workspace).accept(
        world.job_id, proposed.origin, [first], intent=AcceptIntent.REVIEWED
    )
    (stored,) = world.annotations_on(asset)
    assert (stored.id, stored.geometry, stored.provenance) == (first.id, INCOMPLETE, "model")
    assert (stored.model_ref, stored.confidence, stored.inference) == (
        "acme/detector@abc123",
        PROPOSED["incomplete"],
        HOW,
    )

    wrist = COCO_NAMES.index("left_wrist")
    ankle = COCO_NAMES.index("left_ankle")
    points = list(INCOMPLETE.points)
    points[ankle] = (351.0, 362.0)
    states = list(INCOMPLETE.visibility or ())
    states[wrist] = V.VISIBLE
    states[ankle] = V.OCCLUDED
    corrected = KeypointsGeometry(points=points, visibility=tuple(states))
    AnnotationService(world.workspace).update(
        world.job_id, [stored.model_copy(update={"geometry": corrected, "inference": None})]
    )

    (edited,) = world.annotations_on(asset)
    assert edited.id == stored.id
    assert edited.geometry == corrected
    assert edited.geometry.visibility[COCO_NAMES.index("right_ankle")] is V.UNLABELED
    assert (edited.provenance, edited.model_ref, edited.confidence, edited.inference) == (
        "model",
        stored.model_ref,
        stored.confidence,
        HOW,
    )


@pytest.fixture
def one_malformed(tmp_path: Path) -> Iterator[Fixture]:
    short = KeypointsGeometry(points=list(INCOMPLETE.points[:5]))
    fixture = _world(
        tmp_path,
        PredictedRegion(label="person", confidence=0.8, geometry=short),
        PredictedRegion(label="person", confidence=PROPOSED["incomplete"], geometry=INCOMPLETE),
    )
    yield fixture
    fixture.close()


def test_a_pose_that_does_not_fit_the_skeleton_is_discarded_never_proposed(
    one_malformed: Fixture,
) -> None:
    proposed = _propose(one_malformed)

    assert [one.geometry for one in proposed.proposals] == [INCOMPLETE]
    assert proposed.regions_discarded == 1


def test_a_pose_that_does_not_fit_the_skeleton_does_not_refuse_a_pre_label_run(
    one_malformed: Fixture,
) -> None:
    outcome = pre_label(
        one_malformed.workspace,
        job_id=one_malformed.job_id,
        connection_id=one_malformed.connection.id,
        pool=one_malformed.pool,  # type: ignore[arg-type]
    )

    stored = one_malformed.annotations_on(one_malformed.assets[0])
    assert [one.geometry for one in stored] == [INCOMPLETE]
    assert outcome.regions_discarded == len(one_malformed.assets)


def test_a_hand_written_pose_of_another_count_is_refused_naming_the_skeleton(
    world: Fixture,
) -> None:
    short = KeypointsGeometry(points=list(INCOMPLETE.points[:5]))
    stored = Annotation(
        asset_id=world.assets[0],
        label_class="person",
        schema_version=1,
        geometry=short,
        provenance="human",
    )

    with pytest.raises(KeypointCountMismatch, match="names 17 keypoints"):
        AnnotationService(world.workspace).add(world.job_id, [stored])
    assert world.annotations_on(world.assets[0]) == []
