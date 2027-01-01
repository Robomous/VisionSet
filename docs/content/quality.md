# Quality report

The quality report says what is wrong, or worth knowing, about a dataset before you publish it, about
a release before you train on it, and about a release before you export it for one format or trainer.
It is a reading of checks the kernel already makes, not a second validator. Where a rule has a hard
guard, the report calls the same function the guard calls, so the two cannot disagree. Everything
else is labeled report-only.

The report never changes data and never fixes anything. It adds no refusal of its own: publishing refuses
exactly what its guards refuse, and the report tells you in advance.
A `remedy` is advice: the fix is made where the work lives (annotating, completing or promoting
batches, editing dataset membership, publishing a schema), through the CLI, REST, MCP or the browser.

```python
from visionset.kernel.services import QualityService

quality = QualityService(workspace)
quality.assess_dataset(dataset.id)  # scope "draft": what a publish would freeze right now
quality.assess_release(release.id)  # scope "release": the frozen manifest and its media
quality.assess_release(release.id, exporter=exporter, target=target)  # scope "target"
```

## Scopes

| Scope | Judges | Reads |
| --- | --- | --- |
| `draft` | A dataset's live trunk, the set a publish would freeze. | Metadata only. A blob is checked for presence, never decoded or hashed. |
| `release` | A published release and its frozen manifest. | The manifest and, as [`verify`](releases.md#verification) does, every blob it names. |
| `target` | A release plus one export format or trainer target. | Everything `release` reads, plus the rows [`check_export`](releases.md#what-a-format-can-carry-and-what-this-release-actually-holds) returns. |

An issue's own `scope` is where it was found. The report's `scope` is what was asked.

## Severity

| Severity | Meaning |
| --- | --- |
| `blocking` | A publish or export is refused today, or would fail or produce output that cannot be trusted, until this is dealt with. |
| `warning` | A known coverage, metadata or export-loss problem. Nothing refuses on it, or refusing takes a consent flag. |
| `info` | A fact worth knowing, never a defect. |

## What an issue carries

| Field | Meaning |
| --- | --- |
| `code` | A stable `UPPER_SNAKE` name. The vocabulary is open: a client tolerates a code a later build adds. |
| `severity`, `scope` | As above. |
| `message`, `remedy` | What was found, and what a person does about it. |
| `count` | How many things the issue is about. The unit depends on the code: assets, annotations, classes. |
| `evidence`, `evidence_total` | At most 20 sorted ids (asset ids, class names, content hashes, `class:geometry`), and how many there are in all. `truncated` is true when the list is cut. For `UNREVIEWED_WORK` the ids come from the subset the publish refusal itself lists (at most 20 batches, at most 20 assets each), not from the globally first 20; `count` and `evidence_total` are the exact number of assets. |
| `guard` | The error code of the hard guard that refuses on this issue, or null when only the report says so. `enforced` is `guard != null`. |
| `consent` | The flag that lets the guarded action go ahead: `allow_unreviewed` or `allow_lossy`. Granting it is the responsible person's decision. |

The report itself carries `version` (currently 1), `scope`, `subject_id` (the dataset's or release's
id), `format` and `target` for a `target` report, `assets`, `issues`, `counts` per severity,
`class_counts`, `truncated` and `limits`. It carries no time. Issues are ordered by severity, then
code, then evidence, so equal workspace state gives equal bytes (a release report also reads current batch records, see [below](#negative-samples-are-valid)), and inserting members in another order gives
the same report. Adding a code does not change `version`; removing, renaming or re-meaning one does.

## Who owns each check

One owner per code. A *hard guard* refuses by itself; *report-only* means this report is the only
place the finding is made, and nothing refuses on it.

| Code | Severity | Found in | Enforced by | Source of the verdict |
| --- | --- | --- | --- | --- |
| `DATASET_EMPTY` | blocking | draft | `EMPTY_RELEASE` on publish | the trunk is empty |
| `SCHEMA_MISSING` | blocking | draft | `SCHEMA_NOT_FOUND` on publish | the project has no schema |
| `ANNOTATION_SCHEMA_VIOLATION` | blocking | draft | `RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA` on publish | the function publish calls to judge labels against the active schema; evidence is the class names |
| `MEMBER_EMPTIED_UNDER_OPEN_WORK` | blocking | draft | `RELEASE_HAS_DELETED_LABELS` on publish, no consent | the function publish calls; same rule. No consent lifts it: mark the assets `annotated` and finish the batch, label them again, or remove them from the dataset. Evidence is asset ids; the open batch ids are in the publish refusal's `detail` |
| `UNREVIEWED_WORK` | blocking | draft | `RELEASE_HAS_UNREVIEWED_WORK` on publish, consent `allow_unreviewed` | the function publish calls; same rule, same cap, and it leaves out work on a member that `MEMBER_EMPTIED_UNDER_OPEN_WORK` reports. It also covers a member [emptied and never settled](datasets.md#a-member-emptied-and-never-settled). The remedy is to complete or correct the open batches, or to settle, re-label or remove the emptied assets. Evidence is asset ids; the batch ids are in the publish refusal's `detail`, not in the report |
| `CALIBRATION_MISSING`, `CALIBRATION_RESOLUTION_MISMATCH` | blocking | draft | the same codes on publish | building the frozen asset |
| `MEDIA_MISSING` | blocking | draft, release | report-only | draft: the blob is absent. Release: `verify`'s `missing` |
| `MEDIA_CORRUPT` | blocking | release | report-only | `verify`'s `corrupt` |
| `MANIFEST_ALTERED` | blocking | release | report-only | `verify`'s `manifest_intact`; reported alone, since an altered manifest is not worth walking |
| `RELEASE_CACHE_MISMATCH` | warning | release | report-only | `verify`'s `cache_mismatches`; a defect in the build, not damage |
| `UNLABELED_ASSET` | warning | draft, release | report-only | see [below](#negative-samples-are-valid) |
| `NO_ANNOTATIONS` | warning | draft, release | report-only | no asset carries an annotation |
| `CLASS_WITHOUT_EXAMPLES` | warning | draft, release | report-only | a schema class with no annotation, once some other class has any. A draft uses the project's active schema; a release uses the classes its manifest froze |
| `DUPLICATE_CONTENT` | warning | draft, release | report-only | identical bytes under more than one asset; evidence is the content hash |
| `ASSET_SIZE_MISSING` | warning | draft, release | report-only | an image with no recorded width or height |
| `EXPORT_CLASS_DROPPED` | warning | target | `LOSSY_EXPORT_NOT_CONSENTED`, consent `allow_lossy` | the export compatibility rows with status `dropped`; evidence is `class:geometry` |
| `EXPORT_CLASS_DEGRADED` | warning | target | `LOSSY_EXPORT_NOT_CONSENTED`, consent `allow_lossy` | the rows with status `degraded` |
| `EXPORT_MODALITY_DROPPED` | warning | target | `LOSSY_EXPORT_NOT_CONSENTED`, consent `allow_lossy` | assets of a modality the format cannot write |
| `EXPORT_ASSETS_UNTAGGED` | warning | target | report-only | assets a single-tag format receives without a tag |
| `EXPORT_REFUSED` | blocking | target | `EXPORT_SOURCE_UNREADABLE` on export, no consent | the `refusal` of the same check, which is the `message`; `count` is 1. The other export findings are still listed, and the guarded ones name this guard and no consent |
| `SPLIT_TOO_FEW_UNITS`, `SPLIT_EMPTY_FOLD`, `SPLIT_NO_GROUP_LABELS`, `SPLIT_PARTIAL_GROUP_LABELS`, `SPLIT_LABELS_BRIDGED`, `SPLIT_DUPLICATES_MERGED`, `SPLIT_CLASS_MISSING_FROM_FOLD`, `SPLIT_NO_SEQUENCES`, `SPLIT_UNSEQUENCED_ASSETS`, `SPLIT_BLOCKS_BRIDGED`, `SPLIT_SEQUENCE_BOUNDARIES` | warning | release | report-only | the [split report](releases.md#what-the-cut-came-to)'s warnings, one issue per code: `count` is how many warnings carried it, `message` joins theirs, and `SPLIT_EMPTY_FOLD` lists the empty fold names as evidence. `SPLIT_TOO_FEW_UNITS`, `SPLIT_PARTIAL_GROUP_LABELS`, `SPLIT_NO_SEQUENCES`, `SPLIT_UNSEQUENCED_ASSETS` and `SPLIT_SEQUENCE_BOUNDARIES` carry their own remedy; the rest share one |
| `SPLIT_NOT_DEFINED` | info | release | report-only | the release was published without a split recipe |

The export rows are mapped, never recomputed: `target` scope calls the same `check_export` an export
and its consent dialog call. A dropped class with zero annotations excludes nothing and is not
reported.

### Negative samples are valid

A trunk asset with no annotations is not suspect in itself. An asset a person settled as `annotated`
or `accepted` with nothing drawn is a reviewed-empty negative sample, and the report never flags it.
`UNLABELED_ASSET` is an asset with no annotations that no job has settled that way, or that
was [emptied since](datasets.md#a-member-emptied-and-never-settled) and not settled again. Assets a batch
skipped never reach the trunk, and removed members are not counted.

A frozen manifest does not record why an asset has no labels, so a release is judged by the same
rule against the batch records the workspace holds **now**. The review state in a release report
therefore reflects current batch records, not only the frozen release, and can change between two
calls even though the release cannot.

### Duplicates

Within one project, identical bytes are one asset, so `DUPLICATE_CONTENT` fires only on data that
bypassed that rule, such as a hand-built or imported manifest. It is exact-hash only; images that
look alike with other bytes are the separate [near-duplicate report](#near-duplicates).

## Reading it

| Surface | Draft | Release or target |
| --- | --- | --- |
| SDK | `QualityService.assess_dataset(dataset_id)` | `QualityService.assess_release(release_id, exporter=, target=)` |
| REST | `GET /datasets/{id}/quality` | `GET /releases/{id}/quality?format=\|target=` (at most one) |
| CLI | `visionset dataset quality -p PROJECT [--json]` | `visionset release quality TAG -p PROJECT [--format F \| --target T] [--json]` |
| MCP | `get_quality_report(project)` | `get_quality_report(project, tag, target?, format?)` |

All four return the same counts, severities and codes for the same state. The CLI exits 0 whenever
the report was produced, whatever it found: the counts are the answer, and a non-zero exit means the
command itself failed (an unknown release or format, or a usage error).

The browser shows the `draft` and `release` reports as a *Quality* panel in the Dataset section's
rail (see [the dataset section](ui.md#the-dataset-its-releases-and-getting-the-data-out)): the
counts, each finding's message, remedy and count, whether a guard refuses on it, and a link to the
Overview or Classes where the remedy is made. A release's report is read only when asked, because it
re-reads every blob. The browser has no `target` report; the Export panel's own preflight reads the
same compatibility rows. It does not list evidence ids.

## Image signals

The image-signal report measures the pixels of every image in a dataset's trunk and lists the ones
past a threshold. It is a separate, read-only report beside the quality report, not part of it:
a **signal is a measured fact, not a confirmed defect**. A dark frame from a night drive or a
blurred frame of a fast object can be exactly the training data you want, so nothing refuses,
rejects, removes or relabels an image on a signal, and every signal has severity `info`.

```python
quality.assess_image_signals(dataset.id)  # the defaults below
quality.assess_image_signals(dataset.id, ImageSignalThresholds(min_short_edge=320))
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.assess_image_signals(dataset_id, thresholds=None)` |
| REST | `GET /datasets/{id}/image-signals?min_short_edge=&max_aspect_ratio=&...` |
| CLI | `visionset dataset image-signals -p PROJECT [--min-short-edge N ...] [--json]` |
| MCP | `get_image_signals(project, min_short_edge?, ...)` |

All four return the same report for the same state and thresholds. The CLI exits 0 whenever the
report was produced. The report decodes every image that has no [kept
measurement](#keeping-measurements), however many there are.

### What is measured

Each image is decoded as ingest decodes it, with its EXIF orientation applied, so `width` and
`height` are the size a viewer shows. The other measurements are taken on a grayscale copy: the
image is converted to 8-bit luma (0.299 R + 0.587 G + 0.114 B) and then shrunk by box averaging
until its long edge is at most 512 pixels, never enlarged, so a threshold means the same thing at
any resolution.

- **Sharpness** is the variance of the 4-neighbour Laplacian (kernel `0 1 0 / 1 -4 1 / 0 1 0`)
  of the grayscale copy, its one-pixel border left out. Each response is stored offset by 128 and
  clamped to 0-255, so an edge stronger than 128 counts as 128 and the variance is at most 16384.
- **Brightness** is the mean grey value, 0 to 255, and **contrast** its population standard
  deviation.
- **Clipping** is the share of the copy's pixels at grey 0 to 2 or 253 to 255.

| Code | Measured value | Threshold | Default | Range |
| --- | --- | --- | --- | --- |
| `IMAGE_TOO_SMALL` | the shorter edge, in pixels | below `min_short_edge` | 64 | 1 to 100000 |
| `IMAGE_ASPECT_EXTREME` | long edge divided by short edge | above `max_aspect_ratio` | 4 | 1 to 1000 |
| `IMAGE_BLURRY` | variance of the Laplacian (sharpness) | below `min_sharpness` | 25 | 0 to 16384 |
| `IMAGE_UNDEREXPOSED` | mean brightness, 0 to 255 | below `min_brightness` | 40 | 0 to 255 |
| `IMAGE_OVEREXPOSED` | mean brightness, 0 to 255 | above `max_brightness` | 215 | 0 to 255 |
| `IMAGE_CLIPPED` | share of pixels at 0-2 or 253-255 | above `max_clipped_fraction` | 0.25 | 0 to 1 |
| `IMAGE_LOW_CONTRAST` | standard deviation of brightness | below `min_contrast` | 10 | 0 to 128 |
| `IMAGE_UNMEASURABLE` | none: the file is missing, does not decode or has an unsupported bit depth | | | |

One image can raise several codes: a very dark frame is usually also low-contrast and soft. Every
threshold is optional; an omitted one takes its default. A value outside its range, a value that is
not finite, or `min_brightness` not below `max_brightness` is refused with
`INVALID_IMAGE_SIGNAL_THRESHOLDS` (422 over REST) before anything is measured. The defaults are
deliberately loose, so the report starts quiet; tighten them for the camera and task at hand.

### What the report carries

The report carries `version` (currently 2), `subject_id` (the dataset's id), `assets` (trunk
members), `measured` (images measured), `unmeasured` (how many were not, by reason), `skipped` (members that are not images, such as point-cloud
scans), `flagged` (distinct assets with at least one signal), the `thresholds` it was measured
against, `signals`, `truncated` and `limits`. Each signal has a `code`, `severity` (always `info`),
`message`, `remedy`, `count` (exact) and at most 20 `evidence` rows sorted by asset id, each with
`asset_id`, `measured` and `threshold` (both null for `IMAGE_UNMEASURABLE`). Signals are ordered by
code. The report carries no time, so the same images and thresholds give the same bytes. Adding a
code does not change `version`; removing, renaming or re-meaning a code or a measurement does.

An image that cannot be measured is `IMAGE_UNMEASURABLE` here and is never a crash; the quality
report's `MEDIA_MISSING` and `MEDIA_CORRUPT` are where missing or corrupt media is a finding.
`unmeasured` counts these images under three reasons:

| Reason | What it means |
| --- | --- |
| `missing_media` | the workspace no longer holds the file |
| `unsupported_bit_depth` | the image has one channel of more than 8 bits, which is not measured |
| `undecodable` | the file does not decode, or its bytes are not the image it is stored as |

### Keeping measurements

Decoding is nearly all the cost of a report, and an image's measurements do not depend on the
thresholds. So a **measurement pass** measures the images once and keeps the numbers in the
workspace. After it, this report and the [analytics](analytics.md) over image quality answer from
what is kept, at any threshold, without decoding.

| Surface | Start or continue a pass | See how much is measured |
| --- | --- | --- |
| SDK | `ImageMeasurementService.measure(dataset_id)`, or `launch` to queue it | `ImageMeasurementService.status(dataset_id)` |
| REST | `POST /datasets/{id}/image-measurement-jobs` | `GET /datasets/{id}/image-measurements` |
| CLI | `visionset dataset measure-images -p PROJECT [--limit N]` | `visionset dataset image-measurements -p PROJECT` |
| MCP | `measure_images(project, limit?)` | `get_image_measurements(project)` |

- **Only what is new is decoded.** A measurement belongs to the image's content, the decoder's
  settings and the version of the measurement. An added or changed image, another decoder version or
  a new rule is measured again; everything else is reused. Two images with the same content are one.
- **A pass can stop at any point.** It keeps what it measured every 5 seconds, or every 512
  images if that is sooner.
  Cancelling keeps everything measured so far, and a crash loses at most the last of those steps.
  The next pass continues from there.
- **An image that failed is tried again.** Missing and undecodable files are tried by every pass
  and every report, so putting the file back is enough. An unsupported bit depth is a fact about the
  image, so it is kept like a measurement and not decoded again.
- **`--limit` counts images settled for good.** One that does not decode does not count, so calling
  again always gets further, and `remaining` reaches 0.
- **A pass is for the images it was started on.** If the dataset's images change while it runs, it
  stops with `IMAGE_MEASUREMENT_SUPERSEDED`. What it had already saved is reused, and starting it
  again measures the rest.
- **Over REST it is a [background job](background-jobs.md)** with progress and cancel. A launch while
  a pass over the same images is waiting or running returns that one. The CLI and MCP measure
  inline and queue nothing.
- **It covers the dataset, not a release.** A release reuses these measurements, because they belong
  to the content. An image that has since left the dataset is measured by no pass.
- **A file changed in place is not noticed.** Stored files are named by their content and never
  rewritten. If something else damages one after it was measured, its measurement still describes the
  image as ingested, and the damage is the quality report's `MEDIA_CORRUPT`.
- **Reading never measures.** The status and every report leave the workspace as it was.

The status counts distinct image contents: `images`, `measured`, `missing_media`,
`unsupported_bit_depth` and `unmeasured`, the ones a pass would try. `job` is the latest queued pass, or null. A pass answers with `images`,
`reused`, `measured`, `unmeasured` by reason, `remaining` (not reached, because of a cancel or a
`limit`) and `stopped_early`.

Kept measurements are [disposable](architecture/decisions/a-stored-analytics-answer-is-disposable.md):
they sit in the workspace's `derived/` folder, are not in a backup, and deleting them only means
measuring again.

### Bit depth and colour

Every measurement is on 8 bits. A colour, palette or alpha image is converted to luma as above;
alpha is ignored, so the colour stored under a transparent pixel counts. A PNG with 16 bits per
colour channel is reduced to 8 bits per channel when it is decoded, and measures exactly as its
8-bit version does. **A 16-bit greyscale PNG is not measured:** how its samples map to 8 bits
depends on the sensor, so it is reported as `unsupported_bit_depth` instead of with numbers that
say nothing about it. JPEG is always 8 bits here. The kernel's tests hold each of these behaviours.

### What image signals cannot tell you

- **Whether an image is unusual for this dataset.** That is a question about stored embeddings,
  not pixels: see [embedding outliers](#embedding-outliers). Near-duplicate groups of stored
  vectors are the analytics [`diversity`](analytics.md#a-result) metric, not a signal.
- **Whether a signal matters.** A threshold is a number, not a judgment about the task.
- **Local defects.** Every measurement is over the whole image, so a sharp background behind a
  blurred subject reads as sharp.
- **Noise and compression artefacts** raise the sharpness measurement rather than lowering it.

The report decodes every image blob in the trunk, one at a time, so it takes longer than the draft
quality report on a large dataset. The browser does not show it.

## Suspect annotations

The suspect-annotation report ranks the reviewed labels in a dataset's trunk by evidence that they
may be wrong. It is a separate, read-only diagnostic beside the quality report, not part of it:
**every finding is a suspicion, not a confirmed error**, and its `reason` says so. Nothing edits,
deletes, relabels or demotes a label on a finding; a person looks and decides, through the ordinary
correction-batch workflow.

```python
predictions = SuspectPredictions(predictions=(...))  # SuspectPrediction values
quality.assess_suspect_annotations(dataset.id)  # duplicates only
quality.assess_suspect_annotations(dataset.id, predictions, SuspicionThresholds(min_confidence=0.7))
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.assess_suspect_annotations(dataset_id, predictions=None, thresholds=None)` |
| REST | `POST /datasets/{id}/suspect-annotations?min_confidence=&match_iou=&...` with body `{"predictions": [...]}` |
| CLI | `visionset dataset suspect-annotations -p PROJECT [--predictions FILE] [--min-confidence X ...] [--json]` |
| MCP | `get_suspect_annotations(project, predictions?, min_confidence?, ...)` |

All four return the same report for the same state, predictions and thresholds. REST uses `POST`
only because the predictions travel in the body; it is a read. The CLI exits 0 whenever the report
was produced.

### Where the evidence comes from

- **Predictions the caller passes in.** VisionSet stores no predictions apart from labels, and this
  report runs no model, so no runtime admission is consulted: run a model however you already do
  (pre-labeling into a scratch project, a script, another tool) and pass what it said. Each
  prediction names its `model` (a checkpoint id or connection name, as you choose), a distinct `id`
  within that model, a `unit_id`, a `label_class`, a `bbox` in the asset's pixels and an optional
  `confidence` in [0, 1]. `unit_id` is a trunk member's asset id or the id of a frame occurrence of
  one; anything else is refused with `ASSET_NOT_IN_DATASET` (404 over REST). Each model is weighed
  on its own.
- **The reviewed labels themselves**, for duplicates. This needs no predictions.
- **Embeddings are not used.** Finding a label whose crop looks unlike the rest of its class
  needs image embeddings. VisionSet stores them (#1769) but no finding reads them yet, so none
  is embedding-based and none stands in for one.

**What is reviewed.** Every label on a trunk member, except one whose job holds its asset at
`unannotated`, `pre_labeled` or `skipped` (the [keyframe rule](annotations.md#keyframes-a-judged-annotation-at-an-occurrence)):
nobody judged it, so it is counted in `unreviewed` and never weighed. A typical case is a model's
pre-label written by an open correction batch onto an asset already in the trunk. A label whose job
no longer exists (its batch was deleted while the dataset still held the asset) is unreviewed too, and so is a model's label written with
no job; a person's or an import's label written with no job is reviewed.

### The protocol

Matching is [the prediction comparison](#comparing-predictions-with-confirmed-annotations)'s, per
model and per unit, under `box_iou` with `iou_threshold = match_iou` and
`min_confidence = min_confidence`: predictions below the minimum or without a score are not
evidence, same-class pairs are matched first, and what is left is paired across classes.

| Kind | When | Score | `model` |
| --- | --- | --- | --- |
| `class` | a prediction of another class is paired with the label (IoU at least `match_iou`) | confidence × IoU | the model |
| `geometry` | a same-class prediction is matched, but at IoU below `geometry_iou` | confidence × (1 − IoU) | the model |
| `duplicate` | two same-class labels on one asset overlap at IoU at least `duplicate_iou` | IoU | null |

| Threshold | Default | Range |
| --- | --- | --- |
| `min_confidence` | 0.5 | 0 to 1 |
| `match_iou` | 0.3 | above 0, at most 1, and below `geometry_iou` |
| `geometry_iou` | 0.7 | above 0, at most 1 |
| `duplicate_iou` | 0.8 | above 0, at most 1 |

Every threshold is optional; an omitted one takes its default. A value out of range, not finite, or
`match_iou` not below `geometry_iou` is refused with `INVALID_SUSPICION_THRESHOLDS` (422 over REST)
before anything is read. Two predictions of one model with one id, more than 100,000 predictions, or a `model` or
`label_class` longer than 255 characters are a validation error (`VALIDATION_ERROR` over REST and
MCP, a usage error from the CLI).

A duplicate is reported once per pair: `annotation_id` is the pair's lower id and `related_id` the
other. For `class` and `geometry`, `related_id` is the prediction's id and `unit_id` the unit it
named, so one asset shown at two occurrences keeps the occurrence each finding came from. Only
boxes are measured: a reviewed label of any other geometry is counted in `unmeasured` and never
flagged, and so is a box whose area is not positive or too large to sum.

### What a suspect report carries

`version` (currently 1), `subject_id` (the dataset's id), `annotations` (reviewed labels weighed),
`unreviewed`, `unmeasured`, `models` (sorted, distinct), `predictions` (how many were passed),
the `thresholds`, `count` and the exact per-kind `class_count`, `geometry_count` and
`duplicate_count`, `flagged` (distinct `annotation_id`s), `findings`, `truncated` and `limits`.
Each finding has `kind`, `score` (rounded to 4 places), `annotation_id`, `asset_id`, `unit_id`,
`label_class`, `related_id`, `related_class`, `model`, `iou`, `confidence` and `reason`.

Findings are ranked by score, highest first, then by kind, annotation id, related id, model and unit
id, so equal workspace state and inputs give equal bytes in any input order. At most 20 are listed;
the counts are exact and `truncated` says when the list was cut. The report carries no time.

### Evaluating it

A ranking is worth what it finds before a person runs out of time. To measure it on your data:

1. Start from a dataset whose labels you trust, or a public licensed one, and copy it.
2. Inject known errors into the copy: change the class of some labels, shift or resize some boxes,
   and duplicate some labels with a small offset. Keep a list of what you changed.
3. Run the model you want to use as evidence over the copy's images and pass its predictions in.
4. Read the ranking and count how many injected errors appear in the top *k* (precision at *k*)
   and how many of all injected errors appear at all (recall). Untouched labels that rank high are
   either noise or real errors the source already had: look at them.

Rank each kind on its own (filter `findings` by `kind`). The three scores are not on one scale:
a duplicate's is an IoU, the others weigh a model's confidence. Only the top 20 findings are listed,
so a ranking longer than that cannot be read through the report.

**Confidence is not calibrated.** `confidence` is whatever the model reported, passed through
unchanged. A `class` or `geometry` score multiplies it by an overlap, so it orders findings from one
model; it is not the probability that a label is wrong, and scores from two models are not
comparable.

A finding is only as good as the model behind it; a weak model raises weak suspicions.

### Measured on a synthetic fixture

The selected method is the one above: the prediction comparison's matching, a score per kind, and
the default thresholds. No other method was compared. `tests/kernel/test_suspect_annotation_evaluation.py`
runs the protocol on a seeded synthetic fixture: no image content, no real model, no public
dataset. The numbers below describe that fixture only. They say nothing about a real detector.

- **Clean labels:** 80 assets of 640 × 480, two to four boxes each, of classes `car`, `person` and
  `van`, one per 160-pixel grid cell, so they do not overlap. Every fifth asset also has a
  legitimate same-class pair overlapping at IoU 0.33 to 0.82.
- **Injected errors**, 12 per kind on distinct labels: a class changed to another; a box shifted
  sideways by 25 to 50 % of its width or grown 1.4 to 1.9 times about its centre; and a same-class
  copy shifted by up to 5 % of each side.
- **Simulated detector**, which sees the clean objects only: it misses 5 % of them; predicts
  another class for 4 % at confidence 0.5 to 0.75, otherwise the right class at a triangular
  confidence over 0.55 to 0.99 (mode 0.9); moves each edge by Gaussian noise (σ 4 % of the side for
  position, 5 % in log scale for size); and adds one 30-pixel background box to 30 % of assets at
  confidence 0.3 to 0.7.
- **Scoring:** for each kind, a label's score is its highest finding of that kind, 0 without one;
  a duplicate counts for both labels of its pair. The injected errors of that kind are ranked
  against the 212 labels nothing touched; the label a copy duplicates is neither. K is 12.
  Average precision is the step-wise area under the precision-recall curve, with labels of equal
  score retrieved together. The outscore rate is the share of (injected, clean) pairs in which the
  injected label scores higher, ties counting half (ROC AUC).

| Kind | Injected flagged | Clean flagged | Precision at 12 | Average precision | Outscore rate |
| --- | --- | --- | --- | --- | --- |
| `class` | 10 of 12 | 9 of 212 | 0.8333 | 0.8194 | 0.9123 |
| `geometry` | 11 of 12 | 2 of 212 | 0.9167 | 0.9167 | 0.9579 |
| `duplicate` | 12 of 12 | 3 of 212 | 0.75 | 0.8856 | 0.9941 |

The test pins these numbers and requires every kind to reach at least 0.7 precision at K, 0.75
average precision and a 0.9 outscore rate. A detector that predicts random boxes and classes falls
below all three for `class` and `geometry`. Without the confidence weighting, `class` drops to 0.5
precision at K. What the fixture missed shows the method's limits:

- A class error is invisible when the detector makes the same mistake. Beside a legitimate
  same-class neighbour it can also become a `geometry` finding: same-class pairs are matched first,
  so the neighbour's prediction takes the label.
- A box moved or grown past `match_iou` is no longer paired with its prediction, so it is not a
  `geometry` finding. The comparison sees a miss and a false positive instead.
- Two of the clean labels flagged as duplicates lie under an injected moved box: the pair is real,
  but a duplicate finding names both labels and cannot say which is wrong. The third is half of a
  legitimate crowded pair at IoU 0.81, above `duplicate_iou`; an injected copy of its partner
  overlaps it too.
- Clean `class` findings come from the detector's own confusions, at confidence up to 0.75.

## Missing annotations

The missing-annotation report suggests objects a model found that no label in a dataset's trunk
covers. It is a read-only diagnostic beside the quality report, like
[suspect annotations](#suspect-annotations): **every suggestion is a suggestion, not a confirmed
omission**, and its `reason` says so. Nothing is written: no label is added, no progress or review
state moves, and a suggestion never becomes a label on its own. A person looks and labels through
the ordinary correction-batch workflow.

```python
evidence = MissingEvidence(predictions=(...), negatives=(...), ignored=(...))
quality.assess_missing_annotations(dataset.id, evidence)
quality.assess_missing_annotations(
    dataset.id, evidence, MissingThresholds(class_confidence={"person": 0.7})
)
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.assess_missing_annotations(dataset_id, evidence=None, thresholds=None)` |
| SDK, within a scope | `QualityService.assess_scoped_missing_annotations(project_id, scope, evidence=None, thresholds=None, *, expected_revision=None, expected_schema_version=None)`: see [discovery within a scope](#discovery-within-a-scope) |
| REST | none: an [intended limit](surfaces.md#intended-limits) |
| CLI | `visionset dataset missing-annotations -p PROJECT [--predictions FILE] [--min-confidence X] [--class-confidence CLASS=X ...] [--json]` |
| MCP | `get_missing_annotations(project, predictions?, negatives?, ignored?, min_confidence?, class_confidence?, ...)` |

All three return the same report for the same state, evidence and thresholds. The CLI exits 0
whenever the report was produced. Its `FILE` is `{"predictions": [...], "negatives": [...],
"ignored": [...]}`; a suspect-annotation predictions file is accepted as it is.

### What the evidence is

- **Predictions the caller passes in**, in the same shape as
  [suspect annotations](#where-the-evidence-comes-from): `model`, an `id` distinct within the model,
  `unit_id`, `label_class`, `bbox` and `confidence`. The report runs no model, so no runtime
  admission is consulted here: the detector you run, and its admission, stay your explicit choice.
  Each model is weighed on its own.
- **Negatives a person states**: regions reviewed and found to hold no object of `label_class`
  (every class when it is null), or the whole frame when `bbox` is null.
- **Ignored regions**: places no suggestion should come from, such as a crowd, a poster or a
  reflection, in the same shape.

Every `unit_id` is a trunk member's asset id or a frame occurrence of one; anything else is refused
with `ASSET_NOT_IN_DATASET`. A region applies to its asset at every occurrence of it. At most 100,000
predictions and 10,000 negatives and ignored regions each are accepted.

**How far a person judged each asset** decides what a prediction on it can mean:

| Asset | When | A prediction on it |
| --- | --- | --- |
| `labeled` | at least one of its labels was judged (the [suspect-annotation rule](#where-the-evidence-comes-from)) | can be a `missing` suggestion |
| `reviewed_empty` | it has no label, a job settled it as `annotated` or `accepted`, and nothing [emptied it since](datasets.md#a-member-emptied-and-never-settled) | can only be a `reviewed_negative` suggestion |
| `unreviewed` | neither: it is unlabeled, or holds only labels nobody judged | is counted in `tally.on_unreviewed` and never suggested |

An unreviewed asset is unfinished labeling, not an omission, so it is left to the annotation
workflow.

### How a prediction becomes a suggestion

For each model and each unit, in order, every prediction lands in exactly one place:

1. Below its class's confidence (`class_confidence`, else `min_confidence`), or without a score:
   `below_confidence`.
2. A box that is not measurable, smaller than `min_area` square pixels, or wholly outside the frame
   when the asset records its size: `rejected_geometry`.
3. Class-aware duplicate suppression, most confident first: a box overlapping a kept box of the same
   class at IoU `duplicate_iou` or more is `suppressed`. Other classes never suppress each other.
4. On an `unreviewed` asset: `on_unreviewed`.
5. [The prediction comparison](#comparing-predictions-with-confirmed-annotations)'s matching under
   `box_iou` with `iou_threshold = match_iou`, against **every stored label** on the asset, judged
   or not: a pending label already covers what it covers. Same-class pairs are `matched`; a
   prediction left over and paired with a label of another class is a `class_mismatch`, which is
   [a suspect annotation](#suspect-annotations), not a missing one.
6. What is left and lies in an ignored region (at least `region_cover` of its box inside it, and the
   region's class, if any, its own): `ignored`.
7. The rest is a suggestion: `reviewed_negative` on a `reviewed_empty` asset or inside a stated
   negative, `missing` otherwise.

| Threshold | Default | Range |
| --- | --- | --- |
| `min_confidence` | 0.5 | 0 to 1 |
| `class_confidence` | none | a class name of 1 to 255 characters and a value from 0 to 1; at most 1,000 classes |
| `match_iou` | 0.5 | above 0, at most 1 |
| `duplicate_iou` | 0.7 | above 0, at most 1 |
| `region_cover` | 0.5 | above 0, at most 1 |
| `min_area` | 0 | 0 or more, finite |

An omitted threshold takes its default. A value out of range or not finite is refused with
`INVALID_MISSING_THRESHOLDS` before anything is read. Repeated prediction ids within a model, or
lists over their caps, are a validation error. Only boxes are measured.

### What a missing-annotation report carries

`version` (currently 1), `subject_id` (the dataset's id), `labeled_assets`,
`reviewed_empty_assets` and `unreviewed_assets`, `models` (sorted, distinct), `predictions`,
`negatives` and `ignored_regions` (how many were passed), the `thresholds`, the `tally`
(`below_confidence`, `rejected_geometry`, `suppressed`, `on_unreviewed`, `matched`,
`class_mismatch`, `ignored`), `count` with the exact `missing_count` and `negative_count`,
`suggestions`, `truncated` and `limits`. The tally and `count` add up to `predictions`.

Each suggestion has `kind`, `score` (the confidence, rounded to 4 places), `model`,
`prediction_id`, `asset_id`, `unit_id` (the asset or frame occurrence the prediction named, so one
asset shown at two occurrences keeps the occurrence each suggestion came from; each occurrence is
its own unit, so one object predicted at two occurrences is two suggestions), `label_class`,
`bbox`, `confidence`, `overlap` (the highest IoU of its box with any stored label on the asset, 0
without one) and `reason`. Every `missing` suggestion ranks before every `reviewed_negative` one,
then by score, highest first, then by unit id, prediction id and model, so equal state and inputs
give equal bytes in any input order. At most 20 are listed; the counts are exact and `truncated`
says when the list was cut. The report carries no time.

### Discovery within a scope

`assess_scoped_missing_annotations` applies the same rule to one part of a project instead of the
whole trunk, so a person can ask on demand about the image or batch in front of them. It is
read-only and stateless like the dataset report: nothing is written, no state is added to a batch,
job or asset, and nothing about a run is stored. It is on the SDK only; the editor, bounded runs
over selections and batches, and the other surfaces are tracked by
[#1900](https://github.com/Robomous/VisionSet/issues/1900),
[#1901](https://github.com/Robomous/VisionSet/issues/1901) and
[#1902](https://github.com/Robomous/VisionSet/issues/1902).

```python
scope = DiscoveryScope.selection(batch.id, asset_ids=[asset.id])
report = quality.assess_scoped_missing_annotations(project.id, scope, evidence)
again = quality.assess_scoped_missing_annotations(
    project.id, scope, evidence, expected_revision=report.scope_revision
)
```

| Scope | Names | Units | Mode | Schema a class is checked against |
| --- | --- | --- | --- | --- |
| `DiscoveryScope.asset(asset_id, occurrence_ids=())` | one asset of the project | the asset at every occurrence, or only the occurrences named | `diagnostic` | the project's active schema |
| `DiscoveryScope.batch(batch_id)` | a batch of the project | every member | by batch state, below | the batch's pin |
| `DiscoveryScope.selection(batch_id, asset_ids=(), occurrence_ids=())` | assets and frame occurrences inside one batch | the assets at every occurrence, and the occurrences named | by batch state, below | the batch's pin |
| `DiscoveryScope.release(release_id)` | a release of the project's dataset | every member, with its frozen labels | `diagnostic` | the release's schema version and classes |

| Batch state | Mode | What it means |
| --- | --- | --- |
| `draft` | refused: `DISCOVERY_SCOPE_NOT_READY` | no schema is pinned before approval |
| `approved`, `in_annotation` | `editable` | the batch is open: a person labels what is found in the batch itself, through the ordinary annotation writes |
| `completed` | `diagnostic` | settled work is forward-only: what is found is corrected through a [correction batch](batches.md#corrections-open-on-the-labels-that-are-already-there) |

Discovery itself never writes in either mode, and the mode grants nothing: every write still goes
through the batch, job and asset-progress gates. A lone asset is `diagnostic` because it names no
batch to act in; to look for omissions in an open batch, use a selection. A release is judged on
the labels it froze, not on today's: a member with labels is `labeled`, an empty one
`reviewed_empty`, and a member the publish consented to as unreviewed is `unreviewed`. The release
and its manifest are only read.

Evidence is the same as the dataset report's. A prediction, negative or ignored region naming a
unit outside the scope is not weighed: it is counted in `outside_scope`, so one predictions file
can be passed to several scoped runs.

**Refusals.** A scope outside the project reads as missing, never as forbidden: there is no
per-person authorization, so another project's or workspace's batch, asset or release is
`BATCH_NOT_FOUND`, `ASSET_NOT_FOUND` or `RELEASE_NOT_FOUND`, and an unknown project is
`PROJECT_NOT_FOUND`.

| Code | When |
| --- | --- |
| `ASSET_NOT_IN_BATCH` | a selection names an asset its batch does not hold |
| `FRAME_OCCURRENCE_NOT_FOUND` | a named occurrence does not exist, is not the scoped asset's, or is not in the selection's batch. These read the same, and the message echoes no id, so a caller cannot tell an unknown occurrence from one of another project |
| `DISCOVERY_SCOPE_NOT_READY` | a draft batch, or an asset scope in a project with no schema |
| `EMPTY_DISCOVERY_SCOPE` | a selection that names nothing. Evidence that names nothing is not refused: it gives an empty report |
| `LABEL_CLASS_NOT_IN_SCHEMA` | an in-scope prediction names a class the scope's schema does not declare, such as a class published after a batch completed |
| `DISCOVERY_SCOPE_STALE` | `expected_schema_version` is not the scope's pin, or `expected_revision` is not its `scope_revision` now |

**The report** is a `ScopedMissingReport`: the `scope` as given (ids sorted and distinct), `mode`,
`project_id`, the `schema_version` checked against, `scope_revision`, `evidence_revision`,
`outside_scope`, and `report`, the [missing-annotation report](#what-a-missing-annotation-report-carries)
of the scope's assets, whose `subject_id` is the asset, batch or release id.

- `scope_revision` is a SHA-256 digest of what was read: the scope, the mode, the batch state, the
  schema version, a release's manifest hash, the units and the occurrences named with the asset
  each belongs to, and for each asset its frame size, how far a person judged it and each
  label's id,
  [revision](annotations.md#keyframes-a-judged-annotation-at-an-occurrence), provenance and
  confidence. It carries no time.
- `evidence_revision` is a SHA-256 digest of the supplied evidence, in any order, and the
  thresholds.

**Repeat runs.** Equal revisions give an equal report, byte for byte, in any input order. A
suggestion a person accepted becomes a label, which matches the prediction on the next run, so it
is gone and `scope_revision` has changed. A suggestion a person rejected comes back unless the
rejection is passed as a negative, which makes it a `reviewed_negative` suggestion; the
`evidence_revision` changes and the `scope_revision` does not. Any change to a label, a review,
the batch state or the pin changes `scope_revision`, and a caller that passes the revision it read
as `expected_revision` is refused with `DISCOVERY_SCOPE_STALE` instead of acting on a stale
answer. Nothing remembers what an earlier run showed.

### Measured on held-out omissions

The selected method is the one above at its default thresholds. No other method was compared.
`tests/kernel/test_missing_annotation_evaluation.py` runs it on a seeded synthetic fixture: no
image content, no real model, no public dataset. The numbers describe that fixture only and say
nothing about a real detector.

- **Labels:** 80 judged assets of 640 × 480, two to four boxes each of classes `car`, `person` and
  `van`, one per 160-pixel grid cell. Every fourth asset also holds a crowd of three same-class
  boxes side by side, neighbours overlapping at IoU 0.29 to 0.54. Ten more assets are confirmed
  empty.
- **Held-out omissions:** 24 labels removed, 8 of them from crowds and 16 elsewhere, never an
  asset's last label. They are the positives.
- **Simulated detector**, which sees every object, held out or not: it misses 5 %; predicts another
  class for 4 % at confidence 0.5 to 0.75, otherwise the right class at a triangular confidence
  over 0.55 to 0.99 (mode 0.9); moves each edge by Gaussian noise (σ 4 % of the side for position,
  5 % in log scale for size); predicts a second box for 10 % of objects at 0.8 times the
  confidence; adds one 30-pixel background box to 30 % of assets at confidence 0.3 to 0.7; and
  fires on a poster in an empty cell of every tenth asset, which is passed as an ignored region.
- **Scoring:** a `missing` suggestion finds a held-out object of its class on its asset at IoU 0.5
  or more, each object at most once, greedily by IoU. Precision is the share of suggestions that
  find one, recall the share of held-out objects found. Suggestions are ranked by score; precision
  at K (K = 24) and average precision (the step-wise area under the precision-recall curve, ties
  retrieved together) read that ranking.

| Settings | Suggested | Found | Found in crowds | Precision | Recall | Precision at 24 | Average precision |
| --- | --- | --- | --- | --- | --- | --- | --- |
| defaults | 45 | 24 of 24 | 8 of 8 | 0.5333 | 1.0 | 0.8333 | 0.9017 |
| `duplicate_iou` 1.0 (no suppression) | 68 | 24 of 24 | 8 of 8 | 0.3529 | 1.0 | 0.6667 | 0.6442 |
| `min_confidence` 0.7 | 20 | 20 of 24 | 7 of 8 | 1.0 | 0.8333 | 0.8333 | 0.8333 |

The test pins these numbers and requires the defaults to reach 0.5 precision, 0.8 recall and 0.75
average precision; a detector that predicts random boxes and classes finds nothing. Suppression
removes 23 same-class duplicate boxes at the defaults without losing a held-out object. Nothing on a confirmed
empty frame and nothing in an ignored region became a `missing` suggestion. What the fixture shows
about the method's limits:

- At the defaults, 18 of the 21 suggestions that find nothing are background boxes scoring 0.5 to
  0.7. The detector's confidence is the only defence against them, and a per-class
  `class_confidence` is the knob; at 0.7 they all go, with 4 held-out objects.
- The other 3 are a labeled object's second box overlapping the first below `duplicate_iou`: the
  label matches one box, and the other is left over.
- A held-out object the detector misses, or names with another class beside a label it then pairs
  with, cannot be suggested. Confidence is not calibrated, so scores from two models are not
  comparable.
- Two real objects of one class overlapping at `duplicate_iou` or more collapse into one prediction
  before matching, so the second is never suggested.

### Verified discovery fixtures

Scoring suggestions against held-out objects needs references nobody doubts and a held-out set the
method never adapted to. `visionset.kernel.domain.discovery_fixtures` states both as a manifest of
values, with no media and no model. It is an SDK module and a script; no REST, CLI or MCP surface
reads it.

- **Provenance:** a fixture is synthetic, with the seed that rebuilds it, or public, with its
  source URL, and always carries a licence. `scripts/build_discovery_fixture.py` writes the
  synthetic one: dense crowds, sparse scenes, small objects and occluded pairs, boxes and polygons,
  with ignored and negative regions. An image's content hash is the SHA-256 of its scene
  description, and the same seed gives the same manifest byte for byte. Masks are supported by the
  model, the generator does not emit them.
- **Partitions and denominators:** each image is `adaptive`, which may feed example banks and
  calibration, or `held_out`, which is only scored. The manifest declares per partition the
  images, references and how many are verified, ambiguous or unverified, and a manifest whose
  declared counts differ from its references is refused. Recall is measured over verified
  references only.
- **Completeness and verification:** a held-out image must be marked complete (every object in it
  is a reference) and may hold no unverified reference. A verified reference names who checked it;
  an `ambiguous` one is never a hit nor a miss.
- **Isolation:** `DiscoveryFixture.assert_isolated()` raises `BenchmarkLeakage` when a held-out and
  an adaptive image share a group, a source or the bytes of an image, the same check the
  [sequence benchmark](performance.md#benchmarking-sequence-auto-labeling) applies to its split.
- **Matching:** the rule is stated once per fixture and passed to `judge(rule, image, class, box,
  geometry)`: class-aware or not, an overlap threshold, and a region cover for ignored and negative
  regions. A mask or polygon reference is measured under its own metric against a prediction of
  the same geometry, and by box IoU against its extent otherwise. A prediction is `ambiguous`,
  outside every denominator, when its best reference is itself ambiguous, when a runner-up
  reference overlaps it within `threshold_band` of the threshold and within `tie_margin` of the
  best, or when its overlap is within `threshold_band` below the threshold. Otherwise it is a
  `match`, `ignored`, `negative` or `unmatched`. A prediction overlapping an ambiguous reference
  below that band is judged like any other, so it can be `unmatched`.

## Review queues

A review queue orders review candidates for a person to look at: which suspect label, suggested
missing object or other task to open first. It ranks only what the caller supplies, under weights
the caller can change, and is read only like the reports above: **every item is a candidate to
review, not a confirmed error**. Nothing is labeled, no asset, batch, job or annotation moves, and
no model runs, so runtime admission stays the explicit step it is wherever predictions are made.
It does not retrain anything and makes no claim about a model trained on what is reviewed.

```python
evidence = review_evidence(suspect=suspect_report, missing=missing_report, reviewed=done)
quality.rank_review_queue(dataset.id, evidence)
quality.rank_review_queue(
    dataset.id,
    evidence,
    ReviewQueueParameters(size=20, weights=ReviewWeights(diversity=2.0), max_per_sequence=3),
    embedding_model=model,
)
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.rank_review_queue(dataset_id, evidence=None, parameters=None, *, embedding_model=None)` |
| REST | `POST /datasets/{id}/review-queue?size=&seed=&...` with body `{"candidates": [...], "suspect_report": REPORT, "missing_report": REPORT, "reviewed": [...], "reopen": [...], "reopen_all": false}` |
| CLI | `visionset dataset review-queue -p PROJECT [--evidence FILE] [--size N] [--seed N] [--reopen KEY ...] [--reopen-all] [--vectors] [--json]` |
| MCP | `get_review_queue(project, candidates?, suspect_report?, missing_report?, reviewed?, reopen?, reopen_all?, size?, seed?, ...)` |

Every surface returns the same queue for the same state, evidence and parameters. The CLI exits 0
whenever the queue was produced; its `FILE` is `{"candidates": [...], "suspect": REPORT,
"missing": REPORT, "reviewed": [...], "reopen": [...]}`, where each `REPORT` is the `--json`
output of `dataset suspect-annotations` or `dataset missing-annotations`. `--vectors`, and
`use_vectors` over MCP and REST, measure diversity with the curated embedding model's stored
vectors. Over REST a malformed report, a repeated key or a `reopen` key that was not reviewed is
422 `VALIDATION_ERROR`.

### What a candidate is

A candidate has a `key` distinct within the evidence (1 to 1,024 characters), a `kind` (any label
of 1 to 64 characters), a `unit_id` (a trunk member's asset id or a frame occurrence of one; anything
else is refused with `ASSET_NOT_IN_DATASET`), a `label_class`, and optionally the `annotation_id`
it is about, a `model`, a `reason`, and its evidence:

- `probabilities`: a **full class distribution**, at least two classes whose probabilities sum to 1
  within 0.001;
- `disagreement`: how strongly the evidence disagrees with what is stored, in [0, 1];
- `confidence`: a model's reported confidence in its own label, in [0, 1].

`review_evidence` builds the evidence from candidates you hold and from what a
[suspect](#suspect-annotations) and a [missing-annotation](#missing-annotations) report list. A
finding becomes a `suspect_class`, `suspect_geometry` or `suspect_duplicate` candidate keyed
`suspect/KIND/MODEL/ANNOTATION/RELATED` (`-` for no model) and a suggestion a `missing` candidate
keyed `missing/MODEL/PREDICTION`; each carries its report's score as `disagreement`, its reason, and
its unit id, so an occurrence keeps its own identity. A `reviewed_negative` suggestion contradicts
what a person stated, so it becomes a `missing_reviewed_negative` candidate that is already
reviewed. Each report lists at most 20 entries: `sources` records every report used with its
exact `count`, how many it `listed` and whether it was `truncated`. For a longer queue, build the
candidates from your own evidence. At most 10,000 candidates and 10,000 reviewed keys are accepted.

### Reviewed candidates and reopening

`reviewed` names the keys a person already reviewed; they are left out of the queue and counted in
`reviewed_excluded`. `reopen` names reviewed keys to queue again, and `reopen_all` reopens every one;
a reopened item says so in `reopened` and its reason. A `reopen` key that was not reviewed is a
validation error. A candidate whose `annotation_id` is no longer stored on its asset was acted on
since its evidence was gathered, or was never one of its labels: it is counted in `gone`, never
queued, so a mistyped id drops its candidate rather than refusing the call.

### How the queue is ranked

The queue is built greedily, at most `size` items. At each step every open candidate gets three
components, each normalized on its own to [0, 1]:

| Component | Raw value | Normalized |
| --- | --- | --- |
| `uncertainty` | the normalized entropy of `probabilities` (`uncertainty=entropy`, the default) or one minus the margin between its top two (`margin`); without a full distribution, the proxy `disagreement`, else one minus `confidence`, else 0 | min-max over the eligible candidates; 0 for all when they are equal |
| `diversity` | the distance to the nearest item already queued: greedy k-center | divided by the largest such distance among the open candidates; 1 for everyone at the first step |
| `coverage` | how many of its class and its group (the sequence it sits in, or its asset when it is in none) the queue does not hold yet | divided by the most any open candidate adds |

The candidate with the highest weighted mean of the three is taken. A tie, after rounding the score
to 9 places, goes to the candidate earlier in a permutation of the keys drawn from `seed`, and the
item says `tied`. `max_per_class` and `max_per_sequence` cap how many items one class or one
sequence may take; a candidate that would pass a cap is not open, and when the caps stop the
queue before `size` the rest are counted in `held_by_quota`.

The distance between two candidates is half the cosine distance of their assets' stored whole-image
vectors under `embedding_model` (`vector`), or the share of asset, class and group they differ in
(`categorical`). The two are not on comparable scales, so one queue uses one of them: vectors only
when every eligible candidate's asset holds a usable one, categorical otherwise. Vectors are read
only for the candidates' assets, and only when there are at most 500; `vector_reason` says why none
were used. A frame
occurrence's sequence is its source; an asset unit's is the source of its first occurrence.

| Parameter | Default | Range |
| --- | --- | --- |
| `size` | 50 | 1 to 500 |
| `weights` (`uncertainty`, `diversity`, `coverage`) | 1, 1, 1 | each 0 to 1,000, at least one above 0 |
| `seed` | 0 | 0 to 2,147,483,647 |
| `uncertainty` | `entropy` | `entropy` or `margin` |
| `max_per_class`, `max_per_sequence` | none | 1 to 10,000 |

A value out of range or not finite, or every weight 0, is refused with
`INVALID_REVIEW_QUEUE_PARAMETERS` before anything is read. None of the defaults is calibrated. Raw
uncertainty is rounded to 9 places before it is normalized, so values equal but for float noise
normalize equally. Each step weighs every open candidate, so the cost grows with `size` times the
number of candidates: seconds, not milliseconds, at 10,000 candidates and a `size` of 500.

### What a review queue carries

`version` (currently 1), `subject_id` (the dataset's id), the `parameters`, a read-only `note`,
`workspace_revision` (a digest of what was read: each candidate's asset, label revision and
sequence, and the vectors used), `evidence_revision` (a digest of the supplied evidence, in any
order), `sources`, `embedding_model`, `vectors` (eligible candidates' assets with a vector) and
`vector_reason`, then the counts `candidates`, `gone`, `reviewed_excluded`, `eligible`,
`reopened`, `queued`, `remaining`, `held_by_quota` and `ties`, `uncertainty_sources` (how many
eligible candidates took each source), and `items`. Equal revisions and parameters give an equal
queue; the queue carries no time.

Each item has its `rank`, `key`, `kind`, `unit_id`, `asset_id`, `annotation_id` with its current
`annotation_revision`, `sequence_id`, `label_class`, `model`, `score` (the weighted mean, rounded
to 4 places), the three `components`, the raw `uncertainty` and its `uncertainty_source`
(`entropy`, `margin`, `disagreement`, `confidence` or `none`), the `distance` to the nearest
earlier item with its `distance_basis`, `adds_class` and `adds_group`, `tied`, `reopened`, a
`reason`, and the candidate's own `evidence` text.

### Measured on a synthetic review pool

The selected method is the one above. `tests/kernel/test_review_queue_evaluation.py` compares four
orderings of one seeded synthetic candidate pool: no image content, no real model, no annotator
and no public dataset. The numbers describe that pool only.

- **Pool:** 12 sequences of 10 frames, each frame with a 16-dimensional unit vector near its
  sequence's centre, two candidates a frame (240), of classes `car`, `person`, `van` and `bike` at
  shares 0.5, 0.25, 0.15 and 0.1. Errors are drawn at a rate of 0.06 by default, 0.45 in six
  seeded hard sequence and class pairs, and 0.7 in one **near-duplicate sequence** whose 20
  candidates are all `car`, whose frames almost coincide, and whose evidence is a near-flat
  distribution; 30 candidates are errors, 9 of them in that sequence. An error cluster is a sequence and class holding an error; there are 14.
- **Simulated evidence:** 40 % of the other candidates carry a four-class distribution whose top
  share is 0.3 to 0.75 for an error and 0.45 to 0.95 otherwise, 40 % a `disagreement` of 0.35 to
  0.95 or 0.05 to 0.8, and 20 % a `confidence` of 0.3 to 0.8 or 0.45 to 0.99, so the evidence
  overlaps.
- **Orderings:** a random order (the mean of 20 seeds), the queue with weights 1, 0, 0
  (uncertainty only), 0, 1, 0 (diversity only), and the defaults 1, 1, 1, all with vectors and
  seed 0.
- **Scoring at K = 20 and 40:** precision at K is the share of the first K that are errors;
  coverage the share of error clusters with an error among them; and **simulated effort per error
  found** prices the first K in order under a made-up cost model, never measured annotator data:
  1 to review an item, 0.5 more when it is in another sequence than the previous one, and 1, 2 or
  3 more to correct a class, a geometry or a missing object. "Near-duplicates" counts items from
  the near-duplicate sequence.

| Ordering | Precision at 20 | Coverage at 20 | Simulated effort per error at 20 | Near-duplicates at 20 | Precision at 40 | Coverage at 40 | Simulated effort per error at 40 | Near-duplicates at 40 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| random (mean of 20 seeds) | 0.1375 | 0.1714 | 12.4545 | 1.95 | 0.135 | 0.3143 | 12.662 | 3.85 |
| uncertainty only (weights 1, 0, 0) | 0.6 | 0.4286 | 3.875 | 12 | 0.45 | 0.5714 | 4.9722 | 18 |
| diversity only (weights 0, 1, 0) | 0.05 | 0.0714 | 31.5 | 1 | 0.075 | 0.2143 | 21.8333 | 1 |
| combined (defaults 1, 1, 1) | 0.4 | 0.5 | 5.8125 | 1 | 0.3 | 0.6429 | 7.0417 | 1 |

The test pins these numbers and the table, requires the combined queue to cover more error clusters
than uncertainty alone and to beat the random order on both precision and coverage, and checks
that a pool whose errors are shuffled away from the evidence loses that precision. What the pool
shows, and what it does not:

- Uncertainty alone spends 12 of its first 20 items on one near-duplicate sequence and finds 6 of
  that sequence's 9 errors, which are one repeated mistake. The combined queue takes one item
  there and spreads over more sequences and classes: higher coverage, lower precision and a higher
  simulated effort per error found. Which trade suits a review depends on whether repeated errors
  are worth finding one by one; the weights are the knob.
- Diversity alone ignores the evidence and does worse than chance on this pool: k-center favours
  frames far from the rest, and errors here are not.
- The uncertainty proxies are mixed on one scale, so a pool whose candidates carry different kinds
  of evidence ranks them against each other as if they were comparable; they are not calibrated.
- The cost model is invented to make the effort column computable. It is not a measurement of any
  annotator, and no learning curve was run, so nothing here says that reviewing in this order
  trains a better model.

## Embedding evidence

The embedding-evidence report says which trunk members carry stored embeddings and which stored
vectors are stale. It is a separate, read-only report beside the quality report, not part of it,
and it neither adds a quality issue nor changes `DatasetStats`. **A stale vector is evidence, not a
defect**: nothing is recomputed, deleted or moved, and a stale vector stays stored, as embedding
always leaves it.

```python
quality.assess_embeddings(dataset.id, model)  # the default region rule
quality.assess_embeddings(dataset.id, model, RegionExtraction(mask_outside=True))
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.assess_embeddings(dataset_id, model, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{id}/embeddings?context_margin=&min_side=&square=&mask_outside=` |
| CLI | `visionset dataset embeddings -p PROJECT [--context-margin F --min-side N --no-square --mask-outside] [--json]` |
| MCP | `get_embedding_evidence(project, context_margin?, min_side?, square?, mask_outside?)` |

The SDK judges against the `EmbeddingModel` it is given; REST, the CLI and MCP judge against the
curated SigLIP 2 model, whose identity is known without loading its weights. The region rule
takes the same four parameters, and the same defaults, as listing an asset's embeddings. An
unknown dataset is `DATASET_NOT_FOUND`.

A vector is **current** when its key is one its asset or one of its annotations would get now
under the model and rule named, the same judgment as listing one asset's embeddings, and
**stale** otherwise. Only that model is judged: a vector of any other model is stale.

### What the evidence carries

`version` (currently 1), `subject_id` (the dataset's id), `model` and `extraction` (what it was
judged against), then:

| Field | Counts |
| --- | --- |
| `assets` | trunk members |
| `assets_current` | members holding at least one current vector |
| `assets_stale_only` | members holding vectors, none current |
| `assets_without` | members holding no vector; the three partition `assets` |
| `regions_eligible` | 2D regions embedding would compute today: on an image a person stands confirmed for, with pixels to crop |
| `regions_current` | eligible regions whose current key is stored |
| `vectors_stored`, `vectors_stale` | stored vectors, and how many of them are stale |
| `provenance` | stored vectors per `model_id`, `revision` and `preprocessing_hash`, sorted by those |
| `stale`, `stale_total`, `truncated` | at most 20 stale vectors sorted by asset id then key, the exact count, and whether the list is cut |

Each stale row has `key`, `asset_id`, `annotation_id` and `occurrence_id` (null for a whole-asset
vector), `kind` and a `reason`, tried in this order:

| Reason | Meaning |
| --- | --- |
| `model_changed` | the vector's model id, revision or preprocessing hash is not the model judged |
| `content_changed` | a whole-asset vector of that model whose key differs. Defensive: an asset's content hash never changes once stored, so no current write path produces it |
| `annotation_gone` | its annotation is deleted, or no longer has a 2D region |
| `occurrence_changed` | its annotation is now observed at another occurrence, or at none |
| `region_changed` | its geometry moved, or the region rule differs from the one it was computed under |

The reason is derived from the stored descriptor alone, with no blob read and no model run. The
region rule a vector was computed under is not stored, so a moved geometry and another rule are
one reason, `region_changed`. Adding a reason or a field does not change `version`; removing,
renaming or re-meaning one does.

### Cost

The report reads descriptors and annotations, never a vector's bytes. It loads every member's asset
record up front, as the other dataset reports do, so its memory grows with the number of members.
It then walks the members in id order, reading descriptors 500 members at a time and one member's
annotations at a time, and keeps at most 40 stale rows between members, so memory does not grow
with the number of annotations or stale vectors. The work does: one annotation read per member, one
observation read per 2D annotation, and one crop computation per region of a confirmed image, so it
takes time in proportion to the trunk's labels. No bound caps either yet; analytics that reuse this
read over large datasets need a bounded query first (#1847). The browser does not show it.

## Embedding outliers

The embedding-outlier report scores the stored vectors of a dataset's trunk against their
neighbours and lists the ones unlike them. It is a separate, read-only report beside the quality
report, not part of it: **an outlier is a signal, not a confirmed defect**. A rare but valid scene
(the only snow frame, the one night drive) is exactly what it finds, so nothing refuses, rejects,
removes or relabels anything on one, and every row has severity `info`.

```python
quality.assess_embedding_outliers(dataset.id, model)  # the defaults below
quality.assess_embedding_outliers(dataset.id, model, OutlierParameters(k=10))
quality.assess_embedding_outliers(dataset.id, model, kind=EmbeddingSubjectKind.REGION)
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.assess_embedding_outliers(dataset_id, model, parameters=None, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{id}/outliers?kind=&method=&k=&max_lof=&max_knn_distance=&context_margin=&min_side=&square=&mask_outside=` |
| CLI | `visionset dataset outliers -p PROJECT [--kind asset\|region] [--method lof\|knn] [--k N] [--max-lof X] [--max-knn-distance X] [--json]` |
| MCP | `get_embedding_outliers(project, kind?, method?, k?, max_lof?, max_knn_distance?, ...)` |

All four return the same report for the same state and parameters; the CLI exits 0 whenever the
report was produced. As with [embedding evidence](#embedding-evidence), the SDK judges against the
`EmbeddingModel` it is given, whose revision must be pinned, and REST, the CLI and MCP against the
curated SigLIP 2 model. It runs no model: vectors must already be stored, by embedding the dataset
first.

### Which vectors are judged

A vector is judged only when it is **current**: its key is the one its asset, or its region,
would get now under the model and the region rule named, the judgement embedding evidence makes.
`kind=asset` (the default) judges whole-image vectors among themselves; `kind=region` judges
region vectors among themselves, under the region rule's four parameters. The two are never mixed.
A stale vector of that kind is counted in `stale` and never judged, and a current vector that
cannot be compared (all zero, or of a dimension fewer vectors have) is counted in `unusable`.

### How a vector is scored

Distances are cosine distances, one minus the cosine of the angle between two vectors, so 0 for
the same direction and 2 for opposite ones; length does not matter. Every pair is compared, in pure
Python, and each vector's `k` nearest neighbours are taken by distance, then by subject id, so a
tie is broken the same way everywhere. Two scores are computed for every vector:

- **`knn_distance`**: the mean distance to its `k` nearest neighbours. It measures how far a vector
  is from the rest, in absolute terms.
- **`lof`**, the Local Outlier Factor: the mean local density of its neighbours divided by its own,
  where a local density is the inverse of the mean reachability distance to the `k` nearest
  neighbours. About 1 means as dense as its neighbourhood; well above 1 means sparser than its
  neighbours are. A floor of 1e-10 keeps the density of exact duplicates finite, but not small:
  see the duplicates limit below. LOF has no upper bound, and values in the millions occur.

`method` chooses which score flags; both are always reported, and `score` is the one that flagged.

| Parameter | Default | Range |
| --- | --- | --- |
| `method` | `lof` | `lof` or `knn` |
| `k` | 5 | 1 to 50 |
| `max_lof` | 1.5 | 1 to 100 |
| `max_knn_distance` | 0.5 | 0 to 2 |

Every parameter is optional; an omitted one takes its default. A value out of range or not finite
is refused with `INVALID_OUTLIER_PARAMETERS` (422 over REST), and no vector is read before the
parameters are validated; a `method` or
`kind` outside its vocabulary is a validation error. `lof` is the default because the
[evaluation](#evaluation-protocol) found that it flags outliers in tight and diffuse
neighbourhoods alike, while a fixed `max_knn_distance` either misses an outlier beside a tight
group or flags the members of a diffuse one, and a good value depends on the embedding model.

### When nothing is judged

`status` says whether anything was judged:

| `status` | When | Flags |
| --- | --- | --- |
| `judged` | at least `k + 1` comparable vectors, and at most 500 current ones | as scored |
| `not_enough_vectors` | fewer than `k + 1` comparable vectors | none |
| `too_many_vectors` | more than 500 current vectors | none, and no vector is read |

A group too small to judge is never flagged: every vector needs `k` neighbours, and with fewer the
scores would describe the group, not a vector. `reason` says which case it was and is null when
`status` is `judged`.

### What the report carries

`version` (currently 1), `evidence_version` (the [embedding evidence](#embedding-evidence)
version whose currency rule chose the vectors), `subject_id` (the dataset's id), `model`, `kind`,
`extraction` and `parameters` (what it was judged against), `status`, `reason`, `current`,
`stale`, `unusable`, `compared` (the vectors judged; 0 unless `judged`), `digest` (a SHA-256 of the
sorted subjects and keys compared, so a rerun can tell the same input from a changed one),
`flagged` (exact), `outliers`, `truncated` and `limits`. Each outlier has `asset_id`,
`annotation_id` and `occurrence_id` (null for a whole-image vector; a region keeps the occurrence
it is observed at), `key`, `severity` (always `info`), `score`, `knn_distance`, `lof` (each rounded
to 4 places) and a `reason` naming the score, the threshold and that it is a signal. At most 20
outliers are listed, highest score first, then by asset id, annotation id and key; the report
carries no time, so the same vectors and parameters give the same bytes. Adding a field does not
change `version`; removing, renaming or re-meaning a field, a score or a status does.

### Limits

- **At most 500 vectors per call, by design for now.** Every pair is compared by brute force in
  pure Python, so the time grows with the square of the vectors: 500 vectors of 768 dimensions
  take about 2.5 seconds of scoring on a laptop, besides reading them. Above the bound the call
  answers `too_many_vectors` rather than sampling, so no result silently covers part of a dataset.
  A bounded nearest-neighbour index is what would lift it.
- **A signal, not a verdict.** Under `lof`, a rare but valid scene with fewer than `k` members of
  its own is flagged, because nothing nearby resembles it (18 of 27 such members in the
  [evaluation](#evaluation-protocol)); one with at least `k + 1` close members is usually not.
  Raising `k` makes larger rare groups look like outliers too. `knn` at its default flagged none
  of those 27.
- **Exact duplicates inflate their near-twins.** When `k` or more vectors are identical, as the
  vectors of `DUPLICATE_CONTENT` assets are, their local density is almost infinite, so a
  vector that is merely close to them gets a LOF in the millions and outranks a real outlier,
  however small its `knn_distance`. Read the quality report's `DUPLICATE_CONTENT` first, or
  remove the duplicates, before reading the list, and look at `knn_distance` beside `lof`.
- **Evaluated at 32 dimensions only.** The defaults were evaluated on 32-dimensional synthetic
  vectors; in low-dimensional embeddings they may flag more.
- **Only as good as the embedding model.** Two images the model maps close together are
  neighbours whatever they show.
- The browser does not show it.

## Embedding uniqueness and representativeness

The uniqueness and representativeness report scores the stored vectors of a dataset's trunk two
ways, independently, and says which vectors are rare and which are typical. It is a separate,
read-only report beside the quality report and the [embedding outliers](#embedding-outliers):
**rarity is not a defect**. A rare vector is often exactly the unusual scene a dataset should
keep, so every row has severity `info`, nothing refuses, rejects, removes or relabels anything on
a score, and nothing is ever suggested for deletion. Every default below is uncalibrated: it was
chosen to be reasonable, not fitted to real data.

```python
quality.assess_embedding_representativeness(dataset.id, model)  # the defaults below
quality.assess_embedding_representativeness(
    dataset.id,
    model,
    RepresentativenessParameters(group_by=RepresentativenessGrouping.LABEL_CLASS),
    kind=EmbeddingSubjectKind.REGION,
)
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.assess_embedding_representativeness(dataset_id, model, parameters=None, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{id}/representativeness?kind=&k=&clusters=&min_group_size=&coverage_radius=&seed=&group_by=&context_margin=&min_side=&square=&mask_outside=` |
| CLI | `visionset dataset representativeness -p PROJECT [--kind asset\|region] [--group-by none\|label_class] [--k N] [--clusters N] [--min-group-size N] [--coverage-radius X] [--seed N] [--json]` |
| MCP | `get_embedding_representativeness(project, kind?, k?, clusters?, min_group_size?, coverage_radius?, seed?, group_by?, ...)` |

All four return the same report for the same state and parameters; the CLI exits 0 whenever the
report was produced. The model rules are those of [embedding outliers](#embedding-outliers): the
SDK scores against the `EmbeddingModel` it is given, whose revision must be pinned, and REST, the
CLI and MCP against the curated SigLIP 2 model. It runs no model: vectors must already be stored.

### Which vectors are scored, and in which group

Currency, `kind`, `stale` and `unusable` mean what they do for embedding outliers: only current
vectors of one kind are scored, a stale one is counted and never scored, and a vector that cannot
be compared (all zero, or of a dimension fewer vectors have) is counted in `unusable`.

`group_by=none` (the default) scores all the vectors as one group. `group_by=label_class` scores the
region vectors of each annotation class among themselves, so a class is judged against its own
members only; it needs `kind=region`, because a whole-image vector has no single class, and
`kind=asset` with `group_by=label_class` is refused with `INVALID_REPRESENTATIVENESS_PARAMETERS`. Every
group is judged separately and by the same minimum-size rule. The report lists at most 20 groups,
largest first, and `groups_total` is exact.

**Missing embeddings.** `missing` counts the members that hold no current vector under the model:
every asset of the dataset without one for `kind=asset`, and every confirmed 2D region without one
for `kind=region`. It is reported for the whole report and for each group (a region's group is its
class), including a group with nothing to score, so a class that was never embedded shows up as
missing rather than not at all.

**Split and sequence are not offered.** A split exists only on a published release, and this
report reads the trunk, so it has none to group by. A sequence is a source's frame occurrences,
which the services this report reads through do not expose for a set of assets, and one asset can
sit in several sequences; grouping by either would have to be invented. They are not.

### How a vector is scored

Distances are cosine distances, as for [embedding outliers](#embedding-outliers), computed
pairwise in pure Python over the group's unit-normalised vectors.

- **`uniqueness`** is the mean distance to the vector's `k` nearest other vectors (ties by distance,
  then by subject order), from 0 to 2. Higher is rarer. A vector with `k` or more identical twins
  scores 0; one with fewer than `k` twins is nearer 0 than a lone vector but not 0.
- **`representativeness`** comes from a seeded spherical k-means. The group's unit vectors are
  clustered; each cluster's **medoid** is the member with the smallest mean distance to the cluster's
  members (ties by subject order), and a vector's representativeness is `1 - d / 2`, where `d` is
  its cosine distance to its own cluster's medoid. It runs from 0 to 1, higher is more typical, and
  the medoid scores 1. The row carries its `cluster`.
- **`coverage`** of a group is the share of its vectors within `coverage_radius` of some medoid.

The two are defined separately: a vector can be unique and well represented (a lone vector that
seeds a cluster of one is its own medoid, so it scores 1 for representativeness and still ranks
first for uniqueness), and a typical vector can be far from its medoid in a diffuse cluster. Read
them side by side.

**The clustering is deterministic.** Vectors are ordered by subject name. Centres are seeded by
k-means++ from a SplitMix64 stream started afresh from `seed` for each group (the state is `seed`;
each draw adds `0x9E3779B97F4A7C15` to it modulo 2^64, then takes `z = (z ^ z>>30) * 0xBF58476D1CE4E5B9`,
`z = (z ^ z>>27) * 0x94D049BB133111EB`, each modulo 2^64, and returns `z ^ z>>31`; the first draw for seed 0 is
`0xe220a8397b1dcdaf`). A draw below a bound `n` is the output modulo `n`, and a draw in [0, 1) is the
output shifted right by 11 bits, over 2^53. The first centre is drawn uniformly, each
next with weight proportional to the squared distance to the nearest chosen one; when every
remaining vector duplicates a chosen one, the lowest unchosen position is taken. Then at most 30
rounds of Lloyd's algorithm: each vector goes to the centre of highest cosine (the lower centre on
a tie), and each centre moves to the normalised sum of its members, keeping its old position when
that sum is zero. A centre left with no members is moved to the vector farthest from its own
centre, once per vector; a cluster still empty after the last round is dropped, so fewer clusters
than asked can come back (identical vectors always make one). Clusters are numbered by their
lowest-named member. The same vectors, parameters and `seed` give the same bytes; another seed may
give another partition.

Each cluster reports `id`, `size`, `share` of the group, its `medoid` (a row like the others) and
`mean_distance`, the mean over its members of the distance to the medoid. A small cluster is a
**minority**, reported with its size and share and never flagged. Each group lists its
`most_unique` rows (highest uniqueness first) and its `least_represented` rows (lowest
representativeness first), then by subject order, at most 20 each; `truncated` says a list was cut.
Each row carries `asset_id`, `annotation_id` and `occurrence_id` (null for a whole-image vector),
`key`, `severity` (always `info`), both scores rounded to 4 places, `cluster` and a `reason`.

| Parameter | Default | Range |
| --- | --- | --- |
| `k` | 5 | 1 to 50 |
| `clusters` | `min(8, compared // min_group_size)` per group | 1 to 50; capped at the group's size |
| `min_group_size` | 5 | 2 to 500 |
| `coverage_radius` | 0.3 | 0 to 2 |
| `seed` | 0 | 0 to 2147483647 |
| `group_by` | `none` | `none` or `label_class` |

Every parameter is optional. A value out of range or not finite is refused with
`INVALID_REPRESENTATIVENESS_PARAMETERS` (422 over REST), and no vector is read before the
parameters are validated; a `group_by` or `kind` outside its vocabulary is a validation error.

### When nothing is scored

A group needs at least `max(min_group_size, k + 1)` comparable vectors, so each vector has `k`
neighbours and a cluster has company. A smaller group is not scored: its `status` is
`not_enough_vectors` with a `reason`, and it has no clusters, no coverage and no rows. At the top,
`status` is:

| `status` | When | Scores |
| --- | --- | --- |
| `judged` | at least one group was scored, and there are at most 500 current vectors | per group |
| `not_enough_vectors` | no group had enough comparable vectors | none |
| `too_many_vectors` | more than 500 current vectors | none, and no vector is read |

### What the report carries

`version` (currently 1), `evidence_version`, `subject_id`, `model`, `kind`, `extraction` and
`parameters` (what it was scored against), `status`, `reason` (null when `judged`), `current`,
`stale`, `unusable`, `compared` (the vectors of the groups that were scored), `missing`, `digest`
(a SHA-256 of the sorted subjects and keys compared), `groups_total`, `groups`, `truncated` and
`limits`. Each group has `label` (the class, null when not grouped), `status`, `reason`,
`compared`, `missing`, `coverage` (null unless scored), `clusters`, `most_unique`,
`least_represented` and `truncated`. The report carries no time. Adding a field does not change
`version`; removing, renaming or re-meaning a field, a score or a status does.

### Limits

- **Every default is uncalibrated.** `k`, the cluster count, `min_group_size` and
  `coverage_radius` are reasonable starting points on synthetic data (see
  [Evaluation protocol](#evaluation-protocol)), not measured on real embeddings, whose distances
  depend on the model. Treat the scores as a ranking to look at, not a threshold to act on.
- **The number of clusters must be chosen.** The default is a function of the group's size, not
  of its structure, and fewer clusters than the data has hide a minority: with the minority scene of
  the evaluation below left out of the count, no medoid fell in it. Raise `clusters`, or read the
  `most_unique` rows, which do not depend on it.
- **Spherical clusters are assumed.** k-means partitions by nearest centre, so elongated or
  nested groups are cut arbitrarily, and the medoid of such a cluster can be far from many of its
  members.
- **The partition depends on the seed.** It is the same for the same seed, and may differ for
  another; `seed` is a parameter so a run can be repeated, not a claim that one partition is right.
  An isolated vector can seed a cluster of its own, becoming its own medoid and scoring 1 for
  representativeness, so a `least_represented` list can miss it; `most_unique` finds it.
- **Class grouping is of region vectors only**, and a class with fewer than the minimum is listed
  and not scored. Grouping by split or sequence is not offered, for the reasons above.
- **At most 500 vectors per call, by design for now**, as for embedding outliers: every pair is
  compared in pure Python, and the clustering adds a few passes over the vectors. 500 vectors of
  768 dimensions take about 3 seconds of scoring on a laptop with the default clusters, besides
  reading them, and a little more with 50 clusters. Above the bound the call answers
  `too_many_vectors` rather than sampling.
- **Exact duplicates** weigh on every score: they have uniqueness 0, and a large duplicated group
  pulls a medoid. Read the quality report's `DUPLICATE_CONTENT` first.
- **Only as good as the embedding model**, and the browser does not show it.

## Embedding subsets

The subset preview recommends a diverse, representative subset of a dataset's stored vectors under
a budget, for a person to review. It is a read-only report beside the
[uniqueness and representativeness](#embedding-uniqueness-and-representativeness) report, and
**only a preview**: the dataset is never changed, nothing is deleted, moved or reassigned to a
split, and no call offers to apply the subset. Applying it, if ever, is a separate action a person
takes on purpose, and every report says so in `preview` and `note`. Every default below is
uncalibrated: chosen to be reasonable on synthetic data, not fitted to real embeddings.

```python
quality.preview_embedding_subset(dataset.id, model, SubsetParameters(budget=50))
quality.preview_embedding_subset(
    dataset.id,
    model,
    SubsetParameters(budget=50, method=SubsetMethod.FACILITY, min_per_class=2, max_per_class=10),
    kind=EmbeddingSubjectKind.REGION,
)
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.preview_embedding_subset(dataset_id, model, parameters, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{id}/subset?budget=&kind=&method=&seed=&min_per_class=&max_per_class=&context_margin=&min_side=&square=&mask_outside=` |
| CLI | `visionset dataset subset -p PROJECT --budget N [--kind asset\|region] [--method kcenter\|facility] [--seed N] [--min-per-class N] [--max-per-class N] [--json]` |
| MCP | `get_embedding_subset(project, budget, kind?, method?, seed?, min_per_class?, max_per_class?, ...)` |

All four return the same report for the same state and parameters; the CLI exits 0 whenever the
preview was produced. The model rules are those of [embedding outliers](#embedding-outliers): the
SDK chooses among the vectors of the `EmbeddingModel` it is given, whose revision must be pinned,
and REST, the CLI and MCP among those of the curated SigLIP 2 model. It runs no model: vectors must
already be stored.

### Which vectors are chosen among

Currency, `kind`, `stale` and `unusable` mean what they do for
[embedding uniqueness and representativeness](#which-vectors-are-scored-and-in-which-group): only
current vectors of one kind are chosen among, a stale one is counted and never chosen, and one that
cannot be compared is counted in `unusable`. `missing` counts the members that hold no current
vector under the model (every asset without one for `kind=asset`, every confirmed 2D region without
one for `kind=region`), so a dataset that was only partly embedded says how much the preview could
not see. A subject is a vector: for regions it is one annotation, and a pick names its `asset_id`,
`annotation_id`, `occurrence_id` and `key`.

### How a subset is chosen

Distances are cosine distances over unit-normalised vectors, computed pairwise in pure Python as
for [embedding outliers](#embedding-outliers). Vectors are ordered by subject name, every tie goes
to the earlier one, and `budget` subjects are chosen one at a time:

- **`kcenter`** (the default) is farthest-first traversal. The first centre is drawn from `seed`
  (the SplitMix64 stream described under
  [representativeness](#embedding-uniqueness-and-representativeness): a draw below `n` is the output modulo `n`, over the
  eligible subjects in name order), and each next is the subject whose distance to the nearest
  chosen one is largest.
- **`facility`** is greedy facility location. The similarity of two subjects is `1 - d / 2`; a
  subject is covered by its most similar chosen one, and each next pick is the subject that adds the
  most total coverage. It is evaluated lazily, which gives the same picks as scanning every
  candidate every time. It is deterministic and ignores `seed`.

The same vectors, parameters and `seed` give the same picks, whatever order the vectors came in.

**Class constraints** apply to region vectors, by the class of each annotation. They are enforced in
two phases. While any class is owed picks, only the members of owed classes compete, still by the
method's own criterion; then everyone under the cap competes until the budget is spent.

- `min_per_class` is **rare-class protection**: every class gets at least this many picks, or all of
  its members when it has fewer, in which case the class is reported `short`. The default is 1 for
  region vectors, so no class is dropped from the preview; it also refuses a budget smaller than
  the number of classes, which `min_per_class=0` (allowed) turns off.
- `max_per_class` caps the picks of any one class.

Whole-image vectors have no single class, so `kind=asset` with either constraint is refused with
`INVALID_SUBSET_PARAMETERS`; it has no class default either, and `min_per_class` reads as null.

**Constraints are never relaxed silently.** A request the vectors cannot satisfy is refused with
`INVALID_SUBSET_PARAMETERS` (422 over REST, exit 1 on the CLI), and the message names the constraint
and the numbers it was judged against: `budget=40 is more than the 9 comparable vectors`,
`min_per_class=2 over 3 class(es) needs 6 picks, more than budget=3`, `max_per_class=2 over 3
class(es) allows 6 picks, fewer than budget=8`, or `min_per_class=4 is above max_per_class=2`.
Nothing is read before the parameters and the kind are validated.

**Split and sequence constraints are not offered.** A split exists only on a published release,
and this report reads the trunk, so it has none to constrain. A sequence is a source's frame
occurrences, which the services this report reads through do not expose for a set of assets, and one
asset can sit in several sequences; a sequence constraint would have to be invented. Frames of one
sequence are near-duplicates of each other, so the redundancy measured below is the nearest thing to
one.

| Parameter | Default | Range |
| --- | --- | --- |
| `budget` | required | 1 to 500 |
| `method` | `kcenter` | `kcenter` or `facility` |
| `seed` | 0 | 0 to 2147483647 |
| `min_per_class` | 1 for `region`, none for `asset` | 0 to 500; at most `max_per_class` |
| `max_per_class` | none | 1 to 500 |

A value out of range is refused with `INVALID_SUBSET_PARAMETERS` before any vector is read.

### When nothing is chosen

`status` is `judged` when `budget` subjects were chosen, `not_enough_vectors` when no vector can be
compared (nothing is chosen, with a `reason`), and `too_many_vectors` when more than 500 current
vectors exist, in which case none is read and nothing is chosen. A budget above the comparable
vectors is not a status: it is refused as above.

### What the report carries

`version` (currently 1), `evidence_version`, `subject_id`, `model`, `kind`, `extraction` and
`parameters` (with the class minimum resolved: null for `asset`), `preview` (always true), `note`,
`status`, `reason`, `current`, `stale`, `unusable`, `compared`, `missing`, `digest` (a SHA-256 of
the sorted subjects and keys compared), `selected`, `picks`, `classes`, `quality` and `baselines`.

Each pick, in the order it was chosen, has `asset_id`, `annotation_id`, `occurrence_id`, `key`,
`label_class` (null for whole-image vectors), `rank` from 1, `distance` (the cosine distance to the
nearest subject chosen before it, null for the first, rounded to 4 places) and a `reason`. All the
picks are listed: there are at most `budget`, which is at most 500. `classes` lists every class
among the compared region vectors with its `members`, `selected` and `short`, those `short` first.
The report carries no time. Adding a field does not change `version`; removing, renaming or
re-meaning a field, a score or a status does.

`quality` measures the selection, and `baselines` two samples of the same size drawn from a stream
of the same `seed` that is distinct from the selection's (the seed with a fixed salt), so they are
deterministic yet never replay the selection's draws: `random`, and among region vectors `stratified`, which gives
each class its proportional share (largest remainders, ties by class name). Each has:

- `coverage_radius`, the largest distance from any compared vector to the nearest member (lower is
  better; k-center minimises it greedily);
- `mean_distance`, the mean of those nearest distances;
- `classes_selected` of `classes_present`;
- `redundancy`, the share of the set with another member within a cosine distance of 0.1 (lower is
  better).

### Limits

- **Every default is uncalibrated.** The radius of 0.1 for redundancy, `kcenter` as the method and a
  class minimum of 1 are starting points evaluated on synthetic data (see
  [Evaluation protocol](#evaluation-protocol)), not measured on real embeddings, whose distances
  depend on the model.
- **K-center is outlier-sensitive.** Farthest-first reaches the most isolated vectors first, so
  rare scenes, and anything that is an artefact of the model or the data, are picked early: in the
  evaluation, 5 of the 12 injected outliers were among a budget of five picks. It protects coverage,
  not typicality. Pair it with the [outliers](#embedding-outliers) report and review the picks.
- **Facility location trades diversity for typicality.** It goes where the data is, so it has lower
  mean distances and, on the evaluation, picks neighbours of what it already holds (higher
  redundancy). Its cost is quadratic in the vectors per
  pick before the lazy evaluation, so it is bounded by the same 500 vectors.
- **A preview is not a split.** The subset says which vectors stand for the rest under one model; it
  does not know which images are leaked, labelled wrongly or duplicated. Read the quality report
  first.
- **At most 500 vectors per call, by design for now.** The pairwise distances dominate: 500 vectors
  of 768 dimensions take about 3 seconds on a laptop with either method and any budget up to 500,
  besides reading them, and about 17 MiB beyond the vectors themselves. Above the bound the call
  answers `too_many_vectors` rather than sampling.
- **Class constraints are of region vectors only**, and split and sequence constraints are not
  offered, for the reasons above.
- **Exact duplicates** are legitimate picks when the budget outruns the distinct vectors, and `distance`
  is then 0. Read the quality report's `DUPLICATE_CONTENT` first.
- **Only as good as the embedding model**, and the browser does not show it.

## Similarity search

Similarity search ranks a dataset's images, or regions, by how near their stored embeddings are to
one asset or region that is already embedded. It is read-only: it runs no model, reads no weights,
uploads nothing and changes no annotation, embedding or other row. It is the query surface of
[the exact vector index](architecture/decisions/a-vector-index-is-an-exact-scan-over-stored-embeddings.md).
A search by an English description instead of an embedded subject is [text search](#text-search),
the one form that runs a model.

```python
from visionset.kernel.domain import SimilarityQuery, SimilaritySubject
from visionset.kernel.services import VectorIndexService

query = SimilarityQuery(subject=SimilaritySubject(asset_id=asset.id), limit=20)
page = VectorIndexService(workspace).search(project.id, query, model)
```

| Surface | Call |
| --- | --- |
| SDK | `VectorIndexService.search(project_id, SimilarityQuery, model)` |
| REST | `POST /projects/{id}/embeddings/search` with `asset_id` or `annotation_id` (and `occurrence_id`), `release_id`, `filters`, `exclude_self`, `limit`, `cursor` and the four region-rule fields |
| CLI | `visionset embed search -p PROJECT --asset ID \| --annotation ID [--occurrence ID] [--release TAG] [--class C] [--geometry G] [--split S] [--include-self] [--limit N] [--cursor C] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]` |
| MCP | `search_similar(project, asset_id? \| annotation_id?, occurrence_id?, tag?, classes?, geometry_kinds?, splits?, exclude_self?, limit?, cursor?, ...)` |

The SDK searches the vectors of the `EmbeddingModel` it is given; REST, the CLI and MCP search the
vectors of the curated SigLIP 2 model, whose identity is known without loading its weights.

### The subject

A search names its subject **by reference only**: an asset of the project, or an annotation of
it, whose own **current** stored vector under the model is the query vector. A vector is current
as [embedding evidence](#embedding-evidence) judges it. A subject with no current vector, never
embedded or stale, is `EMBEDDING_NOT_FOUND`: embed it first. An image or crop that is not in the
project cannot be a subject; running the model on outside bytes is a separate decision.

The search is **same-kind**: an asset subject is compared with whole-image vectors, and an
annotation subject with region vectors under the region rule given (the four parameters of
embedding, with its defaults). There is no cross-kind search. `occurrence_id`, when given, is a
check that the annotation is observed at that frame occurrence now; another is `EMBEDDING_INVALID`,
and so is an annotation with no region of pixels, such as a classification tag. The subject need
not be in the scope it searches.

### Candidates, filters and scores

The candidates are the scope's: the project's dataset trunk by default, or a release's images
(`release_id`, `--release TAG`, `tag`). Filters take the analytics filter shape and are applied
**before ranking**, so a filtered-out vector never appears and never takes a place on a page:

| Filter | Asset search | Region search |
| --- | --- | --- |
| `classes`, `geometry_kinds` | the image holds at least one label the filter admits | the region's own annotation is of that class and kind |
| `splits` | the image is in one of those folds; a release published with a split recipe only | refused |

`exclude_self` (default true; `--include-self` turns it off on the CLI) drops the subject's own
asset from an asset search and the subject's own vector from a region search.

A **region search over a release is refused** with `EMBEDDING_INVALID`: the index holds the
regions of the project's current annotations, and a release's labels are a frozen copy that may
differ, so a region hit could not be said to belong to the release. Search a release by asset, or
search the dataset's regions. A split filter over the dataset's trunk, or over a release published
without a split recipe, is `EMBEDDING_INVALID`, as analytics reports such a scope as having no
folds: folds exist only on a release published with a split recipe, and since a region search over
a release is refused, filter by split in an asset search of such a release.

The **score** is the cosine of the two stored `float32` vectors in `[-1, 1]`; **higher is
closer**, and 1 is the same direction. It is exact: search is the exact scan, so it is its own
oracle and no approximate-index recall applies. **Ties** fall by asset id, annotation id and
occurrence id ascending, an absent id first, then the embedding key, so arrival order never
decides. A region observed at two frame occurrences of one image is two hits, each naming its
`occurrence_id`.

### What a result carries

`identity` and `version` of the index that ranked (`VECTOR_INDEX_VERSION`, 1), `metric`
(`cosine`), `score` (a one-line statement of the score's meaning), `model`, `extraction` (the
region rule, null for an asset search), `subject_kind`, `scope` and its `evidence_revision`, then
`size` (current vectors indexed; the index is built for the call from current vectors only, so a
stale vector is never in it), `considered` (those the scope, filters and `exclude_self` let
through), `hits` (each with `key`, `asset_id`, `annotation_id`, `occurrence_id` and `score`, best
first) and `next_cursor`.

### Pages and cursors

`limit` is 1 to 200, default 50; a value outside is `VALIDATION_ERROR`. A page reaching rank
1,000 carries no cursor: a search pages to depth 1,000 and no further. A cursor is bound to the
subject, scope, filters, `exclude_self`, region rule, model and `limit`; one used with anything
else, malformed or altered, is `ANALYTICS_TOKEN_INVALID`. Filters are compared as sets, so naming
the same classes in another order, or one twice, keeps a cursor valid. It is also bound to the index identity
and the scope's evidence revision when it was issued, so a vector embedded or removed, or a label
whose class, geometry or review changed, makes it `ANALYTICS_SELECTION_STALE`: search again. The
pages of one search, read with unchanged evidence, concatenate to the one big page.

### Intended limits

- **By reference only.** No search by an uploaded or arbitrary image, and no query by a vector;
  the one other subject is a [text](#text-search).
- **Same-kind only.** No asset-to-region or region-to-asset search.
- **No region search over a release.** Search a release's images by asset.
- **The index is built for every call.** Nothing is cached and no hidden state is kept: each
  search reads every current vector of the model, ranks and drops the index. On one machine
  ([performance](performance.md#similarity-search)) a search took about 0.4 s at 1,000 asset vectors
  and about 4 s at 10,000 (medians) over a trunk whose images carry one box each; a trunk with more
  labels per image pays more, as the scope's evidence reads one annotation list per member and
  judges every label against the filters. 100,000 was not measured through the service, and a
  region search was not measured. The cost grows linearly with the project's vectors and the scope's
  members, whatever `limit` asks for.
- **Depth 1,000.** Pages stop at rank 1,000.
- **Exact only.** No approximate index; a later one would be measured against this search, as
  [near-duplicate analytics](analytics.md#comparing-a-large-scopes-vectors) asks of one too.

## Text search

Text search ranks a dataset's images, or regions, by how near their stored embeddings are to an
English description. It is [similarity search](#similarity-search) with a text subject: the same
candidates, scope, filters, score, ties, pages, cursors and result, with the text echoed. It is
read-only: the text tower of the one admitted image/text encoder encodes the query once, in memory;
nothing is uploaded, stored or logged, and no annotation, embedding or other row changes.

```python
from visionset.inference import text_session
from visionset.kernel.domain import SimilarityQuery
from visionset.kernel.services import VectorIndexService

query = SimilarityQuery.checked(text="two red cars on a wet road", limit=20)
with text_session() as encoder:
    page = VectorIndexService(workspace).search(
        project.id, query, encoder.pair.image, encoder=encoder
    )
```

| Surface | Call |
| --- | --- |
| SDK | `VectorIndexService.search(project_id, SimilarityQuery.checked(text=..., kind=...), model, encoder=...)`; `visionset.inference.text_session()` holds the curated encoder |
| REST | `POST /projects/{id}/embeddings/search` with `text` and, optionally, `kind` (`asset` or `region`), beside the other search fields |
| CLI | `visionset embed search -p PROJECT --text TEXT [--regions] [...the other search options]` |
| MCP | `search_similar(project, text, kind?, ...)` |

REST, the CLI and MCP search the curated SigLIP 2 model's vectors with that checkpoint's own text
tower; the SDK searches the vectors of the `EmbeddingModel` it is given with the encoder it is given.

### Supported model matrix

| Encoder | Image vectors its text is compared with | Text side | Text search |
| --- | --- | --- | --- |
| `google/siglip2-base-patch16-224` at `75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2`, admitted | the curated embedder's: that checkpoint and revision under its image preprocessing hash | the same checkpoint's text tower and Gemma tokenizer, `tokenizer.json` pinned by its SHA-256 in the curated manifest | supported, English |
| the same checkpoint, admission not `admitted` | none | none | refused, `TEXT_ENCODER_UNSUPPORTED` |
| any other checkpoint or revision: other SigLIP 2 sizes, NaFlex variants, SigLIP 1, CLIP and the rest | none | none | refused, `TEXT_ENCODER_UNSUPPORTED` |

An encoder names its pair: the text side's identity (model id, revision and a text preprocessing
hash) and the image `EmbeddingModel` its text lands in. A search refuses, **before anything is
read or run**, an encoder that is not admitted or whose image side is not exactly the model of the
vectors searched, the same model id, revision and image preprocessing hash: incompatible spaces are
never compared. The curated encoder refuses another checkpoint at construction, before any file is
read. Admitting another pair is a model admission with its own evaluation, never a setting.

### The query contract

| Input | Answer |
| --- | --- |
| English text, trimmed, 1 to 300 characters and at most 64 tokens | searched |
| blank once trimmed, longer than 300 characters, or more than 64 tokens of the checkpoint's tokenizer, end-of-sequence included | `TEXT_QUERY_INVALID`; never truncated |
| anywhere in the text, leading and trailing included: a control character (Unicode `Cc`: NUL, tab, newline, escape and the rest), a format character (`Cf`: zero-width spaces and joiners, the byte-order mark, bidirectional marks and overrides), a line or paragraph separator (`Zl`, `Zp`) or a lone surrogate | `TEXT_QUERY_INVALID`; never trimmed away |
| not a string | `TEXT_QUERY_INVALID` in the SDK; `VALIDATION_ERROR` over REST and MCP, whose fields are typed |
| `text` beside `asset_id`, `annotation_id` or `occurrence_id`, or `kind` without `text` | `EMBEDDING_INVALID` |
| a language other than English | searched, not detected and not refused: the checkpoint was trained on multilingual data, but no other language was measured here, so its results are **unverified** |

The 300-character bound is checked first, without the tokenizer; the 64-token window is counted
by the checkpoint's own tokenizer once the encoder is loaded, after the project, scope and cursor
are checked. Missing weights are `INFERENCE_CONNECTION_NOT_SET_UP`; nothing downloads.

### How a text is encoded

Whitespace runs collapse to one space and the text is lower-cased, as SigLIP 2 was trained on
lower-cased text and its tokenizer does not lower-case. **No prompt template** is applied: zero-shot
classification wraps a class name in `this is a photo of {label}.`, and a retrieval query is already
a description. The Gemma tokenizer appends an end-of-sequence token and no beginning one, and the
ids are padded to 64 as the model was trained. The vector is `get_text_features(...).pooler_output`
in float32, not normalised, as the stored image vectors are not; the score is a cosine, which does
not depend on the length. The text preprocessing hash is the SHA-256 of these rules (scheme
`visionset.siglip-text-query.v1`) and of the pinned `tokenizer.json`. The text runs on the process's
one shared model in float32, held one run at a time with embedding runs only while the text is
encoded, so the rest of a search never waits on it.

### What a text result carries

Everything a [similarity result](#what-a-result-carries) carries, with `subject_kind` the `kind`
asked (`asset` by default), and `text`: the text as searched (trimmed), `model` (the text side's
identity), `language` (`en`) and `limits` (one sentence of this contract). `text` is null for a
search by an asset or region. `exclude_self` has no self to drop. A cursor is also bound to the
text, its `kind` and the text side's identity. The text is held for the call and echoed in the
answer only: it is not written to the workspace, an embedding or a log, and a cursor carries only a
digest of it.

### Evaluating text search

`scripts/eval_text_search.py` measures retrieval on a held-out synthetic set judged by
construction; nothing is fitted or tuned on it. Each image is a light grey ground with one, two or
three flat shapes of one kind and one colour, all in its left or right half, drawn with Pillow from
the seed: four factors, `shape` (circle, square, triangle), `colour` (red, green, blue, yellow),
`count` (one to three) and `side` (left, right), 72 combinations, each drawn `--per-caption` times
with its own ground shade, sizes and places. Each combination is one query, its generated caption
(`two red circles on the left`), read as written. A query's **relevant** images are its own
combination's; its **hard negatives** differ in exactly one factor, a swapped colour, shape, count or
side. Recall@K is the share of queries with a relevant image in the first K, and nDCG@10 uses binary
relevance over every relevant image. Hard top-1 is the share of queries whose first image is a hard
negative; each factor column is the share whose first image agrees with the query on that factor.

`siglip` runs the SDK path: the images are ingested, promoted, embedded by the curated embedder and
searched with `VectorIndexService.search` and the curated text encoder. `pixels` is a floor with no
model, the share of an image's pixels within 60 of the query's colour word; `chance` is the exact
expectation of a uniformly random ranking. Measured on 2026-12-18 at `3584503e` plus this change,
seed 1772, two images per caption (144 images, 72 queries), 224 px, on one Linux machine (12th Gen
Intel Core i7-12700K, 20 logical CPUs), Python 3.13, CPU only, with
`python scripts/eval_text_search.py`:

| Method | Images | Queries | R@1 | R@5 | R@10 | nDCG@10 | Hard top-1 | Colour | Shape | Count | Side |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| siglip | 144 | 72 | 0.5278 | 1.0 | 1.0 | 0.786 | 0.4722 | 1.0 | 1.0 | 1.0 | 0.5278 |
| pixels | 144 | 72 | 0.0556 | 0.1944 | 0.3333 | 0.1548 | 0.2778 | 1.0 | 0.3333 | 0.3333 | 0.5 |
| chance | 144 | 72 | 0.0139 | 0.0685 | 0.1345 | 0.0387 | 0.1111 | 0.25 | 0.3333 | 0.3333 | 0.5 |

Two runs gave the same table. With `--per-caption 4` (288 images) SigLIP 2 gave R@1 0.5278, R@5
0.9861, R@10 1.0 and nDCG@10 0.744, with the same factor columns. Embedding the 144 images took about
16 s and the 72 searches about 6 s.

What these numbers say, and do not: on this set SigLIP 2's first image always has the asked colour,
shape and count, and the asked side only as often as chance; every rank-1 miss is the swapped-side
hard negative. **Left and right are not read**, so a query that depends on where something is in
the frame is not supported in practice. The colour floor shows how far colour alone goes. The set is
flat synthetic shapes, not photographs, and was measured in English only; region search, other
languages, negation and real data were not evaluated, and nothing here calibrates a score.
`--photos DIR` (or `VISIONSET_TEXT_SEARCH_PHOTOS`) runs the same metrics on photographs you supply,
with `DIR/captions.json` mapping each file name to its English captions; nothing of them is
committed, and no such run is recorded here.

### Text search limits

- **One pair, English.** Only the admitted SigLIP 2 base pair; multilingual queries are unverified.
- **No spatial relations.** Left and right were at chance in the evaluation above.
- **64 tokens, never truncated.** A longer description is refused; shorten it.
- **No prompt templates or ensembles.** The query is read as written, lower-cased.
- **Scores are uncalibrated cosines.** Not a probability, not comparable between two queries, and
  no threshold is offered: a page is the nearest vectors, relevant or not.
- **Stored vectors only.** An image or region without a current vector is never found; embed first.
- **The cost of similarity search, plus one forward pass of the text tower**, and the model load the
  first time a process encodes a text.

## Near duplicates

The near-duplicate report lists, for one scope, the images that are **exact duplicates** (one
content digest) and the groups of images or regions that are **near duplicates** (stored vectors
whose cosine similarity is at least a threshold). It is read-only, a separate report beside the quality report:
it runs no model, reads no weights, adds no quality issue and deletes, merges or re-splits
nothing. A group is evidence for a person to review, never a verdict. The rule is
[a near-duplicate group is an anchored clique](architecture/decisions/a-near-duplicate-group-is-an-anchored-clique.md).

```python
from visionset.kernel.domain import NearDuplicateQuery

report = quality.assess_near_duplicates(project.id, NearDuplicateQuery(threshold=0.97), model)
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.assess_near_duplicates(project_id, NearDuplicateQuery, model)` |
| REST | `POST /projects/{id}/embeddings/near-duplicates` with `kind`, `release_id`, `threshold`, `candidates`, `limit` and the four region-rule fields |
| CLI | `visionset embed near-duplicates -p PROJECT [--regions] [--release TAG] [--threshold F] [--candidates N] [--limit N] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]` |
| MCP | `find_near_duplicates(project, kind?, tag?, threshold?, candidates?, limit?, ...)` |

The SDK compares the vectors of the `EmbeddingModel` it is given; REST, the CLI and MCP compare
those of the curated SigLIP 2 model. Every surface checks the query's knobs first
(`VALIDATION_ERROR`), then the project and the release, then what can be compared.

### What is compared

| Knob | Meaning |
| --- | --- |
| `kind` | `asset` (default) compares whole images; `region` compares the regions of the trunk's 2D labels under the region rule given. Never across kinds |
| scope | the project's dataset trunk, or a release's images (`release_id`, `--release`, `tag`). A region comparison over a release is `EMBEDDING_INVALID`, as for [similarity search](#candidates-filters-and-scores) |
| `threshold` | 0.5 to 1, default 0.95: the lowest cosine of a near pair, inclusive. At 1, identical vectors always pair, and vectors a rounding error apart may too |
| `candidates` | 1 to 50, default 10: how many nearest vectors each vector retrieves from the exact index |
| `limit` | 1 to 200, default 50: the most exact groups, near groups and bridges listed, each |

Only **current** vectors are compared, as [embedding evidence](#embedding-evidence) judges them;
embed first with `visionset embed run`. A scope holding more than 1,000 vectors is
`EMBEDDING_INVALID`: compare a release, or the images rather than the regions. The count is
taken from the stored descriptors, so an oversized scope is refused before any vector is read,
and only the scope's own vectors are indexed.

**Exact duplicates** are the members sharing a content hash, the grouping `DUPLICATE_CONTENT`
uses. Identical bytes share one vector, so they are never a near pair; the near report names them
once, by the lowest member id. Exact groups are listed for images only.

**Near duplicates.** Each vector retrieves its `candidates` nearest, and every pair at least the
threshold is a candidate edge. Groups are built strongest pair first: a pair of two subjects in
no group yet seeds a group, which then takes the subject whose weakest score to every member is
highest, while that clears the threshold. **Every pair inside a group is at least the
threshold**, and each such score is computed, also for pairs retrieval did not return. A subject is
in one group at most. A pair at least the threshold that is not inside one group is a **bridge**,
and a group a bridge touches is `chained`: something near one member is not near all of them.
Similarity is never treated as transitive, so a slow pan whose first and last frames differ is
groups joined by bridges, not one group.

### What a report carries

`version` (currently 1), `identity` and `index_version` of the index the candidates came from,
`metric` (`cosine`), `score`, `model`, `extraction` (null for images), `subject_kind`, `scope`,
`evidence_revision`, `threshold`, `candidates`, then:

| Field | Meaning |
| --- | --- |
| `vectors` | current vectors compared |
| `unembedded` | the scope's images, or 2D labels, holding no current vector; not compared |
| `saturated` | vectors that retrieved `candidates` neighbours, all at least the threshold, while more vectors were left unretrieved: raise `candidates` and compare again to be sure no pair was missed. A vector that retrieved every other vector of the scope is never saturated |
| `exact`, `exact_total` | groups of `content_hash` and `asset_ids` |
| `groups`, `groups_total` | each with `members` (`key`, `asset_id`, `annotation_id`, `occurrence_id`), every `pairs` entry (`left`, `right`, `score`), `min_score`, `max_score` and `chained`; strongest seed first |
| `bridges`, `bridges_total` | pairs at least the threshold across groups, score descending |
| `truncated` | some list was cut at `limit`; the totals are exact |

Equal stored state and an equal query give an equal report: ties fall by asset, annotation and
occurrence id, then key, never by the order vectors were stored in.

### Evaluating near duplicates

`scripts/eval_near_duplicates.py` measures pair precision and recall on labeled pairs of
synthetic images. Each seeded scene (a gradient and five to eight flat shapes) gives a `base`;
three images labeled as its near duplicates: the next `frame` of a slow pan (shapes moved one to
three pixels, light 3 % brighter), a `crop` (the central 85 % scaled back up) and a `reencode`
(JPEG quality 70: other bytes, the same picture); a `sibling` hard negative (the same background,
palette and shape kinds laid out anew); and an `exact` copy of the base's bytes. Positives are the
six pairs within one scene's base, frame, crop and reencode; hard negatives are those four against
the scene's sibling; every other pair is an easy negative. A predicted pair is any pair the report
names, in a group or as a bridge. To measure your own data, label pairs the same way (adjacent
frames, crops, re-encodes, and distinct objects that look alike) and score the report against
them; a threshold is chosen per model and per kind of duplicate, never taken from here.

Measured on 2026-12-16, 16 scenes (80 images), `candidates` 10, on one Linux machine with 20
logical CPUs, Python 3.13, CPU only. The script stores each exact copy as its base asset, as
ingest stores identical bytes once, so no exact copy reached the vector comparison. With SigLIP 2 (`google/siglip2-base-patch16-224`):

| Threshold | Precision | Recall | Hard FP | Easy FP | base~frame | base~crop | base~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.037 | 0.948 | 60/64 | 2298/3000 | 1.0 | 1.0 | 0.938 |
| 0.95 | 0.283 | 0.625 | 39/64 | 113/3000 | 1.0 | 1.0 | 0.313 |
| 0.97 | 0.652 | 0.448 | 16/64 | 7/3000 | 1.0 | 0.813 | 0.0 |
| 0.99 | 1.0 | 0.156 | 0/64 | 0/3000 | 0.938 | 0.0 | 0.0 |

At 0.90 and 0.92 the report held more than 200 bridges and was cut, so those rows were not scored;
at 0.80 every pair cleared the threshold. With `candidates` 50 the recall at 0.95 and 0.97 was the
same, and no vector was saturated: the missed re-encodes scored below the threshold, they were not
missed by retrieval. The model-free pixel baseline (a centred 16 by 16 greyscale thumbnail,
`--embedder pixels`, which lives in the script and not in the kernel):

| Threshold | Precision | Recall | Hard FP | Easy FP | base~frame | base~crop | base~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.667 | 0.75 | 7/64 | 29/3000 | 1.0 | 0.5 | 1.0 |
| 0.90 | 0.939 | 0.635 | 4/64 | 0/3000 | 1.0 | 0.25 | 1.0 |
| 0.95 | 1.0 | 0.563 | 0/64 | 0/3000 | 1.0 | 0.125 | 1.0 |
| 0.99 | 1.0 | 0.271 | 0/64 | 0/3000 | 0.313 | 0.0 | 1.0 |

What these numbers say, and do not: on flat synthetic shapes SigLIP 2 scores almost every pair
high, so it separates a scene from its look-alike sibling poorly, and it scores a JPEG re-encode
of flat colour lower than a crop. The pixel baseline catches re-encodes and frames and misses
crops. Both are artefacts of this fixture as much as of the methods; they show that the threshold
and the method must be chosen on labeled pairs from your own data. **No threshold here is
calibrated for real images**, no real data was measured, and region comparison was not evaluated.
The report itself took under 0.25 s for 80 vectors of 768 values.

### Near-duplicate limits

- **By stored vectors only.** Nothing is embedded by the report; a subject without a current
  vector is counted in `unembedded` and not compared.
- **1,000 vectors, and slow near the cap.** This is the report's own limit, and so is the 1,000 of the
  [split-leakage report](#split-leakage-limits). [Comparing a scope's
  vectors](analytics.md#comparing-a-large-scopes-vectors) takes up to 10,000, but only the analytics
  metrics `diversity` and `split_leakage` read that comparison; neither report does. Each vector queries the whole scope, so each pair is
  scored from both ends and the work grows with the square of the scope. On one machine (Intel
  Core i7-12700K, Python 3.13, single-threaded, other work running) a report over 1,000 image
  vectors of 768 values took about 22 s; a larger scope is refused.
- **Greedy groups.** A group is an anchored clique, not every maximal clique: a set a person
  would call one group can come back as two groups joined by a bridge.
- **No perceptual hash.** It would need an image decoder in the kernel; see the decision.
- **No region comparison over a release**, and no exact groups for regions.
- **Nothing acts on it.** No deletion, merge, split change or label change follows from a report.

## Embedding projection

The projection report draws a dataset's stored vectors on a plane, for a person to look at: a
scatter of the vectors in two dimensions, with a bounded, seeded sample when there are many, and
enough metadata to reproduce it and to tell when it has gone stale. It is read-only: nothing in the
dataset is changed, and `read_only` and `note` say so in every report.

**A projection is a picture and never a similarity.** Distance in the plane is not distance between
vectors: points close together may be far apart in the vectors, and the reverse. Do not rank,
filter, select or deduplicate by it. Similarity is the cosine of the stored vectors, which the
[outlier](#embedding-outliers), [representativeness](#embedding-uniqueness-and-representativeness)
and [subset](#embedding-subsets) reports and the vector index answer. A selection made on the
plot maps back through each point's `asset_id`, `annotation_id` and `occurrence_id`: for region
vectors to the annotation and its occurrence, but for whole-image vectors (`kind=asset`) the
annotation and occurrence are null, so a selection maps to assets.

```python
quality.project_embeddings(dataset.id, model, ProjectionParameters(limit=300, seed=7))
quality.project_embeddings(
    dataset.id, model, ProjectionParameters(min_per_class=3), kind=EmbeddingSubjectKind.REGION
)
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.project_embeddings(dataset_id, model, parameters=None, *, kind=ASSET, extraction=DEFAULT_REGION_EXTRACTION)` |
| REST | `GET /datasets/{dataset_id}/projection?kind=&method=&limit=&k=&seed=&min_per_class=` plus the region extraction rule |
| CLI | `visionset dataset projection -p PROJECT [--kind asset\|region] [--method pca] [--limit N] [--k N] [--seed N] [--min-per-class N] [--json]` |
| MCP | `get_embedding_projection(project, kind?, method?, limit?, k?, seed?, min_per_class?, ...)` |
| Browser | the *Embedding map* of the Dataset section's [Analytics view](analytics.md#the-embedding-map) |

The SDK, REST, the CLI and MCP return the same report for the same state and parameters; the CLI
exits 0 whenever the projection was produced. An unknown `method`, a value out of range, or
`min_per_class` with `kind=asset` is refused with `INVALID_PROJECTION_PARAMETERS` (422 over REST, an
unknown dataset 404 `DATASET_NOT_FOUND`). The model rules are those of
[embedding outliers](#embedding-outliers): the SDK reads the vectors of the `EmbeddingModel` it is
given, whose revision must be pinned, and REST, the CLI and MCP those of the curated SigLIP 2 model.
It runs no model: vectors must already be stored.

### Method

| Method | Vectors | Offered |
| --- | --- | --- |
| `pca` | SigLIP 2 (`google/siglip2-base-patch16-224`), whole-image and region | yes |
| `umap` | none | no: pending a dependency decision |

PCA over the stored SigLIP 2 vectors is the only combination admitted: the curated model is the
only one embeddings are stored for, and no other method has been evaluated. The report records the
method in `parameters.method`, and any other value is refused.

`method` is `pca`, the only method shipped: principal component analysis of the unit-normalised
vectors, to the two leading components, in pure Python with no numerical library. The pairwise
cosine distances give the Gram matrix of the unit vectors, which is double-centred; its two leading
eigenvectors are found by power iteration (at most 300 steps, stopping when an iterate moves less
than 1e-9) from a start drawn from `seed`, each later one with the earlier ones projected out. A
point's coordinates are its entries of those eigenvectors scaled by the square roots of their
eigenvalues, rounded to 6 places.

**Reproducibility.** The same vectors, parameters, `seed` and `runtime` give the same coordinates,
whatever order the vectors came in: subjects are ordered by name and the only randomness is the
SplitMix64 stream described under
[representativeness](#embedding-uniqueness-and-representativeness). An eigenvector is only defined
up to its sign, so it is fixed: the entry of largest magnitude (the lowest position on a tie) is
positive. When nothing is sampled `seed` only picks the start of the iteration, and a result with
`converged` true does not depend on it: other seeds moved no point by 1e-4 in the evaluation. When
two neighbouring leading variances are equal or nearly so (a regular polygon of vectors, three
orthogonal vectors), an axis is only defined up to a rotation inside that plane, and the start
decides it; `converged` is then false (see below). `runtime`
records the VisionSet version, the Python version and an `algorithm` string that changes whenever the
arithmetic could move a coordinate; a report is comparable only with one that agrees on all three.

**UMAP is not shipped.** The issue asked to evaluate a seeded UMAP as an optional nonlinear
method. It is not offered: it needs a dependency (`umap-learn` brings numba and scikit-learn) and
this project adds none without a decision, and a nonlinear method would need its own reproducibility
evidence (UMAP's results depend on library and BLAS versions, and parallel runs are only seeded
reproducible when run single-threaded). `method` is an enum so a second value can be added without
changing the contract; `runtime` would then also record that library's version. Until then a plot shows the two linear directions of greatest variance, not
a manifold.

### Which vectors are projected

`current`, `stale`, `unusable` and `missing` mean what they do for
[embedding subsets](#which-vectors-are-chosen-among): only current vectors of one kind are
projected, a stale one is counted and never projected, and `missing` counts the members that hold no
current vector under the model.

**Bounded sampling.** Every pair of vectors is compared, so a call projects at most `limit` vectors
(at most 500). When more are current, a seeded sample is drawn from their descriptors first, and
only the sample's vectors are read. For region vectors each class first gets `min_per_class` of its
members (all of them when it has fewer), drawn by seed, so a rare class survives; the rest of the
`limit` is then filled uniformly from every vector not yet drawn.

**More classes than `limit`.** When `min_per_class` is left at its default and the classes' minimums
cannot all fit in `limit` (more classes than vectors the call can project), the minimum is
guaranteed to a seeded subset of the classes, drawn in a seeded order and taken while they fit, and
the other classes are sampled like everything else. `guaranteed_classes` says how many classes got
their minimum, out of the `classes` listed. A `min_per_class` given explicitly that does not fit
is refused with `INVALID_PROJECTION_PARAMETERS` and the numbers, and the message suggests a larger
`limit` only while one is possible. Whole-image vectors have no
class, so `min_per_class` with `kind=asset` is refused, and it reads as null. `current` counts every
current vector, `sampled` how many were drawn, `unusable` those of them that cannot be compared (a
zero vector, or one of another dimension than most), and `compared` the points projected. The draw
comes before the comparability check, so `compared` can be below `limit` and a class can have fewer
points than its minimum, even none: in `classes`, `members` counts the class's current vectors and
`projected` those that are points.

**A stale projection is identified.** `digest` is a SHA-256 of the sorted subjects compared, each
named by its asset, annotation and embedding key, and for region vectors its class; a key holds the
model and the content (or, for a region, the geometry and the extraction rule), so a re-embedded,
edited or replaced vector changes it, and so does relabelling a region. A client holding an earlier projection asks again and compares `digest`, `parameters` and
`runtime`: all three equal means the same coordinates, and a different `digest` means the plot no
longer shows the dataset. A vector outside the sample that changes does not change `digest`, and
a sample that is the whole dataset is as stale as the dataset is.

### Quality of a projection

`quality` is computed exactly on the sample and carries:

- `trustworthiness` at `k` (default 5), from Venna and Kaski: 1 minus the rank-weighted share of
  points that entered a point's `k` nearest neighbours in the plane without being among its `k`
  nearest in the vectors. 1 is a plane that kept every neighbourhood; the score of a random layout
  is about 0.5. Ties in either space go to the lower subject name. It needs `2k + 1` points: a
  `limit` below that is refused with `INVALID_PROJECTION_PARAMETERS`, and fewer comparable vectors
  than that make the status `not_enough_vectors`.
- `explained_variance_ratio`, the share of the vectors' variance each of the two components carries.
  Their sum is how much of the data the picture can hold at all.
- `converged`, false when power iteration stopped at its cap (isotropic noise), or when the
  variance of the first and second, or of the second and third, components differ by less than one
  part in a million, so the plane or an axis is not unique. The coordinates are then deterministic
  for the seed but depend on it, and the explained variance is low or the axes arbitrary.

### When nothing is projected

`status` is `projected` or `not_enough_vectors`, with a `reason`: fewer comparable vectors than
`2k + 1`, or vectors that all point the same way once normalised, so no direction carries
variance. There is no
`too_many_vectors`: more vectors than `limit` are sampled instead.

| Parameter | Default | Range |
| --- | --- | --- |
| `method` | `pca` | `pca` |
| `limit` | 500 | 3 to 500; at least `2k + 1` |
| `k` | 5 | 1 to 50 |
| `seed` | 0 | 0 to 2147483647 |
| `min_per_class` | 1 for `region`, none for `asset` | 0 to 500 |

A value out of range, or `limit` below `2k + 1`, is refused with `INVALID_PROJECTION_PARAMETERS` (422;
exit 1 on the CLI) before any vector is read.

### What the report carries

`version` (currently 1), `evidence_version`, `subject_id`, `model`, `kind`, `extraction`,
`parameters` (with the class minimum resolved), `read_only` (always true), `note`, `status`,
`reason`, `current`, `sampled`, `stale`, `unusable`, `compared`, `missing`, `digest`, `runtime`,
`points`, `classes`, `guaranteed_classes` and `quality`. Each point has `asset_id`, `annotation_id`, `occurrence_id`,
`key`, `label_class` (null for whole-image vectors), `x` and `y`, in subject-name order. `classes`
lists every class among the current region vectors with its `members` and how many are `projected`.
The report carries no time. Adding a field does not change `version`; removing, renaming or
re-meaning a field, a score or a status does.

### Limits

- **The browser draws the defaults only.** Its [embedding map](analytics.md#the-embedding-map) lets a
  person choose whole images or labels and no other parameter, and has none for a release.
- **PCA is linear.** It shows the directions of greatest variance; clusters that differ along
  other directions overlap, and on real embeddings the two components often carry a small share of
  the variance (see `explained_variance_ratio`). No nonlinear method is shipped; see above.
- **A plane is not a similarity** and neighbourhoods are only kept as well as `trustworthiness` says.
  Read that score before reading a cluster into a plot.
- **The draw precedes the comparability check.** A drawn vector that turns out unusable is not
  replaced, so `compared` can fall below `limit`, and a class held to its minimum can end with
  fewer points than that, or none (`projected` in `classes`).
- **A sample is a sample.** Above `limit` vectors, a plot shows a seeded subset that keeps each
  region class's minimum and is otherwise uniform; a large class is thinned, so counts in the
  plot are not the dataset's counts.
- **Every default is uncalibrated** and was evaluated on synthetic data only (see
  [Evaluation protocol](#evaluation-protocol)), not on real embeddings.
- **At most 500 vectors per call.** The pairwise distances dominate: 500 vectors of 768 dimensions
  take about 4 seconds on a laptop even in the worst case where power iteration reaches its cap,
  besides reading them, and about 20 MiB beyond the vectors themselves.
- **The sign and rotation of the plane are conventions**, fixed so that reports compare; do not
  read an axis as a meaning.

## Split leakage

The split-leakage report lists, for one release published with a split recipe, the **pairs of
assets in two different folds that may be one sample**. The recipe keeps identical bytes in one
fold, and a grouped recipe keeps a group label or a sequence block together, but nothing keeps
neighbouring frames of a sequence, one scene, or two near-identical images apart. The report is
read-only, a separate report beside the quality report and the [split report](releases.md#what-the-cut-came-to):
it runs no model, reads no weights and reassigns, deletes or moves nothing. A finding is evidence
for a person to review.

```python
from visionset.kernel.domain import AnalyticsScopeKind, AnalyticsScopeRef, SplitLeakageQuery

scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
report = quality.assess_split_leakage(project.id, SplitLeakageQuery(scope=scope), model)
```

| Surface | Call |
| --- | --- |
| SDK | `QualityService.assess_split_leakage(project_id, SplitLeakageQuery, model=None)` |
| REST | none: an [intended limit](surfaces.md#intended-limits) |
| CLI | `visionset release split-leakage TAG -p PROJECT [--threshold F] [--candidates N] [--limit N] [--evidence KIND ...] [--json]` |
| MCP | `find_split_leakage(project, tag, threshold?, candidates?, limit?, evidence?)` |

The SDK compares the vectors of the `EmbeddingModel` it is given, or none when `model` is
omitted; the CLI and MCP compare those of the curated SigLIP 2 model. Every surface checks the
knobs first (`VALIDATION_ERROR`), then the project and the release. A dataset scope has no folds
and is `NO_SPLIT_RECIPE`, as is a release published without a recipe.

### Evidence, and which pairs are listed

A finding is one pair of assets in two different folds, with every kind of evidence it holds,
strongest first:

| Evidence | The two assets |
| --- | --- |
| `exact_identity` | hold the same content digest. The recipe keeps identical bytes in one fold, so this is a consistency check: it fires only on a forged or corrupt manifest |
| `shared_sequence` | occur in one sequence (an image or point-cloud sequence source, or the clip a video import cut them from), or carry one group label. [Where the clip positions are read](#where-the-clip-positions-are-read) says when |
| `near_duplicate` | hold current image vectors of the model whose cosine is at least `threshold` |

Listing every pair of a long sequence split across folds would bury the report, so the pairs
listed are: every pair of identical bytes across folds; every pair of **neighbouring held positions**
of one sequence whose assets sit in different folds (the same neighbour definition as the split
report's `sequence_boundaries`, though a pair two sequences share is listed once here); for each group label held in two folds, one pair per pair of folds, the
lowest asset id of each; and every pair across folds the exact vector index retrieves at least the
threshold. **Two assets of one fold are never a finding**, whatever they share.

Near duplicates reuse the [near-duplicate](#near-duplicates) retrieval: each current image vector
retrieves its `candidates` nearest **among the vectors of the other folds**, so same-fold
neighbours never use up the bound, and each score is the index's own arithmetic. Identical bytes
share one vector, named by the lowest asset id holding them, in that asset's fold. A listed pair
whose two images both hold a vector carries its cosine as `similarity`, whether or not it clears
the threshold, so an adjacent frame that is also a near duplicate says both.

| Knob | Meaning |
| --- | --- |
| scope | a release with a split recipe (`TAG` on the CLI, `tag` on MCP) |
| `threshold` | 0.5 to 1, default 0.95: the lowest cosine of a near pair, inclusive. At 1, identical vectors always pair, and vectors a rounding error apart may too |
| `candidates` | 1 to 50, default 10: how many nearest vectors of the other folds each vector retrieves |
| `limit` | 1 to 200, default 50: the most findings listed |
| `evidence` | the kinds a listed finding must hold at least one of (`--evidence`, repeatable, on the CLI); default all three |

### Where the clip positions are read

| Release | Image and point-cloud sequences, group labels | Video clip positions |
| --- | --- | --- |
| sequence recipe (manifest version 15 and later) | the manifest | the manifest |
| any other recipe, any manifest version | the manifest | the workspace's frame occurrences, when the report is computed |

A workspace reading is not part of the release: it can change if a clip sharing those frames is
imported later.

### What a split-leakage report carries

`version` (currently 2), `scope`, `assets` (the release's assets in a fold), `threshold`,
`candidates`, `evidence` (the filter applied), then:

| Field | Meaning |
| --- | --- |
| `near_duplicate_status` | `computed`; `model_absent` (no model given); `no_vectors` (no image of the release holds a current vector of the model); or `too_many_vectors` (more than 1,000, so none were read). Anything but `computed` means no pair was judged by its vectors, and no `near_duplicate` finding says nothing about near duplicates |
| `shared_sequence_status` | where the clip positions came from: `manifest` (frozen by a sequence recipe); `workspace` (read now); or `not_determinable` (the positions of at least one asset could not be found, so a low or zero `shared_sequence_total` does not rule out shared clips) |
| `unplaced` | assets in a fold that the workspace no longer holds, or that were drawn from a video source and have no recorded position; 0 under `manifest` |
| `model`, `identity` | the model compared, and the identity of the index the candidates came from; null when none was built |
| `vectors`, `unembedded`, `saturated` | current vectors compared (0 unless `near_duplicate_status` is `computed`), images holding none, and vectors whose last retrieved candidate still cleared the threshold, as for [near duplicates](#what-a-report-carries) |
| `findings` | each with `split_pair` (`train`, `val`, `test` order), `left` and `right` (`asset_id`, `fold`, `content_hash`; left in the earlier fold), `evidence`, `similarity` (null when either image holds no vector), `sequence` (`source_id` and the nearest `left_position` and `right_position` the two share) and `group_label` |
| `findings_total` | the findings `evidence` admits, before `limit` |
| `exact_identity_total`, `shared_sequence_total`, `near_duplicate_total` | every finding holding that kind of evidence, whatever `evidence` admits |
| `truncated` | the findings were cut at `limit`; the totals are exact |

**Order.** The strongest evidence first (`exact_identity`, then `shared_sequence`, then
`near_duplicate`), then `similarity` descending with an unscored pair last, then the fold pair,
then the left and the right asset id. An equal release, equal stored vectors and an equal query
give an equal report. There are no pages, so a long sequence split across folds can push every
`near_duplicate`-only finding past the largest `limit`: when `near_duplicate_total` is above the
near duplicates listed, ask again with `evidence` set to `near_duplicate` alone. A release of 400
frames alternating between two folds gives 399 sequence findings, and a lone near-duplicate pair
beside it appears only so.

### Evaluating split leakage

`scripts/eval_split_leakage.py` measures pair precision and recall on labeled synthetic leaks and
look-alikes. Each seeded scene (drawn as in the [near-duplicate evaluation](#evaluating-near-duplicates))
gives a clip of four frames of a slow pan, imported as one image sequence, and three standalone
images: a `crop` and a `reencode` of frame 0, which are leaks with no sequence, and a `sibling`,
a legitimate look-alike that is another scene. The dataset is published with an **ungrouped**
0.6/0.2/0.2 recipe, so each clip's frames scatter across folds. Only pairs in two different folds
are judged: a leak is two images of one scene, neither of them its sibling; a hard negative pairs
a scene's image with its sibling; every other pair is an easy negative. A predicted pair is any
finding. Because a sequence lists its neighbouring positions, not every pair of it, the script
also reports **asset recall**: the share of leaking images named by at least one true finding.

Measured on 2026-12-17, 16 scenes (112 images: train 67, val 23, test 22), `candidates` 10, on
one Linux machine (Intel Core i7-12700K, 20 logical CPUs), Python 3.13, CPU only. Without a model
(`--embedder none`), at every threshold:

| Precision | Recall | Asset recall | Hard FP | Easy FP | frame~frame | crop~frame | frame~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.0 | 0.215 | 0.489 | 0/51 | 0/3340 | 0.519 | 0.0 | 0.0 |

With the model-free pixel baseline (`--embedder pixels`, which lives in the near-duplicate script
and not in the kernel):

| Threshold | Precision | Recall | Asset recall | Hard FP | Easy FP | frame~frame | crop~frame | frame~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.85 | 0.94 | 0.723 | 0.911 | 2/51 | 4/3340 | 0.907 | 0.429 | 0.839 |
| 0.90 | 1.0 | 0.677 | 0.889 | 0/51 | 0/3340 | 0.870 | 0.343 | 0.839 |
| 0.95 | 1.0 | 0.485 | 0.744 | 0/51 | 0/3340 | 0.667 | 0.114 | 0.710 |
| 0.99 | 1.0 | 0.285 | 0.600 | 0/51 | 0/3340 | 0.519 | 0.0 | 0.290 |

With SigLIP 2 (`google/siglip2-base-patch16-224`), the reports at 0.85, 0.90 and 0.95 held 803,
796 and 335 findings and were cut at 200, so they were not scored:

| Threshold | Precision | Recall | Asset recall | Hard FP | Easy FP | frame~frame | crop~frame | frame~reencode |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.97 | 0.824 | 0.646 | 0.822 | 14/51 | 4/3340 | 1.0 | 0.857 | 0.0 |
| 0.99 | 1.0 | 0.338 | 0.622 | 0/51 | 0/3340 | 0.815 | 0.0 | 0.0 |

**Selected method.** Sequence and group evidence is exact and compares recorded positions and
labels ([where they are read](#where-the-clip-positions-are-read)), so it carries no false positive
on this fixture; its pair recall is bounded by listing neighbours only.
Near duplicates reuse the near-duplicate retrieval with exact rescoring and the shared 0.95
default threshold, restricted to other folds, rather than a new method. What the numbers say, and
do not: with no model, only clips are caught, and crops and re-encodes are missed; a vector
comparison adds them at a cost in look-alikes that depends on the method and the threshold, and
SigLIP 2 scores flat synthetic shapes so alike that its useful range on this fixture starts near
0.97. **No threshold here is calibrated for real images**, and no real data was measured: choose
the threshold on labeled pairs from your own data. Each report took under 0.2 s for 112 vectors.

### Split-leakage limits

- **A release with a split recipe only.** Folds exist nowhere else; a dataset is refused.
- **Images only, by stored vectors only.** Regions are not compared; nothing is embedded, and an
  image with no current vector is counted in `unembedded`. Over 1,000 vectors none is read, and
  `near_duplicate_status` says so while the manifest's evidence is still reported. The analytics
  metric of the same name has [other limits](analytics.md#comparing-a-large-scopes-vectors), which
  do not apply here.
- **Neighbours, not every pair.** A sequence split across folds is reported at its boundaries;
  frames further apart in two folds are implied, not listed. A group label is reported once per
  pair of folds.
- **The release as frozen, except for video clips.** Image and point-cloud sequences and group
  labels are the manifest's. Video clip positions are the workspace's unless a sequence recipe
  froze them ([where they are read](#where-the-clip-positions-are-read)). A group label is the
  importer's declaration, and frames ingested as stills carry no sequence.
- **Nothing acts on it.** No fold changes and nothing is deleted; publish another release with
  another recipe (`--group-by sequence` or `group_label`) to change the cut.

## Evaluation protocol

The diagnostics were evaluated on deterministic synthetic data with known labels, at their
documented defaults. The kernel's tests rebuild the data, recompute every number below and fail
when one no longer matches this page (`tests/kernel/test_quality_signal_evaluation.py`,
`tests/kernel/test_representativeness_evaluation.py` and `tests/kernel/test_subset_evaluation.py`).

### Embedding outliers

**Data.** Vectors of 32 dimensions around random unit directions, for each of the seeds 1, 2 and 3: four common
scenes of 60 members around random directions, with per-coordinate Gaussian spreads of 0.01,
0.03, 0.08 and 0.15 (tight to diffuse); three rare but legitimate scenes of 8 members with spread
0.02; 6 **global** outliers, each a random direction; and 6 **local** outliers, each a step of
0.35 in a random direction off the centre of one of the two tightest scenes. Only the global and
local outliers are positives. **Method.** Each method at its defaults (`k=5`, `max_lof=1.5` or
`max_knn_distance=0.5`); precision is outliers flagged over everything flagged, recall outliers
flagged over all outliers, summed over the three seeds.

| Method | Parameters | Global found | Local found | False flags | Precision | Recall |
| --- | --- | --- | --- | --- | --- | --- |
| `lof` | k=5, max_lof=1.5 | 18 of 18 | 18 of 18 | 1 | 0.97 | 1.00 |
| `knn` | k=5, max_knn_distance=0.5 | 18 of 18 | 0 of 18 | 0 | 1.00 | 0.50 |

No rare-scene member was flagged by either method. `knn` finds every global outlier and misses
every local one: a step that is far from a tight scene is still near in absolute terms, and any
threshold low enough to catch it flags members of the diffuse scene. That is why `lof` is the
default. The one `lof` false flag is a member of a common scene.

**Rare scenes smaller than `k`.** The same data with rare scenes of 3 members instead of 8:

| Method | Rare-scene members flagged |
| --- | --- |
| `lof` | 18 of 27 |
| `knn` | 0 of 27 |

A legitimate scene with fewer than `k` members looks like a cluster of outliers to `lof`, which
is why an outlier is a signal for a person to look at and never a reason to remove anything.

### Uniqueness and representativeness

The issue behind the report asked to compare seeded k-means with a density-based alternative if
that is justified. **Data.** For each of the seeds 1, 2 and 3, vectors of 32 dimensions around four
random unit directions: scenes of 60, 60, 40 and 8 members with per-coordinate Gaussian spreads of
0.02, 0.05, 0.08 and 0.02, the last being the minority. **Methods.** *Seeded k-means medoids* is the
shipped report with `clusters` as given and the default seed. *Density peaks* is a deliberately
simple alternative: a vector's density is the number of vectors within `coverage_radius`, its
separation the distance to the nearest denser vector, and the peaks are the vectors of largest
density times separation, with no tuning. Each method picks as many representatives as `clusters`.
A scene is hit when a representative is one of its members, and coverage is the share of all vectors
within `coverage_radius` (0.3) of a representative.

| Method | Representatives | Scenes hit | Minority scene hit | Coverage |
| --- | --- | --- | --- | --- |
| seeded k-means medoids | 4 | 12 of 12 | 3 of 3 | 1.00 |
| density peaks | 4 | 9 of 12 | 0 of 3 | 0.95 |
| seeded k-means medoids | 3 | 9 of 12 | 0 of 3 | 0.95 |
| density peaks | 3 | 9 of 12 | 0 of 3 | 0.95 |

With the right number of representatives, k-means medoids reached every scene including the
minority, and the untuned density peaks put several peaks in the dense scenes and none in the
minority. With one fewer, both missed the minority. That is why the report clusters with k-means: it
spreads representatives over the data instead of piling them on the densest parts. The price is
what the limits above name: the count must be chosen, spherical clusters are assumed, and the
partition depends on the seed. The comparison is synthetic and the alternative untuned, so it
justifies the choice for this fixture and nothing more.

### Diverse subsets

The issue behind the preview asked to compare seeded greedy k-center with facility-location
coverage against seeded random and stratified sampling. **Data.** For each of the seeds 1, 2 and 3,
vectors of 32 dimensions around four random unit directions, each a class: `road`, 60 members with
per-coordinate Gaussian spread 0.02; `car`, 60 with 0.05; `tree`, 40 with 0.08; and `sign`, 8 with
0.02, the rare one. **Methods.** The shipped report at the given budget over region vectors with the
default class minimum of 1 and the scene's seed as the subset seed, for `kcenter` and `facility`,
and its own `random` and `stratified` baselines of the same size, so each baseline is the mean of
three different samples. Coverage radius, mean distance and redundancy are the
means over the three seeds; classes is the total over the seeds of the classes holding a pick, of
the four per seed.

| Budget | Method | Coverage radius | Mean distance | Classes | Redundancy |
| --- | --- | --- | --- | --- | --- |
| 4 | kcenter | 0.26 | 0.075 | 12 of 12 | 0.00 |
| 4 | facility | 0.20 | 0.059 | 12 of 12 | 0.00 |
| 4 | random | 0.94 | 0.247 | 8 of 12 | 0.00 |
| 4 | stratified | 0.87 | 0.103 | 9 of 12 | 0.50 |
| 8 | kcenter | 0.19 | 0.062 | 12 of 12 | 0.00 |
| 8 | facility | 0.18 | 0.046 | 12 of 12 | 0.33 |
| 8 | random | 0.64 | 0.082 | 10 of 12 | 0.50 |
| 8 | stratified | 0.85 | 0.095 | 9 of 12 | 0.75 |
| 16 | kcenter | 0.15 | 0.051 | 12 of 12 | 0.00 |
| 16 | facility | 0.14 | 0.038 | 12 of 12 | 0.50 |
| 16 | random | 0.42 | 0.062 | 11 of 12 | 0.71 |
| 16 | stratified | 0.19 | 0.048 | 12 of 12 | 0.69 |

Both methods reach every class at every budget, which the default class minimum guarantees, while
random sampling leaves classes without a pick until the budget is 16 (a coverage radius near 0.9
is a scene left unrepresented) and stratified sampling does until the budget is large enough to
give every class a share. Random sampling closes in on the average coverage of the selection as the
budget grows but not on its radius, which is the worst case over the scenes. Facility location has the lower coverage radius and mean distance throughout; k-center has
none of the redundancy here, because farthest-first spreads its picks, while facility
location piles several picks into the dense, tight scenes. That is why `kcenter` is the default:
the preview is for reviewing a diverse set, so a set without near-duplicates that never leaves a
scene out wins over the slightly tighter average. Facility location is there for when the
distances to the typical vector matter more.

**Outlier sensitivity.** The same scenes with 4 further vectors, each a random direction, per seed,
whole-image vectors, a budget of 5, and the number of the 12 injected outliers among the picks:

| Method | Outliers picked |
| --- | --- |
| kcenter | 5 of 12 |
| facility | 2 of 12 |
| random | 0 of 12 |

K-center puts about a third of its picks on vectors that are unlike everything, because farthest-first
reaches them first; facility location mostly spends the budget on the scenes. That is the limit
named above, and why the preview is for a person to read.

**Runtime and memory.** 500 vectors of 768 dimensions, 8 classes, a budget of 250, measured once on
a laptop: about 3 seconds for either method, nearly all of it the pairwise distances, and a budget
of 50 or of 500 changed it by less than a second; about 17 MiB of allocations beyond the vectors
(the process peaked near 130 MiB, the generated input included). The test asserts only a loose
ceiling, so a slow machine does not fail it.

The data is synthetic and the numbers are for these scenes: they show that the preview computes
what this page describes and that the defaults separate the cases built here, not an accuracy on
real images.

### Embedding projections

The issue behind the projection asked for PCA as a deterministic baseline, neighbourhood preservation
and runtime and memory, with sampling that keeps rare classes. **Data.** For each of the seeds 1, 2
and 3, vectors of 32 dimensions around four random unit directions, each a class: `road`, 60
members with per-coordinate Gaussian spread 0.02; `car`, 60 with 0.05; `tree`, 40 with 0.08; and
`sign`, 8 with 0.02, the rare one. **Method.** The shipped report over region vectors with `k` 5 and
the scene's seed, at the given `limit`; at 168 nothing is sampled. The random layout is a seeded
uniform square scored with the same trustworthiness on the same sample. Everything is the mean over
the three seeds. Class agreement is the share of points whose nearest class centroid in the plane is
their own class.

| Limit | Projected | Trustworthiness | Random layout | Explained variance | Class agreement |
| --- | --- | --- | --- | --- | --- |
| 40 | 40 | 0.933 | 0.510 | 0.843 | 1.000 |
| 100 | 100 | 0.904 | 0.513 | 0.814 | 1.000 |
| 168 | 168 | 0.887 | 0.509 | 0.825 | 1.000 |

PCA keeps the neighbourhoods far better than a random layout, which scores about 0.5, and the four
known scenes stay separate in the plane. Trustworthiness falls a little as more points are
projected, and the two components hold about four fifths of the variance of these four scenes.

**Reproducibility.** The same input, parameters and seed give identical coordinates. With nothing
sampled, the seed only picks the start of power iteration, and the seeds 1, 2 and 3 on one scene
moved no point by 1e-4. The test asserts both.

**Rare-class retention.** The same scenes with `sign` cut to 3 members, a `limit` of 30 of the 163
vectors, and seeds 1 to 12:

| Minimum per class | Seeds keeping the rare class | Rare members kept |
| --- | --- | --- |
| 1 | 12 of 12 | 1.25 of 3 |
| 0 | 6 of 12 | 0.58 of 3 |

Without a class minimum the sample is uniform and loses the rare class in half the seeds; the default
minimum keeps it in all of them. The minimum is a floor, not a share, so a rare class stays thin.

**Runtime and memory.** 500 vectors of 768 dimensions of isotropic noise, the worst case because power
iteration then runs to its cap of 300 steps for both components (`converged` is false and the
trustworthiness is about 0.57), measured once on a laptop: about 4 seconds, nearly all of it the
pairwise distances and the iteration, and about 20 MiB of allocations beyond the vectors for 500
vectors of 32 dimensions. The tests assert only loose ceilings (30 seconds and 200 MiB), so a slow
machine does not fail them.

**UMAP.** Not evaluated: it is not shipped, for the reasons under
[Method](#method). The comparison the issue asked for waits on a dependency decision.

The data is synthetic and the numbers are for these scenes: they show that the projection computes
what this page describes, not an accuracy on real images.

### Image signals

**Data.** The textured test pattern at 256 by 192 pixels: 20 clean images (seeds 0 to 19); 4
each (seeds 0 to 3) blurred (Gaussian radius 4), darkened (every value divided by 8), brightened
(225 plus a ninth of each value), flattened (120 plus a thirty-second of each value) and two
thirds blacked out (clipped); and 4 tiny images of 32 by 24. **Method.** Default thresholds; for
each degradation, recall is the share of its images raising its expected code and precision the
share of all images raising that code that carry the degradation. The last row counts any code.

| Degradation | Expected code | Raised | Precision | Recall |
| --- | --- | --- | --- | --- |
| blurred | `IMAGE_BLURRY` | 4 of 4 | 0.36 | 1.00 |
| dark | `IMAGE_UNDEREXPOSED` | 4 of 4 | 1.00 | 1.00 |
| bright | `IMAGE_OVEREXPOSED` | 4 of 4 | 1.00 | 1.00 |
| flat | `IMAGE_LOW_CONTRAST` | 4 of 4 | 0.33 | 1.00 |
| clipped | `IMAGE_CLIPPED` | 4 of 4 | 1.00 | 1.00 |
| tiny | `IMAGE_TOO_SMALL` | 4 of 4 | 1.00 | 1.00 |
| any degradation | any code | 24 of 24 | 1.00 | 1.00 |

No clean image raised a code. The low precisions are codes raised together: darkened, brightened
and flattened images also lose contrast, and flattened ones, some brightened ones and one tiny one
also read as blurry, because a flat image has no edges to measure. A real dark frame from a night
drive is measured exactly as the darkened pattern is: the signal cannot tell an exposure defect
from a scene that is dark.

### What the evaluation does not show

The data is synthetic, so the numbers say the code computes what this page describes and that the
defaults separate the cases built here; they are not a measured accuracy on real images or real
embeddings, whose neighbourhoods differ by model. To measure the diagnostics on your own data,
follow [Evaluating it](#evaluating-it) above with outliers or degradations you inject yourself,
and keep the labels.

## How it fits with publishing and exporting

```mermaid
flowchart LR
    Trunk["dataset trunk"]
    Guards["publish guards\nempty, schema, emptied members,\nunreviewed work"]
    Report["QualityReport"]
    Release["release\n(frozen manifest)"]
    Verify["verify"]
    Rows["export compatibility rows"]
    Split["split report"]
    Export["export\nconsent: allow_lossy"]

    Trunk -->|publish| Guards
    Guards -->|passes| Release
    Guards -.->|same functions| Report
    Verify -.->|read| Report
    Rows -.->|mapped| Report
    Split -.->|mapped| Report
    Release -->|export| Export
    Rows --> Export
    Trunk -.->|scope draft| Report
    Release -.->|scope release, target| Report
```

Solid arrows act; dotted ones are reads. The report sits beside the guards, not in front of them.

## What the report cannot detect

A clean report means no structural problem and none of the known coverage problems was found. It does
not mean the labels are right or the dataset is fit to use.

- **Whether a label is correct.** A box on the wrong object, or the wrong class, is schema-valid.
- **Near-duplicates and leakage nobody declared.** Only identical bytes are compared, and the split
  report only keeps declared groups together. The [near-duplicate report](#near-duplicates), the
  [split-leakage report](#split-leakage) and the analytics
  [`diversity` and `split_leakage`](analytics.md#a-result) metrics compare stored embedding
  vectors when asked to.
- **Label noise and inconsistency** between annotators.
- **Privacy, licensing or safety of the content.**
- **Whether the dataset covers the real world.** Class counts show what is labeled, not what is
  missing.
- **Bytes in a draft.** Draft scope checks that a blob is present; only release scope re-hashes.

## Limits

- Draft scope is best-effort under concurrent writes. It reads in one transaction but does not take
  the write lock, so a write landing mid-report can leave it mixing two states. Publish re-checks
  its own guards under the write lock, so the report can be stale but a publish is never wrongly
  allowed by it.
- The browser shows the `draft` and `release` reports but not a `target` report, and lists no
  evidence ids; an asset has no address of its own in the app to link to. Evidence is available
  through the SDK, REST, the CLI and MCP.
- Draft scope reads every member and its annotations, in blocks. It is metadata only, but not free on a very large trunk.
- Evidence is capped at 20 ids per issue. `evidence_total` and `count` are exact.
- The schema violation check uses the project's active schema; a release is not re-validated against
  its schema, which publish already did.
- A release whose manifest blob is gone is reported as `MANIFEST_ALTERED` alone.

## Comparing predictions with confirmed annotations

`PredictionComparisonService.compare` scores a model's predictions against the labels a person
judged in one job. It is kernel-only: there is no REST, CLI, MCP or browser surface yet. It reads one
snapshot and writes nothing - no annotation, progress or `touched_at` moves - and it runs no model, so
no runtime admission is consulted. The predictions are values the caller already holds, such as the
proposals a model returned for an image or a sequence.

```python
from visionset.kernel.domain.prediction_comparison import (
    GeometryMetric,
    MatchCriteria,
    PredictionSet,
)
from visionset.kernel.services.prediction_comparison_service import PredictionComparisonService

comparisons = PredictionComparisonService(workspace)
criteria = MatchCriteria(metric=GeometryMetric.BOX_IOU, iou_threshold=0.5, min_confidence=0.3)
predictions = PredictionSet(predictions=compared)  # ComparedPrediction values
comparisons.compare(job.id, predictions, criteria)  # one unit per asset of the job
comparisons.compare(job.id, predictions, criteria, source_id=source.id)  # one per occurrence
```

**What is ground truth.** The stored labels of a unit whose asset the job records a person judging:
`annotated`, `review_pending` or `accepted`, the [keyframe rule](annotations.md#keyframes-a-judged-annotation-at-an-occurrence).
Provenance does not decide it: a model's label a person confirmed is ground truth, and a
`pre_labeled` asset's labels never are. A unit at `unannotated`, `pre_labeled` or `skipped`, or whose
asset the job does not carry, is listed in `skipped` with its progress; its stored labels count in
`skipped_annotations` and its predictions in `unscored_predictions`, and neither enters a score.
A prediction is never ground truth. As with every progress reading, an asset a batch was cut over
already labeled opens `annotated` without anyone having looked again.

**What a unit is.** Without `source_id`, an asset the job carries, and a prediction's `unit_id` is the
asset id. With it, a frame occurrence of that source, and `unit_id` is the occurrence id: an asset
shown at two occurrences is two units, and its labels are ground truth at each.

**The protocol.** Every input is explicit: `metric` (`box_iou`, `mask_iou` or `polygon_iou`; the
two pixel metrics count pixels, a polygon lit at pixel centres), `iou_threshold` in
(0, 1], and an optional `min_confidence` in [0, 1]. Within each unit:

1. A prediction scoring below `min_confidence`, or carrying no score when one is set, is listed in
   `below_confidence` and left out. A score equal to the minimum is kept.
2. Geometry the metric does not measure - anything but a box under `box_iou`, a mask under
   `mask_iou` or a polygon under `polygon_iou`; a box whose area is not positive or is too large for
   two areas to be summed in floating point; a mask with no foreground pixel; a polygon with no area
   (the lobes of one that crosses itself do not cancel out) or too large to rasterize - is listed in
   `unsupported_annotations` or `unsupported_predictions`, never matched, never approximated, and
   never a miss or a false positive.
3. Labels and predictions of the same class are paired greedily by descending IoU, then annotation
   id, then prediction id. A pair counts when its IoU is at least the threshold; each label and each
   prediction pairs at most once. These are `matches`.
4. What is left is paired the same way across classes. These are `class_disagreements`: the
   geometry agrees, the class does not. They never count as matches.
5. A prediction still unpaired is a false positive; a label still unpaired is a miss.

**Scores.** Overall and per class, `ground_truth` is matches, disagreements and misses;
`predictions` is matches, disagreements and false positives. A disagreement counts once on its
label's class and once on its prediction's. `precision` is matches over predictions, `recall`
matches over ground truth, and `f1` their harmonic mean; each is `null` when its denominator is zero.

**Refusals.** `JobNotFound`; `BatchNotFound` or `WorkspaceCorrupt` when the job's batch or task
group is gone; `SourceNotFound` for a source outside the job's project;
`FrameOccurrenceNotFound` for a prediction naming an occurrence the source does not have, and
`AssetNotInJob` for one naming an asset the job does not carry. Criteria out of range, a missing
metric or threshold, and two predictions with one id are refused when they are built.

**Determinism.** Units come in asset id order, or occurrence position order; every list is sorted by
id. Equal workspace state and inputs give an equal report, whatever order the predictions came in.
The report carries `version` (currently 1) and no time. A finished job or a closed batch can be
compared, because it is a read.
