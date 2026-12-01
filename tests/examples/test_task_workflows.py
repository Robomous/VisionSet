"""The per-task workflow example, run as a smoke test without any third-party reader.

Each task must reach a verified release that went through review, a correction batch and
curation, and was cut by capture group; the readers that ship with the base install
(Pillow, ``json``, ``xml.etree`` and the example's own parsers) still run. The third-party
readers and the training steps are the on-demand half, documented in
``docs/content/examples.md``.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from visionset.kernel.domain import DatasetOperation
from visionset.kernel.services import (
    DatasetService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "task_workflows.py"


@pytest.fixture(scope="module")
def example() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("task_workflows", EXAMPLE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        del sys.modules[spec.name]


@pytest.fixture(scope="module")
def run(example: ModuleType, tmp_path_factory: pytest.TempPathFactory) -> Any:
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv(example.REQUIRE_ENV, raising=False)
        return example.main(tmp_path_factory.mktemp("task-workflows"))


def test_every_task_reaches_a_verified_release(example: ModuleType, run: Any) -> None:
    assert set(run.releases) == set(example.TASKS)
    with WorkspaceService.open(run.dest / "workspace") as workspace:
        releases = ReleaseService(workspace)
        for release in run.releases.values():
            assert releases.verify(release.id).ok
            assert release.annotation_count > 0


def test_a_curated_asset_is_out_of_every_release(run: Any) -> None:
    with WorkspaceService.open(run.dest / "workspace") as workspace:
        projects, datasets = ProjectService(workspace), DatasetService(workspace)
        for task, release in run.releases.items():
            dataset = projects.get_dataset(projects.resolve(task).id)
            removed = [
                change.subject_ids
                for change in datasets.changes(dataset.id)
                if change.operation == DatasetOperation.REMOVE_ASSET
            ]
            assert len(removed) == 1, task
            members = ReleaseService(workspace).member_asset_ids(dataset.id, release.id)
            assert not set(removed[0]) & members, task


def test_no_capture_group_straddles_two_folds(example: ModuleType, run: Any) -> None:
    with WorkspaceService.open(run.dest / "workspace") as workspace:
        releases = ReleaseService(workspace)
        for task, release in run.releases.items():
            groups = {a.asset_id: a.group_label for a in releases.manifest(release.id).assets}
            assignment = releases.assignment(release.id)
            folds_of_group: dict[str, set[str]] = {}
            for fold in ("train", "val", "test"):
                for asset_id in getattr(assignment, fold):
                    folds_of_group.setdefault(str(groups[asset_id]), set()).add(fold)
            assert all(len(folds) == 1 for folds in folds_of_group.values()), task
            assert set(folds_of_group) == set(example.GROUPS), task


def test_every_task_names_its_consumer(example: ModuleType, run: Any) -> None:
    """A task whose reader is missing says so; the base-install readers actually ran."""
    by_task: dict[str, set[str]] = {}
    for item in run.evidence:
        by_task.setdefault(item.task, set()).add(item.depth)
    assert set(by_task) == set(example.TASKS)
    for task in ("semantic-segmentation", "lanes", "tracking", "point-cloud", "augmentation"):
        assert "parsed (example reader)" in by_task[task], task
    assert "refused" in by_task["point-cloud"]
    assert "refused" in by_task["augmentation"]
