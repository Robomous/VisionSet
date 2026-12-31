import json
import math
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from visionset.kernel.domain import (
    IMPLEMENTED_GEOMETRIES,
    Annotation,
    BboxGeometry,
    ClassificationGeometry,
    Cuboid3DGeometry,
    Geometry,
    GeometryType,
    KeypointsGeometry,
    LabelClass,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    Polyline3DGeometry,
    PolylineGeometry,
    VertexVisibility,
    mask_area,
    rasterize_polygon,
)
from visionset.kernel.domain.geometry import geometry_intersects_asset
from visionset.kernel.domain.ring_area import covered_area, shoelace_area

geometry_adapter: TypeAdapter[Geometry] = TypeAdapter(Geometry)

VARIANTS = [
    BboxGeometry(x=1.0, y=2.0, width=10.0, height=20.0),
    ObbGeometry(cx=10.0, cy=12.0, width=20.0, height=8.0, angle=0.4),
    PolygonGeometry(points=[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]),
    PolylineGeometry(points=[(0.0, 0.0), (10.0, 5.0), (20.0, 30.0)]),
    Polyline3DGeometry(points=[(-1.5, 1.2, 8.0), (-1.4, 1.2, 20.0)]),
    Cuboid3DGeometry(center=(-1.5, 0.8, 12.0), size=(4.2, 1.8, 1.5), yaw=0.3),
    MaskGeometry(size=(2, 3), counts="131N"),
    KeypointsGeometry(points=[(4.0, 4.0), (6.0, 2.0)]),
    ClassificationGeometry(),
]


def _annotation(geometry: Geometry) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class="car",
        schema_version=1,
        geometry=geometry,
        provenance="human",
    )


def test_each_variant_round_trips_through_json_unchanged() -> None:
    for geometry in VARIANTS:
        payload = geometry_adapter.dump_json(geometry)
        assert geometry_adapter.dump_json(geometry_adapter.validate_json(payload)) == payload


def test_each_variant_round_trips_nested_in_an_annotation() -> None:
    for geometry in VARIANTS:
        annotation = _annotation(geometry)
        payload = annotation.model_dump_json()
        rehydrated = Annotation.model_validate_json(payload)
        assert rehydrated == annotation
        assert rehydrated.model_dump_json() == payload


def test_discriminator_routes_to_the_right_variant() -> None:
    bbox = geometry_adapter.validate_python(
        {"type": "bbox", "x": 1.0, "y": 2.0, "width": 10.0, "height": 20.0}
    )
    assert isinstance(bbox, BboxGeometry)

    polygon = geometry_adapter.validate_python(
        {"type": "polygon", "points": [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0]]}
    )
    assert isinstance(polygon, PolygonGeometry)

    polyline = geometry_adapter.validate_python(
        {"type": "polyline", "points": [[0.0, 0.0], [10.0, 0.0]]}
    )
    assert isinstance(polyline, PolylineGeometry)

    assert isinstance(
        geometry_adapter.validate_python({"type": "classification_tag"}),
        ClassificationGeometry,
    )


def test_bbox_rejects_non_positive_width_and_height() -> None:
    for bad in [
        {"width": -1.0},
        {"height": -1.0},
        {"width": 0.0},
        {"height": 0.0},
    ]:
        data = {"type": "bbox", "x": 1.0, "y": 2.0, "width": 10.0, "height": 20.0, **bad}
        with pytest.raises(ValidationError, match="greater than 0"):
            geometry_adapter.validate_python(data)


def test_polygon_needs_at_least_three_points() -> None:
    for bad in [[], [(0.0, 0.0)], [(0.0, 0.0), (10.0, 0.0)]]:
        with pytest.raises(ValidationError, match="at least 3 items"):
            geometry_adapter.validate_python({"type": "polygon", "points": bad})


def test_polygon_accepts_three_points_without_checking_self_intersection() -> None:
    # M1 deliberately does not reject degenerate rings; documented in the model.
    bowtie = [(0.0, 0.0), (10.0, 10.0), (10.0, 0.0), (0.0, 10.0)]
    assert len(PolygonGeometry(points=bowtie).points) == 4


_SQUARE = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
_PENTAGON = [
    (50 + 40 * math.sin(k * math.tau / 5), 50 - 40 * math.cos(k * math.tau / 5)) for k in range(5)
]


@pytest.mark.parametrize(
    ("points", "area"),
    [
        pytest.param([(100, 100), (200, 200), (200, 100), (100, 200)], 5000.0, id="bow-tie"),
        # Crosses at (7.5, 7.5): lobes of 56.25 and 6.25, whose difference is 50.
        pytest.param([(0, 0), (10, 10), (10, 5), (0, 15)], 62.5, id="asymmetric bow-tie"),
        pytest.param([(0, 0), (4, 4), (8, 8), (2, 2)], 0.0, id="sloped back-and-forth"),
        pytest.param([(3, 5), (13, 5), (8, 5), (11, 5)], 0.0, id="level back-and-forth"),
        pytest.param([(0.1, 0.3), (0.7, 2.1), (0.1, 0.3), (0.7, 2.1)], 0.0, id="retraced edge"),
        pytest.param([(3, 3)] * 5, 0.0, id="one point"),
        pytest.param([*_SQUARE, *_SQUARE], 0.0, id="a square drawn twice"),
        pytest.param([*_SQUARE, (0, 0), (5, 0), (5, 5), (0, 5)], 75.0, id="a square within"),
        # Two unit squares meeting at (1, 1), wound the same way and opposite ways.
        pytest.param(
            [(0, 0), (1, 0), (1, 1), (2, 1), (2, 2), (1, 2), (1, 1), (0, 1)],
            2.0,
            id="touching vertex",
        ),
        pytest.param(
            [(0, 0), (1, 0), (1, 1), (1, 2), (2, 2), (2, 1), (1, 1), (0, 1)],
            2.0,
            id="crossing at a vertex",
        ),
        pytest.param(
            [(0, 0), (0, 0), (10, 10), (10, 0), (10, 0), (0, 10), (0, 0)],
            50.0,
            id="repeated points",
        ),
    ],
)
def test_the_covered_area_follows_the_even_odd_rule(
    points: list[tuple[float, float]], area: float
) -> None:
    turned = [(y, x) for x, y in reversed(points)]
    assert covered_area(points) == pytest.approx(area, abs=1e-12)
    assert covered_area(turned) == pytest.approx(area, abs=1e-12)

    scale = 20
    scaled = PolygonGeometry(points=[(x * scale, y * scale) for x, y in points])
    side = int(max(max(point) for point in scaled.points)) + 1
    lit = mask_area(rasterize_polygon(scaled, height=side, width=side))
    assert lit / scale**2 == pytest.approx(area, rel=0.01)


def test_a_pentagram_covers_its_points_and_not_its_middle() -> None:
    pentagram = [_PENTAGON[k * 2 % 5] for k in range(5)]
    inner = shoelace_area(_PENTAGON) / ((3 + math.sqrt(5)) / 2) ** 2

    assert covered_area(pentagram) == pytest.approx(shoelace_area(pentagram) - 2 * inner)


def test_a_ring_that_does_not_cross_itself_keeps_its_shoelace_area_to_the_bit() -> None:
    circle = [
        (500 + 400 * math.cos(k * math.tau / 997), 500 + 400 * math.sin(k * math.tau / 997))
        for k in range(997)
    ]
    concave = [(0.1, 0.2), (9.7, 0.3), (9.9, 8.1), (5.3, 1.7), (0.3, 7.9)]
    pinched = [(0.1, 0.1), (1.1, 0.1), (1.1, 1.3), (2.7, 1.3), (2.7, 2.9), (1.1, 1.3), (0.1, 1.3)]

    for ring in (circle, concave, pinched):
        assert covered_area(ring) == shoelace_area(ring)


def test_polyline_needs_at_least_two_points() -> None:
    for bad in [[], [(0.0, 0.0)]]:
        with pytest.raises(ValidationError, match="at least 2 items"):
            geometry_adapter.validate_python({"type": "polyline", "points": bad})


def test_polyline_refuses_a_path_with_no_length() -> None:
    # The analogue of the zero-area box: every point the same point describes
    # nothing. It is the ONLY degeneracy refused — see the model's docstring.
    with pytest.raises(ValidationError, match="no length"):
        geometry_adapter.validate_python({"type": "polyline", "points": [[5.0, 5.0], [5.0, 5.0]]})


def test_polyline_keeps_duplicate_points_inside_a_path_that_has_length() -> None:
    # Real digitizers and honest resampling both emit these, and they cost a
    # renderer nothing. Only the all-identical case is refused.
    doubled = [(0.0, 0.0), (5.0, 5.0), (5.0, 5.0), (10.0, 10.0)]
    assert len(PolylineGeometry(points=doubled).points) == 4


def test_a_polyline_is_not_the_polygon_with_the_same_points() -> None:
    # The ends stay apart: nothing joins the last point to the first, so the two
    # are different values even where the vertex list is identical.
    points = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]
    assert PolylineGeometry(points=points) != PolygonGeometry(points=points)
    assert PolylineGeometry(points=points).type != PolygonGeometry(points=points).type


def test_a_polyline_repeating_its_first_point_is_still_a_polyline() -> None:
    # A closed path is a legal polyline. The domain does not reinterpret it as a
    # polygon, because the caller said which one they meant.
    closed = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 0.0)]
    assert PolylineGeometry(points=closed).type is GeometryType.POLYLINE


def test_polyline_point_order_is_part_of_the_value() -> None:
    # Reversing a lane is a different annotation of the same pixels, so the two
    # must not compare equal. Nothing sorts the points on the way in.
    forward = [(0.0, 0.0), (10.0, 5.0), (20.0, 30.0)]
    assert PolylineGeometry(points=forward) != PolylineGeometry(points=list(reversed(forward)))


PATH = [(0.0, 0.0), (10.0, 5.0), (20.0, 30.0)]


def test_polyline_visibility_must_name_one_state_per_point() -> None:
    with pytest.raises(ValidationError, match="visibility names 2 vertices"):
        PolylineGeometry(points=PATH, visibility=(2, 2))
    with pytest.raises(ValidationError, match="visibility names 4 vertices"):
        PolylineGeometry(points=PATH, visibility=(2, 2, 2, 2))


def test_a_refused_visibility_is_located_at_the_field_and_the_offending_element() -> None:
    with pytest.raises(ValidationError) as bad_state:
        PolylineGeometry(points=PATH, visibility=(2, True, 2))
    assert [e["loc"] for e in bad_state.value.errors()] == [("visibility", 1)]
    with pytest.raises(ValidationError) as bad_length:
        PolylineGeometry(points=PATH, visibility=(2, 2))
    assert [e["loc"] for e in bad_length.value.errors()] == [("visibility",)]


def test_polyline_visibility_refuses_a_state_outside_the_three() -> None:
    with pytest.raises(ValidationError):
        PolylineGeometry(points=PATH, visibility=(0, 1, 3))


def test_polyline_visibility_reads_the_coco_integers() -> None:
    line = PolylineGeometry(points=PATH, visibility=(0, 1, 2))
    assert line.visibility == (
        VertexVisibility.UNLABELED,
        VertexVisibility.OCCLUDED,
        VertexVisibility.VISIBLE,
    )
    assert line.model_dump(mode="json")["visibility"] == [0, 1, 2]
    assert geometry_adapter.validate_json(line.model_dump_json()) == line


def test_unknown_visibility_is_not_all_visible() -> None:
    unknown = PolylineGeometry(points=PATH)
    assert unknown.visibility is None
    assert unknown != PolylineGeometry(points=PATH, visibility=(2, 2, 2))


def test_unknown_visibility_is_omitted_from_every_dump() -> None:
    line = PolylineGeometry(points=PATH)
    assert "visibility" not in line.model_dump()
    assert "visibility" not in line.model_dump(mode="json")
    assert "visibility" not in line.model_dump_json()
    assert "visibility" not in _annotation(line).model_dump(mode="json")["geometry"]


def test_a_vertex_state_is_only_ever_an_integer() -> None:
    for states in (
        "[true, 2, 2]",
        '["2", 2, 2]',
        "[1.0, 2, 2]",
        '["visible", 2, 2]',
    ):
        payload = (
            f'{{"type": "polyline", "points": [[0, 0], [10, 5], [20, 30]], "visibility": {states}}}'
        )
        with pytest.raises(ValidationError, match="is the integer 0, 1 or 2"):
            geometry_adapter.validate_json(payload)
            pytest.fail(f"{states!r} was accepted")
        with pytest.raises(ValidationError, match="is the integer 0, 1 or 2"):
            geometry_adapter.validate_python(json.loads(payload))
            pytest.fail(f"{states!r} was accepted")


def test_an_explicit_null_visibility_is_refused_and_an_absent_one_is_unknown() -> None:
    absent = {"type": "polyline", "points": [[0, 0], [10, 5], [20, 30]]}
    with pytest.raises(ValidationError, match="never null"):
        geometry_adapter.validate_python({**absent, "visibility": None})
    with pytest.raises(ValidationError, match="never null"):
        PolylineGeometry(points=PATH, visibility=None)
    line = geometry_adapter.validate_python(absent)
    assert isinstance(line, PolylineGeometry)
    assert line.visibility is None


def test_the_published_schema_never_offers_null_for_visibility() -> None:
    schema = PolylineGeometry.model_json_schema()
    assert schema["properties"]["visibility"] == {
        "items": {"$ref": "#/$defs/VertexVisibility"},
        "title": "Visibility",
        "type": "array",
    }
    assert "visibility" not in schema.get("required", [])


def test_a_moved_polyline_keeps_its_states_in_order() -> None:
    line = PolylineGeometry(points=PATH, visibility=(2, 1, 0))
    moved = line.through([(1.0, 1.0), (2.0, 2.0), (3.0, 4.0)])
    assert moved.visibility == line.visibility
    assert PolylineGeometry(points=PATH).through(PATH).visibility is None


def test_a_polyline_payload_written_before_visibility_existed_still_parses() -> None:
    old = '{"type": "polyline", "points": [[0.0, 0.0], [10.0, 5.0], [20.0, 30.0]]}'
    assert geometry_adapter.validate_json(old) == PolylineGeometry(points=PATH)


def test_the_domain_does_not_impose_one_format_s_ordering_rule() -> None:
    # TuSimple wants points sorted by ascending Y. That is enforced by the lanes
    # exporter, never here: a horizontal path is a perfectly good polyline, and a
    # domain that refused it would be encoding what a road is.
    horizontal = [(0.0, 50.0), (100.0, 50.0)]
    descending = [(0.0, 90.0), (10.0, 10.0)]
    assert PolylineGeometry(points=horizontal).points[0] == (0.0, 50.0)
    assert PolylineGeometry(points=descending).points[0] == (0.0, 90.0)


def test_an_unknown_geometry_tag_is_rejected() -> None:
    with pytest.raises(ValidationError, match="union_tag_invalid"):
        geometry_adapter.validate_python({"type": "hexagon"})


def test_variants_reject_fields_belonging_to_another_variant() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        geometry_adapter.validate_python(
            {"type": "bbox", "x": 1.0, "y": 2.0, "width": 10.0, "height": 20.0, "points": []}
        )
    with pytest.raises(ValidationError, match="extra_forbidden"):
        geometry_adapter.validate_python({"type": "classification_tag", "x": 1.0})


def test_geometry_is_immutable_once_validated() -> None:
    with pytest.raises(ValidationError):
        BboxGeometry(x=1.0, y=2.0, width=10.0, height=20.0).width = 30.0  # type: ignore[misc]


def test_discriminator_values_are_geometry_type_members() -> None:
    # The extension contract: a new variant must reuse a GeometryType member, so a
    # schema's allowed geometries and an annotation's geometry stay directly comparable.
    for geometry in VARIANTS:
        assert isinstance(geometry.type, GeometryType)
    assert {g.type for g in VARIANTS} <= set(GeometryType)


def test_geometry_type_is_comparable_to_a_label_class_without_translation() -> None:
    # This is the check AnnotationService performs, and it is per class: the rule
    # is membership in *this class's* `geometries`, not in
    # `SchemaService.allowed_geometries` (which is the union across a version's
    # classes, and would let a polygon through under a boxes-only class). The
    # discriminator's values are `GeometryType` members, so neither comparison
    # needs an adapter layer.
    label_class = LabelClass(name="car", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
    annotation = _annotation(BboxGeometry(x=1.0, y=2.0, width=10.0, height=20.0))
    assert annotation.geometry.type in label_class.geometries

    # The second member of the set, so the test would notice a membership check
    # that had quietly collapsed back into equality against the first.
    polygon = _annotation(PolygonGeometry(points=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]))
    assert polygon.geometry.type in label_class.geometries

    tagged = _annotation(ClassificationGeometry())
    assert tagged.geometry.type not in label_class.geometries


def test_implemented_geometries_names_exactly_the_variants_of_the_union() -> None:
    # Derived from the union rather than listed beside it, so appending a variant
    # widens it with no second edit. SchemaService refuses a class outside this set.
    from_the_union = {g.type for g in VARIANTS}
    expected = {
        GeometryType.BBOX,
        GeometryType.OBB,
        GeometryType.POLYGON,
        GeometryType.POLYLINE,
        GeometryType.POLYLINE_3D,
        GeometryType.CUBOID_3D,
        GeometryType.MASK,
        GeometryType.KEYPOINTS,
        GeometryType.CLASSIFICATION_TAG,
    }
    assert IMPLEMENTED_GEOMETRIES == from_the_union == expected == set(GeometryType)


def test_geometry_intersects_asset_skips_an_unmeasured_frame() -> None:
    box = BboxGeometry(x=200.0, y=100.0, width=10.0, height=10.0)
    assert geometry_intersects_asset(box, width=None, height=80)
    assert geometry_intersects_asset(box, width=100, height=None)


def test_geometry_intersects_asset_handles_every_supported_variant() -> None:
    for geometry, expected in (
        (BboxGeometry(x=-10, y=10, width=20, height=20), True),
        (BboxGeometry(x=100, y=10, width=5, height=20), False),
        (BboxGeometry(x=-5, y=10, width=5, height=20), False),
        (BboxGeometry(x=10, y=80, width=5, height=20), False),
        (BboxGeometry(x=10, y=-20, width=5, height=20), False),
        (BboxGeometry(x=99.75, y=10, width=5, height=20), True),
        (BboxGeometry(x=101, y=10, width=5, height=20), False),
        (PolylineGeometry(points=[(-10, 40), (110, 40)]), True),
        (PolylineGeometry(points=[(-10, -10), (-5, -5)]), False),
        (PolygonGeometry(points=[(-10, -10), (110, -10), (110, 90), (-10, 90)]), True),
        (PolygonGeometry(points=[(110, 90), (120, 90), (120, 100)]), False),
        (ClassificationGeometry(), True),
    ):
        assert geometry_intersects_asset(geometry, width=100, height=80) is expected, geometry


@pytest.mark.parametrize("size", [(100, 80), (None, None)])
def test_a_polygon_with_no_width_or_no_height_lands_on_no_frame(
    size: tuple[int | None, int | None],
) -> None:
    width, height = size
    for points, expected in (
        ([(5, 5), (9, 5), (20, 5)], False),
        ([(5, 5), (5, 9), (5, 20)], False),
        ([(5, 5), (9, 9), (20, 20)], True),
    ):
        # Parsed from a document, because stored rows and manifests must stay readable.
        polygon = geometry_adapter.validate_python({"type": "polygon", "points": points})
        assert geometry_intersects_asset(polygon, width=width, height=height) is expected, points


def test_geometry_intersects_asset_accepts_a_polygon_that_encloses_the_frame() -> None:
    polygon = PolygonGeometry(points=[(-10, -10), (110, -10), (110, 90), (-10, 90)])
    assert geometry_intersects_asset(polygon, width=100, height=80)
