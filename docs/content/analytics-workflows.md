# Analytics workflows

Five common questions about a dataset, and how to answer each one with VisionSet. Every step here
runs in two examples, which ask the same questions of the same small dataset:

| Example | How to run it |
| --- | --- |
| [`analytics_workflows.ipynb`](../../examples/analytics_workflows.ipynb) | Open it from the `examples` folder in any notebook editor, with `visionset` installed in its kernel. VisionSet does not install an editor |
| [`analytics_workflows.sh`](../../examples/analytics_workflows.sh) | `uv run bash examples/analytics_workflows.sh` |

Both build the dataset with [`analytics_fixture.py`](../../examples/analytics_fixture.py): 20 images
drawn when you run it, with 51 labels in four classes. They need no network, model or account. The
fixture states its counts, and the examples stop if an answer differs.
[A test](../../tests/examples/test_analytics_workflows.py) runs both with the network blocked, and
checks that the CLI and the SDK give the same answers.

What each metric means is in [dataset analytics](analytics.md). REST, MCP and the browser serve the
same answers.

## Profile a dataset

```text
visionset analytics query -p street-scenes --metric class_distribution
visionset analytics query -p street-scenes --metric reviewed_negatives
```

- `class_distribution` gives labels and images per class. In the example, 36 `car` labels are on 18
  images, and both `cyclist` labels are on one image.
- `reviewed_negatives` separates images that somebody checked and found empty from images that nobody
  checked. It answers over a dataset only.
- Read `coverage` before a number. It says how much was measured and how much was not.

## Compare folds

```text
visionset release split-report v1.0 -p street-scenes
visionset analytics query -p street-scenes --release v1.0 --metric class_counts --split val
```

The [split report](releases.md#what-the-cut-came-to) shows all folds at once. The query gives the same
counts for one fold, and a selection token for the images behind each count.

Look for a class that is missing from a fold. In the example all `cyclist` labels are on one image, so
two folds have none. The report shows the zeros but gives no warning, because no other split could
place that image in every fold. Label more images of the class instead of trying another seed.

To see a split before you publish it, use a [split preview](releases.md#previewing-a-split).

## Inspect small objects

```text
visionset analytics query -p street-scenes --metric geometry_distribution --group-by geometry_anomaly
visionset analytics occurrences TOKEN
```

`tiny` counts the boxes that cover less than 0.001 of their image. Change the limit with
`--min-relative-area`. Copy the token of a bucket from the `--json` output to list its images. You can
also [send them to correction](batches.md#correcting-an-analytics-selection).

A flag is a reason to look, not an error. [Object geometry](analytics.md#object-geometry) has the exact
rules.

## Check your own limits

**VisionSet has no built-in policy evaluation yet.** It gives you the numbers, and your own code
compares them with limits you choose. The examples do it in a few lines:

```python
MIN_LABELS_PER_CLASS = 4
MAX_TINY_SHARE = 0.05

checks = {
    "enough labels in every class": min(labels_per_class.values()) >= MIN_LABELS_PER_CLASS,
    "few tiny boxes": tiny_boxes / measured_boxes <= MAX_TINY_SHARE,
}
```

These limits are examples, not advice. Nothing in VisionSet stores them, and they block no release.
To make a script or a CI job fail, exit with an error when a check fails.

## Trace an export

```text
visionset export --check -p street-scenes --release v1.0 --format coco
visionset export -p street-scenes --release v1.0 --format coco --allow-lossy --out ./street-coco
```

1. `--check` writes nothing and lists what the format would drop. It exits 1 when something would be
   lost. COCO cannot hold a tag on a whole image, so the example would lose its 4 `night` labels.
2. The export writes `visionset-export-report.json` beside its files. `release_id` in it names the
   release, and `excluded_annotations` counts the dropped labels.
3. `visionset release verify` checks that the release is still what was published.

In the example 47 labels are written and 4 are dropped, which is all 51 in the release. Each image in
the COCO files also carries its `asset_id` and `content_hash`. With a recipe, the report's
`preprocessing` section names the recipe and maps every written file to its source image. See
[every export writes its own report](releases.md#every-export-writes-its-own-report).

## The life of an answer

```mermaid
flowchart TD
    Dataset["dataset: images and labels"] -->|"query"| Answer["answer, with its evidence revision<br/>and selection tokens"]
    Dataset -->|"refresh, when asked or after<br/>a promotion on the server"| Kept["kept answers, disposable"]
    Kept -->|"same dataset, default query"| Answer
    Answer -->|"token"| Images["the images behind a count"]
    Edit["a label or member changes"] --> Dataset
    Edit -->|"kept answers no longer match"| Kept
    Edit -->|"older tokens are refused"| Stale["ANALYTICS_SELECTION_STALE:<br/>query again"]
    Dataset -->|"publish"| Release["release: never changes"]
    Release -->|"query, split report"| Fixed["answer that stays valid"]
    Release -->|"export"| Export["files and<br/>visionset-export-report.json"]
```

- **A query stores nothing.** Its answer describes the dataset at one evidence revision.
- **A [refresh](analytics.md#stored-answers) keeps the common answers** so that the next query is fast.
  It never changes a result.
- **When the dataset changes**, its older tokens are refused and its kept answers are no longer used.
- **A release does not change**, so use one when a number must stay comparable.

The reasons are in two decisions:
[an answer names its evidence, and a read never writes](architecture/decisions/an-analytics-result-names-its-evidence-and-a-read-never-writes.md),
and [a stored answer is disposable](architecture/decisions/a-stored-analytics-answer-is-disposable.md).
[How analytics are arranged](architecture/backend/analytics.md) has the detailed diagrams.

## Costs

Measured on one machine, as warm medians. [Performance](performance.md#analytics) has the method, the
hardware and the rest of the numbers.

| Operation | 500 images | 5,000 images | 10,000 images |
| --- | ---: | ---: | ---: |
| One `class_counts` query, nothing kept | 45 ms | 551 ms | 1,188 ms |
| First 50 images behind a count | 48 ms | 582 ms | 1,215 ms |
| Comparing a release with the dataset | 71 ms | 930 ms | 2,195 ms |

- The time grows with the dataset, because a query reads all of it. A kept answer took about 1 ms at
  10,000 images.
- Each CLI command also starts Python and opens the workspace, which these times leave out.
- Image quality metrics decode images, and similarity metrics compare stored vectors. They cost far
  more. Do that work once, with a [measurement pass](quality.md#keeping-measurements) or a
  [vector comparison](analytics.md#comparing-a-large-scopes-vectors).

## Limits

- **No policy evaluation.** See [above](#check-your-own-limits).
- **No metric runs over an export.** Its report says what was dropped and, with a recipe, what was
  written. A Python program can count an export before it is written with a
  [preview](analytics.md#previewing-other-populations).
- **Metrics that compare labels with predictions are `unavailable`**, because VisionSet
  [stores no predictions](analytics.md#metrics-that-need-predictions) for a dataset.
- **Who reviewed a label is known for a dataset only.** A release does not record it.
- **A query has size limits.** One that needs too many image decodes or vector comparisons answers
  `unavailable` with a reason. `split_leakage` can answer in part, so read its `reason` too.
- **The example is small and synthetic.** It shows how to ask, not what good data looks like.

What was tested for a release is in the
[evidence index](releasing.md#evidence-index) of its go/no-go.

## Optional integration

Analytics need nothing but VisionSet. No query sends data anywhere.

[Experiment tracking with MLflow](tracking.md) is optional and off by default. When you turn it on,
VisionSet records each export and each background job, such as a refresh on the server, as a run on
your tracking server.
Analytics answers are not sent. To keep one with your own experiment, save the `--json` output and log
it from your code.
