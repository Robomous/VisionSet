"""The revision that rewrites stored text UTF-8 cannot encode (#2337)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from sqlalchemy import create_engine

from visionset.kernel.adapters.revision_runner import RevisionChain, packaged_chain, upgrade
from visionset.kernel.adapters.revisions import FORMATS

REVISION = "e63a18c5f2d4"


def _chain_before(directory: Path) -> RevisionChain:
    directory.mkdir()
    kept = dict(FORMATS[: [name for name, _ in FORMATS].index(REVISION)])
    for file in packaged_chain().directory.glob("*.py"):
        if file.name.split("_")[0] in kept:
            shutil.copy(file, directory / file.name)
    return RevisionChain(directory, kept)


def test_only_an_unpaired_surrogate_is_rewritten_and_names_stay_distinct(tmp_path: Path) -> None:
    labels = {
        "half": {"text": "x\ud800", "k\udfff": 1},
        "whole": {"text": "\U0001f697"},
        "typed": {"text": r"x\ud800"},
    }
    classes = [
        {
            "name": "c\ud800",
            "geometries": ["bbox"],
            "attributes": [{"name": "a", "kind": "select", "options": ["o\ud800", r"o\ud800"]}],
        }
    ]
    engine = create_engine(f"sqlite:///{tmp_path / 'visionset.db'}")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            upgrade(connection, _chain_before(tmp_path / "before"))
            connection.exec_driver_sql(
                "INSERT INTO annotation_schema (id, project_id, version, classes)"
                " VALUES ('s', 'p', 1, ?)",
                (json.dumps(classes),),
            )
            connection.exec_driver_sql(
                "INSERT INTO schema_draft"
                " (id, project_id, kind, classes, note, revision, updated_at)"
                " VALUES ('d', 'p', 'curated', ?, '', 1, '2026-12-01T00:00:00+00:00')",
                (json.dumps(classes),),
            )
            for name, attributes in labels.items():
                connection.exec_driver_sql(
                    "INSERT INTO annotation (id, asset_id, label_class, schema_version, geometry,"
                    " attributes, provenance) VALUES (?, 'a', 'c', 1, '{}', ?, 'human')",
                    (name, json.dumps(attributes)),
                )
            upgrade(connection, packaged_chain())
            stored = dict(connection.exec_driver_sql("SELECT id, attributes FROM annotation").all())
            upgraded = [
                json.loads(connection.exec_driver_sql(f"SELECT classes FROM {table}").scalar_one())
                for table in ("annotation_schema", "schema_draft")
            ]
    finally:
        engine.dispose()

    assert json.loads(stored["half"]) == {"text": r"x\\ud800", r"k\\udfff": 1}
    assert stored["whole"] == json.dumps(labels["whole"])
    assert stored["typed"] == json.dumps(labels["typed"])
    for [label_class] in upgraded:
        assert label_class["name"] == r"c\\ud800"
        assert label_class["attributes"][0]["options"] == [r"o\\ud800", r"o\ud800"]
