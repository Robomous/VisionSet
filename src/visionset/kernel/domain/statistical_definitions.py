"""The arithmetic shared by the dataset metrics, as pure functions over numbers.

``docs/content/statistical-definitions.md`` is the authority for what each one means and for
the unit, population and denominator a metric gives it. ``None`` means unavailable and is never
a zero; the metric that asked says why. A value that is not a finite number is refused, so a
metric counts it as missing before it gets here.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections import Counter
from collections.abc import Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final, TypeVar

_K = TypeVar("_K", bound=Hashable)

ABSOLUTE_TOLERANCE: Final = 1e-12
"""How far two correct implementations may differ on a share, a divergence or a quantile of
values of order one."""

QUANTILE_PERCENTS: Final = (5, 25, 50, 75, 95)


def _finite(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"{value!r} is not a finite number")
    return value


def _support(value: float) -> float:
    if _finite(value) < 0:
        raise ValueError(f"a count or weight is not negative, and {value!r} is")
    return value


def quantile(values: Iterable[float], percent: int) -> float | None:
    """The ``percent``-th percentile by linear interpolation at ``(n - 1) * percent / 100``.

    ``percent`` is a whole number so that the position is exact. ``None`` for no values.
    """
    if isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= 100:
        raise ValueError(f"a percentile is a whole number from 0 to 100, not {percent!r}")
    ordered = sorted(_finite(value) for value in values)
    if not ordered:
        return None
    at, rest = divmod((len(ordered) - 1) * percent, 100)
    if rest == 0:
        return float(ordered[at])
    low, high = Fraction(ordered[at]), Fraction(ordered[at + 1])
    return float(low + (high - low) * Fraction(rest, 100))


def share(part: float, whole: float) -> float | None:
    """``part / whole``, or ``None`` when ``whole`` is zero."""
    if _support(part) > _support(whole):
        raise ValueError(f"a part of {part!r} is larger than its whole of {whole!r}")
    return part / whole if whole else None


def histogram_edges(values: Sequence[float], bins: int) -> tuple[float, ...]:
    """``bins`` equal-width bins' edges from the smallest value to the largest, both exact.

    All values equal span ``[v, v + 1]``. To compare two samples, pass the values of both.
    """
    if bins < 1:
        raise ValueError(f"a histogram has at least one bin, not {bins}")
    low, high = min(map(_finite, values)), max(values)
    if high == low:
        high = low + 1.0
    span = _finite(high - low)
    # Multiplying first is what every stored edge was computed by; it overflows only near the
    # largest float, where dividing first does not.
    scaled = (span * index / bins for index in range(bins))
    steps = (one if math.isfinite(one) else span / bins * i for i, one in enumerate(scaled))
    return (*(low + step for step in steps), high)


def bin_index(edges: Sequence[float], value: float) -> int:
    """The bin holding ``value``: ``[edge_i, edge_i+1)``, and the last bin closed above."""
    if not edges[0] <= _finite(value) <= edges[-1]:
        raise ValueError(f"{value!r} is outside the edges {edges[0]!r} to {edges[-1]!r}")
    return min(bisect_right(edges, value) - 1, len(edges) - 2)


def histogram(edges: Sequence[float], values: Iterable[float]) -> tuple[int, ...]:
    """How many of ``values`` fall in each bin of ``edges``."""
    counts = [0] * (len(edges) - 1)
    for value in values:
        counts[bin_index(edges, value)] += 1
    return tuple(counts)


def jensen_shannon(left: Mapping[_K, float], right: Mapping[_K, float]) -> float | None:
    """The Jensen-Shannon divergence of two supports in bits, 0 to 1.

    Each side is divided by its own total and a key absent from one side is a zero there.
    ``None`` when either side totals zero.
    """
    left_total = math.fsum(map(_support, left.values()))
    right_total = math.fsum(map(_support, right.values()))
    if not left_total or not right_total:
        return None
    terms: list[float] = []
    for key in left.keys() | right.keys():
        p = left.get(key, 0) / left_total
        q = right.get(key, 0) / right_total
        terms.extend(one * math.log2(2 * one / (p + q)) for one in (p, q) if one > 0)
    # Mathematically within [0, 1]: this only removes rounding error.
    return min(max(math.fsum(terms) / 2, 0.0), 1.0)


@dataclass(frozen=True)
class ImbalanceRatio:
    #: Largest support over smallest; ``None`` when a declared class has none.
    ratio: float | None
    #: The declared classes with no support, sorted.
    absent: tuple[str, ...]
    #: The same over the classes that have support; ``None`` when none has.
    present_ratio: float | None


def imbalance_ratio(support: Mapping[str, float]) -> ImbalanceRatio:
    """How uneven ``support`` is, which names every declared class, absent ones at zero."""
    present = [value for value in map(_support, support.values()) if value]
    absent = tuple(sorted(name for name, value in support.items() if not value))
    present_ratio = _finite(max(present) / min(present)) if present else None
    return ImbalanceRatio(
        ratio=None if absent else present_ratio, absent=absent, present_ratio=present_ratio
    )


def sequence_weights(sequences: Sequence[Hashable | None]) -> tuple[float, ...]:
    """One weight per observation, so that every sequence totals 1.

    ``sequences`` names each observation's sequence, ``None`` for an asset in no sequence. An
    asset seen more than once is given once per occurrence.
    """
    sizes = Counter(sequences)
    return tuple(1.0 if one is None else 1 / sizes[one] for one in sequences)
