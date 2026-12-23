"""A depth map's recorded origin: who may write which, what an estimate may replace, and
what a release that excludes estimates holds (#1792)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError
from tests.kernel.test_depth import Rig, _raster
from tests.kernel.test_release_service import Fixture
from tests.kernel.test_release_tracks import _asset

from visionset.kernel import DepthNotFound, DepthWouldReplaceSupplied
from visionset.kernel.domain import (
    DEPTH_MANIFEST_VERSION,
    DEPTH_ORIGIN_MANIFEST_VERSION,
    DepthExclusion,
    DepthOrigin,
    Manifest,
    ManifestDepth,
    canonical_bytes,
    manifest_version_for,
)
from visionset.kernel.services import DepthService

MEASURED, IMPORTED, ESTIMATED = DepthOrigin.MEASURED, DepthOrigin.IMPORTED, DepthOrigin.ESTIMATED


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.close()


def _attach(
    rig: Rig, origin: DepthOrigin, fill: float, *, replace_supplied: bool = False
) -> DepthOrigin:
    if origin is ESTIMATED:
        attached = rig.depths.attach_estimate(
            rig.project.id,
            rig.image.id,
            _raster(fill=fill),
            source="model@" + "a" * 40,
            replace_supplied=replace_supplied,
        )
    else:
        attached = rig.depths.attach(
            rig.project.id, rig.image.id, _raster(fill=fill), origin=origin
        )
    return attached.depth.origin


def test_a_supplied_map_is_imported_unless_declared_measured(rig: Rig) -> None:
    assert rig.depths.attach(rig.project.id, rig.image.id, _raster()).depth.origin is IMPORTED
    assert _attach(rig, MEASURED, 3.0) is MEASURED
    assert rig.depths.get(rig.project.id, rig.image.id).origin is MEASURED


def test_a_supplied_map_is_never_recorded_as_an_estimate(rig: Rig) -> None:
    with pytest.raises(ValueError, match="attach_estimate"):
        rig.depths.attach(rig.project.id, rig.image.id, _raster(), origin=ESTIMATED)
    with pytest.raises(DepthNotFound):
        rig.depths.get(rig.project.id, rig.image.id)


def test_an_estimate_does_not_replace_a_supplied_map(rig: Rig) -> None:
    for held in (
        MEASURED,
        IMPORTED,
    ):
        _attach(rig, held, 3.0)

        with pytest.raises(DepthWouldReplaceSupplied, match=held.value):
            _attach(rig, ESTIMATED, 7.0)
            pytest.fail(f"{held!r} was accepted")
        with pytest.raises(DepthWouldReplaceSupplied):
            rig.depths.require_estimate_may_replace(rig.project.id, rig.image.id)
            pytest.fail(f"{held!r} was accepted")

        kept = rig.depths.get(rig.project.id, rig.image.id)
        assert (kept.origin, kept.min_depth_m) == (held, 3.0), held


def test_an_acknowledged_estimate_replaces_a_supplied_map(rig: Rig) -> None:
    for held in (
        MEASURED,
        IMPORTED,
    ):
        _attach(rig, held, 3.0)

        rig.depths.require_estimate_may_replace(rig.project.id, rig.image.id, replace_supplied=True)
        assert _attach(rig, ESTIMATED, 7.0, replace_supplied=True) is ESTIMATED, held
        assert rig.depths.get(rig.project.id, rig.image.id).min_depth_m == 7.0, held


def test_every_other_replacement_needs_no_acknowledgement(rig: Rig) -> None:
    for held, written in (
        (ESTIMATED, ESTIMATED),
        (ESTIMATED, MEASURED),
        (ESTIMATED, IMPORTED),
        (MEASURED, IMPORTED),
        (IMPORTED, MEASURED),
    ):
        _attach(rig, held, 3.0, replace_supplied=True)
        assert _attach(rig, written, 7.0) is written, (held, written)


def test_an_estimate_over_no_map_and_a_cleared_supplied_map_is_allowed(rig: Rig) -> None:
    rig.depths.require_estimate_may_replace(rig.project.id, rig.image.id)
    _attach(rig, MEASURED, 3.0)
    assert rig.depths.remove(rig.project.id, rig.image.id)
    assert _attach(rig, ESTIMATED, 7.0) is ESTIMATED


# --- the manifest --------------------------------------------------------------


def _depth(origin: DepthOrigin | None) -> ManifestDepth:
    return ManifestDepth(
        content_hash="e" * 64,
        valid_pixel_count=3,
        min_depth_m=1.0,
        max_depth_m=2.0,
        origin=origin,
    )


def test_a_stated_origin_needs_version_17_and_a_version_16_document_keeps_its_bytes() -> None:
    legacy = _asset(1, 0).model_copy(update={"depth": _depth(None)})
    stated = _asset(1, 0).model_copy(update={"depth": _depth(MEASURED)})

    assert manifest_version_for((legacy,)) == DEPTH_MANIFEST_VERSION
    assert manifest_version_for((stated,)) == DEPTH_ORIGIN_MANIFEST_VERSION
    old = Manifest(manifest_version=DEPTH_MANIFEST_VERSION, schema_version=1, assets=(legacy,))
    assert b"origin" not in canonical_bytes(old)
    assert canonical_bytes(Manifest.model_validate_json(canonical_bytes(old))) == canonical_bytes(
        old
    )
    with pytest.raises(ValidationError, match="version 17"):
        Manifest(manifest_version=DEPTH_MANIFEST_VERSION, schema_version=1, assets=(stated,))
    new = Manifest(
        manifest_version=DEPTH_ORIGIN_MANIFEST_VERSION, schema_version=1, assets=(stated,)
    )
    assert b'"origin":"measured"' in canonical_bytes(new)


def test_an_exclusion_record_needs_version_17() -> None:
    asset = _asset(1, 0)
    excluded = DepthExclusion(asset_ids=(asset.asset_id,))

    assert manifest_version_for((asset,), excluded_estimated_depth=excluded) == 17
    with pytest.raises(ValidationError, match="version 17"):
        Manifest(
            manifest_version=DEPTH_MANIFEST_VERSION,
            schema_version=1,
            assets=(asset,),
            excluded_estimated_depth=excluded,
        )


# --- publishing ----------------------------------------------------------------


def _estimated_and_measured(fixture: Fixture) -> UUID:
    depths = DepthService(fixture.workspace)
    estimate, sensor = fixture.asset_ids[0], fixture.asset_ids[1]
    depths.attach_estimate(
        fixture.project.id, estimate, _raster(640, 480, 4.0), source="model@" + "a" * 40
    )
    depths.attach(fixture.project.id, sensor, _raster(640, 480, 2.0), origin=MEASURED)
    return fixture.ready()


def test_a_release_states_each_map_origin(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=3)
    dataset_id = _estimated_and_measured(fixture)

    release = fixture.releases.publish(dataset_id, "v1")
    manifest = fixture.releases.manifest(release.id)

    origins = {a.asset_id: a.depth.origin for a in manifest.assets if a.depth is not None}
    assert origins == {fixture.asset_ids[0]: ESTIMATED, fixture.asset_ids[1]: MEASURED}
    assert manifest.manifest_version == DEPTH_ORIGIN_MANIFEST_VERSION
    assert manifest.excluded_estimated_depth is None
    assert release.excluded_estimated_depth_count == 0
    fixture.close()


def test_a_release_excluding_estimates_holds_only_supplied_depth_and_says_so(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, assets=3)
    dataset_id = _estimated_and_measured(fixture)

    release = fixture.releases.publish(dataset_id, "measured-only", exclude_estimated_depth=True)
    manifest = fixture.releases.manifest(release.id)

    carrying = {a.asset_id: a.depth.origin for a in manifest.assets if a.depth is not None}
    assert carrying == {fixture.asset_ids[1]: MEASURED}
    assert len(manifest.assets) == 3
    assert manifest.excluded_estimated_depth == DepthExclusion(asset_ids=(fixture.asset_ids[0],))
    assert release.excluded_estimated_depth_count == 1
    assert fixture.releases.get(release.id).excluded_estimated_depth_count == 1
    assert fixture.releases.verify(release.id).ok
    fixture.close()


def test_excluding_estimates_from_a_release_holding_none_changes_nothing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, assets=2)
    DepthService(fixture.workspace).attach(
        fixture.project.id, fixture.asset_ids[0], _raster(640, 480, 2.0), origin=MEASURED
    )
    dataset_id = fixture.ready()

    plain = fixture.releases.publish(dataset_id, "plain")
    excluding = fixture.releases.publish(dataset_id, "excluding", exclude_estimated_depth=True)

    assert excluding.manifest_hash == plain.manifest_hash
    assert excluding.excluded_estimated_depth_count == 0
    fixture.close()
