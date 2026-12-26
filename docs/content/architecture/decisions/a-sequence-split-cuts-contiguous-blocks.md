# A sequence split cuts contiguous blocks

Status: **accepted** ([#1456](https://github.com/Robomous/VisionSet/issues/1456)). Implemented and
in force.

Frames drawn from one clip are near-copies of their neighbours. A split that places them one by one
puts neighbours in train and in validation or test, and the evaluation numbers come out
optimistic. A split recipe may therefore cut each ordered source into contiguous blocks and keep
every block whole in one fold.

## The rule

`SplitRecipe(group_by="sequence", block_size=N)` cuts every **sequence** a release holds - a
clip imported in the browser or decoded on the server, and each imported image or scan sequence - on that source's own
position grid: position `p` belongs to block `p // N` of its source. Every asset drawn in one block
is one split unit, and units are keyed by `sha256(seed:block:source:index)`, ordered by that key
and apportioned by largest remainder, exactly as group-label units are. An asset in no sequence is
a unit of its own. Identical bytes join every unit they appear in, as they always have.

- **A block never straddles a fold.** Two neighbouring positions of one source sit in different
  folds only where one block ends and the next begins. The split report counts those pairs as
  `sequence_boundaries`.
- **Blocks are fixed by position, not by what the release holds.** Adding or removing a frame never
  moves another block's boundary. Which fold a block lands in can still change when the number of
  units changes, exactly as a group's can, because the fractions are apportioned over the count.
- **`block_size` is required and has no default.** The block that keeps neighbours together depends on
  the extraction rate and on how fast the footage changes; a default would be a guess applied
  silently to every clip.
- **A cut that cannot be honest is refused at publication**, with `SEQUENCE_SPLIT_REFUSED`: one
  where no asset sits in a sequence, which would cut frame by frame under a recipe promising not
  to, and one where the blocks leave a fold with a positive fraction empty, because the sequences
  are too short for the block size. Other recipes keep their rule that a cut's shortcomings are
  warnings.
- **The positions a cut reads are frozen into the manifest.** An imported sequence is already listed
  in `sources`; a video frame lists its `clip_frames` under this recipe, at manifest version 15, so
  the folds are recomputed from the document alone. A release under any other recipe keeps the
  bytes and the version it had.

## What this forbids

- placing frames of one block in two folds, for any seed, fraction or input order;
- block boundaries computed from the positions a release happens to hold, which would let curating
  one frame move every later block;
- a default block size, or one inferred from the clip;
- publishing a sequence split that leaves a requested fold empty, or that has no sequence to cut;
- reading live occurrences, rather than the manifest, to cut a published release. The
  split-leakage report cuts nothing, so it may read them.

## What would go wrong without it

A per-asset split of one clip leaves dozens of neighbouring pairs across folds and validation
holds near-copies of training frames. A group label per clip fixes that only for many clips: one
clip under one label lands whole in a single fold, which is no split at all. Blocks computed from
the held positions would make the folds of every later block depend on which frames were curated
out. A defaulted block size, or an empty validation fold published with a warning, would produce
a split that looks leakage-safe and is not.

## Where the positions come from

A clip's frame positions come from a video import: one made in the browser, or one decoded on the
server by the optional system decoder
([A server decoder is an optional system program](a-server-decoder-is-an-optional-system-program.md)).
Both fill the same video-import session, so either is followed by `--group-by sequence --block-size N`
for an honest split over a clip. Frames extracted outside VisionSet and ingested as stills carry no
position and are not a sequence; the remedy there is one capture group per stretch of the clip and
`--group-by group_label`.

## Known limits

Neighbouring pairs at block boundaries still cross folds; the report counts them rather than
dropping frames to open a gap. A clip's source is a per-project id, so a re-import into a fresh
workspace is a new sequence and can be cut differently.

See [Releases](../../releases.md#keeping-a-sequences-neighbours-together) for the behaviour and the
report.
