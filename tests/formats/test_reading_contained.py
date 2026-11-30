from pathlib import Path

import pytest
from PIL import Image
from tests.formats.test_tfrecord import _features, _picture, _write

from visionset.formats._reading import contained, files_under
from visionset.formats.tfrecord import TfrecordImporter
from visionset.formats.ultralytics import UltralyticsImporter
from visionset.kernel.errors import ImportSourceUnreadable


def test_contained_keeps_the_name_of_a_link_inside_the_source(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "real.txt").write_text("x")
    (src / "alias.txt").symlink_to(src / "real.txt")

    assert contained(src, src.resolve(), src / "alias.txt") == src / "alias.txt"


def test_contained_refuses_a_link_out_of_the_source(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (tmp_path / "outside.txt").write_text("x")
    (src / "escape.txt").symlink_to(tmp_path / "outside.txt")

    with pytest.raises(ImportSourceUnreadable):
        contained(src, src.resolve(), src / "escape.txt")


def test_files_under_names_a_link_inside_the_source_by_the_link(tmp_path: Path) -> None:
    (tmp_path / "pool").mkdir()
    (tmp_path / "pool" / "blob123.png").write_bytes(b"x")
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "a.png").symlink_to("../pool/blob123.png")

    found = files_under(tmp_path, tmp_path / "images", [".png"])

    assert found == [tmp_path / "images" / "a.png"]


def test_files_under_refuses_a_file_link_out_of_the_source(tmp_path: Path) -> None:
    src = tmp_path / "src"
    (src / "images").mkdir(parents=True)
    (tmp_path / "outside.png").write_bytes(b"x")
    (src / "images" / "a.png").symlink_to(tmp_path / "outside.png")

    with pytest.raises(ImportSourceUnreadable, match="outside the source"):
        files_under(src, src / "images", [".png"])


def test_a_yolo_image_linked_inside_the_source_imports_under_its_link_name(
    tmp_path: Path,
) -> None:
    (tmp_path / "pool").mkdir()
    Image.new("RGB", (8, 8)).save(tmp_path / "pool" / "blob123.png")
    (tmp_path / "images" / "train").mkdir(parents=True)
    (tmp_path / "images" / "train" / "a.png").symlink_to("../../pool/blob123.png")
    (tmp_path / "labels" / "train").mkdir(parents=True)
    (tmp_path / "labels" / "train" / "a.txt").write_text("0 0.5 0.5 0.2 0.2\n")
    (tmp_path / "data.yaml").write_text("names:\n  0: cat\n")

    dataset = UltralyticsImporter().read(tmp_path)

    (image,) = dataset.images
    assert image.path.name == "a.png"
    assert len(image.labels) == 1


def test_a_tfrecord_shard_linked_inside_the_source_keeps_its_link_name(tmp_path: Path) -> None:
    store = tmp_path / "store"
    _write(store, [_features(_picture(), filename="a.png")], name="abc.bin")
    src = tmp_path / "src"
    src.mkdir()
    (src / "label_map.pbtxt").write_text((store / "label_map.pbtxt").read_text())
    (src / "data").mkdir()
    (src / "data" / "abc.bin").write_bytes((store / "abc.bin").read_bytes())
    (src / "train.tfrecord-00000-of-00001").symlink_to("data/abc.bin")

    importer = TfrecordImporter()
    (image,) = importer.read(src).images

    assert image.path.parts[0] == "train.tfrecord-00000-of-00001"
    with importer.open(src, image.path) as served:
        assert served.read() == _picture()
