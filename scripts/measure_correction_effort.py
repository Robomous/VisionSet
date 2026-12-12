"""Measure human correction effort, and inference runtime, from recorded review sessions.

Reads review-session documents (human-timed or synthetic), compares a baseline
arm with an assisted arm frame by frame at matched quality, and writes a JSON
report and a Markdown table. Every interval is a percentile bootstrap with a
fixed seed, so the same inputs always produce the same report. Runtime samples
(browser latency, server latency, peak memory, cancellation latency) are
summarised separately and never mixed into the human figures.

Usage:
    uv run python scripts/measure_correction_effort.py synthesize --out sessions.json
    uv run python scripts/measure_correction_effort.py report sessions.json --out report
    uv run python scripts/measure_correction_effort.py thresholds r1.json r2.json r3.json \
        --out thresholds.json
    uv run python scripts/measure_correction_effort.py report sessions.json --out report \
        --compare thresholds.json

See docs/content/performance.md#measuring-human-correction-effort for the protocol.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import shlex
import statistics
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path
from typing import Any

INPUT_SCHEMA = 1
REPORT_SCHEMA = 1
THRESHOLDS_SCHEMA = 1
ARMS = ("baseline", "assisted")
CORRECTION_KINDS = ("edit", "delete", "reclassify", "add")
RUNTIME_UNITS = {
    "browser_latency": "ms",
    "server_latency": "ms",
    "cancellation_latency": "ms",
    "peak_memory": "MiB",
}
PAIRED_METRICS = ("seconds", "interactions", "corrections", "accuracy")
HIGHER_IS_BETTER = {"accuracy"}
BOUNDED = {"accuracy", "exclusion_rate"}
SESSION_KEYS = {"session", "arm", "reviewer", "device", "runtime", "frames"}
FRAME_KEYS = {"frame", "seconds", "interactions", "corrections", "accepted", "accuracy"}
RUNTIME_KEYS = {"metric", "unit", "device", "runtime", "source", "values"}
DIGITS = 4


class CorrectionEffortError(ValueError):
    """Input that the protocol cannot measure; the message names what is wrong."""


@dataclass(frozen=True)
class Protocol:
    quality_bar: float = 0.9
    accuracy_margin: float = 0.02
    exclusion_margin: float = 0.05
    min_pairs: int = 30
    min_sessions: int = 3
    runtime_min_samples: int = 30
    primary: str = "seconds"
    confidence: float = 0.95
    resamples: int = 2000
    seed: int = 1786

    def check(self) -> None:
        if not 0.0 <= self.quality_bar <= 1.0:
            raise CorrectionEffortError("quality bar must be within [0, 1]")
        if self.primary not in PAIRED_METRICS or self.primary == "accuracy":
            raise CorrectionEffortError(
                "primary metric must be seconds, interactions or corrections"
            )
        if not 0.5 <= self.confidence < 1.0:
            raise CorrectionEffortError("confidence must be within [0.5, 1)")
        if self.resamples < 100:
            raise CorrectionEffortError("at least 100 bootstrap resamples are required")
        if self.min_pairs < 2 or self.min_sessions < 1 or self.runtime_min_samples < 2:
            raise CorrectionEffortError(
                "minimum sample sizes must be at least 2 frames, 1 session and 2 runtime values"
            )
        for name in ("accuracy_margin", "exclusion_margin"):
            if not 0.0 <= getattr(self, name) <= 1.0:
                raise CorrectionEffortError(f"{name} must be a finite number within [0, 1]")


@dataclass(frozen=True)
class Frame:
    frame: str
    seconds: float
    interactions: int
    corrections: dict[str, int]
    accepted: bool
    accuracy: float | None

    @property
    def total_corrections(self) -> int:
        return sum(self.corrections.values())


@dataclass(frozen=True)
class Session:
    session: str
    arm: str
    reviewer: str
    device: str
    runtime: str
    frames: tuple[Frame, ...]


@dataclass(frozen=True)
class RuntimeSample:
    metric: str
    unit: str
    device: str
    runtime: str
    source: str
    values: tuple[float, ...]


# --- validation -------------------------------------------------------------------------


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CorrectionEffortError(f"{where} must be a non-empty string")
    return value


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise CorrectionEffortError(f"{where} must be a number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise CorrectionEffortError(f"{where} is too large to be a finite number") from exc
    if not math.isfinite(number) or number < 0:
        raise CorrectionEffortError(f"{where} must be finite and not negative, got {number}")
    return number


def _count(value: Any, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise CorrectionEffortError(f"{where} must be a non-negative integer")
    return value


def _keys(record: Any, allowed: set[str], required: set[str], where: str) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise CorrectionEffortError(f"{where} must be an object")
    unknown = sorted(set(record) - allowed)
    if unknown:
        raise CorrectionEffortError(f"{where} has unknown keys: {', '.join(unknown)}")
    missing = sorted(required - set(record))
    if missing:
        raise CorrectionEffortError(f"{where} is missing: {', '.join(missing)}")
    return record


def _frame(raw: Any, where: str) -> Frame:
    record = _keys(raw, FRAME_KEYS, FRAME_KEYS - {"accuracy"}, where)
    corrections = _keys(record["corrections"], set(CORRECTION_KINDS), set(), f"{where}.corrections")
    accepted = record["accepted"]
    if not isinstance(accepted, bool):
        raise CorrectionEffortError(f"{where}.accepted must be true or false")
    accuracy = record.get("accuracy")
    if accuracy is None:
        if accepted:
            raise CorrectionEffortError(f"{where} is accepted without an accuracy")
    else:
        accuracy = _number(accuracy, f"{where}.accuracy")
        if accuracy > 1.0:
            raise CorrectionEffortError(f"{where}.accuracy must be within [0, 1]")
    return Frame(
        frame=_text(record["frame"], f"{where}.frame"),
        seconds=_number(record["seconds"], f"{where}.seconds"),
        interactions=_count(record["interactions"], f"{where}.interactions"),
        corrections={
            kind: _count(corrections.get(kind, 0), f"{where}.corrections.{kind}")
            for kind in CORRECTION_KINDS
        },
        accepted=accepted,
        accuracy=accuracy,
    )


def _session(raw: Any, where: str) -> Session:
    record = _keys(raw, SESSION_KEYS, SESSION_KEYS, where)
    arm = record["arm"]
    if arm not in ARMS:
        raise CorrectionEffortError(f"{where}.arm must be one of {', '.join(ARMS)}, got {arm!r}")
    if not isinstance(record["frames"], list) or not record["frames"]:
        raise CorrectionEffortError(f"{where} has no frames")
    frames = tuple(_frame(f, f"{where}.frames[{i}]") for i, f in enumerate(record["frames"]))
    seen: set[str] = set()
    for frame in frames:
        if frame.frame in seen:
            raise CorrectionEffortError(f"{where} lists frame {frame.frame!r} twice")
        seen.add(frame.frame)
    return Session(
        session=_text(record["session"], f"{where}.session"),
        arm=arm,
        reviewer=_text(record["reviewer"], f"{where}.reviewer"),
        device=_text(record["device"], f"{where}.device"),
        runtime=_text(record["runtime"], f"{where}.runtime"),
        frames=frames,
    )


def _runtime(raw: Any, where: str) -> RuntimeSample:
    record = _keys(raw, RUNTIME_KEYS, RUNTIME_KEYS, where)
    metric = record["metric"]
    if metric not in RUNTIME_UNITS:
        raise CorrectionEffortError(
            f"{where}.metric must be one of {', '.join(sorted(RUNTIME_UNITS))}, got {metric!r}"
        )
    if record["unit"] != RUNTIME_UNITS[metric]:
        raise CorrectionEffortError(f"{where}.unit for {metric} must be {RUNTIME_UNITS[metric]}")
    values = record["values"]
    if not isinstance(values, list) or not values:
        raise CorrectionEffortError(f"{where} has no values")
    return RuntimeSample(
        metric=metric,
        unit=record["unit"],
        device=_text(record["device"], f"{where}.device"),
        runtime=_text(record["runtime"], f"{where}.runtime"),
        source=_text(record["source"], f"{where}.source"),
        values=tuple(_number(v, f"{where}.values[{i}]") for i, v in enumerate(values)),
    )


def parse_inputs(
    documents: Sequence[tuple[str, Any]],
) -> tuple[list[Session], list[RuntimeSample]]:
    """Validate ``(name, document)`` pairs; raise :class:`CorrectionEffortError` on any defect."""
    sessions: list[Session] = []
    runtime: list[RuntimeSample] = []
    for name, doc in documents:
        record = _keys(doc, {"schema", "sessions", "runtime"}, {"schema"}, name)
        if record["schema"] != INPUT_SCHEMA:
            raise CorrectionEffortError(
                f"{name}: unknown schema {record['schema']!r}, expected {INPUT_SCHEMA}"
            )
        for key in ("sessions", "runtime"):
            if not isinstance(record.get(key, []), list):
                raise CorrectionEffortError(f"{name}.{key} must be a list")
        sessions += [
            _session(s, f"{name}.sessions[{i}]") for i, s in enumerate(doc.get("sessions", []))
        ]
        runtime += [
            _runtime(r, f"{name}.runtime[{i}]") for i, r in enumerate(doc.get("runtime", []))
        ]
    if not sessions and not runtime:
        raise CorrectionEffortError("empty sample: no review sessions and no runtime samples")
    ids = [s.session for s in sessions]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise CorrectionEffortError(f"session ids appear twice: {', '.join(duplicates)}")
    arms = {s.arm for s in sessions}
    if arms == set(ARMS):
        frames = {
            arm: {f.frame for s in sessions if s.arm == arm for f in s.frames} for arm in ARMS
        }
        unmatched = sorted(frames["baseline"] ^ frames["assisted"])
        if unmatched:
            shown = ", ".join(unmatched[:5]) + (" ..." if len(unmatched) > 5 else "")
            raise CorrectionEffortError(
                f"{len(unmatched)} frames were reviewed in only one arm: {shown}"
            )
    return sessions, runtime


# --- statistics --------------------------------------------------------------------------


def _quantile(ordered: Sequence[float], q: float) -> float:
    position = (len(ordered) - 1) * q
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, DIGITS)


def bootstrap(
    rows: Sequence[Any],
    statistic: Callable[[Sequence[Any]], float],
    protocol: Protocol,
    label: str,
) -> list[float] | None:
    """A percentile interval, seeded from the protocol seed and the statistic's label."""
    if len(rows) < 2:
        return None
    rng = random.Random(f"{protocol.seed}:{label}")
    n = len(rows)
    estimates = sorted(
        statistic([rows[rng.randrange(n)] for _ in range(n)]) for _ in range(protocol.resamples)
    )
    if not all(math.isfinite(e) for e in estimates):
        return None
    tail = (1.0 - protocol.confidence) / 2.0
    return [
        round(_quantile(estimates, tail), DIGITS),
        round(_quantile(estimates, 1.0 - tail), DIGITS),
    ]


def _ratio(numerator: Callable[[Frame], float]) -> Callable[[Sequence[Frame]], float]:
    def statistic(frames: Sequence[Frame]) -> float:
        accepted = sum(1 for f in frames if f.accepted)
        return sum(numerator(f) for f in frames) / accepted if accepted else math.inf

    return statistic


def _qualifies(frame: Frame, protocol: Protocol) -> bool:
    return frame.accepted and frame.accuracy is not None and frame.accuracy >= protocol.quality_bar


def _value(frame: Frame, metric: str) -> float:
    if metric == "corrections":
        return float(frame.total_corrections)
    if metric == "accuracy":
        return frame.accuracy if frame.accuracy is not None else math.nan
    return float(getattr(frame, metric))


def arm_summary(sessions: Sequence[Session], arm: str, protocol: Protocol) -> dict[str, Any]:
    frames = [f for s in sessions for f in s.frames]
    accepted = [f for f in frames if f.accepted]
    qualifying = [f for f in frames if _qualifies(f, protocol)]
    below_bar = len(accepted) - len(qualifying)
    summary: dict[str, Any] = {
        "sessions": len(sessions),
        "reviewers": len({s.reviewer for s in sessions}),
        "frames": len(frames),
        "accepted": len(accepted),
        "rejected": len(frames) - len(accepted),
        "below_quality_bar": below_bar,
        "qualifying": len(qualifying),
        "exclusion_rate": _round((len(frames) - len(qualifying)) / len(frames)),
        "sufficient": len(sessions) >= protocol.min_sessions
        and len(qualifying) >= protocol.min_pairs,
    }
    for metric in ("seconds", "interactions", "corrections"):
        statistic = _ratio(partial(_value, metric=metric))
        point = statistic(frames)
        summary[f"{metric}_per_accepted_frame"] = {
            "value": _round(point) if math.isfinite(point) else None,
            "ci": bootstrap(frames, statistic, protocol, f"{arm}:{metric}") if accepted else None,
        }
    summary["corrections_by_kind_per_accepted_frame"] = {
        kind: _round(sum(f.corrections[kind] for f in frames) / len(accepted)) if accepted else None
        for kind in CORRECTION_KINDS
    }
    seconds = sorted(f.seconds for f in accepted)
    summary["median_seconds_accepted"] = _round(statistics.median(seconds)) if seconds else None
    scores = [f.accuracy for f in qualifying if f.accuracy is not None]
    summary["accuracy_qualifying"] = {
        "mean": _round(statistics.fmean(scores)) if scores else None,
        "ci": bootstrap(scores, statistics.fmean, protocol, f"{arm}:accuracy"),
    }
    return summary


def _per_frame(sessions: Sequence[Session], arm: str, protocol: Protocol) -> dict[str, list[Frame]]:
    out: dict[str, list[Frame]] = {}
    for session in sessions:
        if session.arm != arm:
            continue
        for frame in session.frames:
            if _qualifies(frame, protocol):
                out.setdefault(frame.frame, []).append(frame)
    return out


def _direction(ci: list[float] | None, metric: str) -> str:
    if ci is None:
        return "inconclusive"
    favourable = (ci[0] > 0) if metric in HIGHER_IS_BETTER else (ci[1] < 0)
    unfavourable = (ci[1] < 0) if metric in HIGHER_IS_BETTER else (ci[0] > 0)
    return "favourable" if favourable else "unfavourable" if unfavourable else "inconclusive"


def paired_summary(sessions: Sequence[Session], protocol: Protocol) -> dict[str, Any]:
    base = _per_frame(sessions, "baseline", protocol)
    assisted = _per_frame(sessions, "assisted", protocol)
    reviewed = {f.frame for s in sessions for f in s.frames}
    matched = sorted(set(base) & set(assisted))
    metrics: dict[str, Any] = {}
    for metric in PAIRED_METRICS:
        deltas = [
            statistics.fmean(_value(f, metric) for f in assisted[frame])
            - statistics.fmean(_value(f, metric) for f in base[frame])
            for frame in matched
        ]
        ci = bootstrap(deltas, statistics.fmean, protocol, f"paired:{metric}")
        metrics[metric] = {
            "n": len(deltas),
            "mean_delta": _round(statistics.fmean(deltas)) if deltas else None,
            "median_delta": _round(statistics.median(deltas)) if deltas else None,
            "ci": ci,
            "direction": _direction(ci, metric),
        }
    return {
        "frames": len(matched),
        "excluded": {
            "baseline": len(reviewed) - len(base),
            "assisted": len(reviewed) - len(assisted),
        },
        "metrics": metrics,
    }


def runtime_summary(samples: Sequence[RuntimeSample], protocol: Protocol) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str, str], list[float]] = {}
    for sample in samples:
        key = (sample.metric, sample.device, sample.runtime, sample.source)
        groups.setdefault(key, []).extend(sample.values)
    rows = []
    for (metric, device, runtime, source), values in sorted(groups.items()):
        ordered = sorted(values)
        rows.append(
            {
                "metric": metric,
                "unit": RUNTIME_UNITS[metric],
                "device": device,
                "runtime": runtime,
                "source": source,
                "n": len(values),
                "mean": _round(statistics.fmean(values)),
                "median": _round(statistics.median(values)),
                "median_ci": bootstrap(
                    values,
                    statistics.median,
                    protocol,
                    f"runtime:{metric}:{device}:{runtime}:{source}",
                ),
                "p95": _round(_quantile(ordered, 0.95)),
                "max": _round(ordered[-1]),
                "sufficient": len(values) >= protocol.runtime_min_samples,
            }
        )
    return rows


def decide_claim(report: dict[str, Any], protocol: Protocol) -> dict[str, Any]:
    reasons: list[str] = []
    arms = report["arms"]
    missing = [arm for arm in ARMS if arm not in arms]
    if missing:
        reasons.append(f"no {' or '.join(missing)} sessions were measured")
        return {"status": "no_claim", "metric": protocol.primary, "reasons": reasons}
    for arm in ARMS:
        if arms[arm]["sessions"] < protocol.min_sessions:
            reasons.append(
                f"{arm} has {arms[arm]['sessions']} sessions, below the minimum of "
                f"{protocol.min_sessions}"
            )
    paired = report["paired"]
    if paired["frames"] < protocol.min_pairs:
        reasons.append(
            f"{paired['frames']} matched frames, below the minimum of {protocol.min_pairs}"
        )
    primary = paired["metrics"][protocol.primary]
    if primary["direction"] != "favourable":
        reasons.append(
            f"the {protocol.primary} interval {primary['ci']} does not exclude zero in the "
            "assisted arm's favour"
        )
    accuracy = paired["metrics"]["accuracy"]
    if accuracy["ci"] is None or accuracy["ci"][0] < -protocol.accuracy_margin:
        reasons.append(
            f"accuracy at matched quality is not shown within {protocol.accuracy_margin} of the "
            f"baseline (interval {accuracy['ci']})"
        )
    excess = arms["assisted"]["exclusion_rate"] - arms["baseline"]["exclusion_rate"]
    if excess > protocol.exclusion_margin:
        reasons.append(
            f"the assisted arm fails the quality bar on {arms['assisted']['exclusion_rate']} of "
            f"frames against {arms['baseline']['exclusion_rate']}, beyond the "
            f"{protocol.exclusion_margin} margin"
        )
    return {
        "status": "no_claim" if reasons else "improvement",
        "metric": protocol.primary,
        "reasons": reasons,
    }


def analyse(
    sessions: Sequence[Session],
    runtime: Sequence[RuntimeSample],
    protocol: Protocol,
    inputs: Sequence[dict[str, str]] = (),
    command: str = "",
) -> dict[str, Any]:
    protocol.check()
    devices: dict[tuple[str, str, str], int] = {}
    for session in sessions:
        key = (session.arm, session.device, session.runtime)
        devices[key] = devices.get(key, 0) + 1
    report: dict[str, Any] = {
        "schema": REPORT_SCHEMA,
        "protocol": asdict(protocol),
        "inputs": list(inputs),
        "devices": [
            {"arm": arm, "device": device, "runtime": rt, "sessions": n}
            for (arm, device, rt), n in sorted(devices.items())
        ],
        "arms": {
            arm: arm_summary([s for s in sessions if s.arm == arm], arm, protocol)
            for arm in ARMS
            if any(s.arm == arm for s in sessions)
        },
        "paired": paired_summary(sessions, protocol),
        "runtime": runtime_summary(runtime, protocol),
        "command": command,
    }
    report["claim"] = decide_claim(report, protocol)
    return report


# --- thresholds ---------------------------------------------------------------------------

THRESHOLD_PROTOCOL_KEYS = ("quality_bar", "min_pairs", "min_sessions", "runtime_min_samples")


def _protocol_of(name: str, document: Any) -> dict[str, Any]:
    protocol = document.get("protocol") if isinstance(document, dict) else None
    if not isinstance(protocol, dict) or any(k not in protocol for k in THRESHOLD_PROTOCOL_KEYS):
        raise CorrectionEffortError(
            f"{name}: has no protocol naming {', '.join(THRESHOLD_PROTOCOL_KEYS)}"
        )
    return {k: protocol[k] for k in THRESHOLD_PROTOCOL_KEYS}


def _check_report(name: str, report: Any) -> dict[str, tuple[float, str]]:
    if not isinstance(report, dict) or report.get("schema") != REPORT_SCHEMA:
        raise CorrectionEffortError(f"{name}: not a schema {REPORT_SCHEMA} report")
    _protocol_of(name, report)
    try:
        return gated_statistics(report)
    except (KeyError, TypeError, AttributeError) as exc:
        raise CorrectionEffortError(f"{name}: malformed report ({exc!r})") from exc


def _check_thresholds(thresholds: Any) -> dict[str, Any]:
    name = "thresholds"
    if not isinstance(thresholds, dict) or thresholds.get("schema") != THRESHOLDS_SCHEMA:
        raise CorrectionEffortError(f"{name}: not a schema {THRESHOLDS_SCHEMA} thresholds file")
    _protocol_of(name, thresholds)
    limits = thresholds.get("limits")
    if not isinstance(limits, dict) or not limits:
        raise CorrectionEffortError(f"{name}: has no limits")
    for key, limit in limits.items():
        if (
            not isinstance(limit, dict)
            or limit.get("better") not in ("lower", "higher")
            or isinstance(limit.get("limit"), bool)
            or not isinstance(limit.get("limit"), int | float)
            or not math.isfinite(limit["limit"])
        ):
            raise CorrectionEffortError(f"{name}: limit {key} needs better and a finite limit")
    return thresholds


def gated_statistics(report: dict[str, Any]) -> dict[str, tuple[float, str]]:
    """What a release threshold may hold: sufficient arms and runtime groups only."""
    out: dict[str, tuple[float, str]] = {}
    for arm, summary in sorted(report["arms"].items()):
        if not summary["sufficient"]:
            continue
        for metric in ("seconds", "interactions", "corrections"):
            value = summary[f"{metric}_per_accepted_frame"]["value"]
            if value is not None:
                out[f"{arm}.{metric}_per_accepted_frame"] = (value, "lower")
        out[f"{arm}.exclusion_rate"] = (summary["exclusion_rate"], "lower")
        if summary["accuracy_qualifying"]["mean"] is not None:
            out[f"{arm}.accuracy"] = (summary["accuracy_qualifying"]["mean"], "higher")
    for row in report["runtime"]:
        if row["sufficient"]:
            key = f"runtime.{row['metric']}.{row['device']}.{row['runtime']}.{row['source']}"
            out[f"{key}.median"] = (row["median"], "lower")
            out[f"{key}.p95"] = (row["p95"], "lower")
    return out


def derive_thresholds(
    reports: Sequence[tuple[str, dict[str, Any]]], min_runs: int = 3
) -> dict[str, Any]:
    """Limits from repeat runs: the worst run, widened by the run-to-run spread observed."""
    if min_runs < 3:
        raise CorrectionEffortError("thresholds need at least 3 runs to estimate variance")
    if len(reports) < min_runs:
        raise CorrectionEffortError(
            f"{len(reports)} runs given; thresholds need at least {min_runs} repeat runs"
        )
    stats = [(name, _check_report(name, report)) for name, report in reports]
    protocols = {json.dumps(_protocol_of(n, r), sort_keys=True) for n, r in reports}
    if len(protocols) != 1:
        raise CorrectionEffortError("the runs were measured under different protocols")
    seen: dict[frozenset[str], str] = {}
    setups: set[str] = set()
    for name, report in reports:
        inputs = report.get("inputs")
        digests = (
            frozenset(
                i["sha256"]
                for i in inputs
                if isinstance(i, dict) and isinstance(i.get("sha256"), str)
            )
            if isinstance(inputs, list)
            else frozenset()
        )
        if not digests:
            raise CorrectionEffortError(f"{name}: records no input digests")
        if digests in seen:
            raise CorrectionEffortError(
                f"{name} measured the same inputs as {seen[digests]}; repeat runs need new sessions"
            )
        seen[digests] = name
        devices = report.get("devices")
        if not isinstance(devices, list) or not all(isinstance(d, dict) for d in devices):
            raise CorrectionEffortError(f"{name}: malformed report (no devices)")
        setups.add(
            json.dumps(sorted({(d.get("arm"), d.get("device"), d.get("runtime")) for d in devices}))
        )
    if len(setups) != 1:
        raise CorrectionEffortError(
            "the runs were measured on different devices or runtimes; derive thresholds per setup"
        )
    keys = set(stats[0][1])
    for name, measured in stats[1:]:
        if set(measured) != keys:
            differ = sorted(keys ^ set(measured))
            raise CorrectionEffortError(
                f"{name} measured a different set of sufficient statistics: {', '.join(differ)}"
            )
    if not keys:
        raise CorrectionEffortError("no statistic has a sufficient sample in every run")
    limits: dict[str, Any] = {}
    for key in sorted(keys):
        values = [measured[key][0] for _, measured in stats]
        better = stats[0][1][key][1]
        low, high = min(values), max(values)
        metric = key.split(".")[1]
        additive = metric in BOUNDED or low == 0
        spread = high - low if additive else high / low
        if better == "lower":
            limit = high + spread if additive else high * spread
        else:
            limit = low - spread
        limits[key] = {
            "better": better,
            "limit": round(limit, DIGITS),
            "measured": values,
            "spread": round(spread, DIGITS),
            "spread_kind": "difference" if additive else "ratio",
        }
    return {
        "schema": THRESHOLDS_SCHEMA,
        "runs": len(reports),
        "protocol": _protocol_of(reports[0][0], reports[0][1]),
        "limits": limits,
    }


def compare(report: dict[str, Any], thresholds: dict[str, Any]) -> list[str]:
    """Breaches of stored thresholds, including statistics the new report no longer measures."""
    _check_thresholds(thresholds)
    for key in THRESHOLD_PROTOCOL_KEYS:
        if thresholds["protocol"].get(key) != report["protocol"][key]:
            raise CorrectionEffortError(
                f"protocol {key} is {report['protocol'][key]} here and "
                f"{thresholds['protocol'].get(key)} in the thresholds"
            )
    current = gated_statistics(report)
    breaches = []
    for key, limit in sorted(thresholds["limits"].items()):
        if key not in current:
            breaches.append(f"{key} has a threshold and no sufficient sample in this report")
            continue
        value = current[key][0]
        if limit["better"] == "lower" and value > limit["limit"]:
            breaches.append(f"{key} {value} > limit {limit['limit']}")
        if limit["better"] == "higher" and value < limit["limit"]:
            breaches.append(f"{key} {value} < limit {limit['limit']}")
    return breaches


# --- synthetic sessions ----------------------------------------------------------------------


def synthesize(
    seed: int = 1786,
    *,
    frames: int = 60,
    sessions_per_arm: int = 3,
    seconds_effect: float = 0.0,
    interactions_effect: float = 0.0,
    accuracy_shift: float = 0.0,
    reject_rate: float = 0.05,
    runtime_samples: int = 40,
) -> dict[str, Any]:
    """A synthetic study with known effects: assisted minus baseline, per frame, in expectation.

    Each frame has a difficulty shared by both arms, so the paired design removes it;
    the arms differ only by the effects given here plus independent noise.
    """
    rng = random.Random(f"synthesize:{seed}")
    difficulty = {f"synthetic/{i:05d}": rng.uniform(10.0, 40.0) for i in range(frames)}
    ids = list(difficulty)
    sessions = []
    for arm in ARMS:
        assisted = arm == "assisted"
        for k in range(sessions_per_arm):
            records = []
            for frame in ids[k::sessions_per_arm]:
                accepted = rng.random() >= reject_rate
                accuracy = min(1.0, max(0.0, rng.gauss(0.95 + accuracy_shift * assisted, 0.02)))
                kinds = {kind: max(0, round(rng.gauss(1.0, 1.0))) for kind in CORRECTION_KINDS}
                records.append(
                    {
                        "frame": frame,
                        "seconds": round(
                            max(
                                0.1, difficulty[frame] + seconds_effect * assisted + rng.gauss(0, 3)
                            ),
                            3,
                        ),
                        "interactions": max(
                            0,
                            round(
                                difficulty[frame] / 2
                                + interactions_effect * assisted
                                + rng.gauss(0, 2)
                            ),
                        ),
                        "corrections": kinds,
                        "accepted": accepted,
                        "accuracy": round(accuracy, 4) if accepted else None,
                    }
                )
            sessions.append(
                {
                    "session": f"{arm}-{k}",
                    "arm": arm,
                    "reviewer": f"reviewer-{k}",
                    "device": "synthetic-device",
                    "runtime": "synthetic-runtime",
                    "frames": records,
                }
            )
    runtime = [
        {
            "metric": metric,
            "unit": unit,
            "device": "synthetic-device",
            "runtime": "synthetic-runtime",
            "source": "synthetic",
            "values": [
                round(rng.lognormvariate(math.log(scale), 0.3), 3) for _ in range(runtime_samples)
            ],
        }
        for (metric, unit), scale in zip(
            sorted(RUNTIME_UNITS.items()), (40.0, 25.0, 300.0, 15.0), strict=True
        )
        if runtime_samples
    ]
    return {"schema": INPUT_SCHEMA, "sessions": sessions, "runtime": runtime}


# --- output ------------------------------------------------------------------------------------


def _ci(ci: list[float] | None) -> str:
    return "n/a" if ci is None else f"[{ci[0]}, {ci[1]}]"


def markdown(report: dict[str, Any]) -> str:
    p = report["protocol"]
    lines = [
        "# Correction effort",
        "",
        f"Quality bar {p['quality_bar']}; minimum {p['min_pairs']} matched frames and "
        f"{p['min_sessions']} sessions per arm; {int(p['confidence'] * 100)}% bootstrap "
        f"intervals, {p['resamples']} resamples, seed {p['seed']}.",
        "",
        f"**Claim:** `{report['claim']['status']}` on {report['claim']['metric']}",
    ]
    lines += [f"- {reason}" for reason in report["claim"]["reasons"]]
    lines += ["", "| Arm | Device | Runtime | Sessions |", "| --- | --- | --- | ---: |"]
    lines += [
        f"| {d['arm']} | {d['device']} | {d['runtime']} | {d['sessions']} |"
        for d in report["devices"]
    ]
    lines += [
        "",
        "| Arm | Sessions | Frames | Accepted | Below bar | Qualifying | Seconds / accepted "
        "| Interactions / accepted | Corrections / accepted | Accuracy (qualifying) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- | --- |",
    ]
    for arm, s in report["arms"].items():
        cells = [
            f"{s[f'{m}_per_accepted_frame']['value']} {_ci(s[f'{m}_per_accepted_frame']['ci'])}"
            for m in ("seconds", "interactions", "corrections")
        ]
        accuracy = s["accuracy_qualifying"]
        lines.append(
            f"| {arm} | {s['sessions']} | {s['frames']} | {s['accepted']} "
            f"| {s['below_quality_bar']} | {s['qualifying']} | {' | '.join(cells)} "
            f"| {accuracy['mean']} {_ci(accuracy['ci'])} |"
        )
    paired = report["paired"]
    lines += [
        "",
        f"Paired on {paired['frames']} matched frames (excluded: baseline "
        f"{paired['excluded']['baseline']}, assisted {paired['excluded']['assisted']}); "
        "delta is assisted minus baseline.",
        "",
        "| Metric | n | Mean delta | Interval | Direction |",
        "| --- | ---: | ---: | --- | --- |",
    ]
    for metric, m in paired["metrics"].items():
        lines.append(
            f"| {metric} | {m['n']} | {m['mean_delta']} | {_ci(m['ci'])} | {m['direction']} |"
        )
    if report["runtime"]:
        lines += [
            "",
            "| Runtime metric | Device | Runtime | Source | n | Median | Median interval | p95 "
            "| Unit |",
            "| --- | --- | --- | --- | ---: | ---: | --- | ---: | --- |",
        ]
        lines += [
            f"| {r['metric']} | {r['device']} | {r['runtime']} | {r['source']} | {r['n']} "
            f"| {r['median']} | {_ci(r['median_ci'])} | {r['p95']} | {r['unit']} |"
            for r in report["runtime"]
        ]
    if report["command"]:
        lines += ["", "Reproduce:", "", "```", report["command"], "```"]
    return "\n".join(lines) + "\n"


def _dump(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CorrectionEffortError(f"{path.name}: no such file") from exc
    except json.JSONDecodeError as exc:
        raise CorrectionEffortError(f"{path.name}: not JSON ({exc.msg})") from exc


def _command(args: argparse.Namespace, protocol: Protocol) -> str:
    """The command that reproduces a report, with every path reduced to its file name."""
    words = ["report", *(p.name for p in args.inputs), "--out", args.out.name]
    if args.compare:
        words += ["--compare", args.compare.name]
    for key, value in asdict(protocol).items():
        words += [f"--{key.replace('_', '-')}", str(value)]
    return shlex.join(["uv", "run", "python", "scripts/measure_correction_effort.py", *words])


def _refuse_overwrite(outputs: Sequence[Path], inputs: Sequence[Path]) -> None:
    protected = {p.resolve() for p in inputs}
    for out in outputs:
        if out.resolve() in protected:
            raise CorrectionEffortError(f"{out.name} would overwrite an input of this run")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    defaults = Protocol()

    report_cmd = commands.add_parser("report", help="measure session documents")
    report_cmd.add_argument("inputs", nargs="+", type=Path)
    report_cmd.add_argument("--out", type=Path, required=True, help="report path stem")
    report_cmd.add_argument("--compare", type=Path, help="a thresholds file to hold this run to")
    report_cmd.add_argument("--quality-bar", type=float, default=defaults.quality_bar)
    report_cmd.add_argument("--accuracy-margin", type=float, default=defaults.accuracy_margin)
    report_cmd.add_argument("--exclusion-margin", type=float, default=defaults.exclusion_margin)
    report_cmd.add_argument("--min-pairs", type=int, default=defaults.min_pairs)
    report_cmd.add_argument("--min-sessions", type=int, default=defaults.min_sessions)
    report_cmd.add_argument("--runtime-min-samples", type=int, default=defaults.runtime_min_samples)
    report_cmd.add_argument(
        "--primary", choices=("seconds", "interactions", "corrections"), default=defaults.primary
    )
    report_cmd.add_argument("--confidence", type=float, default=defaults.confidence)
    report_cmd.add_argument("--resamples", type=int, default=defaults.resamples)
    report_cmd.add_argument("--seed", type=int, default=defaults.seed)

    thresholds_cmd = commands.add_parser("thresholds", help="derive limits from repeat reports")
    thresholds_cmd.add_argument("reports", nargs="+", type=Path)
    thresholds_cmd.add_argument("--out", type=Path, required=True)
    thresholds_cmd.add_argument("--min-runs", type=int, default=3)

    synth_cmd = commands.add_parser("synthesize", help="write a synthetic session document")
    synth_cmd.add_argument("--out", type=Path, required=True)
    synth_cmd.add_argument("--seed", type=int, default=1786)
    synth_cmd.add_argument("--frames", type=int, default=60)
    synth_cmd.add_argument("--sessions-per-arm", type=int, default=3)
    synth_cmd.add_argument("--seconds-effect", type=float, default=0.0)
    synth_cmd.add_argument("--interactions-effect", type=float, default=0.0)
    synth_cmd.add_argument("--accuracy-shift", type=float, default=0.0)
    synth_cmd.add_argument("--reject-rate", type=float, default=0.05)

    args = parser.parse_args(argv)
    try:
        if args.command == "synthesize":
            if args.frames < 1 or args.sessions_per_arm < 1 or not 0 <= args.reject_rate < 1:
                raise CorrectionEffortError(
                    "frames and sessions must be positive, reject rate in [0, 1)"
                )
            doc = synthesize(
                args.seed,
                frames=args.frames,
                sessions_per_arm=args.sessions_per_arm,
                seconds_effect=args.seconds_effect,
                interactions_effect=args.interactions_effect,
                accuracy_shift=args.accuracy_shift,
                reject_rate=args.reject_rate,
            )
            args.out.write_text(_dump(doc), encoding="utf-8")
            print(f"synthetic sessions: {args.out}")
            return 0
        if args.command == "thresholds":
            _refuse_overwrite([args.out], args.reports)
            loaded = [(p.name, _load(p)) for p in args.reports]
            derived = derive_thresholds(loaded, args.min_runs)
            args.out.write_text(_dump(derived), encoding="utf-8")
            print(f"thresholds from {derived['runs']} runs: {args.out}")
            return 0

        protocol = Protocol(
            quality_bar=args.quality_bar,
            accuracy_margin=args.accuracy_margin,
            exclusion_margin=args.exclusion_margin,
            min_pairs=args.min_pairs,
            min_sessions=args.min_sessions,
            runtime_min_samples=args.runtime_min_samples,
            primary=args.primary,
            confidence=args.confidence,
            resamples=args.resamples,
            seed=args.seed,
        )
        protocol.check()
        out_json = args.out.with_suffix(".json")
        _refuse_overwrite(
            [out_json, args.out.with_suffix(".md")],
            [*args.inputs, *([args.compare] if args.compare else [])],
        )
        thresholds = _check_thresholds(_load(args.compare)) if args.compare else None
        documents = []
        inputs = []
        for path in args.inputs:
            documents.append((path.name, _load(path)))
            raw = path.read_bytes()
            inputs.append({"name": path.name, "sha256": hashlib.sha256(raw).hexdigest()})
        sessions, runtime = parse_inputs(documents)
        report = analyse(sessions, runtime, protocol, inputs, _command(args, protocol))
        breaches = compare(report, thresholds) if thresholds is not None else []
    except CorrectionEffortError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    args.out.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(_dump(report), encoding="utf-8")
    args.out.with_suffix(".md").write_text(markdown(report), encoding="utf-8")
    print(markdown(report))
    print(f"report: {out_json} and {args.out.with_suffix('.md')}")
    for breach in breaches:
        print(f"over threshold: {breach}")
    return 1 if breaches else 0


if __name__ == "__main__":
    sys.exit(main())
