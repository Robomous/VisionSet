# usage: from visionset.cli._errors import domain_errors
"""What a kernel refusal looks like at a terminal: one sentence, and an exit code.

The CLI's half of the contract ``server/errors.py`` keeps over HTTP, and
deliberately much smaller. A REST client branches on a machine-readable ``code``
because it is a program; a shell branches on zero versus non-zero, and a person
reads the sentence. So there is **one** non-zero code for the whole
``VisionSetError`` family rather than a table mapping each error to its own — a
second public contract to keep in sync with ``ERROR_RULES`` for a distinction no
caller makes. If a command ever needs "not found" told apart from "refused" by
exit status, the table goes here, beside the constant.

Three exit codes, and no others:

=====  =========================================================================
    0  the command did what it said
    1  a ``VisionSetError``, or any other failure — one sentence on stderr, no traceback
    2  a usage error, raised and formatted by Click itself
=====  =========================================================================

**The sentence never goes to stdout.** Stdout is the command's *output* — the
secret from ``token create``, the rows from ``token list`` — so that redirecting
it captures data and nothing else. The one exception is the data a refusal *is*:
under ``--json``, stdout carries ``{"error": {"code", "message", "detail"}}``,
with the code and detail REST answers for the same refusal, so a program
branches on the code without parsing stderr.
"""

from __future__ import annotations

import os
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Final

import typer
from pydantic import ValidationError

from visionset.cli._output import document, json_requested
from visionset.cli._shapes import Refusal
from visionset.kernel import (
    DepthWouldReplaceSupplied,
    DestructiveSchemaChange,
    ExportBudgetExceeded,
    ExportDestinationNotEmpty,
    ExportTargetNotFound,
    ImportNotConsented,
    InferenceConnectionNotSetUp,
    InferenceDeviceUnavailable,
    InferenceSecurityRestricted,
    LossyExportNotConsented,
    NotAWorkspace,
    ReleaseContentWouldViolateSchema,
    ReleaseHasDeletedLabels,
    ReleaseHasUnreviewedWork,
    SchemaChangeWouldOrphan,
    VisionSetError,
)
from visionset.kernel.error_codes import (
    VALIDATION_ERROR,
    error_code,
    error_detail,
    unexpected_error,
)
from visionset.kernel.services import WORKSPACE_ENV_VAR

DEBUG_ENV_VAR: Final = "VISIONSET_DEBUG"
"""Set to anything non-empty to also print an unexpected failure's traceback."""

EXIT_DOMAIN_ERROR: Final = 1
"""Every ``VisionSetError``. See the module docstring for why it is not a table."""

EXIT_ANSWER_IS_NO: Final = 1
"""A command that asked a question and got "no" — ``release verify`` on damage.

The **same number** as ``EXIT_DOMAIN_ERROR``, and named separately so that the
second meaning is written down rather than inferred from a literal. This is
``grep``'s and ``diff``'s convention, and it is the only way a script can branch
on the answer without grepping the output — which is exactly the coupling
``--json`` exists to avoid. It does not stretch the contract: such a command
still prints one sentence on stderr and no traceback, which is what code 1 has
always described.

Merging the two constants would lose the distinction the day a caller wants
"could not check" told apart from "checked, and it is broken"; splitting the
*values* would mean a shell had to learn a table to answer "did that work?".
"""

_HINTS: Final[dict[type[BaseException], str]] = {
    # The kernel's sentence ends in "use WorkspaceService.init to create one",
    # which is a Python API a person at a terminal has no way to call. Rewriting
    # it in the kernel would bend a domain message toward one surface; a second
    # line here is the surface adding its own remedy, which is what a surface is
    # for.
    NotAWorkspace: f"Point at one with --workspace, or set {WORKSPACE_ENV_VAR}.",
    # `_terminal_wording` rewrites the kernel's "allow_lossy" in the sentence; this
    # names the one command that answers the question the refusal raises and the
    # message cannot: the refusal carries the report, and nothing on stderr prints it.
    LossyExportNotConsented: ("Run with --check to see exactly what it costs, class by class."),
    ReleaseHasUnreviewedWork: (
        "Finish the open batch (`visionset batch finish`) and promote it, or leave it "
        "untouched, then publish again. An asset that lost its labels in a batch that then "
        "skipped it or was deleted needs a new correction that marks it annotated or labels "
        "it again. To snapshot the unreviewed work as it stands, "
        "re-run with --allow-unreviewed."
    ),
    # The neighbouring refusal's flag does not reach this one, and without a line
    # saying so `--allow-unreviewed` reads as the obvious next thing to try.
    ReleaseHasDeletedLabels: (
        "There is no flag for this one. Mark the asset annotated and finish the open batch "
        "(`visionset batch finish`) to confirm the deletion, label the asset again, "
        "or remove it from the dataset."
    ),
    DepthWouldReplaceSupplied: (
        "Keep the supplied map, or re-run with --replace-supplied to replace it with the estimate."
    ),
    ImportNotConsented: (
        "Re-run with --dry-run to see exactly what would be dropped, then add "
        "--consent-lossy KIND for each kind you accept."
    ),
    # The kernel's sentence says "pass allow_destructive=True", which is the
    # *service* keyword — a person at a terminal types `--allow-destructive`, and
    # no amount of reading the message tells them so. `LossyExportNotConsented`
    # exactly, one refusal over.
    DestructiveSchemaChange: (
        "Re-run with --allow-destructive if narrowing the schema is what you meant."
    ),
    # The opposite hint, and the reason it is worth its own entry: this refusal
    # has **no** flag. Without a line saying so, the neighbouring
    # `--allow-destructive` reads as the obvious next thing to try — and it is
    # precisely the loop `SchemaChangeWouldOrphan` is declared outside
    # `DestructiveSchemaChange`'s hierarchy to prevent. The message already names
    # the classes and their counts; what it cannot say is that there is nothing
    # to pass.
    SchemaChangeWouldOrphan: (
        "There is no flag for this one. Delete or relabel those annotations "
        "first, or keep the class and change something else."
    ),
    # The commonest slip is a layout (a format) given as a target, which names a
    # trainer such as `yolo11`. The kernel's sentence lists the installed targets
    # but cannot know which layout the caller meant.
    ExportTargetNotFound: (
        "A target names a trainer (see `visionset target list`); a file layout such as "
        "`ultralytics` is a format - use --format ultralytics."
    ),
    ReleaseContentWouldViolateSchema: (
        "Reconcile the annotations or restore a compatible active schema."
    ),
    ExportBudgetExceeded: (
        "Lower variants_per_asset in the recipe, or raise VISIONSET_EXPORT_MAX_FILES "
        "or VISIONSET_EXPORT_MAX_BYTES."
    ),
    ExportDestinationNotEmpty: (
        "Choose an empty --out, or re-run with --allow-non-empty to write beside what is there."
    ),
    # The kernel's sentence names the action in REST's vocabulary
    # (`download_weights`, `test_endpoint`); a terminal types a command, and the
    # two kinds of connection have different ones.
    InferenceDeviceUnavailable: (
        "Change it with `visionset inference update <connection> --device cpu --precision "
        "fp32`, or run it where that device exists."
    ),
    InferenceSecurityRestricted: (
        "Create an http connection instead (`visionset inference create --type http`), "
        "or label manually."
    ),
    InferenceConnectionNotSetUp: (
        "Run `visionset inference download <connection>` for a local connection, "
        "or `visionset inference test-endpoint <connection>` for an http one."
    ),
}
"""A remedy a *terminal* can act on, printed under the error's own sentence.

Walked by MRO, like ``server/errors.py`` walks ``ERROR_RULES``, so a subclass
inherits its nearest ancestor's hint. Sparse on purpose: most kernel messages
already carry their own remedy, and a hint that restates the message is noise.
"""


_SHOWN_PROBLEMS: Final = 5


def validation_summary(exc: ValidationError, *, prefix: str = "") -> str:
    """A pydantic refusal as a sentence a person can act on: ``field.path: what is wrong``.

    Never pydantic's own rendering, which ends in a documentation URL and a
    ``[type=...]`` tag, and never without the field: ``Field required`` says
    nothing about which. Capped, so a spec wrong in forty places is not forty lines.
    """
    problems = []
    for error in exc.errors():
        where = ".".join(str(part) for part in error["loc"])
        what = str(error["msg"]).removeprefix("Value error, ")
        problems.append(f"{prefix}{where}: {what}" if where else what)
    shown = "; ".join(problems[:_SHOWN_PROBLEMS])
    extra = len(problems) - _SHOWN_PROBLEMS
    return f"{shown} (and {extra} more)" if extra > 0 else shown


_TERMINAL_WORDING: Final[tuple[tuple[type[BaseException], str, str], ...]] = (
    (LossyExportNotConsented, "re-run with allow_lossy", "re-run with --allow-lossy"),
    (DepthWouldReplaceSupplied, "pass replace_supplied", "pass --replace-supplied"),
)


def _terminal_wording(exc: VisionSetError) -> str:
    """The kernel's sentence with service parameter names spelled as CLI flags.

    Only the line printed for a person; the ``--json`` document keeps the
    kernel's message, which is the one REST and MCP carry.
    """
    message = str(exc)
    for cls, service, flag in _TERMINAL_WORDING:
        if isinstance(exc, cls):
            message = message.replace(service, flag)
    return message


_SAFETENSORS_HINT: Final = (
    "This model revision is refused, not the machine: other local models can still run. "
    "Choose a revision that publishes model.safetensors (`visionset inference size <model> "
    "--revision <rev>` checks one), a different model, or an http connection "
    "(`visionset inference create --type http`)."
)


def _hint_for(exc: VisionSetError) -> str | None:
    if isinstance(exc, InferenceSecurityRestricted) and (exc.details or {}).get("reason") == (
        "safetensors_required"
    ):
        return _SAFETENSORS_HINT
    for cls in type(exc).__mro__:
        hint = _HINTS.get(cls)
        if hint is not None:
            return hint
    return None


@contextmanager
def domain_errors() -> Iterator[None]:
    """Turn any kernel refusal into a readable line and a non-zero exit.

    Under ``--json`` the refusal is also printed as a JSON document on stdout.

    ``typer.Exit`` rather than ``sys.exit``: Click catches it and ``CliRunner``
    records it as ``result.exit_code``, which is what makes the exit status
    assertable from a test instead of only from a subprocess.

    **Only ``VisionSetError`` is caught here.** Anything else reaches
    :func:`unexpected_failure`, which the root group calls for every command.
    """
    try:
        yield
    except VisionSetError as exc:
        _report(error_code(exc), str(exc), error_detail(exc), shown=_terminal_wording(exc))
        hint = _hint_for(exc)
        if hint is not None:
            typer.echo(hint, err=True)
        raise typer.Exit(code=EXIT_DOMAIN_ERROR) from exc


def refused_input(message: str) -> typer.Exit:
    """A value the domain refused, reported as REST and MCP report it.

    Exit 1 and ``VALIDATION_ERROR`` under ``--json``, where option syntax Click
    cannot parse is exit 2. The caller raises the result.
    """
    _report(VALIDATION_ERROR, message, None)
    return typer.Exit(code=EXIT_DOMAIN_ERROR)


def unexpected_failure(exc: Exception) -> typer.Exit:
    """Report an exception outside ``VisionSetError`` the way a refusal is reported.

    No traceback: it names the install's own paths and, for a person at a
    terminal, says less than the sentence does. The sentence never repeats
    ``str(exc)``, for the reason ``unexpected_error`` gives. With
    ``VISIONSET_DEBUG`` set, the traceback goes to stderr as well, ahead of the
    sentence; stdout and the exit code do not change.
    """
    code, message = unexpected_error(exc)
    if os.environ.get(DEBUG_ENV_VAR):
        typer.echo("".join(traceback.format_exception(exc)).rstrip(), err=True)
    _report(code, message, None)
    return typer.Exit(code=EXIT_DOMAIN_ERROR)


def _report(
    code: str | None,
    message: str,
    detail: dict[str, Any] | None,
    *,
    shown: str | None = None,
) -> None:
    if json_requested():
        refusal: Refusal = {"error": {"code": code, "message": message, "detail": detail}}
        document(refusal)
    typer.secho(f"Error: {shown or message}", err=True, fg=typer.colors.RED)
