# An analytics result names its evidence, and a read never writes

Status: **accepted** ([#2079](https://github.com/Robomous/VisionSet/issues/2079)). In force in
`kernel/domain/analytics.py`, `AnalyticsService` and the [analytics](../../analytics.md) on REST,
the CLI and MCP. [How analytics are arranged](../backend/analytics.md) shows the data flow, the
owners and example answers.

An **analytics result** is a number about a population of a dataset. It is only worth acting on
while the population it counted is still the one in front of the reader, so every result carries
what it was computed from, and nothing about asking for it changes that population.

## The rule

- **A read never writes.** A query, a drill-down, a comparison and a preview store nothing durable:
  no row, no blob, no file, no job. `mode=compute` permits an expensive read; it does not permit a
  write. Work whose result is kept starts from an operation a person asked for by name, or from one
  [that operation is documented to start](a-stored-analytics-answer-is-disposable.md#what-counts-as-asking).
  A bounded
  memo in the process's memory, keyed by the full identity of the evidence, is allowed: it ends
  with the process and changes no answer.
- **Evidence is identified by content, never by a counter or a clock.** A dataset's evidence
  revision is a digest of the members and labels read. A release's is its own id, because its
  members and labels never change. `computed_at` says when, and is never compared.
- **What a result read beyond its scope joins its identity.** Vectors, measured pixels,
  thresholds and algorithm versions are not covered by the scope's revision, so a metric that reads
  one binds it into the tokens and cursors it hands out. Some metrics
  [do not bind everything yet](../backend/analytics.md#what-the-identity-does-not-cover). Whoever
  next changes the algorithm, thresholds or measurement of one of them adds what is missing in the
  same change.
- **Moved evidence is refused, never followed.** A token or cursor minted at another revision is
  `ANALYTICS_SELECTION_STALE`. It is not resolved against current data, and an old answer is
  never returned as `available`.
- **Unavailable is not zero.** A zero was measured. What could not be measured is `unavailable`
  with a reason, counted in `coverage.missing` or `coverage.stale`, or named in `reason`, and
  `coverage.measured` never includes it. No surface turns one into the other.
- **One population, one scope kind.** A live dataset and a release are two kinds. A population
  that is neither, such as an ingest, a proposed split or an export, is never reported under
  either's name or revision. Those have [scope kinds of their own](../backend/analytics.md#preview-scopes).
- **Records and evidence are never evicted.** Release manifests and saved view revisions are
  records, and stored vectors are evidence that only a model run can produce again. A metric's
  answer kept only to answer sooner is neither: it can be deleted at any time,
  it rebuilds to the same answer, and no record depends on it. Where one is kept is
  [decided separately](a-stored-analytics-answer-is-disposable.md).
- **The kernel owns the contract.** The models in `visionset.kernel.domain` define a result.
  `visionset.server` and `visionset.wire` spell the same keys, and `openapi.json` is generated.
  Within one `schema_version` a payload may gain fields, and the metric, grouping, scope-kind and
  status vocabularies may gain values. Removing or renaming either, or changing what one means,
  raises it.

## Why not a revision counter

A counter needs every writer to remember to raise it. The writers of a dataset are many: labeling,
review, imports, promotion, corrections and clip imports that only add occurrences. One that forgot
would leave an old selection resolving against new data, and nothing would show it. A digest of
what was read cannot be forgotten. It costs a read of the whole scope, which is the price
[measured today](../../performance.md#analytics), and it is the cost to reduce without giving up
the identity.

### What may skip the read

The database itself can say that nothing was committed since an earlier moment, whoever would have
done it. SQLite keeps that number (`PRAGMA data_version`), so no writer has to remember anything.
While it has not moved, a digest already checked still holds, and the pages of one selection share
the members the first page resolved ([#2062](https://github.com/Robomous/VisionSet/issues/2062)). So
do the pages of one split preview.

- It only ever says "unchanged". Once it moves, the evidence is read and compared as before, even
  if the commit had nothing to do with the dataset.
- It is not evidence and it names nothing. It means something only inside one open workspace, so it
  never goes into a revision, a token, a cursor, a stored answer or a response.
- It covers the database only. A result that depends on something outside it, such as the pixels of
  an image file, is not reused this way.

### Finding a digest already computed

`data_version` ends with the process, so a command or a restarted server learns nothing from it.
Each dataset therefore also has a durable **mark** in `visionset.db`
([#2327](https://github.com/Robomous/VisionSet/issues/2327)): a number and a random value that
change together. It is used for one thing, to find a digest that was already computed for the
dataset as it is now. The digest stays the identity: the mark never appears in a result, a token, a
cursor or the key of an answer.

This is not the revision counter rejected above, for three reasons:

- **No writer has to remember it.** SQLite triggers change it in the same transaction as the write,
  whichever part of VisionSet made the write. Cascades and bulk writes are covered in the same way,
  and a write that is rolled back takes its change back with it.
- **A forgotten table fails a test.** The test asks SQLite which tables an evidence read touches and
  changes every column of each one. If the digest moves and the mark does not, it fails.
- **A mark is never used twice.** A plain number would return to an earlier value when a backup is
  restored and written to again, and would then find the digest of other data in a `derived/` folder
  that was left there. The random value prevents that.

The mark can move when the digest does not, for example when a label is changed and changed back.
That costs one read of the evidence and is never wrong. Work on images that are not in the dataset
does not move it.

It has one limit. A person who edits `visionset.db` with another tool can change the evidence without
moving the mark: `REPLACE` removes a row without running its delete trigger, and with foreign keys
off a delete does not cascade. Such an edit is not supported. After one, delete the `derived/`
folder, which is always safe. VisionSet keeps foreign keys on and never uses `REPLACE`.

What it adds to a write is in
[Performance](../../performance.md#what-the-mark-adds-to-a-write).

## Why not store an answer on read

A read that stores its answer makes looking at a dataset change the workspace: a report could fail
on a full disk or a locked database, and two readers could race to store different answers. It also
hides cost, because the first person to look pays for everyone. An explicit operation can be bounded,
shown, cancelled and refused.

## Why there are two kinds of near-duplicate group

Analytics **count** connected groups, and the near-duplicate report **lists**
[anchored cliques](a-near-duplicate-group-is-an-anchored-clique.md). Both use an inclusive cosine
threshold, and they answer different questions, so their numbers can differ over the same vectors.
Neither replaces the other, and neither is presented under the other's name.
