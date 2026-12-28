# Navigation

This page defines the browser sitemap and the rules for moving between screens. Each sub-view
provides a way back to its parent so that links and reloads lead to the same destination.
See [The browser client](../ui.md) and [App architecture](../architecture/frontend/app.md) for
the routing implementation.

## The sitemap

Navigation maps 1:1 to domain objects. This is the target structure; where implementation
differs, implementation is what is wrong. **Any change that moves a screen, adds or removes a
section or nav entry, or changes an entry point updates this block in the same pull request.**

```
/                                  → /projects (no Home page; the list is the front door)
/projects                          Projects list (rail destination)
/models                            Models — model connections as cards (workspace-scoped)
/settings                          → redirects to /settings/appearance, replacing the history entry
/settings/<section>                Settings (rail destination) — one page: what this browser keeps,
                                   then what the workspace runs with; each section is a path
                                   segment and a place on the page, named in the index column:
    appearance                       Appearance — the theme: System, Light or Dark (this browser)
    browser                          Layout and tips — Keep drawing tool between frames (the editor's
                                     continuous-annotation preference), Reset layout and Show
                                     dismissed tips again
    access                           Access — which credential this browser uses; Use a different
                                     token, and Sign out on a token (this browser)
                                     under Workspace, read-only:
    integrations                     Integrations — MLflow tracking status (GET /settings) and a
                                     link to Models, read-only
    server                           Server — the job executor's variables and defaults, read-only
    about                            About — the version the server reports (GET /health)
/settings/projects/:id             → redirects to /projects/:id/overview, replacing the history entry:
                                   a project's details are its menu's Edit details… now
/projects/:id                      → redirects to /projects/:id/overview
/projects/:id/<section>            Project — sections as path segments, drawn as a section
                                   toolbar across the pane at ≥lg and a tab strip below, in
                                   this order (segment → the label a person reads):
    overview                         Overview (console) — the project's batches are listed here
                                     and opened in a panel beside the table (?batch=:batchId,
                                     written with replace; closing removes it)
    images                           Assets — every image ingested, regardless of batch or
                                     dataset membership; read-only. Narrowed by source
                                     chips (component state) or to one batch (?batch=:batchId,
                                     written with replace; the chip's × removes it) — the
                                     Overview's batch panel links to it; an image opens in a
                                     viewer dialog (component state, no route of its own)
    schema                           Classes (contract)
                                       ├─ History: a panel INSIDE Classes, not a sibling; View shows a
                                       │  version read-only in the section's own table
                                       └─ frames in the way: a dialog opened from Classes; each row opens
                                          the holding batch's panel on the Overview, once per batch
    dataset                          Dataset — a section, not a buried route; a line of versions
                                       (component state, the working copy by default): the
                                       open version's facts over the docked releases, and the wall;
                                       a release's export is a section of its facts, and the
                                       project's recipes are chosen there, each written in a
                                       dialog over the page; the wall shows the open version's
                                       Images or its Analytics (component state, Images by
                                       default), and its metric, filters and selection are
                                       component state too
    (any section)?add=images         Add images — a three-step dialog over the section it was
                                     opened from (written with replace; closing removes it)
/jobs/:jobId                       Annotator (outside the shell: full viewport, no rail)

Redirects kept as promises (a bookmarked URL is one):
/projects/:id?tab=X             → /projects/:id/X, every other query parameter kept;
                                  `versions` → schema, an unknown X (`batches` among them)
                                  → overview
/projects/:id/batches           → /projects/:id/overview, replacing the history entry: it was
                                  a section until the batch list moved onto the Overview
/projects/:id/batches/:batchId  → /projects/:id/overview?batch=:batchId, replacing the history
                                  entry: it was a page of the batch's own (a gallery) until the
                                  batch moved into the Overview's panel
/projects/:id/ingest            → /projects/:id/overview?add=images, replacing the history
                                  entry: Add images was a page until it became a dialog
/inference                      → /models, the page's address before it was named for
                                  the noun it catalogues
```

The section order is work order: what a project *is* and what needs doing (Overview, where its
batches are listed and opened), what came *in* (Assets — every one), what it *means* (Classes),
what came *out* (Dataset). A project has four sections.

**Batches have no section and no page of their own.** A batch is listed on the Overview's
Batches table and opened from there, in a panel beside the table (a sheet below `lg`). The open
batch is the Overview's `?batch=` query parameter, so a reload or a pasted link opens the same
panel; it is written with `replace`, because walking through batches one after another is
looking, not going, and closing the panel removes it. The table is paged ten to a page from its
band, so a batch named by the URL, or stepped to from its panel, brings its own page into view. Everything that names a batch — Add images'
*Open the batch*, the annotator's way back, a correction's lineage, a pre-label dialog's link —
opens it there (`PARENT.batch`). The old addresses redirect to the Overview, replacing the
history entry: `/projects/:id/batches`, which was a section, and
`/projects/:id/batches/:batchId`, which was a page.

**A batch's images are the Assets section narrowed, not a page of the batch.** The Overview's
panel links, from the count on its Images property, to `/projects/:id/images?batch=:batchId` (`PARENT.batchAssets`, a navigation: it is
another section). The parameter shares its name with the panel's and is read only on its own
section — Assets ignores the Overview's `?batch=`, and leaving a section drops it. The section
reads the batch's listing only once the project's batches hold it (an id they do not hold is
*Unknown batch*, and nothing of another project is fetched), names the batch in a removable chip, and the chip's × removes the
parameter with `replace`, because lifting a filter is looking, not going.

**A section's label is not its segment.** The segments stay the product's nouns —
`/projects/:id/schema` is what links, the CLI and the API call it — while the labels are the
words a person reads: Classes for `schema`, Assets for `images`. A bookmarked URL is a promise, so a relabel never
renames a segment; `images` is the one segment added, and it is new rather than renamed. Where
this page says *Batches* or *Schema* as a domain concept it means the batch or the schema, not a
section.

**Single route definition site**: `frontend/app/src/routes.tsx`. No routes are defined
elsewhere, every destination is declared in its `PARENT` map, and `ui-core` imports no router —
so `resolveProjectTab` can only say what a stale `?tab=` value resolves to, never change the
URL. An unknown section segment is a 404, because nothing ever linked to one; an unknown
`?tab=` value redirects to `overview`, because old links exist.

## Page titles

Every page sets the browser tab's title: its parts joined by ` · `, the most specific first
because tabs cut the end, and `VisionSet` last. A title names the page before its records are
read and adds their names once they are.

| Route | Title |
| --- | --- |
| `/projects`, `/models` | `Projects · VisionSet`, `Models · VisionSet` |
| `/settings/<section>` | `<section label> · Settings · VisionSet` |
| `/projects/:id/<section>` | `<section label> · <project> · VisionSet` |
| `?add=images` over a section | `Add images · <project> · VisionSet` |
| `/jobs/:jobId` | `Annotate · <batch> · <project> · VisionSet` |
| an unknown address | `Page not found · VisionSet` |

A redirect takes the title of where it lands. Titles are the host's, set in
`frontend/app/src/shell/PageTitle.tsx` from the queries the screens already share; `ui-core`
sets none.

## Entry points

- **Annotate enters by job.** A project's `Annotate` control opens the chosen `in_annotation`
  batch's one job directly (`/jobs/:jobId`) when it has exactly one, and the batch's panel
  otherwise — the panel lists the jobs, each with its own *Open*, so it is where a job is
  chosen when there are several, and the job's own door is the only door. The panel's top
  bar carries the `approved → in_annotation` transition, and an *Annotate* only for a batch
  with exactly one job. Opening a job only navigates: the editor itself takes a `pending` job to
  `in_progress` when it opens it.
- **Per-frame work happens in the annotator, not beside the batch.** The panel states a batch's
  facts and its jobs; it draws no frames. Looking at a job's frames, moving them through the
  states and picking among them is the editor's (its frame dock's panel of frames, and its job review —
  a dialog, not a route, where the undecided frames are settled and the job finished), so a batch-wide
  grid never sits beneath a per-job control with two scopes for the same frames.
- **A correction batch is reached from the batch that needs correcting**, never from a "new
  batch" form: the panel's top bar offers it (*Correct*) on a `completed` batch, capability-gated, and the
  new correction then opens in the panel. The annotator's read-only notice *links* to it
  rather than duplicating it — a second place batches are made is a second place the rules can
  drift.
- **Dataset is first-class.** It is the product's central object and is reachable in ≤1 click
  from any project section. It is never gated behind, or discoverable only through, onboarding.
- **The 4-step checklist is onboarding, not navigation.** It gates nothing and is never the
  sole path to a screen, and it retires itself twice over: when the journey is finished, and
  when somebody dismisses it. Dismissal is per project and persisted.

## What is a section, and what is a subsection

- **Recipes live in a release's export**, not a section of their own and not shelved beside the
  versions: a recipe is a named project resource with no state that exists for an export, so it
  is chosen, written, edited and deleted where it is used — the Export section's recipe select,
  with a "+" beside its label that writes a new one. Each opens in a dialog over the page, never
  on a route.
- **Editing a class happens in a panel at the right of the Classes section, not on a route or a sub-view.**
  The section is a table of classes; a row opens its class in the class panel, and closing it
  returns to the same table, focus on that row. Which class is open
  is component state and not the URL - nobody links to "the open class", the same test that keeps
  the version being read out of the address. A published version's rows open too, to read the class
  in full; they never open to edit.
- **Version history lives inside the Classes section**, not beside it, as a panel opened from
  the section's band (the **History** icon button, beside **New**): every version on a graph of lanes, each opening on a
  press, with **Restore** on its line. A version opens in the section's own table, read-only and
  marked against the one before it, under a head that leads back to the draft, steps to the older
  and newer versions (`[` and `]`), and restores it - and which version is shown is component
  state, not the URL. What saving the draft would publish is not a place either: it rises in the
  section's commit bar once the draft holds something. `?tab=versions` survives as a redirect
  and does not appear in the navigation.
- **The frames blocking a narrowing are a dialog over Classes, not a screen** — a view *of*
  the draft the editor is showing, reached from the commit bar's *frames in the way* badge, from a Save
  the preview refuses, and from a class removal it refuses. A row links to **every** batch
  holding its frame rather than one, because an annotation carries an `asset_id` and no batch.
  It shows a window of the frames and states the total as text rather than a "see all": the
  destination such a control would need is a view narrowed to exactly those frames, and the
  Assets section, which lists every image of the project and narrows only by source, has no
  such filter.

## Two dashboards, and what separates them

**Not mounted by the standalone app.** The Home route was removed: `/` redirects to the project list, and the rail carries no Home entry. `HomeScreen` and `GET /home` still exist (a reusable `ui-core` screen and its API read), and what follows describes them for a host that mounts it.

**Home is the workspace's dashboard; Overview is the project's.** They do not overlap, because
they answer different questions: Home asks *what is waiting on me, anywhere*, which no single
project can answer, and Overview asks *what does this project hold*. So Home carries nothing
project-scoped — no class distribution, no samples, no schema state — and every row on it is a
deep link into the screen that owns the thing. Home's resume target is **derived, never
persisted**. The server ranks eligible work using `annotation_job_asset.touched_at` and falls
back to progress for batches without a recorded touch.

**Overview never duplicates a section's full function.** A number on it that has a section to
answer it is a *door* into that section: the whole card is a real button, keyboard-reachable and
announced as an action (Assets, Classes and In dataset); *Done* is a plain figure, because
the batches that answer it are the panel directly below. The four figures are four equal cards,
each with a meter where the number is a share of something and at most one action - a pointer,
labelled from what the batches declare (*Review draft*, *Review and add to dataset*, *Publish a
release*), that opens the place where the action lives. *Done* counts the images a person has
decided, read from the batches' progress - the images of every batch that has been cut into
jobs, less those still unannotated and those holding only an unjudged model draft - and its
context line says how many are left, so the two always add up; it does not use the project
statistics' `annotated_pct`, which counts model drafts nobody has reviewed. The active schema
version is not a chip above the page; it is the Classes section's to say. A section with nothing
yet says so in words rather than showing a zero. There is no releases panel: the *In dataset*
card says what no release holds yet and points at the Dataset's releases. The *Classes* card,
last of the four, counts the classes, shows their distribution as a donut in its hover card, and
opens the Classes section, where the full legend lives. A batch's row opens its panel - its jobs, who holds them and how far each
has come - except a draft's, which opens its approval: approving is the one thing a draft is
opened for, and once approved the panel opens on the batch's next step. Its pointers ("Review and
approve", "Review and start", "Review and add to dataset", "Annotate") live in the row's menu -
behind its `⋯` and a right-click on the row, one list; nothing appears on hover - and are labelled from the batch's `allowed_actions`; they open the
batch's panel (a draft's, its approval; *Annotate* on a batch of one job, that job), where the
action itself lives with its gating and refusals. A batch that
declares `rename` also has *Rename…* there. The menu ends, in a group of its own, with
*Delete batch…*, which opens the panel's confirmation where the person is; a batch that does not
declare `delete` keeps the entry, disabled with its reason. Browsing images is the Assets section's job, not the Overview's.

**The Overview acts on nothing except batches, and why.** A batch has no section and no page
of its own - the Overview is where batches are listed - so what a batch may be asked to do is
done here, in its panel's top bar - and, for renaming and deleting, its row's menu too. The project-wide **Auto-label** dialog runs a
model over the batches that declare `pre_label`: it opens from a line between the Batches band
and the table while images are waiting for labels, or from the band's quiet icon once that line
is put away. A batch that declares it offers the same dialog over itself alone from its row menu
and its panel's top bar. The panel - a sheet over the page's scrim, put away by a press outside it
and resized from its left edge, with no footer - holds every other action at the end of its top
bar, each a ghost button, icons named by their tooltips and *Annotate* and *Correct* by their
own words: *delete*, *rename* and, on a completed batch, *Correct* first, then, past a hairline, **one
forward control per state** - approve, start annotating, annotate, *complete* (whose
confirmation holds the *add to the dataset* switch) and *add to dataset*. Each is offered from
the batch's `allowed_actions` - a withheld one stays, disabled with its reason - each with its
own gating and refusals, and its outcome or refusal said in a toast that names the batch. The interface says *add to dataset* for what the kernel, API, CLI and MCP call
`promote`: the same operation, named for what a person sees it do. Nothing else on the Overview mutates: the numbers, the class rail and the
images are pointers. **Add images** and **Annotate** end the batches band, after its tools and a hairline: Add images, a `ghost` icon button,
opens the dialog whose result is a new batch (see *Inside a project*); Annotate, the page's filled control, is drawn
only while a batch is open for annotation. While the band cannot be drawn - the counts or the
batches still loading, or failed - Add images is the project bar's overflow's first entry
instead, so the Overview never loses its way to it.

## Ways out

- **A sub-view inside a project carries one way out, and a section carries none.** With the
  project's sections in a toolbar, the open projects in tabs and the workspace's
  destinations on the rail, an ancestor chain inside a project says nothing they do not. So a page that sits *below*
  a section would carry one control back to the level above it (`patterns/BackLink.tsx`:
  `← <project name>`), and a section — the four sections of a project — carries nothing: the
  toolbar is its way around and the rail's *Projects* its way up. There is no such page today:
  Add images, the last one, is a dialog over the section it was opened from, and closing it is
  its way out. The annotation editor keeps its own arrow for the same reason —
  it is a tool that takes the whole screen, and its arrow means *up* to the batch.
- **Structural, never `navigate(-1)`.** History is not a parent: it means the previous
  frame when you walked through a job, nothing at all on a fresh tab, and one asset at a time after walking
  forward through a job. Every destination has to be the same however the page was reached
  — clicked through, pasted, reloaded, or walked forward from a sibling. The destinations
  live in one `PARENT` table in `app/src/routes.tsx`, because a destination is a fact about
  the route table and `ui-core` deliberately has no router.
- **A project's section is a level.** Sections are path segments
  (`/projects/:id/schema`) because somebody links to one and returns to it — that makes it
  somewhere you were, so it is somewhere you can be sent back to. The annotator's way up is
  the batch's panel on the Overview, because that is where the project's batches are listed and
  the job was opened from. Deleting a batch from its panel closes the panel and stays there.
- **The affordance names its destination.** "Back" alone is a promise about history;
  "Overview", or a project's own name, is a promise about structure — the one the control
  can keep. A name that has not loaded yet falls back to the noun (`parentLabel`) rather
  than to nothing, so the control does not change width under a cursor that is already
  aiming at it; the full label rides in `title` where the width cuts it short.
- **Placement follows the pane.** On a padded page the control is the first thing above the
  page header — a ghost `xs` button, pulled left by the gutter so its label aligns with the
  `<h1>` beneath it. On the full-bleed annotation editor it is the first control in the
  bar, a ghost back-arrow heading the tool rail's column, because the bar's breadcrumb
  beside it already names the batch it returns to.
- **A screen takes navigation as an optional callback, never a route.** `ui-core` may not
  import a router, so a host that has nowhere to send anybody renders no control rather
  than a dead one. The host spells every URL; the screen supplies every label.

## Inside a project

- **The sections are a toolbar across the pane.** At `lg` and above, every route under
  `/projects/:id/` — the four sections (Overview, Assets, Classes, Dataset), and the Add images
  dialog over whichever is open — renders under a 48px project bar that spans the pane from the
  rail's edge, directly under the open-project tabs (`patterns/ProjectNav.tsx`'s `bar`
  layout, laid out by `ProjectShell`, composed by `screens/ProjectFrame.tsx`). It replaced a
  180px column: the toolbar costs height the pages have to spare instead of width the panel
  and the tables need. It renders nowhere else: not on the project list, Models, or
  the annotator — the one page of a project that stands outside its frame, because an
  editor needs the whole screen. A dialog over a section — Add images among them — leaves that
  section lit underneath. Under the toolbar a section reads
  in the padded, capped column every page does — except **Assets**, which lays its grid and the
  selected image across the whole pane (`ProjectShell`'s `bleed`) and fits the window, so only
  its grid scrolls.
- **The bar is the section's header.** Sections draw no header of their own: the open tab
  names the page (each section keeps an `sr-only` `h1`), and the bar carries, left to right,
  one tab per section — a real link with `aria-current="page"`, the section's count beside
  its name — then one line about the open section after a hairline divider, then the
  section's actions and the overflow. The line says what the counts do not: the project's
  description on Overview (or how far labelling has come, without one), the version in force
  on Classes, the latest release on Dataset; Assets has none, because its own band describes
  its sources. The counts arrive together, once every one has answered, and a tab keeps its
  width when it opens (its medium-weight label is reserved underneath), so changing section
  moves nothing in the bar.
- **A section the project cannot open yet is withheld, not hidden.** A project with no images has
  nothing a dataset could hold, so its **Dataset** tab is drawn muted and disabled, its reason in
  its tooltip (*Add images first — the dataset is built from them*), focusable so the keyboard
  reaches the reason, and pressing it goes nowhere. Its address — typed, pasted, bookmarked —
  resolves to the Overview and is replaced there, like any section the screen does not offer
  (`withheldSections` in `patterns/projectSections.ts`, read by `ProjectFrame` for the bar and by
  `ProjectScreen` for the address). Overview, Assets and Classes stay open: classes can be defined
  before any image. While the project's count is still loading nothing is withheld, so a full
  project never flickers a disabled tab; the first images open the Dataset in place.
- **The bar offers what the open section is about, and only that.** Overview: nothing — its
  **Add images** (a `ghost` icon button) and **Annotate** (filled, only while a batch is open for annotation)
  end the batches band, beside the batches they act on, and an Overview with no images yet
  makes its invitation's Add images the filled one; while neither is drawn (the page's reads
  pending or failed), Add images is the overflow's first entry. Assets: nothing — its **Add images**, a `ghost` icon
  button, ends the section's band after its tools, and an empty section's invitation carries it; while
  neither is drawn (the first page pending or failed), it is the overflow's first entry. Classes: none in the bar — **New**
  sits in the section's band beside the History icon button while the draft has classes (the
  empty table keeps its own **New class**; a past version, which nobody adds to, offers none),
  stepping back to `outline` while the commit bar's **Save version** is up. Dataset: **Publish release**. On Classes and Dataset, Add
  images is the overflow's first entry, so it is one click from every section without
  crowding the sections it is not about; the overflow also holds Rename and Delete project.
  A section's own actions belong to state the section holds (the class dialog, the publish
  dialog), so the section renders them and they portal into the bar
  (`patterns/SectionActions.tsx`). Labels are the fewest words that still say what happens,
  each after an icon. One filled control per view still holds: the Add images dialog's footer
  has its own, over a scrim, so the bar's is out of reach while it is open. The Dataset
  draws *Publish release* for the working copy and nothing for a release, whose export is a
  section of its facts in the column.
- **The Dataset's views are component state.** Which version is open is chosen in the
  section's left column, and a recipe is a dialog; none is a path segment or a
  query parameter, on the rule below that not everything selectable is a place.
- **Analytics is a view of the open version, not a section or a route.** A switch at the end
  of the wall's band (*Images*, *Analytics*) turns the wall into the version measured: one
  metric's bars, a grid of the picture for where labels sit, or the map of the dataset's embeddings, beside a gallery of the occurrences behind them (`dataset/analytics/`), for the
  working copy and for any release. Which view is shown is the host's dataset `tab`
  (`analytics`), held as component state; the metric, the filters, the selected bar and the
  picked occurrence are the view's own (`useAnalyticsViewState`, the one seam a host could later
  move into its URL). None of it is in the address today. A version with no assets is withheld,
  not hidden: the switch's Analytics is disabled with its reason beside it (*Nothing to measure
  yet — add a batch to the dataset first*, or *This release holds no assets to measure*), and
  while the working copy's count is loading nothing is withheld. A project with no images never
  reaches it, because its Dataset tab is withheld first.
- **A comparison is a mode of that view, not a place.** *Compare*, in the Analytics band, puts two
  [sides](../analytics.md#comparing-in-the-browser) where the open version's own answer was, and
  *Stop comparing* brings that answer back. The sides are the view's own state: opening another
  version ends the comparison, and the address does not change.
- **A saved view is not a place either.** *Saved views*, in the Analytics band, opens the
  project's [curation views](../curation.md#in-the-browser) in a sheet over the page; which one is
  open is the sheet's own state. *Open in Analytics* opens the version the view was saved for and
  hands the view its starting state once, so coming back to that version later starts afresh. The
  address does not change.
- **A created correction opens where every batch does.** *Correct selection*, in the Analytics
  gallery, is a dialog over the page; *Open batch* on what it created leaves for the Overview's
  batch panel (`?batch=`).
- **The project's identity is the open-project tab, not a line above the content.** The tab
  across the top already names the project, so no eyebrow line carries the name or an
  active-version chip over the content. The schema version shows where it is used — in the
  Classes section and its bar line (`Version 4 in force`), on each batch that pins one, and
  in the annotator's frame information card. The description shows on Overview only, as its bar line.
- **Below `lg` the same component becomes the tab strip.** The tab list sits on the left
  with the section's actions and the overflow on its right, the content in the panel
  beneath; the switch is a `matchMedia` answer, so one navigation is in
  the DOM at a time and nothing is read twice. Same items, same data, two layouts.
- **The bar's surface is `background` with a hairline**, not the chrome's `sidebar-*`
  tokens: it belongs to one project and reads as part of the page, where the rail, the tabs
  and the status bar belong to the workspace.

## The workbench frame

- **Every page but the annotator sits in one frame**: the rail on the left, the open-project
  tabs across the top, the status bar along the bottom (`app/src/shell/AppShell.tsx`). The
  document scrolls; the rail and the tabs stick to the top and the status bar to the
  bottom. The annotator stands outside the shell: the whole viewport, with no main rail,
  no tabs and no status bar, because its fit zoom is measured off its pane. It is left by
  its own back control (see *Ways out*), not by the rail, and ⌘B does nothing there.
- **Visiting a project opens its tab, and the tab stays until it is closed.** Projects are
  held the way an editor holds files: two projects are one click apart, not a trip through
  the list. A tab is a real link to the last address you were at inside that project, so
  returning lands where you left. Closing the open tab goes to the tab that slides into its
  place, or to the project list when it was the last. The `+` at the end of the strip opens
  any project not already open. The list persists per browser (`localStorage`, capped at
  eight, oldest dropped first); a tab whose project the server answers 404 for closes
  itself (`app/src/shell/openProjects.ts`, `ProjectTabs.tsx`).
- **Tabs that do not fit fold; the open one never does.** A tab keeps its natural width,
  sized to the name up to 208px, so no name is cut to make room for another. The tabs that
  fit are drawn in order and the rest fold behind an *N more* control before the `+`, whose
  menu opens a folded project or closes one in place (its ×, or Delete on the row). The
  open tab is always drawn: past the edge it takes the last slots in its own order, and what
  it displaces folds. The fold point is measured from the names as drawn, so it moves with
  the window and with a name that arrives late (`foldTabs`).
- **The tabs are not a second sitemap.** They are a shortcut to project routes that already
  exist, and carry no destination of their own; the project list on the rail stays the one
  place that answers "what projects exist".
- **The status bar states, and changes nothing.** Two halves. At the left, the page's own
  facts, written there by the screen (`ui-core`'s `PageStatus`): what the list on screen
  adds up to - *13 assets · 11 to annotate*, *3 ready · 1 not set up* - which the page then does
  not repeat. How many rows the list holds, and of how many while a filter narrows it, is the
  paged table's footer's (`DESIGN.md`, *Paging a table*), not the bar's. At the right, the workspace's: any
  weight download in flight with its progress, how many model connections are ready, and
  which credential this page is using - read from the server through the same queries and
  predicates the Models page uses. Its models summary links to Models; on Models it and the
  downloads step aside, because the grid shows every state and run. It draws no health
  light: one failed read is not proof the server is down.

## The rail

- **The rail is for top-level destinations only.** Per-screen return navigation never lives
  on it — that is what lets it name where it goes. A rail destination has no way out of
  its own, for the reason a section has none: the rail *is* it, and a second answer to
  "where am I" inside the pane would contradict it.
- **What earns a rail entry**: a workspace-level destination that has nowhere else to live —
  an object every project uses, or the page that holds the workspace's and this browser's
  settings. Model connections carry no project id, so a project tab would state a scope the
  object does not have. Settings lists a project only once it is open as a tab, and only to
  edit its name and description or delete it, which the project's own overflow also offers.
  A destination that belongs to one project does not qualify, however often it is visited:
  a project's sections are its bar's tabs. The current entries: the mark, Projects, Models,
  the collapse toggle in the mark's row, and Settings at the bottom — nothing else. The theme left the rail for Settings
  (#1285), and so did the credential (Settings > Access): a preference or an account-like
  control never needs a rail slot of its own. The Models entry is named for the
  noun it lists — the models a workspace can run — rather than for one use of them, and its
  route is `/models`; `/inference`, the address it had before, redirects there.
- **Settings is one entry, one page, with its sections in the URL.** The rail links to
  `/settings`, which redirects to the first section with `replace`, as a bare project URL
  does; the entry is current (`aria-current="page"`) on `/settings` and every path under it.
  Every section is on the one page; its segment is a place on it. Opening an address puts
  the page on that section; as the person scrolls, the index marks the section being read
  (`aria-current="location"`) and the address follows with `replace`, so it can be shared
  and Back leaves Settings rather than walking the scroll; a press on the index scrolls
  there. A section joins the page only when it has content; an unknown segment is a 404.
  The sections are Appearance, Layout and tips and Access under *This browser*, then Integrations,
  Server and About under *Workspace*, so a workspace fact is never read as a preference
  this browser keeps. Projects are not in Settings: `/settings/projects/:id` redirects to
  the project, whose menu edits its details.
- **The rail collapses and expands**: 56px collapsed (`--spacing-rail`, the default), 240px
  expanded (`--spacing-rail-expanded`), toggled with ⌘B / Ctrl+B or from the rail's top row,
  and remembered per browser (`app/src/shell/railState.ts`). Collapsed, the mark is the
  expand button — it turns into the panel icon under the pointer or focus; expanded, the
  collapse button — the same 32px square — sits at the right end of the logo's row, ending
  where the rows end. Collapsed there are **no labels anywhere**: every entry is an icon whose
  label is its accessible name and its tooltip (the toggle's tooltip also shows ⌘B). Expanded,
  the full logo and the labels show, and the tooltips go. Every icon sits in the same 40px
  slot centred at x = 28 in both states, the logo's mark on that axis, so expanding only adds
  labels.
- **The rail keeps to the frame's lines.** Rows are 36px on a 40px pitch inside an 8px inset
  on both sides (the rail's edge is drawn outside its width), with hit areas grown to the
  pitch. The first row is centred on y = 60 — the tab strip's 36px plus half of the 48px
  header every page opens with — so the current destination sits on its page's title line.
  Settings ends 6px above a 28px foot that carries
  the status bar's hairline across the rail, as the mark's row carries the tab strip's: nothing
  sits across either line.
- **Current, inside and hovered never look alike.** Current (`aria-current="page"`): the
  `sidebar-accent` surface, an inset ring, the medium weight and full ink — the ring and the
  weight tell it apart without colour. Inside: Projects, while one of its projects is open,
  keeps full ink and weight and drops the surface, because the "here" is the section lit in
  the project bar's tabs. Hovered: the surface at 60%, no ring, no weight.
- **The theme is chosen in Settings, and the screens only follow it.** Settings > Appearance
  offers System, Light and Dark as three radio tiles, each drawing a small preview of its
  theme. System follows `prefers-color-scheme`, light when the system says nothing, and keeps
  following it live. The choice is kept per browser through `ui-core`'s `data/prefs.ts`, never
  on the server. `index.html` sets `.dark` on `<html>` before the first paint and `main.tsx`
  takes over from it (`startTheme` in `ui-core`'s `lib/theme.ts`), so a page never paints in
  the wrong theme first. A screen reads the theme only from `.dark` (`useTheme`) and never
  sets it: `SettingsScreen` takes the current choice from its host (`theme`) and hands a new
  one back (`onThemeChange`), so a host that mounts the screens keeps its own theme state.
- **The change is instant.** A panel flipped many times a day — by a chord as often as not —
  is where motion costs more than it tells, and animating the width would re-lay out the
  Overview's panel and the tables beside it on every frame. The labels do not fade in either.
  The pages beside the rail reflow once, to the new width.

## The browser, and what belongs in the URL

- **The browser's Back button stays correct, and is never the only way out.** Nothing here
  replaces it; a `replace` navigation is still right where a change is a view of the same
  resource rather than a place (a project's section, or the annotator's current asset). A
  URL that no longer describes what is on screen is not a place you can send somebody, and
  `replace` is what stops Back from walking back through sections — or one picture at a
  time through an annotation session.
- **A control that means "show me more of what I am already in" does not navigate.** The
  annotation page's arrow means *up*: it exits to the batch, saving first. The frame dock's grid button
  means *switch frames* — so it opens the job's frames over the picture, inside the editor, and
  the URL does not move. Going up and looking at your own frames are different intentions, and only one
  of them is a reason to leave. The overlay is a switcher and nothing else: no batch
  actions, no selection, no route change.
- **Not everything selectable is a place.** A project's section is a path segment because
  somebody links to it and returns to it; the schema version somebody is glancing at is
  component state, because it is a lens on the section they are already in. The test is whether the thing
  survives being pasted to a colleague as a destination — if the answer is "they would want
  the current one instead", it is view state and the URL should not carry it. Getting this
  wrong in the other direction is worse than it looks: `ui-core` has no router, so every
  URL-borne choice has to be threaded through the host as a prop and a callback.
