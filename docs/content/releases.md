# Releases

A release is an immutable snapshot of the project's [dataset](datasets.md). Its manifest
records the exact media and labels at publication, the schema used to validate them, and an
optional split recipe. Publish a new release to capture later edits or membership changes.

```python
from visionset.kernel.domain import SplitRecipe
from visionset.kernel.services import ProjectService, ReleaseService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    releases = ReleaseService(workspace)
    dataset = ProjectService(workspace).get_dataset(project.id)

    recipe = SplitRecipe(train=0.8, val=0.1, test=0.1, seed=42)
    release = releases.publish(dataset.id, "v1.0", split=recipe)
    releases.manifest(release.id)  # the frozen inventory, read back out of the blob store
    releases.verify(release.id)  # re-read and re-hash everything it names
    releases.assignment(release.id)  # the recipe, materialized over the frozen asset set
    releases.split_report(release.id)  # what that cut came to, per fold, with its warnings
    releases.preview_split(dataset.id, recipe)  # the same report before publishing; stores nothing
    releases.list(dataset.id)  # every release of that dataset, oldest first
```

## What publishing freezes

| Frozen into the manifest | Kept on the release row |
| --- | --- |
| Every asset in the trunk, by content hash, with its `uri` and dimensions | `tag`, `manifest_hash` |
| Every annotation on those assets, **copied** - geometry, attributes, provenance | `created_at`, `visionset_version` |
| The project's active schema version and its classes | `schema_version`, `asset_count`, `annotation_count` - a read cache |
| The split recipe, when there is one | The split recipe - a read cache, from manifest version 13 |
| The member assets consent covered, when a publish needed `allow_unreviewed` | `unreviewed_asset_count` - a read cache, 0 without consent |
| An asset's depth map, by the content hash of its samples, with its `origin`, when it carries one | - |
| The assets whose estimated depth map `exclude_estimated_depth` left out | `excluded_estimated_depth_count` - a read cache, 0 when none was left out |

A release holding depth states each map's `origin`. Publishing with `exclude_estimated_depth`
(CLI `--exclude-estimated-depth`) keeps every asset but leaves each estimated map out, so a dataset
that must hold only measured depth can be published and exported so; the release says how many it
left out in `excluded_estimated_depth_count`, and an export writes no map the release does not hold.
It is a publish option, not an export consent: the release is what is exported.

A release takes the trunk as it is when `publish` runs. Publishing is refused with 409
`RELEASE_HAS_UNREVIEWED_WORK` while an open batch has saved work on a member
asset, unless the caller consents (`allow_unreviewed`, CLI `--allow-unreviewed`); the rule, the
remedy and what consent does are in [what a release sees of the trunk](datasets.md#what-a-release-sees-of-the-trunk).
With consent, labels an open batch has saved but nobody has reviewed are included; the manifest
names those members in `unreviewed_consent` (manifest version 14). A member that lost its labels in
a batch which then skipped it, or was deleted, needs the same consent
([a member emptied and never settled](datasets.md#a-member-emptied-and-never-settled)). A member that had labels when an
open batch began and has none now is never included that way: publishing refuses with 409
`RELEASE_HAS_DELETED_LABELS` whatever the consent, because an empty label list would read as a
reviewed negative ([a member emptied under open work](datasets.md#a-member-emptied-under-open-work)).
A genuine negative cleared again in an open batch began with no labels and is released as one. An asset reviewed as empty is a member with no labels and exports as a
negative where the format can say so; a `skipped` or `pre_labeled` asset is never promoted into the
trunk. The exception is an asset already promoted: if a correction later marks it `pre_labeled` or
`skipped`, it stays a member and is released with whatever labels it holds, because promotion only
adds and nothing removes (see the open-batch guard above).

Curating an asset out of the trunk afterwards, labeling one of those assets again in a later
batch, or creating a new schema version changes **none** of the manifest. The labels are copies,
not references.

## Why two publishes agree byte for byte

Nothing time-, machine- or identity-specific goes inside the document: no timestamp, no tag, no
release id. That is why

```python
first = releases.publish(dataset.id, "v1")
second = releases.publish(dataset.id, "v2")  # nothing changed in between
assert first.manifest_hash == second.manifest_hash
```

holds as a property of the design rather than as something the service arranges. Two
consequences fall out of it:

- The manifest hash is a real fingerprint. Two releases with the same hash contain the same
  assets and the same labels, whoever published them and whenever.
- They share **one blob**. The store is content-addressed, so the second `put` is a no-op. That
  holds for the same content under the same split recipe: the recipe is part of the document from
  manifest version 13, so two releases of one dataset under two recipes are two documents.

Ordering is canonical rather than historical: assets sort by content hash and then by id, and an
asset's labels sort by id. The `Manifest` model applies that itself, on construction - a rule the
artifact depends on belongs to the artifact, not to the habits of whoever builds one. Which batch
an asset arrived in, and on which day, must never reach the bytes.

`Manifest.classes` is the one collection that is *not* sorted. A schema's class order is
authored - it drives how a labeling surface lists them - so it is part of the frozen contract.

**The manifest hash is a snapshot identity, not a universal content identity.** `ManifestAsset.uri`
is a workspace-local path, kept because an exporter names its output files from it. The same
images ingested on another machine produce a different manifest.

### The manifest's own format version

`manifest_version` names the shape of the document itself, independent of the workspace
database's format and of the package version. A build writes the **lowest version that can
express the release**: **3** for a release of images with no 3D label, **4** for one that holds
any, **5** for one that holds a point-cloud asset, **6** for one that holds an asset with a
group label, **7** for one that holds an annotation a track observes, **8** for one that
holds a rotated box (`obb`), **9** for one that holds an asset of an image-sequence source or
an observation whose timing is unknown, **10** for one that holds a `mask`, **11** for one
that holds an asset of a point-cloud sequence or a track observing a scan, and **12** for one
that holds a `keypoints` label or whose classes carry a keypoint spec, **13** for one
published with a split recipe, **14** for one whose publish consented to unreviewed work,
**15** for one published with a recipe that [cuts sequences](#keeping-a-sequences-neighbours-together),
**16** for one that held an asset carrying a depth map before origins were recorded, **17**
for one that holds a depth map now, or left an estimated one out, and **18** for one whose classes
designate a [text region's attributes](schemas.md#text-regions).

| Version | Since | What changed |
| --- | --- | --- |
| 1 | the first release | - |
| 2 | #584 | `LabelClass.geometries` became plural; a version-1 class's singular `geometry` still loads |
| 3 | #352 | a polyline may carry per-vertex `visibility` |
| 4 | #1038, #1045 | the `polyline_3d` and `cuboid_3d` geometries, and a `calibration` on each asset that carries one |
| 5 | #1046 | an asset's `modality`, and on a point-cloud asset its `point_cloud` metadata and the scan `frame` |
| 6 | #1147 | an asset's `group_label`, the group its importer placed it in |
| 7 | #1181 | `tracks`, each with the observations of it the release holds |
| 8 | #1160 | the `obb` geometry, a rotated pixel rectangle |
| 9 | #1199 | `sources`, each image-sequence source with the occurrences the release holds; a `timestamp` may be `null` |
| 10 | #1162 | the `mask` geometry, a run-length encoded raster |
| 11 | #1189 | a source's `kind`, `point_cloud_sequence` for a point-cloud sequence, and tracks over its scans |
| 12 | #1158 | the `keypoints` geometry and the class keypoint spec |
| 13 | #1315 | the release's `split` recipe |
| 14 | #1326 | `unreviewed_consent`, the members consent to unreviewed work covered |
| 15 | #1456 | a recipe's `group_by: "sequence"` and `block_size`, and under it each video frame's `clip_frames` |
| 16 | #1714 | an image asset's `depth`: the blob of its depth map, its valid pixel count and range, and its `source` |
| 17 | #1792 | a depth map's `origin` (`measured`, `imported` or `estimated`), and `excluded_estimated_depth`, the assets whose estimated map the publish left out |
| 18 | #1713 | a class's `text` designation: the attributes holding a text region's transcription, legibility and reading order |

An older document keeps the version it was written with, so its bytes and its hash never move and
`verify` still passes. Version 3 changes no existing bytes: a polyline with unknown visibility
**omits** the key rather than writing `null`, so it serializes exactly as it did under version 2.
What the bump announces is that a version-3 document *may* carry the key.

**The number is checked against the build and against the content.** A build refuses a
`manifest_version` above its own, and a key it does not know, because a manifest is read with
unknown keys forbidden - half-understanding hash-pinned evidence is worse than refusing it (see
below). Builds before #1315 did not compare the version, only the keys. The number is also checked
against the manifest's own content: a
document below version 4 that carries a calibration, or below version 5 that holds a point-cloud
asset, is refused, because its version claims a shape that cannot express what it holds. So a
version-2 build refuses a version-3 manifest only when that manifest carries a `visibility`; one
with no visibility recorded anywhere loads there unchanged.

Version 4 changes no existing bytes either. An asset's `calibration` is embedded only when the
asset carries a 3D label, and **omitted** otherwise - even when its source is calibrated - and a
release with no 3D label is still written as version 3. So a 2D release published now hashes
exactly as it did before 3D labels existed, and only a release holding one is refused by a
version-3 build. A manifest that carries a calibration under a version below 4, or a 3D label on
an asset with no calibration beside it, does not load.

Version 5 changes no existing bytes either. `modality` is **omitted** when it is `image`, so a
release of images is still written as version 3 or 4 with the hash it always had. A point-cloud
asset carries `"modality": "point_cloud"`, its `point_cloud` metadata (format, point count,
bounds, fields) and the `frame` its source declares, and never a `calibration` or a pixel size; a
manifest holding one under a version below 5 does not load, and neither does a pixel-space label
(`bbox`, `polygon`, `polyline`) on a scan.

Version 6 changes no existing bytes either. `group_label` is **omitted** when an asset has none,
so a release of unlabelled assets keeps the version and the hash it had. The label is copied
whatever the release's split recipe says: the document is a function of content, and a recipe is
not content. A manifest carrying a group label under a version below 6 does not load.

Version 7 changes no existing bytes either. `tracks` is **omitted** when no track observes an
annotation the release copies, so an untracked release keeps the version and the hash it had. A
track is listed as its `id`, `source_id`, `label_class` and `external_id`, with only the
observations whose asset **and** annotation the release holds - a frame the release does not
contain is simply absent, and a track left with none is not listed. Each observation is the
occurrence's `position` and `timestamp`, its `asset_id` and its `annotation_id`. Observations sort
by position, never by when they were recorded, and tracks by source, then the position each is
first observed at, then id, so two publishes of an unchanged dataset still agree byte for byte. An
asset that occurs at two positions appears under both, once per annotation. A manifest carrying
tracks under a version below 7, or an observation naming an annotation the document does not hold,
does not load. An export hands its format the tracks cut to the annotations it carries.

Version 8 changes no existing bytes either. It adds a geometry and no key anywhere else, so a
release with no rotated box keeps the version and the hash it had; a manifest holding an `obb`
under a version below 8 does not load. The box is copied in its canonical spelling (see
[annotations](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)), so two publishes of
an unchanged dataset still agree byte for byte.

Version 9 changes no existing bytes either. `sources` is **omitted** when the release holds no
asset of an `image_sequence` source, so such a release keeps the version and the hash it had. A
source is listed as its `source_id` with every occurrence whose asset the release holds, observed
or not, each as `position`, `timestamp` and `asset_id`, in position order; sources sort by id. A
position the release holds no asset for is absent, so an exporter writes every held frame and
leaves only those positions as gaps. A video source is not listed: its frames are its own clip's.
A `timestamp`, here or on an observation, is `null` where the source recorded no timing, as a CVAT
task does - which is not the same document as `0`. A manifest carrying `sources` or a `null`
timestamp under a version below 9, an occurrence naming an asset it does not hold, or an
observation that disagrees with the occurrence its source lists at that position, does not load.
An export cuts `sources` to the assets it hands its format, as it cuts tracks.

Version 10 changes no existing bytes either. It adds a geometry and no key anywhere else, so a
release holding no `mask` keeps the version and the hash it had; a manifest holding a `mask` under
a version below 10 does not load, and a build that predates the geometry refuses a version-10
manifest, since it does not know the `mask` type. The mask is copied in its canonical spelling (see
[annotations](annotations.md#a-mask-is-run-length-encoded-pixels-over-the-whole-asset)), so two
publishes of an unchanged dataset still agree byte for byte. Three exporters write a mask whole,
[`coco`](#the-coco-format) as RLE, [`segmentation-png`](#the-segmentation-png-format) as a
class-index PNG and [`coco-panoptic`](#the-coco-panoptic-format) as one segment of an RGB segment
map; every other export reports each one **dropped**, never degraded.

Version 11 changes no existing bytes either. A source in `sources` gains a `kind`, **omitted** for an
image sequence, so a release holding no point-cloud sequence keeps the version and the hash it had.
A point-cloud sequence, such as an imported nuScenes scene, is listed like an image sequence with
`kind` set to `point_cloud_sequence`, and its tracks observe `cuboid_3d` labels on its scans. A
manifest listing a point-cloud sequence, or a track observing a scan, under a version below 11 does
not load, and neither does a source listing an asset of the other modality. The formats that write
tracks, [`mot`](#the-motchallenge-format) and [`cvat-video`](#the-cvat-xml-formats), open images
only: they report the scans **dropped** by modality and write nothing for them.

Version 12 changes no existing bytes either. A release holding no `keypoints` label, and none of
whose classes carries a keypoint spec, keeps the version, bytes and hash it had; a manifest using
either under a version below 12 does not load, and a build that predates them refuses a version-12
manifest. The spec is part of each class in the manifest, omitted when unset, and the release gate
re-checks every keypoints label's count against the active schema (see
[schemas](schemas.md#a-keypoints-class-may-name-its-points-and-join-them)). Two exporters write
keypoints whole: [`coco`](#the-coco-format) as keypoint rows and [`ultralytics`](#ultralytics) as a
pose dataset. Every other export reports each such class **dropped**, never degraded, and needs
lossy consent for it.

Version 13 changes no bytes of a release published without a recipe, which keeps the version and the
hash it had: `split` is **omitted** when there is none. A release published with one is written as
version 13 and carries the recipe as it was given, so the hash pins the folds as well as the content,
and a build that predates it refuses the manifest. The row keeps its copy as a cache, and `verify`
reports a row whose recipe disagrees with the document in `cache_mismatches`. **The manifest is the
authority for the folds**: `assignment`, `split_report` and every export cut by the manifest's recipe,
so a row edited after publication moves no fold. A manifest older than 13 cannot vouch for the row
either way, so for those the row is taken at its word. That includes every release published
**without** a recipe: its manifest is below 13, so a recipe written onto its row afterwards is not
detected by `verify`, and `assignment` and exports would use it. The recipe is tamper-evident only
for a release published with one under this build. `ReleaseOut.split` serves the row's recorded copy
of the recipe, so the API and the UI show that copy; `verify` is the check that the manifest agrees.

Version 14 changes no bytes of a release that needed no consent: `unreviewed_consent` is
**omitted** then, including when `allow_unreviewed` was passed and nothing blocked. A publish whose
consent lifted the [guard](datasets.md#what-a-release-sees-of-the-trunk) is written as
version 14 with `unreviewed_consent.asset_ids`, every member asset with unreviewed work, sorted
by id and not capped as the refusal's list is, and a build that predates it refuses the manifest.
The row caches the count as `unreviewed_asset_count`, and `verify` reports a row that disagrees with
the document at any version, since a document that cannot record consent records none. An earlier
release, consented or not, is never rewritten: one published with consent before version 14 records
nothing and its row reads 0.

Publishing content that needs a newer version than an older build wrote still produces a
different manifest hash, because the version number is part of the document.

A manifest this build does not know how to read - written by a newer build, so it carries a field
or a version this one lacks - is refused as `WorkspaceCorrupt` and never read partially, so
`manifest`, `assignment`, `split_report` and `verify` fail on it rather than cut folds from a
document they only half understand.

### A 3D label travels with its calibration

Publishing copies, beside every asset that carries a 3D label, the calibration that applied to it
at that moment - the asset's own override, else its source's - so the release can be read
without the workspace. An asset carrying one with no calibration refuses the publish with
`CALIBRATION_MISSING` (409), and one whose calibration was measured at another size than the
asset with `CALIBRATION_RESOLUTION_MISMATCH` (422). One installed format writes a 3D geometry:
[`kitti`](#the-kitti-format) writes a `cuboid_3d` on a scan. No format writes a `polyline_3d`, and
none writes a 3D label on an image. Every other format, and `kitti` for a `polyline_3d`, reports the
class **dropped**, with its annotation and asset counts, and needs `allow_lossy` like any other
loss. The drop happens before pre-processing, with or without a target, so a resize or flip in the
export's recipe never refuses over a 3D label the format would not write anyway.

### A scan travels with its frame

A point-cloud asset is read in its source's declared frame, not against a camera calibration, so
publishing copies that frame beside every scan, labelled or not. A `cuboid_3d` on a scan has its
yaw about that frame's up axis. See [sources.md](sources.md#point-cloud-directories-and-their-frame).

### Which schema version a release pins

The project's **active** version - the highest one - with its classes. Each copied annotation
still carries the version its own batch pinned, and those can differ: two batches approved
against two versions can both be promoted into one trunk. Publishing validates every copied
annotation against the active schema before freezing the manifest. If any do not conform, it
refuses with the affected class counts; reconcile that content before publishing.

That publication gate makes newly created manifests internally schema-consistent. Exporters still
defend against undeclared classes when reading archived or externally supplied malformed manifests,
because those documents may not have come through this publication path.

## Verification

```python
report = releases.verify(release.id)
report.ok  # everything present and unaltered
report.missing  # content hashes with no blob at all
report.corrupt  # blobs present whose bytes no longer hash to their own name
report.checked  # how many were actually read
```

`verify` **re-reads and re-hashes**. `BlobStore.exists` answers whether a path *named by* a hash
is there, which proves nothing about what is in it - a content-addressed store does not verify
itself, and that is the whole reason this method exists. `exists` is used only to tell a missing
blob from a corrupt one.

Every blob the manifest names is walked: each asset's own, and the depth map of each asset that
carries one (manifest version 16 or 17), so `checked` counts blobs rather than assets.

The manifest is settled first. If its own bytes no longer hash to `manifest_hash`, the report
says `manifest_intact=False`, `checked=0`, and the walk stops: a document that has been altered
is not an inventory worth trusting, and reporting assets missing on the strength of a tampered
list would be worse than saying nothing.

The row's cached `schema_version`, its two counts, its `unreviewed_asset_count`, its
`excluded_estimated_depth_count` and, for a manifest of version 13 or later, its split recipe are
checked against the parsed document as well.
Anything in `cache_mismatches` is a bug in the build that wrote the row, not damage to the
workspace - a cache nobody checks is a fact nobody can trust.

## Quality

`QualityService.assess_release(release.id)` reads a release without changing it: `verify`'s findings,
the split report's warnings, class coverage and, given a format or target, the export loss
`check_export` computes. The only refusals at publish time remain the existing ones (a tag already taken,
no schema, an empty trunk, labels the schema rejects, unreviewed work, a 3D label without a matching
calibration); the report adds none. Each issue names the guard
that enforces it or says it is report-only. See the [quality report](quality.md).

## The split recipe

Declarative and stored, never materialized into the release:

```python
SplitRecipe(train=0.8, val=0.1, test=0.1, seed=42)
```

The fractions must add up to one, checked with a tolerance because `0.7 + 0.15 + 0.15` is
`0.9999999999999999` in binary floating point. An all-train recipe is legal. An invalid recipe
cannot be constructed at all - the refusal is pydantic's, like every other per-value rule in the
domain.

`releases.assignment(release_id)` turns it into folds, **from the manifest's frozen asset set**.
Reading live membership there would let a curator change a published release's folds by editing
the trunk afterwards, which is precisely what a release exists to make impossible.

The assignment is deterministic without a random number generator. Each asset is keyed by
`sha256(seed:content_hash)` and ordered by that key, so the result depends on the seed and on the
set - never on the order assets are passed in, on how many there are, or on the Python
implementation.

**Identical bytes are one unit.** Two assets holding the same content are the classic train/test
contamination, so every asset sharing a content hash lands in one fold, with or without grouping.
A manifest that `publish` writes never holds two: a project stores one asset per content hash
(`uq_asset_project_content_hash`), and ingesting the same bytes again reuses that asset - see
[ingest.md](ingest.md#identity-is-content-origin-is-provenance). The rule guards a manifest built
any other way, by hand or by a tool reading the format, and the split depends on the document
alone. A unit is keyed as its first member is, so
a duplicate adds no unit and moves no other asset - without grouping, or for a copy that carries no
label. Under `group_by`, a copy that brings a label to an unlabelled asset re-keys that unit by the
group, and one carrying an existing label merges units, so either can move other assets of its unit.
Keying on content rather than the asset id also
means a re-ingest into a fresh project reproduces the split, every id being new.

**Releases cut before this changed can re-cut differently.** Until #1315 a duplicate was only placed
next to its twin, so a fold boundary could separate them. A release published before that, whose
manifest is older than version 13, is cut by its row's recipe under the current rules, so a
manifest holding exact duplicates can come out with other folds than an export written back then.
A published manifest holds none, for the reason above, so this reaches only one built another way.
Publish a new release to pin the folds; the old one keeps its manifest and its hash.

Counts come from largest-remainder apportionment over **units**, with the last fold taking the tail
of the ordering outright. One asset under a `0.8/0.1/0.1` recipe is one training asset, not a rounding
error that loses it, and no asset can go missing to an argument about arithmetic.

### Keeping a group in one fold

Neighbouring frames are not identical bytes, so keying on content does not keep them together.
nuScenes keyframes are half a second apart and a scene holds about forty of them; split per asset,
every scene lands in all three folds and validation holds near-copies of training frames. On
`v1.0-mini` under `0.8/0.1/0.1` with seed 0, all ten scenes do.

A recipe can therefore ask for grouping:

```python
SplitRecipe(train=0.8, val=0.1, test=0.1, seed=42, group_by="group_label")
```

`group_label` is a name written on an asset at first arrival. It comes from one of two places: a
directory ingest that [declares a capture group](sources.md#declaring-a-capture-group) - one
ingest call is one group, so ingest each clip, scene or session on its own - or an importer whose
format names one, as the [nuScenes import](import.md#formats) writes the scene's name. Nothing
else writes it, and nothing infers it. It is provenance, like a source:
never rewritten by a later ingest or import, and a name rather than an id,
so a re-ingest into a fresh project under the same label reproduces the split. The manifest
carries it, so the folds are cut from the document alone. With `group_by`:

- Every asset sharing one label is a single unit, keyed by `sha256(seed:group:label)`. An asset
  with no label is a unit of its own, keyed exactly as above. A group never straddles a fold.
- **Units merge transitively over bytes and labels.** A copy of one scene's frame filed under
  another scene's label makes the two scenes one unit, keyed by the smallest of its labels; an
  unlabelled copy of a labelled frame joins that frame's group and changes no key.
- **The fractions apply to groups, not assets.** Ten scenes under `0.7/0.15/0.15` are seven, two
  and one scenes, however many keyframes each holds, so **fold sizes in assets are approximate** -
  as close to the fractions as the groups are equal. A single group lands whole in the fold with
  the largest fraction, and a fold may be empty.
- Everything else holds unchanged: no asset goes missing, ties break on the label and then the
  asset id, and the result depends only on the seed and the set. Over assets that carry no label,
  a grouped recipe cuts exactly the folds an ungrouped one does, so it is not refused there.

```mermaid
flowchart LR
    M["frozen manifest<br/>content hash + group_label per asset"] --> U["union-find over<br/>bytes and labels"]
    U --> K["units keyed by<br/>sha256(seed:key)"]
    K --> A["largest-remainder<br/>apportion to folds"]
    A --> F["train / val / test<br/>no unit spans folds"]
    U --> R["split_report<br/>same units, warnings"]
```

The cut reads only the frozen manifest, so it is reproducible from the document alone: the
snapshot's identity (`manifest_hash`, which covers asset ids) and the split's reproducibility
(by content hash and label, which survive a fresh workspace) are separate facts. A re-ingest into
a fresh workspace names a different snapshot and cuts the same folds by content.

**Grouping is opt-in.** `group_by` defaults to none and is **omitted** from a stored recipe that
does not group, so every recipe stored before it existed - and every split it cuts - is the same
bytes and the same folds it always was.

**Frames cut from a video clip are grouped only when the import declares a label.** A clip's
`source_id` is a per-project id, so a re-import would not reproduce a split keyed on it, and the
clip's own bytes are never seen by the server. The stable key is therefore one the caller names:
a clip import started with `group_label` writes it on every frame it creates, exactly as a
directory ingest does, and the label is a name that survives a fresh workspace. A clip import
started without one leaves its frames unlabelled, so a grouped recipe cuts them one by one and
`partial_group_labels` counts them. The browser's clip screen offers no field for the label yet, so
today it is reached through the SDK or `POST /projects/{project_id}/video-imports`, or by exporting
frames to a directory and ingesting them under one. A frame whose bytes the project already held
keeps the label it arrived with.

### Keeping a sequence's neighbours together

A group label keeps a whole clip in one fold, which is the right cut for many clips and no cut at
all for one: a single clip under one label lands whole in train. Frames of one clip are also not
identical bytes, so a per-asset split scatters neighbours - near-copies - across all three folds.
On a 95-frame clip under `0.7/0.15/0.15`, a per-asset split leaves dozens of neighbouring pairs in
two folds.

A recipe can therefore cut each sequence into contiguous blocks:

```python
SplitRecipe(train=0.7, val=0.15, test=0.15, seed=0, group_by="sequence", block_size=10)
```

```bash
visionset release publish -p P --tag v1 --split 0.7,0.15,0.15 --group-by sequence --block-size 10
```

A **sequence** is an ordered source: a clip imported in the browser or ingested by the server, whose frames carry their
grid position (see [ingest.md](ingest.md)), or an imported image or scan sequence, whose
occurrences the manifest lists in `sources`. With `group_by: "sequence"`:

- Position `p` of a source falls in block `p // block_size` of that source. Every asset drawn in
  one block is one unit, keyed by `sha256(seed:block:source:index)`, and units are ordered and
  apportioned exactly as groups are. **A block never straddles a fold**, so two neighbouring
  frames sit in two folds only where one block ends and the next begins.
- **Blocks sit on the source's own grid**, not on the positions the release happens to hold, so
  dropping or adding a frame never moves another block's boundary. Positions are extraction-grid
  ordinals: at 2 fps, `block_size=10` is five seconds of footage. On an exact-count source a
  position is a sample at its range's own spacing, with gaps between ranges left unused, so
  `block_size` counts those samples rather than seconds.
- Identical bytes join the blocks they appear in, as they join groups - a static shot can put two
  blocks of one clip in one fold. An asset in no sequence is cut on its own.
- `block_size` is required with `group_by: "sequence"` and refused without it. It has no default,
  because the block that keeps neighbours together depends on the extraction rate and on how fast the
  scene changes. Larger blocks leave fewer boundaries and coarser fractions.
- Deterministic: the result depends only on the seed, the block size and the set. A clip's source
  is a per-project id, so a re-import into a fresh workspace is a different sequence and can cut
  differently; pin the folds by publishing once.

Two cuts are **refused** with `409 SEQUENCE_SPLIT_REFUSED` before anything is written, rather than
published with a warning: one where no asset sits in a sequence, which would cut frame by frame,
and one where the blocks leave a fold with a positive fraction empty - a sequence too short for its
blocks cannot be split honestly. The message counts the sequences, blocks and units, and names the
empty folds; `detail` carries the same as `reason` (`no_sequence` or `empty_folds`), `empty_folds`,
`block_size`, `sequences`, `blocks`, `joined_blocks` and `units`. Lower `block_size`, add frames, or set that fold's fraction to `0`.

The manifest lists each video frame's `clip_frames` (source, position and timestamp) under this
recipe only, and is written as version 15; a release under any other recipe keeps the bytes it
had. `split_report` counts blocks in `groups`, assets in no sequence in `unlabelled_assets`, and
blocks joined by identical bytes in `bridged_labels`.

**The supported path for a video.** Ingest the clip in the browser, or on any surface with an
installed FFmpeg ([server-side video ingest](ingest.md#server-side-video-ingest)); either keeps each frame's position. Then
publish with `--group-by sequence --block-size N`, or in the browser as below.

**In the browser**, the Publish dialog's split offers *Keep together*: *Nothing*, *Sequence* with the
frames per block, or *Group label*. It warns, without holding the publish back, when *Nothing* is
chosen and the dataset holds frames of a sequence, or when *Group label* is chosen for such a dataset
and no member has a label. Both read the dataset's stats: `sequenced_asset_count`, the members sharing
a sequence with another member, and `group_labelled_asset_count`.

**What this leaves.** The pairs at block boundaries are still neighbours in two folds;
`sequence_boundaries` counts them. Blocks do not eliminate temporal leakage, and densely sampled
exact counts make neighbours closer. Frames extracted from a clip outside VisionSet and ingested as
stills carry no position, so they are not a sequence: ingest each stretch of the clip under its own
[capture group](sources.md#declaring-a-capture-group) (`visionset ingest DIR --group-label
stretch-1`, one call per stretch) and split with `--group-by group_label` instead. The rule and what it rules out are recorded in
[A sequence split cuts contiguous blocks](architecture/decisions/a-sequence-split-cuts-contiguous-blocks.md).

### What the cut came to

```python
report = releases.split_report(release.id)
report.train.assets, report.train.units  # assets in the fold, and the units they were cut as
report.train.groups  # distinct group labels in the fold; 0 for a recipe that does not group
report.train.annotations  # {"car": 41, "sign": 17}, every class of the release, zeros included
report.train.requested, report.train.actual  # the recipe's fraction, and the share of assets got
report.warnings  # [SplitWarning(code="empty_fold", message=...), ...]
report.balance  # labels, assets and prevalence per class and fold, and how even they are
```

The report is computed from the same units as `assignment`, over the frozen manifest, so the two
cannot disagree. It lists no asset id. Class counts are annotations in the manifest, per class
name. **Fold sizes count units, so ratios in assets are approximate**: one scene of a hundred
frames beside nine of one is a single unit, and `actual` shows how far the assets drifted from
`requested`. Warnings never refuse a publish and never change a fold. Each is a stable `code` with a
message, an open vocabulary a client must tolerate:

| Code | Raised when |
| --- | --- |
| `too_few_units` | The cut has fewer units than folds with a positive fraction, so a fold stays empty whatever the seed or the fractions. Raised once, before the `empty_fold`s it causes. |
| `empty_fold` | A fold with a positive fraction received no asset. The message gives the cause: fewer units than folds (beside `too_few_units`), or a fraction too small to round to one unit, which a larger fraction fixes. |
| `no_group_labels` | The recipe groups and no asset carries a label, so it cut per asset. |
| `partial_group_labels` | The recipe groups, some assets carry a label, and some unlabelled ones share no bytes with a labelled asset; the message counts both. Those were cut one by one, so frames correlated with them can land in other folds. |
| `labels_bridged` | Identical bytes joined group labels into one unit, so those groups share a fold. |
| `duplicates_merged` | Identical bytes removed units from the cut, so the fractions count fewer units than assets or declared groups. |
| `no_sequences` | The recipe cuts sequences and no asset sits in one. A publish refuses this; the code reaches only a report over a manifest built another way. |
| `unsequenced_assets` | The recipe cuts sequences and some assets sit in none and share no bytes with one that does; those were cut one by one. |
| `blocks_bridged` | Identical bytes joined sequence blocks into one unit, so those blocks share a fold. |
| `sequence_boundaries` | The recipe cuts sequences and some pairs of neighbouring held positions of one source sit in two folds; the message counts them. Every such pair is at a block boundary. |
| `class_missing_from_fold` | A class labelled in more units than there are folds with a positive fraction is absent from a non-empty one of them; the message names the folds it is absent from and the ones that hold it. A class in few enough units that no cut could reach every fold is not reported. |

`too_few_units` and `empty_fold` describe one situation from two sides, so both are raised: the
first says no seed or fraction can fill every fold and the remedy is more data or finer groups, and
each `empty_fold` names a fold, which is the evidence the [quality report](quality.md) lists. An
`empty_fold` with no `too_few_units` beside it is a fraction too small for the number of units.
`fold.groups` counts the labels a fold holds, so a validation fold of one scene reads `groups == 1`
however many frames that scene has.

#### Class balance per fold

`report.balance` says which classes each fold supports, by the rules of
[statistical definitions](statistical-definitions.md). `classes` has one row per class, declared or
only labelled (`declared: false`), with a cell per fold: `annotations`, the distinct `assets` that
hold the class, and `prevalence`, those assets over the fold's eligible assets. `train`, `val` and
`test` describe each fold's assets and its imbalance:

| Field | Meaning |
| --- | --- |
| `labeled` | Assets with at least one label |
| `negatives` | Unlabelled assets the publish's consent does not name. Usually settled as empty, but see the limits below |
| `unreviewed` | Unlabelled assets with unreviewed work the publish consented to. Neither positive nor negative, so they are in no prevalence |
| `eligible`, `reason` | `labeled` plus `negatives`, and why it is zero when it is |
| `annotation_imbalance`, `asset_imbalance` | Largest support over the smallest among the declared classes: `ratio`, `present_ratio` over the classes that have support, the `absent` classes, and a `reason` for a null |

Three situations that all look like "nothing here" read differently:

| Situation | Reads as |
| --- | --- |
| A class is absent from a fold | A prevalence of 0, the class in `absent`, no `ratio`, and `present_ratio` over the rest |
| The fold holds no asset | A null prevalence, `absent` empty, and the reason *the fold holds no asset* |
| Every asset's review is unknown | A null prevalence, `absent` empty, and the reason *no asset in the fold has a label or a known review* |

Balance is evidence, not a verdict: nothing refuses a publish on it, and there is no threshold for
too uneven. What is known of a review comes from the manifest alone, which sets these limits:

- An unlabelled asset is `unreviewed` only when the publish recorded consent for it. A release
  published before manifest version 14 recorded none, so every unlabelled asset of it counts as a
  negative.
- An asset that lost its labels in a correction which then skipped it, or whose correction batch was
  deleted, needs consent now and counts as `unreviewed`. In a release published before workspace
  format 50 it counts as a negative although nobody judged it empty, and the manifest cannot tell
  it apart.
- An unlabelled asset touched in an open correction counts as `unreviewed` even if an earlier batch
  settled it empty.
- The counts can therefore differ from the live `reviewed_negatives`
  [metric](analytics.md), which reads the batches as they are now.

**What this does not guarantee.** Only exact duplicates and declared groups are kept together.
Near-duplicates (a re-encoded or resized copy, a burst of similar frames) have different bytes and
are not detected, and correlated assets nobody gave a group label are cut apart. Frames of one video
source are kept together only under a [sequence split](#keeping-a-sequences-neighbours-together) or a
declared group label. A clean report means no exact duplicate straddles a fold, not that no leakage exists.
The [split-leakage report](quality.md#split-leakage) lists the pairs across folds that one
sequence, one group label or stored image vectors tie together, for a person to review.

What keeping correlated data together needs from the user, today:

- **A group label on every correlated asset.** Declare one when ingesting each clip, scene or
  session ([sources.md](sources.md#declaring-a-capture-group)); the
  [nuScenes import](import.md#formats) writes one, other importers do not. A label is only written
  at an asset's first arrival and cannot be edited afterwards, so for data already in a project
  without one, ingest it into a fresh project with the label. `partial_group_labels` says how many
  assets were cut alone.
- **One label for everything that shares a scene.** Two clips of one place are one group only when
  they carry one label; under two labels they are two groups unless identical bytes bridge them.
- **Enough groups for the folds.** The fractions apply to groups, so three folds need at least
  three, and `too_few_units` says when there are fewer. A class held by fewer groups than folds can
  only reach some of them, and is not reported as missing.

An export writes these folds and no others. The assignment is cut once, over the whole frozen
manifest, and handed to the format plugin as `assignment=` beside the manifest; the plugin
places each asset by it and never cuts its own. That matters when a release holds images and
scans: an image format is handed only the images, and a cut by count over fewer assets would draw
other boundaries, so its folds would stop matching `assignment` and an augmented variant, generated
for a train asset, could land in `val`. A plugin whose `export` does not take the keyword is
called without it, as before.

Identical bytes also bind blocks. A frame that two sequence sources both hold is one asset, and a
fold may not contain half of an asset's units, so blocks joined by shared content form one unit and
land in one fold. Re-ingesting a clip at a second rate is the usual cause, and the folds then come
out away from the requested fractions; the warnings name how many blocks were bridged and how many
units merged. The grouping is the leakage protection and stays on. Ingest tells you when a clip
shares frames with an earlier source ([Shared frames with earlier
sources](ingest.md#shared-frames-with-earlier-sources)), and the exact fractions are not promised
when the sharing makes them unreachable.

### Previewing a split

A split is easiest to judge by looking at it, and a release is the wrong thing to look with: it is
immutable and has no delete, so every candidate published to see what it cut stays in the project
under its tag. `preview_split` builds the snapshot a publish would freeze now, through the same
checks, and returns the report `split_report` would give for a release published with that recipe.
It stores no release, blob, job, event or change-log entry. From the CLI, `visionset release
split-preview` shows the fold coverage after sources that share frames have been ingested, before any
release exists.

```python
preview = releases.preview_split(dataset.id, SplitRecipe(train=0.6, val=0.2, test=0.2, seed=2))
preview.asset_count, preview.annotation_count, preview.schema_version
preview.unreviewed_asset_count  # non-zero only with allow_unreviewed=True
preview.report  # the SplitReport, balance and warnings included
preview.evidence_revision  # a digest of what it was read from
preview.token  # opens the members through PreviewScopeService.split_members; None, with token_reason, for a recipe too long to carry
```

The preview is **provisional**. Promoting a batch, editing a label or publishing a schema version
before the real publish can change it, so publish soon after choosing. It is refused for whatever
a publish would refuse about the dataset, with the same code: an empty dataset, deleted labels,
unreviewed work unless `allow_unreviewed=True`, a schema blocker, a sequence recipe over data
with no sequences. It does not check that a tag is free, because it takes none. The recipe is
validated as it is for a publish, and warnings never refuse anything.

At a terminal, try candidates, read each report, then publish the one you chose:

```bash
visionset release split-preview --project road-signs --split 0.6,0.2,0.2 --seed 1
visionset release split-preview --project road-signs --split 0.6,0.2,0.2 --seed 4
visionset release split-preview --project road-signs --split 0.6,0.2,0.2 --seed 2
```

The first two cut this 20-image dataset with a `class_missing_from_fold` warning. Seed 1 leaves `car`
out of `val` and `test`. Each cell of the second table is labels, assets and prevalence:

```text
Preview, not a release: 20 asset(s), 19 annotation(s), schema version 1. Nothing was stored.
FOLD   ASSETS  UNITS  REQUESTED  ACTUAL
train  12      12     60.0%      60.0%
val    4       4      20.0%      20.0%
test   4       4      20.0%      20.0%

CLASS  TRAIN  VAL  TEST
car    4      0    0
sign   7      4    4

Labels/assets/prevalence:
CLASS  DECLARED  TRAIN      VAL         TEST
car    yes       4/4/33.3%  0/0/0.0%    0/0/0.0%
sign   yes       7/7/58.3%  4/4/100.0%  4/4/100.0%

FOLD   LABELED  NEGATIVE  UNREVIEWED  LABEL IMBALANCE              ASSET IMBALANCE              ABSENT CLASSES
train  11       1         0           1.75                         1.75                         none
val    4        0         0           - (1.00 without the absent)  - (1.00 without the absent)  car
test   4        0         0           - (1.00 without the absent)  - (1.00 without the absent)  car
Imbalance unavailable in val: a declared class has no label in the fold
Imbalance unavailable in test: a declared class has no label in the fold
Warning: 'car' is labelled in 4 units but absent from the val, test fold(s); only train hold it [class_missing_from_fold]

evidence revision: 64f67515…
token: eyJwcmV2aWV3…
```

A `-` is a value that could not be measured, with the reason on stderr; it is never a zero. Seed 4
leaves `car` out of `test`. Seed 2 reaches every fold with every class and no warning, in the same
proportion in `val` and `test`:

```text
Labels/assets/prevalence:
CLASS  DECLARED  TRAIN      VAL        TEST
car    yes       2/2/16.7%  1/1/25.0%  1/1/25.0%
sign   yes       9/9/75.0%  3/3/75.0%  3/3/75.0%
```

`release list` is still empty after all three. Publish exactly one release with the options you
chose, and confirm the stored cut is the one you read:

```bash
visionset release publish --tag v1.0 --project road-signs --split 0.6,0.2,0.2 --seed 2
visionset release split-report v1.0 --project road-signs
```

`split-report` prints the same folds, class counts and balance as the seed 2 preview, as long as the
dataset did not change in between. `--json` prints the `SplitPreview` document, the report under
`report`. REST offers it as `POST /datasets/{id}/split-preview` with the body
`{ "split": …, "allow_unreviewed"? }`, and MCP as `preview_split`; the browser does not, see
[surfaces.md](surfaces.md#intended-limits).

#### The members behind a cell

The preview's token names the exact assets, annotations or sequence occurrences of a fold, a class or
both. A cell's `annotations` and `assets` are the totals of the two units. With the token of the
seed 2 preview, the `2/2` of `car` in `train` is:

```bash
visionset release split-preview-members TOKEN --project road-signs \
  --unit annotation --fold train --class car
```

```text
ANNOTATION                            ASSET                                 CLASS  FOLD
07b39a5b-4ca3-4a17-86b3-19bacb9e5122  7969efe2-34b9-4a52-9f83-c8f77f63afa4  car    train
bbd1a680-c08b-4374-a893-4290c67745cf  b6c261a5-ae99-4136-b895-e172b6f0cc84  car    train
```

The same read is `GET /datasets/{id}/split-preview/{token}/members`, MCP
`list_split_preview_members` and, from Python, `split_members` of the experimental
[`PreviewScopeService`](analytics.md#previewing-other-populations).

**The first page builds the snapshot again**, so its cost follows the size of the dataset and not of
the page. What later pages cost depends on where you ask:

- **In the server, and in a Python program that keeps the workspace open**, later pages of the same
  token are quick, whatever their unit, fold or class. That lasts until anything is written to the
  workspace, by anyone. The next page then builds the snapshot again.
- **Each CLI command and each MCP call opens the workspace anew**, so it builds the snapshot every
  time. On a large dataset, ask for the largest `limit`, 200.

[Members of a split preview](performance.md#members-of-a-split-preview) has the times. A preview of
more than about 250,000 assets and annotations together is not kept in memory, so each of its pages
builds the snapshot.

Once anything the preview read has changed, the token is refused with `ANALYTICS_SELECTION_STALE`:
preview again. A token of another dataset, or of anything but a split preview, is
`ANALYTICS_TOKEN_INVALID`.

After the publish, a cell resolves through [analytics](analytics.md), which reads the frozen release:

```bash
visionset analytics query --project road-signs --release v1.0 \
  --metric class_counts --class car --split train --json   # selection.token is the cell
visionset analytics occurrences TOKEN
```

```text
ASSET                                 OCCURRENCE
7969efe2-34b9-4a52-9f83-c8f77f63afa4  -
b6c261a5-ae99-4136-b895-e172b6f0cc84  -
```

## Measured cost

On the [recorded baseline](performance.md#the-recorded-baseline), publishing 5,000 assets with
15,000 labels took 2.7 s, verifying them (re-hashing 594 MB of blobs) 0.6 s, and computing the
split folds 0.1 s. A 3,000-frame sequence with 36,000 tracked boxes published in 9.5 s at 272 MiB
peak RSS. An `ultralytics` export of the 5,000 images wrote in 1.7 s, and the zip the background
job adds took another 11 s. While both exist, an export needs about twice its own size in free
disk. Thresholds and untested sizes are in [performance.md](performance.md#thresholds).

## What is deliberately not here

- **No `delete`.** A release is the immutable artifact. The only thing that removes one is
  deleting its project, whose cascade takes it - and even then the manifest blob survives, because
  [blobs are never deleted](projects.md).
- **No `confirm=`.** That guard is for destroying data, and publishing destroys nothing. This is
  not a third exemption from `ConfirmationRequired`.
- **No change-log entry.** The [dataset log](datasets.md) records mutations of the trunk, and
  publishing mutates nothing in it. "A release happened" is a [domain event](events.md) -
  `ReleasePublished`, carrying the manifest hash - not a curation entry.
- **No mutation at all.** `Release` is a frozen model, so the refusal belongs to the type rather
  than to a service method that could be forgotten.

## Exporting

`Exporter.export(release, manifest, dest)` takes the manifest beside the release rather than off
it: a `Release` only *names* its document, so an exporter given the release alone would hold a
hash and no way to resolve it. `ReleaseService.manifest` is what a caller resolves it with.
Coordinate normalization a format requires happens in the exporter, never in the domain.

### The kernel takes a plugin; it does not find one

`ReleaseService.export(release_id, exporter, dest, *, allow_lossy=False, allow_non_empty=False)` takes an **`Exporter`
instance**, never a format name, and that is structural rather than stylistic: import-linter
forbids `visionset.kernel` from importing `visionset.formats` at all. Resolving a name to an
implementation therefore belongs to whoever composed the call.

`visionset.formats.registry` is where that happens - `exporters()` scans the
`visionset.formats` entry-point group and `pick(installed, name)` refuses an unknown one with
`ExportFormatNotFound`. Discovery is `importlib.metadata`, never a hardcoded map and never an
`if fmt == "coco"` chain, because that is the whole plugin promise: a third-party distribution
registers into the same group and is indistinguishable from a built-in. The group carries
importers too, so what comes back is filtered by `isinstance(plugin, Exporter)` rather than by a
naming convention.

### `lossy` is declared by the format, once

`Exporter.lossy` says the format drops information the kernel can represent - a geometry
variant, an attribute kind, per-annotation provenance. It is a property of the **format** and
not of a particular release: a bbox-only format loses a polygon whether or not today's dataset
happens to hold one, and asking per release would mean re-answering on every export and getting
a different answer as the data drifted.

An export that would lose something raises `LossyExportNotConsented` unless the caller passes
`allow_lossy=True`. That is a third word beside `confirm=` and `allow_destructive=`, and the
three are never one `except`: `confirm=` guards destroying data, `allow_destructive=` guards
narrowing a contract, and this guards emitting an incomplete *copy* of something that stays
exactly as it was. The refusal happens before anything is created, so a refused export leaves no
half-written directory behind.

### What a format can carry, and what this release actually holds

`lossy` is a blanket claim nobody can check. `Exporter.supported_geometries` is the checkable
half of it: the set of `GeometryType` members the format can write. `supported_modalities` sits
beside it: the asset modalities the format can write, judged below.

`ReleaseService.check_export(release_id, exporter)` judges one release's **frozen manifest**
against one format's declaration and returns an `ExportCompatibility`:

```json
{
  "release_id": "…", "format": "yolov5-yaml", "compatible": false,
  "format_is_lossy": true, "consent_required": true,
  "excluded_annotations": 40, "excluded_assets": 40,
  "degraded_annotations": 1204, "degraded_assets": 310,
  "classes": [
    {"label_class": "lane", "geometry": "polygon", "status": "degraded",
     "annotations": 1204, "assets": 310,
     "reason": "yolov5-yaml writes a polygon as its bounding box; the shape is lost",
     "cropped_by": null},
    {"label_class": "sign", "geometry": "bbox", "status": "supported",
     "annotations": 8800, "assets": 2400, "reason": null, "cropped_by": null},
    {"label_class": "weather", "geometry": "classification_tag", "status": "dropped",
     "annotations": 40, "assets": 40,
     "reason": "yolov5-yaml cannot place a classification_tag and drops it",
     "cropped_by": null}
  ],
  "dropped_modalities": [],
  "untagged_assets": 0
}
```

**One row per `(label_class, geometry)`, not per class.** A class accepts a *set* of
geometries ([schemas.md](schemas.md)), and a format's answer can differ across it: a class
labelled both as boxes and as outlines is, to YOLO, one half written whole and one half
written reduced. It contributes two rows. A single row could carry only one of those verdicts
and would describe half its own output wrongly whichever it picked - the same defect
`compatible: bool` had before three statuses replaced it, one level down.

The one exception is a recipe whose resize crops (`fill` or `center_crop`): the labels it cuts
away or cuts down move to `dropped` and `degraded` rows of their own with `cropped_by` naming
the strategy, so a class can have up to three rows for one geometry and each row's count is
the labels that meet its status. `cropped_by` is null on every other row. See
[preprocessing.md](preprocessing.md#cropping-what-survives-the-cut).

A class the schema declares and nobody used still gets a row per geometry, at zero. Zero
excludes nothing, so it never makes a report incompatible however unsupported its shape is.

### Dropped is not degraded, and one word for both was a lie

`status` has three values, and the reason is #158. Until then a class was `supported: true` or
`supported: false`, and that single word was read with two different intents by two parts of the
system that were each internally consistent:

- `_compatibility` read "not in `supported_geometries`" as **will not be in the output**, and
  counted it in `excluded_annotations`.
- The YOLO and VOC exporters read the same declaration as **convert it to something I can
  write**, and emitted the polygon as its axis-aligned bounding box - which is a real capability
  #62 and #414 deliberately included, documented in both module docstrings.

So a user exporting a release of 3 boxes, 2 polygons and 1 tag was told three annotations would
be lost, consented, and received **four label rows where the API held two exportable boxes**. The
extra two carried the polygon's own class name and were well-formed in every way a validator can
check: every index real, every coordinate in range. Nothing was corrupt; it simply was not what
the report promised.

The fix is vocabulary rather than capability. `Exporter` declares two geometry sets:

- **`supported_geometries`** - written as they stand.
- **`degraded_geometries`** - written, having lost something the kernel could represent. `{obb,
  polygon}` for `yolov5-yaml`, `darknet` and `voc`, each written as its axis-aligned bounding box;
  `{polygon}` for `segmentation-png` and `coco-panoptic`, which rasterize a polygon into their pixel
  maps; and empty
  for `coco`, which writes a box, a polygon, a mask (as RLE) and keypoints as themselves and drops a rotated box, a polyline, a classification tag and the 3D geometries,
  for `yolo-obb` and `dota`, which write a rotated box as itself and drop everything else, for
  `labelme`, which writes boxes and polygons as themselves and drops everything else, for
  `createml`, `open-images` and `tfrecord`, which write boxes as themselves and drop everything else, and for
  `cvat-images` and `cvat-video`, which write a rotated box as a CVAT box and its `rotation`. The two sets are disjoint, and `supported` wins if a plugin
  says both, because resolving a contradiction towards the weaker claim would report a loss that
  does not happen.

A geometry in neither set is **dropped**. `excluded_annotations` counts dropped only -
the number that disappears is the number worth having under that name - and `degraded_annotations`
sits beside it. `compatible` is false for either, so **the `allow_lossy` gate did not move**: a
polygon flattened to a box has lost its shape, and the consent it always required is still
required. Only the accounting became true.

**One label can be dropped although its geometry is written.** A release made before such labels
were refused can hold a polygon with no width or no height, or a box that only touches its picture's
border. `ultralytics`, `yolov5-yaml`, `darknet`, `voc` and `tfrecord` leave out each label they
would otherwise write whose bounding box covers no area of its picture (`ultralytics` also a polygon
that covers none itself), and the report counts them on a `dropped` row of their own, so the export asks consent. An export
left with no label to write is refused.

The guard that comes with it is the part worth keeping: `tests/formats/test_report_agreement.py`
exports the same release through **every installed format** and counts the annotations in the
written label files, XML documents and COCO JSON. It asserts `excluded_annotations` equals what
the artifacts are actually missing, rather than restating an expected number. A fourth exporter
either lands a counter there or is declared non-writing, and the test fails until somebody
chooses - which is how a format that converts silently stops being possible.

Three more properties are worth stating, because each is a decision rather than a detail.

**A class with zero annotations excludes nothing**, whatever its status. A schema that declares
`mask` and holds no masks is carried whole by a format that cannot write one. The row is still
published, with its zeros, because "this format cannot write masks and you have none" is an
answer somebody is looking for.

**The counts are per class and there are two of them.** `annotations` is what would be lost and
`assets` is how wide the loss is - a thousand labels over a thousand images and the same thousand
over ten are the same total and a very different dataset, which is the argument `DatasetStats`
already makes.

**It is computed from the manifest, never from live membership.** An export describes a release,
and a release is a snapshot: curating an asset out of the trunk afterwards does not move the
answer. That is what lets one document be shown in a consent dialog, attached to a refusal and
written into the output without three chances to disagree.

**Modality is judged first, from the manifest.** A version-5 `ManifestAsset` records its modality,
and an asset whose modality the format does not list in `supported_modalities` is absent from the
output whole. It gets one row per modality in `dropped_modalities` - `modality`, `assets`,
`annotations` and a `reason` - is counted in `excluded_assets` and `excluded_annotations`, and
makes the report incompatible, so the export needs `allow_lossy`. Its labels appear in no row of
`classes`, which judge only what reaches the format, and the export never hands such an asset to
the plugin, nor is its blob read: an image export does not refuse because a scan's blob is
missing. A plugin that declares no `supported_modalities`, as every one did before scans existed,
writes images: it is still discovered, and a release's scans are reported dropped for it rather
than breaking the export. `kitti` is the one installed format that writes a point cloud, and it
writes nothing else, so it reports a release's images dropped by count and every other format
reports its scans dropped.
A release whose every label sits on assets a format cannot open is refused, as below; one holding
no label at all still exports, and handed no asset the `ultralytics`, `yolo-obb`, `yolov5-yaml` and
`darknet` dialects write no descriptor, because no fold exists for its `train` key to name.

**A tracked-only format drops what no track observes.** A format may declare `tracked_only`, as
[`mot`](#the-motchallenge-format) and [`cvat-video`](#the-cvat-xml-formats) do, because a MOT row or a
CVAT track shape is one observation of one track. A label
that format would otherwise write and no track in the release observes leaves its row for a
`dropped` row of its own, with its own counts and a reason saying no track observes it, so an
untracked box is counted in `excluded_annotations` and asks for consent like any other loss.

**A single-tag format keeps one tag per asset.** A format may declare `single_tag`, as
[`classification-dir`](#the-classification-dir-format) does, because a class directory gives a
picture one class. Of an asset's tags, the first by class name in code-point order is kept; each
other tag leaves its row for a `dropped` row of its own, counted in `excluded_annotations`. An
asset with no tag to keep is not written at all and is counted in `untagged_assets`, unless a
[class selection](#class-selection) took its every tag; it is counted in `excluded_assets` too only when it also carries a label the format drops. A non-zero
`untagged_assets` makes the report incompatible and is named in the refusal, so either loss asks
for consent.

### Consent is required only for a loss this release would suffer

`export` refuses with `LossyExportNotConsented` when the report says this release would lose
something: a label dropped or reduced, an asset left out, or a facet its written labels hold that
the format's `lossy` declaration covers. A format says what that declaration covers in
`loses`, a set of `ExportFacet`s - attributes, confidence, provenance (anything but `human`, or a
`model_ref`), tracks, sequences, groups, calibration, keypoint names, vertex visibility (a polyline that records one state per
point) and unjudged vertices (a polyline recording `unlabeled` for a point) - and the report lists the ones this release holds in `uncarried`. `ultralytics`,
`yolo-obb`, `coco-panoptic`, `tusimple`, `culane`, `curvelanes` and `bdd100k-lane` declare all
of them, so a pure rotated-box release of human labels exports to `yolo11-obb` without asking;
a format losing vertex visibility whole reports it alone, not unjudged vertices beside it.
`openlane-2d` declares every facet but the vertex visibility, tracks and sequences it writes, and
adds tracks and sequences for a release holding a sequence it cannot lay out as a segment, so
the facets a format loses only for some releases are named only for those.
A lossy format that names nothing it loses asks every time, since its loss cannot be checked; a
format declaring itself lossless still cannot silently drop a geometry it never claimed to write.

An image's depth map is reported whatever the format's `lossy` says. A release holding one names
`depth` in `uncarried` for a format that writes no depth map, `coco` included, and for an export
through a pre-processing recipe holding a step whose depth rule is `dropped`
([Depth maps through a recipe](preprocessing.md#depth-maps-through-a-recipe));
it names `depth_precision` for a format that quantises the map, as `kitti-depth` does. Both ask
consent. A release holding no depth map reports, and exports, exactly as it did before depth
existed. See [the depth formats](#the-depth-formats).

A text region's transcription is reported the same way. A release whose written labels include one
of a class designating text names `transcription` in `uncarried` for every format but those
declaring `writes_text` or `keeps_text_attributes`, and it asks consent. `coco` and `cvat-images`
write every string and boolean attribute whole and read it back, so the string and its legibility
survive and nothing is asked on their account; a `format_notes` entry says the class's text
designation is not written, so an import makes no text class. See [the ICDAR 2015
format](#the-icdar-2015-format).

The report states that rule as a field. `consent_required` is `not compatible`, or `uncarried`
non-empty, or a lossy format without `loses`, computed once where the report is built, and
`export` gates on the field and on nothing else, so `check_export` and the refusal cannot
disagree. `compatible` keeps its meaning, the verdict on *this release*: a lossy format over a
release it carries whole but whose labels hold attributes reports `compatible: true,
consent_required: true` and names `attributes` in `uncarried`. A caller asking "will
`export_release` go through without `allow_lossy`?" reads `consent_required`, never `compatible`.
`tests/kernel/test_export_consent_parity.py` holds the two to one answer for every registered
format. The field is additive on the wire, and a report file written before it existed reads with the field
derived by that same rule; a client that ignores it behaves as before.

`format_notes` lists what every export of the format writes in place of something no release
holds, in the exporter's own words; it asks for no consent. `kitti` names its placeholder
calibration there, so `export --check` and `check_export` say it before the files are written.
It also holds what only some releases earn, such as the count of labels reaching
[past the picture's edge](#a-label-past-the-pictures-edge).

The refusal carries the report, so a caller can say what it is consenting to without asking
twice: `LossyExportNotConsented.compatibility` in Python, and `detail.compatibility` on the API's
409, in the MCP error envelope and in the CLI's `--json` refusal.

### A label past the picture's edge

A label [straddling the edge](annotations.md) is stored as drawn, so each format decides what becomes
of the part outside. `format_notes` counts the labels it touches and says which way they go. That
asks for no consent, and nothing is said when no label crosses.

| Formats | What is written |
| --- | --- |
| `coco`, `createml` | The box or polygon **cut to the picture**, and noted. COCO keypoints keep their points and only their `bbox` is cut, noted separately |
| `ultralytics` | In a segment export, the polygon **cut to the picture** as one outline, and noted. Boxes and keypoints are clamped into the picture, without a note |
| `yolov5-yaml`, `darknet`, `voc`, `tfrecord` | Coordinates clamped into the picture, without a note |
| `segmentation-png`, `coco-panoptic` | The picture's own pixels, so nothing outside it |
| `cvat-images`, `cvat-video`, `labelme` | The shape **as drawn**, and noted: the file is opened in an annotation tool and edited further, and a rotated box, an open path or an interpolated track cut at the edge is another shape |
| `yolo-obb`, `dota`, `icdar2015` | The corners as drawn, and noted: cut at the edge, four corners are no longer a rectangle, or no longer four |
| `open-images`, `mot` | The box as drawn, and noted |
| `tusimple`, `curvelanes`, `bdd100k-lane`, `culane`, `openlane-2d` | The lane as drawn, and noted: cut at the edge, one path can become several |

A box or a polygon with nothing left on the picture once cut, such as a polygon that only touches
the edge, is reported `dropped` by `coco`, `createml` and `ultralytics` and asks for consent. With a recipe the edge is the transformed picture's: a letterbox's padding is part of it,
and a label its crop already cut is not counted.

### An export of no labels is refused whatever the consent

Consent accepts a loss. An export that would drop **every** label the release holds - every row
of the report `dropped`, whether by the format, the target, a tracked-only or single-tag rule or
modality - is not a lossy copy of the release but a set of pictures that read as negatives, so
`export` and `require_export_consent` refuse it with `409 EXPORT_SOURCE_UNREADABLE` before anything
is written, with or without `allow_lossy`, and before any recipe refusal, and `assess_recipe`
and `check_export` answer with that refusal. A recipe the export refuses is refused before consent
is asked too; `check_export` raises it, except a step the target's task cannot serve
(`AUGMENTATION_INCOMPATIBLE`), which it answers as `refusal` on the report. The
message counts the labels and names the geometries (or the modality) a target or format must carry
instead, and the export-target catalog lists which do: `yolo-obb`, `dota` and the `*-obb` targets
for rotated boxes, `segmentation-png` for masks. Where a tracked-only format drops labels because no
track observes them, the message also counts those labels and says to observe them in tracks and
publish again ([from boxes drawn without a track](#from-boxes-drawn-without-a-track)).
`check_export` still answers with the report, every row
`dropped`, its `refusal` carrying the export's sentence and `consent_required` false, since no consent
settles it. A target drops a shape it does not carry even where its format would write it reduced -
`yolov4` or the `voc` target over a polygon, which the `darknet` or `voc` format writes as its box -
because the plugin is never handed it. A release with no label at all, every asset a reviewed
negative, is not refused, and an export writing any label asks for consent for the rest exactly
as before. The rule is applied in
the release service, so the SDK, REST, the CLI and MCP refuse alike.

### What a format cannot write is refused before consent

Some formats cannot write a release because of its labels, its classes or its sequences: a pose
export of boxes beside keypoints, two class names that become one DOTA category, a MOTChallenge
sequence with no timing. `check_export` answers such a release with the sentence the export would
fail with as `refusal`, and `consent_required` false, since no consent settles it; `export` refuses
with that sentence before anything is written. The check reads the manifest and never a stored file,
so an export can still fail on what only the files say: a scan KITTI cannot write, a tracked
sequence mixing JPEG and PNG frames, or a missing or damaged file. It can also fail on a manifest
that publishing would refuse, such as one naming a class its schema does not declare, and, in
`cvat-images`, on a control character in the release's tag.

### Every export writes its own report

A successful export writes **`visionset-export-report.json`** at the root of `dest`: the same
document, key for key. It is the kernel's file rather than the format's, so it is written *after*
the plugin runs (a plugin that clears its own subdirectory would otherwise take it along) and is
**excluded from `ExportResult.file_count` on both sides** - not counted when written, and skipped
when an earlier run left one behind. That is what keeps "an exporter that writes nothing reports
zero" true, and keeps exporting twice into one directory agreeing with itself.

### Class selection

An export can write only some of a release's classes. `--include-class NAME` keeps the classes
named and `--exclude-class NAME` removes them; each is repeatable and the two are never combined.
They work with `--check`, `--json`, `--target`, `--format` and `--recipe`, and `recipe assess`
takes the same two flags. MCP's `check_export`, `export_release` and `assess_recipe` take
`include_classes` and `exclude_classes` as lists of names, and over REST the repeatable query
parameters `include_class` and `exclude_class` go on `GET /releases/{id}/export-compatibility`,
`POST /releases/{id}/recipe-assessment` and `POST /releases/{id}/export`. The browser's export
screen does not offer it yet; the REST API does.

```
$ visionset export --project road-signs --release v1 --target yolo11 --check --exclude-class person
CLASS  GEOMETRY  STATUS     ANNOTATIONS  ASSETS  REASON
car    bbox      supported  1            1
truck  bbox      supported  1            1
Classes: 2 exported, 1 excluded by request (2 annotation(s) on 2 asset(s)). Not a loss; needs no --allow-lossy.
Exported, in release order: car, truck.
Excluded: person (2 on 2 asset(s)).
ultralytics carries everything this release holds.
```

Names are resolved against the release's **frozen** classes, the ones its manifest holds, never the
live schema, so a class renamed or removed after publishing still resolves by the name it was
published under. The format is handed the retained classes in the release's frozen order, and
numbers them by its own rules: the written class vocabulary of the output is authoritative. The
YOLO dialects number the retained classes contiguously from 0 in that order, so excluding a
middle class renumbers the ones after it. For `car`, `person` and `truck`, `--format ultralytics`
writes `0: "car"`, `1: "person"`, `2: "truck"` in `data.yaml`; with `--exclude-class person` it
writes `0: "car"`, `1: "truck"`. A label line `2 0.625000 0.166667 0.125000 0.166667` becomes
`1 0.625000 0.166667 0.125000 0.166667`, and a file holding a `person` line and a `car` line keeps
only the `car` line. Other formats number by their own rules, COCO's category ids from 1 for
instance, so the report names the retained classes and never a number.

Every asset is handed to the format, and the splits and folds are the release's own. One left
with no label is written as a negative wherever the format writes negatives, an empty label file
in the YOLO detection dialects. The one exception is a class-directory tree (`ultralytics`
classify), which has no directory for an image carrying no tag and does not write it: an image
whose every tag the selection removed is left out. That is requested too, so it is counted in
`affected_assets` and not in `untagged_assets`, and asks no consent; an image that carried no tag
before the selection is still counted in `untagged_assets` and still asks. The labels and tracks of
the excluded classes are removed from what the format sees; the release is not touched, and its
`manifest_hash` is the same afterwards. The narrowing is applied to the manifest before the plugin
is handed it, so a [recipe](#a-recipe-at-export), class balancing and augmentation work only on the
retained annotations. A `class_target` balance naming an excluded class is refused rather than
planned, so a balance report never names a removed class; a uniform balance aims at the retained
classes only.

**Excluding a class is a request, not a loss.** It never appears in `excluded_annotations` or
`excluded_assets`, never makes `compatible` false or `consent_required` true, and needs no
`--allow-lossy`. The reverse holds as well: `allow_lossy` does not stand in for a selection and
approves nothing about it. What the format itself cannot carry is still judged, on the narrowed
export.

A selection is refused with `INVALID_CLASS_SELECTION` (422) when a name is not a frozen class,
when both `include` and `exclude` are given, when a name is blank, when it leaves no class, when
it would remove every label of a release that holds labels, or when the export's recipe has a
balance target on a class it removes. Nothing is written: the CLI prints
`Error: ...`, exits 1 and creates no output directory, and over REST the refusal comes before a job
exists. The queued export job carries the selection by value in its payload, as
`class_selection: {include, exclude}`, validated before the job is created; the pre-flight and the
worker apply the same selection.

The record is `class_selection`, a key of the compatibility report: at the top level of what
`check_export`, `export --check --json` and `GET /releases/{id}/export-compatibility` answer and of
`visionset-export-report.json` (which a REST export writes into its archive), and under
`compatibility` in an export's result (`export --json`, MCP's `export_release`):

| Field | Meaning |
| --- | --- |
| `include`, `exclude` | The request as normalized: stripped, deduplicated and sorted |
| `exported_classes` | The retained class names, in the release's frozen order |
| `excluded_classes` | Each removed class as `{name, annotations, assets}`, in frozen order; an unused class counts zero |
| `removed_annotations` | Annotations of the removed classes |
| `affected_assets` | Assets that lost at least one label |
| `removed_tracks` | Tracks of the removed classes |

The key is absent, not null, for an export of every class. A report carrying a selection is
`report_version` 5; one without writes the version it always did, 3, or 4 when a recipe reads
labels.

### A recipe at export

`ReleaseService.export(..., recipe=, recipe_name=, drivers=)` applies a [pre-processing
recipe](preprocessing.md): every image is resized as the recipe says, and augmented variants of
the train-fold images are written beside their sources as `<hash>-aug<k>`. The recipe is a
value the export snapshots - the report carries the spec it ran with, its hash, the Pillow
version, the drivers, every variant's plan and, for a recipe that
[balances classes](preprocessing.md#balancing-classes), each class's train labels before and
after (see [the report](preprocessing.md#naming-counting-and-the-report), version 3) - so editing
or deleting the stored recipe afterwards changes nothing here. Balancing changes how many
variants a train image gets, never the release, its manifest or which fold an asset is in. The narrowing
above runs first and the recipe runs over what is left, so a geometry the target drops can never
make a step refuse; consent is asked before any transform. `check_export(..., recipe=)` refuses
now what the export would refuse: `AugmentationRequiresSplit` for an augmenting recipe over a
release published without a split, `PreprocessingStepUnsupportedGeometry` for a step that
cannot move a geometry the export would carry, and `AugmentationIncompatible` for any other step the
[compatibility resolver](preprocessing.md#which-step-serves-which-label) refuses - the target
training a label for a task the op does not serve, among others. A recipe reads and writes images, so an export that
would hand the format a scan refuses one, at the check and at the export, with
`ExportSourceUnreadable`. `ExportResult` separates `source_file_count` from
`augmented_file_count`, and `preprocessing` on the report maps every written image to the asset
it came from.

`ReleaseService.assess_recipe(release_id, exporter, recipe, target=, drivers=)` asks the same
question of a draft recipe and answers instead of raising: the resolver's verdicts, then either
the files the export would write or the refusal it would raise with `allow_lossy`, as its error
code and message. It runs the transform `check_export` runs, then the format itself into a
scratch directory, and catches only the recipe refusals listed above, so the two cannot
disagree. `source_files` and `augmented_files` equal the export's `source_file_count` and
`augmented_file_count`, because both count the images the format reads. Consent is not judged:
the loss a lossy format or a cropping resize asks `allow_lossy` for is `check_export`'s answer.
An unknown release or a damaged manifest still raises. Over REST it is
`POST /releases/{id}/recipe-assessment`, with the spec as the body, in the shape a recipe is
stored with, and the export's `target` or
`format`; the CLI's `recipe assess` and MCP's `assess_recipe` answer from the same call. See
[preprocessing.md](preprocessing.md#which-step-serves-which-label).

The report an augmenting export writes records every variant's plan, so it can be checked later:
`replay_report(raw, drivers)` in `visionset.kernel.services` reads a report of any version and
replays it against the installed drivers, which is what `visionset recipe replay` and MCP's
`replay_export_report` call. See
[determinism](preprocessing.md#determinism-and-its-scope).

### Export targets

The user-facing unit of export is a **target**: the model the release will train. A target
resolves to exactly one format - the *dialect* that writes its descriptor grammar - and a model
with two trainer homes gets two named targets, never a runtime switch. Every installed format
declares the targets it writes for on the `Exporter` port, and a format that is not a trainer's
declares one target named after itself, family `other`, so every export is addressed the same
way. The kernel derives the catalog from those declarations; `GET /export-targets`,
`visionset target list` and the `list_export_targets` tool all render the same derivation, and
nothing keeps a list by hand. The registry refuses a target declared by two installed formats
(`ExportTargetConflict`) and a target promising a geometry its format never writes
(`InvalidExportTarget`), at the scan rather than at the first export.

The catalog this build ships, generated from the declarations by
`scripts/export_target_catalog.py` and held current by a drift gate:

<!-- export-targets:begin — generated by scripts/export_target_catalog.py; do not edit -->
| Target | Label | Family | Format | Tasks | Geometries | Recommended size | Strategy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `bdd100k-lane` | bdd100k-lane | `other` | `bdd100k-lane` | — | polyline | — | — |
| `classification` | classification | `other` | `classification` | — | classification_tag | — | — |
| `classification-dir` | classification-dir | `other` | `classification-dir` | — | classification_tag | — | — |
| `coco` | coco | `other` | `coco` | — | bbox, keypoints, mask, polygon | — | — |
| `coco-panoptic` | coco-panoptic | `other` | `coco-panoptic` | — | mask, polygon | — | — |
| `createml` | createml | `other` | `createml` | — | bbox | — | — |
| `culane` | culane | `other` | `culane` | — | polyline | — | — |
| `curvelanes` | curvelanes | `other` | `curvelanes` | — | polyline | — | — |
| `cvat-images` | cvat-images | `other` | `cvat-images` | — | bbox, classification_tag, obb, polygon, polyline | — | — |
| `cvat-video` | cvat-video | `other` | `cvat-video` | — | bbox, obb, polygon, polyline | — | — |
| `depth-tiff` | depth-tiff | `other` | `depth-tiff` | — | depth map | — | — |
| `dota` | dota | `other` | `dota` | — | obb | — | — |
| `icdar2015` | icdar2015 | `other` | `icdar2015` | — | bbox, obb, polygon | — | — |
| `kitti` | kitti | `other` | `kitti` | — | cuboid_3d | — | — |
| `kitti-depth` | kitti-depth | `other` | `kitti-depth` | — | depth map | — | — |
| `labelme` | labelme | `other` | `labelme` | — | bbox, polygon | — | — |
| `mot` | mot | `other` | `mot` | — | bbox | — | — |
| `open-images` | open-images | `other` | `open-images` | — | bbox | — | — |
| `openlane-2d` | openlane-2d | `other` | `openlane-2d` | — | polyline | — | — |
| `segmentation-png` | segmentation-png | `other` | `segmentation-png` | — | mask, polygon | — | — |
| `tfrecord` | tfrecord | `other` | `tfrecord` | — | bbox | — | — |
| `tusimple` | tusimple | `other` | `tusimple` | — | polyline | — | — |
| `voc` | voc | `other` | `voc` | — | bbox | — | — |
| `yolo-depth` | yolo-depth | `other` | `yolo-depth` | — | depth map | — | — |
| `yolo-obb` | yolo-obb | `other` | `yolo-obb` | — | obb | — | — |
| `yolo11` | YOLO11 | `ultralytics-yolo` | `ultralytics` | classify, detect, pose, segment | bbox, classification_tag, keypoints, polygon | 640×640 | letterbox |
| `yolo11-obb` | YOLO11-OBB | `ultralytics-yolo` | `yolo-obb` | obb | obb | 640×640 | letterbox |
| `yolo12` | YOLO12 | `ultralytics-yolo` | `ultralytics` | classify, detect, pose, segment | bbox, classification_tag, keypoints, polygon | 640×640 | letterbox |
| `yolo12-obb` | YOLO12-OBB | `ultralytics-yolo` | `yolo-obb` | obb | obb | 640×640 | letterbox |
| `yolo26` | YOLO26 | `ultralytics-yolo` | `ultralytics` | classify, detect, pose, segment | bbox, classification_tag, keypoints, polygon | 640×640 | letterbox |
| `yolo26-depth` | YOLO26-Depth | `ultralytics-yolo` | `yolo-depth` | depth | depth map | 640×640 | letterbox |
| `yolo26-obb` | YOLO26-OBB | `ultralytics-yolo` | `yolo-obb` | obb | obb | 640×640 | letterbox |
| `yolov10` | YOLOv10 | `ultralytics-yolo` | `ultralytics` | detect | bbox | 640×640 | letterbox |
| `yolov3` | YOLOv3 | `ultralytics-yolo` | `ultralytics` | detect | bbox | 640×640 | letterbox |
| `yolov4` | YOLOv4 | `community-yolo` | `darknet` | detect | bbox | 416×416 | stretch |
| `yolov5` | YOLOv5 | `ultralytics-yolo` | `ultralytics` | classify, detect, segment | bbox, classification_tag, polygon | 640×640 | letterbox |
| `yolov6` | YOLOv6 | `ultralytics-yolo` | `ultralytics` | detect | bbox | 640×640 | letterbox |
| `yolov7` | YOLOv7 | `community-yolo` | `yolov5-yaml` | detect | bbox | 640×640 | letterbox |
| `yolov8` | YOLOv8 | `ultralytics-yolo` | `ultralytics` | classify, detect, pose, segment | bbox, classification_tag, keypoints, polygon | 640×640 | letterbox |
| `yolov8-obb` | YOLOv8-OBB | `ultralytics-yolo` | `yolo-obb` | obb | obb | 640×640 | letterbox |
| `yolov9` | YOLOv9 | `ultralytics-yolo` | `ultralytics` | detect, segment | bbox, polygon | 640×640 | letterbox |
<!-- export-targets:end -->

`tasks` is the trainer's vocabulary cut to what an export for the target serves: every task it
lists is fed by a geometry it carries, and a test holds that for every installed target. So a
trainer's task no format writes for is not listed: `semantic` appears on no target, `depth` only
on `yolo26-depth`, which [`yolo-depth`](#the-depth-formats) writes, and
the `obb` task of the YOLOv8, 11, 12 and 26 trainers is served by their own targets, `yolov8-obb`,
`yolo11-obb`, `yolo12-obb` and `yolo26-obb`, which [`yolo-obb`](#the-rotated-box-formats) writes,
rather than by `yolov8`, `yolo11`, `yolo12` and `yolo26`, which the `ultralytics` dialect writes
without an angle. `geometries` is what an export addressed to the target carries, which is never
wider than the format writes and narrower where the trainer has no task for a shape. `mask` has no
trainer task but is exportable: `segmentation-png` writes it as class-index PNGs, the route
semantic masks leave by; no YOLO semantic target is declared. Keypoints, and so `pose`, are written
by the targets that list `keypoints`.

**A target narrows its format.** `check_export`, `require_export_consent` and `export` each take
an optional `target`, and a geometry the format writes whole but the target's trainer has no task
for is reported `dropped` with a reason naming the target - consented through the same `allow_lossy`
gate as every other loss. The export then honours the drop the report promises: the plugin is
handed the manifest with every annotation the target does not carry removed, because the port has
no word for a target and a promise the report makes must not depend on every plugin reading a
declaration it cannot see. The class vocabulary stays whole, since a class index is the frozen
schema's. The report and the `ExportResult` both record `target` - `null` when the export was
addressed to a format alone - so a reader of `visionset-export-report.json` can tell which question
it answers.

**The per-export task is derived, never chosen.** `segment` when the target accepts it and the
manifest carries any polygon; otherwise `classify` when the target accepts it and the manifest
carries classification tags and no box or polygon; otherwise `detect`. Because the manifest a
target-addressed export hands to the plugin already holds only what the target carries, the
derivation and the declaration cannot disagree: a `yolov10` export of a release holding polygons is
a `detect` layout of its boxes, and the report says the polygons were dropped.

### The YOLO dialects

Three formats write a YOLO detection dataset, and they differ only in the descriptor grammar; the
fourth YOLO layout, Ultralytics OBB, is written by [`yolo-obb`](#the-rotated-box-formats). Each is a
*dialect*: the wire identifier `format_name` names the descriptor grammar, and the model a person
will train - the *target* - resolves to exactly one dialect. `ultralytics` is what every trainer
from YOLOv3 to YOLO26 in the Ultralytics line reads; `yolov5-yaml` is the older grammar YOLOv7
reads; `darknet` is the Darknet-framework layout YOLOv4 reads. `yolo`, the former name of
`ultralytics`, is no longer accepted: every surface refuses it as an unknown format and names
`ultralytics`.

The layout both share:

```
data.yaml
images/train/<content-hash>.png     labels/train/<content-hash>.txt
images/val/…                        labels/val/…
images/test/…                       labels/test/…
visionset-export-report.json
```

Four of v1's decisions are deliberately not kept, and each was a way to be wrong quietly.

**Classes come from the frozen schema, never from the annotations present.** v1 built its class
index by sorting the names it found in the labels, so a class nobody had used yet vanished from
`data.yaml` - and, worse, drawing the first box of a new class *renumbered every other class*. A
model trained against one export and evaluated against the next is then wrong with nothing to
report it. Here the order is `Manifest.classes`, the project's authored schema order frozen at
publication, and every class gets an index whether or not anything uses it. Indices are positions
in that order, so they are contiguous from zero by construction - a class carries no number of
its own that could leave a gap.

**A read failure aborts.** v1 wrapped the image read in `except Exception: pass` and wrote the
label file anyway, so one lost object produced a training set silently short of an image and
carrying labels pointing at nothing. Every read goes through the `ContentReader` the kernel
composes, and a missing or undecodable blob is `409 EXPORT_SOURCE_UNREADABLE` naming the asset.

**Pixel dimensions are required.** v1 parsed `"WxH"` out of a string and fell back to `(1, 1)`,
which does not fail - it divides by one and writes raw pixel coordinates into a file whose whole
contract is that every number is a fraction. An asset with no recorded size is refused by name.

**Files are named by content hash.** v1 used the original filename with a `_2` de-duplicating
suffix, which makes the mapping depend on iteration order and lets one picture ingested from two
directories land twice. A hash is stable across machines and runs and cannot collide. The cost is
that the names are not human-readable, which a directory destined for a trainer does not need.

#### `ultralytics`

The descriptor has one key per fold present and `names` as a mapping from index, and no `path` key:

```yaml
train: images/train
val: images/val
test: images/test
names:
  0: "sign"
  1: "lane"
```

There is no `nc`; the trainer counts the mapping. `train` and `val` are both required by the
trainer, so a release published without a recipe - one undivided set - still declares `val` and
points it at the training images: that says "there is no held-out set", where omitting the key
would say "this file is malformed". `test` is written only when it has something in it.

**There is no `path` key, so the export is portable.** An explicit `path: .` is resolved by
Ultralytics against the loading process's working directory (#1670). Without it, `check_det_dataset`
uses the directory holding the yaml, so the split paths resolve from wherever the export sits:
moved, renamed, extracted from an archive, or in a path with spaces. No absolute path is written,
and equivalent exports write identical bytes. Train from any directory by passing the descriptor's
absolute path, without editing it:

```bash
cd /anywhere && yolo detect train data=/data/road-signs-yolo/data.yaml model=yolo11n.pt
```

This was verified against Ultralytics 8.4.231's `check_det_dataset`; other consumers that require a
`path` key need it added on their side. Descriptors written earlier with `path: .` still import.
`images/` → `labels/` is a string substitution on the
resolved image path, not a configured location, so those two directory names are load-bearing.

**The task is derived from the release, never chosen.** One export is written for one of the
trainer's tasks:

- `pose` when the release holds any keypoints label - see [below](#a-pose-export);
- `segment` when the release holds any polygon - every polygon is written as its vertices and
  every box as its four corners, so nothing located is reduced;
- `classify` when the release holds classification tags and no box or polygon - the export is
  then the class tree the trainer reads, `<fold>/<class>/<image>`, one copy of an image per tag
  it carries, with a directory for every tag-capable class whether or not anything used it, and
  no `data.yaml`;
- `detect` otherwise - `class cx cy w h` per box, clamped into the image.

In a `segment` export a polygon reaching [past the picture's edge](#a-label-past-the-pictures-edge)
is cut to the picture, and one wholly inside is written as stored. A row holds one outline, so a
polygon the edge cuts into several pieces is written as one that joins them with links of no width,
each walked both ways: it covers exactly the pieces, and `format_notes` counts such polygons.

A box or polygon that covers no area of its picture is
[dropped](#dropped-is-not-degraded-and-one-word-for-both-was-a-lie) from any of these layouts, and
does not count towards the task.

`supported_geometries` is `{bbox, polygon, classification_tag, keypoints}` and `degraded_geometries` is
empty, so a rotated box is dropped: the oriented-box layout ultralytics reads is
[`yolo-obb`](#yolo-obb), a format of its own. A tag beside a located label has no layout to land in and is not written, so the format
also declares `solitary_geometries = {classification_tag}`: whenever a box or polygon reaches the
output, the report lists every tag row as **dropped** and counts it in `excluded_annotations`,
which is what the label files hold. A tags-only export is a class tree, and an asset with no tag
is not written: the report counts it in `untagged_assets`. `lossy = True` with `loses` naming every
facet, so consent is asked only when the release holds one. An asset with nothing on it gets an **empty** label file rather than
none: ultralytics reads a missing file as "nobody looked" and an empty one as "somebody looked and
there is nothing here", and a detector needs the second.

##### A pose export

When the release holds a keypoints label, every label row is
`class cx cy w h x1 y1 v1 ... xN yN vN`, normalized and clamped into the image, and the
descriptor adds `kpt_shape: [N, 3]`:

```yaml
train: images/train
val: images/val
kpt_shape: [17, 3]
names:
  0: "person"
```

- **The box is derived.** The domain keeps a keypoints label as its points alone, so the box is
  the tight extent of the labeled points (visibility `1` or `2`), clamped to the image; a label
  with no labeled point has an empty box at the origin. On import the row's box is a `geometry`
  loss, never a second label.
- **Visibility is COCO's.** `v` is the stored `0`, `1` or `2`; a label recording no visibility
  writes `2` for every point, and an unlabeled point is written `0 0 0`.
- **No point names, no skeleton, no `flip_idx`.** The format has a slot for none of the first
  two, and the domain records no left-right pairing for the third, so a trainer's flip
  augmentation needs a `flip_idx` added by hand. That is part of why `lossy = True`.
- **Keypoints only, one count.** `kpt_shape` is one count for the whole file and a pose row has
  one shape, so the export is refused with `409 EXPORT_SOURCE_UNREADABLE`, before anything is
  written, when a box or polygon is beside the keypoints or two keypoint counts are present; the
  message names the classes. A tag beside them is dropped and reported, as beside a box. To write
  the boxes of such a release instead, address the export to a target without pose
  (`yolov5`, `yolov9`, ...), which drops the keypoints and derives `detect` or `segment`.
- **Which targets carry it.** `yolo26`, `yolo12`, `yolo11` and `yolov8`, the ones whose trainer
  has a pose task, list `keypoints` in their geometries; every other target drops it.

Read back by the `ultralytics` importer, a pose export keeps the class index, the point order,
the visibility and the coordinates to the writer's six decimals of a normalized side (within
half a millionth of the image's width or height); the point names come back as `kp1` to `kpN`
and the skeleton is lost.

#### `yolov5-yaml`

The descriptor has no `path` key, every split path starts `./` and resolves against the yaml's
own directory, `nc` is an integer, and `names` is a list:

```yaml
train: ./images/train
val: ./images/val
test: ./images/test
nc: 2
names: ["sign", "lane"]
```

Detection only, always. `supported_geometries` is `{bbox}` and `degraded_geometries` is
`{obb, polygon}`: a polygon or a rotated box is written as its axis-aligned bounding box, and the report counts it as
written in a reduced form and says which classes and how many. A classification tag has no
location and is dropped rather than given an invented box.

#### `darknet`

The descriptor is `obj.data`, a list of `key = value` lines, beside `obj.names` (one class per line, in
the release's frozen schema order) and the image lists `train.txt` and `valid.txt`:

```text
classes = 2
train = train.txt
valid = valid.txt
names = obj.names
backup = backup/
```

The lists hold one image path per line, relative to the export root (`images/train/<hash>.jpg`),
and Darknet finds each label by swapping `images` for `labels` in that path, which is the layout
the other dialects already write. `valid.txt` is always written: a release with no validation fold
points it at the training list, as `yolov5-yaml` points `val` at the training images. Darknet has
no test key, so test images are written under `images/test` and listed in neither file.

Detection only, always, with the same capabilities as `yolov5-yaml`: a polygon or a rotated box is
written as its axis-aligned bounding box and reported as reduced, and a classification tag is dropped. The one
target is `yolov4`; `yolov3` stays with `ultralytics`.

### The rotated-box formats

Two formats write rotated boxes (`obb`), and only rotated boxes: `yolo-obb` for the oriented-box
models in the Ultralytics line (`yolo11n-obb` and its siblings) and `dota` for the DOTA benchmark
and the toolkits that read it. The [CVAT XML formats](#the-cvat-xml-formats) also write a rotated
box as itself, beside their other geometries. **Ordinary YOLO detection is a different format**: a `class cx cy w
h` row has no angle, so `ultralytics`, `yolov5-yaml` and `darknet` either drop a rotated box or
write its enclosing axis-aligned box and report it degraded. Here the rotated box is native -
`supported_geometries` is `{obb}` and `degraded_geometries` is empty - and every other geometry is
**dropped and reported dropped**. Nothing is converted on the way out: a four-point polygon that
happens to be a rectangle is a polygon, and is dropped like any other. Both declare `lossy = True`
and a target named after the format, in family `other`. `yolo-obb` also declares the Ultralytics
OBB trainers, `yolov8-obb`, `yolo11-obb`, `yolo12-obb` and `yolo26-obb`, each with the `obb` task
and the `ultralytics` targets' 640x640 letterbox hints; the `ultralytics` targets keep their names
and list no `obb` task.

A box is written as the four corners `obb_corners` gives, in order round the rectangle, and read
back through `obb_from_corners`, which takes any start corner in either direction and returns the
canonical box (see [annotations](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)).
Corners are **not clamped** into the picture: clamping one corner of a box that crosses the edge
bends it into a quadrilateral that is no longer a rectangle, and Ultralytics' own DOTA converter
does not clamp either; the report counts the boxes that cross it. They are written with enough digits - twelve decimals of a fraction for
`yolo-obb`, nine of a pixel for `dota`, trailing zeros dropped - that **a round trip returns every
corner within `1e-6` of the box's longest side**, and the angle equal modulo the canonical form;
a box whose canonical angle sits at `-pi/2` may come back a hair inside `pi/2`, which is the same
rectangle. That is the importer's exact case, so an export reads back with no loss. A file written
elsewhere, with fewer decimals or hand-drawn whole pixels, is fitted instead: corners each within a
sixth of the shorter side of the nearest rectangle (or within one unit of their last decimal, for a
box too small to judge) import as that rectangle and a `geometry` loss, and anything farther is a
lost label (see [import](import.md#formats)). Each picture gets a label file, empty when it holds no rotated box.

#### `yolo-obb`

The `ultralytics` detection layout - `images/<fold>/<content-hash>.<ext>`,
`labels/<fold>/<content-hash>.txt` and the same `data.yaml` - no `path`, a key per fold present and
`names` by index in the release's frozen schema order - with one row per rotated box:

```text
0 0.34375 0.416666666667 0.65625 0.416666666667 0.65625 0.583333333333 0.34375 0.583333333333
```

a class index and four `x y` corners, each a fraction of the picture's width or height - here a
20 by 8 pixel box at angle 0 on a 64 by 48 picture. A release
with no recipe points `val` at the training images, as `ultralytics` does.

#### `dota`

The benchmark's own layout, fold first, with no class list:

```
train/images/<content-hash>.png     train/labelTxt/<content-hash>.txt
val/…                               val/…
test/…                              test/…
```

One row per rotated box, the corners in pixels, then the class name as the category token, then
`difficult`:

```text
24 18 56 10 62 34 30 42 large-vehicle 0
```

No `imagesource:` or `gsd:` header is written. A category is one whitespace-free token and a row
cannot quote one, so each run of whitespace in a class name is written as a single hyphen, DOTA's
own spelling: `baseball diamond` is written `baseball-diamond`. The export report does not list the
rename, and an import of the output names the class `baseball-diamond`, because nothing in the file
records the original spelling. Two written classes that would share a category, such as
`small vehicle` and `small-vehicle`, refuse the export with `ExportSourceUnreadable` naming both,
rather than merging them. `yolo-obb` keeps names as they are, since they live in `data.yaml`.
`difficult` is `1` for a box carrying a boolean attribute named `difficult` set to true and `0`
otherwise, and an import reads it back into that attribute (see [import.md](import.md#formats)).

### The ICDAR 2015 format

`icdar2015` is the one format that carries a text region's transcription
([#1713](https://github.com/Robomous/VisionSet/issues/1713),
[Text regions](schemas.md#text-regions)). It writes the ground truth of ICDAR 2015's incidental
scene text task, fold first, one file per picture and no class list:

```
train/images/<content-hash>.png     train/gt/gt_<content-hash>.txt
val/…                               val/…
test/…                              test/…
```

One row per text region, four corners in whole pixels in order round the region, then the
transcription as the rest of the line, commas included. `###` marks a region to ignore:

```text
377,117,463,117,465,130,378,130,Genaxis Theatre
61,1,45,2,46,9,41,8,###
```

A label is written only when its class designates a transcription and it is drawn as `bbox`,
`obb` or `polygon`. A label of any other class or geometry is dropped and the report says so, never
written with an invented string. What a row cannot say is refused or reported rather than bent:

- A region whose boolean legibility attribute is `false` is written as `###`. A transcription it
  also carries is not written, and `format_notes` counts those regions. An empty transcription is a
  reading of nothing and is written as an empty last field, never as `###`.
- A region with no transcription that is not marked unreadable is refused with
  `ExportSourceUnreadable`, because no spelling says "not read yet" and `###` would call it
  unreadable. The check names the count in `format_notes` first.
- A transcription of exactly `###` is refused, since the format has no escape for it, and so is one
  holding a line break, since a row is one line.
- Corners are rounded half up to whole pixels, as the format spells them, and `format_notes` says
  so. A `bbox` and an `obb` are written as their four corners and a `polygon` of four vertices as it
  stands; a polygon of any other count is written as its bounding box, which the report counts as
  degraded for those polygons alone. Corners past the picture's edge are written as drawn, and
  `format_notes` counts those regions.
- Reading order, every other attribute and the transcription of an unreadable region are not
  written, so a release holding one names `attributes` uncarried and asks for `allow_lossy`. The two
  attributes an import makes, `text` and `legible`, are not a loss: an imported dataset exports
  without asking.
- The check reports the three refusals above as `refusal`, with the sentence the export raises, and
  asks no consent for a release it refuses.

An import reads each row as a four-point `polygon` of one class, `word`, whose `text` attribute is
the transcription and whose `legible` attribute is `true`, or `false` for a `###` row, which carries
no transcription; the class designates both. A quadrilateral is kept as written and never fitted to
a rectangle, so a `bbox` or `obb` exported and read back is the same four corners as a polygon. See
[import.md](import.md#formats).

**`coco` and `cvat-images` keep the string, not the designation.** Both write every attribute whole
and read it back, so a transcription and a boolean legibility survive an export and an import,
and the report asks nothing for them. What they cannot write is the class's `text` designation, so
the import makes an ordinary string attribute and no text class; `format_notes` says so.

**Every other format asks.** The compatibility report adds the `transcription` facet to `uncarried`
when a label that would be written is of a class designating text and the exporter declares neither
`writes_text` nor `keeps_text_attributes`, whatever the format's `lossy` or `loses`, and the facet
asks consent. A label a format drops for its geometry is not also counted as a lost transcription.

### The COCO format

`coco` writes COCO instances JSON - **one file per split**, under
`annotations/instances_<fold>.json`, beside the same `images/<fold>/` layout YOLO uses.

**v1 had two COCO exporters and neither described a dataset.** One skipped every annotation that
was not a box, the other every one that was not a polygon, so a project holding both - the
ordinary case, and now expressible in a single class since a class declares a *set* of
geometries - had to pick an export and silently lose the other half. There is one exporter here: COCO has always carried both, and
`bbox` is a required field on every annotation whether or not it also has a `segmentation`.

**`area` is the polygon's own area, not its bounding box's.** It is the shoelace area, and for a
polygon that crosses itself the area its lobes cover under the even-odd rule, the one that lights a
polygon's pixels in the mask formats. v1 wrote
`width * height` for a segmentation, which overstates a triangle by exactly two and any concave
shape by more. That number is not decoration: `pycocotools` buckets detections into
small/medium/large by it, so every evaluation against such a file reports the wrong breakdown and
nothing says so.

**A box or a polygon reaching past the picture's edge is cut to the picture.** `bbox` and `area`
describe what is left, and a polygon the edge cuts into several pieces is written as one ring per
piece, with `bbox` around them all and `area` their sum. A piece covering no area is left out. A
shape wholly inside the picture is written as stored. `format_notes` counts the labels cut, and one
with nothing left is reported dropped ([past the edge](#a-label-past-the-pictures-edge)). A cut label
therefore reads back as its part on the picture, and one of several pieces as one mask, a
`geometry` loss on import.

**A mask is written as compressed RLE**, `{"size": [height, width], "counts": "..."}` - the stored
counts, byte for byte the string `pycocotools` encodes - with `bbox` the smallest pixel-aligned box
around its pixels and `area` its pixel count, the two numbers `pycocotools` computes from the same
RLE. An export reads back pixel for pixel. A mask not the size of its picture refuses the export by
asset rather than being written against the wrong frame.

**Keypoints are COCO keypoint rows, in the same file as everything else.** A keypoints class's
category carries `keypoints`, its spec's point names in order, and `skeleton`, its spec's edges as
**1-based** pairs (the spec's are 0-based); a keypoints class without a spec gets the names `kp1` to
`kpN` and an empty skeleton, and is refused with `409 EXPORT_SOURCE_UNREADABLE` when its labels
disagree about `N`, because a category names one list. A row carries `keypoints` as one
`x, y, v` triplet per point, `num_keypoints` (the points whose `v` is `1` or `2`), `bbox` (the tight
extent of those points, clamped to the image: the domain keeps no box beside the points),
`area` (that box's), an empty `segmentation` and `iscrowd` `0`. `v` is the stored visibility; a
label recording none writes `2` for every point, and an unlabeled point is written `0, 0, 0`, so
its stored position is not kept - nobody judged it. A labeled point past the picture's edge is
written where it was drawn, because moving it would falsify it; only `bbox` is cut, and
`format_notes` counts such labels. A release may mix classes freely: a box class
and a keypoints class land in the same `instances_<fold>.json`.

Read back, a keypoints row is one keypoints label - class, point order, coordinates to four
decimals, visibility and spec all as written - and its box and any segmentation are a `geometry`
loss on import rather than a second label. A label recording no visibility reads back with every
point `2`, and a class without a spec reads back with the `kp1` to `kpN` one.

**This format is not lossy, and that is the point of having a second one.**
`supported_geometries` is `{bbox, polygon, mask, keypoints}`, and everything COCO has no field for - attributes,
confidence, provenance, the annotation's own id - rides in a `"visionset"` object on each
annotation. COCO is JSON and every reader tolerates keys it does not know; one nested object
cannot collide with a future COCO field the way four top-level keys could. So a release of boxes
and polygons exports **clean, with no consent at all** (one with nothing left on its picture aside), and #65's report is what refuses a release
holding a classification tag - which COCO genuinely has nowhere to put.

Smaller decisions, each of which a reader can see:

- **Category ids are 1-based**, COCO's convention rather than ours: id 0 is conventionally
  background and `pycocotools` treats a missing category id as an error. The order is the frozen
  schema's, so a class nobody used still has its id.
- **Image and annotation ids restart at 1 in every fold.** `pycocotools` loads one file at a time
  and each is its own dataset; ids continuing across folds would leave `instances_val.json`
  starting at an arbitrary number, which reads as a file with rows missing.
- **A box gets an empty `segmentation`**, not its own rectangle. A box says where something is,
  not what shape it is, and writing the rectangle would claim the object fills it - which a mask
  consumer takes literally.
- **`iscrowd` is always 0**, a mask's included. A `1` marks a region covering many instances,
  which `COCOeval` ignores rather than matches; VisionSet has no crowd flag, a mask is one object,
  and `pycocotools` decodes an RLE `segmentation` whatever `iscrowd` says. A crowd region imported
  from COCO therefore exports as an ordinary mask, the flag already reported lost on import.
- **`info` carries the release**: tag, publication moment, and the manifest hash - so an export
  traces back to a release that can be re-verified. Nothing reads the clock, which is why two
  exports of one release are byte-identical.
- **`licenses` has one entry named `unspecified`.** VisionSet records no licensing information
  about an asset anywhere, so inventing one would be a claim nobody made.

### The segmentation-png format

`segmentation-png` writes semantic segmentation as class-index PNGs: `images/<fold>/<hash>.<ext>`
beside `masks/<fold>/<hash>.png`, one mask per picture, and `segmentation.json` at the top - the
descriptor the [`segmentation-png` importer](import.md#formats) requires, so an export reads back
with nothing guessed. Every class whose declared geometries include `mask` or `polygon` gets an id,
`1` upward in the frozen schema's order, as COCO's categories do; a class that can never reach a
mask, a box-only or tag-only one, gets none, as `classification` lists only tag-capable classes.
`0` is background and no id is ignore. A mask is an 8-bit greyscale (`L`) PNG whose grey level is
the id, or 16-bit (`I;16`) when there are more than 255 ids. An unlabelled picture's mask is all
background, so a picture with nothing in it reads back as one.

```json
{
  "format": "segmentation-png",
  "version": 1,
  "encoding": "index",
  "classes": {"1": "road", "2": "car"},
  "background": [0],
  "ignore": [],
  "images": "images",
  "masks": "masks",
  "splits": ["train", "val"],
  "visionset": {"release_id": "...", "release_tag": "v1", "manifest_hash": "...", "overlaps": []}
}
```

`supported_geometries` is `{mask}`: a mask's pixels are written exactly. `degraded_geometries` is
`{polygon}`: a polygon is rasterized at the picture's size, lighting each pixel whose centre it
holds, so what is finer than a pixel is lost. A box is dropped - a box says where something is, not
which pixels it covers - as are a tag and every other geometry. A class map holds one class per
pixel, so what it cannot say is content, not geometry: several masks of one class on one picture are
written as their union, one region on re-import, and a pixel two classes claim keeps the **lower**
id. Each picture where classes contested pixels is listed under `visionset.overlaps` with the
contested pixel count and the classes involved, the one that kept them included. Attributes, confidence and provenance have nowhere to go, so `lossy` is
true. COCO panoptic segment maps are [`coco-panoptic`](#the-coco-panoptic-format)'s, and RGB
colour-encoded masks are not written.

### The depth formats

`depth-tiff`, `kitti-depth` and `yolo-depth` write an image's
[depth map](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md) beside
its picture: `images/<fold>/<hash>.<ext>`, `depth/<fold>/<hash>.tiff`, `.png` or `.npy` for each
picture carrying one, a `<fold>.txt` split list naming each picture and its depth map
(`yolo-depth` writes none), and `depth.json` at
the top stating the unit (`m`), the axis (`z`), the encoding, and each map's `sources` and
`origins` (`measured`, `imported` or `estimated`) by its path, which the
[importers](import.md#formats) of the first two read back. None writes a label: a release's labels are reported
dropped and ask consent, and a release holding a depth map is not refused as writing none. Their
target declares `carries_depth` instead of a geometry, and `GET /formats`, `GET /formats/matrix`
and `GET /export-targets` carry the same fact as `depth`.

- `depth-tiff` writes each map as a single-channel 32-bit float TIFF of the stored metres, NaN where
  nothing was measured. It is exact: a re-import stores the same bytes.
- `kitti-depth` writes KITTI depth completion's 16-bit PNG, the count `round(metres * 256)` and `0`
  for no measurement, so a value comes back within 1/512 m and exact float values are lost. A
  distance beyond `65535 / 256` m, or of 1/512 m or less, has no count but `0`, so it is written as
  no measurement; `depth.json` counts those pixels per map under `visionset.unrepresentable_pixels`
  and `format_notes` names how many maps hold one. The report names `depth_precision` in
  `uncarried`, so an export needs consent.
- `yolo-depth` is the layout Ultralytics' depth trainer reads, and its target `yolo26-depth` is the
  one target listing the `depth` task. Each map is a 2D little-endian `float32` NPY of the stored
  metres, NaN where nothing was measured, which Ultralytics reads as its own `0`; it is exact, so
  nothing asks consent but the labels it drops. A `data.yaml` names the folds as `train`, `val` and
  `test` image directories and the single class `depth`, and no `<fold>.txt` is written, because
  Ultralytics reads a split list as pictures only. A picture with no map is written and the trainer
  skips it; `format_notes` counts such pictures, and maps holding a distance of 0.001 m or less,
  which Ultralytics' loss and metrics count as no measurement. No `max_depth` is written, so its
  validator scores distances under its default 100 m. Ultralytics' `DepthDataset` reads every map
  back as the stored metres and its trainer trains a YOLO26 depth model one epoch on the export in
  CI ([`test_ultralytics_roundtrip.py`](../../tests/formats/test_ultralytics_roundtrip.py),
  [`test_ultralytics_train_smoke.py`](../../tests/formats/test_ultralytics_train_smoke.py)). It has
  no importer.

A pre-processing recipe carries each map with its picture, nearest-neighbour, through every step
whose depth rule says how, and each written file, a variant included, gets its own map under its own
name: `depth/<fold>/<hash>-aug<k>.<suffix>`. A step whose rule is `dropped`, `perspective` or
`mosaic`, writes its variants without one and the report names `depth`; see
[Depth maps through a recipe](preprocessing.md#depth-maps-through-a-recipe).

### The coco-panoptic format

`coco-panoptic` writes COCO panoptic segmentation, independent of `coco`'s instance files:
`annotations/panoptic_<fold>.json`, one RGB PNG per picture under `annotations/panoptic_<fold>/`
named `<hash>.png`, and the pictures under `images/<fold>/`. The
[`coco-panoptic` importer](import.md#formats) reads it back, as it reads COCO's own release.

The JSON carries `info` (the release's tag, date and hashes, as `coco` writes it), one `unspecified`
license, `images` (ids `1` upward per fold, in manifest order, with `file_name`, `width` and
`height`), `categories` and `annotations`, one per picture with its `image_id`, its PNG's
`file_name` and `segments_info`. Every class whose declared geometries include `mask` or `polygon`
is a category, ids `1` upward in the frozen schema's order, as `segmentation-png` numbers them;
`supercategory` is the class's own name, since VisionSet has no class hierarchy, and `isthing` is
`1`, since VisionSet has no thing/stuff flag and a mask is one object. No `color` is written.

Each mask or polygon on a picture is one segment, its id `1` upward in the manifest's order of the
picture's annotations, so two exports of one release agree byte for byte. The PNG holds each
pixel's segment id as `R + 256 × G + 65536 × B`, and `0` (void) wherever no segment is, so an
unlabelled picture's PNG is all void. Each `segments_info` entry is `id`, `category_id`, `area`
(the segment's pixel count), `bbox` (`[x, y, width, height]`, the smallest pixel-aligned box
holding it) and `iscrowd` `0`.

`supported_geometries` is `{mask}`: a mask's pixels are written exactly. `degraded_geometries` is
`{polygon}`: a polygon is rasterized at the picture's size, lighting each pixel whose centre it
holds. A box, a tag and every other geometry are dropped. A panoptic map gives each pixel one
segment and, unlike a class map, keeps segments of one class apart, so nothing is merged: an asset
where two masks or polygons claim one pixel **refuses the export**, naming the asset and both
annotations, and so does one that covers no pixel - a panoptic segment holds at least one - and a
mask not the size of its picture. Polygons that only share an edge do not overlap, with
[one rare exception](annotations.md#a-mask-is-run-length-encoded-pixels-over-the-whole-asset).
`check_export` answers that refusal as `refusal`, and an export
is refused with the same sentence before consent is asked: it counts the images and names the first
three. Both judge what the export writes, so an excluded class cannot refuse it and a recipe's
augmented copies can. The check rasterizes every polygon, so it takes seconds on a release of
thousands; the answer is kept while the workspace stays open. Every picture is checked before the
first file is written, so a refusal leaves the writer's output empty. Resolve the overlap, or export to `coco`, which keeps
overlapping masks. Attributes, confidence and provenance have nowhere to go, so `lossy` is true.

What has been checked is in the
[verification matrix](architecture/backend/formats.md#verification-matrix): fixtures and round
trips built in the tests. No panopticapi or other external reader is run.

### The Pascal VOC format

`voc` writes one XML per image under `Annotations/`, the pictures under `JPEGImages/`, and the
folds as **listings** under `ImageSets/Main/<fold>.txt`.

That last one is the structural difference from its two siblings, and it decides the layout:
**VOC splits by listing rather than by directory.** A fold's file names stems, and a reader
resolves each against the one `JPEGImages/` - so every image lives in one flat directory whatever
fold it is in. Putting them in per-fold directories, as YOLO and COCO do, would make every path in
those files wrong.

**Coordinates are 1-based and inclusive, which is what "Pascal VOC" means.** The original devkit's
annotations index from 1, and evaluation code written against them subtracts one - detectron2's
VOC loader does exactly that, with a comment saying why. A box stored as `x=8, width=16` covers
0-based pixels 8..23 and is written `<xmin>9</xmin><xmax>24</xmax>`: sixteen pixels, counted the
way the format counts them. Writing the domain's own numbers through would be off by one against
every consumer that assumes the devkit, and off by one is the error nobody notices.

Boxes are also **rounded outwards** - `floor` on the near edge, `ceil` on the far one - so the
integer box covers every pixel the float box touches. Rounding to nearest would shrink a box by up
to a pixel on each side, which matters most for the small objects a detector is already worst at.
They are clamped into the image for the reason YOLO's are, a label whose bounding box covers no
area of the image is dropped and reported, and a box whose extent rounds away
still gets `xmax >= xmin`, because an inverted box gives a reader a negative area rather than an
error.

`lossy = True` and `supported_geometries` is `{bbox}`; `degraded_geometries` is `{obb, polygon}`,
each written as its axis-aligned bounding box. The reason is not YOLO's: a VOC `<object>`
has a fixed set of children its consumers index by tag name, so there is nowhere to put an
attribute, a confidence or a provenance - where COCO can carry all three precisely because JSON
readers ignore keys they do not know.

Two values are constants rather than measurements, and both are said out loud rather than dressed
up: `<depth>3</depth>`, because VisionSet records an asset's width and height and not its channel
count while VOC readers expect the element; and `<difficult>0</difficult>` on every object, which
matters more than it looks - VOC's evaluation *excludes* objects marked `1` from both the ground
truth and the false positives, so writing one anywhere would silently change what a score means.

There is **no reference-reader smoke test** for this format, unlike the other two. VOC's devkit is
MATLAB and every Python consumer parses the XML itself, so there is no loader worth pinning a CI
job to: the document is the contract, and the golden-file tests assert it as text.

### The LabelMe format

`labelme` writes one LabelMe JSON document beside each picture: `<hash>.<ext>` and `<hash>.json`
at the top of the export for a release without a split recipe, and under `<fold>/` for one with.
The [`labelme` importer](import.md#formats) reads either layout back.

Each document holds every key LabelMe's own loader reads, and nothing more: `version` (`5.5.0`,
the schema written rather than a tool that wrote it), `flags` (`{}`), `shapes`, `imagePath` (the
picture's file name, relative to the document), `imageData` (`null`: the picture is linked, never
embedded), `imageHeight` and `imageWidth`. A box is a `rectangle` of its top-left and bottom-right
corners, `[[x, y], [x + width, y + height]]`, and a polygon a `polygon` of its vertices; every
coordinate is written as stored, in pixels, unrounded, one past the picture's edge included, and
`format_notes` counts the shapes that have one. A shape's `flags` are its boolean attribute
values and its `description` its string attribute `description` (empty without one); `group_id`
and `mask` are `null`.

`lossy = True` and `supported_geometries` is `{bbox, polygon}`, with nothing degraded: rotated
boxes, polylines, masks, tags and 3D geometry are dropped and reported, and confidence,
provenance and every attribute value other than a boolean and `description` have nowhere to go.
An export opens in LabelMe 7.9.1's own reader without repair; other LabelMe versions were not
tried.

### The Create ML format

`createml` writes Apple Create ML's **object-detection** annotation JSON, and only that: Create ML's
other tasks (classification folders, hand pose, activity, and so on) are not written. Each folder
of the export is one Create ML data source - its pictures as `<hash>.<ext>` beside one
`annotations.json` - at the top of the export for a release without a split recipe, and under
`<fold>/` for one with. The [`createml` importer](import.md#formats) reads either layout back.

The file is a JSON array with one entry per picture, labelled or not:

```json
[
  {
    "image": "<hash>.png",
    "annotations": [
      {"label": "sign", "coordinates": {"x": 12.35, "y": 3.65, "width": 4.1, "height": 1.9}}
    ]
  }
]
```

`x` and `y` are the box's **centre**, in pixels of the picture as stored, `y` growing downward;
`width` and `height` are its extent, written as stored. VisionSet stores a box by its top-left
corner, so the centre is `x + width / 2` and `y + height / 2`, rounded to ten decimal places so
the file holds no float noise such as `12.350000000000001`; the importer subtracts half the extent
and rounds the same way, so a box stored with at most ten decimals reads back exactly. A box that
crosses the picture's border is cut to the picture first, so its centre and extent are those of the
part on it, which is what reads back. `format_notes` counts such boxes, and one with no area on the
picture is dropped and reported.

`lossy = True` and `supported_geometries` is `{bbox}`, with nothing degraded: polygons, rotated
boxes, polylines, masks, tags and 3D geometry are dropped and reported, and attributes,
confidence and provenance have nowhere to go. The file records no picture size, which a reader
takes from the picture itself. The output was checked against the documented schema, not opened
in Create ML itself, which runs only on macOS.

### The Open Images format

`open-images` writes the **box annotations** of Open Images, as V4 to V7 publish them, and nothing
else of that dataset: no image-level labels, segmentation masks or visual relationships. The
export holds `class-descriptions-boxable.csv`, one `<split>-annotations-bbox.csv` per split that
holds pictures, and the pictures as `<split>/<hash>.<ext>`, the content hash being the `ImageID`.
A release without a split recipe is all `train`; with one, `val` is written `validation`, as Open
Images names it. The [`open-images` importer](import.md#formats) reads it back.

```text
LabelName,DisplayName
sign,sign
```

```text
ImageID,Source,LabelName,Confidence,XMin,XMax,YMin,YMax,IsOccluded,IsTruncated,IsGroupOf,IsDepiction,IsInside
<hash>,,sign,1,0.25,0.75,0.25,0.75,1,-1,0,-1,-1
```

VisionSet holds no Open Images MID, so `LabelName` and `DisplayName` are both the class's name.
`XMin` and `XMax` are the box's left and right edges divided by the picture's recorded width, `YMin`
and `YMax` its top and bottom divided by its height, `y` growing downward; the far edge is first
rounded to ten decimal places of a pixel and each fraction written as the shortest decimal that
reads back as the same float, so the importer, rounding again to ten decimals of a pixel, recovers
a box stored with at most ten decimals exactly. A box that crosses its picture's border is written
as it stands, with fractions below `0` or above `1`, never clamped, and `format_notes` counts it.

`Source` is blank, because it names how Google drew a box. `Confidence` is the label's confidence,
or `1` - ground truth - when it has none. `IsOccluded`, `IsTruncated`, `IsGroupOf`, `IsDepiction`
and `IsInside` are `1` or `0` from a boolean attribute of exactly that name, which the importer
also creates, and `-1`, Open Images' unknown, otherwise.

`lossy = True` and `supported_geometries` is `{bbox}`, with nothing degraded: polygons, rotated
boxes, polylines, masks, tags and 3D geometry are dropped and reported, and every other attribute
and the provenance have nowhere to go. A test reads the export with Python's `csv` module and
Pillow alone, by the published column spec; no Open Images tool was run against it.

### The TensorFlow Object Detection format

`tfrecord` writes the **TensorFlow Object Detection API's `tf.train.Example` dataset schema** - not
an arbitrary TFRecord, which is only a container - without TensorFlow or protobuf: the record
framing (length, masked CRC32C of the length, data, masked CRC32C of the data) and the protobuf
wire format are written by hand. The export holds `label_map.pbtxt` and one uncompressed
`<split>.tfrecord` per split that holds pictures, `train` for a release without a split recipe,
`train`, `val` and `test` with one. Every picture is one record, written whether or not it carries
a box. The [`tfrecord` importer](import.md#formats) reads it back, and also reads GZIP-compressed
and sharded record files.

```text
item {
  id: 1
  name: "sign"
}
```

The label map's ids are `1` upward in class-name order, so the same classes always get the same
ids; `0` is the background the API reserves. Each record's features are:

| Feature | Type | Value |
| --- | --- | --- |
| `image/encoded` | bytes | the picture's own bytes, JPEG or PNG |
| `image/format` | bytes | `jpeg` or `png` |
| `image/filename` | bytes | `<hash>.<ext>` |
| `image/source_id` | bytes | the content hash |
| `image/height`, `image/width` | int64 | the recorded size |
| `image/object/bbox/xmin`, `xmax`, `ymin`, `ymax` | float | per box, its edges divided by the width or height |
| `image/object/class/text` | bytes | per box, the class name |
| `image/object/class/label` | int64 | per box, the class's label-map id |
| `image/object/difficult`, `truncated`, `is_crowd` | int64 | per box, `1` or `0`, only when a box of the picture carries a boolean attribute of that name |

A box that covers no area of its picture is dropped and reported. Any other is clamped into its
picture, as the API expects fractions in `[0, 1]`; its far edge is first
rounded to three decimal places of a pixel. The fractions are float32, so the importer rounds each
corner back to three decimals of a pixel: a box whose corners carry at most three decimals reads
back exactly on a picture up to 16,384 pixels a side, and any other within half a thousandth of a
pixel plus the size over 2^25. A box with a flag attribute absent is written `0` beside one that
has it, and reads back `false`.

`lossy = True` and `supported_geometries` is `{bbox}`, with nothing degraded: polygons, rotated
boxes, polylines, masks, tags and 3D geometry are dropped and reported, and confidence, every other
attribute and the provenance have nowhere to go. Instance masks and keypoints are deliberately not
written in this version. A WebP picture refuses the export, because the API decodes JPEG and PNG.
A test decodes the export with its own TFRecord and protobuf parser, by the published feature names;
no TensorFlow was run against it.

### The classification format

The one installed format whose content *is* tags, and the only one that does not drop them. It
writes the pictures the way YOLO does - `images/<fold>/<content-hash>.<ext>` - plus two files at
the root: `labels.csv`, and `classes.txt` naming the label space.

`labels.csv` has three columns, `image,fold,class`, and **one row per tag annotation**. An image
carrying three tags appears three times, under one path, once per tag; its bytes are written once.
The kernel enforces no `(asset, class)` uniqueness for a classification tag, so two annotations of
the same class on one image produce two identical rows - the count follows the annotations exactly,
duplicates included, rather than deduplicating a label space this format does not own. The obvious
alternative - a folder per class, which is what most single-label tooling reads - cannot express any
of this: a multi-tagged image would have to be copied into every class directory, doubling the bytes
and making one picture look like several examples. It would also disagree with the pre-export
report, which counts annotations rather than images. That single-label layout is a separate format,
[`classification-dir`](#the-classification-dir-format), which writes one tag per picture and reports
the rest.

`image` is relative to the export root, so the directory is movable to a training machine and still
resolves. `fold` is derivable from that path and is written anyway, so a consumer reading one split
filters a column instead of parsing a path. The file is written through Python's `csv` module, not
by joining strings: a class name is normalized but not otherwise restricted, and one holding a
comma would shift every later column of a hand-built row while still parsing.

`classes.txt` is every *tag-capable* class the release declares, one per line, in the authored
schema order, including classes nothing was labelled with. Filtering to tag-capable classes is a
real departure from YOLO and COCO, which both name every declared class unfiltered - listing a
bbox-only class here would let a trainer allocate an output for a class this format can never emit.
So this format follows YOLO's class index on the *from-the-schema-not-the-data* half of its rule -
deriving the list from the annotations present is what silently changes it between two releases of
one project - and departs on the *every-class-gets-a-slot* half, which is the half that keeps a line
index stable. An additive schema change that adds `classification_tag` to an existing class can
therefore insert a name mid-vocabulary and shift every later line across two releases of one
project. `labels.csv` names a class by string, never by index, so line order is not part of this
format's contract - a consumer wanting a stable integer label builds its own name-to-index map from
`classes.txt` and cannot assume that map holds across releases.

`lossy = True`, because a row is a path and a class name - attributes, confidence, provenance and
the annotation's id have nowhere to go. `supported_geometries` is `{classification_tag}` and
`degraded_geometries` is **empty**: a box is not reduced to an image-level tag. Three boxes of one
class on one image would emit three identical rows, and a report counting them would be truthful
about a file that is not. Boxes, polygons and polylines are dropped, and the compatibility report
names them by class with a count before anything is written.

An asset with no tags gets its bytes and no row. There is no per-image file to leave empty here, so
absence from `labels.csv` is the only available spelling and it is the honest one.

### The classification-dir format

`classification-dir` writes the conventional single-label class-directory layout,
`<fold>/<class>/<content-hash>.<ext>`, with the folds `train`, `val` and `test` the release's split
assigns (everything in `train` without a recipe). It is independent of
[`classification`](#the-classification-format), whose multi-label CSV it neither reads nor changes,
and the [`classification-dir` importer](import.md#formats) reads it back.

Every class declaring a classification tag gets a directory under every fold a picture is written
to, whether or
not anything was tagged with it, so a loader that numbers classes by sorted directory name - as
`torchvision.datasets.ImageFolder` does - numbers them the same in every fold, and an empty class is
kept as an empty directory. `ImageFolder` refuses a class directory holding no picture unless it is
given `allow_empty=True`. A class that cannot carry a tag gets no directory.

Each picture is written once, as its stored bytes, never copied into a second class directory. The
format declares `single_tag`: a picture with several tags is written under the first of them by
class name, and the [report](#what-a-format-can-carry-and-what-this-release-actually-holds) counts
the others dropped; a picture with no tag is not written and is counted in `untagged_assets`.
`lossy = True`, so neither happens without `allow_lossy`, and boxes, every other geometry,
attributes, confidence and provenance are dropped as well.

A class name must be one portable directory name: the export is refused for a name that is not
NFC-normalized, holds a control character, a `/` or a `\`, starts with a dot or has surrounding
whitespace, and for two names equal ignoring case, which a case-insensitive filesystem would hold
as one directory.

### The lane formats

Five plugins - `tusimple`, `curvelanes`, `bdd100k-lane`, `culane`, `openlane-2d` - over the
`polyline` geometry #223 added. They are the port of the workload VisionSet's predecessor
actually ran, and they are what makes a lane dataset a first-class product of this tool rather
than a thing you write a script for.

All five declare `lossy = True`. A lane file has fields for a *lane*, and none of them has
anywhere to put an annotation's arbitrary attributes, its confidence, its provenance or its id.
Four of them write the vertices they were given, so `polyline` is in `supported_geometries`;
**TuSimple does not**, because its file format is "the X where the lane crosses each of these
rows", so a lane goes in as vertices and comes out as samples on a fixed grid. That is the third
state - carried, but reduced - and it is why `tusimple` declares `polyline` under
`degraded_geometries` while the other four do not.

A polyline's per-vertex `visibility` reaches **only `openlane-2d`**, the one lane format with a
per-point slot. OpenLane's flag is binary, so `visible` writes `1`, `occluded` writes `0`, and
`unlabeled` writes `1` - as does a lane with no visibility recorded at all, because OpenLane has no
"unknown" and an unjudged vertex is no claim that anything hid it. That `1` reads back as visible,
a judgement nobody made, so an `unlabeled` vertex is reported in `uncarried` as
`unjudged_vertices` and needs consent, and a release holding a lane with no visibility gets a
`format_notes` sentence saying every point of it is written visible. The other four have no
per-vertex field and drop it, reported as `vertex_visibility`. `openlane-2d` is also
the one lane format with an importer, which reads `0` back as occluded and `1` as visible; see
[import](import.md#formats).

`openlane-2d` writes upstream OpenLane's layout, the one its 2D evaluation reads: `uv` as
`[[u...], [v...]]`, `category` an upstream category integer, `attribute` the lane's left-to-right
position (`1` to `4` from `position_role`, else `0`) and a float `visibility` per point. A class
named after an upstream category (`white-dash`, `left-curbside`, `category-<n>`, ...) writes that
category, so an imported lane keeps it; any other lane takes its category from style and colour,
and road edges take the curbside categories `20` and `21` in left-to-right order. Every image
sequence the release holds a lane in is written as `labels/<fold>/segment-<source-id>/`, each frame
named by its timestamp in OpenLane's 10 ns units, with the matching pictures under `images/`; a
split that cuts a sequence writes its part of it under each fold. A lane a track observes carries that track's integer `track_id`: its imported id when that is a
non-negative integer, otherwise the next free one in its segment. A lane no track observes carries
`null`, because an identity is never invented; an untracked lane is written once, at the first
position holding its asset, so a frame whose bytes repeat another's does not repeat its labels.
OpenLane names a segment's frames by their timestamp, so a sequence with a frame of unknown timing,
or two frames of one timestamp, is written as single frames instead, every `track_id` `null`, and
its tracks do not survive the export; the report names `tracks` and `sequences` in `uncarried`
for such a release, as it names `sequences` for a sequence holding no lane. Every other image is `labels/<fold>/<hash>.json`. No `xyz` is written, and `intrinsic`
and `extrinsic` are `null` because VisionSet records no calibration.

The lane vocabulary is a convention on attribute names - `style`, `color`, `position_role`, each
a `select` - defined in `visionset/formats/lanes/_core.py` and not in the kernel, because the
domain does not know what a road is and the same geometry labels railway tracks. A missing
attribute resolves to `other` rather than refusing, and `position_role` falls back to the class
name, so a schema whose classes *are* the road positions needs no attributes at all. See
[`src/visionset/formats/lanes/README.md`](../../src/visionset/formats/lanes/README.md).

Two of the five refuse rather than invent: TuSimple will not write a lane whose points are not
sorted by ascending Y - its row sampling has no meaning for a path that doubles back, anywhere
along it - and CULane will not write two lanes claiming the same one of its four mask slots.
Equal consecutive Y passes TuSimple's check, and a row landing on such a flat step takes the X of
its first point. CULane writes every vertex rounded to whole pixels, and paints only lanes whose
position is one of its four slots into the mask; any other lane is in `.lines.txt` alone. Both name the asset, and
both are the same `ExportSourceUnreadable` the YOLO exporter raises for a class the schema does
not declare. The check reports both
([before consent](#what-a-format-cannot-write-is-refused-before-consent)).

A lane reaching past the picture's edge is written as drawn, and `format_notes` counts it. TuSimple
samples only rows of the picture, so only a lane crossing the left or right edge on one of them is
counted, and CULane's mask holds only what is on the picture.

**The YOLO dialects, COCO and VOC carry no polyline at all**, and that is checked rather than
assumed (`test_the_general_formats_declare_polyline_truthfully`). `yolov5-yaml` and `voc` reduce a
*polygon* to its bounding box, which is defensible because a polygon encloses an area a box
approximates; an open path encloses nothing, so a box drawn round it would be an invention.
`ultralytics` writes a polygon as its vertices - its presence is what selects the `segment` layout,
and its `degraded_geometries` is empty - but has no row for an open path either. COCO's
`segmentation` is a closed ring and it has no open-path primitive. All four therefore report a
polyline class as **dropped**, and their label files contain no trace of one.

### The KITTI format

`kitti` writes a release's point-cloud scans as KITTI 3D object detection splits, one per fold:
`<fold>/velodyne/<content-hash>.bin`, `<fold>/label_2/<content-hash>.txt` and
`<fold>/calib/<content-hash>.txt`, the layout the [`kitti` importer](import.md#formats) reads
back. It declares `supported_modalities` `{point_cloud}` and `supported_geometries`
`{cuboid_3d}`, so a release's images are reported dropped by count, and a `polyline_3d` or a
classification tag on a scan is reported dropped by class. `lossy = True`: attributes, provenance
and ids have nowhere to go. A confidence is written as the 16th column, KITTI's score.

**The boxes are in a canonical camera frame, not the sensor's.** A cuboid is stored in its scan's
declared frame, a `label_2` box is in a rectified camera frame, and a release holds no camera
calibration for a scan (see [the decision record](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md)).
So every box is converted with one fixed calibration, and that calibration is written beside every
frame: `Tr_velo_to_cam` is KITTI's nominal axis swap with no offset (`x_cam = -y_lidar`,
`y_cam = -z_lidar`, `z_cam = x_lidar`) and `R0_rect` is the identity. The centre drops by
`h / 2` to the bottom face, the size `(l, w, h)` becomes `h w l`, and
`rotation_y = -yaw - pi/2`, wrapped into `[-pi, pi]`; `alpha` is `rotation_y` less the angle of
the ray to the box, `atan2(x, z)`. The boxes agree with the calibration that ships beside them,
and importing the export returns the same boxes within 2 micrometres (`y` and `h` are each written
to the micrometre and the importer recomputes the centre from both), but they are not in the
original rig's camera frame, and projecting them into the original images would place them wrongly.
A written angle stays within `[-pi, pi]` after rounding: `pi` itself is written `3.141592`.
There is no image, so `P0` to `P3` are `[I | 0]`, `Tr_imu_to_velo` is the identity, the 2D box is
zeros, truncation is `0` and occlusion is `3`, KITTI's unknown.

**The calibration is a placeholder, and a field-of-view crop must be turned off.** A KITTI or
nuScenes import does not keep the source's camera calibration, so no release has one to carry,
and the [format matrix](architecture/backend/formats.md) notes the placeholder on the `kitti`
export row. The boxes and points agree with the written `R0_rect` and `Tr_velo_to_cam`, but
`P2 = [I | 0]` is no camera: a loader that keeps only the points projecting into the image, with
`u >= 0`, `v >= 0` and positive depth through `P2`, keeps only those forward of, right of and below
the lidar, and drops the rest of every scan. Turn that crop off; in OpenPCDet's KITTI dataset
config it is `FOV_POINTS_ONLY: False`. The export is also not a drop-in KITTI tree: frames are
named by content hash in per-fold folders with no `ImageSets/*.txt` and no `image_2`, so an
OpenPCDet-style loader needs an adapter, and a nuScenes-sourced export has the same layout.

**A `.bin` is in the lidar's forward-left-up axes.** A scan in `lidar_flu` is written as stored;
one in `lidar_rfu` or `camera_rdf` is turned into `lidar_flu`, points and boxes alike, by the axis
permutation its frame declares, which keeps each cuboid's yaw. Coordinates are written in the
scan's own units, which KITTI reads as metres. Each point is float32 `x, y, z, intensity`, decoded
from the stored PCD, whose fields are read by name and any numeric type: a scan imported from KITTI
is written back byte for byte. Intensity is written as stored, not normalised: KITTI's own
reflectance is 0 to 1, while a scan imported from nuScenes carries 0 to 255. A point with a
non-finite coordinate is left out, and a missing or non-finite intensity is written as `0`. Three kinds of scan are refused by asset with
`ExportSourceUnreadable` rather than written wrongly: a PLY scan, an LZF-compressed
(`binary_compressed`) PCD, and a scan whose coordinates are stored wider than float32 and lie 8192
or more from the origin, as a georeferenced scan's do, which a float32 `.bin` would round.

A class name is KITTI's first token, so whitespace inside one is written as `_`; two class names
that would become one token refuse the export, and so does a class written `DontCare`, which KITTI
readers treat as a region to ignore and the importer drops. A pre-processing recipe is refused for this format,
because it transforms images.

### The MOTChallenge format

`mot` writes a release's tracked boxes as MOTChallenge (MOT16/17/20) sequences, one per source a
released track observes: `<source-id>/seqinfo.ini`, every frame the release holds of that source,
observed or not, as `<source-id>/img1/<frame:06d><ext>`, and `<source-id>/gt/gt.txt` with
`<source-id>/gt/labels.txt`, the layout the [`mot` importer](import.md#formats) reads back. Frame
`n` is the occurrence at position `n - 1`, so only a position the release holds no frame for is a
gap in `img1/`, and the frames after it keep their numbers; `seqLength` runs to the last held
position. A video source is not listed in the manifest, and a release published before version 9
lists no source at all, so for a clip, or any sequence of such a release, only the observed frames
are written. A row is
`frame,id,bb_left,bb_top,bb_width,bb_height,conf,class,visibility`: the box in pixels as stored,
past the frame's edge included (`format_notes` counts those),
`conf` `1` for a label with no confidence and its confidence otherwise, `class` the class's 1-based
position in the release's schema, which `labels.txt` lists in that order, and visibility `-1`
(unknown). A track whose imported id is a positive integer written without leading zeros keeps it;
every other track is numbered after the largest such id in its sequence, in manifest order, so no
two tracks of a sequence share an id and ids never cross sequences.

The manifest carries no sequence name and no frame rate, so a sequence is named by its source id
and `frameRate` is the last written position over its timestamp, rounded to six decimals: an
imported MOT sequence or a clip gives its own rate back, and timing that was not uniform keeps its
frame numbers and loses its spacing. A sequence whose timing is unknown (`null`, as a CVAT task's
is) is refused with `ExportSourceUnreadable` naming the first such frame, and so, with another
message, is one whose frames after the first are all at timestamp `0`, or whose frames differ in
pixel size or image type, because `seqinfo.ini` has one of each. It declares `supported_geometries` `{bbox}` and `tracked_only`, so a
box no track observes is reported dropped (see
[dropped is not degraded](#dropped-is-not-degraded-and-one-word-for-both-was-a-lie)); a frame whose
labels are all untracked is still written when its source is listed, without them.
`lossy = True`: attributes, provenance, the source's name and a confidence of exactly `0` or `1`
have nowhere to go (`0` reads back as an ignored entry, `1` as ground truth). The release's split
recipe is not applied, because a sequence is not cut across folds, and augmented variants observe no
track and are not written. MOTS, whose rows are instance masks, is not written.

#### From boxes drawn without a track

A box drawn by hand, or written by a pre-label run, is an ordinary annotation. Until a track
observes it, `track list` shows nothing for its source, a YOLO or COCO export writes it with no
identity, and `mot` drops it. Nothing links boxes into tracks on its own: a person does it, frame
by frame, in a job that can still write the frames
([how a track observes annotations](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)).
`track propose` does not link boxes already drawn. A tracking run stops before the first frame
that carries any label ([tracking through a sequence](inference.md#tracking-through-a-sequence)),
so over a clip labeled from its first frame it proposes nothing:

```text
$ visionset track propose "$JOB" --connection multi --source "$SOURCE" --start 0 --end 5
…
Proposed 0 track(s) over 0 occurrence(s); 0 detection(s) in no proposed track. Stopped before position 0 (annotated). Nothing written.
```

This walk-through takes a clip whose open job holds two cars and a van drawn on the first frames,
and one more car nobody will track. `tests/formats/test_mot_from_existing_boxes.py` runs the same
commands. First find each frame's occurrence and each object's box. `annotation list` prints ids
only; `--json` gives each box's geometry, which tells two boxes of one class apart:

```text
$ visionset track occurrences --source "$SOURCE"
ID                                    POSITION  TIMESTAMP  ASSET
43ce8eab-2029-4216-9fb0-8381aa768150  0         0          278e78a8-9b08-48e6-82ac-5055c1a7fc5e
130299b9-e890-488d-b933-55ec71e0b07b  1         0.1        4d03206c-c5f9-497e-8fba-ea1e09a9b433
aba44e77-eac2-4fc3-9b5a-7784aec45b30  2         0.2        6c93d740-eaf8-447a-89a1-8dac04397d97
…
$ visionset annotation list "$JOB" 278e78a8-9b08-48e6-82ac-5055c1a7fc5e --json
```

Then start one track per object on its first box, and observe that object's box at each later
frame. `track start` creates the track with the box's class and observes the box, in one write:

```text
$ visionset track start --job "$JOB" --occurrence 43ce8eab-… --annotation 87d28c92-…
ID                                    CLASS  EXTERNAL_ID  OBSERVATIONS  FIRST  LAST
2f1270ee-4f77-4fde-94c4-86cc00c211c3  car    -            1             0      0
…
$ visionset track observe 2f1270ee-… --job "$JOB" --occurrence 130299b9-… --annotation 3ecf4faa-…
$ visionset track observe 2f1270ee-… --job "$JOB" --occurrence aba44e77-… --annotation 46ff2179-…
$ visionset track list --source "$SOURCE"
ID                                    CLASS  EXTERNAL_ID  OBSERVATIONS  FIRST  LAST
2f1270ee-4f77-4fde-94c4-86cc00c211c3  car    -            3             0      2
fe027f99-6102-4ab2-bbfa-11eeb4141c60  car    -            3             0      2
47dbab45-edc3-4567-89c4-6068fdce256c  van    -            2             0      1
```

`track start --json` prints the track as JSON, with its `id`, for a script. `track show TRACK`
lists the observations. A box of another class is refused (`TRACK_CLASS_MISMATCH`), and so is one
on another frame's asset (`ANNOTATION_NOT_AT_OCCURRENCE`). A box is observed once: where two
positions are one asset, because the frames' bytes are identical, the object needs a box for each
position (`ANNOTATION_ALREADY_OBSERVED`). A box on a `pre_labeled` frame is refused with
`ASSET_NOT_JUDGED`, because nobody has judged it. Edit the frame, mark it `annotated`, or confirm
every pre-labeled frame of the job with `job confirm-pre-labeled "$JOB"`, then observe it. The box
keeps its `model` provenance.

Finish the batch, publish, and check the export before writing it:

```text
$ visionset batch finish "$BATCH" --promote
$ visionset release publish --project street --tag v1
$ visionset export --project street --release v1 --format mot --check
CLASS  GEOMETRY  STATUS     ANNOTATIONS  ASSETS  REASON
car    bbox      supported  6            3
car    bbox      dropped    1            1       mot writes a label only where a track observes it, and drops it here: no track observes these 1
van    bbox      supported  2            2
mot would drop 1 annotation(s) across 1 asset(s), and write 0 annotation(s) across 0 asset(s) in a reduced form.
Re-run without --check and with --allow-lossy to export anyway.
$ visionset export --project street --release v1 --format mot --out street-mot --allow-lossy
$ cat street-mot/*/gt/gt.txt
1,1,2,4,12,10,1,1,-1
1,2,10,30,16,12,1,2,-1
1,3,40,20,14,12,1,1,-1
2,1,4,4,12,10,1,1,-1
2,2,13,30,16,12,1,2,-1
2,3,38,20,14,12,1,1,-1
3,1,6,4,12,10,1,1,-1
3,3,36,20,14,12,1,1,-1
```

Each object keeps one id in every frame, and the two cars have two ids. Ids are integers numbered
per sequence and per export, in manifest order, not stored values, so a class selection that leaves
a track out can renumber the rest. The untracked car is not written, and the report counts it in
`excluded_annotations`. `mot` asks for `--allow-lossy` on every export anyway, because attributes,
provenance and a source's name have nowhere to go. A video source writes only its observed frames to
`img1/`, so a position no track observes is a gap in the frame numbers.

The same release still exports to YOLO as class and box only, with no id column. Its report names
`tracks` in `uncarried`, so that export also needs `--allow-lossy`. `cvat-video` carries the tracks
too. A [class selection](#class-selection) keeps only the selected classes' tracks and boxes, and
does not consent to any other loss.

**When the batch is already complete,** its jobs take no more writes, so `track start` there is
refused with `BATCH_NOT_IN_ANNOTATION`. Link the boxes in a
[correction batch](batches.md#corrections-open-on-the-labels-that-are-already-there) over the
same frames, then publish again:

```text
$ visionset batch correct "$BATCH" --name link-tracks --asset "$ASSET0" --asset "$ASSET1" --asset "$ASSET2"
$ visionset batch approve "$CORRECTION"
$ visionset batch start "$CORRECTION"
$ visionset job start "$CORRECTION_JOB"
$ visionset track start --job "$CORRECTION_JOB" --occurrence … --annotation …   # and track observe, as above
$ visionset batch finish "$CORRECTION" --promote
Batch … is now completed, closing 1 job(s) with it.
Promoted 0 asset(s) into the dataset.
$ visionset release publish --project street --tag v2
```

`Promoted 0 asset(s)` is expected. The frames and boxes are already in the dataset, and a release
reads the tracks that observe the boxes it copies, so `v2` carries the tracks. `v1` is immutable. It
still refuses a `mot` export, because no track observes any of its boxes, and the refusal says so.

### The CVAT XML formats

Two formats write CVAT's XML 1.1, one per dialect, and the [`cvat-images` and `cvat-video`
importers](import.md#formats) read each back. Neither is a generic "CVAT XML": each writes only its
own dialect. Both write coordinates in pixels as stored, at full precision rather than CVAT's two
decimals and never cut to the picture ([past the edge](#a-label-past-the-pictures-edge)), a box as `xtl = x`, `xbr = x + width`, and polygon and polyline `points` as
`x,y;x,y;...`. `<meta><task>` names the release's classes in schema order, each label's `<type>` the
CVAT name of its one geometry (`rectangle`, `polygon`, `polyline`, `tag`) or `any` when it declares
several, and its attribute definitions: a `string` attribute as `text`, `number` as `number` with no
range, `boolean` as `checkbox` and `select` as `select` with its options. A shape's attribute values
are written as `<attribute name>` children, a boolean as `true` or `false`. Provenance survives only
as CVAT's `source`: `human` as `manual`, `model` as `auto` and `import` as `file`. Every shape is
`occluded="0"` and `z_order="0"`. A rotated box (`obb`) is a `<box>` of its width and height
about its centre, `xtl = cx - width / 2` and `ybr = cy + height / 2`, and a `rotation` of its angle
in degrees in `[0, 360)`, clockwise on screen as CVAT turns a box (see
[import](import.md#formats)); a rotated box at angle 0 writes no `rotation`, as CVAT does, so it
reads back as an axis-aligned box. Read back by the importer, a rotated box keeps its centre and
size to float rounding and its angle within `1e-9` radians, because it is written at full
precision; CVAT itself rounds `rotation` and coordinates to two decimals, so a box re-saved by
CVAT moves by up to `0.005` degrees and `0.005` pixels. A name or value holding a control character XML 1.0 cannot carry
refuses the export with `ExportSourceUnreadable` before anything is written. Both declare `lossy = True`: confidence, a polyline's per-vertex
visibility and the model behind a label have nowhere to go.

`cvat-images` writes `annotations.xml` and the pictures under `images/`, named by content hash, as
CVAT for images 1.1: one `<image>` per asset with its `id` in manifest order, its `name`, `width`
and `height`, and a `subset` that is its fold under the release's split recipe or `default` without
one. It writes boxes, rotated boxes, polygons, polylines and classification tags (`<tag>`) whole,
so its `supported_geometries` are those five and nothing is degraded.

`cvat-video` writes CVAT for video 1.1, one task per source a released track observes:
`<source-id>/annotations.xml` and every frame the release holds of that source, observed or not, as
`<source-id>/images/frame_<position:06d><ext>`. `<size>` runs to the last held position, and
`<original_size>` is the frames' one size; frames of two sizes or two image types refuse the
export, checked for every task before any is written. Only a position the release holds no frame
for is missing - one the source never held, or whose asset the dataset does not contain. The
importer, which keys frames by name, reads such a task back, but CVAT, which numbers a task's
pictures in sorted order, would shift every frame after that gap; a source released whole has
none. A video source is not listed in the manifest, and a release published before version 9 lists
no source at all, so for a clip, or any sequence of such a release, only the observed frames are
written. Attribute definitions are written
`mutable="True"`, because a value may change from frame to frame. A track whose imported id is a non-negative integer written without leading zeros keeps
it, and every other is numbered after the largest such id in its task. Each observation is a shape
at `keyframe="1" outside="0"`; where a track does not continue to the next frame, an
`outside="1"` keyframe follows, because CVAT otherwise carries a track across a gap and to the
task's end. A CVAT track holds one shape element, so a track observing two refuses the export; a
box and a rotated box are both a `<box>` and may share a track. It
declares `{bbox, obb, polygon, polyline}` and `tracked_only`, so a label no track observes, and every tag,
is reported dropped. The split recipe is not applied, and augmented variants observe no track.

### The destination is the caller's

`ReleaseService.export` checks `dest` before anything is written, so every surface refuses the
same paths with the same codes:

- it must be **absolute** - a relative or `~` path is `EXPORT_DESTINATION_REFUSED`. The CLI
  resolves `--out` against its working directory first; MCP passes `dest` as given;
- it must be **outside the workspace** - the workspace root, anything under it, and any directory
  containing it are refused, so an export can neither write beside `visionset.db` and `blobs/`
  nor walk them when counting. Paths are compared by file identity, so a different spelling of
  the same directory on a case-insensitive file system is refused too. Only the REST surface's
  export job, passing `owned_by_workspace`, writes inside the workspace - under its own
  `exports/`, which it builds in a temp sibling and swaps in;
- a **file**, or a directory that cannot be created or read, is `EXPORT_DESTINATION_REFUSED`
  naming the operating system's reason;
- a directory that **already holds files** is `EXPORT_DESTINATION_NOT_EMPTY` unless the caller
  passes `allow_non_empty` (`--allow-non-empty` on the CLI; MCP's envelope carries
  `retry_with: "allow_non_empty"`). Two exports in one directory would otherwise mix - a split
  release's `val`/`test` files beside an unsplit one's `train` - under a report naming only the
  second;
- a directory **another export is writing into** - or one inside or around it - is
  `EXPORT_DESTINATION_REFUSED`, and the refused export writes nothing. Once that export has written
  a file, the empty-directory check above answers first with `EXPORT_DESTINATION_NOT_EMPTY`, and a
  retry with `allow_non_empty` then meets `EXPORT_DESTINATION_REFUSED` until the other export
  returns. Once the destination is checked, `ReleaseService.export` creates it if missing and
  reserves it for the whole run, with an advisory lock (`flock`) on the directory itself, and a
  shared one on each directory above it, so nested destinations conflict and sibling ones do not.
  The lock names the directory, not a spelling of its path. It holds between two exports in one process, or two processes, whatever
  surface or workspace started them. The operating system drops it when its holder exits or is
  killed, so a crash leaves no stale reservation, and nothing is written into or beside the
  directory to hold it. The emptiness check is made again under the reservation, so an export
  that finished in between is seen. The REST export job builds into its own `.tmp-` directory, so
  its runs never meet the lock.

Even with consent the directory is **not** emptied - deleting files under a path a caller named
is not the kernel's to do - so `ExportResult`'s counts then describe the directory once the
plugin has run rather than this run alone. The REST export job replaces its own path instead,
building into a temp sibling and swapping it in, because it built the path itself. An export into
a caller's directory is written in place, but an export that **fails** - a refusal the plugin raises
mid-write, such as TuSimple's unsorted lane or a pose export over mixed geometries, or an error
while writing, or a cancellation - is cleaned up by `ReleaseService.export` itself, before it lets the
reservation go: a directory it created and found empty under the reservation is removed, and
otherwise only what the run added is, so files that were there stay, another export's finished
output stays, and a retry does not meet `EXPORT_DESTINATION_NOT_EMPTY`. Where the platform or file
system cannot lock a directory - Windows, or a network file system such as NFS - the export logs a warning and runs
unreserved, and two exports into one directory there can still discard each other's output. That holds on every surface (REST, CLI, MCP, SDK), because all go through the
service. An exporter called directly, without the service, owns no such cleanup and may leave files. Only a
process killed mid-export leaves a partial directory: delete it, or choose a fresh one, and export again.

Every image blob the release names is then **hash-checked**, the check `verify` makes, and a
missing, unreadable or altered one is `EXPORT_SOURCE_UNREADABLE` naming the asset - before `dest`
is created, so a refused export writes nothing. The recipe is checked before `dest`, so retrying
with `allow_non_empty` does not then meet a recipe refusal. The hash check precedes the copy
rather than covering it: a blob rewritten in between is not caught.

Counting is `ReleaseService`'s rather than the plugin's, deliberately: a number reported by the
thing it describes is not checkable, and an exporter that writes nothing must report zero rather
than say what it meant to do.

## At a terminal

```bash
visionset release publish --tag v1.0 --project road-signs --split 0.7,0.15,0.15 --seed 42
visionset release list --project road-signs
visionset release verify v1.0 --project road-signs
visionset release split-preview --project road-signs --split 0.7,0.15,0.15 --seed 42
visionset release split-report v1.0 --project road-signs
visionset release quality v1.0 --project road-signs --format coco
visionset export --project road-signs --release v1.0 --target yolo11 --out ./out
visionset export --project road-signs --release v1.0 --format coco --out ./out
visionset export --project road-signs --release v1.0 --target yolo11 --recipe yolo-640 --out ./out
visionset target list
```

`--split` is **one** option rather than three, because a split is one concept, `0.7,0.15,0.15` is
how it is written everywhere, and one flag means one refusal to word. `--seed` stays separate; it is
not a fraction, and without `--split` it is refused as exit 2 because it would change nothing.
`--group-by group_label` [keeps a group in one fold](#keeping-a-group-in-one-fold) and is refused
the same way without `--split`. A string that is not three numbers is exit 2, a usage error. Fractions that do not
add up, or `--group-by sequence` with no `--block-size`, are the `VALIDATION_ERROR` REST and MCP
answer for the same recipe, at exit 1: `SplitRecipe` decides, and the CLI reports its refusal the
way it reports any other.

**A tag is case-sensitive where a project name is not.** Both comparisons live in the kernel beside
the index that enforces them (`ReleaseService.get_by_tag`, `ProjectService.get_by_name`), because
they are opposites and a surface re-deriving either would eventually pick the wrong one.

**`release publish --split` warns on stderr** (not under `--json`, whose clients call `split-report`) when the cut it stored has a [warning](#what-the-cut-came-to),
and still publishes; `release split-report TAG` prints each fold's assets, units, groups (grouped recipes only), requested and actual share
and its annotations per class, then the [balance](#class-balance-per-fold) and the warnings, and `--json` gives the REST body. A release without a
recipe is exit 1 with `NO_SPLIT_RECIPE`.

**`release verify` exits 1 when the answer is no.** Nothing refused - the check ran and found
damage - but a non-zero exit is what `grep` and `diff` already mean, and the only way a script
branches on the result without parsing output:

```bash
visionset release verify v1.0 --project road-signs && ./train.sh
```

For `export`, the CLI resolves the name through the plugin registry and hands the *instance* to
`ReleaseService.export`, because the kernel is forbidden from importing the registry. It resolves a
format with `pick` and a target with `resolve_target`, never a dict lookup: a `KeyError` is outside
the `VisionSetError` tree and a typo would answer with a traceback instead of the list of installed
names. `visionset format list` and `visionset target list` print those lists without opening a
workspace at all, and `visionset format matrix` adds the importers and the tests recorded for each
format (see the [verification matrix](architecture/backend/formats.md#verification-matrix)).

**`--target` and `--format` are one choice.** A target is the model the release will train and
resolves to the format that writes for it; a format addresses no trainer. Giving both, or neither,
is a usage error at exit 2, because the mistake is on the command line and nothing has been opened
yet.

`--allow-lossy` is the third gate word, never folded into `--yes` or `--allow-destructive`. The
formats are [the YOLO dialects](#the-yolo-dialects), [COCO](#the-coco-format) and
[VOC](#the-pascal-voc-format) below.

When an export does leave something behind or write it reduced, the names go to **stderr** with
the rest of the prose, so `visionset export … | xargs` still receives exactly the directory. A
dropped class is listed on a `Not carried by` line, a reduced one on its own line:

```
Written in a reduced form by yolov5-yaml: lane (2). See visionset-export-report.json.
```

`--json` carries the whole report under `compatibility`, for the caller that never opens the
directory.

**`export --check` is how you see that report before committing to anything** (#163). Until it
landed, `check_export` was reachable over HTTP and from MCP and from nowhere at a terminal, so the
only way to find out what an export would cost was to attempt one and read a refusal naming neither
the classes nor the counts:

```bash
$ visionset export --check -p road-signs --release v1.0 -f yolov5-yaml
CLASS  GEOMETRY  STATUS     ANNOTATIONS  ASSETS  REASON
lane   polygon   degraded   2            2       yolov5-yaml writes a polygon as its bounding box; the shape is lost
sign   bbox      supported  4            4
yolov5-yaml would drop 0 annotation(s) across 0 asset(s), and write 2 annotation(s) across 2 asset(s) in a reduced form.
Re-run without --check and with --allow-lossy to export anyway.
```

Exit **1**, on `release verify`'s precedent, and on `consent_required`, the field `export` gates on - see
[Consent is required only for a loss this release would suffer](#consent-is-required-only-for-a-loss-this-release-would-suffer):
a lossy format that names nothing it loses exits 1 here even when the table is clean, because otherwise `--check && export` would promise
something the export then refuses. A format that carries the release whole exits 0 with
`coco carries everything this release holds.`, and one that would write none of its labels exits 1
with [the refusal](#an-export-of-no-labels-is-refused-whatever-the-consent) in place of the
`--allow-lossy` line, since no consent settles it:

```bash
$ visionset export --check -p road-signs --release v1.0 -f dota
CLASS  GEOMETRY  STATUS   ANNOTATIONS  ASSETS  REASON
lane   polygon   dropped  2            2       dota cannot place a polygon and drops it
sign   bbox      dropped  4            4       dota cannot place a bbox and drops it
dota would drop 6 annotation(s) across 4 asset(s), and write 0 annotation(s) across 0 asset(s) in a reduced form.
format 'dota' would write none of the 6 label(s) release 'v1.0' holds, and no consent accepts an export of no labels; export to a target or format that carries bbox, polygon, as the export target catalog lists.
```

A loss no row can show is named on its own line: over the same release of imported labels, the
`yolo11` target's table is all `supported`, and `--check` still exits 1 with
`ultralytics does not write the provenance this release holds.`, the `uncarried` facet. A format's
`format_notes` print above the summary, and a refused export prints neither.

The refusal from a real `export` now also names the flag a person types. The kernel's sentence says
`allow_lossy`, which is the service parameter; `cli/_errors.py`'s `_HINTS` adds `--allow-lossy` and
`--check` underneath, which is the surface supplying a remedy without bending a domain message
toward one caller. See [cli.md](cli.md#visionset-release-and-visionset-export).

## Over HTTP

The [API](api.md) is this service, one route per method, plus the format listing.

```
POST /datasets/{id}/releases  { "tag": …, "split"? }  → 201 ReleaseOut
POST /datasets/{id}/split-preview  { "split": …, "allow_unreviewed"? }   → 200 SplitPreviewOut, stores nothing
GET  /datasets/{id}/split-preview/{token}/members?unit=&fold=&label_class=   → 200 SplitPreviewMemberPage
GET  /datasets/{id}/releases                          → 200 ReleasePage
GET  /releases/{id}                                   → 200 ReleaseOut
GET  /releases/{id}/manifest                          → 200 application/json, raw
GET  /releases/{id}/verify                            → 200 ReleaseVerificationOut
GET  /releases/{id}/assignment                        → 200 SplitAssignmentOut
GET  /releases/{id}/split-report                      → 200 SplitReportOut
GET  /releases/{id}/quality?target=|format=            → 200 QualityReportOut
GET  /releases/{id}/export-compatibility?target=|format=&recipe=   → 200 ExportCompatibilityOut
POST /releases/{id}/export?target=|format=&allow_lossy=&recipe=    → 202 BackgroundJobOut
GET  /formats                                                 → 200 FormatPage
GET  /export-targets                                          → 200 ExportTargetPage
```

**`target` and `format` are query aliases, and exactly one is given.** Both or neither is a 422
`VALIDATION_ERROR` whose one error has `loc: ["query"]` and the message
`give exactly one of target and format`, so a client branches on the code and the location like
every other malformed request. An unknown target is 404 `EXPORT_TARGET_NOT_FOUND` naming the
installed ones; a target two installed formats both declare is 500 `EXPORT_TARGET_CONFLICT`.

**The manifest download is raw bytes off the blob store**, not `ReleaseService.manifest()`
re-serialized, and that is the point of the route rather than an optimization. A manifest is
hash-pinned evidence: what arrives must hash to `manifest_hash`, and a round trip through this
build's JSON encoder would put a second serializer between a client and the bytes the hash is
*of*. The `ETag` is that digest and the response is `Cache-Control: …, immutable`, both honest
because a document named by its own hash cannot change.

**`verify` is a GET and is not free.** It changes nothing, which is what decides the method, but
it re-reads and re-hashes every blob the release names. It answers with a report rather than a
verdict, because "is this still intact?" has more than two useful answers and somebody looking at
a damaged workspace needs the list. `missing` and `corrupt` stay separate
lists because they are different faults with different remedies, and `ok` is published as a
plain field so a client does not re-derive the conjunction slightly differently from us.

**`split` is `{train, val, test, seed?, group_by?}`**, and `ReleaseOut.split` answers all five,
`group_by` `null` for a recipe that does not group. `group_by` takes `"group_label"` and nothing
else; another value is a 422 `VALIDATION_ERROR`.

**A release with no split recipe has no assignment and no split report**, and that is a
`404 NO_SPLIT_RECIPE` rather than an empty answer. No recipe means one undivided set; answering all-train would be
indistinguishable from a real recipe that said so. An unknown release is the other 404,
`RELEASE_NOT_FOUND`, and the code is what tells "there is no such release" from "that release
divides into one fold".

**Export is queued**, and this document used to record the opposite. The limit was that
launch-and-poll needs a row to poll and a row needs a table; #328 gave the product a generic one,
so the argument expired. `ultralytics` writes one file per image and copies the pixels, which is minutes
of work behind a request with no way to report progress and every proxy's timeout in front of it.

```
POST /releases/{id}/export?format=ultralytics   →  202 Accepted
                                            Location: /background-jobs/{job_id}

GET  /background-jobs/{job_id}           →  200 { "state": "running",   … }
GET  /background-jobs/{job_id}           →  200 { "state": "succeeded", "result": { … } }
GET  /background-jobs/{job_id}/artifact  →  200 application/zip
```

**Everything a caller can be told now is still told now**, which is the half of the old shape
that survived: an unknown format is a 404 and an unconsented lossy export is a 409, both on
*this* request, and neither creates a job. So a caller holding a job id holds one that will run.
The consent check therefore happens twice - once here as the answer, once in the worker as the
guarantee - which is the same bargain a uniqueness pre-check and its unique index already strike.

**Each distinct export keeps its own archive**,
`<workspace>/exports/<release_id>/<format>-<digest>.zip`, where the 32 hex characters are a digest
of the files inside. The job's result names it and the artifact route serves it, so a job hands out
only what it wrote: an export with another target, recipe or class selection, even one running at
the same time, gets another name. Repeating an export that writes the same files replaces its
archive with an equal one instead of adding a second. An export run before archives were named this
way wrote `<format>.zip`; its job still downloads that file, and no later export overwrites it.

The unpacked output sits beside the archives in `<format>/`, a server-owned directory like
`uploads/`. It is shared by every export of that format: the last run wins, and no route serves it.
Each run builds into a `.tmp-` sibling, swaps the directory in and renames the zip into place
last, so the zip a job names is always whole and a failed run leaves the earlier exports. Concurrent
runs need no lock. A kill between the
directory's two renames leaves no directory at the final path; a server's start-up sweep renames
the retired `.tmp-<format>-<token>.old` back when nothing took its place, and removes other `.tmp-` leftovers a day after their
last change (see [persistence.md](persistence.md#temporary-files-a-killed-process-leaves-behind)).
An archive is a sibling of that directory
rather than a file inside it, so a re-export cannot sweep the previous one into the new one.

**Nothing expires it, and that is the policy rather than a gap.** Every distinct archive stays in
`<workspace>/exports/` until somebody deletes it, so a release exported many ways holds
many: there is no TTL, no size cap, no sweeper, and no `DELETE` route. VisionSet is local-first and the disk is the user's - a tool that quietly
removed a training set somebody had exported, on a schedule they did not choose, would be
solving a problem they did not report by taking an action they cannot undo. It is the same
posture blobs and staged uploads already have, and it is stated here rather than left implicit
so that "exports are never cleaned up" reads as an answer instead of an omission. A deployment
that does want a policy owns one: the directory is plain files under a path the operator chose,
and `find`, a cron job or a retention rule on the volume are all better placed to express it
than this product is.

**To free the space, delete the zips.** Removing any file named `<format>-<digest>.zip` or
`<format>.zip` under `exports/<release_id>/`, or the whole of `exports/` while no export is running,
loses nothing that cannot be exported again; leave `.tmp-` entries alone while a server runs, since
one may be an export in progress. On Linux and macOS,
`find <workspace>/exports -mindepth 2 -maxdepth 2 -name '[!.]*.zip' -mtime +30 -delete`
removes the archives last written over 30 days ago.

A job whose archive was deleted stays `succeeded`, and asking for its artifact answers `404`, saying
it is no longer on disk (`visionset background-job artifact` fails with the same message). Launch
the export again to get a new archive; the new job names it.

**Which formats exist is a property of the deployment**, so `GET /formats` answers it rather
than this document. `lossy` is on the row so a client knows before it POSTs whether the export
will need `allow_lossy=true`, instead of discovering it by getting a 409; `geometries` and
`modalities` beside it are what the format declares it can write, and `targets` names the models
it writes for. `GET /export-targets` is the same installation seen from the trainer's side, one
row per target with its `format`, `tasks`, `geometries` and `hints` - flattened so a client renders
one control from one read. The job an export launches carries `target` and `format` in its payload
and its result, and the archive is named after the format, not the target.

**`export-compatibility` is the pre-flight, and it is optional.** Same release, same format name,
and the same document the export refuses with and writes into its own output - a client showing a
consent dialog asks first, one that would rather be refused does not have to. A GET, because it
writes nothing and a release is immutable, so the answer is as stable as the release is. The 409
carries the identical body under `detail.compatibility`.

## Errors

| Error | When |
| --- | --- |
| `DatasetNotFound` | No dataset with that id in this workspace - including one in a *different* workspace, which reads as missing rather than as forbidden. |
| `ReleaseNotFound` | No release with that id in this workspace. |
| `SchemaNotFound` | The project has no schema, so there is no version to pin. Checked before emptiness. |
| `EmptyRelease` | The dataset has no assets. A release of nothing is an artifact nobody can train on. Zero *annotations* is fine - unlabeled images are legitimate training data. |
| `InvalidName` | The tag is blank once stripped, longer than 128 characters, or not a slug: it must start with a letter or digit and hold only letters, digits, `.`, `_`, `+` and `-`, because a tag can become a path component in an export. Checked on publish only; looking up a tag never refuses it for its shape. Tags stay case-sensitive. |
| `ReleaseTagTaken` | This dataset already has a release under that tag. **Case-sensitive**: a tag is an identifier like a git tag, so `v1.0` and `V1.0` are two releases. Enforced by a pre-check and by a unique index, the second so a race cannot slip past the first. |
| `NoSplitRecipe` | `assignment` or `split_report` was asked of a release published without one. Not an error in the release: no recipe means one undivided set, and inventing an all-train answer would be indistinguishable from a real one. |
| `UnserializableManifest` | A manifest holds a NaN or infinite number. Annotation geometry refuses them on write, so this guards values that reach a manifest another way; canonical JSON cannot express them, and writing `null` or the bare token `NaN` would lose data or produce a document no other tool can parse. |
| `CalibrationMissing` | An asset carrying a 3D label has no calibration, neither its own nor its source's. 409. |
| `CalibrationResolutionMismatch` | An asset carrying a 3D label has a calibration measured at another size than the asset. 422. |
| `WorkspaceCorrupt` | The manifest blob is gone, or is not a readable manifest, or the trunk holds an asset that is not stored. All are guarantees failing rather than entities missing. |
| `ExportSourceUnreadable` | The release names bytes an export cannot use - the blob is gone, no longer matches its content hash, is not an image the format can write, or is a scan `kitti` cannot decode; also a recipe given for an export that writes scans, and a release the format has no layout for, such as an `ultralytics` pose export holding boxes too or two keypoint counts, or a `coco` keypoints class without a spec whose labels disagree about the count. **409, not 500**: the request is fine and the stored state is not, so the message names the asset and reaches the caller. For a missing or altered blob the remedy is `verify` and then restoring it; for the recipe, exporting without it. A previous generation of this tool swallowed this and shipped a training set one image short. |
| `ExportBudgetExceeded` | A recipe export would hand its format more files, or an estimated size, than the [export budget](preprocessing.md#the-export-budget) allows (100,000 files and 64 GiB by default). Refused at pre-flight, and again in the export job's worker, before anything is written; an export without a recipe is not held to it. 409. |
| `ExportDestinationRefused` | The export directory is relative, inside or containing the workspace, a file, cannot be created or read, or another export is writing into it. Not overridable; the remedy is another path, or waiting for the other export. |
| `ExportDestinationNotEmpty` | The export directory already holds files and the caller has not passed `allow_non_empty`. Overridable; the files are then kept and counted. |
| `ExportFormatNotFound` | Nothing is installed under that format name. Raised by the registry in `visionset.formats`, not by this service - the kernel never sees a name. |
| `ExportTargetNotFound` | No installed format declares a target under that name. Raised by `resolve_target` on the port, over the exporters the surface passed in; the message names the installed targets. |
| `ExportTargetConflict` | Two installed formats declare one target name. A defect of the installation rather than of the request - 500 over HTTP - and the remedy is removing one of the distributions, or exporting by format name. |
| `InvalidExportTarget` | An installed format declares a target promising a geometry the format never writes. Refused at the registry scan, so a defective plugin fails every listing rather than one export. |
| `LossyExportNotConsented` | The chosen format cannot carry everything the release holds, and the caller has not passed `allow_lossy`. Raised when this release's own report is not clean, names a facet in `uncarried`, or comes from a lossy format that does not say what it loses, and it carries that report. Retryable with the flag, which is why a client must branch on the code and never on the 409. |
| `PreprocessingRecipeNotFound` | The release's project has no recipe under the name the export was given. Resolved through the project the release's dataset hangs off. |
| `AugmentationRequiresSplit` | The recipe asks for augmented variants and the release was published without a split recipe, so there is no train fold to augment. Raised at pre-flight and again at export. |
| `PreprocessingStepUnsupportedGeometry` | A recipe step cannot transform a geometry the export would carry - `rot90` or `rotate` over a polyline, a `fill` or `center_crop` resize over a polyline, a rotated box or keypoints, a resize, flip or turn over a 3D label, `coarse_dropout` over anything but a box, a rotated box or keypoints, `shear` or `random_resized_crop` over a rotated box, `perspective` over a box or a rotated box, or `random_crop`, `random_resized_crop` or `object_safe_crop` over a classification tag. A refusal, never a consent: a label that cannot follow its image is not something to consent to. Carries the step, the geometry and the first asset. |
| `AugmentationIncompatible` | The [compatibility resolver](preprocessing.md#which-step-serves-which-label) refuses a recipe step for a label the export would carry, for a reason other than a missing split, a geometry the step cannot move, a scan or a missing driver - today, the export's target training the label for a task the op does not serve. Carries every refused entry, never just the first. Raised at pre-flight and again at export. |
| `PreprocessingDriverNotFound` | No installed driver applies a step kind the recipe holds. A fact about the installation rather than the request, 500 over HTTP; the message lists the kinds that are installed. |


## In the browser

`@visionset/ui-core`'s dataset screen carries the stats, the release timeline, the
publish dialog, the project's [pre-processing recipes](preprocessing.md) and export -
addressed to a target model, with a recipe chosen beside it. Three things it takes from this page rather than
re-deciding: a release is immutable, so nothing offers an edit; verification is **on
demand**, because it re-reads every blob; and a split's fractions are compared with
the same tolerance the kernel uses, since `0.7 + 0.15 + 0.15` is not `1.0`.

Export consent is `allow_lossy` and never `confirm` - see
[ui.md](ui.md#the-dataset-its-releases-and-getting-the-data-out).
