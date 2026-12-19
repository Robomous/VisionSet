# Few-shot adaptation stays frozen, and training is not offered

Status: **accepted** ([#1751](https://github.com/Robomous/VisionSet/issues/1751)). This page is the
outcome of an offline feasibility study. No training, adapter or deployment ships; the class
example bank and its suggestions ([annotations](../../annotations.md#class-example-banks)) stay
a frozen comparison.

## The question

Given a few reviewed examples per class, is it better to compare against them as they are (frozen
embeddings), to fit a light adapter on the same vectors, or to fine-tune the backbone?

## The protocol

`scripts/eval_few_shot_adaptation.py` is run on demand and never in CI. Every method sees the same
shots, drawn from `--seed`.

- **Methods.** `prototype` (cosine to a class's mean vector) and `knn1` (cosine-nearest shot) are
  frozen. `adapter` is a softmax regression on the frozen, normalised vectors with a fixed step
  count, learning rate and ridge penalty, so it is deterministic. `fine_tune` is never run.
- **Leakage-safe splits.** Examples carry a group id, a sequence or a source. A group is wholly in
  training or in test, every class keeps a group on each side, and a class's shots come one per
  group before any group gives a second. The study also runs an ordinary random split and reports
  how much it inflates `knn1` (`leaky_gain`).
- **Effort and resources.** Labels needed (shots times classes), fit seconds, trainable parameters
  and peak memory are in the report. Fit time and memory are measured, so they are not part of the
  reproducible comparison.
- **Licence.** `--license` is read with the kernel's own admission rule (`license_verdict`), so
  a restricted or unknown licence is reported as such, not guessed.
- **Gate.** A method other than the baseline is `go` only if, at some shot count, it beats
  `prototype` on the same splits by more than `--margin` (default 0.02) with the lower end of a 95%
  interval over the paired differences above zero. `go` means an explicit, opt-in action backed by its
  own evidence, never an automatic one.

## What it found

Synthetic vectors (six classes, groups of near-duplicate frames; seed 1751, 20 repeats):

| Shots | Labels | `prototype` | `knn1` | `adapter` | `adapter` over `prototype` |
| --- | --- | --- | --- | --- | --- |
| 1 | 6 | 0.448 | 0.448 | 0.440 | -0.007 ± 0.012 |
| 3 | 18 | 0.632 | 0.546 | 0.612 | -0.020 ± 0.018 |
| 5 | 30 | 0.707 | 0.584 | 0.680 | -0.028 ± 0.020 |
| 10 | 60 | 0.731 | 0.574 | 0.716 | -0.015 ± 0.017 |

An ordinary random split inflated `knn1` accuracy by 0.42 over the group split, which is why only the
group split counts. The adapter never beat the frozen prototype, and it costs a fit and
`(d + 1) x classes` trained parameters.

## The recommendation

- **Frozen embeddings: go, and already shipped.** The prototype comparison is at least as good as
  anything fitted here and needs nothing trained. The bank's re-ranking is unchanged.
- **Light adapter: no-go for now.** No measured gain over the baseline. It is worth running again
  on a team's own vectors with `--features` (arrays `vectors`, `labels`, `groups`) before anyone
  offers it.
- **Fine-tuning: no-go.** It was not measured: it needs backbone weights and a training runtime
  VisionSet does not have, and it would train the whole model's parameters against a few labels. Its
  licence axis would need a permitted verdict before any run.
- **No automatic training and no deployment**, now or as a consequence of this page.

## Limits

The vectors are synthetic, so this validates the protocol and the gate, not any model. A real
embedding model may separate its classes differently; the script takes real vectors so that claim can
be tested without changing the study.
