"""A small dataset whose analytics are known before anything is measured.

The two analytics examples measure the workspace this module builds and check every answer
against the numbers below: ``analytics_workflows.ipynb`` through the SDK and
``analytics_workflows.sh`` through the CLI. Run it alone to get the workspace only::

    uv run python examples/analytics_fixture.py [DESTINATION]

The images are drawn at run time, so there is no media to download and none to commit.
"""

from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from PIL import Image

from visionset.kernel.domain import (
    Annotation,
    AssetProgress,
    BboxGeometry,
    BySize,
    ClassificationGeometry,
    GeometryType,
    LabelClass,
    SplitRecipe,
)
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

DEFAULT_DEST = Path(__file__).resolve().parent / "workspace-data" / "analytics-workflows"

PROJECT = "street-scenes"
TAG = "v1.0"
SPLIT = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=7)

# What the dataset holds, written out rather than computed, so that the examples compare an
# answer with a number and not with the code that produced it.
IMAGES = 20
FOLD_IMAGES = {"train": 12, "val": 4, "test": 4}
LABELS = {"car": 36, "pedestrian": 9, "night": 4, "cyclist": 2}
IMAGES_WITH = {"car": 18, "pedestrian": 9, "night": 4, "cyclist": 1}
BOXES = 47
TAGS = 4
TINY_BOXES = 3
BOXES_UNDER_ONE_PERCENT = 9
REVIEWED_NEGATIVES = 2

#: Both labels of the rare class are on one image, so exactly one fold can hold it.
RARE_CLASS = "cyclist"

CLASSES = (
    LabelClass(name="car", geometries=(GeometryType.BBOX,), color="#1d4ed8"),
    LabelClass(name="pedestrian", geometries=(GeometryType.BBOX,), color="#b45309"),
    LabelClass(name="cyclist", geometries=(GeometryType.BBOX,), color="#15803d"),
    LabelClass(name="night", geometries=(GeometryType.CLASSIFICATION_TAG,), color="#334155"),
)


@dataclass(frozen=True)
class Built:
    workspace: Path
    dataset_id: UUID
    release_id: UUID
    #: In the order the images were drawn.
    asset_ids: tuple[UUID, ...]

    @property
    def tiny_box_assets(self) -> set[UUID]:
        return set(self.asset_ids[:3])


def _size(index: int) -> tuple[int, int]:
    return (320, 240) if index < 12 else (640, 480)


def _labels(asset_id: UUID, index: int) -> list[Annotation]:
    """The labels of image ``index``. Boxes are given as fractions of the image."""
    width, height = _size(index)

    def box(name: str, x: float, y: float, w: float, h: float) -> Annotation:
        geometry = BboxGeometry(x=x * width, y=y * height, width=w * width, height=h * height)
        return Annotation(
            asset_id=asset_id,
            label_class=name,
            schema_version=1,
            geometry=geometry,
            provenance="human",
        )

    if index >= 18:
        return []
    found = [
        box("car", 0.05, 0.5, 0.25, 0.25),
        box("car", 0.5, 0.5, 0.1 + 0.02 * (index % 5), 0.2),
    ]
    if index < 3:
        found.append(box("pedestrian", 0.4, 0.1, 1 / 40, 1 / 30))
    elif index < 9:
        found.append(box("pedestrian", 0.4, 0.1, 0.05, 0.1))
    if index == 5:
        found.append(box("cyclist", 0.6, 0.1, 0.1, 0.2))
        found.append(box("cyclist", 0.8, 0.1, 0.1, 0.2))
    if index < 4:
        found.append(
            Annotation(
                asset_id=asset_id,
                label_class="night",
                schema_version=1,
                geometry=ClassificationGeometry(),
                provenance="human",
            )
        )
    return found


def _draw(directory: Path) -> Path:
    directory.mkdir(parents=True)
    for index in range(IMAGES):
        image = Image.new("RGB", _size(index), (index * 12, 90, 160))
        image.save(directory / f"image-{index:02d}.png")
    return directory


def build(dest: Path) -> Built:
    """Write ``dest/incoming`` and ``dest/ws``, ending with a published release."""
    root = dest / "ws"
    with WorkspaceService.init(root, name="analytics-workflows") as workspace:
        projects = ProjectService(workspace)
        batches = BatchService(workspace)
        jobs = JobService(workspace)
        annotations = AnnotationService(workspace)

        project = projects.create(PROJECT)
        dataset = projects.get_dataset(project.id)
        SchemaService(workspace).create_version(project.id, CLASSES)
        source = SourceService(workspace).register_images(project.id, _draw(dest / "incoming"))
        ingested = IngestService(workspace).ingest(source.id, batch_name="first")
        assets = tuple(asset.id for asset in ingested.assets)

        batches.approve(ingested.batch_id, BySize(size=IMAGES))
        batches.start(ingested.batch_id)
        for job in batches.jobs(ingested.batch_id):
            jobs.start(job.id)
            for index, asset_id in enumerate(assets):
                labels = _labels(asset_id, index)
                if labels:
                    annotations.add(job.id, labels)
                else:
                    # Somebody looked and found nothing: a reviewed negative.
                    jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
            jobs.complete(job.id)
        batches.complete(ingested.batch_id)
        DatasetService(workspace).promote(ingested.batch_id)

        release = ReleaseService(workspace).publish(dataset.id, TAG, split=SPLIT)
        return Built(workspace=root, dataset_id=dataset.id, release_id=release.id, asset_ids=assets)


def fresh_default() -> Path:
    """:data:`DEFAULT_DEST`, without what an earlier run of these examples left there."""
    if DEFAULT_DEST.exists():
        stray = {entry.name for entry in DEFAULT_DEST.iterdir()} - {"ws", "incoming", "export"}
        if stray:
            raise SystemExit(
                f"refusing to remove {DEFAULT_DEST}: it holds {', '.join(sorted(stray))}, "
                "which these examples did not write"
            )
        shutil.rmtree(DEFAULT_DEST)
    return DEFAULT_DEST


def _run() -> None:
    if len(sys.argv) > 2:
        raise SystemExit(f"usage: {Path(sys.argv[0]).name} [DESTINATION]")
    dest = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else fresh_default()
    print(build(dest).workspace)


if __name__ == "__main__":
    _run()
