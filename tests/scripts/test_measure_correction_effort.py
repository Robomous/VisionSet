"""The correction-effort protocol recovers known effects and refuses to claim without evidence.

Every study here is synthetic and generated at run time with a fixed seed, so the
effects are known exactly: assisted minus baseline, per frame, in expectation.
"""

from __future__ import annotations

import copy
import functools
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any

import pytest
from scripts.measure_correction_effort import (
    CorrectionEffortError,
    Protocol,
    analyse,
    compare,
    derive_thresholds,
    main,
    paired_summary,
    parse_inputs,
    synthesize,
)

FAST = Protocol(resamples=400)


def _report(doc: dict[str, Any], protocol: Protocol = FAST) -> dict[str, Any]:
    sessions, runtime = parse_inputs([("study.json", doc)])
    digest = hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
    return analyse(sessions, runtime, protocol, [{"name": "study.json", "sha256": digest}])


def _write(path: Path, doc: dict[str, Any]) -> Path:
    path.write_text(json.dumps(doc))
    return path


def _frame(frame: str, seconds: float, accuracy: float | None = 0.95, **extra: Any) -> dict:
    return {
        "frame": frame,
        "seconds": seconds,
        "interactions": 3,
        "corrections": {"edit": 1},
        "accepted": accuracy is not None,
        "accuracy": accuracy,
        **extra,
    }


def _session(name: str, arm: str, frames: list[dict]) -> dict:
    return {
        "session": name,
        "arm": arm,
        "reviewer": f"r-{name}",
        "device": "synthetic-device",
        "runtime": "synthetic-runtime",
        "frames": frames,
    }


def test_the_cli_reports_a_known_improvement_with_its_sample_and_runtime(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    study = tmp_path / "study.json"
    assert (
        main(["synthesize", "--out", str(study), "--frames", "90", "--seconds-effect", "-5"]) == 0
    )
    stem = tmp_path / "out" / "report"
    assert main(["report", str(study), "--out", str(stem), "--resamples", "400"]) == 0

    report = json.loads(stem.with_suffix(".json").read_text())
    assert report["claim"] == {"status": "improvement", "metric": "seconds", "reasons": []}
    for arm in ("baseline", "assisted"):
        summary = report["arms"][arm]
        assert summary["sessions"] == 3 and summary["frames"] == 90
        assert summary["accepted"] + summary["rejected"] == 90
        assert summary["seconds_per_accepted_frame"]["ci"] is not None
    seconds = report["paired"]["metrics"]["seconds"]
    assert seconds["ci"][0] <= -5 <= seconds["ci"][1]
    assert report["devices"] == [
        {"arm": arm, "device": "synthetic-device", "runtime": "synthetic-runtime", "sessions": 3}
        for arm in ("assisted", "baseline")
    ]
    assert {(r["metric"], r["unit"], r["n"]) for r in report["runtime"]} == {
        ("browser_latency", "ms", 40),
        ("server_latency", "ms", 40),
        ("cancellation_latency", "ms", 40),
        ("peak_memory", "MiB", 40),
    }
    assert report["inputs"][0]["name"] == "study.json"
    assert "`improvement` on seconds" in stem.with_suffix(".md").read_text()
    assert "improvement" in capsys.readouterr().out


def test_the_same_seed_writes_the_same_bytes_and_another_seed_does_not(tmp_path: Path) -> None:
    study = _write(tmp_path / "study.json", synthesize(7, seconds_effect=-3))
    stem = tmp_path / "report"

    def run(seed: str) -> bytes:
        args = ["report", str(study), "--out", str(stem), "--resamples", "400"]
        assert main([*args, "--seed", seed]) == 0
        return stem.with_suffix(".json").read_bytes()

    first = run("11")
    assert run("11") == first
    other = json.loads(run("12"))
    again = json.loads(first)
    assert (
        other["paired"]["metrics"]["seconds"]["ci"] != again["paired"]["metrics"]["seconds"]["ci"]
    )
    assert synthesize(3) == synthesize(3) != synthesize(4)


def test_a_report_is_the_same_bytes_from_any_directory_and_names_no_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outputs = []
    for place in ("one", "two/deeper"):
        where = tmp_path / place
        where.mkdir(parents=True)
        _write(where / "study.json", synthesize(7, seconds_effect=-3))
        monkeypatch.chdir(tmp_path)
        args = ["report", str(where / "study.json"), "--out", str(where / "report")]
        assert main([*args, "--resamples", "400"]) == 0
        outputs.append((where / "report.json").read_bytes())
    assert outputs[0] == outputs[1]
    text = outputs[0].decode()
    assert str(tmp_path) not in text and os.sep + "home" not in text
    command = json.loads(text)["command"]
    assert "report study.json --out report" in command


def test_known_rejected_frames_give_exact_per_accepted_frame_values() -> None:
    frames = [
        _frame("f1", 10.0, interactions=2, corrections={"edit": 1}),
        _frame("f2", 30.0, accuracy=None, interactions=4, corrections={"add": 2}),
        _frame("f3", 20.0, interactions=6, corrections={}),
        _frame("f4", 60.0, interactions=0, corrections={"delete": 3}),
    ]
    summary = _report({"schema": 1, "sessions": [_session("b", "baseline", frames)]})["arms"][
        "baseline"
    ]
    assert (summary["accepted"], summary["rejected"]) == (3, 1)
    assert summary["seconds_per_accepted_frame"]["value"] == 40
    assert summary["interactions_per_accepted_frame"]["value"] == 4
    assert summary["corrections_per_accepted_frame"]["value"] == 2
    assert summary["corrections_by_kind_per_accepted_frame"] == {
        "edit": round(1 / 3, 4),
        "delete": 1,
        "reclassify": 0,
        "add": round(2 / 3, 4),
    }
    assert summary["median_seconds_accepted"] == 20


@pytest.mark.parametrize(("shift", "direction"), [(-0.02, "unfavourable"), (0.02, "favourable")])
def test_the_accuracy_direction_follows_higher_is_better(shift: float, direction: str) -> None:
    doc = synthesize(5, frames=90, accuracy_shift=shift, reject_rate=0.0, runtime_samples=0)
    paired = _report(doc, Protocol(resamples=400, quality_bar=0.8))["paired"]["metrics"]
    assert paired["accuracy"]["direction"] == direction


@pytest.mark.parametrize("effect", [-5.0, 0.0])
def test_the_paired_interval_covers_the_true_effect(effect: float) -> None:
    covered = 0
    for seed in range(40):
        sessions, _ = parse_inputs([("s", synthesize(seed, seconds_effect=effect))])
        ci = paired_summary(sessions, FAST)["metrics"]["seconds"]["ci"]
        covered += ci[0] <= effect <= ci[1]
    assert covered >= 34, covered


def test_no_effect_rarely_claims() -> None:
    protocol = Protocol(resamples=200)
    claims = [
        _report(synthesize(seed, frames=90, runtime_samples=0), protocol)["claim"]["status"]
        for seed in range(40)
    ].count("improvement")
    assert claims <= 5


LENIENT = {"accuracy_margin": 1.0, "exclusion_margin": 1.0}


def test_a_claim_needs_sample_direction_and_quality() -> None:
    for kwargs, overrides, reasons in [
        (
            {"frames": 12, "seconds_effect": -8},
            LENIENT,
            ["matched frames, below the minimum of 30"],
        ),
        (
            {"frames": 90, "seconds_effect": 5},
            LENIENT,
            ["does not exclude zero in the assisted arm's favour"],
        ),
        (
            {"frames": 90, "seconds_effect": 0},
            LENIENT,
            ["does not exclude zero in the assisted arm's favour"],
        ),
        (
            {"frames": 90, "seconds_effect": -5, "sessions_per_arm": 2},
            LENIENT,
            ["baseline has 2 sessions", "assisted has 2 sessions"],
        ),
        (
            {"frames": 90, "seconds_effect": -5, "accuracy_shift": -0.03},
            {"exclusion_margin": 1.0},
            ["accuracy at matched quality is not shown within 0.02"],
        ),
        (
            {"frames": 120, "seconds_effect": -5, "accuracy_shift": -0.045},
            {"accuracy_margin": 1.0},
            ["the assisted arm fails the quality bar on"],
        ),
    ]:
        doc = synthesize(5, reject_rate=0.0, runtime_samples=0, **kwargs)
        claim = _report(doc, Protocol(resamples=400, **overrides))["claim"]
        assert claim["status"] == "no_claim"
        assert len(claim["reasons"]) == len(reasons), claim
        for expected, actual in zip(reasons, claim["reasons"], strict=True):
            assert expected in actual


def test_a_true_effect_is_claimed() -> None:
    doc = synthesize(5, frames=90, seconds_effect=-5, reject_rate=0.0, runtime_samples=0)
    assert _report(doc)["claim"] == {"status": "improvement", "metric": "seconds", "reasons": []}


def test_a_wrong_direction_is_reported_as_unfavourable() -> None:
    report = _report(synthesize(5, frames=90, seconds_effect=5))
    assert report["paired"]["metrics"]["seconds"]["direction"] == "unfavourable"


def test_only_frames_meeting_the_quality_bar_are_compared() -> None:
    base = [_frame(f"f{i}", 20.0) for i in range(40)]
    fast_but_poor = [_frame(f"f{i}", 5.0, accuracy=0.6) for i in range(10)]
    same = [_frame(f"f{i}", 20.0) for i in range(10, 40)]
    doc = {
        "schema": 1,
        "sessions": [_session(f"b{k}", "baseline", base[k::3]) for k in range(3)]
        + [_session(f"a{k}", "assisted", (fast_but_poor + same)[k::3]) for k in range(3)],
    }
    report = _report(doc)
    assert report["paired"]["frames"] == 30
    assert report["paired"]["excluded"] == {"baseline": 0, "assisted": 10}
    assert report["paired"]["metrics"]["seconds"]["mean_delta"] == 0
    assert report["arms"]["assisted"]["below_quality_bar"] == 10
    assert report["claim"]["status"] == "no_claim"
    lenient = _report(doc, Protocol(resamples=400, quality_bar=0.5))
    assert lenient["paired"]["frames"] == 40


def test_frames_are_paired_by_id_not_by_position() -> None:
    base = [_frame(f"f{i}", 10.0 * i + 5) for i in range(10)]
    assisted = [_frame(f"f{i}", 10.0 * i + 3) for i in reversed(range(10))]
    doc = {
        "schema": 1,
        "sessions": [_session("b", "baseline", base), _session("a", "assisted", assisted)],
    }
    seconds = _report(doc)["paired"]["metrics"]["seconds"]
    assert seconds["mean_delta"] == seconds["median_delta"] == -2
    assert seconds["ci"] == [-2, -2]


def _invalid(mutate: Any) -> dict[str, Any]:
    doc = copy.deepcopy(
        {
            "schema": 1,
            "sessions": [
                _session("b", "baseline", [_frame("f1", 10.0), _frame("f2", 12.0)]),
                _session("a", "assisted", [_frame("f1", 9.0), _frame("f2", 11.0)]),
            ],
            "runtime": [
                {
                    "metric": "server_latency",
                    "unit": "ms",
                    "device": "d",
                    "runtime": "r",
                    "source": "synthetic",
                    "values": [1.0, 2.0],
                }
            ],
        }
    )
    mutate(doc)
    return doc


def _set(path: str, value: Any) -> Any:
    def mutate(doc: dict[str, Any]) -> None:
        *head, last = path.split(".")
        node: Any = doc
        for key in head:
            node = node[int(key)] if key.isdigit() else node[key]
        node[int(last) if last.isdigit() else last] = value

    return mutate


INVALID = [
    ("schema", _set("schema", 2), "unknown schema 2"),
    ("empty", lambda d: d.update(sessions=[], runtime=[]), "empty sample"),
    ("no frames", _set("sessions.0.frames", []), "has no frames"),
    ("negative time", _set("sessions.0.frames.0.seconds", -1), "must be finite and not negative"),
    ("nan time", _set("sessions.0.frames.0.seconds", float("nan")), "must be finite"),
    ("inf latency", _set("runtime.0.values.1", float("inf")), "must be finite"),
    (
        "negative memory",
        lambda d: d["runtime"][0].update(metric="peak_memory", unit="MiB", values=[-5.0]),
        "must be finite and not negative",
    ),
    ("empty runtime", _set("runtime.0.values", []), "has no values"),
    ("unit", _set("runtime.0.unit", "s"), "unit for server_latency must be ms"),
    ("metric", _set("runtime.0.metric", "fps"), "metric must be one of"),
    ("arm", _set("sessions.1.arm", "model"), "arm must be one of baseline, assisted"),
    ("no accuracy", _set("sessions.0.frames.0.accuracy", None), "accepted without an accuracy"),
    ("accuracy range", _set("sessions.0.frames.0.accuracy", 1.5), "within [0, 1]"),
    ("duplicate frame", _set("sessions.0.frames.1.frame", "f1"), "lists frame 'f1' twice"),
    ("duplicate session", _set("sessions.1.session", "b"), "session ids appear twice: b"),
    (
        "unmatched",
        _set("sessions.1.frames.1.frame", "f9"),
        "2 frames were reviewed in only one arm",
    ),
    ("count", _set("sessions.0.frames.0.interactions", 1.5), "non-negative integer"),
    ("kind", _set("sessions.0.frames.0.corrections", {"move": 1}), "unknown keys: move"),
    ("bool", _set("sessions.0.frames.0.accepted", "yes"), "must be true or false"),
    ("missing", lambda d: d["sessions"][0].pop("device"), "is missing: device"),
]


def test_invalid_input_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for case0, (mutate, message) in enumerate([c[1:] for c in INVALID]):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        doc = _invalid(mutate)
        with pytest.raises(CorrectionEffortError) as raised:
            parse_inputs([("study.json", doc)])
        assert message in str(raised.value)

        path = case_dir / "study.json"
        path.write_text(json.dumps(doc, allow_nan=True))
        assert main(["report", str(path), "--out", str(case_dir / "r")]) == 2
        assert message in capsys.readouterr().err
        assert not (case_dir / "r.json").exists()


def test_a_missing_or_malformed_file_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["report", str(tmp_path / "absent.json"), "--out", str(tmp_path / "r")]) == 2
    (tmp_path / "bad.json").write_text("{")
    assert main(["report", str(tmp_path / "bad.json"), "--out", str(tmp_path / "r")]) == 2
    err = capsys.readouterr().err
    assert "absent.json: no such file" in err and "bad.json: not JSON" in err


def test_runtime_is_summarised_separately_from_review_effort() -> None:
    doc = synthesize(2)
    runtime_only = {"schema": 1, "runtime": doc["runtime"]}
    runtime_only["runtime"][0]["values"] = runtime_only["runtime"][0]["values"][:5]
    report = _report(runtime_only)
    assert report["arms"] == {} and report["paired"]["frames"] == 0
    assert report["claim"]["status"] == "no_claim"
    rows = {r["metric"]: r for r in report["runtime"]}
    assert len(rows) == 4
    assert rows["browser_latency"]["n"] == 5 and not rows["browser_latency"]["sufficient"]
    assert all(rows[m]["sufficient"] for m in rows if m != "browser_latency")
    effort_only = _report({"schema": 1, "sessions": doc["sessions"]})
    assert effort_only["runtime"] == [] and effort_only["arms"]


@functools.cache
def _measured(factor: float, seeds: range) -> list[tuple[str, dict[str, Any]]]:
    runs = []
    for seed in seeds:
        doc = synthesize(seed, frames=90, seconds_effect=-5)
        for session in doc["sessions"]:
            for frame in session["frames"]:
                frame["seconds"] *= factor
        runs.append((f"run{seed}.json", _report(doc)))
    return runs


def _runs(factor: float = 1.0, seeds: range = range(1, 4)) -> list[tuple[str, dict[str, Any]]]:
    return copy.deepcopy(_measured(factor, seeds))


def test_thresholds_come_from_repeat_runs_and_hold_a_new_one() -> None:
    thresholds = derive_thresholds(_runs())
    limits = thresholds["limits"]
    assert thresholds["runs"] == 3
    seconds = limits["assisted.seconds_per_accepted_frame"]
    assert seconds["better"] == "lower" and len(seconds["measured"]) == 3
    assert seconds["limit"] == pytest.approx(max(seconds["measured"]) * seconds["spread"], abs=1e-3)
    assert limits["baseline.accuracy"]["better"] == "higher"
    assert any(key.startswith("runtime.peak_memory.") for key in limits)

    [(_, fresh)] = _runs(seeds=range(4, 5))
    assert compare(fresh, thresholds) == []
    [(_, slow)] = _runs(factor=2.0, seeds=range(4, 5))
    breaches = compare(slow, thresholds)
    assert any(b.startswith("assisted.seconds_per_accepted_frame") for b in breaches)


def test_a_report_too_small_to_measure_breaches_rather_than_passes() -> None:
    thresholds = derive_thresholds(_runs())
    small = _report(synthesize(4, frames=12, seconds_effect=-5))
    breaches = compare(small, thresholds)
    assert "assisted.seconds_per_accepted_frame has a threshold and no sufficient sample" in (
        " ".join(breaches)
    )


def test_threshold_limits_are_the_worst_run_widened_by_the_spread() -> None:
    limits = derive_thresholds(_runs())["limits"]
    accuracy = limits["assisted.accuracy"]
    low, high = min(accuracy["measured"]), max(accuracy["measured"])
    assert high > low
    assert accuracy["spread_kind"] == "difference"
    assert accuracy["limit"] == pytest.approx(low - (high - low), abs=1e-4)
    exclusion = limits["baseline.exclusion_rate"]
    low, high = min(exclusion["measured"]), max(exclusion["measured"])
    assert 0 < low < high
    assert exclusion["spread_kind"] == "difference"
    assert exclusion["limit"] == pytest.approx(high + (high - low), abs=1e-4)


def test_thresholds_refuse_repeated_inputs_and_mixed_setups() -> None:
    [(_, report)] = _runs(seeds=range(1, 2))
    copies = [(f"copy{i}.json", copy.deepcopy(report)) for i in range(3)]
    with pytest.raises(CorrectionEffortError, match="measured the same inputs as copy0.json"):
        derive_thresholds(copies)
    runs = _runs()
    runs[2][1]["devices"][0]["device"] = "another-device"
    with pytest.raises(CorrectionEffortError, match="different devices or runtimes"):
        derive_thresholds(runs)
    runs = _runs()
    runs[1][1]["inputs"] = []
    with pytest.raises(CorrectionEffortError, match="run2.json: records no input digests"):
        derive_thresholds(runs)


def test_thresholds_refuse_too_few_runs_and_mixed_protocols() -> None:
    with pytest.raises(CorrectionEffortError, match="at least 3 repeat runs"):
        derive_thresholds(_runs(seeds=range(1, 3)))
    with pytest.raises(CorrectionEffortError, match="at least 3 runs"):
        derive_thresholds(_runs(), min_runs=2)
    runs = _runs()
    runs[0][1]["protocol"]["quality_bar"] = 0.5
    with pytest.raises(CorrectionEffortError, match="different protocols"):
        derive_thresholds(runs)
    with pytest.raises(CorrectionEffortError, match="protocol quality_bar"):
        compare(_runs()[0][1], {**derive_thresholds(_runs()), "protocol": runs[0][1]["protocol"]})


def test_compare_exits_1_past_a_threshold_and_0_within(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reports = []
    for seed in (1, 2, 3):
        study = _write(tmp_path / f"s{seed}.json", synthesize(seed, frames=90, seconds_effect=-5))
        stem = tmp_path / f"r{seed}"
        assert main(["report", str(study), "--out", str(stem), "--resamples", "400"]) == 0
        reports.append(str(stem.with_suffix(".json")))
    limits = tmp_path / "thresholds.json"
    assert main(["thresholds", *reports, "--out", str(limits)]) == 0
    assert main(["thresholds", *reports[:2], "--out", str(tmp_path / "t2.json")]) == 2

    def check(doc: dict[str, Any]) -> int:
        study = _write(tmp_path / "candidate.json", doc)
        out = ["--out", str(tmp_path / "new"), "--resamples", "400", "--compare", str(limits)]
        return main(["report", str(study), *out])

    assert check(synthesize(1, frames=90, seconds_effect=-5)) == 0
    slow = synthesize(1, frames=90, seconds_effect=-5)
    for session in slow["sessions"]:
        for frame in session["frames"]:
            frame["seconds"] *= 3
    assert check(slow) == 1
    assert "over threshold: assisted.seconds_per_accepted_frame" in capsys.readouterr().out
    assert main(["report", reports[0], "--out", str(tmp_path / "x"), "--compare", str(limits)]) == 2
    clash = ["report", str(tmp_path / "candidate.json"), "--out", str(limits.with_suffix(""))]
    assert main([*clash, "--compare", str(limits)]) == 2


def test_a_margin_that_would_switch_a_quality_gate_off_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    study = tmp_path / "study.json"
    synth = ["--frames", "150", "--seconds-effect", "-5", "--accuracy-shift", "-0.04"]
    assert main(["synthesize", "--out", str(study), *synth]) == 0
    out = ["--out", str(tmp_path / "r"), "--resamples", "400"]
    assert main(["report", str(study), *out]) == 0
    assert json.loads((tmp_path / "r.json").read_text())["claim"]["status"] == "no_claim"
    for flag in ("--accuracy-margin", "--exclusion-margin"):
        for value in ("nan", "inf", "-0.1", "1.5"):
            assert main(["report", str(study), *out, flag, value]) == 2, (flag, value)
            assert "must be a finite number within [0, 1]" in capsys.readouterr().err
            with pytest.raises(CorrectionEffortError):
                Protocol(**{flag[2:].replace("-", "_"): float(value)}).check()
    assert not math.isnan(Protocol().accuracy_margin)


def test_no_output_may_overwrite_an_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    study = _write(tmp_path / "sessions.json", synthesize(1, frames=90, seconds_effect=-5))
    before = study.read_bytes()
    assert main(["report", str(study), "--out", str(tmp_path / "sessions")]) == 2
    notes = _write(tmp_path / "notes.md", {"schema": 1})
    assert main(["report", str(study), str(notes), "--out", str(tmp_path / "notes")]) == 2
    assert study.read_bytes() == before

    reports = []
    for seed in (1, 2, 3):
        doc = _write(tmp_path / f"s{seed}.json", synthesize(seed, frames=90, seconds_effect=-5))
        stem = tmp_path / f"r{seed}"
        assert main(["report", str(doc), "--out", str(stem), "--resamples", "400"]) == 0
        reports.append(stem.with_suffix(".json"))
    first = reports[0].read_bytes()
    assert main(["thresholds", *map(str, reports), "--out", str(reports[0])]) == 2
    assert reports[0].read_bytes() == first
    limits = tmp_path / "limits.json"
    assert main(["thresholds", *map(str, reports), "--out", str(limits)]) == 0
    clash = ["report", str(tmp_path / "s1.json"), "--out", str(tmp_path / "limits")]
    assert main([*clash, "--compare", str(limits)]) == 2
    assert capsys.readouterr().err.count("would overwrite an input") == 4


def test_a_malformed_file_exits_2_not_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for case0, (command, content, message) in enumerate(
        [
            ("compare", {"schema": 1, "limits": {}}, "thresholds: has no protocol"),
            ("compare", [], "not a schema 1 thresholds file"),
            (
                "compare",
                {
                    "schema": 1,
                    "protocol": dict.fromkeys(
                        ("quality_bar", "min_pairs", "min_sessions", "runtime_min_samples"), 1
                    ),
                    "limits": {"x": {"better": "lower"}},
                },
                "limit x needs better and a finite limit",
            ),
            ("thresholds", {"schema": 1}, "bad.json: has no protocol"),
            ("thresholds", [], "bad.json: not a schema 1 report"),
            ("input", "HUGE", "is too large to be a finite number"),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        study = _write(case_dir / "s1.json", synthesize(1, frames=90, seconds_effect=-5))
        bad = case_dir / "bad.json"
        if content == "HUGE":
            doc = json.loads(study.read_text())
            doc["sessions"][0]["frames"][0]["seconds"] = 10**400
            bad.write_text(json.dumps(doc))
        else:
            _write(bad, content)
        out = ["--out", str(case_dir / "out"), "--resamples", "400"]
        if command == "compare":
            argv = ["report", str(study), *out, "--compare", str(bad)]
        elif command == "thresholds":
            reports = []
            for name, report in _runs()[:2]:
                reports.append(str(_write(case_dir / name, report)))
            argv = ["thresholds", *reports, str(bad), "--out", str(case_dir / "t.json")]
        else:
            argv = ["report", str(bad), *out]
        assert main(argv) == 2
        assert message in capsys.readouterr().err
