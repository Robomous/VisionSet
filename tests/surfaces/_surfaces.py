"""One workspace, four doors: the SDK, REST, the CLI and MCP, behind one set of verbs.

Each class takes the same inputs and returns the same two shapes, ``ok(...)`` or
``refused(code, detail)``, with ids, timestamps and paths scrubbed. A verb a surface
does not offer is simply not defined on its class, which is what the "not offered"
tests read.

The scrubbing keeps only what a client branches on. A message is a sentence for a
person and differs by delivery; the code, the detail and the data are the contract.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import zipfile
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from tests.cli._flow import run as cli_run
from tests.fixtures.coco_source import write_coco_source
from tests.fixtures.video_decoder import MISSING_PROGRAM, real_clip
from tests.mcp._flow import call as mcp_call
from tests.mcp._flow import call_destructive as mcp_call_destructive
from tests.server._api import served_app
from tests.server._jobs import ManualDispatcher
from tests.surfaces._world import PROJECT, TAG, World, write_folder

from visionset import wire
from visionset.formats import registry
from visionset.kernel.domain import (
    Annotation,
    ClassSelection,
    CountedRange,
    Geometry,
    ImageSignalThresholds,
    ImportConsent,
    ImportLossKind,
    LabelClass,
    MissingEvidence,
    MissingThresholds,
    ReviewEvidence,
    ReviewQueueParameters,
    SampleRange,
    SuspectPredictions,
    SuspicionThresholds,
    TimeRange,
    video_sampling,
)
from visionset.kernel.error_codes import error_code, error_detail
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    ImportService,
    IngestService,
    JobService,
    QualityService,
    ReleaseService,
    SchemaService,
    SourceService,
    TokenService,
    VideoIngestService,
    WorkspaceService,
)
from visionset.video import default_decoder

Outcome = dict[str, Any]

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_VOLATILE = {"created_at", "started_at", "finished_at", "directory", "archive"}
_GEOMETRY = TypeAdapter(Geometry)

REPORT = "visionset-export-report.json"
_TEXT = {".json", ".xml", ".txt", ".csv", ".yaml", ".yml"}
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?")
_MANIFEST_HASH = re.compile(r"(manifest_hash[\"']?\s*[:=]\s*[\"']?)[0-9a-f]{64}")


def plain(value: Any) -> Any:
    """A wire document as JSON would carry it: ids and enums as strings."""
    return json.loads(json.dumps(value, default=str))


def ok(**fields: Any) -> Outcome:
    return {"ok": fields}


def refused(code: str | None, detail: Any) -> Outcome:
    return {"refused": {"code": code, "detail": detail}}


class Names(dict[str, str]):
    """The ids a scenario knows by name; any other id is numbered in the order it is first met.

    ``<id-1>`` twice is one entity and ``<id-1>`` beside ``<id-2>`` is two, so a reference that
    is collapsed, swapped for another entity's or pointed at the wrong one changes the outcome.
    """

    def __init__(self, known: dict[str, str] | None = None) -> None:
        super().__init__(known or {})
        self._seen: dict[str, str] = {}

    def label(self, uuid: str) -> str:
        if uuid in self:
            return self[uuid]
        return self._seen.setdefault(uuid, f"<id-{len(self._seen) + 1}>")


def scrub(value: Any, known: dict[str, str] | None = None) -> Any:
    """``value`` with ids named or numbered and every clock reading and path dropped.

    Keys are visited in sorted order so the numbering does not depend on how a surface orders
    the fields of the same document.
    """
    names = known if isinstance(known, Names) else Names(known)
    if isinstance(value, dict):
        kept = {k: v for k, v in value.items() if k not in _VOLATILE}
        done = {k: scrub(kept[k], names) for k in sorted(kept, key=str)}
        return {k: done[k] for k in kept}
    if isinstance(value, list):
        return [scrub(item, names) for item in value]
    if isinstance(value, str):
        return _UUID.sub(lambda m: names.label(m.group(0)), value)
    return value


def _names(world: World) -> Names:
    named = {
        "project": world.project_id,
        "dataset": world.dataset_id,
        "batch": world.batch_id,
        "draft": world.draft_id,
        "job": world.job_id,
        "release": world.release_id,
    }
    found = {str(v): f"<{k}>" for k, v in named.items() if v is not None}
    found.update({str(a): f"<asset-{i}>" for i, a in enumerate(world.assets)})
    found.update({str(v): f"<{k}>" for k, v in world.named.items()})
    return Names(found)


def tree_hashes(directory: Path) -> dict[str, Any]:
    """Every exported file by relative path and content hash, the report read as a document."""
    found: dict[str, Any] = {}
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        relative = path.relative_to(directory).as_posix()
        if relative == REPORT:
            found[relative] = scrub(json.loads(path.read_bytes()))
        elif path.suffix in _TEXT:
            text = _MANIFEST_HASH.sub(
                r"\1<hash>", _TIME.sub("<time>", _UUID.sub("<id>", path.read_text()))
            )
            found[relative] = hashlib.sha256(text.encode()).hexdigest()
        else:
            found[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def _envelope(body: dict[str, Any], names: dict[str, str]) -> Outcome:
    error = body.get("error", body)
    detail = error.get("detail")
    if isinstance(detail, dict) and set(detail) == {"incident_id"}:
        # A 500's log correlation id: per request, and only REST has a log to correlate.
        detail = None
    return refused(error["code"], scrub(detail, names))


def _target_batch(world: World, batch: str | None) -> UUID | None:
    if batch is None:
        return None
    return uuid4() if batch == "unknown" else world.batch_id


def _failure_fields(failures: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    return sorted((Path(f["name"]).name, f["kind"], f["reason"]) for f in failures)


def _ingest_fields(
    world: World,
    *,
    processed: int,
    failures: list[dict[str, Any]],
    batch_id: str | None,
    group_label: str | None,
) -> Outcome:
    """What every surface can state about a run, with the batch and the assets read off the kernel.

    The REST job reports no created or deduplicated split, so the compared counts are what
    was processed, what failed, and how many assets and batches the project then holds.
    """
    with WorkspaceService.open(world.root) as workspace:
        assets = len(IngestService(workspace).assets(world.project_id))
        batches = BatchService(workspace)
        batch = None if batch_id is None else batches.get(UUID(batch_id))
        batch_count = len(batches.list(world.project_id))
    return ok(
        processed=processed,
        failures=_failure_fields(failures),
        group_label=group_label,
        batch=(
            None
            if batch is None
            else {
                "name": batch.name,
                "state": batch.state.value,
                "asset_count": len(batch.asset_ids),
            }
        ),
        project_assets=assets,
        project_batches=batch_count,
    )


@contextmanager
def _decoder(decoder: str) -> Iterator[None]:
    """The system decoder, or a machine without one: ``VISIONSET_FFMPEG`` names nothing."""
    if decoder != "missing":
        yield
        return
    before = os.environ.get("VISIONSET_FFMPEG")
    os.environ["VISIONSET_FFMPEG"] = MISSING_PROGRAM
    try:
        yield
    finally:
        if before is None:
            del os.environ["VISIONSET_FFMPEG"]
        else:
            os.environ["VISIONSET_FFMPEG"] = before


def _clip(scratch: Path, decoder: str) -> Path:
    if decoder == "missing":
        clip = scratch / "drive.mp4"
        clip.write_bytes(b"never read")
        return clip
    return real_clip(scratch / "clips")


def _video_fields(world: World, document: dict[str, Any]) -> Outcome:
    """What a clip ingest came to, read off the kernel: the cut, the provenance and every frame."""
    with WorkspaceService.open(world.root) as workspace:
        batch = BatchService(workspace).get(UUID(document["batch_id"]))
        with workspace.unit_of_work() as uow:
            source = uow.sources.get(UUID(document["source_id"]))
            assets = [uow.assets.get(asset_id) for asset_id in batch.asset_ids]
    assert source is not None and source.video is not None
    frames = sorted(
        (asset.frame_index, round(asset.frame_timestamp or 0.0, 6), asset.content_hash)
        for asset in assets
        if asset is not None
    )
    video = source.video
    return ok(
        frame_count=document["frame_count"],
        cancelled=document["cancelled"],
        materializer=document["materializer"],
        provenance={
            "materializer": video.materializer,
            "policy_version": video.policy_version,
            "extraction_fps": video.extraction_fps,
            "scale_percent": video.scale_percent,
            "ranges": [(r.start_seconds, r.end_seconds) for r in video.ranges],
            "sample_counts": list(video.sample_counts),
            "metadata": video.metadata.model_dump(),
            "stored": (video.stored_width, video.stored_height),
        },
        batch={"name": batch.name, "state": batch.state.value},
        frames=[(index, stamp) for index, stamp, _ in frames],
        frame_digest=hashlib.sha256("".join(h for *_, h in frames).encode()).hexdigest(),
    )


def _sdk_selection(options: dict[str, Any]) -> dict[str, Any]:
    """The SDK's own spelling of a surface's ``ranges`` and ``sample_count``."""
    ranges = options.get("ranges", [])
    fps = options.get("fps")
    if "sample_count" in options:
        return {"counts": [CountedRange(count=options["sample_count"])]}
    if any("count" in r for r in ranges):
        return {"counts": [CountedRange(**r) for r in ranges]}
    if any("end_seconds" not in r for r in ranges):
        return {"sampling": video_sampling([SampleRange(**r) for r in ranges], extraction_fps=fps)}
    return {"ranges": [TimeRange(**r) for r in ranges], "extraction_fps": fps}


def _range_flag(value: dict[str, Any]) -> str:
    spelled = f"{value.get('start_seconds', '')}:{value.get('end_seconds', '')}"
    return spelled if "count" not in value else f"{spelled}@{value['count']}"


def _consent(kinds: list[str]) -> ImportConsent:
    return ImportConsent(kinds=frozenset(ImportLossKind(kind) for kind in kinds))


def _import_fields(document: dict[str, Any], names: dict[str, str]) -> Outcome:
    stable = {k: v for k, v in document.items() if k not in {"project_id", "source_ids"}}
    stable["batch"] = None if document["batch_id"] is None else "<batch>"
    del stable["batch_id"]
    return ok(**scrub(stable, names))


class Surface:
    name: str

    def __init__(self, world: World, scratch: Path) -> None:
        self.world = world
        self.scratch = scratch
        self.names = _names(world)

    def _asset(self, index: int) -> UUID:
        return self.world.assets[index]

    def _batch(self, target: str) -> UUID:
        batch = self.world.draft_id if target == "draft" else self.world.batch_id
        assert batch is not None
        return batch

    def _ids(self, assets: list[int | None]) -> list[UUID]:
        return [uuid4() if i is None else self._asset(i) for i in assets]

    def _scrub(self, value: Any) -> Any:
        return scrub(value, self.names)

    def _dest(self) -> Path:
        return self.scratch / f"export-{uuid4().hex[:6]}"


def _suspect_predictions(world: World, evidence: str) -> list[dict[str, Any]]:
    """A class disagreement on asset 0 and a poor same-class box on asset 1, or one stray."""
    box = {"x": 1.0, "y": 2.0, "width": 10.0, "height": 8.0}
    said = [
        ("stop", world.assets[0], box, 0.9),
        ("sign", world.assets[1], {**box, "x": 5.0}, 0.8),
    ]
    if evidence == "none":
        said = []
    elif evidence == "stray":
        said = [("sign", UUID(int=99), box, 0.9)]
    return [
        {
            "model": "detector@1",
            "id": str(UUID(int=n + 1)),
            "unit_id": str(unit_id),
            "label_class": label_class,
            "bbox": bbox,
            "confidence": confidence,
        }
        for n, (label_class, unit_id, bbox, confidence) in enumerate(said)
    ]


def _missing_evidence(world: World, evidence: str) -> dict[str, Any]:
    """Asset 0: one object missed and one covered; asset 1: one inside a stated negative;
    asset 2: one inside an ignored region and one below the default confidence."""
    far = {"type": "bbox", "x": 16.0, "y": 4.0, "width": 10.0, "height": 8.0}
    label = {"type": "bbox", "x": 1.0, "y": 2.0, "width": 10.0, "height": 8.0}
    right = {"type": "bbox", "x": 14.0, "y": 0.0, "width": 18.0, "height": 24.0}
    said = [
        (world.assets[0], far, 0.9),
        (world.assets[0], label, 0.8),
        (world.assets[1], far, 0.7),
        (world.assets[2], far, 0.6),
        (world.assets[2], {**label, "y": 14.0}, 0.4),
    ]
    if evidence == "stray":
        said = [(UUID(int=99), far, 0.9)]
    return {
        "predictions": [
            {
                "model": "detector@1",
                "id": str(UUID(int=n + 1)),
                "unit_id": str(unit_id),
                "label_class": "sign",
                "bbox": bbox,
                "confidence": confidence,
            }
            for n, (unit_id, bbox, confidence) in enumerate(said)
        ],
        "negatives": [{"unit_id": str(world.assets[1]), "label_class": "sign", "bbox": right}],
        "ignored": [{"unit_id": str(world.assets[2]), "bbox": right}],
    }


def _review_evidence(world: World, evidence: str) -> dict[str, Any]:
    """One candidate per uncertainty source, one reviewed and one whose label is gone."""
    said: list[dict[str, Any]] = [
        {
            "key": "entropy",
            "unit_id": world.assets[0],
            "label_class": "sign",
            "probabilities": {"sign": 0.5, "stop": 0.3, "yield": 0.2},
        },
        {
            "key": "disagreement",
            "unit_id": world.assets[1],
            "label_class": "stop",
            "disagreement": 0.8,
        },
        {"key": "confidence", "unit_id": world.assets[2], "label_class": "sign", "confidence": 0.4},
        {"key": "bare", "unit_id": world.assets[0], "label_class": "stop"},
        {"key": "reviewed", "unit_id": world.assets[1], "label_class": "sign", "disagreement": 0.9},
        {
            "key": "gone",
            "unit_id": world.assets[2],
            "label_class": "sign",
            "annotation_id": str(UUID(int=77)),
            "disagreement": 0.7,
        },
    ]
    if evidence == "stray":
        said = [{"key": "stray", "unit_id": UUID(int=99), "label_class": "sign"}]
    return {
        "candidates": [{**one, "kind": "custom", "unit_id": str(one["unit_id"])} for one in said],
        "reviewed": ["reviewed"] if evidence != "stray" else [],
        "reopen": ["reviewed"] if evidence == "reopen" else [],
    }


def _queue(report: dict[str, Any]) -> Outcome:
    """The revisions digest ids that differ per world; every other field is compared."""
    return ok(
        report={
            key: value
            for key, value in report.items()
            if key not in {"workspace_revision", "evidence_revision"}
        }
    )


def _signals(report: dict[str, Any]) -> Outcome:
    """Evidence is sorted by asset id, which differs per world; compare it by scrubbed name."""
    for signal in report["signals"]:
        signal["evidence"].sort(key=lambda row: row["asset_id"])
    return ok(report=report)


def _schema_fields(publication: dict[str, Any]) -> Outcome:
    published = publication["published"]
    return ok(
        version=published["version"],
        classes=scrub(published["classes"]),
        description=published["description"],
        advanced_batches=len(publication["advanced_batches"]),
    )


def _batch_fields(document: dict[str, Any]) -> Outcome:
    return ok(name=document["name"], state=document["state"], asset_count=document["asset_count"])


def _changed(change: Any) -> dict[str, Any]:
    batch = change.batch
    return {
        "name": batch.name,
        "state": batch.state.value,
        "asset_count": len(batch.asset_ids),
        "changed": [str(one) for one in change.changed],
    }


def _deletion_fields(body: dict[str, Any]) -> Outcome:
    return ok(
        **{one: body[one] for one in ("assets_deleted", "assets_kept", "annotations_deleted")}
    )


def _deletion_refusal(body: dict[str, Any], names: Names) -> Outcome:
    if body["error"]["code"] != "CONFIRMATION_REQUIRED":
        return _envelope(body, names)
    message = body["error"]["message"]
    going = re.search(r"deletes (\d+) assets? and (\d+) annotations?", message)
    kept = re.search(r"keeps (\d+) assets?", message)
    assert going is not None, message
    return ok(
        assets_deleted=int(going[1]),
        assets_kept=int(kept[1]) if kept else 0,
        annotations_deleted=int(going[2]),
    )


def _membership_fields(document: dict[str, Any], names: dict[str, str]) -> Outcome:
    return ok(
        name=document["name"],
        state=document["state"],
        asset_count=document["asset_count"],
        changed=sorted(scrub(document["changed"], names)),
    )


def _release_fields(document: dict[str, Any]) -> Outcome:
    return ok(
        tag=document["tag"],
        schema_version=document["schema_version"],
        asset_count=document["asset_count"],
        annotation_count=document["annotation_count"],
        manifest_hash_is_sha256=bool(re.fullmatch(r"[0-9a-f]{64}", document["manifest_hash"])),
        split=document["split"],
        excluded_estimated_depth_count=document["excluded_estimated_depth_count"],
    )


def _abandoned_fields(document: dict[str, Any]) -> Outcome:
    run = document["pre_label_run"]
    return ok(state=run["state"], error_code=run["error_code"], owner=run["owner"])


def _confirmation_fields(document: dict[str, Any], names: dict[str, str]) -> Outcome:
    fields = scrub(plain(document), names)
    fields.pop("job_started", None)
    return ok(**fields)


def _annotation_fields(documents: list[dict[str, Any]], names: dict[str, str]) -> Outcome:
    return ok(
        annotations=[
            {
                "asset_id": names[str(d["asset_id"])],
                "label_class": d["label_class"],
                "geometry": d["geometry"],
                "attributes": d["attributes"],
                "provenance": d["provenance"],
                "schema_version": d["schema_version"],
            }
            for d in documents
        ]
    )


def _changes_fields(page: dict[str, Any], names: dict[str, str]) -> Outcome:
    items = [{k: v for k, v in one.items() if k != "occurred_at"} for one in page["items"]]
    return ok(items=scrub(items, names), total=page["total"])


def _trunk(world: World, names: dict[str, str]) -> Outcome:
    """The trunk as the SDK reads it back after a membership edit, on any surface."""
    assert world.dataset_id is not None
    workspace = WorkspaceService.open(world.root)
    try:
        datasets = DatasetService(workspace)
        members = [str(asset.id) for asset in datasets.assets(world.dataset_id)]
        log = [
            {"operation": one.operation, "subject_ids": [str(i) for i in one.subject_ids]}
            for one in datasets.changes(world.dataset_id)
        ]
    finally:
        workspace.close()
    return ok(members=scrub(members, names), changes=scrub(log, names))


def _selection(include: Sequence[str], exclude: Sequence[str]) -> ClassSelection | None:
    return ClassSelection.of(include=include, exclude=exclude) if include or exclude else None


def _class_flags(include: Sequence[str], exclude: Sequence[str]) -> list[str]:
    return [
        *(arg for name in include for arg in ("--include-class", name)),
        *(arg for name in exclude for arg in ("--exclude-class", name)),
    ]


def _class_arguments(include: Sequence[str], exclude: Sequence[str]) -> dict[str, list[str]]:
    chosen = {"include_classes": list(include), "exclude_classes": list(exclude)}
    return {key: value for key, value in chosen.items() if value}


def _export_fields(document: dict[str, Any], files: dict[str, Any]) -> Outcome:
    return ok(
        format=document["format"],
        file_count=document["file_count"],
        source_file_count=document["source_file_count"],
        files=files,
    )


class Sdk(Surface):
    name = "sdk"

    def _try(self, act: Callable[[Any], Outcome]) -> Outcome:
        workspace = WorkspaceService.open(self.world.root)
        try:
            return act(workspace)
        except Exception as exc:  # noqa: BLE001 - a refusal is read by its published code
            code = error_code(exc)
            assert code is not None, f"{type(exc).__name__} has no published code"
            return refused(code, self._scrub(error_detail(exc)))
        finally:
            workspace.close()

    def schema_create(self, classes: list[dict[str, Any]], *, allow_destructive: bool) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            publication = SchemaService(ws).create_version(
                self.world.project_id,
                [LabelClass.model_validate(c) for c in classes],
                allow_destructive=allow_destructive,
            )
            return _schema_fields(plain(wire.schema_publication(publication)))

        return self._try(act)

    def batch_create(self, name: str, *, project: str, assets: list[int | None]) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            project_id = uuid4() if project == "unknown" else self.world.project_id
            ids = [uuid4() if i is None else self._asset(i) for i in assets]
            batch = BatchService(ws).create(project_id, name, ids)
            return ok(name=batch.name, state=batch.state.value, asset_count=len(batch.asset_ids))

        return self._try(act)

    def batch_delete(self, target: str, *, confirm: bool) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            BatchService(ws).delete(self._batch(target), confirm=confirm)
            return ok(deleted=True)

        return self._try(act)

    def batch_deletion(self, target: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            return _deletion_fields(BatchService(ws).deletion(self._batch(target)).model_dump())

        return self._try(act)

    def batch_add_assets(self, target: str, assets: list[int | None]) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            change = BatchService(ws).add_assets(self._batch(target), self._ids(assets))
            return _membership_fields(_changed(change), self.names)

        return self._try(act)

    def batch_remove_assets(self, target: str, assets: list[int | None]) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            change = BatchService(ws).remove_assets(self._batch(target), self._ids(assets))
            return _membership_fields(_changed(change), self.names)

        return self._try(act)

    def job_assign(self, assignee: str | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            return ok(assignee=JobService(ws).assign(self.world.job_id, assignee).assignee)

        return self._try(act)

    def annotation_add(self, items: list[dict[str, Any]]) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            written = AnnotationService(ws).add(
                self.world.job_id,
                [
                    Annotation(
                        asset_id=self._asset(item["asset"]),
                        label_class=item["label_class"],
                        schema_version=1,
                        geometry=_GEOMETRY.validate_python(item["geometry"]),
                        attributes=item["attributes"],
                        provenance="human",
                    )
                    for item in items
                ],
            )
            return _annotation_fields([plain(wire.annotation(a)) for a in written], self.names)

        return self._try(act)

    def confirm_pre_labeled(self, min_confidence: float | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = JobService(ws).confirm_pre_labeled(
                self.world.job_id, min_confidence=min_confidence
            )
            return _confirmation_fields(dict(wire.pre_label_confirmation(found)), self.names)

        return self._try(act)

    def release_publish(self, tag: str, exclude_estimated_depth: bool = False) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            release = ReleaseService(ws).publish(
                self.world.dataset_id, tag, exclude_estimated_depth=exclude_estimated_depth
            )
            return _release_fields(plain(wire.release(release)))

        return self._try(act)

    def export_check(
        self, format_name: str, *, include: Sequence[str] = (), exclude: Sequence[str] = ()
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            report = ReleaseService(ws).check_export(
                self.world.release_id,
                registry.pick(registry.exporters(), format_name),
                class_selection=_selection(include, exclude),
            )
            return ok(report=self._scrub(plain(wire.export_compatibility(report))))

        return self._try(act)

    def quality_dataset(self) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            report = QualityService(ws).assess_dataset(self.world.dataset_id)
            return ok(report=self._scrub(plain(wire.quality_report(report))))

        return self._try(act)

    def image_signals(self, min_short_edge: int | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            limits = ImageSignalThresholds.overriding(min_short_edge=min_short_edge)
            report = QualityService(ws).assess_image_signals(self.world.dataset_id, limits)
            return _signals(self._scrub(plain(wire.image_signal_report(report))))

        return self._try(act)

    def suspect_annotations(self, evidence: str, min_confidence: float | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            given = SuspectPredictions.model_validate(
                {"predictions": _suspect_predictions(self.world, evidence)}
            )
            limits = SuspicionThresholds.overriding(min_confidence=min_confidence)
            report = QualityService(ws).assess_suspect_annotations(
                self.world.dataset_id, given, limits
            )
            return ok(report=self._scrub(plain(wire.suspect_annotation_report(report))))

        return self._try(act)

    def missing_annotations(
        self, evidence: str, min_confidence: float | None, class_confidence: dict[str, float]
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            given = MissingEvidence.model_validate(_missing_evidence(self.world, evidence))
            limits = MissingThresholds.overriding(
                min_confidence=min_confidence, class_confidence=class_confidence
            )
            report = QualityService(ws).assess_missing_annotations(
                self.world.dataset_id, given, limits
            )
            return ok(report=self._scrub(plain(wire.missing_annotation_report(report))))

        return self._try(act)

    def review_queue(self, evidence: str, size: int | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            given = ReviewEvidence.model_validate(_review_evidence(self.world, evidence))
            parameters = ReviewQueueParameters.overriding(size=size)
            queue = QualityService(ws).rank_review_queue(self.world.dataset_id, given, parameters)
            return _queue(self._scrub(plain(wire.review_queue(queue))))

        return self._try(act)

    def dataset_changes(self) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = DatasetService(ws).changes(self.world.dataset_id)
            page = {
                "items": [plain(wire.dataset_change(one)) for one in found],
                "total": len(found),
            }
            return _changes_fields(page, self.names)

        return self._try(act)

    def dataset_remove_asset(self, asset: int | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            asset_id = uuid4() if asset is None else self._asset(asset)
            DatasetService(ws).remove_asset(self.world.dataset_id, asset_id)
            return ok()

        answer = self._try(act)
        return answer if "refused" in answer else _trunk(self.world, self.names)

    def quality_release(self, format_name: str | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            exporter = (
                None if format_name is None else registry.pick(registry.exporters(), format_name)
            )
            report = QualityService(ws).assess_release(self.world.release_id, exporter=exporter)
            return ok(report=self._scrub(plain(wire.quality_report(report))))

        return self._try(act)

    def export(
        self,
        format_name: str,
        *,
        allow_lossy: bool,
        include: Sequence[str] = (),
        exclude: Sequence[str] = (),
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            dest = self._dest()
            result = ReleaseService(ws).export(
                self.world.release_id,
                registry.pick(registry.exporters(), format_name),
                dest,
                allow_lossy=allow_lossy,
                class_selection=_selection(include, exclude),
            )
            document = plain(wire.export_result(result))
            return _export_fields(document, tree_hashes(dest))

        return self._try(act)

    def cancel_job(self, which: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            target = uuid4() if which == "unknown" else self.world.queued_job
            job = ws.job_queue.request_cancel(target)
            return ok(state=job.state.value, cancel_requested=job.cancel_requested)

        return self._try(act)

    def cancel_pre_label(self, which: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            target = uuid4() if which == "unknown" else self.world.job_id
            run = JobService(ws).cancel_pre_label(target)
            assert run is not None
            return ok(state=run.state.value)

        return self._try(act)

    def abandon_pre_label(self, owner: str) -> Outcome:
        assert self.world.queued_job is not None

        def act(ws: WorkspaceService) -> Outcome:
            run = JobService(ws).abandon_pre_label_run(
                self.world.job_id, run_id=self.world.queued_job, owner=owner, confirm=True
            )
            return ok(state=run.state.value, error_code=run.error_code, owner=run.owner)

        return self._try(act)

    def ingest(
        self, folder: str, *, project: str, batch_name: str | None, batch: str | None = None
    ) -> Outcome:
        directory = write_folder(self.scratch / "drop", folder)

        def act(ws: WorkspaceService) -> Outcome:
            project_id = uuid4() if project == "unknown" else self.world.project_id
            source = SourceService(ws).register_images(project_id, directory)
            run = IngestService(ws).ingest(
                source.id, batch_id=_target_batch(self.world, batch), batch_name=batch_name
            )
            return _ingest_fields(
                self.world,
                processed=run.read + run.failed,
                failures=[plain(wire.ingest_failure(f)) for f in run.failures],
                batch_id=None if run.batch_id is None else str(run.batch_id),
                group_label=run.group_label,
            )

        return self._try(act)

    def ingest_video(self, *, decoder: str, options: dict[str, Any]) -> Outcome:
        clip = _clip(self.scratch, decoder)

        def act(ws: WorkspaceService) -> Outcome:
            result = VideoIngestService(ws, default_decoder()).ingest(
                self.world.project_id,
                clip,
                **_sdk_selection(options),
                start_seconds=options.get("start_seconds"),
                end_seconds=options.get("end_seconds"),
                scale_percent=options.get("scale", 100),
                batch_name=options.get("batch_name"),
            )
            return _video_fields(self.world, plain(wire.video_ingest(result)))

        with _decoder(decoder):
            return self._try(act)

    def import_dataset(self, source: str, *, lossy: bool, consent: list[str]) -> Outcome:
        directory = write_coco_source(self.scratch / "dataset", lossy=lossy)

        def act(ws: WorkspaceService) -> Outcome:
            run = ImportService(ws).commit(
                self.world.project_id,
                registry.pick_importer(registry.importers(), source),
                directory,
                consent=_consent(consent),
            )
            return _import_fields(plain(wire.import_run(run)), self.names)

        return self._try(act)


class Rest(Surface):
    name = "rest"

    def __init__(self, world: World, scratch: Path, client: TestClient) -> None:
        super().__init__(world, scratch)
        self.client = client

    def _answer(self, response: Any, expected: int) -> Outcome | dict[str, Any]:
        if response.status_code == expected:
            return response.json() if response.content else {}
        assert response.status_code >= 400, response.text
        return _envelope(response.json(), self.names)

    def _fold(self, answer: Any, shape: Callable[[Any], Outcome]) -> Outcome:
        return answer if "ok" in answer or "refused" in answer else shape(answer)

    def schema_create(self, classes: list[dict[str, Any]], *, allow_destructive: bool) -> Outcome:
        response = self.client.post(
            f"/projects/{self.world.project_id}/schema/versions",
            params={"allow_destructive": allow_destructive},
            json={"classes": classes},
        )
        return self._fold(self._answer(response, 201), _schema_fields)

    def batch_create(self, name: str, *, project: str, assets: list[int | None]) -> Outcome:
        project_id = uuid4() if project == "unknown" else self.world.project_id
        response = self.client.post(
            f"/projects/{project_id}/batches",
            json={
                "name": name,
                "asset_ids": [str(uuid4() if i is None else self._asset(i)) for i in assets],
            },
        )
        return self._fold(self._answer(response, 201), _batch_fields)

    def _membership(self, response: Any) -> Outcome:
        return self._fold(
            self._answer(response, 200),
            lambda body: _membership_fields(
                {**body["batch"], "changed": body["changed"]}, self.names
            ),
        )

    def batch_delete(self, target: str, *, confirm: bool) -> Outcome:
        response = self.client.delete(
            f"/batches/{self._batch(target)}", params={"confirm": confirm}
        )
        return self._fold(self._answer(response, 204), lambda _: ok(deleted=True))

    def batch_deletion(self, target: str) -> Outcome:
        response = self.client.get(f"/batches/{self._batch(target)}/deletion")
        return self._fold(self._answer(response, 200), _deletion_fields)

    def batch_add_assets(self, target: str, assets: list[int | None]) -> Outcome:
        response = self.client.post(
            f"/batches/{self._batch(target)}/assets",
            json={"asset_ids": [str(one) for one in self._ids(assets)]},
        )
        return self._membership(response)

    def batch_remove_assets(self, target: str, assets: list[int | None]) -> Outcome:
        response = self.client.delete(
            f"/batches/{self._batch(target)}/assets",
            params={"id": [str(one) for one in self._ids(assets)]},
        )
        return self._membership(response)

    def job_assign(self, assignee: str | None) -> Outcome:
        response = self.client.put(
            f"/jobs/{self.world.job_id}/assignee", json={"assignee": assignee}
        )
        return self._fold(self._answer(response, 200), lambda body: ok(assignee=body["assignee"]))

    def annotation_add(self, items: list[dict[str, Any]]) -> Outcome:
        response = self.client.post(
            f"/jobs/{self.world.job_id}/annotations",
            json=[
                {
                    "asset_id": str(self._asset(item["asset"])),
                    "label_class": item["label_class"],
                    "geometry": item["geometry"],
                    "attributes": item["attributes"],
                    "provenance": "human",
                }
                for item in items
            ],
        )
        return self._fold(
            self._answer(response, 201), lambda body: _annotation_fields(body["items"], self.names)
        )

    def confirm_pre_labeled(self, min_confidence: float | None) -> Outcome:
        response = self.client.post(
            f"/jobs/{self.world.job_id}/confirm-pre-labeled",
            json={"min_confidence": min_confidence},
        )
        return self._fold(
            self._answer(response, 200), lambda body: _confirmation_fields(body, self.names)
        )

    def release_publish(self, tag: str, exclude_estimated_depth: bool = False) -> Outcome:
        body: dict[str, Any] = {"tag": tag}
        if exclude_estimated_depth:
            body["exclude_estimated_depth"] = True
        response = self.client.post(f"/datasets/{self.world.dataset_id}/releases", json=body)
        return self._fold(self._answer(response, 201), _release_fields)

    def export_check(
        self, format_name: str, *, include: Sequence[str] = (), exclude: Sequence[str] = ()
    ) -> Outcome:
        response = self.client.get(
            f"/releases/{self.world.release_id}/export-compatibility",
            params={
                "format": format_name,
                "include_class": list(include),
                "exclude_class": list(exclude),
            },
        )
        return self._fold(self._answer(response, 200), lambda body: ok(report=self._scrub(body)))

    def quality_dataset(self) -> Outcome:
        response = self.client.get(f"/datasets/{self.world.dataset_id}/quality")
        return self._fold(self._answer(response, 200), lambda body: ok(report=self._scrub(body)))

    def image_signals(self, min_short_edge: int | None) -> Outcome:
        params = {} if min_short_edge is None else {"min_short_edge": min_short_edge}
        response = self.client.get(
            f"/datasets/{self.world.dataset_id}/image-signals", params=params
        )
        return self._fold(self._answer(response, 200), lambda body: _signals(self._scrub(body)))

    def suspect_annotations(self, evidence: str, min_confidence: float | None) -> Outcome:
        params = {} if min_confidence is None else {"min_confidence": min_confidence}
        response = self.client.post(
            f"/datasets/{self.world.dataset_id}/suspect-annotations",
            params=params,
            json={"predictions": _suspect_predictions(self.world, evidence)},
        )
        return self._fold(self._answer(response, 200), lambda body: ok(report=self._scrub(body)))

    def review_queue(self, evidence: str, size: int | None) -> Outcome:
        response = self.client.post(
            f"/datasets/{self.world.dataset_id}/review-queue",
            params={} if size is None else {"size": size},
            json=_review_evidence(self.world, evidence),
        )
        return self._fold(self._answer(response, 200), lambda body: _queue(self._scrub(body)))

    def dataset_changes(self) -> Outcome:
        response = self.client.get(f"/datasets/{self.world.dataset_id}/changes")
        return self._fold(
            self._answer(response, 200), lambda body: _changes_fields(body, self.names)
        )

    def dataset_remove_asset(self, asset: int | None) -> Outcome:
        asset_id = uuid4() if asset is None else self._asset(asset)
        response = self.client.delete(f"/datasets/{self.world.dataset_id}/assets/{asset_id}")
        return self._fold(self._answer(response, 204), lambda _: _trunk(self.world, self.names))

    def quality_release(self, format_name: str | None) -> Outcome:
        response = self.client.get(
            f"/releases/{self.world.release_id}/quality",
            params={} if format_name is None else {"format": format_name},
        )
        return self._fold(self._answer(response, 200), lambda body: ok(report=self._scrub(body)))

    def export(
        self,
        format_name: str,
        *,
        allow_lossy: bool,
        include: Sequence[str] = (),
        exclude: Sequence[str] = (),
    ) -> Outcome:
        queued = self.client.post(
            f"/releases/{self.world.release_id}/export",
            params={
                "format": format_name,
                "allow_lossy": allow_lossy,
                "include_class": list(include),
                "exclude_class": list(exclude),
            },
        )
        answer = self._answer(queued, 202)
        if "refused" in answer:
            return answer
        job = self.client.get(f"/background-jobs/{answer['id']}").json()
        assert job["state"] == "succeeded", job
        archive = self.client.get(f"/background-jobs/{answer['id']}/artifact")
        dest = self._dest()
        zipfile.ZipFile(io.BytesIO(archive.content)).extractall(dest)
        return _export_fields(job["result"], tree_hashes(dest))

    def cancel_job(self, which: str) -> Outcome:
        target = uuid4() if which == "unknown" else self.world.queued_job
        response = self.client.post(f"/background-jobs/{target}/cancel")
        return self._fold(
            self._answer(response, 200),
            lambda body: ok(state=body["state"], cancel_requested=body["cancel_requested"]),
        )

    def cancel_pre_label(self, which: str) -> Outcome:
        target = uuid4() if which == "unknown" else self.world.job_id
        found = self._answer(self.client.get(f"/jobs/{target}"), 200)
        if "refused" in found:
            return found
        run = found["pre_label_run"]["job_id"]
        self._answer(self.client.post(f"/background-jobs/{run}/cancel"), 200)
        return self._fold(
            self._answer(self.client.get(f"/jobs/{target}"), 200),
            lambda body: ok(state=body["pre_label_run"]["state"]),
        )

    def abandon_pre_label(self, owner: str) -> Outcome:
        response = self.client.post(
            f"/jobs/{self.world.job_id}/pre-label/abandon",
            params={"confirm": True},
            json={"run_id": str(self.world.queued_job), "owner": owner},
        )
        return self._fold(self._answer(response, 200), _abandoned_fields)

    def ingest(
        self, folder: str, *, project: str, batch_name: str | None, batch: str | None = None
    ) -> Outcome:
        directory = write_folder(self.scratch / "drop", folder)
        project_id = uuid4() if project == "unknown" else self.world.project_id
        parts = [
            ("files", (path.name, path.read_bytes(), "application/octet-stream"))
            for path in sorted(directory.iterdir())
        ]
        source = self._answer(
            self.client.post(f"/projects/{project_id}/sources/images", files=parts), 201
        )
        if "refused" in source:
            return source
        launched = self._answer(
            self.client.post(
                f"/sources/{source['id']}/ingest-jobs",
                json={
                    **({} if batch_name is None else {"batch_name": batch_name}),
                    **(
                        {} if batch is None else {"batch_id": str(_target_batch(self.world, batch))}
                    ),
                },
            ),
            202,
        )
        if "refused" in launched:
            return launched
        job = self.client.get(f"/ingest-jobs/{launched['id']}").json()
        assert job["state"] == "completed", job
        return _ingest_fields(
            self.world,
            processed=job["processed"],
            failures=job["failures"],
            batch_id=job["batch_id"],
            group_label=job["group_label"],
        )

    def ingest_video(self, *, decoder: str, options: dict[str, Any]) -> Outcome:
        clip = _clip(self.scratch, decoder)
        with _decoder(decoder):
            launched = self._answer(
                self.client.post(
                    f"/projects/{self.world.project_id}/video-ingests",
                    files={"file": (clip.name, clip.read_bytes(), "video/mp4")},
                    data={
                        key: json.dumps(value) if key == "ranges" else str(value)
                        for key, value in options.items()
                    },
                ),
                202,
            )
        if "refused" in launched:
            return launched
        job = self.client.get(f"/background-jobs/{launched['id']}").json()
        assert job["state"] == "succeeded", job
        return _video_fields(self.world, job["result"])


class Cli(Surface):
    name = "cli"

    def _run(self, *argv: str) -> tuple[int, Any]:
        result = cli_run(self.world.root, *argv, "--json")
        return result.exit_code, json.loads(result.stdout)

    def _fold(self, code: int, body: Any, shape: Callable[[Any], Outcome]) -> Outcome:
        if code == 0:
            return shape(body)
        assert code == 1 and "error" in body, (code, body)
        return _envelope(body, self.names)

    def batch_create(self, name: str, *, project: str, assets: list[int | None]) -> Outcome:
        flags = [f"--asset={one}" for one in self._ids(assets)]
        code, body = self._run(
            "batch",
            "create",
            "--project",
            "no-such-project" if project == "unknown" else PROJECT,
            "--name",
            name,
            *flags,
        )
        return self._fold(code, body, _batch_fields)

    def batch_delete(self, target: str, *, confirm: bool) -> Outcome:
        code, body = self._run(
            "batch", "delete", str(self._batch(target)), *(["--yes"] if confirm else [])
        )
        return self._fold(code, body, lambda _: ok(deleted=True))

    def batch_deletion(self, target: str) -> Outcome:
        """The refusal without `--yes` is where the CLI states the numbers under `--json`."""
        code, body = self._run("batch", "delete", str(self._batch(target)))
        assert code == 1, body
        return _deletion_refusal(body, self.names)

    def batch_add_assets(self, target: str, assets: list[int | None]) -> Outcome:
        return self._membership("add-assets", target, assets)

    def batch_remove_assets(self, target: str, assets: list[int | None]) -> Outcome:
        return self._membership("remove-assets", target, assets)

    def _membership(self, command: str, target: str, assets: list[int | None]) -> Outcome:
        flags = [f"--asset={one}" for one in self._ids(assets)]
        code, body = self._run("batch", command, str(self._batch(target)), *flags)
        return self._fold(code, body, lambda found: _membership_fields(found, self.names))

    def job_assign(self, assignee: str | None) -> Outcome:
        who = ["--clear"] if assignee is None else [f"--assignee={assignee}"]
        code, body = self._run("job", "assign", str(self.world.job_id), *who)
        return self._fold(code, body, lambda found: ok(assignee=found["assignee"]))

    def schema_create(self, classes: list[dict[str, Any]], *, allow_destructive: bool) -> Outcome:
        document = self.scratch / "schema.json"
        document.write_text(json.dumps({"classes": classes}), encoding="utf-8")
        argv = ["schema", "apply", str(document), "--project", PROJECT]
        code, body = self._run(*argv, *(["--allow-destructive"] if allow_destructive else []))
        return self._fold(code, body, _schema_fields)

    def confirm_pre_labeled(self, min_confidence: float | None) -> Outcome:
        threshold = [] if min_confidence is None else ["--min-confidence", str(min_confidence)]
        code, body = self._run("job", "confirm-pre-labeled", str(self.world.job_id), *threshold)
        return self._fold(code, body, lambda found: _confirmation_fields(found, self.names))

    def cancel_pre_label(self, which: str) -> Outcome:
        target = uuid4() if which == "unknown" else self.world.job_id
        code, body = self._run("job", "cancel-pre-label", str(target))
        return self._fold(code, body, lambda found: ok(state=found["pre_label_run"]["state"]))

    def abandon_pre_label(self, owner: str) -> Outcome:
        code, body = self._run(
            "job",
            "abandon-pre-label",
            str(self.world.job_id),
            "--run",
            str(self.world.queued_job),
            "--owner",
            owner,
            "--yes",
        )
        return self._fold(code, body, _abandoned_fields)

    def annotation_add(self, items: list[dict[str, Any]]) -> Outcome:
        document = self.scratch / "annotations.json"
        document.write_text(
            json.dumps(
                [
                    {
                        "asset_id": str(self._asset(item["asset"])),
                        "label_class": item["label_class"],
                        "geometry": item["geometry"],
                        "attributes": item["attributes"],
                        "provenance": "human",
                    }
                    for item in items
                ]
            ),
            encoding="utf-8",
        )
        code, body = self._run("annotation", "add", str(self.world.job_id), str(document))
        return self._fold(code, body, lambda found: _annotation_fields(found["items"], self.names))

    def release_publish(self, tag: str, exclude_estimated_depth: bool = False) -> Outcome:
        code, body = self._run(
            "release",
            "publish",
            "--tag",
            tag,
            "--project",
            PROJECT,
            *(["--exclude-estimated-depth"] if exclude_estimated_depth else []),
        )
        return self._fold(code, body, _release_fields)

    def export_check(
        self, format_name: str, *, include: Sequence[str] = (), exclude: Sequence[str] = ()
    ) -> Outcome:
        code, body = self._run(
            "export",
            "--project",
            PROJECT,
            "--release",
            TAG,
            "--format",
            format_name,
            "--check",
            *_class_flags(include, exclude),
        )
        if code == 1 and "error" not in body:
            return ok(report=self._scrub(body))
        return self._fold(code, body, lambda document: ok(report=self._scrub(document)))

    def quality_dataset(self) -> Outcome:
        code, body = self._run("dataset", "quality", "--project", PROJECT)
        return self._fold(code, body, lambda document: ok(report=self._scrub(document)))

    def image_signals(self, min_short_edge: int | None) -> Outcome:
        extra = () if min_short_edge is None else ("--min-short-edge", str(min_short_edge))
        code, body = self._run("dataset", "image-signals", "--project", PROJECT, *extra)
        return self._fold(code, body, lambda document: _signals(self._scrub(document)))

    def suspect_annotations(self, evidence: str, min_confidence: float | None) -> Outcome:
        document = self.scratch / "predictions.json"
        document.write_text(json.dumps({"predictions": _suspect_predictions(self.world, evidence)}))
        extra = () if min_confidence is None else ("--min-confidence", str(min_confidence))
        code, body = self._run(
            "dataset",
            "suspect-annotations",
            "--project",
            PROJECT,
            "--predictions",
            str(document),
            *extra,
        )
        return self._fold(code, body, lambda found: ok(report=self._scrub(found)))

    def missing_annotations(
        self, evidence: str, min_confidence: float | None, class_confidence: dict[str, float]
    ) -> Outcome:
        document = self.scratch / "evidence.json"
        document.write_text(json.dumps(_missing_evidence(self.world, evidence)))
        extra = [] if min_confidence is None else ["--min-confidence", str(min_confidence)]
        for name, value in class_confidence.items():
            extra += ["--class-confidence", f"{name}={value}"]
        code, body = self._run(
            "dataset",
            "missing-annotations",
            "--project",
            PROJECT,
            "--predictions",
            str(document),
            *extra,
        )
        return self._fold(code, body, lambda found: ok(report=self._scrub(found)))

    def review_queue(self, evidence: str, size: int | None) -> Outcome:
        document = self.scratch / "queue.json"
        given = _review_evidence(self.world, evidence)
        reopen = given.pop("reopen")
        document.write_text(json.dumps(given))
        extra = [] if size is None else ["--size", str(size)]
        for key in reopen:
            extra += ["--reopen", key]
        code, body = self._run(
            "dataset", "review-queue", "--project", PROJECT, "--evidence", str(document), *extra
        )
        return self._fold(code, body, lambda found: _queue(self._scrub(found)))

    def dataset_changes(self) -> Outcome:
        code, body = self._run("dataset", "changes", "--project", PROJECT)
        return self._fold(code, body, lambda document: _changes_fields(document, self.names))

    def dataset_remove_asset(self, asset: int | None) -> Outcome:
        asset_id = uuid4() if asset is None else self._asset(asset)
        code, body = self._run("dataset", "remove-asset", str(asset_id), "--project", PROJECT)
        if code == 0:
            assert body["removed"] is (asset is not None), body
        return self._fold(code, body, lambda _: _trunk(self.world, self.names))

    def quality_release(self, format_name: str | None) -> Outcome:
        argv = ["release", "quality", TAG, "--project", PROJECT]
        code, body = self._run(*argv, *([] if format_name is None else ["--format", format_name]))
        return self._fold(code, body, lambda document: ok(report=self._scrub(document)))

    def export(
        self,
        format_name: str,
        *,
        allow_lossy: bool,
        include: Sequence[str] = (),
        exclude: Sequence[str] = (),
    ) -> Outcome:
        dest = self._dest()
        argv = ["export", "--project", PROJECT, "--release", TAG, "--format", format_name]
        code, body = self._run(
            *argv,
            "--out",
            str(dest),
            *(["--allow-lossy"] if allow_lossy else []),
            *_class_flags(include, exclude),
        )
        return self._fold(code, body, lambda document: _export_fields(document, tree_hashes(dest)))

    def ingest(
        self, folder: str, *, project: str, batch_name: str | None, batch: str | None = None
    ) -> Outcome:
        directory = write_folder(self.scratch / "drop", folder)
        argv = [
            "ingest",
            str(directory),
            "--project",
            "no-such-project" if project == "unknown" else PROJECT,
        ]
        target = _target_batch(self.world, batch)
        code, body = self._run(
            *argv,
            *([] if batch_name is None else ["--batch-name", batch_name]),
            *([] if target is None else ["--batch-id", str(target)]),
        )
        return self._fold(
            code,
            body,
            lambda document: _ingest_fields(
                self.world,
                processed=document["created"] + document["deduplicated"] + document["failed"],
                failures=document["failures"],
                batch_id=document["batch_id"],
                group_label=document["group_label"],
            ),
        )

    def import_dataset(self, source: str, *, lossy: bool, consent: list[str]) -> Outcome:
        directory = write_coco_source(self.scratch / "dataset", lossy=lossy)
        flags = [arg for kind in consent for arg in ("--consent-lossy", kind)]
        code, body = self._run("import", source, str(directory), "--project", PROJECT, *flags)
        return self._fold(code, body, lambda document: _import_fields(document, self.names))

    def ingest_video(self, *, decoder: str, options: dict[str, Any]) -> Outcome:
        clip = _clip(self.scratch, decoder)
        flags = {
            "fps": "--fps",
            "start_seconds": "--start-seconds",
            "end_seconds": "--end-seconds",
            "scale": "--scale",
            "batch_name": "--batch-name",
            "sample_count": "--count",
        }
        argv = [
            arg
            for key, value in options.items()
            for arg in (
                [arg for r in value for arg in ("--range", _range_flag(r))]
                if key == "ranges"
                else (flags[key], str(value))
            )
        ]
        with _decoder(decoder):
            code, body = self._run("ingest", str(clip), "--project", PROJECT, *argv)
        return self._fold(code, body, lambda document: _video_fields(self.world, document))


class Mcp(Surface):
    name = "mcp"

    def __init__(self, world: World, scratch: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        super().__init__(world, scratch)
        monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))

    def _fold(
        self,
        tool: str,
        shape: Callable[[Any], Outcome],
        *,
        destructive: bool = False,
        **arguments: Any,
    ) -> Outcome:
        result = (mcp_call_destructive if destructive else mcp_call)(tool, **arguments)
        assert not result.is_error, result.content
        body = result.structured_content
        assert body is not None
        if "error" in body:
            return _envelope(body, self.names)
        return shape(body)

    def schema_create(self, classes: list[dict[str, Any]], *, allow_destructive: bool) -> Outcome:
        return self._fold(
            "create_schema_version",
            _schema_fields,
            project=PROJECT,
            classes=classes,
            allow_destructive=allow_destructive,
        )

    def batch_create(self, name: str, *, project: str, assets: list[int | None]) -> Outcome:
        return self._fold(
            "create_batch",
            _batch_fields,
            project="no-such-project" if project == "unknown" else PROJECT,
            name=name,
            asset_ids=[str(uuid4() if i is None else self._asset(i)) for i in assets],
        )

    def batch_delete(self, target: str, *, confirm: bool) -> Outcome:
        return self._fold(
            "delete_batch",
            lambda _: ok(deleted=True),
            destructive=True,
            batch_id=str(self._batch(target)),
            confirm=confirm,
        )

    def batch_deletion(self, target: str) -> Outcome:
        """The refusal without `confirm` is where MCP states the numbers."""
        result = mcp_call_destructive("delete_batch", batch_id=str(self._batch(target)))
        assert result.structured_content is not None
        return _deletion_refusal(result.structured_content, self.names)

    def batch_add_assets(self, target: str, assets: list[int | None]) -> Outcome:
        return self._fold(
            "add_batch_assets",
            lambda body: _membership_fields(body, self.names),
            batch_id=str(self._batch(target)),
            asset_ids=[str(one) for one in self._ids(assets)],
        )

    def batch_remove_assets(self, target: str, assets: list[int | None]) -> Outcome:
        return self._fold(
            "remove_batch_assets",
            lambda body: _membership_fields(body, self.names),
            batch_id=str(self._batch(target)),
            asset_ids=[str(one) for one in self._ids(assets)],
        )

    def annotation_add(self, items: list[dict[str, Any]]) -> Outcome:
        return self._fold(
            "add_annotations",
            lambda body: _annotation_fields(body["items"], self.names),
            job_id=str(self.world.job_id),
            annotations=[
                {
                    "asset_id": str(self._asset(item["asset"])),
                    "label_class": item["label_class"],
                    "geometry": item["geometry"],
                    "attributes": item["attributes"],
                    "provenance": "human",
                }
                for item in items
            ],
        )

    def cancel_pre_label(self, which: str) -> Outcome:
        return self._fold(
            "cancel_pre_label",
            lambda found: ok(state=found["pre_label_run"]["state"]),
            job_id=str(uuid4() if which == "unknown" else self.world.job_id),
        )

    def confirm_pre_labeled(self, min_confidence: float | None) -> Outcome:
        return self._fold(
            "confirm_pre_labeled",
            lambda found: _confirmation_fields(found, self.names),
            job_id=str(self.world.job_id),
            min_confidence=min_confidence,
        )

    def release_publish(self, tag: str, exclude_estimated_depth: bool = False) -> Outcome:
        return self._fold(
            "publish_release",
            _release_fields,
            project=PROJECT,
            tag=tag,
            exclude_estimated_depth=exclude_estimated_depth,
        )

    def export_check(
        self, format_name: str, *, include: Sequence[str] = (), exclude: Sequence[str] = ()
    ) -> Outcome:
        return self._fold(
            "check_export",
            lambda body: ok(report=self._scrub(body)),
            project=PROJECT,
            tag=TAG,
            format=format_name,
            **_class_arguments(include, exclude),
        )

    def quality_dataset(self) -> Outcome:
        return self._fold(
            "get_quality_report",
            lambda body: ok(report=self._scrub(body)),
            project=PROJECT,
        )

    def image_signals(self, min_short_edge: int | None) -> Outcome:
        extra = {} if min_short_edge is None else {"min_short_edge": min_short_edge}
        return self._fold(
            "get_image_signals",
            lambda body: _signals(self._scrub(body)),
            project=PROJECT,
            **extra,
        )

    def suspect_annotations(self, evidence: str, min_confidence: float | None) -> Outcome:
        extra = {} if min_confidence is None else {"min_confidence": min_confidence}
        return self._fold(
            "get_suspect_annotations",
            lambda body: ok(report=self._scrub(body)),
            project=PROJECT,
            predictions=_suspect_predictions(self.world, evidence),
            **extra,
        )

    def missing_annotations(
        self, evidence: str, min_confidence: float | None, class_confidence: dict[str, float]
    ) -> Outcome:
        extra: dict[str, Any] = {} if min_confidence is None else {"min_confidence": min_confidence}
        if class_confidence:
            extra["class_confidence"] = class_confidence
        return self._fold(
            "get_missing_annotations",
            lambda body: ok(report=self._scrub(body)),
            project=PROJECT,
            **_missing_evidence(self.world, evidence),
            **extra,
        )

    def review_queue(self, evidence: str, size: int | None) -> Outcome:
        extra: dict[str, Any] = {} if size is None else {"size": size}
        return self._fold(
            "get_review_queue",
            lambda body: _queue(self._scrub(body)),
            project=PROJECT,
            **_review_evidence(self.world, evidence),
            **extra,
        )

    def dataset_changes(self) -> Outcome:
        return self._fold(
            "list_dataset_changes",
            lambda body: _changes_fields(body, self.names),
            project=PROJECT,
        )

    def quality_release(self, format_name: str | None) -> Outcome:
        extra = {} if format_name is None else {"format": format_name}
        return self._fold(
            "get_quality_report",
            lambda body: ok(report=self._scrub(body)),
            project=PROJECT,
            tag=TAG,
            **extra,
        )

    def export(
        self,
        format_name: str,
        *,
        allow_lossy: bool,
        include: Sequence[str] = (),
        exclude: Sequence[str] = (),
    ) -> Outcome:
        dest = self._dest()
        return self._fold(
            "export_release",
            lambda body: _export_fields(body, tree_hashes(dest)),
            project=PROJECT,
            tag=TAG,
            format=format_name,
            dest=str(dest),
            allow_lossy=allow_lossy,
            **_class_arguments(include, exclude),
        )

    def ingest(
        self, folder: str, *, project: str, batch_name: str | None, batch: str | None = None
    ) -> Outcome:
        directory = write_folder(self.scratch / "drop", folder)
        return self._fold(
            "ingest",
            lambda body: _ingest_fields(
                self.world,
                processed=body["created"] + body["deduplicated"] + body["failed"],
                failures=body["failures"],
                batch_id=body["batch_id"],
                group_label=body["group_label"],
            ),
            project="no-such-project" if project == "unknown" else PROJECT,
            path=str(directory),
            batch_name=batch_name,
            batch_id=None if batch is None else str(_target_batch(self.world, batch)),
        )

    def import_dataset(self, source: str, *, lossy: bool, consent: list[str]) -> Outcome:
        directory = write_coco_source(self.scratch / "dataset", lossy=lossy)
        return self._fold(
            "import_dataset",
            lambda body: _import_fields(body, self.names),
            project=PROJECT,
            format=source,
            path=str(directory),
            consent_lossy=consent,
        )

    def ingest_video(self, *, decoder: str, options: dict[str, Any]) -> Outcome:
        clip = _clip(self.scratch, decoder)
        with _decoder(decoder):
            return self._fold(
                "ingest",
                lambda body: _video_fields(self.world, body),
                project=PROJECT,
                path=str(clip),
                **options,
            )


@contextmanager
def rest_client(world: World, dispatcher: ManualDispatcher) -> Iterator[TestClient]:
    workspace = WorkspaceService.open(world.root)
    try:
        secret = TokenService(workspace).create("parity").secret
    finally:
        workspace.close()
    with TestClient(
        served_app(world.root, dispatcher=dispatcher),
        headers={"Authorization": f"Bearer {secret}"},
    ) as client:
        yield client
