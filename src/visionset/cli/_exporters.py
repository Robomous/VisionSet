# usage: from visionset.cli._exporters import pick_format, pick_target, class_selection_of
"""Resolve ``--format`` and ``--target`` for a command, naming the other flag when it was the slip.

A format is a serialization (``ultralytics``); a target is a trainer that
resolves to one (``yolo26``). The two vocabularies are not aliases, so neither
resolver reinterprets a name: it refuses, and the refusal says which flag the
name belongs to. That sentence names flags, so it is built here in the delivery
layer and never in the registry or the kernel, which REST and MCP share.

The correction is derived from what is installed and only after the normal
resolution — installed format, then deprecated alias — has failed, so a valid
``--format`` is never second-guessed by a target of the same name.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated

import typer

from visionset.formats import registry
from visionset.kernel.domain import ClassSelection, ClassSelectionAccounting, ExportTarget
from visionset.kernel.errors import (
    ExportFormatNotFound,
    ExportTargetConflict,
    ExportTargetNotFound,
)
from visionset.kernel.ports import Exporter, resolve_target


def pick_format(installed: Mapping[str, Exporter], name: str) -> tuple[Exporter, str | None]:
    """:func:`registry.pick`, whose refusal also says when ``name`` is an installed target."""
    try:
        return registry.pick(installed, name)
    except ExportFormatNotFound as refusal:
        try:
            exporter, _ = resolve_target(installed, name)
        except (ExportTargetNotFound, ExportTargetConflict):
            raise refusal from None
        raise ExportFormatNotFound(
            f"{refusal} {name!r} is an export target, not a format. Use --target {name}. "
            f"It resolves to format {exporter.format_name!r}."
        ) from None


def pick_target(installed: Mapping[str, Exporter], name: str) -> tuple[Exporter, ExportTarget]:
    """:func:`resolve_target`, whose refusal also says when ``name`` is an installed format."""
    try:
        return resolve_target(installed, name)
    except ExportTargetNotFound as refusal:
        try:
            exporter, _ = registry.pick(installed, name)
        except ExportFormatNotFound:
            raise refusal from None
        raise ExportTargetNotFound(
            f"{refusal} {name!r} is an installed format, not a target. "
            f"Use --format {exporter.format_name}.",
            installed=refusal.installed,
        ) from None


def pick_addressed(
    installed: Mapping[str, Exporter], target: str | None, format_name: str | None
) -> tuple[Exporter, ExportTarget | None, str | None]:
    """The exporter a flag names, the target when that flag was ``--target``, and the alias used."""
    if target is not None:
        exporter, resolved = pick_target(installed, target)
        return exporter, resolved, None
    assert format_name is not None
    exporter, alias = pick_format(installed, format_name)
    return exporter, None, alias


IncludeClassOption = Annotated[
    list[str] | None,
    typer.Option(
        "--include-class",
        help="Export only this class of the release, by its frozen name. Repeatable.",
    ),
]

ExcludeClassOption = Annotated[
    list[str] | None,
    typer.Option(
        "--exclude-class",
        help="Leave this class of the release out, by its frozen name. Repeatable.",
    ),
]


def class_selection_of(
    include: list[str] | None, exclude: list[str] | None
) -> ClassSelection | None:
    """The selection the two flags ask for, or ``None`` when neither was given.

    Raises:
        InvalidClassSelection: both flags, or a blank name.
    """
    if not include and not exclude:
        return None
    return ClassSelection.of(include=include or (), exclude=exclude or ())


def selection_lines(selection: ClassSelectionAccounting) -> list[str]:
    """The class selection in sentences, kept apart from what a format loses."""
    exported = ", ".join(selection.exported_classes)
    lines = [
        f"Classes: {len(selection.exported_classes)} exported, "
        f"{len(selection.excluded_classes)} excluded by request "
        f"({selection.removed_annotations} annotation(s) on "
        f"{selection.affected_assets} asset(s)). Not a loss; needs no --allow-lossy.",
        f"Exported, in release order: {exported}.",
    ]
    if selection.excluded_classes:
        excluded = ", ".join(
            f"{one.name} ({one.annotations} on {one.assets} asset(s))"
            for one in selection.excluded_classes
        )
        lines.append(f"Excluded: {excluded}.")
    if selection.removed_tracks:
        lines.append(f"{selection.removed_tracks} track(s) of excluded classes were dropped.")
    return lines
