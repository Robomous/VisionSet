"""Schema-dependent annotation validation without workspace state."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from uuid import uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel import (
    DisallowedGeometry,
    InvalidAnnotation,
    InvalidAttributeValue,
    LabelClassNotInSchema,
    MissingRequiredAttribute,
    UnknownAttribute,
)
from visionset.kernel.domain import (
    AnnotationSchema,
    Attribute,
    AttributeValue,
    BboxGeometry,
    Geometry,
    GeometryType,
    KeypointSpec,
    LabelClass,
    PolygonGeometry,
    validate_schema_annotation,
)

CAR = LabelClass(
    name="car",
    geometries=(GeometryType.BBOX,),
    attributes=(Attribute(name="occluded", kind="boolean", required=True),),
)
SCHEMA = AnnotationSchema(project_id=uuid4(), version=2, classes=(CAR,))
TRIANGLE = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]


@pytest.mark.parametrize(
    ("label_class", "geometry", "attributes", "error"),
    [
        pytest.param(
            "car",
            BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
            {"occluded": False},
            None,
            id="accepts-a-matching-annotation",
        ),
        pytest.param(
            "truck",
            BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
            {"occluded": False},
            LabelClassNotInSchema,
            id="refuses-a-class-outside-the-schema",
        ),
        pytest.param(
            "car",
            PolygonGeometry(points=TRIANGLE),
            {"occluded": False},
            DisallowedGeometry,
            id="refuses-a-geometry-the-class-does-not-allow",
        ),
        pytest.param(
            "car",
            BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
            {"occluded": False, "colour": "red"},
            UnknownAttribute,
            id="refuses-an-attribute-the-class-does-not-declare",
        ),
        pytest.param(
            "car",
            BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
            {},
            MissingRequiredAttribute,
            id="refuses-a-missing-required-attribute",
        ),
        pytest.param(
            "car",
            BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
            {"occluded": "yes"},
            InvalidAttributeValue,
            id="refuses-an-attribute-value-of-the-wrong-type",
        ),
    ],
)
def test_a_schema_validator_reuses_the_annotation_write_rules(
    label_class: str,
    geometry: Geometry,
    attributes: Mapping[str, AttributeValue],
    error: type[InvalidAnnotation] | None,
) -> None:
    """A change that skips any schema rule makes its corresponding row pass unexpectedly."""
    if error is None:
        validate_schema_annotation(
            label_class=label_class,
            geometry=geometry,
            attributes=attributes,
            schema=SCHEMA,
        )
    else:
        with pytest.raises(error):
            validate_schema_annotation(
                label_class=label_class,
                geometry=geometry,
                attributes=attributes,
                schema=SCHEMA,
            )


HALF = "x\ud83d"


def test_text_utf8_cannot_encode_is_refused_as_an_attribute_value() -> None:
    sign = LabelClass(
        name="sign",
        geometries=(GeometryType.BBOX,),
        attributes=(Attribute(name="text", kind="string"),),
    )
    schema = AnnotationSchema(project_id=uuid4(), version=1, classes=(sign,))
    box = BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0)

    validate_schema_annotation(
        label_class="sign", geometry=box, attributes={"text": "x\U0001f697"}, schema=schema
    )
    with pytest.raises(InvalidAttributeValue, match="unpaired Unicode surrogate"):
        validate_schema_annotation(
            label_class="sign", geometry=box, attributes={"text": HALF}, schema=schema
        )


@pytest.mark.parametrize(
    "build",
    [
        lambda: LabelClass(name=HALF, geometries=(GeometryType.BBOX,)),
        lambda: Attribute(name=HALF, kind="string"),
        lambda: Attribute(name="a", kind="select", options=("ok", HALF)),
        lambda: Attribute(name="a", kind="string", default=HALF),
        lambda: KeypointSpec(names=("nose", HALF)),
    ],
    ids=["class", "attribute", "option", "default", "keypoint"],
)
def test_text_utf8_cannot_encode_is_refused_in_a_class(build: Callable[[], object]) -> None:
    with pytest.raises(ValidationError, match="unpaired Unicode surrogate"):
        build()
