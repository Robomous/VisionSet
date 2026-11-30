"""Leakage across folds: what a split recipe keeps together, and what it reports.

Identical bytes are one picture however many assets hold them, and a declared
group is one scene however many frames it has. Either reaching two folds is
train/test contamination, so both must hold transitively: a duplicate that
bridges two labels joins the two groups.
"""

from __future__ import annotations

import json
import random
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    SPLIT_MANIFEST_VERSION,
    BboxGeometry,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    SplitAssignment,
    SplitGrouping,
    SplitRecipe,
    assign_split,
    canonical_bytes,
    manifest_version_for,
    manifest_within,
    sha256_hex,
    split_diagnostics,
    split_report,
)

GROUPED = SplitGrouping.GROUP_LABEL
SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))


def _asset(
    content: str, *, group: str | None = None, asset_id: UUID | None = None
) -> ManifestAsset:
    return ManifestAsset(
        asset_id=asset_id or uuid4(),
        content_hash=sha256_hex(content.encode()),
        uri=f"/data/{content}.png",
        group_label=group,
    )


def _scene(label: str, frames: int) -> list[ManifestAsset]:
    return [_asset(f"{label}/{frame}", group=label) for frame in range(frames)]


def _loose(count: int, prefix: str = "loose") -> list[ManifestAsset]:
    return [_asset(f"{prefix}/{index}") for index in range(count)]


def _fold_of(folds: SplitAssignment) -> dict[UUID, str]:
    return {
        asset_id: name
        for name, members in (("train", folds.train), ("val", folds.val), ("test", folds.test))
        for asset_id in members
    }


def _folds_holding(folds: SplitAssignment, assets: list[ManifestAsset]) -> set[str]:
    fold_of = _fold_of(folds)
    return {fold_of[asset.asset_id] for asset in assets}


def _recipe(seed: int, *, grouped: bool = True) -> SplitRecipe:
    return SplitRecipe(
        train=0.6, val=0.2, test=0.2, seed=seed, group_by=GROUPED if grouped else None
    )


# --- identical bytes and declared groups, merged transitively -----------------


def test_identical_bytes_under_two_labels_join_the_two_groups() -> None:
    first, second = _scene("scene-a", 4), _scene("scene-b", 4)
    bridge = _asset("scene-a/0", group="scene-b")
    others = [asset for n in range(8) for asset in _scene(f"other-{n}", 3)]
    assets = [*first, *second, bridge, *others]
    for seed in range(40):
        folds = assign_split(_recipe(seed), assets)
        assert len(_folds_holding(folds, [*first, *second, bridge])) == 1, seed


def test_an_unlabelled_twin_follows_its_labelled_original() -> None:
    scene = _scene("scene-a", 5)
    twin = _asset("scene-a/0")
    assets = [*scene, twin, *_loose(20)]
    for seed in range(40):
        folds = assign_split(_recipe(seed), assets)
        assert len(_folds_holding(folds, [*scene, twin])) == 1, seed


def test_a_chain_of_bytes_and_labels_is_one_unit() -> None:
    """A shares bytes with B, B shares a label with C, C shares bytes with D."""
    a = _asset("one", group="x")
    x_frame = _asset("x/1", group="x")
    b = _asset("one", group="y")
    c = _asset("two", group="y")
    d = _asset("two")
    e = _asset("three", group="z")
    f = _asset("three", group="w")
    g = _asset("three")
    assets = [a, x_frame, b, c, d, e, f, g, *_loose(20)]
    for seed in range(40):
        folds = assign_split(_recipe(seed), assets)
        assert len(_folds_holding(folds, [a, x_frame, b, c, d])) == 1, seed
        assert len(_folds_holding(folds, [e, f, g])) == 1, seed


@pytest.mark.parametrize("grouped", [False, True])
def test_exact_duplicates_never_straddle_a_fold(grouped: bool) -> None:
    """Adjacency alone let a fold boundary land between two copies of one picture."""
    pairs = [(_asset(f"pair/{n}"), _asset(f"pair/{n}")) for n in range(12)]
    assets = [*(one for pair in pairs for one in pair), *_loose(7)]
    for seed in range(40):
        folds = assign_split(_recipe(seed, grouped=grouped), assets)
        for pair in pairs:
            assert len(_folds_holding(folds, list(pair))) == 1, seed


def test_a_duplicate_adds_no_unit_so_the_cut_over_the_originals_is_unchanged() -> None:
    """An unlabelled duplicate unit keeps the key of its first member."""
    originals = [_asset(f"a{n}", asset_id=UUID(int=n + 1)) for n in range(12)]
    copy = _asset("a3", asset_id=UUID(int=100))
    for seed in range(20):
        recipe = _recipe(seed, grouped=False)
        before = assign_split(recipe, originals)
        after = assign_split(recipe, [*originals, copy])
        for fold in ("train", "val", "test"):
            expected = [
                one
                for member in getattr(before, fold)
                for one in ((member, copy.asset_id) if member == UUID(int=4) else (member,))
            ]
            assert list(getattr(after, fold)) == expected, seed


def test_a_unit_with_one_label_keeps_its_key_when_a_twin_joins_it() -> None:
    scenes = [asset for n in range(6) for asset in _scene(f"s{n}", 3)]
    twin = _asset("s2/1")
    for seed in range(20):
        before = assign_split(_recipe(seed), scenes)
        after = assign_split(_recipe(seed), [*scenes, twin])
        fold_before = _fold_of(before)
        fold_after = _fold_of(after)
        assert all(fold_after[a.asset_id] == fold_before[a.asset_id] for a in scenes), seed
        assert fold_after[twin.asset_id] == fold_before[scenes[7].asset_id]


def test_a_bridged_unit_is_keyed_by_its_smallest_label() -> None:
    """Bridging "m" into "c" cuts exactly as if every member had carried "c"."""
    scenes = {label: _scene(label, 3) for label in ("a", "c", "f", "m", "q", "t", "x")}
    bridge = _asset("c/0", group="m")
    bridged = [asset for frames in scenes.values() for asset in frames] + [bridge]
    relabelled = [
        asset.model_copy(update={"group_label": "c"}) if asset.group_label == "m" else asset
        for asset in bridged
    ]
    for seed in range(20):
        assert assign_split(_recipe(seed), bridged) == assign_split(_recipe(seed), relabelled)


# --- determinism --------------------------------------------------------------


def _tangled() -> list[ManifestAsset]:
    return [
        *_scene("a", 3),
        *_scene("b", 2),
        _asset("a/1", group="b"),
        _asset("b/0"),
        _asset("dup"),
        _asset("dup"),
        _asset("dup", group="c"),
        *_scene("c", 2),
        *_loose(9),
    ]


def test_the_merged_split_does_not_depend_on_the_order_assets_arrive_in() -> None:
    assets = _tangled()
    shuffler = random.Random(1315)
    for seed in range(10):
        expected = assign_split(_recipe(seed), assets)
        for _ in range(10):
            permuted = assets[:]
            shuffler.shuffle(permuted)
            assert assign_split(_recipe(seed), permuted) == expected
            assert split_diagnostics(_recipe(seed), permuted) == split_diagnostics(
                _recipe(seed), assets
            )


def test_the_merged_split_reproduces_over_fresh_ids() -> None:
    """Content and labels decide the cut; ids only order copies of one picture."""
    assets = _tangled()
    again = [asset.model_copy(update={"asset_id": uuid4()}) for asset in assets]
    content = {a.asset_id: (a.content_hash, a.group_label) for a in [*assets, *again]}
    for seed in range(10):
        first, second = assign_split(_recipe(seed), assets), assign_split(_recipe(seed), again)
        for fold in ("train", "val", "test"):
            held = sorted((content[i] for i in getattr(first, fold)), key=str)
            assert held == sorted((content[i] for i in getattr(second, fold)), key=str)


# --- what the cut reports -----------------------------------------------------


def test_the_report_agrees_with_the_folds_it_describes() -> None:
    assets = _tangled()
    for seed in range(10):
        folds = assign_split(_recipe(seed), assets)
        report = split_diagnostics(_recipe(seed), assets)
        assert (report.train.assets, report.val.assets, report.test.assets) == (
            len(folds.train),
            len(folds.val),
            len(folds.test),
        )


def test_the_report_counts_units_merges_bridges_and_unlabelled_assets() -> None:
    report = split_diagnostics(_recipe(0), _tangled())
    # Units: {a, b, b's twin, a/1 bridge}, {dup x3, c}, and nine loose assets.
    assert report.train.units + report.val.units + report.test.units == 11
    assert report.merged_by_content == 4
    assert report.bridged_labels == 2
    assert report.unlabelled_assets == 12
    plain = split_diagnostics(_recipe(0, grouped=False), _tangled())
    assert plain.unlabelled_assets == 0
    assert plain.bridged_labels == 0
    assert plain.merged_by_content == 4


def test_too_few_units_for_three_folds_reports_the_empty_ones() -> None:
    report = split_diagnostics(SplitRecipe(train=0.8, val=0.1, test=0.1), _loose(2))
    assert report.train.assets == 2
    assert report.empty_folds == ("val", "test")


def test_a_fold_with_no_fraction_is_not_reported_empty() -> None:
    report = split_diagnostics(SplitRecipe(train=1.0, val=0.0, test=0.0), _loose(5))
    assert report.empty_folds == ()


def test_everything_in_one_group_lands_in_one_fold_and_says_so() -> None:
    recipe = SplitRecipe(train=0.8, val=0.1, test=0.1, group_by=GROUPED)
    report = split_diagnostics(recipe, _scene("only", 50))
    assert (report.train.assets, report.train.units) == (50, 1)
    assert report.empty_folds == ("val", "test")


def test_one_giant_group_makes_the_requested_ratios_unreachable() -> None:
    """The fractions hold over units; the report shows how far the assets drift."""
    recipe = SplitRecipe(train=0.8, val=0.1, test=0.1, seed=3, group_by=GROUPED)
    assets = [*_scene("giant", 100), *(a for n in range(9) for a in _scene(f"g{n}", 1))]
    report = split_diagnostics(recipe, assets)
    assert (report.train.units, report.val.units, report.test.units) == (8, 1, 1)
    assert report.train.assets + report.val.assets + report.test.assets == 109
    assert max(report.train.assets, report.val.assets, report.test.assets) >= 100


def test_unknown_provenance_is_counted_when_grouping_was_asked_for() -> None:
    assets = _loose(6)
    recipe = SplitRecipe(train=0.5, val=0.25, test=0.25, group_by=GROUPED)
    grouped = split_diagnostics(recipe, assets)
    assert grouped.unlabelled_assets == 6
    assert grouped.bridged_labels == 0 and grouped.merged_by_content == 0
    plain = split_diagnostics(SplitRecipe(train=0.5, val=0.25, test=0.25), assets)
    assert plain.unlabelled_assets == 0


def test_the_report_of_nothing_is_every_fraction_empty() -> None:
    report = split_diagnostics(SplitRecipe(train=0.8, val=0.1, test=0.1), [])
    assert report.empty_folds == ("train", "val", "test")


# --- the recipe travels inside the manifest -----------------------------------


def _fixed(index: int) -> ManifestAsset:
    return ManifestAsset(
        asset_id=UUID(int=index + 1),
        content_hash=sha256_hex(f"a{index}".encode()),
        uri=f"/data/a{index}.png",
    )


def test_a_manifest_without_a_split_keeps_its_version_and_its_hash() -> None:
    """Golden, from the build before the recipe entered the manifest."""
    assets = [_fixed(i) for i in range(12)]
    manifest = Manifest(
        manifest_version=manifest_version_for(assets, split=None),
        schema_version=1,
        assets=assets,
        split=None,
    )
    assert manifest.manifest_version == 3
    assert b"split" not in canonical_bytes(manifest)
    assert sha256_hex(canonical_bytes(manifest)) == (
        "d358238e33eace37a820d00cf6693fde906bc32a7b4a57f04c165f41a79dc5e1"
    )


def test_a_split_needs_the_split_manifest_version_and_round_trips() -> None:
    assets = [_fixed(i) for i in range(3)]
    recipe = SplitRecipe(train=0.7, val=0.15, test=0.15, seed=7, group_by=GROUPED)
    assert manifest_version_for(assets, split=recipe) == SPLIT_MANIFEST_VERSION
    with pytest.raises(ValidationError, match="carries no split recipe"):
        Manifest(
            manifest_version=SPLIT_MANIFEST_VERSION - 1,
            schema_version=1,
            assets=assets,
            split=recipe,
        )
    manifest = Manifest(
        manifest_version=SPLIT_MANIFEST_VERSION, schema_version=1, assets=assets, split=recipe
    )
    document = json.loads(canonical_bytes(manifest))
    assert document["split"] == {
        "group_by": "group_label",
        "seed": 7,
        "test": 0.15,
        "train": 0.7,
        "val": 0.15,
    }
    assert Manifest.model_validate_json(canonical_bytes(manifest)) == manifest


def test_two_recipes_over_one_content_are_two_manifests() -> None:
    assets = [_fixed(i) for i in range(3)]

    def hashed(recipe: SplitRecipe) -> str:
        built = Manifest(
            manifest_version=SPLIT_MANIFEST_VERSION, schema_version=1, assets=assets, split=recipe
        )
        return sha256_hex(canonical_bytes(built))

    assert hashed(SplitRecipe(train=0.8, val=0.1, test=0.1, seed=1)) != hashed(
        SplitRecipe(train=0.8, val=0.1, test=0.1, seed=2)
    )


def test_a_narrowed_manifest_keeps_its_recipe() -> None:
    assets = tuple(_fixed(i) for i in range(3))
    recipe = SplitRecipe(train=0.8, val=0.1, test=0.1)
    manifest = Manifest(schema_version=1, classes=(SIGN,), assets=assets, split=recipe)
    assert manifest_within(manifest, assets[:1]).split == recipe


# --- the report per fold ------------------------------------------------------


def _labelled(
    content: str, *classes: str, group: str | None = None, asset_id: UUID | None = None
) -> ManifestAsset:
    return _asset(content, group=group, asset_id=asset_id).model_copy(
        update={
            "annotations": tuple(
                ManifestAnnotation(
                    id=uuid4(),
                    label_class=name,
                    schema_version=1,
                    geometry=BboxGeometry(x=1, y=1, width=2, height=2),
                    provenance="human",
                )
                for name in classes
            )
        }
    )


def _codes(report: object) -> list[str]:
    return [warning.code for warning in report.warnings]  # type: ignore[attr-defined]


def test_the_report_counts_assets_units_and_annotations_per_class_in_every_fold() -> None:
    assets = [
        *(_labelled(f"a{n}", "sign", "car") for n in range(6)),
        *(_labelled(f"b{n}", "sign") for n in range(4)),
    ]
    recipe = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=5)
    report = split_report(recipe, assets)
    folds = assign_split(recipe, assets)
    for name in ("train", "val", "test"):
        fold = getattr(report, name)
        assert fold.assets == len(getattr(folds, name))
        assert set(fold.annotations) == {"car", "sign"}
    assert sum(getattr(report, n).annotations["sign"] for n in ("train", "val", "test")) == 10
    assert sum(getattr(report, n).annotations["car"] for n in ("train", "val", "test")) == 6
    assert report.assets == 10
    assert (report.train.units, report.val.units, report.test.units) == (6, 2, 2)
    assert (report.train.requested, report.val.requested) == (0.6, 0.2)
    assert report.train.actual == report.train.assets / 10


def test_a_class_a_fold_lacks_is_listed_with_a_zero() -> None:
    assets = [*(_labelled(f"s{n}", "sign") for n in range(8)), _labelled("rare", "car")]
    report = split_report(SplitRecipe(train=0.8, val=0.1, test=0.1), assets)
    zeros = [n for n in ("train", "val", "test") if getattr(report, n).annotations["car"] == 0]
    assert len(zeros) == 2


def test_a_clean_cut_raises_no_warning() -> None:
    assets = [*(_labelled(f"s{n}", "sign", "car") for n in range(20))]
    assert split_report(SplitRecipe(train=0.6, val=0.2, test=0.2), assets).warnings == ()


def test_an_empty_fold_with_a_fraction_is_warned_about() -> None:
    report = split_report(SplitRecipe(train=0.8, val=0.1, test=0.1), _loose(2))
    assert _codes(report) == ["empty_fold", "empty_fold"]
    assert "val" in report.warnings[0].message and "test" in report.warnings[1].message


def test_a_grouped_recipe_over_unlabelled_assets_says_it_cut_per_asset() -> None:
    recipe = SplitRecipe(train=0.6, val=0.2, test=0.2, group_by=GROUPED)
    assert _codes(split_report(recipe, _loose(10))) == ["no_group_labels"]
    assert _codes(split_report(recipe, [])) == ["empty_fold"] * 3


def test_a_partly_labelled_dataset_is_not_called_unlabelled() -> None:
    recipe = SplitRecipe(train=0.6, val=0.2, test=0.2, group_by=GROUPED)
    assert "no_group_labels" not in _codes(split_report(recipe, [*_scene("s", 3), *_loose(9)]))


def test_identical_bytes_are_reported_as_merged_and_as_bridging_labels() -> None:
    assets = [*_scene("a", 4), *_scene("b", 4), _asset("a/0", group="b"), *_loose(10)]
    report = split_report(_recipe(1), assets)
    assert "labels_bridged" in _codes(report)
    assert "duplicates_merged" in _codes(report)
    assert report.bridged_labels == 2
    assert report.merged_by_content == 1


def test_plain_duplicates_are_merged_without_bridging() -> None:
    assets = [*_loose(10), _asset("loose/3")]
    report = split_report(_recipe(1, grouped=False), assets)
    assert _codes(report) == ["duplicates_merged"]


def test_a_class_missing_from_a_fold_is_warned_only_when_a_cut_could_have_placed_it() -> None:
    sign = [_labelled(f"s{n}", "sign") for n in range(60)]
    recipe = SplitRecipe(train=0.8, val=0.1, test=0.1, seed=2)

    rare = [*sign, *(_labelled(f"c{n}", "car") for n in range(4))]
    report = split_report(recipe, rare)
    (warning,) = [w for w in report.warnings if w.code == "class_missing_from_fold"]
    assert "'car'" in warning.message and "4 units" in warning.message
    assert "absent from the" in warning.message and "only" in warning.message

    for units in (1, 3):
        few = [*sign, *(_labelled(f"c{n}", "car") for n in range(units))]
        assert "class_missing_from_fold" not in _codes(split_report(recipe, few))


def test_a_class_in_one_unit_of_many_assets_is_not_reported_missing() -> None:
    sign = [_labelled(f"s{n}", "sign") for n in range(60)]
    car = [_labelled(f"c{n}", "car", group="one") for n in range(8)]
    recipe = SplitRecipe(train=0.8, val=0.1, test=0.1, group_by=GROUPED)
    assert "class_missing_from_fold" not in _codes(split_report(recipe, [*sign, *car]))


def test_a_tiny_fraction_is_never_printed_as_zero_percent() -> None:
    report = split_report(SplitRecipe(train=0.996, val=0.002, test=0.002), _loose(2))
    messages = [w.message for w in report.warnings if w.code == "empty_fold"]
    assert messages and all("asked for 0.2% " in m for m in messages)
    half = split_report(SplitRecipe(train=0.5, val=0.25, test=0.25), [])
    assert "asked for 50% " in half.warnings[0].message


def test_the_report_makes_one_pass_over_the_annotations() -> None:
    """Class counts were rescanned once per class: 300 classes took half a minute at 100k assets."""
    import time

    classes = [f"c{n}" for n in range(300)]
    assets = [
        _labelled(f"a{n}", *(classes[(n * 7 + k) % 300] for k in range(5))) for n in range(20_000)
    ]
    recipe = SplitRecipe(train=0.8, val=0.1, test=0.1)
    started = time.perf_counter()
    report = split_report(recipe, assets)
    elapsed = time.perf_counter() - started
    assert sum(report.train.annotations.values()) > 0
    assert elapsed < 3.0, elapsed


def test_a_fold_with_no_fraction_is_not_blamed_for_missing_classes() -> None:
    assets = [
        *(_labelled(f"s{n}", "sign") for n in range(10)),
        *(_labelled(f"c{n}", "car") for n in range(10)),
    ]
    report = split_report(SplitRecipe(train=0.5, val=0.5, test=0.0), assets)
    assert report.test.assets == 0
    assert "class_missing_from_fold" not in _codes(report)


def test_the_report_does_not_depend_on_the_order_assets_arrive_in() -> None:
    assets = [*_tangled(), *(_labelled(f"l{n}", "sign") for n in range(5))]
    shuffler = random.Random(7)
    expected = split_report(_recipe(3), assets)
    for _ in range(10):
        permuted = assets[:]
        shuffler.shuffle(permuted)
        assert split_report(_recipe(3), permuted) == expected
