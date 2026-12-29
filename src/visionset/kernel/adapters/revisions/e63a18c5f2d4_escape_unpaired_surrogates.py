"""Rewrite stored text holding an unpaired Unicode surrogate, which UTF-8 cannot encode.

Label attributes, schema classes and the file names of an ingest report once accepted one, and
the JSON columns kept its escape, so every response and release carrying it failed. The
surrogate becomes its own escape as visible text, ``\\ud800``, with more backslashes than any
stored text already puts there, so two names or options that differed still differ. One count
serves every row, or a label's value would no longer be its schema's option.
"""

import json
import re
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "e63a18c5f2d4"
down_revision = "d41f6a0b93c7"

COLUMNS = (
    ("annotation", "attributes"),
    ("annotation_schema", "classes"),
    ("schema_draft", "classes"),
    ("ingest_job", "failures"),
    ("source", "capture_params"),
)
SURROGATE = re.compile("[\ud800-\udfff]")
TYPED = re.compile(r"(\\+)ud[89a-f]")


def upgrade() -> None:
    connection = op.get_bind()
    stale: list[tuple[str, str, str, Any]] = []
    slashes = 1
    for table, column in COLUMNS:
        # An emoji is stored as a pair of the same escapes, so a match is only a candidate.
        for row_id, stored in connection.execute(
            sa.text(f"SELECT id, {column} FROM {table} WHERE instr({column}, :escape) > 0"),
            {"escape": "\\ud"},
        ):
            # Two backslashes in JSON are one in the text.
            slashes = max([slashes, *(1 + len(run) // 2 for run in TYPED.findall(stored))])
            value = json.loads(stored)
            if _escaped(value, slashes) != value:
                stale.append((table, column, row_id, value))
    for table, column, row_id, value in stale:
        connection.execute(
            sa.text(f"UPDATE {table} SET {column} = :value WHERE id = :id"),
            {"value": json.dumps(_escaped(value, slashes)), "id": row_id},
        )


def _escaped(value: Any, slashes: int) -> Any:
    if isinstance(value, str):
        return SURROGATE.sub(lambda half: "\\" * slashes + f"u{ord(half[0]):04x}", value)
    if isinstance(value, dict):
        return {_escaped(key, slashes): _escaped(item, slashes) for key, item in value.items()}
    if isinstance(value, list):
        return [_escaped(item, slashes) for item in value]
    return value
