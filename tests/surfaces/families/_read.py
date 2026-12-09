"""What the dataset and release reads share: shaping a document, resolving a tag, a richer world."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from tests.surfaces._surfaces import plain, scrub
from tests.surfaces._world import World

from visionset.kernel.domain import (
    Annotation,
    GeometryType,
    LabelClass,
    PolygonGeometry,
    SplitRecipe,
)
from visionset.kernel.errors import ReleaseNotFound
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    JobService,
    ReleaseService,
    SchemaService,
    WorkspaceService,
)

SPLIT_TAG = "v2"
SPLIT = {"train": 0.5, "val": 0.25, "test": 0.25}
_CLOCKS = {"ingested_at", "promoted_at", "uri"}
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _unclocked(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _unclocked(v) for k, v in value.items() if k not in _CLOCKS}
    if isinstance(value, list):
        return [_unclocked(v) for v in value]
    return value


def _hashes(value: Any, seen: dict[str, str]) -> Any:
    if isinstance(value, dict):
        return {
            k: (
                seen.setdefault(v, f"<manifest-hash-{len(seen) + 1}>")
                if k == "manifest_hash" and isinstance(v, str) and _SHA256.fullmatch(v)
                else _hashes(v, seen)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_hashes(v, seen) for v in value]
    return value


def shape(value: Any, names: dict[str, str]) -> Any:
    """``value`` as a client reads it, with ids named or numbered and what differs per run dropped.

    The clocks and the file path an asset was ingested from are readings of this run, and a
    manifest hash follows from the ids its manifest holds, which every run draws afresh; each
    distinct hash is numbered by first sight, so two releases still read as two and one as one.
    """
    return _hashes(scrub(_unclocked(plain(value)), names), {})


def release_id(world: World, tag: str) -> UUID:
    """The id of the release ``tag`` names, or a stranger's id when the dataset has no such tag."""
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as workspace:
        try:
            return ReleaseService(workspace).get_by_tag(world.dataset_id, tag).id
        except ReleaseNotFound:
            return uuid4()


def blob_path(root: Path, content_hash: str) -> Path:
    return root / "blobs" / content_hash[:2] / content_hash[2:4] / content_hash


def manifest_matches_row(world: World, tag: str, body: bytes) -> bool:
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as workspace:
        row = ReleaseService(workspace).get_by_tag(world.dataset_id, tag)
    return hashlib.sha256(body).hexdigest() == row.manifest_hash


def _publish_v2(world: World, split: dict[str, float]) -> None:
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as workspace:
        release = ReleaseService(workspace).publish(
            world.dataset_id, SPLIT_TAG, split=SplitRecipe.model_validate(split)
        )
    world.named["release-v2"] = release.id


def publish_split(world: World) -> None:
    """A second release, ``v2``, published with a train/val/test recipe."""
    _publish_v2(world, SPLIT)


def publish_all_train(world: World) -> None:
    """A second release, ``v2``, whose recipe puts every asset in train."""
    _publish_v2(world, {"train": 1.0, "val": 0.0, "test": 0.0})


def remove_first(world: World) -> None:
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as workspace:
        DatasetService(workspace).remove_asset(world.dataset_id, world.assets[0])


def two_releases(world: World) -> None:
    """``v1`` froze the trunk without its first asset and ``v2`` froze it with that asset back."""
    assert world.dataset_id is not None and world.batch_id is not None
    with WorkspaceService.open(world.root) as workspace:
        DatasetService(workspace).remove_asset(world.dataset_id, world.assets[0])
        first = ReleaseService(workspace).publish(world.dataset_id, "v1")
        DatasetService(workspace).promote(world.batch_id)
        second = ReleaseService(workspace).publish(
            world.dataset_id, SPLIT_TAG, split=SplitRecipe.model_validate(SPLIT)
        )
    world.named.update({"release-v1": first.id, "release-v2": second.id})


def lose_blob(world: World) -> None:
    """The second asset's bytes deleted from the blob store, behind the release that names it."""
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        asset = uow.assets.get(world.assets[1])
    assert asset is not None
    blob_path(world.root, asset.content_hash).unlink()


def alter_blob(world: World) -> None:
    """The second asset's bytes overwritten in place, so they no longer hash to their name."""
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        asset = uow.assets.get(world.assets[1])
    assert asset is not None
    blob_path(world.root, asset.content_hash).write_bytes(b"not what the hash says")


def alter_manifest(world: World) -> None:
    """The release's manifest overwritten in place, so it fails its own hash."""
    assert world.release_id is not None
    with WorkspaceService.open(world.root) as workspace:
        row = ReleaseService(workspace).get(world.release_id)
    blob_path(world.root, row.manifest_hash).write_bytes(b"{}")


def add_lane_label(world: World) -> None:
    """The first asset also carries a polygon ``lane``, promoted from a correction batch."""
    assert world.project_id is not None and world.batch_id is not None
    sign = LabelClass(
        name="sign",
        geometries=(GeometryType.BBOX,),
        attributes=[{"name": "occluded", "kind": "boolean", "required": True}],
    )
    lane = LabelClass(name="lane", geometries=(GeometryType.POLYGON,))
    with WorkspaceService.open(world.root) as workspace:
        SchemaService(workspace).create_version(world.project_id, [sign, lane])
        batches = BatchService(workspace)
        correction = batches.create_correction(world.batch_id, "lanes", world.assets[:1])
        batches.approve(correction.id)
        (job,) = batches.jobs(correction.id)
        batches.start(correction.id)
        JobService(workspace).start(job.id)
        AnnotationService(workspace).add(
            job.id,
            [
                Annotation(
                    asset_id=world.assets[0],
                    label_class="lane",
                    schema_version=2,
                    geometry=PolygonGeometry(points=[(0, 0), (9, 0), (9, 9)]),
                    provenance="human",
                )
            ],
        )
        JobService(workspace).complete(job.id)
        batches.complete(correction.id)
        DatasetService(workspace).promote(correction.id)
    world.named["correction"] = correction.id
