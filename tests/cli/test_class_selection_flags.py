"""``visionset export --include-class / --exclude-class`` and ``recipe assess`` with them."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest
from tests.cli._flow import payload, run
from tests.formats.test_ultralytics import Fixture

from visionset.formats.ultralytics import DATA_FILENAME
from visionset.kernel.domain import Annotation, BboxGeometry, GeometryType, LabelClass
from visionset.kernel.services import EXPORT_REPORT_FILENAME, ReleaseService, WorkspaceService

CLASSES = tuple(
    LabelClass(name=name, geometries=(GeometryType.BBOX,)) for name in ("car", "person", "truck")
)
RELEASE = ("--project", "road-signs", "--release", "v1", "--format", "ultralytics")


def _box(name: str, x: float) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class=name,
        schema_version=1,
        geometry=BboxGeometry(x=x, y=4, width=8, height=8),
        provenance="human",
    )


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    fixture = Fixture(tmp_path, classes=CLASSES)
    fixture.label(
        {
            0: [_box("car", 4), _box("person", 20)],
            1: [_box("truck", 36)],
            2: [_box("person", 12)],
        }
    )
    fixture.publish("v1")
    fixture.close()
    return fixture.root


def _names(out: Path) -> list[str]:
    lines = (out / DATA_FILENAME).read_text().splitlines()
    start = lines.index("names:") + 1
    return [line.split(": ", 1)[1].strip('"') for line in lines[start : start + 3] if ": " in line]


def _indices(out: Path) -> list[list[int]]:
    return sorted(
        sorted(int(row.split()[0]) for row in path.read_text().splitlines())
        for path in (out / "labels" / "train").iterdir()
    )


def _manifest_hash(root: Path) -> str:
    workspace = WorkspaceService.open(root)
    try:
        return ReleaseService(workspace).resolve("road-signs", "v1").manifest_hash
    finally:
        workspace.close()


def test_excluding_the_middle_class_renumbers_the_rest_and_leaves_the_release_alone(
    root: Path, tmp_path: Path
) -> None:
    before = _manifest_hash(root)
    whole, narrowed = tmp_path / "whole", tmp_path / "narrowed"
    assert run(root, "export", *RELEASE, "--allow-lossy", "--out", str(whole)).exit_code == 0

    result = run(
        root,
        "export",
        *RELEASE,
        "--allow-lossy",
        "--exclude-class",
        "person",
        "--out",
        str(narrowed),
    )

    assert result.exit_code == 0, result.output
    assert _names(whole) == ["car", "person", "truck"]
    assert _names(narrowed) == ["car", "truck"]
    assert _indices(whole) == [[0, 1], [1], [2]]
    # The image whose only label was a person is still written, as a negative.
    assert _indices(narrowed) == [[], [0], [1]]
    assert "Classes: 2 exported, 1 excluded by request (2 annotation(s) on 2 asset(s))" in (
        result.stderr
    )
    assert "Exported, in release order: car, truck." in result.stderr
    report = json.loads((narrowed / EXPORT_REPORT_FILENAME).read_text())
    assert report["report_version"] == 5
    assert report["class_selection"]["exclude"] == ["person"]
    assert report["excluded_annotations"] == 0
    assert _manifest_hash(root) == before


def test_including_classes_writes_only_those_in_the_release_order(
    root: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"

    document = payload(
        root,
        "export",
        *RELEASE,
        "--include-class",
        "truck",
        "--include-class",
        "car",
        "--out",
        str(out),
    )

    assert _names(out) == ["car", "truck"]
    selection = document["compatibility"]["class_selection"]
    assert selection["include"] == ["car", "truck"]
    assert selection["exported_classes"] == ["car", "truck"]


def test_check_json_reports_the_selection_apart_from_any_loss(root: Path) -> None:
    document = payload(root, "export", *RELEASE, "--check", "--exclude-class", "person")

    assert document["class_selection"] == {
        "include": [],
        "exclude": ["person"],
        "exported_classes": ["car", "truck"],
        "excluded_classes": [{"name": "person", "annotations": 2, "assets": 2}],
        "removed_annotations": 2,
        "affected_assets": 2,
        "removed_tracks": 0,
    }
    assert [one["label_class"] for one in document["classes"]] == ["car", "truck"]
    assert document["excluded_annotations"] == 0
    assert document["compatible"] is True


def test_check_without_a_selection_carries_no_selection_key(root: Path) -> None:
    assert "class_selection" not in payload(root, "export", *RELEASE, "--check")


@pytest.mark.parametrize(
    ("flags", "message"),
    [
        (("--include-class", "car", "--exclude-class", "person"), "not both"),
        (("--exclude-class", "bus"), "'bus', which the release's frozen classes do not declare"),
        (
            ("--exclude-class", "car", "--exclude-class", "person", "--exclude-class", "truck"),
            "leaves no class to export",
        ),
    ],
    ids=["both", "unknown", "none-left"],
)
def test_a_selection_the_release_cannot_take_is_refused_before_anything_is_written(
    root: Path, tmp_path: Path, flags: tuple[str, ...], message: str
) -> None:
    out = tmp_path / "out"

    result = run(root, "export", *RELEASE, "--allow-lossy", *flags, "--out", str(out))
    checked = run(root, "export", *RELEASE, "--check", "--json", *flags)

    assert result.exit_code == 1
    assert message in result.stderr
    assert not out.exists()
    assert checked.exit_code == 1
    assert json.loads(checked.stdout)["error"]["code"] == "INVALID_CLASS_SELECTION"


def test_recipe_assess_counts_only_the_selected_classes(root: Path) -> None:
    whole = payload(root, "recipe", "assess", *RELEASE, "--resize", "letterbox:32x32")
    narrowed = payload(
        root, "recipe", "assess", *RELEASE, "--resize", "letterbox:32x32", "--exclude-class", "car"
    )

    assert {entry["label_class"] for entry in whole["resolution"]} == {"car", "person", "truck"}
    assert {entry["label_class"] for entry in narrowed["resolution"]} == {"person", "truck"}
