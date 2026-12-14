"""The generation-L schema, frozen for the legacy migration chain.

A copy of what ``_tables`` declared when the chain froze. The legacy migrations read
this and never ``_tables``, so a later change to ``_tables`` cannot change the schema a
frozen migration builds. Never edit it.
"""

from typing import Final

from sqlalchemy import (
    JSON,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    text,
)

LEGACY: Final = MetaData()

Table(
    "_visionset_meta",
    LEGACY,
    Column("id", Integer, primary_key=True),
    Column("format_version", Integer, nullable=False),
)

Table(
    "workspace",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column("name", String, nullable=False),
    Column("root_dir", String),
)

_project = Table(
    "project",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "workspace_id",
        Uuid,
        ForeignKey("workspace.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("name", String, nullable=False),
    Column("description", String),
    Column("created_at", String),
)

Index(
    "uq_project_workspace_name",
    _project.c.workspace_id,
    _project.c.name.collate("NOCASE"),
    unique=True,
)

Table(
    "annotation_schema",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id", Uuid, ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("version", Integer, nullable=False),
    Column("classes", JSON, nullable=False),
    Column("description", String),
    Column("created_at", String),
    Column("provenance", String),
    UniqueConstraint("project_id", "version", name="uq_schema_project_version"),
)

Table(
    "schema_draft",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id", Uuid, ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("kind", String, nullable=False),
    Column("classes", JSON, nullable=False),
    Column("note", String, nullable=False),
    Column("based_on", Integer),
    Column("revision", Integer, nullable=False),
    Column("updated_at", String, nullable=False),
    UniqueConstraint("project_id", "kind", name="uq_schema_draft_project_kind"),
)

_source = Table(
    "source",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id", Uuid, ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("kind", String, nullable=False),
    Column("path", String, nullable=False),
    Column("registered_at", String, nullable=False),
    Column("capture_params", JSON, nullable=False),
    Column("video", JSON),
    Column("display_name", String),
    Column("calibration", JSON),
    Column("frame", String),
)

SOURCE_ORIGIN_UNIQUE: Final = Index(
    "uq_source_project_kind_path_fps_ranges_scale",
    _source.c.project_id,
    _source.c.kind,
    _source.c.path,
    text("coalesce(json_extract(video, '$.extraction_fps'), 0)"),
    text("coalesce(json_extract(video, '$.ranges'), '')"),
    text("coalesce(json_extract(video, '$.scale_percent'), 0)"),
    unique=True,
)

Table(
    "ingest_job",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "source_id", Uuid, ForeignKey("source.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("state", String, nullable=False),
    Column("error", String),
    Column("batch_id", Uuid, ForeignKey("batch.id", ondelete="SET NULL")),
    Column("batch_name", String),
    Column("processed", Integer, nullable=False, server_default=text("0")),
    Column("total", Integer),
    Column("failures", JSON, nullable=False, server_default=text("'[]'")),
    Column("group_label", String),
)

Table(
    "asset_depth",
    LEGACY,
    Column("asset_id", Uuid, ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True),
    Column("content_hash", String, nullable=False),
    Column("width", Integer, nullable=False),
    Column("height", Integer, nullable=False),
    Column("valid_pixel_count", Integer, nullable=False),
    Column("min_depth_m", Float),
    Column("max_depth_m", Float),
    Column("source", String),
    Column("created_at", String, nullable=False),
    Column("origin", String, nullable=False, server_default="imported"),
)

Table(
    "asset_embedding",
    LEGACY,
    Column("key", String, primary_key=True),
    Column(
        "asset_id", Uuid, ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True, index=True
    ),
    Column("kind", String, nullable=False),
    Column("annotation_id", Uuid),
    Column("occurrence_id", Uuid),
    Column("model_id", String, nullable=False),
    Column("revision", String, nullable=False),
    Column("preprocessing_hash", String, nullable=False),
    Column("dimension", Integer, nullable=False),
    Column("content_hash", String, nullable=False),
    Column("created_at", String, nullable=False),
)

Table(
    "class_example_bank_entry",
    LEGACY,
    Column("project_id", Uuid, ForeignKey("project.id", ondelete="CASCADE"), primary_key=True),
    Column("schema_version", Integer, primary_key=True),
    Column("label_class", String, primary_key=True),
    Column("polarity", String, primary_key=True),
    Column("occurrence_id", Uuid, primary_key=True),
    Column("entry_key", String, primary_key=True),
    Column("source_id", Uuid, nullable=False),
    Column("position", Integer, nullable=False),
    Column("asset_id", Uuid, nullable=False),
    Column("annotation_id", Uuid),
    Column("geometry", JSON),
    Column("revision", String, nullable=False),
    Column("asset_content_hash", String, nullable=False),
    Column("embedding_key", String),
    Column("embedding_model_id", String),
    Column("embedding_revision", String),
    Column("embedding_preprocessing_hash", String),
)

_asset = Table(
    "asset",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id", Uuid, ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("modality", String, nullable=False),
    Column("content_hash", String, nullable=False, index=True),
    Column("uri", String, nullable=False),
    Column("width", Integer),
    Column("height", Integer),
    Column("format", String),
    Column("source_id", Uuid),
    Column("frame_index", Integer),
    Column("frame_timestamp", Float),
    Column("thumbnail_hash", String),
    Column("ingested_at", String),
    Column("calibration", JSON),
    Column("point_cloud", JSON),
    Column("group_label", String),
)

Index("uq_asset_project_content_hash", _asset.c.project_id, _asset.c.content_hash, unique=True)

Table(
    "batch",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id", Uuid, ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("name", String, nullable=False),
    Column("state", String, nullable=False),
    Column("schema_version", Integer),
    Column("parent_batch_id", Uuid),
)

Table(
    "batch_asset",
    LEGACY,
    Column("batch_id", Uuid, ForeignKey("batch.id", ondelete="CASCADE"), primary_key=True),
    Column("asset_id", Uuid, ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True),
    Column("position", Integer, nullable=False),
)

Table(
    "task_group",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "batch_id", Uuid, ForeignKey("batch.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("name", String, nullable=False),
)

Table(
    "annotation_job",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "task_group_id",
        Uuid,
        ForeignKey("task_group.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("state", String, nullable=False),
    Column("assignee", String),
)

Table(
    "annotation_job_asset",
    LEGACY,
    Column("job_id", Uuid, ForeignKey("annotation_job.id", ondelete="CASCADE"), primary_key=True),
    Column("asset_id", Uuid, ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True),
    Column("progress", String, nullable=False),
    Column("position", Integer, nullable=False, server_default=text("0")),
    Column("touched_at", String),
    Column("began_labeled", Integer),
    Column("bulk_confirmed", Integer),
)

_annotation = Table(
    "annotation",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "asset_id", Uuid, ForeignKey("asset.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("label_class", String, nullable=False, index=True),
    Column("schema_version", Integer, nullable=False),
    Column("geometry", JSON, nullable=False),
    Column("provenance", String, nullable=False),
    Column("model_ref", String),
    Column("confidence", Float),
    Column("attributes", JSON, nullable=False, server_default=text("'{}'")),
    Column("job_id", Uuid),
    Column("inference_id", Uuid),
    Column("derivation", JSON),
)

Index(
    "uq_annotation_asset_classification",
    _annotation.c.asset_id,
    _annotation.c.label_class,
    unique=True,
    sqlite_where=text("json_extract(geometry, '$.type') = 'classification_tag'"),
)

Table(
    "inference_provenance",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column("model_id", String, nullable=False),
    Column("model_revision", String, nullable=False),
    Column("task", String),
    Column("prompt", String),
    Column("runtime", String),
    Column("components", JSON),
)

Table(
    "dataset",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id", Uuid, ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("name", String, nullable=False),
    Column("description", String),
)

Table(
    "dataset_member",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "dataset_id", Uuid, ForeignKey("dataset.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("asset_id", Uuid, ForeignKey("asset.id", ondelete="CASCADE"), nullable=False),
    UniqueConstraint("dataset_id", "asset_id", name="uq_member_dataset_asset"),
)

Table(
    "dataset_change",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "dataset_id", Uuid, ForeignKey("dataset.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("operation", String, nullable=False),
    Column("subject_ids", JSON, nullable=False),
    Column("actor", String),
    Column("occurred_at", String, nullable=False),
)

Table(
    "release",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "dataset_id", Uuid, ForeignKey("dataset.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("tag", String, nullable=False),
    Column("manifest_hash", String, nullable=False),
    Column("schema_version", Integer, nullable=False),
    Column("asset_count", Integer, nullable=False),
    Column("annotation_count", Integer, nullable=False),
    Column("split", JSON),
    Column("created_at", String, nullable=False),
    Column("visionset_version", String, nullable=False),
    Column("unreviewed_asset_count", Integer),
    Column("excluded_estimated_depth_count", Integer),
    UniqueConstraint("dataset_id", "tag", name="uq_release_dataset_tag"),
)

Table(
    "preprocessing_recipes",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id", Uuid, ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("name", String, nullable=False),
    Column("spec", JSON, nullable=False),
    Column("created_at", String, nullable=False),
    Column("updated_at", String, nullable=False),
    UniqueConstraint("project_id", "name", name="uq_preprocessing_recipe_project_name"),
)

_token = Table(
    "token",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "workspace_id",
        Uuid,
        ForeignKey("workspace.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("name", String, nullable=False),
    Column("secret_hash", String, nullable=False),
    Column("created_at", String, nullable=False),
    Column("revoked_at", String),
)

Index(
    "uq_token_workspace_name", _token.c.workspace_id, _token.c.name.collate("NOCASE"), unique=True
)

_job = Table(
    "job",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column("type", String, nullable=False, index=True),
    Column("payload", JSON, nullable=False, server_default=text("'{}'")),
    Column("state", String, nullable=False, index=True),
    Column("idempotent", Integer, nullable=False, server_default=text("0")),
    Column("processed", Integer, nullable=False, server_default=text("0")),
    Column("total", Integer),
    Column("failures", JSON, nullable=False, server_default=text("'[]'")),
    Column("error", String),
    Column("result", JSON, nullable=False, server_default=text("'{}'")),
    Column("cancel_requested", Integer, nullable=False, server_default=text("0")),
    Column("attempt", Integer, nullable=False, server_default=text("0")),
    Column("worker", String),
    Column("created_at", String, nullable=False),
    Column("started_at", String),
    Column("finished_at", String),
    Column("error_code", String),
)

Index("ix_job_state_created_at", _job.c.state, _job.c.created_at)

PRE_LABEL_LIVE_UNIQUE: Final = Index(
    "uq_job_live_pre_label",
    _job.c.type,
    text("json_extract(payload, '$.annotation_job_id')"),
    unique=True,
    sqlite_where=text("type = 'annotation.pre_label' AND state IN ('queued', 'running')"),
)

_inference_connection = Table(
    "inference_connection",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column("name", String, nullable=False),
    Column("connection_type", String, nullable=False),
    Column("model_id", String, nullable=False),
    Column("model_revision", String, nullable=False),
    Column("device", String),
    Column("precision", String),
    Column("endpoint_url", String),
    Column("setup_state", String, nullable=False),
    Column("created_at", String, nullable=False),
    Column("updated_at", String, nullable=False),
    Column("model_family", String),
    Column("provider_id", String),
    Column("credential_env", String),
    Column("origin", String),
)

Index("uq_inference_connection_name", _inference_connection.c.name.collate("NOCASE"), unique=True)

Table(
    "video_import",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "project_id", Uuid, ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column(
        "source_id", Uuid, ForeignKey("source.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("state", String, nullable=False),
    Column("expected_frame_count", Integer, nullable=False),
    Column("received_frame_count", Integer, nullable=False),
    Column("batch_name", String),
    Column("target_batch_id", Uuid),
    Column("batch_id", Uuid, ForeignKey("batch.id", ondelete="SET NULL")),
    Column("started_at", String, nullable=False),
    Column("updated_at", String, nullable=False),
    Column("group_label", String),
)

Table(
    "video_import_frame",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "import_id",
        Uuid,
        ForeignKey("video_import.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("ordinal", Integer, nullable=False),
    Column("requested_timestamp", Float, nullable=False),
    Column("source_timestamp", Float),
    Column("content_hash", String, nullable=False),
    Column("width", Integer, nullable=False),
    Column("height", Integer, nullable=False),
    Column("image_format", String, nullable=False),
    Column("thumbnail_hash", String),
    UniqueConstraint("import_id", "ordinal", name="uq_video_import_frame_ordinal"),
)

Table(
    "frame_occurrence",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "source_id", Uuid, ForeignKey("source.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("position", Integer, nullable=False),
    Column("timestamp", Float),
    Column(
        "asset_id", Uuid, ForeignKey("asset.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    UniqueConstraint("source_id", "position", name="uq_frame_occurrence_source_position"),
)

Table(
    "track",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "source_id", Uuid, ForeignKey("source.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column("label_class", String, nullable=False),
    Column("external_id", String),
    UniqueConstraint("source_id", "external_id", name="uq_track_source_external_id"),
)

Table(
    "track_observation",
    LEGACY,
    Column("id", Uuid, primary_key=True),
    Column(
        "track_id", Uuid, ForeignKey("track.id", ondelete="CASCADE"), nullable=False, index=True
    ),
    Column(
        "occurrence_id",
        Uuid,
        ForeignKey("frame_occurrence.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "annotation_id",
        Uuid,
        ForeignKey("annotation.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    ),
    UniqueConstraint("track_id", "occurrence_id", name="uq_track_observation_occurrence"),
)
