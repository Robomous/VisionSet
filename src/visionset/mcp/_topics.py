# usage: from visionset.mcp._topics import TOPICS
"""Long-form reference served as resources, so tool descriptions can stay short.

Every tool description is read on every session; the rationale and edge cases
behind pre-labeling, export and schema changes are read only when an agent needs
them. Each description names the resource that holds the rest, and
``tests/mcp/test_guide.py`` asserts every ``visionset://`` URI mentioned anywhere
is served.
"""

from __future__ import annotations

from importlib.resources import files
from typing import Final, NamedTuple


class Topic(NamedTuple):
    uri: str
    name: str
    text: str


PRE_LABELING_URI: Final = "visionset://pre-labeling"
EXPORT_URI: Final = "visionset://export"
SCHEMA_CHANGES_URI: Final = "visionset://schema-changes"
ANNOTATION_GEOMETRY_URI: Final = "visionset://annotation-geometry"
REPORTING_URI: Final = "visionset://reporting"

# docs/content/reporting.md, projected by the plugin bundle's generator, whose check fails on
# drift. Advisory text only: no tool of this server talks to GitHub.
REPORTING: Final = files("visionset.mcp").joinpath("reporting.md").read_text(encoding="utf-8")

PRE_LABELING: Final = """\
# Pre-labeling

Applies to `get_pre_label_plan`, `pre_label_batch`, `pre_label_job` and
`pre_label_project`. Pre-labeling asks a model connection to label assets and
writes what it finds at `pre_labeled`, never at `annotated`: nobody judged it, so
it stays editable and out of the dataset until somebody does.

## Which classes a run asks about

The batch's pinned schema is the prompt. A run does not ask about every class the
schema declares, only the ones the model's answer can be written as: a class
admitting a shape the run writes and demanding no attribute a prediction cannot
supply. An answer naming one of those classes, matched case-insensitively, is
written under the schema's own spelling. A schema with nothing askable is refused
before anything runs.

`get_pre_label_plan` is a single read that shows this before the long call:

- `asked_classes` is the prompt itself, in the schema's own spelling.
- `produces` is the shapes the run would write: every shape the connection's model
  answers in, or exactly `geometries` when you name some. A schema of polygon
  classes is askable of a model that answers polygons and refused for one that
  answers boxes; a boxes-only selection of a model that answers both leaves every
  polygon-only class out.
- `excluded_classes` names the rest, each with every reason: `no_producible_geometry`
  (the class admits no shape the model produces) and `required_attribute` (the class
  demands an attribute value and a model's answer carries none), and, for a
  classifier only, `name_collision` (another class's name reads as the same prompt
  word, so every class of the group is left out and `conflicts_with` names the
  others), and, for a detector-and-pose pipeline only, `incompatible_skeleton` (the
  class's keypoint spec does not name the pose model's joints in its order), and, for a
  text-recognition run only, `not_a_text_class` (the class designates no transcription). More
  than one can hold, which is why `reasons` is a list.
- Every class of the schema is in exactly one of the two lists;
  `schema_version` is the version both came from (the pin, or for a draft the
  active version), and a re-pin changes both.
- A `draft` batch can be planned before `approve_batch`. It has no pin yet, so its
  plan uses the project's active schema version and says `schema_pinned` false: it
  is provisional, since approval pins whatever version is active then and the
  draft's assets can still change. A `completed` batch is refused. Planning needs
  the connection set up but loads no model; running needs the batch started.

Pass the same `geometries` to the plan as to the run. Every run result carries its
own `plan`: read it whenever `assets_labeled` is lower than expected, because a run
that asked about two of five classes labels nothing under the other three and the
counters cannot say so.

## Geometries

A run writes every shape the model produces unless `geometries` says which. A model
declaring both a box and a polygon writes both for every region it answers with,
unpaired. `geometries` filters to the shapes named and a region in any other shape
is counted in `regions_discarded`. Naming a shape the model does not produce is
refused before anything runs.

## Which assets a run touches

Only assets nothing has touched, which is not the same as assets reading
`unannotated`. An asset already `pre_labeled`, annotated, skipped, awaiting review
or accepted is passed over, and so is an `unannotated` one that still carries
annotations from a round that was skipped and later restored (that sequence deletes
no labels). A frame already pre-labeled is never re-asked about by a plain call, at
any confidence. Nor does any call label an empty frame another batch confirmed while
that batch is open, or completed with the frame not yet in the dataset;
`assets_protected` counts those too.

`replace_model_labels` is the deliberate exception: it also reaches every frame
still `pre_labeled` and supersedes the model's labels with this call's answer, one
frame per transaction. A frame the model now finds nothing on returns to
`unannotated`; `annotations_replaced` says how many labels went. A frame anyone
edited, confirmed or skipped in the batch is never touched either way, and neither
is a frame another batch, open or completed, holds `annotated`, `review_pending` or
`accepted`, or one already in the dataset; `assets_protected` says how many were passed
over. The model's own labels from an earlier run in this job stay replaceable unless
another batch confirmed them after this job wrote them. This cannot be undone: read
`progress.pre_labeled` on `get_batch` or `get_job` first.

An asset somebody starts working while the call is running is passed over rather
than failing the call; `assets_skipped` says how many.

## What is discarded rather than fatal

- A region that could not be written as the class it named (a label naming no phrase
  asked for, or a shape the class does not admit or the model never declared) is
  discarded and counted in `regions_discarded`. A text-prompted detector answers with
  text decoded from spans over the prompt, so a span crossing the boundary between
  two phrases can answer with neither; a model declaring two shapes may answer in
  the one a class does not take.
- A mapped region with no overlap with a measured asset is counted separately in
  `regions_out_of_bounds`; an asset without dimensions remains eligible.

## Blocking, progress and interruption

These calls block until every job is done: a stdio server has no background worker,
so a queued run would answer with a job id nothing would ever claim (the REST API
queues it instead, because it has a dispatcher). The run does one forward pass per
untouched asset, so expect minutes for a batch of any size; on a CPU a local model
took about a minute and a half per image. A client that sends a `progressToken` gets
a progress notification as assets are considered, with the total once it is exact; a
client that resets its request timeout on progress keeps waiting, and one that
ignores progress must set its request timeout for the whole run.

Interrupting is safe. A plain run only writes to an asset nothing has touched and
commits one asset's labels in the same transaction as its move to `pre_labeled`, so
a cut-off call has entered some prefix of the assets and touched nothing else.
Calling again resumes with whatever is still untouched (plus, with
`replace_model_labels`, the frames still `pre_labeled`) rather than starting over or
double-writing.

Two ways to stop a run, both at an asset boundary: cancel the request itself
(the MCP cancellation notification), or call `cancel_pre_label` with the job id -
which also reaches a run the REST API or a terminal started. The frame in flight
commits or rolls back whole and the run's row reads `cancelled` in `get_job`'s
`pre_label_run`. Cancelling a `pre_label_batch` or `pre_label_project` request also
starts no further job; `cancel_pre_label` stops only the job it names, so a batch or
project call still running goes on to its next job. Cancelling a job with no live run
changes nothing. A run whose process is gone only stops once it is recovered: one
provably gone on this machine is settled by the next launch or server start, and one
whose owner cannot be shown alive (`owner_liveness` reads `unknown`) only when the
operator abandons it with `visionset job abandon-pre-label`. This server does not
offer that: ask the operator. `propose_annotations` and
`accept_proposals` are not runs: a proposal writes nothing, and an acceptance is one
transaction that lands whole or not at all, so neither has anything to cancel.

## Batch versus job

`pre_label_batch` runs once per open job and reports each as an item in `items`,
with its own `job_id` and `plan`; a job already `completed` is passed over, since a
batch finished half in the annotator is the ordinary case. `annotations_written` at
the top is the total. `pre_label_job` is the same run for one job and refuses a
`completed` one: naming a job is a decision to run it, and a finished one has
nothing left to write. The schema is pinned to the batch, so both ask the same
classes.

The whole selection is checked before anything runs, so a refusal leaves the
workspace as it was. A job that already has a live run asked the same way is not run
twice: the call waits for that run and reports the item `joined` (with its `run_id`),
and a progress message names the run and who holds it. A run a server's dispatcher
holds is waited on until that server finishes it or restarts. A run another caller
queued that nothing has started is run by this call instead: `completed`, with
`joined` true. Settings are compared as resolved, so leaving `task`, `prompt` or
`geometries` unset matches a run that named what they resolve to. A live run asked
differently (another connection floor, per-class floors, task, prompt, geometries,
`replace_model_labels` or label policy) is refused with `PRE_LABEL_RUN_CONFLICT`,
naming what differs; wait for it or `cancel_pre_label` it, then call again. One that
starts after the up-front check reaches its job as a `failed` item with that code.

`pre_label_batch` and `pre_label_project` always answer with a report, even when a job
fails part way. Each item has a `status` (`completed`, `joined`, `failed`, `cancelled`,
`skipped`), `joined`, `run_id` and, for a failure, `error` with `code` and `message`;
`failed` and `skipped` items lack the outcome counters, and so does a `cancelled` item
whose call stopped while waiting on another call's run. `counts` tallies the
statuses, `stopped` is true when the call itself was cancelled, and `failed` names the
first failure. A failure stops the run and the later jobs read `skipped`; earlier jobs
keep their labels, so the report is not atomic. Fix the cause and call again, which
resumes. `pre_label_job` has one job, so a failure there is an ordinary error.

Resuming is calling again. Each run records what it is made against before its first
forward pass: the pinned schema version, the connection's model and revision, the
floors, the resolved task, prompt and shapes, the label policy, whether it replaces,
the range and the content of the assets in it. A call that would resume a run
that stopped part-way (cancelled, failed or its process gone) under anything else is
refused with `PRE_LABEL_INPUTS_STALE`, so an interrupted run is never resumed with
mixed inputs; call as that run was asked, or set `replace_model_labels` to supersede its
unreviewed labels. `pre_label_job` alone takes `asset_range`, a window of `start` and `count` (at
most 1000) over the job's assets in its stored membership order: positions belong to one job,
so the batch and project tools take none.

## What a run wrote, by class

Each item that has an outcome carries `statistics.classes`: per label class, how many
annotations the run committed (`annotations`), how many of each geometry, and the
model's confidence in them (`known` and `unknown` counts, `minimum`, `maximum`,
`mean`). Only annotations this run wrote are counted: not discarded or out-of-bounds
regions, refused writes, frames passed over, existing labels, or labels a replacing
run superseded, so the class counts add up to `annotations_written`. Confidence is
the model's own score, absent for some models, not a calibrated probability, and never
derived from keypoint visibility; `mean` and the bounds are null when no annotation
carried one. `pre_label_batch` and `pre_label_project` add `statistics`, one entry per
project with the classes summed over its jobs (means weighted by annotation, not
averaged per job), and `statistics_unavailable`, the jobs whose recorded outcome
predates statistics. Those jobs are unknown, not zero: their item has no `statistics`.
An empty `classes` means the run wrote nothing.

## Task and prompt

Every run and plan takes an optional `task` (one of the model's offered tasks:
`detect`, `segment`, `classify`, ...) and `prompt`: `text_detect` sends the schema's
class names as words, `class_list` names them from the model's closed class list,
`unprompted` asks nothing and the model answers about the whole image. Omit both to
ask as before. The plan names the result as `prompt`, `tasks` and
`class_geometries`, and the run uses exactly that plan.

## Proposing before writing

`propose_annotations` asks about one asset and stores nothing. Each proposal has a
class, the model's own `label`, a `confidence` and a geometry in the asset's native
pixel frame. To keep some, pass `origin` and those proposals back unchanged to
`accept_proposals`: all are stored or none. `intent: unreviewed` (default) enters
an untouched asset at `pre_labeled`; `reviewed` means a person looked, and the asset
lands `annotated`. A stored label is never replaced, and a label a person reviewed
is never touched. An edited proposal is refused (`PROPOSAL_MISMATCH`); one made
against pixels, a schema pin or a model revision that has since changed is refused
(`PROPOSAL_STALE`) - propose again. Accepting twice stores once while the label is
stored; one a person deleted is written again. Set `reviewed` only when the person
explicitly accepted the proposals, never on your own judgment.

## Refusals

Before anything runs: a batch that is not `in_annotation`, a job that is
`completed` (`pre_label_job`), a task or prompt the model does not offer
(`UNSUPPORTED_TASK`, `UNSUPPORTED_PROMPT`), a schema with nothing askable, and a
deployment without the local runtime (the install command is in the message).
"""

EXPORT: Final = """\
# Exporting a release

Applies to `check_export`, `assess_recipe`, `export_release` and `replay_export_report`.

## Target or format

Give exactly one of `target` and `format`; both or neither is refused. A target is
the model the release will train (`list_export_targets` names them) and resolves to
the format that writes for it; the export then carries only the geometries that
trainer has a task for, and the report names the target. A format addresses no
trainer. So `target="yolov10"` can report a polygon class `dropped` where
`format="ultralytics"` reports it `supported`.

## What a check reports

`check_export` reads the release's frozen manifest and judges every class against
what the format declares it can write, so the numbers are exact. Each class has a
`status`:

- `supported`: written as it stands.
- `dropped`: not in the output at all. `excluded_annotations` counts those labels and
  `excluded_assets` the assets that arrive with at least one missing.
  `untagged_assets` counts the assets a single-tag format (`classification-dir`)
  leaves out whole because they carry no classification tag.
- `degraded`: in the output, reduced (a polygon written as its axis-aligned bounding
  box, as `yolov5-yaml` and `voc` do), counted by `degraded_annotations` and
  `degraded_assets`. `reason` says which.

`compatible` is the release verdict: true means the format loses nothing from this
release. `consent_required` is what `allow_lossy` gates: true when `compatible` is false,
when `uncarried` lists a task-relevant facet the labels hold that a lossy format does not
write (attributes, tracks, calibration, ...; confidence, provenance and groups are listed
but never ask), or when a lossy format does not say
what it loses; `export_release` then refuses until you pass it. The same report comes
back with that refusal and is written to the export directory as
`visionset-export-report.json`, so checking first is a convenience. When the export
would write none of the release's labels, `recipe` has a step the target's task cannot
serve, or the format cannot write what the release holds (two overlapping segments in
`coco-panoptic`), `refusal` carries the sentence `export_release` refuses with whatever
`allow_lossy` says, and `consent_required` is false. `format_notes` says what every export of the
format writes in place of something no release holds, such as `kitti`'s placeholder
calibration, and how many labels reach past their picture's edge and whether they are
cut to it; it asks for no consent.

A class with zero annotations never makes a release incompatible, whatever its
status; those rows are still listed with their zeros.

`compatible` is not a format's `lossy` flag in `list_formats`. That flag covers what
a geometry list cannot see (attributes, confidence, provenance) and is true of the
format forever; `compatible` is about the labels this release holds.

## Class selection

`include_classes` (keep only these) or `exclude_classes` (leave these out), never
both, narrows an export to some of the release's classes, named as the release froze
them; a class renamed or removed from the schema since still resolves by its frozen
name. The format numbers the retained classes, in the release's order, by its own
rules: the YOLO dialects from 0, so excluding the middle of `car`, `person`, `truck`
writes `car` as 0 and `truck` as 1, while COCO numbers from 1. Every image is handed
to the format, one left with no label written as a negative where the format writes
negatives (a classify tree writes no untagged image), and the release is unchanged.
`check_export`, `assess_recipe` and `export_release` take the same pair.

A removal is requested, not lost: it is never in `excluded_*`, `compatible` or
`consent_required`, so it needs no `allow_lossy`, and `allow_lossy` does not stand in
for it. The report's `class_selection` gives the selection, the retained classes in
order, each excluded class with the labels and assets it was removed from, and
`removed_annotations`, `affected_assets` and `removed_tracks`. An unknown class, both
lists, a blank name, a selection leaving no class, or no label in a labelled release,
or a recipe balance target on a removed class refuses with `INVALID_CLASS_SELECTION`,
and nothing is written.

## Destination

`dest` must be an absolute path outside the workspace, and either missing or an empty
directory; it is created if missing. Anything else is refused with
`EXPORT_DESTINATION_REFUSED`: a relative or `~` path, the workspace or a directory
inside or above it, a file, or a directory that cannot be created. A directory that
already holds files is refused with `EXPORT_DESTINATION_NOT_EMPTY` unless
`allow_non_empty=true`, and is never emptied; its files are counted in `file_count`
and `total_bytes`.

## Integrity

Every image the release names is checked against its content hash before anything is
written. A missing or altered one refuses the export with `EXPORT_SOURCE_UNREADABLE`;
`verify_release` says which.

## Lossy exports

A format that cannot express everything the release holds refuses until you pass
`allow_lossy=true`. That is a different gate from `confirm`: nothing is destroyed, and
what you consent to is an incomplete copy. It is asked only for a loss this release
would suffer: a class or asset the format cannot carry, or something its labels hold that
a lossy format does not write. A recipe the export refuses is refused before consent.
Call `check_export` for the numbers, or read the report off the refusal.

## Text regions

A release whose written labels include one of a class that designates a transcription
(`text` on the schema class) reports `transcription` in `uncarried` for every format that
does not write it, and asks for `allow_lossy` whatever the format's `lossy`. `coco` and
`cvat-images` keep the string as an ordinary attribute and say in `format_notes` that the
designation is not written. `icdar2015` is the
one format that carries it: a region's four whole-pixel corners and its transcription, with
`###` for a region whose boolean legibility attribute is false. It refuses a region still
awaiting a transcription, one reading `###` and one holding a line break, and writes only a
class that designates text.

## Depth maps

A release holding an image's depth map reports `depth` in `uncarried` when the format
writes no depth map or a `recipe` step drops it, and `depth_precision` when it
quantises one (`kitti-depth`, to within 1/512 m); both ask for `allow_lossy` whatever
the format's `lossy`. `depth-tiff` writes the metres exactly. Neither depth format
writes a label, so a labelled release reports its classes `dropped`.

## Report file

Every successful export writes `visionset-export-report.json` into `dest`, saying
what was and was not carried. It is the kernel's file, not the format's, and is
excluded from `file_count`.

## Recipes

`recipe` applies one of the project's pre-processing recipes (`list_preprocessing_recipes`):
every image is resized as the recipe says and augmented variants are written for the
train fold, named `<hash>-aug<k>` beside their source, or `<hash>-obj<digest>-aug<k>`
when a step such as `object_safe_crop` chooses its draw from the labels. The result separates
`source_file_count` from `augmented_file_count`, and `preprocessing` carries the recipe
as it ran, its hash, the Pillow version and a file-to-source mapping; the report on
disk carries the same. An augmenting recipe refuses a release published without a
split, a step refuses a geometry it cannot move, and `AUGMENTATION_INCOMPATIBLE` names
every step the export's target or the registry cannot vouch for, such as a flip over
keypoints a target trains for pose. `check_export` with the same
`recipe` refuses what the export would (the last as `refusal` on its report), and its
report is otherwise unchanged by it.
`list_augmentation_operations` lists every `op` and `version` an `augment` step can
name, the parameters it takes and the geometries and tasks it serves.
`list_recipe_presets` lists ready-made specs for common tasks to start from. A spec's
`balance` plans how many variants each train image gets toward class counts, never
automatically, and `preprocessing.balance` records each class's labels before and after.

## Assessing a draft recipe

`assess_recipe` takes a spec rather than a recipe name, so a recipe can be judged
before it is saved. It never refuses for the recipe: what `export_release` with
`allow_lossy=true` would refuse it with comes back as `refusal` (`code` and
`message`), beside `resolution`, every step's verdict and reasons per class and
geometry. When nothing refuses, `counts` says what the export would write:
`source_files` (the images the format reads), `augmented_files`, the files in each
fold (null without a split) and the labels a cropping resize cuts away
(`dropped_labels`) or down (`clipped_labels`), and the variant copies a lossy
augmentation such as `rotate` or `coarse_dropout` cuts away or hides past keeping
(`augment_dropped_labels`) or cuts down, hides in part or, as `fog` does an image-level
tag, hazes (`augment_clipped_labels`),
and `estimated_bytes`, an estimate and not a count:
the source blobs' sizes summed over the files written, null when one is missing.
An export over the budget (`VISIONSET_EXPORT_MAX_FILES`, `VISIONSET_EXPORT_MAX_BYTES`)
comes back as a `refusal` with code `EXPORT_BUDGET_EXCEEDED`, as `export_release` would
raise it. Consent is not judged: a refusal here comes before it, and whether
the export needs `allow_lossy` for a loss is `check_export`'s answer.

## Reproducing an export

The report of an export that augmented records, per written variant, the plan it was
drawn from (`plans`), with the Pillow version and the drivers that ran. Each variant
`k` of an image is seeded by the recipe, the image's content hash and `k` alone, so
`replay_export_report` re-derives every plan from the report's own recipe, without a
workspace, and compares. `match` means re-exporting the same release with the same
recipe here draws every variant as recorded, under the same codec and drivers;
`environment_differs` lists the codec or driver that differs, so the bytes may;
`mismatch` names the plans that disagree; `unrecorded` is a report from before plans
were recorded, or an export without a recipe.
"""

SCHEMA_CHANGES: Final = """\
# Changing a schema

Applies to `preview_schema_change`, `compare_schema_versions`,
`create_schema_version` and `repin_batch`.

## Additive and destructive

`diff.is_destructive` true means the proposal narrows the contract: a class or an
attribute is gone, or a class lost one of its geometries. `diff.destructive_classes`
names them, and applying it needs `allow_destructive=true`. Adding classes, optional
attributes or another geometry to a class is additive and needs no flag. Matching
against the current version is by exact class name, so a rename reads as one removal
plus one addition.

A keypoint spec counts too. Adding one to a class that already accepts keypoints, or
renaming, adding, removing or reordering its `names`, is destructive for that class's
keypoints annotations, and refused outright while any exist. Removing the spec, or
changing only its `skeleton`, is additive.

A text designation (`text`: the attributes holding a region's transcription, optional
legibility and reading order) is additive however it changes: adding, removing or moving
a role strands no annotation. Deleting or retyping a designated attribute is refused
unless the designation changes in the same version. The legibility attribute must be a
boolean: true is legible, false is unreadable.

## `is_refused` is the answer no flag changes

True means annotations already exist under a class the proposal drops, so
`create_schema_version` refuses outright however you call it. `blockers` names each
such class with how many annotations and assets it carries. Do not retry with
`allow_destructive=true`: that flag answers a different refusal and retrying is a
loop. Either keep the class, or delete the annotations `blockers` counts and preview
again. `list_blocking_assets` pages through the assets that carry them.

## Advisory

A preview locks nothing. Somebody can label a class between the preview and the
publish, in which case the publish refuses and that refusal is the authoritative one.

## Comparing versions

`compare_schema_versions` returns the same classification for two versions that
already exist. Order matters (1 to 2 and 2 to 1 are different questions) and a version
compared with itself is an empty diff. Its caller is `repin_batch`: a batch is judged
against the version it pinned at approval, so compare the pinned version (`get_batch`)
with the active one (`get_schema`) first. `is_destructive` false means the re-pin needs
no flag.
"""

ANNOTATION_GEOMETRY: Final = """\
# Annotation geometry

Applies to `add_annotations` and `update_annotations`. Every 2D coordinate is in the
asset's own pixels, never normalized. `type` selects the shape:

- `bbox`: `x`, `y` (top-left corner), `width`, `height`.
- `obb`: a rotated rectangle: `cx`, `cy` (its centre), `width`, `height` (both above
  zero) and `angle` in radians. The width side runs along `(cos angle, sin angle)` with
  y down, so a positive angle turns clockwise on screen. Stored canonical: `width >=
  height` and `angle` in `[-pi/2, pi/2)` (a square's in `[-pi/4, pi/4)`), so a read may
  spell a box differently from the write and still draw the same pixels.
- `polygon`: `points`, at least three `[x, y]` pairs; the ends join.
- `polyline`: `points`, at least two `[x, y]` pairs in order; the ends do not join.
- `polyline_3d`: `points`, at least two `[x, y, z]` triples in order, never pixels.
- `cuboid_3d`: `center` `[x, y, z]` (the box's middle), `size` `[length, width, height]`
  and `yaw` in radians. Every size is above zero: `length` runs along the heading,
  `width` across it. `yaw` lies within `[-pi, pi]` and is refused outside it rather
  than wrapped. No `visibility`.
- `mask`: a binary pixel mask over the whole asset. `size` is `[height, width]` and must
  equal the asset's pixel size (else `ANNOTATION_GEOMETRY_OUT_OF_BOUNDS`); `counts` is
  the COCO compressed RLE string over the pixels in column-major order, first run
  background. The runs must sum to `height * width`; uncompressed run lists are not
  accepted. Stored canonical, so a read may spell `counts` differently from the write.
  One mask is one annotation of one class: a class-id map becomes one mask per class.
- `keypoints`: `points`, at least one `[x, y]` pair in order. The position is the
  point's identity: points are never reordered, deduplicated, padded or truncated, and
  two may share a pixel. When the class declares a keypoint spec (`get_schema`), send
  exactly one point per name in the spec's order, or the write is refused with
  `KEYPOINT_COUNT_MISMATCH`; without a spec, any count of at least one is accepted.
  Optional `visibility` as for a polyline, below. The skeleton constrains no point.
- `classification_tag`: no coordinates.

The 3D frame depends on the asset's modality; see the next two sections.

## On an image, 3D labels need a calibration

On an image, 3D coordinates are metres in the camera's sensor frame (x right, y down,
z forward). A cuboid's `height` runs along y, `yaw` turns about +y (down), and the
heading is +x at `0`, in general `(cos yaw, 0, -sin yaw)`.

A `polyline_3d` or `cuboid_3d` is read against its asset's calibration: the asset's own override
when it has one, else its source's (`get_calibration`). Writing one to an asset with
neither is refused with `CALIBRATION_MISSING`; `set_calibration` first. No image-frame
bounds check applies to a 3D point.

## On a point-cloud scan, 3D labels use the source's frame

On a scan, 3D coordinates are in the frame its source declares (`lidar_flu`,
`lidar_rfu` or `camera_rdf`; the source's `frame`), not the camera's. A cuboid's
`height` runs along that frame's up axis; `yaw` turns counter-clockwise about up seen
from above, and at `0` the heading is the frame's forward axis: `(cos yaw, sin yaw, 0)`
on `lidar_flu`, `(-sin yaw, cos yaw, 0)` on `lidar_rfu`. On `camera_rdf` up is -y and the
heading is `(-sin yaw, 0, cos yaw)`: +z at `0`, not the +x an image uses on the same axes.

A scan needs no calibration, and `set_calibration` on one is refused with
`CALIBRATION_NOT_APPLICABLE`. A 3D label on a scan whose source declares no frame is
`CALIBRATION_MISSING`. A scan has no pixels: `bbox`, `obb`, `polygon`, `polyline`,
`keypoints` and `mask` on one are refused with `INVALID_ANNOTATION`;
`classification_tag` is accepted.

## A depth map is not an annotation

An image asset may carry one depth map: a per-pixel raster of z-depth in metres on the
asset's own pixel grid, with non-finite pixels meaning no measurement. It is no geometry
and no class, so it never goes through `add_annotations`: `get_depth`, `set_depth` and
`clear_depth` hold it. `set_depth` reads a file on this machine. A 16-bit integer image
needs `scale` (metres per count) and `invalid_value`; a map measured along the ray needs
`convention="ray"` and a calibration (`get_calibration`), and is converted to z-depth.
Each conversion comes back in `losses`. A map's `origin` is `measured` only when the person
says so (`measured=true`), else `imported`; `estimate_depth` records `estimated` and keeps a
supplied map unless the person agrees to `replace_supplied=true`. `publish_release` with
`exclude_estimated_depth=true` keeps estimated maps out of a release.

## Vertex visibility

A polyline, a `polyline_3d` or a `keypoints` may carry `visibility`, one state per point and
in the same order:
`0` unlabeled (nobody judged the vertex), `1` occluded (judged, and hidden), `2`
visible (judged, and seen). Only those integers are accepted; `true`, `"2"` and
`2.0` are refused, and so is `null`.

**Omit the key when you do not know.** An absent `visibility` means nobody said,
which is not the same as every vertex visible, and it is never answered as `null`.
A list whose length differs from `points` is refused, never padded or truncated.

**An update replaces the whole geometry, so resend it to keep it.**
`update_annotations` takes the geometry you send as the new one: if you move a
point and leave `visibility` out, the stored visibility is cleared. Copy it from
`list_asset_annotations`, and adjust it with the points — add or remove the state
of a vertex you add or remove.
"""

TOPICS: Final = (
    Topic(PRE_LABELING_URI, "pre-labeling", PRE_LABELING),
    Topic(EXPORT_URI, "export", EXPORT),
    Topic(SCHEMA_CHANGES_URI, "schema-changes", SCHEMA_CHANGES),
    Topic(ANNOTATION_GEOMETRY_URI, "annotation-geometry", ANNOTATION_GEOMETRY),
    Topic(REPORTING_URI, "reporting", REPORTING),
)
"""Every extra resource :func:`visionset.mcp.main.build_server` serves."""
