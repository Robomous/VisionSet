"""Fail when the Alembic revision chain breaks a rule the decision record sets.

The contract is "A workspace database has one revision and one format". Four things are
checked, each by reading the files, never by editing one:

- **History**: one linear chain - one root, one head, no branch, no merge revision, no
  revision naming an ancestor that no file declares, no id declared twice.
- **Mapping**: the ``(revision, format_version)`` table names every revision once, in chain
  order, starting one above the frozen legacy chain's last format and rising by one.
- **Released revisions**: ``scripts/released_revisions.json`` records the SHA-256 of every
  revision merged to ``main``. A recorded revision whose text changed, or that is gone, fails.
  The manifest is append-only: ``--record`` adds entries and never rewrites one, and
  ``--against REV`` fails when an entry that ``REV`` recorded was changed or removed.
- **Schema drift**: the chain run from an empty file must build the schema ``_tables``
  declares. Two layers, because SQLite hides things from reflection:

  - Alembic's own autogenerate comparison over reflection (``compare_metadata``);
  - an exact comparison of the ``CREATE`` text SQLite stores for each object, whitespace
    collapsed, which sees what reflection cannot (``REFLECTION_GAPS``).

Usage:

    uv run python scripts/check_revisions.py                    # check
    uv run python scripts/check_revisions.py --against origin/main
    uv run python scripts/check_revisions.py --record ID...     # append released entries
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import MetaData, create_engine

from visionset.kernel.adapters._tables import Base
from visionset.kernel.adapters.migrations import MIGRATIONS
from visionset.kernel.adapters.revision_runner import RevisionChain, upgrade
from visionset.kernel.adapters.revisions import FORMATS

REPO_ROOT = Path(__file__).resolve().parent.parent
REVISIONS_DIR = REPO_ROOT / "src" / "visionset" / "kernel" / "adapters" / "revisions"
MANIFEST_PATH = REPO_ROOT / "scripts" / "released_revisions.json"

#: What SQLite's reflection cannot show Alembic's autogenerate, and the layer that covers it.
#: Each entry is held by a test that builds the difference and shows the first layer silent.
REFLECTION_GAPS: dict[str, str] = {
    "expression index": "reflection skips it with a warning; the stored CREATE INDEX text is",
    "partial index predicate": "the WHERE clause is not compared; the stored CREATE INDEX text is",
    "CHECK constraint": "autogenerate never compares CHECK; the stored CREATE TABLE text is",
    "unnamed constraint": "no name to match on; the stored CREATE TABLE text is",
    "trigger": "reflection never reads one; the stored CREATE TRIGGER text is",
    "type spelling": "VARCHAR(30) against VARCHAR compares equal; the stored CREATE TABLE text is",
}

#: Objects a managed file holds that ``_tables`` does not declare, and why.
_ACCOUNTED = {
    ("table", "alembic_version"): "Alembic's revision marker",
    ("index", "sqlite_autoindex_alembic_version_1"): "the primary key of Alembic's marker",
}

_EXPRESSION_INDEX_WARNINGS = ("expression-based index",)


@dataclass(frozen=True)
class Revision:
    id: str
    down: tuple[str, ...]
    file: str
    text: str


def normalise(text: str) -> str:
    """Line endings and trailing whitespace dropped; indentation and content kept."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(lines).rstrip("\n") + "\n"


def digest(text: str) -> str:
    return hashlib.sha256(normalise(text).encode("utf-8")).hexdigest()


def _literal(tree: ast.Module, name: str) -> Any:
    values = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            values.append(value)
    if not values:
        raise LookupError(name)
    if len(values) > 1:
        raise ValueError(f"{name} is assigned {len(values)} times, and Python keeps the last")
    return ast.literal_eval(values[0])


def parse_revision(name: str, text: str) -> tuple[Revision | None, str | None]:
    try:
        tree = ast.parse(text)
        revision = _literal(tree, "revision")
        down = _literal(tree, "down_revision")
    except (SyntaxError, LookupError, ValueError) as exc:
        return None, f"{name}: cannot read a literal revision and down_revision ({exc!r})"
    parents = () if down is None else (down,) if isinstance(down, str) else tuple(down)
    if not isinstance(revision, str) or not all(isinstance(p, str) for p in parents):
        return None, f"{name}: revision and down_revision must be strings"
    return Revision(revision, parents, name, text), None


def read_revisions(directory: Path) -> tuple[list[Revision], list[str]]:
    found: list[Revision] = []
    problems: list[str] = []
    for path in sorted(directory.glob("*.py")):
        if path.name != "__init__.py":
            revision, problem = parse_revision(path.name, path.read_text(encoding="utf-8"))
            if revision is not None:
                found.append(revision)
            if problem is not None:
                problems.append(problem)
    return found, problems


def check_history(revisions: Sequence[Revision]) -> list[str]:
    problems: list[str] = []
    by_id: dict[str, Revision] = {}
    for revision in revisions:
        if revision.id in by_id:
            problems.append(
                f"revision {revision.id} is declared by both {by_id[revision.id].file} "
                f"and {revision.file}"
            )
        by_id[revision.id] = revision
    for revision in revisions:
        if len(revision.down) > 1:
            problems.append(
                f"{revision.file}: revision {revision.id} merges {list(revision.down)}; the chain "
                "is linear, so re-parent the revision merged second onto the other's head"
            )
        for parent in revision.down:
            if parent not in by_id:
                problems.append(
                    f"{revision.file}: revision {revision.id} names down_revision {parent}, "
                    "which no revision file declares (a missing ancestor)"
                )
    parents = {parent for revision in revisions for parent in revision.down}
    heads = sorted(r for r in by_id if r not in parents)
    roots = sorted(r.id for r in revisions if not r.down)
    if len(heads) > 1:
        named = ", ".join(f"{h} ({by_id[h].file})" for h in heads)
        problems.append(
            f"{len(heads)} heads: {named}; a chain has one head, so re-parent the revision "
            "merged second onto the other's head"
        )
    if len(roots) > 1:
        problems.append(f"{len(roots)} roots with no down_revision: {', '.join(roots)}")
    if not by_id:
        problems.append("no revision files")
    elif not problems and len(chain_order(revisions)) != len(by_id):
        problems.append("the revisions contain a cycle")
    return problems


def chain_order(revisions: Sequence[Revision]) -> list[str]:
    """Root to head, for a history ``check_history`` accepted."""
    child = {r.down[0]: r.id for r in revisions if r.down}
    roots = [r.id for r in revisions if not r.down]
    if len(roots) != 1:
        return []
    order = roots
    while order[-1] in child and child[order[-1]] not in order:
        order.append(child[order[-1]])
    return order


def check_formats(
    order: Sequence[str], formats: Sequence[tuple[str, int]], legacy_last: int
) -> list[str]:
    problems: list[str] = []
    ids = [revision for revision, _ in formats]
    if sorted(ids) != sorted(set(ids)):
        problems.append(f"the format table names a revision twice: {ids}")
    if set(ids) != set(order):
        problems.append(
            f"the format table and the revision files disagree: table {sorted(ids)}, "
            f"files {sorted(order)}"
        )
    elif ids != list(order):
        problems.append(f"the format table is not in chain order: {ids}, chain {list(order)}")
    for position, (revision, number) in enumerate(formats):
        expected = legacy_last + 1 + position
        if number != expected:
            problems.append(
                f"revision {revision} maps to format {number}; the table starts one above the "
                f"legacy chain's last ({legacy_last}) and rises by one, so {expected}"
            )
    return problems


def check_released(
    directory: Path, revisions: Sequence[Revision], manifest: Mapping[str, Any]
) -> list[str]:
    """Each recorded revision's file must still hold the recorded text, parseable or not."""
    problems: list[str] = []
    by_id = {r.id: r for r in revisions}
    for revision_id, entry in manifest.get("revisions", {}).items():
        path = directory / entry["file"]
        if path.exists():
            if digest(path.read_text(encoding="utf-8")) != entry["sha256"]:
                problems.append(
                    f"released revision {revision_id} ({entry['file']}) was edited: a revision "
                    "merged to main is immutable, because a workspace stamped at it never runs "
                    "it again; add a new revision instead"
                )
        elif revision_id in by_id:
            problems.append(
                f"released revision {revision_id} was renamed from {entry['file']} "
                f"to {by_id[revision_id].file}"
            )
        else:
            problems.append(f"released revision {revision_id} ({entry['file']}) was removed")
    return problems


def check_recorded(revisions: Sequence[Revision], manifest: Mapping[str, Any]) -> list[str]:
    recorded = manifest.get("revisions", {})
    return [
        f"revision {r.id} ({r.file}) has no manifest entry: record it in the same change with "
        f"`uv run python scripts/check_revisions.py --record {r.id}`"
        for r in revisions
        if r.id not in recorded
    ]


def check_manifest_append_only(old: Mapping[str, Any], new: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    for revision_id, entry in old.get("revisions", {}).items():
        now = new.get("revisions", {}).get(revision_id)
        if now is None:
            problems.append(f"manifest entry {revision_id} was removed")
        elif now != entry:
            problems.append(f"manifest entry {revision_id} was rewritten")
    return problems


def _catalog(path: Path) -> dict[tuple[str, str], str]:
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute("SELECT type, name, sql FROM sqlite_master").fetchall()
    finally:
        connection.close()
    return {
        (kind, name): " ".join((sql or "").split())
        for kind, name, sql in rows
        if (kind, name) not in _ACCOUNTED
    }


def _build(directory: Path, database: Path, revisions: Sequence[Revision]) -> None:
    formats = {revision.id: number for number, revision in enumerate(revisions, start=1)}
    engine = create_engine(f"sqlite:///{database}")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            upgrade(connection, RevisionChain(directory, formats))
            connection.commit()
    finally:
        engine.dispose()


def _declare(declared: MetaData, database: Path) -> None:
    engine = create_engine(f"sqlite:///{database}")
    try:
        declared.create_all(engine)
    finally:
        engine.dispose()


def compare_reflected(database: Path, declared: MetaData) -> list[str]:
    """Alembic's autogenerate comparison, with the expression-index warning named as a gap."""
    engine = create_engine(f"sqlite:///{database}")
    try:
        with engine.connect() as connection, warnings.catch_warnings():
            for text in _EXPRESSION_INDEX_WARNINGS:
                warnings.filterwarnings("ignore", message=f".*{text}.*")
            context = MigrationContext.configure(
                connection,
                opts={
                    "compare_type": True,
                    "compare_server_default": True,
                    "include_object": lambda _o, name, kind, _r, _c: (kind, name) not in _ACCOUNTED,
                },
            )
            return [str(difference) for difference in compare_metadata(context, declared)]
    finally:
        engine.dispose()


def compare_ddl(built: Path, declared: Path) -> list[str]:
    """The stored ``CREATE`` text of every object, which reflection cannot fully see."""
    have, want = _catalog(built), _catalog(declared)
    problems: list[str] = []
    for key in sorted(have.keys() | want.keys()):
        if have.get(key) != want.get(key):
            kind, name = key
            side = (
                "only the chain builds it"
                if key not in want
                else "the chain does not build it"
                if key not in have
                else f"chain {have[key]!r} differs from declared {want[key]!r}"
            )
            problems.append(f"{kind} {name}: {side}")
    return problems


def check_drift(
    directory: Path, revisions: Sequence[Revision], declared: MetaData = Base.metadata
) -> list[str]:
    ordered = [next(r for r in revisions if r.id == i) for i in chain_order(revisions)]
    with tempfile.TemporaryDirectory() as scratch:
        built, expected = Path(scratch, "chain.db"), Path(scratch, "declared.db")
        try:
            _build(directory, built, ordered)
        except Exception as exc:
            return [f"the chain does not upgrade an empty file: {type(exc).__name__}: {exc}"]
        _declare(declared, expected)
        return [f"schema drift (autogenerate): {d}" for d in compare_reflected(built, declared)] + [
            f"schema drift (stored DDL): {d}" for d in compare_ddl(built, expected)
        ]


def check_all(
    directory: Path,
    manifest: Mapping[str, Any],
    formats: Sequence[tuple[str, int]],
    legacy_last: int,
    declared: MetaData = Base.metadata,
) -> list[str]:
    revisions, structural = read_revisions(directory)
    structural += check_history(revisions)
    other = check_released(directory, revisions, manifest) + check_recorded(revisions, manifest)
    if structural:
        return (
            structural
            + other
            + ["format mapping and schema drift not evaluated: the history is broken"]
        )
    other += check_formats(chain_order(revisions), formats, legacy_last)
    return other + check_drift(directory, revisions, declared)


def load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"revisions": {}}


def record(directory: Path, manifest_path: Path, ids: Sequence[str]) -> list[str]:
    """Append entries for ``ids``; an entry already there is checked, never rewritten."""
    revisions, problems = read_revisions(directory)
    by_id = {r.id: r for r in revisions}
    manifest = load_manifest(manifest_path)
    entries: dict[str, Any] = manifest.setdefault("revisions", {})
    for revision_id in ids:
        found = by_id.get(revision_id)
        if found is None:
            problems.append(f"no revision {revision_id} to record")
            continue
        entry = {"file": found.file, "sha256": digest(found.text)}
        if revision_id in entries and entries[revision_id] != entry:
            problems.append(
                f"{revision_id} is already recorded differently; the manifest is append-only"
            )
        entries.setdefault(revision_id, entry)
    if not problems:
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return problems


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=False
    )


def manifest_at(
    rev: str,
    manifest_path: Path = MANIFEST_PATH,
    revisions_dir: Path = REVISIONS_DIR,
    root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """The manifest ``rev`` recorded.

    A base with no manifest file is not an empty manifest: the revision files it holds stand in
    for one, hashed as they are. That is how the change that introduces the manifest is held to
    the revisions already merged, and a base with no revision files records nothing.
    """
    relative = manifest_path.resolve().relative_to(root.resolve()).as_posix()
    shown = _git(root, "show", f"{rev}:{relative}")
    if shown.returncode == 0:
        return json.loads(shown.stdout)
    if _git(root, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}").returncode != 0:
        raise SystemExit(f"cannot read {rev}: {shown.stderr.strip()}")
    folder = revisions_dir.resolve().relative_to(root.resolve()).as_posix()
    listed = _git(root, "ls-tree", "--name-only", rev, f"{folder}/")
    entries: dict[str, Any] = {}
    for name in listed.stdout.split():
        if name.endswith(".py") and not name.endswith("/__init__.py"):
            text = _git(root, "show", f"{rev}:{name}").stdout
            revision, _ = parse_revision(Path(name).name, text)
            if revision is not None:
                entries[revision.id] = {"file": revision.file, "sha256": digest(text)}
    return {"revisions": entries}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--against", metavar="REV", help="also fail if REV's manifest entries changed"
    )
    parser.add_argument("--record", nargs="+", metavar="ID", help="append released revisions")
    args = parser.parse_args(argv)
    if args.record:
        problems = record(REVISIONS_DIR, MANIFEST_PATH, args.record)
    else:
        manifest = load_manifest(MANIFEST_PATH)
        problems = check_all(REVISIONS_DIR, manifest, FORMATS, MIGRATIONS[-1].version)
        if args.against:
            problems += check_manifest_append_only(
                manifest_at(args.against, MANIFEST_PATH, REVISIONS_DIR, REPO_ROOT), manifest
            )
    for problem in problems:
        print(f"check_revisions: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
