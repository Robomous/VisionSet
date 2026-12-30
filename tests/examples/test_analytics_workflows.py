"""The analytics notebook and its CLI twin, run offline and held to the SDK's answers.

Both examples assert their own numbers. What is added here is that they run at all without a
network, that the CLI answered what the SDK answers over the workspace it left, and that the
committed notebook carries no output and no path of the machine it was edited on.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from visionset import wire
from visionset.formats import registry
from visionset.kernel.domain import (
    AnalyticsFilters,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    GeometryThresholds,
)
from visionset.kernel.services import (
    AnalyticsService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)
from visionset.wire import analytics as wire_analytics

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
NOTEBOOK = "analytics_workflows.ipynb"
SCRIPT = "analytics_workflows.sh"
FIXTURE = "analytics_fixture.py"

NO_NETWORK = """
import socket


def refuse(*args, **kwargs):
    raise OSError("this example must run offline")


socket.socket.connect = refuse
socket.socket.connect_ex = refuse
socket.create_connection = refuse
socket.getaddrinfo = refuse
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """The examples in a folder of their own, so their default destination is in it too."""
    copied = tmp_path / "examples"
    copied.mkdir()
    for name in (NOTEBOOK, SCRIPT, FIXTURE):
        shutil.copy(EXAMPLES / name, copied / name)
    return copied


def _cells() -> list[dict[str, Any]]:
    document = json.loads((EXAMPLES / NOTEBOOK).read_text(encoding="utf-8"))
    assert document["nbformat"] == 4
    cells: list[dict[str, Any]] = document["cells"]
    return cells


def test_the_notebook_is_committed_without_outputs_or_local_paths() -> None:
    for cell in _cells():
        if cell["cell_type"] == "code":
            assert cell["outputs"] == []
            assert cell["execution_count"] is None
    for name in (NOTEBOOK, SCRIPT, FIXTURE):
        text = (EXAMPLES / name).read_text(encoding="utf-8")
        assert not [one for one in ("/home/", "/Users/", "\\Users") if one in text], name


def test_the_notebook_runs_offline(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise OSError("this example must run offline")

    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, refuse)
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, refuse)
    monkeypatch.chdir(folder)
    monkeypatch.syspath_prepend(folder)
    monkeypatch.delitem(sys.modules, "analytics_fixture", raising=False)

    names: dict[str, Any] = {"__name__": "__main__"}
    try:
        for index, cell in enumerate(_cells()):
            if cell["cell_type"] == "code":
                exec(compile("".join(cell["source"]), f"{NOTEBOOK} cell {index}", "exec"), names)
    finally:
        sys.modules.pop("analytics_fixture", None)
    assert (folder / "workspace-data/analytics-workflows/export").is_dir()


def _offline_environment(tmp_path: Path) -> dict[str, str]:
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    (blocked / "sitecustomize.py").write_text(NO_NETWORK, encoding="utf-8")
    beside = Path(sys.executable).parent
    kept = {key: value for key, value in os.environ.items() if key != "VISIONSET_WORKSPACE"}
    environment = {
        **kept,
        "PATH": f"{beside}{os.pathsep}{os.environ['PATH']}",
        "PYTHONPATH": str(blocked),
    }
    probe = subprocess.run(
        ["python3", "-c", "import socket; socket.create_connection(('127.0.0.1', 9))"],
        env=environment,
        capture_output=True,
        text=True,
    )
    assert "this example must run offline" in probe.stderr
    return environment


def _files(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }


def test_the_script_runs_offline_and_answers_what_the_sdk_does(
    folder: Path, tmp_path: Path
) -> None:
    dest = tmp_path / "run"
    ran = subprocess.run(
        ["bash", str(folder / SCRIPT), str(dest)],
        env=_offline_environment(tmp_path),
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert ran.returncode == 0, ran.stdout + ran.stderr

    def answer(name: str) -> Any:
        document = json.loads((dest / "answers" / f"{name}.json").read_text(encoding="utf-8"))
        document.get("scope", {}).pop("computed_at", None)
        return document

    with WorkspaceService.open(dest / "ws") as workspace:
        analytics = AnalyticsService(workspace)
        releases = ReleaseService(workspace)
        project = ProjectService(workspace).resolve("street-scenes")
        dataset = AnalyticsScopeRef(
            kind=AnalyticsScopeKind.DATASET,
            id=ProjectService(workspace).get_dataset(project.id).id,
        )
        release = releases.resolve("street-scenes", "v1.0")
        frozen = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)

        def ask(scope: AnalyticsScopeRef, metric: str, **knobs: Any) -> Any:
            found = analytics.query(
                AnalyticsQuery.model_validate({"scope": scope, "metric": metric, **knobs})
            )
            document = json.loads(json.dumps(wire_analytics.result(found)))
            document["scope"].pop("computed_at")
            return document

        anomaly = {"metric": "geometry_distribution", "group_by": "geometry_anomaly"}
        assert answer("profile") == ask(dataset, "class_distribution")
        assert answer("negatives") == ask(dataset, "reviewed_negatives")
        assert answer("shapes") == ask(dataset, **anomaly)
        assert answer("shapes-wider") == ask(
            dataset, **anomaly, geometry_thresholds=GeometryThresholds(min_relative_area=0.01)
        )
        for fold in ("train", "val", "test"):
            assert answer(f"fold-{fold}") == ask(
                frozen, "class_counts", filters=AnalyticsFilters(splits=(fold,))
            )
        assert answer("split-report") == wire.split_report(releases.split_report(release.id))

        tiny = next(one for one in answer("shapes")["buckets"] if one["key"] == "tiny")
        page = analytics.resolve_selection(tiny["selection"]["token"], limit=50, offset=0)
        assert answer("tiny-images") == wire_analytics.occurrence_page(page)

        coco = registry.exporter("coco")
        assert answer("export-check") == wire.export_compatibility(
            releases.check_export(release.id, coco)
        )
        releases.export(release.id, coco, tmp_path / "sdk-export", allow_lossy=True)
    assert _files(dest / "export") == _files(tmp_path / "sdk-export")
