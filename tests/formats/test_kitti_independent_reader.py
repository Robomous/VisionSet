"""The ``kitti`` export read by a reader written here from the devkit's published conventions.

Nothing is imported from ``visionset.formats.kitti``: the export runs through the registry, and
the files it writes are parsed by hand. The expected numbers are worked out in each case's
comment from the conventions alone, with the nominal camera axes (``x_cam = -y_lidar``,
``y_cam = -z_lidar``, ``z_cam = x_lidar``):

* ``location`` is the centre of the bottom face, so ``y_cam = h / 2 - z_lidar``;
* ``dimensions`` are ``h w l``, from a cuboid's ``(l, w, h)``;
* ``rotation_y = -yaw - pi / 2``, wrapped into ``[-pi, pi]``;
* ``alpha = rotation_y - atan2(x, z)``.

This is a reader written for the test, not the devkit's own code.
"""

from __future__ import annotations

import io
import math
import struct
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from visionset.formats.registry import exporter
from visionset.kernel.domain import (
    Cuboid3DGeometry,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    PointCloudBounds,
    PointCloudFormat,
    PointCloudMetadata,
    Polyline3DGeometry,
    ScanFrame,
)

METRES = 1e-6
RADIANS = 1e-6
SCORE = 1e-6

POINTS = ((1.0, 2.0, 3.0, 0.5), (10.0, -4.0, 0.25, 0.75), (-0.5, 0.0, 1.0, 0.0))


@dataclass(frozen=True)
class Label:
    type: str
    truncated: float
    occluded: int
    alpha: float
    bbox: tuple[float, float, float, float]
    dimensions: tuple[float, float, float]
    location: tuple[float, float, float]
    rotation_y: float
    score: float | None


def _pcd(rows: Sequence[Sequence[float]]) -> bytes:
    header = (
        "VERSION 0.7\nFIELDS x y z intensity\nSIZE 4 4 4 4\nTYPE F F F F\nCOUNT 1 1 1 1\n"
        f"WIDTH {len(rows)}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {len(rows)}\nDATA binary\n"
    )
    return header.encode() + b"".join(struct.pack("<ffff", *row) for row in rows)


def _asset(
    frame: ScanFrame,
    annotations: Sequence[ManifestAnnotation],
    points: Sequence[Sequence[float]] = POINTS,
) -> ManifestAsset:
    return ManifestAsset(
        asset_id=UUID(int=1),
        content_hash=f"{1:064x}",
        uri="/scans/1.pcd",
        annotations=tuple(annotations),
        modality="point_cloud",
        point_cloud=PointCloudMetadata(
            format=PointCloudFormat.PCD,
            point_count=len(points),
            bounds=PointCloudBounds(minimum=(-20.0, -20.0, -5.0), maximum=(20.0, 20.0, 5.0)),
            fields=("x", "y", "z", "intensity"),
        ),
        frame=frame,
    )


def _cuboid(
    geometry: Cuboid3DGeometry | Polyline3DGeometry, score: float | None = None
) -> ManifestAnnotation:
    return ManifestAnnotation(
        id=uuid4(),
        label_class="Car",
        schema_version=1,
        geometry=geometry,
        provenance="human",
        confidence=score,
    )


def _export(
    tmp_path: Path,
    frame: ScanFrame,
    annotations: Sequence[ManifestAnnotation],
    points: Sequence[Sequence[float]] = POINTS,
) -> tuple[Path, str]:
    blob = _pcd(points)
    asset = _asset(frame, annotations, points)
    manifest = Manifest(
        schema_version=1,
        classes=(LabelClass(name="Car", geometries=(GeometryType.CUBOID_3D,)),),
        assets=(asset,),
    )
    dest = tmp_path / "out"
    dest.mkdir()
    exporter("kitti").export(
        cast(Any, None),
        manifest,
        dest,
        content=lambda key: io.BytesIO(blob),
        assignment=None,
    )
    return dest / "train", asset.content_hash


def _velodyne(split: Path, stem: str) -> list[tuple[float, float, float, float]]:
    raw = (split / "velodyne" / f"{stem}.bin").read_bytes()
    assert len(raw) % 16 == 0
    return list(struct.iter_unpack("<ffff", raw))


def _labels(split: Path, stem: str) -> list[Label]:
    found = []
    for line in (split / "label_2" / f"{stem}.txt").read_text().splitlines():
        columns = line.split(" ")
        assert len(columns) in (15, 16)
        number = [float(value) for value in columns[1:]]
        found.append(
            Label(
                type=columns[0],
                truncated=number[0],
                occluded=int(columns[2]),
                alpha=number[2],
                bbox=(number[3], number[4], number[5], number[6]),
                dimensions=(number[7], number[8], number[9]),
                location=(number[10], number[11], number[12]),
                rotation_y=number[13],
                score=number[14] if len(columns) == 16 else None,
            )
        )
    return found


def _calibration(split: Path, stem: str) -> dict[str, list[float]]:
    values: dict[str, list[float]] = {}
    for line in (split / "calib" / f"{stem}.txt").read_text().splitlines():
        key, _, rest = line.partition(":")
        values[key] = [float(value) for value in rest.split()]
    return values


def _near(actual: Sequence[float], expected: Sequence[float], tolerance: float) -> None:
    assert actual == pytest.approx(expected, abs=tolerance)


def _wrapped(angle: float) -> float:
    return math.remainder(angle, 2 * math.pi)


# center, size (l, w, h), yaw -> location, dimensions (h, w, l), rotation_y
CASES = {
    # x_cam = -(-2) = 2; y_cam = 1.5 / 2 - 0.75 = 0; z_cam = 10; ry = -0 - pi/2
    "yaw-zero": (
        Cuboid3DGeometry(center=(10.0, -2.0, 0.75), size=(4.0, 1.6, 1.5), yaw=0.0),
        (2.0, 0.0, 10.0),
        (1.5, 1.6, 4.0),
        -math.pi / 2,
    ),
    # x_cam = -3; y_cam = 2.0 / 2 - 1.2 = -0.2; z_cam = 8; ry = -pi/2 - pi/2 = -pi
    "yaw-half-pi": (
        Cuboid3DGeometry(center=(8.0, 3.0, 1.2), size=(4.5, 1.8, 2.0), yaw=math.pi / 2),
        (-3.0, -0.2, 8.0),
        (2.0, 1.8, 4.5),
        -math.pi,
    ),
    # x_cam = 4; y_cam = 1.6 / 2 - 0.9 = -0.1; z_cam = 15; ry = 0.6 - pi/2
    "negative-yaw": (
        Cuboid3DGeometry(center=(15.0, -4.0, 0.9), size=(3.9, 1.7, 1.6), yaw=-0.6),
        (4.0, -0.1, 15.0),
        (1.6, 1.7, 3.9),
        0.6 - math.pi / 2,
    ),
    # x_cam = 0; y_cam = 1.0 / 2 - 0.5 = 0; z_cam = 6; ry = -1.4 pi, wrapped to 0.6 pi
    "yaw-wraps": (
        Cuboid3DGeometry(center=(6.0, 0.0, 0.5), size=(2.0, 1.0, 1.0), yaw=0.9 * math.pi),
        (0.0, 0.0, 6.0),
        (1.0, 1.0, 2.0),
        0.6 * math.pi,
    ),
}


def test_a_cuboid_is_written_as_the_camera_frame_box_the_devkit_conventions_give(
    tmp_path: Path,
) -> None:
    for case0, name in enumerate(CASES):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        geometry, location, dimensions, rotation_y = CASES[name]

        split, stem = _export(case_dir, ScanFrame.LIDAR_FLU, [_cuboid(geometry)])

        (label,) = _labels(split, stem)
        _near(label.location, location, METRES)
        _near(label.dimensions, dimensions, METRES)
        assert -math.pi <= label.rotation_y <= math.pi
        assert abs(_wrapped(label.rotation_y - rotation_y)) <= RADIANS
        ray = math.atan2(label.location[0], label.location[2])
        assert -math.pi <= label.alpha <= math.pi
        assert abs(_wrapped(label.alpha - (label.rotation_y - ray))) <= RADIANS


def test_an_observation_angle_outside_the_devkit_range_is_wrapped_into_it(tmp_path: Path) -> None:
    # x_cam = 3; y_cam = 2.0 / 2 - 1.2 = -0.2; z_cam = 8; ry = -pi
    # ray = atan2(3, 8) = 0.358771; alpha = -pi - 0.358771 = -3.500364, wrapped to 2.782821
    box = Cuboid3DGeometry(center=(8.0, -3.0, 1.2), size=(4.5, 1.8, 2.0), yaw=math.pi / 2)

    split, stem = _export(tmp_path, ScanFrame.LIDAR_FLU, [_cuboid(box)])

    (label,) = _labels(split, stem)
    _near(label.location, (3.0, -0.2, 8.0), METRES)
    assert -math.pi <= label.alpha <= math.pi
    assert label.alpha == pytest.approx(2.782821, abs=1e-5)


def test_the_points_are_float32_x_y_z_reflectance_in_file_order(tmp_path: Path) -> None:
    split, stem = _export(tmp_path, ScanFrame.LIDAR_FLU, [])

    assert _velodyne(split, stem) == list(POINTS)


def test_a_scan_in_lidar_rfu_is_written_in_forward_left_up_with_its_boxes(
    tmp_path: Path,
) -> None:
    # (x right, y forward, z up) -> (forward, left, up) = (y, -x, z)
    box = Cuboid3DGeometry(center=(3.0, 10.0, 0.75), size=(4.0, 1.6, 1.5), yaw=0.0)

    split, stem = _export(tmp_path, ScanFrame.LIDAR_RFU, [_cuboid(box)])

    expected = [(2.0, -1.0, 3.0, 0.5), (-4.0, -10.0, 0.25, 0.75), (0.0, 0.5, 1.0, 0.0)]
    assert _velodyne(split, stem) == expected
    (label,) = _labels(split, stem)
    # flu centre (10, -3, 0.75): x_cam = 3, y_cam = 0, z_cam = 10
    _near(label.location, (3.0, 0.0, 10.0), METRES)
    assert abs(_wrapped(label.rotation_y + math.pi / 2)) <= RADIANS


def test_what_the_export_has_no_source_for_is_zero_or_unknown_not_invented(
    tmp_path: Path,
) -> None:
    box = CASES["yaw-zero"][0]
    line = Polyline3DGeometry(points=[(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)])

    split, stem = _export(tmp_path, ScanFrame.LIDAR_FLU, [_cuboid(box, 0.875), _cuboid(line)])

    (label,) = _labels(split, stem)
    assert label.type == "Car"
    assert label.truncated == 0.0
    assert label.occluded == 3
    assert label.bbox == (0.0, 0.0, 0.0, 0.0)
    assert label.score == pytest.approx(0.875, abs=SCORE)
    assert "DontCare" not in (split / "label_2" / f"{stem}.txt").read_text()


def test_a_scan_without_cuboids_has_an_empty_label_file(tmp_path: Path) -> None:
    split, stem = _export(tmp_path, ScanFrame.LIDAR_FLU, [])

    assert (split / "label_2" / f"{stem}.txt").read_text() == ""


def test_the_calibration_is_the_nominal_axis_swap_with_identity_placeholders(
    tmp_path: Path,
) -> None:
    split, stem = _export(tmp_path, ScanFrame.LIDAR_FLU, [])

    calib = _calibration(split, stem)

    assert list(calib) == ["P0", "P1", "P2", "P3", "R0_rect", "Tr_velo_to_cam", "Tr_imu_to_velo"]
    projection = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0]
    for key in ("P0", "P1", "P2", "P3"):
        assert calib[key] == projection
    assert calib["R0_rect"] == [1, 0, 0, 0, 1, 0, 0, 0, 1]
    assert calib["Tr_imu_to_velo"] == projection
    # rows of [R | t] with x_cam = -y, y_cam = -z, z_cam = x and no offset
    assert calib["Tr_velo_to_cam"] == [0, -1, 0, 0, 0, 0, -1, 0, 1, 0, 0, 0]


def test_the_calibration_maps_a_lidar_point_to_the_box_the_label_holds(tmp_path: Path) -> None:
    geometry, location, _, _ = CASES["negative-yaw"]
    split, stem = _export(tmp_path, ScanFrame.LIDAR_FLU, [_cuboid(geometry)])
    calib = _calibration(split, stem)
    rotation = [calib["Tr_velo_to_cam"][i * 4 : i * 4 + 3] for i in range(3)]
    offset = [calib["Tr_velo_to_cam"][i * 4 + 3] for i in range(3)]
    centre = geometry.center
    camera = [sum(rotation[i][j] * centre[j] for j in range(3)) + offset[i] for i in range(3)]

    (label,) = _labels(split, stem)

    height = label.dimensions[0]
    bottom = (camera[0], camera[1] + height / 2, camera[2])
    _near(label.location, bottom, METRES)
    _near(label.location, location, METRES)


def _rect(calib: dict[str, list[float]], point: Sequence[float]) -> list[float]:
    velo = calib["Tr_velo_to_cam"]
    reference = [
        sum(velo[i * 4 + j] * point[j] for j in range(3)) + velo[i * 4 + 3] for i in range(3)
    ]
    r0 = calib["R0_rect"]
    return [sum(r0[i * 3 + j] * reference[j] for j in range(3)) for i in range(3)]


def _inside(label: Label, rect: Sequence[float], margin: float) -> bool:
    # The devkit's corners: R_y(ry) @ (x in +-l/2, y in [-h, 0], z in +-w/2) + location.
    height, width, length = label.dimensions
    dx, dy, dz = (rect[i] - label.location[i] for i in range(3))
    c, s = math.cos(label.rotation_y), math.sin(label.rotation_y)
    along, across = c * dx - s * dz, s * dx + c * dz
    return (
        abs(along) <= length / 2 + margin
        and abs(across) <= width / 2 + margin
        and -height - margin <= dy <= margin
    )


def test_the_written_points_fall_in_the_written_boxes_through_the_written_calibration(
    tmp_path: Path,
) -> None:
    centre, size, yaw = (12.0, -3.0, 0.8), (4.0, 2.0, 1.6), 0.4
    c, s = math.cos(yaw), math.sin(yaw)

    def placed(u: float, v: float, w: float) -> tuple[float, float, float, float]:
        local = (u * size[0], v * size[1], w * size[2])
        return (
            centre[0] + c * local[0] - s * local[1],
            centre[1] + s * local[0] + c * local[1],
            centre[2] + local[2],
            0.5,
        )

    corners = [(u, v, w) for u in (-0.45, 0.45) for v in (-0.45, 0.45) for w in (-0.45, 0.45)]
    inside = [placed(*one) for one in [*corners, (0.0, 0.0, 0.0)]]
    outside = [placed(0.6, 0.0, 0.0), placed(0.0, -0.6, 0.0), placed(0.0, 0.0, 0.6)]
    box = Cuboid3DGeometry(center=centre, size=size, yaw=yaw)

    split, stem = _export(tmp_path, ScanFrame.LIDAR_FLU, [_cuboid(box)], [*inside, *outside])

    calib = _calibration(split, stem)
    (label,) = _labels(split, stem)
    written = _velodyne(split, stem)
    assert len(written) == len(inside) + len(outside)
    for point in written[: len(inside)]:
        assert _inside(label, _rect(calib, point), METRES)
    for point in written[len(inside) :]:
        assert not _inside(label, _rect(calib, point), 0.05)


def test_the_placeholder_projection_keeps_only_the_forward_right_lower_octant(
    tmp_path: Path,
) -> None:
    # What a FOV crop computes from the written calib: P2 @ R0_rect @ Tr_velo_to_cam, then
    # u = p0 / p2 >= 0, v = p1 / p2 >= 0 and depth p2 >= 0. With P2 = [I | 0] that is
    # x_cam >= 0 (lidar right), y_cam >= 0 (lidar below) and z_cam >= 0 (lidar forward).
    octants = [(x, y, z, 0.0) for x in (5.0, -5.0) for y in (2.0, -2.0) for z in (1.0, -1.0)]
    split, stem = _export(tmp_path, ScanFrame.LIDAR_FLU, [], octants)
    calib = _calibration(split, stem)
    p2 = calib["P2"]

    kept = []
    for point in _velodyne(split, stem):
        rect = _rect(calib, point)
        image = [sum(p2[i * 4 + j] * rect[j] for j in range(3)) + p2[i * 4 + 3] for i in range(3)]
        if image[2] > 0 and image[0] / image[2] >= 0 and image[1] / image[2] >= 0:
            kept.append(point[:3])

    assert kept == [(5.0, -2.0, -1.0)]
