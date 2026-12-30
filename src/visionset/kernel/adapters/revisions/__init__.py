"""The workspace schema's Alembic revisions, shipped as files beside this module.

``FORMATS`` is the one ``(revision id, format_version)`` table, in chain order. The
baseline maps to the format after the frozen legacy chain's last.
"""

from typing import Final

FORMATS: Final[tuple[tuple[str, int], ...]] = (
    ("ac4271da53b3", 41),
    ("508f68ab664a", 42),
    ("5e1b7c0d9a42", 43),
    ("9c3f5a27e6d1", 44),
    ("b7d20c4e81fa", 45),
    ("d41f6a0b93c7", 46),
    ("e63a18c5f2d4", 47),
    ("e8a2c5d7f014", 48),
    ("b4f7d92c60ae", 49),
    ("c9d2e61b7f35", 50),
)
