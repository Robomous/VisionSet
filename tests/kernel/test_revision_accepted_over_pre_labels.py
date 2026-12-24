"""The revision that adds ``annotation_job_asset.pre_labeled_revision`` (#2125)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from tests.fixtures.baseline_chain import baseline_chain

from visionset.kernel.adapters.revision_runner import packaged_chain, upgrade


def test_an_existing_row_keeps_its_progress_and_records_no_acceptance(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'visionset.db'}")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            upgrade(connection, baseline_chain(tmp_path / "baseline"))
            connection.exec_driver_sql(
                "INSERT INTO annotation_job_asset (job_id, asset_id, progress) "
                "VALUES ('a', 'b', 'annotated')"
            )
            upgrade(connection, packaged_chain())
            rows = connection.exec_driver_sql(
                "SELECT progress, pre_labeled_revision FROM annotation_job_asset"
            ).all()
    finally:
        engine.dispose()
    assert [tuple(row) for row in rows] == [("annotated", None)]
