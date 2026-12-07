# usage: from visionset.inference import DFineProvider
"""A ``ModelProvider`` that runs D-FINE COCO detectors in this process.

**Closed set, boxes only.** A D-FINE COCO checkpoint answers in the 80 COCO
categories its head was trained on and in nothing else, so it is asked with a
:class:`~visionset.kernel.domain.ClassListPrompt` — the schema's class names —
and answers with boxes. Words, points and an empty prompt are refused before any
runtime is touched; a class list naming nothing the model knows is refused once
its vocabulary has been read. No segmentation, pose or oriented box is offered.

**The class mapping is RF-DETR's, unchanged.** A schema class matches a model
category when the two are equal after :func:`~visionset.inference.names.normalized`
(casefolded, ``_`` and ``-`` read as spaces, whitespace collapsed); a region comes
back under the class name as the schema spells it. The COCO checkpoints' head has
80 contiguous slots, ``0`` to ``79``, and no ``N/A`` slot.

**Post-processing is the upstream one.** D-FINE scores every query and category
pair with a sigmoid, takes the top pairs — as many as there are queries — and
reads each query's ``(cx, cy, w, h)`` box, normalised to the processed picture.
The processor squashes the picture to 640 by 640 without keeping its aspect, so
each axis is scaled back by the image's own side, then clamped, then the score
floor. No cross-box suppression. Categories nobody asked for are masked out of
the logits before the top pairs are taken. All of it is
:class:`~visionset.inference.rfdetr_provider.RfDetrDetector`'s, which this runner
inherits; only the architecture it loads and accepts differs.

Only COCO-only checkpoints are curated: the Objects365-derived ``obj365`` and
``obj2coco`` repositories are not commercially cleared by their maintainers.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Final

from visionset.inference import evidence
from visionset.inference.rfdetr_provider import RfDetrDetector
from visionset.inference.weights import HuggingFaceWeights
from visionset.kernel.domain import (
    CuratedModel,
    DownloadSize,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    ServedCapability,
    ServedFamily,
    Task,
    WeightsCache,
)
from visionset.kernel.errors import InferenceConnectionNotRunnable

D_FINE_FAMILY: Final = "d_fine"

DETECTION_ARCHITECTURE: Final = "DFineForObjectDetection"


def require_dfine_detection_checkpoint(config: Any, *, model_ref: str) -> None:
    """Refuse a checkpoint that is not D-FINE's detection architecture.

    Raises:
        InferenceConnectionNotRunnable: the config declares another architecture.
    """
    declared = tuple(getattr(config, "architectures", None) or ())
    if DETECTION_ARCHITECTURE not in declared:
        raise InferenceConnectionNotRunnable(
            f"{model_ref} declares {', '.join(declared) or 'no architecture'}; this "
            f"connection's family runs {DETECTION_ARCHITECTURE} checkpoints only, for boxes. "
            "Point the connection at a D-FINE detection checkpoint"
        )


class DFineDetector(RfDetrDetector):
    """Runs one D-FINE detection checkpoint here, in this process, on this machine."""

    _AUTO_CLASS = DETECTION_ARCHITECTURE

    @staticmethod
    def _require_architecture(config: Any, *, model_ref: str) -> None:
        require_dfine_detection_checkpoint(config, model_ref=model_ref)


D_FINE_FAMILIES: Final[Mapping[str, ServedFamily]] = {
    D_FINE_FAMILY: ServedFamily(
        offers=(
            ServedCapability(
                task=Task.DETECT,
                prompt=ModelCapability.CLASS_LIST,
                produces=frozenset({GeometryType.BBOX}),
            ),
        )
    ),
}
"""One family, one offer: detection from a class list, in boxes."""


def _curated(size: str, model_id: str, revision: str, hint: str) -> CuratedModel:
    return CuratedModel(
        model_id=model_id,
        model_revision=revision,
        family=D_FINE_FAMILY,
        hint=hint,
        evidence=evidence.d_fine(model_id, revision, size),
    )


CURATED: Final[tuple[CuratedModel, ...]] = (
    _curated(
        "Small",
        "ustc-community/dfine-small-coco",
        "f79e65b5fbb33ceb9d3ebba042955d7410c608f8",
        "small — 640 px input, COCO only, the fastest D-FINE here",
    ),
    _curated(
        "Medium",
        "ustc-community/dfine-medium-coco",
        "4ab9f5e466432f4fcf9a9a023da6aa5ecc9c9829",
        "medium — 640 px input, COCO only",
    ),
    _curated(
        "Large",
        "ustc-community/dfine-large-coco",
        "aa8f8211545e4cff5adf52ea512f9ac74a9824ec",
        "large — 640 px input, COCO only",
    ),
    _curated(
        "XLarge",
        "ustc-community/dfine-xlarge-coco",
        "ea4f6be7350bbe3c199ec6febc74168346cb5a68",
        "xlarge — 640 px input, COCO only, the most accurate D-FINE here",
    ),
)
"""The four COCO-only checkpoints published together, at their commits.

Not offered: every ``obj365`` and ``obj2coco`` repository, whose Objects365
lineage the upstream maintainers do not clear, and ``dfine-nano-coco``, published
later with a different processor file and not reviewed here. Another D-FINE
repository typed in as a connection is unreviewed, like any model this catalog
does not list.
"""


class DFineProvider:
    """The driver for D-FINE closed-set detectors on this machine."""

    provider_id: Final = "dfine"
    families: Final = D_FINE_FAMILIES
    curated: Final = CURATED

    def __init__(self) -> None:
        self._weights = HuggingFaceWeights()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> DFineDetector:
        assert connection.device is not None
        return DFineDetector(
            connection.model_id,
            connection.model_revision,
            device=connection.device,
            precision=connection.precision,
            connection_name=connection.name,
        )

    def price(self, model_id: str, model_revision: str) -> DownloadSize:
        return self._weights.price(model_id, model_revision)

    def family_of(self, connection: InferenceConnection) -> str:
        return self._weights.family_of(connection)

    def inventory(self, connection: InferenceConnection) -> WeightsCache:
        return self._weights.inventory(connection)

    def fetch(
        self,
        connection: InferenceConnection,
        *,
        on_bytes: Callable[[int], None] | None = None,
    ) -> Path:
        return self._weights.fetch(connection, on_bytes=on_bytes)
