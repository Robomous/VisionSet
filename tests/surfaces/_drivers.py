"""The four drivers with every family's verbs mixed in."""

from __future__ import annotations

from typing import Final

from tests.surfaces._scenario import Scenario
from tests.surfaces._surfaces import Cli, Mcp, Rest, Sdk
from tests.surfaces.families import MODULES

DRIVERS: Final = {
    "sdk": type("Sdk", (Sdk, *(m.SdkVerbs for m in MODULES)), {}),
    "rest": type("Rest", (Rest, *(m.RestVerbs for m in MODULES)), {}),
    "cli": type("Cli", (Cli, *(m.CliVerbs for m in MODULES)), {}),
    "mcp": type("Mcp", (Mcp, *(m.McpVerbs for m in MODULES)), {}),
}

FAMILY_SCENARIOS: Final[tuple[Scenario, ...]] = tuple(s for m in MODULES for s in m.SCENARIOS)
