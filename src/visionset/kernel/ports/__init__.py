"""Ports: ``typing.Protocol`` interfaces the kernel depends on.

Adapters (default ones in ``visionset.kernel.adapters``, plugins elsewhere)
implement these; the kernel never imports an implementation directly.
"""

from visionset.kernel.ports.auth_provider import AuthProvider
from visionset.kernel.ports.blob_store import BlobStore
from visionset.kernel.ports.database_archive import DatabaseArchive
from visionset.kernel.ports.depth_estimator import DepthEstimator
from visionset.kernel.ports.derived_result_store import DerivedResultStore
from visionset.kernel.ports.embedding_provider import EmbeddingProvider, TextEmbeddingProvider
from visionset.kernel.ports.event_bus import EventBus
from visionset.kernel.ports.exporter import (
    ContentReader,
    Exporter,
    depth_writing_of,
    resolve_target,
    supported_modalities_of,
    validate_installed,
    validate_targets,
)
from visionset.kernel.ports.image_processor import (
    DEFAULT_THUMBNAIL_MAX_EDGE,
    THUMBNAIL_FORMAT,
    ImageProcessor,
)
from visionset.kernel.ports.image_signal_meter import ImageSignalMeter
from visionset.kernel.ports.importer import Importer, OpensPictures
from visionset.kernel.ports.job_queue import JobQueue
from visionset.kernel.ports.keypoint_estimator import KeypointEstimator
from visionset.kernel.ports.metadata_store import (
    UNINITIALIZED,
    AssetDepthRepository,
    CurationViewRepository,
    EmbeddingRepository,
    ExampleBankRepository,
    IngestInputRepository,
    MetadataStore,
    Repository,
    UnitOfWork,
)
from visionset.kernel.ports.model_provider import ModelProvider
from visionset.kernel.ports.point_cloud_processor import (
    MAX_POINT_CLOUD_BYTES,
    MAX_POINT_CLOUD_POINTS,
    PointCloudProcessor,
    PointCloudReading,
)
from visionset.kernel.ports.point_segmenter import PointSegmenter
from visionset.kernel.ports.preprocessing import (
    PreprocessingDriver,
    accepts_donors,
    accepts_draw,
    driver_for,
    driver_name,
    driver_version,
)
from visionset.kernel.ports.progress_reporter import ProgressReporter
from visionset.kernel.ports.provider import CachedSetUp, Provider, Runner, WeightsSource
from visionset.kernel.ports.sequence_segmenter import SequenceSegmenter, SequenceSession
from visionset.kernel.ports.text_recognizer import TextRecognizer
from visionset.kernel.ports.vector_block_comparer import VectorBlockComparer
from visionset.kernel.ports.vector_index import VectorIndex, VectorIndexBuilder
from visionset.kernel.ports.video_decoder import (
    DecodedFrame,
    DecoderIdentity,
    FrameRequest,
    ShouldStop,
    VideoDecoder,
    names_a_protocol,
)

__all__ = [
    "DEFAULT_THUMBNAIL_MAX_EDGE",
    "THUMBNAIL_FORMAT",
    "UNINITIALIZED",
    "AuthProvider",
    "BlobStore",
    "CachedSetUp",
    "DatabaseArchive",
    "DepthEstimator",
    "DerivedResultStore",
    "EmbeddingProvider",
    "TextEmbeddingProvider",
    "EventBus",
    "ContentReader",
    "Exporter",
    "ImageProcessor",
    "ImageSignalMeter",
    "Importer",
    "KeypointEstimator",
    "JobQueue",
    "MetadataStore",
    "OpensPictures",
    "ModelProvider",
    "MAX_POINT_CLOUD_BYTES",
    "MAX_POINT_CLOUD_POINTS",
    "PointCloudProcessor",
    "PointCloudReading",
    "PointSegmenter",
    "PreprocessingDriver",
    "accepts_donors",
    "accepts_draw",
    "driver_for",
    "driver_name",
    "driver_version",
    "ProgressReporter",
    "Provider",
    "AssetDepthRepository",
    "EmbeddingRepository",
    "CurationViewRepository",
    "ExampleBankRepository",
    "IngestInputRepository",
    "Repository",
    "Runner",
    "SequenceSegmenter",
    "SequenceSession",
    "TextRecognizer",
    "UnitOfWork",
    "VectorBlockComparer",
    "VectorIndex",
    "VectorIndexBuilder",
    "DecodedFrame",
    "DecoderIdentity",
    "FrameRequest",
    "ShouldStop",
    "VideoDecoder",
    "WeightsSource",
    "names_a_protocol",
    "resolve_target",
    "depth_writing_of",
    "supported_modalities_of",
    "validate_targets",
    "validate_installed",
]
