"""Saved curation views: a view per project, its immutable revisions, and their items.

Three new tables and nothing else changed, so no row of an existing table is read or moved.
"""

from alembic import op

revision = "508f68ab664a"
down_revision = "ac4271da53b3"


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE curation_view (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    created_at VARCHAR NOT NULL,
    updated_at VARCHAR NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_curation_view_project_name UNIQUE (project_id, name),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_curation_view_project_id ON curation_view (project_id)")
    op.execute(
        """
CREATE TABLE curation_view_revision (
    id CHAR(32) NOT NULL,
    view_id CHAR(32) NOT NULL,
    number INTEGER NOT NULL,
    mode VARCHAR NOT NULL,
    spec JSON NOT NULL,
    spec_digest VARCHAR NOT NULL,
    evidence JSON,
    result_digest VARCHAR,
    items INTEGER NOT NULL,
    created_at VARCHAR NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_curation_view_revision_number UNIQUE (view_id, number),
    FOREIGN KEY(view_id) REFERENCES curation_view (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_curation_view_revision_view_id ON curation_view_revision (view_id)")
    op.execute(
        """
CREATE TABLE curation_view_item (
    revision_id CHAR(32) NOT NULL,
    position INTEGER NOT NULL,
    item_key VARCHAR NOT NULL,
    asset_id CHAR(32) NOT NULL,
    occurrence_id CHAR(32),
    annotation_id CHAR(32),
    related_asset_id CHAR(32),
    item_group VARCHAR,
    score FLOAT,
    status VARCHAR NOT NULL,
    status_at VARCHAR,
    PRIMARY KEY (revision_id, position),
    CONSTRAINT uq_curation_view_item_key UNIQUE (revision_id, item_key),
    FOREIGN KEY(revision_id) REFERENCES curation_view_revision (id) ON DELETE CASCADE
)
"""
    )
