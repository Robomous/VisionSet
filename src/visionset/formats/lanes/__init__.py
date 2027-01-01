# usage: from visionset.formats.lanes import TuSimpleExporter, CuLaneExporter
"""The five lane formats: TuSimple, CurveLanes, BDD100K, CULane, OpenLane 2D.

The port of v1's ``lane_utils.py`` (442 LOC), which is the workload VisionSet's
predecessor actually ran. Every judgement about *what a lane is* — its style, its
colour, its role on the road, and above all its left-to-right order — lives once
in :mod:`._core`; these classes decide a directory layout and a serialization and
nothing else.

## Six exporter functions, five plugins

v1 has six exporter functions and its own HTTP endpoint zipped two of them
together: ``export_culane_txt`` and ``export_culane_mask`` are the annotation
file and the segmentation mask of **one** dataset format, and a caller asking for
CULane wants both. So :class:`CuLaneExporter` writes both, and the count of
plugins is five while the count of ported exporters is six.

## Every one of them is lossy, and only one is lossy about the geometry

Four write the vertices they were given. Only TuSimple does not, and the
difference is declared rather than described: TuSimple's file format *is* "the X
where the lane crosses each of these rows", so a lane goes in as vertices and
comes out as samples on a fixed grid. That is the third export state — carried,
but reduced — so ``polyline`` is in ``degraded_geometries`` there and in
``supported_geometries`` in the other four.

``lossy`` is ``True`` for all five anyway, and the reason is the one YOLO has: a
lane file has fields for a lane, and the domain lets an annotation carry
arbitrary attributes, a confidence, a provenance and an id that none of these
formats has anywhere to put. The three lane attributes are mapped into each
format's own vocabulary where one exists (:data:`._core.BDD100K_CATEGORIES`,
:data:`._core.OPENLANE_CATEGORIES`) and dropped where none does.

**A lane reaching past the picture's edge is written as drawn.** An open path cut at the
edge can become several, which none of the five can say are one lane, so each writes the
part outside too and the compatibility report counts such lanes. TuSimple samples only
rows of the picture, so only what crosses its left or right edge is written there, and
CULane's mask holds only what is on the picture.

**Per-vertex visibility reaches exactly one of them.** ``PolylineGeometry``
carries an optional ``visibility``, one ``VertexVisibility`` per point. OpenLane
2D has a per-point ``visibility`` array and writes it; :func:`_openlane_lines`
says how three states land on its binary flag. TuSimple, CurveLanes, BDD100K
and CULane have no per-vertex slot, so they drop it, and say so: their ``loses``
names every facet, so a release holding a polyline that records visibility
reports ``vertex_visibility`` as uncarried and needs consent. OpenLane 2D's
``loses`` names every facet but the three it writes (vertex visibility, tracks,
sequences), so a release holding an ``unlabeled`` vertex reports
``unjudged_vertices``; ``loses_in`` adds tracks and sequences when a sequence
cannot be laid out as a segment.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final
from uuid import UUID

from visionset.formats._extent import AS_DRAWN, past_edge_notes
from visionset.formats._layout import (
    IMAGES_DIRNAME,
    dimensions_of,
    folds_of,
    held_frames,
    refusal_of,
    write_image,
    write_image_as,
)
from visionset.formats._targets import self_target
from visionset.formats.lanes._core import (
    BDD100K_CATEGORIES,
    CULANE_SLOTS,
    DIRECTIONS,
    OPENLANE_CATEGORIES,
    OTHER,
    Lane,
    interpolate_x,
    is_y_monotonic,
    lanes_of,
    refuse,
)
from visionset.formats.lanes.reader import (
    CATEGORY_NAMES,
    POSITIONS,
    SECONDS_PER_TICK,
    UNNAMED_CATEGORY_PREFIX,
)
from visionset.formats.lanes.reader import SEGMENT_PREFIX as OPENLANE_SEGMENT_PREFIX
from visionset.formats.lanes.reader import OpenLane2dImporter as OpenLane2dImporter
from visionset.kernel.domain import (
    ExportFacet,
    GeometryType,
    Manifest,
    ManifestAsset,
    ManifestSource,
    ManifestTrack,
    PolylineGeometry,
    Release,
    SplitAssignment,
    VertexVisibility,
)
from visionset.kernel.domain.preprocessing_transform import on_canvas
from visionset.kernel.ports import ContentReader

#: Where per-image label files go, beside ``images/``.
LABELS_DIRNAME: Final = "labels"

#: How many digits a coordinate keeps, matching the COCO exporter.
PRECISION: Final = 4

#: The row spacing TuSimple samples at, in pixels. The format's own constant.
TUSIMPLE_ROW_STEP: Final = 10

#: TuSimple's sentinel for "this lane does not cross this row".
TUSIMPLE_ABSENT: Final = -2

#: How wide a lane is painted into a CULane segmentation mask, in pixels.
#:
#: Sixteen, which is what CULane's own ``laneseg_label_w16`` directory is named
#: after — the number is part of the format, not a rendering preference.
CULANE_MASK_WIDTH: Final = 16

#: Where CULane's masks go. The upstream dataset's own directory name.
CULANE_MASK_DIRNAME: Final = f"laneseg_label_w{CULANE_MASK_WIDTH}"

#: Upstream OpenLane's curbside categories.
OPENLANE_LEFT_CURB: Final = 20
OPENLANE_RIGHT_CURB: Final = 21

#: A class named after an upstream category writes that category back.
_OPENLANE_CATEGORY_IDS: Final = {name: category for category, name in CATEGORY_NAMES.items()}

#: ``position_role`` → OpenLane's ``attribute``, the reader's map inverted.
_OPENLANE_ATTRIBUTES: Final = {role: attribute for attribute, role in POSITIONS.items()}


class TuSimpleExporter:
    """TuSimple: one JSONL file per fold, lanes sampled on a fixed row grid."""

    format_name = "tusimple"

    lossy = True
    loses = frozenset(ExportFacet)

    #: Nothing arrives intact; see ``degraded_geometries``.
    supported_geometries: frozenset[GeometryType] = frozenset()

    #: A lane is resampled onto ``h_samples``, so the vertices that went in are
    #: not the numbers that come out. Structural, not rounding — the other four
    #: formats write the vertices and declare ``polyline`` supported.
    degraded_geometries = frozenset({GeometryType.POLYLINE})

    supported_modalities = frozenset({"image"})

    #: The one self-named target whose geometries are not the supported set:
    #: that set is empty here, everything arriving degraded, and a target must
    #: carry at least one geometry — so it names the polyline this format writes.
    targets = self_target(format_name, frozenset({GeometryType.POLYLINE}))

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        """How many lanes cross a sampled row past the picture's left or right edge."""
        past = sum(
            1
            for asset in manifest.assets
            if asset.width is not None and asset.height is not None
            for lane in lanes_of(asset)
            if is_y_monotonic(lane.points)
            and any(
                x is not None and not on_canvas(x, 0.0, asset.width, asset.height)
                for x in _tusimple_xs(asset, lane)
            )
        )
        if not past:
            return ()
        return (
            f"{past} label(s) reach past the picture's edge and are sampled as drawn, so a "
            "row they cross there holds an X outside the picture",
        )

    def refusal_in(self, manifest: Manifest) -> str | None:
        """Why a lane cannot be sampled by row, as :meth:`export` raises it."""
        return refusal_of(_require_ascending, manifest)

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None:
        _require_ascending(manifest)
        rows: dict[str, list[str]] = {}
        for asset, fold, name in _walk(manifest, dest, content, assignment):
            entry = _tusimple_entry(asset, f"{IMAGES_DIRNAME}/{fold}/{name}")
            rows.setdefault(fold, []).append(json.dumps(entry, allow_nan=False))

        for fold, lines in rows.items():
            # `.json` holding JSON Lines is TuSimple's own convention, not a
            # mistake: `label_data_0313.json` in the upstream dataset is one JSON
            # object per line, and a reader written against TuSimple expects it.
            target = dest / f"label_data_{fold}.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


class CurveLanesExporter:
    """CurveLanes: one ``.lines.json`` per image, vertices written as given."""

    format_name = "curvelanes"

    lossy = True
    loses = frozenset(ExportFacet)
    supported_geometries = frozenset({GeometryType.POLYLINE})
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})

    targets = self_target(format_name, supported_geometries)

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        """How many lanes reach past their picture's edge, which is where they are written."""
        return past_edge_notes(manifest, self.supported_geometries, AS_DRAWN)

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None:
        for asset, fold, _ in _walk(manifest, dest, content, assignment):
            lines = [
                [{"x": round(x, PRECISION), "y": round(y, PRECISION)} for x, y in lane.points]
                for lane in lanes_of(asset)
            ]
            _write_json(dest / LABELS_DIRNAME / fold, asset, ".lines.json", {"Lines": lines})


class Bdd100kLaneExporter:
    """BDD100K lane marking: one JSON per image, ``poly2d`` with open vertices."""

    format_name = "bdd100k-lane"

    lossy = True
    loses = frozenset(ExportFacet)
    supported_geometries = frozenset({GeometryType.POLYLINE})
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})

    targets = self_target(format_name, supported_geometries)

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        """How many lanes reach past their picture's edge, which is where they are written."""
        return past_edge_notes(manifest, self.supported_geometries, AS_DRAWN)

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None:
        for asset, fold, _ in _walk(manifest, dest, content, assignment):
            labels = [_bdd_label(index, lane) for index, lane in enumerate(lanes_of(asset))]
            _write_json(
                dest / LABELS_DIRNAME / fold,
                asset,
                ".json",
                {"name": asset.content_hash, "labels": labels},
            )


class CuLaneExporter:
    """CULane: ``.lines.txt`` per image, plus the four-slot segmentation mask."""

    format_name = "culane"

    lossy = True
    loses = frozenset(ExportFacet)

    #: The ``.lines.txt`` carries every vertex, so the geometry arrives intact.
    #: The mask is an additional artifact rather than a substitute for it — which
    #: is exactly why both are written by one plugin.
    supported_geometries = frozenset({GeometryType.POLYLINE})
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})

    targets = self_target(format_name, supported_geometries)

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        """How many lanes reach past their picture's edge, which is where they are written."""
        return past_edge_notes(manifest, self.supported_geometries, AS_DRAWN)

    def refusal_in(self, manifest: Manifest) -> str | None:
        """Why two lanes claim one mask slot, as :meth:`export` raises it."""
        return refusal_of(_require_slots, manifest)

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None:
        _require_slots(manifest)
        for asset, fold, _ in _walk(manifest, dest, content, assignment):
            lanes = lanes_of(asset)
            target = dest / LABELS_DIRNAME / fold
            target.mkdir(parents=True, exist_ok=True)
            # Integers, because CULane's own files are integers. Sub-pixel
            # precision is lost and that is not `degraded_geometries`: the same
            # rounding is what YOLO does at four decimal places, and every vertex
            # is still present, in order, unconverted.
            text = "".join(
                " ".join(f"{round(x)} {round(y)}" for x, y in lane.points) + "\n" for lane in lanes
            )
            (target / f"{asset.content_hash}.lines.txt").write_text(text, encoding="utf-8")
            _write_culane_mask(asset, lanes, dest / CULANE_MASK_DIRNAME / fold)


class OpenLane2dExporter:
    """OpenLane 2D: one JSON per frame, upstream's layout, a segment per image sequence.

    A lane is written the way upstream OpenLane's 2D evaluation reads it: ``uv``
    as ``[[u...], [v...]]``, ``category`` an upstream category integer,
    ``attribute`` its left-to-right position (``1`` to ``4``, else ``0``) and a
    float ``visibility`` per point. ``track_id`` is the integer of the track
    observing the lane, and ``null`` on a lane no track observes: an identity is
    never invented. ``xyz`` is not written, because VisionSet holds no 3D lane.

    Every image sequence of the release that holds a lane is a
    ``segment-<source-id>/`` directory under its fold, each frame named by its
    timestamp in OpenLane's 10 ns units, so the importer reads the segment back
    as one sequence and its lanes' ``track_id`` back as tracks. A frame holds the
    lanes observed at its position and, at the first position holding its asset,
    the asset's untracked lanes. A sequence with a frame of unknown timing, or
    two frames of one timestamp, cannot be named that way and is written as
    single frames with every ``track_id`` null. Every other image is
    ``<hash>.json`` directly under its fold.
    """

    format_name = "openlane-2d"

    lossy = True
    loses = frozenset(ExportFacet) - {
        ExportFacet.VERTEX_VISIBILITY,
        ExportFacet.TRACKS,
        ExportFacet.SEQUENCES,
    }
    supported_geometries = frozenset({GeometryType.POLYLINE})
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})

    targets = self_target(format_name, supported_geometries)

    def loses_in(self, manifest: Manifest) -> frozenset[ExportFacet]:
        """Tracks and sequences of a sequence not written as a segment, which do not survive."""
        segments = _openlane_segment_stems(manifest)
        held = {asset.asset_id for asset in manifest.assets}
        lost: set[ExportFacet] = set()
        for source in manifest.sources:
            if source.source_id in segments:
                continue
            if any(one.asset_id in held for one in source.occurrences):
                lost.add(ExportFacet.SEQUENCES)
        polylines = _polyline_ids(manifest)
        if any(
            track.source_id not in segments
            and any(one.annotation_id in polylines for one in track.observations)
            for track in manifest.tracks
        ):
            lost.add(ExportFacet.TRACKS)
        return frozenset(lost)

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        """The lanes past the edge, and the flag a lane recording no visibility is given."""
        past = past_edge_notes(manifest, self.supported_geometries, AS_DRAWN)
        if not any(
            isinstance(annotation.geometry, PolylineGeometry)
            and annotation.geometry.visibility is None
            for asset in manifest.assets
            for annotation in asset.annotations
        ):
            return past
        return (
            *past,
            "openlane-2d writes every point of a lane that records no per-vertex "
            "visibility as visible (1.0), the flag OpenLane gives a point nobody "
            "marked, and its importer reads that back as visible.",
        )

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None:
        _validate_manifest_classes(manifest)
        folds = folds_of(manifest, assignment)
        frames = _openlane_segments(manifest)
        in_segment = {frame.asset.content_hash for frame in frames}
        for frame in frames:
            fold = folds[frame.asset.asset_id]
            into = f"{fold}/{OPENLANE_SEGMENT_PREFIX}{frame.source_id}"
            name = write_image_as(frame.asset, dest / IMAGES_DIRNAME / into, frame.stem, content)
            _write_openlane(dest / LABELS_DIRNAME / into, frame.stem, f"{into}/{name}", frame.lanes)
        for asset in manifest.assets:
            if asset.content_hash in in_segment:
                continue
            fold = folds[asset.asset_id]
            name = write_image(asset, dest / IMAGES_DIRNAME / fold, content)
            lanes: list[tuple[Lane, int | None]] = [(lane, None) for lane in lanes_of(asset)]
            _write_openlane(
                dest / LABELS_DIRNAME / fold, asset.content_hash, f"{fold}/{name}", lanes
            )


def _walk(
    manifest: Manifest,
    dest: Path,
    content: ContentReader,
    assignment: SplitAssignment | None,
) -> list[tuple[ManifestAsset, str, str]]:
    """Copy every image into its fold; hand back each asset, its fold and its filename.

    All five exporters do exactly this and then write labels; the images are
    copied here so a lane format cannot forget them and produce labels pointing at
    nothing. The **filename** comes back because two of the five write a path to
    the picture into the label document, and the suffix is sniffed from the bytes
    rather than taken from the asset's uri — so only ``write_image`` knows it.
    """
    _validate_manifest_classes(manifest)
    folds = folds_of(manifest, assignment)
    walked = []
    for asset in manifest.assets:
        fold = folds[asset.asset_id]
        name = write_image(asset, dest / IMAGES_DIRNAME / fold, content)
        walked.append((asset, fold, name))
    return walked


def _validate_manifest_classes(manifest: Manifest) -> None:
    """Refuse a manifest whose annotations name classes its frozen schema omits."""
    declared = {label_class.name for label_class in manifest.classes}
    for asset in manifest.assets:
        for annotation in asset.annotations:
            if annotation.label_class not in declared:
                raise refuse(
                    asset,
                    f"carries class {annotation.label_class!r}, which the release's "
                    "schema does not declare",
                )


def _write_json(into: Path, asset: ManifestAsset, suffix: str, document: object) -> None:
    into.mkdir(parents=True, exist_ok=True)
    (into / f"{asset.content_hash}{suffix}").write_text(
        json.dumps(document, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def _require_ascending(manifest: Manifest) -> None:
    """Refuse a lane whose points are not sorted by ascending Y.

    Refused rather than sorted: the order of the points is the value, and a lane
    that doubles back has no single X per row to write. The domain deliberately
    does not impose this rule — it is TuSimple's.
    """
    for asset in manifest.assets:
        for lane in lanes_of(asset):
            if not is_y_monotonic(lane.points):
                raise refuse(
                    asset,
                    f"carries lane {lane.label_class!r} whose points are not sorted by "
                    f"ascending Y, which TuSimple's row sampling requires",
                )


def _tusimple_entry(asset: ManifestAsset, raw_file: str) -> dict[str, Any]:
    """One TuSimple record: the rows sampled, and each lane's X at each row.

    ``h_samples`` is derived from the asset's own height rather than assumed to be
    720. v1 defaulted the height and scaled TuSimple's ``160..710 step 10`` grid
    proportionally, which is the right idea; here the height is *known*, because
    ``dimensions_of`` refuses an asset that has none rather than inventing one.
    """

    lanes = []
    for lane in lanes_of(asset):
        xs = _tusimple_xs(asset, lane)
        lanes.append([TUSIMPLE_ABSENT if x is None else round(x, 2) for x in xs])

    return {"raw_file": raw_file, "h_samples": _tusimple_rows(asset), "lanes": lanes}


def _tusimple_rows(asset: ManifestAsset) -> list[int]:
    _, height = dimensions_of(asset)
    start = max(0, round(height * 160 / 720 / TUSIMPLE_ROW_STEP) * TUSIMPLE_ROW_STEP)
    return list(range(start, height, TUSIMPLE_ROW_STEP))


def _tusimple_xs(asset: ManifestAsset, lane: Lane) -> list[float | None]:
    return [interpolate_x(lane.points, float(y)) for y in _tusimple_rows(asset)]


def _bdd_label(index: int, lane: Lane) -> dict[str, Any]:
    """One BDD100K label, with the category resolved from style and colour."""
    if lane.position == "crosswalk":
        category, style = "crosswalk zebra", "solid"
    else:
        category, style = BDD100K_CATEGORIES.get((lane.style, lane.color), (OTHER, OTHER))
    return {
        "id": f"lane_{index}",
        "category": category,
        "attributes": {
            "laneDirection": DIRECTIONS.get(lane.position, "parallel"),
            "laneStyle": style,
            "laneType": category,
        },
        "poly2d": [
            {
                "vertices": [[round(x, PRECISION), round(y, PRECISION)] for x, y in lane.points],
                "types": "L" * len(lane.points),
                # Never true: an open path is what a polyline is, and it is the
                # whole distinction from `PolygonGeometry`.
                "closed": False,
            }
        ],
    }


@dataclass(frozen=True, slots=True)
class _OpenLaneFrame:
    source_id: UUID
    stem: str
    asset: ManifestAsset
    lanes: list[tuple[Lane, int | None]]


def _openlane_segments(manifest: Manifest) -> list[_OpenLaneFrame]:
    """Every frame of every timed image sequence holding a lane.

    A lane a track observes is written at its observed position; an untracked
    one once, at the first position that holds its asset, so a frame whose bytes
    repeat another's does not repeat its labels.
    """
    by_source: dict[UUID, list[ManifestTrack]] = {}
    for track in manifest.tracks:
        by_source.setdefault(track.source_id, []).append(track)
    identities = {
        track_id: identity
        for tracks in by_source.values()
        for track_id, identity in _openlane_identities(tracks, manifest).items()
    }
    observed = {
        observation.annotation_id: (track.source_id, observation.position, identities[track.id])
        for track in manifest.tracks
        if track.id in identities
        for observation in track.observations
    }
    frames = []
    placed: set[UUID] = set()
    for source_id, stems in _openlane_segment_stems(manifest).items():
        for position, asset in sorted(held_frames(manifest, source_id).items()):
            lanes: list[tuple[Lane, int | None]] = []
            for lane in lanes_of(asset):
                at = observed.get(lane.annotation.id)
                if at is None and lane.annotation.id not in placed:
                    placed.add(lane.annotation.id)
                    lanes.append((lane, None))
                elif at is not None and at[:2] == (source_id, position):
                    lanes.append((lane, at[2]))
            frames.append(_OpenLaneFrame(source_id, stems[position], asset, lanes))
    return frames


def _openlane_segment_stems(manifest: Manifest) -> dict[UUID, dict[int, str]]:
    """Each image sequence written as a segment, and its frames' names.

    A sequence is one when it holds a lane and every frame has a timestamp of
    its own; any other is written as single frames.
    """
    segments: dict[UUID, dict[int, str]] = {}
    for source in manifest.sources:
        if source.kind != "image_sequence":
            continue
        stems = _openlane_stems(source)
        held = held_frames(manifest, source.source_id)
        if stems is not None and any(lanes_of(asset) for asset in held.values()):
            segments[source.source_id] = stems
    return segments


def _openlane_stems(source: ManifestSource) -> dict[int, str] | None:
    """Each position's frame name, its timestamp in OpenLane's 10 ns units.

    ``None`` when a frame has no timing or two share one: OpenLane names a
    segment's frames by their timestamp, so such a sequence is written as
    single frames, its lanes untracked.
    """
    stems: dict[int, str] = {}
    for occurrence in source.occurrences:
        if occurrence.timestamp is None:
            return None
        stems[occurrence.position] = str(round(occurrence.timestamp / SECONDS_PER_TICK))
    return stems if len(set(stems.values())) == len(stems) else None


def _openlane_identities(tracks: list[ManifestTrack], manifest: Manifest) -> dict[UUID, int]:
    """Each lane track's integer: its imported id when that is one, else the next free."""
    polylines = _polyline_ids(manifest)
    kept: dict[UUID, int] = {}
    others: list[UUID] = []
    for track in tracks:
        if not any(one.annotation_id in polylines for one in track.observations):
            continue
        external = track.external_id
        if (
            external is not None
            and external.isascii()
            and external.isdigit()
            and str(int(external)) == external
        ):
            kept[track.id] = int(external)
            continue
        others.append(track.id)
    following = max(kept.values(), default=-1)
    for offset, track_id in enumerate(others, 1):
        kept[track_id] = following + offset
    return kept


def _polyline_ids(manifest: Manifest) -> set[UUID]:
    return {
        annotation.id
        for asset in manifest.assets
        for annotation in asset.annotations
        if isinstance(annotation.geometry, PolylineGeometry)
    }


def _write_openlane(
    into: Path, stem: str, image: str, lanes: list[tuple[Lane, int | None]]
) -> None:
    into.mkdir(parents=True, exist_ok=True)
    document = {
        # Null because VisionSet records no camera calibration anywhere.
        # OpenLane's readers accept it, and inventing a matrix would be a claim
        # nobody made.
        "intrinsic": None,
        "extrinsic": None,
        "file_path": f"{IMAGES_DIRNAME}/{image}",
        "lane_lines": _openlane_lines(lanes),
    }
    (into / f"{stem}.json").write_text(
        json.dumps(document, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def _openlane_lines(lanes: list[tuple[Lane, int | None]]) -> list[dict[str, Any]]:
    """OpenLane's ``lane_lines``, in left-to-right order.

    The category is the class's own when the class is named after one, as an
    imported class is, so a round trip keeps it. Otherwise road edges take the
    curbside categories, ``20`` and ``21``, by the order they appear (v1's rule
    for its left and right edges), and every other lane its style and colour.

    ``visibility`` is OpenLane's per-point flag, 1 visible and 0 not.
    ``VISIBLE`` writes 1 and ``OCCLUDED`` writes 0. ``UNLABELED`` writes 1, and
    so does a lane with no visibility at all: OpenLane has no "unknown", and 1
    is how the format reads a point nobody flagged, where 0 would be an
    occlusion nobody observed. Either way the importer reads it back as
    visible, so an ``UNLABELED`` vertex is reported as ``unjudged_vertices``
    and a lane with none is named in the report's notes.
    """
    written = []
    edges = 0
    for lane, identity in lanes:
        category = _named_category(lane.label_class)
        if category is None and lane.position == "road_edge":
            edges += 1
            category = OPENLANE_LEFT_CURB if edges == 1 else OPENLANE_RIGHT_CURB
        elif category is None and lane.position != "crosswalk":
            category = OPENLANE_CATEGORIES.get((lane.style, lane.color), 0)
        written.append(
            {
                "category": category or 0,
                "visibility": _openlane_visibility(lane),
                "uv": [
                    [round(x, PRECISION) for x, _ in lane.points],
                    [round(y, PRECISION) for _, y in lane.points],
                ],
                "attribute": _OPENLANE_ATTRIBUTES.get(lane.position, 0),
                "track_id": identity,
            }
        )
    return written


def _named_category(label_class: str) -> int | None:
    if label_class in _OPENLANE_CATEGORY_IDS:
        return _OPENLANE_CATEGORY_IDS[label_class]
    number = label_class.removeprefix(UNNAMED_CATEGORY_PREFIX)
    if number != label_class and number.isascii() and number.isdigit():
        return int(number)
    return None


def _openlane_visibility(lane: Lane) -> list[float]:
    if lane.visibility is None:
        return [1.0] * len(lane.points)
    return [0.0 if state is VertexVisibility.OCCLUDED else 1.0 for state in lane.visibility]


def _require_slots(manifest: Manifest) -> None:
    for asset in manifest.assets:
        _culane_slots(asset, lanes_of(asset))


def _culane_slots(asset: ManifestAsset, lanes: list[Lane]) -> dict[int, Lane]:
    """The lane painted in each mask slot, or refuse two that claim one."""
    taken: dict[int, Lane] = {}
    for lane in lanes:
        slot = CULANE_SLOTS.get(lane.position)
        if slot is None:
            continue
        if slot in taken:
            raise refuse(
                asset,
                f"has two lanes in the {lane.position!r} position, which CULane "
                f"encodes as a single mask slot ({slot}) and cannot hold twice",
            )
        taken[slot] = lane
    return taken


def _write_culane_mask(asset: ManifestAsset, lanes: list[Lane], into: Path) -> None:
    """The four-slot segmentation mask, one grey level per CULane lane slot.

    Straight segments, where v1 densified with a scipy ``CubicSpline`` when scipy
    happened to be installed and fell back to straight segments when it was not.
    scipy is not a VisionSet dependency and adding one to smooth a mask is not a
    trade worth making — so there is one code path, which is also the one v1
    actually took on any machine without scipy.
    """
    from PIL import Image, ImageDraw

    width, height = dimensions_of(asset)
    taken = _culane_slots(asset, lanes)

    image = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(image)
    for slot, lane in taken.items():
        draw.line(list(lane.points), fill=slot, width=CULANE_MASK_WIDTH)

    into.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    (into / f"{asset.content_hash}.png").write_bytes(buffer.getvalue())
