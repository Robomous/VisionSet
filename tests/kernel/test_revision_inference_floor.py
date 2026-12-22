"""The revision that adds ``inference_provenance.minimum_confidence`` (#1757)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import create_engine
from tests.fixtures.baseline_chain import baseline_chain

from visionset.kernel.adapters.revision_runner import RevisionChain, packaged_chain, upgrade
from visionset.kernel.adapters.revisions import FORMATS

BASELINE, FLOOR, HEAD = FORMATS[0], FORMATS[2], FORMATS[-1]


def _upgrade(path: Path, chain: RevisionChain) -> None:
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            upgrade(connection, chain)
            connection.commit()
    finally:
        engine.dispose()


def _columns(path: Path) -> dict[str, tuple[str, int]]:
    connection = sqlite3.connect(path)
    try:
        return {
            row[1]: (row[2], row[3])
            for row in connection.execute("PRAGMA table_info(inference_provenance)")
        }
    finally:
        connection.close()


def test_the_revision_follows_the_newest_earlier_one_by_one_format() -> None:
    assert FLOOR[1] == FORMATS[1][1] + 1


def test_a_baseline_file_gains_a_nullable_column_and_keeps_every_row(tmp_path: Path) -> None:
    path = tmp_path / "visionset.db"
    _upgrade(path, baseline_chain(tmp_path / "baseline"))
    assert "minimum_confidence" not in _columns(path)
    connection = sqlite3.connect(path)
    connection.execute(
        "INSERT INTO inference_provenance (id, model_id, model_revision) "
        "VALUES ('a8a2f4ecad695b2cb109084e4537e6de', 'acme/detector', 'abc123')"
    )
    connection.commit()
    connection.close()

    _upgrade(path, packaged_chain())

    assert _columns(path)["minimum_confidence"] == ("FLOAT", 0)
    connection = sqlite3.connect(path)
    try:
        assert connection.execute(
            "SELECT id, model_id, minimum_confidence FROM inference_provenance"
        ).fetchall() == [("a8a2f4ecad695b2cb109084e4537e6de", "acme/detector", None)]
        assert connection.execute("SELECT version_num FROM alembic_version").fetchall() == [
            (HEAD[0],)
        ]
        assert connection.execute("SELECT format_version FROM _visionset_meta").fetchall() == [
            (HEAD[1],)
        ]
    finally:
        connection.close()


def test_a_fresh_file_has_the_column_through_the_whole_chain(tmp_path: Path) -> None:
    path = tmp_path / "visionset.db"
    _upgrade(path, packaged_chain())
    assert _columns(path)["minimum_confidence"] == ("FLOAT", 0)
