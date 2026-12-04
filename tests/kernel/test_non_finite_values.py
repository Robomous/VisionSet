"""A coordinate JSON cannot carry is refused where the value is built, not stored."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    Annotation,
    Attribute,
    BboxGeometry,
    Cuboid3DGeometry,
    KeypointsGeometry,
    ObbGeometry,
    PointPrompt,
    PolygonGeometry,
    Polyline3DGeometry,
    PolylineGeometry,
)

Build = Callable[[float], Any]


def _annotation(**fields: Any) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class="a",
        schema_version=1,
        geometry=BboxGeometry(x=0, y=0, width=1, height=1),
        provenance="human",
        **fields,
    )


BUILDERS: dict[str, Build] = {
    "bbox.x": lambda v: BboxGeometry(x=v, y=0, width=1, height=1),
    "bbox.y": lambda v: BboxGeometry(x=0, y=v, width=1, height=1),
    "bbox.width": lambda v: BboxGeometry(x=0, y=0, width=v, height=1),
    "bbox.height": lambda v: BboxGeometry(x=0, y=0, width=1, height=v),
    "obb.cx": lambda v: ObbGeometry(cx=v, cy=0, width=1, height=1, angle=0),
    "obb.angle": lambda v: ObbGeometry(cx=0, cy=0, width=1, height=1, angle=v),
    "polygon.points": lambda v: PolygonGeometry(points=[(0, 0), (1, v), (2, 2)]),
    "polyline.points": lambda v: PolylineGeometry(points=[(0, 0), (v, 1)]),
    "polyline_3d.points": lambda v: Polyline3DGeometry(points=[(0, 0, 0), (1, v, 1)]),
    "keypoints.points": lambda v: KeypointsGeometry(points=[(0, v)]),
    "cuboid_3d.center": lambda v: Cuboid3DGeometry(center=(v, 0, 0), size=(1, 1, 1), yaw=0),
    "cuboid_3d.size": lambda v: Cuboid3DGeometry(center=(0, 0, 0), size=(v, 1, 1), yaw=0),
    "cuboid_3d.yaw": lambda v: Cuboid3DGeometry(center=(0, 0, 0), size=(1, 1, 1), yaw=v),
    "annotation.confidence": lambda v: _annotation(confidence=v),
    "annotation.attribute": lambda v: _annotation(attributes={"score": v}),
    "attribute.default": lambda v: Attribute(name="score", kind="number", default=v),
    "point_prompt.positive": lambda v: PointPrompt(positive=[(v, 0)]),
    "point_prompt.negative": lambda v: PointPrompt(positive=[(0, 0)], negative=[(0, v)]),
}


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")], ids=str)
@pytest.mark.parametrize("field", BUILDERS)
def test_a_non_finite_number_is_refused(field: str, value: float) -> None:
    with pytest.raises(ValidationError):
        BUILDERS[field](value)


@pytest.mark.parametrize("field", BUILDERS)
def test_the_same_builder_accepts_a_finite_number(field: str) -> None:
    BUILDERS[field](0.5)
