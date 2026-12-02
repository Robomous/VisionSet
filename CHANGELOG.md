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

[Unreleased]: https://github.com/Robomous/VisionSet/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Robomous/VisionSet/releases/tag/v0.1.0
[0.0.1b6]: https://github.com/Robomous/VisionSet/releases/tag/v0.0.1-beta.6
