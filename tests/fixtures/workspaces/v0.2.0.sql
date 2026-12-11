BEGIN TRANSACTION;
CREATE TABLE _visionset_meta (
	id INTEGER NOT NULL, 
	format_version INTEGER NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "_visionset_meta" VALUES(1,37);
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
	PRIMARY KEY (id), 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "annotation" VALUES('79a4a16a39774a99be8e8bccc00c7d02','f5084872b5ab43e99b6a535ffb7e9ce1','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 5.0, "height": 4.0}','human',NULL,NULL,'{"occluded": false}','ea570c185a93424e90f46a191c3ace33',NULL);
INSERT INTO "annotation" VALUES('240efc2a01de4b6ca16d1a34258ce8c2','f5084872b5ab43e99b6a535ffb7e9ce1','sign',1,'{"type": "bbox", "x": 6.5, "y": 1.25, "width": 3.0, "height": 7.75}','human',NULL,NULL,'{"occluded": true}','ea570c185a93424e90f46a191c3ace33',NULL);
INSERT INTO "annotation" VALUES('5f34c3ef304b4aa286a8dd2f3d74e34d','13cb2cb8a8224dfebf6c946236161d1e','sign',1,'{"type": "bbox", "x": 0.0, "y": 0.0, "width": 16.0, "height": 12.0}','human',NULL,NULL,'{"occluded": false}','ea570c185a93424e90f46a191c3ace33',NULL);
CREATE TABLE annotation_job (
	id CHAR(32) NOT NULL, 
	task_group_id CHAR(32) NOT NULL, 
	state VARCHAR NOT NULL, 
	assignee VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('ea570c185a93424e90f46a191c3ace33','3c5ed6e22a6e4ee3a1a29b156ea11ff9','completed',NULL);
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
);
INSERT INTO "annotation_job_asset" VALUES('ea570c185a93424e90f46a191c3ace33','f5084872b5ab43e99b6a535ffb7e9ce1','annotated',0,'2026-12-11T05:23:30.145659+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('ea570c185a93424e90f46a191c3ace33','13cb2cb8a8224dfebf6c946236161d1e','annotated',1,'2026-12-11T05:23:30.145659+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('ea570c185a93424e90f46a191c3ace33','bde692a247c14163899327c638c03e5b','skipped',2,'2026-12-11T05:23:30.150504+00:00',0,NULL);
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
INSERT INTO "annotation_schema" VALUES('781f9b46b56d4d80badb198405cb5772','da53dd97639e4e7fab692da3aa14ccf4',1,'[{"name": "sign", "geometries": ["bbox"], "color": "#ff0000", "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]',NULL,'2026-12-11T05:23:30.112922+00:00',NULL);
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
INSERT INTO "asset" VALUES('f5084872b5ab43e99b6a535ffb7e9ce1','da53dd97639e4e7fab692da3aa14ccf4','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/dev/shm/fixture/images/still-1.png',16,12,'png','8f6dae966b734518b61888accc4bf6d5',NULL,NULL,NULL,'2026-12-11T05:23:30.125342+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('13cb2cb8a8224dfebf6c946236161d1e','da53dd97639e4e7fab692da3aa14ccf4','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/dev/shm/fixture/images/still-2.png',16,12,'png','8f6dae966b734518b61888accc4bf6d5',NULL,NULL,NULL,'2026-12-11T05:23:30.125342+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('bde692a247c14163899327c638c03e5b','da53dd97639e4e7fab692da3aa14ccf4','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/dev/shm/fixture/images/still-3.png',16,12,'png','8f6dae966b734518b61888accc4bf6d5',NULL,NULL,NULL,'2026-12-11T05:23:30.125342+00:00','null','null',NULL);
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
INSERT INTO "batch" VALUES('b3cfb7bfc2da457484c9c0bbcf054f5c','da53dd97639e4e7fab692da3aa14ccf4','images','completed',1,NULL);
CREATE TABLE batch_asset (
	batch_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (batch_id, asset_id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('b3cfb7bfc2da457484c9c0bbcf054f5c','f5084872b5ab43e99b6a535ffb7e9ce1',0);
INSERT INTO "batch_asset" VALUES('b3cfb7bfc2da457484c9c0bbcf054f5c','13cb2cb8a8224dfebf6c946236161d1e',1);
INSERT INTO "batch_asset" VALUES('b3cfb7bfc2da457484c9c0bbcf054f5c','bde692a247c14163899327c638c03e5b',2);
CREATE TABLE dataset (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "dataset" VALUES('e63b23e15d014b4d82cc44deb9928e49','da53dd97639e4e7fab692da3aa14ccf4','upgrade-matrix',NULL);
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
INSERT INTO "dataset_change" VALUES('695e76648ebe47b8b59b09e357805d0b','e63b23e15d014b4d82cc44deb9928e49','promote','["b3cfb7bf-c2da-4574-84c9-c0bbcf054f5c", "f5084872-b5ab-43e9-9b6a-535ffb7e9ce1", "13cb2cb8-a822-4dfe-bf6c-946236161d1e"]',NULL,'2026-12-11T05:23:30.157570+00:00');
CREATE TABLE dataset_member (
	id CHAR(32) NOT NULL, 
	dataset_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('0e5274ce291c41dd9220a00e5f9f8965','e63b23e15d014b4d82cc44deb9928e49','f5084872b5ab43e99b6a535ffb7e9ce1');
INSERT INTO "dataset_member" VALUES('01e6ee81fd4f4f02ab22c0a919e57bbc','e63b23e15d014b4d82cc44deb9928e49','13cb2cb8a8224dfebf6c946236161d1e');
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
INSERT INTO "inference_connection" VALUES('8802bca53a1143e78fc3fca6e94275f8','fixture-endpoint','http','fixture-model','1',NULL,NULL,'http://models.example.invalid/predict','ready','2026-12-11T05:23:30.167638+00:00','2026-12-11T05:23:30.167639+00:00',NULL,NULL,NULL,'custom');
CREATE TABLE inference_provenance (
	id CHAR(32) NOT NULL, 
	model_id VARCHAR NOT NULL, 
	model_revision VARCHAR NOT NULL, 
	task VARCHAR, 
	prompt VARCHAR, 
	runtime VARCHAR, 
	components JSON, 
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
INSERT INTO "ingest_job" VALUES('0ec8948d4ebd4bc2a2e984e5f572280c','8f6dae966b734518b61888accc4bf6d5','completed',NULL,'b3cfb7bfc2da457484c9c0bbcf054f5c',NULL,3,3,'[]',NULL);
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
INSERT INTO "project" VALUES('da53dd97639e4e7fab692da3aa14ccf4','03b193fc4a2545a8874bd22aeef0aebf','upgrade-matrix',NULL,'2026-12-11T05:23:30.110413+00:00');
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
INSERT INTO "release" VALUES('f78559bc8ee342b696796621c605ea02','e63b23e15d014b4d82cc44deb9928e49','v1.0','328a5476b3bebb0cb62a7271707ac8f7c86a5dfcf4fc5d3a6d1427fc0f2e7434',1,2,3,'null','2026-12-11T05:23:30.165985+00:00','0.2.0',0,0);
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
INSERT INTO "source" VALUES('8f6dae966b734518b61888accc4bf6d5','da53dd97639e4e7fab692da3aa14ccf4','image_directory','/dev/shm/fixture/images','2026-12-11T05:23:30.115309+00:00','{}','null',NULL,'null',NULL);
CREATE TABLE task_group (
	id CHAR(32) NOT NULL, 
	batch_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('3c5ed6e22a6e4ee3a1a29b156ea11ff9','b3cfb7bfc2da457484c9c0bbcf054f5c','round 1');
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
INSERT INTO "workspace" VALUES('03b193fc4a2545a8874bd22aeef0aebf','workspace','/dev/shm/fixture/workspace');
CREATE INDEX ix_job_type ON job (type);
CREATE INDEX ix_job_state ON job (state);
CREATE UNIQUE INDEX uq_job_live_pre_label ON job (type, json_extract(payload, '$.annotation_job_id')) WHERE type = 'annotation.pre_label' AND state IN ('queued', 'running');
CREATE INDEX ix_job_state_created_at ON job (state, created_at);
CREATE UNIQUE INDEX uq_inference_connection_name ON inference_connection (name COLLATE "NOCASE");
CREATE UNIQUE INDEX uq_project_workspace_name ON project (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_project_workspace_id ON project (workspace_id);
CREATE INDEX ix_token_workspace_id ON token (workspace_id);
CREATE UNIQUE INDEX uq_token_workspace_name ON token (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_annotation_schema_project_id ON annotation_schema (project_id);
CREATE INDEX ix_schema_draft_project_id ON schema_draft (project_id);
CREATE INDEX ix_source_project_id ON source (project_id);
CREATE UNIQUE INDEX uq_source_project_kind_path_fps_ranges_scale ON source (project_id, kind, path, coalesce(json_extract(video, '$.extraction_fps'), 0), coalesce(json_extract(video, '$.ranges'), ''), coalesce(json_extract(video, '$.scale_percent'), 0));
CREATE UNIQUE INDEX uq_asset_project_content_hash ON asset (project_id, content_hash);
CREATE INDEX ix_asset_content_hash ON asset (content_hash);
CREATE INDEX ix_asset_project_id ON asset (project_id);
CREATE INDEX ix_batch_project_id ON batch (project_id);
CREATE INDEX ix_dataset_project_id ON dataset (project_id);
CREATE INDEX ix_preprocessing_recipes_project_id ON preprocessing_recipes (project_id);
CREATE INDEX ix_ingest_job_source_id ON ingest_job (source_id);
CREATE INDEX ix_task_group_batch_id ON task_group (batch_id);
CREATE INDEX ix_annotation_label_class ON annotation (label_class);
CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation (asset_id, label_class) WHERE json_extract(geometry, '$.type') = 'classification_tag';
CREATE INDEX ix_annotation_asset_id ON annotation (asset_id);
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
