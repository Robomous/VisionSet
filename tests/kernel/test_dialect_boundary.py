from __future__ import annotations

import inspect
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url

from visionset.kernel.adapters import _dialect
from visionset.kernel.adapters import sqlite_metadata_store as store_module
from visionset.kernel.adapters._dialect import SQLITE, Dialect, UnsupportedDialect, admit, require
from visionset.kernel.adapters.sqlite_metadata_store import SqliteMetadataStore


def test_sqlite_selects_the_transactional_file_backed_dialect() -> None:
    dialect = require(URL.create("sqlite", database="/nowhere/visionset.db"))
    assert dialect is SQLITE
    assert dialect.transactional_ddl is True
    assert dialect.file_backed is True


@pytest.mark.parametrize(
    ("url", "driver_module"),
    [
        ("postgresql+psycopg://u@h/db", "psycopg"),
        ("mysql+pymysql://u@h/db", "pymysql"),
        ("cockroachdb://u@h/db", "sqlalchemy_cockroachdb"),
    ],
)
def test_unsupported_engines_are_refused_before_any_io(
    url: str, driver_module: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sys.modules.pop(driver_module, None)

    class _Url:
        @staticmethod
        def create(*_args: object, **_kwargs: object) -> URL:
            return make_url(url)

    monkeypatch.setattr(store_module, "URL", _Url)
    with pytest.raises(UnsupportedDialect):
        SqliteMetadataStore(tmp_path / "workspace" / "visionset.db")
    assert driver_module not in sys.modules
    assert list(tmp_path.iterdir()) == []


def test_require_refuses_every_name_but_sqlite() -> None:
    for name in (
        "postgresql",
        "mysql",
        "mariadb",
        "oracle",
    ):
        with pytest.raises(UnsupportedDialect, match=name):
            require(make_url(f"{name}://u@h/db"))
            pytest.fail(f"{name!r} was accepted")


def test_a_dialect_without_transactional_ddl_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    lax = Dialect(name="sqlite", transactional_ddl=False, file_backed=True)
    with pytest.raises(UnsupportedDialect):
        admit(lax)
    monkeypatch.setitem(_dialect._SUPPORTED, "sqlite", lax)
    with pytest.raises(UnsupportedDialect):
        require(URL.create("sqlite", database="/nowhere/visionset.db"))


def test_constructor_signature_is_unchanged() -> None:
    params = inspect.signature(SqliteMetadataStore.__init__).parameters
    assert list(params) == ["self", "db_path", "busy_timeout_ms"]
    assert params["busy_timeout_ms"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["busy_timeout_ms"].default == 5000


def test_connection_posture_is_unchanged(tmp_path: Path) -> None:
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    try:
        with store.engine.connect() as conn:
            assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
            assert conn.execute(text("PRAGMA busy_timeout")).scalar() == 5000
        store.initialize()
        with store.engine.connect() as conn:
            assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
    finally:
        store.engine.dispose()
