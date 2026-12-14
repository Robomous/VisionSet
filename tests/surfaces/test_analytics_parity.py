"""One workspace, four doors: an analytics answer is the same document, token for token.

`families/analytics.py` compares surfaces that each ran on their own workspace, so it has to
scrub what differs by construction. Here every surface reads the same workspace, so nothing is
scrubbed but `computed_at`: buckets, their order, denominators, coverage, provenance, the
evidence revision, every selection token and cursor, and the occurrences behind them must be
byte-identical through the SDK, REST, the CLI's `--json` and MCP.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import run as cli_run
from tests.surfaces import _world as world_
from tests.surfaces._scenario import ALL
from tests.surfaces.families.analytics import relabel, seeded
from tests.surfaces.test_cross_surface_parity import _surface

from visionset.kernel.services import ReleaseService, WorkspaceService


@pytest.fixture()
def world(tmp_path: Path) -> world_.World:
    made = world_.build(tmp_path / "ws", "promoted")
    seeded(made)
    return made


@pytest.fixture()
def surfaces(
    world: world_.World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[dict[str, Any]]:
    with ExitStack() as stack:
        made = {}
        for name in ALL:
            scratch = tmp_path / name
            scratch.mkdir()
            made[name] = _surface(name, world, scratch, stack, monkeypatch)
        yield made


def _everywhere(surfaces: dict[str, Any], act: Any) -> dict[str, Any]:
    return {name: act(surface) for name, surface in surfaces.items()}


def _body(answer: dict[str, Any]) -> dict[str, Any]:
    assert "body" in answer, answer
    body = answer["body"]
    body["scope"].pop("computed_at")
    return body


QUERIES = [
    ("dataset", {"metric": "class_counts"}),
    ("dataset", {"metric": "class_counts", "group_by": "geometry_kind", "limit": 1}),
    ("dataset", {"metric": "class_counts", "classes": ["lane"], "geometry_kinds": ["polygon"]}),
    ("release", {"metric": "class_counts", "group_by": "split"}),
    ("release", {"metric": "class_counts", "splits": ["train"]}),
]


@pytest.mark.parametrize(("scope", "knobs"), QUERIES)
def test_the_same_query_reads_identically_through_every_surface(
    surfaces: dict[str, Any], scope: str, knobs: dict[str, Any]
) -> None:
    answers = _everywhere(surfaces, lambda surface: _body(surface._a_query(scope, knobs)))

    reference = answers["sdk"]
    assert reference["status"] == "available"
    assert reference["buckets"], reference
    assert [one["key"] for one in reference["buckets"]] == sorted(
        one["key"] for one in reference["buckets"]
    )
    if reference["next_cursor"] is None:
        assert reference["denominator"]["value"] == sum(
            one["value"] for one in reference["buckets"]
        )
    for name, body in answers.items():
        assert body == reference, f"{name} differs from sdk"

    tokens = [reference["selection"]["token"]] + [
        one["selection"]["token"] for one in reference["buckets"]
    ]
    pages = _everywhere(
        surfaces, lambda surface: [surface._a_occurrences(token, None, None) for token in tokens]
    )
    assert pages["sdk"][0]["body"]["total"] >= reference["selection"]["assets"]
    for name, found in pages.items():
        assert found == pages["sdk"], f"{name} resolves differently from sdk"


def test_the_next_page_reads_identically_through_every_surface(
    surfaces: dict[str, Any],
) -> None:
    knobs = {"metric": "class_counts", "limit": 1}
    first = _body(surfaces["sdk"]._a_query("dataset", knobs))
    assert first["next_cursor"] is not None

    answers = _everywhere(
        surfaces,
        lambda surface: _body(
            surface._a_query("dataset", {**knobs, "cursor": first["next_cursor"]})
        ),
    )

    assert [one["key"] for one in answers["sdk"]["buckets"]] == ["sign"]
    assert answers["sdk"]["next_cursor"] is None
    for name, body in answers.items():
        assert body == answers["sdk"], f"{name} differs from sdk"


def _release_state(world: world_.World) -> Any:
    with WorkspaceService.open(world.root) as workspace:
        releases = ReleaseService(workspace)
        assert world.release_id is not None
        release = releases.get(world.release_id)
        manifest = releases.manifest(world.release_id)
        verified = releases.verify(world.release_id)
        state = (
            release.model_dump(mode="json"),
            manifest.model_dump(mode="json"),
            verified.manifest_intact and not verified.missing and not verified.corrupt,
            [one.model_dump(mode="json") for one in releases.list(world.dataset_id)],
        )
    blobs = {
        path.relative_to(world.root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((world.root / "blobs").rglob("*"))
        if path.is_file()
    }
    return state, blobs


def test_a_release_query_on_every_surface_leaves_the_release_untouched(
    world: world_.World, surfaces: dict[str, Any]
) -> None:
    before = _release_state(world)

    def read(surface: Any) -> None:
        for mode in ("read", "compute"):
            body = _body(surface._a_query("release", {"metric": "class_counts", "mode": mode}))
            surface._a_occurrences(body["selection"]["token"], None, None)

    _everywhere(surfaces, read)

    assert before[0][2] is True
    assert _release_state(world) == before


def test_the_cli_summary_names_unit_denominator_coverage_revision_and_buckets(
    world: world_.World,
) -> None:
    result = cli_run(
        world.root, "analytics", "query", "-p", world_.PROJECT, "--metric", "class_counts"
    )

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert lines[0].startswith("class_counts over dataset ")
    assert "available (evidence revision " in lines[0]
    assert "unit: annotations" in lines
    assert "denominator: 5 annotations" in lines
    assert "coverage: 3 total, 3 measured, 0 missing, 0 stale" in lines
    assert lines[lines.index("algorithm: class_counts v1") + 1].split() == [
        "CLASS",
        "VALUE",
        "ASSETS",
    ]
    assert [line.split() for line in lines if line.startswith(("lane", "sign"))] == [
        ["lane", "2", "2"],
        ["sign", "3", "3"],
    ]
    assert any(line.startswith("selection (3 asset(s)): ") for line in lines)


def test_the_cli_prints_why_a_metric_is_unavailable_and_exits_zero(world: world_.World) -> None:
    result = cli_run(
        world.root, "analytics", "query", "-p", world_.PROJECT, "--metric", "diversity"
    )

    assert result.exit_code == 0, result.output
    assert "diversity over dataset " in result.stdout
    assert ": unavailable (evidence revision " in result.stdout
    assert "unit: score" in result.stdout
    assert "reason: not computed by this build yet" in result.stdout


def test_the_cli_refuses_a_stale_token_with_a_sentence_and_exit_one(world: world_.World) -> None:
    minted = cli_run(
        world.root, "analytics", "query", "-p", world_.PROJECT, "--metric", "class_counts", "--json"
    )
    token = json.loads(minted.stdout)["selection"]["token"]
    listed = cli_run(world.root, "analytics", "occurrences", token)
    assert listed.exit_code == 0
    assert "Showing 1-3 of 3." in listed.stderr
    relabel(world)

    result = cli_run(world.root, "analytics", "occurrences", token)

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "evidence changed since this selection was made" in result.stderr
