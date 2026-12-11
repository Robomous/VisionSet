# A depth map is a per-asset raster, not an annotation

Status: **accepted** ([#1700](https://github.com/Robomous/VisionSet/issues/1700), under the
design-gate tracker [#1487](https://github.com/Robomous/VisionSet/issues/1487)). Implemented and in
force by [#1714](https://github.com/Robomous/VisionSet/issues/1714): an image asset stores, serves,
shows, exports, imports and augments a measured depth map as the sections below decide, and the
[support matrix](../../support-matrix.md#what-each-task-does) rates depth Conditional. `Task.DEPTH`
is offered only for a curated checkpoint admitted as metric
([below](#inference-admission-decided-in-1714)); one is, `google/tipsv2-b14-dpt`, and REST, CLI
and MCP estimate a map with it. What is not built is named there:
[`artifact.py`](../../../../src/visionset/kernel/domain/artifact.py) still refuses depth on a
converted artifact. One trainer target lists it, `yolo26-depth`
([below](#trainer-targets-decided-in-1793)).
[#1792](https://github.com/Robomous/VisionSet/issues/1792) records each map's origin
([below](#origin-decided-in-1792)).

## The rule

**A depth map is one dense raster per asset, in metres, stored beside the asset rather than
inside an annotation.** Four consequences hold together:

- **It is not an `Annotation`.** An annotation carries a class and one geometry, and a depth map
  has neither: it labels every pixel of the asset, with no instance and no class. It is also too
  large for the place an annotation's geometry lives. A mask is an inline run-length string
  capped at 1 MiB, which a floating-point raster cannot meet, so depth is not a `GeometryType`
  and no `GeometryType` is added for it.
- **It is metric and on the asset's pixel grid.** The unit is metres, measured along the
  camera's forward axis (the `z` of the image's sensor frame, not the distance along the ray),
  and the raster is the asset's own pixel size, as a mask is. A coordinate is never rescaled or
  normalised on write.
- **Invalid is explicit.** A pixel with no measurement is non-finite, and zero or a negative
  value is refused. Sparsity is therefore not a second representation: depth projected from a
  scan is the same raster with most pixels invalid.
- **Reading it as depth needs no calibration; turning it into points does.** Unprojection needs
  the intrinsics of the source, read through the existing per-source calibration with its
  per-asset override ([Three-dimensional labels are calibrated image labels](three-dimensional-labels-are-calibrated-image-labels.md)).
  An asset without calibration can still carry a valid depth map; it just cannot be lifted to 3D.

## What this forbids

- storing depth as an annotation, a `GeometryType`, or a polygon or point set standing in for
  one;
- widening `Asset.modality`: depth is a layer on an `image` asset, as a mask is a label on one;
- a relative, scale-ambiguous or inverse depth presented as a label. A model that predicts one
  may inform a person; it is not ground truth and is never exported as depth;
- interpolating across invalid pixels in any resampling, and resampling that is not
  nearest-neighbour while a pixel's validity could be blended with a neighbour's;
- mixing z-depth and ray distance under one name. A source that supplies distance along the ray
  is converted on import or refused, and the conversion is a reported loss;
- an exporter that quantises a depth map (for example to a 16-bit image with a scale factor)
  without reporting it. Quantisation is lossy and goes through the existing consent check
  (`ExportCompatibility`, `LossyExportNotConsented`);
- lifting the offer gate for a checkpoint nobody has shown to be metric, or letting an
  augmentation treat a depth map as an ordinary image, before a registered operation says how it
  keeps one. The gate reads "unknown is unsupported", and it stays.

## Why

The two natural homes both fail on facts the code already states. An annotation needs a class
and a bounded geometry, and a per-pixel metric field has neither. A sparse point set would need
a second form for dense sensors and a rule for turning one into the other, while one raster with
an explicit invalid value covers monocular, stereo and projected-scan depth with the same read
path. Keeping the unit and the axis fixed means two exporters cannot read the same bytes two ways,
which is the failure the 3D decision exists to prevent.

A depth map is produced by import, by a sensor, or by a model that is metric by construction.
It is not drawn by hand, so the editor does not need a depth tool for this decision to hold.

## Storage layout (decided in #1714)

- **One depth layer per asset.** The descriptor row `asset_depth` is keyed by the asset id, so
  attaching a second map replaces the first. A free-text `source` label on it names the sensor or
  model, and is optional. More than one layer per asset is deferred: nothing needs two yet, and
  allowing them later changes the row's key, which is a migration and not a change to any wire
  shape or stored blob.
- **The samples are a content-addressed blob that describes itself**: the 8-byte magic
  `VSDEPTH1`, the width and the height as little-endian `uint32`, then `width * height`
  little-endian `float32` metres in row-major order. Every invalid pixel is written as the one
  quiet NaN, so two maps that measure the same distances are the same bytes and share a blob. A
  finite value `float32` cannot hold is refused rather than stored as an infinity, which would
  read as "no measurement".
- **The descriptor** keeps the blob's `content_hash`, the width and height (equal to the asset's
  pixel size, checked on write), the valid pixel count, the minimum and maximum over valid pixels
  (`NULL` when none is valid), the `source` and `created_at`. It cascades from the asset, and the
  blob is never deleted, so removing or replacing a map leaves a release that froze it intact.
- **Only an image asset with a pixel size carries one.** A point cloud is refused with
  `DEPTH_NOT_APPLICABLE`, a map of another size with `DEPTH_RESOLUTION_MISMATCH`, and bytes or
  values that are not a metric raster with `DEPTH_MAP_INVALID`.
- **The live layer is not gated by batch, job or progress state**, as an asset's own calibration
  is not: a depth map is measured, not judged by a person in a batch. What may not move is a
  published release, and it holds its own copy: a release holding any depth map is written as
  manifest version 16, whose assets name their map's blob, valid pixel count, range and source,
  and `verify` re-hashes those blobs as it does the images; since #1792 such a release is
  version 17, which adds each map's origin ([below](#origin-decided-in-1792)). A release holding
  none keeps the version and the bytes it had before.

## Export and import (decided in #1714)

- **Two file encodings.** `depth-tiff` writes the stored float32 metres as a 32-bit float TIFF, NaN
  for no measurement, and is exact. `kitti-depth` writes KITTI depth completion's 16-bit PNG,
  `round(metres * 256)` with `0` for no measurement: it quantises to within 1/512 m and writes a
  distance no count holds as `0`, so the report names `depth_precision` uncarried and the export
  asks consent. Both lay a `depth.json` descriptor stating unit, axis and encoding beside the
  pictures, and both read their own output back.
- **A depth map is a facet of the compatibility report**, not a geometry: `depth` when a release
  holds one and the format writes none, or a pre-processing recipe has a step that drops it (a
  recipe that carries every map only adds a note); `depth_precision` when the format quantises. Both ask consent whatever the format's `lossy`. A release with no depth map
  reports and exports exactly as before.
- **Import reads z-depth only.** A source stating ray distance is refused, because an asset the
  import creates has no calibration to convert it with; counts are read at the stated scale, and
  the conversion is reported.
- Neither format's target lists the `depth` task: each is a target of its own format and carries
  depth maps under `carries_depth`. The trainer target is below.

## Augmentation (decided in #1714)

- **Each step declares what it does to a depth map.** `DepthRule` is a field of every registered
  augmentation, read from one table, `AUGMENT_DEPTH`, and every resize strategy is `resampled`: a
  step that moves no pixel leaves the map `unchanged`; one that moves pixels by an affine map has
  it `resampled` nearest-neighbour through the same map the labels move by; one with no faithful
  map has it `dropped` from its variants. An op no rule names drops the map, so "unknown is
  unsupported" holds in code, and a depth map is never treated as an ordinary image.
- **Nearest-neighbour only, never a blend.** Each output pixel copies the one source sample under its
  centre's pre-image, or holds NaN where that is off the source; padding and bare canvas hold no
  measurement. No value is interpolated, so no measured distance is mixed with an invalid one.
- **An affine step keeps the metres; a projective one does not.** An affine map of the image plane
  keeps the camera's forward axis, so every carried value is still the z-depth of the point it
  measures, and only the intrinsics change - which no variant carries. `perspective` is a different
  view, with other z-depths, and `mosaic` holds four cameras in one picture: both are `dropped`.
- **Variants carry their own map**, named by the sha256 of its stored bytes, worked out again from
  the source map and the variant's plan when the format reads it, so it is deterministic and the
  release manifest is unchanged. A recipe holding a `dropped` step reports `depth` uncarried and
  asks consent; the base images keep their maps either way.
- Registered versions did not change: no export was ever written with a depth map through a recipe,
  since one was dropped, so declaring the rules turned a reported loss into a transform without
  changing any written picture or label, as #1246 did for masks.

## Inference admission (decided in #1714)

- **A `depth` offer is a raster, asked nothing.** `RASTER_TASKS` holds `depth` beside
  `TASK_GEOMETRIES`: its offer produces no shape and its prompt is `unprompted`, and anything else
  is refused when the offer is built. Declaring one is not admission.
- **What makes a checkpoint metric is evidence about that checkpoint.** One architecture ships
  metric and relative checkpoints (Depth Anything's config says which in
  `depth_estimation_type`), so it is never read from the family. A curated entry states it in
  `CuratedModel.depth`: a `DepthSemantics` (`metric`, `relative` or `inverse`) and the `Evidence`
  it was read from. `depth_admission` admits only `metric`, read `permitted` at the revision the
  weights come from; `relative` and `inverse` are **denied** whatever else is recorded, because
  they are never a label; a missing, unknown or stale statement leaves the entry pending. An
  entry's `admission` is the strictest of that and its licence axes, so the catalog's existing
  `admission` field carries it and no wire shape changed.
- **The gate is per connection.** `offers_for` drops the `depth` offer unless the connection is
  `local` and its exact model, revision and family are a curated entry admitted for depth.
  Integrity is the entry's own `integrity` axis: an admitted entry has a backend manifest pinning
  its files. A typed-in model id still runs every other offer, as admission never gates running,
  and is not offered depth. An `http` endpoint is never offered depth: its own account of its
  output is not evidence, and the endpoint contract has no depth answer.
- **Relative and inverse depth stay unavailable** rather than offered as an informational
  preview. The rule above lets such a model inform a person, but nothing needs one yet, and an
  unavailable model cannot be mistaken for a measurement.
- **The answer is a depth map, never an annotation.** `DepthEstimator` is the fourth model port:
  `estimate_depth(PredictionRequest)` with `NoPrompt`, one `AssetDepthEstimate` per target.
  `visionset.inference.estimate_depth` refuses a connection not offered depth with
  `UNSUPPORTED_TASK` before any model is built, then attaches the answer through `DepthService`
  with source `<model_id>@<revision>`, so the live map, and any release that freezes it, names the
  model and revision.
- **The asset's grid, or refused.** A raster of any other size is refused with
  `DEPTH_RESOLUTION_MISMATCH`, never resampled on attach. A network that answers at its own input
  size resamples inside its adapter, whose version names that conversion; a dense prediction has no
  invalid pixel to blend, but the conversion is still the adapter's to state. It states it on every
  answer: `AssetDepthEstimate.conversions`, reported first among the attach's `losses` as
  `model_resampled`. The TIPSv2 adapter resamples bilinearly, as the library's own depth
  post-processing does, so a pixel on an edge between near and far may hold a distance between
  the two; the report says so.
- **Pre-labeling never asks for depth.** A run naming `depth` is refused with
  `UNSUPPORTED_TASK`, and a run naming no task sets the `depth` offer aside, so a model answering
  only depth cannot pre-label at all. Batch, job and progress rules are untouched: a depth map is
  not judged in a batch.
- **One checkpoint is admitted: `google/tipsv2-b14-dpt`** at
  `da81b552538c453432e7a1efea39737c89580424`, Apache-2.0 in Google's own organisation, its head
  declared in metres by its config and trained indoors on NYU Depth V2. The `tipsv2` driver runs it
  with `transformers`' own classes, never the repository's remote code. The other candidates, and
  why each is not admitted, are in
  [model admission](../backend/model-admission.md#depth-candidates).
- **Every surface estimates through the one function.** `POST .../assets/{asset_id}/depth/estimate`,
  `visionset depth estimate` and the MCP `estimate_depth` tool call `estimate_depth` and answer
  what an attach answers: the stored descriptor and its `losses`. An estimate replaces an earlier
  estimate; over a measured or imported map it is refused unless the caller acknowledges the
  replacement ([below](#origin-decided-in-1792)). The browser shows the map it attaches and does not estimate one.
- **An estimate is labelled, not reviewed.** A model's map is not measured ground truth, and it
  is attached as the model's estimate: its `source` is `<model_id>@<revision>`, which the live
  descriptor, a release's manifest (and `verify`), and the `depth.json` an export writes all carry,
  and an import reads back. A depth map is not judged in a batch, so no review state exists to
  hold it in. `source` is free text a person can also type, so what a release gates on is the
  recorded origin below, never `source`.

## Origin (decided in #1792)

- **Every stored map records its origin: `measured`, `imported` or `estimated`.** `DepthOrigin` is
  a required field of the descriptor, set by the service that writes the map, never read from free
  text. Depth estimation is the only writer of `estimated` (`DepthService.attach_estimate`). A
  supplied map (REST `PUT .../depth`, `visionset depth set`, MCP `set_depth`) is `imported`, or
  `measured` when its supplier declares it so (`measured`, `--measured`); no surface that takes a
  file can record `estimated`. The declaration is the supplier's statement, not something the
  build verifies: `measured` means a person or program said so.
- **An estimate does not silently replace a supplied map.** Over a `measured` or `imported` map
  an estimate is refused with `DEPTH_WOULD_REPLACE_SUPPLIED` before the model runs, unless the
  caller passes `replace_supplied` (`--replace-supplied`), the acknowledgement that the supplied
  map is discarded. Replacing an estimate with anything, replacing a supplied map with another
  supplied one, and clearing a map stay allowed.
- **Existing rows are read from `source`.** Migration 37 records `estimated` for a map whose
  `source` has the shape depth estimation wrote, `<model_id>@<40 hex digits>`, and `imported` for
  every other one: nothing on disk says a map was measured, so none is promoted to it.
- **A release states each map's origin and can leave estimates out.** A release holding depth is
  manifest version 17, whose `depth` names its `origin`; a version-16 document, with no origin,
  still loads and verifies unchanged. Publishing with `exclude_estimated_depth` (REST, CLI
  `--exclude-estimated-depth`, MCP) freezes every asset but leaves each estimated map out, names
  those assets as the manifest's `excluded_estimated_depth`, and counts them on the release as
  `excluded_estimated_depth_count`, which `verify` cross-checks. The exclusion is an explicit
  option recorded in the document and the release, not a consent the export asks for: the release
  is the snapshot, so an export of it follows the manifest and writes no map it left out. A dataset
  with no estimate publishes the same bytes either way.
- **Exports and imports carry it.** `depth-tiff` and `kitti-depth` write each map's origin in
  `depth.json` under `origins`, keyed by path as `sources` is, and their importers read it back,
  `imported` when a descriptor states none, so an estimate exported and imported again stays an
  estimate.

## Trainer targets (decided in #1793)

- **A target lists `depth` only for a trainer whose own loader was run on the export.** One
  qualifies: Ultralytics' depth task, whose `DepthDataset` pairs `images/<fold>/<stem>` with
  `depth/<fold>/<stem>.npy` (float metres) or `.png` (16-bit counts at the `data.yaml`'s
  `depth_scale`), reads `0` and non-finite as no measurement, and ships one model for it, YOLO26.
  The `yolo-depth` format writes that layout for the target `yolo26-depth`, family
  `ultralytics-yolo`, task `depth`, carrying depth maps and no geometry.
- **The NPY encoding, so the target is exact.** Each map is the stored `float32` metres, NaN where
  nothing was measured; nothing is quantised, so the export asks consent only for the labels it
  drops. The 16-bit PNG Ultralytics also reads would quantise and cap the range, and is not written.
- **What the trainer does with the bytes is named, not changed.** Its loss and metrics count 0.001
  m or less as no measurement and its validator scores distances under 100 m unless `max_depth` is
  set; the export writes no `max_depth`, a picture with no map is written and skipped, and the
  report's `format_notes` count the pictures and maps this touches.
- **Evidence is the consumer itself**, in CI's format-smoke job: `DepthDataset` reads every map
  back bit for bit, and the trainer trains a yaml-built YOLO26 depth model one epoch on the export.
  No other dependency of this repository trains depth from a stated file layout (`transformers`
  has depth models but no dataset loader), so no other target is listed.

## Open questions this page does not settle

- More than one depth layer per asset, such as a sensor's map beside a model's.
- A recipe preview that shows a depth map without misleading.
- The ruling on ZoeDepth's lineage through MiDaS's pre-training mix
  ([depth candidates](../backend/model-admission.md#depth-candidates)), and any outdoor metric
  checkpoint: the admitted one is trained indoors and answers within 10 m.
- Evidence for a `measured` declaration beyond the supplier's word, such as a sensor's own
  metadata read on import.

Each is implementation work that needs its own issue; none is started by this page.
The companion decision for text is
[A transcription is an attribute of a text region](a-transcription-is-an-attribute-of-a-text-region.md).
