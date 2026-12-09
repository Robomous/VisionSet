"""#1671: boxes drawn with no track become tracks, and a MOT export carries their identity.

The starting state is the report's: a clip whose job holds independent boxes and
whose source lists no track. Everything after it is the documented command
sequence - ``track start`` and ``track observe`` on the boxes already drawn,
``batch finish --promote``, ``release publish``, ``export --check`` and
``export`` - run through the real CLI, so ``releases.md``'s walk-through is
what is tested. Only the clip itself is imported through the SDK, because
``visionset ingest`` decodes a video with a system decoder this test does not
assume.

``gt.txt`` is read twice: with ``csv``, which runs everywhere, and with
``motmetrics`` (``uv sync --group mot``; ``VISIONSET_REQUIRE_MOTMETRICS=1`` turns
its skip into a failure). This module imports nothing from ``tests.``, because
the format-smoke job that installs ``motmetrics`` also installs ``ultralytics``,
whose wheel shadows that package.
"""

from __future__ import annotations

import csv
import json
import os
from collections import defaultdict
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from typer.testing import CliRunner, Result

from visionset.cli.main import app
from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION
from visionset.kernel.domain import GeometryType, IncomingFrame, LabelClass, VideoMetadata
from visionset.kernel.services import (
    BatchService,
    JobService,
    ProjectService,
    SchemaService,
    VideoImportService,
    WorkspaceService,
)

MOTMETRICS_REQUIRED_ENV = "VISIONSET_REQUIRE_MOTMETRICS"
SIZE = (64, 48)
PROJECT = "street"

#: Position 4 repeats position 0's bytes: one asset, two occurrences.
SEEDS = (0, 1, 2, 3, 0)

#: The boxes a person drew, as ``(object, position, class, x, y, w, h)``. ``a``
#: is seen again at position 4, on the asset position 0 also shows, so it needs
#: a box of its own there. ``stray`` is a car nobody links to a track.
BOXES = (
    ("a", 0, "car", 2, 4, 12, 10),
    ("a", 1, "car", 4, 4, 12, 10),
    ("a", 2, "car", 6, 4, 12, 10),
    ("a", 4, "car", 20, 4, 12, 10),
    ("b", 0, "car", 40, 20, 14, 12),
    ("b", 1, "car", 38, 20, 14, 12),
    ("b", 2, "car", 36, 20, 14, 12),
    ("van", 0, "van", 10, 30, 16, 12),
    ("van", 1, "van", 13, 30, 16, 12),
    ("stray", 3, "car", 8, 4, 12, 10),
)
TRACKED = ("a", "b", "van")

runner = CliRunner()


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)


def _run(root: Path, *argv: str) -> Result:
    return runner.invoke(app, [*argv, "--workspace", str(root)], env={"NO_COLOR": "1"})


def _ok(root: Path, *argv: str) -> str:
    result = _run(root, *argv)
    assert result.exit_code == 0, result.output
    return result.stdout


def _json(root: Path, *argv: str) -> Any:
    return json.loads(_ok(root, *argv, "--json"))


def _refused(root: Path, *argv: str) -> dict[str, Any]:
    result = _run(root, *argv, "--json")
    assert result.exit_code == 1, result.output
    error: dict[str, Any] = json.loads(result.stdout)["error"]
    return error


def _export(release: str) -> tuple[str, ...]:
    return ("export", "--project", PROJECT, "--release", release)


def _check(root: Path, *argv: str) -> dict[str, Any]:
    """``export --check --json``'s report, which exits 1 for any loss."""
    result = _run(root, *_export("v1"), *argv, "--check", "--json")
    assert result.exit_code == 1, result.output
    report: dict[str, Any] = json.loads(result.stdout)
    return report


def _jpeg(seed: int) -> bytes:
    width, height = SIZE
    pixels = bytes(
        channel
        for y in range(height)
        for x in range(width)
        for channel in ((x * 7 + seed * 13) % 256, (y * 5 + seed * 29) % 256, (seed * 47) % 256)
    )
    buffer = BytesIO()
    Image.frombytes("RGB", SIZE, pixels).save(buffer, format="JPEG", quality=95)
    return buffer.getvalue()


@dataclass(frozen=True)
class Clip:
    root: Path
    batch: str
    job: str
    source: str
    occurrences: tuple[str, ...]
    assets: tuple[str, ...]
    boxes: dict[tuple[str, int], str]


def _clip(tmp_path: Path, drawn: tuple[tuple[str, int, str, int, int, int, int], ...]) -> Clip:
    """A clip in one open job holding ``drawn`` as untracked boxes, and no track."""
    root = tmp_path / "ws"
    workspace = WorkspaceService.init(root)
    try:
        project = ProjectService(workspace).create(PROJECT)
        SchemaService(workspace).create_version(
            project.id,
            [
                LabelClass(name="car", geometries=(GeometryType.BBOX,)),
                LabelClass(name="van", geometries=(GeometryType.BBOX,)),
            ],
        )
        imports = VideoImportService(workspace)
        session = imports.start(
            project.id,
            display_name="street.webm",
            metadata=VideoMetadata(
                width=SIZE[0], height=SIZE[1], fps=10.0, duration_seconds=0.5, codec="vp9"
            ),
            extraction_fps=10.0,
            materializer="mediabunny/1.56.1",
            batch_name="street",
        )
        imports.append_frames(
            session.id,
            [
                IncomingFrame(
                    ordinal=n,
                    requested_timestamp=n / 10,
                    source_timestamp=None,
                    width=SIZE[0],
                    height=SIZE[1],
                    content=BytesIO(_jpeg(seed)),
                )
                for n, seed in enumerate(SEEDS)
            ],
        )
        batch = imports.commit(session.id)
        source = imports.get(session.id).source_id
        batches = BatchService(workspace)
        batches.approve(batch.id)
        batches.start(batch.id)
        (job,) = batches.jobs(batch.id)
        JobService(workspace).start(job.id)
    finally:
        workspace.close()

    occurrences = _json(root, "track", "occurrences", "--source", str(source))["items"]
    assert [o["position"] for o in occurrences] == list(range(len(SEEDS)))
    assets = tuple(o["asset_id"] for o in occurrences)
    assert assets[4] == assets[0]
    payload = tmp_path / "boxes.json"
    payload.write_text(
        json.dumps(
            [
                {
                    "asset_id": assets[position],
                    "label_class": label_class,
                    "provenance": "human",
                    "geometry": {"type": "bbox", "x": x, "y": y, "width": w, "height": h},
                }
                for _, position, label_class, x, y, w, h in drawn
            ]
        ),
        encoding="utf-8",
    )
    written = _json(root, "annotation", "add", str(job.id), str(payload))["items"]
    assert _json(root, "track", "list", "--source", str(source)) == {"items": [], "total": 0}
    return Clip(
        root=root,
        batch=str(batch.id),
        job=str(job.id),
        source=str(source),
        occurrences=tuple(o["id"] for o in occurrences),
        assets=assets,
        boxes={
            (name, position): one["id"]
            for (name, position, *_), one in zip(drawn, written, strict=True)
        },
    )


def _link(clip: Clip, job: str, name: str) -> dict[str, Any]:
    """Start a track on ``name``'s first box and observe each later one, as documented."""
    first, *rest = sorted(position for each, position in clip.boxes if each == name)
    track = _json(
        clip.root,
        *("track", "start", "--job", job),
        *("--occurrence", clip.occurrences[first], "--annotation", clip.boxes[(name, first)]),
    )
    for position in rest:
        track = _json(
            clip.root,
            *("track", "observe", track["id"], "--job", job),
            *("--occurrence", clip.occurrences[position]),
            *("--annotation", clip.boxes[(name, position)]),
        )
    return track


def _gt(directory: Path) -> tuple[Path, list[list[str]]]:
    (sequence,) = (one for one in directory.iterdir() if one.is_dir())
    with (sequence / "gt" / "gt.txt").open(encoding="utf-8", newline="") as handle:
        return sequence, list(csv.reader(handle))


def _identities(rows: list[list[str]]) -> dict[str, set[int]]:
    """Each drawn object's MOT ids, found by its box at each frame."""
    where = {
        (position + 1, x, y): name for name, position, _, x, y, _, _ in BOXES if name in TRACKED
    }
    found: dict[str, set[int]] = defaultdict(set)
    for row in rows:
        found[where[(int(row[0]), int(row[2]), int(row[3]))]].add(int(row[1]))
    return dict(found)


@pytest.fixture()
def tracked(tmp_path: Path) -> Clip:
    """The report's clip, linked into three tracks, finished, promoted and published."""
    clip = _clip(tmp_path, BOXES)
    tracks = {name: _link(clip, clip.job, name) for name in TRACKED}

    listed = _json(clip.root, "track", "list", "--source", clip.source)
    assert listed["total"] == 3
    shown = _json(clip.root, "track", "show", tracks["a"]["id"])
    assert [o["position"] for o in shown["observations"]] == [0, 1, 2, 4]
    assert [o["annotation_id"] for o in shown["observations"]] == [
        clip.boxes[("a", position)] for position in (0, 1, 2, 4)
    ]

    _ok(clip.root, "batch", "finish", clip.batch, "--promote")
    _ok(clip.root, "release", "publish", "--project", PROJECT, "--tag", "v1")
    return clip


def test_an_occurrence_and_a_class_are_judged_before_a_box_is_observed(tmp_path: Path) -> None:
    clip = _clip(tmp_path, BOXES)
    track = _json(
        clip.root,
        *("track", "start", "--job", clip.job),
        *("--occurrence", clip.occurrences[0], "--annotation", clip.boxes[("a", 0)]),
    )

    reused = _refused(
        clip.root,
        *("track", "observe", track["id"], "--job", clip.job),
        *("--occurrence", clip.occurrences[4], "--annotation", clip.boxes[("a", 0)]),
    )
    assert reused["code"] == "ANNOTATION_ALREADY_OBSERVED"
    again = _json(
        clip.root,
        *("track", "observe", track["id"], "--job", clip.job),
        *("--occurrence", clip.occurrences[4], "--annotation", clip.boxes[("a", 4)]),
    )
    assert [(o["position"], o["asset_id"]) for o in again["observations"]] == [
        (0, clip.assets[0]),
        (4, clip.assets[0]),
    ]
    van = _refused(
        clip.root,
        *("track", "start", "--job", clip.job),
        *("--occurrence", clip.occurrences[3], "--annotation", clip.boxes[("van", 0)]),
    )
    assert van["code"] == "ANNOTATION_NOT_AT_OCCURRENCE"
    other = _json(
        clip.root,
        *("track", "start", "--job", clip.job),
        *("--occurrence", clip.occurrences[0], "--annotation", clip.boxes[("b", 0)]),
    )
    mismatch = _refused(
        clip.root,
        *("track", "observe", other["id"], "--job", clip.job),
        *("--occurrence", clip.occurrences[1], "--annotation", clip.boxes[("van", 1)]),
    )
    assert mismatch["code"] == "TRACK_CLASS_MISMATCH"


def test_the_mot_export_keeps_each_object_one_id_and_drops_the_untracked_box(
    tracked: Clip, tmp_path: Path
) -> None:
    root = tracked.root
    report = _check(root, "--format", "mot")
    assert report["consent_required"] is True
    assert report["excluded_annotations"] == 1
    (dropped,) = [row for row in report["classes"] if row["status"] == "dropped"]
    assert (dropped["label_class"], dropped["annotations"]) == ("car", 1)
    assert "no track observes" in dropped["reason"]
    refused = _refused(root, *_export("v1"), "--format", "mot", "--out", str(tmp_path / "refused"))
    assert refused["code"] == "LOSSY_EXPORT_NOT_CONSENTED"
    assert not (tmp_path / "refused").exists()

    out = tmp_path / "mot"
    _ok(root, *_export("v1"), "--format", "mot", "--out", str(out), "--allow-lossy")
    sequence, rows = _gt(out)

    assert sequence.name == tracked.source
    assert all(len(row) == 9 for row in rows)
    ids = _identities(rows)
    assert all(len(one) == 1 for one in ids.values()), ids
    assert {next(iter(one)) for one in ids.values()} == {1, 2, 3}
    frames: dict[str, set[int]] = defaultdict(set)
    for row in rows:
        frames[next(name for name, one in ids.items() if int(row[1]) in one)].add(int(row[0]))
    assert dict(frames) == {"a": {1, 2, 3, 5}, "b": {1, 2, 3}, "van": {1, 2}}
    assert not any(int(row[0]) == 4 for row in rows)
    assert (sequence / "gt" / "labels.txt").read_text(encoding="utf-8") == "car\nvan\n"
    assert {row[7] for row in rows if int(row[1]) in ids["van"]} == {"2"}
    assert sorted(one.name for one in (sequence / "img1").iterdir()) == [
        "000001.jpg",
        "000002.jpg",
        "000003.jpg",
        "000005.jpg",
    ]

    written = json.loads((out / "visionset-export-report.json").read_text(encoding="utf-8"))
    assert (written["excluded_annotations"], written["classes"]) == (1, report["classes"])


def test_motmetrics_reads_the_export_as_the_objects_that_were_drawn(
    tracked: Clip, tmp_path: Path
) -> None:
    try:
        import motmetrics as mm  # type: ignore[import-untyped]
    except ImportError:
        hint = "motmetrics is not installed; run `uv sync --group mot` to include it."
        if os.environ.get(MOTMETRICS_REQUIRED_ENV) == "1":
            raise RuntimeError(f"{hint} ({MOTMETRICS_REQUIRED_ENV}=1 is set.)") from None
        pytest.skip(hint)
    import numpy as np

    out = tmp_path / "mot"
    _ok(tracked.root, *_export("v1"), "--format", "mot", "--out", str(out), "--allow-lossy")
    sequence, _ = _gt(out)
    exported = mm.io.loadtxt(str(sequence / "gt" / "gt.txt"), fmt="mot15-2D")
    truth_file = tmp_path / "truth.txt"
    names = {name: 100 + index for index, name in enumerate(TRACKED)}
    truth_file.write_text(
        "".join(
            f"{position + 1},{names[name]},{x},{y},{w},{h},1,1,-1\n"
            for name, position, _, x, y, w, h in BOXES
            if name in names
        ),
        encoding="utf-8",
    )
    truth = mm.io.loadtxt(str(truth_file), fmt="mot15-2D")

    assert len(exported) == len(truth) == 9
    accumulator = mm.MOTAccumulator(auto_id=False)
    columns = ["X", "Y", "Width", "Height"]
    for frame in sorted(set(truth.index.get_level_values("FrameId"))):
        expected = truth.xs(frame, level="FrameId")[columns].to_numpy()
        found = exported.xs(frame, level="FrameId")[columns].to_numpy()
        distances = np.array(
            [[0.0 if (one == other).all() else np.nan for other in found] for one in expected]
        )
        accumulator.update(
            list(truth.xs(frame, level="FrameId").index),
            list(exported.xs(frame, level="FrameId").index),
            distances,
            frameid=frame,
        )
    summary = mm.metrics.create().compute(
        accumulator, metrics=["mota", "idf1", "num_switches"], name="export"
    )
    assert {name: float(summary[name].iloc[0]) for name in ("mota", "idf1", "num_switches")} == {
        "mota": 1.0,
        "idf1": 1.0,
        "num_switches": 0.0,
    }


def test_a_yolo_export_stays_class_and_box_and_asks_before_losing_the_tracks(
    tracked: Clip, tmp_path: Path
) -> None:
    root = tracked.root
    report = _check(root, "--format", "ultralytics")
    assert report["excluded_annotations"] == 0
    assert "tracks" in report["uncarried"]
    assert report["consent_required"] is True
    refused = _refused(
        root, *_export("v1"), "--format", "ultralytics", "--out", str(tmp_path / "refused")
    )
    assert refused["code"] == "LOSSY_EXPORT_NOT_CONSENTED"

    out = tmp_path / "yolo"
    _ok(root, *_export("v1"), "--format", "ultralytics", "--out", str(out), "--allow-lossy")
    lines = [
        line.split()
        for path in sorted((out / "labels").rglob("*.txt"))
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    assert len(lines) == len(BOXES)
    assert all(len(line) == 5 for line in lines)


def test_a_class_exclusion_keeps_the_ids_of_what_it_keeps_and_consents_to_nothing(
    tracked: Clip, tmp_path: Path
) -> None:
    root = tracked.root
    report = _check(root, "--format", "mot", "--exclude-class", "van")
    selected = (
        *_export("v1"),
        "--format",
        "mot",
        "--exclude-class",
        "van",
    )
    assert report["consent_required"] is True
    assert report["excluded_annotations"] == 1
    refused = _refused(root, *selected, "--out", str(tmp_path / "refused"))
    assert refused["code"] == "LOSSY_EXPORT_NOT_CONSENTED"

    out = tmp_path / "cars"
    _ok(root, *selected, "--out", str(out), "--allow-lossy")
    sequence, rows = _gt(out)

    assert (sequence / "gt" / "labels.txt").read_text(encoding="utf-8") == "car\n"
    assert {row[7] for row in rows} == {"1"}
    ids = _identities(rows)
    assert set(ids) == {"a", "b"}
    assert all(len(one) == 1 for one in ids.values()), ids
    assert ids["a"] | ids["b"] == {1, 2}
    selection = json.loads((out / "visionset-export-report.json").read_text(encoding="utf-8"))[
        "class_selection"
    ]
    assert (selection["removed_annotations"], selection["removed_tracks"]) == (2, 1)


def test_a_finished_batch_is_linked_through_a_correction_and_the_next_release(
    tmp_path: Path,
) -> None:
    clip = _clip(tmp_path, BOXES)
    root = clip.root
    _ok(root, "batch", "finish", clip.batch, "--promote")
    _ok(root, "release", "publish", "--project", PROJECT, "--tag", "v1")
    untracked = _refused(
        root, *_export("v1"), "--format", "mot", "--out", str(tmp_path / "v1"), "--allow-lossy"
    )
    assert untracked["code"] == "EXPORT_SOURCE_UNREADABLE"
    assert "no released track observes 10 of them" in untracked["message"]
    assert "observe them in tracks and publish again" in untracked["message"]
    closed = _refused(
        root,
        *("track", "start", "--job", clip.job),
        *("--occurrence", clip.occurrences[0], "--annotation", clip.boxes[("a", 0)]),
    )
    assert closed["code"] == "BATCH_NOT_IN_ANNOTATION"

    correction = _json(
        root,
        *("batch", "correct", clip.batch, "--name", "link-tracks"),
        *(arg for asset in sorted(set(clip.assets[:3])) for arg in ("--asset", asset)),
    )["id"]
    _ok(root, "batch", "approve", correction)
    _ok(root, "batch", "start", correction)
    (job,) = _json(root, "job", "list", "--batch", correction)["items"]
    _ok(root, "job", "start", job["id"])
    progress = _json(root, "job", "progress", job["id"])
    assert progress["annotated"] == 3
    _link(clip, job["id"], "b")
    _ok(root, "batch", "finish", correction, "--promote")
    _ok(root, "release", "publish", "--project", PROJECT, "--tag", "v2")

    out = tmp_path / "v2"
    _ok(root, *_export("v2"), "--format", "mot", "--out", str(out), "--allow-lossy")
    _, rows = _gt(out)
    assert _identities(rows) == {"b": {1}}
    assert [int(row[0]) for row in rows] == [1, 2, 3]
    again = _refused(
        root, *_export("v1"), "--format", "mot", "--out", str(tmp_path / "v1"), "--allow-lossy"
    )
    assert again["code"] == "EXPORT_SOURCE_UNREADABLE"


def test_propose_links_no_drawn_box_and_a_model_box_is_confirmed_before_it_is_observed(
    tmp_path: Path,
) -> None:
    clip = _clip(tmp_path, tuple(box for box in BOXES if box[1] in (0, 1)))
    root = clip.root
    _ok(
        root,
        *("inference", "create", "multi", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", STUB_MULTI_REVISION, "--device", "cpu", "--precision", "fp32"),
    )
    _ok(root, "inference", "download", "multi")

    proposed = _json(
        root,
        *("track", "propose", clip.job, "--connection", "multi"),
        *("--source", clip.source, "--start", "0", "--end", "4"),
    )
    assert (proposed["tracks"], proposed["frames_run"], proposed["stopped_at"]) == ([], 0, 0)
    assert proposed["stopped_progress"] == "annotated"
    assert _json(root, "track", "list", "--source", clip.source)["total"] == 0

    _ok(root, "job", "pre-label", clip.job, "multi")
    (model_box, *_) = _json(root, "annotation", "list", clip.job, clip.assets[2])["items"]
    assert model_box["provenance"] == "model"
    withheld = _refused(
        root,
        *("track", "start", "--job", clip.job),
        *("--occurrence", clip.occurrences[2], "--annotation", model_box["id"]),
    )
    assert withheld["code"] == "ASSET_NOT_JUDGED"
    assert _json(root, "track", "list", "--source", clip.source)["total"] == 0

    _ok(root, "job", "confirm-pre-labeled", clip.job)
    started = _json(
        root,
        *("track", "start", "--job", clip.job),
        *("--occurrence", clip.occurrences[2], "--annotation", model_box["id"]),
    )
    assert [o["annotation_id"] for o in started["observations"]] == [model_box["id"]]
    (kept,) = [
        one
        for one in _json(root, "annotation", "list", clip.job, clip.assets[2])["items"]
        if one["id"] == model_box["id"]
    ]
    assert kept["provenance"] == "model"
