"""Every encoding the point-cloud reader takes yields the same finite points, in metres."""

from __future__ import annotations

import io
import struct
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from tests.formats.test_kitti_export import _scan_asset
from tests.kernel.test_point_cloud_processor import (
    pcd_ascii,
    pcd_binary,
    pcd_compressed,
    ply_ascii_header,
    probe,
)

from visionset.formats.registry import exporter
from visionset.kernel import ExportSourceUnreadable
from visionset.kernel.adapters import StdlibPointCloudProcessor
from visionset.kernel.domain import (
    GeometryType,
    LabelClass,
    Manifest,
    PointCloudFormat,
    ScanFrame,
)
from visionset.kernel.error_codes import error_code

NAN = float("nan")
INF = float("inf")
ROWS = [(123.5, -0.25, 7.0), (NAN, 1.0, 2.0), (-8.0, 0.5, INF), (0.125, 2048.0, -3.5)]
FINITE = [(123.5, -0.25, 7.0), (0.125, 2048.0, -3.5)]


def _ply_ascii() -> bytes:
    header = ply_ascii_header(["float x", "float y", "float z"], len(ROWS))
    return (header + "".join(" ".join(map(repr, row)) + "\n" for row in ROWS)).encode()


def _ply_binary(endian: str, name: str) -> bytes:
    header = (
        f"ply\nformat {name} 1.0\nelement vertex {len(ROWS)}\n"
        "property float x\nproperty float y\nproperty float z\nend_header\n"
    ).encode()
    return header + b"".join(struct.pack(f"{endian}fff", *row) for row in ROWS)


ENCODINGS: dict[str, tuple[Callable[[], bytes], PointCloudFormat]] = {
    "pcd-ascii": (
        lambda: pcd_ascii([" ".join(map(repr, row)) for row in ROWS]),
        PointCloudFormat.PCD,
    ),
    "pcd-binary": (lambda: pcd_binary(ROWS), PointCloudFormat.PCD),
    "pcd-binary_compressed": (lambda: pcd_compressed(ROWS), PointCloudFormat.PCD),
    "ply-ascii": (_ply_ascii, PointCloudFormat.PLY),
    "ply-little-endian": (lambda: _ply_binary("<", "binary_little_endian"), PointCloudFormat.PLY),
    "ply-big-endian": (lambda: _ply_binary(">", "binary_big_endian"), PointCloudFormat.PLY),
}


def _points(data: bytes) -> list[tuple[float, float, float]]:
    sample = StdlibPointCloudProcessor().sample(io.BytesIO(data), budget=10)
    assert sample.stride == 1 and sample.origin == (0.0, 0.0, 0.0)
    return list(struct.iter_unpack("<fff", sample.positions))


@pytest.mark.parametrize("encoding", ENCODINGS)
def test_each_encoding_is_accepted_and_yields_the_same_finite_points(encoding: str) -> None:
    build, kind = ENCODINGS[encoding]

    metadata = probe(build())

    assert metadata.format is kind
    assert metadata.point_count == len(FINITE)
    assert _points(build()) == FINITE


@pytest.mark.parametrize("encoding", ENCODINGS)
def test_a_coordinate_is_metres_and_passes_through_unscaled(encoding: str) -> None:
    build, _ = ENCODINGS[encoding]

    bounds = probe(build()).bounds

    assert bounds.minimum == (0.125, -0.25, -3.5)
    assert bounds.maximum == (123.5, 2048.0, 7.0)


def _export(tmp_path: Path, blob: bytes) -> Path:
    asset = _scan_asset(blob, ScanFrame.LIDAR_FLU)
    manifest = Manifest(
        schema_version=1,
        classes=(LabelClass(name="Car", geometries=(GeometryType.CUBOID_3D,)),),
        assets=(asset,),
    )
    exporter("kitti").export(
        cast(Any, None),
        manifest,
        tmp_path,
        content=lambda key: io.BytesIO(blob),
        assignment=None,
    )
    return tmp_path / "train" / "velodyne" / f"{asset.content_hash}.bin"


@pytest.mark.parametrize("encoding", ["pcd-ascii", "pcd-binary"])
def test_the_kitti_export_writes_the_same_finite_points_unscaled(
    tmp_path: Path, encoding: str
) -> None:
    written = _export(tmp_path, ENCODINGS[encoding][0]()).read_bytes()

    assert [row[:3] for row in struct.iter_unpack("<ffff", written)] == FINITE


@pytest.mark.parametrize(
    ("encoding", "named"),
    [
        ("ply-ascii", "PLY"),
        ("ply-little-endian", "PLY"),
        ("ply-big-endian", "PLY"),
        ("pcd-binary_compressed", "binary_compressed"),
    ],
)
def test_the_kitti_export_refuses_what_it_cannot_write_by_asset(
    tmp_path: Path, encoding: str, named: str
) -> None:
    with pytest.raises(ExportSourceUnreadable, match=f"asset .*{named}") as refused:
        _export(tmp_path, ENCODINGS[encoding][0]())

    assert error_code(refused.value) == "EXPORT_SOURCE_UNREADABLE"
