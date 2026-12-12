"""The workspace schema's Alembic revisions, shipped as files beside this module.

``FORMATS`` is the one ``(revision id, format_version)`` table, in chain order. It is empty
until the baseline revision lands (#1861).
"""

from typing import Final

FORMATS: Final[tuple[tuple[str, int], ...]] = ()
