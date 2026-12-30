"""Review analytics (#1853): label verification, reported confidence and the review queue,
and the review state of assets (#1995).

Every expectation below is counted by hand from `_reviewed_world`'s docstring, not from the
code under test.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_analytics_service import _seeded
from tests.kernel.test_annotation_conformance import ANNOTATED, Fixture, _valid

from visionset.kernel import AnalyticsSelectionStale, AnalyticsTokenInvalid
from visionset.kernel.domain import (
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsStatus,
    Annotation,
    AssetProgress,
    BboxGeometry,
    DatasetMember,
    PolygonGeometry,
    QualityCode,
    decode_token,
    encode_token,
)
from visionset.kernel.services import AnalyticsService, QualityService

DATASET = AnalyticsScopeKind.DATASET
RELEASE = AnalyticsScopeKind.RELEASE
PREDICTIONS = (
    "needs predictions supplied by an explicit evaluation (job and predictions); none are stored"
)


class _World:
    def __init__(self, tmp_path: Path) -> None:
        self.fixture, (self.first, self.second, self.third, self.empty) = _seeded(tmp_path)
        self.service = AnalyticsService(self.fixture.workspace)
        self.ids: dict[str, UUID] = {}

    def query(self, metric: str, kind: AnalyticsScopeKind = DATASET, **knobs: Any) -> Any:
        scope_id = self.fixture.dataset_id if kind is DATASET else knobs.pop("scope_id")
        return self.service.query(
            AnalyticsQuery.model_validate(
                {"scope": {"kind": kind, "id": scope_id}, "metric": metric, **knobs}
            )
        )

    def assets(self, token: str) -> set[UUID]:
        return {ref.asset_id for ref in self.service.resolve_selection(token, limit=200).items}

    def store(self, name: str, annotation: Annotation) -> None:
        with self.fixture.workspace.unit_of_work() as uow:
            uow.annotations.add(annotation)
        self.ids[name] = annotation.id


def _model(asset_id: UUID, label_class: str, confidence: float | None, **at: float) -> Annotation:
    geometry: Any
    if label_class == "lane":
        geometry = PolygonGeometry(points=[(30.0, 30.0), (40.0, 30.0), (35.0, 38.0)])
    else:
        geometry = BboxGeometry(**{"x": 30.0, "y": 30.0, "width": 10.0, "height": 8.0, **at})
    return Annotation(
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=geometry,
        provenance="model",
        model_ref="detector@1",
        confidence=confidence,
        attributes={"tier": "a"},
    )


def _reviewed_world(tmp_path: Path) -> _World:
    """`_seeded`'s trunk, judged in its job, plus four labels nobody's job holds.

    Judged in the job (human): first sign, sign (same box), lane; second sign; third tag.
    Stored with no job:
    - second: a `sign` the model scored 0.3 (unreviewed), and a `lane` imported with 0.1;
    - third: a `lane` the model scored 0.75 (unreviewed);
    - empty: a `sign` the model wrote with no score (unreviewed).

    So 9 labels: 6 verified (5 human, 1 import), 3 unreviewed (all model); 2 scored model
    labels and 1 unscored; one duplicate pair (first's two signs, IoU 1.0).
    """
    world = _World(tmp_path)
    world.store("low", _model(world.second, "sign", 0.3))
    world.store(
        "imported",
        Annotation(
            asset_id=world.second,
            label_class="lane",
            schema_version=1,
            geometry=PolygonGeometry(points=[(1.0, 1.0), (9.0, 1.0), (5.0, 8.0)]),
            provenance="import",
            confidence=0.1,
            attributes={"tier": "a"},
        ),
    )
    world.store("lane", _model(world.third, "lane", 0.75))
    world.store("unscored", _model(world.empty, "sign", None))
    return world


def _rows(result: AnalyticsResult) -> list[tuple[str, str | None, int | float, int]]:
    return [(b.key, b.facet, b.value, b.assets) for b in result.buckets]


def test_label_verification_by_class_separates_verified_from_unreviewed(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)

    result = world.query("label_verification")

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.group_by == "class" and result.unit == "labels"
    assert _rows(result) == [
        ("lane", "unreviewed", 1, 1),
        ("lane", "verified", 2, 2),
        ("sign", "unreviewed", 2, 2),
        ("sign", "verified", 3, 2),
        ("tag", "verified", 1, 1),
    ]
    assert result.denominator is not None
    assert (result.denominator.name, result.denominator.value) == ("labels", 9)
    assert result.selection is not None and result.selection.assets == 4
    expected = {
        ("lane", "unreviewed"): {world.third},
        ("lane", "verified"): {world.first, world.second},
        ("sign", "unreviewed"): {world.second, world.empty},
        ("sign", "verified"): {world.first, world.second},
        ("tag", "verified"): {world.third},
    }
    for bucket in result.buckets:
        assert world.assets(bucket.selection.token) == expected[bucket.key, bucket.facet]


def test_label_verification_by_provenance_counts_human_model_and_import(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)

    result = world.query("label_verification", group_by="provenance")

    assert result.group_by == "provenance"
    assert _rows(result) == [
        ("human", "verified", 5, 3),
        ("import", "verified", 1, 1),
        ("model", "unreviewed", 3, 3),
    ]
    model = next(b for b in result.buckets if b.key == "model")
    assert world.assets(model.selection.token) == {world.second, world.third, world.empty}


def test_a_model_label_a_job_judged_is_verified(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    job = world.fixture.working(
        world.fixture.batches.create_correction(world.fixture.batch_id, "fix", [world.third]).id
    )
    world.fixture.annotations.add(job.id, [_model(world.third, "sign", 0.9, x=2.0, y=3.0)])
    world.fixture.jobs.mark(job.id, world.third, AssetProgress.ANNOTATED)

    rows = _rows(world.query("label_verification", group_by="provenance"))

    assert ("model", "verified", 1, 1) in rows
    assert ("model", "unreviewed", 3, 3) in rows


def test_confidence_distribution_reads_only_model_labels_as_reported(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)

    result = world.query("confidence_distribution", bins=4)

    assert result.unit == "model labels by reported confidence, not a calibrated probability"
    assert "probability" in (result.unit or "") and "not a calibrated" in (result.unit or "")
    assert result.histogram is not None
    assert result.histogram.edges == (0.0, 0.25, 0.5, 0.75, 1.0)
    assert result.histogram.counts == (0, 1, 0, 1)
    assert _rows(result) == [
        ("0", None, 0, 0),
        ("1", None, 1, 1),
        ("2", None, 0, 0),
        ("3", None, 1, 1),
    ]
    assert result.coverage is not None
    assert (result.coverage.total, result.coverage.measured, result.coverage.missing) == (3, 2, 1)
    assert result.denominator is not None and result.denominator.value == 2
    low, high = result.buckets[1], result.buckets[3]
    assert world.assets(low.selection.token) == {world.second}
    assert world.assets(high.selection.token) == {world.third}


def test_a_confidence_on_an_edge_falls_in_the_bin_it_opens(tmp_path: Path) -> None:
    world = _World(tmp_path)
    # 0.58 * 50 is 28.999999999999996: a multiply-and-truncate rule puts it a bin low.
    for score in (0.0, 0.5, 0.58, 1.0):
        world.store(str(score), _model(world.first, "sign", score))

    result = world.query("confidence_distribution", bins=50)

    assert result.histogram is not None
    counts = result.histogram.counts
    assert (counts[0], counts[25], counts[29], counts[49]) == (1, 1, 1, 1)
    assert sum(counts) == 4
    assert [b.key for b in result.buckets if b.value] == ["0", "25", "29", "49"]
    assert len(result.buckets) == 50


def test_the_review_queue_ranks_stored_signals_deterministically(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    world.store("at the threshold", _model(world.third, "sign", 0.5))
    with world.fixture.workspace.unit_of_work() as uow:
        signs = sorted(
            str(one.id) for one in uow.annotations.list(world.first) if one.label_class == "sign"
        )

    result = world.query("review_queue")

    assert result.unit == "review priority" and result.group_by is None
    assert _rows(result) == [
        (signs[0], "duplicate", 3.0, 1),
        (signs[1], "duplicate", 3.0, 1),
        (str(world.ids["low"]), "low_confidence", 1.7, 1),
        (str(world.ids["unscored"]), "unreviewed_model", 1.0, 1),
        (str(world.ids["at the threshold"]), "unreviewed_model", 0.5, 1),
        (str(world.ids["lane"]), "unreviewed_model", 0.25, 1),
    ]
    assert result.denominator is not None and result.denominator.value == 6
    owners = [world.first, world.first, world.second, world.empty, world.third, world.third]
    for bucket, owner in zip(result.buckets, owners, strict=True):
        assert world.assets(bucket.selection.token) == {owner}
    assert result.selection is not None
    assert world.assets(result.selection.token) == {
        world.first,
        world.second,
        world.empty,
        world.third,
    }


def test_the_review_queue_pages_by_cursor_in_rank_order(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    whole = [b.key for b in world.query("review_queue").buckets]

    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        page = world.query("review_queue", limit=2, cursor=cursor)
        assert len(page.buckets) <= 2
        seen += [b.key for b in page.buckets]
        pages += 1
        cursor = page.next_cursor
        if cursor is None:
            break
    assert (seen, pages) == (whole, 3)
    again = world.query("review_queue", limit=2)
    assert again.next_cursor == world.query("review_queue", limit=2).next_cursor


def test_a_forged_cursor_naming_no_entry_is_invalid(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    cursor = world.query("review_queue", limit=1).next_cursor
    document = decode_token(cursor or "")
    assert isinstance(document, dict)

    with pytest.raises(AnalyticsTokenInvalid):
        world.query("review_queue", limit=1, cursor=encode_token({**document, "after": "x/y"}))


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"confidence": 0.31}, id="confidence"),
        pytest.param({"provenance": "import", "model_ref": None}, id="provenance"),
    ],
)
def test_a_change_to_any_new_input_moves_the_dataset_revision(
    tmp_path: Path, change: dict[str, Any]
) -> None:
    world = _reviewed_world(tmp_path)
    before = world.query("confidence_distribution")
    token = before.buckets[0].selection.token

    with world.fixture.workspace.unit_of_work() as uow:
        stored = uow.annotations.get(world.ids["low"])
        assert stored is not None
        uow.annotations.update(stored.model_copy(update=change))

    after = world.query("confidence_distribution")
    assert after.scope.evidence_revision != before.scope.evidence_revision
    with pytest.raises(AnalyticsSelectionStale):
        world.service.resolve_selection(token)


def test_withdrawing_a_judgment_moves_the_revision_and_the_verification(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    before = world.query("label_verification")
    token = before.buckets[0].selection.token
    with world.fixture.workspace.unit_of_work() as uow:
        (job_id,) = {one.job_id for one in uow.annotations.list(world.first)}
        assert job_id is not None
        uow.set_asset_progress(
            job_id,
            world.first,
            expected=AssetProgress.ANNOTATED,
            progress=AssetProgress.PRE_LABELED,
            touched_at=datetime.now(UTC),
        )

    after = world.query("label_verification")

    assert after.scope.evidence_revision != before.scope.evidence_revision
    assert ("sign", "unreviewed", 4, 3) in _rows(after)
    with pytest.raises(AnalyticsSelectionStale):
        world.service.resolve_selection(token)


def test_over_a_release_only_reported_confidence_is_answered(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    release = world.fixture.releases.publish(world.fixture.dataset_id, "v1")
    trunk = world.query("confidence_distribution", bins=4)

    with executed_statements() as statements:
        frozen = world.query("confidence_distribution", RELEASE, scope_id=release.id, bins=4)
        refused = {
            metric: world.query(metric, RELEASE, scope_id=release.id)
            for metric in (
                "label_verification",
                "review_queue",
                "review_status_breakdown",
                "reviewed_negatives",
            )
        }
        world.assets(frozen.buckets[1].selection.token)
    writes = [
        s for s in statements if s.split(None, 1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}
    ]
    assert writes == []

    assert _rows(frozen) == _rows(trunk)
    assert frozen.histogram == trunk.histogram and frozen.coverage == trunk.coverage
    for result in refused.values():
        assert result.status is AnalyticsStatus.UNAVAILABLE
        assert result.reason and "release does not record who judged" in result.reason
        assert result.buckets == () and result.selection is None

    world.store("later", _model(world.first, "sign", 0.3))
    again = world.query("confidence_distribution", RELEASE, scope_id=release.id, bins=4)
    assert _rows(again) == _rows(frozen)
    assert again.scope.evidence_revision == str(release.id)
    assert world.assets(frozen.buckets[1].selection.token) == {world.second}


def test_a_release_token_for_a_dataset_only_metric_is_invalid(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    release = world.fixture.releases.publish(world.fixture.dataset_id, "v1")
    token = world.query("label_verification").buckets[0].selection.token
    document = decode_token(token)
    assert isinstance(document, dict)

    forged = encode_token({**document, "kind": "release", "id": str(release.id)})
    with pytest.raises(AnalyticsTokenInvalid):
        world.service.resolve_selection(forged)
    unbinned = decode_token(world.query("confidence_distribution").buckets[0].selection.token)
    assert isinstance(unbinned, dict) and unbinned["bins"] == 20


def test_the_new_metrics_keep_datasets_apart(tmp_path: Path) -> None:
    from tests.kernel.test_analytics_service import _other_dataset

    world = _reviewed_world(tmp_path)
    other = _other_dataset(world.fixture, tmp_path)
    mine = world.query("review_queue")
    theirs = world.service.query(
        AnalyticsQuery.model_validate(
            {"scope": {"kind": DATASET, "id": other}, "metric": "review_queue"}
        )
    )

    assert [b.facet for b in theirs.buckets] == ["duplicate", "duplicate"]
    assert len(mine.buckets) == 5
    document = decode_token(mine.buckets[0].selection.token)
    assert isinstance(document, dict)
    with pytest.raises(AnalyticsSelectionStale):
        world.service.resolve_selection(encode_token({**document, "id": str(other)}))


def test_an_ungrouped_metric_asked_for_a_grouping_is_unavailable(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    for metric in (
        "confidence_distribution",
        "review_queue",
    ):
        result = world.query(metric, group_by="class")

        assert result.status is AnalyticsStatus.UNAVAILABLE, metric
        assert result.reason == f"{metric} cannot be grouped by class", metric
        assert world.query("label_verification", group_by="split").status is (
            AnalyticsStatus.UNAVAILABLE
        ), metric


def test_metrics_that_need_predictions_are_unavailable_and_say_why(tmp_path: Path) -> None:
    world = _reviewed_world(tmp_path)
    for metric in (
        "disagreement",
        "class_confusion",
        "precision_recall",
    ):
        result = world.query(metric)

        assert result.status is AnalyticsStatus.UNAVAILABLE, metric
        assert result.reason == PREDICTIONS, metric
        catalogue = {info.name: info for info in world.service.list_metrics(result.scope)}
        assert catalogue[AnalyticsMetric(metric)].reason == PREDICTIONS, metric
        for served in ("label_verification", "confidence_distribution", "review_queue"):
            assert catalogue[AnalyticsMetric(served)].available


def test_the_review_metrics_write_nothing_and_reach_no_inference_port(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _reviewed_world(tmp_path)
    workspace_type = type(world.fixture.workspace)
    for name in ("job_queue", "image_processor", "point_cloud_processor", "point_samples"):

        def refuse(_: object, name: str = name) -> object:
            raise AssertionError(f"analytics reached {name}")

        monkeypatch.setattr(workspace_type, name, property(refuse))

    with executed_statements() as statements:
        for metric in ("label_verification", "confidence_distribution", "review_queue"):
            for mode in ("read", "compute"):
                result = world.query(metric, mode=mode)
                for bucket in result.buckets:
                    world.assets(bucket.selection.token)
    writes = [
        s for s in statements if s.split(None, 1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}
    ]
    assert writes == []


def test_a_label_queued_for_two_reasons_drills_and_pages_once_per_reason(tmp_path: Path) -> None:
    world = _World(tmp_path)
    world.store("unscored", _model(world.empty, "sign", None))
    world.store(
        "imported",
        Annotation(
            asset_id=world.empty,
            label_class="sign",
            schema_version=1,
            geometry=BboxGeometry(x=30.0, y=30.0, width=10.0, height=8.0),
            provenance="import",
            attributes={"tier": "a"},
        ),
    )
    unscored = str(world.ids["unscored"])

    walked: list[tuple[str, str | None, float | int]] = []
    cursor = None
    while True:
        page = world.query("review_queue", limit=1, cursor=cursor)
        assert len(page.buckets) == 1
        (entry,) = page.buckets
        walked.append((entry.key, entry.facet, entry.value))
        if entry.key == unscored:
            assert world.assets(entry.selection.token) == {world.empty}
        cursor = page.next_cursor
        if cursor is None:
            break

    whole = world.query("review_queue")
    assert walked == [(b.key, b.facet, b.value) for b in whole.buckets]
    assert len(walked) == len(set(walked)) == 5
    assert [(f, v) for k, f, v in walked if k == unscored] == [
        ("duplicate", 3.0),
        ("unreviewed_model", 1.0),
    ]
    assert sum(1 for _, facet, _ in walked if facet == "duplicate") == 4


class _Reviews:
    """Six dataset members, one per way of being reviewed or not.

    ``labeled`` carries a person's label and an unreviewed model's. ``emptied`` and ``twice``
    were settled with no label, ``twice`` also sitting unannotated in a later correction job.
    ``skipped`` was skipped,
    ``guessed`` carries only a model's label nobody reviewed, and ``untouched`` is in no job.
    """

    def __init__(self, tmp_path: Path) -> None:
        self.fixture = fixture = Fixture(tmp_path, images=6)
        self.labeled, self.emptied, self.twice, self.skipped, self.guessed, self.untouched = (
            fixture.assets
        )
        self.service = AnalyticsService(fixture.workspace)
        fixture.batches.remove_assets(fixture.batch_id, [self.guessed, self.untouched])
        job = fixture.working()
        fixture.annotations.add(job.id, [_valid(self.labeled, "sign")])
        fixture.jobs.mark(job.id, self.emptied, ANNOTATED)
        fixture.jobs.mark(job.id, self.twice, ANNOTATED)
        fixture.jobs.mark(job.id, self.skipped, AssetProgress.SKIPPED)
        fixture.jobs.complete(job.id)
        fixture.batches.complete(fixture.batch_id)
        again = fixture.batches.create_correction(fixture.batch_id, "again", [self.twice])
        assert fixture.working(again.id).progress[self.twice] is AssetProgress.UNANNOTATED
        with fixture.workspace.unit_of_work() as uow:
            uow.annotations.add(_model(self.guessed, "sign", 0.6))
            uow.annotations.add(_model(self.labeled, "sign", 0.6))
            for asset_id in fixture.assets:
                uow.dataset_members.add(
                    DatasetMember(dataset_id=fixture.dataset_id, asset_id=asset_id)
                )

    def query(self, metric: str, **knobs: Any) -> AnalyticsResult:
        return self.service.query(
            AnalyticsQuery.model_validate(
                {
                    "scope": {"kind": DATASET, "id": self.fixture.dataset_id},
                    "metric": metric,
                    **knobs,
                }
            )
        )

    def buckets(self, result: AnalyticsResult) -> list[tuple[str, set[UUID]]]:
        found = []
        for bucket in result.buckets:
            page = self.service.resolve_selection(bucket.selection.token, limit=200)
            assets = {ref.asset_id for ref in page.items}
            assert bucket.value == bucket.assets == page.total == len(assets)
            found.append((bucket.key, assets))
        assert result.selection is not None
        assert result.selection.assets == sum(len(assets) for _, assets in found)
        return found


def _denominators(result: AnalyticsResult) -> list[tuple[str, int]]:
    every = result.denominators or (result.denominator,)
    return [(one.name, one.value) for one in every if one is not None]


def test_review_status_and_negatives_follow_the_quality_reports_rule(tmp_path: Path) -> None:
    world = _Reviews(tmp_path)

    status = world.query("review_status_breakdown")
    negatives = world.query("reviewed_negatives")

    assert world.buckets(status) == [
        ("labeled", {world.labeled}),
        ("reviewed_empty", {world.emptied, world.twice}),
        ("unreviewed", {world.skipped, world.guessed, world.untouched}),
    ]
    assert _denominators(status) == [("assets", 6)]
    assert world.buckets(negatives) == [
        ("reviewed_empty", {world.emptied, world.twice}),
        ("unreviewed_empty", {world.skipped, world.untouched}),
    ]
    assert _denominators(negatives) == [("assets without labels", 4), ("assets", 6)]
    assert status.reason is None and negatives.reason is None

    quality = QualityService(world.fixture.workspace)
    missing = quality.assess_missing_annotations(world.fixture.dataset_id)
    assert (
        missing.labeled_assets,
        missing.reviewed_empty_assets,
        missing.unreviewed_assets,
    ) == tuple(bucket.value for bucket in status.buckets)
    report = quality.assess_dataset(world.fixture.dataset_id)
    (unlabeled,) = [one for one in report.issues if one.code is QualityCode.UNLABELED_ASSET]
    assert set(unlabeled.evidence) == {str(world.skipped), str(world.untouched)}


def test_a_class_filter_keeps_labelled_assets_and_says_why_no_negative_is_left(
    tmp_path: Path,
) -> None:
    world = _Reviews(tmp_path)
    signs = {"classes": ["sign"]}

    status = world.query("review_status_breakdown", filters=signs)
    negatives = world.query("reviewed_negatives", filters=signs)

    assert world.buckets(status) == [
        ("labeled", {world.labeled}),
        ("reviewed_empty", set()),
        ("unreviewed", {world.guessed}),
    ]
    assert _denominators(status) == [("assets", 2)]
    assert world.buckets(negatives) == [("reviewed_empty", set()), ("unreviewed_empty", set())]
    assert _denominators(negatives) == [("assets without labels", 0), ("assets", 2)]
    assert negatives.reason and "without labels" in negatives.reason


def test_reviewing_an_unlabeled_asset_moves_the_revision_and_stales_its_token(
    tmp_path: Path,
) -> None:
    world = _Reviews(tmp_path)
    before = world.query("reviewed_negatives")
    token = before.buckets[1].selection.token

    fixture = world.fixture
    late = fixture.batches.create(fixture.project.id, "late", [world.untouched])
    job = fixture.working(late.id)
    assert world.query("reviewed_negatives").scope.evidence_revision == (
        before.scope.evidence_revision
    )
    fixture.jobs.mark(job.id, world.untouched, ANNOTATED)

    after = world.query("reviewed_negatives")
    assert after.scope.evidence_revision != before.scope.evidence_revision
    assert [bucket.value for bucket in after.buckets] == [3, 1]
    with pytest.raises(AnalyticsSelectionStale):
        world.service.resolve_selection(token)


def test_an_emptied_member_is_a_reviewed_negative_only_once_somebody_settles_it(
    tmp_path: Path,
) -> None:
    world = _World(tmp_path)
    fixture = world.fixture

    def negatives() -> list[int]:
        return [bucket.value for bucket in world.query("reviewed_negatives").buckets]

    def emptied(asset_id: UUID, name: str) -> tuple[UUID, UUID]:
        batch = fixture.batches.create_correction(fixture.batch_id, name, [asset_id])
        job = fixture.working(batch.id)
        labels = fixture.annotations.for_asset(job.id, asset_id)
        fixture.annotations.delete(job.id, [one.id for one in labels])
        return batch.id, job.id

    assert negatives() == [1, 0]
    batch, job = emptied(world.second, "confirmed")
    assert negatives() == [1, 1], "an open correction proves nothing yet"
    token = world.query("reviewed_negatives").buckets[1].selection.token
    fixture.jobs.mark(job, world.second, ANNOTATED)
    fixture.jobs.complete(job)
    assert negatives() == [1, 1]
    fixture.batches.complete(batch)
    assert negatives() == [2, 0]
    with pytest.raises(AnalyticsSelectionStale):
        world.service.resolve_selection(token)

    batch, job = emptied(world.third, "skipped")
    fixture.jobs.mark(job, world.third, AssetProgress.SKIPPED)
    fixture.jobs.complete(job)
    fixture.batches.complete(batch)
    assert negatives() == [2, 1]
    batch, _ = emptied(world.first, "deleted")
    fixture.batches.delete(batch, confirm=True)
    assert negatives() == [2, 2]
    assert [one.value for one in world.query("review_status_breakdown").buckets] == [0, 2, 2]
