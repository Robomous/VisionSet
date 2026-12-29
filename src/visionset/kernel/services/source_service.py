# usage: from visionset.kernel.services import SourceService
"""Sources: the one door to the record that raw data was offered to a project.

A ``Source`` is a receipt, not a payload — it says *this directory* or *this
clip* is where a project's assets came from, when it was registered, and what a
probe made of it. Materializing assets out of it is the ingest pipeline's job;
this service only ever writes one row.

**Two registration methods, and each registers a directory**: one of stills,
one of point-cloud scans, which also declares the scan frame. An
``IMAGE_SEQUENCE`` or ``POINT_CLOUD_SEQUENCE`` source is never registered: an
import writes one, and its occurrences, inside its own transaction. A ``VIDEO`` source
is not made here at all: the server never sees a clip, so there is nothing to
open and nothing to probe. ``VideoImportService.start`` is the only door to one,
and it writes its ``VideoProvenance`` from what a client's decoder declared.
This service still *reads* both kinds — ``get``, ``list`` and
:meth:`require_source` know nothing about how a row was written.

**Registration is idempotent, and the match key is ``(kind, path,
extraction_fps, ranges, scale_percent)``** — the video half of that key is dead
weight for the one writer left here and is kept because the stored rows and the
unique index still carry it. Registering the same origin twice returns the same
``Source`` rather than a second one, so that "which source did this asset come
from?" has one answer through ``asset.source_id``. The key
deliberately excludes ``capture_params``: fragmenting one directory into two
sources because an operator typed a different lens note would defeat the point.
It also excludes the stored ``VideoMetadata``. ``registered_at`` is
never rewritten; it is the first registration.

**That idempotency now has a constraint underneath it.** It shipped without one,
as a named gap: no row referenced a source, so a duplicate born of two concurrent
registrations was inert. Ingest ended that — ``asset.source_id`` has a target, so
the winner of such a race would decide an asset's recorded origin — and
``uq_source_project_kind_path_fps`` went in with it. The two layers do what they
do everywhere else in this store: the pre-check below is what produces a friendly
answer, and the index is the guarantee. A caller that loses the race sees a raw
``ConstraintViolated``, and the remedy is to call the same method again, which
finds the winner's row and returns it. A caller that instead waits out the
store's ``busy_timeout`` sees ``WorkspaceBusy``, and the remedy is the same.

Composition follows the rule in ``docs/content/workspaces.md``: this service takes an
open ``WorkspaceService`` and nothing else, and reaches every port through it.
It never names an adapter.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from uuid import UUID, uuid4

from visionset.kernel.domain import (
    IMPORTED_SEQUENCE_KINDS,
    OVERLAP_SOURCES_SHOWN,
    SEQUENCE_KINDS,
    UNENCODABLE_TEXT,
    FrameOccurrence,
    OverlappingSource,
    Project,
    ScanFrame,
    Source,
    SourceKind,
    SourceOverlap,
    canonical_path,
    geometry_needs_scan_frame,
    is_encodable,
    normalize_name,
)
from visionset.kernel.errors import (
    AssetNotFound,
    CalibrationInUse,
    InvalidName,
    ProjectNotFound,
    SourceNotFound,
    SourceNotSequence,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.workspace_service import WorkspaceService


class SourceService:
    """Register, read and list the origins of one project's raw data."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace

    # --- reading -----------------------------------------------------------

    def get(self, source_id: UUID) -> Source:
        """The source with that id.

        Raises:
            SourceNotFound: no such source in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            return self.require_source(uow, source_id)

    def occurrences(self, source_id: UUID) -> list[FrameOccurrence]:
        """The source's frame occurrences, in position order. Empty unless it is a sequence.

        Raises:
            SourceNotFound: no such source in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            self.require_source(uow, source_id)
            return sorted(uow.frame_occurrences.list(source_id), key=lambda o: o.position)

    def overlap(self, source_id: UUID, *, shown: int = OVERLAP_SOURCES_SHOWN) -> SourceOverlap:
        """Which other sequence sources of the project share frames with this one.

        A read of the occurrences already recorded, so it needs no decoding, is
        the same before and after a repeated commit, and from either side of an
        overlap. Counts are of distinct assets; see :class:`SourceOverlap`. Only
        this source's own project is read, so another project's identical bytes
        never show up and none of its source names is exposed.

        Raises:
            SourceNotFound: no such source in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            self.require_source(uow, source_id)
            tally = uow.source_overlap_tally(source_id)
            named = []
            for other_id, shared in tally.others[:shown]:
                other = uow.sources.get(other_id)
                if other is not None:
                    named.append(OverlappingSource(other_id, other.name, shared))
        return SourceOverlap(
            occurrences=tally.occurrences,
            distinct_assets=tally.distinct_assets,
            already_in_project=tally.already_in_project,
            shared_assets=tally.shared_assets,
            source_count=len(tally.others),
            sources=tuple(named),
        )

    def asset_occurrences(self, asset_id: UUID) -> list[FrameOccurrence]:
        """Every frame occurrence of the asset, across every source it sits in.

        Identical bytes imported into two sequences are one asset at occurrences
        of both. Ordered by source registration, then position. An asset no
        sequence holds answers ``[]``.

        Raises:
            AssetNotFound: no such asset in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            asset = uow.assets.get(asset_id)
            if asset is None:
                raise AssetNotFound(f"no asset {asset_id}")
            return uow.occurrences_of(asset.id)

    # --- writing -----------------------------------------------------------

    def register_images(
        self,
        project_id: UUID,
        directory: Path,
        *,
        capture_params: Mapping[str, str] | None = None,
        display_name: str | None = None,
    ) -> Source:
        """Record a directory of stills as an origin for this project.

        The directory is checked to exist and to be a directory, and that is all:
        what is *in* it is read at ingest, because a count taken now would be
        stale by the time anything used it.

        Registering a directory already registered for this project returns the
        existing source. Differing ``capture_params`` are written onto it rather
        than making a second one — see the module docstring. A stored
        calibration is carried forward untouched; only ``CalibrationService``
        writes one.

        ``display_name`` is what to *call* the source — the answer for an
        origin whose basename is unreadable, which over HTTP is every image
        upload (the staging directory is content-addressed, so the basename is a
        digest). It is not part of the identity key: providing a new one renames
        the existing source, and ``None`` leaves whatever is stored alone —
        every nameless re-registration would otherwise erase the name somebody
        stated.

        Raises:
            ProjectNotFound: no such project in this workspace.
            InvalidName: ``display_name`` was provided and is blank.
            FileNotFoundError: there is nothing at ``directory``.
            NotADirectoryError: ``directory`` is there but is not one.
        """
        return self._register_directory(
            project_id,
            directory,
            kind=SourceKind.IMAGE_DIRECTORY,
            frame=None,
            capture_params=capture_params,
            display_name=display_name,
        )

    def register_point_clouds(
        self,
        project_id: UUID,
        directory: Path,
        *,
        frame: ScanFrame,
        capture_params: Mapping[str, str] | None = None,
        display_name: str | None = None,
    ) -> Source:
        """Record a directory of PCD and PLY scans, and the frame they are written in.

        Idempotent on the directory, exactly as :meth:`register_images` is, and a
        point-cloud directory is a different source from an image directory at
        the same path. ``frame`` is a declaration the scans' labels are read
        against, so registering again with another frame is refused while any
        stored 3D label of the source depends on it, and replaces it otherwise.
        A replaced frame drops the source's cached scan previews in the same
        transaction, because a preview is drawn from above in the frame's axes;
        ``IngestService.backfill_thumbnails`` draws them again in the new one.

        Raises:
            ProjectNotFound: no such project in this workspace.
            InvalidName: ``display_name`` was provided and is blank.
            CalibrationInUse: the frame would change under stored 3D labels.
            SourceNotFound: the source already there was deleted, with its
                project, while its frame was being changed.
            FileNotFoundError: there is nothing at ``directory``.
            NotADirectoryError: ``directory`` is there but is not one.
        """
        return self._register_directory(
            project_id,
            directory,
            kind=SourceKind.POINT_CLOUD_DIRECTORY,
            frame=frame,
            capture_params=capture_params,
            display_name=display_name,
        )

    def point_cloud_source_of(
        self, uow: UnitOfWork, project_id: UUID, directory: Path
    ) -> Source | None:
        """The point-cloud source registered at ``directory``, if any, read in ``uow``."""
        path = canonical_path(directory)
        for stored in uow.sources.list(project_id):
            if stored.kind is SourceKind.POINT_CLOUD_DIRECTORY and stored.locator == path:
                return stored
        return None

    def register_point_clouds_in(
        self, uow: UnitOfWork, project_id: UUID, directory: Path, *, frame: ScanFrame
    ) -> Source:
        """The point-cloud source at ``directory`` declaring ``frame``, in a caller's transaction.

        For an import, which writes its source with its assets and labels. Unlike
        :meth:`register_point_clouds` it changes nothing on a source already
        there: its name and capture parameters are kept, and a different
        declared frame is refused rather than replaced, because the import's
        labels are written in ``frame``.

        Raises:
            CalibrationInUse: the source there declares another frame.
            NotADirectoryError: ``directory`` is not a directory.
        """
        if not directory.is_dir():
            raise NotADirectoryError(f"{directory} is not a directory")
        uow.hold_writes()
        stored = self.point_cloud_source_of(uow, project_id, directory)
        if stored is None:
            return uow.sources.add(
                Source(
                    project_id=project_id,
                    kind=SourceKind.POINT_CLOUD_DIRECTORY,
                    locator=canonical_path(directory),
                    frame=frame,
                )
            )
        if stored.frame != frame:
            raise CalibrationInUse(
                f"source {stored.id} declares the {stored.frame} frame and the scans to "
                f"import are labelled in {frame}; an import never re-declares a frame, even "
                f"while no scan there holds a label"
            )
        return stored

    def add_image_sequence_in(self, uow: UnitOfWork, project_id: UUID, display_name: str) -> Source:
        """A new image-sequence source, in an import's transaction.

        Every call is a new source, as every video import is: two imports of one
        sequence are two sources, so an external id in one never meets the same
        id in the other.

        Raises:
            InvalidName: ``display_name`` is blank.
        """
        return self._add_sequence_in(
            uow, project_id, display_name, SourceKind.IMAGE_SEQUENCE, "image-sequence-import"
        )

    def add_point_cloud_sequence_in(
        self, uow: UnitOfWork, project_id: UUID, display_name: str
    ) -> Source:
        """A new point-cloud-sequence source, in an import's transaction.

        Every call is a new source, as :meth:`add_image_sequence_in` is. It
        declares no frame: each scan's frame is its directory source's.

        Raises:
            InvalidName: ``display_name`` is blank.
        """
        return self._add_sequence_in(
            uow,
            project_id,
            display_name,
            SourceKind.POINT_CLOUD_SEQUENCE,
            "point-cloud-sequence-import",
        )

    def _add_sequence_in(
        self, uow: UnitOfWork, project_id: UUID, display_name: str, kind: SourceKind, scheme: str
    ) -> Source:
        return uow.sources.add(
            Source(
                project_id=project_id,
                kind=kind,
                locator=f"{scheme}:{uuid4()}",
                display_name=normalize_name(display_name, what="source name"),
            )
        )

    def add_occurrences_in(
        self, uow: UnitOfWork, source: Source, occurrences: Sequence[tuple[int, float | None, UUID]]
    ) -> list[FrameOccurrence]:
        """Write an imported sequence's ``(position, timestamp, asset_id)`` occurrences.

        Raises:
            SourceNotSequence: the source is no sequence, so it has no positions.
            ValueError: the source is a video, whose occurrences only its own
                import writes, from the frames it staged.
        """
        if source.kind not in SEQUENCE_KINDS:
            raise SourceNotSequence(
                f"source {source.id} is a {source.kind.value}, which has no frame occurrences"
            )
        if source.kind not in IMPORTED_SEQUENCE_KINDS:
            raise ValueError(f"source {source.id} is a video; its import writes its occurrences")
        return uow.frame_occurrences.add_many(
            [
                FrameOccurrence(
                    source_id=source.id, position=position, timestamp=timestamp, asset_id=asset
                )
                for position, timestamp, asset in occurrences
            ]
        )

    def _register_directory(
        self,
        project_id: UUID,
        directory: Path,
        *,
        kind: SourceKind,
        frame: ScanFrame | None,
        capture_params: Mapping[str, str] | None,
        display_name: str | None,
    ) -> Source:
        path = canonical_path(directory)
        if not Path(path).is_dir():
            raise NotADirectoryError(f"{path} is not a directory")
        name = None if display_name is None else normalize_name(display_name, what="source name")
        params = dict(capture_params or {})
        if not all(is_encodable(text) for text in (*params, *params.values())):
            raise InvalidName(f"a capture parameter must not hold {UNENCODABLE_TEXT}")
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
            for stored in uow.sources.list(project_id):
                if stored.kind is not kind or stored.locator != path:
                    continue
                if stored.frame != frame:
                    # Under the write lock, as every label write checks the frame:
                    # a cuboid cannot commit between this check and the update.
                    stored = _held(uow, stored)
                # ``None`` means the caller said nothing, which must keep the
                # stored name — not erase it. A provided name renames: a label
                # is curation, not provenance, so the last statement wins.
                changes: dict[str, object] = {}
                if stored.capture_params != params:
                    changes["capture_params"] = params
                if name is not None and stored.display_name != name:
                    changes["display_name"] = name
                if stored.frame != frame:
                    _require_no_scan_labels(uow, stored)
                    _forget_previews(uow, stored)
                    changes["frame"] = frame
                if not changes:
                    return stored
                return uow.sources.update(stored.model_copy(update=changes))
            return uow.sources.add(
                Source(
                    project_id=project_id,
                    kind=kind,
                    locator=path,
                    display_name=name,
                    capture_params=params,
                    frame=frame,
                )
            )

    # --- lookups shared by the operations above ----------------------------

    def require_source(self, uow: UnitOfWork, source_id: UUID) -> Source:
        """The source, checked through its project so workspaces stay separate.

        Public, and taking a ``uow``, for the reason ``JobService.require_job``
        is: ingest has to resolve a source *inside its own transaction* before it
        writes assets against it, and a second spelling of this ladder is a second
        place for it to be got wrong.

        Raises:
            SourceNotFound: no such source in this workspace.
        """
        source = uow.sources.get(source_id)
        if source is not None:
            project = uow.projects.get(source.project_id)
            if project is not None and project.workspace_id == self._workspace.workspace_id:
                return source
        raise SourceNotFound(
            f"no source {source_id} in workspace {self._workspace.workspace.name!r}"
        )

    def _require_project(self, uow: UnitOfWork, project_id: UUID) -> Project:
        """The project, or refuse because this workspace does not have it."""
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != self._workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
            )
        return project

    # ``list`` shadows the builtin for every annotation below it in a class body,
    # so it is declared last. See ``BatchService`` for the precedent.

    def list(self, project_id: UUID) -> list[Source]:
        """Every source registered for that project, in registration order.

        Raises:
            ProjectNotFound: no such project in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
            return uow.sources.list(project_id)


def _require_no_scan_labels(uow: UnitOfWork, source: Source) -> None:
    """Refuse a frame change that would re-read a stored 3D label in other axes."""
    for asset in uow.assets.list(source.project_id):
        if asset.source_id != source.id:
            continue
        if any(
            geometry_needs_scan_frame(one.geometry, modality=asset.modality)
            for one in uow.annotations.list(asset.id)
        ):
            raise CalibrationInUse(
                f"source {source.id} declares the {source.frame} frame and asset {asset.id} "
                "holds 3D labels read in it; delete those labels before declaring another frame"
            )


def _forget_previews(uow: UnitOfWork, source: Source) -> None:
    """Drop the cached previews of a source's scans, drawn in the frame being replaced."""
    for asset in uow.assets.list(source.project_id):
        if asset.source_id == source.id and asset.thumbnail_hash is not None:
            uow.assets.update(asset.model_copy(update={"thumbnail_hash": None}))


def _held(uow: UnitOfWork, source: Source) -> Source:
    """The source re-read under the store's write lock.

    Raises:
        SourceNotFound: the source was deleted since it was read.
    """
    uow.hold_writes()
    fresh = uow.sources.get(source.id)
    if fresh is None:
        raise SourceNotFound(f"no source {source.id} in project {source.project_id}")
    return fresh
