# usage: from visionset.kernel.services import ProjectService
"""Projects: the aggregate root, and the dataset that is inseparable from it.

A project owns everything downstream of it — schema, sources, assets, batches,
task groups, annotations — and exactly one Dataset, which *is* the curated state
of the project rather than a thing kept beside it. That 1:1 relation is the
invariant this module exists to keep, and it shapes three decisions:

- **Creation is atomic.** The project row and its dataset row are written in one
  transaction, so a failure on either leaves neither. This service is also the
  *only* way to create a project; ``WorkspaceService`` deliberately has no
  ``create_project``, because a second door would be a door to a dataset-less
  project.
- **The dataset mirrors the project's name**, and :meth:`ProjectService.rename`
  moves both together. Letting them drift would make "the dataset is the
  project's curated state" a claim the data no longer supports.
- **Deletion cascades metadata and stops there.** The blob store is never
  touched — see :meth:`ProjectService.delete`.

Composition follows the rule in ``docs/content/workspaces.md``: this service takes an
open :class:`WorkspaceService` and nothing else, and reaches the ports through
it. It never names an adapter.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from visionset.kernel.domain import (
    PROMOTABLE_PROGRESS,
    SETTLED_PROGRESS,
    UNENCODABLE_TEXT,
    AssetProgress,
    BatchState,
    ClassCount,
    Dataset,
    Project,
    ProjectDigest,
    ProjectPreview,
    ProjectStage,
    ProjectStats,
    ReleaseDigest,
    is_encodable,
    normalize_name,
)
from visionset.kernel.errors import (
    ConfirmationRequired,
    ConstraintViolated,
    InvalidName,
    ProjectNameTaken,
    ProjectNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.batch_service import jobs_of
from visionset.kernel.services.schema_service import SchemaService
from visionset.kernel.services.summary_service import latest_activity
from visionset.kernel.services.workspace_service import WorkspaceService

#: SQLite's own wording when ``uq_project_workspace_name`` refuses a write. The
#: adapter hands the message through verbatim, and it is the only way to tell a
#: name collision apart from any other constraint — see ``_as_name_collision``.
_NAME_INDEX_MESSAGE = "project.workspace_id, project.name"


class ProjectService:
    """Create, read, rename and delete projects in one workspace."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._schemas = SchemaService(workspace)

    # --- reading -----------------------------------------------------------

    def get(self, project_id: UUID) -> Project:
        """The project with that id.

        Raises:
            ProjectNotFound: no such project in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            return self._require(uow, project_id)

    def get_by_name(self, name: str) -> Project:
        """The project an operator would name, resolved case-insensitively.

        Here rather than in a surface, on ``TokenService.get_by_name``'s
        precedent, because the comparison is not obvious and it is not the only
        one: a project name is unique **case-insensitively** while a release tag
        is case-sensitive. A CLI or an MCP tool that re-derived either rule from
        prose would be a second spelling of it, free to drift from the index that
        actually enforces it.

        Raises:
            InvalidName: the name is blank once stripped.
            ProjectNotFound: no project in this workspace holds that name.
        """
        with self._workspace.unit_of_work() as uow:
            return self.require_project_named(uow, name)

    def list(self) -> list[Project]:
        """Every project in this workspace, in the order they were created."""
        with self._workspace.unit_of_work() as uow:
            return uow.projects.list(self._workspace.workspace_id)

    def preview(self, project_id: UUID) -> ProjectPreview | None:
        """The image that stands for this project, or ``None`` when it has none.

        Raises:
            ProjectNotFound: no such project in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            self._require(uow, project_id)
            return self._preview(uow, project_id)

    def previews(self) -> dict[UUID, ProjectPreview]:
        """Each project's preview, keyed by project id; a project with no image is absent.

        One walk for a whole listing, so the caller does not open a unit of work
        per row. The cost is one batch query per project plus one asset read per
        previewed project — the scale ``stats`` already accepts, for its reason.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            found: dict[UUID, ProjectPreview] = {}
            for project in uow.projects.list(self._workspace.workspace_id):
                preview = self._preview(uow, project.id)
                if preview is not None:
                    found[project.id] = preview
            return found

    @staticmethod
    def _preview(uow: UnitOfWork, project_id: UUID) -> ProjectPreview | None:
        for batch in uow.batches.list(project_id):
            if not batch.asset_ids:
                continue
            asset = uow.assets.get(batch.asset_ids[0])
            if asset is None:
                raise WorkspaceCorrupt(
                    f"batch {batch.name!r} holds asset {batch.asset_ids[0]}, which is not stored"
                )
            return ProjectPreview(asset_id=asset.id, thumbnail_hash=asset.thumbnail_hash)
        return None

    def resolve(self, reference: str) -> Project:
        """The project a reference names, by id if it parses as one, else by name.

        A project whose name is a well-formed UUID string is unreachable by name;
        the same string reaches it as an id.

        Raises:
            InvalidName: the reference is not a UUID and is blank once stripped.
            ProjectNotFound: no project in this workspace matches.
        """
        try:
            project_id = UUID(reference)
        except ValueError:
            return self.get_by_name(reference)
        return self.get(project_id)

    def get_dataset(self, project_id: UUID) -> Dataset:
        """The one dataset belonging to that project.

        Raises:
            ProjectNotFound: no such project in this workspace.
            WorkspaceCorrupt: the project has no dataset, or more than one.
        """
        with self._workspace.unit_of_work() as uow:
            project = self._require(uow, project_id)
            return self.require_dataset(uow, project.id)

    def stats(self, project_id: UUID) -> ProjectStats:
        """What the project holds, counted — overall and per label class.

        The sibling of ``DatasetService.stats``, and the difference is the *set*
        being counted. That one walks the curated trunk, which an asset reaches
        only by being promoted out of a completed batch; this one walks every
        asset in the project. A project mid-annotation has a full first number
        and a zero second one, and both are true.

        Derived on every call, never cached, for the reason ``DatasetStats``
        gives: a stored aggregate is a second source of truth for something a
        walk already answers. There is no caching layer here and none is
        warranted yet — the cost below is one indexed read plus one per asset,
        and a cache would need invalidating on every annotation write, which is
        the hottest path in the product.

        ``class_count`` comes off the **schema**, not off the annotations. Which
        classes exist is a fact about the ontology, and a project that has just
        declared five classes and labeled nothing has five of them.

        ``last_ingest_at`` comes off the assets this walk has already read, so it
        costs no extra query. It is NULL when no asset records an arrival, which
        means *unknown* rather than *never* — see the field's own note.

        One walk per asset — the N+1 ``JobService.project_progress`` already accepts
        at this scale, and for the same reason: keeping a query language out of
        ``Repository`` is worth more than the round trips cost. When it does start to
        cost, the fix is a method on the port (``annotations.count_for_project``)
        implemented in the adapter, never a SQLAlchemy import in a service.

        Raises:
            ProjectNotFound: no such project in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            project = self._require(uow, project_id)
            active = self._schemas.active(uow, project.id)
            assets = uow.assets.list(project.id)
            annotations = 0
            annotated_assets = 0
            per_class: dict[str, list[int]] = {}
            for asset in assets:
                found = uow.annotations.list(asset.id)
                if not found:
                    continue
                annotated_assets += 1
                annotations += len(found)
                # Distinct classes first, so the per-asset tally counts each
                # class once however many times it was drawn on this asset.
                for label_class in {annotation.label_class for annotation in found}:
                    per_class.setdefault(label_class, [0, 0])[1] += 1
                for annotation in found:
                    per_class[annotation.label_class][0] += 1
        # Off the assets already read, so "when did data last arrive" costs no
        # round trip. ``max`` of an empty sequence raises, and an asset with no
        # recorded arrival is filtered out rather than defaulted, so a project
        # holding only those reads NULL — unknown, not the epoch.
        arrivals = [asset.ingested_at for asset in assets if asset.ingested_at is not None]
        return ProjectStats(
            project_id=project.id,
            asset_count=len(assets),
            annotated_asset_count=annotated_assets,
            annotation_count=annotations,
            class_count=0 if active is None else len(active.classes),
            per_class=tuple(
                ClassCount(label_class=name, annotations=counts[0], assets=counts[1])
                for name, counts in per_class.items()
            ),
            last_ingest_at=max(arrivals) if arrivals else None,
        )

    def digests(self) -> dict[UUID, ProjectDigest]:
        """Each project's listing numbers, keyed by project id, in one unit of work.

        What a dense project table needs per row and ``GET /projects`` did not
        carry: size, how far along, what is waiting on whom, what was released,
        and where the project stands (:class:`ProjectStage`, whose docstring owns
        the rule). One transaction for the whole workspace, for ``previews``'s
        reason - a unit of work per row is a ``Session`` per row - and by reading
        the repositories directly, the way ``SummaryService.summary`` does.

        Nothing here invents a definition. Asset and class counts are
        ``stats``'s, the labeled count is ``annotation_totals`` (the aggregate
        ``SummaryService`` already prefers to a per-asset walk), the frames that
        wait on a reviewer are the ones that service raises
        ``AttentionKind.REVIEW_PENDING`` for, the "still to label" test is
        ``SETTLED_PROGRESS``, and the date is ``summary_service.latest_activity``,
        the feed's own list of what counts as something happening.

        Two rules are this method's own, and both are the domain's existing
        answer asked a new way.

        **A completed batch is "to promote"** when it holds an asset that
        ``DatasetService.promote`` would still add: one whose progress is in
        ``PROMOTABLE_PROGRESS`` and which is not in the trunk. That is the
        union ``promote`` documents - "what this batch has that the trunk does
        not" - and it is what ``BatchOut.promoted_asset_count`` counts against,
        so a ``skipped`` frame, which promotion deliberately leaves behind, never
        keeps a project in that stage. The consequence is the one ``promote``
        states: an asset a curator took back out is promotable again, so the
        stage will name it.

        **The trunk is "unreleased"** when it is non-empty and either no release
        exists or the change log holds an entry *after* the newest release. The
        log is used, not the trunk's size, because it is the domain's record of
        every mutation (``DatasetService`` appends one per promotion and per
        removal): a size comparison cannot see one asset removed and another
        promoted, and would call that trunk released. The log is trusted here
        only to *describe*; it gates nothing, which is the line
        ``promote`` draws against making the audit record load-bearing.

        Cost: one asset read, one aggregate, and a walk of the batches, jobs,
        schema versions, dataset members, releases and change log per project -
        the N+1 per project ``previews`` and ``SummaryService.summary`` already
        document and accept, for their reason.
        """
        with self._workspace.unit_of_work() as uow:
            return {
                project.id: self._digest(uow, project)
                for project in uow.projects.list(self._workspace.workspace_id)
            }

    def _digest(self, uow: UnitOfWork, project: Project) -> ProjectDigest:
        assets = uow.assets.list(project.id)
        active = self._schemas.active(uow, project.id)
        dataset = self.require_dataset(uow, project.id)
        # ``DatasetService.member_asset_ids`` is the named spelling of this line.
        # It cannot be imported here - ``dataset_service`` imports this module -
        # and a one-line read of ``dataset_member`` is cheaper than a cycle.
        trunk = {member.asset_id for member in uow.dataset_members.list(dataset.id)}
        batches = uow.batches.list(project.id)

        frames_left = 0
        frames_in_review = 0
        to_promote = False
        for batch in batches:
            if batch.state is BatchState.IN_ANNOTATION:
                for job in jobs_of(uow, batch):
                    for progress in job.progress.values():
                        if progress is AssetProgress.REVIEW_PENDING:
                            frames_in_review += 1
                        elif progress not in SETTLED_PROGRESS:
                            frames_left += 1
            elif batch.state is BatchState.COMPLETED and not to_promote:
                to_promote = any(
                    progress in PROMOTABLE_PROGRESS and asset_id not in trunk
                    for job in jobs_of(uow, batch)
                    for asset_id, progress in job.progress.items()
                )

        releases = uow.releases.list(dataset.id)
        newest = max(releases, key=lambda release: release.created_at, default=None)
        changes = uow.dataset_changes.list(dataset.id)
        changed_since = newest is not None and any(
            change.occurred_at > newest.created_at for change in changes
        )

        if not assets:
            stage = ProjectStage.EMPTY
        elif frames_in_review:
            stage = ProjectStage.IN_REVIEW
        elif frames_left:
            stage = ProjectStage.ANNOTATING
        elif to_promote:
            stage = ProjectStage.TO_PROMOTE
        elif trunk and (newest is None or changed_since):
            stage = ProjectStage.UNRELEASED
        elif not trunk:
            stage = ProjectStage.NOT_STARTED
        else:
            stage = ProjectStage.UP_TO_DATE

        return ProjectDigest(
            asset_count=len(assets),
            annotated_asset_count=uow.annotation_totals(project.id).annotated_assets,
            class_count=0 if active is None else len(active.classes),
            batch_count=len(batches),
            frames_left=frames_left,
            frames_in_review=frames_in_review,
            dataset_asset_count=len(trunk),
            latest_release=(
                None
                if newest is None
                else ReleaseDigest(
                    tag=newest.tag,
                    asset_count=newest.asset_count,
                    published_at=newest.created_at,
                )
            ),
            last_activity_at=latest_activity(uow, project, assets),
            stage=stage,
        )

    # --- writing -----------------------------------------------------------

    def create(self, name: str, description: str | None = None) -> Project:
        """Add a project and its empty dataset, both or neither.

        Raises:
            InvalidName: the name is blank once stripped, or the description holds
                text UTF-8 cannot encode.
            ProjectNameTaken: another project in this workspace holds it.
        """
        if description is not None and not is_encodable(description):
            raise InvalidName(f"a project description must not hold {UNENCODABLE_TEXT}")
        try:
            with self._workspace.unit_of_work() as uow:
                resolved = self._workspace.require_project_name(uow, name)
                project = uow.projects.add(
                    Project(
                        workspace_id=self._workspace.workspace_id,
                        name=resolved,
                        description=description,
                        created_at=datetime.now(UTC),
                    )
                )
                uow.datasets.add(Dataset(project_id=project.id, name=resolved))
                return project
        except ConstraintViolated as exc:
            raise self._as_name_collision(exc, name) from exc

    def rename(self, project_id: UUID, name: str) -> Project:
        """Give a project a new name, and its dataset the same one.

        Renaming to the name it already has is not a collision, so correcting
        only the case of a name works.

        Raises:
            ProjectNotFound: no such project in this workspace.
            InvalidName: the name is blank once stripped.
            ProjectNameTaken: a *different* project in this workspace holds it.
        """
        return self.update(project_id, name=name)

    def update(
        self,
        project_id: UUID,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> Project:
        """Edit a project's name, description, or both, in one unit of work.

        ``None`` means *leave this alone*. A description blank once stripped
        clears it, being the one shape an emptied form field can send; any other
        is kept as written. A new name renames the dataset with it, as
        :meth:`rename` does; the dataset's own description is not touched.

        Raises:
            ProjectNotFound: no such project in this workspace.
            InvalidName: the name is blank once stripped, or the description holds
                text UTF-8 cannot encode.
            ProjectNameTaken: a *different* project in this workspace holds it.
        """
        try:
            with self._workspace.unit_of_work() as uow:
                project = self._require(uow, project_id)
                if description is not None and not is_encodable(description):
                    raise InvalidName(f"a project description must not hold {UNENCODABLE_TEXT}")
                changes: dict[str, str | None] = {}
                if name is not None:
                    resolved = self._workspace.require_project_name(uow, name, exclude=project.id)
                    dataset = self.require_dataset(uow, project.id)
                    uow.datasets.update(dataset.model_copy(update={"name": resolved}))
                    changes["name"] = resolved
                if description is not None:
                    changes["description"] = description if description.strip() else None
                if not changes:
                    return project
                return uow.projects.update(project.model_copy(update=changes))
        except ConstraintViolated as exc:
            raise self._as_name_collision(exc, name or "") from exc

    def delete(self, project_id: UUID, *, confirm: bool = False) -> None:
        """Remove a project and everything downstream of it. Metadata only.

        The cascade is the database's: every foreign key into the project
        subtree is ``ON DELETE CASCADE``, so one statement takes the schema,
        sources, ingest jobs, assets, annotations, batches, task groups, the
        dataset, its members, its change log and its releases.

        **Blobs are never destroyed.** Content is addressed by hash and shared
        across projects — the same bytes ingested twice are one blob — so no
        project can know whether it is the last owner. A release that named a
        hash keeps its bytes on disk even after the release row is gone; a
        reclaim pass needs workspace-wide reachability and does not exist in M1.

        Raises:
            ProjectNotFound: no such project in this workspace.
            ConfirmationRequired: ``confirm`` was not ``True``.
        """
        with self._workspace.unit_of_work() as uow:
            project = self._require(uow, project_id)
            if not confirm:
                raise ConfirmationRequired(
                    f"deleting project {project.name!r} destroys its dataset, annotations and "
                    f"releases; confirm to proceed"
                )
            uow.projects.delete(project.id)

    # --- lookups shared by the operations above ----------------------------

    def _require(self, uow: UnitOfWork, project_id: UUID) -> Project:
        """The project, or refuse because this workspace does not have it.

        A project belonging to another workspace reads as missing rather than as
        forbidden: this service speaks for one workspace, and anything outside it
        is not its to describe.
        """
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != self._workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
            )
        return project

    def require_project_named(self, uow: UnitOfWork, name: str) -> Project:
        """The project holding that name, compared the way the index compares.

        Unicode case folding here, ASCII ``COLLATE NOCASE`` in the index — the
        service is where the normalized string is in hand, so it is the stricter
        of the two. ``require_project_name`` is its opposite number and answers a
        different question: that one refuses a name because it is *taken*, this
        one resolves a name because it is.

        Public, and taking a ``uow``, for the reason ``JobService.require_job``
        is: a caller resolving a project inside its own transaction must not have
        to spell the comparison a second time.
        """
        wanted = normalize_name(name, what="project", lookup=True).casefold()
        for project in uow.projects.list(self._workspace.workspace_id):
            if project.name.casefold() == wanted:
                return project
        raise ProjectNotFound(
            f"no project named {name!r} in workspace {self._workspace.workspace.name!r}"
        )

    def require_dataset(self, uow: UnitOfWork, project_id: UUID) -> Dataset:
        """The project's one dataset.

        Anything other than exactly one row means the 1:1 invariant was broken on
        disk. Picking the first would hide that, so it is reported instead.

        Public, and taking a ``uow``, for the reason ``JobService.require_job``
        is: ``DatasetService`` has to resolve project to dataset *inside its own
        transaction* before it writes membership, and a second spelling of the
        1:1 rule is a second place for it to be got wrong.

        Raises:
            WorkspaceCorrupt: the project has no dataset, or more than one.
        """
        datasets = uow.datasets.list(project_id)
        if len(datasets) != 1:
            raise WorkspaceCorrupt(
                f"project {project_id} has {len(datasets)} datasets; expected exactly one"
            )
        return datasets[0]

    def _as_name_collision(
        self, exc: ConstraintViolated, name: str
    ) -> ProjectNameTaken | ConstraintViolated:
        """Re-raise the name index's complaint in the vocabulary callers expect.

        Two processes can both pass ``require_project_name`` and then race to
        insert; the loser is refused by the unique index, one layer below where
        the pre-check runs. The violation ends its transaction, so this can only
        happen outside the ``with`` block — see ``ConstraintViolated``. Any other
        constraint is not this service's to reinterpret and travels on unchanged.
        """
        if _NAME_INDEX_MESSAGE in str(exc):
            return ProjectNameTaken(f"a project named {name!r} already exists")
        return exc
