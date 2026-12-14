"""The baseline: every table and index of the final legacy generation, from its own text.

Each statement is the ``CREATE`` text SQLite stored for a database the legacy chain
built to its last generation, with only its whitespace re-wrapped, so a fresh file and a
legacy one hold the same schema up to whitespace, which is what the comparison test checks.
The format marker's table is the adapter's, as the version table is Alembic's.
"""

from alembic import op

revision = "ac4271da53b3"
down_revision = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE workspace (
    id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    root_dir VARCHAR,
    PRIMARY KEY (id)
)
"""
    )
    op.execute(
        """
CREATE TABLE inference_provenance (
    id CHAR(32) NOT NULL,
    model_id VARCHAR NOT NULL,
    model_revision VARCHAR NOT NULL,
    task VARCHAR,
    prompt VARCHAR,
    runtime VARCHAR,
    components JSON,
    PRIMARY KEY (id)
)
"""
    )
    op.execute(
        """
CREATE TABLE job (
    id CHAR(32) NOT NULL,
    type VARCHAR NOT NULL,
    payload JSON DEFAULT '{}' NOT NULL,
    state VARCHAR NOT NULL,
    idempotent INTEGER DEFAULT 0 NOT NULL,
    processed INTEGER DEFAULT 0 NOT NULL,
    total INTEGER,
    failures JSON DEFAULT '[]' NOT NULL,
    error VARCHAR,
    result JSON DEFAULT '{}' NOT NULL,
    cancel_requested INTEGER DEFAULT 0 NOT NULL,
    attempt INTEGER DEFAULT 0 NOT NULL,
    worker VARCHAR,
    created_at VARCHAR NOT NULL,
    started_at VARCHAR,
    finished_at VARCHAR,
    error_code VARCHAR,
    PRIMARY KEY (id)
)
"""
    )
    op.execute("CREATE INDEX ix_job_state ON job (state)")
    op.execute("CREATE INDEX ix_job_state_created_at ON job (state, created_at)")
    op.execute(
        """
CREATE UNIQUE INDEX uq_job_live_pre_label ON job (type, json_extract(payload,
    '$.annotation_job_id')) WHERE type = 'annotation.pre_label' AND state IN ('queued',
    'running')
"""
    )
    op.execute("CREATE INDEX ix_job_type ON job (type)")
    op.execute(
        """
CREATE TABLE inference_connection (
    id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    connection_type VARCHAR NOT NULL,
    model_id VARCHAR NOT NULL,
    model_revision VARCHAR NOT NULL,
    device VARCHAR,
    precision VARCHAR,
    endpoint_url VARCHAR,
    setup_state VARCHAR NOT NULL,
    created_at VARCHAR NOT NULL,
    updated_at VARCHAR NOT NULL,
    model_family VARCHAR,
    provider_id VARCHAR,
    credential_env VARCHAR,
    origin VARCHAR,
    PRIMARY KEY (id)
)
"""
    )
    op.execute(
        """
CREATE UNIQUE INDEX uq_inference_connection_name ON inference_connection (name COLLATE
    "NOCASE")
"""
    )
    op.execute(
        """
CREATE TABLE project (
    id CHAR(32) NOT NULL,
    workspace_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    description VARCHAR,
    created_at VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(workspace_id) REFERENCES workspace (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_project_workspace_id ON project (workspace_id)")
    op.execute(
        """
CREATE UNIQUE INDEX uq_project_workspace_name ON project (workspace_id, name COLLATE
    "NOCASE")
"""
    )
    op.execute(
        """
CREATE TABLE token (
    id CHAR(32) NOT NULL,
    workspace_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    secret_hash VARCHAR NOT NULL,
    created_at VARCHAR NOT NULL,
    revoked_at VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(workspace_id) REFERENCES workspace (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_token_workspace_id ON token (workspace_id)")
    op.execute(
        """
CREATE UNIQUE INDEX uq_token_workspace_name ON token (workspace_id, name COLLATE "NOCASE")
"""
    )
    op.execute(
        """
CREATE TABLE annotation_schema (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    version INTEGER NOT NULL,
    classes JSON NOT NULL,
    description VARCHAR,
    created_at VARCHAR,
    provenance VARCHAR,
    PRIMARY KEY (id),
    CONSTRAINT uq_schema_project_version UNIQUE (project_id, version),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_annotation_schema_project_id ON annotation_schema (project_id)")
    op.execute(
        """
CREATE TABLE schema_draft (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    kind VARCHAR NOT NULL,
    classes JSON NOT NULL,
    note VARCHAR NOT NULL,
    based_on INTEGER,
    revision INTEGER NOT NULL,
    updated_at VARCHAR NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_schema_draft_project_kind UNIQUE (project_id, kind),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_schema_draft_project_id ON schema_draft (project_id)")
    op.execute(
        """
CREATE TABLE source (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    kind VARCHAR NOT NULL,
    path VARCHAR NOT NULL,
    registered_at VARCHAR NOT NULL,
    capture_params JSON NOT NULL,
    video JSON,
    display_name VARCHAR,
    calibration JSON,
    frame VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
)
"""
    )
    op.execute(
        """
CREATE UNIQUE INDEX uq_source_project_kind_path_fps_ranges_scale ON source (project_id,
    kind, path, coalesce(json_extract(video, '$.extraction_fps'), 0),
    coalesce(json_extract(video, '$.ranges'), ''), coalesce(json_extract(video,
    '$.scale_percent'), 0))
"""
    )
    op.execute("CREATE INDEX ix_source_project_id ON source (project_id)")
    op.execute(
        """
CREATE TABLE class_example_bank_entry (
    project_id CHAR(32) NOT NULL,
    schema_version INTEGER NOT NULL,
    label_class VARCHAR NOT NULL,
    polarity VARCHAR NOT NULL,
    occurrence_id CHAR(32) NOT NULL,
    entry_key VARCHAR NOT NULL,
    source_id CHAR(32) NOT NULL,
    position INTEGER NOT NULL,
    asset_id CHAR(32) NOT NULL,
    annotation_id CHAR(32),
    geometry JSON,
    revision VARCHAR NOT NULL,
    asset_content_hash VARCHAR NOT NULL,
    embedding_key VARCHAR,
    embedding_model_id VARCHAR,
    embedding_revision VARCHAR,
    embedding_preprocessing_hash VARCHAR,
    PRIMARY KEY (project_id, schema_version, label_class, polarity, occurrence_id, entry_key),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
)
"""
    )
    op.execute(
        """
CREATE TABLE asset (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    modality VARCHAR NOT NULL,
    content_hash VARCHAR NOT NULL,
    uri VARCHAR NOT NULL,
    width INTEGER,
    height INTEGER,
    format VARCHAR,
    source_id CHAR(32),
    frame_index INTEGER,
    frame_timestamp FLOAT,
    thumbnail_hash VARCHAR,
    ingested_at VARCHAR,
    calibration JSON,
    point_cloud JSON,
    group_label VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
)
"""
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_asset_project_content_hash ON asset (project_id, content_hash)"
    )
    op.execute("CREATE INDEX ix_asset_project_id ON asset (project_id)")
    op.execute("CREATE INDEX ix_asset_content_hash ON asset (content_hash)")
    op.execute(
        """
CREATE TABLE batch (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    state VARCHAR NOT NULL,
    schema_version INTEGER,
    parent_batch_id CHAR(32),
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_batch_project_id ON batch (project_id)")
    op.execute(
        """
CREATE TABLE dataset (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    description VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_dataset_project_id ON dataset (project_id)")
    op.execute(
        """
CREATE TABLE preprocessing_recipes (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    spec JSON NOT NULL,
    created_at VARCHAR NOT NULL,
    updated_at VARCHAR NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_preprocessing_recipe_project_name UNIQUE (project_id, name),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
)
"""
    )
    op.execute(
        "CREATE INDEX ix_preprocessing_recipes_project_id ON preprocessing_recipes (project_id)"
    )
    op.execute(
        """
CREATE TABLE ingest_job (
    id CHAR(32) NOT NULL,
    source_id CHAR(32) NOT NULL,
    state VARCHAR NOT NULL,
    error VARCHAR,
    batch_id CHAR(32),
    batch_name VARCHAR,
    processed INTEGER DEFAULT 0 NOT NULL,
    total INTEGER,
    failures JSON DEFAULT '[]' NOT NULL,
    group_label VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(source_id) REFERENCES source (id) ON DELETE CASCADE,
    FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE SET NULL
)
"""
    )
    op.execute("CREATE INDEX ix_ingest_job_source_id ON ingest_job (source_id)")
    op.execute(
        """
CREATE TABLE asset_depth (
    asset_id CHAR(32) NOT NULL,
    content_hash VARCHAR NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    valid_pixel_count INTEGER NOT NULL,
    min_depth_m FLOAT,
    max_depth_m FLOAT,
    source VARCHAR,
    created_at VARCHAR NOT NULL,
    origin VARCHAR DEFAULT 'imported' NOT NULL,
    PRIMARY KEY (asset_id),
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
)
"""
    )
    op.execute(
        """
CREATE TABLE asset_embedding (
    "key" VARCHAR NOT NULL,
    asset_id CHAR(32) NOT NULL,
    kind VARCHAR NOT NULL,
    annotation_id CHAR(32),
    occurrence_id CHAR(32),
    model_id VARCHAR NOT NULL,
    revision VARCHAR NOT NULL,
    preprocessing_hash VARCHAR NOT NULL,
    dimension INTEGER NOT NULL,
    content_hash VARCHAR NOT NULL,
    created_at VARCHAR NOT NULL,
    PRIMARY KEY ("key", asset_id),
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_asset_embedding_asset_id ON asset_embedding (asset_id)")
    op.execute(
        """
CREATE TABLE batch_asset (
    batch_id CHAR(32) NOT NULL,
    asset_id CHAR(32) NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (batch_id, asset_id),
    FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
)
"""
    )
    op.execute(
        """
CREATE TABLE task_group (
    id CHAR(32) NOT NULL,
    batch_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_task_group_batch_id ON task_group (batch_id)")
    op.execute(
        """
CREATE TABLE annotation (
    id CHAR(32) NOT NULL,
    asset_id CHAR(32) NOT NULL,
    label_class VARCHAR NOT NULL,
    schema_version INTEGER NOT NULL,
    geometry JSON NOT NULL,
    provenance VARCHAR NOT NULL,
    model_ref VARCHAR,
    confidence FLOAT,
    attributes JSON DEFAULT '{}' NOT NULL,
    job_id CHAR(32),
    inference_id CHAR(32),
    derivation JSON,
    PRIMARY KEY (id),
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_annotation_asset_id ON annotation (asset_id)")
    op.execute("CREATE INDEX ix_annotation_label_class ON annotation (label_class)")
    op.execute(
        """
CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation (asset_id,
    label_class) WHERE json_extract(geometry, '$.type') = 'classification_tag'
"""
    )
    op.execute(
        """
CREATE TABLE dataset_member (
    id CHAR(32) NOT NULL,
    dataset_id CHAR(32) NOT NULL,
    asset_id CHAR(32) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id),
    FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_dataset_member_dataset_id ON dataset_member (dataset_id)")
    op.execute(
        """
CREATE TABLE dataset_change (
    id CHAR(32) NOT NULL,
    dataset_id CHAR(32) NOT NULL,
    operation VARCHAR NOT NULL,
    subject_ids JSON NOT NULL,
    actor VARCHAR,
    occurred_at VARCHAR NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_dataset_change_dataset_id ON dataset_change (dataset_id)")
    op.execute(
        """
CREATE TABLE release (
    id CHAR(32) NOT NULL,
    dataset_id CHAR(32) NOT NULL,
    tag VARCHAR NOT NULL,
    manifest_hash VARCHAR NOT NULL,
    schema_version INTEGER NOT NULL,
    asset_count INTEGER NOT NULL,
    annotation_count INTEGER NOT NULL,
    split JSON,
    created_at VARCHAR NOT NULL,
    visionset_version VARCHAR NOT NULL,
    unreviewed_asset_count INTEGER,
    excluded_estimated_depth_count INTEGER,
    PRIMARY KEY (id),
    CONSTRAINT uq_release_dataset_tag UNIQUE (dataset_id, tag),
    FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_release_dataset_id ON release (dataset_id)")
    op.execute(
        """
CREATE TABLE video_import (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    source_id CHAR(32) NOT NULL,
    state VARCHAR NOT NULL,
    expected_frame_count INTEGER NOT NULL,
    received_frame_count INTEGER NOT NULL,
    batch_name VARCHAR,
    target_batch_id CHAR(32),
    batch_id CHAR(32),
    started_at VARCHAR NOT NULL,
    updated_at VARCHAR NOT NULL,
    group_label VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE,
    FOREIGN KEY(source_id) REFERENCES source (id) ON DELETE CASCADE,
    FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE SET NULL
)
"""
    )
    op.execute("CREATE INDEX ix_video_import_source_id ON video_import (source_id)")
    op.execute("CREATE INDEX ix_video_import_project_id ON video_import (project_id)")
    op.execute(
        """
CREATE TABLE frame_occurrence (
    id CHAR(32) NOT NULL,
    source_id CHAR(32) NOT NULL,
    position INTEGER NOT NULL,
    timestamp FLOAT,
    asset_id CHAR(32) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_frame_occurrence_source_position UNIQUE (source_id, position),
    FOREIGN KEY(source_id) REFERENCES source (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_frame_occurrence_asset_id ON frame_occurrence (asset_id)")
    op.execute("CREATE INDEX ix_frame_occurrence_source_id ON frame_occurrence (source_id)")
    op.execute(
        """
CREATE TABLE track (
    id CHAR(32) NOT NULL,
    source_id CHAR(32) NOT NULL,
    label_class VARCHAR NOT NULL,
    external_id VARCHAR,
    PRIMARY KEY (id),
    CONSTRAINT uq_track_source_external_id UNIQUE (source_id, external_id),
    FOREIGN KEY(source_id) REFERENCES source (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_track_source_id ON track (source_id)")
    op.execute(
        """
CREATE TABLE annotation_job (
    id CHAR(32) NOT NULL,
    task_group_id CHAR(32) NOT NULL,
    state VARCHAR NOT NULL,
    assignee VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_annotation_job_task_group_id ON annotation_job (task_group_id)")
    op.execute(
        """
CREATE TABLE video_import_frame (
    id CHAR(32) NOT NULL,
    import_id CHAR(32) NOT NULL,
    ordinal INTEGER NOT NULL,
    requested_timestamp FLOAT NOT NULL,
    source_timestamp FLOAT,
    content_hash VARCHAR NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    image_format VARCHAR NOT NULL,
    thumbnail_hash VARCHAR,
    PRIMARY KEY (id),
    CONSTRAINT uq_video_import_frame_ordinal UNIQUE (import_id, ordinal),
    FOREIGN KEY(import_id) REFERENCES video_import (id) ON DELETE CASCADE
)
"""
    )
    op.execute("CREATE INDEX ix_video_import_frame_import_id ON video_import_frame (import_id)")
    op.execute(
        """
CREATE TABLE track_observation (
    id CHAR(32) NOT NULL,
    track_id CHAR(32) NOT NULL,
    occurrence_id CHAR(32) NOT NULL,
    annotation_id CHAR(32) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_track_observation_occurrence UNIQUE (track_id, occurrence_id),
    FOREIGN KEY(track_id) REFERENCES track (id) ON DELETE CASCADE,
    FOREIGN KEY(occurrence_id) REFERENCES frame_occurrence (id) ON DELETE CASCADE,
    UNIQUE (annotation_id),
    FOREIGN KEY(annotation_id) REFERENCES annotation (id) ON DELETE CASCADE
)
"""
    )
    op.execute(
        "CREATE INDEX ix_track_observation_occurrence_id ON track_observation (occurrence_id)"
    )
    op.execute("CREATE INDEX ix_track_observation_track_id ON track_observation (track_id)")
    op.execute(
        """
CREATE TABLE annotation_job_asset (
    job_id CHAR(32) NOT NULL,
    asset_id CHAR(32) NOT NULL,
    progress VARCHAR NOT NULL,
    position INTEGER DEFAULT 0 NOT NULL,
    touched_at VARCHAR,
    began_labeled INTEGER,
    bulk_confirmed INTEGER,
    PRIMARY KEY (job_id, asset_id),
    FOREIGN KEY(job_id) REFERENCES annotation_job (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
)
"""
    )
