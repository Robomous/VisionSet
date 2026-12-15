"""The vector index benchmark measures what it says, on vectors small enough to run in a second."""

from __future__ import annotations

from pathlib import Path

from scripts.bench_vector_index import (
    environment,
    markdown,
    measure,
    measure_service,
    run,
    write_vectors,
)

COUNT = 40
DIMENSION = 8


def test_a_generated_set_is_loaded_built_and_queried(tmp_path: Path) -> None:
    path = tmp_path / "vectors.bin"
    size = write_vectors(path, COUNT, DIMENSION)

    row = measure(path, DIMENSION, queries=3, k=5)

    assert size == COUNT * (12 + 4 * DIMENSION)
    assert (row["vectors"], row["dimension"], row["queries"], row["k"]) == (COUNT, DIMENSION, 3, 5)
    assert len(row["query_ms"]) == 3 and row["index_disk_bytes"] == 0
    assert row["recall_at_k"] is None and len(row["identity"]) == 64
    assert row["peak_rss_bytes"] >= row["startup_rss_bytes"] > 0
    report = {"environment": environment(), "command": "test", "rows": [row]}
    assert "| 40 | 8 |" in markdown(report)


def test_the_same_seed_writes_the_same_vectors_and_the_same_index(tmp_path: Path) -> None:
    one, two = tmp_path / "one.bin", tmp_path / "two.bin"
    write_vectors(one, COUNT, DIMENSION)
    write_vectors(two, COUNT, DIMENSION)

    assert one.read_bytes() == two.read_bytes()
    assert (
        measure(one, DIMENSION, queries=1, k=1)["identity"]
        == measure(two, DIMENSION, queries=1, k=1)["identity"]
    )


def test_the_service_is_built_and_queried_over_a_real_workspace(tmp_path: Path) -> None:
    row = measure_service(tmp_path / "ws", 30, DIMENSION, queries=2, k=4)

    assert (row["vectors"], row["dimension"]) == (30, DIMENSION)
    assert {"service_build_s", "service_query_p50_ms", "service_query_p95_ms"} <= set(row)
    assert {"search_p50_ms", "search_p95_ms"} <= set(row)


def test_a_run_leaves_nothing_in_its_work_directory(tmp_path: Path) -> None:
    outcome = run((COUNT,), DIMENSION, 2, 3, tmp_path, service_sizes=(12,))

    assert [row["vectors"] for row in outcome["rows"]] == [COUNT]
    assert [row["vectors"] for row in outcome["service_rows"]] == [12]
    assert list(tmp_path.iterdir()) == []
    report = {"environment": environment(), "command": "test", **outcome}
    assert "| 12 | 8 |" in markdown(report)
