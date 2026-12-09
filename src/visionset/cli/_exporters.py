# usage: from visionset.cli._exporters import pick_format, pick_target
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

from visionset.formats import registry
from visionset.kernel.domain import ExportTarget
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
