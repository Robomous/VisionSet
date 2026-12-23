"""SQLite-specific SQL and driver imports live in ``kernel/adapters`` and nowhere else.

The dialect boundary (``kernel/adapters/_dialect.py``) only means something if no
other package spells a SQLite function, pragma or catalog table itself. Three
SQLite-shaped names do leak out today; they are pinned in ``KNOWN_LEAKS`` so a
new one fails here, and removing one fails here until the entry goes too.
"""

import ast
import re
from functools import cache
from pathlib import Path

import visionset

SOURCE = Path(visionset.__file__).parent
ADAPTERS = SOURCE / "kernel" / "adapters"

_SQLITE_SQL = re.compile(
    r"\bjson_(?:extract|each|type)\s*\(|\bPRAGMA\s+\w|\bsqlite_(?:master|sequence)\b"
    r"|\bBEGIN IMMEDIATE\b|\bwal_checkpoint\b|\bVACUUM\b|\bCOLLATE NOCASE\b"
)
_DRIVERS = frozenset({"sqlite3", "sqlalchemy", "alembic"})

#: Name -> the reason it is a SQLite fact, and the files outside the adapters that use it.
KNOWN_LEAKS: dict[str, tuple[str, frozenset[str]]] = {
    "DB_SIDECAR_FILENAMES": (
        "the WAL and shared-memory files; deleted by the workspace service",
        frozenset(
            {
                "kernel/domain/layout.py",
                "kernel/services/workspace_service.py",
            }
        ),
    ),
    "DATABASE_OK": (
        "what PRAGMA integrity_check answers for a sound database",
        frozenset(
            {
                "kernel/domain/backup.py",
                "kernel/domain/__init__.py",
                "kernel/services/backup_service.py",
            }
        ),
    ),
    "SqliteProgressReporter": (
        "the concrete adapter, imported by the job and inference layers",
        frozenset(
            {
                "jobs/_worker.py",
                "jobs/prelabel.py",
                "inference/prelabel_run.py",
                "inference/sequence_run.py",
                "inference/tracking_run.py",
            }
        ),
    ),
}
#: A bare ``"ok"`` compared against, which is DATABASE_OK spelled as a literal.
LITERAL_OK_LEAKS = frozenset({"cli/workspaces.py"})


def _outside_adapters() -> list[Path]:
    return [path for path in sorted(SOURCE.rglob("*.py")) if ADAPTERS not in path.parents]


@cache
def _parsed() -> tuple[tuple[Path, ast.Module], ...]:
    return tuple((path, ast.parse(path.read_text())) for path in _outside_adapters())


def _relative(path: Path) -> str:
    return path.relative_to(SOURCE).as_posix()


def _prose(tree: ast.AST) -> set[int]:
    """Constants that describe or report rather than run: docstrings, descriptions, messages."""
    found: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                found.add(id(first.value))
        elif isinstance(node, ast.Raise):
            found.update(id(n) for n in ast.walk(node) if isinstance(n, ast.Constant))
        elif isinstance(node, ast.keyword) and node.arg == "description":
            found.update(id(n) for n in ast.walk(node.value) if isinstance(n, ast.Constant))
    return found


def test_the_scan_covers_the_package_and_sees_what_it_excludes() -> None:
    scanned = {_relative(path) for path in _outside_adapters()}
    assert len(scanned) > 100
    assert {"cli/workspaces.py", "kernel/services/workspace_service.py"} <= scanned
    assert not any(name.startswith("kernel/adapters/") for name in scanned)
    assert any(_SQLITE_SQL.search(path.read_text()) for path in ADAPTERS.glob("*.py"))


def test_no_sqlite_sql_literal_is_spelled_outside_the_adapters() -> None:
    offenders = []
    for path, tree in _parsed():
        prose = _prose(tree)
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in prose
                and _SQLITE_SQL.search(node.value)
            ):
                offenders.append(f"{_relative(path)}:{node.lineno}")
    assert offenders == []


def test_the_sql_pattern_means_sql_and_not_the_words() -> None:
    assert _SQLITE_SQL.search("SELECT json_extract(a, '$.b') FROM t")
    assert _SQLITE_SQL.search("PRAGMA journal_mode = WAL")
    assert not _SQLITE_SQL.search("a vacuum cleaner and a pragmatic choice")
    assert not _SQLITE_SQL.search("the json_extract of a thing")


def test_no_database_driver_is_imported_outside_the_adapters() -> None:
    offenders = []
    for path, tree in _parsed():
        for node in ast.walk(tree):
            names = (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom) and node.level == 0
                else []
            )
            if any(name.split(".")[0] in _DRIVERS for name in names):
                offenders.append(f"{_relative(path)}:{node.lineno}")
    assert offenders == []


def _named_in(tree: ast.AST) -> set[str]:
    found = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            found.update(alias.name for alias in node.names)
    return found


def test_the_sqlite_names_that_leak_are_exactly_the_known_ones() -> None:
    seen: dict[str, set[str]] = {name: set() for name in KNOWN_LEAKS}
    literal: set[str] = set()
    for path, tree in _parsed():
        for name in _named_in(tree) & KNOWN_LEAKS.keys():
            seen[name].add(_relative(path))
        if any(
            isinstance(node, ast.Compare)
            and any(isinstance(c, ast.Constant) and c.value == "ok" for c in node.comparators)
            for node in ast.walk(tree)
        ):
            literal.add(_relative(path))
    assert seen == {name: set(files) for name, (_, files) in KNOWN_LEAKS.items()}
    assert literal == LITERAL_OK_LEAKS
