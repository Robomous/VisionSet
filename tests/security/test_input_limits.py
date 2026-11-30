from __future__ import annotations

import gzip
import os
import tempfile
import threading
from io import BytesIO
from pathlib import Path
from types import ModuleType
from typing import IO, Any

import pytest
from fastapi import UploadFile

from visionset.formats import _reading
from visionset.formats.coco import reader as coco
from visionset.formats.coco_panoptic import reader as panoptic
from visionset.formats.cvat import _document as cvat
from visionset.formats.lanes import reader as lanes
from visionset.formats.nuscenes import reader as nuscenes
from visionset.formats.segmentation_png import reader as segmentation
from visionset.formats.tfrecord import reader as tfrecord
from visionset.formats.voc import reader as voc
from visionset.kernel.adapters.point_cloud_processor import StdlibPointCloudProcessor
from visionset.kernel.errors import ImportSourceUnreadable, UnsupportedMedia, UploadTooLarge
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


def test_a_json_document_of_exactly_the_cap_is_read_and_one_byte_more_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(coco, "MAX_DOCUMENT_BYTES", CAP)

    assert coco._load(_file(tmp_path, b"{}" + b" " * (CAP - 2))) == {}
    with pytest.raises(ImportSourceUnreadable, match="a document may hold"):
        coco._load(_file(tmp_path, b"{}" + b" " * (CAP - 1)))


def test_an_xml_document_of_exactly_the_cap_is_read_and_one_byte_more_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(voc, "MAX_DOCUMENT_BYTES", CAP)
    body = b"<annotation></annotation>"

    voc._parse(_file(tmp_path, body + b" " * (CAP - len(body))), "doc")
    with pytest.raises(ImportSourceUnreadable, match="a document may hold"):
        voc._parse(_file(tmp_path, body + b" " * (CAP - len(body) + 1)), "doc")


def test_a_fifo_cannot_slip_past_the_document_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(coco, "MAX_DOCUMENT_BYTES", CAP)
    fifo = tmp_path / "doc"
    os.mkfifo(fifo)

    def feed() -> None:
        with fifo.open("wb") as sink:
            sink.write(b"[" + b" " * (4 * CAP))

    writer = threading.Thread(target=feed, daemon=True)
    writer.start()
    with pytest.raises(ImportSourceUnreadable, match="a document may hold"):
        coco._load(fifo)
    writer.join(timeout=5)


def test_a_text_annotation_over_the_cap_is_refused_and_exactly_the_cap_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_reading, "MAX_TEXT_BYTES", CAP)

    assert _reading.read_text(_file(tmp_path, b"a" * CAP), "doc") == "a" * CAP
    with pytest.raises(ImportSourceUnreadable, match="a document may hold"):
        _reading.read_text(_file(tmp_path, b"a" * (CAP + 1)), "doc")


def test_a_segmentation_descriptor_over_the_cap_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_reading, "MAX_TEXT_BYTES", CAP)
    (tmp_path / segmentation.DESCRIPTOR_FILENAME).write_bytes(b"{" + b" " * CAP + b"}")

    with pytest.raises(ImportSourceUnreadable, match="a document may hold"):
        segmentation.read_descriptor(tmp_path)


def test_a_gzip_that_expands_past_the_cap_is_refused_and_leaves_no_spool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bomb = gzip.compress(b"\0" * (1 << 20))
    assert len(bomb) < 4096
    monkeypatch.setattr(tfrecord, "MAX_DECOMPRESSED_BYTES", 1 << 16)
    created: list[IO[bytes]] = []
    real = tempfile.TemporaryFile

    def tracked(*args: Any, **kwargs: Any) -> IO[bytes]:
        handle = real(*args, **kwargs)
        created.append(handle)
        return handle

    monkeypatch.setattr(tfrecord.tempfile, "TemporaryFile", tracked)
    path = _file(tmp_path, bomb)

    with pytest.raises(ImportSourceUnreadable, match="decompress"):
        tfrecord._decompressed(path, "doc", 1 << 40)

    assert len(created) == 1
    assert created[0].closed


def test_a_gzip_of_exactly_the_cap_decompresses_and_one_byte_more_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tfrecord, "MAX_DECOMPRESSED_BYTES", CAP)

    with tfrecord._decompressed(_file(tmp_path, gzip.compress(b"a" * CAP)), "doc", 1 << 40):
        pass
    with pytest.raises(ImportSourceUnreadable, match="decompress"):
        tfrecord._decompressed(_file(tmp_path, gzip.compress(b"a" * (CAP + 1))), "doc", 1 << 40)


def test_gzip_files_together_cannot_pass_the_importer_wide_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tfrecord, "MAX_DECOMPRESSED_BYTES", 1 << 20)
    monkeypatch.setattr(tfrecord, "MAX_TOTAL_DECOMPRESSED_BYTES", 3 * CAP // 2)
    first, second = tmp_path / "a.gz", tmp_path / "b.gz"
    for path in (first, second):
        path.write_bytes(gzip.compress(b"\x1f" * CAP))
    importer = tfrecord.TfrecordImporter()

    importer._hold(first, "a")
    with pytest.raises(ImportSourceUnreadable, match="together"):
        importer._hold(second, "b")

    assert len(importer._spools) == 1
    importer.close()
    assert importer._spools == []
    importer._hold(second, "b")
    importer.close()


def test_a_gzip_within_the_cap_still_decompresses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tfrecord, "MAX_DECOMPRESSED_BYTES", 1 << 16)
    path = _file(tmp_path, gzip.compress(b"abc"))

    with tfrecord._decompressed(path, "doc", 1 << 40) as spool:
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

    with pytest.raises(UploadTooLarge, match="over the"):
        stage(tmp_path, [_part("a.png", 10), _part("b.png", CAP + 1)])

    assert list((tmp_path / UPLOADS_DIRNAME).iterdir()) == []


def test_a_request_over_the_cap_is_refused_and_nothing_is_left_staged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", CAP)

    with pytest.raises(UploadTooLarge, match="over the"):
        stage(tmp_path, [_part("a.png", CAP // 2 + 1), _part("b.png", CAP // 2 + 1)])

    assert list((tmp_path / UPLOADS_DIRNAME).iterdir()) == []


def test_parts_within_the_caps_stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(uploads, "MAX_PART_BYTES", CAP)
    monkeypatch.setattr(uploads, "MAX_REQUEST_BYTES", 2 * CAP)

    staged = stage(tmp_path, [_part("a.png", CAP), _part("b.png", CAP)])

    assert staged.names == ("a.png", "b.png")
