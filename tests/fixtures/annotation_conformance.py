"""One schema and one set of shapes for every 2D geometry, written once as wire documents.

The SDK conformance suite and the REST one must put the *same* payload through two
doors and compare the refusals, so the payloads live here rather than being
restated in either. Everything is sized for a 32 by 24 image, which is what
`write_image` makes by default.
"""

from __future__ import annotations

import copy
from typing import Any, Final

from visionset.kernel.domain import encode_counts

FRAME_WIDTH: Final = 32
FRAME_HEIGHT: Final = 24

#: Every class takes one required select, so a missing attribute is possible on each geometry.
TIER: Final[dict[str, Any]] = {
    "name": "tier",
    "kind": "select",
    "options": ["a", "b"],
    "required": True,
}
FACE_SPEC: Final[dict[str, Any]] = {
    "names": ["left_eye", "right_eye", "nose"],
    "skeleton": [[0, 2], [1, 2]],
}


def _class(name: str, geometry: str, **extra: Any) -> dict[str, Any]:
    return {"name": name, "geometries": [geometry], "attributes": [TIER], **extra}


CLASSES: Final[list[dict[str, Any]]] = [
    _class("tag", "classification_tag"),
    _class("sign", "bbox"),
    _class("plate", "obb"),
    _class("lane", "polygon"),
    _class("road", "mask"),
    _class("face", "keypoints", keypoints=FACE_SPEC),
    _class("centerline", "polyline"),
]

SHAPES: Final[dict[str, dict[str, Any]]] = {
    "tag": {"type": "classification_tag"},
    "sign": {"type": "bbox", "x": 2.0, "y": 3.0, "width": 10.0, "height": 8.0},
    "plate": {
        "type": "obb",
        "cx": 16.0,
        "cy": 12.0,
        "width": 12.0,
        "height": 6.0,
        "angle": 0.3,
    },
    "lane": {"type": "polygon", "points": [[2.0, 2.0], [20.0, 2.0], [10.0, 15.0]]},
    "road": {"type": "mask", "size": [FRAME_HEIGHT, FRAME_WIDTH], "counts": ""},
    "face": {"type": "keypoints", "points": [[4.0, 5.0], [9.0, 5.0], [6.5, 9.0]]},
    "centerline": {"type": "polyline", "points": [[1.0, 20.0], [12.0, 14.0], [30.0, 10.0]]},
}

SPATIAL: Final = [name for name in SHAPES if name != "tag"]


def mask_counts(*, height: int = FRAME_HEIGHT, width: int = FRAME_WIDTH) -> str:
    """A mask whose first column is lit, in the one encoding the kernel stores."""
    return encode_counts([0, height, height * width - height])


def shape(label_class: str) -> dict[str, Any]:
    """A fresh, valid geometry document for ``label_class``."""
    document = copy.deepcopy(SHAPES[label_class])
    if label_class == "road":
        document["counts"] = mask_counts()
    return document


def payload(
    asset_id: str,
    label_class: str,
    *,
    geometry: dict[str, Any] | None = None,
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A valid annotation of ``label_class`` unless told otherwise."""
    return {
        "asset_id": asset_id,
        "label_class": label_class,
        "geometry": shape(label_class) if geometry is None else geometry,
        "attributes": {"tier": "a"} if attributes is None else attributes,
        "provenance": "human",
    }


def moved(geometry: dict[str, Any], dx: float, dy: float) -> dict[str, Any]:
    """The same shape translated, which is how one is put wholly outside the frame."""
    out = copy.deepcopy(geometry)
    if "x" in out:
        out["x"] += dx
        out["y"] += dy
    if "cx" in out:
        out["cx"] += dx
        out["cy"] += dy
    if "points" in out:
        out["points"] = [[x + dx, y + dy] for x, y in out["points"]]
    return out


def _other(label_class: str) -> str:
    names = list(SHAPES)
    return names[(names.index(label_class) + 1) % len(names)]


VALIDATION: Final = "VALIDATION_ERROR"

#: ``(case id, label class, overrides for payload(), the code both doors answer)``.
#: One fault per case, so the code can only mean that fault.
REFUSALS: Final[list[tuple[str, str, dict[str, Any], str]]] = [
    *(
        (
            f"{name}-missing-required-attribute",
            name,
            {"attributes": {}},
            "MISSING_REQUIRED_ATTRIBUTE",
        )
        for name in SHAPES
    ),
    *(
        (
            f"{name}-attribute-outside-its-options",
            name,
            {"attributes": {"tier": "z"}},
            "INVALID_ATTRIBUTE_VALUE",
        )
        for name in SHAPES
    ),
    *(
        (
            f"{name}-undeclared-attribute",
            name,
            {"attributes": {"tier": "a", "colour": "red"}},
            "UNKNOWN_ATTRIBUTE",
        )
        for name in SHAPES
    ),
    *(
        (
            f"{name}-carrying-the-geometry-of-{_other(name)}",
            name,
            {"geometry": shape(_other(name))},
            "DISALLOWED_GEOMETRY",
        )
        for name in SHAPES
    ),
    *(
        (
            f"{name}-shape-under-a-class-the-schema-lacks",
            "unicorn",
            {"geometry": shape(name)},
            "LABEL_CLASS_NOT_IN_SCHEMA",
        )
        for name in SHAPES
    ),
    *(
        (
            f"{name}-wholly-outside-the-frame",
            name,
            {"geometry": moved(shape(name), 1000.0, 1000.0)},
            "ANNOTATION_GEOMETRY_OUT_OF_BOUNDS",
        )
        for name in SPATIAL
        if name != "road"
    ),
    (
        "mask-sized-for-another-frame",
        "road",
        {
            "geometry": {
                "type": "mask",
                "size": [10, 10],
                "counts": mask_counts(height=10, width=10),
            }
        },
        "ANNOTATION_GEOMETRY_OUT_OF_BOUNDS",
    ),
    (
        "keypoints-short-of-the-declared-spec",
        "face",
        {"geometry": {"type": "keypoints", "points": [[4.0, 5.0], [9.0, 5.0]]}},
        "KEYPOINT_COUNT_MISMATCH",
    ),
    (
        "polygon-with-no-height",
        "lane",
        {"geometry": {"type": "polygon", "points": [[5.0, 5.0], [9.0, 5.0], [20.0, 5.0]]}},
        "INVALID_ANNOTATION",
    ),
    (
        "polygon-with-no-width",
        "lane",
        {"geometry": {"type": "polygon", "points": [[5.0, 5.0], [5.0, 9.0], [5.0, 20.0]]}},
        "INVALID_ANNOTATION",
    ),
    (
        "box-that-only-touches-the-border",
        "sign",
        {"geometry": {"type": "bbox", "x": 32.0, "y": 3.0, "width": 4.0, "height": 8.0}},
        "ANNOTATION_GEOMETRY_OUT_OF_BOUNDS",
    ),
    (
        "zero-area-box",
        "sign",
        {"geometry": {"type": "bbox", "x": 2.0, "y": 3.0, "width": 0.0, "height": 8.0}},
        VALIDATION,
    ),
    (
        "negative-height-box",
        "sign",
        {"geometry": {"type": "bbox", "x": 2.0, "y": 3.0, "width": 4.0, "height": -1.0}},
        VALIDATION,
    ),
    (
        "two-point-polygon",
        "lane",
        {"geometry": {"type": "polygon", "points": [[2.0, 2.0], [20.0, 2.0]]}},
        VALIDATION,
    ),
    (
        "one-point-polyline",
        "centerline",
        {"geometry": {"type": "polyline", "points": [[2.0, 2.0]]}},
        VALIDATION,
    ),
    (
        "polyline-of-one-repeated-point",
        "centerline",
        {"geometry": {"type": "polyline", "points": [[2.0, 2.0], [2.0, 2.0]]}},
        VALIDATION,
    ),
    (
        "zero-width-rotated-box",
        "plate",
        {
            "geometry": {
                "type": "obb",
                "cx": 16.0,
                "cy": 12.0,
                "width": 0.0,
                "height": 6.0,
                "angle": 0.3,
            }
        },
        VALIDATION,
    ),
    (
        "keypoints-with-no-points",
        "face",
        {"geometry": {"type": "keypoints", "points": []}},
        VALIDATION,
    ),
    *(
        (
            f"keypoints-visibility-{fault}",
            "face",
            {"geometry": {**SHAPES["face"], "visibility": visibility}},
            VALIDATION,
        )
        for fault, visibility in (
            ("outside-the-three-states", [2, 1, 3]),
            ("a-boolean", [2, 1, True]),
            ("short-of-the-points", [2, 1]),
            ("explicitly-null", None),
        )
    ),
    (
        "polyline-visibility-short-of-the-points",
        "centerline",
        {"geometry": {**SHAPES["centerline"], "visibility": [2, 1]}},
        VALIDATION,
    ),
    (
        "tag-carrying-a-coordinate",
        "tag",
        {"geometry": {"type": "classification_tag", "x": 1.0}},
        VALIDATION,
    ),
    (
        "mask-with-malformed-counts",
        "road",
        {"geometry": {"type": "mask", "size": [FRAME_HEIGHT, FRAME_WIDTH], "counts": "Q"}},
        VALIDATION,
    ),
]
