"""The same workspace, built the same way, once per surface.

Every surface under test acts on a fresh workspace that this module has already
brought to the rung the scenario starts from. The rung is reached through the
kernel services, not through any one surface, so no surface's own flow is the
precondition of another's comparison: what differs between runs is only the door
the scenario's one operation goes through.
"""

from __future__ import annotations

import atexit
import copy
import json
import shutil
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final
from uuid import UUID, uuid4

from tests.fixtures.media import write_image, write_unsupported_file

from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    Annotation,
    AssetProgress,
    BackgroundJob,
    BackgroundJobSpec,
    BackgroundJobState,
    BboxGeometry,
    LabelClass,
    pre_label_job_payload,
)
from visionset.kernel.services import (
    DB_FILENAME,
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

PROJECT: Final = "road-signs"
TAG: Final = "v1"
IMAGES: Final = 3

SIGN: Final[dict[str, Any]] = {
    "name": "sign",
    "geometries": ["bbox"],
    "attributes": [{"name": "occluded", "kind": "boolean", "required": True}],
}
LANE: Final[dict[str, Any]] = {"name": "lane", "geometries": ["polygon"]}

FOLDERS: Final[dict[str, list[tuple[str, int | None]]]] = {
    "fresh": [("a.png", 10), ("b.png", 11), ("c.png", 12)],
    "mixed": [("a.png", 10), ("b.png", 11), ("copy-of-a.png", 10), ("notes.txt", None)],
    "known": [(f"still-{i}.png", i) for i in range(IMAGES)],
}
"""Folder layouts as (file name, image seed); no seed is a file that is not an image."""

STAGES: Final = ("empty", "project", "schema", "open", "promoted", "released", "messy")

PRE_LABELED: Final = "pre_labeled"
"""Off the chain: the ``open`` rung with a model's labels on the first two assets,
one scored 0.9 and one 0.3, and the third left bare."""

DRAFT: Final = "draft"
"""Off the chain: the ``open`` rung plus a draft batch over the first asset."""
ELSEWHERE: Final = "inline:elsewhere:4242:1:another-machine"
"""An owner on another machine: its liveness reads ``unknown`` here, never alive or gone."""


@dataclass
class World:
    root: Path
    project_id: UUID | None = None
    dataset_id: UUID | None = None
    batch_id: UUID | None = None
    draft_id: UUID | None = None
    job_id: UUID | None = None
    release_id: UUID | None = None
    queued_job: UUID | None = None
    assets: list[UUID] = field(default_factory=list)
    named: dict[str, UUID] = field(default_factory=dict)
    """Further entities a family's scenario creates, by the name its outcomes should show."""


def _reached(stage: str, at: str) -> bool:
    return STAGES.index("open" if stage in (PRE_LABELED, DRAFT) else stage) >= STAGES.index(at)


@dataclass(frozen=True)
class _Snapshot:
    """A built world on disk, and the columns of its database that hold its location."""

    world: World
    located: tuple[tuple[str, str], ...]


_snapshots: Final[dict[tuple[str, str], _Snapshot]] = {}


def build(root: Path, stage: str, classes: tuple[dict[str, Any], ...] = (SIGN,)) -> World:
    """A workspace at ``root`` walked up to ``stage``, its schema made of ``classes``.

    Walked once per process, then copied and moved to ``root``: the walk is most of what a
    scenario costs, and every surface gets a workspace of its own either way.
    """
    key = (stage, json.dumps(classes, sort_keys=True))
    if key not in _snapshots:
        base = Path(tempfile.mkdtemp(prefix="visionset-world-"))
        atexit.register(shutil.rmtree, base, ignore_errors=True)
        made = _walk(base / "ws", stage, classes)
        _snapshots[key] = _Snapshot(made, _located(made.root / DB_FILENAME, base))
    snapshot = _snapshots[key]
    source, target = snapshot.world.root.parent, root.parent
    shutil.copytree(snapshot.world.root, root)
    if (source / "incoming").is_dir():
        shutil.copytree(source / "incoming", target / "incoming", dirs_exist_ok=True)
    with closing(sqlite3.connect(root / DB_FILENAME)) as database, database:
        for table, column in snapshot.located:
            database.execute(
                f'UPDATE "{table}" SET "{column}" = replace("{column}", ?, ?)',
                (str(source), str(target)),
            )
    world = copy.deepcopy(snapshot.world)
    world.root = root
    return world


def _located(database: Path, base: Path) -> tuple[tuple[str, str], ...]:
    with closing(sqlite3.connect(database)) as connection:
        tables = [
            name
            for (name,) in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        ]
        return tuple(
            (table, row[1])
            for table in tables
            for row in connection.execute(f'PRAGMA table_info("{table}")').fetchall()
            if connection.execute(
                f'SELECT 1 FROM "{table}" WHERE instr("{row[1]}", ?) LIMIT 1', (str(base),)
            ).fetchone()
        )


def _walk(root: Path, stage: str, classes: tuple[dict[str, Any], ...]) -> World:
    world = World(root)
    workspace = WorkspaceService.init(root)
    try:
        if _reached(stage, "project"):
            project = ProjectService(workspace).create(PROJECT)
            world.project_id = project.id
            world.dataset_id = ProjectService(workspace).get_dataset(project.id).id
        if _reached(stage, "schema"):
            assert world.project_id is not None
            SchemaService(workspace).create_version(
                world.project_id, [_label(one) for one in classes]
            )
        if _reached(stage, "open"):
            _open(workspace, world)
        if _reached(stage, "promoted"):
            _promote(workspace, world)
        if _reached(stage, "released"):
            assert world.dataset_id is not None
            release = ReleaseService(workspace).publish(world.dataset_id, TAG)
            world.release_id = release.id
        if _reached(stage, "messy"):
            _messy(workspace, world)
        if stage == PRE_LABELED:
            _pre_label(workspace, world)
        if stage == DRAFT:
            assert world.project_id is not None
            world.draft_id = (
                BatchService(workspace).create(world.project_id, "curated", world.assets[:1]).id
            )
    finally:
        workspace.close()
    return world


def _label(document: dict[str, Any]) -> LabelClass:
    return LabelClass.model_validate(document)


def _open(workspace: WorkspaceService, world: World) -> None:
    assert world.project_id is not None
    incoming = world.root.parent / "incoming"
    incoming.mkdir(exist_ok=True)
    for index in range(IMAGES):
        write_image(incoming / f"still-{index}.png", seed=index)
    source = SourceService(workspace).register_images(world.project_id, incoming)
    run = IngestService(workspace).ingest(source.id, batch_name="first")
    assert run.batch_id is not None
    world.batch_id = run.batch_id
    batches = BatchService(workspace)
    world.assets = [asset.id for asset in batches.assets(run.batch_id)]
    batches.approve(run.batch_id)
    (job,) = batches.jobs(run.batch_id)
    batches.start(run.batch_id)
    JobService(workspace).start(job.id)
    world.job_id = job.id


def _promote(workspace: WorkspaceService, world: World) -> None:
    assert world.job_id is not None and world.batch_id is not None
    AnnotationService(workspace).add(
        world.job_id,
        [
            Annotation(
                asset_id=asset_id,
                label_class="sign",
                schema_version=1,
                geometry=BboxGeometry(x=1.0, y=2.0, width=10.0, height=8.0),
                attributes={"occluded": False},
                provenance="human",
            )
            for asset_id in world.assets
        ],
    )
    JobService(workspace).complete(world.job_id)
    BatchService(workspace).complete(world.batch_id)
    DatasetService(workspace).promote(world.batch_id)


def _pre_label(workspace: WorkspaceService, world: World) -> None:
    assert world.job_id is not None
    AnnotationService(workspace).enter_unreviewed(
        world.job_id,
        [
            Annotation(
                asset_id=asset_id,
                label_class="sign",
                schema_version=1,
                geometry=BboxGeometry(x=1.0, y=2.0, width=10.0, height=8.0),
                attributes={"occluded": False},
                provenance="model",
                model_ref="detector@1",
                confidence=score,
            )
            for asset_id, score in zip(world.assets[:2], (0.9, 0.3), strict=True)
        ],
    )


def _messy(workspace: WorkspaceService, world: World) -> None:
    """An open correction in which one asset has been skipped: unreviewed work on a member."""
    assert world.batch_id is not None
    batches = BatchService(workspace)
    correction = batches.create_correction(world.batch_id, "fix", [])
    batches.approve(correction.id)
    (job,) = batches.jobs(correction.id)
    batches.start(correction.id)
    JobService(workspace).start(job.id)
    JobService(workspace).mark(job.id, world.assets[0], AssetProgress.SKIPPED)


def queue_job(world: World) -> None:
    """A queued background job nothing will run, for the cancel scenarios."""
    workspace = WorkspaceService.open(world.root)
    try:
        spec = BackgroundJobSpec(type="export.release", payload={})
        world.queued_job = workspace.job_queue.enqueue(spec).id
    finally:
        workspace.close()


def queue_pre_label(world: World) -> None:
    """A pre-labeling run queued on the open job that nothing will claim."""
    assert world.job_id is not None and world.batch_id is not None
    workspace = WorkspaceService.open(world.root)
    try:
        spec = BackgroundJobSpec(
            type=PRE_LABEL_JOB_TYPE,
            payload=pre_label_job_payload(world.job_id, world.batch_id, uuid4(), 0.35),
            idempotent=True,
        )
        world.queued_job = workspace.job_queue.enqueue(spec).id
    finally:
        workspace.close()


def run_pre_label_elsewhere(world: World) -> None:
    """A pre-labeling run on the open job, ``running`` under an owner on another machine."""
    assert world.job_id is not None and world.batch_id is not None
    workspace = WorkspaceService.open(world.root)
    try:
        row = workspace.job_queue.add_live(
            BackgroundJob(
                type=PRE_LABEL_JOB_TYPE,
                payload=pre_label_job_payload(world.job_id, world.batch_id, uuid4(), 0.35),
                state=BackgroundJobState.RUNNING,
                attempt=1,
                worker=ELSEWHERE,
                started_at=datetime.now(UTC),
            )
        )
        assert row is not None
        world.queued_job = row.id
    finally:
        workspace.close()


def write_folder(directory: Path, layout: str) -> Path:
    """The named layout in ``directory``; equal seeds are equal bytes, so a repeat dedups."""
    directory.mkdir(parents=True, exist_ok=True)
    for name, seed in FOLDERS[layout]:
        if seed is None:
            write_unsupported_file(directory / name)
        else:
            write_image(directory / name, seed=seed)
    return directory
