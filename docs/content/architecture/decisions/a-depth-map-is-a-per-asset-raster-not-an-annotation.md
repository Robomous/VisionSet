# A depth map is a per-asset raster, not an annotation

Status: **accepted** ([#1700](https://github.com/Robomous/VisionSet/issues/1700), under the
design-gate tracker [#1487](https://github.com/Robomous/VisionSet/issues/1487)). This is a
decision, not a feature: nothing here makes depth supported. `Task.DEPTH` stays rejected as a
model offer in [`offers.py`](../../../../src/visionset/kernel/domain/offers.py) and
[`artifact.py`](../../../../src/visionset/kernel/domain/artifact.py), no export target lists it,
and the support pages keep saying so.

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
- lifting the offer gate, or letting an augmentation treat a depth map as an ordinary image,
  before a registered operation says how it keeps one. Today the gate reads "unknown is
  unsupported", and it stays.

## Why

The two natural homes both fail on facts the code already states. An annotation needs a class
and a bounded geometry, and a per-pixel metric field has neither. A sparse point set would need
a second form for dense sensors and a rule for turning one into the other, while one raster with
an explicit invalid value covers monocular, stereo and projected-scan depth with the same read
path. Keeping the unit and the axis fixed means two exporters cannot read the same bytes two ways,
which is the failure the 3D decision exists to prevent.

A depth map is produced by import, by a sensor, or by a model that is metric by construction.
It is not drawn by hand, so the editor does not need a depth tool for this decision to hold.

## Open questions this page does not settle

- The storage layout: a content-addressed blob plus a descriptor row, and the manifest version
  bump a release carrying it needs.
- Whether an asset may carry more than one depth layer (for example two sensors), and how a
  layer names its source.
- The trainer targets and file encodings for the `depth` task, and the format that reads one.
- The augmentation rules that keep a depth map valid, and a preview that does not mislead.
- Checkpoint admission for any depth model, and what makes one metric.

Each is implementation work that needs its own issue after this decision; none is started by
this page. The companion decision for text is
[A transcription is an attribute of a text region](a-transcription-is-an-attribute-of-a-text-region.md).
