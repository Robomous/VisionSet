"""Box and click-to-box prompts on the curated SAM checkpoints' pinned weights.

The manifests offer ``segment: box_suggest`` and ``detect: point_suggest`` because
these were run on real weights. The offline half holds each manifest to exactly the
questions verified here; the opt-in half reruns that verification where a Hub cache
already holds the pinned files.
"""

from __future__ import annotations

import importlib.util
import io
import os
from pathlib import Path
from typing import Any, Final
from uuid import uuid4

import pytest
from tests.fixtures.local_inference import require_local_inference
from tests.inference.test_curated_admission import backend_manifests

from visionset.inference.masks import shapes_from
from visionset.inference.sam_provider import CURATED, SamProvider
from visionset.kernel.domain import (
    BboxGeometry,
    BoxPrompt,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    PointPrompt,
    PredictionRequest,
    PredictionTarget,
    Task,
)
from visionset.kernel.domain.offers import OfferKey

REPO: Final = Path(__file__).resolve().parents[2]
FIXTURE: Final = REPO / "scripts" / "browser_models" / "efficientsam" / "fixture.py"
REAL_WEIGHTS_CACHE: Final = "VISIONSET_REAL_WEIGHTS_CACHE"

VERIFIED: Final[frozenset[OfferKey]] = frozenset(
    {
        (Task.SEGMENT, ModelCapability.POINT_SUGGEST),
        (Task.SEGMENT, ModelCapability.BOX_SUGGEST),
        (Task.DETECT, ModelCapability.POINT_SUGGEST),
    }
)
CHECKPOINTS: Final = [entry for entry in CURATED if entry.model_id != "facebook/sam3"]

MASK_IOU_FLOOR: Final = 0.95
"""Measured 0.992 to 1.000. A mask that only filled its box would score 0.77 on the circle."""
BOX_IOU_FLOOR: Final = 0.95
"""Measured 0.978 to 1.000 for the box around a click's mask against the region's extent."""


def test_the_verified_checkpoints_are_the_five_admitted_sam_entries() -> None:
    assert sorted(entry.model_id for entry in CHECKPOINTS) == [
        "Zigeng/SlimSAM-uniform-77",
        "facebook/sam2.1-hiera-base-plus",
        "facebook/sam2.1-hiera-large",
        "facebook/sam2.1-hiera-small",
        "facebook/sam2.1-hiera-tiny",
    ]


@pytest.mark.parametrize("entry", CHECKPOINTS, ids=lambda entry: entry.model_id)
def test_a_manifest_offers_exactly_what_was_verified_on_its_weights(entry: Any) -> None:
    manifest = backend_manifests()[(entry.model_id, entry.model_revision)]
    assert {(offer.task, offer.prompt) for offer in manifest.offers} == VERIFIED


# --- real weights, opt-in -------------------------------------------------------------------


def _fixture() -> Any:
    spec = importlib.util.spec_from_file_location("efficientsam_fixture", FIXTURE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _images() -> list[tuple[str, Any, dict[str, Any]]]:
    import numpy as np

    f = _fixture()
    pixels = f.reference_image()
    yy, xx = np.mgrid[0 : f.HEIGHT, 0 : f.WIDTH]
    circle = (xx - f.CIRCLE_CENTER_X) ** 2 + (yy - f.CIRCLE_CENTER_Y) ** 2 <= f.CIRCLE_RADIUS**2
    rect = (xx >= f.RECT_X0) & (xx < f.RECT_X1) & (yy >= f.RECT_Y0) & (yy < f.RECT_Y1)
    portrait = np.ascontiguousarray(pixels.transpose(1, 0, 2))
    return [
        ("landscape", pixels, {"rectangle": rect, "circle": circle}),
        ("portrait", portrait, {"rectangle": rect.T, "circle": circle.T}),
    ]


def _extent(region: Any) -> tuple[float, float, float, float]:
    import numpy as np

    ys, xs = np.nonzero(region)
    return (
        float(xs.min()),
        float(ys.min()),
        float(xs.max() + 1 - xs.min()),
        float(ys.max() + 1 - ys.min()),
    )


def _filled(box: tuple[float, float, float, float], shape: tuple[int, int]) -> Any:
    import numpy as np

    x, y, width, height = (round(value) for value in box)
    out = np.zeros(shape, dtype=bool)
    out[y : y + height, x : x + width] = True
    return out


def _iou(a: Any, b: Any) -> float:
    import numpy as np

    union = int(np.logical_or(a, b).sum())
    return int(np.logical_and(a, b).sum()) / union if union else 0.0


def _raster(rows: Any, shape: tuple[int, int]) -> Any:
    import numpy as np

    if not rows:
        return np.zeros(shape, dtype=bool)
    return np.stack([np.frombuffer(bytes(row), dtype=np.uint8) for row in rows]).astype(bool)


def _png(pixels: Any) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.mark.parametrize("device", ["cpu", "cuda"])
@pytest.mark.parametrize("entry", CHECKPOINTS, ids=lambda entry: entry.model_id)
def test_the_pinned_weights_answer_boxes_and_clicks_where_they_are_cached(
    entry: Any, device: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Opt-in: every test has an empty Hub cache of its own, and nothing here downloads."""
    require_local_inference()
    cache = os.environ.get(REAL_WEIGHTS_CACHE)
    if not cache:
        pytest.skip(
            f"set {REAL_WEIGHTS_CACHE} to a Hub cache holding {entry.model_id}@"
            f"{entry.model_revision}"
        )
    import huggingface_hub.constants
    import torch

    if device == "cuda" and not torch.cuda.is_available():
        pytest.skip("no CUDA device on this machine")
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_CACHE", cache)
    connection = InferenceConnection.model_validate(
        {
            "name": "local",
            "connection_type": ConnectionType.LOCAL,
            "model_id": entry.model_id,
            "model_revision": entry.model_revision,
            "device": device,
            "precision": "fp32",
        }
    )
    runner = SamProvider().build(connection, family=entry.family, workspace_root=Path(cache))

    for name, pixels, regions in _images():
        shape = pixels.shape[:2]
        target = PredictionTarget(asset_id=uuid4(), content=_png(pixels), media_type="image/png")
        order = list(regions)
        boxes = BoxPrompt(boxes=tuple(_extent(regions[one]) for one in order))

        (boxed,) = list(runner.segment(PredictionRequest(targets=(target,), prompt=boxes)))

        assert len(boxed.segments) == len(order), name
        for region, segment in zip(order, boxed.segments, strict=True):
            mask = _raster(segment.mask, shape)
            assert mask.shape == shape, (name, region)
            assert _iou(mask, regions[region]) >= MASK_IOU_FLOOR, (name, region)

        for region in order:
            ys, xs = regions[region].nonzero()
            click = (float(xs.mean()), float(ys.mean()))
            (clicked,) = list(
                runner.segment(
                    PredictionRequest(targets=(target,), prompt=PointPrompt(positive=(click,)))
                )
            )
            assert clicked.segments, (name, region)
            (shaped,) = shapes_from(
                clicked.segments[0].mask, allowed=(GeometryType.BBOX,), at=(click,)
            )
            box = shaped.geometry
            assert isinstance(box, BboxGeometry)
            found = _filled((box.x, box.y, box.width, box.height), shape)
            truth = _filled(_extent(regions[region]), shape)
            assert _iou(found, truth) >= BOX_IOU_FLOOR, (name, region)
