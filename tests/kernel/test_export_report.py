"""Reading an export report back, of any version, and replaying its plans."""

from __future__ import annotations

import json
from uuid import UUID

import pytest
from tests.fixtures.samples import EXPORT_COMPATIBILITY

from visionset.kernel.domain import (
    CLASS_SELECTION_VERSION,
    MOSAIC_VERSION,
    OBJECTS_VERSION,
    REPORT_VERSION,
    AugmentOp,
    AugmentStep,
    BalancedClass,
    BalancePolicy,
    BalanceReport,
    BrightnessContrastDraw,
    ClassBalance,
    ClassSelectionAccounting,
    EnvironmentDifference,
    ExcludedClass,
    ExportDriver,
    ExportEnvironment,
    ExportFileMapping,
    ExportPlan,
    ExportPreprocessing,
    ExportReport,
    ExportSource,
    MosaicDonor,
    MosaicSnapshot,
    ObjectSnapshot,
    PlanKey,
    RecipeSpec,
    ReplayOutcome,
    ResizeStep,
    ResizeStrategy,
    draw_values,
    read_export_report,
    recipe_hash,
    recipe_reads_donors,
    recipe_reads_labels,
    replay_export_report,
    sample_plan,
    select_donors,
    variant_seed,
)
from visionset.kernel.error_codes import error_code, error_detail
from visionset.kernel.errors import ExportReportUnreadable, ExportReportVersionUnsupported

SPEC = RecipeSpec(
    target=None,
    steps=(
        ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=64, height=64),
        AugmentStep(op=AugmentOp.HFLIP),
        AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST, amount=0.3),
    ),
    variants_per_asset=2,
)
SOURCE = "ab" * 32
DRIVERS = (
    ExportDriver(step_kind="augment", name="drivers.Augment", version="1.0"),
    ExportDriver(step_kind="resize", name="drivers.Resize", version="1.0"),
)
HERE = ExportEnvironment(pillow_version="12.0.0", drivers=DRIVERS)
OBJECTS = ObjectSnapshot(width=64, height=48, boxes=((40.0, 8.0, 60.0, 20.0), (2.0, 3.0, 9.0, 9.0)))
#: The train images of a composing export, by content hash, with their sizes.
TRAIN = {SOURCE: 64, "cd" * 32: 64, "ce" * 32: 32, "cf" * 32: 80, "d0" * 32: 48}
HELD_OUT = "ee" * 32


def _composed(spec: RecipeSpec, content_hash: str, variant: int) -> ExportPlan:
    """The plan an export writes for a ``mosaic`` variant: donors chosen as the export chooses."""
    (step,) = spec.steps
    assert isinstance(step, AugmentStep)
    chosen = select_donors(
        sorted(set(TRAIN) - {content_hash}),
        step,
        variant_seed(recipe_hash(spec), content_hash, variant),
    )
    mosaic = MosaicSnapshot(
        width=TRAIN[content_hash],
        height=48,
        donors=tuple(MosaicDonor(content_hash=one, width=TRAIN[one], height=48) for one in chosen),
    )
    return _planned(spec, content_hash, variant, mosaic)


def _planned(
    spec: RecipeSpec, content_hash: str, variant: int, mosaic: MosaicSnapshot
) -> ExportPlan:
    draws = sample_plan(spec, content_hash=content_hash, variant=variant, mosaic=mosaic).draws
    return ExportPlan(content_hash=content_hash, variant=variant, mosaic=mosaic, draws=draws)


def _composed_report(spec: RecipeSpec, plans: tuple[ExportPlan, ...]) -> ExportReport:
    """A report of ``plans``, its mapping and sources written to agree with them."""
    rows = tuple(
        _row(plan.variant, plan.content_hash).model_copy(update={"mosaic": plan.mosaic_digest})
        for plan in plans
    )
    sources = tuple(
        ExportSource(content_hash=content_hash, asset_ids=(UUID(int=index),))
        for index, content_hash in enumerate((*TRAIN, HELD_OUT), start=1)
    )
    return _report(
        spec=spec, recipe_hash=recipe_hash(spec), plans=plans, mapping=rows, sources=sources
    )


#: A report as a build before report versions wrote it, typed out by hand.
LEGACY = """{
  "classes": [],
  "compatible": true,
  "degraded_annotations": 0,
  "degraded_assets": 0,
  "dropped_modalities": [],
  "excluded_annotations": 0,
  "excluded_assets": 0,
  "format": "yolov8",
  "format_is_lossy": false,
  "preprocessing": {
    "augment_clipped_annotations": 0,
    "augment_dropped_annotations": 0,
    "clipped_annotations": 0,
    "dropped_annotations": 0,
    "mapping": [
      {
        "exported_sha256": "cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd",
        "file": "a/abababababababababababababababababababababababababababababababab-aug1.jpg",
        "source_content_hash": "abababababababababababababababababababababababababababababababab",
        "variant": 1
      }
    ],
    "pillow_version": "11.3.0",
    "recipe_hash": "cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd",
    "recipe_name": "flip",
    "spec": {
      "steps": [{"kind": "augment", "op": "hflip"}],
      "target": null,
      "variants_per_asset": 1
    }
  },
  "release_id": "6f1c2b9e-3d4a-4f5e-8a7b-9c0d1e2f3a4b",
  "target": null,
  "untagged_assets": 0
}
"""


def _plan(variant: int, content_hash: str = SOURCE) -> ExportPlan:
    return ExportPlan(
        content_hash=content_hash,
        variant=variant,
        draws=sample_plan(SPEC, content_hash=content_hash, variant=variant).draws,
    )


def _row(variant: int, content_hash: str = SOURCE) -> ExportFileMapping:
    return ExportFileMapping(
        file=f"{content_hash}-aug{variant}.jpg",
        source_content_hash=content_hash,
        exported_sha256="ef" * 32,
        variant=variant,
    )


def _report(**update: object) -> ExportReport:
    preprocessing = ExportPreprocessing(
        recipe_name="flip",
        spec=SPEC,
        recipe_hash=recipe_hash(SPEC),
        pillow_version="12.0.0",
        mapping=(_row(1), _row(2)),
        plans=(_plan(1), _plan(2)),
        drivers=DRIVERS,
    ).model_copy(update=update)
    return ExportReport(
        report_version=REPORT_VERSION,
        compatibility=EXPORT_COMPATIBILITY,
        preprocessing=preprocessing,
    )


def _raw(report: ExportReport) -> str:
    return json.dumps(report.document(), sort_keys=True)


# --- reading ------------------------------------------------------------------


def test_a_legacy_report_reads_as_version_1_with_every_later_field_empty() -> None:
    report = read_export_report(LEGACY)

    assert report.report_version == 1
    assert report.compatibility.format_name == "yolov8"
    assert report.compatibility.release_id == UUID("6f1c2b9e-3d4a-4f5e-8a7b-9c0d1e2f3a4b")
    preprocessing = report.preprocessing
    assert preprocessing is not None
    assert preprocessing.pillow_version == "11.3.0"
    assert [row.file for row in preprocessing.mapping] == [f"a/{SOURCE}-aug1.jpg"]
    assert (preprocessing.plans, preprocessing.sources, preprocessing.drivers) == ((), (), ())
    assert preprocessing.steps == ()


def test_a_legacy_report_without_a_recipe_reads_with_no_preprocessing() -> None:
    document = json.loads(LEGACY)
    document["preprocessing"] = None

    report = read_export_report(json.dumps(document).encode())

    assert (report.report_version, report.preprocessing) == (1, None)


def test_a_current_report_reads_back_into_the_value_that_wrote_it() -> None:
    report = _report()

    raw = _raw(report)

    assert json.loads(raw)["report_version"] == REPORT_VERSION == MOSAIC_VERSION == 6
    assert "balance" not in json.loads(raw)["preprocessing"]
    assert read_export_report(raw) == report


def test_a_version_2_report_reads_and_still_replays_its_plans() -> None:
    document = _report().document()
    document["report_version"] = 2

    report = read_export_report(json.dumps(document))

    assert (report.report_version, report.preprocessing.balance) == (2, None)  # type: ignore[union-attr]
    assert replay_export_report(report, HERE).outcome is ReplayOutcome.MATCH


BALANCED = SPEC.model_copy(update={"balance": ClassBalance(policy=BalancePolicy.UNIFORM)})


def _balanced(given: int) -> ExportReport:
    plans = tuple(
        ExportPlan(
            content_hash=SOURCE,
            variant=k,
            draws=sample_plan(BALANCED, content_hash=SOURCE, variant=k).draws,
        )
        for k in (1, 2)
    )
    return _report(
        spec=BALANCED,
        recipe_hash=recipe_hash(BALANCED),
        plans=plans,
        sources=(ExportSource(content_hash=SOURCE, asset_ids=(UUID(int=1),), variants=given),),
        balance=BalanceReport(
            policy=BalancePolicy.UNIFORM,
            variants=given,
            images=1,
            classes=(BalancedClass(label_class="car", before=1, after=1 + given, target=3),),
        ),
    )


def test_a_balanced_report_reads_back_with_its_counts_and_replays_by_them() -> None:
    report = _balanced(2)
    raw = _raw(report)

    assert json.loads(raw)["preprocessing"]["balance"]["classes"] == [
        {"label_class": "car", "before": 1, "after": 3, "target": 3}
    ]
    assert read_export_report(raw) == report
    assert replay_export_report(report, HERE).outcome is ReplayOutcome.MATCH


def test_a_balanced_report_whose_source_records_no_count_is_a_mismatch() -> None:
    honest = _balanced(2)
    assert honest.preprocessing is not None
    stripped = honest.preprocessing.model_copy(
        update={"sources": (ExportSource(content_hash=SOURCE, asset_ids=(UUID(int=1),)),)}
    )

    result = replay_export_report(honest.model_copy(update={"preprocessing": stripped}), HERE)

    assert result.outcome is ReplayOutcome.MISMATCH
    assert [one.variant for one in result.mismatches] == [1, 2]


def test_a_plan_past_the_count_a_balance_gave_its_source_is_a_mismatch() -> None:
    result = replay_export_report(_balanced(1), HERE)

    assert result.outcome is ReplayOutcome.MISMATCH
    assert [(one.variant, one.replayed) for one in result.mismatches] == [(2, None)]


def test_a_report_from_a_newer_build_is_refused_with_its_version() -> None:
    document = _report().document()
    document["report_version"] = REPORT_VERSION + 1

    with pytest.raises(ExportReportVersionUnsupported) as caught:
        read_export_report(json.dumps(document))

    assert error_code(caught.value) == "EXPORT_REPORT_VERSION_UNSUPPORTED"
    assert error_detail(caught.value) == {
        "report_version": REPORT_VERSION + 1,
        "supported_version": REPORT_VERSION,
    }


def test_a_document_that_is_not_a_report_is_refused() -> None:
    for raw in (
        "{not json",
        b"\xff\xfe",
        "[]",
        json.dumps({"report_version": 1}),
        json.dumps({**json.loads(LEGACY), "report_version": "2"}),
        json.dumps({**json.loads(LEGACY), "report_version": True}),
        json.dumps({**json.loads(LEGACY), "report_version": 0}),
        json.dumps({**json.loads(LEGACY), "unknown": 1}),
    ):
        with pytest.raises(ExportReportUnreadable) as caught:
            read_export_report(raw)
            pytest.fail(f"{raw!r} was accepted")

        assert type(caught.value) is ExportReportUnreadable, raw
        assert error_code(caught.value) == "EXPORT_REPORT_UNREADABLE", raw


def test_a_document_nested_past_the_recursion_limit_is_refused() -> None:
    for where in (
        "root",
        "inside",
    ):
        deep = "[" * 100_000 + "]" * 100_000
        raw = deep if where == "root" else LEGACY.replace('"classes": []', f'"classes": {deep}')

        with pytest.raises(ExportReportUnreadable):
            read_export_report(raw)
            pytest.fail(f"{where!r} was accepted")


def test_a_refusal_summarises_the_problem_without_quoting_the_input() -> None:
    secret = "do-not-echo-" + "x" * 40
    document = json.loads(LEGACY)
    document["compatible"] = secret
    document["excluded_assets"] = secret

    with pytest.raises(ExportReportUnreadable) as caught:
        read_export_report(json.dumps(document))

    message = str(caught.value)
    assert "do-not-echo" not in message
    assert "2 problem(s)" in message
    assert "compatible" in message


# --- replaying ----------------------------------------------------------------


def test_a_report_replays_as_a_match_in_the_environment_that_wrote_it() -> None:
    result = replay_export_report(_report(), HERE)

    assert result.outcome is ReplayOutcome.MATCH
    assert (result.plans_checked, result.mismatches, result.environment) == (2, (), ())
    assert result.recipe_hash_matches


def test_a_tampered_parameter_is_a_mismatch_naming_the_plan() -> None:
    honest = _plan(2)
    hflip, brightness = honest.draws
    assert isinstance(brightness, BrightnessContrastDraw)
    tampered = honest.model_copy(
        update={"draws": (hflip, brightness.model_copy(update={"brightness": 1.0}))}
    )
    report = _report(plans=(_plan(1), tampered))

    result = replay_export_report(report, HERE)

    assert result.outcome is ReplayOutcome.MISMATCH
    (mismatch,) = result.mismatches
    assert (mismatch.content_hash, mismatch.variant) == (SOURCE, 2)
    assert (mismatch.recorded, mismatch.replayed) == (tampered, honest)


def test_a_variant_the_spec_does_not_declare_is_a_mismatch_with_nothing_replayed() -> None:
    beyond = _plan(3)
    report = _report(mapping=(_row(1), _row(2), _row(3)), plans=(_plan(1), _plan(2), beyond))

    result = replay_export_report(report, HERE)

    assert result.outcome is ReplayOutcome.MISMATCH
    assert [(one.variant, one.replayed) for one in result.mismatches] == [(3, None)]


def test_a_written_variant_without_a_plan_is_a_mismatch() -> None:
    result = replay_export_report(_report(plans=(_plan(1),)), HERE)

    assert result.outcome is ReplayOutcome.MISMATCH
    assert result.missing_plans == (PlanKey(content_hash=SOURCE, variant=2),)
    assert result.mismatches == ()


def test_empty_plans_beside_written_variants_is_a_mismatch_not_a_match() -> None:
    result = replay_export_report(_report(plans=()), HERE)

    assert result.outcome is ReplayOutcome.MISMATCH
    assert [one.variant for one in result.missing_plans] == [1, 2]
    assert result.plans_checked == 0


def test_a_plan_named_twice_is_a_mismatch() -> None:
    result = replay_export_report(_report(plans=(_plan(1), _plan(2), _plan(2))), HERE)

    assert result.outcome is ReplayOutcome.MISMATCH
    assert result.duplicate_plans == (PlanKey(content_hash=SOURCE, variant=2),)
    assert (result.mismatches, result.missing_plans) == ((), ())


def test_a_plan_for_a_variant_the_export_did_not_write_is_a_mismatch() -> None:
    other = "12" * 32

    result = replay_export_report(_report(plans=(_plan(1), _plan(2), _plan(1, other))), HERE)

    assert result.outcome is ReplayOutcome.MISMATCH
    assert result.unexpected_plans == (PlanKey(content_hash=other, variant=1),)


def test_a_recipe_that_wrote_no_variants_replays_as_a_match_with_nothing_checked() -> None:
    result = replay_export_report(_report(mapping=(), plans=()), HERE)

    assert result.outcome is ReplayOutcome.MATCH
    assert result.plans_checked == 0


def test_a_recipe_hash_the_spec_does_not_produce_is_a_mismatch() -> None:
    result = replay_export_report(_report(recipe_hash="0" * 64), HERE)

    assert result.outcome is ReplayOutcome.MISMATCH
    assert not result.recipe_hash_matches
    assert result.mismatches == ()


def test_another_codec_is_an_environment_difference_not_a_mismatch() -> None:
    result = replay_export_report(_report(), HERE.model_copy(update={"pillow_version": "11.0.0"}))

    assert result.outcome is ReplayOutcome.ENVIRONMENT_DIFFERS
    assert result.mismatches == ()
    assert result.environment == (
        EnvironmentDifference(subject="pillow", recorded="12.0.0", current="11.0.0"),
    )


def test_another_or_a_missing_driver_is_an_environment_difference() -> None:
    elsewhere = ExportEnvironment(
        pillow_version="12.0.0",
        drivers=(ExportDriver(step_kind="augment", name="drivers.Augment", version="2.0"),),
    )

    result = replay_export_report(_report(), elsewhere)

    assert result.outcome is ReplayOutcome.ENVIRONMENT_DIFFERS
    assert result.environment == (
        EnvironmentDifference(
            subject="driver:augment", recorded="drivers.Augment 1.0", current="drivers.Augment 2.0"
        ),
        EnvironmentDifference(subject="driver:resize", recorded="drivers.Resize 1.0", current=None),
    )


def test_a_mismatch_outranks_an_environment_difference_and_keeps_it() -> None:
    report = _report(recipe_hash="0" * 64)

    result = replay_export_report(report, HERE.model_copy(update={"pillow_version": "11.0.0"}))

    assert result.outcome is ReplayOutcome.MISMATCH
    assert [one.subject for one in result.environment] == ["pillow"]


def test_a_legacy_report_or_one_without_a_recipe_has_nothing_to_replay() -> None:
    legacy = replay_export_report(read_export_report(LEGACY), HERE)
    bare = replay_export_report(_report().model_copy(update={"preprocessing": None}), HERE)

    assert legacy.outcome is bare.outcome is ReplayOutcome.UNRECORDED
    assert legacy.plans_checked == 0


def test_a_report_written_before_consent_required_derives_it() -> None:
    for version in (
        None,
        2,
    ):
        for compatible, lossy, expected in (
            (True, False, False),
            (True, True, True),
            (False, False, True),
            (False, True, True),
        ):
            document = json.loads(LEGACY)
            document["compatible"] = compatible
            document["format_is_lossy"] = lossy
            if version is not None:
                document["report_version"] = version

            report = read_export_report(json.dumps(document))

            assert report.compatibility.consent_required is expected, (
                version,
                compatible,
                lossy,
                expected,
            )


def test_every_registered_op_replays_from_its_written_report() -> None:
    for op in list(AugmentOp):
        spec = RecipeSpec(target=None, steps=(AugmentStep(op=op),), variants_per_asset=2)
        if recipe_reads_donors(spec):
            first, *rest = (_composed(spec, one, k) for one in TRAIN for k in (1, 2))
            report = _composed_report(spec, (first, *rest))
            retagged = first.draws[0].model_copy(update={"version": 2})
            swapped = _composed_report(
                spec, (first.model_copy(update={"draws": (retagged,)}), *rest)
            )
        else:
            objects = OBJECTS if recipe_reads_labels(spec) else None
            first, second = (
                ExportPlan(
                    content_hash=SOURCE,
                    variant=k,
                    objects=objects,
                    draws=sample_plan(spec, content_hash=SOURCE, variant=k, objects=objects).draws,
                )
                for k in (1, 2)
            )
            digest = None if objects is None else objects.digest()
            rows = (
                _row(1).model_copy(update={"objects": digest}),
                _row(2).model_copy(update={"objects": digest}),
            )
            recorded = {"spec": spec, "recipe_hash": recipe_hash(spec), "mapping": rows}
            report = _report(**recorded, plans=(first, second))
            retagged = first.draws[0].model_copy(update={"version": 2})
            swapped = _report(
                **recorded, plans=(first.model_copy(update={"draws": (retagged,)}), second)
            )

        read = read_export_report(_raw(report))

        assert read == report, op
        assert replay_export_report(read, HERE).outcome is ReplayOutcome.MATCH, op
        tampered = replay_export_report(read_export_report(_raw(swapped)), HERE)
        assert tampered.outcome is ReplayOutcome.MISMATCH, op
        assert [(one.content_hash, one.variant) for one in tampered.mismatches] == [(SOURCE, 1)], op


@pytest.mark.parametrize("stranger", ["held-out", "unpicked"])
def test_a_composed_plan_naming_donors_its_seed_did_not_choose_is_a_mismatch(
    stranger: str,
) -> None:
    spec = RecipeSpec(target=None, steps=(AugmentStep(op=AugmentOp.MOSAIC),), variants_per_asset=2)
    first, *rest = (_composed(spec, one, k) for one in TRAIN for k in (1, 2))
    assert first.mosaic is not None
    chosen = {one.content_hash for one in first.mosaic.donors}
    (unpicked,) = set(TRAIN) - chosen - {SOURCE}
    swapped_in = HELD_OUT if stranger == "held-out" else unpicked
    donors = (
        MosaicDonor(content_hash=swapped_in, width=TRAIN.get(swapped_in, 48), height=48),
        *first.mosaic.donors[1:],
    )
    forged = _planned(spec, SOURCE, 1, first.mosaic.model_copy(update={"donors": donors}))

    assert replay_export_report(_composed_report(spec, (first, *rest)), HERE).outcome is (
        ReplayOutcome.MATCH
    )
    # The mapping row is rewritten with the plan, so only the donor choice can catch it.
    replay = replay_export_report(_composed_report(spec, (forged, *rest)), HERE)
    assert replay.outcome is ReplayOutcome.MISMATCH
    assert [(one.content_hash, one.variant, one.replayed) for one in replay.mismatches] == [
        (SOURCE, 1, None)
    ]
    assert (replay.missing_plans, replay.unexpected_plans) == ((), ())


def test_a_draws_values_are_scalars_named_by_their_path() -> None:
    spec = RecipeSpec(
        target=None,
        steps=(
            AugmentStep(op=AugmentOp.RANDOM_CROP),
            AugmentStep(op=AugmentOp.COARSE_DROPOUT, params={"holes": 2}),
        ),
        variants_per_asset=1,
    )
    crop, dropout = sample_plan(spec, content_hash=SOURCE, variant=1).draws

    assert set(draw_values(crop)) == {"window.x", "window.y", "window.width", "window.height"}
    assert {"holes.2.width", "fill"} <= set(draw_values(dropout))
    assert draw_values(crop)["window.x"] == crop.window.x  # type: ignore[union-attr]


def test_one_image_under_two_labellings_replays_as_two_variants_not_a_duplicate() -> None:
    spec = RecipeSpec(
        target=None, steps=(AugmentStep(op=AugmentOp.OBJECT_SAFE_CROP),), variants_per_asset=1
    )
    other = ObjectSnapshot(width=64, height=48, boxes=((1.0, 1.0, 5.0, 5.0),))
    plans = tuple(
        ExportPlan(
            content_hash=SOURCE,
            variant=1,
            objects=objects,
            draws=sample_plan(spec, content_hash=SOURCE, variant=1, objects=objects).draws,
        )
        for objects in (OBJECTS, other)
    )
    rows = tuple(
        _row(1).model_copy(update={"file": f"{n}.jpg", "objects": plan.objects_digest})
        for n, plan in enumerate(plans)
    )
    report = _report(spec=spec, recipe_hash=recipe_hash(spec), plans=plans, mapping=rows)

    replayed = replay_export_report(read_export_report(_raw(report)), HERE)

    assert replayed.outcome is ReplayOutcome.MATCH
    assert (replayed.plans_checked, replayed.duplicate_plans) == (2, ())


def test_the_written_version_follows_the_recipe_not_the_variants_it_wrote() -> None:
    reads = RecipeSpec(
        target=None, steps=(AugmentStep(op=AugmentOp.OBJECT_SAFE_CROP),), variants_per_asset=1
    )
    unread = _report(spec=reads, recipe_hash=recipe_hash(reads), plans=(), mapping=())
    legacy = _report()

    composes = RecipeSpec(
        target=None, steps=(AugmentStep(op=AugmentOp.MOSAIC),), variants_per_asset=1
    )
    mosaic = _report(spec=composes, recipe_hash=recipe_hash(composes), plans=(), mapping=())

    assert ExportReport.written(EXPORT_COMPATIBILITY, mosaic.preprocessing).report_version == 6
    assert ExportReport.written(EXPORT_COMPATIBILITY, unread.preprocessing).report_version == 4
    assert ExportReport.written(EXPORT_COMPATIBILITY, legacy.preprocessing).report_version == 3
    assert ExportReport.written(EXPORT_COMPATIBILITY, None).report_version == 3


# --- a class selection ----------------------------------------------------------

SELECTED = ClassSelectionAccounting(
    exclude=("car",),
    exported_classes=("sign",),
    excluded_classes=(ExcludedClass(name="car", annotations=2, assets=1),),
    removed_annotations=2,
    affected_assets=1,
)


def test_only_a_report_recording_a_selection_is_written_at_its_version() -> None:
    plain = ExportReport.written(EXPORT_COMPATIBILITY, None)
    selected = ExportReport.written(
        EXPORT_COMPATIBILITY.model_copy(update={"class_selection": SELECTED}), None
    )

    assert plain.report_version == OBJECTS_VERSION - 1
    assert "class_selection" not in plain.document()
    assert selected.report_version == CLASS_SELECTION_VERSION == REPORT_VERSION - 1
    assert selected.document()["class_selection"]["exclude"] == ["car"]
    assert read_export_report(json.dumps(selected.document())) == selected


def test_a_version_4_report_without_a_selection_still_reads() -> None:
    document = ExportReport.written(EXPORT_COMPATIBILITY, None).document()
    document["report_version"] = OBJECTS_VERSION

    report = read_export_report(json.dumps(document))

    assert (report.report_version, report.compatibility.class_selection) == (OBJECTS_VERSION, None)
