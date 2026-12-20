# usage: from visionset.server.models import ProjectOut, ProjectPage
"""The shapes this API speaks: every request body, every response body.

One module rather than one per router, because these are the contract's *nouns*
— the things that become TypeScript types in ``frontend/ui-core`` — and one file
answers "what does this API speak?" without opening ten routers.
``LabelClassBody`` is already shared by two routers today. The inference wire
(providers, connections, suggestions, detections and the runtime) is the one
exception, in ``inference_models.py``: it grows with the multi-task inference
contracts, and this file is at the repository's tracked-file size limit.

**Every class docstring in here is one short, plain sentence**, for the reason
``ErrorBody``'s already says: a model's docstring is copied verbatim into
``openapi.json``, so RST markup ships as literal backticks to every consumer and
a paragraph of design reasoning ships as API documentation. The reasoning lives
in comments, which do not travel.

**A wire model is not a domain model, and the separation is deliberate.** Three
things go wrong when a route returns a ``kernel.domain`` class directly:

1. **Docstrings ship verbatim** — see above. ``AnnotationSchema``'s own are
   written for a reader of the kernel, and rewriting them for a server reason is
   the tail wagging the dog.
2. **Domain-internal aliases become public components.** A PEP 695
   ``type X = ...`` alias emits a *named* schema into ``components``; the domain's
   ``AttributeValue`` would land there. Spelling a union inline emits an
   anonymous one on the field instead. This bites inside this module too, which
   is why ``AttributeBody.kind`` carries no alias.
3. **Defaults make response fields optional.** ``AnnotationSchema.classes`` has a
   default, so a generated client would type it ``classes?: LabelClass[]`` for a
   field that is always present. A response model with no defaults says what it
   means.

So a field reaches a client because somebody put it here, never because somebody
added it to an entity. That is the ``visionset token list`` rule — name the
columns one at a time — applied to the wire.
"""

from __future__ import annotations

import base64
from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from datetime import datetime
from typing import Annotated, Any, Final, Literal, Self, assert_never
from uuid import UUID

from fastapi import Query
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    PrivateAttr,
    StrictBool,
    StrictFloat,
    StrictInt,
    model_validator,
)

from visionset.formats.matrix import Evidence, FormatMatrix, MatrixRow
from visionset.inference import (
    PreLabelExclusionReason,
    PreLabelPlan,
    ProposalSet,
)
from visionset.kernel.domain import (
    DEFAULT_EXTRACTION_FPS,
    MAX_ASSOCIATION_GAP,
    MAX_TRACKING_OCCURRENCES,
    AcceptIntent,
    ActivityEntry,
    ActivityKind,
    Annotation,
    AnnotationJob,
    AnnotationJobState,
    AnnotationReplacement,
    AnnotationSchema,
    AnnotationSummary,
    Asset,
    AssetAction,
    AssetCalibration,
    AssetDepth,
    AssetProgress,
    AssetSort,
    AssociationParameters,
    AttentionItem,
    AttentionKind,
    Attribute,
    AugmentFamily,
    AugmentOp,
    AugmentOperation,
    AugmentParameter,
    AugmentStep,
    BackgroundJob,
    BackgroundJobState,
    BalancePolicy,
    Batch,
    BatchAction,
    BatchState,
    BboxGeometry,
    BlockingAsset,
    BySegments,
    BySize,
    Calibration,
    CameraIntrinsics,
    ChangeKind,
    ClassBalance,
    ClassCompatibility,
    ClassCount,
    ClassExportStatus,
    ClassificationGeometry,
    ClassSelectionAccounting,
    ComponentRole,
    Cuboid3DGeometry,
    Dataset,
    DatasetChange,
    DatasetStats,
    DepthAttachment,
    DepthLossKind,
    DepthOrigin,
    DepthRule,
    DraftAttribute,
    DraftLabelClass,
    ExecutorStatus,
    ExecutorVariable,
    ExportCompatibility,
    ExportTarget,
    FrameOccurrence,
    Geometry,
    GeometryType,
    ImageFormat,
    InferenceComponent,
    InferenceProvenance,
    IngestFailure,
    IngestFailureKind,
    IngestJob,
    IngestState,
    ItemFailure,
    JobAction,
    KeypointsGeometry,
    LabelClass,
    LabelKind,
    LabelPolicy,
    Liveness,
    LossPolicy,
    MaskGeometry,
    MembershipChange,
    Modality,
    ModalityCompatibility,
    ModelCapability,
    ObbGeometry,
    ObservedFrame,
    ObservedLabel,
    OriginComponent,
    ParameterKind,
    Partition,
    PlumbBobDistortion,
    PointCloudFormat,
    PointCloudMetadata,
    PolygonGeometry,
    Polyline3DGeometry,
    PolylineGeometry,
    PreLabelConfirmation,
    PreLabelRun,
    PreprocessingHints,
    PreprocessingPreview,
    PreprocessingRecipe,
    PreviewLoss,
    Project,
    ProjectDigest,
    ProjectPreview,
    ProjectStage,
    ProjectStats,
    ProjectSummary,
    Proposal,
    ProposalOrigin,
    QualityIssue,
    QualityReport,
    QualityScope,
    QualitySeverity,
    ReasonCode,
    RecipeAssessment,
    RecipeCounts,
    RecipePreset,
    RecipeSpec,
    RecipeUsage,
    Release,
    ReleaseDigest,
    ReleaseVerification,
    ResizeStep,
    ResizeStrategy,
    ResumeKind,
    ResumeTarget,
    ScanFrame,
    SchemaChange,
    SchemaChangePreview,
    SchemaDiff,
    SchemaDraft,
    SchemaProvenance,
    SchemaPublication,
    SemanticEffect,
    SensorExtrinsics,
    SequenceRange,
    SingleJob,
    Source,
    SourceKind,
    SplitAssignment,
    SplitFoldReport,
    SplitGrouping,
    SplitRecipe,
    SplitReport,
    SplitWarning,
    Step,
    StepCompatibility,
    StepDraw,
    SuggestionSource,
    Task,
    TimeRange,
    TrackDetail,
    TrackingAuth,
    TrackingMode,
    TrackingServer,
    TrackingStatus,
    TrackProposal,
    TrackProposalFrame,
    TrackProposalOrigin,
    TrackProposalSet,
    TrackStatus,
    TransformedAnnotation,
    Verdict,
    VertexVisibilities,
    VideoImport,
    VideoImportState,
    VideoMetadata,
    VideoProvenance,
    WorkspaceSettings,
    WorkspaceSummary,
    WorkspaceTotals,
    asset_actions,
    asset_withheld,
    batch_actions,
    check_vertex_visibility,
    draw_values,
    job_actions,
    optional_visibility_field,
    require_one_batch_target,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.ports import Exporter, depth_writing_of, supported_modalities_of
from visionset.kernel.services import ProposalAcceptance, TrackProposalAcceptance
from visionset.server.page import Page, T
from visionset.server.spec_models import (
    DraftKeypointSpecBody,
    DraftTextSpecBody,
    KeypointSpecBody,
    TextSpecBody,
)

# Client-supplied labels on the wire. The domain refuses a blank name and
# nothing longer, so without this a client could store a megabyte as a batch
# name. 255 is the common ceiling on a filename, which is what a display name
# usually is, and no label a person types comes near it.
WIRE_TEXT_MAX_LENGTH: Final = 255
WireText = Annotated[str, Field(max_length=WIRE_TEXT_MAX_LENGTH)]

# A gate is a query parameter and never a body field, so a client that gets a 409
# resubmits the *identical* request with one extra parameter — which is what
# ``docs/content/api.md``'s retry table promises. The route passes it straight to the
# service: the refusal belongs to the kernel, and a pre-check here would be a
# second copy of a rule that already has an owner.
ConfirmQuery = Annotated[
    bool,
    Query(description="Required to destroy data. The kernel refuses the request without it."),
]

DestructiveQuery = Annotated[
    bool,
    Query(description="Required when the new version narrows the labeling contract."),
]


# Paging is on the batch asset listing and nowhere else, because that is the one
# collection that can hold fifty thousand frames — M5's gallery is the caller.
# The others are small by construction and get these when a caller appears.
#
# Say the honest thing out loud: **this bounds the response, not the read.** The
# kernel has no windowed read, so ``window`` slices a full list and ``total`` is
# the full count. That is worth doing anyway — a gallery must not be sent every
# frame at once — but it is not a cheap query, and pretending otherwise is what
# ``docs/content/api.md`` warned against. When the *read* starts to cost, ``window`` is
# replaced by a port method and none of this moves.
LimitQuery = Annotated[
    int | None,
    Query(ge=1, description="How many items to return. Everything from `offset` on by default."),
]

OffsetQuery = Annotated[
    int,
    Query(ge=0, description="How many items to skip. Counts from the start of the collection."),
]

ProgressQuery = Annotated[
    list[AssetProgress] | None,
    Query(description="Keep only assets in these states. Repeat the parameter per state."),
]
AssetSearchQuery = Annotated[
    str | None,
    Query(min_length=1, description="Keep only assets whose file name contains this text."),
]
LabelClassQuery = Annotated[
    list[str] | None,
    Query(description="Keep only assets carrying a label of any class named. Repeatable."),
]
ReleaseFilterQuery = Annotated[
    UUID | None,
    Query(description="Keep only the assets this release of the dataset names."),
]
JobQuery = Annotated[
    UUID | None,
    Query(description="Keep only the assets this job carries. Omit for the whole batch."),
]
GeometriesQuery = Annotated[
    list[GeometryType] | None,
    Query(
        description=(
            "Which of the model's shapes the run would write — `PreLabelRequest.geometries`, "
            "for the plan. Repeat the parameter per shape. Omit for every shape the model "
            "produces."
        ),
    ),
]
SortQuery = Annotated[
    AssetSort,
    Query(
        description=(
            "`membership` is stored order; `confidence` is lowest model confidence "
            "first, unscored last, ties in membership order."
        )
    ),
]


def window(items: list[T], *, limit: int | None, offset: int) -> list[T]:
    """The slice ``limit`` and ``offset`` ask for, out of everything that matched.

    An offset past the end is an empty window, never an error: a client walking
    a collection that shrank under it should stop, not fail.
    """
    return items[offset:] if limit is None else items[offset : offset + limit]


# --- projects ----------------------------------------------------------------


# ``workspace_id`` is deliberately absent: the server serves exactly one
# workspace, so it would be the same constant on every response ever sent.
class ProjectOut(BaseModel):
    """A project.

    `thumbnail_asset_id` names the image that stands for the project in a
    listing — the first asset of its earliest batch that has one — and
    `thumbnail_hash` is that asset's cached preview. Both are null for a
    project with no images; the id set with a null hash means the asset has no
    cached preview, so there is nothing to fetch.

    `created_at` is when the project was made, in UTC; null for a project
    written before the workspace recorded it.
    """

    id: UUID
    name: str
    description: str | None
    thumbnail_asset_id: UUID | None
    thumbnail_hash: str | None
    created_at: datetime | None

    @classmethod
    def of(cls, project: Project, preview: ProjectPreview | None) -> Self:
        # Field by field, never ``model_validate(project, from_attributes=True)``:
        # a field added to ``Project`` must not widen the public contract by
        # accident. Publishing one is an edit here.
        return cls(
            id=project.id,
            name=project.name,
            description=project.description,
            thumbnail_asset_id=preview.asset_id if preview else None,
            thumbnail_hash=preview.thumbnail_hash if preview else None,
            created_at=project.created_at,
        )


class ReleaseDigestOut(BaseModel):
    """The newest release of a project's dataset, as a list row shows it.

    `published_at` is when the release was made, in UTC. `asset_count` is the
    size of what was frozen, not of the dataset as it stands now.
    """

    tag: str
    asset_count: int
    published_at: datetime

    @classmethod
    def of(cls, release: ReleaseDigest) -> Self:
        return cls(
            tag=release.tag,
            asset_count=release.asset_count,
            published_at=release.published_at,
        )


class ProjectDigestOut(BaseModel):
    """A project's numbers for a listing row, computed by the kernel.

    `asset_count` is every asset in the project, in the dataset or not;
    `annotated_asset_count` those carrying at least one annotation, and
    `annotated_fraction` their share in 0..1 (0 for a project with no assets).
    `class_count` is the classes of the active schema version, 0 with none.

    `frames_left` and `frames_in_review` count frames across the project's
    `in_annotation` batches: still to be labeled, and waiting on a reviewer.
    `dataset_asset_count` is the dataset's size now, and `latest_release` its
    newest release, null if there is none. `last_activity_at` is the newest of
    an asset's arrival, a schema version, a release and a promotion, null when
    none is recorded.

    `stage` says where the project is, first match wins: `empty` (no assets),
    `in_review` (frames await review), `annotating` (frames await labeling),
    `to_promote` (a completed batch has labeled assets not yet in the dataset),
    `unreleased` (the dataset is non-empty and has no release, or has changed
    since the newest one), `not_started` (assets, but nothing in the dataset),
    `up_to_date`. It describes the project and is not a capability: it says
    nothing about what may be done, and a client must not use it to enable or
    disable an action.
    """

    asset_count: int
    annotated_asset_count: int
    annotated_fraction: float
    class_count: int
    batch_count: int
    frames_left: int
    frames_in_review: int
    dataset_asset_count: int
    latest_release: ReleaseDigestOut | None
    last_activity_at: datetime | None
    stage: ProjectStage

    @classmethod
    def of(cls, digest: ProjectDigest) -> Self:
        return cls(
            asset_count=digest.asset_count,
            annotated_asset_count=digest.annotated_asset_count,
            annotated_fraction=digest.annotated_fraction,
            class_count=digest.class_count,
            batch_count=digest.batch_count,
            frames_left=digest.frames_left,
            frames_in_review=digest.frames_in_review,
            dataset_asset_count=digest.dataset_asset_count,
            latest_release=(
                None
                if digest.latest_release is None
                else ReleaseDigestOut.of(digest.latest_release)
            ),
            last_activity_at=digest.last_activity_at,
            stage=digest.stage,
        )


class ProjectListItemOut(ProjectOut):
    """A project as the list carries it: every `ProjectOut` field, plus its digest.

    Only `GET /projects` returns this. The single-project routes stay on
    `ProjectOut`, because the digest costs a walk of the project's batches and
    jobs that a read, a create or a rename has no use for.
    """

    digest: ProjectDigestOut

    @classmethod
    def listed(
        cls, project: Project, preview: ProjectPreview | None, digest: ProjectDigest
    ) -> Self:
        # Field by field, for ``ProjectOut.of``'s reason.
        return cls(
            id=project.id,
            name=project.name,
            description=project.description,
            thumbnail_asset_id=preview.asset_id if preview else None,
            thumbnail_hash=preview.thumbnail_hash if preview else None,
            created_at=project.created_at,
            digest=ProjectDigestOut.of(digest),
        )


class ProjectPage(Page[ProjectListItemOut]):
    """A page of projects, each with its digest."""


class ProjectCreate(BaseModel):
    """What creating a project needs."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str | None = None


class ProjectUpdate(BaseModel):
    """A partial edit. A field omitted or null means *leave this alone*.

    `name` renames the project's dataset with it. `description` set to a blank
    string clears it.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None


# --- workspace settings ------------------------------------------------------


class TrackingServerOut(BaseModel):
    """The tracking server's scheme, host and port. Never its path, query or credentials.

    `host` is null for a scheme that names no host, such as a local store;
    `port` is null unless the address names one.
    """

    scheme: str
    host: str | None
    port: int | None

    @classmethod
    def of(cls, server: TrackingServer) -> Self:
        return cls(scheme=server.scheme, host=server.host, port=server.port)


class TrackingStatusOut(BaseModel):
    """Whether MLflow tracking is on, and what it would need to run — never a secret.

    With tracking off only the flag is read, so `experiment`, `server` and `auth`
    are null and both certificate flags are false. `auth` names which
    authentication is configured, in MLflow's precedence: basic needs both a
    username and a password, and wins over a token. `problem` is the refusal a
    run would meet, worded as its remedy; null when there is none.
    """

    enabled: bool
    experiment: str | None
    server: TrackingServerOut | None
    auth: TrackingAuth | None
    ca_bundle_configured: bool
    client_certificate_configured: bool
    client_installed: bool
    problem: str | None

    @classmethod
    def of(cls, status: TrackingStatus) -> Self:
        return cls(
            enabled=status.enabled,
            experiment=status.experiment,
            server=None if status.server is None else TrackingServerOut.of(status.server),
            auth=status.auth,
            ca_bundle_configured=status.ca_bundle_configured,
            client_certificate_configured=status.client_certificate_configured,
            client_installed=status.client_installed,
            problem=status.problem,
        )


class ExecutorVariableOut(BaseModel):
    """One executor knob: the environment variable, its value here, and its default."""

    name: str
    value: int | float | None
    default: int | float

    @classmethod
    def of(cls, variable: ExecutorVariable) -> Self:
        return cls(name=variable.name, value=variable.value, default=variable.default)


class ExecutorStatusOut(BaseModel):
    """How the job executor is tuned. Every `value` is null when `problem` is set."""

    variables: list[ExecutorVariableOut]
    problem: str | None

    @classmethod
    def of(cls, status: ExecutorStatus) -> Self:
        return cls(
            variables=[ExecutorVariableOut.of(variable) for variable in status.variables],
            problem=status.problem,
        )


class WorkspaceSettingsOut(BaseModel):
    """The read-only settings of the process answering, from the environment it started with.

    Changing any of them takes a restart. Nothing here is editable over HTTP.
    """

    version: str
    tracking: TrackingStatusOut
    executor: ExecutorStatusOut

    @classmethod
    def of(cls, settings: WorkspaceSettings) -> Self:
        return cls(
            version=settings.version,
            tracking=TrackingStatusOut.of(settings.tracking),
            executor=ExecutorStatusOut.of(settings.executor),
        )


# --- annotation schemas ------------------------------------------------------


# Request *and* response, because an attribute is a pure value object whose wire
# form does not differ by direction. FastAPI emits one component for it, so a
# client generator produces one type rather than an -Input/-Output pair. A
# ``@computed_field`` added here would split it in two, which makes adding one a
# contract event rather than a refactor.
class AttributeBody(BaseModel):
    """A typed attribute on a label class."""

    model_config = ConfigDict(extra="forbid")

    name: str
    # Spelled inline rather than through an alias — reason 2 in the module
    # docstring, biting in this very module. A module-level
    # ``type AttributeKind = ...`` emits a named ``AttributeKind`` schema into
    # ``components``; an inline ``Literal`` emits an anonymous enum on the field.
    # ``tests/server/test_wire_models.py`` asserts these are still the domain's
    # own four, since nothing structural ties the two lists together.
    kind: Literal["string", "number", "boolean", "select"]
    required: bool = False
    options: tuple[str, ...] | None = None
    default: bool | float | str | None = None

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        # Load-bearing. A ``select`` with no options, a repeated option, a default
        # of the wrong kind — every one is refused by ``Attribute``'s own
        # validators, and a ``pydantic.ValidationError`` raised from a route
        # *body* is neither a ``VisionSetError`` nor a ``RequestValidationError``:
        # it reaches the catch-all handler and answers 500 INTERNAL_ERROR to a
        # plainly malformed payload. Converting during parsing makes it a 422
        # VALIDATION_ERROR carrying the domain's own message and the offending
        # field's ``loc``. No rule is restated; the domain stays their only home.
        self.to_domain()
        return self

    def to_domain(self) -> Attribute:
        return Attribute(
            name=self.name,
            kind=self.kind,
            required=self.required,
            options=self.options,
            default=self.default,
        )

    @classmethod
    def of(cls, attribute: Attribute) -> Self:
        return cls(
            name=attribute.name,
            kind=attribute.kind,
            required=attribute.required,
            options=attribute.options,
            default=attribute.default,
        )


# Request and response, for the reason above ``AttributeBody``.
class LabelClassBody(BaseModel):
    """One labelable class, and the geometries an annotation of it may carry."""

    model_config = ConfigDict(extra="forbid")

    name: str
    # Every ``GeometryType`` member. A member without an implementation is still
    # the domain's vocabulary, and naming one produces a precise 422
    # UNSUPPORTED_GEOMETRY from ``SchemaService``. Narrowing the enum here would be
    # a second list to keep in step with
    # ``IMPLEMENTED_GEOMETRIES`` — which is derived off the ``Geometry`` union
    # precisely so no second list exists, and which ``GET /geometries`` publishes.
    #
    # A response always carries this sorted and deduplicated, because the domain
    # does; a request need not, and gets it back canonicalised. The old singular
    # ``geometry`` key is deliberately *not* accepted here, although ``LabelClass``
    # itself reads one — a stored document has to keep loading, while a client
    # sending the retired spelling is better told so than silently reinterpreted.
    geometries: tuple[GeometryType, ...] = Field(min_length=1)
    color: str | None = None
    attributes: tuple[AttributeBody, ...] = ()
    # Null in a response for a class without a spec, the ``color`` precedent. Legal
    # only beside the keypoints geometry; the domain refuses it anywhere else.
    keypoints: KeypointSpecBody | None = None
    # Null in a response for a class without a designation. Legal only on a class
    # drawn as bbox, obb or polygon, naming attributes the class declares.
    text: TextSpecBody | None = None

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        # Parsing-time construction, for the reason in ``AttributeBody``.
        self.to_domain()
        return self

    def to_domain(self) -> LabelClass:
        return LabelClass(
            name=self.name,
            geometries=self.geometries,
            color=self.color,
            attributes=tuple(attribute.to_domain() for attribute in self.attributes),
            keypoints=None if self.keypoints is None else self.keypoints.to_domain(),
            text=None if self.text is None else self.text.to_domain(),
        )

    @classmethod
    def of(cls, label_class: LabelClass) -> Self:
        return cls(
            name=label_class.name,
            geometries=label_class.geometries,
            color=label_class.color,
            attributes=tuple(AttributeBody.of(a) for a in label_class.attributes),
            keypoints=None
            if label_class.keypoints is None
            else KeypointSpecBody.of(label_class.keypoints),
            text=None if label_class.text is None else TextSpecBody.of(label_class.text),
        )


class DraftAttributeBody(BaseModel):
    """One attribute of a class somebody is still writing.

    Every field is optional, including `kind`, and no rule spanning two of them
    is checked. A draft is not a contract: an attribute that has been named but
    not yet typed is an ordinary moment in building one, and refusing to store it
    would lose exactly the work a draft exists to keep. Every rule
    `AttributeBody` states is checked when the draft is published.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = ""
    kind: Literal["string", "number", "boolean", "select"] | None = None
    required: bool = False
    options: tuple[str, ...] | None = None
    default: bool | Annotated[float, Field(allow_inf_nan=False)] | str | None = None

    def to_domain(self) -> DraftAttribute:
        return DraftAttribute(
            name=self.name,
            kind=self.kind,
            required=self.required,
            options=self.options,
            default=self.default,
        )

    @classmethod
    def of(cls, attribute: DraftAttribute) -> Self:
        return cls(
            name=attribute.name,
            kind=attribute.kind,
            required=attribute.required,
            options=attribute.options,
            default=attribute.default,
        )


class DraftLabelClassBody(BaseModel):
    """One class being written: a name that may be blank, shapes that may be none.

    `geometries` has no minimum here and does on `LabelClassBody`, which is the
    difference between the two types. Publishing the draft applies the minimum.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = ""
    geometries: tuple[GeometryType, ...] = ()
    color: str | None = None
    attributes: tuple[DraftAttributeBody, ...] = ()
    keypoints: DraftKeypointSpecBody | None = None
    text: DraftTextSpecBody | None = None

    def to_domain(self) -> DraftLabelClass:
        return DraftLabelClass(
            name=self.name,
            geometries=self.geometries,
            color=self.color,
            attributes=tuple(attribute.to_domain() for attribute in self.attributes),
            keypoints=None if self.keypoints is None else self.keypoints.to_domain(),
            text=None if self.text is None else self.text.to_domain(),
        )

    @classmethod
    def of(cls, declared: DraftLabelClass) -> Self:
        return cls(
            name=declared.name,
            geometries=declared.geometries,
            color=declared.color,
            attributes=tuple(DraftAttributeBody.of(a) for a in declared.attributes),
            keypoints=None
            if declared.keypoints is None
            else DraftKeypointSpecBody.of(declared.keypoints),
            text=None if declared.text is None else DraftTextSpecBody.of(declared.text),
        )


class SchemaDraftBody(BaseModel):
    """The whole draft. There is no partial edit of one, as there is none of a version.

    `revision` is the revision this write was decided against. Omit it to
    *create*: a client that has not read the draft has not seen what it would
    overwrite, so creating is the only thing it may ask for. Sending a revision
    that is no longer stored answers 409 `STALE_WRITE`, and the remedy is to read
    the draft again and resubmit.
    """

    model_config = ConfigDict(extra="forbid")

    classes: tuple[DraftLabelClassBody, ...] = ()
    note: str = ""
    based_on: int | None = None
    revision: int | None = None


class SchemaDraftPublish(BaseModel):
    """Which revision of the draft to publish."""

    model_config = ConfigDict(extra="forbid")

    revision: int


class SchemaDraftOut(BaseModel):
    """A schema version somebody is still writing.

    One per project per `kind`, shared by everybody with access to the workspace —
    there are no per-user drafts, because there are no users. `based_on` is the
    version it was seeded from, so a draft whose `based_on` is behind the active
    version was written against a contract that has since moved.

    `revision` is what a write or a publish must name to be accepted.
    """

    project_id: UUID
    kind: SchemaProvenance
    classes: tuple[DraftLabelClassBody, ...]
    note: str
    based_on: int | None
    revision: int
    updated_at: datetime

    @classmethod
    def of(cls, draft: SchemaDraft) -> Self:
        return cls(
            project_id=draft.project_id,
            kind=draft.kind,
            classes=tuple(DraftLabelClassBody.of(c) for c in draft.classes),
            note=draft.note,
            based_on=draft.based_on,
            revision=draft.revision,
            updated_at=draft.updated_at,
        )


# The version's ``id`` is deliberately absent. A schema version is addressed by
# (project, version) everywhere it matters — the path, ``Annotation.schema_version``,
# the pin a batch takes at approval — so a UUID no route accepts would be
# contract surface that could never be removed.
class SchemaVersionOut(BaseModel):
    """One version of a project's labeling contract."""

    project_id: UUID
    version: int
    classes: tuple[LabelClassBody, ...]
    # Both are null for a version published before they existed, and nothing
    # backfills either — see ``docs/content/schemas.md``. Declared with defaults so the
    # field is emitted as optional, which is what a client reading an old
    # workspace actually meets.
    description: str | None = None
    created_at: datetime | None = None
    # Null for a version published before this existed and for any writer with no
    # opinion, so a client groups null with `curated` rather than treating it as a
    # third kind. Used directly, the `GeometryType` precedent: a `StrEnum` the
    # kernel branches on, no writer outside this build produces one, and the set
    # grows deliberately.
    provenance: SchemaProvenance | None = None

    @classmethod
    def of(cls, schema: AnnotationSchema) -> Self:
        return cls(
            project_id=schema.project_id,
            version=schema.version,
            classes=tuple(LabelClassBody.of(c) for c in schema.classes),
            description=schema.description,
            created_at=schema.created_at,
            provenance=schema.provenance,
        )


class SchemaPublicationOut(BaseModel):
    """A published version, and the open batches that moved onto it."""

    # The response of `POST /schema/versions` alone. The reads keep
    # `SchemaVersionOut`: which batches once followed a version is not something a
    # `GET` knows or is asked, and a field that were always empty there would be
    # one a client eventually reads meaning into.
    published: SchemaVersionOut
    # Empty whenever nothing followed — no open batch, or a narrowing change,
    # which never advances a pin. Empty is the ordinary answer, not a failure.
    advanced_batches: list[UUID] = []

    @classmethod
    def of(cls, publication: SchemaPublication) -> Self:
        return cls(
            published=SchemaVersionOut.of(publication.published),
            advanced_batches=list(publication.advanced_batches),
        )


class SchemaVersionPage(Page[SchemaVersionOut]):
    """A page of schema versions."""


# ``ChangeKind`` is used directly, the ``GeometryType`` precedent: it is a
# ``StrEnum`` the kernel branches on, no writer outside this build produces one,
# and the set grows deliberately. Restating it here would be a second spelling of
# the same two words.
class SchemaChangeOut(BaseModel):
    """One difference between two schema versions, already judged."""

    kind: ChangeKind
    label_class: str
    attribute: str | None
    detail: str

    @classmethod
    def of(cls, change: SchemaChange) -> Self:
        return cls(
            kind=change.kind,
            label_class=change.label_class,
            attribute=change.attribute,
            detail=change.detail,
        )


class SchemaDiffOut(BaseModel):
    """Every difference between two schema versions, and the verdict on them."""

    # Both are domain ``@property`` values materialized here, the way
    # ``ReleaseVerification.ok`` is: a client deciding whether it needs
    # ``allow_destructive`` must not re-derive the answer from ``changes`` and get
    # it subtly wrong. That derivation is ``domain/schema_diff.py``'s one job.
    is_destructive: bool
    destructive_classes: tuple[str, ...]
    changes: tuple[SchemaChangeOut, ...]

    @classmethod
    def of(cls, diff: SchemaDiff) -> Self:
        return cls(
            is_destructive=diff.is_destructive,
            destructive_classes=tuple(sorted(diff.destructive_classes)),
            changes=tuple(SchemaChangeOut.of(change) for change in diff.changes),
        )


class SchemaChangePreviewOut(BaseModel):
    """What publishing a proposed version would do, and what would stop it."""

    # `diff` answers whether this needs `allow_destructive`; `blockers` answers
    # whether any flag would help. The second is the half a client could not ask
    # for before and had to discover by being refused — and it is the *same*
    # structure `SCHEMA_CHANGE_WOULD_ORPHAN` puts in its `detail`, so one renderer
    # serves the warning and the refusal and the two cannot drift.
    diff: SchemaDiffOut
    blockers: tuple[ClassCountOut, ...]
    # A domain `@property` materialized here, on `SchemaDiffOut`'s terms: a client
    # deciding whether to offer a way forward must not re-derive the rule from
    # `blockers`. That is the hand-mirrored table the capabilities contract bans.
    is_refused: bool

    @classmethod
    def of(cls, preview: SchemaChangePreview) -> Self:
        return cls(
            diff=SchemaDiffOut.of(preview.diff),
            blockers=tuple(ClassCountOut.of(count) for count in preview.blockers),
            is_refused=preview.is_refused,
        )


class BlockingAssetOut(BaseModel):
    """One frame standing in the way of a narrowing, and where to reach it."""

    asset: AssetOut
    #: The blocking classes this frame carries, sorted. Names rather than a
    #: per-class map, for ``DatasetStatsOut.classes``' reason: an open object
    #: generates as a ``Record``, which tells a client nothing about its keys.
    label_classes: list[str]
    #: How many of this frame's annotations the change would orphan — not how
    #: many it carries.
    annotations: int
    #: Every batch holding this frame. An asset put in a batch and later in a
    #: correction of it is in both, and neither is more the answer.
    batch_ids: list[UUID]

    @classmethod
    def of(cls, blocking: BlockingAsset) -> Self:
        return cls(
            asset=AssetOut.of(blocking.asset),
            label_classes=list(blocking.label_classes),
            annotations=blocking.annotations,
            batch_ids=list(blocking.batches),
        )


class BlockingAssetPage(Page[BlockingAssetOut]):
    """A page of the frames blocking a narrowing."""


class SchemaVersionCreate(BaseModel):
    """The whole proposed version. There is no partial edit of a schema."""

    model_config = ConfigDict(extra="forbid")

    classes: tuple[LabelClassBody, ...] = ()
    # The version's commit message, written once here. There is no route that
    # edits one afterwards, because there is no service method that does.
    description: str | None = None
    # Which kind of work is publishing this. Optional because a client with no
    # opinion should say nothing rather than pick a side; stored verbatim, never
    # inferred from the request.
    provenance: SchemaProvenance | None = None


# --- sources -----------------------------------------------------------------


# Flattened rather than nesting the domain's own ``VideoMetadata``, which would
# publish a kernel model under its kernel docstring — the module rule above. The
# two rates are the reason this type exists at all: ``fps`` is what the file was
# *shot* at and ``extraction_fps`` is what we chose to *cut* it at, and a client
# that confuses them decomposes at the wrong rate. See ``docs/content/sources.md``.
class ClipRange(BaseModel):
    """One stretch of a clip to extract, half-open: start_seconds <= t < end_seconds."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    start_seconds: float
    end_seconds: float


class VideoProvenanceOut(BaseModel):
    """What a clip turned out to be, and the cut it is decomposed by.

    `ranges` is the canonical form of the selection the source was registered
    with — clamped to the clip, sorted, overlaps merged — and empty means the
    whole clip. Like `extraction_fps`, it is part of the source's identity. An
    exact-count cut has `sample_counts` instead of a rate, and its ranges are
    stored sorted but never clamped or merged.

    `scale_percent` is the percent of the native size extracted frames are
    stored at; 100 means unscaled. `width` and `height` stay the clip's own —
    what is stored is each dimension scaled by this percent. Also part of the
    source's identity.

    `policy_version` and `materializer` describe the *decomposition* rather than
    the clip, and both are `null` for a source registered before either existed.
    Frame bytes are not reproducible across decoders, so rather than promise a
    reproducibility nobody can keep, a source says which spelling of the sampling
    rules was in force and what drew the frames — which is only legible to a
    client if it is published, so it is.
    """

    width: int
    height: int
    #: The rate the clip was shot at, `null` where it has no single one — a
    #: variable-frame-rate recording. Never the rate it was cut at; that is
    #: `extraction_fps`.
    fps: float | None
    duration_seconds: float
    codec: str
    #: `null` for an exact-count cut, whose `sample_counts` say what was drawn.
    extraction_fps: float | None
    ranges: tuple[ClipRange, ...]
    #: One exact sample count per range (one for the whole clip when `ranges`
    #: is empty), evenly spaced over it; empty for a cut on the `extraction_fps`
    #: grid.
    sample_counts: tuple[int, ...]
    scale_percent: int
    #: Which spelling of the sampling rules cut these frames, `null` for a
    #: source that predates the field.
    policy_version: int | None
    #: What decoded them — a browser's media stack, say — `null` when nothing
    #: recorded one.
    materializer: str | None

    @classmethod
    def of(cls, provenance: VideoProvenance) -> Self:
        return cls(
            width=provenance.metadata.width,
            height=provenance.metadata.height,
            fps=provenance.metadata.fps,
            duration_seconds=provenance.metadata.duration_seconds,
            codec=provenance.metadata.codec,
            extraction_fps=provenance.extraction_fps,
            ranges=tuple(
                ClipRange(start_seconds=r.start_seconds, end_seconds=r.end_seconds)
                for r in provenance.ranges
            ),
            sample_counts=provenance.sample_counts,
            scale_percent=provenance.scale_percent,
            policy_version=provenance.policy_version,
            materializer=provenance.materializer,
        )


# ``Source.locator`` is deliberately absent, and this is the one omission worth
# stating twice. For a folder of stills it is an absolute path on the server's
# own filesystem, inside the workspace's staging area — publishing it hands every
# token holder the layout of the machine — and for a clip it is the opaque
# ``video-import:<uuid>`` that names nothing at all. A client can do nothing with
# either. ``name`` is the part it recognises: the filename it uploaded.
class SourceOut(BaseModel):
    """A registered origin: a folder of stills, a clip, or a folder of point-cloud scans."""

    id: UUID
    project_id: UUID
    kind: SourceKind
    name: str
    registered_at: datetime
    video: VideoProvenanceOut | None
    # The axis convention a point-cloud folder's scans are written in; null otherwise.
    frame: ScanFrame | None

    @classmethod
    def of(cls, source: Source) -> Self:
        return cls(
            id=source.id,
            project_id=source.project_id,
            kind=source.kind,
            # The domain's one spelling of "what to call this source": the
            # stated display name, else the path's last segment. Deriving
            # from ``path`` here again is how this and ``visionset.wire`` would
            # eventually answer differently.
            name=source.name,
            registered_at=source.registered_at,
            video=None if source.video is None else VideoProvenanceOut.of(source.video),
            frame=source.frame,
        )


class SourcePage(Page[SourceOut]):
    """A page of sources."""


# --- calibration --------------------------------------------------------------


# Bounds are not restated: ``Calibration`` refuses them when ``to_domain()`` runs
# inside the validator, which is what turns its pydantic error into a 422 rather
# than a 500 — ``AnnotationCreate``'s arrangement.
class CameraIntrinsicsBody(BaseModel):
    """Pinhole intrinsics in pixels, and the image size they were measured at."""

    model_config = ConfigDict(extra="forbid")

    fx: float
    fy: float
    cx: float
    cy: float
    skew: float = 0.0
    width: int
    height: int


class SensorExtrinsicsBody(BaseModel):
    """Sensor to rig: a row-major 3x3 rotation and a translation in metres."""

    model_config = ConfigDict(extra="forbid")

    rotation: tuple[
        tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]
    ]
    translation: tuple[float, float, float]


class DistortionBody(BaseModel):
    """OpenCV radial-tangential distortion coefficients."""

    model_config = ConfigDict(extra="forbid")

    model: Literal["plumb_bob"] = "plumb_bob"
    k1: float
    k2: float
    p1: float
    p2: float
    k3: float = 0.0


class CalibrationBody(BaseModel):
    """A camera calibration, replaced whole. The sensor frame is OpenCV's."""

    model_config = ConfigDict(extra="forbid")

    intrinsics: CameraIntrinsicsBody
    extrinsics: SensorExtrinsicsBody
    distortion: DistortionBody | None = None

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        self.to_domain()
        return self

    def to_domain(self) -> Calibration:
        return Calibration.model_validate(self.model_dump())


class CameraIntrinsicsOut(BaseModel):
    """Pinhole intrinsics in pixels, and the image size they were measured at."""

    fx: float
    fy: float
    cx: float
    cy: float
    skew: float
    width: int
    height: int

    @classmethod
    def of(cls, value: CameraIntrinsics) -> Self:
        return cls(
            fx=value.fx,
            fy=value.fy,
            cx=value.cx,
            cy=value.cy,
            skew=value.skew,
            width=value.width,
            height=value.height,
        )


class SensorExtrinsicsOut(BaseModel):
    """Sensor to rig: a row-major 3x3 rotation and a translation in metres."""

    rotation: tuple[
        tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]
    ]
    translation: tuple[float, float, float]

    @classmethod
    def of(cls, value: SensorExtrinsics) -> Self:
        return cls(rotation=value.rotation, translation=value.translation)


class DistortionOut(BaseModel):
    """OpenCV radial-tangential distortion coefficients."""

    model: Literal["plumb_bob"]
    k1: float
    k2: float
    p1: float
    p2: float
    k3: float

    @classmethod
    def of(cls, value: PlumbBobDistortion) -> Self:
        return cls(
            model=value.model, k1=value.k1, k2=value.k2, p1=value.p1, p2=value.p2, k3=value.k3
        )


class CalibrationOut(BaseModel):
    """A camera calibration. The sensor frame is OpenCV's: x right, y down, z forward."""

    intrinsics: CameraIntrinsicsOut
    extrinsics: SensorExtrinsicsOut
    distortion: DistortionOut | None

    @classmethod
    def of(cls, value: Calibration) -> Self:
        return cls(
            intrinsics=CameraIntrinsicsOut.of(value.intrinsics),
            extrinsics=SensorExtrinsicsOut.of(value.extrinsics),
            distortion=None if value.distortion is None else DistortionOut.of(value.distortion),
        )


class SourceCalibrationOut(BaseModel):
    """A source's calibration, null when none is stated."""

    source_id: UUID
    calibration: CalibrationOut | None

    @classmethod
    def of(cls, source_id: UUID, value: Calibration | None) -> Self:
        return cls(
            source_id=source_id, calibration=None if value is None else CalibrationOut.of(value)
        )


class AssetCalibrationOut(BaseModel):
    """An asset's own override, and the calibration that applies to it."""

    asset_id: UUID
    #: The asset's own calibration, null when it inherits its source's.
    override: CalibrationOut | None
    #: The override when there is one, else the source's; null when neither is stated.
    effective: CalibrationOut | None

    @classmethod
    def of(cls, value: AssetCalibration) -> Self:
        return cls(
            asset_id=value.asset_id,
            override=None if value.override is None else CalibrationOut.of(value.override),
            effective=None if value.effective is None else CalibrationOut.of(value.effective),
        )


# --- depth --------------------------------------------------------------------


class AssetDepthOut(BaseModel):
    """The descriptor of an asset's depth map: z-depth in metres on the asset's pixel grid."""

    asset_id: UUID
    #: Names the stored VSDEPTH1 bytes; the `depth/data` route serves them.
    content_hash: str
    width: int
    height: int
    #: Pixels holding a measurement; the rest are NaN.
    valid_pixel_count: int
    #: The nearest valid pixel, in metres; null when none is valid.
    min_depth_m: float | None
    #: The farthest valid pixel, in metres; null when none is valid.
    max_depth_m: float | None
    #: The sensor or model the map came from, if one was named.
    source: str | None
    #: `estimated` by a model, `measured` when declared so, else `imported`.
    origin: DepthOrigin
    created_at: datetime

    @classmethod
    def of(cls, value: AssetDepth) -> Self:
        return cls.model_validate(value.model_dump())


class DepthLossOut(BaseModel):
    """One conversion an attach made, so the stored map is not the supplied values."""

    kind: DepthLossKind
    reason: str


class DepthEstimateRequest(BaseModel):
    """Which connection estimates the asset's depth."""

    model_config = ConfigDict(extra="forbid")

    connection_id: UUID
    #: Let the estimate replace a measured or imported map.
    replace_supplied: bool = False


class DepthAttachmentOut(BaseModel):
    """The depth map an attach or estimate stored, and each conversion it made, if any."""

    depth: AssetDepthOut
    losses: list[DepthLossOut]

    @classmethod
    def of(cls, value: DepthAttachment) -> Self:
        return cls(
            depth=AssetDepthOut.of(value.depth),
            losses=[DepthLossOut(kind=loss.kind, reason=loss.reason) for loss in value.losses],
        )


# --- video imports ------------------------------------------------------------


# Every bound below mirrors the domain's own, and that is what this model is for
# rather than tidiness: ``VideoMetadata`` refuses a non-positive duration with a
# *pydantic* ``ValidationError``, which is neither a ``VisionSetError`` nor a
# ``RequestValidationError`` and so answers 500. Declared here, the same refusal
# is the ordinary 422 every other malformed body gets. ``allow_inf_nan`` is that
# rule applied to the bound nobody writes down: JSON's ``1e400`` parses to
# ``inf``, which passes ``gt=0`` and dies in the first multiplication after it.
class VideoMetadataBody(BaseModel):
    """What a client's decoder read off the clip, as displayed.

    `fps` is the rate the clip was **shot** at, not the rate it is being cut at
    — that one is `extraction_fps`, and it belongs to the import rather than to
    the file. Omit it, or send `null`, when the decoder reports no single rate: a
    variable-frame-rate clip has none, and the extraction rate standing in for it
    would record a property the clip does not have.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    width: int = Field(ge=1)
    height: int = Field(ge=1)
    fps: float | None = Field(default=None, gt=0)
    duration_seconds: float = Field(gt=0)
    codec: WireText = Field(min_length=1)

    def to_domain(self) -> VideoMetadata:
        return VideoMetadata(
            width=self.width,
            height=self.height,
            fps=self.fps,
            duration_seconds=self.duration_seconds,
            codec=self.codec,
        )


class VideoImportStart(BaseModel):
    """Everything a session needs to be opened, which is metadata and no bytes.

    `batch_id` and `batch_name` are the two ways of naming where the frames
    land, exactly as on `POST /sources/{source_id}/ingest-jobs`: the first joins
    a draft batch that already exists, the second names one the commit creates,
    and neither lets the batch take the clip's own name. Sending both is
    refused rather than resolved — a body that names a batch *and* asks for a new
    one says two different things, and picking one of them silently is how
    somebody's frames end up somewhere they did not choose.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    display_name: WireText
    metadata: VideoMetadataBody
    extraction_fps: float = Field(default=DEFAULT_EXTRACTION_FPS, gt=0)
    ranges: tuple[ClipRange, ...] = ()
    scale_percent: int = Field(default=100, ge=1, le=100)
    batch_id: UUID | None = None
    batch_name: WireText | None = None
    group_label: WireText | None = None
    #: What decoded the frames, recorded as provenance beside the sampling policy
    #: — ``"mediabunny/1.56.1"`` and the like. Frame bytes are not reproducible
    #: across decoders, so the honest record is which one produced them.
    materializer: WireText | None = None

    @model_validator(mode="after")
    def _one_destination_at_most(self) -> Self:
        require_one_batch_target(self.batch_id, self.batch_name)
        return self

    def to_ranges(self) -> tuple[TimeRange, ...]:
        return tuple(
            TimeRange(start_seconds=one.start_seconds, end_seconds=one.end_seconds)
            for one in self.ranges
        )


# The parallel array the frames route reads, one entry per uploaded part. It
# rides in a multipart *string* field, so it never reaches ``components.schemas``
# and the roster in ``tests/server/test_openapi_contract.py`` does not cover it —
# hence ``extra="forbid"`` here explicitly rather than by that convention.
class FrameDescriptor(BaseModel):
    """Where one uploaded frame sits in the clip, and what size it claims to be."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    ordinal: int = Field(ge=0)
    requested_timestamp: float = Field(ge=0)
    source_timestamp: float | None = Field(default=None, ge=0)
    width: int = Field(ge=1)
    height: int = Field(ge=1)


class VideoImportOut(BaseModel):
    """A browser-driven import: how many frames are expected, and how many arrived."""

    id: UUID
    project_id: UUID
    source_id: UUID
    state: VideoImportState
    expected_frame_count: int
    received_frame_count: int
    # NULL until commit, for the reason an ingest job's is: a session that never
    # commits never reaches a batch.
    batch_id: UUID | None
    started_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, session: VideoImport) -> Self:
        return cls(
            id=session.id,
            project_id=session.project_id,
            source_id=session.source_id,
            state=session.state,
            expected_frame_count=session.expected_frame_count,
            received_frame_count=session.received_frame_count,
            batch_id=session.batch_id,
            started_at=session.started_at,
            updated_at=session.updated_at,
        )


# --- ingest ------------------------------------------------------------------


class IngestFailureOut(BaseModel):
    """What became of one item the run could not simply read."""

    name: str
    kind: IngestFailureKind
    reason: str

    @classmethod
    def of(cls, failure: IngestFailure) -> Self:
        return cls(name=failure.name, kind=failure.kind, reason=failure.reason)


# The polling contract. ``processed``/``total``/``failures`` are written to the
# row as the run goes, so this says where a run *is* rather than where it ended;
# ``total`` is null until the run knows how much there is to read. ``error`` is
# the fatal cause and is a different field from ``failures`` on purpose — one
# broken machine is not five thousand broken files.
class IngestJobOut(BaseModel):
    """One run of one source, and how far it has got."""

    id: UUID
    source_id: UUID
    state: IngestState
    error: str | None
    batch_id: UUID | None
    batch_name: str | None
    processed: int
    total: int | None
    failures: tuple[IngestFailureOut, ...]
    group_label: str | None

    @classmethod
    def of(cls, job: IngestJob) -> Self:
        return cls(
            id=job.id,
            source_id=job.source_id,
            state=job.state,
            error=job.error,
            batch_id=job.batch_id,
            batch_name=job.batch_name,
            processed=job.processed,
            total=job.total,
            failures=tuple(IngestFailureOut.of(failure) for failure in job.failures),
            group_label=job.group_label,
        )


class IngestJobPage(Page[IngestJobOut]):
    """A page of ingest jobs."""


# ``batch_id`` never leaves a caller holding a 202 that points at a job row
# nobody wrote: ``IngestService.enqueue`` checks the batch in the same
# transaction that inserts the job, so an unknown batch is a 404 and a batch past
# ``draft`` is a 409 — both *before* the row, both answered on the request that
# asked for them.
#
# The one validator here is the both-given refusal: the kernel's
# ``require_one_batch_target`` raises a bare ``ValueError`` that no route maps, so
# it is asked at the model, where it answers 422 ``VALIDATION_ERROR`` before any
# row exists. A blank batch name needs no validator: it refuses with
# ``InvalidName`` — a domain error already in ``ERROR_RULES`` at 422 — so the
# kernel's own refusal arrives correctly on its own.
class IngestStart(BaseModel):
    """What launching a run needs, which is almost nothing."""

    model_config = ConfigDict(extra="forbid")

    batch_id: UUID | None = None
    batch_name: WireText | None = None
    group_label: WireText | None = None

    @model_validator(mode="after")
    def _one_batch_target(self) -> Self:
        require_one_batch_target(self.batch_id, self.batch_name)
        return self


# --- background jobs ----------------------------------------------------------


class ItemFailureOut(BaseModel):
    """One item a job could not process, and why."""

    name: str
    reason: str

    @classmethod
    def of(cls, failure: ItemFailure) -> Self:
        return cls(name=failure.name, reason=failure.reason)


# The generic polling contract, and the deliberate twin of ``IngestJobOut``.
#
# **They are two shapes because they describe two things**, and merging them
# would make both worse. An ingest job knows what it is about — a source, a batch
# — and publishes those as named fields a client can navigate. A background job
# is about whatever its ``payload`` says, so it publishes ``type`` and ``result``
# instead: opaque to this model, meaningful to whoever queued it. What they share
# — ``processed``/``total``/``failures``/``error`` — they share by convention, so
# a progress bar written against one renders the other unchanged.
#
# ``payload`` is **absent**. It is an internal contract between a surface and a
# handler, it can name a path, and nothing on the client side has any business
# reading it — the rule that keeps ``Source.locator`` and ``Asset.uri`` off the wire.
# ``result`` is present because it is the answer: it is how a caller learns an
# export finished and where the archive is.
class BackgroundJobOut(BaseModel):
    """One unit of background work, and how far it has got."""

    id: UUID
    type: str
    state: BackgroundJobState
    processed: int
    total: int | None
    failures: tuple[ItemFailureOut, ...]
    error: str | None
    #: The stable code of `error` — the one a request refused for the same
    #: reason would answer — or `null` where the failure was not a declared
    #: error. Branch on this, never on the sentence.
    error_code: str | None
    result: dict[str, JsonValue]
    cancel_requested: bool
    attempt: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def of(cls, job: BackgroundJob) -> Self:
        return cls(
            id=job.id,
            type=job.type,
            state=job.state,
            processed=job.processed,
            total=job.total,
            failures=tuple(ItemFailureOut.of(failure) for failure in job.failures),
            error=job.error,
            error_code=job.error_code,
            result=job.result,
            cancel_requested=job.cancel_requested,
            attempt=job.attempt,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


class BackgroundJobPage(Page[BackgroundJobOut]):
    """A page of background jobs."""


# --- assets ------------------------------------------------------------------


# ``Asset.uri`` is absent for the reason ``Source.locator`` is: it is a server-side
# path, and for a frame it is that path plus ``#frame=N``. The bytes are reached
# through the download routes instead, which address an asset by *id* and carry
# the hashes below as their ``ETag`` — a hash names bytes and not a media type,
# and resolving one back to its asset would need a query the persistence port
# deliberately does not have.
class PointCloudBoundsOut(BaseModel):
    """The box a scan's points span, in its source's declared frame and unit."""

    minimum: tuple[float, float, float]
    maximum: tuple[float, float, float]


class PointCloudMetadataOut(BaseModel):
    """What one scan turned out to be: its encoding, its points, where they lie."""

    format: PointCloudFormat
    point_count: int
    bounds: PointCloudBoundsOut
    # Plain strings, a subset of x, y, z, intensity and rgb, in that order.
    fields: list[str]

    @classmethod
    def of(cls, metadata: PointCloudMetadata) -> Self:
        return cls(
            format=metadata.format,
            point_count=metadata.point_count,
            bounds=PointCloudBoundsOut(
                minimum=metadata.bounds.minimum, maximum=metadata.bounds.maximum
            ),
            fields=list(metadata.fields),
        )


class AssetOut(BaseModel):
    """One ingested item: a still image, or a single point-cloud scan.

    An image carries ``width``, ``height`` and ``format``; a point cloud carries
    ``point_cloud`` and null in all three.
    """

    id: UUID
    project_id: UUID
    modality: Literal["image", "point_cloud"]
    content_hash: str
    width: int | None
    height: int | None
    format: ImageFormat | None
    source_id: UUID | None
    frame_index: int | None
    frame_timestamp: float | None
    thumbnail_hash: str | None
    # When this asset arrived. **Null means unknown, not "never"**: the column is
    # nullable because rows written before it
    # existed are legitimately unstamped, and `ProjectStats.last_ingest_at`
    # already makes the same distinction one level up. A client deriving an age
    # from it has to render that third state rather than treating null as zero.
    ingested_at: datetime | None
    point_cloud: PointCloudMetadataOut | None
    # The capture group the asset arrived in — declared at ingest or read from
    # an imported dataset — written once and never rewritten. Null for none.
    group_label: str | None
    #: Whether the image carries a depth map. Read in the same query as the asset,
    #: so a client asks for the descriptor only when this is true.
    has_depth: bool

    @classmethod
    def of(cls, asset: Asset) -> Self:
        return cls(
            id=asset.id,
            project_id=asset.project_id,
            modality=asset.modality,
            content_hash=asset.content_hash,
            width=asset.width,
            height=asset.height,
            format=asset.format,
            source_id=asset.source_id,
            frame_index=asset.frame_index,
            frame_timestamp=asset.frame_timestamp,
            thumbnail_hash=asset.thumbnail_hash,
            ingested_at=asset.ingested_at,
            point_cloud=(
                None if asset.point_cloud is None else PointCloudMetadataOut.of(asset.point_cloud)
            ),
            group_label=asset.group_label,
            has_depth=asset.has_depth,
        )


class AssetPage(Page[AssetOut]):
    """A page of assets."""


# --- batches -----------------------------------------------------------------


# Six explicit fields rather than ``dict[AssetProgress, int]``, which would emit
# an open object and generate as a ``Record<string, number>`` — a type that
# cannot tell a client which keys it will actually find. ``JobService`` already
# guarantees every state is present, so the fields are honest, and the price is
# ``test_wire_models.py`` asserting they are still the enum's own members.
class ProgressCounts(BaseModel):
    """How many assets sit in each annotation state."""

    unannotated: int
    #: A model wrote these labels and no person has judged them yet. Editable,
    #: but never counted toward promotion or a completed batch.
    pre_labeled: int
    annotated: int
    skipped: int
    review_pending: int
    accepted: int
    total: int

    @classmethod
    def of(cls, counts: dict[AssetProgress, int]) -> Self:
        return cls(
            unannotated=counts[AssetProgress.UNANNOTATED],
            pre_labeled=counts[AssetProgress.PRE_LABELED],
            annotated=counts[AssetProgress.ANNOTATED],
            skipped=counts[AssetProgress.SKIPPED],
            review_pending=counts[AssetProgress.REVIEW_PENDING],
            accepted=counts[AssetProgress.ACCEPTED],
            total=sum(counts.values()),
        )


class PreLabelRunOut(BaseModel):
    """The most recent pre-labeling run: which job, how far, and what it found.

    `annotation_job_id` is the job the run is over; `job_id` is the queue row to
    poll.

    Present whenever pre-labeling has ever been asked for, and describing the
    most recent run — including one this session did not launch. A dialog
    reopened after a reload, in a second tab, or after a run started from the
    terminal reads the same state from here rather than from a job id a
    component happened to keep.

    **Assets, where a download counts bytes and a check counts files.** The
    handler owns a loop over the job's untouched assets and knows the whole
    set before the first forward pass, so both its progress and its total are
    counted in the unit its own work is over.

    **The outcome, once the job has one.** `stopped_early`, `assets_labeled`,
    `regions_discarded`, `regions_out_of_bounds`, `annotations_replaced` and
    `assets_protected` are the handler's own account of what a settled run did.
    They are `null` while the job is still `queued` or `running`, and `null`
    where it ended `failed` before producing one — but a `cancelled` run still
    carries them: stopping partway is a coherent outcome for a handler whose
    contract is to write only where nothing has been written.
    """

    annotation_job_id: UUID
    job_id: UUID
    state: BackgroundJobState
    #: Assets looked at so far.
    assets_processed: int
    #: The whole eligible set, or `null` before the run has derived it.
    assets_total: int | None
    #: Why it failed, in the handler's own sentence. `null` unless `state` is
    #: `failed`.
    error: str | None
    #: The stable code of `error`, or `null` where the failure was not a
    #: declared error. Branch on this, never on the sentence.
    error_code: str | None
    #: Whether the run stopped before reaching every eligible asset —
    #: cancelled, or an orphan a crash left behind. `null` until the job settles
    #: with a result.
    stopped_early: bool | None
    #: Assets the run actually wrote a label onto. Narrower than
    #: `assets_processed`: an asset a person started working on mid-run is
    #: passed over, not labeled. `null` until the job settles with a result.
    assets_labeled: int | None
    #: Regions that could not be written as the class they named — a label the
    #: prompt never asked for, or a shape the class does not admit or the
    #: model never declared — discarded rather than written. `null` until the
    #: job settles with a result.
    regions_discarded: int | None
    #: Regions whose mapped geometry had no overlap with a measured asset,
    #: discarded rather than written. `null` until the job settles with a
    #: result.
    regions_out_of_bounds: int | None
    #: Model labels a replacing run superseded. `null` until the job settles
    #: with a result.
    annotations_replaced: int | None
    #: `pre_labeled` frames a replacing run passed over because another batch,
    #: open or completed, confirmed their labels or they are in the dataset.
    #: `null` until the job settles with a result.
    assets_protected: int | None
    #: The worker holding the run, exactly as stored, while `state` is
    #: `running`; `null` otherwise. With `job_id`, what an explicit abandon is
    #: scoped to.
    owner: str | None
    #: What could be proven about `owner`'s process when this was read:
    #: `alive` (running on this machine), `gone`, or `unknown` (another
    #: machine, or a probe the platform refused), never read as dead. `null`
    #: unless `state` is `running`.
    owner_liveness: Liveness | None

    @classmethod
    def of(cls, run: PreLabelRun) -> Self:
        return cls(
            annotation_job_id=run.annotation_job_id,
            job_id=run.job_id,
            state=run.state,
            assets_processed=run.assets_processed,
            assets_total=run.assets_total,
            error=run.error,
            error_code=run.error_code,
            stopped_early=run.stopped_early,
            assets_labeled=run.assets_labeled,
            regions_discarded=run.regions_discarded,
            regions_out_of_bounds=run.regions_out_of_bounds,
            annotations_replaced=run.annotations_replaced,
            assets_protected=run.assets_protected,
            owner=run.owner,
            owner_liveness=run.owner_liveness,
        )


class PreLabelExclusionOut(BaseModel):
    """A class in a batch's pinned schema that a pre-labeling run will not ask for.

    Both reasons are properties of the class as the schema declares it read
    against the model's `produces`, so the remedy is a schema edit or a
    different model: give the class one of the shapes the model answers in, or
    drop the `required` flag from the attribute a prediction cannot supply.

    `reasons` can carry both at once, and every reason that holds is listed —
    a class told only that it admits no shape the model produces, then given
    one, would otherwise stay silently absent from the next run's prompt.
    """

    #: The class name, exactly as the pinned schema declares it.
    name: str
    #: Every reason this class is not askable, in a stable order: geometry
    #: first, then attributes.
    reasons: list[PreLabelExclusionReason]
    #: With `name_collision`: the other classes whose names read as this one's
    #: to a classifier. Empty for every other reason.
    conflicts_with: list[str]


class PreLabelClassGeometryOut(BaseModel):
    """One asked class, and the shapes a run writes it in."""

    name: str
    #: Sorted. A region under this class in any other shape is discarded.
    geometries: list[GeometryType]


class PreLabelPlanOut(BaseModel):
    """The words a run would ask a model for over this batch, and the shapes it would write.

    A run's prompt is the batch's schema, narrowed to the classes the
    model's declared shapes can be written as. That narrowing is invisible in
    the run's result — a schema whose `vehicle` class requires a `color`
    attribute yields no vehicles and no explanation — so it is published here,
    before a run starts, with the left-out classes named beside the asked-for
    ones.

    Every class the schema declares appears in exactly one of the two
    lists, both in the schema's own declaration order. A batch whose schema has
    no askable class at all is refused rather than answered with an empty
    `asked_classes`: pre-labeling it is impossible, not merely unproductive.
    """

    #: The version these lists were derived from: the pin, or a draft's active version.
    schema_version: int
    #: The prompt itself — the classes a run will ask the model about.
    asked_classes: list[str]
    #: The shapes a run writes, sorted: the model's declared shapes, narrowed to
    #: the request's `geometries` when it named some. A class is asked for only
    #: when it admits one of these.
    produces: list[GeometryType]
    #: The rest, each with why. Empty when the whole schema is askable.
    excluded_classes: list[PreLabelExclusionOut]
    #: The prompt kind the asked classes are sent as, a `ModelCapability`
    #: member: `text_detect` (words), `class_list` (the model's own closed
    #: classes) or `unprompted` (nothing).
    prompt: str
    #: The tasks of the model's offers the run asks, sorted `Task` members.
    tasks: list[str]
    #: Each asked class with the shapes a run writes it in, in `asked_classes` order.
    class_geometries: list[PreLabelClassGeometryOut]
    #: False for a draft: `schema_version` is the active version, not a pin.
    schema_pinned: bool

    @classmethod
    def of(cls, plan: PreLabelPlan) -> Self:
        return cls(
            schema_version=plan.schema_version,
            asked_classes=list(plan.asked),
            produces=sorted(plan.produces, key=lambda shape: shape.value),
            excluded_classes=[
                PreLabelExclusionOut(
                    name=one.name,
                    reasons=list(one.reasons),
                    conflicts_with=list(one.conflicts_with),
                )
                for one in plan.excluded
            ],
            prompt=plan.prompt.value,
            tasks=[task.value for task in plan.tasks],
            class_geometries=[
                PreLabelClassGeometryOut(
                    name=one.name,
                    geometries=sorted(one.geometries, key=lambda shape: shape.value),
                )
                for one in plan.class_geometries
            ],
            schema_pinned=plan.schema_pinned,
        )


# ``asset_ids`` is deliberately absent: membership is the paged listing's job,
# and a batch of fifty thousand frames would otherwise ship its whole roll call
# on every read of its name. ``schema_version`` is null exactly while the batch
# is a draft — approval is what pins one, and after that it moves only
# through an explicit re-pin.
#
# ``promoted_asset_count`` is how many of this batch's assets are in the trunk
# **right now**, and it exists because promotion was otherwise unobservable.
# Promoting is not a transition — the batch stays ``completed`` — and no read
# model recorded that it had happened, so a client could not tell "promoted 3 of
# 48" from "promoted nothing because it was already done" from "the press did
# nothing at all". Every one of those looked identical, which is what made a
# working call read as a broken button.
#
# Current membership rather than a promotion log: a curator removing an asset
# takes it back out, and "how much of this batch is in the dataset" is the
# question anybody looking at a batch is actually asking. It is derived per call
# and never stored — ``Release.asset_count`` is the frozen counterpart, and it
# belongs to the release.
#
# ``promoted`` is passed in rather than read here, and that is the cost model:
# the caller reads the trunk's membership **once per request** and every batch in
# a listing tests against the same set, so a page of twenty batches is one extra
# query rather than twenty. ``batch.asset_ids`` is already in memory — it is what
# ``asset_count`` counts. ``pre_label_run`` follows the same model, one call to
# ``BatchService.pre_label_runs`` for the whole listing.
class BatchOut(BaseModel):
    """A curated slice of a project's assets that moves through annotation together."""

    id: UUID
    project_id: UUID
    name: str
    state: BatchState
    schema_version: int | None
    asset_count: int
    progress: ProgressCounts
    allowed_actions: list[BatchAction]
    promoted_asset_count: int
    # The batch this one was cut from, when it is a correction of another. Null
    # means *not a correction of anything*, which is complete rather than
    # unknown — every batch that exists today answers null.
    parent_batch_id: UUID | None
    #: The most recent pre-labeling run against this batch, or `null` where none
    #: ever was. `ConnectionOut.download`'s reason, one resource over: a run
    #: outlives the request that launched it and the page that asked, so a
    #: dialog reopened after a cancelled or failed run can only tell that apart
    #: from a batch nobody has touched because the batch itself says so.
    pre_label_run: PreLabelRunOut | None
    #: The modalities of the assets the batch holds, sorted; empty only for an
    #: empty batch. More than one when it holds images and scans together.
    modalities: list[Literal["image", "point_cloud"]]

    @classmethod
    def of(
        cls,
        batch: Batch,
        counts: dict[AssetProgress, int],
        *,
        promoted: AbstractSet[UUID],
        pre_label_run: PreLabelRun | None,
        modalities: Sequence[Modality],
    ) -> Self:
        return cls(
            id=batch.id,
            project_id=batch.project_id,
            name=batch.name,
            state=batch.state,
            schema_version=batch.schema_version,
            asset_count=len(batch.asset_ids),
            progress=ProgressCounts.of(counts),
            allowed_actions=batch_actions(batch.state, progress=counts),
            promoted_asset_count=sum(1 for one in batch.asset_ids if one in promoted),
            parent_batch_id=batch.parent_batch_id,
            pre_label_run=None if pre_label_run is None else PreLabelRunOut.of(pre_label_run),
            modalities=list(modalities),
        )


class BatchPage(Page[BatchOut]):
    """A page of batches."""


class BatchFinishedOut(BaseModel):
    """A batch closed together with its jobs, and how many jobs that closed."""

    batch: BatchOut
    #: Jobs this call moved to `completed`; zero when every one already was.
    jobs_completed: int


# The three partition strategies are re-spelled rather than reused, for the
# reason at the top of this module: ``BySize``'s docstring carries RST
# double-backticks and ``BySegments``' carries a ``:func:`` role, and both would
# ship verbatim into the contract. The discriminator values are the domain's own,
# so a payload that parses here parses there.
#
# **The discriminator carries no default**, unlike the domain models these
# mirror, and that is deliberate: pydantic reads the tag out of the *input* to
# pick a variant, so a payload omitting it is refused however the field is
# declared. A default would emit ``kind`` as optional in the contract while the
# parser still required it — a schema that says a client may leave out the one
# field it must send.
class SingleJobBody(BaseModel):
    """One job for the whole batch."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["single"]

    def to_domain(self) -> SingleJob:
        return SingleJob()


class BySizeBody(BaseModel):
    """Jobs of a fixed number of assets each; the last one takes the remainder."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["by_size"]
    size: int

    def to_domain(self) -> BySize:
        return BySize(size=self.size)


class BySegmentsBody(BaseModel):
    """Exactly these segments, which must reproduce the batch with nothing over."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["by_segments"]
    segments: tuple[tuple[UUID, ...], ...]

    def to_domain(self) -> BySegments:
        return BySegments(segments=self.segments)


# A plain assignment, not a PEP 695 ``type`` alias — the latter emits a named
# component, which is reason 2 in this module's docstring.
PartitionBody = Annotated[SingleJobBody | BySizeBody | BySegmentsBody, Field(discriminator="kind")]


class BatchCreate(BaseModel):
    """A new draft batch: a name, and the assets to start it with."""

    model_config = ConfigDict(extra="forbid")

    name: str
    # Empty is legitimate — a batch nobody has filled yet is an intermediate
    # state, and `EmptyBatch` is what refuses *approving* one. The kernel refuses
    # an id outside the project with `AssetNotFound`, so nothing is restated here.
    asset_ids: list[UUID] = Field(default_factory=list)


class BatchMembership(BaseModel):
    """Which assets to put in, or take out of, a draft batch."""

    model_config = ConfigDict(extra="forbid")

    # Required, unlike `BatchCreate.asset_ids`: creating an empty batch is a
    # legitimate intermediate state, but *editing* membership without naming a
    # single asset is a request that means nothing, and a default would turn it
    # into a silent 200 that did nothing.
    asset_ids: list[UUID] = Field(min_length=1)


class BatchMembershipOut(BaseModel):
    """A membership edit's outcome: the batch afterwards, and what actually moved."""

    # Two facts rather than one, because the batch alone cannot answer the
    # question a bulk edit raises. `changed` is what *this call* wrote — every id
    # it was given minus the ones the batch already agreed about — so "removed 3"
    # can be told from "3 were already gone". An idempotent operation that reports
    # only the final state loses exactly that distinction, which leaves a surface
    # unable to tell "did N" from "nothing to do".
    batch: BatchOut
    changed: list[UUID]

    @classmethod
    def of(
        cls,
        change: MembershipChange,
        counts: dict[AssetProgress, int],
        *,
        promoted: AbstractSet[UUID],
        pre_label_run: PreLabelRun | None,
        modalities: Sequence[Modality],
    ) -> Self:
        return cls(
            batch=BatchOut.of(
                change.batch,
                counts,
                promoted=promoted,
                pre_label_run=pre_label_run,
                modalities=modalities,
            ),
            changed=list(change.changed),
        )


class BatchCorrection(BaseModel):
    """A correction of a completed batch: a name, and optionally a subset."""

    model_config = ConfigDict(extra="forbid")

    name: str
    # Empty means **the parent's whole membership**, which is why this cannot be
    # folded into `BatchCreate`: there the same value means "no assets", and one
    # field meaning two opposite things across two routes is worse than two
    # models. The kernel refuses an id the parent never carried.
    asset_ids: list[UUID] = Field(default_factory=list)


class BatchApprove(BaseModel):
    """How to cut the batch into jobs. One job for the whole batch by default."""

    model_config = ConfigDict(extra="forbid")

    partition: PartitionBody | None = None

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        # Parsing-time construction, for the reason in ``AttributeBody``: a
        # ``by_size`` of 0 is refused by ``BySize``'s own ``gt=0``, and a
        # pydantic ``ValidationError`` raised from a route body answers 500.
        self.to_domain()
        return self

    def to_domain(self) -> Partition | None:
        return None if self.partition is None else self.partition.to_domain()


class PreLabelRequest(BaseModel):
    """Which model should pre-label this batch, how sure it has to be, and whether it
    may replace its own earlier labels."""

    model_config = ConfigDict(extra="forbid")

    #: The inference connection that answers. Its model must offer a prompt a
    #: schema can be sent as (`text_detect`, `class_list` or `unprompted`); a
    #: point-prompt-only connection is refused.
    connection_id: UUID
    #: The floor a prediction must clear to be written, in [0, 1]. A text-prompt
    #: model scores *prompt affinity* — how well a region matches the words it was
    #: asked for — which is a different scale from a point-prompt model's mask
    #: quality, so a threshold tuned for one does not transfer to the other.
    #: Absent or `null`: 0.35, or 0.001 for a run that only classifies, whose tag
    #: scores are raw image-text similarities rather than probabilities. The run
    #: row records the floor applied.
    minimum_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    #: Per class, a floor replacing `minimum_confidence`: an uncalibrated score cut.
    class_minimum_confidence: dict[str, StrictFloat] | None = None
    #: Also rewrite the model labels on frames that are still `pre_labeled` —
    #: labels a model wrote and nobody has edited, confirmed or skipped. Those
    #: labels are superseded by this run's answer, one frame per transaction,
    #: and a frame the model now finds nothing on returns to `unannotated`.
    #: Frames anyone has touched in this batch are never affected. This cannot be undone.
    replace_model_labels: bool = False
    #: Which of the model's shapes the run writes. Absent or `null`: every shape
    #: the model produces (`ConnectionOut.produces`), which is the behaviour a
    #: request without this field has always had. Present: exactly these, each
    #: one the model produces — a region the model answers in any other shape
    #: is discarded and counted in `regions_discarded`, and a class is asked for
    #: only when it admits one of these. Naming a shape the model does not
    #: produce is 422 `GEOMETRY_NOT_PRODUCED`; an empty list is a validation
    #: error, never a run that writes nothing. Per run, not per class.
    geometries: list[GeometryType] | None = Field(default=None, min_length=1)
    #: The task to ask among the model's offers, a `Task` member. Absent: what
    #: a run has always asked. One the model has no offer for is 422 `UNSUPPORTED_TASK`.
    task: str | None = None
    #: The prompt kind the schema's classes are sent as: `text_detect`,
    #: `class_list` or `unprompted`. Absent: the first the model answers, in
    #: that order. Any other is 422 `UNSUPPORTED_PROMPT`.
    prompt: str | None = None
    #: How many whole-image tags a frame gets: `multi_label`, every class at or
    #: above the floor, or `single_label`, at most the top-scoring one. Absent or
    #: `null`: `multi_label`.
    #: `single_label` for a run that does not only classify is 422 `UNSUPPORTED_TASK`.
    label_policy: LabelPolicy | None = None


class ProjectPreLabelRequest(BaseModel):
    """Which model should pre-label this project's open batches, and which batches.

    `batch_ids` absent means every batch of the project that is open for
    annotation; present means exactly those — a batch outside the project is
    404, one not open is 409, an empty list names nothing and is 409 too, and
    the request is refused whole, never partly launched.
    """

    model_config = ConfigDict(extra="forbid")

    #: The inference connection that answers. Its model must offer a prompt a
    #: schema can be sent as (`text_detect`, `class_list` or `unprompted`); a
    #: point-prompt-only connection is refused.
    connection_id: UUID
    #: The floor a prediction must clear to be written, in [0, 1] — prompt
    #: affinity, the same scale and default `PreLabelRequest.minimum_confidence` names.
    minimum_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    #: `PreLabelRequest.class_minimum_confidence`, applied to every run.
    class_minimum_confidence: dict[str, StrictFloat] | None = None
    #: Exactly these batches, in this order. Absent: every open batch.
    batch_ids: list[UUID] | None = None
    #: Which of the model's shapes every run writes — `PreLabelRequest.geometries`,
    #: applied to each batch. Absent or `null`: every shape the model produces.
    geometries: list[GeometryType] | None = Field(default=None, min_length=1)
    #: The task to ask among the model's offers, a `Task` member. Absent: what
    #: a run has always asked. One the model has no offer for is 422 `UNSUPPORTED_TASK`.
    task: str | None = None
    #: The prompt kind the schema's classes are sent as: `text_detect`,
    #: `class_list` or `unprompted`. Absent: the first the model answers, in
    #: that order. Any other is 422 `UNSUPPORTED_PROMPT`.
    prompt: str | None = None
    #: `PreLabelRequest.label_policy`, applied to every run.
    label_policy: LabelPolicy | None = None


class PreLabelFanOutItemOut(BaseModel):
    """One job's row in a launch that fanned out over several."""

    batch_id: UUID
    batch_name: str
    #: The annotation job this row is over — the unit a run is over.
    annotation_job_id: UUID
    #: The `annotation.pre_label` row to poll — `GET /background-jobs/{id}` —
    #: the same row `JobOut.pre_label_run` remembers.
    job: BackgroundJobOut
    #: True when the row existed before this request: a run already queued or
    #: running for that job was joined rather than started again.
    joined: bool


class PreLabelFanOutOut(Page[PreLabelFanOutItemOut]):
    """Every job the launch fanned out over, one row each, in batch then segment order."""


# --- jobs --------------------------------------------------------------------


# ``task_group_id`` is absent: no route reaches a task group, so publishing the
# id would be contract surface that could never be removed — the rule that keeps
# a schema version's own UUID off ``SchemaVersionOut``. ``batch_id`` is here
# instead, because it is the handle a client actually needs: it leads to the
# pinned schema its work is judged against. The per-asset progress map is absent
# too; a job of fifty thousand assets must not ship one on every read, and the
# paged batch listing is where per-asset detail lives.
class JobOut(BaseModel):
    """One annotator's unit of work over a segment of a batch, and its most recent
    pre-labeling run, `null` where none ever ran."""

    id: UUID
    batch_id: UUID
    state: AnnotationJobState
    assignee: str | None
    asset_count: int
    allowed_actions: list[JobAction]
    pre_label_run: PreLabelRunOut | None

    # ``batch`` whole rather than an id: every action needs the batch open, which
    # is the dimension a client re-deriving these rules dropped. The per-asset map
    # stays unpublished and is still read here, because ``complete`` is refined by
    # whether every asset has settled — a refinement that costs no extra read.
    @classmethod
    def of(cls, job: AnnotationJob, *, batch: Batch, pre_label_run: PreLabelRun | None) -> Self:
        return cls(
            id=job.id,
            batch_id=batch.id,
            state=job.state,
            assignee=job.assignee,
            asset_count=len(job.progress),
            allowed_actions=job_actions(
                job.state, batch_state=batch.state, progress=job.progress.values()
            ),
            pre_label_run=None if pre_label_run is None else PreLabelRunOut.of(pre_label_run),
        )


class JobAssign(BaseModel):
    """The name to record for this job, or null to clear it."""

    model_config = ConfigDict(extra="forbid")

    assignee: str | None


class JobPage(Page[JobOut]):
    """A page of annotation jobs."""


class ObservedLabelOut(BaseModel):
    """An annotation of this asset a track observes, and the class that track keeps it to."""

    annotation_id: UUID
    track_id: UUID
    label_class: str


class WithheldActionsOut(BaseModel):
    """Actions a writable asset does not declare, and the refusal code asking for one gets."""

    code: str
    actions: list[AssetAction]


# Inherits rather than repeats ``AssetOut``'s eleven fields, so a field published
# there is published here too — the one place in this module where a widening
# should propagate, because these are the same asset seen from inside a batch.
class BatchAssetOut(AssetOut):
    """One item of a batch, with the job that carries it and where it has got to.

    `annotation_count` is every label on this asset. `min_confidence` is the lowest
    confidence among the labels a model wrote, or `null` when none carries one; the
    scale is the one the model that wrote them scores on — a text-prompt detector's
    prompt affinity, a point-prompt segmenter's mask quality.
    """

    job_id: UUID | None
    progress: AssetProgress | None
    allowed_actions: list[AssetAction]
    #: Why an action is missing from `allowed_actions` while `annotate` is in it;
    #: empty when the asset may not be written at all.
    withheld_actions: list[WithheldActionsOut]
    #: Every annotation of this asset a track observes, from any source: each
    #: keeps its track's class, which only a track operation changes.
    observed: list[ObservedLabelOut]
    annotation_count: int
    min_confidence: float | None
    #: Labels a model wrote, scored or not.
    model_count: int
    #: Labels a model wrote with no score; `min_confidence` cannot show them.
    unscored_model_count: int
    #: Distinct classes on this asset, sorted, and the subset a model wrote.
    classes: list[str]
    model_classes: list[str]
    #: Its progress was set by a bulk confirmation of the job's pre-labeled
    #: frames, not by a move on this one frame: its labels are the model's, and
    #: nobody confirmed them while looking at it. The next move clears it.
    bulk_confirmed: bool

    @classmethod
    def in_batch(
        cls,
        asset: Asset,
        *,
        job_id: UUID | None,
        job_state: AnnotationJobState | None,
        progress: AssetProgress | None,
        batch_state: BatchState,
        summary: AnnotationSummary,
        observed: Sequence[ObservedLabel],
        bulk_confirmed: bool,
    ) -> Self:
        # ``job_id``, ``job_state`` and ``progress`` are null together and exactly
        # while the batch is a draft, which is honest rather than lossy: a draft
        # has no jobs, so no asset in it has any of the three. ``batch_state`` and
        # ``job_state`` are arguments and not fields — each belongs to the
        # resource that publishes it — but nothing can be said about what this
        # asset allows without both.
        return cls(
            **AssetOut.of(asset).model_dump(),
            job_id=job_id,
            progress=progress,
            allowed_actions=asset_actions(progress, batch_state=batch_state, job_state=job_state),
            withheld_actions=[
                WithheldActionsOut(code=ERROR_CODES[refusal], actions=actions)
                for refusal, actions in asset_withheld(
                    progress, batch_state=batch_state, job_state=job_state
                ).items()
            ],
            observed=[
                ObservedLabelOut(
                    annotation_id=one.annotation_id,
                    track_id=one.track_id,
                    label_class=one.label_class,
                )
                for one in observed
            ],
            annotation_count=summary.count,
            min_confidence=summary.min_model_confidence,
            model_count=summary.model_count,
            unscored_model_count=summary.unscored_model_count,
            classes=list(summary.classes),
            model_classes=list(summary.model_classes),
            bulk_confirmed=bulk_confirmed,
        )


class BatchAssetPage(Page[BatchAssetOut]):
    """A page of the assets in a batch."""


class AssetProgressOut(BaseModel):
    """Where one asset of a job has got to."""

    asset_id: UUID
    progress: AssetProgress


class PreLabelConfirmationOut(BaseModel):
    """What one bulk confirmation of a job's pre-labeled frames did.

    `confirmed` are the frames moved `pre_labeled` -> `annotated`, the `confirm`
    edge, in job order; their labels keep `provenance: "model"`. `below_threshold`
    and `unscored` count the `pre_labeled` frames a `min_confidence` passed over:
    a model score under it, or a model label with no score at all.
    `not_model_labeled` counts those passed over whatever the threshold: no label,
    or one a model did not write.
    """

    job_id: UUID
    min_confidence: float | None
    confirmed: list[UUID]
    below_threshold: int
    unscored: int
    not_model_labeled: int

    @classmethod
    def of(cls, value: PreLabelConfirmation) -> Self:
        return cls(
            job_id=value.job_id,
            min_confidence=value.min_confidence,
            confirmed=list(value.confirmed),
            below_threshold=value.below_threshold,
            unscored=value.unscored,
            not_model_labeled=value.not_model_labeled,
        )


class PreLabelConfirmationSet(BaseModel):
    """Which pre-labeled frames to confirm: all of them, or those a threshold vouches for."""

    model_config = ConfigDict(extra="forbid")

    min_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class PreLabelAbandonRequest(BaseModel):
    """The pre-labeling run to abandon, exactly as `JobOut.pre_label_run` showed it.

    `run_id` is that run's `job_id` and `owner` its `owner`. Either no longer
    matching the job's running run answers 409 `PRE_LABEL_RUN_STALE`, so a
    decision made on an old reading never settles a newer run.
    """

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    owner: str = Field(min_length=1)


class AssetProgressSet(BaseModel):
    """The state to record for one asset."""

    model_config = ConfigDict(extra="forbid")

    progress: AssetProgress


# --- annotations -------------------------------------------------------------


# Re-spelled rather than reused, like the partition bodies above and for the same
# reason: every domain geometry docstring carries RST markup. The ``type`` values
# are ``GeometryType`` members, exactly as in the domain, so the discriminator is
# one vocabulary and not two parallel lists of strings.
#
# None of the domain's own bounds are restated here — a zero-width box, a polygon
# of two points, a confidence of 2.0. They are refused by the domain models when
# ``to_domain()`` runs inside the validator below, which is what carries the
# kernel's own wording into the 422. Restating them would be a second copy of a
# rule that already has an owner.
class BboxBody(BaseModel):
    """An axis-aligned rectangle: top-left corner plus size, in asset pixels."""

    model_config = ConfigDict(extra="forbid")

    type: Literal[GeometryType.BBOX]
    x: float
    y: float
    width: float
    height: float

    def to_domain(self) -> BboxGeometry:
        return BboxGeometry(x=self.x, y=self.y, width=self.width, height=self.height)

    @classmethod
    def of(cls, geometry: BboxGeometry) -> Self:
        return cls(
            type=GeometryType.BBOX,
            x=geometry.x,
            y=geometry.y,
            width=geometry.width,
            height=geometry.height,
        )


class ObbBody(BaseModel):
    """A rotated rectangle in asset pixels: centre, side lengths and angle.

    `cx`, `cy` are the centre; `width` and `height` are strictly positive; the
    width side runs along `(cos angle, sin angle)` with `angle` in radians and
    y down, so a positive angle turns clockwise on screen. Every value must be
    finite. A stored box is canonical: `width >= height` (sides swapped and
    `pi/2` added to the angle otherwise), `angle` in `[-pi/2, pi/2)`, and a
    square's angle in `[-pi/4, pi/4)`. A response may therefore spell a box
    differently from the request that wrote it, and still draw the same pixels.
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal[GeometryType.OBB]
    cx: float
    cy: float
    width: float
    height: float
    angle: float

    def to_domain(self) -> ObbGeometry:
        return ObbGeometry(
            cx=self.cx, cy=self.cy, width=self.width, height=self.height, angle=self.angle
        )

    @classmethod
    def of(cls, geometry: ObbGeometry) -> Self:
        return cls(
            type=GeometryType.OBB,
            cx=geometry.cx,
            cy=geometry.cy,
            width=geometry.width,
            height=geometry.height,
            angle=geometry.angle,
        )


class PolygonBody(BaseModel):
    """A closed polygon of at least three points. The closing edge is implicit."""

    model_config = ConfigDict(extra="forbid")

    type: Literal[GeometryType.POLYGON]
    points: list[tuple[float, float]]

    def to_domain(self) -> PolygonGeometry:
        return PolygonGeometry(points=self.points)

    @classmethod
    def of(cls, geometry: PolygonGeometry) -> Self:
        return cls(type=GeometryType.POLYGON, points=list(geometry.points))


class PolylineBody(BaseModel):
    """An open path of at least two points, in order. Nothing joins the ends.

    `visibility` is one state per point — the integer 0 unlabeled, 1 occluded,
    2 visible — or absent when nobody said; never null. A geometry is replaced
    whole, so an update that leaves it out clears it: resend it to keep it. One
    whose length differs from `points` is refused.
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal[GeometryType.POLYLINE]
    points: list[tuple[float, float]]
    visibility: VertexVisibilities = optional_visibility_field()

    @model_validator(mode="after")
    def _one_state_per_point(self) -> Self:
        check_vertex_visibility(self.visibility, self.points)
        return self

    def to_domain(self) -> PolylineGeometry:
        if self.visibility is None:
            return PolylineGeometry(points=self.points)
        return PolylineGeometry(points=self.points, visibility=self.visibility)

    @classmethod
    def of(cls, geometry: PolylineGeometry) -> Self:
        if geometry.visibility is None:
            return cls(type=GeometryType.POLYLINE, points=list(geometry.points))
        return cls(
            type=GeometryType.POLYLINE,
            points=list(geometry.points),
            visibility=geometry.visibility,
        )


class KeypointsBody(BaseModel):
    """At least one keypoint as finite `(x, y)` asset pixels, in order.

    The position in `points` is the keypoint's identity. When the class declares
    a keypoint spec, `points` carries exactly one point per name, in the spec's
    order, or the write is refused with `KEYPOINT_COUNT_MISMATCH`; without one,
    any count of at least one is accepted. Points are never reordered, padded or
    truncated. `visibility` follows the polyline's rules exactly: one state per
    point (0 unlabeled, 1 occluded, 2 visible), or absent; never null.
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal[GeometryType.KEYPOINTS]
    points: list[tuple[float, float]]
    visibility: VertexVisibilities = optional_visibility_field()

    @model_validator(mode="after")
    def _one_state_per_point(self) -> Self:
        check_vertex_visibility(self.visibility, self.points)
        return self

    def to_domain(self) -> KeypointsGeometry:
        if self.visibility is None:
            return KeypointsGeometry(points=self.points)
        return KeypointsGeometry(points=self.points, visibility=self.visibility)

    @classmethod
    def of(cls, geometry: KeypointsGeometry) -> Self:
        if geometry.visibility is None:
            return cls(type=GeometryType.KEYPOINTS, points=list(geometry.points))
        return cls(
            type=GeometryType.KEYPOINTS,
            points=list(geometry.points),
            visibility=geometry.visibility,
        )


class Polyline3DBody(BaseModel):
    """An open path of at least two `(x, y, z)` points, in order.

    On an image, points are metres in the camera sensor frame (x right, y down,
    z forward), read against the asset's effective calibration; with none the
    write is refused with `CALIBRATION_MISSING`. On a point-cloud scan they are
    in the frame its source declares (`lidar_flu`, `lidar_rfu`, `camera_rdf`)
    and need no calibration; a source declaring no frame is `CALIBRATION_MISSING`.
    No image-frame bounds check applies. `visibility` follows the 2D polyline's
    rules exactly.
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal[GeometryType.POLYLINE_3D]
    points: list[tuple[float, float, float]]
    visibility: VertexVisibilities = optional_visibility_field()

    @model_validator(mode="after")
    def _one_state_per_point(self) -> Self:
        check_vertex_visibility(self.visibility, self.points)
        return self

    def to_domain(self) -> Polyline3DGeometry:
        if self.visibility is None:
            return Polyline3DGeometry(points=self.points)
        return Polyline3DGeometry(points=self.points, visibility=self.visibility)

    @classmethod
    def of(cls, geometry: Polyline3DGeometry) -> Self:
        if geometry.visibility is None:
            return cls(type=GeometryType.POLYLINE_3D, points=list(geometry.points))
        return cls(
            type=GeometryType.POLYLINE_3D,
            points=list(geometry.points),
            visibility=geometry.visibility,
        )


class Cuboid3DBody(BaseModel):
    """A box: a center, a size and a yaw.

    `center` is the box's geometric centre; `size` is `[length, width, height]`,
    each strictly positive, with `length` along the heading and `width` across
    it. `yaw` is radians within `[-pi, pi]`, refused outside it rather than
    wrapped. No image-frame bounds check applies.

    On an image the box is in metres in the camera sensor frame (x right, y
    down, z forward): `height` runs along y, `yaw` turns about +y and the heading
    is `(cos yaw, 0, -sin yaw)`. It is read against the asset's effective
    calibration: with none the write is `CALIBRATION_MISSING`, and with one
    measured at another resolution `CALIBRATION_RESOLUTION_MISMATCH`.

    On a point-cloud scan the box is in the frame its source declares and needs
    no calibration: `height` runs along that frame's up axis, `yaw` turns
    counter-clockwise about up seen from above, and at 0 the heading is the
    frame's forward axis — `(cos yaw, sin yaw, 0)` on `lidar_flu`, `(-sin yaw,
    cos yaw, 0)` on `lidar_rfu`. On `camera_rdf` `height` runs along -y and the
    heading is `(-sin yaw, 0, cos yaw)`: +z at 0, not the image convention's +x.
    A source declaring no frame is `CALIBRATION_MISSING`.
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal[GeometryType.CUBOID_3D]
    center: tuple[float, float, float]
    size: tuple[float, float, float]
    yaw: float

    def to_domain(self) -> Cuboid3DGeometry:
        return Cuboid3DGeometry(center=self.center, size=self.size, yaw=self.yaw)

    @classmethod
    def of(cls, geometry: Cuboid3DGeometry) -> Self:
        return cls(
            type=GeometryType.CUBOID_3D,
            center=geometry.center,
            size=geometry.size,
            yaw=geometry.yaw,
        )


class MaskBody(BaseModel):
    """A binary pixel mask over the whole asset, as COCO compressed RLE.

    `size` is `[height, width]` in pixels and must equal the asset's pixel
    dimensions (422 `ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` otherwise); each side is at most
    32768 and the area at most 100000000 pixels. `counts` is the COCO compressed
    RLE string — runs over the pixels in column-major order, first run
    background, `1` foreground — at most 1048576 characters, and its runs must
    sum to exactly `height * width`. A malformed or oversized mask is 422
    `VALIDATION_ERROR`. A stored mask is canonical, so a response may spell
    `counts` differently from the request and still hold the same pixels. An
    all-background mask is valid. Uncompressed run lists are not accepted here.
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal[GeometryType.MASK]
    size: tuple[Annotated[int, Field(strict=True)], Annotated[int, Field(strict=True)]]
    counts: str

    # The body validator and the route each ask for the domain mask; decoding a
    # large one is the expensive part, so the second ask reuses the first.
    _domain: tuple[tuple[int, int], str, MaskGeometry] | None = PrivateAttr(default=None)

    def to_domain(self) -> MaskGeometry:
        if self._domain is not None:
            size, counts, geometry = self._domain
            if size == self.size and counts is self.counts:
                return geometry
        geometry = MaskGeometry(size=self.size, counts=self.counts)
        self._domain = (self.size, self.counts, geometry)
        return geometry

    @classmethod
    def of(cls, geometry: MaskGeometry) -> Self:
        return cls(type=GeometryType.MASK, size=geometry.size, counts=geometry.counts)


class ClassificationBody(BaseModel):
    """A whole-asset tag: a class with no coordinates."""

    model_config = ConfigDict(extra="forbid")

    type: Literal[GeometryType.CLASSIFICATION_TAG]

    def to_domain(self) -> ClassificationGeometry:
        return ClassificationGeometry()

    @classmethod
    def of(cls, geometry: ClassificationGeometry) -> Self:
        return cls(type=GeometryType.CLASSIFICATION_TAG)


GeometryBody = Annotated[
    BboxBody
    | ObbBody
    | PolygonBody
    | PolylineBody
    | KeypointsBody
    | Polyline3DBody
    | Cuboid3DBody
    | MaskBody
    | ClassificationBody,
    Field(discriminator="type"),
]


def geometry_of(
    geometry: Geometry,
) -> (
    BboxBody
    | ObbBody
    | PolygonBody
    | PolylineBody
    | KeypointsBody
    | Polyline3DBody
    | Cuboid3DBody
    | MaskBody
    | ClassificationBody
):
    """The wire form of a stored geometry, matched on the same discriminator."""
    match geometry:
        case BboxGeometry():
            return BboxBody.of(geometry)
        case ObbGeometry():
            return ObbBody.of(geometry)
        case PolygonGeometry():
            return PolygonBody.of(geometry)
        case PolylineGeometry():
            return PolylineBody.of(geometry)
        case KeypointsGeometry():
            return KeypointsBody.of(geometry)
        case Polyline3DGeometry():
            return Polyline3DBody.of(geometry)
        case Cuboid3DGeometry():
            return Cuboid3DBody.of(geometry)
        case MaskGeometry():
            return MaskBody.of(geometry)
        case ClassificationGeometry():
            return ClassificationBody.of(geometry)
        case _:
            assert_never(geometry)


class InferenceComponentBody(BaseModel):
    """One stage of a composite pipeline. `parameters` never hold a prompt's contents."""

    model_config = ConfigDict(extra="forbid")

    #: A `ComponentRole` member.
    role: str
    model_id: str
    model_revision: str
    task: str | None = None
    prompt: str | None = None
    runtime: str | None = None
    parameters: dict[str, bool | int | float | str] = Field(default_factory=dict)

    @classmethod
    def of(cls, value: InferenceComponent) -> Self:
        return cls(
            role=value.role.value,
            model_id=value.model_id,
            model_revision=value.model_revision,
            task=None if value.task is None else value.task.value,
            prompt=None if value.prompt is None else value.prompt.value,
            runtime=value.runtime,
            parameters=dict(value.parameters),
        )

    def to_domain(self) -> InferenceComponent:
        return InferenceComponent(
            role=ComponentRole(self.role),
            model_id=self.model_id,
            model_revision=self.model_revision,
            task=None if self.task is None else Task(self.task),
            prompt=None if self.prompt is None else ModelCapability(self.prompt),
            runtime=self.runtime,
            parameters=self.parameters,
        )


class OriginComponentBody(BaseModel):
    """A pipeline stage and the connection that ran it."""

    model_config = ConfigDict(extra="forbid")

    connection_id: UUID
    component: InferenceComponentBody


# ``schema_version`` is deliberately not on either request: ``AnnotationService``
# stamps the version its batch pinned over whatever a caller passes, so a field
# here would be one a client could set and never observe. ``to_domain`` passes 1
# as the placeholder the SDK docs already use.
#
# ``attributes`` is spelled inline rather than through the domain's
# ``AttributeValue``, which is a PEP 695 alias and would land in ``components``.
# ``prompt`` and ``task`` travel as strings, as on the pre-label request: both
# vocabularies are published open, and a request field is never documented open.
class SuggestedByBody(BaseModel):
    """Which inference connection suggested a model's label, and how it was asked.

    The server records the connection's own model, revision and driver; nothing
    here names a model. The prompt's contents are never sent or stored.
    """

    model_config = ConfigDict(extra="forbid")

    connection_id: UUID
    #: A `ModelCapability` member: `point_suggest`, `text_detect`, `class_list`,
    #: `unprompted` or `box_suggest`. One the connection is not asked with is 422
    #: `INVALID_ANNOTATION`.
    prompt: str
    #: A `Task` member. Absent: the one task whose offers under `prompt` produce
    #: the label's shape, or none recorded when that is not exactly one.
    task: str | None = None
    #: A composite pipeline's stages in run order, as the proposal origin named
    #: them; the last runs on `connection_id`. A stage whose connection is gone
    #: or no longer runs the model, revision and driver it names is 422
    #: `INVALID_ANNOTATION`. Empty for one model.
    components: list[OriginComponentBody] = Field(default_factory=list)

    def to_domain(self) -> SuggestionSource:
        return SuggestionSource(
            connection_id=self.connection_id,
            prompt=ModelCapability(self.prompt),
            task=None if self.task is None else Task(self.task),
            components=tuple(
                OriginComponent(
                    connection_id=stage.connection_id, component=stage.component.to_domain()
                )
                for stage in self.components
            ),
        )


class AnnotationCreate(BaseModel):
    """One annotation to store, judged against the version its batch pinned."""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    label_class: str
    geometry: GeometryBody
    attributes: dict[str, bool | float | str] = {}
    provenance: Literal["human", "model", "import"]
    model_ref: str | None = None
    confidence: float | None = None
    #: A model's label only: the connection that suggested it. The stored label
    #: then carries `inference`, read from that connection. Absent: `inference`
    #: is null.
    suggested_by: SuggestedByBody | None = None

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        # Load-bearing, and the same trap ``AttributeBody`` documents.
        # ``provenance='model'`` with no ``model_ref``, a confidence outside
        # [0, 1] and a zero-area box are all refused by ``Annotation`` and its
        # geometries with a *pydantic* ``ValidationError`` — which is neither a
        # ``VisionSetError`` nor a ``RequestValidationError``, so without this it
        # reaches the catch-all handler and answers 500 to a malformed payload.
        self.to_domain()
        self.source()
        return self

    def source(self) -> SuggestionSource | None:
        return None if self.suggested_by is None else self.suggested_by.to_domain()

    def to_domain(self) -> Annotation:
        return Annotation(
            asset_id=self.asset_id,
            label_class=self.label_class,
            schema_version=1,
            geometry=self.geometry.to_domain(),
            attributes=dict(self.attributes),
            provenance=self.provenance,
            model_ref=self.model_ref,
            confidence=self.confidence,
        )


# Addressed by ``id`` and by nothing else — annotations are never reached by
# index or position. ``asset_id`` is absent because the stored one wins: moving a
# label to another asset is a delete and an add, not an edit, and the SDK would
# silently discard the field anyway.
class AnnotationUpdate(BaseModel):
    """One stored annotation, replaced whole."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    label_class: str
    geometry: GeometryBody
    attributes: dict[str, bool | float | str] = {}
    provenance: Literal["human", "model", "import"]
    model_ref: str | None = None
    confidence: float | None = None

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        self.to_domain()
        return self

    def to_domain(self) -> AnnotationReplacement:
        return AnnotationReplacement(
            id=self.id,
            label_class=self.label_class,
            geometry=self.geometry.to_domain(),
            attributes=dict(self.attributes),
            provenance=self.provenance,
            model_ref=self.model_ref,
            confidence=self.confidence,
        )


class InferenceProvenanceOut(BaseModel):
    """How a model produced a label. A null field was not recorded; it never means "none"."""

    model_id: str
    model_revision: str
    #: A `Task` member: the task whose offer produced the shape, or null when no
    #: single one did.
    task: str | None
    #: A `ModelCapability` member: the kind of prompt the model was asked with.
    #: The prompt's contents are not recorded.
    prompt: str | None
    #: The inference driver that ran the model, e.g. `sam`, `grounding-dino` or `http`.
    runtime: str | None
    #: The floor the label cleared, an uncalibrated score cut; null if not recorded.
    minimum_confidence: float | None = None
    #: The stages of a composite pipeline in the order they ran, the last
    #: having produced the label. Empty for a single model.
    components: list[InferenceComponentBody] = Field(default_factory=list)

    @classmethod
    def of(cls, value: InferenceProvenance) -> Self:
        return cls(
            model_id=value.model_id,
            model_revision=value.model_revision,
            task=None if value.task is None else value.task.value,
            prompt=None if value.prompt is None else value.prompt.value,
            runtime=value.runtime,
            minimum_confidence=value.minimum_confidence,
            components=[InferenceComponentBody.of(one) for one in value.components],
        )


class AnnotationOut(BaseModel):
    """One stored annotation, in the asset's own pixel frame."""

    id: UUID
    asset_id: UUID
    label_class: str
    schema_version: int
    geometry: GeometryBody
    attributes: dict[str, bool | float | str]
    provenance: Literal["human", "model", "import"]
    model_ref: str | None
    confidence: float | None
    # Which round of work produced this label. Null means genuinely unknown: a
    # label written before the column existed whose asset belonged to more than
    # one job, so nothing could attribute it. Not to be confused with
    # ``provenance``, which says what *kind of thing* made it.
    job_id: UUID | None
    # How the model was run, for a label a pre-label run or a proposal
    # acceptance wrote. Null means not recorded: an older label, or one a client
    # wrote with `provenance: model`, whose account of the model is `model_ref`.
    inference: InferenceProvenanceOut | None

    @classmethod
    def of(cls, annotation: Annotation) -> Self:
        return cls(
            id=annotation.id,
            asset_id=annotation.asset_id,
            label_class=annotation.label_class,
            schema_version=annotation.schema_version,
            geometry=geometry_of(annotation.geometry),
            attributes=dict(annotation.attributes),
            provenance=annotation.provenance,
            model_ref=annotation.model_ref,
            confidence=annotation.confidence,
            job_id=annotation.job_id,
            inference=(
                None
                if annotation.inference is None
                else InferenceProvenanceOut.of(annotation.inference)
            ),
        )


class AnnotationPage(Page[AnnotationOut]):
    """A page of annotations."""


# --- proposals -----------------------------------------------------------------


class ProposalRequest(BaseModel):
    """Which model to ask about one asset of a job, and what to ask it for."""

    model_config = ConfigDict(extra="forbid")

    connection_id: UUID
    #: A second connection whose model outlines each box the first one finds:
    #: `connection_id` is then the detector, asked for `detect` with
    #: `text_detect`, and this the segmenter, asked for `segment` with
    #: `box_suggest`. Absent: one model, as always. The same connection twice is
    #: 422 `PIPELINE_CONNECTION_REUSED`; either one without that offer is 422
    #: `UNSUPPORTED_PROMPT` or `UNSUPPORTED_TASK`.
    segmenter_connection_id: UUID | None = None
    #: A second connection whose model estimates the joints of each person the
    #: first one finds: `connection_id` is then the detector, asked for `detect`
    #: with the schema's keypoints classes, and this the pose model, asked for
    #: `pose` with `box_suggest`. Not with `segmenter_connection_id` (422
    #: `UNSUPPORTED_TASK`). A schema with no keypoints class whose keypoint spec
    #: names the model's joints in its order is 409 `KEYPOINT_SKELETON_MISMATCH`.
    pose_connection_id: UUID | None = None
    #: A pipeline specification, `{"stages": [...]}`, read by `PipelineSpec.read`:
    #: its stages say what runs, `connection_id` must be its first stage's, and
    #: neither second connection above may be named beside it. Anything that is not
    #: a specification is 422 `INVALID_PIPELINE`; see `POST /inference/pipelines/validate`.
    pipeline: Any = None
    #: The task to ask among the model's offers, a `Task` member. Absent: what
    #: a run has always asked. One the model has no offer for is 422 `UNSUPPORTED_TASK`.
    task: str | None = None
    #: The prompt kind the schema's classes are sent as: `text_detect`,
    #: `class_list` or `unprompted`. Absent: the first the model answers, in
    #: that order. Any other is 422 `UNSUPPORTED_PROMPT`.
    prompt: str | None = None

    #: Which of the model's shapes to keep; `PreLabelRequest.geometries`.
    geometries: list[GeometryType] | None = Field(default=None, min_length=1)
    #: Per class, which of its shapes to keep. A class not named keeps every
    #: shape it admits of the run's. Naming a class the pinned schema does not
    #: declare, or a shape it cannot be written in, is 422 `GEOMETRY_NOT_PRODUCED`.
    class_geometries: dict[str, list[GeometryType]] | None = None
    #: Regions scored below this are not proposed. Absent or `null`: the
    #: pre-label default, `PreLabelRequest.minimum_confidence`.
    minimum_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    #: `PreLabelRequest.class_minimum_confidence`; a pipeline's detector takes it.
    class_minimum_confidence: dict[str, StrictFloat] | None = None
    phrases: dict[str, str] | None = None
    #: `PreLabelRequest.label_policy`.
    label_policy: LabelPolicy | None = None


class ProposalOriginBody(BaseModel):
    """What a proposal set was made against. Sent back unchanged to accept from it."""

    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    asset_id: UUID
    content_hash: str
    schema_version: int = Field(ge=1)
    connection_id: UUID
    model_id: str
    model_revision: str
    model_ref: str
    #: A `ModelCapability` member.
    prompt: str
    #: A `Task` member, or null when the request named none.
    task: str | None
    #: The inference driver that answered, or null when the connection recorded none.
    runtime: str | None
    #: The stages of a composite pipeline in run order; empty for one model.
    components: list[OriginComponentBody] = Field(default_factory=list)
    #: One model's run-wide floor; null for a pipeline (its detector stage records it).
    minimum_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    class_minimum_confidence: dict[str, float] | None = None

    @classmethod
    def of(cls, origin: ProposalOrigin) -> Self:
        return cls(
            job_id=origin.job_id,
            asset_id=origin.asset_id,
            content_hash=origin.content_hash,
            schema_version=origin.schema_version,
            connection_id=origin.connection_id,
            model_id=origin.model_id,
            model_revision=origin.model_revision,
            model_ref=origin.model_ref,
            prompt=origin.prompt.value,
            task=None if origin.task is None else origin.task.value,
            runtime=origin.runtime,
            components=[
                OriginComponentBody(
                    connection_id=one.connection_id,
                    component=InferenceComponentBody.of(one.component),
                )
                for one in origin.components
            ],
            minimum_confidence=origin.minimum_confidence,
            class_minimum_confidence=origin.class_minimum_confidence,
        )

    def to_domain(self) -> ProposalOrigin:
        return ProposalOrigin(
            job_id=self.job_id,
            asset_id=self.asset_id,
            content_hash=self.content_hash,
            schema_version=self.schema_version,
            connection_id=self.connection_id,
            model_id=self.model_id,
            model_revision=self.model_revision,
            model_ref=self.model_ref,
            prompt=ModelCapability(self.prompt),
            task=None if self.task is None else Task(self.task),
            runtime=self.runtime,
            components=tuple(
                OriginComponent(
                    connection_id=one.connection_id,
                    component=one.component.to_domain(),
                )
                for one in self.components
            ),
            minimum_confidence=self.minimum_confidence,
            class_minimum_confidence=self.class_minimum_confidence,
        )


class ProposalBody(BaseModel):
    """One proposal selected for acceptance, exactly as it was proposed."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    label_class: str
    confidence: float = Field(ge=0.0, le=1.0)
    geometry: GeometryBody
    #: A `Task` member, or null; part of what is checked.
    task: str | None
    #: Echoed from the proposal so it can be sent back whole; not part of what is checked.
    label: str | None = None
    #: Echoed from the proposal so it can be sent back whole; not part of what is checked.
    mask_confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        # Parsing-time construction, for the reason in ``AttributeBody``.
        self.to_domain()
        return self

    def to_domain(self) -> Proposal:
        return Proposal(
            id=self.id,
            label_class=self.label_class,
            confidence=self.confidence,
            geometry=self.geometry.to_domain(),
            task=None if self.task is None else Task(self.task),
        )


class ProposalOut(BaseModel):
    """One region the model proposed, as the class it would be written as. Not stored."""

    #: Derived from the proposal and its origin; the annotation's id once accepted.
    id: UUID
    label_class: str
    #: What the model answered with, before mapping onto the class.
    label: str | None
    confidence: float
    #: In the asset's native pixel frame.
    geometry: GeometryBody
    #: A `Task` member: the task whose offer produced this shape, or null when no
    #: single one did. Recorded on the label when it is accepted.
    task: str | None
    #: A pipeline's segmenter's own score for the mask, beside `confidence`,
    #: which is the detector's. Null for a single model.
    mask_confidence: float | None = None


class ProposalSetOut(BaseModel):
    """What a model proposed for one asset. Nothing is written; accept to store some of it.

    `plan` is the plan a pre-label run with the same connection and selection
    over the job's batch asks under.
    """

    origin: ProposalOriginBody
    proposals: list[ProposalOut]
    plan: PreLabelPlanOut
    #: Regions whose label names no asked class, or whose shape the class does not take.
    regions_discarded: int
    #: Regions with no overlap with the asset.
    regions_out_of_bounds: int
    #: Whole-image tags not proposed because the asset already carries that tag,
    #: or, under `single_label`, any tag.
    regions_already_tagged: int
    #: A pipeline's detections the segmenter gave no usable outline for. 0 for one model.
    instances_unsegmented: int = 0

    @classmethod
    def of(cls, proposed: ProposalSet) -> Self:
        return cls(
            origin=ProposalOriginBody.of(proposed.origin),
            proposals=[
                ProposalOut(
                    id=one.id,
                    label_class=one.label_class,
                    label=one.label,
                    confidence=one.confidence,
                    geometry=geometry_of(one.geometry),
                    task=None if one.task is None else one.task.value,
                    mask_confidence=one.mask_confidence,
                )
                for one in proposed.proposals
            ],
            plan=PreLabelPlanOut.of(proposed.plan),
            regions_discarded=proposed.regions_discarded,
            regions_out_of_bounds=proposed.regions_out_of_bounds,
            regions_already_tagged=proposed.regions_already_tagged,
            instances_unsegmented=proposed.instances_unsegmented,
        )


class ProposalAcceptRequest(BaseModel):
    """The proposals to store, the origin they were made against, and who stands behind them."""

    model_config = ConfigDict(extra="forbid")

    origin: ProposalOriginBody
    proposals: list[ProposalBody] = Field(min_length=1)
    #: `reviewed`: a person accepts them and the asset lands `annotated`.
    #: `unreviewed` (default): nobody judged them, and they enter an untouched
    #: asset at `pre_labeled`. Neither replaces a stored label.
    intent: AcceptIntent = AcceptIntent.UNREVIEWED


class ProposalAcceptanceOut(BaseModel):
    """What an acceptance stored, and how many selected proposals were already stored."""

    written: list[AnnotationOut]
    already_accepted: int

    @classmethod
    def of(cls, acceptance: ProposalAcceptance) -> Self:
        return cls(
            written=[AnnotationOut.of(one) for one in acceptance.written],
            already_accepted=acceptance.already_accepted,
        )


class AssociationParametersBody(BaseModel):
    """What links one frame's boxes to the next. Every field may be left out."""

    model_config = ConfigDict(extra="forbid")

    #: The least overlap with a track's last box that continues it.
    iou_threshold: float = Field(default=0.5, gt=0.0, le=1.0)
    #: How many positions a track may be missing from and still continue, at most 30.
    max_gap: int = Field(default=2, ge=0, le=MAX_ASSOCIATION_GAP)
    #: Tracks observing fewer frames than this are not proposed.
    minimum_track_length: int = Field(default=1, ge=1, le=MAX_TRACKING_OCCURRENCES)

    @classmethod
    def of(cls, value: AssociationParameters) -> Self:
        return cls(
            iou_threshold=value.iou_threshold,
            max_gap=value.max_gap,
            minimum_track_length=value.minimum_track_length,
        )

    def to_domain(self) -> AssociationParameters:
        return AssociationParameters(
            iou_threshold=self.iou_threshold,
            max_gap=self.max_gap,
            minimum_track_length=self.minimum_track_length,
        )


class TrackProposalRequest(BaseModel):
    """Which detector to run over which positions of a sequence, and how to link its boxes."""

    model_config = ConfigDict(extra="forbid")

    connection_id: UUID
    source_id: UUID
    #: The first and last position of the range, both held by the source; `start <= end`,
    #: and at most 300 occurrences between them.
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    #: `detection_association` (default). `mask_propagation` is named and refused
    #: with 422 `TRACKING_MODE_UNSUPPORTED`.
    mode: TrackingMode = TrackingMode.DETECTION_ASSOCIATION
    #: `text_detect` or `class_list`; absent, the first the model answers.
    prompt: str | None = None
    association: AssociationParametersBody | None = None
    #: Detections scored below this are not linked. Absent: the pre-label default.
    minimum_confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        self.sequence()
        return self

    def sequence(self) -> SequenceRange:
        return SequenceRange(source_id=self.source_id, start=self.start, end=self.end)


class TrackProposalOriginBody(BaseModel):
    """What a tracking run was made against. Sent back unchanged to accept from it."""

    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    source_id: UUID
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    schema_version: int = Field(ge=1)
    connection_id: UUID
    model_id: str
    model_revision: str
    model_ref: str
    #: A `ModelCapability` member.
    prompt: str
    runtime: str | None
    #: A `TrackingMode` member.
    mode: str
    #: The association rule, `greedy_iou_v1`.
    algorithm: str
    parameters: AssociationParametersBody
    minimum_confidence: float = Field(ge=0.0, le=1.0)

    @classmethod
    def of(cls, origin: TrackProposalOrigin) -> Self:
        return cls(
            job_id=origin.job_id,
            source_id=origin.sequence.source_id,
            start=origin.sequence.start,
            end=origin.sequence.end,
            schema_version=origin.schema_version,
            connection_id=origin.connection_id,
            model_id=origin.model_id,
            model_revision=origin.model_revision,
            model_ref=origin.model_ref,
            prompt=origin.prompt.value,
            runtime=origin.runtime,
            mode=origin.mode.value,
            algorithm=origin.algorithm,
            parameters=AssociationParametersBody.of(origin.parameters),
            minimum_confidence=origin.minimum_confidence,
        )

    def to_domain(self) -> TrackProposalOrigin:
        return TrackProposalOrigin(
            job_id=self.job_id,
            sequence=SequenceRange(source_id=self.source_id, start=self.start, end=self.end),
            schema_version=self.schema_version,
            connection_id=self.connection_id,
            model_id=self.model_id,
            model_revision=self.model_revision,
            model_ref=self.model_ref,
            prompt=ModelCapability(self.prompt),
            runtime=self.runtime,
            mode=TrackingMode(self.mode),
            algorithm=self.algorithm,
            parameters=self.parameters.to_domain(),
            minimum_confidence=self.minimum_confidence,
        )


class TrackProposalFrameBody(BaseModel):
    """One occurrence a proposed track observes, and the box proposed there."""

    model_config = ConfigDict(extra="forbid")

    occurrence_id: UUID
    position: int = Field(ge=0)
    asset_id: UUID
    content_hash: str
    #: Derived from the box and the origin; the annotation's id once accepted.
    annotation_id: UUID
    #: In the asset's native pixel frame.
    geometry: BboxBody
    confidence: float = Field(ge=0.0, le=1.0)
    #: What the model answered with, before mapping; not part of what is checked.
    label: str | None = None

    @classmethod
    def of(cls, frame: TrackProposalFrame) -> Self:
        return cls(
            occurrence_id=frame.occurrence_id,
            position=frame.position,
            asset_id=frame.asset_id,
            content_hash=frame.content_hash,
            annotation_id=frame.annotation_id,
            geometry=BboxBody.of(frame.geometry),
            confidence=frame.confidence,
            label=frame.label,
        )

    def to_domain(self) -> TrackProposalFrame:
        return TrackProposalFrame(
            occurrence_id=self.occurrence_id,
            position=self.position,
            asset_id=self.asset_id,
            content_hash=self.content_hash,
            annotation_id=self.annotation_id,
            geometry=self.geometry.to_domain(),
            confidence=self.confidence,
            label=self.label,
        )


class TrackProposalBody(BaseModel):
    """One proposed track: a class and its frames in position order. Sent back unchanged."""

    model_config = ConfigDict(extra="forbid")

    #: Derived from the frames and the origin; the track's id once accepted.
    id: UUID
    label_class: str
    frames: list[TrackProposalFrameBody] = Field(min_length=1)

    @classmethod
    def of(cls, proposal: TrackProposal) -> Self:
        return cls(
            id=proposal.id,
            label_class=proposal.label_class,
            frames=[TrackProposalFrameBody.of(frame) for frame in proposal.frames],
        )

    def to_domain(self) -> TrackProposal:
        return TrackProposal(
            id=self.id,
            label_class=self.label_class,
            frames=tuple(frame.to_domain() for frame in self.frames),
        )


class TrackProposalSetOut(BaseModel):
    """The tracks a run proposed over a range. Nothing is written; accept to store some."""

    origin: TrackProposalOriginBody
    tracks: list[TrackProposalBody]
    #: Occurrences the detector answered for; a repeated asset counts once per occurrence.
    frames_run: int
    #: The first position the run would not cross, because its asset is not
    #: `unannotated` in the job or the job does not carry it; null when it reached `end`.
    stopped_at: int | None
    #: That position's progress, or null when the job does not carry its asset.
    stopped_progress: AssetProgress | None
    #: Detections whose label names no asked class.
    detections_discarded: int
    #: Detections with no overlap with their asset.
    detections_out_of_bounds: int
    #: Detections in no proposed track, because theirs was shorter than the minimum.
    detections_unlinked: int

    @classmethod
    def of(cls, proposed: TrackProposalSet) -> Self:
        return cls(
            origin=TrackProposalOriginBody.of(proposed.origin),
            tracks=[TrackProposalBody.of(one) for one in proposed.tracks],
            frames_run=proposed.frames_run,
            stopped_at=proposed.stopped_at,
            stopped_progress=proposed.stopped_progress,
            detections_discarded=proposed.detections_discarded,
            detections_out_of_bounds=proposed.detections_out_of_bounds,
            detections_unlinked=proposed.detections_unlinked,
        )


class TrackProposalAcceptRequest(BaseModel):
    """The proposed tracks a person accepts, and the origin they were proposed against."""

    model_config = ConfigDict(extra="forbid")

    origin: TrackProposalOriginBody
    tracks: list[TrackProposalBody] = Field(min_length=1)


class TrackProposalAcceptanceOut(BaseModel):
    """The tracks an acceptance stored, and how many selected were already stored."""

    tracks: list[TrackOut]
    annotations_written: int
    already_accepted: int

    @classmethod
    def of(cls, acceptance: TrackProposalAcceptance) -> Self:
        return cls(
            tracks=[TrackOut.of(one) for one in acceptance.tracks],
            annotations_written=acceptance.annotations_written,
            already_accepted=acceptance.already_accepted,
        )


# --- frame occurrences and tracks ----------------------------------------------


class FrameOccurrenceOut(BaseModel):
    """One position of a sequence source, and the asset that position decoded to."""

    id: UUID
    source_id: UUID
    position: int
    #: Seconds into the clip; null when the source recorded no timing, which is not 0.
    timestamp: float | None
    asset_id: UUID

    @classmethod
    def of(cls, value: FrameOccurrence) -> Self:
        return cls(
            id=value.id,
            source_id=value.source_id,
            position=value.position,
            timestamp=value.timestamp,
            asset_id=value.asset_id,
        )


class FrameOccurrencePage(Page[FrameOccurrenceOut]):
    """A page of frame occurrences, in position order."""


class TrackObservationOut(BaseModel):
    """One occurrence a track observes, and the annotation drawn there."""

    occurrence_id: UUID
    position: int
    timestamp: float | None
    asset_id: UUID
    annotation_id: UUID

    @classmethod
    def of(cls, value: ObservedFrame) -> Self:
        return cls(
            occurrence_id=value.occurrence_id,
            position=value.position,
            timestamp=value.timestamp,
            asset_id=value.asset_id,
            annotation_id=value.annotation_id,
        )


class TrackOut(BaseModel):
    """One object followed through a sequence source, with its observations in position order."""

    id: UUID
    source_id: UUID
    label_class: str
    #: An identity an imported dataset brought with it, unique within the source.
    external_id: str | None
    observations: list[TrackObservationOut]
    #: The geometry every observation shares, a rotated box counted as `bbox`;
    #: null while the track observes nothing.
    geometry_kind: GeometryType | None = None

    @classmethod
    def of(cls, value: TrackDetail) -> Self:
        return cls(
            id=value.track.id,
            source_id=value.track.source_id,
            label_class=value.track.label_class,
            external_id=value.track.external_id,
            observations=[TrackObservationOut.of(frame) for frame in value.observations],
            geometry_kind=value.geometry_kind,
        )


class TrackPage(Page[TrackOut]):
    """A page of tracks."""


class TrackStatusOut(BaseModel):
    """How far one batch's work on a track's observed assets has got."""

    track_id: UUID
    batch_id: UUID
    #: Observations counted by the progress of the asset each sits on in the batch.
    progress: ProgressCounts
    #: Observations on assets the batch does not hold.
    outside: int
    #: At least one observation, all held by the batch, each on a settled asset.
    settled: bool

    @classmethod
    def of(cls, value: TrackStatus) -> Self:
        return cls(
            track_id=value.track_id,
            batch_id=value.batch_id,
            progress=ProgressCounts.of(dict(value.progress)),
            outside=value.outside,
            settled=value.settled,
        )


class TrackSplitOut(BaseModel):
    """The shortened track, and the new one holding the cut-off observations."""

    kept: TrackOut
    created: TrackOut

    @classmethod
    def of(cls, kept: TrackDetail, created: TrackDetail) -> Self:
        return cls(kept=TrackOut.of(kept), created=TrackOut.of(created))


# ``min_length`` is load-bearing: ``Track`` refuses a blank class or external id
# with a pydantic error, which would answer 500 rather than 422.
class TrackCreate(BaseModel):
    """A new, empty track of one class."""

    model_config = ConfigDict(extra="forbid")

    label_class: WireText = Field(min_length=1)
    external_id: WireText | None = Field(default=None, min_length=1)


class ObservationCreate(BaseModel):
    """An occurrence for the track to observe, and the annotation drawn there."""

    model_config = ConfigDict(extra="forbid")

    occurrence_id: UUID
    annotation_id: UUID


class ObservationsRemove(BaseModel):
    """The occurrences whose observations leave the track, all together or not at all."""

    model_config = ConfigDict(extra="forbid")

    occurrence_ids: list[UUID]


class TrackClassBody(BaseModel):
    """The class a track and every annotation it observes take."""

    model_config = ConfigDict(extra="forbid")

    label_class: WireText = Field(min_length=1)


class TrackMerge(BaseModel):
    """The track to absorb."""

    model_config = ConfigDict(extra="forbid")

    track_id: UUID


class TrackSplit(BaseModel):
    """Where to cut: this occurrence and every later one move to a new track."""

    model_config = ConfigDict(extra="forbid")

    occurrence_id: UUID


# --- datasets ----------------------------------------------------------------


# ``project_id`` is here where ``ProjectOut.workspace_id`` was left out, and the
# difference is that a project genuinely has many datasets' worth of siblings on
# this server while a workspace has exactly one value. It is also the only way
# back up: a client that got here through ``/datasets/{id}`` has no other route
# to the project the trunk belongs to.
class DatasetOut(BaseModel):
    """A project's curated trunk of training data."""

    id: UUID
    project_id: UUID
    name: str
    description: str | None

    @classmethod
    def of(cls, dataset: Dataset) -> Self:
        return cls(
            id=dataset.id,
            project_id=dataset.project_id,
            name=dataset.name,
            description=dataset.description,
        )


class ClassCountOut(BaseModel):
    """How much of one label class the trunk holds."""

    label_class: str
    annotations: int
    assets: int

    @classmethod
    def of(cls, count: ClassCount) -> Self:
        return cls(
            label_class=count.label_class,
            annotations=count.annotations,
            assets=count.assets,
        )


# A list of objects rather than ``dict[str, int]``, for ``ProgressCounts``' reason
# — an open object generates as ``Record<string, number>``, which tells a client
# nothing about what it will find. The fixed-field trick ``ProgressCounts`` uses
# is unavailable here because the classes come from a schema somebody authored,
# so the shape that stays honest is a row per class.
# Inherits ``AssetOut`` for ``BatchAssetOut``'s reason: the same asset seen from
# inside the trunk, so a field published there is published here.
class AssetClassCountOut(BaseModel):
    """How many labels of one class sit on a single asset."""

    label_class: str
    annotations: int


class DatasetAssetOut(AssetOut):
    """One member of the trunk, with its labels summarised and its provenance.

    `annotation_count` is every label on this asset and `label_classes` the
    distinct classes among them, sorted by name — what a tile shows before anyone
    asks for the labels themselves, which `GET
    /datasets/{dataset_id}/assets/{asset_id}/annotations` serves. `class_counts`
    is the same classes with how many labels each holds on this asset.

    `promoted_at` and `promoted_by_batch_id` come from the `promote` entry in the
    dataset's change log that brought the asset in — the latest, for an asset
    removed and promoted again — and are null when no entry names it.
    `release_tags` lists the releases whose manifest names the asset, oldest
    first; empty for an asset no release has captured.
    """

    annotation_count: int
    label_classes: list[str]
    class_counts: list[AssetClassCountOut]
    promoted_at: datetime | None
    promoted_by_batch_id: UUID | None
    release_tags: list[str]

    @classmethod
    def in_trunk(
        cls,
        asset: Asset,
        *,
        annotation_count: int,
        label_classes: Iterable[str],
        class_counts: Iterable[tuple[str, int]],
        promoted_at: datetime | None,
        promoted_by_batch_id: UUID | None,
        release_tags: Iterable[str],
    ) -> Self:
        return cls(
            **AssetOut.of(asset).model_dump(),
            annotation_count=annotation_count,
            label_classes=list(label_classes),
            class_counts=[
                AssetClassCountOut(label_class=name, annotations=count)
                for name, count in class_counts
            ],
            promoted_at=promoted_at,
            promoted_by_batch_id=promoted_by_batch_id,
            release_tags=list(release_tags),
        )


class DatasetAssetPage(Page[DatasetAssetOut]):
    """A page of trunk members."""


class DatasetStatsOut(BaseModel):
    """What the trunk currently holds, counted."""

    dataset_id: UUID
    asset_count: int
    annotated_asset_count: int
    annotation_count: int
    classes: list[ClassCountOut]

    @classmethod
    def of(cls, stats: DatasetStats) -> Self:
        return cls(
            dataset_id=stats.dataset_id,
            asset_count=stats.asset_count,
            annotated_asset_count=stats.annotated_asset_count,
            annotation_count=stats.annotation_count,
            classes=[ClassCountOut.of(count) for count in stats.per_class],
        )


# Declared here, beside its sibling, rather than up with the other project models
# — it is built out of ``ClassCountOut``, which the trunk's stats introduced, and
# a shared component belongs after the thing that defines it. Reading the two
# stats shapes next to each other is also the point: they differ in exactly two
# fields, and both of those differences are load-bearing.
class ProjectStatsOut(BaseModel):
    """What the project holds, counted — everything ingested, not only the trunk."""

    project_id: UUID
    asset_count: int
    annotated_asset_count: int
    annotation_count: int
    # The trunk's stats carry no equivalent, because which classes a schema
    # declares is a question about the project and not about a curated subset.
    class_count: int
    # Derived on the domain model and published rather than left to the client:
    # zero assets is 0.0 and not a division by zero, and that rule is worth
    # having in one place instead of in every caller.
    annotated_pct: float
    classes: list[ClassCountOut]
    # Nullable, and null does not mean "never". It means no asset in this
    # project records an arrival — which is every asset ingested before v0.1.0,
    # since the column cannot be backfilled. Clients render nothing rather than
    # a stand-in date.
    last_ingest_at: datetime | None = Field(
        default=None,
        description=(
            "Timestamp of the most recent asset ingest. Null when unknown "
            "(assets ingested before v0.1.0)."
        ),
    )

    @classmethod
    def of(cls, stats: ProjectStats) -> Self:
        return cls(
            project_id=stats.project_id,
            asset_count=stats.asset_count,
            annotated_asset_count=stats.annotated_asset_count,
            annotation_count=stats.annotation_count,
            class_count=stats.class_count,
            annotated_pct=stats.annotated_fraction * 100,
            classes=[ClassCountOut.of(count) for count in stats.per_class],
            last_ingest_at=stats.last_ingest_at,
        )


# ``operation`` is a plain ``str`` here for the same reason it is one on the
# domain model: a log outlives the build that wrote it, and an entry naming an
# operation this build has never heard of must still be readable. Typing it as an
# enum would make a client refuse a line it could simply have shown.
class DatasetChangeOut(BaseModel):
    """One entry in the trunk's append-only log."""

    id: UUID
    dataset_id: UUID
    operation: str
    subject_ids: list[UUID]
    actor: str | None
    occurred_at: datetime

    @classmethod
    def of(cls, change: DatasetChange) -> Self:
        return cls(
            id=change.id,
            dataset_id=change.dataset_id,
            operation=change.operation,
            subject_ids=list(change.subject_ids),
            actor=change.actor,
            occurred_at=change.occurred_at,
        )


class DatasetChangePage(Page[DatasetChangeOut]):
    """A page of change-log entries."""


# --- releases ----------------------------------------------------------------


# The one place a fractions-must-sum-to-one rule could reach a route body, so it
# carries a validator: ``SplitRecipe`` refuses with a
# pydantic ``ValidationError``, which from a request body is neither a
# ``VisionSetError`` nor a ``RequestValidationError`` and answers **500** to a
# plainly wrong payload. Converting during parsing makes it a 422 carrying the
# domain's own message. The bounds are not restated here; the domain keeps them.
class SplitRecipeBody(BaseModel):
    """Train/val/test fractions and the seed that makes the cut reproducible.

    `group_by: "group_label"` keeps an import's group label (a nuScenes scene) in
    one fold; `group_by: "sequence"`, which needs `block_size`, keeps each block of
    that many consecutive positions of a clip or imported sequence in one fold.
    Fractions then count groups or blocks. Omitted, the split is per asset.
    Identical bytes always share a fold.
    """

    model_config = ConfigDict(extra="forbid")

    train: float
    val: float
    test: float
    seed: int = 0
    group_by: SplitGrouping | None = None
    block_size: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        self.to_domain()
        return self

    def to_domain(self) -> SplitRecipe:
        return SplitRecipe(
            train=self.train,
            val=self.val,
            test=self.test,
            seed=self.seed,
            group_by=self.group_by,
            block_size=self.block_size,
        )


class ReleaseCreate(BaseModel):
    """What publishing a release needs."""

    model_config = ConfigDict(extra="forbid")

    tag: str
    split: SplitRecipeBody | None = None
    allow_unreviewed: bool = False
    #: Leave estimated depth maps out; the assets stay.
    exclude_estimated_depth: bool = False


# ``manifest_hash`` is published rather than hidden: it is how a client knows two
# releases froze identical content, and it is the ``ETag`` the manifest download
# answers with. The counts beside it are the release row's read cache, and
# ``GET /releases/{id}/verify`` is what cross-checks them against the document.
class ReleaseOut(BaseModel):
    """An immutable, exportable snapshot of a dataset."""

    id: UUID
    dataset_id: UUID
    tag: str
    manifest_hash: str
    schema_version: int
    asset_count: int
    annotation_count: int
    split: SplitRecipeBody | None
    unreviewed_asset_count: int = Field(
        description=(
            "How many member assets with unreviewed open-batch work this release was "
            "published over with `allow_unreviewed`; 0 when no consent was needed. The "
            "manifest's `unreviewed_consent.asset_ids` names them."
        )
    )
    excluded_estimated_depth_count: int = Field(
        description="Estimated depth maps `exclude_estimated_depth` left out; 0 if none."
    )
    created_at: datetime
    visionset_version: str

    @classmethod
    def of(cls, release: Release) -> Self:
        return cls(
            id=release.id,
            dataset_id=release.dataset_id,
            tag=release.tag,
            manifest_hash=release.manifest_hash,
            schema_version=release.schema_version,
            asset_count=release.asset_count,
            annotation_count=release.annotation_count,
            split=None
            if release.split is None
            else SplitRecipeBody(
                train=release.split.train,
                val=release.split.val,
                test=release.split.test,
                seed=release.split.seed,
                group_by=release.split.group_by,
                block_size=release.split.block_size,
            ),
            unreviewed_asset_count=release.unreviewed_asset_count,
            excluded_estimated_depth_count=release.excluded_estimated_depth_count,
            created_at=release.created_at,
            visionset_version=release.visionset_version,
        )


class ReleasePage(Page[ReleaseOut]):
    """A page of releases."""


# ``ok`` is a computed property on the domain model and is published as a plain
# field, because a client should not have to re-derive "is anything wrong" from
# four collections and get the conjunction subtly different from ours.
class ReleaseVerificationOut(BaseModel):
    """What re-hashing everything a release names turned up."""

    release_id: UUID
    manifest_hash: str
    manifest_intact: bool
    ok: bool
    checked: int
    missing: list[str]
    corrupt: list[str]
    cache_mismatches: list[str]

    @classmethod
    def of(cls, verification: ReleaseVerification) -> Self:
        return cls(
            release_id=verification.release_id,
            manifest_hash=verification.manifest_hash,
            manifest_intact=verification.manifest_intact,
            ok=verification.ok,
            checked=verification.checked,
            missing=list(verification.missing),
            corrupt=list(verification.corrupt),
            cache_mismatches=list(verification.cache_mismatches),
        )


# ``code`` is a plain string rather than an enum: the vocabulary is open, and a
# client must tolerate a code a later build raises. ``severity`` and ``scope`` are
# closed, and what the UI branches on.
class QualityIssueOut(BaseModel):
    """One finding of a quality report, and who enforces it."""

    code: str
    severity: QualitySeverity
    scope: QualityScope
    message: str
    remedy: str
    count: int
    # At most `limits.evidence_per_issue` stable ids, sorted; `evidence_total` is the true count.
    evidence: list[str]
    evidence_total: int
    truncated: bool
    # Whether a hard guard refuses on this today. False means only the report says so.
    enforced: bool
    guard: str | None
    # The flag that lets the guarded action proceed, when one does.
    consent: str | None

    @classmethod
    def of(cls, issue: QualityIssue) -> Self:
        return cls(
            code=issue.code,
            severity=issue.severity,
            scope=issue.scope,
            message=issue.message,
            remedy=issue.remedy,
            count=issue.count,
            evidence=list(issue.evidence),
            evidence_total=issue.evidence_total,
            truncated=issue.truncated,
            enforced=issue.enforced,
            guard=issue.guard,
            consent=issue.consent,
        )


class QualityCountsOut(BaseModel):
    """Issues per severity."""

    blocking: int
    warning: int
    info: int


class QualityLimitsOut(BaseModel):
    """What bounds the report."""

    evidence_per_issue: int


class QualityReportOut(BaseModel):
    """A versioned, deterministic quality report. It never mutates data and carries no time."""

    version: int
    scope: QualityScope
    subject_id: str
    format: str | None
    target: str | None
    assets: int
    issues: list[QualityIssueOut]
    counts: QualityCountsOut
    class_counts: list[ClassCountOut]
    truncated: bool
    limits: QualityLimitsOut

    @classmethod
    def of(cls, report: QualityReport) -> Self:
        return cls(
            version=report.version,
            scope=report.scope,
            subject_id=report.subject_id,
            format=report.format,
            target=report.target,
            assets=report.assets,
            issues=[QualityIssueOut.of(one) for one in report.issues],
            counts=QualityCountsOut(
                blocking=report.counts.blocking,
                warning=report.counts.warning,
                info=report.counts.info,
            ),
            class_counts=[ClassCountOut.of(one) for one in report.class_counts],
            truncated=report.truncated,
            limits=QualityLimitsOut(evidence_per_issue=report.limits.evidence_per_issue),
        )


# ``reason`` is filled only where ``supported`` is false, and is published rather
# than derived from the two fields beside it: which capability a format is missing
# is the format's own wording, and a client re-deriving "polygon is unsupported"
# from a geometry name would be spelling it a second time.
class ClassCompatibilityOut(BaseModel):
    """One class of a release, judged against one format's capabilities."""

    label_class: str
    geometry: GeometryType
    # Three-valued rather than a `supported: bool`, which answers "written
    # intact?" where `_compatibility` sets it and reads as "written at all?"
    # everywhere else — so a polygon in a YOLO export is reported absent and
    # written as a box. `dropped` is absent, `degraded` is present and reduced.
    status: ClassExportStatus
    annotations: int
    assets: int
    reason: str | None = None
    # Set on the rows a cropping resize split off: the labels it cut away or
    # cut down, which no format or target refused.
    cropped_by: ResizeStrategy | None = None
    # Set on the rows a lossy augmentation split off: variant copies of the
    # class's labels it cut away or cut down, never the release's own labels.
    augmented_by: AugmentOp | None = None

    @classmethod
    def of(cls, compatibility: ClassCompatibility) -> Self:
        return cls(
            label_class=compatibility.label_class,
            geometry=compatibility.geometry,
            status=compatibility.status,
            annotations=compatibility.annotations,
            assets=compatibility.assets,
            reason=compatibility.reason,
            cropped_by=compatibility.cropped_by,
            augmented_by=(
                None
                if compatibility.augmented_by is None
                else AugmentOp(compatibility.augmented_by)
            ),
        )


class ModalityCompatibilityOut(BaseModel):
    """The assets of one modality a format cannot write, counted whole."""

    modality: Literal["image", "point_cloud"]
    assets: int
    annotations: int
    reason: str

    @classmethod
    def of(cls, compatibility: ModalityCompatibility) -> Self:
        return cls(
            modality=compatibility.modality,
            assets=compatibility.assets,
            annotations=compatibility.annotations,
            reason=compatibility.reason,
        )


class ExcludedClassOut(BaseModel):
    name: str
    annotations: int
    assets: int


class ClassSelectionOut(BaseModel):
    include: list[str]
    exclude: list[str]
    exported_classes: list[str]
    excluded_classes: list[ExcludedClassOut]
    removed_annotations: int
    affected_assets: int
    removed_tracks: int

    @classmethod
    def of(cls, value: ClassSelectionAccounting) -> Self:
        return cls(
            include=list(value.include),
            exclude=list(value.exclude),
            exported_classes=list(value.exported_classes),
            excluded_classes=[
                ExcludedClassOut(name=one.name, annotations=one.annotations, assets=one.assets)
                for one in value.excluded_classes
            ],
            removed_annotations=value.removed_annotations,
            affected_assets=value.affected_assets,
            removed_tracks=value.removed_tracks,
        )


# Key-for-key the document the kernel writes into an export directory and the one
# ``visionset.wire`` gives the CLI and MCP: the report is user-facing on three
# surfaces, so there is one spelling of it and not three. ``format`` rather than
# ``format_name`` is the wire's word, matching the query parameter a caller just
# sent.
class ExportCompatibilityOut(BaseModel):
    """What one format would drop from one release, worked out before writing.

    `target` names the trainer the release was judged for, and is null when it
    was judged against the format alone.
    """

    release_id: UUID
    format: str
    target: str | None = None
    compatible: bool
    format_is_lossy: bool
    # What export_release needs allow_lossy for; `compatible` is only the release verdict.
    consent_required: bool
    # Set when the export would write none of the labels: refused whatever the consent.
    refusal: str | None = None
    # Dropped only; degraded annotations are counted separately below.
    excluded_annotations: int
    excluded_assets: int
    degraded_annotations: int
    degraded_assets: int
    classes: list[ClassCompatibilityOut]
    # Assets absent whole because the format cannot open their modality; their
    # labels are in `excluded_annotations` too, and in no row of `classes`.
    dropped_modalities: list[ModalityCompatibilityOut]
    # Assets a single-tag format or a class tree leaves out whole because they carry no tag.
    untagged_assets: int
    # What the written labels hold that the lossy format does not write: an open
    # vocabulary (attributes, confidence, provenance, tracks, ...).
    uncarried: list[str] = Field(default_factory=list)
    # What every export of the format writes in place of something no release
    # holds, such as kitti's placeholder calibration. Asks for no consent.
    format_notes: list[str] = Field(default_factory=list)
    # Absent, never null, from an export of every class; requested, so never a loss.
    class_selection: ClassSelectionOut | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @classmethod
    def of(cls, compatibility: ExportCompatibility) -> Self:
        return cls(
            release_id=compatibility.release_id,
            format=compatibility.format_name,
            target=compatibility.target,
            compatible=compatibility.compatible,
            format_is_lossy=compatibility.format_is_lossy,
            consent_required=compatibility.consent_required,
            refusal=compatibility.refusal,
            excluded_annotations=compatibility.excluded_annotations,
            excluded_assets=compatibility.excluded_assets,
            degraded_annotations=compatibility.degraded_annotations,
            degraded_assets=compatibility.degraded_assets,
            classes=[ClassCompatibilityOut.of(one) for one in compatibility.classes],
            dropped_modalities=[
                ModalityCompatibilityOut.of(one) for one in compatibility.dropped_modalities
            ],
            untagged_assets=compatibility.untagged_assets,
            uncarried=[one.value for one in compatibility.uncarried],
            format_notes=list(compatibility.format_notes),
            class_selection=None
            if compatibility.class_selection is None
            else ClassSelectionOut.of(compatibility.class_selection),
        )


class SplitAssignmentOut(BaseModel):
    """The folds a release's recipe produces over its frozen asset set."""

    train: list[UUID]
    val: list[UUID]
    test: list[UUID]

    @classmethod
    def of(cls, assignment: SplitAssignment) -> Self:
        return cls(
            train=list(assignment.train),
            val=list(assignment.val),
            test=list(assignment.test),
        )


class SplitFoldReportOut(BaseModel):
    """One fold of a cut: how much it holds, and what is labelled in it."""

    assets: int
    units: int
    # Distinct group labels in the fold; zero for a recipe that does not group.
    groups: int
    # Every class the release labels, zero included, so folds compare key for key.
    annotations: dict[str, int]
    requested: float
    actual: float

    @classmethod
    def of(cls, fold: SplitFoldReport) -> Self:
        return cls(
            assets=fold.assets,
            units=fold.units,
            groups=fold.groups,
            annotations=dict(fold.annotations),
            requested=fold.requested,
            actual=fold.actual,
        )


# ``code`` is a plain string rather than an enum: the vocabulary is open, and a
# client must tolerate a code a later build raises.
class SplitWarningOut(BaseModel):
    """Something about a cut worth a person's attention; it never refuses a publish."""

    code: str
    message: str

    @classmethod
    def of(cls, warning: SplitWarning) -> Self:
        return cls(code=warning.code, message=warning.message)


class SplitReportOut(BaseModel):
    """What a release's recipe cut, per fold, and what to watch for in it."""

    recipe: SplitRecipeBody
    assets: int
    train: SplitFoldReportOut
    val: SplitFoldReportOut
    test: SplitFoldReportOut
    merged_by_content: int
    bridged_labels: int
    unlabelled_assets: int
    warnings: list[SplitWarningOut]

    @classmethod
    def of(cls, report: SplitReport) -> Self:
        return cls(
            recipe=SplitRecipeBody(
                train=report.recipe.train,
                val=report.recipe.val,
                test=report.recipe.test,
                seed=report.recipe.seed,
                group_by=report.recipe.group_by,
                block_size=report.recipe.block_size,
            ),
            assets=report.assets,
            train=SplitFoldReportOut.of(report.train),
            val=SplitFoldReportOut.of(report.val),
            test=SplitFoldReportOut.of(report.test),
            merged_by_content=report.merged_by_content,
            bridged_labels=report.bridged_labels,
            unlabelled_assets=report.unlabelled_assets,
            warnings=[SplitWarningOut.of(one) for one in report.warnings],
        )


# --- formats -----------------------------------------------------------------


# Discoverable rather than documented, because what is installed is a property of
# this deployment: a distribution registering into the ``visionset.formats``
# entry-point group adds a row here and no line to any contract.
def _depth_writing(exporter: Exporter) -> str | None:
    writing = depth_writing_of(exporter)
    return None if writing is None else writing.value


class FormatOut(BaseModel):
    """An installed export format, and what it can express."""

    name: str
    # Whether the format drops information the kernel can represent — attributes,
    # confidence, provenance included. A property of the format, never of a
    # release.
    lossy: bool
    # The checkable half of `lossy`. Sorted, because a set has no order and a wire
    # shape must: two calls to one build have to agree.
    geometries: list[str] = []
    # Geometries this format writes in a reduced form — a polygon arriving as its
    # bounding box. Without it `geometries` reads as the whole answer, and for
    # `yolov5-yaml` that answer leaves out that a polygon is written at all.
    degraded_geometries: list[str] = []
    modalities: list[str] = []
    # The names of the targets this format writes for. `GET /export-targets`
    # carries each one in full.
    targets: list[str] = []
    # How the format writes an image's depth map, `exact` or `quantised`; null
    # when it writes none and an export reports the map as `depth` uncarried.
    depth: str | None = None

    @classmethod
    def of(cls, exporter: Exporter) -> Self:
        return cls(
            name=exporter.format_name,
            lossy=exporter.lossy,
            geometries=sorted(one.value for one in exporter.supported_geometries),
            degraded_geometries=sorted(one.value for one in exporter.degraded_geometries),
            modalities=sorted(supported_modalities_of(exporter)),
            targets=sorted(one.name for one in exporter.targets),
            depth=_depth_writing(exporter),
        )


class FormatPage(Page[FormatOut]):
    """A page of export formats."""


class FormatEvidenceOut(BaseModel):
    """One recorded test behind a format's verification status.

    `kind` is `fixture`, `schema`, `round_trip` or `independent_reader`. `test` is
    the pytest node that proves it. `gate` is where it runs: `python` (the default
    CI suite), `format-smoke` (CI with the optional format groups) or `opt-in`
    (only where a developer supplies data or tools; it does not count towards
    `validated`). `reader` and `external` describe an independent reader: a
    third-party library when `external` is true, a test-local parser written from
    the published format otherwise. `requires` names the optional dependency
    group the test needs.
    """

    kind: str
    test: str
    gate: str
    reader: str | None
    external: bool | None
    requires: str | None

    @classmethod
    def of(cls, value: Evidence) -> Self:
        return cls(
            kind=value.kind,
            test=value.test,
            gate=value.gate,
            reader=value.reader,
            external=value.external,
            requires=value.requires,
        )


class FormatMatrixRowOut(BaseModel):
    """One installed format plugin in one direction, and what is known about it.

    `direction` is `export` or `import`; `availability` is `both`, `export_only`
    or `import_only`. `depth` is how a depth map is written or read, `exact` or
    `quantised`, and null for none. For an exporter, the geometries, `lossy` and `targets` are
    the plugin's own declarations; an importer declares none, so its geometries
    are the verification descriptor's record and `lossy` is null — an import
    reports what it drops per run. `status` is `validated` (a test CI runs backs
    it), `implemented` (recorded, but no test CI runs) or `no_recorded_evidence`
    (a plugin the descriptor does not cover, such as a third-party one).
    """

    format: str
    direction: str
    availability: str
    aliases: list[str]
    task: str | None
    dialects: list[str]
    geometries: list[str]
    degraded_geometries: list[str]
    unsupported_geometries: list[str]
    modalities: list[str]
    targets: list[str]
    lossy: bool | None
    status: str
    evidence: list[FormatEvidenceOut]
    notes: str | None
    depth: str | None = None

    @classmethod
    def of(cls, value: MatrixRow) -> Self:
        return cls(
            format=value.format,
            direction=value.direction,
            availability=value.availability,
            aliases=list(value.aliases),
            task=value.task,
            dialects=list(value.dialects),
            geometries=list(value.geometries),
            degraded_geometries=list(value.degraded_geometries),
            unsupported_geometries=list(value.unsupported_geometries),
            modalities=list(value.modalities),
            targets=list(value.targets),
            lossy=value.lossy,
            status=value.status,
            evidence=[FormatEvidenceOut.of(one) for one in value.evidence],
            notes=value.notes,
            depth=value.depth,
        )


class FormatMatrixOut(BaseModel):
    """Every installed format plugin, once per direction, with its verification status."""

    descriptor_version: int
    items: list[FormatMatrixRowOut]
    total: int

    @classmethod
    def of(cls, value: FormatMatrix) -> Self:
        return cls(
            descriptor_version=value.descriptor_version,
            items=[FormatMatrixRowOut.of(row) for row in value.rows],
            total=len(value.rows),
        )


class GeometryOut(BaseModel):
    """One geometry an annotation can carry on this server."""

    name: GeometryType


class GeometryPage(Page[GeometryOut]):
    """A page of the geometries an annotation can carry."""


class PreprocessingHintsOut(BaseModel):
    """What a target's trainer expects of its input images. Hints, never requirements.

    `recommended_size` is `[width, height]`. `trainer_resizes` says the trainer
    resizes on its own, so resizing beforehand is an optimization rather than a
    need; `augmentation_common` says augmentation is the ordinary practice when
    training this target.
    """

    recommended_size: tuple[int, int] | None = None
    recommended_strategy: str | None = None
    trainer_resizes: bool
    augmentation_common: bool

    @classmethod
    def of(cls, hints: PreprocessingHints) -> Self:
        return cls(
            recommended_size=hints.recommended_size,
            recommended_strategy=(
                None if hints.recommended_strategy is None else hints.recommended_strategy.value
            ),
            trainer_resizes=hints.trainer_resizes,
            augmentation_common=hints.augmentation_common,
        )


# `family` is a plain string rather than an enum: it is a scalar a client
# groups by, and the open-vocabulary marker is reserved for values that travel
# only as list members. A new family therefore arrives as a new string, never
# as a refused response.
class ExportTargetOut(BaseModel):
    """One model a person can train on, and the installed format that writes for it.

    `name` is what `POST /releases/{release_id}/export?target=` takes; `format`
    is the format it resolves to, one of `GET /formats`. `tasks` is the trainer's
    own vocabulary and may name tasks no geometry here can feed; `geometries` is
    what an export addressed to this target carries; `depth` says it carries
    images' depth maps.
    """

    name: str
    label: str
    family: str
    format: str
    tasks: list[Task] = []
    geometries: list[str] = []
    hints: PreprocessingHintsOut
    depth: bool = False

    @classmethod
    def of(cls, target: ExportTarget, exporter: Exporter) -> Self:
        return cls(
            name=target.name,
            label=target.label,
            family=target.family.value,
            format=exporter.format_name,
            tasks=sorted(target.tasks),
            geometries=sorted(one.value for one in target.supported_geometries),
            hints=PreprocessingHintsOut.of(target.hints),
            depth=target.carries_depth,
        )


class ExportTargetPage(Page[ExportTargetOut]):
    """A page of export targets."""


# --- pre-processing recipes ---------------------------------------------------


class ResizeStepBody(BaseModel):
    """Bring every exported image to one size, by one strategy.

    `strategy` is `stretch`, `letterbox`, `fill` (cover the size, crop the
    overflow centred) or `center_crop` (a centred window at the source's own
    scale). `pad_value` is the grey a letterbox pads with, and the grey
    `center_crop` pads an axis the source is too small to fill; it means
    nothing to `stretch` or `fill`. Sizes are 32 to 8192 pixels a side.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["resize"] = "resize"
    strategy: ResizeStrategy
    width: int
    height: int
    pad_value: int = 114

    @classmethod
    def of(cls, step: ResizeStep) -> Self:
        return cls(
            strategy=step.strategy, width=step.width, height=step.height, pad_value=step.pad_value
        )

    def to_domain(self) -> ResizeStep:
        return ResizeStep(
            strategy=self.strategy, width=self.width, height=self.height, pad_value=self.pad_value
        )


class AugmentStepBody(BaseModel):
    """One augmentation applied when generating variants.

    `amount` bounds the brightness and contrast factors, drawn uniformly from
    `[1 - amount, 1 + amount]`, and means nothing to any other op.
    `version` names the registered version of `op` the step runs, and `params`
    the parameters that version declares beyond `amount`, as
    `GET /augmentation-operations` lists them. An unregistered version or an
    undeclared or out-of-range parameter is refused.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["augment"] = "augment"
    op: AugmentOp
    amount: float = 0.2
    version: StrictInt = 1
    params: dict[str, StrictBool | StrictInt | StrictFloat] = {}

    @classmethod
    def of(cls, step: AugmentStep) -> Self:
        return cls(op=step.op, amount=step.amount, version=step.version, params=dict(step.params))

    def to_domain(self) -> AugmentStep:
        return AugmentStep(
            op=self.op, amount=self.amount, version=self.version, params=dict(self.params)
        )


StepBody = Annotated[ResizeStepBody | AugmentStepBody, Field(discriminator="kind")]


def step_of(step: Step) -> ResizeStepBody | AugmentStepBody:
    if isinstance(step, ResizeStep):
        return ResizeStepBody.of(step)
    return AugmentStepBody.of(step)


class ClassBalanceBody(BaseModel):
    """How many variants each train image gets, planned toward each class's target.

    `uniform` raises every class toward the train fold's largest; `class_target`
    raises the classes `targets` names toward those label counts. The spec's
    `variants_per_asset` is then the most one image gets, and `max_variants`
    caps the whole export.
    """

    model_config = ConfigDict(extra="forbid")

    policy: BalancePolicy
    targets: dict[str, Annotated[StrictInt, Field(ge=1, le=100_000_000)]] = {}
    max_variants: Annotated[StrictInt, Field(ge=1, le=100_000_000)] | None = None

    @classmethod
    def of(cls, balance: ClassBalance) -> Self:
        return cls(
            policy=balance.policy,
            targets=dict(balance.targets),
            max_variants=balance.max_variants,
        )

    def to_domain(self) -> ClassBalance:
        return ClassBalance(
            policy=self.policy, targets=dict(self.targets), max_variants=self.max_variants
        )


class RecipeSpecBody(BaseModel):
    """What a recipe does to every exported image, and how many variants it makes.

    At most one `resize` step, and it comes first. `variants_per_asset` counts
    augmented outputs — 0 to 8 — and requires at least one `augment` step,
    which in turn requires at least one variant; each augmentation appears at
    most once. `target` records which export target's hints the recipe was
    written from and is informational: a recipe applies to any export.
    """

    model_config = ConfigDict(extra="forbid")

    target: str | None = None
    steps: list[StepBody] = []
    variants_per_asset: int = 0
    balance: ClassBalanceBody | None = None

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        self.to_domain()
        return self

    @classmethod
    def of(cls, spec: RecipeSpec) -> Self:
        return cls(
            target=spec.target,
            steps=[step_of(step) for step in spec.steps],
            variants_per_asset=spec.variants_per_asset,
            balance=None if spec.balance is None else ClassBalanceBody.of(spec.balance),
        )

    def to_domain(self) -> RecipeSpec:
        return RecipeSpec(
            target=self.target,
            steps=tuple(step.to_domain() for step in self.steps),
            variants_per_asset=self.variants_per_asset,
            balance=None if self.balance is None else self.balance.to_domain(),
        )


class StepCompatibilityOut(BaseModel):
    """One step's verdict over one kind of label the export carries, or over the step itself.

    `label_class` and `geometry` are null on an entry about the step as a
    whole: no driver, no split, an unregistered version, or assets of a
    modality the step cannot read. `reasons` is empty exactly when `verdict` is
    `supported`. `annotations` counts the labels the step meets: every one for
    a resize, the train fold's for an augmentation.
    """

    step: str
    version: int | None
    label_class: str | None
    geometry: GeometryType | None
    modality: Literal["image", "point_cloud"] | None
    verdict: Verdict
    reasons: list[ReasonCode]
    message: str
    annotations: int

    @classmethod
    def of(cls, entry: StepCompatibility) -> Self:
        return cls(
            step=entry.step,
            version=entry.version,
            label_class=entry.label_class,
            geometry=entry.geometry,
            modality=entry.modality,
            verdict=entry.verdict,
            reasons=list(entry.reasons),
            message=entry.message,
            annotations=entry.annotations,
        )


class RecipeCountsOut(BaseModel):
    """The files an export of the recipe writes, and the labels a cropping resize costs.

    `train_images`, `val_images` and `test_images` count each fold's files, a
    train image's variants included, and are null for a release published
    without a split. `augment_dropped_labels` and `augment_clipped_labels`
    count the variant copies an augmentation cuts away, or cuts down or hazes.
    `estimated_bytes` is an estimate, not a count: the recorded sizes of the
    source blobs summed over the files written, null when one is missing.
    """

    source_files: int
    augmented_files: int
    train_images: int | None
    val_images: int | None
    test_images: int | None
    dropped_labels: int
    clipped_labels: int
    augment_dropped_labels: int
    augment_clipped_labels: int
    estimated_bytes: int | None

    @classmethod
    def of(cls, counts: RecipeCounts) -> Self:
        return cls(
            source_files=counts.source_files,
            augmented_files=counts.augmented_files,
            train_images=counts.train_images,
            val_images=counts.val_images,
            test_images=counts.test_images,
            dropped_labels=counts.dropped_labels,
            clipped_labels=counts.clipped_labels,
            augment_dropped_labels=counts.augment_dropped_labels,
            augment_clipped_labels=counts.augment_clipped_labels,
            estimated_bytes=counts.estimated_bytes,
        )


class RecipeRefusalOut(BaseModel):
    """The refusal an export of the recipe would answer with: its error code and message."""

    code: str
    message: str


class BalancedClassOut(BaseModel):
    """One class's training labels before and after a balance, and its target if it has one."""

    label_class: str
    before: int
    after: int
    target: int | None


class BalanceReportOut(BaseModel):
    """What a balance plans over the train fold: variants, images given one, and every class.

    `after` adds the copies the planned variants carry, before any loss a lossy
    step causes, so a class sharing images with a rare one rises with it. A
    class with no train label stays at 0 whatever its target.
    """

    policy: BalancePolicy
    variants: int
    images: int
    classes: list[BalancedClassOut]


class RecipeDepthOut(BaseModel):
    """What an export of the recipe does to the depth maps it is handed.

    `maps` counts the assets handed with one; `written` says the format writes
    depth maps at all. `resampled_by` names the steps that move a map with its
    picture, nearest-neighbour, and `dropped_by` the steps that leave it out of
    every variant; the base images keep theirs.
    """

    maps: int
    written: bool
    resampled_by: list[str]
    dropped_by: list[str]


class RecipeAssessmentOut(BaseModel):
    """What a recipe would do to one release, for one target or format.

    Exactly one of `counts` and `refusal` is set. `resolution` lists every
    verdict either way, so a refused recipe still says which steps and labels
    are at fault. `depth` is null when the export is handed no depth map.
    """

    release_id: UUID
    format: str
    target: str | None
    resolution: list[StepCompatibilityOut]
    counts: RecipeCountsOut | None
    refusal: RecipeRefusalOut | None
    balance: BalanceReportOut | None
    depth: RecipeDepthOut | None

    @classmethod
    def of(cls, assessment: RecipeAssessment) -> Self:
        return cls(
            release_id=assessment.release_id,
            format=assessment.format_name,
            target=assessment.target,
            resolution=[StepCompatibilityOut.of(one) for one in assessment.resolution.entries],
            counts=None if assessment.counts is None else RecipeCountsOut.of(assessment.counts),
            refusal=None
            if assessment.refusal is None
            else RecipeRefusalOut(code=assessment.refusal.code, message=assessment.refusal.message),
            balance=None
            if assessment.balance is None
            else BalanceReportOut.model_validate(assessment.balance.model_dump()),
            depth=None
            if assessment.depth is None
            else RecipeDepthOut.model_validate(assessment.depth.model_dump()),
        )


class AugmentParameterOut(BaseModel):
    """One parameter an augmentation declares, with its type, default and range.

    `minimum` and `maximum` bound a number inclusively unless
    `exclusive_minimum` opens the lower bound; null is unbounded. `inert` marks a
    parameter the step carries and validates but the operation never reads.
    `amount` is the step's own field; every other parameter goes in `params`.
    """

    name: str
    kind: ParameterKind
    default: StrictBool | StrictInt | StrictFloat
    minimum: StrictInt | StrictFloat | None
    maximum: StrictInt | StrictFloat | None
    exclusive_minimum: bool
    inert: bool
    description: str

    @classmethod
    def of(cls, parameter: AugmentParameter) -> Self:
        return cls(
            name=parameter.name,
            kind=parameter.kind,
            default=parameter.default,
            minimum=parameter.minimum,
            maximum=parameter.maximum,
            exclusive_minimum=parameter.exclusive_minimum,
            inert=parameter.inert,
            description=parameter.description,
        )


class AugmentOperationOut(BaseModel):
    """One registered version of one augmentation, as the registry declares it.

    `op` and `version` are what an `augment` step names. `geometries`, `tasks`
    and `modalities` are what it can serve; anything not listed is refused.
    `drivers` names the built-in drivers that apply it, and `preview` whether a
    preview's `showcase` can show it at its declared strength. `reads_labels`
    says it chooses its draw from the image's labels too, `reads_donors` from
    other train images. `depth` is what it does to an image's depth map:
    `unchanged`, `resampled` nearest-neighbour with the picture, or `dropped`
    from its variants.
    """

    op: AugmentOp
    version: int
    family: AugmentFamily
    parameters: list[AugmentParameterOut]
    modalities: list[Literal["image", "point_cloud"]]
    geometries: list[GeometryType]
    tasks: list[Task]
    semantics: SemanticEffect
    loss: LossPolicy
    depth: DepthRule
    drivers: list[str]
    preview: bool
    reads_labels: bool
    reads_donors: bool

    @classmethod
    def of(cls, operation: AugmentOperation) -> Self:
        return cls(
            op=operation.op,
            version=operation.version,
            family=operation.family,
            parameters=[AugmentParameterOut.of(one) for one in operation.parameters],
            modalities=list(operation.modalities),
            geometries=list(operation.geometries),
            tasks=list(operation.tasks),
            semantics=operation.semantics,
            loss=operation.loss,
            depth=operation.depth,
            drivers=list(operation.drivers),
            preview=operation.preview,
            reads_labels=operation.reads_labels,
            reads_donors=operation.reads_donors,
        )


class AugmentOperationPage(Page[AugmentOperationOut]):
    """Every registered augmentation operation, by op and then version."""


class RecipePresetOut(BaseModel):
    """A ready-made recipe to start a draft from: its spec and what it serves.

    `spec` is an ordinary recipe; creating a recipe from it copies the spec.
    `tasks` are the trainer tasks it suits, empty for a preset aimed at a label
    kind no task trains, and `kinds` the label kinds every step supports.
    """

    name: str
    title: str
    description: str
    tasks: list[Task]
    kinds: list[LabelKind]
    spec: RecipeSpecBody

    @classmethod
    def of(cls, preset: RecipePreset) -> Self:
        return cls(
            name=preset.name,
            title=preset.title,
            description=preset.description,
            tasks=list(preset.tasks),
            kinds=list(preset.kinds),
            spec=RecipeSpecBody.of(preset.spec),
        )


class RecipePresetPage(Page[RecipePresetOut]):
    """Every recipe preset, in the order a picker lists them."""


class PreprocessingRecipeCreate(BaseModel):
    """A new recipe: its name and what it does.

    `name` is a slug — lowercase letters, digits, dots, hyphens and
    underscores, starting with a letter or digit, at most 64 characters —
    unique within the project.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    spec: RecipeSpecBody


class PreprocessingRecipeUpdate(BaseModel):
    """The whole recipe, replaced. `name` renames it when it differs from the path."""

    model_config = ConfigDict(extra="forbid")

    name: str
    spec: RecipeSpecBody


class RecipeUsageOut(BaseModel):
    """Which succeeded exports ran a recipe: how many, and the newest one.

    Matched by the name the export's recipe snapshot carries, so a renamed
    recipe leaves its earlier exports behind and a new recipe under a deleted
    one's name inherits them. Only exports queued through
    `POST /releases/{release_id}/export` are counted. `target` is null for an
    export that named a format rather than a target.
    """

    export_count: int
    release_id: UUID
    release_tag: str
    target: str | None
    format: str

    @classmethod
    def of(cls, usage: RecipeUsage) -> Self:
        return cls(
            export_count=usage.export_count,
            release_id=usage.release_id,
            release_tag=usage.release_tag,
            target=usage.target,
            format=usage.format,
        )


class PreprocessingRecipeOut(BaseModel):
    """A named pre-processing recipe of a project.

    A recipe binds at export time — `POST /releases/{release_id}/export?recipe=`
    takes `name` — and the export keeps the spec by value, so editing or
    deleting a recipe never alters a past export. There is no state and no
    `allowed_actions`: every operation is always offered. `used_by` is null
    when no succeeded export ran a recipe of this name.
    """

    id: UUID
    project_id: UUID
    name: str
    spec: RecipeSpecBody
    created_at: datetime
    updated_at: datetime
    used_by: RecipeUsageOut | None

    @classmethod
    def of(cls, recipe: PreprocessingRecipe, *, used_by: RecipeUsage | None) -> Self:
        return cls(
            id=recipe.id,
            project_id=recipe.project_id,
            name=recipe.name,
            spec=RecipeSpecBody.of(recipe.spec),
            created_at=recipe.created_at,
            updated_at=recipe.updated_at,
            used_by=None if used_by is None else RecipeUsageOut.of(used_by),
        )


class PreprocessingRecipePage(Page[PreprocessingRecipeOut]):
    """A page of pre-processing recipes."""


class PreprocessingPreviewBody(BaseModel):
    """One asset to render through a spec, and which variant of it.

    `variant` 0 is the base image; `1` to `spec.variants_per_asset` are the
    augmented outputs. A variant the spec does not make is refused.

    When `showcase` is true the variant's draws are fixed — hflip and vflip
    mirror, rot90 makes one quarter turn, rotate turns `max_degrees`
    counter-clockwise, brightness and contrast use the full `amount` — so the
    image shows the step at its declared strength rather than one seeded
    draw; exports never use it.
    """

    model_config = ConfigDict(extra="forbid")

    spec: RecipeSpecBody
    asset_id: UUID
    variant: int = 0
    showcase: bool = False
    target: str | None = None

    @model_validator(mode="after")
    def _the_variant_exists(self) -> Self:
        if self.variant < 0 or self.variant > self.spec.variants_per_asset:
            raise ValueError(
                f"variant {self.variant} is not one this spec makes; it makes 0 to "
                f"{self.spec.variants_per_asset}"
            )
        return self


class PreviewAnnotationOut(BaseModel):
    """One label as the export would write it, placed on the transformed image.

    `id` is the source annotation's id for the base image and `"{id}-aug{k}"`
    for variant `k`, so a rendered label traces to the label it came from.
    """

    id: str
    label_class: str
    schema_version: int
    geometry: GeometryBody
    attributes: dict[str, bool | float | str]
    provenance: Literal["human", "model", "import"]
    model_ref: str | None
    confidence: float | None

    @classmethod
    def of(cls, annotation: TransformedAnnotation) -> Self:
        return cls(
            id=annotation.id,
            label_class=annotation.label_class,
            schema_version=annotation.schema_version,
            geometry=geometry_of(annotation.geometry),
            attributes=dict(annotation.attributes),
            provenance=annotation.provenance,
            model_ref=annotation.model_ref,
            confidence=annotation.confidence,
        )


class SampledDrawOut(BaseModel):
    """What one augmentation step drew for the shown variant.

    `values` are the draw's sampled values, a nested one named by its path —
    a crop's `window.x`, the second dropout hole's `holes.2.width`. They are
    the values an export report's plan records for the same variant.
    """

    op: str
    version: int
    values: dict[str, bool | int | float | str]

    @classmethod
    def of(cls, draw: StepDraw) -> Self:
        return cls(op=draw.op.value, version=draw.version, values=draw_values(draw))


class PreviewLossOut(BaseModel):
    """A label a step cut away (`dropped`), or cut down, hid or hazed and kept, on the shown image.

    `step` is `resize` for a cropping resize, which every image of the asset
    loses alike, or the augmentation's `op`, which affected the shown variant
    alone; `fog` keeps an image-level tag whole under a haze.
    """

    annotation_id: UUID
    label_class: str
    step: str
    dropped: bool

    @classmethod
    def of(cls, loss: PreviewLoss) -> Self:
        return cls(
            annotation_id=loss.annotation_id,
            label_class=loss.label_class,
            step=loss.step,
            dropped=loss.dropped,
        )


class PreprocessingPreviewOut(BaseModel):
    """One asset through a recipe, rendered for a screen.

    `image_base64` is the transformed image, encoded as `media_type`, capped to
    512 pixels on its longer side with `annotations` scaled to match. `width`
    and `height` are the rendered size and `export_width` and `export_height`
    the size the export writes; `downsampled` says the cap shrank it, so the
    bytes are not the export's. The sizes are null only when the asset never
    recorded a size and no resize step decided one. `original_width` and
    `original_height` are the size the asset recorded, null when it recorded
    none. `frame_index` and `source_name` say where the sample came from — the
    frame of a clip, and the name of the source it was ingested from — and are
    null for a still image or an asset with no recorded source.

    `content_hash`, `recipe_hash` and `variant` are the key an export report
    records the variant's plan under, and `draws` is that plan: one entry per
    augmentation step, empty for the base image. With `showcase` true the draws
    are each step at its declared strength, which no export writes. `losses`
    names every label the steps cut away or down on this image.
    """

    asset_id: UUID
    variant: int
    width: int | None
    height: int | None
    original_width: int | None
    original_height: int | None
    frame_index: int | None
    source_name: str | None
    annotations: list[PreviewAnnotationOut]
    image_base64: str
    media_type: str
    content_hash: str
    recipe_hash: str
    showcase: bool
    draws: list[SampledDrawOut]
    export_width: int | None
    export_height: int | None
    downsampled: bool
    losses: list[PreviewLossOut]

    @classmethod
    def of(cls, preview: PreprocessingPreview) -> Self:
        return cls(
            asset_id=preview.asset_id,
            variant=preview.variant,
            width=preview.width,
            height=preview.height,
            original_width=preview.original_width,
            original_height=preview.original_height,
            frame_index=preview.frame_index,
            source_name=preview.source_name,
            annotations=[PreviewAnnotationOut.of(one) for one in preview.annotations],
            image_base64=base64.b64encode(preview.image).decode("ascii"),
            media_type=preview.media_type,
            content_hash=preview.content_hash,
            recipe_hash=preview.recipe_hash,
            showcase=preview.showcase,
            draws=[]
            if preview.plan is None
            else [SampledDrawOut.of(one) for one in preview.plan.draws],
            export_width=preview.export_width,
            export_height=preview.export_height,
            downsampled=preview.downsampled,
            losses=[PreviewLossOut.of(one) for one in preview.losses],
        )


# --- the workspace's front page --------------------------------------------
#
# One composed response rather than a resource, and the whole group is read-only.
# Nothing here carries ``allowed_actions``: an action belongs to the resource it
# acts on, and every row below is a *pointer* at one whose own shape already
# declares what may be done to it. Publishing a second copy of those declarations
# here would be the hand-mirrored table the capabilities contract exists to
# forbid, one layer up.
#
# The two feed shapes are flat rows carrying a ``kind`` rather than discriminated
# unions. They differ in which optional fields they fill, not in shape, and the
# union machinery — a component per variant, a generated runtime check per
# variant, a fixture per variant — would buy nothing a reader or a client can
# observe. ``GeometryOut`` is a union because its variants carry genuinely
# different data; these do not.
class WorkspaceTotalsOut(BaseModel):
    """Four counts over the whole workspace."""

    projects: int
    assets: int
    annotations: int
    releases: int

    @classmethod
    def of(cls, totals: WorkspaceTotals) -> Self:
        return cls(
            projects=totals.projects,
            assets=totals.assets,
            annotations=totals.annotations,
            releases=totals.releases,
        )


class ResumeTargetOut(BaseModel):
    """The batch to carry on with, what for, and where inside it to land.

    `thumbnail_asset_id` names the frame that stands for the batch on the card
    and `thumbnail_hash` is that asset's cached preview. Both are null for a
    batch with no assets; the id set with a null hash means the asset has no
    cached preview, so there is nothing to fetch.
    """

    # What the batch is being offered for. Resolved by the kernel because the
    # order between the three is a decision rather than a fact the rest of this
    # response restates, and a decision spelled twice is one that drifts.
    kind: ResumeKind
    project_id: UUID
    project_name: str
    batch_id: UUID
    batch_name: str
    job_id: UUID
    # The frame to land on, whose meaning comes off `kind`: unlabeled under
    # `annotate`, awaiting review under `review`, and NULL under `open` — where
    # the batch is still the one to open, so a client sends somebody to its
    # gallery and says so on the control rather than offering a link to no frame.
    next_asset_id: UUID | None
    annotated: int
    total: int
    # Always populated, not only under `review`: a batch can hold frames for
    # review and unlabeled frames at once.
    review_pending: int
    thumbnail_asset_id: UUID | None
    thumbnail_hash: str | None

    @classmethod
    def of(cls, resume: ResumeTarget) -> Self:
        return cls(
            kind=resume.kind,
            project_id=resume.project_id,
            project_name=resume.project_name,
            batch_id=resume.batch_id,
            batch_name=resume.batch_name,
            job_id=resume.job_id,
            next_asset_id=resume.next_asset_id,
            annotated=resume.annotated,
            total=resume.total,
            review_pending=resume.review_pending,
            thumbnail_asset_id=resume.thumbnail_asset_id,
            thumbnail_hash=resume.thumbnail_hash,
        )


class AttentionItemOut(BaseModel):
    """One thing in the workspace that is waiting on somebody."""

    kind: AttentionKind
    subject_id: UUID
    # NULL on a background-job row, which names an ingest job or a release in its
    # payload and never a project. Such a row is rendered without a link.
    project_id: UUID | None
    project_name: str | None
    label: str
    count: int | None
    processed: int | None
    total: int | None
    detail: str | None

    @classmethod
    def of(cls, item: AttentionItem) -> Self:
        return cls(
            kind=item.kind,
            subject_id=item.subject_id,
            project_id=item.project_id,
            project_name=item.project_name,
            label=item.label,
            count=item.count,
            processed=item.processed,
            total=item.total,
            detail=item.detail,
        )


class ProjectSummaryOut(BaseModel):
    """One project, as a shortcut rather than as the project list."""

    project_id: UUID
    name: str
    asset_count: int
    # A share in 0..1, and zero over an empty project rather than absent — the
    # rule ``DESIGN.md`` states for a percentage over a zero denominator.
    annotated_fraction: float

    @classmethod
    def of(cls, summary: ProjectSummary) -> Self:
        return cls(
            project_id=summary.project_id,
            name=summary.name,
            asset_count=summary.asset_count,
            annotated_fraction=summary.annotated_fraction,
        )


class ActivityEntryOut(BaseModel):
    """One thing that happened, derived from a timestamp that already existed."""

    kind: ActivityKind
    occurred_at: datetime
    project_id: UUID
    project_name: str
    subject_id: UUID
    label: str | None
    count: int | None

    @classmethod
    def of(cls, entry: ActivityEntry) -> Self:
        return cls(
            kind=entry.kind,
            occurred_at=entry.occurred_at,
            project_id=entry.project_id,
            project_name=entry.project_name,
            subject_id=entry.subject_id,
            label=entry.label,
            count=entry.count,
        )


class HomeOut(BaseModel):
    """Everything the workspace's front page asks for, in one answer."""

    totals: WorkspaceTotalsOut
    resume: ResumeTargetOut | None
    attention: list[AttentionItemOut]
    projects: list[ProjectSummaryOut]
    activity: list[ActivityEntryOut]

    @classmethod
    def of(cls, summary: WorkspaceSummary) -> Self:
        return cls(
            totals=WorkspaceTotalsOut.of(summary.totals),
            resume=None if summary.resume is None else ResumeTargetOut.of(summary.resume),
            attention=[AttentionItemOut.of(item) for item in summary.attention],
            projects=[ProjectSummaryOut.of(row) for row in summary.projects],
            activity=[ActivityEntryOut.of(entry) for entry in summary.activity],
        )
