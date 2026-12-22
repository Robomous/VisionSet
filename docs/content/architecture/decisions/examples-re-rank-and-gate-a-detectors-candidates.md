# Examples re-rank and gate a detector's candidates

Status: **accepted** ([#1749](https://github.com/Robomous/VisionSet/issues/1749)). The kernel half
is in force: `ExampleSuggestionService`. No REST, CLI or MCP surface carries it yet.

A person's reviewed examples of a class say what the class looks like. A detector can find where
objects might be, but not whether they are the kind this project means. The examples settle that.

## The rule

- **The detector localizes; the bank decides.** The caller supplies candidate geometries for one
  asset. The service never searches for regions itself, so it needs no detector and no new model
  capability.
- **One model, one region rule, or a refusal.** A candidate is embedded on the fly with the model
  and `RegionExtraction` the bank's positive vectors were made with. When a positive's recorded
  model id, revision or preprocessing hash differs, or its embedding key is not the one the rule
  produces, the call raises `EXAMPLE_MODEL_MISMATCH` before anything is embedded. Bank entries are
  never re-embedded to make them agree, because that would silently change what the bank says.
- **The score is a similarity.** `max_positive_cosine_less_negative_excess`: the greatest cosine to a
  positive, lowered by how far a banked negative with a region is nearer than every positive.
  It is deterministic and bounded to `[0, 1]`, and it is **not a probability and not calibrated**.
  There is no default threshold; the caller names `min_score`, and what falls below it is counted.
- **Values out, nothing stored.** The result is ranked `Proposal` values whose `confidence` is the
  score, ids derived against the origin the caller supplies, plus a record of the model, bank
  revision, counts and each suggestion's nearest examples. Candidate vectors are never persisted.
  Accepting is the existing `ProposalService.accept`, so an accepted suggestion is an ordinary
  `pre_labeled` label and no new state exists.
- **Held out, and checked.** An asset is never scored against its own examples: entries on the
  asset, or with its content hash, are excluded and counted, and a bank left with no positive is
  refused (`EXAMPLE_BANK_NOT_EMBEDDED`). The passed bank is verified against its own contents and
  re-read in one read snapshot, and the stored bank is the one scored. A vector of another dimension
  than the bank's is `EXAMPLE_MODEL_MISMATCH`. Beyond the dimension the provider is trusted to be the
  declared model, as `EmbeddingService` already trusts it.
- **Two scales, never compared.** The origin's floors are cuts on the detector's score. A suggestion
  names its own rule and `min_score` in `Proposal.scoring`, part of its id, and accepting it checks
  that floor and not the detector's.
- **Provenance.** An accepted suggestion's label `confidence` is the bank score. The label's
  `derivation` names the rule and `min_score`, and `inference.minimum_confidence` is that
  `min_score`; the bank revision and model stay in the suggestion record. Accepting both the
  detector's proposal and the suggestion for one geometry writes it twice (the confidence is in the id), so the caller picks one; the same
  holds for one suggestion made under two values of `min_score`.
  Candidates are filtered by shape only: keypoints, skeleton and attributes are not checked.
- **Cost.** Banked negatives with a region are re-embedded on every call; nothing is cached.
- **Bounded.** At most `MAXIMUM_SUGGESTION_CANDIDATES` (100) per call; more is refused.

## What it rules out

A suggestion made with a model the bank was not built with, a silent re-embedding of the bank, a
threshold chosen for the caller, a score presented as a probability, and a suggestion that writes
to the dataset without a person's acceptance.
