# usage: from visionset.kernel.domain import SourceOverlap
"""Which other sequence sources of a project share frames with one source.

Content deduplication and source identity are different facts. Identical bytes are
one asset per project, however many sources decoded them; each source keeps its own
``FrameOccurrence`` rows, so a second extraction of the same clip is a second source
that points at some of the first one's assets. Nothing here merges, moves or
removes anything: this is a read of what the occurrences already say.

Sharing frames is not the same claim as being the same clip. Two different videos
can hold a few identical frames, and two extractions of one clip can share none.
The language is therefore *shared frames* and *overlapping sources*, never
"duplicate video".

The counts are of **distinct assets** unless a field says occurrences, so a static
shot that decodes to one image at ten positions is one shared frame, not ten.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final
from uuid import UUID

OVERLAP_SOURCES_SHOWN: Final = 5
"""How many overlapping sources a report names; the rest are only counted."""


@dataclass(frozen=True)
class OverlappingSource:
    """One other sequence source of the project, and how many assets it shares."""

    source_id: UUID
    name: str
    shared_assets: int


@dataclass(frozen=True)
class SourceOverlapTally:
    """What the store counted for one source, before names and bounding.

    ``others`` is every other sequence source of the same project that holds at
    least one of this source's assets, as ``(source_id, shared_assets)``, most
    shared first and then in registration order.
    """

    occurrences: int
    distinct_assets: int
    already_in_project: int
    shared_assets: int
    others: tuple[tuple[UUID, int], ...]


@dataclass(frozen=True)
class SourceOverlap:
    """The shared-frame report of one sequence source.

    :attr:`occurrences` counts positions and :attr:`distinct_assets` counts the
    distinct images those positions decoded to; their difference is content the
    source repeats within itself, which is not overlap with anything.
    :attr:`already_in_project` counts the source's assets that an earlier source
    stored first — any kind, including still images — and
    :attr:`shared_assets` counts the ones that another *sequence* source also
    holds a position of. Only the latter can group sequence blocks at release time,
    and it is symmetric: an earlier source sees the same sharing once a later one
    commits.

    :attr:`sources` names at most ``OVERLAP_SOURCES_SHOWN`` of the
    :attr:`source_count` overlapping sources, most shared first, and is only ever
    read from the same project as the source.
    """

    occurrences: int
    distinct_assets: int
    already_in_project: int
    shared_assets: int
    source_count: int
    sources: tuple[OverlappingSource, ...]

    @property
    def repeated_within_source(self) -> int:
        """Positions beyond the first of an image the source decodes to more than once."""
        return self.occurrences - self.distinct_assets

    @property
    def overlaps(self) -> bool:
        """Whether any other sequence source of the project shares a frame."""
        return self.source_count > 0

    @property
    def shared_fraction(self) -> float:
        """Shared distinct assets over this source's distinct assets; ``0.0`` when empty."""
        return self.shared_assets / self.distinct_assets if self.distinct_assets else 0.0

    @property
    def omitted_sources(self) -> int:
        """Overlapping sources counted but not named."""
        return self.source_count - len(self.sources)


def overlap_notes(overlap: SourceOverlap | None) -> list[str]:
    """The human-readable lines for an overlap report; empty when nothing is shared.

    One line per named source plus a summary and a pointer, never one per frame.
    Surfaces that print prose use this so the wording is not re-derived.
    """
    if overlap is None or not overlap.overlaps:
        return []
    noun = "source" if overlap.source_count == 1 else "sources"
    lines = [
        f"Shared frames: {overlap.shared_assets} of this source's {overlap.distinct_assets}"
        f" distinct frame(s) ({overlap.shared_fraction:.0%}) also appear in"
        f" {overlap.source_count} other sequence {noun} of this project."
    ]
    lines.extend(
        f"  {source.name} ({source.source_id}): {source.shared_assets} shared"
        for source in overlap.sources
    )
    if overlap.omitted_sources:
        lines.append(f"  … and {overlap.omitted_sources} more")
    lines.append(
        "Identical frames are stored once, and a release split keeps sequence blocks that share"
        " one together, so the requested fractions may not be reachable."
        " Preview with `visionset release split-preview`."
    )
    return lines
