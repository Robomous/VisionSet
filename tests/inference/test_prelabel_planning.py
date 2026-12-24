"""Planning a pre-label run: which batches it answers, which schema it reads, what it touches."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.inference.test_prelabel import (
    BOXES,
    CAR,
    LANE,
    POLYGONS,
    POST,
    FakeProviderPool,
    Fixture,
)

from visionset.inference.prelabel import (
    SCHEMA_PROMPTS,
    PreLabelPlan,
    planned,
    unsupported_prompt_message,
)
from visionset.kernel import (
    BatchNotFound,
    BatchNotInAnnotation,
    GeometryNotProduced,
    InferenceConnectionNotSetUp,
    SchemaHasNoDetectableClass,
    SchemaNotFound,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.domain import (
    AssetProgress,
    BatchState,
    InferenceConnection,
    ServedFamily,
    Task,
)
from visionset.kernel.services import BatchService, ProjectService


class UntouchablePool:
    """A pool a plan must never reach: the refusal under test comes first."""

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        raise AssertionError("the pool was consulted before the batch and schema checks")

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        raise AssertionError("planning must never build a model")


class NotSetUpPool:
    """What the resident pool answers for a local connection whose weights are absent."""

    def __init__(self) -> None:
        self.served_calls = 0

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        self.served_calls += 1
        raise InferenceConnectionNotSetUp(f"{connection.name!r} has no weights here yet")

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        raise AssertionError("planning must never build a model")


class BuildSpyPool(FakeProviderPool):
    def __init__(self) -> None:
        super().__init__()
        self.built = 0

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        return super().get(connection, workspace_root=workspace_root)


@pytest.fixture
def fixture(tmp_path: Path) -> Iterator[Fixture]:
    made = Fixture(tmp_path)
    yield made
    made.close()


def _draft(fixture: Fixture, name: str = "draft") -> UUID:
    assets = [fixture._asset(f"{name}-{seed}") for seed in range(2)]
    return fixture.batches.create(fixture.project.id, name, assets).id


def _plan(fixture: Fixture, batch_id: UUID, pool: Any = None, **kwargs: Any) -> PreLabelPlan:
    return planned(
        fixture.workspace,
        batch_id=batch_id,
        connection_id=fixture.connection.id,
        pool=pool or fixture.pool,
        **kwargs,
    )


def _complete(fixture: Fixture) -> None:
    for asset_id in fixture.assets:
        fixture.mark(asset_id, AssetProgress.SKIPPED)
    fixture.jobs.complete(fixture.job_id)
    fixture.batches.complete(fixture.batch.id)


def test_a_draft_is_planned_provisionally_against_the_active_schema(fixture: Fixture) -> None:
    draft = _draft(fixture)

    plan = _plan(fixture, draft)

    assert (plan.asked, plan.schema_version, plan.schema_pinned) == (("post",), 1, False)
    assert fixture.batches.get(draft).state is BatchState.DRAFT


def test_an_approved_batch_is_planned_against_its_pin(fixture: Fixture) -> None:
    approved = _draft(fixture, "approved")
    fixture.batches.approve(approved)

    plan = _plan(fixture, approved)

    assert (plan.asked, plan.schema_version, plan.schema_pinned) == (("post",), 1, True)


def test_an_open_batch_is_planned_as_before(fixture: Fixture) -> None:
    plan = _plan(fixture, fixture.batch.id)

    assert (plan.asked, plan.produces, plan.schema_pinned) == (("post",), BOXES, True)


def test_a_narrowing_version_moves_a_draft_plan_and_leaves_a_pinned_one(fixture: Fixture) -> None:
    approved = _draft(fixture, "approved")
    fixture.batches.approve(approved)
    draft = _draft(fixture)
    before = _plan(fixture, draft)

    fixture.schemas.create_version(fixture.project.id, [POST, CAR], allow_destructive=True)

    after = _plan(fixture, draft)
    pinned = _plan(fixture, approved)
    assert (before.schema_version, before.asked) == (1, ("post",))
    assert (after.schema_version, after.asked) == (2, ("post", "car"))
    assert (pinned.schema_version, pinned.asked) == (1, ("post",))
    assert fixture.batches.get(draft).schema_version is None


def test_a_draft_of_a_project_with_no_schema_is_refused_before_the_connection(
    fixture: Fixture,
) -> None:
    bare = ProjectService(fixture.workspace).create("no-schema")
    draft = BatchService(fixture.workspace).create(bare.id, "draft", [])

    with pytest.raises(SchemaNotFound):
        _plan(fixture, draft.id, UntouchablePool())


def test_an_unknown_batch_is_refused_before_the_connection(fixture: Fixture) -> None:
    with pytest.raises(BatchNotFound):
        _plan(fixture, uuid4(), UntouchablePool())


def test_a_completed_batch_is_refused_before_the_connection(fixture: Fixture) -> None:
    _complete(fixture)

    with pytest.raises(BatchNotInAnnotation, match="'completed'"):
        _plan(fixture, fixture.batch.id, UntouchablePool())


def test_a_connection_without_weights_is_refused_after_the_batch_is_found_plannable(
    fixture: Fixture,
) -> None:
    pool = NotSetUpPool()

    with pytest.raises(InferenceConnectionNotSetUp):
        _plan(fixture, _draft(fixture), pool)

    assert pool.served_calls == 1


@pytest.mark.parametrize(
    ("kwargs", "refusal"),
    [
        ({"geometries": POLYGONS}, GeometryNotProduced),
        ({"task": Task.POSE}, UnsupportedTask),
    ],
)
def test_an_unanswerable_selection_is_refused_on_a_draft(
    fixture: Fixture, kwargs: dict[str, object], refusal: type[Exception]
) -> None:
    with pytest.raises(refusal):
        _plan(fixture, _draft(fixture), **kwargs)


def test_a_point_prompt_connection_is_refused_on_a_draft(fixture: Fixture) -> None:
    with pytest.raises(UnsupportedPrompt) as refused:
        _plan(fixture, _draft(fixture), FakeProviderPool(kind="segmenter"))

    assert str(refused.value) == unsupported_prompt_message(fixture.connection.name)
    assert all(kind.value in str(refused.value) for kind in SCHEMA_PROMPTS)


def test_a_draft_whose_active_schema_has_nothing_askable_is_refused(fixture: Fixture) -> None:
    fixture.schemas.create_version(fixture.project.id, [LANE], allow_destructive=True)

    with pytest.raises(SchemaHasNoDetectableClass):
        _plan(fixture, _draft(fixture))


def test_planning_runs_no_model_and_changes_nothing(fixture: Fixture) -> None:
    draft = _draft(fixture)
    pool = BuildSpyPool()

    def snapshot() -> tuple[object, ...]:
        return (
            fixture.batches.get(draft),
            fixture.batches.get(fixture.batch.id),
            fixture.batches.jobs(draft),
            fixture.job(),
            fixture.workspace.job_queue.list(),
            [fixture.annotations_on(asset_id) for asset_id in fixture.assets],
            fixture.schemas.list_versions(fixture.project.id),
        )

    before = snapshot()
    _plan(fixture, draft, pool)
    _plan(fixture, fixture.batch.id, pool)

    assert snapshot() == before
    assert (pool.built, pool.calls) == (0, 0)
