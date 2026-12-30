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
INSERT INTO "annotation" VALUES('a709ee06719d4fd994e746dcf9d0eff6','647ff0bf2dbb4a3197bd436b5ca23e5f','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('6d467f8101cd4034b19350e3f7cadf56','647ff0bf2dbb4a3197bd436b5ca23e5f','light',1,'{"type": "bbox", "x": 9.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('65ab12a6f0424632ad6c39f77e7d2050','b0dbd2e45e574b6498a3fcc1b8173444','sign',1,'{"type": "bbox", "x": 1.0, "y": 3.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('fd0a4d2ddb84483fa8f2fa08a9c3168e','0d1ad11644544e5792a17350f9aeec01','sign',1,'{"type": "bbox", "x": 1.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('3e1ad3fe1f7147ebb7ae986cdbc38af9','0d1ad11644544e5792a17350f9aeec01','light',1,'{"type": "bbox", "x": 9.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('da35ac4d523040b0b7ecada46b787e66','25faf5b321ab4fcb94e28d50584d9ed8','sign',1,'{"type": "bbox", "x": 1.0, "y": 1.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('9c91705fb5f744e79f66d388d84cd7a2','b6645ce7efa0405293f54792b54e21ff','sign',1,'{"type": "bbox", "x": 1.0, "y": 3.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('a6606526f9334550beb3a4ef0cce0724','d328d97fa2c64e908a74da0a95e4de34','sign',1,'{"type": "bbox", "x": 1.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('5d9b001a713a465893faf76fc4e3c199','76117d7ab9bc48a48cf7b83a8bfe6541','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('37579765881c43a0bd77a91abbcebb27','76117d7ab9bc48a48cf7b83a8bfe6541','light',1,'{"type": "bbox", "x": 9.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('65ad633604ec4d9d919c7dac5916ce99','0246095610a44f42b81acbed04d0e6ad','sign',1,'{"type": "bbox", "x": 1.0, "y": 3.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": true}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('4147a24bdd7342a093efadb02bd7d9f8','e78fb8d173964ab98d489b404c90a38a','sign',1,'{"type": "bbox", "x": 1.0, "y": 4.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','2cefb763d92f4cccb8e6876c0cf916fa',NULL,'null');
INSERT INTO "annotation" VALUES('e39c4070ea69427e8292bbe40cec4fbf','025e297d3e0041279df13c181499d4a4','sign',1,'{"type": "bbox", "x": 1.0, "y": 2.0, "width": 4.0, "height": 5.0}','human',NULL,NULL,'{"occluded": false}','a0d09136fda04b71ae1c01b59f4621e4',NULL,'null');
CREATE TABLE annotation_job (
    id CHAR(32) NOT NULL,
    task_group_id CHAR(32) NOT NULL,
    state VARCHAR NOT NULL,
    assignee VARCHAR,
    PRIMARY KEY (id),
    FOREIGN KEY(task_group_id) REFERENCES task_group (id) ON DELETE CASCADE
);
INSERT INTO "annotation_job" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','a6daa4787fc845f1bc584d82e4d788e2','completed',NULL);
INSERT INTO "annotation_job" VALUES('a0d09136fda04b71ae1c01b59f4621e4','0f0c784b30794588954a23097181b54d','completed',NULL);
INSERT INTO "annotation_job" VALUES('8d25a27c622e492c92771829cb3bafa0','ff73c871e2dc42079b43f2972be8dbfa','completed',NULL);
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
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','647ff0bf2dbb4a3197bd436b5ca23e5f','annotated',0,'2026-12-30T19:51:28.370011+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','b0dbd2e45e574b6498a3fcc1b8173444','annotated',1,'2026-12-30T19:51:28.375095+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','0d1ad11644544e5792a17350f9aeec01','annotated',2,'2026-12-30T19:51:28.379268+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','25faf5b321ab4fcb94e28d50584d9ed8','annotated',3,'2026-12-30T19:51:28.383466+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','a54f2737827a4f3cae779f3f3aec193c','annotated',4,'2026-12-30T19:51:28.387117+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','b6645ce7efa0405293f54792b54e21ff','annotated',5,'2026-12-30T19:51:28.390336+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','d328d97fa2c64e908a74da0a95e4de34','annotated',6,'2026-12-30T19:51:28.431879+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','8983708669c0428792155616d594bb26','skipped',7,'2026-12-30T19:51:28.435696+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','76117d7ab9bc48a48cf7b83a8bfe6541','annotated',8,'2026-12-30T19:51:28.438956+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','0246095610a44f42b81acbed04d0e6ad','annotated',9,'2026-12-30T19:51:28.443119+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','e78fb8d173964ab98d489b404c90a38a','annotated',10,'2026-12-30T19:51:28.447223+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('2cefb763d92f4cccb8e6876c0cf916fa','0cfa6477e64e46b5ad3a946990859239','annotated',11,'2026-12-30T19:51:28.451271+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('a0d09136fda04b71ae1c01b59f4621e4','025e297d3e0041279df13c181499d4a4','annotated',0,'2026-12-30T19:51:28.486635+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('a0d09136fda04b71ae1c01b59f4621e4','f477471d53564f0a8cc17ee55142be7a','annotated',1,'2026-12-30T19:51:28.490129+00:00',0,NULL,NULL);
INSERT INTO "annotation_job_asset" VALUES('8d25a27c622e492c92771829cb3bafa0','0cfa6477e64e46b5ad3a946990859239','skipped',0,'2026-12-30T19:51:28.539246+00:00',1,NULL,NULL);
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
INSERT INTO "annotation_schema" VALUES('61323d5394794d75b51126eae1cab834','7f9c3693473c4ab1b26b11ded0c09fe3',1,'[{"name": "sign", "geometries": ["bbox"], "color": null, "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}, {"name": "light", "geometries": ["bbox"], "color": null, "attributes": [{"name": "occluded", "kind": "boolean", "required": false, "options": null, "default": null}]}]',NULL,'2026-12-30T19:51:28.261455+00:00',NULL);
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
INSERT INTO "asset" VALUES('647ff0bf2dbb4a3197bd436b5ca23e5f','7f9c3693473c4ab1b26b11ded0c09fe3','image','84835c10843789f2ac8411971f00dbf94e6a435243f24cb6a5acb37f9aa043cb','/dev/shm/fixture/images/clip-1/still-01.png',16,12,'png','a7d380a67eb74b5c82e9895cbd6a6f51',NULL,NULL,NULL,'2026-12-30T19:51:28.295768+00:00','null','null','clip-1');
INSERT INTO "asset" VALUES('b0dbd2e45e574b6498a3fcc1b8173444','7f9c3693473c4ab1b26b11ded0c09fe3','image','d098e370124e4b3e2e4994bb4d7f8cd02ba6162e28eae7cc55bde503cd7dbc19','/dev/shm/fixture/images/clip-1/still-02.png',16,12,'png','a7d380a67eb74b5c82e9895cbd6a6f51',NULL,NULL,NULL,'2026-12-30T19:51:28.295768+00:00','null','null','clip-1');
INSERT INTO "asset" VALUES('0d1ad11644544e5792a17350f9aeec01','7f9c3693473c4ab1b26b11ded0c09fe3','image','9e933517cd592e8af23ea27221e45e2e4e494b178fc915ee8c8b89fd3a7ab813','/dev/shm/fixture/images/clip-1/still-03.png',16,12,'png','a7d380a67eb74b5c82e9895cbd6a6f51',NULL,NULL,NULL,'2026-12-30T19:51:28.295768+00:00','null','null','clip-1');
INSERT INTO "asset" VALUES('25faf5b321ab4fcb94e28d50584d9ed8','7f9c3693473c4ab1b26b11ded0c09fe3','image','1184c0c9a2e9006db8252909d6ce18af20d81f02f0178df1cdcf39fa36012193','/dev/shm/fixture/images/clip-2/still-04.png',16,12,'png','db7d964d0bd348848f1f2eeb1dc6693b',NULL,NULL,NULL,'2026-12-30T19:51:28.310309+00:00','null','null','clip-2');
INSERT INTO "asset" VALUES('a54f2737827a4f3cae779f3f3aec193c','7f9c3693473c4ab1b26b11ded0c09fe3','image','39e8c50e2cfaeb6c1347358429ea627f916d1e4a7cfca41aa6610a3598e19f27','/dev/shm/fixture/images/clip-2/still-05.png',16,12,'png','db7d964d0bd348848f1f2eeb1dc6693b',NULL,NULL,NULL,'2026-12-30T19:51:28.310309+00:00','null','null','clip-2');
INSERT INTO "asset" VALUES('b6645ce7efa0405293f54792b54e21ff','7f9c3693473c4ab1b26b11ded0c09fe3','image','763bb8d42ab36bac409d94b642b73be36bf874b81ac1d0fd6576790e5948ea0f','/dev/shm/fixture/images/clip-3/still-06.png',16,12,'png','44e202b52da14fe3be9835ab001adb9e',NULL,NULL,NULL,'2026-12-30T19:51:28.322803+00:00','null','null','clip-3');
INSERT INTO "asset" VALUES('d328d97fa2c64e908a74da0a95e4de34','7f9c3693473c4ab1b26b11ded0c09fe3','image','d194dcc2d5d50731d8179d6b0701f69b39afbf91cd8b2d71ca0e3619f74a5998','/dev/shm/fixture/images/clip-3/still-07.png',16,12,'png','44e202b52da14fe3be9835ab001adb9e',NULL,NULL,NULL,'2026-12-30T19:51:28.322803+00:00','null','null','clip-3');
INSERT INTO "asset" VALUES('8983708669c0428792155616d594bb26','7f9c3693473c4ab1b26b11ded0c09fe3','image','0ca1b052edb56f294fb5797b0db6699b0260f871de5a955b3d24cd70fb453424','/dev/shm/fixture/images/clip-3/still-08.png',16,12,'png','44e202b52da14fe3be9835ab001adb9e',NULL,NULL,NULL,'2026-12-30T19:51:28.322803+00:00','null','null','clip-3');
INSERT INTO "asset" VALUES('76117d7ab9bc48a48cf7b83a8bfe6541','7f9c3693473c4ab1b26b11ded0c09fe3','image','9d59fe24faf5d19fe7ad5e174a578695a7c5de3431c95a9b7cae6bf813512701','/dev/shm/fixture/images/clip-4/still-09.png',16,12,'png','57be22e6f7844b3b88f422fa304bf498',NULL,NULL,NULL,'2026-12-30T19:51:28.334725+00:00','null','null','clip-4');
INSERT INTO "asset" VALUES('0246095610a44f42b81acbed04d0e6ad','7f9c3693473c4ab1b26b11ded0c09fe3','image','c43e3d8e2538eb203c3b8f833bec8bb39526011158686839e1446b3605bd5557','/dev/shm/fixture/images/clip-4/still-10.png',16,12,'png','57be22e6f7844b3b88f422fa304bf498',NULL,NULL,NULL,'2026-12-30T19:51:28.334725+00:00','null','null','clip-4');
INSERT INTO "asset" VALUES('e78fb8d173964ab98d489b404c90a38a','7f9c3693473c4ab1b26b11ded0c09fe3','image','d487e25c747db76fdcdcd58b5420ae1db416f33f847c210497561185d42cbfc9','/dev/shm/fixture/images/loose/still-11.png',16,12,'png','770adc71275d41abbefa8f544a844a9e',NULL,NULL,NULL,'2026-12-30T19:51:28.346345+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('0cfa6477e64e46b5ad3a946990859239','7f9c3693473c4ab1b26b11ded0c09fe3','image','9fb7912bf51982a980f03e5d2f2b8882f762508f265f053a39771dbafad0b6c1','/dev/shm/fixture/images/loose/still-12.png',16,12,'png','770adc71275d41abbefa8f544a844a9e',NULL,NULL,NULL,'2026-12-30T19:51:28.346345+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('025e297d3e0041279df13c181499d4a4','7f9c3693473c4ab1b26b11ded0c09fe3','image','fc84aa5206bd42bf96b77ac453ce0e036a663d8dadfb12ddfb64049251a6f557','/dev/shm/fixture/images/later/still-13.png',16,12,'png','acb0d29b1842496b9be7bab51b931fc7',NULL,NULL,NULL,'2026-12-30T19:51:28.472665+00:00','null','null',NULL);
INSERT INTO "asset" VALUES('f477471d53564f0a8cc17ee55142be7a','7f9c3693473c4ab1b26b11ded0c09fe3','image','35381e70c68728e8c48faba7a119b3c73c1769c321e91d113aa5c71088faa9a1','/dev/shm/fixture/images/later/still-14.png',16,12,'png','acb0d29b1842496b9be7bab51b931fc7',NULL,NULL,NULL,'2026-12-30T19:51:28.472665+00:00','null','null',NULL);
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
INSERT INTO "batch" VALUES('176e29a819d043538318f67c5f0a95e8','7f9c3693473c4ab1b26b11ded0c09fe3','work','completed',1,NULL);
INSERT INTO "batch" VALUES('33b35ca3f3ee4d9fbe66d17eeb420e55','7f9c3693473c4ab1b26b11ded0c09fe3','later','completed',1,NULL);
INSERT INTO "batch" VALUES('aada63808e93442096d0c3b54cca25bf','7f9c3693473c4ab1b26b11ded0c09fe3','fix','completed',1,'176e29a819d043538318f67c5f0a95e8');
CREATE TABLE batch_asset (
    batch_id CHAR(32) NOT NULL,
    asset_id CHAR(32) NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (batch_id, asset_id),
    FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','647ff0bf2dbb4a3197bd436b5ca23e5f',0);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','b0dbd2e45e574b6498a3fcc1b8173444',1);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','0d1ad11644544e5792a17350f9aeec01',2);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','25faf5b321ab4fcb94e28d50584d9ed8',3);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','a54f2737827a4f3cae779f3f3aec193c',4);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','b6645ce7efa0405293f54792b54e21ff',5);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','d328d97fa2c64e908a74da0a95e4de34',6);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','8983708669c0428792155616d594bb26',7);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','76117d7ab9bc48a48cf7b83a8bfe6541',8);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','0246095610a44f42b81acbed04d0e6ad',9);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','e78fb8d173964ab98d489b404c90a38a',10);
INSERT INTO "batch_asset" VALUES('176e29a819d043538318f67c5f0a95e8','0cfa6477e64e46b5ad3a946990859239',11);
INSERT INTO "batch_asset" VALUES('33b35ca3f3ee4d9fbe66d17eeb420e55','025e297d3e0041279df13c181499d4a4',0);
INSERT INTO "batch_asset" VALUES('33b35ca3f3ee4d9fbe66d17eeb420e55','f477471d53564f0a8cc17ee55142be7a',1);
INSERT INTO "batch_asset" VALUES('aada63808e93442096d0c3b54cca25bf','0cfa6477e64e46b5ad3a946990859239',0);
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
INSERT INTO "dataset" VALUES('b8f94c06655d4033843f4c604bf64931','7f9c3693473c4ab1b26b11ded0c09fe3','upgrade-splits',NULL);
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
INSERT INTO "dataset_change" VALUES('a365262a2d1d481a863622b41b60015a','b8f94c06655d4033843f4c604bf64931','promote','["176e29a8-19d0-4353-8318-f67c5f0a95e8", "647ff0bf-2dbb-4a31-97bd-436b5ca23e5f", "b0dbd2e4-5e57-4b64-98a3-fcc1b8173444", "0d1ad116-4454-4e57-92a1-7350f9aeec01", "25faf5b3-21ab-4fcb-94e2-8d50584d9ed8", "a54f2737-827a-4f3c-ae77-9f3f3aec193c", "b6645ce7-efa0-4052-93f5-4792b54e21ff", "d328d97f-a2c6-4e90-8a74-da0a95e4de34", "76117d7a-b9bc-48a4-8cf7-b83a8bfe6541", "02460956-10a4-4f42-b81a-cbed04d0e6ad", "e78fb8d1-7396-4ab9-8d48-9b404c90a38a", "0cfa6477-e64e-46b5-ad3a-946990859239"]',NULL,'2026-12-30T19:51:28.462018+00:00');
INSERT INTO "dataset_change" VALUES('f98412ef19ef4967a4f82256a8b02953','b8f94c06655d4033843f4c604bf64931','promote','["33b35ca3-f3ee-4d9f-be66-d17eeb420e55", "025e297d-3e00-4127-9df1-3c181499d4a4", "f477471d-5356-4f0a-8cc1-7ee55142be7a"]',NULL,'2026-12-30T19:51:28.496392+00:00');
CREATE TABLE dataset_member (
    id CHAR(32) NOT NULL,
    dataset_id CHAR(32) NOT NULL,
    asset_id CHAR(32) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_member_dataset_asset UNIQUE (dataset_id, asset_id),
    FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE,
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
);
INSERT INTO "dataset_member" VALUES('02393c6784644f85aaed93c1af3c437c','b8f94c06655d4033843f4c604bf64931','647ff0bf2dbb4a3197bd436b5ca23e5f');
INSERT INTO "dataset_member" VALUES('b5eb9b4c30e24cd497c760e110baf4f5','b8f94c06655d4033843f4c604bf64931','b0dbd2e45e574b6498a3fcc1b8173444');
INSERT INTO "dataset_member" VALUES('405118e2912f438fbe1a219c88f208bb','b8f94c06655d4033843f4c604bf64931','0d1ad11644544e5792a17350f9aeec01');
INSERT INTO "dataset_member" VALUES('50147975d7ea44fbb2ceac2b71c7aca9','b8f94c06655d4033843f4c604bf64931','25faf5b321ab4fcb94e28d50584d9ed8');
INSERT INTO "dataset_member" VALUES('7aaf1ed4f7bb49ac9d425080a6c7069b','b8f94c06655d4033843f4c604bf64931','a54f2737827a4f3cae779f3f3aec193c');
INSERT INTO "dataset_member" VALUES('87c3665d38014f1ba95fe7d321d55a49','b8f94c06655d4033843f4c604bf64931','b6645ce7efa0405293f54792b54e21ff');
INSERT INTO "dataset_member" VALUES('474de3c519a84845b90434e654396a13','b8f94c06655d4033843f4c604bf64931','d328d97fa2c64e908a74da0a95e4de34');
INSERT INTO "dataset_member" VALUES('2d5be04cb1eb4f148679373ee7d36f60','b8f94c06655d4033843f4c604bf64931','76117d7ab9bc48a48cf7b83a8bfe6541');
INSERT INTO "dataset_member" VALUES('7bce856f26e745d394d6a9cfc01992f8','b8f94c06655d4033843f4c604bf64931','0246095610a44f42b81acbed04d0e6ad');
INSERT INTO "dataset_member" VALUES('a8086af8d7f742929d5f6cce0d01d53a','b8f94c06655d4033843f4c604bf64931','e78fb8d173964ab98d489b404c90a38a');
INSERT INTO "dataset_member" VALUES('cdef29006b0e438faee4a320132098c9','b8f94c06655d4033843f4c604bf64931','0cfa6477e64e46b5ad3a946990859239');
INSERT INTO "dataset_member" VALUES('e318eda0beed48279ca0e75542db2d1b','b8f94c06655d4033843f4c604bf64931','025e297d3e0041279df13c181499d4a4');
INSERT INTO "dataset_member" VALUES('8c4f7a7fb4fc468cbeb08a5ebd4e8299','b8f94c06655d4033843f4c604bf64931','f477471d53564f0a8cc17ee55142be7a');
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
INSERT INTO "ingest_job" VALUES('78611e6dd1ba4f66a4c0ccf44af4e34c','a7d380a67eb74b5c82e9895cbd6a6f51','completed',NULL,'176e29a819d043538318f67c5f0a95e8','work',3,3,'[]','clip-1');
INSERT INTO "ingest_job" VALUES('fa077fb180784684bff2170f8abbccdd','db7d964d0bd348848f1f2eeb1dc6693b','completed',NULL,'176e29a819d043538318f67c5f0a95e8','work',2,2,'[]','clip-2');
INSERT INTO "ingest_job" VALUES('4869fbde847f4f0eb080df7e830d2726','44e202b52da14fe3be9835ab001adb9e','completed',NULL,'176e29a819d043538318f67c5f0a95e8','work',3,3,'[]','clip-3');
INSERT INTO "ingest_job" VALUES('d89b327628db472aab5000fdea73190f','57be22e6f7844b3b88f422fa304bf498','completed',NULL,'176e29a819d043538318f67c5f0a95e8','work',2,2,'[]','clip-4');
INSERT INTO "ingest_job" VALUES('f0fad2c34e3d44118f5ebb30c894714a','770adc71275d41abbefa8f544a844a9e','completed',NULL,'176e29a819d043538318f67c5f0a95e8','work',2,2,'[]',NULL);
INSERT INTO "ingest_job" VALUES('19488f0377ba423288d4babf2978c9b4','acb0d29b1842496b9be7bab51b931fc7','completed',NULL,'33b35ca3f3ee4d9fbe66d17eeb420e55','later',2,2,'[]',NULL);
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
INSERT INTO "project" VALUES('7f9c3693473c4ab1b26b11ded0c09fe3','a120a0b3344841578ffe3ae7048767a3','upgrade-splits',NULL,'2026-12-30T19:51:28.258692+00:00');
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
INSERT INTO "release" VALUES('5ce5bdaa624e4962b946fa8047f92cb2','b8f94c06655d4033843f4c604bf64931','by-asset','25201ba4a230be646f71f5ea6300788121de07b0acf66bec71aaf2d17cdff186',1,13,14,'{"train": 0.5, "val": 0.25, "test": 0.25, "seed": 17}','2026-12-30T19:51:28.510104+00:00','0.3.1',0,0);
INSERT INTO "release" VALUES('de0bed8335184ad5b74f3b028b09dd31','b8f94c06655d4033843f4c604bf64931','by-group','734d2aaaa04c4a8e1672493d04fe386ffd68becc8685e8389cdede4cb2316dd1',1,13,14,'{"train": 0.5, "val": 0.25, "test": 0.25, "seed": 5, "group_by": "group_label"}','2026-12-30T19:51:28.521795+00:00','0.3.1',0,0);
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
INSERT INTO "source" VALUES('a7d380a67eb74b5c82e9895cbd6a6f51','7f9c3693473c4ab1b26b11ded0c09fe3','image_directory','/dev/shm/fixture/images/clip-1','2026-12-30T19:51:28.266678+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('db7d964d0bd348848f1f2eeb1dc6693b','7f9c3693473c4ab1b26b11ded0c09fe3','image_directory','/dev/shm/fixture/images/clip-2','2026-12-30T19:51:28.303445+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('44e202b52da14fe3be9835ab001adb9e','7f9c3693473c4ab1b26b11ded0c09fe3','image_directory','/dev/shm/fixture/images/clip-3','2026-12-30T19:51:28.314809+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('57be22e6f7844b3b88f422fa304bf498','7f9c3693473c4ab1b26b11ded0c09fe3','image_directory','/dev/shm/fixture/images/clip-4','2026-12-30T19:51:28.327819+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('770adc71275d41abbefa8f544a844a9e','7f9c3693473c4ab1b26b11ded0c09fe3','image_directory','/dev/shm/fixture/images/loose','2026-12-30T19:51:28.339550+00:00','{}','null',NULL,'null',NULL);
INSERT INTO "source" VALUES('acb0d29b1842496b9be7bab51b931fc7','7f9c3693473c4ab1b26b11ded0c09fe3','image_directory','/dev/shm/fixture/images/later','2026-12-30T19:51:28.465781+00:00','{}','null',NULL,'null',NULL);
CREATE TABLE task_group (
    id CHAR(32) NOT NULL,
    batch_id CHAR(32) NOT NULL,
    name VARCHAR NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(batch_id) REFERENCES batch (id) ON DELETE CASCADE
);
INSERT INTO "task_group" VALUES('a6daa4787fc845f1bc584d82e4d788e2','176e29a819d043538318f67c5f0a95e8','round 1');
INSERT INTO "task_group" VALUES('0f0c784b30794588954a23097181b54d','33b35ca3f3ee4d9fbe66d17eeb420e55','round 1');
INSERT INTO "task_group" VALUES('ff73c871e2dc42079b43f2972be8dbfa','aada63808e93442096d0c3b54cca25bf','round 1');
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
INSERT INTO "workspace" VALUES('a120a0b3344841578ffe3ae7048767a3','fixture','/dev/shm/fixture/workspace');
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
