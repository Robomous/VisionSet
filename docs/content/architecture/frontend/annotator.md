# @visionset/annotator

[`frontend/annotator/`](../../../../frontend/annotator/) is the annotation engine. Its
whole claim is that the part which *decides* anything - geometry, hit testing, the
interaction state machine, undo - is pure TypeScript that has never heard of a
browser, and React is one renderer over the top of it.

## The boundary

```mermaid
flowchart TB
    subgraph Core["src/core/ — headless"]
        Geometry["geometry\npredicates · hit tests · transforms"]
        Interaction["interaction\nstates · events · effects · the table"]
        State["state\ndocument · command log · store"]
        Input["input\nkeys · chords · actions"]
        PointCloud["pointcloud\nframe · camera · rays · edit/"]
    end

    subgraph Adapters["src/adapters/ — hosts"]
        Viewport["viewport.ts\nscreen ↔ image, renderer-agnostic"]
        ReactAd["react/\nAnnotatorCanvas, layers, hooks"]
    end

    Host["a host application"]

    Interaction --> Geometry
    Interaction --> State
    Input --> Interaction
    PointCloud --> State
    ReactAd --> Core
    ReactAd --> Viewport
    Host --> ReactAd
```

`src/core/` may not import React and may not name a browser global. Everything
that needs one lives in `src/adapters/`. `viewport.ts` sits at the adapter root
rather than under `react/` because it is arithmetic, and arithmetic has no host.

## Three gates, and each catches something the others cannot

All three run under `pnpm --filter @visionset/annotator lint`.

| Gate | Where | Catches |
| --- | --- | --- |
| `no-restricted-imports` | [`eslint.config.js`](../../../../frontend/annotator/eslint.config.js), scoped to `src/core/**` | a React import |
| `no-restricted-globals` | same file, same scope | a browser host object used as a **value** |
| `tsconfig.core.json` | [`tsconfig.core.json`](../../../../frontend/annotator/tsconfig.core.json) | a DOM type in a **signature** |

The third is the one worth understanding. It compiles the shipped engine with
`lib: ["ES2022"]` and `types: []` - no DOM library, no ambient `@types` - so
`function onKey(e: KeyboardEvent)` inside core fails to compile. A lint rule
reading *value* references is structurally blind to that, because a type
annotation is not a value reference, and it is exactly the shape that leaked into
v1's supposedly-pure layer.

That each gate actually fires is itself proved:
[`tests/scripts/annotator_boundary.test.mjs`](../../../../tests/scripts/annotator_boundary.test.mjs)
introduces a violation of each and asserts the corresponding gate rejects it.

## How a host talks to it

The engine takes wire-shaped input and hands back wire-shaped output, with no
mapping layer: `src/core/types.ts` mirrors the API's own shapes - `snake_case`
fields, geometry nested under its own key, points as `[x, y]` pairs - and
`src/core/wire.ts` parses `unknown` into them.

What travels the other way is a document, never HTTP. `AnnotatorCanvas` fetches
nothing; a host reads the annotations, hands them over, and writes back what the
store reports. That is the same split the suggest tool has: the engine owns the
*shape* of a suggestion session and the host owns the request.

### The lifetime of the tool, the AI session and the remembered model

The host (`ui-core`) keeps `activeClass` and `activeTool` in job-scoped state, above the
per-frame remount, and resets them when the frame's identity changes (the asset and, where
occurrences are separate, the occurrence), never on a same-frame autosave, refetch, loading
remount or schema repin. The default on a real navigation is Select.

The viewer preference `annotator.keep-drawing-tool` (`data/prefs.ts`, local only, off unless
`"true"`) is read at navigation time, not captured at mount, so a change in Settings applies to
the next move. When on, the drawing class and shape are carried only if the destination can take
them under the authoritative derived tool resolver; a read-only, locked or incompatible
destination resolves to Select. It never reaches the SDK, the database or the undo history.

The interactive AI session is frame-local and dies with the frame, whatever the preference says:
Suggest is never armed on arrival, pending proposals are discarded, an in-flight request is
cancelled and a late response for the previous frame is ignored. Accepted and saved annotations
stay. The last explicitly chosen model connections (the click's model, the *Detect all*
detector and the *Outline with* model) are remembered per project through the same preference
store; remembering is not arming. On an explicit re-arm each is reused only while it is still a
candidate for the held class — ready, offering the ask, drawing a shape the class holds
(`defaultModel`, `usableDetectConnection`, `outlinePipeline`). One that is not is never replaced
by another: no model is in use, the bar says `Choose a model` (the `pick-model` blocker) or
disables the control with the reason, and nothing is sent until somebody picks from the list.
Only a project with nothing remembered opens on the first ready candidate. Re-arming Suggest is
always an explicit act.

Keys follow the same split. `core/input/bindings.ts` resolves a chord to an action;
`runAction` carries out what the document owns and hands everything else to the host
through `InputHost`: `run(name)` for host actions — frame steps, the gallery (`g`), the
review queue's `next-unsettled` (`u`) and `next-low-score` (`l`), zoom, help — and
`admitTag(labelClass)`, asked before a class digit turns a tag on. Which frames qualify
for `u` and `l`, and whether a tag may go on, are the host's rules: in `@visionset/ui-core`
the review session — gallery filter, score threshold, label policy, per-tag accept marks —
lives in the job screen (`annotator/reviewQueue.ts`), above the per-frame remount, and is
never persisted. Core stays headless: it receives a yes or no and never sees a policy, a
score threshold or React. A scan has its own table (`SCAN_KEY_BINDINGS`), whose
`next-unsettled` and `next-low-score` intents reach the same host step through
`PointCloudStage`'s `onReviewNext`. The full key table is in
[annotations.md](../../annotations.md#keys-are-bound-in-one-place-and-the-table-is-data).

### A new wire field is not additive here

`parseAnnotation` checks the key set **exactly**: a payload carrying a field the mirror does
not declare is *refused*, not ignored. That is what makes the mirror a contract rather than a
suggestion, and the consequence is that adding a field to a kernel wire model is a breaking
change to this client until every mirror moves with it, **in the same commit**:

| Where | What moves |
| --- | --- |
| [`src/visionset/server/models.py`](../../../../src/visionset/server/models.py) | the field on `AnnotationOut`, and the `visionset/wire/`, MCP and CLI projections |
| [`frontend/annotator/src/core/types.ts`](../../../../frontend/annotator/src/core/types.ts) | the field on `Annotation` |
| [`frontend/annotator/src/core/wire.ts`](../../../../frontend/annotator/src/core/wire.ts) | `ANNOTATION_KEY_SET` **and** the `parseAnnotation` body |
| [`frontend/ui-core/src/annotator/jobQueries.ts`](../../../../frontend/ui-core/src/annotator/jobQueries.ts) | `WireAnnotation`, which is a second mirror on purpose |

Then regenerate the fixture — `uv run python scripts/export_wire_fixtures.py` writes
`tests/fixtures/wire_annotations.json` from the same pydantic models `openapi.json` comes
from — and give any in-core factory a value. Never hand-write a TypeScript copy of a kernel
shape: extend the exporter and regenerate, which holds both gates in step.

A field the *service* stamps stays off `AnnotationCreate`/`AnnotationUpdate`. A field a client
could set and never observe is a lie in the schema.

## The rotated box

`obb` is a 2D shape in the same machine as `bbox`. Its arithmetic is `core/geometry/obb.ts`: the
canonical spelling, a port of the kernel's `canonical_obb` that is a fixed point on a canonical
value, the corners, the hit test, the eight grips in the box's turned frame and the rotation
grip beyond the side facing most upward (`Tolerances.rotateOffset`, from `ROTATE_HANDLE_OFFSET_PX`), and the pure resize, rotate and
move functions. The machine adds `drawing-obb` and `rotating`, and `resizing` takes a box or a
rotated box; a drag previews raw values and the release commits `canonicalObb`, so the document
holds only canonical boxes. The wire parser does not canonicalize, so a stored box round-trips
byte for byte.

## The scan editor is a sibling, not a widening

A point-cloud scan's labels are cuboids and polylines in the frame its source declares, and they are edited
by a second engine under `src/core/pointcloud/edit/` rather than by pushing 3D through the
image engine. `Geometry`, `Annotation` and the image interaction machine stay 2D, so every
dispatch over them stays exhaustive without a 3D arm; the 3D variants never enter
`AnnotationDocument`.

A raster `mask` annotation (`{type: "mask", size: [height, width], counts}`, COCO compressed RLE)
never enters the scene either: it parses as a `StoredGeometry`, `documentFromWire` leaves it out,
and `parseGeometry` refuses it explicitly. It is edited, like the scan's labels, in a sibling
document; see [Raster masks](#raster-masks). A host that does not load that document carries it
past unchanged.

A `keypoints` annotation (`{type: "keypoints", points, visibility?}`, pixel points in order) never
enters the scene either: `parseGeometry` refuses it explicitly and `documentFromWire` leaves it out.
`parseLabelClass` reads the class's keypoint spec (`LabelClass.keypoints`, `null` when unset), and a
pose is edited in a sibling document, like a mask; see [Poses](#poses). A host that does not load
that document carries it past unchanged.

| Piece | Image engine | Scan editor |
| --- | --- | --- |
| Document | `AnnotationDocument` (`documentFromWire`) | `ScanDocument` (`scanDocumentFromWire`), `cuboid_3d` and `polyline_3d` |
| History, preview, selection | `CommandLog`, `AnnotatorStore`, `Selection` | the same classes, generic over the document |
| Picking | `geometry/hitTest` in asset pixels | `pointcloud/ray` (screen to ray, ray vs ground and cuboid) and `edit/scene` (handles, vertices, segments, bodies) |
| Machine and effects | `interaction/machine`, `Effect` | `edit/machine`, `ScanEffect`, `runScanEffects` |
| Save | `planSave` | `planScanSave` |

The two save plans are disjoint over one scan: `planSave` carries every 3D label past, and
`planScanSave` carries past everything that is not a cuboid or a 3D polyline, so a page can send both through
the same job-scoped calls. The scan plan wraps a yaw into `[-π, π]`, because the kernel
refuses one outside rather than wrapping it, and sends the stored provenance, so an edited
import stays `import`.

On a scan, `yaw` turns about the declared frame's up axis. `pointcloud/cuboid` owns every box
derivation in that convention: the up axis (`upAxis`), the box's axes (`cuboidAxes`), its corners
(`cuboidCorners3D`, which the drawn labels and the overlay's footprint both read), a drawn box
standing on its base (`standingCuboid`) and the yaw of a heading (`yawOfHeading`). An edit
therefore writes back exactly what the viewer read and no coordinate is re-expressed in another
frame.

A `PointSample` holds its positions relative to its `origin`; every `PointBounds` is in the scan's
frame. `boundsOf` and `framingBounds` both take the origin, so a box measured from a
georeferenced sample cannot aim the camera at the frame's zero. A source that declares no
frame is drawn in a default frame while the kernel refuses every 3D write on it, so
`scanEditability` reports editing off there, with the reason.

In a host, `PointCloudCanvas` takes `editing`: primary presses then go to `onScanPointer` with
the camera and the CSS-pixel viewport they were made through (`scanPointerRole` decides which
button edits, orbits or pans), and `onCameraChange` reports every camera move. `useScanEditor`
turns those events through the machine against the store, and `scanHandleLayout` places the
selected box's handles with the same `screenOf` the hit test measures against. Selected and
draft boxes go through the canvas's one lines buffer, flagged with an `emphasis` that draws them
in `highlightColor`. In `ui-core`, `useScanWorkspace` holds the scan store beside the image
store on the annotation page, and `mergePlans` joins the two save plans into one dirty state.

Unlike the image machine, the scan machine takes `undo` and `redo` as events, so every surface
sends one `useScanEditor.undo` / `redo`: a draft steps back in the state and leaves the history
alone, a drag emits `discard` before the `undo` or `redo` effect, and at rest the effect alone
reaches the store. Each drag state also keeps `committed`, the label's geometry when it began,
and ends with a `discard` once the committed document no longer holds an equal geometry (compared by
value, so a change to another label or a re-stored copy leaves the drag alone), so a host
that walks the history behind the machine never has a drag rebuilt from a stale origin.

The top-down view is a second `PointCloudCanvas` with `pinned`: its camera is `topDownCamera`,
straight down the up axis and **orthographic** (`OrbitCamera.projection`), because a perspective
camera that close draws a box's top visibly larger than its footprint. `ndcRay`, `screenOf`,
`metresPerPixel` and `viewProjection` each take the orthographic case, so the machine, the hit
test and `scanHandleLayout` are unchanged. The orthographic near plane and the picking ray's
start share `ORTHOGRAPHIC_STANDOFF`, so what is drawn above the eye is exactly what can be picked. It follows the perspective camera's target through
`followTarget` and turns its orbit drag into a pan (`scanPointerRole(…, pinned)`). Both views feed
the one `useScanEditor`; each `ScanView` names its `kind`, which reaches the machine as
`Scene3D.view`. A `top-down` view offers only the four side faces (`handleFaces`) and never reads
a height, so a draw can take its footprint there and its height in the perspective view.

Polylines use the same machine, store and save plan. The machine adds a `drawing-polyline`
state (the vertices placed so far and the cursor, previewed through `draftPolyline`) and a
`moving-vertex` state; vertex edits are the pure `pointcloud/polyline` functions
(`movePolylineVertex`, `insertPolylineVertex`, `removePolylineVertex`, `isDrawablePolyline`).
A vertex placed, inserted or dragged takes its height from the scan through `snapHeight`
(`pointcloud/snap`): the point nearest the pointer on screen within `SNAP_TOLERANCE_PX`, the one
nearest the eye among those within `SNAP_NEAR_EQUAL_PX` of the nearest, and the vertex is then the
pointer ray's `rayGroundHit` at that height, so it stays under the pointer. With no point that
close it falls back to `rayGroundHit` at the ground height, or, for a drag, at the vertex's own
level. The machine reads the points through the optional `ScanContext.points`, which the host
sets from the loaded `PointSample`. A query projects only the points of a level grid's cells the
ray passes over, widened by the tolerance at each depth; the grid is built once per sample and up
axis (index and sign), in its origin-relative coordinates, and kept in a `WeakMap` keyed by the
sample. Its cells span the 2nd–98th percentile of the two level axes, a point beyond that range
kept in the nearest edge cell, so one stray return does not coarsen every cell; a point with a
non-finite coordinate is left out. `commit` (Enter, or a double-click the
adapter maps to it) adds the line only when it has two vertices not all equal, the kernel's
rule, and otherwise keeps drafting. `hitTest3D` tries the selected label's handles first - a
polyline's vertices or a cuboid's faces and yaw ring - then any polyline's segments, then cuboid
bodies. A press on a segment of the selected polyline inserts a vertex and drags it as one
command; alt on a vertex removes it, refused below two; alt anywhere else does nothing; a removal
or drag that `isDrawablePolyline` rejects is refused, so the document never holds a line the kernel
would refuse; `delete-selected` removes whole labels. A polyline is created with `visibility`
omitted, which the kernel reads as unknown; a declared visibility stays aligned with the points,
an inserted vertex taking `UNLABELED`. `scanVertexLayout` places the vertex handles with the same `screenOf` as the hit test.

The package root exports everything a `pointcloud` module exports, so a family is public whole
or not at all (`zoom` with `zoomAt`, `orthographic` with `perspective`, `lookAt` and `multiply`,
every `POINT_BUFFER_*` and `POINT_FLAG_*` constant). Two exceptions stay internal: the three-vector
arithmetic of `pointcloud/vector`, and the snap grid behind `snapHeight` (`surfaceGrid`).

## The editor capability contract

What this editor can do with a geometry is one table, `GEOMETRY_CAPABILITIES` in
[`core/capabilities/geometry.ts`](../../../../frontend/annotator/src/core/capabilities/geometry.ts),
not a `switch` per surface. `capabilitiesForClass` resolves it for the class a user holds, from that
class's declared `geometries` alone: **which model is connected is not an input anywhere**, because
what an editor can author is a property of the editor. Its tests tie the table to the scene's list of
drawn types and to the drawing tools, so a tool cannot exist without a row, or a row claim a tool that
does not exist.

```mermaid
flowchart TB
    Class["schema class\ngeometries · keypoints spec"]
    Resolve["capabilitiesForClass"]
    Table["GEOMETRY_CAPABILITIES\none row per GeometryType"]
    Tool["drawing tool\nbbox · obb · polygon · polyline"]
    Tag["tag panel\nclassification_tag"]
    Layer["mask and pose layers\nmask · keypoints"]
    Carried["carried, untouched\n3D"]

    Class --> Resolve
    Table --> Resolve
    Resolve -->|"create: tool"| Tool
    Resolve -->|"create: tag"| Tag
    Resolve -->|"residence: layer"| Layer
    Resolve -->|"residence: carried"| Carried
```

The result also names `authorable` (what can be created here) and `carriedOnly` (declared but not
creatable here, so it survives a save and is never made). `ANNOTATION_TASKS` maps a task a person
names (detection, instance segmentation, pose, lane...) to the geometries it admits. It is advisory:
the task is kept apart from the shape and from the gesture, and the kernel stays the authority.

### Where a geometry lives

```mermaid
flowchart LR
    Wire["stored annotations\nfrom the host"]
    Part["partitionStored"]
    Scene["AnnotationDocument\nscene: edited, undoable"]
    Over["overlay\nread-only, drawn over the scene"]
    Ledger["carried ledger\nheld by the host"]
    Save["save\nmergeCarried · deletedIds"]

    Wire --> Part
    Part -->|"drawn"| Scene
    Part -->|"carried"| Ledger
    Ledger -.->|"same objects"| Over
    Scene --> Save
    Ledger --> Save
```

The scene holds only what `DRAWN_GEOMETRY_TYPES` lists. Everything else is parsed, so a malformed
one is still refused, and then kept beside the document by the host. `partitionStored` makes the
split, `mergeCarried` rebuilds the full list for a save with every carried annotation as the same
object it arrived as, and `deletedIds` is the diff a save must use: a carried annotation is never in the
document, so a diff against the document alone would read it as deleted.

### One interaction, from event to history

```mermaid
flowchart LR
    Event["input event"]
    Machine["interaction machine\npure transition"]
    Effect["effect"]
    Command["store command\ndocumentCommand"]
    Log["CommandLog\nbounded: maxEntries · maxCost"]

    Event --> Machine
    Machine --> Effect
    Effect --> Command
    Command --> Log
```

`CommandLog` keeps no cap by default. Given `maxEntries` and/or `maxCost` (the sum of `Command.cost`,
bytes) it evicts the oldest entries once either is exceeded, so their `before` documents can be
collected. Undo then stops at the oldest retained entry, the entry just recorded is never evicted, and
a new command still drops the redo tail. `AnnotatorStore` passes the option through.

A geometry that wants to be authored implements `GeometryAuthoring` in
[`core/capabilities/authoring.ts`](../../../../frontend/annotator/src/core/capabilities/authoring.ts):
`bounds`, `cost` (what feeds `maxCost`) and optionally `hit` and `translate`, in native pixels with no
scaling or rounding. Keypoints implement it concretely (`nearestKeypoint`, `moveKeypoint`,
`keypointsMatchSpec`), and a mask only `bounds` and `cost`.

#### A drawing tool's press on an annotation picks it

One rule, `pickOnPress` in
[`core/interaction/pick.ts`](../../../../frontend/annotator/src/core/interaction/pick.ts), read in two
places. The machine reads it for the box, rotated-box, polygon and path tools: a box press on a visible
annotation enters `drawing-bbox`/`drawing-obb` with `pressedOn` set and keeps the selection until the
band is a drawn box. Travel of `tolerances.click` (asset pixels, so zoom-stable) latches `dragged`; a
release that never travelled that far emits `select` plus `enter-select`, and an undrawn drag ends with
neither. A polygon or path press picks at once;
presses inside a started shape never pick. The adapter reads it through `smartPick` for the presses it
routes away from the machine — a fresh suggest session, a brush stroke's start, a new pose's first
joint — against the visible scene document only, so masks and poses keep their authoring-first
behaviour. `enter-select` is store-neutral: `runEffects` ignores it, and the canvas answers it after the
`select` has landed by calling the host's `onEnterSelect` (default `onActivateClass(null)`), so the
mode change adds no undo entry. The override is `modifiers.shift` or `InteractionContext.drawOver`,
the host's persistent toggle for a pointer with no keyboard; pointer type is not an input. A lost
pointer capture mid-drag is a `pointer-cancel`, which ends the press with no selection and no shape.

### Precision edits

Boxes, rotated boxes and polygons have precision edits beside the pointer. The pure geometry is in
[`core/geometry/precision.ts`](../../../../frontend/annotator/src/core/geometry/precision.ts) and
[`core/geometry/topology.ts`](../../../../frontend/annotator/src/core/geometry/topology.ts). The
commands are in
[`core/interaction/precisionCommands.ts`](../../../../frontend/annotator/src/core/interaction/precisionCommands.ts).
They follow the lane commands' pattern: each builder returns one command, which is one undo step,
or `null`. A `…Refusal` sibling returns the reason as a `PrecisionRefusal` code. An edit changes
the geometry only, so class, attributes, provenance, `model_ref` and confidence stay as they were.

`PRECISION_EDITS` in `core/capabilities/geometry.ts` lists which edits each geometry offers, and
`selectionTransforms` reads it to tell a host what to enable:

- **Typed values** for a box and a rotated box. Values are refused, not clamped, when they are
  non-finite, below the 3 px minimum or outside the frame (for a rotated box, outside means its
  centre). A rotated box is stored in canonical form and stays a rotated box.
- **Nudge** of a whole selection by `(dx, dy)`. Every shape moves by the same delta, and the delta
  is reduced so that every shape stays in the frame. A press on one shape of a multi-selection
  drags the whole selection in the same way, staged with `stage-many` and committed as one step.
  A selection that holds a tag drags only the pressed shape.
- **Align and distribute** of two or more translatable shapes (distribute needs three). Each
  shape gets its own delta from the extent of the selection, so the result is one command and one
  undo step. A rotated box counts by its corners. Unlike a nudge, a delta that would leave a shape
  outside the frame is refused (`out-of-frame`), because one delta cannot be shared.
- **Stepped rotation** of rotated boxes. Each one turns about its own centre and lands on a
  multiple of the step (1°, 15° or 90°). It is offered only when every selected shape is a rotated
  box.
- **Polygon vertices**: insert a vertex at an edge midpoint, delete a vertex (refused at three),
  nudge a vertex, and snap a vertex to another shape's vertex or edge. When the context's
  `snapping` flag is on, a dragged polygon vertex snaps in the same way.
- **Simplify**: a Douglas-Peucker preview with vertex counts before and after. It is refused when
  the result would have fewer than three vertices or would cross itself.
- **Split** along a chord between two non-adjacent vertices, which must stay inside the polygon.
  The new half gets a new id and copies every other field.
- **Merge** of two polygons of the same class that meet along one continuous run of shared
  edges. The result keeps the first polygon's fields. Overlapping, disjoint and hole-enclosing
  pairs are refused, because the polygon wire carries neither holes nor multiple parts. An
  overlap union is not attempted.

The panel never edits the document itself. A control calls a builder, passes the command to
`store.execute`, and shows the refusal code's sentence when the builder answers `null`:

```mermaid
flowchart LR
    Panel["PrecisionTools panel / arrow keys"] -->|"selection + values"| Builders["precisionCommands\nbuilder or Refusal"]
    Builders -->|"Command"| Store["store.execute\none history step"]
    Builders -->|"PrecisionRefusal"| Message["precisionMessages\nsentence under the control"]
    Store --> Document["document revision"]
    Document --> Autosave["autosave\ndebounced, or first on frame change"]
    Store -.->|"undo / redo"| Document
```

### Review and save

```mermaid
sequenceDiagram
    participant Host
    participant Core as core
    participant API as REST
    participant Kernel as Python kernel

    Host->>Core: documentFromWire, partitionStored
    Core-->>Host: document + carried ledger
    Host->>Core: edits, undo, redo
    Host->>Core: diff, mergeCarried, deletedIds
    Host->>Core: planMaskSave, planPoseSave
    Host->>API: create, update, delete (one frame save plan)
    API->>Kernel: validate and store
    Kernel-->>API: accept or refuse
    Host->>API: POST proposals/accept (chosen proposals)
    API->>Kernel: validate and store as a person's acceptance
    Kernel-->>API: stored rows
    API-->>Host: written rows
    Host->>Core: adopt rows, one add command (one undo entry)
```

### Automatic proposal review

`core/interaction/proposalReview.ts` is a headless session over the proposals one ask returns.
It is DOM-free, imports no React, is exported from the package root and passes the same three
gates as the rest of `core/`. The ui-core hook `useProposalReview` drives it, and the canvas only
receives `proposals` and `onToggleProposal`; the painter and the hit test are adapters.

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> asking: ask(serial, key)
    asking --> shown: answer with proposals
    asking --> none: answer empty
    asking --> refused: refusal
    asking --> idle: key changes, aborted
    shown --> idle: discard, key changes
    shown --> asking: propose again
    none --> asking: propose again
    refused --> asking: propose again
    shown --> shown: some accepted, or an acceptance refused (candidates kept)
    shown --> idle: the last ones accepted
    shown --> none: the last one rejected
```

Each ask carries a serial and a context key (job, asset, pinned schema version, connection and
model revision, task, second-stage model and revision: a segmenter, or a pose model under task
`pose`). A key change clears the session and aborts the
request through an `AbortController`; an answer for an older serial or another key is dropped, so
a late answer cannot land on another frame. Selection, rejection and the class, task and
confidence filters are session state, and the two accept scopes are derived from it: the
visible selection, or everything the filters show. *Accept and edit* is the host's: the selection,
then ending the review. Rejected proposals leave the session and are never sent.

The session holds no geometry editing: a candidate is the server's proposal, unchanged, until
accepted. Acceptance is save-first, then one call that carries the kept proposals; the stored
rows are adopted as a single undo step in the shapes history, and masks and poses each as one
step in their own. Keys come from `PROPOSAL_REVIEW_BINDINGS` in `core/input/bindings.ts`, the
registry the shortcut sheet reads.

### Who is authoritative

```mermaid
flowchart LR
    subgraph Frontend["frontend core: advisory"]
        Table2["capability table"]
        Tasks["task table"]
        Match["keypointsMatchSpec"]
    end

    subgraph Kernel2["Python kernel: authoritative"]
        Schema["schema and class geometries"]
        Rules["annotation validation"]
    end

    Frontend -->|"guards the UI"| Host2["a host"]
    Host2 -->|"requests"| Kernel2
    Kernel2 -->|"refusals"| Host2
```

The core never decides what is legal; it decides what the editor offers. A guard here is there to
avoid a pointless round trip, and the kernel refuses what it must regardless.

### What each geometry can do today

| Geometry | Create | Display | Select | Edit | Review | Persist | Export |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `bbox` | tool | scene | yes | full | yes | authored | by task and format |
| `obb` | tool | scene | yes | full | yes | authored | by task and format |
| `polygon` | tool | scene | yes | full | yes | authored | by task and format |
| `polyline` (lane) | tool | scene | yes | full | yes | authored | by task and format |
| `classification_tag` | tag | scene | yes | full | yes | authored | by task and format |
| `mask` (raster) | brush | layer | yes | repaint | yes | authored | by task and format |
| `keypoints` / skeleton | joint tool | layer | yes | joint by joint | yes | authored | by task and format |
| `polyline_3d`, `cuboid_3d` | none | no (a host may project them read-only) | no | none (the scan editor edits them) | no | round trip | by task and format |

Export is a kernel and format concern; which formats take which task is in
[`support-matrix.md`](../../support-matrix.md).

A mask is painted and erased, not reshaped: there is no merge, split or polygon-region control in
the editor. A pose is placed and corrected joint by joint, never reshaped as a whole. The table
states what a person can do in the editor today.

### Raster masks

The headless half lives in `core/mask/`, and every step works in the asset's native pixels.

```mermaid
flowchart LR
    Wire["stored masks"]
    Doc["MaskDocument\nAnnotatorStore of its own"]
    Stroke["MaskStroke\nprivate raster copy"]
    Cmd["one command\nreplaces whole annotations"]
    Log["CommandLog\nmaxCost = counts characters"]
    Overlay["maskOverlay\nRGBA bytes to blit"]

    Wire -->|"maskDocumentFromWire"| Doc
    Doc -->|"beginMaskStroke"| Stroke
    Stroke -->|"commit"| Cmd
    Cmd --> Log
    Stroke -.->|"raster, dirty extent"| Overlay
```

- **Codec.** `rle.ts` decodes and encodes counts byte for byte as `kernel/domain/rle.py` does.
  Output is canonical, so equal masks have equal counts, and the kernel's limits apply. Every refusal
  is a `MaskEncodingError`. `tests/fixtures/wire_rle.json`, written by
  `scripts/export_wire_fixtures.py`, holds the two encoders to each other.
- **Document.** `MaskDocument` holds the image's masks in draw order, the last on top. Its
  annotations and the scene's are disjoint by geometry type, so a host plans their saves separately,
  as it does for scans. `partitionMasks` splits a carried ledger. For a save, the document's current
  masks plus what is still carried go wherever `mergeCarried` and `deletedIds` take a carried list.
- **Strokes.** `beginMaskStroke` decodes one mask into a private raster. `extend` sweeps a round
  brush (diameter in image pixels, clamped to 1 to 1024) along each pointer segment, with no gaps,
  clipped at the image edges. Non-finite points change nothing. `commit` re-encodes and returns one
  command whose snapshots are counts strings and whose `cost` is the counts characters it adds,
  so a `maxCost` bounds raster history. The editor's host keeps 32 Mi characters per frame, which a
  JavaScript string holds in 64 MiB. `maskRegionCommand` adds or subtracts a polygon or another mask
  in one command.
- **Ownership.** `instance` masks may overlap, and a stroke changes only its own mask. Under
  `semantic` ownership, a pixel added to one mask is taken from every other mask on the image in
  the same command, so one undo restores all of them. An erase only clears. `panoptic` is refused
  (`panoptic-unsupported`) until thing and stuff ownership is decided.
- **Refusals.** `maskEditability(class, mode, asset, geometry?)` answers a reason and a message for
  the UI: `class-has-no-mask`, `panoptic-unsupported`, `not-an-image`, `size-mismatch` (an existing
  mask whose size is not the image's), `unreadable-mask`, or `required-attribute` (creating a mask
  whose class requires an attribute with no default, which the brush cannot set; a stored mask of
  that class stays paintable). A commit can also refuse with
  `too-complex`, when the counts would pass the kernel's length limit, or `unknown-annotation`.
- **Empty masks.** Erasing every pixel keeps the annotation with an empty mask (`isMaskEmpty`). It is
  never deleted implicitly; deleting it is an explicit `removeMaskAnnotationsCommand`.
- **Picking.** `topmostMaskAt` is pixel-accurate and topmost in draw order. It tests the foreground's
  extent first, then binary-searches the runs, without decoding a raster. `MaskCache` keeps those
  indexes and decoded rasters, bounded and keyed by size and counts. The vector scene's
  `topmostAnnotationAt` is unchanged, so a host asks it first and the masks beneath second.
- **Display.** `maskOverlay` writes a mask as straight-alpha RGBA bytes in a class colour and opacity,
  optionally only inside a dirty extent, for the adapter to blit.
- **Brush.** `beginMaskBrush` is the press: it picks the mask a stroke paints (`maskBrushTarget`:
  the selected mask when its class is the class in hand, otherwise a new one for add and the topmost
  mask under the press for erase, never a mask in `hiddenIds`) and, for a new mask, folds its
  creation into the stroke's one
  command, so a single undo takes back both. `stepBrushDiameter` is the bracket keys' step.

The capability table gives `mask` its own residence, `layer`: it is authored and held like a scene
shape, but the vector scene never sees it. The machine stays idle under the mask tool, and the
adapter's `MaskLayer` takes the press instead. It composites one cached canvas per mask under the
vector scene, repaints the stroke's dirty extent only, and reports the gesture so a host holds its
autosave until the stroke commits. A blur, a pan, `pointercancel` or putting the brush down commits
the stroke; a second finger, `Escape` or unmounting cancels it; a commit whose document changed
underneath is refused, so a frame switch mid-stroke discards the stroke.

The host (`ui-core`) keeps the mask document in the frame session beside the scene's, with its own
`CommandLog`, and `planMaskSave` folds it into the frame's one save plan. A corrected model or
imported mask keeps its provenance: the save sends the stored provenance unchanged, never `human`.

### Poses

The headless half lives in `core/pose/`, in the asset's native pixels. A pose is a `keypoints`
annotation whose points are the joints in the order the class's `KeypointSpec` names them, so a
joint is addressed by its slot and no edit adds, drops or reorders one.

```mermaid
flowchart LR
    Class["arm a keypoints class\nposeEditability"]
    Place["press: placeJointCommand\nnext unplaced slot, schema order"]
    Edit["drag · nudge · visibility\nskip, finish, new person"]
    Doc["PoseDocument\nAnnotatorStore of its own"]
    Log["CommandLog\none step per edit"]
    Plan["planPoseSave\ncreated · updated · deleted"]
    Review["proposal review\nkeep or discard unticked"]

    Class -->|"editable"| Place
    Place --> Doc
    Edit --> Doc
    Doc --> Log
    Doc --> Plan
    Review -->|"discard: one command"| Doc
```

- **Document.** `PoseDocument` holds the image's poses in draw order, the last on top, disjoint
  from the scene's and the mask document's by geometry type. `partitionPoses` splits a carried
  ledger, and `poseDocumentFromWire` parses a payload.
- **Placing.** `newPoseCommand` starts a person with every joint unlabeled, stored at `[0, 0]` as
  COCO writes it. `placeJointCommand` places the joint in hand and the host moves on to the next
  unlabeled slot (`nextUnplacedJoint`). Skipping leaves a joint unlabeled; `stepJoint` selects the
  previous or next slot. `moveJointCommand`, `nudgeJointCommand` (one pixel, ten with Shift) and
  `setJointVisibilityCommand` correct a placed joint, and `topmostJointAt` picks one under a
  pointer. Points are clamped into the frame and never rounded.
- **Visibility and confidence.** A joint is visible (2), occluded (1) or unlabeled (0). A model's
  confidence belongs to the whole annotation, is never read or written by a joint edit, and is
  shown read-only.
- **Refusals.** `poseEditability(class, asset, geometry?)` answers a reason and a message:
  `class-has-no-keypoints`, `class-has-no-skeleton` (the class declares no named keypoints, so
  there is no joint order to place), `not-an-image`, `required-attribute` (creating a pose whose
  class requires an attribute with no default, which the tool cannot set) or `slot-count-mismatch`.
  A stored pose whose point count is not the spec's is locked: it is shown with a lock and kept
  exactly as stored, because correcting it would mean guessing which point is which joint.
- **Display.** The adapter's `PoseLayer` draws the document above the scene with `KeypointLayer`'s
  marks, heavier edges for the selected person and a wider ring and name for the selected joint. It
  takes no pointer: the pane hit-tests in core, and a drag shows live from the store.
- **Keys.** `POSE_BINDINGS` and `POSE_NUDGE_BINDINGS` are host overrides, passed while the keypoints
  tool is in hand or a pose is selected, on the terms of `MASK_BINDINGS`; the key table is in
  [annotations](../../annotations.md#keys-are-bound-in-one-place-and-the-table-is-data).

The host (`ui-core`) keeps the pose document in the frame session beside the scene's and the
mask document, with its own `CommandLog`, and `planPoseSave` folds it into the frame's one save
plan. A corrected model or imported pose keeps its stored provenance and confidence: the save never
sends `human` for it. A proposal review keeps the ticked poses and discards the rest as one command.

### Tracking in the editor

The sequence tools under the Tracks popover live in `ui-core` (`TrackSequenceTools`), not in this
package: a track is a sequence concept the engine never sees. The one thing that reaches the engine
is `TRACK_BINDINGS`, six host-action chords a host passes while the frame sits in a sequence.

```mermaid
flowchart LR
    Occ["GET /sources/{id}/occurrences"] --> Timeline["TrackTimeline\none cell per occurrence"]
    Timeline --> Panel["TrackRunPanel\nrange · detector · link settings"]
    Panel -->|"POST /jobs/{id}/track-proposals"| Bg["background job\npoll · cancel"]
    Bg -->|succeeded| Read["GET …/track-proposals/{run}"]
    Read --> Review["TrackProposalReview\nghosts on the timeline, nothing stored"]
    Review -->|reject / discard| Gone["dropped, no request"]
    Review -->|"POST …/track-proposals/accept\nkept tracks + origin"| TS["TrackService\nall-or-none write"]
    TS -->|reread frames, tracks, progress| Timeline
    Repair["TrackRepair\nsplit · merge · reset"] -->|"…/split · …/merge · DELETE observation"| TS
```

The run, the reviewer's choices and the range live in one `TrackRunSession` above the frame, so
stepping keeps them. Once the run has succeeded, a change of job, schema, detector revision or
range, or a `PROPOSAL_STALE` / `PROPOSAL_MISMATCH` refusal, drops the proposals with the reason and
asks nothing again; another sequence on screen only hides them. The timeline and run model (`trackTimelineModel.ts`, `trackRunModel.ts`) are pure and
unit-tested; the behavior in a browser is `frontend/app/e2e/trackTimeline.spec.ts`.

## Acceptance of the 2D editor

What the 2D editor supports today, and the evidence behind each row. The tests named are the ones
that fail when the behavior breaks; the paths are under `frontend/`.

| Workflow | Manual authoring | Assisted proposals | Evidence |
| --- | --- | --- | --- |
| Box | draw, move, resize, nudge | yes | `app/e2e/bbox.spec.ts` |
| Oriented box | draw, rotate, canonical angle on save | yes | `app/e2e/obb.spec.ts` |
| Polygon | draw, vertex edit, split, merge | yes | `app/e2e/polygon.spec.ts`, `app/e2e/precision-editing.spec.ts` |
| Polyline, lane | extend, cut, join, smooth, per-vertex visibility | yes | `app/e2e/lane-editing.spec.ts` |
| Raster mask | brush, erase, pixel-exact round trip | yes | `app/e2e/mask.spec.ts` |
| Pose | place, correct and hide joints | yes, behind a detector | `app/e2e/pose.spec.ts` |
| Classification tag | frame tags, per-tag review | yes | `app/e2e/tags.spec.ts`, `ui-core/src/annotator/reviewNavigation.test.tsx` |
| 2D track | observe, unobserve, gaps, split, merge, reset from here, proposals | detection association | `app/e2e/trackTimeline.spec.ts`, `ui-core/src/annotator/trackRepair.test.tsx` |

Assisted proposals are a separate layer from manual authoring: a candidate is drawn and written
nowhere until it is accepted, then it is a reviewed label that carries its model and composite
stages. `ui-core/src/annotator/proposalReviewFlow.test.tsx` holds the contract: selective accept
and reject, one undo step per acceptance, a stale or cancelled answer dropped, geometry sent and
stored in the asset's own pixels, and no proposal run on a frame whose labels are protected.
That a task *can* be proposed is a statement about the editor; which models are admitted to do so
is owned by [the support matrix](../../support-matrix.md) and
[model admission](../backend/model-admission.md), and is not repeated here.

Mixed geometry: `app/cycle/annotation-conformance.spec.ts` saves, reloads and exports a frame with
a box, a rotated box, a polygon, a polyline and a tag. A mask and a pose are carried in their own
layers and are covered together by `proposalReviewFlow.test.tsx` and `posesPage.test.tsx`; no
single browser test saves all of them on one frame.

### Evidence that is automated, not a person's review

The desktop and tablet-width claims rest on Playwright assertions of layout, overflow and touch
gestures (`app/e2e/touch.spec.ts`, `lane-editing.spec.ts`, `precision-editing.spec.ts`,
`trackTimeline.spec.ts`, `review-queue.spec.ts`). The only committed annotator screenshot
baseline is desktop, light and dark. No person's visual review of a tablet viewport is recorded.
Mask, box, OBB and polygon have no tablet-specific test.

### Not supported

- A merge, split or polygon-region control on `maskRegionCommand`.
- Panoptic ownership, until thing and stuff ownership is decided; a panoptic output is refused.
- Track reset from here has unit coverage only, no browser test.

## Zero runtime dependencies

`package.json` has no `dependencies` at all. The root entrypoint is headless and never
imports `react`; the React adapter is the separate `@visionset/annotator/react` subpath, and
`react` is an optional `peerDependency` needed only by that subpath. `ui-core` and the app
consume both. An application embedding the engine inherits nothing - which is also why the styled annotation panel lives in
`ui-core` and not here: a design system inside `adapters/react` would be the first
thing an embedder had to fight.

## Related

[`docs/content/annotations.md`](../../annotations.md) covers the behaviour - the tools,
the shortcut table, the ceiling on zoom.
