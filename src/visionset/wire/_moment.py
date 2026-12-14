# usage: from visionset.wire._moment import moment
"""A timestamp the way pydantic writes one, shared because the parity gate compares."""

from __future__ import annotations

from datetime import UTC, datetime


def moment(when: datetime) -> str:
    """Microseconds kept, and ``Z`` for UTC."""
    return when.astimezone(UTC).isoformat().replace("+00:00", "Z")
