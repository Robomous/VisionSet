"""CorrectionService: an analytics selection becomes one correction batch per original batch."""

from __future__ import annotations

import contextlib
import threading
from pathlib import Path
from uuid import UUID

import pytest
from tests.kernel.test_annotation_conformance import Fixture, _valid

from visionset.kernel import AnalyticsTokenInvalid, InvalidName, NothingToCorrect
from visionset.kernel.domain import (
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AssetProgress,
    BatchState,
    CorrectionPlan,
    DatasetMember,
    FrameOccurrence,
    correction_names,
)
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.services import AnalyticsService, CorrectionService, WorkspaceService
from visionset.kernel.services import correction_service as module

TIMEOUT_SECONDS = 30.0


class World:
    """Six labeled assets: `first` (0-2) and `second` (3-4) promoted, 5 a member no log names."""

    def __init__(self, tmp_path: Path) -> None:
        self.fixture = Fixture(tmp_path, images=6)
        batches = self.fixture.batches
        self.assets = self.fixture.assets
        batches.remove_assets(self.fixture.batch_id, self.assets[3:])
        self.first = self.fixture.batch_id
        self.second = batches.create(self.fixture.project.id, "second", self.assets[3:5]).id
        for batch_id in (self.first, self.second):
            job = self.fixture.working(batch_id)
            held = batches.get(batch_id).asset_ids
            self.fixture.annotations.add(job.id, [_valid(one, "sign") for one in held])
            self.fixture.close_out(job, batch_id)
        self.corrections = CorrectionService(self.fixture.workspace)

    def add_unrecorded_member(self) -> None:
        with self.fixture.workspace.unit_of_work() as uow:
            uow.annotations.add(_valid(self.assets[5], "sign"))
            uow.dataset_members.add(
                DatasetMember(dataset_id=self.fixture.dataset_id, asset_id=self.assets[5])
            )

    def token(self, release: UUID | None = None) -> str:
        scope = AnalyticsScopeRef(
            kind=AnalyticsScopeKind.DATASET if release is None else AnalyticsScopeKind.RELEASE,
            id=release or self.fixture.dataset_id,
        )
        found = AnalyticsService(self.fixture.workspace).query(
            AnalyticsQuery(scope=scope, metric=AnalyticsMetric.CLASS_COUNTS)
        )
        assert found.selection is not None
        return found.selection.token

    def drafts(self) -> list[UUID]:
        found = self.fixture.batches.list(self.fixture.project.id)
        return [batch.id for batch in found if batch.state is BatchState.DRAFT]


@pytest.fixture()
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def _left(value: object) -> dict[str, int]:
    return {one.reason.value: one.asset_count for one in value.left_out}  # type: ignore[attr-defined]


def _planned(plan: CorrectionPlan) -> list[tuple[UUID, str, str, int]]:
    return [(b.parent_batch_id, b.parent_name, b.name, b.asset_count) for b in plan.batches]


def test_a_selection_across_batches_becomes_one_correction_per_original_batch(
    world: World,
) -> None:
    token = world.token()
    plan = world.corrections.plan(token, " fix ")

    assert plan.can_create and plan.asset_count == 5 and plan.left_out == ()
    assert _planned(plan) == [
        (world.first, "first", "fix - first", 3),
        (world.second, "second", "fix - second", 2),
    ]
    assert world.drafts() == []

    created = world.corrections.create(token, " fix ")

    assert [(b.parent_batch_id, b.name, b.asset_ids) for b in created.batches] == [
        (world.first, "fix - first", world.assets[:3]),
        (world.second, "fix - second", world.assets[3:5]),
    ]
    assert world.drafts() == [batch.id for batch in created.batches]

    # The same selection sent again finds everything in an open batch.
    again = world.corrections.plan(token, "fix")
    assert not again.can_create and again.batches == () and _left(again) == {"in_open_batch": 5}
    with pytest.raises(NothingToCorrect, match="in_open_batch: 5"):
        world.corrections.create(token, "fix")
    assert len(world.drafts()) == 2

    # An ordinary correction from here on: seeded with the labels already there.
    child = created.batches[1]
    job = world.fixture.working(child.id)
    assert set(job.progress.values()) == {AssetProgress.ANNOTATED}
    assert [a.label_class for a in world.fixture.annotations.for_asset(job.id, world.assets[3])]
    assert world.fixture.batches.get(child.id).parent_batch_id == world.second


def test_each_ineligible_asset_is_left_out_under_the_first_reason_that_applies(
    world: World,
) -> None:
    """Over a release, whose members can have left the dataset since."""
    fixture = world.fixture
    world.add_unrecorded_member()
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    token = world.token(release.id)
    fixture.datasets.remove_asset(fixture.dataset_id, world.assets[0])
    # Asset 0 is in the open batch too, and is still counted as out of the dataset.
    fixture.batches.create(fixture.project.id, "open", [world.assets[0], world.assets[1]])

    plan = world.corrections.plan(token, "fix")
    created = world.corrections.create(token, "fix")

    left_out = {"not_in_dataset": 1, "no_original_batch": 1, "in_open_batch": 1}
    assert plan.asset_count == 6
    assert _left(plan) == _left(created) == left_out
    assert [b.asset_ids for b in created.batches] == [[world.assets[2]], world.assets[3:5]]
    assert fixture.releases.get(release.id) == release
    assert fixture.releases.verify(release.id)


def test_one_original_batch_keeps_the_name_and_a_bad_request_is_refused(world: World) -> None:
    for asset_id in world.assets[3:5]:
        world.fixture.datasets.remove_asset(world.fixture.dataset_id, asset_id)
    token = world.token()

    assert _planned(world.corrections.plan(token, "fix")) == [(world.first, "first", "fix", 3)]
    for act in (world.corrections.plan, world.corrections.create):
        with pytest.raises(InvalidName):
            act(token, "  ")
        with pytest.raises(AnalyticsTokenInvalid):
            act("garbage", "fix")
    assert world.drafts() == []


def test_an_asset_seen_at_several_occurrences_is_one_asset(world: World) -> None:
    seen = AnalyticsService(world.fixture.workspace).resolve_selection(world.token()).items
    with world.fixture.workspace.unit_of_work() as uow:
        (source, *_) = uow.sources.list(world.fixture.project.id)
        for position, asset_id in enumerate([ref.asset_id for ref in seen] * 2):
            uow.frame_occurrences.add(
                FrameOccurrence(
                    source_id=source.id, position=position, timestamp=None, asset_id=asset_id
                )
            )
    token = world.token()

    page = AnalyticsService(world.fixture.workspace).resolve_selection(token)
    assert (page.total, page.assets) == (10, 5)
    assert world.corrections.plan(token, "fix").asset_count == 5


def test_a_failure_on_a_later_batch_leaves_none(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = world.token()
    with world.fixture.workspace.unit_of_work() as uow:
        repository = type(uow.batches)
    real, seen = repository.add, []

    def failing(self: object, entity: object) -> object:
        seen.append(entity)
        if len(seen) == 2:
            raise RuntimeError("the second batch cannot be written")
        return real(self, entity)

    monkeypatch.setattr(repository, "add", failing)
    with pytest.raises(RuntimeError):
        world.corrections.create(token, "fix")
    monkeypatch.undo()

    assert len(seen) == 2 and world.drafts() == []


def test_of_two_overlapping_creates_one_takes_the_assets(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each caller is held after its derivation until the other had its chance to derive too.

    With the write lock taken first the second cannot derive while the first is open, so the
    wait times out and it then finds the first one's batches. Without it both derive alike.
    """
    token = world.token()
    both_derived = threading.Barrier(2)
    real = CorrectionService._derive

    def held(self: CorrectionService, *arguments: object) -> object:
        found = real(self, *arguments)  # type: ignore[arg-type]
        with contextlib.suppress(threading.BrokenBarrierError):
            both_derived.wait(timeout=1.0)
        return found

    monkeypatch.setattr(module.CorrectionService, "_derive", held)
    outcomes: list[object] = []

    def send() -> None:
        with WorkspaceService.open(world.fixture.root) as other:
            try:
                outcomes.append(CorrectionService(other).create(token, "fix"))
            except NothingToCorrect as exc:
                outcomes.append(exc)

    threads = [threading.Thread(target=send) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(TIMEOUT_SECONDS)
        assert not thread.is_alive()

    assert sorted(type(one).__name__ for one in outcomes) == [
        "CreatedCorrections",
        "NothingToCorrect",
    ]
    assert len(world.drafts()) == 2


def test_names_stay_distinct_and_within_the_limit() -> None:
    long = "p" * NAME_MAX_LENGTH
    for name, parents, expected in (
        ("fix", ["a"], ("fix",)),
        ("fix", ["a", "b"], ("fix - a", "fix - b")),
        ("fix", ["a", "A", "a"], ("fix - a", "fix - A (2)", "fix - a (3)")),
        ("fix", ["line\nbreak", "b"], ("fix - line break", "fix - b")),
        ("fix", [long, long], (f"fix - {long[:249]}", f"fix - {long[:245]} (2)")),
        (long, ["a", "b"], (long, f"{long[:251]} (2)")),
    ):
        names = correction_names(name, parents)
        assert names == expected, name
        assert all(len(one) <= NAME_MAX_LENGTH for one in names)
        assert len(set(names)) == len(parents)
