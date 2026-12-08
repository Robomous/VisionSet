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

**It folds ``get_asset``.** The structured half already carries every field the
row publishes, so a separate metadata tool would be a second round trip for
something this one has to send anyway.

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
from typing import Annotated, Final, Literal

from mcp.server.mcpserver.utilities.types import Image
from mcp.types import CallToolResult, TextContent
from pydantic import ConfigDict, Field, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.kernel.domain import Asset, ImageFormat, require_image
from visionset.kernel.ports import THUMBNAIL_FORMAT
from visionset.kernel.services import (
    IngestService,
    ProjectService,
    WorkspaceService,
)
from visionset.mcp._resolve import ProjectRef, identifier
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
    Pass an `id` to `add_batch_assets` to put it back in a draft, or to
    `get_asset_image` to see its pixels.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        found = IngestService(workspace).assets(resolved.id)
        end = None if limit is None else offset + limit
        return {"items": [wire.asset(asset) for asset in found[offset:end]], "total": len(found)}
