"""A class excluded between two retained ones renumbers the YOLO indices contiguously (#1659)."""

from __future__ import annotations

import re
from pathlib import Path
from uuid import uuid4

import pytest
from tests.formats.test_ultralytics import Fixture

from visionset.formats.ultralytics import DATA_FILENAME, UltralyticsExporter
from visionset.kernel.domain import (
    Annotation,
    BboxGeometry,
    ClassificationGeometry,
    ClassSelection,
    GeometryType,
    LabelClass,
)
from visionset.kernel.errors import LossyExportNotConsented

CLASSES = tuple(
    LabelClass(name=name, geometries=(GeometryType.BBOX,)) for name in ("alpha", "beta", "gamma")
)
_NAME = re.compile(r'^  (\d+): "(.*)"$')


def _box(name: str, x: float) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class=name,
        schema_version=1,
        geometry=BboxGeometry(x=x, y=4, width=8, height=8),
        provenance="human",
    )


def _names(out: Path) -> dict[int, str]:
    found = (_NAME.match(line) for line in (out / DATA_FILENAME).read_text().splitlines())
    return {int(match[1]): match[2] for match in found if match}


def _rows(out: Path) -> dict[str, list[tuple[int, str]]]:
    """Each label file's rows as ``(class index, x centre)``, keyed by the file's stem."""
    return {
        path.stem: sorted(
            (int(line.split()[0]), line.split()[1]) for line in path.read_text().splitlines()
        )
        for path in (out / "labels" / "train").iterdir()
    }


def test_excluding_the_middle_class_renumbers_the_rest_and_keeps_every_image(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, classes=CLASSES)
    # x centres 0.125, 0.375 and 0.625 tell the three classes apart in a row.
    fixture.label(
        {
            0: [_box("alpha", 4), _box("beta", 20)],
            1: [_box("gamma", 36), _box("beta", 20)],
        }
    )
    release_id = fixture.publish()
    whole = fixture.export(release_id, tmp_path / "whole")
    narrowed = tmp_path / "narrowed"
    fixture.releases.export(
        release_id,
        UltralyticsExporter(),
        narrowed,
        class_selection=ClassSelection.of(exclude=["beta"]),
    )
    included = tmp_path / "included"
    fixture.releases.export(
        release_id,
        UltralyticsExporter(),
        included,
        class_selection=ClassSelection.of(include=["gamma", "alpha"]),
    )
    fixture.close()

    assert _names(whole) == {0: "alpha", 1: "beta", 2: "gamma"}
    assert _names(narrowed) == {0: "alpha", 1: "gamma"}
    before, after = _rows(whole), _rows(narrowed)
    assert before.keys() == after.keys() and len(after) == 3
    assert sorted(before.values()) == [
        [],
        [(0, "0.125000"), (1, "0.375000")],
        [(1, "0.375000"), (2, "0.625000")],
    ]
    assert sorted(after.values()) == [[], [(0, "0.125000")], [(1, "0.625000")]]
    assert _rows(included) == after
    assert (included / DATA_FILENAME).read_text() == (narrowed / DATA_FILENAME).read_text()


TAGS = tuple(
    LabelClass(name=name, geometries=(GeometryType.CLASSIFICATION_TAG,))
    for name in ("day", "dusk", "night")
)


def _tag(name: str) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class=name,
        schema_version=1,
        geometry=ClassificationGeometry(),
        provenance="human",
    )


def test_excluding_a_tag_class_from_a_class_tree_is_requested_not_lost(tmp_path: Path) -> None:
    """The image whose only tag was excluded has no directory, and that asks no consent."""
    fixture = Fixture(tmp_path, classes=TAGS)
    fixture.label({0: [_tag("day")], 1: [_tag("dusk")], 2: [_tag("night")]})
    release_id = fixture.publish()
    chosen = ClassSelection.of(exclude=["dusk"])
    checked = fixture.releases.check_export(
        release_id, UltralyticsExporter(), class_selection=chosen
    )
    out = tmp_path / "out"
    result = fixture.releases.export(release_id, UltralyticsExporter(), out, class_selection=chosen)
    fixture.close()

    assert (checked.compatible, checked.consent_required) == (True, False)
    assert checked.untagged_assets == 0
    assert checked.class_selection is not None
    assert checked.class_selection.affected_assets == 1
    assert result.compatibility == checked
    assert sorted(path.parent.name for path in out.rglob("*.png")) == ["day", "night"]


def test_a_genuinely_untagged_image_is_still_a_loss_beside_a_selection(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=4, classes=TAGS)
    fixture.label({0: [_tag("day")], 1: [_tag("dusk")], 2: [_tag("night")]})
    release_id = fixture.publish()
    chosen = ClassSelection.of(exclude=["dusk"])
    checked = fixture.releases.check_export(
        release_id, UltralyticsExporter(), class_selection=chosen
    )
    with pytest.raises(LossyExportNotConsented):
        fixture.releases.export(
            release_id, UltralyticsExporter(), tmp_path / "out", class_selection=chosen
        )
    fixture.close()

    assert (checked.compatible, checked.consent_required) == (False, True)
    assert checked.untagged_assets == 1
