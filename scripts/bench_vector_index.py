"""Measure the exact vector index over synthetic stored embeddings of a chosen size.

Generates seeded random float32 vectors at run time, in the stored embedding encoding,
into one file under a work directory, then, for each size in a fresh child process so its
peak RSS is its own, drives the kernel's own code over them: the checked blob read
(``read_stored``) and ``index_entry`` for every vector (load), ``InMemoryVectorIndex.build``
(build), and exact top-k queries (query). Load reads one local file, not one blob file per
vector, and no workspace. For ``--service-sizes`` a second child per size makes a real
workspace of that many assets with stored vectors (not timed) and times
``VectorIndexService.build`` and ``VectorIndexService.query``, which reads the project's
current keys on every call, then labels each asset with one box and promotes the assets into
the dataset (not timed) and times ``VectorIndexService.search``, which builds its index on
every call. No media is involved.
The first in-memory query is a stored vector, and the run stops unless it finds itself
first. No approximate index is evaluated: none is importable without a new dependency.

Usage:
    uv run python scripts/bench_vector_index.py
    uv run python scripts/bench_vector_index.py --sizes 1000,10000 --queries 50
    uv run python scripts/bench_vector_index.py --workdir workspace-data/bench-vectors

Not run in CI. See docs/content/performance.md#vector-index for the recorded numbers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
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
from array import array
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any, BinaryIO
from uuid import UUID

SCRIPT = Path(__file__).resolve()
REPO_ROOT = SCRIPT.parent.parent
DEFAULT_SIZES = (1_000, 10_000, 100_000)
DEFAULT_SERVICE_SIZES = (1_000, 10_000)
DEFAULT_DIMENSION = 768
DEFAULT_QUERIES = 20
DEFAULT_K = 10
SEED = 1770
CHILD_TIMEOUT_S = 3600
MODEL_FIELDS = {"model_id": "bench/synthetic", "revision": "0" * 40, "preprocessing_hash": "bench"}


def _vector(rng: random.Random, dimension: int) -> array[float]:
    return array("f", [rng.random() * 2.0 - 1.0 for _ in range(dimension)])


def write_vectors(path: Path, count: int, dimension: int, seed: int = SEED) -> int:
    """``count`` encoded vectors back to back in ``path``, their hashes beside it; the bytes."""
    from visionset.kernel.domain import EmbeddingVector, encode_embedding

    rng = random.Random(seed)
    with path.open("wb") as data, path.with_suffix(".hashes").open("w") as hashes:
        for _ in range(count):
            blob = encode_embedding(EmbeddingVector.of(_vector(rng, dimension)))
            data.write(blob)
            hashes.write(hashlib.sha256(blob).hexdigest() + "\n")
    return path.stat().st_size


class _FileBlobs:
    """The vectors file as a blob store: each content hash names one fixed-size slice."""

    def __init__(self, path: Path, hashes: list[str], size: int) -> None:
        self._file = path.open("rb")
        self._at = {content: n * size for n, content in enumerate(hashes)}
        self._size = size

    def get(self, content_hash: str) -> BinaryIO:
        self._file.seek(self._at[content_hash])
        return BytesIO(self._file.read(self._size))

    def close(self) -> None:
        self._file.close()


def _status_kib(key: str) -> int:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith(key + ":"):
            return int(line.split()[1])
    raise OSError(key)


def _rss_bytes(key: str) -> int:
    try:
        return _status_kib(key) * 1024
    except OSError:
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024


def _percentile(samples: list[float], share: float) -> float:
    ordered = sorted(samples)
    return ordered[min(len(ordered) - 1, max(0, round(share * len(ordered)) - 1))]


def measure(path: Path, dimension: int, queries: int, k: int, seed: int = SEED) -> dict[str, Any]:
    """Load, build and query the index over the vectors ``write_vectors`` put in ``path``."""
    from visionset.kernel.adapters import InMemoryVectorIndex
    from visionset.kernel.domain import (
        EMBEDDING_HEADER_SIZE,
        EmbeddingModel,
        EmbeddingSubjectKind,
        EmbeddingVector,
        StoredEmbedding,
    )
    from visionset.kernel.domain.vector_index import VectorIndexSpec, index_entry
    from visionset.kernel.services.embedding_service import read_stored

    hashes = path.with_suffix(".hashes").read_text().split()
    size = EMBEDDING_HEADER_SIZE + 4 * dimension
    blobs = _FileBlobs(path, hashes, size)
    model = EmbeddingModel(**MODEL_FIELDS)
    spec = VectorIndexSpec.of(model, EmbeddingSubjectKind.ASSET)
    now = datetime.now(UTC)
    startup_rss = _rss_bytes("VmRSS")

    started = time.perf_counter()
    entries = []
    for n, content_hash in enumerate(hashes):
        descriptor = StoredEmbedding(
            key=hashlib.sha256(f"bench-{n}".encode()).hexdigest(),
            kind=EmbeddingSubjectKind.ASSET,
            asset_id=UUID(int=n + 1),
            **MODEL_FIELDS,
            dimension=dimension,
            content_hash=content_hash,
            created_at=now,
        )
        entries.append(index_entry(spec, descriptor, read_stored(blobs, descriptor)))
    load_s = time.perf_counter() - started
    blobs.close()

    started = time.perf_counter()
    index = InMemoryVectorIndex.build(spec, entries)
    build_s = time.perf_counter() - started
    del entries

    rng = random.Random(seed + 1)
    first = index.entries()[0]
    asks = [EmbeddingVector.of(first.values)]
    asks += [EmbeddingVector.of(_vector(rng, dimension)) for _ in range(queries - 1)]
    walls_ms = []
    for n, ask in enumerate(asks):
        started = time.perf_counter()
        found = index.query(ask, model, k)
        walls_ms.append((time.perf_counter() - started) * 1000)
        if len(found.hits) != min(k, len(index)) or found.identity != index.identity:
            raise SystemExit(f"query {n} answered {len(found.hits)} hits for k={k}")
        if n == 0 and (found.hits[0].key != first.key or found.hits[0].score < 1 - 1e-6):
            raise SystemExit("a stored vector did not find itself first")
    return {
        "vectors": len(index),
        "dimension": index.dimension,
        "k": k,
        "queries": len(walls_ms),
        "load_s": round(load_s, 3),
        "build_s": round(build_s, 3),
        "query_ms": [round(wall, 3) for wall in walls_ms],
        "query_p50_ms": round(statistics.median(walls_ms), 3),
        "query_p95_ms": round(_percentile(walls_ms, 0.95), 3),
        "startup_rss_bytes": startup_rss,
        "peak_rss_bytes": _rss_bytes("VmHWM"),
        "blob_bytes": path.stat().st_size,
        "index_disk_bytes": 0,
        "identity": index.identity,
        "recall_at_k": None,
    }


class _Seeded:
    """An embedding provider answering seeded vectors in the order it is asked."""

    def __init__(self, dimension: int, seed: int) -> None:
        self._rng = random.Random(seed)
        self._dimension = dimension

    def embed(self, request: Any) -> Any:
        from visionset.kernel.domain import EmbeddingResult, EmbeddingVector

        for key in request.expected_keys():
            yield EmbeddingResult(key, EmbeddingVector.of(_vector(self._rng, self._dimension)))


def measure_service(
    workspace: Path, count: int, dimension: int, queries: int, k: int, seed: int = SEED
) -> dict[str, Any]:
    """Build and query through ``VectorIndexService`` over a real workspace of ``count`` assets.

    The workspace, its assets (a few bytes each, not images) and their stored vectors are made
    first and not timed. A service query reads the project's current keys before it scores.
    """
    from visionset.kernel.domain import (
        MAX_EMBEDDING_SUBJECTS,
        Asset,
        EmbeddingModel,
        EmbeddingSubject,
        EmbeddingVector,
        SimilarityQuery,
        SimilaritySubject,
    )
    from visionset.kernel.services import EmbeddingService, ProjectService, WorkspaceService
    from visionset.kernel.services.vector_index_service import VectorIndexService

    started = time.perf_counter()
    opened = WorkspaceService.init(workspace)
    try:
        project = ProjectService(opened).create("bench")
        with opened.unit_of_work() as uow:
            ids = [
                uow.assets.add(
                    Asset(
                        project_id=project.id,
                        content_hash=opened.blob_store.put(BytesIO(f"asset-{n}".encode())),
                        uri=f"bench/{n}.png",
                        width=32,
                        height=32,
                    )
                ).id
                for n in range(count)
            ]
        model = EmbeddingModel(**MODEL_FIELDS)
        provider = _Seeded(dimension, seed)
        embeddings = EmbeddingService(opened)
        for start in range(0, count, MAX_EMBEDDING_SUBJECTS):
            chunk = ids[start : start + MAX_EMBEDDING_SUBJECTS]
            subjects = [EmbeddingSubject.of_asset(asset_id) for asset_id in chunk]
            embeddings.embed(project.id, subjects, model, provider)
        setup_s = time.perf_counter() - started

        service = VectorIndexService(opened)
        started = time.perf_counter()
        index = service.build(project.id, model)
        build_s = time.perf_counter() - started
        rng = random.Random(seed + 1)
        walls_ms = []
        for _ in range(queries):
            ask = EmbeddingVector.of(_vector(rng, dimension))
            started = time.perf_counter()
            found = service.query(project.id, index, ask, model, k)
            walls_ms.append((time.perf_counter() - started) * 1000)
            if len(found.hits) != min(k, count) or found.stale:
                raise SystemExit(f"a service query answered {len(found.hits)} hits")
        started = time.perf_counter()
        _promote(opened, project.id, ids)
        setup_s += time.perf_counter() - started
        search_ms = []
        for n in range(queries):
            query = SimilarityQuery(subject=SimilaritySubject(asset_id=ids[n % count]), limit=k)
            started = time.perf_counter()
            searched = service.search(project.id, query, model)
            search_ms.append((time.perf_counter() - started) * 1000)
            if len(searched.hits) != min(k, count - 1) or searched.considered != count - 1:
                raise SystemExit(f"a search answered {len(searched.hits)} hits")
    finally:
        opened.close()
    return {
        "vectors": len(index),
        "dimension": dimension,
        "setup_s": round(setup_s, 3),
        "service_build_s": round(build_s, 3),
        "service_query_p50_ms": round(statistics.median(walls_ms), 3),
        "service_query_p95_ms": round(_percentile(walls_ms, 0.95), 3),
        "search_p50_ms": round(statistics.median(search_ms), 3),
        "search_p95_ms": round(_percentile(search_ms, 0.95), 3),
        "peak_rss_bytes": _rss_bytes("VmHWM"),
    }


def _promote(workspace: Any, project_id: UUID, asset_ids: list[UUID]) -> None:
    from visionset.kernel.domain import (
        Annotation,
        AssetProgress,
        BboxGeometry,
        GeometryType,
        LabelClass,
    )
    from visionset.kernel.services import (
        AnnotationService,
        BatchService,
        DatasetService,
        JobService,
        SchemaService,
    )

    SchemaService(workspace).create_version(
        project_id, [LabelClass(name="thing", geometries=(GeometryType.BBOX,))]
    )
    batches, jobs = BatchService(workspace), JobService(workspace)
    batch = batches.create(project_id, "bench", asset_ids)
    batches.approve(batch.id)
    batches.start(batch.id)
    (job,) = batches.jobs(batch.id)
    jobs.start(job.id)
    AnnotationService(workspace).add(
        job.id,
        [
            Annotation(
                asset_id=asset_id,
                label_class="thing",
                schema_version=1,
                geometry=BboxGeometry(x=1.0, y=1.0, width=8.0, height=8.0),
                provenance="human",
            )
            for asset_id in asset_ids
        ],
    )
    for asset_id in asset_ids:
        jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
    batches.finish(batch.id)
    DatasetService(workspace).promote(batch.id)


def child_main(
    path: Path, dimension: int, queries: int, k: int, result: Path, service: int | None
) -> None:
    if service is None:
        outcome = measure(path, dimension, queries, k)
    else:
        outcome = measure_service(path, service, dimension, queries, k)
    result.write_text(json.dumps(outcome))


def _run_child(
    path: Path, dimension: int, queries: int, k: int, service: int | None = None
) -> dict[str, Any]:
    result = path.with_suffix(".json")
    command = [
        sys.executable,
        str(SCRIPT),
        "--child",
        str(path),
        *([] if service is None else ["--service", str(service)]),
        "--dimension",
        str(dimension),
        "--queries",
        str(queries),
        "--k",
        str(k),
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


def _git(*args: str) -> str | None:
    done = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def environment() -> dict[str, Any]:
    status = _git("status", "--porcelain")
    return {
        "cpu": _cpu_model(),
        "logical_cpus": os.cpu_count(),
        "memory_gib": _memory_gib(),
        "python": platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "commit": _git("rev-parse", "--short", "HEAD") or None,
        "dirty": bool(status) if status is not None else None,
        "date": datetime.now(UTC).date().isoformat(),
    }


def _mib(value: float) -> str:
    return f"{value / 2**20:,.1f}"


def markdown(report: dict[str, Any]) -> str:
    env = report["environment"]
    lines = [
        f"Host: {env['cpu']}, {env['logical_cpus']} logical CPUs, {env['memory_gib']} GiB RAM, "
        f"{env['os']}, Python {env['python']}, commit {env['commit']}"
        f"{' (dirty)' if env['dirty'] else ''}, {env['date']}. Command: `{report['command']}`",
        "",
        "| Vectors | Dim | Load s | Build s | Query p50 ms | Query p95 ms | Peak RSS MiB "
        "| Startup RSS MiB | Blobs MiB | Index on disk | Recall@k |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in report["rows"]:
        recall = "exact (no ANN)" if row["recall_at_k"] is None else f"{row['recall_at_k']:.3f}"
        lines.append(
            f"| {row['vectors']:,} | {row['dimension']} | {row['load_s']:.3f} | "
            f"{row['build_s']:.3f} | {row['query_p50_ms']:.1f} | {row['query_p95_ms']:.1f} | "
            f"{_mib(row['peak_rss_bytes'])} | {_mib(row['startup_rss_bytes'])} | "
            f"{_mib(row['blob_bytes'])} | {row['index_disk_bytes']} B | {recall} |"
        )
    if report.get("service_rows"):
        lines += [
            "",
            "| Vectors | Dim | Service build s | Service query p50 ms | Service query p95 ms "
            "| Search p50 ms | Search p95 ms | Peak RSS MiB |",
            "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for row in report["service_rows"]:
            lines.append(
                f"| {row['vectors']:,} | {row['dimension']} | {row['service_build_s']:.3f} | "
                f"{row['service_query_p50_ms']:.1f} | {row['service_query_p95_ms']:.1f} | "
                f"{row['search_p50_ms']:.1f} | {row['search_p95_ms']:.1f} | "
                f"{_mib(row['peak_rss_bytes'])} |"
            )
    return "\n".join(lines) + "\n"


def run(
    sizes: tuple[int, ...],
    dimension: int,
    queries: int,
    k: int,
    workdir: Path,
    service_sizes: tuple[int, ...] = (),
) -> dict[str, Any]:
    """Every size in its own child; what each leaves in ``workdir`` is removed after it."""
    rows = []
    for count in sizes:
        path = workdir / f"vectors-{count}.bin"
        started = time.perf_counter()
        write_vectors(path, count, dimension)
        print(f"generated {count:,} x {dimension} in {time.perf_counter() - started:.1f} s")
        row = _run_child(path, dimension, queries, k)
        print(
            f"{count:>8,} load {row['load_s']:.2f}s build {row['build_s']:.2f}s "
            f"query p50 {row['query_p50_ms']:.1f}ms p95 {row['query_p95_ms']:.1f}ms "
            f"rss {_mib(row['peak_rss_bytes'])} MiB",
            flush=True,
        )
        rows.append(row)
        for leftover in (path, path.with_suffix(".hashes"), path.with_suffix(".json")):
            leftover.unlink()
    service_rows = []
    for count in service_sizes:
        workspace = workdir / f"workspace-{count}"
        row = _run_child(workspace, dimension, queries, k, service=count)
        print(
            f"{count:>8,} service build {row['service_build_s']:.2f}s "
            f"query p50 {row['service_query_p50_ms']:.1f}ms "
            f"p95 {row['service_query_p95_ms']:.1f}ms search p50 {row['search_p50_ms']:.1f}ms "
            f"p95 {row['search_p95_ms']:.1f}ms (setup {row['setup_s']:.1f}s)",
            flush=True,
        )
        service_rows.append(row)
        shutil.rmtree(workspace)
        workspace.with_suffix(".json").unlink()
    return {"rows": rows, "service_rows": service_rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--sizes",
        default=",".join(str(n) for n in DEFAULT_SIZES),
        help="comma-separated vector counts (default: %(default)s)",
    )
    parser.add_argument(
        "--service-sizes",
        default=",".join(str(n) for n in DEFAULT_SERVICE_SIZES),
        help="comma-separated asset counts measured through VectorIndexService over a real "
        "workspace; empty for none (default: %(default)s)",
    )
    parser.add_argument("--dimension", type=int, default=DEFAULT_DIMENSION)
    parser.add_argument("--queries", type=int, default=DEFAULT_QUERIES)
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    parser.add_argument("--workdir", type=Path, help="where the generated vectors go")
    parser.add_argument("--report", type=Path, help="report path stem (default: <workdir>/report)")
    parser.add_argument("--child", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--result", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--service", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.child:
        child_main(args.child, args.dimension, args.queries, args.k, args.result, args.service)
        return 0

    sizes = tuple(int(n) for n in args.sizes.split(","))
    service_sizes = tuple(int(n) for n in args.service_sizes.split(",") if n)
    if min((*sizes, *service_sizes)) < 1 or args.dimension < 1 or args.queries < 1 or args.k < 1:
        parser.error("every size, --dimension, --queries and --k must be at least 1")
    workdir = (args.workdir or Path(tempfile.mkdtemp(prefix="visionset-vector-bench-"))).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    stem = args.report or workdir / "report"
    started = time.perf_counter()
    outcome = run(sizes, args.dimension, args.queries, args.k, workdir, service_sizes)
    report = {
        "total_s": round(time.perf_counter() - started, 1),
        "environment": environment(),
        "command": shlex.join(
            ["uv", "run", "python", "scripts/bench_vector_index.py", *(argv or sys.argv[1:])]
        ),
        **outcome,
    }
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    stem.with_suffix(".md").write_text(markdown(report))
    print(markdown(report))
    print(f"total {report['total_s']} s; report: {stem.with_suffix('.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
