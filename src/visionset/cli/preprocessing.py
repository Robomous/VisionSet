# usage: from visionset.cli.preprocessing import recipe_app, spec_options
"""``visionset recipe`` — a project's pre-processing recipes, by name.

A recipe is a named ``RecipeSpec``: what an export does to every image and how
many augmented variants it makes. Nothing here transforms a pixel; a recipe is
applied by ``visionset export --recipe``, and the export keeps the spec by value,
so editing or deleting a recipe afterwards changes no export that already ran.

**Two ways to say what a recipe does, never both.** ``--spec FILE`` reads the
whole spec as JSON in the wire's own shape — what ``recipe show --json`` prints
— and is the one a script uses. The flag form builds the same value at the
prompt: ``--resize letterbox:640x640``, ``--augment hflip,brightness_contrast``,
``--variants 2``, ``--target yolo11``. Mixing the file with a flag is a usage
error at exit 2, because the file already says everything and a flag beside it
would either repeat it or contradict it.

The recipe grammar is the kernel's — at most one resize and it comes first,
augmentation needs variants and variants need augmentation — and a spec that
breaks it is refused with the rule, at exit 2: the mistake is on the command
line, and nothing has been opened yet.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any, Final
from uuid import UUID

import typer
from pydantic import ValidationError

from visionset import wire
from visionset.cli._errors import (
    EXIT_ANSWER_IS_NO,
    domain_errors,
    refused_input,
    validation_summary,
)
from visionset.cli._exporters import (
    ExcludeClassOption,
    IncludeClassOption,
    class_selection_of,
    pick_addressed,
    pick_target,
)
from visionset.cli._output import JsonOption, document, moment, note, table
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.formats import registry
from visionset.jobs.settings import export_budget
from visionset.kernel.domain import (
    AugmentOp,
    AugmentOperation,
    AugmentStep,
    BalancePolicy,
    BalanceReport,
    ClassBalance,
    ExportTarget,
    PreprocessingRecipe,
    RecipeAssessment,
    RecipeDepth,
    RecipeSpec,
    RecipeUsage,
    ReplayOutcome,
    ResizeStep,
    ResizeStrategy,
    Step,
    augment_operations,
    recipe_preset,
    recipe_presets,
)
from visionset.kernel.ports import Exporter
from visionset.kernel.services import (
    EXPORT_REPORT_FILENAME,
    PreprocessingRecipeService,
    ProjectService,
    ReleaseService,
    replay_report,
)
from visionset.preprocessing import registry as preprocessing_registry

recipe_app = typer.Typer(help="Manage a project's pre-processing recipes.", no_args_is_help=True)

_COLUMNS: Final = ("NAME", "TARGET", "STEPS", "VARIANTS", "UPDATED")

NameArgument = Annotated[str, typer.Argument(help="The recipe's name, unique within the project.")]

SpecOption = Annotated[
    Path | None,
    typer.Option(
        "--spec",
        exists=True,
        dir_okay=False,
        help="A JSON file holding the whole spec, in the shape `recipe show --json` prints.",
    ),
]
ResizeOption = Annotated[
    str | None,
    typer.Option(
        "--resize",
        metavar="STRATEGY:WxH",
        help=(
            "Resize every image: `letterbox:640x640`, `stretch:640x480`, `fill:640x640` "
            "or `center_crop:640x640`."
        ),
    ),
]
PadOption = Annotated[
    int,
    typer.Option(
        "--pad", help="The grey letterbox and center_crop pad with, 0 to 255.", min=0, max=255
    ),
]
AugmentOption = Annotated[
    str | None,
    typer.Option(
        "--augment",
        metavar="OPS",
        help=(
            "Comma-separated augmentations, such as hflip,brightness_contrast; "
            "`visionset recipe operations` lists every one."
        ),
    ),
]
AmountOption = Annotated[
    float,
    typer.Option("--amount", help="How far brightness and contrast may move, 0 to 0.5."),
]
VariantsOption = Annotated[
    int | None,
    typer.Option(
        "--variants",
        min=0,
        max=8,
        help=(
            "Augmented variants per train-fold image, 0 to 8 (the most one image gets "
            "with --balance). Validation and test images get none."
        ),
    ),
]
TargetOption = Annotated[
    str | None,
    typer.Option("--target", help="The export target whose hints this recipe was written from."),
]
PresetOption = Annotated[
    str | None,
    typer.Option(
        "--preset",
        help=(
            "Start from a ready-made recipe; `visionset recipe presets` lists them. "
            "--resize, --variants and --balance adjust it."
        ),
    ),
]
BalanceOption = Annotated[
    str | None,
    typer.Option(
        "--balance",
        metavar="POLICY",
        help=(
            "Plan variants per train image toward class counts: `uniform`, or "
            "`class_target:CLASS=N,CLASS=N`. --variants is then the most one image gets."
        ),
    ),
]
MaxVariantsOption = Annotated[
    int | None,
    typer.Option(
        "--max-variants", min=1, help="With --balance: the most variants the whole export draws."
    ),
]


def spec_of(
    spec: Path | None,
    *,
    resize: str | None,
    pad: int,
    augment: str | None,
    amount: float,
    variants: int | None,
    target: str | None,
    preset: str | None = None,
    balance: str | None = None,
    max_variants: int | None = None,
) -> RecipeSpec:
    """The spec the command line describes.

    Flags that contradict each other, an option value that is not the shape its
    flag takes, and a file that is not JSON are usage errors (exit 2). A spec the
    domain refuses, whether through ``RecipeSpec`` or through a strategy, augmentation,
    balance policy or preset the catalog does not know, is the same
    ``VALIDATION_ERROR`` REST and MCP answer, at exit 1.

    ``preset`` starts from a catalog recipe instead of an empty one: its steps
    stand, ``resize`` is put in front of them and ``variants`` replaces its count.
    """
    flagged = any(
        one is not None
        for one in (resize, augment, variants, target, preset, balance, max_variants)
    )
    if spec is not None and flagged:
        raise typer.BadParameter(
            "Give either --spec or the flag form (--preset, --resize, --augment, --variants, "
            "--target, --balance)."
        )
    if spec is None and not flagged:
        raise typer.BadParameter(
            "Say what the recipe does: --spec FILE, --preset NAME, or --resize/--augment."
        )
    if preset is not None and augment is not None:
        raise typer.BadParameter("--preset already names its augmentations; drop --augment.")
    if max_variants is not None and balance is None:
        raise typer.BadParameter("--max-variants caps a balance; give --balance with it.")
    try:
        if spec is not None:
            return RecipeSpec.model_validate(_spec_document(spec))
        steps: list[Step] = []
        if resize is not None:
            steps.append(_resize_of(resize, pad))
        if preset is not None:
            chosen = recipe_preset(preset).spec
            steps.extend(chosen.steps)
            count = chosen.variants_per_asset if variants is None else variants
        else:
            for name in _augment_names(augment):
                steps.append(AugmentStep(op=AugmentOp(name), amount=amount))
            count = variants or 0
        return RecipeSpec(
            target=target,
            steps=tuple(steps),
            variants_per_asset=count,
            balance=None if balance is None else _balance_of(balance, max_variants),
        )
    except (ValidationError, ValueError) as exc:
        raise refused_input(_one_line(exc)) from exc


def _balance_of(value: str, max_variants: int | None) -> ClassBalance:
    policy, _, rest = value.partition(":")
    targets: dict[str, int] = {}
    for part in (one.strip() for one in rest.split(",") if one.strip()):
        name, equals, count = (piece.strip() for piece in part.rpartition("="))
        if not equals or not name or not (count.isascii() and count.isdigit()):
            raise typer.BadParameter(
                f"--balance targets are CLASS=N, e.g. class_target:car=500, not {part!r}"
            )
        if name in targets:
            raise typer.BadParameter(f"--balance names {name!r} twice")
        targets[name] = int(count)
    try:
        chosen = BalancePolicy(policy)
    except ValueError as exc:
        known = ", ".join(one.value for one in BalancePolicy)
        raise ValueError(f"--balance policy must be one of {known}, not {policy!r}") from exc
    return ClassBalance(policy=chosen, targets=targets, max_variants=max_variants)


def _spec_document(path: Path) -> Any:
    """The file's spec: bare, or the whole ``recipe show --json`` document.

    ``recipe show --json`` prints the recipe with its spec under ``spec``, and the
    help says that output can be fed back, so both shapes are read.
    """
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{path} is not JSON: {exc}") from exc
    if isinstance(loaded, dict) and isinstance(loaded.get("spec"), dict) and "steps" not in loaded:
        return loaded["spec"]
    return loaded


def _resize_of(value: str, pad: int) -> ResizeStep:
    strategy, _, size = value.partition(":")
    width, _, height = size.partition("x")
    if not (strategy and width.isdigit() and height.isdigit()):
        raise typer.BadParameter(
            f"--resize takes STRATEGY:WxH, e.g. letterbox:640x640, not {value!r}"
        )
    try:
        chosen = ResizeStrategy(strategy)
    except ValueError as exc:
        known = ", ".join(one.value for one in ResizeStrategy)
        raise ValueError(f"--resize strategy must be one of {known}, not {strategy!r}") from exc
    return ResizeStep(strategy=chosen, width=int(width), height=int(height), pad_value=pad)


def _augment_names(value: str | None) -> list[str]:
    if value is None:
        return []
    names = [part.strip() for part in value.split(",") if part.strip()]
    known = {one.value for one in AugmentOp}
    for name in names:
        if name not in known:
            raise ValueError(
                f"--augment names must be among {', '.join(sorted(known))}, not {name!r}"
            )
    return names


def _one_line(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return validation_summary(exc)
    return str(exc)


def _steps_summary(spec: RecipeSpec) -> str:
    parts = []
    for step in spec.steps:
        if isinstance(step, ResizeStep):
            parts.append(f"{step.strategy.value} {step.width}x{step.height}")
        else:
            parts.append(step.op.value)
    return ", ".join(parts) or "none"


def _row(recipe: PreprocessingRecipe) -> tuple[str, ...]:
    return (
        recipe.name,
        recipe.spec.target or "",
        _steps_summary(recipe.spec),
        str(recipe.spec.variants_per_asset),
        moment(recipe.updated_at),
    )


def _variants_phrase(spec: RecipeSpec) -> str:
    count = spec.variants_per_asset
    if count == 0:
        return "no augmented variants."
    amount = f"up to {count}" if spec.balance is not None else str(count)
    return (
        f"{amount} augmented variant(s) per train-fold image; validation and test images get none."
    )


def _print(
    recipe: PreprocessingRecipe, *, used_by: RecipeUsage | None, json_out: bool, verb: str
) -> None:
    if json_out:
        document(wire.preprocessing_recipe(recipe, used_by=used_by))
        return
    steps = _steps_summary(recipe.spec)
    note(f"{verb} recipe {recipe.name!r}: {steps}, {_variants_phrase(recipe.spec)}")
    typer.echo(recipe.name)


@recipe_app.command("create")
def recipe_create(
    name: NameArgument,
    project: ProjectOption,
    spec: SpecOption = None,
    resize: ResizeOption = None,
    pad: PadOption = 114,
    augment: AugmentOption = None,
    amount: AmountOption = 0.2,
    variants: VariantsOption = None,
    target: TargetOption = None,
    preset: PresetOption = None,
    balance: BalanceOption = None,
    max_variants: MaxVariantsOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Store a new recipe under a name.

    Either `--spec FILE` or the flag form, which `--preset` starts from a
    catalog recipe. Augmentation runs on the train fold only: `--variants N`
    adds N augmented copies of each train-fold image (at most N with
    `--balance`), and validation and test images get none, so `--variants`
    above 0 needs a release published with a split. A resize applies to every
    fold's base images.
    """
    built = spec_of(
        spec,
        resize=resize,
        pad=pad,
        augment=augment,
        amount=amount,
        variants=variants,
        target=target,
        preset=preset,
        balance=balance,
        max_variants=max_variants,
    )
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        recipes = PreprocessingRecipeService(service)
        created = recipes.create(resolved.id, name, built)
        used_by = recipes.usage(resolved.id).get(created.name)
    _print(created, used_by=used_by, json_out=json_out, verb="Created")


@recipe_app.command("list")
def recipe_list(
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List a project's recipes, oldest first."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        service_recipes = PreprocessingRecipeService(service)
        recipes = service_recipes.list(resolved.id)
        usage = service_recipes.usage(resolved.id)
    if json_out:
        document(
            wire.page(
                [wire.preprocessing_recipe(one, used_by=usage.get(one.name)) for one in recipes]
            )
        )
        return
    table(_COLUMNS, [_row(one) for one in recipes])
    if not recipes:
        note(f"Project {resolved.name!r} has no pre-processing recipes.")


@recipe_app.command("show")
def recipe_show(
    name: NameArgument,
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Print one recipe. `--json` is the shape `--spec` reads back, under `spec`."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        recipes = PreprocessingRecipeService(service)
        recipe = recipes.get(resolved.id, name)
        used_by = recipes.usage(resolved.id).get(recipe.name)
    if json_out:
        document(wire.preprocessing_recipe(recipe, used_by=used_by))
        return
    table(_COLUMNS, [_row(recipe)])


@recipe_app.command("preview")
def recipe_preview(
    project: ProjectOption,
    asset: Annotated[UUID, typer.Option("--asset", help="The asset to render, by id.")],
    output: Annotated[
        Path,
        typer.Option(
            "--output", "-o", help="Where to write the rendered image, at most 512 px on a side."
        ),
    ],
    variant: Annotated[
        int, typer.Option("--variant", min=0, help="0 is the base image; 1.. are augmented.")
    ] = 0,
    showcase: Annotated[
        bool, typer.Option("--showcase", help="Fix augmentation draws at each step's strength.")
    ] = False,
    target: Annotated[
        str | None,
        typer.Option("--target", help="Narrow the labels as an export to this target does."),
    ] = None,
    spec: SpecOption = None,
    resize: ResizeOption = None,
    pad: PadOption = 114,
    augment: AugmentOption = None,
    amount: AmountOption = 0.2,
    variants: VariantsOption = None,
    preset: PresetOption = None,
    balance: BalanceOption = None,
    max_variants: MaxVariantsOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Render one asset through a spec the way an export would, and write the image.

    The spec is `--spec FILE` or the flag form, as for `recipe create`; nothing is
    saved. The image goes to `--output`; `--json` prints the preview document as
    REST answers it, with `image_base64` replaced by the written `path` and `bytes`.
    """
    built = spec_of(
        spec,
        resize=resize,
        pad=pad,
        augment=augment,
        amount=amount,
        variants=variants,
        target=None,
        preset=preset,
        balance=balance,
        max_variants=max_variants,
    )
    if variant > built.variants_per_asset:
        raise typer.BadParameter(
            f"variant {variant} is not one this spec makes; it makes 0 to "
            f"{built.variants_per_asset}",
            param_hint="--variant",
        )
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        addressed = None if target is None else pick_target(registry.exporters(), target)[1]
        preview = PreprocessingRecipeService(service).preview(
            resolved.id,
            built,
            asset,
            variant=variant,
            drivers=preprocessing_registry.drivers(),
            showcase=showcase,
            target=addressed,
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(preview.image)
    if json_out:
        shown = {
            key: value
            for key, value in wire.preprocessing_preview(preview).items()
            if key != "image_base64"
        }
        document({**shown, "path": str(output), "bytes": len(preview.image)})
        return
    note(f"Wrote {len(preview.image)} bytes ({preview.media_type}) to {output}.")
    typer.echo(str(output))


@recipe_app.command("update")
def recipe_update(
    name: NameArgument,
    project: ProjectOption,
    spec: SpecOption = None,
    resize: ResizeOption = None,
    pad: PadOption = 114,
    augment: AugmentOption = None,
    amount: AmountOption = 0.2,
    variants: VariantsOption = None,
    target: TargetOption = None,
    preset: PresetOption = None,
    balance: BalanceOption = None,
    max_variants: MaxVariantsOption = None,
    rename: Annotated[
        str | None, typer.Option("--rename", help="A new name for the recipe.")
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Replace a recipe whole, and rename it with `--rename`.

    The spec is one value, so there is no field-at-a-time edit: say all of it
    again. Exports that already ran keep the spec they ran with.
    """
    built = spec_of(
        spec,
        resize=resize,
        pad=pad,
        augment=augment,
        amount=amount,
        variants=variants,
        target=target,
        preset=preset,
        balance=balance,
        max_variants=max_variants,
    )
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        recipes = PreprocessingRecipeService(service)
        updated = recipes.update(resolved.id, name, spec=built, new_name=rename)
        used_by = recipes.usage(resolved.id).get(updated.name)
    _print(updated, used_by=used_by, json_out=json_out, verb="Updated")


@recipe_app.command("delete")
def recipe_delete(
    name: NameArgument,
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Remove a recipe. No prompt: every export that used it kept its own copy."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        recipes = PreprocessingRecipeService(service)
        removed = recipes.delete(resolved.id, name)
        used_by = recipes.usage(resolved.id).get(removed.name)
    if json_out:
        document({"deleted": wire.preprocessing_recipe(removed, used_by=used_by)})
        return
    note(f"Deleted recipe {removed.name!r}.")


@recipe_app.command("operations")
def recipe_operations(json_out: JsonOption = False) -> None:
    """List every augmentation a recipe step can name, once per registered version.

    `--json` prints `visionset.wire.augment_operation` for each, the document
    the REST route and the `list_augmentation_operations` tool publish.
    """
    operations = augment_operations()
    if json_out:
        document(wire.page([wire.augment_operation(one) for one in operations]))
        return
    table(
        (
            "OP",
            "VERSION",
            "FAMILY",
            "PARAMETERS",
            "SEMANTICS",
            "LOSS",
            "DEPTH",
            "READS LABELS",
            "TASKS",
        ),
        [
            (
                one.op.value,
                str(one.version),
                one.family.value,
                _parameters_summary(one),
                one.semantics.value,
                one.loss.value,
                one.depth.value,
                "yes" if one.reads_labels else "no",
                ",".join(task.value for task in one.tasks),
            )
            for one in operations
        ],
    )
    if any(parameter.inert for one in operations for parameter in one.parameters):
        note(
            "A parameter marked 'no effect on this operation' is carried by every step but never "
            "read by that operation; the operation itself is still applied."
        )


@recipe_app.command("presets")
def recipe_presets_command(json_out: JsonOption = False) -> None:
    """List the ready-made recipes `--preset` starts from, and what each serves.

    A preset is an ordinary spec: `recipe create NAME --preset P` stores a copy
    to edit like any recipe. `--json` prints `visionset.wire.recipe_preset` for
    each, the document the REST route and the `list_recipe_presets` tool publish.
    """
    presets = recipe_presets()
    if json_out:
        document(wire.page([wire.recipe_preset(one) for one in presets]))
        return
    table(
        ("NAME", "TITLE", "TASKS", "KINDS", "STEPS", "VARIANTS"),
        [
            (
                one.name,
                one.title,
                ",".join(task.value for task in one.tasks) or "-",
                ",".join(kind.value for kind in one.kinds),
                _steps_summary(one.spec),
                str(one.spec.variants_per_asset),
            )
            for one in presets
        ],
    )


def _parameters_summary(operation: AugmentOperation) -> str:
    return "; ".join(
        f"{one.name} {one.kind.value} {one.range_text()} default {one.default}"
        + (" (no effect on this operation)" if one.inert else "")
        for one in operation.parameters
    )


@recipe_app.command("assess")
def recipe_assess(
    project: ProjectOption,
    release: Annotated[str, typer.Option("--release", help="The release tag.")],
    format_name: Annotated[
        str | None,
        typer.Option(
            "--format", "-f", help="An installed format's name. `visionset format list` says which."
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
    spec: SpecOption = None,
    resize: ResizeOption = None,
    pad: PadOption = 114,
    augment: AugmentOption = None,
    amount: AmountOption = 0.2,
    variants: VariantsOption = None,
    preset: PresetOption = None,
    balance: BalanceOption = None,
    max_variants: MaxVariantsOption = None,
    include_class: IncludeClassOption = None,
    exclude_class: ExcludeClassOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Say what a recipe would do to a release, without saving the recipe or writing anything.

    Exactly one of `--target` and `--format`, as for `visionset export`; here
    `--target` addresses the export, so a spec naming its own target is given
    with `--spec FILE`. Prints every step's verdict per class and geometry,
    then each class's train labels before and after for a balancing recipe,
    then the files the export would write, or the refusal it would answer
    with — and exits 1 then, as `export --check` does. `--include-class` and
    `--exclude-class` assess the export of only those classes, as for
    `visionset export`.
    """
    if (target is None) == (format_name is None):
        raise typer.BadParameter(
            "Give exactly one of --target and --format.", param_hint="--target / --format"
        )
    built = spec_of(
        spec,
        resize=resize,
        pad=pad,
        augment=augment,
        amount=amount,
        variants=variants,
        target=None,
        preset=preset,
        balance=balance,
        max_variants=max_variants,
    )
    with opened_workspace(workspace) as service:
        selection = class_selection_of(include_class, exclude_class)
        plugin, addressed = _addressed(target, format_name)
        found = ReleaseService(service).resolve(project, release)
        assessment = ReleaseService(service, export_budget()).assess_recipe(
            found.id,
            plugin,
            built,
            target=addressed,
            drivers=preprocessing_registry.drivers(),
            class_selection=selection,
        )
    _print_assessment(assessment, json_out=json_out)
    if assessment.refused:
        raise typer.Exit(code=EXIT_ANSWER_IS_NO)


@recipe_app.command("replay")
def recipe_replay(
    report: Annotated[
        Path,
        typer.Argument(
            exists=True,
            help=f"An export's {EXPORT_REPORT_FILENAME}, or the directory that holds it.",
        ),
    ],
    json_out: JsonOption = False,
) -> None:
    """Check that an export report's variants are reproducible here, without a workspace.

    Re-derives every plan the report recorded from the report's own recipe and
    compares it, then compares the codec and drivers that wrote the export with
    the ones installed now. `match` means every variant draws here exactly as
    recorded, under the codec and drivers that wrote it, so re-exporting the
    same release with the same recipe here reproduces it; `environment_differs`
    means the draws are the same but the codec or a driver is not, so the bytes
    may differ; `unrecorded` is a report older than plans, or an export without
    a recipe. Plans only: to compare bytes, export again and compare `mapping`.
    Exits 1 on `mismatch`, and on a file that is not a report this build reads.
    `--json` prints `visionset.wire.export_replay`.
    """
    path = report / EXPORT_REPORT_FILENAME if report.is_dir() else report
    with domain_errors():
        result = replay_report(path.read_bytes(), preprocessing_registry.drivers())
    if json_out:
        document(wire.export_replay(result))
    else:
        note(f"Replay: {result.outcome.value}, {result.plans_checked} plan(s) checked.")
        if not result.recipe_hash_matches:
            note("  The recipe hash the report records is not the hash of its own recipe.")
        for one in result.mismatches:
            note(f"  plan differs: {one.content_hash} variant {one.variant}")
        for label, keys in (
            ("no plan for a written variant", result.missing_plans),
            ("plan for a variant not written", result.unexpected_plans),
            ("plan recorded twice", result.duplicate_plans),
        ):
            for key in keys:
                note(f"  {label}: {key.content_hash} variant {key.variant}")
        for difference in result.environment:
            note(
                f"  {difference.subject}: recorded {difference.recorded or 'none'}, "
                f"installed {difference.current or 'none'}"
            )
    if result.outcome is ReplayOutcome.MISMATCH:
        raise typer.Exit(code=EXIT_ANSWER_IS_NO)


def _addressed(target: str | None, format_name: str | None) -> tuple[Exporter, ExportTarget | None]:
    installed = registry.exporters()
    exporter, addressed, _ = pick_addressed(installed, target, format_name)
    return exporter, addressed


def _print_assessment(assessment: RecipeAssessment, *, json_out: bool) -> None:
    if json_out:
        document(wire.recipe_assessment(assessment))
        return
    table(
        ("STEP", "CLASS", "GEOMETRY", "VERDICT", "ANNOTATIONS", "REASONS"),
        [
            (
                one.step,
                one.label_class or "-",
                "-" if one.geometry is None else one.geometry.value,
                one.verdict.value,
                str(one.annotations),
                ",".join(reason.value for reason in one.reasons),
            )
            for one in assessment.resolution.entries
        ],
    )
    if assessment.balance is not None:
        _print_balance(assessment.balance)
    if assessment.depth is not None:
        _print_depth(assessment.depth)
    if assessment.refusal is not None:
        note(f"Refused ({assessment.refusal.code}): {assessment.refusal.message}")
        return
    counts = assessment.counts
    assert counts is not None
    note(
        f"Estimate, nothing written yet: {counts.source_files} source image(s) plus "
        f"{counts.augmented_files} augmented variant(s) of train-fold images, "
        f"{counts.source_files + counts.augmented_files} image(s) in all."
    )
    if counts.estimated_bytes is not None:
        note(f"Estimated size: about {counts.estimated_bytes:,} byte(s), not exact.")
    if counts.train_images is not None:
        base_train = counts.train_images - counts.augmented_files
        note(
            f"Folds after export: train {counts.train_images} ({base_train} source + "
            f"{counts.augmented_files} variant(s)), val {counts.val_images}, "
            f"test {counts.test_images}; val and test get no variants."
        )
    if counts.dropped_labels or counts.clipped_labels:
        note(
            f"A cropping resize cuts {counts.dropped_labels} label(s) away and "
            f"{counts.clipped_labels} down; the export needs --allow-lossy."
        )
    if counts.augment_dropped_labels or counts.augment_clipped_labels:
        note(
            f"The augmentations cut {counts.augment_dropped_labels} variant label(s) away and "
            f"cut down, hide or haze {counts.augment_clipped_labels}; the export needs "
            "--allow-lossy."
        )


def _print_depth(depth: RecipeDepth) -> None:
    if not depth.written:
        note(f"{depth.maps} depth map(s) are left out: this format writes none.")
        return
    if depth.dropped_by:
        note(
            f"{', '.join(depth.dropped_by)} cannot carry a depth map: the variants are written "
            f"without one, the {depth.maps} base image(s) keep theirs; the export needs "
            "--allow-lossy."
        )
    if depth.resampled_by:
        steps = ", ".join(depth.resampled_by)
        note(
            f"{depth.maps} depth map(s) move with their pictures ({steps}), "
            "nearest-neighbour: no distance is blended or interpolated."
        )


def _print_balance(balance: BalanceReport) -> None:
    note(
        f"Balance ({balance.policy.value}): {balance.variants} variant(s) for "
        f"{balance.images} train image(s); labels counted on the train fold, before any loss."
    )
    table(
        ("CLASS", "BEFORE", "AFTER", "TARGET"),
        [
            (
                one.label_class,
                str(one.before),
                str(one.after),
                "-" if one.target is None else str(one.target),
            )
            for one in balance.classes
        ],
    )
    absent = [one.label_class for one in balance.classes if one.before == 0 and one.target]
    if absent:
        note(f"No train label to copy for: {', '.join(absent)}.")
