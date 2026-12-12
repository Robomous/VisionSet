"""The SigLIP 2 embedder: what it declares, what the model is shown, and what it refuses.

Nothing here downloads weights. The forward pass runs a tiny randomly initialised
``SiglipModel``; a recording processor stands in for the image processor to show what
reached it.
"""

from __future__ import annotations

import io
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image, ImageChops
from tests.fixtures.local_inference import require_local_inference
from tests.inference.test_siglip_provider import MODEL_ID, REVISION, a_loaded_classifier

from visionset.inference import siglip_embedder
from visionset.inference.siglip_embedder import (
    DEFAULT_MODEL_ID,
    DEFAULT_REVISION,
    IMAGE_BATCH,
    NEUTRAL,
    SiglipEmbedder,
    embedding_session,
    preprocessing_hash,
    workspace_embedder,
)
from visionset.inference.siglip_provider import SiglipClassifier
from visionset.kernel.domain import (
    EMBEDDING_TOLERANCE,
    AdmissionState,
    AdmissionVerdict,
    AssetTarget,
    BboxGeometry,
    EmbeddingKey,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    RegionCrop,
    RegionTarget,
    embeddings_within_tolerance,
)
from visionset.kernel.errors import (
    CorruptMedia,
    EmbeddingInvalid,
    InferenceConnectionNotRunnable,
    InferenceConnectionNotSetUp,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import EmbeddingProvider
from visionset.kernel.services import WorkspaceService

WIDTH, HEIGHT = 64, 48
BOX = BboxGeometry(x=1.0, y=1.0, width=2.0, height=2.0)


def a_picture() -> Image.Image:
    picture = Image.new("RGB", (WIDTH, HEIGHT))
    picture.putdata(
        [(x * 4 % 256, y * 5 % 256, (x + y) % 256) for y in range(HEIGHT) for x in range(WIDTH)]
    )
    return picture


def png(picture: Image.Image) -> bytes:
    out = io.BytesIO()
    picture.save(out, format="PNG")
    return out.getvalue()


class Recording:
    """The real image processor, remembering the pictures it was handed."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.calls: list[list[Image.Image]] = []

    def __call__(self, *, images: list[Image.Image], **options: Any) -> Any:
        self.calls.append([one.copy() for one in images])
        return self.inner(images=images, **options)

    @property
    def seen(self) -> list[Image.Image]:
        return [one for call in self.calls for one in call]


def an_embedder(
    content: dict[str, bytes] | None = None,
) -> tuple[SiglipEmbedder, Recording, Any, dict[str, bytes]]:
    classifier, model, tokenizer, processor = a_loaded_classifier()
    recording = Recording(processor)
    classifier._loaded = (tokenizer, recording, model, "cpu", False)
    held = {"picture": png(a_picture())} if content is None else content

    def read(content_hash: str) -> bytes:
        if content_hash not in held:
            raise FileNotFoundError(content_hash)
        return held[content_hash]

    embedder = SiglipEmbedder(read, classifier=classifier)
    return embedder, recording, model, held


def region(crop: RegionCrop, key: str = "r") -> RegionTarget:
    return RegionTarget(EmbeddingKey(key), uuid4(), None, BOX, crop)


def request(
    embedder: SiglipEmbedder,
    *,
    regions: tuple[RegionTarget, ...] = (),
    asset_key: str | None = None,
    content_hash: str = "picture",
) -> EmbeddingRequest:
    target = AssetTarget(
        uuid4(),
        content_hash,
        None if asset_key is None else EmbeddingKey(asset_key),
        regions,
    )
    return EmbeddingRequest(embedder.model, (target,))


def run(embedder: SiglipEmbedder, asked: EmbeddingRequest) -> list[EmbeddingResult]:
    return list(embedder.embed(asked))


def reference(model: Any, processor: Any, picture: Image.Image) -> list[float]:
    import torch

    with torch.inference_mode():
        pixels = processor(images=[picture], return_tensors="pt")["pixel_values"]
        row: list[float] = model.get_image_features(pixel_values=pixels).pooler_output[0].tolist()
    return row


def same(left: Image.Image, right: Image.Image) -> bool:
    return left.size == right.size and ImageChops.difference(left, right).getbbox() is None


# --- identity --------------------------------------------------------------------


def test_the_port_is_implemented_and_the_model_is_the_pinned_checkpoint() -> None:
    embedder = SiglipEmbedder(lambda _: b"")
    assert isinstance(embedder, EmbeddingProvider)
    assert embedder.model == EmbeddingModel(
        model_id=MODEL_ID,
        revision=REVISION,
        preprocessing_hash=preprocessing_hash(MODEL_ID, REVISION),
    )


def test_the_preprocessing_hash_is_deterministic_and_pins_every_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = preprocessing_hash(MODEL_ID, REVISION)
    assert first == preprocessing_hash(MODEL_ID, REVISION)
    assert len(first) == 64
    monkeypatch.setattr(
        siglip_embedder,
        "PREPROCESSING_RULE",
        {**siglip_embedder.PREPROCESSING_RULE, "padding": "reflect"},
    )
    assert preprocessing_hash(MODEL_ID, REVISION) != first


def test_the_hash_follows_the_checkpoints_pinned_processor_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = preprocessing_hash(MODEL_ID, REVISION)
    real = siglip_embedder.manifests.manifest_for(MODEL_ID, REVISION)
    assert real is not None
    changed = SimpleNamespace(
        files=[
            SimpleNamespace(
                path=one.path,
                sha256="0" * 64 if one.path.startswith("preprocessor") else one.sha256,
            )
            for one in real.files
        ]
    )
    monkeypatch.setattr(siglip_embedder.manifests, "manifest_for", lambda *_: changed)
    assert preprocessing_hash(MODEL_ID, REVISION) != first


def test_another_checkpoint_is_refused_before_anything_is_read() -> None:
    with pytest.raises(InferenceConnectionNotRunnable, match="not a curated SigLIP 2"):
        SiglipEmbedder(lambda _: b"", model_id="google/siglip2-large-patch16-256")
    with pytest.raises(InferenceConnectionNotRunnable, match="not a curated SigLIP 2"):
        SiglipEmbedder(lambda _: b"", revision="1" * 40)


def test_an_unadmitted_curated_checkpoint_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    unadmitted = SimpleNamespace(
        model_id=MODEL_ID,
        model_revision=REVISION,
        admission=AdmissionVerdict(state=AdmissionState.DENIED, reason="licence withdrawn"),
    )
    monkeypatch.setattr(siglip_embedder, "CURATED", (unadmitted,))
    with pytest.raises(InferenceConnectionNotRunnable, match="licence withdrawn"):
        SiglipEmbedder(lambda _: b"")


# --- what the model is shown -------------------------------------------------------


def test_the_vector_is_the_models_raw_pooled_feature_for_each_key_in_order() -> None:
    embedder, recording, model, _ = an_embedder()
    crop = RegionCrop(8, 4, 20, 20)
    asked = request(
        embedder, asset_key="asset", regions=(region(crop, "first"), region(crop, "second"))
    )

    answers = run(embedder, asked)

    assert [one.key for one in answers] == ["asset", "first", "second"]
    assert all(one.vector.dimension == model.config.vision_config.hidden_size for one in answers)
    picture = a_picture()
    window = picture.crop((8, 4, 28, 24))
    for answer, shown in zip(answers, [picture, window, window], strict=True):
        expected = reference(model, recording.inner, shown)
        assert all(
            abs(a - b) <= EMBEDDING_TOLERANCE * (1 + abs(b))
            for a, b in zip(answer.vector.values, expected, strict=True)
        )


def test_identical_input_gives_the_same_vector() -> None:
    embedder, _, _, _ = an_embedder()
    asked = request(embedder, asset_key="asset", regions=(region(RegionCrop(0, 0, 30, 30)),))
    first, second = run(embedder, asked), run(embedder, asked)
    assert all(
        embeddings_within_tolerance(a.vector, b.vector) for a, b in zip(first, second, strict=True)
    )


def test_a_region_is_the_kernels_window_and_nothing_else() -> None:
    embedder, recording, _, _ = an_embedder()
    run(embedder, request(embedder, regions=(region(RegionCrop(8, 4, 20, 20)),)))
    (seen,) = recording.seen
    assert same(seen, a_picture().crop((8, 4, 28, 24)))


def test_a_whole_asset_is_shown_as_it_is() -> None:
    embedder, recording, _, _ = an_embedder()
    run(embedder, request(embedder, asset_key="asset"))
    (seen,) = recording.seen
    assert same(seen, a_picture())


def test_a_window_that_is_not_square_is_padded_with_the_neutral_grey_and_centred() -> None:
    embedder, recording, _, _ = an_embedder()
    run(embedder, request(embedder, regions=(region(RegionCrop(8, 4, 20, 10)),)))
    (seen,) = recording.seen
    window = a_picture().crop((8, 4, 28, 14))
    assert seen.size == (20, 20)
    assert same(seen.crop((0, 5, 20, 15)), window)
    assert seen.getpixel((0, 0)) == NEUTRAL
    assert seen.getpixel((19, 19)) == NEUTRAL


def test_the_mask_hides_the_pixels_outside_the_region_only_when_the_crop_carries_one() -> None:
    embedder, recording, _, _ = an_embedder()
    plain = RegionCrop(8, 4, 4, 4)
    masked = RegionCrop(8, 4, 4, 4, mask_runs=(0, 8, 8))

    run(embedder, request(embedder, regions=(region(plain, "a"), region(masked, "b"))))

    unmasked, hidden = recording.seen
    window = a_picture().crop((8, 4, 12, 8))
    assert same(unmasked, window)
    assert same(hidden.crop((0, 0, 2, 4)), window.crop((0, 0, 2, 4)))
    assert all(hidden.getpixel((x, y)) == NEUTRAL for x in (2, 3) for y in range(4))


def test_more_than_one_batch_is_answered_in_order() -> None:
    embedder, recording, _, _ = an_embedder()
    regions = tuple(region(RegionCrop(i, 0, 8, 8), f"k{i}") for i in range(IMAGE_BATCH + 4))

    answers = run(embedder, request(embedder, regions=regions))

    assert [one.key for one in answers] == [f"k{i}" for i in range(IMAGE_BATCH + 4)]
    assert [len(call) for call in recording.calls] == [IMAGE_BATCH, 4]


# --- refusals ---------------------------------------------------------------------------


def test_a_request_for_another_model_identity_is_refused() -> None:
    embedder, _, _, _ = an_embedder()
    other = EmbeddingModel(model_id=MODEL_ID, revision=REVISION, preprocessing_hash="other")
    asked = EmbeddingRequest(other, request(embedder, asset_key="a").assets)
    with pytest.raises(EmbeddingInvalid, match="another model identity"):
        run(embedder, asked)


@pytest.mark.parametrize(
    "crop",
    [RegionCrop(50, 0, 20, 20), RegionCrop(0, 40, 20, 20), RegionCrop(-1, 0, 8, 8)],
)
def test_a_window_outside_the_image_is_refused(crop: RegionCrop) -> None:
    embedder, _, _, _ = an_embedder()
    with pytest.raises(EmbeddingInvalid, match="not inside"):
        run(embedder, request(embedder, regions=(region(crop),)))


def test_a_mask_of_another_size_than_its_window_is_refused() -> None:
    embedder, _, _, _ = an_embedder()
    with pytest.raises(EmbeddingInvalid, match="mask covers"):
        run(embedder, request(embedder, regions=(region(RegionCrop(0, 0, 4, 4, (0, 8))),)))


def test_bytes_that_are_not_an_image_are_a_refusal_not_a_crash() -> None:
    embedder, _, _, _ = an_embedder({"picture": b"not an image"})
    with pytest.raises(CorruptMedia, match="cannot be decoded"):
        run(embedder, request(embedder, asset_key="asset"))


def test_content_missing_from_the_blob_store_is_a_corrupt_workspace() -> None:
    embedder, _, _, _ = an_embedder()
    with pytest.raises(WorkspaceCorrupt, match="blob store"):
        run(embedder, request(embedder, asset_key="asset", content_hash="gone"))


def test_weights_missing_from_the_cache_are_a_refusal_and_nothing_is_downloaded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    require_local_inference()
    import huggingface_hub

    empty = tmp_path / "hub"
    empty.mkdir()
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_CACHE", str(empty))
    import huggingface_hub.file_download as downloads
    import huggingface_hub.hf_api as hub_api

    reached: list[str] = []

    def forbidden(name: str) -> Any:
        def call(*args: Any, **kwargs: Any) -> None:
            reached.append(name)
            raise OSError("no network in this test")

        return call

    for name in ("http_get", "get_hf_file_metadata", "xet_get", "_download_to_tmp_and_move"):
        monkeypatch.setattr(downloads, name, forbidden(name))
    monkeypatch.setattr(hub_api.HfApi, "model_info", forbidden("model_info"))
    embedder = SiglipEmbedder(lambda _: png(a_picture()))

    with pytest.raises(InferenceConnectionNotSetUp) as refused:
        run(embedder, request(embedder, asset_key="asset"))

    message = str(refused.value)
    assert f"{MODEL_ID}@{REVISION}" in message
    assert "visionset inference download" in message
    assert "connection ''" not in message
    assert reached == []
    assert list(empty.iterdir()) == []


def test_a_classifier_for_another_checkpoint_is_refused_at_construction() -> None:
    classifier = SiglipClassifier("acme/other", "2" * 40, device="cpu", precision=None)
    with pytest.raises(InferenceConnectionNotRunnable, match="acme/other"):
        SiglipEmbedder(lambda _: b"", classifier=classifier)


def test_a_classifier_loaded_in_half_precision_is_refused() -> None:
    embedder, _, model, _ = an_embedder()
    classifier = embedder._classifier
    tokenizer, processor, _, device, _ = classifier._loaded  # type: ignore[misc]
    classifier._loaded = (tokenizer, processor, model, device, True)
    with pytest.raises(InferenceConnectionNotRunnable, match="half precision"):
        run(embedder, request(embedder, asset_key="asset"))


# --- decoding and memory ------------------------------------------------------------------


def test_an_image_is_turned_upright_by_its_exif_orientation() -> None:
    sideways = Image.new("RGB", (40, 20), (255, 0, 0))
    sideways.paste((0, 0, 255), (0, 0, 20, 20))
    exif = Image.Exif()
    exif[0x0112] = 6
    out = io.BytesIO()
    sideways.save(out, format="JPEG", quality=100, subsampling=0, exif=exif)
    embedder, recording, _, _ = an_embedder({"picture": out.getvalue()})

    run(embedder, request(embedder, asset_key="asset"))

    (seen,) = recording.seen
    assert seen.size == (20, 40)


@pytest.mark.parametrize("mode", ["P", "RGBA", "L"])
def test_an_image_that_is_not_rgb_is_converted_to_rgb(mode: str) -> None:
    embedder, recording, _, _ = an_embedder({"picture": png(a_picture().convert(mode))})
    run(embedder, request(embedder, asset_key="asset"))
    (seen,) = recording.seen
    assert seen.mode == "RGB"


def test_a_batch_is_flushed_once_the_pixels_held_reach_the_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    embedder, recording, _, _ = an_embedder()
    monkeypatch.setattr(siglip_embedder, "PIXEL_BUDGET", WIDTH * HEIGHT * 2)
    assets = tuple(AssetTarget(uuid4(), "picture", EmbeddingKey(f"a{i}"), ()) for i in range(5))

    answers = list(embedder.embed(EmbeddingRequest(embedder.model, assets)))

    assert [one.key for one in answers] == [f"a{i}" for i in range(5)]
    assert [len(call) for call in recording.calls] == [2, 2, 1]


@pytest.fixture()
def shared_classifier(monkeypatch: pytest.MonkeyPatch) -> SiglipClassifier:
    classifier, model, tokenizer, processor = a_loaded_classifier()
    classifier._loaded = (tokenizer, processor, model, "cpu", False)
    monkeypatch.setitem(
        siglip_embedder._CLASSIFIERS, (DEFAULT_MODEL_ID, DEFAULT_REVISION, "cpu"), classifier
    )
    return classifier


def test_the_workspace_embedder_reads_asset_bytes_from_the_blob_store(
    tmp_path: Path, shared_classifier: SiglipClassifier
) -> None:
    with WorkspaceService.init(tmp_path / "ws") as workspace:
        content_hash = workspace.blob_store.put(io.BytesIO(png(a_picture())))
        embedder = workspace_embedder(workspace)
        asked = request(embedder, asset_key="asset", content_hash=content_hash)

        (answer,) = run(embedder, asked)

    assert answer.key == "asset"
    assert embedder.model.model_id == DEFAULT_MODEL_ID
    assert answer.vector.dimension == 16


def test_every_workspace_embedder_shares_the_one_loaded_model(
    tmp_path: Path, shared_classifier: SiglipClassifier
) -> None:
    with WorkspaceService.init(tmp_path / "ws") as workspace:
        first = workspace_embedder(workspace)
        second = workspace_embedder(workspace)

    assert first._classifier is shared_classifier
    assert second._classifier is shared_classifier


def test_embedding_sessions_never_overlap(
    tmp_path: Path, shared_classifier: SiglipClassifier
) -> None:
    active = peak = 0
    guard = threading.Lock()
    with WorkspaceService.init(tmp_path / "ws") as workspace:

        def work() -> None:
            nonlocal active, peak
            with embedding_session(workspace):
                with guard:
                    active += 1
                    peak = max(peak, active)
                time.sleep(0.05)
                with guard:
                    active -= 1

        threads = [threading.Thread(target=work) for _ in range(4)]
        for one in threads:
            one.start()
        for one in threads:
            one.join()

    assert peak == 1
