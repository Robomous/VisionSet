# usage: from visionset.kernel.services import ReleaseService
"""Releases: freezing a moment of the trunk, and proving it is still that moment.

``DatasetService`` keeps a project's curated trunk honest while it changes. This
service takes it out of time. A published Release is the answer to "which bytes
and which labels did we train on?", and there is no operation here that edits
one — the fix for a wrong release is another release.

Four things shape this module:

- **The manifest goes in the blob store, and the row keeps its hash.** The
  document is the artifact: canonical JSON, content-addressed, verifiable by
  anyone who can read the bytes. Keeping a copy in the row as well would be a
  second thing to trust and a megabyte to load per row when listing. What the row
  does keep — the schema version and the two counts — is a read cache, and
  :meth:`verify` cross-checks it against the document rather than believing it.
- **Publishing is a read of everything and a write of one row.** The whole
  refusal set is checked first, in one order, so a caller who gets an error gets
  the *first* thing wrong rather than whichever check happened to run.
- **Verification re-reads and re-hashes.** ``BlobStore.exists`` answers whether a
  path *named by* a hash is there, which proves nothing about what is in it. A
  content-addressed store does not self-verify; that is what this method is for.
- **Nothing that is not a ``VisionSetError`` escapes.** A manifest blob that is
  gone, a document that will not parse, a document that parses into something
  that is not a manifest: all of those are a release pointing at something the
  workspace should have kept, which is ``WorkspaceCorrupt`` — the same reading a
  broken parent link gets.

There is deliberately no ``delete``. A release is the immutable artifact, and the
only thing that removes one is deleting its project, whose cascade takes it. Even
then the manifest blob survives: blobs are never deleted.

There is also no ``confirm=``. That guard is for destroying data, and publishing
destroys nothing — so this is not a third exemption from ``ConfirmationRequired``
and that docstring stays as it is.

Composition follows the rule in ``docs/content/workspaces.md``: this service takes an
open :class:`WorkspaceService` and nothing else, and never names an adapter.
"""

from __future__ import annotations

import inspect
import json
import logging
import os
import shutil
import tempfile
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import BinaryIO, Final, NamedTuple, cast
from uuid import UUID

from PIL import __version__ as PILLOW_VERSION

from visionset import __version__
from visionset.kernel.adapters.directory_reservation import (
    DirectoryInUse,
    DirectoryReservation,
    reserve,
)
from visionset.kernel.adapters.storage_faults import storage_faults, translate
from visionset.kernel.domain import (
    CROPPING_STRATEGIES,
    DEFAULT_EXPORT_BUDGET,
    IMPLEMENTED_GEOMETRIES,
    INFORMATIONAL_FACETS,
    SHOWCASE_SEED,
    SPLIT_MANIFEST_VERSION,
    THREE_D,
    Annotation,
    AnnotationSchema,
    Asset,
    AssetDepth,
    AugmentationResolution,
    AugmentLoss,
    AugmentOp,
    AugmentStep,
    ClassCompatibility,
    ClassCount,
    ClassExportStatus,
    ClassSelection,
    ClassSelectionAccounting,
    Dataset,
    DepthExclusion,
    DepthOrigin,
    DepthRaster,
    DepthWriting,
    EmptiedAsset,
    ExportBudget,
    ExportCompatibility,
    ExportDriver,
    ExportEnvironment,
    ExportFacet,
    ExportFileMapping,
    ExportPlan,
    ExportPreprocessing,
    ExportReport,
    ExportResult,
    ExportSource,
    ExportStepOutcome,
    ExportStepSkip,
    ExportTarget,
    GeometryType,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    ManifestClipFrame,
    ManifestDepth,
    ManifestObservation,
    ManifestTrack,
    ModalityCompatibility,
    OpenBatchWork,
    ReasonCode,
    RecipeAssessment,
    RecipeCounts,
    RecipeDepth,
    RecipeRefusal,
    RecipeSpec,
    Release,
    ReleasePublished,
    ReleaseVerification,
    ReplayResult,
    ResizeStep,
    ResizeStrategy,
    SemanticEffect,
    Source,
    SplitAssignment,
    SplitGrouping,
    SplitPreview,
    SplitRecipe,
    SplitReport,
    SplitScopeRequest,
    StepSkipReason,
    Track,
    TransformedView,
    UnreviewedBatch,
    UnreviewedConsent,
    VariantPlan,
    apply_class_selection,
    assign_split,
    augment_operation,
    canonical_bytes,
    carried_by,
    depth_carried,
    depth_dropped_by,
    depth_resampled_by,
    encode_depth,
    geometry_needs_calibration,
    geometry_needs_scan_frame,
    held_facets,
    holds_text,
    incompatible,
    manifest_version_for,
    manifest_within,
    normalize_release_tag,
    object_snapshot,
    plan_balance,
    plan_order,
    plugin_manifest,
    read_depth,
    read_export_report,
    recipe_hash,
    replay_export_report,
    require_calibration,
    require_scan_frame,
    resolve_augmentation,
    sample_plan,
    sequence_split_refusal,
    sha256_hex,
    sha256_hex_of_stream,
    single_tag,
    source_of_content_hash,
    split_report,
    transform_manifest,
    validate_schema_annotation,
    variant_content_hash,
    variant_counts,
    variant_seed,
)
from visionset.kernel.domain.layout import EXPORTS_DIRNAME
from visionset.kernel.error_codes import error_code
from visionset.kernel.errors import (
    AugmentationDonorsInsufficient,
    AugmentationIncompatible,
    AugmentationRequiresSplit,
    AugmentationTracksUnsupported,
    CalibrationMissing,
    CalibrationResolutionMismatch,
    ConstraintViolated,
    EmptyRelease,
    ExportBudgetExceeded,
    ExportDestinationNotEmpty,
    ExportDestinationRefused,
    ExportSourceUnreadable,
    InvalidAnnotation,
    InvalidClassSelection,
    LossyExportNotConsented,
    NoSplitRecipe,
    PreprocessingDriverNotFound,
    PreprocessingStepUnsupportedGeometry,
    ReleaseContentWouldViolateSchema,
    ReleaseHasDeletedLabels,
    ReleaseHasUnreviewedWork,
    ReleaseNotFound,
    ReleaseTagTaken,
    SequenceSplitRefused,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import (
    BlobStore,
    ContentReader,
    Exporter,
    PreprocessingDriver,
    UnitOfWork,
    accepts_donors,
    accepts_draw,
    depth_writing_of,
    driver_for,
    driver_name,
    driver_version,
    supported_modalities_of,
)
from visionset.kernel.services._label_blocks import labels_of
from visionset.kernel.services._preview_evidence import (
    minted,
    placed_occurrences,
    split_revision,
)
from visionset.kernel.services._release_manifest import (
    manifest_subject,
    parse_manifest,
    read_blob,
    read_manifest,
)
from visionset.kernel.services._sequences import clip_frames_of, manifest_sources_of
from visionset.kernel.services.assessment_cache import AssessmentCache, DryRun
from visionset.kernel.services.dataset_service import DatasetService, assets_of
from visionset.kernel.services.project_service import ProjectService
from visionset.kernel.services.schema_service import SchemaService
from visionset.kernel.services.workspace_service import WorkspaceService

#: How SQLite words the tag index's refusal. Matched rather than parsed, and
#: matched exactly, so that a different constraint failing is never mistaken for
#: this one — the ``ProjectService`` precedent.
_TAG_INDEX_MESSAGE = "release.dataset_id, release.tag"


class ReleaseService:
    """Publish immutable snapshots of a dataset, and check they are still intact."""

    def __init__(
        self, workspace: WorkspaceService, export_budget: ExportBudget = DEFAULT_EXPORT_BUDGET
    ) -> None:
        self._workspace = workspace
        self._export_budget = export_budget
        self._datasets = DatasetService(workspace)
        self._projects = ProjectService(workspace)
        self._schemas = SchemaService(workspace)

    # --- publishing --------------------------------------------------------

    def publish(
        self,
        dataset_id: UUID,
        tag: str,
        *,
        split: SplitRecipe | None = None,
        allow_unreviewed: bool = False,
        exclude_estimated_depth: bool = False,
    ) -> Release:
        """Freeze the dataset as it stands right now, under ``tag``.

        What gets frozen: every asset currently in the trunk, named by content
        hash; every annotation on those assets, **copied** rather than referenced;
        and the project's active schema version with its classes. Curating the
        trunk afterwards, editing a label, or creating a new schema version
        changes none of it.

        What does not get frozen into the document: the time, the tag and the
        release id. Those live on the row, which is what makes publishing twice
        from an unchanged dataset under one recipe produce byte-identical manifests —
        and makes the two share one blob, since a content-addressed store deduplicates. The
        acceptance criterion is a consequence of the design rather than a thing
        this method arranges.

        ``split`` is stored, not applied. :meth:`assignment` turns it into folds
        on demand, from this snapshot's frozen asset set. It is written into the
        manifest as well as onto the row, so ``verify`` can tell when the row's
        recipe has been changed; a release without one keeps the bytes it would
        always have had.

        :class:`ReleasePublished` is announced once the row has committed, and
        carries ``manifest_hash`` so a subscriber can read the whole snapshot
        without being handed it. There is no dataset change-log entry: publishing
        mutates nothing in the trunk, so "a release happened" is an event.

        The manifest blob is written before the row commits, so a lost tag race
        leaves the document behind with no release naming it. That is benign and
        not worth a compensating delete: the blob is content-addressed, so the
        winner's identical manifest lands on the very same one — and blobs are
        never deleted anyway.

        Args:
            dataset_id: the dataset to snapshot.
            tag: the release's name within that dataset. Normalized like every
                other name, and case-sensitive: a tag is an identifier, not a
                label somebody reads.
            split: how to cut the release for training, if at all.
            allow_unreviewed: consent to snapshot work an open batch has saved
                but nobody has reviewed, and members emptied in a batch that never
                settled them as empty. When it lifts the guard, the manifest
                records it as ``unreviewed_consent``, naming every member asset the
                refusal would have counted, and is written as version 14; when no
                consent was needed, the manifest is what it would be without it.
            exclude_estimated_depth: leave every estimated depth map out of the
                release, so it holds only measured and imported ones. The assets
                stay; their maps do not. When it removes a map, the manifest names
                those assets as ``excluded_estimated_depth`` and the release counts
                them in ``excluded_estimated_depth_count``; when the dataset holds
                no estimate, the manifest is what it would be without it.

        Returns:
            The published release.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            SchemaNotFound: the project has no schema to pin.
            EmptyRelease: the dataset has nothing in it.
            InvalidName: the tag is blank.
            ReleaseTagTaken: this dataset already has a release under that tag.
            ReleaseHasUnreviewedWork: an open batch (any batch of the dataset's
                project that is not ``completed``) has a job holding a current
                member of the dataset with a recorded move (``touched_at``): a
                person edited, confirmed, skipped, deleted or changed a track there,
                or a model's proposal was saved. Untouched, draft and approved
                batches never block; finishing the batch lifts the guard even when a
                proposal was skipped first. A member with no label that lost its
                labels in a batch which then skipped it, or was deleted, blocks too
                until a later batch settles it. Refused before anything is written;
                ``allow_unreviewed`` consents.
            ReleaseHasDeletedLabels: such a job holds a member that carried at
                least one annotation when the job was cut over it and carries none
                now, so the release would ship it as a reviewed negative. Checked
                first, and ``allow_unreviewed`` does not lift it; completing the
                batch does, and confirms the deletion of an asset left annotated.
            UnserializableManifest: an annotation carries a NaN or infinite
                coordinate, which canonical JSON cannot express.
            SequenceSplitRefused: ``split`` groups by sequence and no asset sits
                in a sequence, or the blocks leave a fold with a positive
                fraction empty.
            CalibrationMissing: an asset carrying a 3D label has no calibration,
                neither its own nor its source's.
            CalibrationResolutionMismatch: an asset carrying a 3D label has a
                calibration measured at another size.
            WorkspaceCorrupt: the trunk holds an asset that is not stored.
        """
        cleaned = normalize_release_tag(tag)
        try:
            with self._workspace.unit_of_work() as uow:
                uow.hold_writes()
                dataset = self._datasets.require_dataset(uow, dataset_id)
                self._require_tag_free(uow, dataset, cleaned)
                manifest, consent = prepared_manifest(
                    uow,
                    self._schemas,
                    dataset,
                    split,
                    allow_unreviewed=allow_unreviewed,
                    exclude_estimated_depth=exclude_estimated_depth,
                )
                excluded = manifest.excluded_estimated_depth
                project_id = dataset.project_id
                published = uow.releases.add(
                    Release(
                        dataset_id=dataset.id,
                        tag=cleaned,
                        manifest_hash=self._store_manifest(manifest),
                        schema_version=manifest.schema_version,
                        asset_count=len(manifest.assets),
                        annotation_count=manifest.annotation_count,
                        split=split,
                        unreviewed_asset_count=0 if consent is None else len(consent.asset_ids),
                        excluded_estimated_depth_count=(
                            0 if excluded is None else len(excluded.asset_ids)
                        ),
                        # Stamped here rather than defaulted in the domain: which
                        # build published a release is a packaging fact, and the
                        # domain has no business knowing about packaging. Same
                        # division as ``AnnotationService`` stamping the pin.
                        visionset_version=__version__,
                    )
                )
        except ConstraintViolated as exc:
            raise self._as_tag_collision(exc, cleaned) from exc

        # After the ``except``, not merely after the ``with``: a lost tag race
        # surfaces at commit time, so announcing any earlier would announce a
        # release that does not exist.
        self._workspace.event_bus.publish(
            ReleasePublished(
                release_id=published.id,
                dataset_id=published.dataset_id,
                project_id=project_id,
                tag=published.tag,
                manifest_hash=published.manifest_hash,
                schema_version=published.schema_version,
                asset_count=published.asset_count,
                annotation_count=published.annotation_count,
            )
        )
        return published

    def preview_split(
        self,
        dataset_id: UUID,
        split: SplitRecipe,
        *,
        allow_unreviewed: bool = False,
    ) -> SplitPreview:
        """What ``split`` would cut if the dataset were published right now, storing nothing.

        Builds the manifest :meth:`publish` would freeze through the same
        preparation and the same preflight, then reports the cut with the same
        function :meth:`split_report` uses, so for an unchanged dataset the preview
        and the report of a release published under ``split`` agree. The manifest
        is dropped: no release row, blob, event, job or change-log entry is made,
        and the tag is not needed.

        The answer is provisional. It describes the dataset at the moment of the
        read; promoting a batch, editing a label or publishing a schema version
        before the real publish can change it. A published release never moves.
        ``token`` pages the members behind each count through
        :meth:`~visionset.kernel.services.preview_scope_service.PreviewScopeService.split_members`,
        which is experimental, and is refused once any of that happened.

        Refuses what :meth:`publish` refuses about the dataset, for the same
        reasons, and ``allow_unreviewed`` consents exactly as it does: a clean
        preview is a clean preflight, apart from a tag that is already taken.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            SchemaNotFound: the project has no schema to pin.
            EmptyRelease: the dataset has nothing in it.
            ReleaseHasUnreviewedWork: ``allow_unreviewed`` consents.
            ReleaseHasDeletedLabels: ``allow_unreviewed`` does not lift it.
            ReleaseContentWouldViolateSchema: the active schema no longer describes a label.
            SequenceSplitRefused: the recipe's blocks cannot fill its folds.
            CalibrationMissing: an asset with a 3D label has none.
            CalibrationResolutionMismatch: one was measured at another size than its asset.
            UnserializableManifest: a label holds a coordinate canonical JSON cannot express.
            WorkspaceCorrupt: the stored evidence is unreadable.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            dataset = self._datasets.require_dataset(uow, dataset_id)
            manifest, consent = prepared_manifest(
                uow, self._schemas, dataset, split, allow_unreviewed=allow_unreviewed
            )
            placed = placed_occurrences(
                uow, dataset.project_id, {asset.asset_id for asset in manifest.assets}
            )
        request = SplitScopeRequest(
            dataset_id=dataset.id, recipe=split, allow_unreviewed=allow_unreviewed
        )
        revision = split_revision(request, manifest, placed)
        token, token_reason = minted(revision, request)
        return SplitPreview(
            dataset_id=dataset.id,
            project_id=dataset.project_id,
            schema_version=manifest.schema_version,
            asset_count=len(manifest.assets),
            annotation_count=manifest.annotation_count,
            unreviewed_asset_count=0 if consent is None else len(consent.asset_ids),
            report=_report_of(split, manifest),
            evidence_revision=revision,
            token=token,
            token_reason=token_reason,
        )

    # --- reading -----------------------------------------------------------

    def get(self, release_id: UUID) -> Release:
        """The release with that id.

        Raises:
            ReleaseNotFound: no such release in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            return self._require_release(uow, release_id)

    def resolve(self, project_reference: str, tag: str) -> Release:
        """The release under ``tag`` in the dataset of the project a reference names.

        Two lookups, because a tag is unique per dataset and a dataset is reached
        through its project; the project read is what makes an unknown project
        say so instead of reporting a good tag as missing.

        Raises:
            InvalidName: the reference or the tag is blank once stripped.
            ProjectNotFound: no project in this workspace matches.
            ReleaseNotFound: that project's dataset has no release under that tag.
        """
        project = self._projects.resolve(project_reference)
        return self.get_by_tag(self._projects.get_dataset(project.id).id, tag)

    def get_by_tag(self, dataset_id: UUID, tag: str) -> Release:
        """The release published under that tag in that dataset.

        **Case-sensitive**, matching ``publish``: a tag is an identifier, not a
        label somebody reads, and ``uq_release_dataset_tag`` compares it exactly.
        That is the whole reason this lives here rather than in a surface — it is
        the *opposite* rule to ``ProjectService.get_by_name``'s, and a caller
        re-deriving either from prose would eventually get one of them wrong.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            InvalidName: the tag is blank once stripped.
            ReleaseNotFound: that dataset has no release under that tag.
        """
        cleaned = normalize_release_tag(tag, lookup=True)
        with self._workspace.unit_of_work() as uow:
            dataset = self._datasets.require_dataset(uow, dataset_id)
            for release in uow.releases.list(dataset.id):
                if release.tag == cleaned:
                    return release
        raise ReleaseNotFound(f"dataset {dataset.name!r} has no release tagged {cleaned!r}")

    def manifest(self, release_id: UUID) -> Manifest:
        """The frozen document this release names, read back out of the blob store.

        Raises:
            ReleaseNotFound: no such release in this workspace.
            WorkspaceCorrupt: the manifest blob is gone, or is not a manifest.
        """
        return self._read_manifest(self.get(release_id))

    def verify(self, release_id: UUID) -> ReleaseVerification:
        """Re-read every blob this release names and check it is still itself.

        The manifest is settled first, by hashing the bytes that came back and
        comparing them to the hash the release stores. If they disagree, the walk
        stops there and the report says so: a document that has been altered is
        not an inventory worth trusting, and reporting assets "missing" on the
        strength of a tampered list would be worse than saying nothing.

        Otherwise every asset, and every depth map an asset carries, is checked
        the same way — read the blob, hash what was read, compare to the name it
        was stored under. ``exists`` is used only
        to tell a *missing* blob from a *corrupt* one, never as evidence of
        anything: a content-addressed store does not verify itself, because
        nothing stops a file being rewritten under a name that no longer
        describes it. That is exactly the fault this method is here to find.

        The row's cached ``schema_version`` and counts are checked against the
        document too, and so is its split recipe, but only for a release published
        with one under a build that writes it into the manifest (version 13). A
        release published without a recipe has an older manifest that cannot vouch
        for the row, so a recipe added to its row afterwards is not detected and
        is believed by ``assignment`` and exports. Anything reported there is a
        bug in this build rather than damage to the workspace, which is why those
        read as sentences.

        Raises:
            ReleaseNotFound: no such release in this workspace.
            WorkspaceCorrupt: the manifest blob is gone entirely.
        """
        release = self.get(release_id)
        blobs = self._workspace.blob_store
        stored = read_blob(blobs, release.manifest_hash, manifest_subject(release))
        if sha256_hex(stored) != release.manifest_hash:
            return ReleaseVerification(
                release_id=release.id,
                manifest_hash=release.manifest_hash,
                manifest_intact=False,
            )

        manifest = parse_manifest(stored, manifest_subject(release))
        named = [(asset.content_hash, _asset_subject(asset)) for asset in manifest.assets]
        named += [
            (asset.depth.content_hash, f"the depth map of {_asset_subject(asset)}")
            for asset in manifest.assets
            if asset.depth is not None
        ]
        missing: list[str] = []
        corrupt: list[str] = []
        for content_hash, subject in named:
            if not blobs.exists(content_hash):
                missing.append(content_hash)
                continue
            if sha256_hex(read_blob(blobs, content_hash, subject)) != content_hash:
                corrupt.append(content_hash)
        return ReleaseVerification(
            release_id=release.id,
            manifest_hash=release.manifest_hash,
            manifest_intact=True,
            checked=len(named),
            missing=tuple(missing),
            corrupt=tuple(corrupt),
            cache_mismatches=_cache_mismatches(release, manifest),
        )

    def assignment(self, release_id: UUID) -> SplitAssignment:
        """Materialize this release's split recipe over its frozen asset set.

        Computed from the manifest, never from the dataset as it stands today.
        Reading live membership here would let a curator change a published
        release's folds by editing the trunk afterwards — the one thing a release
        exists to make impossible. The recipe is the manifest's own when the
        manifest carries one, for the same reason: a row edited after publication
        must not move a fold. Only a manifest older than the recipe's entry into
        it falls back to the row.

        Deterministic, so calling this twice, or on two releases of the same
        assets under the same seed, gives the same answer. Nothing is stored:
        there is no state here to fall out of step with the recipe.

        Raises:
            ReleaseNotFound: no such release in this workspace.
            NoSplitRecipe: the release was published without one.
            WorkspaceCorrupt: the manifest blob is gone, or is not a manifest.
        """
        release = self.get(release_id)
        manifest = self._read_manifest(release)
        return assign_split(_recipe_of(release, manifest), manifest.assets, manifest.sources)

    def split_report(self, release_id: UUID) -> SplitReport:
        """Say what this release's recipe cut: assets, units and class counts per fold.

        Over the same manifest, recipe and units as :meth:`assignment`, so the two
        agree by construction. The warnings it raises are advice and never refuse
        anything; see :class:`~visionset.kernel.domain.SplitReport`.

        Raises:
            ReleaseNotFound: no such release in this workspace.
            NoSplitRecipe: the release was published without one.
            WorkspaceCorrupt: the manifest blob is gone, or is not a manifest.
        """
        release = self.get(release_id)
        manifest = self._read_manifest(release)
        return _report_of(_recipe_of(release, manifest), manifest)

    # --- handing the snapshot to a format plugin ---------------------------

    def check_export(
        self,
        release_id: UUID,
        exporter: Exporter,
        *,
        target: ExportTarget | None = None,
        recipe: RecipeSpec | None = None,
        drivers: Mapping[str, PreprocessingDriver] | None = None,
        class_selection: ClassSelection | None = None,
    ) -> ExportCompatibility:
        """What this format would drop from this release, before anything is written.

        ``target`` narrows the question to one trainer: a geometry the format
        writes but the target has no task for is reported dropped, and the
        report names the target it answers for. Without one the format alone
        is judged.

        An export that would write none of the release's labels, or a recipe
        whose step the target's task cannot serve, or files the format cannot
        write (its optional ``refusal_in``), is answered with the report
        :meth:`export` refuses by, whatever the consent: ``refusal`` carries
        that refusal's sentence and ``consent_required`` is false. The other
        refusals of a recipe are raised.

        ``recipe`` is checked here too, as :meth:`export` will check it: the
        geometry transform runs over what the export would hand the plugin, so
        a step that cannot move a label this release carries, or augmentation
        against a release with no split, refuses now rather than in a worker.
        A resize that crops — ``fill`` or ``center_crop`` — is the one step
        that loses labels, and its losses are in the report beside the
        format's: a label cut away is dropped, a label cut down is degraded,
        and either asks for consent the way a format's loss does. Whether
        each step can serve what the export carries is
        :meth:`recipe_compatibility`'s resolution, the one :meth:`export`
        refuses by; ``drivers``, when given, adds whether one is installed for
        every step.

        Computed from the **frozen manifest**, never from live membership: an
        export describes a release, and a release is a snapshot. Two runs against
        one release therefore agree forever, which is what lets one document be
        shown in a consent dialog, attached to a refusal and written into the
        output — three chances for them to disagree if it were derived from
        anything that moves.

        Every class the manifest declares appears, including ones nobody used.
        That is the report's most useful property and the least obvious: a class
        with **zero annotations excludes nothing**, however unsupported its
        geometry, so a schema declaring `mask` does not make every export of it
        lossy. The row is still there, with its zero, because "this format cannot
        write masks and you have none" is the answer somebody is looking for.

        `excluded_annotations` is the count somebody weighs; `excluded_assets` is
        how *wide* the loss is — the number of assets that would arrive carrying
        at least one label fewer than the release holds. An asset losing one box
        of forty and an asset losing its only one both count once, which is why
        the two numbers are published together rather than one being derived.

        ``class_selection`` narrows the export to some of the release's frozen
        classes before anything else is judged; see :meth:`export`. What it
        removed is the report's ``class_selection``, never a loss.

        Raises:
            ReleaseNotFound: no such release in this workspace.
            InvalidClassSelection: ``class_selection`` cannot be applied to
                this release's frozen classes.
            AugmentationRequiresSplit: the recipe augments and the release was
                published without a split recipe.
            AugmentationDonorsInsufficient: a recipe step composes train images
                and the train fold holds fewer than three beside an augmented one.
            AugmentationTracksUnsupported: a recipe step composes train images
                and the train fold holds frames of a sequence.
            PreprocessingStepUnsupportedGeometry: a recipe step cannot
                transform a geometry the export would carry.
            PreprocessingDriverNotFound: ``drivers`` was given and none of
                them applies a step the recipe holds.
            ExportSourceUnreadable: a recipe step needs a source size the
                manifest never recorded, or a recipe was given for an export
                that writes scans.
            ExportBudgetExceeded: the recipe would make the export write more
                files, or an estimated size, than the budget allows.
            WorkspaceCorrupt: the manifest blob is gone, or is not a manifest.
        """
        release = self.get(release_id)
        manifest, chosen = _selected(self._read_manifest(release), class_selection, recipe)
        refused = _writing_no_label(release, manifest, exporter, target, chosen)
        if refused is not None:
            return refused
        compatibility = _judged(release, manifest, exporter, target, chosen)
        cache = self._workspace.recipe_assessments
        if recipe is None:
            return _refused_if(
                compatibility,
                _unwritable(release, manifest, exporter, target, chosen, cache=cache),
            )
        try:
            view = _transformed(
                manifest,
                exporter,
                target,
                recipe,
                _split_of(release, manifest),
                drivers,
                self._budgeted(),
            )
        except AugmentationIncompatible as incompatible:
            return _refused_if(compatibility, str(incompatible))
        return _refused_if(
            _judged(
                release,
                manifest,
                exporter,
                target,
                chosen,
                cropping=_cropping_of(recipe, view),
                recipe=recipe,
                view=view,
            ),
            _unwritable(
                release, manifest, exporter, target, chosen, recipe=recipe, view=view, cache=cache
            ),
        )

    def recipe_compatibility(
        self,
        release_id: UUID,
        exporter: Exporter,
        recipe: RecipeSpec,
        *,
        target: ExportTarget | None = None,
        drivers: Mapping[str, PreprocessingDriver] | None = None,
        class_selection: ClassSelection | None = None,
    ) -> AugmentationResolution:
        """Whether each step of ``recipe`` can serve each label this export would carry.

        The resolution :meth:`check_export` and :meth:`export` refuse by,
        computed the same way: over the frozen manifest narrowed to what the
        format and ``target`` carry, the release's own folds, the task set of
        ``target`` (none without one), and the step kinds ``drivers`` apply
        (unjudged without them). It refuses nothing itself; a ``conditional``
        entry is a loss the compatibility report counts and consent covers.

        Raises:
            ReleaseNotFound: no such release in this workspace.
            InvalidClassSelection: ``class_selection`` cannot be applied to
                this release's frozen classes.
            WorkspaceCorrupt: the manifest blob is gone, or is not a manifest.
        """
        release = self.get(release_id)
        manifest, _ = _selected(self._read_manifest(release), class_selection, recipe)
        return _resolved(
            _handed(manifest, exporter, target),
            exporter,
            recipe,
            _split_of(release, manifest),
            target,
            drivers,
        )

    def assess_recipe(
        self,
        release_id: UUID,
        exporter: Exporter,
        recipe: RecipeSpec,
        *,
        target: ExportTarget | None = None,
        drivers: Mapping[str, PreprocessingDriver] | None = None,
        class_selection: ClassSelection | None = None,
    ) -> RecipeAssessment:
        """What ``recipe`` would do to this release for this export, without raising for it.

        :meth:`recipe_compatibility`'s resolution beside either the files an
        export of the recipe writes or the refusal it would raise instead. The
        refusal comes from running the transform :meth:`check_export` and
        :meth:`export` run, and catching what it raises, so the assessment
        refuses exactly when export does, with the same code and sentence.
        Consent is not asked: whether the format or a cropping resize loses
        labels is :meth:`check_export`'s report, and the crop's losses are
        counted here and listed as ``conditional`` entries.

        ``drivers`` has :meth:`check_export`'s meaning: ``None`` leaves driver
        availability unjudged. Nothing is written and the recipe is not saved.
        An export over the budget is a refusal here too, with code
        ``EXPORT_BUDGET_EXCEEDED``.

        Raises:
            ReleaseNotFound: no such release in this workspace.
            InvalidClassSelection: ``class_selection`` cannot be applied to
                this release's frozen classes.
            WorkspaceCorrupt: the manifest blob is gone, or is not a manifest.
        """
        release = self.get(release_id)
        manifest, chosen = _selected(self._read_manifest(release), class_selection, recipe)
        return _assessed(
            release,
            manifest,
            exporter,
            recipe,
            target,
            drivers,
            self._budgeted(),
            self._workspace.recipe_assessments,
            chosen=chosen,
        )

    def require_export_consent(
        self,
        release_id: UUID,
        exporter: Exporter,
        *,
        allow_lossy: bool,
        target: ExportTarget | None = None,
        recipe: RecipeSpec | None = None,
        drivers: Mapping[str, PreprocessingDriver] | None = None,
        class_selection: ClassSelection | None = None,
    ) -> ExportCompatibility:
        """The compatibility report, or refuse because the caller has not consented.

        **Public, and promoted out of :meth:`export` rather than copied**, because
        a second caller appeared: export now runs in a worker process, and a
        refusal discovered there can only be written on a job row somebody has to
        go and read. So the route asks this first, synchronously, and answers 409
        the way it always did — the "refusals split by *when they can be known*"
        rule ``IngestService.enqueue`` established.

        That makes the check run twice for one export, which is deliberate and is
        the shape this repository already uses for uniqueness: the pre-check is
        the error message and the one inside :meth:`export` is the guarantee. A
        worker that skipped it would depend on every future caller remembering.

        Consent is required if *either* half says so — a lossy format always asks,
        and a format declaring itself lossless still cannot silently drop a
        geometry it never claimed to write.

        The transform is pure and writes nothing, so it runs before consent is
        asked, and what a cropping resize cuts away is in the one report the
        refusal carries, beside the format's loss. A recipe the transform
        refuses outright is answered before consent, since no consent accepts it.

        Raises:
            ReleaseNotFound: no such release in this workspace.
            InvalidClassSelection: ``class_selection`` cannot be applied to
                this release's frozen classes.
            LossyExportNotConsented: the format, or a cropping resize in the
                recipe, drops information and the caller has not said that is
                acceptable.
            AugmentationRequiresSplit: the recipe augments and the release was
                published without a split recipe.
            AugmentationDonorsInsufficient: a recipe step composes train images
                and the train fold holds fewer than three beside an augmented one.
            AugmentationTracksUnsupported: a recipe step composes train images
                and the train fold holds frames of a sequence.
            PreprocessingStepUnsupportedGeometry: a recipe step cannot
                transform a geometry the export would carry.
            AugmentationIncompatible: ``target`` trains a label the export
                would carry for a task a recipe step does not serve.
            PreprocessingDriverNotFound: ``drivers`` was given and none of
                them applies a step the recipe holds.
            ExportSourceUnreadable: the export would write none of the
                release's labels, whatever the consent; a recipe step needs a
                source size the manifest never recorded; or a recipe was given
                for an export that writes scans.
            ExportBudgetExceeded: the recipe would make the export write more
                files, or an estimated size, than the budget allows.
            WorkspaceCorrupt: the manifest blob is gone, or is not a manifest.
        """
        release = self.get(release_id)
        manifest, chosen = _selected(self._read_manifest(release), class_selection, recipe)
        return _consented(
            release,
            manifest,
            exporter,
            allow_lossy,
            target,
            recipe,
            drivers,
            self._budgeted(),
            self._workspace.recipe_assessments,
            chosen=chosen,
        )[0]

    def export(
        self,
        release_id: UUID,
        exporter: Exporter,
        dest: Path,
        *,
        allow_lossy: bool = False,
        allow_non_empty: bool = False,
        owned_by_workspace: bool = False,
        target: ExportTarget | None = None,
        recipe: RecipeSpec | None = None,
        recipe_name: str | None = None,
        drivers: Mapping[str, PreprocessingDriver] | None = None,
        checkpoint: ExportCheckpoint | None = None,
        class_selection: ClassSelection | None = None,
    ) -> ExportResult:
        """Write this release into ``dest`` in the exporter's format.

        ``checkpoint`` is called with ``(distinct files read so far, files
        handed to the format)`` before each read, a repeated read of one file
        included. That is the one place the kernel sees a plugin make progress
        without a channel in the ``Exporter`` port. It may raise to stop the
        export: what was written is then discarded exactly as a failed export's
        is. The total is the files handed over, an upper bound for a format that leaves one out.

        ``target`` addresses the export to one trainer. The plugin is handed the
        manifest with every annotation the target has no task for removed, so
        the output holds exactly what the report says it holds: the port has no
        word for a target, and a drop the report promises must not depend on
        every plugin reading a declaration it cannot see.

        ``recipe`` is the pre-processing to apply, snapshotted by value; the
        stored recipe it came from, if any, is named by ``recipe_name`` for the
        report alone. The narrowing above happens **first** and the recipe runs
        over what is left, so a geometry the target drops can never make a
        step refuse. Folds come from the release's own split recipe over the
        frozen manifest — the same cut :meth:`assignment` answers — and
        augmented variants are generated for the train fold only. The plugin
        then sees one manifest asset per file to write: base images under
        their source hash, variants under ``<hash>-aug<k>`` (``<hash>-obj<digest>-aug<k>``
        when a step reads labels, ``<hash>-mos<digest>-aug<k>`` when one composes
        images), and ``content``
        resolves either to the driver-transformed bytes. ``drivers`` are the
        installed :class:`PreprocessingDriver` instances keyed by step kind,
        composed by the caller because the kernel may not scan entry points.

        Takes an ``Exporter`` **instance**, never a format name, and that is the
        one place this service differs from every other read here. Plugins are
        discovered through an entry-point group that lives in
        ``visionset.formats``, which the kernel may not import — so resolving a
        name to an implementation belongs to whoever composed the call, and this
        method depends on the port the way every service depends on a port.

        ``allow_lossy`` is checked **before** anything is created, so a refused
        export leaves no half-written directory behind. It is a third word beside
        ``confirm=`` and ``allow_destructive=`` rather than a reuse of either:
        those guard destroying data and narrowing a contract, and this guards
        emitting an incomplete copy of something that stays exactly as it was.
        The check itself is :meth:`require_export_consent`, which is public
        because the REST surface asks it first — see that method for why running
        it twice is the point rather than the cost.

        The plugin runs outside any transaction. It is third-party code doing
        file I/O over what may be a very large manifest, and holding the
        workspace's single writer open across it is how a store starts reporting
        "database is locked" — the rule ``IngestService`` follows for a decode.

        Nothing here is recorded. An export produces no row, no event and no
        change-log entry: it reads a frozen artifact and writes outside the
        workspace's own files, so there is no state to keep in step. Re-running
        one is therefore free and always agrees with itself.

        ``dest`` must be absolute, neither inside the workspace nor containing
        it, and either missing or an empty directory; it is created if missing.
        A non-empty one is refused unless ``allow_non_empty``, and even then it
        is **not** emptied: deleting files under a path a caller named is not
        this service's to do, so the counts then describe the directory once the
        plugin has run rather than the run alone. ``owned_by_workspace`` is the
        server's export job and nobody else: its ``dest`` must instead lie under
        the workspace's ``exports/`` directory, which it clears itself.

        The recipe is checked first, then ``dest``, then every blob the export
        reads is hash-checked — all **before** ``dest`` is created, so a refused
        export writes nothing. An asset the format cannot open is not read, so
        its blob is not checked: an image export does not refuse over a scan.

        ``dest`` is reserved from its creation until the export returns, so a
        second export into it, from this process or another, is refused
        before it writes. A plugin or write failure, or a checkpoint that
        stops the export, removes what this call wrote there — the directory
        itself when it created it and found it empty under the reservation —
        and leaves anything that was already in it.

        The plugin is handed the split assignment cut over the whole frozen
        manifest, the one :meth:`assignment` reports and the augmentation
        recipe generates train-fold variants from, so the folds it writes are
        the reported ones even when it is handed fewer assets than the release
        froze.

        ``class_selection`` keeps or removes classes by the names the release
        froze, never the live schema's, and is applied once, first, to a copy:
        the plugin, the recipe, a balance, the reports and the blob checks all
        see the narrowed manifest. An excluded class leaves the class list, so
        the plugin numbers the retained classes in their frozen order by its
        own rules; its labels and tracks leave every asset, and every asset is
        still handed over, so the folds are the release's own. What it removed
        is reported in the compatibility's ``class_selection`` and is not a
        loss: it asks no consent and ``allow_lossy`` does not stand in for it,
        and an asset it left with no tag is not counted in ``untagged_assets``.

        Raises:
            ReleaseNotFound: no such release in this workspace.
            InvalidClassSelection: ``class_selection`` names a class the
                release did not freeze, both includes and excludes, leaves no
                class, removes every label the release holds, or removes a
                class ``recipe``'s balance targets.
            LossyExportNotConsented: the format, or a cropping resize in the
                recipe, drops information and the caller has not said that is
                acceptable.
            AugmentationRequiresSplit: the recipe augments and the release was
                published without a split recipe.
            AugmentationDonorsInsufficient: a recipe step composes train images
                and the train fold holds fewer than three beside an augmented one.
            AugmentationTracksUnsupported: a recipe step composes train images
                and the train fold holds frames of a sequence.
            PreprocessingStepUnsupportedGeometry: a recipe step cannot
                transform a geometry the export would carry.
            AugmentationIncompatible: ``target`` trains a label the export
                would carry for a task a recipe step does not serve.
            PreprocessingDriverNotFound: no driver in ``drivers`` applies a
                step the recipe holds.
            ExportBudgetExceeded: the recipe would make the export write more
                files, or an estimated size, than the budget allows.
            ExportSourceUnreadable: the export would write none of the
                release's labels, whatever the consent; a recipe step needs a
                source size the manifest never recorded, a recipe was given for
                an export that writes scans, a blob the release names is
                missing or does not match its hash, or the format cannot lay
                out what the release holds (a pose export beside boxes, say).
            ExportDestinationRefused: ``dest`` is relative, inside or
                containing the workspace (outside its ``exports/`` when
                ``owned_by_workspace``), a file, cannot be created or read, or
                is reserved by another export.
            ExportDestinationNotEmpty: ``dest`` holds files and
                ``allow_non_empty`` is false.
            WorkspaceCorrupt: the manifest blob is gone, or is not a manifest.
            WorkspaceDiskFull: the disk filled while an export inside the workspace was written.
            WorkspaceNotWritable: the operating system refused such an export a write. An
                ``OSError`` raised by the exporter plugin itself is attributed to the
                workspace too.
        """
        release = self.get(release_id)
        manifest, chosen = _selected(self._read_manifest(release), class_selection, recipe)
        compatibility, view = _consented(
            release,
            manifest,
            exporter,
            allow_lossy,
            target,
            recipe,
            {} if drivers is None else drivers,
            self._budgeted(),
            self._workspace.recipe_assessments,
            chosen=chosen,
        )
        addressed = _handed(manifest, exporter, target)
        assignment = _split_of(release, manifest)
        reader = _RecordingReader(manifest, self._workspace.blob_store)
        writes_depth = depth_writing_of(exporter) is not None
        self._require_destination(
            dest, allow_non_empty=allow_non_empty, owned_by_workspace=owned_by_workspace
        )
        _require_intact_blobs(self._workspace.blob_store, addressed, depth=writes_depth)
        if recipe is None or view is None:
            handed = addressed
        else:
            depths = reader.carry_depths(addressed, view, recipe) if writes_depth else None
            handed = plugin_manifest(addressed, view, depths)
            reader.transform(
                recipe,
                drivers or {},
                {file.key: file.plan for file in view.files if file.plan is not None},
            )
        read = (
            reader.read
            if checkpoint is None
            else _checkpointed(reader.read, checkpoint, len(handed.assets), reader.depths)
        )
        created, reservation = _reserve_destination(dest, owned_by_workspace)
        with reservation:
            existing = _claimed(dest, refuse_occupied=not (allow_non_empty or owned_by_workspace))
            try:
                with _workspace_write_faults(owned_by_workspace):
                    _hand_over(exporter, release, handed, dest, read, assignment)
                # The report is **excluded from the count**, on both sides: it is not
                # written until after the walk, and a report left by an earlier run into
                # the same directory is skipped. Both halves are needed for the same
                # property — ``file_count`` describes what the *exporter* produced, so
                # an exporter writing nothing reports zero rather than one, and exporting
                # twice into one directory still agrees with itself.
                written = [
                    path
                    for path in dest.rglob("*")
                    if path.is_file() and path.name != EXPORT_REPORT_FILENAME
                ]
                preprocessing = None
                if recipe is not None:
                    mapping = reader.mapping(dest, written)
                    keys = [
                        variant_content_hash(
                            row.source_content_hash, row.variant, row.objects, row.mosaic
                        )
                        for row in mapping
                    ]
                    balanced = plan_balance(_balanced_over(addressed, exporter), recipe, assignment)
                    preprocessing = ExportPreprocessing(
                        recipe_name=recipe_name,
                        spec=recipe,
                        recipe_hash=recipe_hash(recipe),
                        pillow_version=PILLOW_VERSION,
                        mapping=mapping,
                        dropped_annotations=0 if view is None else view.dropped_count,
                        clipped_annotations=0 if view is None else view.clipped_count,
                        augment_dropped_annotations=0
                        if view is None
                        else view.augment_dropped_count,
                        augment_clipped_annotations=0
                        if view is None
                        else view.augment_clipped_count,
                        plans=reader.plans(keys),
                        sources=reader.sources(keys, None if balanced is None else balanced.counts),
                        drivers=reader.drivers(keys),
                        steps=reader.steps(recipe, keys),
                        balance=None if balanced is None else balanced.report,
                    )
                with _workspace_write_faults(owned_by_workspace):
                    _write_report(dest, compatibility, preprocessing)
            except BaseException:
                _discard_new_output(dest, existing, created and not existing)
                raise
            source_annotations, augmented_annotations = _annotation_counts(handed, view)
            return ExportResult(
                compatibility=compatibility,
                release_id=release.id,
                format_name=exporter.format_name,
                target=None if target is None else target.name,
                directory=dest,
                file_count=len(written),
                total_bytes=sum(path.stat().st_size for path in written),
                source_file_count=reader.read_count(variant=0),
                augmented_file_count=reader.read_count(variant=None) - reader.read_count(variant=0),
                source_annotation_count=source_annotations,
                augmented_annotation_count=augmented_annotations,
                preprocessing=preprocessing,
            )

    def _budgeted(self) -> _Budgeted:
        return _Budgeted(self._export_budget, self._workspace.blob_store)

    def _require_destination(
        self, dest: Path, *, allow_non_empty: bool, owned_by_workspace: bool
    ) -> None:
        # Compared by file identity, not by spelling: on a case-insensitive file
        # system ``<ws>/../WS/blobs`` names the workspace without matching it.
        if not dest.is_absolute():
            raise ExportDestinationRefused(
                f"the export directory must be an absolute path, and {dest} is not"
            )
        root = self._workspace.root
        exports = root / EXPORTS_DIRNAME
        try:
            if owned_by_workspace:
                exports.mkdir(exist_ok=True)
            resolved = dest.resolve()
            existing = next(one for one in (resolved, *resolved.parents) if one.exists())
            chain = (existing, *existing.parents)
            if owned_by_workspace:
                if not any(os.path.samefile(one, exports) for one in chain):
                    raise ExportDestinationRefused(
                        f"{dest} is not under the workspace's {EXPORTS_DIRNAME} directory"
                    )
            elif any(os.path.samefile(one, root) for one in chain):
                raise ExportDestinationRefused(
                    f"{dest} is inside the workspace; export somewhere outside it"
                )
            elif resolved.exists() and any(
                os.path.samefile(one, resolved) for one in root.resolve().parents
            ):
                raise ExportDestinationRefused(
                    f"{dest} contains the workspace; export somewhere outside it"
                )
            if resolved.exists() and not resolved.is_dir():
                raise ExportDestinationRefused(f"the export directory {dest} is a file")
            occupied = resolved.is_dir() and any(resolved.iterdir())
        except OSError as exc:
            raise ExportDestinationRefused(
                f"cannot read the export directory {dest}: {exc.strerror or exc}"
            ) from exc
        if occupied and not (allow_non_empty or owned_by_workspace):
            raise ExportDestinationNotEmpty(
                f"{dest} is not empty; choose an empty directory, or re-run with "
                f"allow_non_empty to write beside what is there"
            )

    # --- the blob store side ----------------------------------------------

    def _store_manifest(self, manifest: Manifest) -> str:
        """Write the canonical document and return the hash it landed under.

        The hash is ``put``'s answer rather than a second computation of the same
        thing, so the row cannot name a blob the store does not agree with.
        """
        return self._workspace.blob_store.put(BytesIO(canonical_bytes(manifest)))

    def open_manifest(self, release: Release) -> BinaryIO:
        """The document this release names, as raw bytes on an open handle.

        The unparsed sibling of :meth:`manifest`, and the difference is the whole
        point. A manifest is hash-pinned evidence: a caller forwarding it —
        writing it to a file, sending it over the wire — must send exactly what
        ``manifest_hash`` is the digest of, and a round trip through parse and
        re-serialize puts this build's JSON encoder between the two.

        Takes the release rather than an id because the caller reading a manifest
        is invariably one that already resolved it and wants the hash for an
        ``ETag`` beside the bytes.

        Raises:
            WorkspaceCorrupt: the manifest blob is gone.
        """
        try:
            return self._workspace.blob_store.get(release.manifest_hash)
        except FileNotFoundError as exc:
            raise WorkspaceCorrupt(f"{manifest_subject(release)} is not in the blob store") from exc

    def member_asset_ids(self, dataset_id: UUID, release_id: UUID) -> frozenset[UUID]:
        """The asset ids a release of that dataset names.

        Raises:
            ReleaseNotFound: no such release, or it belongs to another dataset.
            WorkspaceCorrupt: the manifest blob is gone, or is not a manifest.
        """
        release = self.get(release_id)
        if release.dataset_id != dataset_id:
            raise ReleaseNotFound(f"dataset {dataset_id} has no release {release_id}")
        return frozenset(asset.asset_id for asset in self._read_manifest(release).assets)

    def tags_naming(
        self, dataset_id: UUID, asset_ids: Collection[UUID]
    ) -> dict[UUID, tuple[str, ...]]:
        """For each asset asked about, the tags of the releases that name it, oldest first.

        An asset no release names is absent from the answer. One manifest read per
        release of the dataset, never per asset, so the cost of a page is the
        number of releases rather than the size of the page.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceCorrupt: a manifest blob is gone, or is not a manifest.
        """
        wanted = frozenset(asset_ids)
        tags: dict[UUID, list[str]] = {}
        if not wanted:
            return {}
        for release in self.list(dataset_id):
            for asset in self._read_manifest(release).assets:
                if asset.asset_id in wanted:
                    tags.setdefault(asset.asset_id, []).append(release.tag)
        return {asset_id: tuple(found) for asset_id, found in tags.items()}

    def _read_manifest(self, release: Release) -> Manifest:
        """The document this release names, parsed."""
        return read_manifest(self._workspace.blob_store, release)

    # --- lookups and refusals shared by the operations above ---------------

    def _require_release(self, uow: UnitOfWork, release_id: UUID) -> Release:
        """The release, and the dataset it hangs off, both checked.

        A release belonging to another workspace reads as missing rather than as
        forbidden, like every cross-scope reference here — and since a workspace
        is one file holding exactly one workspace row, an id from elsewhere is
        simply not stored.

        The dataset is resolved anyway, and not out of caution about that: it is
        what turns a release whose dataset row is *gone* into ``WorkspaceCorrupt``
        rather than a release that reads fine and cannot be explained. ``release``
        cascades from ``dataset``, so that is a guarantee failing — the reading a
        broken parent link gets.
        """
        release = uow.releases.get(release_id)
        if release is None:
            raise ReleaseNotFound(
                f"no release {release_id} in workspace {self._workspace.workspace.name!r}"
            )
        self._datasets.require_dataset(uow, release.dataset_id)
        return release

    def _require_tag_free(self, uow: UnitOfWork, dataset: Dataset, tag: str) -> None:
        """Refuse a tag this dataset has already used, before writing anything.

        Checked here as well as by the unique index, and comparing exactly what
        the index compares. A ``ConstraintViolated`` ends its transaction, so a
        service that only caught the index's refusal could not turn it into a
        sentence and carry on; this is what lets the ordinary case read well.
        """
        if any(release.tag == tag for release in uow.releases.list(dataset.id)):
            raise ReleaseTagTaken(
                f"dataset {dataset.name!r} already has a release tagged {tag!r}; a release is "
                f"never edited, so publish the correction under a new tag"
            )

    def _as_tag_collision(
        self, exc: ConstraintViolated, tag: str
    ) -> ReleaseTagTaken | ConstraintViolated:
        """Re-raise the tag index's complaint in the vocabulary callers expect.

        Two writers can both pass the pre-check and then race to insert; the loser
        is refused by the index, one layer below where the check ran. The
        violation ends its transaction, so this can only happen outside the
        ``with`` block — see ``ConstraintViolated``. Any other constraint is not
        this service's to reinterpret and travels on unchanged.
        """
        if _TAG_INDEX_MESSAGE in str(exc):
            return ReleaseTagTaken(f"another writer published {tag!r} first; choose another tag")
        return exc

    def list(self, dataset_id: UUID) -> list[Release]:
        """Every release of that dataset, oldest first.

        Last in the class on purpose: an annotation after a method named ``list``
        would resolve it to this method rather than to the builtin.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            dataset = self._datasets.require_dataset(uow, dataset_id)
            return uow.releases.list(dataset.id)


def prepared_manifest(
    uow: UnitOfWork,
    schemas: SchemaService,
    dataset: Dataset,
    split: SplitRecipe | None,
    *,
    allow_unreviewed: bool,
    exclude_estimated_depth: bool = False,
) -> tuple[Manifest, UnreviewedConsent | None]:
    """The manifest this dataset would freeze right now, built and not stored.

    The one place the publish preflight lives, so a preview refuses exactly
    what a publish would, for the reasons it would. It reads through ``uow`` and writes nothing.
    """
    _require_no_deleted_labels(uow, dataset.id)
    consent = _unreviewed_consent(uow, dataset.id, allow_unreviewed=allow_unreviewed)
    active = schemas.require_active(uow, dataset.project_id)

    assets = assets_of(uow, dataset)
    if not assets:
        raise EmptyRelease(
            f"dataset {dataset.name!r} has no assets; promote a completed batch "
            f"into it before publishing a release of it"
        )

    manifest_assets = frozen_assets(
        uow,
        assets,
        clip_frames=split is not None and split.group_by is SplitGrouping.SEQUENCE,
    )
    excluded = None
    if exclude_estimated_depth:
        manifest_assets, excluded = _without_estimated_depth(manifest_assets)
    blockers = _release_schema_blockers(active, manifest_assets)
    if blockers:
        raise ReleaseContentWouldViolateSchema(
            "cannot publish this release: its active schema no longer describes "
            "annotations in the dataset",
            blockers=blockers,
        )

    manifest_tracks = _manifest_tracks(uow, manifest_assets)
    manifest_sources = manifest_sources_of(
        uow, dataset.project_id, {asset.asset_id for asset in manifest_assets}
    )
    if split is not None:
        refusal = sequence_split_refusal(split, manifest_assets, manifest_sources)
        if refusal is not None:
            raise SequenceSplitRefused(refusal.message, refusal=refusal)
    manifest = Manifest(
        manifest_version=manifest_version_for(
            manifest_assets,
            manifest_tracks,
            manifest_sources,
            active.classes,
            split=split,
            unreviewed_consent=consent,
            excluded_estimated_depth=excluded,
        ),
        schema_version=active.version,
        classes=active.classes,
        assets=manifest_assets,
        tracks=manifest_tracks,
        sources=manifest_sources,
        split=split,
        unreviewed_consent=consent,
        excluded_estimated_depth=excluded,
    )
    return manifest, consent


def _require_intact_blobs(blobs: BlobStore, manifest: Manifest, *, depth: bool = False) -> None:
    """Refuse a release whose image blobs are missing or no longer match their hashes.

    With ``depth``, the depth maps the format will read are checked too. A check
    before the copy, not of it: a blob rewritten between the two is not caught.
    """
    named = [(asset.content_hash, _asset_subject(asset)) for asset in manifest.assets]
    if depth:
        named += [
            (asset.depth.content_hash, f"the depth map of {_asset_subject(asset)}")
            for asset in manifest.assets
            if asset.depth is not None
        ]
    for content_hash, subject in named:
        try:
            with blobs.get(content_hash) as stream:
                digest = sha256_hex_of_stream(stream)
        except FileNotFoundError as exc:
            raise ExportSourceUnreadable(
                f"{subject} is not in the blob store; verify the release and restore it"
            ) from exc
        except OSError as exc:
            raise ExportSourceUnreadable(
                f"{subject} cannot be read: {exc.strerror or exc}"
            ) from exc
        if digest != content_hash:
            raise ExportSourceUnreadable(
                f"{subject} no longer matches its content hash; verify the release and restore it"
            )


def frozen_assets(
    uow: UnitOfWork,
    assets: Sequence[Asset],
    *,
    clip_frames: bool = False,
    refused: Callable[[Asset, CalibrationMissing | CalibrationResolutionMismatch], None]
    | None = None,
) -> tuple[ManifestAsset, ...]:
    """The frozen inventory: every asset in the trunk, with its labels copied in.

    Labels are read a block of assets at a time, so a large trunk is never held twice
    over: once as labels read and once as the inventory built from them.

    ``refused`` is told of each asset with a calibration problem, which is then left
    out; without it the first such problem is raised.

    Nothing is sorted here. The canonical order is the manifest's own rule and
    the models apply it on construction, so this hands over the trunk's order and
    lets the artifact decide what it means — one place, not two that can drift.

    An asset carrying a 3D label gets a copy of the calibration that applies to
    it; every other asset gets none, whatever its source says, so a 2D release
    hashes as it did before calibration existed.

    A point-cloud asset carries its scan metadata and its source's declared
    frame instead, labelled or not, so the release says how to read every
    coordinate in the scan as well as on it.

    An asset's ``group_label`` is copied whatever ``split`` says, so a grouped
    recipe is cut from the document alone and the document stays a function of
    content.

    ``clip_frames`` lists each asset's video positions, which only a recipe
    grouping by sequence reads; every other release keeps the bytes and the
    version it had before they existed.

    An asset's depth map is copied as its descriptor, naming the blob; an asset
    without one serializes as it did before depth existed.

    Raises:
        CalibrationMissing: an image with a 3D label has no calibration, or a
            scan has no source declaring its frame.
        CalibrationResolutionMismatch: its calibration was measured at another size.
    """
    positions = clip_frames_of(uow, {asset.project_id for asset in assets}) if clip_frames else {}
    depths = uow.asset_depths.get_many([asset.id for asset in assets])
    sources = uow.sources.get_many([one.source_id for one in assets if one.source_id is not None])
    built = []
    labels = labels_of(uow, [asset.id for asset in assets])
    for asset, (_, held) in zip(assets, labels, strict=True):
        source = None if asset.source_id is None else sources.get(asset.source_id)
        try:
            built.append(
                _frozen(
                    asset,
                    held,
                    source,
                    depths.get(asset.id),
                    positions.get(asset.id, ()),
                )
            )
        except (CalibrationMissing, CalibrationResolutionMismatch) as problem:
            if refused is None:
                raise
            refused(asset, problem)
    return tuple(built)


def _frozen(
    asset: Asset,
    annotations: Sequence[Annotation],
    source: Source | None,
    depth: AssetDepth | None,
    clip_frames: tuple[ManifestClipFrame, ...],
) -> ManifestAsset:
    calibration = None
    if any(geometry_needs_calibration(a.geometry, modality=asset.modality) for a in annotations):
        calibration = require_calibration(asset, source)
    frame = None
    if asset.modality == "point_cloud" or any(
        geometry_needs_scan_frame(a.geometry, modality=asset.modality) for a in annotations
    ):
        frame = require_scan_frame(asset, source)
    return ManifestAsset(
        asset_id=asset.id,
        content_hash=asset.content_hash,
        uri=asset.uri,
        width=asset.width,
        height=asset.height,
        annotations=tuple(_manifest_annotation(a) for a in annotations),
        calibration=calibration,
        modality=asset.modality,
        point_cloud=asset.point_cloud,
        frame=frame,
        group_label=asset.group_label,
        clip_frames=clip_frames,
        depth=None if depth is None else ManifestDepth.of(depth),
    )


def _without_estimated_depth(
    assets: tuple[ManifestAsset, ...],
) -> tuple[tuple[ManifestAsset, ...], DepthExclusion | None]:
    """``assets`` with every estimated depth map left out, and the record of what was."""
    dropped = tuple(
        asset.asset_id
        for asset in assets
        if asset.depth is not None and asset.depth.origin is DepthOrigin.ESTIMATED
    )
    if not dropped:
        return assets, None
    kept = tuple(
        asset.model_copy(update={"depth": None}) if asset.asset_id in dropped else asset
        for asset in assets
    )
    return kept, DepthExclusion(asset_ids=dropped)


def _manifest_tracks(
    uow: UnitOfWork, assets: tuple[ManifestAsset, ...]
) -> tuple[ManifestTrack, ...]:
    """Every track observing an annotation the release copies, cut to those observations.

    Walked from the annotations, so an observation is listed only where the
    release holds both its asset and its annotation, and a track from any
    source an asset occurs in is found, not only the asset's first-seen one.

    Raises:
        WorkspaceCorrupt: an observation names a missing track, or an occurrence that
            is missing, decoded to another asset than its annotation's, or sits in
            another source than its track.
    """
    tracks: dict[UUID, Track] = {}
    observed: dict[UUID, list[ManifestObservation]] = {}
    for asset in assets:
        for annotation in asset.annotations:
            observation = uow.observation_of(annotation.id)
            if observation is None:
                continue
            occurrence = uow.frame_occurrences.get(observation.occurrence_id)
            track = tracks.get(observation.track_id) or uow.tracks.get(observation.track_id)
            if (
                occurrence is None
                or track is None
                or occurrence.asset_id != asset.asset_id
                or occurrence.source_id != track.source_id
            ):
                raise WorkspaceCorrupt(
                    f"annotation {annotation.id} on asset {asset.asset_id} is observed at "
                    f"occurrence {observation.occurrence_id} by track {observation.track_id}, "
                    f"which do not both exist, on that asset and in one source"
                )
            tracks[track.id] = track
            observed.setdefault(track.id, []).append(
                ManifestObservation(
                    position=occurrence.position,
                    timestamp=occurrence.timestamp,
                    asset_id=occurrence.asset_id,
                    annotation_id=annotation.id,
                )
            )
    return tuple(
        ManifestTrack(
            id=track.id,
            source_id=track.source_id,
            label_class=track.label_class,
            external_id=track.external_id,
            observations=tuple(observed[track.id]),
        )
        for track in tracks.values()
    )


_UNREVIEWED_ASSET_ID_CAP: Final = 20
_UNREVIEWED_BATCH_CAP: Final = 20


def _batch_name(uow: UnitOfWork, batch_id: UUID) -> str:
    batch = uow.batches.get(batch_id)
    return str(batch_id) if batch is None else batch.name


def _unreviewed_consent(
    uow: UnitOfWork, dataset_id: UUID, *, allow_unreviewed: bool
) -> UnreviewedConsent | None:
    """The consent record a publish writes, or None when the guard did not apply.

    Raises:
        ReleaseHasUnreviewedWork: there is unreviewed work and no consent.
    """
    work = _unreviewed_work(uow, dataset_id)
    if not work:
        return None
    if not allow_unreviewed:
        raise _refusal_for(uow, work)
    return UnreviewedConsent(asset_ids=tuple({each.asset_id for each in work.everything}))


def unreviewed_work_refusal(uow: UnitOfWork, dataset_id: UUID) -> ReleaseHasUnreviewedWork | None:
    """The refusal a publish would raise for unreviewed work, or None.

    ``publish`` and the quality report read the same :func:`_unreviewed_work`, so the two
    cannot disagree.
    """
    work = _unreviewed_work(uow, dataset_id)
    return _refusal_for(uow, work) if work else None


class _UnreviewedWork(NamedTuple):
    #: Work saved on a member in a batch that is not completed.
    open: tuple[OpenBatchWork, ...]
    #: Members emptied in a batch since completed or deleted, and settled by nobody.
    emptied: tuple[EmptiedAsset, ...]

    @property
    def everything(self) -> tuple[OpenBatchWork | EmptiedAsset, ...]:
        return (*self.open, *self.emptied)

    def __bool__(self) -> bool:
        return bool(self.everything)


def _unreviewed_work(uow: UnitOfWork, dataset_id: UUID) -> _UnreviewedWork:
    """What consent covers, each asset in one of the two halves only.

    Work on a member emptied under open work is left out: it is the other refusal's, which
    consent never lifts.
    """
    refused = {each.asset_id for each in uow.members_emptied_under_open_work(dataset_id)}
    work = tuple(
        each for each in uow.open_batch_work_on_members(dataset_id) if each.asset_id not in refused
    )
    named = refused | {each.asset_id for each in work}
    members = [
        member.asset_id
        for member in uow.dataset_members.list(dataset_id)
        if member.asset_id not in named
    ]
    return _UnreviewedWork(work, tuple(uow.emptied_without_review(members)))


class _GroupedWork(NamedTuple):
    batches: tuple[UnreviewedBatch, ...]
    batch_total: int
    asset_total: int
    listed: str


def _grouped(uow: UnitOfWork, work: Sequence[OpenBatchWork | EmptiedAsset]) -> _GroupedWork:
    by_batch: dict[UUID, set[UUID]] = {}
    names: dict[UUID, str] = {}
    for each in work:
        if isinstance(each, EmptiedAsset):
            names[each.batch_id] = each.batch_name
        by_batch.setdefault(each.batch_id, set()).add(each.asset_id)
    ordered = sorted(by_batch.items(), key=lambda pair: str(pair[0]))
    batches = tuple(
        UnreviewedBatch(
            batch_id=batch_id,
            batch_name=names.get(batch_id) or _batch_name(uow, batch_id),
            asset_count=len(asset_ids),
            asset_ids=tuple(sorted(asset_ids, key=str)[:_UNREVIEWED_ASSET_ID_CAP]),
        )
        for batch_id, asset_ids in ordered[:_UNREVIEWED_BATCH_CAP]
    )
    quoted = ", ".join(repr(one.batch_name) for one in batches)
    more = len(ordered) - len(batches)
    return _GroupedWork(
        batches=batches,
        batch_total=len(ordered),
        asset_total=len({each.asset_id for each in work}),
        listed=f"{quoted} and {more} more" if more else quoted,
    )


def _refusal_for(uow: UnitOfWork, work: _UnreviewedWork) -> ReleaseHasUnreviewedWork:
    grouped = _grouped(uow, work.everything)
    found, remedies = [], []
    if work.open:
        one = _grouped(uow, work.open)
        found.append(
            f"{one.asset_total} asset(s) in the dataset have unreviewed work in open "
            f"batch(es) {one.listed}"
        )
        remedies.append("finish and promote the work")
    if work.emptied:
        one = _grouped(uow, work.emptied)
        found.append(
            f"{one.asset_total} asset(s) in the dataset were left without labels after work in "
            f"batch(es) {one.listed}, and nobody has settled them as empty since"
        )
        remedies.append(
            "mark each emptied asset annotated, or label it, in a new correction and complete it, "
            "or remove it from the dataset"
        )
    return ReleaseHasUnreviewedWork(
        f"cannot publish this release: {', and '.join(found)}; {'; '.join(remedies)}, or "
        f"publish with allow_unreviewed to snapshot it as it stands",
        batches=grouped.batches,
        batch_total=grouped.batch_total,
        asset_total=grouped.asset_total,
    )


def deleted_labels_refusal(uow: UnitOfWork, dataset_id: UUID) -> ReleaseHasDeletedLabels | None:
    """The refusal a publish would raise for a member emptied under open work, or None.

    The one place the rule is evaluated: ``publish`` raises what this returns and
    the quality report reads the same value, so the two cannot disagree.
    """
    emptied = uow.members_emptied_under_open_work(dataset_id)
    if not emptied:
        return None
    grouped = _grouped(uow, emptied)
    return ReleaseHasDeletedLabels(
        f"cannot publish this release: {grouped.asset_total} asset(s) in the dataset had "
        f"labels when open batch(es) {grouped.listed} began and have none now, so the "
        f"release would ship them as reviewed negatives; allow_unreviewed does not lift "
        f"this - mark the asset(s) annotated and finish the batch to confirm the deletion, "
        f"label them again, or "
        f"remove them from the dataset",
        batches=grouped.batches,
        batch_total=grouped.batch_total,
        asset_total=grouped.asset_total,
    )


def _require_no_deleted_labels(uow: UnitOfWork, dataset_id: UUID) -> None:
    """Refuse a member emptied under open work, whatever the consent.

    Raises:
        ReleaseHasDeletedLabels: a member had labels when an open batch's job
            began, somebody worked it there, and it has none now.
    """
    refusal = deleted_labels_refusal(uow, dataset_id)
    if refusal is not None:
        raise refusal


def _release_schema_blockers(
    schema: AnnotationSchema, assets: tuple[ManifestAsset, ...]
) -> tuple[ClassCount, ...]:
    return schema_blockers(schema, ((asset.asset_id, asset.annotations) for asset in assets))


def schema_blockers(
    schema: AnnotationSchema,
    labelled: Iterable[tuple[UUID, Sequence[ManifestAnnotation]]],
) -> tuple[ClassCount, ...]:
    """Count candidate annotations that the schema would reject, per class.

    The one place a release's labels are judged against its schema: ``publish``
    refuses on what this returns and the quality report reads the same counts.
    """
    annotations: dict[str, int] = {}
    affected_assets: dict[str, set[UUID]] = {}
    for asset_id, items in labelled:
        for annotation in items:
            try:
                validate_schema_annotation(
                    label_class=annotation.label_class,
                    geometry=annotation.geometry,
                    attributes=annotation.attributes,
                    schema=schema,
                )
            except InvalidAnnotation:
                annotations[annotation.label_class] = annotations.get(annotation.label_class, 0) + 1
                affected_assets.setdefault(annotation.label_class, set()).add(asset_id)
    return tuple(
        ClassCount(
            label_class=name,
            annotations=annotations[name],
            assets=len(affected_assets[name]),
        )
        for name in sorted(annotations)
    )


def _manifest_annotation(annotation: Annotation) -> ManifestAnnotation:
    """One live label, copied field by field into its frozen twin.

    Spelled out rather than converted wholesale: the two models are the same shape
    today except for ``asset_id``, which the manifest does not repeat because the
    label already sits under its asset — and being explicit is what makes adding a
    field to ``Annotation`` a decision about the artifact rather than a silent
    change to every manifest hash ever computed.
    """
    return ManifestAnnotation(
        id=annotation.id,
        label_class=annotation.label_class,
        schema_version=annotation.schema_version,
        geometry=annotation.geometry,
        attributes=dict(annotation.attributes),
        provenance=annotation.provenance,
        model_ref=annotation.model_ref,
        confidence=annotation.confidence,
    )


def _cache_mismatches(release: Release, manifest: Manifest) -> tuple[str, ...]:
    """Where the row's summary disagrees with the document it names.

    The row caches facts so that listing releases does not open a blob per
    row. A cache nobody checks is a fact nobody can trust, so it is checked — and
    it reads as sentences because anything in here means this build wrote a row
    that does not describe its own manifest.

    The split recipe is checked once the manifest can carry one. A manifest
    written before that cannot vouch for the row's recipe either way, so there
    the row is taken at its word.

    The unreviewed asset count is checked at every version: a manifest that
    cannot record consent records none, so its row must say zero. The excluded
    estimated depth count is checked the same way.
    """
    consented = manifest.unreviewed_consent
    excluded = manifest.excluded_estimated_depth
    checks: list[tuple[str, object, object]] = [
        ("schema version", release.schema_version, manifest.schema_version),
        ("asset count", release.asset_count, len(manifest.assets)),
        ("annotation count", release.annotation_count, manifest.annotation_count),
        (
            "unreviewed asset count",
            release.unreviewed_asset_count,
            0 if consented is None else len(consented.asset_ids),
        ),
        (
            "excluded estimated depth count",
            release.excluded_estimated_depth_count,
            0 if excluded is None else len(excluded.asset_ids),
        ),
    ]
    if manifest.manifest_version >= SPLIT_MANIFEST_VERSION:
        checks.append(("split", _recipe_text(release.split), _recipe_text(manifest.split)))
    return tuple(
        f"the release records {name} {stored}, but its manifest says {actual}"
        for name, stored, actual in checks
        if stored != actual
    )


def _recipe_text(recipe: SplitRecipe | None) -> str:
    return "none" if recipe is None else canonical_bytes(recipe).decode()


def _recipe_of(release: Release, manifest: Manifest) -> SplitRecipe:
    """The recipe that cuts this release: the manifest's, or the row's for an older manifest.

    A manifest from :data:`SPLIT_MANIFEST_VERSION` on is the authority, so a row
    whose recipe was rewritten cannot change what an export or an assignment
    holds; ``verify`` is what reports the disagreement.

    Raises:
        NoSplitRecipe: the release was published without one.
    """
    carried = manifest.manifest_version >= SPLIT_MANIFEST_VERSION
    recipe = manifest.split if carried else release.split
    if recipe is None:
        raise NoSplitRecipe(
            f"release {release.tag!r} was published without a split recipe, so it is one "
            f"undivided set; publish another release with a recipe to cut it"
        )
    return recipe


def _report_of(recipe: SplitRecipe, manifest: Manifest) -> SplitReport:
    return split_report(
        recipe,
        manifest.assets,
        manifest.sources,
        declared=manifest.classes,
        consent=manifest.unreviewed_consent,
    )


def _split_of(release: Release, manifest: Manifest) -> SplitAssignment | None:
    """The release's split over its whole frozen manifest, the cut ``assignment`` answers."""
    try:
        return assign_split(_recipe_of(release, manifest), manifest.assets, manifest.sources)
    except NoSplitRecipe:
        return None


class _Chosen(NamedTuple):
    """A selection applied to a manifest: its record, and the assets it took a label from."""

    accounting: ClassSelectionAccounting
    cleared: frozenset[UUID]
    release_labels: int


def _selected(
    manifest: Manifest, selection: ClassSelection | None, recipe: RecipeSpec | None = None
) -> tuple[Manifest, _Chosen | None]:
    """``manifest`` narrowed to ``selection``, resolved against its frozen classes.

    Raises:
        InvalidClassSelection: ``selection`` cannot be applied to ``manifest``,
            or ``recipe``'s balance targets a class it removes.
    """
    if selection is None or selection.is_unfiltered:
        return manifest, None
    narrowed, accounting = apply_class_selection(manifest, selection.resolve(manifest.classes))
    removed = {one.name for one in accounting.excluded_classes}
    aimed = sorted(
        removed & set(() if recipe is None or recipe.balance is None else recipe.balance.targets)
    )
    if aimed:
        raise InvalidClassSelection(
            f"the recipe's balance targets {', '.join(map(repr, aimed))}, which the class "
            f"selection removes; drop the target from the recipe or keep the class"
        )
    cleared = frozenset(
        before.asset_id
        for before, after in zip(manifest.assets, narrowed.assets, strict=True)
        if len(before.annotations) != len(after.annotations)
    )
    return narrowed, _Chosen(accounting, cleared, manifest.annotation_count)


def _selection_of(chosen: _Chosen | None) -> ClassSelection | None:
    return None if chosen is None else chosen.accounting.selection


def _judged(
    release: Release,
    manifest: Manifest,
    exporter: Exporter,
    target: ExportTarget | None,
    chosen: _Chosen | None,
    *,
    cropping: _Cropping | None = None,
    recipe: RecipeSpec | None = None,
    view: TransformedView | None = None,
) -> ExportCompatibility:
    """:func:`_compatibility` of the narrowed ``manifest``, carrying the selection's record."""
    if chosen is None:
        return _compatibility(
            release, manifest, exporter, target, cropping=cropping, recipe=recipe, view=view
        )
    return _compatibility(
        release,
        manifest,
        exporter,
        target,
        cropping=cropping,
        excused=chosen.cleared,
        recipe=recipe,
        view=view,
    ).model_copy(update={"class_selection": chosen.accounting})


_RECIPE_REFUSALS: Final = (
    AugmentationRequiresSplit,
    AugmentationDonorsInsufficient,
    AugmentationTracksUnsupported,
    PreprocessingStepUnsupportedGeometry,
    AugmentationIncompatible,
    PreprocessingDriverNotFound,
    ExportSourceUnreadable,
    ExportBudgetExceeded,
)


_logger = logging.getLogger(__name__)


def _consented(
    release: Release,
    manifest: Manifest,
    exporter: Exporter,
    allow_lossy: bool,
    target: ExportTarget | None,
    recipe: RecipeSpec | None,
    drivers: Mapping[str, PreprocessingDriver] | None,
    budgeted: _Budgeted,
    cache: AssessmentCache,
    *,
    chosen: _Chosen | None = None,
) -> tuple[ExportCompatibility, TransformedView | None]:
    """The report, and the recipe's view, or refuse an export nobody consented to.

    An export that would write none of the release's labels is refused first,
    whatever the consent and whatever the recipe. The transform is pure, so it
    runs next and the one consent question is
    asked over everything the export would lose — the format's, a cropping
    resize's and a lossy augmentation's together — so the report a refusal carries is the report the
    export writes. A recipe the transform refuses outright is answered before
    consent: no consent accepts it, so asking for one first would be asking for
    nothing. The same holds for files the format cannot write (:func:`_unwritable`).
    Nothing is written either way.
    """
    _refuse_writing_no_label(release, manifest, exporter, target, chosen)
    compatibility = _judged(release, manifest, exporter, target, chosen)
    if recipe is None:
        unwritable = _unwritable(release, manifest, exporter, target, chosen, cache=cache)
        if unwritable is not None:
            raise ExportSourceUnreadable(unwritable)
        _require_consent(release, exporter, compatibility, allow_lossy)
        return compatibility, None
    view = _transformed(
        manifest, exporter, target, recipe, _split_of(release, manifest), drivers, budgeted
    )
    unwritable = _unwritable(
        release, manifest, exporter, target, chosen, recipe=recipe, view=view, cache=cache
    )
    if unwritable is not None:
        raise ExportSourceUnreadable(unwritable)
    cropping = _cropping_of(recipe, view)
    compatibility = _judged(
        release, manifest, exporter, target, chosen, cropping=cropping, recipe=recipe, view=view
    )
    _require_consent(release, exporter, compatibility, allow_lossy, cropping)
    return compatibility, view


class PlannedExport(NamedTuple):
    """What an export would hand its format, or the refusal it would raise instead.

    ``manifest`` holds the assets the output includes. ``files`` are keyed as the content reader
    keys them, once each. ``identity`` is every input that decided the rest.
    """

    manifest: Manifest
    files: tuple[tuple[str, UUID, str, int], ...]
    written: frozenset[UUID]
    assignment: SplitAssignment | None
    identity: tuple[str, ...]
    refusal: str | None = None
    #: Whether the export is refused until its losses are consented to.
    consent_required: bool = False


def planned_export(
    release: Release,
    manifest: Manifest,
    exporter: Exporter,
    *,
    target: ExportTarget | None,
    recipe: RecipeSpec | None,
    drivers: Mapping[str, PreprocessingDriver] | None,
    class_selection: ClassSelection | None,
    budget: ExportBudget,
    blobs: BlobStore,
    cache: AssessmentCache,
) -> PlannedExport:
    """What :meth:`ReleaseService.export` would write with consent given, running no plugin.

    Decided by :func:`_consented`, so it refuses what an export refuses before writing. A blob
    an export would find damaged is not looked for. The files are the ones handed over, minus
    those of assets the report leaves out whole; a plugin may still skip one.

    Raises:
        InvalidClassSelection: from :func:`_selected`.
    """
    manifest, chosen = _selected(manifest, class_selection, recipe)
    version = getattr(exporter, "version", None)
    identity = (
        *_assessment_key(release, exporter, recipe, target, _selection_of(chosen)),
        version if isinstance(version, str) else "",
        __version__,
        "" if drivers is None else export_environment(drivers).model_dump_json(),
        "" if recipe is None else budget.model_dump_json(),
    )
    assignment = _split_of(release, manifest)
    try:
        report, view = _consented(
            release,
            manifest,
            exporter,
            True,
            target,
            recipe,
            drivers,
            _Budgeted(budget, blobs),
            cache,
            chosen=chosen,
        )
    except _RECIPE_REFUSALS as refused:
        return PlannedExport(manifest, (), frozenset(), assignment, identity, refusal=str(refused))
    weighed = _weighed(
        release,
        manifest,
        exporter,
        target,
        cropping=None if recipe is None or view is None else _cropping_of(recipe, view),
        recipe=recipe,
    )
    handed = _handed(manifest, exporter, target)
    kept = tuple(one for one in handed.assets if one.asset_id not in weighed.left_out)
    files: dict[str, tuple[str, UUID, str, int]] = {}
    if view is None:
        for asset in kept:
            key = asset.content_hash
            files.setdefault(key, (key, asset.asset_id, asset.content_hash, 0))
    else:
        for file in view.files:
            if file.asset_id not in weighed.left_out:
                files.setdefault(
                    file.key, (file.key, file.asset_id, file.content_hash, file.variant)
                )
    return PlannedExport(
        manifest_within(handed, kept),
        tuple(files.values()),
        weighed.written,
        assignment,
        identity,
        consent_required=report.consent_required,
    )


def _refuse_writing_no_label(
    release: Release,
    manifest: Manifest,
    exporter: Exporter,
    target: ExportTarget | None,
    chosen: _Chosen | None = None,
) -> None:
    """Refuse an export that would drop every label the release holds, whatever the consent.

    Consent accepts a loss; an export carrying none of the labels is not a lossy
    copy of the release but a different dataset, of pictures read as negatives.
    """
    refused = _writing_no_label(release, manifest, exporter, target, chosen)
    if refused is not None:
        assert refused.refusal is not None
        raise ExportSourceUnreadable(refused.refusal)


def _writing_no_label(
    release: Release,
    manifest: Manifest,
    exporter: Exporter,
    target: ExportTarget | None,
    chosen: _Chosen | None = None,
) -> ExportCompatibility | None:
    """The report carrying the refusal of an export writing no label, or ``None``.

    A release with no labels at all, every asset a reviewed negative, is not
    refused, and neither is one the target writes any label of. Read the way
    :func:`_compatibility` reads each label, stopping at the first one written;
    only a refusal pays for the whole report its message names.
    """
    if (
        not any(asset.annotations for asset in manifest.assets)
        or _writes_a_label(manifest, exporter, target)
        or _writes_depth(manifest, exporter)
    ):
        return None
    compatibility = _judged(release, manifest, exporter, target, chosen)
    subject = f"format {exporter.format_name!r}"
    if target is not None and target.name != exporter.format_name:
        subject = f"target {target.name!r} ({subject})"
    shapes = sorted({row.geometry.value for row in compatibility.classes if row.annotations})
    kinds = [f"carries {', '.join(shapes)}"] if shapes else []
    kinds += [f"writes {row.modality} assets" for row in compatibility.dropped_modalities]
    held = f"release {release.tag!r} holds"
    if chosen is not None:
        held = (
            f"the class selection keeps of the {chosen.release_labels} release "
            f"{release.tag!r} holds"
        )
    untracked = len(_untracked(_openable(manifest, exporter), exporter))
    textless = len(_textless(_openable(manifest, exporter), exporter))
    skipped = len(_skipped(_openable(manifest, exporter), exporter))
    remedy = (
        f"it writes a label only where a track observes it, and no released track observes "
        f"{untracked} of them, so observe them in tracks and publish again, or "
        if untracked
        else ""
    )
    if textless:
        remedy += (
            f"it writes a label only of a class that designates a transcription, and "
            f"{textless} of them are of a class that designates none, so designate one in "
            "the schema and publish again, or "
        )
    if skipped:
        remedy += (
            f"{skipped} of them have no width or no height, or cover no area of their "
            "picture, so redraw them and publish again, or "
        )
    return compatibility.model_copy(
        update={
            "consent_required": False,
            "refusal": (
                f"{subject} would write none of the {compatibility.excluded_annotations} "
                f"label(s) {held}, and no consent accepts an export "
                f"of no labels; {remedy}export to a target or format that "
                f"{' and '.join(kinds)}, as the export target catalog lists"
            ),
        }
    )


def _writes_depth(manifest: Manifest, exporter: Exporter) -> bool:
    """Whether the format writes a depth map the release holds: ground truth, not a negative."""
    return depth_writing_of(exporter) is not None and _holds_depth(_openable(manifest, exporter))


def _holds_depth(manifest: Manifest) -> bool:
    return any(asset.depth is not None for asset in manifest.assets)


def _writes_a_label(manifest: Manifest, exporter: Exporter, target: ExportTarget | None) -> bool:
    """Whether any label reaches the output, as :func:`_compatibility` judges each one.

    A solitary geometry needs no case of its own: it is dropped only beside a
    label that is written.
    """
    openable = _openable(manifest, exporter)
    untracked = _untracked(openable, exporter)
    textless = _textless(openable, exporter)
    surplus, _ = _single_tagged(openable, exporter, target)
    skipped = _skipped(openable, exporter)
    return any(
        _status_of(GeometryType(annotation.geometry.type), exporter, target)
        is not ClassExportStatus.DROPPED
        and annotation.id not in untracked
        and annotation.id not in textless
        and annotation.id not in surplus
        and annotation.id not in skipped
        for asset in openable.assets
        for annotation in asset.annotations
    )


def _require_consent(
    release: Release,
    exporter: Exporter,
    compatibility: ExportCompatibility,
    allow_lossy: bool,
    cropping: _Cropping | None = None,
) -> None:
    if compatibility.consent_required and not allow_lossy:
        subject = f"format {exporter.format_name!r}"
        if cropping is not None and cropping.strategy is not None:
            subject = f"{subject} after a {cropping.strategy} resize"
        if cropping is not None and cropping.augmented:
            ops = sorted({loss.op.value for loss in cropping.augmented})
            subject = f"{subject} with its {' and '.join(ops)} augmentation"
        raise LossyExportNotConsented(
            f"{subject} cannot carry everything release "
            f"{release.tag!r} holds ({_loss_reason(compatibility)}); "
            "re-run with allow_lossy to accept the loss",
            compatibility=compatibility,
        )


@dataclass(frozen=True)
class _Cropping:
    """What a recipe cut from the labels an export writes.

    ``strategy``, ``dropped`` and ``clipped`` are a cropping resize's losses of
    the release's own labels, by annotation id; ``strategy`` is ``None`` when
    the recipe crops nothing. ``augmented`` is every variant copy a lossy
    augmentation cut, one entry per copy.
    """

    strategy: ResizeStrategy | None
    dropped: frozenset[UUID]
    clipped: frozenset[UUID]
    augmented: tuple[AugmentLoss, ...] = ()


def _cropping_of(recipe: RecipeSpec, view: TransformedView) -> _Cropping | None:
    """The recipe's losses, or ``None`` when it cuts nothing a report must count.

    The crop's are read from the base images alone: the resize runs before
    every augmentation and identically for every variant, so a variant loses
    exactly the labels its base image does. A lossy augmentation's are read
    from each variant, because each variant draws its own.
    """
    resize = next((step for step in recipe.steps if isinstance(step, ResizeStep)), None)
    cropping = resize is not None and resize.strategy in CROPPING_STRATEGIES
    augmented = tuple(loss for file in view.files for loss in file.augment_losses)
    if not cropping and not augmented:
        return None
    base = [file for file in view.files if file.variant == 0]
    return _Cropping(
        strategy=resize.strategy if cropping and resize is not None else None,
        dropped=frozenset(one for file in base for one in file.dropped),
        clipped=frozenset(one for file in base for one in file.clipped),
        augmented=augmented,
    )


def _transformed(
    manifest: Manifest,
    exporter: Exporter,
    target: ExportTarget | None,
    recipe: RecipeSpec,
    assignment: SplitAssignment | None,
    drivers: Mapping[str, PreprocessingDriver] | None,
    budgeted: _Budgeted,
) -> TransformedView:
    """What the recipe makes of the manifest an export would hand the plugin.

    Narrowed by :func:`_handed` first, so a geometry the export drops never
    reaches a step that cannot move it; folds from :func:`_split_of`. A recipe
    reads and writes images, so an export handing the plugin a scan refuses one.
    The recipe is then resolved over what is left and refused by
    :func:`_refuse_unresolved` before anything is transformed.

    Raises:
        ExportBudgetExceeded: from :func:`_transform_handed`.
        ExportSourceUnreadable: the export would hand the plugin a point-cloud
            asset, which records no pixel size and is not an image.
        AugmentationRequiresSplit, PreprocessingStepUnsupportedGeometry,
            AugmentationIncompatible, PreprocessingDriverNotFound,
            ExportSourceUnreadable, AugmentationDonorsInsufficient,
            AugmentationTracksUnsupported: from :func:`_refuse_unresolved` and
            ``transform_manifest``.
    """
    handed = _handed(manifest, exporter, target)
    resolution = _resolved(handed, exporter, recipe, assignment, target, drivers)
    return _transform_handed(handed, exporter, recipe, assignment, resolution, drivers, budgeted)


def _transform_handed(
    handed: Manifest,
    exporter: Exporter,
    recipe: RecipeSpec,
    assignment: SplitAssignment | None,
    resolution: AugmentationResolution,
    drivers: Mapping[str, PreprocessingDriver] | None,
    budgeted: _Budgeted,
) -> TransformedView:
    """:func:`_transformed` over a manifest already handed and resolved.

    The budget is checked from the manifest and the folds, before the view is
    built, so a refused recipe costs one pass over the assets and not one
    object per variant.

    Raises:
        ExportBudgetExceeded: the export would write more than the budget allows.
        ExportSourceUnreadable: the export would hand the plugin a point-cloud
            asset, which records no pixel size and is not an image.
        AugmentationRequiresSplit, PreprocessingStepUnsupportedGeometry,
            AugmentationIncompatible, PreprocessingDriverNotFound,
            ExportSourceUnreadable, AugmentationDonorsInsufficient,
            AugmentationTracksUnsupported: from :func:`_refuse_unresolved` and
            ``transform_manifest``.
    """
    _refuse_before_transform(handed, exporter, recipe, assignment, resolution, drivers, budgeted)
    return transform_manifest(
        handed, recipe, assignment, counts=_variant_counts(handed, exporter, recipe, assignment)
    )


def _refuse_before_transform(
    handed: Manifest,
    exporter: Exporter,
    recipe: RecipeSpec,
    assignment: SplitAssignment | None,
    resolution: AugmentationResolution,
    drivers: Mapping[str, PreprocessingDriver] | None,
    budgeted: _Budgeted,
) -> None:
    """The refusals :func:`_transform_handed` answers without building the view.

    Raises:
        As :func:`_transform_handed`, but never from ``transform_manifest`` alone.
    """
    scan = next((asset for asset in handed.assets if asset.modality != "image"), None)
    if scan is not None:
        raise ExportSourceUnreadable(
            f"asset {scan.asset_id} is a {scan.modality}, and a pre-processing recipe "
            f"transforms images only; export to {exporter.format_name} without a recipe"
        )
    _refuse_unresolved(resolution, handed, recipe, assignment, drivers)
    _require_within_budget(handed, exporter, recipe, assignment, budgeted)


@dataclass(frozen=True)
class _Budgeted:
    """The budget an export is held to, and the blob store its sizes are read from."""

    budget: ExportBudget
    blobs: BlobStore


def _source_sizes(hashes: Iterable[str], blobs: BlobStore) -> dict[str, int | None]:
    """Each distinct blob's size, ``None`` for one that is gone.

    Raises:
        ExportSourceUnreadable: a blob exists and its size cannot be read.
    """
    sizes: dict[str, int | None] = {}
    for content_hash in hashes:
        if content_hash not in sizes:
            try:
                sizes[content_hash] = blobs.size(content_hash)
            except FileNotFoundError:
                sizes[content_hash] = None
            except OSError as exc:
                raise ExportSourceUnreadable(
                    f"content {content_hash} cannot be read: {exc.strerror or exc}"
                ) from exc
    return sizes


def _estimated_bytes(hashes: Iterable[str], blobs: BlobStore) -> tuple[int, bool]:
    """The source sizes of ``hashes`` summed, and whether every one was known.

    Raises:
        ExportSourceUnreadable: from :func:`_source_sizes`.
    """
    listed = list(hashes)
    sizes = _source_sizes(listed, blobs)
    known = sum(size for hash_ in listed if (size := sizes[hash_]) is not None)
    return known, all(sizes[hash_] is not None for hash_ in listed)


def _require_within_budget(
    handed: Manifest,
    exporter: Exporter,
    recipe: RecipeSpec,
    assignment: SplitAssignment | None,
    budgeted: _Budgeted,
) -> None:
    """Refuse a recipe export larger than the budget, counting what it would hand the plugin.

    One file for each distinct ``(content hash, variant)`` key: every asset is
    handed once and every train-fold asset once more per variant
    :func:`_variant_counts` gives it, which is what ``transform_manifest``
    emits, and assets sharing a content hash share their keys, as the plugin
    reads them once. Under a recipe that reads labels a variant's key carries
    its label snapshot's digest too, as the file the plugin writes does, so
    assets sharing bytes share variants only while they share that snapshot.
    A composed variant's donors are chosen from its source hash and index alone,
    so its key adds nothing to count, and the donors it reads are files the
    export hands over anyway, under their own keys, never more files. A
    format that leaves an image out writes fewer files, so the count is an
    upper bound, and the size of each is estimated as its source blob's. The
    bytes are summed over those same keys as the assessment's
    ``estimated_bytes`` is over the keys the plugin read, so the two differ
    only by what a format leaves out. A blob that is gone adds nothing, but
    the sizes that are known still refuse.

    Raises:
        ExportBudgetExceeded: the file count or the estimated size is over.
        ExportSourceUnreadable: a source blob's size cannot be read.
    """
    counts = _variant_counts(handed, exporter, recipe, assignment)
    keys: set[tuple[str, int, str | None]] = set()
    for asset in handed.assets:
        keys.add((asset.content_hash, 0, None))
        variants = counts.get(asset.asset_id, 0)
        objects = object_snapshot(asset, recipe) if variants else None
        digest = None if objects is None else objects.digest()
        keys.update((asset.content_hash, variant, digest) for variant in range(1, variants + 1))
    budget = budgeted.budget
    known, complete = _estimated_bytes((key[0] for key in keys), budgeted.blobs)
    if len(keys) <= budget.max_files and known <= budget.max_bytes:
        return
    size = f"an estimated {_gib(known)}" if complete else f"at least {_gib(known)} of known sizes"
    raise ExportBudgetExceeded(
        f"the export would hand its format up to {len(keys):,} files "
        f"(limit {budget.max_files:,}), {size} (limit {_gib(budget.max_bytes)}); "
        + (
            "lower variants_per_asset or raise the export budget"
            if recipe.balance is None
            else "lower variants_per_asset, set the balance's max_variants or raise the "
            "export budget"
        ),
        files=len(keys),
        max_files=budget.max_files,
        estimated_bytes=known if complete else None,
        max_bytes=budget.max_bytes,
    )


def _balanced_over(handed: Manifest, exporter: Exporter) -> Manifest:
    """The labels a balance counts: those of ``handed`` the format writes, whole or degraded.

    A target has already narrowed ``handed`` to what it carries; without one,
    ``handed`` keeps every 2D label for the plugin to drop, and a class the
    format never writes must neither set nor chase a target.
    """
    return _addressed_to(handed, exporter.supported_geometries | exporter.degraded_geometries)


def _variant_counts(
    handed: Manifest, exporter: Exporter, recipe: RecipeSpec, assignment: SplitAssignment | None
) -> Mapping[UUID, int]:
    """Each train asset's variant count, the one spelling transform, budget and report share."""
    counted = handed if recipe.balance is None else _balanced_over(handed, exporter)
    return variant_counts(counted, recipe, assignment)


def _gib(value: int) -> str:
    if value < 1024**3:
        return f"{value / 1024**2:.1f} MiB"
    return f"{value / 1024**3:.1f} GiB"


def _assessed(
    release: Release,
    manifest: Manifest,
    exporter: Exporter,
    recipe: RecipeSpec,
    target: ExportTarget | None,
    drivers: Mapping[str, PreprocessingDriver] | None,
    budgeted: _Budgeted,
    cache: AssessmentCache,
    *,
    chosen: _Chosen | None = None,
) -> RecipeAssessment:
    """The assessment :meth:`ReleaseService.assess_recipe` answers, over a manifest in hand.

    Counted the way :meth:`ReleaseService.export` counts: the plugin is handed
    what an export would hand it and run into a scratch directory that is then
    removed, and every key it reads is recorded, so a format that leaves an
    image out is counted without it. It reads :data:`_STAND_IN_IMAGE` rather
    than transformed bytes: the counts depend on which images are read, never
    on their pixels. Only the recipe refusals :func:`_consented` re-raises
    after consent are caught, from the transform or from the plugin, so an
    error that is not about the recipe still escapes.

    An export that would write none of the release's labels is refused here
    first, as :func:`_consented` refuses it before consent. The refusals that
    read the installed drivers, the export budget or blob sizes are answered
    on every call. What is left, the transform and the
    plugin's run, is :func:`_dry_run`, kept in ``cache`` under
    :func:`_assessment_key`; ``estimated_bytes`` is summed from the blob store
    each time.
    """
    assignment = _split_of(release, manifest)
    handed = _handed(manifest, exporter, target)
    resolution = _resolved(handed, exporter, recipe, assignment, target, drivers)
    budgeted = _Budgeted(budgeted.budget, cast(BlobStore, _SizeMemo(budgeted.blobs)))
    balanced = (
        None
        if assignment is None
        else plan_balance(_balanced_over(handed, exporter), recipe, assignment)
    )
    addressed = {
        "release_id": release.id,
        "format_name": exporter.format_name,
        "target": None if target is None else target.name,
        "resolution": resolution,
        "balance": None if balanced is None else balanced.report,
        "depth": _recipe_depth(handed, exporter, recipe),
    }
    try:
        _refuse_writing_no_label(release, manifest, exporter, target, chosen)
        _refuse_before_transform(
            handed, exporter, recipe, assignment, resolution, drivers, budgeted
        )
    except _RECIPE_REFUSALS as refused:
        return _refused(addressed, refused)
    dry = cache.get_or_run(
        _assessment_key(release, exporter, recipe, target, _selection_of(chosen)),
        lambda: _dry_run(release, handed, exporter, recipe, assignment),
    )
    if dry.refusal is not None or dry.counts is None:
        return RecipeAssessment.model_validate({**addressed, "refusal": dry.refusal})
    try:
        estimated = _estimated_known(dry.sources, budgeted.blobs)
    except _RECIPE_REFUSALS as refused:
        return _refused(addressed, refused)
    counts = dry.counts.model_copy(update={"estimated_bytes": estimated})
    return RecipeAssessment.model_validate({**addressed, "counts": counts})


def _recipe_depth(handed: Manifest, exporter: Exporter, recipe: RecipeSpec) -> RecipeDepth | None:
    """What the recipe does to the depth maps ``handed`` holds, or ``None`` when it holds none."""
    maps = sum(1 for asset in handed.assets if asset.depth is not None)
    if not maps:
        return None
    return RecipeDepth(
        maps=maps,
        written=depth_writing_of(exporter) is not None,
        resampled_by=depth_resampled_by(recipe),
        dropped_by=depth_dropped_by(recipe),
    )


def _refused(addressed: Mapping[str, object], refused: Exception) -> RecipeAssessment:
    code = error_code(refused)
    assert code is not None, "every recipe refusal has a published code"
    return RecipeAssessment.model_validate(
        {**addressed, "refusal": RecipeRefusal(code=code, message=str(refused))}
    )


def _assessment_key(
    release: Release,
    exporter: Exporter,
    recipe: RecipeSpec | None,
    target: ExportTarget | None,
    selection: ClassSelection | None = None,
) -> tuple[str, ...]:
    """Every input :func:`_dry_run` reads, so an entry answers only the call it was made for.

    The exporter's identity is its class and the sets :func:`_handed` reads off the
    instance, and the target's is its whole definition rather than its name. A
    class selection narrows the manifest the run reads, so it is keyed by value.
    """
    return (
        str(release.id),
        release.manifest_hash,
        "" if release.split is None else canonical_bytes(release.split).decode(),
        "" if recipe is None else recipe_hash(recipe),
        exporter.format_name,
        f"{type(exporter).__module__}.{type(exporter).__qualname__}",
        _names(exporter.supported_geometries),
        _names(exporter.degraded_geometries),
        _names(supported_modalities_of(exporter)),
        "" if target is None else canonical_bytes(target).decode(),
        "" if selection is None or selection.is_unfiltered else canonical_bytes(selection).decode(),
    )


def _names(members: Iterable[object]) -> str:
    return ",".join(sorted(str(getattr(one, "value", one)) for one in members))


def _dry_run(
    release: Release,
    handed: Manifest,
    exporter: Exporter,
    recipe: RecipeSpec,
    assignment: SplitAssignment | None,
) -> DryRun:
    """The transform and the plugin's run into scratch, or the recipe refusal either raised."""
    reader = _DryReader()
    try:
        view = transform_manifest(
            handed, recipe, assignment, counts=_variant_counts(handed, exporter, recipe, assignment)
        )
        with tempfile.TemporaryDirectory(prefix="visionset-assessment-") as scratch:
            _hand_over(
                exporter,
                release,
                plugin_manifest(handed, view),
                Path(scratch),
                reader.read,
                assignment,
            )
    except _RECIPE_REFUSALS as refused:
        code = error_code(refused)
        assert code is not None, "every recipe refusal has a published code"
        return DryRun(refusal=RecipeRefusal(code=code, message=str(refused)))
    return DryRun(
        counts=_counted(view, reader, assignment),
        sources=tuple(Counter(reader.read_sources()).items()),
    )


def _estimated_known(sources: Iterable[tuple[str, int]], blobs: BlobStore) -> int | None:
    """The source sizes summed once per file read, or ``None`` when any blob is gone.

    Raises:
        ExportSourceUnreadable: from :func:`_source_sizes`.
    """
    counted = list(sources)
    sizes = _source_sizes((content_hash for content_hash, _ in counted), blobs)
    total = 0
    for content_hash, files in counted:
        size = sizes[content_hash]
        if size is None:
            return None
        total += size * files
    return total


class _SizeMemo:
    """Blob sizes read once per assessment, so the budget and the estimate stat each blob once."""

    def __init__(self, blobs: BlobStore) -> None:
        self._blobs = blobs
        self._sizes: dict[str, int | FileNotFoundError] = {}

    def size(self, content_hash: str) -> int:
        if content_hash not in self._sizes:
            try:
                self._sizes[content_hash] = self._blobs.size(content_hash)
            except FileNotFoundError as gone:
                self._sizes[content_hash] = gone
        known = self._sizes[content_hash]
        if isinstance(known, FileNotFoundError):
            raise known
        return known


def _counted(
    view: TransformedView,
    reader: _RecordingReader,
    assignment: SplitAssignment | None,
) -> RecipeCounts:
    """What the plugin read, counted as an export counts it, and per fold under a split.

    ``estimated_bytes`` is left for the caller, who reads the blob store as it stands.
    """
    fold_of = {file.content_hash: file.fold for file in view.files if file.variant == 0}
    folds: dict[str, int] = {}
    for source_hash in reader.read_sources():
        fold = fold_of.get(source_hash)
        if fold is not None:
            folds[fold] = folds.get(fold, 0) + 1
    split = assignment is not None
    return RecipeCounts(
        source_files=reader.read_count(variant=0),
        augmented_files=reader.read_count(variant=None) - reader.read_count(variant=0),
        train_images=folds.get("train", 0) if split else None,
        val_images=folds.get("val", 0) if split else None,
        test_images=folds.get("test", 0) if split else None,
        dropped_labels=view.dropped_count,
        clipped_labels=view.clipped_count,
        augment_dropped_labels=view.augment_dropped_count,
        augment_clipped_labels=view.augment_clipped_count,
    )


def _resolved(
    handed: Manifest,
    exporter: Exporter,
    recipe: RecipeSpec,
    assignment: SplitAssignment | None,
    target: ExportTarget | None,
    drivers: Mapping[str, PreprocessingDriver] | None,
) -> AugmentationResolution:
    """The recipe's resolution over the manifest an export hands its plugin.

    The one spelling :meth:`ReleaseService.recipe_compatibility`, pre-flight
    and export share, so the three cannot disagree about what is refused.
    A format writing a geometry as a gated kind declares it in ``judged_as``,
    and one writing a composed image's boxes declares ``writes_composites``.
    """
    return resolve_augmentation(
        recipe,
        carried_by(handed, assignment),
        target_tasks=None if target is None else target.tasks,
        installed_step_kinds=None if drivers is None else frozenset(drivers),
        judged_as=getattr(exporter, "judged_as", None),
        composites=getattr(exporter, "writes_composites", False) is True,
    )


def _refuse_unresolved(
    resolution: AugmentationResolution,
    handed: Manifest,
    recipe: RecipeSpec,
    assignment: SplitAssignment | None,
    drivers: Mapping[str, PreprocessingDriver] | None,
) -> None:
    """Refuse a recipe the resolution refuses, with the refusal each reason has always had.

    Answered in the order an export always met them: ``transform_manifest``
    first, so a missing split, a geometry a step cannot move or a source size
    the manifest never recorded keeps its class, message and first offender;
    then a missing driver, as ``driver_for`` words it; then every other reason
    as :class:`AugmentationIncompatible`, which never names a missing driver.
    A resolution that refuses and is answered by none of these is still
    refused: unknown support is never assumed.

    Raises:
        AugmentationRequiresSplit, PreprocessingStepUnsupportedGeometry,
            ExportSourceUnreadable, AugmentationDonorsInsufficient,
            AugmentationTracksUnsupported: from ``transform_manifest``.
        PreprocessingDriverNotFound: a step's kind has no installed driver,
            or the registry declares none for its operation.
        AugmentationIncompatible: any other refusal.
    """
    refused = resolution.refusals()
    if not refused:
        return
    transform_manifest(handed, recipe, assignment)
    if ReasonCode.DRIVER_UNAVAILABLE in resolution.reasons():
        if drivers is not None:
            for step in recipe.steps:
                driver_for(drivers, step.kind)
        undriven = next(one for one in refused if ReasonCode.DRIVER_UNAVAILABLE in one.reasons)
        raise PreprocessingDriverNotFound(undriven.message, installed=tuple(sorted(drivers or {})))
    raise incompatible(refused)


def _workspace_write_faults(owned_by_workspace: bool) -> AbstractContextManager[None]:
    """Name a full or refused disk only for a destination inside the workspace.

    A destination the caller chose is the caller's own disk and permissions, and
    saying "the workspace's exports directory" about it would be wrong.
    """
    if owned_by_workspace:
        return storage_faults("writing the export", "exports directory")
    return nullcontext()


_RESERVE_ATTEMPTS: Final = 3


def _reserve_destination(dest: Path, owned_by_workspace: bool) -> tuple[bool, DirectoryReservation]:
    """Create ``dest`` if missing and reserve it, refusing one another export holds.

    Returns whether this call created it. The reservation, not the earlier check,
    is what makes the output this export's: two exports to one directory, or to
    two directories one inside the other, in one process or two, cannot both hold
    it, so the one that finds it held writes nothing. A directory removed or
    replaced while it was being reserved is created and reserved again.
    """
    for _ in range(_RESERVE_ATTEMPTS):
        try:
            dest.mkdir(parents=True)
            created = True
        except FileExistsError:
            created = False
        except OSError as exc:
            if owned_by_workspace and (
                fault := translate(exc, "creating the export", "exports directory")
            ):
                raise fault from exc
            raise ExportDestinationRefused(
                f"cannot create the export directory {dest}: {exc.strerror or exc}"
            ) from exc
        try:
            return created, reserve(dest)
        except DirectoryInUse as exc:
            raise ExportDestinationRefused(
                f"another export is writing into {dest}; wait for it to finish, "
                f"or choose another directory"
            ) from exc
        except FileNotFoundError as exc:
            if dest.is_symlink():
                raise ExportDestinationRefused(
                    f"cannot create the export directory {dest}: it is a link to nothing"
                ) from exc
            continue
        except OSError as exc:
            raise ExportDestinationRefused(
                f"cannot reserve the export directory {dest}: {exc.strerror or exc}"
            ) from exc
    raise ExportDestinationRefused(f"{dest} kept disappearing while it was being reserved")


def _claimed(dest: Path, *, refuse_occupied: bool) -> frozenset[Path]:
    """What is in a reserved ``dest`` before this export writes, which its cleanup keeps.

    Checked again under the reservation: an export that finished between the
    destination check and the reservation left files the check never saw.
    """
    try:
        existing = frozenset(dest.rglob("*"))
    except OSError as exc:
        raise ExportDestinationRefused(
            f"cannot read the export directory {dest}: {exc.strerror or exc}"
        ) from exc
    if existing and refuse_occupied:
        raise ExportDestinationNotEmpty(
            f"{dest} is not empty; choose an empty directory, or re-run with "
            f"allow_non_empty to write beside what is there"
        )
    return existing


def _discard_new_output(dest: Path, existing: frozenset[Path], created: bool) -> None:
    """Remove what a failed export wrote into ``dest``, leaving what was there before.

    Best effort: a path that cannot be removed is logged and skipped, so the
    failure being cleaned up after is never replaced by the cleanup's own.
    """
    if created:
        shutil.rmtree(dest, ignore_errors=True)
        return
    try:
        written = sorted(dest.rglob("*"), reverse=True)
    except OSError:
        _logger.warning("could not list %s to remove a failed export", dest, exc_info=True)
        return
    for path in written:
        if path in existing:
            continue
        try:
            if path.is_dir() and not path.is_symlink():
                path.rmdir()
            else:
                path.unlink(missing_ok=True)
        except OSError:
            _logger.warning("could not remove %s after a failed export", path, exc_info=True)


ExportCheckpoint = Callable[[int, int], None]


class ExportInterrupted(Exception):
    """Raised by an export's checkpoint to stop it; the output is discarded."""


def _checkpointed(
    read: ContentReader,
    checkpoint: ExportCheckpoint,
    total: int,
    uncounted: frozenset[str] = frozenset(),
) -> ContentReader:
    seen: set[str] = set()

    def counted(key: str) -> BinaryIO:
        if key in uncounted:
            return read(key)
        checkpoint(len(seen), total)
        seen.add(key)
        return read(key)

    return counted


def _hand_over(
    exporter: Exporter,
    release: Release,
    manifest: Manifest,
    dest: Path,
    content: ContentReader,
    assignment: SplitAssignment | None,
) -> None:
    """Call the plugin, with ``assignment`` when its ``export`` takes the keyword."""
    if _accepts_assignment(exporter):
        exporter.export(release, manifest, dest, content=content, assignment=assignment)
    else:
        legacy: Callable[..., None] = exporter.export
        legacy(release, manifest, dest, content=content)


def _accepts_assignment(exporter: Exporter) -> bool:
    try:
        parameters = inspect.signature(exporter.export).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(
        parameter.name == "assignment" or parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in parameters
    )


def transformed_bytes(
    spec: RecipeSpec,
    drivers: Mapping[str, PreprocessingDriver],
    source: bytes,
    *,
    content_hash: str,
    variant: int,
    showcase: bool = False,
    plan: VariantPlan | None = None,
    donors: Callable[[str], bytes] | None = None,
) -> bytes:
    """One image through the recipe's steps, for one variant.

    The resize step runs for every variant; augmentation steps run for
    variants ``1..n`` only, each applying its draw from the variant's
    :func:`sample_plan` — the plan ``transform_manifest`` moved the labels by,
    so the pixels land where the labels are. Shared by the export seam and the
    preview, which is what makes a preview show what an export will write.
    ``showcase`` samples the plan from ``SHOWCASE_SEED`` instead, the preview's
    way of showing each step at its declared strength; an export never sets it.
    ``plan`` is that plan as the transform carried it on the variant's file,
    which a recipe holding a step that reads labels must pass: the pixels
    never see a label, only the plan sampled from them. ``donors`` reads a
    source image's bytes by content hash, for a plan that composes the images
    its snapshot names; each goes through the recipe's resize before the step.

    Raises:
        PreprocessingDriverNotFound: no driver in ``drivers`` applies a step,
            or the one applying a composing step takes no donor images.
    """
    return _run(
        spec,
        drivers,
        source,
        content_hash=content_hash,
        variant=variant,
        showcase=showcase,
        plan=plan,
        donors=donors,
    ).image


@dataclass(frozen=True)
class _Transformed:
    """One image through the recipe, and what ran over it: the report's record of the run."""

    image: bytes
    plan: VariantPlan | None
    applied: tuple[tuple[int, str, PreprocessingDriver], ...]
    skipped: tuple[tuple[int, StepSkipReason], ...]


def _run(
    spec: RecipeSpec,
    drivers: Mapping[str, PreprocessingDriver],
    source: bytes,
    *,
    content_hash: str,
    variant: int,
    showcase: bool = False,
    plan: VariantPlan | None = None,
    donors: Callable[[str], bytes] | None = None,
) -> _Transformed:
    """:func:`transformed_bytes`, keeping the plan, the drivers and the steps skipped.

    Raises:
        PreprocessingDriverNotFound: no driver in ``drivers`` applies a step,
            or the one applying a composing step takes no donor images.
    """
    spec_hash = recipe_hash(spec)
    if variant > 0 and plan is None:
        plan = sample_plan(
            spec,
            content_hash=content_hash,
            variant=variant,
            showcase=showcase,
            spec_hash=spec_hash,
        )
    elif variant == 0:
        plan = None
    if plan is not None:
        seed = plan.seed()
    else:
        seed = SHOWCASE_SEED if showcase else variant_seed(spec_hash, content_hash, variant)
    image = source
    applied: list[tuple[int, str, PreprocessingDriver]] = []
    skipped: list[tuple[int, StepSkipReason]] = []
    resized: list[tuple[ResizeStep, PreprocessingDriver]] = []
    for index, step in enumerate(spec.steps):
        if isinstance(step, ResizeStep):
            driver = driver_for(drivers, step.kind)
            image = driver.apply(step, image, seed=seed, variant=variant)
            resized.append((step, driver))
        elif plan is not None:
            driver = driver_for(drivers, step.kind)
            if step.operation.reads_donors:
                image = _composed(step, driver, image, plan, seed, drivers, resized, donors)
            elif accepts_draw(driver):
                draw = plan.draw_for(step)
                image = driver.apply(step, image, seed=seed, variant=variant, draw=draw)
            else:
                image = driver.apply(step, image, seed=seed, variant=variant)
        else:
            skipped.append((index, StepSkipReason.BASE_IMAGE))
            continue
        applied.append((index, step.kind, driver))
    return _Transformed(image, plan, tuple(applied), tuple(skipped))


def _composed(
    step: AugmentStep,
    driver: PreprocessingDriver,
    image: bytes,
    plan: VariantPlan,
    seed: bytes,
    drivers: Mapping[str, PreprocessingDriver],
    resized: Sequence[tuple[ResizeStep, PreprocessingDriver]],
    donors: Callable[[str], bytes] | None,
) -> bytes:
    """``image`` with the donors its plan names composed in, each through the same resize.

    Raises:
        PreprocessingDriverNotFound: ``driver`` takes no donor images.
    """
    if not accepts_donors(driver):
        raise PreprocessingDriverNotFound(
            f"the installed {step.kind} driver {driver_name(driver)} cannot apply {step.name}: "
            "its apply takes no donor images; install a driver that does",
            installed=tuple(sorted(drivers)),
        )
    if plan.mosaic is None or donors is None:
        raise ValueError(f"{step.name} composes donor images, and none were given to read")
    pictures: list[bytes] = []
    for donor in plan.mosaic.donors:
        picture = donors(donor.content_hash)
        for resize, resizer in resized:
            picture = resizer.apply(resize, picture, seed=seed, variant=plan.variant)
        pictures.append(picture)
    compose = cast(Callable[..., bytes], driver.apply)
    draw = {"draw": plan.draw_for(step)} if accepts_draw(driver) else {}
    return compose(step, image, seed=seed, variant=plan.variant, donors=tuple(pictures), **draw)


@dataclass(frozen=True)
class _Produced:
    """What one read through the content reader handed the plugin.

    Never the bytes: a reader lives for the whole export and records every
    read, so holding the output here would hold all of it in memory. Under a
    recipe ``ran`` is set and the rest is what the report needs of the run.
    """

    source_content_hash: str
    variant: int
    exported_sha256: str | None
    ran: bool = False
    plan: ExportPlan | None = None
    objects: str | None = None
    mosaic: str | None = None
    applied: tuple[int, ...] = ()
    skipped: tuple[tuple[int, StepSkipReason], ...] = ()


class _CarriedDepth(NamedTuple):
    """What a carried depth map is worked out from: its source map, the recipe and the plan."""

    source: str
    spec: RecipeSpec
    plan: VariantPlan | None


class _RecordingReader:
    """The reader a plugin lays images out with, composed for exactly one export.

    Closed over the manifest so the refusal can name the *asset* rather than the
    hash a plugin happened to ask for — a caller who never saw a content hash
    cannot act on one. Built here rather than handing the blob store over
    because a format plugin has no business writing into the content store; see
    :data:`~visionset.kernel.ports.ContentReader`.

    Without a recipe the handle is the blob store's own and is **not** closed
    here: a plugin streaming a large image into a file wants the stream. Under
    a recipe every key resolves through :func:`transformed_bytes` — a base
    image under its source hash, a variant under ``<hash>-aug<k>`` — and the
    bytes are held in memory, because a driver returns bytes. A composed
    variant reads its donors' blobs too, and its plan records all four sources.

    Every read is recorded, so the result can count the images the plugin took
    and, under a recipe, trace each written file to its source.
    """

    def __init__(self, manifest: Manifest, blobs: BlobStore) -> None:
        self._subjects = {asset.content_hash: _asset_subject(asset) for asset in manifest.assets}
        self.depths = frozenset(
            asset.depth.content_hash for asset in manifest.assets if asset.depth is not None
        )
        self._subjects.update(
            {
                asset.depth.content_hash: f"the depth map of {_asset_subject(asset)}"
                for asset in manifest.assets
                if asset.depth is not None
            }
        )
        self._asset_ids: dict[str, list[UUID]] = {}
        for asset in manifest.assets:
            self._asset_ids.setdefault(asset.content_hash, []).append(asset.asset_id)
        self._carried: dict[str, _CarriedDepth] = {}
        self._blobs = blobs
        self._spec: RecipeSpec | None = None
        self._drivers: Mapping[str, PreprocessingDriver] = {}
        self._produced: dict[str, _Produced] = {}
        self._applied_by: dict[str, ExportDriver] = {}
        self._plans: Mapping[str, VariantPlan] = {}

    def transform(
        self,
        spec: RecipeSpec,
        drivers: Mapping[str, PreprocessingDriver],
        plans: Mapping[str, VariantPlan] | None = None,
    ) -> None:
        """Resolve every key through ``spec``, each variant by the plan its file carries."""
        self._spec = spec
        self._drivers = drivers
        self._plans = {} if plans is None else plans

    def carry_depths(
        self, manifest: Manifest, view: TransformedView, spec: RecipeSpec
    ) -> dict[str, ManifestDepth]:
        """Each written file's depth map through ``spec``, by the file's key.

        A carried map is named by the sha256 of its stored bytes and read back
        under that name, worked out again from its source map and its plan
        rather than held, so an export holds one map at a time. A file whose
        asset has no map, or whose recipe drops it, is left out.

        Raises:
            ExportSourceUnreadable: a source map is not in the blob store.
        """
        held = {asset.asset_id: asset.depth for asset in manifest.assets}
        carried: dict[str, ManifestDepth] = {}
        last: tuple[str, DepthRaster] | None = None
        for file in view.files:
            source = held.get(file.asset_id)
            if source is None:
                continue
            if last is None or last[0] != source.content_hash:
                with self._open(source.content_hash) as stream:
                    last = (source.content_hash, read_depth(stream))
            raster = depth_carried(last[1], spec, file.plan)
            if raster is None:
                continue
            name = sha256_hex(encode_depth(raster))
            self._carried[name] = _CarriedDepth(source.content_hash, spec, file.plan)
            carried[file.key] = ManifestDepth(
                content_hash=name,
                valid_pixel_count=raster.valid_pixel_count,
                min_depth_m=raster.min_depth_m,
                max_depth_m=raster.max_depth_m,
                source=source.source,
            )
        self.depths = self.depths | frozenset(self._carried)
        return carried

    def read(self, key: str) -> BinaryIO:
        carried = self._carried.get(key)
        if carried is not None:
            with self._open(carried.source) as stream:
                raster = depth_carried(read_depth(stream), carried.spec, carried.plan)
            assert raster is not None, "a carried depth map was carried once already"
            return BytesIO(encode_depth(raster))
        if key in self.depths:
            return self._open(key)
        source_hash, variant = source_of_content_hash(key)
        if self._spec is None:
            self._produced[key] = _Produced(source_hash, variant, None)
            return self._open(source_hash)
        with self._open(source_hash) as stream:
            source = stream.read()
        run = _run(
            self._spec,
            self._drivers,
            source,
            content_hash=source_hash,
            variant=variant,
            plan=self._plans.get(key) if variant > 0 else None,
            donors=self._read_whole,
        )
        for _, kind, driver in run.applied:
            if kind not in self._applied_by:
                self._applied_by[kind] = ExportDriver(
                    step_kind=kind, name=driver_name(driver), version=driver_version(driver)
                )
        self._produced[key] = _Produced(
            source_hash,
            variant,
            sha256_hex(run.image),
            ran=True,
            plan=None
            if run.plan is None
            else ExportPlan(
                content_hash=source_hash,
                variant=variant,
                objects=run.plan.objects,
                mosaic=run.plan.mosaic,
                draws=run.plan.draws,
            ),
            applied=tuple(index for index, _, _ in run.applied),
            skipped=run.skipped,
            objects=None
            if run.plan is None or run.plan.objects is None
            else run.plan.objects.digest(),
            mosaic=None
            if run.plan is None or run.plan.mosaic is None
            else run.plan.mosaic.digest(),
        )
        return BytesIO(run.image)

    def _read_whole(self, content_hash: str) -> bytes:
        with self._open(content_hash) as stream:
            return stream.read()

    def _open(self, content_hash: str) -> BinaryIO:
        try:
            return self._blobs.get(content_hash)
        except FileNotFoundError as exc:
            named = self._subjects.get(content_hash, f"content {content_hash}")
            raise ExportSourceUnreadable(
                f"{named} is not in the blob store; verify the release and restore it"
            ) from exc

    def read_sources(self) -> list[str]:
        """The source hash of every distinct key read, once per key."""
        return [one.source_content_hash for one in self._produced.values()]

    def read_count(self, *, variant: int | None) -> int:
        """How many distinct keys were read: all of them, or one variant's."""
        return sum(
            1 for one in self._produced.values() if variant is None or one.variant == variant
        )

    def mapping(self, dest: Path, written: list[Path]) -> tuple[ExportFileMapping, ...]:
        """Each read traced to the file it landed in, by name and then by digest.

        Every built-in format names an image after the key it read it under,
        so the stem is the first match; a plugin naming files its own way is
        found by hashing what it wrote. A read no file matches — a plugin
        that read and did not write — is left out rather than guessed.
        """
        rows: dict[str, ExportFileMapping] = {}
        by_stem: dict[str, list[Path]] = {}
        for path in written:
            by_stem.setdefault(path.stem, []).append(path)
        claimed: set[Path] = set()
        unmatched: dict[str, _Produced] = {}
        for key, produced in self._produced.items():
            if produced.exported_sha256 is None:
                continue
            # A label file shares the image's stem, so the stem alone is
            # ambiguous; the digest says which sibling holds the pixels.
            match = next(
                (
                    candidate
                    for candidate in by_stem.get(key, ())
                    if sha256_hex(candidate.read_bytes()) == produced.exported_sha256
                ),
                None,
            )
            if match is not None:
                rows[key] = _mapping_row(dest, match, produced)
                claimed.add(match)
            else:
                unmatched[produced.exported_sha256] = produced
        if unmatched:
            for path in written:
                if path in claimed:
                    continue
                digest = sha256_hex(path.read_bytes())
                if digest in unmatched:
                    produced = unmatched.pop(digest)
                    rows[_key_of(produced)] = _mapping_row(dest, path, produced)
        return tuple(rows[key] for key in sorted(rows))

    def _runs(self, keys: Collection[str]) -> list[_Produced]:
        return [run for key in keys if (run := self._produced[key]).ran]

    def plans(self, keys: Collection[str]) -> tuple[ExportPlan, ...]:
        """The plan each written variant was transformed by, by source hash, then variant.

        Numeric on the variant, unlike ``mapping``'s key order, where ``-aug10``
        sorts before ``-aug2``.
        """
        plans = [run.plan for run in self._runs(keys) if run.plan is not None]
        return tuple(sorted(plans, key=plan_order))

    def sources(
        self, keys: Collection[str], counts: Mapping[UUID, int] | None = None
    ) -> tuple[ExportSource, ...]:
        """The manifest assets behind every source hash the written keys read.

        ``counts`` is a balance's variants per asset, recorded per source as the
        most any of its assets got; ``None`` when the recipe does not balance.
        """
        hashes = sorted({self._produced[key].source_content_hash for key in keys})
        sources: list[ExportSource] = []
        for content_hash in hashes:
            asset_ids = tuple(sorted(self._asset_ids.get(content_hash, ()), key=str))
            sources.append(
                ExportSource(
                    content_hash=content_hash,
                    asset_ids=asset_ids,
                    variants=None
                    if counts is None
                    else max((counts.get(one, 0) for one in asset_ids), default=0),
                )
            )
        return tuple(sources)

    def drivers(self, keys: Collection[str]) -> tuple[ExportDriver, ...]:
        """The driver that applied each step kind over the written keys."""
        spec = self._spec
        if spec is None:
            return ()
        kinds = {spec.steps[index].kind for run in self._runs(keys) for index in run.applied}
        return tuple(self._applied_by[kind] for kind in sorted(kinds))

    def steps(self, spec: RecipeSpec, keys: Collection[str]) -> tuple[ExportStepOutcome, ...]:
        """What each recipe step ran over among the written keys, and what it skipped."""
        runs = self._runs(keys)
        outcomes: list[ExportStepOutcome] = []
        for index, step in enumerate(spec.steps):
            skipped: dict[StepSkipReason, int] = {}
            for run in runs:
                for at, reason in run.skipped:
                    if at == index:
                        skipped[reason] = skipped.get(reason, 0) + 1
            outcomes.append(
                ExportStepOutcome(
                    index=index,
                    kind=step.kind,
                    name=step.name,
                    version=step.version if isinstance(step, AugmentStep) else None,
                    applied=sum(1 for run in runs if index in run.applied),
                    skipped=tuple(
                        ExportStepSkip(reason=reason, images=count)
                        for reason, count in sorted(skipped.items())
                    ),
                )
            )
        return tuple(outcomes)


#: A one-pixel PNG: what a plugin reads in an assessment's dry run, in place of
#: the transformed bytes an export would hand it.
_STAND_IN_IMAGE: Final = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x00\x00"
    b"\x00\x00:~\x9bU\x00\x00\x00\nIDATx\xdac`\x00\x00\x00\x02\x00\x01\xe5'\xde\xfc\x00"
    b"\x00\x00\x00IEND\xaeB`\x82"
)


class _DryReader(_RecordingReader):
    """A recording reader that opens no blob: every key reads as :data:`_STAND_IN_IMAGE`."""

    def __init__(self) -> None:
        self._produced = {}
        self._carried = {}
        self.depths = frozenset()

    def read(self, key: str) -> BinaryIO:
        source_hash, variant = source_of_content_hash(key)
        self._produced[key] = _Produced(source_hash, variant, None)
        return BytesIO(_STAND_IN_IMAGE)


def _key_of(produced: _Produced) -> str:
    return variant_content_hash(
        produced.source_content_hash, produced.variant, produced.objects, produced.mosaic
    )


def _mapping_row(dest: Path, path: Path, produced: _Produced) -> ExportFileMapping:
    assert produced.exported_sha256 is not None
    return ExportFileMapping(
        file=path.relative_to(dest).as_posix(),
        source_content_hash=produced.source_content_hash,
        exported_sha256=produced.exported_sha256,
        variant=produced.variant,
        objects=produced.objects,
        mosaic=produced.mosaic,
    )


def _annotation_counts(handed: Manifest, view: TransformedView | None) -> tuple[int, int]:
    """Labels handed to the plugin, split into the release's own and the augmented."""
    if view is None:
        return handed.annotation_count, 0
    source = sum(len(file.annotations) for file in view.files if file.variant == 0)
    return source, sum(len(file.annotations) for file in view.files if file.variant > 0)


def _asset_subject(asset: ManifestAsset) -> str:
    return f"asset {asset.asset_id} ({asset.content_hash})"


#: Where the report lands inside an export directory.
#:
#: A fixed name at the root, because the report is *attached to the export
#: output* and the output is a directory a format lays out however it likes.
#: A dotfile would be invisible to the archive a caller downloads, and a
#: name derived from the format would be one more thing two exporters could
#: spell differently.
EXPORT_REPORT_FILENAME: Final = "visionset-export-report.json"


def export_environment(drivers: Mapping[str, PreprocessingDriver]) -> ExportEnvironment:
    """The codec and the installed drivers, as a report records them, for a replay."""
    return ExportEnvironment(
        pillow_version=PILLOW_VERSION,
        drivers=tuple(
            ExportDriver(step_kind=kind, name=driver_name(driver), version=driver_version(driver))
            for kind, driver in sorted(drivers.items())
        ),
    )


def replay_report(raw: str | bytes, drivers: Mapping[str, PreprocessingDriver]) -> ReplayResult:
    """Read an export report of any version and replay it against the installed ``drivers``.

    :func:`~visionset.kernel.domain.read_export_report` and then
    :func:`~visionset.kernel.domain.replay_export_report` under
    :func:`export_environment`: every recorded plan re-derived from the report's
    own spec, and the codec and drivers compared with the ones that wrote it.
    Plans only, never bytes; see the replay's own description.

    Raises:
        ExportReportVersionUnsupported: the report is newer than this build reads.
        ExportReportUnreadable: the bytes are not an export report.
    """
    return replay_export_report(read_export_report(raw), export_environment(drivers))


def _write_report(
    dest: Path, compatibility: ExportCompatibility, preprocessing: ExportPreprocessing | None
) -> None:
    """Put the report in the output, after the plugin has written its own files.

    After, and not before: a plugin that clears its own subdirectory would
    otherwise take it with it, and this is the one file the *kernel* promises is
    there. It is also why the name is at the root rather than beside anything a
    format arranges.

    ``sort_keys`` for the reason ``canonical_bytes`` uses it: two exports of one
    release must produce identical bytes, and a dict's iteration order is not
    something to leave to chance in a file somebody will diff.

    ``preprocessing`` is one more key beside the compatibility document —
    ``null`` for an export that applied no recipe, so the key is always there
    to read — and ``report_version`` says which fields a reader may expect;
    :func:`~visionset.kernel.domain.read_export_report` reads every version.
    """
    report = ExportReport.written(compatibility, preprocessing)
    dest.joinpath(EXPORT_REPORT_FILENAME).write_text(
        # The compatibility keys are aliased by ``document``, so this file stays
        # key-for-key the document ``wire.export_compatibility`` and
        # ``ExportCompatibilityOut`` publish.
        json.dumps(report.document(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


class _Weighed(NamedTuple):
    """The report, the labels it counts as written, and the assets it counts as left out."""

    report: ExportCompatibility
    written: frozenset[UUID]
    left_out: frozenset[UUID]


def _compatibility(
    release: Release,
    manifest: Manifest,
    exporter: Exporter,
    target: ExportTarget | None = None,
    *,
    cropping: _Cropping | None = None,
    excused: frozenset[UUID] = frozenset(),
    recipe: RecipeSpec | None = None,
    view: TransformedView | None = None,
) -> ExportCompatibility:
    """The report of :func:`_weighed`."""
    return _weighed(
        release,
        manifest,
        exporter,
        target,
        cropping=cropping,
        excused=excused,
        recipe=recipe,
        view=view,
    ).report


def _weighed(
    release: Release,
    manifest: Manifest,
    exporter: Exporter,
    target: ExportTarget | None = None,
    *,
    cropping: _Cropping | None = None,
    excused: frozenset[UUID] = frozenset(),
    recipe: RecipeSpec | None = None,
    view: TransformedView | None = None,
) -> _Weighed:
    """Judge one manifest against one format's declared capabilities.

    Pure, and takes the manifest rather than reading one, so the two callers —
    :meth:`ReleaseService.check_export` and :meth:`ReleaseService.export` —
    cannot disagree about what a release contains.

    **Three outcomes, not two.** Each class *and geometry* is written whole,
    written reduced, or not written, read off the format's two declared geometry
    sets. With only a boolean, this would count a converted polygon as an absent
    one while the YOLO and VOC exporters wrote it as a box — the report and the
    output disagreeing about the same annotations, neither wrong on its own terms.
    Per geometry rather than per class for the same kind of reason: a class
    accepting both boxes and polygons has two answers under a boxes-only format,
    and a row that carried one of them would misdescribe the other.
    ``excluded_annotations`` counts what disappears and
    ``degraded_annotations`` counts what survives coarser; ``compatible`` is false
    for either, so nothing about consent moved.

    **Modality first, from the snapshot.** A :class:`ManifestAsset` records
    its modality (manifest version 5), and an asset whose modality the format
    does not declare in ``supported_modalities`` is absent from the output
    whole: it is counted in ``dropped_modalities`` and in the excluded totals,
    and its labels are left out of the per-class rows, which judge only what
    reaches the format. Never read off the live ``Asset``, so the report stays
    a function of the release alone.

    **A target narrows the format.** Given one, a geometry the format writes
    whole but the target's task set does not accept is reported dropped, and
    consent for it rides on ``allow_lossy`` like every other loss. A geometry
    no annotation can carry today is never a row, with or without a target:
    a target listing pose is describing a trainer, not a loss.

    **A solitary geometry is dropped when it has company.** An exporter may
    declare ``solitary_geometries`` — written only when the export carries no
    other geometry, the way a YOLO dialect writes tags as a class tree but has
    no place for one beside a box. When anything else reaches the output, those
    rows are reported dropped, because that is what the plugin does.

    **A cropping resize loses labels one by one.** Given ``cropping``, a label
    the crop cut away counts as dropped and one it cut down as degraded,
    unless the format already loses it more. Those labels leave their
    ``(class, geometry)`` row for rows of their own — one ``dropped``, one
    ``degraded`` — naming the crop in ``cropped_by``, so every row's count is
    the labels that meet its status and no more. A label the crop cut away
    is not company for a solitary geometry: the plugin never sees it.

    **A tracked-only format drops what no track observes.** An exporter may
    declare ``tracked_only``, the way a MOT sequence writes a box only as an
    observation of a track. A label it would otherwise write that no released
    track observes leaves its row for a ``dropped`` row of its own, unless the
    crop already drops it.

    **A label can be left out though its geometry is written.** An exporter may
    name such labels with ``drops_in``, the way a boxes format has no box for a
    polygon with no height. Each leaves its row for a ``dropped`` row of its own,
    and is not company for a solitary geometry: the plugin never sees it
    (:func:`_handed`).

    **A tags-only export of a solitary tag is a class tree.** An asset with
    no tag written has no directory to land in, and is counted in
    ``untagged_assets``.

    **A single-tag format keeps one tag per asset.** An exporter may declare
    ``single_tag``, the way a class-directory tree files each picture under one
    class. The tags :func:`single_tag` does not keep leave their row for a
    ``dropped`` row of their own, and an asset with no tag to keep is counted
    in ``untagged_assets``: it is not written at all.

    ``excused`` are the assets a class selection took a label from: one left
    with no tag by the selection alone is a request, not a loss, so it is not
    counted in ``untagged_assets``, though it is not written either.

    **A depth map is a facet, whatever the format's ``lossy``.** A release
    holding one reports ``depth`` uncarried when the format writes none, or
    when ``recipe`` holds a step whose depth rule drops the map from its
    variants; and ``depth_precision`` when the format quantises it. Both ask
    consent. A recipe that carries every map, nearest-neighbour, says so in a
    note and asks nothing, as no distance it writes was not measured.

    **A transcription is a facet too, whatever the format's ``lossy`` or ``loses``.**
    A written label of a class that designates text reports ``transcription``
    uncarried unless the exporter declares ``writes_text``, and that asks consent.
    An exporter declaring ``keeps_text_attributes`` writes every string and boolean
    attribute whole and reads it back, so the string survives and only the class's
    text designation does not: that is a note, and asks nothing.
    """
    writes = supported_modalities_of(exporter)
    unopenable = [asset for asset in manifest.assets if asset.modality not in writes]
    dropped_modalities = tuple(
        ModalityCompatibility(
            modality=modality,
            assets=len(of_modality),
            annotations=sum(len(asset.annotations) for asset in of_modality),
            reason=(
                f"{exporter.format_name} does not write {modality} assets, so "
                f"{len(of_modality)} of them are left out with every label on them"
            ),
        )
        for modality in sorted({asset.modality for asset in unopenable})
        for of_modality in [[asset for asset in unopenable if asset.modality == modality]]
    )
    manifest = _openable(manifest, exporter)

    # Keyed by class *and* geometry: a class accepting both boxes and polygons
    # gets one row per shape, because a boxes-only format writes one whole and
    # reduces the other and a single row could only say one of those. Seeded from
    # the declared classes so a class nobody used still appears, at zero.
    per_shape: dict[tuple[str, GeometryType], tuple[int, set[UUID]]] = {}
    cut: dict[tuple[str, GeometryType, ClassExportStatus], tuple[int, set[UUID]]] = {}
    for declared in manifest.classes:
        for geometry in declared.geometries:
            if geometry in IMPLEMENTED_GEOMETRIES:
                per_shape[(declared.name, geometry)] = (0, set())

    untracked = _untracked(manifest, exporter)
    untracked_rows: dict[tuple[str, GeometryType], tuple[int, set[UUID]]] = {}
    textless = _textless(manifest, exporter)
    textless_rows: dict[tuple[str, GeometryType], tuple[int, set[UUID]]] = {}
    skipped = _skipped(manifest, exporter)
    skipped_rows: dict[tuple[str, GeometryType], tuple[int, set[UUID]]] = {}
    reshaped = _reshaped(manifest, exporter)
    reshaped_rows: dict[tuple[str, GeometryType], tuple[int, set[UUID]]] = {}
    surplus, untagged = _single_tagged(manifest, exporter, target)
    surplus_rows: dict[tuple[str, GeometryType], tuple[int, set[UUID]]] = {}
    solitary: frozenset[GeometryType] = getattr(exporter, "solitary_geometries", frozenset())
    crowded = any(
        GeometryType(annotation.geometry.type) not in solitary
        and _status_of(GeometryType(annotation.geometry.type), exporter, target)
        is not ClassExportStatus.DROPPED
        and _crop_status(cropping, annotation.id) is not ClassExportStatus.DROPPED
        and annotation.id not in untracked
        and annotation.id not in textless
        and annotation.id not in surplus
        and annotation.id not in skipped
        for asset in manifest.assets
        for annotation in asset.annotations
    )

    def status_of(geometry: GeometryType) -> ClassExportStatus:
        if crowded and geometry in solitary:
            return ClassExportStatus.DROPPED
        return _status_of(geometry, exporter, target)

    def reason_for(geometry: GeometryType) -> str | None:
        status = status_of(geometry)
        if crowded and geometry in solitary and status is ClassExportStatus.DROPPED:
            return (
                f"{exporter.format_name} writes a {geometry.value} only when the export "
                f"holds nothing else, so it drops it here"
            )
        return _reason_for(status, geometry, exporter, target)

    counts = {status: 0 for status in ClassExportStatus}
    touched: dict[ClassExportStatus, set[UUID]] = {status: set() for status in ClassExportStatus}
    # The labels the export never writes: a variant copy of one is not the
    # augmentation's loss, because the format, the target or the crop took it.
    unwritten: set[UUID] = set()
    for asset in manifest.assets:
        for annotation in asset.annotations:
            geometry = GeometryType(annotation.geometry.type)
            # Publication rejects new inconsistent manifests, but this report also
            # reads archived or externally supplied manifests. Dropping an
            # undeclared label here would make the report silently wrong.
            status = status_of(geometry)
            crop = _crop_status(cropping, annotation.id)
            if annotation.id in surplus and status is not ClassExportStatus.DROPPED:
                status = ClassExportStatus.DROPPED
                key = (annotation.label_class, geometry)
                count, assets = surplus_rows.get(key, (0, set()))
                surplus_rows[key] = (count + 1, assets | {asset.asset_id})
                per_shape.setdefault(key, (0, set()))
            elif (
                annotation.id in untracked
                and status is not ClassExportStatus.DROPPED
                and crop is not ClassExportStatus.DROPPED
            ):
                status = ClassExportStatus.DROPPED
                key = (annotation.label_class, geometry)
                count, assets = untracked_rows.get(key, (0, set()))
                untracked_rows[key] = (count + 1, assets | {asset.asset_id})
                per_shape.setdefault(key, (0, set()))
            elif (
                annotation.id in textless
                and status is not ClassExportStatus.DROPPED
                and crop is not ClassExportStatus.DROPPED
            ):
                status = ClassExportStatus.DROPPED
                key = (annotation.label_class, geometry)
                count, assets = textless_rows.get(key, (0, set()))
                textless_rows[key] = (count + 1, assets | {asset.asset_id})
                per_shape.setdefault(key, (0, set()))
            elif (
                annotation.id in skipped
                and status is not ClassExportStatus.DROPPED
                and crop is not ClassExportStatus.DROPPED
            ):
                status = ClassExportStatus.DROPPED
                key = (annotation.label_class, geometry)
                count, assets = skipped_rows.get(key, (0, set()))
                skipped_rows[key] = (count + 1, assets | {asset.asset_id})
                per_shape.setdefault(key, (0, set()))
            elif (
                annotation.id in reshaped
                and status is ClassExportStatus.SUPPORTED
                and crop is not ClassExportStatus.DROPPED
            ):
                status = ClassExportStatus.DEGRADED
                key = (annotation.label_class, geometry)
                count, assets = reshaped_rows.get(key, (0, set()))
                reshaped_rows[key] = (count + 1, assets | {asset.asset_id})
                per_shape.setdefault(key, (0, set()))
            elif crop is not None and _LOSS_ORDER[crop] > _LOSS_ORDER[status]:
                status = crop
                cut_key = (annotation.label_class, geometry, crop)
                count, assets = cut.get(cut_key, (0, set()))
                cut[cut_key] = (count + 1, assets | {asset.asset_id})
                per_shape.setdefault((annotation.label_class, geometry), (0, set()))
            else:
                count, assets = per_shape.get((annotation.label_class, geometry), (0, set()))
                per_shape[(annotation.label_class, geometry)] = (
                    count + 1,
                    assets | {asset.asset_id},
                )
            counts[status] += 1
            touched[status].add(asset.asset_id)
            if status is ClassExportStatus.DROPPED:
                unwritten.add(annotation.id)

    augmented_rows = _augmented_rows(manifest, cropping, unwritten)
    for row in (one for rows in augmented_rows.values() for one in rows):
        counts[row.status] += row.annotations
    for status, assets_touched in _augmented_assets(manifest, cropping, unwritten).items():
        touched[status] |= assets_touched
    for key in augmented_rows:
        per_shape.setdefault(key, (0, set()))

    left_out: dict[tuple[str, GeometryType], int] = {}
    for asset in unopenable:
        for annotation in asset.annotations:
            key = (annotation.label_class, GeometryType(annotation.geometry.type))
            left_out[key] = left_out.get(key, 0) + 1

    def row_reason(name: str, geometry: GeometryType, count: int) -> str | None:
        reason = reason_for(geometry)
        elsewhere = left_out.get((name, geometry), 0)
        if reason is None or count or not elsewhere:
            return reason
        return (
            f"{reason}; none reach it here, because its {elsewhere} label(s) are on assets "
            f"{exporter.format_name} does not write, counted under dropped_modalities"
        )

    classes: list[ClassCompatibility] = []
    for (name, geometry), (count, assets) in per_shape.items():
        crop_rows = [
            ClassCompatibility(
                label_class=name,
                geometry=geometry,
                status=crop,
                annotations=cut_count,
                assets=len(cut_assets),
                reason=_crop_reason(cropping, crop, cut_count),
                cropped_by=None if cropping is None else cropping.strategy,
            )
            for crop in (ClassExportStatus.DEGRADED, ClassExportStatus.DROPPED)
            for cut_count, cut_assets in [cut.get((name, geometry, crop), (0, set()))]
            if cut_count
        ]
        dropped_count, dropped_assets = untracked_rows.get((name, geometry), (0, set()))
        if dropped_count:
            crop_rows.insert(
                0,
                ClassCompatibility(
                    label_class=name,
                    geometry=geometry,
                    status=ClassExportStatus.DROPPED,
                    annotations=dropped_count,
                    assets=len(dropped_assets),
                    reason=(
                        f"{exporter.format_name} writes a label only where a track observes "
                        f"it, and drops it here: no track observes these {dropped_count}"
                    ),
                ),
            )
        textless_count, textless_assets = textless_rows.get((name, geometry), (0, set()))
        if textless_count:
            crop_rows.insert(
                0,
                ClassCompatibility(
                    label_class=name,
                    geometry=geometry,
                    status=ClassExportStatus.DROPPED,
                    annotations=textless_count,
                    assets=len(textless_assets),
                    reason=(
                        f"{exporter.format_name} writes a region only of a class that designates "
                        f"a transcription, and drops it here: class {name!r} designates none"
                    ),
                ),
            )
        skipped_count, skipped_assets = skipped_rows.get((name, geometry), (0, set()))
        if skipped_count:
            crop_rows.insert(
                0,
                ClassCompatibility(
                    label_class=name,
                    geometry=geometry,
                    status=ClassExportStatus.DROPPED,
                    annotations=skipped_count,
                    assets=len(skipped_assets),
                    reason=(
                        f"{exporter.format_name} writes a {geometry.value} only where it covers "
                        f"some of its picture, and drops it here: these {skipped_count} have no "
                        "width or no height, or cover no area of the picture"
                    ),
                ),
            )
        reshaped_count, reshaped_assets = reshaped_rows.get((name, geometry), (0, set()))
        if reshaped_count:
            crop_rows.insert(
                0,
                ClassCompatibility(
                    label_class=name,
                    geometry=geometry,
                    status=ClassExportStatus.DEGRADED,
                    annotations=reshaped_count,
                    assets=len(reshaped_assets),
                    reason=(
                        f"{exporter.format_name} writes these {reshaped_count} {geometry.value} "
                        "labels reduced, which the rest of the class's labels are not"
                    ),
                ),
            )
        surplus_count, surplus_assets = surplus_rows.get((name, geometry), (0, set()))
        if surplus_count:
            crop_rows.insert(
                0,
                ClassCompatibility(
                    label_class=name,
                    geometry=geometry,
                    status=ClassExportStatus.DROPPED,
                    annotations=surplus_count,
                    assets=len(surplus_assets),
                    reason=(
                        f"{exporter.format_name} files a picture under one class, the first "
                        f"of its tags by name, and drops these {surplus_count} beside it"
                    ),
                ),
            )
        crop_rows.extend(augmented_rows.get((name, geometry), ()))
        if count or not crop_rows:
            classes.append(
                ClassCompatibility(
                    label_class=name,
                    geometry=geometry,
                    status=status_of(geometry),
                    annotations=count,
                    assets=len(assets),
                    reason=row_reason(name, geometry, count),
                )
            )
        classes.extend(crop_rows)

    if GeometryType.CLASSIFICATION_TAG in solitary and not crowded:
        tagged = {
            asset.asset_id
            for asset in manifest.assets
            for annotation in asset.annotations
            if annotation.geometry.type == GeometryType.CLASSIFICATION_TAG
            and annotation.id not in unwritten
        }
        if tagged:
            untagged |= {one.asset_id for one in manifest.assets if one.asset_id not in tagged}
    untagged_assets = len(untagged - excused)

    dropped = counts[ClassExportStatus.DROPPED] + sum(row.annotations for row in dropped_modalities)
    touched[ClassExportStatus.DROPPED] |= {asset.asset_id for asset in unopenable}
    degraded = counts[ClassExportStatus.DEGRADED]
    compatible = dropped == 0 and degraded == 0 and not dropped_modalities and not untagged_assets
    loses: frozenset[ExportFacet] | None = getattr(exporter, "loses", None)
    written = frozenset(
        annotation.id
        for asset in manifest.assets
        for annotation in asset.annotations
        if annotation.id not in unwritten
    )
    notes_here = getattr(exporter, "notes_in", None)
    notes: tuple[str, ...] = (
        () if notes_here is None else tuple(notes_here(_as_written(manifest, written, view)))
    )
    uncarried: tuple[ExportFacet, ...] = ()
    if exporter.lossy and loses is not None:
        loses_here = getattr(exporter, "loses_in", None)
        if loses_here is not None:
            loses = loses | loses_here(manifest)
        lost = held_facets(manifest, written) & loses
        if ExportFacet.VERTEX_VISIBILITY in lost:
            lost -= {ExportFacet.UNJUDGED_VERTICES}
        uncarried = tuple(sorted(lost))
    depth_lost = _depth_uncarried(manifest, exporter, recipe)
    if depth_lost:
        uncarried = tuple(sorted({*uncarried, *depth_lost}))
    if not getattr(exporter, "writes_text", False) and holds_text(manifest, written):
        if getattr(exporter, "keeps_text_attributes", False):
            notes = (*notes, _TEXT_DESIGNATION_NOTE)
        else:
            uncarried = tuple(sorted({*uncarried, ExportFacet.TRANSCRIPTION}))
    notes = (*notes, *_depth_notes(manifest, exporter, recipe))
    report = ExportCompatibility(
        release_id=release.id,
        format_name=exporter.format_name,
        target=None if target is None else target.name,
        # Degraded counts against `compatible` exactly as dropped does: a polygon
        # arriving as a box has lost its shape, and the caller is asked before
        # that happens rather than told after.
        compatible=compatible,
        format_is_lossy=exporter.lossy,
        consent_required=(
            not compatible
            or any(one not in INFORMATIONAL_FACETS for one in uncarried)
            or (exporter.lossy and loses is None)
        ),
        excluded_annotations=dropped,
        excluded_assets=len(touched[ClassExportStatus.DROPPED]),
        degraded_annotations=degraded,
        degraded_assets=len(touched[ClassExportStatus.DEGRADED]),
        classes=tuple(classes),
        dropped_modalities=dropped_modalities,
        untagged_assets=untagged_assets,
        uncarried=uncarried,
        format_notes=(*getattr(exporter, "export_notes", ()), *notes),
    )
    return _Weighed(report, written, frozenset(untagged))


def _as_written(
    manifest: Manifest, written: frozenset[UUID], view: TransformedView | None
) -> Manifest:
    """The labels an export writes, on the base image a recipe makes of each asset."""
    bases = (
        {} if view is None else {file.asset_id: file for file in view.files if file.variant == 0}
    )
    placed = {UUID(one.id): one.geometry for file in bases.values() for one in file.annotations}
    assets = []
    for asset in manifest.assets:
        base = bases.get(asset.asset_id)
        kept = tuple(
            one if base is None else one.model_copy(update={"geometry": placed[one.id]})
            for one in asset.annotations
            if one.id in written and (base is None or one.id in placed)
        )
        size = {} if base is None else {"width": base.width, "height": base.height}
        assets.append(asset.model_copy(update={"annotations": kept, **size}))
    return manifest_within(manifest, tuple(assets))


def _depth_uncarried(
    manifest: Manifest, exporter: Exporter, recipe: RecipeSpec | None
) -> frozenset[ExportFacet]:
    if not _holds_depth(manifest):
        return frozenset()
    writing = depth_writing_of(exporter)
    if writing is None:
        return frozenset({ExportFacet.DEPTH})
    lost: set[ExportFacet] = set()
    if recipe is not None and depth_dropped_by(recipe):
        lost.add(ExportFacet.DEPTH)
    if writing is DepthWriting.QUANTISED:
        lost.add(ExportFacet.DEPTH_PRECISION)
    return frozenset(lost)


def _depth_notes(
    manifest: Manifest, exporter: Exporter, recipe: RecipeSpec | None
) -> tuple[str, ...]:
    """What a recipe does to the depth maps a format writes, in words."""
    if recipe is None or depth_writing_of(exporter) is None or not _holds_depth(manifest):
        return ()
    notes: list[str] = []
    dropped = depth_dropped_by(recipe)
    if dropped:
        notes.append(
            f"{', '.join(dropped)} cannot carry a depth map, so the recipe's variants are "
            "written without one; the base images keep theirs"
        )
    resampled = depth_resampled_by(recipe)
    if resampled:
        notes.append(
            f"the recipe moves each depth map with its picture ({', '.join(resampled)}), "
            "nearest-neighbour: every distance written is one the map measured, never a blend, "
            "and a pixel the picture leaves bare holds no measurement"
        )
    return tuple(notes)


_TEXT_DESIGNATION_NOTE: Final = (
    "the transcription and legibility are written as ordinary attributes and read back as "
    "such; the class's text designation is not written, so an import makes no text class"
)

_LOSS_ORDER: Final = {
    ClassExportStatus.SUPPORTED: 0,
    ClassExportStatus.DEGRADED: 1,
    ClassExportStatus.DROPPED: 2,
}


def _untracked(manifest: Manifest, exporter: Exporter) -> frozenset[UUID]:
    """The labels no track observes, when the format writes only observed ones."""
    if not getattr(exporter, "tracked_only", False):
        return frozenset()
    observed = {
        observation.annotation_id for track in manifest.tracks for observation in track.observations
    }
    return frozenset(
        annotation.id
        for asset in manifest.assets
        for annotation in asset.annotations
        if annotation.id not in observed
    )


def _textless(manifest: Manifest, exporter: Exporter) -> frozenset[UUID]:
    """The labels of a class designating no transcription, when the format writes only text."""
    if not getattr(exporter, "text_only", False):
        return frozenset()
    designating = {one.name for one in manifest.classes if one.text is not None}
    return frozenset(
        annotation.id
        for asset in manifest.assets
        for annotation in asset.annotations
        if annotation.label_class not in designating
    )


def _unwritable(
    release: Release,
    manifest: Manifest,
    exporter: Exporter,
    target: ExportTarget | None,
    chosen: _Chosen | None,
    *,
    recipe: RecipeSpec | None = None,
    view: TransformedView | None = None,
    cache: AssessmentCache,
) -> str | None:
    """Why the format would refuse to write this export whatever the consent, or ``None``.

    Asked of what the plugin would be handed, a recipe's files included, and kept in ``cache``:
    the answer can cost a pass over every pixel, and a preview asks again for each page.
    """
    refuses = getattr(exporter, "refusal_in", None)
    if refuses is None:
        return None

    def ask() -> DryRun:
        handed = _handed(manifest, exporter, target)
        sentence = refuses(handed if view is None else plugin_manifest(handed, view))
        if sentence is None:
            return DryRun()
        return DryRun(refusal=RecipeRefusal(code="EXPORT_SOURCE_UNREADABLE", message=sentence))

    key = _assessment_key(release, exporter, recipe, target, _selection_of(chosen))
    refusal = cache.get_or_run(("refusal_in", *key), ask).refusal
    return None if refusal is None else refusal.message


def _refused_if(compatibility: ExportCompatibility, refusal: str | None) -> ExportCompatibility:
    if refusal is None:
        return compatibility
    return compatibility.model_copy(update={"consent_required": False, "refusal": refusal})


def _reshaped(manifest: Manifest, exporter: Exporter) -> frozenset[UUID]:
    """The labels a format writes reduced although it supports their geometry, by its own count."""
    reduced = getattr(exporter, "reduces_in", None)
    return frozenset() if reduced is None else frozenset(reduced(manifest))


def _skipped(manifest: Manifest, exporter: Exporter) -> frozenset[UUID]:
    """The labels a format leaves out although it writes their geometry, by its own count."""
    drops = getattr(exporter, "drops_in", None)
    return frozenset() if drops is None else frozenset(drops(manifest))


def _single_tagged(
    manifest: Manifest, exporter: Exporter, target: ExportTarget | None
) -> tuple[frozenset[UUID], set[UUID]]:
    """The tags a single-tag format drops beside the one it keeps, and the assets it leaves out."""
    if not getattr(exporter, "single_tag", False):
        return frozenset(), set()
    if _status_of(GeometryType.CLASSIFICATION_TAG, exporter, target) is ClassExportStatus.DROPPED:
        return frozenset(), {asset.asset_id for asset in manifest.assets}
    surplus: set[UUID] = set()
    untagged: set[UUID] = set()
    for asset in manifest.assets:
        kept, dropped = single_tag(asset.annotations)
        if kept is None:
            untagged.add(asset.asset_id)
        surplus.update(one.id for one in dropped)
    return frozenset(surplus), untagged


def _crop_status(cropping: _Cropping | None, annotation_id: UUID) -> ClassExportStatus | None:
    if cropping is None:
        return None
    if annotation_id in cropping.dropped:
        return ClassExportStatus.DROPPED
    if annotation_id in cropping.clipped:
        return ClassExportStatus.DEGRADED
    return None


def _augmented_losses(
    manifest: Manifest, cropping: _Cropping | None, unwritten: Collection[UUID]
) -> list[tuple[UUID, str, GeometryType, AugmentLoss]]:
    if cropping is None or not cropping.augmented:
        return []
    where = {
        annotation.id: (
            asset.asset_id,
            annotation.label_class,
            GeometryType(annotation.geometry.type),
        )
        for asset in manifest.assets
        for annotation in asset.annotations
    }
    return [
        (*where[loss.annotation_id], loss)
        for loss in cropping.augmented
        if loss.annotation_id in where and loss.annotation_id not in unwritten
    ]


def _augmented_rows(
    manifest: Manifest, cropping: _Cropping | None, unwritten: Collection[UUID]
) -> dict[tuple[str, GeometryType], list[ClassCompatibility]]:
    """Rows per ``(class, geometry)``: the variant copies each augmentation cut, by status."""
    tallies: dict[tuple[str, GeometryType, str, ClassExportStatus], tuple[int, set[UUID]]] = {}
    for asset_id, name, geometry, loss in _augmented_losses(manifest, cropping, unwritten):
        status = ClassExportStatus.DROPPED if loss.dropped else ClassExportStatus.DEGRADED
        key = (name, geometry, loss.op.value, status)
        count, assets = tallies.get(key, (0, set()))
        tallies[key] = (count + 1, assets | {asset_id})
    rows: dict[tuple[str, GeometryType], list[ClassCompatibility]] = {}
    for (name, geometry, op, status), (count, assets) in sorted(
        tallies.items(),
        key=lambda item: (item[0][0], item[0][1].value, item[0][2], _LOSS_ORDER[item[0][3]]),
    ):
        rows.setdefault((name, geometry), []).append(
            ClassCompatibility(
                label_class=name,
                geometry=geometry,
                status=status,
                annotations=count,
                assets=len(assets),
                reason=_augment_reason(op, status, count),
                augmented_by=op,
            )
        )
    return rows


def _augment_reason(op: str, status: ClassExportStatus, count: int) -> str:
    semantics = augment_operation(AugmentOp(op)).semantics
    copies = f"{count} variant {'copy' if count == 1 else 'copies'}"
    if semantics is SemanticEffect.OBSCURES:
        return (
            f"the {op} augmentation hazes {copies} of these, which a class "
            "naming the weather or visibility may not survive"
        )
    if semantics is SemanticEffect.OCCLUDES:
        hidden = "too much of" if status is ClassExportStatus.DROPPED else "part of"
        return f"the {op} augmentation hides {hidden} {copies} of these"
    cut = (
        "off the canvas"
        if status is ClassExportStatus.DROPPED
        else "down to the part on the canvas"
    )
    return f"the {op} augmentation cuts {copies} of these {cut}"


def _augmented_assets(
    manifest: Manifest, cropping: _Cropping | None, unwritten: Collection[UUID]
) -> dict[ClassExportStatus, set[UUID]]:
    touched: dict[ClassExportStatus, set[UUID]] = {}
    for asset_id, _, _, loss in _augmented_losses(manifest, cropping, unwritten):
        status = ClassExportStatus.DROPPED if loss.dropped else ClassExportStatus.DEGRADED
        touched.setdefault(status, set()).add(asset_id)
    return touched


def _crop_reason(cropping: _Cropping | None, status: ClassExportStatus, count: int) -> str:
    strategy = "cropping" if cropping is None else cropping.strategy
    if status is ClassExportStatus.DROPPED:
        return f"the {strategy} resize cuts these {count} off the canvas"
    return f"the {strategy} resize cuts these {count} down to the part on the canvas"


def _openable(manifest: Manifest, exporter: Exporter) -> Manifest:
    """The manifest without the assets whose modality the format cannot open."""
    writes = supported_modalities_of(exporter)
    return manifest.model_copy(
        update={"assets": tuple(asset for asset in manifest.assets if asset.modality in writes)}
    )


def _handed(manifest: Manifest, exporter: Exporter, target: ExportTarget | None) -> Manifest:
    """The manifest an export hands the plugin and runs its recipe over.

    A target narrows it to what the target carries. Without one, only the 3D
    labels the format does not write are taken out: they are reported dropped
    and consented to like any loss, and no pixel-moving step can follow them,
    so leaving them in would refuse a resize for a label the export never
    writes. Every other geometry is the plugin's to drop, as it always was.

    A label the format leaves out (``drops_in``) is never handed over either: a
    recipe that pads or turns could give it an area on the new canvas, and the
    format would then write what the report calls dropped.

    An asset of a modality the format does not open is never handed over: the
    report already counts it dropped, and no plugin is asked to read a scan
    as an image.
    """
    manifest = _openable(manifest, exporter)
    if target is not None:
        handed = carried_by_target(manifest, target)
    else:
        written = exporter.supported_geometries | exporter.degraded_geometries
        handed = _addressed_to(manifest, (IMPLEMENTED_GEOMETRIES - THREE_D) | written)
    skipped = _skipped(handed, exporter)
    if not skipped:
        return handed
    assets = tuple(
        asset.model_copy(
            update={"annotations": tuple(one for one in asset.annotations if one.id not in skipped)}
        )
        for asset in handed.assets
    )
    return manifest_within(handed, assets)


def carried_by_target(manifest: Manifest, target: ExportTarget) -> Manifest:
    """``manifest`` narrowed to the labels ``target`` carries: what an export to it transforms.

    The one narrowing an export and a preview addressed to a target share, so a
    step that reads labels reads the same ones on both.
    """
    return _addressed_to(manifest, target.supported_geometries)


def _addressed_to(manifest: Manifest, carried: frozenset[GeometryType]) -> Manifest:
    """The manifest with every annotation outside ``carried`` removed.

    The classes stay: a class index is the frozen schema's, and a target that
    drops every polygon of a class still has that class in its vocabulary.
    """
    assets = tuple(
        asset.model_copy(
            update={
                "annotations": tuple(
                    one for one in asset.annotations if GeometryType(one.geometry.type) in carried
                )
            }
        )
        for asset in manifest.assets
    )
    return manifest_within(manifest, assets)


def _status_of(
    geometry: GeometryType, exporter: Exporter, target: ExportTarget | None
) -> ClassExportStatus:
    """What this format does with this geometry, from its own two declarations.

    A target, when given, can only take away: a geometry the format writes,
    whole or reduced, is dropped when the target does not carry it, because
    :func:`_handed` never hands it to the plugin.

    ``supported`` wins when a plugin declares a geometry in both sets. They are
    documented as disjoint, and a plugin claiming a geometry is simultaneously
    written whole and written reduced has said something contradictory — but
    resolving it towards the *weaker* claim would report a loss that does not
    happen, which is the mirror of the bug this function was rewritten for.
    """
    written = exporter.supported_geometries | exporter.degraded_geometries
    if target is not None and geometry in written and geometry not in target.supported_geometries:
        return ClassExportStatus.DROPPED
    if geometry in exporter.supported_geometries:
        return ClassExportStatus.SUPPORTED
    if geometry in exporter.degraded_geometries:
        return ClassExportStatus.DEGRADED
    return ClassExportStatus.DROPPED


def _reason_for(
    status: ClassExportStatus,
    geometry: GeometryType,
    exporter: Exporter,
    target: ExportTarget | None = None,
) -> str | None:
    """One sentence saying what happens to this class, or ``None`` if nothing does.

    A degraded reason says the class **is** written and what it costs; a dropped
    one says it is not written. That is the whole reason the two are separate
    values: one string covering both ends up saying "cannot write", which is
    false for half of what it describes.

    The kernel does not know *how* a plugin reduces a geometry — the port
    declares that something is lost, not what the remains look like — so the
    specific sentence is written only when the format's own declarations make it
    inevitable: a format that reduces a shape and can write a box writes the box.
    Anything else gets the honest general sentence rather than a guess, and a
    format wanting to say more says it in its own documentation.
    """
    if status is ClassExportStatus.SUPPORTED:
        return None
    if status is ClassExportStatus.DROPPED:
        written = exporter.supported_geometries | exporter.degraded_geometries
        if target is not None and geometry in written:
            return f"{target.label} does not accept {_a_or_an(geometry)}, so the export drops it"
        return f"{exporter.format_name} cannot place {_a_or_an(geometry)} and drops it"
    if GeometryType.BBOX in exporter.supported_geometries:
        return (
            f"{exporter.format_name} writes {_a_or_an(geometry)} as its bounding box; "
            f"the shape is lost"
        )
    return f"{exporter.format_name} writes {_a_or_an(geometry)} in a reduced form; detail is lost"


def _a_or_an(geometry: GeometryType) -> str:
    article = "an" if geometry.value[0] in "aeiou" else "a"
    return f"{article} {geometry.value}"


def _loss_reason(compatibility: ExportCompatibility) -> str:
    """Why consent is being asked for, in the refusal's own sentence.

    The per-class breakdown is ``check``'s; this is the headline, so the person
    who hits the refusal does not have to run a second command to learn what it
    is about.
    """
    parts = []
    if compatibility.excluded_annotations:
        parts.append(f"{compatibility.excluded_annotations} annotation(s) would be left out")
    if compatibility.degraded_annotations:
        parts.append(f"{compatibility.degraded_annotations} would be reduced")
    if compatibility.untagged_assets:
        parts.append(f"{compatibility.untagged_assets} asset(s) carry no tag and would be left out")
    needing = [one for one in compatibility.uncarried if one not in INFORMATIONAL_FACETS]
    if needing:
        held = ", ".join(one.value.replace("_", " ") for one in needing)
        parts.append(f"its {held} would not be written")
    if not parts:
        parts.append("the format is lossy by declaration")
    return "; ".join(parts)
