"""SQLite-specific SQL and driver imports live in ``kernel/adapters`` and nowhere else.

The dialect boundary (``kernel/adapters/_dialect.py``) only means something if no
other package spells a SQLite function, pragma or catalog table itself.
"""

import ast
import re
from pathlib import Path

import visionset

SOURCE = Path(visionset.__file__).parent
ADAPTERS = SOURCE / "kernel" / "adapters"

_SQLITE_SQL = re.compile(
    r"json_extract|json_each|json_type|\bPRAGMA\b|sqlite_master|sqlite_sequence|"
    r"BEGIN IMMEDIATE|wal_checkpoint|VACUUM|COLLATE NOCASE",
    re.IGNORECASE,
)
_DRIVERS = frozenset({"sqlite3", "sqlalchemy", "alembic"})


def _outside_adapters() -> list[Path]:
    return [path for path in sorted(SOURCE.rglob("*.py")) if ADAPTERS not in path.parents]


def _docstrings(tree: ast.AST) -> set[int]:
    found: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                found.add(id(first.value))
    return found


def test_no_sqlite_sql_literal_is_spelled_outside_the_adapters() -> None:
    offenders = []
    for path in _outside_adapters():
        tree = ast.parse(path.read_text())
        docstrings = _docstrings(tree)
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in docstrings
                and _SQLITE_SQL.search(node.value)
            ):
                offenders.append(f"{path.relative_to(SOURCE)}:{node.lineno}")
    assert offenders == []


def test_no_database_driver_is_imported_outside_the_adapters() -> None:
    offenders = []
    for path in _outside_adapters():
        for node in ast.walk(ast.parse(path.read_text())):
            names = (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom) and node.level == 0
                else []
            )
            if any(name.split(".")[0] in _DRIVERS for name in names):
                offenders.append(f"{path.relative_to(SOURCE)}:{node.lineno}")
    assert offenders == []


def test_the_scan_sees_the_adapters_it_excludes() -> None:
    assert (ADAPTERS / "sqlite_metadata_store.py").is_file()
    assert any(_SQLITE_SQL.search(path.read_text()) for path in ADAPTERS.glob("*.py"))
