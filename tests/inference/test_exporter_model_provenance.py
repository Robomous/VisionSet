# usage: uv run pytest tests/inference/test_exporter_model_provenance.py
"""Which exports still name the model that proposed a label.

COCO keeps the model reference, CVAT keeps only the coarse ``source`` attribute,
and every other first-party exporter drops provenance because its format has
nowhere to put it. A new exporter fails the partition test until someone
decides which of the three it is."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.exporting import export_or_refused
from tests.inference.test_model_label_release_path import MODEL_REF, propose
from tests.kernel.test_annotation_conformance import Fixture

from visionset.formats.registry import exporters
from visionset.kernel.domain import AssetProgress, GeometryType, LabelClass

FIRST_PARTY = {
    name: plugin
    for name, plugin in exporters().items()
    if type(plugin).__module__.startswith("visionset.formats.")
}
KEEPS_MODEL_REF = {"coco"}
KEEPS_SOURCE_ONLY = {"cvat-images"}
#: Writes no box of the release (or, for `icdar2015`, no label of a class designating text),
#: so writes none of its labels and is refused.
NO_BOX_OUTPUT = {
    "bdd100k-lane",
    "classification",
    "classification-dir",
    "coco-panoptic",
    "culane",
    "curvelanes",
    "cvat-video",
    "dota",
    "icdar2015",
    "kitti",
    "mot",
    "openlane-2d",
    "segmentation-png",
    "tusimple",
    "yolo-obb",
}
DROPS = set(FIRST_PARTY) - KEEPS_MODEL_REF - KEEPS_SOURCE_ONLY - NO_BOX_OUTPUT
REPORT = "visionset-export-report.json"


@pytest.fixture(scope="module")
def released(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Fixture, UUID]]:
    world = Fixture(
        tmp_path_factory.mktemp("released"),
        classes=[LabelClass(name="post", geometries=(GeometryType.BBOX,))],
    )
    job = world.working()
    propose(world, job.id)
    confirmed, edited, skipped = world.assets
    world.jobs.mark(job.id, confirmed, AssetProgress.ANNOTATED)
    world.jobs.mark(job.id, edited, AssetProgress.ANNOTATED)
    world.jobs.mark(job.id, skipped, AssetProgress.SKIPPED)
    world.close_out(job)
    yield world, world.releases.publish(world.dataset_id, "v1").id
    world.close()


def export_model_labels(released: tuple[Fixture, UUID], name: str, out: Path) -> list[Path]:
    world, release_id = released
    export_or_refused(world.releases, release_id, FIRST_PARTY[name], out)
    return [path for path in out.rglob("*") if path.is_file()]


def names_the_model(files: list[Path]) -> bool:
    needles = (b"acme/detector", b"rev-7")
    return any(needle in path.read_bytes() for path in files for needle in needles)


def test_every_first_party_exporter_has_a_stated_provenance_behaviour() -> None:
    declared = KEEPS_MODEL_REF | KEEPS_SOURCE_ONLY | NO_BOX_OUTPUT | DROPS
    assert declared == set(FIRST_PARTY)
    assert len(FIRST_PARTY) >= 20


def test_coco_names_the_model_and_cvat_keeps_only_the_source(
    released: tuple[Fixture, UUID], tmp_path: Path
) -> None:
    for name in KEEPS_MODEL_REF:
        files = export_model_labels(released, name, tmp_path / name)
        assert any(MODEL_REF.encode() in path.read_bytes() for path in files), name
    for name in KEEPS_SOURCE_ONLY:
        files = export_model_labels(released, name, tmp_path / name)
        document = next(path for path in files if path.name == "annotations.xml")
        assert document.read_text().count('source="auto"') == 2, name
        assert not names_the_model(files), name


def test_exporters_without_a_provenance_field_write_labels_that_do_not_name_the_model(
    released: tuple[Fixture, UUID], tmp_path: Path
) -> None:
    for name in sorted(DROPS):
        files = export_model_labels(released, name, tmp_path / name)
        assert {path.name for path in files} != {REPORT}, name
        assert not names_the_model(files), name


def test_exporters_with_no_box_output_are_refused_and_write_nothing(
    released: tuple[Fixture, UUID], tmp_path: Path
) -> None:
    for name in sorted(NO_BOX_OUTPUT):
        assert export_model_labels(released, name, tmp_path / name) == [], name
        assert not (tmp_path / name).exists(), name
