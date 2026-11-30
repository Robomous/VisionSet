"""Measure what one large point-cloud scan costs in time and memory.

Generates synthetic binary PCD scans (x y z intensity float32) of 1M, 5M and the
10,000,000-point cap, plus two scans over a limit whose header alone is read, and
drives the real reader and the kernel services through them: ingest, probe, a
thumbnail, and viewer samples at the minimum, default and maximum budgets. Every
repeat of every operation runs in a fresh child process, so a peak RSS is that one
run's own; the report gives the median time and the largest peak over the repeats.
Reads go through the OS page cache: "cold" means only the sample cache is cleared.

Usage:
    uv run python scripts/bench_point_clouds.py
    uv run python scripts/bench_point_clouds.py --sizes 1000000 --repeats 5
    uv run python scripts/bench_point_clouds.py --workdir workspace-data/bench-scans

Not run in CI. See docs/content/performance.md#large-scans for the recorded numbers.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from array import array
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve()
REPO_ROOT = SCRIPT.parent.parent
DEFAULT_SIZES = (1_000_000, 5_000_000, 10_000_000)
SEED = 1316
CHUNK_POINTS = 250_000
CHILD_TIMEOUT_S = 1800
ROW_BYTES_WIDE = 64
OPERATIONS = (
    "ingest",
    "probe",
    "thumbnail",
    "sample-default",
    "sample-min",
    "sample-max",
)
REFUSAL_OPERATIONS = ("ingest", "probe")
REFUSAL_TEXT = {
    "over-points": "points is over the",
    "over-bytes": "bytes of point data is over the limit",
}


def _header(fields: list[str], points: int) -> bytes:
    count = len(fields)
    return (
        "# .PCD v0.7 - Point Cloud Data file format\n"
        f"VERSION 0.7\nFIELDS {' '.join(fields)}\nSIZE {' '.join(['4'] * count)}\n"
        f"TYPE {' '.join(['F'] * count)}\nCOUNT {' '.join(['1'] * count)}\n"
        f"WIDTH {points}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {points}\nDATA binary\n"
    ).encode("ascii")


def write_scan(path: Path, points: int) -> int:
    """A binary xyzi scan: one 250,000-point block repeated, its first x set to the block index."""
    import random

    rng = random.Random(SEED)
    block_points = min(points, CHUNK_POINTS)
    block = array("f")
    for _ in range(block_points):
        block.extend((rng.uniform(-60, 60), rng.uniform(-60, 60), rng.uniform(-2, 4), rng.random()))
    with path.open("wb") as handle:
        handle.write(_header(["x", "y", "z", "intensity"], points))
        remaining, index = points, 0
        while remaining:
            take = min(remaining, block_points)
            chunk = array("f", block[: take * 4])
            chunk[0] = float(index)
            handle.write(chunk.tobytes())
            remaining -= take
            index += 1
    return path.stat().st_size


def write_refusal(path: Path, kind: str) -> int:
    """A header declaring one point over a limit, with a body far too short to be that scan.

    A reader that decoded before checking would raise ``CorruptMedia`` on the short
    body; ``UnsupportedMedia`` therefore proves the declared size was refused first.
    """
    from visionset.kernel.ports.point_cloud_processor import (
        MAX_POINT_CLOUD_BYTES,
        MAX_POINT_CLOUD_POINTS,
    )

    if kind == "over-points":
        header = _header(["x", "y", "z", "intensity"], MAX_POINT_CLOUD_POINTS + 1)
    else:
        fields = ["x", "y", "z", "intensity"] + [f"_{k}" for k in range(12)]
        header = _header(fields, MAX_POINT_CLOUD_BYTES // ROW_BYTES_WIDE + 1)
    path.write_bytes(header + bytes(4096))
    return path.stat().st_size


def _status_kib(key: str) -> int:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith(key + ":"):
            return int(line.split()[1])
    raise OSError(key)


class PeakMeter:
    """Peak RSS above the RSS at the start of the span, from the kernel's own high-water mark."""

    def __init__(self) -> None:
        try:
            Path("/proc/self/clear_refs").write_text("5")
            _status_kib("VmHWM")
            self._proc = True
        except OSError:
            self._proc = False

    def _rss(self) -> int:
        if self._proc:
            return _status_kib("VmRSS") * 1024
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024

    def __enter__(self) -> PeakMeter:
        if self._proc:
            Path("/proc/self/clear_refs").write_text("5")
        self._before = self._rss()
        return self

    def __exit__(self, *exc: object) -> None:
        peak = _status_kib("VmHWM") * 1024 if self._proc else self._rss()
        self.delta_bytes = max(0, peak - self._before)


def _once(action: Any, between: Any = None) -> tuple[float, Any, int]:
    if between is not None:
        between()
    with PeakMeter() as meter:
        started = time.perf_counter()
        result = action()
        wall = time.perf_counter() - started
    return wall, result, meter.delta_bytes


def _workspace_path(workspace: Path, index: int = 0) -> Path:
    return workspace / f"ws-{index}"


def _ingest_once(scan: Path, target: Path) -> Any:
    from visionset.kernel.domain import GeometryType, LabelClass, ScanFrame
    from visionset.kernel.services import (
        IngestService,
        ProjectService,
        SchemaService,
        SourceService,
        WorkspaceService,
    )

    with WorkspaceService.init(target, name="bench") as workspace:
        project = ProjectService(workspace).create("bench")
        cuboid = LabelClass(name="car", geometries=(GeometryType.CUBOID_3D,))
        SchemaService(workspace).create_version(project.id, (cuboid,))
        source = SourceService(workspace).register_point_clouds(
            project.id, scan.parent, frame=ScanFrame.LIDAR_FLU
        )
        return project.id, IngestService(workspace).ingest(source.id, batch_name="bench")


def run_operation(operation: str, scan: Path, workspace: Path, index: int = 0) -> dict[str, Any]:
    """Run one operation once; wall seconds, and the peak RSS above its start."""
    from visionset.kernel.adapters.point_cloud_processor import StdlibPointCloudProcessor
    from visionset.kernel.domain import ScanFrame
    from visionset.kernel.errors import UnsupportedMedia
    from visionset.kernel.services import IngestService, WorkspaceService

    processor = StdlibPointCloudProcessor()
    outcome: dict[str, Any] = {"operation": operation}

    if operation == "ingest":
        wall, (project_id, ingested), peak = _once(
            lambda: _ingest_once(scan, _workspace_path(workspace, index))
        )
        outcome["created"], outcome["failed"] = ingested.created, ingested.failed
        outcome["reason"] = ingested.failures[0].reason if ingested.failures else None
        outcome["project_id"] = str(project_id)
    elif operation == "probe":

        def probe() -> Any:
            with scan.open("rb") as handle:
                try:
                    return processor.probe(handle, name=scan.name).point_count
                except UnsupportedMedia as refusal:
                    return f"UnsupportedMedia: {refusal}"

        wall, result, peak = _once(probe)
        outcome["result"] = result
    elif operation == "thumbnail":

        def thumbnail() -> int:
            with scan.open("rb") as handle:
                return len(processor.thumbnail(handle, frame=ScanFrame.LIDAR_FLU, name=scan.name))

        wall, result, peak = _once(thumbnail)
        outcome["thumbnail_bytes"] = result
    elif operation.startswith("sample-"):
        from uuid import UUID

        from visionset.kernel.services.ingest_service import (
            DEFAULT_POINT_BUDGET,
            MAX_POINT_BUDGET,
            MIN_POINT_BUDGET,
        )

        budget = {
            "sample-default": DEFAULT_POINT_BUDGET,
            "sample-min": MIN_POINT_BUDGET,
            "sample-max": MAX_POINT_BUDGET,
        }[operation]
        info = json.loads((workspace / "state.json").read_text())
        with WorkspaceService.open(_workspace_path(workspace, info["index"])) as opened:
            service = IngestService(opened)
            project_id = UUID(info["project_id"])
            asset = service.assets(project_id)[0]

            def cold() -> int:
                return len(service.points(project_id, asset.id, max_points=budget).encode())

            wall, result, peak = _once(cold, between=opened.point_samples.clear)
            outcome["encoded_bytes"] = result
            outcome["budget"] = budget
            outcome["cache_bytes"] = opened.point_samples.nbytes
            if operation == "sample-default":
                outcome["cached_walls"] = [_once(cold)[0] for _ in range(5)]
    else:
        raise ValueError(operation)

    outcome["walls"] = [wall]
    outcome["peak_rss_bytes"] = peak
    return outcome


def measure(operation: str, scan: Path, workspace: Path, repeats: int) -> dict[str, Any]:
    """Every repeat in its own process: all the walls, the largest peak."""
    runs = [_run_child(operation, scan, workspace, index) for index in range(repeats)]
    row = dict(runs[0])
    row["walls"] = [wall for run in runs for wall in run["walls"]]
    if "project_id" in row:
        row["project_id"] = runs[-1]["project_id"]
    row["peak_rss_bytes"] = max(run["peak_rss_bytes"] for run in runs)
    if "cached_walls" in row:
        row["cached_walls"] = [wall for run in runs for wall in run["cached_walls"]]
    return row


def child_main(operation: str, scan: Path, workspace: Path, index: int, result: Path) -> None:
    outcome = run_operation(operation, scan, workspace, index)
    result.write_text(json.dumps(outcome))


def _run_child(operation: str, scan: Path, workspace: Path, index: int) -> dict[str, Any]:
    result = workspace / f"{scan.stem}-{operation}-{index}.json"
    command = [
        sys.executable,
        str(SCRIPT),
        "--child",
        operation,
        "--scan",
        str(scan),
        "--workspace",
        str(workspace),
        "--index",
        str(index),
        "--result",
        str(result),
    ]
    subprocess.run(command, cwd=REPO_ROOT, check=True, timeout=CHILD_TIMEOUT_S)
    return json.loads(result.read_text())


def _cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def _memory_gib() -> float | None:
    try:
        return round(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30, 1)
    except (ValueError, OSError, AttributeError):
        return None


def _filesystem(path: Path) -> str | None:
    try:
        mounts = Path("/proc/mounts").read_text().splitlines()
    except OSError:
        return None
    best, kind = "", None
    resolved = str(path.resolve())
    for line in mounts:
        parts = line.split()
        if len(parts) > 2 and resolved.startswith(parts[1]) and len(parts[1]) > len(best):
            best, kind = parts[1], parts[2]
    return kind


def _git(*args: str) -> str | None:
    done = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def environment(workdir: Path) -> dict[str, Any]:
    try:
        import numpy

        numpy_version = numpy.__version__
    except ImportError:
        numpy_version = "not installed (the point-cloud reader is stdlib)"
    commit = _git("rev-parse", "--short", "HEAD")
    status = _git("status", "--porcelain")
    return {
        "cpu": _cpu_model(),
        "logical_cpus": os.cpu_count(),
        "memory_gib": _memory_gib(),
        "python": platform.python_version(),
        "numpy": numpy_version,
        "os": f"{platform.system()} {platform.release()}",
        "commit": commit or None,
        "dirty": bool(status) if status is not None else None,
        "workdir_filesystem": _filesystem(workdir),
    }


def _mib(value: float) -> str:
    return f"{value / 2**20:,.1f}"


def _p50(walls: list[float]) -> float:
    return statistics.median(walls)


def markdown(report: dict[str, Any]) -> str:
    env = report["environment"]
    lines = [
        f"Host: {env['cpu']}, {env['logical_cpus']} logical CPUs, {env['memory_gib']} GiB RAM, "
        f"{env['os']}, Python {env['python']}, numpy {env['numpy']}, "
        f"commit {env['commit']}{' (dirty)' if env['dirty'] else ''}, "
        f"workdir on {env['workdir_filesystem']}",
        f"Repeats per operation: {report['repeats']}, each in its own process: p50 and max are "
        f"over the repeats' times, Peak RSS is the largest repeat's. "
        f"Command: `{report['command']}`",
        "",
        "| Scan | File MiB | Operation | p50 s | max s | Peak RSS MiB | Result |",
        "| --- | ---: | --- | ---: | ---: | ---: | --- |",
    ]
    for scan in report["scans"]:
        for row in scan["rows"]:
            walls = row["walls"]
            note = _note(row)
            lines.append(
                f"| {scan['name']} | {_mib(scan['bytes'])} | {row['operation']} | "
                f"{_p50(walls):.3f} | {max(walls):.3f} | {_mib(row['peak_rss_bytes'])} | {note} |"
            )
    return "\n".join(lines) + "\n"


def _note(row: dict[str, Any]) -> str:
    if row["operation"] == "ingest":
        note = f"created {row['created']}, failed {row['failed']}"
        return f"{note}: {row['reason']}" if row.get("reason") else note
    if row["operation"] == "probe":
        return f"{row['result']}"
    if row["operation"] == "thumbnail":
        return f"{row['thumbnail_bytes']:,} B JPEG"
    note = f"{row['encoded_bytes'] / 2**20:.1f} MiB encoded, cold"
    if "cached_walls" in row:
        note += f"; cached p50 {_p50(row['cached_walls']) * 1000:.2f} ms"
    return note


def check_refusal(row: dict[str, Any], kind: str) -> None:
    """Fail unless the limit that fired is the one ``kind`` declares over."""
    expected = REFUSAL_TEXT[kind]
    if row["operation"] == "ingest":
        text, ok = row["reason"] or "", row["failed"] == 1 and row["created"] == 0
    else:
        text, ok = str(row["result"]), str(row["result"]).startswith("UnsupportedMedia")
    if not ok or expected not in text:
        raise SystemExit(
            f"{kind} {row['operation']}: expected a refusal naming {expected!r}, got {text!r}"
        )


def run(sizes: tuple[int, ...], repeats: int, workdir: Path) -> dict[str, Any]:
    data = workdir / "data"
    data.mkdir(parents=True, exist_ok=True)
    targets: list[tuple[str, Path, tuple[str, ...], str | None]] = []
    for points in sizes:
        folder = data / f"scan-{points}"
        folder.mkdir()
        write_scan(folder / f"scan-{points}.pcd", points)
        targets.append((f"{points:,} points", folder / f"scan-{points}.pcd", OPERATIONS, None))
    for kind, label in (("over-points", "10,000,001 points"), ("over-bytes", "over 512 MiB")):
        folder = data / f"refuse-{kind}"
        folder.mkdir()
        write_refusal(folder / f"refuse-{kind}.pcd", kind)
        targets.append(
            (f"refused: {label}", folder / f"refuse-{kind}.pcd", REFUSAL_OPERATIONS, kind)
        )

    scans = []
    for name, scan, operations, refusal in targets:
        workspace = workdir / "workspaces" / scan.stem
        workspace.mkdir(parents=True)
        rows = []
        for operation in operations:
            row = measure(operation, scan, workspace, repeats)
            if refusal is not None:
                check_refusal(row, refusal)
            if operation == "ingest":
                (workspace / "state.json").write_text(
                    json.dumps({"project_id": row["project_id"], "index": repeats - 1})
                )
            rows.append(row)
            print(
                f"{name:>26} {operation:<15} p50 {_p50(row['walls']):8.3f}s "
                f"rss +{_mib(row['peak_rss_bytes'])} MiB",
                flush=True,
            )
        scans.append({"name": name, "bytes": scan.stat().st_size, "rows": rows})
    return {"scans": scans}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--sizes",
        default=",".join(str(n) for n in DEFAULT_SIZES),
        help="comma-separated point counts to generate (default: %(default)s)",
    )
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--workdir", type=Path, help="where scans and workspaces go")
    parser.add_argument("--report", type=Path, help="report path stem (default: <workdir>/report)")
    parser.add_argument("--keep", action="store_true", help="keep generated scans and workspaces")
    parser.add_argument("--child", help=argparse.SUPPRESS)
    parser.add_argument("--index", type=int, default=0, help=argparse.SUPPRESS)
    parser.add_argument("--scan", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--workspace", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--result", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.child:
        child_main(args.child, args.scan, args.workspace, args.index, args.result)
        return 0

    sizes = tuple(int(n) for n in args.sizes.split(","))
    if args.repeats < 1 or any(n < 1 for n in sizes):
        parser.error("--repeats and every size must be at least 1")
    workdir = (args.workdir or Path(tempfile.mkdtemp(prefix="visionset-scan-bench-"))).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    stem = args.report or workdir / "report"

    if _filesystem(workdir) in ("tmpfs", "ramfs"):
        print(
            f"warning: {workdir} is on {_filesystem(workdir)}; file reads are memory reads here",
            flush=True,
        )
    started = time.perf_counter()
    outcome = run(sizes, args.repeats, workdir)
    report = {
        "total_s": round(time.perf_counter() - started, 1),
        "repeats": args.repeats,
        "environment": environment(workdir),
        "command": shlex.join(
            ["uv", "run", "python", "scripts/bench_point_clouds.py", *(argv or sys.argv[1:])]
        ),
        **outcome,
    }
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    stem.with_suffix(".md").write_text(markdown(report))
    print(markdown(report))
    print(f"total {report['total_s']} s; report: {stem.with_suffix('.json')}")
    if not args.keep:
        shutil.rmtree(workdir / "data", ignore_errors=True)
        shutil.rmtree(workdir / "workspaces", ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
