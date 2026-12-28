"""Object size and shape (#2066): exact values, honest exclusions, and thresholds that bind.

The pure measure runs over members built by hand on a 100x100 image. The service tests reuse the
trunk of `test_analytics_composition`, whose `sign` boxes are 10x8 on a0 (32x24), twice on a1
(64x48) and once on a2, which has no recorded size.
"""

from __future__ import annotations

import math
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_analytics_composition import (
    DATASET,
    RELEASE,
    Seeded,
    _drilled,
    _Label,
    _Member,
    _members,
    _rows,
    seeded,  # noqa: F401
)

from visionset.kernel import AnalyticsSelectionStale, AnalyticsTokenInvalid
from visionset.kernel.domain import (
    ANALYTICS_MAX_QUANTILE_ROWS,
    AnalyticsComparisonQuery,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsQuantiles,
    AnalyticsQuery,
    AnalyticsStatus,
    BboxGeometry,
    ClassificationGeometry,
    Cuboid3DGeometry,
    Geometry,
    GeometryThresholds,
    KeypointsGeometry,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    Polyline3DGeometry,
    PolylineGeometry,
    VertexVisibility,
    decode_token,
    encode_token,
    obb_corners,
)
from visionset.kernel.domain.rle import encode_counts
from visionset.kernel.domain.statistical_definitions import histogram_edges
from visionset.kernel.services import _analytics_curation, analytics_service
from visionset.kernel.services._analytics_composition import Measured
from visionset.kernel.services._analytics_geometry import geometry_distribution

ANOMALY = "geometry_anomaly"
METRIC = "geometry_distribution"


def _box(x: float, y: float, width: float, height: float) -> BboxGeometry:
    return BboxGeometry(x=x, y=y, width=width, height=height)


def _on(*geometries: Geometry, name: str = "thing", **fields: Any) -> _Member:
    labels = tuple(_Label(name, str(one.type), one) for one in geometries)
    return _Member(uuid4(), labels, **{"width": 100, "height": 100, **fields})


def _measure(
    members: list[_Member],
    group_by: str = "relative_box_area",
    bins: int = 2,
    filters: AnalyticsFilters | None = None,
    **thresholds: float,
) -> Measured:
    return geometry_distribution(
        members,  # type: ignore[arg-type]
        filters or AnalyticsFilters(),
        AnalyticsGroupBy(group_by),
        bins,
        thresholds=GeometryThresholds(**thresholds),
    )


def _only(group_by: str, *geometries: Geometry, **fields: Any) -> float | None:
    """The one value measured, read off the overall median."""
    measured = _measure([_on(*geometries, **fields)], group_by)
    assert measured.quantiles[0].annotations <= 1
    return measured.quantiles[0].p50


def _flags(geometry: Geometry, **knobs: Any) -> list[str]:
    values = _measure([_on(geometry)], ANOMALY, **knobs).values
    return [name for name, count in values.items() if count]


def _percentiles(row: AnalyticsQuantiles) -> tuple[float | None, ...]:
    return row.p5, row.p25, row.p50, row.p75, row.p95


# --- values --------------------------------------------------------------------------------


def test_each_measure_is_of_the_enclosing_box_in_asset_pixels() -> None:
    box = _box(10.0, 20.0, 40.0, 5.0)
    assert _only("width", box) == 40.0
    assert _only("height", box) == 5.0
    assert _only("aspect_ratio", box) == 8.0
    assert _only("aspect_ratio", _box(0.0, 0.0, 5.0, 40.0)) == 0.125
    assert _only("relative_box_area", box, width=50, height=80) == 200 / 4000

    triangle = PolygonGeometry(points=[(10.0, 10.0), (30.0, 10.0), (20.0, 50.0)])
    assert (_only("width", triangle), _only("height", triangle)) == (20.0, 40.0)


def test_a_box_keeps_its_stored_sides_and_nothing_is_rounded() -> None:
    assert (0.1 + 0.2) - 0.1 != 0.2
    assert _only("width", _box(0.1, 0.0, 0.2, 1.0)) == 0.2
    assert _only("height", _box(0.0, 0.1, 1.0, 0.2)) == 0.2
    assert _only("relative_box_area", _box(0.0, 0.0, 0.7, 0.3)) == 0.7 * 0.3 / 10_000


def test_relative_area_is_unclipped_and_does_not_change_with_the_scale() -> None:
    assert _only("relative_box_area", _box(-50.0, -50.0, 200.0, 200.0)) == 4.0
    small = _only("relative_box_area", _box(4.0, 4.0, 16.0, 12.0), width=64, height=48)
    large = _only("relative_box_area", _box(12.0, 12.0, 48.0, 36.0), width=192, height=144)
    assert small == large == 0.0625


def test_a_rotated_box_is_measured_by_its_enclosing_box_not_its_own_sides() -> None:
    turned = ObbGeometry(cx=50.0, cy=50.0, width=40.0, height=10.0, angle=math.pi / 4)
    side = 50 / math.sqrt(2)
    assert _only("width", turned) == pytest.approx(side, abs=1e-9)
    assert _only("aspect_ratio", turned) == pytest.approx(1.0, abs=1e-12)
    assert _flags(turned, max_aspect_ratio=3.9) == []
    assert _flags(ObbGeometry(cx=50.0, cy=50.0, width=40.0, height=10.0, angle=0.0)) == []
    assert _flags(
        ObbGeometry(cx=50.0, cy=50.0, width=40.0, height=10.0, angle=0.0), max_aspect_ratio=3.9
    ) == ["extreme_aspect_ratio"]


def test_mask_area_counts_foreground_and_its_box_is_another_number() -> None:
    # An L on a 4x4 grid, column-major: a full first column, then the bottom row.
    ell = MaskGeometry(size=(4, 4), counts=encode_counts([0, 4, 3, 1, 3, 1, 3, 1]))
    asset = {"width": 4, "height": 4}
    assert _only("mask_area", ell, **asset) == 7.0
    assert _only("relative_box_area", ell, **asset) == 1.0
    assert _only("width", ell, **asset) == 4.0


# --- exclusions ----------------------------------------------------------------------------

TAG = ClassificationGeometry()
CUBOID = Cuboid3DGeometry(center=(0.0, 0.0, 5.0), size=(1.0, 1.0, 1.0), yaw=0.0)
PATH_3D = Polyline3DGeometry(points=[(0.0, 0.0, 1.0), (1.0, 0.0, 1.0)])
EMPTY_MASK = MaskGeometry(size=(100, 100), counts=encode_counts([10_000]))
FOREIGN_MASK = MaskGeometry(size=(5, 5), counts=encode_counts([0, 5, 20]))
FULL_MASK = MaskGeometry(size=(100, 100), counts=encode_counts([0, 10_000]))
HIDDEN = KeypointsGeometry(points=[(1.0, 1.0)], visibility=(VertexVisibility.UNLABELED,))
FLAT = PolylineGeometry(points=[(10.0, 10.0), (30.0, 10.0)])
UPRIGHT = PolylineGeometry(points=[(10.0, 10.0), (10.0, 30.0)])
GOOD = _box(0.0, 0.0, 10.0, 10.0)


@pytest.mark.parametrize(
    "group_by", ["relative_box_area", "width", "height", "aspect_ratio", ANOMALY]
)
def test_what_has_no_box_is_missing_and_named_by_cause_and_shape(group_by: str) -> None:
    members = [_on(GOOD, TAG, TAG, CUBOID, PATH_3D, EMPTY_MASK, FOREIGN_MASK, HIDDEN)]
    measured = _measure(members, group_by)

    coverage = measured.coverage
    assert (coverage.total, coverage.measured, coverage.missing) == (8, 1, 7)
    assert measured.denominators[0].value == 1
    assert measured.reason == (
        "2 classification_tag annotation(s) with no image-plane extent; "
        "1 cuboid_3d annotation(s) with no image-plane extent; "
        "1 keypoints annotation(s) with no labelled pixel or vertex; "
        "1 mask annotation(s) whose size is not the asset's; "
        "1 mask annotation(s) with no labelled pixel or vertex; "
        "1 polyline_3d annotation(s) with no image-plane extent"
    )


def test_mask_area_covers_masks_only_and_names_the_rest() -> None:
    measured = _measure([_on(GOOD, TAG, EMPTY_MASK, FOREIGN_MASK, FULL_MASK)], "mask_area")

    coverage = measured.coverage
    assert (coverage.total, coverage.measured, coverage.missing) == (3, 1, 2)
    assert measured.quantiles[0].p50 == 10_000.0 and measured.quantiles[0].missing == 2
    assert measured.reason == (
        "1 bbox annotation(s) that are not masks; "
        "1 classification_tag annotation(s) that are not masks; "
        "1 mask annotation(s) whose size is not the asset's; "
        "1 mask annotation(s) with no labelled pixel or vertex"
    )


def test_an_unsized_asset_stops_what_needs_its_size_and_only_that() -> None:
    members = [_on(GOOD, FULL_MASK, width=None, height=None)]

    for group_by in ("relative_box_area", ANOMALY):
        measured = _measure(members, group_by)
        assert (measured.coverage.measured, measured.coverage.missing) == (0, 2), group_by
        assert measured.reason == (
            "1 bbox annotation(s) on an asset with no recorded width and height; "
            "1 mask annotation(s) on an asset with no recorded width and height"
        ), group_by
    for group_by in ("width", "height", "aspect_ratio"):
        measured = _measure(members, group_by)
        assert (measured.coverage.measured, measured.coverage.missing) == (1, 1), group_by
    assert _measure(members, "mask_area").coverage.missing == 1
    assert _measure([_on(GOOD, modality="point_cloud")]).coverage.missing == 1


def test_a_zero_height_has_no_aspect_ratio_and_a_zero_width_has_a_zero_one() -> None:
    measured = _measure([_on(FLAT, UPRIGHT)], "aspect_ratio")
    assert measured.quantiles[0].p50 == 0.0
    assert (measured.coverage.measured, measured.coverage.missing) == (1, 1)
    assert measured.reason == "1 polyline annotation(s) with zero height"
    assert _only("height", FLAT) == 0.0
    assert _only("width", UPRIGHT) == 0.0
    assert _only("relative_box_area", UPRIGHT) == 0.0


def test_a_measure_that_is_not_finite_is_missing_and_never_raises() -> None:
    huge = _box(0.0, 0.0, 1e200, 1e200)
    for group_by in ("relative_box_area", ANOMALY):
        measured = _measure([_on(huge, GOOD)], group_by)
        assert (measured.coverage.measured, measured.coverage.missing) == (1, 1), group_by
        assert measured.reason == "1 bbox annotation(s) whose measure is not finite", group_by
    wide = _measure([_on(_box(0.0, 0.0, 1.7e308, 1.0), GOOD)], "width", bins=64)
    assert wide.histogram is not None and all(map(math.isfinite, wide.histogram.edges))
    assert wide.histogram.counts == (1, *[0] * 62, 1)


def test_edges_near_the_largest_float_stay_finite_and_ordered() -> None:
    edges = histogram_edges([0.0, 1.7e308], 64)
    assert list(edges) == sorted(set(edges)) and edges[-1] == 1.7e308


# --- anomalies -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("geometry", "flags"),
    [
        (_box(0.0, 0.0, 3.0, 3.0), ["tiny"]),
        # 10 px of 10,000 is exactly the default 0.001, and 1 x 10 exactly the ratio of 10.
        (_box(0.0, 0.0, 1.0, 10.0), []),
        (_box(0.0, 0.0, 1.0, 9.99), ["tiny"]),
        (_box(0.0, 0.0, 60.0, 6.0), []),
        (_box(0.0, 0.0, 60.0, 5.9), ["extreme_aspect_ratio"]),
        (_box(0.0, 0.0, 5.9, 60.0), ["extreme_aspect_ratio"]),
        (FLAT, ["zero_side"]),
        (UPRIGHT, ["zero_side"]),
        (_box(80.0, 20.0, 30.0, 30.0), ["outside_image"]),
        (_box(-20.0, 0.0, 1.0, 2.0), ["tiny", "outside_image"]),
        (_box(-30.0, 0.0, 60.0, 1.0), ["extreme_aspect_ratio", "outside_image"]),
        (PolylineGeometry(points=[(-5.0, 5.0), (30.0, 5.0)]), ["zero_side", "outside_image"]),
        (GOOD, []),
    ],
)
def test_each_anomaly_flags_what_is_past_its_threshold_and_not_at_it(
    geometry: Geometry, flags: list[str]
) -> None:
    assert _flags(geometry) == flags


@pytest.mark.parametrize(
    ("at", "past"),
    [
        (_box(-0.01, 5.0, 20.0, 20.0), _box(-0.011, 5.0, 20.0, 20.0)),
        (_box(5.0, -0.01, 20.0, 20.0), _box(5.0, -0.011, 20.0, 20.0)),
        (_box(0.0, 5.0, 100.01, 20.0), _box(0.0, 5.0, 100.011, 20.0)),
        (_box(5.0, 0.0, 20.0, 100.01), _box(5.0, 0.0, 20.0, 100.011)),
    ],
)
def test_the_frame_tolerance_holds_at_every_edge(at: Geometry, past: Geometry) -> None:
    assert _flags(at) == []
    assert _flags(past) == ["outside_image"]


def test_a_rotation_that_touches_the_edge_is_not_outside() -> None:
    overshoot = 0
    for step in range(1, 60):
        angle = step / 40
        reach = (30 * abs(math.cos(angle)) + 10 * abs(math.sin(angle))) / 2
        turned = ObbGeometry(cx=reach, cy=50.0, width=30.0, height=10.0, angle=angle)
        overshoot += min(x for x, _ in obb_corners(turned)) < 0
        assert _flags(turned) == [], angle
    assert overshoot


def test_the_buckets_are_fixed_and_an_annotation_can_be_in_several() -> None:
    first = _on(_box(-20.0, 0.0, 1.0, 2.0), _box(0.0, 0.0, 2.0, 2.0), GOOD)
    second = _on(_box(90.0, 0.0, 30.0, 30.0), TAG)
    measured = _measure([first, second], ANOMALY)

    assert dict(measured.values) == {
        "tiny": 2,
        "extreme_aspect_ratio": 0,
        "zero_side": 0,
        "outside_image": 2,
    }
    assert measured.keys == tuple(measured.values)
    assert measured.assets["tiny"] == {first.asset_id}
    assert measured.assets["outside_image"] == {first.asset_id, second.asset_id}
    assert measured.assets["zero_side"] == frozenset()
    assert measured.denominators[0].value == 4 and measured.coverage.missing == 1
    assert measured.quantiles == () and measured.quantile_rows == 0 and measured.histogram is None


@pytest.mark.parametrize(
    ("name", "refused"),
    [
        ("min_relative_area", (-0.001, 1.001, math.nan, math.inf)),
        ("max_aspect_ratio", (0.999, 1000.1, math.nan, math.inf)),
    ],
)
def test_thresholds_are_bounded(name: str, refused: tuple[float, ...]) -> None:
    for value in refused:
        with pytest.raises(ValueError, match=name):
            GeometryThresholds(**{name: value})
    GeometryThresholds(min_relative_area=0.0, max_aspect_ratio=1.0)
    GeometryThresholds(min_relative_area=1.0, max_aspect_ratio=1000.0)


# --- histogram and quantiles ---------------------------------------------------------------


def _wide(*widths: float) -> tuple[Geometry, ...]:
    return tuple(_box(0.0, 0.0, one, 10.0) for one in widths)


def test_the_histogram_counts_annotations_and_the_distinct_assets_carrying_them() -> None:
    crowded, other = _on(*_wide(10.0, 11.0, 12.0)), _on(*_wide(12.0, 30.0))
    measured = _measure([crowded, other], "width", bins=4)

    assert measured.histogram is not None
    assert measured.histogram.edges == (10.0, 15.0, 20.0, 25.0, 30.0)
    assert measured.histogram.counts == (4, 0, 0, 1)
    assert dict(measured.values) == {"0": 4, "1": 0, "2": 0, "3": 1}
    assert measured.assets["0"] == {crowded.asset_id, other.asset_id}
    assert measured.assets["1"] == frozenset()
    assert measured.denominators[0].value == 5
    assert (measured.quantiles[0].annotations, measured.quantiles[0].assets) == (5, 2)


def test_quantiles_per_class_and_fold_match_the_values_worked_by_hand() -> None:
    members = [
        _on(*_wide(40.0, 10.0), name="cat", fold="train"),
        _on(*_wide(30.0, 20.0), name="cat", fold="train"),
        _on(*_wide(50.0), TAG, name="cat", fold="val"),
        _on(*_wide(100.0), name="ant", fold="train"),
        _on(TAG, name="scene", fold="val"),
    ]
    measured = _measure(members, "width")

    # n = 6 sits P5 at 0.25, P25 at 1.25, P50 at 2.5, P75 at 3.75 and P95 at 4.75.
    six = (12.5, 22.5, 35.0, 47.5, 87.5)
    cats = (12.0, 20.0, 30.0, 40.0, 48.0)
    four = (11.5, 17.5, 25.0, 32.5, 38.5)
    none = (None,) * 5
    rows = {(row.label_class, row.split): row for row in measured.quantiles}
    assert list(rows) == [
        (name, fold)
        for name in (None, "cat", "ant", "scene")
        for fold in (None, "train", "val", "test")
    ]
    assert {
        key: (row.annotations, row.missing, row.assets, _percentiles(row))
        for key, row in rows.items()
    } == {
        (None, None): (6, 2, 4, six),
        (None, "train"): (5, 0, 3, (12.0, 20.0, 30.0, 40.0, 88.0)),
        (None, "val"): (1, 2, 1, (50.0,) * 5),
        (None, "test"): (0, 0, 0, none),
        ("cat", None): (5, 1, 3, cats),
        ("cat", "train"): (4, 0, 2, four),
        ("cat", "val"): (1, 1, 1, (50.0,) * 5),
        ("cat", "test"): (0, 0, 0, none),
        ("ant", None): (1, 0, 1, (100.0,) * 5),
        ("ant", "train"): (1, 0, 1, (100.0,) * 5),
        ("ant", "val"): (0, 0, 0, none),
        ("ant", "test"): (0, 0, 0, none),
        ("scene", None): (0, 1, 0, none),
        ("scene", "train"): (0, 0, 0, none),
        ("scene", "val"): (0, 1, 0, none),
        ("scene", "test"): (0, 0, 0, none),
    }
    assert measured.quantile_rows == 16


def test_fold_rows_follow_the_filter_and_need_a_fold_in_the_scope() -> None:
    members = [_on(*_wide(10.0), fold="train"), _on(*_wide(20.0), fold=None)]
    whole = _measure(members, "width")
    assert whole.quantiles[0].annotations == 2 and whole.quantile_rows == 8

    train = _measure(members, "width", filters=AnalyticsFilters(splits=("train",)))
    assert [(row.label_class, row.split, row.annotations) for row in train.quantiles] == [
        (None, None, 1),
        (None, "train", 1),
        ("thing", None, 1),
        ("thing", "train", 1),
    ]
    unfolded = _measure([_on(*_wide(10.0))], "width")
    assert [(row.label_class, row.split) for row in unfolded.quantiles] == [
        (None, None),
        ("thing", None),
    ]


def test_equal_classes_are_ordered_by_name_and_the_rows_are_capped() -> None:
    names = [f"c{index:03d}" for index in range(ANALYTICS_MAX_QUANTILE_ROWS + 5)]
    members = [_on(*_wide(10.0), name=name) for name in reversed(names)]
    measured = _measure(members, "width")

    assert len(measured.quantiles) == ANALYTICS_MAX_QUANTILE_ROWS == 200
    assert measured.quantile_rows == len(names) + 1
    assert [row.label_class for row in measured.quantiles[1:]] == names[:199]


def test_nothing_measured_is_an_empty_answer_with_null_quantiles() -> None:
    measured = _measure([_on(TAG)], "width")
    assert measured.keys == () and measured.histogram is None
    assert measured.denominators[0].value == 0
    assert [_percentiles(row) for row in measured.quantiles] == [(None,) * 5] * 2


# --- the service ---------------------------------------------------------------------------

SIGNS = {"classes": ["sign"]}


@pytest.mark.parametrize("kind", [DATASET, RELEASE])
def test_every_grouping_is_served_and_drills_down_to_exactly_its_assets(
    seeded: Seeded,  # noqa: F811
    kind: Any,
) -> None:
    with executed_statements() as statements:
        for group_by in (
            "relative_box_area",
            "width",
            "height",
            "aspect_ratio",
            "mask_area",
            ANOMALY,
        ):
            result = seeded.query(METRIC, kind, group_by=group_by, bins=3)
            assert result.status is AnalyticsStatus.AVAILABLE and result.buckets, group_by
            assert result.unit == "annotations" and result.group_by == group_by
            _drilled(seeded, result)
    assert not [
        s for s in statements if s.split(None, 1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}
    ]

    areas = seeded.query(METRIC, kind, bins=2, filters=SIGNS)
    assert areas.group_by == "relative_box_area"
    assert areas.histogram is not None
    assert (areas.histogram.edges[0], areas.histogram.edges[-1]) == (80 / 3072, 80 / 768)
    assert _rows(areas) == [("0", 2, 1), ("1", 1, 1)]
    assert _members(seeded, areas) == {"0": seeded.ids(1), "1": seeded.ids(0)}
    assert areas.coverage is not None
    assert (areas.coverage.total, areas.coverage.missing) == (4, 1)
    folds = {row.split for row in areas.quantiles}
    assert folds == ({None} if kind is DATASET else {None, "train", "val", "test"})


def test_thresholds_change_the_anomalies_and_nothing_else(seeded: Seeded) -> None:  # noqa: F811
    loose = {"min_relative_area": 0.05, "max_aspect_ratio": 1.2}
    usual = seeded.query(METRIC, group_by=ANOMALY, filters=SIGNS)
    asked = seeded.query(METRIC, group_by=ANOMALY, filters=SIGNS, geometry_thresholds=loose)

    assert _rows(usual)[:2] == [("tiny", 0, 0), ("extreme_aspect_ratio", 0, 0)]
    assert _rows(asked)[:2] == [("tiny", 2, 1), ("extreme_aspect_ratio", 3, 2)]
    assert _members(seeded, asked)["tiny"] == seeded.ids(1)
    _drilled(seeded, asked)
    assert usual.provenance is not None and asked.provenance is not None
    assert usual.provenance.version == 1
    assert usual.provenance.thresholds == {
        "min_relative_area": 0.001,
        "max_aspect_ratio": 10.0,
        "frame_tolerance_px": 0.01,
    }
    assert asked.provenance.thresholds == {**loose, "frame_tolerance_px": 0.01}
    assert usual.provenance.params_hash != asked.provenance.params_hash
    cursor = seeded.query(METRIC, group_by=ANOMALY, limit=1).next_cursor
    with pytest.raises(AnalyticsTokenInvalid):
        seeded.query(METRIC, group_by=ANOMALY, limit=1, cursor=cursor, geometry_thresholds=loose)

    for metric, group_by in ((METRIC, "width"), ("image_dimensions", "width")):
        plain, given = (
            seeded.query(metric, group_by=group_by, **knobs)
            for knobs in ({}, {"geometry_thresholds": loose})
        )
        assert plain.provenance is not None and plain.provenance == given.provenance, metric
        assert plain.provenance.thresholds is None, metric
        assert plain.selection == given.selection, metric
        document = decode_token(plain.selection.token)  # type: ignore[union-attr]
        assert isinstance(document, dict)
        assert not {"geometry_thresholds", "algorithm"} & document.keys(), metric


def test_the_params_hash_of_the_existing_metrics_is_what_it_was() -> None:
    scope = {"kind": "dataset", "id": str(UUID(int=0))}
    for metric, group_by, digest in (
        (
            "class_counts",
            AnalyticsGroupBy.CLASS,
            "d2cfbade114e7b75289720481adc2988b4c2db50a14715e156703caa5252253d",
        ),
        (
            "image_dimensions",
            AnalyticsGroupBy.WIDTH,
            "57a10a0223cd30ccd68d6b57ff3e355f06b6dca87bb939c470bca2aa45971257",
        ),
    ):
        query = AnalyticsQuery.model_validate({"scope": scope, "metric": metric})
        algorithm = _analytics_curation.curation_algorithm(
            group_by, None, query.geometry_thresholds
        )
        assert query.params_hash(group_by, algorithm) == digest, metric


def test_a_token_that_no_longer_fits_its_algorithm_or_was_altered_is_refused(
    seeded: Seeded,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = seeded.service
    flagged = seeded.query(METRIC, group_by=ANOMALY).selection
    widths = seeded.query(METRIC, group_by="width").selection
    assert flagged is not None and widths is not None
    document, plain = decode_token(flagged.token), decode_token(widths.token)
    assert isinstance(document, dict) and isinstance(plain, dict)
    thresholds = document["geometry_thresholds"]
    assert thresholds == {"min_relative_area": 0.001, "max_aspect_ratio": 10.0}

    body, _, digest = flagged.token.partition(".")
    with pytest.raises(AnalyticsTokenInvalid):
        service.resolve_selection(f"{body[:-2]}AA.{digest}")
    moved = {**document, "geometry_thresholds": {**thresholds, "max_aspect_ratio": 2.0}}
    with pytest.raises(AnalyticsSelectionStale, match="thresholds or algorithm changed"):
        service.resolve_selection(encode_token(moved))
    bare = {key: value for key, value in document.items() if key != "geometry_thresholds"}
    for forged in (bare, {**plain, "geometry_thresholds": thresholds}):
        with pytest.raises(AnalyticsTokenInvalid, match="do not fit its grouping"):
            service.resolve_selection(encode_token(forged))

    monkeypatch.setattr(_analytics_curation, "GEOMETRY_VERSION", 2)
    with pytest.raises(AnalyticsSelectionStale, match="thresholds or algorithm changed"):
        service.resolve_selection(flagged.token)


def test_every_page_carries_the_same_quantiles_and_histogram(
    seeded: Seeded,  # noqa: F811
) -> None:
    whole = seeded.query(METRIC, group_by="width", bins=5)
    seen, cursor = [], None
    while True:
        page = seeded.query(METRIC, group_by="width", bins=5, limit=2, cursor=cursor)
        assert page.quantiles == whole.quantiles and page.quantile_rows == whole.quantile_rows
        assert page.histogram == whole.histogram
        seen += _rows(page)
        cursor = page.next_cursor
        if cursor is None:
            break
    assert whole.quantiles and seen == _rows(whole)


def _compare(seeded: Seeded, baseline: Any, proposed: Any, **knobs: Any) -> Any:  # noqa: F811
    return seeded.service.compare(
        AnalyticsComparisonQuery.model_validate(
            {"baseline": baseline, "proposed": proposed, "metric": METRIC, **knobs}
        )
    )


def test_a_comparison_judges_both_sides_by_its_thresholds_and_its_tokens_nest(
    seeded: Seeded,  # noqa: F811
) -> None:
    loose = {"min_relative_area": 0.05}
    knobs = {"group_by": ANOMALY, "filters": SIGNS, "geometry_thresholds": loose}
    trunk = {"scope": {"kind": "dataset", "id": seeded.fixture.dataset_id}}
    tiny = {
        kind: seeded.query(METRIC, kind, **knobs).buckets[0].selection.token
        for kind in (DATASET, RELEASE)
    }

    found = _compare(seeded, {"selection": tiny[DATASET]}, {"selection": tiny[RELEASE]}, **knobs)

    assert found.compatible, found.incompatibilities
    assert {one.key: (one.baseline, one.proposed, one.delta) for one in found.deltas}["tiny"] == (
        2,
        2,
        0,
    )
    for side in (found.baseline, found.proposed):
        assert side.provenance.thresholds["min_relative_area"] == 0.05
        _drilled(seeded, side)
        nested = seeded.service.resolve_selection(side.buckets[0].selection.token)
        assert {ref.asset_id for ref in nested.items} == seeded.ids(1)
    shared = seeded.service.resolve_selection(found.overlap.shared.token)
    assert {ref.asset_id for ref in shared.items} == seeded.ids(1)

    whole = _compare(seeded, trunk, trunk, **knobs)
    assert [one.field for one in whole.incompatibilities] == ["coverage"]


def test_the_shortest_token_a_comparison_judges_is_no_longer_than_one_it_mints(
    seeded: Seeded,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    knobs = {"group_by": ANOMALY, "geometry_thresholds": {"min_relative_area": 0.05}}
    side = {"selection": seeded.query(METRIC, **knobs).buckets[0].selection.token}
    judged: list[str] = []
    minted = analytics_service._minted
    monkeypatch.setattr(
        analytics_service, "_minted", lambda token: judged.append(token) or minted(token)
    )
    seeded.service._admit(
        AnalyticsComparisonQuery.model_validate(
            {"baseline": side, "proposed": side, "metric": METRIC, **knobs}
        )
    )
    _, *shortest = judged
    found = _compare(seeded, side, side, **knobs)
    whole = found.baseline.selection.token
    document, estimate = decode_token(whole), decode_token(shortest[0])
    assert isinstance(document, dict) and isinstance(estimate, dict)

    assert len(shortest) == 2
    for name in ("algorithm", "geometry_thresholds", "within"):
        assert estimate[name] == document[name], name
    assert len(shortest[0]) <= min(
        len(token) for token in (whole, *(one.selection.token for one in found.baseline.buckets))
    )
