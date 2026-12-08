BEGIN TRANSACTION;
CREATE TABLE _visionset_meta (
	id INTEGER NOT NULL, 
	format_version INTEGER NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "_visionset_meta" VALUES(1,30);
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
INSERT INTO "annotation" VALUES('f1d02522119847e18335dd553e2aaad7','c707f7511bd34223a3c5dc3ea587b4fc','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 5.0, "height": 4.0}','human',NULL,NULL,'{"occluded": false}','4de6a2ec724e40dcbe0f7fe856d7c004');
INSERT INTO "annotation" VALUES('7c9dea24240b406da2fa6aee2e19ff55','c707f7511bd34223a3c5dc3ea587b4fc','sign',1,'{"type": "bbox", "x": 6.5, "y": 1.25, "width": 3.0, "height": 7.75}','human',NULL,NULL,'{"occluded": true}','4de6a2ec724e40dcbe0f7fe856d7c004');
INSERT INTO "annotation" VALUES('5ec9149e59664d10a4d2923698e6be9f','ad045b4680c44b1b82bec3193663abc3','sign',1,'{"type": "bbox", "x": 0.0, "y": 0.0, "width": 16.0, "height": 12.0}','human',NULL,NULL,'{"occluded": false}','4de6a2ec724e40dcbe0f7fe856d7c004');
CREATE TABLE annotation_job (
	id CHAR(32) NOT NULL, 
	task_group_id CHAR(32) NOT NULL, 
	state VARCHAR NOT NULL, 
	assignee VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('4de6a2ec724e40dcbe0f7fe856d7c004','1dbb641a17254e129a9e98f6cf390112','completed',NULL);
CREATE TABLE annotation_job_asset (
	job_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	progress VARCHAR NOT NULL, 
	position INTEGER DEFAULT 0 NOT NULL, 
	touched_at VARCHAR, 
	began_labeled INTEGER, 
	PRIMARY KEY (job_id, asset_id), 
	FOREIGN KEY(job_id) REFERENCES annotation_job (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job_asset" VALUES('4de6a2ec724e40dcbe0f7fe856d7c004','c707f7511bd34223a3c5dc3ea587b4fc','annotated',0,'2026-12-08T08:37:08.345001+00:00',0);
INSERT INTO "annotation_job_asset" VALUES('4de6a2ec724e40dcbe0f7fe856d7c004','ad045b4680c44b1b82bec3193663abc3','annotated',1,'2026-12-08T08:37:08.345001+00:00',0);
INSERT INTO "annotation_job_asset" VALUES('4de6a2ec724e40dcbe0f7fe856d7c004','da4151d58fa84d7db7b8fdb3751fbb34','skipped',2,'2026-12-08T08:37:08.350382+00:00',0);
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
INSERT INTO "annotation_schema" VALUES('2b8dd055719840258814a60eb58b0f89','f88c6c393a9d4268a64535d07833f042',1,'[{"name": "sign", "geometries": ["bbox"], "color": "#ff0000", "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]',NULL,'2026-12-08T08:37:08.307806+00:00',NULL);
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
INSERT INTO "asset" VALUES('c707f7511bd34223a3c5dc3ea587b4fc','f88c6c393a9d4268a64535d07833f042','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/dev/shm/fixture/images/still-1.png',16,12,'png','a79db28ae30343028c4351c298d1c4f9',NULL,NULL,NULL,'2026-12-08T08:37:08.323946+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('ad045b4680c44b1b82bec3193663abc3','f88c6c393a9d4268a64535d07833f042','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/dev/shm/fixture/images/still-2.png',16,12,'png','a79db28ae30343028c4351c298d1c4f9',NULL,NULL,NULL,'2026-12-08T08:37:08.323946+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('da4151d58fa84d7db7b8fdb3751fbb34','f88c6c393a9d4268a64535d07833f042','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/dev/shm/fixture/images/still-3.png',16,12,'png','a79db28ae30343028c4351c298d1c4f9',NULL,NULL,NULL,'2026-12-08T08:37:08.323946+00:00','null','null',NULL);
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
INSERT INTO "batch" VALUES('a46cd34189534046a60b2bfb5bf0d865','f88c6c393a9d4268a64535d07833f042','b1','completed',1,NULL);
CREATE TABLE batch_asset (
	batch_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (batch_id, asset_id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('a46cd34189534046a60b2bfb5bf0d865','c707f7511bd34223a3c5dc3ea587b4fc',0);
INSERT INTO "batch_asset" VALUES('a46cd34189534046a60b2bfb5bf0d865','ad045b4680c44b1b82bec3193663abc3',1);
INSERT INTO "batch_asset" VALUES('a46cd34189534046a60b2bfb5bf0d865','da4151d58fa84d7db7b8fdb3751fbb34',2);
CREATE TABLE dataset (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "dataset" VALUES('947dd1f36f794551b3fe819fa0ca9f90','f88c6c393a9d4268a64535d07833f042','upgrade-matrix',NULL);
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
INSERT INTO "dataset_change" VALUES('71d30342263c451cbcf7ef9d33c75549','947dd1f36f794551b3fe819fa0ca9f90','promote','["a46cd341-8953-4046-a60b-2bfb5bf0d865", "c707f751-1bd3-4223-a3c5-dc3ea587b4fc", "ad045b46-80c4-4b1b-82be-c3193663abc3"]',NULL,'2026-12-08T08:37:08.359407+00:00');
CREATE TABLE dataset_member (
	id CHAR(32) NOT NULL, 
	dataset_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('7dd616533871477d8ef7dfc2349e217d','947dd1f36f794551b3fe819fa0ca9f90','c707f7511bd34223a3c5dc3ea587b4fc');
INSERT INTO "dataset_member" VALUES('3cc7b046ac6442a084cd74257388f6e5','947dd1f36f794551b3fe819fa0ca9f90','ad045b4680c44b1b82bec3193663abc3');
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
INSERT INTO "inference_connection" VALUES('d7610e58afd344d4a341a74024e86cca','fixture-endpoint','http','fixture-model','1',NULL,NULL,'http://models.example.invalid/predict','ready','2026-12-08T08:37:08.369537+00:00','2026-12-08T08:37:08.369538+00:00',NULL,NULL,NULL,'custom');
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
INSERT INTO "ingest_job" VALUES('73ca741aee574fd7a65a603dd0a60f8e','a79db28ae30343028c4351c298d1c4f9','completed',NULL,'a46cd34189534046a60b2bfb5bf0d865','b1',3,3,'[]',NULL);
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
INSERT INTO "project" VALUES('f88c6c393a9d4268a64535d07833f042','84f24e58fb3646eaa82ea90fc85097ce','upgrade-matrix',NULL,'2026-12-08T08:37:08.304678+00:00');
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
	PRIMARY KEY (id), 
	CONSTRAINT uq_release_dataset_tag UNIQUE (dataset_id, tag), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE
);
INSERT INTO "release" VALUES('cc9de1623e3c4ab88fa02286c9f0756a','947dd1f36f794551b3fe819fa0ca9f90','v1.0','1e38418eec82a4495de8ad65183f31737af0686a6b60fa92fa3589d8fe093139',1,2,3,'null','2026-12-08T08:37:08.367634+00:00','0.1.0',0);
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
INSERT INTO "source" VALUES('a79db28ae30343028c4351c298d1c4f9','f88c6c393a9d4268a64535d07833f042','image_directory','/dev/shm/fixture/images','2026-12-08T08:37:08.310449+00:00','{}','null',NULL,'null',NULL);
CREATE TABLE task_group (
	id CHAR(32) NOT NULL, 
	batch_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('1dbb641a17254e129a9e98f6cf390112','a46cd34189534046a60b2bfb5bf0d865','round 1');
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
INSERT INTO "workspace" VALUES('84f24e58fb3646eaa82ea90fc85097ce','ws','/dev/shm/fixture/ws');
CREATE INDEX ix_job_state_created_at ON job (state, created_at);
CREATE INDEX ix_job_type ON job (type);
CREATE INDEX ix_job_state ON job (state);
CREATE UNIQUE INDEX uq_inference_connection_name ON inference_connection (name COLLATE "NOCASE");
CREATE UNIQUE INDEX uq_project_workspace_name ON project (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_project_workspace_id ON project (workspace_id);
CREATE INDEX ix_token_workspace_id ON token (workspace_id);
CREATE UNIQUE INDEX uq_token_workspace_name ON token (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_annotation_schema_project_id ON annotation_schema (project_id);
CREATE INDEX ix_schema_draft_project_id ON schema_draft (project_id);
CREATE INDEX ix_source_project_id ON source (project_id);
CREATE UNIQUE INDEX uq_source_project_kind_path_fps_ranges_scale ON source (project_id, kind, path, coalesce(json_extract(video, '$.extraction_fps'), 0), coalesce(json_extract(video, '$.ranges'), ''), coalesce(json_extract(video, '$.scale_percent'), 0));
CREATE INDEX ix_asset_project_id ON asset (project_id);
CREATE UNIQUE INDEX uq_asset_project_content_hash ON asset (project_id, content_hash);
CREATE INDEX ix_asset_content_hash ON asset (content_hash);
CREATE INDEX ix_batch_project_id ON batch (project_id);
CREATE INDEX ix_dataset_project_id ON dataset (project_id);
CREATE INDEX ix_preprocessing_recipes_project_id ON preprocessing_recipes (project_id);
CREATE INDEX ix_ingest_job_source_id ON ingest_job (source_id);
CREATE INDEX ix_task_group_batch_id ON task_group (batch_id);
CREATE INDEX ix_annotation_asset_id ON annotation (asset_id);
CREATE INDEX ix_annotation_label_class ON annotation (label_class);
CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation (asset_id, label_class) WHERE json_extract(geometry, '$.type') = 'classification_tag';
CREATE INDEX ix_dataset_member_dataset_id ON dataset_member (dataset_id);
CREATE INDEX ix_dataset_change_dataset_id ON dataset_change (dataset_id);
CREATE INDEX ix_release_dataset_id ON release (dataset_id);
CREATE INDEX ix_video_import_project_id ON video_import (project_id);
CREATE INDEX ix_video_import_source_id ON video_import (source_id);
CREATE INDEX ix_frame_occurrence_source_id ON frame_occurrence (source_id);
CREATE INDEX ix_frame_occurrence_asset_id ON frame_occurrence (asset_id);
CREATE INDEX ix_track_source_id ON track (source_id);
CREATE INDEX ix_annotation_job_task_group_id ON annotation_job (task_group_id);
CREATE INDEX ix_video_import_frame_import_id ON video_import_frame (import_id);
CREATE INDEX ix_track_observation_track_id ON track_observation (track_id);
CREATE INDEX ix_track_observation_occurrence_id ON track_observation (occurrence_id);
COMMIT;
