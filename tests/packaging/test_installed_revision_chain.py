"""The installed wheel upgrades an empty file along its packaged chain (#1866).

The same rules ``scripts/check_revisions.py`` holds on the checkout are held on the bytes a
user installs: the packaged revision files hash to the released manifest, the chain builds
the schema ``_tables`` declares, and the markers name the head and its format.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tests.packaging._wheel import clean_env, interpreter, wheel_path

from scripts import check_revisions as cr
from visionset.kernel.adapters import revisions

wheel_path()

PROBE = """
import json, sys
from importlib.resources import files
from pathlib import Path

from sqlalchemy import create_engine

from visionset.kernel.adapters import revision_runner as runner

db = Path(sys.argv[1])
engine = create_engine(f"sqlite:///{db}")
with engine.connect() as connection:
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    head = runner.upgrade(connection, runner.packaged_chain())
    connection.commit()
with engine.connect() as connection:
    markers = [
        connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars().all(),
        connection.exec_driver_sql("SELECT format_version FROM _visionset_meta").scalars().all(),
    ]
for item in files("visionset.kernel.adapters.revisions").iterdir():
    if item.name.endswith(".py") and item.name != "__init__.py":
        Path(sys.argv[2], item.name).write_text(item.read_text(encoding="utf-8"), encoding="utf-8")
print(json.dumps({"head": head, "markers": markers}))
"""


def test_the_installed_chain_is_the_released_chain_and_builds_the_declared_schema(
    installed: Path, foreign_cwd: Path, tmp_path: Path
) -> None:
    database = tmp_path / "packaged.db"
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    result = subprocess.run(
        [str(interpreter(installed)), "-I", "-c", PROBE, str(database), str(shipped)],
        cwd=foreign_cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)

    head, head_format = revisions.FORMATS[-1]
    assert report["head"] == head
    assert report["markers"] == [[head], [head_format]]

    found, problems = cr.read_revisions(shipped)
    assert problems == []
    assert cr.check_history(found) == []
    assert cr.check_released(shipped, found, cr.load_manifest(cr.MANIFEST_PATH)) == []
    assert cr.chain_order(found) == [name for name, _ in revisions.FORMATS]

    declared = tmp_path / "declared.db"
    cr._declare(cr.Base.metadata, declared)
    assert cr.compare_ddl(database, declared) == []
    assert cr.compare_reflected(database, cr.Base.metadata) == []
    assert list(foreign_cwd.iterdir()) == []
