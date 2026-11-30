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
INSERT INTO "annotation" VALUES('ec26a93237c34382bfc37704c8f46a08','502da508673642cbb8634a81ea8434ae','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 5.0, "height": 4.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('442b8fa6a7bc475b9d1712b5fa7610bb','502da508673642cbb8634a81ea8434ae','sign',1,'{"type": "bbox", "x": 6.5, "y": 1.25, "width": 3.0, "height": 7.75}','human',NULL,NULL,'{"occluded": true}');
INSERT INTO "annotation" VALUES('c8fb0d38e8f24471a2ab9370c99de2cb','521c2fc8d44c4dc6aa4a2cfea5ab5f8f','sign',1,'{"type": "bbox", "x": 0.0, "y": 0.0, "width": 16.0, "height": 12.0}','human',NULL,NULL,'{"occluded": false}');
CREATE TABLE annotation_job (
	id CHAR(32) NOT NULL, 
	task_group_id CHAR(32) NOT NULL, 
	state VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('2194441a36224c1bb455c53136f8785d','b00ec8ce7d7b4e7c94ae96079ab9a78c','completed');
CREATE TABLE annotation_job_asset (
	job_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	progress VARCHAR NOT NULL, 
	position INTEGER DEFAULT 0 NOT NULL, 
	PRIMARY KEY (job_id, asset_id), 
	FOREIGN KEY(job_id) REFERENCES annotation_job (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job_asset" VALUES('2194441a36224c1bb455c53136f8785d','502da508673642cbb8634a81ea8434ae','annotated',0);
INSERT INTO "annotation_job_asset" VALUES('2194441a36224c1bb455c53136f8785d','521c2fc8d44c4dc6aa4a2cfea5ab5f8f','annotated',1);
INSERT INTO "annotation_job_asset" VALUES('2194441a36224c1bb455c53136f8785d','fbaa951832d847159995a6f339198610','skipped',2);
CREATE TABLE annotation_schema (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	version INTEGER NOT NULL, 
	classes JSON NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_schema_project_version UNIQUE (project_id, version), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "annotation_schema" VALUES('e1b4b4b92cdc45f6ad29bee40c4b90fb','59dfe19d908e4575ac605ba5c21b81fc',1,'[{"name": "sign", "geometry": "bbox", "color": "#ff0000", "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]');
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
INSERT INTO "asset" VALUES('502da508673642cbb8634a81ea8434ae','59dfe19d908e4575ac605ba5c21b81fc','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/mnt/fixture/images/still-1.png',16,12,'png','fc4db3c938694b409816891e60e49803',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('521c2fc8d44c4dc6aa4a2cfea5ab5f8f','59dfe19d908e4575ac605ba5c21b81fc','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/mnt/fixture/images/still-2.png',16,12,'png','fc4db3c938694b409816891e60e49803',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('fbaa951832d847159995a6f339198610','59dfe19d908e4575ac605ba5c21b81fc','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/mnt/fixture/images/still-3.png',16,12,'png','fc4db3c938694b409816891e60e49803',NULL,NULL,NULL);
CREATE TABLE batch (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	state VARCHAR NOT NULL, 
	schema_version INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "batch" VALUES('a9803bfc0344421d82512cc2476b04cd','59dfe19d908e4575ac605ba5c21b81fc','stills','completed',1);
CREATE TABLE batch_asset (
	batch_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (batch_id, asset_id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('a9803bfc0344421d82512cc2476b04cd','502da508673642cbb8634a81ea8434ae',0);
INSERT INTO "batch_asset" VALUES('a9803bfc0344421d82512cc2476b04cd','521c2fc8d44c4dc6aa4a2cfea5ab5f8f',1);
INSERT INTO "batch_asset" VALUES('a9803bfc0344421d82512cc2476b04cd','fbaa951832d847159995a6f339198610',2);
CREATE TABLE dataset (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "dataset" VALUES('fe5a88611b5c49a4876060830f9a5f17','59dfe19d908e4575ac605ba5c21b81fc','upgrade-matrix',NULL);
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
INSERT INTO "dataset_change" VALUES('62f319b768a5423593e0af78944f4c8c','fe5a88611b5c49a4876060830f9a5f17','promote','["a9803bfc-0344-421d-8251-2cc2476b04cd", "502da508-6736-42cb-b863-4a81ea8434ae", "521c2fc8-d44c-4dc6-aa4a-2cfea5ab5f8f"]',NULL,'2026-11-30T07:49:38.307946+00:00');
CREATE TABLE dataset_member (
	id CHAR(32) NOT NULL, 
	dataset_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('1478df5669ae4273870e61c71a3f33c9','fe5a88611b5c49a4876060830f9a5f17','502da508673642cbb8634a81ea8434ae');
INSERT INTO "dataset_member" VALUES('441cc3a41aaf40aca474a1a71b0563fc','fe5a88611b5c49a4876060830f9a5f17','521c2fc8d44c4dc6aa4a2cfea5ab5f8f');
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
INSERT INTO "ingest_job" VALUES('38921e3843104b25918a1dba9d8bb725','fc4db3c938694b409816891e60e49803','completed',NULL,'a9803bfc0344421d82512cc2476b04cd','stills',3,3,'[]');
CREATE TABLE project (
	id CHAR(32) NOT NULL, 
	workspace_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspace (id) ON DELETE CASCADE
);
INSERT INTO "project" VALUES('59dfe19d908e4575ac605ba5c21b81fc','27f0f73967eb44269c17da50829e8aea','upgrade-matrix','written by v0.0.1-beta.1');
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
INSERT INTO "release" VALUES('abc4fea3882945d3809dfa5e07e5f0d9','fe5a88611b5c49a4876060830f9a5f17','v1.0','79bd9a5f69e07ebfa7420dc44ec8176fd07ab98554b879ade6a607d80d5d42fb',1,2,3,'null','2026-11-30T07:49:38.311674+00:00','0.0.1b5');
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
INSERT INTO "source" VALUES('fc4db3c938694b409816891e60e49803','59dfe19d908e4575ac605ba5c21b81fc','image_directory','/mnt/fixture/images','2026-11-30T07:49:38.264019+00:00','{}','null');
CREATE TABLE task_group (
	id CHAR(32) NOT NULL, 
	batch_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('b00ec8ce7d7b4e7c94ae96079ab9a78c','a9803bfc0344421d82512cc2476b04cd','round 1');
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
INSERT INTO "workspace" VALUES('27f0f73967eb44269c17da50829e8aea','ws','/mnt/fixture/ws');
CREATE UNIQUE INDEX uq_project_workspace_name ON project (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_project_workspace_id ON project (workspace_id);
CREATE INDEX ix_token_workspace_id ON token (workspace_id);
CREATE UNIQUE INDEX uq_token_workspace_name ON token (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_annotation_schema_project_id ON annotation_schema (project_id);
CREATE UNIQUE INDEX uq_source_project_kind_path_fps ON source (project_id, kind, path, coalesce(json_extract(video, '$.extraction_fps'), 0));
CREATE INDEX ix_source_project_id ON source (project_id);
CREATE UNIQUE INDEX uq_asset_project_content_hash ON asset (project_id, content_hash);
CREATE INDEX ix_asset_project_id ON asset (project_id);
CREATE INDEX ix_asset_content_hash ON asset (content_hash);
CREATE INDEX ix_batch_project_id ON batch (project_id);
CREATE INDEX ix_dataset_project_id ON dataset (project_id);
CREATE INDEX ix_ingest_job_source_id ON ingest_job (source_id);
CREATE INDEX ix_task_group_batch_id ON task_group (batch_id);
CREATE INDEX ix_annotation_asset_id ON annotation (asset_id);
CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation (asset_id, label_class) WHERE json_extract(geometry, '$.type') = 'classification_tag';
CREATE INDEX ix_annotation_label_class ON annotation (label_class);
CREATE INDEX ix_dataset_member_dataset_id ON dataset_member (dataset_id);
CREATE INDEX ix_dataset_change_dataset_id ON dataset_change (dataset_id);
CREATE INDEX ix_release_dataset_id ON release (dataset_id);
CREATE INDEX ix_annotation_job_task_group_id ON annotation_job (task_group_id);
COMMIT;
