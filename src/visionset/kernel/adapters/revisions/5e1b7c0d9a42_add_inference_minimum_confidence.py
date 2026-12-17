"""``inference_provenance.minimum_confidence``: the score floor a label cleared when it was written.

Nullable, and NULL means not recorded, which is every row that exists: nothing is backfilled,
because the floor a past run applied is not recoverable from the label, and no row id changes.
"""

import sqlalchemy as sa
from alembic import op

revision = "5e1b7c0d9a42"
down_revision = "508f68ab664a"


def upgrade() -> None:
    op.add_column(
        "inference_provenance", sa.Column("minimum_confidence", sa.Float(), nullable=True)
    )
