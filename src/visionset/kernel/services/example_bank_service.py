# usage: from visionset.kernel.services import ExampleBankService
"""Class example banks: the positive and negative examples a person kept, one bank per class.

The decision is "A class example bank holds references, never copies" in
``docs/content/architecture/decisions/``. A bank is keyed by ``(project,
schema_version, class)`` and persisted in ``class_example_bank_entry``. It holds
at most ``MAX_BANK_POSITIVES`` positive and ``MAX_BANK_NEGATIVES`` negative
entries; adding past either is refused with ``ClassExampleBankFull`` and nothing is evicted.

**Only a person's confirmation makes an example.** A positive is an annotation of the
class and schema version on a frame whose asset a person confirmed and nobody wrote to
since (the embedding service's rule, ``_confirmed``); a frame any job holds
``pre_labeled`` is excluded. A negative is never inferred from a frame without a label:
only a ``NegativeExample`` the caller names is one, on such a frame, for a geometry the
class declares, where no label of the class coincides with it.

**The bank never follows the labels.** Editing or deleting an annotation, or moving its
frame, changes no entry. :meth:`check` reads the bank against the store now and reports
each entry that was edited, deleted, withdrawn or contradicted; :meth:`snapshot` refuses
(``ExampleBankStale``) while any is. Only :meth:`remove` and :meth:`add` change entries,
so refreshing an edited positive is a remove then an add.

A read-modify-write holds the store's write lock and reads after taking it, so two adds
at the limit cannot both succeed. Composition follows ``EmbeddingService``: an open
``WorkspaceService`` and nothing else.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    MAX_BANK_NEGATIVES,
    MAX_BANK_POSITIVES,
    THREE_DIMENSIONAL_GEOMETRIES,
    Annotation,
    AnnotationSchema,
    Asset,
    BankEmbeddingRef,
    EmbeddingModel,
    ExampleBank,
    ExampleBankCheck,
    ExampleBankEntry,
    ExampleChange,
    ExampleChangeKind,
    ExamplePolarity,
    FrameOccurrence,
    GeometryType,
    NegativeExample,
    PositiveExampleRef,
    RegionExtraction,
    annotation_revision,
    bank_entry_order,
    example_bank_revision,
    negative_revision,
    region_embedding_key,
)
from visionset.kernel.errors import (
    AnnotationGeometryOutOfBounds,
    AnnotationNotAtOccurrence,
    AssetNotFound,
    CalibrationMissing,
    CalibrationResolutionMismatch,
    ClassExampleBankFull,
    DisallowedGeometry,
    ExampleBankStale,
    ExampleNotEligible,
    FrameOccurrenceNotFound,
    InvalidAnnotation,
    NegativeExampleContradicted,
    ProjectNotFound,
    SchemaNotFound,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.annotation_service import AnnotationService
from visionset.kernel.services.embedding_service import _confirmed
from visionset.kernel.services.example_service import (
    _change,
    _change_order,
    _contradicted,
    _negative,
    _positive,
    _require_declared,
    _require_negative_geometry,
)
from visionset.kernel.services.workspace_service import WorkspaceService

_NO_REGION_GEOMETRIES = THREE_DIMENSIONAL_GEOMETRIES | {GeometryType.CLASSIFICATION_TAG}


class ExampleBankService:
    """Add, remove, read, check and snapshot the example bank of a class."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._annotations = AnnotationService(workspace)

    def bank(self, project_id: UUID, schema_version: int, label_class: str) -> ExampleBank:
        """The bank as stored, whether or not its evidence still stands; see :meth:`check`.

        An empty bank of a declared class is a bank.

        Raises:
            ProjectNotFound: no such project in this workspace.
            SchemaNotFound: the project has no such schema version.
            LabelClassNotInSchema: that version does not declare the class.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            self._require_bank(uow, project_id, schema_version, label_class)
            return _bank(
                project_id,
                schema_version,
                label_class,
                _held(uow, project_id, schema_version, label_class),
            )

    def add(
        self,
        project_id: UUID,
        schema_version: int,
        label_class: str,
        *,
        positives: Sequence[PositiveExampleRef] = (),
        negatives: Sequence[NegativeExample] = (),
        embedding_model: EmbeddingModel | None = None,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> ExampleBank:
        """Bank the examples named, and return the bank.

        An example the bank already holds is skipped, so adding it again changes
        nothing, revision included; a repeated one counts once. A positive is one per
        annotation: naming one already banked through another occurrence of its asset is
        skipped, and the first named wins. Every new example is
        checked inside the write lock, and the add is refused whole if one is not
        eligible or the bank would pass a limit. With ``embedding_model`` a positive
        records the key of its stored region vector under it and ``extraction``, when
        the store holds one; a negative, a tag and a 3D label have none.

        Raises:
            ProjectNotFound: no such project in this workspace.
            SchemaNotFound: the project has no such schema version.
            LabelClassNotInSchema: that version does not declare the class.
            FrameOccurrenceNotFound: a named occurrence is not in the project.
            AnnotationNotFound: a named annotation is not in this workspace.
            AnnotationNotAtOccurrence: a named annotation sits on another asset, or a track
                observes it at another occurrence.
            ExampleNotEligible: no person's confirmation stands on a frame, or an
                annotation is of another class or schema version.
            DisallowedGeometry: a negative's geometry is not one the class declares.
            InvalidAnnotation: a negative carries a classification tag, or a geometry
                its asset's modality cannot hold.
            AnnotationGeometryOutOfBounds: a negative lies wholly outside its asset.
            CalibrationMissing: a 3D negative has no calibration or scan frame to read it in.
            CalibrationResolutionMismatch: that calibration was measured at another size.
            NegativeExampleContradicted: a negative coincides with a label of the class.
            ClassExampleBankFull: the add would pass ``MAX_BANK_POSITIVES`` or
                ``MAX_BANK_NEGATIVES``.
            AssetNotFound: a frame's asset is gone.
        """
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            self._require_project(uow, project_id)
            self._add(
                uow,
                project_id,
                schema_version,
                label_class,
                positives,
                negatives,
                embedding_model,
                extraction,
            )
            return _bank(
                project_id,
                schema_version,
                label_class,
                _held(uow, project_id, schema_version, label_class),
            )

    def _add(
        self,
        uow: UnitOfWork,
        project_id: UUID,
        schema_version: int,
        label_class: str,
        positives: Sequence[PositiveExampleRef],
        negatives: Sequence[NegativeExample],
        embedding_model: EmbeddingModel | None,
        extraction: RegionExtraction,
    ) -> None:
        schema = _schema(uow, project_id, schema_version)
        declared = _require_declared(schema, label_class)
        held = _held(uow, project_id, schema_version, label_class)
        held_keys = {(one.example.polarity, one.example.key) for one in held}

        banked = {one.example.annotation_id for one in held}
        new_positives: list[PositiveExampleRef] = []
        for ref in positives:
            if ref.annotation_id not in banked:
                banked.add(ref.annotation_id)
                new_positives.append(ref)
        new_negatives: dict[tuple[UUID, str], NegativeExample] = {}
        for negative in negatives:
            key = (
                negative.occurrence_id,
                negative_revision(label_class, schema_version, negative.geometry),
            )
            if (ExamplePolarity.NEGATIVE, key) not in held_keys:
                new_negatives[key] = negative

        occurrences = {
            one: self._occurrence(uow, project_id, one)
            for one in {
                *(ref.occurrence_id for ref in new_positives),
                *(key[0] for key in new_negatives),
            }
        }
        confirmed = _confirmed(uow, [one.asset_id for one in occurrences.values()])
        assets: dict[UUID, Asset] = {}

        entries: list[ExampleBankEntry] = []
        for ref in new_positives:
            occurrence = occurrences[ref.occurrence_id]
            annotation = self._annotations.require_annotation(uow, ref.annotation_id)
            if annotation.asset_id != occurrence.asset_id:
                raise AnnotationNotAtOccurrence(
                    f"annotation {annotation.id} is on asset {annotation.asset_id}, "
                    f"not on occurrence {occurrence.id}'s asset {occurrence.asset_id}"
                )
            observation = uow.observation_of(annotation.id)
            if observation is not None and observation.occurrence_id != occurrence.id:
                raise AnnotationNotAtOccurrence(
                    f"annotation {annotation.id} is observed at occurrence "
                    f"{observation.occurrence_id}, not {occurrence.id}"
                )
            if annotation.label_class != label_class:
                raise ExampleNotEligible(
                    f"annotation {annotation.id} is {annotation.label_class!r}, not {label_class!r}"
                )
            if annotation.schema_version != schema_version:
                raise ExampleNotEligible(
                    f"annotation {annotation.id} was judged against schema version "
                    f"{annotation.schema_version}, not {schema_version}"
                )
            _require_confirmed(occurrence, confirmed)
            asset = _asset(uow, assets, occurrence.asset_id)
            entries.append(
                ExampleBankEntry(
                    example=_positive(occurrence, annotation),
                    asset_content_hash=asset.content_hash,
                    embedding=_embedding(uow, asset, annotation, embedding_model, extraction),
                )
            )
        for negative in new_negatives.values():
            occurrence = occurrences[negative.occurrence_id]
            geometry = negative.geometry
            _require_confirmed(occurrence, confirmed)
            _require_negative_geometry(uow, declared, occurrence, geometry)
            if _contradicted(uow, occurrence, label_class, geometry):
                raise NegativeExampleContradicted(
                    f"asset {occurrence.asset_id} carries a {label_class!r} label "
                    + (
                        "with this geometry"
                        if geometry is not None
                        else "so the whole frame is not background"
                    )
                    + "; delete or edit the label, or state another region"
                )
            asset = _asset(uow, assets, occurrence.asset_id)
            entries.append(
                ExampleBankEntry(
                    example=_negative(occurrence, label_class, schema_version, geometry),
                    asset_content_hash=asset.content_hash,
                )
            )

        for polarity, limit, word in (
            (ExamplePolarity.POSITIVE, MAX_BANK_POSITIVES, "positive"),
            (ExamplePolarity.NEGATIVE, MAX_BANK_NEGATIVES, "negative"),
        ):
            count = sum(1 for one in held if one.example.polarity is polarity) + sum(
                1 for one in entries if one.example.polarity is polarity
            )
            if count > limit:
                raise ClassExampleBankFull(
                    f"the bank of {label_class!r} in schema version {schema_version} would "
                    f"hold {count} {word} examples; it holds at most {limit}. Remove one "
                    f"first, nothing is evicted"
                )
        for entry in entries:
            uow.example_banks.add(project_id, entry)

    def remove(
        self,
        project_id: UUID,
        schema_version: int,
        label_class: str,
        *,
        positives: Sequence[PositiveExampleRef] = (),
        negatives: Sequence[NegativeExample] = (),
    ) -> ExampleBank:
        """Take the named examples out of the bank, stale or not, and return the bank.

        One the bank does not hold is skipped. Nothing else is read about it, so an
        entry whose label, frame or asset is gone can still be removed.

        Raises:
            ProjectNotFound: no such project in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            self._require_project(uow, project_id)
            _remove(uow, project_id, schema_version, label_class, positives, negatives)
            return _bank(
                project_id,
                schema_version,
                label_class,
                _held(uow, project_id, schema_version, label_class),
            )

    def revise(
        self,
        project_id: UUID,
        schema_version: int,
        label_class: str,
        *,
        expected_revision: str,
        withdraw_positives: Sequence[PositiveExampleRef] = (),
        withdraw_negatives: Sequence[NegativeExample] = (),
        add_positives: Sequence[PositiveExampleRef] = (),
        add_negatives: Sequence[NegativeExample] = (),
        embedding_model: EmbeddingModel | None = None,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> ExampleBank:
        """Withdraw and add examples in one transaction, if the bank is still ``expected_revision``.

        The withdrawals are applied first, so a withdrawal can make room for an addition;
        :meth:`add` and :meth:`remove` rules otherwise hold. Nothing is applied if any
        part is refused, and a revision that moved is refused before anything is read.

        Raises:
            ExampleBankStale: the bank is no longer ``expected_revision``.
            ProjectNotFound, SchemaNotFound, LabelClassNotInSchema, FrameOccurrenceNotFound,
            AnnotationNotFound, AnnotationNotAtOccurrence, ExampleNotEligible,
            DisallowedGeometry, InvalidAnnotation, AnnotationGeometryOutOfBounds,
            CalibrationMissing, CalibrationResolutionMismatch, NegativeExampleContradicted,
            ClassExampleBankFull, AssetNotFound: as :meth:`add`.
        """
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            self._require_bank(uow, project_id, schema_version, label_class)
            current = _bank(
                project_id,
                schema_version,
                label_class,
                _held(uow, project_id, schema_version, label_class),
            )
            if current.revision != expected_revision:
                raise ExampleBankStale(
                    f"the bank of {label_class!r} changed since it was read "
                    f"({expected_revision[:12]} is now {current.revision[:12]}); "
                    "take a new snapshot"
                )
            _remove(
                uow, project_id, schema_version, label_class, withdraw_positives, withdraw_negatives
            )
            self._add(
                uow,
                project_id,
                schema_version,
                label_class,
                add_positives,
                add_negatives,
                embedding_model,
                extraction,
            )
            return _bank(
                project_id,
                schema_version,
                label_class,
                _held(uow, project_id, schema_version, label_class),
            )

    def check(self, project_id: UUID, schema_version: int, label_class: str) -> ExampleBankCheck:
        """How the store now differs from what the bank holds, read from one snapshot.

        Reports each entry that was edited, deleted, withdrawn (its frame is no longer
        one a person's confirmation stands on) or contradicted, in position order;
        writes nothing.

        Raises:
            ProjectNotFound: no such project in this workspace.
            SchemaNotFound: the project has no such schema version.
            LabelClassNotInSchema: that version does not declare the class.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            self._require_bank(uow, project_id, schema_version, label_class)
            held = _held(uow, project_id, schema_version, label_class)
            changes = self._changes(uow, project_id, schema_version, label_class, held)
            return ExampleBankCheck(
                bank_revision=_bank(project_id, schema_version, label_class, held).revision,
                changes=changes,
            )

    def snapshot(self, project_id: UUID, schema_version: int, label_class: str) -> ExampleBank:
        """The bank, only if every entry's evidence still stands; the value never changes after.

        Raises:
            ProjectNotFound: no such project in this workspace.
            SchemaNotFound: the project has no such schema version.
            LabelClassNotInSchema: that version does not declare the class.
            ExampleBankStale: an entry was edited, deleted, withdrawn or contradicted;
                :meth:`check` says which.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            self._require_bank(uow, project_id, schema_version, label_class)
            held = _held(uow, project_id, schema_version, label_class)
            changes = self._changes(uow, project_id, schema_version, label_class, held)
            if changes:
                kinds = ", ".join(sorted({one.kind.value for one in changes}))
                raise ExampleBankStale(
                    f"the bank of {label_class!r} in schema version {schema_version} holds "
                    f"{len(changes)} stale entr{'y' if len(changes) == 1 else 'ies'} ({kinds}); "
                    f"check it, remove them and add the current evidence"
                )
            return _bank(project_id, schema_version, label_class, held)

    def _changes(
        self,
        uow: UnitOfWork,
        project_id: UUID,
        schema_version: int,
        label_class: str,
        held: list[ExampleBankEntry],
    ) -> tuple[ExampleChange, ...]:
        schema = next(
            (one for one in uow.schemas.list(project_id) if one.version == schema_version), None
        )
        declared = (
            None
            if schema is None
            else next((one for one in schema.classes if one.name == label_class), None)
        )
        occurrences = {
            one.example.occurrence_id: uow.frame_occurrences.get(one.example.occurrence_id)
            for one in held
        }
        confirmed = _confirmed(
            uow, [one.asset_id for one in occurrences.values() if one is not None]
        )
        changes: list[ExampleChange] = []
        for entry in held:
            example = entry.example
            occurrence = occurrences[example.occurrence_id]
            asset = None if occurrence is None else uow.assets.get(occurrence.asset_id)
            if occurrence is None or asset is None or occurrence.source_id != example.source_id:
                changes.append(_change(ExampleChangeKind.DELETED, example))
            elif (
                occurrence.asset_id != example.asset_id
                or asset.content_hash != entry.asset_content_hash
            ):
                changes.append(
                    ExampleChange(
                        kind=ExampleChangeKind.EDITED,
                        polarity=example.polarity,
                        occurrence_id=example.occurrence_id,
                        position=example.position,
                        annotation_id=example.annotation_id,
                        held=entry.asset_content_hash,
                        current=asset.content_hash,
                    )
                )
            elif example.polarity is ExamplePolarity.POSITIVE:
                annotation = (
                    None
                    if example.annotation_id is None
                    else uow.annotations.get(example.annotation_id)
                )
                if annotation is None:
                    changes.append(_change(ExampleChangeKind.DELETED, example))
                elif (
                    annotation.asset_id != occurrence.asset_id
                    or occurrence.asset_id not in confirmed
                ):
                    changes.append(_change(ExampleChangeKind.WITHDRAWN, example))
                elif (now := annotation_revision(annotation)) != example.revision:
                    changes.append(_change(ExampleChangeKind.EDITED, example, now))
            elif declared is None or occurrence.asset_id not in confirmed:
                changes.append(_change(ExampleChangeKind.WITHDRAWN, example))
            else:
                try:
                    _require_negative_geometry(uow, declared, occurrence, example.geometry)
                except (
                    InvalidAnnotation,
                    DisallowedGeometry,
                    AnnotationGeometryOutOfBounds,
                    CalibrationMissing,
                    CalibrationResolutionMismatch,
                ):
                    changes.append(_change(ExampleChangeKind.WITHDRAWN, example))
                    continue
                if _contradicted(uow, occurrence, label_class, example.geometry):
                    changes.append(_change(ExampleChangeKind.CONTRADICTED, example))
        changes.sort(key=_change_order)
        return tuple(changes)

    def _occurrence(
        self, uow: UnitOfWork, project_id: UUID, occurrence_id: UUID
    ) -> FrameOccurrence:
        occurrence = uow.frame_occurrences.get(occurrence_id)
        source = None if occurrence is None else uow.sources.get(occurrence.source_id)
        if occurrence is None or source is None or source.project_id != project_id:
            raise FrameOccurrenceNotFound(
                f"no frame occurrence {occurrence_id} in project {project_id}"
            )
        return occurrence

    def _require_bank(
        self, uow: UnitOfWork, project_id: UUID, schema_version: int, label_class: str
    ) -> None:
        self._require_project(uow, project_id)
        _require_declared(_schema(uow, project_id, schema_version), label_class)

    def _require_project(self, uow: UnitOfWork, project_id: UUID) -> None:
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != self._workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
            )


def _schema(uow: UnitOfWork, project_id: UUID, schema_version: int) -> AnnotationSchema:
    schema = next(
        (one for one in uow.schemas.list(project_id) if one.version == schema_version), None
    )
    if schema is None:
        raise SchemaNotFound(f"project {project_id} has no schema version {schema_version}")
    return schema


def _held(
    uow: UnitOfWork, project_id: UUID, schema_version: int, label_class: str
) -> list[ExampleBankEntry]:
    return uow.example_banks.entries(project_id, schema_version, label_class)


def _bank(
    project_id: UUID, schema_version: int, label_class: str, entries: Sequence[ExampleBankEntry]
) -> ExampleBank:
    positives = tuple(
        sorted(
            (one for one in entries if one.example.polarity is ExamplePolarity.POSITIVE),
            key=bank_entry_order,
        )
    )
    negatives = tuple(
        sorted(
            (one for one in entries if one.example.polarity is ExamplePolarity.NEGATIVE),
            key=bank_entry_order,
        )
    )
    return ExampleBank(
        project_id=project_id,
        schema_version=schema_version,
        label_class=label_class,
        positives=positives,
        negatives=negatives,
        revision=example_bank_revision(
            project_id, schema_version, label_class, positives, negatives
        ),
    )


def _require_confirmed(occurrence: FrameOccurrence, confirmed: frozenset[UUID]) -> None:
    if occurrence.asset_id not in confirmed:
        raise ExampleNotEligible(
            f"no person's confirmation stands on asset {occurrence.asset_id}: it is unjudged, "
            f"skipped, pre-labeled or written to since it was confirmed"
        )


def _asset(uow: UnitOfWork, seen: dict[UUID, Asset], asset_id: UUID) -> Asset:
    if asset_id not in seen:
        asset = uow.assets.get(asset_id)
        if asset is None:
            raise AssetNotFound(f"no asset {asset_id}")
        seen[asset_id] = asset
    return seen[asset_id]


def _embedding(
    uow: UnitOfWork,
    asset: Asset,
    annotation: Annotation,
    model: EmbeddingModel | None,
    extraction: RegionExtraction,
) -> BankEmbeddingRef | None:
    if model is None or annotation.geometry.type in _NO_REGION_GEOMETRIES:
        return None
    observation = uow.observation_of(annotation.id)
    key = region_embedding_key(
        asset.content_hash,
        annotation.id,
        None if observation is None else observation.occurrence_id,
        annotation.geometry,
        model,
        extraction,
    )
    stored = next((row for row in uow.embeddings.for_asset(asset.id) if row.key == key), None)
    if stored is None:
        return None
    return BankEmbeddingRef(
        key=stored.key,
        model_id=stored.model_id,
        revision=stored.revision,
        preprocessing_hash=stored.preprocessing_hash,
    )


def _remove(
    uow: UnitOfWork,
    project_id: UUID,
    schema_version: int,
    label_class: str,
    positives: Sequence[PositiveExampleRef],
    negatives: Sequence[NegativeExample],
) -> None:
    for ref in positives:
        uow.example_banks.remove(
            project_id,
            schema_version,
            label_class,
            ExamplePolarity.POSITIVE,
            ref.occurrence_id,
            str(ref.annotation_id),
        )
    for negative in negatives:
        uow.example_banks.remove(
            project_id,
            schema_version,
            label_class,
            ExamplePolarity.NEGATIVE,
            negative.occurrence_id,
            negative_revision(label_class, schema_version, negative.geometry),
        )
