# A near-duplicate group is an anchored clique

Status: **accepted** ([#1774](https://github.com/Robomous/VisionSet/issues/1774), part of
[#1724](https://github.com/Robomous/VisionSet/issues/1724)). In force in
`near_duplicates.py`, `QualityService.assess_near_duplicates` and the
[near-duplicate report](../../quality.md#near-duplicates) on REST, the CLI and MCP.

Two images, or two regions, are **near duplicates** when the cosine of their current stored
vectors under one model is at least a threshold. A **group** is a set of subjects in which
*every* pair is a near duplicate. A pair that clears the threshold but does not sit inside one
group is reported on its own, as a **bridge**. Similarity is never treated as transitive.

## The rule

- **Exact first, by digest.** Identical bytes are the members sharing a content hash, the
  grouping `DUPLICATE_CONTENT` already reports. They share one embedding key, so they are one
  vector and never a near pair of each other; a near pair names the lowest member id holding
  those bytes.
- **Bounded candidates, exact scores.** Each vector retrieves its `candidates` nearest (1 to 50,
  default 10) from [the exact vector index](a-vector-index-is-an-exact-scan-over-stored-embeddings.md).
  Every pair a group holds is scored by the index's own arithmetic, including pairs retrieval did
  not return, so a group never rests on a score nobody computed. `saturated` counts vectors whose
  `candidates` retrieved neighbours all cleared the threshold while vectors of the scope were left
  unretrieved: there, retrieval may have stopped short.
- **Anchored cliques.** Retrieved pairs at least the threshold are taken strongest first. A pair
  of two subjects in no group yet seeds one; the group then takes, from its members' retrieved
  neighbours, the subject whose weakest score to every member is highest, while that weakest
  score clears the threshold, and stops when none does. A subject joins one group at most.
  Ties fall by the index's subject order (asset, annotation, occurrence, key), so equal stored
  state gives equal groups whatever the order vectors were stored in.
- **Chains are visible, not merged.** A retrieved pair at least the threshold whose two subjects
  are not in one group is a bridge, and every group a bridge touches is `chained`. A~B at 0.99,
  B~C at 0.97 and A~C at 0.93, at threshold 0.95, is the group {A, B}, the bridge B~C and C in
  no group: never {A, B, C}.
- **Each group carries its evidence.** Its members, every pair with its score, the weakest
  (`min_score`) and strongest (`max_score`) of them, and `chained`. The report carries the
  model, the region rule, the threshold, `candidates` and the index identity.
- **A finding, never an action.** Nothing is deleted, merged, re-split or relabeled; a person
  reads the evidence and decides.

## Why not connected components

A connected component of the "near" graph is what analytics'
[`split_leakage`](../../analytics.md#a-result) counts, and it is right for a count. As a list
of duplicates it says something false: in a slow video pan every frame is near the next, so one
component can hold the first and the last frame of a sequence that share nothing. Reporting it
as a group would invite deleting every member but one. An anchored clique says only what was
measured, and the bridge says where the chain continues.

## Why not maximal cliques

Every maximal clique is the complete answer, but there can be exponentially many and a subject
can sit in several, so the same image would be listed again and again. The anchored rule gives
each subject one group, deterministically, in time polynomial in the retrieved pairs. It is greedy:
it can split a set a person would call one group (when the strongest pair is not in the largest
clique) and leave a subject out with a bridge, which is the visible failure, rather than putting
two far-apart subjects together.

## Why no perceptual hash

A perceptual hash (pHash, dHash) would need an image decoder and pixel arithmetic in the kernel.
Pillow and numpy are barred from `visionset.kernel.domain`, and numpy is not a base dependency,
so a hash would live in a service, decode every blob on every report and add a second notion of
"near" beside the stored embeddings. The evaluation script measures a pixel-correlation baseline
(a centred 16 by 16 thumbnail) **outside** the kernel instead, as a reference point.

## Limits

- **At most 1,000 vectors** are compared in one report; more is `EMBEDDING_INVALID`, decided from
  the stored descriptors before any vector is read, and only the scope's vectors are indexed.
  Each vector is a query of the whole scope, so every pair is scored from both ends and the cost
  is quadratic: on one machine (Intel Core i7-12700K, Python 3.13, single-threaded) a report at
  the cap, 1,000 image vectors of 768 values, took about 22 s.
- **A threshold is not a calibration.** The default 0.95 matches analytics' `split_leakage`; the
  [evaluation](../../quality.md#evaluating-near-duplicates) on synthetic images shows how far the
  right value moves with the kind of near duplicate and with the model, and it was not measured on
  real data.
- **Regions over a release are refused**, as for similarity search; exact groups are for images
  only.

## What it rules out

A group in which some pair is below the threshold; a duplicate verdict that deletes, merges or
moves anything; a score in a group that was not computed; a perceptual hash or image decoder in
the kernel.
