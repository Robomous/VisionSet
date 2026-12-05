"""A model's lane, corrected by a person, released and exported to TuSimple, CULane and OpenLane 2D.

Every step goes through the services a surface calls: the pre-label write, the
geometry-only correction, finish, promote, publish, check and export. The
written files are decoded with the standard library alone.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.media import write_image
from tests.formats.test_lane_correction_export import _assert_tusimple_row

from visionset.formats.lanes import CuLaneExporter, OpenLane2dExporter, TuSimpleExporter
from visionset.kernel.domain import (
    Annotation,
    AnnotationReplacement,
    AssetProgress,
    ExportFacet,
    GeometryType,
    LabelClass,
    PolylineGeometry,
    VertexVisibility,
)
from visionset.kernel.errors import LossyExportNotConsented
from visionset.kernel.ports import Exporter
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    SourceService,
    WorkspaceService,
)

SIZE = (320, 240)
VISIBLE, OCCLUDED, UNLABELED = (
    VertexVisibility.VISIBLE,
    VertexVisibility.OCCLUDED,
    VertexVisibility.UNLABELED,
)
MODEL_REF = "lanenet@3"
CONFIDENCE = 0.83

PROPOSED = [(150.0, 60.0), (160.0, 120.0), (175.0, 180.0), (190.0, 230.0)]
CORRECTED = [
    (148.25, 55.5),
    (152.75, 90.25),
    (161.5, 130.75),
    (170.25, 160.5),
    (182.75, 200.25),
    (196.5, 235.75),
]
CORRECTED_VISIBILITY = (VISIBLE, VISIBLE, OCCLUDED, OCCLUDED, UNLABELED, VISIBLE)
RECORRECTED = [(140.0, 50.0), (200.0, 230.0)]

NO_VERTEX_SLOT_LOSS = (
    ExportFacet.CONFIDENCE,
    ExportFacet.PROVENANCE,
    ExportFacet.VERTEX_VISIBILITY,
)
EXPECTED: dict[str, tuple[Exporter, tuple[ExportFacet, ...]]] = {
    "tusimple": (TuSimpleExporter(), NO_VERTEX_SLOT_LOSS),
    "culane": (CuLaneExporter(), NO_VERTEX_SLOT_LOSS),
    "openlane-2d": (
        OpenLane2dExporter(),
        (ExportFacet.CONFIDENCE, ExportFacet.PROVENANCE, ExportFacet.UNJUDGED_VERTICES),
    ),
}


class Corrected:
    """A released lane a model proposed and a person reshaped."""

    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.projects = ProjectService(self.workspace)
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)
        self.annotations = AnnotationService(self.workspace)
        self.datasets = DatasetService(self.workspace)
        self.releases = ReleaseService(self.workspace)

        self.project = self.projects.create("lanes")
        SchemaService(self.workspace).create_version(
            self.project.id,
            [LabelClass(name="centerline", geometries=(GeometryType.POLYLINE,))],
        )
        incoming = tmp_path / "incoming"
        incoming.mkdir()
        write_image(incoming / "frame.png", size=SIZE, seed=1)
        source = SourceService(self.workspace).register_images(self.project.id, incoming)
        run = IngestService(self.workspace).ingest(source.id, batch_name="drive")
        assert run.batch_id is not None
        self.batch_id: UUID = run.batch_id

        job_id = self._open(self.batch_id)
        (self.asset,) = self.batches.assets(self.batch_id)
        (self.proposal,) = self.annotations.enter_unreviewed(
            job_id,
            [
                Annotation(
                    asset_id=self.asset.id,
                    label_class="centerline",
                    schema_version=1,
                    geometry=PolylineGeometry(points=PROPOSED),
                    provenance="model",
                    model_ref=MODEL_REF,
                    confidence=CONFIDENCE,
                )
            ],
        )
        self.corrected = self._reshape(
            job_id, PolylineGeometry(points=CORRECTED, visibility=CORRECTED_VISIBILITY)
        )
        self._settle(job_id, self.batch_id)
        self.release_id = self.releases.publish(self._dataset_id(), "v1").id

    def _dataset_id(self) -> UUID:
        return self.projects.get_dataset(self.project.id).id

    def _open(self, batch_id: UUID) -> UUID:
        self.batches.approve(batch_id)
        self.batches.start(batch_id)
        (job,) = self.batches.jobs(batch_id)
        self.jobs.start(job.id)
        return job.id

    def _reshape(self, job_id: UUID, geometry: PolylineGeometry) -> Annotation:
        (stored,) = self.annotations.update(
            job_id,
            [
                AnnotationReplacement(
                    id=self.proposal.id,
                    label_class=self.proposal.label_class,
                    geometry=geometry,
                    attributes=self.proposal.attributes,
                    provenance="model",
                )
            ],
        )
        return stored

    def _settle(self, job_id: UUID, batch_id: UUID) -> None:
        if self.jobs.get(job_id).progress[self.asset.id] is not AssetProgress.ANNOTATED:
            self.jobs.mark(job_id, self.asset.id, AssetProgress.ANNOTATED)
        self.batches.finish(batch_id)
        self.datasets.promote(batch_id)

    def recorrect_and_republish(self) -> UUID:
        correction = self.batches.create_correction(self.batch_id, "fix", [self.asset.id])
        job_id = self._open(correction.id)
        self._reshape(job_id, PolylineGeometry(points=RECORRECTED))
        self._settle(job_id, correction.id)
        return self.releases.publish(self._dataset_id(), "v2").id


@pytest.fixture
def corrected(tmp_path: Path) -> Iterator[Corrected]:
    made = Corrected(tmp_path)
    yield made
    made.workspace.close()


def test_the_correction_replaces_the_geometry_and_keeps_who_made_the_lane(
    corrected: Corrected,
) -> None:
    stored = corrected.annotations.get(corrected.proposal.id)
    assert stored == corrected.corrected
    assert (stored.provenance, stored.model_ref, stored.confidence) == (
        "model",
        MODEL_REF,
        CONFIDENCE,
    )
    assert stored.geometry == PolylineGeometry(points=CORRECTED, visibility=CORRECTED_VISIBILITY)

    (asset,) = corrected.releases.manifest(corrected.release_id).assets
    (released,) = asset.annotations
    assert released.geometry == stored.geometry
    assert (released.provenance, released.model_ref, released.confidence) == (
        "model",
        MODEL_REF,
        CONFIDENCE,
    )


@pytest.mark.parametrize("format_name", sorted(EXPECTED))
def test_the_report_names_exactly_what_each_format_loses_and_export_asks_for_it(
    tmp_path: Path, corrected: Corrected, format_name: str
) -> None:
    exporter, lost = EXPECTED[format_name]
    report = corrected.releases.check_export(corrected.release_id, exporter)

    assert report.uncarried == lost
    assert report.consent_required
    assert report.excluded_annotations == 0
    assert report.degraded_annotations == (1 if format_name == "tusimple" else 0)
    assert report.format_notes == ()
    refused = tmp_path / "refused"
    with pytest.raises(LossyExportNotConsented):
        corrected.releases.export(corrected.release_id, exporter, refused)
    assert not refused.exists()

    corrected.releases.export(corrected.release_id, exporter, tmp_path / "out", allow_lossy=True)
    assert (tmp_path / "out").is_dir()


def _export(corrected: Corrected, format_name: str, dest: Path) -> Path:
    exporter, _ = EXPECTED[format_name]
    corrected.releases.export(corrected.release_id, exporter, dest, allow_lossy=True)
    return dest


def test_tusimple_samples_the_corrected_lane(tmp_path: Path, corrected: Corrected) -> None:
    dest = _export(corrected, "tusimple", tmp_path / "out")
    (path,) = dest.glob("label_data_*.json")
    (line,) = path.read_text(encoding="utf-8").splitlines()
    record = json.loads(line)

    assert record["h_samples"] == list(range(50, 240, 10))
    (row,) = record["lanes"]
    _assert_tusimple_row(row, record["h_samples"], CORRECTED)


def test_culane_writes_every_corrected_vertex(tmp_path: Path, corrected: Corrected) -> None:
    dest = _export(corrected, "culane", tmp_path / "out")
    (path,) = dest.rglob("*.lines.txt")
    (text,) = path.read_text(encoding="utf-8").splitlines()
    numbers = [int(token) for token in text.split()]
    written = list(zip(numbers[0::2], numbers[1::2], strict=True))

    assert len(written) == len(CORRECTED)
    for (x, y), (source_x, source_y) in zip(written, CORRECTED, strict=True):
        assert abs(x - source_x) <= 0.5
        assert abs(y - source_y) <= 0.5


def test_openlane_writes_the_corrected_lane_with_its_occluded_vertices_as_zero(
    tmp_path: Path, corrected: Corrected
) -> None:
    dest = _export(corrected, "openlane-2d", tmp_path / "out")
    (path,) = (dest / "labels").rglob("*.json")
    (line,) = json.loads(path.read_text(encoding="utf-8"))["lane_lines"]

    assert list(zip(*line["uv"], strict=True)) == CORRECTED
    assert line["visibility"] == [1.0, 1.0, 0.0, 0.0, 1.0, 1.0]
    assert line["track_id"] is None


def test_a_later_correction_leaves_the_published_release_as_it_was(
    tmp_path: Path, corrected: Corrected
) -> None:
    release = corrected.releases.get(corrected.release_id)
    manifest = corrected.releases.manifest(corrected.release_id)
    before = _export(corrected, "openlane-2d", tmp_path / "before")

    later = corrected.recorrect_and_republish()

    assert corrected.releases.get(corrected.release_id).manifest_hash == release.manifest_hash
    assert corrected.releases.manifest(corrected.release_id) == manifest
    assert corrected.releases.verify(corrected.release_id).ok
    after = _export(corrected, "openlane-2d", tmp_path / "after")
    assert _labels(after) == _labels(before)

    (asset,) = corrected.releases.manifest(later).assets
    (relabelled,) = asset.annotations
    assert relabelled.geometry == PolylineGeometry(points=RECORRECTED)
    assert corrected.releases.get(later).manifest_hash != release.manifest_hash


def _labels(dest: Path) -> list[object]:
    return [
        json.loads(path.read_text(encoding="utf-8"))["lane_lines"]
        for path in sorted((dest / "labels").rglob("*.json"))
    ]
