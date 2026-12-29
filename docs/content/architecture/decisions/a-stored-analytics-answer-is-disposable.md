# A stored analytics answer is disposable

Status: **accepted** ([#2080](https://github.com/Robomous/VisionSet/issues/2080)). In force in
`kernel/domain/derived_result.py`, the `DerivedResultStore` port and `SqliteDerivedResultStore`.
[Image measurements](../backend/analytics.md#image-measurements),
[vector comparisons](../backend/analytics.md#vector-comparisons) and
[the answers of some metrics](../backend/analytics.md#stored-answers) are kept in it.

Some answers cost a read of a whole dataset, or more. An operation a person asked for may keep such
an answer so the next question is quick. This decision says what that copy is, what identifies it
and when it goes away. It builds on
[an analytics result names its evidence, and a read never writes](an-analytics-result-names-its-evidence-and-a-read-never-writes.md).

## What is authoritative and what is derived

| | Authoritative | Derived |
| --- | --- | --- |
| Examples | members and labels, release manifests, saved view revisions, stored vectors | an answer computed from them |
| Kept in | `visionset.db` and `blobs/` | `derived/results.sqlite` |
| If lost | the data is gone | it is computed again |
| Evicted | never | when the budget needs the room |
| In a backup | yes | no |

Nothing authoritative may point at a derived answer, and nothing may need one to be there. Deleting
`derived/` is always safe, even while the workspace is open.

## The rule

- **The key names everything the answer read.** It holds the workspace, the project, the subject,
  the named revisions of the evidence, the hash of the normalized parameters, the algorithm and its
  version, and the model with its revision. Moved evidence gives another key, so an old answer is not
  found rather than found and judged. Another project or workspace never matches.
- **The caller completes the revisions.** A scope's evidence revision
  [does not cover everything](../backend/analytics.md#what-the-identity-does-not-cover), such as the
  schema's class list or a release's occurrences. A metric that reads one of those puts its revision
  in the key. The store cannot notice an omission.
- **A read never writes.** `get` returns the payload or nothing. It creates, repairs and deletes
  nothing, and leaves no trace of having been called. A miss is always a legal answer.
- **Publishing is explicit and checked.** `publish` belongs to an operation
  [somebody asked for](#what-counts-as-asking). Just before writing, it has the caller check the
  evidence again, by reading it or by comparing
  [the dataset's mark](an-analytics-result-names-its-evidence-and-a-read-never-writes.md#finding-a-digest-already-computed),
  and stores nothing if it moved. A
  cancelled operation raises from that check, and nothing is stored. Evidence that moves between the check and
  the commit does no harm: the answer is still right for the revision its key names.
- **An entry is replaced whole or not at all.** One transaction removes the earlier entry, makes
  room and inserts the new one. A failure or a killed process leaves the earlier entry.
- **Every entry is verified when read.** The stored key must equal the key asked for, and a SHA-256
  over the key and the payload must match. Anything else is a miss.
- **Damage is discarded, never repaired.** A publish that finds a file SQLite cannot use, one in
  another format, or one that could not stay within the budget deletes it and starts afresh. There
  is no migration for this file.
- **Clearing deletes the file.** It needs neither a lock nor free space. A publish running at that
  moment may report `stored` and lose its entry, which is a miss like any other.
- **The store never fails its caller.** Busy, full, read-only or missing all come back as a miss or
  as `unavailable`, and are logged.

## What counts as asking

A person asks for stored work in one of two ways:

- **By name**: a refresh, a measurement or a comparison, over REST, the CLI, MCP or the SDK.
- **By promoting a batch on the server.** Promotion is itself an explicit operation, it is what
  makes the dataset's answers out of date, and it is documented to queue a refresh when it added
  images. The refresh is a [background job](../../background-jobs.md) like any other: it is listed, it
  shows progress and it can be cancelled. It is not part of the promotion. If it cannot be queued,
  fails or is cancelled, the promotion has still succeeded and every answer is still correct.

Nothing else counts. Opening a view, running a query or following a selection never starts stored
work. Neither does saving a label or finishing a correction: labels change many times an hour, and
the answers are computed on demand until the next refresh.

**The CLI and MCP never queue one.** They do their work in their own process and may run where no
server would ever pick the job up. Refreshing inline would make every promotion there wait for a
read of the whole dataset. They offer the refresh as a command and a tool of its own instead.

## The budget

The file holds at most 512 MiB and one entry at most 64 MiB. A larger answer is refused as
`too_large`. To make room, a publish removes the entries published longest ago, and the file shrinks
with them. A smaller budget takes effect at the next publish that stores something.

Eviction follows publication, not use, because recording a use would make a read write. An answer
that is asked for often and was published long ago is therefore evicted, and computed again.

## Why a file of its own in the workspace folder

Inside the workspace folder, the answers disappear with the workspace and never outlive its data.
Outside `visionset.db`, they stay out of backups, migrations and integrity checks, and a large
publish never holds the lock that labeling needs. The folder appears with the first publish and is
never created without its workspace, so publishing after a workspace was removed does not bring it
back.

## What was not chosen

- **The blob store.** Its files are named by their content and never deleted, and it is the data. A
  cache needs the opposite of both.
- **WAL mode.** A reader of a WAL database creates two files beside it. With a rollback journal a
  read creates none, at the cost of readers and a writer waiting for each other briefly.
- **Least recently used.** It needs a write per read.
- **Flushing every publish to disk.** The store does not ask the disk to flush. A killed process
  cannot damage the file. A power loss can, and then the checks above turn the damage into a miss.

## Limits

- The budget covers the database file. The journal that exists during a publish comes on top of it.
  It can reach about twice the size of what that publish replaces and evicts, because the pages
  moved to shrink the file are journaled too.
- After a process is killed in the middle of a publish, every read may miss until the next publish,
  because undoing the interrupted write is itself a write.
- A read waits up to half a second for a lock, then misses. A publish waits up to five seconds for
  each lock it needs, so one call can wait longer than that in total.
- Damage SQLite does not notice stays until a publish runs into it. Until then the entries it
  touches are misses.
- A directory where the file should be is not removed, by a publish or by clearing. Every publish is
  `unavailable` until a person removes it.
- Locking is SQLite's. On a network file system whose locks do not work, publishes can damage the
  file, and the checks then turn that into misses.
- The checksum finds accidents, not tampering: whoever can write the workspace can write a valid
  entry.
