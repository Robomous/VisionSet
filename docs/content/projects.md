# Projects

A project groups the assets, sources, annotation schemas, batches, and releases for one
dataset. Creating a project also creates its empty [dataset](datasets.md), called the trunk.
Publish an [annotation schema](schemas.md) before opening a batch for labeling.

Use `ProjectService` to create, update, or delete a project.

```python
from visionset.kernel.services import ProjectService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    projects = ProjectService(workspace)

    project = projects.create("Speed limits", "urban, 30-50 km/h")
    projects.get_dataset(project.id)  # created with it, empty, same name
    projects.rename(project.id, "Speed signs")
    projects.update(project.id, description="urban and rural")  # "" clears it
    projects.list()
    projects.delete(project.id, confirm=True)
```

**Over HTTP:** `POST`/`GET /projects`, `GET`/`PATCH`/`DELETE /projects/{project_id}`, where
`PATCH` takes `name`, `description` or both and `DELETE` needs `?confirm=true`. The semantics below are the same ones - the
REST surface is a thin client of this service. See [api.md](api.md) for the conventions and
`openapi.json` for the exact shapes.

## The image that stands for a project

`preview` names a project's picture for a listing - the first asset of its earliest-created
batch that has one - and `previews` resolves every project's in one walk. The choice is
deliberately stable: the picture does not move as later batches arrive. Over HTTP the same
fact travels on `ProjectOut` as `thumbnail_asset_id` and `thumbnail_hash`, and the CLI's
`--json` and the MCP project payloads carry the same two fields. Both are null for a project
with no images; an id beside a null hash names an asset whose preview was never cached, so a
client shows a placeholder without fetching anything.

## What each listed project carries

`digests` computes, in one unit of work for the whole workspace, the numbers a dense project
table needs per row, and `GET /projects` returns each project as `ProjectListItemOut`: every
`ProjectOut` field plus a `digest` (the single-project routes stay on `ProjectOut`). `visionset
project list --json` and the MCP `list_projects` return the same items through `wire.project_list_item`. The digest
holds the counts `stats` defines (`asset_count`, `annotated_asset_count`, `annotated_fraction`,
`class_count`), `batch_count`, the work waiting in `in_annotation` batches (`frames_left` for
labeling, `frames_in_review` for review), `dataset_asset_count`, `latest_release` (`tag`,
`asset_count`, `published_at`), `last_activity_at` (the newest of the four moments the home
page's activity feed dates, null when none is recorded) and a `stage`. The stage describes where
the project is - first match wins: `empty` (no assets), `in_review`, `annotating`, `to_promote`
(a completed batch has labeled assets the dataset lacks - what `promote` would still add),
`unreleased` (the dataset is non-empty and has no release, or its change log has an entry after
the newest release), `not_started` (assets, nothing in the dataset), `up_to_date`. It is a
description, not a capability: it never decides what may be done, and a client must not gate an
action on it.

## When a project was made

`Project.created_at` is stamped in UTC when `create` runs. It is `None` for a project written
before the workspace recorded it: the storage keeps no moment for those rows, only their insertion
order, and nothing invents a date. `list` keeps returning projects in the order they were created,
oldest first, on every surface - the SDK, `GET /projects`, `visionset project list` and the MCP
tools. `ProjectOut` carries the stamp as `created_at`, a timestamp or null, and the CLI's `--json`
and the MCP project payloads carry the same field.

The Projects screen is the one place the order is turned around. It shows a **Created** column -
"2d ago" inside a week, the date beyond it, a dash for a project with no stamp - and lists newest
first by default; the column header flips to oldest first. The order is applied in the browser
over the list it already holds, and projects without a stamp sit at the end in both directions,
in the order they were created, so a missing date never places a row among the dated ones.

## The project-dataset relation is 1:1

The dataset **is** the curated state of the project, not a thing kept beside it. Three
consequences, and all three are enforced rather than documented:

- `create` writes the project row and the dataset row in **one transaction**. If the name
  is taken, or anything else refuses, neither row lands - there is no window in which a
  project exists without its dataset.
- The dataset takes the project's name, and `rename` moves both together in one
  transaction. Letting them drift would make "the dataset is the project's curated state"
  a claim the data no longer supports.
- `get_dataset` reads the single dataset row. Finding none, or more than one, raises
  `WorkspaceCorrupt` rather than picking one: the invariant is broken on disk, and guessing
  would hide it.

What *fills* that dataset is `DatasetService`, not this one: assets enter it by promotion from
a completed batch and leave it by curation, each mutation appending to an audit log. See
[datasets.md](datasets.md). `ProjectService` keeps only the parts that are the project's - the
row's existence and its name.

Names follow the workspace rule - unique per workspace, ignoring case and surrounding
whitespace, NFC-normalized on the way in. See
[workspaces.md § Project names](workspaces.md#project-names) for why that rule is enforced
in two places. `rename` passes `exclude=project_id`, so correcting only the capitalization
of a name is not a collision with itself.

## Editing a project

`update(project_id, name=..., description=...)` changes either field or both in one unit of work,
so a refused rename applies no description either. `None` leaves a field alone. A description that
is blank once stripped clears it; any other is stored as written. A new name renames the dataset
with it, as `rename` does, and the dataset's own description is never touched. `rename` is
`update` with a name only.

Every surface reaches the same method with the same fields: `PATCH /projects/{project_id}` with
`name`, `description` or both, where an omitted or null field is left alone; `visionset project
update PROJECT [--name NAME] [--description TEXT]`, which needs at least one; and the MCP tool
`update_project` with optional `name` and `description`. A rename keeps the project's id, so
every script and stored reference that holds the id keeps working. It is not gated on any surface:
it destroys nothing, and renaming back undoes it.

## At a terminal

```bash
visionset project create road-signs --description "Motorway signage"
visionset project list
visionset project update road-signs --description "Motorway and trunk-road signage"
visionset project update road-signs --name motorway-signs
visionset project delete motorway-signs            # states what goes, then asks; --yes skips it
```

`create` writes the project and its dataset in one transaction, and prints the new id on stdout
alone. `list` leads with the id, so `awk '{print $1}'` is stable even for a name holding internal
whitespace.

**Every downstream command takes `--project` / `-p`, and it accepts a name or an id.** A
well-formed UUID is treated as an id; anything else is a name, matched case-insensitively through
`ProjectService.get_by_name`. That method is a kernel read rather than a scan written in the CLI
because the comparison is not obvious and it is not the only one - a release tag is unique per
dataset and **case-sensitive**, the opposite rule - so a surface re-deriving either from prose would
eventually get one of them wrong.

A project whose *name* is a well-formed UUID string is unreachable by name. Harmless: the same
string reaches it as an id.

A rename is `update --name`, not a command of its own. `delete` prints the cascade described below
before it asks, and passes the answer down as `confirm`: declining, or a session with no terminal
to answer from, refuses with `CONFIRMATION_REQUIRED` and deletes nothing, so a script must say
`--yes`.

## Deleting a project

Deletion is guarded by a parameter, not by a prompt:

```python
projects.delete(project_id)  # ConfirmationRequired
projects.delete(project_id, confirm=True)  # gone
```

The kernel has no terminal and no user. Every surface - CLI, REST, MCP - asks in its own
idiom and passes the answer down, and refusing by default means a caller that forgets to
ask cannot delete anything by accident. A project id that does not exist raises
`ProjectNotFound` either way: nothing destructive is being guarded when there is no target.

### What it destroys

Metadata, and all of it. Every foreign key into the project subtree is `ON DELETE CASCADE`,
so a single statement takes the annotation schemas and drafts, sources, ingest jobs, assets,
annotations, batches, task groups, annotation jobs, preprocessing recipes, video imports,
tracks and frame occurrences, the dataset, its members, its change log and its releases. There is no hand-rolled cascade to keep in sync with the tables.

### What it never destroys

**Blobs.** Content is addressed by its SHA-256 hash and shared - the same bytes ingested
into two projects are one blob - so no project can know whether it is the last owner. A
release that named a hash keeps its bytes under `<root>/blobs/` even after the release row
is gone.

That is the safe default rather than an oversight: `BlobStore` has no `delete`, and
reclaiming space correctly needs workspace-wide reachability (which hashes are still named
by any asset or any release manifest, in any project). No such pass exists.
Deleting a project therefore frees rows, not disk.

## Errors

| Error | When |
| --- | --- |
| `ProjectNotFound` | No project with that id in this workspace. A project belonging to a *different* workspace reads as missing too - this service speaks for one workspace, and anything outside it is not its to describe. |
| `ProjectNameTaken` | Another project in this workspace holds the name. Also what the loser of a cross-process race gets: the unique index refuses the insert and the service re-raises it in this vocabulary. |
| `InvalidName` | The name is empty, blank once stripped, longer than 255 characters, or holds a control character or line break. |
| `ConfirmationRequired` | `delete` was called without `confirm=True`. |
| `WorkspaceCorrupt` | The project does not have exactly one dataset. |
