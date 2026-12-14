# Dataset analytics

Analytics answer "what is in this dataset, and which items make up that number?" One query
contract serves every metric, over a dataset's trunk as it stands or over a published release.
Every answer says what was measured, over which evidence and by which algorithm, and hands back a
token that resolves to the exact occurrences behind each count.

Analytics only read. A query never writes, never runs a model, and never changes a release.

## Routes

| Route | What it does |
| --- | --- |
| `GET /datasets/{dataset_id}/analytics/metrics` | The metric catalogue: unit, groupings, and whether this build computes each metric |
| `POST /datasets/{dataset_id}/analytics/query` | One metric over the dataset's trunk |
| `POST /releases/{release_id}/analytics/query` | One metric over a release's frozen contents |
| `GET /analytics/selections/{token}/occurrences` | The occurrences behind a selection token, paged with `limit` and `offset` |

A query is a `POST` because its filters are a document. It is still read-only. The SDK is
`AnalyticsService` (`list_metrics`, `query`, `resolve_selection`).

## CLI and MCP

Both are thin clients of `AnalyticsService` and answer the same documents: `--json` and an MCP
result are key for key the REST bodies. A project names its dataset; `--release TAG` (CLI) or
`tag` (MCP) names a release instead.

```text
visionset analytics metrics --project road-signs
visionset analytics query --project road-signs --metric class_counts --group-by geometry_kind
visionset analytics query --project road-signs --release v1 --metric class_counts --split train
visionset analytics occurrences TOKEN --limit 20 --offset 20
```

Without `--json`, `query` prints the status, evidence revision, unit, denominator, coverage and the
buckets, then the selection token for everything counted and the next cursor. An unavailable
metric prints its reason and exits 0. `analytics metrics` also takes `--release`, and
`list_analytics_metrics` a `tag`; REST has no catalogue route for a release.

The MCP tools are `list_analytics_metrics`, `query_analytics` and `list_selection_occurrences`.
A refusal is the usual `{"error": {"code", "message", "retry_with", "hint"}}` result with
`isError` false.

Bounds and refusals are the ones below on every surface. Two kinds of bad value are refused at
different points:

- An unknown `metric`, `mode`, geometry kind or split is refused before the call: by Click at
  exit 2 (`USAGE_ERROR` under `--json`), and by the MCP argument schema (`isError` true). REST
  answers 422 `VALIDATION_ERROR`.
- Everything else is judged by the SDK: `bins`, `limit`, `offset`, the class filter, an unknown
  `group_by` (`class`, `geometry_kind` or `split`), and tokens and cursors. Its refusal is
  `VALIDATION_ERROR` or an analytics code, at CLI exit 1 or in the MCP error result.

## A query

| Field | Meaning | Limits |
| --- | --- | --- |
| `metric` | A catalogue name, for example `class_counts` | |
| `filters` | `classes`, `geometry_kinds`, `splits`; an empty list does not filter | At most 16 classes of 1 to 255 characters |
| `group_by` | One of `class`, `geometry_kind`, `split` | At most one; the metric's first grouping when omitted |
| `bins` | Histogram bins, for metrics that have a histogram | 2 to 64, default 20 |
| `limit` | Buckets per page | 1 to 200, default 50 |
| `cursor` | The previous page's `next_cursor` | |
| `mode` | `read` uses stored evidence only; `compute` may derive from stored evidence | Default `read` |

Neither mode runs inference or writes anything. A value out of bounds is 422 `VALIDATION_ERROR`.

Every query and every selection page reads the whole scope: a dataset's trunk, one annotation
read per member, or a release's manifest. `limit` and `offset` bound the response, not the read,
so paging through a large dataset reads it once per page.

## A result

A result carries `schema_version`, the `scope` with its `evidence_revision` and `computed_at`,
`status`, `unit`, a `denominator`, `coverage` (`total`, `measured`, `missing`, `stale`),
`provenance` (`algorithm`, `version`, `params_hash`), `buckets` in key order, an optional
`histogram`, `next_cursor`, and a `selection` for everything counted. Each bucket has its own
`selection` too.

`status` is `available`, `unavailable` or `stale`. A metric this build does not compute yet, or a
split grouping or filter over a scope without split folds, answers `unavailable` with a `reason`.
That is a normal result, not an error.

`class_counts` counts annotations per class (or per geometry kind, or per split for a release
published with a split recipe), and the distinct assets that carry them. Over a dataset it
agrees with `GET /datasets/{dataset_id}/stats`.

## Evidence revisions and selection tokens

A release's evidence revision is its own id, because a release never changes. A dataset's is a
digest of its members, their content hashes and their labels, so it moves whenever the trunk does.

A selection token is stateless: it encodes the scope, the evidence revision, the metric, the
grouping, the bucket and the filters, with a digest over them, and is at most 8192 characters. It is not an authorization, and it is not secret.
Resolving it lists `asset_id` and `occurrence_id` pairs ordered by asset then occurrence. An asset
seen at two positions of a clip appears once per occurrence, and an asset outside any clip appears
once with `occurrence_id` null.

| Refusal | When |
| --- | --- |
| 409 `ANALYTICS_SELECTION_STALE` | The scope's evidence revision is not the token's or cursor's. Run the query again |
| 422 `ANALYTICS_TOKEN_INVALID` | The token or cursor is malformed, too long, altered, from another query, or names a metric, grouping or split its scope cannot answer |
| 422 `ANALYTICS_SCOPE_UNSUPPORTED` | The scope kind is `view`, which is reserved |
| 404 `DATASET_NOT_FOUND`, `RELEASE_NOT_FOUND` | The scope does not exist |

A token minted for one dataset never resolves against another: changing the scope it names breaks
its digest or its evidence revision.

## Compatibility

`schema_version` is 1. Within 0.x a minor release may add fields, metrics, groupings and scope
kinds, and existing ones keep their meaning. The metric, grouping, scope-kind and status
vocabularies are closed enums in `openapi.json`, so a client generated from an older contract
refuses a value it does not know: regenerate it, or treat those values as open when reading a
response.
