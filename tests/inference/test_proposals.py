"""Task-aware runs and one-image proposals: one plan, early refusals, atomic acceptance."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.inference.test_prelabel import (
    CAR,
    LANE,
    POST,
    SIGN,
    FakeProviderPool,
    Fixture,
    _both_shapes_fixture,
)

from visionset.inference import (
    DEFAULT_MINIMUM_CONFIDENCE,
    STUB_MODEL_ID,
    STUB_MULTI_REVISION,
    STUB_TEXT_REVISION,
    ProposalSet,
    ResolvedOffers,
    planned,
    pre_label,
    pre_label_recorded,
    propose,
)
from visionset.inference.providers import ProviderPool
from visionset.inference.weights import fetch_weights
from visionset.kernel import (
    AssetNotInJob,
    AssetNotWritable,
    GeometryNotProduced,
    InvalidAnnotation,
    JobNotFound,
    LabelClassNotInSchema,
    ProposalMismatch,
    ProposalStale,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.domain import (
    PRE_LABEL_PROMPT_KEY,
    PRE_LABEL_TASK_KEY,
    AcceptIntent,
    AssetProgress,
    BboxGeometry,
    ClassListPrompt,
    ComponentRole,
    ConnectionType,
    DerivationKind,
    GeometryType,
    InferenceComponent,
    InferenceConnection,
    InferenceProvenance,
    LabelClass,
    ModelCapability,
    OriginComponent,
    PredictedRegion,
    Proposal,
    ProposalOrigin,
    ServedCapability,
    ServedFamily,
    Task,
    TextPrompt,
    annotation_revision,
    pre_label_job_payload,
    proposal_id,
)
from visionset.kernel.services import (
    AnnotationService,
    InferenceConnectionService,
    ProposalService,
)

CLOSED_SET = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.CLASS_LIST,
            produces=frozenset({GeometryType.BBOX}),
        ),
        ServedCapability(
            task=Task.SEGMENT,
            prompt=ModelCapability.POINT_SUGGEST,
            produces=frozenset({GeometryType.POLYGON}),
        ),
    )
)
"""Boxes for a closed class list, polygons for a point: two questions that never cross."""

CLOSED_SET_BOX = InferenceProvenance(
    model_id="acme/detector",
    model_revision="abc123",
    task=Task.DETECT,
    prompt=ModelCapability.CLASS_LIST,
    runtime="http",
    minimum_confidence=DEFAULT_MINIMUM_CONFIDENCE,
)
"""How a box accepted from ``CLOSED_SET`` over the fixture's http connection was made."""


class OfferedPool(FakeProviderPool):
    """A scripted pool declaring ``family``, counting every runner it builds."""

    def __init__(self, family: ServedFamily, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self.family = family
        self.built = 0
        self.requests: list[object] = []

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        return super().get(connection, workspace_root=workspace_root)

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        return self.family


@pytest.fixture
def prelabel_fixture(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path)
    yield fixture
    fixture.close()


@pytest.fixture
def closed_set(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(
        tmp_path,
        "closed-set",
        regions=(
            PredictedRegion(
                label="Post", confidence=0.8, geometry=BboxGeometry(x=1, y=2, width=3, height=4)
            ),
            PredictedRegion(
                label="giraffe", confidence=0.9, geometry=BboxGeometry(x=1, y=2, width=3, height=4)
            ),
        ),
    )
    fixture.pool = OfferedPool(CLOSED_SET, regions=fixture.pool.regions)
    yield fixture
    fixture.close()


def _pool(fixture: Fixture) -> OfferedPool:
    assert isinstance(fixture.pool, OfferedPool)
    return fixture.pool


# --- what is refused before anything loads -------------------------------------


@pytest.mark.parametrize("task", [Task.POSE, Task.DEPTH])
def test_a_task_the_model_does_not_answer_is_refused_before_a_runner_is_built(
    closed_set: Fixture, task: Task
) -> None:
    common = {"connection_id": closed_set.connection.id, "task": task, "pool": closed_set.pool}
    with pytest.raises(UnsupportedTask):
        pre_label_recorded(closed_set.workspace, job_id=closed_set.job_id, **common)  # type: ignore[arg-type]
    with pytest.raises(UnsupportedTask):
        propose(
            closed_set.workspace,
            job_id=closed_set.job_id,
            asset_id=closed_set.assets[0],
            **common,  # type: ignore[arg-type]
        )

    assert _pool(closed_set).built == 0
    assert closed_set.workspace.job_queue.list() == []
    assert all(not closed_set.annotations_on(asset) for asset in closed_set.assets)


def test_every_cheap_refusal_of_a_proposal_comes_before_a_runner_is_built(
    closed_set: Fixture,
) -> None:
    for change, refusal in [
        ({"job_id": "unknown"}, JobNotFound),
        ({"asset_id": "unknown"}, AssetNotInJob),
        ({"class_geometries": {"post": frozenset({GeometryType.POLYGON})}}, GeometryNotProduced),
        ({"class_geometries": {"giraffe": frozenset({GeometryType.BBOX})}}, GeometryNotProduced),
        ({"geometries": frozenset({GeometryType.POLYGON})}, GeometryNotProduced),
        ({"prompt": ModelCapability.TEXT_DETECT}, UnsupportedPrompt),
    ]:
        arguments: dict[str, object] = {
            "job_id": closed_set.job_id,
            "asset_id": closed_set.assets[0],
            "connection_id": closed_set.connection.id,
            "pool": closed_set.pool,
        }
        arguments.update(
            {key: uuid4() if value == "unknown" else value for key, value in change.items()}
        )

        with pytest.raises(refusal):
            propose(closed_set.workspace, **arguments)  # type: ignore[arg-type]
        assert _pool(closed_set).built == 0


@pytest.mark.parametrize(
    ("task", "kind", "said"),
    [
        (Task.DETECT, ModelCapability.UNPROMPTED, "it is asked for detect with class_list"),
        (
            None,
            ModelCapability.TEXT_DETECT,
            "it is asked for detect with class_list; for segment with point_suggest",
        ),
    ],
)
def test_a_refused_prompt_names_only_the_prompts_each_task_is_asked_with(
    closed_set: Fixture, task: Task | None, kind: ModelCapability, said: str
) -> None:
    with pytest.raises(UnsupportedPrompt) as refused:
        planned(
            closed_set.workspace,
            batch_id=closed_set.batch.id,
            connection_id=closed_set.connection.id,
            task=task,
            prompt=kind,
            pool=closed_set.pool,  # type: ignore[arg-type]
        )
    assert str(refused.value).endswith(said)


def test_a_point_prompt_is_refused_for_a_schema_prompted_run(closed_set: Fixture) -> None:
    with pytest.raises(UnsupportedPrompt):
        planned(
            closed_set.workspace,
            batch_id=closed_set.batch.id,
            connection_id=closed_set.connection.id,
            prompt=ModelCapability.POINT_SUGGEST,
            pool=closed_set.pool,  # type: ignore[arg-type]
        )
    assert _pool(closed_set).built == 0


def test_only_the_classes_named_are_asked(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, "one-class", classes=(CAR, POST))
    fixture.pool = OfferedPool(CLOSED_SET)
    arguments = {
        "job_id": fixture.job_id,
        "asset_id": fixture.assets[0],
        "connection_id": fixture.connection.id,
        "pool": fixture.pool,
    }
    everything = propose(fixture.workspace, **arguments)  # type: ignore[arg-type]
    narrowed = propose(fixture.workspace, classes=["post"], **arguments)  # type: ignore[arg-type]

    assert everything.plan.asked == ("car", "post")
    assert narrowed.plan.asked == ("post",)
    assert fixture.pool.last_prompt == ClassListPrompt(classes=("post",))
    fixture.close()


# --- the plan is the run ---------------------------------------------------------


@pytest.mark.parametrize(
    ("task", "kind"), [(None, None), (Task.DETECT, None), (None, ModelCapability.CLASS_LIST)]
)
def test_the_plan_read_ahead_is_the_plan_the_run_asks_under(
    closed_set: Fixture, task: Task | None, kind: ModelCapability | None
) -> None:
    ahead = planned(
        closed_set.workspace,
        batch_id=closed_set.batch.id,
        connection_id=closed_set.connection.id,
        task=task,
        prompt=kind,
        pool=closed_set.pool,  # type: ignore[arg-type]
    )
    announced = []
    pre_label(
        closed_set.workspace,
        job_id=closed_set.job_id,
        connection_id=closed_set.connection.id,
        task=task,
        prompt=kind,
        on_plan=announced.append,
        pool=closed_set.pool,  # type: ignore[arg-type]
    )

    assert announced == [ahead]
    assert ahead.prompt is ModelCapability.CLASS_LIST
    assert ahead.tasks == (Task.DETECT,)
    assert [(one.name, one.geometries) for one in ahead.class_geometries] == [
        ("post", frozenset({GeometryType.BBOX}))
    ]
    assert closed_set.pool.last_prompt == ClassListPrompt(classes=ahead.asked)


def test_a_closed_set_answer_maps_case_insensitively_and_drops_and_counts_the_unknown(
    closed_set: Fixture,
) -> None:
    outcome = pre_label(
        closed_set.workspace,
        job_id=closed_set.job_id,
        connection_id=closed_set.connection.id,
        pool=closed_set.pool,  # type: ignore[arg-type]
    )

    written = closed_set.annotations_on(closed_set.assets[0])
    assert [(one.label_class, one.model_ref, one.confidence) for one in written] == [
        ("post", "acme/detector@abc123", 0.8)
    ]
    assert outcome.regions_discarded == len(closed_set.assets)


def test_the_legacy_text_run_sends_the_request_it_always_sent(
    prelabel_fixture: Fixture,
) -> None:
    sent = []

    class Recording(FakeProviderPool):
        def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
            runner = super().get(connection, workspace_root=workspace_root)
            predict = runner.predict  # type: ignore[attr-defined]

            def recording(request: object) -> object:
                sent.append(request)
                return predict(request)

            runner.predict = recording  # type: ignore[attr-defined]
            return runner

    pool = Recording()
    pre_label(
        prelabel_fixture.workspace,
        job_id=prelabel_fixture.job_id,
        connection_id=prelabel_fixture.connection.id,
        pool=pool,  # type: ignore[arg-type]
    )

    assert sent
    for request in sent:
        dumped = request.model_dump(mode="json")  # type: ignore[attr-defined]
        assert dumped["prompt"] == TextPrompt(phrases=("post",)).model_dump(mode="json")
        assert (dumped["task"], dumped["geometries"]) == (None, None)


def test_a_launch_naming_no_task_or_prompt_carries_the_payload_it_always_did() -> None:
    ids = (UUID(int=1), UUID(int=2), UUID(int=3))
    legacy = pre_label_job_payload(*ids, 0.35, False, None)
    named = pre_label_job_payload(
        *ids, 0.35, False, None, task=Task.DETECT, prompt=ModelCapability.CLASS_LIST
    )

    assert PRE_LABEL_TASK_KEY not in legacy and PRE_LABEL_PROMPT_KEY not in legacy
    assert (named[PRE_LABEL_TASK_KEY], named[PRE_LABEL_PROMPT_KEY]) == ("detect", "class_list")


# --- proposing writes nothing ---------------------------------------------------


def test_proposing_writes_nothing_and_says_what_it_was_made_against(closed_set: Fixture) -> None:
    asset = closed_set.assets[0]
    proposed = propose(
        closed_set.workspace,
        job_id=closed_set.job_id,
        asset_id=asset,
        connection_id=closed_set.connection.id,
        pool=closed_set.pool,  # type: ignore[arg-type]
    )

    assert [(one.label_class, one.label) for one in proposed.proposals] == [("post", "Post")]
    assert proposed.regions_discarded == 1
    assert (proposed.origin.schema_version, proposed.origin.model_revision) == (1, "abc123")
    assert proposed.origin.prompt is ModelCapability.CLASS_LIST
    assert not closed_set.annotations_on(asset)
    assert closed_set.job().progress[asset] is AssetProgress.UNANNOTATED


def test_a_proposal_below_the_floor_is_not_proposed(closed_set: Fixture) -> None:
    proposed = propose(
        closed_set.workspace,
        job_id=closed_set.job_id,
        asset_id=closed_set.assets[0],
        connection_id=closed_set.connection.id,
        minimum_confidence=0.85,
        pool=closed_set.pool,  # type: ignore[arg-type]
    )
    assert proposed.proposals == ()


def test_identical_regions_are_proposed_once(tmp_path: Path) -> None:
    box = BboxGeometry(x=1, y=2, width=3, height=4)
    twice = (PredictedRegion(label="post", confidence=0.8, geometry=box),) * 2
    fixture = Fixture(tmp_path, "twice", regions=twice)
    fixture.pool = OfferedPool(CLOSED_SET, regions=twice)
    try:
        proposed = _proposed(fixture)
    finally:
        fixture.close()
    assert len(proposed.proposals) == 1


def test_asking_the_same_model_again_marks_every_label_it_restates(tmp_path: Path) -> None:
    def post(x: float, label: str = "post") -> PredictedRegion:
        box = BboxGeometry(x=x, y=2, width=30, height=40)
        return PredictedRegion(label=label, confidence=0.8, geometry=box)

    fixture = Fixture(tmp_path, "twice", regions=(post(1), post(11)))
    try:
        fixture.pool = OfferedPool(CLOSED_SET, regions=fixture.pool.regions)
        assert _proposed(fixture).already_labeled == ()
        pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            pool=fixture.pool,  # type: ignore[arg-type]
        )
        before = fixture.annotations_on(fixture.assets[0])
        assert len(before) == 2

        again = _proposed(fixture)
        assert again.already_labeled == tuple(one.id for one in again.proposals)

        # A distinct object overlapping a stored one is still offered unmarked.
        fixture.pool = OfferedPool(CLOSED_SET, regions=(post(1), post(6), post(11)))
        crowded = _proposed(fixture)
        fresh = [one for one in crowded.proposals if one.id not in crowded.already_labeled]
        assert [one.geometry for one in fresh] == [post(6).geometry]

        # The mark refuses nothing: a deliberate selection is stored.
        chosen = [one for one in again.proposals if one.id == again.already_labeled[0]]
        accepted = ProposalService(fixture.workspace).accept(
            fixture.job_id, again.origin, chosen, intent=AcceptIntent.REVIEWED
        )
        assert len(accepted.written) == 1
        assert len(fixture.annotations_on(fixture.assets[0])) == 3
    finally:
        fixture.close()


def _proposed(fixture: Fixture, asset: UUID | None = None):  # type: ignore[no-untyped-def]
    return propose(
        fixture.workspace,
        job_id=fixture.job_id,
        asset_id=asset or fixture.assets[0],
        connection_id=fixture.connection.id,
        pool=fixture.pool,  # type: ignore[arg-type]
    )


def test_an_unreviewed_acceptance_enters_pre_labeled_once(closed_set: Fixture) -> None:
    proposed = _proposed(closed_set)
    service = ProposalService(closed_set.workspace)

    first = service.accept(closed_set.job_id, proposed.origin, proposed.proposals)
    again = service.accept(closed_set.job_id, proposed.origin, proposed.proposals)

    stored = closed_set.annotations_on(closed_set.assets[0])
    assert [one.id for one in first.written] == [one.id for one in proposed.proposals]
    assert [(one.provenance, one.model_ref, one.inference) for one in stored] == [
        ("model", "acme/detector@abc123", CLOSED_SET_BOX)
    ]
    assert closed_set.job().progress[closed_set.assets[0]] is AssetProgress.PRE_LABELED
    assert (again.written, again.already_accepted) == ((), 1)


def test_an_accepted_label_records_the_proposal_it_came_from(closed_set: Fixture) -> None:
    proposed = _proposed(closed_set)
    ProposalService(closed_set.workspace).accept(
        closed_set.job_id, proposed.origin, proposed.proposals
    )

    (stored,) = closed_set.annotations_on(closed_set.assets[0])
    assert stored.derivation is not None
    assert (stored.derivation.kind, stored.derivation.proposal_id) == (
        DerivationKind.MODEL_PROPOSAL,
        proposed.proposals[0].id,
    )
    assert stored.derivation.revision == annotation_revision(stored)
    assert stored.inference == CLOSED_SET_BOX


def test_a_reviewed_acceptance_lands_annotated_and_an_edit_keeps_how_it_was_made(
    closed_set: Fixture,
) -> None:
    asset = closed_set.assets[0]
    proposed = _proposed(closed_set)
    ProposalService(closed_set.workspace).accept(
        closed_set.job_id, proposed.origin, proposed.proposals, intent=AcceptIntent.REVIEWED
    )
    assert closed_set.job().progress[asset] is AssetProgress.ANNOTATED

    (accepted,) = closed_set.annotations_on(asset)
    moved = accepted.model_copy(
        update={"geometry": BboxGeometry(x=2, y=2, width=3, height=4), "inference": None}
    )
    AnnotationService(closed_set.workspace).update(closed_set.job_id, [moved])
    (edited,) = closed_set.annotations_on(asset)
    assert (edited.geometry, edited.inference) == (moved.geometry, CLOSED_SET_BOX)


def test_an_accepted_label_is_not_taken_for_its_unjudged_twin(closed_set: Fixture) -> None:
    asset = closed_set.assets[0]
    proposed = _proposed(closed_set)
    service = AnnotationService(closed_set.workspace)
    ProposalService(closed_set.workspace).accept(
        closed_set.job_id, proposed.origin, proposed.proposals
    )
    (shape,) = closed_set.annotations_on(asset)
    service.delete(closed_set.job_id, [shape.id])
    (twin,) = service.enter_unreviewed(
        closed_set.job_id, [shape.model_copy(update={"id": uuid4(), "derivation": None})]
    )
    ProposalService(closed_set.workspace).accept(
        closed_set.job_id, proposed.origin, proposed.proposals, intent=AcceptIntent.REVIEWED
    )

    service.delete(closed_set.job_id, [twin.id])
    assert closed_set.annotations_on(asset) == [shape]
    assert closed_set.job().progress[asset] is AssetProgress.ANNOTATED


def test_a_person_s_label_is_never_replaced(closed_set: Fixture) -> None:
    asset = closed_set.assets[0]
    proposed = _proposed(closed_set)
    closed_set.label_by_hand(asset)
    (by_hand,) = closed_set.annotations_on(asset)
    service = ProposalService(closed_set.workspace)

    with pytest.raises(AssetNotWritable):
        service.accept(closed_set.job_id, proposed.origin, proposed.proposals)
    assert closed_set.annotations_on(asset) == [by_hand]

    service.accept(
        closed_set.job_id, proposed.origin, proposed.proposals, intent=AcceptIntent.REVIEWED
    )
    assert by_hand in closed_set.annotations_on(asset)
    assert len(closed_set.annotations_on(asset)) == 2


@pytest.mark.parametrize(
    "edit",
    [{"geometry": BboxGeometry(x=9, y=9, width=3, height=4)}, {"task": Task.SEGMENT}],
)
def test_an_edited_proposal_is_not_recognised_and_nothing_is_written(
    closed_set: Fixture, edit: dict[str, object]
) -> None:
    proposed = _proposed(closed_set)
    (one,) = proposed.proposals
    moved = one.model_copy(update=edit)

    with pytest.raises(ProposalMismatch):
        ProposalService(closed_set.workspace).accept(closed_set.job_id, proposed.origin, [moved])
    assert not closed_set.annotations_on(closed_set.assets[0])


def test_an_acceptance_is_all_or_nothing(closed_set: Fixture) -> None:
    proposed = _proposed(closed_set)
    geometry = BboxGeometry(x=1, y=2, width=3, height=4)
    unwritable = Proposal(
        id=proposal_id(proposed.origin, label_class="lane", confidence=0.9, geometry=geometry),
        label_class="lane",
        confidence=0.9,
        geometry=geometry,
    )

    with pytest.raises(InvalidAnnotation):
        ProposalService(closed_set.workspace).accept(
            closed_set.job_id, proposed.origin, [*proposed.proposals, unwritable]
        )
    assert not closed_set.annotations_on(closed_set.assets[0])
    assert closed_set.job().progress[closed_set.assets[0]] is AssetProgress.UNANNOTATED


@pytest.mark.parametrize("intent", list(AcceptIntent))
def test_a_failure_after_a_write_inside_the_acceptance_leaves_nothing_behind(
    closed_set: Fixture, monkeypatch: pytest.MonkeyPatch, intent: AcceptIntent
) -> None:
    proposed = _proposed(closed_set)
    name = "add_accepted_in" if intent is AcceptIntent.REVIEWED else "enter_accepted_unreviewed_in"
    original = getattr(AnnotationService, name)

    def written_then_failed(
        self: AnnotationService, uow: object, *args: object, **kw: object
    ) -> None:
        original(self, uow, *args, **kw)
        assert uow.annotations.list(closed_set.assets[0])  # type: ignore[attr-defined]
        raise RuntimeError("the second write failed")

    monkeypatch.setattr(AnnotationService, name, written_then_failed)
    with pytest.raises(RuntimeError):
        ProposalService(closed_set.workspace).accept(
            closed_set.job_id, proposed.origin, proposed.proposals, intent=intent
        )
    assert not closed_set.annotations_on(closed_set.assets[0])
    assert closed_set.job().progress[closed_set.assets[0]] is AssetProgress.UNANNOTATED


def test_proposals_made_in_one_job_are_refused_in_another(closed_set: Fixture) -> None:
    proposed = _proposed(closed_set)
    with pytest.raises(ProposalMismatch):
        ProposalService(closed_set.workspace).accept(uuid4(), proposed.origin, proposed.proposals)
    assert not closed_set.annotations_on(closed_set.assets[0])


def test_a_proposal_from_a_deleted_connection_is_stale(closed_set: Fixture) -> None:
    proposed = _proposed(closed_set)
    InferenceConnectionService(closed_set.workspace).delete(closed_set.connection.id)

    with pytest.raises(ProposalStale):
        ProposalService(closed_set.workspace).accept(
            closed_set.job_id, proposed.origin, proposed.proposals
        )
    assert not closed_set.annotations_on(closed_set.assets[0])


def test_a_proposal_from_another_model_revision_is_stale(closed_set: Fixture) -> None:
    proposed = _proposed(closed_set)
    with closed_set.workspace.unit_of_work() as uow:
        uow.inference_connections.update(
            closed_set.connection.model_copy(update={"model_revision": "def456"})
        )

    with pytest.raises(ProposalStale):
        ProposalService(closed_set.workspace).accept(
            closed_set.job_id, proposed.origin, proposed.proposals
        )
    assert not closed_set.annotations_on(closed_set.assets[0])


def test_a_proposal_from_another_driver_is_stale(closed_set: Fixture) -> None:
    proposed = _proposed(closed_set)
    with closed_set.workspace.unit_of_work() as uow:
        uow.inference_connections.update(
            closed_set.connection.model_copy(update={"provider_id": "remote-sam"})
        )

    with pytest.raises(ProposalStale, match="remote-sam"):
        ProposalService(closed_set.workspace).accept(
            closed_set.job_id, proposed.origin, proposed.proposals
        )
    assert not closed_set.annotations_on(closed_set.assets[0])


def test_an_origin_naming_a_driver_the_connection_does_not_record_is_refused(
    closed_set: Fixture,
) -> None:
    """The id is not a signature, so a claimed driver is held to the stored row."""
    proposed = _proposed(closed_set)
    claimed = proposed.origin.model_copy(update={"runtime": "sam"})
    forged = [
        one.model_copy(
            update={
                "id": proposal_id(
                    claimed,
                    label_class=one.label_class,
                    confidence=one.confidence,
                    geometry=one.geometry,
                    task=one.task,
                )
            }
        )
        for one in proposed.proposals
    ]

    with pytest.raises(ProposalStale):
        ProposalService(closed_set.workspace).accept(closed_set.job_id, claimed, forged)
    assert not closed_set.annotations_on(closed_set.assets[0])


def test_a_proposal_for_other_pixels_is_stale(closed_set: Fixture) -> None:
    proposed = _proposed(closed_set)
    _real_pixels(closed_set)

    with pytest.raises(ProposalStale):
        ProposalService(closed_set.workspace).accept(
            closed_set.job_id, proposed.origin, proposed.proposals
        )


def test_a_proposal_against_an_earlier_pin_is_stale(closed_set: Fixture) -> None:
    proposed = _proposed(closed_set)
    closed_set.schemas.create_version(
        closed_set.project.id, [SIGN, POST, LANE, LabelClass(name="pole", geometries=("bbox",))]
    )
    closed_set.batches.repin(closed_set.batch.id)

    with pytest.raises(ProposalStale):
        ProposalService(closed_set.workspace).accept(
            closed_set.job_id, proposed.origin, proposed.proposals
        )


# --- the multi-task stand-in, end to end ----------------------------------------


def test_the_multi_task_stand_in_answers_each_question_in_its_own_shape(tmp_path: Path) -> None:
    fixture = Fixture(
        tmp_path,
        "multi",
        classes=(
            LabelClass(name="car", geometries=(GeometryType.BBOX,)),
            LabelClass(name="weather", geometries=(GeometryType.CLASSIFICATION_TAG,)),
            LabelClass(name="scene", geometries=(GeometryType.CLASSIFICATION_TAG,)),
        ),
        asset_size=(60, 48),
    )
    try:
        stub = fixture.connections.create(
            "multi",
            connection_type=ConnectionType.LOCAL,
            model_id=STUB_MODEL_ID,
            model_revision=STUB_MULTI_REVISION,
            device="cpu",
            precision="fp32",
        )
        fetch_weights(fixture.workspace, stub.id)
        pool = ProviderPool()
        _real_pixels(fixture)

        boxes = propose(
            fixture.workspace,
            job_id=fixture.job_id,
            asset_id=fixture.assets[0],
            connection_id=stub.id,
            pool=pool,
        )
        tags = propose(
            fixture.workspace,
            job_id=fixture.job_id,
            asset_id=fixture.assets[0],
            connection_id=stub.id,
            task=Task.CLASSIFY,
            pool=pool,
        )

        assert [(one.label_class, one.geometry.type) for one in boxes.proposals] == [
            ("car", GeometryType.BBOX)
        ]
        assert (tags.plan.prompt, tags.plan.asked) == (
            ModelCapability.UNPROMPTED,
            ("weather", "scene"),
        )
        assert tags.regions_discarded == 1
    finally:
        fixture.close()


@pytest.fixture
def phrased(tmp_path: Path) -> Iterator[tuple[Fixture, UUID, UUID]]:
    fixture = Fixture(
        tmp_path,
        "phrased",
        classes=(
            LabelClass(name="car", geometries=(GeometryType.BBOX,)),
            LabelClass(name="person", geometries=(GeometryType.BBOX,)),
            LabelClass(name="lane", geometries=(GeometryType.POLYGON,)),
        ),
        asset_size=(60, 48),
    )
    try:
        stubs = []
        for revision in (STUB_TEXT_REVISION, STUB_MULTI_REVISION):
            stub = fixture.connections.create(
                revision,
                connection_type=ConnectionType.LOCAL,
                model_id=STUB_MODEL_ID,
                model_revision=revision,
                device="cpu",
                precision="fp32",
            )
            fetch_weights(fixture.workspace, stub.id)
            stubs.append(stub.id)
        _real_pixels(fixture)
        yield fixture, stubs[0], stubs[1]
    finally:
        fixture.close()


def test_a_phrase_asks_for_its_class_and_the_proposal_keeps_the_phrase(
    phrased: tuple[Fixture, UUID, UUID],
) -> None:
    fixture, words, _ = phrased
    proposed = propose(
        fixture.workspace,
        job_id=fixture.job_id,
        asset_id=fixture.assets[0],
        connection_id=words,
        phrases={"automobile": "car"},
        pool=ProviderPool(),
    )

    assert sorted((one.label_class, one.label) for one in proposed.proposals) == [
        ("car", "automobile"),
        ("person", "person"),
    ]
    assert proposed.plan.asked == ("car", "person")
    assert proposed.origin.phrases == {"automobile": "car", "person": "person"}


def test_the_phrases_asked_are_part_of_a_proposals_identity(
    phrased: tuple[Fixture, UUID, UUID],
) -> None:
    fixture, words, _ = phrased

    def asked(phrases: dict[str, str] | None) -> ProposalSet:
        return propose(
            fixture.workspace,
            job_id=fixture.job_id,
            asset_id=fixture.assets[0],
            connection_id=words,
            phrases=phrases,
            pool=ProviderPool(),
        )

    def person_ids(proposed: ProposalSet) -> set[UUID]:
        return {one.id for one in proposed.proposals if one.label_class == "person"}

    first, again = asked({"automobile": "car"}), asked({" automobile": "car"})
    other, unphrased = asked({"sedan": "car"}), asked(None)

    assert first.origin == again.origin
    assert person_ids(first) == person_ids(again)
    assert person_ids(first).isdisjoint(person_ids(other) | person_ids(unphrased))
    assert unphrased.origin.phrases is None
    dropped = first.origin.model_copy(update={"phrases": None})
    with pytest.raises(ProposalMismatch):
        ProposalService(fixture.workspace).accept(fixture.job_id, dropped, list(first.proposals))
    accepted = ProposalService(fixture.workspace).accept(
        fixture.job_id, first.origin, list(first.proposals)
    )
    assert {one.id for one in accepted.written} == {one.id for one in first.proposals}


@pytest.fixture
def runners_built(monkeypatch: pytest.MonkeyPatch) -> list[UUID]:
    """Every connection a provider pool builds a runner for, whichever pool is asked."""
    built: list[UUID] = []
    get = ProviderPool.get

    def counting(self: ProviderPool, connection: InferenceConnection, **kwargs: object) -> object:
        built.append(connection.id)
        return get(self, connection, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(ProviderPool, "get", counting)
    return built


@pytest.mark.parametrize(
    ("phrases", "refusal"),
    [
        ({"bicycle": "bike"}, LabelClassNotInSchema),
        ({"road line": "lane"}, GeometryNotProduced),
        ({"Person": "car"}, UnsupportedPrompt),
    ],
    ids=["unknown class", "class not asked", "reads as another class"],
)
def test_a_phrase_the_pinned_schema_cannot_hold_is_refused(
    phrased: tuple[Fixture, UUID, UUID],
    phrases: dict[str, str],
    refusal: type[Exception],
    runners_built: list[UUID],
) -> None:
    fixture, words, _ = phrased
    with pytest.raises(refusal):
        propose(
            fixture.workspace,
            job_id=fixture.job_id,
            asset_id=fixture.assets[0],
            connection_id=words,
            phrases=phrases,
            pool=ProviderPool(),
        )
    assert runners_built == []


def test_phrases_are_refused_for_a_run_not_asked_with_words(
    phrased: tuple[Fixture, UUID, UUID], runners_built: list[UUID]
) -> None:
    fixture, _, closed_set = phrased
    with pytest.raises(UnsupportedPrompt, match="text_detect"):
        propose(
            fixture.workspace,
            job_id=fixture.job_id,
            asset_id=fixture.assets[0],
            connection_id=closed_set,
            phrases={"automobile": "car"},
            pool=ProviderPool(),
        )
    assert runners_built == []


def test_visual_prompt_is_refused_as_a_schema_prompt_before_a_runner_is_built(
    closed_set: Fixture,
) -> None:
    with pytest.raises(UnsupportedPrompt, match="visual_prompt"):
        propose(
            closed_set.workspace,
            job_id=closed_set.job_id,
            asset_id=closed_set.assets[0],
            connection_id=closed_set.connection.id,
            prompt=ModelCapability.VISUAL_PROMPT,
            pool=closed_set.pool,
        )
    assert _pool(closed_set).built == 0


def _real_pixels(fixture: Fixture) -> None:
    """Swap each asset's placeholder bytes for a real PNG the stand-in can open."""
    from io import BytesIO

    from PIL import Image

    with fixture.workspace.unit_of_work() as uow:
        for index, asset_id in enumerate(fixture.assets):
            buffer = BytesIO()
            Image.new("RGB", (60, 48), (index, 0, 0)).save(buffer, format="PNG")
            content_hash = fixture.workspace.blob_store.put(BytesIO(buffer.getvalue()))
            asset = uow.assets.get(asset_id)
            assert asset is not None
            uow.assets.update(asset.model_copy(update={"content_hash": content_hash}))


def test_a_run_records_which_task_made_each_shape_and_how_it_was_asked(tmp_path: Path) -> None:
    two_tasks = ServedFamily(
        offers=(
            ServedCapability(
                task=Task.DETECT,
                prompt=ModelCapability.TEXT_DETECT,
                produces=frozenset({GeometryType.BBOX}),
            ),
            ServedCapability(
                task=Task.SEGMENT,
                prompt=ModelCapability.TEXT_DETECT,
                produces=frozenset({GeometryType.POLYGON}),
            ),
        )
    )
    fixture = _both_shapes_fixture(tmp_path, "recorded")
    fixture.pool = OfferedPool(two_tasks, regions=fixture.pool.regions)
    try:
        pre_label(
            fixture.workspace,
            job_id=fixture.job_id,
            connection_id=fixture.connection.id,
            pool=fixture.pool,  # type: ignore[arg-type]
        )
        made = {
            (one.geometry.type, one.inference)
            for asset in fixture.assets
            for one in fixture.annotations_on(asset)
        }
    finally:
        fixture.close()

    def asked(task: Task) -> InferenceProvenance:
        return InferenceProvenance(
            model_id="acme/detector",
            model_revision="abc123",
            task=task,
            prompt=ModelCapability.TEXT_DETECT,
            runtime="http",
            minimum_confidence=DEFAULT_MINIMUM_CONFIDENCE,
        )

    assert made == {
        (GeometryType.BBOX, asked(Task.DETECT)),
        (GeometryType.POLYGON, asked(Task.SEGMENT)),
    }


def test_a_shape_two_offered_tasks_produce_is_attributed_to_neither() -> None:
    masks = ResolvedOffers(
        prompt=ModelCapability.UNPROMPTED,
        offers=tuple(
            ServedCapability(
                task=task,
                prompt=ModelCapability.UNPROMPTED,
                produces=frozenset({GeometryType.MASK}),
            )
            for task in (Task.SEGMENT, Task.SEMANTIC)
        ),
        produces=frozenset({GeometryType.MASK}),
    )
    assert masks.task_of(GeometryType.MASK) is None


DETECTOR_REVISION = "d1"


def _composite(fixture: Fixture) -> tuple[ProposalOrigin, list[Proposal], InferenceConnection]:
    """A detector-then-segmenter origin over the fixture's connection, with two proposals."""
    detector = InferenceConnectionService(fixture.workspace).create(
        "detector-stage",
        connection_type=ConnectionType.HTTP,
        model_id="acme/open-vocab",
        model_revision=DETECTOR_REVISION,
        endpoint_url="http://localhost:9",
    )
    single = _proposed(fixture).origin
    stages = (
        OriginComponent(
            connection_id=detector.id,
            component=InferenceComponent(
                role=ComponentRole.DETECTOR,
                model_id=detector.model_id,
                model_revision=DETECTOR_REVISION,
                task=Task.DETECT,
                prompt=ModelCapability.TEXT_DETECT,
                runtime=detector.recorded_runtime,
                parameters={"box_threshold": 0.35},
            ),
        ),
        OriginComponent(
            connection_id=fixture.connection.id,
            component=InferenceComponent(
                role=ComponentRole.SEGMENTER,
                model_id=fixture.connection.model_id,
                model_revision=fixture.connection.model_revision,
                task=Task.SEGMENT,
                prompt=ModelCapability.POINT_SUGGEST,
                runtime=single.runtime,
            ),
        ),
    )
    origin = ProposalOrigin.model_validate(single.model_dump() | {"components": stages})
    proposals = [
        Proposal(
            id=proposal_id(
                origin,
                label_class="post",
                confidence=0.8,
                geometry=BboxGeometry(x=index, y=2, width=3, height=4),
                task=Task.SEGMENT,
            ),
            label_class="post",
            confidence=0.8,
            geometry=BboxGeometry(x=index, y=2, width=3, height=4),
            task=Task.SEGMENT,
        )
        for index in (1, 20)
    ]
    return origin, proposals, detector


def test_a_composite_proposal_records_both_stages_through_selective_acceptance(
    closed_set: Fixture,
) -> None:
    origin, proposals, _ = _composite(closed_set)
    service = ProposalService(closed_set.workspace)

    service.accept(closed_set.job_id, origin, proposals[:1], intent=AcceptIntent.REVIEWED)
    again = service.accept(closed_set.job_id, origin, proposals, intent=AcceptIntent.REVIEWED)

    (first, second) = closed_set.annotations_on(closed_set.assets[0])
    assert again.already_accepted == 1
    assert first.inference == second.inference
    assert first.inference is not None
    assert [(one.role, one.model_id, one.model_revision) for one in first.inference.components] == [
        (ComponentRole.DETECTOR, "acme/open-vocab", DETECTOR_REVISION),
        (ComponentRole.SEGMENTER, "acme/detector", "abc123"),
    ]
    assert first.inference.components[0].parameters == {"box_threshold": 0.35}
    assert (first.inference.model_id, first.inference.model_revision) == ("acme/detector", "abc123")


def test_composite_provenance_survives_correction_and_removal_of_both_connections(
    closed_set: Fixture,
) -> None:
    origin, proposals, detector = _composite(closed_set)
    ProposalService(closed_set.workspace).accept(
        closed_set.job_id, origin, proposals, intent=AcceptIntent.REVIEWED
    )
    (label, _) = closed_set.annotations_on(closed_set.assets[0])
    recorded = label.inference

    corrected = label.model_copy(update={"geometry": BboxGeometry(x=9, y=9, width=5, height=5)})
    closed_set.annotations.update(closed_set.job_id, [corrected])
    connections = InferenceConnectionService(closed_set.workspace)
    connections.delete(detector.id)
    connections.delete(closed_set.connection.id)

    kept = {one.id: one for one in closed_set.annotations_on(closed_set.assets[0])}[label.id]
    assert kept.geometry == BboxGeometry(x=9, y=9, width=5, height=5)
    assert kept.inference == recorded
    assert recorded is not None and len(recorded.components) == 2


def test_a_composite_proposal_is_stale_when_the_detector_stage_moves(closed_set: Fixture) -> None:
    origin, proposals, detector = _composite(closed_set)
    with closed_set.workspace.unit_of_work() as uow:
        uow.inference_connections.update(detector.model_copy(update={"model_revision": "d2"}))

    with pytest.raises(ProposalStale, match="detector"):
        ProposalService(closed_set.workspace).accept(
            closed_set.job_id, origin, proposals, intent=AcceptIntent.REVIEWED
        )
    assert not closed_set.annotations_on(closed_set.assets[0])


def test_a_composite_proposal_is_stale_when_the_detector_connection_is_gone(
    closed_set: Fixture,
) -> None:
    origin, proposals, detector = _composite(closed_set)
    InferenceConnectionService(closed_set.workspace).delete(detector.id)

    with pytest.raises(ProposalStale):
        ProposalService(closed_set.workspace).accept(closed_set.job_id, origin, proposals)
    assert not closed_set.annotations_on(closed_set.assets[0])


def test_the_stages_are_part_of_a_proposals_identity(closed_set: Fixture) -> None:
    origin, proposals, _ = _composite(closed_set)
    swapped = ProposalOrigin.model_validate(
        origin.model_dump()
        | {
            "components": (
                origin.components[0].model_copy(
                    update={
                        "component": origin.components[0].component.model_copy(
                            update={"model_revision": "d9"}
                        )
                    }
                ),
                origin.components[1],
            )
        }
    )
    with pytest.raises(ProposalMismatch):
        ProposalService(closed_set.workspace).accept(closed_set.job_id, swapped, proposals)
    assert not closed_set.annotations_on(closed_set.assets[0])


def test_an_origin_records_phrases_only_for_a_text_prompted_model() -> None:
    for update in [
        {"phrases": {}},
        {"phrases": {"automobile": "car"}, "prompt": ModelCapability.CLASS_LIST},
        {
            "phrases": {"automobile": "car"},
            "components": (
                OriginComponent(
                    connection_id=UUID(int=1),
                    component=InferenceComponent(
                        role=ComponentRole.DETECTOR,
                        model_id="acme/detector",
                        model_revision="abc123",
                        task=Task.DETECT,
                        prompt=ModelCapability.TEXT_DETECT,
                    ),
                ),
                OriginComponent(
                    connection_id=UUID(int=1),
                    component=InferenceComponent(
                        role=ComponentRole.SEGMENTER,
                        model_id="acme/detector",
                        model_revision="abc123",
                        task=Task.SEGMENT,
                        prompt=ModelCapability.POINT_SUGGEST,
                    ),
                ),
            ),
        },
    ]:
        raw = {
            "job_id": UUID(int=10),
            "asset_id": UUID(int=11),
            "content_hash": "a" * 64,
            "schema_version": 2,
            "connection_id": UUID(int=1),
            "model_id": "acme/detector",
            "model_revision": "abc123",
            "model_ref": "acme/detector@abc123",
            "prompt": ModelCapability.TEXT_DETECT,
        }
        assert ProposalOrigin.read(raw | {"phrases": {"automobile": "car"}}).phrases
        with pytest.raises(ProposalMismatch):
            ProposalOrigin.read(raw | update)
