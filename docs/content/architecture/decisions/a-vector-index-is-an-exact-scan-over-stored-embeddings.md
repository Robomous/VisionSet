# A vector index is an exact cosine scan over stored embeddings

Status: **accepted** ([#1770](https://github.com/Robomous/VisionSet/issues/1770), part of
[#1723](https://github.com/Robomous/VisionSet/issues/1723)). The kernel half is in force: the
domain (`vector_index.py`), the `VectorIndex` port, the in-memory adapter and
`VectorIndexService`. Its one served operation is
[similarity search](../../quality.md#similarity-search)
([#1771](https://github.com/Robomous/VisionSet/issues/1771)): `VectorIndexService.search` over
REST, the CLI and MCP, which builds an index for each call and ranks by this rule.

Finding the stored vectors nearest to a vector is answered by scoring every one of them. No
approximate nearest-neighbour (ANN) index is shipped, and none is a dependency.

## The rule

- **The index is derived.** It is built from the descriptors and blobs
  [dataset embeddings](dataset-embeddings-are-server-side-vectors-keyed-by-content.md) stored, and
  it stores nothing: no table, no migration, no file. Building, rebuilding or querying one writes,
  changes and deletes nothing.
- **It holds current vectors only.** One index holds the vectors of one model and one subject kind
  (whole assets, or regions under one extraction rule) whose key is the one their asset or
  annotation would get now. A stale vector stays stored and is never indexed; a deleted asset's
  vectors went with it. A query judges currency again, so an entry that went stale after the build
  is never returned, and is counted in `stale`.
- **The score is exact and reproducible.** The cosine of the stored `float32` values, in double
  precision: the dot product and each squared norm are `math.fsum` over products that are exact in
  a double, so each is the exact sum correctly rounded and no summation order or entry order can
  change a score. It is clamped to `[-1, 1]`, and identical values score exactly 1. The values are
  kept as stored, in an `array` of `float32`, four bytes a value, rather than as normalised doubles.
- **Ties are broken by subject.** Score descending, then asset id, annotation id and occurrence id
  ascending (an absent id first), then the key. Arrival order never decides.
- **The identity is versioned.** An index's identity is the SHA-256 of its spec (model id,
  revision, preprocessing hash, subject kind, extraction rule, metric `cosine`,
  `VECTOR_INDEX_VERSION` 1, parameters and seed) and of every entry it holds, as its key, asset id, annotation id, occurrence id and blob hash.
  The asset is in it because an asset key depends on content and model only: an asset deleted
  and its bytes ingested again is the same key under a new asset id, and another index. Exact
  search reads no parameters and draws nothing from the seed (both are empty and 0); they are in
  the identity so an index built any other way can never share one.
- **A rebuild is a diff.** `rebuild` drops every entry no current vector matches in key, asset,
  annotation, occurrence and blob, reads only the blobs of the current vectors it does not hold
  so, and its result has the identity and the answers of a fresh build. A query judges an entry
  current by the same five.
- **Refusals are `EMBEDDING_INVALID`.** Vectors of two models or two dimensions in one index, a key
  given twice, an all-zero vector, a query of another model or dimension, a zero query and `k`
  below one. An empty index is not an error: it answers no hits.
- **Filtering is the caller's.** A query takes an optional set of member assets (a dataset's, a
  class's, a split's), so a later surface narrows without a second index.

## The zero vector

The analytics `diversity` and `split_leakage` metrics count an all-zero vector as *missing* and
go on. An index refuses it instead: a cosine with a zero vector is undefined, and an index that
silently held fewer vectors than are current would answer as if one were not stored. The two
readers serve different questions, a count over a scope and a ranking, and the difference is
deliberate.

## Why not an approximate index

An ANN index (HNSW, IVF, LSH) trades recall for query time, and needs a library, parameters, a
seed and usually a file that must be kept in step with the store. None is a VisionSet dependency,
and none was importable in the development environment, so none was measured: the evaluation is
the exact numbers below and this reasoning, not a recall comparison. At the sizes measured an
exact scan answers in seconds at worst, its answer is the oracle any ANN would be judged against,
and it has no recall to lose. Adopting an ANN is a later decision, to be made against these
numbers and with recall@k measured against this exact scan.

## Measured

`scripts/bench_vector_index.py` on one machine (recorded with the host in
[performance](../../performance.md#vector-index)), 768 dimensions, `k` 10, 20 queries. The
in-memory rows time `InMemoryVectorIndex` itself; *Load* reads every vector through the checked
blob read from one local file, not one blob file per vector, and reads no workspace:

| Vectors | Load s | Build s | Query p50 ms | Query p95 ms | Peak RSS MiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.053 | 0.002 | 21.5 | 22.1 | 104.9 |
| 10,000 | 0.538 | 0.023 | 220.2 | 253.2 | 138.9 |
| 100,000 | 5.303 | 0.265 | 2,379.1 | 2,438.1 | 516.2 |

Through `VectorIndexService` over a real workspace of that many assets (descriptor reads, one blob
file per vector, and on every query the read of the project's current keys):

| Vectors | Service build s | Service query p50 ms | Service query p95 ms | Peak RSS MiB |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.096 | 51.3 | 52.0 | 112.4 |
| 10,000 | 0.968 | 557.4 | 588.9 | 211.0 |

Load and query time grow linearly, about 24 microseconds per vector per in-memory query. Build
grew about elevenfold for each tenfold step, since it sorts the entries and hashes one line per
entry. Peak RSS is dominated by the interpreter and imports (about 100 MiB) up to 10,000 vectors
and grows by about 4 KiB per vector of 768 values above that. A service query took about 2.4
to 2.5 times an in-memory one at both sizes measured, the difference being the currency read. Nothing is
written to disk. A region index adds an annotation read per asset holding a vector of the model
and an observation read per 2D annotation, to its build and to every query; that was not measured.

## Limitations

- **It scales linearly.** Every query scores every entry, and every build reads every blob. At
  100,000 vectors of 768 values an in-memory query took about 2.4 s on the machine measured, and
  a service query adds the currency read on top, so an interactive surface over a large project
  needs a narrower scope or a later ANN decision.
- **Loading dominates an in-memory build, not a query.** Measured in memory, a full build costs
  about as much as two or three queries. That ratio is for the in-memory index only: a service
  build also reads descriptors and one blob file per vector, and a service query also reads the
  project's current keys. An incremental rebuild reads only the new blobs.
- **It lives in memory.** About four bytes a value plus per-entry overhead; nothing persists, so a
  new process builds again.
- **Reading the store.** A build, a rebuild and every service query read the project's assets and
  one descriptor batch per 500 assets; for a region index, one annotation read per asset holding a
  vector of the model and one observation read per 2D annotation of it. A build reads one checked
  blob per vector, a rebuild only the new ones.

## What it rules out

An index written to the workspace or kept as a cache beside it; an ANN library added to the kernel;
a score that depends on the order vectors were stored or summed; a stale vector, or a vector of
another model, returned by a query; an index that drops a zero vector silently.
