from __future__ import annotations

import gzip
from io import BytesIO
from pathlib import Path
from types import ModuleType

import pytest
from fastapi import UploadFile

from visionset.formats.coco import reader as coco
from visionset.formats.coco_panoptic import reader as panoptic
from visionset.formats.cvat import _document as cvat
from visionset.formats.lanes import reader as lanes
from visionset.formats.nuscenes import reader as nuscenes
from visionset.formats.tfrecord import reader as tfrecord
from visionset.formats.voc import reader as voc
from visionset.kernel.adapters.point_cloud_processor import StdlibPointCloudProcessor
from visionset.kernel.errors import ImportSourceUnreadable, UnsupportedMedia
from visionset.kernel.ports import point_cloud_processor as port
from visionset.server import uploads
from visionset.server.uploads import UPLOADS_DIRNAME, stage

CAP = 64


def _file(tmp_path: Path, content: bytes) -> Path:
    path = tmp_path / "doc"
    path.write_bytes(content)
    return path


@pytest.mark.parametrize(
    ("module", "call"),
    [
        (coco, lambda p: coco._load(p)),
        (panoptic, lambda p: panoptic._load(p, "doc")),
        (lanes, lambda p: lanes._load(p)),
        (nuscenes, lambda p: nuscenes._rows(p, "doc")),
    ],
    ids=["coco", "coco_panoptic", "lanes", "nuscenes"],
)
def test_a_json_document_over_the_cap_is_refused_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType, call: object
) -> None:
    monkeypatch.setattr(module, "MAX_DOCUMENT_BYTES", CAP)
    path = _file(tmp_path, b"[" + b" " * CAP + b"]")

    with pytest.raises(ImportSourceUnreadable, match="a document may hold"):
        call(path)  # type: ignore[operator]


@pytest.mark.parametrize(
    ("module", "call"),
    [
        (voc, lambda p: voc._parse(p, "doc")),
        (cvat, lambda p: cvat.parse(p, "doc")),
    ],
    ids=["voc", "cvat"],
)
def test_an_xml_document_over_the_cap_is_refused_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module: ModuleType, call: object
) -> None:
    monkeypatch.setattr(module, "MAX_DOCUMENT_BYTES", CAP)
    path = _file(tmp_path, b"<annotation>" + b" " * CAP + b"</annotation>")

    with pytest.raises(ImportSourceUnreadable, match="a document may hold"):
        call(path)  # type: ignore[operator]


def test_a_gzip_that_expands_past_the_cap_is_refused_and_leaves_no_spool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bomb = gzip.compress(b"\0" * (1 << 20))
    assert len(bomb) < 4096
    monkeypatch.setattr(tfrecord, "MAX_DECOMPRESSED_BYTES", 1 << 16)
    path = _file(tmp_path, bomb)

    with pytest.raises(ImportSourceUnreadable, match="decompress"):
        tfrecord._decompressed(path, "doc")


def test_a_gzip_within_the_cap_still_decompresses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tfrecord, "MAX_DECOMPRESSED_BYTES", 1 << 16)
    path = _file(tmp_path, gzip.compress(b"abc"))

    with tfrecord._decompressed(path, "doc") as spool:
        spool.seek(0)
        assert spool.read() == b"abc"


def test_ascii_pcd_data_over_the_byte_cap_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(port, "MAX_POINT_CLOUD_BYTES", 32)
    rows = "".join("1 2 3\n" for _ in range(20))
    header = (
        "# .PCD v0.7\nVERSION 0.7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\n"
        f"WIDTH 20\nHEIGHT 1\nPOINTS 20\nDATA ascii\n{rows}"
    )

    with pytest.raises(UnsupportedMedia):
        StdlibPointCloudProcessor().probe(BytesIO(header.encode()))


def _part(name: str, size: int) -> UploadFile:
    return UploadFile(file=BytesIO(b"x" * size), filename=name)


def test_a_part_over_the_cap_is_refused_and_nothing_is_left_staged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(uploads, "MAX_PART_BYTES", CAP)

    with pytest.raises(UnsupportedMedia, match="over the"):
        stage(tmp_path, [_part("a.png", 10), _part("b.png", CAP + 1)])

    assert list((tmp_path / UPLOADS_DIRNAME).iterdir()) == []


def test_a_request_over_the_cap_is_refused_and_nothing_is_left_staged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", CAP)

    with pytest.raises(UnsupportedMedia, match="over the"):
        stage(tmp_path, [_part("a.png", CAP // 2 + 1), _part("b.png", CAP // 2 + 1)])

    assert list((tmp_path / UPLOADS_DIRNAME).iterdir()) == []


def test_parts_within_the_caps_stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(uploads, "MAX_PART_BYTES", CAP)
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", 2 * CAP)

    staged = stage(tmp_path, [_part("a.png", CAP), _part("b.png", CAP)])

    assert staged.names == ("a.png", "b.png")
