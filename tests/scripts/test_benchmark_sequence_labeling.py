"""The sequence benchmark is reproducible, refuses leakage and bad input, and sees a regression.

Every fixture is generated at run time with a fixed seed. Model-backed arms run against a
fake pool whose detector and sequence session answer from the fixture's own labels, so the
expected scores are known; a drifting session is the regression the comparison must catch.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterator
from pathlib import Path
from types import TracebackType
from typing import Any

import pytest
from scripts.benchmark_sequence_labeling import (
    RUNNERS,
    BenchmarkError,
    Clip,
    FixtureSpec,
    Models,
    _geometry_of,
    generate,
    main,
    report_json,
    run_benchmark,
    stub_models,
)

from visionset.kernel.domain import (
    AssetPrediction,
    BboxGeometry,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    OccurrencePrediction,
    PredictedRegion,
    PredictionRequest,
    PropagatedRegion,
    SequenceRequest,
    ServedCapability,
    ServedFamily,
    Task,
)
from visionset.kernel.domain.sequence_benchmark import BenchmarkLeakage, BenchmarkReport

SMALL = FixtureSpec(train=1, evaluation=2, frames=6, width=96, height=72)
FLAGS = ["--train", "1", "--evaluation", "2", "--frames", "6", "--width", "96", "--height", "72"]
DETECTS = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.CLASS_LIST,
            produces=frozenset({GeometryType.BBOX}),
        ),
    )
)


class Session:
    """Answers each seeded object on every other frame from the fixture, shifted by ``drift``."""

    def __init__(self, request: SequenceRequest, pool: FakePool) -> None:
        self.request = request
        self.pool = pool
        self._cancel = threading.Event()

    def __enter__(self) -> Session:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def propagate(self) -> Iterator[OccurrencePrediction]:
        import numpy as np

        positions = {f.occurrence.id: f.occurrence.position for f in self.request.frames}
        for frame in self.request.frames:
            clip, position = self.pool.frames[hashlib.sha256(frame.content).hexdigest()]
            regions = []
            for seed in self.request.seeds:
                distance = abs(position - positions[seed.occurrence_id])
                if distance == 0 or not clip.visible(seed.label, position):
                    continue
                kind = "bbox" if isinstance(seed.geometry, BboxGeometry) else "mask"
                shifted = np.roll(clip.truth[seed.label][position], self.pool.drift * distance, 1)
                regions.append(
                    PropagatedRegion(
                        object_id=seed.object_id,
                        region=PredictedRegion(
                            label=seed.label,
                            confidence=0.8,
                            geometry=_geometry_of(shifted, kind),
                        ),
                    )
                )
            yield OccurrencePrediction(
                occurrence_id=frame.occurrence.id,
                asset_id=frame.occurrence.asset_id,
                model_ref="fake/session@1",
                regions=tuple(regions),
            )

    def reset(self) -> None:
        self._cancel.clear()

    def cancel(self) -> None:
        self._cancel.set()


class Runner:
    model_ref = "fake/detector@1"

    def __init__(self, pool: FakePool) -> None:
        self.pool = pool

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        for target in request.targets:
            clip, position = self.pool.frames[hashlib.sha256(target.content).hexdigest()]
            regions = tuple(
                PredictedRegion(
                    label=name,
                    confidence=0.9,
                    geometry=clip.geometry(name, position, "bbox"),
                )
                for name in ("car", "sign")
                if clip.visible(name, position)
            )
            yield AssetPrediction(
                asset_id=target.asset_id, model_ref=self.model_ref, regions=regions
            )

    def open_session(self, request: SequenceRequest) -> Session:
        return Session(request, self.pool)


class FakePool:
    def __init__(self, spec: FixtureSpec = SMALL, drift: int = 0) -> None:
        self.drift = drift
        self.frames: dict[str, tuple[Clip, int]] = {
            digest: (clip, position)
            for clip in generate(spec)
            for position, digest in enumerate(clip.hashes)
        }

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        return DETECTS

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        return Runner(self)


def _faked(drift: int = 0, arms: tuple[str, ...] = ("detector", "propagation")) -> BenchmarkReport:
    injected = Models(stub_models().detector, stub_models().propagation, mode="injected")
    report: BenchmarkReport = run_benchmark(
        SMALL, arms, models=injected, pool=FakePool(drift=drift)
    )
    return report


def _totals(report: BenchmarkReport, arm: str, seeded: str | None, geometry: str) -> Any:
    for one in report.arms:
        seeded_with = None if one.seeded_with is None else one.seeded_with.value
        if one.arm == arm and seeded_with == seeded:
            return next(g for g in one.geometries if g.geometry.value == geometry)
    raise AssertionError(f"no {arm} [{seeded}] {geometry}")


def test_the_fixture_is_drawn_from_its_seed_and_held_out_by_sequence() -> None:
    first, again = generate(SMALL), generate(SMALL)
    assert [c.hashes for c in first] == [c.hashes for c in again]
    other = generate(FixtureSpec(seed=7, train=1, evaluation=2, frames=6, width=96, height=72))
    assert {c.hashes for c in other}.isdisjoint({c.hashes for c in first})
    assert [(c.name, c.split) for c in first] == [
        ("train-0", "train"),
        ("eval-0", "evaluation"),
        ("eval-1", "evaluation"),
    ]
    assert all(c.visible(n, p) for c in first for n in ("car", "sign") for p in range(6))


def test_two_stub_runs_write_identical_bytes(tmp_path: Path) -> None:
    for name in ("one.v1", "two.v1"):
        assert main(["run", "--out", str(tmp_path / name), *FLAGS]) == 0
    for suffix in (".json", ".md"):
        one, two = tmp_path / f"one.v1{suffix}", tmp_path / f"two.v1{suffix}"
        assert one.read_bytes() == two.read_bytes()
    report = BenchmarkReport.model_validate_json((tmp_path / "one.v1.json").read_text())
    status = {(a.arm, a.seeded_with): a.status.value for a in report.arms}
    assert status[("propagation", GeometryType.BBOX)] == "unsupported"
    assert status[("example_conditioned", None)] == "not_available"
    assert "#1748" in (tmp_path / "one.v1.md").read_text()
    detector = next(a for a in report.arms if a.arm == "detector")
    assert detector.model is not None and "stand-in" in detector.model.admission
    assert all(a.stored_labels_unchanged is not False for a in report.arms)


def test_an_accurate_arm_scores_full_marks_on_every_held_out_frame() -> None:
    report = _faked()
    for arm, seeded, geometry in (
        ("detector", None, "bbox"),
        ("propagation", "bbox", "bbox"),
        ("propagation", "mask", "mask"),
    ):
        scored = _totals(report, arm, seeded, geometry)
        totals = scored.totals
        assert (totals.precision, totals.recall, totals.mean_iou, totals.ap) == (1.0, 1.0, 1.0, 1.0)
        assert totals.ground_truth == 2 * 2 * 4
        assert {(f.sequence, f.position) for f in scored.frames} == {
            (s, p) for s in ("eval-0", "eval-1") for p in (1, 2, 4, 5)
        }
    propagation = next(a for a in report.arms if a.arm == "propagation")
    assert propagation.seed_frames_excluded == 4
    assert propagation.stored_labels_unchanged is True


def test_interpolation_covers_only_between_its_seeds_and_has_no_score() -> None:
    report = run_benchmark(SMALL, ["interpolation"])
    scored = _totals(report, "interpolation", "bbox", "bbox")
    assert scored.totals.ap is None and scored.totals.precision == 1.0
    beyond = [f for f in scored.frames if f.position > 3]
    assert beyond and all(f.predictions == 0 for f in beyond)
    assert all(f.predictions == 2 for f in scored.frames if f.position < 3)


def test_a_drifting_session_drops_recall_with_distance_and_compare_fails(tmp_path: Path) -> None:
    good, drifting = _faked(), _faked(drift=4)
    worse = _totals(drifting, "propagation", "bbox", "bbox")
    assert worse.totals.recall < 1.0
    recall = {d.distance: d.scores.recall for d in worse.distances}
    assert recall[1] > recall[2]
    assert _totals(drifting, "propagation", "mask", "mask").totals.mean_iou < 1.0
    assert _totals(drifting, "detector", None, "bbox").totals.recall == 1.0

    (tmp_path / "base.json").write_text(report_json(good))
    (tmp_path / "new.json").write_text(report_json(drifting))
    assert main(["compare", str(tmp_path / "base.json"), str(tmp_path / "base.json")]) == 0
    assert main(["compare", str(tmp_path / "base.json"), str(tmp_path / "new.json")]) == 1


def test_a_leaking_split_is_refused_before_anything_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import scripts.benchmark_sequence_labeling as bench

    honest = bench.generate

    def leaky(spec: FixtureSpec) -> list[Clip]:
        clips = honest(spec)
        clips[1].frames[2] = clips[0].frames[2]
        return clips

    monkeypatch.setattr(bench, "generate", leaky)
    with pytest.raises(BenchmarkLeakage, match="'train-0' and 'eval-0' share a frame"):
        run_benchmark(SMALL, ["interpolation"])
    assert main(["run", "--out", str(tmp_path / "r"), *FLAGS]) == 2
    assert "share a frame" in capsys.readouterr().err
    assert not (tmp_path / "r.json").exists()


def test_an_arm_that_writes_a_label_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    from visionset.kernel.domain import Annotation
    from visionset.kernel.services import AnnotationService

    def writes(world: Any, pool: Any, run: Any) -> None:
        name = next(iter(world.clips))
        occurrence = world.occurrences[name][1]
        AnnotationService(world.workspace).add(
            world.jobs[name],
            [
                Annotation(
                    asset_id=occurrence.asset_id,
                    label_class="car",
                    schema_version=1,
                    geometry=BboxGeometry(x=1, y=1, width=4, height=4),
                    provenance="human",
                )
            ],
        )

    monkeypatch.setitem(RUNNERS, "interpolation", writes)
    with pytest.raises(BenchmarkError, match="interpolation arm changed a stored label"):
        run_benchmark(SMALL, ["interpolation"])


def test_the_fixtures_command_writes_frames_and_labels(tmp_path: Path) -> None:
    assert main(["fixtures", "--out", str(tmp_path), *FLAGS]) == 0
    document = json.loads((tmp_path / "fixture.json").read_text())
    assert document["seed"] == 1784 and document["seed_positions"] == [0, 3]
    frame = document["sequences"][1]["frames"][2]
    content = (tmp_path / "eval-0" / "0002.jpg").read_bytes()
    assert hashlib.sha256(content).hexdigest() == frame["sha256"]
    assert set(frame["labels"]) == {"car", "sign"}


def _write(path: Path, value: Any) -> Path:
    path.write_text(value if isinstance(value, str) else json.dumps(value))
    return path


def test_bad_run_input_exits_2(tmp_path: Path) -> None:
    for case0, argv in enumerate(
        [
            ["run", "--arms", "", *FLAGS],
            ["run", "--arms", "detector,tracker", *FLAGS],
            ["run", "--frames", "2"],
            ["run", "--evaluation", "0"],
            ["run", "--tolerance", "1.5", *FLAGS],
            ["run", "--baseline", "missing.json", *FLAGS],
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        assert main([*argv, "--out", str(case_dir / "r")]) == 2
        assert not (case_dir / "r.json").exists()


def test_bad_baselines_exit_2(tmp_path: Path) -> None:
    good = json.loads(report_json(_faked(arms=("detector",))))
    current = _write(tmp_path / "current.json", good)
    cases: list[Any] = [
        "{not json",
        {**good, "schema": 2},
        {**good, "extra": True},
        json.dumps(good).replace('"recall": 1.0', '"recall": NaN', 1),
        {**good, "arms": []},
    ]
    shifted = json.loads(json.dumps(good))
    shifted["fixture"]["seed"] = 1
    cases.append(shifted)
    for n, case in enumerate(cases):
        baseline = _write(tmp_path / f"b{n}.json", case)
        assert main(["compare", str(baseline), str(current)]) == 2, case
    assert main(["compare", str(tmp_path), str(current)]) == 2
    stem = tmp_path / "current"
    assert main(["run", "--out", str(stem), "--baseline", str(current), *FLAGS]) == 2


def test_compare_and_baseline_markdown_name_both_models_when_they_differ(tmp_path: Path) -> None:
    from visionset.kernel.domain.sequence_benchmark import ModelRecord

    base = _faked(arms=("detector",))
    arm = base.arms[0]
    assert arm.model is not None
    upgraded = arm.model.model_copy(update={"revision": "newer", "precision": "fp16"})
    current = base.model_copy(update={"arms": (arm.model_copy(update={"model": upgraded}),)})
    assert isinstance(upgraded, ModelRecord)
    _write(tmp_path / "base.json", report_json(base))
    _write(tmp_path / "new.json", report_json(current))

    assert (
        main(
            [
                "compare",
                str(tmp_path / "base.json"),
                str(tmp_path / "new.json"),
                "--out",
                str(tmp_path / "cmp"),
            ]
        )
        == 0
    )
    written = json.loads((tmp_path / "cmp.json").read_text())
    (difference,) = written["model_differences"]
    page = (tmp_path / "cmp.md").read_text()
    for text in (difference, page):
        assert "models differ" in text
        assert f"{arm.model.model_id}@{arm.model.revision}" in text
        assert f"{arm.model.model_id}@newer" in text and "fp16" in text
    assert "not a like-for-like" in page

    same = tmp_path / "same"
    assert (
        main(
            [
                "compare",
                str(tmp_path / "base.json"),
                str(tmp_path / "base.json"),
                "--out",
                str(same),
            ]
        )
        == 0
    )
    assert "models differ" not in (tmp_path / "same.md").read_text()
