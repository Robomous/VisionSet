# @visionset/ui-core

[`frontend/ui-core/`](../../../../frontend/ui-core/) is where the product's UI
actually lives: the design system, the domain screens, and the generated contract
they read data against. Everything except routing and the transport itself.

## The layers inside it

```mermaid
flowchart TB
    Screens["screens/ + annotator/\nthe domain surfaces"]
    Patterns["patterns/\nasync states, back link, class fields, data display,\nproject/ — the Overview's project components"]
    Primitives["@robomous/ui-core\nthe design system: Button, Dialog, Select, DataTable, Tabs, Badge…"]
    Data["data/\nport, VisionSetDataProvider, check, refusals"]
    Generated["generated/\napi.ts + checks.ts — from openapi.json"]
    Tokens["styles.css + tokens.ts\nthe @theme block"]

    Screens --> Patterns
    Screens --> Primitives
    Screens --> Data
    Data --> Generated
    Primitives --> Tokens
    Patterns --> Primitives
```

## Navigation arrives as a callback

This package imports **no router**. A screen that reached for `useNavigate` would
only work inside a `react-router` tree, which is a dependency the future
enterprise UI has no reason to share. So every destination is a prop -
`onOpenProject`, `onOpenGallery`, `onBack` - and [the app](app.md) turns each into
a URL. (`onOpenGallery` is the annotator's name for "show me this batch": it is the back
arrow's and *Correct this batch*'s destination, which the app points at the batch's panel
on the Overview. The name is older than the page it once meant.)

The same rule runs the other way and is worth stating because it decides a lot of
small questions: a host that cannot honour a control **passes no callback and gets
no control**, rather than a dead one.

## A second host-injected runtime, for browser video import

`data/port.ts` is not the only seam a host satisfies. `media/port.ts` declares
`VisionSetMediaRuntime` - a `VideoMaterializer` that decodes a file into frames and a
`createFrameSink` that says where those frames go - and `VisionSetMediaProvider` /
`useMediaRuntime()` carry it the same way `VisionSetDataProvider` / `useApiClient()`
carry the data client. The package depends on `@visionset/media`'s **root
entrypoint only**: it knows the shape of a materializer and a sink, never which
concrete materializer decodes a file or which transport a `FrameSink` writes to. It
never imports `@visionset/media/mediabunny`, the Mediabunny-backed browser adapter -
that choice, like the transport behind `VisionSetDataClient`, belongs to whichever
package composes the application (see [app.md](app.md)).

Unlike the data client, this runtime is optional, and the reason is the same rule
already stated above: **a host that cannot honour a control passes no callback and
gets no control.** Browser video import is a capability some hosts will not offer at
all - a build running somewhere `VideoDecoder` does not exist, or a host with its own
upload path entirely - so `useMediaRuntime()` answers absence as a plain, renderable
`null` rather than throwing. That is deliberately different from `useApiClient()`,
which throws on a missing client because every screen in this package assumes a data
client exists; no screen here has an equivalent unconditional assumption about video
import, so there is exactly one hook, nullable, and no second
`useOptionalMediaRuntime` beside it.

`tests/scripts/ui_core_boundary.test.mjs` holds the never-import half of this the same
way it holds the `fetch` boundary below: it now also refuses a `@visionset/media/mediabunny`
import, value or type, anywhere in this package's shipped source.

## A third host-injected runtime, for suggesting on this device

`inference/browserPort.ts` declares `VisionSetBrowserInferenceRuntime`. Its
provider injects the host runtime and `useBrowserInferenceRuntime()` returns
`null` when a host omits it. The standalone app adapts
`@visionset/browser-inference` in `data/browserInference/BrowserInferenceRuntime.ts`
and supplies it from `OssSession.tsx`.

The port is small, and it is an *execution* contract rather than a catalog: the two
required members - `listTargets` and `executorFor` - are only about asking a model that can
already answer. Those added since are optional, which is what let them arrive without
breaking a host implementing the older interface: `modelCatalog?`, what this host can fetch,
start or remove; `listAcquisitions?()`, which names models this
device could run once their bytes are fetched; `setActiveAsset?()`, which tells the runtime
which asset is on screen so an executor's staleness checks have something to check against; and
`unavailableReason?()`, why this browser can run nothing, in words a person reads. That
is exactly how
[browser inference is host-injected](../decisions/browser-inference-is-host-injected.md) says
the interface is grown - the published shape means a new **required** member would break every
host implementing the older one, so growth is additive and optional.

> An `InferenceConnection` is a model the VisionSet server has. A browser inference runtime is
> something this browser can do. They are not two spellings of one idea, and neither is
> derivable from the other.

## The displayed asset is the browser pixel source

`AssetImage` fetches an asset once through the credentialed data client, retains that exact Blob
only while the asset is mounted, and owns the object URL it gives the existing annotator image.
The URL is revoked and an unfinished request is aborted when the asset is replaced or unmounted.
There is no JavaScript Blob cache: revisiting an asset relies on the server's immutable HTTP cache.

`AnnotatorCanvas` fires `onImageReady` when the visible image finishes loading.
The callback supplies a lease for that image. The app passes it to the runtime
through `setActiveAsset()` and the executor calls `readRgb(width, height)` when
a suggestion needs pixels in the asset descriptor's coordinate frame. That
call reads the visible image through a canvas. Displaying the image alone
requires no canvas read. Replacing the source or unmounting the canvas invalidates
the lease.

`e2e/assetPixels.spec.ts` confirms in Chromium that one request supplies the
visible image and that the lease returns its decoded RGB in the descriptor's
coordinate frame.

Browser canvas and Pillow can decode the same source differently. Observed
differences include rounding of partially transparent pixels, automatic EXIF
rotation in the browser, and color conversion for AdobeRGB ICC profiles.
Browser suggestions use canvas RGB, while server suggestions use the server's
decode. These differences can affect the mask for the same asset and click.

## Asking for a suggestion is not sending one

`inference/suggestionExecutor.ts` defines the request and result shared by server
and browser suggestions. A `SuggestionRequest` identifies the asset, prompt
points in placement order, accepted geometry kinds, adjustment values, and the class an
accepted shape would carry. The server uses the class to mark a region already labeled; a browser
executor ignores it and marks nothing.
The executor binds the request to a server connection or browser target.

`useServerSuggestionExecutor()` returns a function from a cleared connection id to an
executor that posts to `/inference/suggest`. When no connection is usable, the panel
renders the blocker from `usableConnection()`. For an active browser target, the host supplies an executor
through `executorFor()`. It reads the displayed image through the active-asset
lease and adapts the local model output to the same result type.

Every executor answers in one shape, `SuggestionOut`, which is what keeps the suggestion
session - the accumulated points, the serial, and the rule that a slow first answer may not
overwrite a fast second one - written once. The editor consumes that promise with a
two-argument `then(success, failure)` rather than a chained `.catch`, so that only the
executor's own rejection is read as a refusal and a failure while *reading* a successful answer
is never dressed up as the model declining to answer.

## Choosing where a model runs

`annotator/suggestTargets.ts` resolves the choice between Backend and Browser, remembered per
project in this browser.

- **No silent fallback.** A remembered browser model that cannot be asked here is never replaced
  by the server. The bar says so, a click sends nothing, and the stored choice stays until the
  person picks again.
- **Disabled, with the reason.** Browser stays in the list but cannot be chosen when the host gives
  an `unavailableReason`, when it has no model to offer, or when its list cannot be read.
- **A host with no runtime** shows no choice at all, as before.
- **Tracking and propagation** run on the server only. With a runtime wired, both forms show
  Browser disabled, because no tracking model for the browser is available yet.

An accepted browser suggestion is saved with `suggested_in_browser`, so the label
[records that it ran there](../decisions/where-a-model-runs-is-not-where-it-came-from.md). The
claim is fixed when the model is asked, so changing the target before accepting cannot change it.

## Agreeing before images leave

An `http` connection makes the VisionSet server send images to another endpoint.
`useRemoteConsent()` asks a person before the editor first does that through a connection, naming
the connection and the endpoint's host.

Every editor hook that sends an image takes a `ClearedConnectionId`, and only `clearanceOf()` makes one, so
a caller that skips the question does not compile. A `local` connection is always cleared. For any
other, the answer is kept in this browser with the endpoint it was given for, so a changed endpoint
asks again. An ask held while the question is open is sent once, or dropped if the image, the
session, the target or the endpoint has changed.

This guards the editor only. The server does not enforce it, and pre-labeling a batch, the CLI, MCP
and REST do not ask.

The constraints behind all of this are recorded under
[Decisions](../decisions/README.md): [a connection is not a
browser](../decisions/a-connection-is-not-a-browser.md), [browser inference is
host-injected](../decisions/browser-inference-is-host-injected.md), [asking is not
sending](../decisions/asking-is-not-sending.md), and [where a model runs is not where it came
from](../decisions/where-a-model-runs-is-not-where-it-came-from.md).

## Nothing in this package calls `fetch`

`data/port.ts` declares `VisionSetDataClient`, the data contract a host satisfies -
a path, an init object, an answer shaped like `{ok, data}` or `{ok: false, error,
failure}`. There is no base URL in it, no header, no credential. `openapi-fetch`
appears there in **type position only**, describing the request shapes the
generated contract declares; the package never constructs one, and
`tests/scripts/ui_core_boundary.test.mjs` holds that line by scanning the shipped
source for a value import.

`data/VisionSetDataProvider.tsx` is what screens actually sit inside: one query
cache, VisionSet's cache policy, and one answer to a refused credential -
`useApiClient()` is how a screen reads the client the host handed in. The rule used
to be "no module below `ApiProvider` calls `fetch`"; it is now stricter and
machine-checked rather than a review convention: nothing in the shipped package
calls `fetch` at all, because there is nothing in it that could.

A refusal reported through the port comes in two parts, kept deliberately
separate. `ErrorBody.code` is canonical for every domain refusal - VisionSet's own
kernel says `SCHEMA_DRAFT_NOT_FOUND` or `DESTRUCTIVE_SCHEMA_CHANGE` and a screen
branches on that string under any host. `DataFailure` normalizes only two things a
domain code cannot express, because the vocabulary for a *credential* refusal
belongs to whichever host authenticates: `"unauthorized"` and `"unreachable"`.
Nothing else joins that union.

Unauthorized is reported to the host **at most once per active authorization/data scope
activation**. Returning to a scope after another one was active starts a new window; late
responses from its prior activation remain ignored.
The host supplies that opaque scope explicitly; it keys the cache, descendant
remount, and refusal latch together, so a stable adapter can safely cross a
principal, tenant, workspace, or credential transition without exposing prior
data. The provider observes normalized refusal results from every port call,
including direct binary and imperative requests, while cache subscriptions remain
a backstop for errors raised directly by TanStack work. A token revoked while an
annotator has a job open therefore triggers one host response rather than every
view racing to erase the token.

## The generated contract, and the check beside it

`src/generated/` is written from the committed [`openapi.json`](../../../../openapi.json)
and is never hand-edited. It types a response off the contract and verifies
**nothing** at runtime, so `unwrap` takes a generated *check* as well:

```mermaid
flowchart LR
    Spec["openapi.json"] -->|openapi-typescript| Api["generated/api.ts\ntypes"]
    Spec -->|generator| Checks["generated/checks.ts\nruntime shape checks"]
    Call["a screen's query"] --> Unwrap["unwrap(result, checkX)"]
    Api --> Unwrap
    Checks --> Unwrap
    Unwrap -->|typed value| Call
    Unwrap -->|ApiError| Boundary["error boundary / refusal prose"]
```

Without the check, a well-formed JSON document of the wrong type reaches a screen
intact and one `undefined` in a formatter takes the page down. The check is
required rather than optional because an optional gate is one every new call site
may forget - and the ones that forgot would be the ones that broke. That the
*right* check is paired with each call is held by
`tests/scripts/checks_wiring.test.mjs`, because a type predicate is assignable
whenever its asserted type is and `tsc` cannot see the mismatch.

## The design system is a dependency

The primitives, the foundation tokens and the shadcn preset live in
[Robomous/ui-core](https://github.com/Robomous/ui-core), consumed as `@robomous/ui-core`, which
this package re-exports whole. [`DESIGN.md`](../../../../DESIGN.md) says what stays here: the
three extension roles `stage`, `origin-custom` and `partway` in `styles.css`, mirrored by
`tokens.ts`, and the interaction patterns VisionSet's screens share. There is no
`tailwind.config.js` in this repository and there must not be one - the tokens would acquire a
second home.

Three gates hold this: `tokens.test.ts` asserts `styles.css` and `tokens.ts` agree, declaration
for declaration; `tests/scripts/design_tokens.test.mjs` scans every tracked frontend file for a
raw colour in a class string, refuses a second `tailwind.config.js` and confines `brand` to its
identity sites; and `tests/scripts/docs_links.test.mjs` keeps `DESIGN.md`'s own cross-references
honest.

## Libraries

The primitive and utility stack is an architecture decision recorded here, not a
visual-design rule. The current choices:

| Concern | Choice |
| --- | --- |
| UI primitives | Radix (with `cva` and `cn`, in the shadcn composition style), supplied by `@robomous/ui-core`; VisionSet owns no primitive source of its own |
| Icons | `lucide-react`, and nothing else: the primitives, the screens and the annotation workspace all draw from it, and no package declares a second icon library |
| Styling | Tailwind v4, CSS-first `@theme`, on the shadcn preset carried by `@robomous/ui-core` - no `tailwind.config.js`, ever |
| Toasts | sonner, themed by `@robomous/ui-core` |
| Component tests | vitest + jsdom + @testing-library/react |
| Server state | TanStack Query v5 |

Do not add a library for a covered concern without a documented reason.

## Related

[`DESIGN.md`](../../../../DESIGN.md) is the contract this package implements.
[`docs/content/ui.md`](../../ui.md) covers the data shell. The
`ui-capabilities` skill governs any state-gated control, and
[`docs/content/ui/navigation.md`](../../ui/navigation.md) is the canonical sitemap.
