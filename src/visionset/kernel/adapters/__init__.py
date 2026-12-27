"""Default adapters for the kernel ports (filesystem + SQLite, local-first)."""

from visionset.kernel.adapters.filesystem_blob_store import FilesystemBlobStore
from visionset.kernel.adapters.in_memory_vector_index import InMemoryVectorIndex
from visionset.kernel.adapters.in_process_event_bus import InProcessEventBus
from visionset.kernel.adapters.pillow_image_processor import PillowImageProcessor
from visionset.kernel.adapters.point_cloud_processor import StdlibPointCloudProcessor
from visionset.kernel.adapters.sqlite_database_archive import SqliteDatabaseArchive
from visionset.kernel.adapters.sqlite_derived_result_store import SqliteDerivedResultStore
from visionset.kernel.adapters.sqlite_job_queue import SqliteJobQueue
from visionset.kernel.adapters.sqlite_metadata_store import SqliteMetadataStore
from visionset.kernel.adapters.stored_token_auth_provider import StoredTokenAuthProvider

__all__ = [
    "FilesystemBlobStore",
    "InMemoryVectorIndex",
    "InProcessEventBus",
    "PillowImageProcessor",
    "SqliteDatabaseArchive",
    "SqliteDerivedResultStore",
    "SqliteJobQueue",
    "SqliteMetadataStore",
    "StdlibPointCloudProcessor",
    "StoredTokenAuthProvider",
]
