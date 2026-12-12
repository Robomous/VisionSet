# usage: from visionset.cli._shapes import Refusal, FileWritten
"""The ``--json`` documents only the CLI prints, declared so their shape has one source.

Everything else a command prints is a ``visionset.wire`` projection. These are the
few the CLI assembles itself: the refusal, a receipt for bytes written to disk, a
secret shown once, and the two lifecycle moves that report a second step beside the
batch. ``scripts/export_public_surface.py`` derives their committed contract from
these classes, so a change here is a change to that snapshot.
"""

from __future__ import annotations

from typing import Any, NotRequired

from typing_extensions import TypedDict

from visionset.wire.shapes import Asset, Batch, Page, Token, closed


@closed
class RefusalBody(TypedDict):
    code: str | None
    message: str
    detail: dict[str, Any] | None


@closed
class Refusal(TypedDict):
    error: RefusalBody


@closed
class FileWritten(TypedDict):
    path: str
    bytes: int


@closed
class SchemaDraftCleared(TypedDict):
    cleared: bool


@closed
class AssetFileWritten(FileWritten):
    media_type: str
    asset_id: str


@closed
class AssetContentWritten(AssetFileWritten):
    content_hash: str


@closed
class AssetThumbnailWritten(AssetFileWritten):
    thumbnail_hash: str | None


@closed
class AssetPointsWritten(AssetFileWritten):
    max_points: int


@closed
class JobArtifactWritten(FileWritten):
    job_id: str


@closed
class IssuedToken(Token):
    secret: str


@closed
class CompletedBatch(TypedDict):
    batch: Batch
    promoted: Page[Asset]


@closed
class FinishedBatch(TypedDict):
    batch: Batch
    jobs_completed: int
    promoted: NotRequired[Page[Asset]]
