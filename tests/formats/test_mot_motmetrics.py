"""Does ``motmetrics`` read a MOT export and score it as the tracks it was built from?

``test_mot.py`` reads the layout back with ``configparser`` and ``csv``, parsers
written beside the exporter. ``motmetrics`` is a third party's implementation of
the MOTChallenge evaluation, and its ``loadtxt`` parses ``gt.txt`` as the MOT15
2D format. So this loads a real export and checks the frames, identities and
boxes it finds.

**Scoring, with the distances computed here.** ``motmetrics`` 1.4.0, the newest
release, computes IoU distances in ``distances.iou_matrix`` through
``np.asfarray``, which NumPy 2 removed, and this repository resolves NumPy 2. Its
accumulator and metrics do not call it, so the IoU distance matrix is computed
below and handed to ``MOTAccumulator.update``: the matching, MOTA, IDF1 and the
identity switches are the library's. It is not the MOTChallenge devkit
(TrackEval); no claim is made about that.

**Skips locally, fails in CI**, like the other reader modules; install with
``uv sync --group mot``. This module imports nothing from ``tests.``: it runs in
the environment that holds ``ultralytics``, whose wheel shadows that package, so
the sequences are built here.
"""

from __future__ import annotations

import os
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image

MOTMETRICS_REQUIRED_ENV = "VISIONSET_REQUIRE_MOTMETRICS"

MOTMETRICS_MISSING_HINT = "motmetrics is not installed; run `uv sync --group mot` to include it."


def require_motmetrics() -> None:
    try:
        import motmetrics  # type: ignore[import-untyped]  # noqa: F401
    except ImportError:
        if os.environ.get(MOTMETRICS_REQUIRED_ENV) == "1":
            raise RuntimeError(
                f"{MOTMETRICS_MISSING_HINT} "
                f"({MOTMETRICS_REQUIRED_ENV}=1 is set, so a missing library is an "
                f"error, not a skip.)"
            ) from None
        pytest.skip(MOTMETRICS_MISSING_HINT, allow_module_level=True)


require_motmetrics()

import motmetrics as mm  # type: ignore[import-untyped]  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from visionset.formats.mot import MotExporter, MotImporter  # noqa: E402
from visionset.kernel.domain import AssetProgress, ImportConsent, ImportLossKind  # noqa: E402
from visionset.kernel.services import (  # noqa: E402
    BatchService,
    DatasetService,
    ImportService,
    JobService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)

SIZE = (40, 30)

#: A sequence of five frames with the third missing from disk, two tracks that
#: run through it, a third that appears once, and a half-pixel box.
ROWS = (
    "1,1,1,2,10,8,1,1,-1",
    "1,2,20,4,8,12,1,2,-1",
    "2,1,2,2,10,8,1,1,-1",
    "2,2,21,4,8,12,1,2,-1",
    "4,1,4.5,2.25,10,8,1,1,-1",
    "4,3,5,5,6,6,0.625,2,-1",
    "5,1,5,2,10,8,1,1,-1",
    "5,2,24,4,8,12,1,2,-1",
)


def _sequence(root: Path) -> Path:
    directory = root / "MOT-01"
    (directory / "gt").mkdir(parents=True)
    (directory / "seqinfo.ini").write_text(
        "[Sequence]\nname=MOT-01\nimDir=img1\nframeRate=10\nseqLength=5\n"
        f"imWidth={SIZE[0]}\nimHeight={SIZE[1]}\nimExt=.png\n",
        encoding="utf-8",
    )
    (directory / "img1").mkdir()
    for frame in (1, 2, 4, 5):
        Image.new("RGB", SIZE, (frame * 40, 0, 0)).save(directory / "img1" / f"{frame:06d}.png")
    (directory / "gt" / "gt.txt").write_text("".join(f"{row}\n" for row in ROWS), encoding="utf-8")
    (directory / "gt" / "labels.txt").write_text("person\ncar\n", encoding="utf-8")
    return root


def _exported(tmp_path: Path) -> Path:
    workspace = WorkspaceService.init(tmp_path / "ws")
    try:
        project = ProjectService(workspace).create("mot")
        consent = ImportConsent(
            kinds=frozenset({ImportLossKind.IMAGE, ImportLossKind.LABEL, ImportLossKind.ATTRIBUTE})
        )
        run = ImportService(workspace).commit(
            project.id, MotImporter(), _sequence(tmp_path / "src"), consent=consent
        )
        batches, jobs = BatchService(workspace), JobService(workspace)
        batch_id: UUID = run.batch_id  # type: ignore[assignment]
        batches.start(batch_id)
        for job in batches.jobs(batch_id):
            jobs.start(job.id)
            for asset_id, progress in jobs.get(job.id).progress.items():
                if progress is not AssetProgress.ANNOTATED:
                    jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
            jobs.complete(job.id)
        batches.complete(batch_id)
        DatasetService(workspace).promote(batch_id)
        releases = ReleaseService(workspace)
        dataset_id = ProjectService(workspace).get_dataset(project.id).id
        release_id = releases.publish(dataset_id, "v1").id
        dest = tmp_path / "out"
        releases.export(release_id, MotExporter(), dest, allow_lossy=True)
    finally:
        workspace.close()
    (info,) = dest.glob("*/seqinfo.ini")
    return info.parent / "gt" / "gt.txt"


def test_motmetrics_loads_every_exported_track_where_it_was(tmp_path: Path) -> None:
    loaded = mm.io.loadtxt(str(_exported(tmp_path)), fmt="mot15-2D")

    assert sorted(set(loaded.index.get_level_values("FrameId"))) == [1, 2, 4, 5]
    assert sorted(set(loaded.index.get_level_values("Id"))) == [1, 2, 3]
    assert len(loaded) == len(ROWS)
    box = loaded.loc[(4, 1)]
    assert (box["X"], box["Y"], box["Width"], box["Height"]) == (3.5, 1.25, 10.0, 8.0)
    assert loaded.loc[(4, 3)]["Confidence"] == 0.625


def _iou_distances(truth: np.ndarray, hypothesis: np.ndarray) -> np.ndarray:
    """``1 - IoU`` per pair of ``x y w h`` boxes, ``nan`` past 0.5, as ``iou_matrix`` gives."""
    left = np.maximum(truth[:, None, 0], hypothesis[None, :, 0])
    top = np.maximum(truth[:, None, 1], hypothesis[None, :, 1])
    right = np.minimum((truth[:, 0] + truth[:, 2])[:, None], hypothesis[:, 0] + hypothesis[:, 2])
    bottom = np.minimum((truth[:, 1] + truth[:, 3])[:, None], hypothesis[:, 1] + hypothesis[:, 3])
    overlap = np.clip(right - left, 0, None) * np.clip(bottom - top, 0, None)
    union = (truth[:, 2] * truth[:, 3])[:, None] + hypothesis[:, 2] * hypothesis[:, 3] - overlap
    distance = 1.0 - overlap / union
    return np.where(distance > 0.5, np.nan, distance)


def _score(truth: pd.DataFrame, hypothesis: pd.DataFrame) -> dict[str, float]:
    accumulator = mm.MOTAccumulator(auto_id=False)
    columns = ["X", "Y", "Width", "Height"]
    for frame in sorted(set(truth.index.get_level_values("FrameId"))):
        expected = truth.xs(frame, level="FrameId")
        found = hypothesis.xs(frame, level="FrameId")
        accumulator.update(
            list(expected.index),
            list(found.index),
            _iou_distances(expected[columns].to_numpy(), found[columns].to_numpy()),
            frameid=frame,
        )
    summary = mm.metrics.create().compute(
        accumulator, metrics=["mota", "idf1", "num_switches"], name="export"
    )
    return {name: float(summary[name].iloc[0]) for name in ("mota", "idf1", "num_switches")}


def test_motmetrics_scores_the_export_as_the_tracks_it_was_imported_from(tmp_path: Path) -> None:
    """The exported ``gt.txt`` against the source's: every box matched, no identity lost.

    And against the source with tracks 1 and 2 swapped on the last frame, which
    must cost switches - the check that a perfect score is not the only answer.
    """
    exported = mm.io.loadtxt(str(_exported(tmp_path)), fmt="mot15-2D")
    source = mm.io.loadtxt(str(tmp_path / "src" / "MOT-01" / "gt" / "gt.txt"), fmt="mot15-2D")

    assert _score(exported, source) == {"mota": 1.0, "idf1": 1.0, "num_switches": 0.0}

    swap = {1: 2, 2: 1}
    swapped = source.copy()
    swapped.index = pd.MultiIndex.from_tuples(
        [(frame, swap.get(track, track) if frame == 5 else track) for frame, track in source.index],
        names=source.index.names,
    )
    score = _score(exported, swapped)
    assert score["num_switches"] == 2.0
    assert score["idf1"] < 1.0
