# usage: from visionset.mcp import assets
"""``get_asset_image`` — the tool that makes an agent an annotator, not an operator.

Everything else in this package moves rows around. Without this one an agent can
drive the entire workflow and never see what it is annotating, which guts the
whole point: ``add_annotations`` with ``provenance='model'`` only means something
if the model looked.

**The coordinate-frame trap, and why the answer carries four numbers.** A preview
is capped at ``DEFAULT_THUMBNAIL_MAX_EDGE`` on its long side, while annotation
geometry is *always* in the asset's native pixels and is never normalized. An
agent that reads a 256-pixel preview and writes boxes in preview pixels produces
annotations that are silently wrong — wrong in a way nothing downstream can
detect, because the numbers are individually plausible. So the structured half
publishes the asset's own ``width``/``height`` (the frame to write in), the
``image_width``/``image_height`` actually sent, and the per-axis ``scale_x``/
``scale_y`` between them, and the description says which to multiply by. The
preview's two edges are rounded independently, so one scalar cannot map both
axes; ``scale`` survives only as a legacy alias of ``scale_x``. Publishing only one pair would
have been smaller and would have made the mistake invisible.

**The preview's dimensions are measured, never derived.** The port pins a maximum
*edge*, not a size: a small image is never enlarged, and which edge is capped
depends on the aspect ratio. Computing them arithmetically would be a guess, and
a wrong ``scale`` is the one error this tool exists to prevent — so they come off
the encoded bytes, through ``ImageProcessor.probe``. Using the port rather than
importing Pillow here is what keeps a decoder out of a delivery module.

**It does not fold ``get_asset``.** ``AssetImage`` carries identity, hash and the
frame measurements, not the row's source, frame index, group label or point-cloud
metadata, and an agent that only wants those should not pay for pixels. ``get_asset``
is the metadata read, and sends no image bytes.

**``Annotated[CallToolResult, AssetImage]``.** The tool builds its own result,
because it sends an image block; the annotation is what declares the structured
half as its ``outputSchema`` and has the SDK validate it. ``guarded`` widens that
declaration with the refusal envelope, which is what lets a refusal travel in the
same shape. Returning ``[Image(...), {...}]`` instead is the trap that looks right
and silently produces **no** ``structuredContent`` at all.

Previews rather than originals by default because the bytes are base64-encoded
into a single JSON-RPC message: a 12-megapixel original costs an agent its
context window.
"""

from __future__ import annotations

import io
import json
import struct
from typing import Annotated, Final, Literal

from mcp.server.mcpserver.utilities.types import Image
from mcp.types import CallToolResult, TextContent
from pydantic import ConfigDict, Field, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.kernel.domain import Asset, ImageFormat, PointSample, require_image
from visionset.kernel.ports import THUMBNAIL_FORMAT
from visionset.kernel.services import (
    DatasetService,
    IngestService,
    JobService,
    ProjectService,
    SourceService,
    WorkspaceService,
)
from visionset.mcp._resolve import ProjectRef, identifier
from visionset.mcp._surface import mcp_batch
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes

SUFFIXES: Final[dict[ImageFormat, str]] = {ImageFormat.JPEG: "jpeg", ImageFormat.PNG: "png"}
"""What ``Image`` wants: the suffix it turns into ``image/<suffix>``.

Indexed directly rather than with a fallback, and a parity test asserts it covers
every ``ImageFormat`` member — the ``ProgressCounts`` bargain. A format added to
the enum without an entry fails the suite instead of being served under the wrong
media type or crashing one call in a thousand.
"""

OCTET_STREAM: Final = "application/octet-stream"
"""What a pre-pipeline asset's bytes are, when nothing recorded a format.

Inventing a media type would be worse than admitting there is none, which is the
call ``docs/content/api.md`` already made for the download route.
"""


@with_config(ConfigDict(extra="forbid"))
class AssetImage(TypedDict):
    asset_id: str
    width: int | None
    height: int | None
    format: str | None
    content_hash: str
    image_width: int | None
    image_height: int | None
    resolution: Literal["thumbnail", "full"]
    scale: float | None
    scale_x: float | None
    scale_y: float | None


def _factor(native: int | None, sent: int | None) -> float | None:
    if native is None or sent is None or native <= 0 or sent <= 0:
        return None
    return native / sent


def _payload(
    asset: Asset,
    *,
    sent: tuple[int | None, int | None],
    resolution: Literal["thumbnail", "full"],
) -> AssetImage:
    """The asset's own frame, the frame that was sent, and the factor between them."""
    image_width, image_height = sent
    scale_x = _factor(asset.width, image_width)
    scale_y = _factor(asset.height, image_height)
    return {
        "asset_id": str(asset.id),
        "width": asset.width,
        "height": asset.height,
        "format": None if asset.format is None else asset.format.value,
        "content_hash": asset.content_hash,
        "image_width": image_width,
        "image_height": image_height,
        "resolution": resolution,
        "scale": scale_x,
        "scale_x": scale_x,
        "scale_y": scale_y,
    }


def _measurements(payload: AssetImage) -> TextContent:
    """The measurements as text, beside the pixels.

    ``structuredContent`` alone is not enough: a client that forwards only
    ``content`` to the model would lose ``scale``, which is the one number that
    keeps a coordinate measured on a preview from being silently wrong in the
    asset's own frame.
    """
    return TextContent(type="text", text=json.dumps(payload, indent=2))


def _conversion(payload: AssetImage) -> TextContent | None:
    """The conversion rule as a sentence, for a client that forwards only text."""
    if payload["scale_x"] is None or payload["scale_y"] is None:
        return None
    return TextContent(
        type="text",
        text=(
            f"To write a coordinate measured on this image: native_x = x * "
            f"{payload['scale_x']!r}, native_y = y * {payload['scale_y']!r}. "
            f"The factors can differ because the preview's width and height are "
            f"rounded independently; `scale` equals `scale_x` and is not valid for y."
        ),
    )


def _conversion_blocks(payload: AssetImage) -> list[TextContent]:
    rule = _conversion(payload)
    return [] if rule is None else [rule]


def _preview(workspace: WorkspaceService, asset: Asset) -> CallToolResult:
    with IngestService(workspace).open_thumbnail(asset) as handle:
        buffer = io.BytesIO(handle.read())
    measured = workspace.image_processor.probe(buffer)
    payload = _payload(asset, sent=(measured.width, measured.height), resolution="thumbnail")
    return CallToolResult(
        content=[
            Image(data=buffer.getvalue(), format=SUFFIXES[THUMBNAIL_FORMAT]).to_image_content(),
            _measurements(payload),
            *_conversion_blocks(payload),
        ],
        structured_content=dict(payload),
    )


def _original(workspace: WorkspaceService, asset: Asset) -> CallToolResult:
    with IngestService(workspace).open_content(asset) as handle:
        data = handle.read()
    payload = _payload(asset, sent=(asset.width, asset.height), resolution="full")
    if asset.format is None:
        # Nothing recorded a format, so there is no honest media type and `Image`
        # cannot label it. Say so in words rather than serving pixels a client
        # would have to guess at.
        return CallToolResult(
            content=[
                TextContent(
                    type="text",
                    text=(
                        f"asset {asset.id} has no recorded image format, so its "
                        f"{len(data)} bytes are {OCTET_STREAM} and cannot be sent as "
                        f"image content"
                    ),
                ),
                _measurements(payload),
            ],
            structured_content=dict(payload),
        )
    return CallToolResult(
        content=[
            Image(data=data, format=SUFFIXES[asset.format]).to_image_content(),
            _measurements(payload),
            *_conversion_blocks(payload),
        ],
        structured_content=dict(payload),
    )


def get_asset_image(
    project: ProjectRef,
    asset_id: Annotated[str, Field(description="The asset to look at, by id.")],
    full: Annotated[
        bool,
        Field(
            description=(
                "Return the original bytes instead of the preview. Costly — an "
                "original can be many megapixels."
            )
        ),
    ] = False,
) -> Annotated[CallToolResult, AssetImage]:
    """Look at an asset's pixels, so you can annotate what is actually there.

    Returns the image plus its measurements. By default it serves the cached
    preview, capped at 256 pixels on its long edge, because an original would be
    enormous base64-encoded. Pass `full=true` when you need the detail.

    **Write geometry in the asset's own frame.** `width` and `height` are the
    asset's true size and are the coordinate system every annotation uses;
    `image_width` and `image_height` are what was actually sent. When they differ,
    convert any coordinate you measured on the returned image before passing it to
    `add_annotations`: `native_x = x * scale_x`, `native_y = y * scale_y`. The
    factors differ slightly (width and height round independently), so never use
    one for both axes. `scale` equals `scale_x`, kept for compatibility; it is not
    valid for y. Coordinates are never normalized, so an unconverted preview
    coordinate is silently wrong.

    This reads pixels only; `get_asset` reads the asset's metadata without them.

    Refuses if no preview has been rendered yet, and names `backfill_thumbnails`
    as the remedy. An asset with no recorded image format has no honest media
    type, so its measurements come back with an explanation instead of pixels.

    A point-cloud asset's preview is its scan seen from above, with no pixel
    frame to write in (`width`, `height`, `scale`, `scale_x` and `scale_y` are null); `full=true` is
    refused for one, since a scan is not an image.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        asset = IngestService(workspace).asset(resolved.id, identifier(asset_id, what="asset_id"))
        return _original(workspace, require_image(asset)) if full else _preview(workspace, asset)


def list_project_assets(
    project: ProjectRef,
    source_id: Annotated[
        str | None,
        Field(
            description=(
                "Only the assets this source produced, by id (see `list_sources`). "
                "A source of another project is refused."
            )
        ),
    ] = None,
    limit: Annotated[
        int | None,
        Field(ge=1, description="How many assets to return. Omit for all of them."),
    ] = None,
    offset: Annotated[int, Field(ge=0, description="How many assets to skip.")] = 0,
) -> shapes.Page[shapes.Asset]:
    """List every asset ingested into a project, whether or not any batch holds it.

    The project-level view: `list_batch_assets` only shows what a batch holds, so
    an asset removed from every draft batch is reachable here and nowhere else.
    Newest ingest first; within one ingest, by source, then path, then frame
    index, then id. The order is stable between calls. `total` is every asset in
    the project and does not change as you page; an offset past the end is an
    empty page, not an error.

    `source_id` narrows the listing to one source, in the same order, and `total`
    then counts that source, so paging and counting work exactly as they do for
    the whole project. A source that is not this project's is refused
    (`SOURCE_NOT_FOUND`), never an empty page.
    Pass an `id` to `add_batch_assets` to put it back in a draft, or to
    `get_asset_image` to see its pixels.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        found = IngestService(workspace).assets(
            resolved.id,
            source_id=None if source_id is None else identifier(source_id, what="source_id"),
        )
        end = None if limit is None else offset + limit
        return {"items": [wire.asset(asset) for asset in found[offset:end]], "total": len(found)}


def get_asset(
    project: ProjectRef,
    asset_id: Annotated[str, Field(description="The asset to read, by id.")],
) -> shapes.Asset:
    """Read one asset's metadata, without any image bytes.

    Its source, frame index and timestamp, group label, ingest time, content hash
    and, for a point-cloud scan, its format, full point count, bounds and fields.
    `width` and `height` are the asset's own pixels, the frame every annotation is
    written in. Use `get_asset_image` to see the pixels and `get_asset_points` to
    read a scan's points.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        asset = IngestService(workspace).asset(resolved.id, identifier(asset_id, what="asset_id"))
    return wire.asset(asset)


def list_asset_batches(
    project: ProjectRef,
    asset_id: Annotated[str, Field(description="The asset whose batches to list, by id.")],
) -> shapes.Page[shapes.Batch]:
    """List every batch that carries this asset, oldest membership first.

    The inverse of `list_batch_assets`: it answers which rounds of work an asset
    has been through, so you can find where it is being annotated. A correction
    batch appears after the batch it corrects. An asset in no batch is an empty
    page, not an error; an asset that is not this project's is refused
    (`ASSET_NOT_FOUND`).
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        asset = IngestService(workspace).asset(resolved.id, identifier(asset_id, what="asset_id"))
        promoted = DatasetService(workspace).promoted_asset_ids(resolved.id)
        found = JobService(workspace).batches_holding(resolved.id, asset.id)
        return wire.page(
            [
                mcp_batch(
                    wire.batch(
                        one.batch,
                        one.progress,
                        promoted=promoted,
                        pre_labeled=one.pre_label_run,
                        modalities=one.modalities,
                    )
                )
                for one in found
            ]
        )


DEFAULT_POINTS: Final = 5_000
MAX_POINTS: Final = 20_000
"""The most points one call returns.

Far below the REST route's 2,000,000: that one is a compact binary buffer for a
viewer, and this is JSON in a model's context. A scan with more points is thinned,
never refused; ask for fewer to spend less.
"""


@with_config(ConfigDict(extra="forbid"))
class AssetPoints(TypedDict):
    asset_id: str
    frame: str | None
    point_cloud: shapes.PointCloudMetadata | None
    total_points: int
    returned_points: int
    max_points: int
    stride: int
    origin: list[float]
    columns: list[str]
    points: list[list[float]]


def _columns(sample: PointSample) -> list[str]:
    return [
        "x",
        "y",
        "z",
        *(["intensity"] if sample.intensity is not None else []),
        *(["r", "g", "b"] if sample.rgb is not None else []),
    ]


def _rows(sample: PointSample) -> list[list[float]]:
    count = sample.count
    positions = struct.unpack(f"<{3 * count}f", sample.positions)
    intensity = None if sample.intensity is None else struct.unpack(f"<{count}f", sample.intensity)
    ox, oy, oz = sample.origin
    rows: list[list[float]] = []
    for i in range(count):
        row = [ox + positions[3 * i], oy + positions[3 * i + 1], oz + positions[3 * i + 2]]
        if intensity is not None:
            row.append(intensity[i])
        if sample.rgb is not None:
            row.extend(float(c) for c in sample.rgb[3 * i : 3 * i + 3])
        rows.append(row)
    return rows


def get_asset_points(
    project: ProjectRef,
    asset_id: Annotated[str, Field(description="The point-cloud asset to read, by id.")],
    max_points: Annotated[
        int,
        Field(
            ge=1_000,
            le=MAX_POINTS,
            description="The most points to return; the scan is thinned to fit.",
        ),
    ] = DEFAULT_POINTS,
) -> AssetPoints:
    """Read a point-cloud scan's points, thinned to `max_points`, to measure a cuboid.

    The points are in the scan's own frame, exactly as ingested: nothing is
    re-expressed, no calibration is applied and a scan has none. `frame` names the
    axis convention its source declared (null when none did), and a `cuboid_3d`
    label is written in these same axes. Each row of `points` follows `columns`:
    `x`, `y`, `z`, then `intensity` and `r`, `g`, `b` (0 to 255) when the scan has
    them. Positions are absolute: the viewer's offset origin is already added back.

    **Sampling is deterministic.** Every `stride`-th finite point of the scan, in
    file order, so one asset and one `max_points` always answer the same points.
    `total_points` is how many finite points the scan holds, `returned_points` how
    many came back, and `point_cloud` is the scan's own metadata (format, full
    count, bounds). `max_points` is 1000 to 20000, default 5000; outside that it is
    refused, never clamped. This tool only reads: it runs no inference and edits nothing.

    An image asset is refused (`ASSET_NOT_FOUND`), as is an asset of another
    project. A stored scan this installation can no longer read is refused
    (`UNSUPPORTED_MEDIA` or `CORRUPT_MEDIA`).
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        ingest = IngestService(workspace)
        found = identifier(asset_id, what="asset_id")
        asset = ingest.asset(resolved.id, found)
        sample = ingest.points(resolved.id, found, max_points=max_points)
        source = None if asset.source_id is None else SourceService(workspace).get(asset.source_id)
    return {
        "asset_id": str(asset.id),
        "frame": None if source is None or source.frame is None else source.frame.value,
        "point_cloud": None
        if asset.point_cloud is None
        else wire.point_cloud_metadata(asset.point_cloud),
        "total_points": sample.total,
        "returned_points": sample.count,
        "max_points": max_points,
        "stride": sample.stride,
        "origin": list(sample.origin),
        "columns": _columns(sample),
        "points": _rows(sample),
    }
