BEGIN TRANSACTION;
CREATE TABLE _visionset_meta (
	id INTEGER NOT NULL, 
	format_version INTEGER NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "_visionset_meta" VALUES(1,45);
CREATE TABLE alembic_version (
	version_num VARCHAR(32) NOT NULL, 
	CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
INSERT INTO "alembic_version" VALUES('b7d20c4e81fa');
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
);
INSERT INTO "annotation" VALUES('7e264f1cfb264af98f8f6deab364613f','165d530a74474c92bb6f1a767fcf87d4','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 5.0, "height": 4.0}','human',NULL,NULL,'{"occluded": false}','6b1792d1d6ea4ff3af3cb9cf3596562a',NULL,'null');
INSERT INTO "annotation" VALUES('a4d8dc00dd5448a8856fe13a4c23c644','165d530a74474c92bb6f1a767fcf87d4','sign',1,'{"type": "bbox", "x": 6.5, "y": 1.25, "width": 3.0, "height": 7.75}','human',NULL,NULL,'{"occluded": true}','6b1792d1d6ea4ff3af3cb9cf3596562a',NULL,'null');
INSERT INTO "annotation" VALUES('9e9748cf761940e0b250b38252ac96f5','52061dc3115c43e4b1de35cd07ca3cb9','sign',1,'{"type": "bbox", "x": 0.0, "y": 0.0, "width": 16.0, "height": 12.0}','human',NULL,NULL,'{"occluded": false}','6b1792d1d6ea4ff3af3cb9cf3596562a',NULL,'null');
CREATE TABLE annotation_job (
    id CHAR(32) NOT NULL,
    task_group_id CHAR(32) NOT NULL,
    state VARCHAR NOT NULL,
    assignee VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('6b1792d1d6ea4ff3af3cb9cf3596562a','f6a4d05bb2f24d028c5abb9cf90697eb','completed',NULL);
CREATE TABLE annotation_job_asset (
    job_id CHAR(32) NOT NULL,
    asset_id CHAR(32) NOT NULL,
    progress VARCHAR NOT NULL,
    position INTEGER DEFAULT 0 NOT NULL,
    touched_at VARCHAR,
    began_labeled INTEGER,
    bulk_confirmed INTEGER, pre_labeled_revision VARCHAR,
    PRIMARY KEY (job_id, asset_id),
    FOREIGN KEY(job_id) REFERENCES annotation_job (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job_asset" VALUES('6b1792d1d6ea4ff3af3cb9cf3596562a','165d530a74474c92bb6f1a767fcf87d4','annotated',0,'2026-12-24T08:57:52.181058+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('6b1792d1d6ea4ff3af3cb9cf3596562a','52061dc3115c43e4b1de35cd07ca3cb9','annotated',1,'2026-12-24T08:57:52.181058+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('6b1792d1d6ea4ff3af3cb9cf3596562a','7d2a8ee8fabb4442801a0523b1513e69','skipped',2,'2026-12-24T08:57:52.187355+00:00',0,NULL,NULL);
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
);
INSERT INTO "annotation_schema" VALUES('5694399c34744796b029ca1630e9ef61','d8cbac53b69c4aed87f81aecdc687fdf',1,'[{"name": "sign", "geometries": ["bbox"], "color": "#ff0000", "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]',NULL,'2026-12-24T08:57:52.142757+00:00',NULL);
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
);
INSERT INTO "asset" VALUES('165d530a74474c92bb6f1a767fcf87d4','d8cbac53b69c4aed87f81aecdc687fdf','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/dev/shm/fixture/images/still-1.png',16,12,'png','587671ac71584cd4a8ea63ca525069be',NULL,NULL,NULL,'2026-12-24T08:57:52.157055+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('52061dc3115c43e4b1de35cd07ca3cb9','d8cbac53b69c4aed87f81aecdc687fdf','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/dev/shm/fixture/images/still-2.png',16,12,'png','587671ac71584cd4a8ea63ca525069be',NULL,NULL,NULL,'2026-12-24T08:57:52.157055+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('7d2a8ee8fabb4442801a0523b1513e69','d8cbac53b69c4aed87f81aecdc687fdf','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/dev/shm/fixture/images/still-3.png',16,12,'png','587671ac71584cd4a8ea63ca525069be',NULL,NULL,NULL,'2026-12-24T08:57:52.157055+00:00','null','null',NULL);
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
);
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
);
CREATE TABLE batch (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    state VARCHAR NOT NULL,
    schema_version INTEGER,
    parent_batch_id CHAR(32),
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "batch" VALUES('77ab177e07f641e6b70d966252e093be','d8cbac53b69c4aed87f81aecdc687fdf','images','completed',1,NULL);
CREATE TABLE batch_asset (
    batch_id CHAR(32) NOT NULL,
    asset_id CHAR(32) NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (batch_id, asset_id),
    FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('77ab177e07f641e6b70d966252e093be','165d530a74474c92bb6f1a767fcf87d4',0);
INSERT INTO "batch_asset" VALUES('77ab177e07f641e6b70d966252e093be','52061dc3115c43e4b1de35cd07ca3cb9',1);
INSERT INTO "batch_asset" VALUES('77ab177e07f641e6b70d966252e093be','7d2a8ee8fabb4442801a0523b1513e69',2);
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
);
CREATE TABLE curation_view (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    created_at VARCHAR NOT NULL,
    updated_at VARCHAR NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_curation_view_project_name UNIQUE (project_id, name),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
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
);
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
    created_at VARCHAR NOT NULL, coverage JSON,
    PRIMARY KEY (id),
    CONSTRAINT uq_curation_view_revision_number UNIQUE (view_id, number),
    FOREIGN KEY(view_id) REFERENCES curation_view (id) ON DELETE CASCADE
);
CREATE TABLE dataset (
    id CHAR(32) NOT NULL,
    project_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    description VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "dataset" VALUES('df09cbf0f834417cad4d5196f4038570','d8cbac53b69c4aed87f81aecdc687fdf','upgrade-matrix',NULL);
CREATE TABLE dataset_change (
    id CHAR(32) NOT NULL,
    dataset_id CHAR(32) NOT NULL,
    operation VARCHAR NOT NULL,
    subject_ids JSON NOT NULL,
    actor VARCHAR,
    occurred_at VARCHAR NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_change" VALUES('8b3497edf4cc4e21b7b20eefa1bb7df2','df09cbf0f834417cad4d5196f4038570','promote','["77ab177e-07f6-41e6-b70d-966252e093be", "165d530a-7447-4c92-bb6f-1a767fcf87d4", "52061dc3-115c-43e4-b1de-35cd07ca3cb9"]',NULL,'2026-12-24T08:57:52.194876+00:00');
CREATE TABLE dataset_member (
    id CHAR(32) NOT NULL,
    dataset_id CHAR(32) NOT NULL,
    asset_id CHAR(32) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id),
    FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('da20daea88b24b7b81da2464fa2ee17d','df09cbf0f834417cad4d5196f4038570','165d530a74474c92bb6f1a767fcf87d4');
INSERT INTO "dataset_member" VALUES('6e26d89bb3d54b26b3db46722e361787','df09cbf0f834417cad4d5196f4038570','52061dc3115c43e4b1de35cd07ca3cb9');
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
);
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
);
INSERT INTO "inference_connection" VALUES('c6fd176dbb9c4e55a3c2bad0bb1e92bd','fixture-endpoint','http','fixture-model','1',NULL,NULL,'http://models.example.invalid/predict','ready','2026-12-24T08:57:52.208445+00:00','2026-12-24T08:57:52.208446+00:00',NULL,NULL,NULL,'custom');
CREATE TABLE inference_provenance (
    id CHAR(32) NOT NULL,
    model_id VARCHAR NOT NULL,
    model_revision VARCHAR NOT NULL,
    task VARCHAR,
    prompt VARCHAR,
    runtime VARCHAR,
    components JSON, minimum_confidence FLOAT,
    PRIMARY KEY (id)
);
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
);
INSERT INTO "ingest_job" VALUES('bd53f828f6644c148e2d204cdd93572f','587671ac71584cd4a8ea63ca525069be','completed',NULL,'77ab177e07f641e6b70d966252e093be',NULL,3,3,'[]',NULL);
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
);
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
);
CREATE TABLE project (
    id CHAR(32) NOT NULL,
    workspace_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    description VARCHAR,
    created_at VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(workspace_id) REFERENCES workspace (id) ON DELETE CASCADE
);
INSERT INTO "project" VALUES('d8cbac53b69c4aed87f81aecdc687fdf','d6d6f68c45a34c15ba0dff093d81c555','upgrade-matrix',NULL,'2026-12-24T08:57:52.139780+00:00');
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
);
INSERT INTO "release" VALUES('f77e25b04e054f71a6b2fb8a710fd869','df09cbf0f834417cad4d5196f4038570','v1.0','88355c3bbd4b9e1aa6365d5ee0ec64c5df4ede0bec5aedbe592e795e2c290e1e',1,2,3,'null','2026-12-24T08:57:52.206498+00:00','0.3.0',0,0);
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
);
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
);
INSERT INTO "source" VALUES('587671ac71584cd4a8ea63ca525069be','d8cbac53b69c4aed87f81aecdc687fdf','image_directory','/dev/shm/fixture/images','2026-12-24T08:57:52.145231+00:00','{}','null',NULL,'null',NULL);
CREATE TABLE task_group (
    id CHAR(32) NOT NULL,
    batch_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('f6a4d05bb2f24d028c5abb9cf90697eb','77ab177e07f641e6b70d966252e093be','round 1');
CREATE TABLE token (
    id CHAR(32) NOT NULL,
    workspace_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    secret_hash VARCHAR NOT NULL,
    created_at VARCHAR NOT NULL,
    revoked_at VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(workspace_id) REFERENCES workspace (id) ON DELETE CASCADE
);
CREATE TABLE track (
    id CHAR(32) NOT NULL,
    source_id CHAR(32) NOT NULL,
    label_class VARCHAR NOT NULL,
    external_id VARCHAR,
    PRIMARY KEY (id),
    CONSTRAINT uq_track_source_external_id UNIQUE (source_id, external_id),
    FOREIGN KEY(source_id) REFERENCES source (id) ON DELETE CASCADE
);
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
);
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
);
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
);
CREATE TABLE workspace (
    id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    root_dir VARCHAR,
    PRIMARY KEY (id)
);
INSERT INTO "workspace" VALUES('d6d6f68c45a34c15ba0dff093d81c555','workspace','/dev/shm/fixture/workspace');
CREATE INDEX ix_job_state ON job (state);
CREATE INDEX ix_job_state_created_at ON job (state, created_at);
CREATE UNIQUE INDEX uq_job_live_pre_label ON job (type, json_extract(payload,
    '$.annotation_job_id')) WHERE type = 'annotation.pre_label' AND state IN ('queued',
    'running')
;
CREATE INDEX ix_job_type ON job (type);
CREATE UNIQUE INDEX uq_inference_connection_name ON inference_connection (name COLLATE
    "NOCASE")
;
CREATE INDEX ix_project_workspace_id ON project (workspace_id);
CREATE UNIQUE INDEX uq_project_workspace_name ON project (workspace_id, name COLLATE
    "NOCASE")
;
CREATE INDEX ix_token_workspace_id ON token (workspace_id);
CREATE UNIQUE INDEX uq_token_workspace_name ON token (workspace_id, name COLLATE "NOCASE")
;
CREATE INDEX ix_annotation_schema_project_id ON annotation_schema (project_id);
CREATE INDEX ix_schema_draft_project_id ON schema_draft (project_id);
CREATE UNIQUE INDEX uq_source_project_kind_path_fps_ranges_scale ON source (project_id,
    kind, path, coalesce(json_extract(video, '$.extraction_fps'), 0),
    coalesce(json_extract(video, '$.ranges'), ''), coalesce(json_extract(video,
    '$.scale_percent'), 0))
;
CREATE INDEX ix_source_project_id ON source (project_id);
CREATE UNIQUE INDEX uq_asset_project_content_hash ON asset (project_id, content_hash);
CREATE INDEX ix_asset_project_id ON asset (project_id);
CREATE INDEX ix_asset_content_hash ON asset (content_hash);
CREATE INDEX ix_batch_project_id ON batch (project_id);
CREATE INDEX ix_dataset_project_id ON dataset (project_id);
CREATE INDEX ix_preprocessing_recipes_project_id ON preprocessing_recipes (project_id);
CREATE INDEX ix_ingest_job_source_id ON ingest_job (source_id);
CREATE INDEX ix_asset_embedding_asset_id ON asset_embedding (asset_id);
CREATE INDEX ix_task_group_batch_id ON task_group (batch_id);
CREATE INDEX ix_annotation_asset_id ON annotation (asset_id);
CREATE INDEX ix_annotation_label_class ON annotation (label_class);
CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation (asset_id,
    label_class) WHERE json_extract(geometry, '$.type') = 'classification_tag'
;
CREATE INDEX ix_dataset_member_dataset_id ON dataset_member (dataset_id);
CREATE INDEX ix_dataset_change_dataset_id ON dataset_change (dataset_id);
CREATE INDEX ix_release_dataset_id ON release (dataset_id);
CREATE INDEX ix_video_import_source_id ON video_import (source_id);
CREATE INDEX ix_video_import_project_id ON video_import (project_id);
CREATE INDEX ix_frame_occurrence_asset_id ON frame_occurrence (asset_id);
CREATE INDEX ix_frame_occurrence_source_id ON frame_occurrence (source_id);
CREATE INDEX ix_track_source_id ON track (source_id);
CREATE INDEX ix_annotation_job_task_group_id ON annotation_job (task_group_id);
CREATE INDEX ix_video_import_frame_import_id ON video_import_frame (import_id);
CREATE INDEX ix_track_observation_occurrence_id ON track_observation (occurrence_id);
CREATE INDEX ix_track_observation_track_id ON track_observation (track_id);
CREATE INDEX ix_curation_view_project_id ON curation_view (project_id);
CREATE INDEX ix_curation_view_revision_view_id ON curation_view_revision (view_id);
COMMIT;
