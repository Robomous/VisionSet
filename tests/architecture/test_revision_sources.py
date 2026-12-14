"""A packaged revision pins its own schema and leaves the transaction to the adapter.

The ADR's "a revision may not" list, checked on the source: no VisionSet or dynamic import,
no downgrade, no transaction control, no statement SQLite ignores or refuses mid-transaction,
no write to either marker, and no batch rebuild reflected from the live table. The runner's
SQLite authorizer refuses the transaction statements at run time as well.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import visionset.kernel.adapters.revisions as revisions

_REVISIONS = Path(revisions.__file__).parent

_UNSAFE_SQL = re.compile(
    r"^\s*(BEGIN|COMMIT|ROLLBACK|END|RELEASE|SAVEPOINT|PRAGMA|VACUUM|ATTACH|DETACH)\b", re.I
)
_MARKERS = re.compile(r"_visionset_meta|alembic_version", re.I)
_SQL_CALLS = frozenset({"execute", "exec_driver_sql", "text"})


def _called(node: ast.Call) -> str:
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def _text(node: ast.AST) -> str:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""


def _violations(source: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [
                f"import {alias.name}"
                for alias in node.names
                if alias.name.split(".")[0] in {"visionset", "importlib"}
            ]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level or module.split(".")[0] in {"visionset", "importlib"}:
                found.append(f"import {'.' * node.level}{module}")
        elif getattr(node, "name", getattr(node, "id", None)) == "downgrade":
            found.append("downgrade")
        elif isinstance(node, ast.Attribute) and node.attr == "autocommit_block":
            found.append("autocommit_block")
        elif _MARKERS.search(_text(node)):
            found.append("marker table")
        if not isinstance(node, ast.Call):
            continue
        name = _called(node)
        if name in {"commit", "rollback", "begin", "begin_nested", "__import__"}:
            found.append(f"{name}()")
        elif name == "batch_alter_table" and not any(k.arg == "copy_from" for k in node.keywords):
            found.append("batch_alter_table without copy_from")
        elif name in _SQL_CALLS:
            for statement in filter(_UNSAFE_SQL.match, map(_text, node.args)):
                found.append(f"{name}({statement.split()[0].upper()})")
    return found


def test_no_packaged_revision_breaks_a_rule() -> None:
    sources = sorted(_REVISIONS.glob("*.py"))
    assert _REVISIONS / "__init__.py" in sources
    for path in sources:
        if path.name != "__init__.py":
            assert _violations(path.read_text(encoding="utf-8")) == [], path.name


_GOOD = """
import sqlalchemy as sa
from alembic import op

revision = "r2"
down_revision = "r1"


def upgrade() -> None:
    op.add_column("t", sa.Column("c", sa.Integer))
    op.execute("UPDATE t SET c = 0")
    with op.batch_alter_table("t", copy_from=sa.Table("t", sa.MetaData())) as batch:
        batch.drop_column("c")
"""

_BAD = {
    "import visionset.kernel.domain": "import visionset.kernel.domain",
    "from visionset.kernel.adapters import _tables": "import visionset.kernel.adapters",
    "from . import sibling": "import .",
    "import importlib": "import importlib",
    "__import__('visionset')": "__import__()",
    "def downgrade():\n    pass": "downgrade",
    "downgrade = None": "downgrade",
    "op.get_bind().commit()": "commit()",
    "op.get_bind().rollback()": "rollback()",
    "op.get_context().autocommit_block()": "autocommit_block",
    "op.batch_alter_table('t')": "batch_alter_table without copy_from",
    "op.execute('COMMIT')": "execute(COMMIT)",
    "op.execute('end')": "execute(END)",
    "op.execute(sa.text('RELEASE sp'))": "text(RELEASE)",
    "op.execute('PRAGMA foreign_keys = OFF')": "execute(PRAGMA)",
    "op.execute('VACUUM')": "execute(VACUUM)",
    "op.execute(\"ATTACH DATABASE 'x' AS y\")": "execute(ATTACH)",
    "op.execute('DETACH y')": "execute(DETACH)",
    "op.execute('UPDATE _visionset_meta SET format_version = 9')": "marker table",
    "op.execute('DELETE FROM alembic_version')": "marker table",
}


def test_a_well_behaved_revision_passes() -> None:
    assert _violations(_GOOD) == []


@pytest.mark.parametrize(("line", "expected"), _BAD.items(), ids=_BAD.keys())
def test_each_rule_flags_its_bad_sample(line: str, expected: str) -> None:
    assert expected in _violations(f"import sqlalchemy as sa\nfrom alembic import op\n{line}\n")
