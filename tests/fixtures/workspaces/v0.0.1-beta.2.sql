BEGIN TRANSACTION;
CREATE TABLE _visionset_meta (
	id INTEGER NOT NULL, 
	format_version INTEGER NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "_visionset_meta" VALUES(1,12);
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
	PRIMARY KEY (id), 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "annotation" VALUES('7d7df41f45f745dcaa3bb758de9faedf','cb328baab09f4869aef90d0920e65609','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 5.0, "height": 4.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('ca4bd18c0e484e859a71e8470dba3ee4','cb328baab09f4869aef90d0920e65609','sign',1,'{"type": "bbox", "x": 6.5, "y": 1.25, "width": 3.0, "height": 7.75}','human',NULL,NULL,'{"occluded": true}');
INSERT INTO "annotation" VALUES('d8059ddd610e45d1bda4dbf9add6e63c','2c342b48a6784bc497beee7ffc957358','sign',1,'{"type": "bbox", "x": 0.0, "y": 0.0, "width": 16.0, "height": 12.0}','human',NULL,NULL,'{"occluded": false}');
CREATE TABLE annotation_job (
	id CHAR(32) NOT NULL, 
	task_group_id CHAR(32) NOT NULL, 
	state VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('ace4dab27b92495d80d5647784ab9518','a5b2c7e81f61470dbb2b2318d29781ab','completed');
CREATE TABLE annotation_job_asset (
	job_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	progress VARCHAR NOT NULL, 
	position INTEGER DEFAULT 0 NOT NULL, 
	PRIMARY KEY (job_id, asset_id), 
	FOREIGN KEY(job_id) REFERENCES annotation_job (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job_asset" VALUES('ace4dab27b92495d80d5647784ab9518','cb328baab09f4869aef90d0920e65609','annotated',0);
INSERT INTO "annotation_job_asset" VALUES('ace4dab27b92495d80d5647784ab9518','2c342b48a6784bc497beee7ffc957358','annotated',1);
INSERT INTO "annotation_job_asset" VALUES('ace4dab27b92495d80d5647784ab9518','ee1d6430454c4af1bf3a0f0fce48e8aa','skipped',2);
CREATE TABLE annotation_schema (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	version INTEGER NOT NULL, 
	classes JSON NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_schema_project_version UNIQUE (project_id, version), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "annotation_schema" VALUES('1f70077b05f64c54a58865a32c3cda47','01b0da432a11483d9f842f2ef0c06c72',1,'[{"name": "sign", "geometry": "bbox", "color": "#ff0000", "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]');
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
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "asset" VALUES('cb328baab09f4869aef90d0920e65609','01b0da432a11483d9f842f2ef0c06c72','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/mnt/fixture/images/still-1.png',16,12,'png','1b97e1c45d964503af140204a0b6a889',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('2c342b48a6784bc497beee7ffc957358','01b0da432a11483d9f842f2ef0c06c72','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/mnt/fixture/images/still-2.png',16,12,'png','1b97e1c45d964503af140204a0b6a889',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('ee1d6430454c4af1bf3a0f0fce48e8aa','01b0da432a11483d9f842f2ef0c06c72','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/mnt/fixture/images/still-3.png',16,12,'png','1b97e1c45d964503af140204a0b6a889',NULL,NULL,NULL);
CREATE TABLE batch (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	state VARCHAR NOT NULL, 
	schema_version INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "batch" VALUES('8c955fb3448a44fbb347bdbb40cfeb89','01b0da432a11483d9f842f2ef0c06c72','stills','completed',1);
CREATE TABLE batch_asset (
	batch_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (batch_id, asset_id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('8c955fb3448a44fbb347bdbb40cfeb89','cb328baab09f4869aef90d0920e65609',0);
INSERT INTO "batch_asset" VALUES('8c955fb3448a44fbb347bdbb40cfeb89','2c342b48a6784bc497beee7ffc957358',1);
INSERT INTO "batch_asset" VALUES('8c955fb3448a44fbb347bdbb40cfeb89','ee1d6430454c4af1bf3a0f0fce48e8aa',2);
CREATE TABLE dataset (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "dataset" VALUES('5e585b95009e44f2b7786a8894917952','01b0da432a11483d9f842f2ef0c06c72','upgrade-matrix',NULL);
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
INSERT INTO "dataset_change" VALUES('2164b8a5496b403fae354d0479a329f6','5e585b95009e44f2b7786a8894917952','promote','["8c955fb3-448a-44fb-b347-bdbb40cfeb89", "cb328baa-b09f-4869-aef9-0d0920e65609", "2c342b48-a678-4bc4-97be-ee7ffc957358"]',NULL,'2026-11-30T07:49:38.644282+00:00');
CREATE TABLE dataset_member (
	id CHAR(32) NOT NULL, 
	dataset_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('18730ad640484f11bef89926836e09e4','5e585b95009e44f2b7786a8894917952','cb328baab09f4869aef90d0920e65609');
INSERT INTO "dataset_member" VALUES('ed0ff47f0069437fa608ff05b51c3742','5e585b95009e44f2b7786a8894917952','2c342b48a6784bc497beee7ffc957358');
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
INSERT INTO "ingest_job" VALUES('be54f57e73844e058a4301287957ba8c','1b97e1c45d964503af140204a0b6a889','completed',NULL,'8c955fb3448a44fbb347bdbb40cfeb89','stills',3,3,'[]');
CREATE TABLE project (
	id CHAR(32) NOT NULL, 
	workspace_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspace (id) ON DELETE CASCADE
);
INSERT INTO "project" VALUES('01b0da432a11483d9f842f2ef0c06c72','4a24af5c6e0d481ab17694024f667fde','upgrade-matrix','written by v0.0.1-beta.2');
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
INSERT INTO "release" VALUES('597443482554460f963cf87cc6a7bfb0','5e585b95009e44f2b7786a8894917952','v1.0','269b4b4fe164154589121eb573eef509dcb7f7e890b4be9c472354a5a6b2701d',1,2,3,'null','2026-11-30T07:49:38.648205+00:00','0.0.1b5');
CREATE TABLE source (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	kind VARCHAR NOT NULL, 
	path VARCHAR NOT NULL, 
	registered_at VARCHAR NOT NULL, 
	capture_params JSON NOT NULL, 
	video JSON, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "source" VALUES('1b97e1c45d964503af140204a0b6a889','01b0da432a11483d9f842f2ef0c06c72','image_directory','/mnt/fixture/images','2026-11-30T07:49:38.600644+00:00','{}','null');
CREATE TABLE task_group (
	id CHAR(32) NOT NULL, 
	batch_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('a5b2c7e81f61470dbb2b2318d29781ab','8c955fb3448a44fbb347bdbb40cfeb89','round 1');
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
CREATE TABLE workspace (
	id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	root_dir VARCHAR, 
	PRIMARY KEY (id)
);
INSERT INTO "workspace" VALUES('4a24af5c6e0d481ab17694024f667fde','ws','/mnt/fixture/ws');
CREATE INDEX ix_project_workspace_id ON project (workspace_id);
CREATE UNIQUE INDEX uq_project_workspace_name ON project (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_token_workspace_id ON token (workspace_id);
CREATE UNIQUE INDEX uq_token_workspace_name ON token (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_annotation_schema_project_id ON annotation_schema (project_id);
CREATE INDEX ix_source_project_id ON source (project_id);
CREATE UNIQUE INDEX uq_source_project_kind_path_fps ON source (project_id, kind, path, coalesce(json_extract(video, '$.extraction_fps'), 0));
CREATE UNIQUE INDEX uq_asset_project_content_hash ON asset (project_id, content_hash);
CREATE INDEX ix_asset_project_id ON asset (project_id);
CREATE INDEX ix_asset_content_hash ON asset (content_hash);
CREATE INDEX ix_batch_project_id ON batch (project_id);
CREATE INDEX ix_dataset_project_id ON dataset (project_id);
CREATE INDEX ix_ingest_job_source_id ON ingest_job (source_id);
CREATE INDEX ix_task_group_batch_id ON task_group (batch_id);
CREATE INDEX ix_annotation_label_class ON annotation (label_class);
CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation (asset_id, label_class) WHERE json_extract(geometry, '$.type') = 'classification_tag';
CREATE INDEX ix_annotation_asset_id ON annotation (asset_id);
CREATE INDEX ix_dataset_member_dataset_id ON dataset_member (dataset_id);
CREATE INDEX ix_dataset_change_dataset_id ON dataset_change (dataset_id);
CREATE INDEX ix_release_dataset_id ON release (dataset_id);
CREATE INDEX ix_annotation_job_task_group_id ON annotation_job (task_group_id);
COMMIT;
