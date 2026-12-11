"""TIPSv2 DPT: the first checkpoint admitted for metric depth (#1714).

The family, entry, manifest and evidence are checked as data. The runner is
driven against a randomly initialised checkpoint of the real class and held to
the library's own depth post-processing. The pinned weights themselves run only
where they are already in the Hub cache: nothing here downloads.
"""

from __future__ import annotations

import io
import math
import os
import statistics
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final
from uuid import uuid4

import pytest
from PIL import Image
from tests.fixtures.local_inference import require_local_inference
from tests.fixtures.media import write_exif_rotated_image

from visionset.inference import evidence, manifests, offers_for
from visionset.inference import tipsv2_provider as tipsv2
from visionset.inference.availability import missing_files
from visionset.inference.families import declared_family
from visionset.inference.prelabel import OutputSelection, resolve_offers
from visionset.inference.tipsv2_provider import (
    CURATED,
    MODEL_ID,
    REVISION,
    TIPSV2_DPT_FAMILY,
    TIPSV2_FAMILIES,
    Tipsv2DepthEstimator,
    Tipsv2DepthProvider,
)
from visionset.kernel.domain import (
    AdmissionState,
    ClassListPrompt,
    ConnectionSetupState,
    ConnectionType,
    DepthLossKind,
    DepthSemantics,
    InferenceConnection,
    ModelCapability,
    NoPrompt,
    PointPrompt,
    Precision,
    PredictionRequest,
    PredictionTarget,
    Prompt,
    Task,
    TextPrompt,
)
from visionset.kernel.errors import (
    InferenceConnectionNotRunnable,
    UnsupportedPrompt,
    UnsupportedTask,
)


def a_connection(**overrides: Any) -> InferenceConnection:
    fields: dict[str, Any] = {
        "name": "depth",
        "connection_type": ConnectionType.LOCAL,
        "model_id": MODEL_ID,
        "model_revision": REVISION,
        "model_family": TIPSV2_DPT_FAMILY,
        "device": "cpu",
        "precision": Precision.FP32,
        "setup_state": ConnectionSetupState.READY,
    }
    fields.update(overrides)
    return InferenceConnection(**fields)


def png_of(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    image = Image.new("RGB", (width, height))
    image.putdata(
        [((x * 13) % 256, (y * 29) % 256, 90) for y in range(height) for x in range(width)]
    )
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def a_request(
    prompt: Prompt | None = None, content: bytes | None = None, **extra: Any
) -> PredictionRequest:
    return PredictionRequest(
        targets=(
            PredictionTarget(
                asset_id=uuid4(), content=content or png_of(8, 6), media_type="image/png"
            ),
        ),
        prompt=prompt or NoPrompt(),
        **extra,
    )


# --- the family, the entry and its evidence ----------------------------------------


def test_the_family_offers_depth_unprompted_and_nothing_else() -> None:
    (offer,) = TIPSV2_FAMILIES[TIPSV2_DPT_FAMILY].offers
    assert (offer.task, offer.prompt, offer.produces) == (
        Task.DEPTH,
        ModelCapability.UNPROMPTED,
        frozenset(),
    )


def test_the_pinned_checkpoint_is_admitted_for_depth_as_metric() -> None:
    (entry,) = CURATED
    assert (entry.model_id, entry.model_revision, entry.family) == (
        "google/tipsv2-b14-dpt",
        "da81b552538c453432e7a1efea39737c89580424",
        TIPSV2_DPT_FAMILY,
    )
    assert entry.depth is not None
    assert entry.depth.semantics is DepthSemantics.METRIC
    assert entry.depth.evidence.revision == REVISION
    assert entry.admission.state is AdmissionState.ADMITTED
    assert entry.depth_admission.state is AdmissionState.ADMITTED


def test_the_weights_licence_is_the_card_at_the_pinned_commit_and_the_data_is_a_caveat() -> None:
    found = evidence.tipsv2_dpt(MODEL_ID, REVISION)
    (weights,) = found.weights_license
    assert (weights.license, weights.revision) == ("Apache-2.0", REVISION)
    assert weights.source.endswith(f"/{REVISION}/README.md")
    assert found.training_data
    for item in found.training_data:
        assert item.note.startswith(evidence.LINEAGE_CAVEAT)
    assert evidence.TORCHVISION in found.runtime_dependencies


def test_the_manifest_pins_three_files_and_no_code_under_the_depth_adapter() -> None:
    manifest = manifests.manifest_for(MODEL_ID, REVISION)
    assert manifest is not None
    assert manifest.curated is True
    assert manifest.adapter.name == TIPSV2_DPT_FAMILY
    assert [(offer.task, offer.prompt) for offer in manifest.offers] == [
        (Task.DEPTH, ModelCapability.UNPROMPTED)
    ]
    files = {one.path: one for one in manifest.files}
    assert sorted(files) == ["config.json", "model.safetensors", "preprocessor_config.json"]
    assert files["model.safetensors"].sha256 == (
        "718757c7c816630bbe2a9ac9bdce4ee3ec22f2e1ddbb32c838ff569dc15f88a9"
    )


def test_the_published_config_names_its_type_whatever_class_it_lists() -> None:
    assert declared_family(TIPSV2_DPT_FAMILY, ["TIPSv2DPTModel"]) == TIPSV2_DPT_FAMILY


def test_only_the_pinned_local_connection_is_offered_depth() -> None:
    providers = {"tipsv2": Tipsv2DepthProvider()}
    assert [offer.task for offer in offers_for(a_connection(), providers)] == [Task.DEPTH]
    assert offers_for(a_connection(model_revision="b" * 40), providers) == ()
    assert offers_for(a_connection(model_id="google/tipsv2-l14-dpt"), providers) == ()


def test_pre_labeling_cannot_ask_this_family_anything() -> None:
    for selection in (OutputSelection(), OutputSelection(task=Task.DEPTH)):
        with pytest.raises(UnsupportedTask):
            resolve_offers(TIPSV2_FAMILIES[TIPSV2_DPT_FAMILY], selection, connection_name="depth")


def test_the_family_builds_its_runner() -> None:
    runner = Tipsv2DepthProvider().build(
        a_connection(), family=TIPSV2_DPT_FAMILY, workspace_root=Path(".")
    )
    assert type(runner) is Tipsv2DepthEstimator


# --- what the runner refuses ---------------------------------------------------------


class _Unloadable(Tipsv2DepthEstimator):
    def _load(self) -> Any:
        raise AssertionError("a refusal must come before the model is loaded")


def an_unloadable() -> _Unloadable:
    return _Unloadable(MODEL_ID, REVISION, device="cpu", precision=None)


@pytest.mark.parametrize(
    "prompt",
    [
        TextPrompt(phrases=("wall",)),
        PointPrompt(positive=((1.0, 1.0),)),
        ClassListPrompt(classes=("wall",)),
    ],
    ids=["text", "points", "classes"],
)
def test_the_runner_refuses_any_prompt_before_loading(prompt: Prompt) -> None:
    with pytest.raises(UnsupportedPrompt, match="from nothing"):
        list(an_unloadable().estimate_depth(a_request(prompt)))


def test_the_runner_refuses_another_task_before_loading() -> None:
    with pytest.raises(UnsupportedTask, match="depth only"):
        list(an_unloadable().estimate_depth(a_request(task=Task.SEMANTIC)))


@pytest.mark.parametrize(
    "config",
    [
        {"model_type": "dpt", "min_depth": 0.001, "max_depth": 10.0},
        {"model_type": TIPSV2_DPT_FAMILY, "min_depth": 0.0, "max_depth": 10.0},
        {"model_type": TIPSV2_DPT_FAMILY, "min_depth": 5.0, "max_depth": 1.0},
        {"model_type": TIPSV2_DPT_FAMILY},
    ],
    ids=["another-type", "zero-floor", "inverted", "no-bins"],
)
def test_a_config_without_metric_bins_is_not_run(config: dict[str, Any]) -> None:
    with pytest.raises(InferenceConnectionNotRunnable):
        tipsv2.require_depth_checkpoint(SimpleNamespace(**config), model_ref="m@r")


# --- the forward pass ------------------------------------------------------------------


def _tiny_checkpoint(directory: Path) -> Path:
    """A randomly initialised ``Tipsv2DptForDepthEstimation``, small enough for CI."""
    import torch
    import transformers

    config = transformers.Tipsv2DptConfig(
        backbone_config={
            "model_type": "tipsv2_vision_model",
            "hidden_size": 32,
            "num_hidden_layers": 4,
            "num_attention_heads": 2,
            "image_size": 28,
            "patch_size": 14,
            "out_indices": [1, 2, 3, 4],
            "num_register_tokens": 1,
            "apply_layernorm": True,
            "reshape_hidden_states": False,
        },
        neck_hidden_sizes=[8, 8, 16, 16],
        fusion_hidden_size=16,
        num_depth_bins=8,
    )
    torch.manual_seed(0)
    transformers.Tipsv2DptForDepthEstimation(config).save_pretrained(directory)
    transformers.Tipsv2DptImageProcessor(size={"height": 28, "width": 28}).save_pretrained(
        directory
    )
    return directory


def test_a_real_checkpoint_answers_metres_as_the_library_post_processes_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 40 x 24 picture, so a swapped width and height cannot pass."""
    require_local_inference()
    import torch
    import transformers

    checkpoint = _tiny_checkpoint(tmp_path / "tipsv2")
    monkeypatch.setattr(tipsv2, "require_safetensors_snapshot", lambda *_: None)
    seen: dict[str, Any] = {}
    forward = transformers.Tipsv2DptForDepthEstimation.forward

    def spy(self: Any, *args: Any, **kwargs: Any) -> Any:
        seen["outputs"] = forward(self, *args, **kwargs)
        return seen["outputs"]

    monkeypatch.setattr(transformers.Tipsv2DptForDepthEstimation, "forward", spy)
    request = a_request(content=png_of(40, 24))

    (answer,) = list(
        Tipsv2DepthEstimator(str(checkpoint), "main", device="cpu", precision=None).estimate_depth(
            request
        )
    )

    processor = transformers.Tipsv2DptImageProcessor.from_pretrained(str(checkpoint))
    (expected,) = processor.post_process_depth_estimation(seen["outputs"], target_sizes=[(24, 40)])
    assert (answer.depth.width, answer.depth.height) == (40, 24)
    got = torch.tensor(list(answer.depth.values)).reshape(24, 40)
    assert torch.allclose(got, expected["predicted_depth"].float(), atol=1e-5)
    assert answer.depth.valid_pixel_count == 40 * 24
    assert answer.depth.min_depth_m is not None and answer.depth.min_depth_m >= 0.001 - 1e-6
    assert answer.depth.max_depth_m is not None and answer.depth.max_depth_m <= 10.0 + 1e-5
    (conversion,) = answer.conversions
    assert conversion.kind is DepthLossKind.MODEL_RESAMPLED
    assert "16 by 16" in conversion.reason and "40 by 24" in conversion.reason
    assert answer.model_ref == f"{checkpoint}@main"


def test_a_rotated_photograph_is_answered_on_the_grid_the_asset_was_measured_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Orientation 6: a 32 x 24 file is a 24 x 32 asset."""
    require_local_inference()
    checkpoint = _tiny_checkpoint(tmp_path / "tipsv2")
    monkeypatch.setattr(tipsv2, "require_safetensors_snapshot", lambda *_: None)
    path = write_exif_rotated_image(tmp_path / "turned.jpg", size=(32, 24))

    (answer,) = list(
        Tipsv2DepthEstimator(str(checkpoint), "main", device="cpu", precision=None).estimate_depth(
            a_request(content=path.read_bytes())
        )
    )

    assert (answer.depth.width, answer.depth.height) == (24, 32)


def test_a_checkpoint_missing_a_weight_is_never_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    require_local_inference()
    from safetensors.torch import load_file, save_file

    checkpoint = _tiny_checkpoint(tmp_path / "tipsv2")
    weights = load_file(checkpoint / "model.safetensors")
    dropped = next(key for key in sorted(weights) if "head" in key)
    del weights[dropped]
    save_file(weights, checkpoint / "model.safetensors", metadata={"format": "pt"})
    monkeypatch.setattr(tipsv2, "require_safetensors_snapshot", lambda *_: None)

    with pytest.raises(InferenceConnectionNotRunnable, match="unloaded"):
        list(
            Tipsv2DepthEstimator(
                str(checkpoint), "main", device="cpu", precision=None
            ).estimate_depth(a_request(content=png_of(28, 28)))
        )


@pytest.mark.parametrize("bad", [float("nan"), 0.0])
def test_an_answer_that_is_not_a_positive_distance_is_never_attached(
    bad: float, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    require_local_inference()
    import transformers

    checkpoint = _tiny_checkpoint(tmp_path / "tipsv2")
    monkeypatch.setattr(tipsv2, "require_safetensors_snapshot", lambda *_: None)
    forward = transformers.Tipsv2DptForDepthEstimation.forward

    def spoiled(self: Any, *args: Any, **kwargs: Any) -> Any:
        outputs = forward(self, *args, **kwargs)
        outputs.predicted_depth[..., 0, 0] = bad
        return outputs

    monkeypatch.setattr(transformers.Tipsv2DptForDepthEstimation, "forward", spoiled)

    with pytest.raises(InferenceConnectionNotRunnable, match="not a positive number"):
        list(
            Tipsv2DepthEstimator(
                str(checkpoint), "main", device="cpu", precision=None
            ).estimate_depth(a_request(content=png_of(28, 28)))
        )


REAL_WEIGHTS_CACHE: Final = "VISIONSET_REAL_WEIGHTS_CACHE"
"""A Hub cache that already holds the pinned files, named to run the real weights."""


def test_the_pinned_weights_answer_plausible_metres_where_they_are_cached(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Opt-in: every test has an empty Hub cache of its own, and nothing here downloads."""
    require_local_inference()
    cache = os.environ.get(REAL_WEIGHTS_CACHE)
    if not cache:
        pytest.skip(f"set {REAL_WEIGHTS_CACHE} to a Hub cache holding {MODEL_ID}@{REVISION}")
    import huggingface_hub.constants

    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_CACHE", cache)
    assert missing_files(MODEL_ID, REVISION) == ()
    content = png_of(64, 48)

    (answer,) = list(
        Tipsv2DepthEstimator(MODEL_ID, REVISION, device="cpu", precision=None).estimate_depth(
            a_request(content=content)
        )
    )

    depth = answer.depth
    assert (depth.width, depth.height, depth.valid_pixel_count) == (64, 48, 64 * 48)
    assert depth.min_depth_m is not None and depth.max_depth_m is not None
    assert 0.001 <= depth.min_depth_m < depth.max_depth_m <= 10.0
    assert all(math.isfinite(value) for value in depth.values)
    # Measured on 2026-12-10 (CPU, fp32): a random or misloaded head answers inside the
    # same bins, so only the recorded value tells the published weights apart.
    assert statistics.fmean(depth.values) == pytest.approx(1.5666, abs=0.02)
