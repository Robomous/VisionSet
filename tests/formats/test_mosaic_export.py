"""A ``mosaic`` export through the shipped writers, counted back out of the files they wrote."""

from __future__ import annotations

from pathlib import Path

from tests.formats.test_report_agreement import _coco_counts, _voc_counts, _yolo_counts
from tests.kernel.test_preprocessing_recipe_service import _Pictured

from visionset.formats.coco import CocoExporter
from visionset.formats.ultralytics import UltralyticsExporter
from visionset.formats.voc import VocExporter
from visionset.kernel.domain import AugmentOp, AugmentStep, RecipeSpec, SplitRecipe
from visionset.preprocessing.registry import drivers

MOSAIC = RecipeSpec(target=None, steps=(AugmentStep(op=AugmentOp.MOSAIC),), variants_per_asset=2)


def test_every_label_the_report_counts_is_on_disk(tmp_path: Path) -> None:
    for case0, (exporter, count) in enumerate(
        [
            (UltralyticsExporter, _yolo_counts),
            (CocoExporter, _coco_counts),
            (VocExporter, _voc_counts),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        fixture = _Pictured(case_dir, assets=10)
        release = fixture.releases.publish(
            fixture.ready(), "v1", split=SplitRecipe(train=0.6, val=0.2, test=0.2, seed=3)
        )
        out = case_dir / "out"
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
