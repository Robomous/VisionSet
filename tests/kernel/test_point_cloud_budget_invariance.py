"""A 3D label belongs to the scan's frame, not to the sample a viewer is sent."""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from tests.fixtures.point_clouds import pcd_ascii
from tests.kernel.test_point_cloud_ingest import CAR, Scans, _car, _open_scan_job

from visionset.kernel.domain import (
    DEFAULT_POINT_BUDGET,
    MAX_POINT_BUDGET,
    MIN_POINT_BUDGET,
    decimation_stride,
)

TOTAL = 2_500
BUDGET = 1_250
POINTS = tuple((i * 0.01, -i * 0.005, (i % 40) * 0.1) for i in range(TOTAL))


@pytest.fixture
def scans(tmp_path: Path):  # type: ignore[no-untyped-def]
    fixture = Scans(tmp_path)
    directory = tmp_path / "long-scan"
    directory.mkdir()
    (directory / "long.pcd").write_bytes(pcd_ascii(POINTS))
    fixture.directory = directory
    yield fixture
    fixture.close()


@pytest.mark.parametrize(
    "budget", [MIN_POINT_BUDGET, BUDGET, DEFAULT_POINT_BUDGET, MAX_POINT_BUDGET]
)
def test_the_sampling_budget_changes_the_sample_and_never_the_stored_label_or_count(
    scans: Scans, budget: int
) -> None:
    scans.read()
    job, (asset,) = _open_scan_job(scans)
    scans.annotations.add(job.id, [_car(asset_id=asset.id)])
    stored_before = scans.annotations.for_asset(job.id, asset.id)
    count_before = scans.ingest.asset(scans.project.id, asset.id).point_cloud.point_count

    sample = scans.ingest.points(scans.project.id, asset.id, max_points=budget)

    stride = math.ceil(TOTAL / budget)
    assert decimation_stride(TOTAL, budget) == stride == sample.stride
    assert sample.total == TOTAL
    assert sample.count == len(range(0, TOTAL, stride))
    assert count_before == TOTAL
    assert scans.ingest.asset(scans.project.id, asset.id).point_cloud.point_count == TOTAL
    stored_after = scans.annotations.for_asset(job.id, asset.id)
    assert stored_after == stored_before
    assert [one.geometry for one in stored_after] == [CAR]


def test_every_budget_samples_the_same_scan_and_leaves_one_stored_label(scans: Scans) -> None:
    scans.read()
    job, (asset,) = _open_scan_job(scans)
    scans.annotations.add(job.id, [_car(asset_id=asset.id)])
    kept = {}

    for budget in (MIN_POINT_BUDGET, BUDGET, DEFAULT_POINT_BUDGET, MAX_POINT_BUDGET):
        sample = scans.ingest.points(scans.project.id, asset.id, max_points=budget)
        kept[budget] = (sample.total, sample.stride, sample.count)

    assert kept == {
        MIN_POINT_BUDGET: (TOTAL, 3, 834),
        BUDGET: (TOTAL, 2, 1_250),
        DEFAULT_POINT_BUDGET: (TOTAL, 1, TOTAL),
        MAX_POINT_BUDGET: (TOTAL, 1, TOTAL),
    }
    assert [one.geometry for one in scans.annotations.for_asset(job.id, asset.id)] == [CAR]
