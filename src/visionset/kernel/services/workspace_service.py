# usage: from visionset.kernel.services import WorkspaceService
"""The workspace: a directory on disk plus the stores that live inside it.

Every kernel operation happens in the context of exactly one workspace, so this
module is also the **single composition point** for the default adapters. It is
the only place in the kernel that names ``SqliteMetadataStore``,
``FilesystemBlobStore``, ``InProcessEventBus``, ``PillowImageProcessor``,
``StoredTokenAuthProvider``, ``SqliteDatabaseArchive`` or ``SqliteDerivedResultStore``;
everything above it — later
services, the REST surface, the CLI, MCP — receives an open ``WorkspaceService``
and reaches the ports through it. Swapping an adapter is therefore a change to
two functions here and to nowhere else.

The layout is flat, and the database is the marker::

    <root>/visionset.db     the metadata store; holds format_version
    <root>/visionset.db-wal SQLite's write-ahead log, only while open
    <root>/visionset.db-shm its shared-memory index, only while open
    <root>/blobs/           the content-addressed blob store
    <root>/exports/         what the server's export jobs wrote
    <root>/backups/         the backups taken before a migration; never deleted
    <root>/derived/         answers kept to give them sooner; disposable, absent until one is

The store runs in WAL mode, so those two sidecars exist for as long as the
workspace is open and are checkpointed away by ``close()``. They still belong to
the workspace while they are there: a copy taken mid-run that includes only
``visionset.db`` is missing whatever has not been checkpointed yet.

Four of the ports have no line in that layout, and that is the point: the
event bus is in-process, the image processor is a decoder, and the auth provider
and the job queue both read tables inside the database above, so none of them
leaves anything behind. They are composed here anyway, because a workspace is what
services are handed and every port has to arrive with it.

There is no sidecar file carrying the format version. It lives inside the
database it describes, for the same reason there is no alembic ledger: a second
copy of one fact is a second thing to keep in sync by hand.

Two invariants shape the code:

- **``init`` creates, ``open`` never does.** Both default adapters ``mkdir`` in
  their constructor, and ``initialize()`` on an empty file would happily stamp a
  stranger's ``visionset.db`` into a workspace. So every path check happens
  *before* an adapter is constructed, and ``open`` refuses a database that was
  never initialized rather than initializing it.
- **A project name is unique per workspace, and the database enforces it.** The
  service pre-check exists for the error message; the unique index is the
  guarantee. See :meth:`WorkspaceService.require_project_name`.

The name rules live here because they are workspace-wide, but nothing here
creates a project: ``ProjectService`` is the only door, so that a project can
never exist without the dataset it is supposed to be created with.
"""

from __future__ import annotations

import logging
import os
import shlex
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import TypeAlias
from uuid import UUID, uuid4

from visionset.kernel.adapters import (
    FilesystemBlobStore,
    InProcessEventBus,
    PillowImageProcessor,
    SqliteDatabaseArchive,
    SqliteDerivedResultStore,
    SqliteJobQueue,
    SqliteMetadataStore,
    StdlibPointCloudProcessor,
    StoredTokenAuthProvider,
)
from visionset.kernel.adapters.directory_reservation import DirectoryInUse, hold_alone
from visionset.kernel.adapters.storage_faults import storage_faults
from visionset.kernel.domain import Workspace, normalize_name
from visionset.kernel.domain.layout import (
    BACKUP_MANIFEST_FILENAME,
    BACKUPS_DIRNAME,
    BLOBS_DIRNAME,
    DB_FILENAME,
    DB_SIDECAR_FILENAMES,
    DERIVED_DIRNAME,
)
from visionset.kernel.errors import (
    NotAWorkspace,
    ProjectNameTaken,
    VisionSetError,
    WorkspaceAlreadyExists,
    WorkspaceBusy,
    WorkspaceCorrupt,
    WorkspaceNotEmpty,
    WorkspaceSchemaMismatch,
)
from visionset.kernel.ports import (
    UNINITIALIZED,
    AuthProvider,
    BlobStore,
    DatabaseArchive,
    DerivedResultStore,
    EventBus,
    ImageProcessor,
    JobQueue,
    MetadataStore,
    PointCloudProcessor,
    UnitOfWork,
)
from visionset.kernel.services._job_start import committed as job_start_committed
from visionset.kernel.services.assessment_cache import AssessmentCache
from visionset.kernel.services.backup_service import BackupService
from visionset.kernel.services.point_sample_cache import PointSampleCache
from visionset.kernel.services.selection_cache import SelectionCache
from visionset.kernel.services.split_preview_cache import SplitPreviewCache

#: Which workspace a surface operates on when its command line says nothing.
#:
#: Deliberately not a server- or CLI-specific name: the CLI writes the tokens the
#: server reads, so the two have to agree on one spelling of "the workspace", and
#: ``docker/compose.yaml`` already sets this one.
WORKSPACE_ENV_VAR = "VISIONSET_WORKSPACE"

_logger = logging.getLogger(__name__)

#: How many entries a "this directory is not empty" message names.
_PREVIEW = 3

MetadataStoreFactory: TypeAlias = Callable[[Path], MetadataStore]
BlobStoreFactory: TypeAlias = Callable[[Path], BlobStore]
#: Zero-argument, unlike the two store factories: a bus is not derived from the
#: workspace path, because it has nothing on disk to be derived from.
EventBusFactory: TypeAlias = Callable[[], EventBus]
#: Zero-argument for the same reason, and with even less to say for itself: a
#: decoder has no state at all. It is composed here anyway, because this module is
#: the only one allowed to name an adapter.
ImageProcessorFactory: TypeAlias = Callable[[], ImageProcessor]
#: Two arguments, unlike every factory above, and the first port that is derived
#: from another one: verifying a token means reading the workspace's own ``token``
#: table, scoped to the workspace that owns it. ``StoredTokenAuthProvider`` binds
#: both positionally, so the bare class reference still satisfies this type.
AuthProviderFactory: TypeAlias = Callable[[MetadataStore, UUID], AuthProvider]
#: One argument, and the second port derived from the store rather than the path.
#: A queue is rows, and the rows live in the workspace's own database — see
#: ``SqliteJobQueue`` for why they are not in a file of their own. It takes no
#: workspace id because a job is not scoped to one: a server serves exactly one
#: workspace, so the queue in this handle is that workspace's queue by
#: construction.
JobQueueFactory: TypeAlias = Callable[[MetadataStore], JobQueue]
#: Zero-argument, for the image processor's reason: a decoder has no state.
PointCloudProcessorFactory: TypeAlias = Callable[[], PointCloudProcessor]
#: Takes the store's own directory, which it must not create until something is published.
DerivedResultStoreFactory: TypeAlias = Callable[[Path], DerivedResultStore]
#: Not a port of an open workspace: it reads the database file before ``open``
#: has decided whether to migrate it, and ``BackupService`` reads it with no
#: workspace open at all.
DatabaseArchiveFactory: TypeAlias = Callable[[], DatabaseArchive]


def _resolved(path: Path | str) -> Path:
    """Absolute, ``~``-expanded, symlink-free — the one form we store and compare.

    A relative ``root_dir`` in the database stops meaning anything the moment the
    process changes directory, and two paths to one workspace (one through a
    symlink) must not look like two different places.
    """
    return Path(path).expanduser().resolve()


def resolve_workspace_root(explicit: Path | str | None = None) -> Path:
    """Which workspace a surface was pointed at. Never checks that one is there.

    One rule, shared by every surface. It lives beside ``DB_FILENAME`` because it
    is the same fact read from the other end — the database file is what marks a
    directory as a workspace, and this is what goes looking for the mark. It
    cannot live in either caller: import-linter forbids ``visionset.server``
    importing ``visionset.cli``, so the resolver the two share belongs above both.

    Precedence, first match wins:

    1. ``explicit`` — the CLI's ``--workspace``. Somebody named a directory.
    2. ``VISIONSET_WORKSPACE``, when it is set to something non-empty. An unset
       variable and one set to ``""`` are the same thing to a shell, so both fall
       through rather than resolving to the filesystem root's idea of ``Path("")``.
    3. The working directory, or the nearest directory **above** it holding a
       ``visionset.db`` — so ``cd assets/raw && visionset token list`` works.
    4. The working directory, when the walk finds nothing.

    **Only case 3 walks, and that asymmetry is the whole rule.** A flag and an
    environment variable are somebody *stating* which workspace; if the stated
    directory holds none, walking to its parent and quietly minting a credential
    into whatever workspace lives up there is the worst thing this function could
    do. Git draws the line in the same place — discovery walks up, ``--git-dir``
    and ``GIT_DIR`` do not — and for the same reason.

    **Finding nothing is not an error here.** This names a directory;
    :meth:`WorkspaceService.open` owns "is this a workspace?" and already raises
    ``NotAWorkspace`` naming the path it was given. A refusal here would be two
    errors for one condition, and would make this function non-total for the
    server, which calls it inside a lazily opened handle that expects exactly one
    failure mode.

    **Nothing is normalized.** :func:`_resolved` is the one place a path becomes
    canonical, and it runs inside ``init``/``open``; expanding ``~`` twice is how
    two spellings of one workspace start looking like two workspaces.
    """
    if explicit is not None:
        return Path(explicit)
    named = os.environ.get(WORKSPACE_ENV_VAR)
    if named:
        return Path(named)
    cwd = Path.cwd()
    return _workspace_above(cwd) or cwd


def _workspace_above(start: Path) -> Path | None:
    """The nearest directory at or above ``start`` holding a ``DB_FILENAME`` or a backup manifest.

    Walks to the filesystem root. A backup stops the walk, so a command run from
    inside ``backups/pre-migration-*/blobs`` lands on the backup — which ``open``
    refuses — rather than on the workspace above it, or on the backup's own
    database as if it were a workspace. Private because
    :func:`resolve_workspace_root` is its only caller and "how far does discovery
    reach?" is that function's rule to state, not a second public knob.
    """
    for candidate in (start, *start.parents):
        if (candidate / DB_FILENAME).is_file() or (candidate / BACKUP_MANIFEST_FILENAME).is_file():
            return candidate
    return None


class WorkspaceService:
    """One open workspace: its identity, its directory, and its ports.

    Instances come from :meth:`init` and :meth:`open`. Constructing one directly
    is the injection seam — hand it ports and nothing here touches a disk.

    The two stores cannot be ordinary constructor defaults because their default
    is derived from the path, which the constructor does not own. The keyword-only
    *factories* on ``init``/``open`` carry them instead: no module-level
    singleton, no import from a delivery module, and each default named once.

    The event bus and the image processor have no path to be derived from and
    could have been plain defaults, but they take the same shape anyway — one
    place naming each default, one of each per open workspace. A module-level
    default would be a singleton shared by every workspace in the process, which
    is precisely the thing two workspaces open at once must not have.

    A new port is appended **last** to this signature, never inserted. Both
    classmethods below bind these arguments positionally, so a parameter added in
    the middle silently re-binds every one after it.
    """

    def __init__(
        self,
        root: Path,
        workspace: Workspace,
        metadata_store: MetadataStore,
        blob_store: BlobStore,
        event_bus: EventBus,
        image_processor: ImageProcessor,
        auth_provider: AuthProvider,
        job_queue: JobQueue,
        point_cloud_processor: PointCloudProcessor,
        derived_results: DerivedResultStore | None = None,
    ) -> None:
        self._root = root
        self._workspace = workspace
        self._metadata_store = metadata_store
        self._blob_store = blob_store
        self._event_bus = event_bus
        self._image_processor = image_processor
        self._auth_provider = auth_provider
        self._job_queue = job_queue
        self._point_cloud_processor = point_cloud_processor
        self._derived_results = (
            SqliteDerivedResultStore(root / DERIVED_DIRNAME)
            if derived_results is None
            else derived_results
        )
        self._point_samples = PointSampleCache()
        self._recipe_assessments = AssessmentCache()
        self._selections = SelectionCache()
        self._split_previews = SplitPreviewCache()

    # --- composition: the only two ways to get one ------------------------

    @classmethod
    def init(
        cls,
        path: Path | str,
        *,
        name: str | None = None,
        metadata_store_factory: MetadataStoreFactory = SqliteMetadataStore,
        blob_store_factory: BlobStoreFactory = FilesystemBlobStore,
        event_bus_factory: EventBusFactory = InProcessEventBus,
        image_processor_factory: ImageProcessorFactory = PillowImageProcessor,
        auth_provider_factory: AuthProviderFactory = StoredTokenAuthProvider,
        job_queue_factory: JobQueueFactory = SqliteJobQueue,
        point_cloud_processor_factory: PointCloudProcessorFactory = StdlibPointCloudProcessor,
        derived_result_store_factory: DerivedResultStoreFactory = SqliteDerivedResultStore,
    ) -> WorkspaceService:
        """Create a workspace at ``path`` and return it open.

        The directory may be missing (parents are created) or empty; anything
        else is refused before a single byte is written. ``name`` defaults to the
        directory's own name, so ``init("./road-signs")`` needs no second
        argument.

        Raises:
            WorkspaceAlreadyExists: ``path`` already holds a workspace.
            WorkspaceNotEmpty: ``path`` holds something else, or is not a
                directory.
            WorkspaceBusy: another VisionSet holds the directory, such as a
                second ``init`` of it.
        """
        root = _resolved(path)
        db_path = root / DB_FILENAME
        blobs_dir = root / BLOBS_DIRNAME

        if root.exists() and not root.is_dir():
            raise WorkspaceNotEmpty(f"cannot create a workspace at {root}: it is not a directory")
        if (root / BACKUP_MANIFEST_FILENAME).is_file():
            raise WorkspaceNotEmpty(
                f"cannot create a workspace in {root}: it is a VisionSet backup. Restore it "
                f"into a new directory with `visionset workspace restore`"
            )
        if db_path.exists():
            raise WorkspaceAlreadyExists(
                f"{root} is already a VisionSet workspace ({DB_FILENAME} exists); open it instead"
            )
        if root.is_dir():
            entries = sorted(entry.name for entry in root.iterdir())
            if entries:
                shown = ", ".join(entries[:_PREVIEW])
                more = " and more" if len(entries) > _PREVIEW else ""
                raise WorkspaceNotEmpty(
                    f"cannot create a workspace in {root}: it already contains {shown}{more}"
                )

        created_root = not root.exists()
        root.mkdir(parents=True, exist_ok=True)
        metadata_store: MetadataStore | None = None
        initialized = False
        try:
            metadata_store = metadata_store_factory(db_path)
            # Held until any undo is done, so no other init starts on what this one removes.
            with _alone(root):
                try:
                    metadata_store.initialize(creating=True)
                    initialized = True
                    blob_store = blob_store_factory(blobs_dir)
                    workspace = Workspace(name=name or root.name, root_dir=str(root))
                    with metadata_store.unit_of_work() as uow:
                        uow.workspaces.add(workspace)
                except BaseException:
                    metadata_store.close()
                    # A failed initialize() has already removed a database of its own, and
                    # the database may be another init's that won the race.
                    if initialized:
                        _undo_init(root, created_root=created_root)
                    raise
        except BaseException:
            if metadata_store is not None:
                metadata_store.close()
            if created_root:
                _remove_if_empty(root)
            raise
        # The remaining factories do not touch the disk, so they run outside the block
        # that would undo a half-made workspace. A future port whose construction can
        # fail moves inside it.
        return cls(
            root,
            workspace,
            metadata_store,
            blob_store,
            event_bus_factory(),
            image_processor_factory(),
            auth_provider_factory(metadata_store, workspace.id),
            job_queue_factory(metadata_store),
            point_cloud_processor_factory(),
            derived_result_store_factory(root / DERIVED_DIRNAME),
        )

    @staticmethod
    def is_absent(path: Path | str) -> bool:
        """Whether ``path`` holds no workspace and no backup, so ``init`` may be tried there.

        True for a missing path and for a directory with neither a database nor a backup
        manifest, whatever else it holds: ``init`` still refuses a directory with content.
        False for a workspace, a backup, a file or anything unreadable, which ``open`` words.
        """
        root = _resolved(path)
        try:
            if not root.exists():
                return True
            return (
                root.is_dir()
                and not (root / DB_FILENAME).exists()
                and not (root / BACKUP_MANIFEST_FILENAME).exists()
            )
        except OSError:
            return False

    @classmethod
    def open(
        cls,
        path: Path | str,
        *,
        metadata_store_factory: MetadataStoreFactory = SqliteMetadataStore,
        blob_store_factory: BlobStoreFactory = FilesystemBlobStore,
        event_bus_factory: EventBusFactory = InProcessEventBus,
        image_processor_factory: ImageProcessorFactory = PillowImageProcessor,
        auth_provider_factory: AuthProviderFactory = StoredTokenAuthProvider,
        job_queue_factory: JobQueueFactory = SqliteJobQueue,
        point_cloud_processor_factory: PointCloudProcessorFactory = StdlibPointCloudProcessor,
        database_archive_factory: DatabaseArchiveFactory = SqliteDatabaseArchive,
        derived_result_store_factory: DerivedResultStoreFactory = SqliteDerivedResultStore,
    ) -> WorkspaceService:
        """Open the workspace at ``path``, migrating it forward if it is behind.

        Creates nothing when it refuses: the checks that decide whether this is a
        workspace all run before an adapter — which would ``mkdir`` — exists.

        A workspace stamped at an older generation is first migrated in memory, so
        one this build cannot upgrade is refused before anything is written. It is
        then backed up into
        ``backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/`` before
        the migration runs, with blobs and exports hard-linked where the file
        system allows. If that backup cannot be written, nothing is migrated and
        the backup's own error is raised, its message saying so.

        A backup directory is refused rather than opened: opening would migrate
        or re-journal its database and break its manifest.

        Raises:
            NotAWorkspace: nothing there, no ``visionset.db`` in it, or it is a
                backup, which has to be restored before it is opened.
            WorkspaceCorrupt: the layout is there but unusable, or the
                pre-migration backup found the database damaged or a symbolic
                link under ``blobs/`` or ``exports/``.
            WorkspaceFormatTooNew: written by a later VisionSet.
            WorkspaceSchemaMismatch: its schema is not the one its stamp names, so
                it cannot be upgraded; refused before any backup is written.
            WorkspaceDiskFull: the pre-migration backup ran out of space.
            WorkspaceNotWritable: the pre-migration backup could not be written,
                or the workspace directory could not be opened to lock it.
            WorkspaceBusy: another connection held the database too long for the
                pre-migration snapshot.
            BackupDestinationRefused: the pre-migration backup's directory exists,
                or ``backups/`` is a file.
            BackupVerificationFailed: a blob does not match its name, or the
                snapshot failed its integrity check, so no backup was kept.
        """
        root = _resolved(path)
        db_path = root / DB_FILENAME
        blobs_dir = root / BLOBS_DIRNAME

        if not root.exists():
            raise NotAWorkspace(f"{root} does not exist")
        if not root.is_dir():
            raise NotAWorkspace(f"{root} is not a directory")
        if (root / BACKUP_MANIFEST_FILENAME).is_file():
            raise NotAWorkspace(
                f"{root} is a VisionSet backup, not a workspace, and opening it would change "
                f"it; restore it first with `visionset workspace restore {root} <new directory>`"
            )
        if not db_path.is_file():
            raise NotAWorkspace(
                f"{root} is not a VisionSet workspace (no {DB_FILENAME}); "
                f"create one with `visionset init`"
            )
        if blobs_dir.exists() and not blobs_dir.is_dir():
            raise WorkspaceCorrupt(f"{blobs_dir} is not a directory")

        metadata_store = metadata_store_factory(db_path)
        try:
            # Classified and rehearsed before anything is written, and before
            # initialize(), which would otherwise create a schema inside any
            # unrelated file that happens to be named visionset.db.
            upgrading = metadata_store.check_upgrade(workspace_row=True)
            stored = metadata_store.format_version
            if stored == UNINITIALIZED:
                raise WorkspaceCorrupt(
                    f"{db_path} exists but carries no VisionSet schema; open never creates one"
                )
            archive = database_archive_factory()
            if upgrading:
                with metadata_store.writer_exclusion():
                    _back_up_before_migrating(root, stored, archive)
                    metadata_store.initialize()
            else:
                metadata_store.initialize()
            with metadata_store.unit_of_work() as uow:
                rows = uow.workspaces.list()
            if len(rows) != 1:
                raise WorkspaceCorrupt(
                    f"{db_path} holds {len(rows)} workspace rows; expected exactly one"
                )
            # Recreated by the adapter if a zip or a clone dropped it empty.
            blob_store = blob_store_factory(blobs_dir)
        except WorkspaceSchemaMismatch as exc:
            metadata_store.close()
            if metadata_store_factory is not SqliteMetadataStore:
                raise
            raise WorkspaceSchemaMismatch(
                f"{exc}. `visionset workspace check {shlex.quote(str(root))}` lists what it "
                f"finds and says whether the workspace can be recovered into a new directory"
            ) from exc
        except BaseException:
            metadata_store.close()
            raise
        return cls(
            root,
            rows[0],
            metadata_store,
            blob_store,
            event_bus_factory(),
            image_processor_factory(),
            auth_provider_factory(metadata_store, rows[0].id),
            job_queue_factory(metadata_store),
            point_cloud_processor_factory(),
            derived_result_store_factory(root / DERIVED_DIRNAME),
        )

    @staticmethod
    def backups(
        *, database_archive_factory: DatabaseArchiveFactory = SqliteDatabaseArchive
    ) -> BackupService:
        """Back up, verify, restore, check and recover workspaces, none of which needs one open.

        A static method rather than a property of an open workspace: opening
        migrates, and a backup is most needed of a workspace this build would
        migrate. It lives here because this is where the default adapters are named.
        """
        return BackupService(database_archive_factory())

    # --- what the surfaces and the later services read --------------------

    @property
    def root(self) -> Path:
        """The directory this workspace was opened from. Always absolute.

        Authoritative, unlike ``workspace.root_dir``, which records where the
        workspace last was and is never rewritten on open.
        """
        return self._root

    @property
    def workspace(self) -> Workspace:
        return self._workspace

    @property
    def workspace_id(self) -> UUID:
        return self._workspace.id

    @property
    def metadata_store(self) -> MetadataStore:
        return self._metadata_store

    @property
    def blob_store(self) -> BlobStore:
        return self._blob_store

    @property
    def event_bus(self) -> EventBus:
        """Where the services announce what they did, once it has committed.

        Reached through the handle like every other port, so a service takes a
        ``WorkspaceService`` and still needs no second dependency to emit.
        """
        return self._event_bus

    @property
    def image_processor(self) -> ImageProcessor:
        """Decoding, dimensions and thumbnails for still images.

        Reached through the handle like every other port, which is what lets an
        ingest service take a ``WorkspaceService`` and still name no adapter —
        the rule this module exists to keep, and the reason a decoder is composed
        here rather than defaulted in the service that uses it.

        It is the only decoder a workspace has. Video never reaches this process:
        a client materializes frames from a clip that stays on its own machine
        and posts them as ordinary JPEGs, which arrive here as images like any
        other — see ``VideoImportService``.

        Nothing in the workspace layout corresponds to it. Like the event bus it
        leaves nothing on disk, and unlike the event bus it holds no state at all,
        so one per workspace is uniformity rather than isolation: two workspaces
        sharing a decoder would be harmless, and giving each its own costs nothing
        and means every port arrives the same way.
        """
        return self._image_processor

    @property
    def point_cloud_processor(self) -> PointCloudProcessor:
        """Decoding, metadata and top-down previews for single point-cloud scans.

        A port of its own beside :attr:`image_processor`, never a branch inside
        it: a scan has no pixels. Stateless, and composed here for the same
        reason the image processor is.
        """
        return self._point_cloud_processor

    @property
    def point_samples(self) -> PointSampleCache:
        """Thinned scans already decoded for a viewer, one cache per open workspace.

        Not a port: it holds nothing on disk and has nothing to swap. One per
        workspace rather than per process, so two open workspaces never answer
        from each other's memory.
        """
        return self._point_samples

    @property
    def derived_results(self) -> DerivedResultStore:
        """Answers kept only to give them sooner, in the workspace's ``derived/`` directory.

        Disposable: nothing may depend on an entry being there, and no record points at one.
        Reading it writes nothing, and the directory appears with the first answer published.
        ``ImageMeasurementService`` keeps image measurements in it.
        """
        return self._derived_results

    @property
    def recipe_assessments(self) -> AssessmentCache:
        """Format dry runs already made for recipe assessments, one cache per open workspace.

        Not a port: it holds nothing on disk. One per workspace so a service
        built per request still finds the last request's answer.
        """
        return self._recipe_assessments

    @property
    def selections(self) -> SelectionCache:
        """Selections already resolved for a page, one cache per open workspace.

        Not a port: it holds nothing on disk. One per workspace so a service built per
        request still finds the last page's members, and because an entry's change marker
        means something only to the store it came from.
        """
        return self._selections

    @property
    def split_previews(self) -> SplitPreviewCache:
        """Split previews already read for a page, one cache per open workspace.

        Not a port: it holds nothing on disk. One per workspace for the reasons
        :attr:`selections` is.
        """
        return self._split_previews

    @property
    def auth_provider(self) -> AuthProvider:
        """Whether a presented token may operate this workspace.

        The narrow seam all three delivery surfaces authenticate through, and the
        one port here that no kernel service uses: it exists for the layers above.
        It is composed here anyway, and has to be, because the alternative is a
        surface constructing ``StoredTokenAuthProvider`` itself — a delivery module
        naming a kernel adapter, which is exactly what this module exists to
        prevent.

        The first port derived from another rather than from the path: the default
        adapter reads the ``token`` table through the metadata store above, scoped
        to this workspace's id. It holds those two references and nothing else, so
        :meth:`close` has nothing to do here — closing the store closes what this
        reads through.

        Credentials are minted and revoked by ``TokenService``, never here.
        """
        return self._auth_provider

    @property
    def job_queue(self) -> JobQueue:
        """Where background work waits, and where a poller reads its state.

        The **sixth** port, appended last to both classmethods rather than
        inserted, which is the rule this class states about itself: the two
        constructors bind positionally, so a parameter added in the middle
        silently re-binds every one after it.

        The second port with no kernel-service caller, after the auth provider,
        and composed here for that port's reason rather than in spite of it: the
        alternative is a delivery module constructing ``SqliteJobQueue``, which is
        a surface naming a kernel adapter. Nothing in ``kernel/services`` enqueues
        anything — a service does its work, and *deciding* that some work should
        happen later is a question about the deployment, which is the surface's to
        answer.

        It has no line in the workspace layout above because its rows are in the
        database that does. :meth:`close` has nothing to do here either: closing
        the store closes what this writes through.
        """
        return self._job_queue

    @property
    def format_version(self) -> int:
        return self._metadata_store.format_version

    @contextmanager
    def unit_of_work(self) -> Iterator[UnitOfWork]:
        """One transaction, so that later services never reach for the store.

        Reached past the ``with`` only when the store committed, which is what
        lets :meth:`JobService.starting_on_write` report a start as made.
        """
        with self._metadata_store.unit_of_work() as uow:
            yield uow
        job_start_committed(uow)

    # --- workspace-level rules --------------------------------------------

    def normalize_project_name(self, name: str) -> str:
        """The canonical stored form: NFC, outer whitespace stripped, else as typed.

        NFC matters concretely: macOS filesystems hand out decomposed strings, so
        a name typed in Finder and the same name typed in a terminal are
        different byte sequences that must not become two projects. Internal
        whitespace is left alone — collapsing it would rewrite the user's input
        for no invariant.

        The rule itself is shared (:func:`normalize_name`) because every named
        entity answers "is this the same name?" the same way; what is specific to
        a project is the *uniqueness* below, not the normalization.

        Raises:
            InvalidName: the name is blank once stripped.
        """
        return normalize_name(name, what="project")

    def require_project_name(
        self, uow: UnitOfWork, name: str, *, exclude: UUID | None = None
    ) -> str:
        """The normalized name, or refuse it because this workspace already has it.

        The caller passes its own ``uow`` so that this check and the write that
        follows commit as one transaction. That matters more than it looks: a
        constraint violation ends its transaction, so a caller cannot insert
        first and translate the failure afterwards — see ``ConstraintViolated``.
        Hence two layers, and do not delete either. The index in ``_tables`` is
        the guarantee; this pre-check is the error message.

        ``exclude`` is the project being renamed, which may keep its own name.

        Raises:
            InvalidName: the name is blank.
            ProjectNameTaken: another project in this workspace holds it.
        """
        normalized = self.normalize_project_name(name)
        wanted = normalized.casefold()
        for project in uow.projects.list(self._workspace.id):
            if project.id != exclude and project.name.casefold() == wanted:
                raise ProjectNameTaken(f"a project named {project.name!r} already exists")
        return normalized

    # --- lifecycle ---------------------------------------------------------

    def close(self) -> None:
        """Release the metadata store's connections. Safe to call twice.

        The other ports are not closed and have nothing to close: the blob
        store addresses files by hash and opens them per call, the derived-result
        store opens its file per call, the event bus holds
        a list of callables, the two media processors hold nothing whatsoever, and
        the auth provider and the job queue each hold a reference to the store this
        line closes. Only the database keeps a connection. A frame iterator does own a running
        decoder, but it belongs to whoever asked for it, not to the workspace.
        """
        self._metadata_store.close()
        self._point_samples.clear()
        self._selections.clear()
        self._split_previews.clear()

    def __enter__(self) -> WorkspaceService:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def _back_up_before_migrating(root: Path, stored: int, archive: DatabaseArchive) -> None:
    latest = archive.latest_format_version
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    name = f"pre-migration-v{stored}-to-v{latest}-{stamp}-{uuid4().hex[:8]}"
    try:
        summary = BackupService(archive).back_up_before_migrating(
            root, root / BACKUPS_DIRNAME / name
        )
    except VisionSetError as exc:
        # Same class, so the code is unchanged; the sentence says why an open wrote at all.
        raise type(exc)(
            f"VisionSet backs a workspace up before migrating it from format_version "
            f"{stored} to {latest}, and that backup failed, so the workspace was left "
            f"unchanged: {exc}"
        ) from exc
    if summary.missing:
        _logger.warning(
            "the workspace lacks %d file(s) its database names, so the backup taken before "
            "upgrading it lacks them too, and restoring %s needs a partial restore",
            len(summary.missing),
            summary.path,
        )


@contextmanager
def _alone(root: Path) -> Iterator[None]:
    try:
        with storage_faults("creating the workspace", "directory"):
            held = hold_alone(root)
    except DirectoryInUse as exc:
        raise WorkspaceBusy(
            f"{root} is in use by another VisionSet, so no workspace was created there. "
            f"Nothing was changed; try again once the other one is done"
        ) from exc
    with held:
        yield


def _remove_if_empty(root: Path) -> None:
    with suppress(OSError):
        root.rmdir()


def _undo_init(root: Path, *, created_root: bool) -> None:
    """Remove what a failed ``init`` created, and nothing else.

    ``init`` only ever runs against a directory it made or found empty, so there
    is nothing of the user's to lose here. Best-effort: the original failure is
    the interesting one and must not be masked by a cleanup error.
    """
    try:
        if created_root:
            shutil.rmtree(root, ignore_errors=True)
            return
        (root / DB_FILENAME).unlink(missing_ok=True)
        for sidecar in DB_SIDECAR_FILENAMES:
            (root / sidecar).unlink(missing_ok=True)
        shutil.rmtree(root / BLOBS_DIRNAME, ignore_errors=True)
    except OSError:
        pass
