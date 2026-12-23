"""Depth maps supplied as image files or along the ray, and what an attach reports (#1714)."""

from __future__ import annotations

import struct
from io import BytesIO
from math import isnan, nan, sqrt
from pathlib import Path

import pytest
from PIL import Image
from tests.kernel.test_depth import Rig, _encoded, _raster

from visionset.kernel import (
    CalibrationMissing,
    CalibrationResolutionMismatch,
    DepthMapInvalid,
    DepthNotFound,
    DepthResolutionMismatch,
)
from visionset.kernel.domain import (
    Calibration,
    CameraIntrinsics,
    DepthConvention,
    DepthLossKind,
    DepthRaster,
    PlumbBobDistortion,
    SensorExtrinsics,
    decode_depth,
    ray_to_z,
    read_depth,
)
from visionset.kernel.services import CalibrationService

_IDENTITY = SensorExtrinsics(
    rotation=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), translation=(0.0, 0.0, 0.0)
)


@pytest.fixture()
def rig(tmp_path: Path) -> object:
    made = Rig(tmp_path)
    yield made
    made.close()


def _calibration(
    *,
    fx: float = 2.0,
    fy: float = 2.0,
    cx: float = 2.0,
    cy: float = 1.5,
    width: int = 4,
    height: int = 3,
    distortion: PlumbBobDistortion | None = None,
) -> Calibration:
    return Calibration(
        intrinsics=CameraIntrinsics(fx=fx, fy=fy, cx=cx, cy=cy, width=width, height=height),
        extrinsics=_IDENTITY,
        distortion=distortion,
    )


def _float_tiff(width: int, height: int, samples: list[float]) -> bytes:
    image = Image.frombytes("F", (width, height), struct.pack(f"<{len(samples)}f", *samples))
    out = BytesIO()
    image.save(out, format="TIFF")
    return out.getvalue()


def _png16(width: int, height: int, counts: list[int]) -> bytes:
    image = Image.frombytes("I;16", (width, height), struct.pack(f"<{len(counts)}H", *counts))
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def _values(rig: Rig) -> list[float]:
    return list(rig.depths.read(rig.project.id, rig.image.id).values)


# --- z-depth as supplied ------------------------------------------------------


def test_a_z_map_in_the_stored_encoding_reports_no_loss(rig: Rig) -> None:
    attached = rig.depths.attach(rig.project.id, rig.image.id, _encoded(4, 3, [2.0] * 12))

    assert attached.losses == ()
    assert (attached.depth.valid_pixel_count, attached.depth.min_depth_m) == (12, 2.0)


def test_a_float_tiff_is_metres_with_non_finite_pixels_invalid(rig: Rig) -> None:
    samples = [nan, float("inf"), float("-inf"), *([1.5] * 8), 6.25]

    attached = rig.depths.attach(rig.project.id, rig.image.id, _float_tiff(4, 3, samples))

    assert attached.losses == ()
    depth = attached.depth
    assert (depth.valid_pixel_count, depth.min_depth_m, depth.max_depth_m) == (9, 1.5, 6.25)
    stored = _values(rig)
    assert all(isnan(value) for value in stored[:3])
    assert stored[3:] == [1.5] * 8 + [6.25]


def test_a_float_tiff_holding_zero_is_refused(rig: Rig) -> None:
    with pytest.raises(DepthMapInvalid, match=r"pixel \(3, 2\) holds 0.0"):
        rig.depths.attach(rig.project.id, rig.image.id, _float_tiff(4, 3, [1.0] * 11 + [0.0]))
    with pytest.raises(DepthNotFound):
        rig.depths.get(rig.project.id, rig.image.id)


def test_a_float_tiff_of_another_size_is_refused(rig: Rig) -> None:
    with pytest.raises(DepthResolutionMismatch, match="4x3.*3x4"):
        rig.depths.attach(rig.project.id, rig.image.id, _float_tiff(3, 4, [1.0] * 12))


def test_a_scale_for_metres_is_refused_rather_than_ignored(rig: Rig) -> None:
    with pytest.raises(DepthMapInvalid, match="metres already"):
        rig.depths.attach(rig.project.id, rig.image.id, _float_tiff(4, 3, [1.0] * 12), scale=0.001)
    with pytest.raises(DepthMapInvalid, match="metres already"):
        rig.depths.attach(rig.project.id, rig.image.id, _encoded(4, 3, [1.0] * 12), invalid_value=0)


def test_bytes_that_are_no_depth_image_are_refused(rig: Rig) -> None:
    for data, match in (
        (b"not an image at all", "neither VSDEPTH1"),
        (None, "mode 'L'"),
        (None, "mode 'RGB'"),
    ):
        if data is None:
            mode = match.split("'")[1]
            out = BytesIO()
            Image.new(mode, (4, 3)).save(out, format="PNG")
            data = out.getvalue()
        with pytest.raises(DepthMapInvalid, match=match):
            rig.depths.attach(rig.project.id, rig.image.id, data)
            pytest.fail(f"{(data, match)!r} was accepted")


# --- integer counts -----------------------------------------------------------


def test_16_bit_counts_are_scaled_and_the_conversion_is_reported(rig: Rig) -> None:
    counts = [0, *([1500] * 10), 65535]

    attached = rig.depths.attach(
        rig.project.id, rig.image.id, _png16(4, 3, counts), scale=0.001, invalid_value=0
    )

    (loss,) = attached.losses
    assert loss.kind is DepthLossKind.INTEGER_COUNTS
    assert "0.001" in loss.reason
    depth = attached.depth
    assert depth.valid_pixel_count == 11
    assert depth.min_depth_m == pytest.approx(1.5, rel=1e-6)
    assert depth.max_depth_m == pytest.approx(65.535, rel=1e-6)
    stored = _values(rig)
    assert isnan(stored[0])
    assert stored[1] == pytest.approx(1.5, rel=1e-6)


def test_the_invalid_count_is_the_one_stated(rig: Rig) -> None:
    attached = rig.depths.attach(
        rig.project.id,
        rig.image.id,
        _png16(4, 3, [7, *([1000] * 11)]),
        scale=0.01,
        invalid_value=1000,
    )

    assert attached.depth.valid_pixel_count == 1
    assert attached.depth.min_depth_m == pytest.approx(0.07, rel=1e-6)


def test_counts_need_a_positive_scale_and_an_invalid_value(rig: Rig) -> None:
    for scale, invalid_value, match in (
        (None, 0, "give scale"),
        (0.001, None, "give scale"),
        (0.0, 0, "positive number"),
        (-0.001, 0, "positive number"),
        (float("nan"), 0, "positive number"),
    ):
        with pytest.raises(DepthMapInvalid, match=match):
            rig.depths.attach(
                rig.project.id,
                rig.image.id,
                _png16(4, 3, [1000] * 12),
                scale=scale,
                invalid_value=invalid_value,
            )
            pytest.fail(f"{(scale, invalid_value, match)!r} was accepted")


def test_a_zero_count_that_is_not_the_invalid_value_is_refused(rig: Rig) -> None:
    with pytest.raises(DepthMapInvalid, match="holds 0.0"):
        rig.depths.attach(
            rig.project.id,
            rig.image.id,
            _png16(4, 3, [0, *([1000] * 11)]),
            scale=0.001,
            invalid_value=65535,
        )


# --- distance along the ray ---------------------------------------------------


def test_a_ray_map_is_converted_to_z_with_the_asset_calibration(rig: Rig) -> None:
    CalibrationService(rig.workspace).set_asset_calibration(
        rig.project.id, rig.image.id, _calibration()
    )
    samples = [10.0] * 12
    samples[11] = nan

    attached = rig.depths.attach(
        rig.project.id,
        rig.image.id,
        _encoded(4, 3, samples),
        convention=DepthConvention.RAY,
    )

    (loss,) = attached.losses
    assert loss.kind is DepthLossKind.RAY_TO_Z
    stored = _values(rig)
    # Pixel (0, 0): centre (0.5, 0.5), ray (-0.75, -0.5, 1) with fx = fy = 2, cx = 2, cy = 1.5.
    assert stored[0] == pytest.approx(10.0 / sqrt(1.8125), rel=1e-6)
    assert stored[0] == pytest.approx(7.427813527, rel=1e-6)
    # Pixels (1, 1) and (2, 1): rays (-+0.25, 0, 1).
    assert stored[5] == pytest.approx(9.701425001, rel=1e-6)
    assert stored[6] == pytest.approx(stored[5], rel=1e-7)
    assert isnan(stored[11])
    assert attached.depth.valid_pixel_count == 11
    assert attached.depth.max_depth_m == pytest.approx(9.701425001, rel=1e-6)


def test_a_ray_map_reads_the_skew_into_the_ray(rig: Rig) -> None:
    skewed = _calibration().model_copy(
        update={"intrinsics": _calibration().intrinsics.model_copy(update={"skew": 1.0})}
    )
    CalibrationService(rig.workspace).set_asset_calibration(rig.project.id, rig.image.id, skewed)

    rig.depths.attach(rig.project.id, rig.image.id, _encoded(4, 3, [10.0] * 12), convention="ray")

    # Pixel (0, 0): b = -0.5, a = (0.5 - 2 - 1 * -0.5) / 2 = -0.5.
    assert _values(rig)[0] == pytest.approx(10.0 / sqrt(1.5), rel=1e-6)


def _distort(a: float, b: float, d: PlumbBobDistortion) -> tuple[float, float]:
    r2 = a * a + b * b
    radial = 1 + d.k1 * r2 + d.k2 * r2 * r2 + d.k3 * r2**3
    return (
        a * radial + 2 * d.p1 * a * b + d.p2 * (r2 + 2 * a * a),
        b * radial + d.p1 * (r2 + 2 * b * b) + 2 * d.p2 * a * b,
    )


def test_a_ray_map_undoes_the_lens_distortion_before_taking_the_ray(rig: Rig) -> None:
    distortion = PlumbBobDistortion(k1=-0.2, k2=0.05, p1=0.001, p2=-0.002, k3=0.01)
    a, b = 0.4, -0.3
    da, db = _distort(a, b, distortion)
    # Ten focal lengths per pixel, so every pixel stays inside the lens's
    # invertible field, with the principal point placed so that pixel (0, 0)'s
    # centre is the distorted image of the ray (a, b, 1).
    calibration = _calibration(
        fx=10.0, fy=10.0, cx=0.5 - 10.0 * da, cy=0.5 - 10.0 * db, distortion=distortion
    )
    CalibrationService(rig.workspace).set_asset_calibration(
        rig.project.id, rig.image.id, calibration
    )

    rig.depths.attach(rig.project.id, rig.image.id, _encoded(4, 3, [10.0] * 12), convention="ray")

    assert _values(rig)[0] == pytest.approx(10.0 / sqrt(1 + a * a + b * b), rel=1e-6)


def test_a_lens_distortion_that_cannot_be_undone_refuses_the_ray_map(rig: Rig) -> None:
    for k1 in (
        -0.5,
        -1.0,
    ):
        calibration = _calibration(
            fx=1.5, fy=1.5, distortion=PlumbBobDistortion(k1=k1, k2=0.0, p1=0.0, p2=0.0, k3=0.0)
        )
        CalibrationService(rig.workspace).set_asset_calibration(
            rig.project.id, rig.image.id, calibration
        )

        with pytest.raises(DepthMapInvalid, match="distortion cannot be undone"):
            rig.depths.attach(
                rig.project.id, rig.image.id, _encoded(4, 3, [10.0] * 12), convention="ray"
            )
            pytest.fail(f"{k1!r} was accepted")
        with pytest.raises(DepthNotFound):
            rig.depths.get(rig.project.id, rig.image.id)
            pytest.fail(f"{k1!r} was accepted")


def test_ray_to_z_refuses_a_pixel_whose_ray_the_lens_hides() -> None:
    for k1, k2 in (
        (-1.0, 0.0),
        (-0.5, 0.0),
        (0.0, 1.0),
    ):
        calibration = _calibration(
            fx=1.0,
            fy=1.0,
            cx=-0.5,
            cy=0.5,
            width=1,
            height=1,
            distortion=PlumbBobDistortion(k1=k1, k2=k2, p1=0.0, p2=0.0, k3=0.0),
        )
        with pytest.raises(DepthMapInvalid, match=r"cannot be undone at pixel \(0, 0\)"):
            ray_to_z(DepthRaster.of(1, 1, [10.0]), calibration)
            pytest.fail(f"{(k1, k2)!r} was accepted")


def test_a_strong_barrel_lens_still_converges_to_its_rays(rig: Rig) -> None:
    distortion = PlumbBobDistortion(k1=-0.3, k2=0.1, p1=0.001, p2=0.001, k3=0.0)
    rays = [((x - 1.5) * 0.3, (y - 1.0) * 0.3) for y in range(3) for x in range(4)]
    distorted = [_distort(a, b, distortion) for a, b in rays]
    corner = rays[0]
    da, db = distorted[0]
    calibration = _calibration(
        fx=10.0, fy=10.0, cx=0.5 - 10.0 * da, cy=0.5 - 10.0 * db, distortion=distortion
    )
    CalibrationService(rig.workspace).set_asset_calibration(
        rig.project.id, rig.image.id, calibration
    )

    rig.depths.attach(rig.project.id, rig.image.id, _encoded(4, 3, [10.0] * 12), convention="ray")

    assert _values(rig)[0] == pytest.approx(
        10.0 / sqrt(1 + corner[0] ** 2 + corner[1] ** 2), rel=1e-6
    )


def test_a_ray_map_from_16_bit_counts_reports_both_conversions(rig: Rig) -> None:
    CalibrationService(rig.workspace).set_asset_calibration(
        rig.project.id, rig.image.id, _calibration()
    )

    attached = rig.depths.attach(
        rig.project.id,
        rig.image.id,
        _png16(4, 3, [10000] * 12),
        scale=0.001,
        invalid_value=0,
        convention="ray",
    )

    assert [loss.kind for loss in attached.losses] == [
        DepthLossKind.INTEGER_COUNTS,
        DepthLossKind.RAY_TO_Z,
    ]
    assert _values(rig)[0] == pytest.approx(7.427813527, rel=1e-6)


def test_a_ray_map_without_a_calibration_is_refused_and_nothing_is_stored(rig: Rig) -> None:
    with pytest.raises(CalibrationMissing, match="along the ray"):
        rig.depths.attach(
            rig.project.id, rig.image.id, _encoded(4, 3, [10.0] * 12), convention="ray"
        )
    with pytest.raises(DepthNotFound):
        rig.depths.get(rig.project.id, rig.image.id)


def test_a_ray_map_against_a_calibration_of_another_size_is_refused(rig: Rig) -> None:
    with rig.workspace.unit_of_work() as uow:
        asset = uow.assets.get(rig.image.id)
        assert asset is not None
        uow.assets.update(asset.model_copy(update={"calibration": _calibration(width=8, height=6)}))

    with pytest.raises(CalibrationResolutionMismatch, match="8x6"):
        rig.depths.attach(
            rig.project.id, rig.image.id, _encoded(4, 3, [10.0] * 12), convention="ray"
        )


def test_a_z_map_needs_no_calibration(rig: Rig) -> None:
    attached = rig.depths.attach(rig.project.id, rig.image.id, _raster(), convention="z")

    assert attached.losses == ()
    assert _values(rig) == [2.5] * 12


def test_a_stored_encoding_must_be_exactly_its_header_and_samples(rig: Rig) -> None:
    for data, match in (
        (_encoded(4, 3, [1.0] * 11), "ends before them"),
        (_encoded(4, 3, [1.0] * 12) + b"\x00", "runs past them"),
        (b"VSDEPTH1\x04\x00", "16-byte header"),
    ):
        with pytest.raises(DepthMapInvalid, match=match):
            rig.depths.attach(rig.project.id, rig.image.id, data)
            pytest.fail(f"{(data, match)!r} was accepted")


class _CountingStream(BytesIO):
    def __init__(self, data: bytes) -> None:
        super().__init__(data)
        self.largest_read = 0

    def read(self, size: int | None = -1, /) -> bytes:
        self.largest_read = max(self.largest_read, -1 if size is None else size)
        return super().read(size)


_TRUNCATED = _encoded(4, 3, [1.0] * 12)[:-2]
_HUGE = struct.pack("<8sII", b"VSDEPTH1", 0xFFFFFFFF, 0xFFFFFFFF) + b"\x00" * 8


def test_a_map_cut_short_mid_sample_is_refused_as_invalid(rig: Rig) -> None:
    for as_stream in (
        False,
        True,
    ):
        data: bytes | BytesIO = BytesIO(_TRUNCATED) if as_stream else _TRUNCATED
        with pytest.raises(DepthMapInvalid, match="ends before them"):
            rig.depths.attach(rig.project.id, rig.image.id, data)
            pytest.fail(f"{as_stream!r} was accepted")


def test_a_header_naming_a_huge_size_is_refused_before_a_sample_is_read(rig: Rig) -> None:
    for as_stream in (
        False,
        True,
    ):
        stream = _CountingStream(_HUGE)
        with pytest.raises(DepthResolutionMismatch, match="4x3; the depth map is 4294967295x"):
            rig.depths.attach(rig.project.id, rig.image.id, stream if as_stream else _HUGE)
            pytest.fail(f"{as_stream!r} was accepted")
        if as_stream:
            assert stream.largest_read <= 16


def test_reading_a_bad_stored_map_is_refused_as_invalid() -> None:
    for data in (
        _HUGE,
        _TRUNCATED,
    ):
        for as_stream in (
            False,
            True,
        ):
            with pytest.raises(DepthMapInvalid):
                if as_stream:
                    read_depth(BytesIO(data))
                else:
                    decode_depth(data)
                pytest.fail(f"{(data, as_stream)!r} was accepted")


def test_an_image_of_another_size_is_refused_before_its_pixels_are_decoded(rig: Rig) -> None:
    whole = _png16(3, 4, [1000] * 12)
    cut = whole[: whole.index(b"IDAT") + 6]
    with pytest.raises(DepthResolutionMismatch, match="4x3; the depth map is 3x4"):
        rig.depths.attach(rig.project.id, rig.image.id, cut, scale=0.001, invalid_value=0)


def test_an_open_stream_is_read_from_its_start(rig: Rig) -> None:
    stream = BytesIO(_float_tiff(4, 3, [3.0] * 12))
    stream.seek(5)

    attached = rig.depths.attach(rig.project.id, rig.image.id, stream)

    assert attached.depth.min_depth_m == 3.0
