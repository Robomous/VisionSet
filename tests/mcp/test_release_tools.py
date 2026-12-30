"""Publishing, verifying and exporting — plus ``dataset_stats`` and ``list_formats``."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
from tests.mcp._flow import (
    BBOX,
    SCHEMA_CLASSES,
    call,
    error,
    open_batch,
    payload,
    schema,
)

from visionset.formats._targets import self_target
from visionset.kernel.domain import GeometryType
from visionset.kernel.ports import ContentReader, Exporter
from visionset.kernel.services import EXPORT_REPORT_FILENAME

#: A polygon class, for the release a polygon-only probe writes part of.
LANE: dict[str, Any] = {"name": "lane", "geometries": ["polygon"]}


def promoted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, count: int = 2, lane: bool = False
) -> str:
    """A project whose dataset holds `count` annotated assets. Returns the project.

    With ``lane``, the first asset also carries a ``lane`` polygon.
    """
    classes = [*SCHEMA_CLASSES, LANE] if lane else None
    named, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=count, classes=classes)
    items = payload(call("next_pending_assets", job_id=job_id, count=count))["items"]
    for index, asset in enumerate(items):
        annotations: list[dict[str, Any]] = [
            {
                "asset_id": asset["id"],
                "label_class": "sign",
                "geometry": BBOX,
                "provenance": "model",
                "model_ref": "probe@1",
            }
        ]
        if lane and index == 0:
            annotations.append(
                {
                    "asset_id": asset["id"],
                    "label_class": "lane",
                    "geometry": {"type": "polygon", "points": [[0, 0], [8, 0], [8, 8]]},
                    "provenance": "human",
                }
            )
        payload(call("add_annotations", job_id=job_id, annotations=annotations))
    payload(call("complete_job", job_id=job_id))
    payload(call("complete_batch", batch_id=batch_id))
    payload(call("promote_batch", batch_id=batch_id))
    return named


def test_a_split_recipe_is_stored_and_an_invalid_one_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)

    def publish(tag: str, **recipe: Any) -> Any:
        return call("publish_release", project=named, tag=tag, split=recipe)

    plain: dict[str, Any] = {"train": 0.7, "val": 0.15, "test": 0.15}
    assert payload(publish("v1.0", **plain, seed=42))["split"] == {
        **plain,
        "seed": 42,
        "group_by": None,
        "block_size": None,
    }
    assert payload(publish("v2.0", **plain, group_by="group_label"))["split"] == {
        **plain,
        "seed": 0,
        "group_by": "group_label",
        "block_size": None,
    }
    assert publish("v3.0", train=0.5, val=0.2, test=0.2).is_error
    assert publish("v3.0", **plain, group_by="scene").is_error
    assert publish("v3.0", **plain, group_by="sequence").is_error
    refusal = error(publish("v3.0", **plain, group_by="sequence", block_size=5))
    assert refusal["code"] == "SEQUENCE_SPLIT_REFUSED"


def test_publishing_refuses_content_the_active_schema_no_longer_describes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    car = {"name": "car", "geometries": ["bbox"]}
    named, batch_id, job_id = open_batch(
        monkeypatch, tmp_path, count=1, classes=[*SCHEMA_CLASSES, car]
    )
    payload(
        call(
            "create_schema_version",
            project=named,
            classes=SCHEMA_CLASSES,
            allow_destructive=True,
        )
    )
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": asset_id,
                    "label_class": "car",
                    "geometry": BBOX,
                    "provenance": "model",
                    "model_ref": "probe@1",
                }
            ],
        )
    )
    payload(call("complete_job", job_id=job_id))
    payload(call("complete_batch", batch_id=batch_id))
    payload(call("promote_batch", batch_id=batch_id))

    refusal = error(call("publish_release", project=named, tag="v1.0"))

    assert refusal["retry_with"] is None
    assert (
        "reconcile the annotations or publish a schema that describes them"
        in refusal["hint"].lower()
    )


def test_the_installed_exporters_declare_what_they_can_carry() -> None:
    assert payload(call("list_formats")) == {
        "items": [
            {
                # The lane family. Every lane format is lossy — a lane file has fields for a
                # lane, and none for an annotation's attributes, confidence or id.
                # Only TuSimple degrades the geometry; the other four write the
                # vertices they were given. See `visionset/formats/lanes`.
                "name": "bdd100k-lane",
                "lossy": True,
                "geometries": ["polyline"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["bdd100k-lane"],
                "depth": None,
            },
            {
                # The one format whose content is tags: a box has a location it
                # cannot record, so nothing is reduced and everything else is
                # dropped.
                "name": "classification",
                "lossy": True,
                "geometries": ["classification_tag"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["classification"],
                "depth": None,
            },
            {
                "name": "classification-dir",
                "lossy": True,
                "geometries": ["classification_tag"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["classification-dir"],
                "depth": None,
            },
            {
                # Lossless: boxes and polygons are native, and everything
                # COCO has no field for rides in a `visionset` object.
                "name": "coco",
                "lossy": False,
                "geometries": ["bbox", "keypoints", "mask", "polygon"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["coco"],
                "depth": None,
            },
            {
                "name": "coco-panoptic",
                "lossy": True,
                "geometries": ["mask"],
                "degraded_geometries": ["polygon"],
                "modalities": ["image"],
                "targets": ["coco-panoptic"],
                "depth": None,
            },
            {
                "name": "createml",
                "lossy": True,
                "geometries": ["bbox"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["createml"],
                "depth": None,
            },
            {
                "name": "culane",
                "lossy": True,
                "geometries": ["polyline"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["culane"],
                "depth": None,
            },
            {
                "name": "curvelanes",
                "lossy": True,
                "geometries": ["polyline"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["curvelanes"],
                "depth": None,
            },
            {
                "name": "cvat-images",
                "lossy": True,
                "geometries": ["bbox", "classification_tag", "obb", "polygon", "polyline"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["cvat-images"],
                "depth": None,
            },
            {
                "name": "cvat-video",
                "lossy": True,
                "geometries": ["bbox", "obb", "polygon", "polyline"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["cvat-video"],
                "depth": None,
            },
            {
                "name": "darknet",
                "lossy": True,
                "geometries": ["bbox"],
                "degraded_geometries": ["obb", "polygon"],
                "modalities": ["image"],
                "targets": ["yolov4"],
                "depth": None,
            },
            {
                "name": "depth-tiff",
                "lossy": True,
                "geometries": [],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["depth-tiff"],
                "depth": "exact",
            },
            {
                "name": "dota",
                "lossy": True,
                "geometries": ["obb"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["dota"],
                "depth": None,
            },
            {
                "name": "dummy",
                "lossy": False,
                # What the format can carry. `dummy` declares everything,
                # which is what makes it the format that never refuses.
                "geometries": sorted(one.value for one in GeometryType),
                "degraded_geometries": [],
                "modalities": ["image", "point_cloud", "video"],
                "targets": ["dummy"],
                "depth": None,
            },
            {
                "name": "icdar2015",
                "lossy": True,
                "geometries": ["bbox", "obb", "polygon"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["icdar2015"],
                "depth": None,
            },
            {
                # Scans only: a cuboid in the canonical calibration's camera frame.
                "name": "kitti",
                "lossy": True,
                "geometries": ["cuboid_3d"],
                "degraded_geometries": [],
                "modalities": ["point_cloud"],
                "targets": ["kitti"],
                "depth": None,
            },
            {
                "name": "kitti-depth",
                "lossy": True,
                "geometries": [],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["kitti-depth"],
                "depth": "quantised",
            },
            {
                "name": "labelme",
                "lossy": True,
                "geometries": ["bbox", "polygon"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["labelme"],
                "depth": None,
            },
            {
                "name": "mot",
                "lossy": True,
                "geometries": ["bbox"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["mot"],
                "depth": None,
            },
            {
                "name": "open-images",
                "lossy": True,
                "geometries": ["bbox"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["open-images"],
                "depth": None,
            },
            {
                "name": "openlane-2d",
                "lossy": True,
                "geometries": ["polyline"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["openlane-2d"],
                "depth": None,
            },
            {
                "name": "segmentation-png",
                "lossy": True,
                "geometries": ["mask"],
                "degraded_geometries": ["polygon"],
                "modalities": ["image"],
                "targets": ["segmentation-png"],
                "depth": None,
            },
            {
                "name": "tfrecord",
                "lossy": True,
                "geometries": ["bbox"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["tfrecord"],
                "depth": None,
            },
            {
                # The one lane format that does not write the vertices it
                # was given: TuSimple's file *is* the X where a lane crosses each
                # of a fixed set of rows, so a lane is resampled rather than
                # copied. Carried, but reduced — the third export status.
                "name": "tusimple",
                "lossy": True,
                "geometries": [],
                "degraded_geometries": ["polyline"],
                "modalities": ["image"],
                "targets": ["tusimple"],
                "depth": None,
            },
            {
                # Lossy because a label row is a class index and coordinates,
                # so attributes, confidence and provenance never survive.
                "name": "ultralytics",
                "lossy": True,
                "geometries": ["bbox", "classification_tag", "keypoints", "polygon"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": [
                    "yolo11",
                    "yolo12",
                    "yolo26",
                    "yolov10",
                    "yolov3",
                    "yolov5",
                    "yolov6",
                    "yolov8",
                    "yolov9",
                ],
                "depth": None,
            },
            {
                "name": "voc",
                "lossy": True,
                "geometries": ["bbox"],
                "degraded_geometries": ["obb", "polygon"],
                "modalities": ["image"],
                "targets": ["voc"],
                "depth": None,
            },
            {
                "name": "yolo-depth",
                "lossy": True,
                "geometries": [],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["yolo-depth", "yolo26-depth"],
                "depth": "exact",
            },
            {
                "name": "yolo-obb",
                "lossy": True,
                "geometries": ["obb"],
                "degraded_geometries": [],
                "modalities": ["image"],
                "targets": ["yolo-obb", "yolo11-obb", "yolo12-obb", "yolo26-obb", "yolov8-obb"],
                "depth": None,
            },
            {
                # Detection only, so a polygon is reduced to its box.
                "name": "yolov5-yaml",
                "lossy": True,
                "geometries": ["bbox"],
                "degraded_geometries": ["obb", "polygon"],
                "modalities": ["image"],
                "targets": ["yolov7"],
                "depth": None,
            },
        ],
        "total": 29,
    }


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes anywhere")
def test_an_uncreatable_destination_is_refused_with_the_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    sealed = tmp_path / "sealed"
    sealed.mkdir(mode=0o555)
    try:
        refusal = error(
            call(
                "export_release",
                project=named,
                tag="v1.0",
                format="dummy",
                dest=str(sealed / "out"),
            )
        )
    finally:
        sealed.chmod(0o755)
    assert refusal["code"] == "EXPORT_DESTINATION_REFUSED"
    assert "Permission denied" in refusal["message"]
    assert refusal["retry_with"] is None


def test_an_export_is_addressed_by_one_installed_format_or_target(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))

    def export(name: str, **address: str) -> Any:
        return call(
            "export_release", project=named, tag="v1.0", dest=str(tmp_path / name), **address
        )

    by_format = payload(export("by-format", format="dummy"))
    assert by_format["format"] == "dummy"
    assert by_format["directory"] == str(tmp_path / "by-format")
    assert (tmp_path / "by-format").is_dir()
    # `DummyExporter` writes nothing: the count comes from walking `dest`, never from the plugin.
    assert by_format["file_count"] == 0

    by_target = payload(export("by-target", target="dummy"))
    assert (by_target["format"], by_target["target"]) == ("dummy", "dummy")
    assert by_target["compatibility"]["target"] == "dummy"
    report = tmp_path / "by-target" / EXPORT_REPORT_FILENAME
    assert json.loads(report.read_text(encoding="utf-8"))["target"] == "dummy"
    checked = payload(call("check_export", project=named, tag="v1.0", target="dummy"))
    assert (checked["format"], checked["target"]) == ("dummy", "dummy")

    for address in ({}, {"target": "dummy", "format": "dummy"}):
        for refusal in (
            error(call("check_export", project=named, tag="v1.0", **address)),
            error(export("refused", **address)),
        ):
            assert refusal["message"] == "give exactly one of target and format"
    unknown = error(export("refused", format="not-a-format"))
    assert "dummy" in unknown["message"]
    assert unknown["retry_with"] is None
    assert "yolo11" in error(export("refused", target="yolo99"))["message"]
    assert not (tmp_path / "refused").exists()


def test_the_former_yolo_name_is_refused_and_names_its_replacement(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    dest = tmp_path / "exports"

    refused = error(
        call("export_release", project=named, tag="v1.0", format="yolo", dest=str(dest))
    )

    assert refused["code"] == "EXPORT_FORMAT_NOT_FOUND"
    assert "'yolo' (renamed to 'ultralytics')" in refused["message"]
    assert not dest.exists()


def test_a_dest_that_is_a_file_relative_or_the_workspace_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    monkeypatch.chdir(tmp_path)

    def refused(dest: Path | str) -> str:
        refusal = error(
            call(
                "export_release",
                project=named,
                tag="v1.0",
                format="dummy",
                dest=str(dest),
                allow_non_empty=True,
            )
        )
        assert refusal["code"] == "EXPORT_DESTINATION_REFUSED", dest
        return str(refusal["message"])

    occupied = tmp_path / "not-a-dir"
    occupied.write_text("in the way\n")
    assert "is a file" in refused(occupied)
    for dest in ("relative/out", "~/out"):
        assert "absolute" in refused(dest)
    assert not (tmp_path / "relative").exists()
    assert not (tmp_path / "~").exists()
    root = Path(os.environ["VISIONSET_WORKSPACE"])
    for inside in (root, root / "inside", root / "exports" / "mine", Path(root.anchor)):
        refused(inside)
    assert not (root / "inside").exists()


def test_a_non_empty_dest_is_refused_with_its_retry_flag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "earlier.txt").write_text("x")
    refusal = error(
        call(
            "export_release",
            project=named,
            tag="v1.0",
            format="coco",
            dest=str(dest),
            allow_lossy=True,
        )
    )
    assert refusal["code"] == "EXPORT_DESTINATION_NOT_EMPTY"
    assert refusal["retry_with"] == "allow_non_empty"
    result = payload(
        call(
            "export_release",
            project=named,
            tag="v1.0",
            format="coco",
            dest=str(dest),
            allow_lossy=True,
            allow_non_empty=True,
        )
    )
    assert (dest / "earlier.txt").is_file()
    assert result["file_count"] >= 2


class PolygonsOnlyExporter:
    """Lossless by its own declaration, and unable to write a box.

    The pair the compatibility report exists for: `lossy` is false, so a refusal against this one is
    entirely about what the release holds. A release of boxes alone writes nothing through it and is
    refused whatever the consent; one with a polygon beside them asks for consent.
    """

    format_name = "polygons-probe"
    lossy = False

    supported_geometries = frozenset({GeometryType.POLYGON})
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})
    targets = self_target(format_name, supported_geometries)

    def export(
        self,
        release: Any,
        manifest: Any,
        dest: Path,
        *,
        content: ContentReader,
    ) -> None:
        dest.mkdir(parents=True, exist_ok=True)


def _only(monkeypatch: pytest.MonkeyPatch, plugin: Exporter) -> None:
    from visionset.formats import registry

    monkeypatch.setattr(registry, "exporters", lambda: {plugin.format_name: plugin})


def test_an_export_writing_none_of_the_labels_is_refused_with_or_without_consent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    _only(monkeypatch, PolygonsOnlyExporter())
    dest = tmp_path / "polygons-out"

    for allow_lossy in (False, True):
        refusal = error(
            call(
                "export_release",
                project=named,
                tag="v1.0",
                format="polygons-probe",
                dest=str(dest),
                allow_lossy=allow_lossy,
            )
        )
        assert refusal["code"] == "EXPORT_SOURCE_UNREADABLE"
        assert "would write none of the 1 label(s)" in refusal["message"]
        assert refusal.get("retry_with") is None
    assert not dest.exists()
    report = payload(call("check_export", project=named, tag="v1.0", format="polygons-probe"))
    assert report["refusal"] == refusal["message"]
    assert report["consent_required"] is False
    assert report["compatible"] is False
    assert report["format"] == "polygons-probe"
    assert report["format_is_lossy"] is False
    assert report["excluded_annotations"] == 1
    (sign,) = [one for one in report["classes"] if one["status"] != "supported"]
    # Dropped, not degraded: this probe declares no `degraded_geometries`.
    assert sign["status"] == "dropped"
    assert sign["reason"] == "polygons-probe cannot place a bbox and drops it"


def test_a_lossless_format_that_would_drop_a_class_still_asks_for_consent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The refusal carries the report and names `check_export`, which answers the same."""
    plugin = PolygonsOnlyExporter()
    named = promoted(monkeypatch, tmp_path, count=1, lane=True)
    payload(call("publish_release", project=named, tag="v1.0"))
    _only(monkeypatch, plugin)
    dest = tmp_path / "polygons-out"

    refusal = error(
        call(
            "export_release",
            project=named,
            tag="v1.0",
            format="polygons-probe",
            dest=str(dest),
        )
    )

    assert refusal["retry_with"] == "allow_lossy"
    assert refusal["code"] == "LOSSY_EXPORT_NOT_CONSENTED"
    assert refusal["detail"]["compatibility"]["format"] == "polygons-probe"
    assert refusal["hint"] is not None
    assert "check_export" in refusal["hint"]
    assert not dest.exists()

    result = payload(
        call(
            "export_release",
            project=named,
            tag="v1.0",
            format="polygons-probe",
            dest=str(dest),
            allow_lossy=True,
        )
    )

    assert result["compatibility"]["compatible"] is False
    written = json.loads((dest / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert written == {
        **result["compatibility"],
        "preprocessing": result["preprocessing"],
        # No plan read labels, so the export writes the version it always did.
        "report_version": 3,
    }


def _open_correction(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[str, str, str]:
    """A promoted one-asset project with a started correction: project, fix job, asset."""
    named = promoted(monkeypatch, tmp_path, count=1)
    (batch,) = payload(call("list_batches", project=named))["items"]
    correction = str(
        payload(call("create_correction_batch", batch_id=batch["id"], name="fixes"))["id"]
    )
    fix_job = str(payload(call("approve_batch", batch_id=correction))["jobs"][0]["id"])
    payload(call("start_batch", batch_id=correction))
    (asset,) = payload(call("list_batch_assets", batch_id=correction))["items"]
    return named, fix_job, str(asset["id"])


def test_unreviewed_correction_work_is_refused_until_the_human_consents(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    project, fix_job, asset_id = _open_correction(monkeypatch, tmp_path)
    payload(call("publish_release", project=project, tag="untouched"))
    payload(call("set_asset_progress", job_id=fix_job, asset_id=asset_id, progress="skipped"))

    previewed = error(call("preview_split", project=project, split=THIRDS))
    refused = error(call("publish_release", project=project, tag="during"))

    assert previewed["code"] == refused["code"] == "RELEASE_HAS_UNREVIEWED_WORK"
    assert previewed["retry_with"] == refused["retry_with"] == "allow_unreviewed"
    assert "human" in refused["hint"]
    assert refused["detail"]["asset_total"] == 1
    assert refused["detail"]["batches"][0]["batch_name"] == "fixes"

    preview = payload(call("preview_split", project=project, split=THIRDS, allow_unreviewed=True))
    assert preview["unreviewed_asset_count"] == 1
    releases = payload(call("list_releases", project=project))["items"]
    assert [release["tag"] for release in releases] == ["untouched"]
    consented = payload(
        call("publish_release", project=project, tag="during", allow_unreviewed=True)
    )
    assert consented["tag"] == "during"
    assert consented["unreviewed_asset_count"] == 1


def test_a_member_emptied_in_an_open_batch_is_refused_whatever_the_consent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    project, fix_job, asset_id = _open_correction(monkeypatch, tmp_path)
    (label,) = payload(call("list_asset_annotations", job_id=fix_job, asset_id=asset_id))["items"]
    payload(call("delete_annotations", job_id=fix_job, annotation_ids=[label["id"]]))

    previewed = error(call("preview_split", project=project, split=THIRDS, allow_unreviewed=True))
    refused = error(call("publish_release", project=project, tag="during", allow_unreviewed=True))

    assert previewed["code"] == refused["code"] == "RELEASE_HAS_DELETED_LABELS"
    assert refused.get("retry_with") is None
    assert "`allow_unreviewed` does not lift" in refused["hint"]
    assert refused["detail"]["batches"][0]["asset_ids"] == [asset_id]
    assert payload(call("list_releases", project=project))["items"] == []


# --- preview_split -------------------------------------------------------------

THIRDS: dict[str, Any] = {"train": 0.5, "val": 0.25, "test": 0.25, "seed": 3}


def test_a_split_preview_stores_nothing_and_needs_no_free_tag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=4)
    blobs = tmp_path / "ws" / "blobs"

    def stored() -> list[str]:
        return sorted(str(path) for path in blobs.rglob("*") if path.is_file())

    before = stored()
    assert before
    first = preview = payload(call("preview_split", project=named, split=THIRDS))
    assert payload(call("preview_split", project=named, split=THIRDS)) == first
    assert stored() == before
    assert payload(call("list_releases", project=named))["items"] == []

    payload(call("publish_release", project=named, tag="v1.0", split=THIRDS))
    assert payload(call("preview_split", project=named, split=THIRDS)) == first
    assert len(payload(call("list_releases", project=named))["items"]) == 1
    assert set(preview) == {
        "dataset_id",
        "project_id",
        "schema_version",
        "asset_count",
        "annotation_count",
        "unreviewed_asset_count",
        "report",
        "evidence_revision",
        "token",
        "token_reason",
    }
    assert (preview["asset_count"], preview["annotation_count"]) == (4, 4)
    assert preview["unreviewed_asset_count"] == 0
    assert preview["report"]["recipe"]["seed"] == 3
    assert not {"id", "tag", "manifest_hash"} & set(preview)


def test_a_preview_answers_the_published_report_and_pages_the_members_of_a_cell(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2, lane=True)
    whole = {"train": 0.5, "val": 0.5, "test": 0.0}
    preview = payload(call("preview_split", project=named, split=whole))
    payload(call("publish_release", project=named, tag="v1.0", split=whole))
    assert payload(call("get_split_report", project=named, tag="v1.0")) == preview["report"]

    lane, sign = preview["report"]["balance"]["classes"]
    assert (lane["name"], sign["name"]) == ("lane", "sign")
    assert {fold: sign[fold] for fold in ("train", "val", "test")} == {
        "train": {"annotations": 1, "assets": 1, "prevalence": 1.0},
        "val": {"annotations": 1, "assets": 1, "prevalence": 1.0},
        "test": {"annotations": 0, "assets": 0, "prevalence": None},
    }
    assert sorted(lane[fold]["assets"] for fold in ("train", "val")) == [0, 1]
    without = "train" if lane["train"]["assets"] == 0 else "val"
    assert lane[without]["prevalence"] == 0.0
    assert preview["report"]["balance"][without]["asset_imbalance"] == {
        "ratio": None,
        "present_ratio": 1.0,
        "absent": ["lane"],
        "reason": "a declared class has no label in the fold",
    }

    def members(**arguments: Any) -> Any:
        return call(
            "list_split_preview_members", project=named, token=preview["token"], **arguments
        )

    page = payload(members(unit="annotation", label_class="lane"))
    assert (page["unit"], page["total"]) == ("annotation", 1)
    (member,) = page["items"]
    assert member["fold"] != without and member["label_class"] == "lane"
    assert member["position"] is None
    assert payload(members(fold=without, label_class="lane"))["total"] == 0
    assert payload(members(limit=1))["total"] == 2
    refusal = error(members(limit=0))
    assert refusal["code"] == "VALIDATION_ERROR"

    batch = payload(call("list_batches", project=named))["items"][0]["id"]
    correction = payload(call("create_correction_batch", batch_id=batch, name="fixes"))["id"]
    (job,) = payload(call("approve_batch", batch_id=correction, start=True))["jobs"]
    payload(
        call(
            "set_asset_progress",
            job_id=job["id"],
            asset_id=member["asset_id"],
            progress="skipped",
        )
    )
    assert error(members())["code"] == "ANALYTICS_SELECTION_STALE"


def test_a_split_preview_refuses_invalid_recipes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)
    sequence: dict[str, Any] = {"train": 0.7, "val": 0.15, "test": 0.15, "group_by": "sequence"}

    assert call(
        "preview_split", project=named, split={"train": 0.5, "val": 0.2, "test": 0.2}
    ).is_error
    assert call("preview_split", project=named, split={**sequence, "group_by": "scene"}).is_error
    assert call("preview_split", project=named, split=sequence).is_error
    refusal = error(call("preview_split", project=named, split={**sequence, "block_size": 5}))
    assert refusal["code"] == "SEQUENCE_SPLIT_REFUSED"


def test_a_dataset_with_nothing_in_it_is_neither_previewed_nor_published(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)

    previewed = error(call("preview_split", project=named, split=THIRDS))
    published = error(call("publish_release", project=named, tag="v1.0"))

    assert previewed["code"] == published["code"] == "EMPTY_RELEASE"
