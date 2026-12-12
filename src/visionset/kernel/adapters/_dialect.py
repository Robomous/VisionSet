"""The persistence dialect boundary: which database engine a workspace may run on.

Selected from the URL string alone, before any driver import or filesystem I/O.
SQLite is the only supported engine; docs/content/persistence.md lists what a
second engine would have to provide.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from sqlalchemy.engine import URL


class UnsupportedDialect(NotImplementedError):
    """A workspace database URL names an engine VisionSet does not run on."""


@dataclass(frozen=True, slots=True)
class Dialect:
    name: str
    transactional_ddl: bool
    file_backed: bool


SQLITE: Final = Dialect(name="sqlite", transactional_ddl=True, file_backed=True)

_SUPPORTED: Final[dict[str, Dialect]] = {SQLITE.name: SQLITE}

_REFUSED: Final[dict[str, str]] = {
    "postgresql": "no driver is shipped and the workspace file lifecycle has no server equivalent",
    "mysql": "DDL is not transactional, so an interrupted upgrade cannot roll back",
    "mariadb": "DDL is not transactional, so an interrupted upgrade cannot roll back",
}


def admit(dialect: Dialect) -> Dialect:
    if not dialect.transactional_ddl:
        raise UnsupportedDialect(
            f"{dialect.name}: DDL is not transactional, so an interrupted upgrade cannot roll back"
        )
    return dialect


def require(url: URL) -> Dialect:
    backend = url.get_backend_name()
    dialect = _SUPPORTED.get(backend)
    if dialect is None:
        reason = _REFUSED.get(backend, "not a supported workspace database engine")
        raise UnsupportedDialect(f"{backend}: {reason}")
    return admit(dialect)
