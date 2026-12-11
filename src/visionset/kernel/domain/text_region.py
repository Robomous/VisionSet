"""What a text region says, read off its attributes through its class's text designation.

A text region is an ordinary 2D annotation; its transcription, legibility and reading order
are attributes the class's ``text`` designation names (see ``TextSpec``). This module is the
one place those attributes are interpreted, so a surface, an exporter and a review queue never
disagree about what an empty string, an absent key and an unreadable region mean.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from visionset.kernel.domain.schema import AttributeValue, LabelClass


@dataclass(frozen=True, slots=True)
class TextReading:
    """One region's reading.

    ``transcription`` is ``None`` when the region has not been read, and ``""`` when it was
    read and says nothing: the two are different answers. ``legible`` is ``False`` for an
    unreadable region, ``True`` for one judged legible, and ``None`` when nobody said or the
    class cannot say it. Only a boolean legibility attribute is interpreted: a select names
    no option that means unreadable, so it reads as ``None`` and an unreadable region of such a
    class is not recognised here.
    """

    transcription: str | None
    legible: bool | None
    reading_order: float | None

    @property
    def unreadable(self) -> bool:
        return self.legible is False

    @property
    def needs_transcription(self) -> bool:
        """Whether the region still awaits a reading: unread, and not marked unreadable."""
        return self.transcription is None and not self.unreadable


def read_text_region(
    label_class: LabelClass, attributes: Mapping[str, AttributeValue]
) -> TextReading | None:
    """The reading of a region of ``label_class``, or ``None`` when the class designates no text."""
    spec = label_class.text
    if spec is None:
        return None
    transcription = attributes.get(spec.transcription)
    legibility = attributes.get(spec.legibility) if spec.legibility is not None else None
    order = attributes.get(spec.reading_order) if spec.reading_order is not None else None
    return TextReading(
        transcription=transcription if isinstance(transcription, str) else None,
        legible=legibility if isinstance(legibility, bool) else None,
        reading_order=float(order)
        if isinstance(order, int | float) and not isinstance(order, bool)
        else None,
    )
