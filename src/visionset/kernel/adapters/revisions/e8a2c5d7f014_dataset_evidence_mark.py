"""``dataset_evidence_mark``: one value per dataset that moves when what its evidence reads does.

Triggers move it inside the writer's own transaction, so no writer has to remember it. The random
nonce keeps a mark from repeating when a database is restored or copied and written again to the
same number; the number keeps it from repeating when two processes share a random stream.

An asset's members decide which marks a write moves, so a label on an asset in no dataset moves
none. Deleting an asset reaches its marks through its membership, which cascades.
"""

from alembic import op

revision = "e8a2c5d7f014"
down_revision = "e63a18c5f2d4"

_NONCE = "lower(hex(randomblob(16)))"
_BY_ASSET = "SELECT dataset_id FROM dataset_member WHERE asset_id IN ({})"

_EVENTS = {
    "insert": ("INSERT", "NEW.{0}"),
    "delete": ("DELETE", "OLD.{0}"),
    "update": ("UPDATE", "OLD.{0}, NEW.{0}"),
}

#: The table, the column that leads to its datasets, and the columns whose update counts.
_WATCHED = (
    ("dataset_member", "dataset_id", ("insert", "delete", "update"), ""),
    ("asset", "id", ("update",), " OF id, content_hash, width, height, modality"),
    ("annotation", "asset_id", ("insert", "delete", "update"), ""),
    (
        "annotation_job_asset",
        "asset_id",
        ("insert", "delete", "update"),
        " OF job_id, asset_id, progress",
    ),
    ("frame_occurrence", "asset_id", ("insert", "delete", "update"), ""),
)


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE dataset_evidence_mark (
    dataset_id CHAR(32) NOT NULL,
    number INTEGER NOT NULL,
    nonce VARCHAR NOT NULL,
    PRIMARY KEY (dataset_id),
    FOREIGN KEY(dataset_id) REFERENCES dataset (id) ON DELETE CASCADE
)
"""
    )
    op.execute(
        "INSERT INTO dataset_evidence_mark (dataset_id, number, nonce) "
        f"SELECT id, 0, {_NONCE} FROM dataset"
    )
    op.execute(
        "CREATE TRIGGER evidence_mark_dataset_insert AFTER INSERT ON dataset BEGIN "
        "INSERT INTO dataset_evidence_mark (dataset_id, number, nonce) "
        f"VALUES (NEW.id, 0, {_NONCE}); END"
    )
    for table, column, events, columns in _WATCHED:
        for event in events:
            verb, rows = _EVENTS[event]
            of = columns if event == "update" else ""
            owners = rows.format(column)
            if column != "dataset_id":
                owners = _BY_ASSET.format(owners)
            op.execute(
                f"CREATE TRIGGER evidence_mark_{table}_{event} AFTER {verb}{of} ON {table} BEGIN "
                f"UPDATE dataset_evidence_mark SET number = number + 1, nonce = {_NONCE} "
                f"WHERE dataset_id IN ({owners}); END"
            )
