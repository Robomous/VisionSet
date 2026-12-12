"""A packaged revision pins its own schema: it imports nothing of VisionSet and has no downgrade.

The next change to ``_tables``, the mappers or the domain must not change what an old
revision does, and there is no downgrade to run.
"""

from __future__ import annotations

import ast
from pathlib import Path

import visionset.kernel.adapters.revisions as revisions

_REVISIONS = Path(revisions.__file__).parent


def _violations(source: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names if alias.name.split(".")[0] == "visionset"]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level or module.split(".")[0] == "visionset":
                found.append("." * node.level + module)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == "downgrade":
            found.append("def downgrade")
    return found


def test_no_packaged_revision_imports_visionset_or_defines_a_downgrade() -> None:
    sources = sorted(_REVISIONS.glob("*.py"))
    assert _REVISIONS / "__init__.py" in sources
    for path in sources:
        if path.name != "__init__.py":
            assert _violations(path.read_text(encoding="utf-8")) == [], path.name


def test_the_check_names_what_a_revision_may_not_reach() -> None:
    source = """
import sqlalchemy as sa
from alembic import op
import visionset.kernel.domain
from visionset.kernel.adapters._tables import Base
from visionset.kernel.adapters import _mappers
from . import sibling


def upgrade() -> None:
    op.add_column("t", sa.Column("c", sa.Integer))


def downgrade() -> None:
    pass
"""
    assert _violations(source) == [
        "visionset.kernel.domain",
        "visionset.kernel.adapters._tables",
        "visionset.kernel.adapters",
        ".",
        "def downgrade",
    ]
