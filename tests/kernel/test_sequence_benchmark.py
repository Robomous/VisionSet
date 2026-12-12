"""Scoring held-out sequence frames: pixel IoU, COCO AP, the split's disjointness, deltas."""

from __future__ import annotations

import math
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import Annotation, BboxGeometry, PolygonGeometry
from visionset.kernel.domain.prediction_comparison import (
    ComparedPrediction,
    GeometryMetric,
    measurable,
    overlap,
)
from visionset.kernel.domain.raster_mask import mask_from_rows
from visionset.kernel.domain.schema import GeometryType
from visionset.kernel.domain.sequence_benchmark import (
    ArmReport,
    ArmStatus,
    BenchmarkLeakage,
    BenchmarkMismatch,
    BenchmarkReport,
    BenchmarkSequence,
    BenchmarkSplit,
    FixtureRecord,
    ModelRecord,
    ProtocolRecord,
    ScoredFrame,
    average_precision,
    compare_reports,
    score_geometry,
)

HASH = "{:064x}".format


def _square(x: float, y: float, side: float) -> PolygonGeometry:
    return PolygonGeometry(points=[(x, y), (x + side, y), (x + side, y + side), (x, y + side)])


def _mask(lit: set[tuple[int, int]], height: int = 4, width: int = 4) -> Any:
    return mask_from_rows([[(x, y) in lit for x in range(width)] for y in range(height)])


def test_mask_iou_counts_pixels_and_pads_a_smaller_mask() -> None:
    a = _mask({(0, 0), (1, 0), (2, 0)})
    b = _mask({(1, 0), (2, 0), (3, 0)})
    assert overlap(GeometryMetric.MASK_IOU, a, b) == pytest.approx(2 / 4)
    smaller = _mask({(1, 0)}, height=2, width=2)
    assert overlap(GeometryMetric.MASK_IOU, a, smaller) == pytest.approx(1 / 3)
    assert overlap(GeometryMetric.MASK_IOU, a, _mask(set())) is None
    assert not measurable(GeometryMetric.MASK_IOU, BboxGeometry(x=0, y=0, width=2, height=2))


def test_polygon_iou_lights_pixel_centres() -> None:
    assert overlap(GeometryMetric.POLYGON_IOU, _square(0, 0, 10), _square(5, 0, 10)) == (
        pytest.approx(50 / 150)
    )
    assert overlap(GeometryMetric.POLYGON_IOU, _square(-3, -3, 6), _square(-3, -3, 6)) == 1.0
    assert overlap(GeometryMetric.POLYGON_IOU, _square(0, 0, 4), _square(20, 20, 4)) == 0.0
    flat = PolygonGeometry(points=[(0, 0), (5, 5), (10, 10)])
    assert overlap(GeometryMetric.POLYGON_IOU, flat, _square(0, 0, 10)) is None
    huge = _square(0, 0, 20_000)
    assert not measurable(GeometryMetric.POLYGON_IOU, huge)


def test_average_precision_interpolates_at_101_recall_points() -> None:
    assert average_precision([True, True], 2) == 1.0
    assert average_precision([True, False, True], 2) == pytest.approx((51 + 50 * 2 / 3) / 101)
    assert average_precision([False, False], 2) == 0.0
    assert average_precision([True], 4) == pytest.approx(26 / 101)
    assert average_precision([True, False, False, True, True], 3) == pytest.approx(
        (34 + 67 * 0.6) / 101
    )
    assert average_precision([False], 0) is None


def _truth(n: int, cls: str, x: float, geometry: Any = None) -> Annotation:
    return Annotation(
        id=UUID(int=n),
        asset_id=UUID(int=0),
        label_class=cls,
        schema_version=1,
        geometry=geometry or BboxGeometry(x=x, y=0, width=10, height=10),
        provenance="human",
    )


def _guess(n: int, cls: str, x: float, confidence: float | None = 0.9) -> ComparedPrediction:
    return ComparedPrediction(
        id=UUID(int=1000 + n),
        unit_id=UUID(int=1),
        label_class=cls,
        geometry=BboxGeometry(x=x, y=0, width=10, height=10),
        confidence=confidence,
    )


def _frame(position: int, distance: int, truths: Any, guesses: Any) -> ScoredFrame:
    return ScoredFrame(
        sequence="s",
        position=position,
        distance=distance,
        unit_id=UUID(int=position + 1),
        asset_id=UUID(int=0),
        truths=tuple(truths),
        predictions=tuple(guesses),
    )


def test_scores_per_class_distance_and_frame() -> None:
    frames = [
        _frame(1, 1, [_truth(1, "car", 0), _truth(2, "sign", 50)], [_guess(1, "car", 1)]),
        _frame(2, 2, [_truth(3, "car", 0)], [_guess(2, "sign", 0), _guess(3, "car", 80, 0.2)]),
    ]
    scored = score_geometry(GeometryType.BBOX, frames)

    totals = scored.totals
    assert (totals.ground_truth, totals.predictions, totals.matches) == (3, 3, 1)
    assert totals.precision == totals.recall == pytest.approx(1 / 3, abs=1e-6)
    assert totals.mean_iou == pytest.approx(round(90 / 110, 6))
    car = next(one.scores for one in scored.classes if one.label_class == "car")
    assert (car.ground_truth, car.predictions, car.matches) == (2, 2, 1)
    assert [d.distance for d in scored.distances] == [1, 2]
    assert scored.distances[1].scores.recall == 0.0
    assert [(f.position, f.matches) for f in scored.frames] == [(1, 1), (2, 0)]
    assert totals.ap == pytest.approx(0.7 * 51 / 101 / 2, abs=1e-6)
    assert totals.ap50 == pytest.approx(51 / 101 / 2, abs=1e-6)


def test_ap_needs_a_score_on_every_prediction_and_unsupported_is_counted() -> None:
    polygon = _truth(9, "car", 0, _square(0, 0, 5))
    frames = [_frame(1, 1, [_truth(1, "car", 0), polygon], [_guess(1, "car", 0, None)])]
    scored = score_geometry(GeometryType.BBOX, frames)
    assert scored.totals.ap is None and scored.totals.recall == 1.0
    assert scored.unsupported_truth == 1


def test_score_refuses_seed_frames_empty_sets_and_unmeasured_geometry() -> None:
    with pytest.raises(ValueError, match="seed frame"):
        score_geometry(GeometryType.BBOX, [_frame(0, 0, [], [])])
    with pytest.raises(ValueError, match="no held-out frame"):
        score_geometry(GeometryType.BBOX, [])
    with pytest.raises(ValueError, match="no metric"):
        score_geometry(GeometryType.KEYPOINTS, [_frame(1, 1, [], [])])


def _sequence(name: str, source: int, *hashes: int) -> BenchmarkSequence:
    return BenchmarkSequence(
        name=name, source_id=UUID(int=source), content_hashes=tuple(HASH(h) for h in hashes)
    )


def test_split_refuses_a_shared_frame_source_or_name() -> None:
    BenchmarkSplit(
        train=(_sequence("t", 1, 1, 2),), evaluation=(_sequence("e", 2, 3, 3),)
    ).assert_disjoint()
    leaks = [
        ((_sequence("t", 1, 1, 2),), (_sequence("e", 2, 2, 3),), "share a frame"),
        ((_sequence("t", 1, 1),), (_sequence("e", 1, 3),), "share a source"),
        ((), (_sequence("e", 1, 1), _sequence("e", 2, 2)), "share a name"),
        ((), (_sequence("a", 1, 1), _sequence("b", 2, 1)), "share a frame"),
    ]
    for train, evaluation, message in leaks:
        with pytest.raises(BenchmarkLeakage, match=message):
            BenchmarkSplit(train=train, evaluation=evaluation).assert_disjoint()
    with pytest.raises(ValidationError):
        BenchmarkSequence(name="x", source_id=UUID(int=1), content_hashes=("not-a-hash",))
    with pytest.raises(ValidationError):
        BenchmarkSplit(train=(_sequence("t", 1, 1),), evaluation=())


def _report(recall: float = 1.0, *, sha: int = 7) -> BenchmarkReport:
    frames = [_frame(1, 1, [_truth(1, "car", 0)], [_guess(1, "car", 0)])]
    scored = score_geometry(GeometryType.BBOX, frames)
    scored = scored.model_copy(
        update={"totals": scored.totals.model_copy(update={"recall": recall})}
    )
    return BenchmarkReport(
        fixture=FixtureRecord(id="f", sha256=HASH(sha), seed=1, frames=3, width=64, height=48),
        protocol=ProtocolRecord(),
        split=BenchmarkSplit(evaluation=(_sequence("e", 1, 1),)),
        arms=(ArmReport(arm="a", status=ArmStatus.MEASURED, geometries=(scored,)),),
    )


def test_report_loads_only_a_valid_held_out_document() -> None:
    raw = _report().model_dump(mode="json", by_alias=True)
    assert raw["schema"] == 1
    assert BenchmarkReport.model_validate(raw) == _report()
    bad: list[tuple[str, Any]] = [
        ("schema", 2),
        ("unknown", 1),
    ]
    for key, value in bad:
        with pytest.raises(ValidationError):
            BenchmarkReport.model_validate({**raw, key: value})
    nan = _report().model_dump(mode="json", by_alias=True)
    nan["arms"][0]["geometries"][0]["totals"]["recall"] = math.nan
    with pytest.raises(ValidationError):
        BenchmarkReport.model_validate(nan)
    leaky = _report().model_dump(mode="json", by_alias=True)
    leaky["split"]["train"] = [dict(leaky["split"]["evaluation"][0], name="t")]
    with pytest.raises(ValidationError, match="share a source"):
        BenchmarkReport.model_validate(leaky)
    with pytest.raises(ValidationError, match="only a measured arm"):
        ArmReport(arm="a", status=ArmStatus.MEASURED)
    with pytest.raises(ValidationError, match="changed a stored label"):
        ArmReport(arm="a", status=ArmStatus.NOT_AVAILABLE, stored_labels_unchanged=False)


def test_compare_names_every_fall_and_refuses_another_fixture() -> None:
    same = compare_reports(_report(), _report())
    assert same.regressions == () and {d.delta for d in same.deltas} == {0.0}
    fell = compare_reports(_report(), _report(recall=0.8))
    assert fell.regressions == ("a[unseeded] bbox recall: 1.0 -> 0.8 (-0.2)",)
    assert compare_reports(_report(), _report(recall=0.8), tolerance=0.25).regressions == ()
    assert compare_reports(_report(recall=0.8), _report()).regressions == ()
    gone = _report().model_copy(
        update={"arms": (ArmReport(arm="a", status=ArmStatus.UNSUPPORTED, reason="r"),)}
    )
    assert len(compare_reports(_report(), gone).regressions) == 6
    with pytest.raises(BenchmarkMismatch, match="fixture"):
        compare_reports(_report(), _report(sha=8))
    with pytest.raises(ValueError, match="tolerance"):
        compare_reports(_report(), _report(), tolerance=2.0)


def _with_model(report: BenchmarkReport, model_id: str, revision: str = "r1") -> BenchmarkReport:
    arm = report.arms[0].model_copy(
        update={
            "model": ModelRecord(
                model_id=model_id,
                revision=revision,
                runtime="sam",
                precision="fp32",
                admission="admitted",
            )
        }
    )
    return report.model_copy(update={"arms": (arm,)})


def test_compare_says_plainly_when_the_models_differ() -> None:
    tiny, small = _with_model(_report(), "sam-tiny"), _with_model(_report(recall=0.8), "sam-small")
    compared = compare_reports(tiny, small)
    (difference,) = compared.model_differences
    assert "models differ" in difference
    assert "sam-tiny@r1 (sam, fp32)" in difference and "sam-small@r1 (sam, fp32)" in difference
    assert compared.regressions
    assert compare_reports(tiny, _with_model(_report(), "sam-tiny")).model_differences == ()
    (revised,) = compare_reports(tiny, _with_model(_report(), "sam-tiny", "r2")).model_differences
    assert "sam-tiny@r2" in revised
    (gone,) = compare_reports(tiny, _report()).model_differences
    assert "current none" in gone
