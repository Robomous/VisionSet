BEGIN TRANSACTION;
CREATE TABLE _visionset_meta (
	id INTEGER NOT NULL, 
	format_version INTEGER NOT NULL, 
	PRIMARY KEY (id)
);
INSERT INTO "_visionset_meta" VALUES(1,31);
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
INSERT INTO "annotation" VALUES('8ae7930dc19649c6a879f26f69e24e7e','7fbba650b40d402f8275f652e54ea877','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('60cf202f60eb4038a1428b9e9da305e7','7fbba650b40d402f8275f652e54ea877','light',1,'{"type": "bbox", "x": 9.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('6fa943cb5ba545cf870ba20f915e770e','987fb733d0dd4d35a1b03f57f8bed50a','sign',1,'{"type": "bbox", "x": 1.0, "y": 3.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('f8e354c1ec6c4447997084a7e93fc4a1','52cd526f25cb4042b80c0b1766805867','sign',1,'{"type": "bbox", "x": 1.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('21619e39d14b467b9b07097514b3dac9','52cd526f25cb4042b80c0b1766805867','light',1,'{"type": "bbox", "x": 9.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('e12a8cf8b46c466a87d4eb9bda9727e5','1a873ffbd2d04145b6bbc9799560ad41','sign',1,'{"type": "bbox", "x": 1.0, "y": 1.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('b3f8985407d248da8a6daaf77cd32479','5844ec3f53274ee690471ae176f233b0','sign',1,'{"type": "bbox", "x": 1.0, "y": 3.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('9c722afdd8eb4747907b3b06a4306116','093b57e2c1a04580ba8c1ed5d2d949bb','sign',1,'{"type": "bbox", "x": 1.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('b9eff4ffd1c440a798645f8ff3176948','e4c1b809577c42f488960e16284c467c','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('8a183b382dde4fa8901aa9808d38b34b','e4c1b809577c42f488960e16284c467c','light',1,'{"type": "bbox", "x": 9.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('e24c56f2ec0c41b690b7733395acb4af','3423741a60624b2ab240b26c7222bf62','sign',1,'{"type": "bbox", "x": 1.0, "y": 3.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('9d6a05e162c2411fb2a1ff1aefb90920','6295e22b17f141bab1fa2e3e5bd0bff3','sign',1,'{"type": "bbox", "x": 1.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2da13a12426a40548f943ec5fcfdf029');
INSERT INTO "annotation" VALUES('8ce0546580014265bf24b64683413335','812ec3523b6749299a18d2dbb377d3a0','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','303712da5b8b4b8d9a16857ac560495b');
CREATE TABLE annotation_job (
	id CHAR(32) NOT NULL, 
	task_group_id CHAR(32) NOT NULL, 
	state VARCHAR NOT NULL, 
	assignee VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('2da13a12426a40548f943ec5fcfdf029','a693bcbefcb04874ab874411cbe6bc39','completed',NULL);
INSERT INTO "annotation_job" VALUES('303712da5b8b4b8d9a16857ac560495b','7bc08d69ed7d48edb3f692eb24df5f77','completed',NULL);
INSERT INTO "annotation_job" VALUES('a2c6035540b54167a6d905041aa9d909','df080a85546947428ef3c675091f0c8c','completed',NULL);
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
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','7fbba650b40d402f8275f652e54ea877','annotated',0,'2026-12-30T19:51:27.325243+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','987fb733d0dd4d35a1b03f57f8bed50a','annotated',1,'2026-12-30T19:51:27.329360+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','52cd526f25cb4042b80c0b1766805867','annotated',2,'2026-12-30T19:51:27.333052+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','1a873ffbd2d04145b6bbc9799560ad41','annotated',3,'2026-12-30T19:51:27.336890+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','c5dd7cbc8a644aa5942796067c2d8b55','annotated',4,'2026-12-30T19:51:27.340063+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','5844ec3f53274ee690471ae176f233b0','annotated',5,'2026-12-30T19:51:27.342933+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','093b57e2c1a04580ba8c1ed5d2d949bb','annotated',6,'2026-12-30T19:51:27.346518+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','02f3fdbbea2f4e269512f396ea04a59e','skipped',7,'2026-12-30T19:51:27.349677+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','e4c1b809577c42f488960e16284c467c','annotated',8,'2026-12-30T19:51:27.352704+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','3423741a60624b2ab240b26c7222bf62','annotated',9,'2026-12-30T19:51:27.356418+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','6295e22b17f141bab1fa2e3e5bd0bff3','annotated',10,'2026-12-30T19:51:27.360026+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('2da13a12426a40548f943ec5fcfdf029','69504d910b474c8fb6f4cc87850aa35d','annotated',11,'2026-12-30T19:51:27.363836+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('303712da5b8b4b8d9a16857ac560495b','812ec3523b6749299a18d2dbb377d3a0','annotated',0,'2026-12-30T19:51:27.398967+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('303712da5b8b4b8d9a16857ac560495b','47ad6dacd7b04dca9db4be0c68b7a665','annotated',1,'2026-12-30T19:51:27.402055+00:00',0,NULL);
INSERT INTO "annotation_job_asset" VALUES('a2c6035540b54167a6d905041aa9d909','69504d910b474c8fb6f4cc87850aa35d','skipped',0,'2026-12-30T19:51:27.447918+00:00',1,NULL);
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
INSERT INTO "annotation_schema" VALUES('5477711911f14158a8d6fae6fc49accf','6cb017fda826477786e301679cfa1c75',1,'[{"name": "sign", "geometries": ["bbox"], "color": null, "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}, {"name": "light", "geometries": ["bbox"], "color": null, "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]',NULL,'2026-12-30T19:51:27.226854+00:00',NULL);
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
INSERT INTO "asset" VALUES('7fbba650b40d402f8275f652e54ea877','6cb017fda826477786e301679cfa1c75','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/dev/shm/fixture/images/clip-1/still-01.png',16,12,'png','c194307f56494f65ad3042165d3dd786',NULL,NULL,NULL,'2026-12-30T19:51:27.258908+00:00','null','null','clip-1');
INSERT INTO "asset" VALUES('987fb733d0dd4d35a1b03f57f8bed50a','6cb017fda826477786e301679cfa1c75','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/dev/shm/fixture/images/clip-1/still-02.png',16,12,'png','c194307f56494f65ad3042165d3dd786',NULL,NULL,NULL,'2026-12-30T19:51:27.258908+00:00','null','null','clip-1');
INSERT INTO "asset" VALUES('52cd526f25cb4042b80c0b1766805867','6cb017fda826477786e301679cfa1c75','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/dev/shm/fixture/images/clip-1/still-03.png',16,12,'png','c194307f56494f65ad3042165d3dd786',NULL,NULL,NULL,'2026-12-30T19:51:27.258908+00:00','null','null','clip-1');
INSERT INTO "asset" VALUES('1a873ffbd2d04145b6bbc9799560ad41','6cb017fda826477786e301679cfa1c75','image','1184c0c9a2e9006db8252909d6ce18af20d81f02f0178df1cdcf39fa36012193','/dev/shm/fixture/images/clip-2/still-04.png',16,12,'png','5523d35bdc4c481e9d27847653b2cfbd',NULL,NULL,NULL,'2026-12-30T19:51:27.272581+00:00','null','null','clip-2');
INSERT INTO "asset" VALUES('c5dd7cbc8a644aa5942796067c2d8b55','6cb017fda826477786e301679cfa1c75','image','39e8c50e2cfaeb6c1347358429ea627f916d1e4a7cfca41aa6610a3598e19f27','/dev/shm/fixture/images/clip-2/still-05.png',16,12,'png','5523d35bdc4c481e9d27847653b2cfbd',NULL,NULL,NULL,'2026-12-30T19:51:27.272581+00:00','null','null','clip-2');
INSERT INTO "asset" VALUES('5844ec3f53274ee690471ae176f233b0','6cb017fda826477786e301679cfa1c75','image','763bb8d42ab36bac409d94b642b73be36bf874b81ac1d0fd6576790e5948ea0f','/dev/shm/fixture/images/clip-3/still-06.png',16,12,'png','74847b01395847b29d46aafbd8f7e6ca',NULL,NULL,NULL,'2026-12-30T19:51:27.283777+00:00','null','null','clip-3');
INSERT INTO "asset" VALUES('093b57e2c1a04580ba8c1ed5d2d949bb','6cb017fda826477786e301679cfa1c75','image','d194dcc2d5d50731d8179d6b0701f69b39afbf91cd8b2d71ca0e3619f74a5998','/dev/shm/fixture/images/clip-3/still-07.png',16,12,'png','74847b01395847b29d46aafbd8f7e6ca',NULL,NULL,NULL,'2026-12-30T19:51:27.283777+00:00','null','null','clip-3');
INSERT INTO "asset" VALUES('02f3fdbbea2f4e269512f396ea04a59e','6cb017fda826477786e301679cfa1c75','image','0ca1b052edb56f294fb5797b0db6699b0260f871de5a955b3d24cd70fb453424','/dev/shm/fixture/images/clip-3/still-08.png',16,12,'png','74847b01395847b29d46aafbd8f7e6ca',NULL,NULL,NULL,'2026-12-30T19:51:27.283777+00:00','null','null','clip-3');
INSERT INTO "asset" VALUES('e4c1b809577c42f488960e16284c467c','6cb017fda826477786e301679cfa1c75','image','9d59fe24faf5d19fe7ad5e174a578695a7c5de3431c95a9b7cae6bf813512701','/dev/shm/fixture/images/clip-4/still-09.png',16,12,'png','9d5e1b010ac34109a0ee4b0cc803e1d2',NULL,NULL,NULL,'2026-12-30T19:51:27.294384+00:00','null','null','clip-4');
INSERT INTO "asset" VALUES('3423741a60624b2ab240b26c7222bf62','6cb017fda826477786e301679cfa1c75','image','c43e3d8e2538eb203c3b8f833bec8bb39526011158686839e1446b3605bd5557','/dev/shm/fixture/images/clip-4/still-10.png',16,12,'png','9d5e1b010ac34109a0ee4b0cc803e1d2',NULL,NULL,NULL,'2026-12-30T19:51:27.294384+00:00','null','null','clip-4');
INSERT INTO "asset" VALUES('6295e22b17f141bab1fa2e3e5bd0bff3','6cb017fda826477786e301679cfa1c75','image','d487e25c747db76fdcdcd58b5420ae1db416f33f847c210497561185d42cbfc9','/dev/shm/fixture/images/loose/still-11.png',16,12,'png','3fa3d2305ac1422c8a09d6e276485117',NULL,NULL,NULL,'2026-12-30T19:51:27.304680+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('69504d910b474c8fb6f4cc87850aa35d','6cb017fda826477786e301679cfa1c75','image','9fb7912bf51982a980f03e5d2f2b8882f762508f265f053a39771dbafad0b6c1','/dev/shm/fixture/images/loose/still-12.png',16,12,'png','3fa3d2305ac1422c8a09d6e276485117',NULL,NULL,NULL,'2026-12-30T19:51:27.304680+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('812ec3523b6749299a18d2dbb377d3a0','6cb017fda826477786e301679cfa1c75','image','fc84aa5206bd42bf96b77ac453ce0e036a663d8dadfb12ddfb64049251a6f557','/dev/shm/fixture/images/later/still-13.png',16,12,'png','b822a48b6d6c4a2c90b04e563eb3db19',NULL,NULL,NULL,'2026-12-30T19:51:27.384702+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('47ad6dacd7b04dca9db4be0c68b7a665','6cb017fda826477786e301679cfa1c75','image','35381e70c68728e8c48faba7a119b3c73c1769c321e91d113aa5c71088faa9a1','/dev/shm/fixture/images/later/still-14.png',16,12,'png','b822a48b6d6c4a2c90b04e563eb3db19',NULL,NULL,NULL,'2026-12-30T19:51:27.384702+00:00','null','null',NULL);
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
INSERT INTO "batch" VALUES('1f3d49ad9aa24558908b0ca3243599a9','6cb017fda826477786e301679cfa1c75','work','completed',1,NULL);
INSERT INTO "batch" VALUES('ed08bbcb119649efa082514c6da0e768','6cb017fda826477786e301679cfa1c75','later','completed',1,NULL);
INSERT INTO "batch" VALUES('9df21a626f35459bb44265dde4296a62','6cb017fda826477786e301679cfa1c75','fix','completed',1,'1f3d49ad9aa24558908b0ca3243599a9');
CREATE TABLE batch_asset (
	batch_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (batch_id, asset_id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','7fbba650b40d402f8275f652e54ea877',0);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','987fb733d0dd4d35a1b03f57f8bed50a',1);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','52cd526f25cb4042b80c0b1766805867',2);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','1a873ffbd2d04145b6bbc9799560ad41',3);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','c5dd7cbc8a644aa5942796067c2d8b55',4);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','5844ec3f53274ee690471ae176f233b0',5);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','093b57e2c1a04580ba8c1ed5d2d949bb',6);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','02f3fdbbea2f4e269512f396ea04a59e',7);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','e4c1b809577c42f488960e16284c467c',8);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','3423741a60624b2ab240b26c7222bf62',9);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','6295e22b17f141bab1fa2e3e5bd0bff3',10);
INSERT INTO "batch_asset" VALUES('1f3d49ad9aa24558908b0ca3243599a9','69504d910b474c8fb6f4cc87850aa35d',11);
INSERT INTO "batch_asset" VALUES('ed08bbcb119649efa082514c6da0e768','812ec3523b6749299a18d2dbb377d3a0',0);
INSERT INTO "batch_asset" VALUES('ed08bbcb119649efa082514c6da0e768','47ad6dacd7b04dca9db4be0c68b7a665',1);
INSERT INTO "batch_asset" VALUES('9df21a626f35459bb44265dde4296a62','69504d910b474c8fb6f4cc87850aa35d',0);
CREATE TABLE dataset (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "dataset" VALUES('d198b280dc984924b0ebd9d34b03c817','6cb017fda826477786e301679cfa1c75','upgrade-splits',NULL);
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
INSERT INTO "dataset_change" VALUES('64bf2f87f7f44faaacf8564124c48892','d198b280dc984924b0ebd9d34b03c817','promote','["1f3d49ad-9aa2-4558-908b-0ca3243599a9", "7fbba650-b40d-402f-8275-f652e54ea877", "987fb733-d0dd-4d35-a1b0-3f57f8bed50a", "52cd526f-25cb-4042-b80c-0b1766805867", "1a873ffb-d2d0-4145-b6bb-c9799560ad41", "c5dd7cbc-8a64-4aa5-9427-96067c2d8b55", "5844ec3f-5327-4ee6-9047-1ae176f233b0", "093b57e2-c1a0-4580-ba8c-1ed5d2d949bb", "e4c1b809-577c-42f4-8896-0e16284c467c", "3423741a-6062-4b2a-b240-b26c7222bf62", "6295e22b-17f1-41ba-b1fa-2e3e5bd0bff3", "69504d91-0b47-4c8f-b6f4-cc87850aa35d"]',NULL,'2026-12-30T19:51:27.374372+00:00');
INSERT INTO "dataset_change" VALUES('2906c6ad2de840f89c037a48b17f5689','d198b280dc984924b0ebd9d34b03c817','promote','["ed08bbcb-1196-49ef-a082-514c6da0e768", "812ec352-3b67-4929-9a18-d2dbb377d3a0", "47ad6dac-d7b0-4dca-9db4-be0c68b7a665"]',NULL,'2026-12-30T19:51:27.408269+00:00');
CREATE TABLE dataset_member (
	id CHAR(32) NOT NULL, 
	dataset_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('75ebc0e5645d4f2a9b546033572ae84a','d198b280dc984924b0ebd9d34b03c817','7fbba650b40d402f8275f652e54ea877');
INSERT INTO "dataset_member" VALUES('cc3ac3b9742041c5894fed358476d0a7','d198b280dc984924b0ebd9d34b03c817','987fb733d0dd4d35a1b03f57f8bed50a');
INSERT INTO "dataset_member" VALUES('2bb2a0b1bf83415696687a95a298139a','d198b280dc984924b0ebd9d34b03c817','52cd526f25cb4042b80c0b1766805867');
INSERT INTO "dataset_member" VALUES('aa4e09311e0049bc97990b2984fcc6d5','d198b280dc984924b0ebd9d34b03c817','1a873ffbd2d04145b6bbc9799560ad41');
INSERT INTO "dataset_member" VALUES('d62080eb58f34677aa2c22ac3bcb0aec','d198b280dc984924b0ebd9d34b03c817','c5dd7cbc8a644aa5942796067c2d8b55');
INSERT INTO "dataset_member" VALUES('1aa7dd1d5b164fb399bc3886b65af679','d198b280dc984924b0ebd9d34b03c817','5844ec3f53274ee690471ae176f233b0');
INSERT INTO "dataset_member" VALUES('70b8f38857234e85b849c2544d65021e','d198b280dc984924b0ebd9d34b03c817','093b57e2c1a04580ba8c1ed5d2d949bb');
INSERT INTO "dataset_member" VALUES('7a75bccc07bd4233b48629d83b856834','d198b280dc984924b0ebd9d34b03c817','e4c1b809577c42f488960e16284c467c');
INSERT INTO "dataset_member" VALUES('996c11559e02410aaf70c978a89b2d76','d198b280dc984924b0ebd9d34b03c817','3423741a60624b2ab240b26c7222bf62');
INSERT INTO "dataset_member" VALUES('0b779defa7bd4e2e8bef9e7a05c0a254','d198b280dc984924b0ebd9d34b03c817','6295e22b17f141bab1fa2e3e5bd0bff3');
INSERT INTO "dataset_member" VALUES('f521a5ffeea947c69e3822e4302602e6','d198b280dc984924b0ebd9d34b03c817','69504d910b474c8fb6f4cc87850aa35d');
INSERT INTO "dataset_member" VALUES('5dab5890710a4fed959a01f22419f796','d198b280dc984924b0ebd9d34b03c817','812ec3523b6749299a18d2dbb377d3a0');
INSERT INTO "dataset_member" VALUES('46d9fb804a6844a1b47c56cc3f849131','d198b280dc984924b0ebd9d34b03c817','47ad6dacd7b04dca9db4be0c68b7a665');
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
	group_label VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(source_id) REFERENCES source (id) ON DELETE CASCADE, 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE SET NULL
);
INSERT INTO "ingest_job" VALUES('fcad91c85fa3404fb361566b98f23978','c194307f56494f65ad3042165d3dd786','completed',NULL,'1f3d49ad9aa24558908b0ca3243599a9','work',3,3,'[]','clip-1');
INSERT INTO "ingest_job" VALUES('84c2a7fe942f47db811aecdd6a5ebd68','5523d35bdc4c481e9d27847653b2cfbd','completed',NULL,'1f3d49ad9aa24558908b0ca3243599a9','work',2,2,'[]','clip-2');
INSERT INTO "ingest_job" VALUES('c7312b890ea84cc3b0c5e22ded702e46','74847b01395847b29d46aafbd8f7e6ca','completed',NULL,'1f3d49ad9aa24558908b0ca3243599a9','work',3,3,'[]','clip-3');
INSERT INTO "ingest_job" VALUES('bf411ddecbe64a8d9810be2ad71ba87f','9d5e1b010ac34109a0ee4b0cc803e1d2','completed',NULL,'1f3d49ad9aa24558908b0ca3243599a9','work',2,2,'[]','clip-4');
INSERT INTO "ingest_job" VALUES('3ce4b850feb148da82494d703a2e4982','3fa3d2305ac1422c8a09d6e276485117','completed',NULL,'1f3d49ad9aa24558908b0ca3243599a9','work',2,2,'[]',NULL);
INSERT INTO "ingest_job" VALUES('7033e0c5d8e84b308e0a86b35e8a5a8b','b822a48b6d6c4a2c90b04e563eb3db19','completed',NULL,'ed08bbcb119649efa082514c6da0e768','later',2,2,'[]',NULL);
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
INSERT INTO "project" VALUES('6cb017fda826477786e301679cfa1c75','4a907a7d4c0745e185d2d1ea2a7e6364','upgrade-splits',NULL,'2026-12-30T19:51:27.224155+00:00');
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
INSERT INTO "release" VALUES('bbc76e05c4ec4eaabb8f477fd9b30a11','d198b280dc984924b0ebd9d34b03c817','by-asset','94139c59097066598ca9b0322ca3ffde105da06c158f4cd3a1c9bb938a9859ba',1,13,14,'{"train": 0.5, "val": 0.25, "test": 0.25, "seed": 17}','2026-12-30T19:51:27.421355+00:00','0.3.1',0);
INSERT INTO "release" VALUES('be725a72e8bc467d9b03313fc71e980c','d198b280dc984924b0ebd9d34b03c817','by-group','2725c4a316d0708db5d677b5d5dd478ea039423f726a9b158f0f5f5d00b0aa9d',1,13,14,'{"train": 0.5, "val": 0.25, "test": 0.25, "seed": 5, "group_by": "group_label"}','2026-12-30T19:51:27.432462+00:00','0.3.1',0);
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
INSERT INTO "source" VALUES('c194307f56494f65ad3042165d3dd786','6cb017fda826477786e301679cfa1c75','image_directory','/dev/shm/fixture/images/clip-1','2026-12-30T19:51:27.231593+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('5523d35bdc4c481e9d27847653b2cfbd','6cb017fda826477786e301679cfa1c75','image_directory','/dev/shm/fixture/images/clip-2','2026-12-30T19:51:27.266271+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('74847b01395847b29d46aafbd8f7e6ca','6cb017fda826477786e301679cfa1c75','image_directory','/dev/shm/fixture/images/clip-3','2026-12-30T19:51:27.277013+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('9d5e1b010ac34109a0ee4b0cc803e1d2','6cb017fda826477786e301679cfa1c75','image_directory','/dev/shm/fixture/images/clip-4','2026-12-30T19:51:27.288582+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('3fa3d2305ac1422c8a09d6e276485117','6cb017fda826477786e301679cfa1c75','image_directory','/dev/shm/fixture/images/loose','2026-12-30T19:51:27.298677+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('b822a48b6d6c4a2c90b04e563eb3db19','6cb017fda826477786e301679cfa1c75','image_directory','/dev/shm/fixture/images/later','2026-12-30T19:51:27.378373+00:00','{}','null',NULL,'null',NULL);
CREATE TABLE task_group (
	id CHAR(32) NOT NULL, 
	batch_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('a693bcbefcb04874ab874411cbe6bc39','1f3d49ad9aa24558908b0ca3243599a9','round 1');
INSERT INTO "task_group" VALUES('7bc08d69ed7d48edb3f692eb24df5f77','ed08bbcb119649efa082514c6da0e768','round 1');
INSERT INTO "task_group" VALUES('df080a85546947428ef3c675091f0c8c','9df21a626f35459bb44265dde4296a62','round 1');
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
INSERT INTO "workspace" VALUES('4a907a7d4c0745e185d2d1ea2a7e6364','fixture','/dev/shm/fixture/workspace');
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
CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation (asset_id, label_class) WHERE json_extract(geometry, '$.type') = 'classification_tag';
CREATE INDEX ix_annotation_label_class ON annotation (label_class);
CREATE INDEX ix_annotation_asset_id ON annotation (asset_id);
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
