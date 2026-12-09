"""What a pre-label run wrote, by class: counts and the model's own confidence.

Collected at the persistence boundary of :func:`execute_pre_label`, so every
figure describes annotations a run actually committed. Confidence is whatever
the model reported; it is not a calibrated probability.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from pydantic import JsonValue

from visionset.kernel.domain import Annotation


@dataclass(frozen=True, slots=True)
class ConfidenceSummary:
    """Min, max and sum over the written annotations that carry a confidence."""

    known: int = 0
    unknown: int = 0
    minimum: float | None = None
    maximum: float | None = None
    total: float = 0.0

    @property
    def mean(self) -> float | None:
        return self.total / self.known if self.known else None

    def plus(self, other: ConfidenceSummary) -> ConfidenceSummary:
        lows = [v for v in (self.minimum, other.minimum) if v is not None]
        highs = [v for v in (self.maximum, other.maximum) if v is not None]
        return ConfidenceSummary(
            self.known + other.known,
            self.unknown + other.unknown,
            min(lows) if lows else None,
            max(highs) if highs else None,
            self.total + other.total,
        )

    def to_json(self) -> dict[str, JsonValue]:
        return {
            "known": self.known,
            "unknown": self.unknown,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "mean": None if self.mean is None else round(self.mean, 6),
            "total": self.total,
        }

    @staticmethod
    def of(raw: object) -> ConfidenceSummary:
        if not isinstance(raw, Mapping):
            return ConfidenceSummary()
        return ConfidenceSummary(
            _int(raw.get("known")),
            _int(raw.get("unknown")),
            _float(raw.get("minimum")),
            _float(raw.get("maximum")),
            _float(raw.get("total")) or 0.0,
        )


@dataclass(frozen=True, slots=True)
class ClassStatistics:
    """One class's committed annotations, by geometry, with their confidence."""

    label_class: str
    annotations: int
    geometries: tuple[tuple[str, int], ...] = ()
    confidence: ConfidenceSummary = field(default_factory=ConfidenceSummary)


@dataclass(frozen=True, slots=True)
class PreLabelStatistics:
    """Per-class breakdown of one run; ``annotations`` equals the run's written total."""

    classes: tuple[ClassStatistics, ...] = ()

    @property
    def annotations(self) -> int:
        return sum(entry.annotations for entry in self.classes)

    @property
    def confidence(self) -> ConfidenceSummary:
        total = ConfidenceSummary()
        for entry in self.classes:
            total = total.plus(entry.confidence)
        return total

    def to_json(self) -> dict[str, JsonValue]:
        return {
            "classes": [
                {
                    "label_class": entry.label_class,
                    "annotations": entry.annotations,
                    "geometries": dict(entry.geometries),
                    "confidence": entry.confidence.to_json(),
                }
                for entry in self.classes
            ]
        }

    @staticmethod
    def of(raw: object) -> PreLabelStatistics | None:
        """Read :meth:`to_json` back; ``None`` for a row that recorded none."""
        if not isinstance(raw, Mapping):
            return None
        entries = raw.get("classes")
        if not isinstance(entries, list):
            return None
        classes: list[ClassStatistics] = []
        for entry in entries:
            if not isinstance(entry, Mapping) or not isinstance(entry.get("label_class"), str):
                continue
            geometries = entry.get("geometries")
            classes.append(
                ClassStatistics(
                    str(entry["label_class"]),
                    _int(entry.get("annotations")),
                    tuple(
                        sorted(
                            (str(k), _int(v))
                            for k, v in (
                                geometries.items() if isinstance(geometries, Mapping) else ()
                            )
                        )
                    ),
                    ConfidenceSummary.of(entry.get("confidence")),
                )
            )
        return PreLabelStatistics(tuple(classes))

    @staticmethod
    def merge(parts: Iterable[PreLabelStatistics]) -> PreLabelStatistics:
        """Sum by class name, from counts and sums rather than from per-part means."""
        counts: dict[str, int] = {}
        shapes: dict[str, dict[str, int]] = {}
        confidences: dict[str, ConfidenceSummary] = {}
        for part in parts:
            for entry in part.classes:
                name = entry.label_class
                counts[name] = counts.get(name, 0) + entry.annotations
                bucket = shapes.setdefault(name, {})
                for geometry, count in entry.geometries:
                    bucket[geometry] = bucket.get(geometry, 0) + count
                confidences[name] = confidences.get(name, ConfidenceSummary()).plus(
                    entry.confidence
                )
        return PreLabelStatistics(
            tuple(
                ClassStatistics(
                    name, counts[name], tuple(sorted(shapes[name].items())), confidences[name]
                )
                for name in sorted(counts)
            )
        )


class StatisticsTally:
    """Accumulates committed annotations; memory is bounded by classes, not annotations."""

    __slots__ = ("_confidence", "_counts", "_geometries")

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._geometries: dict[str, dict[str, int]] = {}
        self._confidence: dict[str, ConfidenceSummary] = {}

    def add(self, annotations: Iterable[Annotation]) -> None:
        for annotation in annotations:
            name = annotation.label_class
            self._counts[name] = self._counts.get(name, 0) + 1
            bucket = self._geometries.setdefault(name, {})
            kind = str(annotation.geometry.type)
            bucket[kind] = bucket.get(kind, 0) + 1
            value = annotation.confidence
            self._confidence[name] = self._confidence.get(name, ConfidenceSummary()).plus(
                ConfidenceSummary(unknown=1)
                if value is None
                else ConfidenceSummary(1, 0, value, value, value)
            )

    def result(self) -> PreLabelStatistics:
        return PreLabelStatistics(
            tuple(
                ClassStatistics(
                    name,
                    self._counts[name],
                    tuple(sorted(self._geometries[name].items())),
                    self._confidence[name],
                )
                for name in sorted(self._counts)
            )
        )


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _float(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
