"""``annotation_job_asset.pre_labeled_revision``: the unjudged labels an acceptance landed over.

Nullable, and NULL means no acceptance moved the asset off ``pre_labeled``. Nothing is
backfilled: an ``annotated`` row does not say how it got there, so a frame accepted on before
this revision stays ``annotated`` when that acceptance is undone.
"""

import sqlalchemy as sa
from alembic import op

revision = "b7d20c4e81fa"
down_revision = "9c3f5a27e6d1"


def upgrade() -> None:
    op.add_column(
        "annotation_job_asset", sa.Column("pre_labeled_revision", sa.String(), nullable=True)
    )
