"""The row type every parity scenario is written in, and the surface sets they name."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Final

from tests.surfaces._world import World

ALL: Final = ("sdk", "rest", "cli", "mcp")
NO_CLI: Final = ("sdk", "rest", "mcp")
KERNEL_AND_HTTP: Final = ("sdk", "rest")
NO_MCP: Final = ("sdk", "rest", "cli")
NO_REST: Final = ("sdk", "cli", "mcp")
NO_SDK: Final = ("rest", "cli", "mcp")


@dataclass(frozen=True)
class Scenario:
    name: str
    stage: str
    verb: str
    arguments: dict[str, Any]
    surfaces: tuple[str, ...]
    refusal: str | None = None
    expected: dict[str, Any] = field(default_factory=dict)
    prepare: Callable[[World], None] | None = None
