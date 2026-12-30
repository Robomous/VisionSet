# usage: from visionset.cli.releases import release_app
"""``visionset release`` — freezing a dataset, and proving it is still frozen.

Commands: ``publish``, ``list``, ``verify``, ``quality``, ``split-report``, ``split-preview``,
``split-preview-members``, ``split-leakage``.
A release is the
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
from visionset.cli._errors import (
    EXIT_ANSWER_IS_NO,
    domain_errors,
    refused_input,
    validation_summary,
)
from visionset.cli._exporters import pick_format, pick_target
from visionset.cli._output import JsonOption, document, moment, note, table
from visionset.cli._quality import print_quality
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.formats import registry
from visionset.inference import workspace_embedder
from visionset.kernel import NoSplitRecipe, VisionSetError
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    NEAR_DUPLICATE_DEFAULT_LIMIT,
    NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    PreviewMemberPage,
    PreviewUnit,
    SharedSequenceStatus,
    SplitBalance,
    SplitClassCell,
    SplitFold,
    SplitFoldPopulation,
    SplitGrouping,
    SplitImbalance,
    SplitLeakageEvidence,
    SplitLeakageQuery,
    SplitLeakageReport,
    SplitLeakageSequence,
    SplitPreviewUnit,
    SplitRecipe,
    SplitReport,
    SplitWarning,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.services import (
    ProjectService,
    QualityService,
    ReleaseService,
)
from visionset.kernel.services.preview_scope_service import PreviewScopeService
from visionset.wire import analytics as wire_analytics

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
    """``"0.7,0.15,0.15"`` as a recipe.

    A string that is not three numbers, or a flag with nothing to apply to, is a
    usage error (exit 2). A recipe the domain refuses, such as fractions that do
    not add up, is the same ``VALIDATION_ERROR`` REST and MCP answer, at exit 1.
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
        raise refused_input(f"--split {value!r}: {validation_summary(exc)}") from exc
    except ValueError as exc:
        raise refused_input(f"--split {value!r}: {exc}") from exc


def _split_warnings(
    releases: ReleaseService, release_id: UUID
) -> tuple[tuple[SplitWarning, ...], VisionSetError | None]:
    """The cut's warnings, and the refusal that kept them from being computed, if any.

    The release is already committed, so a refusal is returned for the caller to
    report after the publish result, never raised here. A release without a split
    recipe has nothing to warn about, which is not a failure.
    """
    try:
        return releases.split_report(release_id).warnings, None
    except NoSplitRecipe:
        return (), None
    except VisionSetError as exc:
        return (), exc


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
                "Snapshot work nobody has reviewed, instead of refusing: saved in an open "
                "batch, or assets emptied in one that then skipped them or was deleted."
            ),
        ),
    ] = False,
    exclude_estimated_depth: Annotated[
        bool,
        typer.Option(
            "--exclude-estimated-depth",
            help=(
                "Leave every estimated depth map out of the release, keeping the assets "
                "and their measured and imported maps."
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
    never stops a publish. If the report itself cannot be computed, the release
    is still published and reported, the refusal and its code go to stderr, and
    the exit status is 1: a check that did not run is not a clean cut.

    With ``--group-by sequence``, refused (``SEQUENCE_SPLIT_REFUSED``) when no
    asset sits in a sequence, or when the blocks leave a requested fold empty.

    Refused when an open batch has saved work on assets the dataset holds; finish and
    promote the batch, or pass --allow-unreviewed. The same goes for an asset that lost
    its labels in a batch which then skipped it or was deleted. Refused whatever the flag when an
    asset that had labels when an open batch began has none now.

    With ``--exclude-estimated-depth``, the release holds no model's depth map;
    how many it left out is said here and in ``excluded_estimated_depth_count``.
    """
    recipe = _split_of(split, seed, group_by, block_size)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        releases = ReleaseService(service)
        published = releases.publish(
            dataset.id,
            tag,
            split=recipe,
            allow_unreviewed=allow_unreviewed,
            exclude_estimated_depth=exclude_estimated_depth,
        )
        warnings, unchecked = (
            _split_warnings(releases, published.id) if recipe is not None else ((), None)
        )
    if json_out:
        document(wire.release(published))
        _report_unchecked_split(unchecked)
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
    if published.excluded_estimated_depth_count:
        note(
            f"Left out the estimated depth map of "
            f"{published.excluded_estimated_depth_count} asset(s); the manifest names them."
        )
    for warning in warnings:
        note(f"Warning: {warning.message} [{warning.code}]")
    typer.echo(str(published.id))
    _report_unchecked_split(unchecked)


def _report_unchecked_split(unchecked: VisionSetError | None) -> None:
    if unchecked is None:
        return
    note(
        f"The release is published and immutable, but its split report could not be computed "
        f"[{error_code(unchecked)}]: {unchecked}. Run `release split-report`."
    )
    raise typer.Exit(1)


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
            exporter, resolved_target = pick_target(installed, target)
        elif format_name is not None:
            exporter = pick_format(installed, format_name)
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

    The balance tables give, per class and fold, labels/assets/prevalence, then what
    is known of each fold's assets and the imbalance of its declared classes. `-` is
    unavailable, never 0; stderr says why.
    """
    with opened_workspace(workspace) as service:
        release = ReleaseService(service).resolve(project, tag)
        report = ReleaseService(service).split_report(release.id)
    if json_out:
        document(wire.split_report(report))
        return
    _print_split_report(report)


def _print_split_report(report: SplitReport) -> None:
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
    _print_split_balance(report.balance)
    for warning in report.warnings:
        note(f"Warning: {warning.message} [{warning.code}]")


def _print_split_balance(balance: SplitBalance) -> None:
    folds = {"train": balance.train, "val": balance.val, "test": balance.test}
    if balance.classes:
        typer.echo("")
        typer.echo("Labels/assets/prevalence:")
        table(
            ("CLASS", "DECLARED", *(name.upper() for name in _FOLDS)),
            [
                (
                    one.name,
                    "yes" if one.declared else "no",
                    *(_cell(cell) for cell in (one.train, one.val, one.test)),
                )
                for one in balance.classes
            ],
        )
    typer.echo("")
    table(
        (
            *("FOLD", "LABELED", "NEGATIVE", "UNREVIEWED"),
            *("LABEL IMBALANCE", "ASSET IMBALANCE", "ABSENT CLASSES"),
        ),
        [
            (
                name,
                str(fold.labeled),
                str(fold.negatives),
                str(fold.unreviewed),
                _ratio(fold.annotation_imbalance),
                _ratio(fold.asset_imbalance),
                _absent(fold),
            )
            for name, fold in folds.items()
        ],
    )
    for name, fold in folds.items():
        reason = fold.reason or fold.asset_imbalance.reason
        if reason is not None:
            what = "Prevalence and imbalance" if fold.reason else "Imbalance"
            note(f"{what} unavailable in {name}: {reason}")


def _cell(cell: SplitClassCell) -> str:
    prevalence = "-" if cell.prevalence is None else f"{cell.prevalence:.1%}"
    return f"{cell.annotations}/{cell.assets}/{prevalence}"


def _ratio(imbalance: SplitImbalance) -> str:
    if imbalance.ratio is not None:
        return f"{imbalance.ratio:.2f}"
    if imbalance.present_ratio is not None:
        return f"- ({imbalance.present_ratio:.2f} without the absent)"
    return "-"


def _absent(fold: SplitFoldPopulation) -> str:
    if fold.reason is not None:
        return "-"
    return ", ".join(fold.asset_imbalance.absent) or "none"


@release_app.command("split-leakage")
def release_split_leakage(
    tag: Annotated[str, typer.Argument(help="The release tag, case-sensitively.")],
    project: ProjectOption,
    threshold: Annotated[
        float, typer.Option("--threshold", help="The lowest cosine of a near pair: 0.5 to 1.")
    ] = NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    candidates: Annotated[
        int,
        typer.Option(
            "--candidates", help="Nearest vectors of other folds each retrieves: 1 to 50."
        ),
    ] = NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    limit: Annotated[
        int, typer.Option("--limit", help="The most findings shown: 1 to 200.")
    ] = NEAR_DUPLICATE_DEFAULT_LIMIT,
    evidence: Annotated[
        list[SplitLeakageEvidence] | None,
        typer.Option(
            "--evidence",
            help="List only findings holding this kind of evidence; repeatable. Default: all.",
        ),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List pairs of a release's assets in different folds that may be one sample.

    Evidence is identical bytes (`exact_identity`), one sequence, clip or group label
    (`shared_sequence`), or stored image vectors of the curated model at least --threshold
    apart (`near_duplicate`); a pair lists all it holds. Two assets of one fold are never
    listed. Reads no weights and moves, reassigns or deletes nothing. When vectors were not
    compared, `near_duplicate_status` says why. `shared_sequence_status` says whether clip
    positions came from the manifest or the workspace. Findings are ranked by kind of evidence, so
    with many sequence findings a near duplicate can fall past --limit: `--evidence
    near_duplicate` lists those alone. A release published without a recipe is refused with
    `NO_SPLIT_RECIPE`.
    """
    with domain_errors():
        try:
            query = SplitLeakageQuery.model_validate(
                {
                    "scope": _UNRESOLVED,
                    "threshold": threshold,
                    "candidates": candidates,
                    "limit": limit,
                    **({} if evidence is None else {"evidence": evidence}),
                }
            )
        except ValidationError as exc:
            raise refused_input(validation_summary(exc)) from exc
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        release = ReleaseService(service).resolve(project, tag)
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
        model = workspace_embedder(service).model
        report = QualityService(service).assess_split_leakage(
            resolved.id, query.model_copy(update={"scope": scope}), model
        )
    if json_out:
        document(wire.split_leakage(report))
        return
    _print_split_leakage(report)


_UNRESOLVED: Final = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=UUID(int=0))
"""Stands in for the release while the knobs are checked, before any workspace is opened."""


def _print_split_leakage(report: SplitLeakageReport) -> None:
    note(
        f"{report.assets} asset(s) in folds; {report.findings_total} finding(s) holding "
        f"{', '.join(kind.value for kind in report.evidence)}"
    )
    note(
        f"Vector comparison {report.near_duplicate_status.value} at cosine >= "
        f"{report.threshold}: {report.vectors} vector(s) compared, {report.unembedded} "
        f"image(s) without one, {report.saturated} saturated"
    )
    note(_clip_positions(report))
    table(
        ("FOLDS", "EVIDENCE", "SIMILARITY", "LEFT", "RIGHT", "SHARED"),
        [
            (
                ":".join(one.split_pair),
                ", ".join(kind.value for kind in one.evidence),
                "-" if one.similarity is None else f"{one.similarity:.4f}",
                str(one.left.asset_id),
                str(one.right.asset_id),
                _shared(one.sequence, one.group_label),
            )
            for one in report.findings
        ],
    )
    if report.truncated:
        note(f"cut to {len(report.findings)} of {report.findings_total} findings; raise --limit")


def _clip_positions(report: SplitLeakageReport) -> str:
    match report.shared_sequence_status:
        case SharedSequenceStatus.MANIFEST:
            return "Clip positions frozen in the manifest"
        case SharedSequenceStatus.WORKSPACE:
            return "Clip positions read from the workspace now"
        case SharedSequenceStatus.NOT_DETERMINABLE:
            return (
                f"Shared sequences not determinable: {report.unplaced} asset(s) without clip "
                "positions"
            )


def _shared(sequence: SplitLeakageSequence | None, group_label: str | None) -> str:
    parts = [] if group_label is None else [f"group {group_label}"]
    if sequence is not None:
        parts.append(
            f"source {sequence.source_id} @{sequence.left_position}/{sequence.right_position}"
        )
    return "; ".join(parts) or "-"


@release_app.command("split-preview")
def release_split_preview(
    project: ProjectOption,
    split: Annotated[
        str,
        typer.Option(
            "--split",
            metavar="TRAIN,VAL,TEST",
            help="Fractions adding up to 1.0, e.g. 0.8,0.1,0.1.",
        ),
    ],
    seed: Annotated[
        int | None,
        typer.Option("--seed", help="Fixes the fold assignment (default 0)."),
    ] = None,
    group_by: Annotated[
        SplitGrouping | None,
        typer.Option("--group-by", help="As `release publish --group-by`."),
    ] = None,
    block_size: Annotated[
        int | None,
        typer.Option("--block-size", min=1, help="As `release publish --block-size`."),
    ] = None,
    allow_unreviewed: Annotated[
        bool,
        typer.Option(
            "--allow-unreviewed",
            help="Consent to unreviewed work as `release publish` does, instead of refusing.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Show what a split would cut if the dataset were published now, and store nothing.

    Takes the options of `release publish` and needs no tag. It builds the snapshot a
    publish would freeze, through the same checks, and prints the report
    `release split-report` would give for a release published with these options. No
    release, manifest, job or event is created, so try as many seeds, fractions and block
    sizes as you like, then publish one.

    The result is provisional: promoting a batch, editing a label or publishing a schema
    version before the publish can change it. It is refused for whatever `release publish`
    would refuse about the dataset, with the same codes; a clean preview does not check
    that the tag is free. Warnings are advice and never refuse anything.

    The token on the last line lists the members behind any count, through
    `release split-preview-members`, until the dataset changes.
    """
    recipe = _split_of(split, seed, group_by, block_size)
    if recipe is None:
        raise typer.BadParameter("--split is required")
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        preview = ReleaseService(service).preview_split(
            dataset.id, recipe, allow_unreviewed=allow_unreviewed
        )
    if json_out:
        document(wire.split_preview(preview))
        return
    note(
        f"Preview, not a release: {preview.asset_count} asset(s), "
        f"{preview.annotation_count} annotation(s), schema version {preview.schema_version}. "
        f"Nothing was stored."
    )
    if preview.unreviewed_asset_count:
        note(
            f"Consented to unreviewed work on {preview.unreviewed_asset_count} asset(s); "
            f"publishing would record it."
        )
    _print_split_report(preview.report)
    typer.echo("")
    typer.echo(f"evidence revision: {preview.evidence_revision}")
    typer.echo(f"token: {preview.token or f'- ({preview.token_reason})'}")


@release_app.command("split-preview-members")
def release_split_preview_members(
    token: Annotated[str, typer.Argument(help="The token `release split-preview` gave.")],
    project: ProjectOption,
    unit: Annotated[
        SplitPreviewUnit, typer.Option("--unit", help="What to list.")
    ] = PreviewUnit.ASSET,
    fold: Annotated[SplitFold | None, typer.Option("--fold", help="Keep one fold.")] = None,
    label_class: Annotated[
        str | None,
        typer.Option("--class", help="Keep one class's annotations, or the assets carrying it."),
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", help="How many to return: 1 to 200.")
    ] = ANALYTICS_DEFAULT_LIMIT,
    offset: Annotated[int, typer.Option("--offset", help="How many to skip.")] = 0,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List the assets, occurrences or annotations behind a split preview's counts, by page.

    With --fold and --class, exactly the members of one cell of the balance table. A token
    whose dataset changed since is refused as stale: preview again. Occurrences have no
    class, so --class refuses them. Each page reads the whole dataset again, whatever its
    size, so use --limit 200 on a large one.
    """
    try:
        window = wire_analytics.PreviewMemberWindow(
            limit=limit, offset=offset, label_class=label_class
        )
    except ValidationError as exc:
        raise refused_input(validation_summary(exc)) from exc
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        page = PreviewScopeService(service).split_members(
            dataset.id,
            token,
            unit,
            fold=fold,
            label_class=window.label_class,
            limit=window.limit,
            offset=window.offset,
        )
    if json_out:
        document(wire.split_preview_member_page(page))
        return
    _print_members(page, offset)


def _print_members(page: PreviewMemberPage, offset: int) -> None:
    columns = {
        PreviewUnit.ANNOTATION: ("annotation_id", "asset_id", "label_class"),
        PreviewUnit.OCCURRENCE: ("occurrence_id", "asset_id", "source_id", "position"),
    }.get(page.unit, ("asset_id",))
    rows = [wire.split_preview_member(one) for one in page.items]
    table(
        [*(name.removesuffix("_id").replace("label_", "").upper() for name in columns), "FOLD"],
        [[*(str(dict(row)[name]) for name in columns), row["fold"] or "-"] for row in rows],
    )
    shown = len(rows)
    if not shown:
        note(f"No members at offset {offset}; there are {page.total}.")
    elif offset + shown < page.total:
        note(f"Showing {shown} of {page.total}; --offset {offset + shown} for the next page.")
