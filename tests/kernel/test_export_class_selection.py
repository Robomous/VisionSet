"""An export of some of a release's frozen classes (#1659)."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.kernel.test_export_seam import (
    AUGMENTED,
    CROP_DOWN,
    ImageWriter,
    MarkingDriver,
    drivers_of,
)
from tests.kernel.test_release_service import SIGN, Fixture, _BoxesOnly

from visionset.kernel import (
    ExportSourceUnreadable,
    InvalidClassSelection,
    LossyExportNotConsented,
)
from visionset.kernel.domain import (
    CLASS_SELECTION_VERSION,
    MANIFEST_VERSION,
    OBJECTS_VERSION,
    Annotation,
    AugmentOp,
    AugmentStep,
    BalancePolicy,
    BboxGeometry,
    ClassBalance,
    ClassSelection,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    ManifestObservation,
    ManifestTrack,
    PolygonGeometry,
    Release,
    ReplayOutcome,
    SplitRecipe,
    apply_class_selection,
    canonical_bytes,
    read_export_report,
    sha256_hex,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.services import EXPORT_REPORT_FILENAME, replay_report
from visionset.kernel.services.release_service import _selected, _split_of

CAR = LabelClass(name="car", geometries=(GeometryType.BBOX,))
TRUCK = LabelClass(name="truck", geometries=(GeometryType.BBOX,))
LANE = LabelClass(name="lane", geometries=(GeometryType.POLYGON,))
SPLIT = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=7)
#: A sign on every asset, a car on the first two, a truck on the third.
DRAWING: dict[int, tuple[str, ...]] = {
    0: ("sign", "car"),
    1: ("sign", "car"),
    2: ("sign", "truck"),
    3: ("sign",),
    4: ("sign",),
}


def _label(asset_id: UUID, name: str) -> Annotation:
    geometry = (
        PolygonGeometry(points=[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)])
        if name == "lane"
        else BboxGeometry(x=1.0, y=2.0, width=30.0, height=40.0)
    )
    return Annotation(
        asset_id=asset_id,
        label_class=name,
        schema_version=1,
        geometry=geometry,
        provenance="human",
    )


def _released(
    fixture: Fixture,
    *,
    classes: tuple[LabelClass, ...] = (SIGN, CAR, TRUCK),
    drawing: dict[int, tuple[str, ...]] = DRAWING,
    split: SplitRecipe | None = None,
) -> Release:
    fixture.schemas.create_version(fixture.project.id, list(classes))
    batch = fixture.batches.create(fixture.project.id, "first", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for position, asset_id in enumerate(fixture.asset_ids):
        names = drawing.get(position, ())
        if names:
            fixture.annotations.add(job.id, [_label(asset_id, name) for name in names])
        else:
            fixture.jobs.mark(job.id, asset_id, "annotated")
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)
    return fixture.releases.publish(fixture.dataset_id, "v1", split=split)


@pytest.fixture
def fixture(tmp_path: Path):
    made = Fixture(tmp_path)
    yield made
    made.close()


# --- the value ---------------------------------------------------------------


def test_equal_requests_are_equal_values() -> None:
    first = ClassSelection.of(exclude=[" car", "truck", "car"])
    second = ClassSelection(exclude=("truck", "car"))

    assert first == second
    assert first.exclude == ("car", "truck")
    assert ClassSelection().is_unfiltered and not first.is_unfiltered


@pytest.mark.parametrize(
    ("include", "exclude", "message"),
    [
        (["car"], ["truck"], "not both"),
        ([" "], [], "blank"),
        ([], [""], "blank"),
    ],
    ids=["both-policies", "blank-include", "blank-exclude"],
)
def test_a_malformed_request_is_refused_with_the_code(
    include: list[str], exclude: list[str], message: str
) -> None:
    with pytest.raises(InvalidClassSelection, match=message) as caught:
        ClassSelection.of(include=include, exclude=exclude)
    assert error_code(caught.value) == "INVALID_CLASS_SELECTION"


def test_resolution_keeps_the_frozen_order_whatever_the_request_order() -> None:
    classes = (TRUCK, SIGN, CAR)

    kept = ClassSelection.of(include=["car", "truck"]).resolve(classes)
    removed = ClassSelection.of(exclude=["car", "truck"]).resolve(classes)

    assert (kept.retained, kept.excluded) == (("truck", "car"), ("sign",))
    assert (removed.retained, removed.excluded) == (("sign",), ("truck", "car"))


def test_an_unknown_name_is_refused_naming_it_and_the_frozen_classes() -> None:
    with pytest.raises(InvalidClassSelection) as caught:
        ClassSelection.of(exclude=["bus", "car"]).resolve((SIGN, CAR))
    assert "'bus'" in str(caught.value)
    assert "it declares 'sign', 'car'" in str(caught.value)


def test_a_selection_leaving_no_class_is_refused() -> None:
    with pytest.raises(InvalidClassSelection, match="leaves no class"):
        ClassSelection.of(exclude=["sign", "car"]).resolve((SIGN, CAR))


# --- applying it to a manifest ------------------------------------------------


def _annotation(name: str) -> ManifestAnnotation:
    return ManifestAnnotation(
        id=uuid4(),
        label_class=name,
        schema_version=1,
        geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
        provenance="human",
    )


def _tracked_manifest() -> Manifest:
    """Two frames of one clip, a car and a sign on each, each class tracked."""
    source = uuid4()
    frames = [
        (uuid4(), _annotation("car"), _annotation("sign"), _annotation("car")) for _ in range(2)
    ]
    assets = tuple(
        ManifestAsset(
            asset_id=asset_id,
            content_hash=f"{index:064x}",
            uri=f"/tmp/{index}.png",
            width=64,
            height=48,
            annotations=labels,
        )
        for index, (asset_id, *labels) in enumerate(frames)
    )

    def track(name: str, pick: int) -> ManifestTrack:
        return ManifestTrack(
            id=uuid4(),
            source_id=source,
            label_class=name,
            observations=tuple(
                ManifestObservation(
                    position=position,
                    timestamp=float(position),
                    asset_id=frame[0],
                    annotation_id=frame[pick].id,
                )
                for position, frame in enumerate(frames)
            ),
        )

    return Manifest(
        manifest_version=MANIFEST_VERSION,
        schema_version=1,
        classes=(SIGN, CAR),
        assets=assets,
        tracks=(track("car", 1), track("sign", 2)),
    )


def test_excluding_a_tracked_class_leaves_no_dangling_reference() -> None:
    manifest = _tracked_manifest()

    narrowed, accounting = apply_class_selection(
        manifest, ClassSelection.of(exclude=["car"]).resolve(manifest.classes)
    )

    assert [one.name for one in narrowed.classes] == ["sign"]
    assert [one.asset_id for one in narrowed.assets] == [one.asset_id for one in manifest.assets]
    assert {one.label_class for asset in narrowed.assets for one in asset.annotations} == {"sign"}
    assert [track.label_class for track in narrowed.tracks] == ["sign"]
    # Validating the bytes runs every reference check a stored manifest gets.
    assert Manifest.model_validate_json(canonical_bytes(narrowed)) == narrowed
    assert (accounting.removed_annotations, accounting.affected_assets) == (4, 2)
    assert accounting.removed_tracks == 1
    assert [(one.name, one.annotations, one.assets) for one in accounting.excluded_classes] == [
        ("car", 4, 2)
    ]
    assert accounting.exported_classes == ("sign",)


def test_applying_a_selection_leaves_the_manifest_it_was_given() -> None:
    manifest = _tracked_manifest()
    before = canonical_bytes(manifest)

    apply_class_selection(manifest, ClassSelection.of(exclude=["car"]).resolve(manifest.classes))

    assert canonical_bytes(manifest) == before


def test_removing_every_label_is_refused_and_an_unlabelled_release_is_not() -> None:
    manifest = _tracked_manifest()
    labelled = manifest.model_copy(update={"classes": (*manifest.classes, TRUCK)})
    every = ClassSelection.of(include=["truck"]).resolve(labelled.classes)

    with pytest.raises(InvalidClassSelection, match="removes every one"):
        apply_class_selection(labelled, every)
    unlabelled = Manifest(schema_version=1, classes=(SIGN, CAR))
    narrowed, accounting = apply_class_selection(
        unlabelled, ClassSelection.of(exclude=["car"]).resolve(unlabelled.classes)
    )
    assert [one.name for one in narrowed.classes] == ["sign"]
    assert accounting.removed_annotations == 0


# --- through the service ------------------------------------------------------


def test_excluding_an_unused_class_drops_it_from_the_vocabulary_only(fixture: Fixture) -> None:
    release = _released(fixture, drawing={0: ("sign",), 1: ("car",)})
    plugin = ImageWriter()

    result = fixture.releases.export(
        release.id,
        plugin,
        fixture.root.parent / "out",
        class_selection=ClassSelection.of(exclude=["truck"]),
    )

    assert plugin.handed is not None
    assert [one.name for one in plugin.handed.classes] == ["sign", "car"]
    assert plugin.handed.annotation_count == 2
    selected = result.compatibility.class_selection
    assert selected is not None
    assert [(one.name, one.annotations) for one in selected.excluded_classes] == [("truck", 0)]
    assert (selected.removed_annotations, selected.affected_assets) == (0, 0)


def test_excluding_a_class_removes_its_labels_and_keeps_every_asset(fixture: Fixture) -> None:
    release = _released(fixture)
    plugin = ImageWriter()
    dest = fixture.root.parent / "out"
    chosen = ClassSelection.of(exclude=["car"])

    checked = fixture.releases.check_export(release.id, plugin, class_selection=chosen)
    result = fixture.releases.export(release.id, plugin, dest, class_selection=chosen)

    handed = plugin.handed
    assert handed is not None
    assert len(handed.assets) == len(fixture.asset_ids)
    assert {one.label_class for asset in handed.assets for one in asset.annotations} == {
        "sign",
        "truck",
    }
    assert [one.name for one in handed.classes] == ["sign", "truck"]
    compatibility = result.compatibility
    assert compatibility == checked
    assert (compatibility.compatible, compatibility.consent_required) == (True, False)
    assert compatibility.excluded_annotations == compatibility.excluded_assets == 0
    assert [row.label_class for row in compatibility.classes] == ["sign", "truck"]
    selected = compatibility.class_selection
    assert selected is not None
    assert (selected.include, selected.exclude) == ((), ("car",))
    assert selected.exported_classes == ("sign", "truck")
    assert [(one.name, one.annotations, one.assets) for one in selected.excluded_classes] == [
        ("car", 2, 2)
    ]
    assert (selected.removed_annotations, selected.affected_assets) == (2, 2)
    assert result.source_annotation_count == 6


def test_an_include_list_writes_what_the_matching_exclusion_writes(fixture: Fixture) -> None:
    release = _released(fixture)
    kept, removed = ImageWriter(), ImageWriter()
    out = fixture.root.parent

    fixture.releases.export(
        release.id, kept, out / "a", class_selection=ClassSelection.of(include=["truck", "sign"])
    )
    fixture.releases.export(
        release.id, removed, out / "b", class_selection=ClassSelection.of(exclude=["car"])
    )

    assert kept.handed == removed.handed
    assert sorted(p.name for p in (out / "a" / "labels").iterdir()) == sorted(
        p.name for p in (out / "b" / "labels").iterdir()
    )


@pytest.mark.parametrize(
    ("chosen", "message"),
    [
        (ClassSelection(exclude=("bus",)), "'bus'"),
        (ClassSelection(include=("bus", "car")), "'bus'"),
        (ClassSelection(exclude=("sign", "car", "truck", "lane")), "leaves no class"),
        (ClassSelection(include=("lane",)), "removes every one"),
    ],
    ids=["unknown-exclude", "unknown-include", "no-class-left", "every-label-removed"],
)
def test_an_inapplicable_selection_is_refused_before_anything_is_written(
    fixture: Fixture, chosen: ClassSelection, message: str
) -> None:
    release = _released(fixture, classes=(SIGN, CAR, TRUCK, LANE))
    dest = fixture.root.parent / "out"

    for ask in (
        lambda: fixture.releases.check_export(release.id, ImageWriter(), class_selection=chosen),
        lambda: fixture.releases.require_export_consent(
            release.id, ImageWriter(), allow_lossy=True, class_selection=chosen
        ),
        lambda: fixture.releases.export(release.id, ImageWriter(), dest, class_selection=chosen),
    ):
        with pytest.raises(InvalidClassSelection, match=message):
            ask()
    assert not dest.exists()


def test_a_selection_resolves_against_the_frozen_classes_not_the_live_schema(
    fixture: Fixture,
) -> None:
    bus = LabelClass(name="bus", geometries=(GeometryType.BBOX,))
    release = _released(fixture, classes=(SIGN, CAR, TRUCK, bus))
    fixture.schemas.create_version(
        fixture.project.id,
        [SIGN, CAR, TRUCK, LabelClass(name="coach", geometries=(GeometryType.BBOX,))],
        allow_destructive=True,
    )

    checked = fixture.releases.check_export(
        release.id, ImageWriter(), class_selection=ClassSelection.of(exclude=["bus"])
    )
    assert checked.class_selection is not None
    assert [one.name for one in checked.class_selection.excluded_classes] == ["bus"]
    with pytest.raises(InvalidClassSelection, match="'coach'"):
        fixture.releases.check_export(
            release.id, ImageWriter(), class_selection=ClassSelection.of(exclude=["coach"])
        )


def test_the_folds_are_the_releases_own(fixture: Fixture) -> None:
    release = _released(fixture, split=SPLIT)
    manifest = fixture.releases.manifest(release.id)

    narrowed, _ = _selected(manifest, ClassSelection.of(exclude=["car", "truck"]))

    assert _split_of(release, narrowed) == fixture.releases.assignment(release.id)


def test_an_exclusion_is_not_a_loss_and_does_not_consent_to_one(fixture: Fixture) -> None:
    """A boxes-only format meeting polygons asks whatever else was excluded."""
    release = _released(
        fixture,
        classes=(SIGN, CAR, LANE),
        drawing={0: ("sign", "car", "lane"), 1: ("sign", "lane"), 2: ("car",)},
    )
    dest = fixture.root.parent / "out"

    with pytest.raises(LossyExportNotConsented) as caught:
        fixture.releases.export(
            release.id, _BoxesOnly(), dest, class_selection=ClassSelection.of(exclude=["car"])
        )
    assert not dest.exists()
    refused = caught.value.compatibility
    assert refused is not None and refused.class_selection is not None
    assert refused.excluded_annotations == 2

    without_lanes = fixture.releases.check_export(
        release.id, _BoxesOnly(), class_selection=ClassSelection.of(exclude=["lane"])
    )
    assert (without_lanes.compatible, without_lanes.consent_required) == (True, False)
    assert without_lanes.excluded_annotations == 0


def test_a_balance_and_the_recipe_count_only_the_retained_labels(fixture: Fixture) -> None:
    release = _released(fixture, split=SPLIT)
    balanced = AUGMENTED.model_copy(update={"balance": ClassBalance(policy=BalancePolicy.UNIFORM)})
    drivers = drivers_of(MarkingDriver())
    chosen = ClassSelection.of(exclude=["car"])

    whole = fixture.releases.assess_recipe(release.id, ImageWriter(), balanced, drivers=drivers)
    narrowed = fixture.releases.assess_recipe(
        release.id, ImageWriter(), balanced, drivers=drivers, class_selection=chosen
    )
    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        fixture.root.parent / "out",
        recipe=balanced,
        drivers=drivers,
        class_selection=chosen,
    )

    assert whole.balance is not None and narrowed.balance is not None
    assert "car" in {one.label_class for one in whole.balance.classes}
    assert "car" not in {one.label_class for one in narrowed.balance.classes}
    assert whole.counts is not None and narrowed.counts is not None
    assert narrowed.counts.augmented_files == result.augmented_file_count
    assert whole.counts.augmented_files != narrowed.counts.augmented_files
    assert result.preprocessing is not None
    assert result.preprocessing.balance == narrowed.balance
    resolution = fixture.releases.recipe_compatibility(
        release.id, ImageWriter(), balanced, class_selection=chosen
    )
    assert resolution == narrowed.resolution


def test_the_report_records_the_selection_and_replays(fixture: Fixture) -> None:
    release = _released(fixture, split=SPLIT)
    reads_labels = AUGMENTED.model_copy(
        update={"steps": (*AUGMENTED.steps[:1], AugmentStep(op=AugmentOp.OBJECT_SAFE_CROP))}
    )
    drivers = drivers_of(MarkingDriver())
    dest = fixture.root.parent / "out"

    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        dest,
        recipe=reads_labels,
        drivers=drivers,
        class_selection=ClassSelection.of(exclude=["car"]),
    )

    raw = (dest / EXPORT_REPORT_FILENAME).read_bytes()
    report = read_export_report(raw)
    assert report.report_version == CLASS_SELECTION_VERSION
    assert report.compatibility == result.compatibility
    assert report.compatibility.class_selection is not None
    assert report.compatibility.class_selection.selection == ClassSelection(exclude=("car",))
    assert json.loads(raw)["class_selection"]["exclude"] == ["car"]
    assert replay_report(raw, drivers).outcome is ReplayOutcome.MATCH


def test_an_unfiltered_export_writes_the_bytes_it_always_did(fixture: Fixture) -> None:
    release = _released(fixture)
    out = fixture.root.parent

    fixture.releases.export(release.id, ImageWriter(), out / "plain")
    fixture.releases.export(
        release.id, ImageWriter(), out / "empty", class_selection=ClassSelection()
    )

    plain = (out / "plain" / EXPORT_REPORT_FILENAME).read_bytes()
    assert (out / "empty" / EXPORT_REPORT_FILENAME).read_bytes() == plain
    document = json.loads(plain)
    assert "class_selection" not in document
    assert document["report_version"] == OBJECTS_VERSION - 1


def test_the_release_is_never_changed(fixture: Fixture) -> None:
    release = _released(fixture)
    before = fixture.blob_path(release.manifest_hash).read_bytes()

    fixture.releases.export(
        release.id,
        ImageWriter(),
        fixture.root.parent / "out",
        class_selection=ClassSelection.of(exclude=["car"]),
    )

    after = fixture.blob_path(release.manifest_hash).read_bytes()
    assert after == before
    assert sha256_hex(after) == release.manifest_hash
    assert fixture.releases.manifest(release.id).annotation_count == 8


def test_a_cropping_recipe_keeps_the_selection_in_every_report(fixture: Fixture) -> None:
    release = _released(fixture)
    chosen = ClassSelection.of(exclude=["car"])
    dest = fixture.root.parent / "out"

    with pytest.raises(LossyExportNotConsented) as caught:
        fixture.releases.require_export_consent(
            release.id, ImageWriter(), allow_lossy=False, recipe=CROP_DOWN, class_selection=chosen
        )
    checked = fixture.releases.check_export(
        release.id, ImageWriter(), recipe=CROP_DOWN, class_selection=chosen
    )
    result = fixture.releases.export(
        release.id,
        ImageWriter(),
        dest,
        allow_lossy=True,
        recipe=CROP_DOWN,
        drivers=drivers_of(MarkingDriver()),
        class_selection=chosen,
    )

    assert checked.degraded_annotations == 6
    assert caught.value.compatibility == checked == result.compatibility
    assert checked.class_selection is not None
    assert checked.class_selection.selection == chosen
    report = read_export_report((dest / EXPORT_REPORT_FILENAME).read_bytes())
    assert report.report_version == CLASS_SELECTION_VERSION
    assert report.compatibility.class_selection == checked.class_selection


def test_an_export_left_writing_no_label_is_refused_with_both_counts(fixture: Fixture) -> None:
    release = _released(
        fixture,
        classes=(SIGN, LANE),
        drawing={0: ("sign", "lane"), 1: ("sign",), 2: ("lane",), 3: ("sign",)},
    )
    chosen = ClassSelection.of(exclude=["sign"])

    checked = fixture.releases.check_export(release.id, _BoxesOnly(), class_selection=chosen)
    with pytest.raises(ExportSourceUnreadable) as caught:
        fixture.releases.require_export_consent(
            release.id, _BoxesOnly(), allow_lossy=True, class_selection=chosen
        )

    assert checked.refusal is not None
    assert "none of the 2 label(s) the class selection keeps of the 5 release 'v1' holds" in (
        checked.refusal
    )
    assert str(caught.value) == checked.refusal
    assert checked.class_selection is not None
    assert checked.class_selection.selection == chosen
    whole = fixture.releases.check_export(release.id, _BoxesOnly())
    assert whole.refusal is None


def test_a_balance_target_on_an_excluded_class_is_refused(fixture: Fixture) -> None:
    release = _released(fixture, split=SPLIT)
    aimed = AUGMENTED.model_copy(
        update={"balance": ClassBalance(policy=BalancePolicy.CLASS_TARGET, targets={"car": 9})}
    )
    chosen = ClassSelection.of(exclude=["car"])
    drivers = drivers_of(MarkingDriver())
    dest = fixture.root.parent / "out"

    for attempt in (
        lambda: fixture.releases.check_export(
            release.id, ImageWriter(), recipe=aimed, class_selection=chosen
        ),
        lambda: fixture.releases.assess_recipe(
            release.id, ImageWriter(), aimed, drivers=drivers, class_selection=chosen
        ),
        lambda: fixture.releases.export(
            release.id, ImageWriter(), dest, recipe=aimed, drivers=drivers, class_selection=chosen
        ),
    ):
        with pytest.raises(InvalidClassSelection, match="balance targets 'car'"):
            attempt()
    assert not dest.exists()
    kept = fixture.releases.assess_recipe(
        release.id,
        ImageWriter(),
        aimed,
        drivers=drivers,
        class_selection=ClassSelection.of(exclude=["truck"]),
    )
    assert kept.balance is not None
    assert "truck" not in {one.label_class for one in kept.balance.classes}
