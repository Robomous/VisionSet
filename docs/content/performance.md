# Performance

This page records what VisionSet's SDK services cost on datasets of a known size, on one
named machine, and the thresholds derived from those measurements. Every number here was
measured by `scripts/bench_baseline.py`. Nothing on this page claims anything about a size that
was not run: the [supported envelope](#the-supported-envelope) is the largest of each kind that
was measured, and anything bigger is [not tested](#not-tested).

## The supported envelope

| Kind | Largest measured | Shape |
| --- | --- | --- |
| Image collection | **5,000 images**, 594 MB | 640x480 JPEG (q85, about 119 KB each), 3 boxes per image (15,000 labels), imported as COCO and ingested as a plain directory |
| Long sequence | **3,000 frames**, 276 MB | One MOTChallenge sequence, 640x360 JPEG, 12 tracks present in every frame (36,000 tracked boxes) |
| Point-cloud scan set | **60 scans**, 115 MB | Binary PCD, `x y z intensity` float32, 120,000 points per scan |
| Pre-processing | **12,000 images written** from 5,000 sources, 7,000 of them variants | `letterbox` 640x640, `hflip`, `brightness_contrast`, 2 variants per train asset |

The thresholds below apply to those sizes on that hardware. They are not a guarantee for a
larger dataset or a slower machine. The per-item cost of most operations stayed flat across
500, 2,000 and 5,000 images (see [Scaling](#scaling)), so a rough estimate for another size is
reasonable, but it is an estimate and not a tested limit.

## How it is measured

```mermaid
flowchart LR
    G["generate data<br/>PIL JPEGs, COCO JSON,<br/>MOT gt.txt, binary PCD"] --> P["parent process<br/>one child per scenario"]
    P -->|"spawn python bench_baseline.py --child"| C["child process<br/>opens the workspace"]
    C --> M["Meter<br/>perf_counter wall time<br/>disk sampler thread"]
    M --> S["kernel services<br/>IngestService, ImportService,<br/>ReleaseService, ..."]
    S --> W[("workspace<br/>visionset.db + blobs/")]
    C -->|"peak RSS, wall, disk, details"| R["result JSON"]
    R --> P
    P --> O["report.json<br/>report.md"]
    P -.->|"SIGKILL halfway"| K["crash child<br/>claimed ingest job"]
    K --> W
```

- **Data is generated at run time** into a work directory, never committed: textured JPEGs with
  seeded grain (Pillow), a COCO instances file, a MOT sequence with `seqinfo.ini` and
  `gt/gt.txt`, and binary PCD scans. Every generator is seeded, so two runs produce the same
  bytes and the same split folds.
- **The real services, not the CLI.** Each scenario calls the kernel service a REST route, CLI
  command or MCP tool calls, with the same arguments a surface passes. Import is
  `ImportService.inspect` and then `commit`. Export is `ReleaseService.export` followed by the
  `shutil.make_archive` that the `export.release` background job runs, so its disk peak
  includes the directory and the zip together.
- **One fresh process per scenario.** Peak RSS is that child's own high-water mark
  (`VmHWM` in `/proc/self/status`, `ru_maxrss` where `/proc` is absent), read after `exec`.
  `ru_maxrss` alone would carry the parent's peak across `fork`, so it is not used on Linux.
  It covers one scenario and not everything before it, and includes interpreter start-up and
  imports: a child's RSS before it does any work is about 21 MiB. The table below was
  recorded when the child read `ru_maxrss`, which floors each figure at the parent's peak of
  about 44 MiB at spawn; every figure in it is above that.
- **Wall time covers the operation only.** Opening the workspace and post-checks are outside
  the timed region (in `recovery` too: open is recorded as `open_s` and is not in the wall time).
  Opening a 5,000-asset workspace took 8 ms.
- **Peak extra disk** is the largest growth of the workspace plus the scenario's scratch
  directory over its starting size. A sampler thread walks the tree every 250 ms, backing off
  to twenty times the duration of its own last walk so it cannot take more than about 5% of
  the interpreter from the timed work. A peak shorter than one interval can be missed.
- **Every scenario checks its own result** (assets created, labels written, folds summing to
  the release, files exported) and the run fails if any check fails. A fast wrong answer is
  not recorded.

| Scenario | What runs |
| --- | --- |
| `ingest` | `SourceService.register_images` (or `register_point_clouds`) then `IngestService.ingest` into a new workspace |
| `import` | `ImportService.inspect` and `commit`: COCO for images, MOT for the sequence |
| `curate` | Start the imported batch and its job, complete them, and `DatasetService.promote`. For images, 50 single-box `AnnotationService.add` calls are timed individually first |
| `browse` | `DatasetService.asset_page` with 100 assets per page, at up to 50 offsets spread over the trunk |
| `publish` | `ReleaseService.publish` with a 0.7/0.2/0.1 split |
| `verify` | `ReleaseService.verify` (re-hash every blob) and `ReleaseService.assignment` (the split folds) |
| `assess` | `ReleaseService.assess_recipe` for `ultralytics`, timed cold, then repeated |
| `export` | `ReleaseService.export` as `ultralytics` (images) or `mot` (sequence), then zip |
| `export-recipe` | The same export with the recipe above |
| `points` | `IngestService.points` at the default 500,000-point budget for every scan cold, then one scan 20 times cached |
| `recovery` | See [Crash recovery](#crash-recovery) |

## The recorded baseline

```
commit 5a0213b6 (harness), VisionSet 0.0.1b4, run 2026-11-29
12th Gen Intel Core i7-12700K, 20 logical CPUs, 61.3 GiB RAM
Linux 7.0.0-44-generic x86_64, CPython 3.13.12, work directory on btrfs (NVMe SSD)
uv run python scripts/bench_baseline.py --profile baseline --workdir workspace-data/bench
total 777 s, data generation included
```

The machine is a shared desktop and was not otherwise idle; see [Variance](#variance).

| Dataset | Items | Scenario | Wall (s) | ms / item | Peak RSS (MiB) | Peak extra disk (MiB) | Latency |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| images-small | 500 | ingest | 7.58 | 15.2 | 86 | 66 | |
| images-small | 500 | import | 4.84 | 9.7 | 102 | 65 | |
| images-small | 500 | curate | 0.79 | 1.6 | 82 | 1 | annotate write p50 10.9 / p95 14.0 ms |
| images-small | 500 | browse | 0.16 | 0.3 | 81 | 0 | asset page p50 30.8 / p95 35.5 ms |
| images-small | 500 | publish | 0.28 | 0.6 | 87 | 0 | |
| images-small | 500 | verify | 0.06 | 0.1 | 85 | 0 | |
| images-small | 500 | assess | 0.13 | 0.3 | 103 | 0 | |
| images-small | 500 | export | 1.27 | 2.5 | 89 | 113 | |
| images-small | 500 | export-recipe | 17.06 | 34.1 | 113 | 416 | |
| images-medium | 2,000 | ingest | 26.66 | 13.3 | 100 | 259 | |
| images-medium | 2,000 | import | 18.59 | 9.3 | 153 | 263 | |
| images-medium | 2,000 | curate | 1.63 | 0.8 | 87 | 2 | annotate write p50 17.0 / p95 33.3 ms |
| images-medium | 2,000 | browse | 0.94 | 0.5 | 86 | 0 | asset page p50 43.1 / p95 56.9 ms |
| images-medium | 2,000 | publish | 1.09 | 0.5 | 111 | 2 | |
| images-medium | 2,000 | verify | 0.27 | 0.1 | 106 | 0 | |
| images-medium | 2,000 | assess | 0.63 | 0.3 | 166 | 0 | |
| images-medium | 2,000 | export | 5.09 | 2.5 | 108 | 451 | |
| images-medium | 2,000 | export-recipe | 64.52 | 32.3 | 194 | 1,662 | |
| images-large | 5,000 | ingest | 65.49 | 13.1 | 123 | 645 | |
| images-large | 5,000 | import | 45.68 | 9.1 | 244 | 656 | |
| images-large | 5,000 | curate | 3.37 | 0.7 | 100 | 3 | annotate write p50 30.4 / p95 63.2 ms |
| images-large | 5,000 | browse | 3.48 | 0.7 | 94 | 0 | asset page p50 60.5 / p95 88.3 ms |
| images-large | 5,000 | publish | 2.69 | 0.5 | 156 | 5 | |
| images-large | 5,000 | verify | 0.69 | 0.1 | 148 | 0 | |
| images-large | 5,000 | assess | 1.72 | 0.3 | 281 | 0 | |
| images-large | 5,000 | export | 12.90 | 2.6 | 146 | 1,128 | |
| images-large | 5,000 | export-recipe | 153.13 | 30.6 | 357 | 4,156 | |
| images-large | 5,000 | recovery | 153.20 | 30.6 | 129 | 324 | |
| sequence | 3,000 | import | 61.86 | 20.6 | 401 | 357 | |
| sequence | 3,000 | curate | 1.20 | 0.4 | 89 | 1 | |
| sequence | 3,000 | publish | 9.52 | 3.2 | 272 | 14 | |
| sequence | 3,000 | verify | 0.95 | 0.3 | 269 | 0 | |
| sequence | 3,000 | export | 6.42 | 2.1 | 263 | 525 | |
| scans | 60 | ingest | 4.72 | 78.6 | 85 | 111 | |
| scans | 60 | points | 0.77 | 12.8 | 150 | 0 | cold p50 12.7 / p95 13.3 ms; cached p50 0.3 / p95 0.4 ms |
| scans | 60 | curate | 1.08 | 17.9 | 80 | 0 | |
| scans | 60 | publish | 0.05 | 0.9 | 79 | 0 | |
| scans | 60 | verify | 0.07 | 1.1 | 82 | 0 | |

Within some rows, the time divides as follows:

- **Import** at 5,000 images: `inspect` 7.3 s and `commit` 38.4 s. For the sequence: `inspect`
  4.2 s and `commit` 57.7 s. A sequence frame costs about twice a COCO image because it carries
  four times the labels plus the track and occurrence rows.
- **Export** at 5,000 images: the plugin wrote in 1.7 s and the zip took 11.2 s. With the
  recipe: 93.0 s writing and 60.2 s zipping.
- **The split** (`assignment`) took 0.11 s at 5,000 assets and 0.38 s for the sequence. Verify
  re-hashed 5,000 blobs (594 MB) in 0.58 s.
- **Assessment repeated** at 5,000 assets took 1.51 s against 1.72 s cold: a repeat costs about
  the same as the first call, which is
  [#1293](https://github.com/Robomous/VisionSet/issues/1293) (no cache yet).

### Variance

The same machine, two runs of `--images 5000 --scenarios ingest,recovery` after the baseline:

| Run | ingest (s) | recovery: re-ingest (s) | crash child reached item 2,500 after (s) |
| --- | ---: | ---: | ---: |
| baseline | 65.5 | 153.2 | 35.8 |
| repeat | 68.4 | 64.1 | 88.4 |
| `--images 2000` | 26.3 | 29.1 | 13.8 |

The baseline's 153 s recovery is an outlier. In the repeat, re-ingesting after the crash cost the
same as a fresh ingest, and the 2,000-image run agrees. The crash child's own pace varied by
2.5x between runs that did identical work. That spread on a desktop that was not idle is why
the thresholds below have 3x headroom and not less.

### Scaling

Per-item cost from 500 to 5,000 images, in ms per image:

| Scenario | 500 | 2,000 | 5,000 | Shape |
| --- | ---: | ---: | ---: | --- |
| ingest | 15.2 | 13.3 | 13.1 | linear |
| import | 9.7 | 9.3 | 9.1 | linear |
| publish | 0.56 | 0.55 | 0.54 | linear |
| verify | 0.12 | 0.14 | 0.14 | linear |
| assess | 0.26 | 0.32 | 0.34 | slightly superlinear |
| export | 2.5 | 2.5 | 2.6 | linear (mostly the zip) |
| export-recipe | 34.1 | 32.3 | 30.6 | linear |
| asset page (one page, p50 ms) | 30.8 | 43.1 | 60.5 | grows with the trunk; see [Findings](#findings) |
| annotate write (one call, p50 ms) | 10.9 | 17.0 | 30.4 | grows with the job; see [Findings](#findings) |

Peak RSS grows with the dataset and not with the work done: import used 102, 153 and 244 MiB
(about 30 KB per imported asset on top of start-up), and the sequence import, with 12 labels per
frame, reached 401 MiB at 3,000 frames. Disk after an ingest or import is about 1.1 times the
source bytes (stored blobs plus thumbnails and rows). An export briefly needs about twice the
exported bytes, because the directory and its zip exist at the same time. The recipe export
peaked at 4.1 GiB for a 594 MB release: base images are upscaled to 640x640, the train fold
gains two variants each, and the zip doubles that.

## Findings

None of these blocks the envelope above. Each is recorded with its numbers so it is not lost.
None was fixed in this change.

- **A class-filtered trunk page reads every member's labels.** `DatasetService.asset_page` with
  `label_classes` (`GET /datasets/{id}/assets?label_class=…`) hydrates every candidate before it
  windows. At 5,000 assets one filtered page took **1.99 s p50 / 2.01 s p95**, against 60 ms for
  an unfiltered page (5 samples, separate run at commit `b0ed140f`). The cost is linear in trunk
  size, so a trunk ten times larger would take about 20 s per request. The `q` name filter takes
  the same path but stops at the asset row. `useDatasetAssetWindow` in `ui-core` sends this filter,
  but no screen in this repository calls it yet.
- **An unfiltered trunk page grows with the trunk.** Every page lists the whole membership and
  the whole change log before it windows, so p50 went from 31 ms at 500 assets to 61 ms at 5,000.
  This is still well inside interactive at the measured sizes.
- **An annotation write grows with the job it is written into.** `AnnotationService.add`
  refreshes its job's progress map, and an approved batch without a partition, which includes
  every imported batch, is one job. A single-box write took p50 30 ms / p95 63 ms in a
  5,000-asset job, against 11 / 14 ms in a 500-asset one. Partitioning a batch (`BySize`) keeps
  jobs small.
- **A repeated recipe assessment costs as much as the first.** 1.51 s against 1.72 s at 5,000
  assets with 2 variants. Tracked in [#1293](https://github.com/Robomous/VisionSet/issues/1293).
- **A recipe export has no budget.** 5,000 sources with 2 variants wrote 12,000 images
  (10,500 in the train fold) and peaked at 4.1 GiB of extra disk with nothing estimating it beforehand.
  Bounding it is [#1248](https://github.com/Robomous/VisionSet/issues/1248).

## Thresholds

**Derivation:** each ceiling is **3x** the measured value at the largest measured size, rounded up
(wall time to the next whole second below 10 s and to the next 5 s above; RSS to the next 10 MiB).
The recovery wall ceiling uses the repeat run (64.1 s) and not the disturbed baseline (153.2 s),
which still falls inside it. The 3x factor comes from the [variance](#variance) observed: the same
work on the same machine varied by up to 2.5x between runs. These are regression tripwires for
comparable hardware. They are not service-level objectives, and they say nothing about larger
datasets.

| Dataset | Scenario | Wall ceiling (s) | Peak RSS ceiling (MiB) |
| --- | --- | ---: | ---: |
| images-large (5,000) | ingest | 200 | 370 |
| images-large | import | 140 | 740 |
| images-large | curate | 15 | 300 |
| images-large | browse (50 pages) | 15 | 290 |
| images-large | publish | 9 | 470 |
| images-large | verify | 3 | 450 |
| images-large | assess | 6 | 850 |
| images-large | export | 40 | 440 |
| images-large | export-recipe | 460 | 1,080 |
| images-large | recovery | 200 | 390 |
| sequence (3,000) | import | 190 | 1,210 |
| sequence | curate | 4 | 270 |
| sequence | publish | 30 | 820 |
| sequence | verify | 3 | 810 |
| sequence | export | 20 | 790 |
| scans (60) | ingest | 15 | 260 |
| scans | points | 3 | 460 |
| scans | curate | 4 | 240 |
| scans | publish | 1 | 240 |
| scans | verify | 1 | 250 |

Interactive latencies at 5,000 assets, at the same 3x: an unfiltered trunk page under **270 ms
p95**, a single annotation write under **190 ms p95**, a cold point sample of a 120,000-point
scan under **40 ms p95**.

Two mechanisms hold these thresholds:

- **`--compare`** is for the same machine, by hand. `--compare <earlier report.json>` exits 1
  when a scenario of the same dataset and size takes more than `--headroom` (default 3) times
  the earlier wall time or peak RSS, and names it. It also exits 1 for a scenario that is in
  the earlier report and missing from this run, unless `--only` left its dataset out or
  `--scenarios` excluded it, and it refuses a `--report` that would overwrite the file it
  compares against.
- **`tests/scripts/test_bench_baseline.py`** runs in the default suite. It runs the `quick`
  profile's image scenarios (12 images, about 6 s) and checks every count, the crash and the
  recovery. Its bounds are 30 s and 1 GiB per scenario: they catch a broken harness or an
  order-of-magnitude regression on any CI runner, not a 3x drift. `VISIONSET_BENCH=1` adds the
  sequence and scan datasets.

The `baseline` profile is not run in CI. A shared runner is not the machine above, and a
wall-clock gate there fails for reasons that have nothing to do with the change under test.

## Crash recovery

The `recovery` scenario reproduces a worker dying mid-ingest and measures the documented
remedy: it re-ingests the source in a fresh process. It does not resume the crashed job, whose
row stays `running`. A child process enqueues an ingest
job and a `ingest.resume` background job, claims it as the dispatcher does, and runs it with an
image processor that sends `SIGKILL` to its own process when it starts decoding item `n/2 + 1`.
Killing at a fixed item keeps the run deterministic, and it means the kill lands between two
blob writes, never inside one. A fresh child opens the workspace (untimed in the wall figure) and then times:

| Step | 5,000 images |
| --- | --- |
| `WorkspaceService.open` over the killed process's WAL (reported as `open_s`, outside the wall time) | 8 ms |
| `JobQueue.sweep_orphans` (what `JobRunner.start` runs first) | 23 ms, 1 orphan settled `failed`, not re-queued |
| ingest the source again (the documented remedy) | 64-153 s, all 5,000 assets, no stray temp files in `blobs/` |

The crashed `ingest_job` row stays `running` as the record of the crash, as
[background jobs](background-jobs.md) describes. The 2,500 blobs the dead run had already stored are
deduplicated on re-ingest, but the files are decoded and hashed again, so recovery costs about one
full ingest.

## Progress and cancellation

This is what the shipped code does. The harness measured none of it beyond the crash above.

| Operation | Where it runs | Progress | Cancellation |
| --- | --- | --- | --- |
| Ingest over REST | `ingest.resume` background job | `processed` / `total` on the `ingest_job` row, written after every file | Checked once, before the first file. A running ingest cannot be stopped |
| Ingest from the CLI | inline | on the `ingest_job` row, for another process to read | Ctrl-C leaves the row at `running`. Ingesting again resolves it |
| Import (CLI, MCP) | inline. There is no REST import | MCP: one progress notification per stored file when the client sends a `progressToken` | None beyond interrupting the process. Nothing is written until the commit transaction |
| Export over REST | `export.release` background job | Final count only. An exporter has no progress channel | Checked once, before writing. A refused or failed export leaves no partial directory |
| Publish, verify, promote, recipe assessment | inside the request | none | none |
| Pre-labeling | background job | per asset | Cooperative, polled between assets |
| Weight download, integrity check | background jobs | bytes, files | Checked once, before starting |

[Background jobs](background-jobs.md#limits-stated) states the dispatcher's own limits. Progress
writes from the generic reporter are throttled to one per `VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S`
(0.5 s by default).

## Limits the code enforces

These are refusals or bounds in the code, not measured ceilings. Each page that owns one says why
it is there.

| Limit | Value | Owner |
| --- | --- | --- |
| Points in one scan | 10,000,000, and 512 MiB of point data | [media.md](media.md#point-cloud-scans) |
| Viewer point budget | 1,000 to 2,000,000, default 500,000 | [media.md](media.md#thinned-points-for-a-viewer) |
| Decoded point-sample cache | 128 MiB per workspace | [media.md](media.md#thinned-points-for-a-viewer) |
| Annotation text files read by an importer | 128 MiB (most JSON/XML 512 MiB) | [security.md](security.md#untrusted-imports-and-media) |
| Frames in one video import | 100,000; 40,000,000 pixels per frame; 16 open imports | `MAX_IMPORT_FRAMES`, `MAX_FRAME_PIXELS`, `MAX_OPEN_IMPORTS` in [`video_import_service.py`](../../src/visionset/kernel/services/video_import_service.py) |
| Variants per asset | 0 to 8 | [preprocessing.md](preprocessing.md#the-grammar) |
| Upload request | 16 GiB, 4 GiB per part | [security.md](security.md#untrusted-imports-and-media) |
| Job workers | 1 by default (`VISIONSET_JOB_WORKERS`) | [background-jobs.md](background-jobs.md#settings) |

## The UI

Browser frame times are measured by the separate annotator benchmark, not by this harness:
220 annotations on a 4K asset hold 60 fps for pan and drag with no stalls, and the zoom is the
first gesture to drop frames under CPU throttling. The scene, the instrument and the recorded
baseline are in [annotations.md](annotations.md#the-performance-benchmark). The server half of
responsiveness is the `browse` and `curate` latency rows above. Nothing here measures the two
together through a real browser against a large workspace.

## Not tested

- More than 5,000 images, 3,000 sequence frames, 60 scans or 120,000 points per scan.
- Images larger than 640x480, or byte sizes other than about 119 KB per image.
- Formats other than COCO and MOT in, and `ultralytics` and `mot` out.
- Polygons, masks, keypoints and 3D labels at scale. Every generated label is a box.
- Video imports (`VideoImportService`), thumbnail backfill, pre-labeling and inference.
- Concurrency: more than one writer, `VISIONSET_JOB_WORKERS` above 1, requests while a job runs.
- The REST, CLI and MCP surfaces themselves: serialization and transport add cost that is not
  measured here.
- Spinning disks, network filesystems, macOS, Windows, and Python versions other than 3.13.
- A browser session against a large workspace.
- Free-disk exhaustion, and memory pressure.

## Running it

```sh
# seconds: the default suite's tier, every dataset
uv run python scripts/bench_baseline.py --profile quick

# about 13 minutes on the machine above; put the work directory on a real disk
uv run python scripts/bench_baseline.py --profile baseline --workdir workspace-data/bench

# one kind, other sizes, a subset of scenarios
uv run python scripts/bench_baseline.py --profile baseline --only images --images 1000 \
  --scenarios ingest,import,curate,publish

# compare with an earlier report; exits 1 past 3x
uv run python scripts/bench_baseline.py --profile baseline --compare old/report.json
```

The report is written as `report.json` and `report.md` in the work directory, or wherever
`--report` points. Each report records the machine, the commit (and whether the tree was dirty),
every dataset's characteristics, and the exact command. The generated data and workspaces are
deleted at the end unless `--keep` is passed. `workspace-data/` is git-ignored, so it is a safe
place for a work directory. A work directory on `tmpfs` gets a warning, because its disk numbers
describe memory.
