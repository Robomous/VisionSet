"""How an accepted label was derived: recorded with it, kept through edits, read back later."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError
from tests.inference.test_track_proposals import Clip, box, car
from tests.kernel.test_interpolation_service import START_BOX, World

from visionset.kernel import InvalidAnnotation
from visionset.kernel.domain import (
    Annotation,
    AssociationParameters,
    BboxGeometry,
    ConnectionType,
    Derivation,
    DerivationKind,
    DerivationSeed,
    InferenceProvenance,
    ProposalStatus,
    annotation_revision,
    changed_seeds,
    derived,
    edited_since_derived,
    proposal_status,
    stale_dependents,
)
from visionset.kernel.services import AnnotationService, TrackService, WorkspaceService

REVISION = "ab" * 32


def _seed(**overrides: object) -> DerivationSeed:
    return DerivationSeed.model_validate(
        {"annotation_id": uuid4(), "occurrence_id": uuid4(), "revision": REVISION} | overrides
    )


def _interpolation(**overrides: object) -> Derivation:
    return Derivation.model_validate(
        {
            "kind": DerivationKind.INTERPOLATION,
            "proposal_id": uuid4(),
            "occurrence_id": uuid4(),
            "seeds": (_seed(), _seed()),
            "algorithm": "linear_v1",
            "parameters": {"timing": "position", "fraction": 0.5},
            "revision": REVISION,
        }
        | overrides
    )


def _label(**overrides: object) -> Annotation:
    return Annotation.model_validate(
        {
            "asset_id": uuid4(),
            "label_class": "car",
            "schema_version": 1,
            "geometry": BboxGeometry(x=1, y=1, width=2, height=2),
            "provenance": "human",
        }
        | overrides
    )


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


@pytest.mark.parametrize(
    "overrides",
    [
        {"seeds": (_seed(),)},
        {"occurrence_id": None},
        {"revision": "not-a-digest"},
        {"algorithm": "v" * 65},
        {"parameters": {"prompt": "a red car"}},
        {"parameters": {"note": "free text with spaces"}},
        {"parameters": {"fraction": float("nan")}},
    ],
    ids=[
        "one-seed",
        "no-occurrence",
        "bad-revision",
        "overlong-algorithm",
        "prompt-parameter",
        "free-text-value",
        "nan",
    ],
)
def test_a_malformed_record_cannot_be_constructed(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _interpolation(**overrides)


def test_a_seed_is_named_once() -> None:
    seed = _seed()
    with pytest.raises(ValidationError, match="once"):
        _interpolation(seeds=(seed, seed))


def test_a_propagation_names_a_seed_and_needs_its_inference() -> None:
    with pytest.raises(ValidationError, match="at least one keyframe"):
        Derivation(
            kind=DerivationKind.PROPAGATION,
            proposal_id=uuid4(),
            occurrence_id=uuid4(),
            revision=REVISION,
        )
    record = Derivation(
        kind=DerivationKind.PROPAGATION,
        proposal_id=uuid4(),
        occurrence_id=uuid4(),
        seeds=(_seed(),),
        revision=REVISION,
    )
    with pytest.raises(ValidationError, match="inference"):
        _label(provenance="model", model_ref="acme/x@1", derivation=record)


def test_an_import_carries_no_record_and_a_models_record_needs_its_inference() -> None:
    with pytest.raises(ValidationError, match="imported"):
        _label(provenance="import", derivation=_interpolation())
    model_record = Derivation(
        kind=DerivationKind.MODEL_PROPOSAL, proposal_id=uuid4(), revision=REVISION
    )
    with pytest.raises(ValidationError, match="inference"):
        _label(provenance="model", model_ref="acme/x@1", derivation=model_record)
    with pytest.raises(ValueError, match="inference"):
        derived(
            _label(provenance="model", model_ref="acme/x@1"),
            kind=DerivationKind.TRACK_PROPOSAL,
            proposal_id=uuid4(),
            occurrence_id=uuid4(),
        )


def test_a_record_round_trips_through_the_store(world: World) -> None:
    clip = world.clip((0, 1, 2))
    job = world.working(clip.batch_id)
    label = derived(
        _label(
            asset_id=clip.at(1).asset_id,
            provenance="model",
            model_ref="acme/det@r1",
            inference=InferenceProvenance(model_id="acme/det", model_revision="r1"),
        ),
        kind=DerivationKind.TRACK_PROPOSAL,
        proposal_id=uuid4(),
        occurrence_id=clip.at(1).id,
        algorithm="greedy_iou_v1",
        parameters={"iou_threshold": 0.5, "max_gap": 2, "strict": True, "mode": "x", "whole": 3.0},
    )
    with world.workspace.unit_of_work() as uow:
        stamped = label.model_copy(update={"job_id": job.id})
        (written,) = uow.annotations.add_many([stamped])

    world.workspace.close()
    reopened = WorkspaceService.open(world.workspace.root)
    with reopened.unit_of_work() as uow:
        (stored,) = uow.annotations.list(clip.at(1).asset_id)
    reopened.close()

    assert stored == written
    assert stored.derivation == label.derivation
    assert stored.derivation is not None
    assert stored.derivation.parameters == {
        "iou_threshold": 0.5,
        "max_gap": 2,
        "strict": True,
        "mode": "x",
        "whole": 3,
    }
    assert type(stored.derivation.parameters["strict"]) is bool


def test_an_accepted_interpolation_records_its_keyframes_and_stays_readable(
    world: World,
) -> None:
    clip = world.clip((0, 1, 2, 3))
    job = world.working(clip.batch_id)
    start, end = world.boxes(job, clip, 0, 3)
    proposed = world.interpolation.propose(job.id, start, end)
    first = proposed.proposals[0]

    world.interpolation.accept(job.id, proposed.origin, [first])

    (stored,) = world.stored(first.asset_id)
    record = stored.derivation
    assert record is not None
    assert (record.kind, record.proposal_id, record.occurrence_id) == (
        DerivationKind.INTERPOLATION,
        first.id,
        first.occurrence_id,
    )
    assert [(s.annotation_id, s.occurrence_id, s.revision) for s in record.seeds] == [
        (start.annotation_id, start.occurrence_id, start.revision),
        (end.annotation_id, end.occurrence_id, end.revision),
    ]
    assert record.algorithm == "linear_v1"
    assert record.parameters == {"timing": "timestamp", "fraction": first.fraction}
    assert not edited_since_derived(stored)

    keyframe = world.annotations.get(start.annotation_id)
    moved = BboxGeometry(x=1.0, y=1.0, width=3.0, height=3.0)
    world.annotations.update(job.id, [keyframe.model_copy(update={"geometry": moved})])
    world.annotations.update(
        job.id, [stored.model_copy(update={"geometry": START_BOX, "derivation": None})]
    )

    (edited,) = world.stored(first.asset_id)
    assert edited.derivation == record, "an edit keeps the record, it never rewrites it"
    assert edited_since_derived(edited)
    current = {one: world.annotations.get(one) for one in (start.annotation_id, end.annotation_id)}
    (changed,) = changed_seeds(record, current)
    assert changed.annotation_id == start.annotation_id
    assert changed.revision == start.revision != annotation_revision(current[start.annotation_id])
    assert (
        changed_seeds(record, {end.annotation_id: current[end.annotation_id]}) == record.seeds[:1]
    )


@pytest.fixture
def clip(tmp_path: Path) -> Iterator[Clip]:
    made = Clip(tmp_path)
    made.answer({0: (car(0.0),), 1: (car(0.5),), 2: (car(1.0),), 3: (car(1.5),), 5: (car(2.5),)})
    yield made
    made.workspace.close()


def test_an_accepted_track_box_records_its_run_and_survives_a_model_change(clip: Clip) -> None:
    parameters = AssociationParameters(iou_threshold=0.4, max_gap=1)
    proposed = clip.propose(parameters=parameters)
    (track,) = proposed.tracks
    TrackService(clip.workspace).accept_proposals(clip.job_id, proposed.origin, proposed.tracks)
    annotations = AnnotationService(clip.workspace)
    frame = track.frames[0]
    (stored,) = annotations.for_asset(clip.job_id, frame.asset_id)

    record = stored.derivation
    assert record is not None
    assert record.revision == annotation_revision(stored)
    assert not edited_since_derived(stored)
    assert (record.kind, record.proposal_id, record.occurrence_id, record.seeds) == (
        DerivationKind.TRACK_PROPOSAL,
        track.id,
        frame.occurrence_id,
        (),
    )
    assert record.algorithm == proposed.origin.algorithm
    assert record.parameters == {
        "iou_threshold": 0.4,
        "max_gap": 1,
        "minimum_track_length": 1,
        "mode": proposed.origin.mode.value,
        "minimum_confidence": proposed.origin.minimum_confidence,
    }
    assert stored.inference is not None
    assert (stored.inference.model_revision, stored.inference.runtime) == (
        "abc123",
        proposed.origin.runtime,
    )

    clip.connections.delete(clip.connection.id)
    clip.connections.create(
        "detector",
        connection_type=ConnectionType.HTTP,
        model_id="acme/detector",
        model_revision="def456",
        endpoint_url="http://localhost:9",
    )
    annotations.update(clip.job_id, [stored.model_copy(update={"geometry": box(0.25)})])

    (after,) = annotations.for_asset(clip.job_id, frame.asset_id)
    assert after.derivation == record
    assert after.inference == stored.inference
    assert after.inference is not None and after.inference.model_revision == "abc123"
    assert edited_since_derived(after)


def test_a_label_written_without_a_proposal_records_nothing(world: World) -> None:
    clip = world.clip((0, 1))
    job = world.working(clip.batch_id)
    label = world.label(job, clip.at(0).asset_id, START_BOX)

    assert label.derivation is None
    assert not edited_since_derived(label)


def test_a_derivation_a_caller_supplies_is_refused(world: World) -> None:
    clip = world.clip((0, 1))
    job = world.working(clip.batch_id)
    forged = derived(
        _label(asset_id=clip.at(1).asset_id),
        kind=DerivationKind.INTERPOLATION,
        proposal_id=uuid4(),
        occurrence_id=clip.at(1).id,
        seeds=(_seed(), _seed()),
        algorithm="linear_v1",
    )
    plain = _label(asset_id=clip.at(0).asset_id)

    with pytest.raises(InvalidAnnotation, match="derivation") as refused:
        world.annotations.add(job.id, [plain, forged])

    assert refused.value.index == 1
    assert world.stored(clip.at(0).asset_id) == []
    assert world.stored(clip.at(1).asset_id) == []


def test_an_edit_cannot_attach_a_derivation(world: World) -> None:
    clip = world.clip((0, 1))
    job = world.working(clip.batch_id)
    label = world.label(job, clip.at(0).asset_id, START_BOX)

    world.annotations.update(job.id, [label.model_copy(update={"derivation": _interpolation()})])

    (stored,) = world.stored(clip.at(0).asset_id)
    assert stored.derivation is None


def test_only_the_proposals_naming_an_edited_or_deleted_seed_are_stale() -> None:
    shared, edited, deleted, untouched = (_label() for _ in range(4))

    def seed_of(label: Annotation) -> DerivationSeed:
        return _seed(annotation_id=label.id, revision=annotation_revision(label))

    dependencies = {
        "on_edited": (seed_of(shared), seed_of(edited)),
        "on_deleted": (seed_of(deleted),),
        "unaffected": (seed_of(shared), seed_of(untouched)),
        "no_seeds": (),
    }
    ids = {name: uuid4() for name in dependencies}
    current = {
        label.id: label
        for label in (shared, untouched, edited.model_copy(update={"geometry": START_BOX}))
    }

    stale = stale_dependents({ids[name]: seeds for name, seeds in dependencies.items()}, current)

    assert stale == {ids["on_edited"], ids["on_deleted"]}


@pytest.mark.parametrize(
    ("accepted", "stale", "rejected", "status"),
    [
        (True, True, True, ProposalStatus.ACCEPTED),
        (False, True, True, ProposalStatus.STALE),
        (False, False, True, ProposalStatus.REJECTED),
        (False, False, False, ProposalStatus.PENDING),
    ],
)
def test_a_stored_label_wins_then_staleness_then_a_rejection(
    accepted: bool, stale: bool, rejected: bool, status: ProposalStatus
) -> None:
    assert proposal_status(accepted=accepted, stale=stale, rejected=rejected) is status
