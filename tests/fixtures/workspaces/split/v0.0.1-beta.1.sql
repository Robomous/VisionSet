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
INSERT INTO "annotation" VALUES('7d4baa3bb63548f191675b80dbde15e8','3603295d20ac427eaa3592089a7ab22d','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('7aae3d1674594fb4a131b161c367312e','3603295d20ac427eaa3592089a7ab22d','light',1,'{"type": "bbox", "x": 9.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('53a186dff70841a2ac10d30625ecb3c0','573ed041d4c3439a9f24bb4f8db1d891','sign',1,'{"type": "bbox", "x": 1.0, "y": 3.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}');
INSERT INTO "annotation" VALUES('3cbe0838d6bf4ad9a5e28c727694e7d9','344692bf8d544a1c8a05d1edc2073cb2','sign',1,'{"type": "bbox", "x": 1.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('6937d9c0ea9a4092a2d2742abcf66887','344692bf8d544a1c8a05d1edc2073cb2','light',1,'{"type": "bbox", "x": 9.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('a63b50110e2f4fda908c5ad60018166c','b3d96b5a77644274b2b2a86b3d3c01f0','sign',1,'{"type": "bbox", "x": 1.0, "y": 1.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}');
INSERT INTO "annotation" VALUES('9fe6b785f0a44674ad60155dcb94e1ef','c820778d712746229a8489fc86909692','sign',1,'{"type": "bbox", "x": 1.0, "y": 3.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}');
INSERT INTO "annotation" VALUES('90499b88d02b4b59ad508b5112efbddc','e406563cee1b4888b2916e4e62c5c267','sign',1,'{"type": "bbox", "x": 1.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('4f0373cacda2419f8dea14747826f2da','61530519dfb0422e975abd7415840334','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('731f194d524548cd923569830d8ed763','61530519dfb0422e975abd7415840334','light',1,'{"type": "bbox", "x": 9.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('99702b60cc064c94a329bf4e9cd299f7','0abcd318f65640b5b2e5ad8717bb5cff','sign',1,'{"type": "bbox", "x": 1.0, "y": 3.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}');
INSERT INTO "annotation" VALUES('15753ce3c6794df3843672fb41216077','57b59cfcae874adcb2c5df6a291f8387','sign',1,'{"type": "bbox", "x": 1.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}');
INSERT INTO "annotation" VALUES('e92bc888e49245a397b5a3db341bca2b','07c3a5a2eec74eb7ab7f402d362b658e','sign',1,'{"type": "bbox", "x": 1.0, "y": 1.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}');
INSERT INTO "annotation" VALUES('3c4df429f84b42fe9e808b4b0cd8908a','23c1bc1cfc0844d4839051b1a7e7176c','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}');
CREATE TABLE annotation_job (
	id CHAR(32) NOT NULL, 
	task_group_id CHAR(32) NOT NULL, 
	state VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('65f14bf19eb2479dae16a994e04418f2','6eab252cbfb4415c8ee0dbf3e6fb8b0c','completed');
CREATE TABLE annotation_job_asset (
	job_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	progress VARCHAR NOT NULL, 
	position INTEGER DEFAULT 0 NOT NULL, 
	PRIMARY KEY (job_id, asset_id), 
	FOREIGN KEY(job_id) REFERENCES annotation_job (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','3603295d20ac427eaa3592089a7ab22d','annotated',0);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','573ed041d4c3439a9f24bb4f8db1d891','annotated',1);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','344692bf8d544a1c8a05d1edc2073cb2','annotated',2);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','b3d96b5a77644274b2b2a86b3d3c01f0','annotated',3);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','d9752bcd3b9b4db4887618a5b16b795e','annotated',4);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','c820778d712746229a8489fc86909692','annotated',5);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','e406563cee1b4888b2916e4e62c5c267','annotated',6);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','1a4308a8f6f8451491dac8554a9651a0','skipped',7);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','61530519dfb0422e975abd7415840334','annotated',8);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','0abcd318f65640b5b2e5ad8717bb5cff','annotated',9);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','57b59cfcae874adcb2c5df6a291f8387','annotated',10);
INSERT INTO "annotation_job_asset" VALUES('65f14bf19eb2479dae16a994e04418f2','07c3a5a2eec74eb7ab7f402d362b658e','annotated',11);
CREATE TABLE annotation_schema (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	version INTEGER NOT NULL, 
	classes JSON NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_schema_project_version UNIQUE (project_id, version), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "annotation_schema" VALUES('9bcd72c130a64cfaabfc6bc76980c9b2','a9561879e1624b559908fc8c4061d2a6',1,'[{"name": "sign", "geometry": "bbox", "color": null, "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}, {"name": "light", "geometry": "bbox", "color": null, "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]');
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
INSERT INTO "asset" VALUES('3603295d20ac427eaa3592089a7ab22d','a9561879e1624b559908fc8c4061d2a6','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/dev/shm/fixture/images/clip-1/still-01.png',16,12,'png','3a8165f77da24ebaa4ca800fe6adeab1',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('573ed041d4c3439a9f24bb4f8db1d891','a9561879e1624b559908fc8c4061d2a6','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/dev/shm/fixture/images/clip-1/still-02.png',16,12,'png','3a8165f77da24ebaa4ca800fe6adeab1',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('344692bf8d544a1c8a05d1edc2073cb2','a9561879e1624b559908fc8c4061d2a6','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/dev/shm/fixture/images/clip-1/still-03.png',16,12,'png','3a8165f77da24ebaa4ca800fe6adeab1',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('b3d96b5a77644274b2b2a86b3d3c01f0','a9561879e1624b559908fc8c4061d2a6','image','1184c0c9a2e9006db8252909d6ce18af20d81f02f0178df1cdcf39fa36012193','/dev/shm/fixture/images/clip-2/still-04.png',16,12,'png','ddfc313f610a4c91860e2bf6b8a15392',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('d9752bcd3b9b4db4887618a5b16b795e','a9561879e1624b559908fc8c4061d2a6','image','39e8c50e2cfaeb6c1347358429ea627f916d1e4a7cfca41aa6610a3598e19f27','/dev/shm/fixture/images/clip-2/still-05.png',16,12,'png','ddfc313f610a4c91860e2bf6b8a15392',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('c820778d712746229a8489fc86909692','a9561879e1624b559908fc8c4061d2a6','image','763bb8d42ab36bac409d94b642b73be36bf874b81ac1d0fd6576790e5948ea0f','/dev/shm/fixture/images/clip-3/still-06.png',16,12,'png','fa2e6c8d617944a1984463f3c14eb5b2',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('e406563cee1b4888b2916e4e62c5c267','a9561879e1624b559908fc8c4061d2a6','image','d194dcc2d5d50731d8179d6b0701f69b39afbf91cd8b2d71ca0e3619f74a5998','/dev/shm/fixture/images/clip-3/still-07.png',16,12,'png','fa2e6c8d617944a1984463f3c14eb5b2',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('1a4308a8f6f8451491dac8554a9651a0','a9561879e1624b559908fc8c4061d2a6','image','0ca1b052edb56f294fb5797b0db6699b0260f871de5a955b3d24cd70fb453424','/dev/shm/fixture/images/clip-3/still-08.png',16,12,'png','fa2e6c8d617944a1984463f3c14eb5b2',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('61530519dfb0422e975abd7415840334','a9561879e1624b559908fc8c4061d2a6','image','9d59fe24faf5d19fe7ad5e174a578695a7c5de3431c95a9b7cae6bf813512701','/dev/shm/fixture/images/clip-4/still-09.png',16,12,'png','2a458bf041b3471d9d2e5e92199ea320',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('0abcd318f65640b5b2e5ad8717bb5cff','a9561879e1624b559908fc8c4061d2a6','image','c43e3d8e2538eb203c3b8f833bec8bb39526011158686839e1446b3605bd5557','/dev/shm/fixture/images/clip-4/still-10.png',16,12,'png','2a458bf041b3471d9d2e5e92199ea320',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('57b59cfcae874adcb2c5df6a291f8387','a9561879e1624b559908fc8c4061d2a6','image','d487e25c747db76fdcdcd58b5420ae1db416f33f847c210497561185d42cbfc9','/dev/shm/fixture/images/loose/still-11.png',16,12,'png','b585fa0bb8c44a34aa4a95194abca38f',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('07c3a5a2eec74eb7ab7f402d362b658e','a9561879e1624b559908fc8c4061d2a6','image','9fb7912bf51982a980f03e5d2f2b8882f762508f265f053a39771dbafad0b6c1','/dev/shm/fixture/images/loose/still-12.png',16,12,'png','b585fa0bb8c44a34aa4a95194abca38f',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('23c1bc1cfc0844d4839051b1a7e7176c','a9561879e1624b559908fc8c4061d2a6','image','fc84aa5206bd42bf96b77ac453ce0e036a663d8dadfb12ddfb64049251a6f557','/dev/shm/fixture/images/later/still-13.png',16,12,'png','d8820796015a4d8db21fdd0ab47da278',NULL,NULL,NULL);
INSERT INTO "asset" VALUES('b669eb0146b9433396cd1d121008223a','a9561879e1624b559908fc8c4061d2a6','image','35381e70c68728e8c48faba7a119b3c73c1769c321e91d113aa5c71088faa9a1','/dev/shm/fixture/images/later/still-14.png',16,12,'png','d8820796015a4d8db21fdd0ab47da278',NULL,NULL,NULL);
CREATE TABLE batch (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	state VARCHAR NOT NULL, 
	schema_version INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "batch" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','a9561879e1624b559908fc8c4061d2a6','work','completed',1);
CREATE TABLE batch_asset (
	batch_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	position INTEGER NOT NULL, 
	PRIMARY KEY (batch_id, asset_id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','3603295d20ac427eaa3592089a7ab22d',0);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','573ed041d4c3439a9f24bb4f8db1d891',1);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','344692bf8d544a1c8a05d1edc2073cb2',2);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','b3d96b5a77644274b2b2a86b3d3c01f0',3);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','d9752bcd3b9b4db4887618a5b16b795e',4);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','c820778d712746229a8489fc86909692',5);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','e406563cee1b4888b2916e4e62c5c267',6);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','1a4308a8f6f8451491dac8554a9651a0',7);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','61530519dfb0422e975abd7415840334',8);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','0abcd318f65640b5b2e5ad8717bb5cff',9);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','57b59cfcae874adcb2c5df6a291f8387',10);
INSERT INTO "batch_asset" VALUES('35b3f85d652843b7bfd24d1b4e7ed112','07c3a5a2eec74eb7ab7f402d362b658e',11);
CREATE TABLE dataset (
	id CHAR(32) NOT NULL, 
	project_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE
);
INSERT INTO "dataset" VALUES('3214d051f64549bc8200b44c65db73e4','a9561879e1624b559908fc8c4061d2a6','upgrade-splits',NULL);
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
INSERT INTO "dataset_change" VALUES('b5b004fcdbc9472fa5cc7383a5406ef0','3214d051f64549bc8200b44c65db73e4','promote','["35b3f85d-6528-43b7-bfd2-4d1b4e7ed112", "3603295d-20ac-427e-aa35-92089a7ab22d", "573ed041-d4c3-439a-9f24-bb4f8db1d891", "344692bf-8d54-4a1c-8a05-d1edc2073cb2", "b3d96b5a-7764-4274-b2b2-a86b3d3c01f0", "d9752bcd-3b9b-4db4-8876-18a5b16b795e", "c820778d-7127-4622-9a84-89fc86909692", "e406563c-ee1b-4888-b291-6e4e62c5c267", "61530519-dfb0-422e-975a-bd7415840334", "0abcd318-f656-40b5-b2e5-ad8717bb5cff", "57b59cfc-ae87-4adc-b2c5-df6a291f8387", "07c3a5a2-eec7-4eb7-ab7f-402d362b658e"]',NULL,'2026-12-30T19:51:26.656384+00:00');
INSERT INTO "dataset_change" VALUES('a5c763712b054600a2b67b8d570aa743','3214d051f64549bc8200b44c65db73e4','promote','["cebfe870-cc1d-4e58-bbfa-9f97ff02f89a", "23c1bc1c-fc08-44d4-8390-51b1a7e7176c", "b669eb01-46b9-4333-96cd-1d121008223a"]',NULL,'2026-12-30T19:51:26.696710+00:00');
CREATE TABLE dataset_member (
	id CHAR(32) NOT NULL, 
	dataset_id CHAR(32) NOT NULL, 
	asset_id CHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id), 
	FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE, 
	FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('24594aa13bba49bd8fdab9da244e5055','3214d051f64549bc8200b44c65db73e4','3603295d20ac427eaa3592089a7ab22d');
INSERT INTO "dataset_member" VALUES('e5977a7b69c647cfa423a32992f93ae5','3214d051f64549bc8200b44c65db73e4','573ed041d4c3439a9f24bb4f8db1d891');
INSERT INTO "dataset_member" VALUES('f7e36ab1bdbf4345ae50eef60b624745','3214d051f64549bc8200b44c65db73e4','344692bf8d544a1c8a05d1edc2073cb2');
INSERT INTO "dataset_member" VALUES('beae0ad7452241259425d44d0c00f42f','3214d051f64549bc8200b44c65db73e4','b3d96b5a77644274b2b2a86b3d3c01f0');
INSERT INTO "dataset_member" VALUES('1cb62cb0d10e429990f081108ac2e443','3214d051f64549bc8200b44c65db73e4','d9752bcd3b9b4db4887618a5b16b795e');
INSERT INTO "dataset_member" VALUES('84009968c7484b3797a504c85def211a','3214d051f64549bc8200b44c65db73e4','c820778d712746229a8489fc86909692');
INSERT INTO "dataset_member" VALUES('c9f143345b244ccca8866b9a376ff2c5','3214d051f64549bc8200b44c65db73e4','e406563cee1b4888b2916e4e62c5c267');
INSERT INTO "dataset_member" VALUES('8fbd906972524599bfb14b254c0886c4','3214d051f64549bc8200b44c65db73e4','61530519dfb0422e975abd7415840334');
INSERT INTO "dataset_member" VALUES('1422f9d5c95a46f6aee9e7f7eab6840f','3214d051f64549bc8200b44c65db73e4','0abcd318f65640b5b2e5ad8717bb5cff');
INSERT INTO "dataset_member" VALUES('3ebf2d6ec8854b27b5dcc35d990c8718','3214d051f64549bc8200b44c65db73e4','57b59cfcae874adcb2c5df6a291f8387');
INSERT INTO "dataset_member" VALUES('17b6d3313aa44283ba35bb834f9b333a','3214d051f64549bc8200b44c65db73e4','07c3a5a2eec74eb7ab7f402d362b658e');
INSERT INTO "dataset_member" VALUES('3ea1c94bf49f49d28798cb9a132d5c61','3214d051f64549bc8200b44c65db73e4','23c1bc1cfc0844d4839051b1a7e7176c');
INSERT INTO "dataset_member" VALUES('8d8353962e2f48478b519f94890768ae','3214d051f64549bc8200b44c65db73e4','b669eb0146b9433396cd1d121008223a');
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
INSERT INTO "ingest_job" VALUES('4f9b5c2cabc8438d9a1b157af4b315e8','3a8165f77da24ebaa4ca800fe6adeab1','completed',NULL,'35b3f85d652843b7bfd24d1b4e7ed112','work',3,3,'[]');
INSERT INTO "ingest_job" VALUES('fb9ce37d40de472ca096a325ac17cc4b','ddfc313f610a4c91860e2bf6b8a15392','completed',NULL,'35b3f85d652843b7bfd24d1b4e7ed112','work',2,2,'[]');
INSERT INTO "ingest_job" VALUES('8c3c2facf70849209b4e47b1e18e1fd0','fa2e6c8d617944a1984463f3c14eb5b2','completed',NULL,'35b3f85d652843b7bfd24d1b4e7ed112','work',3,3,'[]');
INSERT INTO "ingest_job" VALUES('ced06851e85e48fcafa645ec1dc21aca','2a458bf041b3471d9d2e5e92199ea320','completed',NULL,'35b3f85d652843b7bfd24d1b4e7ed112','work',2,2,'[]');
INSERT INTO "ingest_job" VALUES('13dca3644c4343efa807eb906809aa34','b585fa0bb8c44a34aa4a95194abca38f','completed',NULL,'35b3f85d652843b7bfd24d1b4e7ed112','work',2,2,'[]');
INSERT INTO "ingest_job" VALUES('2b7050a30b964544b41d36bdd1e0265e','d8820796015a4d8db21fdd0ab47da278','completed',NULL,NULL,'later',2,2,'[]');
CREATE TABLE project (
	id CHAR(32) NOT NULL, 
	workspace_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	description VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(workspace_id) REFERENCES workspace (id) ON DELETE CASCADE
);
INSERT INTO "project" VALUES('a9561879e1624b559908fc8c4061d2a6','edd20d3ebfa744dc96fa82cc8203addb','upgrade-splits',NULL);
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
INSERT INTO "release" VALUES('5e4dca1f85944475a6acf3f31774a579','3214d051f64549bc8200b44c65db73e4','by-asset','bbb5fc5c034dc777b8b6f71a18235efe05c9dbb69ca1c49973cf60db739be6ee',1,13,14,'{"train": 0.5, "val": 0.25, "test": 0.25, "seed": 17}','2026-12-30T19:51:26.703462+00:00','0.3.1');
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
INSERT INTO "source" VALUES('3a8165f77da24ebaa4ca800fe6adeab1','a9561879e1624b559908fc8c4061d2a6','image_directory','/dev/shm/fixture/images/clip-1','2026-12-30T19:51:26.507962+00:00','{}','null');
INSERT INTO "source" VALUES('ddfc313f610a4c91860e2bf6b8a15392','a9561879e1624b559908fc8c4061d2a6','image_directory','/dev/shm/fixture/images/clip-2','2026-12-30T19:51:26.542719+00:00','{}','null');
INSERT INTO "source" VALUES('fa2e6c8d617944a1984463f3c14eb5b2','a9561879e1624b559908fc8c4061d2a6','image_directory','/dev/shm/fixture/images/clip-3','2026-12-30T19:51:26.552354+00:00','{}','null');
INSERT INTO "source" VALUES('2a458bf041b3471d9d2e5e92199ea320','a9561879e1624b559908fc8c4061d2a6','image_directory','/dev/shm/fixture/images/clip-4','2026-12-30T19:51:26.563044+00:00','{}','null');
INSERT INTO "source" VALUES('b585fa0bb8c44a34aa4a95194abca38f','a9561879e1624b559908fc8c4061d2a6','image_directory','/dev/shm/fixture/images/loose','2026-12-30T19:51:26.573451+00:00','{}','null');
INSERT INTO "source" VALUES('d8820796015a4d8db21fdd0ab47da278','a9561879e1624b559908fc8c4061d2a6','image_directory','/dev/shm/fixture/images/later','2026-12-30T19:51:26.660365+00:00','{}','null');
CREATE TABLE task_group (
	id CHAR(32) NOT NULL, 
	batch_id CHAR(32) NOT NULL, 
	name VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('6eab252cbfb4415c8ee0dbf3e6fb8b0c','35b3f85d652843b7bfd24d1b4e7ed112','round 1');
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
INSERT INTO "workspace" VALUES('edd20d3ebfa744dc96fa82cc8203addb','fixture','/dev/shm/fixture/workspace');
CREATE UNIQUE INDEX uq_project_workspace_name ON project (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_project_workspace_id ON project (workspace_id);
CREATE UNIQUE INDEX uq_token_workspace_name ON token (workspace_id, name COLLATE "NOCASE");
CREATE INDEX ix_token_workspace_id ON token (workspace_id);
CREATE INDEX ix_annotation_schema_project_id ON annotation_schema (project_id);
CREATE INDEX ix_source_project_id ON source (project_id);
CREATE UNIQUE INDEX uq_source_project_kind_path_fps ON source (project_id, kind, path, coalesce(json_extract(video, '$.extraction_fps'), 0));
CREATE INDEX ix_asset_project_id ON asset (project_id);
CREATE INDEX ix_asset_content_hash ON asset (content_hash);
CREATE UNIQUE INDEX uq_asset_project_content_hash ON asset (project_id, content_hash);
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
