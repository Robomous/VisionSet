# usage: from tests.fixtures.lifecycle import Lifecycle, lifecycle_stages
"""One small dataset carried from files on disk to a corrected second release.

What is imported. ``street`` is a folder of nine files and ``clip`` a video of three frames;
``later`` is one more image that stays in a draft batch, so nobody ever judges it::

    file or frame    what it is                                      labels in v1    in v2
    car-1.jpg        an ordinary image                               car car         car
    car-2.jpg        an ordinary image                               car sign        sign sign
    car-2-copy.jpg   the bytes of car-2.jpg, so no asset of its own
    near.jpg         its vector is 8 degrees from car-1's            car             car
    empty.jpg        judged, and holding nothing                     -               -
    rare.jpg         the only tram                                   tram            tram
    nosize.jpg       its recorded size is erased after the import    sign            sign
    skipped.jpg      labeled car, then skipped: never promoted
    broken.jpg       not an image: the import cannot read it
    clip 0 and 2     one content at two positions, ``loop``          car             -
    clip 1           ``still``, judged and holding nothing           -               -

So v1 holds eight assets and eight labels: five cars on four assets, two signs on two, one tram.
The correction takes every asset carrying a car: it deletes one of car-1's, turns car-2's into
a sign and deletes the loop's. v2 holds the same eight assets and six labels: two cars on two
assets, three signs on two, one tram.

``SPLIT`` cuts eight assets into 4, 2 and 2, ordered by ``sha256("233:" + content hash)``. The
images are one flat colour each, whose JPEG bytes do not depend on the encoder's arithmetic, and
the seed was searched for, outside the code under test, to put near.jpg away from car-1.jpg and
the only tram in ``val``. ``FOLDS`` is that order.

:func:`lifecycle_stages` walks the whole way once and keeps a copy of the workspace after each
stage. The copies share every id, so what a token or a release said at one stage can be asked
again at a later one.
"""

from __future__ import annotations

import shutil
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Final
from uuid import UUID

from PIL import Image
from tests.fixtures.curation import MODEL, VECTORS, ById
from tests.fixtures.media import JPEG_ENCODER_ARGS, write_corrupt_image

from visionset.kernel.domain import (
    AnalyticsFilters,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Annotation,
    AssetProgress,
    BboxGeometry,
    ClassSelection,
    EmbeddingSubject,
    GeometryType,
    IncomingFrame,
    LabelClass,
    Release,
    SplitRecipe,
    VideoMetadata,
)
from visionset.kernel.services import (
    AnalyticsRefreshService,
    AnalyticsService,
    AnnotationService,
    BatchService,
    CorrectionService,
    DatasetService,
    EmbeddingService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    SourceService,
    VideoImportService,
    WorkspaceService,
)

SIZE: Final = (64, 48)
SHADES: Final = {
    "car-1": 10,
    "car-2": 40,
    "near": 12,
    "empty": 70,
    "rare": 100,
    "nosize": 130,
    "skipped": 160,
    "loop": 200,
    "still": 230,
    "later": 250,
}
CLIP: Final = ("loop", "still", "loop")
LABELS: Final[Mapping[str, tuple[str, ...]]] = {
    "car-1": ("car", "car"),
    "car-2": ("car", "sign"),
    "near": ("car",),
    "rare": ("tram",),
    "nosize": ("sign",),
    "skipped": ("car",),
    "loop": ("car",),
}
SPLIT: Final = SplitRecipe(train=0.5, val=0.25, test=0.25, seed=233)
FOLDS: Final[Mapping[str, frozenset[str]]] = {
    "train": frozenset({"loop", "empty", "car-1", "car-2"}),
    "val": frozenset({"rare", "still"}),
    "test": frozenset({"near", "nosize"}),
}
PROMOTED: Final = frozenset().union(*FOLDS.values())
SIGNS_ONLY: Final = ClassSelection(include=("sign",))
#: Writes boxes in pixels, so it is a format that can hold an asset with no recorded size.
EXPORT_FORMAT: Final = "createml"

STAGES: Final = ("imported", "reviewed", "promoted", "released", "corrected")


def _jpeg(name: str) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", SIZE, (SHADES[name],) * 3).save(buffer, format="JPEG", **JPEG_ENCODER_ARGS)
    return buffer.getvalue()


#: The name of each content, by the hash its file has on disk.
NAMES: Final = {sha256(_jpeg(name)).hexdigest(): name for name in SHADES}


def _label(asset_id: UUID, label_class: str) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=BboxGeometry(x=4.0, y=4.0, width=16.0, height=8.0),
        provenance="human",
    )


@dataclass
class Lifecycle:
    """The workspace at one stage, with every id by name. Batches and attempts share names."""

    workspace: WorkspaceService
    project_id: UUID
    dataset_id: UUID
    assets: dict[str, UUID] = field(default_factory=dict)
    batches: dict[str, UUID] = field(default_factory=dict)
    attempts: dict[str, UUID] = field(default_factory=dict)
    clip_source: UUID | None = None
    releases: dict[str, Release] = field(default_factory=dict)

    def copy(self, root: Path) -> Lifecycle:
        """The same workspace again at ``root``, free to change."""
        shutil.copytree(self.workspace.root, root)
        return self.at(root)

    def at(self, root: Path) -> Lifecycle:
        """The same ids over the workspace stored at ``root``."""
        return Lifecycle(
            WorkspaceService.open(root),
            self.project_id,
            self.dataset_id,
            dict(self.assets),
            dict(self.batches),
            dict(self.attempts),
            self.clip_source,
            dict(self.releases),
        )

    def names(self, asset_ids: Collection[UUID]) -> set[str]:
        """The assets' names, refusing an id given twice."""
        by_id = {asset_id: name for name, asset_id in self.assets.items()}
        found = [by_id[asset_id] for asset_id in asset_ids]
        assert len(found) == len(set(found)), f"an asset is listed twice: {sorted(found)}"
        return set(found)

    def scope(self, tag: str | None = None) -> AnalyticsScopeRef:
        """The live dataset, or the release published as ``tag``."""
        if tag is None:
            return AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=self.dataset_id)
        return AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=self.releases[tag].id)

    def query(
        self, metric: str, tag: str | None = None, *classes: str, **knobs: object
    ) -> AnalyticsResult:
        return AnalyticsService(self.workspace).query(
            AnalyticsQuery.model_validate(
                {
                    "scope": self.scope(tag),
                    "metric": AnalyticsMetric(metric),
                    "filters": AnalyticsFilters(classes=classes),
                    **knobs,
                }
            )
        )

    def selected(self, token: str) -> set[str]:
        """The names of the assets a selection token resolves to."""
        return self.names(AnalyticsService(self.workspace).selected_assets(token)[1])

    def selection(self, tag: str | None, *classes: str) -> str:
        """A token for every asset carrying one of ``classes``."""
        found = self.query("class_counts", tag, *classes).selection
        assert found is not None
        return found.token

    def publish(self, tag: str) -> Release:
        self.releases[tag] = ReleaseService(self.workspace).publish(
            self.dataset_id, tag, split=SPLIT
        )
        return self.releases[tag]

    # --- the walk ---------------------------------------------------------

    def import_all(self, scratch: Path) -> None:
        street, later = scratch / "street", scratch / "later"
        street.mkdir(parents=True)
        later.mkdir()
        for name in ("car-1", "car-2", "near", "empty", "rare", "nosize", "skipped"):
            (street / f"{name}.jpg").write_bytes(_jpeg(name))
        shutil.copyfile(street / "car-2.jpg", street / "car-2-copy.jpg")
        write_corrupt_image(street / "broken.jpg")
        (later / "later.jpg").write_bytes(_jpeg("later"))
        for folder in (street, later):
            source = SourceService(self.workspace).register_images(self.project_id, folder)
            run = IngestService(self.workspace).ingest(source.id, batch_name=folder.name)
            assert run.batch_id is not None
            self.batches[folder.name], self.attempts[folder.name] = run.batch_id, run.job_id
        self._import_clip()
        for batch_id in self.batches.values():
            for asset in BatchService(self.workspace).assets(batch_id):
                self.assets[NAMES[asset.content_hash]] = asset.id
        self._erase_size("nosize")
        near = {"car-1": VECTORS["A"], "near": VECTORS["B"], "rare": VECTORS["U"]}
        EmbeddingService(self.workspace).embed(
            self.project_id,
            [EmbeddingSubject.of_asset(self.assets[name]) for name in near],
            MODEL,
            ById({self.assets[name]: vector for name, vector in near.items()}),
        )

    def _import_clip(self) -> None:
        width, height = SIZE
        imports = VideoImportService(self.workspace)
        session = imports.start(
            self.project_id,
            display_name="clip.webm",
            metadata=VideoMetadata(
                width=width, height=height, fps=30.0, duration_seconds=len(CLIP), codec="vp9"
            ),
            extraction_fps=1.0,
            materializer="test",
            batch_name="clip",
        )
        imports.append_frames(
            session.id,
            [
                IncomingFrame(
                    ordinal=at,
                    requested_timestamp=float(at),
                    source_timestamp=None,
                    width=width,
                    height=height,
                    content=BytesIO(_jpeg(name)),
                )
                for at, name in enumerate(CLIP)
            ],
        )
        self.batches["clip"] = imports.commit(session.id).id
        self.attempts["clip"] = session.id
        self.clip_source = imports.get(session.id).source_id

    def _erase_size(self, name: str) -> None:
        """No import leaves an image without a size, so the stored row is edited."""
        with self.workspace.unit_of_work() as uow:
            asset = uow.assets.get(self.assets[name])
            assert asset is not None
            uow.assets.update(asset.model_copy(update={"width": None, "height": None}))

    def start(self, batch_id: UUID) -> UUID:
        """Approve and open a batch, and start its one job."""
        batches = BatchService(self.workspace)
        batches.approve(batch_id)
        batches.start(batch_id)
        (job,) = batches.jobs(batch_id)
        JobService(self.workspace).start(job.id)
        return job.id

    def finish(self, batch_id: UUID, job_id: UUID) -> None:
        JobService(self.workspace).complete(job_id)
        BatchService(self.workspace).complete(batch_id)

    def review(self) -> None:
        jobs = JobService(self.workspace)
        for batch in ("street", "clip"):
            job_id = self.start(self.batches[batch])
            held = self.names(jobs.get(job_id).progress)
            AnnotationService(self.workspace).add(
                job_id,
                [
                    _label(self.assets[name], label_class)
                    for name in sorted(held)
                    for label_class in LABELS.get(name, ())
                ],
            )
            for name in sorted(held - set(LABELS)):
                jobs.mark(job_id, self.assets[name], AssetProgress.ANNOTATED)
            if "skipped" in held:
                jobs.mark(job_id, self.assets["skipped"], AssetProgress.SKIPPED)
            self.finish(self.batches[batch], job_id)

    def promote(self, *batches: str) -> None:
        for batch in batches:
            DatasetService(self.workspace).promote(self.batches[batch])

    def correct(self) -> None:
        """Send every car to correction, edit three of them and promote the corrections.

        The dataset's answers are kept first, so an answer read later that missed the edits shows.
        """
        AnalyticsRefreshService(self.workspace).refresh(self.dataset_id)
        created = CorrectionService(self.workspace).create(self.selection(None, "car"), "fix")
        for batch in created.batches:
            self.batches[batch.name] = batch.id
            job_id = self.start(batch.id)
            for name in sorted(self.names(batch.asset_ids)):
                self._correct(job_id, name)
            self.finish(batch.id, job_id)
            DatasetService(self.workspace).promote(batch.id)

    def _correct(self, job_id: UUID, name: str) -> None:
        annotations, asset_id = AnnotationService(self.workspace), self.assets[name]
        cars = [one for one in annotations.for_asset(job_id, asset_id) if one.label_class == "car"]
        if name == "car-1":
            annotations.delete(job_id, [cars[0].id])
        elif name == "car-2":
            annotations.update(job_id, [cars[0].model_copy(update={"label_class": "sign"})])
        elif name == "loop":
            annotations.delete(job_id, [cars[0].id])
            JobService(self.workspace).mark(job_id, asset_id, AssetProgress.ANNOTATED)


def lifecycle_stages(base: Path) -> dict[str, Lifecycle]:
    """Walk every stage under ``base``, and open a copy of the workspace as each one left it."""
    root = base / "walk"
    workspace = WorkspaceService.init(root)
    project = ProjectService(workspace).create("streets")
    SchemaService(workspace).create_version(
        project.id,
        [
            LabelClass(name=name, geometries=(GeometryType.BBOX,))
            for name in ("car", "sign", "tram")
        ],
    )
    dataset_id = ProjectService(workspace).get_dataset(project.id).id
    world = Lifecycle(workspace, project.id, dataset_id)
    steps = {
        "imported": lambda: world.import_all(base / "incoming"),
        "reviewed": world.review,
        "promoted": lambda: world.promote("street", "clip"),
        "released": lambda: world.publish("v1"),
        "corrected": lambda: (world.correct(), world.publish("v2")),
    }
    found: dict[str, Lifecycle] = {}
    for stage in STAGES:
        steps[stage]()
        world.workspace.close()
        shutil.copytree(root, base / stage)
        found[stage] = world.at(base / stage)
        world = world.at(root)
    world.workspace.close()
    return found
