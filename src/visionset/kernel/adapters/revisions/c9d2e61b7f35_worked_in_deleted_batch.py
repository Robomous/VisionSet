"""``worked_in_deleted_batch``, and the review state's evidence moves the datasets' marks.

A deleted batch's job rows are the only record that it was worked on an asset that began with
labels, so the deletion keeps that much of them. Nothing is backfilled: a batch
deleted before left nothing to read.

A label-less asset's review state now depends on when its job rows were worked, what they began
with and whether their batch is completed, so a write to any of those moves the mark as well.
"""

from alembic import op

revision = "c9d2e61b7f35"
down_revision = "b4f7d92c60ae"

_MOVE = (
    "UPDATE dataset_evidence_mark SET number = number + 1, nonce = lower(hex(randomblob(16))) "
    "WHERE dataset_id IN ({}); END"
)
_BY_ASSET = "SELECT dataset_id FROM dataset_member WHERE asset_id IN ({})"
_BY_JOB_ROWS = (
    "SELECT dataset_member.dataset_id FROM task_group "
    "JOIN annotation_job ON annotation_job.task_group_id = task_group.id "
    "JOIN annotation_job_asset ON annotation_job_asset.job_id = annotation_job.id "
    "JOIN dataset_member ON dataset_member.asset_id = annotation_job_asset.asset_id "
    "WHERE {} = NEW.id"
)


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE worked_in_deleted_batch (
    asset_id CHAR(32) NOT NULL,
    batch_id CHAR(32) NOT NULL,
    batch_name VARCHAR NOT NULL,
    touched_at VARCHAR NOT NULL,
    PRIMARY KEY (asset_id, batch_id),
    FOREIGN KEY(asset_id) REFERENCES asset (id) ON DELETE CASCADE
)
"""
    )
    for event, owners in (
        ("insert", "NEW.asset_id"),
        ("delete", "OLD.asset_id"),
        ("update", "OLD.asset_id, NEW.asset_id"),
    ):
        op.execute(
            f"CREATE TRIGGER evidence_mark_worked_in_deleted_batch_{event} "
            f"AFTER {event.upper()} ON worked_in_deleted_batch BEGIN "
            + _MOVE.format(_BY_ASSET.format(owners))
        )
    op.execute("DROP TRIGGER evidence_mark_annotation_job_asset_update")
    op.execute(
        "CREATE TRIGGER evidence_mark_annotation_job_asset_update "
        "AFTER UPDATE OF job_id, asset_id, progress, touched_at, began_labeled "
        "ON annotation_job_asset BEGIN "
        + _MOVE.format(_BY_ASSET.format("OLD.asset_id, NEW.asset_id"))
    )
    for table, column, key, when in (
        (
            "batch",
            "state",
            "task_group.batch_id",
            "WHEN (OLD.state = 'completed') <> (NEW.state = 'completed') ",
        ),
        ("task_group", "batch_id", "task_group.id", ""),
        ("annotation_job", "task_group_id", "annotation_job.id", ""),
    ):
        op.execute(
            f"CREATE TRIGGER evidence_mark_{table}_update AFTER UPDATE OF {column} ON {table} "
            f"{when}BEGIN " + _MOVE.format(_BY_JOB_ROWS.format(key))
        )
