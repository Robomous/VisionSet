"""Does ``motmetrics`` read a MOT export and score it as the tracks it was built from?

``test_mot.py`` reads the layout back with ``configparser`` and ``csv``, parsers
written beside the exporter. ``motmetrics`` is a third party's implementation of
the MOTChallenge evaluation, and its ``loadtxt`` parses ``gt.txt`` as the MOT15
2D format. So this loads a real export and checks the frames, identities and
boxes it finds.

**Loading only.** ``motmetrics`` 1.4.0, the newest release, scores through
``np.asfarray``, which NumPy 2 removed, and this repository resolves NumPy 2. Its
accumulator therefore cannot run here and nothing below scores a hypothesis. It
is also not the MOTChallenge devkit (TrackEval); no claim is made about that.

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
