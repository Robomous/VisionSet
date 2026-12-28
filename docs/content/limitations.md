# Limitations and possible future work

What VisionSet does not do, does only in part, or has not been checked on. The page to read first
is the [support matrix](support-matrix.md): it rates each labeling task, surface and platform and
names the evidence behind each rating, and it is the single list of what is supported. This page
collects the limits that cut across those rows, so that an absence reads as a stated boundary
and not as an omission.

The ratings in the support matrix were ratified by the maintainer on 2026-12-01, and anything
here that restates one carries the same status. Nothing on this page is a promise.

## Scope

- **One local workspace per server.** A workspace is a SQLite database and a directory of media. A
  valid token or browser session is the whole workspace, and multi-tenant hosting is not
  supported. See [security](security.md#authentication-bind-address-and-cors) and
  [workspaces](workspaces.md).
- **Two servers on one workspace are unsupported.** See [workspaces](workspaces.md).
- **VisionSet prepares data for training; it does not train.** A training target names the tasks
  a trainer knows and the layout it reads. That is a vocabulary, not a capability: an export
  carries only the geometries its format writes. VisionSet makes no claim about the accuracy of a
  model trained on an export, and it does not control robots or other hardware.

## Surfaces

The browser, REST, the CLI and MCP differ on purpose where a step is meaningless on one of them:
server-side video ingest needs FFmpeg 6.1 or newer installed, there is no dataset import over REST or in the browser, and
the CLI has no point-click suggestion or class detection. The list, with the reason and the route around each, is in
[surfaces](surfaces.md#intended-limits). The browser's quality report lists findings but no
evidence ids and no `target` report.
Image-quality signals (blur, exposure, resolution) are reported per image on every surface but the
browser, whose Analytics view shows them, like the embedding scores below, only as histograms. A 16-bit greyscale PNG is
not measured and is counted as an unsupported bit depth; see
[image signals](quality.md#bit-depth-and-colour). Measuring images once and keeping the result is
not in the browser either.
Embedding outliers are scored on every surface but the browser, over at most 500 stored vectors
per call, by brute force; above that nothing is judged, and every flag is a signal, never a
defect. They were evaluated on synthetic data only; see
[embedding outliers](quality.md#embedding-outliers).
Embedding uniqueness and representativeness are scored on the same surfaces and bounds, with
uncalibrated defaults, a seed-dependent clustering and no grouping by split or sequence; see
[embedding uniqueness and representativeness](quality.md#embedding-uniqueness-and-representativeness).
The embedding projection is PCA only (no nonlinear method such as UMAP, pending a dependency
decision), samples above 500 vectors, covers the dataset as it stands and never a release, and is a
picture whose 2D distances are never a similarity. The browser draws it with the default parameters
only, and cannot create the vectors it needs; see
[embedding projection](quality.md#embedding-projection).
The diverse-subset preview shares those bounds, recommends and never applies, and offers class
constraints on region vectors only, with no split or sequence constraint; see
[embedding subsets](quality.md#embedding-subsets).
Suspect annotations are weighed from predictions the caller passes in and from duplicate labels;
nothing stores predictions, no model runs to produce them, no finding reads the stored dataset
embeddings, so none is embedding-based, and only boxes are measured; see
[suspect annotations](quality.md#suspect-annotations). Their scores weigh a model's uncalibrated
confidence, and their ranking quality is
[measured on a synthetic fixture](quality.md#measured-on-a-synthetic-fixture) only, never on a
real detector.
Missing-annotation suggestions come from predictions the caller passes in, only boxes are measured,
nothing is offered over REST or in the browser, and nothing is ever written; their precision and
recall are [measured on held-out omissions](quality.md#measured-on-held-out-omissions) of a
synthetic fixture only.
Review queues rank only the candidates the caller passes in, take at most 20 entries from each
suspect or missing report, have no browser view, and write nothing; their
precision, coverage and simulated correction effort are
[measured on a synthetic review pool](quality.md#measured-on-a-synthetic-review-pool) only.
Similarity search, text search and the near-duplicate report are on the SDK, REST, the CLI and MCP
and have no browser screen. The browser saves curation views of an Analytics selection only, and
opens, runs, freezes, reviews and deletes any. The near-duplicate report compares at most 1,000
stored vectors; see [similarity search](quality.md#similarity-search),
[near-duplicate limits](quality.md#near-duplicate-limits) and [curation views](curation.md).
Which sequence and curation capabilities each surface carries, and which are experimental or
unavailable, is the [support tiers](surfaces.md#support-tiers) table.
Dataset analytics read the whole dataset or release on every call, decode at most 1,000 images that
have no [kept measurement](quality.md#keeping-measurements), and compare at most 500 embedding
vectors per query. Points selected on the embedding map of the
browser's Analytics view cannot be sent to
[correction](batches.md#correcting-an-analytics-selection); see the
[analytics bounds](surfaces.md#analytics-bounds).
Near-duplicate analytics can go past those 500 vectors. Once
[a scope's vectors are compared](analytics.md#comparing-a-large-scopes-vectors), `diversity` and
`split_leakage` answer over up to 10,000, exactly; there is no approximate index. That does not change
two other limits: the near-duplicate report and the standalone
[split-leakage report](quality.md#split-leakage-limits) still compare at most 1,000 vectors, and
embedding scores at most 500. The browser neither starts a comparison nor asks for near-duplicate
leakage.
The [object geometry](analytics.md#object-geometry) metric measures labels by their enclosing box and
returns at most 200 percentile rows; the browser shows neither those rows nor its thresholds'
controls.

## Labels

- **A pose is edited joint by joint, and only against a named skeleton.** A class with no named
  keypoints cannot be placed on in the browser, and a stored pose whose point count is not its
  class's is shown locked and kept as stored. There is no whole-person move or mirror, and no left/right
  mapping. A YOLO pose export writes only x, y and visibility per joint, so joint names, skeleton,
  provenance and confidence are lost. Pose labels can be proposed only one asset at a time, by a
  detector and pose model pair; pre-labeling and point suggestion offer no pose model. See
  [annotator](ui/annotator.md).
- **Precision editing is deliberately narrow.** Merge joins two polygons only along shared edges:
  overlapping polygons are refused rather than unioned, and a result that would be disjoint or
  enclose a hole is refused, because a polygon holds neither — paint such a region as a mask. A
  dragged or nudged polygon vertex is not checked for self-intersection (simplify and split are).
  Snapping applies to dragged polygon vertices only; boxes and rotated boxes do not snap. See
  [annotator](ui/annotator.md).
- **3D labels on calibrated images are drawn read-only.** They are created through REST, MCP or
  the SDK, and no format reads or writes them.
- **3D paths on point-cloud scans are a generic path, not a lane task.** No format reads or writes
  them; `kitti` reports one dropped.
- **Panoptic segmentation is rated conditional.** Every category is a thing, there is no
  `iscrowd`, and no panoptic reader has been run against the output.
- **A recipe over `coco-panoptic` may only flip, quarter-turn and change brightness and
  contrast.** Its masks and polygons are judged as the panoptic segments it writes them as, a
  gated label kind that every other operation refuses, a resize included, before anything is
  written. A crop, an arbitrary turn or
  a move would have to say which segment owns each resampled pixel, and none is judged to. A mask
  moves pixel for pixel. A polygon is rasterized after the move, and a pixel centre exactly on its
  edge is lit only where that edge is the polygon's left or top side, so a flip can move the tie
  to the other side: only such pixels differ, no segment empties, and two polygons sharing the
  edge still split it. A mask holding that pixel then overlaps, and the export refuses.
- **A depth map is measured or estimated by one model, never drawn.** An image asset carries
  one metric z-depth map, and attaching another replaces it; more than one layer per asset is not
  supported. One depth model is admitted, TIPSv2 B/14 DPT: trained indoors on NYU Depth V2, it
  answers within 0.001 to 10 m whatever the scene, so an outdoor picture's map is wrong; it
  assumes the Kinect's field of view, so a camera with another focal length is mis-scaled; its
  answer is resampled bilinearly from 256 by 256 to the picture, which blends distances across an
  edge (reported as `model_resampled`). Its map is recorded `estimated`, not a measurement, and a
  release published with `exclude_estimated_depth` leaves it out. Estimating replaces an earlier
  estimate, but over a measured or imported map it is refused unless the caller acknowledges the
  replacement. `measured` is the supplier's declaration, not something the build checks, and a map
  stored before origins were recorded is `imported` unless its source names a model and revision.
  It runs on the server through REST, the CLI
  and MCP, never as a pre-label. The browser views a map, on a linear ramp over the full range of its valid
  pixels (no percentile or logarithmic mapping), and removes it, but has no tool to draw, edit,
  attach or estimate one: a map arrives through REST, the CLI, MCP, the SDK or an import. A recipe preview
  shows no depth map, and one trainer target lists `depth`, `yolo26-depth`. Depth maps are handled in pure Python,
  without an array library, so attaching, converting, resampling and exporting a large map is slow,
  and no timing is claimed. See [the
  decision](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md).
- **OCR labeling is supported; recognition models and trainers are not.** [The
  decision](architecture/decisions/a-transcription-is-an-attribute-of-a-text-region.md) makes a
  transcription a string attribute of a `bbox`, `obb` or `polygon` region, which a class designates
  and the editor can enter. Only `icdar2015` exchanges it as a text region, in whole pixels and without reading
  order; `coco` and `cvat-images` keep the string and its legibility as ordinary attributes but not the
  class's text designation, and every other format asks consent before dropping it. `text_recognize` is a defined
  task, but no recognition checkpoint is admitted, so no model offers a transcription; no trainer
  target lists a recognition task; and the ICDAR evaluation scripts have not been run on an
  export. A legibility attribute must be a boolean. The schema editor cannot designate or remove a
  designation: both go through a schema file over REST, the CLI, MCP or the SDK.
- **`coarse_dropout` judges boxes, rotated boxes and keypoints only.** A polygon, a mask, a lane, a
  tag or a 3D label is refused rather than kept over a hole, and a kept box carries no mark of which
  part is hidden. No colour-defined class is detected: the colour ops are declared `recolors` and
  left to the person choosing them. See [pre-processing](preprocessing.md#hiding-what-survives-the-holes).
- **No histogram equalization, CLAHE or diagonal motion blur.** `autocontrast` and an axis-aligned
  `motion_blur` are what the built-in Pillow driver offers.
- **A lane the map cuts is dropped, and only `object_safe_crop` keeps an object.** `random_crop`
  and `random_resized_crop` draw their window without reading labels, so their variant can keep no
  object; `object_safe_crop` holds one object's bounding box whole, but only as of its own step - a
  later cut, turn or hole can still take it, counted - and it must run before any step that moves
  a label. A move, a zoom, a shear, a crop or a perspective warp drops a lane or a keypoint set it carries partly off
  the picture rather than clipping it, and the crops refuse an image-level tag. See
  [pre-processing](preprocessing.md#choosing-the-window-from-the-labels).
- **`mosaic` is boxes only, over a train fold of at least four images.** It composes a 2x2 tiling of
  the base and three other train images of the release, for axis-aligned boxes and the
  `ultralytics`, `coco` and `voc` formats; a polygon, mask, rotated box, keypoint set, lane or tag, any
  other format and a release whose train fold holds frames of a sequence are refused. A box under
  `min_visible` of its area on its tile is discarded, and the recipe needs `allow_lossy`. It must be
  the first augmentation, takes no `balance`, has no preview of a variant, and picks donors only from
  the same release's train fold. MixUp, CutMix and Copy-Paste (#1251) are not implemented: their
  design gate approved box CutMix as a design only and deferred the rest; see [the decision](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-mixup-cutmix-and-copy-paste). See
  [pre-processing](preprocessing.md#composing-four-images-what-survives-the-tiles).
- **A mirror does not swap left and right keypoints.** A keypoint spec declares names and a
  skeleton, never left/right pairs, so under a pose target `hflip` and `vflip` are refused over
  keypoints, and without one they mirror the coordinates only.
- **Balancing copies whole images, and cannot create a class from nothing.** A variant copies
  every label on its image, so a class sharing images with a rare class rises with it, and a class
  with no label on the train fold stays at 0 whatever its target. The plan counts labels before any
  loss a lossy step causes, not after, and no per-instance resampling or copy-paste exists. See
  [balancing](preprocessing.md#balancing-classes).
- **Presets are starting points, not tuned pipelines.** Their bounds are conservative defaults, no
  preset holds a colour op or a crop, and none has been measured against a trained model.

## Fidelity of import and export

- **Import-only is not round trip.** `nuscenes` is import-only. `kitti` is written and read, but
  evidence against real KITTI and nuScenes data is opt-in and does not run in CI, so full
  fidelity to either dataset is not claimed. See [import](import.md#formats).
- **Lane formats.** The `tusimple` writer resamples lanes onto fixed rows. The `openlane-2d` writer
  follows upstream OpenLane's layout but writes no `xyz` and a `null` camera calibration, and an
  image sequence with no recorded timing is written as single frames, so its lane tracks are lost
  and the export report names `tracks` and `sequences`. OpenLane's visibility flag is binary: an
  `unlabeled` vertex, and every point of a lane recording no visibility, is written as visible, the
  first reported as `unjudged_vertices` and the second in the report's notes. No lane dataset's own tool (TuSimple, CULane,
  CurveLanes, BDD100K, OpenLane) has read an export.
- **Video tracking carries 2D boxes in `mot`.** Mask tracking (MOTS) is not supported, and no
  CLEAR-MOT or IDF1 figure is claimed for an export.
- **Automatic tracking is detection association only.** The `mask_propagation` tracking mode is
  refused with `TRACKING_MODE_UNSUPPORTED`; carrying a reviewed box or mask through frames is
  [keyframe propagation](annotations.md#propagating-from-keyframes), a separate operation. Point-cloud
  sequences are refused with `UNSUPPORTED_MEDIA`. Proposals are previewed on the timeline, not drawn on the canvas, and a stored observation shows
  no confidence of its own (its annotation carries one). Track writes in the editor are server
  writes outside the annotation undo stack. Tracking availability follows the page's per-frame
  viewing rule because the wire declares no tracking capability. Real-model evidence is D-FINE
  on CPU and CUDA, run on demand and never in CI.
- **Depth maps read and write z-depth in metres only.** `depth-tiff` and `yolo-depth` are exact;
  `kitti-depth` quantises to within 1/512 m, writes a distance its 16-bit counts cannot hold as no
  measurement, and asks consent. An import refuses a map measured along the ray, because an asset
  the import creates has no calibration to convert it with; attach such a map to a calibrated asset
  instead. The `depth-tiff` and `kitti-depth` readers are test-local, and no KITTI tool has read an
  export. `yolo-depth` is the one trainer layout: Ultralytics loads it and trains its YOLO26 depth
  model one epoch on it in CI, a smoke and not a quality claim. That trainer counts a distance of
  0.001 m or less as no measurement, and its validator scores only distances under 100 m unless
  the `data.yaml` sets `max_depth`, which the export does not write. `yolo-depth` has no importer.
  See [releases](releases.md#the-depth-formats).
- **Every export format that loses something says so before it writes.** Run
  `visionset export --check`, or call `check_export`, to read what would be dropped or degraded.
  Writing then needs a deliberate `--allow-lossy` or `allow_lossy`. See
  [releases](releases.md#exporting).
- **A format is not an independent check.** A round trip through VisionSet's own importer shows
  that the two halves agree. The [verification matrix](architecture/backend/formats.md#verification-matrix)
  records which formats a third-party reader has loaded.

## Models

- **A declared family is not a verified model.** See [inference](inference.md#what-a-connection-can-be-asked-for).
  CI runs the adapters without downloading weights.
- **Weights do not travel with a workspace.** They live in the user's Hugging Face cache; a backup,
  restore or copy carries each connection's pinned model and revision, and the connection is set up
  again on the machine it lands on - offline only where that machine's cache already holds the
  complete snapshot. See [fetching weights](inference.md#fetching-weights).
- **Local inference runs in CI only on CPU, with stand-in models and no real forward pass.**
  `cuda` and `mps` are unverified: device choice and refusal are tested against a stub. A device
  the machine lacks is refused as `INFERENCE_DEVICE_UNAVAILABLE`; there is no CPU fallback.
- **The local runtime exists only where PyTorch publishes a supported one.** It installs by default
  on CPython on Linux x86_64 and aarch64, Windows AMD64 and macOS arm64. macOS Intel, Windows ARM64
  and PyPy get the base product and a typed refusal. The Intel-Mac
  runtime (torch 2.2.2) is refused for its known advisories, not for want of a wheel. The Linux
  x86_64 install is about 3 GB to download. On Windows PyPI's torch is CPU-only; CUDA there takes
  the [documented two-step install](install.md#cuda-on-windows), resolution-checked only. Per-platform
  evidence is in [local inference by platform](support-matrix.md#local-inference-by-platform).
- **`pip install visionset` fails on platforms that match the runtime markers but have no torch
  wheel.** These are musl-based Linux (Alpine) on x86_64 and aarch64, Linux with glibc older than
  2.28, and 32-bit Python on 64-bit Windows: a marker cannot name them, so the resolver asks for
  a torch that does not exist and the install stops, with no base product installed. With
  uv, an override that removes the runtime packages gives the base product and the typed refusal
  ([install](install.md#running-a-model-on-this-machine)); `pip` has no equivalent, so these platforms are unsupported for
  `pip`. Nothing was run on any of them.
- **Browser inference runs one model**, in Chromium, and uses WebGPU only where the browser offers
  it. CI runs its runtime on a generated graph; the real EfficientSAM-Ti specs skip unless the
  git-ignored model artifacts are built locally.
- **No CI job runs real model weights or a real hosted endpoint.** The full matrix is in
  [inference](inference-model-reference.md#tested-and-not-tested). One checkpoint of each local family and the
  EfficientSAM-Ti browser graphs are run for real on demand, on CPU and two CUDA GPUs in fp32; all
  four RF-DETR checkpoints ran in fp32 on both GPUs and in fp16 on one, nano and large also on
  CPU; see
  [Real inference, on demand](inference-model-reference.md#real-inference-on-demand). Grounding DINO has been run
  on only one photograph, RF-DETR on five and D-FINE on three, so no detector's quality is
  measured. The four D-FINE checkpoints ran in fp32 on CPU and both GPUs on 2026-12-06; D-FINE
  in fp16 is not verified, and D-FINE does not run in the browser. The six
  RF-DETR-Seg checkpoints ran on real weights on demand on 2026-12-04, in fp32 on CPU and both
  GPUs and nano in fp16 on one, on five photographs; their masks matched the library's own
  post-processing pixel for pixel, but no CI job runs real weights and mask quality against an
  answer key is unmeasured.
- **SigLIP 2 zero-shot classification is measured for consistency, not for quality.** It ran on
  real weights on 2026-12-05, on six photographs, on CPU and two CUDA GPUs. Its scores are
  uncalibrated sigmoid similarity scores, not probabilities, and right answers ranged from 0.002 to
  0.96. A run that only classifies and names no `minimum_confidence` applies a floor of `0.001`,
  not the detector default of `0.35`; a run that also finds regions keeps `0.35`. Recall is
  unmeasured: a person scored 0.0001 and a refrigerator stayed untagged at the floor. The
  browser's auto-label dialog leaves the floor empty for a classification model, so that floor
  applies unless a value is typed.
  SigLIP 1 and fine-tuned classification heads share the family `siglip` and are refused at load.
  Only `google/siglip2-base-patch16-224` is admitted. Two classes whose names read as the same
  prompt word (`traffic_light` and `traffic light`) cannot be told apart by a zero-shot
  classifier, so a SigLIP 2 run leaves every class of such a group untagged and the plan lists each
  as `name_collision`, naming the others; rename them apart to tag them. The model's tokenizer is
  Gemma's (`tokenizer_config.json` declares `GemmaTokenizer`), but the checkpoint's recorded licence
  is `apache-2.0` and neither its card nor its files mention the Gemma terms of use, so admission
  rests on that recorded licence; it is the publisher's statement, not a legal review of the
  tokenizer.
- **No model proposes oriented boxes.** No oriented-box detection checkpoint is admitted, so the
  model list offers none and an oriented box is drawn by hand; the oriented-box tool, the correction panel and the `dota` and `yolo-obb`
  formats are unaffected. Every reviewed candidate fails on unstated or unpinned weights licences,
  pickle or custom-operator artifacts, or DOTA and DIOR-R terms; see
  [the oriented-box candidates](architecture/backend/model-admission.md#oriented-box-detection-candidates).
- **No model proposes lanes.** No 2D lane detection checkpoint is admitted, so the model list
  offers none and a lane is drawn by hand; the lane editor and the five lane exporters are
  unaffected. Every reviewed candidate fails on training-data terms (CULane is non-commercial) or on
  unpinned, unlicensed or unrecorded weights; see
  [model admission](architecture/backend/model-admission.md#lane-detection-candidates).
- **UperNet ConvNeXt semantic segmentation is measured for agreement, not for quality.** The tiny
  and base checkpoints ran on real weights on demand on 2026-12-06, in fp32 on CPU and two CUDA
  GPUs; their label maps matched the library's own post-processing on every pixel of three
  photographs. Mean IoU against an answer key is unmeasured. The model knows the 150 ADE20K
  categories and nothing else; a class whose name matches none of them gets no mask, and a run
  where no class matches is refused. Every pixel
  goes to at most one class, pixels the model gives to an unasked category stay unlabeled, and
  there is no ignore label: the `segmentation-png` export writes unlabeled pixels as background
  `0`. The editor keeps corrected masks exclusive only while its "One mask per pixel" setting is on,
  so an overlap drawn with it off is resolved on export by the lower class id. ONNX export was tried and works for a fixed input size; UperNet
  has no ONNX runtime path.
- **A confidence floor is a cut on an uncalibrated score, and calibration is not available.** A
  pre-label run's or a proposal's `minimum_confidence`, and the per-class
  `class_minimum_confidence` floors that replace it for named classes, compare a model's raw
  score, which is not a probability and is not comparable across models, families or classes.
  Nothing here measures how often a label above a floor is right, so a floor is chosen by looking
  at what it admits, and nothing is accepted because it cleared one: a pre-label lands
  `pre_labeled` for a person and a proposal is stored only when accepted. A floor is set per
  request and per schema class: on one model, or on a pipeline's detector, whose own floor is a
  stage parameter. No floor is stored per model or per connection, and a segmenter's floor is
  never per class.
- **OWLv2 and OWL-ViT are measured on a handful of photographs, not for quality.** Both ran on real
  weights on 2026-12-05, on three COCO and scikit-image photographs, on CPU and two CUDA GPUs.
  Their sigmoid scores run lower than Grounding DINO's - OWL-ViT's right answers scored 0.16 to
  0.64 and a cup below 0.1 - so the default floor of `0.35` drops many of their boxes; pass a
  lower `minimum_confidence`, such as `0.2`. A class name longer than 16 text tokens is refused,
  not shortened. Image-guided (one-shot) detection is not offered. Only
  `google/owlv2-base-patch16-ensemble` and `google/owlvit-base-patch32` are admitted;
  `google/owlvit-large-patch14` publishes only `pytorch_model.bin` and is refused by
  safetensors-only loading.
- **Detect and outline (detector plus SAM) is a proposal, one asset at a time, and polygon-only.**
  Pre-labeling a job, batch or project still asks one model, so it does not offer the pipeline.
  The pipeline answers `polygon` and refuses `bbox` or a mask class rather than converting, and
  claims no semantic or panoptic output. Oriented-box inference is not offered: no evaluated
  checkpoint was admitted, while drawing and editing oriented boxes by hand is unaffected.
- **A written-out pipeline is one of the two shapes above.** A pipeline specification may name
  a detector then a segmenter, or a detector then a pose estimator, with pinned revisions and
  confidence floors; any other composition is refused with `PIPELINE_STAGE_UNSUPPORTED` before a
  model loads. A pipeline is not stored or named in the workspace, and its id is not recorded on a
  label: the label's stages already name every model that shaped it. The browser does not offer
  written-out pipelines.
- **A model label brought back by an undo or redo after a page reload keeps its model record only
  when the editor can name the connection.** The stored record holds models, not connection ids,
  and a write requires a claim on a live connection. The editor claims it when exactly one
  configured connection runs each recorded model and revision (each stage, for detect and
  outline). With two connections on one model, or none, the label is re-created without its
  record and the editor warns (`warnUnclaimed`).
- **RTMPose body keypoints run only behind a detector, and only as a proposal.** One checkpoint is
  curated: RTMPose-m, COCO, 256 x 192, as this project's ONNX conversion. It answers COCO's 17
  joints and nothing else, so a `keypoints` class with another skeleton or another joint order is
  left out (`incompatible_skeleton`), and a schema with none that matches is refused. Pre-labeling
  does not offer the pose pipeline: a pre-label run or plan naming a pose model alone is refused
  with `UNSUPPORTED_PROMPT`, pointing at the detector and pose model pair. In the browser the pair
  is asked only from the editor's model proposals, on the server; there is no click-to-pose
  suggestion and no pose model runs in the browser.
  Per-joint scores are not stored and do not decide visibility. A joint RTMPose places outside the
  picture is moved onto the nearest edge and marked unlabelled, so COCO and YOLO pose export it as
  `0 0 0` and leave it out of the derived box. Every joint inside the picture is a labelled,
  visible point: RTMPose places all 17 joints even when it cannot see them, so an occluded joint
  inside the frame is proposed, and exported, as visible until the reviewer marks it occluded or
  unlabelled.
  Flip-test averaging is not applied, so accuracy can sit slightly
  below mmpose's published figures, which use it. Pose quality is not measured against an answer
  key. RTMPose needs the opt-in `onnx` extra (or `onnxruntime-gpu` for CUDA, never both), and it
  also needs the torch runtime, because every `local` connection checks it first. The CUDA path ran
  on one GPU against the CPU (largest coordinate difference about 5e-4 of the SimCC output). The
  conversion is pinned by digest and fetched from `models.robomous.ai`, not from Hugging Face. Its
  backbone was pre-trained on AI Challenger as well as COCO. AI Challenger is understood to be
  released for non-commercial research only, but its terms could not be read because the site that
  published them no longer serves them. That is recorded as a lineage caveat beside the verdict,
  not as a block. A photograph whose EXIF orientation turns or mirrors it is refused by the pose
  pipeline with `UNSUPPORTED_MEDIA`, whatever the detector: the RF-DETR, D-FINE and Grounding DINO
  detectors read the stored pixels without applying that orientation while RTMPose applies it, so
  their boxes and the joints would not line up. Such a picture has to be saved with the turn
  applied to its pixels and re-ingested before it can be posed.

## Platforms

CI runs on Linux and drives Chromium. macOS, Windows, Linux arm64, Firefox and Safari are unverified for the base product, and for the default-installed inference runtime: no installation was observed, and this is not a support claim. The agent plugin launcher is a separate, known limitation on Windows: it refuses to run there. Python
3.11 to 3.15 are in the package classifiers, and 3.15 is built and installed by the wheel job
only. See [platforms and runtimes](support-matrix.md#platforms-and-runtimes).

## Possible future work

Outside the current scope, and not committed to any release:

- ROS 2 and MCAP
- synchronized multisensor data
- LeRobot, RLDS and VLA formats
- advanced 3D segmentation

Each is absent today. Listing one here says only that it is not supported.

### Approved future work

A maintainer approved these on 2026-12-01 as deferred past 0.1.0, and they are public future work.
Each is absent today, and approval sets no date or release.

- MixUp, CutMix and Copy-Paste augmentation (#1251): none is implemented. The design gate approved box
  CutMix and box-local photometric transforms as designs awaiting their own issues, and deferred
  MixUp, Copy-Paste and CutMix beyond boxes, because no format VisionSet writes holds a soft label
  and no label records its visible extent; see [the decision](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-mixup-cutmix-and-copy-paste)
- Advanced geometric augmentation packs (#1252)
- Plugin directory submissions (#1269): the listing materials and the provider routes are
  prepared and recorded in [Agent plugins](../../agent-plugins/README.md#directory-submissions),
  but nothing has been submitted and no listing exists
