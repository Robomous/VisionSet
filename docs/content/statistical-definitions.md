# Statistical definitions

This page fixes what a number in a dataset metric means: what is counted, over what, what happens to
a missing value, and how exact the result is. It is the authority for metrics on object geometry,
class support and balance, sequence concentration, training-resize survival, and co-occurrence and
drift. Object geometry is served by the `geometry_distribution` metric, and class support
and balance per fold by the [split report](releases.md#class-balance-per-fold). The others are being added; for them this page describes rules, not a feature you can query yet.
[Dataset analytics](analytics.md) describes the metrics that exist, and
[where existing metrics differ](#where-existing-metrics-differ) lists the ones that follow another
rule.

The arithmetic is in `src/visionset/kernel/domain/statistical_definitions.py`. The cases worked by
hand are in `tests/fixtures/statistical_definitions.json`, each with its working.

## Units and populations

| Unit | What one of them is |
| --- | --- |
| Annotation | One label on one asset |
| Asset | One distinct image or scan, however many annotations or sequences it has |
| Observation | One occurrence of an asset in a sequence, or one asset that is in no sequence |

An **eligible** item is one the scope and filters keep, that the metric applies to, and whose
evidence is known. Every metric states its unit, its eligible population and its denominator, and
reports the items it left out.

| Measure | Counted | Denominator |
| --- | --- | --- |
| Annotation share | Annotations of the class | All eligible annotations. The shares sum to 1 |
| Prevalence | Distinct eligible assets with at least one annotation of the class | All eligible assets, reviewed negatives included |
| Co-occurrence | Distinct eligible assets holding both classes of an unordered pair | All eligible assets |

An asset with several classes counts once for each class it holds, so prevalences need not sum to 1.
Two boxes of one class on an asset add two to the annotation share and one asset to the prevalence.
Annotation share and prevalence answer different questions and are never shown under one name.

For example, take five assets: `a` with two cats and a dog, `b` with a cat, `c` with a dog, `d`
reviewed and empty, and `e` whose review state is unknown. Four are eligible, and coverage reports
one missing. The annotation share of `cat` is 3/5, its prevalence is 2/4, and `cat` with `dog`
co-occurs on 1/4. A declared class `bird` has a share and a prevalence of 0.

## Zero, unavailable and missing

- **An observed zero is a number.** Its denominator is not zero: 0 of 5 assets is 0.
- **A zero denominator, an empty sample or unknown evidence is unavailable**: null with a reason,
  never 0, NaN or infinity.
- **A missing item is counted in `coverage`.** It is not in the denominator, and no value is
  imputed for it.
- **Unknown review is neither positive nor negative.** An asset without labels is a negative only
  when its review says so.
- **A value that is not finite is unmeasured.** The metric counts it as missing. The shared functions
  refuse NaN, infinity and booleans with a `ValueError`, so a metric that forgets to do so fails
  instead of dropping the value silently.

## Quantiles

P5, P25, P50, P75 and P95 use linear interpolation between order statistics (Hyndman-Fan type 7).
For `n` sorted values numbered from 0, the position is `h = (n - 1) * p`, and the quantile lies
between the values at `floor(h)` and `floor(h) + 1`, in proportion to the fraction of `h`.

For `1 2 3 4`, P5 is at `h = 0.15`, so it is 1.15. One value is every quantile of itself, and no
values have none. Missing values are removed first, not interpolated across. Quantiles are
unweighted. The position is computed from the whole-number percentage, so it is exact.

## Bins

- A bin includes its lower edge and excludes its upper one. The last bin includes both.
- Edges are equal-width from the smallest value to the largest, both exact. When all values are
  equal, the range is `[v, v + 1]`.
- To compare two samples, the edges come from the values of both and are fixed before either is
  counted. Two histograms with different edges are not compared.
- A value outside the edges it is given is refused, not moved to the nearest bin.

## Imbalance ratio

The largest support divided by the smallest, over the **declared** classes. When a declared class has
no support the ratio is unavailable, and the absent classes are named. The ratio over only the
classes that are present is a separate value with its own name; with one class present it is 1, which
says nothing about balance. When every class is at zero, both are unavailable.

## Differences between two samples

Each side is divided by its own total, so samples of different sizes compare. Keys are aligned by
name, and a key absent from one side is 0 there.

- **Percentage-point change** is `(share_b - share_a) * 100`. It is unavailable when either share is.
- **Jensen-Shannon divergence**, with `m = (p + q) / 2` for each key, is
  `(sum of p * log2(p / m) + sum of q * log2(q / m)) / 2`, leaving out terms where `p` or `q` is 0.
  It is in bits: 0 for identical distributions, 1 for distributions that share no key. The result is
  clamped to that range, which removes only rounding error. An empty side makes it unavailable.

Absence from a side means 0 only when both sides could have held the key. Two sides whose schemas
declare different classes are refused as [incompatible](analytics.md#comparing-two-sides), not
aligned. A divergence describes a difference; it does not say that a dataset is biased.

## Weights

Every item weighs 1 by default. A **sequence-balanced** measure gives each sequence a total weight
of 1:

- an observation weighs `1 / n`, where `n` is the number of eligible observations of its sequence,
  counted before looking at any class;
- an asset in no sequence weighs 1;
- an asset that occurs in several sequences, or more than once in one, contributes once for each
  occurrence.

An asset whose sequence is unknown is missing, not an asset in no sequence. A weighted value is a
different metric with its own name, shown beside the unweighted one and never in its place. With
several classes on one asset, each class receives the full weight of the observation, as in
prevalence.

For example, a class on all four frames of one sequence, absent from a one-frame sequence and from
two stills, has an unweighted share of 4/7 and a sequence-balanced share of 1/4.

## Object geometry

[`geometry_distribution`](analytics.md#object-geometry) serves these, and uses the composition
`extent` helper below.

| Measure | Definition |
| --- | --- |
| Width and height | Of the axis-aligned box that encloses the shape, in the asset's pixels |
| Relative box area | Enclosing box width × height ÷ (asset width × asset height) |
| Mask area | Foreground pixels. Reported under its own name, never as box area |
| Aspect ratio | Enclosing box width ÷ height. Unavailable when the height is zero |

Coordinates are stored in pixels and are not clipped when a label is saved. The box helpers do not
clip either, so a shape partly outside the image has its full extent and its relative area can exceed
1. A clipped measure uses `clipped_to_asset`, which answers nothing when no area of the box is on
the image, and says in its name that it is clipped.

The two existing helpers treat some shapes differently, so a metric states which one it uses:

| Shape | `extent` in the composition metrics | `extent_of` in the domain |
| --- | --- | --- |
| Vertical or horizontal path | A box with a zero side | None |
| Vertex marked unlabeled | Left out | Included |
| Empty mask, classification tag, 3D label | None | None |

## Thresholds

A threshold is published together with its operator. Unless a metric says otherwise, "below X" is
`<` and "at least X" is `>=`. Object-size and training-resize thresholds must publish theirs.

These are the operators in use today:

| Threshold | Flagged when | At equality |
| --- | --- | --- |
| Image signals with a minimum: short edge, sharpness, brightness, contrast | `value < limit` | Not flagged |
| Image signals with a maximum: aspect ratio, brightness, clipped fraction | `value > limit` | Not flagged |
| Embedding outliers, by either method | `score > limit` | Not flagged |
| Low confidence in the review queue | `confidence < limit` | Not flagged |
| Near-duplicates | `cosine >= limit` | Flagged |
| Split leakage by similarity | `cosine >= limit` | Flagged |
| Duplicate labels | `IoU >= limit` | Flagged |
| Tiny label (`min_relative_area`) | `relative box area < limit`, both sides above 0 | Not flagged |
| Extreme label shape (`max_aspect_ratio`) | `long side > limit * short side`, both sides above 0 | Not flagged |
| Label outside the image (`frame_tolerance_px`, fixed at 0.01) | `distance past an edge > limit` | Not flagged |
| Zero side | `width == 0` or `height == 0` | Flagged |

## Precision

Values are computed in binary64. Sums use `math.fsum`, which is correctly rounded, so the order of
the input does not change a result. A new metric does not round before it bins, compares or applies a
threshold: rounding is for display.

Counts are exact. Shares, ratios of order 1, divergences, and quantiles of values of order 1 are
within an absolute tolerance of `1e-12`. For larger values, scale the tolerance with the value.

## Versions

A metric's algorithm version goes up when a change can move a value: its definition, population,
operator, interpolation, edge rule, weights, default threshold or rounding. Changing the wording or
the number of displayed digits does not raise it. Two results with different versions are not
compared.

## Where existing metrics differ

These metrics keep their current answers. Changing one is a version change of that metric.

- **Rounding first.** Sharpness, brightness, contrast and clipped fraction are rounded to 4 places
  when measured, before a threshold or a bin sees them. Embedding scores are rounded to 4 places
  before they are binned. The outlier report compares the unrounded score with its limit and rounds
  only what it reports, so a flagged score just above the limit can be shown as equal to it.
- **Zero for an undefined ratio.** Tracking evaluation reports 0 for a precision, recall or F1 with
  nothing to divide by, and 1 for localization accuracy with no match. It also compares overlap with
  a threshold less a machine epsilon. This follows the reference implementation it reproduces.
- **Different populations under a filter.** With a class or geometry filter, `split_breakdown`,
  `image_dimensions`, `review_status_breakdown` and `reviewed_negatives` count only assets carrying
  a matching annotation. `class_distribution` and `object_count_histogram` count every asset in the
  chosen splits.
- **Fixed edges.** `confidence_distribution` splits 0 to 1 evenly, whatever the values are.
- **Edges per side.** Comparing two histograms does not compute common edges. Each side is binned
  alone, and different edges make the sides incompatible.
