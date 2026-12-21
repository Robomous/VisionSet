"""The REST exchanges the editor's sequence hooks are replayed against (#1768).

The browser editor reaches sequence auto-labeling through the REST routes alone, so its leg of
the parity contract is: send exactly the request the REST scenario sends, and accept exactly
the document the application answers. ``build`` runs a subset of
``tests/surfaces/families/sequences.py``'s scenarios on the REST driver, records every request
and answer, and names ids the way the parity harness does. Clock readings are pinned rather
than dropped, because the editor's generated checks require them.

``frontend/ui-core/src/annotator/propagationWire.test.tsx`` drives the real hooks against the
committed file; ``tests/server/test_wire_fixtures.py`` keeps the file equal to what ``build``
answers now; ``_coverage_check.editor_sequence_violations`` holds each sequence row's editor
hook to a route this file replays.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Iterable, Mapping
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Final

from tests.server._jobs import InlineDispatcher
from tests.surfaces import _world as world_
from tests.surfaces._drivers import DRIVERS
from tests.surfaces._surfaces import _TIME, _UUID, Names, rest_client
from tests.surfaces.families.sequences import SCENARIOS

PINNED_TIME: Final = "2026-01-01T00:00:00Z"

EDITOR_SCENARIOS: Final = (
    "sequences-propose",
    "sequences-propose-seed-outside-the-job",
    "sequences-run-of-another-job",
    "sequences-cancel-queued",
    "sequences-review",
    "sequences-review-stale",
    "sequences-accept",
    "sequences-accept-stale",
    "sequences-accept-seed-deleted",
    "sequences-refresh-edited-seed",
    "sequences-refresh-seed-outside-the-job",
)

# The editor reads the run before it reviews or accepts; the REST scenario reads it in the kernel.
_READS_THE_RUN_FIRST: Final = {"sequence_review", "sequence_accept", "sequence_refresh"}


class _Recorder:
    def __init__(self, client: Any) -> None:
        self._client = client
        self.exchanges: list[dict[str, Any]] = []

    def _send(self, method: str, url: str, **options: Any) -> Any:
        response = getattr(self._client, method)(url, **options)
        self.exchanges.append(
            {
                "method": method.upper(),
                "path": url,
                "body": options.get("json"),
                "status": response.status_code,
                "response": response.json() if response.content else None,
            }
        )
        return response

    def get(self, url: str, **options: Any) -> Any:
        return self._send("get", url, **options)

    def post(self, url: str, **options: Any) -> Any:
        return self._send("post", url, **options)


def _named(value: Any, names: Names) -> Any:
    if isinstance(value, dict):
        return {k: _named(value[k], names) for k in sorted(value)}
    if isinstance(value, list):
        return [_named(item, names) for item in value]
    if isinstance(value, str):
        if _TIME.fullmatch(value):
            return PINNED_TIME
        return _UUID.sub(lambda m: names.label(m.group(0)), value)
    return value


def build() -> dict[str, Any]:
    by_name = {scenario.name: scenario for scenario in SCENARIOS}
    recorded = []
    for name in EDITOR_SCENARIOS:
        scenario = by_name[name]
        with tempfile.TemporaryDirectory() as scratch, ExitStack() as stack:
            world = world_.build(Path(scratch) / "ws", scenario.stage)
            assert scenario.prepare is not None
            scenario.prepare(world)
            recorder = _Recorder(stack.enter_context(rest_client(world, InlineDispatcher())))
            surface = DRIVERS["rest"](world, Path(scratch), recorder)
            if scenario.verb in _READS_THE_RUN_FIRST:
                job, run = world.named[scenario.arguments["job"]], world.named["run"]
                recorder.get(f"/jobs/{job}/sequence-proposals/{run}")
            getattr(surface, scenario.verb)(**scenario.arguments)
            recorded.append(
                {
                    "name": name,
                    "verb": scenario.verb,
                    "arguments": scenario.arguments,
                    "refusal": scenario.refusal,
                    "exchanges": _named(recorder.exchanges, surface.names),
                }
            )
    return {"scenarios": recorded}


def _template(pattern: str) -> re.Pattern[str]:
    return re.compile("^" + re.sub(r"\\\{[^/]+?\\\}", "[^/]+", re.escape(pattern)) + "$")


def route_of(method: str, path: str, routes: Iterable[tuple[str, str]]) -> tuple[str, str] | None:
    """The ``(METHOD, template)`` a concrete request is for, the most literal template first."""
    matches = [
        (verb, pattern)
        for verb, pattern in routes
        if verb == method and _template(pattern).match(path)
    ]
    return min(matches, key=lambda found: found[1].count("{"), default=None)


def replayed_routes(
    fixture: Mapping[str, Any], routes: Iterable[tuple[str, str]]
) -> frozenset[tuple[str, str]]:
    known = list(routes)
    found = (
        route_of(exchange["method"], exchange["path"], known)
        for scenario in fixture["scenarios"]
        for exchange in scenario["exchanges"]
    )
    return frozenset(route for route in found if route is not None)
