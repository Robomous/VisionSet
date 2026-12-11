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

from visionset import wire
from visionset.formats._targets import self_target
from visionset.formats.matrix import format_matrix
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


def test_stats_count_both_annotations_and_the_assets_carrying_them(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)
    stats = payload(call("dataset_stats", project=named))
    assert stats["asset_count"] == 2
    assert stats["annotated_asset_count"] == 2
    assert stats["annotation_count"] == 2
    # Both totals per class, because they answer different questions.
    assert stats["classes"] == [{"label_class": "sign", "annotations": 2, "assets": 2}]


def test_a_class_nobody_used_does_not_appear_in_the_stats(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(
        call(
            "create_schema_version",
            project=named,
            # The whole contract every time: keeping `sign` exactly as it was is
            # what makes this additive. Spelling only the name and geometry would
            # drop its `occluded` attribute, which is a narrowing change and needs
            # `allow_destructive` — a good demonstration of why `create_schema_version`
            # says "a class left out is a class removed".
            classes=[*SCHEMA_CLASSES, {"name": "pedestrian", "geometries": ["bbox"]}],
        )
    )
    stats = payload(call("dataset_stats", project=named))
    # What was counted, not what could be: which classes exist is the schema's
    # answer and `get_schema` is where it is read.
    assert [c["label_class"] for c in stats["classes"]] == ["sign"]


def test_publishing_freezes_the_trunk_with_its_counts_and_hash(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)
    release = payload(call("publish_release", project=named, tag="v1.0"))
    assert release["tag"] == "v1.0"
    assert release["asset_count"] == 2
    assert release["annotation_count"] == 2
    assert release["schema_version"] == 1
    assert len(release["manifest_hash"]) == 64
    assert release["split"] is None


def test_a_split_recipe_is_stored_and_its_fractions_must_sum_to_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)
    recipe: dict[str, Any] = {"train": 0.7, "val": 0.15, "test": 0.15, "seed": 42}
    assert payload(call("publish_release", project=named, tag="v1.0", split=recipe))["split"] == {
        **recipe,
        "group_by": None,
        "block_size": None,
    }
    # `SplitRecipe`'s own model validator, reached during argument parsing because
    # the domain model is the parameter type.
    assert call(
        "publish_release",
        project=named,
        tag="v2.0",
        split={"train": 0.5, "val": 0.2, "test": 0.2},
    ).is_error


def test_a_grouped_recipe_is_stored_and_an_unknown_grouping_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)
    recipe: dict[str, Any] = {"train": 0.8, "val": 0.1, "test": 0.1, "group_by": "group_label"}
    stored = payload(call("publish_release", project=named, tag="v1.0", split=recipe))["split"]
    assert stored == {**recipe, "seed": 0, "block_size": None}
    assert call(
        "publish_release",
        project=named,
        tag="v2.0",
        split={**recipe, "group_by": "scene"},
    ).is_error


def test_a_sequence_recipe_needs_a_block_size_and_stills_are_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)
    recipe: dict[str, Any] = {"train": 0.7, "val": 0.15, "test": 0.15, "group_by": "sequence"}
    assert call("publish_release", project=named, tag="v1.0", split=recipe).is_error
    refusal = error(
        call("publish_release", project=named, tag="v1.0", split={**recipe, "block_size": 5})
    )
    assert refusal["code"] == "SEQUENCE_SPLIT_REFUSED"


def test_publishing_an_empty_dataset_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from tests.mcp._flow import ingested

    named, _ = ingested(monkeypatch, tmp_path, count=1)
    assert error(call("publish_release", project=named, tag="v1.0"))["message"]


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


def test_a_release_tag_is_case_sensitive_unlike_a_project_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The two opposite rules, both kernel reads. This is the one that is
    # case-*sensitive*, so these are two different releases.
    named = promoted(monkeypatch, tmp_path, count=2)
    payload(call("publish_release", project=named, tag="v1.0"))
    payload(call("publish_release", project=named, tag="V1.0"))
    assert {r["tag"] for r in payload(call("list_releases", project=named))["items"]} == {
        "v1.0",
        "V1.0",
    }
    assert error(call("publish_release", project=named, tag="v1.0"))["message"]


def test_an_unknown_tag_is_refused_rather_than_returning_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    assert error(call("verify_release", project=named, tag="V1.0"))["message"]


def test_verification_of_an_untouched_release_is_ok(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)
    payload(call("publish_release", project=named, tag="v1.0"))
    report = payload(call("verify_release", project=named, tag="v1.0"))
    assert report["ok"] is True
    assert report["manifest_intact"] is True
    assert report["checked"] == 2
    assert report["missing"] == report["corrupt"] == report["cache_mismatches"] == []


def test_the_split_report_matches_the_published_recipe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=4)
    payload(
        call(
            "publish_release",
            project=named,
            tag="v1.0",
            split={"train": 0.5, "val": 0.25, "test": 0.25, "seed": 3},
        )
    )
    report = payload(call("get_split_report", project=named, tag="v1.0"))
    assert report["recipe"]["seed"] == 3
    assert report["assets"] == 4
    assert sum(report[fold]["assets"] for fold in ("train", "val", "test")) == 4
    assert sum(report[fold]["annotations"]["sign"] for fold in ("train", "val", "test")) == 4
    assert report["train"]["requested"] == 0.5


def test_the_split_report_carries_warnings_with_stable_codes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)
    payload(
        call(
            "publish_release",
            project=named,
            tag="v1.0",
            split={"train": 0.8, "val": 0.1, "test": 0.1},
        )
    )
    report = payload(call("get_split_report", project=named, tag="v1.0"))
    assert [warning["code"] for warning in report["warnings"]] == [
        "too_few_units",
        "empty_fold",
        "empty_fold",
    ]


def test_a_release_without_a_recipe_has_no_split_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    assert "split recipe" in error(call("get_split_report", project=named, tag="v1.0"))["message"]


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


def test_export_writes_into_the_directory_it_was_given(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    dest = tmp_path / "exports" / "dummy"
    result = payload(
        call("export_release", project=named, tag="v1.0", format="dummy", dest=str(dest))
    )
    assert result["format"] == "dummy"
    assert result["directory"] == str(dest)
    assert dest.is_dir()
    # `DummyExporter` writes nothing, so zero is an export that ran rather than one
    # that failed — and the count comes from walking `dest`, never from the plugin.
    assert result["file_count"] == 0


def test_an_export_can_be_addressed_to_a_target(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The self-target of a format is the format, so this is the same export by another name."""
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    dest = tmp_path / "exports" / "dummy"

    result = payload(
        call("export_release", project=named, tag="v1.0", target="dummy", dest=str(dest))
    )

    assert (result["format"], result["target"]) == ("dummy", "dummy")
    assert result["compatibility"]["target"] == "dummy"
    written = json.loads((dest / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert written["target"] == "dummy"


def test_the_former_yolo_name_exports_through_ultralytics_without_a_warning(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The alias resolves to the plugin installed under its current name, and the
    result says nothing about it: the CLI is the one surface that warns."""
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    dest = tmp_path / "exports" / "yolo"

    outcome = call(
        "export_release",
        project=named,
        tag="v1.0",
        format="yolo",
        allow_lossy=True,
        dest=str(dest),
    )
    result = payload(outcome)

    assert (result["format"], result["target"]) == ("ultralytics", None)
    assert result["compatibility"]["format"] == "ultralytics"
    assert (dest / "data.yaml").is_file()
    rendered = outcome.model_dump_json().lower()
    assert "deprecat" not in rendered
    assert "warning" not in rendered


@pytest.mark.parametrize("tool", ["check_export", "export_release"])
@pytest.mark.parametrize(
    "address", [{}, {"target": "dummy", "format": "dummy"}], ids=["neither", "both"]
)
def test_target_and_format_are_one_choice(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tool: str, address: dict[str, str]
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    extra = {"dest": str(tmp_path / "out")} if tool == "export_release" else {}

    refusal = error(call(tool, project=named, tag="v1.0", **address, **extra))

    assert refusal["message"] == "give exactly one of target and format"
    assert not (tmp_path / "out").exists()


def test_an_unknown_target_names_the_ones_that_are_installed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))

    refusal = error(
        call("export_release", project=named, tag="v1.0", target="yolo99", dest=str(tmp_path))
    )

    assert "yolo11" in refusal["message"]


def test_check_export_by_target_names_the_target_on_the_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))

    report = payload(call("check_export", project=named, tag="v1.0", target="dummy"))

    assert (report["format"], report["target"]) == ("dummy", "dummy")


def test_the_format_matrix_is_the_one_the_other_surfaces_publish() -> None:
    document = payload(call("format_matrix"))

    assert document == wire.format_matrix(format_matrix())
    assert document["total"] == len(document["items"]) > 0


def test_the_catalog_is_the_one_the_other_surfaces_publish() -> None:
    document = payload(call("list_export_targets"))

    assert document["total"] == len(document["items"])
    rows = {row["name"]: row for row in document["items"]}
    assert rows["yolo11"] == {
        "name": "yolo11",
        "label": "YOLO11",
        "family": "ultralytics-yolo",
        "format": "ultralytics",
        "tasks": ["classify", "detect", "pose", "segment"],
        "geometries": ["bbox", "classification_tag", "keypoints", "polygon"],
        "hints": {
            "recommended_size": [640, 640],
            "recommended_strategy": "letterbox",
            "trainer_resizes": True,
            "augmentation_common": True,
        },
        "depth": False,
    }
    assert rows["yolov7"]["format"] == "yolov5-yaml"
    # Every installed format is reachable through the catalog.
    formats = {row["name"] for row in payload(call("list_formats"))["items"]}
    assert {row["format"] for row in rows.values()} == formats


def test_an_unknown_format_names_the_ones_that_are_installed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    refusal = error(
        call(
            "export_release",
            project=named,
            tag="v1.0",
            format="not-a-format",
            dest=str(tmp_path / "out"),
        )
    )
    assert "dummy" in refusal["message"]
    # A `KeyError` here would be outside the VisionSetError tree, so a mistyped
    # format has to arrive through `pick`.
    assert refusal["retry_with"] is None


def test_a_dest_that_is_a_file_is_refused_before_a_plugin_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    occupied = tmp_path / "not-a-dir"
    occupied.write_text("in the way\n")
    refusal = error(
        call("export_release", project=named, tag="v1.0", format="dummy", dest=str(occupied))
    )
    assert refusal["code"] == "EXPORT_DESTINATION_REFUSED"
    assert "is a file" in refusal["message"]


@pytest.mark.parametrize("dest", ["relative/out", "~/out"])
def test_a_dest_that_is_not_absolute_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, dest: str
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    monkeypatch.chdir(tmp_path)
    refusal = error(call("export_release", project=named, tag="v1.0", format="dummy", dest=dest))
    assert refusal["code"] == "EXPORT_DESTINATION_REFUSED"
    assert "absolute" in refusal["message"]
    assert not (tmp_path / "relative").exists()
    assert not (tmp_path / "~").exists()


def test_the_workspace_is_refused_as_a_dest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    root = Path(os.environ["VISIONSET_WORKSPACE"])
    for dest in (root, root / "inside", root / "exports" / "mine", Path(root.anchor)):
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


class LossyExporter:
    """An exporter that says it cannot carry everything, for the third gate word."""

    format_name = "lossy-probe"
    lossy = True

    #: The capability declaration. Everything, so this double's *subject* stays
    #: what it was — the file it writes, or the flag it sets — rather than a
    #: geometry report nobody wrote this test for.
    supported_geometries = frozenset(GeometryType)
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


def test_a_lossy_format_refuses_until_its_own_flag_is_passed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The third gate word, never merged with `confirm` or `allow_destructive`:
    # nothing is destroyed and nothing is narrowed, and what is being consented to
    # is an incomplete *copy* of something that stays intact.
    from visionset.formats import registry

    plugin = LossyExporter()
    assert isinstance(plugin, Exporter)
    monkeypatch.setattr(registry, "exporters", lambda: {plugin.format_name: plugin})

    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    dest = tmp_path / "lossy-out"
    checked = payload(call("check_export", project=named, tag="v1.0", format="lossy-probe"))
    assert checked["compatible"] is True
    assert checked["consent_required"] is True
    refusal = error(
        call("export_release", project=named, tag="v1.0", format="lossy-probe", dest=str(dest))
    )
    assert refusal["retry_with"] == "allow_lossy"
    assert not dest.exists(), "the gate is checked before anything is created"

    assert (
        payload(
            call(
                "export_release",
                project=named,
                tag="v1.0",
                format="lossy-probe",
                dest=str(dest),
                allow_lossy=True,
            )
        )["format"]
        == "lossy-probe"
    )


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


def test_check_export_reports_what_a_format_would_drop(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plugin = PolygonsOnlyExporter()
    assert isinstance(plugin, Exporter)
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))
    _only(monkeypatch, plugin)

    report = payload(call("check_export", project=named, tag="v1.0", format="polygons-probe"))

    assert report["compatible"] is False
    assert report["format"] == "polygons-probe"
    assert report["format_is_lossy"] is False
    assert report["consent_required"] is False
    assert "would write none of the 1 label(s)" in report["refusal"]
    assert report["excluded_annotations"] == 1
    (sign,) = [one for one in report["classes"] if one["status"] != "supported"]
    # Dropped, not degraded: this probe declares no `degraded_geometries`, so a
    # box it cannot write is genuinely absent from the output.
    assert sign["status"] == "dropped"
    assert sign["reason"] == "polygons-probe cannot place a bbox and drops it"


def test_a_format_that_carries_everything_reports_compatible(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1)
    payload(call("publish_release", project=named, tag="v1.0"))

    report = payload(call("check_export", project=named, tag="v1.0", format="dummy"))

    assert report["compatible"] is True
    assert (report["excluded_annotations"], report["excluded_assets"]) == (0, 0)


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


def test_an_export_carries_the_report_it_was_consented_to(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plugin = PolygonsOnlyExporter()
    named = promoted(monkeypatch, tmp_path, count=1, lane=True)
    payload(call("publish_release", project=named, tag="v1.0"))
    _only(monkeypatch, plugin)
    dest = tmp_path / "polygons-out"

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
    # …and the same document is on disk, which is what makes the answer readable
    # by whatever picks the directory up later.
    written = json.loads((dest / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert written == {
        **result["compatibility"],
        "preprocessing": result["preprocessing"],
        # No plan read labels, so the export writes the version it always did.
        "report_version": 3,
    }


def test_publishing_refuses_unreviewed_correction_work_until_the_human_consents(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": asset_id,
                    "label_class": "sign",
                    "geometry": BBOX,
                    "provenance": "human",
                }
            ],
        )
    )
    payload(call("complete_job", job_id=job_id))
    payload(call("complete_batch", batch_id=batch_id))
    payload(call("promote_batch", batch_id=batch_id))
    project = payload(call("get_batch", batch_id=batch_id))["project_id"]
    correction = str(
        payload(call("create_correction_batch", batch_id=batch_id, name="fixes"))["id"]
    )
    fix_job = str(payload(call("approve_batch", batch_id=correction))["jobs"][0]["id"])
    payload(call("start_batch", batch_id=correction))
    payload(call("publish_release", project=project, tag="untouched"))
    payload(call("set_asset_progress", job_id=fix_job, asset_id=asset_id, progress="skipped"))

    refused = error(call("publish_release", project=project, tag="during"))

    assert refused["code"] == "RELEASE_HAS_UNREVIEWED_WORK"
    assert refused["retry_with"] == "allow_unreviewed"
    assert "human" in refused["hint"]
    assert refused["detail"]["asset_total"] == 1
    assert refused["detail"]["batches"][0]["batch_name"] == "fixes"
    releases = payload(call("list_releases", project=project))["items"]
    assert [release["tag"] for release in releases] == ["untouched"]

    consented = payload(
        call("publish_release", project=project, tag="during", allow_unreviewed=True)
    )
    assert consented["tag"] == "during"
    assert consented["unreviewed_asset_count"] == 1


def test_publishing_refuses_a_member_emptied_in_an_open_batch_whatever_the_consent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": asset_id,
                    "label_class": "sign",
                    "geometry": BBOX,
                    "provenance": "human",
                }
            ],
        )
    )
    payload(call("complete_job", job_id=job_id))
    payload(call("complete_batch", batch_id=batch_id))
    payload(call("promote_batch", batch_id=batch_id))
    project = payload(call("get_batch", batch_id=batch_id))["project_id"]
    correction = str(
        payload(call("create_correction_batch", batch_id=batch_id, name="fixes"))["id"]
    )
    fix_job = str(payload(call("approve_batch", batch_id=correction))["jobs"][0]["id"])
    payload(call("start_batch", batch_id=correction))
    (label,) = payload(call("list_asset_annotations", job_id=fix_job, asset_id=asset_id))["items"]
    payload(call("delete_annotations", job_id=fix_job, annotation_ids=[label["id"]]))

    refused = error(call("publish_release", project=project, tag="during", allow_unreviewed=True))

    assert refused["code"] == "RELEASE_HAS_DELETED_LABELS"
    assert refused.get("retry_with") is None
    assert "`allow_unreviewed` does not lift" in refused["hint"]
    assert refused["detail"]["batches"][0]["asset_ids"] == [asset_id]
    assert payload(call("list_releases", project=project))["items"] == []


# --- preview_split -------------------------------------------------------------

THIRDS: dict[str, Any] = {"train": 0.5, "val": 0.25, "test": 0.25, "seed": 3}


def test_a_split_preview_is_the_wire_shape_and_carries_no_release_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=4)

    preview = payload(call("preview_split", project=named, split=THIRDS))

    assert set(preview) == {
        "dataset_id",
        "project_id",
        "schema_version",
        "asset_count",
        "annotation_count",
        "unreviewed_asset_count",
        "report",
    }
    assert (preview["asset_count"], preview["annotation_count"]) == (4, 4)
    assert preview["unreviewed_asset_count"] == 0
    assert preview["report"]["recipe"]["seed"] == 3
    assert not {"id", "tag", "manifest_hash"} & set(preview)


def test_a_split_preview_is_the_report_the_published_release_gives(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=6)
    recipes = [THIRDS, {**THIRDS, "seed": 8}, {**THIRDS, "group_by": "group_label"}]

    for index, recipe in enumerate(recipes):
        preview = payload(call("preview_split", project=named, split=recipe))
        payload(call("publish_release", project=named, tag=f"v{index}", split=recipe))
        report = payload(call("get_split_report", project=named, tag=f"v{index}"))
        assert preview["report"] == report


def test_a_split_preview_stores_nothing_and_needs_no_free_tag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=4)
    blobs = tmp_path / "ws" / "blobs"

    def stored() -> list[str]:
        return sorted(str(path) for path in blobs.rglob("*") if path.is_file())

    before = stored()
    assert before
    first = payload(call("preview_split", project=named, split=THIRDS))
    assert payload(call("preview_split", project=named, split=THIRDS)) == first
    assert stored() == before
    assert payload(call("list_releases", project=named))["items"] == []

    payload(call("publish_release", project=named, tag="v1.0", split=THIRDS))
    assert payload(call("preview_split", project=named, split=THIRDS)) == first
    assert len(payload(call("list_releases", project=named))["items"]) == 1


def test_a_split_preview_warns_with_the_stable_codes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2)

    preview = payload(
        call("preview_split", project=named, split={"train": 0.8, "val": 0.1, "test": 0.1})
    )

    assert [warning["code"] for warning in preview["report"]["warnings"]] == [
        "too_few_units",
        "empty_fold",
        "empty_fold",
    ]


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


def test_a_split_preview_of_a_dataset_with_nothing_in_it_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = schema(monkeypatch, tmp_path)

    refused = error(call("preview_split", project=named, split=THIRDS))

    assert refused["code"] == "EMPTY_RELEASE"


def test_a_split_preview_refuses_unreviewed_work_until_the_human_consents(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": asset_id,
                    "label_class": "sign",
                    "geometry": BBOX,
                    "provenance": "human",
                }
            ],
        )
    )
    payload(call("complete_job", job_id=job_id))
    payload(call("complete_batch", batch_id=batch_id))
    payload(call("promote_batch", batch_id=batch_id))
    project = payload(call("get_batch", batch_id=batch_id))["project_id"]
    correction = str(
        payload(call("create_correction_batch", batch_id=batch_id, name="fixes"))["id"]
    )
    fix_job = str(payload(call("approve_batch", batch_id=correction))["jobs"][0]["id"])
    payload(call("start_batch", batch_id=correction))
    payload(call("set_asset_progress", job_id=fix_job, asset_id=asset_id, progress="skipped"))

    refused = error(call("preview_split", project=project, split=THIRDS))

    assert refused["code"] == "RELEASE_HAS_UNREVIEWED_WORK"
    assert refused["retry_with"] == "allow_unreviewed"
    consented = payload(call("preview_split", project=project, split=THIRDS, allow_unreviewed=True))
    assert consented["unreviewed_asset_count"] == 1
    assert payload(call("list_releases", project=project))["items"] == []


def test_a_split_preview_refuses_a_member_emptied_in_an_open_batch_whatever_the_consent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": asset_id,
                    "label_class": "sign",
                    "geometry": BBOX,
                    "provenance": "human",
                }
            ],
        )
    )
    payload(call("complete_job", job_id=job_id))
    payload(call("complete_batch", batch_id=batch_id))
    payload(call("promote_batch", batch_id=batch_id))
    project = payload(call("get_batch", batch_id=batch_id))["project_id"]
    correction = str(
        payload(call("create_correction_batch", batch_id=batch_id, name="fixes"))["id"]
    )
    fix_job = str(payload(call("approve_batch", batch_id=correction))["jobs"][0]["id"])
    payload(call("start_batch", batch_id=correction))
    (label,) = payload(call("list_asset_annotations", job_id=fix_job, asset_id=asset_id))["items"]
    payload(call("delete_annotations", job_id=fix_job, annotation_ids=[label["id"]]))

    refused = error(call("preview_split", project=project, split=THIRDS, allow_unreviewed=True))

    assert refused["code"] == "RELEASE_HAS_DELETED_LABELS"


def test_check_export_reports_a_class_selection_apart_from_the_loss(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2, lane=True)
    payload(call("publish_release", project=named, tag="v1.0"))

    report = payload(
        call("check_export", project=named, tag="v1.0", format="dummy", exclude_classes=["lane"])
    )
    whole = payload(call("check_export", project=named, tag="v1.0", format="dummy"))

    selection = report["class_selection"]
    assert selection["exclude"] == ["lane"]
    assert [one["name"] for one in selection["excluded_classes"]] == ["lane"]
    assert selection["excluded_classes"][0]["annotations"] == 1
    assert (selection["removed_annotations"], selection["affected_assets"]) == (1, 1)
    assert "lane" not in [one["label_class"] for one in report["classes"]]
    assert "lane" not in selection["exported_classes"]
    assert "class_selection" not in whole


def test_export_release_writes_the_selection_into_its_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2, lane=True)
    payload(call("publish_release", project=named, tag="v1.0"))
    dest = tmp_path / "exports" / "dummy"

    result = payload(
        call(
            "export_release",
            project=named,
            tag="v1.0",
            format="dummy",
            dest=str(dest),
            include_classes=["sign"],
        )
    )

    written = json.loads((dest / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert written["class_selection"] == result["compatibility"]["class_selection"]
    assert written["class_selection"]["include"] == ["sign"]
    assert written["report_version"] == 5


def test_assess_recipe_judges_only_the_selected_classes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = promoted(monkeypatch, tmp_path, count=2, lane=True)
    payload(call("publish_release", project=named, tag="v1.0"))
    spec = {
        "target": None,
        "steps": [{"kind": "resize", "strategy": "letterbox", "width": 32, "height": 32}],
        "variants_per_asset": 0,
    }

    assessment = payload(
        call(
            "assess_recipe",
            project=named,
            tag="v1.0",
            spec=spec,
            format="dummy",
            exclude_classes=["lane"],
        )
    )

    whole = payload(call("assess_recipe", project=named, tag="v1.0", spec=spec, format="dummy"))

    assert "lane" in {entry["label_class"] for entry in whole["resolution"]}
    assert "lane" not in {entry["label_class"] for entry in assessment["resolution"]}


@pytest.mark.parametrize(
    "selection",
    [
        {"include_classes": ["sign"], "exclude_classes": ["lane"]},
        {"exclude_classes": ["no-such-class"]},
    ],
    ids=["both", "unknown"],
)
def test_a_class_selection_the_release_cannot_take_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, selection: dict[str, list[str]]
) -> None:
    named = promoted(monkeypatch, tmp_path, count=1, lane=True)
    payload(call("publish_release", project=named, tag="v1.0"))
    dest = tmp_path / "exports" / "dummy"

    refused = error(
        call(
            "export_release", project=named, tag="v1.0", format="dummy", dest=str(dest), **selection
        )
    )
    checked = error(call("check_export", project=named, tag="v1.0", format="dummy", **selection))

    assert refused["code"] == checked["code"] == "INVALID_CLASS_SELECTION"
    assert not dest.exists()
