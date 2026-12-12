# A class example bank holds references, never copies

Status: **accepted** ([#1748](https://github.com/Robomous/VisionSet/issues/1748)). The kernel half
is in force: the domain, the port, the `class_example_bank_entry` table (migration 40) and
`ExampleBankService`. No REST, CLI or MCP surface carries it yet.

A person's best examples of a class are worth keeping across sessions: the few boxes that show
what a `sign` is, and the few regions that say what it is not. The bank keeps them without ever
becoming a second copy of the labels.

## The rule

- **The key is `(project, schema_version, class)`.** A schema change starts an empty bank; nothing
  is carried over, because a class means what its version says.
- **An entry is a reference.** A positive names its annotation, occurrence and the annotation's
  revision, the asset's content hash and, when one is stored, the key of its region embedding with
  the model id, revision and preprocessing hash. A negative is a person's explicit statement,
  keyed by occurrence and its revision as [`ExampleService`](../../annotations.md#positive-and-negative-examples)
  defines it, and is never inferred from a frame without a label. Vectors stay in
  [the embedding store](dataset-embeddings-are-server-side-vectors-keyed-by-content.md).
- **Only confirmed work is eligible.** The embedding service's confirmation rule applies: a person
  confirmed the asset and nobody wrote to it since, and no job holds it `pre_labeled`. It inherits
  that rule's blind spot: annotations carry no timestamps, so a label added or edited without a
  progress move is not visible to it. The dataset-lifecycle-safety skill lists related cross-batch
  gaps that are not settled.
- **A positive is one per annotation.** Naming an annotation already banked, through another
  occurrence of its asset, is a skipped duplicate, and the first named wins. A tracked annotation
  is banked only at the occurrence its track observes it at (`ANNOTATION_NOT_AT_OCCURRENCE`
  otherwise), so the entry's occurrence and its recorded embedding key cannot disagree.
- **Limits are constants.** `MAX_BANK_POSITIVES` and `MAX_BANK_NEGATIVES` are 50 each. An add that
  would pass one is refused whole with `CLASS_EXAMPLE_BANK_FULL`. There is no automatic eviction.
- **The revision is a pure hash.** It covers the scope and each entry's key, revision, asset hash
  and embedding key, in the order source id, position, occurrence id, then annotation id or
  negative revision. That order is total, so insertion order never shows, and no clock or random
  number feeds it. Adding a held entry again is a no-op; adding or removing one advances it.
- **Contradiction is #1733's, with its limits.** A negative is refused, and later reported
  `contradicted`, only when a label of the class has exactly equal geometry, or when the whole
  frame is stated and the asset carries any label of the class. A box shifted by a hair or wholly
  inside a labeled object is accepted. The check also ignores the label's schema version, which is
  conservative: a label of the class under another version still contradicts a whole-frame
  negative. This is a known limit, not changed here.
- **The bank never follows the labels.** Editing or deleting an annotation, or withdrawing its
  frame, changes no entry. `check` reports each entry that is edited, deleted, withdrawn or
  contradicted, and also when a frame's asset or its content hash is no longer the one banked
  (reported `edited`; a missing asset is `deleted`). A change of a label's provenance alone does
  not change its revision, so it is not stale. `snapshot`, which returns a frozen value, raises `EXAMPLE_BANK_STALE` rather
  than hand out a stale bank. Only `remove` takes an entry out, and a refresh is a remove then an
  add.
- **A read-modify-write is atomic.** An add or remove takes the store's write lock first and
  validates eligibility, duplicates and limits inside it, so two adds at one slot cannot both
  succeed.

## Storage

One table, `class_example_bank_entry`, cascading from the project only. The occurrence, asset and
annotation columns have no foreign key, so what a stale entry names can disappear without the
entry going with it ([persistence](../../persistence.md)). It holds no blob.

## What it rules out

An entry that copies a label's geometry as a source of truth, a vector kept in the bank, an
eviction policy that drops a person's choice silently, a snapshot that quietly serves stale
evidence, and a bank that survives a schema change as though the class had not moved.
