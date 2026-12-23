"""The pre-processing recipe tools, and a recipe on export."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.mcp._flow import call, call_destructive, error, payload, project, tool_names
from tests.mcp.test_release_tools import promoted

LETTERBOX: dict[str, Any] = {
    "target": "yolo11",
    "steps": [{"kind": "resize", "strategy": "letterbox", "width": 640, "height": 640}],
    "variants_per_asset": 0,
}
FLIPS: dict[str, Any] = {
    "target": None,
    "steps": [{"kind": "augment", "op": "hflip"}],
    "variants_per_asset": 1,
}


@pytest.fixture()
def named(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> str:
    return project(monkeypatch, tmp_path)


def test_delete_is_offered_only_on_request_and_takes_confirm(named: str) -> None:
    payload(call("create_preprocessing_recipe", project=named, name="lb", spec=LETTERBOX))
    assert "delete_preprocessing_recipe" not in tool_names()
    assert "delete_preprocessing_recipe" in tool_names(allow_destructive=True)

    refusal = error(call_destructive("delete_preprocessing_recipe", project=named, name="lb"))
    assert refusal["retry_with"] == "confirm"
    assert payload(call("list_preprocessing_recipes", project=named))["total"] == 1

    removed = payload(
        call_destructive("delete_preprocessing_recipe", project=named, name="lb", confirm=True)
    )
    assert removed["deleted"]["name"] == "lb"
    assert payload(call("list_preprocessing_recipes", project=named))["total"] == 0
    missing = error(call_destructive("delete_preprocessing_recipe", project=named, name="lb"))
    assert "no pre-processing recipe named 'lb'" in missing["message"]


def test_an_augmenting_recipe_over_an_unsplit_release_is_refused_on_check_and_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))
    payload(call("create_preprocessing_recipe", project=named, name="flips", spec=FLIPS))

    checked = error(call("check_export", project=named, tag="v1.0", format="dummy", recipe="flips"))
    exported = error(
        call(
            "export_release",
            project=named,
            tag="v1.0",
            format="dummy",
            dest=str(tmp_path / "out"),
            recipe="flips",
        )
    )
    for refusal in (checked, exported):
        assert "no split recipe" in refusal["message"]
    unknown = error(call("check_export", project=named, tag="v1.0", format="dummy", recipe="nope"))
    assert "no pre-processing recipe named 'nope'" in unknown["message"]


def test_an_export_with_a_recipe_reports_the_recipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))
    payload(call("create_preprocessing_recipe", project=named, name="lb", spec=LETTERBOX))

    result = payload(
        call(
            "export_release",
            project=named,
            tag="v1.0",
            format="dummy",
            dest=str(tmp_path / "out"),
            recipe="lb",
        )
    )

    assert result["preprocessing"]["recipe_name"] == "lb"
    assert result["preprocessing"]["recipe_hash"]
    assert result["preprocessing"]["mapping"] == []
    assert (result["source_file_count"], result["augmented_file_count"]) == (0, 0)

    replayed = payload(call("replay_export_report", report=str(tmp_path / "out")))
    assert (replayed["outcome"], replayed["plans_checked"]) == ("match", 0)
    assert error(call("replay_export_report", report="out"))["code"] == "VALIDATION_ERROR"
    assert error(call("replay_export_report", report="/dev/zero"))["code"] == "VALIDATION_ERROR"
    (tmp_path / "not-a-report.json").write_text("[]", encoding="utf-8")
    unreadable = error(call("replay_export_report", report=str(tmp_path / "not-a-report.json")))
    assert unreadable["code"] == "EXPORT_REPORT_UNREADABLE"


def test_assessing_takes_exactly_one_address_and_refuses_an_unknown_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))

    neither = error(call("assess_recipe", project=named, tag="v1.0", spec=LETTERBOX))
    unknown = error(call("assess_recipe", project=named, tag="v1.0", target="nope", spec=LETTERBOX))

    assert "exactly one of target and format" in neither["message"]
    assert unknown["code"] == "EXPORT_TARGET_NOT_FOUND"

    monkeypatch.setattr("visionset.mcp.releases.preprocessing_registry.drivers", dict)
    undrivable = payload(
        call("assess_recipe", project=named, tag="v1.0", format="dummy", spec=LETTERBOX)
    )
    assert undrivable["refusal"]["code"] == "PREPROCESSING_DRIVER_NOT_FOUND"


def test_an_export_over_the_budget_is_refused_by_assessment_check_and_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from visionset.jobs.settings import export_budget

    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))
    payload(call("create_preprocessing_recipe", project=named, name="lb", spec=LETTERBOX))
    monkeypatch.setenv("VISIONSET_EXPORT_MAX_FILES", "1")
    export_budget.cache_clear()
    out = tmp_path / "out"
    try:
        assessed = payload(
            call("assess_recipe", project=named, tag="v1.0", format="dummy", spec=LETTERBOX)
        )
        checked = error(
            call("check_export", project=named, tag="v1.0", format="dummy", recipe="lb")
        )
        exported = error(
            call(
                "export_release",
                project=named,
                tag="v1.0",
                format="dummy",
                recipe="lb",
                dest=str(out),
            )
        )
        monkeypatch.setenv("VISIONSET_EXPORT_MAX_FILES", "0")
        export_budget.cache_clear()
        invalid = error(
            call("assess_recipe", project=named, tag="v1.0", format="dummy", spec=LETTERBOX)
        )
    finally:
        export_budget.cache_clear()

    assert checked["code"] == exported["code"] == "EXPORT_BUDGET_EXCEEDED"
    assert assessed["counts"] is None
    assert assessed["refusal"] == {"code": checked["code"], "message": checked["message"]}
    assert not out.exists()
    assert invalid["code"] == "EXPORT_BUDGET_INVALID"
    assert "VISIONSET_EXPORT_MAX_FILES must be a positive integer" in invalid["message"]
