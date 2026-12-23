# usage: from visionset.inference import provider_for, fetch_weights, suggest
"""The composition root for inference: a connection in, a ``ModelProvider`` out.

**A sibling of ``visionset.formats``, ``visionset.wire`` and ``visionset.jobs``,
and it is here for the same reason each of those is.** Running a model means
torch and transformers, and ``visionset.kernel`` may import neither — the port
describes the protocol and the kernel must stay implementable on a machine that
could not run anything. So the code that turns a configuration row into a running
model cannot live in the kernel, and it must not live in a delivery package
either: the CLI, the API and a background worker all need it, and shared logic
moves *down*, never sideways. One package above the kernel and beside the other
three is the only place left, and the import-linter contracts say so out loud.

**Importing this package imports nothing heavy.** Every reference to torch,
transformers, accelerate and huggingface_hub is inside a function, and
torchvision — which nothing here names, and ``transformers`` imports for us — is
held to the same line. See ``_extra`` for why that is load-bearing rather than
tidy: a base install starts a server, runs a worker and imports this module
without the optional runtime present, and
``tests/architecture/test_optional_runtime.py`` proves it in a fresh interpreter.

**Drivers are discovered, and resolution still happens in two steps.**
``registry`` scans the ``visionset.providers`` entry-point group for ``Provider``
descriptors, so a third-party driver is found without this build knowing it
exists. An adapter is still instantiated from a user-created connection, which
remains the registry of what may be run: installing a driver fetches nothing and
loads nothing — it becomes reachable, and no model becomes present. ``providers``
does the resolving: the connection's kind says *where*, and the model's own config
says *which family*, because a local connection may hold a detector that answers
words or a segmenter that answers places and those are not interchangeable.

**One environment variable is set as this module is read**, and it is the only
side effect importing this package has. ``PYTORCH_ENABLE_MPS_FALLBACK`` is what
lets an operator Metal has not implemented run on the CPU instead of raising, and
the array library reads it while it initialises rather than when such an operator
is reached — so by the time a connection has been resolved to a device it is
already too late to set. This module is the earliest place that is certain to be
read before torch is imported anywhere in the package, which is what makes it the
right place despite the setting having nothing to do with composition. It costs
one dictionary write on every machine, does nothing at all on a machine with no
Metal, and ``setdefault`` leaves an operator who set it to ``0`` alone.

**What each surface reaches for.** ``fetch_weights`` is the download,
``check_integrity`` is the full re-read that tells damage from completeness,
``suggest`` is one click's worth of interactive segmentation, and ``provider_for``
is the raw resolution underneath both. A surface serving clicks wants ``suggest``
and the pool behind it; anything building a provider per call pays a model load
per request, which is the latency failure the caching exists to prevent.
"""

from __future__ import annotations

from visionset.inference._device import MPS_FALLBACK_VARIABLE, enable_mps_fallback
from visionset.inference._extra import EXTRA, INSTALL_COMMAND, MODULES, require
from visionset.inference.cache import (
    DEFAULT_EMBEDDING_CAPACITY,
    DEFAULT_PROVIDER_CAPACITY,
    BoundedCache,
)
from visionset.inference.depth import depth_admission_of, estimate_depth, offers_for
from visionset.inference.detections import (
    MAXIMUM_CANDIDATES,
    Detection,
    DetectionCandidate,
    DetectionDiscards,
    detect,
)
from visionset.inference.dfine_provider import DFineDetector, DFineProvider
from visionset.inference.digests import Digest, PublishedDigest
from visionset.inference.families import (
    WORDS,
    capabilities_of,
    family_of,
    legacy_capability,
    offers_of,
    produces_of,
)
from visionset.inference.http_provider import HTTP_PROVIDER_ID, HttpProvider, ask_endpoint
from visionset.inference.hub_cache import hub_cache_dir
from visionset.inference.integrity import (
    READ_CHUNK,
    IntegrityOutcome,
    IntegrityReport,
    Verification,
    check_integrity,
    digest_of,
    published_digests,
    repair_snapshot,
    verify_snapshot,
)
from visionset.inference.masks import (
    MINIMUM_FRAGMENT_SHARE,
    MINIMUM_TOLERANCE,
    Piece,
    Shaped,
    components,
    contour,
    filled,
    polygon_at,
    shapes_from,
    simplified,
)
from visionset.inference.nms import DEFAULT_IOU_THRESHOLD, suppressed
from visionset.inference.owl_provider import OwlDetector, OwlProvider
from visionset.inference.pipeline import propose_pipeline
from visionset.inference.pipeline_proposals import propose_with_pipeline, require_one_composition
from visionset.inference.pipeline_specs import ValidatedPipeline, validate_pipeline
from visionset.inference.pose_pipeline import propose_pose_pipeline, require_one_second_stage
from visionset.inference.prelabel import (
    DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE,
    DEFAULT_MINIMUM_CONFIDENCE,
    OutputSelection,
    PreLabelClassGeometry,
    PreLabelExcludedClass,
    PreLabelExclusionReason,
    PreLabelOutcome,
    PreLabelParameters,
    PreLabelPlan,
    PreLabelTarget,
    PreparedConnection,
    ResolvedOffers,
    detectable_classes,
    effective_produces,
    execute_pre_label,
    geometry_selection,
    minimum_confidence_for,
    named_prompt,
    named_task,
    no_detectable_class_message,
    open_jobs_of,
    outcome_of,
    outcome_result,
    plan_for,
    planned,
    pre_label,
    prepare_connection,
    prompt_plan,
    require_detectable_schema,
    resolve_offers,
    resolved_for,
    select_pre_labelable,
    served_for,
    shapes_prose,
    target_for,
    unsupported_prompt_message,
)
from visionset.inference.prelabel_run import (
    INLINE_WORKER,
    PreLabeledJob,
    PreLabelEnqueued,
    PreLabelError,
    PreLabelFanOutReport,
    PreLabelJobReport,
    PreLabelJobStatus,
    PreLabelLaunch,
    RecordedRunObserver,
    enqueue_or_join,
    enqueue_or_join_launch,
    pre_label_recorded,
    pre_label_selection,
    prepare_batch_launch,
    prepare_job_launch,
    prepare_project_launch,
    prepare_selection_launch,
    run_launch,
)
from visionset.inference.propagation import (
    SequenceLabeling,
    propose_propagation,
    refresh_propagation,
)
from visionset.inference.proposals import ProposalSet, propose, require_phrases_alone
from visionset.inference.providers import (
    ProviderPool,
    not_set_up_message,
    provider_for,
    resident,
    resolve,
)
from visionset.inference.readiness import ready_connection
from visionset.inference.recognition import recognition_admission_of, without_unadmitted_recognition
from visionset.inference.registry import (
    GROUP,
    Discovery,
    Skipped,
    capabilities,
    families_served,
    installed,
    registered,
    reset,
    serving,
)
from visionset.inference.rfdetr_provider import RfDetrDetector, RfDetrProvider, RfDetrSegmenter
from visionset.inference.rtmpose_provider import RtmPoseEstimator, RtmPoseProvider
from visionset.inference.sam_provider import LocalSamProvider, SamProvider
from visionset.inference.sequence import propagate_sequence, require_sequence_segmenter
from visionset.inference.sequence_run import (
    keyframe_propose_request,
    keyframe_refresh_request,
    record_refresh_run,
    record_sequence_run,
)
from visionset.inference.siglip_embedder import (
    SiglipEmbedder,
    embedding_session,
    workspace_embedder,
)
from visionset.inference.siglip_provider import SiglipClassifier, SiglipProvider
from visionset.inference.siglip_text_encoder import (
    SiglipTextEncoder,
    run_similarity_search,
    text_session,
)
from visionset.inference.stub_provider import (
    STUB_FAMILY,
    STUB_MODEL_ID,
    STUB_MULTI_FAMILY,
    STUB_MULTI_REVISION,
    STUB_SEQUENCE_REVISION,
    STUB_TEXT_FAMILY,
    STUB_TEXT_REVISION,
    STUB_VISUAL_FAMILY,
    STUB_VISUAL_REVISION,
    StubProvider,
    StubSegmenter,
)
from visionset.inference.suggestions import Suggestion, suggest
from visionset.inference.tipsv2_provider import Tipsv2DepthEstimator, Tipsv2DepthProvider
from visionset.inference.tracking import TrackingPlan, plan_tracks, propose_tracks
from visionset.inference.tracking_run import record_tracking_run, track_proposals_result
from visionset.inference.transformers_provider import (
    GroundingDinoProvider,
    LocalTransformersProvider,
)
from visionset.inference.upernet_provider import UperNetProvider, UperNetSegmenter
from visionset.inference.visual_proposals import VisualProposalSet, propose_from_examples
from visionset.inference.weights import (
    DEFAULT_SIZE_CAPACITY,
    CachedSnapshotSetUp,
    ConnectionReading,
    DownloadSizes,
    HuggingFaceWeights,
    curated_cache_of,
    download,
    download_size,
    fetch_weights,
    known_sizes,
    measure,
    read_connection,
    read_connections,
    weights_cache_of,
    with_families,
)

enable_mps_fallback()

__all__ = [
    "ConnectionReading",
    "GROUP",
    "DFineDetector",
    "DFineProvider",
    "Discovery",
    "Skipped",
    "GroundingDinoProvider",
    "HTTP_PROVIDER_ID",
    "HttpProvider",
    "HuggingFaceWeights",
    "RfDetrDetector",
    "OwlDetector",
    "OwlProvider",
    "RfDetrProvider",
    "RtmPoseEstimator",
    "RtmPoseProvider",
    "RfDetrSegmenter",
    "SamProvider",
    "SiglipClassifier",
    "SiglipEmbedder",
    "SiglipProvider",
    "SiglipTextEncoder",
    "StubProvider",
    "Tipsv2DepthEstimator",
    "Tipsv2DepthProvider",
    "UperNetProvider",
    "UperNetSegmenter",
    "capabilities",
    "embedding_session",
    "families_served",
    "installed",
    "registered",
    "reset",
    "run_similarity_search",
    "serving",
    "text_session",
    "MPS_FALLBACK_VARIABLE",
    "enable_mps_fallback",
    "DEFAULT_EMBEDDING_CAPACITY",
    "DEFAULT_IOU_THRESHOLD",
    "DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE",
    "DEFAULT_MINIMUM_CONFIDENCE",
    "DEFAULT_PROVIDER_CAPACITY",
    "DEFAULT_SIZE_CAPACITY",
    "EXTRA",
    "INSTALL_COMMAND",
    "MODULES",
    "BoundedCache",
    "DownloadSizes",
    "LocalSamProvider",
    "LocalTransformersProvider",
    "PreLabelExcludedClass",
    "PreLabelExclusionReason",
    "PreLabelOutcome",
    "PreLabelPlan",
    "INLINE_WORKER",
    "PreLabelEnqueued",
    "PreLabelError",
    "PreLabelFanOutReport",
    "PreLabelJobReport",
    "PreLabelJobStatus",
    "PreLabelLaunch",
    "PreLabelParameters",
    "PreLabelTarget",
    "PreparedConnection",
    "RecordedRunObserver",
    "enqueue_or_join",
    "enqueue_or_join_launch",
    "execute_pre_label",
    "outcome_of",
    "prepare_batch_launch",
    "prepare_connection",
    "prepare_job_launch",
    "prepare_project_launch",
    "prepare_selection_launch",
    "run_launch",
    "target_for",
    "PreLabeledJob",
    "ProviderPool",
    "ask_endpoint",
    "capabilities_of",
    "check_integrity",
    "detectable_classes",
    "detect",
    "Detection",
    "DetectionCandidate",
    "DetectionDiscards",
    "MAXIMUM_CANDIDATES",
    "effective_produces",
    "geometry_selection",
    "pre_label_selection",
    "prompt_plan",
    "digest_of",
    "download",
    "download_size",
    "family_of",
    "fetch_weights",
    "hub_cache_dir",
    "legacy_capability",
    "offers_of",
    "offers_for",
    "recognition_admission_of",
    "without_unadmitted_recognition",
    "depth_admission_of",
    "estimate_depth",
    "WORDS",
    "produces_of",
    "Digest",
    "IntegrityOutcome",
    "IntegrityReport",
    "Verification",
    "PublishedDigest",
    "READ_CHUNK",
    "known_sizes",
    "measure",
    "no_detectable_class_message",
    "not_set_up_message",
    "open_jobs_of",
    "published_digests",
    "repair_snapshot",
    "verify_snapshot",
    "MINIMUM_FRAGMENT_SHARE",
    "MINIMUM_TOLERANCE",
    "Piece",
    "Shaped",
    "STUB_FAMILY",
    "STUB_MULTI_FAMILY",
    "STUB_MULTI_REVISION",
    "STUB_SEQUENCE_REVISION",
    "STUB_TEXT_FAMILY",
    "STUB_TEXT_REVISION",
    "STUB_VISUAL_FAMILY",
    "STUB_VISUAL_REVISION",
    "VisualProposalSet",
    "propose_from_examples",
    "require_phrases_alone",
    "STUB_MODEL_ID",
    "StubSegmenter",
    "Suggestion",
    "components",
    "contour",
    "filled",
    "polygon_at",
    "shapes_from",
    "shapes_prose",
    "simplified",
    "OutputSelection",
    "PreLabelClassGeometry",
    "ProposalSet",
    "ResolvedOffers",
    "plan_for",
    "minimum_confidence_for",
    "named_prompt",
    "named_task",
    "planned",
    "propose",
    "propose_tracks",
    "plan_tracks",
    "record_tracking_run",
    "track_proposals_result",
    "TrackingPlan",
    "propose_pipeline",
    "propose_pose_pipeline",
    "propose_with_pipeline",
    "require_one_composition",
    "validate_pipeline",
    "ValidatedPipeline",
    "propagate_sequence",
    "SequenceLabeling",
    "ready_connection",
    "keyframe_propose_request",
    "keyframe_refresh_request",
    "record_refresh_run",
    "record_sequence_run",
    "propose_propagation",
    "refresh_propagation",
    "require_sequence_segmenter",
    "require_one_second_stage",
    "resolve_offers",
    "resolved_for",
    "outcome_result",
    "pre_label",
    "pre_label_recorded",
    "provider_for",
    "require",
    "require_detectable_schema",
    "resident",
    "resolve",
    "select_pre_labelable",
    "served_for",
    "suggest",
    "suppressed",
    "unsupported_prompt_message",
    "read_connection",
    "read_connections",
    "curated_cache_of",
    "CachedSnapshotSetUp",
    "weights_cache_of",
    "with_families",
    "workspace_embedder",
]
