"""The release artifact itself: canonical bytes, and the split recipe over them.

Nothing here touches a workspace. Both things being checked are pure — a manifest
serializes the same way twice or it does not, and a recipe cuts a set the same way
twice or it does not — so they are tested where they live rather than through a
service that would only add ceremony.
"""

from __future__ import annotations

import json
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel import UnserializableManifest
from visionset.kernel.domain import (
    GROUPED_MANIFEST_VERSION,
    MANIFEST_VERSION,
    BboxGeometry,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    PolylineGeometry,
    SplitAssignment,
    SplitGrouping,
    SplitRecipe,
    assign_split,
    canonical_bytes,
    manifest_version_for,
    sha256_hex,
)

SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))
BOX = BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0)


def _annotation(**overrides: object) -> ManifestAnnotation:
    fields: dict[str, object] = {
        "id": uuid4(),
        "label_class": "sign",
        "schema_version": 1,
        "geometry": BOX,
        "provenance": "human",
    }
    return ManifestAnnotation.model_validate(fields | overrides)


def _asset(seed: str, *, annotations: tuple[ManifestAnnotation, ...] = ()) -> ManifestAsset:
    return ManifestAsset(
        asset_id=uuid4(),
        content_hash=sha256_hex(seed.encode()),
        uri=f"/tmp/{seed}.png",
        annotations=annotations,
    )


def _manifest(*assets: ManifestAsset) -> Manifest:
    return Manifest(schema_version=1, classes=(SIGN,), assets=assets)


# --- what the bytes are, and what they are not --------------------------------


def test_two_manifests_built_from_the_same_content_serialize_to_the_same_bytes() -> None:
    assets = tuple(_asset(f"a{index}") for index in range(4))
    assert canonical_bytes(_manifest(*assets)) == canonical_bytes(_manifest(*assets))


def test_the_manifest_bytes_do_not_depend_on_the_order_the_assets_are_given_in() -> None:
    """Which batch an asset arrived in must not decide the artifact's identity."""
    assets = tuple(_asset(f"a{index}") for index in range(4))
    assert canonical_bytes(_manifest(*assets)) == canonical_bytes(_manifest(*reversed(assets)))


def test_a_manifest_puts_its_assets_in_content_order_whatever_it_was_handed() -> None:
    assets = tuple(_asset(f"a{index}") for index in range(6))
    manifest = _manifest(*reversed(assets))
    assert [asset.content_hash for asset in manifest.assets] == sorted(
        asset.content_hash for asset in assets
    )


def test_an_assets_labels_are_ordered_by_id_whatever_they_were_handed_in() -> None:
    labels = tuple(_annotation() for _ in range(5))
    asset = _asset("a", annotations=tuple(reversed(labels)))
    assert [str(a.id) for a in asset.annotations] == sorted(str(a.id) for a in labels)


def test_a_manifest_round_trips_through_its_own_canonical_bytes() -> None:
    manifest = _manifest(_asset("a", annotations=(_annotation(),)))
    rehydrated = Manifest.model_validate(json.loads(canonical_bytes(manifest)))
    assert rehydrated == manifest
    assert canonical_bytes(rehydrated) == canonical_bytes(manifest)


def test_a_manifest_carries_no_timestamp_no_tag_and_no_release_id() -> None:
    """This is the whole reason two publishes agree; it is worth pinning."""
    document = json.loads(canonical_bytes(_manifest(_asset("a"))))
    assert set(document) == {"manifest_version", "schema_version", "classes", "assets"}


def test_a_manifest_says_which_format_it_is_in() -> None:
    document = json.loads(canonical_bytes(_manifest(_asset("a"))))
    assert document["manifest_version"] == MANIFEST_VERSION


# A version-2 document exactly as the build before per-vertex visibility wrote it.
VERSION_2_DOCUMENT = (
    b'{"assets":[{"annotations":[{"attributes":{},"confidence":null,'
    b'"geometry":{"points":[[1.0,2.0],[3.0,40.0]],"type":"polyline"},'
    b'"id":"00000000-0000-0000-0000-000000000001","label_class":"lane","model_ref":null,'
    b'"provenance":"human","schema_version":1}],'
    b'"asset_id":"00000000-0000-0000-0000-0000000000aa","content_hash":"aa","height":null,'
    b'"uri":"/tmp/a.png","width":null}],'
    b'"classes":[{"attributes":[],"color":null,"geometries":["polyline"],"name":"lane"}],'
    b'"manifest_version":2,"schema_version":1}'
)


def test_a_version_two_document_loads_and_keeps_its_bytes() -> None:
    manifest = Manifest.model_validate_json(VERSION_2_DOCUMENT)
    assert manifest.manifest_version == 2
    (annotation,) = manifest.assets[0].annotations
    assert isinstance(annotation.geometry, PolylineGeometry)
    assert annotation.geometry.visibility is None
    # Equal bytes are an equal hash; asserting the hash too would only restate this.
    assert canonical_bytes(manifest) == VERSION_2_DOCUMENT


def test_a_polyline_without_visibility_serializes_exactly_as_before() -> None:
    line = PolylineGeometry(points=[(1.0, 2.0), (3.0, 40.0)])
    document = json.loads(
        canonical_bytes(_manifest(_asset("a", annotations=(_annotation(geometry=line),))))
    )
    assert document["assets"][0]["annotations"][0]["geometry"] == {
        "points": [[1.0, 2.0], [3.0, 40.0]],
        "type": "polyline",
    }


def test_per_vertex_visibility_round_trips_through_the_canonical_bytes() -> None:
    line = PolylineGeometry(points=[(1.0, 2.0), (3.0, 40.0)], visibility=(2, 1))
    manifest = _manifest(_asset("a", annotations=(_annotation(geometry=line),)))
    document = json.loads(canonical_bytes(manifest))
    assert document["assets"][0]["annotations"][0]["geometry"]["visibility"] == [2, 1]
    rehydrated = Manifest.model_validate(document)
    assert rehydrated == manifest
    assert canonical_bytes(rehydrated) == canonical_bytes(manifest)


def test_a_manifest_refuses_a_field_it_does_not_declare() -> None:
    with pytest.raises(ValidationError):
        Manifest.model_validate({"schema_version": 1, "published_at": "2026-07-27"})


def test_a_manifest_counts_the_labels_across_all_of_its_assets() -> None:
    manifest = _manifest(
        _asset("a", annotations=(_annotation(), _annotation())),
        _asset("b", annotations=(_annotation(),)),
        _asset("c"),
    )
    assert manifest.annotation_count == 3


def test_a_not_a_number_coordinate_is_refused_rather_than_written_as_invalid_json() -> None:
    """``json`` would emit the bare token ``NaN``, which no other tool can read."""
    nan_box = BboxGeometry.model_construct(x=float("nan"), y=2.0, width=3.0, height=4.0)
    manifest = _manifest(_asset("a", annotations=(_annotation(geometry=nan_box),)))
    with pytest.raises(UnserializableManifest, match="NaN or infinity"):
        canonical_bytes(manifest)


def test_text_utf8_cannot_encode_is_refused_and_located() -> None:
    manifest = _manifest(_asset("a", annotations=(_annotation(attributes={"sign": "x\ud800"}),)))
    with pytest.raises(UnserializableManifest, match=r"sign.*ud800"):
        canonical_bytes(manifest)


def test_attribute_values_are_ordered_by_key_and_not_by_insertion() -> None:
    """``sort_keys`` recurses, and ``attributes`` is the one dict in the document."""
    asset = _asset("a")
    ordered = _annotation(attributes={"alpha": "x", "beta": "y"})
    shuffled = _annotation(id=ordered.id, attributes={"beta": "y", "alpha": "x"})
    assert canonical_bytes(
        _manifest(asset.model_copy(update={"annotations": (ordered,)}))
    ) == canonical_bytes(_manifest(asset.model_copy(update={"annotations": (shuffled,)})))


def test_the_bytes_are_utf_eight_with_no_incidental_whitespace() -> None:
    manifest = Manifest(
        schema_version=1, classes=(LabelClass(name="señal", geometries=SIGN.geometries),)
    )
    raw = canonical_bytes(manifest)
    assert b"se\xc3\xb1al" in raw
    assert b", " not in raw and b": " not in raw


# --- the split recipe ---------------------------------------------------------


def test_a_split_recipe_whose_fractions_do_not_reach_one_is_refused() -> None:
    with pytest.raises(ValidationError, match="add up to 1.0"):
        SplitRecipe(train=0.5, val=0.2, test=0.2)


def test_a_seventy_fifteen_fifteen_recipe_is_accepted_despite_binary_floating_point() -> None:
    """``0.7 + 0.15 + 0.15`` is ``0.9999999999999999``; an equality test would fail."""
    assert SplitRecipe(train=0.7, val=0.15, test=0.15).train == 0.7


def test_a_recipe_seeds_itself_when_nobody_says_otherwise() -> None:
    assert SplitRecipe(train=1.0, val=0.0, test=0.0).seed == 0


def test_the_same_seed_assigns_the_same_split_twice() -> None:
    recipe = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=42)
    assets = [_asset(f"a{index}") for index in range(10)]
    assert assign_split(recipe, assets) == assign_split(recipe, assets)


def test_a_different_seed_assigns_a_different_split() -> None:
    assets = [_asset(f"a{index}") for index in range(20)]
    first = assign_split(SplitRecipe(train=0.6, val=0.2, test=0.2, seed=1), assets)
    second = assign_split(SplitRecipe(train=0.6, val=0.2, test=0.2, seed=2), assets)
    assert first != second


def test_the_split_does_not_depend_on_the_order_the_assets_are_passed_in() -> None:
    recipe = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=42)
    assets = [_asset(f"a{index}") for index in range(10)]
    assert assign_split(recipe, assets) == assign_split(recipe, list(reversed(assets)))


def test_the_split_counts_always_add_up_to_the_assets_it_was_given() -> None:
    recipe = SplitRecipe(train=0.7, val=0.15, test=0.15, seed=3)
    for size in range(0, 25):
        assets = [_asset(f"a{index}") for index in range(size)]
        folds = assign_split(recipe, assets)
        assert len(folds.train) + len(folds.val) + len(folds.test) == size


def test_no_asset_ever_lands_in_two_folds() -> None:
    recipe = SplitRecipe(train=0.5, val=0.25, test=0.25, seed=9)
    assets = [_asset(f"a{index}") for index in range(17)]
    folds = assign_split(recipe, assets)
    everywhere = [*folds.train, *folds.val, *folds.test]
    assert len(set(everywhere)) == len(everywhere) == len(assets)


def test_the_split_of_a_single_asset_puts_it_where_the_largest_fraction_is() -> None:
    """Flooring alone would give 0/0/0 and lose it."""
    (asset,) = assets = [_asset("only")]
    folds = assign_split(SplitRecipe(train=0.8, val=0.1, test=0.1), assets)
    assert folds.train == (asset.asset_id,)
    assert folds.val == () and folds.test == ()


def test_a_recipe_that_is_all_train_leaves_validation_and_test_empty() -> None:
    assets = [_asset(f"a{index}") for index in range(6)]
    folds = assign_split(SplitRecipe(train=1.0, val=0.0, test=0.0), assets)
    assert len(folds.train) == 6
    assert folds.val == () and folds.test == ()


def test_splitting_nothing_yields_three_empty_folds() -> None:
    folds = assign_split(SplitRecipe(train=0.8, val=0.1, test=0.1), [])
    assert folds.train == () and folds.val == () and folds.test == ()


def test_two_assets_with_the_same_content_land_next_to_each_other() -> None:
    """Duplicate bytes on both sides of a fold is the classic train/test leak.

    Keying on the content hash rather than the asset id is what stops it, and
    what that buys is stated exactly: the twins are *adjacent* in the ordering,
    so the only thing that can separate them is a fold boundary landing precisely
    between them. Asserting the adjacency is asserting the guarantee; asserting
    that they usually share a fold would be asserting a coin toss.
    """
    shared = sha256_hex(b"the same picture twice")
    twins = [
        ManifestAsset(asset_id=uuid4(), content_hash=shared, uri="/tmp/one.png"),
        ManifestAsset(asset_id=uuid4(), content_hash=shared, uri="/tmp/two.png"),
    ]
    assets = [*twins, *(_asset(f"a{index}") for index in range(8))]
    for seed in range(20):
        folds = assign_split(SplitRecipe(train=0.6, val=0.2, test=0.2, seed=seed), assets)
        ordering = [*folds.train, *folds.val, *folds.test]
        positions = sorted(ordering.index(twin.asset_id) for twin in twins)
        assert positions[1] - positions[0] == 1


def test_the_split_is_over_ids_the_manifest_actually_carries() -> None:
    assets = [_asset(f"a{index}") for index in range(5)]
    folds = assign_split(SplitRecipe(train=0.6, val=0.2, test=0.2), assets)
    assert set([*folds.train, *folds.val, *folds.test]) == {a.asset_id for a in assets}


def test_a_split_assignment_is_uuids_and_nothing_else() -> None:
    assets = [_asset("a")]
    folds = assign_split(SplitRecipe(train=1.0, val=0.0, test=0.0), assets)
    assert all(isinstance(value, UUID) for value in folds.train)


# --- grouping: a group never straddles a fold ---------------------------------

GROUPED = SplitGrouping.GROUP_LABEL


def _fixed(index: int, *, group: str | None = None) -> ManifestAsset:
    return ManifestAsset(
        asset_id=UUID(int=index + 1),
        content_hash=sha256_hex(f"a{index}".encode()),
        uri=f"/data/a{index}.png",
        group_label=group,
    )


def _scenes(sizes: dict[str, int]) -> list[ManifestAsset]:
    return [
        ManifestAsset(
            asset_id=uuid4(),
            content_hash=sha256_hex(f"{scene}/{frame}".encode()),
            uri=f"/data/{scene}/{frame}.pcd",
            group_label=scene,
        )
        for scene, size in sizes.items()
        for frame in range(size)
    ]


def _fold_of(folds: SplitAssignment) -> dict[UUID, str]:
    return {
        asset_id: name
        for name, members in (("train", folds.train), ("val", folds.val), ("test", folds.test))
        for asset_id in members
    }


def _folds_per_group(folds: SplitAssignment, assets: list[ManifestAsset]) -> dict[str, set[str]]:
    fold_of = _fold_of(folds)
    found: dict[str, set[str]] = {}
    for asset in assets:
        assert asset.group_label is not None
        found.setdefault(asset.group_label, set()).add(fold_of[asset.asset_id])
    return found


def test_an_ungrouped_recipe_serializes_to_the_bytes_it_always_did() -> None:
    """Golden, from the build before ``group_by`` existed: the stored recipe keeps its bytes."""
    recipe = SplitRecipe(train=0.7, val=0.15, test=0.15, seed=7)
    assert canonical_bytes(recipe) == b'{"seed":7,"test":0.15,"train":0.7,"val":0.15}'
    assert SplitRecipe.model_validate_json(canonical_bytes(recipe)) == recipe


def test_an_ungrouped_split_cuts_the_folds_it_always_did() -> None:
    """Golden, computed by the build before ``group_by`` existed, over fixed ids."""
    folds = assign_split(
        SplitRecipe(train=0.7, val=0.15, test=0.15, seed=7), [_fixed(i) for i in range(12)]
    )
    assert [u.int for u in folds.train] == [5, 3, 11, 12, 8, 7, 1, 9]
    assert [u.int for u in folds.val] == [10, 6]
    assert [u.int for u in folds.test] == [2, 4]


def test_a_manifest_of_unlabelled_assets_keeps_its_version_and_its_hash() -> None:
    """Golden, from the build before group labels: version 3, and the same digest."""
    assets = [_fixed(i) for i in range(12)]
    manifest = Manifest(
        manifest_version=manifest_version_for(assets), schema_version=1, assets=assets
    )
    assert manifest.manifest_version == 3
    assert b"group_label" not in canonical_bytes(manifest)
    assert sha256_hex(canonical_bytes(manifest)) == (
        "d358238e33eace37a820d00cf6693fde906bc32a7b4a57f04c165f41a79dc5e1"
    )


def test_a_labelled_asset_needs_the_grouped_manifest_version() -> None:
    labelled = [_fixed(0, group="scene-0061"), _fixed(1)]
    assert manifest_version_for(labelled) == GROUPED_MANIFEST_VERSION
    with pytest.raises(ValidationError, match="carries no group labels"):
        Manifest(manifest_version=5, schema_version=1, assets=labelled)
    manifest = Manifest(manifest_version=6, schema_version=1, assets=labelled)
    document = json.loads(canonical_bytes(manifest))
    assert sorted("group_label" in asset for asset in document["assets"]) == [False, True]
    assert {asset.get("group_label") for asset in document["assets"]} == {None, "scene-0061"}
    assert Manifest.model_validate_json(canonical_bytes(manifest)) == manifest


@pytest.mark.parametrize("label", ["", " scene", "scene\n"])
def test_a_group_label_is_a_name_with_no_surrounding_whitespace(label: str) -> None:
    with pytest.raises(ValidationError, match="group label"):
        _fixed(0, group=label)


def test_a_grouped_recipe_says_so_and_an_ungrouped_one_does_not() -> None:
    grouped = SplitRecipe(train=0.8, val=0.1, test=0.1, group_by=GROUPED)
    assert json.loads(canonical_bytes(grouped))["group_by"] == "group_label"
    assert "group_by" not in SplitRecipe(train=1.0, val=0.0, test=0.0).model_dump(mode="json")


def test_a_grouped_split_never_separates_a_group() -> None:
    assets = _scenes({f"scene-{n:04d}": 40 for n in range(10)})
    for seed in range(25):
        folds = assign_split(
            SplitRecipe(train=0.8, val=0.1, test=0.1, seed=seed, group_by=GROUPED), assets
        )
        assert all(len(found) == 1 for found in _folds_per_group(folds, assets).values())
        assert len(_fold_of(folds)) == len(assets)


def test_the_same_labels_without_group_by_are_cut_per_asset() -> None:
    """The label alone changes nothing: grouping is the recipe's to ask for."""
    assets = _scenes({f"scene-{n:04d}": 40 for n in range(10)})
    folds = assign_split(SplitRecipe(train=0.8, val=0.1, test=0.1, seed=3), assets)
    unlabelled = [asset.model_copy(update={"group_label": None}) for asset in assets]
    assert folds == assign_split(SplitRecipe(train=0.8, val=0.1, test=0.1, seed=3), unlabelled)
    assert any(len(found) > 1 for found in _folds_per_group(folds, assets).values())


def test_a_grouped_split_is_deterministic_and_order_independent() -> None:
    recipe = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=11, group_by=GROUPED)
    assets = _scenes({"a": 3, "b": 7, "c": 1, "d": 4, "e": 2})
    assert assign_split(recipe, assets) == assign_split(recipe, list(reversed(assets)))
    assert assign_split(recipe, assets) == assign_split(recipe, sorted(assets, key=str))


def test_a_grouped_split_reproduces_over_fresh_ids() -> None:
    """Content and labels decide the cut, so a re-ingest into a new project reproduces it."""
    recipe = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=5, group_by=GROUPED)
    assets = _scenes({"a": 3, "b": 7, "c": 1, "d": 4, "e": 2})
    again = [asset.model_copy(update={"asset_id": uuid4()}) for asset in assets]
    first, second = assign_split(recipe, assets), assign_split(recipe, again)
    by_hash = {asset.asset_id: asset.content_hash for asset in [*assets, *again]}
    for fold in ("train", "val", "test"):
        assert [by_hash[i] for i in getattr(first, fold)] == [
            by_hash[i] for i in getattr(second, fold)
        ]


def test_the_fractions_apply_to_groups_so_fold_sizes_are_approximate() -> None:
    """Ten groups under 0.7/0.15/0.15 are 7/2/1 groups, however many assets each holds."""
    sizes = {f"g{n}": size for n, size in enumerate([1, 2, 3, 5, 8, 13, 21, 34, 55, 89])}
    assets = _scenes(sizes)
    for seed in range(10):
        folds = assign_split(
            SplitRecipe(train=0.7, val=0.15, test=0.15, seed=seed, group_by=GROUPED), assets
        )
        per_group = _folds_per_group(folds, assets)
        counted = {
            fold: sum(1 for found in per_group.values() if fold in found)
            for fold in ("train", "val", "test")
        }
        assert counted == {"train": 7, "val": 2, "test": 1}
        assert len(folds.train) + len(folds.val) + len(folds.test) == len(assets)


@pytest.mark.parametrize(
    ("fractions", "fold"),
    [((0.8, 0.1, 0.1), "train"), ((1.0, 0.0, 0.0), "train"), ((0.0, 0.0, 1.0), "test")],
)
def test_a_single_group_lands_whole_in_the_largest_fold(
    fractions: tuple[float, float, float], fold: str
) -> None:
    assets = _scenes({"only": 400})
    train, val, test = fractions
    folds = assign_split(SplitRecipe(train=train, val=val, test=test, group_by=GROUPED), assets)
    assert len(getattr(folds, fold)) == 400
    assert sum(len(getattr(folds, name)) for name in ("train", "val", "test")) == 400


def test_an_all_train_grouped_recipe_and_an_empty_set() -> None:
    recipe = SplitRecipe(train=1.0, val=0.0, test=0.0, group_by=GROUPED)
    folds = assign_split(recipe, _scenes({"a": 2, "b": 3}))
    assert (len(folds.train), folds.val, folds.test) == (5, (), ())
    assert assign_split(recipe, []) == SplitAssignment()


def test_unlabelled_assets_stay_per_asset_beside_the_groups() -> None:
    labelled = _scenes({"a": 6, "b": 6})
    loose = [_fixed(i) for i in range(10)]
    recipe = SplitRecipe(train=0.5, val=0.25, test=0.25, seed=2, group_by=GROUPED)
    folds = assign_split(recipe, [*labelled, *loose])
    per_group = _folds_per_group(folds, labelled)
    assert all(len(found) == 1 for found in per_group.values())
    fold_of = _fold_of(folds)
    units = {
        fold: sum(1 for found in per_group.values() if fold in found)
        + sum(1 for asset in loose if fold_of[asset.asset_id] == fold)
        for fold in ("train", "val", "test")
    }
    assert units == {"train": 6, "val": 3, "test": 3}
    assert len(fold_of) == len(labelled) + len(loose)


def test_a_grouped_recipe_over_unlabelled_assets_cuts_the_ungrouped_folds() -> None:
    assets = [_fixed(i) for i in range(12)]
    plain = SplitRecipe(train=0.7, val=0.15, test=0.15, seed=7)
    grouped = plain.model_copy(update={"group_by": GROUPED})
    assert assign_split(grouped, assets) == assign_split(plain, assets)


def test_a_grouped_split_cuts_the_folds_it_cuts_today() -> None:
    """Golden for the grouped key, so a change to it is a decision rather than an accident."""
    assets = [_fixed(i, group=f"scene-{i % 4}") for i in range(12)]
    folds = assign_split(
        SplitRecipe(train=0.5, val=0.25, test=0.25, seed=7, group_by=GROUPED), assets
    )
    assert [u.int for u in folds.train] == [5, 1, 9, 3, 11, 7]
    assert [u.int for u in folds.val] == [10, 6, 2]
    assert [u.int for u in folds.test] == [12, 8, 4]
