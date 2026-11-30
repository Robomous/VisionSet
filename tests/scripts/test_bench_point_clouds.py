"""The scan benchmark harness measures what it says, on a scan small enough to run in a second."""

from __future__ import annotations

from pathlib import Path

from scripts.bench_point_clouds import (
    OPERATIONS,
    REFUSAL_TEXT,
    environment,
    markdown,
    run_operation,
    write_refusal,
    write_scan,
)

POINTS = 2_000


def test_every_operation_runs_on_a_generated_scan(tmp_path: Path) -> None:
    folder = tmp_path / "scan"
    folder.mkdir()
    scan = folder / "scan.pcd"
    write_scan(scan, POINTS)
    workspace = tmp_path / "ws"
    workspace.mkdir()

    rows = [run_operation("ingest", scan, workspace)]
    assert rows[0]["created"] == 1 and rows[0]["failed"] == 0
    (workspace / "state.json").write_text(
        f'{{"project_id": "{rows[0]["project_id"]}", "index": 0}}'
    )
    rows += [run_operation(name, scan, workspace) for name in OPERATIONS[1:]]

    assert [row["operation"] for row in rows] == list(OPERATIONS)
    assert rows[1]["result"] == POINTS
    assert all(len(row["walls"]) == 1 and row["peak_rss_bytes"] >= 0 for row in rows)
    report = {
        "environment": environment(tmp_path),
        "repeats": 1,
        "command": "test",
        "scans": [{"name": "2,000 points", "bytes": scan.stat().st_size, "rows": rows}],
    }
    assert markdown(report).count("| 2,000 points |") == len(OPERATIONS)


def test_an_over_limit_header_is_refused_before_decoding_by_the_limit_it_exceeds(
    tmp_path: Path,
) -> None:
    for kind, text in REFUSAL_TEXT.items():
        scan = tmp_path / f"refuse-{kind}.pcd"
        write_refusal(scan, kind)
        row = run_operation("probe", scan, tmp_path)
        assert row["result"].startswith("UnsupportedMedia")
        assert text in row["result"]
        other = next(t for k, t in REFUSAL_TEXT.items() if k != kind)
        assert other not in row["result"]

        folder = tmp_path / kind
        folder.mkdir()
        (folder / scan.name).write_bytes(scan.read_bytes())
        workspace = tmp_path / f"ws-{kind}"
        workspace.mkdir()
        ingest = run_operation("ingest", folder / scan.name, workspace)
        assert (ingest["created"], ingest["failed"]) == (0, 1)
        assert text in ingest["reason"]
