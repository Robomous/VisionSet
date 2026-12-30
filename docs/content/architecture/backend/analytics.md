# Analytics

`AnalyticsService` in [`src/visionset/kernel/services/`](../../../../src/visionset/kernel/services/)
answers one metric over one scope. This page shows how an answer is put together, who owns each
piece of it, and what identifies it. What each metric means is in
[dataset analytics](../../analytics.md), and the rules that hold across all of it are in
[the decision](../decisions/an-analytics-result-names-its-evidence-and-a-read-never-writes.md).
[Analytics workflows](../../analytics-workflows.md) shows it in use, with examples that run offline.

## Data flow

```mermaid
flowchart LR
    subgraph Asked["Operations a person asks for"]
        Embed["EmbeddingService"]
        Publish["ReleaseService.publish"]
        Save["CurationViewService\nrun · freeze"]
        Export["ReleaseService.export"]
        Promote["DatasetService.promote"]
        Refresh["AnalyticsRefreshService\ncommand, tool or job"]
        Measure["ImageMeasurementService\nmeasure"]
        Compare["VectorComparisonService\ncompare"]
    end

    subgraph Stored["Workspace"]
        Trunk[("dataset members\nand labels")]
        Vectors[("embedding vectors")]
        Manifests[("release manifests")]
        Views[("saved view revisions")]
        Pixels[("image files")]
        Answers[("derived/results.sqlite\nanswers, measurements and\nnear pairs, disposable")]
    end

    subgraph Read["Reads - nothing is stored"]
        Evidence["ScopeEvidence\nmembers + revision"]
        Service["AnalyticsService"]
        Mark["dataset mark\nfinds a known digest"]
        Kept["SelectionCache\nmembers of recent selections\nin memory"]
        Signals["QualityService\nimage signals"]
    end

    Surfaces["REST · CLI · MCP · your program"]
    Report["visionset-export-report.json"]

    Embed --> Vectors
    Publish --> Manifests
    Save --> Views
    Promote --> Trunk
    Promote -.->|"server: queues a job"| Refresh
    Trunk --> Refresh
    Refresh --> Answers
    Pixels --> Measure
    Measure --> Answers
    Vectors --> Compare
    Compare --> Answers
    Trunk --> Publish
    Manifests --> Export
    Export --> Report

    Trunk --> Mark
    Mark --> Answers
    Answers -->|"kept"| Service
    Trunk -->|"not kept"| Evidence
    Manifests --> Evidence
    Evidence --> Service
    Vectors --> Service
    Pixels --> Signals
    Answers -->|"measured"| Signals
    Signals --> Service
    Service <--> Kept
    Service --> Surfaces
    Service --> Save
```

Reads and writes meet only in the workspace. Nothing a query computes is kept for the next one,
except that the pages of one selection [share what the first one resolved](#paging-a-selection), and
so do the pages of [one split preview](#paging-a-split-preview). A
[store for answers](#keeping-an-answer) holds what an explicit operation published:
[the answers of some metrics](#stored-answers), [image measurements](#image-measurements) and
[vector comparisons](#vector-comparisons).

The services reach the workspace through ports, so the same calculation runs over any adapter:

| Port | Adapter | What analytics read through it |
| --- | --- | --- |
| `MetadataStore` | `SqliteMetadataStore` | members, labels, review state, occurrences, vector descriptors |
| `BlobStore` | `FilesystemBlobStore` | release manifests, stored vectors, image files |
| `ImageSignalMeter` | `PillowImageSignalMeter` | sharpness, brightness, contrast and clipping of one image |
| `DerivedResultStore` | `SqliteDerivedResultStore` | the kept answers of a dataset, the kept measurements of an image, and which pairs of a scope's vectors are near-duplicates, once somebody compared them |
| `VectorBlockComparer` | `NumpyBlockComparer`, or `ExactBlockComparer` without numpy | nothing in a query; it judges two blocks of vectors during a comparison |

Nothing announces that an answer went out of date. The revision is worked out again on the next
call and compared:

```mermaid
sequenceDiagram
    participant C as caller
    participant A as AnalyticsService
    participant S as ScopeEvidence
    C->>A: query
    A->>S: read the scope
    S-->>A: members, revision R1
    A-->>C: answer, token bound to R1
    Note over S: somebody edits a label
    C->>A: resolve the token
    A->>S: read the scope again
    S-->>A: members, revision R2
    A-->>C: ANALYTICS_SELECTION_STALE
```

## Who computes, keeps and invalidates what

| Evidence or result | Computed by | Kept in | What makes it out of date | Read by |
| --- | --- | --- | --- | --- |
| Members and labels of a scope, with their revision | `ScopeEvidence`, on every call but a later page of a selection | nowhere | any change to what it digests | analytics, saved views |
| Dataset mark | triggers, in the transaction of each write | a row in `visionset.db` | never: it moves with the write | `AnalyticsService`, to find a digest already computed |
| Stored metric answer | `AnalyticsRefreshService.refresh`, when asked or after a promotion on the server | `derived/results.sqlite`, disposable | never: moved evidence gives another key. It is evicted when the budget is full | analytics |
| Any other metric answer | `AnalyticsService`, on every call | nowhere | its tokens and cursors are refused once the scope, vectors or parameters they bind move | every surface |
| Members of a selection | `AnalyticsService.resolve_selection` | `SelectionCache`, in the memory of one open workspace | any commit to the workspace, whoever makes it | later pages of the same token |
| Image measurement | `ImageMeasurementService.measure`, when asked | `derived/results.sqlite`, disposable | never: another content, decoder or rule gives another key. It is evicted when the budget is full | analytics, quality |
| Image signals | `QualityService`, on every call, from kept measurements and a decode of the rest | nowhere | the images measured, or their values, change | analytics, quality |
| Vector comparison | `VectorComparisonService.compare`, when asked | `derived/results.sqlite`, disposable | never: another set of vectors, model or rule gives another key. It is evicted when the budget is full | analytics, saved views |
| Embedding vectors | `EmbeddingService`, when asked | a row and a content-addressed file | the content or the model revision changes; the old vector stays and is judged stale | analytics, quality, saved views |
| Saved view revision | `CurationViewService`, when asked | SQLite, as a record | never replaced; a read reports `fresh`, `stale` or `missing` | curation views |
| Release manifest | `ReleaseService.publish` | a content-addressed file, as a record | never | analytics, exports |
| Preview scope | `PreviewScopeService`, on every call but a later page of a split | nowhere | its tokens are refused once what it read, or was judged by, moves | the SDK; for a split, also REST, the CLI and MCP |
| Members of a split preview | `PreviewScopeService.members`, `split_members` | `SplitPreviewCache`, in the memory of one open workspace | any commit to the workspace, whoever makes it | later pages of the same token in the same project |
| Split preview | `ReleaseService.preview_split`, on every call | nowhere | it is provisional; its token is refused once the evidence moves. It stores nothing and reads one snapshot of the database, so other clients keep writing | REST, the CLI, MCP and SDK |
| Export report | `ReleaseService.export` | the export directory | never; it describes files already written | whoever holds the export |

## Paging a selection

A dataset's evidence is read in blocks of 500 assets: the assets, their labels, the records of the
models that made them, and their occurrences. The number of statements grows with the blocks, not
with the assets, and all of them see one snapshot of the database.

The first page of a selection resolves it completely. `SelectionCache` on the open workspace keeps
the members, and later pages are cut from them:

```mermaid
sequenceDiagram
    participant C as caller
    participant A as AnalyticsService
    participant K as SelectionCache
    participant D as visionset.db
    C->>A: page 1 of a token
    A->>D: change marker
    D-->>A: M1
    A->>D: read the scope in blocks, check the revision
    A->>K: keep the members at M1
    A-->>C: page 1
    C->>A: page 2
    A->>D: change marker
    D-->>A: M1
    A->>K: members at M1
    A-->>C: page 2, nothing read again
    Note over D: any commit, by any process
    C->>A: page 3
    A->>D: change marker
    D-->>A: M2
    A->>D: read the scope again, check the revision
    A-->>C: page 3, or ANALYTICS_SELECTION_STALE
```

- **The key** is the token and the algorithm digest of every token nested in it. The token already
  names the scope, revision, metric, grouping, bucket, filters, bins, model, vectors and the
  selection it sits within.
- **The marker** is SQLite's own [change number](../decisions/an-analytics-result-names-its-evidence-and-a-read-never-writes.md#what-may-skip-the-read),
  taken before the evidence is read. A commit that lands during the read makes the entry useless
  rather than wrong.
- **The bound** is 32 selections and an estimated 64 MiB, least recently used out first. A
  selection of more than about 65,000 occurrences is served and not kept, so each of its pages
  resolves it again.
- **A selection that decodes images is never kept**: image quality bins, the signal buckets of
  `quality_issue_counts`, and anything narrowed by one. Each of its pages decodes the images without a
  [kept measurement](#image-measurements) again.
- **Saving a view and sending to correction do not use it.** They write, so they resolve the token
  from the evidence.
- **A kept answer can outlive damage outside the database.** If a release manifest or a stored
  vector file is lost, later pages of a selection already resolved still answer, correctly, until
  the next commit. Resolving it anew would be refused.

## What identifies an answer

| Part | Where it is | Covers |
| --- | --- | --- |
| Population | `scope.kind`, `scope.id` | which dataset or release |
| Revision | `scope.evidence_revision` | a dataset's members, content, sizes, labels, review state and occurrences, as a SHA-256; a release's own id |
| Vectors | `+` and a digest after the revision | which stored vectors were current, for a metric that compares them |
| Parameters | `provenance.params_hash` | filters, grouping, bins, the thresholds and version of the quality and vector metrics, and the thresholds of `geometry_anomaly` |
| Algorithm | `provenance.algorithm`, `provenance.version` | which rule produced the number |
| Narrowing | `within`, inside the tokens only | the selection a comparison side was narrowed to; the answer's own fields do not show it |

### What the identity does not cover

Anyone reusing an answer, or adding a metric, has to account for these:

- **A dataset's revision does not cover the project's class list.** No [stored answer](#stored-answers)
  reads it today. It digests the labels that
  exist, so adding a class nobody has used leaves it unchanged. A metric that reports absent classes
  has to add the schema version it read.
- **Some metrics do not bind their algorithm version or thresholds.** That is `class_counts`, the
  composition metrics, the review metrics, the numeric groupings of `geometry_distribution` and the
  exact-hash rule of `split_leakage`. Their answer states the version, but a selection minted before a
  change to one of those rules would resolve under the new one. `review_queue` neither binds nor
  reports the thresholds it judges by.
- **Pixels are bound in one place only.** An `image_quality_distribution` selection carries a digest
  of what it measured. Its cursors do not, and neither do the tokens and cursors of
  `quality_issue_counts`, so an image file that disappears changes what those resolve to.
- **A release's occurrences can grow.** Its members and labels are frozen, but the frame occurrences
  a selection lists are read from the workspace, so importing a clip can add some without moving the
  revision. Saved views add a digest of them.
- **A release's `manifest_hash` is not its analytics revision.** The hash names the stored bytes and
  proves they are intact. Two releases with equal content share it and still have different ids.

## Keeping an answer

`WorkspaceService.derived_results` is a bounded store for answers that can be computed again. The
rules are in [the decision](../decisions/a-stored-analytics-answer-is-disposable.md). In short, a
`DerivedResultKey` holds the parts of the table above, and `publish` stores a payload under it:

| Outcome | Meaning |
| --- | --- |
| `stored` | the payload is there until it is evicted |
| `superseded` | the evidence moved while the answer was computed; nothing was stored |
| `too_large` | over 64 MiB, or over the whole budget |
| `unavailable` | busy, full, refused by the file system, or the workspace is gone |

Whoever publishes a metric's answer must:

- **Put in `revisions` what the evidence revision does not cover.** Everything listed under
  [what the identity does not cover](#what-the-identity-does-not-cover) that the metric reads needs
  a named revision of its own, such as `schema`, `occurrences`, `vectors` or `content`.
- **Raise `algorithm_version` with the algorithm**, and with the shape of the payload.
- **Publish from an operation somebody asked for**, never from a query, and read the evidence again
  in `still_current`.
- **Treat a miss as normal.** Compute the answer, whatever was published before.

### Stored answers

A query over a dataset first asks whether its answer is already known:

```mermaid
sequenceDiagram
    participant C as caller
    participant A as AnalyticsService
    participant D as visionset.db
    participant R as derived/results.sqlite
    C->>A: query, default filters and bins
    A->>D: the dataset and its mark
    A->>R: digest computed at this mark?
    alt digest and answer kept
        R-->>A: digest, then the answer
        A-->>C: answer, no member or label read
    else anything missing
        A->>D: read members and labels in blocks
        A-->>C: the same answer, nothing kept
    end
```

- **Two kinds of entry.** One finds the evidence digest by
  [the dataset's mark](../decisions/an-analytics-result-names-its-evidence-and-a-read-never-writes.md#finding-a-digest-already-computed).
  The other finds an answer by that digest, the parameters, the metric and its version. The mark is
  in the first key only.
- **Both keys name the VisionSet version**, so an upgrade starts with nothing kept.
- **An entry holds the measured table, not the response.** Pages, selection tokens and cursors are
  made when somebody asks, by the code that makes them for a fresh answer, so the two cannot
  differ. Only `computed_at` does: it says when the stored answer was computed.

| Metric over a dataset | Kept | Why |
| --- | --- | --- |
| `class_counts` by class or geometry, `class_distribution`, `geometry_distribution`, `image_dimensions`, `object_count_histogram`, `spatial_distribution`, `review_status_breakdown`, `reviewed_negatives`, `label_verification`, `confidence_distribution`, each in every grouping a dataset answers | yes, with default filters, bins and thresholds | They read members and labels only, and an answer is short |
| `review_queue` | no | Its answer has a row for each label to look at, so it grows with the dataset |
| `quality_issue_counts`, `image_quality_distribution` | no | They also depend on image files and kept measurements, which change without the database |
| `diversity`, `split_leakage`, `embedding_score_distribution` | no | They need a model, and [their pairs](#vector-comparisons) are what costs |
| Anything filtered or with other bins or thresholds, comparisons, selections, releases | no | There is no end to the combinations, and a release's evidence is read another way |

`AnalyticsRefreshService` computes them:

```mermaid
flowchart LR
    Promote["promotion on the server<br/>that added images"] --> Launch
    Person["POST refresh"] --> Launch["launch: one queued job per dataset"]
    Launch --> Run["refresh"]
    CLI["CLI, MCP or SDK"] --> Run
    Run --> Read["read the evidence once,<br/>with its mark"]
    Read --> Compute["compute what is not kept;<br/>progress and cancel between answers"]
    Compute --> Same{"same mark,<br/>run still held?"}
    Same -->|"yes"| Keep["publish all, or none"]
    Same -->|"no"| Superseded["ANALYTICS_REFRESH_SUPERSEDED"]
    Compute -->|"cancelled"| Nothing["nothing kept"]
```

- **Requests merge.** A job that has not started reads the evidence when it does, so another request
  for the same dataset answers with that job. A running job is answered only while the mark is the
  one it was queued at; otherwise a second one is queued behind it. A crash can leave two in the
  queue, and the second then finds everything kept.
- **A promotion never waits for it**, and never fails because of it.
- **The CLI and MCP do not queue one**, and promoting there refreshes nothing. They have an explicit
  command and tool. [The decision](../decisions/a-stored-analytics-answer-is-disposable.md#what-counts-as-asking)
  says why.
- **Correcting labels does not request one.** The old answers stop matching with the first saved
  label, and queries compute until the next refresh.

### Image measurements

`ImageMeasurementService` keeps one entry per distinct image content. The key holds the content hash,
a digest of the decoder's settings and the version of the measurement. Thresholds are not in it: they
are applied when a report is made, so changing one reuses every entry.

```mermaid
flowchart LR
    Launch["launch: one live run per dataset and images"] --> Run["measure"]
    Run --> Pending["contents with no entry"]
    Pending --> Decode["decode one, check its hash"]
    Decode -->|"measured, or bit depth"| Buffer["buffer"]
    Decode -->|"missing, undecodable"| Count["counted, never kept"]
    Buffer -->|"5 s, 512 images, cancel or end"| Check{"same images,<br/>run still held?"}
    Check -->|"yes"| Keep["publish all, or none"]
    Check -->|"no"| Superseded["IMAGE_MEASUREMENT_SUPERSEDED"]
    Keep --> Pending
```

- **A job is bound to a revision**: a digest of the version, the settings and the dataset's image
  contents. The run reads it at the start and again inside every publish.
- **A run that lost its row publishes nothing.** The handler checks that the row is still running
  under its own worker in the same place.
- **Two runs may overlap**, a CLI pass beside a job for example. They write the same bytes under the
  same keys, and each takes the images in an order of its own and looks for the other's entries whenever it saves,
  so they share most of the work.
- **An entry is not proof the file is still there.** Reading an entry also checks that the content
  exists, so lost media is reported and not hidden by an old measurement.

## Preview scopes

An ingest attempt, a batch before promotion, a proposed split and an effective export are not
datasets or releases, so none is an analytics scope. `PreviewScopeService` in
[`preview_scope_service.py`](../../../../src/visionset/kernel/services/preview_scope_service.py)
reads each under its own kind. `open` counts every unit and mints a token; `members` pages the
exact members of one unit. Neither writes anything.

The five units are never interchangeable. A **file entry** is an item an ingest was offered and may
never have become an asset. An **asset** is one content. An **occurrence** is one position of a
sequence, so a repeated frame is one asset with several occurrences. An **annotation** is one label.
A **derived sample** is one image an export hands its format, named by source asset and variant.

| Scope | Units it can count | What its revision covers | Limits |
| --- | --- | --- | --- |
| `ingest` | file entry | the job, its state, counters and failures in order, its batch id and its source | Only entries the attempt could not read are named; the rest are counted in `unlisted`. An entry has no id, so its position in the report tells namesakes apart. Assets, occurrences and annotations are unavailable: this preview does not page them, and the job's batch can hold others. The [ingest profile](#ingest-and-batch-profiles) lists what a completed run read |
| `batch` | asset, occurrence, annotation | the state, the pinned schema version and its classes, members with content and size, their labels, each asset's progress in this batch, occurrences | A draft pins no schema and has no progress. Labels are every label on the assets, whichever batch wrote them. Progress is this batch's alone, and nothing is reconciled with another batch holding the same asset. `pre_labeled` is neither reviewed nor promotable |
| `split` | asset, occurrence, annotation, each with its fold | the manifest a publish would freeze now (members, labels, schema, recipe and seed, grouping sources, consent), `allow_unreviewed`, the assignment version, occurrences | Refused where publishing would be refused. It agrees with a release published under the same recipe from unchanged data |
| `export` | asset, occurrence, annotation, derived sample, with folds when the release has a split | the release and its manifest hash, format, target, class selection, recipe hash, the exporter's class, the geometries and modalities it writes, and its `version` if it has one, the drivers, the VisionSet version, the budget of a recipe, the images and labels that result, occurrences | An export refused whatever the consent answers every unit `unavailable` with the refusal; one that needs consent to a loss is counted as if it were given, and `notes` says so. Occurrences are the project's current ones, as for a release selection, so importing a sequence over the same assets moves them. The images are those handed to the format: a plugin may still leave one out or refuse while writing. Missing or damaged files are not looked for, and the exported bytes have no hash until they are written |

A unit a scope cannot count is unavailable with a reason, never zero.

### From a split recipe to its members

A preview and a publish freeze the same snapshot and cut it with the same assignment, so their
balance is the same. They differ in how a cell is opened again:

```mermaid
flowchart TB
    Recipe["split recipe"] --> Snapshot["manifest snapshot: members, labels, schema, consent"]
    Snapshot --> Assignment["assignment: one fold per asset"]
    Assignment --> Balance["report and balance: labels, assets, prevalence per class and fold"]
    Balance -->|"preview, nothing stored"| Token["token: recipe and evidence revision"]
    Token --> Check{"same revision now?"}
    Check -->|"yes"| Members["members of a fold and class"]
    Check -->|"no"| Stale["ANALYTICS_SELECTION_STALE"]
    Balance -->|"publish"| Release["release: frozen manifest"]
    Release --> Report["split report, from the manifest"]
    Release --> Query["class_counts by split and class"]
    Query --> Occurrences["occurrences of the selection"]
```

`split_members` is the entry the other surfaces use. It checks that the token is a split preview of
the dataset asked about before it reads any member, so no surface has to decode a token. The review
state behind the balance comes from the snapshot's own consent record, not from the batches, so a
preview and its release agree
([limits](../../releases.md#class-balance-per-fold)).

A preview token carries its request and the revision, nothing else. Resolving it reads the scope
again in the project the caller names, so another project's token is refused as not found, and moved
evidence as `ANALYTICS_SELECTION_STALE`. A request too large for a token, such as a very long class
selection, is still previewed, with `token` null and the reason beside it. A preview token is not a
selection: analytics and correction refuse it as `ANALYTICS_SCOPE_UNSUPPORTED`.

An ingest resumed to an identical report keeps its old token valid, because evidence is identified by
its content. Every page of an ingest, batch or export preview reads the whole scope again.

### Paging a split preview

The first page of a split preview builds the manifest and checks its revision against the token's.
`SplitPreviewCache` on the open workspace then keeps the members, and later pages are cut from them
in the same way as [the pages of a selection](#paging-a-selection):

- **The key** is the project, the token, the version of the assignment and the version of the revision
  rule. The project is there because only the full read checks that the dataset belongs to it.
- **The marker** is the same change number, taken before the manifest is built. Any commit makes the
  next page build it again and judge the token.
- **One entry answers every page** of the token: each unit, fold and class.
- **The bound** is 8 previews and an estimated 64 MiB, least recently used out first. That is about
  250,000 assets and annotations together; an occurrence counts as two. A larger preview is served
  and not kept.
- **Only a page fills it.** Opening a preview does not, and a refused token is never kept.
- **It ends with the open workspace.** The server and a program that keeps the workspace open gain
  from it. Each CLI command and each MCP call opens the workspace anew, so each builds the manifest.

## Ingest and batch profiles

[`IngestProfileService`](../../../../src/visionset/kernel/services/ingest_profile_service.py) reads
what one ingest attempt read, and what is known of one batch before it is annotated or promoted.
It is not an analytics scope and keeps nothing. What the counts mean is in
[ingest](../../ingest.md#profiling-an-attempt) and [batches](../../batches.md#profiling-a-batch).

```mermaid
flowchart LR
    Folder["IngestService<br/>a run completes"] --> Inputs[("ingest_input<br/>one row per item read")]
    Video["VideoImportService<br/>commit"] --> Inputs
    Inputs --> Attempt["attempt profile and inputs"]
    Runs[("ingest jobs and<br/>video imports")] --> Attempt
    Inputs --> Batch["batch profile"]
    Runs --> Batch
    Members[("batch members, labels,<br/>progress, occurrences")] --> Batch
    Pixels[("kept image measurements")] --> Batch
    Vectors[("stored vectors and<br/>kept comparisons")] --> Batch
```

The rows are written in the transaction that completes a run or commits an import. A run that did
not finish has none. The batch is read in blocks of assets, so the statements grow with the blocks
and not with the assets.

## Vector comparisons

`diversity` and `split_leakage` need every pair of a scope's vectors.
[`VectorComparisonService`](../../../../src/visionset/kernel/services/vector_comparison_service.py)
compares them once, when asked, and a query groups what was kept:

```mermaid
flowchart TD
    Query["query or drill-down:<br/>diversity, split_leakage + model"] --> Judge["judge the whole scope's vectors:<br/>current, stale, missing"]
    Judge --> Look{"pairs kept for<br/>these vectors?"}
    Look -->|"yes"| Group["group the vectors the filters leave"]
    Look -->|"no"| Few{"500 or fewer<br/>after the filters?"}
    Few -->|"yes"| Now["compare them now, keep nothing"]
    Few -->|"no"| Refuse["diversity: unavailable<br/>split_leakage: identical content only"]

    Ask["compare: REST job, CLI, MCP or SDK"] --> Bound{"10,000 or fewer?"}
    Bound -->|"no"| Invalid["EMBEDDING_INVALID, nothing read"]
    Bound -->|"yes"| Blocks["compare every pair, block by block;<br/>progress and cancel between blocks"]
    Blocks --> Same{"not stopped, same vectors,<br/>run still held?"}
    Same -->|"yes"| Pairs[("near pairs in<br/>derived/results.sqlite")]
    Same -->|"stopped"| Stopped["stopped_early, nothing kept"]
    Same -->|"no"| Superseded["VECTOR_COMPARISON_SUPERSEDED"]
    Pairs --> Look
```

- **Pairs are kept, not groups.** A group is everything reachable through near pairs, so leaving a
  vector out can split one. A filter, a fold or a selection picks some of the vectors, and
  `NearPairs.groups` answers for those what comparing them alone would.
- **The key names the vectors.** It holds the project, the model with its revision, the threshold, the
  rule's version, and a digest of each member's id, embedding key and vector content. A dataset and a
  release with the same vectors find the same entry. One vector more, and nothing is found.
- **The result is exact on both adapters.** `NumpyBlockComparer` multiplies blocks of 512 vectors, and
  gives any pair too close to the threshold for that arithmetic to the kernel's own sum.
  `ExactBlockComparer` uses that sum for every pair. The kernel does not depend on numpy, so the
  adapter lives in `visionset.inference`, and the job, the CLI and MCP pass it in. A service made
  without one uses the slow comparer.
- **An entry is published once, at the end.** A cancelled, failed or killed run leaves nothing. The
  scope's vectors, whether a stop was asked for, and for a job whether its row is still its own, are
  read again just before.
- **The answer does not say where it came from.** Buckets, provenance and revisions are the same
  either way. Tokens too, except where `split_leakage` answered in part.
- **Exact pairs are what an approximate index would be judged by.** None is used. A proposal has to
  show first its recall against these pairs, at each threshold, on stated data.

What it costs is in [Performance](../../performance.md#vector-comparison), and what a caller sees in
[comparing a large scope's vectors](../../analytics.md#comparing-a-large-scopes-vectors).

## Coverage and missing states

| Situation | What the answer says |
| --- | --- |
| Measured, and there are none | `available`, with no bucket or a zero value, and full `coverage` |
| Some items could not be measured | `available`, with the rest in `coverage.missing` or `coverage.stale` |
| Items the metric does not apply to, or too few vectors to score | `available`; `coverage.measured` leaves them out and `reason` says why, except that `quality_issue_counts` shows assets that are not images only as the gap between `total` and `measured` |
| `split_leakage` over too many vectors, with no kept comparison to read | `available` for identical content only; `coverage.measured` is 0, the vectors are in `coverage.missing` and `reason` says so |
| The question cannot be answered here | `unavailable`, with a `reason` |
| The evidence moved since a token or cursor was minted | refused as `ANALYTICS_SELECTION_STALE` |

`status` also declares `stale`, and nothing returns it today, because an answer is always computed
from the evidence it names. `AnalyticsCoverage` is the shared measure of completeness. A saved
view's `CurationCoverage` also counts saturated searches, which only its vector comparisons have.

## Example answers

These come from one small dataset of four images and five labels. Tokens are shortened to `…`,
and the export
report is abridged: it keeps one entry of a list and leaves some keys out.

### A live dataset

The revision is a digest, so it moves with the next edit.

```json
{
  "schema_version": 1,
  "scope": {
    "kind": "dataset",
    "id": "6dc4159c-8528-411e-b122-38e2684fca91",
    "evidence_revision": "412682a6a7e5a2403049ab1d4a7cf746b4dee370f7535dfb02d6cbdfc47f871d",
    "computed_at": "2026-12-26T10:48:09.624970Z"
  },
  "metric": "class_counts",
  "status": "available",
  "reason": null,
  "unit": "annotations",
  "group_by": "class",
  "denominator": { "name": "annotations", "value": 5 },
  "denominators": [],
  "coverage": { "total": 4, "measured": 4, "missing": 0, "stale": 0 },
  "provenance": {
    "algorithm": "class_counts",
    "version": 1,
    "params_hash": "d2cfbade114e7b75289720481adc2988b4c2db50a14715e156703caa5252253d",
    "thresholds": null,
    "embedding_model": null
  },
  "buckets": [
    {
      "key": "lane",
      "value": 1,
      "assets": 1,
      "per_asset": null,
      "selection": { "token": "…", "assets": 1 },
      "facet": null
    }
  ],
  "histogram": null,
  "next_cursor": "…",
  "selection": { "token": "…", "assets": 3 }
}
```

### An immutable release

The same question over a release of that dataset. The revision is the release's id. `params_hash`
is the same, because the question is.

```json
{
  "schema_version": 1,
  "scope": {
    "kind": "release",
    "id": "55517741-43db-47da-8dfd-c9a1d5ff010e",
    "evidence_revision": "55517741-43db-47da-8dfd-c9a1d5ff010e",
    "computed_at": "2026-12-26T10:48:09.664252Z"
  },
  "metric": "class_counts",
  "status": "available",
  "reason": null,
  "unit": "annotations",
  "group_by": "class",
  "denominator": { "name": "annotations", "value": 5 },
  "denominators": [],
  "coverage": { "total": 4, "measured": 4, "missing": 0, "stale": 0 },
  "provenance": {
    "algorithm": "class_counts",
    "version": 1,
    "params_hash": "d2cfbade114e7b75289720481adc2988b4c2db50a14715e156703caa5252253d",
    "thresholds": null,
    "embedding_model": null
  },
  "buckets": [
    {
      "key": "lane",
      "value": 1,
      "assets": 1,
      "per_asset": null,
      "selection": { "token": "…", "assets": 1 },
      "facet": null
    }
  ],
  "histogram": null,
  "next_cursor": "…",
  "selection": { "token": "…", "assets": 3 }
}
```

### An effective export

What a trainer reads is a release after a format, a target, a class selection and a recipe have
narrowed or changed it. No metric runs over that population. Before writing, it is the `export`
[preview scope](#preview-scopes), which counts and lists what would be written. Afterwards, what
describes it is the report the export writes beside its files. `excluded_annotations` counts the
labels the format, the target or a crop drops. Labels a class selection removes are counted only in
`class_selection`, and reduced ones in `degraded_annotations`. Without a recipe `preprocessing` is
null, so the report says what was dropped but not which files were written.

```json
{
  "report_version": 3,
  "release_id": "5e32814d-7e88-4022-bb27-ac70df556914",
  "format": "coco",
  "target": null,
  "compatible": false,
  "format_is_lossy": false,
  "consent_required": true,
  "excluded_annotations": 1,
  "excluded_assets": 1,
  "classes": [
    {
      "label_class": "tag",
      "geometry": "classification_tag",
      "status": "dropped",
      "reason": "coco cannot place a classification_tag and drops it",
      "annotations": 1,
      "assets": 1
    }
  ],
  "preprocessing": {
    "recipe_name": "small",
    "recipe_hash": "7724aa79667d772d8f23fdd43348e47f512bb8edc7c683ca4e11ee239b1f016f",
    "spec": {
      "target": null,
      "steps": [
        { "kind": "resize", "strategy": "stretch", "width": 32, "height": 32, "pad_value": 114 }
      ],
      "variants_per_asset": 0
    },
    "pillow_version": "13.0.0",
    "drivers": [
      {
        "step_kind": "resize",
        "name": "visionset.preprocessing.pillow.PillowResizeDriver",
        "version": "0.3.1"
      }
    ],
    "mapping": [
      {
        "file": "images/train/0a5258e2fd32139bacb0f22c8b2a07da14e3483cb40a4b85a03800ac941db7ba.png",
        "source_content_hash": "0a5258e2fd32139bacb0f22c8b2a07da14e3483cb40a4b85a03800ac941db7ba",
        "exported_sha256": "8e1b9f36f8e2e5bea8af8deaea406fa7d30f667f6eaf2feabe1dee2b5b971e2e",
        "variant": 0
      }
    ]
  }
}
```

The report has no single digest of the export, and it does not record the exporter's version. Two
exports are the same population when their release, format, target, class selection and
`recipe_hash` agree and the same VisionSet build, exporter plugin and drivers wrote both.

## Who owns the shape

`visionset.kernel.domain` defines the query, the result and the tokens. The server's models and
[`wire`](wire.md) are the two spellings of it, held to each other by tests, and `openapi.json` and the
browser's types are generated from the server's. A new metric adds a catalogue entry and a
calculation over `ScopeEvidence`; it adds no reader of the dataset and no second result type.

An answer's `schema_version` covers its own shape. It is separate from a release's annotation
`schema_version`, from an export's `report_version` and from the workspace format.
