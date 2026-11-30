BEGIN TRANSACTION;
CREATE TABLE _visionset_meta (
	id INTEGER NOT NULL, 
	format_version INTEGER NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "_visionset_meta" VALUES(1,26);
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
	PRIMARY KEY (id), 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "annotation" VALUES('c38c207ece7b4fae80cd91b4b502de9c','e22ded833a9f4af6addcfb14b64bca2e','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 5.0, "height": 4.0}','human',NULL,NULL,'{"occluded": false}','7bf2809d25954b52a3fbb65ceb1f3ee9');
INSERT INTO "annotation" VALUES('fc55af6e7f694e3ca25a367a2a50d5e1','e22ded833a9f4af6addcfb14b64bca2e','sign',1,'{"type": "bbox", "x": 6.5, "y": 1.25, "width": 3.0, "height": 7.75}','human',NULL,NULL,'{"occluded": true}','7bf2809d25954b52a3fbb65ceb1f3ee9');
INSERT INTO "annotation" VALUES('9a802aa847bb4496aeca1e859d2b9ffc','5abb30cd402642758727d418dd85e5bd','sign',1,'{"type": "bbox", "x": 0.0, "y": 0.0, "width": 16.0, "height": 12.0}','human',NULL,NULL,'{"occluded": false}','7bf2809d25954b52a3fbb65ceb1f3ee9');
CREATE TABLE annotation_job (
	id CHAR(32) NOT NULL, 
	task_group_id CHAR(32) NOT NULL, 
	state VARCHAR NOT NULL, 
	assignee VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('7bf2809d25954b52a3fbb65ceb1f3ee9','8616ae466ccb44668247b890c67f0d4e','completed',NULL);
CREATE TABLE annotation_job_asset (
	job_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	progress VARCHAR NOT NULL, 
	position INTEGER DEFAULT 0 NOT NULL, 
	touched_at VARCHAR, 
	PRIMARY KEY (job_id, asset_id), 
	FOREIGN KEY(job_id) REFERENCES annotation_job (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job_asset" VALUES('7bf2809d25954b52a3fbb65ceb1f3ee9','e22ded833a9f4af6addcfb14b64bca2e','annotated',0,'2026-11-30T07:49:39.847532+00:00');
INSERT INTO "annotation_job_asset" VALUES('7bf2809d25954b52a3fbb65ceb1f3ee9','5abb30cd402642758727d418dd85e5bd','annotated',1,'2026-11-30T07:49:39.852568+00:00');
INSERT INTO "annotation_job_asset" VALUES('7bf2809d25954b52a3fbb65ceb1f3ee9','e020c64ec5da48b2a67dabeb87ff2896','skipped',2,'2026-11-30T07:49:39.855774+00:00');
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
INSERT INTO "annotation_schema" VALUES('0937a15a76434bfb95f7cfe34ae9c5cb','9e15d203173d4945bfd9af34297e6852',1,'[{"name": "sign", "geometries": ["bbox"], "color": "#ff0000", "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]',NULL,'2026-11-30T07:49:39.812560+00:00',NULL);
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
INSERT INTO "asset" VALUES('e22ded833a9f4af6addcfb14b64bca2e','9e15d203173d4945bfd9af34297e6852','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/mnt/fixture/images/still-1.png',16,12,'png','e7681872a47c4ba8bee5d2a6d6f0b5aa',NULL,NULL,NULL,'2026-11-30T07:49:39.826027+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('5abb30cd402642758727d418dd85e5bd','9e15d203173d4945bfd9af34297e6852','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/mnt/fixture/images/still-2.png',16,12,'png','e7681872a47c4ba8bee5d2a6d6f0b5aa',NULL,NULL,NULL,'2026-11-30T07:49:39.826027+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('e020c64ec5da48b2a67dabeb87ff2896','9e15d203173d4945bfd9af34297e6852','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/mnt/fixture/images/still-3.png',16,12,'png','e7681872a47c4ba8bee5d2a6d6f0b5aa',NULL,NULL,NULL,'2026-11-30T07:49:39.826027+00:00','null','null',NULL);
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
INSERT INTO "batch" VALUES('3750f6dbd2174e6994d9bb1daa8304d5','9e15d203173d4945bfd9af34297e6852','stills','completed',1,NULL);
CREATE TABLE batch_asset (
	batch_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (batch_id, asset_id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('3750f6dbd2174e6994d9bb1daa8304d5','e22ded833a9f4af6addcfb14b64bca2e',0);
INSERT INTO "batch_asset" VALUES('3750f6dbd2174e6994d9bb1daa8304d5','5abb30cd402642758727d418dd85e5bd',1);
INSERT INTO "batch_asset" VALUES('3750f6dbd2174e6994d9bb1daa8304d5','e020c64ec5da48b2a67dabeb87ff2896',2);
CREATE TABLE dataset (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "dataset" VALUES('310374bb33e64b778d0e05296198c3f2','9e15d203173d4945bfd9af34297e6852','upgrade-matrix',NULL);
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
INSERT INTO "dataset_change" VALUES('1858e506f0c14fb998ad92a554c59d43','310374bb33e64b778d0e05296198c3f2','promote','["3750f6db-d217-4e69-94d9-bb1daa8304d5", "e22ded83-3a9f-4af6-addc-fb14b64bca2e", "5abb30cd-4026-4275-8727-d418dd85e5bd"]',NULL,'2026-11-30T07:49:39.862854+00:00');
CREATE TABLE dataset_member (
	id CHAR(32) NOT NULL, 
	dataset_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('8abd74f7d8e34f20bd33acd83e7dc83c','310374bb33e64b778d0e05296198c3f2','e22ded833a9f4af6addcfb14b64bca2e');
INSERT INTO "dataset_member" VALUES('c1850b4a759047889d4ce0bb73541af2','310374bb33e64b778d0e05296198c3f2','5abb30cd402642758727d418dd85e5bd');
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
	PRIMARY KEY (id), 
	FOREIGN KEY(source_id) REFERENCES source (id) ON DELETE CASCADE, 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE SET NULL
);
INSERT INTO "ingest_job" VALUES('15b3a1fa693c4c9f882b44142fa6a59f','e7681872a47c4ba8bee5d2a6d6f0b5aa','completed',NULL,'3750f6dbd2174e6994d9bb1daa8304d5','stills',3,3,'[]');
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
INSERT INTO "project" VALUES('9e15d203173d4945bfd9af34297e6852','92eb846b524f42a29223944ce687df1f','upgrade-matrix','written by v0.0.1-beta.5','2026-11-30T07:49:39.809634+00:00');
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
	PRIMARY KEY (id), 
	CONSTRAINT uq_release_dataset_tag UNIQUE (dataset_id, tag), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE
);
INSERT INTO "release" VALUES('1139c04aa6264b38af544d83182f2008','310374bb33e64b778d0e05296198c3f2','v1.0','889158ac752a640352fe7d2e1ad4ae813c7f8695e98efb3980df3e7264f8b010',1,2,3,'null','2026-11-30T07:49:39.870151+00:00','0.0.1b5');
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
INSERT INTO "source" VALUES('e7681872a47c4ba8bee5d2a6d6f0b5aa','9e15d203173d4945bfd9af34297e6852','image_directory','/mnt/fixture/images','2026-11-30T07:49:39.815043+00:00','{}','null',NULL,'null',NULL);
CREATE TABLE task_group (
	id CHAR(32) NOT NULL, 
	batch_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('8616ae466ccb44668247b890c67f0d4e','3750f6dbd2174e6994d9bb1daa8304d5','round 1');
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
INSERT INTO "workspace" VALUES('92eb846b524f42a29223944ce687df1f','ws','/mnt/fixture/ws');
CREATE INDEX ix_job_state ON job (state);
CREATE INDEX ix_job_state_created_at ON job (state, created_at);
CREATE INDEX ix_job_type ON job (type);
CREATE UNIQUE INDEX uq_inference_connection_name ON inference_connection (name COLLATE "NOCASE");
CREATE INDEX ix_project_workspace_id ON project (workspace_id);
CREATE UNIQUE INDEX uq_project_workspace_name ON project (workspace_id, name COLLATE "NOCASE");
CREATE UNIQUE INDEX uq_token_workspace_name ON token (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_token_workspace_id ON token (workspace_id);
CREATE INDEX ix_annotation_schema_project_id ON annotation_schema (project_id);
CREATE INDEX ix_schema_draft_project_id ON schema_draft (project_id);
CREATE UNIQUE INDEX uq_source_project_kind_path_fps_ranges_scale ON source (project_id, kind, path, coalesce(json_extract(video, '$.extraction_fps'), 0), coalesce(json_extract(video, '$.ranges'), ''), coalesce(json_extract(video, '$.scale_percent'), 0));
CREATE INDEX ix_source_project_id ON source (project_id);
CREATE UNIQUE INDEX uq_asset_project_content_hash ON asset (project_id, content_hash);
CREATE INDEX ix_asset_content_hash ON asset (content_hash);
CREATE INDEX ix_asset_project_id ON asset (project_id);
CREATE INDEX ix_batch_project_id ON batch (project_id);
CREATE INDEX ix_dataset_project_id ON dataset (project_id);
CREATE INDEX ix_preprocessing_recipes_project_id ON preprocessing_recipes (project_id);
CREATE INDEX ix_ingest_job_source_id ON ingest_job (source_id);
CREATE INDEX ix_task_group_batch_id ON task_group (batch_id);
CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation (asset_id, label_class) WHERE json_extract(geometry, '$.type') = 'classification_tag';
CREATE INDEX ix_annotation_asset_id ON annotation (asset_id);
CREATE INDEX ix_annotation_label_class ON annotation (label_class);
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
CREATE INDEX ix_track_observation_track_id ON track_observation (track_id);
CREATE INDEX ix_track_observation_occurrence_id ON track_observation (occurrence_id);
COMMIT;
