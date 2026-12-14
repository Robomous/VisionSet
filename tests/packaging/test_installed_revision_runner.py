"""The installed wheel runs Alembic revisions on a connection its caller owns (#1860).

The runner is imported from the venv with ``python -I`` in an empty directory, and the
test chain is written outside both the checkout and the venv: nothing it needs comes from
an ``alembic.ini``, an ``env.py``, the working directory or the repository.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tests.fixtures.revision_chain import FORMATS, write_chain
from tests.packaging._wheel import REPO_ROOT, clean_env, interpreter, wheel_path

from visionset.kernel.adapters import revisions

wheel_path()

PROBE = """
import json, sys
from importlib.metadata import distribution
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from visionset.kernel.adapters import revision_runner as runner
from visionset.kernel.adapters._tables import MetaRow

chain_dir, db, formats = Path(sys.argv[1]), Path(sys.argv[2]), json.loads(sys.argv[3])
engine = create_engine(f"sqlite:///{db}")
with engine.begin() as connection:
    MetaRow.__table__.create(connection)
    connection.execute(text("INSERT INTO _visionset_meta VALUES (1, 7)"))


def markers(connection):
    names = inspect(connection).get_table_names()
    revision = (
        connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        if "alembic_version" in names
        else None
    )
    stamp = connection.execute(text("SELECT format_version FROM _visionset_meta")).scalar_one()
    return [revision, stamp, "widget" in names]


def committed():
    with engine.connect() as connection:
        return markers(connection)


chain = runner.RevisionChain(chain_dir, formats)
report = {"runner": runner.__file__, "packaged": str(runner.packaged_chain().directory)}
fresh = create_engine(f"sqlite:///{db.with_name('packaged.db')}")
with fresh.connect() as connection:
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    report["packaged_head"] = runner.upgrade(connection, runner.packaged_chain())
    report["packaged_markers"] = markers(connection)[:2]
    connection.rollback()
fresh.dispose()
with engine.connect() as connection:
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    report["head"] = runner.upgrade(connection, chain)
    report["inside"] = markers(connection)
    report["still_in_transaction"] = connection.in_transaction()
    report["before_commit"] = committed()
    connection.rollback()
report["after_rollback"] = committed()

with engine.connect() as connection:
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    runner.upgrade(connection, chain)
    connection.commit()
report["after_commit"] = committed()
report["entry_points"] = [ep.value for ep in distribution("visionset").entry_points]
print(json.dumps(report))
"""


def test_the_installed_runner_applies_a_test_chain_on_an_injected_connection(
    installed: Path, foreign_cwd: Path, tmp_path: Path
) -> None:
    chain = write_chain(tmp_path / "chain")
    result = subprocess.run(
        [
            str(interpreter(installed)),
            "-I",
            "-c",
            PROBE,
            str(chain),
            str(tmp_path / "test.db"),
            json.dumps(FORMATS),
        ],
        cwd=foreign_cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)

    runner = Path(report["runner"]).resolve()
    assert runner.is_relative_to(installed.resolve())
    assert not runner.is_relative_to(REPO_ROOT)
    assert Path(report["packaged"]).resolve() == runner.parent / "revisions"

    assert report["head"] == "t2"
    assert report["inside"] == ["t2", FORMATS["t2"], True]
    assert report["still_in_transaction"] is True
    assert report["before_commit"] == [None, 7, False]
    assert report["after_rollback"] == [None, 7, False]
    head, head_format = revisions.FORMATS[-1]
    assert report["packaged_head"] == head
    assert report["packaged_markers"] == [head, head_format]
    assert report["after_commit"] == ["t2", FORMATS["t2"], True]
    assert not [value for value in report["entry_points"] if "alembic" in value]
    assert list(foreign_cwd.iterdir()) == []
