# usage: from visionset.cli.releases import release_app
"""``visionset release`` — freezing a dataset, and proving it is still frozen.

Five commands: ``publish``, ``list``, ``verify``, ``quality``, ``split-report``. A release is the
one truly immutable artifact here, so there is no ``edit`` and no ``delete`` — the fix for
a wrong release is another release under another tag.

``--split "0.7,0.15,0.15"`` is **one** option rather than three, because a split
is one concept, that is how it is written everywhere, and one flag means one
refusal to word. ``--seed`` stays separate; it is not a fraction. The recipe is
*stored*, not applied — folds are computed on demand from the frozen asset set,
keyed on content hash, which is why they come out the same on every machine.

**``verify`` exits 1 when the answer is no.** Not because anything refused —
nothing did, the check ran and reported damage — but because that is the only way
a script branches on the result without grepping output, and it is what ``grep``
and ``diff`` already mean by a non-zero exit. See ``EXIT_ANSWER_IS_NO`` in
``_errors.py``, where the two meanings of code 1 are written down.

A tag is **case-sensitive** where a project name is not. Both rules live in the
kernel beside the index that enforces them, and neither is restated here.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Annotated, BinaryIO, Final
from uuid import UUID

import typer
from pydantic import ValidationError

from visionset import wire
from visionset.cli._errors import EXIT_ANSWER_IS_NO, validation_summary
from visionset.cli._output import JsonOption, document, moment, note, table
from visionset.cli._quality import print_quality
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.formats import registry
from visionset.kernel.domain import SplitGrouping, SplitRecipe, SplitWarning
from visionset.kernel.ports import resolve_target
from visionset.kernel.services import (
    ProjectService,
    QualityService,
    ReleaseService,
)

release_app = typer.Typer(help="Publish and verify releases.", no_args_is_help=True)

_COLUMNS: Final = ("ID", "TAG", "ASSETS", "ANNOTATIONS", "SCHEMA", "CREATED")

_FOLDS: Final = ("train", "val", "test")

_SPLIT_PARTS: Final = 3
"""``--split`` is train, val and test — exactly three numbers, in that order."""


def _split_of(
    value: str | None,
    seed: int | None,
    group_by: SplitGrouping | None = None,
    block_size: int | None = None,
) -> SplitRecipe | None:
    """``"0.7,0.15,0.15"`` as a recipe, or a usage error saying what is wrong.

    ``SplitRecipe`` refuses fractions that do not add up, with a pydantic
    ``ValidationError`` — not a ``VisionSetError``, so it would surface only as a
    generic failure rather than the reason. Caught here and re-raised as Click's own refusal,
    which is what exit 2 is for.
    """
    if value is None:
        if seed is not None:
            raise typer.BadParameter("--seed has no effect without --split")
        if group_by is not None:
            raise typer.BadParameter("--group-by has no effect without --split")
        if block_size is not None:
            raise typer.BadParameter("--block-size has no effect without --split")
        return None
    parts = value.split(",")
    if len(parts) != _SPLIT_PARTS:
        raise typer.BadParameter("--split takes three fractions: TRAIN,VAL,TEST")
    try:
        train, val, test = (float(part) for part in parts)
    except ValueError as exc:
        raise typer.BadParameter(f"--split takes three numbers, not {value!r}") from exc
    try:
        return SplitRecipe(
            train=train,
            val=val,
            test=test,
            seed=0 if seed is None else seed,
            group_by=group_by,
            block_size=block_size,
        )
    except ValidationError as exc:
        raise typer.BadParameter(f"--split {value!r}: {validation_summary(exc)}") from exc
    except ValueError as exc:
        raise typer.BadParameter(f"--split {value!r}: {exc}") from exc


def _split_warnings(releases: ReleaseService, release_id: UUID) -> tuple[SplitWarning, ...]:
    """The cut's warnings, or none: they are advice, and the release is already committed."""
    try:
        return releases.split_report(release_id).warnings
    except Exception as exc:  # noqa: BLE001
        note(f"Warning: the split report could not be computed ({exc}); run release split-report.")
        return ()


@release_app.command("publish")
def release_publish(
    tag: Annotated[str, typer.Option("--tag", help="The release's name in this dataset.")],
    project: ProjectOption,
    split: Annotated[
        str | None,
        typer.Option(
            "--split",
            metavar="TRAIN,VAL,TEST",
            help="Fractions adding up to 1.0, e.g. 0.7,0.15,0.15.",
        ),
    ] = None,
    seed: Annotated[
        int | None,
        typer.Option("--seed", help="Fixes the fold assignment (default 0). Needs --split."),
    ] = None,
    group_by: Annotated[
        SplitGrouping | None,
        typer.Option(
            "--group-by",
            help=(
                "group_label keeps every asset sharing an import's group label (a nuScenes "
                "scene) in one fold; sequence cuts each video or imported sequence into "
                "contiguous blocks of --block-size positions and keeps each block in one "
                "fold. The fractions then count groups or blocks. Needs --split. Identical "
                "bytes share a fold with or without it."
            ),
        ),
    ] = None,
    block_size: Annotated[
        int | None,
        typer.Option(
            "--block-size",
            min=1,
            help=(
                "Consecutive positions per block under --group-by sequence, which needs "
                "it. Neighbouring frames meet across folds only where blocks meet."
            ),
        ),
    ] = None,
    allow_unreviewed: Annotated[
        bool,
        typer.Option(
            "--allow-unreviewed",
            help=(
                "Snapshot work an open batch has saved but nobody has "
                "reviewed, instead of refusing."
            ),
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Freeze the project's dataset as it stands, under a tag.

    What is frozen: every asset in the trunk by content hash, every annotation on
    those assets copied rather than referenced, and the active schema version.
    What is not: the time, the tag and the release id, which live on the row —
    so publishing twice from an unchanged dataset produces byte-identical
    manifests whose hash is the same.

    With ``--split``, what the cut turned out to be is warned about here (not
    under ``--json``) and shown in full by ``release split-report``; a warning
    never stops a publish.

    With ``--group-by sequence``, refused (``SEQUENCE_SPLIT_REFUSED``) when no
    asset sits in a sequence, or when the blocks leave a requested fold empty.

    Refused when an open batch has saved work on assets the dataset holds; finish and
    promote the batch, or pass --allow-unreviewed. Refused whatever the flag when an
    asset that had labels when an open batch began has none now.
    """
    recipe = _split_of(split, seed, group_by, block_size)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        releases = ReleaseService(service)
        published = releases.publish(
            dataset.id, tag, split=recipe, allow_unreviewed=allow_unreviewed
        )
        warnings = _split_warnings(releases, published.id) if recipe is not None else ()
    if json_out:
        document(wire.release(published))
        return
    note(
        f"Published {published.tag!r}: {published.asset_count} asset(s), "
        f"{published.annotation_count} annotation(s), schema version "
        f"{published.schema_version}."
    )
    if published.annotation_count == 0:
        note(
            "Warning: this release has no annotations. The dataset's assets are in it, "
            "but nothing was confirmed on them."
        )
    if published.unreviewed_asset_count:
        note(
            f"Consented to unreviewed work on {published.unreviewed_asset_count} asset(s); "
            f"the manifest records them."
        )
    for warning in warnings:
        note(f"Warning: {warning.message} [{warning.code}]")
    typer.echo(str(published.id))


@release_app.command("list")
def release_list(
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List a project's releases, oldest first."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        releases = ReleaseService(service).list(dataset.id)
    if json_out:
        document(wire.page([wire.release(r) for r in releases]))
        return
    table(
        _COLUMNS,
        [
            (
                str(r.id),
                r.tag,
                str(r.asset_count),
                str(r.annotation_count),
                str(r.schema_version),
                moment(r.created_at),
            )
            for r in releases
        ],
    )
    if not releases:
        note(f"Project {resolved.name!r} has published no releases.")


@release_app.command("show")
def release_show(
    tag: Annotated[str, typer.Argument(help="The release tag, case-sensitively.")],
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Print one release: its id, counts, schema version and manifest hash.

    `schema_version`, `asset_count` and `annotation_count` are the row's read
    cache of facts inside the manifest; `release verify` cross-checks them.
    """
    with opened_workspace(workspace) as service:
        release = ReleaseService(service).resolve(project, tag)
    if json_out:
        document(wire.release(release))
        return
    table(
        _COLUMNS + ("MANIFEST",),
        [
            (
                str(release.id),
                release.tag,
                str(release.asset_count),
                str(release.annotation_count),
                str(release.schema_version),
                moment(release.created_at),
                release.manifest_hash,
            )
        ],
    )


@release_app.command("manifest")
def release_manifest(
    tag: Annotated[str, typer.Argument(help="The release tag, case-sensitively.")],
    project: ProjectOption,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            dir_okay=False,
            help="Write the manifest to this file instead of stdout. Refuses an existing file.",
        ),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Write the release's frozen manifest, byte for byte.

    The bytes are streamed off the blob store and never re-serialized, so they
    hash to the release's `manifest_hash`. A manifest can be large; `--output`
    writes it to a file without holding it in memory, and nothing else is
    printed on stdout. The manifest is JSON either way; `--json` only makes a
    refusal JSON too.
    """
    with opened_workspace(workspace) as service:
        releases = ReleaseService(service)
        release = releases.resolve(project, tag)
        with releases.open_manifest(release) as blob:
            if output is None:
                shutil.copyfileobj(blob, typer.get_binary_stream("stdout"))
                return
            _write_exclusively(blob, output)
    note(f"Wrote the manifest of {release.tag!r} ({release.manifest_hash}) to {output}.")


def _write_exclusively(source: BinaryIO, target: Path) -> None:
    """Copy to a sibling file and link it into place, so a failure leaves no partial file."""
    if target.exists():
        raise typer.BadParameter(f"{target} already exists", param_hint="--output")
    partial = target.with_name(f".{target.name}.partial")
    try:
        with partial.open("wb") as handle:
            shutil.copyfileobj(source, handle)
        try:
            os.link(partial, target)
        except FileExistsError as exc:
            raise typer.BadParameter(f"{target} already exists", param_hint="--output") from exc
    finally:
        partial.unlink(missing_ok=True)


@release_app.command("assignment")
def release_assignment(
    tag: Annotated[str, typer.Argument(help="The release tag, case-sensitively.")],
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Materialize the release's split into train, val and test asset ids.

    Computed from the frozen manifest and keyed on content hash, so asking twice
    gives the same answer. A release published without `--split` is refused with
    `NO_SPLIT_RECIPE`. Plain output lists one asset per line as `FOLD ASSET`.
    """
    with opened_workspace(workspace) as service:
        releases = ReleaseService(service)
        assignment = releases.assignment(releases.resolve(project, tag).id)
    shown = wire.split_assignment(assignment)
    if json_out:
        document(shown)
        return
    table(
        ("FOLD", "ASSET"),
        [
            *(("train", asset) for asset in shown["train"]),
            *(("val", asset) for asset in shown["val"]),
            *(("test", asset) for asset in shown["test"]),
        ],
    )


@release_app.command("verify")
def release_verify(
    tag: Annotated[str, typer.Argument(help="The release tag, case-sensitively.")],
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Re-read and re-hash everything a release names.

    Exits 0 when the release is intact and **1 when it is not** — the answer is
    the exit code, so `visionset release verify v1.0 -p road && train.sh` is a
    sensible thing to write.

    A manifest that fails its own hash stops the walk: reporting assets missing
    on the strength of a tampered inventory would be worse than saying nothing.
    """
    with opened_workspace(workspace) as service:
        release = ReleaseService(service).resolve(project, tag)
        report = ReleaseService(service).verify(release.id)
    if json_out:
        document(wire.release_verification(report))
    elif report.ok:
        note(f"Release {release.tag!r} verifies: {report.checked} blob(s) intact.")
    else:
        if not report.manifest_intact:
            note(f"Release {release.tag!r}: the manifest itself does not match its hash.")
        for label, hashes in (
            ("missing", report.missing),
            ("corrupt", report.corrupt),
            ("stale in the row's cache", report.cache_mismatches),
        ):
            for value in hashes:
                note(f"  {label}: {value}")
    if not report.ok:
        raise typer.Exit(code=EXIT_ANSWER_IS_NO)


@release_app.command("quality")
def release_quality(
    tag: Annotated[str, typer.Argument(help="The release tag, case-sensitively.")],
    project: ProjectOption,
    format_name: Annotated[
        str | None,
        typer.Option("--format", help="Also judge the release for this export format."),
    ] = None,
    target: Annotated[
        str | None,
        typer.Option("--target", help="Also judge the release for this trainer target."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Report the quality of a frozen release, and its export loss for a format or target.

    Re-reads every blob, as `verify` does, and never changes the release. With
    `--format` or `--target` the known export loss is added; give at most one.
    Exits 0 whenever the report was produced; the counts are the answer.
    """
    if format_name is not None and target is not None:
        raise typer.BadParameter("give at most one of --format and --target")
    with opened_workspace(workspace) as service:
        installed = registry.exporters()
        exporter = None
        resolved_target = None
        if target is not None:
            exporter, resolved_target = resolve_target(installed, target)
        elif format_name is not None:
            exporter = registry.pick(installed, format_name)[0]
        release = ReleaseService(service).resolve(project, tag)
        report = QualityService(service).assess_release(
            release.id, exporter=exporter, target=resolved_target
        )
    print_quality(report, json_out=json_out)


@release_app.command("split-report")
def release_split_report(
    tag: Annotated[str, typer.Argument(help="The release tag, case-sensitively.")],
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Show what a release's split recipe cut: assets, units and classes per fold.

    Lists no asset id. Fractions apply to units (groups and sets of identical
    bytes), so the actual share of assets can differ from the requested one;
    warnings say where. A release published without a recipe is refused with
    `NO_SPLIT_RECIPE`.
    """
    with opened_workspace(workspace) as service:
        release = ReleaseService(service).resolve(project, tag)
        report = ReleaseService(service).split_report(release.id)
    if json_out:
        document(wire.split_report(report))
        return
    folds = {"train": report.train, "val": report.val, "test": report.test}
    grouped = report.recipe.group_by is not None
    table(
        ("FOLD", "ASSETS", "UNITS", *(("GROUPS",) if grouped else ()), "REQUESTED", "ACTUAL"),
        [
            (
                name,
                str(fold.assets),
                str(fold.units),
                *((str(fold.groups),) if grouped else ()),
                f"{fold.requested:.1%}",
                f"{fold.actual:.1%}",
            )
            for name, fold in folds.items()
        ],
    )
    classes = list(report.train.annotations)
    if classes:
        typer.echo("")
        table(
            ("CLASS", *(name.upper() for name in _FOLDS)),
            [
                (label, *(str(folds[name].annotations[label]) for name in _FOLDS))
                for label in classes
            ],
        )
    for warning in report.warnings:
        note(f"Warning: {warning.message} [{warning.code}]")
