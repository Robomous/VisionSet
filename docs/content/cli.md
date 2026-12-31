# The command line

Run `visionset` in a terminal to manage a local workspace. The CLI calls the SDK in the same
process, so it works without a running API server.

`ingest` reads a directory of still images or, with `--point-clouds`, point-cloud scans. Given one
video file, it extracts frames with the system FFmpeg 6.1 or newer (see
[Server-side video ingest](ingest.md#server-side-video-ingest)). To create labels, use the browser,
REST, MCP, `visionset annotation`, or a model through `pre-label`. The `job mark` command records
an asset’s progress.
See [Surfaces](surfaces.md) for the full comparison.

Every command below takes `[--json]` and `[--workspace]` unless the table says otherwise, and both
are omitted from this listing to keep it readable.

**Identifiers.** A project is given by name or id. Batches, jobs and assets are given by UUID, which
the commands that create or list them print. `--jobs-of N` on `batch approve` means N assets per job.

**The schema file** given to `schema apply` and `schema draft set` is the same JSON document REST
takes as a schema version, and the smallest one is:

```json
{ "classes": [{ "name": "sign", "geometries": ["bbox"] }] }
```

```
visionset --version
visionset init [PATH] [--name NAME]                      # neither --json nor --workspace

visionset project create NAME [--description TEXT]
visionset project list                                   # --json: each project carries its digest
visionset project show PROJECT                          # --json: the project, as REST returns it
visionset project dataset PROJECT                       # the project's one dataset
visionset project stats PROJECT                         # everything ingested, not the trunk
visionset project progress PROJECT                      # assets per annotation state, all batches
visionset project update PROJECT [--name NAME] [--description TEXT]   # at least one; "" clears the description
visionset project delete PROJECT [--yes]                 # states the cascade, then asks
visionset schema apply (FILE | --class NAME[:GEOMETRY[,GEOMETRY]]...) --project P [--description TEXT] [--provenance curated|annotation] [--allow-destructive]
visionset schema list --project P
visionset schema show --project P [--version N]          # the active version when omitted
visionset schema compare FROM TO --project P
visionset schema preview FILE --project P                # what applying FILE would do, writing nothing
visionset schema blocking-assets FILE --project P [--limit N] [--offset N]
visionset schema draft show --project P [--kind curated|annotation]
visionset schema draft set FILE --project P [--kind K] [--note TEXT] [--revision N] [--based-on V | --clear-based-on]
visionset schema draft clear --project P [--kind K]
visionset schema draft publish --project P --revision N [--kind K] [--allow-destructive]

visionset ingest DIRECTORY --project P [--batch-name NAME | --batch-id ID] [--source-name NAME] [--group-label NAME] [--point-clouds FRAME] [--start]
visionset import FORMAT PATH --project P [--consent-lossy KIND]... [--dry-run]
visionset calibration show|clear --project P --source SOURCE_ID|--asset ASSET_ID
visionset calibration set FILE --project P --source SOURCE_ID|--asset ASSET_ID
visionset depth show|clear --project P --asset ASSET_ID
visionset depth set FILE --project P --asset ASSET_ID [--convention z|ray] [--scale M --invalid-value N] [--source TEXT]
visionset depth estimate CONNECTION --project P --asset ASSET_ID
visionset depth export OUTPUT --project P --asset ASSET_ID
visionset embed run --project P --batch BATCH_ID|--asset ASSET_ID... [--regions] [--assets] [--model MODEL] [--device DEVICE] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]
visionset embed list --project P --batch BATCH_ID|--asset ASSET_ID... [--model MODEL] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]
visionset embed search --project P --asset ID|--annotation ID|--text TEXT [--regions] [--occurrence ID] [--release TAG] [--class C]... [--geometry G]... [--split S]... [--include-self] [--limit N] [--cursor C] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]   # read-only
visionset embed near-duplicates --project P [--regions] [--release TAG] [--threshold F] [--candidates N] [--limit N] [--context-margin F] [--min-side N] [--no-square] [--mask-outside] [--json]   # read-only
visionset batch list --project P
visionset batch create --project P --name NAME [--asset ASSET_ID]...
visionset batch show BATCH_ID
visionset batch profile BATCH_ID [--max-samples N] [--model curated] [--json]   # read-only
visionset batch assets BATCH_ID [--job JOB_ID] [--progress STATE]... [--sort membership|confidence] [--limit N] [--offset N]
visionset batch rename BATCH_ID --name NAME
visionset batch add-assets|remove-assets BATCH_ID --asset ASSET_ID...
visionset batch repin BATCH_ID [--allow-destructive]
visionset batch delete BATCH_ID [--yes]
visionset batch approve BATCH_ID [--jobs-of N] [--start]
visionset batch pre-label BATCH_ID CONNECTION [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--replace-model-labels] [--geometry SHAPE]... [--task TASK] [--prompt KIND] [--label-policy POLICY]
visionset project pre-label PROJECT CONNECTION [--batch BATCH_ID]... [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--geometry SHAPE]... [--task TASK] [--prompt KIND] [--label-policy POLICY]
visionset batch start|promote BATCH_ID
visionset batch complete|finish BATCH_ID [--promote]

visionset job list --batch BATCH_ID
visionset job show JOB_ID
visionset job assign JOB_ID --assignee NAME | --clear
visionset job next JOB_ID [-n COUNT]
visionset job progress|start|complete JOB_ID
visionset job mark JOB_ID ASSET_ID --progress STATE
visionset job confirm-pre-labeled JOB_ID [--min-confidence FLOAT]
visionset job pre-label JOB_ID CONNECTION [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--replace-model-labels] [--geometry SHAPE]... [--task TASK] [--prompt KIND] [--label-policy POLICY] [--range-start N --range-count M]
visionset job cancel-pre-label JOB_ID
visionset job abandon-pre-label JOB_ID --run RUN_ID --owner OWNER [--yes]

visionset annotation list JOB_ID ASSET_ID
visionset annotation add|update JOB_ID FILE|-            # add accepts [] as a no-op
visionset annotation delete JOB_ID ANNOTATION_ID...
visionset track occurrences|list --source SOURCE_ID
visionset track occurrences --asset ASSET_ID
visionset track show TRACK_ID
visionset track proposals JOB_ID [--run RUN_ID]          # reads a recorded run; writes nothing
visionset track status TRACK_ID --batch BATCH_ID
visionset track create --source SOURCE_ID --class C [--external-id X]
visionset track start --job JOB_ID --occurrence OCCURRENCE_ID --annotation ANNOTATION_ID
visionset track observe TRACK_ID --job JOB_ID --occurrence OCCURRENCE_ID --annotation ANNOTATION_ID
visionset track unobserve TRACK_ID --job JOB_ID --occurrence OCCURRENCE_ID [--occurrence OCCURRENCE_ID ...]
visionset track set-class TRACK_ID --job JOB_ID --class C
visionset track merge TRACK_ID ABSORBED_ID --job JOB_ID
visionset track split TRACK_ID --job JOB_ID --occurrence OCCURRENCE_ID
visionset track delete TRACK_ID --job JOB_ID [--with-annotations]
visionset sequence propose JOB_ID --connection NAME_OR_ID --source SOURCE_ID --start N --end N --seed OCCURRENCE_ID:ANNOTATION_ID... --direction forward|backward|bidirectional [--runtime DRIVER]
visionset sequence refresh JOB_ID FILE|- --seed OCCURRENCE_ID:ANNOTATION_ID...   # after a keyframe correction; writes nothing
visionset sequence show|cancel JOB_ID RUN_ID              # show writes nothing; cancel stops a run anywhere
visionset sequence review JOB_ID FILE|- [--only PROPOSAL_ID]... [--rejected PROPOSAL_ID]...   # writes nothing
visionset sequence accept JOB_ID FILE|- [--only PROPOSAL_ID]...   # all or none

visionset release publish --tag T --project P [--split TRAIN,VAL,TEST [--seed N] [--group-by group_label|sequence [--block-size N]]] [--allow-unreviewed]
visionset release split-preview --project P --split TRAIN,VAL,TEST [--seed N] [--group-by group_label|sequence [--block-size N]] [--allow-unreviewed] [--json]
visionset release split-preview-members TOKEN --project P [--unit asset|occurrence|annotation] [--fold train|val|test] [--class C] [--limit N] [--offset N] [--json]
visionset release split-report TAG --project P [--json]
visionset release split-leakage TAG --project P [--threshold F] [--candidates N] [--limit N] [--evidence KIND ...] [--json]   # read-only
visionset release quality TAG --project P [--format F | --target T] [--json]   # always exit 0 when produced
visionset dataset quality --project P [--json]
visionset dataset embeddings --project P [--mask-outside] [--json]   # read-only coverage and stale vectors
visionset dataset image-signals --project P [--min-short-edge N] [--min-sharpness X] [--json]   # info only, always exit 0 when produced
visionset dataset measure-images --project P [--limit N] [--json]   # measures what is not measured yet; Ctrl-C keeps it
visionset dataset image-measurements --project P [--json]   # read-only
visionset dataset refresh-analytics --project P [--json]   # keeps default analytics answers; Ctrl-C keeps nothing and exits 1
visionset dataset analytics-refresh --project P [--json]   # read-only
visionset dataset outliers --project P [--kind asset|region] [--method lof|knn] [--k N] [--json]   # info only, always exit 0 when produced
visionset dataset representativeness --project P [--kind asset|region] [--group-by none|label_class] [--k N] [--clusters N] [--json]   # info only, always exit 0 when produced
visionset dataset projection --project P [--kind asset|region] [--method pca] [--limit N] [--k N] [--seed N] [--min-per-class N] [--json]   # a read-only picture, always exit 0 when produced
visionset dataset subset --project P --budget N [--kind asset|region] [--method kcenter|facility] [--seed N] [--min-per-class N] [--max-per-class N] [--json]   # a preview, always exit 0 when produced
visionset dataset compare-vectors --project P [--release TAG] [--json]   # up to 10,000 vectors; Ctrl-C keeps nothing and exits 1
visionset dataset vector-comparison --project P [--release TAG] [--json]   # read-only
visionset dataset suspect-annotations --project P [--predictions FILE] [--json]   # suspicions only, always exit 0 when produced
visionset dataset missing-annotations --project P [--predictions FILE] [--json]   # suggestions only, always exit 0 when produced
visionset dataset review-queue --project P [--evidence FILE] [--size N] [--seed N] [--reopen KEY]... [--reopen-all] [--vectors] [--json]   # a ranking only, always exit 0 when produced
visionset analytics metrics --project P [--release TAG] [--json]
visionset analytics query --project P [--release TAG] --metric M [--class C]... [--geometry G]... [--split S]... [--group-by D] [--bins N] [--min-relative-area F] [--max-aspect-ratio F] [--limit N] [--cursor C] [--json]   # read-only; unavailable exits 0
visionset analytics compare --project P --metric M [--baseline-release TAG | --baseline-selection TOKEN] [--proposed-release TAG | --proposed-selection TOKEN] [--class C]... [--geometry G]... [--split S]... [--group-by D] [--bins N] [--min-relative-area F] [--max-aspect-ratio F] [--json]   # read-only
visionset analytics occurrences TOKEN [--limit N] [--offset N] [--json]
visionset analytics correct TOKEN --name N [--dry-run] [--json]   # a correction draft per original batch; --dry-run writes nothing
visionset curation view create NAME --project P --kind K [--release TAG] [--spec FILE] [--frozen] [--json]
visionset curation view list --project P [--json]
visionset curation view show NAME --project P [--revision N] [--status S] [--limit N] [--offset N] [--json]   # never recomputes
visionset curation view revise NAME --project P --kind K [--release TAG] [--spec FILE] [--frozen] [--json]
visionset curation view run|freeze NAME --project P [--json]
visionset curation view status NAME KEY pending|reviewed|skipped --project P [--revision N] [--json]   # the view only
visionset curation view delete NAME --project P [--yes] [--json]
visionset dataset show --project P
visionset dataset stats --project P                      # the trunk, not the project
visionset dataset assets --project P [--limit N] [--offset N] [--name Q] [--label-class C]... [--release TAG]
visionset dataset annotations ASSET_ID --project P       # promoted labels, not a batch's drafts
visionset dataset remove-asset ASSET_ID --project P      # membership only, no prompt
visionset dataset changes --project P [--limit N] [--offset N]
visionset release list --project P
visionset release show TAG --project P
visionset release manifest TAG --project P [--output PATH]   # the frozen bytes, unparsed
visionset release assignment TAG --project P             # asset ids per fold
visionset release verify TAG --project P
visionset export --project P --release TAG --target T|--format F --out DIR [--allow-lossy] [--allow-non-empty] [--recipe NAME] [--include-class NAME ... | --exclude-class NAME ...]
visionset export --project P --release TAG --target T|--format F --check   # writes nothing; exit 1 = it loses something
visionset export --project P --release TAG --target T --exclude-class NAME --check --json   # a class selection: only some classes
visionset recipe create NAME --project P --spec FILE | --resize letterbox:640x640 --augment hflip --variants 2 --target T
visionset recipe create NAME --project P --preset detection [--variants 4] [--balance uniform|class_target:CLASS=N,...] [--max-variants N]
visionset recipe list|show NAME|update NAME|delete NAME --project P
visionset recipe operations                              # no --workspace: the registered augmentations
visionset recipe presets                                 # no --workspace: the ready-made recipes
visionset format list                                    # no --workspace: it opens nothing
visionset geometry list                                  # no --workspace: the shapes this build can store
visionset background-job list [--state STATE]            # read-only: queued machine work
visionset background-job show JOB_ID
visionset background-job artifact JOB_ID [--out PATH]    # a succeeded export's archive; never overwrites
visionset format matrix                                  # every format, each direction, and what backs it
visionset target list                                    # the models a release can be exported for

visionset backfill-thumbnails --project P
visionset token create --name NAME
visionset token list
visionset token revoke NAME [--yes]
visionset inference create NAME --type local|http --model ID --revision REV
                               [--device cpu|mps|cuda|cuda:N] [--precision fp16|fp32]
                               [--endpoint URL] [--provider DRIVER_ID] [--credential-env NAME]
                               [--origin huggingface|custom|robomous]
visionset inference list                                 # SETUP names a cache that is not available
visionset inference show|update|delete NAME_OR_ID          # update: the model only while not set up
visionset inference size MODEL_ID --revision REV         # no --workspace; says what is already cached
visionset inference providers [--probe-devices]          # no --workspace: it opens none; the flag lists devices; CACHE is read offline
visionset inference download NAME_OR_ID [--repair]          # --repair: re-fetch damaged files only
visionset inference check-integrity NAME_OR_ID
visionset inference test-endpoint NAME_OR_ID             # http only: what it answers
visionset inference plan BATCH_ID CONNECTION [--geometry SHAPE]... [--task TASK] [--prompt KIND]
visionset inference propose JOB_ID ASSET_ID CONNECTION [--class CLASS]... [--geometry SHAPE]... [--class-geometry CLASS=SHAPES]... [--minimum-confidence FLOAT] [--class-minimum-confidence CLASS=FLOOR]... [--task TASK] [--prompt KIND] [--label-policy POLICY] [--segmenter NAME_OR_ID | --pose NAME_OR_ID | --pipeline FILE|-]
visionset inference pipeline validate FILE|- [--prompt KIND]   # runs no model; prints the pipeline id
visionset inference accept FILE|- [--only PROPOSAL_ID]... [--reviewed]
visionset settings                                       # no --workspace: version, tracking, executor
visionset server [--host] [--port 1-65535] [--reload]    # no --json; exit 1 if it cannot bind
visionset mcp                                            # stdio; no --json
```

## The cycle, as a script

```bash
WS=$(visionset init ./datasets/robots)
export VISIONSET_WORKSPACE="$WS"          # say it once; no command needs -w after this

visionset project create road-signs
visionset schema apply schema.json --project road-signs   # or: --class car --class truck:bbox
BATCH=$(visionset ingest ./incoming --project road-signs)

visionset batch approve "$BATCH" --jobs-of 100 --start
# …label in the app, or with `visionset annotation add` (`job mark` records progress only)…
visionset batch finish "$BATCH" --promote   # closes the jobs and the batch together

visionset release publish --tag v1.0 --project road-signs --split 0.7,0.15,0.15
visionset release verify v1.0 --project road-signs && \
  visionset export --project road-signs --release v1.0 --format coco --out ./out
```

[`examples/cli_end_to_end.sh`](../../examples/cli_end_to_end.sh) is that walk with its assertions
still in it, and it runs in CI on every change.

## Three exit codes, and no others

| | Meaning |
| --- | --- |
| **0** | the command did what it said |
| **1** | a domain refusal or any other failure - one sentence on stderr, no traceback - **or the answer is no** |
| **2** | a usage error, raised and formatted by Click itself |

One non-zero code for the whole `VisionSetError` family, rather than a table mapping each error to
its own. That is the deliberate difference from [the REST surface](api.md), where a client branches
on a machine-readable `code` because it is a program; a shell branches on zero versus non-zero, and
a person reads the sentence. A program that needs the code passes `--json`, and the refusal arrives
on stdout carrying it.

Where the kernel's own message names a Python API - `NotAWorkspace` ends in "use
`WorkspaceService.init` to create one" - the CLI adds a second line naming something a terminal can
actually do. It does not rewrite the kernel's sentence: bending a domain message toward one surface
is how the other surfaces end up with the wrong wording.

```
$ visionset server
Error: /tmp is not a VisionSet workspace (no visionset.db); use WorkspaceService.init to create one
Point at one with --workspace, or set VISIONSET_WORKSPACE.
$ echo $?
1
```

No failure prints a traceback; one names the install's own paths and tells a person less than a
sentence does. Anything outside `VisionSetError` - an unreadable directory, a destination that
cannot be created, a bug - is caught once, at the root command, and exits 1 like a refusal. Its
sentence never repeats the exception's text: a filesystem refusal says why and names only the
last component of the path (`Error: Permission denied: out`), and anything else names only the
kind of exception. Under `--json` it is the same document as a refusal, with `code` set to
`INTERNAL_ERROR` and `detail` `null`. Set `VISIONSET_DEBUG=1` to have the traceback printed on
stderr ahead of that sentence, for a bug report; stdout and the exit code stay the same.
`Ctrl-C` is not caught. Where a kernel call refuses with something outside that family
for a reason the command line can name - a `--split` whose fractions do not add up, a schema file
that is not JSON - the CLI catches it **before** the call and raises Click's own usage error, so
it lands at 2 with the real reason.

**Code 1 also means "the answer is no".** `visionset release verify` runs, finds damage, and exits 1
with one sentence naming it; nothing refused, and nothing about the command failed. That is what
`grep` and `diff` already mean by a non-zero exit, and it is the only way a script branches on the
result without parsing output:

```bash
visionset release verify v1.0 --project road-signs && ./train.sh
```

A malformed UUID is a **2**, not a 1 - Click's own type refuses it, and the request could not have
named anything. That is the same call [the REST surface](api.md#the-two-shapes-of-422) makes when it
answers 422 rather than 404. A *name* that matches nothing is a 1, because it could have.

## Stdout is data; stderr is everything a person reads

```bash
TOKEN=$(visionset token create --name ci)     # exactly the secret, nothing else
WS=$(visionset init ./datasets/robots)        # exactly the resolved workspace root
BATCH=$(visionset ingest ./incoming -p road)  # exactly the batch id
visionset token list | tail -n +2             # the rows without the header
```

A command whose result is one thing puts that one thing on stdout and everything else on stderr:
`init` the workspace root, `project create` the new id, `ingest` the batch id, `schema apply` the
new version number. The "shown once" warning, the per-file ingest report and every "created ..." line
go to stderr, so they survive the redirection that most needs them.

Every listing prints a header even with zero rows, so `tail -n +2` is stable, and **the first column
of the flow listings (`project`, `batch`, `job`, `release`, ...) is the id**, so `awk '{print $1}'`
is too. The listings of things that have no id - `recipe list`, `format list`, `target list`,
`inference providers` (a name), `token list` (a name) and `schema list` (the version) - lead with
what a person types to refer to the row:

```bash
visionset job list --batch "$BATCH" | tail -n +2 | awk '{print $1}'
```

That rule matters because a name may hold internal whitespace - `normalize_name` strips the outside
and deliberately preserves the middle - so a name-first column would break the moment somebody typed
`road signs east`. Use `--json` where a name-first listing has to be parsed; `token list --json` and
`token create --json` (which adds the `secret`) exist for that.

Every listing names its columns one at a time rather than dumping a model, for the reason
`token list` established: a field added to a domain model cannot leak into output nobody re-read.

Plain columns, never `rich.table`: box drawing pads to `$COLUMNS` and wraps, which makes output
width-dependent and neither testable nor `cut`-able.

## `--json`, and what it promises

Columns are for a person. `--json` is for a program, and it is available on every command that
prints anything:

```bash
visionset release list --project road-signs --json | jq '.items[] | .tag'
visionset batch list --project road-signs --json | jq '.items[] | select(.progress.unannotated > 0)'
```

The contract:

- **One JSON document per invocation**, on stdout, indented, with a trailing newline. Not
  JSON-lines - a listing is a single value, so a partial read is never mistaken for a whole one.
- **A listing is `{"items": [...], "total": n}`**, never a bare array, and an empty one is
  `{"items": [], "total": 0}` rather than an error. The same envelope, and the same argument for it,
  as [the REST API's](api.md#conventions).
- **A single resource or report is the bare object.**
- **A refusal is `{"error": {"code": ..., "message": ..., "detail": ...}}`** on stdout, still with
  exit 1 and the sentence on stderr. `code` and `detail` are exactly what
  [the REST API](api.md#the-full-table) answers for the same refusal - `detail.blockers` on
  `SCHEMA_CHANGE_WOULD_ORPHAN`, for one - and `detail` is `null` when there is none, so a script
  branches on the code instead of parsing stderr. A command that fails after it has already
  printed part of its output leaves that output in place, with the error document after it, so a
  script should check the exit code before parsing stdout.
- `--json` changes what stdout *is*. It does not silence stderr: a warning is still a warning.

**The shapes deliberately agree, key for key, with the REST API's**, so a script moves between
`curl | jq` and `visionset --json | jq` without relearning field names. That agreement is not a
convention anybody remembers — `tests/cli/test_json_contract.py` asserts, for each of the
thirty-six shapes it pairs, that the CLI's projection has exactly the wire model's fields *and*
that the wire model validates it, which catches a timestamp in the wrong format that a key
comparison would miss.

Two shapes have no REST counterpart, because no route publishes them, and the CLI defines them
first: `export`'s report (`release_id`, `format`, `directory`, `file_count`, `total_bytes`) and
`backfill-thumbnails`' (`project_id`, `examined`, `filled`, `missing`, `unreadable`).

Three fields are deliberately **never** published, in either surface: an asset's `uri` and a
source's `path`, which are absolute paths on this machine, and a batch's `asset_ids`, which for
fifty thousand frames must not travel on every read of its name. A source publishes `name` - the
last component of its path - instead.

## `--workspace` comes after the subcommand

`--workspace` / `-w` is declared on **each command**, not on the root callback, and that is a Click
fact rather than a preference. A group's parser stops at the first non-option token, so an option on
the callback would have to *precede* the subcommand - `visionset --workspace X token create --name
ci` would work and `visionset token create --name ci --workspace X` would fail with "No such
option". Nobody types the first one.

`--json` is per command for the identical reason, and so is every other option here. Thirteen
commands do without `--workspace`, each because it needs none:

- `visionset format list`, `visionset format matrix`, `visionset target list`,
  `visionset geometry list`, `visionset recipe operations` and `visionset recipe presets` read what
  is installed, which is a fact about the process.
- `visionset inference providers` reads the installed drivers too (and with `--probe-devices` the
  devices this machine has, without loading a model, downloading anything or opening a workspace).
- `visionset inference size` asks the publishing hub about a model that no row has to name yet.
- `visionset settings` shows the settings of the process.
- `visionset recipe replay` reads an export report.
- `visionset workspace restore` and `visionset workspace recover` take the directories they read and
  write as arguments.
- `visionset init` takes a positional `PATH`.

`visionset init` takes a path because it names where to *make* a workspace rather than which one to use — and for that reason it
never walks, never reads `$VISIONSET_WORKSPACE`, and never trades the directory you named for its
parent.

Which workspace a command lands in, when the flag is absent, is
[one rule shared by every surface](workspaces.md#which-workspace-when-nobody-said): the flag, then
`VISIONSET_WORKSPACE`, then the nearest workspace at or above the working directory, then the
working directory. **Only that third case walks upward.** A flag and an environment variable are
somebody *stating* which workspace, and trading a stated directory for its parent is how a
credential gets minted into the wrong one.

## `visionset init`

Creates a workspace, which every other command needs and none of them makes.

```
$ visionset init ./datasets/robots
Created workspace 'robots' at /home/you/datasets/robots.
/home/you/datasets/robots
Next: visionset token create --name <name>, then visionset server.
```

The root is the only thing on stdout, so `WS=$(visionset init ./robots)` is exactly the path - and
it is the *resolved* path, which is the useful answer when you typed `.`.

| | |
| --- | --- |
| `PATH` | Where to create it. Defaults to the working directory. Missing or empty are both fine; anything else is refused, so a typo cannot turn a home directory into a workspace. |
| `--name` | The workspace's name. Defaults to the directory's own. |

Creating one where a workspace already sits is refused too - the remedy is to use it, not to make a
second. Both refusals are one sentence at exit 1.

Deliberately **not** folded into `visionset server`, which would have to create a workspace when the
directory looked empty: that breaks "`init` creates, `open` never does" and means a mistyped path
silently becomes a new empty workspace instead of an error. See
[workspaces.md](workspaces.md#at-a-terminal).

## `visionset server`

Starts the server against the resolved workspace, serving the REST API at the root and the compiled
UI bundle at `/app`; `/` redirects to the app.

```
$ visionset server
VisionSet 0.4.0
  workspace   /home/you/datasets/robots
  UI and API  http://127.0.0.1:8000/
  browser     signed in automatically
  API clients visionset token create --name <name>
Press Ctrl+C to stop.
```

| Flag | Default | |
| --- | --- | --- |
| `--host` | `127.0.0.1` | Loopback, not `0.0.0.0`. VisionSet is local-first and tokens are minted by hand, so a default that exposed a freshly created - and therefore un-tokened - workspace to the local network would be a decision nobody made. Widening it stays safe: a browser is signed in automatically only when it is *on this machine*, so a LAN client still needs a token. See [auth.md](auth.md#the-browser-session). |
| `--port` | `8000` | Matches `docker/compose.yaml`. |
| `--reload` | off | Development. Restarts when the installed `visionset` package changes - **not** the working directory, which is uvicorn's own default and which here holds `node_modules/`, `.venv/`, and often the workspace itself. |
| `--workspace` | see above | |

**The workspace is resolved once, here, and then stated.** `create_app()` takes no parameters and
`--reload` runs the application in a separate worker process, so the answer reaches the server as
`VISIONSET_WORKSPACE` - which means this command applies the full four-branch precedence, including
the upward walk, and the server's own resolver then stops at branch 2 and cannot disagree.

**The workspace is opened and closed before uvicorn starts.** Not a check but a real open: it runs
the migration, so a workspace behind the current format is brought forward at a terminal that can
print one sentence and exit 1, rather than inside the first HTTP request as a 500 with an incident
id. That is also what makes "missing workspace produces a clear error, not a stack trace" true.

**The port is checked before uvicorn starts.** A port that is taken, or an address this machine
cannot bind, is one sentence and exit 1 - `Error: port 8000 on 127.0.0.1 is already in use; pass
--port.` - printed before the banner. Leaving the failed bind to uvicorn ended the process with
SIGSEGV (exit 139) on CPython 3.14.4, whatever extras were installed. The check releases the port
before uvicorn binds it, so a process that takes the port in between still reaches uvicorn's own
error.

**Ctrl+C is clean.** uvicorn owns the signal, and the application's lifespan stops the ingest worker
before closing the workspace - a run still in flight holds the store, so the order matters.

No browser is opened. That is the wrong thing on a headless box or over SSH, which is most of where
a dataset tool runs.

### The bundle, and when there is none

The compiled app ships inside the wheel as package data (`src/visionset/_static/`), so `pip install
visionset` needs no second download. A source checkout, or `pip install git+...`, has no app: the
bundle is a build artifact, made by `bash scripts/build_dist.sh` (or `pnpm -r build && pnpm
bundle:static` in a checkout you run in place). Without it the server still starts and logs one
line saying the app is not bundled; `/` and `/app/` answer a 404 page that says the same and points
at `/docs`, and the API and `/health` work normally. See
[api.md](api.md#where-the-ui-lives).

Why `/app` rather than `/`: the API already owns the root, so an app served from `/` could never
claim `/projects/abc` as one of its own client routes. See
[api.md](api.md#where-the-ui-lives).

## The flow commands

One command, one SDK call, with the rationale in the topic doc rather than here.

### `visionset project`

`create NAME [--description TEXT]` → `ProjectService.create`, which writes the project and its one
dataset in a single transaction. `list` → `ProjectService.list`. `update PROJECT [--name NAME]
[--description TEXT]` → `ProjectService.update`: a new name renames the dataset with it and keeps
the id, a name another project holds (ignoring case) or a blank one is refused with nothing
changed, and an empty description clears it. At least one of the two is required (exit 2).
`delete PROJECT [--yes]` → `ProjectService.delete`: it prints what goes (schema versions,
sources, assets, annotations, batches, jobs, preprocessing recipes, schema drafts, video imports,
tracks and frame occurrences, the dataset with its membership and change log, and every release,
published ones included; stored image bytes are shared by content hash and are kept) and asks
unless `--yes`. A declined prompt, or one nobody can answer because stdin is not a terminal,
refuses with `CONFIRMATION_REQUIRED` at exit 1 and deletes nothing. `--json` prints
`{"deleted": project}`.

`show PROJECT` → `ProjectService.get` and `preview`, the project `GET /projects/{id}` returns.
`dataset PROJECT` prints the project's one dataset, the id REST's `/projects/{id}/dataset` turns a
project into. `stats PROJECT` → `ProjectService.stats`: everything ingested, whatever its batch and
whether or not it was promoted, so it disagrees by design with `dataset stats`, which counts the
curated trunk. `progress PROJECT` → `JobService.project_progress`: the assets in each annotation
state across every batch, with every state present and zeros for a project with no batches. All
four take the name or id positionally and print, under `--json`, the document REST publishes.

Everything downstream takes `--project` / `-p`, which accepts **a name or an id**. A name matches
case-insensitively, the way the unique index compares. See
[projects.md](projects.md#at-a-terminal).

### `visionset schema`

`apply FILE --project P [--allow-destructive]` → `SchemaService.create_version`. The file is JSON
and is **the same document** `POST /projects/{id}/schema/versions` takes, with one leniency: a file
that still spells a class's shape as the old singular `"geometry": "bbox"` is read as `"geometries": ["bbox"]`,
where REST refuses the old key by name. `list --project P` →
`SchemaService.list_versions`; the last one is active. `show --project P [--version N]` →
`SchemaService.get_active`, or `get` with `--version`: one version in full. `compare FROM TO
--project P` → `SchemaService.compare`, the classified diff REST's `/compare` returns; the order
matters, and a version against itself is an empty, non-destructive diff. `preview FILE --project P` →
`SchemaService.preview`: reads the same file `apply` takes and says whether applying it would be
destructive and whether it would be refused for orphaning annotations, writing nothing. `blocking-assets FILE --project P [--limit N] [--offset N]` →
`SchemaService.blocking_assets`: reads the same JSON document as a *proposal* and lists the frames
whose annotations it would orphan - the remedy behind `apply`'s no-override refusal. `--json`
prints the REST page, `{items, total}`, with `total` every blocking frame; the order is stable, so
`--offset` pages safely.

Versions are 1..N and none of them changes, so `apply` always *adds* one. A change that removes or
narrows something is refused until `--allow-destructive`; one that would orphan existing annotations
has no override at all. See [schemas.md](schemas.md#at-a-terminal). `--description TEXT` is the
version's commit message, stored once and never editable, and `--provenance` takes the same two words
REST and MCP accept, defaulting to `curated`; it gates nothing.

`draft show|set|clear|publish --project P [--kind curated|annotation]` reach the schema version a
project is still writing - shared, and revision-stamped rather than owned, because the workspace has
no identities to own one. `--kind` defaults to `curated`; `annotation` is the draft the annotator's
add-a-class dialog accumulates into. `show` prints the draft and, when there is none, is refused with `SCHEMA_DRAFT_NOT_FOUND` (exit 1) - the code REST answers with a 404 and `get_schema_draft` returns, because "nothing started" is a typed answer on every surface, not a success with an empty body; `set FILE
[--note TEXT] [--revision N]` writes it whole from the same JSON shape `apply` reads, except that a
class here may be incomplete - a blank name or no geometry survives, and publishing is where that is
refused; `clear` throws it away, and clearing one that is not there is not an error - `--json` prints
`{"cleared": true|false}` to say which happened, as `clear_schema_draft` does, and a refusal (an unknown project) carries its code.

`set --based-on V` records the schema version the draft was seeded from, which is what lets a reader
see the draft is behind the active version. Unlike the classes and the note, an omitted `--based-on`
**keeps** the stored value, so a rewrite that does not mention it cannot erase that signal;
`--clear-based-on` records that the draft was seeded from none. REST and MCP `set_schema_draft`
treat an omitted `based_on` the same way.

**`publish` requires `--revision`**, as REST and MCP do: publishing is named, not assumed. A
revision the draft has moved past is refused and nothing is published - somebody wrote the draft
after you read it, so read it again with `show` and decide whether you still want to publish what is
there. `set` without `--revision` **creates**, and is *refused* against a draft that already exists -
a caller that never read a revision cannot be trusted to overwrite text it has not seen, and the
draft has no owner to ask instead.

`SchemaDraftService.publish` calls `create_version` exactly as `apply` does, so every refusal `apply`
can give, `draft publish` can give too, with the same `--allow-destructive` and the same orphan
refusal with no override. One refusal is its own: a class in the draft that never finished - a blank
name, no geometry, a select with no options - is refused there, named by its position. See
[schemas.md](schemas.md#drafts).

### `visionset ingest`

`DIRECTORY --project P [--batch-name NAME]` - **the one command that is two SDK calls**:
`SourceService.register_images` then `IngestService.ingest`. Registration is idempotent, so
re-running the same line registers once; content addressing means it also creates no asset it
created before, which is the remedy for an interrupted run. The batch id goes to stdout. A run
that finds nothing new creates **no batch** unless `--batch-name` asks for one, and a run that
read nothing never creates one: stdout is then empty, stderr says so, `--json` carries
`"batch_id": null`, and `--start` has nothing to start and says that too.

`--batch-id ID` adds the run to an existing draft batch of the project, which is how a second
source joins the first one's batch; it excludes `--batch-name` (giving both is a usage error, exit
2; the kernel refuses it too, and REST answers 422 `VALIDATION_ERROR`), and a batch of another project, an
unknown one or one past `draft` is refused before anything is read. `--source-name NAME` calls the
source that instead of its folder or file name.

`--group-label NAME` declares the run one capture group: every asset it creates carries the
label, so a release split with `--group-by group_label` keeps them in one fold. An asset the
project already held keeps the label it arrived with, none included; stderr counts those, and
`--json` carries `group_label` and `kept_other_label`. A blank label exits 1 with
`INVALID_NAME`. See [sources.md](sources.md#declaring-a-capture-group).

`--point-clouds FRAME` reads the directory as PCD and PLY scans instead, through
`SourceService.register_point_clouds`, each scan one point-cloud asset; `FRAME` is the axis
convention they are written in, `lidar_flu`, `camera_rdf` or `lidar_rfu` (see
[sources.md](sources.md#point-cloud-directories-and-their-frame)).

Every entry of the directory that did not become an asset is reported on stderr, and in
`failures` under `--json`, with a `kind`: `unsupported` (not an image, a video included - its
reason says to ingest the clip by itself), `corrupt` (an image whose bytes will not decode),
`unreadable` (the operating system would not open it) or `skipped` (a subdirectory, a broken
link or another entry that is not a regular file). The run carries on past each one.
`deduplicated` counts a repeat of a file already read in the same run as well as content the
project held before.

A directory behaves as above. A **regular video file** is decoded with the system FFmpeg 6.1 or
newer instead, through the same video-import session the browser uses:

```bash
visionset ingest ./drive.mp4 -p road-signs --fps 2 --start-seconds 10 --end-seconds 70 --scale 50
```

`--fps` (frames per second, default 1.0), `--start-seconds`, `--end-seconds` (the window; the end
defaults to the clip's end), `--range START:END` (repeatable, seconds, half-open, either end open;
beside `--fps`), `--range START:END@N` or `--count N` (exact sample counts; no `--fps`) and `--scale` (percent, 1-100, default 100) apply to a clip only, beside
`--batch-name`, `--group-label`, `--start` and `--json`. `--start` is the flag that approves and
starts the batch, which is why the window is spelled out. `--range` excludes the window, `--count`
excludes `--range` and `--fps`, and `@N` is on every range or none; the rules are in
[Several ranges, or exact counts](ingest.md#several-ranges-or-exact-counts). Stderr carries the frame count, the batch
and the decoder build; stdout carries the batch id alone. `--json` prints `import_id`, `source_id`,
`batch_id`, `frame_count`, `materializer`, `cancelled` and `overlap`. When the clip shares frames
with an earlier sequence source, stderr also names the sources and points at `release split-preview`;
see [Shared frames with earlier sources](ingest.md#shared-frames-with-earlier-sources). Ctrl-C stops at the next frame, aborts
the import and exits 1 with `Cancelled: ...`; a second Ctrl-C interrupts at once. A URL or protocol
spelling (`http:`, `pipe:`, `concat:`, `file:`) or a FIFO or device is a usage error (exit 2). With no
FFmpeg the ingest is refused with `VIDEO_DECODER_UNAVAILABLE` and the message says how to install
it. A video inside a directory is still not decoded. See
[Server-side video ingest](ingest.md#server-side-video-ingest).

The run is **synchronous**, and there is no `--resume`: polling needs a second process, which is
what `visionset server` and `GET /ingest-jobs/{id}` are for. Ctrl-C on a folder ingest records the
job `failed` and exits 1, and a further Ctrl-C is held off until that is written, so an interrupted
run is never left at `running`; run the line again, or resume the row over REST.

`--json` for a folder prints one document, the same one the MCP `ingest` tool answers
(`visionset.wire.ingest_outcome`): `source`, `ingest_job_id`, `state`, `batch_id`, `batch_name`,
`processed`, `total`, `created`, `deduplicated`, `group_label`, `kept_other_label`, `failed` and
`failures`. It replaces the earlier `job_id` key with `ingest_job_id` and adds the run row's
`state`, `batch_name`, `processed` and `total`. `--fps` must be positive, `--start-seconds` zero
or more, `--end-seconds` positive and `--scale` 1-100, the bounds REST and MCP apply; a value
outside them is a usage error (exit 2).

### `visionset import`

`FORMAT PATH --project P [--consent-lossy KIND]... [--dry-run]` - an external dataset with labels
in, one **approved** batch out: the images (or scans) are ingested by content, the dataset's classes become
schema version 1 when the project has none, and every label is written with `import` provenance.
Nothing is completed or promoted. `FORMAT` is an importer's name (`ultralytics`, `yolov5-yaml`,
`darknet`, `yolo-obb`, `dota`, `icdar2015`, `coco`, `coco-panoptic`, `segmentation-png`, `depth-tiff`, `kitti-depth`, `voc`, `labelme`, `createml`, `open-images`, `tfrecord`, `classification`, `classification-dir`, `openlane-2d`, `kitti`, `mot`, `cvat-images`, `cvat-video`, `nuscenes`); an unknown one is refused with the
importable formats listed. See [import.md](import.md).

A commit that would drop anything is refused with `IMPORT_NOT_CONSENTED` unless each kind of loss
is named by a `--consent-lossy` (`class`, `geometry`, `label`, `image`, `scan` or `attribute`); under
`--json` the refusal's `detail.losses` is the report. `--dry-run` takes the same arguments, writes
nothing, prints the report as columns (`KIND SUBJECT COUNT REASON`, the plan under `--json`) and
exits **1** when the same command without it would be refused, on `export --check`'s precedent.
The batch id goes to stdout; a re-run that finds nothing new creates no batch and prints none.

### `visionset calibration`

`show`, `set FILE` and `clear`, each with `--project P` and exactly one of `--source` and
`--asset` - the camera behind a source, or one asset's own override (see
[sources.md](sources.md#camera-calibration)). `FILE` is the calibration as JSON, the shape
`show --json` prints under `calibration` for a source and `override` for an asset; one that does
not parse is a usage error (exit 2). `set` replaces whole, and setting the identical calibration
again changes nothing. A calibration measured at a size other
than an asset it would apply to - including the source's, when `clear --asset` would fall back to
it - is refused with `CALIBRATION_RESOLUTION_MISMATCH`, and clearing
one that 3D labels still resolve to, or replacing it with a different one, with
`CALIBRATION_IN_USE` - for an asset, the one in effect, so a first override other than the
source calibration it inherits is refused too, as is `clear --asset` onto a different one.

### `visionset depth`

The one depth map an image asset carries: z-depth in metres on the asset's own pixel grid, with
non-finite pixels meaning no measurement (see
[the decision](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)).
`set FILE` reads VSDEPTH1 bytes (what `export` writes), a 32-bit float image such as a float TIFF
in metres, or a 16-bit integer image such as a PNG of counts, which needs `--scale` (metres per
count) and `--invalid-value` (the count meaning no measurement); either flag on metres is refused.
`--convention ray` says the values are distances along each pixel's ray, converted to z-depth
with the asset's calibration, its own or its source's, and refused with `CALIBRATION_MISSING`
without one. Each conversion is printed, and listed under `losses` with `--json`. Zero or a
negative distance is `DEPTH_MAP_INVALID`, a map of another size than the asset
`DEPTH_RESOLUTION_MISMATCH`, a scan `DEPTH_NOT_APPLICABLE`. `set` replaces any map the asset
carried and records it `imported`, or `measured` with `--measured`; `show` prints the origin.
`estimate CONNECTION` records the model's map `estimated`, and over a measured or imported map is
refused with `DEPTH_WOULD_REPLACE_SUPPLIED` unless `--replace-supplied` is passed. `clear` removes
a map, and clearing none is not an error. `export OUTPUT` never overwrites a file. A published
release keeps the map it froze either way; `release publish --exclude-estimated-depth` leaves
every estimated map out of the release.

### `visionset embed`

The SigLIP 2 vectors of a project's assets and confirmed regions, stored beside the asset (see
[the decision](architecture/decisions/dataset-embeddings-are-server-side-vectors-keyed-by-content.md)).
`run` takes `--batch ID` or one or more `--asset ID`, not both. It embeds the 2D regions of the
confirmed assets among them (`--regions`, the default), and with `--assets` each whole image too.
Only a person's confirmation makes a region eligible; a region with no pixels to crop is reported
`excluded` with `no_pixels`, and an asset nobody confirmed contributes no region. A vector already
stored under the same content, model and region rule is `reused`; the output is the counts, and
with `--json` the model identity and one outcome per subject. `--context-margin`, `--min-side`,
`--no-square` and `--mask-outside` set the region rule, which is part of each region's key.
`--device` is `cpu` by default; `--model` accepts only the curated `google/siglip2-base-patch16-224`.
The weights are read from the local Hugging Face cache only: a SigLIP inference connection must
exist first, and `visionset inference download CONNECTION` fetches the checkpoint. Without the
cached files the command is refused as not set up and nothing is stored.
`list` prints each vector an asset carries as `current` or `stale` under the model and region rule
given, the same flags as `run`; a stale vector stays stored. The commands print no vector values.
`search` → `VectorIndexService.search`: the dataset's images nearest one asset (`--asset`), or the
regions nearest one annotation's region (`--annotation`), by the subject's current stored vector
under the curated model; for an asset or annotation it runs no model and reads no weights, and it
changes nothing. `--release TAG`
searches a release's images (asset searches only), `--class`, `--geometry` and `--split` narrow the
candidates before ranking, and `--include-self` keeps the subject. It prints each hit's cosine score,
asset, annotation and occurrence, and a next cursor while there are more (see
[similarity search](quality.md#similarity-search)). `--text "two red cars"` searches by an English
description instead: the curated SigLIP 2 text tower encodes it once, into the space of the stored
image vectors, and it is never stored; `--regions` ranks region vectors instead of whole images. A
blank or over-long text, or one with a control or invisible character, exits 1 with
`TEXT_QUERY_INVALID`; weights not in the cache exit 1 with `INFERENCE_CONNECTION_NOT_SET_UP` (see
[text search](quality.md#text-search)).
`near-duplicates` → `QualityService.assess_near_duplicates`: the trunk's images sharing one
content digest, and groups of images (or, with `--regions`, regions) whose current stored vectors
under the curated model are at least `--threshold` in cosine pair by pair, with the pairs across
groups as bridges. `--release TAG` compares a release's images. It runs no model and deletes or
moves nothing (see [near duplicates](quality.md#near-duplicates)).

### `visionset source` and `visionset asset`

Read-only, and addressed with the project first: `source list PROJECT`, `source show PROJECT
SOURCE`, `asset list PROJECT`, `asset show PROJECT ASSET`, `asset batches PROJECT ASSET` and `asset releases PROJECT ASSET`. A
project is a name or an id; a source or asset is a UUID, and one that belongs to another project
is `SOURCE_NOT_FOUND` or `ASSET_NOT_FOUND`, never an empty answer. A source's `kind` says its
modality. `asset list` takes `--source ID`, `--limit` and `--offset`, in the REST order (newest
ingest first, stable inside a run); `--json` is the page or document the REST routes return, and
`asset batches` and `asset releases` answer an empty page for an asset in no batch or release.

`source ingest-profile ATTEMPT` and `source ingest-inputs ATTEMPT [--outcome O] [--limit N]
[--offset N]` read one ingest job or video import by its id, with `--json` on both. See
[profiling an attempt](ingest.md#profiling-an-attempt), and `batch profile` in
[profiling a batch](batches.md#profiling-a-batch).

`asset content`, `asset thumbnail` and `asset points` write bytes and **require `--output PATH`**.
They stream the stored bytes in chunks, replace the file atomically, and never change a
coordinate: `content` is the asset as ingested, `thumbnail` the cached JPEG (a missing one is
`THUMBNAIL_NOT_CACHED`; `backfill-thumbnails` fills it), and `points` the VSPC buffer
`GET .../points` returns, thinned to `--max-points`. `--output -` writes to stdout for a pipe and
is refused on a terminal or beside `--json`. With `--json` the result is `{path, bytes,
media_type, ...}`.

### `visionset batch`

`list --project P`, `assets BATCH [--job JOB] [--progress STATE]...`, then the one-way walk
`approve [--jobs-of N]` → `start` → `complete`, then `promote`. Each maps to the `BatchService` method of the same name, except `promote`, which is
`DatasetService.promote` - it takes a *batch* id and derives the dataset, which is why it lives here.

**Two of the walk's steps carry the next one as a flag.** `approve --start` approves and then
starts; `complete --promote` completes and then promotes; `ingest --start` ingests, approves as one
job, and starts. Each is the two commands it names, made one after the other, and nothing new
in the kernel: `start` requires only `approved`, and `promote` only `completed`, so the second
step is legal exactly when the first succeeded. The first step commits before the second is
attempted, and a refusal in the second prints the first step's line, then the refusal as the
single-step command would print it, then a line naming which step refused and the state the
batch is actually in - `The approve step refused; batch … is draft.` - so nothing has to be
guessed from the exit code. The commonest refusal is `ingest --start` into a project with no
schema, which leaves the draft the ingest made. Plain output prints both outcomes; `--json`
prints the batch document the walk ended on, except `complete --promote --json`, which prints
`{"batch": …, "promoted": …}` - the closed batch beside the page of assets that entered the
dataset. Stdout stays the batch id alone in every composed form, so `BATCH=$(visionset ingest
./incoming --project P --start)` hands the next command an open batch.

`pre-label BATCH_ID CONNECTION [--minimum-confidence FLOAT] [--replace-model-labels] [--geometry
SHAPE]... [--label-policy POLICY]` blocks and calls `visionset.inference.pre_label` inline because a terminal has no
dispatcher, once per open job of the batch: a run is over one job's assets, so the batch command
is a loop, each job announced by id on stderr and reported on its own line, with the total
`annotations_written` on stdout. A batch whose every job is finished says so and writes `0`.
Before the first job's first forward pass it names the classes it is about to ask for, the shape
or shapes what it finds will land as, and every class of the pinned schema it is leaving out with
the reason - a class the prompt omits labels nothing, and afterwards there is only the silence to
explain. `--label-policy` (`multi_label`, the default, or `single_label`) and the floor a run that only
classifies applies when `--minimum-confidence` is left out are in
[batches](batches.md#pre-labeling). `--class-minimum-confidence CLASS=FLOOR` (repeatable, on all
three `pre-label` commands and `inference propose`) gives one schema class a floor of its own; a floor is a cut on an
uncalibrated score, not a probability, and accepts nothing
([by class](batches.md#confidence-floors-by-class)). `--replace-model-labels` widens the run to frames a previous run labeled and nobody has
touched since, superseding those labels - except on an asset another batch, open or completed, holds
`annotated`, `review_pending` or `accepted`, or one already in the dataset, whose confirmed labels
are never replaced - and the summary then reads `, replaced K earlier model label(s)`. Any run adds
`, passed over P frame(s) confirmed in another batch` when it skipped any. `--geometry SHAPE`, repeated for several, writes only those of the shapes the model
produces - a model answering a box and a polygon for every region writes both unless told
otherwise - and a shape the model does not produce is refused before anything runs; omitted, the
run writes every shape the model produces. `--task` runs one of the tasks the model offers
(`detect`, `segment`, `classify`, ...) and `--prompt` says how the schema is asked: `text_detect`
sends class names as words, `class_list` names them from the model's closed class list, and
`unprompted` asks nothing. Omitted, the run asks as it always has. A task or prompt the model does
not offer is refused before a model loads, and `inference plan` with the same options prints
the plan the run will use. `inference plan` also answers for a draft or approved batch, so a
batch can be checked before approval; a draft's plan is provisional, uses the active schema
version and says so on stderr (`schema_pinned: false` under `--json`) - see
[batches.md](batches.md#pre-labeling). Progress and the summary are written to stderr; normal
stdout contains `annotations_written`.

**`--json` on any of the three pre-label commands prints one report document**, and prints it
even when nothing ran: `{"items": [...], "counts": {...}, "annotations_written": N, "stopped": bool}`.
Each item carries `batch_id`, `batch_name`, `job_id`, `status` (`completed`, `joined`, `failed`,
`cancelled` or `skipped`), `joined`, `run_id`, `error` (`code` and `message`, or `null`) and
`outcome` (the counters, including `regions_discarded` for unmappable model labels and regions in a
shape left out, and `regions_out_of_bounds` for mapped regions without overlap with a measured
asset; `null` for a job never run). Each outcome also carries `statistics` (per class: `annotations`, `geometries` and a `confidence`
summary with `known`, `unknown`, `minimum`, `maximum`, `mean`; `null` for a run recorded before
statistics existed), and the report adds a per-project `statistics` list, one entry per `project_id`
with the classes summed over its jobs, and `statistics_unavailable`, the jobs that recorded none.
Without `--json` a per-class table and a confidence line are written to stderr after the summary.
Confidence is the model's own score, not calibrated, and absent for some models. Progress is a
single updating line on a terminal and throttled milestone lines otherwise, always on stderr and
never on stdout. `counts` tallies the statuses, and a launch with no open job is
`items: []` with every count `0`. A job that **fails** is a line in the report, not an exception:
the report is still printed, the later jobs read `skipped`, the jobs before it keep what they
entered, and the command then exits `1` with the failure's message on stderr. Without `--json`
the same lines go to stderr and the total to stdout, except after a failure, when stdout stays empty.

The command asks the same way a live run of the job was asked or it is refused: a job that already
has a live run (from the browser, the API, an agent or another terminal) is **joined** when the
request is equivalent, waiting for it and reporting the item `joined`, and refused
`PRE_LABEL_RUN_CONFLICT` otherwise, before anything runs
([the rule](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).
An inline run is a row too, its `worker` naming this process.

`project pre-label PROJECT CONNECTION [--batch BATCH_ID]... [--minimum-confidence FLOAT]
[--geometry SHAPE]...` is the same run over every batch of the project that is open for
annotation - or exactly the `--batch` ids given - one after another and, within each, one open
job after another; every batch is announced and reported by name on stderr, with the total
`annotations_written` on stdout, and `--geometry` applies to all of them. The selection is refused
whole before the first forward pass: a batch outside the project, a named batch that is not open,
a project with no open batch, or a pin with no class a shape the run writes can be written as (the
message names the batch), or a live run of any selected job asked differently. `--json` prints
the report described under `batch pre-label`.

`list` shows, beside each batch's asset count, how many assets are `PRE_LABELED` (a model's labels
nobody has judged), `ANNOTATED` and `SETTLED`, so a pre-labeling run that worked is visible before
anybody opens the batch. `assets` is `BatchService.asset_page`: one row per asset with its id,
progress, job, annotation count and whether a bulk confirmation set its progress
(`BULK_CONFIRMED`), then a line on stderr counting the listed assets by progress; `--json` is the
same items as `GET /batches/{id}/assets`. `--progress`, repeated for several,
keeps only those states and `--job` only that job's assets, which is how a script finds the ids
`job mark` needs after a pre-label - `pre_labeled`, `skipped` and `review_pending` assets are not
offered by `job next`. A draft has no jobs, so either filter matches nothing there.

`--jobs-of N` is the `BySize` partition; with no flag the batch becomes one job. See
[batches.md](batches.md#at-a-terminal).

`create` starts a draft over chosen assets of a project (`--asset`, repeated; none gives an empty
draft), and `add-assets` / `remove-assets` edit a draft's membership: all or nothing, an id that is
not an asset of the batch's project refuses the whole call with `ASSET_NOT_FOUND`, and a batch past
`draft` is `BATCH_NOT_EDITABLE`. Removing takes the asset out of that batch alone; it stays in the
project, in every other batch and in the blob store. `show` is the batch with its schema pin,
progress counts and jobs (`--json` is the batch document plus `jobs`, as MCP's `get_batch`).
`rename` gives a batch a new name in any state and changes nothing else; names need not be unique, and
a blank, over-long or control-character name is `INVALID_NAME`. `--json` is `show`'s document.
`repin` moves an open batch's pin onto the active schema version: a narrowing version is refused
as `DESTRUCTIVE_SCHEMA_CHANGE` until `--allow-destructive`, and one that would orphan this batch's
annotations is `SCHEMA_CHANGE_WOULD_ORPHAN`, which no flag lifts.
`delete` removes the batch, its jobs and their progress, and permanently deletes its assets with
their annotations; an asset another batch or the dataset holds, or a release names, is kept
([the rule](batches.md#deleting-a-batch)). It states the numbers and asks first; `--yes` skips the question for scripts, and with no terminal
to ask on it deletes nothing. A `completed` batch is `BATCH_IMMUTABLE` with or without `--yes`.
`--json` of `delete` is `{"deleted": <the batch as it was>, "assets_deleted": N, "assets_kept": N,
"annotations_deleted": N}`, the numbers being what was actually deleted and kept. `assets --sort`, `--limit` and
`--offset` are `GET /batches/{id}/assets`'s: stored order by default, `confidence` lowest model
score first, and an offset past the end is an empty page with the full `total`.

### `visionset job`

`list --batch B`, `show JOB`, `assign JOB`, `next JOB [-n N]`, `progress JOB`, `start JOB`, `mark JOB ASSET --progress STATE`,
`confirm-pre-labeled JOB [--min-confidence FLOAT]`, `complete JOB`. Each is one `JobService` call.
`mark --help` lists the legal moves from each state, read off the kernel's table.

`show` is the job with the batch's state and pinned schema version and its progress counts
(`--json` is MCP's `get_job`). `assign JOB --assignee NAME` records who is working it and
`assign JOB --clear` removes the name; it is `JobService.assign`, legal in any state, and exactly one of
the two flags is required.

`confirm-pre-labeled` keeps a model's labels on every `pre_labeled` asset of the job in one
transaction, and **skips human review**: nobody looks at the assets. Each moves to `annotated`, never
`accepted`; its labels keep `provenance=model`, and `batch assets` shows it `BULK_CONFIRMED` until
its next move. `--min-confidence` leaves `pre_labeled` any asset with a model score below it or an
unscored model label. See
[jobs.md](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk).

`pre-label JOB_ID CONNECTION [--minimum-confidence FLOAT] [--replace-model-labels] [--geometry
SHAPE]...` is `batch pre-label`'s run over the one job named, on the same options and the same
inline execution, and it is what that command loops. A `completed` job is refused rather than
passed over - naming one job is a decision to run it. With `--json` it prints the same report, with
one item.

`cancel-pre-label JOB` stops the pre-labeling run under way on the job, whichever surface started
it - another terminal, an agent, the browser or the API - through `JobService.cancel_pre_label`. A
queued run is cancelled outright and a running one stops at an asset boundary within about half a second, so the frame in
flight lands or rolls back whole. A job with no live run is left as it is, and an unknown job is
`JOB_NOT_FOUND`. `--json` prints the job, the shape `complete --json` prints, with
`pre_label_run` showing the run. Ctrl-C on a running `pre-label` interrupts the command instead:
the frame in flight rolls back and the run reads `failed`. See
[batches.md](batches.md#pre-labeling) for what each surface can cancel.

`abandon-pre-label JOB --run RUN_ID --owner OWNER` settles a running pre-labeling run `failed`
when nobody can show its process is alive: `pre_label_run.owner_liveness` in `job list --json`
reads `unknown` (another machine, or a probe the platform refused) or `gone`. `--run` and
`--owner` are that run's `job_id` and `owner`, exactly as read. A run that settled, a newer
run or another owner is refused `PRE_LABEL_RUN_STALE`, and an owner provably running here
`PRE_LABEL_RUN_OWNER_ALIVE`; use `cancel-pre-label` for that one. It prints the run and its
owner and asks first. `--yes` skips the question, and declining, or a session that cannot answer,
refuses `CONFIRMATION_REQUIRED`. It kills nothing: the frames the run entered stay
`pre_labeled`, the row reads `failed` with `PRE_LABEL_RUN_ABANDONED`, and the next `pre-label`
resumes what is still unlabeled. Should the old run still be going, its next write is refused
and it stops. Supported for one workspace on one machine; see
[recovery.md](recovery.md#interrupted-work).

**`--progress annotated` records that somebody labeled an asset and writes no label.** Labels come
from `pre-label`, `inference accept` or `visionset annotation` below. A release published off a
batch driven only with these commands reports `annotation_count: 0`, and its manifest says so. See
[jobs.md](jobs.md#at-a-terminal).

### `visionset annotation`

`list JOB_ID ASSET_ID` prints the annotations on one asset of a job; read it first, because
`update` and `delete` address annotations by id. `add JOB_ID FILE` and `update JOB_ID FILE` read a
UTF-8 JSON array of annotations from a file, or from stdin when `FILE` is `-` (a terminal is
refused); `NaN` and `Infinity` are refused; the items are the ones
MCP's `add_annotations` and `update_annotations` take (`asset_id`, `label_class`, `geometry`,
`attributes`, `provenance`, `model_ref`, `confidence`, and on a new model label an optional
`suggested_by` naming the connection that suggested it, or `suggested_in_browser` for a model run
in the client's browser - see
[annotations.md](annotations.md#provenance-is-the-models-own-rule-not-the-services); an update item
is addressed by `id` and replaces the annotation whole, except that `provenance` must equal the
stored one and `model_ref` and `confidence` are kept from it - left out, or sent equal, never
changed, and its inference record is kept too). `delete JOB_ID ANNOTATION_ID...` removes the ids named.

These call the same `AnnotationService` as REST and MCP, so the rules are the service's: each label
is judged against the schema version the job's batch pinned (the pinned version comes back as
`schema_version` on every annotation), a label on an asset that was skipped, submitted or accepted
is refused as `ASSET_NOT_WRITABLE`, a completed job as `JOB_FINISHED`, and a batch that is not
`in_annotation` refuses every write. Those are the three write gates: batch state, asset progress
and job state.

`add` is for a person's or an agent's own deliberate labels. Unattended model output belongs to
`pre-label`, or to `inference propose` then `inference accept`, which record their own provenance
and review state. Without `--only`, `inference accept` leaves out the proposals the document lists
in `already_labeled`, says how many on stderr, and stores nothing (exit 0) when that is all of them;
`--only` stores one anyway. See
[proposing before writing](batches.md#proposing-before-writing).
Geometry is in the asset's own pixels, never normalized (metres, or the source's frame, for the 3D
shapes). Each command is one transaction, all or none. A malformed payload is a usage error (exit
2) naming the item, for example `1.geometry.bbox.width: Input should be greater than 0`; a refusal is exit 1, with the code and detail
under `--json`. `--json` prints `{items, total}`, or `{deleted}` for `delete`.

Two differences from MCP, both on purpose: a write does not start a `pending` job (the write gate
accepts one, and the CLI keeps `job start` explicit), so there is no `job_started`; and `delete`
asks for no confirmation, as the kernel, REST and MCP do not - taking a label off is the edit loop,
and a batch that is no longer `in_annotation` refuses it. `delete` removes only the ids it is
given; there is no "every annotation on an asset" form. The policy for every destructive operation
is in [surfaces.md](surfaces.md#destructive-operations).

### `visionset track`

A track follows one object through the frame occurrences of a video, image-sequence or point-cloud-sequence source (see
[annotations.md](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)). `occurrences` and `list` read a source's occurrences and
tracks, `occurrences --asset` an asset's occurrences in every source it sits in (identical bytes
imported into two sequences are one asset in both), `show` one track with its observations in position order, and `status --batch B` counts
its observations by the progress their assets hold in that batch: `OUTSIDE` is those the batch
does not hold, and `SETTLED` is yes only when the track has an observation, the batch holds every
one, and each is settled. `create` prints the new track's id; its class must be one the active
schema version declares.

Every other command names the job acting with `--job`, and passes the gates an annotation write
does against every observation it touches - a job carrying only some of a track's assets cannot
restructure it. `observe` attaches an annotation already drawn at the occurrence's asset, which
needs a canvas or a model, and refuses a `pre_labeled` asset with `ASSET_NOT_JUDGED` until a
person edits or confirms it; `start` creates a track of the annotation's class on the
occurrence's source and observes the annotation in one write, judging the class against the
batch's pinned version, so a refusal leaves no track behind; `unobserve` detaches one or several (all or none) and keeps the annotations; `set-class`
rewrites the track and every annotation it observes in one transaction; `merge` absorbs the
second track into the first; `split` moves the cut occurrence and every later one to a new track
and prints `{kept, created}` with `--json`. `delete` keeps the annotations unless
`--with-annotations` is given, and `--json` prints `{track_id, annotations_deleted}`; there is
no confirmation flag, as there is none for deleting an annotation.

### `visionset sequence`

Keyframe propagation: one object carried from labels a person confirmed (its keyframes) through
a range of a video or image sequence, by a model that opens a sequence session (see
[surfaces.md](surfaces.md#sequence-auto-labeling-on-the-cli-and-mcp)). The commands call
`visionset.inference.SequenceLabeling`, the contract REST and MCP call, and their `--json`
documents are the REST answers.

`propose` names the job acting, the connection, the source, the range and each seed as
`--seed OCCURRENCE_ID:ANNOTATION_ID`; `--direction` is required and has no default. It runs
inline, records its run under the id printed on stderr (`id` under `--json`), reports frames done
on stderr, and writes nothing to the dataset. A request refused before running exits 1 with its
code and records no run. `show` reads a run started by any surface; `cancel` stops one, queued or
running in another process, through the queue's own cancel. Ctrl-C during `propose` cancels its
own run; a second Ctrl-C interrupts it, settles the run `failed` and drops its proposals. A
connection that cannot run here is refused before any run is recorded. A cancelled run keeps the answered frames' proposals, and
`propose` then prints the run and exits 1.

`review` and `accept` take a `propose` or `show` `--json` document, or `-` for stdin, and the
proposals in it unchanged. `review` answers each proposal's `pending`, `accepted`, `rejected` or
`stale` status and writes nothing; `--rejected` ids are yours and never stored. `accept` stores
the document's proposals, or the `--only` ones, as reviewed labels, all or none; one already
stored counts in `already_accepted`. Neither is run by `propose`. An edited proposal or a document of
another job exits 1 with `PROPOSAL_MISMATCH`, one whose seed, pin, connection or frame moved since
with `PROPOSAL_STALE`, and an `--only` id not in the document exits 2.

### `visionset dataset`

The dataset is 1:1 with its project, so each command takes `--project` where REST takes a dataset
id. `quality` is described with `release quality` below. `remove-asset ASSET_ID --project P` →
`DatasetService.remove_asset`: membership only, so the asset, its annotations, its stored bytes
and every release that already holds it are untouched, and there is no prompt because nothing is
destroyed. It exits 0 whether or not the asset was a member and says which; `--json` prints
`{dataset_id, asset_id, removed}`. Re-promoting the batch puts the asset back. `changes --project
P [--limit N] [--offset N]` → `DatasetService.changes`, the append-only log oldest first, 100
entries a page by default and at most 1000; `--json` prints the same entries
`GET /datasets/{id}/changes` does, with `total` counting the whole log. See
[datasets.md](datasets.md#which-surface-reaches-curation). `show --project P` prints the dataset
and `stats --project P` counts what the trunk holds, per class, as `GET /datasets/{id}/stats` does.
`assets --project P [--limit N] [--offset N] [--name Q] [--label-class C]... [--release TAG]` →
`DatasetService.asset_page`: the trunk in promotion order, so a page read twice is the same page,
each member with its label summary, promotion and release tags; `total` counts the narrowed set and
an offset past the end is an empty page. `annotations ASSET_ID --project P` →
`DatasetService.annotations_for`: the **promoted** labels, never a batch's drafts (those are
`annotation list`); an asset the dataset does not hold is `ASSET_NOT_IN_DATASET`.
`embeddings --project P [--context-margin F] [--min-side N] [--no-square] [--mask-outside]` →
`QualityService.assess_embeddings`: which members carry current, stale or no vectors under the
curated model and the region rule named, and why each listed vector is stale; reads no weights and
changes nothing (see [quality.md](quality.md#embedding-evidence)).
`image-signals --project P [--min-short-edge N] [--max-aspect-ratio X] [--min-sharpness X]
[--min-brightness X] [--max-brightness X] [--max-clipped-fraction X] [--min-contrast X]` →
`QualityService.assess_image_signals`: blur, exposure and resolution signals for every image in the
trunk, each one `info` and never a defect (see [quality.md](quality.md#image-signals)). An omitted
threshold takes its default; one out of range exits 1 with `INVALID_IMAGE_SIGNAL_THRESHOLDS`.
`measure-images --project P [--limit N]` → `ImageMeasurementService.measure`: decodes the images
with no kept measurement and keeps each one, so signals and analytics answer without decoding.
Ctrl-C stops after the current image and keeps the rest; run it again to continue.
`image-measurements --project P` → `ImageMeasurementService.status`: how many are measured, reads
only (see [quality.md](quality.md#keeping-measurements)).
`outliers --project P [--kind asset|region] [--method lof|knn] [--k N] [--max-lof X]
[--max-knn-distance X] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]` →
`QualityService.assess_embedding_outliers`: the stored vectors of one kind unlike their neighbours
under the curated model, each flag `info` and never a defect; stale vectors are counted and never
judged, and too few or too many vectors flag nothing and say so in the status (see
[quality.md](quality.md#embedding-outliers)). It runs no model. An omitted parameter takes its
default; one out of range exits 1 with `INVALID_OUTLIER_PARAMETERS`.
`representativeness --project P [--kind asset|region] [--group-by none|label_class] [--k N] [--clusters N]
[--min-group-size N] [--coverage-radius X] [--seed N] [--context-margin F] [--min-side N]
[--no-square] [--mask-outside]` → `QualityService.assess_embedding_representativeness`: how unique
(mean distance to the k nearest vectors) and how representative (closeness to the medoid of a seeded
k-means cluster) the stored vectors of one kind are, per group, with each cluster's size, share and
medoid and the share of vectors covered. Every score is `info` and never a defect; stale vectors are
counted and never scored, members without a vector are counted as missing, and a group too small, or
more than 500 vectors, is not scored and says so in the status (see
[quality.md](quality.md#embedding-uniqueness-and-representativeness)). It runs no model. An omitted
parameter takes its default; one out of range, or `--group-by label_class` with `--kind asset`, exits 1
with `INVALID_REPRESENTATIVENESS_PARAMETERS`.
`projection --project P [--kind asset|region] [--method pca] [--limit N] [--k N] [--seed N]
[--min-per-class N] [--context-margin F] [--min-side N] [--no-square] [--mask-outside]` →
`QualityService.project_embeddings`: a two-dimensional PCA projection of the stored vectors of one
kind, each point with its asset, annotation and occurrence and class, so a selection maps back to
assets (`--kind asset`, where annotation and occurrence are null) or to region occurrences. More than `--limit` (at most 500) vectors are sampled by `--seed`, keeping
`--min-per-class` (default 1) of each region class. The report carries the sample, seed, method,
runtime versions, a `digest` that identifies a stale projection, and trustworthiness at `--k` with the
explained variance. 2D distance is not similarity, and nothing is changed; no model runs
(see [quality.md](quality.md#embedding-projection)). An unknown `--method`, or a parameter out of
range, exits 1 with `INVALID_PROJECTION_PARAMETERS`.
`subset --project P --budget N [--kind asset|region] [--method kcenter|facility] [--seed N]
[--min-per-class N] [--max-per-class N] [--context-margin F] [--min-side N] [--no-square]
[--mask-outside]` → `QualityService.preview_embedding_subset`: `budget` diverse stored vectors of one
kind, chosen by seeded farthest-first (`kcenter`, the default) or greedy facility location, each pick
with its rank, class, distance to the nearest earlier pick and reason, and the selection measured
against a seeded random and a class-stratified sample of the same size. For region vectors
`--min-per-class` (default 1) protects rare classes and `--max-per-class` caps one. It is a preview:
nothing is selected, moved, deleted or reassigned. Stale vectors are counted and never chosen, and
more than 500 vectors are not read (see [quality.md](quality.md#embedding-subsets)). It runs no
model. A constraint the vectors cannot satisfy, or a class constraint with `--kind asset`, exits 1
with `INVALID_SUBSET_PARAMETERS`.
`compare-vectors --project P [--release TAG]` → `VectorComparisonService.compare`: compares every two
current whole-image vectors of the trunk, or of a release, and keeps which are near-duplicates, so
`analytics query` answers `diversity` and `split_leakage` over more than 500 of them (see
[analytics.md](analytics.md#comparing-a-large-scopes-vectors)). Progress is noted on stderr. Ctrl-C
stops it, keeps nothing and exits 1; a second one interrupts at once. More than 10,000 vectors exits
1 with `EMBEDDING_INVALID`. Vectors already compared are not compared again.
`vector-comparison --project P [--release TAG]` → `VectorComparisonService.status`: how many vectors
there are and whether they are compared, reads only.
`refresh-analytics --project P` → `AnalyticsRefreshService.refresh`: computes the default analytics
answers that are not kept and keeps them all at once, with progress on stderr. Ctrl-C stops it, keeps
nothing and exits 1. `batch promote` refreshes nothing by itself.
`analytics-refresh --project P` → `AnalyticsRefreshService.status`: how many answers are kept, reads
only (see [analytics.md](analytics.md#stored-answers)).
`suspect-annotations --project P [--predictions FILE] [--min-confidence X] [--match-iou X]
[--geometry-iou X] [--duplicate-iou X]` → `QualityService.assess_suspect_annotations`: the trunk's
reviewed labels ranked by evidence that they may be wrong, each a suspicion and never a confirmed
error (see [quality.md](quality.md#suspect-annotations)). `FILE` is a JSON document
`{"predictions": [...]}` of predictions a model already made; without it only duplicates are
weighed. A threshold out of range exits 1 with `INVALID_SUSPICION_THRESHOLDS`; a prediction naming no
dataset asset or frame occurrence of one exits 1 with `ASSET_NOT_IN_DATASET`.
`missing-annotations --project P [--predictions FILE] [--min-confidence X] [--class-confidence CLASS=X]...
[--match-iou X] [--duplicate-iou X] [--region-cover X] [--min-area X]` →
`QualityService.assess_missing_annotations`: objects a model found that no label in the trunk
covers, each a suggestion and never written (see [quality.md](quality.md#missing-annotations)).
`FILE` is a JSON document `{"predictions": [...], "negatives": [...], "ignored": [...]}`; without it
nothing is suggested. A threshold out of range exits 1 with `INVALID_MISSING_THRESHOLDS`; a
`--class-confidence` that is not `CLASS=VALUE` is a usage error; a prediction or region naming no
dataset asset or frame occurrence of one exits 1 with `ASSET_NOT_IN_DATASET`.
`review-queue --project P [--evidence FILE] [--size N] [--seed N] [--uncertainty entropy|margin]
[--uncertainty-weight X] [--diversity-weight X] [--coverage-weight X] [--max-per-class N]
[--max-per-sequence N] [--reopen KEY]... [--reopen-all] [--vectors]` →
`QualityService.rank_review_queue`: the candidates in `FILE` ranked by uncertainty, diversity and
coverage for a person to review, never written (see [quality.md](quality.md#review-queues)). `FILE`
is `{"candidates": [...], "suspect": REPORT, "missing": REPORT, "reviewed": [...], "reopen": [...]}`;
without it nothing is queued. A parameter out of range exits 1 with
`INVALID_REVIEW_QUEUE_PARAMETERS`; an unreadable or invalid `FILE`, or a `--reopen` key that was not
reviewed, is a usage error; a candidate naming no dataset asset or frame occurrence of one exits 1
with `ASSET_NOT_IN_DATASET`.

### `visionset release` and `visionset export`

`release publish --tag T --project P [--split TRAIN,VAL,TEST] [--seed N] [--group-by group_label|sequence] [--block-size N] [--allow-unreviewed]` → `ReleaseService.publish`. Exit 1 with `RELEASE_HAS_UNREVIEWED_WORK` when an open batch has saved work on a dataset asset, or a batch emptied one and then skipped it or was deleted; finish and promote the batch, settle the emptied asset in a correction, or add `--allow-unreviewed` to snapshot it as it stands (see [datasets.md](datasets.md#what-a-release-sees-of-the-trunk)). Exit 1 with `RELEASE_HAS_DELETED_LABELS`, whatever the flag, when a member that had labels when an open batch began has none now (see [datasets.md](datasets.md#a-member-emptied-under-open-work)). `--seed`, `--group-by` and `--block-size` need `--split`; alone any is exit 2. `--group-by group_label` keeps every asset sharing an import's group label - a nuScenes scene - in one fold, and the fractions then count groups (see [releases.md](releases.md#keeping-a-group-in-one-fold)). `--group-by sequence` needs `--block-size N` (`VALIDATION_ERROR`, exit 1, without it) and keeps each block of N consecutive positions of a browser-imported clip or an imported sequence in one fold, so neighbouring frames meet across folds only at block boundaries; exit 1 with `SEQUENCE_SPLIT_REFUSED` when no asset sits in a sequence or the blocks leave a requested fold empty (see [releases.md](releases.md#keeping-a-sequences-neighbours-together)). A dataset whose assets carry no annotations still publishes, and
the command says so on stderr (`Warning: this release has no annotations`) — a warning, not a refusal.
When `--allow-unreviewed` lifted the guard, stderr also says how many assets the consent covered,
and `--json` carries the same count as `unreviewed_asset_count`.
`release show TAG --project P` prints one release. `release manifest TAG --project P [--output PATH]` streams the frozen manifest unparsed, so the bytes hash to `manifest_hash`: to stdout, or with `--output` to a file it refuses to overwrite, written whole or not at all. `release assignment TAG --project P` → `ReleaseService.assignment`, the asset ids of each fold; a release with no recipe is `NO_SPLIT_RECIPE`.
`release list --project P`, and `release verify TAG --project P`, whose **exit code is the answer**; `release quality TAG --project P [--format F | --target T]` and `dataset quality --project P` → `QualityService` (see [quality.md](quality.md)): text, or `--json` for the deterministic wire document; both exit 0 whenever the report was produced, whatever it found, and exit 1 only when the command itself fails (an unknown release, format or target; giving `--format` and `--target` together is a usage error, exit 2); `release split-report TAG --project P` → `ReleaseService.split_report`, the assets, units, groups (a `GROUPS` column, for a grouped recipe only) and annotations per class of each fold, the requested and actual share, the labels, assets and prevalence of each class in each fold with the imbalance, and the warnings (see [releases.md](releases.md#what-the-cut-came-to)); a `-` is unavailable, never zero, and stderr says why. `release publish --split` prints those warnings on stderr as `Warning: … [code]` in non-JSON mode only (with `--json`, call `split-report`) and still publishes. If computing them is refused (for instance `WORKSPACE_CORRUPT`), the release is
still committed and reported, stderr names the code, and the exit status is 1, because a check that
did not run is not a clean cut; any other failure is not swallowed. A release with no recipe makes
`split-report` exit 1 with `NO_SPLIT_RECIPE`.
`release split-leakage TAG --project P` → `QualityService.assess_split_leakage`: pairs of the release's assets in two different folds that may be one sample, each with every kind of evidence it holds (identical bytes, one sequence, clip or group label, or current stored image vectors of the curated model at least `--threshold` in cosine) and the fold pair, positions, group label and similarity behind it. Two assets of one fold are never listed. Findings rank by kind of evidence with no pages, so `--evidence near_duplicate` (repeatable for several kinds) lists near duplicates that many sequence findings would push past `--limit`. Clip positions come from the manifest under a sequence recipe and from the workspace otherwise, as `shared_sequence_status` says. It reads no weights and reassigns, deletes or moves nothing; a release published without a recipe exits 1 with `NO_SPLIT_RECIPE` (see [split leakage](quality.md#split-leakage)).
`release split-preview --project P --split TRAIN,VAL,TEST` takes the recipe options of `release publish` and no tag, builds the snapshot a publish would freeze through the same checks and prints what `split-report` would show for it, headed by a line saying nothing was stored. No release, blob, job, event or change-log entry is written, so it is for trying seeds, fractions and block sizes before one publish; `--json` gives the `SplitPreview` document. Whatever `release publish` refuses about the dataset it refuses here with the same code and exit 1 (`--allow-unreviewed` consents as it does there); an unused tag is not checked. The result is provisional, because a change to the dataset before the publish can change it (see [releases.md](releases.md#previewing-a-split)).
It ends with the evidence revision and a token, and `release split-preview-members TOKEN --project P` → `PreviewScopeService.split_members` lists the assets (default), occurrences or annotations behind a fold, a class or both, at most 200 a page; every page reads the whole dataset again, so use `--limit 200` on a large one. A token the dataset has moved past exits 1 with `ANALYTICS_SELECTION_STALE`, one of another dataset or kind with `ANALYTICS_TOKEN_INVALID`.

`export --project P --release TAG --target T|--format F --out DIR [--allow-lossy]` resolves the
target or the format through the plugin registry and hands the instance to `ReleaseService.export` -
the kernel is forbidden from finding a plugin itself. `--target` names the model the release will
train and resolves to the format that writes for it; `--format` names a format and addresses no
trainer. Exactly one of the two: both or neither is a usage error at exit 2. The two vocabularies are not aliases: `--format yolo26` is refused with `EXPORT_FORMAT_NOT_FOUND` whose message adds `'yolo26' is an export target, not a format. Use --target yolo26. It resolves to format 'ultralytics'.`, and `--target ultralytics` is refused with `EXPORT_TARGET_NOT_FOUND` saying it is an installed format and to use `--format ultralytics`. The correction is read from what is installed, appears only once the name has failed as the flag's own kind (a real `--format` is never redirected), changes the message and not the code, and is the same for `recipe assess` and `release quality`. Nothing is written after either refusal. `format list` says
which formats are installed, each with its direction (`export`, `import` or `both`; `nuscenes` is
`import`) and whether it is lossy, and `target list` which models can be trained on their output, each
with the format it resolves to; both take `--json`, whose shape is the wire's (`format list --json` lists the exporters only). `format matrix`
lists every installed exporter and importer once per direction, with the geometries it carries,
whether it is lossy and its verification status - the tests recorded for it and their kind (see
[formats.md](architecture/backend/formats.md#verification-matrix)); it takes `--json` too, and a
third-party format shows `no_recorded_evidence`. `--format yolo`, the
former name of `ultralytics`, is refused, and the refusal names `ultralytics`.

`--out` is resolved against the working directory and must lie outside the workspace; a directory
that already holds files is refused unless `--allow-non-empty`, one another export is writing into
is refused, and a release whose image blobs no longer match their hashes is refused before anything
is written. See
[releases.md](releases.md#the-destination-is-the-callers) for the full rules.

A release tag is **case-sensitive** where a project name is not: a tag is an identifier, not a label
somebody reads. `--allow-lossy` is a third gate word beside `--yes` and `--allow-destructive`, never
merged with either. See [releases.md](releases.md#at-a-terminal).

`--include-class NAME` and `--exclude-class NAME`, each repeatable and never both, write only some of
the release's classes, resolved against its frozen classes. The format is handed the retained classes
in their frozen order and numbers them by its own rules (the YOLO dialects contiguously from 0, COCO
from 1); the written vocabulary is authoritative. Every asset is handed to the format, and one left with
no label is written as a negative where the format writes negatives. A class left out by request is not
a loss and needs no `--allow-lossy`; a name the release does not declare, both flags together, a
selection that leaves no class, one that removes every label and a recipe balance target on a removed
class are refused with `INVALID_CLASS_SELECTION`, exit 1, before an output directory exists. `--check`
prints the `class_selection` it would apply; `--check --json` carries it as the top-level
`class_selection`, and an export's `--json` as `compatibility.class_selection`. See
[releases.md](releases.md#class-selection).

`--allow-lossy` is for losing annotations, geometry or task-relevant fields (attributes, tracks,
calibration, keypoint names, vertex visibility). A format that omits only `confidence`,
`provenance` or `groups` exports without it, and `--check` exits 0 while still naming them.

**`export --check` asks the question without committing to it.** It prints the per-class
compatibility report - one row per class: name, geometry, what happens to it, how many annotations
and assets, and why - and writes nothing. `--out` is not required under it; `--allow-lossy` is
accepted and does nothing, because consent has nothing to apply to and refusing the combination
would break the one property the flag was chosen for, that both invocations take the same arguments.

It is a flag rather than a `release compatibility` command because the arguments that decide the
answer are exactly `export`'s, and a second command would restate every one of them.

**It exits 1 when the answer is no**, on `release verify`'s precedent - the check ran, and it found
loss - using the same `EXIT_ANSWER_IS_NO`. The predicate is the one `ReleaseService.export` itself
gates on, `report.consent_required`, and **not** `compatible` alone: a lossy format asks for
consent over a release whose every class it can carry when the labels hold attributes, confidence,
provenance or another facet it does not write - none of which is a class - and the check names
them. A report with a `refusal` - the export would write none of
the release's labels, refused whatever the consent - exits 1 too, and prints that sentence. So:

```bash
visionset export --check -p road-signs --release v1.0 -f ultralytics && \
  visionset export -p road-signs --release v1.0 -f ultralytics --out ./out
```

means what it looks like. The table is on **stdout** and the summary on stderr, so `| cut` gets
classes and nothing else; `--json` prints `visionset.wire.export_compatibility`, the same document
the REST route and the MCP tool publish.

### `visionset curation view`

`curation view create NAME --project P --kind K` saves a [curation view](curation.md) over the
dataset trunk, or over a release with `--release TAG`. `--spec FILE` holds the rest of the spec
(filters, sort, thresholds, weights, seed and parameters) as JSON; anything it leaves out takes
the kind's default, and the stored spec is printed with every default written out. A query view
is computed by `curation view run`; `--frozen` computes it at once and keeps its ordered ids.
`show` reads a revision and its evidence and never recomputes; `status` records one item's
review status on the view and writes nothing else. `delete` asks unless `--yes`, and under
`--json` refuses with `CONFIRMATION_REQUIRED` rather than ask.

```bash
visionset curation view create low-confidence --project road-signs --kind review_queue --spec queue.json
visionset curation view run low-confidence --project road-signs
visionset curation view show low-confidence --project road-signs --status pending
```

### `visionset recipe`, and `export --recipe`

`recipe create NAME --project P` stores a [pre-processing recipe](preprocessing.md) under a name,
and `recipe list`, `recipe show NAME`, `recipe update NAME` and `recipe delete NAME` do what they
say; `--json` shapes are the wire's, and `recipe show --json` prints under `spec` exactly what
`--spec FILE` reads back. **Two ways to say what a recipe does, never both**: `--spec FILE` for
a script, or the flag form at a prompt - `--resize letterbox:640x640` (or `stretch`, `fill`,
`center_crop`; `--pad` for the grey),
`--augment hflip,brightness_contrast` (`--amount` for how far), `--variants 2`, `--target yolo11`.
Mixing the file with a flag, or giving neither, a file that is not JSON and a `--resize` that is
not `STRATEGY:WxH` are usage errors at exit 2. A spec the recipe grammar refuses, an unknown resize
strategy or augmentation, is the `VALIDATION_ERROR` REST and MCP answer for it, at exit 1 with the
rule named, because the domain decided it rather than the command line. `recipe update` replaces the spec whole and
takes `--rename`; `recipe delete` asks nothing, because every export that used the recipe kept
its own copy.

`--preset NAME` starts the flag form from a [ready-made recipe](preprocessing.md#presets) that
`recipe presets` lists (`--json` for the document `GET /recipe-presets` and `list_recipe_presets`
publish): its steps stand, `--resize` goes in front of them and `--variants` replaces its count;
`--augment` beside it is a usage error. `--balance uniform` or
`--balance class_target:car=500,person=300` [balances classes](preprocessing.md#balancing-classes),
with `--variants` the most one image gets and `--max-variants N` the most the export draws;
`--max-variants` without `--balance` or a target that is not `CLASS=N` is a usage error at exit 2;
an unknown policy, an unknown preset or a balance the recipe refuses is `VALIDATION_ERROR` at exit 1. `create`, `update` and `assess` all take the three.

`recipe operations` lists every augmentation a step can name, once per registered version, with
its parameters, semantics, loss and tasks; `--json` prints the document that
`GET /augmentation-operations` and the `list_augmentation_operations` tool publish. A step's `version`
and `params` are written with `--spec FILE`, and `recipe show --json` prints them back in the
shape `--spec` reads.

`recipe preview --project P --asset ID --output FILE` renders one asset through a spec as an
export would (`--spec FILE` or the flag form, `--variant N`, `--showcase`, `--target`) and writes
the image, at most 512 pixels on its longer side. Nothing is saved. `--json` prints the document
`POST /projects/{id}/preprocessing-preview` returns, with `image_base64` replaced by `path` and
`bytes`.

`recipe assess --project P --release TAG` (with `--target` or `--format`, exactly one, as for
`export`, and the same `--include-class` or `--exclude-class`, so the draft is judged over the retained
annotations only) judges a draft before it is saved: the spec comes from `--spec FILE` or the same flag
form, except that `--target` here addresses the export rather than recording the spec's own.
It prints every step's verdict per class and geometry, then the images the export would write -
source images, augmented variants, each fold's images, and the labels a cropping resize cuts away
or down, counted as the export counts the images the format reads - or the refusal the export
would answer with given `--allow-lossy`, and exits 1 then. A balancing recipe also prints each
class's train labels before and after, its target, and the classes with no train label to copy,
refused or not, on `export --check`'s
precedent. Nothing is saved or written. `--json` prints `visionset.wire.recipe_assessment`, the
document the REST route and the `assess_recipe` tool publish.

`export --recipe NAME` applies one: the recipe is resolved through the release's project, every
image is resized as it says, and augmented variants of the train-fold images are written beside
their sources. `--check` with a recipe also refuses now what the export would refuse -
augmentation over a release published without a split, or a step that cannot move a geometry
the release carries - at exit 1 with the reason. The human output adds one line naming the
source and augmented counts and says the variants are for the train fold only; `--json` carries them as `source_file_count` and
`augmented_file_count`, with the recipe under `preprocessing`.

Variants are written for the train fold only, so validation and test images stay as published and
measure the model on data it never saw. Take 120 source images split 95 train, 15 validation and 10
test, and `recipe create hflip-x2 --augment hflip --variants 1`: the export adds one variant for each
of the 95 train images, giving 190 train, 15 validation and 10 test, 215 images in all. The other 25
images get no variant. With `--balance`, `--variants` is the most one train image gets, so the
number of variants can be lower. A resize is not an augmentation and applies to every fold's base
images. `recipe assess` prints this arithmetic as an estimate before anything is written, and
`recipe operations` marks a parameter an operation never reads as "no effect on this operation":
`hflip` carries the shared `amount` parameter but ignores it, and is still applied to every
variant.

`recipe replay PATH` [replays](preprocessing.md#determinism-and-its-scope) an export's report:
`PATH` is the `visionset-export-report.json` an export wrote, or the directory holding it. It
opens no workspace. Every plan the report recorded is derived again from the report's own recipe
and compared, then the codec and drivers that wrote the export are compared with the installed
ones. The outcome is `match`, `environment_differs` (the same draws, under another Pillow or
driver, listed), `mismatch` (the plans or the recipe hash disagree, listed) or `unrecorded` (a
report from before plans were recorded, or an export without a recipe). It exits 1 on
`mismatch` only. A report from a newer VisionSet is refused with
`EXPORT_REPORT_VERSION_UNSUPPORTED` and a file that is not a report with
`EXPORT_REPORT_UNREADABLE`, both at exit 1. `--json` prints `visionset.wire.export_replay`, the
document the `replay_export_report` tool returns.

### `visionset backfill-thumbnails`

`--project P` → `IngestService.backfill_thumbnails`. Renders the previews of assets that have none -
a preview is a cache, not an identity, so an asset whose bytes will not render keeps a null one and
is reported here rather than having failed its ingest. Idempotent. Over REST the same pass is a
background job, `POST /projects/{id}/thumbnail-backfill-jobs`, whose `result` is this report. See
[ingest.md](ingest.md#the-backfill).

## `visionset workspace`

Backing up, verifying, restoring, checking and recovering a whole workspace. None of them opens
it, so none migrates it, and `backup`, `verify` and `check` find the workspace the way every command does
(`--workspace`, then `$VISIONSET_WORKSPACE`, then the walk up from the working directory).

| Command | Prints | Exit |
| --- | --- | --- |
| `workspace backup DEST` | the backup directory on stdout; `--json` the summary (`path`, `format_version`, `visionset_version`, `created_at`, `files`, `bytes`, `missing`, `missing_previews`) | 0, or 1 with `BACKUP_DESTINATION_REFUSED` when `DEST` holds anything or is inside the workspace |
| `workspace verify [PATH]` | findings on stderr; `--json` the report (`subject`, `ok`, `format_version`, `files_checked`, `missing`, `mismatched`, `unexpected`, `database`) | 0 when everything matches, **1 when anything does not** - the answer is the exit code, as for `release verify` |
| `workspace restore BACKUP DEST [--partial]` | the restored workspace on stdout; `--json` the summary (`path`, `format_version`, `files`, `bytes`, `migrates_on_open`, `missing`, `mismatched`, `missing_previews`) | 0, or 1 with `RESTORE_DESTINATION_REFUSED`, `BACKUP_VERIFICATION_FAILED` or `WORKSPACE_FORMAT_TOO_NEW` |
| `workspace check [PATH]` | whether this build opens it, on stderr; `--json` the report (`path`, `outcome`, `opens`, `format_version`, `latest_format_version`, `differences`, `repairs`, `blockers`, `refusal`) | 0 when the `outcome` is `current` or `upgradable`, **1 when it is `recoverable` or `refused`** |
| `workspace recover SOURCE DEST` | the recovered workspace on stdout; `--json` the summary (`path`, `source_format_version`, `format_version`, `repairs`, `files`, `bytes`) | 0, or 1 with `WORKSPACE_SCHEMA_MISMATCH` when it may not repair a difference, or when a drifted schema comes with another fault, such as a malformed workspace id, `WORKSPACE_RECOVERY_NOT_NEEDED` when `SOURCE` opens as it is, `RESTORE_DESTINATION_REFUSED`, or the refusal its markers or a missing or damaged blob give |

`backup` is safe beside a running server. `verify` takes a backup or a workspace, and defaults to
the workspace. `restore` writes only into a directory that does not exist or is empty, so it can
never overwrite a workspace: restore beside it, then swap. `check` never writes the workspace, and
`recover` never writes its source: it repairs a drifted schema in a new directory, within the limits
in [recovery.md](recovery.md#a-workspace-whose-schema-drifted). What is backed up and left out, and
the backup `open` takes on its own before a migration, are in
[workspaces.md](workspaces.md#backup-verify-and-restore).

```bash
visionset workspace backup /mnt/backups/road-signs-$(date +%F)
visionset workspace verify /mnt/backups/road-signs-2026-11-29 && echo intact
visionset workspace restore /mnt/backups/road-signs-2026-11-29 ./road-signs-restored
```

## `visionset token`

Issuing, listing and revoking per-workspace API tokens. Covered in full - including why only a
digest is stored, and why revocation does not free the name - in [auth.md](auth.md#at-a-terminal).

## `visionset inference`

Configuring where a model may be asked to predict, and fetching the weights a local connection
names. **`download` is the only command in this product that downloads a model, and it downloads
one only because you asked it to** - nothing else here reaches a network, and creating a
connection writes a row. It blocks, because there is no worker at a terminal to hand the work to,
and it needs the inference runtime that `visionset` installs by default; on a machine that
cannot run one you get the runtime's typed refusal before anything is fetched.
`providers` also prints this machine's runtime profile on stderr and a RUNTIME column per curated
model (`ok` or the refusal code a local run would get); `--json` carries the same under `runtime`.

Two commands beside it read rather than fetch. `size` says what a download would cost before
anybody agrees to it, from the hub's own file listing, and is the one command in this group that
opens no workspace — it asks about a published model rather than a configured row.
`check-integrity` re-reads a `ready` connection's weights in full and compares each digest
against the published one recorded at download, which is the question `download` cannot answer: a file already in the
cache is returned unread, so a truncated or rotted copy passes the completeness check for ever.
It removes nothing from the shared cache; damaged files are replaced only by
`download --repair` ([Repairing damaged files](inference.md#repairing-damaged-files)).
Its `--json` is `{connection_id, files_checked, bytes_read}`, the same document the MCP tool
answers and the REST background job records as its `result`.
`delete --json` prints `{"deleted": <the connection as it was>}`, as `delete_inference_connection` does, and
does not ask: without `--yes` it is refused with `CONFIRMATION_REQUIRED` and removes nothing, and an unknown
connection carries `INFERENCE_CONNECTION_NOT_FOUND`.

`test-endpoint` asks an `http` connection's endpoint what it answers — one request to the URL the
connection names — and records what the endpoint declared on the row. It prints the recorded
family: the capability name, or for an endpoint that declared offers their canonical spelling,
such as `detect/text_detect:bbox;segment/text_detect:polygon`; `--json` prints the connection,
with the offers under `offers`. A local connection is refused: there is no endpoint to ask.

`plan BATCH_ID CONNECTION` prints the plan a `batch pre-label` with the same `--geometry`,
`--task` and `--prompt` runs under, and runs no model. `propose JOB_ID ASSET_ID CONNECTION [--class CLASS]... [--class-geometry CLASS=SHAPE[,SHAPE]]...` asks
the model about one asset and prints what it would write - class, the model's own label,
confidence and shape, geometry in the asset's native pixels - and **writes nothing**. Its `--json`
document is what `accept FILE` (or `-` for stdin) reads back: every proposal in it, or only the
`--only` ids, stored in one write or not at all. Without `--reviewed` they land on an untouched
asset as `pre_labeled`, as a pre-label run writes them; `--reviewed` says a person looked, and
the asset lands `annotated`. A stored label is never replaced. An edited proposal is refused with
`PROPOSAL_MISMATCH`, one made against pixels, a schema pin or a model revision that has since
changed with `PROPOSAL_STALE`, and accepting the same document twice stores it once - while
the labels are still stored; see [proposing before writing](batches.md#proposing-before-writing)
for the edges. `--reviewed` is for the person who looked, never for a script acting on its own.

Covered in full, including the two kinds, where the weights land and why deleting a connection
never touches an annotation's provenance, in [inference.md](inference-model-reference.md#at-a-terminal).

### Device discovery

`visionset inference providers` never imports torch, so devices read `not probed`. With
`--probe-devices` (with or without `--json`) it imports torch and enumerates devices, loading no
model, downloading nothing and opening no workspace. It prints a `Detected devices` list such as
`cuda  (index 0; also cuda:0; NVIDIA GeForce RTX 4070; GPU-<uuid>; 11.6 GiB)`; the ids are
`cpu`, `cuda` (the same as `cuda:0`), `cuda:N` and `mps`. When `CUDA_VISIBLE_DEVICES` is set the
indexes are logical; match physical GPUs by UUID with `nvidia-smi -L`.

```bash
visionset inference providers --probe-devices
visionset inference create gpu-sam --type local --model ID --revision REV --device cuda:1 --precision fp16
```

In JSON the probe is the additive `runtime.device_probe`: `status`, `cuda_visible_devices` and
`devices` (`id`, `kind`, `index`, `name`, `memory_bytes`, `uuid`). `status` is
`not_probed` (the default, and always for REST and MCP, which never probe on their own),
`probed`, `no_accelerator` (only `cpu`), `runtime_not_installed`, `unsupported_platform` or
`probe_failed` (torch failed to import or the driver failed; `runtime.devices` is then null).

A detected device is not model readiness: admission, per-model device and precision limits and
the no-silent-CPU-fallback rule are unchanged, and a visible CPU never permits a model whose
policy needs an accelerator.

## `visionset settings`

What this process is configured with: the VisionSet version, the MLflow tracking status and the job
executor's values beside their defaults. Read-only, it opens no workspace, and `--json` prints the
same document as `GET /settings` and the `get_workspace_settings` MCP tool. It reports the
environment the command runs in: tracking is what this command's own runs would use, and the
executor values are what `visionset server` would start with from the same environment. No secret
is printed - see [experiment tracking](tracking.md#reading-the-status).

## `visionset mcp`

Starts the MCP server on stdio, serving this workspace to an agent. Tools covering
the whole cycle; [mcp.md](mcp.md) has the list, how to configure a client, and what a tool refusal
looks like.

```
visionset mcp [--workspace PATH]
```

Normally a client spawns it rather than a person running it. Like `server`, it resolves the workspace
with the full precedence and then **states** the answer in `VISIONSET_WORKSPACE`, so the server it
starts cannot disagree with it, and it opens the workspace first so that `NotAWorkspace` is one
sentence at exit 1 rather than a refusal inside the agent's first tool call.

The target is named as a module for a subprocess rather than imported, for the reason `server` names
uvicorn's app by import string - import-linter forbids `visionset.cli` importing `visionset.mcp`.
The subprocess inherits stdin and stdout, because those two streams *are* the transport, which is
also why this is the one command that prints **nothing at all** on stdout: a stray line would
corrupt the JSON-RPC stream before the first message.

The subprocess runs with `-P`, so the working directory is not on its import path. A client starts the server in a
project, which is not trusted input, and a `mcp/` or `visionset/` directory there would otherwise be imported in place of
the installed package. Empty and relative `PYTHONPATH` entries, which also mean the working directory, are dropped
from the child's environment.

## Surface differences

Use the comparison below to find which surface offers an operation.

### Not on the CLI

| Capability | Reachable over |
| --- | --- |
| Model-suggested bounds | REST |
| Ingest jobs, video imports, background-job cancellation, and the home summary | REST |

`background-job` only reads: it lists, shows (`--json` is `visionset.wire.background_job`, the fields `GET /background-jobs/{id}` answers) and downloads the archive of a succeeded job through the same path check as `GET /background-jobs/{id}/artifact` (`visionset.jobs.artifacts`), and cancels nothing (`job cancel-pre-label` stops a pre-labeling run, `sequence cancel` a sequence propose run). `track proposals` reads a run recorded by REST, MCP or the CLI; `track propose` records its run inline like MCP's `propose_tracks` and prints the run id (the `run_id` key under `--json`). The CLI does not expose the rest. `job mark` moves progress and writes no labels; labels are
written by `annotation` and `pre-label`.

### Not on REST or MCP

`init` and `token` (`create`, `list`, `revoke`) are CLI commands only. REST and MCP assume a
workspace and, for REST, a token issued from the CLI. `workspace backup`, `verify` and `restore`
are on the CLI and MCP and not on REST: they read and write directories on the machine that holds
the workspace.

Machine-local operations are CLI-and-MCP-only **by design**, because REST has no filesystem to
point at: `ingest` and `import` (a directory on this machine) and `export` (a destination
directory) have no REST route that takes a path; `import` has no REST equivalent yet. REST does the same work through uploaded sources and ingest jobs,
and through a release export job whose archive is downloaded. `backfill-thumbnails` takes only a
project, so REST has it too, as the background job `POST /projects/{id}/thumbnail-backfill-jobs`.

### Declared actions with no command

`--json` documents carry `allowed_actions`, which the kernel declares for every surface:

- `batch list --json` can list `repin`, `create_correction`, `edit_membership`, `rename` and
  `delete`; each is a command (`batch repin`, `batch correct`, `batch add-assets` /
  `remove-assets`, `batch rename`, `batch delete`).
- `job` documents list `start`, `pre_label` and `complete`; all three are commands.

MCP trims `start` from a pending job's `allowed_actions`, because it has no `start_job` tool: the
first write starts the job - see [mcp.md](mcp.md#actions-with-no-matching-tool).

### Names and shapes

`project create --json` prints the project alone, as REST does; the MCP tool `create_project`
returns `{project, dataset}`. `job next --count` (`-n`) is MCP's `count` and REST's `n`, all defaulting to 10. Parameter names are
per surface; see [mcp.md](mcp.md#per-surface-names-and-shapes).

## For contributors

Four private modules and one shared package carry everything a command needs:

| | |
| --- | --- |
| `cli/_errors.py` | the exit codes and `domain_errors()` |
| `cli/_workspace.py` | `WorkspaceOption` and `opened_workspace()` |
| `cli/_output.py` | `JsonOption`, the column formatter, `document()`, `note()` |
| `cli/_resolve.py` | `ProjectOption`; name-or-id resolution is the kernel's `ProjectService.resolve` |
| `visionset/wire/` | one hand-written projection per resource - **shared with the MCP surface**, which publishes the same shapes (see `docs/content/mcp.md`) |

A new command is a module beside them and one registration line in `cli/main.py` - groups by
`add_typer`, bare commands by `app.command("name")(fn)`, which is where they are registered rather
than at their definition site because a decorator there would import `main` and `main` imports them.
The signature ends `json_out: JsonOption = False, workspace: WorkspaceOption = None`, with
`workspace` **last**. Wrap every kernel call in `opened_workspace()` - it composes the open, the
close and the refusal, and it closes in a `finally` so no `visionset.db-wal` is left behind.

**A command maps to exactly one service call, and says so in its docstring when it does not.**
`ingest` is the only one that does not, and its module explains why.

**Never `model_dump()` a domain model into `--json`.** Write the projection in `visionset/wire/`
and add the pair to `tests/cli/test_json_contract.py`, which asserts key-for-key parity with the
REST wire model. That test may import both `visionset.wire` and `visionset.server` because `tests/`
is outside the package the independence contract governs - the packages themselves must not. A
projection added there is published by the CLI **and** by MCP, which is why it is a package of its
own rather than a private module under `cli/`.

**A bound the domain enforces with a pydantic `Field` has to be mirrored in the Typer option**, or
the refusal arrives as a traceback: a pydantic `ValidationError` and a bare `ValueError` are not
`VisionSetError`s and `domain_errors()` deliberately does not catch either. `--jobs-of` carries
`min=1`, and `--split` is parsed into a `SplitRecipe` inside a `try`.

Commands are tested through `typer.testing.CliRunner` against the real `visionset.cli.main:app`, with
`result.stdout` and `result.stderr` asserted separately. There is no `conftest.py` anywhere in this
repository; each module declares its own fixtures, including an autouse one that clears
`VISIONSET_WORKSPACE` so a developer with it exported gets CI's results. **Use
`monkeypatch.setenv(VAR, "")` if any command the module exercises can write `os.environ`, and
`delenv(VAR, raising=False)` otherwise** - `delenv` records no undo when the variable was already
absent, so a written one leaks into every later module. Only `server` writes it today.

**A test module's basename must be unique across the whole suite.** With no `__init__.py` anywhere,
pytest imports a test module under its bare basename, so `tests/cli/test_batches.py` beside
`tests/server/test_batches.py` is a collection error rather than two modules - which is why the CLI
ones are `test_<noun>_commands.py`. Private helpers are exempt: `tests/cli/_flow.py` and
`tests/server/_flow.py` coexist because they are imported by their full dotted path, which PEP 420
namespace packages resolve.

`tests/cli/_flow.py` walks the CLI up to a given rung *by invoking the CLI*, so the ladder is itself
under test on the way up. CI runs the complete workflow through the installed CLI in
`examples/cli_end_to_end.sh`.
