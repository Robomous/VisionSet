"""Run detection-based tracking with a real admitted D-FINE checkpoint, and record what happened.

On demand only: never wired into CI. It downloads real weights, so it refuses to run under
``HF_HUB_OFFLINE``. Run it with an environment that has VisionSet and the ``local-inference``
extra installed::

    python scripts/verify_real_tracking.py --photo coffee.png \
        --photo-licence "CC0, Rachel Michetti, scikit-image" --phrase cup \
        --out evidence/ [--devices cpu,cuda]

The photograph is panned into an eight-frame clip, 440 x 300 pixels, the window moving 20
pixels a frame; position 6 repeats position 3's bytes, so one asset sits at two occurrences.
The clip is imported as a video source, the schema holds the one ``--phrase`` class, and
``ustc-community/dfine-small-coco`` at its curated revision is downloaded and
integrity-checked. Tracks are proposed twice over the whole range, and the two answers must
be equal, ids included. The proposal must link the phrase's boxes into one track covering
every position, with two distinct annotation ids for the repeated asset; it is then accepted
and read back. One JSON record per device is written to ``--out``. Exit status 1 when any
check failed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import tempfile
import time
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

MODEL_ID = "ustc-community/dfine-small-coco"
FRAME_SIZE = (440, 300)
OFFSETS = (0, 20, 40, 60, 80, 100, 60, 140)
REPEATED = (3, 6)


def frames_of(photo: Path) -> list[bytes]:
    picture = Image.open(photo).convert("RGB")
    width, height = FRAME_SIZE
    top = (picture.height - height) // 2
    out = []
    for offset in OFFSETS:
        buffer = BytesIO()
        picture.crop((offset, top, offset + width, top + height)).save(
            buffer, format="JPEG", quality=95
        )
        out.append(buffer.getvalue())
    return out


def _box(geometry: Any) -> tuple[float, float, float, float]:
    return (geometry.x, geometry.y, geometry.width, geometry.height)


def run(device: str, photo: Path, phrase: str, root: Path) -> dict[str, Any]:
    from visionset.inference import fetch_weights, propose_tracks
    from visionset.inference.dfine_provider import CURATED
    from visionset.inference.integrity import check_integrity
    from visionset.kernel.domain import (
        AssociationParameters,
        ConnectionType,
        GeometryType,
        IncomingFrame,
        LabelClass,
        SequenceRange,
        VideoMetadata,
    )
    from visionset.kernel.services import (
        BatchService,
        InferenceConnectionService,
        JobService,
        ProjectService,
        SchemaService,
        SourceService,
        TrackService,
        VideoImportService,
        WorkspaceService,
    )

    revision = next(one.model_revision for one in CURATED if one.model_id == MODEL_ID)
    record: dict[str, Any] = {"device": device, "model_id": MODEL_ID, "revision": revision}
    checks: dict[str, bool] = {}
    workspace = WorkspaceService.init(root / f"ws-{device.replace(':', '-')}")
    try:
        project = ProjectService(workspace).create("tracking")
        SchemaService(workspace).create_version(
            project.id, [LabelClass(name=phrase, geometries=(GeometryType.BBOX,))]
        )
        imports = VideoImportService(workspace)
        frames = frames_of(photo)
        session = imports.start(
            project.id,
            display_name="pan.webm",
            metadata=VideoMetadata(
                width=FRAME_SIZE[0],
                height=FRAME_SIZE[1],
                fps=8.0,
                duration_seconds=1.0,
                codec="vp9",
            ),
            extraction_fps=8.0,
            materializer="verify_real_tracking",
            batch_name="pan",
        )
        imports.append_frames(
            session.id,
            [
                IncomingFrame(
                    ordinal=n,
                    requested_timestamp=n / 8.0,
                    source_timestamp=None,
                    width=FRAME_SIZE[0],
                    height=FRAME_SIZE[1],
                    content=BytesIO(content),
                )
                for n, content in enumerate(frames)
            ],
        )
        batch = imports.commit(session.id)
        source_id = imports.get(session.id).source_id
        occurrences = SourceService(workspace).occurrences(source_id)
        batches, jobs = BatchService(workspace), JobService(workspace)
        batches.approve(batch.id)
        batches.start(batch.id)
        (job,) = batches.jobs(batch.id)
        jobs.start(job.id)

        connection = InferenceConnectionService(workspace).create(
            f"dfine-{device}",
            connection_type=ConnectionType.LOCAL,
            model_id=MODEL_ID,
            model_revision=revision,
            device=device,
            precision="fp32",
        )
        started = time.monotonic()
        fetch_weights(workspace, connection.id)
        record["download_s"] = round(time.monotonic() - started, 2)
        integrity = check_integrity(workspace, connection.id)
        record["integrity_files_checked"] = integrity.files_checked

        sequence = SequenceRange(source_id=source_id, start=0, end=len(frames) - 1)
        parameters = AssociationParameters(iou_threshold=0.3, max_gap=1)
        timings = []
        answers = []
        for _ in range(2):
            started = time.monotonic()
            answers.append(
                propose_tracks(
                    workspace,
                    job_id=job.id,
                    connection_id=connection.id,
                    sequence=sequence,
                    parameters=parameters,
                    minimum_confidence=0.5,
                )
            )
            timings.append(round(time.monotonic() - started, 2))
        first, again = answers
        assert first is not None and again is not None
        record["propose_s"] = timings
        record["origin"] = first.origin.model_dump(mode="json")
        record["tracks"] = [
            {
                "id": str(track.id),
                "label_class": track.label_class,
                "frames": [
                    {
                        "position": f.position,
                        "asset_id": str(f.asset_id),
                        "annotation_id": str(f.annotation_id),
                        "box": [
                            round(v, 1)
                            for v in (
                                f.geometry.x,
                                f.geometry.y,
                                f.geometry.width,
                                f.geometry.height,
                            )
                        ],
                        "confidence": round(f.confidence, 3),
                    }
                    for f in track.frames
                ],
            }
            for track in first.tracks
        ]
        checks["repeated_bytes_one_asset"] = (
            occurrences[REPEATED[0]].asset_id == occurrences[REPEATED[1]].asset_id
        )
        checks["deterministic"] = first == again
        spanning = [
            track
            for track in first.tracks
            if track.label_class == phrase
            and [f.position for f in track.frames] == list(range(len(frames)))
        ]
        checks["one_track_spans_every_position"] = len(spanning) == 1
        if spanning:
            by_position = {f.position: f for f in spanning[0].frames}
            one, two = by_position[REPEATED[0]], by_position[REPEATED[1]]
            checks["repeated_bytes_two_occurrences"] = (
                one.asset_id == two.asset_id
                and one.occurrence_id != two.occurrence_id
                and one.annotation_id != two.annotation_id
            )
            checks["box_moves_with_the_pan"] = (
                by_position[0].geometry.x - by_position[5].geometry.x > 60
            )
            tracks = TrackService(workspace)
            accepted = tracks.accept_proposals(job.id, first.origin, spanning)
            (detail,) = accepted.tracks
            checks["accepted_one_observation_per_occurrence"] = [
                o.position for o in detail.observations
            ] == list(range(len(frames))) and accepted.annotations_written == len(frames)
            again_accepted = tracks.accept_proposals(job.id, first.origin, spanning)
            checks["accept_is_idempotent"] = (
                again_accepted.already_accepted == 1 and again_accepted.annotations_written == 0
            )
        record["checks"] = checks
        record["passed"] = all(checks.values()) and len(checks) == 7
    finally:
        workspace.close()
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--photo", type=Path, required=True)
    parser.add_argument("--photo-licence", required=True)
    parser.add_argument("--phrase", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--devices", default="cpu")
    args = parser.parse_args()
    if os.environ.get("HF_HUB_OFFLINE"):
        print("refusing to run under HF_HUB_OFFLINE: this downloads real weights", file=sys.stderr)
        return 2
    import visionset

    args.out.mkdir(parents=True, exist_ok=True)
    failed = False
    with tempfile.TemporaryDirectory() as scratch:
        for device in args.devices.split(","):
            record = run(device, args.photo, args.phrase, Path(scratch))
            record.update(
                photo=args.photo.name,
                photo_sha256=hashlib.sha256(args.photo.read_bytes()).hexdigest(),
                photo_licence=args.photo_licence,
                visionset=getattr(visionset, "__version__", "unknown"),
                python=platform.python_version(),
                platform=platform.platform(),
                at=datetime.now(UTC).isoformat(),
            )
            path = args.out / f"tracking-{device.replace(':', '-')}.json"
            path.write_text(json.dumps(record, indent=2) + "\n")
            print(f"{device}: {'pass' if record['passed'] else 'FAIL'} -> {path}")
            failed = failed or not record["passed"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
