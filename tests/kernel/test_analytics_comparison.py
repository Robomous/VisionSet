"""Comparing two analytics sides (#1854): exact deltas, honest incompatibilities, no half answer.

Four promoted assets, as `test_analytics_service._seeded` lays them out:

| asset  | labels           |
| ------ | ---------------- |
| first  | sign, sign, lane |
| second | sign             |
| third  | tag              |
| empty  | none             |
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from tests.kernel.test_analytics_review import _reviewed_world
from tests.kernel.test_analytics_service import _other_dataset, _seeded
from tests.kernel.test_annotation_conformance import _CLASSES, Fixture, _valid

from visionset.kernel import (
    AnalyticsComparisonRefused,
    AnalyticsScopeUnsupported,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
)
from visionset.kernel.domain import (
    ANALYTICS_MAX_SELECTION_DEPTH,
    ANALYTICS_MAX_TOKEN_LENGTH,
    AnalyticsComparison,
    AnalyticsComparisonQuery,
    AnalyticsComparisonSide,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsStatus,
    LabelClass,
    SplitRecipe,
    decode_token,
    read_selection,
    selection_token,
)
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.services import AnalyticsService
from visionset.kernel.services._analytics_comparison import _order, deltas

DATASET = AnalyticsScopeKind.DATASET
RELEASE = AnalyticsScopeKind.RELEASE


def _scope(kind: AnalyticsScopeKind, scope_id: UUID) -> dict[str, Any]:
    return {"scope": {"kind": kind, "id": scope_id}}


def _token(token: str) -> dict[str, Any]:
    return {"selection": token}


def _compare(
    fixture: Fixture, baseline: dict[str, Any], proposed: dict[str, Any], **knobs: object
) -> AnalyticsComparison:
    query = AnalyticsComparisonQuery.model_validate(
        {"baseline": baseline, "proposed": proposed, "metric": "class_counts", **knobs}
    )
    return AnalyticsService(fixture.workspace).compare(query)


def _query(fixture: Fixture, kind: AnalyticsScopeKind, scope_id: UUID, **knobs: object) -> Any:
    return AnalyticsService(fixture.workspace).query(
        AnalyticsQuery.model_validate(
            {"scope": {"kind": kind, "id": scope_id}, "metric": "class_counts", **knobs}
        )
    )


def _rows(comparison: AnalyticsComparison) -> list[tuple[Any, ...]]:
    return [(one.key, one.baseline, one.proposed, one.delta) for one in comparison.deltas]


def _resolved(fixture: Fixture, token: str) -> set[UUID]:
    page = AnalyticsService(fixture.workspace).resolve_selection(token, limit=200)
    return {one.asset_id for one in page.items}


def _bucket(result: AnalyticsResult, key: str) -> str:
    (found,) = [one for one in result.buckets if one.key == key]
    return found.selection.token


def _add_sign(fixture: Fixture, asset_id: UUID) -> None:
    with fixture.workspace.unit_of_work() as uow:
        uow.annotations.add(_valid(asset_id, "sign"))


def _without_computed_at(comparison: AnalyticsComparison) -> dict[str, Any]:
    document = comparison.model_dump(mode="json")
    for side in ("baseline", "proposed"):
        document[side]["scope"].pop("computed_at")
    return document


def test_two_releases_compare_bucket_for_bucket(tmp_path: Path) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    v1 = fixture.releases.publish(fixture.dataset_id, "v1")
    _add_sign(fixture, second)
    v2 = fixture.releases.publish(fixture.dataset_id, "v2")

    found = _compare(fixture, _scope(RELEASE, v1.id), _scope(RELEASE, v2.id))

    assert found.compatible and found.incompatibilities == ()
    assert _rows(found) == [("lane", 1, 1, 0), ("sign", 3, 4, 1), ("tag", 1, 1, 0)]
    assert found.baseline.scope.id == v1.id and found.proposed.scope.id == v2.id
    assert found.baseline.buckets == _query(fixture, RELEASE, v1.id).buckets
    assert found.overlap.shared.assets == 4
    assert (found.overlap.only_baseline.assets, found.overlap.only_proposed.assets) == (0, 0)
    assert _resolved(fixture, found.overlap.shared.token) == {first, second, third, empty}
    assert _resolved(fixture, found.overlap.only_baseline.token) == set()


def test_the_trunk_compares_with_the_release_it_moved_on_from(tmp_path: Path) -> None:
    fixture, (first, second, _third, _empty) = _seeded(tmp_path)
    v1 = fixture.releases.publish(fixture.dataset_id, "v1")
    _add_sign(fixture, first)

    found = _compare(fixture, _scope(RELEASE, v1.id), _scope(DATASET, fixture.dataset_id))

    assert found.compatible
    assert _rows(found) == [("lane", 1, 1, 0), ("sign", 3, 4, 1), ("tag", 1, 1, 0)]
    assert _resolved(fixture, _bucket(found.proposed, "sign")) == {first, second}


def test_two_selections_narrow_each_side_to_their_own_assets(tmp_path: Path) -> None:
    fixture, (first, second, third, _empty) = _seeded(tmp_path)
    trunk = _query(fixture, DATASET, fixture.dataset_id)
    signs, tags = _bucket(trunk, "sign"), _bucket(trunk, "tag")

    found = _compare(fixture, _token(signs), _token(tags))

    assert found.compatible
    assert _rows(found) == [
        ("lane", 1, None, None),
        ("sign", 3, None, None),
        ("tag", None, 1, None),
    ]
    assert found.baseline.coverage is not None and found.baseline.coverage.total == 2
    assert found.baseline.selection is not None
    assert _resolved(fixture, found.baseline.selection.token) == {first, second}
    assert _resolved(fixture, _bucket(found.baseline, "lane")) == {first}
    assert decode_token(_bucket(found.baseline, "lane"))["within"] == signs
    assert (found.overlap.shared.assets, found.overlap.only_baseline.assets) == (0, 2)
    assert _resolved(fixture, found.overlap.only_baseline.token) == {first, second}
    assert _resolved(fixture, found.overlap.only_proposed.token) == {third}


def test_a_selection_compares_with_the_scope_it_came_from(tmp_path: Path) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    signs = _bucket(_query(fixture, DATASET, fixture.dataset_id), "sign")

    found = _compare(fixture, _scope(DATASET, fixture.dataset_id), _token(signs))

    assert _rows(found) == [
        ("lane", 1, 1, 0),
        ("sign", 3, 3, 0),
        ("tag", 1, None, None),
    ]
    assert found.overlap.shared.assets == 2
    assert _resolved(fixture, found.overlap.shared.token) == {first, second}
    assert _resolved(fixture, found.overlap.only_baseline.token) == {third, empty}
    assert found.overlap.only_proposed.assets == 0


def test_a_schema_and_class_change_is_reported_and_withholds_every_delta(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    v1 = fixture.releases.publish(fixture.dataset_id, "v1")
    extra = LabelClass.model_validate({"name": "zebra", "geometries": ["bbox"]})
    fixture.schemas.create_version(fixture.project.id, [*_CLASSES, extra])

    found = _compare(fixture, _scope(RELEASE, v1.id), _scope(DATASET, fixture.dataset_id))

    assert not found.compatible
    fields = {one.field: one for one in found.incompatibilities}
    assert set(fields) == {"schema_version", "classes"}
    assert (fields["schema_version"].baseline, fields["schema_version"].proposed) == ("1", "2")
    assert "zebra" in (fields["classes"].proposed or "")
    assert "zebra" not in (fields["classes"].baseline or "")
    assert [one.delta for one in found.deltas] == [None, None, None]
    assert [one.baseline for one in found.deltas] == [1, 3, 1]


def test_folds_on_one_side_only_do_not_matter_to_a_question_without_folds(tmp_path: Path) -> None:
    fixture, (first, *_) = _seeded(tmp_path)
    split = fixture.releases.publish(
        fixture.dataset_id, "v1", split=SplitRecipe(train=1.0, val=0.0, test=0.0)
    )

    _add_sign(fixture, first)

    found = _compare(fixture, _scope(RELEASE, split.id), _scope(DATASET, fixture.dataset_id))

    assert found.compatible and found.incompatibilities == ()
    assert _rows(found) == [("lane", 1, 1, 0), ("sign", 3, 4, 1), ("tag", 1, 1, 0)]


@pytest.mark.parametrize(
    "question",
    [
        {"metric": "split_breakdown"},
        {"metric": "split_leakage"},
        {"group_by": "split"},
        {"filters": {"splits": ["train"]}},
    ],
)
def test_folds_on_one_side_only_refuse_a_question_that_uses_folds(
    tmp_path: Path, question: dict[str, Any]
) -> None:
    fixture, _ = _seeded(tmp_path)
    split = fixture.releases.publish(
        fixture.dataset_id, "v1", split=SplitRecipe(train=1.0, val=0.0, test=0.0)
    )

    found = _compare(
        fixture,
        _scope(RELEASE, split.id),
        _scope(DATASET, fixture.dataset_id),
        **question,
    )

    assert found.baseline.status is AnalyticsStatus.AVAILABLE
    assert found.proposed.status is AnalyticsStatus.UNAVAILABLE
    fields = [(one.field, one.baseline, one.proposed) for one in found.incompatibilities]
    assert fields == [("status", "available", "unavailable"), ("folds", "true", "false")]
    assert all(one.delta is None and one.proposed is None for one in found.deltas)
    if question == {"metric": "split_breakdown"}:
        assert [one.key for one in found.deltas] == ["test", "train", "val"]


def test_histogram_edges_and_partial_coverage_are_reported(tmp_path: Path) -> None:
    fixture, (first, second, _third, _empty) = _seeded(tmp_path)
    v1 = fixture.releases.publish(fixture.dataset_id, "v1")
    with fixture.workspace.unit_of_work() as uow:
        for asset_id, size in ((first, (500, 400)), (second, (None, None))):
            asset = uow.assets.get(asset_id)
            assert asset is not None
            uow.assets.update(asset.model_copy(update={"width": size[0], "height": size[1]}))

    found = _compare(
        fixture,
        _scope(RELEASE, v1.id),
        _scope(DATASET, fixture.dataset_id),
        metric="image_dimensions",
        bins=2,
    )

    fields = {one.field: one for one in found.incompatibilities}
    assert set(fields) == {"histogram.edges", "coverage"}
    assert (fields["coverage"].baseline, fields["coverage"].proposed) == ("4/4", "3/4")
    assert [one.key for one in found.deltas] == ["0", "1"]
    assert all(one.delta is None for one in found.deltas)


def test_a_stale_token_fails_the_whole_comparison(tmp_path: Path) -> None:
    fixture, (first, *_rest) = _seeded(tmp_path)
    v1 = fixture.releases.publish(fixture.dataset_id, "v1")
    signs = _bucket(_query(fixture, DATASET, fixture.dataset_id), "sign")
    _add_sign(fixture, first)

    for baseline, proposed in (
        (_scope(RELEASE, v1.id), _token(signs)),
        (_token(signs), _scope(RELEASE, v1.id)),
    ):
        with pytest.raises(AnalyticsSelectionStale):
            _compare(fixture, baseline, proposed)


def test_a_token_minted_by_a_comparison_goes_stale_with_its_side(tmp_path: Path) -> None:
    fixture, (first, *_rest) = _seeded(tmp_path)
    v1 = fixture.releases.publish(fixture.dataset_id, "v1")
    found = _compare(fixture, _scope(RELEASE, v1.id), _scope(DATASET, fixture.dataset_id))
    _add_sign(fixture, first)

    with pytest.raises(AnalyticsSelectionStale):
        _resolved(fixture, found.overlap.only_proposed.token)
    assert _resolved(fixture, _bucket(found.baseline, "sign")) == {first, *_rest[:1]}


@pytest.mark.parametrize("token", ["not-a-token", "a" * (ANALYTICS_MAX_TOKEN_LENGTH + 1)])
def test_an_invalid_token_fails_the_whole_comparison(tmp_path: Path, token: str) -> None:
    fixture, _ = _seeded(tmp_path)

    with pytest.raises(AnalyticsTokenInvalid):
        _compare(fixture, _scope(DATASET, fixture.dataset_id), _token(token))


def test_a_token_whose_nesting_would_overflow_the_limit_is_refused_before_measuring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    classes = [f"{i:02d}{'x' * NAME_MAX_LENGTH}"[:NAME_MAX_LENGTH] for i in range(16)]
    whole = _query(fixture, DATASET, fixture.dataset_id, filters={"classes": classes})
    assert whole.selection is not None
    assert len(whole.selection.token) <= ANALYTICS_MAX_TOKEN_LENGTH

    _measuring_fails(monkeypatch)

    with pytest.raises(AnalyticsTokenInvalid, match="nest each side's selection token"):
        _compare(
            fixture,
            _token(whole.selection.token),
            _scope(DATASET, fixture.dataset_id),
            filters={"classes": classes},
        )


def test_two_side_tokens_whose_overlap_token_would_overflow_are_refused_before_measuring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    classes = [f"{i:02d}{'y' * NAME_MAX_LENGTH}"[:NAME_MAX_LENGTH] for i in range(9)]
    whole = _query(fixture, DATASET, fixture.dataset_id, filters={"classes": classes})
    token = whole.selection.token
    assert len(token) * 2 < ANALYTICS_MAX_TOKEN_LENGTH < len(token) * 8 // 3
    _measuring_fails(monkeypatch)

    with pytest.raises(AnalyticsTokenInvalid, match="nest each side's selection token"):
        _compare(fixture, _token(token), _token(token))


def _chained(fixture: Fixture, depth: int) -> str:
    """A selection token nesting ``depth`` tokens, each minted by comparing the one before."""
    token = _bucket(_query(fixture, DATASET, fixture.dataset_id), "sign")
    for _ in range(depth - 1):
        found = _compare(fixture, _scope(DATASET, fixture.dataset_id), _token(token))
        token = _bucket(found.proposed, "sign")
    return token


def test_selection_nesting_is_bounded_before_anything_is_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, (first, second, *_rest) = _seeded(tmp_path)
    deepest = _chained(fixture, ANALYTICS_MAX_SELECTION_DEPTH)
    assert _resolved(fixture, deepest) == {first, second}
    forged = selection_token(
        read_selection(deepest).model_copy(update={"within": deepest})  # type: ignore[union-attr]
    )
    _measuring_fails(monkeypatch)

    with pytest.raises(AnalyticsTokenInvalid, match="side's selection token may nest"):
        _compare(fixture, _scope(DATASET, fixture.dataset_id), _token(deepest))
    with pytest.raises(AnalyticsTokenInvalid, match="nests more than"):
        _resolved(fixture, forged)


def _measuring_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("measured before refusing")

    monkeypatch.setattr(AnalyticsService, "_answer", refuse)
    monkeypatch.setattr(AnalyticsService, "_selected", refuse)


def test_sides_of_two_projects_are_refused_before_measuring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    other = _other_dataset(fixture, tmp_path)
    foreign = _query(fixture, DATASET, other).selection.token
    _measuring_fails(monkeypatch)

    for proposed in (_scope(DATASET, other), _token(foreign)):
        with pytest.raises(AnalyticsComparisonRefused):
            _compare(fixture, _scope(DATASET, fixture.dataset_id), proposed)


def test_sides_outside_the_named_project_are_refused(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    other = _other_dataset(fixture, tmp_path)
    foreign = _query(fixture, DATASET, other).selection.token
    other_project = fixture.datasets.get(other).project_id

    with pytest.raises(AnalyticsComparisonRefused, match="another project than the one named"):
        _compare(fixture, _token(foreign), _token(foreign), project=fixture.project.id)
    found = _compare(fixture, _token(foreign), _token(foreign), project=other_project)
    assert found.compatible


def _result(keys: list[str]) -> AnalyticsResult:
    bucket = {"value": 1, "assets": 1, "selection": {"token": "t", "assets": 1}}
    return AnalyticsResult.model_validate(
        {
            "scope": {
                "kind": "dataset",
                "id": str(uuid4()),
                "evidence_revision": "r",
                "computed_at": "2026-01-01T00:00:00Z",
            },
            "metric": "class_counts",
            "status": "available",
            "buckets": [{"key": key, **bucket} for key in keys],
        }
    )


def test_delta_order_is_total_whatever_order_the_keys_arrive_in() -> None:
    keys = ["1", "01", "001", "10", "2", "b", "a"]
    expected = ["001", "01", "1", "2", "10", "a", "b"]

    for arrived in (keys, keys[::-1]):
        assert sorted(arrived, key=_order) == expected
        rows = deltas(_result(arrived), _result(arrived[::-1]), compatible=True)
        assert [one.key for one in rows] == expected


def test_a_view_side_is_reserved(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)

    with pytest.raises(AnalyticsScopeUnsupported):
        _compare(
            fixture,
            _scope(AnalyticsScopeKind.VIEW, uuid4()),
            _scope(DATASET, fixture.dataset_id),
        )


def test_a_side_names_exactly_one_scope_or_selection() -> None:
    for side in (
        {},
        {"scope": {"kind": "dataset", "id": str(uuid4())}, "selection": "t"},
    ):
        with pytest.raises(ValidationError):
            AnalyticsComparisonSide.model_validate(side)
            pytest.fail(f"{side!r} was accepted")


def test_a_comparison_is_deterministic(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    v1 = fixture.releases.publish(fixture.dataset_id, "v1")
    signs = _bucket(_query(fixture, DATASET, fixture.dataset_id), "sign")
    sides = (_scope(RELEASE, v1.id), _token(signs))

    first, again = _compare(fixture, *sides), _compare(fixture, *sides)

    assert _without_computed_at(first) == _without_computed_at(again)


def test_faceted_buckets_compare_by_key_and_facet(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    fixture = world.fixture
    signs = _bucket(_query(fixture, DATASET, fixture.dataset_id), "sign")

    found = _compare(
        fixture, _scope(DATASET, fixture.dataset_id), _token(signs), metric="label_verification"
    )

    assert found.compatible
    rows = {(one.key, one.facet): (one.baseline, one.proposed, one.delta) for one in found.deltas}
    assert len(rows) == len(found.deltas)
    assert rows[("sign", "verified")] == (3, 3, 0)
    assert rows[("sign", "unreviewed")] == (2, 2, 0)
    assert rows[("lane", "unreviewed")] == (1, None, None)
    assert [one.key for one in found.deltas] == sorted(one.key for one in found.deltas)


def test_a_review_queue_is_reported_as_incomparable(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    dataset = _scope(DATASET, world.fixture.dataset_id)

    found = _compare(world.fixture, dataset, dataset, metric="review_queue")

    assert [(one.field, one.baseline, one.proposed) for one in found.incompatibilities] == [
        ("metric", "review_queue", "review_queue")
    ]
    assert found.deltas and all(one.delta is None for one in found.deltas)
    assert found.baseline.buckets == found.proposed.buckets
