"""Rewrite stored text holding an unpaired Unicode surrogate, which UTF-8 cannot encode.

Annotation attributes and schema classes once accepted one, and the JSON columns kept its
escape, so every response and release carrying it failed. The surrogate becomes the six
characters of its own escape, ``\\ud800``: readable, and unlike U+FFFD it leaves two names or
options that differed only there still different. A second pass finds nothing.
"""

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "e63a18c5f2d4"
down_revision = "d41f6a0b93c7"

COLUMNS = (
    ("annotation", "attributes"),
    ("annotation_schema", "classes"),
    ("schema_draft", "classes"),
)


def upgrade() -> None:
    connection = op.get_bind()
    for table, column in COLUMNS:
        # An emoji is stored as a pair of the same escapes, so a match is only a candidate.
        candidates = connection.execute(
            sa.text(f"SELECT id, {column} FROM {table} WHERE instr({column}, :escape) > 0"),
            {"escape": "\\ud"},
        ).all()
        for row_id, stored in candidates:
            value = json.loads(stored)
            escaped = _escaped(value)
            if escaped != value:
                connection.execute(
                    sa.text(f"UPDATE {table} SET {column} = :value WHERE id = :id"),
                    {"value": json.dumps(escaped), "id": row_id},
                )


def _escaped(value: Any) -> Any:
    if isinstance(value, str):
        return value.encode("utf-8", "backslashreplace").decode("utf-8")
    if isinstance(value, dict):
        return {_escaped(key): _escaped(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_escaped(item) for item in value]
    return value
