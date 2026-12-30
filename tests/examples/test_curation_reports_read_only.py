"""Curation reports and analytics read the workspace and write nothing, on every surface.

The reports are the dataset quality report, the release quality report (also for an export
format), image signals, suspect annotations, a release's split report, and a split preview with
its members. The analytics are a
query per metric family (composition, curation quality, split leakage, label verification and
the review queue) over a dataset or a release, and the drill-down of a selection token. No
other report is claimed here. The SDK, REST, the CLI and MCP each call every one of them over a
workspace holding a published, split release, and the whole database and every stored file
under the workspace root must read the same afterwards: no annotation, asset, batch, job,
release, change-log entry or background-job row is created, changed or removed. Writes outside
the workspace root are not covered.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import payload as cli_payload
from tests.mcp._flow import call
from tests.mcp._flow import payload as mcp_payload
from tests.server._api import served_app
from tests.server._jobs import ManualDispatcher

from visionset.formats.registry import exporters
from visionset.kernel.domain import (
    AnalyticsMetric,
    AnalyticsMode,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    BboxGeometry,
    DomainEvent,
    ImageSignalThresholds,
    PreviewUnit,
    SplitRecipe,
    SuspectPrediction,
    SuspectPredictions,
    SuspicionThresholds,
)
from visionset.kernel.domain.layout import DB_FILENAME
from visionset.kernel.services import (
    AnalyticsService,
    QualityService,
    ReleaseService,
    TokenService,
    WorkspaceService,
)
from visionset.kernel.services.preview_scope_service import PreviewScopeService

PROJECT = "road-signs"
TAG = "v1.0"
SPLIT = SplitRecipe(train=0.5, val=0.25, test=0.25)

ANALYTICS: list[tuple[AnalyticsScopeKind, AnalyticsMetric, AnalyticsMode]] = [
    (AnalyticsScopeKind.DATASET, AnalyticsMetric.CLASS_COUNTS, AnalyticsMode.READ),
    (AnalyticsScopeKind.RELEASE, AnalyticsMetric.CLASS_DISTRIBUTION, AnalyticsMode.READ),
    (AnalyticsScopeKind.DATASET, AnalyticsMetric.QUALITY_ISSUE_COUNTS, AnalyticsMode.COMPUTE),
    (AnalyticsScopeKind.RELEASE, AnalyticsMetric.SPLIT_LEAKAGE, AnalyticsMode.READ),
    (AnalyticsScopeKind.DATASET, AnalyticsMetric.LABEL_VERIFICATION, AnalyticsMode.READ),
    (AnalyticsScopeKind.DATASET, AnalyticsMetric.REVIEW_QUEUE, AnalyticsMode.READ),
]
"""Scope, metric and mode of each analytics query every surface makes; each is available."""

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
    scopes = {
        AnalyticsScopeKind.DATASET: summary.dataset_id,
        AnalyticsScopeKind.RELEASE: summary.release.id,
    }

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
        preview = ReleaseService(workspace).preview_split(summary.dataset_id, SPLIT)
        assert preview.token is not None
        members = PreviewScopeService(workspace).split_members(
            summary.dataset_id, preview.token, PreviewUnit.ASSET
        )
        assert members.total == preview.asset_count
        analytics = AnalyticsService(workspace)
        answers = [
            analytics.query(
                AnalyticsQuery(
                    scope=AnalyticsScopeRef(kind=kind, id=scopes[kind]), metric=metric, mode=mode
                )
            )
            for kind, metric, mode in ANALYTICS
        ]
        drilled = analytics.resolve_selection(answers[0].selection.token)

    assert all(report is not None for report in reports)
    assert [answer.status.value for answer in answers] == ["available"] * len(ANALYTICS)
    assert drilled.items
    assert seen == []
    assert changed(before, snapshot(root)) == set()


def test_the_rest_reports_write_nothing_and_queue_nothing(released: tuple[Path, Any]) -> None:
    root, summary = released
    with WorkspaceService.open(root) as workspace:
        secret = TokenService(workspace).create("curation").secret
    runner = ManualDispatcher()
    dataset, release = summary.dataset_id, summary.release.id
    body = predictions(summary.promoted_asset_ids).model_dump(mode="json")
    scopes = {
        AnalyticsScopeKind.DATASET: f"/datasets/{dataset}",
        AnalyticsScopeKind.RELEASE: f"/releases/{release}",
    }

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
            client.get(f"/datasets/{dataset}/analytics/metrics"),
        ]
        queried = [
            client.post(f"{scopes[kind]}/analytics/query", json={"metric": metric, "mode": mode})
            for kind, metric, mode in ANALYTICS
        ]
        cut = client.post(
            f"/datasets/{dataset}/split-preview", json={"split": SPLIT.model_dump(mode="json")}
        )
        members = f"/datasets/{dataset}/split-preview/{cut.json()['token']}/members"
        answers += [cut, client.get(members)]
        token = queried[0].json()["selection"]["token"]
        answers += [*queried, client.get(f"/analytics/selections/{token}/occurrences")]
        after = snapshot(root)
        queued = client.get("/background-jobs").json()

    assert [answer.status_code for answer in answers] == [200] * len(answers), [
        answer.text for answer in answers if answer.status_code != 200
    ]
    assert [one.json()["status"] for one in queried] == ["available"] * len(ANALYTICS)
    assert changed(before, after) == set()
    assert queued["total"] == 0 and runner.run() == 0


def _scope_arguments(kind: AnalyticsScopeKind) -> list[str]:
    return ["--release", TAG] if kind is AnalyticsScopeKind.RELEASE else []


def test_the_cli_reports_write_nothing(
    released: tuple[Path, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, summary = released
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    given = tmp_path / "predictions.json"
    given.write_text(
        json.dumps(predictions(summary.promoted_asset_ids).model_dump(mode="json")),
        encoding="utf-8",
    )
    before = snapshot(root)

    reports = [
        cli_payload(root, "dataset", "quality", "--project", PROJECT),
        cli_payload(root, "release", "quality", TAG, "--project", PROJECT),
        cli_payload(root, "release", "quality", TAG, "--project", PROJECT, "--format", "coco"),
        cli_payload(root, "dataset", "image-signals", "--project", PROJECT),
        cli_payload(
            root,
            "dataset",
            "suspect-annotations",
            "--project",
            PROJECT,
            "--predictions",
            str(given),
        ),
        cli_payload(root, "release", "split-report", TAG, "--project", PROJECT),
        cli_payload(root, "analytics", "metrics", "--project", PROJECT),
    ]
    queried = [
        cli_payload(
            root,
            *("analytics", "query", "--project", PROJECT, *_scope_arguments(kind)),
            *("--metric", metric.value, "--mode", mode.value),
        )
        for kind, metric, mode in ANALYTICS
    ]
    drilled = cli_payload(root, "analytics", "occurrences", queried[0]["selection"]["token"])
    fractions = f"{SPLIT.train},{SPLIT.val},{SPLIT.test}"
    cut = cli_payload(root, "release", "split-preview", "-p", PROJECT, "--split", fractions)
    reports.append(
        cli_payload(root, "release", "split-preview-members", cut["token"], "-p", PROJECT)
    )

    assert all(reports) and drilled["items"]
    assert [one["status"] for one in queried] == ["available"] * len(ANALYTICS)
    assert changed(before, snapshot(root)) == set()


def test_the_mcp_reports_write_nothing(
    released: tuple[Path, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, summary = released
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(root))
    given = predictions(summary.promoted_asset_ids).model_dump(mode="json")["predictions"]
    before = snapshot(root)

    reports = [
        mcp_payload(call("get_quality_report", project=PROJECT)),
        mcp_payload(call("get_quality_report", project=PROJECT, tag=TAG)),
        mcp_payload(call("get_quality_report", project=PROJECT, tag=TAG, format="coco")),
        mcp_payload(call("get_image_signals", project=PROJECT)),
        mcp_payload(call("get_suspect_annotations", project=PROJECT, predictions=given)),
        mcp_payload(call("get_split_report", project=PROJECT, tag=TAG)),
        mcp_payload(call("list_analytics_metrics", project=PROJECT)),
    ]
    queried = [
        mcp_payload(
            call(
                "query_analytics",
                project=PROJECT,
                metric=metric.value,
                mode=mode.value,
                **({"tag": TAG} if kind is AnalyticsScopeKind.RELEASE else {}),
            )
        )
        for kind, metric, mode in ANALYTICS
    ]
    drilled = mcp_payload(
        call("list_selection_occurrences", token=queried[0]["selection"]["token"])
    )
    cut = mcp_payload(call("preview_split", project=PROJECT, split=SPLIT.model_dump(mode="json")))
    reports.append(
        mcp_payload(call("list_split_preview_members", project=PROJECT, token=cut["token"]))
    )

    assert all(reports) and drilled["items"]
    assert [one["status"] for one in queried] == ["available"] * len(ANALYTICS)
    assert changed(before, snapshot(root)) == set()
