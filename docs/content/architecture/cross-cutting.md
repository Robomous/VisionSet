# Cross-cutting

These rules apply across VisionSet's Python SDK and its clients.

## The two machine-enforced boundaries

The checks below enforce the kernel and annotator boundaries. Keep both
boundaries intact when changing the code.

### Kernel purity

`visionset.kernel` never imports `visionset.server`, `visionset.cli`,
`visionset.mcp`, `visionset.formats`, `visionset.wire`, `visionset.jobs`,
`visionset.inference`, `visionset.preprocessing`, or `visionset.tracking`.
The same import contract forbids `fastapi`, `typer`, `mcp`, `uvicorn`, and `mlflow`.

- **Contract** - `[[tool.importlinter.contracts]]` in
  [`pyproject.toml`](../../../pyproject.toml), run by `uv run lint-imports`.
- **Second check** -
  [`tests/architecture/test_kernel_purity.py`](../../../tests/architecture/test_kernel_purity.py)
  imports the kernel in a fresh interpreter and inspects `sys.modules` for
  modules loaded during initialization.
- **Why it is drawn there** - [backend/kernel.md](backend/kernel.md).

### The headless annotator

`frontend/annotator/src/core/` never imports React and never reaches the DOM.

- **Three gates**, all run by `pnpm --filter @visionset/annotator lint`: ESLint
  `no-restricted-imports` and `no-restricted-globals` scoped to `src/core/`, plus
  `tsconfig.core.json` - a `noEmit` pass compiling the shipped engine with no DOM
  `lib` and no ambient `@types`, and the only one of the three that can see a DOM
  type in a *signature*.
- **Second check** -
  [`tests/scripts/annotator_boundary.test.mjs`](../../../tests/scripts/annotator_boundary.test.mjs)
  proves each gate fires by breaking it.
- **Why it is drawn there** - [frontend/annotator.md](frontend/annotator.md).

## The host boundary

Two rules run through every place a reusable package meets whatever embeds it - the
standalone application, or another host entirely.

> VisionSet OSS must provide a complete local adapter for every core VisionSet
> capability and must not require a Robomous service, cloud account, hosted identity
> provider, or managed storage service.

Video import is the clearest instance of it. Decoding happens in the browser
([`frontend/media`](frontend/media.md)), which needs nothing running anywhere: no external
transcoding service, no account to hold. A server-side ingest is a second, optional door: the
system's own FFmpeg, run as a subprocess by one adapter behind the `VideoDecoder` port, never
bundled and never installed by VisionSet ([the
decision](decisions/a-server-decoder-is-an-optional-system-program.md)). Without it the browser
import is still complete. `tests/scripts/no_server_video_decode.test.mjs` holds the negative side
of this - no code, image, workflow or dependency may name a decoder outside that one adapter
module, or a server-side decoding library - because a decoder reintroduced "just for one case" is a
decoder the OSS distribution now depends on. Its runtime counterpart,
`tests/architecture/test_no_server_video_decoder.py`, covers what a name cannot: in a fresh
interpreter it imports the whole distribution and asserts no decoder module is loaded and no
decoder program is started, however the name was assembled.

The local model runtime is the opposite case: a default dependency of the one distribution
wherever a supported stack exists, never an extra. It is kept honest by a compatibility decision
made once in `visionset.inference`, not in the kernel and not per surface: a request is assessed
and refused with a typed error before any download, load or enqueue
([the decision](decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md),
[the flow](backend/inference.md#the-runtime-compatibility-gate)).

> Reusable VisionSet packages declare ports; the standalone application and other
> hosts supply adapters.

`@visionset/ui-core` declares a required `VisionSetDataClient` and optional
runtimes for video import and browser inference. The standalone app supplies
the HTTP data client, connects the video materializer to a frame sink, and
adapts the browser inference engine to interactive suggestions. See
[UI core](frontend/ui-core.md) for the three ports and
[Media](frontend/media.md) for the separate decoder entrypoint.

## Validation has one owner

A check that decides whether a dataset may be published or exported is written once, where the
action is enforced. The [quality report](../quality.md) reads those verdicts and adds no rules of
its own: it calls the function publish uses for unreviewed work and for schema violations, `verify`
for media, `check_export` for export loss and `split_report` for the cut. What only the report
checks is labeled report-only, so a reader can tell a refusal from advice.

```mermaid
flowchart LR
    Publish["ReleaseService.publish"]
    Verify["verify"]
    Check["check_export"]
    Split["split_report"]
    Quality["QualityService"]
    Surfaces["REST, CLI, MCP"]

    Publish -->|guards| Quality
    Verify --> Quality
    Check --> Quality
    Split --> Quality
    Quality --> Surfaces
```

The report is read-only and never refuses; a surface only presents it.

## The capabilities contract

The kernel answers *what may be asked of this resource, right now*, and every
surface publishes that answer as `allowed_actions`. A client renders what the wire
declares and computes nothing.

```mermaid
flowchart LR
    Tables["domain tables\nBATCH_TRANSITIONS · BATCH_GATES\nASSET_PROGRESS_TRANSITIONS"]
    Cap["kernel/domain/capabilities.py\nbatch_actions · job_actions · asset_actions"]
    Wire["allowed_actions on the wire"]
    Client["a control, or none"]
    Service["the service gate"]

    Tables --> Cap
    Tables --> Service
    Cap --> Wire
    Wire --> Client
    Client -->|the call| Service
```

Both arrows into `Service` read the *same* tables, which is the whole point: a
declaration and a refusal cannot disagree, because neither is a second encoding of
the rule.

Two consequences follow, and both are load-bearing:

- **A client may not mirror a state table.** A hand-written `canSkip` reproduces
  one dimension and drops another, and the dropped dimension is invisible until a
  user meets it.
- **A declared action obliges every client to offer it.** So a name lands on the
  wire only in the same change as the route, the tool and the control that honour
  it. [`tests/architecture/test_capability_reachability.py`](../../../tests/architecture/test_capability_reachability.py)
  resolves every declared batch, job and asset action against the published OpenAPI
  document, and against the CLI commands and MCP tools the surface coverage table offers.

The authority is
[`kernel/domain/capabilities.py`](../../../src/visionset/kernel/domain/capabilities.py).
The `ui-capabilities` skill states what a client must do with it — the antipatterns this
contract exists to remove, and how a refusal has to surface.

## The batch lifecycle, at a glance

Three state machines, and they do not cascade - each is derived separately.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> draft
    draft --> approved: approve — freezes membership, pins the schema, creates jobs
    approved --> in_annotation: start
    in_annotation --> completed: complete — derived, once every job is settled
    completed --> [*]
```

An asset inside one has its own six states:

```mermaid
stateDiagram-v2
    direction LR
    unannotated --> pre_labeled: a model wrote, nobody judged
    unannotated --> annotated
    unannotated --> skipped
    pre_labeled --> annotated
    pre_labeled --> unannotated
    pre_labeled --> skipped
    annotated --> review_pending: submit_for_review
    annotated --> skipped
    annotated --> unannotated
    annotated --> pre_labeled: an acceptance undone
    skipped --> unannotated
    review_pending --> accepted: accept
    review_pending --> annotated: return_to_annotator
    accepted --> [*]
```

`pre_labeled` is where an unattended model write lands, and it is deliberately writable but
**not promotable**: labels no person has judged must not reach the trunk when the batch
completes. [`annotations.md`](../annotations.md) has the edge table and which door writes each.

And a job runs `pending → in_progress → completed`.

The trap worth knowing before touching any of it: **a job completing does not
complete its batch.** `BatchService` derives that separately, so the ordinary
state of a finished job is *inside an open batch* - which is why writes are gated
on the job as well as on the batch, and why `asset_actions` reads all three
dimensions.

There is no route back from `completed`, at any level. Correcting finished work is
a new batch, not a reopened one.

A correction reaches a release only through the trunk, and an older release never moves:

```mermaid
sequenceDiagram
    participant P as Person
    participant B as Correction batch
    participant T as Trunk
    participant R as ReleaseService

    P->>R: publish v1
    R-->>P: manifest frozen
    P->>B: create_correction, approve, start
    P->>B: edit or delete a label
    B->>T: label changes at once (live projection)
    P->>R: publish v2
    R-->>P: refused while the batch holds saved work (RELEASE_HAS_UNREVIEWED_WORK)
    P->>B: complete
    P->>R: publish v2
    R-->>P: new manifest; v1 manifest unchanged
    P->>R: publish v1 again
    R-->>P: refused (RELEASE_TAG_TAKEN)
```

[`batches.md`](../batches.md#what-the-trunk-projects-one-set-per-asset-never-one-per-round) states the projection and [`releases.md`](../releases.md) what a release freezes.

The model is **settled**, and not re-litigated in an implementation task.
[`docs/content/batches.md`](../batches.md) and [`docs/content/jobs.md`](../jobs.md) are the
behavioural pages; [`annotations.md`](../annotations.md) covers what a write may do to an
asset's progress, and [`datasets.md`](../datasets.md) what leaves a completed batch. The
`dataset-lifecycle-safety` skill carries the short list of invariants an agent has to hold
in mind while touching any of it.
