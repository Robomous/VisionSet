"""A two-revision Alembic chain for testing the revision runner, never shipped.

The revisions are written into a directory the caller owns, so no test revision exists
inside the package the real chain is read from.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

FORMATS: Final = {"t1": 1001, "t2": 1002}

_FIRST = """
import sqlalchemy as sa
from alembic import op

revision = "t1"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "widget",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
    )
    op.execute("INSERT INTO widget (id, name) VALUES (1, 'first')")
"""

_SECOND = """
import sqlalchemy as sa
from alembic import op

revision = "t2"
down_revision = "t1"


def upgrade() -> None:
    op.add_column("widget", sa.Column("size", sa.Integer, nullable=True))
"""

#: Fails after its own DDL, so its rollback is observable too.
_FAILING_SECOND = """
import sqlalchemy as sa
from alembic import op

revision = "t2"
down_revision = "t1"


def upgrade() -> None:
    op.add_column("widget", sa.Column("size", sa.Integer, nullable=True))
    op.execute("INSERT INTO widget (id, name) VALUES (1, 'duplicate')")
"""


def write_chain(directory: Path, *, through: int = 2, failing_second: bool = False) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "t1_create_widget.py").write_text(_FIRST, encoding="utf-8")
    if through >= 2:
        second = _FAILING_SECOND if failing_second else _SECOND
        (directory / "t2_add_size.py").write_text(second, encoding="utf-8")
    return directory


def formats_through(through: int) -> dict[str, int]:
    return dict(list(FORMATS.items())[:through])
