"""A scripted detector and pose estimator standing in for the resident pool on a surface."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from tests.fixtures.pose import COCO_NAMES, PERSON
from tests.inference.test_pose_pipeline import PosePool

from visionset.kernel.domain import BboxGeometry, PredictedRegion

PERSON_BOX = (
    PredictedRegion(
        label="person",
        confidence=0.9,
        geometry=BboxGeometry(x=1.0, y=1.0, width=8.0, height=8.0),
    ),
)


class Detector:
    def __init__(self, identifier: str) -> None:
        self.id = UUID(identifier)


def install_pose_pool(monkeypatch: pytest.MonkeyPatch, detector_id: str) -> PosePool:
    """Serve the detector connection ``detector_id`` and any other connection as a pose model."""
    pool = PosePool(Detector(detector_id), regions=PERSON_BOX)  # type: ignore[arg-type]
    monkeypatch.setattr("visionset.inference.pose_pipeline.resident", lambda: pool)
    return pool


def person_class() -> dict[str, Any]:
    return PERSON.model_dump(mode="json", exclude_none=True)


def reordered_person() -> dict[str, Any]:
    names = [COCO_NAMES[1], COCO_NAMES[0], *COCO_NAMES[2:]]
    return {"name": "person", "geometries": ["keypoints"], "keypoints": {"names": names}}
