"""How a schema class name is read as a prompt word, and which classes read the same."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Final

_SEPARATORS: Final = re.compile(r"[\s_-]+")


def normalized(name: str) -> str:
    """The spelling a schema class and a model category are compared in."""
    return _SEPARATORS.sub(" ", name.casefold()).strip()


def colliding_names(names: Iterable[str]) -> dict[str, tuple[str, ...]]:
    """Each name that reads the same as another, to the others it collides with.

    A name that normalizes to nothing reads as no prompt word and collides with
    nothing. The others are in the order the names were given.
    """
    groups: dict[str, list[str]] = {}
    for name in names:
        key = normalized(name)
        if key:
            groups.setdefault(key, []).append(name)
    return {
        name: tuple(other for other in group if other != name)
        for group in groups.values()
        if len(group) > 1
        for name in group
    }
