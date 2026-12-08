"""RTMPose's crop, decode, refusals and downloads, against a scripted ONNX Runtime."""

from __future__ import annotations

import hashlib
import io
import random
import socket
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from tests.fixtures.pose import COCO_NAMES

from visionset.inference import _extra, pinned_artifacts, rtmpose_provider
from visionset.inference.pinned_artifacts import artifact_dir, fetch_artifact, pinned_manifest
from visionset.inference.rtmpose_provider import (
    COCO_KEYPOINTS,
    CROPS_PER_RUN,
    INPUT_HEIGHT,
    INPUT_WIDTH,
    RTMPOSE_MODEL_ID,
    RTMPOSE_REVISION,
    RtmPoseEstimator,
    RtmPoseProvider,
    crop_window,
    decode_simcc,
    sampling_coefficients,
    to_crop,
    to_native,
)
from visionset.kernel.domain import (
    BoxPrompt,
    ConnectionSetupState,
    ConnectionType,
    InferenceConnection,
    PointPrompt,
    PredictionRequest,
    PredictionTarget,
    Task,
    TextPrompt,
    WeightsAvailability,
)
from visionset.kernel.errors import (
    BrokenRuntimeDependency,
    InferenceConnectionNotSetUp,
    InferenceDeviceUnavailable,
    LocalInferenceUnavailable,
    ModelNotFound,
    UnsupportedPrompt,
    UnsupportedTask,
    WeightsDamaged,
    WeightsIncomplete,
)

JOINTS = len(COCO_KEYPOINTS)
X_BINS, Y_BINS = INPUT_WIDTH * 2, INPUT_HEIGHT * 2


def boxes(seed: int, count: int, *, frame: tuple[int, int]) -> Iterator[tuple[float, ...]]:
    """Boxes of every shape a detector answers: tiny, slivers, past each edge, the whole frame."""
    width, height = frame
    rng = random.Random(seed)
    yield (0.0, 0.0, float(width), float(height))
    yield (0.0, 0.0, 1.0, 1.0)
    yield (width - 0.5, height - 0.5, 0.5, 0.5)
    yield (10.0, 10.0, 0.25, 200.0)
    yield (10.0, 10.0, 300.0, 0.25)
    for _ in range(count):
        yield (
            rng.uniform(-50, width),
            rng.uniform(-50, height),
            rng.choice((rng.uniform(0.01, 2), rng.uniform(2, width))),
            rng.choice((rng.uniform(0.01, 2), rng.uniform(2, height))),
        )


# --- the crop -------------------------------------------------------------------


def test_the_joints_are_cocos_seventeen_in_cocos_order() -> None:
    assert COCO_KEYPOINTS == COCO_NAMES
    assert estimator().joints == COCO_NAMES


def test_a_crop_point_maps_back_to_the_native_pixel_its_window_names() -> None:
    window = crop_window((100.0, 50.0, 96.0, 128.0))
    assert window == pytest.approx((148.0, 114.0, 120.0, 160.0))
    assert to_native((0.0, 0.0), window) == pytest.approx((88.0, 34.0))
    assert to_native((96.0, 128.0), window) == pytest.approx((148.0, 114.0))
    assert to_native((192.0, 256.0), window) == pytest.approx((208.0, 194.0))


@pytest.mark.parametrize("seed", range(5))
def test_the_crop_and_its_inverse_round_trip_for_every_box_shape(seed: int) -> None:
    rng = random.Random(seed)
    for box in boxes(seed, 200, frame=(640, 480)):
        window = crop_window(box)
        for _ in range(4):
            point = (rng.uniform(-100, 800), rng.uniform(-100, 600))
            back = to_native(to_crop(point, window), window)
            assert back == pytest.approx(point, abs=1e-6 * max(1.0, window[2]))
            crop = (rng.uniform(0, INPUT_WIDTH), rng.uniform(0, INPUT_HEIGHT))
            assert to_crop(to_native(crop, window), window) == pytest.approx(crop, abs=1e-6)


@pytest.mark.parametrize("seed", range(3))
def test_the_window_is_three_by_four_padded_and_holds_the_whole_box(seed: int) -> None:
    for box in boxes(seed, 200, frame=(640, 480)):
        x, y, width, height = box
        centre_x, centre_y, window_width, window_height = crop_window(box)
        assert window_width / window_height == pytest.approx(INPUT_WIDTH / INPUT_HEIGHT)
        assert (centre_x, centre_y) == pytest.approx((x + width / 2, y + height / 2))
        assert window_width >= width * 1.25 - 1e-9
        assert window_height >= height * 1.25 - 1e-9
        assert min(window_width / (width * 1.25), window_height / (height * 1.25)) == (
            pytest.approx(1.0)
        )


def test_the_box_corners_land_where_the_padding_puts_them() -> None:
    window = crop_window((100.0, 50.0, 96.0, 128.0))
    margin = (INPUT_WIDTH - INPUT_WIDTH / 1.25) / 2, (INPUT_HEIGHT - INPUT_HEIGHT / 1.25) / 2
    assert to_crop((100.0, 50.0), window) == pytest.approx(margin)
    assert to_crop((148.0, 114.0), window) == pytest.approx((96.0, 128.0))
    assert to_crop((196.0, 178.0), window) == pytest.approx(
        (INPUT_WIDTH - margin[0], INPUT_HEIGHT - margin[1])
    )


@pytest.mark.parametrize(
    "box",
    [(200.0, 150.0, 96.0, 128.0), (300.0, 200.0, 20.0, 30.0), (300.0, 300.0, 200.0, 180.0)],
    ids=["one-to-one", "zoomed-in", "zoomed-out"],
)
def test_each_crop_pixel_samples_the_native_point_the_inverse_affine_names(
    box: tuple[float, float, float, float],
) -> None:
    """Pillow's sampling grid is OpenCV's. Over a ramp whose every pixel holds its own column
    (or row) index, bilinear sampling returns the exact coordinate it sampled at, so each crop
    pixel reads back the native point the model's training crops took it from."""
    window = crop_window(box)
    for axis in (0, 1):
        ramp = Image.new("F", (800, 800))
        ramp.putdata([float((x, y)[axis]) for y in range(800) for x in range(800)])
        crop = ramp.transform(
            (INPUT_WIDTH, INPUT_HEIGHT),
            Image.Transform.AFFINE,
            sampling_coefficients(window),
            resample=Image.Resampling.BILINEAR,
        )
        for u, v in ((0, 0), (17, 203), (INPUT_WIDTH - 1, INPUT_HEIGHT - 1), (96, 128)):
            assert crop.getpixel((u, v)) == pytest.approx(
                to_native((float(u), float(v)), window)[axis], abs=1e-3
            )


# --- the decode -----------------------------------------------------------------


def peaked(size: int, at: int, height: float = 1.0) -> list[float]:
    row = [0.0] * size
    row[at] = height
    return row


def test_simcc_is_decoded_as_argmax_over_the_split_ratio_scored_by_the_smaller_peak() -> None:
    along_x = [peaked(X_BINS, 101, 0.8), peaked(X_BINS, 0, 0.3)]
    along_y = [peaked(Y_BINS, 255, 0.6), peaked(Y_BINS, Y_BINS - 1, 0.9)]

    points, scores = decode_simcc(along_x, along_y)

    assert points == ((50.5, 127.5), (0.0, (Y_BINS - 1) / 2))
    assert scores == pytest.approx((0.6, 0.3))


def test_a_tie_takes_the_first_maximum_and_a_flat_answer_keeps_its_position() -> None:
    tied = peaked(X_BINS, 10, 0.5)
    tied[20] = 0.5
    points, scores = decode_simcc([tied, [0.0] * X_BINS], [peaked(Y_BINS, 3), [0.0] * Y_BINS])

    assert points == ((5.0, 1.5), (0.0, 0.0))
    assert scores == pytest.approx((0.5, 0.0))


# --- the estimator, over a scripted runtime -----------------------------------------


def picture(size: tuple[int, int] = (640, 480)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (90, 120, 150)).save(buffer, format="PNG")
    return buffer.getvalue()


def request(boxes: Sequence[tuple[float, float, float, float]], **extra: Any) -> PredictionRequest:
    return PredictionRequest(
        targets=(PredictionTarget(asset_id=uuid4(), content=picture(), media_type="image/png"),),
        prompt=BoxPrompt(boxes=tuple(boxes)),
        **extra,
    )


class FakeSession:
    """Answers every crop with each joint ``j`` peaked at crop pixel ``(j + 10, 2 * j + 20)``."""

    def __init__(self, path: str, providers: list[Any], runtime: FakeRuntime) -> None:
        self.path = path
        self.providers = providers
        self._runtime = runtime

    def get_providers(self) -> list[str]:
        return self._runtime.loaded

    def run(self, names: list[str], feeds: dict[str, Any]) -> list[Any]:
        import numpy as np

        crops = feeds["input"]
        assert crops.dtype == np.float32
        assert crops.shape[1:] == (3, INPUT_HEIGHT, INPUT_WIDTH)
        assert len(crops) <= CROPS_PER_RUN
        self._runtime.batches.append(len(crops))
        along_x = np.zeros((len(crops), JOINTS, X_BINS), dtype=np.float32)
        along_y = np.zeros((len(crops), JOINTS, Y_BINS), dtype=np.float32)
        for joint in range(JOINTS):
            along_x[:, joint, 2 * (joint + 10)] = 0.9
            along_y[:, joint, 2 * (2 * joint + 20)] = 0.7
        return [along_x, along_y]


class FakeRuntime:
    def __init__(self, available: tuple[str, ...], loaded: list[str] | None = None) -> None:
        self.available = available
        self.loaded = list(available) if loaded is None else loaded
        self.batches: list[int] = []
        self.sessions: list[FakeSession] = []

    def get_available_providers(self) -> list[str]:
        return list(self.available)

    def InferenceSession(self, path: str, providers: list[Any]) -> FakeSession:  # noqa: N802
        session = FakeSession(path, providers, self)
        self.sessions.append(session)
        return session


@pytest.fixture
def placed() -> Path:
    """The pinned conversion's file laid down where a download puts it, at its pinned size."""
    manifest = pinned_manifest(RTMPOSE_MODEL_ID, RTMPOSE_REVISION)
    assert manifest is not None
    (file,) = manifest.files
    target = artifact_dir(manifest) / file.path
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as sink:
        sink.truncate(file.size)
    return target


def estimator(device: str = "cpu") -> RtmPoseEstimator:
    return RtmPoseEstimator(RTMPOSE_MODEL_ID, RTMPOSE_REVISION, device=device, connection_name="p")


def scripted(monkeypatch: pytest.MonkeyPatch, runtime: FakeRuntime) -> None:
    monkeypatch.setattr(rtmpose_provider, "onnx_runtime", lambda: runtime)


def test_each_box_is_answered_in_box_order_mapped_back_through_its_own_window(
    monkeypatch: pytest.MonkeyPatch, placed: Path
) -> None:
    runtime = FakeRuntime(("CPUExecutionProvider",))
    scripted(monkeypatch, runtime)
    asked = [(40.0, 60.0, 120.0, 300.0), (400.0, 80.0, 100.0, 280.0), (630.0, 470.0, 0.5, 0.5)]

    (answer,) = list(estimator().estimate(request(asked)))

    assert answer.model_ref == f"{RTMPOSE_MODEL_ID}@{RTMPOSE_REVISION}"
    assert len(answer.poses) == len(asked)
    for pose, box in zip(answer.poses, asked, strict=True):
        window = crop_window(box)
        expected = [to_native((joint + 10.0, 2 * joint + 20.0), window) for joint in range(JOINTS)]
        assert [c for point in pose.points for c in point] == pytest.approx(
            [c for point in expected for c in point]
        )
        assert pose.scores == pytest.approx([0.7] * JOINTS)
    assert runtime.sessions[0].path == str(placed)
    assert runtime.sessions[0].providers == ["CPUExecutionProvider"]


def test_a_crowd_is_run_in_bounded_batches(monkeypatch: pytest.MonkeyPatch, placed: Path) -> None:
    runtime = FakeRuntime(("CPUExecutionProvider",))
    scripted(monkeypatch, runtime)
    crowd = [(float(index), 10.0, 20.0, 40.0) for index in range(CROPS_PER_RUN * 2 + 3)]

    (answer,) = list(estimator().estimate(request(crowd)))

    assert runtime.batches == [CROPS_PER_RUN, CROPS_PER_RUN, 3]
    assert len(answer.poses) == len(crowd)


def test_cuda_is_asked_for_on_the_named_device(
    monkeypatch: pytest.MonkeyPatch, placed: Path
) -> None:
    runtime = FakeRuntime(("CUDAExecutionProvider", "CPUExecutionProvider"))
    scripted(monkeypatch, runtime)

    list(estimator("cuda:1").estimate(request([(0.0, 0.0, 10.0, 10.0)])))

    assert runtime.sessions[0].providers == [
        ("CUDAExecutionProvider", {"device_id": 1}),
        "CPUExecutionProvider",
    ]


@pytest.mark.parametrize(
    ("device", "available", "loaded"),
    [
        ("cuda", ("CPUExecutionProvider",), None),
        ("cuda", ("CUDAExecutionProvider", "CPUExecutionProvider"), ["CPUExecutionProvider"]),
        ("mps", ("CPUExecutionProvider",), None),
    ],
    ids=["no-cuda-build", "cuda-libraries-missing", "another-device"],
)
def test_a_device_onnx_runtime_cannot_serve_is_refused_never_run_on_the_cpu(
    monkeypatch: pytest.MonkeyPatch,
    placed: Path,
    device: str,
    available: tuple[str, ...],
    loaded: list[str] | None,
) -> None:
    runtime = FakeRuntime(available, loaded)
    scripted(monkeypatch, runtime)

    with pytest.raises(InferenceDeviceUnavailable):
        list(estimator(device).estimate(request([(0.0, 0.0, 10.0, 10.0)])))
    assert runtime.batches == []


def test_a_missing_conversion_is_refused_before_the_runtime_is_imported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def never() -> None:
        raise AssertionError("the runtime was imported")

    monkeypatch.setattr(rtmpose_provider, "onnx_runtime", never)
    with pytest.raises(InferenceConnectionNotSetUp):
        list(estimator().estimate(request([(0.0, 0.0, 10.0, 10.0)])))


@pytest.mark.parametrize(
    "prompt",
    [TextPrompt(phrases=("person",)), PointPrompt(positive=((1.0, 1.0),))],
    ids=["text", "point"],
)
def test_a_prompt_other_than_boxes_is_refused_naming_what_it_takes(prompt: Any) -> None:
    asked = PredictionRequest(
        targets=(PredictionTarget(asset_id=uuid4(), content=picture(), media_type="image/png"),),
        prompt=prompt,
    )
    with pytest.raises(UnsupportedPrompt, match="box prompts"):
        list(estimator().estimate(asked))


def test_a_task_other_than_pose_is_refused() -> None:
    with pytest.raises(UnsupportedTask):
        list(estimator().estimate(request([(0.0, 0.0, 10.0, 10.0)], task=Task.DETECT)))


# --- the runtime ------------------------------------------------------------------


def test_no_onnx_runtime_is_refused_with_how_to_install_it(monkeypatch: pytest.MonkeyPatch) -> None:
    def absent(name: str) -> str:
        raise _extra.PackageNotFoundError(name)

    def unimportable(name: str) -> Any:
        raise ImportError(name)

    monkeypatch.setattr(_extra, "version", absent)
    monkeypatch.setattr(_extra, "import_module", unimportable)
    with pytest.raises(LocalInferenceUnavailable, match=r"visionset\[onnx\]"):
        _extra.onnx_runtime()


def test_both_onnx_runtime_builds_installed_together_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_extra, "version", lambda name: "1.29.0")
    with pytest.raises(BrokenRuntimeDependency, match="onnxruntime-gpu"):
        _extra.onnx_runtime()


def test_an_installed_build_that_will_not_import_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def only_cpu(name: str) -> str:
        if name == "onnxruntime":
            return "1.29.0"
        raise _extra.PackageNotFoundError(name)

    def unimportable(name: str) -> Any:
        raise ImportError(name)

    monkeypatch.setattr(_extra, "version", only_cpu)
    monkeypatch.setattr(_extra, "import_module", unimportable)
    with pytest.raises(BrokenRuntimeDependency):
        _extra.onnx_runtime()


# --- the weights source -------------------------------------------------------------


def connection(model_id: str = RTMPOSE_MODEL_ID, revision: str = RTMPOSE_REVISION) -> Any:
    return InferenceConnection(
        name="pose",
        connection_type=ConnectionType.LOCAL,
        model_id=model_id,
        model_revision=revision,
        device="cpu",
        precision="fp32",
        setup_state=ConnectionSetupState.READY,
    )


def test_the_inventory_reads_the_pinned_size_without_hashing(placed: Path) -> None:
    held = RtmPoseProvider().inventory(connection())
    assert held.status is WeightsAvailability.AVAILABLE
    assert held.bytes_cached == held.bytes_total == placed.stat().st_size


def test_a_model_the_driver_does_not_pin_has_nothing_cached_and_no_price() -> None:
    other = connection("someone/rtmpose-l", "a" * 40)
    assert RtmPoseProvider().inventory(other).status is WeightsAvailability.MISSING
    with pytest.raises(ModelNotFound):
        RtmPoseProvider().price(other.model_id, other.model_revision)


class Served(io.BytesIO):
    def __enter__(self) -> Served:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def a_small_artifact(content: bytes) -> Any:
    manifest = pinned_manifest(RTMPOSE_MODEL_ID, RTMPOSE_REVISION)
    assert manifest is not None
    (file,) = manifest.files
    pinned = file.model_copy(
        update={"size": len(content), "sha256": hashlib.sha256(content).hexdigest()}
    )
    return SimpleNamespace(model_id=manifest.model_id, revision=manifest.revision, files=(pinned,))


def test_a_download_is_kept_only_when_its_size_and_digest_are_the_pinned_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = b"an onnx graph"
    artifact = a_small_artifact(content)
    asked: list[str] = []

    def serve(url: str) -> Served:
        asked.append(url)
        return Served(content)

    monkeypatch.setattr(pinned_artifacts, "_open", serve)
    target = fetch_artifact(artifact)

    (file,) = artifact.files
    assert (target / file.path).read_bytes() == content
    assert asked == [
        f"https://models.robomous.ai/models/rtmpose-m-coco-256x192/{RTMPOSE_REVISION}/{file.path}"
    ]
    assert list(target.glob("*.partial")) == []


def test_other_bytes_from_the_host_are_refused_and_nothing_is_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact = a_small_artifact(b"an onnx graph")
    monkeypatch.setattr(pinned_artifacts, "_open", lambda url: Served(b"an onnx grapH"))

    with pytest.raises(WeightsDamaged):
        fetch_artifact(artifact)
    assert not any(pinned_artifacts.artifact_dir(artifact).glob("*"))


def test_offline_a_missing_file_is_refused_without_a_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def never(url: str) -> Served:
        raise AssertionError("asked the network")

    monkeypatch.setattr(pinned_artifacts, "_open", never)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    with pytest.raises(WeightsIncomplete):
        fetch_artifact(a_small_artifact(b"x"))


def test_a_mirror_must_be_https(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VISIONSET_MODEL_HOST", "http://mirror.example")
    with pytest.raises(LocalInferenceUnavailable, match="https"):
        fetch_artifact(a_small_artifact(b"x"))


def placed_bytes(artifact: Any, content: bytes) -> Path:
    (file,) = artifact.files
    target = artifact_dir(artifact) / file.path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return target


def test_a_file_on_disk_is_kept_only_when_its_digest_is_the_pinned_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = b"an onnx graph"
    artifact = a_small_artifact(content)
    on_disk = placed_bytes(artifact, b"an onnx grapH")
    asked: list[str] = []

    def serve(url: str) -> Served:
        asked.append(url)
        return Served(content)

    monkeypatch.setattr(pinned_artifacts, "_open", serve)
    fetch_artifact(artifact)
    assert len(asked) == 1
    assert on_disk.read_bytes() == content

    fetch_artifact(artifact)
    assert len(asked) == 1


def test_offline_a_file_on_disk_that_does_not_match_is_refused_without_a_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact = a_small_artifact(b"an onnx graph")
    placed_bytes(artifact, b"an onnx grapH")

    def never(url: str) -> Served:
        raise AssertionError("asked the network")

    monkeypatch.setattr(pinned_artifacts, "_open", never)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    with pytest.raises(WeightsIncomplete, match="does not match"):
        fetch_artifact(artifact)


@contextmanager
def answering(raw: bytes) -> Iterator[str]:
    """A local HTTP server that answers one request with exactly ``raw``, then hangs up."""
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]

    def once() -> None:
        connection, _ = listener.accept()
        with connection:
            connection.recv(65536)
            connection.sendall(raw)

    worker = threading.Thread(target=once, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        worker.join(timeout=5)
        listener.close()


def through(monkeypatch: pytest.MonkeyPatch, base: str) -> None:
    monkeypatch.setattr(
        pinned_artifacts,
        "_open",
        lambda url: pinned_artifacts._OPENER.open(f"{base}/file", timeout=5),
    )


@pytest.mark.parametrize(
    "raw",
    [
        b"HTTP/1.1 200 OK\r\nContent-Length: 13\r\nConnection: close\r\n\r\nan onnx",
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\nd\r\nan onnx",
    ],
    ids=["content-length", "chunked"],
)
def test_a_transfer_that_ends_early_is_a_failed_transfer_not_other_bytes(
    monkeypatch: pytest.MonkeyPatch, raw: bytes
) -> None:
    artifact = a_small_artifact(b"an onnx graph")
    with answering(raw) as base:
        through(monkeypatch, base)
        with pytest.raises(LocalInferenceUnavailable) as refused:
            fetch_artifact(artifact)
    assert not isinstance(refused.value, WeightsDamaged)
    assert not any(pinned_artifacts.artifact_dir(artifact).glob("*"))


def test_a_whole_response_of_other_bytes_is_still_damaged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact = a_small_artifact(b"an onnx graph")
    raw = b"HTTP/1.1 200 OK\r\nContent-Length: 7\r\nConnection: close\r\n\r\nan onnx"
    with answering(raw) as base:
        through(monkeypatch, base)
        with pytest.raises(WeightsDamaged):
            fetch_artifact(artifact)


def test_a_redirect_away_from_https_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    artifact = a_small_artifact(b"an onnx graph")
    raw = (
        b"HTTP/1.1 302 Found\r\nLocation: http://mirror.example/file\r\n"
        b"Content-Length: 0\r\nConnection: close\r\n\r\n"
    )
    with answering(raw) as base:
        through(monkeypatch, base)
        with pytest.raises(LocalInferenceUnavailable, match="not https"):
            fetch_artifact(artifact)
    assert not any(pinned_artifacts.artifact_dir(artifact).glob("*"))


def test_a_redirect_to_https_is_followed() -> None:
    handler = pinned_artifacts._HttpsOnlyRedirects()
    followed = handler.redirect_request(
        pinned_artifacts.Request("https://models.robomous.ai/a"),
        io.BytesIO(),
        302,
        "Found",
        pinned_artifacts.http.client.HTTPMessage(),
        "https://mirror.example/a",
    )
    assert followed is not None
    assert followed.full_url == "https://mirror.example/a"
