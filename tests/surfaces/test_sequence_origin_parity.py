"""A propagation origin survives every surface's round trip, its earlier seeds included."""

from __future__ import annotations

from uuid import uuid4

from visionset.kernel.domain import (
    GeometryType,
    Keyframe,
    PropagationDirection,
    PropagationOrigin,
    SequenceRange,
)
from visionset.mcp.sequences import SequenceOriginInput
from visionset.server.sequence_models import PropagationOriginBody
from visionset.wire import sequence as wire


def test_an_origin_reads_back_unchanged_from_every_surface() -> None:
    source_id = uuid4()
    origin = PropagationOrigin(
        job_id=uuid4(),
        sequence=SequenceRange(source_id=source_id, start=0, end=7),
        direction=PropagationDirection.FORWARD,
        schema_version=1,
        label_class="car",
        seeds=(
            Keyframe(
                source_id=source_id,
                occurrence_id=uuid4(),
                position=1,
                asset_id=uuid4(),
                annotation_id=uuid4(),
                label_class="car",
                geometry_type=GeometryType.BBOX,
                revision="r1",
            ),
        ),
        connection_id=uuid4(),
        model_id="acme/video",
        model_revision="r1",
        model_ref="acme/video@r1",
        known=(uuid4(),),
        earlier_seeds=(uuid4(), uuid4()),
    )

    document = wire.origin(origin)
    rest = PropagationOriginBody.of(origin)

    assert rest.model_dump(mode="json") == document
    assert PropagationOrigin.model_validate(rest.asked()) == origin
    assert wire.origin_from(document) == origin
    read = SequenceOriginInput.model_validate(document)
    assert wire.origin_from(read.model_dump(mode="json")) == origin
