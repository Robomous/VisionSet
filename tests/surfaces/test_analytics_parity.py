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
from tests.mcp._flow import call as mcp_call
from tests.surfaces import _world as world_
from tests.surfaces._scenario import ALL
from tests.surfaces.families.analytics import (
    REVIEW_IDS,
    relabel,
    seeded,
    store_review_labels,
)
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
    ("dataset", {"metric": "class_distribution"}),
    ("release", {"metric": "split_breakdown"}),
    ("dataset", {"metric": "image_dimensions", "group_by": "aspect_ratio", "bins": 3}),
    ("dataset", {"metric": "object_count_histogram"}),
    ("dataset", {"metric": "spatial_distribution", "bins": 4}),
]


@pytest.mark.parametrize(("scope", "knobs"), QUERIES)
def test_the_same_query_reads_identically_through_every_surface(
    surfaces: dict[str, Any], scope: str, knobs: dict[str, Any]
) -> None:
    answers = _everywhere(surfaces, lambda surface: _body(surface._a_query(scope, knobs)))

    reference = answers["sdk"]
    assert reference["status"] == "available"
    assert reference["buckets"], reference
    if knobs["metric"] == "class_counts":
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
            page = surface._a_occurrences(body["selection"]["token"], None, None)
            assert page["body"]["total"] == 3, (surface.name, page)
            for metric in ("label_verification", "confidence_distribution", "review_queue"):
                body = _body(surface._a_query("release", {"metric": metric, "mode": mode}))
                if body["selection"] is not None:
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
        world.root, "analytics", "query", "-p", world_.PROJECT, "--metric", "geometry_distribution"
    )

    assert result.exit_code == 0, result.output
    assert "geometry_distribution over dataset " in result.stdout
    assert ": unavailable (evidence revision " in result.stdout
    assert "unit: annotations" in result.stdout
    assert "reason: not computed by this build yet" in result.stdout


def test_the_cli_refuses_a_stale_token_with_a_sentence_and_exit_one(world: world_.World) -> None:
    minted = cli_run(
        world.root, "analytics", "query", "-p", world_.PROJECT, "--metric", "class_counts", "--json"
    )
    token = json.loads(minted.stdout)["selection"]["token"]
    listed = cli_run(world.root, "analytics", "occurrences", token)
    assert listed.exit_code == 0
    assert len(listed.stdout.splitlines()) == 4
    assert "Showing" not in listed.stderr
    relabel(world)

    result = cli_run(world.root, "analytics", "occurrences", token)

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "evidence changed since this selection was made" in result.stderr


#: A closed vocabulary is refused before the call: Click's usage error, or the MCP argument schema.
BEFORE_THE_CALL = [
    ("--metric", "entropy", {"metric": "entropy"}),
    ("--mode", "guess", {"mode": "guess"}),
    ("--geometry", "blob", {"geometry_kinds": ["blob"]}),
    ("--split", "holdout", {"splits": ["holdout"]}),
]


@pytest.mark.parametrize(("flag", "value", "arguments"), BEFORE_THE_CALL)
def test_a_name_outside_a_closed_vocabulary_is_refused_before_the_call(
    world: world_.World,
    flag: str,
    value: str,
    arguments: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    argv = ["analytics", "query", "-p", world_.PROJECT, "--metric", "class_counts"]
    result = cli_run(world.root, *argv, flag, value, "--json")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    called = mcp_call(
        "query_analytics", **{"project": world_.PROJECT, "metric": "class_counts", **arguments}
    )

    assert result.exit_code == 2, result.output
    assert json.loads(result.stdout)["error"]["code"] == "USAGE_ERROR"
    assert called.is_error is True


def test_an_unknown_grouping_is_the_sdks_validation_error_on_both(
    world: world_.World, monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = ["analytics", "query", "-p", world_.PROJECT, "--metric", "class_counts"]
    result = cli_run(world.root, *argv, "--group-by", "colour", "--json")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    called = mcp_call(
        "query_analytics", project=world_.PROJECT, metric="class_counts", group_by="colour"
    )

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "VALIDATION_ERROR"
    assert called.is_error is False
    assert called.structured_content is not None
    assert called.structured_content["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("offset", "note"),
    [
        (0, "Showing 2 of 3; --offset 2 for the next page."),
        (99, "No occurrences at offset 99; the selection has 3."),
    ],
)
def test_the_cli_page_note_counts_what_it_shows(
    world: world_.World, offset: int, note: str
) -> None:
    minted = cli_run(
        world.root, "analytics", "query", "-p", world_.PROJECT, "--metric", "class_counts", "--json"
    )
    token = json.loads(minted.stdout)["selection"]["token"]

    result = cli_run(
        world.root, "analytics", "occurrences", token, "--limit", "2", "--offset", str(offset)
    )

    assert result.exit_code == 0
    assert note in result.stderr


def test_the_cli_prints_every_denominator_the_edges_and_what_went_unmeasured(
    world: world_.World,
) -> None:
    argv = ["analytics", "query", "-p", world_.PROJECT, "--metric"]
    shares = cli_run(world.root, *argv, "class_distribution")
    widths = cli_run(world.root, *argv, "image_dimensions", "--bins", "2")
    reviewed = cli_run(world.root, *argv, "reviewed_negatives")

    assert shares.exit_code == widths.exit_code == reviewed.exit_code == 0
    lines = shares.stdout.splitlines()
    assert "denominator: 5 annotations" in lines and "denominator: 3 assets" in lines
    assert [
        line.split() for line in widths.stdout.splitlines() if line.startswith(("BIN", "0 ", "1 "))
    ] == [
        ["BIN", "RANGE", "VALUE", "ASSETS"],
        ["0", "[32.0,", "32.5)", "3", "3"],
        ["1", "[32.5,", "33.0]", "0", "0"],
    ]
    assert "reason: review progress is per-job evidence" in reviewed.stdout


REVIEW_QUERIES = [
    ("dataset", {"metric": "label_verification"}),
    ("dataset", {"metric": "label_verification", "group_by": "provenance"}),
    ("dataset", {"metric": "confidence_distribution", "bins": 4}),
    ("dataset", {"metric": "review_queue"}),
    ("dataset", {"metric": "review_queue", "limit": 2}),
    ("release", {"metric": "confidence_distribution"}),
    ("release", {"metric": "review_queue"}),
    ("dataset", {"metric": "class_confusion"}),
]


@pytest.mark.parametrize(("scope", "knobs"), REVIEW_QUERIES)
def test_a_review_metric_reads_and_resolves_identically_through_every_surface(
    world: world_.World, surfaces: dict[str, Any], scope: str, knobs: dict[str, Any]
) -> None:
    store_review_labels(world)

    answers = _everywhere(surfaces, lambda surface: _body(surface._a_query(scope, knobs)))

    reference = answers["sdk"]
    serialized = json.dumps(reference, sort_keys=True)
    for name, body in answers.items():
        assert body == reference, f"{name} differs from sdk"
        # `==` holds 3 == 3.0; the serialized form tells an int from a float.
        assert json.dumps(body, sort_keys=True) == serialized, f"{name} serializes differently"
    kind = float if knobs["metric"] == "review_queue" else int
    assert all(type(one["value"]) is kind for one in reference["buckets"]), reference["buckets"]
    tokens = [one["selection"]["token"] for one in reference["buckets"]]
    if reference["selection"] is not None:
        tokens.append(reference["selection"]["token"])
    pages = _everywhere(
        surfaces, lambda surface: [surface._a_occurrences(token, None, None) for token in tokens]
    )
    for name, found in pages.items():
        assert found == pages["sdk"], f"{name} resolves differently from sdk"


def test_each_review_queue_entry_drills_down_to_its_own_asset_on_every_surface(
    world: world_.World, surfaces: dict[str, Any]
) -> None:
    store_review_labels(world)
    a0, a1, a2 = (str(one) for one in world.assets)
    low, lane, unscored, imported = (str(REVIEW_IDS[k]) for k in REVIEW_IDS)
    expected = [
        ((unscored, "duplicate"), a2),
        ((imported, "duplicate"), a2),
        ((low, "low_confidence"), a0),
        ((unscored, "unreviewed_model"), a2),
        ((lane, "unreviewed_model"), a1),
    ]

    def drill(surface: Any) -> list[Any]:
        body = _body(surface._a_query("dataset", {"metric": "review_queue"}))
        return [
            (
                (one["key"], one["facet"]),
                [
                    ref["asset_id"]
                    for ref in surface._a_occurrences(one["selection"]["token"], None, None)[
                        "body"
                    ]["items"]
                ],
            )
            for one in body["buckets"]
        ]

    for name, found in _everywhere(surfaces, drill).items():
        assert found == [(entry, [asset]) for entry, asset in expected], name


def test_the_cli_prints_a_facet_column_and_an_unavailable_reason(world: world_.World) -> None:
    store_review_labels(world)
    argv = ("analytics", "query", "-p", world_.PROJECT, "--metric")

    shown = cli_run(world.root, *argv, "label_verification")
    missing = cli_run(world.root, *argv, "precision_recall")
    binned = cli_run(world.root, *argv, "confidence_distribution", "--bins", "4")

    assert shown.exit_code == 0, shown.output
    lines = shown.stdout.splitlines()
    assert ["CLASS", "FACET", "VALUE", "ASSETS"] in [line.split() for line in lines]
    assert ["sign", "unreviewed", "2", "2"] in [line.split() for line in lines]
    assert missing.exit_code == 0, missing.output
    assert binned.exit_code == 0, binned.output
    assert ["1", "[0.25,", "0.5)", "1", "1"] in [
        line.split() for line in binned.stdout.splitlines()
    ]
    assert "reason: needs predictions supplied by an explicit evaluation" in missing.stdout
