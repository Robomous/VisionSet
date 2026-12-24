# Annotations

An annotation labels one asset. It records a class, geometry, attributes, and provenance.
To create or edit labels, use an open annotation job. `AnnotationService` checks that the batch,
job, and asset progress allow the write, then validates each label against the batch's pinned
[schema](schemas.md).

```python
from visionset.kernel.domain import Annotation, BboxGeometry
from visionset.kernel.services import AnnotationService, JobService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    annotations, jobs = AnnotationService(workspace), JobService(workspace)

    for asset in jobs.next_pending(job.id, 20):
        annotations.add(
            job.id,
            [
                Annotation(
                    asset_id=asset.id,
                    label_class="sign",
                    schema_version=1,  # ignored — the batch's pin is stamped in
                    geometry=BboxGeometry(x=12.0, y=40.0, width=80.0, height=64.0),
                    attributes={"occluded": False, "weather": "wet"},
                    provenance="human",
                )
            ],
        )
        # the asset moved to `annotated` on its own; no jobs.mark needed

    jobs.complete(job.id)
```

## Schema violations are a hard reject, at write time, in the kernel

Not a warning, not a surface's good faith, not a nightly report. Every write is validated
before anything is stored, and the whole call rolls back on the first refusal.

| Refusal | When |
| --- | --- |
| `LabelClassNotInSchema` | The class is not in the pinned version. Matched by **exact** name. |
| `DisallowedGeometry` | The geometry is not one that class accepts. |
| `MissingRequiredAttribute` | A `required` attribute has no value. A `default` is *not* filled in. |
| `UnknownAttribute` | The annotation carries an attribute the class does not declare. |
| `InvalidAttributeValue` | Wrong type for the kind, or outside a `select`'s options. |
| `DuplicateClassificationTag` | A second whole-asset tag of a class the asset already carries — see below. |
| `KeypointCountMismatch` | A keypoints label whose points are not the class's spec in count and order (`KEYPOINT_COUNT_MISMATCH`). |
| `AnnotationGeometryOutOfBounds` | A shape with no overlap at all with its asset's frame, or a mask that is not the asset's size (`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS`). A shape straddling the edge is stored as drawn; clipping is the exporter's job. A tag has no frame to fall outside of. |

All of them share `InvalidAnnotation`, so a delivery surface answers 422 without enumerating
them. Catching the base is safe here in a way catching `DestructiveSchemaChange` is not: no
flag overrides any of these, so there is nothing to retry into a loop. The remedy is to fix
the annotation, or to write a schema version that describes it.

The geometry rule is **per class**, not per version: a `LabelClass` declares a set of
`geometries` and this is membership in *that* set. `SchemaService.allowed_geometries` is the
union across a version's classes - the right answer to "what may this project draw?" and the
wrong tool here, where it would let a polygon through under a boxes-only class.

A class accepting more than one shape is ordinary, not a corner case: the same sign is worth
boxing at a distance and worth outlining close up, and it is one class either way. Which shape
a given label carries is the annotation's own business. See [schemas.md](schemas.md).

## The version is the batch's, not the project's

```python
schemas.create_version(project.id, [...])  # the project is now on version 2
annotations.add(job.id, [...])  # still judged by version 1
```

Work is judged against `Batch.schema_version`, pinned at approval and moved only by an explicit
`repin` ([batches.md](batches.md)). That is the
whole point of pinning: a schema that evolved mid-batch would change the rules under work
already in flight. See [batches.md](batches.md).

The service **stamps** that version onto what it stores, the way it lets `id` generate itself:
whatever the caller put in `schema_version` is replaced, because the pin is a fact about the
batch rather than an opinion of the writer. `update` does the same with `asset_id` - the stored
one wins, because moving a label from one asset to another is a delete and an add, not an edit.

`Annotation.schema_version` is still a required field with `ge=1`, so a caller has to write
*some* number there and it may as well be `1`. The model cannot default it: an `Annotation`
does not know which batch it is about to be written into, which is the same reason the model
cannot validate the class, the geometry or the attributes either.

## Every call is all-or-nothing

`add`, `update`, `delete`, `enter_unreviewed` and `add_imported` each take a sequence and run in one
transaction.
A payload with one bad box stores nothing at all: a half-labeled asset is not a state a caller
can reach.

`add` over an empty sequence is a no-op, the same at the SDK, REST (`[]`, a 201 with `total: 0`),
the CLI (`[]` file) and MCP: the job must still exist and its batch be `in_annotation`, so an
unknown job or a closed batch is refused as for any write, but nothing is stored, no event is
published and no job, batch or asset changes state - MCP's auto-start does not run either.
`update` and `delete` still refuse an empty list at the CLI and MCP.

Which is also why each publishes exactly one [`AnnotationsWritten`](events.md) after the commit,
naming its operation - one per call, not one per box, because the call is the thing that
happened. `enter_unreviewed` names its operation `add`, the same as `add` itself - both are new
rows landing, and the event does not carry which progress the write left behind.
`add_imported` publishes none: it writes into a draft, which has no job to name, and the
[`BatchApproved`](events.md) that follows the import is the event that says the work exists.

## Attributes are keyed by exact name

```python
attributes = {"occluded": False, "weather": "wet"}
```

The keys are `Attribute.name` exactly - which is why that field is stored stripped: a trailing
space would be a second attribute nobody can see. The same exact-name matching the change
classifier uses, for the same reason (see [schemas.md](schemas.md)).

Whether a value is acceptable is `Attribute.rejects`, the one method that answers it, and the
same one an attribute's own `default` is checked against. A value and a default can never be
held to different standards.

## Whole-asset tags carry no coordinates, and there is at most one per class

A ``classification_tag`` class produces an annotation whose geometry has **zero
fields**. It says something about the asset, not about a place in it - "this frame is
at night" - so it has nothing to move, nothing to resize and no vertices.

That is also why **an asset carries at most one tag of a given class**. Two boxes
under one class are two facts, because each carries its own coordinates; two tags of
one class are the *same statement made twice*. Since #121 the kernel enforces it:

- a **partial unique index** on `(asset_id, label_class)`, restricted to tag
  geometry, so the second one cannot be stored;
- `AnnotationService.add` and `.update` refuse first, with
  `DuplicateClassificationTag` — the sixth `InvalidAnnotation` refusal in the table
  above — so a caller meets a sentence and an `index` rather than a raw constraint
  failure;
- the check runs **within a call** as well as against the store, because `add` is
  all-or-nothing and the index would otherwise refuse at commit time, where the
  position at fault cannot be reconstructed.

It sits in the `InvalidAnnotation` family even though it is the only one of them
that reads the store, because the *remedy* is the family's: fix the annotation. There
is no flag that overrides it and no state to change first - the tag is already there.
The status is **422 and not 409** for the same reason: 409 means "change the state
and resubmit", and deleting the existing tag to add an identical one is not a remedy
anybody wants.

`AnnotationService.update` may still *move* a tag to another class, and a no-op
update of a tag is not a duplicate - the row being replaced leaves the comparison
before its replacement is judged.

**A migration collapsed the duplicates workspaces already carried**, because they were
legal before the index existed and refusing to open would have left an owner with a
remedy they cannot apply: this product ships no SQL console. It survives only as
history — the whole pre-release chain was collapsed into the baseline, so
`uq_annotation_asset_classification` is declared in `_tables.py` and a fresh database
is created with it. The rule it applied is worth keeping on record: the survivor was
the lexicographically smallest `id`, an arbitrary tie-break by construction — the rows
are one statement — chosen for being deterministic, so two machines migrating the same
copy of a workspace agreed. It could discard a differing `attributes` map on the losing
row, which was stated rather than hidden. See
[persistence.md](persistence.md#migrations-and-format_version).

The annotator's own rule (`core/interaction/tags.ts`) is unchanged and is now a
mirror rather than a compensation: `tagCommand` on an already-tagged class returns a
command that changes nothing, so a second tag is never *requested*, and `untagCommand`
still removes every tag of the class.

**Reviewing a model's tags writes nothing new.** The editor lists each tag with its provenance and,
for a model's tag, its `confidence` — a raw similarity score from the classifier, not a calibrated
probability. *Reject* deletes that model annotation by its id, undoably; a person's tag is never
touched, whatever its class. *Accept* is a mark the editor's session keeps: it is not stored,
changes no provenance (an update refuses that, above) and moves no progress; the asset's own
*Confirm labels* (`pre_labeled → annotated`) is what records the review. A review may hold the
frame to one label (*single-label*); that is the editor's choice made while reviewing, not a rule
of the kernel, which allows one tag per class and any number of classes. It starts multi-label on
every job, because the run's `label_policy` is not stored. Under single-label, turning a tag on —
by chip or by digit — is withheld while another person's or accepted tag stands, *Confirm labels*
is refused while more than one tag is on the frame, and nothing is removed for the person. See [the annotator](ui/annotator.md#reviewing-model-labels).

## A polyline may say which of its vertices are visible

`PolylineGeometry.visibility` is optional per-vertex data: one `VertexVisibility` per point, in
point order. The three states are COCO keypoint visibility's, with COCO's integers on the wire:

| Value | State | Means |
| --- | --- | --- |
| `0` | `unlabeled` | nobody judged this vertex |
| `1` | `occluded` | judged, and hidden |
| `2` | `visible` | judged, and seen |

**Only those integers.** A state is accepted only as the JSON integer `0`, `1` or `2`: `true`,
`"2"` and `2.0` are refused rather than coerced - a boolean would otherwise read as `1`, storing
`occluded` for a client that meant "visible". An explicit `null` for the whole list is refused
too; unknown is the absent key. The same rule holds on REST (422 `VALIDATION_ERROR`), over MCP and
on the kernel model itself.

**Absent is its own answer.** A polyline with no `visibility` means nobody said - not "every vertex
visible" - and the key is **omitted** from every response, stored row and release manifest rather
than written as `null`. That is what keeps a polyline without it byte-identical to one stored
before the field existed, so no manifest hash moved (see
[releases](releases.md#the-manifests-own-format-version)).

**The length must match `points`.** A list naming more or fewer states than there are points is
refused when the geometry is built - a 422 `VALIDATION_ERROR` over REST, an input error over MCP -
and never padded or truncated to fit. An update replaces the geometry whole, so it is the caller's
to send both lists together: an update that moves a point keeps whatever `visibility` it sends, an
update that adds a point without extending `visibility` is refused, and an update that omits
`visibility` clears it. **To keep it, resend it** - copied from the stored annotation and adjusted
with the points. Nothing in an update's answer warns that it was dropped, so the MCP
`update_annotations` description and the `visionset://annotation-geometry` resource say so up
front, as the REST `PolylineBody` schema does.

Pre-processing keeps it aligned: a resize or a flip moves the points and carries the list
unchanged, since neither reorders the vertices. A turn never meets one - `rot90` and `rotate`
refuse polylines outright (see [pre-processing](preprocessing.md)). Of the export formats only
`openlane-2d` has a per-vertex slot, and its importer reads it back; see
[releases](releases.md#the-lane-formats).

## A rotated box is a centre, a size and an angle

`obb` (#1160) is a rectangle turned in the image plane, in the asset's **pixels** (x right, y
down) - its own variant, not a `bbox` with an angle, so no code reading an axis-aligned box can
reach it. It carries five fields:

| Field | Meaning |
| --- | --- |
| `cx`, `cy` | the rectangle's centre |
| `width`, `height` | its side lengths, each finite and strictly above zero |
| `angle` | radians: the width side runs along `(cos angle, sin angle)` and the height side along `(-sin angle, cos angle)`. With y down, a positive angle turns clockwise on screen |

The four corners, in order, are `c - w/2·u - h/2·v`, `c + w/2·u - h/2·v`, `c + w/2·u + h/2·v`
and `c - w/2·u + h/2·v`, with `u` and `v` the two directions above; at `angle` 0 that is
top-left, top-right, bottom-right, bottom-left, a `bbox`'s ring order.

**One rectangle, one spelling.** Adding `pi` to the angle, or swapping the sides and adding
`pi/2`, draws the same pixels, so every box is stored canonical, and a read may spell a box
differently from the write that made it:

1. when `width < height` the sides swap and `angle` gains `pi/2`, so `width >= height` always;
2. `angle` is reduced modulo `pi` into `[-pi/2, pi/2)` - `pi/2` itself is stored as `-pi/2`;
3. a square (`width == height` exactly) reduces it further, modulo `pi/2`, into `[-pi/4, pi/4)`;
4. `-0.0` is stored as `0.0`.

The reduction is IEEE `remainder`, which is exact, so a canonical box is a fixed point and
serializes to the same bytes however often it is read and written back. Two spellings of one box
agree to the last bit when their angles differ by an exactly representable amount; otherwise the
float rounding of the sent angle can leave them an ulp apart. A box with a zero or negative side,
a NaN or infinite field, or corners that overflow a float is refused with the kernel's wording -
a 422 over REST, an input error over MCP.

**Converting it.** The four corners are the rectangle exactly, so `obb_polygon` turns one into a
four-vertex `polygon` with nothing lost, and `obb_from_corners` reads four ordered corners back
into a box - either way round, from any start - refusing anything that is not one rectangle
within `OBB_CORNER_TOLERANCE` (a relative `1e-6`): the wrong number of points, a nonfinite
coordinate, a zero area, a parallelogram or a trapezoid. `obb_enclosing_box`, the axis-aligned
box around the corners, is **lossy** whenever the angle is not a multiple of `pi/2`, and only an
exporter that declares `obb` in `degraded_geometries` writes it; see
[releases](releases.md#dropped-is-not-degraded-and-one-word-for-both-was-a-lie). `yolo-obb` and
`dota` write a rotated box as its four corners and read one back through `obb_from_corners`; see
[the rotated-box formats](releases.md#the-rotated-box-formats). `cvat-images` and `cvat-video` write
one as a CVAT `<box>` and its `rotation` and read it back the same way; see
[the CVAT XML formats](releases.md#the-cvat-xml-formats). Nothing projects a rotated box onto an
axis-aligned one silently.

**Against the frame**, a rotated box is judged by the rectangle itself, not its enclosing box:
it may hang past the edges, but one whose rectangle does not meet the frame at all is refused
like any other label wholly off its asset, even when its enclosing box would reach in.

## A mask is run-length encoded pixels over the whole asset

`mask` (#1162) is a binary raster over the asset's full pixel grid, stored inline as
[COCO](https://cocodataset.org/#format-data) compressed run-length encoding. It carries three
fields:

```json
{ "type": "mask", "size": [height, width], "counts": "<string>" }
```

| Field | Meaning |
| --- | --- |
| `size` | `[height, width]` in pixels, COCO's order. It must equal the asset's pixel size; any other size is refused with `ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` (422) |
| `counts` | the compressed RLE string |

**Bounds.** Each side is 1 to 32768, the area is at most 100,000,000 pixels, and `counts` is at
most 1,048,576 characters. A mask outside them, or malformed, is refused - a 422
`VALIDATION_ERROR` over REST, an input error over MCP.

**The layout.** Pixels are read column-major: down the first column, then down the next, so pixel
`(x, y)` is at index `x * height + y`. The string encodes alternating runs, the first counting
background, then foreground (`1`), then background again; the first run is `0` when the mask
starts with foreground. The runs must sum to exactly `height * width`. An all-background mask is
valid.

**Decoding is bounded by the declared size, not the string.** The string's length and each
value's width are checked first, and a running total past `height * width` is refused the moment
it passes it, so a short string claiming a huge area allocates nothing proportional to that area.

**One mask, one spelling.** A mask is re-encoded when it is constructed, so equal masks always
have equal `counts`, and a read may spell `counts` differently from the write that made it.
Uncompressed run lists are never accepted on the wire; only an import adapter may read one, through
the kernel's `canonical_runs`.

**Holes and separate regions are just pixels** and survive exactly. The geometry stores runs only,
never image bytes.

**A mask is one instance of one class.** A semantic class-id map becomes one `mask` annotation per
class present, and an index that is not a class - background, ignore, void - produces none.
`split_class_map` does the split and `compose_class_map` the reverse; compose reports the pixels
claimed by more than one class and keeps the lowest class id on them.

**Converting it.** `rasterize_polygon` and `rasterize_rings` light the pixels whose centres fall
inside the shape (even-odd), so sub-pixel detail is lost and a polygon wholly off the frame gives
an empty mask. `trace_mask` goes the other way along pixel edges, on integer corners: it returns
each 4-connected region's outer ring and its holes, and rasterizing the result gives the mask back
exactly. A `polygon` has no holes, so keeping only the outer rings loses them.

COCO RLE masks are imported and exported by `coco`, class-index PNG maps by `segmentation-png`
and COCO panoptic segment maps by `coco-panoptic` (see [import](import.md#formats),
[releases](releases.md#the-segmentation-png-format) and
[releases](releases.md#the-coco-panoptic-format)); the
annotator paints, erases and reviews them with its brush (see
[the tool strip](ui/annotator.md#the-tool-strip)), and never turns one into a polygon. See [releases](releases.md#the-manifests-own-format-version) for the
manifest and [pre-processing](preprocessing.md) for how a step treats one.

## Keypoints are an ordered list of named positions

`keypoints` (#1158) is a set of at least one `[x, y]` point in **asset pixels**, never normalized,
and the **position in the list is each keypoint's identity**:

```json
{ "type": "keypoints", "points": [[412.0, 96.5], [430.0, 140.0], [398.5, 141.0]], "visibility": [2, 2, 1] }
```

| Field | Meaning |
| --- | --- |
| `points` | at least one `[x, y]`, each coordinate finite |
| `visibility` | optional, one state per point, in point order; absent when unknown, never `null` |

**Order is meaning.** Point `i` is the same landmark in every annotation of the class, so nothing
ever sorts, deduplicates, pads or truncates the list, and two keypoints may share a pixel. Which
landmark each position is comes from the class's keypoint spec, when it declares one; see
[schemas](schemas.md#a-keypoints-class-may-name-its-points-and-join-them).

**Keypoints are authored in the browser.** With a class that declares a named skeleton, the
keypoints tool places one person joint by joint in the schema's order, each press taking the next
unlabeled joint; a joint can then be dragged, nudged, skipped, marked occluded or unlabeled, and
undone, and a person is deleted as a whole. A class with no named keypoints is refused with the
reason, and a stored pose whose point count is not the spec's is shown locked and kept as stored.
A model's or an import's poses are reviewed in the panel: correct the joints you keep, discard the
rest. See [the annotator](ui/annotator.md#the-tool-strip).

**Visibility** is the polyline's field under the same validator: one `VertexVisibility` per point,
`0` unlabeled, `1` occluded, `2` visible, only as strict JSON integers (see
[above](#a-polyline-may-say-which-of-its-vertices-are-visible)). A keypoint nobody placed keeps its slot
and says so with `0`; it is never left out of the list.

**Count.** Without a spec any count of at least one is accepted. With one, the annotation must carry
exactly as many points as the spec has names, in that order, or it is refused with
`KEYPOINT_COUNT_MISMATCH` (422).

**Against the frame**, a keypoints label must have at least one point inside the asset's frame, edges
included, when the asset's size is known; otherwise it is refused with
`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` (422). Any point counts, whatever its visibility: a label
whose only point inside the frame is unlabeled (`0`) passes. Other points may lie outside, as a
polyline's may. It is
a 2D shape: a point-cloud scan refuses it like any other pixel shape.

`coco` writes keypoints as keypoint rows and `ultralytics` as a pose dataset; every other export
reports each one dropped (see [releases](releases.md#the-manifests-own-format-version)). `hflip` mirrors the coordinates only and
does not swap left- and right-named keypoints, because no metadata says which pairs mirror each
other; see [pre-processing](preprocessing.md).

## A 3D polyline is read against a calibration

`polyline_3d` is an open path of at least two `[x, y, z]` points, in order, in **metres in the
camera's sensor frame** (OpenCV's: x right, y down, z forward) - never pixels. It is its own
variant, not a `polyline` with a z coordinate, so no code reading 2D points can reach it, and it
keeps the polyline's rules exactly: a path whose points are all one point is refused, and
`visibility` is the same optional per-vertex field under the same validator. No image-frame
bounds check applies; a point outside the frame, or behind the camera, is a legal label. See
[Three-dimensional labels are calibrated image labels](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md).

**Every write needs a calibration that fits.** The asset's effective calibration - its own
override, else its source's (see [sources](sources.md#camera-calibration)) - must exist, or the
write is `CALIBRATION_MISSING` (409), and must have been measured at the asset's size, or it is
`CALIBRATION_RESOLUTION_MISMATCH` (422). The check sits in the one funnel every write goes
through, so `add`, `update`, the import door and the pre-labeling door all hold it, on every
surface. An import refuses a 3D label on an image before writing anything: it creates its
assets, and a new image asset has no calibration yet. A scan needs none, so the `kitti` and
`nuscenes` importers write `cuboid_3d` labels on the scans they import (see [import.md](import.md)).

On an image no drawing tool exists for it. The browser parses one, keeps it out of the scene, and leaves it
out of what a save compares, so a job holding a 3D label loads and every other label saves
around it untouched. The annotation page draws it read-only, projected through the asset's
effective calibration; see [ui](ui.md#3d-labels-are-drawn-not-edited). On a scan it is drawn
and edited; see [below](#on-a-point-cloud-scan-3d-labels-are-read-in-the-sources-frame) and
[the scan editor](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan). Only `kitti` exports a 3D label, a
`cuboid_3d` on a scan; see [releases](releases.md#a-3d-label-travels-with-its-calibration).

## A 3D cuboid is a center, a size and a yaw

`cuboid_3d` is a box in the same sensor frame, in metres, held to every rule above: its own
variant, no image-frame bounds check, and a write, import, publish or preview that needs a
calibration that fits (`CALIBRATION_MISSING`, `CALIBRATION_RESOLUTION_MISMATCH`). It carries
three fields and nothing else:

| Field | Meaning |
| --- | --- |
| `center` | `[x, y, z]`, the box's geometric centre (not the bottom face's) |
| `size` | `[length, width, height]`, each finite and strictly above zero. `length` runs along the heading, `width` across it, `height` along the sensor's y axis |
| `yaw` | radians, a right-handed turn about the sensor's +y (down) axis. At `0` the heading is sensor +x; in general it is `(cos yaw, 0, -sin yaw)` and the width axis `(sin yaw, 0, cos yaw)` - KITTI's `rotation_y` convention |

**`yaw` is range-checked, not normalised.** It must lie in `[-pi, pi]`, both ends included (they
are the same turn); a value outside is refused rather than wrapped, so what is stored is the
number that was sent, as a float, and a round trip never changes it. Every field refuses NaN and infinity.

Roll and pitch are not modelled: the box stands upright in the camera's frame. A full rotation
would be an extension of this shape, not an alternative to it. There is no `visibility`: a box is
not an ordered path, and the key is refused. Like `polyline_3d` it has no drawing tool on an
image; the annotation page draws its twelve edges read-only, under the same rules (see
[ui](ui.md#3d-labels-are-drawn-not-edited)). On a scan it is drawn and edited; see
[below](#on-a-point-cloud-scan-3d-labels-are-read-in-the-sources-frame) and
[the scan editor](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan).

## On a point-cloud scan, 3D labels are read in the source's frame

A `polyline_3d` or `cuboid_3d` on a `point_cloud` asset is in the **scan's own frame**, the one
its source declares (see [sources](sources.md#point-cloud-directories-and-their-frame)), in that
scan's units, and needs no calibration: the write funnel checks for the declared frame instead,
and a scan with none is `CALIBRATION_MISSING` (409). For a cuboid, `length` runs along the
heading, `width` across it and `height` along the frame's **up** axis; at `yaw` 0 the heading is
the frame's forward axis, and `yaw` turns it right-handed about up - counter-clockwise seen from
above. On `lidar_flu` that is KITTI's lidar convention, heading `(cos yaw, sin yaw, 0)`; on `lidar_rfu`
it is `(-sin yaw, cos yaw, 0)`.

A scan has no pixels, so a `bbox`, `obb`, `polygon`, `polyline` or `mask` on one is refused with
`INVALID_ANNOTATION` (422); a `classification_tag` is accepted.

## A number is finite, on every surface

A coordinate, an angle, a size, a click point and a number-valued attribute refuse `NaN`,
`Infinity` and `-Infinity` when the value is built, on every geometry. JSON cannot carry them, so
storing one would read back as `null`. The refusal is the kernel's own, so the SDK, REST, MCP and
the importers answer the same way: a 422 `VALIDATION_ERROR` over REST (the same for the points of
`/inference/suggest`) and an input error over MCP, with nothing written. Nothing is clamped or
replaced. An import whose finite numbers overflow to infinity once scaled refuses its source with
`IMPORT_SOURCE_UNREADABLE`, and a workspace that stored such a value before this rule sheds it when
it is opened - see [persistence.md](persistence.md#migrations-and-format_version).

## Provenance is the model's own rule, not the service's

There is no `InvalidProvenance`. `provenance="model"` requiring a `model_ref`, and `confidence`
inside `[0, 1]`, are validators on `Annotation` itself. An annotation that breaks either cannot
be constructed, so it never reaches a service to be reported. That is the division
[schemas.md](schemas.md) already draws: per-value validity is pydantic's, validity that needs
another object is the service's.

**An edit keeps who made the label.** `update` takes an `AnnotationReplacement`, not an
`Annotation`: a replacement whose `provenance`, `model_ref` or `confidence` differs from the stored
one is refused with `InvalidAnnotation` (422 `INVALID_ANNOTATION`, `detail.index` naming it), and a
replacement that leaves `model_ref` or `confidence` out keeps the stored one - so a model's label
can be edited without resending its `model_ref`. `update` stamps all three from the stored
annotation, the way it keeps the stored `asset_id`: a box a person moved is still a model's box, and a person's box cannot be re-stamped as a model's (#952). An edit changes what a
label says, never who made it - which is what lets a later batch read an asset whose labels are
all model-made as `pre_labeled`.

The trade-off is deliberate: a model box a person corrected stays `model`, so when a later batch
is cut over that asset it opens `pre_labeled` again. A replacing pre-label run in that batch still
leaves the correction alone while the frame is confirmed in another batch - a person moved it to
`annotated`, `review_pending` or `accepted` there, or that batch completed with it settled so - and
the frame is outside the dataset only then; a correction nobody stands behind any more (its batch
skipped the frame) can be replaced. See [pre-labeling](batches.md#pre-labeling) for the rule.

An annotation accepted from the editor's suggest tool is written this way and no other: an
ordinary `add` carrying `provenance="model"`, the `model_ref` the suggestion named, its
`confidence`, and `suggested_by` naming the connection that answered and the prompt kind it was
asked with. There is no separate route for it, no relaxed validation, and no link back to the
connection - the model's identity is **copied** at write time, so deleting the connection later
leaves the record intact. The gesture is in [ui.md](ui.md); what it proposes is in
[inference.md](inference.md).

**A model-made label can also say how it was made.** `inference` on an annotation is a record
of the connection's model id and exact revision, the `task` whose offer produced the label's
shape, the `prompt` kind it was asked with and the driver that ran it (`runtime`: `sam`,
`grounding-dino`, `http`, ...). A pre-label run and an accepted proposal write it, in the same
transaction as the label, and so does `add` for a label that names the connection that suggested
it.

**A client names the connection, never the model.** `suggested_by` on a new label - the same field
over REST, the CLI and MCP - carries a `connection_id`, a `prompt` kind and an optional `task`.
Inside the write's transaction the service reads the stored connection and records *its* model id,
revision and driver; a client cannot supply any of the three, and no input carries an `inference`
field. The claim is checked as an accepted proposal's origin is, against what the connection is
now: the label must be `provenance="model"`, its `model_ref` must be the connection's
`model_id@model_revision` (a connection re-pointed since the suggestion is refused, not recorded
as a model that never saw the image), the connection must be asked with that prompt kind, and a
named task must be one it answers in the label's shape. Any miss refuses the whole call with
`INVALID_ANNOTATION` and the item's `index`. Without a named task the record takes the one task
whose offers under that prompt produce the shape, or none - the pre-label rule. Admission is not
consulted: a verdict decides what is offered, not what an existing connection's labels may say.
A label written with neither `suggested_by` nor `suggested_in_browser` reads `inference: null`.

**A model run in the browser is a client's claim.** No connection exists to name, so a new
`provenance="model"` label carries `suggested_in_browser` instead, over REST, the CLI and MCP: a
`prompt` kind and a `task` or `null`. The server **cannot verify** any of it. It records
`model_ref` split at its last `@` as the model id and revision (`model_ref` itself is unchanged),
the task and prompt as sent, `runtime: "browser"` and no `components`. A `model_ref` without both
parts, a label that is not a model's, or both claims on one label refuses the whole call with
`INVALID_ANNOTATION` and the item's `index`. `browser` is reserved: no inference driver can
take that id.

**A pipeline's label claims every stage.** `suggested_by` may also carry `components`: a
composite pipeline's stages in run order, exactly as the accepted proposal's `origin.components`
named them - each a `connection_id` and the stage's `role`, model id, revision, task, prompt kind,
driver and `parameters` - with the last run by the claim's own `connection_id`. Each stage is
checked as an outstanding proposal's stage is: its connection must still exist and still run that
model, revision and driver, or the whole call is refused with `INVALID_ANNOTATION` naming the
stage's role, so a pipeline is never recorded with a stage that did not run. The record then
carries those stages as its `components`. Roles, order and the last stage follow the composite
record's rules below; a claim that breaks them is refused before anything is read. This is how
the editor writes an accepted label again when an undone delete brings it back
([ui/annotator.md](ui/annotator.md#reviewing-model-proposals)).
`null` on the whole record or on one field means *not recorded*, never "none": every label older
than [migration 33](persistence.md#migrations-and-format_version) is one, a shape two offered
tasks both produce has no `task`, and a connection that never recorded its driver has no
`runtime`. Nothing is backfilled from `model_ref`, because a task or prompt inferred from a model
name would be invented. What the prompt *said* - the phrases, the points - is never stored. Only a
`provenance="model"` annotation may carry a record, and an edit keeps the stored one, as it keeps
`model_ref`. The record is stored once per distinct value and shared by every label it describes
([persistence](persistence.md#migrations-and-format_version)); it is not part of a
[release manifest](releases.md), so no published release's hash or verification changes.

**A pre-label run and a proposal acceptance record the floor a label cleared.**
`minimum_confidence` is the score floor in force for the label's class when the model was asked:
the class's own floor if the request set one, else the run-wide one (a pipeline's detector's). It
is a cut on the model's uncalibrated score, not a probability, and clearing it accepted nothing:
a pre-label is still `pre_labeled`, and a proposal was stored only because it was accepted. `null`
is not recorded, as for every earlier label, a label accepted from an origin made before floors
were recorded, and every label a tracking run wrote
([by class](batches.md#confidence-floors-by-class)). For a label accepted from an
[example suggestion](#suggesting-objects-from-class-examples) it is the suggestion's `min_score`, on
the same similarity scale as the label's `confidence`, never the detector's floor.

**A composite label records every stage.** When a pipeline made the label - a detector's box
prompting a segmenter, say - the record carries `components`: the stages in the order they ran,
each with its `role` (`detector` or `segmenter`), model id and revision, task, prompt kind,
driver and `parameters`. The last stage produced the label, so it must match the record's own
`model_id` and `model_revision`; a composite record names at least two stages and each role once.
`parameters` hold only replayable values - a threshold, a limit - under names that are not a
prompt, a credential or free text, and their string values are short tokens. An empty
`components` is a single model, and is what every earlier label has. See
[a composite label records every stage](architecture/decisions/a-composite-label-records-every-stage.md).

**A second door writes the same provenance unattended.** `AnnotationService.enter_unreviewed` is
the only other way a `provenance="model"` annotation enters a workspace, and the two doors differ
on both ends. `add` accepts an asset that is `unannotated`, `annotated` or `pre_labeled` and
either provenance, and lands new labels at `annotated` - taking over a `pre_labeled` asset the
same way it labels an untouched one; `enter_unreviewed` accepts only an `unannotated` asset — or,
asked to replace, a `pre_labeled` one whose model labels it supersedes in the same transaction —
and only `provenance="model"`, and lands its labels at `pre_labeled`, because nothing has judged
what it wrote. The gesture behind it is a batch-level action, not a per-asset one - see
[batches.md](batches.md).

**Imported labels enter through a door of their own, before approval.**
`AnnotationService.add_imported` is kernel-only and is how `ImportService` writes an external
dataset's labels: only `provenance="import"`, with `job_id=None`, into a batch that is still a
`draft`. A draft has no pinned version, so these labels are judged against - and stamped with -
the project's active version, the one approval then pins. It refuses once the batch is past
`draft` (`BatchNotEditable`), an asset the batch does not hold (`AssetNotInBatch`), and an asset
that is in the trunk or held by any other batch (`AssetNotWritable`), because a label hangs off
its asset and would otherwise appear in that work unreviewed. Approval then seeds each labeled
asset `annotated`, exactly as it seeds a correction batch, and a person reviews and promotes
them. See [an import is a labeled batch](architecture/decisions/an-import-is-a-labeled-batch.md).

### An accepted proposal says what it was derived from

`derivation` on an annotation (kernel only; no REST, CLI or MCP surface reads it yet) records how a
label accepted from a proposal was derived. It is written in the same transaction as the label, by
the four acceptances and nothing else; `add`, `enter_unreviewed` and an import refuse a label
that brings its own `derivation` with `INVALID_ANNOTATION` and its `index`, and an edit ignores
one:

| `kind` | Written by | `occurrence_id` | `seeds` | `algorithm` and `parameters` |
| --- | --- | --- | --- | --- |
| `model_proposal` | `ProposalService.accept` | `null` | none | none; for an example suggestion, `max_positive_cosine_less_negative_excess` and its `min_score` |
| `track_proposal` | `TrackService.accept_proposals` | the box's occurrence | none | the run's rule (`greedy_iou_v1`), its association parameters, `mode` and `minimum_confidence` |
| `interpolation` | `InterpolationService.accept` | the label's occurrence | both keyframes | `linear_v1`, the `timing` and the label's `fraction` |
| `propagation` | `PropagationService.accept` | the label's occurrence | every seed of the run | `nearest_seed_v1`, the `direction` and the proposal's `rank` |

Every record also names the `proposal_id` it was accepted from - for a track box the proposed
track's id, which is not the box's own - and its own `revision`: the label's
[`annotation_revision`](#keyframes-a-judged-annotation-at-an-occurrence) as stored. A seed names
the annotation, the occurrence it was read at and the revision it had then. The model revision and
runtime are not repeated: a `model_proposal`, `track_proposal` or `propagation` record cannot exist without the
label's `inference` record, which holds them by value. `parameters` follow a pipeline component's
rules - replayable values under names that are not a prompt, a credential or free text.

**History is read, never rewritten.** An edit keeps the stored record, as it keeps `inference`, so
a label moved after acceptance still says what it was derived from, and `edited_since_derived`
tells it changed by comparing its revision now with the recorded one. A keyframe edited or deleted
afterwards does not touch the labels derived from it; `changed_seeds(record, current)` names the
seeds whose annotation is gone or at another revision. A connection deleted or re-pointed leaves
both records as they were. An import carries no record, and every label older than
[migration 38](persistence.md#migrations-and-format_version), or not accepted from a proposal, has
`derivation: None`; nothing is backfilled. The record is not part of a [release manifest](releases.md).

## `delete` has no `confirm=`

The one exception to the rule in [projects.md](projects.md) and [batches.md](batches.md).
Deleting a box is the ordinary annotator edit loop - draw it, look at it, take it off again -
not the destruction of a lifecycle entity the way deleting a project or a batch is. The
lifecycle gates are the guard instead: once the work closes - the batch, or just this job -
nothing here can touch it at all.

## Progress follows the annotations - six edges of it

| Current | Has annotations | Becomes |
| --- | --- | --- |
| `unannotated` | yes, judged (`add`) | `annotated` |
| `unannotated` | yes, unjudged (`enter_unreviewed`) | `pre_labeled` |
| `annotated` | no | `unannotated` |
| `annotated` or `unannotated`, after an acceptance on a `pre_labeled` frame | exactly the labels it held before it | `pre_labeled` |
| `pre_labeled` | yes, edited by a person (`add`/`update`) or confirmed (`confirm`) | `annotated` |
| `pre_labeled` | no | `unannotated` |
| anything else | either | *unchanged* |

`skipped` and `accepted` are people's decisions, not consequences of a row existing, so
annotations never move them - `JobService.mark` is the only door to either. `review_pending` is
the same: a person reaches it only by submitting through `mark`, unaffected by any of the edges
above - a model's unattended write lands at `pre_labeled`, not there. See [jobs.md](jobs.md) for
the decision side and the paragraph above for the write side.

The rule is `progress_after_annotating` in `kernel/domain/task.py` - pure, so a test can sweep
it against `ASSET_PROGRESS_TRANSITIONS` rather than against prose - and `AnnotationService`
applies it inside its own transaction, so labels and progress commit together. It never calls
`JobService.mark`, which would open a second session and write from it while the first is
still open.

### Undoing an acceptance returns the frame to review

Accepting a model's shapes on a `pre_labeled` frame settles it: `annotated`. The frame's earlier
labels were never judged on their own, so removing what was accepted takes that back. The write that
adds only `provenance="model"` labels to a `pre_labeled` frame records, on the job's row for that
asset, a digest of the labels it found. While only `add`, `update` and `delete` touch the frame, the
write that leaves exactly those labels returns it to `pre_labeled`, even when the deletes before it
left the frame with none, and accepting again settles it again. This is read from the stored labels, not asked for: no parameter requests it, and it holds
for the editor's Undo, a deletion by hand and every other surface alike.

The frame stays `annotated` when:

- it was already `annotated` before the acceptance, by a confirmation, an edit or a label drawn by hand;
- any label it held is still changed or missing, or any label was added. A label accepted from a
  proposal is told from an identical one the frame already held by its `derivation`. A label written
  by a plain `add`, which a Suggest answer and a redone acceptance are, has none: if it is identical
  to a label the frame held, deleting that one returns the frame to review. For the same reason, a
  label that had a `derivation` and was deleted and brought back counts as changed;
- its progress was set since, by `mark` (marking it `annotated` again counts), or its tracks were edited, since either is a person's
  act on the frame. A frame with an observed label never returns to `pre_labeled`, where a
  replacing pre-label run could delete it.

Undoing a label drawn by hand, or an edit, on a `pre_labeled` frame no acceptance has touched does
not return it: that work took the frame over. A frame accepted on before format 45 has no digest and stays `annotated`.

## A frame can be reviewed and hold nothing

A negative sample - a frame looked at and found to contain nothing to label - is an `annotated`
asset with no annotations, and it is recorded by marking the asset, not by writing a label:

```
PUT /jobs/{job_id}/assets/{asset_id}/progress   {"progress": "annotated"}
```

(`JobService.mark` in the SDK.) The editor has no control for it - Skip is a different decision - so a frame
left without a label stays `unannotated`, which blocks the job from completing. The two states mean different things downstream. A reviewed-empty
frame settles the job, enters the dataset on promotion and is released as a member with no labels
(an empty label file in a YOLO export); a `skipped` frame settles the job but is never promoted.
Writing a label onto the frame and deleting it again is the derived `annotated → unannotated`
edge above, so mark it again afterwards.

## Work only happens inside an open batch, and inside an open job

Every write requires the job's batch to be `in_annotation`, else `BatchNotInAnnotation`, **and
the job itself to be open** - `OPEN_JOB_STATES`, else `JobFinished` - the same two errors
`JobService` raises, reached through the same three lookups (`require_job`,
`require_open_batch`, `require_open_job`) rather than a second copy of the ladder.

The second gate is not implied by the first and arrived last, in #439. `JobService.complete`
does not complete the batch, so a finished job ordinarily sits inside one that is still
`in_annotation`: the batch gate had nothing to say, and a job whose work was over went on
accepting labels. See [jobs.md](jobs.md) for the set and the reasoning.

The gates fire **before** the payload is looked at. A write into closed work is a bug whether
or not the annotation is also wrong, and hearing about it only sometimes would hide it.

Reads are not gated: `get` and `for_asset` work long after the batch closed or the job
finished, because a label outlives the work that produced it.

## A track observes annotations; an annotation knows nothing of tracks

A track follows one object through one sequence source - a video, or an image sequence or
point-cloud sequence an [import](import.md) wrote - see
[the decision](architecture/decisions/a-track-observes-frame-occurrences.md). It is
`Track(id, source_id, label_class, external_id?)` and a set of observations, each
`(track_id, occurrence_id, annotation_id)`: a [frame occurrence](ingest.md) of the track's source and
an ordinary annotation on the asset that occurrence decoded to. `Annotation` has no track field, so
everything above - schema validation, provenance, progress - is untouched by tracking, and
`TrackService` is the one writer of tracks.

- **One observation per occurrence, one per annotation.** A track observes an occurrence at most
  once, and an annotation is observed at most once anywhere. Two occurrences that decoded to the
  same bytes are one asset, so tracking an object at both needs two annotations on it
  (`OCCURRENCE_ALREADY_OBSERVED`, `ANNOTATION_ALREADY_OBSERVED`).
- **One asset, several sources.** Identical bytes imported into two sequences are one asset at
  occurrences of both, and each source keeps its own tracks. `GET
  /projects/{id}/assets/{id}/occurrences` (`track occurrences --asset`, `list_asset_occurrences`)
  lists an asset's occurrences in every source, by source registration then position.
- **One source, one class.** Observing another source's occurrence, or merging tracks of two
  sources, is `TRACK_SOURCE_MISMATCH`; a track is created only on a video, image-sequence or
  point-cloud-sequence source (`SOURCE_NOT_SEQUENCE`). An observed annotation carries the track's
  class (`TRACK_CLASS_MISMATCH`) and sits on the occurrence's asset (`ANNOTATION_NOT_AT_OCCURRENCE`).
- **One geometry type.** A track follows a 2D label on an image or a `cuboid_3d` on a scan; a
  camera-calibrated 3D label on an image, or a `polyline_3d` on a scan, is `INVALID_ANNOTATION`.
  Every observation of one track has the same geometry type, a rotated box counting as a box, so
  observing, editing or merging into a mix of boxes and polygons, or of anything else, is
  `TRACK_GEOMETRY_MISMATCH`; a track that mixed types before the rule is judged only on a write
  that adds an observation or changes one's type. A track read says which kind it follows as
  `geometry_kind` (`bbox` for boxes and rotated boxes alike), `null` while it observes nothing. A cuboid is
  read in its scan's own frame, the one its point-cloud directory source declares, and no
  observation carries a pose or calibration of its own. `external_id` is an imported
  identity, unique per source (`TRACK_EXTERNAL_ID_TAKEN`), and neither it nor the class may be
  blank (`INVALID_NAME`).
- **A model's unjudged output carries no track.** Observing an annotation on a `pre_labeled` asset
  is `ASSET_NOT_JUDGED`: a replacing pre-label run deletes those labels without asking, and the
  observation would go with them. A person's edit or confirm moves the asset to `annotated`, after
  which the same observe succeeds and no replacing run, in that batch or another, may touch the
  asset. The asset
  says so ahead of time: it does not declare `observe`, and its `withheld_actions` names the code
  ([jobs](jobs.md#what-a-job-and-an-asset-say-they-allow)).
- **Starting a track from an object is one write.** `TrackService.start` (`POST /jobs/{job_id}/tracks`)
  creates a track of the annotation's class on the occurrence's source and observes the annotation
  there in one transaction, judging the observation first in `observe`'s order and then the class
  against the batch's pinned version - what the annotation was written against, as a class change
  is - so any refusal leaves no track behind. REST, the CLI (`track start`) and MCP (`start_track`)
  all offer it. Creating an empty track stays its own operation, judged against the active version.
- **Changing a class rewrites every observed annotation, or nothing.** The rewrite is an ordinary
  `update` against the batch's pinned version, in the same transaction as the track, so a class the
  version does not declare, or one that declares another geometry, refuses the whole change. Being an
  edit, it moves a `pre_labeled` asset to `annotated`, as any edit does. A track's class must be
  declared - by the active version on creation, by the pinned one on a change - and an edit through
  `update` cannot take an observed annotation off its track's class or geometry type.
- **Merge and split are one transaction each.** Merge needs the same source, class and geometry
  type (`TRACK_GEOMETRY_MISMATCH`) and disjoint
  occurrences; the surviving track keeps its external id, or takes the absorbed track's when it has
  none; when both carry one, the absorbed track's is dropped with it. A split cuts at an occurrence of the track's source: that position and every later one move
  to a new track of the same class and no external id, and a cut that would leave either track empty is
  `TRACK_SPLIT_EMPTY`. Gaps need nothing: a track ends where its observations end and reappears at
  the next one.
- **Deletion.** Deleting an annotation deletes its observation, and deleting a track deletes its
  observations only. Deleting the annotations as well is its own operation,
  `delete_with_annotations`, which removes them through `delete` and so moves progress the same way.
  Deleting a source or an occurrence deletes what observes it. A replacing pre-label run deletes
  only labels on a `pre_labeled` asset, so within one batch it never reaches an observed label. A
  later batch cut over an asset whose labels are all a model's opens it `pre_labeled` again
  ([batches.md](batches.md#corrections-open-on-the-labels-that-are-already-there)), but a
  replacing run there leaves the asset alone while it is in the dataset or confirmed in another
  batch ([pre-labeling](batches.md#pre-labeling)), so an observed label on a confirmed frame
  survives with its observation. Only where no other batch stands behind the frame does a
  replacing run delete an observed label and its observation, as it deletes any model label.
- **A detector's tracks are proposed, and a person accepts them.** A tracking run links a
  detector's boxes through a range of occurrences and writes nothing
  ([tracking through a sequence](inference.md#tracking-through-a-sequence)). Accepting a proposed
  track (`POST /jobs/{job_id}/track-proposals/accept`, `track accept-proposals`,
  `accept_track_proposals`) is one transaction. It writes each box as a reviewed model label
  through `add`, one per occurrence even where two occurrences are one asset, then the track and
  its observations, so every rule above applies. A frame that is `pre_labeled` refuses it with
  `ASSET_NOT_JUDGED`, as `observe` does, and a settled frame refuses it with `ASSET_NOT_WRITABLE`.
- **Boxes drawn without a track stay untracked until a person links them.** A tracking run stops
  before the first frame that carries any label, so it never links a box already drawn, and no
  export invents an identity. `track start` on an object's first box and `track observe` on each
  later one link them. [Releases](releases.md#from-boxes-drawn-without-a-track) walks through
  this up to a MOT export, including the case where the batch is already complete.
- **A paste is never observed.** Copy and paste mints a fresh annotation id
  ([below](#copy-and-paste-and-where-a-clipboard-lives)), so the pasted label belongs to no track.

**Writes follow the annotation.** Every track write except creating an empty track names the job
acting and passes the gates above: an open batch, an open job, and for every observation the
operation touches an asset that job carries at a writable progress - the same `require_writable`
check `add`, `update` and `delete` make, refusing with `ASSET_NOT_IN_JOB` or `ASSET_NOT_WRITABLE`.
Merge, split, a class change and deletion touch every observation of every track they name, so a
job holding some of a track's assets - a correction batch's, say - cannot restructure the rest; it
can still observe or unobserve the frames it holds. Unobserving several frames at once
(`TrackService.unobserve_many`, `POST /jobs/{id}/tracks/{id}/unobserve`) checks every frame before it
removes any, in one transaction: a refusal at one leaves the track as it was, a repeated frame counts
once, and an empty list removes nothing. A track with no observations touches no asset, so any
open job of its project may change, merge or delete it. A completed batch is never reopened for it.

**Status is derived, never stored.** `TrackService.status(track, batch)` counts the track's
observations by the progress their assets hold in that batch's jobs, plus `outside` for those on
assets the batch does not hold; `settled` is true when the batch holds every observation and each
sits on an asset in `SETTLED_PROGRESS`.
Settling one asset says nothing about another in the same track, and no progress state was added.

### Keyframes: a judged annotation at an occurrence

A keyframe is a reference, not a second annotation store: an existing annotation read at one
frame occurrence of a sequence source, with the revision of what was judged. It is derived on
every read and nothing is persisted, so it lives and dies with the annotation, and reading one
never modifies the annotation, moves a progress state or stamps `touched_at`.

`KeyframeService.resolve` and `list` name the job acting. No surface lists keyframes; a
propagation request names its seeds as `(occurrence_id, annotation_id)`, and REST, the CLI and MCP
read each through `resolve` ([surfaces.md](surfaces.md#sequence-auto-labeling-over-rest)). The
annotator marks a reviewed keyframe on the sequence timeline from the same progress rule and offers
it as a seed (see [the annotator](ui/annotator.md)); the server reads it again when the run is asked. Each reads the job, its progress and the annotations from one snapshot of
the store, so a label a concurrent pre-label run or edit writes cannot be paired with progress
read before it. The asset's progress in this job records whether a person judged its labels, so a
keyframe is admitted at exactly three progress states, `annotated`, `review_pending` and
`accepted` (`KEYFRAME_WITHHOLDINGS`), and the asset need not be writable: a frame already
submitted or accepted can seed a sequence, which a track's observation, a write, cannot. The rule
is about that progress at the time of the read. A person working in another open batch
that holds the same asset can still edit, delete or add labels afterwards without moving this
job's progress, and a fresh read through this job can then return a label nobody judged here. A
pre-label run there does not refill the emptied frame once a person confirmed it in this job; it
still can where this job's `annotated` was only seeded at approval
([pre-labeling](batches.md#pre-labeling)). A consumer that stored a keyframe detects a changed or replaced label by
comparing the annotation id and the `revision` it stored with what it reads now: the revision
alone does not cover a replacement carrying the same content. The comparison is itself a read, so
it narrows that window and does not remove it. An annotation is refused when:

- the job's batch is not open for annotation (`BATCH_NOT_IN_ANNOTATION`) or the job is finished
  (`JOB_FINISHED`);
- the occurrence is not in the job's project (`FRAME_OCCURRENCE_NOT_FOUND`), or belongs to another
  source than the one named (`KEYFRAME_SOURCE_MISMATCH`);
- the annotation sits on another asset than the occurrence decoded to
  (`ANNOTATION_NOT_AT_OCCURRENCE`);
- the job does not carry the asset (`ASSET_NOT_IN_JOB`);
- the asset is `unannotated` or `pre_labeled` in this job (`ASSET_NOT_JUDGED`): nobody has judged
  its labels here, whatever another batch wrote on the same asset. Editing or confirming a
  `pre_labeled` asset lifts this;
- the asset is `skipped` (`ASSET_NOT_WRITABLE`), the refusal a skipped asset already gets;
- a class was named and the annotation is another (`KEYFRAME_CLASS_MISMATCH`).

`list` returns the keyframes of one source in occurrence position order, skipping assets the
job could not resolve rather than refusing them, so a source with no ordered frames, an image
directory for one, lists nothing. A keyframe is keyed by its occurrence and its annotation: an
asset shown at two occurrences yields two keyframes, and each needs its own annotation to be an
observation of a track.

`revision` is a sha256 hex digest of the label's class, schema version, geometry and attributes.
It leaves out the ids, the asset, provenance, model reference, confidence, the inference record
and the job, so it changes exactly when what a reviewer judged changes, and is the same in every
process. It tells `0.0` from `-0.0`. It is a content digest that stays comparable across
releases only while the golden digests in `tests/kernel/test_keyframe_service.py` stand, so
anything that stores a revision later relies on those tests. A keyframe can
[seed a tracking run](#continuing-reviewed-boxes-with-a-detector).

### Interpolating between two keyframes

`InterpolationService.propose(job_id, start, end)` (kernel only; no REST, CLI or MCP surface
carries it yet) takes two keyframes as `KeyframeService` read them and proposes a geometry at
every held occurrence strictly between them. It writes nothing, runs no model and so consults no
runtime admission. It reads each keyframe again, from one snapshot with the job's progress, under
every rule [above](#keyframes-a-judged-annotation-at-an-occurrence), and refuses one whose label
changed since it was read (`PROPOSAL_STALE`; read it again).

- **Box and keypoints only.** An axis-aligned box is interpolated into a box, and keypoints into
  keypoints of the same count and the same `visibility`. Anything else - a rotated box, a polygon,
  a polyline, a mask, a cuboid, or two keyframes of different types - is
  `KEYFRAMES_NOT_INTERPOLABLE`. No mask is interpolated or approximated.
- **The rule is linear and deterministic.** Each coordinate is `start + (end - start) * fraction`,
  so the same keyframes and occurrences always give the same proposals, in occurrence position
  order. The proposal carries the start keyframe's attributes, held unchanged up to the end keyframe.
- **Time when every frame says it, position otherwise.** The `fraction` of an occurrence is read
  from the occurrences' recorded timestamps when every occurrence from the start keyframe to the
  end keyframe records one and they rise strictly with position, so a clip drawn at uneven
  intervals is interpolated in time. Otherwise it is read from the positions. The origin's `timing`
  (`timestamp` or `position`) says which was used.
- **Gaps are absent, not invented.** A position the source does not hold gets no proposal; it only
  widens the distance between the occurrences on either side.
- **Occurrences, never assets.** One asset at two occurrences gets a proposal at each, two labels on
  one asset once accepted, as a track needs. An occurrence decoded to a keyframe's own asset gets a
  label beside the keyframe's; the keyframe's label is never edited.
- **Only frames a person may still label.** An occurrence whose asset the job carries
  `unannotated` or `annotated` gets a proposal. One that is `pre_labeled`, `review_pending`, `accepted`,
  `skipped` or not in the job is listed in `skipped` with its progress, as a track would refuse to observe a label there.
- **Refused before anything is proposed:** keyframes of two sources (`KEYFRAME_SOURCE_MISMATCH`)
  or two classes (`KEYFRAME_CLASS_MISMATCH`); a start that is not at an earlier position than the
  end, or a span of more than 300 occurrences (`INVALID_SEQUENCE_RANGE`). Adjacent keyframes
  propose nothing.

**A proposal is reviewed, then accepted or left.** As a model's proposal is, it is a value that
carries its own proof: its `id` is derived from what it says and from the origin, which names the
job, the source, the pinned schema version, the class, both keyframes (occurrence, annotation and
revision), the timing and the algorithm (`linear_v1`). Leaving a proposal writes nothing.
`InterpolationService.accept(job_id, origin, proposals)` stores the selected ones in one
transaction, all or none. It refuses an edited proposal or another job's origin
(`PROPOSAL_MISMATCH`), then derives the proposals again inside the transaction and refuses with
`PROPOSAL_STALE` unless each selected one is exactly what the same keyframes give now: a keyframe
edited or deleted, a pinned version changed, an occurrence gone, an asset's content changed or a
frame's progress moved all make it stale. A stale acceptance is refused whole: no label is written
and no progress moves. Each label is written through `add` under its proposal id, with
the class, the pinned version, the proposal's geometry and attributes, so every rule of a person's
write applies and its asset lands `annotated`. Accepting the same proposal again finds it stored
and counts it in `already_accepted`. Nothing stored is replaced or deleted.

`InterpolationService.review(job_id, origin, proposals, rejected=())` (kernel only, like `propose`)
reads, from one snapshot and without writing, where each distinct proposal stands, in input order:
`accepted` when a label is stored under its id (this wins over every other status, even a
rejection, and is never undone), `stale` when deriving the same keyframes now gives another origin
or not that proposal, `rejected` when its id is in the `rejected` the caller passes, otherwise
`pending`. A rejection is the caller's and is not persisted, so the unselected remainder of a
partial acceptance is `pending` again unless the caller still holds it as rejected. It refuses an
edited proposal or another job's origin as `accept` does (`PROPOSAL_MISMATCH`).

**A pending proposal depends on its seeds.** Each interpolation proposal depends on both keyframes
of its origin, recorded in the shape a stored label's derivation uses: annotation, occurrence and
revision. Editing or deleting a keyframe's annotation makes `stale` exactly the proposals of the
origins that name it - a keyframe two spans share invalidates both, and the spans on either side
of an edited end stay `pending` - and `review` reports a deleted keyframe as `stale`, not as a
missing annotation. Nothing stored moves: a label already accepted stays `accepted` and unchanged,
and its record's [`changed_seeds`](#an-accepted-proposal-says-what-it-was-derived-from) names the
seed that moved. The rule is the domain's: `stale_seeds(seeds, current)` compares seeds with the
annotations as they are now, `stale_dependents(dependencies, current)` names the proposals that
depend on one that moved, and `proposal_status` orders `accepted`, `stale`, `rejected`, `pending`.
A proposal kind whose seeds have another shape maps each to a `DerivationSeed` (`keyframe_seed` for
a keyframe) and asks the same functions. The other dependencies are checked where they were: the
pinned schema version and the timing through the origin, an occurrence and its asset's content
through the proposal's id, and a model's revision by the services that run one.

**An accepted interpolation is a person's label.** It is written with `provenance="human"` and no
`inference` record, because a person accepted it and no model made it. `Provenance` gains no value
for it; its [derivation record](#an-accepted-proposal-says-what-it-was-derived-from) says it was
interpolated, from which keyframes at which revisions. Linking the labels to a track is
`TrackService.observe`, as for any label.

### Continuing reviewed boxes with a detector

A [tracking run](inference.md#tracking-through-a-sequence) may be given `seeds`: keyframes, as
`KeyframeService` read them, whose boxes the detector's answers continue. The option exists in
the kernel and inference layer (`propose_tracks`, `record_tracking_run`) and in the
`annotation.track_proposal` job payload; no REST, CLI or MCP surface carries it yet, and their
`origin` and track shapes drop the seed, so a seeded proposal sent back through them is
`PROPOSAL_MISMATCH`. The run passes the same runtime admission as an unseeded one.

- **A seed is read again.** `TrackService.seeds` applies every
  [keyframe rule](#keyframes-a-judged-annotation-at-an-occurrence) from one snapshot. The keyframe
  must describe its label exactly: another class than the label's, or a class the run does not
  ask the detector for, is `KEYFRAME_CLASS_MISMATCH`; a label changed since it was read, or a
  keyframe naming another position, asset or geometry type, is `PROPOSAL_STALE`. It refuses a
  label that is not an axis-aligned box (`TRACK_GEOMETRY_MISMATCH`), a seed of another source
  (`KEYFRAME_SOURCE_MISMATCH`), a seed outside the range or more than 32 seeds
  (`INVALID_SEQUENCE_RANGE`), and two seeds naming one annotation or one track, or a label a track
  observes at another occurrence of the same asset (`ANNOTATION_ALREADY_OBSERVED`). A seed no track
  observes must also be one a new track may observe, as `start` requires.
- **Forward only, after the last seed.** Each seed is a track open before the first frame, with
  its box as the last one, so it wins a tie against a new detection and continues under the
  ordinary association rule, `max_gap` included. The run covers the occurrences after the last
  seed's position, bounded by the range and stopped by the first frame somebody worked, as any run
  is. A seed more than `max_gap` positions before that first frame could continue nothing, so it
  is refused (`INVALID_SEQUENCE_RANGE`) rather than dropped: seed nearby positions, or track far
  apart ones in separate runs. Detections no seed continues still start tracks of their own.
- **The seed is never proposed or written.** A continuing proposal names its seed (`seed`, the
  annotation id) and observes only the frames after it. The origin records every seed - its
  keyframe, its box and the track observing it - so each id is derived from them; an unseeded
  run's ids are unchanged.
- **The track keeps its id.** Accepting a continuation of a seed a track observed appends the
  frames to that track: no track is created or renumbered, and once it observes every frame the
  proposal counts in `already_accepted`. A seed nobody observed starts a track under the
  proposal's id, observing the seed and then the frames. The seed's label is not edited either way.
- **Refused at acceptance**, all or none: a seed whose label, occurrence or observing track
  changed since the run, whose track now observes it at another occurrence, or whose track has
  observed one of the frames since (`PROPOSAL_STALE`); a seed whose label, or whose track, is of
  another class than the proposal (`TRACK_CLASS_MISMATCH`); two selected proposals continuing one seed or a proposal
  stripped of its seed or given another class (`PROPOSAL_MISMATCH`), and every refusal of an
  unseeded acceptance - a frame that gained a label since the run is `PROPOSAL_STALE`.

### Propagating from keyframes

`visionset.inference.propose_propagation(workspace, job_id=, connection_id=, seeds=, sequence=,
direction=)` carries one object from one or more keyframes, as `KeyframeService` read them,
through a bounded `SequenceRange` of one source, using the connection's
[sequence session](architecture/backend/inference.md#a-sequence-session-carries-reviewed-seeds-through-frames).
REST, the CLI and MCP reach it through [one contract](#one-contract-for-every-operation), and the
annotator's *Propagate from keyframes* panel through REST. It writes nothing.
`PropagationService.plan` reads each seed again under every keyframe rule and refuses before any
runner is built; the runner is then built through the provider pool, so the
runtime gate holds, and a model without a sequence session is `SEQUENCE_SESSION_UNSUPPORTED`. The
SAM 2.1 checkpoints [admitted for propagation](architecture/backend/model-admission.md#sam-21-mask-propagation)
open one; no other model does. The [built-in stand-in](inference.md#the-built-in-stand-in-and-what-it-is-for)
opens one at revision `sequence`, for checking a setup; it tracks nothing.

- **Direction is explicit.** `forward` carries each seed to later positions, `backward` to earlier
  ones, `bidirectional` both ways. A seed's own occurrence is never proposed, and a walk stops
  before any other seed's occurrence or any occurrence that decodes to a seed's asset: a confirmed
  keyframe is a boundary no seed proposes across.
  The session is asked only about the contiguous occurrences the seeds reach, within the range.
- **Overlap is ranked, never merged.** Where two seeds reach one occurrence, each answer is its own
  proposal. Rank `0` goes to the nearest seed by position, then the earlier seed, then the lower
  annotation id (`nearest_seed_v1`); the rest keep rank `1` and up as suggestions. The same seeds,
  range, direction and answers give the same proposals and ids in any input order.
- **A seed box is clipped to its frame.** A seed is a box or a whole-frame mask. The session is given
  a mask unchanged, and of a box only the part on its frame, so an object entering or leaving the
  picture can seed a run; the stored label keeps its box as drawn. The proposal carries the seed's class and attributes. An answer in a geometry the
  pinned class does not admit, or off the frame, is counted in `discarded`.
- **Only frames a person may still label.** As for interpolation, an occurrence whose asset is
  `unannotated` or `annotated` gets a proposal beside whatever is there; any other progress is
  listed in `skipped` and the walk continues past it.
- **Refused before a runner is built:** no seed, a seed named twice, or one that is not a box or a
  mask (`INVALID_SEQUENCE_REQUEST`); more than 32 seeds (`SEQUENCE_LIMIT_EXCEEDED`); seeds of two
  classes (`KEYFRAME_CLASS_MISMATCH`) or another source (`KEYFRAME_SOURCE_MISMATCH`); a seed outside
  the range, an end that is not a held position or a range of more than 300 occurrences
  (`INVALID_SEQUENCE_RANGE`); a seed box with no area on its frame, such as one that only touches
  the edge (`PROMPT_POINT_OUT_OF_BOUNDS`); a seed edited since it was read (`PROPOSAL_STALE`); and the job,
  batch and source refusals a tracking run has. When no seed reaches a frame, no runner is built.

The origin names the job, range, direction, pinned version, class, every seed (occurrence,
annotation, revision), the connection, model, revision, `model_ref` and driver; a proposal's `id`
is derived from it and from what the proposal says. `PropagationService.accept(job_id, origin,
proposals)` stores the selected ones in one transaction, all or none, at most one per asset. It
works the seeds' reach out again over the origin's range and direction, and refuses with
`PROPOSAL_MISMATCH` a proposal off its seed's reach (a seed's frame, outside the range, the wrong
direction) or ranked better than its seed's place there, as well as an edited proposal or two on
one asset. It refuses with `PROPOSAL_STALE` when a seed changed, the pinned version or the
connection's model, revision or driver moved, the range no longer holds the seeds, an occurrence
or its asset's content changed, a frame's progress no longer takes a label, or the asset already
holds a label propagated from any of the same seeds, whichever run made it. Each label is written through
`add` under its proposal id with `provenance="model"`, its `inference` record and a `propagation`
[derivation record](#an-accepted-proposal-says-what-it-was-derived-from), so its asset lands
`annotated`. Seeds and every other stored label are never edited, replaced or deleted.
`PropagationService.review(job_id, origin, proposals, rejected=())` reads `accepted`, `stale`,
`rejected` or `pending` as interpolation's review does; a seed deleted, moved or no longer judged
reads `stale` rather than refusing.
A proposal already stored under its id counts in `already_accepted` and is not written again, so
accepting the same selection twice writes once; a proposal not sent is untouched, so a partial
acceptance leaves the rest `pending` and a rejection stays the caller's. [The
annotator](ui/annotator.md) reviews in bulk over these two calls alone: its selection, its reject
list and its preview are the client's, and every status it shows is `review`'s.

#### Recomputing after a correction

`visionset.inference.refresh_propagation(workspace, job_id=, origin=, proposals=, seeds=)` reruns
a propagation after a person edits, deletes or adds one of its keyframes, and writes nothing.
`seeds` are the object's keyframes as read after the correction; `origin` and `proposals` are the
run being corrected. A label accepted from this run and edited since is a keyframe of the same
object, and the kernel adds it whether or not `seeds` names it, while it keeps the run's class, sits
on a judged frame and was not one of the run's `known` labels; when it cannot seed, or takes the
seeds past the limit, the refresh is refused and nothing is carried. A keyframe deleted, replaced or
left out of `seeds` is recorded in the new origin's `earlier_seeds`, so a label accepted from it is
still this object's in every later refresh: editing it is a correction, and a suggestion on its
frame reads `already_propagated`. This holds for a keyframe left out because it was another object's
too: labels later propagated from it count as this object's, so propose again without it instead of
refreshing. The refresh returns a `PropagationRefresh`: a proposal set against a new origin, the `affected` occurrences, `carried` (each kept proposal's old id mapped to its new one)
and `superseded`. Every surface asks it through `SequenceLabeling.refresh`
([one contract](#one-contract-for-every-operation)): REST queues it, the CLI's `sequence refresh`
and MCP's `refresh_sequence_proposals` run it inline, and each records an
`annotation.sequence_refresh` run that `run(job_id, run_id)` reads with its `refresh` changes.
A refresh is never started for the person: it runs only when a caller asks after a correction.

- **Only the affected window reruns.** An occurrence is affected when the seeds reaching it, in
  rank order and at their revisions, differ before and after (`affected_occurrences`): an edited
  seed's reach, a deleted seed's frame and the reach its neighbours gain, an added keyframe's frame
  and what it takes over. A keyframe the correction does not touch is a boundary the window does
  not cross. The session is asked only from the seeds reaching an affected occurrence; when none
  is affected no runner is built.
- **Everything else is carried unchanged.** A proposal at an unaffected occurrence that its seed
  still reaches keeps its geometry, confidence and rank under the new origin's id. A proposal
  already accepted is neither carried nor superseded, and no stored label is edited, replaced or
  deleted. A carried proposal never takes another model's name: when the rerun's `model_ref` is
  not the run's and anything would be carried, the refresh is refused with `PROPOSAL_STALE`;
  propose again over the whole range.
- **Refused before a runner is built:** an origin of another job or an edited proposal
  (`PROPOSAL_MISMATCH`), seeds of another class (`KEYFRAME_CLASS_MISMATCH`), a pinned version or a
  connection model, revision or driver that moved (`PROPOSAL_STALE`), and every refusal of `plan`.
- **A superseded run cannot commit.** The origin records `known`: the confirmed labels of its
  class in the range that were not seeds when it was planned. A label of the class confirmed since
  (drawn, or accepted from this run and then edited) is treated as a keyframe, and every
  proposal whose occurrence it affects is refused by `accept` with `PROPOSAL_STALE` and reads
  `stale` in `review`; so does every proposal of the run not yet accepted once a seed is
  edited. Once a seed is deleted every proposal not yet accepted reads `stale`, and `accept` is
  `ANNOTATION_NOT_FOUND`; an accepted proposal stays `accepted`. A refresh is held to the same
  rule: a correction made after it planned makes its proposals, carried ones included, `stale`,
  so a refresh never overwrites a newer correction. Every run,
  `propose_propagation` included, checks the same between answers and cancels its session with
  `PROPOSAL_STALE`. The kernel cannot tell a second object of the class from a correction when
  the label was not accepted from the run, so a new label of another object reads as one too; a
  refresh that leaves it out of `seeds` carries the proposals under an origin that knows it.

#### One contract for every operation

`visionset.inference.SequenceLabeling(workspace)` (REST consumes it, see
[surfaces.md](surfaces.md#sequence-auto-labeling-over-rest), and so do the CLI and MCP, see
[surfaces.md](surfaces.md#sequence-auto-labeling-on-the-cli-and-mcp)) asks propagation's four operations in typed requests from
`visionset.kernel.domain`: `propose(ProposeSequenceRequest)`, `refresh(RefreshSequenceRequest)`,
`review(ReviewSequenceRequest)` and `accept(AcceptSequenceRequest)`. Each also takes a plain
mapping of the same fields. It adds no rule of its own: it calls the `PropagationService` methods
above, so every read comes from one snapshot, nothing is written before `accept`, and `accept`
writes all or none.

- **One validation boundary.** Every request passes through `sequence_request`: a field missing,
  unknown or of the wrong type, or another operation's request, is `INVALID_SEQUENCE_REQUEST`
  before anything is read. `direction` (`forward`, `backward` or `bidirectional`) has no default.
  A reversed range stays `INVALID_SEQUENCE_RANGE`.
- **Typed refusals.** Every refusal is a kernel error with a stable code: a model without a
  sequence session is `SEQUENCE_SESSION_UNSUPPORTED`; a seed changed since it was read, or a
  connection that records another driver than the request's optional `runtime`, is
  `PROPOSAL_STALE`. `runtime` is compared after the plan's own refusals and before any runner is
  built; an instance built without validation is validated again.
- **Progress and cancellation.** A run reports `SequenceProgress(done, total)`; `done` never
  decreases. `should_stop` cancels the session between answers. The result's `outcome` is
  `completed` or `cancelled`: a cancelled run keeps the proposals for the frames already answered,
  reviewable and acceptable like any others, discards the rest and counts them in `unanswered`.
  A seed that changed by the time the run stops makes it `PROPOSAL_STALE`, cancelled or not.
  Nothing is confirmed except by `accept`.
- **Review is a state view.** `review` returns each distinct proposal with its `pending`,
  `accepted`, `rejected` or `stale` status, in input order. A `stale` one lists the causes found in
  `reasons`, an open vocabulary a client must tolerate: `seed_edited`, `seed_deleted`,
  `seed_unjudged` (the seed's frame left the job, was skipped or is no longer judged),
  `schema_changed`, `model_changed` (the connection is gone or its model, revision or driver
  moved), `range_changed` (the range lost an end or a seed), `frame_changed` (the occurrence is
  gone or its picture changed), `frame_settled` (the frame no longer takes a label), `overtaken`
  (a label of the class confirmed since changes which seed reaches it) and `already_propagated`
  (the frame holds a label propagated from one of the run's seeds or `earlier_seeds`). Every other status has none.
  The list is what was found, not every cause that holds: a seed names only the first of its
  rules it fails, and `overtaken` is not worked out once `range_changed` holds.
- **Undo restores a run.** A seed's revision is the content a person judged (class, schema
  version, geometry, attributes), not an edit counter. A seed edited and then restored exactly,
  as an editor's undo saves it, reads at its old revision again, and the proposals it made read
  `pending` and are acceptable; a seed that differs in anything, however small, stays
  `seed_edited`.
- **Queued runs.** `check(request)` refuses a connection that is not set up to run here, then
  validates and plans a propose request as `propose` would, and runs nothing, for a caller that queues the run as an `annotation.sequence_proposal` job;
  `run(job_id, run_id)` reads that job's `SequenceRun`: state, progress, refusal code and result.
  `cancel(job_id, run_id)` asks it to stop through the queue's own cancel and reads it again.
  `visionset.inference.record_sequence_run(workspace, request)` runs a propose request inline on
  a row of the same type, written `running` after every refusal of `check`, so the CLI and MCP
  record what they run, and answers the `SequenceRun` it settled from the result it holds; `keyframe_propose_request` builds the request from
  `(occurrence_id, annotation_id)` seeds as REST reads them. `check_refresh`,
  `record_refresh_run` and `keyframe_refresh_request` do the same for a refresh, on an
  `annotation.sequence_refresh` row; `run` and `cancel` read and stop either kind.

#### Example: propose, review and accept on the SDK

`workspace` is an open `WorkspaceService`. `job_id` names an open job, `connection_id` a
connection whose model opens a sequence session, and `source_id` a video or image sequence.
`seed_occurrence_id` and `seed_annotation_id` name a box a person confirmed at a position
between `start` and `end`. `tests/docs/test_executable_examples.py` runs this block against a
synthetic clip with a stand-in model.

<!-- runnable-example: sequence-sdk -->
```python
from visionset.inference import SequenceLabeling
from visionset.kernel.services.keyframe_service import KeyframeService

seed = KeyframeService(workspace).resolve(job_id, seed_occurrence_id, seed_annotation_id)
labeling = SequenceLabeling(workspace)
result = labeling.propose(
    {
        "job_id": job_id,
        "connection_id": connection_id,
        "seeds": [seed],
        "sequence": {"source_id": source_id, "start": start, "end": end},
        "direction": "forward",
    }
)
held = {
    "job_id": job_id,
    "origin": result.proposals.origin,
    "proposals": result.proposals.proposals,
}

statuses = [state.status.value for state in labeling.review(held)]  # writes nothing
accepted = labeling.accept(held)  # all or none
repeated = labeling.accept(held)  # writes nothing, counts the repeats
assert repeated.already_accepted == len(accepted.written)
```

A refusal is a kernel error with a stable code. From `accept`, `PROPOSAL_STALE` means a seed, the
pin, the connection or a frame moved since the run, and `ANNOTATION_NOT_FOUND` that a seed was
deleted; either way nothing is written, every proposal not yet accepted reads `stale` in `review`,
and the remedy is to propose again.
The [support tiers](surfaces.md#support-tiers) say which surfaces carry this workflow.

### Gated association: motion, appearance and ambiguity

`AssociationParameters.gating`, an `AssociationGating`, adds motion, appearance and an ambiguity
rule to the [overlap rule](inference.md#tracking-through-a-sequence). It exists in the kernel and
inference layer and in the `annotation.track_proposal` job payload; no REST, CLI or MCP surface
carries it yet, and their `origin` shapes drop it, so a gated proposal sent back through them is
`PROPOSAL_MISMATCH`. Absent, association is the overlap rule exactly: the payload, the origin and
every id are those of a run made before gating existed.

- **Motion.** A track's next box is its last box moved at the constant velocity of its latest
  `motion_window` observations (default 2, at most 8; 1 predicts no motion), across any gap.
  A candidate continues it only if its overlap with that prediction is at least `iou_threshold`
  and its centre lies within `max_centre_distance` (default 1.0, at most 10) of the predicted
  centre, in units of the square root of the predicted box's area.
- **Appearance.** A candidate may carry an `embedding` the caller computed; `propose_tracks`
  takes an `appearance` callable that embeds one asset's kept boxes, once per distinct asset, and
  the origin does not record which model embedded. When a candidate and its track's latest box
  both carry one, their cosine similarity must be at least `min_appearance_similarity` (default
  0.5), and the pair scores `(1 - appearance_weight) * overlap + appearance_weight * similarity`
  (default weight 0.5); otherwise it scores its overlap, so a run without embeddings is the
  motion and overlap rule. An empty, non-finite or zero-length embedding, or one of another
  dimension than the run's others, is a `ValueError`, whether or not the candidate would be
  linked. Seeds carry none: until its first link a seed's track is scored on motion and overlap
  alone, even against rivals scored with appearance.
- **Ambiguity stays uncommitted.** Pairs are taken by descending score, then track creation
  order, then candidate order, as before. A pair within `ambiguity_margin` (default 0.1) of a
  rival - another candidate its track could take, or another track its candidate could join,
  neither linked yet in this frame - is not linked: the track coasts, within `max_gap`, and the
  candidate, unless another pair links it, is held back and starts no track, so a doubled
  detection of a parked car leaves its one track intact. It counts in `detections_unlinked`. A
  candidate that no track scored starts a track as before.
- **Recorded.** The origin's `algorithm` is `greedy_gated_v1` and its parameters carry every
  gating value, so a track's id changes with any of them; a box's id does not. An origin naming
  `greedy_iou_v1` or `greedy_gated_v1` against parameters that select the other rule is
  `PROPOSAL_MISMATCH`.

The evaluation protocol is `tests/kernel/test_tracking_gating.py`: two cars crossing at six pixels
a frame, which the overlap rule swaps (two identity switches against the true identities) and
gating does not; two overlapping look-alikes that swap places, told apart only by their
embeddings; cars that never cross, linked alike by both rules; and a box equally close to two
tracks, or a track equally close to two boxes, which gating leaves unlinked; and a parked car
detected twice in one frame, which keeps one track. The default values
are pinned there.

### Occluded and missing frames inside a track

A gated run with `AssociationGating.occlusion_coverage` set (a share in `(0, 1]`) lists, beside
each proposed track's `frames`, the occurrences it was linked to nothing at as `gaps`. Each frame
is in one of three states:

- **visible** - a detection: a `frames` entry, with its `geometry` and `annotation_id`.
- **occluded** - a `gaps` entry whose `predicted` box is where the track's constant-velocity motion
  places it. It is occluded only when the track carries a velocity, at least two observations in
  its `motion_window` (a seed counts as one), and a detection kept there - of any asked class,
  inside the asset, among the frame's `MAX_DETECTIONS_PER_FRAME` most confident, after duplicates
  are merged, and not held back as ambiguous - covers at least `occlusion_coverage` of that
  predicted box.
- **missing** - a `gaps` entry with no box at all: nothing explains the absence.

The rules:

- **Bounded and closed.** A gap is listed only between two visible frames of the same track, or
  between its seed and its first frame, and only when the track was linked again within `max_gap`
  positions. A track that never re-appears lists no trailing gap; one that re-appears later than
  `max_gap` is a new track, exactly as without the option. Positions the source does not hold are
  never listed.
- **Never a label.** A gap has no `geometry` and no `annotation_id`. `accept_proposals` writes and
  observes only `frames`: no annotation, observation or progress stamp for a gap frame, and
  `annotations_written` counts boxes only. A predicted box is never stored, exported or counted.
- **Part of the proposal.** The gaps are folded into the track's id, so an edited, added or
  stripped gap is `PROPOSAL_MISMATCH`, as is a gap the origin's parameters do not list, a gap
  wider than `max_gap`, or one on, after the last of, or (unseeded) before the first of the visible
  frames. A gap whose state and `predicted` box disagree is refused when the proposal is read.
- **Off by default.** Without the option the payload, the origin, the proposals and every id are
  those of a run made before it existed, and listing gaps never changes a link.
- **Surfaces.** REST and MCP do not carry `gaps` yet: their proposal shapes forbid unknown keys,
  so a `gaps` key sent to them is a validation error (a 422, or an MCP tool error), and a proposal
  sent without its gaps is `PROPOSAL_MISMATCH`. The CLI reads a proposals file as the kernel
  `TrackProposal`, so it carries `gaps` and accepts a gapped proposal whose origin lists them.

The fixtures are `tests/kernel/test_tracking_gaps.py` (a car passing behind a parked truck keeps
its track, a seed continued across an occlusion, a gap past `max_gap`, a trailing coast) and
`tests/inference/test_track_gaps.py` (acceptance stores exactly the visible-only run's boxes).

### Re-identifying an object that reappears

An object hidden for longer than `max_gap` comes back as a second proposed track.
`reidentify(proposals, gates, *, appearance=None, reviewed=frozenset())` (kernel only; no REST,
CLI or MCP surface carries it yet) is an explicit step a caller runs over one `TrackProposalSet`:
it says, for a track that starts later, which earlier track it may continue. Nothing runs it
implicitly, and a run's payload, origin, proposals and ids are the same whether or not it is
called.

- **Bounded and gated.** A track is lost at its last frame and starts at its first, or at its
  seed when it continues one; a seed lies before every frame of its run, so a seeded track is
  never a reappearing one, and its seed counts toward its velocity when it is lost. A candidate
  is an earlier track of the same class lost at most `ReidentificationGates.max_gap` positions
  (default 30, at most 300) before the later track starts; `gap` is the positions between, and
  `position` and `reappeared_at` are where the later track starts. The earlier track's box is
  predicted there at the constant velocity of its latest `motion_window` observations; the motion
  score is `1 - distance / (max_centre_distance * size)` (default 2.0 box sizes), and a farther
  centre is refused. When `appearance`, a map from a proposed frame's `annotation_id` to an
  embedding, holds the earlier track's last frame and the later one's first, their cosine
  similarity must reach `min_appearance_similarity` (default 0.7) and the score is
  `(1 - appearance_weight) * motion + appearance_weight * similarity`. A score under `min_score`
  (default 0.5) is no candidate.
- **Offered only when it clearly wins.** A pair is offered only when its score exceeds every
  rival's - another pair sharing its earlier or its later track, whenever that rival's other
  track occurs - by more than `margin` (default 0.1; a lead of exactly the margin, or an exact
  tie at margin 0, is within it). A pair whose two sides do not both carry an embedding, or both
  lack one, is never offered, and its score is never compared with another's: it holds every
  rival it has for review. The one excused rival is the same object lost twice: a rival is not
  counted when the offer of its track as this pair's continuation, or predecessor, stands, so an
  object lost twice is offered link by link, and an offer skipping a track offered between its
  two is dropped. Each track is offered at most once each way.
- **Ambiguity is held, never resolved around.** A later track with a candidate whose earlier
  track no offer took is `ambiguous`, and lists every candidate, best first; an earlier track
  held that way is offered to no later track either.
- **Never a merge.** Each answer, a `Reidentification`, names the later track, its status, and
  its candidates, the offered one first and the rest best first, each with the occurrence it was
  lost at, the gap, and its motion, appearance and total scores. It changes no proposal, track,
  annotation or id. `unambiguous` offers one candidate; `extends_reviewed` offers one that would
  extend a reviewed track - one continuing a seed, or one whose id is in `reviewed`, the
  proposals already accepted - which only a person does. Two reviewed tracks are never
  candidates of each other, and an offer that would join two through a chain of offers is held
  as `ambiguous`. `needs_review` is true for every status but `unambiguous`.
- **Refused.** A proposal not proposed against the set's origin is `PROPOSAL_MISMATCH`, and a set
  of more than `MAX_REIDENTIFICATION_TRACKS` (1000) tracks is `INVALID_SEQUENCE_RANGE`. A
  `reviewed` id the set does not propose, or an embedding keyed by no proposed frame, or empty,
  non-finite, of zero length or of another dimension than the others, is a `ValueError`.

The evaluation protocol is `tests/kernel/test_tracking_reidentification.py`.
`measure_reidentification(proposals, answers, truth)` scores answers against each proposal's true
object, reading tracks as `reidentify` does: `reappearances` (consecutive tracks of one object,
the later starting after the earlier is lost), `recovered` (offers joining two tracks of one
object), `false_merges` (offers joining two objects) and `held_for_review` (ambiguous answers),
with `identity_recovery` the ratio of the first two. Truth missing a proposal, or an answer
naming a track the set does not propose, is a `ValueError`. The fixtures are a car hidden for ten
frames, two cars hidden together in separate lanes, a car reappearing halfway between two parked
look-alikes - held for review on motion alone, recovered with embeddings - and a different car
driving out where a hidden one is predicted, refused on appearance, held for review when only
the hidden car carries an embedding, and counted as a false merge on motion alone, which is why
appearance evidence is worth supplying.

### Discovering new objects and lost tracks

`discover(proposals, parameters, *, eligible=None, reviewed=frozenset(), reidentifications=(),
existing=(), frame_size=None)` (kernel only; no REST, CLI or MCP surface carries it yet) is an
explicit step a caller runs over one `TrackProposalSet`, on the positions it names `eligible`
(a collection of integers, each in the origin's range, repeats counted once, at most
`MAX_DISCOVERY_POSITIONS`, 300; `None` names every position of the range, so a source with
missing positions names the ones it holds). Only positions the run reached are read: a
candidate starts, and a loss is found, before `stopped_at` or up to the range's end. With
`eligible=None`, every object visible at the range's start is a new-object candidate unless a
seed continues it or its box is supplied in `existing`. Nothing runs it implicitly, and a run's payload, origin, proposals and ids are the same whether or not it is
called. Its answer, a `TrackDiscovery`, changes no proposal, track, annotation or id.

- **New-object candidates.** A track whose first visible frame is at an eligible position is a
  candidate unless something known explains it: it continues a seed, its id is in `reviewed`
  (the proposals already accepted), or a re-identification answer of any status - ambiguous ones
  included - names it as reappearing. A candidate names its proposal, its first frame's
  occurrence and position, and the box the detector found there. Its `identity` is
  `new_object_identity(source_id, label_class, first_annotation_id)`, a UUIDv5: a proposed box's
  annotation id does not depend on the range or the association parameters, so two runs of one
  job and model first seeing the object in the same box name it alike, and two objects never
  alike. The annotation id is derived from the job, schema version, connection, model and prompt, so
  the identity is stable within one job and model only; another job or model names the same object anew.
- **Duplicates are gated, never dropped.** A candidate whose first box overlaps, by at least
  `DiscoveryParameters.duplicate_iou` (default 0.7), a box of the same class at the same
  position - a stored box the caller names in `existing` (at most `MAX_DISCOVERY_EXISTING`,
  10000; one at a position no candidate starts at, in the range or not, is ignored), another
  proposed track's visible frame, or a visible frame of a candidate kept before it - is
  listed in `duplicates` with the box it overlaps most (`existing`, `track` or `candidate`, its
  id, and the overlap; the lower id on a tie). Candidates are ranked by position, then the longest track,
  the most confident first frame, and the proposal id, so the order of the set changes nothing. A
  seed lies before every frame of its run, so no candidate can repeat one.
- **Lost tracks, never extended.** A track is lost when an eligible position after its last frame
  lies within the run (before `stopped_at`, or up to the range's end); `lost_position` is the
  first. Its `reason` is, in this order: `reidentified` when an offered, not ambiguous, answer in
  `reidentifications` names it as the lost candidate (`explained_by` the later track);
  `left_frame_edge` when `frame_size` is given and its last box lies within `edge_margin`
  (default 0.02 of the frame's width or height) of an edge its motion was carrying it out through
  (strictly outward: a still box, or one moving along the edge, did not leave);
  `occluded` when a track of another class has a visible box at `lost_position` covering
  `occlusion_coverage` (default 0.5) of where the constant velocity of its latest `motion_window`
  (default 2) observations, a seed included, places it (`explained_by` the one covering most, the
  lower id on a tie, whatever the set's order); else `unexplained`. A box of its own class there
  is no occluder: it is the object still in view under another track, an identity switch, and the
  loss stays `unexplained`. A lost track names its
  last visible frame and the position it was missed at, and carries no box, prediction or
  annotation id for it or anything after it, so nothing past a loss can be accepted. A track seen
  until the run's last position, or with no eligible position after it, is not lost.
- **Refused.** A proposal not proposed against the set's origin is `PROPOSAL_MISMATCH`. A set of
  more than `MAX_DISCOVERY_TRACKS` (1000) tracks or proposing one track id twice, too many stored
  boxes, a `reviewed` that is not a set, or an `eligible` that is not a collection of integers
  (a bool, float or string is not one), is empty, oversized or out of range is
  `INVALID_SEQUENCE_RANGE`. A `reviewed` id or a re-identification naming a track the set does
  not propose, a re-identification naming its own track as the lost candidate, or a `frame_size`
  that is not a finite positive width and height, is a `ValueError`.

The evaluation protocol is `tests/kernel/test_tracking_discovery.py`: two cars arriving together
(two identities, the same across another range and other association parameters), a car detected
twice in one box (gated against its track), two candidates of one box (the longer, then the more
confident, kept), a stored box at the same position (gated) and at another position, class or
overlap (not), a car hidden behind a wall (lost as `unexplained`, or `reidentified` when
re-identification offers its continuation), a car driving off each of the four edges
(`left_frame_edge`) but not one still at or moving along an edge, a car driving into a parked
truck (`occluded`, the truck named whatever the order) but not into a parked car or a car that
appears where it was lost (`unexplained`), a run stopped before later detections (nothing read
past it), the ranking checked over every order of four tracks, and every box an answer names
checked against the detector's.

### Evaluating tracking identity

`score_tracking(truth, predicted)` (kernel only; no REST, CLI or MCP surface carries it) scores
predicted tracks against ground-truth tracks over one sequence and one class of boxes, following
the definitions of the [TrackEval](https://github.com/JonathonLuiten/TrackEval) reference
implementation. A track on either side is an `EvaluatedTrack`: a string `id` and its
`TrackedBox`es, an integer `position` and an axis-aligned box, ascending by position, one per
position. `evaluated_tracks(proposals, label_class=...)` turns the tracks of one class of a
`TrackProposalSet` into predicted tracks, keyed by proposal id and holding only visible frames: an
occluded gap's predicted box is never scored. `label_class` may be left out only when the set
holds at most one class; a class the set does not hold gives no tracks. The answer is a
`TrackingScore` value; nothing is read from or written to a workspace.

- **Protocol.** Similarity is box IoU, computed as TrackEval does from the boxes' corners, so it
  stays within 0 and 1 and a box matched with itself scores exactly 1; an IoU whose union is no
  larger than machine epsilon is 0. Only positions some track holds are scored; a position neither
  side holds changes nothing, as in TrackEval. Answers depend only on ids and boxes, never on the
  order tracks are given in.
- **Identity switches and fragmentations (CLEAR).** Each position is matched by the Hungarian
  method over pairs with IoU at least `MATCH_IOU_THRESHOLD` (0.5), preferring the pair that
  continues the previous position's match. A true track matched to another predicted id than its
  last match - however long ago - is an identity switch. A fragmentation is a true track matched
  again after a position where it went unmatched, counted after its first match. As in TrackEval,
  a position where one side holds no box at all neither matches nor interrupts a match.
  `mean_matched_iou` is the mean IoU of these matches.
- **IDF1, IDP, IDR.** Whole tracks are matched one to one to maximize IDTP, the boxes a matched
  pair holds at the same position with IoU at least 0.5; IDFN and IDFP are the true and predicted
  boxes outside it, and `IDF1 = IDTP / (IDTP + (IDFP + IDFN) / 2)`.
- **HOTA.** Each position is matched once, maximizing the pair's global alignment times its IoU.
  At each alpha in `HOTA_ALPHAS` (0.05 to 0.95 in steps of 0.05) a match counts when its IoU
  reaches alpha: `DetA = TP / (TP + FN + FP)`, `AssA` the mean over matches of the matched pair's
  `TPA / (TPA + FNA + FPA)`, `LocA` the mean IoU of the matches, and `HOTA = sqrt(DetA * AssA)`.
  `by_alpha` holds each alpha; `hota`, `detection_accuracy`, `association_accuracy` and
  `localization_accuracy` are the means over alphas.
- **Per position.** `frames` lists each scored position: the boxes on each side, the CLEAR
  matches, the switches there, and their mean IoU.
- **Empty sides.** As in TrackEval, with no boxes on a side IDF1, IDP, IDR, HOTA, DetA and AssA
  are 0 and LocA is 1, even when both sides are empty; the mean IoUs are `None` where nothing
  matched, where TrackEval's MOTP would report 0.
- **Refused.** A box that is no finite rectangle - a `bool` or a string for a number, a float
  position, a non-finite value, or a side that is not positive - an empty or over-long id, an
  empty track, and boxes out of position order are validation errors. Two tracks of one side
  sharing an id is a `ValueError`. `INVALID_SEQUENCE_RANGE` refuses a box beyond the measurable
  range - a corner coordinate whose magnitude exceeds `MAX_BOX_COORDINATE` (1e7 pixels), or a side,
  measured between the corners, shorter than `MIN_BOX_SIDE` (1e-6 pixels), so a box too small to
  survive its own coordinates underflows to a refusal rather than a zero or overflowing IoU - more
  than `MAX_EVALUATED_TRACKS` (50) tracks a side, which also bounds a side to 50 boxes at one
  position, and more than `MAX_TRACKING_OCCURRENCES` (300) positions across both sides.
  `evaluated_tracks` refuses with `INVALID_SEQUENCE_RANGE` a set of several classes without
  `label_class`, two proposals sharing an id, and a proposed box or track the evaluation cannot
  take.

The evaluation protocol is `tests/kernel/test_tracking_metrics.py`. Each measure is checked on
toy tracks with hand-derived values - perfect tracking, a single switch, fragmentation, a missed
object, a false-positive track, identities swapped at a crossing, an occlusion gap, reappearance
under a new id, a new object - and on seeded random scenes against an independent
reimplementation of TrackEval's code that matches by brute force. Seeded synthetic fixtures for
occlusion, crossing, reappearance and a new object pin the scores of the overlap and gated
association baselines, and show `reidentify` recovering the identity a long gap switched.

Limitations and failure cases:

- **Synthetic only.** The fixtures are generated boxes with seeded jitter; no score here is a
  claim about any detector, tracker or real video.
- **Ties.** When several matchings score exactly the same, a fixed rule over the tracks' id order
  picks one, where TrackEval leaves the choice to its solver: on exactly tied inputs, such as
  identical boxes, the two may report different, equally scored matches and so different switch
  counts.
- **Scope.** One class and one sequence at a time, boxes only: no masks, no class-aware or
  multi-sequence averaging, no crowd or distractor regions, and none of a benchmark's own
  preprocessing. Scores of several sequences are not combined.
- **Cost.** Matching is pure Python, cubic in the boxes it matches at once, and splits into
  independent groups of overlapping boxes. The track cap holds the worst case: at 50 tracks a
  side over 300 positions, a scene where every box overlaps every other at each position scored
  in 4.1 to 4.9 seconds and one where identities are assigned at random in about 0.5 seconds,
  measured on an x86-64 desktop under CPython 3.13. Seconds, not milliseconds.

### Positive and negative examples

`ExampleService.select(job_id, source_id, label_class, positives=None, negatives=())` (kernel
only; no REST, CLI or MCP surface carries it yet) returns the examples of one class in one
sequence source as an `ExampleSet`. Each example carries its polarity, class, geometry, source,
occurrence, position, asset, schema version and `revision`. The call reads the job, its
progress, the occurrences, the annotations and the pinned version from one snapshot and
writes nothing: no label, progress or `touched_at` moves.

- **A positive is a keyframe of the class.** With `positives=None` the set is exhaustive: every
  annotation of the class at an occurrence the job judged, by the
  [keyframe rules](#keyframes-a-judged-annotation-at-an-occurrence); frames the job cannot offer
  are skipped. Named positives (`PositiveExampleRef(occurrence_id, annotation_id)`) are refused
  instead of skipped, with the keyframe refusals, and `KEYFRAME_CLASS_MISMATCH` for another class.
  Its revision is the annotation's.
- **A negative is stated, never inferred.** A frame with no label of the class, a reviewed-empty
  frame included, is not a negative. Only a `NegativeExample(occurrence_id, geometry)` the caller
  names is one: a region the class's object is not in, or the whole frame when `geometry` is
  `None`. It must be on a frame the job judged (`ASSET_NOT_JUDGED`, `ASSET_NOT_WRITABLE`,
  `ASSET_NOT_IN_JOB`), of the source named (`KEYFRAME_SOURCE_MISMATCH`), with a geometry the
  class declares (`DISALLOWED_GEOMETRY`; a classification tag is `INVALID_ANNOTATION`) that
  overlaps its asset (`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS`). A whole-frame negative on an asset
  carrying a label of the class, or a region equal to such a label's geometry, is
  `NEGATIVE_EXAMPLE_CONTRADICTED`; a region that only overlaps a label is not judged. Its
  revision is a sha256 of the polarity, class, pinned version and geometry, so it never equals
  a positive's.
- **Deterministic.** Positives and negatives each come in position order, then by occurrence and
  key (the annotation id for a positive, the revision for a negative). A repeated example counts
  once and the order the caller named them in does not matter, so the same evidence always gives
  the same set and the same set `revision`. A class the pinned version does not declare is
  `LABEL_CLASS_NOT_IN_SCHEMA`.

**Edits and deletions are detected, not followed.** `ExampleService.verify(examples)` reads the
held set's evidence again from one snapshot and returns an `ExampleCheck` whose `changes` list,
in position order, every example that moved; `current` is true when there are none:

| Kind | Meaning |
| --- | --- |
| `edited` | A positive's annotation now has another revision, a class change included; a negative's revision changed with the pinned version. |
| `deleted` | A positive's annotation, or the occurrence of either kind, is gone. |
| `withdrawn` | The frame is no longer judged in the job, or the pinned version no longer admits the class or the negative's geometry. |
| `contradicted` | A label of the class now covers a negative as `select` would refuse it. |
| `added` | A judged annotation of the class an exhaustive set did not hold. A set of named positives reports none. |

A label deleted and drawn again with the same content is `deleted` plus, for an exhaustive set,
`added`: the annotation id is part of a positive's identity. `verify` reports and changes
nothing; refusing or recomputing what was built from a stale set is the caller's.

### Class example banks

`ExampleBankService` (SDK and kernel only; no REST, CLI or MCP surface yet) keeps the examples a
person chose to keep, one bank per `(project, schema_version, class)`, in the workspace
([the decision](architecture/decisions/a-class-example-bank-holds-references-never-copies.md)).
A schema change never carries entries over, and banks of other classes, versions and projects
never mix.

- **References only.** A positive entry is `PositiveExampleRef`-shaped: annotation, occurrence and
  the annotation's revision, plus the asset's content hash and, when `embedding_model` is given and
  the store holds one, the key and model identity of the region's embedding. A negative is explicit
  only, keyed as above by occurrence and negative revision. Vectors stay in the embedding store.
- **Eligible.** The frame's asset must be one a person confirmed and nobody wrote to since (the
  embedding rule); a frame any job holds `pre_labeled` is excluded, as is an unjudged or skipped
  one: `EXAMPLE_NOT_ELIGIBLE`, which also covers an annotation of another class or schema version.
  A negative follows the `select` rules above.
- **One per annotation.** An annotation already banked through another occurrence of its asset is
  skipped, and a tracked annotation is banked only at the occurrence its track observes it at
  (`ANNOTATION_NOT_AT_OCCURRENCE` otherwise).
- **Known limit.** Negative contradiction is `select`'s: exactly equal geometry, or any label of
  the class for a whole-frame negative, whatever its schema version. A box shifted by a hair or
  contained in a labeled object is accepted.
- **Limits.** `MAX_BANK_POSITIVES` and `MAX_BANK_NEGATIVES`, 50 each per class. An add that would
  pass one is refused whole with `CLASS_EXAMPLE_BANK_FULL`; nothing is evicted. An example already
  held is skipped, so adding it again keeps the revision. Checks and writes happen under the write
  lock, so two adds at the limit cannot both succeed.
- **Revision.** A sha256 over the scope and, per polarity, each entry's source, occurrence,
  annotation id (empty for a negative), revision, asset hash and embedding key, sorted by source id,
  position, occurrence id, then annotation id or negative revision. No clock or randomness is in it.
- **Edits are reported, not followed.** `check` lists each entry that is `edited`, `deleted`,
  `withdrawn` or `contradicted` (the kinds above; a frame whose asset or content hash changed is
  `edited`, and a label's provenance alone changes nothing); `bank` returns the entries as stored, stale or
  not; it, `check` and `snapshot` refuse an unknown project, schema version or class. `snapshot` returns the frozen `ExampleBank` only when none is stale and otherwise raises
  `EXAMPLE_BANK_STALE`. `remove` is the only way an entry leaves, and refreshing an edited positive
  is a `remove` then an `add`.

### Suggesting objects from class examples

`ExampleSuggestionService.suggest` (SDK and kernel only; no REST, CLI or MCP surface yet) scores
the candidate regions a detector found on one asset against a class bank
([the decision](architecture/decisions/examples-re-rank-and-gate-a-detectors-candidates.md)). The
detector localizes; the bank decides which candidates are kept and in what order. Nothing is
written: the answer is values, and a suggestion becomes a label only through `ProposalService.accept`.

- **The call.** The `origin` the detector's candidates were made against (it names the asset and the
  schema version, and the ids of the returned proposals are derived from it), a frozen `ExampleBank`
  snapshot, the candidate geometries, a required `min_score`, the `EmbeddingModel` and
  `RegionExtraction` the bank's positives were embedded with, and an `EmbeddingProvider`. It
  re-reads the bank and raises `EXAMPLE_BANK_STALE` when an entry's evidence moved or the bank is
  no longer the snapshot's.
- **Same model, same rule, or refused.** Every positive's recorded model id, revision and
  preprocessing hash must equal `model`, and its key must be the one `extraction` produces;
  otherwise `EXAMPLE_MODEL_MISMATCH` is raised before anything is embedded. Bank vectors are never
  re-embedded. A bank with no positive holding an embedding refuses with
  `EXAMPLE_BANK_NOT_EMBEDDED`.
- **Candidates.** At most `MAXIMUM_SUGGESTION_CANDIDATES` (100) per call, else
  `SUGGESTION_CANDIDATES_EXCEEDED`. A repeated geometry, a shape the class does not admit in the
  pinned schema, a region outside the asset and one with no pixels to crop are discarded and
  counted. The rest are cropped by `region_crop` under `extraction` and embedded in one request;
  nothing is stored.
- **The score** is `max_positive_cosine_less_negative_excess`: `p` is the greatest cosine
  similarity to a banked positive and `n` the greatest to a banked negative that has a region. The
  score is `p` with no such negative, else `p - max(0, n - p)`, clamped to `[0, 1]` and rounded to
  six decimals. **It is a similarity, not a probability, and it is not calibrated.** There is no
  default threshold: a candidate scoring below `min_score` is dropped and counted. A whole-frame
  negative has no region and is counted, not used.
- **Ranking** is the score descending, then the top and left of the region's crop window, then the
  hash of its geometry. No clock or randomness is read, so the same inputs give the same order.
- **Never its own examples.** A bank entry, of either polarity, on the asset being scored or whose
  asset has the origin's content hash is held out of the comparison by construction and counted in
  `entries_excluded_same_asset`; otherwise a labeled asset would match its own label at about 1.0.
  When that leaves no positive, the call refuses with `EXAMPLE_BANK_NOT_EMBEDDED`. Positives with no
  embedding are skipped and counted in `positives_without_embedding`.
- **A checked bank.** The passed bank must carry the revision of its own contents, and the stored
  bank is read again inside one read snapshot and must have that revision, else
  `EXAMPLE_BANK_STALE`; the stored bank is what is scored and recorded. A positive's vector is
  read afterwards, so a vector that vanishes in that window is `EMBEDDING_NOT_FOUND` or
  `WORKSPACE_CORRUPT`, never a silent skip. A vector of another dimension than the bank's is
  `EXAMPLE_MODEL_MISMATCH`.
- **Shape only.** A candidate is filtered by its shape against the pinned class. Keypoint count,
  skeleton and attributes are not checked, so accepting a suggestion may still be refused.
- **Provenance.** An accepted suggestion is an ordinary model label whose `confidence` is the bank
  score and whose origin is the detector's. The origin's floors cut the detector's own scores, so
  they are not applied to it: each suggestion carries `scoring` (the score's rule and `min_score`),
  which is part of its id. `accept` holds it to that `min_score`, and the label records it as
  `inference.minimum_confidence` and in its `derivation` with the rule's name. The bank revision and
  the embedding model are in the suggestion record only, not on the label. Accepting both the
  detector's own proposal and the suggestion for the same geometry writes the box twice, since the confidence is part of the id; the
  caller picks one. So does a `reviewed` acceptance of one suggestion made again under another
  `min_score`, as for a detector's proposal made again under another floor.
- **The record** (`ExampleSuggestions`) holds the aggregation name, `min_score`, the bank revision,
  the model identity, the extraction hash, the counts (candidates, each discard, embedded, below
  `min_score`, kept, positives and negatives compared) and, per suggestion, the best positive's
  occurrence, annotation and asset content hash with its similarity and the best negative
  similarity. Each suggestion's `Proposal` carries the score as `confidence`.

### Refining suggestions from corrections

`SuggestionRefinementService.refine` applies a person's explicit review decisions to a class bank
and reports what they did to the suggestions of the assets you name. It is kernel and SDK only,
like the bank and the suggestion it builds on.

- **Four decisions, nothing inferred.** `confirmed` is a positive a person confirmed, `negatives`
  an explicit negative, and `withdrawn_positives` and `withdrawn_negatives` take either back. A
  rejected suggestion is not a negative: dismissing a proposal changes nothing, and a region
  becomes a negative only when the caller names it as one. A model's output never becomes
  evidence, because the bank only takes confirmed frames, and no annotation is written, edited or
  deleted.
- **One transaction.** The decisions are applied together, withdrawals first, by
  `ExampleBankService.revise`, which is refused whole if any decision is not eligible, a limit
  would be passed, or the bank is no longer the snapshot the caller holds (`EXAMPLE_BANK_STALE`).
  Each confirmed positive is embedded first under the bank's model and region rule, reusing a
  stored vector.
- **Before and after.** The candidates are scored under the snapshot and again under the revised
  bank. Per asset the result lists each region that was `gained`, `lost` or `rescored`, with the
  scores; unchanged regions are omitted. Both scorings are deterministic, so the same bank,
  decisions and candidates give the same refinement.
- **A correction moves the other assets.** An entry on the asset being scored is held out of its
  own scoring, so a correction changes the suggestions of the assets you pass, not of the asset it
  was made on.
- **Limits.** At most `MAXIMUM_REFINEMENT_CANDIDATES` (500) candidates over all assets, each asset
  also held to the suggestion limit (`SUGGESTION_CANDIDATES_EXCEEDED`). If the second scoring is
  refused, the decisions stay applied; read the bank again.

## Over HTTP

The [API](api.md) is this service's four methods, under the job that owns the work.

```
GET    /jobs/{id}/assets/{asset_id}/annotations     → 200 AnnotationPage
POST   /jobs/{id}/annotations   [AnnotationCreate]  → 201 AnnotationPage
PATCH  /jobs/{id}/annotations   [AnnotationUpdate]  → 200 AnnotationPage
DELETE /jobs/{id}/annotations?id=&id=               → 204
```

Bulk delete takes **repeated `id` query parameters** rather than one id per request, and that is
the all-or-nothing rule showing through: three DELETEs would be three transactions, so a partial
failure would be reachable over HTTP that the SDK refuses to allow. A request body on DELETE is
legal in OpenAPI 3.1 and stripped by enough proxies to be a bad thing to require.

`schema_version` is on neither request body. The pinned version is stamped onto whatever is
sent, so a field a client could set and never observe would be a lie; it comes back on the
response. `asset_id` is likewise absent from `AnnotationUpdate`: an annotation cannot move to another
asset, and a request that sends it is refused.

**A refusal that is about one item carries `detail.index`**, the position in the array the
client sent. Nothing was written, and `LABEL_CLASS_NOT_IN_SCHEMA` on its own cannot say which
of forty boxes meant it. That index is `VisionSetError.index`, set by this service on the way
out of its per-item loop and published by the API - it is a fact about the call, so it lives in
the kernel rather than being reconstructed at the boundary.

The wire models re-spell the geometries rather than publishing the domain's, and each request
body converts through `to_domain()` inside a **parsing-time validator**. That is not decoration:
`provenance='model'` with no `model_ref`, a confidence outside [0, 1] and a zero-area box are
refused by pydantic, and a `ValidationError` raised from a route body is neither a
`VisionSetError` nor a `RequestValidationError` - without the validator it reaches the catch-all
handler and answers **500** to a plainly malformed payload.

## In the editor

`@visionset/annotator` mirrors this contract in TypeScript, and mirrors it **exactly**:
`snake_case` fields, geometry nested under its own key, points as `[x, y]` pairs. There is no
mapping layer, deliberately - a second spelling of twenty fields is free to drift, and a host
would pay the conversion whoever wrote it. What comes back from
`GET /jobs/{id}/assets/{asset_id}/annotations` is what the editor takes; what the editor emits is
what `POST`/`PATCH` accept.

The annotator cannot read the pydantic models, and it must not depend on `@visionset/ui-core` at
all: the editor's contract is "no HTTP, no fetching", and `@visionset/ui-core` is the domain UI
layer, which reaches data through a client its host supplies. Depending on it to reach a contract
would trade the annotator's independence for a type. So the contract travels as bytes, the way
`openapi.json` already does.
`tests/fixtures/wire_annotations.json` is written by `scripts/export_wire_fixtures.py` from
`AnnotationOut` itself, and two independent gates hold it in place: a pytest one keeps the file
matching the application, and a vitest one keeps the TypeScript parsing the file. The frontend CI
job installs no Python and reads only what is committed. Regenerate with:

```
uv run python scripts/export_wire_fixtures.py
```

**Two vocabularies, one union - and the editor keeps both.** `GeometryType` names nine
geometries because that is what a `LabelClass` declares (see [schemas](schemas.md)); `Geometry`
has a variant for each the kernel implements, because that is what an annotation can carry. So
`parseGeometry` tells a declared geometry apart from a typo: one the kernel declares but this
build's editor has no model for is refused in the kernel's own words (`UNSUPPORTED_GEOMETRY`), and the
remedy is to wait for a variant rather than to fix the caller. `polyline` was the example here until
#223 shipped its variant and #342 its tool, and `mask` until #1162 shipped its variant - the remedy arriving, which is exactly what the split predicted would happen.

The parser is strict about unknown keys as well as missing ones. That is not fussiness: the editor
hands back what it was given, so a key it silently dropped would be a field the kernel wrote and
the editor erased. It does **not** re-check bounds - a zero-area box and a two-point polygon are
refused above, by the models that own the rule, and a second copy would drift.

## Limits the editor keeps on purpose

These are the stable behaviour, checked end to end by
`frontend/app/cycle/annotation-conformance.spec.ts`; changing one is a product decision, not a fix.

- **Keyboard.** A class is chosen with its digit and `v` returns to select. The first shape of a
  frame needs the pointer, and a shape is moved with the pointer; there is no keyboard way to draw
  the first one or to nudge one. Copy, paste, Delete, undo, redo and a reclass from the object
  panel are all reachable from the keyboard. `←` / `→` step between frames, saving first, and
  the panel head's `‹` / `›` are focusable buttons that do the same. Tab is never trapped: it leaves
  the canvas, reaches the class rows, object controls, undo, the gallery and the stepper with a
  visible focus indicator, and comes back round.
- **Deleting a shape and excluding a frame are instant.** Neither asks for confirmation; both are
  undoable (an exclusion by Include again), which is the reason for the missing dialog. `delete` has no
  `confirm=` at the SDK either (above).
- **No annotator control removes an asset.** Membership is edited while the batch is a `draft`;
  after approval `DELETE /batches/{id}/assets` is 409 `BATCH_NOT_EDITABLE`, and the way to exclude
  a frame is the job review's Exclude (the `skip` move). Deleting a whole batch is a separate, confirmed act: `DELETE /batches/{id}`
  without `?confirm=true` is 409 `CONFIRMATION_REQUIRED`, and the browser asks first.
- **A pose is corrected joint by joint.** There is no whole-person move, scale or mirror, and no
  left/right mapping: the editor never swaps a left joint for a right one. Masks are painted and
  erased, not reshaped: there is no merge, split or polygon-region control (see
  [the tool strip](ui/annotator.md#the-tool-strip)).

## Keys are bound in one place, and the table is data

v1 delivered its whole keyboard with one line - `document.addEventListener("keydown", onKey)` -
over a 210-line `if`/`else` chain, and its polygon confirm button talked to that chain by calling
`document.dispatchEvent(new KeyboardEvent("keydown", …))`. `frontend/annotator/src/core/input/`
replaces both. A chord resolves to an **action**, which is plain data; `runAction` is the only
thing that turns one into a store call.

| chord | action | lineage |
| --- | --- | --- |
| `escape` | cancel whatever is in flight | v1 |
| `enter` | commit whatever is in flight (closes a polygon at ≥3 points); nothing when nothing is | v1 |
| `delete` | delete the selected annotations | v1 |
| `backspace` | take back the last polygon point (while drawing; silent otherwise) | **#129** - v1 spelled it as a right-click |
| `mod+z` | undo | **new** - v1 has no undo at all |
| `mod+shift+z` | redo | **new** |
| `mod+a` | select all | **new** |
| `mod+c` | copy the selection to the annotator's clipboard | v1 |
| `mod+v` | paste it onto this frame, offset and selected | v1 |
| `mod+0` | ask the host to zoom to 100% | v1 |
| `?` | ask the host for the shortcut sheet | v1 |
| `h` | turn the hand on or off - with it on, any drag pans | **#576** |
| `v` | select mode - no active class | v1 |
| `1`-`9` | the schema's first nine classes, in authored order | **new** |
| `c` | focus the class filter | **new** |
| `mod+s` | save now | **new** |
| `arrowleft` / `arrowright` | ask the host for the previous / following frame (saving first) | **new** - replaced `x`, the editor's Skip |
| `r` | ask the host for the job's review | **new** |
| `t` | ask the host for the frame's tags | **new** |
| `i` | ask the host to open or close the frame's information | **new** |
| `s` | toggle Suggest, where the host has a model connection | **new** |
| `[` / `]` | coarser or finer suggestion, while one is showing; otherwise the brush's size, while the brush is in hand | **new** |
| `e` | toggle the brush between paint and erase, while the brush is in hand | **#1505** |
| `n` | the brush's next stroke starts a new mask; with the keypoints tool, the next press starts a new person | **#1505**, **#1508** |
| `.` / `,` | select the next / previous joint of the selected pose, in the skeleton's order | **#1508** |
| `u` | ask the host for the next unsettled frame, within the gallery's filters (saving first; bulk-confirmed frames are settled and never reached); while poses hold the keyboard, skip the joint being placed or mark the selected joint unlabeled, and with no joint to skip, the same review step | **#1514**, **#1508** |
| `l` | ask the host for the next frame whose model score is below the review threshold (saving first) | **#1514** |
| `o` | switch the selected joint between visible and occluded | **#1508** |
| `arrowleft` / `arrowright` / `arrowup` / `arrowdown` | while a joint is selected, nudge it one image pixel; with `shift`, ten | **#1508** |
| `b` / `f` | while the frame sits in a sequence with tracks (`TRACK_BINDINGS`, a host override): save and go to the followed track's previous / next frame | **#1515** |
| `shift+b` / `shift+f` | the same, to the previous / next frame the followed track misses | **#1515** |
| `shift+m` / `m` | follow the previous / next track of the sequence | **#1515** |

While the brush is in hand or a mask is selected, `MASK_BINDINGS` overrides `mod+z`,
`mod+shift+z` and `delete` so they act on the mask document's own history and selection, not the
scene's. While the keypoints tool is in hand, or a pose is selected under the select tool, `POSE_BINDINGS` does the same
for the pose document and also binds `.`, `,`, `u`, `o`, `n`, `enter` (finish the person being
placed) and `escape` (stop placing, or let go of the selected person), both only while there is
something to finish or let go of and no suggestion is open; the arrows nudge a selected
joint instead of stepping frames.

The three-part fold - defaults, then `classHotkeys(schema)`, then a host's overrides - is
**`defaultRegistry(schema, overrides)`**, exported so the adapter that resolves a keystroke and
the product's shortcut sheet read the same map (#189). A sheet that spelled the fold itself would
be free to drift, which is what v1's hand-written `HelpModal.tsx` did by construction.

`mod` is ctrl **or** meta, folded once, so one table serves both platforms. A class hotkey on a
`classification_tag` class toggles the tag rather than making the class active - pressing it twice
undoes it. Before turning a tag *on*, `runAction` asks the host's `InputHost.admitTag`; a refusal
changes nothing, and the rule and its sentence stay the host's (the editor's single-label review
uses it). Turning a tag off is never asked. On any other class it it sets the active class, emitting a tool change only when the
*derived tool* actually moved. A digit naming a class the schema no longer declares refuses and
does nothing, which is the same posture `tagCommand` takes: a binding outlives the class it names,
and losing a keystroke is better than losing the session.

Not bound, each for a reason: `b`/`p`/`k` (v1's tool keys; `l` now steps the review queue),
because the tool is derived from the class here, so a tool key *is* a class key; and the lane-attribute hotkeys, because attributes belong to a panel.
**`Space` is not here either**, and that one is structural rather than a choice: it is the hand's
transient spelling, held rather than pressed, and a `Keystroke` has no shape for a release. A row
here could turn the hand on and never off again. It is an adapter substitution instead, the class
`enter` and `escape` already belong to.

### Copy and paste, and where a clipboard lives

`mod+c`/`mod+v` were the fourth entry on that list until #123 settled the four questions that
had to be answered before they could be claimed. All four live in
`core/interaction/clipboard.ts`.

**A clipboard is not the store's.** There is one `AnnotatorStore` per open asset - the annotation
page makes that structural, remounting its workspace per frame so `mod+z` cannot walk into the
previous picture's edits - so a clipboard inside one would die on every navigation. It is a
session object instead: an interface and a five-line holder in `core/`, held by whoever outlives
the asset. The annotation page holds one per **job**, which is what makes *copy the car on frame
12, paste it on frame 13* work. `AnnotatorCanvas` makes its own when a host supplies none, so
in-frame duplication needs no wiring at all.

**It is never the system clipboard.** `navigator.clipboard` is a DOM global `core/` may not name,
is asynchronous where a keystroke is not, and is permission-gated - but the deciding reason is
smaller: what is copied is a geometry in *this asset's* pixel frame, meaningless to any other
application and silently wrong if pasted into one.

**A paste re-mints.** Fresh id per annotation, `asset_id` and `schema_version` read off the
document being pasted *into*, `provenance: "human"` whatever the source was, and `job_id` /
`model_ref` / `confidence` left null - the fields a service stamps. It is deliberately not
`draftAnnotation`: that seeds the class's declared *defaults*, which is right for a shape somebody
just drew and wrong for a copy, whose point is that it carries what the original carried.

**The offset is 20 screen pixels**, v1's number, divided by the zoom in `tolerance.ts` - the one
module in `core/` allowed to name one. A fixed asset-pixel offset would be invisible at a fitted
zoom on a large frame and throw the copy half a pane away at 8×; "visibly distinct and grabbable"
is a fact about a screen. Pasting onto a **smaller** frame clamps the way a drag into the edge
does: the shape shifts as far as it can, keeps its size, and one wider than the frame pins at 0
rather than deforming.

**A second paste steps further out.** The rule is stated in terms of the document rather than a
counter - offset by one delta; if that lands on an annotation this document already carries with
the same class and the same geometry, offset again - so an undo frees the slot it took and a
paste onto a fresh frame starts at one delta. Against the asset's edge the search runs out of
room and copies do stack there.

**Pasting a tag the asset already carries does nothing**, the way `tagCommand` makes a second tag
unrepresentable rather than refusing one. The kernel refuses a duplicate outright now
(`DUPLICATE_CLASSIFICATION_TAG`), which makes the local rule matter more: without it a paste would
look like it worked and the whole save would refuse later, blaming an index.

Copy is a **read** and runs in read-only mode - carrying a box out of a batch that can no longer
be edited is how a correction starts. Paste is a write and is refused there by the engine itself.
Inside a text field both chords are the browser's, because the adapter checks `isTextEntry` before
it runs anything.

**Remapping is a fold.** `registryOf([...DEFAULT_BINDINGS, ...classHotkeys(schema), ...overrides])`
 - last wins, and an override with a `null` action unbinds a chord. Nothing throws on a duplicate,
because the fold *is* the remap.

**Nothing here is scoped by a global listener, and it could not be.** `src/core/` cannot name
`document`, so an adapter attaches `onKeyDown` to the annotator's own focusable root; scoping is
subtree bubbling, with no listener lifecycle at all. Two booleans do different jobs and should not
be merged: `resolve(...) !== null` answers *is this keystroke ours*, which is what decides
`preventDefault`, and `runAction(...).changed` answers *did it do anything*. The rest of what an
adapter owes - the text-entry guard, Escape surviving it, IME filtering, the `code`-for-digits
seam on layouts where the digit row is shifted - is listed in `core/input/index.ts`.

## The React adapter, and what "embeddable" means

`<AnnotatorCanvas>` is the first renderer over the headless engine, and the whole of the React
that exists in `@visionset/annotator`. It takes a store, a picture and an active class, and it
gives back callbacks:

```tsx
const store = useAnnotatorStore({ asset, schema, annotations });   // what the API returned
<AnnotatorCanvas
  store={store}
  imageSrc={url}
  activeClass={activeClass}
  onActivateClass={setActiveClass}
  onAnnotationsChange={(document) => …}
/>
```

**No HTTP, no routing, no fetching, and no chrome.** The class palette, the undo buttons, the tag
panel and the shortcut sheet in `frontend/app/src/demo/` are all *outside* the package. That is
what makes the canvas embeddable rather than a small application: a product restyles its own
palette and never forks the annotator to do it.

The **store is a prop**, not something the canvas builds, so a host's controls read exactly the
state the canvas draws. There is deliberately no `asset` or `schema` prop either - an
`AnnotationDocument` already carries both, and a second copy is a second spelling free to drift.
What the document does not carry is the pixels, which is precisely what `imageSrc` is for.

**The image is laid out at the descriptor's width and height, never at its own `naturalWidth`.**
That is [`get_asset_image`](mcp.md)'s finding one layer out: the descriptor is the frame the
coordinates live in, and a picture whose natural size disagrees is a preview. Hand one in and
every annotation is individually plausible and uniformly wrong.

### Who owns the transform

The adapter, entirely. `geometry/tolerance.ts` is the only module inside `src/core/` allowed to
name a zoom, so the screen↔image transform lives in `adapters/viewport.ts` - pure arithmetic, no
DOM, no React, and therefore unit-tested without a browser:

```
screenToImage(v, x, y) = [ (x - v.panX) / v.zoom, (y - v.panY) / v.zoom ]
```

The `<svg>` is laid out at the asset's native size inside one wrapper carrying
`translate(pan) scale(zoom)`, so **an SVG user unit is an asset pixel** and nothing in the paint
path converts anything. The corollary is the trap: a 2-pixel stroke written as `2` is two *asset*
pixels - a hair at 8× and a slab at 10% - so every thickness, radius and font size goes through
`screenPx(px, zoom)`. It is #41's tolerance finding pointed at drawing instead of at hit-testing.

`mod+0` refits, and it is intercepted by the adapter rather than forwarded, because the zoom is
the adapter's - it is the one row of the `InputHost` port that is not a pass-through.

### One input model, and most of it is a wheel branch two lines long

A pan used to have exactly one spelling, a middle- or secondary-button drag. A trackpad has no
second button, a pen has none, and a finger has none - so on a laptop there was no gesture that
moved the picture at all, while the gesture people actually make, a two-finger scroll, zoomed.

The whole of that fix is which side of one branch a wheel event falls on:

| The event | What it means |
| --- | --- |
| `ctrlKey` or `metaKey` held | zoom, anchored at the cursor |
| bare, and shaped like a wheel notch | zoom, anchored at the cursor |
| bare, anything else | pan, both axes |

The first row serves four devices, because **`ctrlKey` on a wheel event is how a browser reports a
trackpad pinch** - on macOS and on a Windows precision touchpad alike, with no gesture API
involved - and `Ctrl`/`Cmd`+wheel is the convention for zooming with a mouse. The two arrive
identically, so they are answered identically.

**A bare event is answered by device, and that is the second question.** The two devices want
opposite things from the same event: a two-finger scroll is how anybody moves around a canvas, and
a wheel notch is how anybody zooms. #576 gave the whole event to the trackpad - which is what made
a trackpad workable rather than a nicety on top, and which took the mouse's zoom away with it. The
device test gives the notch back and leaves the scroll alone.

`isMouseWheel` is that test, and it is the only heuristic in the navigation model, because **no
browser says which device sent a wheel event**. It reads three signals and none of them is
`deltaY`, which the operating system accelerates and which overlaps completely between the two:

- a `deltaMode` other than pixels is a discrete wheel, and nothing else reports lines or pages -
  this is Firefox's mouse;
- anything sideways is a scroll, because a wheel has one axis;
- otherwise a whole number of `wheelDelta` notches. Chrome quantises a discrete wheel to units of
  120 however much it accelerated `deltaY`, and computes a precise device's as `-3 * deltaY`,
  which lands on a multiple of 120 only when the scroll happened to travel an exact multiple of
  40 pixels.

**Every uncertain case answers "trackpad".** A trackpad that zooms when it was asked to scroll is
the failure #576 fixed, while a mouse this declines - a Magic Mouse reports as a precise device -
still zooms with the modifier, with the widget's `-`/`+`, and with `mod+0` to refit. The cost of
being wrong is one stray notch inside a hard flick, never a device with no gesture at all.

### The class of device no single event can name, and how the tie is broken

There is one whole class it declines permanently rather than at the margin, and the cost there is
not a stray notch: it is a mouse with no zoom. A **high-resolution wheel** - every Logitech MX
Master, Microsoft's wheels, and a growing share of everything else - reports a *fraction* of a
detent per event instead of a whole one. No multiple of 120 ever arrives, so the third signal has
no case that ever fires, and the wheel pans forever.

The tempting fix is a fourth signal on the event, and there is no such signal. Linux's own
specification for the axis these devices report on declines to bound the fraction - *"the API does
not specify the smallest fraction a wheel supports"* - and an accumulated value need not align
with a multiple of 120 either. A trackpad reports fractions of the same size, over the same axis,
in the same `deltaMode`. **At the level a single wheel event describes them, the two are the same
event.**

So the model stops interrogating the event and asks which device is on the desk. **It assumes a
mouse and makes the trackpad prove itself**, on the one thing no wheel can fake: **travel on both
axes at once**. `isPreciseDevice` is that evidence, and the "at once" is the whole rule. A vertical
wheel reports `deltaX === 0` always; a horizontal one - a tilt wheel, or the thumb wheel every MX
Master carries as `REL_HWHEEL` - reports `deltaY === 0` always. Each is one axis at a time, because
each is one physical wheel. Two fingers are not, and a drifting gesture puts a component on both
axes in the same event. Reading `deltaX` alone would condemn a mouse for a nudge of its own thumb
wheel, and take its zoom away for good.

Asked of one event the evidence is weak - a trackpad's individual event may well be dead vertical -
but it only ever points one way, so seeing it once is conclusive and never seeing it is what a
mouse looks like.

**The burden of proof sits this way round because the two mistakes are not the same size.** Guess
"mouse" wrongly and a trackpad zooms for the one gesture it takes to drift, after which it is
right forever. Guess "trackpad" wrongly and a mouse *never zooms at all*, because a wheel emits no
evidence that could ever overturn the guess - that is the defect being fixed here, and it is
unbounded. A recoverable error beats an unrecoverable one, so the recoverable one is taken.

The sighting is written down rather than re-derived: the canvas reports it through
`onPreciseDevice`, and the host stores it at `visionset.prefs.annotator.precise-device` - this
browser, not the workspace, because it describes the hardware on the desk. A trackpad therefore
spends at most one gesture zooming, once, ever.

`isMouseWheel` is asked **first** and outranks the sighting, which is what serves a laptop carrying
both: once its trackpad has been seen, an external mouse reporting whole notches still zooms. A
*high-resolution* mouse beside a trackpad is the one arrangement nothing here separates, because
that is precisely the case where the two devices send the same event.

There is deliberately **no setting**. An earlier draft of this carried one - a three-way control on
the zoom widget - and it was surface for a case the inference already covers: it existed only while
the default was wrong.

What `ctrlKey` can no longer do is tell a pinch from a mouse wheel, since it is now set by both.
`wheelZoomFactor` tells them apart by **magnitude** instead: a notch is a large quantised value -
120 pixels, three lines, one page - and a pinch is a stream of small continuous ones, so a
threshold at 40 sits in a gap rather than in a distribution. Being wrong about it costs a gesture
that zooms too briskly, never a wrong answer. The softness on the wheel side was derived rather
than picked - `120 / ln(1.25)` is about 538 - but it holds that identity only where a detent is
also 120 *pixels* wide, which is true of a low-resolution wheel on some systems and of nothing
else. **A bare wheel is counted in detents instead**, because `wheelDeltaY` carries the one
device-independent unit there is: 120 is one detent, by the convention every wheel driver is built
to, and a high-resolution wheel reports a fraction of 120 for a fraction of a detent.
`detentZoomFactor` raises `ZOOM_STEP` to that fraction, so one detent is one press of the `+`
button on every device - a high-resolution wheel reporting 53 pixels per detent, and macOS
accelerating `deltaY` so the same detent is worth a different number of pixels depending on how
fast it was turned. The acceleration lands on `deltaY` and never on the tick count, which is what
makes the count immune to it. `ZOOM_STEP` is the annotator's and the host imports it for its `+`
and `-`, so the identity is one constant rather than a claim in a comment. The pixel path remains
for a pinch, which has no detents to count, and for a browser reporting no `wheelDelta` for them
to be in.

**The split is asked only where the question is real.** It exists because a held `ctrl`/`cmd`
makes a pinch and a wheel arrive identically, and size is then all that is left. A *bare* event is
never in that position - it reaches a zoom at all only once the device has been judged a mouse -
so `wheelZoomFactor` takes `mayBePinch` and the bare path passes `false`. Putting a bare event
through the split anyway was a measured defect rather than a tidiness one: a high-resolution wheel
sends 6-13 pixel fractions of a detent, every one lands under the 40px threshold, and the whole
gesture is zoomed on the pinch curve. Measured in a browser at a softness of **103** where 538 was
intended - **5.4x** the designed rate, which is what it felt like.

The rest of the model is more spellings of the same two verbs.

- **`Space` held** is the hand for as long as it is down. It cannot be a registry row - a
  keystroke is a press and this is a hold - so it is an adapter substitution, and it is cleared on
  blur as well as on keyup, because its release lands in whatever took the focus and never here.
- **The hand tool**, `h`, is the persistent one. Not a fifth `Tool`: `tool.ts` derives the tool
  from the active class and stores nothing, so the mode is the host's and arrives as `panTool`,
  which is the arrangement the suggest tool already established. **While it is on, the canvas
  offers nothing else**: `pointing` is `hover` with the hand spent on it, and both readers of a
  hover - the affordance and the drawing guides - go through it, so no grip lights up and no
  crosshair is drawn. That is not tidiness. `handlePointerDown` answers the next press with a pan
  before the machine or the suggest branch hears it, so a lit grip and a crosshair are offers
  that press cannot keep. Applying the mode to the *cursor* alone, which is where it started,
  made it a cursor rather than a mode - and left two render sites to remember it at, which is two
  more than a mode should have.
- **Two touch pointers** are a gesture whatever tool is armed. `pinchBetween` answers a scale
  about a travelling centroid - one gesture and not two, because a pinch that also drifts is one
  thing and answering it as a zoom followed by a pan makes the picture jump between them. The
  gesture outlives its two contacts and is cleared when the **last** finger lifts, which is what
  stops the survivor of every pinch from being promoted into a drag nobody asked for.

**The non-primary pan is untouched and still unconditional**, for the reason argued below: a
conditional pan is unpredictable, and on macOS ctrl-click *is* a secondary press. The hand is a
second branch beside it, taken on a primary press, and it sits **before** the read-only select -
somebody navigating a batch they may not edit is who most needs to pan.

All of the arithmetic is in `adapters/viewport.ts` beside the transform, so it is unit-tested
without a browser: `normalizedWheel` folds `deltaMode`, `wheelZoomFactor` carries the softness
split, `isMouseWheel` answers the device, `pinchBetween` answers the two-finger case, and
`zoomAbout` and `panBy` were already there. `AnnotatorCanvas` holds only the branches. What no unit
test can reach - that a browser really delivers these events - is `e2e/touch.spec.ts` and the wheel
scenarios, which drive Chromium's own input rather than constructing events.

That division is load-bearing for the device test in particular, because a browser suite can only
reach half of it: **CDP's synthetic wheel reports `wheelDeltaY` as ±120 whatever `deltaY` says** -
measured, 7 and 12 and 40 all arrive as -120 - so Playwright can spell a mouse notch and a sideways
scroll, and has no spelling at all for a trackpad's vertical one. The unit tests are what cover the
rest, and `demo.spec.ts` says so where a reader would otherwise go looking.

### Dragging repaints one layer

`AnnotatorStore.stage` leaves the committed document untouched and moves only the preview, which
is what lets the committed annotation layer sit still through a whole gesture: it is `memo`'d on
`(document, selection, skipId, hotId, zoom)`, and none of those move while the pointer does.
`skipId` is a `string | null` and `hotId` is a `string` for that reason - a freshly allocated
`Set`, or the `Affordance.hot` target object, would be a new prop on every pointer-move and would
defeat the bail-out before `memo` was consulted.

Measured on the demo page with twelve boxes, dragging one across thirty pointer-moves: **1 DOM
mutation in the committed layer and 601 in the transient layer**, plus one more in the committed
layer on release. The committed layer mutates twice per gesture - once when the dragged shape
leaves it, once when it comes back - and not at all in between.

React Compiler is installed nowhere in this repository, and the annotator ships as `tsc` output
that a compiler pass in a consuming app could never reach, so those `memo`/`useMemo` calls are
load-bearing rather than decoration.

### Nothing drawn is a hit target, and that is not a style choice

`resolveTarget` is the only hit test, and nothing between the input surface and the pixels can be
pressed. Without that rule the entire keyboard silently stops working after a polygon is closed by
clicking its first vertex - the shape is the press's hit target, React 19 flushes discrete events
synchronously so the commit removes it *during* the event, and the browser's own focus fixup for
the `mousedown` then resolves a detached node, finds nothing, and moves focus to `<body>`. No
error is reported anywhere.

v1 could not have had this fix: its shapes carried the pointer handlers, so they had to be hit
targets. A headless hit test is what makes an inert render layer possible in the first place.

### The input surface is the pane, not the picture

The pointer handlers used to sit on the `<svg>`, which is laid out at `asset.width ×
asset.height` — so the `<svg>` *was* the image rectangle and the hit-testable region was exactly
the asset. Everything around the picture was dead (#186): a grip on the boundary could not be
grabbed, a shape could not be selected by the part of it that overhangs, and a press on the
surround did not clear the selection the way a press on empty canvas does.

That was never a geometry problem. `screenToImage` has no clamp, `resolveTarget` works at negative
coordinates, and the conversion already read the **pane's** rect - so moving the handlers up one
element changed no arithmetic at all. The pane also spans the whole viewport and is a `<div>` no
commit detaches, which makes it a strictly safer host for the focus rule than the `<svg>` was.

The `<svg>`'s *geometry* is deliberately unchanged: `e2e/_frame.ts` reads its `boundingBox()` as
the asset rect on screen, folding in the zoom, the pan, the pane rect and the body margin in one
measurement, and every scenario in the suite converts coordinates through it.

**Which declaration keeps a shape from being a hit target was measured, and it is not the obvious
one.** `pointer-events` is inherited, so the topmost inert element under the pane decides for
everything below - the **transform wrapper**. Against `e2e/surround.spec.ts`: removing the
wrapper's `none` fails the scenario; removing the `<svg>`'s alone changes nothing; removing
`AnnotationLayer`'s changes nothing either, although that same removal reproduced the focus bug
back when the `<svg>` was the live surface. The redundant declarations stay as defence in depth,
but only one of them is load-bearing today.

### Running the demo

```
pnpm --filter @visionset/annotator build && pnpm --filter @visionset/app dev
```

The annotator builds first, deliberately: the app resolves `@visionset/annotator` through its
`dist/`, so an unbuilt change is simply invisible in the browser rather than a compile error.
The sample image is an SVG `data:` URI generated in code - fixture media is never committed here,
and its rulers are what make a wrong transform visible by eye.

## The behavioural contract

Two suites, and the division is not by speed.

**`pnpm --filter @visionset/annotator test`** — over nine hundred vitest cases across
thirty-odd files, and they need no DOM because the engine cannot have one. The suite
itself runs in **well under a second**, which is a property of the boundary rather than
of the number of tests: there is no jsdom to build, no setup file, no vitest config at
all. The things that would end that are adding a browser environment, adding jsdom, or
adding a setup file — not adding more tests. If the budget ever needs raising, say which
of the three bought it.

**`pnpm --filter @visionset/app e2e`** — a couple of hundred Playwright scenarios in one
chromium, over the demo page and over the product against a stubbed API. They exist for
the half a unit test structurally cannot reach: whether a browser delivers a real press
to an element that still holds focus, and how a layout behaves when jsdom reports every
element as 0×0. `perf.spec.ts` is the handful that counts work rather than asserting
behaviour — see [The performance benchmark](#the-performance-benchmark).

### What the port kept, and what it could not

v1 shipped four annotation specs, 825 lines. They are not transcribed, because more
than half of them describe things this build does not do.

| v1 spec | LOC | Disposition |
| --- | --- | --- |
| `polygon-tool.spec.ts` | 233 | **Ported**, all seven scenarios - one of them inverted, see below |
| `annotation-redesign.spec.ts` | 129 | **One of six ported.** The other five are v1's routing and chrome - a batch list, an `Annotate` link, a sidebar, an image picker, a back button. The demo has no router and no backend; those describe a product surface M5 builds, not a behaviour that moved |
| `polyline-tool.spec.ts` | 257 | **Ported by #342**, as `e2e/polyline.spec.ts`. It was out of scope at #48 because `polyline` had no `Geometry` variant, and out of scope again after #223 for a narrower reason - it drives a *drawing tool*, and there was none. #342 shipped the tool. Six of its seven scenarios port; the seventh asserts a floating point-count bar this product does not have, and the point count lives on the Annotations panel |
| `lane-export.spec.ts` | 206 | **Superseded rather than ported.** #223 landed the lane formats as `visionset.formats` plugins, and they are tested where the other exporters are: `tests/formats/test_lanes.py` ports v1's 53 unit tests, and `test_report_agreement.py` checks each one's report against the bytes it wrote. v1's spec drove per-item HTTP export endpoints that have no counterpart here |

The demo's **sixth** class, `pose`, is that state made visible - it is declared `keypoints`,
`toolFor` answers `select` for it, and a scenario asserts that activating it draws nothing. The kernel and the
annotator have since gained the geometry and its tool; the demo class stays because the showcase canvas is given no pose layer.
`centerline` held the role twice and lost it twice: #223 made it a carryable geometry with
no drawing tool, and #342 gave it the tool. The role moved to a class genuinely still in
that position rather than being deleted along with the case, because a schema really can be
in it and the demo exists to show the states.

### The one place the port asserts the opposite of v1

v1: *clicking a vertex and pressing Delete removes that vertex, and since 3 − 1 = 2 is
below the minimum, the whole triangle goes.* #44 answered the same question the other
way - `removePolygonVertex` returns `null` at `MIN_POLYGON_POINTS`, `deleteVertex` does
nothing, and the polygon survives. Destroying a shape somebody placed three clicks into
because they aimed at a vertex is a punishment for a typo, and `Delete` on the selection
is one key away. Two scenarios hold it: the refusal on a triangle, and the removal on a
quadrilateral - because a refusal with no working sibling is indistinguishable from a
dead code path.

### Two engine behaviours have no adapter path, and #129 settled what to do

Found by writing the port. `AnnotatorCanvas.handlePointerDown` answers **every**
non-primary press with a pan and returns before the machine is told, which is the
adapter honouring `state.ts`'s contract that a pan forwards nothing. Two
interaction-table rows are therefore unreachable by that gesture in a browser.

**The pan stays.** The alternative - forward the press and pan only when the machine
did not consume it - loses twice. A conditional pan is unpredictable: right-drag
would pan on empty canvas and not over a vertex, so whether the gesture works
depends on where the vertices happen to be. And on macOS **ctrl-click *is* a
secondary press**, so routing it would make one ctrl-click raise both spellings of
the vertex delete - v1's own bug, which #44 closed deliberately and
`machine.test.ts` still guards.

#576 did not weaken this. The hand is a *second* branch beside the unconditional one,
taken on a primary press while the mode is on, so both of them forward nothing and
neither is conditional on what the machine would have done. What it changes is only
that a press can now be swallowed for a reason the person chose - which is the
difference between a gesture that works everywhere and one that works where the
vertices are not.

What each capability costs then differs:

- The vertex delete costs **nothing**. The toggle modifier reaches the same call;
  only v1's gesture is gone.
- The polygon take-back had **no other spelling at all**, and `mod+z` cannot serve
  because a pending polygon is not in the command log. So it got one: **`Backspace`**
  now raises a `take-back-point` intent, which only `drawing-polygon` answers.

That freed a chord rather than inventing one: `delete` and `backspace` used to mean
the same thing, and the split is the conventional one - `Delete` removes a *thing*,
`Backspace` takes back the *last thing you did*. It costs a synonym and takes away
no capability. `adapter-gaps.spec.ts` still pins the pan; `keyboard.spec.ts` holds
the split and the take-back.

### The two render layers guarded different halves - until the surface moved

#47 fixed a bug where closing a polygon on its first vertex moved focus to `<body>` and
silently killed every shortcut, and put `pointer-events: none` on both `<g>` layers.
Measured while writing this suite: they were not redundant. Restoring the attribute on
`TransientLayer` alone reproduced the original bug exactly and failed **one** scenario -
the vertex pressed belongs to the polygon still being drawn. Restoring it on
`AnnotationLayer` alone left that one green and failed **five** others, every one of
which presses on a committed shape.

**#186 removed the precondition rather than the finding.** With the input surface moved
off the `<svg>` and the transform wrapper inert, `pointer-events` inheritance covers the
whole subtree, and neither restoration reproduces anything - re-measured against the
whole suite, each leaves **90 of 90** green. The finding above is not falsified; it
described a layout that no longer exists. The layers keep their attributes because they
are what would still hold if the wrapper's were removed, but the scenario that fails
when the guard goes is `surround.spec.ts`'s, and what it names is the wrapper.

### No scenario waits on a clock

v1's specs are built on `waitForTimeout` between gestures, because nothing on its page
exposed a settled state. This demo publishes `counts` and `wire`, and React 19 flushes
discrete events synchronously, so every assertion is web-first or an `expect.poll`.
`tests/scripts/e2e_discipline.test.mjs` holds it, over `e2e/` **and** `bench/`. When a
sleep looks necessary, the demo has stopped exposing the state the scenario needs, and
the fix is a `data-testid`.

### Running it

```
pnpm --filter @visionset/app e2e
```

The config starts its own server - on **5273** in the main checkout and in CI, and on a
port derived from the worktree's own path in a linked worktree, so two of them can run
this suite at once (#346; `frontend/app/e2e-ports.ts` argues the derivation, and every
run prints the number it resolved). Never vite's 5173, which the first run of this suite
found already held by an unrelated stack, and drove for twelve scenarios before failing.
It builds the annotator first, deliberately: the app resolves
`@visionset/annotator` through `dist/`, so an unbuilt engine is invisible rather than a
compile error. `reuseExistingServer` skips that rebuild locally - if the demo behaves
like an older build, kill the dev server you already had open.

## The performance benchmark

M4's exit criterion ends "at 60fps with 200+ annotations", and until #49 nothing had
measured it. The answer is **yes, with roughly ten times the headroom for a drag** - and
one gesture, the zoom, that is O(annotations) by construction and is where the ceiling
will appear first.

### The scene

`?scene=bench` on the demo page. `src/demo/benchScene.ts` builds **200 bboxes and 20
polygons of 32 vertices - 220 annotations and 640 vertices - on a 3840x2160 asset**,
every coordinate from one seeded PRNG so the scene is identical on every machine. The
picture is a raster generated in a `<canvas>` at load and handed over as a blob URL: no
fixture media is committed here any more than in `tests/fixtures/media.py`, and a bitmap
is what a compositor actually has to re-rasterize when the stage zooms, which a vector
image understates.

The page is `BenchmarkHost`, not `AnnotatorDemo`, and the difference is one panel: the
demo's `<pre data-testid="wire">` runs `JSON.stringify` over every annotation on every
snapshot change, and a drag invalidates the snapshot on every pointer-move. That is the
host's debug surface, not the engine - so it is left out, and then *priced*, by a row
that puts it back (`?scene=bench&chrome=wire`).

### Two instruments, and neither replaces the other

| | asserted | runs | sees |
| --- | --- | --- | --- |
| `e2e/perf.spec.ts` | yes | every pull request | **DOM writes per gesture** - deterministic, hardware independent |
| `bench/annotator.bench.ts` | a loose floor only | `pnpm --filter @visionset/app bench`, and a manual CI dispatch | **frame times** - the 60fps claim, and how much headroom is left |

The split is #48's precedent - a wall-clock assertion on a shared runner fails for
reasons nobody chose - and the boundary between them was measured rather than assumed.
Three regressions were introduced deliberately and the drag scenario run against each:

| broken on purpose | the drag scenario | caught |
| --- | --- | --- |
| `memo(AnnotationLayer, () => false)` | 3 records, unchanged | no |
| `committed={snapshot.rendered}` | 3 records, unchanged | no |
| `skipId={null}` | 2 records | yes |
| the last two together | **80** records across the moves | yes |

The first two cost a re-render of 220 shapes on every pointer-move and write *nothing*,
because `paintDocument`'s output is unchanged and React's diff finds no work to do. So
the counter cannot see a wasted render, and does not claim to: its guarantee is that the
committed layer's **output** is constant through a gesture, which is the regression that
costs frames. The price of a render that changes nothing is a question for the clock.
The third is caught by the count going *down* - with nothing skipped the preview never
takes the shape over, so the removal never happens - which is why the total is asserted
with equality rather than as a ceiling.

### What is asserted every pull request

| claim | number |
| --- | --- |
| the committed layer is one `<g>` per annotation | 220 groups, 440 elements: 200 `rect`, 20 `polygon`, no `text` — names are tags, in their own HTML layer |
| a drag's moves cost the committed layer nothing | **0** mutations across the moves, at 4 moves and at 60 |
| ...and the whole gesture is a constant | **3** records: removal, re-insertion, hover fill |
| a pan touches neither render layer | **0** and **0**; one style write per move on the stage `<div>` |
| one wheel notch touches no annotation | **0** records, and **4** on the stage |
| drawing a box reaches the committed layer once | **1** |

That wheel row read **880** - four attributes on each of 220 shapes - until #131. Every
stroke width, label size and label lift went through `screenPx(…, zoom)`, so that a
2-pixel stroke is two *screen* pixels at every zoom (#41's tolerance finding, pointed at
rendering); `zoom` was therefore an input to every shape, `AnnotationLayer`'s `memo`
correctly failed to bail out, and the whole document was rewritten on every notch.

Those sizes are now CSS custom properties published once by the stage
(`stageScreenSizes` in `Shapes.tsx`), which inherit, so the per-shape attributes no longer
mention the zoom and a notch costs four style writes on one element instead of `4 × n`: the
transform, the two stroke widths and `--vs-tag-scale`, which draws every shape's tag at
screen size from an asset-pixel anchor. The tags' *layout* does depend on the zoom, so it is
run at the zoom rounded down to a step of √2 (`layoutZoom` in `tagLayout.ts`): a notch
inside a step writes nothing to the tags, and a step crossed rewrites only the tags whose
placement changed — 17–33 records on the bench scene past 1×, 740–810 at the crowded
first steps out of the fit. Pan and drag are O(1) in the document.

**`vector-effect="non-scaling-stroke"`, which #131 proposed, does nothing here**, and that
was measured rather than reasoned about. It compensates for transforms up to the *SVG
viewport*, while this stage scales an HTML **ancestor** of the `<svg>` with a CSS
transform. Two identical rects, one carrying the attribute and one not, paint the same
width at every zoom - 2.05px at zoom 1, 4.05 at 2, 8.05 at 4.

### The 880 was real, and it was not what cost the frames

This is the part worth reading twice, because the obvious inference from the table above
is wrong. Removing all 880 writes **did not move a single frame time**: the zoom still
breaks between 4x and 10x, at the same p95 and the same stall count.

Three measurements, each removing one candidate:

| removed | zoom p95 @ 10x | stalls |
| --- | --- | --- |
| nothing (the shipped build) | 83.3 | 68 |
| the React re-render (`memo` given a comparator that ignores `zoom`) | 83.3 | 74 |
| the 4K image (`display: none` on the `<img>`) | 83.3 | 72 |
| all 220 shapes (`display: none` on the committed layer) | 66.7 | 65 |
| - the same gesture on the small demo scene | **16.8** | **1** |

So neither the DOM writes, nor React's render of 220 components, nor the 4K image is the
cost; and hiding every shape recovers only about a fifth of it while still missing the
budget fourfold. What is left is the browser's own raster and compositing of a scaled
stage, which is not work this codebase does and not work `vector-effect` or an unscaled
grip layer would have avoided either.

The document-size dependence is real - the small scene zooms perfectly at the same
throttle - but it is a raster cost, not a React one. #131's diagnosis named the writes;
the writes are gone and the ceiling has not moved.

### The ceiling is raster, so it is a limit rather than a bug (#228)

That is where the measuring stopped and a decision was taken: **infinite zoom serves
nothing, so the zoom is capped**. The three parts of it are in
`adapters/viewport.ts`, and each answers a different half of "what does a person meet
at the bottom of the range".

| | | |
| --- | --- | --- |
| `MAX_ZOOM` | **8** | one asset pixel as an eight-pixel block |
| `PIXELATED_ABOVE_ZOOM` | **4** | past this the image layer renders `image-rendering: pixelated` |
| `atZoomCeiling` / `atZoomFloor` | - | so a host's controls can be disabled *with the reason* |

**8x is the depth past which the picture has nothing left to show.** An asset pixel is
already an eight-pixel block there; magnifying further produces larger blocks of the same
data, and no render architecture changes that - it is the image's own sampling grid. That
the browser's raster is also struggling by then is a second reason for the same number,
not the primary one.

**Above 4x the image is drawn as pixels rather than smoothed**, and only the image: the
SVG chrome is untouched by the rule. Bilinear smoothing is right where the sampling grid
is not the subject, and wrong once somebody has zoomed in *to look at* individual pixels -
it invents gradients between them, so a blurry magnification reads as a soft image where a
blocky one reads as what it is. `imageRenderingAt` is strictly above the threshold, so 4x
itself still smooths.

**Both bounds are stated in the UI, never silent.** `AnnotationPage`'s `−`/`+` were plain
buttons that stayed enabled at the ends of the range and did nothing when pressed; they
now carry `aria-disabled` and a tooltip naming the limit, and the readout stops at exactly
`800%`. `aria-disabled` and not the native attribute, for `ToolPalette`'s reason: a
disabled `<button>` takes no pointer events, so its tooltip never opens and the reason
cannot be read. The bounds come from `@visionset/annotator` rather than from numbers in
the page, because `clampZoom` is the one thing that decides them.

**Vector re-rendering of the annotation chrome is deferred** to the drawing-tool orbit,
`cf. #342`. It is the remaining lever on sharpness at depth, and drawing precision is the
thing that would justify paying for it; nothing in the annotation loop today does.

### The recorded baseline

```
Darwin 25.6.0 x64 · Intel Core i9-9880H @ 2.30GHz · 16 threads · 32 GB
node 24.13.0 · chromium 151.0.7922.34 · production build via vite preview
frame budget 16.67 ms (60fps); a stall is an interval over 25.0 ms

scenario                                  n         cpu   frames   p50     p95     p99     max   stalls
pan                                     220        full      118  16.7    16.7    16.8    16.8        0
zoom (wheel)                            220        full      182  16.7    16.8    33.3   133.3        6
drag one box                            220        full      120  16.7    16.8    16.8    16.8        0
draw a box                              220        full      119  16.7    16.8    16.8    16.8        0
drag one box (control)                    1        full      118  16.7    16.7    16.8    16.8        0
drag one box + wire pane                220        full      118  16.7    16.7    16.8    16.8        0
drag one box                            220   4x slower      121  16.7    16.7    16.8    16.8        0
zoom (wheel)                            220   4x slower      261  16.7    16.8    33.4   150.0       12
drag one box                            220  10x slower      214  16.7    16.8    33.3    33.4        6
zoom (wheel)                            220  10x slower      313  16.7    83.4   100.1   133.4       64
drag one box                            220  20x slower      220  16.7    50.0    50.1    66.7       61
zoom (wheel)                            220  20x slower      268  16.7   200.0   216.7   250.1       92
```

`p50` and `p95` are stable run to run; the tail is not. `stalls` and `max` move by a
few between runs on the same machine - the unthrottled zoom row has been seen at 1 and
at 6 - so read them as an order of magnitude, and read the medians as the number.

**Acceptance criterion 1 is met**: pan and drag hold 60fps with 220 annotations on a 4K
asset, with no stalls at all.

The rows below `full` are why the table is worth reading. An unthrottled frame interval
is pinned to the display: it reports 16.7 ms whether the work uses a tenth of the budget
or all of it, so on its own it cannot distinguish a healthy build from one about to miss,
and a regression that halved the margin would leave every number identical. Throttling
the main thread turns that into something the same instrument can read:

- **a drag still holds 60fps at 10x slower** and breaks between 10x and 20x, so it has
  roughly an order of magnitude of headroom on this machine;
- **the zoom breaks between 4x and 10x** - the first gesture to go. This baseline was
  recorded before #131 and is left as it was; #131 removed the 880 writes per notch and
  **these numbers did not move**, which is the finding written up above. The ceiling is
  the browser's raster of a scaled stage, and it is still where it was - #228 accepted it
  as a limit and capped the zoom at 8x rather than chasing it further.

An input-to-frame **latency** metric was built first and thrown away: with one input per
frame it measures where in the frame the input happened to land, and duly reported a p95
of 16.3 ms for every gesture including the one-annotation control.

### Running it

```
pnpm --filter @visionset/app bench     # about a minute, one worker, no retries
```

Three things about that command are deliberate and easy to get wrong:

- **it serves a production build.** `vite dev` runs React's development build and
  `StrictMode` double-invokes every render; numbers from there are two to five times
  pessimistic and describe a build nobody ships. `vite preview` fixes both.
- **it passes `--base /app/` by hand.** `vite.config.ts` sets the base from `command`, and
  `vite preview` reports `command` as `"serve"` - so without it the preview server
  answers at `/` while the build has `/app/assets/…` baked into its HTML, the SPA fallback
  returns **200 with `index.html`** for the missing script, and every scenario fails
  hunting for a canvas on a blank page. Nothing errors.
- **it never reuses an existing server**, on a port of its own - 5373 in the main
  checkout, derived from the worktree's path in a linked one (#346). The build is part of
  what is being measured.

And one trap inside the harness, since the same shape will be wanted again: **a CDP
session's `detach()` silently reverts `Emulation.setCPUThrottlingRate`.** An
8-million-iteration loop in the page took 14.8 ms at rest, **13.4 ms** after a
throttle-then-detach, and **292.4 ms** with the session held open. The first version of
the headroom rows detached, and reported beautiful numbers about nothing.

CI carries the benchmark only on `workflow_dispatch` (`annotator bench (chromium,
manual)`), which is what #49 asks for. Compare a dispatch against a dispatch - a shared
runner is not the machine above.

## The showcase

The demo page at `/` is the annotator's public showcase, and #50 is what made it one. It
is the same page the behavioural contract drives - the shape did not move - restyled onto
the product's visual contract and given the two pieces of the annotation workspace that
cost nothing to bring forward.

### What is on it

| region | what it proves |
| --- | --- |
| the canvas | the three tools, the wheel and pinch zoom, pan, undo/redo, the whole keyboard |
| the floating tool strip | the tools *this schema* can reach, and the derived tool it currently is |
| the zoom readout | the stage's own scale, reported through `onViewChange` |
| Classes | the hotkey, the class colour and the geometry of every declared class |
| History | `undoLabel` / `redoLabel`, and buttons driving the same log the chords do |
| Tags | the classification tool, which is a panel and never the canvas |
| State + What would be saved | the document, and the exact `AnnotationCreate` payload a host would POST |

Every one of those is **outside** `@visionset/annotator`. The canvas takes a store, a
picture and an active class and gives back callbacks; it fetches nothing, routes nothing,
and owns no UI a product would want to restyle. That is the embeddable contract, and the
demo is the thing that keeps it honest - a control the package had to own would have to
be built here first and would not fit.

### A tool strip over a tool that does not exist

`core/interaction/tool.ts` is emphatic: the tool is **derived from the active class and
never stored**. v1 stored both and spent two mechanisms keeping them from disagreeing. So
the strip does not select a tool - it reports the derived one, and a press moves the
active class to one that derives the tool asked for. Two consequences, both deliberate:

- A press whose tool is **already active is a no-op.** The demo schema declares two bbox
  classes; with `pedestrian` held the box button is already lit, and re-pointing the class
  at `vehicle` would silently change what the next shape is labelled.
- The strip lists **one button per distinct drawable geometry**, built from
  `drawableGeometry`. A `classification_tag` answers `null`, and the demo strip leaves out
  `mask` and `keypoints` because its canvas is given neither layer - so the omissions are
  visible rather than theoretical. `polyline` was one of these until #342 gave it a tool.

### `onViewChange`, and the one place a default is a lie

The readout needed the stage's scale, and the adapter had no way to hand it over. The new
prop is read-only and it is called **on mount**, unlike `onAnnotationsChange` and
`onSelectionChange`, which deliberately are not.

The asymmetry is the point. A document is handed *in*, so a host already knows the initial
one. A viewport is not: the fit is computed in a `useLayoutEffect` against a pane rect only
the component can measure, so a host that was never told would have to display `1` - and
100% is the one number the fit is guaranteed not to be. `showcase.spec.ts` asserts the
readout against the measured scale for exactly that reason; with no jsdom in this
repository, a browser is the only place a mount-time call can be observed at all.

Zoom **controls** - a `−`/`+` pair driving the stage from outside - need an imperative
handle the adapter still does not publish. They land with the top bar that has somewhere to
put them (#56). Until then the readout reports and the wheel, the pinch and `mod+0` drive.

### The one deliberate departure from the visual contract

**The canvas well is dark.** Everything around the image follows the contract exactly -
white cards, `#d0d7de` borders, Robomous orange strictly as an accent, one type scale - but
the surround the picture sits in does not. A bright frame around a photograph shifts its
apparent contrast, which is why every image tool ships a dark mat. It is a mat and not a
second theme: the only interactive thing drawn on it is the tool strip, which is a `muted`
panel from the light palette.

`frontend/app/src/demo/theme.ts` holds the tokens and records that exception once, rather
than six components each making it. **#128 replaces that file** with `@visionset/ui-core`'s
real `tokens.css` - today a superseded placeholder whose dark surfaces and blue accent
contradict the contract. The components above it do not change when it does, because they
already name intents rather than colours.

The benchmark page keeps the old dark chrome on purpose. It is an instrument, #49's numbers
were recorded against it as it stands, and restyling it would change what its frame times
measure for no reason anybody asked for.


## The side panel

`@visionset/ui-core`'s `AnnotatorPanel` is the column beside the canvas: **three
stacked regions, no tabs** - Classes, Tags, Annotations, read top to bottom as three
answers about one frame (*what may I draw*, *what is true of the whole picture*,
*what have I drawn*). It is driven entirely by the `AnnotatorStore` the page already
holds and adds no second door to the document: every write is a command that already
existed, and the selection is one `Selection` seen twice rather than two kept in step.

**A tag is not an object.** The Annotations list holds drawn shapes only, filtered by
`isTagAnnotation`. It used to hold everything in the document, so each tag was a chip
*and* a numbered row - counted in `N objects` at both counting sites, and offered a
hide button that hides nothing. Tags are assigned in their own region instead, as
multi-select chips: one tag per class and as many classes as the schema declares,
which is the kernel's rule (`DuplicateClassificationTag` is keyed
`(asset, label_class)`) rather than one the panel invents.

A region with nothing to show is not rendered, and its divider goes with it - no
drawable class, or no tag class. Annotations is the exception: an empty frame is the
normal state of a fresh one, and it says so in words.

**A class row's shapes are chips, and each is a press target.** On an unarmed row a
chip arms the class *with that shape*; on the armed row it switches the shape and
never the class. Only drawable geometries appear, so a tag never does. A row whose
name and chips do not fit wraps the chips to a second line rather than truncating a
control.

**Hiding is a view decision.** The core document has no `hidden` flag and must not
grow one - hiding is per viewer and per session, and a field would travel to the API
and change a release hash. `AnnotatorCanvas` takes a `hiddenIds` prop instead, and
filters both what it draws **and** the document the machine hit tests against,
because a shape you cannot see must not swallow a press. `withoutHidden` returns the
*same object* when nothing is hidden, which is what keeps the committed layer's
`memo` bailing out during a drag.

Hold that set in state. A freshly allocated `Set` on every render defeats the memo
before it is consulted - #49's `skipId` finding, one prop over.


## The annotation page

`@visionset/ui-core`'s `AnnotationPage` is the browser's whole annotation surface,
and three of its decisions are worth knowing before changing it:

- **The schema is the batch's pinned version**, fetched by number. The project's
  active schema is a different question with often a different answer.
- **The navigator is the batch's asset listing filtered to the job**, not
  `next_pending_assets` - that route hands out *pending* assets, so it shrinks as
  the work is done and cannot go back.
- **Edits save automatically.** The timer waits for an idle frame, and navigation saves
  pending edits before proceeding. Use <kbd>Ctrl/⌘ S</kbd> to save immediately. The toolbar
  reports save status, and the browser warns before closing a page with unsaved edits.

Zoom controls reach `AnnotatorCanvas`'s `viewRef` handle, whose `fit()` is the same
implementation `mod+0` runs - one behaviour, two doors, which is why the chord is
still intercepted by the adapter rather than forwarded.


## The tool palette

`@visionset/ui-core`'s `ToolPalette` is the floating strip on the canvas's left
edge. It is a **second** implementation of the same rule as the showcase's
`demo/ToolStrip.tsx`, deliberately: the showcase's whole claim is that the engine
ships headless - no Tailwind, no tokens, no chrome - so a showcase importing
product UI would be demonstrating the opposite. What the two share is the rule
below, not a file.

**The strip reports the tool; it does not hold one.** `toolFor` derives the tool
from the active class and nothing stores it (`core/interaction/tool.ts`), so a
press moves the *class* to one that derives the tool asked for. Two consequences
fall out and both are load-bearing:

- A press whose tool is **already active is a no-op**. Two bbox classes are one
  bbox tool, and re-pointing the class would silently change what the next shape is
  labelled without moving the tool. Choosing *which* class is the Labels tab's job.
- The strip lists one button per distinct **drawable geometry**, from
  `drawableGeometry` - never one per class, and never a hardcoded list. A
  `classification_tag` answers `null` and gets no canvas tool; `polyline` did until #342,
  and `keypoints` until the pose tool.

**Without it the page opened in a mode where dragging did nothing** (#198). The
page starts with no active class, so `toolFor` answers `select`; the capability was
reachable from the Labels tab and the digit row, but neither is discoverable from
the canvas, and neither is a tool. #145 recorded the same absence as ergonomics,
which was too generous.

**A palette press reaches the machine one tick later than a digit does.** The click
sets React state, and `AnnotatorCanvas`'s effect dispatches `tool-changed` on the
next render, where `runAction` dispatches synchronously. Anything driving the
palette in a test waits on the button's own `data-active` rather than on a timer.

**The buttons refuse the focus.** `AnnotatorCanvas` reads the keyboard off its own
root, so a tool press that took the focus would leave every chord dead until the
user clicked back on the picture - the silent failure #47 met from the other
direction. `mousedown` is where a browser moves focus, so that is where it is
refused.

The shortcut in each tooltip is the **digit** `hotkeyForClass` answers, not v1's
`B`/`P`: this build binds classes to the digit row
(#46), and printing a key that does nothing would be worse than printing none.


## The minimum viewport

The annotation page has a floor, and saying so is the feature. Below
**`ANNOTATOR_MIN_VIEWPORT_PX` (768, a standard iPad in portrait, and Tailwind's
`md`)** it renders an explanation instead of the editor: what the minimum is, why
there is one, and a way back to the batch (#184).

The number is 768 rather than something measured off the top bar's eleven controls
because it has to agree with the breakpoint every other screen already stacks at.
A second number would make the annotator disappear at a width where nothing else
changed, which is a boundary nobody can predict from the outside.

**It follows the viewport, never the device.** `matchMedia`, not a user-agent
read: rotating a tablet, dragging a desktop window narrow and opening devtools all
cross this boundary without changing the device, and a sniff would call a 1400px
iPad Pro a phone and a 700px desktop window a workstation. It is a *subscription*
through `useSyncExternalStore` rather than a read on mount, so there is no window
in which the page believes a stale answer.

**Nothing is mounted and hidden.** The check lives in the exported
`AnnotationPage` and the whole of the old body moved into `JobScreen`, so under
the floor there is no store, no canvas and no engine - because `AnnotatorCanvas`
measures its pane to derive the fit zoom, and a canvas laid out inside a
`display: none` ancestor measures **zero**. A CSS-only treatment would leave the
editor holding a zoom nobody chose the moment somebody widened the window.

The explanation runs exactly two reads - job → batch - so it can offer the way
out, and nothing else. On a phone there is no rail beside this page and, on a
fresh tab, no history behind it, so an explanation with no exit would be the dead
end #199 removed everywhere else.

**Nothing else in the product gains a floor.** Lists and forms are
usable on a phone and stay that way; `e2e/viewport.spec.ts` drives them at 390px
and asserts it.
