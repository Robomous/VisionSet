# Dataset analytics

Analytics answer "what is in this dataset, and which items make up that number?" One query
contract serves every metric, over a dataset's trunk as it stands or over a published release.
Every answer says what was measured, over which evidence and by which algorithm, and hands back a
token that resolves to the exact occurrences behind each count.

Analytics only read. A query never writes, never runs a model, and never changes a release.
[How analytics are arranged](architecture/backend/analytics.md) shows where each answer comes from
and what identifies it. [Analytics workflows](analytics-workflows.md) walks through common questions
with a notebook and a script you can run.

## Routes

| Route | What it does |
| --- | --- |
| `GET /datasets/{dataset_id}/analytics/metrics` | The metric catalogue: unit, groupings, and whether this build computes each metric |
| `POST /datasets/{dataset_id}/analytics/query` | One metric over the dataset's trunk |
| `POST /releases/{release_id}/analytics/query` | One metric over a release's frozen contents |
| `POST /analytics/compare` | One metric over two sides of a project, and how they differ |
| `GET /analytics/selections/{token}/occurrences` | The occurrences behind a selection token, paged with `limit` and `offset` |

A query is a `POST` because its filters are a document. It is still read-only. The SDK is
`AnalyticsService` (`list_metrics`, `query`, `compare`, `resolve_selection`).

## CLI and MCP

Both are thin clients of `AnalyticsService` and answer the same documents: `--json` and an MCP
result are key for key the REST bodies. A project names its dataset; `--release TAG` (CLI) or
`tag` (MCP) names a release instead.

```text
visionset analytics metrics --project road-signs
visionset analytics query --project road-signs --metric class_counts --group-by geometry_kind
visionset analytics query --project road-signs --release v1 --metric class_counts --split train
visionset analytics query --project road-signs --metric diversity --model curated
visionset analytics query --project road-signs --metric image_quality_distribution --mode compute --group-by brightness
visionset analytics query --project road-signs --metric embedding_score_distribution --group-by uniqueness --model curated
visionset analytics compare --project road-signs --metric class_counts --baseline-release v1
visionset analytics occurrences TOKEN --limit 20 --offset 20
visionset analytics correct TOKEN --name "fix small signs" --dry-run
```

Without `--json`, `query` prints the status, evidence revision, unit, denominator, coverage and the
buckets (a histogram's as `BIN` and its exact `RANGE`), then the selection token for everything
counted and the next cursor; `geometry_distribution` prints its percentile rows before the token.
An unavailable
metric prints its reason and exits 0. `analytics metrics` also takes `--release`, and
`list_analytics_metrics` a `tag`; REST has no catalogue route for a release.

The MCP tools are `list_analytics_metrics`, `query_analytics`, `compare_analytics`,
`list_selection_occurrences`, `get_selection_correction_plan` and `create_selection_corrections`.
A refusal is the usual `{"error": {"code", "message", "retry_with", "hint", "index", "detail"}}` result with
`isError` false.

Bounds and refusals are the ones below on every surface. Two kinds of bad value are refused at
different points:

- An unknown `metric`, `mode`, `embedding_model`, geometry kind or split is refused before the call: by Click at
  exit 2 (`USAGE_ERROR` under `--json`), and by the MCP argument schema (`isError` true). REST
  answers 422 `VALIDATION_ERROR`.
- Everything else is judged by the SDK: `bins`, `limit`, `offset`, the class filter, an unknown
  `group_by` (any value of the `group_by` row below that the metric does not list), and tokens and
  cursors. Its refusal is `VALIDATION_ERROR` or an
  analytics code, at CLI exit 1 or in the MCP error result.

## Stored answers

The answers to most default queries about a dataset can be computed once and kept, so that asking
again reads no label. This is called a refresh. It changes no result, only how long one takes.

A query comes from storage when all of these hold, and is computed as usual otherwise:

- the scope is a dataset, not a release, comparison or selection;
- it has no filter, and the default bins and thresholds;
- the metric is one that is [kept](architecture/backend/analytics.md#stored-answers): not the review
  queue, image quality, quality issues or anything that needs a model;
- a refresh ran since the dataset last changed.

`scope.computed_at` then says when the refresh computed the answer, not when you asked. The answer is
still about the dataset as it is now: any change to its members or labels stops the stored answers
from matching at once.

| Surface | Refresh | See what is kept |
| --- | --- | --- |
| SDK | `AnalyticsRefreshService.refresh(dataset_id)`, or `launch` to queue it | `AnalyticsRefreshService.status(dataset_id)` |
| REST | `POST /datasets/{id}/analytics-refresh-jobs` | `GET /datasets/{id}/analytics-refresh` |
| CLI | `visionset dataset refresh-analytics -p PROJECT` | `visionset dataset analytics-refresh -p PROJECT` |
| MCP | `refresh_analytics(project)` | `get_analytics_refresh(project)` |

- **The server queues one after a promotion** that added assets. The promotion does not wait for it
  and succeeds whatever happens to it. It is a [background job](background-jobs.md): it shows
  progress and can be cancelled.
- **The CLI and MCP never queue one.** Promoting there refreshes nothing; run the command or tool
  afterwards. It works in its own process, and Ctrl-C in the CLI keeps nothing and exits 1.
- **Editing labels requests none.** Queries compute the answers until the next refresh.
- A refresh whose dataset changes while it runs keeps nothing and fails
  `ANALYTICS_REFRESH_SUPERSEDED`.
- Status reports `kept` out of `answers`, `current` (a refresh ran since the last change),
  `computed_at` of the oldest kept answer, and the latest background `job`. Kept answers live in
  `derived/` in the workspace; they are not in backups, and deleting that folder is safe.

## A query

| Field | Meaning | Limits |
| --- | --- | --- |
| `metric` | A catalogue name, for example `class_counts` | |
| `filters` | `classes`, `geometry_kinds`, `splits`; an empty list does not filter | At most 16 classes of 1 to 255 characters |
| `group_by` | One of `class`, `geometry_kind`, `split`, `width`, `height`, `aspect_ratio`, `issue`, `split_pair`, `similarity`, `provenance`, `sharpness`, `brightness`, `contrast`, `clipped_fraction`, `short_edge`, `uniqueness`, `representativeness`, `outlier_score`, `relative_box_area`, `mask_area`, `geometry_anomaly`, as the catalogue lists per metric | At most one; the metric's first grouping when omitted. A metric that lists none takes none |
| `bins` | Histogram bins, or grid cells per side for `spatial_distribution` | 2 to 64, default 20 |
| `limit` | Buckets per page | 1 to 200, default 50 |
| `cursor` | The previous page's `next_cursor` | |
| `mode` | `read` uses stored evidence only; `compute` may derive from stored evidence | Default `read` |
| `embedding_model` | Whose stored vectors `diversity`, `embedding_score_distribution` and `split_leakage` compare: `curated`, the model [embedding evidence](quality.md#embedding-evidence) judges (`--model` on the CLI). The SDK takes the model's identity, not `curated`. Any other metric ignores it, and answers as if it were omitted | Omitted, no vector is read |
| `geometry_thresholds` | `min_relative_area` and `max_aspect_ratio`, what [`geometry_anomaly`](#object-geometry) flags. Any other metric or grouping ignores them | `min_relative_area`, default 0.001, from 0 to 1; `max_aspect_ratio`, default 10, from 1 to 1000 |

Neither mode runs inference or writes anything. A value out of bounds is 422 `VALIDATION_ERROR`.

Every query and the first page of a selection read the whole scope: a dataset's trunk, in blocks, or
a release's manifest. `limit` and `offset` bound the response, not the read.
[Later pages](#evidence-revisions-and-selection-tokens) can reuse that read.

A query keeps nothing and nothing refreshes by itself: to see evidence that changed, query again. A
token or cursor minted before the change is refused as `ANALYTICS_SELECTION_STALE`. What a query,
a drill-down and a comparison cost at 500 to 10,000 images, on one machine, is in
[Performance](performance.md#analytics).

## A result

A result carries `schema_version`, the `scope` with its `evidence_revision` and `computed_at`,
`status`, `unit`, a `denominator`, `denominators` when a metric has more than one (the first is
`denominator`), `coverage` (`total`, `measured`, `missing`, `stale`), `provenance` (`algorithm`,
`version`, `params_hash`, the `thresholds` a metric judged by, and the `embedding_model` whose
vectors it compared, each null when it has none), `buckets` in the metric's order, an optional
`histogram`, `next_cursor`, and a `selection` for everything counted. A bucket has a `key`, a
`value`, the distinct `assets` behind it, a `per_asset` mean where the metric defines one (null
when its population is empty), a `facet` (a second key some metrics split a bucket by, null
otherwise), and its own `selection`, which resolves to exactly those assets.
A result also carries `quantiles` and `quantile_rows`, the percentile table of
[`geometry_distribution`](#object-geometry); every other metric answers `[]` and 0.
An available result may still carry a `reason`: it names what `coverage.missing` counts, or what the
answer left out.

`coverage` counts assets for most metrics, annotations for `spatial_distribution` and
`geometry_distribution`, model labels
for `confidence_distribution`, and vectors for `diversity`, `embedding_score_distribution` and
`split_leakage` with a model, independently of the metric's `unit`.

`status` is `available`, `unavailable` or `stale`. A metric this build does not compute yet, a
split grouping or filter over a scope without split folds, `quality_issue_counts` or
`image_quality_distribution` over images nobody measured in `read` mode, or over more of them than a
query decodes, `diversity`
or `embedding_score_distribution` without an `embedding_model`, or a comparison of more vectors
than a query compares answers `unavailable` with a `reason`. That is a normal result, not an error.

Two things change that last case. `split_leakage` over too many vectors is `available` for identical
content alone and says so in `reason`. And once [the scope's vectors are
compared](#comparing-a-large-scopes-vectors), `diversity` and `split_leakage` answer over all of
them.

## Metrics

An object is one annotation on one asset. A track is never a unit: a tracked object seen on
three frames is three objects on three assets. The denominators, missing-value rules, bins,
quantiles, divergence and weights a new metric uses are in
[statistical definitions](statistical-definitions.md).

| Metric | Group by | `value` | `assets` | Denominators | Coverage counts |
| --- | --- | --- | --- | --- | --- |
| `class_counts` | `class`, `geometry_kind`, `split` | Annotations | Assets carrying them | Annotations | Assets |
| `class_distribution` | `class` | Annotations of the class | Assets with at least one | Annotations, then assets | Assets |
| `split_breakdown` | `split` | Annotations in the fold | Every asset in the fold | Annotations, then assets | Assets |
| `image_dimensions` | `width`, `height`, `aspect_ratio` | Assets in the bin | The same assets | Measured assets | Assets |
| `object_count_histogram` | none | Assets with that many annotations | The same assets | Assets | Assets |
| `spatial_distribution` | none | Annotations centred in the cell | Assets carrying them | Placed annotations | Annotations |
| `geometry_distribution` | `relative_box_area`, `width`, `height`, `aspect_ratio`, `mask_area`, `geometry_anomaly` | Annotations in the bin or flagged | Assets carrying them | Annotations measured | Annotations |
| `quality_issue_counts` | `issue` | Images with the signal, or shared content hashes | Assets behind them | Assets the filters keep | Assets |
| `split_leakage` | `split_pair` | Groups shared across the two folds, by content hash or, with a model, by vector | Their assets in those folds | Distinct content hashes | Assets, or vectors with a model |
| `diversity` | `similarity` | Near-duplicate groups, or singletons | Their assets | Vectors compared | Vectors |
| `image_quality_distribution` | `sharpness`, `brightness`, `contrast`, `clipped_fraction`, `short_edge` | Images whose measurement is in the bin | The same assets | Images measured | Assets |
| `embedding_score_distribution` | `uniqueness`, `representativeness`, `outlier_score` | Assets whose vector's score is in the bin | The same assets | Vectors scored | Vectors |
| `label_verification` | `class`, `provenance` | Labels, with `facet` `verified` or `unreviewed` | Assets carrying them | Labels | Assets |
| `confidence_distribution` | none | Model labels whose reported confidence is in the bin | Assets carrying them | Scored model labels | Model labels |
| `review_queue` | none | The entry's score | The label's asset | Queued labels | Assets |
| `review_status_breakdown` | none | Assets in the review state | The same assets | Assets | Assets |
| `reviewed_negatives` | none | Assets without labels, reviewed or not | The same assets | Assets without labels, then assets | Assets |

`class_counts` agrees with `GET /datasets/{dataset_id}/stats` over a dataset.

`class_distribution` reports objects and images side by side and never mixes them: `value` is
over the annotations denominator and `assets` over the assets denominator, every asset in scope.
`per_asset` is the class's annotations divided by that asset denominator.

`split_breakdown` lists `train`, `val` and `test` in that order, empty folds included, for a
release published with a split recipe. A fold's `assets` counts its unannotated assets too, and
`per_asset` is the fold's annotations per asset, null for an empty fold. With a class or geometry
filter, a fold's `assets`, and its selection, are only the assets carrying a matching annotation.
Over a dataset, or a release without a split recipe, it is `unavailable`.

`image_dimensions` bins each asset's recorded width, height, or width divided by height. With
`bins` = n, the n + 1 `histogram.edges` are equal-width from the smallest measured value to the
largest, `edge[i] = min + (max - min) * i / n`, with both ends exact. If every value is equal the
range is `[v, v + 1]`. A value `x` falls in bin `i` when `edge[i] <= x < edge[i + 1]`, and the
largest value falls in the last bin. Bucket keys are the bin indexes `0` to `n - 1`, every bin
listed, and `histogram.counts` holds the same values. An image with no recorded size, or a
point-cloud asset, is never guessed: `coverage.missing` counts it and `reason` says which. With a
class or geometry filter, only assets carrying a matching annotation are binned.

`object_count_histogram` keys are annotation counts in numeric order. `0` means no stored
annotation matching the filters. It is not a reviewed-negative claim: whether anyone reviewed
an asset and found nothing is what `reviewed_negatives` answers, over a dataset only.

`spatial_distribution` places each annotation's centre, the middle of its axis-aligned extent,
divided by the asset's width and height, on an n by n grid. Cell `i` spans `[i / n, (i + 1) / n)`
on each axis, the last cell closed; the cell is computed in exact arithmetic, so a centre on a
boundary lands in the cell it opens. Keys are `x,y` cell indexes from the top-left, ordered by row
then column, and only non-empty cells are listed. The extent is exact for `bbox`, `obb`,
`polygon`, `polyline` and `keypoints` (unlabelled vertices excluded) and is a `mask`'s enclosing
box. These are never placed, and land in `coverage.missing` with a `reason` naming them:
`classification_tag`, `cuboid_3d` and `polyline_3d`, which have no extent on the image; anything
on an asset with no recorded size; an empty mask or a skeleton with no labelled vertex; a mask
whose size is not the asset's; and a centre outside the image.

`review_status_breakdown` lists `labeled`, `reviewed_empty` and `unreviewed` in that order, empty
buckets included, over the [review state of each asset](#verified-and-unreviewed-labels). The
denominator is the assets the filters keep. A class or geometry filter keeps the assets carrying
a matching label; each asset's state is still judged from all its labels.

`reviewed_negatives` looks only at assets with no stored label and lists `reviewed_empty` and
`unreviewed_empty`, empty buckets included. Its denominators are `assets without labels`, then
`assets`, every asset the filters keep. An asset holding only unreviewed model labels has labels,
so it is in neither bucket. A class or geometry filter keeps only labeled assets, so both buckets
are 0 and `reason` says why: it is not a claim that there are no negatives.

Both answer `unavailable` over a release, which does not record who judged its assets.

`quality_issue_counts` (grouped by `issue`) counts the [image signals](quality.md#image-signals) per
code over the scope's images, and adds a `DUPLICATE_CONTENT` bucket whose value is the number of
content hashes two or more assets share; three copies of one image are one group. It scores nothing
of its own: the signals are the dataset image-signal report's, measured under the default
thresholds and without its evidence cap. `provenance.thresholds` lists the thresholds and
`provenance.version` is the image-signal algorithm version. Both are bound into `params_hash` and
into every selection token, so a cursor minted under other thresholds or another version is
`ANALYTICS_TOKEN_INVALID` and a token is `ANALYTICS_SELECTION_STALE`.

It reads [kept measurements](quality.md#keeping-measurements) first. `read` answers when no image in
scope is left to decode, and otherwise is `unavailable` and says how many are. One image that does
not decode is enough for that, because it never gets a measurement; `compute` reports it. `compute` decodes the ones not kept. Both give the same numbers. A token minted by a
`compute` query, or built by hand, resolves to exactly what a `compute` query would show.
`coverage.total` is every asset in the scope, whatever the filters, as for `class_counts`.
`coverage.measured` counts the images measured among the assets the filters keep, and
`coverage.missing` the images there that could not be measured, which are also the
`IMAGE_UNMEASURABLE` bucket; `reason` counts them by missing media, unsupported bit depth and
failed decode. Assets that are not images are in neither. A token resolved after media
vanished returns the then-current `IMAGE_UNMEASURABLE` set. The denominator is the assets the
filters keep: a class or geometry filter keeps the assets carrying a matching label, and a split
filter the assets in those folds. A signal is never a defect, and nothing is removed.

`DUPLICATE_CONTENT` is exact bytes only, and on a dataset's trunk it is always zero, because a
project holds one asset per content hash. It fires only on a release whose manifest was built by hand
or imported. A zero means none were found by hash, not that no two images look alike.

**Cost.** Each query page and each drill-down page of a signal bucket decodes every image in scope
that has no kept measurement, one at a time, and keeps nothing itself. A [measurement
pass](quality.md#keeping-measurements) over the dataset is what makes the next call quick, and what
makes a larger scope answerable at all. A release uses the dataset's measurements, because they are kept
by content; an image that left the dataset before it was measured has none, and is decoded. `limit` bounds the buckets returned, not the images decoded. What bounds
the decoding is `ANALYTICS_MAX_DECODED_IMAGES`, 1,000 images, counted after the class, geometry and
split filters and over images that would be decoded only. A query over more answers
`unavailable` without decoding anything, with the reason `scope too large: N images exceed the 1000
an analytics query decodes; narrow it with class, geometry or split filters, or measure the dataset's images first`. A signal-bucket
drill-down over more is refused as 422 `ANALYTICS_TOKEN_INVALID` with the same sentence; a token
minted before a dataset grew past the bound is refused as `ANALYTICS_SELECTION_STALE` first,
because its evidence revision moved. The `DUPLICATE_CONTENT` value and its drill-down, and
`split_leakage`, read content hashes only, decode no image and are not bounded this way.

`split_leakage` (grouped by `split_pair`) answers over a release published with a split recipe; a
dataset's trunk or a release without one is `unavailable`. A bucket such as `train:test` counts the
content hashes that assets in both folds share, and its selection resolves to those assets; an
asset in no fold is not counted. The denominator is every distinct content hash in the folds
judged, singletons included. A group spanning all three folds counts once in each of its three
pairs, so the buckets can sum to more than the groups that leak.

This is an exact-hash invariant check. The split recipe always puts identical bytes in one fold,
so any release it cut reads zero; a zero means the invariant was verified, not that the folds hold
no similar images. A bucket means a release's folds break that guarantee. Nothing is reassigned or
removed.

With an `embedding_model`, `split_leakage` also counts near-duplicate groups of stored vectors, as
`diversity` finds them below, whose assets sit in more than one fold. Their buckets are keyed
`similar:train:test` and so on, beside the exact-hash ones, and resolve to the assets of those
groups in the two folds. A copy with identical bytes has an identical vector, so an exact-hash
group whose copies both hold a current vector is also a near-duplicate one: the exact and
`similar:` buckets overlap, and summing them counts the same leak twice. `coverage.measured`,
`missing` and `stale` then count the vectors, and the vector bound below applies. Without a model
nothing changes and no vector is read.

Over the vector bound, with no comparison kept, the answer is partial. It is `available` with the
exact-hash buckets and no `similar:` ones, `coverage.measured` is 0, the vectors left uncompared count
in `coverage.missing`, and `reason` starts with `only identical content is counted, not
near-duplicate vectors`. **Check `coverage.measured` before reading a missing `similar:` bucket as no leak.** A
[comparison of two sides](#comparing-two-sides) reports the difference in `coverage` and withholds
every delta, and the answer cannot be saved as a [curation view](curation.md).

`diversity` (grouped by `similarity`) answers only when the query names an `embedding_model`;
without one it is `unavailable` with a reason that says to name one. It compares the whole-asset
vectors of that model stored for the assets the filters keep; region vectors are not compared. An
asset's vector is current when it is stored under the key its content and the model give now, the
judgement [embedding evidence](quality.md#embedding-evidence) makes. An asset holding only
vectors of another model or revision, or of other content, counts in `coverage.stale`, and one
holding none in `coverage.missing`; neither is compared, and nothing is computed or deleted.
The partition is per whole-asset vector, unlike embedding evidence, which counts assets and
regions apart: an asset whose only current vector is a region vector counts as missing, and one
holding another model's asset vector beside a current region vector counts as stale. A current
vector that cannot be compared, all zero or of another dimension than most of the scope's, also
counts as missing rather than failing the query. `coverage.measured` is the vectors compared,
which is also the denominator.

Two assets are near-duplicates when the cosine of their vectors is at least 0.95
(`ANALYTICS_NEAR_DUPLICATE_COSINE`), and a group joins every asset reachable through such pairs,
so two members of one group can be further apart than that. The `near_duplicate` bucket counts
the groups and resolves to their assets; `singleton` counts the compared assets in no group. Both
are values of the unit `groups`: a singleton is a group of one. `provenance.thresholds` carries
`min_cosine`, `provenance.embedding_model` the model and its revision, and both are bound into
`params_hash` and every token. A near-duplicate is a finding for a person to review: nothing is
deleted, merged or moved to another fold. Uniqueness, representativeness and outlier scores are
binned by `embedding_score_distribution` below; the flagged vectors, clusters and medoids are the
separate [embedding-outlier report](quality.md#embedding-outliers) and
[uniqueness and representativeness report](quality.md#embedding-uniqueness-and-representativeness),
a [diverse subset](quality.md#embedding-subsets) is a separate preview, and a
[two-dimensional projection](quality.md#embedding-projection) is a separate picture, which the
browser draws as the [embedding map](#the-embedding-map).

**Vector bound.** When no comparison of the scope is kept, a query compares every pair of vectors
itself, in pure Python, so the time grows with the square of their number: 500 vectors of 768
dimensions take about 3 seconds on a laptop, per query page and per drill-down page.
`ANALYTICS_MAX_COMPARED_VECTORS` is 500, counted after the filters over current vectors only, before
any vector is read. Over it, `diversity` answers `unavailable` with `scope too large: N vectors
exceed the 500 an analytics query compares, and their comparison is not kept or could not be read just
now; narrow it with class, geometry or split filters, or compare the scope's vectors first`, a
drill-down is `ANALYTICS_TOKEN_INVALID` with the same sentence, and `split_leakage` answers in part,
as above. A kept comparison can be missed while another process holds its file, so ask again before
comparing again. The clauses about comparing are left out when the scope holds more vectors than a
comparison takes. Exact-hash `split_leakage` buckets and their
drill-downs read no vector. The scope's members themselves are still read whole, one annotation
read per member as for every metric, and held in memory for the query; that read is not bounded.

### Comparing a large scope's vectors

Compare the vectors of a dataset or a release once, and `diversity` and `split_leakage` answer over
all of them, whatever filter, fold or selection narrows the query. The comparison takes every pair of
current whole-asset vectors, up to 10,000 vectors (`ANALYTICS_MAX_BACKGROUND_VECTORS`), and keeps
which pairs are near-duplicates.

| Surface | Compare | See whether it is done |
| --- | --- | --- |
| SDK | `VectorComparisonService.compare(scope, model)`, or `launch` to queue it | `VectorComparisonService.status(scope, model)` |
| REST | `POST /analytics/vector-comparison-jobs` with `scope` and `embedding_model` | `GET /analytics/vector-comparison?scope_kind=dataset&scope_id=ID` |
| CLI | `visionset dataset compare-vectors -p PROJECT [--release TAG]` | `visionset dataset vector-comparison -p PROJECT [--release TAG]` |
| MCP | `compare_vectors(project, tag?)` | `get_vector_comparison(project, tag?)` |

- **The answer is exact.** Every pair is compared, and the numbers, buckets and tokens are the ones a
  query comparing the vectors itself would give. Nothing is sampled.
- **It is kept for exactly these vectors.** Adding, removing or replacing one, or another model
  revision, needs another comparison, which compares everything again. Until then a query falls back
  to the vector bound. A label edit needs none. A dataset and a release holding the same vectors
  share one.
- **Over REST it is a [background job](background-jobs.md)** with progress in pairs. A launch while a
  comparison of the same vectors is waiting or running returns that one. The CLI and MCP compare
  inline and queue nothing.
- **Cancelling keeps nothing**, and neither does a crash. A cancel that arrives while the finished
  comparison is being stored is too late, and the comparison is kept. Running it again starts over and gives the
  same answer.
- **Vectors that change during a run** fail it with `VECTOR_COMPARISON_SUPERSEDED`, and nothing is
  kept. Start it again.
- **Over 10,000 current vectors** it is refused with `EMBEDDING_INVALID` before any vector is read.
  Compare a smaller dataset or a release.
- **It uses numpy when that is installed**, as it is wherever VisionSet runs models. Without numpy the
  answer is the same and takes far longer: 10,000 vectors of 768 values took about 2.5 seconds with
  numpy on one machine, and are estimated, not measured, at 16 minutes without it
  ([Performance](performance.md#vector-comparison)).
  From Python, pass `comparer=vector_block_comparer()` from `visionset.inference.vector_blocks` to
  `VectorComparisonService`, or it compares without numpy.
- **It can be dropped.** What is kept is
  [disposable](architecture/decisions/a-stored-analytics-answer-is-disposable.md): it can be evicted
  to make room, is not in a backup, and is made again by comparing again.

The status counts `vectors` (current), `stale` and `missing` members, `max_vectors` and whether they
are `compared`. `job` is the latest background comparison of the scope, or null.

**There is no approximate index.** Exact comparison is what sets the 10,000 limit. A proposal to use
an approximate index must first show its recall, measured against this exact answer: the share of
these pairs it finds, at each threshold it would serve, on data that is named and can be obtained. A
pair it misses is a leak or a duplicate nobody is told about.

### Object geometry

`geometry_distribution` measures the size and shape of each label. It follows the
[object geometry definitions](statistical-definitions.md#object-geometry). A shape is measured by
the axis-aligned box that encloses it, in the asset's pixels, not clipped to the image. Unlabelled
keypoints and vertices are left out.

| Grouping | The value of one label |
| --- | --- |
| `relative_box_area` (default) | Box width × height ÷ (asset width × asset height). It can exceed 1 |
| `width`, `height` | The box side, in pixels |
| `aspect_ratio` | Box width ÷ height |
| `mask_area` | Foreground pixels, for masks only. It is not a box area |
| `geometry_anomaly` | Not a number: the unusual shapes listed below |

A numeric grouping is a histogram of `bins` equal-width bins, built as for `image_dimensions`,
with keys `0` to `n - 1`. A bin's `value` counts annotations and its `assets` the distinct assets
that carry them. The denominator is the annotations measured.

`coverage` counts annotations. These are not measured, are counted in `coverage.missing` and are
named in `reason`:

- `classification_tag`, `cuboid_3d` and `polyline_3d`, which have no box on the image;
- an empty mask, or a shape with no labelled vertex;
- a mask whose size is not the asset's, or whose asset has no recorded size;
- for `relative_box_area` and `geometry_anomaly`, a label on an asset with no recorded size;
- for `aspect_ratio`, a box of zero height;
- a value that is not finite.

For `mask_area`, only masks are in `coverage`. The other labels are named in `reason` only.

**Percentiles.** `quantiles` holds rows of `label_class`, `split`, `annotations`, `missing`,
`assets`, `p5`, `p25`, `p50`, `p75` and `p95`. A null `label_class` is every class, and a null
`split` every fold. First comes the whole scope, then each fold of a release with a split recipe,
then each class, the one with the most annotations first, each followed by its folds. A percentile
is null, not 0, when nothing was measured. A result carries at most
`ANALYTICS_MAX_QUANTILE_ROWS`, 200 rows, and `quantile_rows` says how many there are. Filter by
class to reach the rest. The rows are the same on every page of buckets. `geometry_anomaly` has
none.

**Unusual shapes.** `geometry_anomaly` lists these buckets in this order, empty ones included. A
label can be in more than one.

| Bucket | A label is in it when |
| --- | --- |
| `tiny` | Both sides are above 0 and the relative box area is below `min_relative_area` |
| `extreme_aspect_ratio` | Both sides are above 0 and the long side is more than `max_aspect_ratio` times the short one |
| `zero_side` | The width or the height is 0 |
| `outside_image` | The box passes an image edge by more than 0.01 px |

A label exactly on a threshold is not flagged. The thresholds are `min_relative_area`, default 0.001
(from 0 to 1; about a 20 by 20 px box in a 640 by 640 image), and `max_aspect_ratio`, default 10
(from 1 to 1000). REST takes them in `geometry_thresholds`, in a query or a comparison body, the CLI
as `--min-relative-area` and `--max-aspect-ratio`, MCP as `min_relative_area` and
`max_aspect_ratio`, and a [saved view](curation.md) in its spec's `thresholds`. The 0.01 px
tolerance is fixed. It absorbs rounding from rotation and from formats with normalized coordinates.
`provenance.thresholds` carries the two thresholds and `frame_tolerance_px`. All are bound into
`params_hash` and into every token of this grouping.

**Reading it.** A flag is advice for a person to review, never a defect. A small or thin object may
be real, and an object may be labelled past the image edge on purpose.

**Example.** A 640 by 640 image holds three boxes, written as width × height: A is 16 × 16, B is
200 × 10, and C is 60 × 60 with its left edge at x = 600.

- A covers 256 ÷ 409600 = 0.000625 of the image, so it is `tiny`.
- B is 20 times as wide as it is high, so it is in `extreme_aspect_ratio`.
- C ends at x = 660, 20 px past the edge, so it is in `outside_image`.

Grouped by `width` with 4 bins, the edges are 16, 62, 108, 154 and 200 and the counts 2, 0, 0
and 1. The widths are 16, 60 and 200, so P5 is 20.4, P50 is 60 and P95 is 186.

**Limits.** Overlapping duplicate labels are not repeated here: the
[review queue](#review-queue) finds them by IoU. A
[comparison](#comparing-two-sides) bins each side alone, so sides with different edges, or with
labels left out, are incompatible. The browser view shows the bars, not the percentile rows.

### Score distributions

`image_quality_distribution` and `embedding_score_distribution` bin one score per asset, so a chart
can show where a threshold falls among the scope's assets rather than only how many crossed it.
Their grouping names the score; the first listed is the default. Bins, edges and keys are as for
`image_dimensions`: `bins` equal-width bins from the smallest value to the largest, every bin
listed in numeric order, and `histogram.counts` holding the same values. Each bin's selection
resolves to exactly the assets in it, and resolving one measures every asset again, because an edge
depends on every value. Neither scores anything of its own, neither has a threshold of its own,
and nothing is flagged, removed or moved to another fold on a score.

`image_quality_distribution` measures each image as the [image-signal report](quality.md#what-is-measured)
does, rounded to 4 places as its evidence is: `sharpness` (variance of the Laplacian, blur),
`brightness` (mean grey value, exposure), `contrast` (standard deviation of grey),
`clipped_fraction` (share of pixels at 0-2 or 253-255) and `short_edge` (the shorter edge in pixels,
resolution). `provenance.thresholds` carries the default signal thresholds, such as `min_sharpness`
and `max_brightness`, so a chart can mark where a signal starts, and `provenance.version` the
image-signal version; both are bound into `params_hash` and every token. It uses kept measurements,
`read` and `compute`, and the `ANALYTICS_MAX_DECODED_IMAGES` bound exactly as
`quality_issue_counts` does. `coverage` is as for `quality_issue_counts`;
the images that could not be measured, and the filtered assets that are not images, are never
binned, and `reason` names how many of each.

`embedding_score_distribution` reads the same current whole-asset vectors of the named model as
`diversity`, with the same `coverage.stale` and `coverage.missing` (an all-zero vector, or one of a
minority dimension, counts as missing), at most 500 vectors, checked before any is read and whether or
not the scope's vectors are compared, the same `+` on the evidence revision, and the same refusal without a model. It scores them as one group
under the reports' default parameters:

- `uniqueness` is a vector's mean cosine distance to its `k` nearest others, 0 to 2, higher being
  rarer, as in the [uniqueness and representativeness report](quality.md#embedding-uniqueness-and-representativeness).
- `representativeness` is `1 - d / 2` for `d` the vector's cosine distance to its own cluster's
  medoid, 0 to 1, 1 being the medoid, from that report's seeded k-means. It is a score per vector, so
  it is binned like the others; the clusters themselves are the report's.
- `outlier_score` is the vector's local outlier factor, the score the
  [embedding-outlier report](quality.md#embedding-outliers) flags by default, near 1 for a typical
  vector.

`provenance.thresholds` carries the numeric parameters: `k`, `min_group_size`, `coverage_radius`
and `seed` for the first two, `k`, `max_lof` and `max_knn_distance` for `outlier_score`, where
`max_lof` is where the report starts to flag. `provenance.version` is that report's version and
`provenance.embedding_model` the model and its revision; all of them are bound into `params_hash`
and every token. Fewer comparable vectors than a group needs (6 under the defaults) score nothing:
the answer is `available` with no bins, `coverage.measured` 0 and a `reason` saying how many are
needed. These scores are signals: a rare vector is not a defective one.

An embedding score is relative to the vectors it is scored among, and those are the current
vectors of the scope the query reads, after its filters. The reports score the whole trunk, so a
vector's score here equals the report's only for an unfiltered query over the trunk: over a
release, under a class, geometry or split filter, or within a comparison side's token, the same
vector can score differently because its neighbours and clusters differ. An image measurement
depends on its image alone and never differs this way.

A bin's selection token also carries a digest of every image measured and its value for
`image_quality_distribution`, as an embedding bin carries the vectors it read. Media that vanished,
or now measures differently, since the query makes the token `ANALYTICS_SELECTION_STALE` rather
than resolving to other assets; query again.

`label_verification`, `review_queue`, `review_status_breakdown` and `reviewed_negatives` answer
`unavailable` over a release. The review metrics below read stored labels and job progress only:
they take no predictions and never run a model.

Every other catalogued metric not listed above answers `unavailable` in this build.

### Verified and unreviewed labels

A label is **verified** when a person judged it: its job holds its asset at a judged progress,
or it has no job and is not a model's (a person's or an import's label). Every other label is
**unreviewed**. This is the rule the suspect-annotation report uses. Model labels in a
pre-labeled, unannotated or skipped asset stay unreviewed until someone reviews them.

An asset has one review state, the rule of the
[missing-annotation report](quality.md#missing-annotations):

- `labeled`: at least one of its labels is verified;
- `reviewed_empty`: it has no label, and a job settled it as `annotated` or `accepted`. When an
  asset sits in several jobs, any one of them settling it is enough; a skipped asset is not
  settled. An asset whose labels were deleted counts only once a completed batch leaves it
  `annotated`, or a later one settles it; until then it is `unreviewed`
  ([the rule](datasets.md#a-member-emptied-and-never-settled));
- `unreviewed`: neither, including an asset whose only labels are unreviewed.

`label_verification` puts each class (or each provenance: `human`, `model`, `import`) in two
buckets, with `facet` `verified` or `unreviewed`. A bucket's `value` counts labels (objects)
and its `assets` counts the distinct assets (images) that carry them. The `denominator` is
every label counted. A release does not record who judged its labels, so this metric and
`review_queue` answer `unavailable` over a release.

### Reported confidence

`confidence_distribution` is a histogram of the confidence a model reported on its own labels
(`provenance` `model`). It is the model's reported score, **not a calibrated probability**. Human
and imported labels are never counted. A model label with no score is counted in
`coverage.missing`, not in a bin, so `coverage` counts model labels here, not assets.

Unlike `image_dimensions`, the range is fixed: the `bins` bins split [0, 1] evenly, with
`edge[i] = i / bins`. Each bin includes its lower edge and excludes its upper edge, except the
last bin, which includes 1. Bucket keys are the bin indexes `0` to `bins - 1`, every bin listed,
and `histogram.counts` holds the same values.

### Review queue

`review_queue` ranks labels worth a look, from stored signals only. Each entry is a bucket: its
`key` is the annotation id, `facet` is the reason, `value` is the score, and its selection
resolves to the label's asset and frame occurrences.

| Reason | Which labels | Score |
| --- | --- | --- |
| `duplicate` | Each of two same-class labels on one asset whose bounding boxes overlap at IoU 0.8 or more; other geometries are not compared | 2 + IoU |
| `low_confidence` | An unreviewed model label reporting a confidence below 0.5 | 2 - confidence |
| `unreviewed_model` | Any other unreviewed model label | 1 - confidence, or 1 with no score |

The `duplicate` threshold and overlap measure are the suspect-annotation report's, but the queue
weighs every stored label, reviewed or not. The quality report's suspect findings weigh judged
labels only, so the two can list different duplicates.

The ranges do not overlap, so a duplicate always ranks first. A label can appear once per
reason. Entries are ordered by score, highest first, then by annotation id, then by reason,
and are paged by `limit` and `next_cursor` like any other buckets. Every page and every selection
resolve re-reads the scope and re-ranks the whole queue: paging bounds the response, not the
read. Reading the queue changes nothing: it never accepts, edits or deletes a label. A queue of
candidates you supply, ranked by uncertainty, diversity and coverage, is the separate
[review queue](quality.md#review-queues).

### Metrics that need predictions

`disagreement` (labels that a model's predictions suggest are missing or wrong),
`class_confusion` and `precision_recall` compare labels with predictions. VisionSet stores no
predictions for a dataset or a release; they come only from an explicit evaluation that names
a job and supplies them. These metrics always answer `unavailable` with that reason.
## Comparing two sides

`POST /analytics/compare` (`AnalyticsService.compare`, `analytics compare`, `compare_analytics`)
measures one metric over a `baseline` and a `proposed` side and says how they differ. It only
reads. A side is exactly one of:

- a `scope`: a dataset's trunk or a release, by id (on the CLI and MCP, a side with no release tag
  and no selection is the project's trunk);
- a `selection`: any selection token, including one a comparison minted. The side is the token's
  own scope narrowed to the assets the token resolves to, read exactly as
  `GET /analytics/selections/{token}/occurrences` reads it.

Both sides share the `metric`, `filters`, `group_by`, `bins`, `mode` and `embedding_model`. There is
no `limit` or `cursor`: each side's result carries every bucket.

```json
{
  "baseline": {"scope": {"kind": "release", "id": "…"}},
  "proposed": {"selection": "eyJ…"},
  "metric": "class_counts"
}
```

The answer carries:

- `baseline` and `proposed`: each side's result, exactly what a query over that side answers, with
  every bucket and `next_cursor` null. Over a selection side, `coverage.total` and every count are
  the narrowed assets, and each token it carries resolves within that side.
- `compatible`, and `incompatibilities`: every reason the two results cannot be read bucket for
  bucket, each a `field` with the `baseline` and `proposed` value rendered as text. They are
  `metric` (for `review_queue`, whose values rank labels for review rather than count anything,
  so no delta between two queues means something), `status` (either side not `available`), `schema_version` and `classes` (the release's frozen
  schema, or the project's active one for a trunk), `folds` (split folds on one side only,
  reported only when the metric, the grouping or the filters use folds),
  `provenance.params_hash`, `provenance.version`, `provenance.thresholds`,
  `provenance.embedding_model`, `denominators` (their names), `histogram.edges`, and `coverage`
  (`measured/total`, when either side measured less than its whole scope). `compatible` is true
  exactly when the list is empty. `field` is plain text, not an enum: a later build may add one.
- `deltas`: one row per bucket `key` and `facet` on either side (the facet is null for a metric
  without one, and a review state for `label_verification`), keys that are whole numbers first in
  numeric order and the rest by text, then by facet. A row has the `baseline` and `proposed` values, null on a side
  without that key, and `delta`, proposed minus baseline. `delta` is null when a side lacks the
  key, and on every row when the sides are not compatible. A missing key is not read as zero.
- `overlap`: `shared`, `only_baseline` and `only_proposed`, each a selection with its asset count
  and a token, by asset id over each side's whole membership (its scope, narrowed by its token),
  whatever the filters. Resolve them at the occurrences route; `shared` and `only_baseline` are
  minted against the baseline, `only_proposed` against the proposed side.

Nothing is reconciled. Histograms with different edges are not re-binned, two schemas are not
mapped onto each other, and a missing bucket is not filled in: the difference is reported and the
deltas are withheld.

On the CLI and MCP the sides must belong to the project named by `--project` or `project`, even
when both are selections: an unknown project is `PROJECT_NOT_FOUND`, and sides of another project
are `ANALYTICS_COMPARISON_REFUSED`. REST takes no project; its sides need only share one.

**Limits.** `ANALYTICS_MAX_DECODED_IMAGES` and `ANALYTICS_MAX_COMPARED_VECTORS` bound each
measurement, not the call. Answering a side is one measurement, and resolving a selection side's
token is one more for every selection token it nests, overlap tokens excepted, which measure
nothing themselves. A selection token nests at most 3 tokens (`ANALYTICS_MAX_SELECTION_DEPTH`),
itself included, and a comparison side's token at most 2, so the tokens the comparison mints
around it still resolve. A comparison therefore measures at most 6 times: with `mode=compute`,
`quality_issue_counts` and two selection sides that each nest a signal-bucket token, up to 6,000
images are decoded, or 3,000 vectors compared under the vector bound. Resolving a token at the
occurrences route measures at most 4 times. A side over a bound is `unavailable`, or for
`split_leakage` partial, and either is an incompatibility. A
[kept comparison](#comparing-a-large-scopes-vectors) of a side's scope lifts the vector bound for that
side, narrowed by a token or not. Each side reads its whole scope as a query does.

The tokens a comparison mints nest its sides' tokens, so each nesting grows a token by a third, and
an overlap token carries both. Before anything is measured, a comparison is refused as
`ANALYTICS_TOKEN_INVALID` when a side's token nests too deeply, or when an overlap token, or the
shortest bucket token a side could mint, would exceed 8192 characters. A bucket token longer than
that shortest form, by its bucket key and the digests it carries, is refused only once it is
minted, after measuring.

| Refusal | When |
| --- | --- |
| 422 `ANALYTICS_COMPARISON_REFUSED` | The two sides belong to different projects, or not to the project the CLI or MCP call names |
| 409 `ANALYTICS_SELECTION_STALE` | A side's token is stale, as for the occurrences route. One stale side fails the whole call; there is no half answer |
| 422 `ANALYTICS_TOKEN_INVALID` | A side's token is invalid, as for the occurrences route, or nests too deeply, or a token the comparison would mint is too long |
| 422 `ANALYTICS_SCOPE_UNSUPPORTED` | A side names a `view`, or its token is a [preview's](#previewing-other-populations) |
| 422 `VALIDATION_ERROR` | A side names both or neither of a scope and a selection, or a knob is out of bounds |
| 404 `DATASET_NOT_FOUND`, `RELEASE_NOT_FOUND` | A side's scope does not exist |

## Evidence revisions and selection tokens

A release's evidence revision is its own id, because a release never changes. A dataset's is a
digest of its members, their content hashes, recorded sizes and modalities, their labels and their
frame occurrences, so it moves whenever the trunk does, or a clip or scan sequence is imported that
shows a member. A query that compared stored vectors appends `+` and a digest
of which vectors were current, so storing or replacing one moves the revision even of a release;
a query that read no vector keeps the plain revision.
It covers each label's provenance, its confidence and whether a person judged it, and each
asset's review state, so a confidence edit, a withdrawn review or an unlabeled asset marked
reviewed moves it too. Since this release it covers them for every
metric, so a dataset token or cursor minted by an earlier release is refused as stale: query again.

A selection token is stateless: it encodes the scope, the evidence revision, the metric, the
grouping, the bucket, the filters and, for `class_distribution`, `split_breakdown`,
`image_dimensions`, `object_count_histogram`, `spatial_distribution`, `geometry_distribution`, the
five review metrics and the two score distributions, the bins, plus a digest
of the thresholds, parameters and algorithm version for `quality_issue_counts`, the score
distributions and `geometry_anomaly`, and for a query that compared
vectors the model and a digest of which stored vectors were current, with a digest over them, and
is at most 8192 characters. A vector stored or replaced since then makes a token that compared
vectors, and a cursor of such a query, `ANALYTICS_SELECTION_STALE`; a cursor under another model
is `ANALYTICS_TOKEN_INVALID`, checked even when the answer is `unavailable`. Comparing a scope's
vectors changes no token that compared them already. It makes a selection of everything a partial
`split_leakage` answer counted stale, because the answer now holds more. A token is not an
authorization, and it is not secret: anyone holding it can read what it encodes, and the model it
names is trusted on resolve within the project its scope belongs to.
Resolving it lists occurrences, each with its `asset_id`, `occurrence_id`, `source_id` and `position`
in that source, ordered by source, in registration order, then position. An asset seen at two
positions of a clip, or in two clips, appears once per occurrence. An asset outside any clip appears
once, after the others and by asset id, with the last three null. `total` counts the occurrences and
`assets` the assets they show.

Pages after the first are quick in the server and in a Python program that keeps the workspace open:
they reuse the members the first page resolved until anything is written to the workspace, and
answer what a fresh read would. Each CLI command and MCP call opens the workspace anew, so each
resolves the selection again.
[Paging a selection](architecture/backend/analytics.md#paging-a-selection) has the details.

A token can also be [sent to correction](batches.md#correcting-an-analytics-selection): the one
thing done with a selection that writes, and it creates draft batches only.

| Refusal | When |
| --- | --- |
| 409 `ANALYTICS_SELECTION_STALE` | The scope's evidence revision is not the token's or cursor's, a token's thresholds or algorithm version are not the current ones, the stored vectors it compared changed, checked before the vector bound, or a partial `split_leakage` answer's vectors have been compared since, or the images an image-measurement bin measured, or their values, changed. Run the query again |
| 422 `ANALYTICS_TOKEN_INVALID` | The token or cursor is malformed, too long, altered, nests more than 3 tokens, from another query, or names a metric, grouping or split its scope cannot answer, a signal or image-measurement bucket over more images than a query decodes, a vector bucket over more vectors than a query compares whose comparison is not kept, or no longer, or a `diversity` or embedding-score selection naming no model |
| 422 `ANALYTICS_SCOPE_UNSUPPORTED` | The scope kind is `view`, which is reserved, or the token is a [preview's](#previewing-other-populations) |
| 404 `DATASET_NOT_FOUND`, `RELEASE_NOT_FOUND` | The scope does not exist |

A token a comparison's selection side minted also carries that side's own token, and resolves only
within it. An overlap token carries each side's scope, evidence revision and token, and is
`ANALYTICS_SELECTION_STALE` once either side's evidence moves.

A token minted for one dataset never resolves against another: changing the scope it names breaks
its digest or its evidence revision.

## Previewing other populations

An ingest attempt, a batch before promotion, a proposed split and an export are not datasets or
releases, so no metric runs over them. From Python, `PreviewScopeService` counts what each holds and
pages the exact members. It is experimental. The proposed split also has a REST, CLI and MCP form: a
[split preview](releases.md#previewing-a-split) returns the token, and its
[members](releases.md#the-members-behind-a-cell) are paged by unit, fold and class. The other
three are Python only, and the browser has none.

```python
from visionset.kernel.domain import PreviewUnit, SplitRecipe, SplitScopeRequest
from visionset.kernel.services.preview_scope_service import PreviewScopeService

previews = PreviewScopeService(workspace)
scope = previews.open(
    project.id,
    SplitScopeRequest(
        dataset_id=dataset.id, recipe=SplitRecipe(train=0.8, val=0.1, test=0.1, seed=7)
    ),
)
page = previews.members(project.id, scope.token, PreviewUnit.ANNOTATION, limit=50)
```

- Each unit (file entries, assets, occurrences, annotations, derived samples) has a count, or is
  unavailable with a reason. Unavailable never means zero.
- An ingest preview names only the entries it could not read, not the assets it created or reused.
  The [attempt profile](ingest.md#profiling-an-attempt) lists those, and the
  [batch profile](batches.md#profiling-a-batch) tells what is known of a batch before promotion.
- To preview an export, pass the installed exporters and drivers to the constructor. A recipe whose
  driver is not passed is refused, as the export would be. A note says when the export needs consent
  to a loss.
- `members` refuses with `ANALYTICS_SELECTION_STALE` once the labels, schema, recipe or anything
  else the preview read has changed. Open it again.
- `split_members` reads the members of a split preview of one dataset, and refuses any other token
  with `ANALYTICS_TOKEN_INVALID`.
- Later pages of a split preview are quick while the workspace stays open and nothing is written to
  it. Every page of the other three reads the whole scope again.
- A preview token cannot be sent to correction or resolved as a selection: both answer
  `ANALYTICS_SCOPE_UNSUPPORTED`.

[Preview scopes](architecture/backend/analytics.md#preview-scopes) lists what each covers and where
it stops.

## The browser view

The Dataset section's **Analytics** view (`screens/dataset/analytics/`) measures the open version
beside the occurrences behind each number, over the routes above. A switch at the end of the wall's
band moves between *Images* and *Analytics*; where it sits is
[navigation.md](ui/navigation.md#inside-a-project)'s. The view's band carries the shared filter
(class, shape, and split on a release published with one), a line under it names the filters applied
as removable chips and says, in a polite live region, what is selected and how many assets it holds,
with *Clear selection* and *Reset*. One metric is chosen at a time, and its grouping where the
catalogue lists more than one; a metric this build cannot compute stays in the list, disabled with
its reason. Its answer is a list of bars, a listbox the arrows walk and Enter selects, with its
status as a chip, its coverage, what it counts out of, the algorithm and the evidence revision.
The view asks for 200 buckets, the most a page holds. When there are more, the caption says only the
first are shown, a line below says that a bar not shown may be longer, and *Show more* reads the next
page. `spatial_distribution` is never shown in part: every page is read, then drawn as the picture cut
into 20 by 20 cells (`SpatialGrid.tsx`), the empty ones included, shaded by their labels with a legend,
and walked by the arrows in both directions.
An answer with a `histogram` is drawn as one instead (`ScoreHistogram.tsx`): a column per bin in
numeric order, each holding its lower edge but not its upper one and the last holding both, the
bin edges on the axis at a precision that keeps neighbouring edges distinct, and a dashed line where a `provenance.thresholds` value on
that score's own axis falls (*Blurry below 25*, *Outlier above 1.5*), with a legend saying so in
words; the columns are the same listbox, and a line under them reads out the value and assets of the
focused column, or of the selected one. `split_leakage` by `split_pair` is a fold-by-fold table
(`SplitPairMatrix.tsx`), one for identical bytes and one for near-duplicate vectors when a model
compared them, each counted pair a cell that selects its bucket and an unlisted pair a 0, over the folds the
release's split recipe holds; keys that
do not name two folds stay a list of pairs. *About this score* (`ScoreAbout.tsx`) folds the measure's
definition, which is the view's own words because the wire carries none, beside the thresholds,
algorithm version and model the provenance names. Missing and stale evidence is said beside the
chart as well as in the coverage, and the curation measures say that a score, a signal or a shared
group is for a person to review, never a verdict: a rare image may be the case the dataset needs.
The browser asks `split_leakage` without an `embedding_model`, so it shows the exact-hash table
only and says that a zero there is not a claim that the folds hold no similar images. A selected bar fills the gallery beside it with the occurrences its selection token resolves to, and
with no bar selected the gallery holds everything the answer counted. A tile names its occurrence's
source and frame, and sources of one name are numbered in registration order (*drive.webm (2), frame
12*). The gallery's head counts the assets and, when it differs, how often they were seen: *58 assets,
seen 146 times*. An occurrence picked in the
gallery marks the bars whose tokens hold its asset, read from the server, never derived. Each such
lookup reads the whole scope, so the view asks about 50 bars at a time, those with the most assets
first, and *Check 50 more* continues; until every bar is loaded and checked it says *in at least 2
bars*, *not in the bars checked* or *not in the bars shown*, never a bare count. An answer
the server cannot give says why in a sentence (*Labels per split cannot be measured here*), a stale
one offers *Measure again*, and a selection the dataset has moved past says so in words and measures
again. Analytics only read, but for two actions. The working copy's *Remove from dataset* acts on the
picked asset, through the wall's own dialog and service. *Correct selection*, in the gallery's head,
sends everything the gallery shows to [correction](batches.md#correcting-an-analytics-selection), from
the working copy or a release.

Its dialog suggests a name and shows the server's plan for it: each batch to create with its final
name, the batch it corrects and its assets, and what is left out by reason. Typing asks once the name
is still; until its plan arrives the earlier one is dimmed and cannot be confirmed. The dialog keeps
the selection it was opened for. Afterwards it lists what was created and left out, with a link to
each batch. The action is disabled, with its reason, while an answer is being measured, when the
answer has no selection, and on the embedding map, whose report has no selection token.

### Comparing in the browser

*Compare*, in the view's band, asks [`POST /analytics/compare`](#comparing-two-sides) in place of the
open version's own query (`ComparePane.tsx`). With a bar selected it compares that bar's assets with
the whole version they are in; otherwise it compares the open version with the release before it, or
with any other version when there is none. With neither, the tool says so and does nothing.

- **Sides.** *Baseline* and *Proposed* each choose the working copy, a release, or a bar kept from the
  open version; the same side cannot be chosen twice. A bar is kept by comparing it, so two bars
  compare once each has been. Opening another version ends the comparison and drops the kept bars.
  The measure, its grouping and the filters apply to both sides.
- **The answer.** Each side's status, coverage, denominators and algorithm stand side by side, then the
  assets on both sides or on one, then a table with a row per delta. The view computes none of it. A
  value a side does not have, and a change the server withheld, are a dash and never a zero.
- **Sides that do not compare.** The view says that no change is given and lists every incompatibility
  with both sides' values; a `field` it has no words for is spelled out. The values are still shown.
- **Behind a value.** A value or an overlap count selects its token's assets in the gallery. While
  comparing, nothing can be removed from the dataset, sent to correction or saved as a view, and the
  embedding map is not offered.
- **A selection the dataset moved past.** The kept bar's token is stale for good, so the view offers to
  choose another side or to drop the kept bars and compare whole versions.

### The embedding map

*Embedding map* in the *Measure* list is a view, not a metric: no analytics query is asked for while
it is open. It draws `GET /datasets/{id}/projection` with the server's defaults
([embedding projection](quality.md#embedding-projection)), one mark per stored vector, each standing
for a whole image or for one confirmed label (`EmbeddingMap.tsx`, `EmbeddingScatter.tsx`).

- **One selection.** Selected points fill the same gallery, each occurrence once, from the
  `asset_id` and `occurrence_id` the report gives them; with none selected it holds everything on the
  map. A whole image's vector names no occurrence, so those are counted as assets. An asset the map holds at
  several occurrences has the source and frame of each on its tiles. A tile picked in
  the gallery marks every point of its asset. *Clear selection* and *Reset* work as for a bar.
- **Pointer and keyboard.** A click selects a point and a drag selects a box. Shift+click adds or
  removes a point, and Shift+drag adds a box.
  Pressing again where points overlap goes to the next one. The plane is one tab stop: the arrows go
  to the nearest point that way, Home and End to the ends, Page Up and Page Down through every point
  from left to right, Enter or Space selects and Escape clears.
- **Filters only dim, and say so.** The class filter dims the labels of other classes and counts those
  that match, keeping the selection. It does not apply to whole images, and the shape and split
  filters do not apply to the map; the view says so when one is set.
- **What the picture is worth.** The view always says that a distance on it is not a similarity
  score. It states how well neighbourhoods are kept, how much of the vectors' variance is shown, a
  plane that did not converge, a seeded sample (*500 of 1,240*), classes not sure of a place in it,
  and the vectors that are out of date, missing or not comparable.
- **When the dataset moves.** A check that brings another `digest`, `parameters` or `runtime` says
  that the dataset changed and the map was drawn again, and clears the selection. While a check runs,
  or after one failed, the map says it may be out of date; *Check again* asks for one.
- **When there is none.** No stored vectors, too few and vectors that do not differ are three
  explanations, with how vectors are made: the browser does not embed. A release has no map, because
  the projection covers the dataset as it stands.

## Compatibility

`schema_version` is 1. Within 0.x a minor release may add fields, metrics, groupings and scope
kinds, and existing ones keep their meaning. The metric, grouping, scope-kind and status
vocabularies are closed enums in `openapi.json`, so a client generated from an older contract
refuses a value it does not know: regenerate it, or treat those values as open when reading a
response.
