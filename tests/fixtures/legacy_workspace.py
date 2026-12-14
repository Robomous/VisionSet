"""A database at the end of the frozen legacy chain, built the way builds before the cutover did.

A fresh store now runs the revisions and records one, so a test that needs a legacy file
builds it here: the legacy migrations a file is missing, from an empty one included,
stamped at the last of them, with no ``alembic_version``.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event

from visionset.kernel.adapters.migrations import FORMAT_VERSION as L
from visionset.kernel.adapters.migrations import run_legacy_steps


def legacy_at_l(path: Path) -> Path:
    """Bring ``path``, absent or legacy, to format L the way a pre-Alembic build opened it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}")
    event.listen(engine, "connect", lambda driver, _: driver.execute("PRAGMA foreign_keys = ON"))
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA journal_mode = WAL")
            connection.exec_driver_sql("BEGIN")
            stored = None
            if connection.exec_driver_sql(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = '_visionset_meta'"
            ).first():
                stored = connection.exec_driver_sql(
                    "SELECT format_version FROM _visionset_meta"
                ).scalar_one_or_none()
            run_legacy_steps(connection, stored, path)
            connection.exec_driver_sql("DELETE FROM _visionset_meta")
            connection.exec_driver_sql(
                "INSERT INTO _visionset_meta (id, format_version) VALUES (1, ?)", (L,)
            )
            connection.commit()
    finally:
        engine.dispose()
    return path
