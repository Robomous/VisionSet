"""``curation_view_revision.coverage``: how much of its scope a stored vector comparison read.

Nullable JSON, and NULL means not recorded, which is every row that exists: nothing is
backfilled, because the counts a past run compared are not recoverable from its items.
"""

import sqlalchemy as sa
from alembic import op

revision = "9c3f5a27e6d1"
down_revision = "5e1b7c0d9a42"


def upgrade() -> None:
    op.add_column("curation_view_revision", sa.Column("coverage", sa.JSON(), nullable=True))
