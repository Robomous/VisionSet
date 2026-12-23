"""The two capability tables of `surfaces.md` agree with each other and with the coverage rows.

Rows join on the commands their CLI cells name. Nothing here lists capabilities: the operations
that must appear in both tables are derived from the scenario families and the SDK bindings.
"""

from __future__ import annotations

import re
from typing import Final

from tests.formats.test_support_matrix_doc import _table
from tests.surfaces import _coverage_check as check
from tests.surfaces._coverage import OPERATIONS, Offered, Verified
from tests.surfaces.families import analytics, curation, embeddings, sequences
from tests.surfaces.test_surface_coverage import read_doc

FAMILIES: Final = (sequences, embeddings, analytics, curation)
COLUMNS: Final = ("Browser", "REST", "CLI", "MCP")
TIERED: Final = {"SDK": "sdk", "REST": "rest", "CLI": "cli", "MCP": "mcp"}
_TIER = re.compile(r"(supported|experimental|unavailable)\b")
_ABSENT = re.compile(r"(?:no|none)\b|-?$")
_ISSUE = re.compile(r"\[#(\d+)\]\(https://github\.com/Robomous/VisionSet/issues/\1\)")
_REASONS = ("no tracking issue yet", "[intended limit](#intended-limits)")

Row = dict[str, str]


def _commands(cell: str) -> frozenset[str]:
    """The code spans of a cell, with ``a b/c`` read as ``a b`` and ``a c``."""
    found: set[str] = set()
    for span in re.findall(r"`([^`]+)`", cell):
        *path, last = span.split()
        found |= {" ".join((*path, name)) for name in last.split("/")}
    return frozenset(found)


def _unavailable(cell: str) -> bool:
    return cell.startswith("unavailable")


def _absent(cell: str) -> bool:
    return _ABSENT.match(cell.replace("*", "")) is not None


def _tables(text: str) -> tuple[list[Row], list[Row]]:
    return _table(text, "Step"), _table(text, "Capability")


def disagreements(text: str) -> list[str]:
    steps, tiers = _tables(text)
    out: list[str] = []
    for tier in tiers:
        commands = _commands(tier["CLI"])
        joined = [step for step in steps if commands & _commands(step["CLI"])]
        if not _unavailable(tier["CLI"]) and not joined:
            out.append(f"{tier['Capability']}: its CLI cell names no command of the step table")
        out += [
            f"{tier['Capability']} / {step['Step']}: {column} is {tier[column]!r} in one table"
            f" and {step[column]!r} in the other"
            for step in joined
            for column in COLUMNS
            if _unavailable(tier[column]) is not _absent(step[column])
        ]
    return out


def malformed_cells(text: str) -> list[str]:
    out: list[str] = []
    for tier in _tables(text)[1]:
        for column in ("SDK", *COLUMNS):
            cell = tier[column]
            if not _TIER.match(cell):
                out.append(f"{tier['Capability']}: {column} names no tier")
            elif (
                _unavailable(cell)
                and not _ISSUE.search(cell)
                and not any(r in cell for r in _REASONS)
            ):
                out.append(f"{tier['Capability']}: {column} is unavailable with no issue or limit")
    return out


def curation_operations() -> dict[str, str]:
    """Operation -> command, for every row a sequence or curation family verifies.

    The services implementing those rows are curation services, so their other rows belong too:
    that brings in the quality reports whose scenarios live outside the families.
    """
    verbs = {scenario.verb for family in FAMILIES for scenario in family.SCENARIOS}
    verified = {
        key
        for key, operation in OPERATIONS.items()
        if isinstance(operation.parity, Verified) and verbs & set(operation.parity.verbs)
    }
    bound = check.sdk_members()
    services = {m.split(".")[0] for key in verified for m in bound.get(key, ())}
    implemented = {
        key for key, members in bound.items() if services & {m.split(".")[0] for m in members}
    }
    return {
        key: operation.cli.name
        for key, operation in OPERATIONS.items()
        if key in verified | implemented and isinstance(operation.cli, Offered)
    }


def unlisted(text: str, commands: dict[str, str]) -> list[str]:
    out: list[str] = []
    for name, rows in zip(("step", "tier"), _tables(text), strict=True):
        named = {command for row in rows for command in _commands(row["CLI"])}
        out += [
            f"{key}: the {name} table names no `{command}`"
            for key, command in commands.items()
            if command not in named
        ]
    return out


def undelivered(text: str, commands: dict[str, str]) -> list[str]:
    """Tier cells that disagree with what the coverage rows say the surfaces offer."""
    bound = check.sdk_members()
    out: list[str] = []
    for tier in _tables(text)[1]:
        named = _commands(tier["CLI"])
        keys = [key for key, command in commands.items() if command in named]
        offered = {s for key in keys for s in check.offered_on(key, OPERATIONS[key], bound)}
        out += [
            f"{tier['Capability']}: {column} is {tier[column]!r}, unlike the coverage rows"
            for column, surface in TIERED.items()
            if keys and _unavailable(tier[column]) is (surface in offered)
        ]
    return out


def test_the_two_tables_agree() -> None:
    assert disagreements(read_doc("surfaces.md")) == []


def test_every_tier_cell_names_a_tier_and_every_gap_its_reason() -> None:
    assert malformed_cells(read_doc("surfaces.md")) == []


def test_every_sequence_and_curation_command_is_in_both_tables() -> None:
    commands = curation_operations()
    services = {m.split(".")[0] for key in commands for m in check.sdk_members().get(key, ())}
    assert "QualityService" in services
    assert unlisted(read_doc("surfaces.md"), commands) == []


def test_the_tiers_match_the_coverage_rows() -> None:
    assert undelivered(read_doc("surfaces.md"), curation_operations()) == []


SYNTHETIC: Final = """
| Step | Browser | REST | CLI | MCP |
| --- | --- | --- | --- | --- |
| Preview a subset | **no** | `GET /datasets/{id}/subset` | `dataset subset` | `get_embedding_subset` |

| Capability | Browser | SDK | REST | CLI | MCP | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Subsets | unavailable, no tracking issue yet | supported | supported | supported: `dataset subset` | supported |  |
"""  # noqa: E501
SUBSET: Final = {"dataset_subset": "dataset subset"}


def _found(text: str) -> list[list[str]]:
    return [
        disagreements(text),
        malformed_cells(text),
        unlisted(text, SUBSET),
        undelivered(text, SUBSET),
    ]


def test_agreeing_tables_pass() -> None:
    assert _found(SYNTHETIC) == [[], [], [], []]


def test_a_capability_only_one_table_offers_is_caught() -> None:
    shown = SYNTHETIC.replace("unavailable, no tracking issue yet", "supported")
    assert len(disagreements(shown)) == 1

    dropped = SYNTHETIC.replace("supported |  |", "unavailable, no tracking issue yet |  |")
    assert len(disagreements(dropped)) == len(undelivered(dropped, SUBSET)) == 1


def test_a_shipped_command_left_unavailable_is_caught() -> None:
    stale = SYNTHETIC.replace("supported: `dataset subset`", "unavailable, no tracking issue yet")
    assert unlisted(stale, SUBSET) == ["dataset_subset: the tier table names no `dataset subset`"]


def test_a_gap_with_no_reason_and_an_unknown_tier_are_caught() -> None:
    assert len(malformed_cells(SYNTHETIC.replace(", no tracking issue yet", ""))) == 1
    assert len(malformed_cells(SYNTHETIC.replace("| supported |  |", "| yes |  |"))) == 1
