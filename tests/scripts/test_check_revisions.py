"""``scripts/check_revisions.py`` fails on each rule it states, on real revision directories.

Each case copies the real chain into a directory of its own and breaks it one way - a
second head, a missing ancestor, an edited released revision, a table nobody declared - so
the packaged chain is never touched. The real chain and its manifest must pass.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Column, Index, Integer, MetaData, String, Table

from scripts import check_revisions as cr
from visionset.kernel.adapters.migrations import MIGRATIONS

BASELINE = "ac4271da53b3"
LEGACY_LAST = MIGRATIONS[-1].version

_NOOP = """
revision = "{id}"
down_revision = {down}


def upgrade() -> None:
    pass
"""

_DDL = """
from alembic import op

revision = "{id}"
down_revision = "{down}"


def upgrade() -> None:
    op.execute({sql!r})
"""


@pytest.fixture
def chain(tmp_path: Path) -> Path:
    directory = tmp_path / "revisions"
    directory.mkdir()
    for source in cr.REVISIONS_DIR.glob("*.py"):
        if source.name != "__init__.py":
            shutil.copy(source, directory / source.name)
    return directory


def _add(directory: Path, revision: str, down: str | None, body: str = _NOOP) -> Path:
    path = directory / f"{revision}_step.py"
    text = body.format(id=revision, down=repr(down) if body is _NOOP else down, sql="")
    path.write_text(text, encoding="utf-8")
    return path


def _add_sql(directory: Path, revision: str, down: str, sql: str) -> None:
    (directory / f"{revision}_sql.py").write_text(
        _DDL.format(id=revision, down=down, sql=sql), encoding="utf-8"
    )


def _formats(directory: Path) -> list[tuple[str, int]]:
    revisions, _ = cr.read_revisions(directory)
    if cr.check_history(revisions):
        return []
    return [(i, LEGACY_LAST + 1 + n) for n, i in enumerate(cr.chain_order(revisions))]


def _run(directory: Path, manifest: dict[str, Any] | None = None) -> list[str]:
    released = cr.load_manifest(cr.MANIFEST_PATH) if manifest is None else manifest
    return cr.check_all(directory, released, _formats(directory), LEGACY_LAST)


def test_the_real_chain_and_its_manifest_pass() -> None:
    assert (
        cr.check_all(cr.REVISIONS_DIR, cr.load_manifest(cr.MANIFEST_PATH), cr.FORMATS, LEGACY_LAST)
        == []
    )
    assert cr.main([]) == 0


def test_the_baseline_is_recorded_in_the_manifest() -> None:
    assert BASELINE in cr.load_manifest(cr.MANIFEST_PATH)["revisions"]


def test_a_linear_extension_passes(chain: Path) -> None:
    _add(chain, "aaaa00000001", BASELINE)
    _add(chain, "aaaa00000002", "aaaa00000001")
    assert _run(chain) == []


def test_two_heads_fail_and_reparenting_the_second_resolves_them(chain: Path) -> None:
    _add(chain, "aaaa00000001", BASELINE)
    second = _add(chain, "bbbb00000001", BASELINE)
    problems = cr.check_history(cr.read_revisions(chain)[0])
    assert len(problems) == 1
    assert "2 heads: aaaa00000001 (aaaa00000001_step.py), bbbb00000001" in problems[0]
    assert "re-parent" in problems[0]
    assert "heads" in _run(chain)[0]

    second.write_text(_NOOP.format(id="bbbb00000001", down=repr("aaaa00000001")), encoding="utf-8")
    assert _run(chain) == []


def test_a_merge_revision_is_refused_because_the_chain_is_linear(chain: Path) -> None:
    _add(chain, "aaaa00000001", BASELINE)
    _add(chain, "bbbb00000001", BASELINE)
    (chain / "cccc00000001_merge.py").write_text(
        _NOOP.format(id="cccc00000001", down='("aaaa00000001", "bbbb00000001")'), encoding="utf-8"
    )
    problems = _run(chain)
    assert any("merges ['aaaa00000001', 'bbbb00000001']" in p and "linear" in p for p in problems)


def test_a_missing_ancestor_fails(chain: Path) -> None:
    _add(chain, "aaaa00000001", "deadbeef0000")
    problems = _run(chain)
    assert any(
        "aaaa00000001_step.py" in p and "deadbeef0000" in p and "missing ancestor" in p
        for p in problems
    )
    assert problems[-1].endswith("not evaluated: the history is broken")


def test_removing_a_parent_leaves_a_missing_ancestor(chain: Path) -> None:
    _add(chain, "aaaa00000001", BASELINE)
    (chain / f"{BASELINE}_baseline.py").unlink()
    assert any("missing ancestor" in p for p in _run(chain, {"revisions": {}}))


def test_a_revision_declared_twice_fails(chain: Path) -> None:
    _add(chain, "aaaa00000001", BASELINE)
    (chain / "again.py").write_text(_NOOP.format(id="aaaa00000001", down=repr(BASELINE)), "utf-8")
    assert any("declared by both" in p for p in _run(chain))


def test_a_cycle_fails(chain: Path) -> None:
    _add(chain, "aaaa00000001", "aaaa00000002")
    _add(chain, "aaaa00000002", "aaaa00000001")
    assert _run(chain, {"revisions": {}})


def test_an_unreadable_revision_is_named(chain: Path) -> None:
    (chain / "broken.py").write_text("revision = compute()\n", encoding="utf-8")
    assert any(p.startswith("broken.py: cannot read") for p in _run(chain))


def test_editing_a_released_revision_fails(chain: Path) -> None:
    baseline = chain / f"{BASELINE}_baseline.py"
    baseline.write_text(
        baseline.read_text(encoding="utf-8").replace("workspace (", "workspace_x ("), "utf-8"
    )
    problems = _run(chain)
    assert any(f"released revision {BASELINE}" in p and "was edited" in p for p in problems)


def test_whitespace_noise_in_a_released_revision_is_not_an_edit(chain: Path) -> None:
    baseline = chain / f"{BASELINE}_baseline.py"
    text = baseline.read_text(encoding="utf-8")
    baseline.write_text(text.replace("\n", "   \r\n") + "\n\n", encoding="utf-8")
    assert _run(chain) == []


def test_an_indentation_change_in_a_released_revision_is_an_edit(chain: Path) -> None:
    baseline = chain / f"{BASELINE}_baseline.py"
    baseline.write_text(
        baseline.read_text(encoding="utf-8").replace("    op.execute(", "  op.execute(", 1),
        encoding="utf-8",
    )
    assert any("was edited" in p for p in _run(chain))


def test_removing_a_released_revision_fails(chain: Path) -> None:
    (chain / f"{BASELINE}_baseline.py").unlink()
    assert any(f"released revision {BASELINE}" in p and "was removed" in p for p in _run(chain))


def test_renaming_a_released_revision_fails(chain: Path) -> None:
    (chain / f"{BASELINE}_baseline.py").rename(chain / f"{BASELINE}_renamed.py")
    assert any("was renamed" in p for p in _run(chain))


def test_a_revision_recorded_after_it_merged_is_frozen_from_then_on(
    chain: Path, tmp_path: Path
) -> None:
    manifest = tmp_path / "released.json"
    manifest.write_text(cr.MANIFEST_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    step = _add(chain, "aaaa00000001", BASELINE)
    assert cr.record(chain, manifest, ["aaaa00000001"]) == []
    assert cr.record(chain, manifest, ["aaaa00000001"]) == []
    entries = json.loads(manifest.read_text(encoding="utf-8"))["revisions"]
    assert list(entries) == [BASELINE, "aaaa00000001"]

    step.write_text(step.read_text(encoding="utf-8") + "\nEXTRA = 1\n", encoding="utf-8")
    assert any("was edited" in p for p in _run(chain, cr.load_manifest(manifest)))
    problems = cr.record(chain, manifest, ["aaaa00000001"])
    assert problems and "append-only" in problems[0]
    assert cr.record(chain, manifest, ["nope"]) == ["no revision nope to record"]


def test_a_rewritten_or_removed_manifest_entry_fails_against_an_earlier_one() -> None:
    old = cr.load_manifest(cr.MANIFEST_PATH)
    assert cr.check_manifest_append_only(old, old) == []
    rewritten = {"revisions": {BASELINE: {"file": "x.py", "sha256": "0"}}}
    assert "was rewritten" in cr.check_manifest_append_only(old, rewritten)[0]
    assert "was removed" in cr.check_manifest_append_only(old, {"revisions": {}})[0]
    assert cr.check_manifest_append_only({"revisions": {}}, old) == []


def test_against_reads_the_manifest_from_a_git_revision(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    manifest = tmp_path / "scripts" / "released_revisions.json"
    manifest.parent.mkdir()
    (tmp_path / "keep").write_text("x", encoding="utf-8")
    git("add", "keep")
    git("commit", "-qm", "before the manifest")
    assert cr.manifest_at("HEAD", manifest, tmp_path) == {"revisions": {}}
    manifest.write_text(cr.MANIFEST_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    git("add", "scripts")
    git("commit", "-qm", "manifest")
    assert BASELINE in cr.manifest_at("HEAD", manifest, tmp_path)["revisions"]
    with pytest.raises(SystemExit, match="cannot read nonsense"):
        cr.manifest_at("nonsense", manifest, tmp_path)


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        ([("a", 41), ("b", 42)], []),
        ([("a", 41), ("b", 43)], ["revision b maps to format 43"]),
        ([("a", 40), ("b", 41)], ["revision a maps to format 40"]),
        ([("a", 41), ("a", 42)], ["names a revision twice"]),
        ([("a", 41)], ["disagree"]),
        ([("a", 41), ("b", 42), ("c", 43)], ["disagree"]),
        ([("b", 41), ("a", 42)], ["not in chain order"]),
    ],
)
def test_the_format_mapping_is_total_contiguous_and_above_the_legacy_chain(
    table: list[tuple[str, int]], expected: list[str]
) -> None:
    problems = cr.check_formats(["a", "b"], table, 40)
    assert len(problems) >= len(expected)
    for text in expected:
        assert any(text in p for p in problems)


def test_a_table_the_declared_schema_lacks_is_drift(chain: Path) -> None:
    _add_sql(chain, "aaaa00000001", BASELINE, "CREATE TABLE stray (id INTEGER NOT NULL)")
    problems = _run(chain)
    assert any("(autogenerate)" in p and "remove_table" in p and "stray" in p for p in problems)
    assert any(
        "(stored DDL)" in p and "table stray: only the chain builds it" in p for p in problems
    )


def test_a_column_the_declared_schema_lacks_is_drift(chain: Path) -> None:
    _add_sql(chain, "aaaa00000001", BASELINE, "ALTER TABLE workspace ADD COLUMN extra VARCHAR")
    problems = _run(chain)
    assert any("(autogenerate)" in p and "extra" in p for p in problems)
    assert any("table workspace: chain" in p for p in problems)


def test_an_index_the_declared_schema_lacks_is_drift(chain: Path) -> None:
    _add_sql(chain, "aaaa00000001", BASELINE, "CREATE INDEX ix_stray ON workspace (name)")
    assert any("index ix_stray" in p for p in _run(chain))


def test_a_declared_table_the_chain_never_builds_is_drift(chain: Path) -> None:
    declared = MetaData()
    for table in cr.Base.metadata.tables.values():
        table.to_metadata(declared)
    Table("promised", declared, Column("id", Integer, primary_key=True))
    revisions, _ = cr.read_revisions(chain)
    problems = cr.check_drift(chain, revisions, declared)
    assert any("remove_table" not in p and "promised" in p for p in problems)
    assert any("table promised: the chain does not build it" in p for p in problems)


def test_a_chain_that_cannot_build_an_empty_file_is_reported(chain: Path) -> None:
    _add_sql(chain, "aaaa00000001", BASELINE, "CREATE TABLE workspace (id INTEGER)")
    assert any("does not upgrade an empty file" in p for p in _run(chain))


def _widget(*, declared_extra: list[Any] | None = None) -> MetaData:
    metadata = MetaData()
    cr.Base.metadata.tables["_visionset_meta"].to_metadata(metadata)
    Table(
        "widget",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("name", String, nullable=False),
        *(declared_extra or []),
    )
    return metadata


_TABLE = "CREATE TABLE widget (id INTEGER NOT NULL, name VARCHAR NOT NULL{extra}, PRIMARY KEY (id))"

#: Per gap: the SQL the chain runs for ``widget``, and the declared metadata that omits it.
_GAPS: dict[str, tuple[str, MetaData]] = {
    "expression index": (
        _TABLE.format(extra="") + ";CREATE INDEX ix_w ON widget (lower(name))",
        _widget(),
    ),
    "partial index predicate": (
        _TABLE.format(extra="") + ";CREATE INDEX ix_w ON widget (name) WHERE id > 1",
        _widget(declared_extra=[Index("ix_w", "name")]),
    ),
    "CHECK constraint": (_TABLE.format(extra=", CHECK (id > 0)"), _widget()),
    "unnamed constraint": (_TABLE.format(extra=", UNIQUE (name)"), _widget()),
    "type spelling": (
        _TABLE.format(extra="").replace("name VARCHAR", "name VARCHAR(30)"),
        _widget(),
    ),
}


def test_every_reflection_gap_is_named_and_held_by_a_case() -> None:
    assert set(_GAPS) == set(cr.REFLECTION_GAPS)


@pytest.mark.parametrize("gap", _GAPS)
def test_the_stored_text_catches_what_reflection_cannot_see(gap: str, tmp_path: Path) -> None:
    sql, declared = _GAPS[gap]
    directory = tmp_path / "chain"
    directory.mkdir()
    script = "from alembic import op\nrevision = 'w1'\ndown_revision = None\n\n\n"
    script += "def upgrade() -> None:\n"
    for statement in sql.split(";"):
        script += f"    op.execute({statement!r})\n"
    (directory / "w1_widget.py").write_text(script, encoding="utf-8")
    revisions, _ = cr.read_revisions(directory)
    built, expected = tmp_path / "built.db", tmp_path / "declared.db"
    cr._build(directory, built, revisions)
    cr._declare(declared, expected)
    assert cr.compare_reflected(built, declared) == [], f"reflection now sees {gap}"
    assert cr.compare_ddl(built, expected), f"{gap} slipped through"
    assert cr.check_drift(directory, revisions, declared)


def test_a_server_default_is_not_a_gap_both_layers_see_it(tmp_path: Path) -> None:
    directory = tmp_path / "chain"
    directory.mkdir()
    sql = _TABLE.format(extra="").replace(
        "name VARCHAR NOT NULL", "name VARCHAR NOT NULL DEFAULT 'x'"
    )
    (directory / "w1_widget.py").write_text(
        f"from alembic import op\nrevision = 'w1'\ndown_revision = None\n\n\n"
        f"def upgrade() -> None:\n    op.execute({sql!r})\n",
        encoding="utf-8",
    )
    revisions, _ = cr.read_revisions(directory)
    built, expected = tmp_path / "built.db", tmp_path / "declared.db"
    cr._build(directory, built, revisions)
    cr._declare(_widget(), expected)
    assert cr.compare_ddl(built, expected)
    assert cr.compare_reflected(built, _widget())
