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
from uuid import UUID

import pytest
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call as mcp_call
from tests.surfaces import _world as world_
from tests.surfaces._scenario import ALL
from tests.surfaces.families.analytics import (
    REVIEW_IDS,
    composed,
    relabel,
    reviewed,
    seeded,
    seeded_with_another_dataset,
    seeded_with_vectors,
    store_review_labels,
)
from tests.surfaces.test_cross_surface_parity import _surface

from visionset.kernel import AnalyticsComparisonRefused
from visionset.kernel.domain import (
    AnalyticsComparisonQuery,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
)
from visionset.kernel.services import (
    AnalyticsService,
    BatchService,
    ReleaseService,
    WorkspaceService,
)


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
    ("dataset", {"metric": "geometry_distribution", "bins": 3}),
    ("release", {"metric": "geometry_distribution", "group_by": "width", "limit": 2}),
    (
        "dataset",
        {"metric": "image_quality_distribution", "mode": "compute", "bins": 3},
    ),
    (
        "release",
        {
            "metric": "image_quality_distribution",
            "mode": "compute",
            "group_by": "brightness",
            "limit": 2,
        },
    ),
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


_LOW, _LANE_MODEL, _UNSCORED, _IMPORTED = (str(REVIEW_IDS[k]) for k in REVIEW_IDS)

#: Which assets each bucket holds, worked out by hand from the world's docstring: an int is
#: ``world.assets[i]``, a name one of `seeded_with_vectors`' chosen assets. ``None`` keys the
#: selection for everything counted. The buckets of one query hold different assets wherever the
#: world allows it, so a bucket answering another's assets fails.
DRILLED: list[tuple[Any, str, dict[str, Any], dict[Any, set[Any]]]] = [
    (
        composed,
        "dataset",
        {"metric": "class_counts", "group_by": "geometry_kind"},
        {("bbox", None): {0, 1}, ("classification_tag", None): {0}, ("polygon", None): {0, 1}},
    ),
    (
        composed,
        "dataset",
        {"metric": "object_count_histogram"},
        {("0", None): {2}, ("2", None): {1}, ("3", None): {0}, None: {0, 1, 2}},
    ),
    (
        composed,
        "dataset",
        {"metric": "image_dimensions", "bins": 2},
        {("0", None): {0}, ("1", None): {1}, None: {0, 1}},
    ),
    (
        composed,
        "dataset",
        {"metric": "spatial_distribution", "bins": 8},
        {
            ("0,0", None): {1},
            ("0,1", None): {1},
            ("1,1", None): {0},
            ("1,2", None): {0},
            None: {0, 1},
        },
    ),
    (
        composed,
        "release",
        {"metric": "split_breakdown"},
        {("train", None): {0, 1, 2}, ("val", None): set(), ("test", None): set()},
    ),
    (
        seeded_with_vectors,
        "dataset",
        {"metric": "diversity", "embedding_model": "curated"},
        {
            ("near_duplicate", None): {"near", "near-too"},
            ("singleton", None): {"apart"},
            None: {"near", "near-too", "apart"},
        },
    ),
    (
        seeded_with_vectors,
        "release",
        {"metric": "split_leakage", "embedding_model": "curated"},
        {("similar:train:test", None): {"near", "near-too"}, None: {"near", "near-too"}},
    ),
    (
        reviewed,
        "dataset",
        {"metric": "label_verification"},
        {
            ("lane", "unreviewed"): {1},
            ("lane", "verified"): {0, 1},
            ("sign", "unreviewed"): {0, 2},
            ("sign", "verified"): {0, 1, 2},
        },
    ),
    (
        reviewed,
        "dataset",
        {"metric": "label_verification", "group_by": "provenance"},
        {
            ("human", "verified"): {0, 1, 2},
            ("import", "verified"): {2},
            ("model", "unreviewed"): {0, 1, 2},
        },
    ),
    (
        reviewed,
        "dataset",
        {"metric": "confidence_distribution", "bins": 4},
        {("0", None): set(), ("1", None): {0}, ("2", None): set(), ("3", None): {1}, None: {0, 1}},
    ),
    (
        reviewed,
        "dataset",
        {"metric": "review_queue"},
        {
            (_UNSCORED, "duplicate"): {2},
            (_IMPORTED, "duplicate"): {2},
            (_LOW, "low_confidence"): {0},
            (_UNSCORED, "unreviewed_model"): {2},
            (_LANE_MODEL, "unreviewed_model"): {1},
            None: {0, 1, 2},
        },
    ),
]

#: Metrics whose bucket `value` counts the assets it resolves to.
_VALUE_IS_ASSETS = {"image_dimensions", "object_count_histogram"}


def _chosen(made: world_.World) -> dict[Any, str]:
    named: dict[Any, str] = {i: str(one) for i, one in enumerate(made.assets)}
    if made.release_id is not None:
        with WorkspaceService.open(made.root) as workspace:
            cut = ReleaseService(workspace).assignment(made.release_id)
        if cut.test:
            near, near_too = str(cut.train[0]), str(cut.test[0])
            (apart,) = set(named.values()) - {near, near_too}
            named |= {"near": near, "near-too": near_too, "apart": apart}
    return named


@pytest.mark.parametrize(
    ("prepare", "scope", "knobs", "expected"),
    DRILLED,
    ids=[f"{p.__name__}-{s}-{'-'.join(map(str, k.values()))}" for p, s, k, _ in DRILLED],
)
def test_every_bucket_resolves_to_the_assets_it_counted_on_every_surface(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    prepare: Any,
    scope: str,
    knobs: dict[str, Any],
    expected: dict[Any, set[Any]],
) -> None:
    made = world_.build(tmp_path / "ws", "promoted")
    prepare(made)
    named = _chosen(made)
    wanted = {key: {(named[one], None) for one in assets} for key, assets in expected.items()}

    def resolved(surface: Any, token: str) -> set[tuple[str, Any]]:
        page = surface._a_occurrences(token, None, None)["body"]
        assert len(page["items"]) == page["total"], page
        return {(ref["asset_id"], ref["occurrence_id"]) for ref in page["items"]}

    def drill(surface: Any) -> dict[Any, set[tuple[str, Any]]]:
        body = _body(surface._a_query(scope, knobs))
        assert body["status"] == "available", body
        assert body["next_cursor"] is None
        found = {}
        for one in body["buckets"]:
            refs = resolved(surface, one["selection"]["token"])
            assert one["assets"] == len(refs), (one, refs)
            if knobs["metric"] in _VALUE_IS_ASSETS:
                assert one["value"] == len(refs), (one, refs)
            found[(one["key"], one["facet"])] = refs
        if None in wanted:
            assert body["selection"] is not None
            found[None] = resolved(surface, body["selection"]["token"])
            assert body["selection"]["assets"] == len(found[None])
        return found

    with ExitStack() as stack:
        answers = {}
        for name in ALL:
            scratch = tmp_path / name
            scratch.mkdir()
            answers[name] = drill(_surface(name, made, scratch, stack, monkeypatch))

    for name, found in answers.items():
        assert found == wanted, name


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
        world.root, "analytics", "query", "-p", world_.PROJECT, "--metric", "comparison"
    )

    assert result.exit_code == 0, result.output
    assert "comparison over dataset " in result.stdout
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
    reviewed = cli_run(world.root, *argv, "reviewed_negatives", "--class", "sign")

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
    assert "note: a class or shape filter keeps only labeled assets" in reviewed.stdout


def test_the_cli_prints_the_percentiles_after_the_histogram(world: world_.World) -> None:
    argv = ["analytics", "query", "-p", world_.PROJECT, "--metric", "geometry_distribution"]
    widths = cli_run(world.root, *argv, "--group-by", "width", "--bins", "2")
    masks = cli_run(world.root, *argv, "--group-by", "mask_area")
    flags = cli_run(world.root, *argv, "--group-by", "geometry_anomaly", "--max-aspect-ratio=1.2")

    assert widths.exit_code == masks.exit_code == flags.exit_code == 0, widths.output
    rows = [line.split() for line in widths.stdout.splitlines()]
    at = rows.index(["BIN", "RANGE", "VALUE", "ASSETS"])
    header = ["CLASS", "SPLIT", "MEASURED", "MISSING", "ASSETS", "P5", "P25", "P50", "P75", "P95"]
    assert rows[at + 1 : at + 7] == [
        ["0", "[8.0,", "9.0)", "2", "2"],
        ["1", "[9.0,", "10.0]", "3", "3"],
        header,
        ["(all)", "(all)", "5", "0", "3", "8.0", "8.0", "10.0", "10.0", "10.0"],
        ["sign", "(all)", "3", "0", "3", *["10.0"] * 5],
        ["lane", "(all)", "2", "0", "2", *["8.0"] * 5],
    ]
    assert ["(all)", "(all)", "0", "0", "0", *["-"] * 5] in [
        line.split() for line in masks.stdout.splitlines()
    ]
    flagged = flags.stdout.splitlines()
    assert "thresholds: frame_tolerance_px=0.01, max_aspect_ratio=1.2, min_relative_area=0.001" in (
        flagged
    )
    assert ["extreme_aspect_ratio", "3", "3"] in [line.split() for line in flagged]
    assert not any(line.startswith("CLASS") for line in flagged)


REVIEW_QUERIES = [
    ("dataset", {"metric": "label_verification"}),
    ("dataset", {"metric": "label_verification", "group_by": "provenance"}),
    ("dataset", {"metric": "confidence_distribution", "bins": 4}),
    ("dataset", {"metric": "review_queue"}),
    ("dataset", {"metric": "review_queue", "limit": 2}),
    ("release", {"metric": "confidence_distribution"}),
    ("release", {"metric": "review_queue"}),
    ("dataset", {"metric": "review_status_breakdown"}),
    ("dataset", {"metric": "reviewed_negatives"}),
    ("release", {"metric": "reviewed_negatives"}),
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


def _compared(answer: dict[str, Any]) -> dict[str, Any]:
    assert "body" in answer, answer
    body = answer["body"]
    for side in ("baseline", "proposed"):
        body[side]["scope"].pop("computed_at")
    return body


COMPARISONS = [
    ({"scope": "dataset"}, {"scope": "release"}, {"metric": "class_counts"}),
    ({"scope": "release"}, {"scope": "dataset"}, {"metric": "split_breakdown"}),
    ({"scope": "dataset"}, "lane", {"metric": "class_distribution"}),
    ("sign", "lane", {"metric": "object_count_histogram"}),
    (
        "sign",
        {"scope": "release"},
        {
            "metric": "geometry_distribution",
            "group_by": "geometry_anomaly",
            "geometry_thresholds": {"min_relative_area": 0.5},
        },
    ),
]


@pytest.mark.parametrize(("baseline", "proposed", "knobs"), COMPARISONS)
def test_the_same_comparison_reads_identically_through_every_surface(
    surfaces: dict[str, Any], baseline: Any, proposed: Any, knobs: dict[str, Any]
) -> None:
    sdk = surfaces["sdk"]
    sides = [
        side if isinstance(side, dict) else {"selection": sdk._an_bucket(side)}
        for side in (baseline, proposed)
    ]

    answers = _everywhere(surfaces, lambda surface: _compared(surface._a_compare(*sides, knobs)))

    reference = answers["sdk"]
    assert reference["deltas"], reference
    for name, body in answers.items():
        assert body == reference, f"{name} differs from sdk"
    tokens = [one["token"] for one in reference["overlap"].values()] + [
        one["selection"]["token"] for one in reference["proposed"]["buckets"]
    ]
    pages = _everywhere(
        surfaces, lambda surface: [surface._a_occurrences(token, None, None) for token in tokens]
    )
    for name, found in pages.items():
        assert found == pages["sdk"], f"{name} resolves differently from sdk"


def test_a_comparison_leaves_the_release_untouched(
    world: world_.World, surfaces: dict[str, Any]
) -> None:
    before = _release_state(world)

    _everywhere(
        surfaces,
        lambda surface: _compared(
            surface._a_compare(
                {"scope": "release"}, {"scope": "dataset"}, {"metric": "class_counts"}
            )
        ),
    )

    assert _release_state(world) == before


def test_the_cli_comparison_names_compatibility_deltas_and_overlap(world: world_.World) -> None:
    argv = ["analytics", "compare", "-p", world_.PROJECT, "--metric", "class_counts"]
    result = cli_run(world.root, *argv, "--baseline-release", world_.TAG)

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert lines[0].startswith("baseline: release ")
    assert lines[1].startswith("proposed: dataset ")
    assert "compatible: yes" in lines
    assert [line.split() for line in lines if line.startswith(("KEY", "lane", "sign"))] == [
        ["KEY", "FACET", "BASELINE", "PROPOSED", "DELTA"],
        ["lane", "-", "-", "2", "-"],
        ["sign", "-", "3", "3", "0"],
    ]
    assert any(line.startswith("shared (3 asset(s)): ") for line in lines)

    by_fold = cli_run(world.root, *argv, "--baseline-release", world_.TAG, "--split", "train")

    assert by_fold.exit_code == 0, by_fold.output
    refused = by_fold.stdout.splitlines()
    assert "compatible: no" in refused
    assert "  folds: true -> false" in refused


def test_the_cli_correction_says_what_it_creates_and_leaves_out(world: world_.World) -> None:
    with WorkspaceService.open(world.root) as workspace:
        BatchService(workspace).create(world.project_id, "open", world.assets[:1])
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=world.dataset_id)
        query = AnalyticsQuery(scope=scope, metric=AnalyticsMetric.CLASS_COUNTS)
        selection = AnalyticsService(workspace).query(query).selection
    assert selection is not None
    argv = ["analytics", "correct", selection.token, "--name", "fix"]

    planned = cli_run(world.root, *argv, "--dry-run")
    created = cli_run(world.root, *argv)
    nothing = cli_run(world.root, *argv, "--dry-run")
    refused = cli_run(world.root, *argv)

    assert [line.split() for line in planned.stdout.splitlines()] == [
        ["PARENT", "ASSETS", "NAME"],
        [str(world.batch_id), "2", "fix"],
    ]
    assert "Left out 1 asset(s): in_open_batch." in planned.stderr
    with WorkspaceService.open(world.root) as workspace:
        assert BatchService(workspace).get(UUID(created.stdout.strip())).name == "fix"
    assert "Created draft 'fix' with 2 asset(s)." in created.stderr
    assert nothing.exit_code == 0 and "Nothing to correct" in nothing.stderr
    assert refused.exit_code == 1 and "in_open_batch: 3" in refused.stderr


def _cli_compare(world: world_.World, project: str, *argv: str) -> dict[str, Any]:
    base = ["analytics", "compare", "-p", project, "--metric", "class_counts"]
    result = cli_run(world.root, *base, *argv, "--json")
    assert result.exit_code == 1, result.output
    return json.loads(result.stdout)["error"]


def _mcp_compare(project: str, **arguments: Any) -> dict[str, Any]:
    called = mcp_call("compare_analytics", project=project, metric="class_counts", **arguments)
    assert called.is_error is False and called.structured_content is not None, called
    return called.structured_content["error"]


def test_both_sides_are_validated_before_either_is_read(
    world: world_.World, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli = _cli_compare(
        world,
        world_.PROJECT,
        "--baseline-release",
        "no-such-tag",
        "--proposed-release",
        world_.TAG,
        "--proposed-selection",
        "t",
    )
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    mcp = _mcp_compare(
        world_.PROJECT, baseline_tag="no-such-tag", proposed_tag=world_.TAG, proposed_selection="t"
    )

    assert cli["code"] == mcp["code"] == "VALIDATION_ERROR"


def test_two_selection_sides_are_held_to_the_named_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = world_.build(tmp_path / "ws", "promoted")
    seeded_with_another_dataset(made)
    with WorkspaceService.open(made.root) as workspace:
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=made.named["other"])
        query = AnalyticsQuery(scope=scope, metric=AnalyticsMetric.CLASS_COUNTS)
        selection = AnalyticsService(workspace).query(query).selection
        assert selection is not None
        foreign = selection.token
        with pytest.raises(AnalyticsComparisonRefused):
            AnalyticsService(workspace).compare(
                AnalyticsComparisonQuery.model_validate(
                    {
                        "baseline": {"selection": foreign},
                        "proposed": {"selection": foreign},
                        "metric": "class_counts",
                        "project": made.project_id,
                    }
                )
            )
    sides = ("--baseline-selection", foreign, "--proposed-selection", foreign)
    arguments = {"baseline_selection": foreign, "proposed_selection": foreign}

    cli_missing = _cli_compare(made, "does-not-exist", *sides)
    cli_mismatch = _cli_compare(made, world_.PROJECT, *sides)
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(made.root))
    mcp_missing = _mcp_compare("does-not-exist", **arguments)
    mcp_mismatch = _mcp_compare(world_.PROJECT, **arguments)

    assert cli_missing["code"] == mcp_missing["code"] == "PROJECT_NOT_FOUND"
    assert cli_mismatch["code"] == mcp_mismatch["code"] == "ANALYTICS_COMPARISON_REFUSED"
