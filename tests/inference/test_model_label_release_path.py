# usage: uv run pytest tests/inference/test_model_label_release_path.py
"""Labels a model proposed reach a release only after a person judged them, and
arrive there still naming the model and revision that proposed them."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from tests.inference.test_prelabel import FakeProviderPool, _region
from tests.kernel.test_annotation_conformance import Fixture

from visionset.formats.coco import CocoExporter
from visionset.inference.prelabel import pre_label
from visionset.kernel.domain import (
    Annotation,
    AssetProgress,
    BboxGeometry,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
)
from visionset.kernel.errors import BatchNotComplete, EmptyRelease, JobNotComplete
from visionset.kernel.services import InferenceConnectionService

MODEL_REF = "acme/detector@rev-7"


@pytest.fixture()
def world(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, classes=[LabelClass(name="post", geometries=(GeometryType.BBOX,))])
    yield fixture
    fixture.close()


def a_connection(world: Fixture) -> InferenceConnection:
    return InferenceConnectionService(world.workspace).create(
        "detector",
        connection_type=ConnectionType.HTTP,
        model_id="acme/detector",
        model_revision="rev-7",
        endpoint_url="http://localhost:9",
    )


def propose(world: Fixture, job_id: UUID) -> None:
    pool = FakeProviderPool(model_ref=MODEL_REF, regions=(_region("post", 0.8),))
    pre_label(world.workspace, job_id=job_id, connection_id=a_connection(world).id, pool=pool)


def test_unreviewed_proposals_cannot_complete_a_job_promote_or_publish(world: Fixture) -> None:
    job = world.working()
    propose(world, job.id)
    assert set(world.jobs.get(job.id).progress.values()) == {AssetProgress.PRE_LABELED}

    with pytest.raises(JobNotComplete):
        world.jobs.complete(job.id)
    with pytest.raises(BatchNotComplete):
        world.datasets.promote(world.batch_id)

    assert world.datasets.member_asset_ids(world.dataset_id) == set()
    with pytest.raises(EmptyRelease):
        world.releases.publish(world.dataset_id, "v1")


def test_a_release_holds_only_the_frames_a_person_judged_and_their_model_provenance(
    world: Fixture, tmp_path: Path
) -> None:
    job = world.working()
    propose(world, job.id)
    confirmed, edited, skipped = world.assets
    world.jobs.mark(job.id, confirmed, AssetProgress.ANNOTATED)
    (proposal,) = world.annotations.for_asset(job.id, edited)
    world.annotations.update(
        job.id,
        [
            proposal.model_copy(
                update={"geometry": BboxGeometry(x=5.0, y=5.0, width=3.0, height=3.0)}
            )
        ],
    )
    world.jobs.mark(job.id, skipped, AssetProgress.SKIPPED)
    world.close_out(job)

    release = world.releases.publish(world.dataset_id, "v1")

    frozen = {
        asset.asset_id: asset.annotations for asset in world.releases.manifest(release.id).assets
    }
    assert set(frozen) == {confirmed, edited}
    for labels in frozen.values():
        (only,) = labels
        assert (only.provenance, only.model_ref, only.confidence) == ("model", MODEL_REF, 0.8)
    assert world.releases.verify(release.id).ok

    out = tmp_path / "coco"
    world.releases.export(release.id, CocoExporter(), out, allow_lossy=True)
    exported = _coco_annotations(out)
    assert len(exported) == 2
    assert {item["visionset"]["model_ref"] for item in exported} == {MODEL_REF}
    assert {item["visionset"]["provenance"] for item in exported} == {"model"}


def test_a_proposal_in_an_open_batch_over_an_unpromoted_asset_stays_out_of_a_release(
    world: Fixture,
) -> None:
    judged, skipped, waiting = world.assets
    job = world.working()
    other = world.batches.create(world.project.id, "waiting", [waiting])
    world.batches.approve(other.id)
    (other_job,) = world.batches.jobs(other.id)
    world.batches.start(other.id)
    world.jobs.start(other_job.id)
    propose(world, other_job.id)
    assert world.jobs.get(other_job.id).progress[waiting] is AssetProgress.PRE_LABELED

    world.annotations.add(
        job.id,
        [
            Annotation(
                asset_id=judged,
                label_class="post",
                schema_version=1,
                geometry=BboxGeometry(x=1.0, y=1.0, width=4.0, height=4.0),
                provenance="human",
            )
        ],
    )
    world.jobs.mark(job.id, skipped, AssetProgress.SKIPPED)
    world.jobs.mark(job.id, waiting, AssetProgress.SKIPPED)
    world.close_out(job)
    release = world.releases.publish(world.dataset_id, "v1")

    frozen = world.releases.manifest(release.id).assets
    assert [asset.asset_id for asset in frozen] == [judged]
    assert [one.provenance for one in frozen[0].annotations] == ["human"]
    assert len(world.annotations.for_asset(other_job.id, waiting)) == 1


def _coco_annotations(out: Path) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for path in out.rglob("*.json"):
        document = json.loads(path.read_text())
        if isinstance(document, dict) and "annotations" in document:
            found.extend(document["annotations"])
    return found
