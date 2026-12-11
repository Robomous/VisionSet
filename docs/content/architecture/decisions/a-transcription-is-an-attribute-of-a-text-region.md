# A transcription is an attribute of a text region

Status: **accepted** ([#1699](https://github.com/Robomous/VisionSet/issues/1699), under the
design-gate tracker [#1487](https://github.com/Robomous/VisionSet/issues/1487)) and
**implemented** in [#1713](https://github.com/Robomous/VisionSet/issues/1713); see
[Implementation](#implementation-1713) for what was built. Labeling text regions is supported.
No recognition checkpoint is admitted, so model-assisted transcription is defined and unavailable.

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
  is `LabelClass.text`.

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
  falsify. The gate is lifted only for operations that cannot.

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

## Implementation (#1713)

Recorded 2026-12-11. The open questions the decision left are settled as follows.

- **The designation is `LabelClass.text`**, a `TextSpec` naming the class's transcription
  attribute (a `string`), an optional legibility attribute and an optional reading-order attribute
  (a `number`). It is pinned with the schema version, serializes only when set, and a release whose
  classes designate text is manifest version 18. A class carrying `text` may accept only `bbox`,
  `obb` and `polygon`. One class designates one transcription: a printed and a handwritten reading
  are two classes.
- **Legibility is a boolean attribute**, `false` for an unreadable or ignore-in-training region. A
  `select` is refused, because it cannot say which option means unreadable. The kernel's
  `read_text_region` is the single reading: unread (`None`), read as empty (`""`) and unreadable are
  three different states.
- **`icdar2015` is the first format that carries a transcription.** It reads and writes ICDAR 2015
  incidental-scene-text ground truth in whole pixels with `###` for an unreadable region. It is
  lossy and asks consent; a transcription of exactly `###` and one holding a line break are
  refused. Every other exporter reports `transcription` as uncarried and asks consent before
  dropping one.
- **Augmentation lifts the gate only for operations that cannot falsify a reading.** A mirror, a
  reorienting transform, an occlusion and any operation that can cut a region are refused over a
  text class with `semantics_unrepresentable`, and `allow_lossy` does not lift it.
- **The editor** has a transcription field, an *unreadable* switch and a *Needs a transcription*
  mark for a region lacking a reading. REST, the CLI and MCP read and write the same attributes
  with no operation of their own.
- **Recognition is a task with no admitted checkpoint.** `text_recognize` and its prompt kind are
  defined, distinct from `text_detect`, and a recognition run writes into the designated
  attribute; no checkpoint is admitted, so no connection is offered it.

Still not built: a trainer task and export target for recognition, a run of the ICDAR evaluation
scripts against an export, and an editor control to designate or remove a designation (a schema
file does both).
