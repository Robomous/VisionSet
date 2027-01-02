# Support matrix

The release acceptance matrix: what each kind of labeling task supports today, on which
surface and platform, and what each claim rests on. It is the page a release candidate is judged
against. [Limitations and possible future work](limitations.md) collects the limits that cut across rows.

| | |
| --- | --- |
| Matrix version | 2 |
| Pinned commit | `30140db9` |
| Decided on | 2026-12-01 |
| Status | Ratified by the maintainer for 0.1.0 |

A maintainer ratified version 2 of this matrix on 2026-12-01 for 0.1.0; the
[decisions](#maintainer-decisions) are recorded below. The 0.2.0 release-preparation change
reconciled the rows against `431d71cc`. The 0.3.0 one checked the version numbers and the
[not supported](#not-supported-in-041) list against `5884737d`, not the evidence behind every row, and the 0.3.1, 0.4.0 and 0.4.1 ones did the same against `e6abab89`, `747a4a6d` and `11232a8c`. The header stays at version 2
until a maintainer ratifies version 3, because ratification is the maintainer's decision and the
page's test requires a ratified status; the version and pinned commit advance with that decision,
and again if the candidate changes. Nothing here changes what the software does. A cell that could not be checked
against code or a test says `unverified` instead of guessing. Version 2 was reconciled against
the pinned commit: a row whose evidence no longer holds changes its status or its limit.

## Categories

| Category | Used as a status | Meaning |
| --- | --- | --- |
| Stable | yes | Required for the release. The task has a complete path from data in to an export, an independent reader of that export runs in CI, and a test owns the row. A limit may be named in the row, but it does not remove the path. |
| Conditional | yes | It works, but the path is incomplete or no independent reader has checked its output. It ships, described by its limit. |
| Unsupported | yes | Nothing implements it. It is listed so that its absence reads as a decision rather than an omission. |
| Unverified | yes | No test or CI job exercises it, so no claim is made either way. |
| Approved future work | no | Unsupported today and accepted by a maintainer for a release after 0.1.0, and stated publicly in [Limitations](limitations.md#possible-future-work). The [deferrals](#approved-future-work) list them. |
| Intentionally asymmetric | no | A surface that does not offer what another does, on purpose. See [Surfaces](#surfaces). |

An **independent reader** is code that is not VisionSet's own plugin: a third-party library such
as `pycocotools` or `ultralytics`, or a test-local parser of a layout someone else published. The
[verification matrix](architecture/backend/formats.md#verification-matrix) records which formats
have one. A round trip through VisionSet's own importer does not count, because it shows only that
the two halves agree with each other.

## Tasks

Formats are not listed here a second time. The import and export columns name the format plugins
that carry the task, and the full, generated list of what each one reads and writes, with the
evidence behind it, is the verification matrix. The same join is `visionset format matrix`.
Pre-processing verdicts come from the
[augmentation matrix](preprocessing.md#which-step-serves-which-label), which is also generated.
`rotate` is conditional wherever it is listed: it runs only with the export's lossy consent. A recipe export is also held to a size budget checked before anything is written; see [pre-processing](preprocessing.md#the-export-budget).

### What each task does

| Task | Domain geometry | Authoring UI | Import | Export | Pre-processing | QA and validation | Inference assist |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Classification, single and multi-label | `classification_tag` | Tag controls in the objects panel | `classification`, `classification-dir`, `ultralytics`, `cvat-images` | `classification`, `classification-dir`, `ultralytics`, `cvat-images` | Every operation supported but `coarse_dropout`, `random_crop`, `random_resized_crop` and `object_safe_crop`, which refuse a tag | Write-time refusal of a second tag of one class on an asset | SigLIP 2 tags whole images zero shot from the class names (`text_detect`), multi- or single-label |
| Bounding-box detection | `bbox` | Box tool; typed values and nudge in the panel | `coco`, `ultralytics`, `voc`, `labelme`, `createml`, `darknet`, `yolov5-yaml`, `open-images`, `tfrecord`, `cvat-images` | `coco`, `ultralytics`, `voc`, `labelme`, `createml`, `darknet`, `yolov5-yaml`, `open-images`, `tfrecord`, `cvat-images` | Supported; `rotate`, `coarse_dropout` and the moves, zoom, shear and crops conditional; `perspective` refuses it; `mosaic` conditional, to `ultralytics`, `coco` and `voc` only | Write-time geometry and frame-bounds validation | Text detection (Grounding DINO, OWLv2, OWL-ViT) and point suggestion answer in boxes; RF-DETR and D-FINE answer a COCO class list in boxes |
| Oriented boxes | `obb` | Oriented-box tool; typed values, nudge and stepped rotation in the panel | `dota`, `yolo-obb`, `cvat-images`, `cvat-video` | `dota`, `yolo-obb`, `cvat-images`, `cvat-video` | Flips, 90-degree turns, `chromatic_aberration` and every pixel-value op supported; `rotate`, `coarse_dropout`, `translate`, `zoom`, `random_crop` and `object_safe_crop` conditional (kept only whole); `shear`, `random_resized_crop`, `perspective`, a stretch resize and any cropping resize refuse it | Write-time validation | None |
| Instance segmentation | `polygon`, `mask` | Polygon tool and mask brush; polygon vertex edits, simplify, split and merge in the panel | `coco`, `ultralytics`, `labelme`, `cvat-images`, `darknet`, `yolov5-yaml` | `coco`, `ultralytics`, `labelme`, `cvat-images` | Polygons supported; `rotate`, the moves, zoom, shear, crops and `perspective` conditional for both; a mask is resized nearest-neighbour, conditional under a cropping resize; `coarse_dropout` refuses both | Write-time validation; a mask must match its picture | Point suggestion answers in polygons; text detection, on a model served over an HTTP connection, may answer in polygons too; RF-DETR-Seg answers a COCO class list in masks |
| Semantic segmentation | `mask` | Mask brush; its per-browser *One mask per pixel* setting gives a pixel one owner, and nothing derives it from the project's task. Polygons drawn in the browser are rasterized into the class-index PNG on export, and the format declares that degraded | `segmentation-png` | `segmentation-png` | Flips, 90-degree turns, `chromatic_aberration` and every pixel-value op supported; `rotate`, the moves, zoom, shear and crops conditional; resized nearest-neighbour, class ids kept; `coarse_dropout` refuses it | Write-time validation; a mask must match its picture | UperNet ConvNeXt answers a class list of ADE20K categories in one exclusive mask per class |
| Panoptic segmentation | `mask`, with `polygon` rasterized | None: the mask brush paints instance or one-mask-per-pixel masks, not panoptic segments | `coco-panoptic` | `coco-panoptic` | See the note below | A pixel claimed by two segments is refused on export | None |
| Keypoints and pose | `keypoints` | Keypoints tool: place a person joint by joint against a named skeleton, then correct, undo and review proposals | `coco`, `ultralytics` | `coco`, `ultralytics` | Supported without a pose target, `rotate` and `coarse_dropout` conditional; `translate`, `zoom`, `shear`, the crops and `perspective` conditional under any target, visibility kept; under a pose target `hflip`, `vflip`, `rot90` and `rotate` are refused (`task_unsupported`; no keypoint spec declares left/right pairs); a cropping resize refuses it | Point count checked against the class's keypoint spec | RTMPose-m behind a detector proposes COCO's 17 body joints for a class whose spec names them; proposal only, server only |
| 2D lanes | `polyline` | Polyline tool | `openlane-2d` | `openlane-2d`, `culane`, `curvelanes`, `tusimple`, `bdd100k-lane` | `rot90`, `rotate` and `coarse_dropout` refuse it, as does a cropping resize; `translate`, `zoom`, `shear`, the crops and `perspective` conditional, point order kept, a lane they cut dropped whole | Per-vertex visibility validated | None |
| 3D lanes | `polyline_3d` | Edited on a scan; drawn read-only on a calibrated image | None | None | On a scan every operation is refused (modality). On a calibrated image it falls under the image-3D row: every pixel-value op supported, every other operation refused | Needs a declared frame or a calibration that fits | None |
| Video tracking | Tracks over frame occurrences of a sequence | The annotator's Tracks panel; video import in the browser or with an installed FFmpeg; a sequence timeline, split, merge and reset-from-here, and tracks suggested by a detector over a range with a non-writing review (`detection_association`: the browser, REST, CLI and MCP) | `mot`, `cvat-video`, `openlane-2d` | `mot`, `cvat-video`, `openlane-2d` | `unverified` | Track writes are refused when they break the sequence's rules; `mask_propagation` is refused with `TRACKING_MODE_UNSUPPORTED`, and the browser shows it withheld | None |
| Point-cloud 3D cuboids | `cuboid_3d` on a scan | Cuboid tool and 3D view | `kitti`, `nuscenes` | `kitti` | Refused: modality not supported | Declared frame required; size and yaw range checked | None |
| Point-cloud 3D polylines | `polyline_3d` on a scan | 3D view; a path drawn on the ground | None | None | Refused: modality not supported | Declared frame required | None |
| Calibrated image 3D cuboids | `cuboid_3d` on an image, with a calibration | Drawn read-only through the calibration | None: an import cannot create the calibration a 3D label needs | None | Pixel-value ops only: brightness, colour, tone and the camera ops; `coarse_dropout` refuses it | Calibration must exist and match the asset's size | None |
| Depth | None: one metric raster per image asset, stored beside it and not a geometry | None: a map is measured, never drawn. The annotator shows it as a read-only layer and the Images page shows its facts and removes it | `depth-tiff`, `kitti-depth` | `depth-tiff`, `kitti-depth`, `yolo-depth` | Pixel-value ops and `coarse_dropout` leave it unchanged; flips, turns, `rotate`, the moves, zoom, shear, the crops and every resize resample it nearest-neighbour; `perspective`, `mosaic` and any step no rule names drop it from the variants, which asks consent | Write-time refusal of a map not the asset's size, a zero or negative distance, or a ray distance without a calibration; `verify` re-hashes every map a release froze | TIPSv2 B/14 DPT, the one checkpoint admitted as metric, estimates a map in metres (trained indoors, 0.001 to 10 m) and attaches it with its model and revision as the source and origin `estimated`, never over a measured or imported map without acknowledgement; REST, CLI and MCP, server only, never a pre-label. A release can leave estimated maps out. Relative and inverse depth are never offered |
| Text regions (OCR labeling) | `bbox`, `obb` or `polygon` of a class that designates a transcription attribute, with an optional boolean legibility and reading order ([Text regions](schemas.md#text-regions)) | Transcription field, *unreadable* switch and a *Needs a transcription* mark in the objects panel; the schema editor has no control to designate or remove a designation | `icdar2015` | `icdar2015` | Operations that keep every region whole are supported; a mirror, a reorienting turn, an occlusion and any operation that can cut a region are refused with `semantics_unrepresentable`, and `allow_lossy` does not lift it | Write-time refusal of a non-string transcription; `coco` and `cvat-images` keep the string as an attribute and note that the designation is not written; every other export asks consent before dropping a transcription; `icdar2015` refuses a region still to be read, a transcription of exactly `###` and one holding a line break | None: `text_recognize` is a defined task and prompt, but no checkpoint is admitted for it, so no connection is offered it |

**Panoptic and pre-processing.** The pre-processing compatibility code has a `panoptic` label
kind, and it is gated: no geometry carries a panoptic label, and every operation refuses it with
`unknown_combination` except `hflip`, `vflip`, `rot90` and `brightness_contrast`, which keep
each pixel's owner and are judged as over a mask. `coco-panoptic` declares that it writes masks and
polygons as panoptic segments (`judged_as`), so a recipe over it is judged by that row: those four steps are
allowed, and every other step - `rotate`, the moves, zoom, shear, crops, `perspective`, the colour and camera
ops and a resize - refuses the export with `AUGMENTATION_INCOMPATIBLE` before anything is
written. The recipe preview, pre-flight and the export give the same verdict. Tests export each of
the four allowed steps over masks, polygons and both through `coco-panoptic` and read the variant's segments back, each moved
with its picture under its category.

**QA and validation.** The column names what is checked when a label is written or exported. It
is the kernel's validation of each geometry plus the export compatibility report. No dedicated
dataset-review or label-quality tooling is claimed for any task.

**Inference assist.** What a connection can produce is in
[inference](inference.md#what-a-connection-can-be-asked-for): boxes and polygons, masks from
RF-DETR-Seg, UperNet ConvNeXt and text detection over an HTTP connection, and COCO body keypoints from RTMPose behind a detector. Tests:
`tests/inference/test_detections.py`, `tests/inference/test_sam_provider.py`,
`tests/inference/test_http_provider.py`, `tests/inference/test_rfdetr_provider.py`, `tests/inference/test_rfdetr_segmentation.py`, `tests/inference/test_dfine_provider.py`, `tests/inference/test_siglip_provider.py`, `tests/inference/test_classify_label_policy.py`, `tests/inference/test_owl_provider.py`, `tests/inference/test_upernet_semantic.py`, `tests/inference/test_rtmpose_provider.py`, `tests/inference/test_pose_pipeline.py` and `frontend/app/e2e/browserSuggestion.spec.ts`. Batch pre-labeling asks a schema as words (Grounding DINO, OWLv2, OWL-ViT) or as a class list (COCO's for RF-DETR and D-FINE in boxes and RF-DETR-Seg in instance masks, ADE20K's for UperNet ConvNeXt in semantic masks), or classifies whole images from the schema's words (SigLIP 2, `classify` as `classification_tag`, `text_detect` prompt, with `label_policy`); the SAM families refuse it, so point suggestion is interactive only.

### Evidence and status

**Trainer vocabulary against actual export.** The task vocabulary (`Task` in
`kernel/domain/export_target.py`: `detect`, `segment`, `classify`, `pose`, `obb`, `semantic`,
`depth`, `text_recognize`) names what trainers know. A training target lists only the tasks an export for it serves,
each fed by a geometry it carries, so a trainer's task no format writes for is not offered as an
export option; a test holds every installed target to that.

| Task | Required baseline | Trainer vocabulary against actual export | Independent reader | Status | Validation owner | Limitation |
| --- | --- | --- | --- | --- | --- | --- |
| Classification, single and multi-label | yes | `classify` on the YOLO targets, carried by `ultralytics` as a class tree | `ultralytics` (the library loads the class tree; it trains one epoch on the `classification-dir` tree) | Stable | `tests/formats/test_classification.py`, `tests/formats/test_classification_dir.py`, `frontend/app/e2e/tags.spec.ts` | Single-label is the `classification-dir` dialect, not a domain rule: it keeps the first tag by name and reports the rest dropped |
| Bounding-box detection | yes | `detect` on every YOLO target and the Darknet targets, carried as boxes | `coco` (`pycocotools`), `ultralytics` (loads the export and trains one epoch on it) | Stable | `tests/formats/test_coco.py`, `tests/formats/test_ultralytics_roundtrip.py`, `tests/formats/test_ultralytics_train_smoke.py`, `frontend/app/e2e/bbox.spec.ts` | None recorded |
| Oriented boxes | yes | `obb` on the `yolov8-obb`, `yolo11-obb`, `yolo12-obb` and `yolo26-obb` targets, written by the `yolo-obb` format; `dota` is a target of its own format, with no trainer task | `ultralytics` (trains one epoch on `yolo-obb` output and its DOTA converter reads the `dota` export) | Conditional | `tests/formats/test_dota.py`, `tests/formats/test_yolo_obb.py`, `tests/formats/test_obb_export.py`, `tests/formats/test_ultralytics_roundtrip.py`, `tests/formats/test_ultralytics_train_smoke.py`, `frontend/app/e2e/obb.spec.ts` | `ultralytics`' DOTA converter knows only DOTA's own category names, and the DOTA devkit has not read the `dota` export; `yolo-obb` is trained for one epoch by `ultralytics`, a smoke and not a quality claim. `voc`, `darknet` and `yolov5-yaml` accept it only as a degraded box. No inference model proposes oriented boxes: no reviewed checkpoint is admitted ([candidates](architecture/backend/model-admission.md#oriented-box-detection-candidates)) |
| Instance segmentation | yes | `segment` on the YOLO targets that have it, carried as polygons | `coco` (`pycocotools`), `ultralytics` (trains one epoch on the segment export) | Stable | `tests/formats/test_coco.py`, `tests/formats/test_ultralytics.py`, `tests/formats/test_ultralytics_train_smoke.py`, `frontend/app/e2e/polygon.spec.ts` | The browser draws polygons and paints, erases and reviews masks with its brush |
| Semantic segmentation | yes | No YOLO target: no YOLO dialect writes masks, so no target lists `semantic`. The kernel maps `mask` to the segment and semantic tasks, and `segmentation-png` writes it as class-index PNGs | `segmentation-png` (a test-local PNG decoder over VisionSet's own descriptor, no third-party consumer) | Conditional | `tests/formats/test_segmentation_png.py`, `tests/server/test_mask_routes.py` | Masks are written through REST, MCP or an importer, or painted, erased and reviewed with the browser's mask brush |
| Panoptic segmentation | no | No trainer task | none | Conditional | `tests/formats/test_coco_panoptic.py` | No thing or stuff distinction (every category is a thing), no `iscrowd`, and no reader such as `panopticapi` has been run against the output. No inference provider answers it: the Mask2Former panoptic checkpoints carry no thing/stuff map ([review](architecture/backend/model-admission.md#mask2former-candidates)) |
| Keypoints and pose | yes | `pose` on the YOLOv8, 11, 12 and 26 targets, carried as keypoints | `coco` (`pycocotools` and `COCOeval`), `ultralytics` (the library reads the pose rows and trains one epoch on them) | Stable | `tests/formats/test_coco_keypoints.py`, `tests/formats/test_yolo_pose.py`, `tests/formats/test_ultralytics_train_smoke.py`, `tests/kernel/test_keypoints.py`, `frontend/app/e2e/pose.spec.ts` | The browser places and corrects poses only against a class that names its keypoints, and keeps a pose with a different point count locked as stored. The YOLO pose rows carry only x, y and visibility, so joint names, skeleton, provenance and confidence are not written. No left/right mapping is declared. One pose model is admitted for inference assist, RTMPose-m (COCO's 17 joints, behind a detector, as a proposal over REST, the CLI, MCP or the editor's model proposals); it has no pre-label and never runs in the browser, RF-DETR Keypoint Preview was reviewed and is not admitted ([review](architecture/backend/model-admission.md#rf-detr-keypoint-preview-candidate)), so other poses come from a person, an import, REST, MCP or the SDK |
| 2D lanes | yes | No trainer task: a lane feeds nothing | `tusimple`, `culane`, `curvelanes`, `bdd100k-lane`, `openlane-2d` (each a test-local reader of the published layout; none is a lane tool) | Conditional | `tests/formats/test_lanes.py`, `tests/formats/test_lane_readers.py`, `tests/formats/test_openlane_import.py`, `tests/formats/test_lane_correction_export.py`, `tests/formats/test_lane_correction_workflow.py`, `frontend/app/e2e/polyline.spec.ts`, `frontend/app/e2e/lane-editing.spec.ts` | One importer for five exporters. No inference model proposes lanes: no reviewed checkpoint is admitted ([candidates](architecture/backend/model-admission.md#lane-detection-candidates)). The `tusimple` writer resamples lanes onto fixed rows. The `openlane-2d` writer follows upstream OpenLane's layout, checked by a test-local reader that parses it as upstream's 2D evaluation does, and no BDD100K or OpenLane tool has read any lane export. Only `openlane-2d` carries per-vertex visibility, as 0 for occluded and 1 otherwise: an `unlabeled` vertex is written 1 and reported as `unjudged_vertices` in `uncarried`, which needs consent, and a lane recording no visibility is written all 1 and named in `format_notes`; `tusimple`, `culane`, `curvelanes` and `bdd100k-lane` drop it and report it as `vertex_visibility`, which needs consent. `tusimple` refuses a lane whose Y doubles back and `culane` two lanes in one mask slot. The browser corrects a lane by panel (vertex edits, split, join, smoothing) as well as by drag |
| 3D lanes | no | No trainer task | none | Conditional | `tests/kernel/test_polyline_3d.py`, `frontend/app/e2e/pointCloud.spec.ts` | A generic 3D path, not a lane task: no lane-specific 3D format or category model exists, and `kitti` reports the path dropped |
| Video tracking | yes | No trainer task | `mot` (`motmetrics` loads and scores the export; a test-local reader of the MOTChallenge layout), `cvat-video` (test-local reader of CVAT for video 1.1) | Stable | `tests/formats/test_mot.py`, `tests/formats/test_mot_motmetrics.py`, `tests/kernel/test_track_service.py`, `tests/kernel/test_tracking_association.py`, `tests/inference/test_track_proposals.py`, `tests/formats/test_openlane_tracks.py`, `frontend/app/e2e/tracks.spec.ts`, `frontend/app/e2e/trackTimeline.spec.ts` | `mot` carries boxes only. `openlane-2d` writes lane tracks as each segment's integer `track_id` and reads them back, checked by a round trip only. Mask tracking (MOTS) is not supported: the decision record says it waits on raster masks |
| Point-cloud 3D cuboids | yes | No trainer task | `kitti` on import (a test-local projection from the devkit's conventions) and on export (a test-local parser of the written files); neither is the devkit's own code | Conditional | `tests/formats/test_kitti_import.py`, `tests/formats/test_kitti_independent_reader.py`, `tests/kernel/test_point_cloud_budget_invariance.py`, `tests/kernel/test_point_cloud_parser_matrix.py`, `tests/formats/test_nuscenes_import.py`, `frontend/app/e2e/pointCloud.spec.ts` | `test_kitti_independent_reader.py` parses the exported `velodyne`, `label_2` and `calib` files by hand with `struct` and no `kitti` code, and holds hand-computed camera-frame `location`, `h w l` and `rotation_y` for yaw 0, pi/2, a negative yaw and a wrapping yaw (1 micrometre, 1 microradian), and the placeholder calibration, zero 2D box, truncation 0 and occlusion 3. It is written from the published conventions, not the official devkit's code or a third-party loader, so a misreading shared with its author is not caught. A sampling budget never changes a stored cuboid or the scan's point count, and the reader's encodings (PCD ascii, binary and `binary_compressed`; PLY ascii and both byte orders) yield the same finite points with coordinates passed through unscaled (metres is the documented assumption, not something tested). Evidence against real KITTI and nuScenes data is opt-in and does not run in CI. `nuscenes` is import-only. Full nuScenes fidelity is not claimed |
| Point-cloud 3D polylines | no | No trainer task | none | Conditional | `tests/kernel/test_polyline_3d.py`, `frontend/app/e2e/pointCloud.spec.ts` | No format reads or writes it |
| Calibrated image 3D cuboids | no | No trainer task | none | Conditional | `tests/kernel/test_cuboid_3d.py`, `tests/server/test_cuboid_3d_routes.py`, `frontend/app/e2e/overlay3d.spec.ts` | Written through REST, MCP or the SDK. Neither the browser nor any format creates them |
| Depth | no | `depth` on the `yolo26-depth` target, carried as depth maps by the `yolo-depth` format; `depth-tiff` and `kitti-depth` are targets of their own formats, with no trainer task | `ultralytics` (its `DepthDataset` reads every `yolo-depth` map back as the stored metres, and its trainer trains YOLO26 depth one epoch on the export); `depth-tiff`, `kitti-depth`, `yolo-depth` (each also a test-local reader: a TIFF parser over `struct`, a PNG decoder over `zlib`, an NPY header and byte reader, none using Pillow or numpy) | Conditional | `tests/formats/test_depth_formats.py`, `tests/formats/test_ultralytics_roundtrip.py`, `tests/formats/test_ultralytics_train_smoke.py`, `tests/kernel/test_depth.py`, `tests/kernel/test_depth_augmentation.py`, `tests/kernel/test_depth_end_to_end.py`, `tests/inference/test_depth_estimation.py`, `tests/inference/test_tipsv2_depth.py`, `tests/server/test_depth_routes.py`, `tests/cli/test_depth_commands.py`, `tests/mcp/test_depth_tools.py`, `frontend/app/e2e/depth.spec.ts` | [Decided](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md) as one metric z-depth raster per image asset, attached through REST, the CLI, MCP, the SDK or an import, or estimated there by the one admitted model, TIPSv2 B/14 DPT, whose map is the model's estimate, not a measurement, and names it as its source; the browser views and removes a map but neither attaches nor estimates one. One map per asset. `kitti-depth` quantises to within 1/512 m and asks consent. `yolo-depth` is exact, has no importer, and is trained on for one epoch only, a smoke and not a quality claim; Ultralytics counts 0.001 m or less as no measurement and scores only distances under 100 m unless `max_depth` is set |
| Text regions (OCR labeling) | no | No trainer task: no target lists a recognition task. `icdar2015` is a format of its own, with no trainer target | `icdar2015` (a test-local split of each ground-truth row into eight integers and the rest of the line, not the ICDAR evaluation scripts) | Conditional | `tests/formats/test_icdar.py`, `tests/kernel/test_text_region.py`, `tests/kernel/test_text_export_consent.py`, `tests/kernel/test_text_region_augmentation.py`, `tests/surfaces/test_text_region_parity.py`, `tests/surfaces/test_text_export_parity.py`, `tests/surfaces/test_text_import_parity.py`, `tests/surfaces/test_text_augmentation_parity.py`, `tests/inference/test_text_recognition.py` | [Decided](architecture/decisions/a-transcription-is-an-attribute-of-a-text-region.md) as a transcription string attribute of an existing 2D region. `icdar2015` is lossy and asks consent when a region holds reading order, another attribute or the transcription of an unreadable region: it writes whole pixels, four corners and none of those, and has not been read by the ICDAR evaluation scripts. A legibility attribute must be boolean; a select is refused. Designations are written through a schema file over REST, the CLI, MCP or the SDK, and removed the same way. No recognition checkpoint is admitted, so transcription is typed or imported, never suggested by a model |

### Minimum complete workflow for each Stable task

Each path starts from a constructed fixture, ends at an export, and is read back by the
independent reader. The named test is the one that runs it.

| Task | Path | Test |
| --- | --- | --- |
| Classification, single and multi-label | Tag assets, publish, export for a YOLO classify target, load the class tree with `ultralytics` | `tests/formats/test_ultralytics_roundtrip.py::test_ultralytics_reads_the_class_tree_a_tags_only_release_becomes` |
| Bounding-box detection | Import or draw boxes, publish, export `coco`, load every fold with `pycocotools` | `tests/formats/test_coco_smoke.py::test_pycocotools_loads_every_fold_and_resolves_every_category` |
| Instance segmentation | Import or draw polygons or masks, publish, export `coco`, decode them with `pycocotools` | `tests/formats/test_coco_smoke.py::test_pycocotools_decodes_an_exported_mask_pixel_for_pixel` |
| Keypoints and pose | Import `coco` or `ultralytics` keypoints, publish, export `coco`, score them with `COCOeval` | `tests/formats/test_coco_smoke.py::test_cocoeval_scores_the_keypoints_against_themselves_perfectly` |
| Video tracking | Import a MOTChallenge sequence, publish, export `mot`, parse the layout with a reader that is not the plugin | `tests/formats/test_mot.py::test_an_export_is_a_mot_layout_an_independent_reader_takes` |

The `pycocotools`, `ultralytics` and `motmetrics` tests run in CI's `format-smoke` job, which
installs the `coco`, `yolo` and `mot` dependency groups. Locally they skip without them; in CI a skip is an error.

The `ultralytics` evidence comes in two depths, and the verification matrix names them apart:
the reader `ultralytics` **loads** an export, and the reader `ultralytics trainer` **trains** on
it. The trained smoke runs one epoch on CPU at a tiny image size, from a model built from its yaml
config, on a handful of generated pictures, with `YOLO_OFFLINE` set and the network made to fail.
It shows the exported layout survives the dataloader, the loss and the validator with finite
values. It asserts no accuracy. Detect, segment, pose, `yolo-obb` and `classification-dir` are
trained; the `ultralytics` classify tree is loaded only.

Tracking and lanes have a different kind of evidence. `motmetrics` is a third-party library: its
loader parses a `mot` export as MOT15 2D, and its accumulator scores the export against the
sequence it was imported from, MOTA and IDF1 1.0 with no identity switch, and two switches when two
identities are swapped on one frame. The IoU distances are computed in the test, because
`motmetrics` 1.4.0's `iou_matrix` calls `np.asfarray`, which NumPy 2 removed. A score of an export
against its own source is a consistency check, not a tracker benchmark, and the MOTChallenge
devkit has not read an export. The five 2D lane exporters are read by test-local
readers written from each format's published layout, checking lane count, left-to-right order,
coordinates and category ids against the lanes the release was built from. For `tusimple` the test
also scores the export with a re-implementation of the benchmark's accuracy formula. These readers
are not third-party tools and do not use the datasets' own code. The `openlane-2d` reader parses a
document as upstream OpenLane's 2D evaluation does, `uv` as `[[u...], [v...]]`.

[Every task, end to end](examples.md#every-task-end-to-end) walks each required task, Conditional
ones included, from generated media through review, curation, a grouped split and a preflight to an
export that a reader other than VisionSet's importer consumes, and says which readers are
third-party and which are the example's own.

**Panoptic, calibrated image 3D, 3D lanes, MOTS, depth and full nuScenes fidelity** are claimed
for no task above. Each needs task-specific evidence, not an inference from a geometry, a format
or a model name.

## Surfaces

The browser, REST, CLI and MCP are thin clients of one SDK. They differ where the transport or
the person at the other end makes a step meaningless, and those differences are listed in
[surfaces](surfaces.md). This table keeps the ones a release should name.

| Capability | SDK | REST | CLI | MCP | Browser | Status | Why | Validation owner |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Import a video clip | yes | yes | yes | yes | yes | Conditional | The browser decodes locally; the other surfaces decode with an installed FFmpeg 6.1 or newer and refuse with `VIDEO_DECODER_UNAVAILABLE` without it | `tests/server/test_video_imports.py`, `tests/server/test_video_ingests.py`, `tests/kernel/test_video_ingest_service.py`, `tests/cli/test_ingest_commands.py`, `tests/mcp/test_ingest_tools.py`, `frontend/app/cycle/video-import.spec.ts` |
| Import a labeled dataset | yes | no | yes | yes | no | Intentionally asymmetric | The importer reads a directory on the server's machine, and a route taking a path would be an arbitrary file read | `tests/cli/test_import_commands.py`, `tests/mcp/test_import_tools.py` |
| Upload media | no | yes | no | no | yes | Intentionally asymmetric | The SDK registers and ingests a directory; staging uploaded bytes is the REST route's job, and `ingest` on the CLI and MCP reads a directory or one video file by path instead | `tests/server/test_uploads.py` |
| Create and edit annotations | yes | yes | yes | yes | yes | Stable | The CLI writes from a JSON payload through the same service; unattended model labels go through `pre-label` | `tests/mcp/test_annotation_tools.py`, `tests/server/test_annotations.py`, `tests/cli/test_annotation_commands.py` |
| Camera calibration | yes | yes | yes | yes | no | Intentionally asymmetric | No screen exists for it | `tests/server/test_calibration.py`, `tests/cli/test_calibration_commands.py` |
| Point-click suggestion | yes | yes | no | no | yes | Intentionally asymmetric | An interactive gesture | `tests/server/test_suggest.py` |
| Class detection on one image | yes | yes | no | no | yes | Intentionally asymmetric | The editor's preview, like point suggestion; pre-labeling is the batch route | `tests/server/test_detect.py` |
| Create a workspace, mint a token | yes | no | yes | no | no | Intentionally asymmetric | They act on this machine's files and credentials | `tests/cli/test_init.py`, `tests/cli/test_tokens.py` |

The SDK column means a kernel service exists for the step. It is not separately exercised on
every row.

## Platforms and runtimes

| Item | Status | Source |
| --- | --- | --- |
| Python, the interpreter the full test suite runs on | Stable | The `python` job in `.github/workflows/ci.yml` pins none: it runs the interpreter `uv` selects for the locked environment, and which one that is `unverified` |
| Python 3.11 to 3.14, other interpreters | Conditional | `pyproject.toml`: `requires-python` is `>=3.11` and the classifiers list 3.11 to 3.15. These get the packaging tests only, plus the tracking smoke on 3.11 and 3.14. The server tests are not run on them: they crash on CPython 3.14 teardown, a note in `ci.yml` |
| Python 3.15 | Conditional | Declared in the classifiers and built and installed in CI's wheel matrix, with no other job on it; the `mlflow` extra does not install on it yet. The README badges list it |
| Linux | Stable | Every CI job runs `ubuntu-latest` |
| macOS and Windows, the base product | Unverified | The pure-Python wheel is not known to fail there, but no CI job runs on either (the wheel matrix lists `ubuntu-latest` only) and no installation was observed. A 0.4.1 limitation, not a support claim |
| Linux arm64 and other non-x86_64 hardware | Unverified | Every observation was on Linux x86_64. A 0.4.1 limitation, not a support claim |
| Local models on macOS Intel (x86_64) | Unsupported | The runtime is not installed there and a local model is refused with `UNSUPPORTED_PLATFORM`; a torch older than 2.10 is refused with `INFERENCE_SECURITY_RESTRICTED`. Use an HTTP connection to a model served elsewhere. See [local inference by platform](#local-inference-by-platform) |
| Agent plugin launcher on Windows | Unsupported | A distinct, known limitation: the launcher refuses Windows by design (exit 2), so no plugin starts there whatever the state of the base product. macOS is unverified for the plugin, and cross-platform plugin conformance CI is not provided |
| Claude Code, Codex CLI and Gemini CLI plugins | Conditional | Linux x86_64 only, installed and started through each client with a local stub model or an MCP client, never a real model; Gemini installs from the release archive and its published-release path is unrun. [Agent plugins](../../agent-plugins/README.md#install) |
| Copilot CLI plugin | Unverified | Installs from the Claude Code marketplace file with its skills; whether the server starts and answers a tool call was not observed. [Agent plugins](../../agent-plugins/README.md#copilot-cli) |
| Hashed install lock | Unsupported | The plugin launcher pins `visionset` only and leaves its dependency closure unhashed, by decision, and no hashed lock of the closure ships for 0.4.1; see [the agent plugin launcher](security.md#agent-plugin-launcher) |
| Node 24 | Stable | `.nvmrc` and the CI frontend jobs |
| Chromium | Stable | The only browser CI drives: the app, cycle, media and browser-inference suites run in Chromium |
| Firefox and Safari | Unverified | No CI suite drives either. Video import needs WebCodecs, `OffscreenCanvas` and module workers, and refuses a browser without them ([ingest](ingest.md#in-the-browser)) |
| WebCodecs video import | Stable | `frontend/media/browser/inspect.spec.ts` and `frontend/app/cycle/video-import.spec.ts`, in Chromium; the codecs available depend on the browser and platform |
| Local inference on `cpu` | Conditional | The `inference-smoke` job runs torch on cpu, with stand-in models and no real forward pass. Released checkpoints of every family are run on demand, outside CI: [real inference](inference-model-reference.md#real-inference-on-demand) |
| Local inference on `cuda` | Unverified | The runner has no GPU. Device choice and refusal of an absent device are tested against a stub: `tests/inference/test_device.py`. Earlier on-demand runs, fp32 on two GPUs (`cuda` and `cuda:1`), predate the runtime gate and are outside CI: [real inference](inference-model-reference.md#real-inference-on-demand). Evidence for the default-install runtime on real CUDA: one developer machine, narrow scope (see [local inference by platform](#local-inference-by-platform)) |
| Local inference on `mps` | Unverified | No macOS runner and no GPU. Device choice and refusal of an absent device are tested against a stub: `tests/inference/test_device.py` |
| Local inference runtime, default install | Conditional | A default dependency of the distribution with a platform marker allowlist (`pyproject.toml`); the `inference-smoke` job installs it on Linux x86_64 CPU only, and every other platform in [the platform table](#local-inference-by-platform) is unverified, limited or unsupported, including platforms where the install itself fails. The `local-inference` extra is an empty alias |
| `mlflow` extra | Conditional | `pyproject.toml` requires `mlflow-skinny>=3.18.0`; `uv.lock` and the Compose server image are at 3.18.2, and the `tracking-smoke` job runs the extra on Python 3.11 and 3.14. No other client or server version is run in CI; see [tracking](tracking.md#turning-it-on) |
| Browser inference | Conditional | A frontend package, not a pip extra: `@visionset/browser-inference`, verified in Chromium by `frontend/browser-inference/browser/efficientSam.spec.ts`. It runs one model, EfficientSAM-Ti. WebAssembly and WebGPU were each run against the reference on demand (WebGPU on one NVIDIA adapter in Chromium; [evidence](inference-model-reference.md#browser-execution-evidence)), and neither runs in CI |

## Local inference by platform

From 0.2.0 the inference runtime installs by default wherever a supported stack exists, and is
refused with a typed error elsewhere ([the decision](architecture/decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md)).
This table uses four labels, which are about *evidence*, not intent:

| Label | Meaning |
| --- | --- |
| verified | Run on that platform, and the result is recorded here |
| limited | Works, with a stated constraint that changes what the user gets |
| unsupported | No runtime is installed and the refusal is typed. Not a bug |
| unverified | The install resolves, or the code path exists, but nobody ran it on that hardware |

| Platform | Label | What is true |
| --- | --- | --- |
| Linux x86_64, CPU | limited | The `inference-smoke` job installs and loads the lock's runtime on CPU, but runs stand-in models with no real forward pass, so no real inference is verified in CI. Real forward passes are on demand ([real inference](inference-model-reference.md#real-inference-on-demand)). The PyPI wheels bundle CUDA: about a 3 GB download and 5.5 GB installed |
| Linux x86_64, CUDA | verified (limited scope) | The built wheel installed into a fresh Python 3.12 venv resolved torch 2.15.0+cu132, torchvision 0.29.2 and transformers 5.24.1, and `pip check` was clean. A real SAM point-prompt suggestion with `--device cuda` (fp16, SlimSAM) ran on one RTX 4070 and returned a polygon; an absent `cuda:7` and `mps` were refused as `INFERENCE_DEVICE_UNAVAILABLE` through the CLI, MCP and REST with no writes. Not exercised: text-prompt detection (Grounding DINO), the second GPU, other drivers. One developer machine, not CI |
| Linux aarch64 | unverified | The wheels exist on PyPI and the lock resolves; the runtime was never installed or run on aarch64 hardware |
| Windows AMD64 | limited | PyPI's torch is CPU-only, so a plain `pip install visionset` gets the CPU runtime. CUDA takes torch and torchvision from a PyTorch CUDA index first, then `pip install visionset` ([recipe](install.md#cuda-on-windows)); that recipe was checked by resolution only. Nothing was run on Windows, so both the CPU and the CUDA path are unverified on hardware |
| macOS arm64 (Apple Silicon) | unverified | The install resolves, and `mps` is a recognized device. VisionSet sets `PYTORCH_ENABLE_MPS_FALLBACK=1` at import unless you set it (`0` makes an unimplemented Metal operator raise); with it such an operator runs on the CPU inside a run that stays on `mps`. No macOS runner or hardware ran any of this, and the resolver may choose an older torch than Linux (2.11.0 on macOS older than 14) because of the macOS wheel target |
| macOS Intel (x86_64) | unsupported | No runtime is installed. PyTorch's last Intel build is 2.2.2, which carries known advisories in model loading; it is refused as `INFERENCE_SECURITY_RESTRICTED` and not shipped. No Intel hardware validated the alternative either |
| Windows ARM64, PyPy | unsupported | Base install only; `UNSUPPORTED_PLATFORM` for a local model |
| musl Linux (x86_64, aarch64), glibc older than 2.28, 32-bit Python on 64-bit Windows | unsupported | The install fails, not the runtime: the markers match, no torch wheel at or above the floor exists and no marker can name these platforms, so `pip install visionset` stops with no matching distribution. Free-threaded CPython is not in this row: the resolver finds a wheel for it. With uv, an override that removes the runtime packages installs the base product ([install](install.md#running-a-model-on-this-machine)). Nothing was run on these platforms |

On every row, manual labeling, the SDK, REST, CLI and MCP operations that need no model, HTTP
connections and the in-browser model do not depend on the runtime. A requested `cuda` or `mps`
that the machine lacks is refused, never replaced by the CPU.

## Not supported in 0.4.1

Each item below has no implementation behind it. A request for one is refused or not offered; none
is a gap a flag closes.

- **Automatic oriented-box inference.** No driver offers a task that produces `obb`, and no
  oriented-box checkpoint is admitted ([candidates](architecture/backend/model-admission.md#oriented-box-detection-candidates)). Drawing and editing oriented boxes is supported.
- **Automatic lane detection.** No driver produces `polyline`, and no lane checkpoint is admitted
  ([candidates](architecture/backend/model-admission.md#lane-detection-candidates)). Lanes are drawn, imported or written through REST, MCP or the SDK.
- **Panoptic inference.** No driver answers a panoptic task. The panoptic checkpoints reviewed carry
  no thing or stuff map ([review](architecture/backend/model-admission.md#mask2former-candidates)), and the browser brush refuses panoptic painting.
- **Automatic point-cloud tracking.** Detection association reads pixels, so a point-cloud sequence
  is refused with `UNSUPPORTED_MEDIA`. Tracks on a scan sequence are made by hand.
- **Temporal mask propagation as a tracking mode.** `mask_propagation` is refused with
  `TRACKING_MODE_UNSUPPORTED` on every surface and shown withheld in the browser
  ([why](architecture/backend/inference.md#video)). Carrying keyframes through frames runs on the
  four SAM 2.1 checkpoints admitted for it ([propagating from keyframes](annotations.md#propagating-from-keyframes)).
- **Any browser model other than EfficientSAM-Ti**, and EfficientSAM-Ti is not a curated model:
  its execution is verified in Chromium on WebAssembly and WebGPU ([evidence](inference-model-reference.md#browser-execution-evidence)), but its admission is pending, so
  it is an explicit download that shows the verdict. The other registry entries are experimental
  and not offered ([status](inference-model-reference.md#browser-models-and-their-status)). No pose, detection, classification or
  semantic model runs in the browser.
- **SAM 3 as an offered model.** The checkpoint is denied admission (weights under the SAM License)
  and is listed disabled with its reason; a connection somebody already made keeps working
  ([verdicts](architecture/backend/model-admission.md#verdicts-recorded-today)).
- **Depth estimation beyond one indoor model, or in the browser.** `Task.DEPTH` is offered only
  for a curated checkpoint admitted as metric, and one is, TIPSv2 B/14 DPT, trained indoors and
  answering within 10 m ([depth candidates](architecture/backend/model-admission.md#depth-candidates)).
  No outdoor metric model, no relative or inverse depth, no depth pre-label and no browser
  estimate exist; one trainer target lists `depth`, `yolo26-depth`, and an asset carries one
  map, not several.
- **Model-assisted transcription and a recognition trainer.** `text_recognize` is a defined task
  and prompt kind, and a recognition run writes into a text class's transcription attribute, but
  no recognition checkpoint is admitted, so no connection is offered it. No trainer target lists a
  recognition task, so no export is offered for training one.
- **ICDAR evaluation against an export.** The ICDAR evaluation scripts have not been run on an
  `icdar2015` export. A legibility attribute must be a boolean: a select cannot say which option
  means unreadable.
- **Designating a transcription in the browser.** The schema editor has no control to designate a
  transcription or to remove a designation; both are done by a schema file through REST, the CLI,
  MCP or the SDK. The annotator edits the transcription once a class designates one
  ([Text regions](schemas.md#text-regions)).
- **3D lanes as a task and full nuScenes fidelity**, as the [evidence table](#evidence-and-status) states.

### What each admitted checkpoint answers

Read from the drivers' declared offers. A tracking mode is a workflow over a `detect` offer, not an
offer, so a model listed for `detect` is not thereby claimed to track.

| Checkpoints | Task, prompt, answer |
| --- | --- |
| SlimSAM-uniform-77; SAM 2.1 Hiera tiny, small, base-plus, large | `segment` from `point_suggest` and from `box_suggest`, in polygons; `detect` from `point_suggest`, in boxes. Interactive only: refuses pre-labeling |
| SAM 3 (denied) | `segment` and `detect` from `point_suggest` |
| Grounding DINO tiny, base | `detect` from `text_detect`, in boxes |
| OWLv2 base ensemble, OWL-ViT base patch32 | `detect` from `text_detect`, in boxes |
| RF-DETR nano, small, medium, large | `detect` from `class_list` (COCO's 80 categories), in boxes |
| RF-DETR-Seg nano to 2XLarge | `segment` from `class_list` (COCO's 80 categories), in masks |
| D-FINE small, medium, large, xlarge (COCO) | `detect` from `class_list` (COCO's 80 categories), in boxes |
| SigLIP 2 base patch16-224 | `classify` from `text_detect`, in whole-image tags |
| UperNet ConvNeXt tiny, base | `semantic` from `class_list` (ADE20K's 150 categories), in masks |
| RTMPose-m COCO 256x192 | `pose` from `box_suggest`, in COCO's 17 keypoints, behind a detector, as a proposal |
| EfficientSAM-Ti, in the browser | `segment` from `point_suggest`, in masks; pending admission |

The RTMPose-m entry is this project's ONNX conversion. Its backbone was pre-trained on AI Challenger
as well as COCO, and AI Challenger's terms could not be read; that is a lineage caveat recorded
beside the admitted verdict, not a block ([lineage](limitations.md#models), [admission](architecture/backend/model-admission.md#verdicts-recorded-today)).

## Scope freezes and deferrals

Outside the mandatory scope of 0.1.0 and 0.2.0, as set by epic #1310 and carried forward by #1711. Except for
dataset embeddings, none is part of 0.3.0, 0.3.1, 0.4.0 or 0.4.1 either:

- ROS 2 and MCAP
- synchronized multisensor data
- VLA, LeRobot and RLDS formats
- new foundation models
- embeddings
- advanced 3D segmentation

These are not approved future work: no maintainer has scheduled them. [Limitations](limitations.md)
names four of them as possible future work. New foundation models are out of the mandatory scope
and are not named there, and dataset embeddings have shipped since
([support tiers](surfaces.md#support-tiers)).

## Maintainer decisions

Decided on 2026-12-01, for matrix version 2 and 0.1.0. 0.2.0 carried each decision forward
unchanged, and so do 0.3.0, 0.3.1, 0.4.0 and the 0.4.1 candidate; whether it stands is part of the maintainer's go/no-go. Issue #1311 requires a documented maintainer decision
for any omission from the required baseline, and the evidence gap is what each decision weighed.

### Baseline tasks ratified as Conditional

These four required baseline tasks ship as Conditional, not Stable. Their evidence gaps
stay as the documented limitation in the [evidence table](#evidence-and-status). A new reader or
a new tool changes the gap, and the status moves only by a later decision.

| Item | Status | Evidence gap |
| --- | --- | --- |
| Oriented boxes as Conditional for 0.1.0 | Ratified | At ratification no independent reader of `dota` output existed; `ultralytics`' DOTA converter now reads it (#1322), but not the DOTA devkit. `yolo-obb` is trained for one epoch by `ultralytics`, which is a smoke and not evidence of quality |
| Semantic segmentation as Conditional for 0.1.0 | Ratified | The only independent reader is a test-local PNG decoder over VisionSet's own layout. The browser's brush paints, erases and reviews masks; the gap is the reader, not the authoring path |
| 2D lanes as Conditional for 0.1.0 | Ratified | Each lane format has a test-local reader and none a third-party tool; one importer for five exporters. The `openlane-2d` `uv` layout gap named at ratification is closed (#365) |
| Point-cloud 3D cuboids as Conditional for 0.1.0 | Ratified | The independent reader of the `kitti` export is test-authored from the published conventions, not the official devkit's code or a third-party loader; real-data evidence is opt-in and does not run in CI |

### Approved future work

Three P2 items are deferred past 0.1.0. They are unsupported today, accepted as later work, and
stated publicly in [Limitations](limitations.md#possible-future-work). Approval schedules nothing
and promises no release.

| Item | Status | Stated in |
| --- | --- | --- |
| MixUp, CutMix and Copy-Paste (#1251) | Approved future work | [Limitations](limitations.md#possible-future-work); [design gate](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-mixup-cutmix-and-copy-paste) |
| Advanced geometric augmentation packs (#1252) | Approved future work | [Limitations](limitations.md#possible-future-work) |
| Plugin directory submissions (#1269) | Approved future work | [Limitations](limitations.md#possible-future-work) |

## How the matrix stays honest

[`tests/formats/test_support_matrix_doc.py`](../../tests/formats/test_support_matrix_doc.py)
reads this page's tables and fails when:

- a test, test function or end-to-end spec it cites does not exist, or a cited path is a
  directory;
- a format named in an Import or Export cell is not in `verification.json`, lacks that direction,
  or does not carry a geometry the task uses (for depth, a plugin that does not read or write depth
  maps), or a cell is neither `None` nor a list of formats;
- a `None` cell sits beside a format that carries the task on the task's modality;
- a status is not one the Categories table marks as a status, a task or platform row has no owner
  or source, or a surface row has an unknown status;
- a Stable task lacks an export, an independent reader that `verification.json` records, or a
  workflow row;
- a required baseline task rated below Stable is missing from the decisions table, or its decision is not Ratified, or a decision is still marked as needed;
- an approved deferral is not recorded as Approved future work, or its issue is missing from the limitations page;
- the matrix version is not a positive integer, the decision date is not a date, or the pinned commit is not a hash or is not in the repository (checked only in a full clone).

The test checks that the page cites real things. It does not run them, and it cannot tell
whether a claim is true. That is the release candidate's job: before each RC, every row is
reconciled against the build, the pinned commit and matrix version are advanced together, and a
row whose evidence no longer holds changes its status or its limit rather than waiting for the
next pass.
