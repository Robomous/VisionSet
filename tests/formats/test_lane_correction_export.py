"""A corrected lane, as the annotator saves it, through the lane exporters.

The lane is curved, fractional in native pixels, saved bottom-up, with an
occluded middle stretch; a split leaves a sibling sharing one vertex. Every
assertion decodes the written files with the standard library alone, so the
exporters are judged by what a downstream reader of each format would see.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest
from tests.formats.test_lanes import _asset, _export, _lane

from visionset.formats.lanes import (
    Bdd100kLaneExporter,
    CuLaneExporter,
    CurveLanesExporter,
    OpenLane2dExporter,
    OpenLane2dImporter,
    TuSimpleExporter,
)
from visionset.kernel.domain import GeometryType, ManifestAsset, PolylineGeometry, VertexVisibility
from visionset.kernel.errors import ExportSourceUnreadable

SIZE = (1280, 720)
VISIBLE, OCCLUDED = VertexVisibility.VISIBLE, VertexVisibility.OCCLUDED

CURVED = [
    (610.25, 650.5),
    (560.75, 560.25),
    (522.4, 480.75),
    (500.25, 400.5),
    (490.75, 320.25),
    (488.5, 240.75),
]
CURVED_VISIBILITY = (VISIBLE, VISIBLE, OCCLUDED, OCCLUDED, VISIBLE, VISIBLE)

SPLIT_AT = 2
LOWER, UPPER = CURVED[: SPLIT_AT + 1], CURVED[SPLIT_AT:]
LOWER_VISIBILITY, UPPER_VISIBILITY = (
    CURVED_VISIBILITY[: SPLIT_AT + 1],
    CURVED_VISIBILITY[SPLIT_AT:],
)

Points = list[tuple[float, float]]


def _curved_asset() -> ManifestAsset:
    return _asset(_lane(CURVED, visibility=CURVED_VISIBILITY), size=SIZE)


def _split_asset() -> ManifestAsset:
    return _asset(
        _lane(LOWER, visibility=LOWER_VISIBILITY),
        _lane(UPPER, visibility=UPPER_VISIBILITY),
        size=SIZE,
    )


def _tusimple_record(dest: Path) -> dict[str, Any]:
    (path,) = dest.glob("label_data_*.json")
    (line,) = path.read_text(encoding="utf-8").splitlines()
    record: dict[str, Any] = json.loads(line)
    return record


def _culane_lines(dest: Path) -> list[list[tuple[int, int]]]:
    (path,) = dest.rglob("*.lines.txt")
    lines = []
    for text in path.read_text(encoding="utf-8").splitlines():
        numbers = [int(token) for token in text.split()]
        assert len(numbers) % 2 == 0
        lines.append(list(zip(numbers[0::2], numbers[1::2], strict=True)))
    return lines


def _openlane_document(dest: Path) -> dict[str, Any]:
    (path,) = (dest / "labels").rglob("*.json")
    document: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return document


def _x_at(points: Points, y: float) -> float:
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        low, high = sorted((y0, y1))
        if low <= y <= high:
            return x0 if y0 == y1 else x0 + (x1 - x0) * (y - y0) / (y1 - y0)
    raise AssertionError(f"y={y} is outside the lane")


def _bottom_up(points: Points) -> Points:
    return sorted(points, key=lambda point: -point[1])


def _top_down(points: Points) -> Points:
    return list(reversed(_bottom_up(points)))


def _assert_tusimple_row(row: list[float], h_samples: list[int], points: Points) -> None:
    ys = [y for _, y in points]
    assert len(row) == len(h_samples)
    reached = [row_y for row_y in h_samples if min(ys) <= row_y <= max(ys)]
    assert reached
    for y, x in zip(h_samples, row, strict=True):
        if y in reached:
            assert x == pytest.approx(_x_at(points, y), abs=0.01)
        else:
            assert x == -2


def test_tusimple_refuses_a_lane_saved_bottom_up(tmp_path: Path) -> None:
    with pytest.raises(ExportSourceUnreadable, match="ascending Y"):
        _export(TuSimpleExporter(), _curved_asset(), tmp_path)


def test_tusimple_samples_a_top_down_lane_only_inside_its_own_range(tmp_path: Path) -> None:
    asset = _asset(
        _lane(_top_down(CURVED), visibility=tuple(reversed(CURVED_VISIBILITY))), size=SIZE
    )
    record = _tusimple_record(_export(TuSimpleExporter(), asset, tmp_path))

    (row,) = record["lanes"]
    assert record["h_samples"] == list(range(160, 720, 10))
    _assert_tusimple_row(row, record["h_samples"], CURVED)
    assert row[0] == -2
    assert row[-1] == -2
    present = [x for x in row if x != -2]
    assert present == sorted(present)


def test_tusimple_samples_a_split_pair_without_overlap(tmp_path: Path) -> None:
    asset = _asset(
        _lane(_top_down(LOWER)),
        _lane(_top_down(UPPER)),
        size=SIZE,
    )
    record = _tusimple_record(_export(TuSimpleExporter(), asset, tmp_path))

    assert len(record["lanes"]) == 2
    by_reach = sorted(
        record["lanes"], key=lambda row: next(i for i, x in enumerate(row) if x != -2)
    )
    for row, points in zip(by_reach, (UPPER, LOWER), strict=True):
        _assert_tusimple_row(row, record["h_samples"], points)


@pytest.mark.parametrize("variant", ["curved", "split"])
def test_culane_writes_every_vertex_in_the_order_it_was_saved(tmp_path: Path, variant: str) -> None:
    asset = _curved_asset() if variant == "curved" else _split_asset()
    written = _culane_lines(_export(CuLaneExporter(), asset, tmp_path))

    expected = [CURVED] if variant == "curved" else [UPPER, LOWER]
    assert len(written) == len(expected)
    for line, points in zip(written, expected, strict=True):
        assert len(line) == len(points)
        for (x, y), (source_x, source_y) in zip(line, points, strict=True):
            assert abs(x - source_x) <= 0.5
            assert abs(y - source_y) <= 0.5
        assert [y for _, y in line] == sorted((y for _, y in line), reverse=True)


def test_culane_keeps_the_shared_split_vertex_in_both_lanes(tmp_path: Path) -> None:
    upper, lower = _culane_lines(_export(CuLaneExporter(), _split_asset(), tmp_path))
    assert lower[-1] == upper[0]


def test_openlane_writes_one_flag_per_point_and_no_invented_track(tmp_path: Path) -> None:
    document = _openlane_document(_export(OpenLane2dExporter(), _curved_asset(), tmp_path))

    (line,) = document["lane_lines"]
    us, vs = line["uv"]
    assert list(zip(us, vs, strict=True)) == CURVED
    assert line["visibility"] == [1.0, 1.0, 0.0, 0.0, 1.0, 1.0]
    assert all(isinstance(flag, float) for flag in line["visibility"])
    assert line["track_id"] is None


def test_openlane_split_siblings_share_a_vertex_and_a_category(tmp_path: Path) -> None:
    document = _openlane_document(_export(OpenLane2dExporter(), _split_asset(), tmp_path))

    lines = {len(line["uv"][0]): line for line in document["lane_lines"]}
    lower, upper = lines[len(LOWER)], lines[len(UPPER)]
    assert list(zip(*lower["uv"], strict=True)) == LOWER
    assert list(zip(*upper["uv"], strict=True)) == UPPER
    assert lower["visibility"] == [1.0, 1.0, 0.0]
    assert upper["visibility"] == [0.0, 0.0, 1.0, 1.0]
    assert lower["category"] == upper["category"]
    assert {lower["track_id"], upper["track_id"]} == {None}


def test_openlane_round_trips_the_occluded_stretch(tmp_path: Path) -> None:
    dest = _export(OpenLane2dExporter(), _curved_asset(), tmp_path)

    dataset = OpenLane2dImporter().read(dest)

    (image,) = dataset.images
    (label,) = image.labels
    geometry = label.geometry
    assert isinstance(geometry, PolylineGeometry)
    assert geometry.points == CURVED
    assert geometry.visibility == CURVED_VISIBILITY
    assert label.track is None


def test_the_declared_loss_of_each_format() -> None:
    assert TuSimpleExporter.lossy
    assert CuLaneExporter.lossy
    assert OpenLane2dExporter.lossy
    assert GeometryType.POLYLINE in TuSimpleExporter.degraded_geometries
    assert GeometryType.POLYLINE not in TuSimpleExporter.supported_geometries
    assert GeometryType.POLYLINE in CuLaneExporter.supported_geometries
    assert GeometryType.POLYLINE in OpenLane2dExporter.supported_geometries


def test_tusimple_refuses_a_lane_that_doubles_back_part_way(tmp_path: Path) -> None:
    doubling = [(600.0, 300.0), (580.0, 420.0), (570.0, 380.0), (560.0, 600.0)]
    with pytest.raises(ExportSourceUnreadable, match="ascending Y"):
        _export(TuSimpleExporter(), _asset(_lane(doubling), size=SIZE), tmp_path)


LONG = [
    (round(640.375 + 180.0 * math.sin(index / 37.0), 4), 200.25 + index * 2.0)
    for index in range(240)
]
LONG_OCCLUDED = range(90, 150)
LONG_VISIBILITY = tuple(
    OCCLUDED if index in LONG_OCCLUDED else VISIBLE for index in range(len(LONG))
)


def _long_asset() -> ManifestAsset:
    return _asset(_lane(LONG, visibility=LONG_VISIBILITY), size=SIZE)


def test_a_long_curved_lane_samples_onto_tusimple_rows_as_interpolated(tmp_path: Path) -> None:
    record = _tusimple_record(_export(TuSimpleExporter(), _long_asset(), tmp_path))

    (row,) = record["lanes"]
    _assert_tusimple_row(row, record["h_samples"], LONG)
    assert sum(x != -2 for x in row) == len(
        [y for y in record["h_samples"] if LONG[0][1] <= y <= LONG[-1][1]]
    )


def test_a_long_curved_lane_keeps_every_vertex_in_order_in_culane(tmp_path: Path) -> None:
    (line,) = _culane_lines(_export(CuLaneExporter(), _long_asset(), tmp_path))

    assert len(line) == len(LONG)
    for (x, y), (source_x, source_y) in zip(line, LONG, strict=True):
        assert abs(x - source_x) <= 0.5
        assert abs(y - source_y) <= 0.5


def test_a_long_curved_lane_keeps_every_vertex_in_order_in_curvelanes(tmp_path: Path) -> None:
    dest = _export(CurveLanesExporter(), _long_asset(), tmp_path)
    (path,) = dest.rglob("*.lines.json")
    (line,) = json.loads(path.read_text(encoding="utf-8"))["Lines"]

    assert [(point["x"], point["y"]) for point in line] == LONG


def test_a_long_curved_lane_keeps_every_vertex_in_order_in_bdd100k(tmp_path: Path) -> None:
    dest = _export(Bdd100kLaneExporter(), _long_asset(), tmp_path)
    (path,) = (dest / "labels").rglob("*.json")
    (label,) = json.loads(path.read_text(encoding="utf-8"))["labels"]
    (poly,) = label["poly2d"]

    assert [tuple(vertex) for vertex in poly["vertices"]] == LONG
    assert poly["types"] == "L" * len(LONG)


def test_a_long_curved_lane_keeps_its_occluded_stretch_in_openlane(tmp_path: Path) -> None:
    dest = _export(OpenLane2dExporter(), _long_asset(), tmp_path)
    (line,) = _openlane_document(dest)["lane_lines"]

    assert list(zip(*line["uv"], strict=True)) == LONG
    hidden = [index for index, flag in enumerate(line["visibility"]) if flag == 0.0]
    assert hidden == list(LONG_OCCLUDED)
    assert len(line["visibility"]) == len(LONG)

    (image,) = OpenLane2dImporter().read(dest).images
    (label,) = image.labels
    assert isinstance(label.geometry, PolylineGeometry)
    assert label.geometry.points == LONG
    assert label.geometry.visibility == LONG_VISIBILITY
