"""Image signals: degraded fixtures flagged with reasons, a normal one not, read-only throughout."""

from __future__ import annotations

import hashlib
import io
import math
import struct
import zlib
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from PIL import Image
from tests.fixtures.media import (
    DEGRADATIONS,
    write_corrupt_image,
    write_degraded_image,
    write_exif_rotated_image,
    write_image,
)

from visionset.kernel import DatasetNotFound, InvalidImageSignalThresholds
from visionset.kernel.adapters.pillow_image_signal_meter import PillowImageSignalMeter
from visionset.kernel.domain import (
    EVIDENCE_CAP,
    Asset,
    DatasetMember,
    ImageMeasurement,
    ImageSignalCode,
    ImageSignalReport,
    ImageSignalThresholds,
    PointCloudBounds,
    PointCloudFormat,
    PointCloudMetadata,
    QualitySeverity,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.ports import ImageSignalMeter
from visionset.kernel.services import ProjectService, QualityService, WorkspaceService

C = ImageSignalCode
SCAN = PointCloudMetadata(
    format=PointCloudFormat.PCD,
    point_count=1,
    bounds=PointCloudBounds(minimum=(0.0, 0.0, 0.0), maximum=(1.0, 1.0, 1.0)),
    fields=("x", "y", "z"),
)
EXPECTED = {
    "blurred": C.IMAGE_BLURRY,
    "dark": C.IMAGE_UNDEREXPOSED,
    "bright": C.IMAGE_OVEREXPOSED,
    "flat": C.IMAGE_LOW_CONTRAST,
    "clipped": C.IMAGE_CLIPPED,
}


class Trunk:
    """A workspace whose dataset trunk holds exactly the files given, stored in the blob store."""

    def __init__(self, root: Path) -> None:
        self.workspace = WorkspaceService.init(root / "ws")
        self.project = ProjectService(self.workspace).create("signals")
        self.dataset_id = ProjectService(self.workspace).get_dataset(self.project.id).id
        self.ids: dict[str, UUID] = {}

    def add(self, name: str, path: Path | None, *, modality: str = "image") -> UUID:
        if path is None:
            content_hash = hashlib.sha256(name.encode()).hexdigest()
        else:
            with path.open("rb") as stream:
                content_hash = self.workspace.blob_store.put(stream)
        with self.workspace.unit_of_work() as uow:
            asset = uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    content_hash=content_hash,
                    uri=f"/incoming/{name}",
                    modality=modality,  # type: ignore[arg-type]
                    width=None if modality != "image" else 1,
                    height=None if modality != "image" else 1,
                    point_cloud=None if modality == "image" else SCAN,
                )
            )
            uow.dataset_members.add(DatasetMember(dataset_id=self.dataset_id, asset_id=asset.id))
        self.ids[name] = asset.id
        return asset.id

    def report(self, thresholds: ImageSignalThresholds | None = None) -> ImageSignalReport:
        return QualityService(self.workspace).assess_image_signals(self.dataset_id, thresholds)


@pytest.fixture
def trunk(tmp_path: Path) -> Iterator[Trunk]:
    made = Trunk(tmp_path)
    yield made
    made.workspace.close()


def _flags(report: ImageSignalReport) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for signal in report.signals:
        for row in signal.evidence:
            found.setdefault(row.asset_id, set()).add(signal.code)
    return found


def _degraded(trunk: Trunk, tmp_path: Path) -> None:
    trunk.add("normal", write_image(tmp_path / "in" / "normal.png", size=(256, 192)))
    trunk.add("normal-jpeg", write_image(tmp_path / "in" / "normal.jpg", size=(256, 192), seed=3))
    for how in DEGRADATIONS:
        trunk.add(how, write_degraded_image(tmp_path / "in" / f"{how}.png", how))
    trunk.add("tiny", write_image(tmp_path / "in" / "tiny.png"))
    trunk.add("wide", write_image(tmp_path / "in" / "wide.png", size=(640, 80)))


def test_each_degraded_fixture_is_flagged_with_its_reason_and_a_normal_image_is_not(
    trunk: Trunk, tmp_path: Path
) -> None:
    _degraded(trunk, tmp_path)
    report = trunk.report()
    flags = _flags(report)

    for how, code in EXPECTED.items():
        assert code in flags[str(trunk.ids[how])], how
    assert C.IMAGE_TOO_SMALL in flags[str(trunk.ids["tiny"])]
    assert flags[str(trunk.ids["wide"])] == {C.IMAGE_ASPECT_EXTREME}
    assert flags[str(trunk.ids["blurred"])] == {C.IMAGE_BLURRY}
    assert flags[str(trunk.ids["clipped"])] == {C.IMAGE_CLIPPED}
    assert str(trunk.ids["normal"]) not in flags
    assert str(trunk.ids["normal-jpeg"]) not in flags

    assert (report.assets, report.measured, report.skipped) == (9, 9, 0)
    assert report.flagged == len(flags) == 7
    assert all(one.severity is QualitySeverity.INFO for one in report.signals)
    assert all("not a confirmed defect" in one.message for one in report.signals)


def test_evidence_carries_the_measured_value_and_the_threshold_it_crossed(
    trunk: Trunk, tmp_path: Path
) -> None:
    trunk.add("dark", write_degraded_image(tmp_path / "dark.png", "dark"))
    trunk.add("wide", write_image(tmp_path / "wide.png", size=(640, 80)))
    report = trunk.report()
    by_code = {one.code: one for one in report.signals}

    (dark,) = by_code[C.IMAGE_UNDEREXPOSED].evidence
    assert dark.threshold == 40.0
    assert dark.measured is not None and dark.measured < 40.0
    (wide,) = by_code[C.IMAGE_ASPECT_EXTREME].evidence
    assert (wide.measured, wide.threshold) == (8.0, 4.0)


def test_thresholds_are_configurable(trunk: Trunk, tmp_path: Path) -> None:
    trunk.add("normal", write_image(tmp_path / "normal.png", size=(256, 192)))
    trunk.add("wide", write_image(tmp_path / "wide.png", size=(640, 80)))

    strict = trunk.report(ImageSignalThresholds(min_short_edge=200, min_sharpness=5000))
    assert _flags(strict)[str(trunk.ids["normal"])] == {C.IMAGE_TOO_SMALL, C.IMAGE_BLURRY}

    lenient = trunk.report(ImageSignalThresholds.overriding(max_aspect_ratio=10, min_contrast=None))
    assert _flags(lenient) == {}
    assert lenient.thresholds.max_aspect_ratio == 10
    assert lenient.thresholds.min_contrast == ImageSignalThresholds().min_contrast


def test_invalid_thresholds_are_refused_with_a_coded_error() -> None:
    for given in (
        {"min_short_edge": 0},
        {"max_aspect_ratio": 0.5},
        {"min_sharpness": -1},
        {"min_brightness": 300},
        {"max_clipped_fraction": 1.5},
        {"min_contrast": math.nan},
        {"max_aspect_ratio": math.inf},
        {"min_brightness": 200, "max_brightness": 100},
    ):
        with pytest.raises(InvalidImageSignalThresholds) as caught:
            ImageSignalThresholds.overriding(**given)
            pytest.fail(f"{given!r} was accepted")
        assert ERROR_CODES[type(caught.value)] == "INVALID_IMAGE_SIGNAL_THRESHOLDS", given


def test_missing_and_corrupt_media_are_unmeasurable_and_other_modalities_are_skipped(
    trunk: Trunk, tmp_path: Path
) -> None:
    trunk.add("normal", write_image(tmp_path / "normal.png", size=(256, 192)))
    trunk.add("corrupt", write_corrupt_image(tmp_path / "corrupt.png", size=(256, 192)))
    trunk.add("missing", None)
    trunk.add("scan", None, modality="point_cloud")
    report = trunk.report()

    (signal,) = report.signals
    assert signal.code == C.IMAGE_UNMEASURABLE
    assert {row.asset_id for row in signal.evidence} == {
        str(trunk.ids["corrupt"]),
        str(trunk.ids["missing"]),
    }
    assert all(row.measured is None and row.threshold is None for row in signal.evidence)
    assert (report.assets, report.measured, report.skipped, report.flagged) == (4, 1, 1, 2)


def test_the_report_reads_only(trunk: Trunk, tmp_path: Path) -> None:
    _degraded(trunk, tmp_path)
    root = trunk.workspace.root
    before = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}
    trunk.report()
    trunk.report(ImageSignalThresholds(min_sharpness=10_000))
    after = {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}
    assert after.keys() == before.keys()
    assert all(after[p] == before[p] for p in before if p.suffix not in {".db-wal", ".db-shm"})
    with trunk.workspace.unit_of_work() as uow:
        assert len(uow.dataset_members.list(trunk.dataset_id)) == 9


def test_the_report_is_deterministic_and_ordered(trunk: Trunk, tmp_path: Path) -> None:
    _degraded(trunk, tmp_path)
    first, second = trunk.report(), trunk.report()
    assert first.model_dump_json() == second.model_dump_json()
    assert [one.code for one in first.signals] == sorted(one.code for one in first.signals)
    for signal in first.signals:
        ids = [row.asset_id for row in signal.evidence]
        assert ids == sorted(ids)


def test_evidence_is_capped_and_the_count_stays_exact(trunk: Trunk, tmp_path: Path) -> None:
    total = EVIDENCE_CAP + 3
    for index in range(total):
        trunk.add(f"t{index}", write_image(tmp_path / f"t{index}.png", seed=index))
    report = trunk.report()
    (small,) = [one for one in report.signals if one.code == C.IMAGE_TOO_SMALL]
    assert small.count == total
    assert len(small.evidence) == EVIDENCE_CAP
    assert small.truncated and report.truncated
    everyone = sorted(str(one) for one in trunk.ids.values())
    assert [row.asset_id for row in small.evidence] == everyone[:EVIDENCE_CAP]


def test_an_empty_dataset_reports_nothing(trunk: Trunk) -> None:
    report = trunk.report()
    assert (report.assets, report.measured, report.flagged, report.signals) == (0, 0, 0, ())


def test_the_meter_applies_exif_orientation_as_probe_does(tmp_path: Path) -> None:
    path = write_exif_rotated_image(tmp_path / "turned.jpg")
    with path.open("rb") as stream:
        found = PillowImageSignalMeter().measure(stream)
    assert (found.width, found.height) == (24, 32)


def test_the_service_takes_any_meter_through_the_port(trunk: Trunk, tmp_path: Path) -> None:
    class Fixed:
        def measure(self, content: io.BufferedIOBase, *, name: str | None = None):  # type: ignore[no-untyped-def]
            return ImageMeasurement(
                width=10, height=10, sharpness=0, brightness=0, contrast=0, clipped_fraction=0
            )

    assert isinstance(Fixed(), ImageSignalMeter)
    trunk.add("any", write_image(tmp_path / "any.png", size=(256, 192)))
    report = QualityService(trunk.workspace, meter=Fixed()).assess_image_signals(trunk.dataset_id)
    assert {one.code for one in report.signals} == {
        C.IMAGE_TOO_SMALL,
        C.IMAGE_BLURRY,
        C.IMAGE_UNDEREXPOSED,
        C.IMAGE_LOW_CONTRAST,
    }


def test_an_unknown_dataset_is_refused(trunk: Trunk) -> None:
    with pytest.raises(DatasetNotFound):
        QualityService(trunk.workspace).assess_image_signals(uuid4())


def _png(width: int, height: int, colour_type: int, depth: int, rows: list[bytes]) -> bytes:
    """A PNG written by hand, because Pillow cannot write 16 bits per channel."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, depth, colour_type, 0, 0, 0)
    raw = b"".join(b"\0" + row for row in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


RAMP = (256, 192)


def _measure(data: bytes) -> ImageMeasurement:
    return PillowImageSignalMeter().measure(io.BytesIO(data), name="ramp.png")


def _saved(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def test_colour_alpha_palette_and_16_bit_colour_measure_as_their_8_bit_grey() -> None:
    width, height = RAMP
    grey = Image.new("L", RAMP)
    grey.putdata([x for _ in range(height) for x in range(width)])
    expected = _measure(_saved(grey))
    deep_colour = _png(
        width,
        height,
        2,
        16,
        [b"".join(struct.pack(">HHH", x * 257, x * 257, x * 257) for x in range(width))] * height,
    )

    for data in (
        _saved(grey.convert("RGB")),
        _saved(grey.convert("RGBA")),
        _saved(grey.convert("LA")),
        _saved(grey.convert("P")),
        deep_colour,
    ):
        assert _measure(data) == expected
    assert (expected.brightness, expected.clipped_fraction) == (127.5, 0.0234)


def test_alpha_is_ignored_so_the_colour_under_a_transparent_pixel_counts() -> None:
    width, height = RAMP
    grey = Image.new("L", RAMP)
    grey.putdata([x for _ in range(height) for x in range(width)])
    expected = _measure(_saved(grey))
    half = Image.new("L", RAMP)
    half.putdata([0 if x < width // 2 else 255 for _ in range(height) for x in range(width)])

    for mode in ("RGBA", "LA"):
        for alpha in (Image.new("L", RAMP, 0), half):
            seen = grey.convert(mode)
            seen.putalpha(alpha)
            assert _measure(_saved(seen)) == expected, mode


def test_a_16_bit_greyscale_png_is_clamped_to_8_bits_not_scaled() -> None:
    """A stated limit: every sample above 255 reads as white, so the image reads as clipped."""
    width, height = RAMP
    deep_grey = _png(
        width, height, 0, 16, [b"".join(struct.pack(">H", x * 257) for x in range(width))] * height
    )

    found = _measure(deep_grey)

    assert found.clipped_fraction == 1.0
    assert found.brightness > 250
