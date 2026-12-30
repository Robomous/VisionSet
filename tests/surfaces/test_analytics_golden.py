"""Every surface answers analytics as `tests/fixtures/analytics_golden.json` says it must.

The SDK is held to the reviewed file, then REST, the CLI and MCP to the SDK's raw document, tokens
and all. The file has to cover what the kernel's catalogue advertises, and the last tests show
that a gap or a changed answer is caught.
"""

from __future__ import annotations

import copy
import difflib
import json
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest
from tests.surfaces import _analytics_golden as golden
from tests.surfaces._scenario import ALL
from tests.surfaces.test_cross_surface_parity import _surface

from visionset.kernel.domain import AnalyticsGroupBy, AnalyticsMetric, AnalyticsStatus
from visionset.kernel.services.analytics_service import CATALOGUE


def _difference(case: golden.Case, answer: dict[str, Any]) -> str:
    if golden.render([case]) == golden.render([{**case, "answer": answer}]):
        return ""
    lines = difflib.unified_diff(
        golden.render([case]).splitlines(),
        golden.render([{**case, "answer": answer}]).splitlines(),
        "golden",
        "sdk",
        lineterm="",
    )
    return "\n".join([golden.label(case), *lines])


@pytest.mark.parametrize("world", golden.WORLDS)
def test_every_surface_answers_the_golden_cases(
    world: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cases = [case for case in golden.load() if case["world"] == world]
    built, answers = golden.answered(cases, world, tmp_path)

    moved = [
        found
        for case, (_, answer) in zip(cases, answers, strict=True)
        if (found := _difference(case, answer))
    ]
    assert not moved, "\n\n".join(
        [*moved, f"If every change above is meant, rewrite the file: {golden.COMMAND}"]
    )

    sdk = _surface("sdk", built.world, tmp_path, ExitStack(), monkeypatch)
    pages = {
        token: (sdk._a_occurrences(token, None, None), golden.label(case))
        for case, (raw, _) in reversed(list(zip(cases, answers, strict=True)))
        for token in golden.tokens(raw)[-1:]
    }
    differing: list[str] = []
    for name in ALL[1:]:
        scratch = tmp_path / name
        scratch.mkdir()
        with ExitStack() as stack:
            surface = _surface(name, built.world, scratch, stack, monkeypatch)
            for case, (raw, _) in zip(cases, answers, strict=True):
                said = json.dumps(golden.ask(surface, case, built), sort_keys=True)
                # Serialized, because `==` holds 3 == 3.0.
                if said != json.dumps(raw, sort_keys=True):
                    differing.append(f"{name} differs from sdk on {golden.label(case)}")
            differing += [
                f"{name} resolves differently from sdk: the selection of {label}"
                for token, (page, label) in pages.items()
                if surface._a_occurrences(token, None, None) != page
            ]
    assert not differing, "\n".join(differing)


def _found(cases: list[golden.Case], **changes: Any) -> list[str]:
    return golden.violations(cases, changes.pop("catalogue", CATALOGUE), **changes)


def test_the_golden_cases_cover_the_kernels_catalogue() -> None:
    assert _found(golden.load()) == []


@pytest.mark.parametrize(
    ("dropped", "objection"),
    [
        (
            {"metric": "quality_issue_counts", "group_by": "issue"},
            "no golden case for quality_issue_counts by issue over a dataset",
        ),
        (
            {"metric": "geometry_distribution", "group_by": "mask_area"},
            "no golden case counts anything for geometry_distribution by mask_area",
        ),
        ({"metric": "precision_recall"}, "no golden case for precision_recall over a release"),
    ],
)
def test_a_metric_or_grouping_with_no_case_fails(dropped: dict[str, str], objection: str) -> None:
    cases = [c for c in golden.load() if not dropped.items() <= c.get("query", {}).items()]
    assert objection in _found(cases)


def test_a_new_metric_or_grouping_fails_until_it_has_a_case() -> None:
    first, *rest = CATALOGUE
    grouped = first.model_copy(update={"group_by": (*first.group_by, AnalyticsGroupBy.PROVENANCE)})
    out = _found(golden.load(), catalogue=(grouped, *rest))
    assert f"no golden case for {first.name} by provenance over a dataset" in out

    unlisted = [one for one in CATALOGUE if one.name != AnalyticsMetric.PRECISION_RECALL]
    out = _found(golden.load(), catalogue=unlisted)
    assert "precision_recall is not in the catalogue" in out
    assert sum(line.startswith("orphan case") for line in out) == len(golden.SCOPES)


def test_a_metric_whose_availability_moved_fails() -> None:
    served = [one.model_copy(update={"available": True, "reason": None}) for one in CATALOGUE]
    out = _found(golden.load(), catalogue=served)
    assert "no golden case counts anything for comparison" in out
    assert "no golden case for comparison over an empty dataset" in out

    withdrawn = [one.model_copy(update={"available": False, "reason": "gone"}) for one in CATALOGUE]
    out = _found(golden.load(), catalogue=withdrawn)
    assert "diversity by similarity is not golden as unavailable with the catalogue's reason" in out


def test_an_orphan_a_duplicate_and_an_unanswered_case_fail() -> None:
    cases = golden.load()
    ghost = {"world": "ghost", "scope": "dataset", "query": {"metric": "class_counts"}}
    out = _found([*cases, cases[1], {**ghost, "answer": {}}, {**ghost, "world": "empty"}])
    assert [line.split(" {")[0] for line in out] == [
        "duplicate case",
        "orphan case",
        "duplicate case",
        "no answer for",
    ]


def test_every_evidence_state_needs_a_case() -> None:
    partial = [c for c in golden.load() if c["world"] not in ("partial", "moved")]
    assert {
        "no golden case has coverage.stale",
        "no golden case refuses a stale cursor",
        "no golden case refuses a stale selection",
        "no golden case refuses a stale comparison side",
    } <= set(_found(partial))

    returned = [*AnalyticsStatus, "partial"]
    assert _found(golden.load(), statuses=returned) == ["no golden case answers partial"]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("unit",), "assets"),
        (("denominator", "value"), 11),
        (("coverage", "missing"), 1),
        (("buckets", 0, "selection"), [0]),
        (("buckets", 0, "value"), 4.5),
        (("provenance", "version"), 2),
    ],
)
def test_a_changed_answer_differs_from_the_file(path: tuple[Any, ...], value: Any) -> None:
    case = next(c for c in golden.load() if c.get("query", {}).get("metric") == "class_counts")
    answer = copy.deepcopy(case["answer"])
    *parents, last = path
    at = answer
    for part in parents:
        at = at[part]
    assert at[last] != value
    at[last] = value
    assert _difference(case, case["answer"]) == ""
    assert _difference(case, answer)


def test_the_file_is_never_rewritten_in_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setattr(golden, "PATH", Path("/nonexistent"))
    with pytest.raises(SystemExit, match="never in CI"):
        golden.main()


def test_the_file_is_as_the_command_writes_it() -> None:
    assert golden.PATH.read_text(encoding="utf-8") == golden.render(golden.load())
