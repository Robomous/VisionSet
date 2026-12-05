# usage: from tests.fixtures.pose import PERSON, PEOPLE, SIMULATED_MODEL_REF
"""Representative human-pose labels, SIMULATED: no model produced them and none is admitted.

The pose authoring tests, the format checks and ``tests/fixtures/wire_pose.json``
(written by ``scripts/export_wire_fixtures.py`` for the browser suites) all read
these values, so a frontend scenario and a kernel test describe the same people.

The class is COCO's 17-point person: names in COCO's order and COCO's skeleton,
zero-based. The people face the camera, so every ``left_*`` joint sits to the
**right** of its ``right_*`` twin in the picture; a writer that mirrored or
"corrected" left and right moves a coordinate a test can see.
"""

from __future__ import annotations

from typing import Final

from visionset.kernel.domain import (
    GeometryType,
    KeypointsGeometry,
    KeypointSpec,
    LabelClass,
    VertexVisibility,
)

V = VertexVisibility

#: The picture every pose fixture is drawn on, in pixels.
WIDTH, HEIGHT = 640, 480

COCO_NAMES: Final = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
)
#: COCO's own ``skeleton``, converted from its 1-based pairs and kept in its order.
COCO_SKELETON: Final = tuple(
    (first - 1, second - 1)
    for first, second in (
        (16, 14),
        (14, 12),
        (17, 15),
        (15, 13),
        (12, 13),
        (6, 12),
        (7, 13),
        (6, 7),
        (6, 8),
        (7, 9),
        (8, 10),
        (9, 11),
        (2, 3),
        (1, 2),
        (1, 3),
        (2, 4),
        (3, 5),
        (4, 6),
        (5, 7),
    )
)
PERSON_SPEC: Final = KeypointSpec(names=COCO_NAMES, skeleton=COCO_SKELETON)
PERSON: Final = LabelClass(
    name="person", geometries=(GeometryType.KEYPOINTS,), color="#e8590c", keypoints=PERSON_SPEC
)
#: A keypoints class with no spec: any count is accepted and nothing names a slot,
#: so an editor that needs named, ordered slots has to say it cannot place these.
LOOSE: Final = LabelClass(name="landmarks", geometries=(GeometryType.KEYPOINTS,))

#: What a simulated model's labels record. Not a real checkpoint, and never offered.
SIMULATED_MODEL_ID: Final = "simulated/pose-fixture"
SIMULATED_MODEL_REVISION: Final = "0"
SIMULATED_MODEL_REF: Final = f"{SIMULATED_MODEL_ID}@{SIMULATED_MODEL_REVISION}"


def _person(
    centre_x: float, top_y: float, states: dict[str, VertexVisibility] | None = None
) -> KeypointsGeometry:
    """A standing person facing the camera; joints not in ``states`` are visible."""
    offsets = {
        "nose": (0, 0),
        "left_eye": (6, -6),
        "right_eye": (-6, -6),
        "left_ear": (13, -2),
        "right_ear": (-13, -2),
        "left_shoulder": (28, 40),
        "right_shoulder": (-28, 40),
        "left_elbow": (36, 85),
        "right_elbow": (-36, 85),
        "left_wrist": (40, 125),
        "right_wrist": (-40, 125),
        "left_hip": (18, 140),
        "right_hip": (-18, 140),
        "left_knee": (20, 205),
        "right_knee": (-20, 205),
        "left_ankle": (21, 265),
        "right_ankle": (-21, 265),
    }
    states = states or {}
    points = [(centre_x + dx, top_y + dy) for dx, dy in (offsets[name] for name in COCO_NAMES)]
    return KeypointsGeometry(
        points=points, visibility=tuple(states.get(name, V.VISIBLE) for name in COCO_NAMES)
    )


#: Fully visible, drawn by a person.
COMPLETE: Final = _person(140.0, 90.0)
#: A model's person with an occluded arm and feet below the frame edge nobody judged.
INCOMPLETE: Final = _person(
    330.0,
    100.0,
    {
        "left_elbow": V.OCCLUDED,
        "left_wrist": V.OCCLUDED,
        "left_ankle": V.UNLABELED,
        "right_ankle": V.UNLABELED,
    },
)
#: A second model person, mostly unjudged: only the head and shoulders are labeled.
SPARSE: Final = _person(
    520.0,
    120.0,
    {name: V.UNLABELED for name in COCO_NAMES[7:]} | {"right_ear": V.OCCLUDED},
)
#: Every pose fixture's people, by role, in the order a fixture writes them.
PEOPLE: Final = {"complete": COMPLETE, "incomplete": INCOMPLETE, "sparse": SPARSE}
#: The two the simulated model proposes, with its score for each.
PROPOSED: Final = {"incomplete": 0.91, "sparse": 0.47}
