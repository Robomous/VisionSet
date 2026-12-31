# usage: from visionset.mcp import releases
"""Release tools: freeze a dataset, check it, and write it out in a format.

A release is the only truly immutable artifact VisionSet makes. Its manifest is a
pure function of content and split recipe — no timestamp, no tag, no id inside
the document — so publishing an unchanged dataset twice under one recipe produces
byte-identical manifests that share one blob.

**Releases are addressed by project and tag**, never by a release id an agent
would have to carry. A tag is unique per dataset and it is what a person picked;
it is also the one comparison in the system that is **case-sensitive**, opposite
to a project name, and that rule is a kernel read rather than something spelled
here.

``list_release_assets`` and ``list_asset_releases`` are the two bounded membership
reads: which assets a release froze, paged and optionally by fold, and which releases
froze one asset. Neither returns annotations or the manifest document.

``get_release`` folds into ``list_releases``: the listing already carries every
published field, so a second tool to fetch one row is a round trip for nothing.

``get_split_report`` is the one split tool for a published release: counts per fold and
warnings, never a list of ids. ``preview_split`` gives the same report for a cut not yet
published, and stores nothing; ``list_split_preview_members`` pages the ids behind one of
its counts.

Two candidates are **not offered as such**. ``get_release_manifest`` returns the whole
frozen document — every asset, every annotation — which for a real dataset is a token
bill an agent cannot afford, since ``verify_release`` answers "is it intact" and
``export_release`` writes the contents where a trainer can read them.
``get_release_assignment`` returns the folds as three unbounded lists of ids. What
an agent can ask instead is ``list_release_assets``: the same membership and folds,
a page at a time.

**Export is synchronous**, a stated limit rather than an oversight: launch-and-
poll needs a row to poll, a row needs a table, and a table needs a migration.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Final
from uuid import UUID

from pydantic import ConfigDict, Field, StrictBool, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.formats import registry
from visionset.jobs import export as export_job
from visionset.jobs.inline import Surface, recorded_export
from visionset.jobs.settings import export_budget
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    ClassSelection,
    ExportTarget,
    PreviewUnit,
    RecipeSpec,
    SplitFold,
    SplitPreviewUnit,
    SplitRecipe,
)
from visionset.kernel.ports import Exporter, resolve_target
from visionset.kernel.services import (
    EXPORT_REPORT_FILENAME,
    IngestService,
    PreprocessingRecipeService,
    ProjectService,
    QualityService,
    ReleaseService,
    replay_report,
)
from visionset.kernel.services.preview_scope_service import PreviewScopeService
from visionset.mcp._errors import Refusal, from_arguments, refused
from visionset.mcp._resolve import ProjectRef, identifier
from visionset.mcp._workspace import opened_workspace
from visionset.preprocessing import registry as preprocessing_registry
from visionset.wire import shapes
from visionset.wire.analytics import PreviewMemberWindow

#: Far above any report a budgeted export writes, and a bound on what one call reads.
_REPORT_MAX_BYTES: Final = 512 * 1024 * 1024

TagRef = Annotated[str, Field(description="The release tag. Compared case-sensitively.")]
"""Module-level for the ``inspect.signature`` reason."""


def publish_release(
    project: ProjectRef,
    tag: TagRef,
    split: Annotated[
        SplitRecipe | None,
        Field(
            description=(
                "How to cut the release for training. Fractions must sum to 1.0. "
                "Omit to publish without one."
            )
        ),
    ] = None,
    allow_unreviewed: Annotated[
        bool,
        Field(
            description=(
                "Consent to snapshot work nobody has reviewed. This is the human's "
                "decision: leave it false and ask them when "
                "the publish is refused with RELEASE_HAS_UNREVIEWED_WORK."
            )
        ),
    ] = False,
    exclude_estimated_depth: Annotated[
        bool,
        Field(
            description=(
                "Leave every estimated depth map out of the release, so it holds only "
                "measured and imported ones. The assets stay; "
                "`excluded_estimated_depth_count` says how many maps were left out."
            )
        ),
    ] = False,
) -> shapes.Release:
    """Freeze the project's dataset as an immutable, tagged release.

    Snapshots whatever is in the dataset right now — every promoted asset and a
    *copy* of its annotations, so later edits do not reach back into a published
    release. The manifest is hashed, and that hash is what `verify_release`
    checks against later.

    `split` is stored, not applied: the folds are computed deterministically from
    content, and `export_release` writes them out. Identical bytes always share a
    fold. `group_by: "group_label"` keeps an import's group label (a nuScenes
    scene) in one fold; `group_by: "sequence"` with `block_size` keeps each block of
    that many consecutive positions of a video or imported sequence in one fold,
    refused (`SEQUENCE_SPLIT_REFUSED`) when no asset sits in a sequence or a
    requested fold would be empty. `get_split_report` says what the cut came to.

    Refuses if the dataset is empty, if the tag is blank, or if the tag is
    already used in this dataset — tags are compared case-sensitively, so `v1.0`
    and `V1.0` are two different releases.

    Refuses (`RELEASE_HAS_UNREVIEWED_WORK`) while an open batch has
    saved work on an asset the dataset holds, or one lost its labels in a batch that then
    skipped it or was deleted. Finish and promote the batch, or settle the emptied asset in
    a correction; `allow_unreviewed=true` only with the human's consent.
    Refuses (`RELEASE_HAS_DELETED_LABELS`), consent or not, if an asset that began an
    open batch labelled has none now. Relabel it, or finish the batch.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        published = ReleaseService(workspace).publish(
            dataset.id,
            tag,
            split=split,
            allow_unreviewed=allow_unreviewed,
            exclude_estimated_depth=exclude_estimated_depth,
        )
    return wire.release(published)


def list_releases(project: ProjectRef) -> shapes.Page[shapes.Release]:
    """List a project's releases, newest last, with everything each one publishes.

    Each row carries its `manifest_hash`, the schema version it froze, its asset
    and annotation counts and its split recipe — so this answers "what has been
    published and what is in it" without a second call per release.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        found = ReleaseService(workspace).list(dataset.id)
    return wire.page([wire.release(r) for r in found])


@with_config(ConfigDict(extra="forbid"))
class ReleaseAsset(TypedDict):
    asset_id: str
    content_hash: str
    modality: str
    width: int | None
    height: int | None
    annotation_count: int
    split: str | None


DEFAULT_RELEASE_PAGE: Final = 100
MAX_RELEASE_PAGE: Final = 1_000


def list_release_assets(
    project: ProjectRef,
    tag: TagRef,
    split: Annotated[
        SplitFold | None,
        Field(description="Only the assets of this fold. Refused when the release has no split."),
    ] = None,
    limit: Annotated[
        int,
        Field(ge=1, le=MAX_RELEASE_PAGE, description="How many assets to return."),
    ] = DEFAULT_RELEASE_PAGE,
    offset: Annotated[int, Field(ge=0, description="How many assets to skip.")] = 0,
) -> shapes.Page[ReleaseAsset]:
    """List the assets a release froze, a page at a time, without its annotations.

    Read from the release's frozen manifest, never from the dataset as it stands
    now, so a later edit cannot change the answer. Each row names the asset, its
    content hash, modality, size, how many annotations it carried and its `split`
    fold (null when the release was published without a recipe). The order is the
    manifest's own, by content hash then id, and is the same on every call.
    `total` counts every asset matched, after `split`, and does not change as you
    page; an offset past the end is an empty page.

    `split` narrows to one fold, computed from the manifest's recipe like
    `get_split_report`; a release published without one is refused
    (`NO_SPLIT_RECIPE`). Defaults to 100 assets a page, at most 1000.
    """
    with opened_workspace() as workspace:
        releases = ReleaseService(workspace)
        release = releases.resolve(project, tag)
        manifest = releases.manifest(release.id)
        folds: dict[UUID, str] = {}
        if split is not None or manifest.split is not None or release.split is not None:
            assignment = releases.assignment(release.id)
            for name in ("train", "val", "test"):
                folds.update({one: name for one in getattr(assignment, name)})
    held = [one for one in manifest.assets if split is None or folds.get(one.asset_id) == split]
    rows: list[ReleaseAsset] = [
        {
            "asset_id": str(one.asset_id),
            "content_hash": one.content_hash,
            "modality": one.modality,
            "width": one.width,
            "height": one.height,
            "annotation_count": len(one.annotations),
            "split": folds.get(one.asset_id),
        }
        for one in held[offset : offset + limit]
    ]
    return {"items": rows, "total": len(held)}


def list_asset_releases(
    project: ProjectRef,
    asset_id: Annotated[str, Field(description="The asset to look up, by id.")],
) -> shapes.Page[shapes.Release]:
    """List the releases that froze this asset, oldest first.

    Answers "which published snapshots contain this asset", which is what decides
    whether removing or relabeling it would reach a release (it never does: a
    release is immutable). Each row is the same as in `list_releases`. An asset no
    release holds is an empty page; an asset that is not this project's is refused
    (`ASSET_NOT_FOUND`).
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        asset = IngestService(workspace).asset(resolved.id, identifier(asset_id, what="asset_id"))
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        service = ReleaseService(workspace)
        tags = service.tags_naming(dataset.id, [asset.id]).get(asset.id, ())
        found = [one for one in service.list(dataset.id) if one.tag in tags]
    return wire.page([wire.release(one) for one in found])


def verify_release(project: ProjectRef, tag: TagRef) -> shapes.ReleaseVerification:
    """Re-read and re-hash everything a release names, and report what is wrong.

    The integrity check: it re-hashes the manifest and then every asset blob the
    manifest lists, so it detects bit rot and missing files that a listing cannot.
    Expect it to take a while on a large release.

    `ok` true means the manifest is intact, every blob is present and hashes
    correctly, and the cached counts on the release row agree with the document.
    `missing` is blobs that are gone, `corrupt` is blobs present whose bytes no
    longer hash to their name, and `cache_mismatches` names a row field that
    disagrees with the manifest — which is a defect in the build that wrote it,
    not damage on disk.

    If the manifest itself fails its own hash, nothing else can be trusted, so
    `manifest_intact` is false and `checked` is 0.
    """
    with opened_workspace() as workspace:
        release = ReleaseService(workspace).resolve(project, tag)
        report = ReleaseService(workspace).verify(release.id)
    return wire.release_verification(report)


def get_split_report(project: ProjectRef, tag: TagRef) -> shapes.SplitReport:
    """Say what a release's split recipe cut: assets, units and class counts per fold.

    Call it after `publish_release` with a `split`, before training. Each of `train`,
    `val` and `test` reports `assets`, `units` (the groups and sets of identical
    bytes the fractions apply to), `groups` (distinct group labels, or sequence blocks,
    zero without grouping), `annotations` per class name and the `requested` and `actual` share
    of assets; they differ when units are unequal in size.

    `warnings` are advice and never block anything. Each has a stable `code` and a
    `message`: `too_few_units`, `empty_fold`, `no_group_labels`, `partial_group_labels`,
    `labels_bridged`, `duplicates_merged`, `class_missing_from_fold`, and under a
    sequence split `no_sequences`, `unsequenced_assets`, `blocks_bridged` and
    `sequence_boundaries`. The set of codes
    is open; tolerate one you do not know.

    `balance.classes` gives each class's labels, distinct assets and prevalence per fold;
    `balance.train`, `val` and `test` give labeled, negative and unreviewed assets (the last in
    no prevalence) and the imbalance ratio with the `absent` classes. A null is unavailable,
    never 0, and has a `reason`.

    Near-duplicates and correlated assets nobody gave a group label cannot be
    detected here, so a clean report is not a guarantee of no leakage;
    `find_split_leakage` lists the pairs across folds that may be one sample. Refuses with
    `NO_SPLIT_RECIPE` when the release was published without a recipe.
    """
    with opened_workspace() as workspace:
        release = ReleaseService(workspace).resolve(project, tag)
        report = ReleaseService(workspace).split_report(release.id)
    return wire.split_report(report)


def preview_split(
    project: ProjectRef,
    split: Annotated[
        SplitRecipe,
        Field(
            description=(
                "The cut to try. Fractions must sum to 1.0; `seed`, `group_by` and "
                "`block_size` as in `publish_release`."
            )
        ),
    ],
    allow_unreviewed: Annotated[
        bool,
        Field(
            description=(
                "Consent to unreviewed work as `publish_release` takes it. This is the "
                "human's decision; leave it false and ask them when refused with "
                "RELEASE_HAS_UNREVIEWED_WORK."
            )
        ),
    ] = False,
) -> shapes.SplitPreview:
    """Say what a split would cut if the dataset were published now, storing nothing.

    Call it before `publish_release` to compare seeds, fractions and block sizes without
    leaving a permanent release behind. `report` is what `get_split_report` would return
    for a release published with the same `split` (see it for the fields and warning
    codes); the rest is the dataset's `asset_count`, `annotation_count` and the
    `schema_version` the preview used. No release, tag, id or hash exists yet.

    The result is provisional: a promoted batch, an edited label or a new schema version
    before the publish can change it. Refuses what `publish_release` refuses about the
    dataset, with the same codes, and does not check that a tag is free. `warnings`
    are advice and never block anything. `token` lists the members behind any count through
    `list_split_preview_members`.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        preview = ReleaseService(workspace).preview_split(
            dataset.id, split, allow_unreviewed=allow_unreviewed
        )
    return wire.split_preview(preview)


def list_split_preview_members(
    project: ProjectRef,
    token: Annotated[str, Field(description="The `token` from `preview_split`.")],
    unit: Annotated[SplitPreviewUnit, Field(description="What to list.")] = PreviewUnit.ASSET,
    fold: Annotated[SplitFold | None, Field(description="Keep one fold.")] = None,
    label_class: Annotated[
        str | None,
        Field(description="Keep one class's annotations, or the assets carrying it."),
    ] = None,
    limit: Annotated[
        int, Field(description="How many to return: 1 to 200.")
    ] = ANALYTICS_DEFAULT_LIMIT,
    offset: Annotated[int, Field(description="How many to skip.")] = 0,
) -> shapes.SplitPreviewMemberPage:
    """List the assets, occurrences or annotations behind a split preview's counts, by page.

    With `fold` and `label_class`, exactly the members of one cell of `balance`; `total` counts
    them all. The ids a unit does not have are null, and occurrences have no class to keep.
    `ANALYTICS_SELECTION_STALE` means the dataset changed: preview again. A token that is
    altered, or not a split preview of this project, is `ANALYTICS_TOKEN_INVALID`. Reads only.
    Each page reads the whole dataset again, so ask for `limit` 200.
    """
    with from_arguments():
        window = PreviewMemberWindow(limit=limit, offset=offset, label_class=label_class)
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        page = PreviewScopeService(workspace).split_members(
            dataset.id,
            token,
            unit,
            fold=fold,
            label_class=window.label_class,
            limit=window.limit,
            offset=window.offset,
        )
    return wire.split_preview_member_page(page)


TargetRef = Annotated[
    str | None,
    Field(
        description=(
            "The model the release will train, resolved to the format that writes for it. "
            "See `list_export_targets`. Give this or `format`, never both."
        )
    ),
]
"""Module-level for the ``inspect.signature`` reason."""

FormatRef = Annotated[
    str | None,
    Field(
        description=(
            "An installed exporter's name. See `list_formats`. Give this or `target`, never both."
        )
    ),
]
"""Module-level for the ``inspect.signature`` reason."""


def _addressed(target: str | None, format: str | None) -> tuple[Exporter, ExportTarget | None]:
    """The plugin one of the two names, and the target when it was a target.

    Through `pick` and `resolve_target` rather than by indexing the registry: a
    `KeyError` is outside the VisionSetError tree, so a mistyped name has to
    arrive as a refusal that names the installed ones.

    Raises:
        ExportFormatNotFound: `format` names nothing installed.
        ExportTargetNotFound: `target` names nothing any installed format declares.
        ExportTargetConflict: two installed formats declare `target`.
    """
    installed = registry.exporters()
    if target is not None:
        return resolve_target(installed, target)
    assert format is not None
    return registry.pick(installed, format), None


RecipeRef = Annotated[
    str | None,
    Field(
        description=(
            "A pre-processing recipe of the project, by name. See "
            "`list_preprocessing_recipes`. Omit to apply no transform."
        )
    ),
]
"""Module-level for the ``inspect.signature`` reason."""

IncludeClasses = Annotated[
    list[str] | None,
    Field(
        description=(
            "Export only these classes, by the names the release froze. "
            "Never with `exclude_classes`."
        )
    ),
]
"""Module-level for the ``inspect.signature`` reason."""

ExcludeClasses = Annotated[
    list[str] | None,
    Field(
        description=(
            "Leave these classes out, by the names the release froze. Their labels are "
            "removed, not lost, so this needs no `allow_lossy`. Never with `include_classes`."
        )
    ),
]
"""Module-level for the ``inspect.signature`` reason."""


def _selection(include: list[str] | None, exclude: list[str] | None) -> ClassSelection | None:
    """The selection asked for, or ``None`` for every class.

    Raises:
        InvalidClassSelection: both lists, or a blank name.
    """
    if not include and not exclude:
        return None
    return ClassSelection.of(include=include or (), exclude=exclude or ())


def check_export(
    project: ProjectRef,
    tag: TagRef,
    target: TargetRef = None,
    format: FormatRef = None,
    recipe: RecipeRef = None,
    include_classes: IncludeClasses = None,
    exclude_classes: ExcludeClasses = None,
) -> shapes.ExportCompatibility | Refusal:
    """Say what a target or a format would drop from a release, without writing anything.

    Call this before `export_release` when the answer matters. It reads the release's
    frozen manifest, so the numbers are exact. Exactly one of `target` and `format`;
    a target narrows its format to the geometries its trainer has a task for.

    Each class gets a `status`: `supported`, `dropped` (absent from the output,
    counted by `excluded_annotations`) or `degraded` (written reduced, e.g. a polygon
    as its bounding box, counted by `degraded_annotations`). `compatible` is the release
    verdict: true means nothing in this release is dropped or reduced. `consent_required`
    is what `export_release` needs `allow_lossy` for: true when `compatible` is false,
    when `uncarried` names a task-relevant facet (not confidence, provenance or groups) that
    a lossy format does not write, or
    when a lossy format does not say what it loses. `refusal` is set, and
    `consent_required` false, when the export would write none of the release's labels,
    `recipe` has a step the target's task cannot serve, or the format cannot write what
    the release holds: `export_release` refuses that whatever `allow_lossy` says.
    `recipe` also checks what the export would refuse for that pre-processing recipe,
    and counts the labels a `fill` or `center_crop` resize would cut down or away.
    `include_classes` or `exclude_classes` narrows the export; `class_selection` then
    reports it, never as loss or consent.

    Details: visionset://export
    """
    if (target is None) == (format is None):
        return refused("give exactly one of target and format")
    with opened_workspace() as workspace:
        selection = _selection(include_classes, exclude_classes)
        release = ReleaseService(workspace).resolve(project, tag)
        plugin, addressed = _addressed(target, format)
        spec = (
            None
            if recipe is None
            else PreprocessingRecipeService(workspace).for_release(release.id, recipe).spec
        )
        report = ReleaseService(workspace, export_budget()).check_export(
            release.id,
            plugin,
            target=addressed,
            recipe=spec,
            drivers=None if spec is None else preprocessing_registry.drivers(),
            class_selection=selection,
        )
    return wire.export_compatibility(report)


def get_quality_report(
    project: ProjectRef,
    tag: Annotated[
        str | None,
        Field(
            description=(
                "A release tag, compared case-sensitively. Omit to judge the dataset's live "
                "trunk, i.e. what `publish_release` would freeze right now."
            )
        ),
    ] = None,
    target: TargetRef = None,
    format: FormatRef = None,
) -> shapes.QualityReport | Refusal:
    """Report what is wrong with a dataset, or with a release for one export target.

    Without `tag` it judges the trunk a publish would freeze (scope `draft`); with a
    `tag`, that frozen release (scope `release`), and with `target` or `format` as
    well, the known export loss too (scope `target`; at most one of the two).

    Each issue has a `severity` (`blocking`, `warning`, `info`), a stable `code`, a
    `remedy`, a `count`, sorted `evidence` ids capped by `limits.evidence_per_issue`
    (`evidence_total` is the true count) and `guard`: the error code that refuses on it
    today, or null for a check only this report makes. `consent` names the flag
    (`allow_unreviewed`, `allow_lossy`) that is the human's call, never yours. It reads
    and never fixes. A release scope re-reads every blob, so expect it to take a while.

    A release report's review state reads current batch records, not only the frozen release.
    It cannot tell whether a label is right, find near-duplicates or label noise, or
    say whether content is safe; a clean report is not evidence of any of those.
    """
    if tag is None and (target is not None or format is not None):
        return refused("a target or format needs a release tag")
    if target is not None and format is not None:
        return refused("give at most one of target and format")
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        quality = QualityService(workspace)
        if tag is None:
            dataset = ProjectService(workspace).get_dataset(resolved.id)
            report = quality.assess_dataset(dataset.id)
        else:
            release = ReleaseService(workspace).resolve(project, tag)
            plugin, addressed = (
                (None, None) if target is None and format is None else _addressed(target, format)
            )
            report = quality.assess_release(release.id, exporter=plugin, target=addressed)
    return wire.quality_report(report)


def assess_recipe(
    project: ProjectRef,
    tag: TagRef,
    spec: Annotated[
        RecipeSpec,
        Field(
            description=(
                "The recipe to assess, saved or not, in the shape `create_preprocessing_recipe` "
                "takes."
            )
        ),
    ],
    target: TargetRef = None,
    format: FormatRef = None,
    include_classes: IncludeClasses = None,
    exclude_classes: ExcludeClasses = None,
) -> shapes.RecipeAssessment | Refusal:
    """Say what a draft pre-processing recipe would do to a release, without saving or writing it.

    Use it while composing a recipe, before `create_preprocessing_recipe` or
    `export_release`. Exactly one of `target` and `format`, as for export.
    `resolution` lists every step's verdict over each class, geometry and modality
    the export would carry: `supported`, `conditional` (it runs and a `fill` or
    `center_crop` resize can cut labels, which needs `allow_lossy`) or `refused`,
    with `reasons`. Then exactly one of: `counts`, the files the export would write
    (base images, augmented variants, each fold's images, labels cut away or
    down), or `refusal`, the `code` and `message` `export_release` with
    `allow_lossy=true` would refuse the same recipe with. For a spec with a
    `balance`, `balance` gives each class's train labels `before` and `after`
    the planned variants, refused or not. A recipe problem is
    never an error here; whether the export needs `allow_lossy` is `check_export`'s
    answer. `include_classes` and `exclude_classes` assess the export of only those
    classes, as `export_release` takes them.

    Details: visionset://export
    """
    if (target is None) == (format is None):
        return refused("give exactly one of target and format")
    with opened_workspace() as workspace:
        selection = _selection(include_classes, exclude_classes)
        release = ReleaseService(workspace).resolve(project, tag)
        plugin, addressed = _addressed(target, format)
        assessment = ReleaseService(workspace, export_budget()).assess_recipe(
            release.id,
            plugin,
            spec,
            target=addressed,
            drivers=preprocessing_registry.drivers(),
            class_selection=selection,
        )
    return wire.recipe_assessment(assessment)


def replay_export_report(
    report: Annotated[
        str,
        Field(
            description=(
                "An absolute path to an export's `visionset-export-report.json`, or to the "
                "directory `export_release` wrote it into."
            )
        ),
    ],
) -> shapes.ExportReplay | Refusal:
    """Check that an export's augmented variants are reproducible here, from its report alone.

    Re-derives every plan the report recorded from the report's own recipe and compares
    it, then compares the codec and drivers that wrote the export with the installed
    ones. `outcome` is `match` (every variant draws here as recorded, under the same
    codec and drivers), `environment_differs` (same draws, but the listed codec or driver
    differs, so the bytes may), `mismatch` (a plan, the recipe hash or the plan list
    disagrees; see the lists) or `unrecorded` (a report older than plans, or no recipe).
    Plans only: to compare bytes, export again and compare the report's `mapping`. A
    report from a newer VisionSet refuses with `EXPORT_REPORT_VERSION_UNSUPPORTED`, a
    file that is not a report with `EXPORT_REPORT_UNREADABLE`. Opens no workspace.

    Details: visionset://export
    """
    path = Path(report)
    if not path.is_absolute():
        return refused(f"report must be an absolute path, not {report!r}")
    if path.is_dir():
        path = path / EXPORT_REPORT_FILENAME
    if not path.is_file():
        return refused(f"{path} is not a file; give an export report or its directory")
    try:
        if path.stat().st_size > _REPORT_MAX_BYTES:
            return refused(f"{path} is larger than any export report this tool reads")
        raw = path.read_bytes()
    except OSError as exc:
        return refused(f"cannot read {path}: {exc.strerror or type(exc).__name__}")
    return wire.export_replay(replay_report(raw, preprocessing_registry.drivers()))


def export_release(
    project: ProjectRef,
    tag: TagRef,
    dest: Annotated[
        str,
        Field(description="An absolute directory path on this machine to write into."),
    ],
    target: TargetRef = None,
    format: FormatRef = None,
    allow_lossy: Annotated[
        StrictBool,
        Field(
            description=(
                "Must be true to export in a format that cannot carry everything "
                "this release holds."
            )
        ),
    ] = False,
    allow_non_empty: Annotated[
        StrictBool,
        Field(
            description=(
                "Must be true to write into a directory that already holds files; "
                "they are kept and counted with this export's."
            )
        ),
    ] = False,
    recipe: RecipeRef = None,
    include_classes: IncludeClasses = None,
    exclude_classes: ExcludeClasses = None,
) -> shapes.ExportResult | Refusal:
    """Write a release to a local directory, for a target or in one of the installed formats.

    Blocks until the export finishes and returns what landed; the bytes stay on disk.
    Exactly one of `target` (the model the release will train; `list_export_targets`)
    and `format`. `dest` must be an absolute path outside the workspace, missing or an
    empty directory, else `EXPORT_DESTINATION_REFUSED`; a non-empty one is refused
    with `EXPORT_DESTINATION_NOT_EMPTY` unless `allow_non_empty=true`.

    Every image is checked against its content hash first; a missing or altered one
    refuses with `EXPORT_SOURCE_UNREADABLE` (`verify_release` says which). A format
    that cannot carry everything the release holds refuses until `allow_lossy=true`;
    call `check_export` for the numbers. One that would write none of the release's labels
    refuses with `EXPORT_SOURCE_UNREADABLE` whatever `allow_lossy` says. `recipe` applies a
    pre-processing recipe (`list_preprocessing_recipes`) and writes augmented variants for the
    train fold; an export that writes scans (`kitti`) refuses any recipe with
    `EXPORT_SOURCE_UNREADABLE`, and one that would write more files or an estimated size
    than the export budget allows refuses with `EXPORT_BUDGET_EXCEEDED`. `include_classes`
    or `exclude_classes` writes only some classes; not a loss. A report
    is written to `dest` as `visionset-export-report.json`.

    Details: visionset://export
    """
    if (target is None) == (format is None):
        return refused("give exactly one of target and format")

    with opened_workspace() as workspace:
        selection = _selection(include_classes, exclude_classes)
        release = ReleaseService(workspace).resolve(project, tag)
        plugin, addressed = _addressed(target, format)
        spec = (
            None
            if recipe is None
            else PreprocessingRecipeService(workspace).for_release(release.id, recipe).spec
        )
        payload = export_job.payload_for(
            release.id,
            plugin.format_name,
            target=None if addressed is None else addressed.name,
            allow_lossy=allow_lossy,
            recipe=None if spec is None else (recipe, spec),
            class_selection=selection,
        )
        with recorded_export(Surface.MCP, workspace, payload) as run:
            result = ReleaseService(workspace, export_budget()).export(
                release.id,
                plugin,
                Path(dest),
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
    return wire.export_result(result)
