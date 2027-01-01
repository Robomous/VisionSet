# usage: from visionset.kernel.domain import Manifest, Release, SplitRecipe
"""The Release: the one artifact in VisionSet that never changes.

Everything else here is alive. A Dataset gains assets and loses them, a schema
grows a version, a batch moves through its states. A Release is the opposite
kind of thing — the answer to "which bytes and which labels did we train on?",
fixed at the moment it was published and never revisited. An error in a release
is fixed by publishing another one, never by editing it.

Three decisions shape this module, and they are worth reading before changing
anything in it.

- **The manifest is a pure function of content.** Nothing time-, machine- or
  identity-specific goes inside it: no timestamp, no release id, no tag. That is
  what makes "publish twice from an unchanged dataset and the bytes agree" a
  property of the design rather than something to engineer, and it is why the
  generation metadata lives on :class:`Release` instead. A second consequence
  falls out for free: two releases with identical content name the same manifest
  blob, because a content-addressed store deduplicates them.
- **The manifest copies the labels, it does not point at them.** A
  :class:`ManifestAnnotation` carries the geometry and the attribute values as
  they were. Deleting the live ``Annotation`` afterwards cannot reach backwards
  into a published release.
- **Ordering is canonical, not historical.** Assets sort by content hash, labels
  by id. The order assets happened to be promoted in — which batch, which day —
  is an accident of how the trunk was built and has no business deciding what
  the artifact's bytes are.

The split recipe is stored, not materialized: ``{train, val, test, seed}`` is
three fractions and a number, plus an optional ``group_by``, and
:func:`assign_split` turns it into folds on demand. Keeping the recipe rather
than the assignment is what lets a release stay small and an export stay
reproducible from it. The manifest carries the recipe too, so the folds are
pinned by the hash rather than by a row that could be edited.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from enum import StrEnum
from typing import BinaryIO, Final, Literal, NamedTuple
from uuid import UUID, uuid4

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from visionset.kernel.domain.annotation import Provenance
from visionset.kernel.domain.asset import GroupLabel
from visionset.kernel.domain.calibration import (
    Calibration,
    Modality,
    ScanFrame,
    geometry_fits_modality,
    geometry_needs_calibration,
)
from visionset.kernel.domain.class_selection import (
    ClassSelectionAccounting,
    ExcludedClass,
    ResolvedClassSelection,
)
from visionset.kernel.domain.depth import ManifestDepth
from visionset.kernel.domain.export_target import ResizeStrategy
from visionset.kernel.domain.geometry import Geometry, VertexVisibility
from visionset.kernel.domain.media import PointCloudMetadata
from visionset.kernel.domain.names import UNENCODABLE_TEXT
from visionset.kernel.domain.schema import AttributeValue, GeometryType, LabelClass
from visionset.kernel.domain.split_balance import SplitBalance, SplitMember, split_balance
from visionset.kernel.errors import InvalidClassSelection, UnserializableManifest

#: The format of the manifest document itself — independent of ``FORMAT_VERSION``
#: (the workspace database) and of the package version (which build made it).
#:
#: A manifest is read with ``extra='forbid'``, so a document written by a later
#: VisionSet fails to load. That is deliberate, and the opposite of the call
#: ``DatasetChange.operation`` makes, where forward-compatibility wins because a
#: log is advisory. Here the document is hash-pinned evidence, and
#: half-understanding one is worse than refusing it. This field is what lets the
#: refusal say "format 3, and this build reads 2" rather than complain about an
#: unrecognised key.
#:
#: **2** since #584, which made ``LabelClass.geometries`` plural and so changed
#: the shape of ``classes`` here. A version-1 document still loads — ``LabelClass``
#: reads the old singular key — so every release published before that stays
#: verifiable, with its bytes and its hash untouched.
#:
#: **3** since #352, which let a polyline carry ``visibility``, one state per
#: vertex. The key is omitted when unknown, so a polyline without it serializes
#: to the bytes it did under 2, and a version-2 document loads and verifies with
#: its hash untouched. A document that does carry it is one a version-2 build
#: refuses, which is what the bump announces.
#:
#: **4** since #1038, which added ``polyline_3d`` to the geometry union and a
#: ``calibration`` to :class:`ManifestAsset`, embedded only on an asset carrying
#: a 3D label and omitted otherwise. A release is written at the lowest version
#: that can express it (:func:`manifest_version_for`), so a 2D release is still
#: a version-3 document with the bytes and the hash it had before, and only a
#: release holding a 3D label is one a version-3 build refuses. ``cuboid_3d``
#: (#1045) joined the union under the same version before any build wrote 4,
#: and is held to the same rule: a cuboid needs a calibration, and a
#: calibration needs version 4.
#:
#: **5** since #1046, which added the point-cloud modality: a
#: :class:`ManifestAsset` may carry ``modality``, its ``point_cloud`` metadata
#: and the ``frame`` its labels are read against. ``modality`` is omitted when
#: it is ``image``, so an image-only release is still a version-3 or version-4
#: document with its bytes and its hash untouched, and only a release holding a
#: point cloud is one a version-4 build refuses.
#:
#: **6** since #1147, which let a :class:`ManifestAsset` carry the
#: ``group_label`` its importer gave it, so a split recipe with ``group_by`` is
#: cut from the document alone. The key is omitted when there is none, so a
#: release of unlabelled assets keeps the version, the bytes and the hash it had
#: before, and only a release holding a group label is one a version-5 build
#: refuses.
#:
#: **7** since #1181, which let a manifest carry ``tracks``: each track of a
#: source with its observations, listed only where the release holds the
#: observed asset and annotation, in source position order. The key is omitted
#: when no track observes anything in the release, so an untracked release keeps
#: the version, the bytes and the hash it had before, and only a release holding
#: a track is one a version-6 build refuses.
#:
#: **8** since #1160, which added ``obb`` — a rotated pixel rectangle — to the
#: geometry union. A release with no rotated box keeps the version, the bytes
#: and the hash it had before, and only a release holding one is one a
#: version-7 build refuses.
#:
#: **9** since #1199, which let a manifest carry ``sources``: each released
#: image-sequence source with the occurrences whose asset the release holds, so
#: an exporter writes every held frame and leaves only absent positions as gaps.
#: A ``timestamp`` there or on an observation may be ``null``, timing the source
#: never recorded, which is not the same as ``0``. The key is omitted when no
#: released asset occurs in an image sequence, so such a release keeps the
#: version, the bytes and the hash it had before.
#:
#: **10** since #1162, which added ``mask`` — a run-length encoded binary pixel
#: mask — to the geometry union. A release with no mask keeps the version, the
#: bytes and the hash it had before, and only a release holding one is one a
#: version-9 build refuses.
#:
#: **11** since #1189, which let ``sources`` list a point-cloud sequence, such
#: as one nuScenes scene, with ``kind`` set to ``point_cloud_sequence``, and so
#: let a track observe cuboids on scans. ``kind`` is omitted for an image
#: sequence, so a release holding no point-cloud sequence keeps the version,
#: the bytes and the hash it had before, and only a release holding one is one
#: a version-10 build refuses.
#:
#: **12** since #1158, which added ``keypoints`` to the geometry union and the
#: optional ``keypoints`` spec to a class. A release holding neither a keypoints
#: label nor a class with a spec keeps the version, the bytes and the hash it had
#: before, and only one holding either is one a version-11 build refuses.
#:
#: **13** since the split recipe entered the manifest as ``split``, so a recipe
#: altered on the release row after publication is something ``verify`` can see.
#: The key is omitted when a release was published without a recipe, so such a
#: release keeps the version, the bytes and the hash it had before, and only a
#: release published with one is one a version-12 build refuses. Two releases of
#: one content under two recipes are, from this version on, two documents.
#:
#: **14** since a manifest records ``unreviewed_consent``: the member assets
#: with unreviewed work when a publish consented with ``allow_unreviewed`` and
#: that consent lifted the guard. The key is omitted when no consent was needed,
#: so such a release keeps the version, the bytes and the hash it had before.
#:
#: **15** since #1456: a split recipe may group by ``sequence`` with a
#: ``block_size``, and under it an asset a video import produced lists its
#: ``clip_frames``. Both keys are omitted otherwise, so a release published under
#: any other recipe keeps the version, the bytes and the hash it had before.
#:
#: **16** since #1714: an image asset may carry its ``depth`` map, named by the
#: blob of its samples. The key is omitted on an asset without one, so a release
#: holding no depth keeps the version, the bytes and the hash it had before, and
#: only a release holding one is one a version-15 build refuses.
#:
#: **17** since #1792: a depth map states its ``origin`` (measured, imported or
#: estimated), and a manifest published with estimated depth excluded names the
#: assets whose map it left out as ``excluded_estimated_depth``. A release holding
#: no depth keeps the version, the bytes and the hash it had before; a version-16
#: document, whose maps state no origin, still loads and verifies unchanged.
#:
#: **18** since #1713: an optional ``text`` designation on a class, naming the
#: attributes that carry a text region's transcription, legibility and reading
#: order. The key is omitted on a class without one, so a release whose classes
#: designate no text keeps the version, the bytes and the hash it had before, and
#: only one with a designation is one a version-17 build refuses.
MANIFEST_VERSION: int = 18

CALIBRATED_MANIFEST_VERSION: int = 4
"""The first manifest version that can carry a calibration, and so a 3D label."""

MODALITY_MANIFEST_VERSION: int = 5
"""The first manifest version that can carry an asset that is not an image."""

GROUPED_MANIFEST_VERSION: int = 6
"""The first manifest version that can carry an asset's group label."""

TRACKED_MANIFEST_VERSION: int = 7
"""The first manifest version that can carry tracks."""

OBB_MANIFEST_VERSION: int = 8
"""The first manifest version that can carry a rotated box."""

SEQUENCED_MANIFEST_VERSION: int = 9
"""The first manifest version that can carry sources' occurrences and unknown timing."""

MASK_MANIFEST_VERSION: int = 10
"""The first manifest version that can carry a raster mask."""

SCAN_SEQUENCE_MANIFEST_VERSION: int = 11
"""The first manifest version that can carry a point-cloud sequence, and a track on scans."""

KEYPOINTS_MANIFEST_VERSION: int = 12
"""The first manifest version that can carry keypoints or a class's keypoint spec."""

SPLIT_MANIFEST_VERSION: int = 13
"""The first manifest version that can carry the split recipe it was published with."""

CONSENT_MANIFEST_VERSION: int = 14
"""The first manifest version that can record consent to unreviewed work."""

SEQUENCE_SPLIT_MANIFEST_VERSION: int = 15
"""The first manifest version that can carry clip frames and a recipe cutting sequences."""

DEPTH_MANIFEST_VERSION: int = 16
"""The first manifest version that can carry an asset's depth map."""

DEPTH_ORIGIN_MANIFEST_VERSION: int = 17
"""The first manifest version that can state a depth map's origin, or exclude estimated ones."""

TEXT_MANIFEST_VERSION: int = 18
"""The first manifest version that can carry a class's text designation."""


class ManifestAnnotation(BaseModel):
    """One label, copied into a release as it stood at publication.

    Not a reference. The live ``Annotation`` this was taken from can be edited or
    deleted afterwards and this stays exactly as it is, which is the whole point
    of a release being a snapshot rather than a bookmark.

    ``schema_version`` is the annotation's own, stamped from the batch that
    pinned it. It can differ from :attr:`Manifest.schema_version`; see that field
    for why the mixture is safe.

    Frozen, like every value object in a contract — with one honest wart:
    ``attributes`` is a dict, so ``hash()`` of this model raises ``TypeError``.
    Nothing hashes it, and a tuple of pairs would make the JSON shape worse for
    every reader in exchange for a capability nobody wants.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    label_class: str
    schema_version: int = Field(ge=1)
    geometry: Geometry
    attributes: dict[str, AttributeValue] = Field(default_factory=dict)
    provenance: Provenance
    model_ref: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ManifestClipFrame(BaseModel):
    """One position of a video source an asset was drawn at, and when in the clip.

    ``position`` is the extraction-grid ordinal the import staged the frame at.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    source_id: UUID
    position: int = Field(ge=0)
    timestamp: float | None = Field(default=None, ge=0)


class ManifestAsset(BaseModel):
    """One asset in a release, with everything drawn on it.

    ``content_hash`` is the identity that matters: it names the blob, and
    ``ReleaseService.verify`` re-reads those bytes and re-hashes them. ``uri`` is
    kept because an exporter names its output files from it — but it is a
    workspace-local path, and that is exactly why a manifest hash is a *snapshot*
    identity rather than a universal content identity. The same images ingested
    on another machine produce a different manifest.

    ``calibration`` is a copy of the calibration that applied to the asset at
    publication, present exactly when the asset carries a 3D label — a 3D label
    is never read without it — and **omitted** otherwise, so a 2D asset
    serializes to the bytes it always did, whatever its source says.

    ``modality`` is omitted when it is ``image``, which is what keeps every
    image-only manifest at the bytes it had before point clouds existed. A
    ``point_cloud`` asset carries its scan metadata and the ``frame`` its
    source declared, in place of pixel dimensions and a calibration.

    ``group_label`` is the asset's own, copied whatever the release's split
    recipe says, because the document is a function of content and a recipe is
    not content. It is **omitted** when the asset has none.

    ``clip_frames`` names every position of a video source the asset was drawn
    at: the frame provenance a split grouped by sequence cuts by. It is listed
    only under such a recipe, which the document carries beside it, and is
    **omitted** otherwise, so a release holding video frames under any other
    recipe keeps the version and the bytes it had before. Imported sequences are
    not repeated here; ``Manifest.sources`` lists them.

    ``depth`` names the asset's depth map as it stood at publication, by the
    blob holding its samples; it is on an image with a pixel size only, and is
    **omitted** when the asset carries none.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    content_hash: str
    uri: str
    width: int | None = None
    height: int | None = None
    annotations: tuple[ManifestAnnotation, ...] = ()
    calibration: Calibration | None = Field(default=None, exclude_if=lambda value: value is None)
    modality: Modality = Field(default="image", exclude_if=lambda value: value == "image")
    point_cloud: PointCloudMetadata | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    frame: ScanFrame | None = Field(default=None, exclude_if=lambda value: value is None)
    group_label: GroupLabel | None = Field(default=None, exclude_if=lambda value: value is None)
    clip_frames: tuple[ManifestClipFrame, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    depth: ManifestDepth | None = Field(default=None, exclude_if=lambda value: value is None)

    @field_validator("clip_frames")
    @classmethod
    def _clip_frames_in_canonical_order(
        cls, value: tuple[ManifestClipFrame, ...]
    ) -> tuple[ManifestClipFrame, ...]:
        ordered = tuple(sorted(value, key=lambda one: (str(one.source_id), one.position)))
        if len({(one.source_id, one.position) for one in ordered}) != len(ordered):
            raise ValueError("an asset lists each clip position at most once")
        return ordered

    @model_validator(mode="after")
    def _three_d_labels_carry_their_calibration(self) -> ManifestAsset:
        if self.calibration is None and any(
            geometry_needs_calibration(annotation.geometry, modality=self.modality)
            for annotation in self.annotations
        ):
            raise ValueError(
                f"asset {self.asset_id} carries a 3D label and no calibration to read it against"
            )
        return self

    @model_validator(mode="after")
    def _scan_carries_its_metadata_and_frame(self) -> ManifestAsset:
        scan = self.modality == "point_cloud"
        if (self.point_cloud is not None) != scan or (self.frame is not None) != scan:
            raise ValueError(
                f"asset {self.asset_id}: point_cloud metadata and a frame are present "
                "exactly on a point_cloud asset"
            )
        if scan and (
            self.calibration is not None or self.width is not None or self.height is not None
        ):
            raise ValueError(
                f"point-cloud asset {self.asset_id} carries no calibration and no pixel size"
            )
        misfit = next(
            (
                one
                for one in self.annotations
                if not geometry_fits_modality(one.geometry, modality=self.modality)
            ),
            None,
        )
        if misfit is not None:
            raise ValueError(
                f"asset {self.asset_id} is a {self.modality} and cannot carry a "
                f"{misfit.geometry.type.value} label"
            )
        return self

    @model_validator(mode="after")
    def _depth_sits_on_a_pixel_grid(self) -> ManifestAsset:
        if self.depth is None:
            return self
        if self.modality != "image" or self.width is None or self.height is None:
            raise ValueError(
                f"asset {self.asset_id} carries a depth map and is not an image with a pixel size"
            )
        if self.depth.valid_pixel_count > self.width * self.height:
            raise ValueError(
                f"asset {self.asset_id} is {self.width}x{self.height} and cannot have "
                f"{self.depth.valid_pixel_count} valid depth pixels"
            )
        return self

    @field_validator("annotations")
    @classmethod
    def _in_canonical_order(
        cls, value: tuple[ManifestAnnotation, ...]
    ) -> tuple[ManifestAnnotation, ...]:
        """By id, whatever order the caller had them in. See :class:`Manifest`."""
        return tuple(sorted(value, key=lambda annotation: str(annotation.id)))


class ManifestObservation(BaseModel):
    """One frame occurrence a track observes, and the annotation drawn there.

    ``position`` and ``timestamp`` are the occurrence's, copied, so the document
    says where in its source the frame sat without the workspace. ``timestamp``
    is ``None`` where the source recorded no timing.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    position: int = Field(ge=0)
    timestamp: float | None = Field(ge=0)
    asset_id: UUID
    annotation_id: UUID


class ManifestOccurrence(BaseModel):
    """One position of a source, its time, and the released asset drawn there."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    position: int = Field(ge=0)
    timestamp: float | None = Field(ge=0)
    asset_id: UUID


class ManifestSource(BaseModel):
    """An imported sequence, with every occurrence whose asset the release holds.

    A position the release holds no asset for is absent, never a row. ``kind``
    says whether its occurrences are images or scans, and is omitted for images.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: UUID
    kind: Literal["image_sequence", "point_cloud_sequence"] = Field(
        default="image_sequence", exclude_if=lambda value: value == "image_sequence"
    )
    occurrences: tuple[ManifestOccurrence, ...] = Field(min_length=1)

    @field_validator("occurrences")
    @classmethod
    def _in_position_order(
        cls, value: tuple[ManifestOccurrence, ...]
    ) -> tuple[ManifestOccurrence, ...]:
        ordered = tuple(sorted(value, key=lambda occurrence: occurrence.position))
        if len({one.position for one in ordered}) != len(ordered):
            raise ValueError("a source lists each of its positions at most once")
        return ordered


class ManifestTrack(BaseModel):
    """One track, copied with the observations the release holds.

    Observations sort by position, never by when they were recorded. A track
    with nothing in the release is not listed at all.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    source_id: UUID
    label_class: str = Field(min_length=1)
    external_id: str | None = Field(default=None, min_length=1)
    observations: tuple[ManifestObservation, ...] = Field(min_length=1)

    @field_validator("observations")
    @classmethod
    def _in_position_order(
        cls, value: tuple[ManifestObservation, ...]
    ) -> tuple[ManifestObservation, ...]:
        ordered = tuple(sorted(value, key=lambda observation: observation.position))
        positions = [observation.position for observation in ordered]
        if len(set(positions)) != len(positions):
            raise ValueError("a track observes each position of its source at most once")
        return ordered


def tracks_within(
    tracks: Sequence[ManifestTrack], assets: Sequence[ManifestAsset]
) -> tuple[ManifestTrack, ...]:
    """The tracks cut to the observations whose asset and annotation ``assets`` hold.

    A track left with no observation is dropped. The result is in canonical
    order, because a manifest updated through ``model_copy`` is not revalidated.
    """
    held = {(asset.asset_id, annotation.id) for asset in assets for annotation in asset.annotations}
    kept = []
    for track in tracks:
        observations = tuple(
            one for one in track.observations if (one.asset_id, one.annotation_id) in held
        )
        if observations:
            kept.append(
                track.model_copy(
                    update={"observations": tuple(sorted(observations, key=lambda o: o.position))}
                )
            )
    return tuple(sorted(kept, key=_track_order))


def _track_order(track: ManifestTrack) -> tuple[str, int, str]:
    return (str(track.source_id), track.observations[0].position, str(track.id))


def manifest_within(manifest: Manifest, assets: tuple[ManifestAsset, ...]) -> Manifest:
    """``manifest`` holding ``assets``, its tracks and sources cut to what they hold.

    A source left with no occurrence is dropped, like a track left with no
    observation.
    """
    held = {asset.asset_id for asset in assets}
    sources = []
    for source in manifest.sources:
        kept = tuple(one for one in source.occurrences if one.asset_id in held)
        if kept:
            sources.append(source.model_copy(update={"occurrences": kept}))
    return manifest.model_copy(
        update={
            "assets": assets,
            "tracks": tracks_within(manifest.tracks, assets),
            "sources": tuple(sources),
        }
    )


def apply_class_selection(
    manifest: Manifest, resolved: ResolvedClassSelection
) -> tuple[Manifest, ClassSelectionAccounting]:
    """``manifest`` cut to ``resolved``'s retained classes, and what the cut removed.

    Every asset stays, so the split and the assets an export reads are the
    release's own; an asset left with no label is a negative. Each excluded
    class leaves the class list, its labels leave every asset, and every track
    of it, or left observing no label, leaves too, so nothing in the result
    names a removed label, track or class. ``manifest`` itself is not changed.

    Raises:
        InvalidClassSelection: the manifest holds labels and the selection
            would remove every one of them.
    """
    dropped = frozenset(resolved.excluded)
    removed: dict[str, int] = dict.fromkeys(resolved.excluded, 0)
    touched: dict[str, int] = dict.fromkeys(resolved.excluded, 0)
    affected = 0
    assets = []
    for asset in manifest.assets:
        kept = tuple(one for one in asset.annotations if one.label_class not in dropped)
        if len(kept) == len(asset.annotations):
            assets.append(asset)
            continue
        affected += 1
        lost = [one.label_class for one in asset.annotations if one.label_class in dropped]
        for name in lost:
            removed[name] += 1
        for name in set(lost):
            touched[name] += 1
        assets.append(asset.model_copy(update={"annotations": kept}))
    if manifest.annotation_count and not any(asset.annotations for asset in assets):
        raise InvalidClassSelection(
            f"the class selection removes every one of the release's "
            f"{manifest.annotation_count} label(s), which would export its images as "
            f"negatives; keep at least one class the release labels"
        )
    narrowed = manifest_within(
        manifest.model_copy(
            update={"classes": tuple(one for one in manifest.classes if one.name not in dropped)}
        ),
        tuple(assets),
    )
    return narrowed, ClassSelectionAccounting(
        include=resolved.selection.include,
        exclude=resolved.selection.exclude,
        exported_classes=resolved.retained,
        excluded_classes=tuple(
            ExcludedClass(name=name, annotations=removed[name], assets=touched[name])
            for name in resolved.excluded
        ),
        removed_annotations=sum(removed.values()),
        affected_assets=affected,
        removed_tracks=len(manifest.tracks) - len(narrowed.tracks),
    )


class UnreviewedConsent(BaseModel):
    """The record that a publish consented to snapshot unreviewed work.

    Present only when ``allow_unreviewed`` actually lifted the guard: ``asset_ids``
    is every member asset the guard would have reported, uncapped, sorted by id.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_ids: tuple[UUID, ...] = Field(min_length=1)

    @field_validator("asset_ids")
    @classmethod
    def _in_canonical_order(cls, value: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if len(set(value)) != len(value):
            raise ValueError("an asset is listed at most once")
        return tuple(sorted(value, key=str))


class DepthExclusion(BaseModel):
    """The record that a publish left estimated depth maps out of the release.

    Present only when the exclusion removed a map: ``asset_ids`` is every
    released asset whose live map was estimated, sorted by id. Those assets are
    in the release; their maps are not.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_ids: tuple[UUID, ...] = Field(min_length=1)

    @field_validator("asset_ids")
    @classmethod
    def _in_canonical_order(cls, value: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if len(set(value)) != len(value):
            raise ValueError("an asset is listed at most once")
        return tuple(sorted(value, key=str))


class Manifest(BaseModel):
    """The frozen inventory of a Release: the contract, the bytes, the labels.

    This is the document that lives in the blob store, and the thing
    ``Release.manifest_hash`` names. It deliberately carries no timestamp, no tag
    and no release id — see the module docstring.

    ``schema_version`` and ``classes`` are the project's *active* version at
    publication, while each :class:`ManifestAnnotation` keeps the version its own
    batch pinned. Batch writes validate against that pin; release publication
    validates every copied annotation against the active schema before creating a
    new manifest. Historic manifests remain readable, so exporters also defend
    against malformed external or legacy content that did not traverse that gate.

    **The assets sort themselves**, by content hash and then by id, and each
    asset's annotations sort by id. That belongs here rather than in the service
    that builds one, for the same reason immutability does: a rule the artifact
    depends on should be a property of the artifact, not a habit of its callers.
    Which batch an asset arrived in — and on which day — is an accident of how
    the trunk was built, and letting it reach the bytes would mean two identical
    datasets published two different manifests.

    ``tracks`` sort by source, then by the position each is first observed at,
    then by id, and each track's observations by position. The key is
    **omitted** when there is none. Every observation names an annotation on
    the asset it names, here in this document.

    ``sources`` sort by id, and each source's occurrences by position. The key
    is **omitted** when there is none. Every occurrence names an asset this
    document holds, and an observation in a listed source agrees with the
    occurrence listed at its position.

    ``split`` is the recipe the release was published with, and is **omitted**
    when there was none, so the hash pins the folds as well as the content.

    ``unreviewed_consent`` names the members with unreviewed work when the
    publish consented to snapshot them, and is **omitted** when no consent was
    needed.

    ``excluded_estimated_depth`` names the assets whose estimated depth map the
    publish left out, and is **omitted** when it left none out.

    ``classes`` is **not** sorted, unlike the two collections around it. A
    schema's class order is authored — it drives how a labeling surface lists
    them — so it is part of the frozen contract rather than incidental, and it
    round-trips stably through storage anyway.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    manifest_version: int = Field(default=MANIFEST_VERSION, ge=1, le=MANIFEST_VERSION)
    schema_version: int = Field(ge=1)
    classes: tuple[LabelClass, ...] = ()
    assets: tuple[ManifestAsset, ...] = ()
    tracks: tuple[ManifestTrack, ...] = Field(default=(), exclude_if=lambda value: not value)
    sources: tuple[ManifestSource, ...] = Field(default=(), exclude_if=lambda value: not value)
    split: SplitRecipe | None = Field(default=None, exclude_if=lambda value: value is None)
    unreviewed_consent: UnreviewedConsent | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    excluded_estimated_depth: DepthExclusion | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @field_validator("assets")
    @classmethod
    def _in_canonical_order(cls, value: tuple[ManifestAsset, ...]) -> tuple[ManifestAsset, ...]:
        """By content, then by id — never by the order they were promoted in."""
        return tuple(sorted(value, key=lambda asset: (asset.content_hash, str(asset.asset_id))))

    @field_validator("tracks")
    @classmethod
    def _tracks_in_canonical_order(
        cls, value: tuple[ManifestTrack, ...]
    ) -> tuple[ManifestTrack, ...]:
        ids = [track.id for track in value]
        if len(set(ids)) != len(ids):
            raise ValueError("a track is listed at most once")
        return tuple(sorted(value, key=_track_order))

    @field_validator("sources")
    @classmethod
    def _sources_in_canonical_order(
        cls, value: tuple[ManifestSource, ...]
    ) -> tuple[ManifestSource, ...]:
        if len({source.source_id for source in value}) != len(value):
            raise ValueError("a source is listed at most once")
        return tuple(sorted(value, key=lambda source: str(source.source_id)))

    @model_validator(mode="after")
    def _occurrences_name_what_the_release_holds(self) -> Manifest:
        modality_of = {asset.asset_id: asset.modality for asset in self.assets}
        listed: dict[tuple[UUID, int], ManifestOccurrence] = {}
        for source in self.sources:
            expected = "point_cloud" if source.kind == "point_cloud_sequence" else "image"
            for occurrence in source.occurrences:
                modality = modality_of.get(occurrence.asset_id)
                if modality is None:
                    raise ValueError(
                        f"source {source.source_id} lists asset {occurrence.asset_id} at "
                        f"position {occurrence.position}, which this manifest does not hold"
                    )
                if modality != expected:
                    raise ValueError(
                        f"{source.kind} source {source.source_id} lists asset "
                        f"{occurrence.asset_id}, whose modality is {modality}"
                    )
                listed[(source.source_id, occurrence.position)] = occurrence
        for track in self.tracks:
            for observation in track.observations:
                at = listed.get((track.source_id, observation.position))
                if at is not None and (at.asset_id, at.timestamp) != (
                    observation.asset_id,
                    observation.timestamp,
                ):
                    raise ValueError(
                        f"track {track.id} observes position {observation.position} of source "
                        f"{track.source_id} otherwise than the source lists it"
                    )
        return self

    @model_validator(mode="after")
    def _observations_name_what_the_release_holds(self) -> Manifest:
        held = {
            (asset.asset_id, annotation.id)
            for asset in self.assets
            for annotation in asset.annotations
        }
        seen: set[UUID] = set()
        for track in self.tracks:
            for observation in track.observations:
                if (observation.asset_id, observation.annotation_id) not in held:
                    raise ValueError(
                        f"track {track.id} observes annotation {observation.annotation_id} "
                        f"on asset {observation.asset_id}, which this manifest does not hold"
                    )
                if observation.annotation_id in seen:
                    raise ValueError(
                        f"annotation {observation.annotation_id} is observed more than once"
                    )
                seen.add(observation.annotation_id)
        return self

    @model_validator(mode="after")
    def _version_can_express_the_content(self) -> Manifest:
        if self.manifest_version < CALIBRATED_MANIFEST_VERSION and any(
            asset.calibration is not None for asset in self.assets
        ):
            raise ValueError(
                f"a version-{self.manifest_version} manifest cannot carry a calibration; "
                f"calibrated assets need version {CALIBRATED_MANIFEST_VERSION}"
            )
        if self.manifest_version < MODALITY_MANIFEST_VERSION and any(
            asset.modality != "image" for asset in self.assets
        ):
            raise ValueError(
                f"a version-{self.manifest_version} manifest holds images only; "
                f"a point-cloud asset needs version {MODALITY_MANIFEST_VERSION}"
            )
        if self.manifest_version < GROUPED_MANIFEST_VERSION and any(
            asset.group_label is not None for asset in self.assets
        ):
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no group labels; "
                f"a labelled asset needs version {GROUPED_MANIFEST_VERSION}"
            )
        if self.manifest_version < TRACKED_MANIFEST_VERSION and self.tracks:
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no tracks; "
                f"a tracked release needs version {TRACKED_MANIFEST_VERSION}"
            )
        if self.manifest_version < OBB_MANIFEST_VERSION and _holds(self.assets, GeometryType.OBB):
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no rotated boxes; "
                f"an obb label needs version {OBB_MANIFEST_VERSION}"
            )
        if self.manifest_version < SEQUENCED_MANIFEST_VERSION and (
            self.sources or _unknown_timing(self.tracks)
        ):
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no sources and no unknown "
                f"timing; they need version {SEQUENCED_MANIFEST_VERSION}"
            )
        if self.manifest_version < MASK_MANIFEST_VERSION and _holds(self.assets, GeometryType.MASK):
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no masks; "
                f"a mask label needs version {MASK_MANIFEST_VERSION}"
            )
        if self.manifest_version < SCAN_SEQUENCE_MANIFEST_VERSION and _scan_sequenced(
            self.assets, self.tracks, self.sources
        ):
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no point-cloud sequences "
                f"and no track on a scan; they need version {SCAN_SEQUENCE_MANIFEST_VERSION}"
            )
        if self.manifest_version < KEYPOINTS_MANIFEST_VERSION and _uses_keypoints(
            self.assets, self.classes
        ):
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no keypoints; a keypoints "
                f"label or a class's keypoint spec needs version {KEYPOINTS_MANIFEST_VERSION}"
            )
        if self.manifest_version < SPLIT_MANIFEST_VERSION and self.split is not None:
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no split recipe; "
                f"a release published with one needs version {SPLIT_MANIFEST_VERSION}"
            )
        if self.manifest_version < CONSENT_MANIFEST_VERSION and self.unreviewed_consent is not None:
            raise ValueError(
                f"a version-{self.manifest_version} manifest records no consent to unreviewed "
                f"work; a release published with it needs version {CONSENT_MANIFEST_VERSION}"
            )
        if self.manifest_version < SEQUENCE_SPLIT_MANIFEST_VERSION and (
            any(asset.clip_frames for asset in self.assets)
            or (self.split is not None and self.split.group_by is SplitGrouping.SEQUENCE)
        ):
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no clip frames and no "
                f"split by sequence; they need version {SEQUENCE_SPLIT_MANIFEST_VERSION}"
            )
        if self.manifest_version < DEPTH_MANIFEST_VERSION and _holds_depth(self.assets):
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no depth maps; "
                f"an asset with one needs version {DEPTH_MANIFEST_VERSION}"
            )
        if self.manifest_version < DEPTH_ORIGIN_MANIFEST_VERSION and (
            _states_depth_origin(self.assets) or self.excluded_estimated_depth is not None
        ):
            raise ValueError(
                f"a version-{self.manifest_version} manifest states no depth origin and "
                f"excludes no depth; they need version {DEPTH_ORIGIN_MANIFEST_VERSION}"
            )
        if self.manifest_version < TEXT_MANIFEST_VERSION and _designates_text(self.classes):
            raise ValueError(
                f"a version-{self.manifest_version} manifest carries no text designation; a "
                f"class's text designation needs version {TEXT_MANIFEST_VERSION}"
            )
        return self

    @property
    def annotation_count(self) -> int:
        """How many labels this manifest carries, across every asset."""
        return sum(len(asset.annotations) for asset in self.assets)


def _unknown_timing(tracks: Sequence[ManifestTrack]) -> bool:
    return any(one.timestamp is None for track in tracks for one in track.observations)


def manifest_version_for(
    assets: Sequence[ManifestAsset],
    tracks: Sequence[ManifestTrack] = (),
    sources: Sequence[ManifestSource] = (),
    classes: Sequence[LabelClass] = (),
    *,
    split: SplitRecipe | None = None,
    unreviewed_consent: UnreviewedConsent | None = None,
    excluded_estimated_depth: DepthExclusion | None = None,
) -> int:
    """The lowest manifest version that can express this content, recipe and consent.

    Publishing writes this rather than :data:`MANIFEST_VERSION`, so content a
    version-3 build can read is still written as version 3 and keeps its hash.
    """
    if _designates_text(classes):
        return TEXT_MANIFEST_VERSION
    if _states_depth_origin(assets) or excluded_estimated_depth is not None:
        return DEPTH_ORIGIN_MANIFEST_VERSION
    if _holds_depth(assets):
        return DEPTH_MANIFEST_VERSION
    if (split is not None and split.group_by is SplitGrouping.SEQUENCE) or any(
        asset.clip_frames for asset in assets
    ):
        return SEQUENCE_SPLIT_MANIFEST_VERSION
    if unreviewed_consent is not None:
        return CONSENT_MANIFEST_VERSION
    if split is not None:
        return SPLIT_MANIFEST_VERSION
    if _uses_keypoints(assets, classes):
        return KEYPOINTS_MANIFEST_VERSION
    if _scan_sequenced(assets, tracks, sources):
        return SCAN_SEQUENCE_MANIFEST_VERSION
    if _holds(assets, GeometryType.MASK):
        return MASK_MANIFEST_VERSION
    if sources or _unknown_timing(tracks):
        return SEQUENCED_MANIFEST_VERSION
    if _holds(assets, GeometryType.OBB):
        return OBB_MANIFEST_VERSION
    if tracks:
        return TRACKED_MANIFEST_VERSION
    if any(asset.group_label is not None for asset in assets):
        return GROUPED_MANIFEST_VERSION
    if any(asset.modality != "image" for asset in assets):
        return MODALITY_MANIFEST_VERSION
    if any(asset.calibration is not None for asset in assets):
        return CALIBRATED_MANIFEST_VERSION
    return 3


def _scan_sequenced(
    assets: Sequence[ManifestAsset],
    tracks: Sequence[ManifestTrack],
    sources: Sequence[ManifestSource],
) -> bool:
    """Whether a source is a point-cloud sequence or a track observes a scan."""
    if any(source.kind == "point_cloud_sequence" for source in sources):
        return True
    scans = {asset.asset_id for asset in assets if asset.modality != "image"}
    return any(one.asset_id in scans for track in tracks for one in track.observations)


def _uses_keypoints(assets: Sequence[ManifestAsset], classes: Sequence[LabelClass]) -> bool:
    return _holds(assets, GeometryType.KEYPOINTS) or any(
        label_class.keypoints is not None for label_class in classes
    )


def _designates_text(classes: Sequence[LabelClass]) -> bool:
    return any(label_class.text is not None for label_class in classes)


def _holds_depth(assets: Sequence[ManifestAsset]) -> bool:
    return any(asset.depth is not None for asset in assets)


def _states_depth_origin(assets: Sequence[ManifestAsset]) -> bool:
    return any(asset.depth is not None and asset.depth.origin is not None for asset in assets)


def _holds(assets: Sequence[ManifestAsset], geometry: GeometryType) -> bool:
    return any(
        annotation.geometry.type == geometry for asset in assets for annotation in asset.annotations
    )


def canonical_bytes(model: BaseModel) -> bytes:
    """The one serialization of a hashed document, and the bytes its hash is over.

    Written for the :class:`Manifest` and shared by everything else whose hash
    is a contract — the pre-processing recipe hash is computed over exactly
    this encoding, because two spellings of "canonical" would eventually
    disagree.

    ``sort_keys`` recurses, so ``attributes`` — the only dict in the document —
    is ordered by this too rather than by whatever order it was written in.
    ``separators`` removes the whitespace ``json`` would otherwise vary.
    ``ensure_ascii=False`` keeps a non-ASCII class name as itself instead of as
    an escape sequence, which the UTF-8 encoding then makes deterministic.

    No ``exclude_*`` argument is passed, and that is a decision rather than an
    omission: ``exclude_unset`` and ``exclude_defaults`` depend on how a model was
    *constructed*, so a manifest built in memory and the same manifest rehydrated
    from these very bytes would not serialize alike — and the difference would be
    invisible in the models themselves.

    Raises:
        UnserializableManifest: a number in the document is NaN or infinite, or a text
            holds an unpaired surrogate, which UTF-8 cannot encode.
    """
    document = model.model_dump(mode="json")
    try:
        text = json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except ValueError as exc:
        raise UnserializableManifest(
            "this release carries a number JSON cannot express (NaN or infinity). Fix "
            f"the value and publish again ({exc})"
        ) from exc
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError as exc:
        near = text[max(0, exc.start - 40) : exc.end]
        raise UnserializableManifest(
            f"this document carries text with {UNENCODABLE_TEXT}, ending {near!r}. Fix the "
            "value and try again"
        ) from exc


def sha256_hex(data: bytes) -> str:
    """The digest of some bytes, spelled once.

    ``publish`` takes its hash from ``BlobStore.put`` and ``verify`` computes it
    from what it read back. Both have to mean the same thing, so neither of them
    writes ``hashlib`` itself.
    """
    return hashlib.sha256(data).hexdigest()


def sha256_hex_of_stream(stream: BinaryIO) -> str:
    """:func:`sha256_hex` over a stream, read in chunks rather than whole."""
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1 << 20), b""):
        digest.update(chunk)
    return digest.hexdigest()


class SplitGrouping(StrEnum):
    """What a split keeps in one fold: an import's group label, or a block of a sequence."""

    GROUP_LABEL = "group_label"
    SEQUENCE = "sequence"


class SplitRecipe(BaseModel):
    """How to cut a release into train / validation / test, declaratively.

    Fractions, not counts: a recipe outlives the exact size of the thing it
    describes. They must add up to one — checked with a tolerance, because
    ``0.7 + 0.15 + 0.15`` is ``0.9999999999999999`` in binary floating point and
    an equality test would reject the most ordinary recipe there is.

    An all-train recipe (``1.0 / 0.0 / 0.0``) is legal and means what it says.

    ``group_by`` is opt-in and **omitted** from the serialized recipe when it is
    ``None``, so every recipe stored before it existed reads back, and
    serializes, exactly as it did. See :func:`assign_split` for what it changes.

    Like every per-value rule in the domain, an invalid recipe cannot be
    constructed at all: the refusal is pydantic's, not a service's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    train: float = Field(ge=0.0, le=1.0)
    val: float = Field(ge=0.0, le=1.0)
    test: float = Field(ge=0.0, le=1.0)
    #: Fixed by default rather than random: a recipe nobody seeded should still
    #: reproduce, and a caller who wants a different cut says which one.
    seed: int = 0
    group_by: SplitGrouping | None = Field(default=None, exclude_if=lambda value: value is None)
    #: How many consecutive positions of a sequence one block spans, under
    #: ``group_by="sequence"`` and only there. No default: the block that keeps
    #: neighbours apart depends on the extraction rate and on the footage.
    block_size: int | None = Field(default=None, ge=1, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _fractions_add_up(self) -> SplitRecipe:
        total = self.train + self.val + self.test
        if not math.isclose(total, 1.0, abs_tol=1e-9):
            raise ValueError(
                "a split recipe's fractions must add up to 1.0, but "
                f"{self.train} + {self.val} + {self.test} is {total}"
            )
        return self

    @model_validator(mode="after")
    def _block_size_goes_with_sequence(self) -> SplitRecipe:
        sequenced = self.group_by is SplitGrouping.SEQUENCE
        if sequenced and self.block_size is None:
            raise ValueError("a split grouped by sequence needs a block_size")
        if not sequenced and self.block_size is not None:
            raise ValueError("block_size applies only to a split grouped by sequence")
        return self


class SplitAssignment(BaseModel):
    """The folds one recipe produces over one exact set of assets."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    train: tuple[UUID, ...] = ()
    val: tuple[UUID, ...] = ()
    test: tuple[UUID, ...] = ()


SplitFold = Literal["train", "val", "test"]


class SplitFoldSize(BaseModel):
    """How much of a release one fold holds, in assets and in the units cut."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    assets: int = Field(default=0, ge=0)
    units: int = Field(default=0, ge=0)


class SequenceSplitRefusal(BaseModel):
    """Why a split by sequence was refused, counted; ``message`` says the same in a sentence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: Literal["no_sequence", "empty_folds"]
    #: The folds with a positive fraction that would hold nothing.
    empty_folds: tuple[SplitFold, ...] = ()
    block_size: int = Field(ge=1)
    sequences: int = Field(default=0, ge=0)
    blocks: int = Field(default=0, ge=0)
    #: Blocks identical bytes tied to another one, which no block size separates.
    joined_blocks: int = Field(default=0, ge=0)
    #: What was left to share between the folds.
    units: int = Field(default=0, ge=0)
    message: str


class SplitDiagnostics(BaseModel):
    """The structure behind one cut, so a caller can say what the folds really are.

    ``merged_by_content`` is how many units identical bytes removed: the units
    the cut would have had if only declared groups were kept together, minus the
    units it has. ``bridged_labels`` counts the labels sharing a unit with
    another label, which only identical bytes can cause. ``unlabelled_assets`` is
    how many assets a grouped recipe found no label on, and is zero for a recipe
    that does not group. ``empty_folds`` names each fold the recipe gave a
    positive fraction that received no asset.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    train: SplitFoldSize = SplitFoldSize()
    val: SplitFoldSize = SplitFoldSize()
    test: SplitFoldSize = SplitFoldSize()
    merged_by_content: int = Field(default=0, ge=0)
    bridged_labels: int = Field(default=0, ge=0)
    unlabelled_assets: int = Field(default=0, ge=0)
    empty_folds: tuple[SplitFold, ...] = ()


class SplitFoldReport(BaseModel):
    """One fold as a training run would meet it.

    ``annotations`` counts the frozen labels per class name, sorted by name, and
    carries every class the release's annotations name, zero included, so two
    folds can be compared key for key. ``requested`` is the recipe's fraction and
    ``actual`` the fraction of the release's assets the fold received.
    ``groups`` is how many distinct group labels the fold holds, and is zero for
    a recipe that does not group.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    assets: int = Field(default=0, ge=0)
    units: int = Field(default=0, ge=0)
    groups: int = Field(default=0, ge=0)
    annotations: dict[str, int] = Field(default_factory=dict)
    requested: float = Field(ge=0.0, le=1.0)
    actual: float = Field(ge=0.0, le=1.0)


class SplitWarning(BaseModel):
    """Something about a cut worth a person's attention, never a reason to refuse it.

    ``code`` is stable and machine-readable, and an open vocabulary: a client
    must tolerate a code it does not know. ``message`` is for people.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    message: str


class SplitReport(BaseModel):
    """What a release's recipe cut, per fold, with the cut's warnings.

    The warning codes, in the order they are raised:

    * ``too_few_units`` - the cut has fewer units than folds with a positive
      fraction, so at least one of them is empty whatever the seed or the
      fractions. It is the cause; ``empty_fold`` still names each empty fold.
    * ``empty_fold`` - a fold with a positive fraction received no asset.
    * ``no_group_labels`` - the recipe groups, and no asset carries a label, so
      it cut exactly as an ungrouped recipe would.
    * ``partial_group_labels`` - the recipe groups, some assets carry a label,
      and some unlabelled ones share no unit with a labelled asset, so they were
      cut one by one.
    * ``labels_bridged`` - identical bytes under different labels joined labelled
      groups into one unit, so those groups share a fold.
    * ``duplicates_merged`` - identical bytes removed units from the cut; the
      fractions apply to fewer units than there are assets or declared groups.
    * ``class_missing_from_fold`` - a class labelled in more units than there are
      folds with a positive fraction is absent from a non-empty one of them, so
      a different cut could have placed it there.

    Under ``group_by="sequence"`` the group codes have sequence counterparts, and
    ``groups``, ``bridged_labels`` and ``unlabelled_assets`` count blocks and
    assets in no sequence:

    * ``no_sequences`` - no asset sits in a sequence, so every asset was cut on
      its own.
    * ``unsequenced_assets`` - some assets sit in no sequence and were cut on
      their own.
    * ``blocks_bridged`` - identical bytes joined blocks into shared units.
    * ``sequence_boundaries`` - how many pairs of neighbouring positions sit in
      different folds; every such pair is at a block boundary.

    ``balance`` is the support of every declared and every labelled class in each fold.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    recipe: SplitRecipe
    assets: int = Field(ge=0)
    train: SplitFoldReport
    val: SplitFoldReport
    test: SplitFoldReport
    merged_by_content: int = Field(ge=0)
    bridged_labels: int = Field(ge=0)
    unlabelled_assets: int = Field(ge=0)
    warnings: tuple[SplitWarning, ...] = ()
    balance: SplitBalance


class SplitPreview(BaseModel):
    """What a split would cut over a dataset as it stands, before anything is published.

    Provisional: it describes the dataset when it was read and is not a release,
    so it carries no release id, tag, manifest hash or time. ``report`` is the
    same :class:`SplitReport` a release published under the recipe would give.
    ``token`` names the members the report counted: it and ``evidence_revision``
    are the ones a split preview scope of the same request opens with.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_id: UUID
    project_id: UUID
    schema_version: int = Field(ge=1)
    asset_count: int = Field(ge=0)
    annotation_count: int = Field(ge=0)
    unreviewed_asset_count: int = Field(ge=0)
    report: SplitReport
    evidence_revision: str = Field(min_length=1)
    #: ``None`` when the request is too large for a token; ``token_reason`` then says so.
    token: str | None = None
    token_reason: str | None = None


class _SplitUnit(NamedTuple):
    key: tuple[str, int, str]
    members: tuple[ManifestAsset, ...]
    labels: tuple[str, ...]


#: Which rule :func:`assign_split` cuts by. Raise it when equal inputs would land in other folds.
SPLIT_ASSIGNMENT_VERSION: Final = 1


def assign_split(
    recipe: SplitRecipe,
    assets: Sequence[ManifestAsset],
    sources: Sequence[ManifestSource] = (),
) -> SplitAssignment:
    """Cut a manifest's assets into folds, the same way every time.

    Deterministic without a random number generator: each asset is keyed by
    ``sha256(seed:content_hash)`` and the assets are ordered by that key, so the
    result depends on the seed and on the set — never on the order they were
    passed in, on how many there are, or on the Python implementation. Seeding
    ``random`` and shuffling would give the first of those and none of the rest.

    **Identical bytes are one unit.** Two assets holding the same content are the
    classic train/test contamination, and nothing stops a project ingesting the
    same image twice, so every asset sharing a content hash lands in one fold,
    with or without ``group_by``. Without grouping, or for a copy carrying no
    label, a unit is keyed as its first member is, so a duplicate adds no unit and
    moves no other asset; under ``group_by`` a copy that brings a label can change
    its unit's key or merge units, and so move other assets of that unit. Keying on the content hash
    rather than the asset id also means a re-ingest into a fresh project
    reproduces the split, every id being new. The asset id breaks ties, so the
    ordering is total.

    Counts come from largest-remainder apportionment, which is the honest answer
    for a small dataset: three fractions of five units do not land on integers,
    so each fold takes its floor and the leftovers go to whoever came closest,
    train first. One asset under a 0.8/0.1/0.1 recipe is one training asset, not
    a rounding error that loses it — and the last fold takes the tail of the
    ordering outright, so no asset can go missing to an argument about arithmetic.

    **With ``group_by``, the unit is a group, not an asset.** Every asset
    carrying one ``group_label`` is a single unit keyed by
    ``sha256(seed:group:label)``, and identical bytes join units transitively: a
    copy of one scene's frame filed under another scene's label makes the two
    scenes one unit, keyed by the smallest of its labels, and an unlabelled copy
    of a labelled frame joins that frame's group without changing its key. The
    units are ordered and apportioned as assets are without grouping, so the
    fractions apply to *units*: no unit straddles a fold, and fold sizes in
    assets are only as close to the fractions as the units are equal in size. A
    single unit lands whole in one fold, the one with the largest fraction. Over
    assets that carry no label, a grouped recipe cuts exactly the folds an
    ungrouped one does. :func:`split_diagnostics` reports the structure.

    **With ``group_by="sequence"``, the unit is a block of a sequence.** Every
    position of an ordered source — a video's ``clip_frames`` and the
    occurrences of each of ``sources`` — falls in block
    ``position // block_size`` of that source, and every asset drawn in one block
    is one unit keyed by ``sha256(seed:block:source:index)``. Blocks are fixed on
    the source's own grid, not on the positions the release happens to hold, so
    adding or removing a frame never moves another block's boundary. Identical
    bytes join blocks as they join groups, and an asset in no sequence is cut on
    its own. A block never straddles a fold, so two neighbouring positions sit in
    different folds only where one block ends and the next begins; see the ADR
    "A sequence split cuts contiguous blocks".
    """
    units, train, val = _cut(recipe, assets, sources)

    def fold(chosen: Sequence[_SplitUnit]) -> tuple[UUID, ...]:
        return tuple(asset.asset_id for unit in chosen for asset in unit.members)

    return SplitAssignment(
        train=fold(units[:train]),
        val=fold(units[train : train + val]),
        test=fold(units[train + val :]),
    )


def split_diagnostics(
    recipe: SplitRecipe,
    assets: Sequence[ManifestAsset],
    sources: Sequence[ManifestSource] = (),
) -> SplitDiagnostics:
    """What :func:`assign_split` would cut, described rather than listed."""
    units, train, val = _cut(recipe, assets, sources)
    if recipe.group_by is SplitGrouping.SEQUENCE:
        placed = _sequence_positions(assets, sources)
        blocks = {
            _block_name(source_id, position, _block_size(recipe))
            for positions in placed.values()
            for source_id, position in positions
        }
        unlabelled = sum(1 for asset in assets if asset.asset_id not in placed)
        declared_units = len(blocks) + unlabelled
    elif recipe.group_by is SplitGrouping.GROUP_LABEL:
        labels = {asset.group_label for asset in assets if asset.group_label is not None}
        unlabelled = sum(1 for asset in assets if asset.group_label is None)
        declared_units = len(labels) + unlabelled
    else:
        unlabelled = 0
        declared_units = len(assets)
    sizes = {
        name: SplitFoldSize(assets=sum(len(unit.members) for unit in chosen), units=len(chosen))
        for name, chosen in (
            ("train", units[:train]),
            ("val", units[train : train + val]),
            ("test", units[train + val :]),
        )
    }
    fractions = {"train": recipe.train, "val": recipe.val, "test": recipe.test}
    empty: tuple[SplitFold, ...] = tuple(
        name for name in ("train", "val", "test") if fractions[name] > 0 and not sizes[name].assets
    )
    return SplitDiagnostics(
        train=sizes["train"],
        val=sizes["val"],
        test=sizes["test"],
        merged_by_content=declared_units - len(units),
        bridged_labels=sum(len(unit.labels) for unit in units if len(unit.labels) > 1),
        unlabelled_assets=unlabelled,
        empty_folds=empty,
    )


def split_report(
    recipe: SplitRecipe,
    assets: Sequence[ManifestAsset],
    sources: Sequence[ManifestSource] = (),
    *,
    declared: Sequence[LabelClass] = (),
    consent: UnreviewedConsent | None = None,
) -> SplitReport:
    """Describe the cut ``recipe`` makes over ``assets``: per fold, and what to watch for.

    Computed from the same units :func:`assign_split` cuts, so the report and the
    folds cannot disagree. Warnings never change the cut; they say where the
    requested fractions or the fold contents are not what a reader would assume.

    ``declared`` and ``consent`` are the manifest's own: the classes the balance
    answers for, and the unlabelled assets it may not call negatives.
    """
    units, train, val = _cut(recipe, assets, sources)
    diagnostics = split_diagnostics(recipe, assets, sources)
    chosen = {
        "train": units[:train],
        "val": units[train : train + val],
        "test": units[train + val :],
    }
    fractions = {"train": recipe.train, "val": recipe.val, "test": recipe.test}
    classes = sorted({one.label_class for asset in assets for one in asset.annotations})
    units_per_class = dict.fromkeys(classes, 0)
    folds: dict[str, SplitFoldReport] = {}
    for name, members in chosen.items():
        counts = dict.fromkeys(classes, 0)
        for unit in members:
            present: set[str] = set()
            for member in unit.members:
                for one in member.annotations:
                    counts[one.label_class] += 1
                    present.add(one.label_class)
            for label in present:
                units_per_class[label] += 1
        held = sum(len(unit.members) for unit in members)
        folds[name] = SplitFoldReport(
            assets=held,
            units=len(members),
            groups=sum(len(unit.labels) for unit in members),
            annotations=counts,
            requested=fractions[name],
            actual=held / len(assets) if assets else 0.0,
        )

    reachable = sum(1 for name in folds if fractions[name] > 0)
    too_few = len(units) < reachable
    warnings: list[SplitWarning] = []
    if too_few:
        warnings.append(
            SplitWarning(
                code="too_few_units",
                message=f"the cut has {len(units)} unit(s) for {reachable} folds with a "
                f"positive fraction, so at least {reachable - len(units)} fold(s) stay empty "
                f"whatever the seed or the fractions",
            )
        )
    cause = (
        "there are fewer units than folds to fill"
        if too_few
        else f"its fraction of {len(units)} unit(s) rounds to none"
    )
    warnings.extend(
        SplitWarning(
            code="empty_fold",
            message=f"the {name} fold asked for {fractions[name] * 100:.3g}% of the release "
            f"and got no asset; {cause}",
        )
        for name in diagnostics.empty_folds
    )
    if recipe.group_by is SplitGrouping.SEQUENCE:
        warnings.extend(_sequence_warnings(recipe, assets, sources, units, chosen, diagnostics))
    elif recipe.group_by is not None and assets and diagnostics.unlabelled_assets == len(assets):
        warnings.append(
            SplitWarning(
                code="no_group_labels",
                message="the recipe groups by group label but no asset carries one, so every "
                "asset was cut on its own",
            )
        )
    elif recipe.group_by is not None and diagnostics.unlabelled_assets:
        alone = sum(len(unit.members) for unit in units if not unit.labels)
        if alone:
            warnings.append(
                SplitWarning(
                    code="partial_group_labels",
                    message=f"{diagnostics.unlabelled_assets} of {len(assets)} assets carry no "
                    f"group label and {alone} of them share no bytes with a labelled one, so "
                    f"those {alone} were cut on their own and frames correlated with them can "
                    f"land in other folds",
                )
            )
    if diagnostics.bridged_labels and recipe.group_by is not SplitGrouping.SEQUENCE:
        warnings.append(
            SplitWarning(
                code="labels_bridged",
                message=f"identical bytes joined {diagnostics.bridged_labels} group labels "
                f"into shared units, so those groups sit in one fold",
            )
        )
    if diagnostics.merged_by_content:
        warnings.append(
            SplitWarning(
                code="duplicates_merged",
                message=f"identical bytes merged {diagnostics.merged_by_content} unit(s) into "
                f"others, so the fractions count fewer units than there are assets or groups",
            )
        )
    judged = [name for name, report in folds.items() if fractions[name] > 0 and report.assets]
    for label in classes:
        if units_per_class[label] <= reachable:
            continue
        absent = [name for name in judged if not folds[name].annotations[label]]
        if absent:
            holding = [name for name in folds if folds[name].annotations[label]]
            warnings.append(
                SplitWarning(
                    code="class_missing_from_fold",
                    message=f"{label!r} is labelled in {units_per_class[label]} units but "
                    f"absent from the {', '.join(absent)} fold(s); only "
                    f"{', '.join(holding)} hold it",
                )
            )
    return SplitReport(
        recipe=recipe,
        assets=len(assets),
        merged_by_content=diagnostics.merged_by_content,
        bridged_labels=diagnostics.bridged_labels,
        unlabelled_assets=diagnostics.unlabelled_assets,
        warnings=tuple(warnings),
        balance=split_balance(
            *(
                [
                    SplitMember(one.asset_id, tuple(each.label_class for each in one.annotations))
                    for unit in chosen[name]
                    for one in unit.members
                ]
                for name in ("train", "val", "test")
            ),
            declared=[one.name for one in declared],
            unreviewed=() if consent is None else consent.asset_ids,
        ),
        **folds,
    )


def _cut(
    recipe: SplitRecipe,
    assets: Sequence[ManifestAsset],
    sources: Sequence[ManifestSource] = (),
) -> tuple[list[_SplitUnit], int, int]:
    units = _split_units(recipe, assets, sources)
    train, val = _apportion(len(units), (recipe.train, recipe.val, recipe.test))
    return units, train, val


def _split_units(
    recipe: SplitRecipe,
    assets: Sequence[ManifestAsset],
    sources: Sequence[ManifestSource] = (),
) -> list[_SplitUnit]:
    """The units a recipe cuts, in cut order: connected by shared bytes and shared groups.

    A union-find over content hashes and, when grouping, labels or sequence
    blocks. Only the partition it finds is used, and each unit is keyed and
    ordered from its members alone, so neither the input order nor the union
    order reaches the cut.
    """
    parent: dict[tuple[str, str], tuple[str, str]] = {}

    def find(node: tuple[str, str]) -> tuple[str, str]:
        root = node
        while parent.setdefault(root, root) != root:
            root = parent[root]
        while node != root:
            parent[node], node = root, parent[node]
        return root

    def join(content: tuple[str, str], group: tuple[str, str]) -> None:
        left, right = find(content), find(group)
        if left != right:
            parent[max(left, right)] = min(left, right)

    groups_of = _groups_of(recipe, assets, sources)
    for asset in assets:
        for group in groups_of.get(asset.asset_id, ()):
            join(("content", asset.content_hash), ("group", group))

    gathered: dict[tuple[str, str], list[ManifestAsset]] = {}
    for asset in assets:
        gathered.setdefault(find(("content", asset.content_hash)), []).append(asset)

    block = recipe.group_by is SplitGrouping.SEQUENCE
    units = []
    for members in gathered.values():
        ordered = tuple(sorted(members, key=lambda one: _asset_key(recipe.seed, one)))
        labels = tuple(
            sorted({group for one in members for group in groups_of.get(one.asset_id, ())})
        )
        if not labels:
            key = _asset_key(recipe.seed, ordered[0])
        elif block:
            key = _block_key(recipe.seed, labels[0])
        else:
            key = _group_key(recipe.seed, labels[0])
        units.append(_SplitUnit(key, ordered, labels))
    return sorted(units, key=lambda unit: unit.key)


def _groups_of(
    recipe: SplitRecipe,
    assets: Sequence[ManifestAsset],
    sources: Sequence[ManifestSource],
) -> dict[UUID, tuple[str, ...]]:
    """Each asset's groups under ``recipe``: its label, or the sequence blocks it is drawn in."""
    if recipe.group_by is SplitGrouping.GROUP_LABEL:
        return {
            asset.asset_id: (asset.group_label,)
            for asset in assets
            if asset.group_label is not None
        }
    if recipe.group_by is SplitGrouping.SEQUENCE:
        size = _block_size(recipe)
        return {
            asset_id: tuple(_block_name(source_id, position, size) for source_id, position in held)
            for asset_id, held in _sequence_positions(assets, sources).items()
        }
    return {}


def _sequence_positions(
    assets: Sequence[ManifestAsset], sources: Sequence[ManifestSource]
) -> dict[UUID, tuple[tuple[UUID, int], ...]]:
    """Every ``(source, position)`` each asset is drawn at; see :func:`sequence_positions`."""
    return sequence_positions({asset.asset_id: asset.clip_frames for asset in assets}, sources)


def sequence_positions(
    clip_frames: Mapping[UUID, Sequence[ManifestClipFrame]], sources: Sequence[ManifestSource]
) -> dict[UUID, tuple[tuple[UUID, int], ...]]:
    """Every ``(source, position)`` each held asset is drawn at, from clip frames and sources.

    ``clip_frames`` has one key per held asset, empty for one in no video. An
    asset in no sequence is absent from the answer. An occurrence naming an asset
    that is not held is ignored, which is what lets a caller pass a subset.
    """
    held = clip_frames.keys()
    placed: dict[UUID, set[tuple[UUID, int]]] = {}
    for asset_id, frames in clip_frames.items():
        for frame in frames:
            placed.setdefault(asset_id, set()).add((frame.source_id, frame.position))
    for source in sources:
        for occurrence in source.occurrences:
            if occurrence.asset_id in held:
                placed.setdefault(occurrence.asset_id, set()).add(
                    (source.source_id, occurrence.position)
                )
    return {
        asset_id: tuple(sorted(positions, key=lambda one: (str(one[0]), one[1])))
        for asset_id, positions in placed.items()
    }


def sequence_neighbours(
    clip_frames: Mapping[UUID, Sequence[ManifestClipFrame]], sources: Sequence[ManifestSource]
) -> frozenset[UUID]:
    """The held assets sharing a sequence with another held asset.

    These are the ones a split that ignores sequences can put in another fold
    than a neighbour; an asset alone in its sequence has none to be parted from.
    """
    by_source: dict[UUID, set[UUID]] = {}
    for asset_id, positions in sequence_positions(clip_frames, sources).items():
        for source_id, _ in positions:
            by_source.setdefault(source_id, set()).add(asset_id)
    return frozenset().union(*(held for held in by_source.values() if len(held) > 1))


def _block_size(recipe: SplitRecipe) -> int:
    if recipe.block_size is None:
        raise ValueError("a split grouped by sequence needs a block_size")
    return recipe.block_size


def _block_name(source_id: UUID, position: int, size: int) -> str:
    """One block's identity: its source and its index on that source's own grid."""
    return f"{source_id}:{position // size}"


def _block_key(seed: int, block: str) -> tuple[str, int, str]:
    return sha256_hex(f"{seed}:block:{block}".encode()), 0, block


def _sequence_boundaries(
    assets: Sequence[ManifestAsset],
    sources: Sequence[ManifestSource],
    fold_of: dict[UUID, str],
) -> int:
    """How many pairs of neighbouring held positions of one source sit in different folds.

    Neighbouring means consecutive among the positions the release holds, so a
    gap the release does not hold does not hide a pair.
    """
    by_source: dict[UUID, list[tuple[int, UUID]]] = {}
    for asset_id, positions in _sequence_positions(assets, sources).items():
        for source_id, position in positions:
            by_source.setdefault(source_id, []).append((position, asset_id))
    crossings = 0
    for held in by_source.values():
        ordered = sorted(held)
        crossings += sum(
            1
            for (_, before), (_, after) in zip(ordered, ordered[1:], strict=False)
            if fold_of[before] != fold_of[after]
        )
    return crossings


def _sequence_warnings(
    recipe: SplitRecipe,
    assets: Sequence[ManifestAsset],
    sources: Sequence[ManifestSource],
    units: Sequence[_SplitUnit],
    chosen: Mapping[str, Sequence[_SplitUnit]],
    diagnostics: SplitDiagnostics,
) -> list[SplitWarning]:
    warnings: list[SplitWarning] = []
    if assets and diagnostics.unlabelled_assets == len(assets):
        warnings.append(
            SplitWarning(
                code="no_sequences",
                message="the recipe cuts sequences but no asset sits in one, so every asset "
                "was cut on its own",
            )
        )
    elif diagnostics.unlabelled_assets:
        alone = sum(len(unit.members) for unit in units if not unit.labels)
        if alone:
            warnings.append(
                SplitWarning(
                    code="unsequenced_assets",
                    message=f"{diagnostics.unlabelled_assets} of {len(assets)} assets sit in no "
                    f"sequence and {alone} of them share no bytes with a sequenced one, so "
                    f"those {alone} were cut on their own",
                )
            )
    if diagnostics.bridged_labels:
        warnings.append(
            SplitWarning(
                code="blocks_bridged",
                message=f"identical bytes joined {diagnostics.bridged_labels} sequence blocks "
                f"into shared units, so those blocks sit in one fold",
            )
        )
    fold_of = {
        member.asset_id: name
        for name, members in chosen.items()
        for unit in members
        for member in unit.members
    }
    crossings = _sequence_boundaries(assets, sources, fold_of)
    if crossings:
        warnings.append(
            SplitWarning(
                code="sequence_boundaries",
                message=f"{crossings} pair(s) of neighbouring positions sit in different folds, "
                f"each where one block of {recipe.block_size} ends and the next begins; a "
                "larger block_size leaves fewer",
            )
        )
    return warnings


def sequence_split_refusal(
    recipe: SplitRecipe,
    assets: Sequence[ManifestAsset],
    sources: Sequence[ManifestSource] = (),
) -> SequenceSplitRefusal | None:
    """Why ``recipe`` cannot cut these assets by sequence honestly, or ``None`` if it can.

    Two cuts are refused rather than published. One where no asset sits in a
    sequence, which would cut frame by frame under a recipe whose whole promise
    is not to. And one that leaves a fold with a positive fraction empty: the
    sequences are too short for the blocks, and an evaluation fold with nothing
    in it is not an evaluation. Any other recipe answers ``None``.
    """
    if recipe.group_by is not SplitGrouping.SEQUENCE:
        return None
    placed = _sequence_positions(assets, sources)
    if not placed:
        return SequenceSplitRefusal(
            reason="no_sequence",
            block_size=_block_size(recipe),
            message="no asset in this release sits in a sequence (a video import or an imported "
            "sequence), so a split by sequence would cut frame by frame; group by "
            "group_label or split per asset instead",
        )
    diagnostics = split_diagnostics(recipe, assets, sources)
    if not diagnostics.empty_folds:
        return None
    size = _block_size(recipe)
    blocks = {
        _block_name(source_id, position, size)
        for positions in placed.values()
        for source_id, position in positions
    }
    sequences = {source_id for positions in placed.values() for source_id, _ in positions}
    units = diagnostics.train.units + diagnostics.val.units + diagnostics.test.units
    if diagnostics.bridged_labels:
        message = (
            f"identical bytes joined {diagnostics.bridged_labels} of {len(blocks)} block(s) "
            f"into shared units, leaving {units} unit(s), so the "
            f"{', '.join(diagnostics.empty_folds)} fold(s) stay empty; a smaller block_size "
            f"cannot separate repeated frames, so drop the repeats or the fold's fraction to 0"
        )
    else:
        message = (
            f"{len(sequences)} sequence(s) cut into blocks of {size} position(s) give "
            f"{len(blocks)} block(s) and {units} unit(s), which leaves the "
            f"{', '.join(diagnostics.empty_folds)} fold(s) empty; a sequence this short cannot "
            f"be split honestly at this block size, so lower block_size, add frames, or drop "
            f"the fold's fraction to 0"
        )
    return SequenceSplitRefusal(
        reason="empty_folds",
        empty_folds=diagnostics.empty_folds,
        block_size=size,
        sequences=len(sequences),
        blocks=len(blocks),
        joined_blocks=diagnostics.bridged_labels,
        units=units,
        message=message,
    )


def _group_key(seed: int, label: str) -> tuple[str, int, str]:
    return sha256_hex(f"{seed}:group:{label}".encode()), 0, label


def _asset_key(seed: int, asset: ManifestAsset) -> tuple[str, int, str]:
    """An asset's place in the ordering: its content first, its id to break a tie.

    The ``1`` sorts an asset after a group whose key it could only equal by a
    SHA-256 collision, so the ordering stays total.
    """
    return sha256_hex(f"{seed}:{asset.content_hash}".encode()), 1, str(asset.asset_id)


def _apportion(total: int, fractions: tuple[float, float, float]) -> tuple[int, int]:
    """How many units the first two folds take; the third gets what is left.

    Largest remainder: floor every share, then hand the shortfall out one at a
    time to the folds with the largest fractional parts, ties going to the
    earlier fold. Returning two numbers rather than three is the invariant, not a
    shortcut — a caller slicing ``[:a]``, ``[a:a + b]`` and ``[a + b:]`` cannot
    drop an asset whatever arithmetic produced ``a`` and ``b``.
    """
    exact = [total * fraction for fraction in fractions]
    counts = [math.floor(value) for value in exact]
    shortfall = max(0, total - sum(counts))
    closest = sorted(range(len(counts)), key=lambda fold: (counts[fold] - exact[fold], fold))
    for fold in closest[:shortfall]:
        counts[fold] += 1
    return counts[0], counts[1]


class Release(BaseModel):
    """An immutable, exportable snapshot of a Dataset.

    Frozen, so the refusal to mutate one belongs to the type rather than to a
    service: there is no ``ReleaseService.update`` needing a guard, and assigning
    to a field raises. The only thing that removes a release is deleting its
    project, whose cascade takes it — and even then the manifest blob survives,
    because blobs are never deleted.

    ``manifest_hash`` names the document in the blob store. ``schema_version``,
    ``asset_count`` and ``annotation_count`` are a **read cache** of facts that
    also live inside that document, kept out here so listing a dataset's releases
    does not have to open a blob per row. A cache can drift, so
    ``ReleaseService.verify`` cross-checks all three against the parsed manifest
    instead of trusting them.

    ``unreviewed_asset_count`` caches how many assets the manifest's
    ``unreviewed_consent`` names, zero when the publish needed no consent, and is
    cross-checked the same way.

    ``created_at`` and ``visionset_version`` are the generation metadata, and they
    live out here precisely because they must not be in the document — see the
    module docstring.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    dataset_id: UUID
    tag: str
    manifest_hash: str
    schema_version: int = Field(ge=1)
    asset_count: int = Field(ge=0)
    annotation_count: int = Field(ge=0)
    split: SplitRecipe | None = None
    unreviewed_asset_count: int = Field(default=0, ge=0)
    excluded_estimated_depth_count: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    #: Which build published this. Stamped by ``ReleaseService`` from
    #: ``visionset.__version__``; the domain has no business knowing about
    #: packaging, so it holds the string and asks nothing about it.
    visionset_version: str = ""

    @field_validator("created_at")
    @classmethod
    def _created_at_is_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("created_at must be timezone-aware (UTC)")
        return value.astimezone(UTC)


class UnreviewedBatch(BaseModel):
    """One batch holding unreviewed work on assets a release would snapshot.

    An open batch, or one completed or deleted since that emptied the assets unreviewed.
    ``asset_ids`` is capped by the service; ``asset_count`` is the true total.
    """

    model_config = ConfigDict(frozen=True)

    batch_id: UUID
    batch_name: str
    asset_count: int = Field(ge=1)
    asset_ids: tuple[UUID, ...]


class ReleaseVerification(BaseModel):
    """What ``ReleaseService.verify`` found, blob by blob.

    A report rather than a boolean, and rather than an exception: the question
    "is this release still intact?" has more than two useful answers, and someone
    looking at a damaged workspace needs the list, not the verdict.

    ``missing`` and ``corrupt`` are different faults with different remedies — a
    blob that is gone was never written or was deleted out from under us, while a
    blob whose bytes no longer hash to its own name was altered in place — so
    they are never merged into one list.

    ``manifest_intact`` is settled first, and when it is false ``checked`` is zero
    and every list is empty: a document that has been altered is not an inventory
    worth walking.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    release_id: UUID
    manifest_hash: str
    manifest_intact: bool
    checked: int = Field(default=0, ge=0)
    missing: tuple[str, ...] = ()
    corrupt: tuple[str, ...] = ()
    #: Where the release row disagrees with the document it names, if anywhere.
    #: Empty is the ordinary answer, and anything in here is a bug in this build
    #: rather than damage to the workspace — which is why it reads as a sentence.
    cache_mismatches: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        """Whether everything this release names is present and unaltered."""
        return (
            self.manifest_intact
            and not self.missing
            and not self.corrupt
            and not self.cache_mismatches
        )


# Three values because a boolean is two answers wearing one word.
# ``supported=false`` read as "absent from the output" where ``_compatibility``
# computed it and as "convert it to something I can write" where the YOLO and VOC
# exporters consumed it, so a user consenting to lose three annotations received
# two of them back as boxes under the polygon's own class name — output that was
# well-formed and not what the report had promised.
#
# A ``StrEnum`` for the reason ``SourceKind`` is one and ``DatasetChange``'s
# operation is not: the kernel branches on this value, no foreign writer produces
# one, and the set grows deliberately. The docstring is short because this enum
# reaches ``openapi.json`` verbatim and a bug narrative is not API documentation.
class ClassExportStatus(StrEnum):
    """What one format does with one class: writes it, reduces it, or drops it."""

    #: Written as it stands. The format declares this geometry in
    #: ``supported_geometries``.
    SUPPORTED = "supported"
    #: Written, but not as it stands — the format declares this geometry in
    #: ``degraded_geometries``, so an annotation of this class reaches the output
    #: having lost something the kernel could represent. A polygon written as its
    #: axis-aligned bounding box is the case this exists for.
    DEGRADED = "degraded"
    #: Not written at all. The format declares this geometry in neither set, so
    #: an annotation of this class is absent from the output.
    DROPPED = "dropped"


class ClassCompatibility(BaseModel):
    """One class and one of its geometries, judged against one format.

    A class accepts a *set* of geometries, and a format's answer can differ
    across that set — a class holding boxes and polygons is, to a boxes-only
    format, one half written whole and one half reduced. So the row is per
    ``(label_class, geometry)`` and a class contributes as many rows as it has
    geometries. One row per class could only report one of the two answers, and
    would describe the output wrongly whichever it picked.

    A cropping resize in the export's recipe is the one exception to one row
    per ``(label_class, geometry)``: the labels it cut away or cut down are
    counted in rows of their own, ``dropped`` and ``degraded``, with
    ``cropped_by`` naming the strategy, and the class's other row counts only
    what the crop left alone. Every row's count is then the labels that meet
    its status, so totals summed by status agree with the report's.

    A lossy augmentation adds rows of the same two statuses with
    ``augmented_by`` naming its op. They count **variant copies** — a label
    the turn of one augmented variant cut away or cut down — never the
    release's own labels, which the base image writes whatever its variants
    lose; the class's other row still counts every one of those.

    Per class rather than per annotation, and the counts are what make it useful:
    "polygon is unsupported" is a fact about the schema, while "polygon is
    unsupported, 1,204 annotations across 310 assets" is the number somebody
    decides on. It is the same argument ``ClassCountOut`` makes for
    ``DatasetStats`` — a thousand labels over a thousand images and the same
    thousand over ten are the same total and a very different loss.

    ``reason`` is filled for anything other than :attr:`ClassExportStatus.SUPPORTED`,
    and it states what actually happens: a dropped class says it is not written,
    a degraded one says it *is* written and what it loses. A supported class has
    nothing to explain, and an empty string there would read as a reason nobody
    wrote down.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    label_class: str
    geometry: GeometryType
    #: The two questions a single ``supported: bool`` was being asked — "is this
    #: written?" and "is this written intact?" — are :attr:`carried` and
    #: :attr:`supported` below, and they are properties rather than stored fields
    #: so no report can carry a pair that disagree.
    status: ClassExportStatus
    #: Annotations of this class in the release. Zero is normal and is *not* a
    #: problem: a class the schema declares and nobody used excludes nothing, so
    #: it never makes a report incompatible however unsupported its geometry is.
    annotations: int = Field(ge=0)
    assets: int = Field(ge=0)
    reason: str | None = None
    cropped_by: ResizeStrategy | None = None
    augmented_by: str | None = None

    @property
    def supported(self) -> bool:
        """Written with nothing lost. The narrow half of the old boolean."""
        return self.status is ClassExportStatus.SUPPORTED

    @property
    def carried(self) -> bool:
        """Present in the output at all, intact or reduced.

        The half a user weighing "what disappears?" is actually asking about,
        and the one the old boolean answered wrongly for a polygon in YOLO.
        """
        return self.status is not ClassExportStatus.DROPPED


class ExportFacet(StrEnum):
    """What a release can hold beside its geometries, which a lossy format may not write.

    An exporter's ``loses`` names the facets its ``lossy`` declaration covers,
    and consent is asked only for those the written labels actually hold.
    A field added to the manifest that a format could drop is a facet here too,
    or a format declaring ``loses`` would export it away without asking.
    """

    ATTRIBUTES = "attributes"
    CONFIDENCE = "confidence"
    #: A label drawn by a model or imported, or naming a model; ``human`` alone is the default.
    PROVENANCE = "provenance"
    TRACKS = "tracks"
    SEQUENCES = "sequences"
    GROUPS = "groups"
    CALIBRATION = "calibration"
    KEYPOINT_NAMES = "keypoint_names"
    #: A polyline recording a ``VertexVisibility`` per point, which a format
    #: with no per-vertex slot drops.
    VERTEX_VISIBILITY = "vertex_visibility"
    #: A polyline recording ``UNLABELED`` for a point: nobody judged it, which a
    #: format with only a seen-or-hidden flag per point cannot say. A format
    #: dropping ``VERTEX_VISIBILITY`` whole is reported for that alone.
    UNJUDGED_VERTICES = "unjudged_vertices"
    #: An image's depth map, which a format declaring no ``writes_depth`` drops,
    #: as does an export through a pre-processing recipe with a step that
    #: cannot carry one; a recipe that carries every map is only noted.
    DEPTH = "depth"
    #: A depth map's exact float32 metres, which a format quantising depth rounds.
    DEPTH_PRECISION = "depth_precision"
    #: A text region's transcription, which a format declaring no ``writes_text``
    #: drops. Never informational: a text region without its string is a different label.
    TRANSCRIPTION = "transcription"


#: Facets whose omission is reported but never asks for consent: no training
#: representation reads them, and the release keeps them. Every other facet
#: (attributes, tracks, calibration, keypoint names, vertex visibility, ...)
#: can be task-relevant, so a format dropping one asks. A facet added to
#: ``ExportFacet`` is consent-requiring until it is named here.
INFORMATIONAL_FACETS: Final[frozenset[ExportFacet]] = frozenset(
    {ExportFacet.CONFIDENCE, ExportFacet.PROVENANCE, ExportFacet.GROUPS}
)


def holds_text(manifest: Manifest, written: frozenset[UUID]) -> bool:
    """Whether a label in ``written`` is of a class that designates a transcription."""
    designating = {one.name for one in manifest.classes if one.text is not None}
    return bool(designating) and any(
        label.id in written and label.label_class in designating
        for asset in manifest.assets
        for label in asset.annotations
    )


def held_facets(manifest: Manifest, written: frozenset[UUID]) -> frozenset[ExportFacet]:
    """The facets ``manifest``'s assets, and the labels of theirs in ``written``, hold."""
    held: set[ExportFacet] = set()
    named = {one.name for one in manifest.classes if one.keypoints is not None}
    for asset in manifest.assets:
        for one in (label for label in asset.annotations if label.id in written):
            if one.attributes:
                held.add(ExportFacet.ATTRIBUTES)
            if one.confidence is not None:
                held.add(ExportFacet.CONFIDENCE)
            if one.provenance != "human" or one.model_ref is not None:
                held.add(ExportFacet.PROVENANCE)
            if one.geometry.type == GeometryType.KEYPOINTS and one.label_class in named:
                held.add(ExportFacet.KEYPOINT_NAMES)
            if one.geometry.type == GeometryType.POLYLINE and one.geometry.visibility is not None:
                held.add(ExportFacet.VERTEX_VISIBILITY)
                if VertexVisibility.UNLABELED in one.geometry.visibility:
                    held.add(ExportFacet.UNJUDGED_VERTICES)
        if asset.group_label is not None:
            held.add(ExportFacet.GROUPS)
        if asset.calibration is not None or asset.frame is not None:
            held.add(ExportFacet.CALIBRATION)
    if any(one.annotation_id in written for track in manifest.tracks for one in track.observations):
        held.add(ExportFacet.TRACKS)
    assets = {asset.asset_id for asset in manifest.assets}
    if any(one.asset_id in assets for source in manifest.sources for one in source.occurrences):
        held.add(ExportFacet.SEQUENCES)
    return frozenset(held)


class ModalityCompatibility(BaseModel):
    """The assets of one modality a format cannot write, and the labels they take with them.

    A row exists only for a modality the release holds and the format does not
    declare in ``supported_modalities``: those assets are absent from the output
    whole, so they are counted by asset, not by class.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    modality: Modality
    assets: int = Field(ge=1)
    annotations: int = Field(ge=0)
    reason: str


class ExportCompatibility(BaseModel):
    """What one format would lose from one release, worked out before writing.

    Deliberately **computed from the frozen manifest** rather than from live
    membership: an export describes a release, and a release is a snapshot. Two
    runs against one release therefore agree forever, which is what lets the same
    document be shown in a consent dialog, attached to a refusal and written into
    the output.

    ``compatible`` is the whole answer, and it is *not* the same question as
    ``Exporter.lossy``. That flag is the format's blanket statement about
    everything a capability list cannot see — attributes, confidence, provenance
    — and it is true or false for the format forever. This is about **this
    release**: a bbox-only format meeting a bbox-only release excludes nothing,
    and the report says so with numbers.

    Both are consulted: a format that declares itself lossless still cannot
    silently drop a geometry it never claimed to write, and a lossy format asks
    when the written labels hold a facet its ``loses`` names (``uncarried``),
    or always when it names none.

    ``classes`` sorts by name. Canonical ordering belongs to the artifact rather
    than to whoever built it, which is the rule ``Manifest`` already follows and
    the reason this document is stable enough to hash, diff or attach.
    """

    # ``populate_by_name`` is what makes the alias below safe to round-trip: the
    # document written into an export directory has to parse back into this
    # model, and an alias with no way in would make the file write-only.
    model_config = ConfigDict(frozen=True, extra="forbid")

    release_id: UUID
    #: Serialized as ``format``, and the **only** aliased field in the domain.
    #: It is here because this one document is written to disk by the kernel and
    #: published by three surfaces, so their spellings have to agree exactly.
    #: ``visionset.wire`` and ``server/models.py`` say ``format`` for the same
    #: reason ``export_result`` does; the kernel says ``format_name`` because
    #: ``Exporter.format_name`` does. The alias is what lets both be true, and
    #: ``test_the_report_on_disk_is_the_document_the_surfaces_publish`` is what
    #: keeps it true. Both halves are spelled out — ``serialization_alias`` for
    #: the way out, ``validation_alias=AliasChoices(...)`` for the way back in —
    #: rather than one ``alias`` with ``populate_by_name``, because the pydantic
    #: mypy plugin builds ``__init__`` from ``alias`` alone and every keyword
    #: construction in the kernel would stop type-checking.
    format_name: str = Field(
        serialization_alias="format",
        validation_alias=AliasChoices("format", "format_name"),
    )
    #: The target the release was judged for, or ``None`` when it was judged
    #: against the format alone. A target can only take away, so a report
    #: carrying one may say dropped where the format's own report says carried;
    #: the name is what lets a reader of the file tell which question it answers.
    target: str | None = None
    #: Nothing in this release would be dropped **or reduced** by this format's
    #: capabilities. Still one word for the whole verdict, and still the gate on
    #: consent: a degraded annotation loses information, so it asks.
    compatible: bool
    #: The format's own blanket declaration, carried so a reader of the report
    #: alone can tell "this release is clean" from "this format loses nothing".
    format_is_lossy: bool
    #: ``export_release`` refuses this export unless ``allow_lossy`` is passed:
    #: this release is not ``compatible``, ``uncarried`` holds a facet outside
    #: ``INFORMATIONAL_FACETS``, or the format declares itself lossy without
    #: saying what it loses. Informational omissions are reported in ``uncarried``
    #: and ask for nothing.
    #: The one rule behind both ``check`` and the gate, so they cannot disagree;
    #: ``compatible`` stays the release verdict and never absorbs the declaration.
    consent_required: bool
    #: The sentence ``export_release`` refuses with whatever the consent, or
    #: ``None``. Set when the export would write none of the labels the release
    #: holds, a recipe step does not suit the target, or the format cannot write
    #: what the release holds; ``consent_required`` is then false, as no
    #: ``allow_lossy`` accepts it.
    refusal: str | None = None
    #: Annotations that will be **absent** from the output.
    #:
    #: Dropped only. Counting degraded annotations here too would make it the
    #: number a user weighs while describing something else — three reported as
    #: excluded, two of them written as boxes. The number that disappears is the
    #: number worth having under this name.
    excluded_annotations: int = Field(default=0, ge=0)
    excluded_assets: int = Field(default=0, ge=0)
    #: Annotations that will be **present but reduced** — a polygon arriving as
    #: its bounding box. Beside the excluded counts rather than folded into them,
    #: because "gone" and "coarser" are different things to consent to.
    degraded_annotations: int = Field(default=0, ge=0)
    degraded_assets: int = Field(default=0, ge=0)
    classes: tuple[ClassCompatibility, ...] = ()
    #: Assets the format cannot open at all, one row per modality. Their labels
    #: are counted here and in ``excluded_annotations``, and not in ``classes``,
    #: which judge only what reaches the format.
    dropped_modalities: tuple[ModalityCompatibility, ...] = ()
    #: Assets a single-tag format, or a class tree, leaves out whole because
    #: they carry no tag it writes. Counted here for being absent; one also carrying a dropped label
    #: is counted in ``excluded_assets`` and ``classes`` for that label as usual.
    untagged_assets: int = Field(default=0, ge=0)
    #: What the written labels hold that the format's ``loses`` says it does not write.
    uncarried: tuple[ExportFacet, ...] = ()
    #: What the format writes in place of something no release holds, such as a
    #: placeholder calibration, in the exporter's own words. It asks for nothing.
    format_notes: tuple[str, ...] = ()
    #: The classes the export was asked to keep or remove, and what that removed.
    #: Requested, not a loss: it is counted here alone, never in the
    #: ``excluded_*`` counts, ``compatible`` or ``consent_required``. Omitted
    #: when the export writes every class.
    class_selection: ClassSelectionAccounting | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="before")
    @classmethod
    def _derive_consent(cls, data: object) -> object:
        if (
            isinstance(data, dict)
            and "consent_required" not in data
            and "compatible" in data
            and "format_is_lossy" in data
        ):
            return {
                **data,
                "consent_required": bool(data["format_is_lossy"]) or not data["compatible"],
            }
        return data

    @field_validator("classes")
    @classmethod
    def _by_name(cls, value: tuple[ClassCompatibility, ...]) -> tuple[ClassCompatibility, ...]:
        return tuple(sorted(value, key=lambda one: one.label_class))

    @property
    def excluded(self) -> tuple[ClassCompatibility, ...]:
        """The classes that will not be in the output. Empty when nothing is dropped."""
        return tuple(
            one
            for one in self.classes
            if one.status is ClassExportStatus.DROPPED and one.annotations > 0
        )

    @property
    def degraded(self) -> tuple[ClassCompatibility, ...]:
        """The classes that will be in the output, reduced.

        Separate from :attr:`excluded` rather than a flag on it, so a surface
        listing "what you lose" cannot print a class under a heading that says it
        is not there. Both are empty when :attr:`compatible`.
        """
        return tuple(
            one
            for one in self.classes
            if one.status is ClassExportStatus.DEGRADED and one.annotations > 0
        )


def single_tag(
    annotations: Sequence[ManifestAnnotation],
) -> tuple[ManifestAnnotation | None, tuple[ManifestAnnotation, ...]]:
    """The tag a single-tag format keeps on one asset, and the tags it drops.

    The first by class name in code-point order, the order a class-directory
    loader sorts its directories in, so the choice depends on the tags alone.
    The kernel refuses a second tag of one class, so names do not tie.
    """
    tags = sorted(
        (one for one in annotations if one.geometry.type == GeometryType.CLASSIFICATION_TAG),
        key=lambda one: one.label_class,
    )
    if not tags:
        return None, ()
    return tags[0], tuple(tags[1:])
