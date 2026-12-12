"""Five curation reports read the workspace and write nothing, on the SDK and REST.

The five are the dataset quality report, the release quality report (also for an export
format), image signals, suspect annotations and a release's split report; no other report is
claimed here. Each surface calls every one of them over a workspace holding a published, split
release, and the whole database and every stored file under the workspace root must read the
same afterwards: no annotation, asset, batch, job, release, change-log entry or background-job
row is created, changed or removed. Writes outside the workspace root are not covered.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sqlite3
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.server._api import served_app
from tests.server._jobs import ManualDispatcher

from visionset.formats.registry import exporters
from visionset.kernel.domain import (
    BboxGeometry,
    DomainEvent,
    ImageSignalThresholds,
    SuspectPrediction,
    SuspectPredictions,
    SuspicionThresholds,
)
from visionset.kernel.domain.layout import DB_FILENAME
from visionset.kernel.services import (
    QualityService,
    ReleaseService,
    TokenService,
    WorkspaceService,
)

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "sdk_end_to_end.py"

Snapshot = dict[str, Any]


@pytest.fixture(scope="module")
def example() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("sdk_end_to_end_curation", EXAMPLE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        del sys.modules[spec.name]


def snapshot(root: Path) -> Snapshot:
    """Every table's rows and each stored file's size and sha256, read without the workspace."""
    with sqlite3.connect(f"file:{root / DB_FILENAME}?mode=ro", uri=True) as db:
        tables = [
            name
            for (name,) in db.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        rows = {
            table: sorted(repr(row) for row in db.execute(f'SELECT * FROM "{table}"'))
            for table in tables
        }
    files = {
        str(path.relative_to(root)): (
            path.stat().st_size,
            hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for path in root.rglob("*")
        if path.is_file() and not path.name.startswith(DB_FILENAME)
    }
    return {"rows": rows, "files": files}


def changed(before: Snapshot, after: Snapshot) -> set[str]:
    """The tables whose rows differ, and ``files`` when a stored file appeared, went or changed."""
    tables = set(before["rows"]) | set(after["rows"])
    moved = {t for t in tables if before["rows"].get(t) != after["rows"].get(t)}
    return moved | ({"files"} if before["files"] != after["files"] else set())


def predictions(asset_ids: tuple[UUID, ...]) -> SuspectPredictions:
    return SuspectPredictions(
        predictions=tuple(
            SuspectPrediction(
                model="stand-in",
                id=uuid4(),
                unit_id=asset_id,
                label_class="stop-sign",
                bbox=BboxGeometry(x=40.0, y=30.0, width=10.0, height=10.0),
                confidence=0.9,
            )
            for asset_id in asset_ids
        )
    )


@pytest.fixture
def released(example: ModuleType, tmp_path: Path) -> tuple[Path, Any]:
    root = tmp_path / "ws"
    return root, example.main(root)


def test_the_sdk_reports_write_nothing(released: tuple[Path, Any]) -> None:
    root, summary = released
    before = snapshot(root)
    seen: list[DomainEvent] = []

    with WorkspaceService.open(root) as workspace:
        workspace.event_bus.subscribe(DomainEvent, seen.append)
        quality = QualityService(workspace)
        coco = exporters()["coco"]
        reports = [
            quality.assess_dataset(summary.dataset_id),
            quality.assess_release(summary.release.id),
            quality.assess_release(summary.release.id, exporter=coco),
            quality.assess_image_signals(summary.dataset_id, ImageSignalThresholds()),
            quality.assess_suspect_annotations(
                summary.dataset_id,
                predictions(summary.promoted_asset_ids),
                SuspicionThresholds(),
            ),
            ReleaseService(workspace).split_report(summary.release.id),
        ]

    assert all(report is not None for report in reports)
    assert seen == []
    assert changed(before, snapshot(root)) == set()


def test_the_rest_reports_write_nothing_and_queue_nothing(released: tuple[Path, Any]) -> None:
    root, summary = released
    with WorkspaceService.open(root) as workspace:
        secret = TokenService(workspace).create("curation").secret
    runner = ManualDispatcher()
    dataset, release = summary.dataset_id, summary.release.id
    body = predictions(summary.promoted_asset_ids).model_dump(mode="json")

    with TestClient(
        served_app(root, dispatcher=runner), headers={"Authorization": f"Bearer {secret}"}
    ) as client:
        before = snapshot(root)
        answers = [
            client.get(f"/datasets/{dataset}/quality"),
            client.get(f"/releases/{release}/quality"),
            client.get(f"/releases/{release}/quality", params={"format": "coco"}),
            client.get(f"/datasets/{dataset}/image-signals"),
            client.post(f"/datasets/{dataset}/suspect-annotations", json=body),
            client.get(f"/releases/{release}/split-report"),
        ]
        after = snapshot(root)
        queued = client.get("/background-jobs").json()

    assert [answer.status_code for answer in answers] == [200] * len(answers), [
        answer.text for answer in answers if answer.status_code != 200
    ]
    assert changed(before, after) == set()
    assert queued["total"] == 0 and runner.run() == 0
