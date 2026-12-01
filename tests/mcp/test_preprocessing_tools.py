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


def test_a_recipe_is_created_and_listed_with_its_whole_spec(named: str) -> None:
    created = payload(call("create_preprocessing_recipe", project=named, name="lb", spec=LETTERBOX))

    assert created["name"] == "lb"
    assert created["spec"]["steps"][0]["pad_value"] == 114
    listed = payload(call("list_preprocessing_recipes", project=named))
    assert listed == {"items": [created], "total": 1}


def test_a_taken_name_and_a_broken_spec_are_refused(named: str) -> None:
    payload(call("create_preprocessing_recipe", project=named, name="lb", spec=LETTERBOX))

    taken = error(call("create_preprocessing_recipe", project=named, name="lb", spec=FLIPS))
    assert "already has a pre-processing recipe named 'lb'" in taken["message"]
    broken = call(
        "create_preprocessing_recipe",
        project=named,
        name="v",
        spec={**LETTERBOX, "variants_per_asset": 2},
    )
    assert broken.is_error


def test_a_recipe_is_read_back_by_name_and_a_missing_one_is_refused(named: str) -> None:
    created = payload(call("create_preprocessing_recipe", project=named, name="lb", spec=LETTERBOX))

    assert payload(call("get_preprocessing_recipe", project=named, name="lb")) == created
    missing = error(call("get_preprocessing_recipe", project=named, name="nope"))
    assert "no pre-processing recipe named 'nope'" in missing["message"]


def test_update_replaces_the_spec_whole_and_renames_on_request(named: str) -> None:
    created = payload(call("create_preprocessing_recipe", project=named, name="lb", spec=LETTERBOX))

    replaced = payload(call("update_preprocessing_recipe", project=named, name="lb", spec=FLIPS))
    assert replaced["id"] == created["id"]
    assert replaced["name"] == "lb"
    assert replaced["spec"]["steps"] == [
        {"kind": "augment", "op": "hflip", "amount": 0.2, "version": 1, "params": {}}
    ]
    assert replaced["spec"]["variants_per_asset"] == 1

    renamed = payload(
        call("update_preprocessing_recipe", project=named, name="lb", spec=FLIPS, new_name="flips")
    )
    assert renamed["name"] == "flips"
    assert [
        one["name"] for one in payload(call("list_preprocessing_recipes", project=named))["items"]
    ] == ["flips"]
    assert payload(call("get_preprocessing_recipe", project=named, name="flips")) == renamed


def test_update_refuses_a_missing_recipe_a_taken_name_and_a_broken_spec(named: str) -> None:
    payload(call("create_preprocessing_recipe", project=named, name="lb", spec=LETTERBOX))
    payload(call("create_preprocessing_recipe", project=named, name="flips", spec=FLIPS))

    missing = error(call("update_preprocessing_recipe", project=named, name="nope", spec=FLIPS))
    assert "no pre-processing recipe named 'nope'" in missing["message"]
    taken = error(
        call(
            "update_preprocessing_recipe",
            project=named,
            name="lb",
            spec=LETTERBOX,
            new_name="flips",
        )
    )
    assert "already has a pre-processing recipe named 'flips'" in taken["message"]
    broken = call(
        "update_preprocessing_recipe",
        project=named,
        name="lb",
        spec={**LETTERBOX, "variants_per_asset": 2},
    )
    assert broken.is_error
    unchanged = payload(call("get_preprocessing_recipe", project=named, name="lb"))
    assert (
        unchanged["spec"]
        == payload(call("list_preprocessing_recipes", project=named))["items"][0]["spec"]
    )
    assert unchanged["spec"]["steps"][0]["kind"] == "resize"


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


def test_an_unknown_recipe_on_export_is_refused_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))
    refusal = error(call("check_export", project=named, tag="v1.0", format="dummy", recipe="nope"))
    assert "no pre-processing recipe named 'nope'" in refusal["message"]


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


def test_a_draft_recipe_is_assessed_with_its_counts_and_nothing_is_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))

    assessed = payload(
        call("assess_recipe", project=named, tag="v1.0", format="dummy", spec=LETTERBOX)
    )

    assert assessed["refusal"] is None
    assert assessed["counts"]["augmented_files"] == 0
    assert assessed["counts"]["train_images"] is None
    assert {entry["step"] for entry in assessed["resolution"]} == {"resize"}
    assert payload(call("list_preprocessing_recipes", project=named))["total"] == 0


def test_a_draft_the_export_would_refuse_is_answered_with_that_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))
    payload(call("create_preprocessing_recipe", project=named, name="flips", spec=FLIPS))

    assessed = payload(call("assess_recipe", project=named, tag="v1.0", format="dummy", spec=FLIPS))
    checked = error(call("check_export", project=named, tag="v1.0", format="dummy", recipe="flips"))

    assert assessed["counts"] is None
    assert assessed["refusal"] == {"code": checked["code"], "message": checked["message"]}


def test_assessing_takes_exactly_one_address_and_refuses_an_unknown_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))

    neither = error(call("assess_recipe", project=named, tag="v1.0", spec=LETTERBOX))
    unknown = error(call("assess_recipe", project=named, tag="v1.0", target="nope", spec=LETTERBOX))

    assert "exactly one of target and format" in neither["message"]
    assert unknown["code"] == "EXPORT_TARGET_NOT_FOUND"


def test_an_assessment_by_target_answers_for_that_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))

    assessed = payload(
        call("assess_recipe", project=named, tag="v1.0", target="dummy", spec=LETTERBOX)
    )

    assert assessed["target"] == "dummy"
    assert assessed["refusal"] is None


def test_an_assessment_judges_drivers_by_what_is_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))
    monkeypatch.setattr("visionset.mcp.releases.preprocessing_registry.drivers", dict)

    assessed = payload(
        call("assess_recipe", project=named, tag="v1.0", format="dummy", spec=LETTERBOX)
    )

    assert assessed["refusal"]["code"] == "PREPROCESSING_DRIVER_NOT_FOUND"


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
    finally:
        export_budget.cache_clear()

    assert checked["code"] == exported["code"] == "EXPORT_BUDGET_EXCEEDED"
    assert assessed["counts"] is None
    assert assessed["refusal"] == {"code": checked["code"], "message": checked["message"]}
    assert not out.exists()


def test_an_invalid_budget_variable_is_a_refusal_envelope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from visionset.jobs.settings import export_budget

    named = promoted(monkeypatch, tmp_path)
    payload(call("publish_release", project=named, tag="v1.0"))
    monkeypatch.setenv("VISIONSET_EXPORT_MAX_FILES", "0")
    export_budget.cache_clear()
    try:
        refused = error(
            call("assess_recipe", project=named, tag="v1.0", format="dummy", spec=LETTERBOX)
        )
    finally:
        export_budget.cache_clear()

    assert refused["code"] == "EXPORT_BUDGET_INVALID"
    assert "VISIONSET_EXPORT_MAX_FILES must be a positive integer" in refused["message"]
