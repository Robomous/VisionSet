"""Measure the background near-duplicate comparison over synthetic stored vectors.

For each size and data shape it makes a real workspace under a work directory: asset rows,
dataset memberships, embedding descriptors and vector blobs, written through the repositories
rather than by ingesting, labeling and promoting (no media is involved, and seeding is not
timed). A fresh child process then opens that workspace and times ``VectorComparisonService``:
``compare`` with ``vector_block_comparer()``, the kept answer cleared before every run, a
``diversity`` query answered from the kept pairs, and cancellation while vectors are being read
and while they are being compared. Its peak RSS is its own. The pure-Python fallback
(``ExactBlockComparer``) is timed at smaller sizes.

The two shapes are ``random`` (unit vectors with no near-duplicates) and ``planted`` (a fifth of
the vectors in clusters of four, and one chain of ten whose ends are far apart).

Usage:
    uv run python scripts/bench_vector_comparison.py
    uv run python scripts/bench_vector_comparison.py --check scripts/vector_comparison_budgets.json
    uv run python scripts/bench_vector_comparison.py \
        --write-budgets scripts/vector_comparison_budgets.json

Not run in CI. See docs/content/performance.md#vector-comparison for the recorded numbers.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import random
import resource
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any, NamedTuple
from uuid import UUID

SCRIPT = Path(__file__).resolve()
REPO_ROOT = SCRIPT.parent.parent
DEFAULT_SIZES = (500, 5_000, 10_000)
DEFAULT_FALLBACK_SIZES = (500, 1_000)
EXTRAPOLATED_SIZES = (5_000, 10_000)
SHAPES = ("random", "planted")
DEFAULT_DIMENSION = 768
DEFAULT_RUNS = 5
DEFAULT_CANCELS = 5
DEFAULT_QUERIES = 5
SEED = 2064
CHAIN = 10
CLUSTER = 4
NOISE = 0.2
CHAIN_COSINE = 0.96
CHILD_TIMEOUT_S = 3600
CANCEL_ATTEMPTS = 4
MODEL_FIELDS = {"model_id": "bench/synthetic", "revision": "0" * 40, "preprocessing_hash": "bench"}

BUDGET_SCHEMA = 1
HEADROOM = 3.0
BYTES_HEADROOM = 1.1
CANCEL_FLOOR_MS = 100
TIMINGS = ("compare_ms", "diversity_ms", "cancel_reading_ms", "cancel_comparing_ms")
BUDGETED = (*TIMINGS, "peak_rss_mb", "answer_bytes")


def _unit(values: list[float]) -> list[float]:
    norm = math.sqrt(math.fsum(value * value for value in values))
    return [value / norm for value in values]


def _random_unit(rng: random.Random, dimension: int) -> list[float]:
    return _unit([rng.gauss(0.0, 1.0) for _ in range(dimension)])


def vectors(count: int, dimension: int, shape: str, seed: int = SEED) -> Iterator[list[float]]:
    """``count`` seeded unit vectors of one shape."""
    rng = random.Random(seed)
    made = 0
    if shape == "planted":
        first = _random_unit(rng, dimension)
        other = _random_unit(rng, dimension)
        along = math.fsum(a * b for a, b in zip(first, other, strict=True))
        side = _unit([b - along * a for a, b in zip(first, other, strict=True)])
        step = math.acos(CHAIN_COSINE)
        for k in range(min(CHAIN, count)):
            yield [
                math.cos(k * step) * a + math.sin(k * step) * b
                for a, b in zip(first, side, strict=True)
            ]
            made += 1
        for _ in range(count // 5 // CLUSTER):
            centre = _random_unit(rng, dimension)
            for _ in range(min(CLUSTER, count - made)):
                noise = _random_unit(rng, dimension)
                yield _unit([c + NOISE * n for c, n in zip(centre, noise, strict=True)])
                made += 1
    elif shape != "random":
        raise ValueError(f"unknown shape {shape!r}")
    for _ in range(count - made):
        yield _random_unit(rng, dimension)


def seed_workspace(root: Path, count: int, dimension: int, shape: str) -> None:
    """A workspace whose one dataset holds ``count`` assets, each with a stored vector."""
    from visionset.kernel.domain import (
        Asset,
        DatasetMember,
        EmbeddingModel,
        EmbeddingSubjectKind,
        EmbeddingVector,
        StoredEmbedding,
        asset_embedding_key,
        encode_embedding,
    )
    from visionset.kernel.services import ProjectService, WorkspaceService

    model = EmbeddingModel(**MODEL_FIELDS)
    ids = random.Random(SEED + 1)
    now = datetime.now(UTC)
    opened = WorkspaceService.init(root)
    try:
        projects = ProjectService(opened)
        project = projects.create("bench")
        with opened.unit_of_work() as uow:
            dataset = projects.require_dataset(uow, project.id)
            for n, values in enumerate(vectors(count, dimension, shape)):
                content = opened.blob_store.put(BytesIO(f"asset-{n}".encode()))
                asset = uow.assets.add(
                    Asset(
                        id=UUID(int=ids.getrandbits(128)),
                        project_id=project.id,
                        content_hash=content,
                        uri=f"bench/{n}.png",
                        width=32,
                        height=32,
                    )
                )
                uow.dataset_members.add(DatasetMember(dataset_id=dataset.id, asset_id=asset.id))
                blob = encode_embedding(EmbeddingVector.of(values))
                uow.embeddings.put(
                    StoredEmbedding(
                        key=asset_embedding_key(content, model),
                        kind=EmbeddingSubjectKind.ASSET,
                        asset_id=asset.id,
                        model_id=model.model_id,
                        revision=model.revision,
                        preprocessing_hash=model.preprocessing_hash,
                        dimension=dimension,
                        content_hash=opened.blob_store.put(BytesIO(blob)),
                        created_at=now,
                    )
                )
        (root / "bench.json").write_text(
            json.dumps({"project_id": str(project.id), "dataset_id": str(dataset.id)})
        )
    finally:
        opened.close()


def _status_bytes(key: str) -> int:
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith(key + ":"):
                return int(line.split()[1]) * 1024
    except OSError:
        pass
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


class _Member(NamedTuple):
    asset_id: UUID
    content_hash: str


class _Marks:
    """When a comparison started reading, started comparing and finished comparing."""

    def __init__(self, cancel: str | None = None, delay: float = 0.0) -> None:
        self.reading: float | None = None
        self.comparing: float | None = None
        self.compared: float | None = None
        self._cancel = cancel
        self._delay = delay

    def progress(self, done: int, total: int) -> None:
        now = time.perf_counter()
        if self.comparing is None:
            self.comparing = now
        if done == total:
            self.compared = now

    def due(self) -> float | None:
        start = {"reading": self.reading, "comparing": self.comparing, None: None}[self._cancel]
        return None if start is None else start + self._delay

    def stop(self) -> bool:
        now = time.perf_counter()
        if self.reading is None:
            self.reading = now
        due = self.due()
        return due is not None and now >= due


def measure(
    root: Path,
    comparer: str,
    runs: int,
    cancels: int,
    queries: int,
    seed: int = SEED,
) -> dict[str, Any]:
    """Time the comparison of the workspace ``seed_workspace`` made at ``root``."""
    from visionset.inference.vector_blocks import vector_block_comparer
    from visionset.kernel.adapters.exact_block_comparer import ExactBlockComparer
    from visionset.kernel.domain import (
        AnalyticsMetric,
        AnalyticsQuery,
        AnalyticsScopeKind,
        AnalyticsScopeRef,
        AnalyticsStatus,
        EmbeddingModel,
    )
    from visionset.kernel.domain.analytics import (
        ANALYTICS_MAX_COMPARED_VECTORS,
        ANALYTICS_NEAR_DUPLICATE_COSINE,
    )
    from visionset.kernel.domain.vector_similarity import near_duplicate_groups
    from visionset.kernel.services import (
        AnalyticsService,
        VectorComparisonService,
        WorkspaceService,
    )
    from visionset.kernel.services._analytics_similarity import judge
    from visionset.kernel.services.embedding_service import read_stored
    from visionset.kernel.services.vector_comparison_service import HeldVectors

    blocks = vector_block_comparer() if comparer == "numpy" else ExactBlockComparer()
    if comparer == "numpy" and isinstance(blocks, ExactBlockComparer):
        raise SystemExit("numpy is not importable here")
    named = json.loads((root / "bench.json").read_text())
    model = EmbeddingModel(**MODEL_FIELDS)
    scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=UUID(named["dataset_id"]))
    opened = WorkspaceService.open(root)
    try:
        service = VectorComparisonService(opened, comparer=blocks)
        startup_rss = _status_bytes("VmRSS")
        count = service.status(scope, model).vectors
        expected = count * (count - 1) // 2

        phases: dict[str, list[float]] = {
            name: [] for name in ("total", "listing", "reading", "comparing", "keeping")
        }
        for _ in range(runs):
            if not opened.derived_results.clear():
                raise SystemExit("the kept answer could not be cleared")
            marks = _Marks()
            started = time.perf_counter()
            run = service.compare(scope, model, on_progress=marks.progress, should_stop=marks.stop)
            ended = time.perf_counter()
            if run.pairs != expected or run.reused or run.stopped_early:
                raise SystemExit(f"compared {run.pairs} pairs of {expected}: {run}")
            assert marks.reading and marks.comparing and marks.compared
            phases["total"].append(ended - started)
            phases["listing"].append(marks.reading - started)
            phases["reading"].append(marks.comparing - marks.reading)
            phases["comparing"].append(marks.compared - marks.comparing)
            phases["keeping"].append(ended - marks.compared)
        peak_rss = _status_bytes("VmHWM")
        medians = {name: statistics.median(found) for name, found in phases.items()}

        with opened.unit_of_work() as uow:
            members = uow.assets.get_many([m.asset_id for m in uow.dataset_members.list(scope.id)])
        judged = judge(
            HeldVectors(opened),
            [_Member(one.id, one.content_hash) for one in members.values()],
            model,
        )
        kept = service.kept(UUID(named["project_id"]), judged, model)
        if kept is None:
            raise SystemExit("nothing was kept")
        groups = kept.groups(judged.current.keys()).groups
        outcome: dict[str, Any] = {
            "vectors": count,
            "comparer": comparer,
            "pairs": expected,
            "runs": runs,
            "compare_ms": round(medians["total"] * 1000, 3),
            "compare_min_ms": round(min(phases["total"]) * 1000, 3),
            "compare_max_ms": round(max(phases["total"]) * 1000, 3),
            **{f"{name}_ms": round(medians[name] * 1000, 3) for name in list(phases)[1:]},
            "startup_rss_mb": round(startup_rss / 2**20, 1),
            "peak_rss_mb": round(peak_rss / 2**20, 1),
            "above_startup_mb": round((peak_rss - startup_rss) / 2**20, 1),
            "answer_bytes": len(kept.to_bytes()),
            "near_pairs": sum(row.bit_count() for row in kept.rows) // 2,
            "groups": len(groups),
            "largest_group": max((len(group) for group in groups), default=0),
            "checked_against_exact_groups": False,
        }
        if count <= ANALYTICS_MAX_COMPARED_VECTORS:
            exact = near_duplicate_groups(
                (
                    (str(asset_id), read_stored(opened.blob_store, row).values)
                    for asset_id, row in judged.current.items()
                ),
                ANALYTICS_NEAR_DUPLICATE_COSINE,
                ANALYTICS_MAX_COMPARED_VECTORS,
            )
            if sorted(tuple(sorted(map(str, group))) for group in groups) != list(exact):
                raise SystemExit("the kept groups are not those of near_duplicate_groups")
            outcome["checked_against_exact_groups"] = True

        if queries:
            analytics = AnalyticsService(opened)
            ask = AnalyticsQuery(
                scope=scope, metric=AnalyticsMetric.DIVERSITY, embedding_model=model
            )
            walls = []
            for _ in range(queries):
                started = time.perf_counter()
                answer = analytics.query(ask)
                walls.append((time.perf_counter() - started) * 1000)
                if (
                    answer.status is not AnalyticsStatus.AVAILABLE
                    or answer.coverage is None
                    or answer.coverage.measured != count
                ):
                    raise SystemExit(f"diversity did not answer from the kept pairs: {answer}")
            outcome["diversity_ms"] = round(statistics.median(walls), 3)

        rng = random.Random(seed + 2)
        for phase in ("reading", "comparing") if cancels else ():
            latencies: list[float] = []
            window = 0.7 * min(phases[phase])
            for _ in range(max(20, cancels * CANCEL_ATTEMPTS)):
                if len(latencies) == cancels:
                    break
                opened.derived_results.clear()
                marks = _Marks(phase, rng.uniform(0.0, window))
                run = service.compare(
                    scope, model, on_progress=marks.progress, should_stop=marks.stop
                )
                ended = time.perf_counter()
                due = marks.due()
                if due is None or ended < due:
                    window /= 2
                    continue
                if not run.stopped_early:
                    if marks.compared is not None and due > marks.compared:
                        window /= 2
                        continue
                    raise SystemExit(f"a run asked to stop while {phase} did not stop: {run}")
                if phase == "reading" and marks.comparing is not None:
                    if due <= marks.comparing and run.pairs:
                        raise SystemExit("a run cancelled while reading went on to compare")
                    window /= 2
                    continue
                if service.kept(UUID(named["project_id"]), judged, model) is not None:
                    raise SystemExit("a cancelled run kept an answer")
                latencies.append((ended - due) * 1000)
            if len(latencies) < cancels:
                raise SystemExit(f"could not ask {cancels} runs to stop while {phase}")
            outcome[f"cancel_{phase}_ms"] = round(max(latencies), 3)
            outcome[f"cancel_{phase}_p50_ms"] = round(statistics.median(latencies), 3)
        return outcome
    finally:
        opened.close()


def _run_child(
    workspace: Path, comparer: str, runs: int, cancels: int, queries: int
) -> dict[str, Any]:
    result = workspace.with_suffix(".result.json")
    command = [sys.executable, str(SCRIPT), "--child", str(workspace), "--result", str(result)]
    command += ["--comparer", comparer, "--runs", str(runs)]
    command += ["--cancels", str(cancels), "--queries", str(queries)]
    subprocess.run(command, cwd=REPO_ROOT, check=True, timeout=CHILD_TIMEOUT_S)
    outcome: dict[str, Any] = json.loads(result.read_text())
    result.unlink()
    return outcome


def _cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def _git(*args: str) -> str | None:
    done = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def environment() -> dict[str, Any]:
    try:
        import numpy

        numpy_version: str | None = numpy.__version__
    except ImportError:
        numpy_version = None
    status = _git("status", "--porcelain")
    return {
        "cpu": _cpu_model(),
        "logical_cpus": os.cpu_count(),
        "memory_gib": round(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30, 1),
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "numpy": numpy_version,
        "commit": _git("rev-parse", "--short", "HEAD") or None,
        "dirty": bool(status) if status is not None else None,
    }


def run(
    sizes: tuple[int, ...],
    fallback_sizes: tuple[int, ...],
    dimension: int,
    workdir: Path,
    runs: int = DEFAULT_RUNS,
    cancels: int = DEFAULT_CANCELS,
    queries: int = DEFAULT_QUERIES,
) -> dict[str, Any]:
    """Every size and shape in its own child, one after another; workspaces are removed."""
    rows: list[dict[str, Any]] = []
    fallback: list[dict[str, Any]] = []
    for count in sorted({*sizes, *fallback_sizes}):
        for shape in SHAPES:
            if count not in sizes and shape != "planted":
                continue
            workspace = workdir / f"workspace-{shape}-{count}"
            if workspace.exists():
                raise SystemExit(f"{workspace} is left from an earlier run; delete it first")
            try:
                started = time.perf_counter()
                seed_workspace(workspace, count, dimension, shape)
                print(
                    f"seeded {count:,} {shape} in {time.perf_counter() - started:.1f} s", flush=True
                )
                if count in sizes:
                    row = _run_child(workspace, "numpy", runs, cancels, queries)
                    rows.append({"shape": shape, "dimension": dimension, **row})
                    print(json.dumps(rows[-1]), flush=True)
                if count in fallback_sizes and shape == "planted":
                    row = _run_child(workspace, "exact", 3 if count <= 500 else 1, 0, 0)
                    fallback.append({"shape": shape, "dimension": dimension, **row})
                    print(json.dumps(fallback[-1]), flush=True)
            finally:
                shutil.rmtree(workspace, ignore_errors=True)
    return {"rows": rows, "fallback_rows": fallback}


def metrics(report: dict[str, Any]) -> dict[int, dict[str, float]]:
    """What is budgeted, per size: the worse of the shapes."""
    found: dict[int, dict[str, float]] = {}
    for row in report["rows"]:
        held = found.setdefault(row["vectors"], {})
        for name in BUDGETED:
            if name in row:
                held[name] = max(held.get(name, 0), row[name])
    return found


def _ceiling(name: str, value: float) -> int:
    if name == "answer_bytes":
        return math.ceil(round(value * BYTES_HEADROOM, 6) / 100) * 100
    raised = value * HEADROOM
    step = 1 if name in TIMINGS and value < 10 else 10
    ceiling = math.ceil(raised / step) * step
    return max(ceiling, CANCEL_FLOOR_MS) if name.startswith("cancel_") else ceiling


def derive_budgets(report: dict[str, Any]) -> dict[str, Any]:
    env = report["environment"]
    return {
        "schema": BUDGET_SCHEMA,
        "derivation": {
            "timing_and_rss": f"{HEADROOM:g} x baseline, rounded up to the next 10 "
            "(a timing under 10 ms: to the next 1)",
            "cancellation": f"never under {CANCEL_FLOOR_MS} ms: waking the matrix product's "
            "threads can cost more than the few milliseconds a latency takes",
            "bytes": f"{BYTES_HEADROOM:g} x baseline, rounded up to the next 100",
            "counts": "exact: pairs are n * (n - 1) / 2 and every size is n vectors",
        },
        "reference": {key: env[key] for key in ("cpu", "logical_cpus", "os", "python", "numpy")},
        "source": {
            "commit": env["commit"],
            "dirty": env["dirty"],
            "generated_at": report["generated_at"],
            "command": report["command"],
            "measurement": report["measurement"],
        },
        "tiers": {
            str(count): {
                "baseline": values,
                "budget": {name: _ceiling(name, value) for name, value in values.items()},
            }
            for count, values in metrics(report).items()
        },
    }


def _machine(env: dict[str, Any]) -> tuple[Any, ...]:
    return (
        env["cpu"],
        env["logical_cpus"],
        env["os"],
        str(env["python"]).split(".")[:2],
        env["numpy"],
    )


def check_budgets(report: dict[str, Any], budgets: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Breaches, and notes on what was not compared."""
    breaches, notes = [], []
    same = _machine(report["environment"]) == _machine(budgets["reference"])
    if not same:
        notes.append("timings and RSS were NOT compared: the budgets are from another machine")
    for row in report["rows"]:
        n = row["vectors"]
        if row["pairs"] != n * (n - 1) // 2:
            breaches.append(f"{n} vectors/{row['shape']}: {row['pairs']} pairs compared")
    found = metrics(report)
    if not budgets["tiers"]:
        breaches.append("the budgets file holds no tier")
    for tier, recorded in budgets["tiers"].items():
        values = found.get(int(tier))
        if values is None:
            breaches.append(f"{tier} vectors is budgeted and missing from this run")
            continue
        for name, ceiling in recorded["budget"].items():
            if name not in values:
                breaches.append(f"{tier} vectors {name} is missing from this run")
            elif (same or name == "answer_bytes") and values[name] > ceiling:
                breaches.append(f"{tier} vectors {name}: {values[name]:g} is over {ceiling:g}")
    return breaches, notes


def markdown(report: dict[str, Any]) -> str:
    env = report["environment"]
    lines = [
        f"Host: {env['cpu']}, {env['logical_cpus']} logical CPUs, {env['memory_gib']} GiB RAM, "
        f"{env['os']}, Python {env['python']}, numpy {env['numpy']}, commit {env['commit']}"
        f"{' (dirty)' if env['dirty'] else ''}. Command: `{report['command']}`",
        "",
        "| Vectors | Shape | Compare s | Min to max s | Listing s | Reading s | Comparing s "
        "| Keeping s | Peak RSS MiB | Above startup MiB | Kept answer bytes | Diversity s "
        "| Cancel reading ms | Cancel comparing ms | Near pairs | Groups |",
        "| ---: | --- " + "| ---: " * 14 + "|",
    ]
    for row in report["rows"]:
        lines.append(
            f"| {row['vectors']:,} | {row['shape']} | {row['compare_ms'] / 1000:.2f} | "
            f"{row['compare_min_ms'] / 1000:.2f} to {row['compare_max_ms'] / 1000:.2f} | "
            f"{row['listing_ms'] / 1000:.2f} | {row['reading_ms'] / 1000:.2f} | "
            f"{row['comparing_ms'] / 1000:.2f} | {row['keeping_ms'] / 1000:.2f} | "
            f"{row['peak_rss_mb']:.0f} | {row['above_startup_mb']:.0f} | "
            f"{row['answer_bytes']:,} | {row.get('diversity_ms', 0) / 1000:.2f} | "
            f"{row.get('cancel_reading_ms', 0):.1f} | {row.get('cancel_comparing_ms', 0):.1f} | "
            f"{row['near_pairs']:,} | {row['groups']:,} |"
        )
    if report["fallback_rows"]:
        lines += [
            "",
            "| Vectors (pure Python) | Compare s | Comparing s | Above startup MiB |",
            "| ---: | ---: | ---: | ---: |",
        ]
        for row in report["fallback_rows"]:
            lines.append(
                f"| {row['vectors']:,} | {row['compare_ms'] / 1000:.2f} | "
                f"{row['comparing_ms'] / 1000:.2f} | {row['above_startup_mb']:.0f} |"
            )
        last = max(report["fallback_rows"], key=lambda row: row["vectors"])
        for count in EXTRAPOLATED_SIZES:
            seconds = last["comparing_ms"] / 1000 * count * (count - 1) / 2 / last["pairs"]
            lines.append(
                f"| {count:,} (extrapolated from {last['vectors']:,}, not measured) "
                f"| | {seconds:,.0f} | |"
            )
    return "\n".join(lines) + "\n"


def _sizes(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in text.split(",") if n)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--sizes", type=_sizes, default=DEFAULT_SIZES)
    parser.add_argument(
        "--fallback-sizes",
        type=_sizes,
        default=DEFAULT_FALLBACK_SIZES,
        help="sizes timed with the pure-Python comparer; empty for none",
    )
    parser.add_argument("--dimension", type=int, default=DEFAULT_DIMENSION)
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    parser.add_argument("--cancels", type=int, default=DEFAULT_CANCELS)
    parser.add_argument("--queries", type=int, default=DEFAULT_QUERIES)
    parser.add_argument("--workdir", type=Path, help="where the workspaces are made")
    parser.add_argument("--report", type=Path, help="report path stem (default: <workdir>/report)")
    parser.add_argument("--check", type=Path, help="budgets file; exit 1 on a breach")
    parser.add_argument("--write-budgets", type=Path)
    parser.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--result", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--comparer", default="numpy", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.child:
        outcome = measure(args.child, args.comparer, args.runs, args.cancels, args.queries)
        args.result.write_text(json.dumps(outcome))
        return 0

    if min((*args.sizes, *args.fallback_sizes, args.dimension, args.runs)) < 1:
        parser.error("every size, --dimension and --runs must be at least 1")
    workdir = (args.workdir or Path(tempfile.mkdtemp(prefix="visionset-compare-bench-"))).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    stem = args.report or workdir / "report"
    started = time.perf_counter()
    outcome = run(
        args.sizes,
        args.fallback_sizes,
        args.dimension,
        workdir,
        args.runs,
        args.cancels,
        args.queries,
    )
    report = {
        "total_s": round(time.perf_counter() - started, 1),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "environment": environment(),
        "measurement": {
            "runs": args.runs,
            "cancel_repetitions": args.cancels,
            "diversity_queries": args.queries,
            "dimension": args.dimension,
            "seed": SEED,
        },
        "command": shlex.join(
            ["uv", "run", "python", "scripts/bench_vector_comparison.py", *(argv or sys.argv[1:])]
        ),
        **outcome,
    }
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    stem.with_suffix(".md").write_text(markdown(report))
    print(markdown(report))
    print(f"total {report['total_s']} s; report: {stem.with_suffix('.json')}")
    if args.write_budgets:
        args.write_budgets.write_text(json.dumps(derive_budgets(report), indent=2) + "\n")
    if args.check:
        breaches, notes = check_budgets(report, json.loads(args.check.read_text()))
        for line in (*notes, *breaches):
            print(line)
        return 1 if breaches else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
