# usage: uv run pytest tests/inference/test_prelabel_resource_and_concurrency.py
"""A pre-label run whose model fails before a frame is written, or that meets
another run on the same frames, leaves a valid workspace; the next run finishes."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.inference.test_prelabel import FakeProviderPool, _region
from tests.kernel.test_annotation_conformance import Fixture

from visionset.inference.prelabel import PreLabelOutcome, pre_label
from visionset.kernel.domain import (
    AssetProgress,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.errors import InferenceOutOfMemory
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

TIMEOUT_SECONDS = 30.0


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


def test_an_out_of_memory_before_a_frame_is_written_keeps_the_frames_done_and_the_next_run_resumes(
    world: Fixture,
) -> None:
    job = world.working()
    connection = a_connection(world)
    seen: list[UUID] = []

    def exhaust_on_the_second_frame(asset_id: UUID) -> None:
        seen.append(asset_id)
        if len(seen) == 2:
            raise InferenceOutOfMemory("the device ran out of memory")

    failing = FakeProviderPool(regions=(_region("post"),), on_asset=exhaust_on_the_second_frame)
    with pytest.raises(InferenceOutOfMemory) as refused:
        pre_label(world.workspace, job_id=job.id, connection_id=connection.id, pool=failing)

    assert error_code(refused.value) == "INFERENCE_OUT_OF_MEMORY"
    done, failed = seen
    (untouched,) = set(world.assets) - set(seen)
    progress = world.jobs.get(job.id).progress
    assert progress[done] is AssetProgress.PRE_LABELED
    assert [progress[failed], progress[untouched]] == [AssetProgress.UNANNOTATED] * 2
    assert [len(world.annotations.for_asset(job.id, a)) for a in (done, failed, untouched)] == [
        1,
        0,
        0,
    ]

    healthy = FakeProviderPool(regions=(_region("post"),))
    outcome = pre_label(world.workspace, job_id=job.id, connection_id=connection.id, pool=healthy)

    assert (outcome.assets_considered, outcome.assets_labeled, outcome.assets_skipped) == (2, 2, 0)
    assert healthy.calls == 2
    assert set(world.jobs.get(job.id).progress.values()) == {AssetProgress.PRE_LABELED}
    assert [len(world.annotations.for_asset(job.id, a)) for a in world.assets] == [1, 1, 1]


def test_two_runs_over_the_same_frames_label_each_frame_once(world: Fixture) -> None:
    job = world.working()
    connection = a_connection(world)
    meeting = threading.Barrier(2, timeout=TIMEOUT_SECONDS)
    outcomes: list[PreLabelOutcome | BaseException] = [BaseException(), BaseException()]

    def run(index: int) -> None:
        workspace = WorkspaceService.open(world.root)
        try:
            pool = FakeProviderPool(
                regions=(_region("post"),), on_asset=lambda _asset: meeting.wait()
            )
            outcomes[index] = pre_label(
                workspace, job_id=job.id, connection_id=connection.id, pool=pool
            )
        except BaseException as exc:  # noqa: BLE001 - reported on the main thread
            outcomes[index] = exc
            meeting.abort()
        finally:
            workspace.close()

    threads = [threading.Thread(target=run, args=(index,), daemon=True) for index in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(TIMEOUT_SECONDS)
    assert not any(thread.is_alive() for thread in threads)

    finished = [outcome for outcome in outcomes if isinstance(outcome, PreLabelOutcome)]
    assert len(finished) == 2, outcomes
    assert sum(outcome.assets_labeled for outcome in finished) == len(world.assets)
    assert sum(outcome.assets_skipped for outcome in finished) == len(world.assets)
    assert set(world.jobs.get(job.id).progress.values()) == {AssetProgress.PRE_LABELED}
    assert [len(world.annotations.for_asset(job.id, a)) for a in world.assets] == [1, 1, 1]
