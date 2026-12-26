# @visionset/browser-inference

[`frontend/browser-inference/`](../../../../frontend/browser-inference/) runs model graphs in
the browser. It owns a persistent worker, ONNX Runtime Web, and a model layer that can execute a
caller-supplied graph for each model it has a definition for - EfficientSAM-Ti, MobileSAM and
EfficientViT-SAM-L0, listed with the registry's other models in
[the inference page](../../inference-model-reference.md#browser-models-and-their-status). No weights ship with the package, it offers
no UI, and it has no knowledge that VisionSet exists.

The package depends on ONNX Runtime Web. Its root entrypoint can be imported
independently of the VisionSet workspace and any UI framework.

It is `private` and not published to npm. The app bundles it, and the bundle, with the ONNX Runtime
WebAssembly files and their notices, ships in the wheel; its API carries no compatibility promise
outside this repository.

## What it is not

It does not implement `VisionSetBrowserInferenceRuntime`, the optional port
[`ui-core` declares](ui-core.md) for a host that can suggest on this device. That interface
belongs to `ui-core`, so implementing it here would mean this package depending on the package
that is supposed to be *injected with* runtimes - the dependency arrow pointing backwards
through the seam it exists to serve. A host that holds both adapts one to the other, which is
what [host composition](../decisions/browser-inference-is-host-injected.md) is for.

The OSS app composes that adapter at its host boundary. **A package existing is still not the
product offering a browser target:** the app supplies verified graph bytes of a model its catalog lists (an admission verdict of pending is shown, not hidden) and adapts
the resulting runtime to `ui-core`; this package neither discovers models nor decides which
ones VisionSet trusts. Another host can omit browser inference or provide a different
implementation of the same optional port.

## Core and adapter are two entrypoints, for the same reason as media

```mermaid
flowchart TB
    subgraph Core[". — core, framework- and browser-free"]
        Caps["capabilities\ncapabilitiesOf · executionProvidersFor"]
        Errors["InferenceRuntimeError\na closed code union"]
        Client["the pending-operation table\nids · cancellation · disposal"]
    end

    subgraph Adapter["./browser — a separate subpath export"]
        Create["createInferenceRuntime\nreadEnvironment · browserSupports"]
        Worker["worker.js\nthe only file that imports ONNX Runtime"]
        Assets["ort/\nthe WASM artifacts, copied at build time"]
    end

    Create --> Core
    Create --> Worker
    Worker --> Assets
```

`package.json` declares `"."` → `dist/index.js` and `"./browser"` → `dist/browser/index.js`.
The split is the same one [`media`](media.md) makes and it buys the same property: importing
the root entrypoint is safe to evaluate anywhere, plain Node included. It is enforced three
ways rather than intended - `tsconfig.json` gives core `lib: ["ES2022"]` with no `"DOM"`, the
package's ESLint config bans the browser host globals under `src/` outside `src/browser/`, and
[`scripts/verify_npm_packages.sh`](../../../../scripts/verify_npm_packages.sh) imports the
packed tarball's core entry in real Node, where touching a browser global throws rather than
merely type-checking.

Even in the adapter, no browser global is read at module scope. `readEnvironment()` reads them
when called; the `Worker` is constructed inside `createInferenceRuntime()`.

## A model layer sits on the same split

`PromptableSegmentationRuntime` - `ready`, `prepareImage`, `suggest`, `dispose` - is a second core
type alongside `BrowserInferenceRuntime`, exported from the root entrypoint next to `EFFICIENT_SAM_TI`'s
frozen constants. Its implementation, `createEfficientSamRuntime()`, lives only in `./browser`
and shares `startWorker()` with `createInferenceRuntime()`: the same capability read, the same
worker construction, the same synchronous refusals. Only the facade differs - one speaks graph
ids and tensors, the other speaks points and masks.

There are two calls because the model is two graphs of very different cost. `prepareImage` runs
the encoder once per image and keeps its output - the embedding - inside the worker; it is never
returned to the caller and never crosses the boundary again. `suggest` runs only the decoder,
against that kept embedding, for every point after the first. Keeping the embedding worker-side
is what makes a refinement cheap instead of a second full run of the expensive graph, and what
that costs and forbids is recorded in
[the image embedding stays in the worker](../decisions/the-image-embedding-stays-in-the-worker.md).
Embeddings are the only tensors the worker keeps: what the decoder answers with - the candidate
masks and their scores - belongs to the one `suggest` that asked for it and is released before
that call returns, so a long session of refinements retains its embeddings rather than a set of
full-size mask planes per click. `dispose()` ends the runtime the same way
`BrowserInferenceRuntime`'s does.

### A bounded embedding cache

By default the worker holds one prepared image at a time. Preparing a second supersedes the first:
the handle a caller still holds for the old image stops answering, and a `suggest` against it
fails with `image-superseded` rather than silently describing the new image.

A host that steps through several frames can give the runtime a byte budget,
`embeddingCacheBytes`, when it creates it. The worker then keeps embeddings up to that budget,
for the frames a caller moves back and forth between:

| Rule | What it means |
| --- | --- |
| Key | `prepareImage(image, { key: { assetDigest, preprocessing } })`. `assetDigest` names the asset's content; `preprocessing` names how the caller derived the pixels from it (decode, resize, orientation). Each is a string of 1 to 512 characters, or the call fails with `prompt-rejected` before anything is posted. |
| Model revision | Not a caller string. The cache belongs to the graph pair that is loaded, and is emptied when that pair is loaded again or released, so an embedding never outlives the model that produced it. |
| Hit | A keyed prepare whose key is cached does not run the encoder and names the same embedding as before. A hit whose image has a different width or height fails with `prompt-rejected` and changes nothing; the key is the caller's claim, and size is the one part of it the worker checks. An unkeyed prepare never hits. |
| Bound | The total of the retained embeddings' byte lengths stays within the budget, except that the newest embedding is always kept. A budget of `0`, the default, is the one-slot behaviour above. A budget that is not a non-negative safe integer throws `RangeError` before any worker starts. |
| Eviction | Least recently used first. A prepare, a hit and a `suggest` each count as a use, so the same sequence of calls always evicts the same embeddings. An evicted embedding is disposed straight away, and every handle that named it fails with `image-superseded`. |
| Occurrences | Never part of the key, and never sent to the worker. Each `prepareImage` call returns its own handle, so two occurrences of one asset (two frames, two batches) are two handles that share one embedding. The caller keeps the occurrence a handle belongs to. |
| Cancellation | A prepare cancelled after it encoded drops the embedding it made. A cancelled prepare that was a hit drops nothing, because other handles still name that embedding. |

Choosing the budget is the host's decision. An EfficientSAM-Ti embedding is 4 MiB, so 32 MiB keeps
eight frames. The budget bounds the embeddings only: the loaded sessions, WebAssembly memory and
GPU buffers are outside it.

EfficientSAM-Ti takes at most six points because its decoder graph does. A prompt over that limit
is refused outright rather than trimmed to the first six: trimming would answer a prompt the
caller never sent, with nothing to tell them their later points were dropped.

A prompt with even one negative point is refused for a sharper reason than the count.
EfficientSAM-Ti defines no negative point at all: its prompt encoder assigns a learned type
embedding to labels `-1`, `1`, `2` and `3`, and nothing to `0`, the label original SAM uses for a
background click. A point sent as a negative therefore carries no polarity information into the
graph, and the model has no way to express exclusion. Measured on the exported graph, such a
point *expanded* the mask rather than carving a hole in it, landing within 0.24% of what the same
point does labelled positive (a one-time measurement on one exported graph and one image, recorded when the
rule was written; no script or test reproduces the figure, and `efficientSam.spec.ts` asserts only the refusal) - which is evidence that the behaviour is not exclusion, not
evidence that `0` means positive. The model defines no meaning for it either way, so a prompt
carrying one is refused rather than answered with something that is not what was asked for.
`PointPrompt.negative` stays on the shared type regardless, as the seam a future model with an
actual background class reads from.

That refusal is a real limit on what this model can stand in for, and it is worth stating plainly
rather than leaving to be discovered. VisionSet's server-side `point_suggest` interaction is
defined in terms of positive *and* negative points; EfficientSAM-Ti supports positive points and
multi-positive refinement only. The browser target therefore supports adding foreground points only. Its executor
reports unsupported prompts through the same error path as other refused requests.

`prompt-rejected` is not only a prompt code: `prepareImage` raises it the same way for an image
with a non-positive or non-integer width or height, or a byte count that does not match
`width * height * 3` — a malformed image is something this model cannot be expressed to run on,
for the same reason an over-long or negatively-pointed prompt is not.

The decoder answers with several candidate masks and one confidence score per candidate;
`suggest` keeps only the highest-scoring one. What it returns is a raw binary mask - one byte per
pixel, `0` or `1` - not a polygon, a bounding box, or any other application geometry. Turning a
mask into geometry a batch schema accepts happens the same way regardless of which runtime
produced it, and does not happen here.

Neither graph's bytes live in this package. `createEfficientSamRuntime()` takes `encoder` and
`decoder` as caller-supplied `Uint8Array`s and transfers them into the worker; where a host gets
them is the host's problem. The graphs this repository tests against are produced by
[`scripts/browser_models/efficientsam/`](../../../../scripts/browser_models/efficientsam/), which
exports EfficientSAM-Ti's encoder and decoder from the pinned upstream checkpoint and checks the
exported graph against the eager PyTorch reference it came from.

## Sequence sessions

`createSam21SequenceRuntime()` starts a worker that carries seeded objects through an ordered run of
frames, on the five graphs [`scripts/browser_models/sam21/`](../../../../scripts/browser_models/sam21/)
exports. **It is a runtime contract, not a product feature.** No graphs ship or are published, the
app does not use it. Mask quality against the server was
[measured in an evaluation script](temporal-onnx-browser-evaluation.md#mask-quality-against-the-server-driver),
and a test here holds this code to the same graph inputs as that script's loop, over fake graphs. The
real graphs have been through this worker
[in a benchmark](temporal-onnx-browser-evaluation.md#a-long-sequence-in-the-package-worker), which no CI
job runs.

```ts
const session = await runtime.openSession({ width, height, frameCount, seeds });
for await (const { frame, objects, completed, total } of session.propagate(frameAt, { signal })) { … }
await session.updateSeeds(corrected); // then propagate again
await session.close();
```

| Rule | What it means |
| --- | --- |
| Session | `openSession` answers with a session that has an `id`. A runtime has at most one open session; opening another supersedes it and releases its memory. |
| Seeds | Each object has an id and one seeded frame: points (at least one positive, negatives allowed), a box, or a mask of the frame's size. Coordinates are the frame's pixels. A seed that cannot be used fails with `prompt-rejected`, and leaves an open session as it was. |
| Frames | The runtime asks `frameAt(index)` for one frame at a time and copies its pixels to the worker. The worker keeps no frame. |
| Order | Forward from the earliest seeded frame to the last frame, then backward from the latest seeded frame to the first. Each object is answered exactly once per frame. A frame between two seeded ones is asked for and encoded twice, with different objects in each answer. |
| Progress | One result per step, with `completed` out of `total`. There is no separate progress message. |
| Result | `sessionId`, `revision`, `frame`, and per object a binary mask and `objectScore`, the model's raw logit, which is not a probability. An object that is not found has an empty mask. |
| Updating seeds | `updateSeeds` replaces all of them, raises `revision` by one, ends the run in progress and forgets its memory. The next `propagate` starts from the first step and encodes every frame again. Two refusals are found only by the worker: a mask too small to survive the resize to the model's resolution, and seeds that need more than `maxMemoryBytes`. When `openSession` is given either, no session opens and the previous one is already gone; when `updateSeeds` is, the session has no seeds until the next update. |
| Superseded | A run ended by another session, new seeds, another `propagate` or `close` fails with `session-superseded`, even if a step's answer had already reached the page. Only a result already being handed to the caller at that moment can still arrive. |
| Cancellation | Aborting `signal` fails the run with `cancelled` at once, even if `frameAt` never answers. The worker stops before the next graph, since a graph that has started cannot be interrupted. The session stays open, and a new run starts from the first step. |
| Memory | Per object, the worker keeps only the memories and pointers a later step can still select, so what it holds does not grow with the length of the clip. Each result says how much that is, as `memoryBytes`. |
| Loading | `loaded()` settles once all five graphs are loaded and [have each run once](#the-load-probe). If that fails, every `openSession` fails with the same error. |
| Release | `close` resolves once the worker has let the memory go. A step that fails or is cancelled while the worker runs it releases it too; a run stopped between steps keeps it until the next run, `updateSeeds`, `close` or `openSession`. `dispose()` ends everything. |

The app offers no browser target for sequences, because no tracking model for the browser is
published. The tracking forms [show it disabled](ui-core.md#choosing-where-a-model-runs). Why the memory never leaves the worker is
recorded in
[the sequence memory stays in the worker](../decisions/the-sequence-memory-stays-in-the-worker.md).

### Limits

`createSam21SequenceRuntime({ …, limits })` takes any of three limits; one left out keeps its value
from `DEFAULT_SEQUENCE_LIMITS`. Each is a positive safe integer, or the factory throws `RangeError`
before any worker starts. A sequence over a limit fails with `budget-exceeded`, before any of its
frames is asked for, and the message names the limit, what was needed and what to change. Nothing is
trimmed to fit.

| Limit | Default | Checked |
| --- | --- | --- |
| `maxFrames` | 300, the server's own limit for one propagation | On the page. The open session is left as it was. |
| `maxFramePixels` | 16,777,216 (4096 by 4096) | On the page, the same way. Copying a frame that size takes 48 MiB, and making one mask of it takes another 80 MiB for a moment. |
| `maxMemoryBytes` | 512 MiB | In the worker, which learns from the probe how large the graphs' own answers are. It walks the whole run with the rule that decides what is released, so the peak it checks is exact. |

`maxMemoryBytes` covers what the worker keeps for a session from one step to the next. For the
SAM 2.1 Hiera-Tiny graphs that is 1 MiB per memory, 1 KiB per pointer and 4 MiB per mask seed; a point
or box seed is a few bytes. An object seeded far from both ends of a clip keeps up to 12 memories and
30 pointers, so the default holds 31 such objects seeded by a mask, or 42 seeded by a box.

It does not cover the loaded graphs, ONNX Runtime's WebAssembly memory, GPU buffers, or what a step
allocates and frees, none of which the browser lets this package bound. **They are far larger than the
budget:** in [the benchmark](temporal-onnx-browser-evaluation.md#a-long-sequence-in-the-package-worker) a
session that held 12 MiB ran in a browser holding 7.4 GiB of GPU memory. Running out of those shows up
as `graph-load-failed`, `graph-not-runnable`, `runtime-execution-failed` or `device-lost`.

### The load probe

[Creating a session does not prove that a graph runs](temporal-onnx-browser-evaluation.md#sam-21-hiera-tiny-fp16-diffusionstudio),
so loading ends by running each graph once, on a blank frame and on what the graph before it answered. A
graph that throws, answers without an output it should have, or answers with a number that is not finite
fails the load with `graph-not-runnable`, and everything loaded is released. It costs about one tracked
frame, which on WebAssembly is seconds. It shows that the graphs run, not that they are fast
enough or that their masks are right.

The promptable models have no probe: their first `prepareImage` and `suggest` are what shows it.

## The worker is persistent

One worker per runtime handle, from `createInferenceRuntime()` to `dispose()`, carrying every
loaded graph for that whole span. `media` terminates its worker after each operation; this one
must not, because everything expensive about inference is state that lives *between* operations
- a loaded session, and later an image embedding a second click reuses.

That inversion, and the three obligations it creates, are recorded in
[the inference worker is persistent](../decisions/the-inference-worker-is-persistent.md). The
shortest of them is also the most load-bearing: **every asynchronous request carries an
operation id, and a reply whose id is not in the pending table is dropped.** Cancellation
safety, late-reply safety and post-disposal safety are all that one rule seen from different
angles.

A runtime operation id is not the annotator's suggestion serial. One protects routing, the
other protects what is on screen, and a correctly routed answer can still be stale.

Because a persistent worker outlives any one operation, and operation ids are never reused,
the worker cannot afford to remember a `cancel` forever. It tracks only the ids it still owns -
queued or running - and a `cancel` for anything else, including one that raced a `result` the
worker already sent, is ignored rather than recorded. The other half of the same bound is that
every way out of an operation releases both records: a run that was cancelled while ONNX Runtime
was working and *then* failed reaches none of the checks that would otherwise clear the marker,
so the release happens on the way out rather than on the paths that happen to look.

## Execution policy

The runtime chooses execution providers from a policy and a capability reading, and hands the
list to ONNX Runtime:

| Policy | Providers | What a caller may conclude |
| --- | --- | --- |
| `prefer-webgpu` *(default)* | `webgpu`, `wasm` | that it ran. **Not** where - ONNX Runtime falls back per operator, silently and correctly. |
| `require-webgpu` | `webgpu` | that WebGPU ran, or that it refused. This is the only configuration under which "WebGPU executed" is a checkable claim. |
| `wasm-only` | `wasm` | that it ran on the CPU, deterministically. |

Capability detection is a pure function over an injected record of environment facts, not a
cached singleton, so every branch is reachable from a test. It reports what *appears available*
and deliberately claims no more: `hasWebGpu` means `navigator.gpu` exists. It does not mean an
adapter can be acquired, a device will be granted, or a given model will run. Offering a
control on the strength of a stronger reading is exactly the failure
[a connection is not a browser](../decisions/a-connection-is-not-a-browser.md) exists to
prevent, one layer down.

The policy is not the app's choice to make freely. The app reads the providers an artifact's manifest
records as verified and derives the policy from them; a request outside that set is refused with
`unverified-execution-provider`. EfficientSAM-Ti records both `wasm` and `webgpu`, each from its own
run ([browser execution evidence](../../inference-model-reference.md#browser-execution-evidence)).

A sequence runtime takes only `require-webgpu`, its default, or `wasm-only`, and `prefer-webgpu` throws
`RangeError`. When a browser has no adapter, ONNX Runtime answers `prefer-webgpu` by moving to
WebAssembly without telling anyone, and
[there a tracked frame takes 7 to 17 seconds](temporal-onnx-browser-evaluation.md#latency-with-a-growing-memory-bank).

**No runtime changes provider by itself, and none sends anything to a server.** A failure is reported
and the host decides: start another runtime with `wasm-only`, or ask a server through its own client.
An ESLint rule bans `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `WebTransport` and
`sendBeacon` under `src/`. The only thing the package loads is ONNX Runtime's own files.

Where WebGPU is the only provider allowed, the worker asks for an adapter before it creates a session,
and fails with `webgpu-unavailable` when there is none, rather than blaming the graph.

WASM works without cross-origin isolation. When `crossOriginIsolated` is false the runtime uses
a single WASM thread - slower, and correct. No COOP/COEP headers are added anywhere in
VisionSet for this.

There is no WebGL path. WebNN is out of scope.

Sequence models, whose graphs carry memory from frame to frame, have
[their own session contract](#sequence-sessions).
Whether published SAM 2.1 and EdgeTAM video exports run on this pinned ONNX Runtime Web, on
which provider, and what is still unproven is recorded in
[Temporal ONNX graphs in the browser](temporal-onnx-browser-evaluation.md). The repository has its
own SAM 2.1 Hiera-Tiny export with a parity check, in
[`scripts/browser_models/sam21/`](../../../../scripts/browser_models/sam21/), and
[its masks were compared with the server's](temporal-onnx-browser-evaluation.md#mask-quality-against-the-server-driver);
this package ships none of its graphs.

## Failure has a vocabulary

`InferenceRuntimeError` carries a `code` from a closed union - `unsupported-runtime`,
`worker-initialization-failed`, `worker-crashed`, `webgpu-unavailable`, `graph-load-failed`,
`runtime-execution-failed`, `prompt-rejected`, `image-superseded`, `session-superseded`,
`budget-exceeded`, `graph-not-runnable`, `device-lost`, `cancelled`, `disposed` - and preserves the original exception as
`cause`. ONNX Runtime's own message text is diagnostics, never the contract: a caller switches
on `code`, a developer reads `cause`. Codes cross the worker boundary as strings and are rebuilt
on the main thread, so a caller cannot tell which side failed, which is the point.

`worker-initialization-failed` and `worker-crashed` are both terminal, and for the same reason:
each names a failure this worker cannot come back from. A `configure` operation answering with
an ordinary error reply, or the browser `Worker` itself emitting an `error` event, moves the
runtime into a permanent failed state - every operation still pending rejects with that same
error, the worker is stopped, and every later `loadGraph()`/`run()` rejects with it immediately
and posts nothing. There is no automatic worker restart; recreating one is a caller decision,
made with a fresh `createInferenceRuntime()` call, not something this package does silently.

`device-lost` is terminal in the same way. The worker watches the GPU device ONNX Runtime uses, for
every runtime here and under any policy that allows WebGPU. When the device goes, the run in progress
fails with this code even if ONNX Runtime would never have answered it, and so does everything asked
later; a loss while nothing runs is reported by the next operation. Every loaded graph went with the
device, so a host that wants to go on starts a new runtime.

`ready()` is the exception, and deliberately so: it reports what initialization decided, not
whether the runtime is usable now. A runtime that configured successfully and crashed an hour
later still resolves `ready()` with the providers it agreed on, while `loadGraph()` and `run()`
reject. There is no health-probe API, because the operations already are one - a call that would
fail rejects immediately rather than hanging.

## Build output

`tsup` emits `dist/index.js`, `dist/browser/index.js` and `dist/browser/worker.js`, and a build
step copies ONNX Runtime's WebAssembly artifacts into `dist/browser/ort/`. The worker is spawned
one way only:

```ts
new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
```

No `blob:`, no `data:`, no `eval`, no source strings, no remote code - a host's content-security
policy must not be the thing that breaks this. ONNX Runtime's JavaScript is bundled into the
worker rather than left as a bare specifier, because a module worker gets no import map from the
document that started it; the same reasoning is written out for `media` in
[`THIRD-PARTY-NOTICES.md`](../../../../THIRD-PARTY-NOTICES.md), which also records what
redistributing ONNX Runtime owes.

That the *packed tarball* still works - worker present, WASM artifacts beside it, core entry
importable in Node - is asserted by `verify_npm_packages.sh` on the packed bytes, not on the
workspace `dist/` a symlink would resolve.

## How it is proved

Two suites, because two claims need different evidence. `pnpm --filter
@visionset/browser-inference test` drives the whole correlation table from Node against a
controllable channel: out-of-order replies, concurrent operations, cancellation, a late reply
for a cancelled id, disposal settling everything. `pnpm --filter @visionset/browser-inference
test:browser` runs the **built** worker in a real Chromium against a generated single-node ONNX
graph, and asserts exact arithmetic.

The real EfficientSAM-Ti graphs are covered by `efficientSam.spec.ts` and by `browserSuggestion.spec.ts`
in the app, but both skip when `model-artifacts/efficientsam-ti/` is absent. That directory is git-ignored
and no CI job builds it, so CI exercises the runtime on the generated graph and not the model. Setting
`VISIONSET_REQUIRE_BROWSER_MODELS=1` turns the skip into a failure for a run that has the artifacts.

`efficientSamWebgpu.spec.ts` is the WebGPU half of the real-graph evidence. It needs a real
adapter, which headless Chromium lacks unless `VISIONSET_WEBGPU=1` adds the launch flags; it skips
without one and `VISIONSET_REQUIRE_WEBGPU=1` turns the skip into a failure. Under `require-webgpu` it
compares the answers with the Python reference and with the WebAssembly run, and repeats cancellation,
supersession and disposal on the GPU path.

The fixture is emitted by a small protobuf writer rather than committed as a `.onnx`, so a
reviewer can read what the model is.
