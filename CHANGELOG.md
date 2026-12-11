# Changelog

All notable changes to VisionSet. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are
[PEP 440](https://peps.python.org/pep-0440/) for the Python distribution and the equivalent npm
semver for the frontend packages, both derived from the repository-root `VERSION`.

Six internal milestones (M1–M6) got here. The first five ended in a **git tag only** —
`v0.0.1-alpha.1` … `v0.0.1-alpha.5`, with `VERSION` sitting at `0.0.1.dev0` throughout, because
nothing was being distributed. This is the first version that is.

Changes not yet released are fragments in [changelog.d/](changelog.d/README.md), written into this
file only when a release is prepared; `node scripts/changelog.mjs preview` shows the next section.
Releases 0.0.1b5 and earlier are in [CHANGELOG-0.0.1b5-and-earlier.md](CHANGELOG-0.0.1b5-and-earlier.md).

## [Unreleased]

## [0.2.0] — 2026-12-10

A breaking change may still land in any 0.x release; it is announced here. 0.2.0 adds task-aware
model proposals, metric depth maps, the `mosaic` train-fold augmentation and a redesigned annotator. Upgrading a 0.1.0
workspace migrates it to format 37 after a pre-migration backup; install the build that wrote a
backup to restore it, as [recovery](docs/content/recovery.md#upgrading) describes. `pip install
visionset` now includes the local inference runtime on Linux, Windows x86-64 and Apple Silicon
Macs, about 3 GB to download on Linux x86-64; no weights are downloaded until you ask. Other
platforms get the base install. Read the entries marked **Breaking** under Changed before
upgrading: a local connection naming an absent `cuda` or `mps` device is now refused instead of
running on the CPU, `schema draft publish` requires `--revision`, a REST draft write that omits
`based_on` keeps the stored value, MCP `publish_schema_draft` refuses a non-boolean
`allow_destructive`, and `ingest --json` renames `job_id` to `ingest_job_id`. Platform support is as
stated in the [support matrix](docs/content/support-matrix.md): Linux is the verified reference
platform, and macOS, Windows and arm64 are not verified. OCR, new 3D model inference and the
CutMix, MixUp and Copy-Paste augmentations are not part of this release.

### Added

- Mosaic augmentation: the `mosaic` recipe step tiles a train image with three other train images of the release, for bounding boxes exported to `ultralytics`, `coco` or `voc`. Donors are chosen deterministically, clipped and discarded boxes are counted apart, and export report version 6 records the donors. ([#1250](https://github.com/Robomous/VisionSet/issues/1250))
- Prepare the agent plugin for directory listing: the Claude Code manifest now carries keywords, support, documentation and privacy URLs, an icon and its network hosts, the plugin ships a README stating what it runs and fetches, and the provider routes and approval gates are recorded. Nothing is submitted. ([#1269](https://github.com/Robomous/VisionSet/issues/1269))
- The editor's model proposals can pair a detector with a pose model such as RTMPose: each person found becomes a keypoints proposal to review, accept selectively and correct in the pose editor. The pair runs on the server; pre-labeling and the suggest tool still offer no pose model. ([#1482](https://github.com/Robomous/VisionSet/issues/1482))
- Inference connections and providers now publish `offers`: each question a model answers as one task, prompt and set of shapes, never paired across offers. An HTTP endpoint may declare several offers under one prompt instead of a `capability`; anything it cannot deliver is refused and nothing is recorded. ([#1490](https://github.com/Robomous/VisionSet/issues/1490))
- Pre-label runs and plans take an optional task and prompt kind: `class_list` (the model's own class names) and `unprompted` (nothing asked) join `text_detect`. A task or prompt the model does not offer is refused before it loads. ([#1491](https://github.com/Robomous/VisionSet/issues/1491))
- Proposals ask a model about one asset without writing, then store a chosen selection in one step: REST, `visionset inference propose|accept`, and the MCP tools `propose_annotations` and `accept_proposals`. Accepting never replaces a stored label, refuses edited or outdated proposals, and stores a repeat once. ([#1491](https://github.com/Robomous/VisionSet/issues/1491))
- A label a pre-label run or a proposal acceptance writes now records how the model made it: checkpoint, exact revision, task, prompt kind and driver, as `inference` on every annotation response. Older labels read it as null; prompt contents are never stored, and release manifests are unchanged. ([#1491](https://github.com/Robomous/VisionSet/issues/1491))
- The New model list now shows each curated checkpoint's admission: a Pending review or Unreviewed badge, and a denied entry disabled with its reason. The form never opens on an entry that is not admitted. Existing connections are unchanged. ([#1492](https://github.com/Robomous/VisionSet/issues/1492))
- Each curated checkpoint revision records licence and provenance evidence on eight axes, and only one permissive on every axis is admitted. SAM 2.1, SlimSAM and Grounding DINO are admitted on their publishers' Apache-2.0 weights licences, with training-data lineage recorded as a caveat; SAM 3 is denied; configured connections keep working. ([#1493](https://github.com/Robomous/VisionSet/issues/1493))
- Each curated server-side checkpoint has an artifact manifest pinning every file it loads by size and SHA-256. Downloads fetch exactly those files after checking the Hub agrees, and size, offline readiness and integrity checks read the manifest. The browser's EfficientSAM-Ti reads its identity and digests from its own manifest. ([#1494](https://github.com/Robomous/VisionSet/issues/1494))
- A new `rf-detr` driver detects COCO classes from a schema's class list, in boxes only. It curates the four Apache-2.0 RF-DETR checkpoints (nano, small, medium, large), pinned by commit with hashed manifests. A class list naming no COCO category is refused. ([#1495](https://github.com/Robomous/VisionSet/issues/1495))
- A new `dfine` driver detects COCO classes from a schema's class list, in boxes only. It curates four Apache-2.0, COCO-only D-FINE checkpoints, pinned by commit with hashed manifests; Objects365-derived ones are not offered. Six classes keep older spellings (`sofa`, `diningtable`, `tvmonitor`, `pottedplant`, `motorbike`, `aeroplane`). ([#1496](https://github.com/Robomous/VisionSet/issues/1496))
- An `owl` driver detects what class names describe, in boxes, with OWLv2 and OWL-ViT. `google/owlv2-base-patch16-ensemble` and `google/owlvit-base-patch32` (Apache-2.0) are curated; `google/owlvit-large-patch14`, which publishes only `pytorch_model.bin`, is not. Names over 16 tokens, other tasks and non-text prompts are refused before weights load. ([#1497](https://github.com/Robomous/VisionSet/issues/1497))
- The `rf-detr` driver now runs RF-DETR-Seg: for a schema's COCO classes it returns one pixel mask per instance at the picture's size, keeping holes, separate pieces and overlaps. Six Apache-2.0 checkpoints (nano to 2xlarge) are curated. Wrong-task requests are refused before any model loads. ([#1498](https://github.com/Robomous/VisionSet/issues/1498))
- Proposals can chain a text-prompted detector and a box-prompted segmenter: each detected box is outlined as one polygon, keeping the detector's confidence beside the segmenter's mask score and recording both models. SAM and SAM 2 connections now accept box prompts. ([#1499](https://github.com/Robomous/VisionSet/issues/1499))
- The annotator's suggest bar can detect and outline: with a ready text detector and a ready box-prompted segmenter, one press finds every instance of the held class and outlines each as a polygon, each independently acceptable, and accepting records both models. ([#1499](https://github.com/Robomous/VisionSet/issues/1499))
- A `siglip` driver tags whole images zero shot with SigLIP 2: it reads the schema's class names and answers `classification_tag` labels scored by SigLIP's raw sigmoid, which is not a calibrated probability. `google/siglip2-base-patch16-224` (Apache-2.0) is curated. Detection, segmentation and non-text prompts are refused before any model loads. ([#1502](https://github.com/Robomous/VisionSet/issues/1502))
- Pre-labeling and proposals can ask a classifier for one tag per image or several (`label_policy`), default to a floor suited to zero-shot tag scores, and never propose a tag an image already carries. Classes whose names read as the same word are left out as `name_collision`. ([#1502](https://github.com/Robomous/VisionSet/issues/1502))
- Batch pre-labeling and suggestions can now ask a schema's classes of UperNet ConvNeXt (tiny and base, MIT), which answers each matching ADE20K category with one semantic segmentation mask per class, every pixel owned by at most one class. ([#1503](https://github.com/Robomous/VisionSet/issues/1503))
- The browser editor paints masks: a brush and eraser with adjustable size, a class-coloured overlay with opacity, a separate undo history, and a panel that inspects each mask and keeps or discards model or imported ones. Masks save with the frame and never become polygons. ([#1505](https://github.com/Robomous/VisionSet/issues/1505))
- RTMPose-m proposes COCO body keypoints for each person a detector finds, as one proposal per detection over REST (`pose_connection_id`), the CLI (`--pose`) and MCP (`pose`). A keypoints class whose spec names other joints is left out, and a schema with none is refused. ([#1506](https://github.com/Robomous/VisionSet/issues/1506))
- An optional `onnx` extra installs ONNX Runtime 1.29.0 for models served as pinned ONNX files; CUDA uses `onnxruntime-gpu`, and having both builds installed is refused. ([#1506](https://github.com/Robomous/VisionSet/issues/1506))
- The browser editor now places and corrects poses: a keypoints tool puts each named joint in the schema's order, joints can be dragged, nudged, marked occluded or unlabeled and undone, and model or imported poses are reviewed in the panel. Classes without named keypoints are refused. ([#1508](https://github.com/Robomous/VisionSet/issues/1508))
- The annotate skill now tells an agent how to write and correct a pose: one point per named joint in the class's order, a visibility for each, left and right judged from the body, and never a slot reordered. ([#1508](https://github.com/Robomous/VisionSet/issues/1508))
- The annotation editor core now states what it can do with each geometry as one capability table, keeps carried annotations (masks, 3D) intact across a save, can bound undo history by entries or bytes, and defines the contract that native mask and keypoint tools will build on. ([#1510](https://github.com/Robomous/VisionSet/issues/1510))
- The browser editor gains precision editing: typed values for boxes and rotated boxes, arrow-key and button nudge, align and distribute, stepped rotation, and polygon vertex tools with snapping, simplify, split and merge. Each edit is one undo step and keeps provenance. ([#1511](https://github.com/Robomous/VisionSet/issues/1511))
- The lane panel now corrects a selected lane: add, delete and nudge vertices from the keyboard, extend either end, split a lane at a vertex, join two compatible lanes, and preview, apply or cancel smoothing. Each edit is one undo step, keeps visibility and, for a model proposal, its provenance. ([#1512](https://github.com/Robomous/VisionSet/issues/1512))
- A selected lane can now be corrected on the canvas: double-click a segment, or double-tap on a touchscreen, to add a vertex at that point, and Alt+click past either end to extend the lane to the pointer. Each is one undo step and keeps the lane's visibility and model provenance. ([#1512](https://github.com/Robomous/VisionSet/issues/1512))
- The annotator can review a model's automatic proposals for one image: filter by class, task and confidence, see candidates drawn on the canvas, select or reject them, then accept as one undo step and correct with the usual tools. Nothing is written until you accept. ([#1513](https://github.com/Robomous/VisionSet/issues/1513))
- The annotation editor's frames panel filters by class, label source and model score and says why each frame needs a look; `u` and `l` jump to the next frame needing review or scoring low. Model tags can be accepted or rejected one by one, with an optional single-label review rule. ([#1514](https://github.com/Robomous/VisionSet/issues/1514))
- The annotator's Tracks popover gains a sequence timeline, split, merge and reset-from-here repair, and a tracking run: pick a range and detector, watch progress, review proposed tracks as ghosts that write nothing, and accept the ones you keep. Mask propagation is shown as unsupported. ([#1515](https://github.com/Robomous/VisionSet/issues/1515))
- The CLI now has `visionset annotation list`, `add`, `update` and `delete`, which read a JSON payload from a file or stdin and write through the same service as REST and MCP, so the schema pin and every refusal are identical. ([#1516](https://github.com/Robomous/VisionSet/issues/1516))
- `visionset job cancel-pre-label` and the MCP tool `cancel_pre_label` stop a job's pre-labeling run, whichever surface started it, between whole frames. An MCP client that cancels a pre-labeling request now stops the run too, and the run reads `cancelled` instead of finishing unseen. ([#1516](https://github.com/Robomous/VisionSet/issues/1516))
- New `visionset batch correct` opens a correction draft over a completed batch, the CLI counterpart of REST `POST /batches/{id}/corrections` and MCP `create_correction_batch`. ([#1516](https://github.com/Robomous/VisionSet/issues/1516))
- The provider listing on REST, `visionset inference providers` and MCP's `list_providers` now report this machine's runtime profile — platform, Python, package versions, tier and devices — and whether each curated model can run locally here, with the reason when it cannot. ([#1519](https://github.com/Robomous/VisionSet/issues/1519))
- New project is a five-step dialog that creates the project with its classes, uploads its first files and fills a draft batch, resuming from where a failed step stopped. ([#1530](https://github.com/Robomous/VisionSet/issues/1530))
- Class colours can be chosen beyond the palette with a full picker that takes hex, RGB or HSL and an eyedropper where the browser has one. ([#1531](https://github.com/Robomous/VisionSet/issues/1531))
- Model labels accepted in the editor now record how they were made - model, revision, task, prompt kind and runtime - read server-side from the connection named in the new `suggested_by` field on REST, CLI and MCP. The label's row shows the record, and model views state admission in words. ([#1552](https://github.com/Robomous/VisionSet/issues/1552))
- A label made by a detector and a segmenter together now records both models, in the order they ran, with the last one named as its author. Labels from a single model and every existing label are unchanged. ([#1583](https://github.com/Robomous/VisionSet/issues/1583))
- Tracks can be proposed automatically: an admitted detector runs over a range of a video or image sequence, its boxes are linked frame to frame deterministically, and a person accepts the tracks they want. Nothing is written before acceptance; prompted mask propagation is refused. ([#1585](https://github.com/Robomous/VisionSet/issues/1585))
- The browser EfficientSAM-Ti artifact now records WebAssembly and WebGPU execution separately, each checked against the Python reference, and the app derives its execution policy from the providers the manifest records, refusing any other with `unverified-execution-provider`. `VISIONSET_WEBGPU=1` lets the on-demand browser suite run on a real GPU. ([#1587](https://github.com/Robomous/VisionSet/issues/1587))
- The CLI now covers the batch and job lifecycle REST and MCP already had: `batch create`, `show`, `repin`, `add-assets`, `remove-assets` and `delete` (asks first, `--yes` to script), `job show` and `job assign`, and `batch assets --sort/--limit/--offset`. Typed refusals and `--json` shapes match the other surfaces. ([#1619](https://github.com/Robomous/VisionSet/issues/1619))
- The CLI can now discover and inspect existing resources with the same JSON as REST and MCP: `source`, `asset` incl. `releases` (binary reads to `--output`), `project show/stats/progress/dataset`, `dataset show/stats/assets/annotations`, `release show/manifest/assignment`, `schema show/compare/preview`, and `recipe preview`. ([#1620](https://github.com/Robomous/VisionSet/issues/1620))
- The CLI can rename a project (`project update --name`), delete one (`project delete`, which states the cascade and asks unless `--yes`), remove an asset from a dataset (`dataset remove-asset`) and page its change log (`dataset changes`). MCP `update_project` takes `name`, and `list_dataset_changes` reads the log. ([#1621](https://github.com/Robomous/VisionSet/issues/1621))
- MCP gains `get_asset_points`, `get_asset`, `list_asset_batches`, `list_release_assets` and `list_asset_releases` for bounded point-cloud, asset metadata, and asset and release membership reads, and `list_project_assets` takes `source_id`. ([#1622](https://github.com/Robomous/VisionSet/issues/1622))
- MCP `ingest` and CLI `ingest` take `batch_id` to ingest into an existing batch and `source_name` to name the source; `unobserve_tracks` and a repeatable `track unobserve --occurrence` remove several observations atomically. ([#1622](https://github.com/Robomous/VisionSet/issues/1622))
- MCP `propose_tracks` now returns a `run_id` and records its run, and the new `get_track_proposals` tool reads a run back after a dropped call. ([#1622](https://github.com/Robomous/VisionSet/issues/1622))
- `visionset schema apply` accepts `--description` and `--provenance`, and `schema draft set` and MCP `set_schema_draft` can record which version a draft was seeded from, matching the REST API. ([#1624](https://github.com/Robomous/VisionSet/issues/1624))
- `visionset inference create --origin` and MCP `create_inference_connection` accept the `origin` REST takes, and the CLI `check-integrity --json` and MCP `check_connection_integrity` now carry `connection_id`, the same document the REST integrity job records as its result. ([#1624](https://github.com/Robomous/VisionSet/issues/1624))
- CLI `geometry list`, `track proposals` and read-only `background-job list|show|artifact`, and MCP `list_geometries`, `get_track` and `get_inference_connection`, close the last tracked operation gaps between REST, CLI and MCP. ([#1628](https://github.com/Robomous/VisionSet/issues/1628))
- `visionset schema apply` accepts repeatable `--class NAME[:GEOMETRY[,GEOMETRY]]` options (geometry defaults to `bbox`) as an alternative to a JSON file. ([#1647](https://github.com/Robomous/VisionSet/issues/1647))
- `visionset inference providers --probe-devices` lists the devices this machine has (`cpu`, `cuda`, `cuda:N`, `mps`) with names, memory and UUIDs, without loading a model or opening a workspace, so you can pick a `--device` before creating a connection. ([#1649](https://github.com/Robomous/VisionSet/issues/1649))
- Pre-label runs now report what they wrote by class: annotations per geometry and the model's own confidence (minimum, maximum, mean, and how many had none), counting only committed labels. Launch reports, `--json` and MCP carry it; older runs report it as unavailable. ([#1650](https://github.com/Robomous/VisionSet/issues/1650))
- Export can write only some of a release's classes: --include-class or --exclude-class on the CLI, include_classes or exclude_classes in MCP, and repeatable query parameters over REST. The format numbers the retained classes by its own rules, and the report records what the selection removed. ([#1659](https://github.com/Robomous/VisionSet/issues/1659))
- Previewing a split no longer costs a release: `release split-preview` (CLI) and `preview_split` (MCP), with `ReleaseService.preview_split`, report what a split would cut without storing anything. ([#1660](https://github.com/Robomous/VisionSet/issues/1660))
- Ingesting a clip now reports, in the result's `overlap` and on stderr, which earlier sequence sources of the project already share frames with it: distinct shared frames, a bounded list of source names, and a pointer to `release split-preview`. Nothing is merged or changed. ([#1672](https://github.com/Robomous/VisionSet/issues/1672))
- Two recipe presets, `d4-rotations` and `d4-reflections`, make the quarter turns and three of the four mirrors of a square from the existing `rot90` and `hflip` operations. They serve classification, detection, oriented boxes, segmentation and semantic labels, and not pose or lanes. ([#1679](https://github.com/Robomous/VisionSet/issues/1679))
- A `fog` augmentation veils training variants in a light grey haze of bounded density; because a haze can make a weather or visibility tag untrue, an export that would fog image-level tags asks for `allow_lossy` first. ([#1681](https://github.com/Robomous/VisionSet/issues/1681))
- Chromatic aberration augmentation: the `chromatic_aberration` recipe step moves the red and blue channels apart by a share of the image's width (`max_shift`, 0.0005 to 0.005, default 0.002), never more than 2 pixels, for lateral colour fringing. It keeps every 2D label where it is and refuses calibrated 3D labels. ([#1682](https://github.com/Robomous/VisionSet/issues/1682))
- A `perspective` augmentation warps training variants by moving each corner of the picture up to a bounded share of its short side. Polygons, masks, keypoints and lanes follow the warp, and what it cuts asks for `allow_lossy`. Boxes and rotated boxes are refused. ([#1683](https://github.com/Robomous/VisionSet/issues/1683))
- An image can carry one metric depth map, in metres along the camera's forward axis, attached from a float or 16-bit image through the CLI, REST, MCP or the SDK; the annotator shows it as a read-only layer, and a release freezes and verifies it. ([#1714](https://github.com/Robomous/VisionSet/issues/1714))
- Depth maps import and export as `depth-tiff`, exact 32-bit float metres, or `kitti-depth`, KITTI's 16-bit PNG within 1/512 m, which asks for lossy consent; any other format reports the maps it leaves out. ([#1714](https://github.com/Robomous/VisionSet/issues/1714))
- Pre-processing recipes carry depth maps with their pictures, resampled nearest-neighbour so no measured distance is blended; `perspective` and `mosaic` drop the map from their variants and ask for consent. ([#1714](https://github.com/Robomous/VisionSet/issues/1714))
- Estimate a depth map with TIPSv2 B/14 DPT, the first checkpoint admitted as metric, through `visionset depth estimate`, REST or the MCP `estimate_depth` tool. The map is the model's estimate, named by its model and revision as its source, and reports its bilinear resampling onto the picture. ([#1714](https://github.com/Robomous/VisionSet/issues/1714))
A depth map records whether it was measured, imported or estimated by a model: a supplied map is imported unless declared measured (`--measured`, `measured`), and an estimate is refused over a measured or imported map unless `--replace-supplied` (`replace_supplied`) acknowledges the replacement.
Publishing a release can leave estimated depth maps out (`--exclude-estimated-depth`, `exclude_estimated_depth`), so a dataset that must hold only measured depth can be published and exported so; the release counts the maps it left out.

### Changed

- A pose joint RTMPose places outside the picture is now proposed as unlabelled rather than as a visible edge point, so COCO and YOLO pose export it as `0 0 0`. Pre-labeling with a pose model alone is refused with `UNSUPPORTED_PROMPT`, pointing to the detector and pose pair. ([#1482](https://github.com/Robomous/VisionSet/issues/1482))
- The browser model list no longer calls an offered model "admitted": `OFFERED_BROWSER_MODELS` replaces `ADMITTED_BROWSER_MODELS`, and the browser docs say which part of EfficientSAM-Ti's pending verdict is still open and what re-pointing its source involves. ([#1486](https://github.com/Robomous/VisionSet/issues/1486))
- The release acceptance checklist, the 0.1.0 upgrade path, the semantic-mask and tracking documentation and the public-install check now match what 0.2.0 ships; the generated client no longer trips the tracked-file size gate. ([#1488](https://github.com/Robomous/VisionSet/issues/1488))
- An HTTP endpoint that declares offers is held to them: an answer in a shape its offers did not name is refused. A single-capability endpoint behaves as before. For plugin authors, `registry.capabilities()` now maps each family to a tuple of prompts. ([#1490](https://github.com/Robomous/VisionSet/issues/1490))
- The pre-label plan now also reports `prompt`, `tasks` and `class_geometries`, and the CLI gained `inference plan`, so the plan is no longer missing from the terminal. ([#1491](https://github.com/Robomous/VisionSet/issues/1491))
- The Models page, the pre-label model select and the editor's model list now read each model's offers: a checkpoint serving boxes for words and masks for a point is one row under both tasks, never under a pairing it does not declare. Models that cannot answer stay visible, disabled. ([#1492](https://github.com/Robomous/VisionSet/issues/1492))
- The oriented-box detection checkpoints reviewed for model proposals are recorded in the model admission page with their licences, lineage and ONNX feasibility. None is admitted, so no model proposes oriented boxes yet; drawing, correcting and exporting them is unchanged. ([#1500](https://github.com/Robomous/VisionSet/issues/1500))
- Records the #1501 evaluation of EfficientSAM-Ti, EfficientSAM-S and MobileSAM as backend point-prompt alternatives, with CPU and CUDA measurements and per-checkpoint admission verdicts. None is added: no provider or catalog entry changed. ([#1501](https://github.com/Robomous/VisionSet/issues/1501))
- The browser auto-label dialogs now handle a model that tags whole images: SigLIP 2 runs send `task: "classify"`, offer a one-label or several-labels choice, and leave the score floor empty so the server's classify floor applies. A classification model is no longer offered for a schema with no image-level class. ([#1502](https://github.com/Robomous/VisionSet/issues/1502))
- Mask2Former checkpoints were reviewed for instance, semantic and panoptic output and none is admitted: the Hub repositories state no weights licence while the upstream zoo is CC BY-NC 4.0, and panoptic checkpoints carry no thing/stuff map. No provider ships and no panoptic task is advertised. ([#1504](https://github.com/Robomous/VisionSet/issues/1504))
- RF-DETR Keypoint Preview was reviewed for COCO-17 pose and person boxes and is not admitted: its only weight is an unrevisioned pickle behind a mutable URL, and Transformers has no keypoint head to run it. No provider ships and no pose task is advertised; the admission page compares RTMPose. ([#1507](https://github.com/Robomous/VisionSet/issues/1507))
- Export checks now report vertex visibility as not written when a lane records it and the format is TuSimple, CULane, CurveLanes or BDD100K lane. CULane, CurveLanes and BDD100K lane releases holding nothing else those formats drop now export without asking for consent. ([#1512](https://github.com/Robomous/VisionSet/issues/1512))
- The agent plugin's skills now teach task-aware model labeling: a new `inference` skill covers discovering a model's offers and readiness, planning, proposing without writing, accepting selected proposals as model labels rather than review, and what each typed refusal means. Annotate, explore and setup point to it. ([#1517](https://github.com/Robomous/VisionSet/issues/1517))
- The agent plugin's inference skill now teaches `cancel_pre_label` instead of saying a pre-labeling run can only be waited out: what it stops, that already-labeled assets keep their `pre_labeled` labels, and that cancelling twice is harmless. ([#1517](https://github.com/Robomous/VisionSet/issues/1517))
- The agent plugin's inference skill now covers configuring a model connection by exact `model_id` and `model_revision` without a download, recording how a model label was made through `suggested_by` (the prompt kind, never its text), lane polyline, keypoint and mask examples, confidence versus per-point visibility, and sequence occurrences and tracks. ([#1517](https://github.com/Robomous/VisionSet/issues/1517))
- `pip install visionset` and `uv tool install visionset` now include the local inference runtime on Linux, Windows x86-64 and Apple Silicon Macs, about 3 GB to download on Linux x86-64. The `local-inference` extra remains as an empty alias; other platforms get the base install. ([#1519](https://github.com/Robomous/VisionSet/issues/1519))
- Local inference now checks this machine's runtime before any download, load or job, and refuses with a distinct code and structured details: unsupported platform or version, a runtime below the security floor, a broken install, an absent device (no silent CPU fallback). ([#1519](https://github.com/Robomous/VisionSet/issues/1519))
- **Breaking:** a local connection naming a `cuda` or `mps` device the machine lacks is now refused with `INFERENCE_DEVICE_UNAVAILABLE` instead of running on the CPU with a log warning. Edit the connection to a device listed in `available_devices`. ([#1519](https://github.com/Robomous/VisionSet/issues/1519))
- The job annotator is laid out as tools, picture and panel: frames advance by navigation alone, work saves itself and says so, and a Review job dialog settles empty frames and finishes, submits, accepts or returns the job. ([#1521](https://github.com/Robomous/VisionSet/issues/1521))
- Shapes on the canvas are drawn in their class colour with a selectable class tag, and the selected shape or suggestion carries a compact bar with its actions. ([#1522](https://github.com/Robomous/VisionSet/issues/1522))
- The suggest bar picks its model from a list with a detail card, shows only models that can answer, sets where the click runs from a small select, and shows the wait over the area being read. ([#1523](https://github.com/Robomous/VisionSet/issues/1523))
- The annotator's tools rail groups its tools by purpose with new shape icons. ([#1524](https://github.com/Robomous/VisionSet/issues/1524))
- The annotator's panel shows calmer class and annotation rows, and frame navigation, the frames grid and zoom share one floating dock with softer frame-state colours. ([#1525](https://github.com/Robomous/VisionSet/issues/1525))
- The point-cloud annotator shares the 2D layout and gains a display menu for colouring, point size, box close-ups and the camera band. ([#1526](https://github.com/Robomous/VisionSet/issues/1526))
- Using a different token, or signing out of one, moved from the sidebar to Settings → Access, which also says which credential this browser uses. ([#1528](https://github.com/Robomous/VisionSet/issues/1528))
- The sidebar holds only Projects, Models and Settings, collapses with ⌘B, and keeps its current, open-project and hover states distinct; a project's sections stay in its tabs. ([#1529](https://github.com/Robomous/VisionSet/issues/1529))
- Add images shows the chosen video, images or scans themselves instead of a summary card, and asks for the batch name first. ([#1532](https://github.com/Robomous/VisionSet/issues/1532))
- New model creates local connections only; existing remote connections can still be edited. ([#1533](https://github.com/Robomous/VisionSet/issues/1533))
- The class sheet lists attributes as compact rows that open onto their fields, asks before removing one, sets Boolean defaults with a switch, and picks a class colour from an inline row of swatches with a custom colour that fills in place. ([#1540](https://github.com/Robomous/VisionSet/issues/1540))
- The Dataset page draws its release history and change log as one timeline: version tags on a rail, each release's split at a glance, details with short explanations when a version is opened, and release tags in the change log that open that release. ([#1548](https://github.com/Robomous/VisionSet/issues/1548))
- The lane detection checkpoints reviewed for model proposals are recorded in the model admission page with their licences and lineage. None is admitted, so no model proposes lanes yet; drawing and exporting lanes is unchanged. ([#1586](https://github.com/Robomous/VisionSet/issues/1586))
- The third-party notices now state that the Python `onnxruntime` is an optional dependency of the `onnx` extra and is not bundled in the VisionSet wheel. ([#1617](https://github.com/Robomous/VisionSet/issues/1617))
- Ingesting into a batch that belongs to another project is now refused up front with `BATCH_NOT_FOUND` instead of failing later. ([#1622](https://github.com/Robomous/VisionSet/issues/1622))
- Workspaces migrate to format 35, which allows one live pre-label run per job and settles any older duplicates; a CLI or MCP pre-label run killed midway is now settled failed by the next launch over its job instead of waiting for a server restart. ([#1623](https://github.com/Robomous/VisionSet/issues/1623))
- `project list --json` and the MCP `list_projects` now carry each project's `digest`, as `GET /projects` does, and `annotation add` and `add_annotations` accept an empty list as a no-op at every surface: nothing is stored, no event is published and no job, batch or asset changes state. ([#1624](https://github.com/Robomous/VisionSet/issues/1624))
- **Breaking:** `visionset schema draft publish` now requires `--revision`, as REST and MCP do, so a draft cannot be published out from under somebody editing it; pass the revision `schema draft show` prints. ([#1624](https://github.com/Robomous/VisionSet/issues/1624))
- **Breaking:** a REST schema draft write that omits `based_on` now keeps the stored value instead of clearing it, as the CLI and MCP do, so the draft-is-behind signal survives a rewrite; send `"based_on": null` to clear it. ([#1624](https://github.com/Robomous/VisionSet/issues/1624))
- **Breaking:** MCP `publish_schema_draft` now refuses an `allow_destructive` that is not a JSON boolean, such as `"true"` or `1`, as `create_schema_version` already did; send `true` or `false`. ([#1624](https://github.com/Robomous/VisionSet/issues/1624))
- The next-pending-assets count now defaults to 10 on REST, the CLI and MCP, held in one kernel constant; `GET /jobs/{id}/next` defaulted to 1. Pass `n=1` to keep the old single-asset behaviour. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- An inverted track-proposal range is `INVALID_SEQUENCE_RANGE` (still HTTP 422) and an origin that does not parse is `PROPOSAL_MISMATCH` on every surface. A missing schema draft is `SCHEMA_DRAFT_NOT_FOUND` from `schema draft show` and MCP `get_schema_draft`, which now returns the draft itself instead of `{"draft": null}`. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- `visionset ingest --json` on a folder now prints the same document as the MCP `ingest` tool (`ingest_outcome`): `job_id` is now `ingest_job_id`, and `state`, `batch_name`, `processed` and `total` are added. MCP's answer gains the same four fields. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- The CLI reports a recipe or release split the domain refuses (fractions that do not add up, an unknown resize strategy, augmentation, balance policy or preset) as `VALIDATION_ERROR` at exit 1, as REST and MCP do, instead of a usage error at exit 2. Malformed option syntax stays exit 2. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- Giving both a batch id and a batch name to an ingest is now refused by the kernel and answered 422 over REST, as the CLI and MCP already did. The video bounds REST enforces (positive `--fps` and `--end-seconds`, `--scale` 1-100) now apply to the CLI as usage errors. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- The MCP instructions, `surfaces.md`, `mcp.md` and `cli.md` now match the registered tools: MCP `ingest` takes a video path, the CLI has `batch assets --job` and `inference plan`, and `init_workspace` is scoped to the server workspace. ([#1626](https://github.com/Robomous/VisionSet/issues/1626))
- A pre-label plan can be read for a draft or approved batch, not only one in annotation, so a batch can be checked before approval. A draft's plan uses the active schema version and reports `schema_pinned: false`. Batch and schema refusals now come before connection and weight checks. ([#1646](https://github.com/Robomous/VisionSet/issues/1646))
- Pre-label progress on the command line is one updating line on a terminal and throttled milestone lines otherwise, always on stderr and never on stdout. ([#1650](https://github.com/Robomous/VisionSet/issues/1650))
- The annotator now lands on Select when you move to another frame, and a new Settings switch, Keep drawing tool between frames, keeps the drawing class and shape armed instead; AI assistance is always switched off between frames. ([#1657](https://github.com/Robomous/VisionSet/issues/1657))
- In the annotation editor, a click on an existing annotation with a drawing tool or Suggest armed now selects it and switches to Select instead of drawing or asking the model; a drag still draws. Hold Shift, or turn on Draw over in the tool rail, to draw over annotations. ([#1658](https://github.com/Robomous/VisionSet/issues/1658))
- Exporting to a format that cannot write confidence, provenance or groups no longer needs `--allow-lossy` and `export --check` exits 0 for it; the omission is still reported. Losing annotations, geometry, attributes or other task-relevant fields still asks for consent. ([#1662](https://github.com/Robomous/VisionSet/issues/1662))
- Recipe output now says augmented variants are written for the train fold only: in `recipe create`, in `recipe assess` (source images and variants per fold) and in the `export` summary. `recipe operations` prints an unread parameter as "no effect on this operation" instead of "(inert)". JSON is unchanged. ([#1663](https://github.com/Robomous/VisionSet/issues/1663))
- `visionset inference delete` now takes `--json`: success prints the removed connection and a refusal carries the published error code, as on the other surfaces. With `--json` it never prompts; without `--yes` it refuses with `CONFIRMATION_REQUIRED`. ([#1686](https://github.com/Robomous/VisionSet/issues/1686))
- The package's Development Status classifier now reads Alpha instead of Pre-Alpha, which 0.1.0 shipped with.
A release holding a depth map is written as manifest version 17, which states each map's origin, and `depth.json` names each map's origin in `origins`; existing maps are recorded as estimated when their source names a model and revision, and as imported otherwise.

### Fixed

- Undoing and redoing the acceptance of a model label in the editor no longer drops how it was made: a detect-and-outline label keeps both stages, and a stage whose connection is gone or re-pointed refuses the save instead of being recorded. ([#1480](https://github.com/Robomous/VisionSet/issues/1480))
- The editor's *Reset from here* on a track is now all-or-nothing: it removes every planned frame in one request, so a refusal leaves the track as it was instead of partly reset. The REST API gains `POST /jobs/{job_id}/tracks/{track_id}/unobserve` and the SDK `TrackService.unobserve_many`. ([#1484](https://github.com/Robomous/VisionSet/issues/1484))
- Suggesting or detecting with a shape the project's schema does not admit, or for a class it does not declare, is now refused with `GEOMETRY_NOT_PRODUCED` instead of trusting the request. ([#1492](https://github.com/Robomous/VisionSet/issues/1492))
- A model pose whose point count does not match its class's keypoint spec is now discarded and counted as a discarded region, instead of failing a whole pre-label run or appearing as a proposal that can never be accepted. ([#1508](https://github.com/Robomous/VisionSet/issues/1508))
- OpenLane 2D export checks now report an unlabeled lane vertex, which OpenLane can only write as visible, as unjudged vertices needing consent, and note lanes recording no visibility. They name tracks and sequences only when a sequence cannot be written as a segment, so judged human lanes export without consent. ([#1512](https://github.com/Robomous/VisionSet/issues/1512))
- A double-click on a read-only annotation page no longer inserts a vertex into a polygon or lane. ([#1512](https://github.com/Robomous/VisionSet/issues/1512))
- The MCP tools `pre_label_job`, `pre_label_batch` and `pre_label_project` now report `stopped_early` on each job's result, as the CLI's `--json` output does, so a run stopped by `cancel_pre_label` no longer reads as a clean finish. ([#1516](https://github.com/Robomous/VisionSet/issues/1516))
- Editing a model's annotation no longer requires resending its `model_ref`: an update that leaves `model_ref` or `confidence` out keeps the stored values, and one naming a different value is refused as `INVALID_ANNOTATION` instead of being silently ignored, identically over REST, the CLI and MCP. ([#1516](https://github.com/Robomous/VisionSet/issues/1516))
- Undoing the delete of a model label after a page reload now restores its model record when exactly one configured connection runs each recorded model and revision, instead of always dropping it. ([#1518](https://github.com/Robomous/VisionSet/issues/1518))
- Arming one class's shape no longer hides the other shapes from the tools rail. ([#1524](https://github.com/Robomous/VisionSet/issues/1524))
- An annotation row's actions are clickable before the row is hovered or selected. ([#1525](https://github.com/Robomous/VisionSet/issues/1525))
- Pages no longer jump while fonts, counts and lists load, on desktop and phone widths. ([#1527](https://github.com/Robomous/VisionSet/issues/1527))
- The Drawn as list can be picked from inside dialogs, including Add a label class in the annotator. ([#1530](https://github.com/Robomous/VisionSet/issues/1530))
- A chosen video no longer flickers while its preview loads. ([#1532](https://github.com/Robomous/VisionSet/issues/1532))
- A bounding box, polygon or polyline coordinate, a click point or a number attribute set to NaN or Infinity is now refused with a validation error instead of being stored and read back as null. ([#1538](https://github.com/Robomous/VisionSet/issues/1538))
- The editor's model picker now shows every unavailable reason above its footer and lets the card follow a hovered unavailable row. Click and Detect all open on a model with weights before a placeholder, crowded boxes show only the names that fit, and Detect all names its prompt. ([#1553](https://github.com/Robomous/VisionSet/issues/1553))
- Detect all now shows the prompt it will send beside its label (`Detect all "vehicle"`) wherever the bar has room, and keeps it in the button's accessible name when the bar is narrow. ([#1553](https://github.com/Robomous/VisionSet/issues/1553))
- The inference agent skill now documents the `segmenter`, `pose` and `label_policy` parameters of `propose_annotations`, and the run parameters of the pre-label tools. A test checks every parameter of those tools against the served schemas. ([#1617](https://github.com/Robomous/VisionSet/issues/1617))
- A job now holds at most one live pre-label run across the browser, API, CLI and MCP: an equivalent request joins it, a different one is refused `PRE_LABEL_RUN_CONFLICT`, the whole selection is checked before anything runs, and a launch over several jobs reports each one, failures included. ([#1623](https://github.com/Robomous/VisionSet/issues/1623))
- The CLI `inference list`, `show`, `update` and `test-endpoint --json` and the MCP connection tools now read connections as REST does: an older ready connection shows its capabilities instead of none, and an update answers its latest download and integrity check. ([#1624](https://github.com/Robomous/VisionSet/issues/1624))
- An MCP write that starts a pending job now does so inside the write's own transaction, so a refused write (an unknown annotation, a reviewed asset, a closed batch, an unsettled completion) leaves the job pending. The SDK gains `JobService.starting_on_write`; `start_if_pending` and `require_settled` are removed. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- A pre-processing recipe's `used_by` now counts every succeeded export that applied it, whichever surface ran it: the CLI's `export` and MCP's `export_release` record each export as one `export.release` job row. The CLI's `track propose` also records its run, so `track proposals` reads it back. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- `release publish --split` no longer swallows every failure of the split report. When the report of the already-committed release is refused, the release is still reported, stderr names the code, and the command exits 1; other failures propagate. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- Interrupting a folder ingest with Ctrl-C, or any `SystemExit`, now records the run as `failed` instead of leaving it at `running`, where nothing could resume it; the CLI holds a second Ctrl-C off until that is written. Resuming the row over REST completes without duplicate assets. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- `visionset background-job` now prints the shared `background_job` projection, the fields `GET /background-jobs/{id}` answers, and its `artifact` command and the REST artifact route use one path check, so a stored path escaping the workspace is refused identically on both. ([#1625](https://github.com/Robomous/VisionSet/issues/1625))
- `get_asset_image` now returns per-axis `scale_x` and `scale_y`, measured from the encoded preview, plus a text line stating the conversion. `scale` stays as an alias of `scale_x`; it was wrong for y when width and height round independently. ([#1631](https://github.com/Robomous/VisionSet/issues/1631))
- A pre-label run whose process cannot be shown alive can now be abandoned deliberately (`visionset job abandon-pre-label` or `POST /jobs/{job_id}/pre-label/abandon`), scoped to the run id and owner `pre_label_run` now shows. An abandoned run writes nothing more, and its late receipt never overwrites the settled row. ([#1634](https://github.com/Robomous/VisionSet/issues/1634))
- `scripts/build_dist.sh` now installs the frontend dependencies from the lockfile itself, without a terminal prompt, and stops with a clear error if pnpm is missing or the install fails, so a release build no longer depends on a manual install step. ([#1648](https://github.com/Robomous/VisionSet/issues/1648))
- `export --format yolo26` now says `yolo26` is an export target and to use `--target yolo26`, naming the format it resolves to, and `--target ultralytics` says to use `--format`; `recipe assess` and `release quality` give the same correction, under the existing `EXPORT_FORMAT_NOT_FOUND` and `EXPORT_TARGET_NOT_FOUND` codes. ([#1661](https://github.com/Robomous/VisionSet/issues/1661))
- YOLO exports no longer write `path: .` in `data.yaml`, which Ultralytics resolved against the training process's working directory; the split paths now resolve against the descriptor's own directory, so an export loads from anywhere, moved or renamed. Earlier exports still import. ([#1670](https://github.com/Robomous/VisionSet/issues/1670))
- A MOT or CVAT for video export refused because no track observes any box now says to link the boxes into tracks and publish again, rather than only pointing at another format. The release docs walk boxes drawn without a track through to a MOT export. ([#1671](https://github.com/Robomous/VisionSet/issues/1671))
- Accepting model proposals no longer scrolls the annotator shell up and hides its top bar; selecting an annotation scrolls only the annotation list. ([#1693](https://github.com/Robomous/VisionSet/issues/1693))
- The recipe editor now shows Vignette and Perspective with a name, icon and description like every other augmentation, instead of their raw operation names. ([#1703](https://github.com/Robomous/VisionSet/issues/1703))

### Security

- Local inference refuses torch older than 2.10 or 2.14.x and transformers older than 5.17 with `INFERENCE_SECURITY_RESTRICTED` (CVE-2026-24747, GHSA-v32g-mr63-3j83, CVE-2026-4372 and others), Intel Macs included. Only safetensors weights are fetched or loaded; a revision without them is refused before download. ([#1519](https://github.com/Robomous/VisionSet/issues/1519))

## [0.1.0] — 2026-12-02

The first release that is not a beta. A breaking change may still land in any 0.x release; it is
announced here. Platform support is as stated in the
[support matrix](docs/content/support-matrix.md): Linux is the verified reference platform, and
macOS, Windows and arm64 are not verified. `@visionset/browser-inference` stays private and ships
only inside the app bundle.

### Added

- The `openlane-2d` exporter writes upstream OpenLane's layout, with lane points as `[[u...], [v...]]`, left-to-right lane positions and curbside road-edge categories, and writes each image sequence as a `segment-<source-id>/` folder that keeps every lane's `track_id`. A sequence with no recorded timing loses its tracks; earlier exports still import. ([#365](https://github.com/Robomous/VisionSet/issues/365))
- The Dataset section shows the quality report: the working copy and each release carry a folded Quality panel whose band gives the verdict, and opened it lists each finding with its remedy and where to apply it. A release's report re-reads every file, so it waits for Check. ([#1314](https://github.com/Robomous/VisionSet/issues/1314))
- An on-demand script, `scripts/verify_real_inference.py`, runs the released SlimSAM, SAM 2.1, SAM 3 and Grounding DINO checkpoints from an installed wheel and follows each result into a release. It needs Hub access and is not run in CI; `inference.md` records its results on CPU and CUDA. ([#1317](https://github.com/Robomous/VisionSet/issues/1317))
- A local connection now reports whether its pinned model is complete in the shared Hugging Face cache, across the SDK, REST, CLI, MCP and the Models page. A ready connection whose files are missing shows a clear recovery action. ([#1450](https://github.com/Robomous/VisionSet/issues/1450))
- The Docker stack keeps model weights on a persistent Hugging Face cache volume separate from workspace data, and an accepted architecture decision records why weights belong to the user rather than the workspace. ([#1452](https://github.com/Robomous/VisionSet/issues/1452))
- **A job's pre-labeled assets can be confirmed in one call.** `visionset job confirm-pre-labeled`, `POST /jobs/{id}/confirm-pre-labeled` and the MCP tool `confirm_pre_labeled` move them to `annotated` without human review. Labels stay the model's, nothing becomes `accepted`, each moved asset reads `bulk_confirmed`, and `--min-confidence` leaves weaker ones `pre_labeled`. ([#1455](https://github.com/Robomous/VisionSet/issues/1455))
- A release split can keep a clip's neighbouring frames apart: `--group-by sequence --block-size N` (REST and MCP `split.block_size`) cuts each browser-imported clip and imported sequence into blocks of N positions and keeps every block in one fold. The split report counts the remaining boundary pairs as `sequence_boundaries`. ([#1456](https://github.com/Robomous/VisionSet/issues/1456))
- Publishing a sequence split is refused with `409 SEQUENCE_SPLIT_REFUSED` when no asset sits in a sequence or the blocks would leave a requested fold empty. Such a release is manifest version 15 and records each video frame's `clip_frames`; releases under other recipes keep their bytes. ([#1456](https://github.com/Robomous/VisionSet/issues/1456))
- Bug and workflow-gap issue forms, a pull-request template and one reporting policy say what a report contains, what it must never contain and where security findings go; a check fails a pull request that credits a coding agent as co-author or carries a generated-with line. ([#1458](https://github.com/Robomous/VisionSet/issues/1458))
- Agents can offer to report a VisionSet defect or workflow gap: the plugin's new report skill drafts a sanitized issue and submits it with your own GitHub CLI only after you approve the exact text, and MCP-only clients read the same policy as the visionset://reporting resource. ([#1459](https://github.com/Robomous/VisionSet/issues/1459))
- Video can be ingested on the server through the SDK, `visionset ingest <clip>`, the MCP `ingest` tool and an upload to `POST /projects/{id}/video-ingests`: the system FFmpeg 6.1 or newer, when installed, draws frames on the browser's grid and the decoder build is recorded as provenance. Browser import is unchanged. ([#1469](https://github.com/Robomous/VisionSet/issues/1469))
- Server-side video ingest takes several timeline ranges (`--range 0:20 --range 30:40`) and exact sample counts (`--range 0:20@20`, `--count N`) from the SDK, CLI, MCP and REST. Requested and decoded timestamps are both kept, and positions keep their gaps. The browser timeline is unchanged. ([#1471](https://github.com/Robomous/VisionSet/issues/1471))
- Added prompt examples for turning a video into a YOLO dataset with a coding agent: the full clip at a frame rate, selected time ranges, and an exact frame count with a sequence-grouped split.

### Changed

- A `coco-panoptic` export checks every picture before it writes anything, so an overlapping or empty segment, or a mask not the size of its picture, refuses the whole export with nothing written. ([#365](https://github.com/Robomous/VisionSet/issues/365))
- A recipe exported through `coco-panoptic` is judged over its masks and polygons as panoptic segments: `hflip`, `vflip`, `rot90` and `brightness_contrast` are allowed, and any other step, a resize included, is refused with 409 `AUGMENTATION_INCOMPATIBLE` in the preview, the pre-flight and the export, before consent is asked. ([#365](https://github.com/Robomous/VisionSet/issues/365))
- **Breaking:** an export that would write none of a release's labels is refused with 409 `EXPORT_SOURCE_UNREADABLE` even with `allow_lossy`; choose a format or target that carries them, as the pre-flight suggests. Consent is now asked only for an actual loss, and `loses` and `uncarried` name what would be dropped. ([#365](https://github.com/Robomous/VisionSet/issues/365))
- **Breaking:** the `yolov8`, `yolo11`, `yolo12` and `yolo26` export targets no longer list `obb`, and `yolo26` no longer lists `semantic` or `depth`, which their format never wrote. Export oriented boxes to the new `yolov8-obb`, `yolo11-obb`, `yolo12-obb` and `yolo26-obb` targets of `yolo-obb` instead. ([#365](https://github.com/Robomous/VisionSet/issues/365))
- A `kitti` export names its placeholder calibration: `P2` is `[I | 0]`, so a trainer's field-of-view crop must be turned off; `releases.md` explains why. ([#365](https://github.com/Robomous/VisionSet/issues/365))
- Model weights now live in your standard Hugging Face cache instead of each workspace's `models/` folder, so workspaces and applications share one copy. An old `models/` folder is no longer read; remove it yourself if you want the space back. ([#1449](https://github.com/Robomous/VisionSet/issues/1449))
- Setting up a connection over a complete cached snapshot transfers nothing, offline included, and download sizes now count only the bytes still needed. An incomplete or unverifiable cache is refused with the command that fills it. ([#1450](https://github.com/Robomous/VisionSet/issues/1450))
- **Breaking:** an integrity check no longer deletes damaged files from the shared cache; it reports them. Repair is now explicit (`inference download --repair`, `repair=true`) and re-fetches only the damaged files. ([#1451](https://github.com/Robomous/VisionSet/issues/1451))
- **`batch list` shows a `PRE_LABELED` column**, and `batch assets` a `BULK_CONFIRMED` column and a count by progress, so a pre-labeling run that worked is visible. `job mark --help` now lists the legal moves from each state. ([#1455](https://github.com/Robomous/VisionSet/issues/1455))
- The Suggest bar's toggle for where a click is answered reads Backend | Browser instead of Server | Local, because "Local" was easily confused with local inference connections, which run on the backend.

### Fixed

- A `cuda:N` device past the last GPU now falls back to the CPU with the same warning as a missing device, instead of failing when the model is moved to it. ([#1317](https://github.com/Robomous/VisionSet/issues/1317))
- Dismissing the Delete batch confirmation with Escape or Cancel returns keyboard focus to the button that opened it, so a keyboard user keeps their place in the batch panel. ([#1400](https://github.com/Robomous/VisionSet/issues/1400))
- `visionset server` on a port already in use exits 1 with `port N on HOST is already in use; pass --port`, and an unbindable address names the reason, instead of crashing Python 3.14.4 with a segmentation fault. ([#1453](https://github.com/Robomous/VisionSet/issues/1453))
- A source or git install, which has no compiled browser app, now says so: the server warns at startup, and `/` and `/app/` answer 404 with a page naming the release wheel or `bash scripts/build_dist.sh` instead of a bare `NOT_FOUND`. ([#1454](https://github.com/Robomous/VisionSet/issues/1454))
- `visionset mcp` now starts in a directory with no workspace instead of exiting, so an agent client no longer caches the failure; every tool answers `NOT_A_WORKSPACE`, and the new `init_workspace` tool creates the workspace. ([#1457](https://github.com/Robomous/VisionSet/issues/1457))
- `visionset format list` now lists import-only formats such as `nuscenes` in a new `DIRECTION` column, as `format matrix` does, while `--json` still lists exporters; a lossy-export refusal on the terminal now spells the flag `--allow-lossy`.

## [0.0.1b6] — 2026-12-01

### Added

- **The recipe editor is a desktop-first workspace.** The dialog takes the window up to 96rem wide and 64rem tall, lays the controls out in two columns beside a wider preview (24rem, 30rem on a large window) and keeps one column beside the preview on a landscape tablet; the rule is written down as the desktop-first principle in the product UI principles and `DESIGN.md`.
- **`object_safe_crop`: a crop that keeps at least one object whole.** A new version-1 op, the first the registry declares `reads_labels`: each training image's label boxes, read once from the release's frozen manifest as the export narrows it and where the resize left them (a label partly off the image is not an object), choose a window that holds one object's bounding box whole, redrawn at most 10 times and then widened to hold it; an image with no objects keeps a centred window. The draw records `objects`, `target` and `fallback`, which the preview shows. The variant's seed and key carry a digest of that label snapshot (`<hash>-obj<digest>-aug<k>`), so one image under two labellings is two files, while every recipe without the step keeps its hash, seeds, keys, plans and report bytes. Its plan is the one the geometry, the pixels, the preview and the assessment read; the pixel driver still sees only the draw. It must come before any step that moves a label, refuses image-level tags and serves no classifier, and its cuts ask for `allow_lossy` like any crop's. A preview takes an optional `target` and narrows the labels as an export to it does. An export of a recipe holding it writes report version 4, whose plans carry their snapshot so a replay needs nothing else; versions 1 to 3 still read. The registry rows gain `reads_labels` on every surface, and the recipe editor offers the op and orders it first. The augmentation ADR is amended to allow it (#1242).
- **Recipe presets and deterministic class balancing.** Seven presets - classification, detection, segmentation, oriented boxes, pose, lanes and camera conditions - are ordinary recipe specs built from the registered operations, listed by `GET /recipe-presets`, `visionset recipe presets` and the MCP tool `list_recipe_presets`, offered in the recipe editor and taken by `recipe create --preset`; a test resolves each for every task and label kind it claims, and none recolours, crops or balances. A recipe's optional `balance` (`uniform`, or `class_target` with per-class label targets, and an optional `max_variants`) plans each train image's variant count from the frozen manifest and the spec alone, `variants_per_asset` becoming the per-image cap; an image is driven by its class furthest below target, co-occurring classes rise with it and are reported, and a class with no train label stays at 0. Validation and test images, the release and the source images are untouched. The export budget, the assessment's counts and the files written sum the same counts; the assessment and the CLI's `recipe assess` show each class's labels before and after; the export report moves to version 3, recording the balance and each source's count, and still reads and replays versions 1 and 2. A recipe without a balance keeps its hash and goldens. `LabelKind` joins the open vocabularies on the wire (#1249)
- **A recipe preview says what the variant drew and lost, and an export report can be replayed from the CLI and MCP.** `POST /projects/{id}/preprocessing-preview` now answers `draws` (each step's sampled values for the shown variant, nested ones named by path), `losses` (every label a step cut away or down, with its class and the step), `showcase`, `content_hash` and `recipe_hash` (the key the export report records the plan under), and `export_width`, `export_height` and `downsampled`. The recipe editor lets a person choose one of the first training images and a variant, shows the sampled values, the labels cut and a reproduce key, labels the full-strength showcase as an illustration no export writes, and says when the picture was shrunk. `visionset recipe replay PATH` and the MCP tool `replay_export_report` replay a report against the installed drivers without a workspace, through the new `replay_report` in `visionset.kernel.services`; a regression test holds the preview of a training variant byte-equal to the exported file for `hflip` and `random_crop`, and replay is checked for every registered op (#1247).
- **Spatial augmentations and crops: `translate`, `zoom`, `shear`, `random_crop` and `random_resized_crop`.** Each is version 1, bounded and `lossy`, drawn from its own step stream and applied through one affine map the geometry transform and the Pillow driver both read, so labels and pixels stay aligned on any canvas shape. Boxes, polygons, masks, lanes and keypoints follow them; a lane or keypoint set cut by the canvas edge is dropped whole and counted, visibility is never rewritten, and point order is kept. `shear` and `random_resized_crop` refuse rotated boxes; both crops refuse image-level tags and serve no classifier; the moves, zoom, shear and crops serve pose. What they cut is counted per variant copy and asks for `allow_lossy` before anything is written. `random_resized_crop` redraws a window that does not fit at most 10 times and then keeps a centred one. `coarse_dropout` now comes after every op that can cut. (#1241, #1242).
- **Masks are resized and moved nearest-neighbour.** Every resize strategy now carries a mask instead of refusing it, and so do the new spatial ops: each output pixel takes the source pixel under its centre, so a mask stays one label's pixels, two masks never come to share one, and a composed class map keeps its ids; a cropping resize or op cuts or drops a mask by its pixels' centres. The compatibility resolver can judge an export's masks as panoptic segments (`judged_as`), refusing every step before writing. An export to a pose target now says that `hflip` and `vflip` are refused because no keypoint spec declares left/right pairs (#1246).
- **Twelve augmentations for colour, tone, camera degradation and occlusion.** The registry gains `hue_saturation`, `gamma`, `grayscale`, `channel_shift`, `autocontrast`, `gaussian_blur`, `motion_blur`, `noise`, `jpeg`, `downscale`, `coarse_dropout` and `shadow`, each version 1 with bounded parameters and its own step stream, applied by the built-in Pillow driver with no new dependency, and offered in the recipe editor. None moves a coordinate. Two semantic effects are new: `recolors` on the three colour ops, which the editor warns about because no class is marked as defined by its colour, and `occludes` on `coarse_dropout`, which the gated text and panoptic kinds refuse. `coarse_dropout` is lossy: it judges boxes, rotated boxes and keypoints, drops a label its holes hide past half (a visible keypoint under a hole drops its annotation), keeps the rest unchanged and counts them in `augmented_by` rows behind `allow_lossy`, and refuses polygons, masks, lanes, tags and 3D labels. `noise` derives its samples from the plan, and `jpeg` hands a JPEG source back compressed once. Existing recipes keep their hashes, draws and goldens (#1243, #1244, #1245)
- **One example takes every required task to an independent consumer.** `examples/task_workflows.py` runs classification, detection, instance and semantic segmentation, oriented boxes, pose, 2D lanes, video tracking and point-cloud cuboids each from generated media (stills, clip frames, PCD scans) through review with a correction, curation, a correction batch, a grouped split, a recipe where the task allows one, and a preflight, to an export read by `ultralytics`, `pycocotools`, `motmetrics`, `torch` or `pykitti` when installed and by its own readers otherwise; `--train` adds short CPU training steps. A smoke test runs it in the `python` job without the readers. In `format-smoke`, `ultralytics`' DOTA converter now reads the `dota` export, and `motmetrics` scores the `mot` export (MOTA, IDF1, identity switches) with IoU distances computed in the test, since its own `iou_matrix` needs NumPy 1. An `augmentation` run takes an imbalanced detection release through the `detection` preset behind an `object_safe_crop` with a `uniform` balance: the export without `allow_lossy` is refused and writes nothing, the consented one keeps validation and test byte-identical to a plain export, writes the variants and per-class counts the preflight planned to the train fold only, replays its report as `match`, and is read by `pycocotools` and `ultralytics` (#1322)
- **The release runbook covers release candidates, rollback and the announcement, and the publish workflows dry-run by default.** `releasing.md` separates pre-publication candidate testing from post-publication verification, requires a separate maintainer go/no-go, and adds an evidence index with one row per gate (every status "Not yet recorded"), the yank and deprecation tools, and an announcement checklist. Both publish workflows now fail unless dispatched against the tag derived from `VERSION`, and upload nothing unless dispatched with `dry-run=false`. A packaging test reinstalls and uninstalls the wheel and checks that a workspace is untouched (#1324)
- **The examples page says how to reproduce the independent-consumer evidence.** It gives the `format-smoke` commands and the locked reader versions (`ultralytics` 8.4.220, `pycocotools` 2.0.11, `motmetrics` 1.4.0), what each reader checks (one CPU epoch, load only, or a test-local reader), and where the fixtures come from: generated pictures in CI, and opt-in KITTI and nuScenes samples with their licences and the checksums that were recorded. A generated fallback is not field validation, no trainer ships and no accuracy is promised (#1322)
- **An export job can be cancelled between images and reports its progress.** The kernel's content reader, which every format reads images through, is the checkpoint, so the `Exporter` port is unchanged. A cancelled export leaves no directory or archive. A test checks that an accepted export's peak memory does not grow with image size, and the docs drop the claim that cancelling is checked only once.
- **Publishing refuses a member emptied under open work, whatever the consent.** A member that carried labels when an open batch's job began and carries none now would ship with an empty label list, read as a reviewed negative. `publish` now refuses it with 409 `RELEASE_HAS_DELETED_LABELS` (CLI exit 1, MCP envelope without `retry_with`), with the same `detail` as `RELEASE_HAS_UNREVIEWED_WORK`, before the consent guard and even with `allow_unreviewed`; completing the batch lifts it. A genuine negative labeled and cleared again in the open batch is still released as a negative. Workspace format 30 adds `annotation_job_asset.began_labeled`, written at approval; older job rows carry no evidence and never block (#1326)
- **A release published with `allow_unreviewed` records the consent.** When consent lifted the open-batch guard, the manifest carries `unreviewed_consent.asset_ids`, every member asset the refusal would have counted, uncapped, and is written as manifest version 14; a release that needed no consent keeps the bytes and hash it would have had. `ReleaseOut`, the CLI and MCP release documents gain `unreviewed_asset_count`, a row cache `verify` cross-checks, and workspace format 29 adds `release.unreviewed_asset_count`. Earlier releases are not rewritten. The docs now state that completing a batch lifting the guard, even over skipped or unreviewed work, is the intended policy (#1326)
- **A clip import can declare its frames one capture group.** `VideoImportService.start(group_label=...)` and `group_label` on `POST /projects/{project_id}/video-imports` write the label on every frame the commit creates, so a grouped split keeps a clip in one fold; the first label an asset received still wins, and a clip with none is cut frame by frame as before. The browser clip screen has no field for it yet. Workspace format 28 adds `video_import.group_label` (#1315)
- **The release docs draw how a cut is made and say what separates a snapshot from a split.** A diagram follows the frozen manifest through the byte-and-label merge, the keyed units and the apportionment to the folds, and the page says a re-ingest into a fresh workspace names a different snapshot but cuts the same folds by content. A manifest written by a newer build is refused as `WorkspaceCorrupt` by every read, and `test_a_manifest_written_by_a_newer_build_is_refused_not_misread` pins it. Near-duplicates, frames of one video and correlated assets with no declared group are still not kept together (#1315)
- **Cancel and retry are now checked in a real spawned worker with MLflow tracking on.** A cancel requested while a worker holds a job ends the row `cancelled` and its run `KILLED`. An idempotent job whose worker died is re-queued by the next start and its second attempt runs in a new worker with its own run; the dead one is failed as `server_restart`, not `worker_lost`, because the sweep settles it (#1173)
- **The installed wheel is now checked end to end on all four surfaces.** The build writes `dist/SHA256SUMS` and CI verifies it before testing the wheel. `tests/packaging` ingests one folder through the SDK, CLI, MCP and REST of the installed wheel and compares the results and a shared refusal code. It also proves REST token auth, import consent and the cancel of a queued job on that wheel. Export consent and cancel of a running job are not covered there, and a relative `PYTHONPATH` still imports a planted `visionset` (#1318)
- **The inference docs add a checkpoint table, the surfaces for suggest, detect and download, and a known limit.** The table lists each curated server model's repository, pinned revision, publisher, declared licence and access. The install and inference pages state that everything outside suggesting, pre-labeling and downloading works without the `local-inference` extra. A download cancelled after it has started is not stopped, and the unmeasured speed claim and two wrong test paths are gone (#1317)
- **The inference docs state what a download needs and what its digest record guarantees.** Downloading weights is the only step that reaches the Hub and fails as `LOCAL_INFERENCE_UNAVAILABLE` offline; the digest record is best-effort, so a ready snapshot may have none and is then checked against the live listing (#1317).
- **The docs say what a refused export leaves behind.** Through `ReleaseService.export` (REST, CLI, MCP, SDK) a failed export removes what it added and restores the destination, so a retry does not meet `EXPORT_DESTINATION_NOT_EMPTY`; only a bare exporter called directly may leave files, and only a killed process leaves a partial directory. `test_refusal_leaves_destination_unchanged.py` pins this for TuSimple and the Ultralytics pose refusal (#1373).
- **The inference docs draw the point-suggest path and state what two pre-label runs do.** The backend inference page
  gains a sequence for a suggestion (server and browser) that writes nothing until accepted; `background-jobs.md` says
  two runs over the same frames label each frame once and that an out-of-memory failure leaves finished frames written,
  both as pinned by `test_prelabel_resource_and_concurrency.py` (#1317).
- **The docs say what is recorded about each browser model's licence and integrity.** `inference.md` gains a table: only
  EfficientSAM-Ti has an admission with a recorded licence and pinned SHA-256 for both graphs; MobileSAM,
  EfficientViT-SAM-L0, SlimSAM-77-uniform and SAM2.1-Hiera-Tiny have none, and the page says so rather than inferring one.
  The "Tested and not tested" table gains the MobileSAM and EfficientViT-SAM-L0 row (#1317).
- **The docs name every browser model and say which are supported.** `inference.md` lists the five registry models:
  EfficientSAM-Ti, MobileSAM and EfficientViT-SAM-L0 have a definition in `browser-inference` and are supported;
  SlimSAM-77-uniform and SAM2.1-Hiera-Tiny are registry entries only and are experimental. The browser-inference
  architecture page no longer says EfficientSAM-Ti is the only model, and `test_browser_registry_parity.py` fails when a
  registry model has no row in the table or its status disagrees with the definitions (#1317).
- **The platform and hashed-lock limits are stated.** Only Linux is exercised in CI, so macOS and Windows are unverified and the plugin launcher refuses Windows; no hashed lock of the dependency closure ships for 1.0.0, an accepted limitation recorded in `security.md` and `support-matrix.md`. The wheel matrix comment in `ci.yml` no longer claims it covers every OS. Part of #1266.
- **A recipe export is bounded before it runs.** An export that runs a pre-processing recipe is refused with
  `EXPORT_BUDGET_EXCEEDED` (409) when it would write more than 100,000 files or an estimated 64 GiB, before anything is
  written, on the SDK, REST, the CLI and MCP alike. A server, the CLI and MCP read `VISIONSET_EXPORT_MAX_FILES` and
  `VISIONSET_EXPORT_MAX_BYTES`; an SDK caller passes an `ExportBudget`. The recipe assessment's counts gain `estimated_bytes`, an estimate from the source blobs' sizes, and report
  the refusal as data. An export that fails after its directory exists now removes, best effort, what it added there. Part of #1248.
- **The inference docs say which models can pre-label.** Batch pre-labeling needs a text-detect model
  (Grounding DINO or a remote `text_detect` endpoint); the SAM families answer points and are refused with
  `UnsupportedPrompt`. `inference.md` no longer lists pre-label for "any local family" (#1317).
- **The 2D annotation docs match what is tested.** `annotations.md` lists every refusal a write can meet and the current
  key table, and records how a negative sample is marked (`PUT /jobs/{job_id}/assets/{asset_id}/progress` with
  `annotated`, since the editor has no control for it) and the limits kept on purpose: no keyboard way to draw or move a
  first shape, instant undoable shape delete and Skip, no asset removal from the annotator, masks and keypoints authored
  through the SDK and API. `releases.md` now lists everything `coco` drops, and the tool-strip tooltips are described as
  they are. Part of #1313.
- **The architecture pages match the delivery surfaces.** The server, MCP, wire, providers and inference pages now state the upload size limits, the MCP destructive-tool environment variable, the `http` driver's host policy and the two parity gates, and link the surfaces page that lists the intended gaps. Part of #1318.
- **The performance page's limits are held against the code, and the baseline was re-run.** A new test reads the
  "Limits the code enforces" table in `performance.md` and fails when a value differs from the constant in the code
  (point and byte caps, viewer budget, sample cache, importer text and document caps, video frame, pixel and
  open-import limits, variants per asset, upload sizes, default job workers), and reads the table, plus the decode
  bound and progress interval stated elsewhere on the page. Other new tests pin
  the video import's frame and pixel ceilings at the exact value, `variants_per_asset` at 0 and 8, the default cache's
  128 MiB bound and two concurrent decodes, and the progress reporter's write and cancel-read throttle. The baseline
  and large-scan benchmarks were re-run on the recorded machine and stayed within 10% of the page, apart from three
  faster rows now noted there. The pre-labeling cancellation row now says it is polled before every asset. Part of #1321.
- **The inference docs say what CI proves and what it does not.** `inference.md` gains a "Tested and not tested" table
  by family, task and runtime, and now covers the empty-cache error, interrupted-download recovery, credential redaction
  in remote error text and pre-label cancel and restart; two sequence diagrams cover pre-label cancellation and
  restart, and a model proposal's path to a release; unmeasured figures in the browser inference pages are labelled
  as one-time measurements. Part of #1317.
- **Inference reliability is covered where it used to be assumed.** New tests check that a remote credential
  appears in no log, stream or error text on a call that succeeds and on each way one fails; that a download that
  dies half-way, and a snapshot cut short, end in a connection that is not ready and one retry from ready; that a
  pre-label run cancelled or failed during a forward pass leaves whole frames only, and that a restart after a crash
  finishes the batch without duplicating or replacing a label a person reviewed; and that labels a model proposed
  reach a release only once judged, still naming the model and revision. Part of #1317.
- **The cross-surface parity suite now covers ingest and dataset import, and every known gap carries its reason.** `tests/surfaces` runs ingest (fresh, duplicate and unreadable files, nothing new, blank batch name, unknown project) through the SDK, REST, the CLI and MCP, and dataset import (lossless, refused, consented for the wrong kind, consented, unknown format) through the SDK, the CLI and MCP. Dataset import on REST is a named gap, and each `NOT_OFFERED` row now states why and is checked against the sentence in the docs that states the limit. `docs/content/surfaces.md` says outright that MCP and the CLI offer no job cancel. Part of #1318.
- **3D scan annotation is covered against the real server.** `frontend/app/cycle/point-cloud-annotation.spec.ts` runs in the
  browser cycle job and checks three things the stubbed `pointCloud.spec.ts` cannot: a cuboid drawn on an uploaded binary PCD
  scan is stored as drawn, with `human` provenance, and is still there after a reload; a cuboid brought in by
  `visionset import kitti`, moved and resized in the editor, keeps `import` provenance with the new geometry; and a cuboid
  drawn on a scan thinned by the points route's default budget is stored in scan coordinates while the full scan the
  route serves is unchanged. The scans are generated in the spec. Part of #1316.
- **CI now scans for known vulnerabilities, licences and secrets, and produces SBOMs (#1333).**
  `.github/workflows/security-scans.yml` runs `pip-audit` over the locked Python set, `pnpm audit
  --prod` over the pnpm workspace, a licence check of both against `security/licences.toml`,
  `gitleaks` over the full history from a checksum-pinned binary, and CycloneDX SBOMs that are
  uploaded as an artifact and attached to a published release. Findings are excused only in
  `security/exceptions.toml`, each with an owner, a reason and an expiry that fails the scan when it
  lapses. The scans are reproducible evidence, not a certification; `docs/content/security.md` lists
  what they do not cover and how to run each one locally.
- **An ingest can declare its run one capture group.** `IngestService.ingest` and `enqueue` take an optional
  `group_label` (`visionset ingest --group-label`, the MCP `ingest` tool's `group_label`, and `group_label` on the body
  of `POST /sources/{source_id}/ingest-jobs`); every asset the run creates, images and scans alike, carries it, so a
  release split with `group_by: "group_label"` keeps a clip, scene or session in one fold. One ingest call is one
  group. The label is normalized as a name is and a blank one, or one holding a control character, is refused with
  `INVALID_NAME` before the job row exists. It is provenance: an asset the project already held keeps the label it
  arrived with, none included, and the CLI `--json`, MCP and SDK results count those as `kept_other_label`. A label
  cannot be edited after ingest yet. `group_label` is now on every asset read model (REST `AssetOut` and its
  subclasses, CLI and MCP listings) and on `IngestJobOut`. Workspace migration 27 appends a nullable
  `ingest_job.group_label`; no manifest version change. Part of #1315.
- **The split report flags a partly labelled grouped cut and a cut with too few units, and counts groups per fold.**
  Two new warning codes: `partial_group_labels` when a grouped recipe finds some assets labelled and some unlabelled
  ones sharing no bytes with a labelled asset (the message counts both; those are cut one by one), and `too_few_units`
  when there are fewer units than folds with a positive fraction, raised once before the `empty_fold`s it causes. An
  `empty_fold` message now says whether its cause is too few units or a fraction too small to round to one. Each fold
  reports `groups`, its distinct group labels (0 without grouping), on REST, CLI (a `GROUPS` column for a grouped
  recipe), MCP and the SDK. The quality report maps them to `SPLIT_TOO_FEW_UNITS` and `SPLIT_PARTIAL_GROUP_LABELS`
  with their own remedies. No manifest version change: the report is computed, never stored. Adversarial kernel and
  service tests cover duplicate chains across three groups, repeated frames, clips under one label, a property check
  over random data, fresh-workspace re-ingest, repeated publishes and an earlier manifest staying byte-identical.
  Part of #1315.
- **Large-scan memory and latency are measured, not assumed.** `scripts/bench_point_clouds.py` generates binary PCD scans of 1M, 5M and the 10,000,000-point cap plus two over-limit headers, and times ingest, probe, thumbnail and viewer samples at the minimum, default and maximum budgets, with each repeat's peak RSS from its own process. At the cap a cold default sample took 1.3 s and peaked at 429 MiB, above the 250 MB the cap's note describes for the decoded coordinates; over-limit headers are refused in about a tenth of a millisecond before any decode. The numbers, host and what they do not cover are in `docs/content/performance.md#large-scans`; `tests/scripts/test_bench_point_clouds.py` guards the harness. Part of #1316.
- **The `kitti` export is read back by a reader built from the KITTI devkit's conventions.**
  `tests/formats/test_kitti_independent_reader.py` parses the exported `velodyne`, `label_2` and `calib` files with
  `struct` alone, imports nothing from `visionset.formats.kitti`, and holds hand-computed camera-frame `location`,
  `h w l` and `rotation_y` for four yaws, the points, and the declared
  placeholders, which the export report's `format_notes` names for `kitti`. Kernel tests pin that a sampling
  budget never changes a stored cuboid or the scan's point count, and that PCD ascii, binary and `binary_compressed`
  and PLY ascii and both byte orders yield the same finite points, unscaled, with the export refusing PLY and
  `binary_compressed` by asset. The support matrix cites them; the point-cloud cuboid status stays Conditional. Part of #1316.
- **A quality report says what is wrong with a dataset, a release or a release for one export target.** `QualityService.assess_dataset` and `assess_release` return a versioned, deterministic report of issues with a code, a `blocking`, `warning` or `info` severity, a remedy, a count and capped evidence ids, each naming the hard guard that enforces it or marked report-only. It reads the publish guards, `verify`, the export compatibility rows and the split report instead of re-implementing them, never flags a reviewed-empty negative sample, and never changes data. Available as `GET /datasets/{id}/quality`, `GET /releases/{id}/quality`, `visionset dataset quality`, `visionset release quality` and the MCP tool `get_quality_report`; there is no browser view yet. Part of #1314.
- **Every code snippet in the README and the documentation pages is now checked against the code.**
  `tests/docs/test_doc_snippets.py` extracts the fenced blocks of `README.md` and the tracked `docs/content` pages
  (`tests/docs/_fences.py`, with `~~~`, longer and indented fences, and an unterminated fence as a failure). Python
  blocks must parse and every `visionset` import must resolve, JSON blocks must parse, and every `visionset ...`
  shell command must name a real subcommand and real options in the CLI tree, without running anything. Blocks that
  are fragments on purpose are listed with a reason, a stale entry fails, and a new fence language forces a
  decision. Part of #1318.
- **REST contract claims from the API and authentication pages are now pinned by tests.**
  `tests/server/test_rest_contract_claims.py` checks that the committed `openapi.json` equals what the application
  generates, that the public surface answers without a token and every other documented operation answers 401, that
  success statuses follow the 201 / 200 / 202 / 204 convention, and that a source outside the project is 404
  `SOURCE_NOT_FOUND` rather than an empty page. Part of #1318.
- **Committed snapshots now pin the public SDK, CLI and MCP surfaces, and a policy page says what may change.**
  `tests/fixtures/public_surface/` holds the SDK service classes, their public signatures, the exception classes
  and error codes; every CLI command with its arguments, options, types, defaults and choices; and every MCP tool
  with its input schema and destructive marking. `tests/surfaces/test_public_surface_snapshots.py` fails on any
  difference and names `scripts/export_public_surface.py` as the way to regenerate. [`compatibility.md`](docs/content/compatibility.md)
  states what is public, what is breaking, the one-release deprecation window and the persistence no-downgrade
  rule. Part of #1318.
- **A table-driven suite now checks that the SDK, REST, the CLI and MCP agree.** `tests/surfaces` runs the same
  input for schema versions, batch creation, annotation writes, release publishing, export (including the lossy
  consent refusal and its `allow_lossy` retry), the export compatibility check and job cancellation on a fresh
  workspace per surface, and asserts equal results, refusal codes and details, and exported file hashes. The
  operations a surface does not offer are pinned by name, so adding one needs a deliberate update. Part of #1318.
- **CI now drives the installed wheel from a directory outside the repository.** `tests/packaging`, which runs in
  the `wheel` job and on Python 3.11 to 3.15, imports the documented SDK entry points under `python -I`, runs the
  `visionset` command, and runs the SDK, ingest, HTTP, CLI and MCP examples against the wheel. It also starts
  `visionset mcp` as a stdio subprocess and checks that stdout carries only JSON-RPC frames, that the delete tools
  appear only with `--allow-destructive` (or `VISIONSET_MCP_ALLOW_DESTRUCTIVE=1` for the module form), and that
  `mcp/` or `visionset/` packages planted in the working directory are not imported (#1308). Part of #1318.
- **The clean-directory checks now cover the `visionset` launcher and the installed server.** A planted `visionset/`
  package with a relative `PYTHONPATH` is pinned as a named limit (`test_launcher_residual_*`, fixed under #1335)
  instead of being skipped, in the wheel suite and in `tests/cli/test_mcp_command.py`, and the wheel's
  `visionset server` test now starts from a directory outside the repository. Part of #1318.

- **0.0.1b1 and 0.0.1b2 workspaces are converted when they are opened.** Such a file is recognized by its
  tables, not by its stamp, which this chain also uses: a `format_version` 12 file with neither
  `asset.ingested_at` nor the `job`, `inference_connection` and `schema_draft` tables. One that fails SQLite's
  quick check or a foreign key is refused with `WORKSPACE_CORRUPT` before anything is converted. Every table and
  column those builds wrote is carried as it is; four nullable columns they never had are added, and the rest of
  the chain runs as for any older workspace. Row counts, ids and blob names are checked afterwards, along with
  foreign keys and the quick check, all in the migration's one transaction. A file whose tables differ from
  what those builds wrote is refused with `WORKSPACE_SCHEMA_MISMATCH`, naming the difference, and is never
  partly converted.
- **A workspace that cannot be upgraded is refused before its pre-migration backup.** `open` first copies the
  database, under a read lock and the store's busy timeout, into a temporary directory outside the workspace
  and runs the migration on the copy, so a refused open writes no `backups/` directory, however often it is
  retried. A temporary directory without room for the copy is refused with `WORKSPACE_DISK_FULL`. A fresh or
  current workspace is not copied.
- **A workspace can be backed up, verified and restored, and is backed up before every migration.** A backup is a
  directory: a consistent snapshot of `visionset.db` taken with SQLite's online backup API (safe beside a running
  server), every blob, the `exports/` tree, and `backup-manifest.json` naming each file's size and SHA-256.
  `uploads/`, `models/`, `.ui-session`, `backups/` and writer temporaries are left out. CLI `workspace backup DEST`,
  `workspace verify [PATH]` and `workspace restore BACKUP DEST`; MCP `backup_workspace`, `verify_workspace` and
  `restore_workspace`; SDK `WorkspaceService.backups()`. No REST route: it is a host-level operation. `verify` re-hashes a backup
  against its manifest, or a workspace's blobs and database, without migrating or writing, and reports damage rather
  than refusing; the CLI exits 1 when anything does not match. `restore` verifies first and writes only into a fresh
  directory, so it never overwrites a workspace, and refuses a backup from a later VisionSet. Opening a workspace
  stamped at an older generation now backs it up into `backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/` first,
  with blobs and exports hard-linked where the file system allows, and refuses to migrate when that backup fails. A
  backup directory is never opened as a workspace.
  Those backups are never deleted automatically. New codes `BACKUP_DESTINATION_REFUSED`, `BACKUP_VERIFICATION_FAILED`
  and `RESTORE_DESTINATION_REFUSED` (#1319).
- **A recovery runbook.** `docs/content/recovery.md` collects the procedures for backing up, verifying and
  restoring a workspace, rolling an upgrade back with its pre-migration backup, a full disk, a refused write, a
  damaged or too-new workspace, work a killed process interrupted, and the temporaries nothing removes (a killed
  backup or restore's hidden `.<name>.tmp-<hex>` directory, upload staging, the upgrade rehearsal's copy). The
  workspace-open and job-recovery sequences are now drawn on their pages (#1319).

### Changed

- **`@visionset/browser-inference` is private, and the release workflows hand over what they checked.** The package is marked `private` and ships only inside the app bundle in the wheel; it is not published to npm. The PyPI workflow uploads the Gemini extension archive it built, with a `SHA256SUMS`, as the workflow artifact the GitHub Release attaches. The npm workflow's `dist-tag` defaults to `auto`: `latest` for a stable version, and for a prerelease only while no stable version is published, otherwise `beta`; `latest` for a prerelease after a stable release is refused. A test holds the published package set to the packages not marked `private` (#1324)
- **A repeated recipe assessment no longer runs the format again.** `ReleaseService.assess_recipe` keeps the dry run's result per open workspace, bounded to 256 entries and about 64 MiB, keyed on the release, the recipe, the format and the target; drivers, the export budget and blob sizes are still judged on every call, so counts stay exact. The REST server shares the cache across requests; MCP and the CLI open a workspace per call and never hit it. `WorkspaceService.recipe_assessments` is a new property on the SDK surface. On 20,000 assets at 8 variants a repeat takes 1.06 to 1.64 s against 18.8 to 19.6 s cold (#1293)
- **The documentation states what 1.0 covers and what it does not, and several stale claims are corrected.** A new
  [`limitations.md`](docs/content/limitations.md) page lists the limits that cut across the support matrix and the only
  possible future work (ROS 2 and MCAP, synchronized multisensor data, LeRobot, RLDS and VLA formats, dataset embeddings, advanced
  3D segmentation), and the README ends with a "VisionSet 1.0 scope and limitations" section that separates proposed
  stable capabilities, limited ones and future work. The README no longer counts MCP tools, and its repository map and
  format list now include `tracking/`, the `kitti` exporter and the import-only `nuscenes`; the Annotate row says the
  browser cannot draw masks or place keypoints. `surfaces.md` drops its "0.0.1" heading and lists the browser's
  project-description edit and read-only settings. `releases.md` no longer says pose and oriented boxes cannot be
  produced. `inference.md` says a declared model family is not a verified model, and its example starts `visionset
  server` instead of a command that does not exist. Every architecture decision now carries a status line, and the
  tracking decision is `accepted`. The frontend architecture pages no longer cite primitive sources and a canonical
  gate that moved to `@robomous/ui-core`. Part of #1325.
- **Publishing a release is refused while an open batch holds unreviewed work.** A batch of the project that is not
  `completed` and has saved work (an edit, confirmation, skip, deletion, track edit or model proposal) on an asset the
  dataset holds now makes `publish` fail with 409 `RELEASE_HAS_UNREVIEWED_WORK`, listing the batches (at most 20, with
  `batch_total`) and assets in `detail`; nothing is written, and the check runs under the write lock so a concurrent
  edit cannot slip in after it. Finish and promote the batch, or consent with `allow_unreviewed` (REST body, MCP
  `publish_release`) or `release publish --allow-unreviewed`. Drafts and untouched batches never block, and consent
  leaves the manifest and its hash unchanged. Track edits (observe, start, unobserve, merge, split, delete) now record
  that the asset was worked. The SDK's `ReleaseService.publish` takes the same `allow_unreviewed` keyword.
- **The CLI walk shows the export preflight before `--allow-lossy`.** The README and `surfaces.md` now say that
  `export --check` exits 1 when consent is needed and that the flag is a decision taken after reading its report, and
  `examples/cli_end_to_end.sh` runs the preflight and asserts that it asks for consent before it passes the flag. Part
  of #1325.

### Fixed

- **A failed or cancelled export no longer removes another export's output.** `ReleaseService.export` now reserves its destination with an advisory lock (`flock`) on the directory from creation until it returns, so a second export into it or into a directory inside or around it - from the SDK, CLI or MCP, in one process or two - is refused as `EXPORT_DESTINATION_REFUSED` before it writes. The emptiness check runs again under the reservation, and a failure removes only what that export wrote. The REST export job already built into its own temp directory and is unchanged. Where a directory cannot be locked (Windows, NFS), the export logs a warning and runs unreserved (#1420).
- **The PyPI publish no longer fails on `dist/SHA256SUMS`.** `build_dist.sh` writes the checksum file beside the wheel and sdist, and the publish action refuses any file there that is not a distribution; the workflow now removes it and fails on any other stray file before the upload, on a dry run too.
- **An annotation write no longer slows down as its job grows.** `AnnotationService.add`, `update` and `delete` loaded every asset's progress and every batch member to check one asset; at 5,000 assets a single-box `add` took 23 ms p50 / 48 ms p95 and now takes 2.4 / 2.6 ms, the same as at 500 (#1344).
- **A remote endpoint that echoes the bearer token it refused no longer puts it in the error.** The endpoint's
  reply is quoted in the stored failure sentence; the credential is now replaced there, before the sentence is
  cut. A credential with whitespace or a control character in it is refused naming only its variable. Part of #1317.
- **A local model whose weights are gone from the cache says so.** SAM and Grounding DINO load from the cache only,
  and a miss surfaced the library's own "check your internet connection" text; it is now the not-set-up error naming
  the connection and its `download_weights` action, with the operating system's reason when it gives one. A
  permission error is not relabelled that way. Part of #1317.
- **An inference endpoint can no longer be aimed at a well-known cloud metadata address, and its credential no
  longer goes over plain `http` to another host.** An `http` connection's endpoint host was unrestricted.
  Unspecified (`0.0.0.0`, `::`) and link-local (`169.254.0.0/16`, `fe80::/10`) addresses and the metadata
  addresses `fd00:ec2::254` and `100.100.100.200` are now refused in every numeric spelling the resolver accepts,
  including IPv4 embedded in IPv6; a percent-encoded host, a zone id and a host that is not an IP literal or an
  ASCII name are refused outright; and a `credential_env` with a plain `http://` endpoint is refused unless the
  host is loopback. These are `INFERENCE_CONNECTION_INVALID` on create and on an edit that moves the endpoint or
  the variable. Before every request, and on every redirect, the stored row is checked again and a name resolving
  to a refused address is refused, as `INFERENCE_ENDPOINT_UNAVAILABLE`. Proxies from the environment are no
  longer used for inference endpoints. Process settings such as `PATH` and every `VISIONSET_`, `MLFLOW_` and
  `AWS_` variable are refused as `credential_env`; any other variable can still be named. Loopback, the private
  ranges and DNS names stay allowed with no setup. Two operator variables adjust it:
  `VISIONSET_INFERENCE_ALLOWED_HOSTS` exempts named hosts and `VISIONSET_INFERENCE_CREDENTIAL_ENVS` limits the
  variables a connection may name, which a shared server should set; a malformed entry refuses rather than
  allows. See [inference.md](docs/content/inference.md#which-hosts-an-endpoint-may-be) (#1331).
- **A model integrity check compares against digests recorded at download, without the network.** A download
  only checked each file's size, and `check-integrity` fetched the expected digests from the hub on every run. A
  completed download now records the per-file digests the hub publishes for that commit under `models/.digests/`,
  once, and the check reads them from there. A snapshot with no usable record is checked against the hub as before;
  downloading again writes the record. Part of #1335.
- **An Open Images box file is capped at 4 GiB, and its class file at 128 MiB.** The reader streamed the CSV
  but kept every box until the import returned, with no cap, so memory grew with the file. Both files are now
  counted as they are read and refused with `IMPORT_SOURCE_UNREADABLE` once they pass the cap (a box CSV larger than 4 GiB is refused; Google's official train file, about 2 GB, is admitted), which also bounds a
  line with no end. Imports under the caps are unchanged. Part of #1335.
- **A server start removes the staging directories a killed upload left.** `uploads/.staging-<hex>` and
  `uploads/.parts-<hex>` were left for good when a request died mid-upload. They are now removed when a server
  starts, beside the blob and export temporaries, once nothing inside has changed for 24 hours. Staged sets under
  `uploads/<digest>/` are still never deleted, as [workspaces.md](docs/content/workspaces.md) decides; that stays in
  the security page's known limits. Part of #1335.
- **The security page states the two path-race limits the audit left open.** A link swapped into a source
  directory between the containment check and the open, and a source that changes while it is read, are listed in
  the known limits with an owner, with why descriptor-based opens are not done. Part of #1335.
- **An oversized upload is refused with 413 `UPLOAD_TOO_LARGE`, chunked or not.** A body sent without a
  `Content-Length` was spooled in full before any cap applied, so only a reverse proxy bounded it. The two
  source-upload routes now count the body as it arrives and refuse it once it passes 16 GiB, leaving nothing under
  `uploads/`. A declared `Content-Length` over the cap, a part over 4 GiB and parts that together pass 16 GiB were
  answered 422 `UNSUPPORTED_MEDIA`; they now answer 413 `UPLOAD_TOO_LARGE` as well (#1332).
- **Navigation links in the browser app now carry the `/app` base.** The project tabs, the Settings sections and the
  links to Models, a project's images and the Projects list were spelled without it, so opening one in a new tab, or
  copying its address, reached the REST API instead of the app.
- **Opening a 0.0.1b1 or 0.0.1b2 workspace upgrades it instead of failing with an internal error.** Their
  `format_version` 12 belongs to the schema numbering 0.0.1b3 replaced, so migration 13 found no
  `inference_connection` table and a raw SQLAlchemy error escaped. See Added for the conversion. A migration
  that finds a table or declared column missing in any other file now raises `WORKSPACE_SCHEMA_MISMATCH`, naming
  the migration and what is missing, and leaves the file unmigrated; any other migration failure is reported as
  what it is.
- **A pre-migration backup blocked by a file named `backups` is refused with a reason.** It raised a raw
  `FileExistsError`; it now raises `BACKUP_DESTINATION_REFUSED`, and the workspace stays unmigrated. A backup or
  restore whose destination has a file where a parent directory belongs is refused the same way.

### Security

- **The plugin bootstrap's install policy and the `visionset mcp` child's isolation are decided (#1334).**
  The bootstrap keeps installing the exact `visionset==<version>` pin without a forced index or
  `--require-hashes`, so a user's mirror, proxy and `pip.conf` keep working; a test pins that argv. The unhashed
  dependency closure stays a documented limit, tracked in #1266. The child keeps `python -P` rather than `-I`,
  which would break `pip install --user` installs.

## Earlier releases

0.0.1b1 through 0.0.1b5 are in [CHANGELOG-0.0.1b5-and-earlier.md](CHANGELOG-0.0.1b5-and-earlier.md), moved there
unchanged so that each file stays under the repository's 200 KiB ceiling on tracked files.

---

## Milestones

Each alpha is a git tag, never published. They are listed because the tree is bisectable across
them and the numbers say what each one cost.

| | | | |
| --- | --- | --- | --- |
| **M1** — the SDK | `v0.0.1-alpha.1` | 2026-07-27 | The kernel: workspaces, projects, schemas, batches, jobs, annotations, datasets, releases, events — hexagonal, framework-free, 13 issues |
| **M2** — ingest | `v0.0.1-alpha.2` | 2026-07-27 | Where assets come from: image and video sources, decomposition, content-addressed storage, thumbnails, 8 issues |
| **M3** — surfaces | `v0.0.1-alpha.3` | 2026-07-29 | The same kernel three ways: a 53-operation REST API with a committed OpenAPI contract, a full CLI, 33 MCP tools, 15 issues |
| **M4** — the annotator | `v0.0.1-alpha.4` | 2026-07-31 | A headless annotation engine and a React renderer over it: command store, geometry, interaction machine, bbox/polygon/tag tools, 14 issues |
| **M5** — the browser client | `v0.0.1-alpha.5` | 2026-07-31 | The product shell: design system, data layer, every screen, and a browser cycle test that drives a real server, 12 issues |
| **M6** — the beta | `v0.0.1-beta.1` | 2026-07-31 | Exporters, the wheel, and the thirty-minute flow as a gate, 11 issues |
| **beta.2** — the correction | `v0.0.1-beta.2` | 2026-07-31 | Five defects a manual pass over the wheel found, each with the guard that would have caught it, 6 issues |

[Unreleased]: https://github.com/Robomous/VisionSet/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Robomous/VisionSet/releases/tag/v0.2.0
[0.1.0]: https://github.com/Robomous/VisionSet/releases/tag/v0.1.0
[0.0.1b6]: https://github.com/Robomous/VisionSet/releases/tag/v0.0.1-beta.6
