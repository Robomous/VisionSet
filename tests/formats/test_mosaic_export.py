"""A ``mosaic`` export through the shipped writers, counted back out of the files they wrote."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest
from tests.formats.test_report_agreement import _coco_counts, _voc_counts, _yolo_counts
from tests.kernel.test_preprocessing_recipe_service import _Pictured

from visionset.formats.coco import CocoExporter
from visionset.formats.ultralytics import UltralyticsExporter
from visionset.formats.voc import VocExporter
from visionset.kernel.domain import AugmentOp, AugmentStep, RecipeSpec, SplitRecipe
from visionset.kernel.ports import Exporter
from visionset.preprocessing.registry import drivers

MOSAIC = RecipeSpec(target=None, steps=(AugmentStep(op=AugmentOp.MOSAIC),), variants_per_asset=2)


@pytest.mark.parametrize(
    ("exporter", "count"),
    [
        (UltralyticsExporter, _yolo_counts),
        (CocoExporter, _coco_counts),
        (VocExporter, _voc_counts),
    ],
    ids=["yolo", "coco", "voc"],
)
def test_every_label_the_report_counts_is_on_disk(
    tmp_path: Path, exporter: Callable[[], Exporter], count: Callable[[Path], Counter[str]]
) -> None:
    fixture = _Pictured(tmp_path, assets=10)
    release = fixture.releases.publish(
        fixture.ready(), "v1", split=SplitRecipe(train=0.6, val=0.2, test=0.2, seed=3)
    )
    out = tmp_path / "out"
    result = fixture.releases.export(
        release.id, exporter(), out, allow_lossy=True, recipe=MOSAIC, drivers=drivers()
    )

    preprocessing = result.preprocessing
    assert preprocessing is not None
    composed = [row for row in preprocessing.mapping if row.variant > 0]
    assert composed and all(row.mosaic is not None for row in composed)
    assert result.augmented_annotation_count > 0
    assert sum(count(out).values()) == (
        result.source_annotation_count + result.augmented_annotation_count
    )
    fixture.close()
