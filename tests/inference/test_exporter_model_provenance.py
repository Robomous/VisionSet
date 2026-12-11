# usage: uv run pytest tests/inference/test_exporter_model_provenance.py
"""Which exports still name the model that proposed a label.

COCO keeps the model reference, CVAT keeps only the coarse ``source`` attribute,
and every other first-party exporter drops provenance because its format has
nowhere to put it. A new exporter fails the partition test until someone
decides which of the three it is."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.fixtures.exporting import export_or_refused
from tests.inference.test_model_label_release_path import MODEL_REF, propose, world
from tests.kernel.test_annotation_conformance import Fixture

from visionset.formats.registry import exporters
from visionset.kernel.domain import AssetProgress

__all__ = ["world"]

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


def export_model_labels(world: Fixture, name: str, out: Path) -> list[Path]:
    job = world.working()
    propose(world, job.id)
    confirmed, edited, skipped = world.assets
    world.jobs.mark(job.id, confirmed, AssetProgress.ANNOTATED)
    world.jobs.mark(job.id, edited, AssetProgress.ANNOTATED)
    world.jobs.mark(job.id, skipped, AssetProgress.SKIPPED)
    world.close_out(job)
    release = world.releases.publish(world.dataset_id, "v1")
    export_or_refused(world.releases, release.id, FIRST_PARTY[name], out)
    return [path for path in out.rglob("*") if path.is_file()]


def names_the_model(files: list[Path]) -> bool:
    needles = (b"acme/detector", b"rev-7")
    return any(needle in path.read_bytes() for path in files for needle in needles)


def test_every_first_party_exporter_has_a_stated_provenance_behaviour() -> None:
    declared = KEEPS_MODEL_REF | KEEPS_SOURCE_ONLY | NO_BOX_OUTPUT | DROPS
    assert declared == set(FIRST_PARTY)
    assert len(FIRST_PARTY) >= 20


@pytest.mark.parametrize("name", sorted(KEEPS_MODEL_REF))
def test_exporters_that_keep_the_model_reference_name_it(
    world: Fixture, tmp_path: Path, name: str
) -> None:
    files = export_model_labels(world, name, tmp_path / "out")
    assert any(MODEL_REF.encode() in path.read_bytes() for path in files)


@pytest.mark.parametrize("name", sorted(KEEPS_SOURCE_ONLY))
def test_cvat_keeps_the_source_but_not_the_model(world: Fixture, tmp_path: Path, name: str) -> None:
    files = export_model_labels(world, name, tmp_path / "out")
    document = next(path for path in files if path.name == "annotations.xml")
    assert document.read_text().count('source="auto"') == 2
    assert not names_the_model(files)


@pytest.mark.parametrize("name", sorted(DROPS))
def test_exporters_without_a_provenance_field_write_labels_that_do_not_name_the_model(
    world: Fixture, tmp_path: Path, name: str
) -> None:
    files = export_model_labels(world, name, tmp_path / "out")
    assert {path.name for path in files} != {REPORT}
    assert not names_the_model(files)


@pytest.mark.parametrize("name", sorted(NO_BOX_OUTPUT))
def test_exporters_with_no_box_output_are_refused_and_write_nothing(
    world: Fixture, tmp_path: Path, name: str
) -> None:
    assert export_model_labels(world, name, tmp_path / "out") == []
    assert not (tmp_path / "out").exists()
