# usage: from visionset.cli.schemas import schema_app
"""``visionset schema`` — applying a schema version from a file or inline ``--class`` options.

The document is **JSON**, read with the standard library, and it is
the same document ``POST /projects/{id}/schema/versions`` takes::

    {"classes": [{"name": "sign", "geometries": ["bbox", "polygon"],
                  "color": "#ff0000",
                  "attributes": [{"name": "occluded", "kind": "boolean",
                                  "required": true, "options": null,
                                  "default": false}]}]}

A class accepting ``keypoints`` may also carry a keypoint spec, naming its points
in order and joining them with skeleton edges given as index pairs::

    {"name": "face", "geometries": ["keypoints"],
     "keypoints": {"names": ["left_eye", "right_eye", "nose"],
                   "skeleton": [[0, 1], [0, 2], [1, 2]]}}

Every keypoints annotation of that class then carries exactly one point per name.

A class drawn only as ``bbox``, ``obb`` or ``polygon`` may designate which of its own
attributes is a text region's transcription, and optionally its legibility and reading
order. Nothing reads the designation yet::

    {"name": "word", "geometries": ["obb"],
     "attributes": [{"name": "text", "kind": "string"},
                    {"name": "legible", "kind": "boolean"}],
     "text": {"transcription": "text", "legibility": "legible"}}

``geometries`` is a set: a class labeled as a box on some frames and as a polygon
on others is one class. A document written before that was plural may still spell
it ``"geometry": "bbox"``, and ``LabelClass`` reads one — so an old schema file
still applies. That is the one place this file is more lenient than the REST body,
which refuses the old key by name.

No YAML, and the reason is not taste: a second file format means a runtime
dependency in every wheel, a second parser to keep honest, and two shapes that
can disagree — while the surface a schema file has to interoperate with, the REST
API, speaks JSON already. ``yq . schema.yaml`` is one pipe away for whoever wants
one.

**The document parses through the domain, not through a hand-written reader.**
``TypeAdapter(tuple[LabelClass, ...])`` runs ``LabelClass``'s and ``Attribute``'s
own validators — the same ones ``AttributeBody._the_domain_accepts_it`` calls on
the server side — so a ``select`` with no options, a duplicate attribute name or a
blank class name is refused in the kernel's own wording and nothing is restated
here.

Two failures on the way in are **not** ``VisionSetError``: a file that is not JSON
(``json.JSONDecodeError``) and a document that is JSON but not this shape (a
pydantic ``ValidationError``). ``domain_errors()`` deliberately does not catch
either, so both become ``typer.BadParameter`` at **exit 2** — the CLI's 422,
matching the call the server makes when it moves the same failure into request
parsing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Final

import typer
from pydantic import TypeAdapter, ValidationError

from visionset import wire
from visionset.cli._errors import validation_summary
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._resolve import ProjectOption
from visionset.cli._shapes import SchemaDraftCleared
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.kernel.domain import DraftLabelClass, GeometryType, LabelClass, SchemaProvenance
from visionset.kernel.services import (
    ProjectService,
    SchemaDraftService,
    SchemaService,
)

schema_app = typer.Typer(help="Apply and inspect annotation schemas.", no_args_is_help=True)

_COLUMNS: Final = ("VERSION", "CLASSES", "GEOMETRIES")

_DRAFT_COLUMNS: Final = ("REVISION", "CLASSES", "NOTE")

_CLASSES: Final = TypeAdapter(tuple[LabelClass, ...])
"""The document's one field, parsed by the domain models themselves."""


def _read_classes(file: Path) -> tuple[LabelClass, ...]:
    """The classes in that file, or a usage error naming what is wrong with it."""
    try:
        loaded = json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{file} is not valid JSON: {exc}") from exc
    if not isinstance(loaded, dict) or "classes" not in loaded:
        raise typer.BadParameter(f'{file} must be an object with a "classes" list')
    try:
        return _CLASSES.validate_python(loaded["classes"])
    except ValidationError as exc:
        raise typer.BadParameter(f"{file}: {validation_summary(exc, prefix='classes.')}") from exc


_DEFAULT_INLINE_GEOMETRY: Final = GeometryType.BBOX


def _parse_inline_class(spec: str) -> LabelClass:
    """One ``--class NAME[:GEOMETRY[,GEOMETRY]]`` as the domain's own ``LabelClass``.

    The geometry list starts after the **last** colon, so a name is anything up
    to it and a name containing ``:`` needs the file form. With no colon the
    class is a ``bbox``. Whitespace around the name and each geometry is
    ignored; whitespace inside a name is kept. Colors, attributes, keypoint
    specs and text designations are not expressible here and are left unset rather than invented.
    """
    name, separator, listed = spec.rpartition(":")
    if not separator:
        name, listed = listed, ""
    if not name.strip():
        raise typer.BadParameter(
            f"--class {spec!r} has no class name; expected NAME[:GEOMETRY,...]"
        )
    if not separator:
        geometries: tuple[GeometryType, ...] = (_DEFAULT_INLINE_GEOMETRY,)
    else:
        words = [word.strip() for word in listed.split(",")]
        if not all(words):
            raise typer.BadParameter(
                f"--class {spec!r} has an empty geometry; expected NAME[:GEOMETRY,...]"
            )
        known = {geometry.value: geometry for geometry in GeometryType}
        unknown = [word for word in words if word not in known]
        if unknown:
            raise typer.BadParameter(
                f"--class {spec!r}: unknown geometry {unknown[0]!r}; one of {', '.join(known)}"
            )
        geometries = tuple(known[word] for word in words)
    try:
        return LabelClass(name=name, geometries=geometries)
    except ValidationError as exc:
        raise typer.BadParameter(f"--class {spec!r}: {validation_summary(exc)}") from exc


draft_app = typer.Typer(
    help="The schema version this project is still writing.", no_args_is_help=True
)
schema_app.add_typer(draft_app, name="draft")

_DRAFT_CLASSES: Final = TypeAdapter(tuple[DraftLabelClass, ...])
"""The draft document's one field. Permissive, unlike ``_CLASSES`` beside it."""

KindOption = Annotated[
    SchemaProvenance,
    typer.Option(
        "--kind",
        help="Which draft: 'curated' for one you are designing, 'annotation' for the "
        "one an annotator accumulates.",
    ),
]


def _read_draft_classes(file: Path) -> tuple[DraftLabelClass, ...]:
    """The classes in that file, tolerating everything a draft is allowed to be.

    ``_read_classes``'s shape and deliberately not its strictness: this document
    describes work in progress, so a class with no name or no geometry is
    accepted here and refused at ``publish``.
    """
    try:
        loaded = json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{file} is not valid JSON: {exc}") from exc
    if not isinstance(loaded, dict) or "classes" not in loaded:
        raise typer.BadParameter(f'{file} must be an object with a "classes" list')
    try:
        return _DRAFT_CLASSES.validate_python(loaded["classes"])
    except ValidationError as exc:
        raise typer.BadParameter(f"{file}: {validation_summary(exc, prefix='classes.')}") from exc


@draft_app.command("show")
def schema_draft_show(
    project: ProjectOption,
    kind: KindOption = SchemaProvenance.CURATED,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Print the draft. A project with none is refused with SCHEMA_DRAFT_NOT_FOUND.

    The draft is shared: one per project per kind, visible to everyone with
    access to the workspace. `revision` is what `set` and `publish` must name.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        draft = SchemaDraftService(service).require(resolved.id, kind)
    if json_out:
        document(wire.schema_draft(draft))
        return
    seeded = "started empty" if draft.based_on is None else f"based on version {draft.based_on}"
    note(f"Revision {draft.revision}, {len(draft.classes)} class(es), {seeded}.")
    table(_DRAFT_COLUMNS, [(str(draft.revision), str(len(draft.classes)), draft.note or "-")])


@draft_app.command("set")
def schema_draft_set(
    file: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            readable=True,
            help='A JSON document: {"classes": [...]}. Classes may be incomplete.',
        ),
    ],
    project: ProjectOption,
    kind: KindOption = SchemaProvenance.CURATED,
    note_text: Annotated[
        str, typer.Option("--note", help="The version message this draft will publish under.")
    ] = "",
    revision: Annotated[
        int | None,
        typer.Option(
            "--revision",
            help="The revision this write was decided against. Omit to create a new draft.",
        ),
    ] = None,
    based_on: Annotated[
        int | None,
        typer.Option(
            "--based-on",
            min=1,
            help="The schema version this draft was seeded from. Omitted, the draft keeps "
            "the version it already names.",
        ),
    ] = None,
    clear_based_on: Annotated[
        bool,
        typer.Option(
            "--clear-based-on",
            help="Record that this draft was seeded from no version.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Write the whole draft, creating it when there is none.

    The document replaces the draft entirely — there is no partial edit, as there
    is none of a version. Classes are stored exactly as given, so a class with no
    name or no geometry survives; publishing is where that is refused.

    Omitting `--revision` asks to create, and is refused against a draft that
    already exists: a writer who has not read a revision cannot be trusted to
    overwrite what it has not seen, and the draft is shared with no owner to ask.
    Read `show` first and pass its revision back to write over it.

    `--based-on` names the version the draft was seeded from, which is what tells
    a reader the draft is behind the active version. Omitted, the stored value is
    kept; `--clear-based-on` records that it was seeded from none.
    """
    if based_on is not None and clear_based_on:
        raise typer.BadParameter("give at most one of --based-on and --clear-based-on")
    classes = _read_draft_classes(file)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        drafts = SchemaDraftService(service)
        if based_on is None and not clear_based_on:
            saved = drafts.save(
                resolved.id, kind, classes=classes, note=note_text, expected_revision=revision
            )
        else:
            saved = drafts.save(
                resolved.id,
                kind,
                classes=classes,
                note=note_text,
                based_on=based_on,
                expected_revision=revision,
            )
    if json_out:
        document(wire.schema_draft(saved))
        return
    note(f"Saved the {kind.value} draft of {resolved.name!r} at revision {saved.revision}.")
    typer.echo(str(saved.revision))


@draft_app.command("clear")
def schema_draft_clear(
    project: ProjectOption,
    kind: KindOption = SchemaProvenance.CURATED,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Throw the draft away. Clearing one that is not there is not an error."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        removed = SchemaDraftService(service).discard(resolved.id, kind)
    if json_out:
        document(SchemaDraftCleared(cleared=removed))
        return
    note(
        f"Cleared the {kind.value} draft of {resolved.name!r}."
        if removed
        else f"{resolved.name!r} had no {kind.value} draft."
    )


@draft_app.command("publish")
def schema_draft_publish(
    project: ProjectOption,
    revision: Annotated[
        int,
        typer.Option(
            "--revision",
            help="The draft's current revision, from `show` or the last `set`. Required.",
        ),
    ],
    kind: KindOption = SchemaProvenance.CURATED,
    allow_destructive: Annotated[
        bool,
        typer.Option(
            "--allow-destructive",
            help="Accept a change that narrows the contract by removing something.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Turn the draft into the next schema version, and clear it.

    The classes published are the draft's own, so nothing here can publish
    something other than what `show` prints. The draft's note becomes the
    version's commit message and its kind becomes the version's provenance.

    `--revision` must be the draft's current one: publishing is named, not
    assumed. If somebody wrote the draft after you read it, nothing is published;
    read it again and decide whether you still want to publish what is there.

    A class that is not finished — a blank name, no geometry, a select with no
    options — is refused here, named by its position. Everything `schema apply`
    can refuse, this can refuse, with the same `--allow-destructive` and the same
    orphan refusal that no flag overrides.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        published = SchemaDraftService(service).publish(
            resolved.id, kind, expected_revision=revision, allow_destructive=allow_destructive
        )
    if json_out:
        document(wire.schema_publication(published))
        return
    note(f"Published schema version {published.published.version} of {resolved.name!r}.")
    if published.advanced_batches:
        moved = len(published.advanced_batches)
        note(f"Moved {moved} open batch{'es' if moved != 1 else ''} onto it.")
    typer.echo(str(published.published.version))


@schema_app.command("apply")
def schema_apply(
    project: ProjectOption,
    file: Annotated[
        Path | None,
        typer.Argument(
            exists=True,
            dir_okay=False,
            readable=True,
            help='A JSON document: {"classes": [...]}. Give this or --class, not both.',
        ),
    ] = None,
    inline: Annotated[
        list[str] | None,
        typer.Option(
            "--class",
            metavar="NAME[:GEOMETRY[,GEOMETRY]]",
            help="Define a class inline; repeat for more. GEOMETRY defaults to bbox.",
        ),
    ] = None,
    description: Annotated[
        str | None,
        typer.Option(
            "--description",
            help="Why this version exists: its commit message, never editable afterwards.",
        ),
    ] = None,
    provenance: Annotated[
        SchemaProvenance,
        typer.Option(
            "--provenance",
            help="Which kind of work publishes it: 'curated' for a designed contract, "
            "'annotation' for a class needed part-way through labeling.",
        ),
    ] = SchemaProvenance.CURATED,
    allow_destructive: Annotated[
        bool,
        typer.Option(
            "--allow-destructive",
            help="Accept a change that narrows the contract by removing something.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Add the next schema version from a JSON file or inline --class options.

    Inline: `--class car --class "traffic light:bbox,polygon"`. A class with no
    geometry is a bbox; names are matched case-insensitively and must be unique.
    Colors are left to the schema's own defaults, and attributes, keypoint
    specs or text designations need the file. A file and --class cannot be combined.

    The smallest file is {"classes": [{"name": "sign", "geometries": ["bbox"]}]}.
    It is the same document REST takes as the body of a new schema version, so a
    keypoints class may carry "keypoints": {"names": [...], "skeleton": [[0, 1]]}
    to fix how many points each of its annotations has and how they connect, and a
    bbox, obb or polygon class may carry "text": {"transcription": "<string attribute>"}
    to designate which of its attributes is the transcription.

    Versions are 1..N and none of them ever changes, so this *adds* one — there
    is no edit and no rollback. Applying the document already in force adds
    nothing and prints the version that was already there, so re-running this in
    a script is free.

    A change that removes a class or an attribute, or narrows one, is refused
    until `--allow-destructive`. A change that would orphan annotations already
    written under an affected class has **no** override, deliberately.

    `--description` is the version's commit message, stored once and never
    editable. `--provenance` defaults to `curated`, the kind of work applying a
    whole authored document is; it gates nothing.
    """
    if file is not None and inline:
        raise typer.BadParameter("give a schema file or --class options, not both")
    if file is None and not inline:
        raise typer.BadParameter("give a schema file or at least one --class")
    classes = (
        _read_classes(file) if file is not None else tuple(map(_parse_inline_class, inline or ()))
    )
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        published = SchemaService(service).create_version(
            resolved.id,
            classes,
            description=description,
            # Stated rather than left to the service's ``None`` default, because
            # "nobody said" and "a person designed this" are different facts and
            # only the surface knows which.
            provenance=provenance,
            allow_destructive=allow_destructive,
        )
    if json_out:
        document(wire.schema_publication(published))
        return
    note(f"Applied schema version {published.published.version} to {resolved.name!r}.")
    # Said only when it happened. A line reading "0 batches" on every ordinary
    # apply would be noise in front of the one number this command exists to
    # print, and stdout stays one datum so `$(visionset schema apply …)` is still
    # exactly the version.
    if published.advanced_batches:
        moved = len(published.advanced_batches)
        note(f"Moved {moved} open batch{'es' if moved != 1 else ''} onto it.")
    typer.echo(str(published.published.version))


_BLOCKING_COLUMNS: Final = ("ASSET", "ANNOTATIONS", "CLASSES", "BATCHES")


@schema_app.command("blocking-assets")
def schema_blocking_assets(
    file: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            readable=True,
            help='The proposed schema, a JSON document: {"classes": [...]}.',
        ),
    ],
    project: ProjectOption,
    limit: Annotated[
        int | None, typer.Option("--limit", min=1, help="How many frames to list.")
    ] = None,
    offset: Annotated[int, typer.Option("--offset", min=0, help="How many frames to skip.")] = 0,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List the frames whose annotations a proposed schema would orphan.

    The listing behind `schema apply`'s refusal: a change that drops a class or
    shape still carrying annotations has no override, and these are the frames to
    clean up first. Writes nothing. An additive proposal lists nothing.
    """
    classes = _read_classes(file)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = SchemaService(service).blocking_assets(resolved.id, classes)
    end = None if limit is None else offset + limit
    shown = found[offset:end]
    if json_out:
        document({"items": [wire.blocking_asset(one) for one in shown], "total": len(found)})
        return
    note(f"{len(found)} frame(s) block this schema; showing {len(shown)}.")
    table(
        _BLOCKING_COLUMNS,
        [
            (
                str(one.asset.id),
                str(one.annotations),
                ",".join(one.label_classes),
                ",".join(str(batch_id) for batch_id in one.batches),
            )
            for one in shown
        ],
    )


def _print_version(version: wire.shapes.SchemaVersion) -> None:
    note(f"Schema version {version['version']}, {len(version['classes'])} class(es).")
    table(
        ("CLASS", "GEOMETRIES", "ATTRIBUTES"),
        [
            (
                c["name"],
                ",".join(sorted(c["geometries"])),
                ",".join(a["name"] for a in c["attributes"]) or "-",
            )
            for c in version["classes"]
        ],
    )


@schema_app.command("show")
def schema_show(
    project: ProjectOption,
    version: Annotated[
        int | None,
        typer.Option("--version", min=1, help="Which version; omitted, the active (highest) one."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Print one schema version in full: the active one, or `--version N`.

    A project with no schema yet is refused with `SCHEMA_NOT_FOUND`, as is a
    version that does not exist.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        schemas = SchemaService(service)
        found = (
            schemas.get_active(resolved.id)
            if version is None
            else schemas.get(resolved.id, version)
        )
    shown = wire.schema_version(found)
    if json_out:
        document(shown)
        return
    _print_version(shown)


@schema_app.command("compare")
def schema_compare(
    from_version: Annotated[int, typer.Argument(min=1, help="The version to start from.")],
    to_version: Annotated[int, typer.Argument(min=1, help="The version to end at.")],
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Classify what going from one schema version to another changes.

    Order matters: `compare 1 2` and `compare 2 1` are different questions, and
    the second says what going back would cost. A version compared with itself is
    an empty, non-destructive diff.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        diff = SchemaService(service).compare(resolved.id, from_version, to_version)
    shown = wire.schema_diff(diff)
    if json_out:
        document(shown)
        return
    _print_diff(shown)


def _print_diff(diff: wire.shapes.SchemaDiff) -> None:
    kind = "destructive" if diff["is_destructive"] else "non-destructive"
    note(f"{len(diff['changes'])} change(s), {kind}.")
    table(
        ("KIND", "CLASS", "ATTRIBUTE", "DETAIL"),
        [
            (c["kind"], c["label_class"], c["attribute"] or "-", c["detail"])
            for c in diff["changes"]
        ],
    )


@schema_app.command("preview")
def schema_preview(
    file: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            readable=True,
            help='The proposed schema, a JSON document: {"classes": [...]}.',
        ),
    ],
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Say what applying a proposed schema would do, without applying it.

    Answers both gates at once: whether the change is destructive and so needs
    `--allow-destructive`, and whether annotations already exist under a dropped
    class, which no flag overrides. Writes nothing; `schema apply` takes the same
    file.
    """
    classes = _read_classes(file)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        preview = SchemaService(service).preview(resolved.id, classes)
    shown = wire.schema_change_preview(preview)
    if json_out:
        document(shown)
        return
    _print_diff(shown["diff"])
    verdict = (
        "refused: annotations exist under a dropped class" if shown["is_refused"] else "not refused"
    )
    note(f"This change would be {verdict}.")
    table(
        ("CLASS", "ANNOTATIONS", "ASSETS"),
        [(b["label_class"], str(b["annotations"]), str(b["assets"])) for b in shown["blockers"]],
    )


@schema_app.command("list")
def schema_list(
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List a project's schema versions, oldest first. The last one is active."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        versions = SchemaService(service).list_versions(resolved.id)
    if json_out:
        document(wire.page([wire.schema_version(v) for v in versions]))
        return
    table(
        _COLUMNS,
        [
            (
                str(v.version),
                str(len(v.classes)),
                ",".join(sorted({g.value for c in v.classes for g in c.geometries})),
            )
            for v in versions
        ],
    )
    if not versions:
        note(f"Project {resolved.name!r} has no schema yet.")
