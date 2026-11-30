BEGIN TRANSACTION;
CREATE TABLE _visionset_meta (
	id INTEGER NOT NULL, 
	format_version INTEGER NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "_visionset_meta" VALUES(1,20);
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
INSERT INTO "annotation" VALUES('f122a95045044fb4b0e50975935e6d33','f9406f2e995c4c90b09a90929b04a2be','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 5.0, "height": 4.0}','human',NULL,NULL,'{"occluded": false}','ffd51b00cb5a40c99de7798112b2b926');
INSERT INTO "annotation" VALUES('f769496b15c14907959c9067626c2376','f9406f2e995c4c90b09a90929b04a2be','sign',1,'{"type": "bbox", "x": 6.5, "y": 1.25, "width": 3.0, "height": 7.75}','human',NULL,NULL,'{"occluded": true}','ffd51b00cb5a40c99de7798112b2b926');
INSERT INTO "annotation" VALUES('e3f0d52269614c1d8adea370f69f7c8e','0f3efd40a1c54cbebcc7921bfb276529','sign',1,'{"type": "bbox", "x": 0.0, "y": 0.0, "width": 16.0, "height": 12.0}','human',NULL,NULL,'{"occluded": false}','ffd51b00cb5a40c99de7798112b2b926');
CREATE TABLE annotation_job (
	id CHAR(32) NOT NULL, 
	task_group_id CHAR(32) NOT NULL, 
	state VARCHAR NOT NULL, 
	assignee VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('ffd51b00cb5a40c99de7798112b2b926','4419434534be4240b54ba063a3caffa7','completed',NULL);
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
INSERT INTO "annotation_job_asset" VALUES('ffd51b00cb5a40c99de7798112b2b926','f9406f2e995c4c90b09a90929b04a2be','annotated',0,'2026-11-30T07:49:39.406148+00:00');
INSERT INTO "annotation_job_asset" VALUES('ffd51b00cb5a40c99de7798112b2b926','0f3efd40a1c54cbebcc7921bfb276529','annotated',1,'2026-11-30T07:49:39.410226+00:00');
INSERT INTO "annotation_job_asset" VALUES('ffd51b00cb5a40c99de7798112b2b926','fa75974d2c9d499e8f2a7bd9fd87e5ce','skipped',2,'2026-11-30T07:49:39.412981+00:00');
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
INSERT INTO "annotation_schema" VALUES('31b60362bbe84ef29c9ba11676734624','40e459fa51cb4091906c3d6310b90785',1,'[{"name": "sign", "geometries": ["bbox"], "color": "#ff0000", "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]',NULL,'2026-11-30T07:49:39.372472+00:00',NULL);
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
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "asset" VALUES('f9406f2e995c4c90b09a90929b04a2be','40e459fa51cb4091906c3d6310b90785','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/mnt/fixture/images/still-1.png',16,12,'png','df2da95dc0ad4cdd83a3af3daa83cd83',NULL,NULL,NULL,'2026-11-30T07:49:39.386948+00:00');
INSERT INTO "asset" VALUES('0f3efd40a1c54cbebcc7921bfb276529','40e459fa51cb4091906c3d6310b90785','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/mnt/fixture/images/still-2.png',16,12,'png','df2da95dc0ad4cdd83a3af3daa83cd83',NULL,NULL,NULL,'2026-11-30T07:49:39.386948+00:00');
INSERT INTO "asset" VALUES('fa75974d2c9d499e8f2a7bd9fd87e5ce','40e459fa51cb4091906c3d6310b90785','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/mnt/fixture/images/still-3.png',16,12,'png','df2da95dc0ad4cdd83a3af3daa83cd83',NULL,NULL,NULL,'2026-11-30T07:49:39.386948+00:00');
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
INSERT INTO "batch" VALUES('994492f4843f47e39a16a96375b2bbe1','40e459fa51cb4091906c3d6310b90785','stills','completed',1,NULL);
CREATE TABLE batch_asset (
	batch_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (batch_id, asset_id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('994492f4843f47e39a16a96375b2bbe1','f9406f2e995c4c90b09a90929b04a2be',0);
INSERT INTO "batch_asset" VALUES('994492f4843f47e39a16a96375b2bbe1','0f3efd40a1c54cbebcc7921bfb276529',1);
INSERT INTO "batch_asset" VALUES('994492f4843f47e39a16a96375b2bbe1','fa75974d2c9d499e8f2a7bd9fd87e5ce',2);
CREATE TABLE dataset (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "dataset" VALUES('0f6c917d93994ed29386addf27e9a94c','40e459fa51cb4091906c3d6310b90785','upgrade-matrix',NULL);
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
INSERT INTO "dataset_change" VALUES('bc31e7cdb0584e8eb2ea94eb359ccf26','0f6c917d93994ed29386addf27e9a94c','promote','["994492f4-843f-47e3-9a16-a96375b2bbe1", "f9406f2e-995c-4c90-b09a-90929b04a2be", "0f3efd40-a1c5-4cbe-bcc7-921bfb276529"]',NULL,'2026-11-30T07:49:39.420065+00:00');
CREATE TABLE dataset_member (
	id CHAR(32) NOT NULL, 
	dataset_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('67f9fb5af6704825af1a5c88abfc3d27','0f6c917d93994ed29386addf27e9a94c','f9406f2e995c4c90b09a90929b04a2be');
INSERT INTO "dataset_member" VALUES('acc1d1390fd240cf82d4b815a9997da2','0f6c917d93994ed29386addf27e9a94c','0f3efd40a1c54cbebcc7921bfb276529');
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
INSERT INTO "ingest_job" VALUES('354a196cd3c146d79294b9cd2c99c4ad','df2da95dc0ad4cdd83a3af3daa83cd83','completed',NULL,'994492f4843f47e39a16a96375b2bbe1','stills',3,3,'[]');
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
INSERT INTO "project" VALUES('40e459fa51cb4091906c3d6310b90785','bb590f3294aa43f4af876d7a3681a9bc','upgrade-matrix','written by v0.0.1-beta.4','2026-11-30T07:49:39.369769+00:00');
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
INSERT INTO "release" VALUES('4f243fcaef6e42e09e65f9dd4e21247b','0f6c917d93994ed29386addf27e9a94c','v1.0','8b8b8192d576050bb1c566d2816286ddc49604433ce7f2cd3a94f73d6bfd1426',1,2,3,'null','2026-11-30T07:49:39.423618+00:00','0.0.1b5');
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
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "source" VALUES('df2da95dc0ad4cdd83a3af3daa83cd83','40e459fa51cb4091906c3d6310b90785','image_directory','/mnt/fixture/images','2026-11-30T07:49:39.374685+00:00','{}','null',NULL);
CREATE TABLE task_group (
	id CHAR(32) NOT NULL, 
	batch_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('4419434534be4240b54ba063a3caffa7','994492f4843f47e39a16a96375b2bbe1','round 1');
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
INSERT INTO "workspace" VALUES('bb590f3294aa43f4af876d7a3681a9bc','ws','/mnt/fixture/ws');
CREATE INDEX ix_job_state_created_at ON job (state, created_at);
CREATE INDEX ix_job_type ON job (type);
CREATE INDEX ix_job_state ON job (state);
CREATE UNIQUE INDEX uq_inference_connection_name ON inference_connection (name COLLATE "NOCASE");
CREATE INDEX ix_project_workspace_id ON project (workspace_id);
CREATE UNIQUE INDEX uq_project_workspace_name ON project (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_token_workspace_id ON token (workspace_id);
CREATE UNIQUE INDEX uq_token_workspace_name ON token (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_annotation_schema_project_id ON annotation_schema (project_id);
CREATE INDEX ix_schema_draft_project_id ON schema_draft (project_id);
CREATE UNIQUE INDEX uq_source_project_kind_path_fps_ranges_scale ON source (project_id, kind, path, coalesce(json_extract(video, '$.extraction_fps'), 0), coalesce(json_extract(video, '$.ranges'), ''), coalesce(json_extract(video, '$.scale_percent'), 0));
CREATE INDEX ix_source_project_id ON source (project_id);
CREATE INDEX ix_asset_project_id ON asset (project_id);
CREATE UNIQUE INDEX uq_asset_project_content_hash ON asset (project_id, content_hash);
CREATE INDEX ix_asset_content_hash ON asset (content_hash);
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
CREATE INDEX ix_video_import_project_id ON video_import (project_id);
CREATE INDEX ix_video_import_source_id ON video_import (source_id);
CREATE INDEX ix_annotation_job_task_group_id ON annotation_job (task_group_id);
CREATE INDEX ix_video_import_frame_import_id ON video_import_frame (import_id);
COMMIT;
