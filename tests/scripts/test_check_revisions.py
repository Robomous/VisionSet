"""``scripts/check_revisions.py`` fails on each rule it states, on real revision directories.

Each case copies the real chain into a directory of its own and breaks it one way - a
second head, a missing ancestor, an edited released revision, a table nobody declared - so
the packaged chain is never touched. The real chain and its manifest must pass.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Column, Index, Integer, MetaData, String, Table

from scripts import check_revisions as cr
from visionset.kernel.adapters.migrations import MIGRATIONS

BASELINE = "ac4271da53b3"
#: The packaged chain's newest revision: what a new revision in these cases extends.
HEAD = cr.FORMATS[-1][0]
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


def _recorded(directory: Path) -> dict[str, Any]:
    manifest = cr.load_manifest(cr.MANIFEST_PATH)
    for revision in cr.read_revisions(directory)[0]:
        entry = {"file": revision.file, "sha256": cr.digest(revision.text)}
        manifest["revisions"].setdefault(revision.id, entry)
    return manifest


def _run(directory: Path, manifest: dict[str, Any] | None = None) -> list[str]:
    released = _recorded(directory) if manifest is None else manifest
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
    _add(chain, "aaaa00000001", HEAD)
    _add(chain, "aaaa00000002", "aaaa00000001")
    assert _run(chain) == []


def test_two_heads_fail_and_reparenting_the_second_resolves_them(chain: Path) -> None:
    _add(chain, "aaaa00000001", HEAD)
    second = _add(chain, "bbbb00000001", HEAD)
    problems = cr.check_history(cr.read_revisions(chain)[0])
    assert len(problems) == 1
    assert "2 heads: aaaa00000001 (aaaa00000001_step.py), bbbb00000001" in problems[0]
    assert "re-parent" in problems[0]
    assert "heads" in _run(chain)[0]

    second.write_text(_NOOP.format(id="bbbb00000001", down=repr("aaaa00000001")), encoding="utf-8")
    assert _run(chain) == []


def test_a_merge_revision_is_refused_because_the_chain_is_linear(chain: Path) -> None:
    _add(chain, "aaaa00000001", HEAD)
    _add(chain, "bbbb00000001", HEAD)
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
    _add(chain, "aaaa00000001", HEAD)
    (chain / "again.py").write_text(_NOOP.format(id="aaaa00000001", down=repr(HEAD)), "utf-8")
    assert any("declared by both" in p for p in _run(chain))


def test_a_cycle_fails(chain: Path) -> None:
    _add(chain, "aaaa00000001", "aaaa00000002")
    _add(chain, "aaaa00000002", "aaaa00000001")
    assert "the revisions contain a cycle" in _run(chain)


def test_a_second_root_fails(chain: Path) -> None:
    _add(chain, "bbbb00000001", None)
    problems = _run(chain)
    assert any(f"2 roots with no down_revision: {BASELINE}, bbbb00000001" in p for p in problems)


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
    step = _add(chain, "aaaa00000001", HEAD)
    assert cr.record(chain, manifest, ["aaaa00000001"]) == []
    assert cr.record(chain, manifest, ["aaaa00000001"]) == []
    entries = json.loads(manifest.read_text(encoding="utf-8"))["revisions"]
    assert list(entries) == [*cr.load_manifest(cr.MANIFEST_PATH)["revisions"], "aaaa00000001"]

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


class _Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.revisions = root / "revisions"
        self.manifest = root / "scripts" / "released_revisions.json"
        self.manifest.parent.mkdir()
        self.revisions.mkdir()

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def at(self, rev: str) -> dict[str, Any]:
        return cr.manifest_at(rev, self.manifest, self.revisions, self.root)


@pytest.fixture
def repo(tmp_path: Path) -> _Repo:
    return _Repo(tmp_path / "repo")


def test_a_base_before_the_chain_records_nothing(repo: _Repo) -> None:
    (repo.root / "keep").write_text("x", encoding="utf-8")
    repo.commit("before the chain")
    assert repo.at("HEAD") == {"revisions": {}}
    with pytest.raises(SystemExit, match="cannot read nonsense"):
        repo.at("nonsense")


def test_a_base_with_revisions_and_no_manifest_is_held_to_those_revisions(
    repo: _Repo, chain: Path
) -> None:
    for source in chain.glob("*.py"):
        shutil.copy(source, repo.revisions)
    (repo.revisions / "__init__.py").write_text("", encoding="utf-8")
    repo.commit("revisions, no manifest")
    assert repo.at("HEAD")["revisions"] == cr.load_manifest(cr.MANIFEST_PATH)["revisions"]
    assert cr.check_manifest_append_only(repo.at("HEAD"), {"revisions": {}}) != []


def test_a_base_with_a_manifest_reads_that_manifest(repo: _Repo) -> None:
    repo.manifest.write_text(cr.MANIFEST_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    repo.commit("manifest")
    assert BASELINE in repo.at("HEAD")["revisions"]


def test_main_against_fails_on_a_rewritten_entry_and_passes_on_an_append(
    repo: _Repo, chain: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for source in chain.glob("*.py"):
        shutil.copy(source, repo.revisions)
    shutil.copy(cr.MANIFEST_PATH, repo.manifest)
    repo.commit("base")
    for name, value in (
        ("REPO_ROOT", repo.root),
        ("REVISIONS_DIR", repo.revisions),
        ("MANIFEST_PATH", repo.manifest),
    ):
        monkeypatch.setattr(cr, name, value)
    assert cr.main(["--against", "HEAD"]) == 0

    baseline = repo.revisions / f"{BASELINE}_baseline.py"
    baseline.write_text(baseline.read_text(encoding="utf-8") + "# edited\n", encoding="utf-8")
    rewritten = json.loads(repo.manifest.read_text(encoding="utf-8"))
    rewritten["revisions"][BASELINE]["sha256"] = cr.digest(baseline.read_text(encoding="utf-8"))
    repo.manifest.write_text(json.dumps(rewritten), encoding="utf-8")
    assert cr.main([]) == 0
    capsys.readouterr()
    assert cr.main(["--against", "HEAD"]) == 1
    assert f"manifest entry {BASELINE} was rewritten" in capsys.readouterr().err


def test_main_exits_nonzero_on_a_failing_chain_and_zero_on_a_passing_one(
    chain: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cr, "REVISIONS_DIR", chain)
    assert cr.main([]) == 0
    _add(chain, "aaaa00000001", HEAD)
    assert cr.main([]) == 1
    assert "aaaa00000001 (aaaa00000001_step.py) has no manifest entry" in capsys.readouterr().err


def test_the_format_rule_runs_through_check_all_and_main(
    chain: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    problems = cr.check_all(chain, _recorded(chain), [(BASELINE, 99), *cr.FORMATS[1:]], LEGACY_LAST)
    assert problems == [
        f"revision {BASELINE} maps to format 99; the table starts one above the legacy "
        f"chain's last ({LEGACY_LAST}) and rises by one, so {LEGACY_LAST + 1}"
    ]
    monkeypatch.setattr(cr, "REVISIONS_DIR", chain)
    monkeypatch.setattr(cr, "FORMATS", ((BASELINE, LEGACY_LAST + 2),))
    assert cr.main([]) == 1


def test_an_unrecorded_revision_fails_a_recorded_one_passes_and_an_edit_after_fails(
    chain: Path, tmp_path: Path
) -> None:
    manifest = tmp_path / "released.json"
    shutil.copy(cr.MANIFEST_PATH, manifest)
    step = _add(chain, "aaaa00000001", HEAD)
    unrecorded = _run(chain, cr.load_manifest(manifest))
    assert len(unrecorded) == 1
    assert "aaaa00000001 (aaaa00000001_step.py) has no manifest entry" in unrecorded[0]
    assert "--record aaaa00000001" in unrecorded[0]

    assert cr.record(chain, manifest, ["aaaa00000001"]) == []
    assert _run(chain, cr.load_manifest(manifest)) == []

    step.write_text(step.read_text(encoding="utf-8") + "\nEXTRA = 1\n", encoding="utf-8")
    assert any("was edited" in p for p in _run(chain, cr.load_manifest(manifest)))


def test_a_revision_that_sorts_before_the_baseline_keeps_the_chain_order(chain: Path) -> None:
    _add(chain, "00000000000a", HEAD)
    found, _ = cr.read_revisions(chain)
    packaged = [revision for revision, _ in cr.FORMATS]
    assert [r.id for r in found][0] == "00000000000a"
    assert cr.chain_order(found) == [*packaged, "00000000000a"]
    in_chain_order = [
        (revision, LEGACY_LAST + 1 + n) for n, revision in enumerate([*packaged, "00000000000a"])
    ]
    assert cr.check_formats(cr.chain_order(found), in_chain_order, LEGACY_LAST) == []
    in_file_order = [(r.id, LEGACY_LAST + 1 + n) for n, r in enumerate(found)]
    assert cr.check_formats(cr.chain_order(found), in_file_order, LEGACY_LAST)


def test_a_name_assigned_twice_is_refused_and_an_annotated_template_is_read(
    chain: Path,
) -> None:
    (chain / "twice.py").write_text(
        f'revision = "aaaa00000001"\ndown_revision = "{HEAD}"\nrevision = "other"\n',
        encoding="utf-8",
    )
    problems = _run(chain)
    assert any(
        p.startswith("twice.py: cannot read") and "revision is assigned 2 times" in p
        for p in problems
    )
    (chain / "twice.py").unlink()

    (chain / "annotated.py").write_text(
        "from typing import Union\n\n"
        f'revision: str = "aaaa00000001"\ndown_revision: Union[str, None] = "{HEAD}"\n\n\n'
        "def upgrade() -> None:\n    pass\n",
        encoding="utf-8",
    )
    found, read_problems = cr.read_revisions(chain)
    assert read_problems == []
    assert [(r.id, r.down) for r in found if r.file == "annotated.py"] == [
        ("aaaa00000001", (HEAD,))
    ]
    assert _run(chain) == []


def test_the_format_mapping_is_total_contiguous_and_above_the_legacy_chain() -> None:
    for table, expected in [
        ([("a", 41), ("b", 42)], []),
        ([("a", 41), ("b", 43)], ["revision b maps to format 43"]),
        ([("a", 40), ("b", 41)], ["revision a maps to format 40"]),
        ([("a", 41), ("a", 42)], ["names a revision twice"]),
        ([("a", 41)], ["disagree"]),
        ([("a", 41), ("b", 42), ("c", 43)], ["disagree"]),
        ([("b", 41), ("a", 42)], ["not in chain order"]),
    ]:
        problems = cr.check_formats(["a", "b"], table, 40)
        assert len(problems) >= len(expected)
        for text in expected:
            assert any(text in p for p in problems)


def test_a_table_the_declared_schema_lacks_is_drift(chain: Path) -> None:
    _add_sql(chain, "aaaa00000001", HEAD, "CREATE TABLE stray (id INTEGER NOT NULL)")
    problems = _run(chain)
    assert any("(autogenerate)" in p and "remove_table" in p and "stray" in p for p in problems)
    assert any(
        "(stored DDL)" in p and "table stray: only the chain builds it" in p for p in problems
    )


def test_a_column_the_declared_schema_lacks_is_drift(chain: Path) -> None:
    _add_sql(chain, "aaaa00000001", HEAD, "ALTER TABLE workspace ADD COLUMN extra VARCHAR")
    problems = _run(chain)
    assert any("(autogenerate)" in p and "extra" in p for p in problems)
    assert any("table workspace: chain" in p for p in problems)


def test_an_index_the_declared_schema_lacks_is_drift(chain: Path) -> None:
    _add_sql(chain, "aaaa00000001", HEAD, "CREATE INDEX ix_stray ON workspace (name)")
    assert any("index ix_stray" in p for p in _run(chain))


def test_a_declared_table_the_chain_never_builds_is_drift(chain: Path) -> None:
    promised = Table("promised", cr.Base.metadata, Column("id", Integer, primary_key=True))
    try:
        problems = cr.check_drift(chain, cr.read_revisions(chain)[0])
    finally:
        cr.Base.metadata.remove(promised)
    assert len(problems) == 2
    assert problems[0].startswith("schema drift (autogenerate): ('add_table', Table('promised'")
    assert problems[1] == "schema drift (stored DDL): table promised: the chain does not build it"


def test_a_chain_that_cannot_build_an_empty_file_is_reported(chain: Path) -> None:
    _add_sql(chain, "aaaa00000001", HEAD, "CREATE TABLE workspace (id INTEGER)")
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
    "trigger": (
        _TABLE.format(extra="")
        + ";CREATE TRIGGER w AFTER INSERT ON widget BEGIN DELETE FROM widget; END",
        _widget(),
    ),
    "type spelling": (
        _TABLE.format(extra="").replace("name VARCHAR", "name VARCHAR(30)"),
        _widget(),
    ),
}


def test_every_reflection_gap_is_named_and_held_by_a_case() -> None:
    assert set(_GAPS) == set(cr.REFLECTION_GAPS)


def test_the_stored_text_catches_what_reflection_cannot_see(tmp_path: Path) -> None:
    for case0, gap in enumerate(_GAPS):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        sql, declared = _GAPS[gap]
        directory = case_dir / "chain"
        directory.mkdir()
        script = "from alembic import op\nrevision = 'w1'\ndown_revision = None\n\n\n"
        script += "def upgrade() -> None:\n"
        for statement in re.split(r";(?=CREATE)", sql):
            script += f"    op.execute({statement!r})\n"
        (directory / "w1_widget.py").write_text(script, encoding="utf-8")
        revisions, _ = cr.read_revisions(directory)
        built, expected = case_dir / "built.db", case_dir / "declared.db"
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
