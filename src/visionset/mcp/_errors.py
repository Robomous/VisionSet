# usage: from visionset.mcp._errors import guarded
"""What a kernel refusal looks like to an agent: a sentence, and what to do next.

The third spelling of a contract ``server/errors.py`` keeps over HTTP and
``cli/_errors.py`` keeps at a terminal, and it sits between them on purpose. A
REST client branches on a machine-readable ``code`` because it is a program; a
shell branches on zero versus non-zero because a person reads the sentence. An
agent is both — it reads, and it decides — so it gets the kernel's own sentence
**and** the machine-readable fields:

.. code-block:: json

    {"error": {"message": "...", "retry_with": "allow_destructive",
               "hint": null, "index": null,
               "code": "DESTRUCTIVE_SCHEMA_CHANGE", "detail": {"classes": ["car"]}}}

``code`` and ``detail`` are the values REST publishes for the same refusal, read
from ``visionset.kernel.error_codes`` rather than re-spelled here; ``detail`` is
``null`` when the refusal carries no structure. :data:`RETRY_WITH` still answers
the question an agent most often has — "may I retry this, and with what?" —
without a code table: ``DESTRUCTIVE_SCHEMA_CHANGE`` is retryable with a flag and
``SCHEMA_CHANGE_WOULD_ORPHAN`` is not, and publishing the flag is what keeps an
agent out of the retry loop ``SchemaChangeWouldOrphan``'s own docstring warns
about.

**Every tool is wrapped once, in ``main.py``'s registration table**, rather than
each body decorating itself. One spelling that cannot be forgotten, and
``test_registration.py`` asserts every registered tool went through it. Letting
an exception escape instead is not neutral: MCPServer answers a crash with the
bare text ``"Error executing tool X"`` and keeps the reason on its own stderr,
so the agent learns nothing it can act on.

**Anything else is answered in the same envelope.** A domain model a tool body
builds from its arguments inside :func:`from_arguments` and that refuses them is
``VALIDATION_ERROR`` with the model's own messages; any other exception —
including a ``ValidationError`` from a model the system built — is
``INTERNAL_ERROR`` with a sentence that never repeats ``str(exc)``, and is logged
with its traceback under the ``incident_id`` the envelope's ``detail`` carries —
the REST surface's 500, one transport over. :func:`refused` is still how a tool
body reports a refusal it can see coming without pretending it came from the
kernel.
"""

from __future__ import annotations

import functools
import inspect
import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any, Final, ParamSpec, TypeVar, get_args, get_origin
from uuid import uuid4

from mcp.types import CallToolResult, TextContent
from pydantic import ConfigDict, RootModel, ValidationError, with_config
from typing_extensions import TypedDict

from visionset.kernel import (
    AnalyticsRefreshSuperseded,
    BatchNotComplete,
    ConfirmationRequired,
    DepthWouldReplaceSupplied,
    DestructiveSchemaChange,
    EmptyRelease,
    ExportDestinationNotEmpty,
    ImageMeasurementSuperseded,
    ImportNotConsented,
    InferenceDeviceUnavailable,
    InferenceSecurityRestricted,
    JobNotComplete,
    LossyExportNotConsented,
    ModelNotFound,
    NotAWorkspace,
    PreLabelRunOwnerAlive,
    PreLabelRunStale,
    PreLabelRunSuperseded,
    ReleaseContentWouldViolateSchema,
    ReleaseHasDeletedLabels,
    ReleaseHasUnreviewedWork,
    SchemaNotFound,
    ThumbnailNotCached,
    VectorComparisonSuperseded,
    VisionSetError,
)
from visionset.kernel.error_codes import (
    VALIDATION_ERROR,
    error_code,
    error_detail,
    unexpected_error,
    validation_message,
)
from visionset.kernel.services import WORKSPACE_ENV_VAR
from visionset.mcp._resolve import MalformedIdentifier

_logger = logging.getLogger(__name__)


@with_config(ConfigDict(extra="forbid"))
class RefusalBody(TypedDict):
    message: str
    retry_with: str | None
    hint: str | None
    index: int | None
    code: str | None
    detail: dict[str, Any] | None


@with_config(ConfigDict(extra="forbid"))
class Refusal(TypedDict):
    """The call was refused or failed.

    Delivered as an ordinary result (`isError` is false): branch on the presence
    of `error`. `retry_with` names the flag that turns this refusal into the same
    call succeeding, when one exists; `code` is the stable machine-readable reason.
    """

    error: RefusalBody


RETRY_WITH: Final[dict[type[BaseException], str]] = {
    # The three gate words, never merged into one. Each guards a different thing:
    # `confirm` destroying data, `allow_destructive` narrowing a contract,
    # `allow_lossy` emitting an incomplete copy of something that stays intact.
    ConfirmationRequired: "confirm",
    DestructiveSchemaChange: "allow_destructive",
    LossyExportNotConsented: "allow_lossy",
    ReleaseHasUnreviewedWork: "allow_unreviewed",
    DepthWouldReplaceSupplied: "replace_supplied",
    ImportNotConsented: "consent_lossy",
    ExportDestinationNotEmpty: "allow_non_empty",
}
"""The parameter that turns this refusal into the same call, succeeding.

Walked by MRO, the way ``server/errors.py`` walks ``ERROR_RULES``. Sparse on
purpose: **most refusals are not retryable at all**, and
``SchemaChangeWouldOrphan`` is deliberately absent rather than mapped — it is not
a subclass of ``DestructiveSchemaChange`` precisely so that no flag appears to
override it.
"""

_HINTS: Final[dict[type[BaseException], str]] = {
    # A remedy an *agent* can act on, which is not the same set the CLI has. The
    # kernel's own sentence for a missing workspace points at `visionset init`,
    # a command an agent cannot run, and it cannot set an environment variable
    # either — so the hint names the thing whoever configured the client has to
    # fix.
    NotAWorkspace: (
        f"This MCP server is not pointed at a VisionSet workspace (the directory in the "
        f"message is the one it tried). Call `init_workspace` to create one there when that "
        f"directory is the right place and is empty. Otherwise whoever runs the server must set "
        f"{WORKSPACE_ENV_VAR} in its environment to an existing workspace, or start it with "
        f"`visionset mcp --workspace <path>`; `visionset init` creates one."
    ),
    ThumbnailNotCached: (
        "Call `backfill_thumbnails` for this project to render the missing "
        "previews, or ask for `full=true` to read the original bytes."
    ),
    # The report itself is the envelope's `detail`; `check_export` answers with
    # the same document for the same release and format.
    LossyExportNotConsented: (
        "Call `check_export` with the same release and format to see exactly "
        "which classes would be dropped and how many annotations that is, then "
        "re-run `export_release` with `allow_lossy=true` to accept the loss."
    ),
    ReleaseHasUnreviewedWork: (
        "Assets this release would freeze hold unreviewed work, or lost every label in a "
        "batch that then skipped them or was deleted (the detail lists the batches and "
        "assets, capped; the totals are exact). Finish an open batch and promote it; for an "
        "emptied asset, open a correction, mark it annotated or label it again, and finish "
        "that. Then call `publish_release` again. "
        "`allow_unreviewed=true` snapshots that unreviewed work as it stands: it is the "
        "human's decision, so ask them before passing it."
    ),
    ReleaseHasDeletedLabels: (
        "An asset this release would freeze lost every label in an open batch, so it "
        "would ship as a negative nobody reviewed (the detail lists the batches and "
        "assets, capped; the totals are exact). `allow_unreviewed` does not lift this. "
        "Mark it annotated and finish the batch to confirm the deletion, label the asset "
        "again, or remove it from the dataset, then call `publish_release` again."
    ),
    DepthWouldReplaceSupplied: (
        "The asset carries a depth map that was supplied, not estimated, and an estimate "
        "would replace it. `replace_supplied=true` discards the supplied map: it is the "
        "human's decision, so ask them before passing it."
    ),
    ImportNotConsented: (
        "Call `inspect_import` with the same project, format and path to see exactly "
        "what would be dropped, then re-run `import_dataset` with `consent_lossy` "
        "naming each kind you accept."
    ),
    # The runtime refusals carry their structure in `detail`; what an agent can do
    # differs by which one it is.
    InferenceDeviceUnavailable: (
        "Call `update_inference_connection` with a `device` from `detail.available_devices` "
        "and `precision` `fp32` unless that device is cuda, or run the connection on a "
        "machine that has the device it names."
    ),
    InferenceSecurityRestricted: (
        "No local model can run on this machine. Use an http inference connection "
        "(`create_inference_connection` with an endpoint), or label manually."
    ),
    ModelNotFound: (
        "Check the model id and revision with `model_download_size` before creating "
        "or downloading a connection; a private repository needs HF_TOKEN on the server."
    ),
    JobNotComplete: (
        "Every asset of the job must be annotated or skipped first: list the unannotated "
        "frames with `next_pending_assets`, settle each with `add_annotations` or "
        "`set_asset_progress`, then call `complete_job` again. `next_pending_assets` never "
        "lists pre-labeled frames: find them with `list_batch_assets` (this `job`, "
        '`progress` `["pre_labeled"]`). Call `confirm_pre_labeled` only for labels the '
        "person has reviewed, never on your own judgment."
    ),
    BatchNotComplete: (
        "Settle every asset with `set_asset_progress`, then call `finish_batch`, which "
        "completes the jobs and the batch together. `complete_batch` also needs "
        "`complete_job` for each job first (`get_batch` lists them)."
    ),
    EmptyRelease: (
        "Nothing is in the dataset yet. Promote a completed batch with "
        "`promote_batch` (or `complete_batch` with `promote=true`), then publish."
    ),
    SchemaNotFound: (
        "Publish a first schema version with `create_schema_version` (or "
        "`set_schema_draft` then `publish_schema_draft`), then retry."
    ),
    ReleaseContentWouldViolateSchema: (
        "Reconcile the annotations or publish a schema that describes them, then "
        "publish the release again."
    ),
    # Abandoning a run is an operator's decision and no tool here makes it: an
    # agent-supplied flag is not a person's consent.
    PreLabelRunSuperseded: (
        "The run's row was settled while it ran, so it wrote nothing more; what it entered "
        "stays. Read `get_job` and tell the operator before starting a new run."
    ),
    ImageMeasurementSuperseded: (
        "The dataset's images changed while they were measured. What was already saved is reused; "
        "call `measure_images` again to measure the rest."
    ),
    PreLabelRunStale: (
        "The run no longer matches what was read. Read `get_job` again and ask the operator; "
        "abandoning a run is their decision and is not offered here."
    ),
    PreLabelRunOwnerAlive: (
        "Its process is running on this machine: `cancel_pre_label` stops it. Ask the "
        "operator before anything else."
    ),
    VectorComparisonSuperseded: (
        "The scope's vectors changed while they were compared, so nothing was kept. Call "
        "`compare_vectors` again."
    ),
    AnalyticsRefreshSuperseded: (
        "The dataset changed while its answers were computed, so nothing was kept. Queries still "
        "answer; refresh them again."
    ),
}
"""A next step this surface can add under the kernel's sentence.

Sparse for the reason the CLI's is: a hint that restates the message is noise,
and most kernel sentences already carry their own remedy.
"""


_SPOKEN_HERE: Final = (
    ("run its download_weights action", "call `download_connection_weights`"),
    ("run its test_endpoint action", "call `test_inference_connection`"),
)
"""Kernel sentences that name a REST action, and the tool this surface calls it.

The message is rewritten rather than glossed by a hint: an agent told to "run
its download_weights action" looks for a tool of that name and finds none.
REST and the CLI keep the kernel's own sentence.
"""


def _spoken_here(message: str) -> str:
    for rest, tool in _SPOKEN_HERE:
        message = message.replace(rest, tool)
    return message


_SAFETENSORS_HINT: Final = (
    "This model revision is refused, not the machine: other local models can still run. "
    "Choose a revision that publishes `model.safetensors` (`model_download_size` checks one), "
    "a different model, an http inference connection, or label manually."
)


def _hint(exc: BaseException) -> str | None:
    if isinstance(exc, InferenceSecurityRestricted) and (exc.details or {}).get("reason") == (
        "safetensors_required"
    ):
        return _SAFETENSORS_HINT
    return _walk(_HINTS, exc)


def _walk(table: dict[type[BaseException], str], exc: BaseException) -> str | None:
    for cls in type(exc).__mro__:
        found = table.get(cls)
        if found is not None:
            return found
    return None


def refused(message: str, *, hint: str | None = None, code: str = VALIDATION_ERROR) -> Refusal:
    """The same envelope, for a refusal this surface made rather than the kernel.

    Used where a kernel call would otherwise raise something outside the
    ``VisionSetError`` tree — a missing path, a non-positive rate — so the shape
    a caller parses does not depend on which layer said no. The ``code`` defaults
    to ``VALIDATION_ERROR``, the one REST publishes for an argument the caller got
    wrong, so no refusal reaches an agent without a code to branch on.
    """
    return {
        "error": {
            "message": message,
            "retry_with": None,
            "hint": hint,
            "index": None,
            "code": code,
            "detail": None,
        }
    }


def _envelope(exc: VisionSetError) -> Refusal:
    return {
        "error": {
            "message": _spoken_here(str(exc)),
            "retry_with": _walk(RETRY_WITH, exc),
            "hint": _hint(exc),
            # Which item of a sequence the caller passed is at fault. Set by
            # `AnnotationService`'s `_blaming` and unrecoverable at the boundary:
            # the write is all-or-nothing, so nothing landed and there is no
            # partial result to count from.
            "index": exc.index,
            # A malformed id is the caller's argument, like any other this surface
            # refuses; the kernel never sees it, so it has no code of its own.
            "code": error_code(exc)
            or (VALIDATION_ERROR if isinstance(exc, MalformedIdentifier) else None),
            "detail": error_detail(exc),
        }
    }


class _ArgumentsRefused(Exception):
    def __init__(self, cause: ValidationError) -> None:
        super().__init__(validation_message(cause))


@contextmanager
def from_arguments() -> Iterator[None]:
    """Mark a domain model built from the tool's own arguments.

    Its ``ValidationError`` is the caller's mistake and answers ``VALIDATION_ERROR``
    with the model's messages. Unmarked, the same error is a model the system
    built failing — internal, logged, and published without its field paths.
    """
    try:
        yield
    except ValidationError as exc:
        raise _ArgumentsRefused(exc) from exc


def _coded(code: str, message: str, detail: dict[str, Any] | None) -> Refusal:
    envelope = refused(message, code=code)
    envelope["error"]["detail"] = detail
    return envelope


def _unexpected_envelope(exc: Exception, tool: str) -> Refusal:
    if isinstance(exc, _ArgumentsRefused):
        return _coded(VALIDATION_ERROR, str(exc), None)
    code, message = unexpected_error(exc)
    incident_id = uuid4().hex
    _logger.exception("%s failed tool %s (incident %s)", type(exc).__name__, tool, incident_id)
    return _coded(code, message, {"incident_id": incident_id})


P = ParamSpec("P")
T = TypeVar("T")


def _result_model(declared: Any, tool: str) -> type[RootModel[Any]]:
    """``declared`` or :class:`Refusal`, as the one model the SDK validates and publishes.

    A ``RootModel`` rather than the bare union, because MCPServer wraps a union
    return type in ``{"result": ...}``; a model it passes through as itself.
    ``type: object`` is added at the root because MCP requires an object schema
    there and a bare ``anyOf`` does not say so.
    """
    title = "".join(part.capitalize() for part in tool.split("_")) + "Result"

    class Result(RootModel[declared | Refusal]):  # type: ignore[valid-type]
        model_config = ConfigDict(title=title, json_schema_extra={"type": "object"})

    Result.__name__ = Result.__qualname__ = title
    return Result


def _declared_with_refusal(returns: Any, tool: str) -> Any:
    if returns is CallToolResult:
        return returns
    if get_origin(returns) is Annotated:
        result, declared = get_args(returns)[:2]
        return Annotated[result, _result_model(declared, tool)]
    return _result_model(returns, tool)


def guarded(fn: Callable[P, T]) -> Callable[P, T | Refusal]:
    """Turn any exception raised by ``fn`` into the error envelope, and declare it.

    ``functools.wraps`` is load-bearing rather than cosmetic: MCPServer builds a
    tool's ``inputSchema`` from ``inspect.signature(fn, eval_str=True)`` and its
    description from ``fn.__doc__``. The wrapper carries its own ``__signature__``:
    the tool's parameters unchanged, and its return type widened to "this, or a
    :class:`Refusal`" — which is what MCPServer publishes as the ``outputSchema``
    and validates every result against. A tool whose result drifts from its
    declared shape therefore fails loudly rather than shipping an undeclared key.

    **A tool that returns ``CallToolResult`` gets its refusal wrapped in one too**,
    and that is not a detail. MCPServer puts a returned ``dict`` into
    ``structuredContent`` only when the declared return type is a mapping; from a
    tool declared ``-> CallToolResult`` the same dict comes back as JSON text with
    ``structuredContent`` **null**. ``get_asset_image`` is the one such tool; it
    declares its payload as ``Annotated[CallToolResult, Payload]``, and the
    refusal joins that payload here like everywhere else.
    """
    signature = inspect.signature(fn, eval_str=True)
    returns = signature.return_annotation
    returns_result = CallToolResult in (returns, *get_args(returns)[:1])

    @functools.wraps(fn)
    def guard(*args: P.args, **kwargs: P.kwargs) -> T | Refusal:
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            envelope = (
                _envelope(exc)
                if isinstance(exc, VisionSetError)
                else _unexpected_envelope(exc, fn.__name__)
            )
            if not returns_result:
                return envelope
            rendered = CallToolResult(
                content=[TextContent(type="text", text=json.dumps(envelope, indent=2))],
                structured_content=dict(envelope),
            )
            return rendered  # type: ignore[return-value]

    guard.__signature__ = signature.replace(  # type: ignore[attr-defined]
        return_annotation=_declared_with_refusal(returns, fn.__name__)
    )
    return guard
