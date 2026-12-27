"""Composition and geometry metrics (#1851): exact totals, exact drill-down, honest coverage.

Six promoted assets over the conformance schema, sized by hand:

| asset | size  | labels                                   |
| ----- | ----- | ---------------------------------------- |
| a0    | 32x24 | sign bbox, lane polygon, road mask, tag  |
| a1    | 64x48 | sign bbox, sign bbox, face keypoints     |
| a2    | none  | sign bbox                                |
| a3    | 32x24 | none                                     |
| a4    | 64x24 | centerline polyline, plate obb           |
| a5    | 32x24 | none                                     |
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import pytest
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_analytics_service import _other_dataset
from tests.kernel.test_annotation_conformance import ANNOTATED, Fixture, _valid

from visionset.kernel import AnalyticsSelectionStale, AnalyticsTokenInvalid
from visionset.kernel.domain import (
    ANALYTICS_MAX_BINS,
    ANALYTICS_MIN_BINS,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsStatus,
    Annotation,
    AssetReview,
    BboxGeometry,
    ClassificationGeometry,
    Cuboid3DGeometry,
    Geometry,
    KeypointsGeometry,
    MaskGeometry,
    SplitRecipe,
    VertexVisibility,
    canonical_bytes,
    decode_token,
    encode_token,
)
from visionset.kernel.domain.rle import encode_counts
from visionset.kernel.domain.statistical_definitions import histogram_edges
from visionset.kernel.services import AnalyticsService
from visionset.kernel.services._analytics_composition import (
    extent,
    image_dimensions,
    spatial_distribution,
)
from visionset.kernel.services.analytics_service import CATALOGUE

DATASET = AnalyticsScopeKind.DATASET
RELEASE = AnalyticsScopeKind.RELEASE
OBJECTS = {0: 4, 1: 3, 2: 1, 3: 0, 4: 2, 5: 0}


@dataclass
class Seeded:
    fixture: Fixture
    a: list[UUID]
    release: UUID

    @property
    def service(self) -> AnalyticsService:
        return AnalyticsService(self.fixture.workspace)

    def query(
        self, metric: str, kind: AnalyticsScopeKind = DATASET, **knobs: object
    ) -> AnalyticsResult:
        scope = self.release if kind is RELEASE else self.fixture.dataset_id
        return self.service.query(
            AnalyticsQuery.model_validate(
                {"scope": {"kind": kind, "id": scope}, "metric": metric, **knobs}
            )
        )

    def ids(self, *indexes: int) -> set[UUID]:
        return {self.a[i] for i in indexes}


def _resize(fixture: Fixture, asset_id: UUID, width: int | None, height: int | None) -> None:
    with fixture.workspace.unit_of_work() as uow:
        asset = uow.assets.get(asset_id)
        assert asset is not None
        uow.assets.update(asset.model_copy(update={"width": width, "height": height}))


def _box(asset_id: UUID, x: float, y: float) -> Annotation:
    return _valid(
        asset_id, "sign", geometry={"type": "bbox", "x": x, "y": y, "width": 10.0, "height": 8.0}
    )


@pytest.fixture()
def seeded(tmp_path: Path) -> Seeded:
    fixture = Fixture(tmp_path, images=6)
    a = fixture.assets
    _resize(fixture, a[1], 64, 48)
    _resize(fixture, a[2], None, None)
    _resize(fixture, a[4], 64, 24)
    job = fixture.working()
    fixture.annotations.add(
        job.id,
        [
            _box(a[0], 2.0, 3.0),
            _valid(a[0], "lane"),
            _valid(a[0], "road"),
            _valid(a[0], "tag"),
            _box(a[1], 2.0, 3.0),
            _box(a[1], 40.0, 30.0),
            _valid(a[1], "face"),
            _box(a[2], 2.0, 3.0),
            _valid(a[4], "centerline"),
            _valid(a[4], "plate"),
        ],
    )
    for empty in (a[3], a[5]):
        fixture.jobs.mark(job.id, empty, ANNOTATED)
    fixture.close_out(job)
    release = fixture.releases.publish(
        fixture.dataset_id, "v1", split=SplitRecipe(train=0.5, val=0.5, test=0.0)
    )
    return Seeded(fixture, a, release.id)


def _cuboid(asset_id: UUID) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class="box3d",
        schema_version=1,
        geometry=Cuboid3DGeometry(center=(0.0, 0.0, 5.0), size=(1.0, 1.0, 1.0), yaw=0.0),
        provenance="human",
    )


def _drilled(seeded: Seeded, result: AnalyticsResult, *, whole: bool = True) -> None:
    """Every bucket, and the whole, resolves to exactly the assets it counted."""
    service = seeded.service
    union: set[UUID] = set()
    for bucket in result.buckets:
        page = service.resolve_selection(bucket.selection.token, limit=200)
        found = {ref.asset_id for ref in page.items}
        assert page.total == len(found) == bucket.assets == bucket.selection.assets
        union |= found
    assert result.selection is not None
    everything = service.resolve_selection(result.selection.token, limit=200)
    if whole:
        assert {ref.asset_id for ref in everything.items} == union
    assert everything.total == result.selection.assets


def _rows(result: AnalyticsResult) -> list[tuple[str, int | float, int]]:
    return [(b.key, b.value, b.assets) for b in result.buckets]


def _members(seeded: Seeded, result: AnalyticsResult) -> dict[str, set[UUID]]:
    return {
        b.key: {ref.asset_id for ref in seeded.service.resolve_selection(b.selection.token).items}
        for b in result.buckets
    }


def test_class_distribution_reports_objects_and_images_over_their_own_denominators(
    seeded: Seeded,
) -> None:
    result = seeded.query("class_distribution")

    assert result.status is AnalyticsStatus.AVAILABLE and result.unit == "annotations"
    assert _rows(result) == [
        ("centerline", 1, 1),
        ("face", 1, 1),
        ("lane", 1, 1),
        ("plate", 1, 1),
        ("road", 1, 1),
        ("sign", 4, 3),
        ("tag", 1, 1),
    ]
    assert [(d.name, d.value) for d in result.denominators] == [("annotations", 10), ("assets", 6)]
    assert result.denominator == result.denominators[0]
    assert [b.per_asset for b in result.buckets if b.key == "sign"] == [4 / 6]
    assert sum(b.value for b in result.buckets) == 10
    assert _members(seeded, result)["sign"] == seeded.ids(0, 1, 2)
    _drilled(seeded, result)


def test_split_breakdown_counts_assets_and_objects_per_fold_of_a_release(seeded: Seeded) -> None:
    assignment = seeded.fixture.releases.assignment(seeded.release)
    folds = {
        "train": set(assignment.train),
        "val": set(assignment.val),
        "test": set(assignment.test),
    }
    index = {asset_id: i for i, asset_id in enumerate(seeded.a)}
    expected = [
        (fold, sum(OBJECTS[index[one]] for one in members), len(members))
        for fold, members in folds.items()
    ]

    result = seeded.query("split_breakdown", RELEASE)

    assert _rows(result) == expected
    assert sum(assets for _, _, assets in expected) == 6
    assert [(d.name, d.value) for d in result.denominators] == [("annotations", 10), ("assets", 6)]
    assert _members(seeded, result) == folds
    assert result.buckets[-1].key == "test" and result.buckets[-1].per_asset is None
    assert {b.key: b.per_asset for b in result.buckets[:2]} == {
        fold: sum(OBJECTS[index[one]] for one in members) / len(members)
        for fold, members in folds.items()
        if fold != "test"
    }
    _drilled(seeded, result)
    train_only = seeded.query("split_breakdown", RELEASE, filters={"splits": ["train"]})
    assert [b.key for b in train_only.buckets] == ["train"]


def test_split_breakdown_without_folds_is_unavailable(seeded: Seeded) -> None:
    plain = seeded.fixture.releases.publish(seeded.fixture.dataset_id, "plain")
    service = seeded.service

    for kind, scope in ((DATASET, seeded.fixture.dataset_id), (RELEASE, plain.id)):
        result = service.query(
            AnalyticsQuery.model_validate(
                {"scope": {"kind": kind, "id": scope}, "metric": "split_breakdown"}
            )
        )
        assert result.status is AnalyticsStatus.UNAVAILABLE
        assert result.reason is not None and "split recipe" in result.reason
        assert result.buckets == () and result.selection is None


def test_image_dimensions_bin_with_documented_edges_and_never_guess_a_size(seeded: Seeded) -> None:
    for group_by, bins, edges, counts, members in (
        ("width", 4, (32.0, 40.0, 48.0, 56.0, 64.0), (3, 0, 0, 2), [(0, 3, 5), (), (), (1, 4)]),
        ("height", 4, (24.0, 30.0, 36.0, 42.0, 48.0), (4, 0, 0, 1), [(0, 3, 4, 5), (), (), (1,)]),
        ("aspect_ratio", 2, (32 / 24, 2.0, 64 / 24), (4, 1), [(0, 1, 3, 5), (4,)]),
    ):
        result = seeded.query("image_dimensions", group_by=group_by, bins=bins)

        assert result.group_by == group_by and result.unit == "assets", group_by
        assert result.histogram is not None, group_by
        assert result.histogram.edges == pytest.approx(edges, rel=0, abs=1e-12), group_by
        assert result.histogram.counts == counts, group_by
        assert [b.value for b in result.buckets] == list(counts), group_by
        assert [b.key for b in result.buckets] == [str(i) for i in range(bins)], group_by
        assert list(_members(seeded, result).values()) == [seeded.ids(*one) for one in members], (
            group_by
        )
        coverage = result.coverage
        assert coverage is not None, group_by
        assert (coverage.total, coverage.measured, coverage.missing) == (6, 5, 1), group_by
        assert result.reason == "1 image(s) with no recorded width and height", group_by
        _drilled(seeded, result)


def test_object_count_histogram_counts_unannotated_assets_as_zero_in_numeric_order(
    seeded: Seeded,
) -> None:
    first = seeded.query("object_count_histogram", limit=3)
    rest = seeded.query("object_count_histogram", limit=3, cursor=first.next_cursor)

    assert _rows(first) + _rows(rest) == [
        ("0", 2, 2),
        ("1", 1, 1),
        ("2", 1, 1),
        ("3", 1, 1),
        ("4", 1, 1),
    ]
    assert rest.next_cursor is None
    assert _members(seeded, first)["0"] == seeded.ids(3, 5)
    assert first.denominator is not None and first.denominator.value == 6
    _drilled(seeded, first, whole=False)
    _drilled(seeded, rest, whole=False)
    _drilled(seeded, seeded.query("object_count_histogram"))
    signs = seeded.query("object_count_histogram", filters={"classes": ["sign"]})
    assert _rows(signs) == [("0", 3, 3), ("1", 2, 2), ("2", 1, 1)]


def test_spatial_distribution_places_centres_and_names_what_it_could_not_place(
    seeded: Seeded,
) -> None:
    result = seeded.query("spatial_distribution", bins=3)

    assert result.unit == "annotations"
    assert _rows(result) == [("0,0", 3, 2), ("0,1", 3, 2), ("1,1", 1, 1), ("2,2", 1, 1)]
    assert _members(seeded, result) == {
        "0,0": seeded.ids(0, 1),
        "0,1": seeded.ids(0, 4),
        "1,1": seeded.ids(0),
        "2,2": seeded.ids(1),
    }
    assert result.denominator is not None and result.denominator.value == 8
    coverage = result.coverage
    assert coverage is not None
    assert (coverage.total, coverage.measured, coverage.missing) == (10, 8, 2)
    assert result.reason == (
        "1 annotation(s) on an asset with no recorded width and height; "
        "1 classification_tag annotation(s) with no image-plane extent"
    )
    _drilled(seeded, result)

    with seeded.fixture.workspace.unit_of_work() as uow:
        uow.annotations.add(_cuboid(seeded.a[0]))
    moved = seeded.query("spatial_distribution", bins=3)
    assert moved.coverage is not None and moved.coverage.missing == 3
    assert moved.reason is not None and "1 cuboid_3d annotation(s)" in moved.reason
    assert _rows(moved) == _rows(result)
    with pytest.raises(AnalyticsSelectionStale):
        seeded.service.resolve_selection(result.buckets[0].selection.token)


def test_a_track_is_not_a_unit_each_frame_label_is_one_object(seeded: Seeded) -> None:
    by_class = seeded.query("class_distribution")
    by_count = seeded.query("object_count_histogram")

    assert by_class.denominators[0].value == sum(int(b.key) * b.assets for b in by_count.buckets)
    assert by_class.denominators[1].value == sum(b.assets for b in by_count.buckets)


def test_the_release_answers_from_its_frozen_document_and_writes_nothing(seeded: Seeded) -> None:
    frozen = seeded.fixture.releases.manifest(seeded.release)
    queries = [
        ("class_distribution", {}),
        ("split_breakdown", {}),
        ("image_dimensions", {"group_by": "aspect_ratio"}),
        ("object_count_histogram", {}),
        ("spatial_distribution", {"bins": 3}),
    ]
    before = {name: _rows(seeded.query(name, RELEASE, **knobs)) for name, knobs in queries}
    _resize(seeded.fixture, seeded.a[0], 640, 480)
    with seeded.fixture.workspace.unit_of_work() as uow:
        uow.annotations.add(_cuboid(seeded.a[3]))

    with executed_statements() as statements:
        after = {}
        for name, knobs in queries:
            result = seeded.query(name, RELEASE, **knobs)
            after[name] = _rows(result)
            _drilled(seeded, result)
    writes = [
        s for s in statements if s.split(None, 1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}
    ]

    assert writes == []
    assert after == before
    assert canonical_bytes(seeded.fixture.releases.manifest(seeded.release)) == canonical_bytes(
        frozen
    )
    assert seeded.fixture.releases.verify(seeded.release).ok


def test_a_changed_size_moves_the_dataset_revision(seeded: Seeded) -> None:
    result = seeded.query("image_dimensions")
    token = result.buckets[0].selection.token
    cursor = seeded.query("image_dimensions", limit=1).next_cursor

    _resize(seeded.fixture, seeded.a[2], 32, 24)

    with pytest.raises(AnalyticsSelectionStale):
        seeded.service.resolve_selection(token)
    with pytest.raises(AnalyticsSelectionStale):
        seeded.query("image_dimensions", limit=1, cursor=cursor)
    assert seeded.query("image_dimensions").coverage.missing == 0  # type: ignore[union-attr]


def test_the_new_metrics_keep_datasets_apart(seeded: Seeded, tmp_path: Path) -> None:
    other = _other_dataset(seeded.fixture, tmp_path)
    service = seeded.service

    theirs = service.query(
        AnalyticsQuery.model_validate(
            {"scope": {"kind": DATASET, "id": other}, "metric": "object_count_histogram"}
        )
    )
    assert _rows(theirs) == [("2", 1, 1)]
    mine = seeded.query("object_count_histogram")
    document = decode_token(mine.buckets[0].selection.token)
    assert isinstance(document, dict)
    with pytest.raises(AnalyticsSelectionStale):
        service.resolve_selection(encode_token({**document, "id": str(other)}))


def test_a_grouping_a_metric_does_not_have_is_unavailable_or_invalid(seeded: Seeded) -> None:
    grouped = seeded.query("object_count_histogram", group_by="class")
    assert grouped.status is AnalyticsStatus.UNAVAILABLE and grouped.reason

    document = decode_token(seeded.query("object_count_histogram").buckets[0].selection.token)
    assert isinstance(document, dict)
    with pytest.raises(AnalyticsTokenInvalid):
        seeded.service.resolve_selection(encode_token({**document, "group_by": "class"}))
    cursor = seeded.query("object_count_histogram", limit=1).next_cursor
    assert cursor is not None
    forged = decode_token(cursor)
    assert isinstance(forged, dict)
    with pytest.raises(AnalyticsTokenInvalid):
        seeded.query(
            "object_count_histogram", limit=1, cursor=encode_token({**forged, "after": "9"})
        )


def test_review_metrics_are_answered_over_a_dataset_and_not_a_release(seeded: Seeded) -> None:
    for metric in (
        AnalyticsMetric.REVIEW_STATUS_BREAKDOWN,
        AnalyticsMetric.REVIEWED_NEGATIVES,
    ):
        (info,) = [one for one in CATALOGUE if one.name is metric]
        assert info.available and info.reason is None, metric

        assert seeded.query(metric).status is AnalyticsStatus.AVAILABLE, metric
        result = seeded.query(metric, RELEASE)
        assert result.status is AnalyticsStatus.UNAVAILABLE, metric
        assert result.reason and "release does not record who judged" in result.reason, metric
        assert result.buckets == () and result.selection is None, metric


def test_histogram_edges_are_equal_width_from_the_minimum_to_the_maximum() -> None:
    for bins in (
        ANALYTICS_MIN_BINS,
        7,
        ANALYTICS_MAX_BINS,
    ):
        edges = histogram_edges([3.0, 10.0, 7.5], bins)

        assert len(edges) == bins + 1, bins
        assert edges[0] == 3.0 and edges[-1] == 10.0, bins
        assert all(math.isclose(edges[i], 3.0 + 7.0 * i / bins) for i in range(bins + 1)), bins
        assert histogram_edges([3.0, 10.0, 7.5], bins) == edges, bins
        assert histogram_edges([5.0, 5.0], bins)[::bins] == (5.0, 6.0), bins


@dataclass(frozen=True)
class _Label:
    label_class: str
    geometry_kind: str
    geometry: Geometry


@dataclass(frozen=True)
class _Member:
    asset_id: UUID
    labels: tuple[_Label, ...]
    fold: str | None = None
    width: int | None = 10
    height: int | None = 10
    modality: str = "image"
    review: AssetReview | None = None


def _label(geometry: Geometry) -> _Label:
    return _Label("thing", str(geometry.type), geometry)


def test_a_scan_has_no_pixel_size_and_is_named_not_guessed() -> None:
    members = [
        _Member(uuid4(), ()),
        _Member(uuid4(), (), width=None, height=None, modality="point_cloud"),
    ]

    measured = image_dimensions(members, AnalyticsFilters(), AnalyticsGroupBy.WIDTH, 2)

    assert (measured.coverage.measured, measured.coverage.missing) == (1, 1)
    assert measured.reason == "1 point_cloud asset(s) with no pixel size"


def test_spatial_skips_an_outside_centre_a_foreign_mask_and_an_unlabelled_skeleton() -> None:
    hidden = KeypointsGeometry(points=[(1.0, 1.0)], visibility=(VertexVisibility.UNLABELED,))
    foreign = MaskGeometry(size=(5, 5), counts=encode_counts([0, 5, 20]))
    member = _Member(
        uuid4(),
        (
            _label(BboxGeometry(x=20.0, y=20.0, width=2.0, height=2.0)),
            _label(foreign),
            _label(hidden),
            _label(ClassificationGeometry()),
            _label(BboxGeometry(x=0.0, y=0.0, width=10.0, height=10.0)),
        ),
    )

    measured = spatial_distribution([member], AnalyticsFilters(), None, 2)

    assert dict(measured.values) == {"1,1": 1}
    assert (measured.coverage.total, measured.coverage.missing) == (5, 4)
    assert measured.reason == (
        "1 annotation(s) centred outside the image; "
        "1 annotation(s) with no labelled pixel or vertex; "
        "1 classification_tag annotation(s) with no image-plane extent; "
        "1 mask(s) whose size is not the asset's"
    )
    assert extent(hidden) is None
    assert extent(MaskGeometry(size=(10, 10), counts=encode_counts([0, 10, 90]))) == (
        0.0,
        0.0,
        1.0,
        10.0,
    )


SIGNS: Final = {"classes": ["sign", "lane"], "geometry_kinds": ["bbox"]}


def test_a_class_and_geometry_filter_narrows_every_new_metric_and_its_drill_down(
    seeded: Seeded,
) -> None:
    shares = seeded.query("class_distribution", filters=SIGNS)
    assert _rows(shares) == [("sign", 4, 3)]
    assert [(d.name, d.value) for d in shares.denominators] == [("annotations", 4), ("assets", 6)]
    assert _members(seeded, shares) == {"sign": seeded.ids(0, 1, 2)}
    _drilled(seeded, shares)

    widths = seeded.query("image_dimensions", bins=4, filters=SIGNS)
    assert _rows(widths) == [("0", 1, 1), ("1", 0, 0), ("2", 0, 0), ("3", 1, 1)]
    assert list(_members(seeded, widths).values()) == [seeded.ids(0), set(), set(), seeded.ids(1)]
    assert widths.coverage is not None
    assert (widths.coverage.total, widths.coverage.missing) == (3, 1)
    _drilled(seeded, widths)

    grid = seeded.query("spatial_distribution", bins=3, filters=SIGNS)
    assert _rows(grid) == [("0,0", 2, 2), ("2,2", 1, 1)]
    assert _members(seeded, grid) == {"0,0": seeded.ids(0, 1), "2,2": seeded.ids(1)}
    assert grid.coverage is not None
    assert (grid.coverage.total, grid.coverage.missing) == (4, 1)
    _drilled(seeded, grid)

    signs = {seeded.a[0]: 1, seeded.a[1]: 2, seeded.a[2]: 1}
    assignment = seeded.fixture.releases.assignment(seeded.release)
    carrying = {
        fold: set(getattr(assignment, fold)) & set(signs) for fold in ("train", "val", "test")
    }
    folds = seeded.query("split_breakdown", RELEASE, filters=SIGNS)
    assert _rows(folds) == [
        (fold, sum(signs[one] for one in members), len(members))
        for fold, members in carrying.items()
    ]
    assert _members(seeded, folds) == carrying
    assert folds.denominators[1].value == 3
    _drilled(seeded, folds)


def test_a_centre_on_a_cell_boundary_rounds_once_and_the_far_edge_is_the_last_cell() -> None:
    member = _Member(
        uuid4(),
        (
            _label(BboxGeometry(x=1053.0, y=0.0, width=2.0, height=2.0)),
            _label(BboxGeometry(x=1970.0, y=1970.0, width=4.0, height=4.0)),
        ),
        width=1972,
        height=1972,
    )

    measured = spatial_distribution([member], AnalyticsFilters(), None, 58)

    assert int(1054 / 1972 * 58) == 30
    assert dict(measured.values) == {"31,0": 1, "57,57": 1}
