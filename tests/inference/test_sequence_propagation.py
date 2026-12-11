"""A sequence session is negotiated with a typed refusal, answers in order, and always releases."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from types import TracebackType
from uuid import UUID, uuid4

import pytest

from visionset.inference import propagate_sequence, require_sequence_segmenter
from visionset.kernel import SequenceAnswerMisaligned, SequenceSessionUnsupported
from visionset.kernel.domain import (
    AssetPrediction,
    BboxGeometry,
    FrameOccurrence,
    OccurrencePrediction,
    PredictedRegion,
    PredictionRequest,
    PropagatedRegion,
    SequenceFrame,
    SequenceRequest,
    SequenceSeed,
)
from visionset.kernel.ports import ModelProvider, PointSegmenter, SequenceSegmenter, SequenceSession

SOURCE = uuid4()


def request_over(count: int) -> SequenceRequest:
    frames = tuple(
        SequenceFrame(
            occurrence=FrameOccurrence(
                source_id=SOURCE, position=2 * p, timestamp=None, asset_id=uuid4()
            ),
            content=b"\x89PNG",
            media_type="image/png",
            width=16,
            height=16,
        )
        for p in range(count)
    )
    seed = SequenceSeed(
        object_id=uuid4(),
        occurrence_id=frames[0].occurrence.id,
        label="car",
        geometry=BboxGeometry(x=1, y=1, width=4, height=4),
    )
    return SequenceRequest(frames=frames, seeds=(seed,))


def answer_for(frame: SequenceFrame, object_id: UUID) -> OccurrencePrediction:
    return OccurrencePrediction(
        occurrence_id=frame.occurrence.id,
        asset_id=frame.occurrence.asset_id,
        model_ref="fake/video@1",
        regions=(
            PropagatedRegion(
                object_id=object_id,
                region=PredictedRegion(
                    label="car", confidence=0.8, geometry=BboxGeometry(x=1, y=1, width=4, height=4)
                ),
            ),
        ),
    )


class FakeSession:
    """Holds a resource between enter and exit, and answers each frame in order."""

    def __init__(self, request: SequenceRequest, *, order: list[int] | None = None) -> None:
        self.request = request
        self.order = order if order is not None else list(range(len(request.frames)))
        self.held = False
        self.entered = 0
        self.released = 0
        self.closed = False
        self._cancel = threading.Event()
        self.raise_at: int | None = None

    def __enter__(self) -> FakeSession:
        self.entered += 1
        self.held = True
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.held = False
        self.closed = True
        self.released += 1

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def propagate(self) -> Iterator[OccurrencePrediction]:
        if self.closed:
            return
        object_id = self.request.seeds[0].object_id
        for index in self.order:
            if self._cancel.is_set():
                return
            if self.raise_at == index:
                raise RuntimeError("device lost")
            yield answer_for(self.request.frames[index], object_id)

    def reset(self) -> None:
        self._cancel.clear()

    def cancel(self) -> None:
        self._cancel.set()


class FakeVideoSegmenter:
    def __init__(self, **session_options: object) -> None:
        self.sessions: list[FakeSession] = []
        self.session_options = session_options

    def open_session(self, request: SequenceRequest) -> FakeSession:
        session = FakeSession(request, **self.session_options)  # type: ignore[arg-type]
        self.sessions.append(session)
        return session


class SingleImageDetector:
    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        for target in request.targets:
            yield AssetPrediction(asset_id=target.asset_id, model_ref="fake/detector@1")


def test_the_fake_satisfies_both_session_protocols() -> None:
    segmenter = FakeVideoSegmenter()
    assert isinstance(segmenter, SequenceSegmenter)
    assert isinstance(segmenter.open_session(request_over(1)), SequenceSession)


def test_a_single_image_runner_is_refused_with_a_typed_error() -> None:
    detector = SingleImageDetector()
    assert isinstance(detector, ModelProvider)
    with pytest.raises(SequenceSessionUnsupported, match="one image at a time"):
        require_sequence_segmenter(detector)
    with pytest.raises(SequenceSessionUnsupported):
        next(propagate_sequence(detector, request_over(2)))


def test_a_single_image_runner_is_not_a_sequence_segmenter() -> None:
    assert not isinstance(SingleImageDetector(), SequenceSegmenter)
    assert not isinstance(FakeVideoSegmenter(), PointSegmenter)


def test_answers_arrive_once_per_frame_in_sequence_order_and_the_session_is_released() -> None:
    request = request_over(4)
    segmenter = FakeVideoSegmenter()
    answers = list(propagate_sequence(segmenter, request))
    assert [a.occurrence_id for a in answers] == [f.occurrence.id for f in request.frames]
    assert all(a.model_ref == "fake/video@1" for a in answers)
    (session,) = segmenter.sessions
    assert (session.entered, session.released, session.held) == (1, 1, False)


@pytest.mark.parametrize(
    ("order", "match"),
    [
        ([1, 0, 2], "in the request's order"),
        ([0, 0, 1, 2], "in the request's order"),
        ([0, 1], "answered 2 of"),
        ([0, 1, 2, 2], "more than the request's 3"),
    ],
)
def test_an_answer_out_of_step_is_refused_and_the_session_released(
    order: list[int], match: str
) -> None:
    request = request_over(3)
    segmenter = FakeVideoSegmenter(order=order)
    with pytest.raises(SequenceAnswerMisaligned, match=match):
        list(propagate_sequence(segmenter, request))
    assert segmenter.sessions[0].released == 1


def test_an_answer_about_an_unseeded_object_is_refused() -> None:
    request = request_over(2)

    class Stranger(FakeSession):
        def propagate(self) -> Iterator[OccurrencePrediction]:
            yield answer_for(self.request.frames[0], uuid4())

    class Opener:
        def open_session(self, request: SequenceRequest) -> Stranger:
            return Stranger(request)

    with pytest.raises(SequenceAnswerMisaligned, match="no seed names"):
        list(propagate_sequence(Opener(), request))


def test_cancelling_mid_propagation_stops_early_and_releases() -> None:
    request = request_over(5)
    segmenter = FakeVideoSegmenter()
    seen = 0

    def stop() -> bool:
        return seen >= 2

    answers = []
    for answer in propagate_sequence(segmenter, request, should_stop=stop):
        answers.append(answer)
        seen += 1
    assert len(answers) == 2
    (session,) = segmenter.sessions
    assert session.cancelled
    assert session.released == 1


def test_a_cancel_from_another_thread_ends_the_run_without_a_misalignment() -> None:
    request = request_over(5)
    segmenter = FakeVideoSegmenter()
    stream = propagate_sequence(segmenter, request)
    first = next(stream)
    worker = threading.Thread(target=segmenter.sessions[0].cancel)
    worker.start()
    worker.join()
    assert list(stream) == []
    assert first.occurrence_id == request.frames[0].occurrence.id
    assert segmenter.sessions[0].released == 1


def test_cancel_is_idempotent() -> None:
    session = FakeSession(request_over(1))
    session.cancel()
    session.cancel()
    assert session.cancelled


def test_an_exception_from_the_session_releases_it() -> None:
    request = request_over(3)
    segmenter = FakeVideoSegmenter()
    stream = propagate_sequence(segmenter, request)
    next(stream)
    segmenter.sessions[0].raise_at = 1
    with pytest.raises(RuntimeError, match="device lost"):
        next(stream)
    assert segmenter.sessions[0].released == 1


def test_a_caller_abandoning_the_stream_releases_the_session() -> None:
    segmenter = FakeVideoSegmenter()
    stream = propagate_sequence(segmenter, request_over(3))
    next(stream)
    assert segmenter.sessions[0].held
    stream.close()
    assert (segmenter.sessions[0].held, segmenter.sessions[0].released) == (False, 1)


def test_reset_lifts_a_cancellation_and_propagation_starts_again_from_the_seeds() -> None:
    request = request_over(3)
    with FakeSession(request) as session:
        session.cancel()
        assert list(session.propagate()) == []
        session.reset()
        assert not session.cancelled
        answers = list(session.propagate())
    assert [a.occurrence_id for a in answers] == [f.occurrence.id for f in request.frames]
    assert list(session.propagate()) == []
