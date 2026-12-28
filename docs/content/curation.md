# Curation views

A curation view saves a curation question so it can be asked again, or so its answer can be
kept. It names one computation VisionSet already has, the scope it reads, and every knob that
computation takes. It belongs to one project and holds immutable, numbered revisions.

A view only reads. Saving, running, freezing or reviewing one never writes a label, an asset's
progress, a batch, a job, a dataset or a release. The decision record is
[A saved view records its evidence and never recomputes](architecture/decisions/a-saved-view-records-its-evidence-and-never-recomputes.md).
To change the labels behind an analytics selection, send its token to correction
([batches.md](batches.md#correcting-an-analytics-selection)); a saved view itself is not accepted there.

## The spec

| Field | Meaning |
| --- | --- |
| `version` | The spec version, `1`. A stored spec keeps meaning what it meant. |
| `kind` | What is computed. See [the kinds](#the-kinds). |
| `scope` | A dataset's trunk or a release, by id, of the view's own project. The CLI and MCP name it as analytics do: `--release TAG` or `tag`, else the trunk. |
| `filters` | `classes`, `geometry_kinds` and `splits`, as an [analytics query](analytics.md) takes them. Only the analytics kinds read them. |
| `sort` | `ranked` keeps the computation's own order; `asset` orders by asset, then occurrence, then key. |
| `thresholds` | By name. The vector kinds take `similarity`. |
| `weights` | The review queue's weight per reason. |
| `seed` | The subset preview's seed. |
| `parameters` | The kind's own parameters. |
| `embedding_model` | The model whose stored vectors are read. Over REST, the CLI and MCP this is the workspace's `curated` model; `subset_preview` and `near_duplicates` read it whether or not it is named. |

A spec read back carries the model it read as an object (`model_id`, `revision`,
`preprocessing_hash`), which no surface accepts as input: to send a read spec again, give
`embedding_model` as `curated` or leave it out. The CLI's `--spec` and MCP's `spec` also take no
`kind` or `scope`, which they name as options.

**A spec is stored normalized.** Every default is written into it, each value is put through the
query model of the computation it feeds, and anything that computation would refuse is refused
with `CURATION_VIEW_SPEC_INVALID` before anything is stored. An unknown parameter, threshold or
weight is refused, never ignored. Reading a view back gives the same spec, byte for byte, and
saving that spec again gives the same `spec_digest`.

## The kinds

| Kind | Scope | Reads vectors | What it holds |
| --- | --- | --- | --- |
| `analytics_selection` | dataset or release | when the metric does | The occurrences behind one bucket of an analytics metric, or behind everything it counted |
| `review_queue` | dataset | no | The analytics review queue, re-ranked by weight |
| `subset_preview` | dataset | yes | The picks of a [diverse subset preview](quality.md) |
| `near_duplicates` | dataset or release | yes | The members of every exact and [near-duplicate](quality.md#near-duplicates) group |
| `split_leakage` | release | when its `evidence` holds `near_duplicate`, or a model is named | Pairs of a release's assets that cross folds |

The `review_queue` kind saves the [analytics review queue](analytics.md#review-queue). It is not
the [review queue of quality reports](quality.md#review-queues), which ranks candidates a caller
supplies and is not offered as a saved view.

Each kind's parameters, with their defaults:

| Kind | Parameters | Thresholds | Weights |
| --- | --- | --- | --- |
| `analytics_selection` | `metric` (required), `group_by`, `bucket` (a bucket key; none for the whole selection), `bins` 20, `mode` `read` | `min_relative_area` 0.001 and `max_aspect_ratio` 10, for [`geometry_anomaly`](analytics.md#object-geometry) | none |
| `review_queue` | none | none | `duplicate`, `low_confidence`, `unreviewed_model`, each 1.0 |
| `subset_preview` | `budget` (required), `method` `kcenter`, `min_per_class`, `max_per_class`, `subject` `asset`, and the region rule `context_margin` 0.1, `min_side` 32, `square` true, `mask_outside` false | none | none |
| `near_duplicates` | `subject` `asset`, `candidates` 10, `limit` 50, and the region rule | `similarity` 0.95 | none |
| `split_leakage` | `candidates` 10, `limit` 50, `evidence` (all of `exact_identity`, `shared_sequence`, `near_duplicate`) | `similarity` 0.95 | none |

A review-queue item's score is its weight times the queue's own signal (2 plus the IoU of a
duplicate, 2 minus the confidence of a low-confidence label, 1 minus the confidence of an
unreviewed model label), rounded to four places. A weight is 0 to 100; 0 drops the reason, and
dropping all three is refused. `near_duplicate` evidence compares stored vectors, so a
`split_leakage` view that asks for it, as the default does, needs an `embedding_model`; without
one, set `evidence` to `exact_identity`, `shared_sequence` or both. The region rule applies to
`subject` `region` only, so an asset view that changes it is refused.

## Revisions, modes and items

- **`query`** is a rerunnable recipe. Creating or revising one stores the spec and no result.
  `run` computes it and stores the ordered result as the next revision.
- **`frozen`** keeps an ordered result. Creating or revising with `mode=frozen`, or `freeze`,
  computes at once. `run` on a view whose newest revision is frozen is refused with
  `CURATION_VIEW_FROZEN`: freezing again is the explicit way to replace it.

A revision is never changed. `revise`, `run` and `freeze` each add one, numbered from 1, and
`show` reads the newest or the one `revision` names. Two writers adding a revision at once leave
one of them refused, never a reverted spec.

An item has a `position`, a stable `key`, the `asset_id`, and where the kind has them the
`occurrence_id`, `annotation_id`, `related_asset_id` (the other asset of a leakage pair), a
`group` (a review reason, a class, `exact:<hash>`, `near:<n>` or a fold pair) and a `score`.
A revision holds at most 10,000 items; a larger result is refused with
`CURATION_VIEW_SPEC_INVALID`, never truncated. So is a near-duplicate or split-leakage report
that lists fewer groups or pairs than it found: raise its `limit` parameter (at most 200) or its
`similarity` threshold. A computation that cannot answer, such as an unavailable analytics
metric, an analytics `bucket` the answer does not hold, or a subset preview with nothing to
choose from, is refused the same way and stores nothing. So is a view whose result
depends on comparing stored vectors when the scope holds no current one of the model, or more
than one comparison takes. The refusal names which; a `near_duplicates` view over the limit
answers the computation's own `EMBEDDING_INVALID`. A `split_leakage` view whose `evidence` holds
`shared_sequence` is also refused when the report's `shared_sequence_status` is
`not_determinable`; leave `shared_sequence` out of `evidence`.

A revision whose result depends on comparing vectors records its `coverage`: `vectors` compared,
`unembedded` assets or regions with no vector to compare, about which the result says nothing,
and `saturated` vectors that filled their `candidates`, so more pairs may exist than it lists.
Read an empty result with it: nothing was found among the vectors compared, and a view that
compared one of seven assets says little. It is null for a revision not computed, for a result
that does not depend on vectors and for one stored before coverage was recorded.

## Evidence and freshness

When a revision is computed it records what it was computed from:

| Component | Recorded value |
| --- | --- |
| `scope` | The scope's evidence revision: a digest of a dataset's members, their labels, review states and frame occurrences, or a release's id. A release whose members have frame occurrences adds a digest of them, so a later clip that shows a member makes it `stale` |
| `algorithm` | A digest of the algorithm and its version, and for a review queue the queue's thresholds. A result that compared vectors, other than a subset preview, stored before unanswered comparisons were refused reads `stale` here: run it again |
| `vectors` | For a kind that reads vectors, the identity of the current stored vectors of the scope |

The evidence is read before and after the computation, and a run whose evidence moved in
between is refused with `STALE_WRITE` rather than stored. What this guarantees is that the
recorded values were current both when the computation started and when it ended; a change made
and fully undone while it ran is the one case it cannot see.

`show` compares each recorded value with the same value read now, **without recomputing the
view**. A component is `fresh` when they are equal, `stale` when they differ, and `missing` when
either side has none: a revision never computed, or a scope that is gone. `freshness` is the
worst of them. A stale frozen view still shows the ids it kept; a stale query view still shows its
last result. Neither is refreshed until someone runs or freezes it.

## Review status

Each item is `pending`, `reviewed` or `skipped`, with the time it was last set. `show` counts
them and filters by one. The status is bookkeeping on the view only: setting it changes no
label, no asset progress, no job and no release. When a view is run or frozen again, an item with
the same `key` takes the status most recently set on that key in any revision of the view,
`pending` included; a status nobody set is not carried.

## Surfaces

| | REST | CLI | MCP |
| --- | --- | --- | --- |
| Create | `POST /projects/{id}/curation-views` | `curation view create` | `create_curation_view` |
| List | `GET /projects/{id}/curation-views` | `curation view list` | `list_curation_views` |
| Show | `GET .../curation-views/{name}` | `curation view show` | `get_curation_view` |
| Revise | `PUT .../curation-views/{name}` | `curation view revise` | `revise_curation_view` |
| Run | `POST .../{name}/run` | `curation view run` | `run_curation_view` |
| Freeze | `POST .../{name}/freeze` | `curation view freeze` | `freeze_curation_view` |
| Review status | `POST .../{name}/item-status` | `curation view status` | `set_curation_item_status` |
| Delete | `DELETE .../curation-views/{name}` | `curation view delete`, asks unless `--yes` | `delete_curation_view`, with `--allow-destructive` |

The SDK is `CurationViewService` (`create`, `list`, `show`, `revise`, `run`, `freeze`,
`set_item_status`, `delete`). The CLI's `--json` and MCP's results are key for key the REST
bodies.

### Examples

Each block below does the same thing: saves a view of every class count, runs it, shows its
freshness and pending items, and marks the first one reviewed. The view is named `every-class`,
and `project_id` and `dataset_id` are the ids of a project whose dataset holds labels.
`tests/docs/test_executable_examples.py` runs all four against a synthetic workspace.

With the SDK, `workspace` is an open `WorkspaceService`.

<!-- runnable-example: curation-sdk -->
```python
from visionset.kernel.domain import (
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    CurationItemStatus,
    CurationViewKind,
    CurationViewSpec,
)
from visionset.kernel.services import CurationViewService

views = CurationViewService(workspace)
spec = CurationViewSpec(
    kind=CurationViewKind.ANALYTICS_SELECTION,
    scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=dataset_id),
    parameters={"metric": "class_counts"},
)
views.create(project_id, "every-class", spec)  # stores the spec, computes nothing
views.run(project_id, "every-class")
shown = views.show(project_id, "every-class", status=CurationItemStatus.PENDING)
print(shown.freshness, [item.key for item in shown.items])
views.set_item_status(project_id, "every-class", shown.items[0].key, CurationItemStatus.REVIEWED)
```

Over REST, `client` is an `httpx.Client` on the server that sends
`Authorization: Bearer <token>`.

<!-- runnable-example: curation-rest -->
```python
views = f"/projects/{project_id}/curation-views"
spec = {
    "kind": "analytics_selection",
    "scope": {"kind": "dataset", "id": str(dataset_id)},
    "parameters": {"metric": "class_counts"},
}
client.post(views, json={"name": "every-class", "spec": spec}).raise_for_status()
client.post(f"{views}/every-class/run").raise_for_status()
shown = client.get(f"{views}/every-class", params={"status": "pending"}).json()
print(shown["freshness"], [item["key"] for item in shown["items"]])
marked = client.post(
    f"{views}/every-class/item-status",
    json={"key": shown["items"][0]["key"], "status": "reviewed"},
)
marked.raise_for_status()
```

From a terminal, with `VISIONSET_WORKSPACE` naming the workspace, `$PROJECT` the project's name
or id, and a file `spec.json` holding `{"parameters": {"metric": "class_counts"}}`. `$ITEM_KEY`
is one of the keys listed in `pending.json`.

<!-- runnable-example: curation-cli -->
```bash
visionset curation view create every-class --project "$PROJECT" \
  --kind analytics_selection --spec spec.json
visionset curation view run every-class --project "$PROJECT"
visionset curation view show every-class --project "$PROJECT" --status pending --json > pending.json
visionset curation view status every-class "$ITEM_KEY" reviewed --project "$PROJECT"
```

From an MCP client, `session` is a connected client session of the `mcp` Python SDK.

<!-- runnable-example: curation-mcp -->
```python
view = {"project": str(project_id), "name": "every-class"}
spec = {"parameters": {"metric": "class_counts"}}
await session.call_tool(
    "create_curation_view", {**view, "kind": "analytics_selection", "spec": spec}
)
await session.call_tool("run_curation_view", view)
pending = {**view, "status": "pending"}
shown = (await session.call_tool("get_curation_view", pending)).structured_content
print(shown["freshness"], [item["key"] for item in shown["items"]])
marked = await session.call_tool(
    "set_curation_item_status",
    {**view, "key": shown["items"][0]["key"], "status": "reviewed"},
)
assert "error" not in marked.structured_content  # a refusal is {"error": {...}}, never isError
```

### In the browser

The Dataset section's [Analytics view](analytics.md#the-browser-view) saves and opens views.
Creating a view of another kind, revising one and reading an earlier revision are not in the
browser.

- **Save view** keeps the measure, grouping, filters and selected bar for the open version, as an
  `analytics_selection` in `query` mode. A stored `bucket` is a key without its facet, so a bar
  whose key another bar shares, or may share because the answer is not read whole, is not saved on
  its own: the person can save everything counted instead. The embedding map is not a measure and
  cannot be saved.
- **Saved views** lists every view of the project. One opened there says what it measures, the
  version it was saved for, whether its evidence is current part by part, its coverage and its
  items. Reading it computes nothing; *Run* and *Freeze* do.
- **Open in Analytics** goes to the version the view was saved for and restores the same question.
  It is withheld, with the reason, for a view Analytics cannot show exactly: another kind, several
  values of one filter, other `bins`, `mode` or model use, a split filter on a release without a
  split, or a version that is gone. A saved bar the answer no longer holds is said, and everything
  counted is shown.
- **Each item** is marked pending, reviewed or skipped on the revision shown.

Deleting a view removes it, its revisions and their review statuses, and nothing a view names.
Deleting the project deletes its views.

## Refusals

| Code | When |
| --- | --- |
| 404 `PROJECT_NOT_FOUND` | The project does not exist |
| 404 `CURATION_VIEW_NOT_FOUND` | No view of that name in this project, or no revision of that number. Another project's view reads the same way |
| 404 `CURATION_ITEM_NOT_FOUND` | No item with that key in the revision |
| 404 `DATASET_NOT_FOUND`, `RELEASE_NOT_FOUND` | The scope is not a dataset or release of this project |
| 409 `CURATION_VIEW_NAME_TAKEN` | The project already has a view of that name |
| 409 `CURATION_VIEW_FROZEN` | `run` on a view whose newest revision is frozen |
| 409 `STALE_WRITE` | Another writer added a revision after this one read the view, or the evidence changed while the view was computed; read it again and retry |
| 422 `CURATION_VIEW_SPEC_INVALID` | A spec its kind refuses, a result over 10,000 items, or a computation that cannot answer now |
| 422 `INVALID_NAME` | A name that is not a slug |

A computation's own refusal reaches the caller unchanged, for example `INVALID_SUBSET_PARAMETERS`
for a budget above the comparable vectors.

## Evaluating a view

The protocol the kernel tests follow, on synthetic images with hand-placed vectors and labels:

1. **Round trip.** Save a spec, read it back, save the read spec under another name: the
   canonical bytes and `spec_digest` are equal.
2. **Each kind matches its computation.** A run's ordered items are the ones the wrapped
   computation returns for the same inputs.
3. **Reproducibility.** Running unchanged evidence twice, and freezing it, gives equal
   `result_digest`, equal evidence and equal ordered keys.
4. **Staleness.** Adding or removing a label makes `scope` stale; storing a new vector makes
   `vectors` stale; changing the review queue's thresholds makes `algorithm` stale; a revised
   spec reads `missing` until it is run. None of these recompute the view.
5. **No write-through.** Setting every item's status leaves labels, job progress, batches, the
   dataset and every release unchanged, and a release's manifest bytes and verification intact.
6. **Isolation.** Another project's view is not found, and a spec naming another project's
   dataset or release is refused.
