# A transcription is an attribute of a text region

Status: **accepted** ([#1699](https://github.com/Robomous/VisionSet/issues/1699), under the
design-gate tracker [#1487](https://github.com/Robomous/VisionSet/issues/1487)). This is a
decision, not a feature: nothing here makes OCR supported. `LabelKind.TEXT` in
[`kernel/domain/preprocessing_compatibility.py`](../../../../src/visionset/kernel/domain/preprocessing_compatibility.py)
stays a gated kind that no geometry carries, and the support pages keep saying so.

Status note: the schema field now exists as `LabelClass.text`
([#1713](https://github.com/Robomous/VisionSet/issues/1713), see
[Text regions](../../schemas.md#text-regions)), which settles its name and shape. Nothing else in
this record changes.

Status note: the augmentation gate is lifted for the operations that cannot falsify a
transcription ([#1713](https://github.com/Robomous/VisionSet/issues/1713)); a mirror, a
reorienting transform, an occlusion and any operation that can cut a region are still refused
over a text class.

Status note: the recognition task and prompt kind exist
([#1713](https://github.com/Robomous/VisionSet/issues/1713), see
[model admission](../backend/model-admission.md#text-recognition-candidates)); no checkpoint is
admitted for it, so no connection is offered it.

## The rule

**A text region is an existing 2D geometry, and its transcription is a per-annotation
string attribute. Text is not a geometry kind of its own.** Three consequences hold together:

- **The region is `bbox`, `obb` or `polygon`.** Which one is the schema's choice per class:
  an oriented box for rotated words, a polygon for curved text. No `GeometryType` member is
  added for text, so every dispatch over `Geometry` stays as exhaustive as it is today.
- **The transcription is an `attributes` entry on the annotation**, validated against the
  pinned schema like any other attribute. It is a string attribute, because the `Annotation`
  has no other typed slot: no free-form metadata, `extra` or tag field exists, and none is
  added to carry text.
- **A schema designates which attribute is the transcription.** A string attribute that only
  happens to be called `text` is a convention, and a convention cannot be read by an exporter,
  a model offer or the augmentation gate. The designation belongs to the schema, so it is
  pinned with the schema version and visible to every surface. The schema field that carries it
  does not exist yet; it is part of the implementation this decision leaves for later.

Reading order, language and legibility are further attributes of the same region (a `select`
or `boolean`, not a sentinel string). An unreadable or ignore-in-training region is a region
whose legibility attribute says so, never an empty transcription: an empty string is a valid
reading and the two must not be confusable.

## What this forbids

- a new `GeometryType` for text, or a `polyline` or `bbox` variant that carries a string field
  next to its coordinates;
- a class per word or per string. A transcription is an instance value; as a class it would be
  unbounded, and the pinned schema would change with every image;
- a transcription stored in a class-level field, in `provenance`, in `model_ref` or in any
  field that is not `attributes`;
- an exporter that writes a text region without its transcription and reports no loss. A format
  that cannot carry it is lossy for it, and the existing export check refuses it without consent
  (`ExportCompatibility`, `LossyExportNotConsented`). Only `icdar2015` carries a
  transcription, so every other export of such a label is refused or consented as lossy;
- treating the `text_detect` prompt as recognition. That prompt kind asks a detector to find
  regions named by words; it returns regions of a schema class and never reads a string;
- lifting the `TEXT` gate in the augmentation resolver while a mirror, a reorienting
  transform or an occlusion would still be applied to a region whose transcription they
  falsify.

## Why

Text recognition has two outputs, a place and a string, and the place is already modelled.
A new geometry would duplicate `bbox`, `obb` and `polygon` and force every consumer to learn
a fourth way to draw the same shape, while the 3D decision shows what a new geometry costs
([Three-dimensional labels are calibrated image labels](three-dimensional-labels-are-calibrated-image-labels.md)).
A string per instance is exactly what `attributes` is for, and it already persists, validates
against a pinned schema and round-trips through the wire. What is missing is only the marker
that says *which* attribute is the text, and that is a schema property, not an annotation one.

A model that would produce such a label is offered as a tuple like any other
([A model is offered as tuples, never as sets](a-model-is-offered-as-tuples-never-as-sets.md)):
its output is a region plus a transcription, so it needs a task and a prompt kind that say so
before it is listed. Checkpoint admission is separate and unchanged.

## Open questions this page does not settle

- The name and shape of the schema designation, and whether one class may carry more than one
  transcription (for example a printed and a handwritten reading).
- The trainer task and export targets for recognition, and which formats can carry a string.
- The editor control for entering and correcting a transcription.
- The checkpoint admission of any recognition model.

Each is implementation work that needs its own issue after this decision is accepted; none is
started by this page.
