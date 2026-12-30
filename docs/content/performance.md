# Performance

This page records what VisionSet's SDK services cost on datasets of a known size, on one
named machine, and the thresholds derived from those measurements. Every number here was
measured by `scripts/bench_baseline.py`, the [large-scan](#large-scans) numbers by
`scripts/bench_point_clouds.py`, and the [vector index](#vector-index) numbers by
`scripts/bench_vector_index.py`. Nothing on this page claims anything about a size that
was not run: the [supported envelope](#the-supported-envelope) is the largest of each kind that
was measured, and anything bigger is [not tested](#not-tested).

## The supported envelope

| Kind | Largest measured | Shape |
| --- | --- | --- |
| Image collection | **5,000 images**, 594 MB | 640x480 JPEG (q85, about 119 KB each), 3 boxes per image (15,000 labels), imported as COCO and ingested as a plain directory |
| Long sequence | **3,000 frames**, 276 MB | One MOTChallenge sequence, 640x360 JPEG, 12 tracks present in every frame (36,000 tracked boxes) |
| Point-cloud scan set | **60 scans**, 115 MB | Binary PCD, `x y z intensity` float32, 120,000 points per scan |
| Single large scan | **10,000,000 points**, 160 MB | The same PCD layout, one scan at a time ([Large scans](#large-scans)) |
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
| `analytics`, `analytics-counts`, `analytics-warm`, `analytics-cold`, `analytics-jobs` | See [Analytics](#analytics) |
| `assess` | `ReleaseService.assess_recipe` for `ultralytics`, timed cold, then repeated |
| `export` | `ReleaseService.export` as `ultralytics` (images) or `mot` (sequence), then zip |
| `export-recipe` | The same export with the recipe above |
| `points` | `IngestService.points` at the default 500,000-point budget for every scan cold, then one scan 20 times cached |
| `recovery` | See [Crash recovery](#crash-recovery) |

## The recorded baseline

```
VisionSet 0.0.1b4, every scenario above except analytics, run 2026-11-29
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
| images-small | 500 | curate | 0.79 | 1.6 | 82 | 1 | annotate write p50 11.5 / p95 12.0 ms |
| images-small | 500 | browse | 0.16 | 0.3 | 81 | 0 | asset page p50 30.8 / p95 35.5 ms |
| images-small | 500 | publish | 0.28 | 0.6 | 87 | 0 | |
| images-small | 500 | verify | 0.06 | 0.1 | 85 | 0 | |
| images-small | 500 | assess | 0.13 | 0.3 | 103 | 0 | |
| images-small | 500 | export | 1.27 | 2.5 | 89 | 113 | |
| images-small | 500 | export-recipe | 17.06 | 34.1 | 113 | 416 | |
| images-medium | 2,000 | ingest | 26.66 | 13.3 | 100 | 259 | |
| images-medium | 2,000 | import | 18.59 | 9.3 | 153 | 263 | |
| images-medium | 2,000 | curate | 1.63 | 0.8 | 87 | 2 | annotate write p50 11.5 / p95 16.1 ms |
| images-medium | 2,000 | browse | 0.94 | 0.5 | 86 | 0 | asset page p50 43.1 / p95 56.9 ms |
| images-medium | 2,000 | publish | 1.09 | 0.5 | 111 | 2 | |
| images-medium | 2,000 | verify | 0.27 | 0.1 | 106 | 0 | |
| images-medium | 2,000 | assess | 0.63 | 0.3 | 166 | 0 | |
| images-medium | 2,000 | export | 5.09 | 2.5 | 108 | 451 | |
| images-medium | 2,000 | export-recipe | 64.52 | 32.3 | 194 | 1,662 | |
| images-large | 5,000 | ingest | 65.49 | 13.1 | 123 | 645 | |
| images-large | 5,000 | import | 45.68 | 9.1 | 244 | 656 | |
| images-large | 5,000 | curate | 3.37 | 0.7 | 100 | 3 | annotate write p50 12.2 / p95 15.4 ms |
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
- **Assessment repeated** at 5,000 assets took 1.51 s against 1.72 s cold on this run, which
  predates the [assessment cache](preprocessing.md#the-assessment-cache)
  ([#1293](https://github.com/Robomous/VisionSet/issues/1293)); with it a repeat skips the
  format (20,000 assets at 8 variants through `assess_recipe`: 18.8 to 19.6 s cold, 1.06 to
  1.64 s repeated).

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

### Re-verified

Re-run on 2026-11-30 at commit `9aaed686`, the same machine, the same command and the same work
directory filesystem, as one run. Apart from three rows, every baseline row is within 10% of the table above in wall
time (rows under 0.1 s aside) and every peak RSS is within 10%; no row is near its ceiling. The three:

| Dataset | Scenario | Recorded wall (s) | Re-run wall (s) | Note |
| --- | --- | ---: | ---: | --- |
| images-large | recovery | 153.2 | 70.7 | The re-ingest is the outlier described above; 70.7 s sits with the repeat run's 64.1 s |
| scans | ingest | 4.72 | 2.74 | Three further runs of only this scenario gave 2.80, 2.82 and 2.85 s |
| scans | curate | 1.08 | 0.64 | Three further runs gave 0.65, 0.65 and 0.64 s |

The large-scan table was re-run at the same commit as well (one run, three repeats): every time
is within 6% of the one recorded and every peak RSS within 1 MiB, including 429 MiB for a viewer
sample at the 10,000,000-point cap. The recorded table is left as it was; a faster re-run is not
a reason to tighten the thresholds, which exist to absorb the variance above. The re-run's `report.json` is not committed; the figures above are copied from it.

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
| annotate write (one call, p50 ms) | 11.5 | 11.5 | 12.2 | flat; see [note](#annotation-write-re-measured) |

Peak RSS grows with the dataset and not with the work done: import used 102, 153 and 244 MiB
(about 30 KB per imported asset on top of start-up), and the sequence import, with 12 labels per
frame, reached 401 MiB at 3,000 frames. Disk after an ingest or import is about 1.1 times the
source bytes (stored blobs plus thumbnails and rows). An export briefly needs about twice the
exported bytes, because the directory and its zip exist at the same time. The recipe export
peaked at 4.1 GiB for a 594 MB release: base images are upscaled to 640x640, the train fold
gains two variants each, and the zip doubles that.

## Large scans

The recorded baseline above is 60 scans of 120,000 points. `scripts/bench_point_clouds.py`
measures the other end: one scan at a time, up to the 10,000,000-point cap, through the real
reader (`StdlibPointCloudProcessor`) and `IngestService`. Every repeat of every operation runs in
a fresh child process, so a peak RSS is that one run's own and an earlier repeat's leftovers are
not in it. It is **peak RSS above the process's RSS when the operation started**, read from the
kernel's high-water mark, so interpreter and import cost are not in it. The table gives the median
time over the repeats and the **largest** peak over them.

**Host.** 12th Gen Intel(R) Core(TM) i7-12700K, 20 logical CPUs, 61.3 GiB RAM, Linux
7.0.0-44-generic, Python 3.13.12, numpy not installed (the reader is stdlib), commit `ebda715e`
with the benchmark script itself uncommitted (the report records the tree as dirty). Scans and
workspaces were on btrfs. One run, three repeats per operation; p50 is the median of the three.

| Scan | File MiB | Operation | p50 s | max s | Peak RSS MiB | Result |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| 1,000,000 points | 15.3 | ingest | 0.478 | 0.499 | 24.3 | created 1, failed 0 |
| 1,000,000 points | 15.3 | probe | 0.076 | 0.076 | 20.2 | 1000000 |
| 1,000,000 points | 15.3 | thumbnail | 0.223 | 0.224 | 20.2 | 38,613 B JPEG |
| 1,000,000 points | 15.3 | sample-default | 0.139 | 0.139 | 42.3 | 7.6 MiB encoded, cold; cached p50 1.13 ms |
| 1,000,000 points | 15.3 | sample-min | 0.122 | 0.123 | 42.4 | 0.0 MiB encoded, cold |
| 1,000,000 points | 15.3 | sample-max | 0.126 | 0.127 | 42.1 | 15.3 MiB encoded, cold |
| 5,000,000 points | 76.3 | ingest | 1.528 | 1.562 | 88.8 | created 1, failed 0 |
| 5,000,000 points | 76.3 | probe | 0.374 | 0.388 | 85.0 | 5000000 |
| 5,000,000 points | 76.3 | thumbnail | 1.089 | 1.099 | 84.9 | 38,632 B JPEG |
| 5,000,000 points | 76.3 | sample-default | 0.674 | 0.674 | 228.8 | 7.6 MiB encoded, cold; cached p50 1.25 ms |
| 5,000,000 points | 76.3 | sample-min | 0.951 | 1.081 | 228.9 | 0.0 MiB encoded, cold |
| 5,000,000 points | 76.3 | sample-max | 0.703 | 0.803 | 229.0 | 25.4 MiB encoded, cold |
| 10,000,000 points | 152.6 | ingest | 2.773 | 2.873 | 165.4 | created 1, failed 0 |
| 10,000,000 points | 152.6 | probe | 0.768 | 0.786 | 161.3 | 10000000 |
| 10,000,000 points | 152.6 | thumbnail | 2.025 | 2.082 | 161.2 | 38,610 B JPEG |
| 10,000,000 points | 152.6 | sample-default | 1.290 | 1.293 | 428.8 | 7.6 MiB encoded, cold; cached p50 0.73 ms |
| 10,000,000 points | 152.6 | sample-min | 1.261 | 1.373 | 428.6 | 0.0 MiB encoded, cold |
| 10,000,000 points | 152.6 | sample-max | 1.350 | 1.369 | 428.3 | 30.5 MiB encoded, cold |
| refused: 10,000,001 points | 0.0 | ingest | 0.152 | 0.155 | 4.6 | created 0, failed 1: 10000001 points is over the 10000000 a scan may hold |
| refused: 10,000,001 points | 0.0 | probe | 0.000 | 0.000 | 0.0 | UnsupportedMedia: refuse-over-points.pcd: 10000001 points is over the 10000000 a scan may hold |
| refused: over 512 MiB | 0.0 | ingest | 0.154 | 0.157 | 4.5 | created 0, failed 1: 536870976 bytes of point data is over the limit |
| refused: over 512 MiB | 0.0 | probe | 0.000 | 0.000 | 0.0 | UnsupportedMedia: refuse-over-bytes.pcd: 536870976 bytes of point data is over the limit |

The scans are binary PCD, `x y z intensity` float32, deterministic: a 250,000-point block from a
seeded generator, repeated with its first x overwritten with the block index, so the content is not
independent random noise. Every sample row is cold (the point-sample cache is cleared before
each repeat); `sample-default` also reports five cached repeats. Reads go through the OS page
cache, so "cold" means only that cache is cleared: the first read of a scan on a freshly booted
machine would also read the disk, and the script warns when the work directory is on `tmpfs`.
`ingest` includes creating the workspace, so on the refusal rows its 4.5 MiB and 0.15 s are that
setup, not a decode. Each refusal row records which limit fired, and the script stops if it is
not the one the scan was written to exceed.

```sh
uv run python scripts/bench_point_clouds.py
```

The whole run took 80 s here. `--sizes`, `--repeats` and `--workdir` change what it measures;
it is not run in CI. Timings vary between runs: a rerun under other load took about twice as
long for some probes, so read the table as one run on one machine, not a constant.

What the numbers say:

- **Time grows linearly with points.** A cold default sample is about 0.14 s at 1M, 0.67 s at 5M
  and 1.3 s at the 10M cap; a thumbnail is about 2 s at the cap. A sample takes the same time at
  the minimum budget (1,000) and the maximum (2,000,000): the cost is decoding the scan, not
  thinning it. A cached default sample takes about 1 ms at every size (0.73 ms at the cap).
- **Peak memory is about the size of the decoded columns, until a sample is taken.** Ingest,
  probe and thumbnail peaked at 161 to 165 MiB for the 10M scan, close to the 153 MiB file.
  A viewer sample peaked at **429 MiB** there, about 2.8 times the file. The sample path decodes
  the whole scan into its full-resolution sample and thins from that.
- **The memory cost of a 10M scan is therefore above the "quarter of a gigabyte" the cap was
  chosen to keep decoded coordinates under** ([media.md](media.md#point-cloud-scans)): that figure
  describes the coordinates alone, and a sample request needed almost twice it (429 MiB against 238 MiB). The cache may
  decode two scans at once (`DEFAULT_CONCURRENT_DECODES`), so two sample requests on two different
  10M scans could need roughly twice 429 MiB. That is arithmetic from one measurement, not a
  measured concurrent run.
- **At 10M points the full sample is not cached.** It is 160,000,000 bytes (16 bytes a point, about 153 MiB) against a 128 MiB cache
  bound, so only the thinned sample is kept (the cache held 7.6 MiB after the default budget) and
  every budget not yet asked for decodes the scan again, 1.3 s at the cap. At 5M the full sample
  fits and the cache held 84 MiB after the default budget.
- **The refusals are cheap.** A header declaring 10,000,001 points, and one declaring 512 MiB and
  one point of point data, are refused as `UnsupportedMedia` in about 0.05 to 0.13 ms with no
  measurable memory, before any point is read, each naming its own limit. Both files are a header plus 4 KiB; a reader that
  decoded first would have raised `CorruptMedia` on the short body. The byte cap was measured as
  a refusal only: no scan of 512 MiB of point data was decoded, and with `x y z intensity` rows
  the 10,000,000-point cap is reached at 153 MiB, long before it.

What this does not show: a browser drawing a large scan (the viewer's frame rate and GPU memory
are not measured here); more than one request at a time; a GPU; a scan whose rows carry colour or
many padded fields; PLY or `binary_compressed` input; a spinning disk or a slower machine; and the
REST transport carrying the 30 MiB maximum-budget response.

## Vector index

`scripts/bench_vector_index.py` measures the exact vector index
([the decision](architecture/decisions/a-vector-index-is-an-exact-scan-over-stored-embeddings.md))
over seeded synthetic vectors it generates at run time, in the stored embedding encoding. Each size
runs in a fresh child process, which loads every vector through the kernel's checked blob read and
`index_entry` (load), builds `InMemoryVectorIndex` (build), and answers 20 exact top-10 queries
(query), the first of which is a stored vector that must find itself first. Load reads one local
file, not one blob file per vector, and no workspace. A second set of children builds a real
workspace of 1,000 and 10,000 assets with stored vectors (not timed) and times
`VectorIndexService.build` and `VectorIndexService.query`; a service query reads the project's
current keys before it scores, on every call. Peak RSS is the child's whole high-water mark,
interpreter and imports included; startup RSS is what the child held before loading.

**Host.** 12th Gen Intel(R) Core(TM) i7-12700K, 20 logical CPUs, 61.3 GiB RAM, Linux
7.0.0-48-generic, Python 3.13.12, the tree of this change before its commits were
squashed (the report records it as a dirty tree on a since-rewritten branch commit, `bff91220`),
2026-12-15. One run; these are one machine's
measurements.

| Vectors | Dim | Load s | Build s | Query p50 ms | Query p95 ms | Peak RSS MiB | Startup RSS MiB | Blobs MiB | Index on disk |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 768 | 0.053 | 0.002 | 21.5 | 22.1 | 104.9 | 104.8 | 2.9 | 0 B |
| 10,000 | 768 | 0.538 | 0.023 | 220.2 | 253.2 | 138.9 | 100.1 | 29.4 | 0 B |
| 100,000 | 768 | 5.303 | 0.265 | 2,379.1 | 2,438.1 | 516.2 | 119.1 | 294.1 | 0 B |

| Vectors | Dim | Service build s | Service query p50 ms | Service query p95 ms | Peak RSS MiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 768 | 0.096 | 51.3 | 52.0 | 112.4 |
| 10,000 | 768 | 0.968 | 557.4 | 588.9 | 211.0 |

The whole run took 101 s, generation and workspace setup included. Load and in-memory query time
grow linearly, about 24 microseconds per vector per query; build grew about elevenfold per tenfold
step. Memory above startup is about 4 KiB per vector of 768 values at 100,000 (the values are 3
KiB). A service query took about 2.4 to 2.5 times an in-memory query at 1,000 and 10,000 vectors: the
rest is the read of the current keys, which an asset index does per asset and a region index
does with an annotation read per asset and an observation read per 2D annotation besides. A
region index was not measured, and neither was a service query at 100,000. The index writes
nothing, so its on-disk size is 0; *Blobs* is the size of the stored vectors it reads. No
approximate index was evaluated, so there is no recall column: none is importable without adding
a dependency.

```sh
uv run python scripts/bench_vector_index.py --workdir workspace-data/bench-vectors
```

`--sizes`, `--service-sizes`, `--dimension`, `--queries` and `--k` change what it measures; it is
not run in CI.

### Similarity search

The same service children, after the timed build and queries, label every asset with one box and
promote it into the dataset's trunk (not timed), then time `VectorIndexService.search` by asset,
top 10 over the trunk, the subject cycling through the assets. A search builds its index on every
call, so it pays a service build, the scope's evidence read (one annotation list per member, and
judging each label against the filters) and a ranking each time. One box per asset is the lightest
labelled trunk; a trunk with more labels per image pays more for the evidence read.

**Host.** The same machine as above, Python 3.13.12, a dirty tree on `6bef3d30` with this change
applied, 2026-12-14. One run, with other work, including short test runs, beside it (load
average about 5); these are one machine's measurements, and the build and query columns of this
run are not the ones recorded in the table above.

| Vectors | Dim | Service build s | Service query p50 ms | Service query p95 ms | Search p50 ms | Search p95 ms | Peak RSS MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 768 | 0.096 | 50.7 | 52.6 | 366.2 | 404.7 | 128.5 |
| 10,000 | 768 | 0.997 | 570.3 | 594.6 | 4,124.1 | 4,272.2 | 300.5 |

A search took about 2.5 times a service build and a service query together at 1,000 vectors and
about 2.6 times at 10,000. This run does not divide the remainder between the evidence read, the
label judging and the project and subject lookups. Neither a region search nor a search at
100,000 vectors was measured. The run took 758 s, most of it labelling and marking 10,000 assets
one at a time to promote them.

```sh
uv run python scripts/bench_vector_index.py --sizes 1 --service-sizes 1000,10000
```

## Vector comparison

`scripts/bench_vector_comparison.py` measures the background job's work,
`VectorComparisonService.compare`, which compares every two vectors of a scope once and keeps which
are near-duplicates (cosine at least 0.95). It runs at 500, 5,000 and 10,000 vectors of 768 values,
10,000 being the most one comparison takes. The vectors are synthetic and seeded, in two shapes:
*random* has no near-duplicates, and *planted* puts a fifth of the vectors in clusters of four and
adds one chain of ten whose ends are far apart. Synthetic vectors say nothing about how many
near-duplicates a real dataset holds, or about what any model finds.

- Each size and shape gets a real workspace with asset rows, dataset memberships, embedding
  descriptors and vector blobs, written through the repositories. Nothing is ingested, labeled or
  promoted, and seeding is not timed.
- A fresh process then opens it, uses `vector_block_comparer()` (numpy here), and runs the
  comparison five times with the kept answer cleared before each. The table gives the medians.
- *Listing* reads the scope's members and descriptors, *reading* reads and checks the vector blobs,
  *comparing* is the block products, and *keeping* encodes the answer, lists the vectors again and
  stores it.
- *Diversity* is one `diversity` query answered from the kept pairs, the median of five.
- *Cancel* is the longest of five delays between the moment `should_stop` turns true and `compare`
  returning.
- Peak RSS is the process's high-water mark after the five runs, interpreter and imports included.
  *Above startup* subtracts what it held before the first.
- At 500 the groups from the kept pairs are checked against `near_duplicate_groups`, and every run
  must compare exactly n(n-1)/2 pairs.
- The files were in the operating system's cache. Nothing measures a cold disk.

**Host.** 12th Gen Intel(R) Core(TM) i7-12700K, 20 logical CPUs, 61.3 GiB RAM, Linux
7.0.0-56-generic, Python 3.13.12, numpy 2.5.3 with its default OpenBLAS threads, 2026-12-28.

| Vectors | Shape | Compare s | Listing s | Reading s | Comparing s | Keeping s | Peak RSS MiB | Above startup MiB | Kept answer KiB | Diversity s | Cancel reading ms | Cancel comparing ms |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 | random | 0.12 | 0.03 | 0.04 | 0.01 | 0.03 | 147 | 23 | 8 | 0.02 | 1 | 5 |
| 500 | planted | 0.12 | 0.03 | 0.05 | 0.01 | 0.03 | 147 | 23 | 9 | 0.02 | 1 | 5 |
| 5,000 | random | 1.16 | 0.24 | 0.46 | 0.20 | 0.28 | 195 | 70 | 93 | 0.30 | 14 | 15 |
| 5,000 | planted | 1.10 | 0.22 | 0.48 | 0.16 | 0.27 | 196 | 72 | 105 | 0.29 | 8 | 12 |
| 10,000 | random | 2.48 | 0.45 | 0.92 | 0.59 | 0.51 | 243 | 118 | 211 | 0.62 | 16 | 23 |
| 10,000 | planted | 2.46 | 0.45 | 0.92 | 0.58 | 0.51 | 249 | 124 | 237 | 0.64 | 16 | 21 |

The planted sets hold 159, 1,509 and 3,009 near pairs in 26, 251 and 501 groups. The shape changes
the time and the memory very little, because every pair is compared either way.

Comparing is the part that depends most on an idle machine, since the matrix product uses every
core. In a run while other processes kept the cores busy, comparing 10,000 vectors took 2.0 s and
5.6 s in place of 0.6 s.

**Without numpy** the kernel compares in pure Python, with the same answer. On planted sets it took
2.4 s at 500 vectors and 9.6 s at 1,000 (one run), nearly all of it comparing. Extrapolating
from 1,000 by the number of pairs gives about 4 minutes at 5,000 and 16 minutes at 10,000.
Neither was measured.

**Memory.** Above startup, the comparison took at most 124 MiB at 10,000 vectors: the unit vectors
as float64 are 59 MiB of it, and a bit for every vector against every other is 12 MiB. The kept answer is compressed
and was under 250 KiB for these sets. Uncompressed it is under 13 MiB at 10,000 vectors, within the
cache's 64 MiB entry limit.

**Cancellation through a job** is slower than the table. The job reads its cancel request at most
once every `VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S` (0.5 s by default), which adds up to that long.
`compare` does not ask while it first lists the vectors (up to 0.45 s here), and stops right after. It
asks again while it lists them the second time, before it stores the answer. Only a cancel it has not
read by then is too late, and the answer is kept.

`scripts/vector_comparison_budgets.json` holds the limits, derived like the
[analytics budgets](#analytics-budgets) from the worse of the two shapes, except that no
cancellation limit is under 100 ms. `--check` exits 1 on a breach. Timings and RSS are compared on
the reference machine only, numpy version included; the kept answer's size and the pair counts
always. Nothing runs it in CI; `tests/scripts/test_bench_vector_comparison.py` runs it on 40
vectors.

| Vectors | Compare | Diversity | Cancel | Peak RSS | Kept answer |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 500 | 0.35 s | 0.08 s | 100 ms | 450 MiB | 10,600 bytes |
| 5,000 | 3.47 s | 0.90 s | 100 ms | 590 MiB | 118,800 bytes |
| 10,000 | 7.45 s | 1.91 s | 100 ms | 750 MiB | 266,800 bytes |

```sh
# about 3 minutes on the machine above, idle
uv run python scripts/bench_vector_comparison.py \
  --workdir workspace-data/bench-comparison \
  --check scripts/vector_comparison_budgets.json
```

## Findings

None of these blocks the envelope above. Each is recorded with its numbers so it is not lost.
Only the entries below remain open; the annotation write latency that was listed here is fixed.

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
- **A repeated recipe assessment cost as much as the first when this was recorded.** 1.51 s
  against 1.72 s at 5,000 assets with 2 variants. Fixed by the
  [assessment cache](preprocessing.md#the-assessment-cache)
  ([#1293](https://github.com/Robomous/VisionSet/issues/1293)); the table above is not re-run.
- **A recipe export had no budget when this was recorded.** 5,000 sources with 2 variants wrote
  12,000 images (10,500 in the train fold) and peaked at 4.1 GiB of extra disk with nothing estimating
  it beforehand. It is now refused before it starts over `VISIONSET_EXPORT_MAX_FILES` or
  `VISIONSET_EXPORT_MAX_BYTES`, can be cancelled between images, and holds memory independent of image
  size ([#1248](https://github.com/Robomous/VisionSet/issues/1248)). The table above is not re-run.

### Annotation write, re-measured

The table's `annotate write` figures come from later runs than the rest of the baseline: three
runs on 2026-12-30 at commit `6751f04b`, on the machine above, with the work directory on
**btrfs (NVMe SSD)**. Each size's figure is the median of the three. Each run started with a
one-minute load average below 2, and other work started on the machine during the second.

```sh
uv run python scripts/bench_baseline.py --profile baseline --only images \
  --images 500,2000,5000 --scenarios import,curate --workdir workspace-data/bench-write
```

One annotation write, p50 / p95 ms, 50 writes per size and run:

| Assets | Run 1 | Run 2 | Run 3 | Median |
| ---: | ---: | ---: | ---: | ---: |
| 500 | 12.3 / 18.9 | 9.5 / 10.7 | 11.5 / 12.0 | 11.5 / 12.0 |
| 2,000 | 9.9 / 18.8 | 12.1 / 13.3 | 11.5 / 16.1 | 11.5 / 16.1 |
| 5,000 | 12.2 / 15.4 | 12.2 / 16.4 | 11.4 / 12.8 | 12.2 / 15.4 |

**The storage decides this number.** The same commit with the work directory on `tmpfs`, which is
memory, took 2.6 / 2.9 and 2.6 / 2.8 ms at 500 assets in two runs. This page used to give
2.4 ms p50 and a threshold of 8 ms p95 without naming the storage
([#2311](https://github.com/Robomous/VisionSet/issues/2311)); those figures match memory and not
a disk. Compare a run only with one on the same kind of storage.

An earlier change made the write independent of the job's size. The first baseline run took
11 / 14 ms at 500 assets and 30 / 63 ms at 5,000, because
`AnnotationService.add`, `update` and `delete` hydrated the whole job (every asset's progress)
and the whole batch (every member id) to answer a question about one asset. They now read the
job and batch rows, and the progress of only the assets they touch
(`UnitOfWork.job_head`, `batch_head`, `progress_of`). Same machine, `--scenarios import,curate`
at 500, 2,000 and 5,000 images (p50 / p95 ms). The storage was not recorded, so read this table
for its shape and not as times on a disk:

| Assets | Before | After |
| ---: | ---: | ---: |
| 500 | 4.7 / 7.9 | 2.4 / 2.5 |
| 2,000 | 11.2 / 28.7 | 2.4 / 2.7 |
| 5,000 | 23.2 / 47.7 | 2.4 / 2.6 |

The "before" column was re-measured the same day, hence lower than the original run. A job's size
no longer shows in a write, so an imported, unpartitioned batch is as interactive as a
partitioned one. What remains per touched asset is a list of that asset's own annotations, which
grows with the labels on the asset and not with the job.

## Analytics

The `analytics` profile measures what the server does for the Analytics view, through the same
services the routes call, at 500, 5,000 and 10,000 images. Its numbers and budgets are committed in
[`scripts/analytics_budgets.json`](../../scripts/analytics_budgets.json).

| Operation | What is called |
| --- | --- |
| `query` | One `class_counts` query over the trunk, with no answer kept |
| `query_kept` | The same query, with [the dataset's answers kept](architecture/backend/analytics.md#stored-answers) |
| `drill_down` | The first 50 occurrences of that answer's selection token |
| `compare` | `class_counts` of the release against the trunk |
| `gallery` | The first page of 48 occurrences, the page size of the view |
| `gallery_next` | A later page of the same selection, after its first page was read |
| `overview` | Every request the Dataset screen makes when it opens on Analytics, one after another. See [The overview requests](#the-overview-requests) |
| `decoded_images` | One `quality_issue_counts` query in `compute` mode. It decodes every image, or answers `unavailable` over 1,000 images |
| `compared_vectors` | One `diversity` query. It compares one random 768-dimension vector per asset, or answers `unavailable` over 500 vectors |

### The overview requests

Opening the Dataset screen on Analytics sends 106 requests here from 48 images up. The number the
browser sends is held by `frontend/ui-core/src/screens/analytics.test.tsx`, and `OVERVIEW_REQUESTS`
in the script names the same set:

- Ten requests, once each: the project's dataset, schema and batches; the dataset's stats, releases,
  change log and quality report; the metric list; the `class_counts` query; and the first gallery
  page.
- One request per distinct asset on that page, up to 48.
- One thumbnail per tile on that page, up to 48. An asset shown at two frames is two tiles.

Some requests and reads are left out:

- The view asks for the project's sources when a tile comes from a clip or a sequence. None does
  here, and the run fails if one does.
- The project page around the screen reads the project and its counts.
- The browser may ask again for the dataset, schema or releases when the stats take more than 5
  seconds, because it then treats the earlier answers as stale.
- Checking the caller's credential is not counted. A browser session costs no SQL statement, and an
  API token costs one per request.

### How analytics is measured

- **Cold** is the first call in a new process, on a workspace it has just opened. Each operation
  runs in five separate processes. Starting the interpreter, importing the services and opening the
  workspace are not in the time. Modules an operation loads on first use are. The operating system's
  file cache is **not** dropped, so cold does not mean read from a cold disk.
- **Warm** is ten calls in one process, after two calls that are discarded. The ten calls of
  `gallery_next` go through the selection's later pages in turn.
- **Only `gallery_next` and `query_kept` measure reuse.** The
  [selections the workspace keeps](architecture/backend/analytics.md#paging-a-selection) and the
  kept answers are dropped before every timed call, so a warm call of any other operation reads its
  evidence again. `gallery_next` then reads the first page, untimed. `query_kept` starts with every
  answer kept, by a refresh that is not timed either.
- **p95 is the slowest sample**, because there are five cold samples and ten warm ones.
- **No two timed samples run at once.** The parent runs one child at a time.
- **Counts come from their own process** (`analytics-counts`), so counting cannot slow a timed call.
  It counts the SQL statements SQLAlchemy sends, the calls to the image signal meter, and the bytes
  of the bodies the REST routes would send, JSON or thumbnail. HTTP itself is not measured.
- **Peak RSS** is the highest of the five cold processes of an operation, and the whole process for
  `analytics-warm` and `analytics-jobs`. It does not include the job's worker process.
- **Seeds**: an image's seed is its index, the split's is 1321, and the delay before a cancel uses
  2083. A vector is seeded by its embedding key, which comes from the image's bytes and the model.
  The report records these, the warmup and the repetitions under `measurement`.

### Operation counts

These are exact, for N images in one batch and one job, all labeled. They were derived by counting
at sizes from 12 to 1,801 images, on both sides of 48, 500, 900 and 1,000.

| Operation | SQL statements | Decodes |
| --- | --- | --- |
| `query` | 11 + 3B | 0 |
| `query_kept` | 3 | 0 |
| `drill_down`, `gallery` (first page) | 11 + 4B | 0 |
| `gallery_next` (any later page) | 0 | 0 |
| `compare` | 27 + 3B | 0 |
| `overview` | 63 + 14B + 4 x min(N, 48) | 0 |
| `decoded_images` | 8 + 3B | N up to 1,000 images, then 0 |
| `compared_vectors` up to 500 images | 8 + 3N + 4B | 0 |
| `compared_vectors` over 500 images | 8 + 4B | 0 |

B is the number of blocks of 500 images, ceil(N / 500).

- **3B is one read of the trunk**: each block's asset rows, labels and frame occurrences. A block
  whose labels came from a model takes one or more statements for their records, which this workspace
  has none of. A release is read from its manifest, so `compare` pays 3B once.
- **A kept answer costs three statements at any size**: the dataset, its project and its mark. A
  query that could have been answered from one pays the same three before it reads the trunk. The
  lookup in `derived/results.sqlite` is not in these counts: it is made of a fixed number of reads by
  key, on a connection of its own.
- **The first page adds one statement per block**, to put the selection's occurrences in order.
- **14B in `overview`** is the query, the first gallery page, the stats and the quality report, which
  spends 2B asking whether a batch [emptied a member](datasets.md#a-member-emptied-and-never-settled)
  nobody settled. Each asset on the page then costs two statements, and so does each thumbnail.
- **The bytes of `overview` grow with N**, because the change log names every asset a batch added.
- **`compared_vectors`** lists vectors 500 assets at a time. Under the bound it then reads each
  vector with three more statements.
- **A later page asks SQLite whether anything was committed**, which is not in these counts: it is a
  `PRAGMA` on a connection of its own, and not a read of any table.

A token or cursor minted before an edit is refused as stale, on a later page as on the first.

### Recorded analytics baseline

```
VisionSet 0.3.1 with #2062, run 2026-12-27, total 1,059 s, data generation included
12th Gen Intel Core i7-12700K, 20 logical CPUs, 61.3 GiB RAM
Linux 7.0.0-56-generic x86_64, CPython 3.13.12, work directory on btrfs (NVMe SSD)
uv run python scripts/bench_baseline.py --profile analytics --workdir workspace-data/bench-analytics \
  --write-budgets scripts/analytics_budgets.json
```

| Images | Operation | Cold p50 / p95 (ms) | Warm p50 / p95 (ms) | Peak RSS (MiB) | Bytes |
| ---: | --- | ---: | ---: | ---: | ---: |
| 500 | `query` | 88 / 92 | 45 / 84 | 120 | 2,087 |
| 500 | `drill_down` | 90 / 92 | 48 / 87 | 120 | 5,336 |
| 500 | `compare` | 116 / 118 | 71 / 112 | 123 | 5,699 |
| 500 | `gallery` | 91 / 96 | 46 / 90 | 120 | 5,124 |
| 500 | `gallery_next` | 0.11 / 0.13 | 0.10 / 0.10 | 120 | 5,124 |
| 500 | `overview` | 267 / 270 | 250 / 264 | 123 | 783,104 |
| 500 | `decoded_images` | 1,459 / 1,504 | 1,441 / 1,502 | 123 | 1,369 |
| 500 | `compared_vectors` | 2,819 / 2,831 | 2,770 / 2,816 | 135 | 2,821 |
| 5,000 | `query` | 556 / 566 | 551 / 564 | 180 | 2,097 |
| 5,000 | `drill_down` | 568 / 578 | 582 / 606 | 181 | 5,338 |
| 5,000 | `compare` | 1,001 / 1,017 | 930 / 1,016 | 222 | 5,724 |
| 5,000 | `gallery` | 568 / 597 | 577 / 586 | 180 | 5,126 |
| 5,000 | `gallery_next` | 0.13 / 0.13 | 0.11 / 0.14 | 181 | 5,126 |
| 5,000 | `overview` | 2,207 / 2,261 | 2,226 / 2,280 | 184 | 956,220 |
| 5,000 | `decoded_images` | 553 / 564 | 561 / 587 | 181 | 581 |
| 5,000 | `compared_vectors` | 704 / 707 | 655 / 714 | 180 | 641 |
| 10,000 | `query` | 1,170 / 1,188 | 1,188 / 1,213 | 247 | 2,105 |
| 10,000 | `drill_down` | 1,237 / 1,246 | 1,215 / 1,237 | 247 | 5,340 |
| 10,000 | `compare` | 2,113 / 2,131 | 2,195 / 2,258 | 334 | 5,743 |
| 10,000 | `gallery` | 1,244 / 1,256 | 1,213 / 1,247 | 247 | 5,128 |
| 10,000 | `gallery_next` | 0.15 / 0.29 | 0.13 / 0.14 | 247 | 5,128 |
| 10,000 | `overview` | 4,626 / 4,649 | 4,737 / 4,805 | 254 | 1,147,210 |
| 10,000 | `decoded_images` | 1,163 / 1,173 | 1,187 / 1,246 | 247 | 582 |
| 10,000 | `compared_vectors` | 1,438 / 1,463 | 1,388 / 1,463 | 247 | 642 |

These are one machine's numbers, not guarantees. `query_kept` was added after this baseline: its
statements are budgeted, and its time is in [Stored answers](#stored-answers) below.

- **Time grows linearly with the trunk**, about 0.12 ms per asset for a query, a drill-down or the
  first gallery page. At 10,000 images each of them takes about 1.2 s.
- **A later gallery page takes well under 1 ms at every size**, because it is cut from the members
  the first page resolved. After any commit to the workspace, the next page costs a first page again.
- **Opening the view costs 4.6 to 4.8 s of server time at 10,000 images** when its requests run
  one after another, as they do here. A browser sends some of them at once, which was not measured.
- **Cold and warm are close.** The first call in a process costs about 45 ms more at 500 images, and
  the difference is lost in the trunk read at 10,000.
- **A bound refuses before the expensive part, not before the read.** Over 1,000 images nothing is
  decoded and over 500 vectors nothing is compared, but the refusal still costs a trunk read.

### Stored answers

What a [stored answer](analytics.md#stored-answers) saves, measured on the same machine on
2026-12-28 over a dataset of 10,000 images and 30,000 boxes, with 64 x 48 pixel images because these
queries decode none. Each figure is a warm median.

| Operation | Time (ms) |
| --- | ---: |
| Reading the evidence alone | 1,063 |
| `class_counts`, nothing stored | 1,104 |
| `geometry_distribution` by `relative_box_area`, nothing stored | 1,213 |
| `geometry_distribution` by `geometry_anomaly`, nothing stored | 1,110 |
| Any of the three, stored | 0.9 to 1.1 |
| Refreshing all 19 answers | 1,875 |
| Refreshing when every answer is already stored | 1.5 |

- **Reading the evidence is 88% to 96% of a query at this size.** Finding an answer without that
  read is what makes storing one worth it.
- **A stored answer takes 3 SQL statements at any size**, and two or three lookups in the derived store.
- **A default query with nothing stored runs 3 statements more** than before, to look for an answer.
- **The 19 answers take 53 KB** on disk.

### What the mark adds to a write

SQLite triggers move
[a dataset's mark](architecture/decisions/an-analytics-result-names-its-evidence-and-a-read-never-writes.md#finding-a-digest-already-computed)
with every write its answers depend on. Medians of four runs with the triggers and four without, in
alternating order, on copies of the same workspace:

| Write | Without (ms) | With (ms) | Added |
| --- | ---: | ---: | ---: |
| Promoting 10,000 images | 3,012 | 3,322 | 10% |
| 100 labels, one transaction each | 896 | 910 | 2% |
| 20,000 labels in one transaction | 838 | 1,249 | 49% |

The cost is about 0.02 to 0.03 ms for each row written. A person saving labels does not notice it. A large
import does its bulk write in one transaction, so it pays the most, and decoding its images still
takes far longer.

### Before and after block reads

The baseline before [#2062](https://github.com/Robomous/VisionSet/issues/2062) was recorded on
2026-12-26 on the same machine with the same command. It read a dataset one asset at a time, and
every page read it again. Warm p50 in ms, and SQL statements:

| Images | Operation | Before | After | Statements before | Statements after |
| ---: | --- | ---: | ---: | ---: | ---: |
| 500 | `query` | 129 | 45 | 1,006 | 10 |
| 500 | First gallery page | 131 | 46 | 1,009 | 14 |
| 500 | Later gallery page | 131 | 0.10 | 1,009 | 0 |
| 500 | `overview` | 614 | 250 | 4,747 | 261 |
| 5,000 | `query` | 1,342 | 551 | 10,006 | 37 |
| 5,000 | First gallery page | 1,351 | 577 | 10,009 | 50 |
| 5,000 | Later gallery page | 1,351 | 0.11 | 10,009 | 0 |
| 5,000 | `overview` | 6,076 | 2,226 | 45,247 | 369 |
| 10,000 | `query` | 2,817 | 1,188 | 20,006 | 67 |
| 10,000 | First gallery page | 2,817 | 1,213 | 20,009 | 90 |
| 10,000 | Later gallery page | 2,817 | 0.13 | 20,009 | 0 |
| 10,000 | `overview` | 12,667 | 4,737 | 90,247 | 489 |

The earlier `gallery` samples walked five pages, first and later alike, so one figure stands for both.
Peak RSS is within 5 MiB of the earlier run. `compared_vectors` at 500 images did not gain: it still
reads each vector on its own. Nor did `decoded_images` there, where decoding is nearly all the time.

### Image measurements, kept and not

A [measurement pass](quality.md#keeping-measurements) decodes each image once, and what reads the
measurements afterwards decodes nothing. Measured on 2026-12-27 on the same machine, over 1,000
generated JPEGs of 1280 x 720 in a workspace on disk. The machine was running other work, so read
these as an order of magnitude. Two runs, in seconds:

| Operation | Nothing kept | Everything kept |
| --- | ---: | ---: |
| Measurement pass | 4.6 to 8.4 | 0.04 to 0.10 |
| Image-signal report | 5.2 to 8.4 | 0.05 to 0.11 |
| `quality_issue_counts` query, `compute` | 4.6 to 8.6 | 0.05 to 0.12 |

A pass over 10,000 images of 48 x 40, where decoding costs almost nothing, took 8.7 s once. That is
about the overhead of finding, checking and saving 10,000 measurements. No budget covers these.

### Members of a split preview

One page of [the members behind a split preview](releases.md#the-members-behind-a-cell), read through
`PreviewScopeService.split_members` with the workspace kept open. The first page builds the release
manifest; a later page is [cut from what the first one read](architecture/backend/analytics.md#paging-a-split-preview).
Measured on 2026-12-29 on the same machine, on disk. The datasets are the benchmark's, with 3 boxes
per image in 2 classes, 64 x 48 pixel images because nothing is decoded, and no sequences. Medians in
ms, of 10 first pages and 50 later pages of 200 annotations:

| Images | Labels | First page | Later page | Later page of one fold and class |
| ---: | ---: | ---: | ---: | ---: |
| 500 | 1,550 | 150 | 0.6 | 1.1 |
| 5,000 | 15,050 | 1,592 | 0.6 | 5.3 |
| 10,000 | 30,050 | 3,543 | 0.6 | 13.4 |

- **A first page of 1 member costs the same as one of 200.** Anything written to the workspace makes
  the next page a first page, and so does each CLI command and MCP call.
- **A filtered page grows with the dataset**, because the filter goes over every label in memory.
- **The members kept for 10,000 images take 7.7 MB**, about 190 bytes for each image and label.

The machine was running other work, so read these as an order of magnitude. No budget covers them.

### Analytics beside a running job

No analytics query runs as a background job today, so two existing jobs stand in for one. Both go
through the job queue, the dispatcher and its one worker process, as they do in the server.

- **A query beside a job** is the warm `query` while `assets.backfill_thumbnails` renders a preview
  per image. A sample counts only if the job is still running when the query returns.
- **Cancellation latency** is the time from `JobQueue.request_cancel` to the job's row reading
  `cancelled`, on an `export.release` job with a recipe. It is measured ten times. Each time the job
  must be running with some images read and some left, and must end before it reads them all, or the
  run fails. The row is polled every 5 ms.

| Images | Query alone p50 / p95 (ms) | Query beside a job p50 / p95 (ms) | Cancellation p50 / p95 (ms) |
| ---: | ---: | ---: | ---: |
| 500 | 45 / 92 | 45 / 86 | 327 / 543 |
| 5,000 | 556 / 569 | 573 / 579 | 387 / 573 |
| 10,000 | 1,193 / 1,214 | 1,208 / 1,227 | 415 / 596 |

The worker reads the cancel flag at most every 0.5 s (`VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S`), so
most of the latency is waiting for the next read. The cancel is sent after a random part of that
interval. The dispatcher's own 0.5 s poll only affects how soon a job starts. A thumbnail backfill
cannot stand in here: it reads the flag before its first image and not again until it has rendered
them all.

### The `analytics` scenario of the other profiles

The `quick` and `baseline` profiles keep the shorter `analytics` scenario, so their reports stay
comparable with earlier ones. It times five calls each of the query, the drill-down and the
comparison in one process with no warmup, then the two bounded queries once. Its earlier results at
500, 2,000 and 5,000 images were a warm query p50 of 160, 667 and 1,687 ms (VisionSet 0.2.0,
2026-12-14, on the machine above).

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

Interactive latencies at 5,000 assets, at the same 3x, rounded up to the next 10 ms: an unfiltered
trunk page under **270 ms p95**, a single annotation write under **50 ms p95** with the workspace on
an NVMe SSD, a cold point sample of a 120,000-point scan under **40 ms p95**. The write ceiling
comes from the [median of three runs](#annotation-write-re-measured) (15.4 ms).

### Analytics budgets

`scripts/analytics_budgets.json` holds a budget for each size and operation. `--write-budgets`
derives it from a report:

| Measured | Budget | Compared |
| --- | --- | --- |
| Cold and warm p50 and p95, cancellation latency | 3x, rounded up to the next 10 ms (the next 1 ms below 10 ms) | On the reference machine only |
| Peak RSS | 3x, rounded up to the next 10 MiB | On the reference machine only |
| Response bytes | 1.1x, rounded up to the next 100 | Always |
| SQL statements and decodes | The exact formula, kept by hand | Always |

- `--budgets <file>` exits 1 and names each breach. A size or an operation that is missing from the
  run is a breach.
- **A count below its budget also fails**, and the message says to lower the budget. That records
  the improvement, so it cannot be lost later without anyone noticing.
- The reference machine is the same CPU model, logical CPU count, operating system and Python minor
  version. On any other machine the output says that timings and RSS were not compared.
- `--write-budgets` keeps the count formulas. It refuses to write if the run's counts disagree with
  them, or if an analytics scenario did not run.

Two mechanisms hold the thresholds above, and the analytics counts in CI:

- **`--compare`** is for the same machine, by hand. `--compare <earlier report.json>` exits 1
  when a scenario of the same dataset and size takes more than `--headroom` (default 3) times
  the earlier wall time or peak RSS, and names it. It also exits 1 for a scenario that is in
  the earlier report and missing from this run, unless `--only` left its dataset out or
  `--scenarios` excluded it, and it refuses a `--report` that would overwrite the file it
  compares against.
- **`tests/scripts/test_bench_baseline.py`** runs in the default suite. It runs the `quick`
  profile's image scenarios (12 images, about 10 s) and checks every count, the crash and the
  recovery. It holds the analytics SQL statement and decode counts to the budgets file at 12 images
  and at 501, which is past a 500-asset chunk and past the vector bound. Its bounds are 30 s and 1
  GiB per scenario: they catch a broken harness or an order-of-magnitude regression on any CI
  runner, not a 3x drift. `VISIONSET_BENCH=1` adds the sequence and scan datasets.

The `baseline` and `analytics` profiles are not run in CI, and no timing is compared there. A shared
runner is not the machine above, and a wall-clock gate there fails for reasons that have nothing to
do with the change under test.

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

This is what the shipped code does. The harness measures only the crash above and the cancellation
of an [export](#analytics-beside-a-running-job).

| Operation | Where it runs | Progress | Cancellation |
| --- | --- | --- | --- |
| Ingest over REST | `ingest.resume` background job | `processed` / `total` on the `ingest_job` row, written after every file | Checked once, before the first file. A running ingest cannot be stopped |
| Ingest from the CLI | inline | on the `ingest_job` row, for another process to read | Ctrl-C leaves the row at `running`. Ingesting again resolves it |
| Import (CLI, MCP) | inline. There is no REST import | MCP: one progress notification per stored file when the client sends a `progressToken` | None beyond interrupting the process. Nothing is written until the commit transaction |
| Export over REST | `export.release` background job | Files read of files handed to the format, from the kernel's content reader. An exporter has no progress channel | Before writing and before each image. A refused, failed or cancelled export leaves no partial directory |
| Publish, verify, promote, recipe assessment | inside the request | none | none |
| Pre-labeling | background job | assets considered, of the batch total | Cooperative, polled once up front and before every asset |
| Weight download, integrity check | background jobs | bytes, files | Checked once, before starting |

[Background jobs](background-jobs.md#limits-stated) states the dispatcher's own limits. Progress
writes from the generic reporter are throttled to one per `VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S`
(0.5 s by default).

## Limits the code enforces

These are refusals or bounds in the code, not measured ceilings. Each page that owns one says why
it is there. `tests/kernel/test_documented_resource_limits.py` reads this table and fails when a value here
differs from the constant in the code.

| Limit | Value | Owner |
| --- | --- | --- |
| Points in one scan | 10,000,000, and 512 MiB of point data | [media.md](media.md#point-cloud-scans) |
| Viewer point budget | 1,000 to 2,000,000, default 500,000 | [media.md](media.md#thinned-points-for-a-viewer) |
| Decoded point-sample cache | 128 MiB per workspace | [media.md](media.md#thinned-points-for-a-viewer) |
| Annotation text files read by an importer | 128 MiB (most JSON/XML 512 MiB) | [security.md](security.md#untrusted-imports-and-media) |
| Frames in one video import | 100,000; 40,000,000 pixels per frame; 16 open imports | `MAX_IMPORT_FRAMES`, `MAX_FRAME_PIXELS`, `MAX_OPEN_IMPORTS` in [`video_import_service.py`](../../src/visionset/kernel/services/video_import_service.py) |
| Variants per asset | 0 to 8 | [preprocessing.md](preprocessing.md#the-grammar) |
| Upload request | 16 GiB, 4 GiB per part, 100,000 files | [security.md](security.md#untrusted-imports-and-media) |
| Files in one recipe export | 100,000 (`VISIONSET_EXPORT_MAX_FILES`) | [preprocessing.md](preprocessing.md#the-export-budget) |
| Estimated size of one recipe export | 64 GiB (`VISIONSET_EXPORT_MAX_BYTES`) | [preprocessing.md](preprocessing.md#the-export-budget) |
| Job workers | 1 by default (`VISIONSET_JOB_WORKERS`) | [background-jobs.md](background-jobs.md#settings) |

## The UI

Browser frame times are measured by the separate annotator benchmark, not by this harness:
220 annotations on a 4K asset hold 60 fps for pan and drag with no stalls, and the zoom is the
first gesture to drop frames under CPU throttling. The scene, the instrument and the recorded
baseline are in [annotations.md](annotation-editor-reference.md#the-performance-benchmark). The server half of
responsiveness is the `browse` and `curate` latency rows above. Nothing here measures the two
together through a real browser against a large workspace.

## Not tested

- More than 5,000 images (10,000 for [analytics](#analytics)), 3,000 sequence frames or 60 scans. A
  single scan is measured up to the 10,000,000-point cap ([Large scans](#large-scans)); a scan set
  of more than 120,000 points per scan is not.
- Images larger than 640x480, or byte sizes other than about 119 KB per image.
- Formats other than COCO and MOT in, and `ultralytics` and `mot` out.
- Polygons, masks, keypoints and 3D labels at scale. Every generated label is a box.
- Video imports (`VideoImportService`), the time of a thumbnail backfill, pre-labeling and
  inference.
- Concurrency: more than one writer, concurrent point-sample decodes, `VISIONSET_JOB_WORKERS` above
  1, two requests at once, and requests while a job runs other than one analytics query.
- Analytics over trunks from several batches or jobs, with unlabeled images, with labels a model made
  or with video sequences.
  Their statement counts can differ from the formulas above.
- The REST, CLI and MCP surfaces themselves: serialization and transport add cost that is not
  measured here.
- Spinning disks, network filesystems, macOS, Windows, and Python versions other than 3.13.
- A browser session against a large workspace, or one drawing a scan of millions of points.
- The browser side of analytics: chart rendering, and the time from opening the view to seeing it.
- Free-disk exhaustion, and memory pressure.

## Running it

```sh
# seconds: the default suite's tier, every dataset
uv run python scripts/bench_baseline.py --profile quick

# about 13 minutes on the machine above before the analytics scenario, which adds about a
# minute (its timed regions took about 48 s); put the work directory on a real disk
uv run python scripts/bench_baseline.py --profile baseline --workdir workspace-data/bench

# the analytics budgets: about 20 minutes on an idle machine; exits 1 on a breach
uv run python scripts/bench_baseline.py --profile analytics --workdir workspace-data/bench-analytics \
  --budgets scripts/analytics_budgets.json

# record a new analytics baseline and derive its budgets
uv run python scripts/bench_baseline.py --profile analytics --workdir workspace-data/bench-analytics \
  --write-budgets scripts/analytics_budgets.json

# one kind, other sizes, a subset of scenarios
uv run python scripts/bench_baseline.py --profile baseline --only images --images 1000 \
  --scenarios ingest,import,curate,publish

# compare with an earlier report; exits 1 past 3x
uv run python scripts/bench_baseline.py --profile baseline --compare old/report.json

# one scan at a time up to the 10,000,000-point cap, about 80 s (see Large scans)
uv run python scripts/bench_point_clouds.py --workdir workspace-data/bench-scans
```

The report is written as `report.json` and `report.md` in the work directory, or wherever
`--report` points. Each report records the machine, the commit (and whether the tree was dirty),
every dataset's characteristics, and the exact command. The generated data and workspaces are
deleted at the end unless `--keep` is passed. `workspace-data/` is git-ignored, so it is a safe
place for a work directory. A work directory on `tmpfs` gets a warning, because its disk numbers
describe memory.

## Measuring human correction effort

`scripts/measure_correction_effort.py` turns recorded review sessions into a report comparing a
**baseline** arm (the reviewer labels without suggestions) with an **assisted** arm (the reviewer
corrects suggestions), and summarises inference runtime beside it. It reads the sessions it is
given; nothing in VisionSet records them yet. **No improvement is claimed** until real sessions
have been measured with it: the tests run on synthetic sessions only. Editor telemetry that would
record sessions automatically belongs to the annotation editor
([#1721](https://github.com/Robomous/VisionSet/issues/1721)) and browser inference
([#1718](https://github.com/Robomous/VisionSet/issues/1718)), not to this tool.

### The protocol

- **Frame.** The unit reviewed and compared. Both arms review the same frame ids; a frame present
  in only one arm is an input error, and frames are paired by id, never by position.
- **Time.** Seconds from the frame being shown to the reviewer's accept or reject decision,
  including any wait for suggestions. The runtime figures below explain that wait; they are not
  subtracted from it.
- **Interaction.** One discrete reviewer input: a pointer press-to-release (a drag counts once), a
  keyboard command, a committed text entry, or one pan or zoom gesture.
- **Correction.** A change the reviewer had to make beyond accepting what was shown, counted by
  kind: `edit` (geometry or attribute changed), `delete`, `reclassify`, `add`. In the baseline arm
  every drawn object is an `add`.
- **Per accepted frame.** Time, interactions and corrections are totals over every reviewed frame,
  rejected ones included, divided by the frames accepted.
- **Accuracy and the quality bar.** Each accepted frame carries an accuracy in [0, 1] against a
  reference annotation (for example mean IoU), higher is better. A frame **qualifies** in an arm
  when it is accepted and meets the quality bar (default **0.9**). The paired comparison uses only
  frames that qualify in both arms, and the report states how many each arm excluded.
- **Minimum sample.** At least **30** matched frames and **3** sessions per arm before any claim; a
  runtime group needs **30** values before it can hold a threshold.
- **Uncertainty.** Every interval is a 95% percentile bootstrap over frames (2,000 resamples, fixed
  seed 1786), so the same inputs give the same report byte for byte, from any directory. Frames are treated as independent, which
  is optimistic when few reviewers took part; that is one reason for the session minimum. Fewer
  resamples make the interval endpoints noisier and the test slightly anti-conservative.
- **The claim.** `improvement` only when the primary metric's paired interval (default `seconds`,
  assisted minus baseline) lies wholly below zero, both minimums hold, the lower end of the paired
  accuracy interval is no more than **0.02** below zero, and the assisted arm fails the quality bar
  on no more than **0.05** more of its frames than the baseline. Both margins must lie within
  [0, 1]. Anything else is `no_claim` with every reason listed.
- **Runtime.** Browser latency, server latency, cancellation latency (ms) and peak memory (MiB) are
  separate samples, each with its own n, device, runtime and source (for example `bench/` in the
  frontend or `scripts/bench_baseline.py`). They are summarised per group as median with interval,
  p95 and maximum, and never folded into the human figures. Clocks are written down; only a
  threshold derived as below gates them.

### Input and report

One or more input files, each of this shape; `sessions` and `runtime` are both optional, but an
input set with neither is refused. Unknown keys, an unknown schema or arm, a negative or
non-finite number, an accepted frame without accuracy and a frame listed twice in one session are
refused with exit code 2 and a message naming the record.

```json
{
  "schema": 1,
  "sessions": [
    {
      "session": "s1",
      "arm": "assisted",
      "reviewer": "r1",
      "device": "8-core laptop, integrated GPU",
      "runtime": "browser WebGPU",
      "frames": [
        {
          "frame": "clip-a/000120",
          "seconds": 14.2,
          "interactions": 6,
          "corrections": {"edit": 2, "delete": 0, "reclassify": 1, "add": 0},
          "accepted": true,
          "accuracy": 0.93
        }
      ]
    }
  ],
  "runtime": [
    {
      "metric": "cancellation_latency",
      "unit": "ms",
      "device": "8-core laptop, integrated GPU",
      "runtime": "browser WebGPU",
      "source": "manual",
      "values": [31.0, 28.5, 40.2]
    }
  ]
}
```

The report (`schema` 1) records the protocol, each input's name and SHA-256, devices and runtimes
per arm, each arm's sample sizes, exclusions and per-accepted-frame figures with intervals, the
paired deltas with intervals and direction, the runtime groups, the claim with its reasons, and
the command that reproduces it, with every path reduced to its file name and every protocol
setting spelled out. It is written as JSON and as a Markdown table, and neither may overwrite
an input or the `--compare` file.

### Thresholds from measured variance

Release thresholds follow the same rule as [the ones above](#thresholds): derived from repeat
measurements, never chosen. `thresholds` takes at least three reports of the same protocol and
refuses fewer, mixed protocols, runs that disagree on which statistics had a sufficient
sample, a run whose input files (by SHA-256) repeat another run's, and runs on different sets of
devices and runtimes: thresholds are derived per setup, and a new setup needs its own runs. For each statistic it takes the worst run and widens it by the largest run-to-run spread
observed: a ratio for time, counts and runtime, a difference for accuracy and the exclusion rate.
`report --compare` exits 1 when a statistic passes its limit, and also when a statistic that has a
limit lacks a sufficient sample in the new report, so measuring less cannot pass. A malformed
input, report or thresholds file exits 2, never 1. No thresholds
are recorded yet, because no real sessions have been measured.

### Running the measurement

```sh
# a synthetic study with a known effect, to see the report shape
uv run python scripts/measure_correction_effort.py synthesize --out sessions.json --seconds-effect -5

# the report; --quality-bar, --min-pairs, --min-sessions and --primary set the protocol
uv run python scripts/measure_correction_effort.py report sessions.json --out report

# thresholds from three or more repeat reports, then a new run held to them
uv run python scripts/measure_correction_effort.py thresholds r1.json r2.json r3.json --out thresholds.json
uv run python scripts/measure_correction_effort.py report new.json --out new --compare thresholds.json
```

## Benchmarking sequence auto-labeling

`scripts/benchmark_sequence_labeling.py` scores the ways VisionSet can label a sequence against
held-out ground truth and writes a JSON report and a Markdown table. It is a script, not a
surface: there is no REST, CLI, MCP or browser entry point. The scoring is kernel code
(`visionset.kernel.domain.sequence_benchmark`) and reuses the prediction comparison's matching;
`GeometryMetric` gains `mask_iou` and `polygon_iou` beside `box_iou` for it.

### The protocol

- **Fixture.** Synthetic and generated at run time, never committed: the
  [#1729](https://github.com/Robomous/VisionSet/issues/1729) propagation scene (a striped ellipse
  `car` and a checkered square `sign` moving over blurred noise, beside a static ellipse nobody
  labels), drawn per sequence from seed **1784**. The default is 2 train and 4 evaluation
  sequences of 16 frames at 384 x 288. Each object's ground truth is its visible pixels, as a box,
  a mask and a traced polygon.
- **Split.** Sequences are the unit. Train and evaluation sequences share no name, no source and
  no frame content hash; any overlap is refused (exit 2) before anything runs, and a report whose
  split leaks does not load. No arm on this build reads the train split.
- **Seeds.** Each evaluation sequence is imported into a scratch workspace and each object is
  labeled on that sequence's own first and middle frames, as a person would. Seed frames are never
  scored. Every other frame is scored, with its distance from the nearest seed.
- **Arms.** `detector`: the connection's detector on every frame, linked by
  `propose_tracks`, run before any seed exists. `interpolation`: between the two seeds, boxes only;
  it proposes nothing past the middle seed, and that counts as misses. `propagation`:
  `SequenceLabeling` from both seeds, bidirectional, scoring each frame's nearest-seed answer
  (`nearest_seed_v1`), once seeded with boxes and once with masks. `example_conditioned` is
  reported `not_available`: no generator exists on this build
  ([#1748](https://github.com/Robomous/VisionSet/issues/1748)).
- **Metrics.** Per geometry, under that geometry's IoU: precision, recall, F1 and mean matched IoU
  at 0.5, and COCO mAP over IoU 0.50:0.95 (101 recall points) with AP50, only when every
  prediction carries a score. Each is reported overall, per class, per distance from the nearest
  seed and per frame, with unsupported and skipped counts.
- **Integrity.** Nothing is accepted. Every stored label is compared before and after each arm,
  and an arm that changed one fails the run. Frames are scored by occurrence, and the imported
  frames must hash to the fixture's bytes.
- **Admission.** Without `--real`, the detector is this build's stand-in and propagation is
  refused by it (`SequenceSessionUnsupported`), which the report records. `--real` runs D-FINE
  small and a SAM 2.1 checkpoint at their pinned revisions through the provider pool, so the
  runtime gate and the sequence-session admission hold. The process is put offline first:
  nothing is downloaded, and a revision the Hub cache cannot show complete is refused.
- **Reproducibility.** Two runs of the same command write identical bytes. The report carries no
  clock, path or random id.

Identity and temporal tracking metrics are not measured here. The report's `tracking` section is
reserved for them and stays empty until the tracking metrics in
[#1785](https://github.com/Robomous/VisionSet/issues/1785) land.

### The report

`schema` 1 records the fixture's id, SHA-256 and seed, the protocol, the split manifest (every
sequence's source and frame hashes), and per arm its status, model id, revision, family, driver,
precision and admission verdict, the scores, frames scored, seed frames excluded and skipped
counts. `--baseline` adds the delta of every headline score against an earlier report and exits 1
when one falls by more than `--tolerance` (default 0) or goes missing. `compare` does the same for
two existing reports. A report of another fixture, protocol or split is not comparable, and a
malformed, non-finite or unknown-schema report exits 2. When an arm's model id, revision,
driver or precision differs from the baseline's, the comparison lists it under
`model_differences`, naming both sides. Its deltas then compare two models and are not a
like-for-like regression check. `compare --out <stem>` also writes the comparison as JSON and
Markdown.

### Limits

- The leakage check matches frames by exact SHA-256 only. A re-encoded copy of a train frame in
  an evaluation sequence would pass; catching it would need a perceptual hash.
- Polygon scoring (`polygon_iou`) is covered only by kernel unit tests, because no arm returns
  polygons.
- The example-conditioned arm is not available
  ([#1748](https://github.com/Robomous/VisionSet/issues/1748)) and is reported as such.
- The detector arm's recall on the synthetic shapes is a limit of the fixture, not a measure of
  the detector: a COCO detector has no class for a striped ellipse or a checkered square.

### Recorded numbers

One `--real` run with SAM 2.1 tiny (fp32, `cuda`) on an RTX 5070 Ti (torch 2.15.0, transformers
5.26.0) took about 2.5 minutes. A second run wrote identical bytes. 56 frames were scored per arm.

| arm | seeded with | precision | recall | mean IoU | mAP |
| --- | --- | --- | --- | --- | --- |
| detector (D-FINE small) | — | — | 0.000 | — | 0.000 |
| interpolation | box | 1.000 | 0.500 | 0.976 | — |
| propagation (SAM 2.1 tiny) | box | 1.000 | 1.000 | 0.982 | 0.986 |
| propagation (SAM 2.1 tiny) | mask | 1.000 | 1.000 | 0.991 | 1.000 |

These say the pipeline measures what it claims on an easy synthetic scene. They do not predict
accuracy on real footage. D-FINE is a COCO detector and finds nothing in these shapes.
Interpolation's recall is half because nothing lies beyond its second seed.

### Running the benchmark

```sh
# the fixture's frames and labels, to look at (keep them out of the repository)
uv run python scripts/benchmark_sequence_labeling.py fixtures --out ~/.cache/visionset-bench/fixture

# stand-in models: interpolation measured, propagation refused, nothing downloaded
uv run python scripts/benchmark_sequence_labeling.py run --out report

# real weights from the Hub cache, compared with an earlier report
uv run python scripts/benchmark_sequence_labeling.py run --real --device cuda:0 \
    --sam-model facebook/sam2.1-hiera-tiny --out real --baseline report-before.json
uv run python scripts/benchmark_sequence_labeling.py compare report-before.json real.json
```
