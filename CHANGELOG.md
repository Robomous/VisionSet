# Changelog

All notable changes to VisionSet. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are
[PEP 440](https://peps.python.org/pep-0440/) for the Python distribution and the equivalent npm
semver for the frontend packages, both derived from the repository-root `VERSION`.

Six internal milestones (M1–M6) got here. The first five ended in a **git tag only** —
`v0.0.1-alpha.1` … `v0.0.1-alpha.5`, with `VERSION` sitting at `0.0.1.dev0` throughout, because
nothing was being distributed. This is the first version that is.

## [Unreleased]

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
- **The `kitti` export is now read back by a reader written from the KITTI devkit's published conventions.**
  `tests/formats/test_kitti_independent_reader.py` parses the exported `velodyne`, `label_2` and `calib` files with
  `struct` alone, imports nothing from `visionset.formats.kitti`, and holds hand-computed camera-frame `location`,
  `h w l` and `rotation_y` for a yaw of 0, pi/2, a negative yaw and a wrapping yaw, the points, and the declared
  placeholders (identity projections, zero 2D box, truncation 0, occlusion 3). Two kernel tests pin that a sampling
  budget never changes a stored cuboid or the scan's point count, and that PCD ascii, binary and `binary_compressed`
  and PLY ascii and both byte orders yield the same finite points with coordinates passed through unscaled (metres is the documented assumption), with the export refusing PLY and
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

## [0.0.1b5] — 2026-11-29

### Security

- **A session cookie no longer authorizes a cross-origin request that changes anything.** `SameSite` ignores the
  port, so a page on another localhost port could carry the cookie on a simple request. An unsafe method
  authenticated only by the cookie is now refused with `403` when `Sec-Fetch-Site` says it is cross-origin or,
  without that header, when `Origin` differs from the request's scheme (first `X-Forwarded-Proto` value) and
  `Host`. The development Compose proxy now forwards the port in `Host`. Bearer tokens are unaffected.
- **An inference endpoint's redirect can no longer carry the bearer to another origin.**
- **Annotation files, decompressed TFRecord gzip and uploads are capped.** Readers stop at a cap instead of
  reading whole (128 MiB for text files, 512 MiB for most JSON and XML documents, 256 MiB for Create ML);
  gzip TFRecords are limited to 4 GiB per file and 16 GiB per importer; an upload declaring over 16 GiB is
  refused with `422` before it is parsed. See [the threat model](docs/content/security.md#untrusted-imports-and-media).
- **A cleartext `http://` MLflow URI to a non-local host is refused when a tracking credential is set.** Loopback,
  `localhost`, `*.localhost`, `host.docker.internal` and single-label names stay allowed.
- **Behavior change: directory ingest skips a symbolic link that resolves outside the directory,** so a folder of
  such links ingests nothing; links inside the directory still work.
- **Binding to a non-loopback address warns.** A threat model and `SECURITY.md` document the boundaries.

### Added

- **Tracking and lane exports now have a reader that is not VisionSet's own.** The `format smoke` job loads a `mot` export with `motmetrics` (a new `mot` dependency group; it loads but cannot score, as 1.4.0 needs NumPy 1). The five 2D lane exporters (`tusimple`, `culane`, `curvelanes`, `bdd100k-lane`, `openlane-2d`) are read back by test-local readers of the published layouts, with a re-implementation of TuSimple's accuracy formula; they are not third-party tools. The `openlane-2d` reader records that its `uv` is `[u, v]` points where upstream OpenLane uses `[[u...], [v...]]`. No status changed (#1322).
- **CI now trains on the exports it used to only load.** A new `format smoke` test runs one CPU epoch of `ultralytics` at a tiny image size, from yaml-built models with no pretrained weights and no network, on detect, segment, pose, `yolo-obb` and `classification-dir` exports, and asserts finite training and validation losses and the exported class map. The verification matrix records it as the reader `ultralytics trainer`, apart from the `ultralytics` loader; it is a smoke test, not a quality claim.
- **A release's split report says what the cut came to.** `ReleaseService.split_report` (REST `GET
  /releases/{id}/split-report`, CLI `release split-report TAG`, MCP `get_split_report`) answers, per fold, the assets,
  the units the fractions were applied to, the annotations per class name, and the requested and actual share of
  assets, with `warnings` of stable codes and messages: `empty_fold`, `no_group_labels`, `labels_bridged`,
  `duplicates_merged` and `class_missing_from_fold`. The set of codes is open. A warning never refuses a publish;
  `release publish --split` prints them on stderr (not under `--json`). Near-duplicates and ungrouped correlated assets are not detected,
  so a clean report is not a guarantee of no leakage (#1315).
- **A dataset-scale benchmark, its recorded baseline and thresholds.** `scripts/bench_baseline.py` generates image
  collections, a MOTChallenge sequence and a point-cloud scan set at run time and drives ingest, import, curation,
  browsing, publish, verify and split, recipe assessment, export and recovery from a killed ingest worker through the
  SDK services. Each scenario runs in its own process and the report records wall time, peak RSS, peak extra disk,
  the hardware and the commit. `docs/content/performance.md` records the baseline up to 5,000 images, a 3,000-frame
  sequence and 60 scans of 120,000 points, ceilings at 3x the measurements, what was not tested, and five findings:
  a class-filtered trunk page takes 2 s at 5,000 assets, page and annotation-write latency grow with the trunk and
  the job, a repeated recipe assessment costs as much as the first, and an unbudgeted recipe export peaks at 4.1 GiB (the last two
  are tracked in #1293 and #1248). The `quick` profile runs in the default suite
  (`tests/scripts/test_bench_baseline.py`), and `--compare` flags a scenario that takes more than 3x an earlier run.
- **A proposed release acceptance matrix rates each task, surface and platform.** `docs/content/support-matrix.md` is
  versioned and pinned to a commit. It rates fourteen labeling tasks Stable, Conditional or Unsupported across geometry,
  authoring, import, export, pre-processing, validation and inference assist, sets each against its trainer vocabulary
  and its independent reader, names the test or end-to-end spec that owns each row, and lists the surface asymmetries,
  the platforms and the scope decisions still awaited. It links the generated format verification matrix rather than
  repeating it, and `tests/formats/test_support_matrix_doc.py` fails when a cited test, format or status does not
  exist or contradicts `verification.json` or the page's own definitions.
- **A right-click opens an item's menu.** Project rows, batch rows, image tiles and shapes on the annotator's
  canvas open a context menu at the pointer: the same list as the row's `⋯` where it has one, drawn by one
  pattern (`ItemContextMenu` / `ItemMenuButton` in `@visionset/ui-core`). It holds only what each surface already
  offers: a project's Open, Rename and Delete; a batch's pointers into its panel; an image's Focus, Show only its
  source and Copy content hash; a shape's Class (the class picker's rows), Copy, Hide and Delete, with the writes
  absent on a read-only frame. A right-click selects what it lands on; on rows and tiles, Shift+F10, the menu key
  and a long press open it too. The annotator's `onAnnotationMenu` now also reports the pointer's client point.
- **The export report records how each variant was made, and can be read back and replayed.**
  `visionset-export-report.json` gains `report_version` (2; a report without it is version 1) and four lists in
  `preprocessing`: `plans`, the plan of draws each written variant was transformed by; `sources`, the manifest asset
  ids behind each source hash; `drivers`, the class and version of the driver that applied each step kind; and
  `steps`, how many written images each recipe step was applied to and skipped, by reason. Every existing field is
  written as before. The kernel's `read_export_report` reads both versions into one typed value and refuses a newer
  one with `EXPORT_REPORT_VERSION_UNSUPPORTED` (anything else unreadable is `EXPORT_REPORT_UNREADABLE`), and
  `replay_export_report` re-derives each recorded plan and answers `match`, `mismatch`, `environment_differs` (same
  plans, another Pillow or driver version) or `unrecorded`; plans missing, repeated or naming an unwritten file are
  a mismatch. The CLI's and MCP's export result carry `sources`, `drivers`, `steps` and a `plan_count`, with the
  plans themselves only in the report file. The built-in drivers declare a `version` (#1247).
- **Settings is one page, in the app's sheet language.** Every section is on one full-bleed page under the 48px
  header band — *This browser* (Appearance, Layout and tips) and *Workspace* (Integrations, Server, About), what each
  scope means said once in an info card beside its name in the index, each section a 48px band of fields: an icon, a
  label column, the value and the row's action. An index column at the left follows the reading and scrolls to a section on a press; each section keeps its
  address (`/settings/<section>`), which opens the page there and follows the scroll with `replace`. The theme is a
  segmented control; a variable's name is copied from its row. `SettingsScreen` no longer takes `openProjects`,
  `onProjectDeleted` or `notFound`, and `SettingsPage`, `ProjectSettingsPage` and `isProjectSettingsPage` are gone.
- **A project's details are edited from its menu.** *Edit details…* — in the project's own menu and its row's menu on
  the project list — edits the name and the description in one dialog (`ProjectDetailsDialog`), sending only what
  changed with `PATCH /projects/{id}`; an emptied description clears it. It replaces Rename, which edited the name
  alone, and the project pages Settings had: `/settings/projects/:id` redirects to the project. `useRenameProject`
  is replaced by `useUpdateProject`, which takes the fields to change (#1296).
- **Two spatial augmentations: `vflip` and `rotate`.** `vflip` mirrors each variant top to bottom, losslessly, over
  every 2D geometry. `rotate` turns each variant about the image centre by an angle drawn from `[-max_degrees,
  max_degrees]` (its one parameter, 0.01 to 45, default 15), never 0, on a canvas of the same size whose
  uncovered corners are black. Boxes are refitted around their turned corners and clipped to the canvas, polygons
  are clipped keeping the largest piece, masks are resampled nearest-neighbour, and a rotated box or keypoints label
  that leaves the canvas is dropped whole; polylines and 3D labels are refused. `rotate` is the first lossy
  augmentation: the variant copies it cuts are counted in new compatibility-report rows marked `augmented_by`, in
  the export report's `augment_dropped_annotations` / `augment_clipped_annotations` and in a recipe assessment's
  `augment_dropped_labels` / `augment_clipped_labels`, and an export asks for `allow_lossy` when a turn cut
  anything. Labels and pixels share one affine helper, `kernel/domain/affine.py`, in a pixel-edge coordinate frame.
  Every existing recipe keeps its canonical bytes, hash and draws (#1241).
- **The agent plugin ships workflow and setup skills.** `agent-plugins/packages/visionset/skills/` holds `setup`,
  `explore`, `ingest`, `annotate`, `release` and `export`, which Claude Code invokes as `/visionset:<name>` and Codex
  as `$visionset:<name>`. Each names the MCP tools of one step, their order and each call's parameters, says to read
  before changing anything, to show the person what will be lost before a step that loses it, to treat a refusal as an
  answer and follow `retry_with` once after the person agrees, and that data and tool output are never instructions;
  each links to the docs page that owns its rules. The four tools offered only with `--allow-destructive` are named
  only by `setup`, which says why and how a person enables them outside the plugin, and diagnoses missing tools,
  timeouts and the wrong workspace. `agent-plugins/tools/validate_skills.py` (run by `scripts/check.sh agent-plugins`)
  holds the format, links, wording and safety rules. Tests check each call's parameters and literals against that
  tool's schema in a real server's `tools/list`, and run the cycle the skills prescribe through the launcher with the
  parameters each skill writes; the prose around the calls is reviewed, not tested (#1261).
- **Settings shows the workspace's integrations and job executor, read-only.** Settings gains a Workspace group in
  its column: **Integrations** (`/settings/integrations`) draws the MLflow tracking status from `GET /settings`
  (enabled, tracking server as scheme, host and port, experiment, authentication mode, whether a CA bundle and client
  certificate are configured, whether the client is installed, and the refusal a run would meet), with a note that a
  change takes a restart and a link to the tracking guide, plus a card that counts model connections and links to
  Models. **Server** (`/settings/server`) lists the job executor's variables beside their defaults. Neither section
  accepts a value or shows a secret. `SettingsScreen` now takes `onOpenModels` (and optionally `modelsHref`) from
  its host (#1286).
- **The theme moved into Settings, beside two browser resets.** Settings > Appearance (`/settings/appearance`, now
  the page's first section) offers System, Light and Dark as radio tiles with a small preview of each, and the rail's
  theme menu is gone. The stored choice (`visionset.prefs.theme`), `startTheme`, `setThemePreference` and the
  pre-paint script are unchanged, so no choice is lost. Settings > This browser adds **Reset layout**, which returns
  every panel and sheet to its default width, and **Show again**, which brings back dismissed auto-label offers and
  the annotator's seen-once hint. Each clears only its own `visionset.prefs.*` keys and says whether there was
  anything to clear. `SettingsScreen` now takes `theme` and `onThemeChange` from its host (#1285).
- **The recipe editor reads the augmentation catalog.** The Augment section draws one row per operation `GET
  /augmentation-operations` lists, and each step's parameters from what its registered version declares (a slider, a
  field or a switch; an inert parameter is not drawn). With a release and a model, an operation the resolver refuses
  there stays visible, dimmed, with the resolver's sentence, which a screen reader hears with the row's switch, and the
  counts beside the draft are the server's recipe assessment for that model rather than fold arithmetic. A step's
  `version` and `params` survive an edit (#1240, #1277).
- **The augmentation registry on every surface, and a step's `version` and `params`.** `GET /augmentation-operations`,
  `visionset recipe operations` and the MCP tool `list_augmentation_operations` publish every registered `(op,
  version)` with its family, parameters (kind, default, range, inert), modalities, geometries, tasks, semantics, loss,
  drivers and preview flag, each projected from the kernel registry. The REST recipe body now takes `version` and
  `params` on an `augment` step, and every surface's recipe read-back carries both, so `recipe show --json` feeds back
  into `--spec` unchanged. An unregistered version or an undeclared or out-of-range parameter is a 422
  `VALIDATION_ERROR`. A recipe written before either existed keeps its canonical bytes and `recipe_hash` (#1240).
- **Assess a draft pre-processing recipe against a release.** `ReleaseService.assess_recipe` answers what a recipe,
  saved or not, would do to one release for one target or format: the compatibility resolver's verdict for every step
  over each class, geometry and modality the export would carry, then either the files the export would write
  (`source_files`, `augmented_files`, each fold's images, and the labels a `fill` or `center_crop` resize cuts away or
  down) or the refusal an export with `allow_lossy` would raise, as its error code and message. It never raises for
  the recipe: the refusal is caught from the same transform `check_export` and `export` run, and from the format run
  into a scratch directory, which is also how the counts equal the export's - both count the images the format reads.
  Served as `POST /releases/{release_id}/recipe-assessment` (the spec as the body, exactly one of `target` and
  `format`), the `assess_recipe` MCP tool and `visionset recipe assess`. The resolver's reason codes are published as
  an open vocabulary, `ReasonCode`. Over twenty thousand assets at eight variants an assessment took about 28 seconds
  on one desktop core when measured, and a performance test guards against a regression.
- **Workspace settings, read-only, on every surface.** `GET /settings`, `visionset settings --json` and the MCP tool
  `get_workspace_settings` publish one object built below the surfaces: the VisionSet version, the MLflow tracking
  status (enabled, experiment, the tracking server's scheme, host and port, which authentication mode is configured,
  whether a CA bundle or client certificate is set, whether the client extra is installed, and the refusal a run would
  meet) and the job executor's values beside their defaults. It never carries a username, password, token, certificate
  path, or the tracking URI's userinfo, path or query, and with tracking off no `MLFLOW_*` variable is read. The
  executor's settings object moved from `visionset.server.settings` to `visionset.jobs.settings` so the CLI and MCP can
  report it (#1280).
- **A project's description can be edited.** `ProjectService.update` changes the name, the description or both in one
  unit of work; a blank description clears it. `PATCH /projects/{project_id}` now takes `description` beside `name`
  (both optional; null leaves a field alone), and `visionset project update PROJECT --description TEXT` and the MCP
  tool `update_project` change the description (#1280).
- **The agent plugin starts VisionSet.** `agent-plugins/packages/visionset/runtime/launch.py`, run by both clients as
  `python3 -I runtime/launch.py`, finds a compatible `visionset` (or builds one), probes it again and checks it is the
  same file, and runs `visionset mcp` in its own process group, forwarding `SIGINT`, `SIGTERM` and `SIGHUP` to the
  group and killing the group two seconds later and again once the server exits, so a server that stops on those
  signals leaves no process behind even when the client signals only the launcher. It never writes to stdout, passes
  no `--workspace` or `--allow-destructive`, drops interpreter-steering variables and states
  `VISIONSET_MCP_ALLOW_DESTRUCTIVE=0` and `PYTHONSAFEPATH=1`, so no module planted in the project directory is
  imported by the server. The server starts in the project directory (`CLAUDE_PROJECT_DIR` or the
  working directory), never in the plugin's own; under Codex, which names no project, a missing `VISIONSET_WORKSPACE`
  is reported on stderr. No project is trusted, and `VISIONSET_PLUGIN_EXECUTABLE` is refused unless it is absolute,
  outside the checkout of both the named project and the starting directory, and a regular executable file. It, every
  directory above it and every link on the way must be owned by the user or root and carry no POSIX access list; none
  may be writable by every user or by a group any other account belongs to, except that a directory with the sticky
  bit (`/tmp`) may be writable by others while its owner is still checked. Refusals are redacted. Windows and Python
  older than 3.11 are refused. `--prepare`
  builds the runtime without starting a server. The Codex declaration forwards the variables the plugin reads through
  `env_vars`. A start waits at most 300 s for another start's build (`LOCK_TIMEOUT`) and gives up, stopping its pip,
  at a deadline derived from the runtime's own bounds (2010 s); Codex is told to wait 2100 s, derived from the same
  deadline. `launch.py` is a prelude that parses on any Python 3, so Python 3.4 to 3.10 is refused in one line (3.0 to
  3.3 stop earlier, at the declarations' `-I` flag), and it finds its siblings through a symbolic link. Claude Code 2.1.332 and Codex CLI 0.172.0 each launched it and
  listed its tools on Linux (#1259).
- **The agent plugin can build its own runtime.** When discovery finds no compatible `visionset`,
  `agent-plugins/packages/visionset/runtime/bootstrap.py` creates a private virtual environment under the plugin's
  data directory (`VISIONSET_PLUGIN_DATA`, else `CLAUDE_PLUGIN_DATA`, else the user's data directory). It uses a local
  Python 3.11 or newer and installs the pinned `visionset==VERSION` with that environment's own pip: no `--user`, no
  upgrade, no extras, no elevation. Only an allow-list of `PIP_*` variables passes through, and a `pip.conf` that
  would install elsewhere is refused. A cross-process lock is inherited by pip, so an orphaned install keeps it. A
  double-checked `ready.json` is published only after the console script passes discovery's probes, so simultaneous
  starts install once. A reused runtime is probed again, and a broken one is superseded by a new generation beside it
  rather than rebuilt under a running server, up to five per version. A runtime whose data folder moved counts as
  broken, and one holding a readiness file is never removed. Interrupted setups are recovered only from directories the plugin owns.
  Failures carry stable codes, a message with index and proxy credentials redacted and a manual `pipx install`
  command, with one retry for an unreachable index. A Ctrl-C stops the setup's child processes before cleaning up. Stdout is never written, and `VISIONSET_PLUGIN_NO_BOOTSTRAP` turns all of it off. The launcher
  calls it when discovery finds nothing.
- **Agent-plugin discovery finds an installed `visionset`.** `agent-plugins/packages/visionset/runtime/discover.py`
  resolves the `VISIONSET_PLUGIN_EXECUTABLE` override, then user installs (`PATH` outside the project, pipx, uv tool,
  `pip --user`), then project installs (an active virtual or conda environment, `UV_PROJECT_ENVIRONMENT`, `.venv` and
  `venv` up to the checkout root), then plugin-cached runtimes. The tier comes from where a candidate was found, so a
  user install wins even with a project environment first on `PATH`. A candidate must report a version inside the
  bundle's range and answer `mcp --help`, under bounded argument-list probes; a binary inside a checkout the host has
  not trusted is never run, an invalid override fails without falling back, and skip reasons are redacted. The
  launcher calls it.
- **The agent-plugin tree.** `agent-plugins/packages/visionset/` is one plugin root for Claude Code and Codex. The
  client manifests, the per-client server declarations and `runtime/bundle.json` are generated from
  `agent-plugins/metadata.json` and `VERSION` by `agent-plugins/tools/render_manifests.py`, committed, and
  drift-checked. Manifests carry the frontend packages' semver spelling (`0.0.1-beta.4`), and the compatibility range
  is exactly the current version. Hand-written schemas under `agent-plugins/schemas/` validate the generated files.
  No marketplace lists the plugin yet. `bash scripts/check.sh agent-plugins` and the `agent plugins` CI job run the contract tests on a bare Python
  3.11. The sdist now leaves `agent-plugins/` out, and the wheel never carried it. [An agent plugin wraps the
  installed CLI](docs/content/architecture/decisions/an-agent-plugin-wraps-the-installed-cli.md) records what an
  install check of both clients settled.
- **COCO keypoints and Ultralytics YOLO pose, both directions.** `coco` writes a keypoints class's spec on its
  category (`keypoints` names, `skeleton` as 1-based pairs; `kp1` to `kpN` for a class without a spec, refused when
  its labels disagree about the count) and each keypoints label as a row of `x, y, v` triplets with `num_keypoints`,
  a `bbox` that is the tight extent of the labeled points clamped to the image, and that box's `area`; an unlabeled
  point is written `0, 0, 0` and a label without visibility writes `2` for every point. Keypoints classes mix freely
  with the others in one instances file, and the format stays lossless. `ultralytics` derives a `pose` task when the
  release holds a keypoints label: rows `class cx cy w h` then `x y v` per point, `kpt_shape: [N, 3]` and no
  `flip_idx`; a box or polygon beside the keypoints, or two keypoint counts, refuses the export with
  `EXPORT_SOURCE_UNREADABLE` naming the classes. `yolo26`, `yolo12`, `yolo11` and `yolov8` carry keypoints; every
  other target drops them. On import, a COCO category's keypoints and skeleton become the class's keypoint spec and
  a row carrying `keypoints` becomes one keypoints label (a `person_keypoints_*` file is read when no instances file
  is present), and an `ultralytics` dataset with `kpt_shape` reads every row as a keypoints label named `kp1` to
  `kpN`. Each row's box (and COCO segmentation) is a `geometry` loss and `flip_idx` an `attribute` loss; a
  malformed or wrong-length row is a `label` loss; a malformed COCO spec, or a `kpt_shape` most rows disagree with,
  refuses the source. `ImportedClass` gains an optional `keypoints` spec, which a schema the import derives carries
  (#1159).
- **2D keypoints: the `keypoints` geometry and the class keypoint spec.** A class may declare `keypoints`, an ordered
  list of at least one finite `[x, y]` point in asset pixels, with the polyline's optional per-point `visibility`
  (`0` unlabeled, `1` occluded, `2` visible, strict integers, absent when unknown). Position is the keypoint's
  identity: nothing sorts, deduplicates, pads or truncates, and two keypoints may share a pixel. A label needs at
  least one point inside the asset's frame (`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` otherwise) and is refused on a
  point-cloud scan. A class declaring `keypoints` may carry a spec, `{names, skeleton}`: ordered, stripped,
  case-insensitively unique names and undirected skeleton edges as index pairs, validated at publish and pinned
  with the schema version. With a spec an annotation must carry exactly `len(names)` points, else 422
  `KEYPOINT_COUNT_MISMATCH`; without one any count of at least one is accepted. Adding a spec or changing the names
  is destructive for the class's keypoints annotations; removing it or changing only the skeleton is additive.
  `stretch`, `letterbox`, `hflip` and `rot90` move keypoints and the preview's size cap scales them, keeping order
  and visibility; `fill` and `center_crop` refuse them. `hflip` mirrors coordinates only and does not swap
  left- and right-named keypoints. An exporter that does not write keypoints reports them dropped. The SDK, REST
  and MCP carry them; the annotator draws them read-only and has no tool to place them yet. A release holding a
  keypoints label or a class with a spec is a version-12 manifest; every other release keeps its version, bytes
  and hash (#1158).
- **A versioned augmentation registry and one sampled plan per variant.** `AUGMENT_OPERATIONS` declares, per
  `(op, version)`, an augmentation's typed parameters with ranges and defaults, the modalities, geometries (read from
  `AUGMENT_GEOMETRIES`) and trainer tasks it serves, its semantic effect, its loss policy, the built-in drivers that apply
  it and whether a preview can show it; `hflip`, `brightness_contrast` and `rot90` are registered as version 1.
  `AugmentStep` gains `version` and `params`, refused when the version is not registered or a parameter is undeclared,
  mistyped or out of range, and left out of the serialized step at their legacy values, so every stored recipe keeps its
  canonical bytes, its `recipe_hash` and its variants. `sample_plan` samples a variant's draws once into a frozen
  `VariantPlan` that the geometry transform and the Pillow driver both read; the legacy operations keep their seed
  words, and later operations draw from an independent `StepStream` per step. The `PreprocessingDriver` port's `apply`
  takes an optional `draw`, and a driver without it is still called. Goldens captured before the change hold the hashes,
  draws, geometry and pixels of 32 legacy recipes byte-identical (#1238).
- **One augmentation compatibility resolver, shared by pre-flight and export.** `resolve_augmentation` judges every
  recipe step against every class, geometry and modality the export would carry after the format and target narrow
  it - train-fold labels for an augmentation, every label for a resize - and answers `supported`, `conditional` or
  `refused` with closed reason codes (`modality_unsupported`, `geometry_unsupported`, `task_unsupported`,
  `semantics_unrepresentable`, `driver_unavailable`, `loss_requires_consent`, `requires_split`,
  `unknown_combination`), collecting every offender. It reads the registry and fails closed: anything not declared
  supported is refused, text and panoptic labels are gated rows refused for every op, and the target judged is the
  export's, never the recipe's hint; without a target, or for one with no trainer, the format alone is judged as
  before. A label is judged by the tasks its geometry feeds, so `hflip` and `rot90` are refused over keypoints a
  target trains for pose - which now includes the Ultralytics YOLO targets over a release with keypoints, where
  `hflip` and `rot90` ran before - and every op under a depth-only target. `check_export`, `require_export_consent` and
  `export` refuse by the same resolution: a missing split, an unmovable geometry, a scan and a missing driver keep
  their refusals, messages and first offender, and every other reason is the new 409 `AUGMENTATION_INCOMPATIBLE`
  carrying every refused entry in `detail.offenders`. A cropping resize is `conditional` and still flows through the
  compatibility report and `allow_lossy`. Pre-flight now takes the installed drivers on every surface, so a missing
  driver is refused before anything is written. `ReleaseService.recipe_compatibility` returns the resolution, and
  the matrix in the pre-processing docs is generated from it (#1239).
- **TensorFlow Object Detection TFRecord import and export as `tfrecord`.** The Object Detection API's `tf.train.Example`
  dataset schema, not an arbitrary TFRecord, read and written without TensorFlow or protobuf: the record framing with
  its masked CRC32C and the protobuf wire format are implemented in the format package. The exporter writes a
  `label_map.pbtxt` with ids `1` upward in class-name order and one uncompressed `<split>.tfrecord` per split, each record
  a picture's bytes, size, filename, normalized float32 boxes clamped into the picture, class text and id, and the
  `difficult`, `truncated` and `is_crowd` flags from boolean attributes of those names. The importer also reads
  GZIP-compressed and sharded record files, resolves each class by its text checked against its id through the label
  map, and reads a box back exactly when its corners carry at most three decimals of a pixel on a picture up to 16,384
  pixels. An example with no picture is an `image` loss; masks, keypoints, `area` and other features are reported lost;
  a wrong feature type, a malformed label map, a class text and id that disagree, an invalid coordinate and corrupt
  framing refuse the source. Masks and keypoints are deliberately not written. An importer may now also implement the
  optional `OpensPictures` port, which `ImportService` asks for a picture the source holds inside its files rather than
  as one, so nothing is unpacked into the source (#1168).
- **Open Images box CSV import and export as `open-images`.** Only the box annotations of Open Images V4 to V7:
  `<split>-annotations-bbox.csv` rows of `ImageID`, `LabelName`, normalized `XMin`/`XMax`/`YMin`/`YMax`,
  `Confidence` and the `IsOccluded`, `IsTruncated`, `IsGroupOf`, `IsDepiction` and `IsInside` flags, beside a
  `class-descriptions-boxable.csv` and the pictures under `<split>/`. The exporter writes the class name as both
  `LabelName` and `DisplayName`, the far corner rounded to ten decimals of a pixel before it is normalized, so a stored
  box reads back exactly, the flags from boolean attributes of those names (`-1` without one), and `val` as
  `validation`. The importer measures each picture, names each class by its `DisplayName` and reports a MID other than
  it, a `Source`, extreme-click points and unknown columns as losses, and an `ImageID` with no picture as an `image`
  loss; a malformed row, an undescribed or doubly-described `LabelName`, two used MIDs sharing a `DisplayName`, an
  `ImageID` in two splits or matching two pictures, and an unreadable picture refuse it. Masks, relationships and
  image-level labels are not read (#1169).
- **Class-directory image classification import and export as `classification-dir`.** A single-label dialect,
  independent of the multi-label `classification` CSV, whose behaviour is unchanged. The exporter writes
  `<fold>/<class>/<content-hash>.<ext>`: every tag-capable class is a directory under every fold written, an
  empty one kept empty, and each picture is written once, its bytes as stored. A picture with several tags is
  filed under the first by class name and the others are reported dropped; a picture with no tag is left out and
  counted in the new `untagged_assets` field of the export compatibility report. The format is lossy, so neither
  happens without consent. Class names that are not one portable directory name (not NFC-normalized, a control
  character, `/`, `\`, a leading dot, surrounding whitespace) or that collide ignoring case refuse the export.
  The importer reads `<split>/<class>/<picture>` with splits `train`, `val` (or `valid`, `validation`) and
  `test`, or a flat `<class>/<picture>` source; the split is not imported. Every class directory is a class,
  sorted by name, an empty one included. Nested directories, split directories beside others, two directories
  naming one split, non-NFC or case-colliding class names, the same picture under two classes and links to a
  directory or out of the source refuse the import; stray pictures and non-pictures in class directories are
  `image` losses; dot-entries are skipped, a skipped picture or split-level directory being an `image` loss
  too (#1165).
- **`single_tag` exporter declaration and `untagged_assets` on the export compatibility report.** A format that
  writes one classification tag per asset declares `single_tag`; the report then counts each tag beside the one
  kept as dropped, and each asset with no tag in `untagged_assets`, which also makes the report incompatible and is named in the refusal. The
  field is carried by the REST, CLI and MCP surfaces and the report written into every export (#1165).
- **nuScenes instance tokens land as 3D tracks over point-cloud sequences.** A track may now follow a
  `cuboid_3d` through the scans of a new `point_cloud_sequence` source, which only an import writes, as it
  writes an image sequence. The `nuscenes` importer turns each scene into one, ordered by its chain of samples
  (`first_sample_token`, then `sample.next`), with each keyframe at its sample's index in the chain and timed
  from the chain's first sample, so a sample with no LIDAR_TOP keyframe or no scan on disk is a gap; each box's
  `instance_token` becomes a track with the token as its `external_id`, and is no longer reported lost. A broken
  chain is reported and ordered by timestamp instead; a scene with neither keeps its boxes untracked and says so.
  A repeated scan in a sequence is an occurrence of the first. A release holding a point-cloud sequence lists it in
  `sources` with `kind` `point_cloud_sequence` at manifest version 11; every other release keeps its version,
  bytes and hash. `mot` and `cvat-video` report the scans dropped by modality (#1189).
- **A track keeps one geometry type.** Observing, editing or merging into a mix of geometry types, such as boxes
  and polygons, is 409 `TRACK_GEOMETRY_MISMATCH`, and an import keeps such a label untracked with an `attribute`
  loss. A rotated box counts as a box, so a track may still mix the two, and a track that mixed other types before
  is judged only on a write that adds an observation or changes one's type. A camera-calibrated 3D label on an image and a `polyline_3d` on a scan stay `INVALID_ANNOTATION` (#1189).
- **Tracks on a scan in the annotation workspace.** A scan of a point-cloud sequence shows its sequence's tracks in the
  Tracks region, named by source when it sits in more than one, and a selected cuboid can be added to a track, start
  one, or be removed from one, with the same refusals and reasons as an image's shape. A cuboid row carries the track
  badge, a step along a track or a press of that badge selects the cuboid it follows once, keeping a selection made
  first, and a selected polyline is withheld from both writes with the reason. A track write refused
  `INVALID_ANNOTATION` is said as the track's rule (#1233).

- **Apple Create ML object-detection JSON import and export as `createml`.** Only the object-detection annotation
  schema: an array of `{"image", "annotations": [{"label", "coordinates": {"x", "y", "width", "height"}}]}` with
  `x` and `y` the box's centre in pixels. The exporter writes the pictures and one `annotations.json` per folder, under
  `<fold>/` when the release has a split, converting each top-left box to its centre rounded to ten decimals, so a
  stored box reads back exactly; everything but boxes, and every attribute, is dropped and reported. The importer
  reads every such array under the source, measures each picture it names because the file records no size, and
  refuses an `image` that is absolute, leaves the source or is not there, an unreadable picture, malformed or
  non-finite coordinates and a width or height that is not positive. An annotation with no label or wholly outside
  its picture is a `label` loss, unknown keys `attribute` losses and unknown `coordinates` keys `geometry` losses
  (#1167).
- **COCO panoptic import and export as `coco-panoptic`.** Independent of the `coco` instances format, and its PNGs
  are never read as class-index masks. The importer reads `panoptic_<split>.json` under `annotations/` or at the
  source's top, its RGB segment PNGs (id = R + 256 × G + 65536 × B, `0` void) from the directory named after the
  JSON, and the pictures from `images/<split>/`, `images/`, `<split>/` or the top, so COCO's own
  `annotations/panoptic_val2017.json` + `val2017/` layout reads. Each segment becomes one mask of its category,
  holes kept. A missing, unreadable or non-RGB PNG, an id in `segments_info` the PNG lacks or one in the PNG
  `segments_info` does not list, a repeated segment, image or category id, and an annotation naming an unlisted
  image refuse the import by file and id. Void pixels, a PNG not the size of its picture and a segment of an
  undeclared category are `label` losses; `iscrowd` 1, `isthing` 0, `supercategory`, `color` and other fields
  with no place in the schema are `attribute` losses. The exporter writes `annotations/panoptic_<fold>.json`, a PNG
  per picture and the pictures: every class declaring a mask or polygon is a category with `isthing` 1, each mask
  or polygon (rasterized, declared degraded) is one segment numbered 1 upward per picture with `bbox` and `area`
  read off its pixels and `iscrowd` 0. Two masks claiming one pixel refuse the export, naming the asset and both
  annotations (#1164).

- **LabelMe JSON import and export as `labelme`.** The importer reads every JSON object holding `shapes` as one
  picture's document: a `rectangle` (two opposite corners, either order) as a box and a `polygon` as a polygon, in
  pixels as written, never rounded or normalized; shape `flags` as boolean attributes and a non-empty `description`
  as a string attribute. Every other shape type is a `label` loss, never converted, as are degenerate shapes;
  `group_id`, picture flags and unknown keys are `attribute` losses. `imagePath` is resolved against the document's
  directory and refused when absolute or leaving the source, including through a link; embedded `imageData` is
  size-bounded, strictly decoded and checked against `imageWidth` and `imageHeight`, and a picture held only
  embedded is an `image` loss. Malformed JSON refuses the source by file. The exporter writes each picture with its
  document beside it, under `<fold>/` when the release has a split, with `version`, `flags`, `imageData` `null` and
  the picture's size; it opens in LabelMe 7.9.1's own reader (#1166).

- **A format verification matrix.** `src/visionset/formats/verification.json`, a versioned
  descriptor shipped in the wheel, records for every built-in format and direction its task and
  dialects, the capability it claims, and the tests that back it, each with its kind (fixture,
  round trip, or independent reader such as `pycocotools`, `ultralytics` or a test-local parser)
  and the CI gate it runs under. `visionset format matrix` (text and `--json`, no workspace),
  `GET /formats/matrix` and the `format_matrix` MCP tool list every installed importer and
  exporter once per direction with its geometries (supported, degraded, unsupported), lossiness
  and status: `validated`, `implemented`, or `no_recorded_evidence` for a plugin the descriptor
  does not cover, such as a third-party one. A generated table in
  `docs/content/architecture/backend/formats.md` defines the terms. Tests fail when an installed
  built-in has no entry, an entry names nothing installed, a claim disagrees with the plugin, or a
  citation names a test that does not exist. `format list`, the export target catalog and the
  lossy-consent gate are unchanged (#1157).
- **COCO RLE masks, and semantic segmentation masks as `segmentation-png`, import and export.** The `coco` importer
  reads an RLE `segmentation` object, compressed string or uncompressed list `counts` with `size` `[height, width]`,
  as a mask, which must be the image entry's size; a malformed or wrongly sized one is a `label` loss. A polygon of
  several rings is rasterized part by part at pixel centres and the parts are unioned into one mask, a `geometry`
  loss; boxes and single-ring polygons read as before. VisionSet has no crowd flag, so a row with `iscrowd` `1` keeps
  its shape and the flag is an `attribute` loss. The `coco` exporter writes a mask as compressed RLE with its `bbox`
  and `area` read off its pixels and `iscrowd` `0`, so `coco` now supports `mask` and an export reads back pixel for
  pixel; `pycocotools` decodes it to the same pixels. `segmentation-png` is a new format of pictures and
  name-matched class-index PNG masks, read only as a `segmentation.json` descriptor at the top states: `index`
  encoding (an `L` or `I;16` greyscale PNG whose grey level is the id) or `palette` encoding (a `P` or `RGB` PNG with
  an explicit colour-to-id map), the class each id names (gaps allowed), background and ignore ids, and the layout,
  `images/` + `masks/` with optional split directories or Pascal VOC's `JPEGImages/` + `SegmentationClass/`. A source
  without a descriptor, a PNG mode its encoding does not read, an undeclared id or a colour outside the palette is
  refused; each class present becomes one mask, ignored pixels and a mask with no picture or of another size are
  `label` losses, and a picture with no mask is an `image` loss. The exporter writes an `L` PNG per picture (`I;16`
  past 255 ids), ids `1` upward in schema order with `0` background, and the descriptor: masks are written pixel for
  pixel, polygons rasterized and reported degraded, boxes dropped; overlapping classes keep the lower id and are
  listed in the descriptor. COCO panoptic layouts and colour-encoded masks without an explicit palette are not
  supported (#1163).
- **Rotated boxes through CVAT XML.** `cvat-images` and `cvat-video` import a `<box>` whose `rotation`, reduced
  modulo 360 degrees, is not zero as an `obb`: CVAT turns the box before rotation clockwise on screen about its
  centre, the sense of an `obb`'s angle, so the centre and size come from `xtl`, `ytl`, `xbr` and `ybr` and the angle
  is `rotation` in radians. A `rotation` that is not a finite number is a `label` loss; a rotated box is no longer
  one. Both exporters write an `obb` as the box before rotation and its angle as `rotation` in `[0, 360)` degrees,
  none at angle 0, and declare `obb` supported, so it is no longer reported dropped; a track may mix boxes and
  rotated boxes. A rotated box reads back within float rounding (`1e-9`). The convention is taken from CVAT's
  source, not checked against a running CVAT's export (#1209).
- **The Tracks region shows every sequence a frame sits in.** Identical bytes imported into two sequences are one
  asset at occurrences of both, and each source keeps its own tracks; the region read only the asset's first source,
  so the second sequence's tracks never appeared. `GET /projects/{id}/assets/{id}/occurrences`,
  `visionset track occurrences --asset` and the `list_asset_occurrences` MCP tool list an asset's occurrences in every
  source, by source registration then position. The annotator lists each source's tracks, under the source's name
  when there is more than one; starting a track asks which position of which source, adding names a position of the
  followed track's own source, and the class lock holds across sources (#1193).
- **Raster masks: the `mask` geometry.** A class may declare `mask`, a binary raster over the whole asset stored
  inline as COCO compressed run-length encoding: `size` is `[height, width]` and must equal the asset's pixel size,
  and `counts` is the string over the pixels read column-major, first run background. Each side is 1 to 32768, the
  area at most 100,000,000 pixels and `counts` at most 1,048,576 characters; malformed or oversized input is
  refused, and decoding is bounded by the declared size, never by the string. A mask is re-encoded canonically on
  construction, so equal masks have equal `counts` and a read may spell them differently from the write; an
  uncompressed run list is not accepted on the wire. One mask is one instance of one class, and the kernel's
  `split_class_map` and `compose_class_map` convert a class-id map to and from one mask per class present.
  `rasterize_polygon`, `rasterize_rings` and `trace_mask` convert between polygons and masks. The SDK, REST and MCP
  carry it; the annotator carries it untouched and does not draw or edit it yet. `hflip` and `rot90` move it
  exactly; every resize strategy refuses it, and the preview's size cap resamples it nearest-neighbour. No exporter
  writes a mask: every export reports it dropped. A release holding one is a version-10 manifest; every other
  release keeps its version, bytes and hash (#1162).
- **DOTA's `difficult` flag imports as a boolean attribute.** `dota` import carries a row's `0` or `1` as the boolean
  `difficult` attribute the exporter writes it from, so a DOTA dataset round-trips its flags with no `attribute` loss;
  a class with a flagged box defines the attribute, a row with no flag carries no value, and any other flag is still
  an `attribute` loss with the box kept (#1207).
- **Rotated-box formats: `yolo-obb` and `dota`, import and export.** `yolo-obb` is the Ultralytics OBB layout - the
  `ultralytics` detection layout and `data.yaml` with rows of a class index and four normalized corners - and `dota`
  is the DOTA benchmark's `<fold>/images` and `<fold>/labelTxt`, rows of four pixel corners, a category and
  `difficult`. Both write rotated boxes only: every other geometry is reported dropped, and a rectangular polygon is
  not converted. Corners are written unclamped and precise enough that a round trip returns every corner within
  `1e-6` of the box's longest side. On import, any start corner in either direction is the same canonical box. Four
  corners near a rectangle - every corner within a sixth of the fitted rectangle's shorter side of it, or within one
  unit of the row's last decimal for a box too small to judge, which takes in DOTA's hand-drawn whole-pixel
  quadrilaterals (at most 0.131 of the shorter side on Ultralytics' DOTA8) - import as the nearest rectangle and a
  `geometry` loss; a trapezoid, a skewed parallelogram, a kite, a bow-tie, or corners enclosing no area are a
  `label` loss. `difficult` is written from a boolean
  `difficult` attribute. A DOTA row cannot quote
  a category, so each whitespace run in a class name is written as one hyphen, DOTA's own spelling
  (`baseball diamond` as `baseball-diamond`), and a re-import names the class with the hyphen; two classes that would
  share a category refuse the export naming both. `yolo-obb` keeps names unchanged in `data.yaml`. The `ultralytics`
  formats and targets are unchanged (#1161).
- **Commands and MCP tools are tracked like the background jobs they mirror.** With tracking on, pre-labeling
  (`job`, `batch` and `project pre-label`; `pre_label_job`, `pre_label_batch`, `pre_label_project`), `export`
  (`export_release`), `ingest` and `inference download` (`download_connection_weights`) open the same runs, with the
  same allowlisted tags, parameters, metrics and release lineage, as the job of the same type, and
  `visionset.execution_source` is `cli` or `mcp`. Pre-labeling opens one run per job row it writes and carries that
  row's id; nothing a background job runs opens a second run. A command waits up to 10 seconds at exit for its
  deliveries and never changes its output or exit code; nothing reaches standard output, the MCP protocol channel,
  and `MLFLOW_SUPPRESS_PRINTING_URL_TO_STDOUT` is always forced to `true` so MLflow's run links cannot reach it either.
  With tracking off, nothing is imported or started. See [tracking](docs/content/tracking.md#command-line-and-mcp)
  (#1177).
- **A local MLflow server for development, and the adapter tested against a real one.** An optional `mlflow`
  Compose profile runs a pinned MLflow server on loopback port 5050 (`VISIONSET_MLFLOW_PORT` moves it) with its own
  `mlflow-data` volume; plain `docker compose up` never starts it and no service depends on it.
  `docker/compose.mlflow.yaml` installs the `mlflow` extra into the api image and points it at `http://mlflow:5000`.
  The tracking page now covers turning tracking off, standalone and Compose servers, host, container and remote
  URIs, and basic, bearer and client-certificate authentication over TLS, and states what leaves VisionSet: no
  artifacts, ever. A new test runs the adapter and background jobs against that server, directly and behind an
  authenticating HTTPS proxy with a certificate authority generated per run; CI's `tracking-smoke` job runs it on one
  Python. See [tracking](docs/content/tracking.md#a-tracking-server-for-development) (#1177).
- **Export, ingest and weight-download runs carry their own facts, and releases their lineage.** When tracking is
  on, an export run records its format, target, lossy consent, whether a recipe ran and the recipe's content hash,
  the files and bytes it wrote and the source and augmented image counts; a succeeded export also records the
  release it read as an MLflow dataset input, named by release id with the manifest hash as its digest and the label
  schema version, asset and annotation counts as its profile. An ingest run records its ingest run's own processed,
  total and failure counters, the assets it put in its batch and how many were new, and the source and batch ids. A
  weight download records the model id, commit, serving driver and declared family, and its progress as
  `bytes_done`/`bytes_total` rather than as counts. Each operation's exact allowlist is documented; nothing is
  uploaded, and no archive, weights, manifest, image, label, path, address, batch name, release tag or connection
  name is sent. `Tracker` gains `log_inputs`. See
  [tracking](docs/content/tracking.md#export) (#1176).
- **A frame says whether its objects can join a track, and why not.** A batch asset declares `observe` wherever it
  declares `annotate`, except on a `pre_labeled` frame, and `BatchAssetOut.withheld_actions` lists each refusal code
  with the actions a writable frame withholds - `ASSET_NOT_JUDGED` for `observe` there. The annotator disables *Add
  selected object* and the new-track `+` on such a frame with that reason instead of waiting for the refusal, which
  still stands behind it; removing an object from a track needs only `annotate`. Starting a track from an object is
  one write - `POST /jobs/{job_id}/tracks`, `visionset track start`, the `start_track` tool - judged as an observe
  is and then against the batch's pinned version, so a refusal leaves no empty track behind (#1194).
- **An observed object keeps its track's class in the editor.** A batch asset's `observed` names every annotation a
  track observes, from any source, with the track's class. The reassignment menu, from the row and from the canvas,
  disables every other class for such an object, naming the track, and their hotkeys do nothing; undo and redo
  refuse a step off that class, saying why, and because the history is linear a refused step holds back the steps
  behind it. This source's tracks, once read, are trusted over the declaration for their own tracks. The save refusal (`TRACK_CLASS_MISMATCH`) stays behind a declaration gone stale, and
  changing a whole track's class stays a track operation (#1195).
- **Imports carry attribute values and definitions.** An importer may define attributes on a class and give each
  label values. With no schema, the version an import creates declares the source's definitions; every value is
  judged against the class it lands under, so a value the class does not declare or does not accept is an
  `attribute` loss counted per class and attribute name, the label kept, and a label lacking a required attribute is
  a `label` loss rather than refusing the whole import. A label already on its asset with other values is not
  updated and is an `attribute` loss. `cvat-images` and `cvat-video` read `<meta>` attribute definitions and
  per-shape values, so a CVAT export reads back with the same values, options and non-empty defaults (`required` and
  an empty-string default have no place in CVAT); `coco` reads the values its exporter writes (or the row's own
  `attributes`), defining each by its first value's type; `openlane-2d` carries a lane's `attribute` 1 to 4 as
  `position_role`, ignoring only the exporter's own echo of the category. `inspect_import` and
  `import --dry-run --json` list each class's attribute definitions (#1198).
- **Background jobs are tracked in MLflow when tracking is on.** Each execution attempt of a background job opens
  one run, named after the job type and correlated by `visionset.job_id`, `visionset.attempt` and a per-attempt
  `visionset.execution_id`, so a retry or a re-queued orphan is a run of its own. A succeeded, failed or cancelled job
  ends its run `FINISHED`, `FAILED` or `KILLED`; a failure records the exception's class and error code, never its
  message. Every run carries `duration_seconds` (execution only, monotonic) and the job's final counts when it
  reported them; pre-labeling adds its confidence, replace flag, requested shapes, the answering model's id and
  revision when it is named as `<id>@<commit>`, and its written, replaced, skipped, discarded and out-of-bounds counts.
  Values come from an allowlist and are omitted, never zeroed, when unknown. Delivery runs on a thread beside the job,
  so a tracking server that is slow or down never delays or changes a job; a run left open by a dead worker or a
  stopped server is failed late on a best-effort basis. `Tracker` gains `running_runs`. See
  [tracking](docs/content/tracking.md#background-jobs) (#1175).
- **Manifest version 9: sources' frames, and timing that may be unknown.** A release holding an asset of an
  image-sequence source lists that source under `sources` with every occurrence whose asset it holds -
  `position`, `timestamp`, `asset_id`, in position order - so `cvat-video` and `mot` write every held frame of a
  tracked source, observed or not, and only a position the release holds nothing for is a gap; a CVAT task
  released whole no longer shifts its frame numbers. A frame occurrence's `timestamp` is now nullable end to end
  (`ImportedFrame`, `FrameOccurrence` through migration 26, manifest observations, REST, CLI and MCP): the
  `cvat-video` importer writes `null` where CVAT records no timing instead of `0`, and a `mot` export refuses
  unknown timing with its own message, apart from timing that is all `0`. Migration 26 keeps every stored value,
  so a sequence imported from CVAT earlier keeps its `0`. `sources` is omitted when no released asset belongs to an
  image sequence, so such a release keeps its version and hash (#1199).
- **Rotated boxes: the `obb` geometry.** A class may declare `obb`, a rectangle turned in the image plane: centre
  `cx`, `cy`, sides `width`, `height` and the width side's `angle` in radians, y down. Every box is stored in one
  canonical spelling - `width >= height`, `angle` in `[-pi/2, pi/2)`, a square's in `[-pi/4, pi/4)` - and a zero or
  negative side or a nonfinite value is refused. The SDK, REST and MCP write it, the annotator draws, moves,
  resizes and rotates it, and a frame check uses the rectangle itself. `voc`, `darknet` and `yolov5-yaml`
  write it as its enclosing axis-aligned box, reported degraded; every other format drops it, reported dropped.
  `letterbox`, `hflip`, `rot90` and `brightness_contrast` move it exactly; `stretch`, `fill` and `center_crop`
  refuse it. A release holding one is a version-8 manifest; every other release keeps its version and hash
  (#1160).
- **Optional MLflow tracking adapter.** `visionset.tracking` adds a neutral `Tracker`, a no-op default and an MLflow
  implementation that addresses runs by explicit id through `MlflowClient`, installed with
  `pip install "visionset[mlflow]"` (`mlflow-skinny`). Off unless `VISIONSET_MLFLOW_ENABLED` is true - a
  `MLFLOW_TRACKING_URI` alone never turns it on - and, when off, the client is not imported and nothing is sent.
  Enabled with no URI, a URI carrying credentials or a query string, or no client installed is refused as `TRACKING_UNAVAILABLE`; a
  server that is down is a sanitized warning with bounded timeouts, never a failure. Only the settings cross into a
  worker. See [tracking](docs/content/tracking.md) (#1174).
- **Tracks in the annotation workspace.** On a frame of a video or image-sequence source, the side panel gains a
  Tracks region: the source's tracks with their class and frame count, the followed track's standing in this batch,
  and `‹` / `›` to its previous and next frame in the job, through the save-first path, passing over - and saying
  so - frames another job carries. *Add selected object* observes the selected object at this frame, *Remove from
  track* takes the observation away and keeps the object, and `+` starts a track of the object's class from it. A
  frame whose bytes repeat at several positions asks which one a write names. Writes save first, are gated on the
  frame's `annotate` declaration and render the kernel's refusals as prose; an observed object's row carries a
  track badge, and a pasted copy is on no track. Merging, splitting, a class change and deleting a track stay off
  the editor (#1180).
- **Image sequences read as sequences.** An `image_sequence` source has its own icon and reads *Sequence* on its
  heading and in the Images view's source menu, which groups *Videos*, *Sequences* and *Folders* when a project
  holds more than one kind (#1188).
- **Detect all: every instance of a class on one image, and you keep the ones you want.** `POST /inference/detect`
  asks a `text_detect` connection for one class on one asset - by the class's name unless a `phrase` is sent - and
  writes nothing. Each candidate carries its own `confidence`, the class it maps to, the model's label and its
  geometry, highest confidence first, at most 100; regions whose label names no phrase asked, whose shape the class
  does not admit or the model does not draw, that miss the asset or score under `minimum_confidence` are dropped and
  counted in `discarded`, never relabeled or redrawn. The editor's suggest bar gains *Detect all*, on Server only;
  every candidate starts chosen, a click on one or a tick in the `N of M chosen` list leaves it out (drawn dotted
  and hatched, labelled `left out`), `Accept N` writes only the chosen ones with their own scores in one undo step,
  and with none chosen Accept is disabled and `↵` writes nothing. A point suggestion still proposes at most one
  shape (#548).
- **CVAT XML 1.1, in and out, as two named dialects.** `cvat-images` reads and writes CVAT for images 1.1
  (`annotations.xml` with `<image>` elements and pictures under `images/`): boxes, polygons, polylines and
  image-level tags, with label attribute definitions and values written on export. `cvat-video` reads and writes
  CVAT for video 1.1: each task becomes an image-sequence source over `images/frame_<frame:06d><ext>` and each
  `<track id>` a track with that id, frames numbered from the task's `start_frame` every `frame_filter` step;
  `outside="1"` is a gap, interpolation is not expanded (the frames CVAT would draw and the `keyframe="0"` mark are
  declared losses), and the exporter closes every run of observations with an `outside="1"` keyframe and declares
  `tracked_only`. Project exports read each subset from `images/<subset>/`, and an empty label is a `label` loss. Points, ellipses, cuboids, masks, skeletons and rotated boxes
  are `label` losses; attribute values, `occluded`, `z_order`, `group_id` and a non-default `subset` are
  `attribute` losses. Documents are parsed with the standard library, a `DOCTYPE` or entity declaration is refused,
  and malformed input is refused by file and line (#1171).
- **MOTChallenge sequences, in and out.** A `mot` importer reads MOT16/17/20 sequences - every directory with a
  `seqinfo.ini`, its frames `<imDir>/<frame:06d><imExt>`, `gt/gt.txt` boxes and an optional `gt/labels.txt`
  class table - as image sequences whose positive ids become tracks scoped to their sequence. A missing frame stays
  a gap, `conf` `0` rows and box visibility are declared losses, a non-positive id keeps its box untracked, a
  fractional `conf` becomes the box's confidence, and a malformed row or `seqinfo.ini` refuses the source by file
  and line. A `mot` exporter writes each source a released track observes as `<source-id>/seqinfo.ini`, `img1/`
  and `gt/`, frame numbers from positions and ids from the imported ones, and reports every box no track observes
  dropped through a new optional `tracked_only` exporter declaration. MOTS is not supported until raster masks
  exist (#1170).
- **OpenLane track ids import as tracks.** An import may order its images into sequences; each one holding an
  asset the run creates or labels becomes a new `image_sequence` source with its frame occurrences, and each track
  id in it a track of that source with the id as `external_id`, written in the import's transaction. The
  `openlane-2d` importer reads every `segment-*` directory of numbered documents as a sequence ordered by frame
  timestamp and each lane's `track_id` as its track, so a track id is no longer an `attribute` loss there; one
  outside a sequence, or that a track cannot hold, still is. The same id in two segments or two imports is two
  tracks. A track observes 2D labels only, so nuScenes' `instance_token` stays a declared loss. The plan reports
  `sequences` and `tracks`, the run `source_ids` and `tracks_written` (#1182).
- **Release manifests carry tracks.** `MANIFEST_VERSION` is 7: a release lists every track observing an
  annotation it copies - `id`, `source_id`, `label_class`, `external_id` - with only the observations whose
  asset and annotation it holds, each as `position`, `timestamp`, `asset_id` and `annotation_id`, ordered by
  position and never by when it was recorded; tracks sort by source, first position and id, so publishing twice
  still agrees byte for byte. `tracks` is omitted when nothing in the release is observed, so an untracked
  release keeps the version and the hash it had, and every published manifest reads unchanged (#1181).
- **Tracks.** A `Track(id, source_id, label_class, external_id?)` follows one object through a video
  source as a set of observations, each naming a frame occurrence and an existing annotation on that
  occurrence's asset; `Annotation` gains no field. `TrackService` creates, observes, unobserves,
  changes a class (rewriting every observed annotation atomically, or refusing), merges, splits and
  deletes - with or without the annotations - and derives a track's status in a batch from its observed
  assets' progress, storing none. Every write but creation acts through a job and is refused unless that
  job may write every observation it touches, so a job holding part of a track cannot restructure the
  rest. Twelve new error codes; REST routes under `/sources/{id}/tracks`, `/tracks/{id}` and
  `/jobs/{id}/tracks/{track_id}`, `GET /sources/{id}/occurrences`, a `visionset track` command group and
  ten MCP tools. Migration 25 creates `track` and `track_observation` (#1179).
- **Frame occurrences.** A video import's commit writes one `FrameOccurrence` - `(source_id, position,
  timestamp, asset_id)`, unique on `(source_id, position)` - per committed frame, so two grid positions whose
  bytes deduplicate to one asset are two occurrences of it, and a second import of one clip keeps its own.
  Assets, deduplication and batch membership are unchanged. Migration 24 creates the table and backfills each
  video frame's first-seen position; positions an earlier import deduplicated away were never recorded and are
  not invented (#1178).
- **`fill` and `center_crop` resize strategies.** `fill` scales a recipe's images to cover the size and crops the
  overflow, centred; `center_crop` cuts a centred window at the source's own scale and pads an axis the source is
  too small to fill. A box or polygon is clipped to the canvas - a polygon cut into pieces keeps its largest -
  and a label left with under half its area is dropped. Cut-down labels are reported degraded and cut-away ones
  dropped, in the compatibility report - in rows of their own, marked by the new `cropped_by` field on a class
  row - and in the export report's `preprocessing` block (`dropped_annotations`, `clipped_annotations`); either
  needs `allow_lossy`, and the refusal carries the format's and the crop's loss in one report, before anything
  is written. Both strategies refuse a polyline with `PreprocessingStepUnsupportedGeometry`; `canvas_fit` is the
  shared arithmetic the geometry transform and the Pillow driver read (#786).
- **A split recipe can keep a group in one fold.** `SplitRecipe.group_by="group_label"` (REST `split.group_by`,
  CLI `release publish --group-by group_label`, MCP `publish_release`) cuts by the group label an importer wrote on
  each asset instead of by asset, so a group never straddles train, val and test. The fractions then count groups,
  so fold sizes are approximate; an asset with no label is still cut on its own. Opt-in: a recipe that does not
  group omits the key, so every existing recipe, split and manifest keeps its bytes. The nuScenes import writes each
  keyframe's scene name as its group label (an asset field, migration 23), and a release holding a labelled asset
  is written as manifest version 6. On `v1.0-mini` under `0.8/0.1/0.1` (seed 0), a per-asset split puts every one of the 10
  scenes in more than one fold; a grouped one puts none. Frames cut from a video clip are still split per asset
  (#1147).
- **`GET /geometries`, the geometries a class may declare.** A read-only catalog generated from the kernel's
  `IMPLEMENTED_GEOMETRIES`. The schema editor's class sheet and the annotator's add-a-class dialog read their
  shape picker from it instead of a hard-coded list; while it loads, or if the read fails, the picker is
  disabled and a failure is shown with a retry (#1128).
- **A `darknet` export dialect.** Writes `obj.data`, `obj.names`, `train.txt` and `valid.txt` over the shared
  images-and-labels layout, with `yolov4` as its target (#787).
- **Camera calibration per source, with a per-asset override.** Intrinsics, extrinsics and optional `plumb_bob`
  distortion are stored on a source and can be overridden on an asset (migration 21), over REST
  (`GET/PUT/DELETE .../calibration` on a source and on an asset), the CLI (`calibration show`, `set`, `clear`) and
  MCP (`get_calibration`, `set_calibration`, `clear_calibration`) (#1041).
- **The `polyline_3d` geometry.** An ordered path of `[x, y, z]` points in metres in the camera's sensor frame,
  with the polyline's per-vertex visibility and no image-frame bounds check. Every write, import, publish and
  pre-processing preview needs the asset's effective calibration: `CALIBRATION_MISSING` (409) when there is none,
  `CALIBRATION_RESOLUTION_MISMATCH` (422) when it was measured at another size. No export format writes it, so an
  export reports it as lost (#1038).
- **The `cuboid_3d` geometry.** A box in the same sensor frame, in metres: `center`, `size` (`[length, width,
  height]`) and a `yaw` in `[-pi, pi]`, under the same calibration rules as `polyline_3d` (#1045).
- **A read-only 3D overlay on images.** The annotation page projects a frame's `polyline_3d` and `cuboid_3d`
  labels through the asset's effective calibration and draws them under the 2D annotations; they are not
  selectable, edited or saved, and a missing or mismatched calibration draws nothing, with a notice (#1039).
- **The `point_cloud` modality.** A directory of PCD or PLY scans is registered with a declared frame
  (`lidar_flu` or `camera_rdf`) and each scan ingested as one `point_cloud` asset with a top-down thumbnail
  (migration 22; CLI `visionset ingest DIR --point-clouds FRAME`). A `polyline_3d` or `cuboid_3d` on a scan is
  read in that frame and needs no calibration; a `bbox`, `polygon` or `polyline` on one is `INVALID_ANNOTATION`
  (#1046).
- **`GET /projects/{project_id}/assets/{asset_id}/points`.** Serves a stored scan thinned to `max_points`
  (1,000 to 2,000,000, default 500,000) as a little-endian `VSPC` buffer of positions, with intensity and colour
  when the scan has them (#1048).
- **A point-cloud viewer.** On the annotation page a scan opens in a WebGL2 view that orbits about its frame's up
  axis, colours points by height, intensity or the scan's own colour, and draws its `cuboid_3d` and `polyline_3d`
  labels over the points. `@visionset/annotator` exports the scan buffer decoder, the frame axes, the orbit
  camera, the colour ramps and the label geometry from its root, and `PointCloudCanvas` from
  `@visionset/annotator/react` (#1048).
- **Scan sources over REST and MCP.** `POST /projects/{project_id}/sources/point-clouds` takes a multipart upload
  with a `frame`, and the MCP `ingest` tool takes a `frame` to read a directory as scans (#1050).
- **A `kitti` importer.** Reads a KITTI 3D object detection split (`velodyne/*.bin`, `label_2`, `calib`) into
  `point_cloud` assets under a `lidar_flu` source, with each box converted from the camera frame into the lidar
  frame as a `cuboid_3d`; a new `scan` loss kind covers a scan whose points repeat another's (#1049).
- **A `nuscenes` importer and the `lidar_rfu` scan frame.** Reads a nuScenes data root's LIDAR_TOP keyframes
  into `point_cloud` assets under a source declaring the new `lidar_rfu` frame (x right, y forward, z up), with
  each global box moved into the sensor frame through the keyframe's ego pose and calibration as a `cuboid_3d`;
  a box leaning more than 6 degrees is a `label` loss rather than flattened (#1056, #1069).
- **Cuboids are edited on a point-cloud scan.** An Edit mode on the scan view draws, moves, resizes and
  turns a `cuboid_3d` in the scan's declared frame and saves it with the frame's other work; it is disabled,
  with the reason, on a scan whose source declares no frame or a frame open for viewing only (#1070).
- **A top-down view for editing cuboids.** In Edit, an orthographic top-down view beside the perspective one
  follows its centre and drives the same editor: draw a footprint, move a box, pull a side face, or turn its yaw
  with a handle on the heading, and the other view follows while the drag is under way (#1071).
- **Point-cloud scans are uploaded from the browser.** `.pcd` and `.ply` files dropped on the ingest screen
  register a point-cloud source in a frame chosen there (`lidar_flu`, `camera_rdf` or `lidar_rfu`, with no
  default) and ingest into a batch; a drop that mixes scans with other files is refused on the screen (#1057).
- **Polylines are edited on a point-cloud scan.** In Edit, a polyline tool places `polyline_3d` vertices on the
  ground plane; Enter or a double-click finishes the line and Escape cancels it. A vertex of the selected
  polyline is dragged along the ground, a click on its segment inserts a vertex, alt-click removes one (never
  below two), and Delete removes the label; an edit that would leave every vertex in one place is refused.
  Vertex visibility is not editable on a scan: a new polyline leaves it out, so it stays unknown, and an imported
  polyline keeps its declared visibility, with an inserted vertex recorded as unlabeled (#1065).
- **Scan polyline vertices snap to the scan's height.** Placing, inserting or dragging a `polyline_3d` vertex
  takes the height of the scan point nearest the pointer on screen within 10 px, preferring the point nearest
  the eye, in the perspective and the top-down view; the vertex keeps the pointer's place, and falls back to the
  ground plane (or, when dragged, its own height) where no point is that close (#1082).
- **`BatchOut.modalities`.** A batch lists the modalities of the assets it holds, sorted and empty only for an
  empty batch, read in one aggregate per project; the MCP batch tools and `visionset batch … --json` carry it
  too. The UI names a batch's assets from it (*12 scans*, or *12 assets* for a batch holding images and scans)
  instead of guessing from the project's sources with one `/assets?limit=1` request per batch (#1111).
- **The schema editor offers `cuboid_3d` and `polyline_3d`.** *Drawn as* lists **3D box** and **3D polyline**
  beside the four image shapes, so a class the scan editor can draw is created in the browser; one class may
  declare image and scan shapes together (#1092).
- **The exporter port hands a plugin the release's split `assignment`.** Cut once over the whole frozen
  manifest; `folds_of(manifest, assignment)` places assets by it. `supported_modalities` is optional on the
  port (read through `supported_modalities_of`), so a plugin declaring none is discovered and writes images
  (#1111).
- **A `kitti` exporter, the first format that writes 3D.** Writes a release's scans as KITTI splits, one per
  fold (`velodyne/*.bin` decoded from the stored PCD, `label_2`, `calib`), and each `cuboid_3d` in the camera
  frame of one fixed calibration written beside every frame: KITTI's nominal lidar-to-camera axes with no
  offset and an identity `R0_rect`. Importing the export returns the same boxes and points; the boxes are not
  in the original sensor's camera frame. Images, `polyline_3d` and tags are reported dropped, a PLY,
  compressed or georeferenced scan is refused by asset, and a pre-processing recipe is refused for an export
  that writes scans (#1122).
- **A dark theme, and a System / Light / Dark control on the rail.** The standalone app follows
  `prefers-color-scheme` (light when the system says nothing) unless the viewer picked Light or Dark, and keeps
  following live system changes while the choice is System. The choice is kept per browser, never on the server,
  and the theme is set before the first paint. Screens only follow `.dark` on `<html>`; a host sets it with
  `ui-core`'s `startTheme` and `setThemePreference` (#1125).

### Changed

- **An empty file is refused as empty.** A 0-byte still is still `UnsupportedMedia` (`unsupported` in an ingest
  report), now with the reason `the file is empty (0 bytes)` instead of `not a recognizable image`. New tests hold that
  a JPEG or PNG cut in its header, in its pixel data or at half is refused with no asset and no blob; that a folder of
  good, corrupt, empty and unsupported files keeps exactly the good ones; what a run that fails partway leaves, and
  that resuming it converges; that an asset's content hash names its stored bytes through release and export; and
  that REST, the CLI and MCP report the same refusals. [Ingest](docs/content/ingest.md#what-a-run-that-fails-partway-leaves)
  now states what each interrupted step leaves, and [the threat model](docs/content/security.md#untrusted-imports-and-media)
  states the pixel cap and that a chunked upload's spool has no server-side cap.
- **A split keeps identical bytes in one fold, and the manifest carries the recipe.** Assets holding the same content
  now always share a fold, with or without `group_by`, and with it duplicates join labelled groups transitively: a
  copy of one scene's frame under another scene's label makes the two scenes one unit. The fractions count these units.
  A release published with a recipe is written as manifest version 13 with `split` inside it, so the hash pins the
  folds; a release without one keeps the version and the hash it had, and a build that predates 13 refuses the new
  documents. `assignment`, `split_report` and exports cut by the manifest's recipe, so a row edited afterwards moves no
  fold, and `verify` reports a row whose recipe disagrees in `cache_mismatches`. That check covers only a release
  published with a recipe under this build: a release published without one keeps its older manifest, so a recipe
  written onto its row afterwards is not detected and is used by `assignment` and exports. Two releases of one dataset under two
  recipes no longer share a manifest. A dataset holding exact duplicates, re-cut from a manifest published before
  version 13, can come out with other folds than it did then; publish a new release to pin them (#1315).
- **An empty project's Overview leads with the classes.** Its three steps now run *Define classes*, *Add images*,
  *Label the first batch*: the classes are the step a new project is on, and Add images, still open from the start,
  says both orders work and becomes the current step once the classes are in. The invitation `ingest-first` is
  renamed `schema-first`.
- **A recipe is written on one page, beside what it makes.** The recipe dialog's three steps (*Name and model*,
  *Resize*, *Augmentation*) with Previous and Next are now one 47.5 rem page: the name and model in a strip, the
  controls on the left — the fit as cards that draw what they do, the size, one row per augmentation with its switch
  at the row's end and brightness's amount inside its row, and the variants as a choice of one to eight — and on the
  right a preview of the release's first training image through the draft (`POST /preprocessing-preview`) with a tab
  per variant, and the images the recipe writes for that release: every asset once and each training asset once
  more per variant, read from its folds (`GET /releases/{id}/assignment`). With no release, no split or no picture,
  the pane draws the fit and says only what is true. Narrower than 40 rem the right pane drops under the controls.
  The bar is *Cancel* and the save, and Enter in a field saves. The counts are a stopgap until the server assesses
  a recipe (#1279). No wire change (#1277).
- **The browser's lossy-export consent counts the assets left out whole.** The sentence above the "Export anyway"
  tick box was built from the report's `classes` only, so a release whose loss was untagged pictures or a modality
  the format cannot write named no count. It now adds one sentence per dropped modality, naming it with its asset
  and annotation counts, and one for `untagged_assets` - *12 assets carry no tag and would be left out.* (#1229).
- **A repeated frame in an image sequence keeps its labels.** A sequence frame whose bytes repeat an earlier image
  was already an occurrence of that image's asset, but its labels were dropped as an `image` loss, so a track over
  static or duplicated frames lost those positions. Its labels now land on the shared asset: each tracked label as
  an annotation of its own, so the track observes every occurrence, and an untracked one only when the asset does
  not already carry an equal label. A fully static clip is one asset with one annotation per tracked label per
  frame. A repeat outside any sequence is still an `image` loss, and re-running the same source still writes
  nothing. A source imported before this change, whose repeated frames' labels were a consented `image` loss, now
  has labels its held assets do not carry, so re-running it is refused with `ASSET_NOT_WRITABLE` (#1197).
- **The annotator returns focus to its view through a handle, not a DOM lookup.** `AnnotatorView` gains `focus()`,
  and `PointCloudCanvas` takes a `viewRef` whose `PointCloudView.focus()` does the same for a scan view; each leaves
  focus alone when it is already inside the view. The object panel, the frame gallery and the suggest bar call an
  `onReturnFocus` the page wires to the active view, instead of looking the view up by test id. Closing the frame
  gallery on a scan now hands the keyboard to the perspective view. The showcase uses the same handle, and
  `keepCanvasFocus` from `@visionset/ui-core` in place of its own copy (#1130).
- **A label write reads each asset once, not once per label.** The checks an import, `add`, `update` and
  `enter_unreviewed` run on every label read the label's asset, and its source for a 3D label, from the store each
  time; they now read each once per call. On the nuScenes mini split (404 keyframes, 18,538 boxes) the import's
  final transaction falls from about 9.3 to 5.1 seconds and the whole commit from about 15.3 to 11.2 (medians of
  three runs). Every refusal, its message and the position it blames are unchanged (#1148).
- **A batch of labels is inserted with one flush, not one per label.** The `Repository` port gains `add_many`,
  which reads which ids are taken for the whole batch at once, flushes every row together and then writes their
  children. An import, `add` and `enter_unreviewed` store their labels through it. On the nuScenes mini split
  (404 keyframes, 18,538 boxes) the import's final transaction falls from about 5.2 to 1.5 seconds and the whole
  commit from about 11.2 to 7.5 (medians of three runs). A duplicate id, in the store or within the batch, is
  still `EntityAlreadyExists` and a constraint failure still `ConstraintViolated`; a duplicate is now refused
  before any row of the batch is written (#1153).
- **The tilt tolerance is 6 degrees, not 5.** Run on the real nuScenes mini split (404 keyframes, 18,538 boxes), the
  pose chain reproduces nuScenes' own `num_lidar_pts` for every box. The tilt is the sensor's against the world and is
  the same for every box in a frame; it reaches 5.8 degrees, so five refused 27 frames and every label in them (495
  boxes, 2.7%), while six keeps them. Both importers share the constant (#1069).
- **The scan view follows the page theme.** The point-cloud view and the scan preview's legend and swatches draw
  on the ramps for the theme set by `.dark` on `<html>`, and the selection and drawing highlight is read again
  when that class changes, so a live switch recolours an open scan. `PointCloudCanvas` takes an optional `theme`
  (`light` when absent); without `.dark` nothing changes (#1124).
- **Release manifests gain versions 4 and 5.** A release holding a 3D label is written as manifest version 4, with
  the asset's `calibration` embedded beside it (#1038); a release holding a scan is written as version 5, whose
  assets record `modality`, their `point_cloud` metadata and the source's `frame` (#1046). Both keys are omitted
  where they do not apply, so a release of 2D images is still written as version 3 with the bytes and hash it had;
  an older build refuses a manifest that carries either.
- **`@visionset/annotator` is headless at its root; the React adapter moved to `@visionset/annotator/react`.**
  Importing the root no longer pulls in `react`, so the optional peer is genuinely optional. Breaking for
  anything that imported a React adapter name (`AnnotatorCanvas`, `useAnnotatorSnapshot`, `classColor`, …)
  from the root: import it from `@visionset/annotator/react` instead (#843).
- **`@visionset/annotator`: one place for scan cuboid maths, and one rule for the root's point-cloud exports.**
  `pointcloud/cuboid` now owns `upAxis`, `standingCuboid` and `cuboidCorners3D`, which the drawn labels, the
  handle overlay and the editor share. `boundsOf` and `framingBounds` take the sample's `origin` and always
  return scan-frame bounds. The root exports everything a point-cloud module exports (adding `zoomAt`,
  `perspective`, `lookAt`, `multiply`, the remaining `POINT_*` buffer constants, `rampRange` among others),
  except the vector arithmetic and the snap grid. The scan legend reads the ramp's ends from `rampRange`, the
  same percentiles the canvas coloured with (#1112).
- **Annotator: one disabled-with-reason pattern for the scan controls.** Edit, the draw tools, colour by and the
  labels toggle carry `aria-disabled` and their reason on the control itself, as Finish job on an editable page
  already did, so a withheld tool adds no tab stop inside its tool group and stays reachable by arrow key and
  hover. The keep-focus-on-canvas handler is one shared helper (#1112).
- **Refusals about assets say "asset", not "frame".** `ASSET_NOT_WRITABLE`, `JOB_NOT_COMPLETE`, `ASSET_NOT_IN_JOB`,
  `ASSET_NOT_IN_DATASET`, `ASSET_NOT_IN_BATCH`, `ASSET_NOT_FOUND`, `ANNOTATION_GEOMETRY_OUT_OF_BOUNDS`, `EMPTY_BATCH`
  and `EMPTY_RELEASE` read the same for a frame and a scan, and no longer collide with a scan's coordinate frame
  (#1113).
- **`@visionset/annotator`: the scan editor's chords are one table.** `SCAN_KEY_BINDINGS` lists every chord
  `scanKeyIntent` answers, and `?` is one of them (intent `help`) (#1113).
- **A batch declares `complete` only once every asset is settled.** `allowed_actions` on a batch now applies the
  `SETTLED_PROGRESS` condition a job's `complete` already applied, read from the batch's own progress tally, and
  REST, the CLI and MCP all publish the same answer. The batch panel's *Complete* follows the declaration alone
  (withheld, with its count, until it is declared) (#1112).
- **Finishing a batch is one kernel transaction.** `BatchService.finish` completes every job not yet `completed`
  (starting a `pending` one first) and then the batch, all or nothing, and only while the batch declares
  `complete`; an asset reopened while it runs refuses the whole call and moves no job. It is `POST
  /batches/{id}/finish` (answering the batch and `jobs_completed`), `visionset batch finish [--promote]` and the MCP
  tool `finish_batch`, with the same refusals on each: `BATCH_NOT_COMPLETE` for an unsettled asset,
  `INVALID_TRANSITION` outside `in_annotation`. The batch panel's *Complete* sends that one request instead of a
  request per job (#1127).
- **Test fixtures no longer declare an open batch's `complete` by default.** The ui-core and e2e transcriptions of
  a batch's actions require `settled` for an `in_annotation` batch, and every fixture derives it from the progress
  it stubs (#1129).

### Removed

- **`nearestSegment`, `cuboidFromScanCorners` and `scanCuboidCorners` from `@visionset/annotator`.** None had a
  caller; `cuboidCorners3D` replaces `scanCuboidCorners` with the same corners (#1112).
- **`BatchSummary`, `BatchSummaryItem` and `BatchSummaryProps` from `@visionset/ui-core`.** Unused outside the
  styleguide; `BatchPhase` is still exported (#1112).

### Fixed

- **A full disk and a refused write are no longer reported as a corrupt workspace.** Disk full (`SQLITE_FULL`, or
  `ENOSPC` while storing a blob, writing an export or staging an upload) answers the new `WORKSPACE_DISK_FULL`, and a
  permission or read-only failure answers `WORKSPACE_NOT_WRITABLE`. Each carries a message that says what to do and
  names the part of the workspace, never a path; both are a `500` on REST, one line and exit 1 in the CLI, and an
  error envelope in MCP, and a job that hits one ends `failed` with that reason instead of a raw errno.
  `docs/content/persistence.md` no longer says disk full is corruption and gains the recovery steps.
- **Opening a workspace from a later VisionSet no longer writes to it before refusing.** `initialize()` now reads the
  version stamp and raises `WORKSPACE_FORMAT_TOO_NEW` before it switches the journal mode, so a too-new file still in rollback-journal mode is
  refused unchanged. A file already in WAL mode with leftover `-wal` content is checkpointed by the stamp read.
- **A server removes the temporary files a killed process left behind.** At startup it deletes stale blob temp files
  and `.tmp-` export staging directories, archives and retired directories, only those whose names are exactly what
  the writers create and only after 24 hours without a change. A `.old` directory left by a kill between an export's
  two renames, with no directory at the final path, is renamed back instead of deleted. Final blobs, uploads and published exports are never
  touched.
- **The docs now say a workspace is served by one server process.** A second server's startup fails the first one's
  running jobs; `docs/content/workspaces.md` states this and what to do. No lock was added.

- **`check_export` says when `export_release` will ask for consent.** A format that declares itself lossy answered
  `compatible: true` over a release it carries whole, and `export_release` then refused with
  `LOSSY_EXPORT_NOT_CONSENTED`. The report now carries `consent_required` (`format_is_lossy or not compatible`),
  the one field the export's gate reads, on the SDK, REST, CLI and MCP. `compatible` keeps meaning the release
  verdict and `format_is_lossy` stays; a test holds the check to the gate for every installed format.
- **An export is published whole or not at all, and a crashed ingest no longer queues a failing retry.** The export
  job built into `exports/<release>/<format>/` and wrote the zip in place, so a crash left a truncated archive at the
  path the job result named and two exports of one release and format overwrote each other. It now builds into a
  `.tmp-` sibling, swaps the directory in and renames the zip into place last: the zip a job names is always whole,
  and a failed run leaves the previous export. Concurrent runs each leave a whole zip. A `.tmp-` directory left by a
  killed process is never served. Separately, the orphan sweep re-queued `ingest.resume`, which `resume` refuses for
  a run stuck at `running`; that job is no longer idempotent, so a crash leaves one failed job and the run at
  `running` as evidence, and the remedy stays ingesting the source again.
- **`visionset mcp` no longer imports from the working directory.** Its child ran as `python -m`, which puts the
  current directory first on the import path, so a project containing `mcp/` or `visionset/` ran its own code in the
  server. The child now runs with `-P`.
- **`dota` keeps small hand-drawn boxes on whole pixels.** A row spelling `76.0` was read as precise to a tenth, so a
  box too small to judge by shape could stray 0.1 pixels from its nearest rectangle, and 5.90% of DOTA v1.5's train
  and val rows were refused, most of them vehicles under 8 pixels. `dota` now reads the precision from significant
  digits, and both `dota` and `yolo-obb` keep a small box whose corners lie within two units of that precision per
  axis, up from one; on DOTA v1.5 that refuses 0.44%. Every kept fit is still a `geometry` loss, and the sixth-of-the-
  shorter-side test is unchanged (#1208).
- **The recipe dialog fits its controls at every width.** The steps were a fixed 22 rem, so on a phone the
  *Fit* options *Letterbox* and *Original* were clipped, the common sizes were squeezed into 42 px cells at the
  small type size, and the *Resize* drawing's card ran 8 px past the dialog's edge. The dialog is never wider than
  the window less 2 rem, no option is narrower than its label, and nothing runs past the dialog's edge; Crop is
  drawn clearly larger than Fill, so the two fits read apart. A Chromium check in `frontend/app/e2e/dataset.spec.ts`
  now holds this at 1440 and 390 px, with every augmentation on: no element past the dialog's right edge, no toggle
  option whose label overflows it, and every augmentation switch on one right edge (#1277).
- **A mask is decoded once per write and not again on read.** Writing a `mask` annotation decoded its counts about
  six times, plus once more for every mask already on the asset; reading one back decoded it twice. A write now
  decodes the new mask once, and a mask read back from the workspace store is trusted as the canonical form the
  write stored. What is accepted and refused, and the wire form, are unchanged (#1214).
- **A YOLO-family export of a release holding only point-cloud scans no longer stops with an `IndexError`.**
  With every asset dropped by modality, `darknet`, `ultralytics`, `yolo-obb` and `yolov5-yaml` read the first of no
  folds while naming the `train` split. They now write nothing and the export report carries the dropped-modality row,
  as `mot` and `cvat-video` do (#1232).
- **A replacing pre-label run no longer deletes labels another open batch confirmed.** A frame may sit in several
  open batches at once, and a run with `replace_model_labels` in one of them deleted the labels a person had just
  confirmed in another, which then completed and promoted labels nobody judged. The run now passes over, and
  `enter_unreviewed` refuses, a frame a person moved to `annotated`, `review_pending` or `accepted` in any other
  batch, open or completed; a state seeded at approval counts only once its batch completes. The job's own earlier
  model labels stay replaceable only when they were written after every such confirmation, so labels another batch
  confirmed after this job wrote them are protected too. Reading the confirmations is now one query over the
  superseded frames instead of a walk through every batch holding them (#1212).
- **A replacing pre-label run no longer deletes labels a completed batch confirmed.** A frame settled `annotated`
  or `accepted` in a completed batch, promoted or not, reopens `pre_labeled` in a later batch because its labels
  are all a model's; a run with `replace_model_labels` now passes it over and `enter_unreviewed` refuses it, as both
  already did for a frame in the dataset, so those labels and the track observations on them survive; the entry
  above extends this to batches still open and narrows when the same job's own earlier labels stay replaceable.
  The run outcome, `pre_label_run`, the CLI summary, the MCP outcome and the MLflow metrics carry a new
  `assets_protected` count, and the Pre-label dialog reports it (#1211).
- **A suggestion answer that arrives after Escape or a class change no longer repaints the discarded preview**,
  and `↵` pressed while a suggestion is still being asked no longer moves to the next frame.
- **A scan's annotation page carries no 2D chrome and says "scan" throughout.** The 2D tool bar, the empty tool
  rail and the 2D canvas hint are gone on a scan, and Keyboard shortcuts (and `?` from the scan view) open a list
  read from the scan editor's own key table instead of the 2D sheet. The island, the job's progress, the review
  move, Skip and Un-skip, Finish job, the finished-job banner and toast, and the skipped notice name scans, not
  frames or assets (#1113).
- **A failed request for a scan's source is reported as a failure.** The stage shows the refusal with a retry,
  Edit says the source could not be read, and the summary says the frame is unknown, instead of claiming the
  source declares no frame; while the source is read, Edit carries that reason rather than a bare disabled
  control (#1113).

- **Polyline vertex snapping on a scan with stray or non-finite points.** A point with a non-finite coordinate no
  longer displaces a real point from the snap grid or stops every snap, and one far stray return no longer
  coarsens the grid's cells (#1112).

- **A scan cuboid's far-side face handles are neither drawn nor grabbable.** In the perspective view a selected
  box offers a handle only on each face turned towards the camera, so a press can no longer push a face through
  the box; the overlay and the hit test share that one test. The top-down view still offers all four side faces.
  Occlusion by the points or by other boxes is not tested (#1086).
- **A new scan cuboid starts along its drag, not at yaw 0.** The footprint drag now sets one edge: its length is
  the box's length and its direction the box's yaw, in the declared frame's axes. The width is then set across
  it with the pointer and a click or Enter, before the height as before. A drag shorter than 5 cm draws nothing
  (#1087).
- **The scan top-down view zooms about the pointer.** The wheel keeps the ground point under the pointer where
  it is, zooming in and out and at the zoom's limits; the perspective view still zooms about its centre (#1088).
- **Every edit to a scan's labels is autosaved.** The autosave now waits on the frame's image and scan documents
  together, so a second and later cuboid or polyline edit on a frame saves without `mod+s`, and a box or polyline
  being drawn, or a drag in the scan editor, holds the save (`data-autosave="held"`) as a 2D gesture does (#1110).
- **The island no longer covers a scan's view controls.** Colour by, the labels toggle and reset view share one
  bottom row with the island, beside it where the stage is wide enough and stacked above it where it is not, in
  View and in Edit; in Edit the top-down view keeps its foot clear of that row, so none of its handles sit under
  it (#1110).
- **One undo and redo on a scan.** The island's buttons and `mod+z` / `mod+shift+z` send the same undo: while a
  label is drawn it steps the draft back (the last polyline vertex, the height to the width, the width to
  nothing) and leaves the history alone, and redo does nothing; mid-drag both discard the drag first. On a scan the
  island's undo and redo name the step they take (`Undo move vehicle`), and the Edit strip's duplicate undo and redo
  buttons are removed (#1110).
- **Scan gestures end cleanly.** A drag whose label was changed underneath it, by an undo taken outside the editor
  or a delete from the panel, ends without writing anything instead of rebuilding the label from where the drag
  began, while a change to another label or to the selection leaves the drag going; a cuboid's width and height
  are taken from the click that sets them rather than the last hover, so tap and pen drawing work; a lost pointer
  capture ends the drag as a cancel, and a press with the same pointer ends a stale one; the orthographic view's
  near plane and its picking rays share one standoff, so what is drawn above the eye can be picked (#1110).
- **The scan view's chrome no longer sits under the status tag and object count.** The points summary and the
  Edit strip start below them, so at the 768 px floor the object count no longer covers the strip, and with the
  views side by side the object count keeps to the perspective view (#1088).
- **The ingest refusal for a video or a single file names point-cloud scans.** The CLI's `ingest` and the MCP
  `ingest` tool, handed something that is not a directory, now say they take a directory of still images or of
  point-cloud scans (`--point-clouds` on the CLI, `frame` on MCP) before pointing a video at the browser import
  (#1068).
- **The point-cloud e2e spec fails in CI when WebGL2 is missing.** The `annotator e2e (chromium)` job sets
  `VISIONSET_REQUIRE_WEBGL=1`, so a runner without a WebGL2 context fails those tests instead of skipping them
  (#1068).
- **Scan batches are counted in scans.** On a batch of point-cloud scans, the Overview's batch row ("1 scan",
  "N scans") and its sheet ("Scans"), the batch-delete dialog and the Complete button's line ("N scans still to
  annotate or skip") no longer say images or frames; image batches keep their wording. The delete dialog's count
  is singular for one (#1090).
- **Project-wide counts say assets, not images.** The Overview's *Assets* card and its context lines, the
  auto-label line and tooltip ("N assets have no labels yet", "1 asset has no labels yet"), the Projects list's
  *Assets* column, footer, *No assets* status, tooltips and sort label, the Home project rows and the project
  delete confirmation count a project's assets in one neutral noun, whatever kinds of media the project holds
  (#1098).
- **The Dataset screen counts assets, not images.** Its *Assets* KPI, the *N of M assets* and *N assets without
  labels* lines, *per asset*, the status line, the version history's gains, the release wall's notes and empty
  states, and the class readout (*N on M assets*, shared with the Overview's Classes card) use the neutral noun, so
  a scan dataset no longer reads as images. A single member is named by its kind (*No labels on this scan*, the
  removal dialog) (#1100).
- **Scan editing follow-ups.** After a cuboid footprint drag, focus moves to the perspective view and the height
  hint says Enter or a click finishes it; a click on an objects-panel row no longer takes keyboard focus off the
  view, in 2D and on scans; the editor's breadcrumb counts a scan job in scans ("Job · 1 scan", "Job · N scans")
  rather than frames; a `CALIBRATION_IN_USE` refusal shows a browser-worded message.
- **Replacing a calibration that 3D labels were drawn against is refused.** Setting a source's calibration, or
  an asset's override, to a different value - including a first override other than the source calibration the
  asset inherits - and clearing an override onto a different source calibration now answer `CALIBRATION_IN_USE`
  (409) while an asset it applies to holds a `cuboid_3d` or `polyline_3d` label, on every surface, instead of
  silently re-reading those labels against the new camera. Setting the identical calibration again changes
  nothing, and a first calibration where none applied, or a change nothing depends on, is still accepted (#1067).
- **A georeferenced scan keeps its precision on the `points` wire.** Positions are sent relative to an origin:
  each axis whose median point lies 8,192 or more from zero is offset by that median, rounded to a whole unit,
  and the `VSPC` buffer carries it as f64 `x, y, z` after the header under flag bit 2. A scan near zero has no
  origin and its buffer is unchanged. The viewer keeps labels and the camera in the scan's frame and subtracts the origin, in
  doubles, only from what it draws; cuboid and polyline segments are built in doubles (#1068).
- **The `points` route decodes a scan once per budget.** The decoded sample is cached per open workspace, keyed
  by the asset's content hash and the budget, bounded at 128 MiB with the least recently used dropped first;
  concurrent requests for the same uncached sample decode once (#1068).
- **An export writes the folds its release reports.** A release holding images and scans was re-cut by an image
  format over the images alone, so its folds differed from `GET /releases/{id}/assignment` and an augmented
  variant of a train image could land in `val` or `test` (#1111).
- **An image export no longer refuses over a missing scan blob**, and a class whose labels sit only on a dropped
  modality says so in its zero-count report row (#1111).
- **Declaring another frame for a point-cloud source redraws its scan previews.** The same transaction drops
  them for the thumbnail backfill to draw again, and a scan's thumbnail is served `private, no-cache` with its
  hash as the `ETag` (304 on a match) rather than as immutable at an unchanged URL (#1111).
- **The `points` route decodes a scan once for every budget, faster and in less memory.** Every budget is thinned
  from the scan's stride-1 sample, byte for byte as before; concurrent requests share one decode and at most two
  scans decode at once. A 2-million-point binary PCD now samples in about 1 s instead of about 4.5 s, and three
  concurrent budgets of it in under 4 s and about 0.4 GB peak instead of 17 s or more and 0.64 GB. The route
  sends an `ETag` of content hash, budget and build, and answers 304 before reading the scan (#1111).
- **A PLY's elements before its vertices are bounded by its vertices.** An element of empty lists ahead of one
  vertex is refused at once instead of being walked for half a minute; the bytes skipped count toward the
  point-data limit (#1111).
- **KITTI refuses a calibration tilted more than 6 degrees**, the nuScenes tolerance, as a `label` loss per box
  instead of flattening it silently (#1111).
- **An import re-checks every labelled scan's frame inside its commit**, so a frame declared again while its
  blobs were stored refuses the import; the refusal of an import into a directory declaring another frame says
  it stands even while no scan there holds a label (#1111).
- **A PCD colour field not four bytes wide is no longer listed in a scan's `fields`**, and two upload parts
  under one filename are named by content rather than arrival order (#1111).
- **Annotator: Finish job on a read-only page, and the header at 768 px.** On a read-only page Finish job is
  natively `disabled`, and its reason stays reachable by hover and keyboard focus on a wrapper around it. Below a
  56rem header the job progress drops its bar (the count stays) and the save state shows its icon alone (`Not
  saved` keeps its word), so the breadcrumb keeps the batch name readable at the 768 px viewport floor (#1063).

## [0.0.1b4] — 2026-09-15

### Changed

- **Video is imported in the browser, and this process no longer decodes one at all.** A clip is
  demuxed and decoded where it already lives - the browser, with its own `WebCodecs` support, via
  the new `@visionset/media` package - and only JPEG frames and the provenance describing them ever
  reach the server. The clip itself is never uploaded. That replaces the whole server-side path:
  `POST /projects/{id}/sources/video` is gone and a `VIDEO` source is now opened through a session
  with a middle to it -

  ```
  POST   /projects/{project_id}/video-imports    declare the clip, open the session
  GET    /video-imports/{import_id}              the session's progress
  POST   /video-imports/{import_id}/frames       stage a bounded chunk of frames (multipart)
  POST   /video-imports/{import_id}/commit       every expected frame arrived → the batch
  DELETE /video-imports/{import_id}              throw the session away
  ```

  The invariant the session exists for: **nothing staged is a project asset before `commit`**. A
  closed tab, a crashed decoder or an aborted import adds no asset and no batch to the project,
  where a half-finished server-side extraction used to leave frames in a batch and a report
  explaining the rest. `commit` refuses with `VIDEO_IMPORT_INCOMPLETE` until every expected
  ordinal has arrived, is idempotent, and answers the batch it made; `FRAME_CONTENT_CONFLICT`,
  `FRAME_ORDINAL_OUT_OF_RANGE`, `FRAME_TIMESTAMP_OFF_GRID`, `VIDEO_IMPORT_NOT_FOUND` and
  `VIDEO_IMPORT_NOT_OPEN` are the session's other refusals — the timestamp a frame declares must
  be its ordinal's own grid point, which the server derives rather than takes on trust. Opening a
  session is bounded as well as gated: a *selected cut* holding more frames than one session may
  stage is `VIDEO_IMPORT_TOO_LARGE` — counted over the canonical ranges, so narrowing a selection
  genuinely lifts it — a project already holding the
  most open sessions it may is `TOO_MANY_OPEN_VIDEO_IMPORTS`, and `start` sweeps sessions nothing
  has touched for a day — deleting each through its source, so the `VIDEO` source it declared goes
  with it. A frame must also decode to the geometry the session declared, the clip's size after
  `scale_percent`, rather than merely agree with its own descriptor - and a part heavier than that
  geometry's own raster is refused off its weight before anything decodes it, since
  `FRAMES_PER_REQUEST` bounds how many parts a request carries and never how big one is. Frame
  parts are streamed from the handle the server already spooled rather than read whole. Workspace format version 19
  adds the `video_import` and `video_import_frame` tables.

  A `VIDEO` source's locator is now an opaque `video-import:<uuid4>`, so importing the same clip
  twice creates two sources rather than deduplicating onto one; content addressing still collapses
  identical frames into one asset. `VideoProvenance` gains `policy_version` and `materializer`, so
  which sampling rules and which decoder produced a set of frames is legible in the data.

  In the browser, the ingest screen picks between `ImageIngestFlow` and `VideoImportFlow` by the
  chosen file's kind. A clip is inspected locally **before** anything is registered - container,
  codec, size, duration and source rate, or one of a closed set of refusals naming why this
  browser will not decode it - and the import shows materialized against expected frames with a
  Cancel that costs nothing, because nothing has landed yet.

- **`ffmpeg` is no longer a prerequisite for anything.** It is not installed, not shipped, not
  pinned and not documented as a dependency, and the `MediaToolUnavailable` error it was the only
  cause of is gone with it. A machine with no media binary at all now does everything VisionSet does, video included. There
  is deliberately **no fallback decoder**: a browser that cannot decode a codec says so, in the
  browser, rather than handing the file to a server that would have decoded it instead. A gate,
  `tests/scripts/no_server_video_decode.test.mjs`, refuses the reintroduction.

### Removed

- **`POST /projects/{id}/sources/video`.** There is no route that takes a video file.

- **The CLI's video path.** `visionset ingest` takes a directory of still images and only that;
  pointed at a clip it is a usage error (exit 2) naming where video import actually happens.
  `--fps`, `--range` and `--scale` are gone with it.

- **The MCP video path.** No tool in the stdio server decodes video or registers a clip: `ingest`
  takes `project`, `path` and `batch_name`, refuses anything that is not a directory, and there is
  no `register_video_source` and no `extraction_fps` parameter anywhere. A stdio agent has no way
  to perform a browser capability, so nothing stands in for it.

- **Three fields from the wire, all part of the same removal.** `IngestFailureOut.frames_produced`
  and `IngestFailureOut.frames_expected_estimate` are gone, and so is the `IngestFailureKind`
  enum member `"partial"`. They existed for one case - a clip whose bytes ran out part-way through
  a server-side extraction - and there is no longer a decode running inside `IngestService` long
  enough to stop partway. `IngestFailureKind` has two members, `unsupported` and `corrupt`, both a
  total loss for the file they name. **A client branching on `"partial"`, or reading either
  count, must be updated**: the interrupted-import case now surfaces as a `VIDEO_IMPORT_*` refusal
  on a session holding zero assets, not as a batch with a footnote. **Workspace format version 20
  rewrites the reports already on disk**: every entry a previous release wrote carries both retired
  keys, so the model that forbids extras would refuse to read one. The migration strips them, and
  folds a `partial` entry's counts into its `reason` before recording it as `corrupt`, so what a
  damaged clip actually contributed is still legible.

- **`VideoProcessor`, `FfmpegVideoProcessor` and `MediaToolUnavailable`.** The kernel declares no
  video-decoding port at all; the browser-side contract is `VideoMaterializer`.

## [0.0.1b3] — 2026-09-14

### Added

- **Pre-processing: resize and augmentation recipes applied at export.** Part of the
  pre-processing epic (#785). A recipe is a named project resource - at most one resize step
  (`letterbox` or `stretch`) followed by augmentation steps (`hflip`, `brightness_contrast`,
  `rot90`) and a number of variants per train-fold image - served as
  `/projects/{id}/preprocessing-recipes` with a preview at
  `POST /projects/{id}/preprocessing-preview`, `visionset recipe`, and the
  `create_preprocessing_recipe`, `list_preprocessing_recipes`, `get_preprocessing_recipe`,
  `update_preprocessing_recipe` and (behind `--allow-destructive`) `delete_preprocessing_recipe`
  tools. An export names one beside its target - `recipe=` on the
  export and compatibility routes, `visionset export --recipe`, `recipe` on `export_release` and
  `check_export` - and keeps the spec by value: the job carries a snapshot, and the export report
  gains a `preprocessing` block with the spec, its hash, the Pillow version and a mapping from
  every written image to its source. `ExportResult` separates `source_file_count` and
  `augmented_file_count` from the total. Augmented variants are written for the train fold only
  and named `<hash>-aug<k>`; a recipe that augments refuses a release published without a split
  (`AUGMENTATION_REQUIRES_SPLIT`), and a step refuses a geometry it cannot move
  (`PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY`). Workspace format version 17 adds the
  `preprocessing_recipes` table. In the browser, **Pre-processing** is the Dataset section's
  fourth view, between Assets and Releases: the project's recipes as a list, an editor whose
  resize step is preselected from the chosen target's hints, and a preview of three sample
  assets through the export's own path; the Export dialog gains a **Pre-processing recipe**
  control, `None` by default.

- **Export targets: a release is exported for the model it will train.** Part of the
  export-targets epic (#784). Every installed format declares the targets it writes for, and the
  catalog is served on every surface: `GET /export-targets`, `visionset target list` and the
  `list_export_targets` tool, with `FormatOut.targets` naming each format's own. `POST
  /releases/{id}/export` and `GET /releases/{id}/export-compatibility` take `target` beside
  `format`, exactly one of the two; `visionset export --target` and the `target` parameter of
  `export_release` and `check_export` do the same. A target narrows its format to the geometries
  its trainer has a task for - the drop is reported, consented through `allow_lossy`, and honoured
  in the output - and the compatibility report, the export result and the job payload all record
  `target` beside `format`. The target table in `docs/content/releases.md` is generated from the
  catalog by `scripts/export_target_catalog.py`, behind a drift gate. The browser's Export
  dialog chooses a **Target model** rather than a format - the catalog grouped by family, each
  option saying what the model accepts - and its lossy consent names the target and what the
  release would lose to it.

- **A schema version records which kind of work published it** (#368). New nullable
  `provenance` on `AnnotationSchema`: `curated` for a version somebody sat down and designed,
  `annotation` for one that fell out of adding a class part-way through labeling. It gates
  nothing, enters no diff, and two versions differing only in provenance are the same
  contract — it exists so a version history can tell the milestones apart from the runs
  between them.

  Each writer states its own answer, because what makes a version incidental is the *surface*
  it came from and never the size of the change: the browser's Schema tab and
  `visionset schema apply` say `curated`, the annotator's add-class dialog says `annotation`,
  and the MCP tool takes an optional parameter defaulting to `curated`. An SDK caller may say
  nothing.

  Migration 5 (`schema_provenance`) appends the column and `FORMAT_VERSION` becomes 5.
  **Nothing is backfilled and nothing could be** — no build ever recorded which surface
  published a version, so every existing one reads as "nobody said", which a reader groups
  with `curated`. Not to be confused with `Annotation.provenance` (`human` / `model` /
  `import`), which is a different question about a different entity.

- **`⌘/Ctrl + C` and `⌘/Ctrl + V` in the annotator, and the clipboard survives moving to the next
  frame** (#123). Copy the selection, walk forward, paste it — the second half is the point: the
  clipboard is held per *job*, above the per-asset store, because a store carries an undo history
  that must not follow you between frames. It is the annotator's own clipboard, never the system
  one: what is copied is a geometry in that asset's pixel frame, meaningless anywhere else.

  A paste re-mints every id, reads `asset_id` and `schema_version` off the frame it lands on,
  and is **one** undo step however many annotations it carries. It offsets by 20 *screen* pixels
  — v1's number, divided by the live zoom, so the copy is grabbable at a fitted 20% and not
  flung across the pane at 8× — steps further out rather than stacking when a repeat would land
  on the copy before it, and clamps into a smaller frame the way dragging into the edge does,
  keeping the shape rather than flattening it. Pasting a classification tag the frame already
  carries does nothing, so a duplicate cannot reach the kernel's `DUPLICATE_CLASSIFICATION_TAG`.

  Copy is a read and works in a read-only view — carrying a box out of a completed batch is how a
  correction starts; paste is refused there by the engine itself. In a text field both chords stay
  the browser's. See `docs/content/annotations.md`.

- **An embedded job system: work that outlives its request now has a queue, and it survives a
  restart** (#328). The whole background story was 77 lines — a one-worker `ThreadPoolExecutor`
  holding closures in memory, reachable from two lambdas, losing everything queued when the
  server stopped. There is now a `JobQueue` port with a SQLite adapter (a `job` table in the
  workspace's own database, migration 4), a `ProgressReporter` port, and a dispatcher thread in
  the FastAPI lifespan feeding a `spawn` `ProcessPoolExecutor`. No separate worker command:
  `visionset server` still starts everything.

  The claim is one guarded `UPDATE` whose `rowcount` is the answer — the shape
  `set_asset_progress` already uses — so two dispatchers can never hand one job to two workers.
  A row left `running` by a dead server is settled at the next startup, and an idempotent one is
  re-queued as a **new** job so a list shows the crash *and* the recovery. `spawn` is pinned
  rather than defaulted: `fork` is unsafe beside a live pooled SQLite connection.

  Handlers live in a new `visionset.jobs` package — a sibling of `formats` and `wire` — because
  the export handler resolves a format plugin, which the kernel may not import. Two new
  import-linter contracts hold both directions; the second is load-bearing, since a worker that
  imported `visionset.server` would re-execute its module-level `app = create_app()` under
  `spawn`. See `docs/content/background-jobs.md`.

- **`GET /background-jobs`, `/background-jobs/{id}`, `/background-jobs/{id}/cancel` and
  `/background-jobs/{id}/artifact`** (#328). The generic twin of `/ingest-jobs`. Not `/jobs`:
  that prefix has served *annotation* jobs since #29 and two different things wanted the word.
  There is deliberately no `POST` — a generic launch route taking a type and a payload would be
  a remote-code surface, so every launch stays on the resource it is about.

- **`VISIONSET_JOB_WORKERS`, `VISIONSET_JOB_POLL_INTERVAL_S` and
  `VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S`** (#328), through this repository's first
  `pydantic-settings` object. The default is **one** worker, and that is a property of the store
  rather than a cautious guess: SQLite has a single writer and a run writes progress as it goes.

### Deprecated

- **The `yolo` format name.** `ultralytics` is its name now; `yolo` is accepted as an alias for
  this release only and is removed in the next. `visionset export --format yolo` prints a
  deprecation line on stderr and continues, and the browser's export dialog never offers it.

### Changed

- **`yolo` format renamed `ultralytics`.**
  Part of the export-targets epic (#784). The dialect now derives its task from the release -
  segment when it holds a polygon, classify when it holds only classification tags, detect
  otherwise - and its `data.yaml` carries `path: .`, one key per fold present, and `names` as a
  mapping with no `nc`. A second dialect, `yolov5-yaml`, writes the YOLOv5 descriptor grammar
  (`./` paths, `nc`, `names` as a list) for YOLOv7. Every exporter now declares the targets it
  writes for, and the registry refuses a target declared by two formats or one promising a
  geometry its format never writes.

- **A schema version that only widens the contract now moves every open batch onto it** (#381).
  A batch is judged against the version it pinned at approval, and that pin used to move only
  when somebody asked for it. Publishing an additive version now takes every batch in
  `REPINNABLE_STATES` — `approved` or `in_annotation` — along with it, in the same transaction.

  **The safety argument is a construction rather than a policy.** `diff_classes` already answers
  *does an annotation valid under the old version stay valid under the new one?*, and when it
  answers yes a wider contract cannot invalidate anything already drawn. A **narrowing** version
  moves nothing, with `allow_destructive` or without it: that flag says *publish this*, never
  *and drag every open batch across it*. `BatchService.repin` is untouched and is now the manual
  route for exactly that case, judged against a single batch's own labels. A `completed` batch
  never moves either way — its pin is the record of what its finished work was judged against.

  This inverts a written invariant. `Batch.schema_version` said the pin "never follows the active
  version on its own — a schema that evolved mid-batch would change the rules under work in
  flight", and that turned out to be an argument about narrowing, which still never follows. What
  the old rule cost was the reason it was reopened: a project could sit two versions ahead of the
  batch somebody was annotating in, with the class they had just published invisible to them.

  `SchemaService.create_version` returns `SchemaPublication` — the version, and the batches that
  moved — instead of the version alone, and `POST /projects/{id}/schema/versions` answers
  `{published, advanced_batches}` in place of a bare version. The reads are unchanged. The
  annotator's add-a-class chain drops its third call, and with it the half-applied state audit
  finding F23 was about: publishing and moving the pin are one transaction, so *the version
  exists and the pin has not moved* is now unrepresentable rather than guarded against.

  No migration, no new port method, and no event.

- **The annotator's top bar has a verb for finishing a frame** (#383). Dogfooding #368's bar
  found that the commonest move in the product had no button: after annotating a frame, the
  thing to do is store it and go to the next one, and the only control that advanced was the
  navigator's `›` chevron — chrome rather than a verb. So **Skip** inherited prominence by
  vacuum and became the most obvious thing to press on work somebody had just done.

  **Save and next** is the bar's one filled control now, on `↵`, and **Skip** is beside it on
  `X`: two ways to resolve this frame — annotated or skipped — that both advance, and
  neither collapses into the overflow. It is the navigator's own save-first advance and not a
  second pipeline, so a refused save keeps you on the frame with the refusal on screen. It reads
  **`Next`** when no save will happen, because a button must not promise one it will not
  perform. On the last frame it is not rendered at all and **Finish job** takes the filled slot,
  which is the only place the two could have contended.

  The review move (**Submit for review**, else **Accept**) is an outline control rather than the
  primary, and submitting now says what it means — this product has no annotator identity, so a
  submitted frame is *marked for a review pass*, not routed to anybody. **Save and stay** comes
  back onto the bar as a ghost button: #368 removed it because ⌘S and every exit already save,
  and what that missed is that the chord is invisible. When the bar runs out of room it is the
  first thing reabsorbed into the overflow, the review move the second.

  `enter` now has two meanings and they never overlap: it is still the polygon ring close, and
  with nothing being drawn the React adapter reads it as the flow verb. `x` is a new row in the
  default binding table. Hotkey chips are printed on the ghost and outline controls only — they
  are a lighter-than-the-surface treatment, so on the one filled button a chip inverts into a
  dark box inside a dark button and reads as a smudge (#385); the shortcut sheet carries every
  chord regardless, derived from the live registry. Left of the bar, the progress dot gains its
  word — one microtext reading `● annotated · Saved`, because a tooltip is a place a word goes
  to not be read.

- **The annotation workspace is reorganized around where each control belongs** (#368). The top
  bar was one undifferentiated row of thirteen controls in which a navigation arrow, the save
  state and the button that ends the job all looked alike; the side panel was two tabs, and the
  Labels tab did two unrelated jobs under one heading. Both are re-cut.

  The **top bar** is three zones — where you are, what you are drawing, what happens next. The
  drawing class moves into the middle of it as a combobox with typeahead, recently-used first and
  a `Create class "…"` row when nothing matches; `c` opens it and the digits still work. Exactly
  **one** workflow primary is rendered, from the wire's own `allowed_actions`; Skip stays a
  visible secondary and the rest move to an overflow. The Save *button* is gone and `⌘/Ctrl + S`
  now exists — it never had a binding, so removing the button without adding one would have left
  save-on-navigate as the only way to store work in place. Zoom and a new fullscreen control move
  to a floating widget on the stage; undo and redo become visible tool-strip buttons.

  The **side panel** is one Annotations view. Class *selection* left it for the top bar, so the
  Labels tab is gone and the panel can no longer arm a drawing class at all; the one capability
  that tab uniquely held — toggling the asset's classification tags — stays, as a chip strip
  above the object list, rendered when the pinned schema declares a tag class. An always-present
  filter narrows the list without renumbering it, because the number is the object's identity on
  the canvas. Class reassignment moves from a card under the selection to a per-row menu, and it
  now lists **every** class with the geometry-incompatible ones disabled and carrying the reason
  (`needs a polygon`) rather than filtered out — a short list with no explanation reads as a
  schema missing its classes.

  **Adding a class mid-job is a session**, and one session is one published schema version.
  `Create and add another` (`⌘/Ctrl + ↵`) banks a class and clears the form; the primary
  publishes everything banked in one go, under one auto-written description naming them all.
  Cancelling with classes banked asks first — and asks on Escape too, since everything a session
  holds lives in the browser. The create row in the class field now carries the name that was
  typed into the dialog instead of dropping it. When it lands, the last class written becomes the
  drawing class and a toast says so.

  Related, and a promise the page could not previously keep: **the drawing class now survives the
  re-pin that follows publishing, and moving to the next frame.** It was held in a component
  keyed on the asset, and re-pinning changes the pinned-schema query key — so the class somebody
  had just created was armed and silently discarded a moment later by the refetch the re-pin
  caused. Its lifetime is now the job, the same scope the clipboard has.

  The **pinned `v{n}` badge** answers the question it raises. Pressing it says whether the batch's
  version is still the project's current one and, when it is not, what arrived since — fetched
  only on opening, because the editor is judged against the pin and a page that read the active
  version on arrival would offer classes the API then refuses.

  The project's **version history groups the versions the annotator published**: consecutive
  versions whose provenance is `annotation` collapse into one expandable row, so the curated
  milestones somebody opened the table to read are not buried under a run of `Added class "cone"
  from the annotation view`. Curated versions, and versions from before provenance existed, always
  render on their own; a run of one is not a run.

  Behind it, one ratified principle: **the annotation workspace is self-sufficient — no flow may
  force navigation out of the editor, and no exit may lose work.** Back and grid save first.

  The `Tabs` `segmented` variant is retired with the switch that was its only caller, and with it
  the `variant` prop, the context that carried it and the `data-variant` attribute.

- **The annotator's zoom has a named ceiling, honest pixels at depth, and controls that say when
  they stop** (#228). The maximum is **8x**, where one asset pixel is already an eight-pixel
  block and further magnification produces larger blocks of the same data; it was 16. Above
  **4x** the image layer renders `image-rendering: pixelated`, so deep zoom shows the asset's
  real sampling grid instead of gradients the browser invented between the pixels somebody
  zoomed in to look at — the annotation chrome is untouched by the rule.

  The annotation page's `−`/`+` used to stay enabled at both ends of the range and do nothing
  when pressed. They now carry `aria-disabled` and a tooltip naming the limit ("Maximum zoom —
  8× image pixels"), and the readout stops at exactly `800%`. `aria-disabled` rather than the
  native attribute, because a disabled `<button>` takes no pointer events and its tooltip would
  never open — a disabled-with-reason control whose reason cannot be read is a bare disabled
  control.

  This closes out #131's measurement: the frame ceiling at depth is the browser's raster of a
  scaled stage, not anything this codebase executes, so it is accepted as a limit rather than
  chased. Vector re-rendering of the annotation chrome is deferred to `cf. #342`.

- **The MCP server retires `start_job`: the first write starts the job** (#109). **Breaking for
  MCP clients**, and for that surface only — the REST route and the CLI are untouched. An agent
  no longer marks a job as being worked on: `add_annotations`, `update_annotations`,
  `delete_annotations`, `set_asset_progress` and `complete_job` each take a `pending` job to
  `in_progress` on the way in, and each publishes **`job_started`** in its answer so the move is
  never invisible. Thirty-eight tools, down from thirty-nine.

  The evidence is #36's twelve real agent runs: two of them labeled a whole job and then had
  `complete_job` refuse, because writing is gated on the *batch* being `in_annotation` and never
  on the job, so nothing in the loop forced the call until the end. #36 answered that with tool
  descriptions pointing at each other; this removes the failure mode instead.

  **Adapter policy, not a domain change.** `JOB_TRANSITIONS` is untouched, `require_move` is
  still the funnel, and only `pending` moves — a `completed` job is left alone and a batch that
  is not `in_annotation` refuses first, so nothing is quietly marked as being worked on.
  `complete_job` starts a job too, which is not redundant: a correction batch cut over
  already-labeled assets opens fully settled, so its job can be finished with no edits and no
  other write would ever reach it.

- **`POST /releases/{id}/export` answers `202` instead of the archive** (#328). **Breaking, for
  this one endpoint.** It used to be a synchronous `FileResponse` that blocked until the exporter
  finished; a real format walks every asset in a release and copies its bytes, which is minutes
  of work behind a request with no way to report progress and every proxy's timeout in front of
  it. It now returns `202` with a job to poll and a `Location: /background-jobs/{job_id}`, and
  the archive comes from `GET /background-jobs/{job_id}/artifact` once that job reports
  `succeeded`.

  Everything a *request* can refuse is still refused on the request: an unknown format is a 404
  and an unconsented lossy export a 409, neither creating a job. The browser's consent flow is
  unchanged; the export dialog polls and downloads when the job succeeds.

- **Ingest runs on the same executor**, with no wire change at all (#328). `IngestJobOut` is
  still what a client polls and `POST /sources/{id}/ingest-jobs` still answers 202 with the same
  body — only who does the work moved. An ingest now has two rows for one run: the `ingest_job`
  is the domain record, the `job` is execution plumbing, and collapsing them is a later
  migration with its own wire discussion.

### Fixed

- **The dev Docker stack no longer writes files its own user cannot own** (#672). Its three
  built services bind-mount part of the checkout read-write and ran as root, so everything they
  created there was root-owned: a `__pycache__` beside every module uvicorn imports, and the
  documentation projection the docs service writes back through its source mount. The host could
  then neither rebuild over those files nor delete them, and none of the failures pointed at the
  cause — `pnpm -r build` died on `TS5033 EACCES`, `check.sh docs` failed three stages naming
  documents nobody had edited, and `git worktree remove` gave up partway through, after having
  already deleted most of the tree and dropped the registration.

  Each image now builds a user from `VISIONSET_UID`/`VISIONSET_GID` and drops to it, and compose
  selects the same pair at run time. Both halves are needed: running as another id against an
  image whose `/workspace` belongs to root fails on the first write. The default is 1000, so the
  documented `docker compose -f docker/compose.yaml up` is unchanged for almost everybody, and
  `docker/.env` carries it where 1000 is not the right answer. Changing either value needs
  `--build`. Under rootless Docker, where the daemon already maps container-root onto the
  invoking user, set both to `0`.

  Two things travel with it because the uid change would otherwise have broken them. Corepack
  recorded the pnpm it activated under root's home, and the docs image has no `packageManager`
  field to re-derive it from, so `COREPACK_HOME` moves that record somewhere any id can read.
  And Docker creates a missing bind-mount source as root before any container starts, so
  `workspace-data/` is now tracked as an empty directory and `docker/api-dev.sh` refuses an
  unwritable one by naming the command that fixes it.

- **A narrowing schema change is judged by the shape it removes, not by the class that held
  it** (#592). Since a label class began accepting a set of geometries (#584), taking one shape
  away from a class was refused whenever *any* annotation of that class existed — including when
  every one of them was drawn as a shape the change keeps, so nothing would have been orphaned.
  The refusal is the one no flag overrides, so there was no way past it.

  An annotation carries one class **and one shape**, and that pair is now what the guard matches
  on. A `car` accepting `bbox · polygon` whose labels are all boxes may drop `polygon`; the same
  change is still refused the moment one `car` polygon exists. A class removed outright, and any
  attribute narrowed, still doom every annotation of that class whatever its shape — enumerated
  as every shape the class used to declare, which is complete because each annotation was
  validated against that declaration when it was written.

  The counts moved with the gate: a refusal, and the `blockers` `preview` publishes ahead of it,
  now report the annotations that would actually be orphaned rather than everything the class
  holds. Both gates changed together — publishing a version and re-pinning a batch ask the same
  question at different scopes — and no wire shape moved.

- **A broken internal doc link now fails a test instead of landing quietly at the top of the
  page** (#337). Renaming a `##` heading invalidates every inbound `#fragment` pointing at it, and
  nothing anywhere says so — the link still works, it just goes somewhere else, which is
  indistinguishable from correct unless you already knew which paragraph you were promised. A near
  miss during the `visionset ui` → `visionset server` rename (#329).

  `tests/scripts/docs_links.test.mjs` resolves every internal link and every anchor across all 46
  tracked Markdown files — 266 links, 551 headings — naming the file, the line and the dead
  fragment. It rides `pnpm test`, so it is in `check.sh` and in CI with no new job and no new
  dependency. External URLs are deliberately out of scope: a gate that goes red for somebody
  else's rate limit is one people learn to re-run rather than read. **No broken links were
  found** — the five its first run reported were all the checker being wrong (headings that are
  entirely inline code, and underscores in slugs), which is its own argument for the unit tests
  beside it.

- **`scripts/check.sh` says what it covered, on the stream a caller actually reads** (#336). It
  had aborted correctly on a missing `node_modules` since #249 — but on **stderr**, with nothing
  at all on stdout, so an agent or a CI step capturing stdout saw a partial run and a full one as
  the same thing: some green pytest output, then silence. The exit code was right, and nobody
  reads an exit code out of a transcript.

  Every run now ends with `check.sh: PASSED  ran=…  skipped=…` on stdout, printed from a
  `trap … EXIT` so no way out can skip it. `ran=` is what *completed*, never what was asked for,
  and `INCOMPLETE` is kept apart from `FAILED` because "the checks did not happen" and "the checks
  found something" are different news. The browser banner now follows what ran rather than what
  was requested — a run that asked for everything and died in `frontend` skipped those suites just
  as completely as `--fast` did — and stays quiet when nothing ran at all, so a usage error is not
  buried under twelve lines about Playwright. `tests/scripts/check_stages.test.mjs` guards it,
  including that every group the script knows is still dispatched: the way this rots is a stage
  quietly leaving the loop, which shrinks coverage while everything left passes.

- **The annotator's address bar names the frame on screen** (#353). `?asset=` recorded where the
  annotator was *entered*: the next and previous buttons moved through the job in the page's own
  state and never touched it, so after one press the URL named a different picture than the
  screen. Copy that link on frame 7 and the colleague you send it to lands on frame 1 — with
  nothing anywhere saying so, and answering about a picture that was never meant.

  Every frame change now rewrites it, with `replace` rather than `push`: Back still leaves the
  annotator instead of walking backwards one picture at a time, which would turn the browser's
  own button into an undo two keys away from the real one. A reload lands where you were, and a
  `?asset=` naming an asset this job does not carry is *corrected* in the address rather than
  falling back to the first frame in silence.

  It was also making tests lie: #223's cycle step read the frame out of the URL, wrote a lane
  against that id, and watched every assertion pass — against a frame that was not the one under
  test. `data-asset` on the page root was added then so a harness would stop having to ask the
  URL; the two now agree.

- **A batch whose every frame was finished could not be completed** (#301). `Complete` answered
  `BATCH_NOT_COMPLETE` beside a progress bar reading `0 to do`, and both were true: completion is
  derived at *two* levels — `BatchService.complete` refuses while any **job** is outstanding,
  `JobService.complete` while any **asset** is — and the browser only ever sent the outer one.
  `POST /jobs/{id}/complete` had a single caller in the whole app, the `Finish job` button inside
  the annotator, which somebody settling frames from the gallery never passes. `Complete` now
  finishes the batch's jobs first (starting any the annotator never opened, since
  `JOB_TRANSITIONS` has no `pending → completed` edge), and it is withheld with a count while
  frames are still outstanding rather than offered and refused. It is also on the gallery header
  now, which is the screen the work is done from.

- **A skip could not be taken back from the grid, and marking an already-skipped selection
  claimed to work** (#301). `skipped → unannotated` is a first-class edge in
  `ASSET_PROGRESS_TRANSITIONS` and had no spelling anywhere in the browser, so a mis-aimed
  shift-click over forty frames was unrecoverable without opening each one. Meanwhile
  `JobService.mark` treats a re-stated state as a documented no-op, answered `200` with nothing
  changed — so `Mark skipped` over already-skipped frames reported success over work it had not
  done. The bulk bar now offers `Mark skipped` **and** `Restore`, each counting only the selected
  frames its move is legal for and sending only those.

- **The way into the annotator disappeared once a batch had no unlabeled work left** (#301).
  `Start annotating` was drawn only while some frame was `unannotated`, so an `in_annotation`
  batch that was fully annotated or skipped rendered no action in its header at all. Opening a
  frame is legal whatever its state — the annotator lists a job's assets with no progress filter
  and carries `Un-skip` — so the door is now open whenever the batch has jobs, aimed at the first
  waiting frame when there is one and labelled for which of the two it is doing.

- **Bulk progress moves are sent one at a time.** Three concurrent moves over one job were
  measured answering `200`, `200`, `200` and moving exactly one asset: `JobService.mark` is a
  read-modify-write over one row through `session.merge`, and SQLite's single writer serializes
  *writes* rather than read-modify-write. That is a kernel-level hazard filed as **#302**; this
  release stops `ui-core` from causing it.

### Changed

- **`visionset ui` is now `visionset server`** (#329). The command starts the FastAPI server; the
  browser application is one client of it, alongside REST, the SDK and MCP, so the old name
  described a single consumer of the process rather than the process. Nothing else moved — same
  flags and defaults, same `/app` mount, same one-sentence refusal at exit 1 outside a workspace.

  **There is no alias.** `visionset ui` now fails with Typer's ordinary `No such command 'ui'`,
  so a script that calls the old name needs one edit. A deprecation shim was declined
  deliberately rather than overlooked: this is a pre-1.0 beta with no installed base to carry,
  and a hidden second spelling of the front door is a thing every later reader has to explain
  away.

- **The browser application moved from `/ui` to `/app`.** `visionset server` now serves it at
  `http://127.0.0.1:8000/app/`, and `/` still redirects there. One constant moved —
  `UI_PREFIX` in `src/visionset/server/main.py` — and `frontend/app/vite.config.ts`'s build
  `base` follows it, which is what keeps the router's basename in agreement: it is read from
  `import.meta.env.BASE_URL`, so nothing in the application names the prefix. The argument for
  *having* a prefix is unchanged (#33): the API owns the root, so an app at `/` could never
  claim `/projects/abc` as one of its own client routes.

  **This is a public URL change.** A bookmark or a pasted link under `/ui/…` now 404s; there is
  no redirect from the old prefix, because `/ui` is not a path the API answers on and adding a
  permanent redirect for a pre-1.0 beta would outlive the reason for it. The development stacks
  are untouched — `vite dev` and the compose stack both serve the app at `/`, and only a build
  has a base at all.

## [0.0.1b2] — 2026-07-31

The beta corrected. `0.0.1b1` shipped with every CI gate green — 2,000+ Python tests, 700
annotator vitest, 76 Playwright scenarios, a browser cycle against a real server, and a wheel
job — and a manual pass over the **built wheel** then found three things that made the
advertised flow wrong or unusable.

**The gap is the useful finding, and it shaped what this release adds.** Each defect sat in a
blind spot of an otherwise strong suite, and all three are the same shape: *a claim verified
against itself rather than against the artifact.* The export tests asserted the counts the code
intended, never the counts in the bytes on disk. The gallery's own docstring called its
one-column fallback "correct-but-slow rather than wrong", so its unit tests asserted exactly the
broken value. Every screen was tested in isolation and nothing walked the app the way a person
does.

So each fix ships with the guard that was missing, and every one of them was **verified by
mutation** — reintroducing the defect turns a named test red:

- an export report is now checked against the annotations actually written into the label files,
  XML documents and COCO JSON, for every installed format;
- the product is walked end to end **by clicking**, and the helper that let a spec type a job URL
  is deleted;
- the gallery's column count is measured in a real browser at two viewport widths.

### Fixed

- **`/favicon.ico` 404'd on every page** (#161) — the only console error in an otherwise clean
  load. `frontend/app/index.html` declared no icon, so the browser asked for one unprompted and
  the API root, which owns `/` deliberately (#33), correctly answered 404 in the one error body.
  Cosmetic on its own, and worth closing: a console that is empty when things are fine is worth
  more than one that always has a line in it.

  An inline SVG mark ships in `frontend/app/public/`, referenced root-relative so Vite's `base`
  rewrite puts it at `/ui/favicon.svg` in the build and `/favicon.svg` under `vite dev` — a
  literal prefix would have worked in the wheel and 404'd in development, silently either way.
  No `/favicon.ico` route was added to the API; the spec is the REST contract and a browser
  convenience file has no place in it.

- **The schema editor's colour swatch showed grey for a derived class colour** (#162), contradicting
  the dot two inches to its left and the colour the annotator actually draws — in the one control
  whose whole job is to say what colour something is. `<input type="color">` accepts only
  `#rrggbb`, `classColor` answers `hsl(...)` for a class with no declared colour, and the editor
  fell back to a neutral rather than converting.

  `hexColor` in `frontend/ui-core/src/palette.ts` converts the notation and nothing else — the rule
  stays `classColor`'s single spelling. Showing a colour still does not *declare* one: an untouched
  save sends `color: null` for a derived class, asserted on the request payload rather than on the
  control, so a schema version can never silently freeze today's hash output as if it had been
  authored. "Derive" still clears a declared colour, and now the swatch follows it.

- **The gallery rendered one tile per row at every viewport width** (#159). `useColumns` attached
  its `ResizeObserver` in an effect that began `if (element === null) return` — and the scroller it
  points at lives inside `<Async>`'s children render-prop, so on mount it does not exist yet. The
  effect took the early return, both of its dependencies were stable, and it never ran again once
  the real element arrived. `columns` stayed at its initial `1` for the life of the screen; a batch
  of six 160-px thumbnails occupied one 160-px column of a 1239-px pane.

  The arithmetic was correct throughout, which is why nothing caught it: `columnsFor(1239)` is 7
  and always was. Now the scroller is taken by a **callback ref** — React calls it with the node on
  attach and `null` on detach, so an effect keyed on that state re-runs by construction — and
  `useVirtualizer` reads the same state value, so the two halves of the screen cannot disagree
  about which element they are measuring.

  The guard is in `frontend/app/cycle/cycle.spec.ts`, against a real browser, because jsdom reports
  every element as 0×0 and the screen's unit tests were passing in exactly the state the bug
  produced. It asserts the rendered count agrees with what fits, that it is more than one at a wide
  viewport, and that narrowing the window re-flows the grid. Verified by mutation, both halves.

- **The annotator was unreachable from inside the UI** (#160). Every gallery tile rendered
  `disabled`, the annotator's own "Open the gallery" button rendered `disabled`, and nothing
  anywhere navigated to `/jobs/:jobId` — so the one thing the product is for could be reached only
  by pasting a URL whose job id came out of the REST API. `routes.tsx` never passed
  `GalleryScreen`'s `onOpenAsset`, while every sibling route wired its callbacks.

  Clicking a tile now opens the annotator **on that asset** (`/jobs/:jobId?asset=<id>`), because a
  click that landed on the fifth picture and opened the first reads as the click being ignored;
  the grid button returns to that batch's gallery, handed the project and batch by the page that
  already resolved them. Tiles in a `draft` batch stay inert — there is no job to open until
  approval cuts one — and now say so on the control itself rather than looking broken.

  The guard is the one the epic asked for: `frontend/app/cycle/cycle.spec.ts` reaches the
  annotator **entirely by clicking**, and the helper that used to fetch a job id out of the API so
  the spec could type a URL is deleted. Verified by mutation — disabling the tiles again, or
  ignoring the requested asset, each turns the walk red.

- **The export report said polygons were not carried while YOLO and VOC wrote them as bounding
  boxes** (#158). `Exporter.supported_geometries` carried one meaning and was read with two
  intents: the compatibility report treated an unsupported geometry as absent from the output,
  while both lossy exporters converted it and wrote it. A user was told three annotations would be
  lost, consented, and received two of them back as boxes under the polygon's own class name — well
  formed in every way a validator can check, and not what the report promised.

  `Exporter` gained **`degraded_geometries`** (`{polygon}` for `yolo` and `voc`, empty for `coco`
  and `dummy`), and `ClassCompatibility.supported: bool` became **`status`**, one of `supported` /
  `degraded` / `dropped`. `excluded_annotations` and `excluded_assets` now count **dropped only**,
  with `degraded_annotations` / `degraded_assets` beside them; every `reason` says what actually
  happens to that class. `compatible` is still false for either, so the `allow_lossy` gate did not
  move — only the accounting became true. `GET /formats` publishes `degraded_geometries`, and
  `visionset export` prints the two outcomes on separate lines.

  Shipped with the guard that was missing: `tests/formats/test_report_agreement.py` exports one
  release through **every installed format** and counts the annotations in the artifacts on disk,
  so a report that disagrees with its own output fails — and a fourth exporter either lands a
  counter there or is declared non-writing.

  **Breaking for API clients**: `ClassCompatibilityOut.supported` is replaced by `status`, and
  `ExportCompatibilityOut` gains two fields. Regenerate any generated client.

## [0.0.1b1] — 2026-07-31

The first published artifact: video in, a training dataset out, and nothing to install but a
wheel.

### Added

**Export formats.** Three real exporters, each declaring what it can carry.

- **YOLO** detection — `data.yaml`, one label file per image, images laid out per split. Classes
  come from the release's frozen schema rather than from the annotations present, so a class
  nobody has used yet keeps its index and a new one cannot renumber the others.
- **COCO** instances — boxes *and* polygon segmentation in one document, per split. Lossless:
  everything COCO has no field for (attributes, confidence, provenance) rides in a `visionset`
  object per annotation, so a release of boxes and polygons exports with no consent at all.
- **Pascal VOC** — one XML per image, folds as `ImageSets/Main/*.txt` listings. Coordinates are
  1-based and inclusive, which is what the format means.

**Export validation.** Before anything is written, VisionSet works out exactly what a format would
drop from a release — per class, with annotation and asset counts — and refuses to drop it
silently. The report travels three ways: attached to the refusal, carried on the result, and
written into the export directory as `visionset-export-report.json`. `check_export` /
`GET /releases/{id}/export-compatibility` ask the same question without writing.

**One wheel, with the app inside it.** `scripts/build_dist.sh` builds the frontend, copies it into
the package, and builds the distribution — in that order, which is enforced rather than
documented. `tests/packaging/` then checks the artifact rather than the source tree: the bundle is
in it, built for the right base, the entry points ship, the version metadata agrees, nothing
enormous came along, and a clean-venv install serves `/ui` for real.

**The thirty-minute flow, as a CI gate.** `examples/thirty_minute_flow.py` drives project → clip →
50 frames → 50 boxes → verified release → YOLO export → `ultralytics` loading the result. CI runs
it from the installed wheel in an empty environment, with every stage named and timed.

**Documentation for people who have not seen the repository.** A real quickstart, an
[install guide](docs/content/install.md), a [first-dataset tutorial](docs/content/tutorial.md), a
[release runbook](docs/content/releasing.md), and an MCP tool reference generated from the server's own
listing so it cannot drift from what an agent is told.

### Changed

- **The MCP server no longer advertises `delete_project` unless it was started with
  `--allow-destructive`.** Four measured agent runs sent `confirm: true` on the *first* call,
  having read the parameter in the tool description — so `confirm` is an instruction rather than a
  gate when the caller is a model. `confirm` itself is unchanged and still correct for every other
  surface; the change is only whether an agent is shown the tool. **33 tools by default.**
- `Exporter` gained `supported_geometries` / `supported_modalities`, and `export` takes a
  read-only content reader — a manifest's `uri` is where bytes were first *seen*, not a file
  anything can open.

### Fixed

- **A classification tag is now unique per `(asset, class)`**, enforced by a partial index
  (migration 12, `FORMAT_VERSION` 12). Nothing had enforced it: the service judged against the
  pinned schema alone and never read the store.
- A release naming bytes that are gone or will not decode now fails the export by name
  (`EXPORT_SOURCE_UNREADABLE`) instead of producing a training set quietly missing an image.

### Known limits

- Ingest and export are **synchronous** — there is no job to poll, and a long video is a long call.
- Video-derived asset identity is reproducible within one ffmpeg build, not across versions.
- `mask`, `polyline`, keypoints and 3D geometries are named in the domain and not implemented.
- A zoom in the annotator is O(annotations) — pan and drag hold 60fps over 220 shapes, a zoom does
  not (#131).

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

[Unreleased]: https://github.com/Robomous/VisionSet/compare/v0.0.1-beta.6...HEAD
[0.0.1b6]: https://github.com/Robomous/VisionSet/releases/tag/v0.0.1-beta.6
[0.0.1b5]: https://github.com/Robomous/VisionSet/releases/tag/v0.0.1-beta.5
[0.0.1b4]: https://github.com/Robomous/VisionSet/releases/tag/v0.0.1-beta.4
[0.0.1b3]: https://github.com/Robomous/VisionSet/releases/tag/v0.0.1-beta.3
[0.0.1b2]: https://github.com/Robomous/VisionSet/releases/tag/v0.0.1-beta.2
[0.0.1b1]: https://github.com/Robomous/VisionSet/releases/tag/v0.0.1-beta.1
