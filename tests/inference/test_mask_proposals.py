"""A model mask proposal is accepted and edited without its pixels or provenance moving."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.inference.test_prelabel import Fixture
from tests.inference.test_proposals import OfferedPool

from visionset.inference import DEFAULT_MINIMUM_CONFIDENCE, propose
from visionset.kernel.domain import (
    AcceptIntent,
    GeometryType,
    InferenceProvenance,
    LabelClass,
    MaskGeometry,
    ModelCapability,
    PredictedRegion,
    ServedCapability,
    ServedFamily,
    Task,
    mask_from_rows,
)
from visionset.kernel.services import AnnotationService, ProposalService

WIDTH, HEIGHT = 12, 8
ROAD = LabelClass(name="road", geometries=(GeometryType.MASK,))
CAR = LabelClass(name="car", geometries=(GeometryType.MASK,))
MASKS = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.SEGMENT,
            prompt=ModelCapability.CLASS_LIST,
            produces=frozenset({GeometryType.MASK}),
        ),
    )
)


def _rows(lit: set[tuple[int, int]]) -> MaskGeometry:
    return mask_from_rows([[(x, y) in lit for x in range(WIDTH)] for y in range(HEIGHT)])


RING = _rows(
    {(x, y) for x in range(WIDTH) for y in range(HEIGHT)}
    - {(x, y) for x in range(2, WIDTH - 2) for y in range(2, HEIGHT - 2)}
)
BLOBS = _rows({(0, 0), (1, 0), (WIDTH - 1, HEIGHT - 1), (5, 4)})
EDITED = _rows({(x, y) for x in range(3, 9) for y in range(3, 6)})


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(
        tmp_path,
        classes=(ROAD, CAR),
        asset_size=(WIDTH, HEIGHT),
        regions=(
            PredictedRegion(label="road", confidence=0.9, geometry=RING),
            PredictedRegion(label="car", confidence=0.8, geometry=BLOBS),
        ),
    )
    fixture.pool = OfferedPool(MASKS, regions=fixture.pool.regions)
    yield fixture
    fixture.close()


def test_one_accepted_mask_keeps_its_pixels_and_how_it_was_made_through_a_human_edit(
    world: Fixture,
) -> None:
    asset = world.assets[0]
    proposed = propose(
        world.workspace,
        job_id=world.job_id,
        asset_id=asset,
        connection_id=world.connection.id,
        pool=world.pool,  # type: ignore[arg-type]
    )
    by_class = {one.label_class: one for one in proposed.proposals}
    assert set(by_class) == {"road", "car"}
    assert world.annotations_on(asset) == []

    accepted = ProposalService(world.workspace).accept(
        world.job_id, proposed.origin, [by_class["road"]], intent=AcceptIntent.REVIEWED
    )

    (stored,) = world.annotations_on(asset)
    how = InferenceProvenance(
        model_id="acme/detector",
        model_revision="abc123",
        task=Task.SEGMENT,
        prompt=ModelCapability.CLASS_LIST,
        runtime="http",
        minimum_confidence=DEFAULT_MINIMUM_CONFIDENCE,
    )
    assert [one.id for one in accepted.written] == [stored.id] == [by_class["road"].id]
    assert (stored.label_class, stored.geometry, stored.provenance) == ("road", RING, "model")
    assert (stored.model_ref, stored.inference) == ("acme/detector@abc123", how)

    AnnotationService(world.workspace).update(
        world.job_id, [stored.model_copy(update={"geometry": EDITED, "inference": None})]
    )

    (edited,) = world.annotations_on(asset)
    assert edited.id == stored.id
    assert edited.geometry == EDITED
    assert (edited.provenance, edited.model_ref, edited.confidence, edited.inference) == (
        "model",
        stored.model_ref,
        stored.confidence,
        how,
    )
