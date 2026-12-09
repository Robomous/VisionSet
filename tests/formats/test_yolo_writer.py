"""``derive_task``: the one task an export is written for, from what is present and accepted.

The manifest handed in is already narrowed to the target — ``ReleaseService``
removes what the target does not carry before the plugin sees it — so the
``accepted`` set here is the *dialect's*, and the narrowing shows up as an
absence in the manifest rather than as a smaller set. Both halves are pinned:
the geometry that selects a task, and the acceptance that lets it.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from uuid import uuid4

import pytest

from visionset.formats._yolo_writer import derive_task, write_data_yaml
from visionset.kernel.domain import (
    BboxGeometry,
    ClassificationGeometry,
    Geometry,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    PolygonGeometry,
    Task,
)

EVERY_TASK = frozenset({Task.DETECT, Task.SEGMENT, Task.CLASSIFY})

BOX = BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0)
POLYGON = PolygonGeometry(points=[(0.0, 0.0), (4.0, 0.0), (2.0, 3.0)])
TAG = ClassificationGeometry()


def _manifest(*geometries: Geometry) -> Manifest:
    annotations = tuple(
        ManifestAnnotation(
            id=uuid4(),
            label_class="thing",
            schema_version=1,
            geometry=geometry,
            provenance="human",
        )
        for geometry in geometries
    )
    return Manifest(
        schema_version=1,
        classes=(LabelClass(name="thing", geometries=tuple(GeometryType)),),
        assets=(
            ManifestAsset(
                asset_id=uuid4(),
                content_hash="0" * 64,
                uri="/incoming/frame.png",
                width=8,
                height=8,
                annotations=annotations,
            ),
        ),
    )


@pytest.mark.parametrize(
    ("present", "expected"),
    [
        ((), Task.DETECT),
        ((BOX,), Task.DETECT),
        ((POLYGON,), Task.SEGMENT),
        ((BOX, POLYGON), Task.SEGMENT),
        ((TAG,), Task.CLASSIFY),
        ((TAG, BOX), Task.DETECT),
        ((TAG, POLYGON), Task.SEGMENT),
    ],
)
def test_the_geometry_present_selects_the_task(
    present: tuple[Geometry, ...], expected: Task
) -> None:
    assert derive_task(_manifest(*present), EVERY_TASK) is expected


def test_a_polygon_is_detect_when_segment_is_not_accepted() -> None:
    assert derive_task(_manifest(POLYGON), frozenset({Task.DETECT})) is Task.DETECT


def test_a_tag_is_detect_when_classify_is_not_accepted() -> None:
    assert derive_task(_manifest(TAG), frozenset({Task.DETECT})) is Task.DETECT


def test_a_polygon_beside_a_tag_is_classify_only_when_segment_is_not_accepted() -> None:
    accepted = frozenset({Task.DETECT, Task.CLASSIFY})

    assert derive_task(_manifest(TAG, POLYGON), accepted) is Task.DETECT
    assert derive_task(_manifest(TAG), accepted) is Task.CLASSIFY


# --- the descriptor's paths (#1670) ---------------------------------------------


def _descriptor(root: Path, folds: set[str], *, keypoints: int | None = None) -> str:
    root.mkdir(parents=True, exist_ok=True)
    write_data_yaml(root / "data.yaml", ["car", "lane"], folds, keypoints=keypoints)
    return (root / "data.yaml").read_text(encoding="utf-8")


def _resolved(descriptor: str, yaml_dir: Path) -> dict[str, Path]:
    """What a consumer without a ``path`` key does: split paths against the yaml's own directory."""
    entries = dict(line.split(": ", 1) for line in descriptor.splitlines() if ": " in line)
    assert "path" not in entries
    return {
        key: (yaml_dir / entries[key]).resolve()
        for key in ("train", "val", "test")
        if key in entries
    }


@pytest.mark.parametrize(
    ("folds", "keys"),
    [
        ({"train", "val", "test"}, {"train", "val", "test"}),
        ({"train", "val"}, {"train", "val"}),
        ({"train"}, {"train", "val"}),
    ],
    ids=["three folds", "no test", "no split"],
)
def test_the_descriptor_declares_no_path_and_only_relative_splits(
    tmp_path: Path, folds: set[str], keys: set[str]
) -> None:
    text = _descriptor(tmp_path, folds)

    assert not any(line.startswith("path:") for line in text.splitlines())
    assert str(tmp_path) not in text
    resolved = _resolved(text, tmp_path)
    assert set(resolved) == keys
    assert all(value.is_relative_to(tmp_path.resolve()) for value in resolved.values())


def test_the_descriptor_follows_the_directory_it_is_moved_to(tmp_path: Path) -> None:
    first = tmp_path / "staging"
    text = _descriptor(first, {"train", "val"})
    moved = tmp_path / "a published copy" / "renamed"
    moved.parent.mkdir()
    shutil.move(first, moved)

    assert (moved / "data.yaml").read_text(encoding="utf-8") == text
    assert all(value.is_relative_to(moved.resolve()) for value in _resolved(text, moved).values())


def test_equivalent_exports_write_byte_identical_descriptors(tmp_path: Path) -> None:
    assert _descriptor(tmp_path / "one", {"train", "val"}) == _descriptor(
        tmp_path / "two words", {"train", "val"}
    )


def test_a_pose_descriptor_keeps_its_keypoint_shape_and_class_indices(tmp_path: Path) -> None:
    text = _descriptor(tmp_path, {"train"}, keypoints=17)

    assert "kpt_shape: [17, 3]\n" in text
    assert text.endswith('names:\n  0: "car"\n  1: "lane"\n')
