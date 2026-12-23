"""The SAM 2.1 sequence session, against a stand-in model: no weights, real torch."""

from __future__ import annotations

import gc
import importlib.util
import io
import os
import weakref
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final
from uuid import UUID, uuid4

import pytest
from PIL import Image
from pydantic import ValidationError
from tests.fixtures.local_inference import require_local_inference

from visionset.inference.sam_provider import LocalSamProvider, SamProvider
from visionset.inference.sam_video import (
    SEQUENCE_ADMITTED,
    LocalSam2VideoProvider,
    Sam2VideoSession,
    opens_sessions,
    runtime_of,
)
from visionset.inference.sequence import propagate_sequence, require_sequence_segmenter
from visionset.kernel.domain import (
    BboxGeometry,
    ConnectionType,
    FrameOccurrence,
    InferenceConnection,
    MaskGeometry,
    PolygonGeometry,
    SequenceFrame,
    SequenceRequest,
    SequenceSeed,
)
from visionset.kernel.domain.rle import bitmap_from_runs, decode_counts
from visionset.kernel.errors import (
    InferenceOutOfMemory,
    InvalidSequenceRequest,
    SequenceSessionUnsupported,
)
from visionset.kernel.ports import SequenceSegmenter, SequenceSession

WIDTH, HEIGHT = 32, 24
SOURCE: Final = uuid4()
TINY: Final = "facebook/sam2.1-hiera-tiny"
TINY_REVISION: Final = "de431c4043854a71d8101e17995dfe596bf101a5"


def png(width: int = WIDTH, height: int = HEIGHT) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (90, 160, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


def frames_of(count: int, content: bytes | None = None) -> tuple[SequenceFrame, ...]:
    return tuple(
        SequenceFrame(
            occurrence=FrameOccurrence(
                source_id=SOURCE, position=3 * at, timestamp=None, asset_id=uuid4()
            ),
            content=png() if content is None else content,
            media_type="image/png",
            width=WIDTH,
            height=HEIGHT,
        )
        for at in range(count)
    )


BOX: Final = BboxGeometry(x=4, y=5, width=6, height=4)


def a_mask() -> MaskGeometry:
    import torch

    from visionset.inference.rfdetr_provider import mask_of

    binary = torch.zeros(HEIGHT, WIDTH, dtype=torch.bool)
    binary[2:6, 10:13] = True
    found = mask_of(binary, torch=torch)
    assert found is not None
    return found


def seed(
    frames: tuple[SequenceFrame, ...], at: int, geometry: Any = BOX, object_id: UUID | None = None
) -> SequenceSeed:
    return SequenceSeed(
        object_id=object_id or uuid4(),
        occurrence_id=frames[at].occurrence.id,
        label="car",
        geometry=geometry,
    )


class FakeInferenceSession:
    def __init__(self) -> None:
        self.resets = 0
        self.processed_frames: Any = None

    def reset_inference_session(self) -> None:
        self.resets += 1


class FakeProcessor:
    """Records prompts; lifts a mask that is the seed box moved one pixel right per frame."""

    def __init__(self, world: World) -> None:
        self.world = world

    def init_video_session(self, **options: Any) -> FakeInferenceSession:
        self.world.session_options = options
        if self.world.fail_init is not None:
            raise self.world.fail_init
        self.world.inference = FakeInferenceSession()
        return self.world.inference

    def video_processor(self, *, videos: list[list[Image.Image]], **_: Any) -> Any:
        import torch

        (image,) = videos
        self.world.resized.append(image.size)
        return SimpleNamespace(pixel_values_videos=torch.zeros(1, 1, 3, 8, 8))

    def add_inputs_to_inference_session(
        self, session: FakeInferenceSession, *, frame_idx: int, obj_ids: list[int], **prompt: Any
    ) -> None:
        self.world.prompts.append((session.resets, frame_idx, prompt))
        if self.world.fail_prompt is not None:
            raise self.world.fail_prompt

    def post_process_masks(self, masks: list[Any], **_: Any) -> list[Any]:
        if self.world.fail_lift is not None:
            raise self.world.fail_lift
        return [masks[0]]


class FakeModel:
    def __init__(self, world: World) -> None:
        self.world = world

    def __call__(self, *, inference_session: Any, frame_idx: int, reverse: bool) -> Any:
        import torch

        world = self.world
        world.steps.append((inference_session.resets, frame_idx, reverse))
        assert inference_session.processed_frames[frame_idx].shape == (3, 8, 8)
        if world.on_step is not None:
            world.on_step(len(world.steps))
        logits = torch.full((1, 1, HEIGHT, WIDTH), -5.0)
        if frame_idx not in world.lost:
            logits[..., 5:9, 4 + frame_idx : 10 + frame_idx] = 5.0
        return SimpleNamespace(pred_masks=logits, object_score_logits=torch.tensor([[2.0]]))


class World:
    def __init__(self) -> None:
        self.prompts: list[tuple[int, int, dict[str, Any]]] = []
        self.steps: list[tuple[int, int, bool]] = []
        self.resized: list[tuple[int, int]] = []
        self.loads = 0
        self.model_refs: list[weakref.ref[FakeModel]] = []
        self.session_options: dict[str, Any] = {}
        self.inference: FakeInferenceSession | None = None
        self.lost: set[int] = set()
        self.on_step: Callable[[int], None] | None = None
        self.fail_init: BaseException | None = None
        self.fail_lift: BaseException | None = None
        self.fail_prompt: BaseException | None = None

    def load(self) -> tuple[FakeProcessor, FakeModel, str, bool]:
        self.loads += 1
        model = FakeModel(self)
        self.model_refs.append(weakref.ref(model))
        return FakeProcessor(self), model, "cpu", False

    def released(self) -> bool:
        gc.collect()
        return all(ref() is None for ref in self.model_refs)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    require_local_inference()
    made = World()
    monkeypatch.setattr(LocalSam2VideoProvider, "_load_video", lambda self: made.load())
    # Every imported module's objects sit outside the collections `released` runs.
    gc.freeze()
    yield made
    gc.unfreeze()


def provider(device: str = "cpu", precision: str | None = None) -> LocalSam2VideoProvider:
    return LocalSam2VideoProvider(
        TINY,
        TINY_REVISION,
        family="sam2_video",
        device=device,
        precision=precision,
        runtimes=SEQUENCE_ADMITTED[(TINY, TINY_REVISION)],
    )


def test_the_runner_satisfies_both_session_protocols(world: World) -> None:
    runner = provider()
    assert isinstance(runner, SequenceSegmenter)
    frames = frames_of(2)
    assert isinstance(
        runner.open_session(SequenceRequest(frames=frames, seeds=(seed(frames, 0),))),
        SequenceSession,
    )


def test_a_box_seed_is_carried_forward_then_backward_and_answered_in_frame_order(
    world: World,
) -> None:
    frames = frames_of(5)
    planted = seed(frames, 2)

    answers = list(propagate_sequence(provider(), SequenceRequest(frames=frames, seeds=(planted,))))

    assert [one.occurrence_id for one in answers] == [f.occurrence.id for f in frames]
    assert world.prompts == [
        (1, 2, {"input_boxes": [[[4.0, 5.0, 10.0, 9.0]]], "original_size": (HEIGHT, WIDTH)})
    ]
    assert world.steps == [
        (1, 2, False),
        (1, 2, False),
        (1, 3, False),
        (1, 4, False),
        (1, 1, True),
        (1, 0, True),
    ]
    for at, answer in enumerate(answers):
        (region,) = answer.regions
        assert region.object_id == planted.object_id
        assert region.region.label == "car"
        assert region.region.geometry == BboxGeometry(x=4 + at, y=5, width=6, height=4)
        assert region.region.confidence == pytest.approx(0.8808, abs=1e-4)
        assert answer.model_ref == f"{TINY}@{TINY_REVISION}"
    assert world.session_options["video_storage_device"] == "cpu"
    assert "video" not in world.session_options
    assert len(world.resized) == len(world.steps), "one frame is resized for each step, no more"
    assert world.released()


def test_a_mask_seed_reaches_the_model_as_the_frames_pixels_and_is_answered_as_masks(
    world: World,
) -> None:
    import torch

    frames = frames_of(3)
    mask = a_mask()

    answers = list(
        propagate_sequence(
            provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0, mask),))
        )
    )

    (_, _, prompt) = world.prompts[0]
    sent = prompt["input_masks"]
    assert sent.shape == (HEIGHT, WIDTH) and sent.dtype == torch.bool
    assert int(sent.sum()) == 12 and bool(sent[2:6, 10:13].all())
    geometry = answers[1].regions[0].region.geometry
    assert isinstance(geometry, MaskGeometry) and geometry.size == (HEIGHT, WIDTH)
    bits = bitmap_from_runs(decode_counts(geometry.counts, HEIGHT, WIDTH))
    lit = {(index // HEIGHT, index % HEIGHT) for index, bit in enumerate(bits) if bit}
    assert lit == {(x, y) for x in range(5, 11) for y in range(5, 9)}


def test_each_object_runs_alone_and_an_object_with_two_seeds_is_conditioned_on_both(
    world: World,
) -> None:
    frames = frames_of(6)
    twice = uuid4()
    seeds = (seed(frames, 1, object_id=twice), seed(frames, 4, object_id=twice), seed(frames, 3))

    answers = list(propagate_sequence(provider(), SequenceRequest(frames=frames, seeds=seeds)))

    assert [(resets, at) for resets, at, _ in world.prompts] == [(1, 3), (2, 1), (2, 4)]
    second = [step for step in world.steps if step[0] == 2]
    assert second[:2] == [(2, 1, False), (2, 4, False)], "both seeds condition before tracking"
    assert [at for _, at, reverse in second[2:] if not reverse] == [1, 2, 3, 4, 5]
    assert [at for _, at, reverse in second[2:] if reverse] == [0]
    assert all(
        [one.object_id for one in answer.regions] == [twice, seeds[2].object_id]
        for answer in answers
    ), "regions keep the request's object order whatever order the objects ran in"


def test_no_frame_is_resized_until_the_model_reads_it(world: World) -> None:
    frames = frames_of(4)
    with provider().open_session(
        SequenceRequest(frames=frames, seeds=(seed(frames, 0),))
    ) as session:
        assert world.resized == []
        assert world.inference is not None and len(world.inference.processed_frames) == 4
        next(session.propagate())
        assert world.resized == [(WIDTH, HEIGHT)] * len(world.steps)


def test_a_frame_where_the_object_is_lost_answers_no_region(world: World) -> None:
    world.lost = {3}
    frames = frames_of(4)

    answers = list(
        propagate_sequence(provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0),)))
    )

    assert [len(answer.regions) for answer in answers] == [1, 1, 1, 0]


def test_one_object_seeded_with_two_geometry_types_is_refused_before_anything_loads(
    world: World,
) -> None:
    frames = frames_of(3)
    both = uuid4()
    request = SequenceRequest(
        frames=frames, seeds=(seed(frames, 0, object_id=both), seed(frames, 2, a_mask(), both))
    )

    with pytest.raises(InvalidSequenceRequest, match="more than one label or geometry type"):
        provider().open_session(request)
    assert world.loads == 0


def test_a_frame_that_is_not_the_stated_image_is_refused_before_anything_loads(
    world: World,
) -> None:
    for content, match in [
        (b"not an image", "not a decodable image"),
        (png(WIDTH + 1, HEIGHT), "decodes to 33 by 24"),
    ]:
        frames = frames_of(2, content)

        with pytest.raises(InvalidSequenceRequest, match=match):
            list(
                propagate_sequence(
                    provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0),))
                )
            )
        assert world.loads == 0


def test_requests_the_session_cannot_serve_never_reach_it() -> None:
    """Empty seeds, out-of-order frames and a point or polygon prompt are refused upstream."""
    frames = frames_of(2)
    with pytest.raises(InvalidSequenceRequest, match="at least one seed"):
        SequenceRequest(frames=frames, seeds=())
    with pytest.raises(InvalidSequenceRequest, match="strictly increasing"):
        SequenceRequest(frames=frames[::-1], seeds=(seed(frames, 0),))
    with pytest.raises(ValidationError):
        seed(frames, 0, PolygonGeometry(points=[(1, 1), (5, 1), (5, 5)]))


def test_propagating_outside_the_with_block_is_refused(world: World) -> None:
    frames = frames_of(2)
    session = provider().open_session(SequenceRequest(frames=frames, seeds=(seed(frames, 0),)))
    with pytest.raises(InvalidSequenceRequest, match="once it is entered"):
        next(session.propagate())


def test_a_cancel_while_tracking_ends_the_run_and_releases(
    world: World,
) -> None:
    frames = frames_of(6)
    request = SequenceRequest(frames=frames, seeds=(seed(frames, 0),))
    runner = provider()
    opened: list[Sam2VideoSession] = []
    original = runner.open_session

    def opening(asked: SequenceRequest) -> Sam2VideoSession:
        opened.append(original(asked))
        return opened[-1]

    runner.open_session = opening  # type: ignore[method-assign]
    world.on_step = lambda count: opened[0].cancel() if count == 3 else None

    answers = list(propagate_sequence(runner, request))
    assert len(world.steps) == 3, "no frame is tracked after the cancel"
    assert [one.occurrence_id for one in answers] == [frames[0].occurrence.id]
    assert world.released()


def test_a_cancel_while_an_earlier_object_runs_stops_it_before_any_answer(world: World) -> None:
    frames = frames_of(6)
    request = SequenceRequest(frames=frames, seeds=(seed(frames, 3), seed(frames, 0)))
    runner = provider()
    opened: list[Sam2VideoSession] = []
    original = runner.open_session

    def opening(asked: SequenceRequest) -> Sam2VideoSession:
        opened.append(original(asked))
        return opened[-1]

    runner.open_session = opening  # type: ignore[method-assign]
    world.on_step = lambda count: opened[0].cancel() if count == 3 else None

    assert list(propagate_sequence(runner, request)) == []
    assert len(world.steps) == 3, "the running object stops, and the next never starts"
    assert world.released()


def test_a_caller_stopping_between_answers_stops_the_stream(world: World) -> None:
    frames = frames_of(5)
    asked = {"count": 0}

    def stop() -> bool:
        asked["count"] += 1
        return asked["count"] == 2

    answers = list(
        propagate_sequence(
            provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0),)), should_stop=stop
        )
    )

    assert len(answers) == 2
    assert world.steps == [(1, 0, False), (1, 0, False), (1, 1, False)], "no frame is tracked ahead"
    assert world.released()


def test_answers_stream_once_every_object_has_tracked_their_frame(world: World) -> None:
    frames = frames_of(5)
    later, earliest = seed(frames, 3), seed(frames, 0)

    answers = list(
        propagate_sequence(
            provider(),
            SequenceRequest(frames=frames, seeds=(later, earliest)),
            should_stop=lambda: True,
        )
    )

    assert len(answers) == 1 and len(answers[0].regions) == 2
    assert [step for step in world.steps if step[0] == 2] == [(2, 0, False), (2, 0, False)]
    assert len(world.steps) == 6 + 2, "the later-seeded object ran first, whole; the other did not"
    assert world.released()


def test_a_cancel_between_answers_ends_the_stream_at_the_next_frame(world: World) -> None:
    frames = frames_of(4)
    with provider().open_session(
        SequenceRequest(frames=frames, seeds=(seed(frames, 0),))
    ) as session:
        stream = session.propagate()
        next(stream)
        session.cancel()
        assert list(stream) == []


def test_reset_lifts_a_cancellation_and_drops_the_tracked_state(world: World) -> None:
    frames = frames_of(3)
    with provider().open_session(
        SequenceRequest(frames=frames, seeds=(seed(frames, 0),))
    ) as session:
        session.cancel()
        session.cancel()
        assert session.cancelled and list(session.propagate()) == []
        session.reset()
        assert not session.cancelled
        assert len(list(session.propagate())) == 3
    assert world.inference is not None and world.inference.resets == 3
    assert world.released()


def test_the_model_is_released_when_the_model_fails_mid_run(world: World) -> None:
    def broken(count: int) -> None:
        if count == 2:
            raise RuntimeError("an indexing defect")

    world.on_step = broken
    frames = frames_of(3)

    with pytest.raises(RuntimeError, match="indexing defect"):
        list(
            propagate_sequence(provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0),)))
        )
    assert world.released()


def test_running_out_of_memory_lifting_a_mask_is_refused_and_releases_while_still_held(
    world: World,
) -> None:
    import torch

    world.fail_lift = torch.OutOfMemoryError("CUDA out of memory. Tried to allocate 1.00 GiB")
    frames = frames_of(2)

    with pytest.raises(InferenceOutOfMemory, match="ran out of memory") as caught:
        list(
            propagate_sequence(provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0),)))
        )
    assert caught.traceback, "the traceback, and the frames it keeps, are still alive"
    assert world.released()


def test_running_out_of_memory_mid_run_is_refused_with_a_remedy_and_releases(world: World) -> None:
    import torch

    def starved(count: int) -> None:
        raise torch.OutOfMemoryError("CUDA out of memory. Tried to allocate 2.00 GiB")

    world.on_step = starved
    frames = frames_of(2)

    with pytest.raises(InferenceOutOfMemory, match="ran out of memory"):
        list(
            propagate_sequence(provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0),)))
        )
    assert world.released()


def test_running_out_of_memory_placing_a_seed_is_refused_and_releases(world: World) -> None:
    for kind in [
        "box",
        "mask",
    ]:
        import torch

        geometry = BOX if kind == "box" else a_mask()
        world.fail_prompt = torch.OutOfMemoryError("CUDA out of memory. Tried to allocate 1.00 GiB")
        frames = frames_of(2)

        with pytest.raises(InferenceOutOfMemory, match="ran out of memory"):
            list(
                propagate_sequence(
                    provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0, geometry),))
                )
            )
        assert world.released()


def test_the_model_is_released_when_opening_the_video_session_fails(world: World) -> None:
    world.fail_init = RuntimeError("no session")
    frames = frames_of(2)

    with pytest.raises(RuntimeError, match="no session"):
        list(
            propagate_sequence(provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0),)))
        )
    assert world.loads == 1 and world.released()


def test_a_caller_abandoning_the_stream_releases_the_model(world: World) -> None:
    frames = frames_of(4)
    stream = propagate_sequence(
        provider(), SequenceRequest(frames=frames, seeds=(seed(frames, 0),))
    )
    next(stream)
    stream.close()
    assert world.released()


# --- which connections open a session ----------------------------------------------------


def connection(model_id: str, revision: str) -> InferenceConnection:
    return InferenceConnection(
        name="local",
        connection_type=ConnectionType.LOCAL,
        model_id=model_id,
        model_revision=revision,
        device="cpu",
        precision="fp32",
    )


@pytest.mark.parametrize(("model_id", "revision"), sorted(SEQUENCE_ADMITTED))
def test_an_admitted_checkpoint_is_built_with_a_sequence_session(
    model_id: str, revision: str, tmp_path: Path
) -> None:
    runner = SamProvider().build(
        connection(model_id, revision), family="sam2_video", workspace_root=tmp_path
    )
    assert type(runner) is LocalSam2VideoProvider
    assert require_sequence_segmenter(runner) is runner
    assert runner._runtimes == SEQUENCE_ADMITTED[(model_id, revision)]


def test_any_other_pair_stays_a_single_image_runner_and_is_refused_a_session(
    tmp_path: Path,
) -> None:
    for case0, (model_id, revision, family) in enumerate(
        [
            (TINY, "0" * 40, "sam2_video"),
            ("someone/sam2-finetune", TINY_REVISION, "sam2_video"),
            ("Zigeng/SlimSAM-uniform-77", "79c09c1ce6b4ae51f00634ed171d9b8e888f6911", "sam"),
            ("facebook/sam3", "3c879f39826c281e95690f02c7821c4de09afae7", "sam3_video"),
            (TINY, TINY_REVISION, "sam3_video"),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        runner = SamProvider().build(
            connection(model_id, revision), family=family, workspace_root=case_dir
        )
        assert type(runner) is LocalSamProvider
        assert not opens_sessions(model_id, revision, family)
        with pytest.raises(SequenceSessionUnsupported):
            require_sequence_segmenter(runner)


def test_an_admitted_checkpoint_on_a_runtime_it_was_not_admitted_on_refuses_before_loading(
    world: World,
) -> None:
    for device, precision in [
        ("cuda:0", "fp16"),
        ("cuda", "FP16 "),
        ("mps", None),
    ]:
        frames = frames_of(2)
        with pytest.raises(
            SequenceSessionUnsupported, match="admitted for propagation on cpu, cuda, not"
        ):
            provider(device, precision).open_session(
                SequenceRequest(frames=frames, seeds=(seed(frames, 0),))
            )
        assert world.loads == 0


def test_the_runtime_is_the_device_kind_and_half_precision_only_on_cuda() -> None:
    for device, precision, runtime in [
        ("cpu", None, "cpu"),
        ("cpu", "fp16", "cpu"),
        ("cuda:1", "fp32", "cuda"),
        ("cuda:0", "fp16", "cuda-fp16"),
        ("mps", "fp16", "mps"),
    ]:
        assert runtime_of(device, precision) == runtime


def test_the_admitted_pairs_are_curated_sam2_revisions() -> None:
    curated = {(one.model_id, one.model_revision) for one in SamProvider.curated}
    assert curated >= set(SEQUENCE_ADMITTED)


def test_the_video_path_loads_through_the_video_classes_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_local_inference()
    asked: list[tuple[str, dict[str, Any]]] = []

    class Loaded:
        def to(self, _: str) -> Loaded:
            return self

        def eval(self) -> Loaded:
            return self

    class Recorder:
        def __getattr__(self, name: str) -> Any:
            class Class:
                @staticmethod
                def from_pretrained(model_id: str, **options: Any) -> Loaded:
                    asked.append((name, options))
                    return Loaded()

            return Class

    import torch

    from visionset.inference import sam_provider

    recorder = Recorder()
    monkeypatch.setattr(
        sam_provider, "imported", lambda name: torch if name == "torch" else recorder
    )
    monkeypatch.setattr(sam_provider, "require_safetensors_snapshot", lambda *_: None)

    provider()._load_video()

    assert [name for name, _ in asked] == ["Sam2VideoProcessor", "Sam2VideoModel"]
    assert all(
        options["local_files_only"] and options["revision"] == TINY_REVISION for _, options in asked
    )


# --- real weights, opt-in -------------------------------------------------------------------

REAL_WEIGHTS_CACHE: Final = "VISIONSET_REAL_WEIGHTS_CACHE"
SPIKE: Final = Path(__file__).resolve().parents[2] / "scripts" / "verify_real_propagation.py"


def test_the_pinned_tiny_checkpoint_tracks_the_spike_fixture_where_it_is_cached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Opt-in: every test has an empty Hub cache of its own, and nothing here downloads."""
    require_local_inference()
    cache = os.environ.get(REAL_WEIGHTS_CACHE)
    if not cache:
        pytest.skip(f"set {REAL_WEIGHTS_CACHE} to a Hub cache holding {TINY}@{TINY_REVISION}")
    import huggingface_hub.constants

    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_CACHE", cache)
    spec = importlib.util.spec_from_file_location("verify_real_propagation", SPIKE)
    assert spec is not None and spec.loader is not None
    spike = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(spike)
    frames, truth = spike.fixture(False)
    request, objects = spike.request(frames, truth)
    runner = SamProvider().build(
        connection(TINY, TINY_REVISION), family="sam2_video", workspace_root=Path(cache)
    )

    first = list(propagate_sequence(runner, request))
    assert first == list(propagate_sequence(runner, request))
    for name, object_id in objects.items():
        shape = spike.SEEDS[name][0]
        scores = [
            spike.iou(
                next((r.region.geometry for r in answer.regions if r.object_id == object_id), None),
                truth[shape][at],
            )
            for at, answer in enumerate(first)
        ]
        assert min(scores) >= spike.MIN_IOU and sum(scores) / len(scores) >= spike.MEAN_IOU, name
