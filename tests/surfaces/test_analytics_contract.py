"""Every surface publishes the analytics requests and answers the SDK defines, and refuses alike.

Defaults, vocabularies, bounds and answer fields are read from the SDK models, the live OpenAPI
document, the command tree and the MCP schemas. What a surface leaves out is in
`_coverage.ANALYTICS_UNPUBLISHED`, `ANALYTICS_ABSENT` and `ANALYTICS_REFUSALS`, each tied to a
sentence of the docs that `test_surface_coverage.py` checks.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call as mcp_call
from tests.server._jobs import InlineDispatcher
from tests.surfaces import _analytics_contract as contract
from tests.surfaces import _world as world_
from tests.surfaces._coverage import ANALYTICS_ABSENT, ANALYTICS_REFUSALS, ANALYTICS_UNPUBLISHED
from tests.surfaces._surfaces import rest_client
from tests.surfaces.families.analytics import relabel, seeded

from visionset.mcp._errors import RefusalBody
from visionset.server.main import create_app

QUERY = "query_dataset_analytics"
OCCURRENCES = "list_selection_occurrences"
#: What a surface said: its HTTP status, exit code or ``isError``, and the error code if any.
Said = tuple[int | bool, str | None]


@pytest.fixture(scope="module")
def requests() -> dict[str, dict[str, contract.Params]]:
    return contract.requests()


def test_every_surface_takes_what_the_sdk_takes(requests: Any) -> None:
    assert contract.request_violations(requests) == []


def test_every_surface_states_the_bounds_it_does_not_publish(requests: Any) -> None:
    assert contract.unsaid_bounds(requests) == []


def test_every_surface_answers_with_the_fields_of_the_sdk() -> None:
    assert contract.answer_violations(contract.answers()) == []


def test_every_analytics_operation_is_accounted_for() -> None:
    paths = create_app().openapi()["paths"]
    assert contract.unregistered(paths) == []

    paths["/analytics/new"] = {"get": {"operationId": "read_new", "tags": ["analytics"]}}
    assert contract.unregistered(paths) == ["undeclared analytics operation: read_new"]


@pytest.mark.parametrize(
    ("surface", "name", "change", "objection"),
    [
        ("cli", "bins", {"default": 10}, "cli 'bins' has default 10, not 20"),
        ("mcp", "limit", {"default": 50.0}, "mcp 'limit' has default 50.0, not 50"),
        ("rest", "bins", {"maximum": 65}, "rest 'bins' has maximum 65, not 64"),
        ("rest", "bins", {"maximum": None}, "rest 'bins' has maximum None, not 64"),
        ("mcp", "bins", {"maximum": 60}, "mcp 'bins' has maximum 60, not 64"),
        ("rest", "classes", {"max_items": 8}, "rest 'classes' has max_items 8, not 16"),
        (
            "cli",
            "mode",
            {"choices": frozenset({"read"})},
            "cli 'mode' has choices ['read'], not ['compute', 'read']",
        ),
        (
            "mcp",
            "metric",
            {"required": False},
            "mcp 'metric' is required on one and not on the other",
        ),
    ],
)
def test_a_surface_that_takes_something_else_fails(
    requests: Any, surface: str, name: str, change: dict[str, Any], objection: str
) -> None:
    drifted = copy.deepcopy(requests)
    drifted[QUERY][surface][name] = replace(drifted[QUERY][surface][name], **change)
    assert contract.request_violations(drifted) == [f"{QUERY}: {objection}"]


def test_a_parameter_one_surface_lacks_or_adds_fails(requests: Any) -> None:
    drifted = copy.deepcopy(requests)
    drifted[QUERY]["cli"]["sample"] = drifted[QUERY]["cli"].pop("cursor")
    assert contract.request_violations(drifted) == [
        f"{QUERY}: cli takes 'sample', which the SDK does not",
        f"{QUERY}: cli 'cursor' is missing",
    ]


def test_a_difference_needs_its_entry_and_an_entry_its_difference(requests: Any) -> None:
    kept = {k: v for k, v in ANALYTICS_UNPUBLISHED.items() if k != ("bins", "mcp", "maximum")}
    out = contract.request_violations(requests, unpublished=kept)
    assert f"{QUERY}: mcp 'bins' has maximum None, not 64" in out

    assert contract.request_violations(requests, absent={}) == [
        "compare_analytics: rest 'project' is missing"
    ]
    extra = {**ANALYTICS_ABSENT, (QUERY, "cursor", "cli", "absent"): "any"}
    assert contract.request_violations(requests, absent=extra) == [
        f"stale difference {(QUERY, 'cursor', 'cli', 'absent')}: the surfaces agree"
    ]


def test_a_help_text_with_another_bound_fails(requests: Any) -> None:
    drifted = copy.deepcopy(requests)
    bins = drifted[QUERY]["mcp"]["bins"]
    drifted[QUERY]["mcp"]["bins"] = replace(bins, description="Histogram bins: 2 to 32.")
    assert contract.unsaid_bounds(drifted) == [f"{QUERY}: mcp 'bins' does not say '2 to 64'"]


def test_an_answer_field_one_surface_drops_or_retypes_fails() -> None:
    found = contract.answers()
    del found[QUERY]["cli"]["coverage.stale"]
    found[QUERY]["mcp"]["unit"] = frozenset({"string"})
    assert contract.answer_violations(found) == [
        f"{QUERY}: cli publishes 'coverage.stale' as None, the SDK as ['integer']",
        f"{QUERY}: mcp publishes 'unit' as ['string'], the SDK as ['null', 'string']",
    ]


class _Doors:
    """The three doors with nothing normalized: what a client sees before it reads a body."""

    def __init__(self, world: world_.World, client: TestClient) -> None:
        self._world, self._client = world, client
        self.bodies: dict[str, Any] = {}

    def rest(self, operation: str, knobs: dict[str, Any], token: str = "") -> Said:
        if operation == OCCURRENCES:
            path = f"/analytics/selections/{token}/occurrences"
            response = self._client.get(path, params=knobs)
        else:
            body: dict[str, Any] = {}
            for name, value in knobs.items():
                nested = {
                    "classes": "filters",
                    "geometry_kinds": "filters",
                    "splits": "filters",
                    "min_relative_area": "geometry_thresholds",
                    "max_aspect_ratio": "geometry_thresholds",
                }.get(name)
                (body if nested is None else body.setdefault(nested, {}))[name] = value
            path = f"/datasets/{self._world.dataset_id}/analytics/query"
            response = self._client.post(path, json=body)
        self.bodies["rest"] = response.json()
        return response.status_code, self._code("rest")

    def cli(self, operation: str, knobs: dict[str, Any], token: str = "") -> Said:
        command = contract.OPERATIONS[operation][0]
        flags = contract.flags(command)
        argv = [token] if operation == OCCURRENCES else ["--project", world_.PROJECT]
        for name, value in knobs.items():
            values = value if isinstance(value, list) else [value]
            argv += [f"{flags[name]}={one}" for one in values]
        result = cli_run(self._world.root, *command.split(), *argv, "--json")
        self.bodies["cli"] = json.loads(result.stdout)
        return result.exit_code, self._code("cli")

    def mcp(self, operation: str, knobs: dict[str, Any], token: str = "") -> Said:
        named = {"token": token} if operation == OCCURRENCES else {"project": world_.PROJECT}
        result = mcp_call(contract.OPERATIONS[operation][1], **named, **knobs)
        self.bodies["mcp"] = result.structured_content
        return result.is_error, None if result.is_error else self._code("mcp")

    def _code(self, surface: str) -> str | None:
        body = self.bodies[surface]
        # REST's error body is the refusal itself; the CLI and MCP put it under `error`.
        found = body if surface == "rest" and "code" in body else body.get("error")
        return None if found is None else str(found["code"])

    def everywhere(self, operation: str, knobs: dict[str, Any], token: str = "") -> dict[str, Said]:
        return {
            surface: getattr(self, surface)(operation, knobs, token)
            for surface in ("rest", "cli", "mcp")
        }


@pytest.fixture()
def world(tmp_path: Path) -> world_.World:
    made = world_.build(tmp_path / "ws", "promoted")
    seeded(made)
    return made


@pytest.fixture()
def doors(world: world_.World, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Doors]:
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    with rest_client(world, InlineDispatcher()) as client:
        yield _Doors(world, client)


ANSWERED: dict[str, Said] = {"rest": (200, None), "cli": (0, None), "mcp": (False, None)}


def _refused(kind: str, surface: str) -> Said:
    return ANALYTICS_REFUSALS[kind][1][surface]


def _outside(param: contract.Param) -> Iterator[tuple[str, Any]]:
    """(the constraint broken, a value just outside it), for each constraint of a parameter."""
    listed = param.default == []
    if param.choices is not None:
        yield "choices", ["no-such-name"] if listed else "no-such-name"
    if param.minimum is not None:
        yield "minimum", param.minimum - 1
    if param.maximum is not None:
        yield "maximum", param.maximum + 1
    if param.max_items is not None:
        yield "max_items", [min(param.choices or {"sign"})] * (param.max_items + 1)


def _minted(doors: _Doors) -> str:
    assert doors.rest(QUERY, {"metric": "class_counts"}) == (200, None)
    token: str = doors.bodies["rest"]["selection"]["token"]
    return token


def test_a_value_outside_a_constraint_is_refused_as_the_registry_says(
    doors: _Doors, requests: Any
) -> None:
    token = _minted(doors)
    wrong: list[str] = []
    broken: set[tuple[str, str]] = set()
    for operation in (QUERY, OCCURRENCES):
        for name, param in requests[operation]["rest"].items():
            for aspect, value in _outside(param):
                broken.add((name, aspect))
                given = {"metric": "class_counts"} if operation == QUERY else {}
                for surface, said in doors.everywhere(
                    operation, {**given, name: value}, token
                ).items():
                    published = getattr(requests[operation][surface][name], aspect) is not None
                    wanted = _refused("published" if published else "judged", surface)
                    if said != wanted:
                        wrong.append(f"{operation} {name} {aspect}: {surface} {said}, not {wanted}")
    assert wrong == []
    assert broken >= {(name, aspect) for name, _, aspect in ANALYTICS_UNPUBLISHED}


def test_a_value_on_a_bound_is_answered_everywhere(doors: _Doors, requests: Any) -> None:
    token = _minted(doors)
    for operation in (QUERY, OCCURRENCES):
        for name, param in requests[operation]["rest"].items():
            for value in (param.minimum, param.maximum):
                if value is not None:
                    given = {"metric": "class_counts"} if operation == QUERY else {}
                    said = doors.everywhere(operation, {**given, name: value}, token)
                    assert said == ANSWERED, (operation, name, value)


def test_every_surface_tells_an_answer_a_refusal_and_a_bad_call_apart(
    world: world_.World, doors: _Doors
) -> None:
    """Exit 0, 1 and 2, and the three shapes of an MCP result, with REST's status beside each."""
    token = _minted(doors)

    assert doors.everywhere(QUERY, {"metric": "disagreement"}) == ANSWERED
    assert {body["status"] for body in doors.bodies.values()} == {"unavailable"}

    refused = doors.everywhere(OCCURRENCES, {}, "not-a-token")
    code = "ANALYTICS_TOKEN_INVALID"
    assert refused == {"rest": (422, code), "cli": (1, code), "mcp": (False, code)}
    assert doors.bodies["mcp"].keys() == {"error"}
    assert doors.bodies["mcp"]["error"].keys() == RefusalBody.__annotations__.keys()
    assert doors.bodies["cli"].keys() == {"error"}

    relabel(world)
    stale = "ANALYTICS_SELECTION_STALE"
    assert doors.everywhere(OCCURRENCES, {}, token) == {
        "rest": (409, stale),
        "cli": (1, stale),
        "mcp": (False, stale),
    }

    assert doors.everywhere(QUERY, {}) == {
        surface: _refused("published", surface) for surface in ANSWERED
    }
    assert doors.bodies["mcp"] is None
