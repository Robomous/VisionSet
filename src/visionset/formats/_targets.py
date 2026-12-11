# usage: from visionset.formats._targets import depth_target, self_target, ultralytics_target
"""The one-target declaration every non-YOLO exporter shares, and the Ultralytics one.

An exporter that is not a trainer's format still declares exactly one target,
named after itself, family ``other``, with no trainer tasks — so a surface
renders one control for every export rather than a target select beside a
format select. Spelled once here for the same reason ``_layout`` exists:
the day two spellings of the rule disagree, the catalog and the format list
stop describing the same thing.

Private to :mod:`visionset.formats`, like ``_layout``: importable, but not part
of the ``Exporter`` contract.
"""

from __future__ import annotations

from typing import Final

from visionset.kernel.domain import (
    ExportTarget,
    GeometryType,
    PreprocessingHints,
    ResizeStrategy,
    TargetFamily,
    Task,
)

#: What an Ultralytics trainer expects, whichever dialect writes for it.
ULTRALYTICS_HINTS: Final = PreprocessingHints(
    recommended_size=(640, 640),
    recommended_strategy=ResizeStrategy.LETTERBOX,
    trainer_resizes=True,
    augmentation_common=True,
)


def ultralytics_target(
    name: str,
    label: str,
    tasks: frozenset[Task],
    geometries: frozenset[GeometryType],
    *,
    depth: bool = False,
) -> ExportTarget:
    """One Ultralytics YOLO model, with the tasks its export is written for."""
    return ExportTarget(
        name=name,
        label=label,
        family=TargetFamily.ULTRALYTICS_YOLO,
        tasks=tasks,
        supported_geometries=geometries,
        carries_depth=depth,
        hints=ULTRALYTICS_HINTS,
    )


def self_target(
    format_name: str, geometries: frozenset[GeometryType], *, carries_depth: bool = False
) -> frozenset[ExportTarget]:
    """The whole ``targets`` declaration for a format that is its own target."""
    return frozenset(
        {
            ExportTarget(
                name=format_name,
                label=format_name,
                family=TargetFamily.OTHER,
                tasks=frozenset(),
                supported_geometries=geometries,
                carries_depth=carries_depth,
                hints=PreprocessingHints(
                    recommended_size=None,
                    recommended_strategy=None,
                    trainer_resizes=True,
                    augmentation_common=False,
                ),
            )
        }
    )


def depth_target(format_name: str) -> frozenset[ExportTarget]:
    """The ``targets`` of a format writing depth maps and no geometry."""
    return self_target(format_name, frozenset(), carries_depth=True)
