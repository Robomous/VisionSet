"""``ingest_input``: each item an ingest job or a video import read, and the asset it became.

Nothing is backfilled: no earlier generation recorded which items a run read.
"""

from alembic import op

revision = "b4f7d92c60ae"
down_revision = "e8a2c5d7f014"


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE ingest_input (
    id CHAR(32) NOT NULL,
    ingest_job_id CHAR(32),
    video_import_id CHAR(32),
    position INTEGER NOT NULL,
    name VARCHAR NOT NULL,
    outcome VARCHAR NOT NULL,
    asset_id CHAR(32),
    PRIMARY KEY (id),
    CONSTRAINT uq_ingest_input_job_position UNIQUE (ingest_job_id, position),
    CONSTRAINT uq_ingest_input_import_position UNIQUE (video_import_id, position),
    CONSTRAINT ck_ingest_input_one_owner
        CHECK ((ingest_job_id IS NULL) <> (video_import_id IS NULL)),
    FOREIGN KEY(ingest_job_id) REFERENCES ingest_job (id) ON DELETE CASCADE,
    FOREIGN KEY(video_import_id) REFERENCES video_import (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE SET NULL
)
"""
    )
    op.execute("CREATE INDEX ix_ingest_input_asset_id ON ingest_input (asset_id)")
