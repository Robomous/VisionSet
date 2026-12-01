# usage: from visionset.kernel.domain import DEFAULT_EXPORT_BUDGET, ExportBudget
"""How large an export that runs a recipe may be, checked before anything is written."""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_EXPORT_MAX_FILES: Final = 100_000
"""Image files one recipe export may hand its format: bases and variants together."""

DEFAULT_EXPORT_MAX_BYTES: Final = 64 * 1024**3
"""The estimated size of one recipe export, 64 GiB."""


class ExportBudget(BaseModel):
    """The most one export that runs a recipe may write.

    A recipe is where an export multiplies: each train image is written again
    for every variant, ``variants_per_asset`` at most eight times. An export
    without a recipe writes what the release holds and is not held to this.
    ``max_files`` is compared with the number of distinct files the export hands
    its format, an upper bound because a format may leave an image out;
    ``max_bytes`` with an estimate over the same files from the source blobs'
    sizes. A blob whose size is unknown adds nothing to it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_files: int = Field(default=DEFAULT_EXPORT_MAX_FILES, ge=1)
    max_bytes: int = Field(default=DEFAULT_EXPORT_MAX_BYTES, ge=1)


DEFAULT_EXPORT_BUDGET: Final = ExportBudget()
