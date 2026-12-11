# usage: from visionset.mcp import schemas
"""Schema tools: read the contract, propose a change, apply one.

**The domain's own ``LabelClass`` is the parameter type**, not a hand-written
body. That is the opposite call from the REST surface, and the reason is that the
two surfaces publish their input schemas to different readers. FastAPI copies a
model's docstring verbatim into ``openapi.json`` and turns a PEP 695 alias into a
named component, so ``server/models.py`` keeps its own spellings; MCPServer puts
the same docstrings into ``$defs`` on the tool's ``inputSchema``, where they are
the best guidance an agent gets about what a class *is*. Re-spelling the model
here would throw that away and add a second definition to keep in step.

**Two corrections are applied to what it derives, once, in ``main.py``**: a
discriminated union's tag carries a default in the domain, so the derived schema
would show ``type`` as optional while pydantic needs it to pick a variant; and
``GeometryType`` names geometries no class can use yet. The published schema
marks the tag required and lists only the implemented geometries, which keeps the
domain model as the one definition without advertising either wart.

``list_schema_versions`` folds into ``get_schema``: which versions exist is one
list of integers, and shipping a tool to fetch it is a round trip for something
that fits in the answer to "what is the schema".

``preview_schema_change`` is where ``SchemaService.preview`` earns its place: an
agent is the caller plan-before-apply was waiting for, because it is how a model
finds out that a change it is about to make would orphan somebody's work — and
finding out *before* is the whole point.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import ConfigDict, Field, StrictBool, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.kernel.domain import (
    IMPLEMENTED_GEOMETRIES,
    DraftLabelClass,
    LabelClass,
    SchemaProvenance,
)
from visionset.kernel.services import (
    ProjectService,
    SchemaDraftService,
    SchemaService,
)
from visionset.mcp._errors import Refusal, refused
from visionset.mcp._resolve import ProjectRef
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes


@with_config(ConfigDict(extra="forbid"))
class SchemaRead(TypedDict):
    schema: shapes.SchemaVersion
    active_version: int
    available_versions: list[int]


@with_config(ConfigDict(extra="forbid"))
class SchemaDraftCleared(TypedDict):
    cleared: bool


ClassesParam = Annotated[
    list[LabelClass],
    Field(
        description=(
            "The complete list of label classes the new version declares. This is "
            "the whole contract, not a patch: a class left out is a class removed."
        )
    ),
]
"""The proposed classes, for the two tools that take a whole schema.

Module-level for the ``inspect.signature`` reason :data:`ProjectRef` is.
"""

KindParam = Annotated[
    SchemaProvenance,
    Field(
        description=(
            "Which draft to read or write. A project holds at most one draft per "
            "kind. Leave it at 'curated' unless you are specifically working the "
            "draft an annotation session opened."
        )
    ),
]
"""Which of a project's (at most two) drafts a call names."""

DraftClassesParam = Annotated[
    tuple[DraftLabelClass, ...],
    Field(
        description=(
            "The whole draft, replacing whatever it held. A class may be "
            "incomplete — no name yet, no geometry yet — a draft is where that is "
            "allowed. Sending only the classes you are adding deletes everyone "
            "else's: read the draft first and send the full list back."
        )
    ),
]
"""The proposed draft classes, permissive where :data:`ClassesParam` is strict."""

NoteParam = Annotated[
    str,
    Field(
        description=(
            "The version message this draft will publish under. Replaces "
            "whatever note the draft carried, the way `classes` does."
        )
    ),
]
"""The draft's version message, written and overwritten like its classes."""

RevisionParam = Annotated[
    int | None,
    Field(
        description=(
            "The revision you last read. Omit only to create a draft that does "
            "not exist yet — omitting it against an existing draft is refused, "
            "and so is a revision that is no longer current. Read the draft again "
            "and resend on top of what is there."
        )
    ),
]
"""The optimistic-concurrency token for :func:`set_schema_draft`."""

PublishRevisionParam = Annotated[
    int,
    Field(
        description=(
            "The draft's current revision, from `get_schema_draft` or the last "
            "`set_schema_draft`. Required — publishing is named, not assumed."
        )
    ),
]
"""The required revision :func:`publish_schema_draft` must be told."""

BasedOnParam = Annotated[
    int | None,
    Field(
        ge=1,
        description=(
            "The schema version this draft was seeded from — what tells a reader "
            "the draft is behind the active version. Omit to keep the version the "
            "draft already names; use `clear_based_on` to record none."
        ),
    ),
]
"""The version a draft was seeded from. Omitted keeps the stored value."""

ClearBasedOnParam = Annotated[
    StrictBool,
    Field(
        description=(
            "True records that this draft was seeded from no version. Cannot be "
            "combined with `based_on`."
        )
    ),
]
"""The explicit clear :data:`BasedOnParam` cannot spell, since omitted and null look alike."""

AllowDestructiveParam = Annotated[
    StrictBool,
    Field(
        description=(
            "Must be true to publish a change that removes or narrows something. "
            "Has no effect on an additive change, and none at all on a change "
            "that would orphan existing annotations — that one is refused outright."
        )
    ),
]
"""Whether a narrowing publish is allowed to proceed."""


def get_schema(
    project: ProjectRef,
    version: Annotated[
        int | None,
        Field(ge=1, description="A specific version to read. Omit for the active (highest) one."),
    ] = None,
) -> SchemaRead:
    """Read a project's annotation schema — which classes exist and what each may carry.

    Read this before writing any annotation: `add_annotations` judges every label
    against the version its batch pinned, and a class name or geometry the schema
    does not declare is refused. A class's `keypoints`, when not null, fixes how
    many points each of its keypoints annotations carries and what each one is. A
    class's `text`, when not null, names which of its attributes hold a text region's
    transcription, legibility and reading order.
    `available_versions` lists every version ever created, oldest first;
    `active_version` is the highest, which is what the next `approve_batch` will
    pin.

    A project that has never had `create_schema_version` called on it has no
    schema at all, and this reports that rather than inventing an empty one.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        service = SchemaService(workspace)
        versions = service.list_versions(resolved.id)
        found = (
            service.get_active(resolved.id)
            if version is None
            else service.get(resolved.id, version)
        )
    return {
        "schema": wire.schema_version(found),
        "active_version": versions[-1].version,
        "available_versions": [v.version for v in versions],
    }


def compare_schema_versions(
    project: ProjectRef,
    from_version: Annotated[int, Field(ge=1, description="The version to compare from, 1..N.")],
    to_version: Annotated[int, Field(ge=1, description="The version to compare to, 1..N.")],
) -> shapes.SchemaDiff:
    """Say what one schema version did to another. Writes nothing.

    The sibling of `preview_schema_change`, asked about two versions that already
    exist rather than about classes you are proposing. Both return the same
    classification; visionset://schema-changes says what additive and destructive
    mean.

    The caller this exists for is `repin_batch`. A batch is judged against the
    version it pinned at approval, so before moving that pin, compare the pinned
    version with the active one — `get_batch` gives you the first and `get_schema`
    the second. `is_destructive` false means the re-pin needs no flag; true means
    it does, and `destructive_classes` names what would break.

    Order matters: comparing 1 to 2 and 2 to 1 are different questions. Comparing
    a version with itself is an empty diff.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        diff = SchemaService(workspace).compare(resolved.id, from_version, to_version)
    return wire.schema_diff(diff)


def preview_schema_change(project: ProjectRef, classes: ClassesParam) -> shapes.SchemaChangePreview:
    """Say what applying these classes would change, without applying anything.

    Writes nothing. Use it before `create_schema_version` whenever you are changing an
    existing schema; it is the only way to learn a change is destructive without
    attempting it. Every class in `classes` must carry a non-empty `geometries` list.

    `diff.is_destructive` true means the change narrows the contract
    (`diff.destructive_classes`) and applying it needs `allow_destructive=true`.
    `is_refused` true means annotations exist under a class you drop, so
    `create_schema_version` refuses however you call it: do not retry with
    `allow_destructive`. `blockers` counts them and `list_blocking_assets` pages the
    assets. Advisory only: nothing is locked.

    Details: visionset://schema-changes
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        preview = SchemaService(workspace).preview(resolved.id, classes)
    return wire.schema_change_preview(preview)


class Geometry(TypedDict):
    """One geometry an annotation can carry."""

    name: str


def list_geometries() -> shapes.Page[Geometry]:
    """List every geometry an annotation can carry on this server, by name.

    Each `name` is a value a label class's `geometries` accepts; a schema
    naming one outside this list is refused when saved. The set is a property
    of this build, the same for every project.
    """
    return wire.page([Geometry(name=g) for g in sorted(IMPLEMENTED_GEOMETRIES)])


def list_blocking_assets(
    project: ProjectRef,
    classes: ClassesParam,
    limit: Annotated[
        int | None,
        Field(ge=1, description="How many frames to return. Omit for all of them."),
    ] = None,
    offset: Annotated[int, Field(ge=0, description="How many frames to skip.")] = 0,
) -> shapes.Page[shapes.BlockingAsset]:
    """List the frames that make `preview_schema_change` report `is_refused`.

    `preview_schema_change` says how many annotations block a proposal and under
    which classes; this names the frames carrying them, so you can open each and
    delete or relabel the annotations, then preview again. Writes nothing.

    Pass the same `classes` you previewed: which `(class, shape)` pairs are
    guarded is derived from the proposal, not supplied. Each item names the
    `asset`, how many of its `annotations` the change would orphan, which
    `label_classes` they carry, and every batch holding it in `batch_ids`. A frame
    blocking under two classes is one item.

    `total` is every blocking frame and does not change as you page; an offset
    past the end is an empty page. An additive proposal blocks on nothing and
    answers an empty page. Order is insertion order of the assets, stable between
    calls.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        found = SchemaService(workspace).blocking_assets(resolved.id, classes)
    end = None if limit is None else offset + limit
    return {
        "items": [wire.blocking_asset(one) for one in found[offset:end]],
        "total": len(found),
    }


def create_schema_version(
    project: ProjectRef,
    classes: ClassesParam,
    description: Annotated[
        str | None,
        Field(
            description=(
                "Why this version exists, in one or two sentences. Written once "
                "and never editable afterwards — a version's commit message."
            )
        ),
    ] = None,
    provenance: Annotated[
        SchemaProvenance,
        Field(
            description=(
                "Which kind of work is publishing this version. Leave it at "
                "'curated' when you are designing the contract; pass 'annotation' "
                "only when you are adding a class you needed part-way through "
                "labeling an asset. It gates nothing — a version history uses it "
                "to separate the deliberate versions from the incidental ones."
            )
        ),
    ] = SchemaProvenance.CURATED,
    allow_destructive: Annotated[
        StrictBool,
        Field(
            description=(
                "Must be true to apply a change that removes or narrows something. "
                "Has no effect on an additive change."
            )
        ),
    ] = False,
) -> shapes.SchemaPublication:
    """Create the next schema version from a complete list of classes.

    Versions are 1..N and never edited or deleted; this inserts a new one and the
    highest becomes active. Batches already approved keep the version they
    pinned, so this does not retroactively change how existing work is judged.

    Sending the classes already in force adds nothing and returns the version
    that was already active, so calling this to be sure is free.

    Send the whole contract every time — a class omitted is a class removed.
    Call `preview_schema_change` first if you are not creating the first version.

    `description` is this version's commit message: say what changed and why.
    It is stored verbatim and can never be edited, so write it as a record rather
    than as a note to yourself. Omitting it is legal.

    A keypoints class may carry a `keypoints` spec (`names` in point order,
    `skeleton` as index pairs); its annotations then carry one point per name.
    A bbox, obb or polygon class may carry `text`, naming its `transcription`
    string attribute and optionally `legibility` (a boolean: true legible, false
    unreadable) and `reading_order` (a number) ones.

    Three refusals to expect. A class naming a geometry VisionSet has not
    implemented is rejected outright. A narrowing change is rejected until you
    pass `allow_destructive=true`. And a narrowing change that would orphan
    annotations already written under an affected class is rejected with **no**
    override at all — the remedy there is to keep the class, not to force the
    change. `list_blocking_assets` finds which assets block it.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        published = SchemaService(workspace).create_version(
            resolved.id,
            classes,
            description=description,
            provenance=provenance,
            allow_destructive=allow_destructive,
        )
    return wire.schema_publication(published)


def get_schema_draft(
    project: ProjectRef, kind: KindParam = SchemaProvenance.CURATED
) -> shapes.SchemaDraft:
    """Read the schema version this project is still writing.

    A project holds at most one draft per kind, and it is **shared**: everybody
    with access to this workspace sees the same one. There are no per-user
    drafts, because there are no users — so before writing a draft, read it, and
    treat what you find as somebody else's work in progress rather than yours.

    Nobody having started one is SCHEMA_DRAFT_NOT_FOUND, the same refusal REST
    answers with a 404; it is the ordinary state, so treat it as "start one with
    `set_schema_draft`", not as a failure.

    Use this to compose a schema over several calls instead of holding classes in
    your own context: `set_schema_draft` writes what you have so far,
    `publish_schema_draft` turns it into a version. A draft may hold classes that
    are not finished — no name yet, no geometry yet — which `create_schema_version`
    would refuse outright.

    `revision` is what your next `set_schema_draft` or `publish_schema_draft` must
    pass. If it comes back changed from what you last wrote, somebody else edited
    the draft in between and your copy is stale.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        draft = SchemaDraftService(workspace).require(resolved.id, kind)
    return wire.schema_draft(draft)


def set_schema_draft(
    project: ProjectRef,
    classes: DraftClassesParam,
    kind: KindParam = SchemaProvenance.CURATED,
    note: NoteParam = "",
    revision: RevisionParam = None,
    based_on: BasedOnParam = None,
    clear_based_on: ClearBasedOnParam = False,
) -> shapes.SchemaDraft | Refusal:
    """Write the whole draft, creating it when there is none.

    `classes` replaces the draft entirely — this is not an append. Read the draft
    first, add to what you find, and send the result; sending only your own
    classes deletes everybody else's.

    Classes may be incomplete. A class with no name, or with no geometry, is
    stored as given: that is what a draft is for. Every rule
    `create_schema_version` enforces is enforced by `publish_schema_draft`
    instead.

    `revision` is the revision you read. **Omit it only to create a draft that
    does not exist yet** — omitting it against an existing draft is refused,
    because a writer who has not read cannot know what it would destroy. Passing
    a revision that is no longer current is refused for the same reason. Both
    remedies are the same: read the draft again, redo your change on top of what
    is there, and resend.

    `note` is the version message the draft will publish under. It replaces
    whatever note the draft carried, like `classes` does.

    `based_on` is the version the draft was seeded from. Unlike `classes` and
    `note` it is **kept** when omitted, so a read-modify-write that does not
    mention it leaves the "behind the active version" signal intact;
    `clear_based_on=true` records that the draft was seeded from none.

    Answers with the saved draft itself — not wrapped in `draft` the way
    `get_schema_draft` is, since by now there is always one.
    """
    if based_on is not None and clear_based_on:
        return refused("give at most one of `based_on` and `clear_based_on`")
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        drafts = SchemaDraftService(workspace)
        if based_on is None and not clear_based_on:
            saved = drafts.save(
                resolved.id, kind, classes=classes, note=note, expected_revision=revision
            )
        else:
            saved = drafts.save(
                resolved.id,
                kind,
                classes=classes,
                note=note,
                based_on=based_on,
                expected_revision=revision,
            )
    return wire.schema_draft(saved)


def clear_schema_draft(
    project: ProjectRef, kind: KindParam = SchemaProvenance.CURATED
) -> SchemaDraftCleared:
    """Throw the draft away without publishing it.

    Destroys work — possibly somebody else's, since the draft is shared — and
    nothing recovers it. Clearing a draft that is not there is not an error;
    `cleared` says which happened.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        removed = SchemaDraftService(workspace).discard(resolved.id, kind)
    return {"cleared": removed}


def publish_schema_draft(
    project: ProjectRef,
    revision: PublishRevisionParam,
    kind: KindParam = SchemaProvenance.CURATED,
    allow_destructive: AllowDestructiveParam = False,
) -> shapes.SchemaPublication:
    """Turn the draft into the next schema version, and clear it.

    The classes published are the draft's own — you cannot publish something
    other than what `get_schema_draft` returns, which is the point of routing a
    publish through a draft at all. The draft's note becomes the version's commit
    message and its kind becomes the version's `provenance`.

    `revision` must be the draft's current one. If it is not, somebody edited the
    draft after you read it: nothing is published, and the remedy is to read it
    again and decide whether you still want to publish what is now there.

    A class that is not finished is refused with `classes.<n>` naming which. Fix
    it with `set_schema_draft` and publish again.

    Everything `create_schema_version` can refuse, this can refuse, with the same
    meanings: a change that narrows the contract needs `allow_destructive=true`,
    and a change that would orphan existing annotations is refused with **no**
    override — retrying that one with the flag is a loop. Use
    `preview_schema_change` on the draft's classes first if you are changing an
    existing schema.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        published = SchemaDraftService(workspace).publish(
            resolved.id, kind, expected_revision=revision, allow_destructive=allow_destructive
        )
    return wire.schema_publication(published)
