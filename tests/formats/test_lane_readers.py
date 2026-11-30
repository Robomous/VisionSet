"""Readers of the five 2D lane exports that are not VisionSet's own plugin.

``test_lanes.py`` asserts each exporter's documents against expectations written
beside the exporter, and only OpenLane has an importer. So no lane format had a
second opinion on what it writes. This gives each one a reader written from the
format's published layout, and checks what a consumer relies on: the lane count,
the left-to-right order, the coordinate convention and the category ids, against
the lanes the release was built from.

**These are test-local readers, not third-party tools.** No lane library is
installed: TuSimple's evaluator and CULane's metric live in dataset repositories,
not on PyPI. ``tusimple_accuracy`` below is a re-implementation of TuSimple's
published ``LaneEval`` formula, kept here so the export is scored the way the
benchmark scores it. Nothing here imports a VisionSet importer or an exporter
helper; the release is built and exported through the real services.

``test_an_openlane_uv_is_point_major_where_upstream_is_column_major`` records a
divergence the importer already documents: upstream OpenLane writes ``uv`` as
``[[u...], [v...]]`` and this exporter writes ``[[u, v], ...]``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from tests.formats.test_ultralytics import IMAGE_SIZE, Fixture

from visionset.formats.lanes import (
    Bdd100kLaneExporter,
    CuLaneExporter,
    CurveLanesExporter,
    OpenLane2dExporter,
    TuSimpleExporter,
)
from visionset.formats.lanes._core import declare_lane_attributes
from visionset.kernel.domain import (
    Annotation,
    GeometryType,
    LabelClass,
    PolylineGeometry,
)

Points = list[tuple[float, float]]

LANE_CLASS = LabelClass(
    name="lane", geometries=(GeometryType.POLYLINE,), attributes=declare_lane_attributes()
)


def _lane(points: Points, style: str, color: str, position: str) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class="lane",
        schema_version=1,
        geometry=PolylineGeometry(points=points),
        attributes={"style": style, "color": color, "position_role": position},
        provenance="human",
    )


#: Authored right lane first, so a correct export has to reorder it.
DRAWING: dict[int, list[Annotation]] = {
    0: [
        _lane([(40, 2), (46, 24), (50, 45)], "dashed", "yellow", "ego_right"),
        _lane([(12, 3), (16, 22), (20, 46)], "continuous", "white", "ego_left"),
    ],
    1: [
        _lane([(55, 15), (58, 35)], "continuous", "white", "road_edge"),
        _lane([(30, 5), (34, 25), (38, 44)], "double_continuous", "white", "adjacent_right"),
    ],
}

WIDTH, HEIGHT = IMAGE_SIZE


class Expected:
    """One asset's lanes as the release holds them, in the order a reader should find them."""

    def __init__(self, content_hash: str, lanes: list[dict[str, Any]]) -> None:
        self.content_hash = content_hash
        self.lanes = sorted(lanes, key=lambda lane: max(lane["points"], key=lambda p: p[1])[0])


@pytest.fixture
def exported(tmp_path: Path) -> Iterator[tuple[Fixture, Any, list[Expected]]]:
    fixture = Fixture(tmp_path, images=3, classes=(LANE_CLASS,))
    fixture.label(DRAWING)
    release_id = fixture.publish()
    manifest = fixture.releases.manifest(release_id)
    expected = [
        Expected(
            asset.content_hash,
            [
                {
                    "points": lane_points(annotation),
                    "style": annotation.attributes["style"],
                    "color": annotation.attributes["color"],
                    "position": annotation.attributes["position_role"],
                }
                for annotation in asset.annotations
            ],
        )
        for asset in manifest.assets
    ]
    authored = sorted(len(lanes) for lanes in DRAWING.values())
    assert sorted(len(one.lanes) for one in expected) == [0, *authored]
    yield fixture, release_id, expected
    fixture.close()


def lane_points(annotation: Any) -> Points:
    assert isinstance(annotation.geometry, PolylineGeometry)
    return [(x, y) for x, y in annotation.geometry.points]


def _export(fixture: Fixture, release_id: Any, plugin: Any, dest: Path) -> Path:
    fixture.releases.export(release_id, plugin, dest, allow_lossy=True)
    return dest


def _one(root: Path, pattern: str, content_hash: str) -> Path:
    (found,) = root.rglob(pattern.format(content_hash))
    return found


def _bottom_x_is_ascending(lanes: list[Points]) -> bool:
    bottoms = [max(lane, key=lambda p: p[1])[0] for lane in lanes]
    return bottoms == sorted(bottoms)


def _close(read: Points, written: list[tuple[float, float]], tolerance: float) -> bool:
    return len(read) == len(written) and all(
        math.dist(a, b) <= tolerance for a, b in zip(read, written, strict=True)
    )


# --- CULane ---------------------------------------------------------------------


def _read_culane_lines(path: Path) -> list[Points]:
    lanes = []
    for line in path.read_text(encoding="utf-8").splitlines():
        numbers = [float(token) for token in line.split()]
        assert len(numbers) % 2 == 0
        lanes.append(list(zip(numbers[0::2], numbers[1::2], strict=True)))
    return lanes


def test_culane_lines_read_as_xy_pairs_in_left_to_right_order(
    tmp_path: Path, exported: tuple[Fixture, Any, list[Expected]]
) -> None:
    fixture, release_id, expected = exported
    dest = _export(fixture, release_id, CuLaneExporter(), tmp_path / "culane")
    for asset in expected:
        read = _read_culane_lines(_one(dest / "labels", "{}.lines.txt", asset.content_hash))
        assert len(read) == len(asset.lanes)
        assert _bottom_x_is_ascending(read)
        for lane, truth in zip(read, asset.lanes, strict=True):
            assert _close(lane, truth["points"], tolerance=0.71)
            assert all(x == int(x) and y == int(y) for x, y in lane)
            assert all(0 <= x < WIDTH and 0 <= y < HEIGHT for x, y in lane)


def test_culane_mask_paints_each_ego_slot_with_its_own_value(
    tmp_path: Path, exported: tuple[Fixture, Any, list[Expected]]
) -> None:
    fixture, release_id, expected = exported
    dest = _export(fixture, release_id, CuLaneExporter(), tmp_path / "culane")
    slots = {"ego_left": 1, "ego_right": 2, "adjacent_left": 3, "adjacent_right": 4}
    for asset in expected:
        mask = Image.open(_one(dest / "laneseg_label_w16", "{}.png", asset.content_hash))
        assert mask.mode == "L"
        assert mask.size == (WIDTH, HEIGHT)
        pixels = mask.load()
        assert pixels is not None
        wanted = {slots[lane["position"]] for lane in asset.lanes if lane["position"] in slots}
        assert {value for _, value in mask.getcolors() or []} == {0, *wanted}
        for lane in asset.lanes:
            if lane["position"] in slots:
                x, y = lane["points"][1]
                assert pixels[round(x), round(y)] == slots[lane["position"]]


# --- CurveLanes -----------------------------------------------------------------


def test_curvelanes_lines_are_xy_objects_in_left_to_right_order(
    tmp_path: Path, exported: tuple[Fixture, Any, list[Expected]]
) -> None:
    fixture, release_id, expected = exported
    dest = _export(fixture, release_id, CurveLanesExporter(), tmp_path / "curve")
    for asset in expected:
        document = json.loads(
            _one(dest / "labels", "{}.lines.json", asset.content_hash).read_text(encoding="utf-8")
        )
        assert set(document) == {"Lines"}
        read = [[(float(p["x"]), float(p["y"])) for p in line] for line in document["Lines"]]
        assert len(read) == len(asset.lanes)
        assert _bottom_x_is_ascending(read)
        for lane, truth in zip(read, asset.lanes, strict=True):
            assert _close(lane, truth["points"], tolerance=1e-3)


# --- TuSimple -------------------------------------------------------------------

ABSENT = -2


def _sampled(points: Points, h_samples: list[int]) -> list[float]:
    """The lane's x at each row, by linear interpolation, ``-2`` outside its y range."""
    xs: list[float] = []
    for row in h_samples:
        x: float = ABSENT
        for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
            if y0 <= row <= y1:
                x = x0 + (x1 - x0) * (row - y0) / (y1 - y0)
                break
        xs.append(x)
    return xs


def tusimple_accuracy(
    pred: list[list[float]], gt: list[list[float]], y_samples: list[int]
) -> tuple[float, float, float]:
    """TuSimple's ``LaneEval.bench``: accuracy, false positive and false negative rates.

    A re-implementation of the published formula, not the benchmark's own code:
    pixel threshold 20 widened by the lane's angle, a lane matched at 0.85 of its rows.
    """
    pixel_thresh, pt_thresh = 20.0, 0.85
    if any(len(p) != len(y_samples) for p in pred):
        raise ValueError("a lane row is not as long as h_samples")
    if len(gt) + 2 < len(pred):
        return 0.0, 1.0, 1.0

    def angle(xs: list[float]) -> float:
        kept = [(y, x) for y, x in zip(y_samples, xs, strict=True) if x >= 0]
        if len(kept) <= 1:
            return 0.0
        mean_y = sum(y for y, _ in kept) / len(kept)
        mean_x = sum(x for _, x in kept) / len(kept)
        slope = sum((y - mean_y) * (x - mean_x) for y, x in kept) / sum(
            (y - mean_y) ** 2 for y, _ in kept
        )
        return math.atan(slope)

    def line_accuracy(p: list[float], g: list[float], thresh: float) -> float:
        close = sum(
            abs((a if a >= 0 else -100) - (b if b >= 0 else -100)) < thresh
            for a, b in zip(p, g, strict=True)
        )
        return close / len(g)

    line_accs, matched, fn = [], 0.0, 0.0
    for g in gt:
        thresh = pixel_thresh / math.cos(angle(g))
        best = max((line_accuracy(p, g, thresh) for p in pred), default=0.0)
        if best < pt_thresh:
            fn += 1
        else:
            matched += 1
        line_accs.append(best)
    fp = len(pred) - matched
    if len(gt) > 4 and fn > 0:
        fn -= 1
    total = sum(line_accs)
    if len(gt) > 4:
        total -= min(line_accs)
    return (
        total / max(min(4.0, len(gt)), 1.0),
        fp / len(pred) if pred else 0.0,
        fn / max(min(len(gt), 4.0), 1.0),
    )


def _tusimple_records(dest: Path) -> dict[str, dict[str, Any]]:
    records = {}
    for path in sorted(dest.glob("label_data_*.json")):
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            assert set(record) == {"lanes", "h_samples", "raw_file"}
            records[Path(record["raw_file"]).stem] = record
    return records


def test_tusimple_rows_hold_the_x_where_each_lane_crosses_them(
    tmp_path: Path, exported: tuple[Fixture, Any, list[Expected]]
) -> None:
    fixture, release_id, expected = exported
    dest = _export(fixture, release_id, TuSimpleExporter(), tmp_path / "tusimple")
    records = _tusimple_records(dest)
    assert sorted(records) == sorted(asset.content_hash for asset in expected)
    for asset in expected:
        record = records[asset.content_hash]
        assert (dest / record["raw_file"]).is_file()
        h_samples = record["h_samples"]
        assert h_samples == sorted(h_samples)
        assert all(0 <= row < HEIGHT for row in h_samples)
        assert len(record["lanes"]) == len(asset.lanes)
        for row, truth in zip(record["lanes"], asset.lanes, strict=True):
            wanted = _sampled(truth["points"], h_samples)
            assert len(row) == len(h_samples)
            assert [v == ABSENT for v in row] == [v == ABSENT for v in wanted]
            assert row == pytest.approx(wanted, abs=0.01)
    assert any(ABSENT in row for record in records.values() for row in record["lanes"])


def test_the_tusimple_metric_scores_the_export_against_its_source(
    tmp_path: Path, exported: tuple[Fixture, Any, list[Expected]]
) -> None:
    fixture, release_id, expected = exported
    dest = _export(fixture, release_id, TuSimpleExporter(), tmp_path / "tusimple")
    records = _tusimple_records(dest)
    for asset in expected:
        record = records[asset.content_hash]
        h = record["h_samples"]
        gt = [_sampled(lane["points"], h) for lane in asset.lanes]
        accuracy, false_positive, false_negative = tusimple_accuracy(record["lanes"], gt, h)
        assert (false_positive, false_negative) == (0.0, 0.0)
        assert accuracy == pytest.approx(1.0 if gt else 0.0)

        if gt:
            shifted = [[v + 30 if v >= 0 else v for v in lane] for lane in record["lanes"][:1]]
            worse, _, missed = tusimple_accuracy(shifted + record["lanes"][1:], gt, h)
            assert worse < accuracy
            assert missed > 0.0


# --- BDD100K --------------------------------------------------------------------


def test_bdd100k_labels_are_open_poly2d_with_a_category_per_lane(
    tmp_path: Path, exported: tuple[Fixture, Any, list[Expected]]
) -> None:
    fixture, release_id, expected = exported
    dest = _export(fixture, release_id, Bdd100kLaneExporter(), tmp_path / "bdd")
    weight = {"continuous": "single", "dashed": "single", "double_continuous": "double"}
    for asset in expected:
        document = json.loads(
            _one(dest / "labels", "{}.json", asset.content_hash).read_text(encoding="utf-8")
        )
        labels = document["labels"]
        assert len(labels) == len(asset.lanes)
        assert len({label["id"] for label in labels}) == len(labels)
        read = []
        for label, truth in zip(labels, asset.lanes, strict=True):
            (poly,) = label["poly2d"]
            vertices = [tuple(vertex) for vertex in poly["vertices"]]
            read.append(vertices)
            assert poly["closed"] is False
            assert len(poly["types"]) == len(vertices)
            assert set(poly["types"]) == {"L"}
            assert _close(vertices, truth["points"], tolerance=1e-3)
            assert label["category"] == f"{weight[truth['style']]} {truth['color']}"
            assert label["attributes"]["laneStyle"] == (
                "dashed" if truth["style"] == "dashed" else "solid"
            )
            assert label["attributes"]["laneDirection"] == "parallel"
        assert _bottom_x_is_ascending(read)


# --- OpenLane 2D ----------------------------------------------------------------

#: The lane categories OpenLane documents that these fixtures reach.
OPENLANE_CATEGORY = {
    ("dashed", "yellow"): 7,
    ("continuous", "white"): 2,
    ("double_continuous", "white"): 4,
}
OPENLANE_LEFT_CURB = 13


def _openlane_documents(dest: Path, content_hash: str) -> dict[str, Any]:
    return json.loads(_one(dest / "labels", "{}.json", content_hash).read_text(encoding="utf-8"))


def _column_major(uv: list[list[float]]) -> bool:
    return len(uv) == 2 and len(uv[0]) == len(uv[1]) and len(uv[0]) != 2


def test_an_openlane_document_carries_its_keys_categories_and_visibility(
    tmp_path: Path, exported: tuple[Fixture, Any, list[Expected]]
) -> None:
    fixture, release_id, expected = exported
    dest = _export(fixture, release_id, OpenLane2dExporter(), tmp_path / "openlane")
    for asset in expected:
        document = _openlane_documents(dest, asset.content_hash)
        assert {"file_path", "lane_lines", "intrinsic", "extrinsic"} <= set(document)
        assert (dest / document["file_path"]).is_file()
        lines = document["lane_lines"]
        assert len(lines) == len(asset.lanes)
        read = []
        for line, truth in zip(lines, asset.lanes, strict=True):
            points = [tuple(point) for point in line["uv"]]
            read.append(points)
            assert len(line["visibility"]) == len(points)
            assert set(line["visibility"]) <= {0, 1}
            assert _close(points, truth["points"], tolerance=1e-3)
            wanted = (
                OPENLANE_LEFT_CURB
                if truth["position"] == "road_edge"
                else OPENLANE_CATEGORY[(truth["style"], truth["color"])]
            )
            assert line["category"] == wanted
        assert _bottom_x_is_ascending(read)


def test_an_openlane_uv_is_point_major_where_upstream_is_column_major(
    tmp_path: Path, exported: tuple[Fixture, Any, list[Expected]]
) -> None:
    fixture, release_id, expected = exported
    dest = _export(fixture, release_id, OpenLane2dExporter(), tmp_path / "openlane")
    three_point = [
        line["uv"]
        for asset in expected
        for line in _openlane_documents(dest, asset.content_hash)["lane_lines"]
        if len(line["uv"]) == 3
    ]
    assert three_point
    assert not any(_column_major(uv) for uv in three_point)
    assert all(len(point) == 2 for uv in three_point for point in uv)
