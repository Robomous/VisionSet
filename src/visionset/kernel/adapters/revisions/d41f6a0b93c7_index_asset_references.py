"""Indexes on the asset side of batch, job and dataset membership.

Deleting an asset makes SQLite look for its rows in every table that references it. Without
these, each deleted asset scans all three tables whole.
"""

from alembic import op

revision = "d41f6a0b93c7"
down_revision = "b7d20c4e81fa"


def upgrade() -> None:
    for table in ("batch_asset", "annotation_job_asset", "dataset_member"):
        op.create_index(f"ix_{table}_asset_id", table, ["asset_id"])
