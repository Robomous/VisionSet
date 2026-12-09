# usage: from visionset.cli.export import export
"""``visionset export`` — a release, a target or an installed format, a directory.

The kernel takes a plugin instance; it does not find one. ``ReleaseService.export``
is handed an ``Exporter``, because import-linter forbids ``visionset.kernel``
importing ``visionset.formats`` — a plugin registry is discovery at runtime, and
the kernel is the part that must not do any. So resolving a *name* to a plugin is
the surface's job, and this module does it the one supported way:
``pick_format`` for a format and ``pick_target`` for a target, never a dict
lookup, because a ``KeyError`` is outside the ``VisionSetError`` tree and would
answer a typo with a generic failure instead of the names that are installed.

**``--target`` and ``--format`` are one choice, not two flags.** A target is the
model the release will train and resolves to the format that writes for it; a
format addresses no trainer. Giving both, or neither, is a usage error at exit
2, because the mistake is on the command line and nothing has been opened yet.

**``--allow-lossy`` is a third gate word, never folded into ``--yes``.** ``--yes``
guards destroying data and ``--allow-destructive`` guards narrowing a contract;
this guards emitting an incomplete *copy* of something that stays intact. Whether
a format is lossy is declared by the format, once, by whoever knows what it can
express — not asked per release, which would give a different answer as the data
drifts.

The destination is the caller's. It is created if missing and **never emptied**;
one that already holds files is refused unless ``--allow-non-empty``, and the
counts then describe the directory afterwards rather than this run alone.

**``--check`` answers the question without committing to it.** Without it the
only way to find out what an export would cost at a terminal is to attempt one
and read a refusal that names neither the classes nor the counts. It is a flag on
this command rather than a command of its own because the
arguments that decide the answer are exactly these — a ``release compatibility``
would restate every one of them — and because that is what makes
``visionset export --check … && visionset export …`` a thing somebody can write.

Under ``--check`` nothing is written, ``--out`` is not required, and
``--allow-lossy`` is accepted and does nothing: consent has nothing to apply to
when there is no output, and refusing the combination would break the one property
the flag was chosen for, that the two invocations take the same arguments.

It exits **1 when the answer is no**, on ``release verify``'s precedent — the
check ran, and it found loss. See ``EXIT_ANSWER_IS_NO`` in ``_errors.py``, where
the two meanings of code 1 are written down.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from visionset import wire
from visionset.cli._errors import EXIT_ANSWER_IS_NO
from visionset.cli._exporters import (
    ExcludeClassOption,
    IncludeClassOption,
    class_selection_of,
    pick_addressed,
    selection_lines,
)
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.formats import registry
from visionset.jobs import export as export_job
from visionset.jobs.inline import Surface, recorded_export
from visionset.jobs.settings import export_budget
from visionset.kernel.domain import INFORMATIONAL_FACETS, ExportCompatibility, ExportTarget
from visionset.kernel.ports import Exporter
from visionset.kernel.services import (
    EXPORT_REPORT_FILENAME,
    PreprocessingRecipeService,
    ReleaseService,
)
from visionset.preprocessing import registry as preprocessing_registry


def export(
    project: ProjectOption,
    release: Annotated[str, typer.Option("--release", help="The release tag.")],
    # ``format_name``, not ``format``: the builtin would be shadowed for the rest
    # of the module. Typer takes the flag's spelling from the option, not the
    # parameter, so ``--format`` is unaffected.
    format_name: Annotated[
        str | None,
        typer.Option(
            "--format",
            "-f",
            help="An installed format's name. `visionset format list` says which.",
        ),
    ] = None,
    target: Annotated[
        str | None,
        typer.Option(
            "--target",
            "-t",
            help="The model to train, resolved to its format. `visionset target list` says which.",
        ),
    ] = None,
    out: Annotated[
        Path | None,
        typer.Option(
            "--out",
            "-o",
            file_okay=False,
            help=(
                "Where to write: an empty or missing directory outside the workspace. "
                "Created if missing; never emptied. Not used by --check."
            ),
        ),
    ] = None,
    check: Annotated[
        bool,
        typer.Option(
            "--check",
            help="Report what this format would lose and write nothing. Exits 1 if it would.",
        ),
    ] = False,
    allow_lossy: Annotated[
        bool,
        typer.Option(
            "--allow-lossy",
            help=(
                "Accept losing annotations, geometry or task-relevant fields. "
                "Confidence, provenance and groups never need it."
            ),
        ),
    ] = False,
    allow_non_empty: Annotated[
        bool,
        typer.Option(
            "--allow-non-empty",
            help="Write into an --out that already holds files, keeping them.",
        ),
    ] = False,
    recipe: Annotated[
        str | None,
        typer.Option(
            "--recipe",
            help=(
                "A pre-processing recipe of the project, by name. "
                "`visionset recipe list` says which."
            ),
        ),
    ] = None,
    include_class: IncludeClassOption = None,
    exclude_class: ExcludeClassOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Write a release out for a target, or in an installed format.

    Exactly one of `--target` and `--format`. `visionset target list` says which
    models can be trained on what this installation writes, and
    `visionset format list` which formats are installed; a name that is not
    among them is refused with the list, at exit 1.

    With `--check` nothing is written: it prints the per-class compatibility
    report — what is carried, what arrives coarser, what is dropped and why — and
    exits 1 if the format would lose anything, so
    `visionset export --check ... && visionset export ...` means something.

    `--recipe` applies one of the project's pre-processing recipes: every image
    is resized as the recipe says, and augmented variants are written for the
    train fold. `--check` with a recipe also refuses now what the export would
    refuse — augmentation over a release published without a split, a step
    that cannot move a geometry the release carries, or any recipe on an export
    that writes scans.

    `--include-class` or `--exclude-class`, each repeatable and never both,
    writes only some of the release's classes, named as the release froze them.
    The format numbers the retained classes, in the release's order, by its own
    rules, and the release itself is unchanged. Leaving a class
    out is requested, not lost, so it needs no `--allow-lossy`, and the report
    records the selection and what it removed.
    """
    # A usage error rather than a domain one, so Click formats it and it exits 2:
    # nothing has been resolved yet, no workspace has been opened, and the mistake
    # is in the command line rather than in the workspace.
    if not check and out is None:
        raise typer.BadParameter("Required unless --check is given.", param_hint="--out")
    if (target is None) == (format_name is None):
        raise typer.BadParameter(
            "Give exactly one of --target and --format.", param_hint="--target / --format"
        )

    with opened_workspace(workspace) as service:
        selection = class_selection_of(include_class, exclude_class)
        # Inside the block on purpose: ``ExportFormatNotFound`` and
        # ``ExportTargetNotFound`` are ``VisionSetError``s naming every installed
        # name, and ``opened_workspace`` is what turns one into a sentence and exit 1.
        plugin, addressed = _resolve(target, format_name)
        found = ReleaseService(service).resolve(project, release)
        spec = (
            None
            if recipe is None
            else PreprocessingRecipeService(service).for_release(found.id, recipe).spec
        )
        if check:
            report = ReleaseService(service, export_budget()).check_export(
                found.id,
                plugin,
                target=addressed,
                recipe=spec,
                drivers=None if spec is None else preprocessing_registry.drivers(),
                class_selection=selection,
            )
            _report(report, json_out=json_out)
            # `consent_required` is what `ReleaseService.export` gates on, and not
            # `compatible` alone: a lossy format asks for consent over a release
            # holding attributes it does not write, and `--check && export`
            # must not promise what the export then refuses.
            if report.consent_required or report.refusal is not None:
                raise typer.Exit(code=EXIT_ANSWER_IS_NO)
            return
        # `out` is not None here — the guard above is what makes that true, and
        # mypy cannot see through it across the `with`.
        assert out is not None
        payload = export_job.payload_for(
            found.id,
            plugin.format_name,
            target=None if addressed is None else addressed.name,
            allow_lossy=allow_lossy,
            recipe=None if spec is None else (recipe, spec),
            class_selection=selection,
        )
        with recorded_export(Surface.CLI, service, payload) as run:
            result = ReleaseService(service, export_budget()).export(
                found.id,
                plugin,
                out.expanduser().absolute(),
                allow_lossy=allow_lossy,
                allow_non_empty=allow_non_empty,
                target=addressed,
                recipe=spec,
                recipe_name=recipe,
                drivers=None if spec is None else preprocessing_registry.drivers(),
                checkpoint=run.checkpoint,
                class_selection=selection,
            )
            run.finished(result)
    if json_out:
        document(wire.export_result(result))
        return
    note(
        f"Exported {found.tag!r} as {result.format_name}: "
        f"{result.file_count} file(s), {result.total_bytes} byte(s)."
    )
    if result.preprocessing is not None:
        note(
            f"Recipe {recipe!r} applied: {result.source_file_count} source image(s), "
            f"{result.augmented_file_count} augmented variant(s), "
            "written for the train fold only."
        )
    if result.compatibility.class_selection is not None:
        for line in selection_lines(result.compatibility.class_selection):
            note(line)
    # On stderr with the rest of the prose, so `visionset export ... | xargs`
    # still gets exactly the directory. Named classes with a count rather than a
    # total, because "polygon, 1204" is what somebody acts on and a bare total is
    # not; the file in the output has the rest.
    #
    # Two lines, not one: a single "Not carried" line would also cover classes the
    # exporter goes on to write as boxes, so the one sentence a user reads about
    # their export would be wrong about half of what it listed. What disappears
    # and what arrives coarser are different decisions.
    #
    # A row a cropping resize or a lossy augmentation split off is the recipe's
    # loss, not the format's, and says so.
    for rows, by_format, by_crop, by_augment in (
        (
            result.compatibility.excluded,
            "Not carried by {}",
            "Cut away by the {} resize",
            "Variant copies cut away by {}",
        ),
        (
            result.compatibility.degraded,
            "Written in a reduced form by {}",
            "Cut down by the {} resize",
            "Variant copies cut down by {}",
        ),
    ):
        format_rows = [one for one in rows if one.cropped_by is None and one.augmented_by is None]
        if format_rows:
            listed = ", ".join(f"{one.label_class} ({one.annotations})" for one in format_rows)
            note(f"{by_format.format(result.format_name)}: {listed}. See {EXPORT_REPORT_FILENAME}.")
        for strategy in sorted({one.cropped_by for one in rows if one.cropped_by is not None}):
            cut = [one for one in rows if one.cropped_by == strategy]
            listed = ", ".join(f"{one.label_class} ({one.annotations})" for one in cut)
            note(f"{by_crop.format(strategy)}: {listed}. See {EXPORT_REPORT_FILENAME}.")
        for op in sorted({one.augmented_by for one in rows if one.augmented_by is not None}):
            cut = [one for one in rows if one.augmented_by == op]
            listed = ", ".join(f"{one.label_class} ({one.annotations})" for one in cut)
            note(f"{by_augment.format(op)}: {listed}. See {EXPORT_REPORT_FILENAME}.")
    if result.compatibility.untagged_assets:
        note(
            f"Left out by {result.format_name}: {result.compatibility.untagged_assets} "
            f"asset(s) that carry no classification tag. See {EXPORT_REPORT_FILENAME}."
        )
    typer.echo(str(result.directory))


def _resolve(target: str | None, format_name: str | None) -> tuple[Exporter, ExportTarget | None]:
    """The plugin the command line named, and the target when it named one.

    A format reached through a former name still works, and says so on stderr:
    the alias is honoured for one release, and a script that types it should
    learn that here rather than from the release that removes it.
    """
    # Through the module, so a test can substitute the scan the way the job handler lets it.
    installed = registry.exporters()
    plugin, addressed, alias = pick_addressed(installed, target, format_name)
    if addressed is not None:
        return plugin, addressed
    if alias is not None:
        note(
            f"--format {alias} is deprecated and will be removed in the next release; "
            f"use --format {plugin.format_name}."
        )
    return plugin, None


def _report(report: ExportCompatibility, *, json_out: bool) -> None:
    """The per-class answer, as `--json` or as columns.

    Columns rather than ``rich.table``: box drawing pads to ``COLUMNS`` and wraps,
    which makes the output width-dependent and neither ``cut``-able nor testable.
    The header prints even with no rows, so ``| tail -n +2`` is stable.

    The class name is first for the same reason every listing leads with its id:
    ``awk '{print $1}'`` has to be the identifier. A class has no id, and its name
    is normalized so it can hold internal whitespace — which is exactly why the
    summary line beneath repeats the counts rather than asking anybody to add up
    a column.
    """
    if json_out:
        document(wire.export_compatibility(report))
        return

    table(
        ["CLASS", "GEOMETRY", "STATUS", "ANNOTATIONS", "ASSETS", "REASON"],
        [
            [
                one.label_class,
                one.geometry.value,
                one.status.value,
                str(one.annotations),
                str(one.assets),
                one.reason or "",
            ]
            for one in report.classes
        ],
    )

    if report.class_selection is not None:
        for line in selection_lines(report.class_selection):
            note(line)
    if report.refusal is None:
        for one in report.format_notes:
            note(one)
    # On stderr with the rest of the prose, so the table alone is what a pipe
    # gets. Both numbers, always, and never added together: "gone" and "coarser"
    # are different things to consent to, and one total covering both is a
    # sentence that is wrong about half of what it counts.
    if report.refusal is None and not report.consent_required:
        if report.uncarried:
            held = ", ".join(one.value.replace("_", " ") for one in report.uncarried)
            note(
                f"{report.format_name} does not write the {held} this release holds; "
                "this is informational and needs no --allow-lossy."
            )
        else:
            note(f"{report.format_name} carries everything this release holds.")
        return
    if not report.compatible:
        crops = sorted({one.cropped_by for one in report.classes if one.cropped_by is not None})
        ops = sorted({one.augmented_by for one in report.classes if one.augmented_by is not None})
        subject = report.format_name + "".join(f" after the {one} resize" for one in crops)
        subject += "".join(f" with the {one} augmentation" for one in ops)
        note(
            f"{subject} would drop {report.excluded_annotations} annotation(s) "
            f"across {report.excluded_assets} asset(s), and write "
            f"{report.degraded_annotations} annotation(s) across "
            f"{report.degraded_assets} asset(s) in a reduced form."
        )
    if report.untagged_assets:
        note(
            f"{report.format_name} would leave out {report.untagged_assets} asset(s) "
            "that carry no classification tag."
        )
    if report.uncarried and report.refusal is None:
        held = ", ".join(one.value.replace("_", " ") for one in report.uncarried)
        note(f"{report.format_name} does not write the {held} this release holds.")
        if any(one in INFORMATIONAL_FACETS for one in report.uncarried):
            note("Confidence, provenance and groups are informational; the rest need consent.")
    elif report.compatible and report.consent_required:
        # A lossy format that does not say what it loses asks every time, and the
        # per-class table structurally cannot show why.
        note(
            f"{report.format_name} declares itself lossy, so it asks for consent even "
            "where the table above is clean — attributes, confidence and provenance "
            "are not classes."
        )
    if report.refusal is not None:
        note(f"{report.refusal}.")
        return
    note("Re-run without --check and with --allow-lossy to export anyway.")
