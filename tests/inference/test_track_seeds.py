"""Seeded tracking: a run continues reviewed boxes and an acceptance keeps their track's id."""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.tracks import _import_clip
from tests.inference.test_track_proposals import Clip, box, car

from visionset.inference import tracking as inference_tracking
from visionset.kernel import (
    AnnotationAlreadyObserved,
    AssetNotJudged,
    InvalidSequenceRange,
    KeyframeClassMismatch,
    KeyframeSourceMismatch,
    ProposalMismatch,
    ProposalStale,
    TrackClassMismatch,
)
from visionset.kernel.domain import (
    MAX_TRACK_SEEDS,
    Annotation,
    AssociationParameters,
    GeometryType,
    Keyframe,
    SequenceRange,
    TrackProposal,
    TrackProposalOrigin,
    TrackProposalSet,
    track_frame_annotation_id,
    track_proposal_id,
    track_proposal_job_payload,
)
from visionset.kernel.services import AnnotationService, SourceService, TrackService
from visionset.kernel.services.keyframe_service import KeyframeService


@pytest.fixture
def clip(tmp_path: Path) -> Iterator[Clip]:
    made = Clip(tmp_path)
    # The car drifts right half a pixel a frame; position 4 repeats position 1's bytes.
    made.answer({0: (car(0.0),), 1: (car(0.5),), 2: (car(1.0),), 3: (car(1.5),), 5: (car(2.5),)})
    yield made
    made.workspace.close()


def occurrence(clip: Clip, position: int) -> UUID:
    return next(one.id for one in clip.occurrences if one.position == position)


def label(clip: Clip, position: int, x: float) -> Annotation:
    (written,) = AnnotationService(clip.workspace).add(
        clip.job_id,
        [
            Annotation(
                asset_id=clip.asset(position),
                label_class="car",
                schema_version=1,
                geometry=box(x),
                provenance="human",
            )
        ],
    )
    return written


def keyframe(clip: Clip, position: int, x: float = 0.0) -> Keyframe:
    written = label(clip, position, x)
    return KeyframeService(clip.workspace).resolve(
        clip.job_id, occurrence(clip, position), written.id
    )


def seeded(clip: Clip, *seeds: Keyframe, start: int = 0, **overrides: object) -> TrackProposalSet:
    return clip.propose(start=start, seeds=seeds, **overrides)


def reforged(
    proposed: TrackProposalSet, *, label_class: str, track_id: UUID | None
) -> tuple[TrackProposalOrigin, TrackProposal]:
    """The run's one continuation, its seed rewritten and every id derived again."""
    (seed,) = proposed.origin.seeds
    keyframe = seed.keyframe.model_copy(update={"label_class": label_class})
    origin = proposed.origin.model_copy(
        update={"seeds": (seed.model_copy(update={"keyframe": keyframe, "track_id": track_id}),)}
    )
    (track,) = proposed.tracks
    frames = tuple(
        frame.model_copy(
            update={
                "annotation_id": track_frame_annotation_id(
                    origin,
                    label_class=label_class,
                    occurrence_id=frame.occurrence_id,
                    position=frame.position,
                    asset_id=frame.asset_id,
                    content_hash=frame.content_hash,
                    geometry=frame.geometry,
                    confidence=frame.confidence,
                )
            }
        )
        for frame in track.frames
    )
    proposal = TrackProposal(
        id=track_proposal_id(
            origin,
            label_class=label_class,
            annotation_ids=[frame.annotation_id for frame in frames],
            seed=track.seed,
        ),
        label_class=label_class,
        frames=frames,
        seed=track.seed,
    )
    return origin, proposal


def test_a_seed_is_continued_forward_and_never_proposed_again(clip: Clip) -> None:
    seed = keyframe(clip, 0)

    proposed = seeded(clip, seed)

    (track,) = proposed.tracks
    assert track.seed == seed.annotation_id
    assert [frame.position for frame in track.frames] == [1, 2, 3, 4, 5]
    assert seed.annotation_id not in {frame.annotation_id for frame in track.frames}
    assert proposed.frames_run == 5
    (recorded,) = proposed.origin.seeds
    assert (recorded.keyframe, recorded.track_id) == (seed, None)


def test_accepting_an_unobserved_seed_starts_a_track_from_it_unchanged(clip: Clip) -> None:
    seed = keyframe(clip, 0)
    before = AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(0))
    proposed = seeded(clip, seed)
    tracks = TrackService(clip.workspace)

    (detail,) = tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks).tracks

    assert detail.track.id == proposed.tracks[0].id
    assert [frame.position for frame in detail.observations] == [0, 1, 2, 3, 4, 5]
    assert detail.observations[0].annotation_id == seed.annotation_id
    after = AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(0))
    assert after == before, "the seed's label is neither rewritten nor joined by a box"
    again = tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks)
    assert (again.already_accepted, again.annotations_written) == (1, 0)


def test_a_seed_a_track_observes_is_continued_under_that_track_s_id(clip: Clip) -> None:
    seed = keyframe(clip, 0)
    tracks = TrackService(clip.workspace)
    existing = tracks.start(clip.job_id, seed.occurrence_id, seed.annotation_id).track

    proposed = seeded(clip, seed)
    assert proposed.origin.seeds[0].track_id == existing.id
    (detail,) = tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks).tracks

    assert detail.track == existing
    assert [frame.position for frame in detail.observations] == [0, 1, 2, 3, 4, 5]
    assert [one.track.id for one in tracks.list(clip.source_id)] == [existing.id]
    again = tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks)
    assert again.already_accepted == 1
    assert len(tracks.get(existing.id).observations) == 6


def test_an_unseeded_run_records_no_seed(clip: Clip) -> None:
    proposed = clip.propose(start=1)

    assert proposed.origin.seeds == ()
    assert all(track.seed is None for track in proposed.tracks)


def test_a_seed_of_another_source_is_refused(clip: Clip) -> None:
    seed = keyframe(clip, 0)
    project_id = SourceService(clip.workspace).get(clip.source_id).project_id
    _, other = _import_clip(clip.workspace, project_id, "other", (7, 8))
    (elsewhere, *_) = SourceService(clip.workspace).occurrences(other)

    with pytest.raises(KeyframeSourceMismatch):
        seeded(clip, seed.model_copy(update={"occurrence_id": elsewhere.id, "source_id": other}))


def test_a_seed_outside_the_range_is_refused(clip: Clip) -> None:
    with pytest.raises(InvalidSequenceRange):
        seeded(clip, keyframe(clip, 0), start=1)


def test_a_seed_nobody_judged_is_refused(clip: Clip) -> None:
    (written,) = AnnotationService(clip.workspace).enter_unreviewed(
        clip.job_id,
        [
            Annotation(
                asset_id=clip.asset(0),
                label_class="car",
                schema_version=1,
                geometry=box(0.0),
                provenance="model",
                model_ref="acme/detector@abc123",
            )
        ],
    )
    unjudged = Keyframe(
        source_id=clip.source_id,
        occurrence_id=occurrence(clip, 0),
        position=0,
        asset_id=clip.asset(0),
        annotation_id=written.id,
        label_class="car",
        geometry_type=written.geometry.type,
        revision="0" * 64,
    )

    with pytest.raises(AssetNotJudged):
        seeded(clip, unjudged)


def test_a_seed_edited_since_it_was_read_is_stale(clip: Clip) -> None:
    seed = keyframe(clip, 0)

    with pytest.raises(ProposalStale):
        seeded(clip, seed.model_copy(update={"revision": "0" * 64}))


def test_two_seeds_of_one_box_or_one_track_are_refused(clip: Clip) -> None:
    seed = keyframe(clip, 0)
    with pytest.raises(AnnotationAlreadyObserved):
        seeded(clip, seed, seed)

    tracks = TrackService(clip.workspace)
    existing = tracks.start(clip.job_id, seed.occurrence_id, seed.annotation_id).track
    later = keyframe(clip, 2, 1.0)
    tracks.observe(clip.job_id, existing.id, later.occurrence_id, later.annotation_id)
    with pytest.raises(AnnotationAlreadyObserved):
        seeded(clip, seed, later)


def test_a_continuation_frame_labeled_since_is_refused_and_nothing_is_written(
    clip: Clip,
) -> None:
    seed = keyframe(clip, 0)
    proposed = seeded(clip, seed)
    label(clip, 3, 9.0)
    tracks = TrackService(clip.workspace)

    with pytest.raises(ProposalStale):
        tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks)

    assert tracks.list(clip.source_id) == []
    assert not AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(1))


def test_a_frame_the_seed_s_track_observes_since_is_refused(clip: Clip) -> None:
    seed = keyframe(clip, 0)
    tracks = TrackService(clip.workspace)
    existing = tracks.start(clip.job_id, seed.occurrence_id, seed.annotation_id).track
    proposed = seeded(clip, seed)
    drawn = label(clip, 2, 1.0)
    tracks.observe(clip.job_id, existing.id, occurrence(clip, 2), drawn.id)

    with pytest.raises(ProposalStale, match="has observed occurrence"):
        tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks)

    assert len(tracks.get(existing.id).observations) == 2


@pytest.mark.parametrize("change", ["edit", "observe", "unobserve"])
def test_a_seed_that_changed_since_the_run_is_stale(clip: Clip, change: str) -> None:
    seed = keyframe(clip, 0)
    tracks = TrackService(clip.workspace)
    existing = None
    if change == "unobserve":
        existing = tracks.start(clip.job_id, seed.occurrence_id, seed.annotation_id).track
    proposed = seeded(clip, seed)
    if change == "edit":
        stored = AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(0))[0]
        AnnotationService(clip.workspace).update(
            clip.job_id, [stored.model_copy(update={"geometry": box(0.25)})]
        )
    elif change == "observe":
        tracks.start(clip.job_id, seed.occurrence_id, seed.annotation_id)
    else:
        assert existing is not None
        tracks.unobserve(clip.job_id, existing.id, seed.occurrence_id)

    with pytest.raises(ProposalStale):
        tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks)


def test_a_continuation_stripped_of_its_seed_or_given_another_class_is_refused(
    clip: Clip,
) -> None:
    proposed = seeded(clip, keyframe(clip, 0))
    (track,) = proposed.tracks
    tracks = TrackService(clip.workspace)

    for forged in (
        track.model_copy(update={"seed": None}),
        track.model_copy(update={"label_class": "person"}),
    ):
        with pytest.raises(ProposalMismatch):
            tracks.accept_proposals(clip.job_id, proposed.origin, [forged])
    assert tracks.list(clip.source_id) == []


def test_the_job_payload_carries_seeds_only_when_there_are_some(clip: Clip) -> None:
    seed = keyframe(clip, 0)
    sequence = SequenceRange(source_id=clip.source_id, start=0, end=5)
    arguments = {"parameters": AssociationParameters()}

    plain = track_proposal_job_payload(clip.job_id, clip.connection.id, sequence, **arguments)
    carried = track_proposal_job_payload(
        clip.job_id, clip.connection.id, sequence, seeds=[seed], **arguments
    )

    assert "seeds" not in plain
    assert carried["seeds"] == [seed.model_dump(mode="json")]
    assert Keyframe.model_validate(carried["seeds"][0]) == seed  # type: ignore[index]


def test_a_forged_seed_class_starts_no_track_of_another_class(clip: Clip) -> None:
    proposed = seeded(clip, keyframe(clip, 0))
    origin, proposal = reforged(proposed, label_class="person", track_id=None)
    tracks = TrackService(clip.workspace)

    with pytest.raises(TrackClassMismatch):
        tracks.accept_proposals(clip.job_id, origin, [proposal])

    assert tracks.list(clip.source_id) == []


def test_a_forged_seed_class_appends_nothing_to_the_seed_s_track(clip: Clip) -> None:
    seed = keyframe(clip, 0)
    tracks = TrackService(clip.workspace)
    existing = tracks.start(clip.job_id, seed.occurrence_id, seed.annotation_id).track
    origin, proposal = reforged(seeded(clip, seed), label_class="person", track_id=existing.id)

    with pytest.raises(TrackClassMismatch, match=f"track {existing.id}"):
        tracks.accept_proposals(clip.job_id, origin, [proposal])

    assert len(tracks.get(existing.id).observations) == 1


def test_a_seed_observed_at_another_occurrence_of_its_asset_is_refused(clip: Clip) -> None:
    assert clip.asset(1) == clip.asset(4)
    seed = keyframe(clip, 1, 0.5)
    tracks = TrackService(clip.workspace)
    tracks.start(clip.job_id, occurrence(clip, 4), seed.annotation_id)

    with pytest.raises(AnnotationAlreadyObserved):
        seeded(clip, seed)


def test_a_seed_s_track_that_observes_it_at_another_occurrence_is_stale(clip: Clip) -> None:
    seed = keyframe(clip, 1, 0.5)
    proposed = seeded(clip, seed)
    tracks = TrackService(clip.workspace)
    elsewhere = tracks.start(clip.job_id, occurrence(clip, 4), seed.annotation_id).track
    origin, proposal = reforged(proposed, label_class="car", track_id=elsewhere.id)

    with pytest.raises(ProposalStale):
        tracks.accept_proposals(clip.job_id, origin, [proposal])

    assert len(tracks.get(elsewhere.id).observations) == 1


def test_a_seed_of_a_class_the_run_does_not_ask_is_refused(
    clip: Clip, monkeypatch: pytest.MonkeyPatch
) -> None:
    seed = keyframe(clip, 0)
    real = inference_tracking.plan_for

    def persons_only(*arguments: object, **keywords: object) -> object:
        return dataclasses.replace(real(*arguments, **keywords), asked=("person",))  # type: ignore[arg-type]

    monkeypatch.setattr(inference_tracking, "plan_for", persons_only)

    with pytest.raises(KeyframeClassMismatch):
        seeded(clip, seed)


@pytest.mark.parametrize(
    ("field", "value", "refusal"),
    [
        ("label_class", "person", KeyframeClassMismatch),
        ("position", 3, ProposalStale),
        ("asset_id", UUID(int=9), ProposalStale),
        ("geometry_type", GeometryType.POLYGON, ProposalStale),
    ],
)
def test_a_keyframe_that_misdescribes_its_label_is_refused(
    clip: Clip, field: str, value: object, refusal: type[Exception]
) -> None:
    seed = keyframe(clip, 0)

    with pytest.raises(refusal):
        seeded(clip, seed.model_copy(update={field: value}))


def test_a_seed_too_far_before_the_run_s_first_frame_is_refused(clip: Clip) -> None:
    early, late = keyframe(clip, 0), keyframe(clip, 3, 1.5)

    with pytest.raises(InvalidSequenceRange, match="max_gap"):
        seeded(clip, early, late, parameters=AssociationParameters(max_gap=2))

    proposed = seeded(clip, early, late, parameters=AssociationParameters(max_gap=3))
    assert [one.keyframe for one in proposed.origin.seeds] == [early, late]


def test_more_seeds_than_a_run_continues_are_refused(clip: Clip) -> None:
    seed = keyframe(clip, 0)

    with pytest.raises(InvalidSequenceRange, match="at most"):
        seeded(clip, *[seed] * (MAX_TRACK_SEEDS + 1))
