# An augmentation is a registered version

Status: **accepted** ([#1238](https://github.com/Robomous/VisionSet/issues/1238), the foundation
of the augmentation epic [#1237](https://github.com/Robomous/VisionSet/issues/1237)). Implemented
in [`kernel/domain/preprocessing.py`](../../../../src/visionset/kernel/domain/preprocessing.py)
and [`kernel/domain/preprocessing_plan.py`](../../../../src/visionset/kernel/domain/preprocessing_plan.py);
the user-facing description is [Pre-processing](../../preprocessing.md#the-augmentation-registry).

## The rule

**A recipe's augmentation step names one registered `(op, version)`, and a variant's draws are
one sampled plan that every consumer reads.** Four consequences hold together:

- **One registry, extended in place.** `AUGMENT_OPERATIONS` is the single description of what an
  augmentation is: its typed parameters with ranges and defaults, the modalities, geometries and
  trainer tasks it serves, its semantic effect, its loss policy, the built-in drivers that apply
  it and whether a preview can show it. It is keyed by `AugmentOp` and holds at least one version
  of every op; its `geometries` are read from `AUGMENT_GEOMETRIES` rather than restated. A
  capability the registry does not declare is one the operation does not have. A compatibility
  resolver, a surface or a preset reads this registry; none keeps a second list.
- **A registered version is immutable.** A stored recipe names the version it ran, and its hash
  and every variant it drew depend on that version staying what it was. A behaviour change - a new
  default, a new draw, a different sampler - is a new version registered beside the old one, never
  an edit to it.
- **Legacy values are invisible.** `version` and `params` are left out of a step's serialized
  form while they hold their legacy values - version 1, no params - through `exclude_if`, the
  mechanism `ManifestAsset` already uses for fields that arrived later. A recipe written before
  the registry existed therefore keeps its canonical bytes, its `recipe_hash` and every variant
  seed derived from it. The decision is value-based, never construction-based, so a spec spelled
  with `version: 1` and one without it serialize alike.
- **Draws are derived, positionally, and sampled once per plan.** A `VariantPlan` is a function
  of `(recipe, content hash, k)` and nothing else - amended for an operation registered as
  reading labels, whose plan also reads one immutable label snapshot; see
  [the amendment](#amendment-operations-that-read-labels). The geometry transform and the pixel driver
  both read it, so neither draws on its own. The three legacy operations read the fixed words of
  the variant seed they always read (brightness word 1, contrast word 2, `rot90` word 3); an
  operation registered after them reads a `StepStream` derived from the seed and its own
  `(op, version)` under a domain tag, by word index rather than by cursor, so under one variant
  seed its draw never depends on which other steps the recipe holds.

## What it rules out

- A second registry, a capability table kept by a surface, or a capability inferred from which
  branch of the arithmetic happens to handle a case.
- Changing a registered operation's parameters, defaults, draws or semantics in place.
- A field added to `AugmentStep` or `RecipeSpec` that serializes at its default. Every field that
  arrives after a recipe could have been stored is left out of the canonical form at its legacy
  value, or the change is a migration with its own decision.
- A draw from `random`, `secrets`, `numpy`, a clock or any other global source anywhere in the
  kernel domain; a test scans its imports. A draw read from a word another step already reads; a
  new operation's words come from its own stream.
- A pixel driver drawing its own parameters when the kernel handed it a draw.
- An imaging library in the kernel. The registry describes operations; drivers implement them.

## Why

Every export written so far carries a recipe hash, and every training run a person made from one
carries variants whose pixels and labels were drawn from that hash. A field that changed the
canonical bytes would silently rename every stored recipe; a sampler edited in place would make
a re-export of a published release produce different training data under the same name. Both
failures are quiet: nothing refuses, and the damage is found only when a model trained twice on
"the same" export disagrees with itself.

The geometry transform and the pixel driver used to call the draw functions separately and agree
because they read the same seed words. That holds for three operations, each reading one or two
words it owns. It does not scale to operations with several parameters each, written by different
people: a shared word would correlate two steps, and a reused cursor would let one step's change
re-roll the next. One plan, read by both sides, and one stream per step remove both failure
modes and give a preview and a per-output provenance record a value to show and serialize.

## Settled here, left to later work

The driver port gained an optional `draw` keyword. A driver whose `apply` does not take it is
still called without it and must derive the same draw with `sample_step(step, seed)`; that
compatibility is held by a test. Whether a recipe fits an export is read from the registry's
`modalities`, `geometries`, `tasks` and `loss` by the compatibility resolver
([#1239](https://github.com/Robomous/VisionSet/issues/1239),
[Which step serves which label](../../preprocessing.md#which-step-serves-which-label)); `semantics`
refuses only kinds no geometry carries yet, because nothing in the data model marks a class as
orientation-bound. The registry and the resolution are exposed on the wire
([#1240](https://github.com/Robomous/VisionSet/issues/1240)): REST, `recipe operations` and
`list_augmentation_operations` list them, and every surface's body and read-back carries `version` and
`params`, so a recipe written with a second version or a
declared parameter reads back as it was written.

[#1241](https://github.com/Robomous/VisionSet/issues/1241) registered the first operations
after the legacy three, `vflip` and `rotate`, each drawing from its own `StepStream`. `rotate`
is the first `lossy` op, so `loss_requires_consent` became a `conditional` verdict rather than a
refusal: what a turn cuts is counted per variant copy in the compatibility report and consented
to with `allow_lossy`, like a cropping resize's loss. A spatial op that is not a whole-pixel
permutation is an affine map from `kernel/domain/affine.py` in the pixel-edge frame, applied to
labels by the geometry transform and handed inverted to the pixel driver, so a later shear,
translation or scale reuses the same arithmetic rather than spelling its own.

[#1243](https://github.com/Robomous/VisionSet/issues/1243),
[#1244](https://github.com/Robomous/VisionSet/issues/1244) and
[#1245](https://github.com/Robomous/VisionSet/issues/1245) registered twelve ops that change pixel
values and move no coordinate - colour, tone, camera degradation, a shadow and `coarse_dropout` -
each version 1 beside the legacy ops, each drawing from its own stream. Two semantic effects were
added rather than a new mechanism: `recolors`, declared so a surface can warn, and refusing nothing
for the reason above, since no class is marked as defined by its colour; and `occludes`, which the
text kind and the gated panoptic kind refuse. `coarse_dropout` is the second `lossy` op and reuses the
per-variant `AugmentLoss` accounting rather than a second one: a label is kept unchanged or dropped
at the crop's keep fraction, never reshaped or marked visible, and a geometry whose kept form would
claim hidden pixels - a polygon or a mask - is refused. A draw whose pixels need randomness, such as
`noise`, carries a key, so the driver derives its samples from the plan alone.

[#1680](https://github.com/Robomous/VisionSet/issues/1680) added `vignette`, version 1 and
`lossless`, to the same set: a radial darkening drawn as one strength from one `StepStream`, applied
by the Pillow driver, moving no label and carrying no track observations.

[#1241](https://github.com/Robomous/VisionSet/issues/1241) and
[#1242](https://github.com/Robomous/VisionSet/issues/1242) added `translate`, `zoom`, `shear`,
`random_crop` and `random_resized_crop`, each version 1 and `lossy`, as the affine maps the
paragraph above promised: `spatial_map` turns a draw and a canvas size into one map, its output
canvas and its fill, the geometry transform carries labels through it by the rules `rotate`
established - `rotate`'s own turn now goes through the same function - and the driver resamples
through its inverse. A crop window is drawn as fractions and placed on whole pixels by one
function both sides read, as `dropout_rects` places a hole. `random_resized_crop`'s bounded
redraws read fixed words of its stream per attempt, so its fallback is a value of the plan, not a
retry loop on either side. No new truncation rule came with them: a lane or keypoint set a map
cuts is dropped whole, as `rotate` drops keypoints.

The plan is a function of `(recipe, content hash, k)` and not of the labels, and that is what an
object-safe crop - a window chosen so it keeps at least one object - cannot be: the pixel driver
never sees a label, and two assets sharing one content hash share one variant file. It was not
registered; offering it means revisiting this rule, not working around it. The rule was revisited:
see [the amendment](#amendment-operations-that-read-labels).

[#1246](https://github.com/Robomous/VisionSet/issues/1246) let every resize strategy and every
affine op carry a mask, resampled nearest-neighbour through the same map onto the output canvas
and judged by its pixels' carried centres. Resize steps have no versions; no export was ever
written with a resized mask, because one was refused, so the change turned refusals into
transforms without changing a written output, and the goldens' resize-over-mask entries record
it.

[#1249](https://github.com/Robomous/VisionSet/issues/1249) added two things on top of the registry
without a second one. A preset is an ordinary `RecipeSpec` built from registered steps, listed by
a catalog every surface reads; a test resolves each one for every task and label kind it claims,
and a saved recipe keeps no link to the preset it came from. Class balancing is
`RecipeSpec.balance`, left out of the canonical form while it is absent, so every earlier recipe
keeps its bytes and hash. It decides only *how many* variants each train image gets, as a pure
function of the manifest the export hands its format, the folds and the spec; the plan of variant
`k` is still a function of `(recipe, content hash, k)` alone, so the rule above holds unchanged.
The transform, the export budget and the assessment read one function for those counts, and the
export report, at version 3, records them per source so a replay bounds each plan by its own.

[#1681](https://github.com/Robomous/VisionSet/issues/1681) added `fog`, version 1 and `lossless`,
a uniform blend toward a fixed grey haze. A third semantic effect came with it rather than a new
mechanism: `obscures`, which the resolver reads as `conditional` over an image-level tag, because
a class naming the weather or visibility is not marked in any schema and a tag is all a classifier
learns from its image. The consent reuses the per-variant `AugmentLoss` accounting: each tag a
fogged variant keeps is recorded as kept, so the report counts it and `allow_lossy` covers it as it
covers every other loss.

[#1683](https://github.com/Robomous/VisionSet/issues/1683) added `perspective`, version 1 and
`lossy`, the first spatial op whose map is not affine. It extends the shared plan rather than
adding a second one: `affine.py` gained a projective map beside the affine one, `spatial_map`
returns either, the geometry transform and the mask resampler read either through the same two
operations - a point's image and the inverse - and the Pillow driver hands the inverse to its
perspective transform instead of its affine one. The four corner offsets come from one
`StepStream`, each bounded to a quarter of the short side, which keeps the moved corners a convex
quadrilateral whose horizon never crosses the canvas. As decided on
[#1252](https://github.com/Robomous/VisionSet/issues/1252), an axis-aligned box and a rotated box
are refused rather than refitted, so the op serves neither `detect` nor `obb`; an enclosing box
under `allow_lossy` would need a decision of its own.

[#1682](https://github.com/Robomous/VisionSet/issues/1682) registered `chromatic_aberration` v1,
the first op that moves pixels without moving a label: the red and blue channels move apart by a
share of the width drawn from its own stream, capped at 2 pixels, and no coordinate changes. It
needed no new mechanism. Its `geometries` row leaves out the 3D geometries, so the transform's
existing refusal says a calibrated label no longer matches channels that moved; it is not one of
the pixel-value ops, whose rule is that every pixel stays. The recipe's ordering rules read one
set of label-keeping ops, the pixel-value ops and this one, so it may precede `object_safe_crop`
and follow `mosaic` as they may. Augmented variants still carry no track observation.

[#2233](https://github.com/Robomous/VisionSet/issues/2233) registered `rotate` v2, the first second
version of an op. It adds `fill`, the grey its bare corners take, black by default as `translate`'s
is. A parameter is part of what a version declares, so version 1 did not gain it: it still refuses
`fill`, its corners stay black, and its serialized draw has no such field, so a stored recipe, its
hash and the plans in an export report are what they were. The two share one sampler, each reading
the stream of its own version, so the same variant seed turns them by different angles.

## Amendment: operations that read labels

Accepted with [#1242](https://github.com/Robomous/VisionSet/issues/1242), which kept the
object-safe crop in scope. The paragraphs above are left as they were decided; this is what
changed.

**An explicitly versioned operation may read an immutable, canonical snapshot of the image's
labels.** The registry declares it, as `reads_labels`, so no surface infers it. Its plan is a
function of `(recipe, content hash, snapshot, k)`, and every other plan stays a function of
`(recipe, content hash, k)`, byte for byte. The consequences hold together:

- **The snapshot is a value read once.** `ObjectSnapshot` holds the canvas the step runs on and
  the bounding box of each label lying wholly on it, sorted, read once per image from the release's
  frozen manifest as the export narrows it; a preview addressed to the same target narrows it by
  the same function.
  The recipe refuses a step that moves a label before the reading step, so the snapshot never
  depends on another step's draw. Its digest is the sha256 of its canonical bytes under its own
  domain tag.
- **The snapshot is part of the identity.** The variant seed digests the snapshot's digest beside
  the recipe hash, the content hash and `k`, and the variant's key is `<hash>-obj<digest>-aug<k>`.
  One image under two label geometries is two variants and two files; a recipe that reads no labels
  passes no snapshot, so its seeds, keys and plans are what they were.
- **One plan, carried.** The plan carries the snapshot it was sampled from and every consumer reads
  that plan: the geometry transform, the pixel driver, the preview, the assessment and the export
  report. The pixel driver is still handed a draw and never a label, and a draw that reads labels
  cannot be sampled without its snapshot.
- **The report records the snapshot.** An export whose recipe reads labels writes report version 4,
  each plan carrying its snapshot whole and each mapping row its digest, so a replay re-derives the
  plan from the report alone; every other export writes version 3 as before, and versions 1 to 3
  still read.

`object_safe_crop` v1 is the first such operation. What it guarantees, how it falls back and what
it refuses are in
[Choosing the window from the labels](../../preprocessing.md#choosing-the-window-from-the-labels).

## Amendment: operations that compose other images

Accepted with [#1250](https://github.com/Robomous/VisionSet/issues/1250), which shipped `mosaic`.
The paragraphs above are left as they were decided; this is what changed.

**An explicitly versioned operation may depend on several sources.** The registry declares it, as
`reads_donors`, so no surface infers it. Its plan is a function of
`(recipe, content hash, donor snapshot, k)`, and every other plan stays what it was, byte for byte.

- **The donors are a snapshot chosen upstream.** `MosaicSnapshot` holds the canvas and the content
  hash and size of three other images. A pure function, `select_donors`, chooses them from the
  release's train-fold base images - sorted by content hash, the base left out - and the variant's
  own seed, and `sample_plan` takes the result as an input; it never selects. No set order, clock
  or global random source reaches the choice.
- **The pool is the train fold, and nothing else.** A validation or test image is never a donor,
  and a pool too small, or a train fold holding frames of a sequence, is a typed refusal before any
  write.
- **The snapshot is part of the identity.** The variant's key is `<hash>-mos<digest>-aug<k>`,
  the digest the sha256 of the snapshot's canonical bytes under its own domain tag, while the seed
  stays the one of `(recipe, content hash, k)`: the donors follow from it, so they cannot be part
  of it. A recipe that composes nothing keeps its seeds, keys and plans.
- **One plan, carried.** The plan carries the snapshot and the placements it drew, and every
  consumer reads it; the pixel driver is handed the draw and the donor images the snapshot names,
  and chooses nothing. A driver whose `apply` takes no donors is refused for the op.
- **The report records the donors.** An export whose recipe composes images writes report version
  6, each plan carrying its snapshot and each mapping row its digest, so a replay re-derives the
  plan from the report alone; every other export writes the version it did, and earlier versions
  still read.
- **A format declares it can write one.** `writes_composites` says an exporter writes a composed
  image's boxes as plain objects with no sequence identity; an op that composes images is refused
  for a format without it.

`mosaic` v1 is the first such operation, and the contract a later multi-image operation builds on is
in [Composing four images](../../preprocessing.md#composing-four-images-what-survives-the-tiles).

## Amendment: MixUp, CutMix and Copy-Paste

Accepted with [#1251](https://github.com/Robomous/VisionSet/issues/1251), the design gate for
MixUp, CutMix and instance Copy-Paste. It registers no operation. The paragraphs above are left as
they were decided; this is what is decided for the multi-image operations after `mosaic`.

**Every label a variant writes is one class at full weight, over pixels the variant shows. An
operation whose output would need anything else is refused, never approximated.**

- **No label weight.** An `Annotation` carries one `label_class`. Its `confidence` is a model's
  score for its own label - the `confidence` export facet, which `coco`, `kitti`, `mot` and
  `open-images` write - and not a mixing coefficient. There is no field for a weight other than
  that facet, and the tag writers (`classification`, `classification-dir`, `ultralytics`
  classify, `cvat-images`, `cvat-video`) write class names. A soft label - two classes at λ and
  1 - λ, or an object at reduced weight - has nowhere to land. Writing it at full weight, or
  writing λ as `confidence` or an attribute, is ruled out.
- **Clipped at an edge, never cut down inside the frame.** A label cut by the edge of the canvas
  or of a `mosaic` tile is clipped, as the crops and `mosaic` already clip it. A label covered by
  pixels a step fills or pastes inside the frame is never cut down to what remains and never
  marked occluded: a box is kept whole or dropped, as `coarse_dropout` decides, and a polygon or
  mask that would still name the covered pixels is refused. Nothing in the data model says
  whether a polygon or mask was drawn to the visible or the full extent, or whether a mask is one
  instance or a whole class's region (`split_class_map` writes one mask per class).
- **Donors by the #1250 contract.** Donors are base images of the same release's train fold,
  chosen upstream by a pure function over the pool sorted by content hash and the variant's own
  seed, and carried on the plan as a snapshot. A content key holds one snapshot tag, `-obj` or
  `-mos` (`variant_content_hash`), never both, so a donor choice that reads labels - a donor
  picked for its class - needs its own decision on the key and the seed.

VisionSet writes training files and runs no trainer. Mixing that a trainer applies per batch, with
weights it puts into the loss, stays the trainer's, and an export does not imitate it. The release
is read and never written, and every loss is consented to with `allow_lossy` before anything is
written.

| Operation | Labels | Decision | Reason | Revisit when |
| --- | --- | --- | --- | --- |
| MixUp | `classification_tag` | Deferred | The mixed image's label is two weighted classes: a soft label no writer can hold | The manifest carries a label weight as an export facet, and a format declares that it writes one, with an independent reader |
| MixUp | boxes, polygons, masks, rotated boxes, keypoints | Deferred | Every object of both images is drawn at partial opacity. Writing both sets at full weight presents a half-visible object as a whole one and drops the weight silently, which extends #1250's rule that no soft label is silently mapped to a hard one | As above, per object |
| CutMix | `classification_tag` | Deferred | The label is two classes weighted by area: a soft label | As for MixUp |
| CutMix | `bbox`, task `detect` | **Approved design**, not implemented | One train donor's rectangle pasted onto the base. Donor boxes cut at the patch edge are clipped, as `mosaic` clips at a tile edge, and kept by a `min_visible` rule; base boxes covered by the patch inside the frame are kept whole or dropped by `coarse_dropout`'s keep fraction. Targets are the formats declaring `writes_composites`: `ultralytics`, `coco` and `voc`. `select_donors` and `MosaicSnapshot` hold exactly three donors, so a one-donor selection and snapshot, with its own key tag, is new code under the same contract | Implemented only through its own follow-up issue, under the test plan below |
| CutMix | polygons, masks | Deferred | A base polygon or mask under the patch would have to be cut down to its visible part, which the rule above forbids; a polygon is also one ring, which cannot hold the hole a patch leaves | A per-label visible-or-amodal marker and a decision that lets a step cut a marked label to its remaining pixels; for polygons, a geometry with holes or parts |
| CutMix | rotated boxes, keypoints, lanes, 3D labels | Deferred | `mosaic`, the one composing operation, refuses them, so no rule places a donor's rotated box, keypoint set, lane or 3D label on part of a canvas | A placement rule per geometry |
| Instance Copy-Paste | polygons, masks | Deferred | (1) No visible-or-amodal marker, so a donor polygon drawn to the full extent would paste its occluder's pixels as the object. (2) No instance-or-class marker, so a mask may be a whole class's region. (3) A base instance the paste covers would have to be cut to its visible part, which the rule forbids; a polygon could not hold the result either. (4) Choosing donor objects by class reads labels, and the key holds one snapshot tag | Both markers on the label, the cutting decision above, for polygons a geometry with holes or parts, and a key carrying a label snapshot and a donor snapshot together |
| Instance crop and paste, box-shaped | `bbox` | Deferred | The pasted rectangle would carry the donor's background and any other object overlapping the box, unlabeled or partly labeled. Choosing which donor box to paste reads donor labels, which needs both snapshots in one key | A key carrying both snapshots, and an overlap rule for donor boxes that intersect the pasted one |
| Box-local photometric transforms | `bbox` | **Approved design**, not implemented | A `reads_labels` operation over the existing `ObjectSnapshot` that changes pixel values inside boxes and moves no label, so it is `lossless`. Its plan hands the driver whole-pixel rectangles, as `dropout_rects` does, and never a label. It is declared by what it changes, as the whole-image ops are: `recolors` for colour or tone, `obscures` for a haze, `preserves` otherwise | Implemented only through its own follow-up issue, under the test plan below |

Per export format:

| Formats | Verdict |
| --- | --- |
| `ultralytics`, `coco`, `voc` | The only formats declaring `writes_composites`, so the only targets of the approved box CutMix. `ultralytics` classify gets no MixUp or CutMix |
| `coco`, polygons and masks | Keeps overlapping instance masks, so it would be the first target of Copy-Paste once its blockers are removed |
| `segmentation-png` | Writes a class map in which a pixel two classes claim takes the lower id, recorded under `visionset.overlaps`. A pasted mask would rewrite ownership without a rule. Deferred with Copy-Paste |
| `coco-panoptic` | Refuses an overlap. Deferred with Copy-Paste |
| `classification`, `classification-dir`, `cvat-images`, `cvat-video` tags | No soft label. MixUp and CutMix would be refused on every one |
| Every other format | No `writes_composites`. A multi-image step would be refused as `format_unsupported`, as `mosaic` is |

**Test plan for an approved operation.** Each follow-up issue's acceptance holds at least these,
extending the existing goldens and focused tests:

- **Identity.** Deterministic content keys and annotation ids in the `mosaic` form. A recipe
  without the operation keeps its seeds, keys, plans and report version, byte for byte.
- **Box and pixel consistency.** The rectangle the geometry transform judges labels against is the
  one the pixel driver pastes or changes: both read one placement from the plan, as
  `dropout_rects` is read.
- **Occlusion and loss.** `AugmentLoss` records only whether a copy was dropped, so telling a donor
  box clipped at the patch edge from a base box kept whole under the patch means extending it.
  `allow_lossy` is required whenever a box is clipped, covered or dropped, and the counts consented
  to are the counts written.
- **Train-only donor lineage.** No validation or test image is ever a donor. A pool too small and a
  train fold holding sequence frames are typed refusals before any write. The report records the
  donor snapshot, and a replay re-derives it and reports a `mismatch` otherwise.

Nothing in the table is registered; until its issue ships, an approved design is not an available
operation.
