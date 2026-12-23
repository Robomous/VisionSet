"""``visionset recipe``: a project's pre-processing recipes at a terminal."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.cli._flow import (
    app,
    ok,
    payload,
    plain,
    project,
    run,
    runner,
    usage_error,
    workspace,
)
from tests.cli.test_export_commands import _labeled_release
from typer.testing import CliRunner

from visionset import wire
from visionset.kernel.domain import recipe_preset
from visionset.kernel.services import EXPORT_REPORT_FILENAME


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


def test_create_from_flags_prints_the_name_and_list_shows_it(root: Path) -> None:
    name = project(root)

    created = ok(
        root,
        "recipe",
        "create",
        "lb",
        "-p",
        name,
        "--resize",
        "letterbox:640x640",
        "--augment",
        "hflip,brightness_contrast",
        "--variants",
        "2",
        "--target",
        "yolo11",
    )
    assert created.strip() == "lb"

    listed = ok(root, "recipe", "list", "-p", name)
    rows = [line.split() for line in plain(listed).splitlines()]
    assert rows[0][:4] == ["NAME", "TARGET", "STEPS", "VARIANTS"]
    assert rows[1][:2] == ["lb", "yolo11"]
    shown = payload(root, "recipe", "show", "lb", "-p", name)
    assert shown["spec"] == {
        "target": "yolo11",
        "steps": [
            {
                "kind": "resize",
                "strategy": "letterbox",
                "width": 640,
                "height": 640,
                "pad_value": 114,
            },
            {"kind": "augment", "op": "hflip", "amount": 0.2, "version": 1, "params": {}},
            {
                "kind": "augment",
                "op": "brightness_contrast",
                "amount": 0.2,
                "version": 1,
                "params": {},
            },
        ],
        "variants_per_asset": 2,
        "balance": None,
    }


def test_create_from_a_spec_file_reads_the_shape_show_json_prints(
    root: Path, tmp_path: Path
) -> None:
    name = project(root)
    ok(root, "recipe", "create", "a", "-p", name, "--resize", "stretch:320x240")
    shown = payload(root, "recipe", "show", "a", "-p", name)
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(shown["spec"]), encoding="utf-8")

    ok(root, "recipe", "create", "b", "-p", name, "--spec", str(spec_file))

    assert payload(root, "recipe", "show", "b", "-p", name)["spec"] == shown["spec"]
    listed = payload(root, "recipe", "list", "-p", name)
    assert [row["name"] for row in listed["items"]] == ["a", "b"]
    assert listed["total"] == 2

    spec_file.write_text(json.dumps(shown), encoding="utf-8")
    ok(root, "recipe", "create", "c", "-p", name, "--spec", str(spec_file))
    assert payload(root, "recipe", "show", "c", "-p", name)["spec"] == shown["spec"]


def test_a_refusal_names_the_field_and_never_pydantics_own_rendering(
    root: Path, tmp_path: Path
) -> None:
    name = project(root)
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"steps": [], "mystery": 1}), encoding="utf-8")

    result = run(root, "recipe", "create", "x", "-p", name, "--spec", str(bad))

    assert result.exit_code == 1
    message = result.stderr
    assert "mystery" in message
    assert "errors.pydantic.dev" not in message
    assert "[type=" not in message
    too_many = run(
        root, "recipe", "create", "x", "-p", name, "--augment", "hflip", "--variants", "9"
    )
    assert too_many.exit_code == 2
    assert "--variants" in usage_error(too_many)


def test_flags_the_line_cannot_be_read_as_are_usage_errors(root: Path, tmp_path: Path) -> None:
    name = project(root)
    spec_file = tmp_path / "spec.json"
    spec_file.write_text("{}", encoding="utf-8")
    flip = ("--augment", "hflip", "--variants", "1")

    for argv, message in (
        (("--spec", str(spec_file), "--variants", "1"), "either --spec or the flag form"),
        ((), "Say what the recipe does"),
        (("--resize", "letterbox"), "STRATEGY:WxH"),
        (("--preset", "detection", "--augment", "hflip"), "drop --augment"),
        ((*flip, "--max-variants", "2"), "give --balance"),
        ((*flip, "--balance", "class_target:car"), "CLASS=N"),
        ((*flip, "--balance", "class_target:car=1,car=2"), "twice"),
    ):
        result = run(root, "recipe", "create", "x", "-p", name, *argv)
        assert result.exit_code == 2, argv
        assert message in usage_error(result)


def test_a_recipe_the_domain_refuses_is_a_validation_error_naming_the_rule_at_exit_one(
    root: Path,
) -> None:
    name = project(root)

    for argv, message in (
        (("--augment", "hflip"), "at least one variant"),
        (("--resize", "crop:640x640"), "stretch, letterbox"),
        (("--augment", "blur", "--variants", "1"), "blur"),
        (("--augment", "hflip", "--variants", "1", "--balance", "most"), "policy must be"),
        (("--augment", "hflip", "--balance", "uniform"), "variants_per_asset 0"),
        (("--preset", "nope"), "no recipe preset is named"),
    ):
        result = run(root, "recipe", "create", "x", "-p", name, *argv, "--json")
        assert result.exit_code == 1, argv
        assert message in result.stderr
        refused = json.loads(result.stdout)["error"]
        assert refused["code"] == "VALIDATION_ERROR"
        assert message in refused["message"]


def test_a_taken_name_and_an_unknown_name_exit_one(root: Path) -> None:
    name = project(root)
    ok(root, "recipe", "create", "lb", "-p", name, "--resize", "letterbox:640x640")

    taken = run(root, "recipe", "create", "lb", "-p", name, "--resize", "letterbox:640x640")
    assert taken.exit_code == 1
    assert "already has a pre-processing recipe named 'lb'" in taken.output
    missing = run(root, "recipe", "show", "nope", "-p", name)
    assert missing.exit_code == 1
    assert "no pre-processing recipe named 'nope'" in missing.output


def test_update_replaces_the_spec_and_can_rename(root: Path) -> None:
    name = project(root)
    ok(root, "recipe", "create", "lb", "-p", name, "--resize", "letterbox:640x640")

    updated = payload(
        root,
        "recipe",
        "update",
        "lb",
        "-p",
        name,
        "--augment",
        "rot90",
        "--variants",
        "1",
        "--rename",
        "turns",
        "--json",
    )

    assert updated["name"] == "turns"
    assert updated["spec"]["steps"] == [
        {"kind": "augment", "op": "rot90", "amount": 0.2, "version": 1, "params": {}}
    ]
    assert [row["name"] for row in payload(root, "recipe", "list", "-p", name)["items"]] == [
        "turns"
    ]


def test_delete_removes_it_and_says_so(root: Path) -> None:
    name = project(root)
    ok(root, "recipe", "create", "lb", "-p", name, "--resize", "letterbox:640x640")

    result = run(root, "recipe", "delete", "lb", "-p", name)

    assert result.exit_code == 0, result.output
    assert "Deleted recipe 'lb'" in result.output
    assert payload(root, "recipe", "list", "-p", name) == {"items": [], "total": 0}
    removed = payload(root, "recipe", "create", "lb", "-p", name, "--resize", "stretch:64x64")
    assert payload(root, "recipe", "delete", "lb", "-p", name)["deleted"]["id"] == removed["id"]


def test_export_with_a_recipe_writes_variants_and_records_the_recipe(
    root: Path, tmp_path: Path
) -> None:
    name, out = _labeled_release(root, tmp_path)
    ok(root, "release", "publish", "--tag", "split", "--project", name, "--split", "0.6,0.2,0.2")
    ok(
        root,
        "recipe",
        "create",
        "flip",
        "-p",
        name,
        "--resize",
        "letterbox:64x64",
        "--augment",
        "hflip",
        "--variants",
        "1",
    )

    result = payload(
        root,
        "export",
        "-p",
        name,
        "--release",
        "split",
        "-f",
        "ultralytics",
        "--recipe",
        "flip",
        "--allow-lossy",
        "--out",
        str(out),
        "--json",
    )

    assert result["preprocessing"]["recipe_name"] == "flip"
    assert result["augmented_file_count"] >= 1
    assert result["source_file_count"] + result["augmented_file_count"] == len(
        result["preprocessing"]["mapping"]
    )
    assert any(path.stem.endswith("-aug1") for path in (out / "labels" / "train").glob("*.txt"))
    report = json.loads((out / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert report["preprocessing"]["recipe_hash"] == result["preprocessing"]["recipe_hash"]

    replayed = runner.invoke(app, ["recipe", "replay", str(out), "--json"])
    assert replayed.exit_code == 0, replayed.output
    assert json.loads(replayed.stdout)["outcome"] == "match"
    assert json.loads(replayed.stdout)["plans_checked"] == result["augmented_file_count"]
    tampered = tmp_path / "tampered.json"
    report["preprocessing"]["recipe_hash"] = "0" * 64
    tampered.write_text(json.dumps(report), encoding="utf-8")
    refused = runner.invoke(app, ["recipe", "replay", str(tampered)])
    assert refused.exit_code == 1
    assert "mismatch" in refused.output
    tampered.write_text("[]", encoding="utf-8")
    unreadable = runner.invoke(app, ["recipe", "replay", str(tampered), "--json"])
    assert unreadable.exit_code == 1
    assert "EXPORT_REPORT_UNREADABLE" in unreadable.output


def test_assess_and_export_give_the_same_refusal_before_writing_anything(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name, out = _labeled_release(root, tmp_path)
    release = ("-p", name, "--release", "v1.0")
    augment = ("--augment", "hflip", "--variants", "1")
    ok(root, "recipe", "create", "flip", "-p", name, *augment)

    assessed = run(root, "recipe", "assess", *release, "-f", "dummy", *augment, "--json")
    assert assessed.exit_code == 1, assessed.output
    body = json.loads(assessed.stdout)
    assert body["counts"] is None
    assert body["refusal"]["code"] == "AUGMENTATION_REQUIRES_SPLIT"
    for extra in (["--check"], ["--out", str(out)]):
        result = run(root, "export", *release, "-f", "dummy", "--recipe", "flip", *extra)
        assert result.exit_code == 1, result.output
        assert "no split recipe" in result.output
        assert body["refusal"]["message"] in " ".join(plain(result.output).split())

    unknown = run(
        root, "export", *release, "-f", "ultralytics", "--recipe", "nope", "--out", str(out)
    )
    assert unknown.exit_code == 1
    assert "no pre-processing recipe named 'nope'" in unknown.output
    assert not out.exists()

    resize = ("--resize", "stretch:64x64")
    neither = run(root, "recipe", "assess", *release, *resize)
    assert neither.exit_code == 2, neither.output
    assert "exactly one of --target and --format" in usage_error(neither)

    estimate = ("recipe", "assess", *release, "-f", "ultralytics", *resize)
    size = payload(root, *estimate)["counts"]["estimated_bytes"]
    assert isinstance(size, int)
    assert f"{size:,} byte(s), not exact" in run(root, *estimate).stderr

    monkeypatch.setattr("visionset.cli.preprocessing.preprocessing_registry.drivers", dict)
    undriven = run(root, "recipe", "assess", *release, "-f", "dummy", *resize, "--json")
    assert undriven.exit_code == 1, undriven.output
    assert json.loads(undriven.stdout)["refusal"]["code"] == "PREPROCESSING_DRIVER_NOT_FOUND"


def test_a_crop_loss_is_named_as_the_resize_not_the_format(root: Path, tmp_path: Path) -> None:
    """32×24 onto fill 32×96 scales by 4 and cuts 48 off each side: the box goes."""
    name, out = _labeled_release(root, tmp_path)
    ok(root, "recipe", "create", "tall", "-p", name, "--resize", "fill:32x96")
    export = ["export", "-p", name, "--release", "v1.0", "-f", "ultralytics", "--recipe", "tall"]

    checked = run(root, *export, "--check")
    written = run(root, *export, "--allow-lossy", "--out", str(out))

    assert "ultralytics after the fill resize would drop" in checked.stderr
    assert written.exit_code == 0, written.output
    assert "Cut away by the fill resize: sign" in written.stderr
    assert "Not carried by ultralytics" not in written.stderr


def test_assess_says_fog_hazes_tags_rather_than_cutting_them(root: Path, tmp_path: Path) -> None:
    name, _ = _labeled_release(root, tmp_path, tagged=True)
    ok(root, "release", "publish", "--tag", "split", "--project", name, "--split", "0.6,0.2,0.2")
    argv = ("-p", name, "--release", "split", "-f", "classification-dir")
    flags = ("--augment", "fog", "--variants", "1")

    assessed = payload(root, "recipe", "assess", *argv, *flags)
    human = run(root, "recipe", "assess", *argv, *flags)

    assert human.exit_code == 0, human.output
    hazed = assessed["counts"]["augment_clipped_labels"]
    assert hazed > 0 and assessed["counts"]["augment_dropped_labels"] == 0
    assert (
        f"The augmentations cut 0 variant label(s) away and cut down, hide or haze {hazed}; "
        "the export needs --allow-lossy."
    ) in " ".join(plain(human.output).split())
    assert "lossy augmentation" not in plain(human.output)


def test_assess_and_export_refuse_a_recipe_over_the_budget_and_write_nothing(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from visionset.jobs.settings import export_budget

    name, out = _labeled_release(root, tmp_path)
    ok(root, "recipe", "create", "lb", "-p", name, "--resize", "stretch:64x64")
    argv = ("-p", name, "--release", "v1.0", "-f", "ultralytics")
    monkeypatch.setenv("VISIONSET_EXPORT_MAX_FILES", "1")
    export_budget.cache_clear()
    try:
        assessed = run(root, "recipe", "assess", *argv, "--resize", "stretch:64x64", "--json")
        written = run(root, "export", *argv, "--recipe", "lb", "--allow-lossy", "--out", str(out))
        monkeypatch.setenv("VISIONSET_EXPORT_MAX_BYTES", "lots")
        export_budget.cache_clear()
        invalid = run(root, "recipe", "assess", *argv, "--resize", "stretch:64x64", "--json")
    finally:
        export_budget.cache_clear()

    assert assessed.exit_code == 1, assessed.output
    body = json.loads(assessed.stdout)
    assert body["counts"] is None
    assert body["refusal"]["code"] == "EXPORT_BUDGET_EXCEEDED"
    assert written.exit_code == 1, written.output
    assert "VISIONSET_EXPORT_MAX_FILES" in written.output
    assert not out.exists()
    assert invalid.exit_code == 1, invalid.output
    assert "VISIONSET_EXPORT_MAX_BYTES must be a positive integer" in invalid.output
    assert "Traceback" not in invalid.output


def test_a_preset_starts_a_recipe_that_flags_adjust_and_a_balance_is_stored(root: Path) -> None:
    name = project(root)

    ok(
        root,
        "recipe",
        "create",
        "det",
        "-p",
        name,
        "--preset",
        "detection",
        "--resize",
        "letterbox:640x640",
        "--variants",
        "4",
        "--balance",
        "class_target:sign=40,car=10",
        "--max-variants",
        "100",
    )

    spec = payload(root, "recipe", "show", "det", "-p", name)["spec"]
    preset = wire.recipe_spec(recipe_preset("detection").spec)
    assert spec["steps"][0]["kind"] == "resize"
    assert spec["steps"][1:] == preset["steps"]
    assert spec["variants_per_asset"] == 4
    assert spec["balance"] == {
        "policy": "class_target",
        "targets": {"sign": 40, "car": 10},
        "max_variants": 100,
    }


def test_create_says_variants_are_train_fold_only(root: Path) -> None:
    name = project(root)

    plain_flip = run(
        root, "recipe", "create", "a", "-p", name, "--augment", "hflip", "--variants", "1"
    )
    resize_only = run(root, "recipe", "create", "b", "-p", name, "--resize", "letterbox:64x64")
    balanced = run(
        root,
        "recipe", "create", "c", "-p", name,
        "--augment", "hflip", "--variants", "2", "--balance", "uniform",
    )  # fmt: skip

    assert "1 augmented variant(s) per train-fold image; validation and test images get none." in (
        plain_flip.output
    )
    assert "no augmented variants." in resize_only.output
    assert "up to 2 augmented variant(s) per train-fold image" in balanced.output


def test_operations_marks_an_unread_parameter_without_calling_the_operation_inactive() -> None:
    printed = CliRunner().invoke(app, ["recipe", "operations"])
    document = CliRunner().invoke(app, ["recipe", "operations", "--json"])

    assert printed.exit_code == 0, printed.output
    assert "the operation itself is still applied" in printed.output
    assert "(inert)" not in printed.output
    hflip = next(one for one in json.loads(document.stdout)["items"] if one["op"] == "hflip")
    assert [(p["name"], p["inert"]) for p in hflip["parameters"]] == [("amount", True)]
    rotate = next(one for one in json.loads(document.stdout)["items"] if one["op"] == "rotate")
    assert {p["name"]: p["inert"] for p in rotate["parameters"]}["max_degrees"] is False


def test_assess_counts_a_draft_recipe_as_the_export_writes_it(root: Path, tmp_path: Path) -> None:
    name, out = _labeled_release(root, tmp_path)
    ok(root, "release", "publish", "--tag", "split", "--project", name, "--split", "0.6,0.2,0.2")
    argv = ("-p", name, "--release", "split", "-f", "ultralytics")
    flags = ("--resize", "letterbox:64x64", "--augment", "hflip", "--variants", "1")

    assessed = payload(root, "recipe", "assess", *argv, *flags)
    counts = assessed["counts"]
    assert assessed["refusal"] is None
    printed = run(root, "recipe", "assess", *argv, *flags)
    assert printed.exit_code == 0, printed.output
    human = printed.output
    heading = plain(printed.stdout).splitlines()[0].split()[:4]
    assert heading == ["STEP", "CLASS", "GEOMETRY", "VERDICT"]
    assert payload(root, "recipe", "list", "-p", name)["total"] == 0
    ok(root, "recipe", "create", "saved", "-p", name, *flags)
    export = ("export", *argv, "--allow-lossy", "--recipe", "saved")
    exported = run(root, *export, "--out", str(out))
    written = payload(root, *export, "--out", str(tmp_path / "again"))
    assert counts["source_files"] == written["source_file_count"]
    assert counts["augmented_files"] == written["augmented_file_count"]

    base_train = counts["train_images"] - counts["augmented_files"]
    assert counts["augmented_files"] == base_train
    assert counts["train_images"] + counts["val_images"] + counts["test_images"] == (
        counts["source_files"] + counts["augmented_files"]
    )
    assert f"Estimate, nothing written yet: {counts['source_files']} source image(s)" in human
    assert (
        f"train {counts['train_images']} ({base_train} source + "
        f"{counts['augmented_files']} variant(s)), val {counts['val_images']}, "
        f"test {counts['test_images']}; val and test get no variants."
    ) in human
    assert "augmented variant(s), written for the train fold only." in exported.output
    for fold in ("val", "test"):
        assert not list((out / "labels" / fold).glob("*-aug*"))

    resized = run(root, "recipe", "assess", *argv, "--resize", "stretch:64x64").output
    assert "plus 0 augmented variant(s)" in resized
    assert "(" in resized and "+ 0 variant(s))" in resized

    balancing = ("--augment", "hflip", "--variants", "2")
    balancing += ("--balance", "class_target:sign=1000,bus=5")
    balanced = payload(root, "recipe", "assess", *argv, *balancing)
    human_balance = run(root, "recipe", "assess", *argv, *balancing)
    balance = balanced["balance"]
    by_class = {one["label_class"]: one for one in balance["classes"]}
    sign, bus = by_class["sign"], by_class["bus"]
    assert sign["after"] == sign["before"] * 3
    assert balance["variants"] == balanced["counts"]["augmented_files"]
    assert (bus["before"], bus["after"], bus["target"]) == (0, 0, 5)
    assert human_balance.exit_code == 0, human_balance.output
    text = " ".join(plain(human_balance.output).split())
    assert "CLASS BEFORE AFTER TARGET sign 4 12 1000 bus 0 0 5" in text
    assert "Balance (class_target)" in text
    assert "No train label to copy for: bus." in text
