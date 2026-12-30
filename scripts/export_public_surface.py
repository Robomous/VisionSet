"""Write the committed snapshots of the public SDK, CLI and MCP surfaces.

Each snapshot lists names and shapes only, never prose: the point is that a rename, a removal
or a narrowed type cannot reach a release without the diff showing up in review. The policy
that diff is judged by is `docs/content/compatibility.md`. REST is already pinned by the
generated `openapi.json`.

`mcp_outputs.json` and `cli_json.json` pin the response contracts: every MCP tool's structured
output schema and every `--json` command's document, each with its nested shapes pooled once
under `$defs`. The CLI half is derived from the types in `CLI_JSON`, which names the existing
projection each command prints; a command offering `--json` that is not named there fails
generation.

Usage:

    uv run python scripts/export_public_surface.py            # write the snapshots
    uv run python scripts/export_public_surface.py --check     # fail if any is stale
"""

from __future__ import annotations

import enum
import hashlib
import inspect
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import anyio
import typer
from mcp.client import Client
from pydantic import TypeAdapter

from visionset.cli import _shapes as cli_shapes
from visionset.cli.main import app
from visionset.kernel import error_codes, errors
from visionset.kernel import services as services_package
from visionset.mcp import batches as mcp_batches
from visionset.mcp import inference as mcp_inference
from visionset.mcp import jobs as mcp_jobs
from visionset.mcp import preprocessing as mcp_preprocessing
from visionset.mcp import projects as mcp_projects
from visionset.mcp import schemas as mcp_schemas
from visionset.mcp.main import DESTRUCTIVE_TOOLS, build_server
from visionset.wire import analytics as wire_analytics
from visionset.wire import curation as wire_curation
from visionset.wire import ingest_profile as wire_profile
from visionset.wire import sequence as wire_sequence
from visionset.wire import shapes

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "tests" / "fixtures" / "public_surface"

SURFACES = ("sdk", "cli", "mcp", "mcp_outputs", "cli_json")


def _annotation(value: Any) -> str | None:
    if value is inspect.Parameter.empty:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, type):
        module = value.__module__.replace("pathlib._local", "pathlib")
        return value.__qualname__ if module == "builtins" else f"{module}.{value.__qualname__}"
    return str(value).replace("typing.", "").replace("pathlib._local.", "pathlib.")


def _default(value: Any) -> str | None:
    if value is inspect.Parameter.empty:
        return None
    if isinstance(value, Path):
        return f"Path({value.name!r})"
    text = repr(value)
    if " at 0x" in text:
        return f"<{type(value).__name__}>"
    return text


def _signature(function: Any) -> dict[str, Any]:
    signature = inspect.signature(function)
    return {
        "parameters": [
            {
                "name": parameter.name,
                "kind": parameter.kind.name,
                "annotation": _annotation(parameter.annotation),
                "default": _default(parameter.default),
            }
            for parameter in signature.parameters.values()
        ],
        "returns": _annotation(signature.return_annotation),
    }


def _public_members(cls: type) -> dict[str, Any]:
    members: dict[str, Any] = {}
    for name, member in inspect.getmembers(cls):
        if name.startswith("_"):
            continue
        raw = inspect.getattr_static(cls, name)
        if isinstance(raw, property):
            members[name] = {"kind": "property"}
        elif callable(member) and not isinstance(member, type):
            members[name] = {"kind": "method", **_signature(member)}
    return members


def sdk() -> dict[str, Any]:
    service_classes = {
        name: {
            "bases": [base.__qualname__ for base in cls.__bases__],
            "constructor": _signature(cls),
            "members": _public_members(cls),
        }
        for name in services_package.__all__
        if isinstance(cls := getattr(services_package, name), type)
    }
    constants = {
        name: repr(getattr(services_package, name))
        for name in services_package.__all__
        if isinstance(getattr(services_package, name), str)
    }
    functions = {
        name: _signature(function)
        for name in services_package.__all__
        if inspect.isfunction(function := getattr(services_package, name))
    }
    error_classes = {
        name: [base.__qualname__ for base in cls.__bases__]
        for name, cls in inspect.getmembers(errors, inspect.isclass)
        if cls.__module__ == errors.__name__ and not name.startswith("_")
    }
    codes = {cls.__qualname__: code for cls, code in error_codes.ERROR_CODES.items()}
    return {
        "services": service_classes,
        "service_constants": constants,
        "service_functions": functions,
        "error_classes": error_classes,
        "error_codes": codes,
        "error_code_functions": {
            name: _signature(function)
            for name, function in inspect.getmembers(error_codes, inspect.isfunction)
            if not name.startswith("_") and function.__module__ == error_codes.__name__
        },
    }


PARAMETER_DEFAULTS: dict[str, Any] = {
    "secondary_opts": [],
    "required": False,
    "multiple": False,
    "nargs": 1,
    "envvar": None,
    "is_flag": False,
    "hidden": False,
}
"""A CLI parameter spells out a key only when its value differs from the one here, so an absent
key reads as this default and any change to a value still changes the snapshot."""


def _parameter(parameter: Any) -> dict[str, Any]:
    default = parameter.default
    annotation = parameter.type_descriptor.annotation
    attributes: dict[str, Any] = {
        "secondary_opts": sorted(parameter.secondary_opts),
        "required": parameter.required,
        "multiple": parameter.multiple,
        "nargs": parameter.nargs,
        "envvar": parameter.envvar,
        "is_flag": getattr(parameter, "is_flag", False),
        "hidden": getattr(parameter, "hidden", False),
    }
    entry: dict[str, Any] = {
        "name": parameter.name,
        "kind": parameter.param_type_name,
        "opts": sorted(parameter.opts),
        "type": _annotation(annotation),
        "default": "<callable>" if callable(default) else _default(default),
        **{key: value for key, value in attributes.items() if value != PARAMETER_DEFAULTS[key]},
    }
    if isinstance(annotation, type) and issubclass(annotation, enum.Enum):
        entry["choices"] = sorted(str(member.value) for member in annotation)
    return entry


def cli() -> dict[str, Any]:
    commands: dict[str, Any] = {}

    def walk(command: Any, path: tuple[str, ...]) -> None:
        if path:
            commands[" ".join(path)] = {
                "group": hasattr(command, "commands"),
                "hidden": command.hidden,
                "parameters": sorted(
                    (_parameter(p) for p in command.params), key=lambda p: str(p["name"])
                ),
            }
        for name, child in sorted(getattr(command, "commands", {}).items()):
            walk(child, (*path, name))

    root = typer.main.get_command(app)
    walk(root, ())
    return {
        "root_parameters": sorted(
            (_parameter(p) for p in root.params), key=lambda p: str(p["name"])
        ),
        "commands": commands,
    }


def _tools(allow_destructive: bool) -> dict[str, Any]:
    async def go() -> dict[str, Any]:
        async with Client(build_server(allow_destructive=allow_destructive)) as client:
            return {tool.name: tool for tool in (await client.list_tools()).tools}

    return anyio.run(go)


def mcp() -> dict[str, Any]:
    everything = _tools(True)
    destructive = {function.__name__ for function, _ in DESTRUCTIVE_TOOLS}
    return {
        "tools": {
            name: {
                "destructive": name in destructive,
                "annotations": (
                    tool.annotations.model_dump(mode="json", exclude_none=True)
                    if tool.annotations
                    else None
                ),
                "input_schema": _strip_prose(tool.input_schema),
                "output_fields": _output_fields(tool.output_schema),
            }
            for name, tool in sorted(everything.items())
        }
    }


def _output_fields(schema: Any) -> dict[str, Any] | None:
    """Top-level result keys, beside the inputs; the whole shape is in `mcp_outputs.json`."""
    if not schema:
        return None
    return {
        "properties": sorted(schema.get("properties", {})),
        "required": sorted(schema.get("required", [])),
    }


PROSE = frozenset({"description", "title", "examples", "$comment"})
"""Keywords that only explain: rewording one is not a contract change."""

NAMED_SCHEMAS = frozenset({"properties", "patternProperties", "$defs", "definitions"})
"""Keywords whose value maps a name to a schema: the names are contract, even `description`."""

DATA = frozenset({"default", "const", "enum"})
"""Keywords whose value is an instance, copied verbatim rather than read as a schema."""

UNORDERED = frozenset({"required", "enum", "type", "anyOf", "oneOf", "allOf"})
"""List keywords whose order says nothing, sorted so a reorder is not a diff."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def _normalize(schema: Any, *, ordered: bool = False) -> Any:
    """`schema` without prose; with `ordered=False`, set-like lists are sorted too."""
    if isinstance(schema, list):
        return [_normalize(item, ordered=ordered) for item in schema]
    if not isinstance(schema, dict):
        return schema
    normalized: dict[str, Any] = {}
    for key, value in schema.items():
        if key in PROSE:
            continue
        if key in NAMED_SCHEMAS and isinstance(value, dict):
            item = {name: _normalize(sub, ordered=ordered) for name, sub in value.items()}
        elif key in DATA:
            item = value
        else:
            item = _normalize(value, ordered=ordered)
        if not ordered and key in UNORDERED and isinstance(item, list):
            item = sorted(item, key=_canonical)
        normalized[key] = item
    return normalized


def _strip_prose(schema: Any) -> Any:
    return _normalize(schema, ordered=True)


DEFS = "#/$defs/"


def _renamed(schema: Any, names: dict[str, str]) -> Any:
    if isinstance(schema, list):
        return [_renamed(item, names) for item in schema]
    if not isinstance(schema, dict):
        return schema
    renamed = {key: _renamed(value, names) for key, value in schema.items()}
    ref = renamed.get("$ref")
    if isinstance(ref, str) and ref.startswith(DEFS) and ref[len(DEFS) :] in names:
        renamed["$ref"] = DEFS + names[ref[len(DEFS) :]]
    return renamed


def _pooled(schema: dict[str, Any], pool: dict[str, Any]) -> dict[str, Any]:
    """Move `schema`'s `$defs` into `pool` and return the rest, its refs still resolving.

    A name already pooled with a different shape keeps its name with a content hash appended,
    so two unrelated classes that happen to share a name can never mask each other.
    """
    local: dict[str, Any] = dict(schema.get("$defs", {}))
    rest = {key: value for key, value in schema.items() if key != "$defs"}
    names: dict[str, str] = {
        name: f"{name}~{hashlib.sha256(_canonical(body).encode()).hexdigest()[:8]}"
        for name, body in local.items()
        if name in pool and pool[name] != body
    }
    for name, body in local.items():
        pool.setdefault(names.get(name, name), _renamed(body, names))
    return _renamed(rest, names)


def mcp_outputs() -> dict[str, Any]:
    """Every tool's whole output schema, under both registrations, nested shapes pooled."""
    enabled = _tools(True)
    default = _tools(False)
    pool: dict[str, Any] = {}
    tools: dict[str, Any] = {}
    for name, tool in sorted(enabled.items()):
        entry: dict[str, Any] = {
            "registered_by_default": name in default,
            "result": _pooled(_normalize(tool.output_schema), pool),
        }
        if name in default and _normalize(default[name].output_schema) != _normalize(
            tool.output_schema
        ):
            entry["result_by_default"] = _pooled(_normalize(default[name].output_schema), pool)
        tools[name] = entry
    return {"$defs": dict(sorted(pool.items())), "tools": tools}


@dataclass(frozen=True)
class Unpinned:
    """A `--json` command whose document is deliberately not pinned, and why."""

    kind: Literal["transport", "unstructured", "undeclared"]
    reason: str


@dataclass(frozen=True)
class Reshaped:
    """`base` without the `omit` keys and with `extend`'s added: a projection the CLI trims."""

    base: Any
    omit: tuple[str, ...]
    extend: Any


CLI_JSON: dict[str, Any] = {
    "analytics compare": wire_analytics.AnalyticsComparison,
    "analytics correct": wire_analytics.CreatedCorrections | wire_analytics.CorrectionPlan,
    "analytics metrics": wire_analytics.AnalyticsMetricPage,
    "analytics occurrences": wire_analytics.OccurrenceRefPage,
    "analytics query": wire_analytics.AnalyticsResult,
    "curation view create": wire_curation.CurationViewState,
    "curation view delete": wire_curation.CurationViewDeleted,
    "curation view freeze": wire_curation.CurationViewState,
    "curation view list": wire_curation.CurationViewPage,
    "curation view revise": wire_curation.CurationViewState,
    "curation view run": wire_curation.CurationViewState,
    "curation view show": wire_curation.CurationViewDetail,
    "curation view status": wire_curation.CurationItem,
    "annotation add": shapes.Page[shapes.Annotation],
    "annotation delete": shapes.AnnotationsDeleted,
    "annotation list": shapes.Page[shapes.Annotation],
    "annotation update": shapes.Page[shapes.Annotation],
    "asset batches": shapes.Page[shapes.Batch],
    "asset content": cli_shapes.AssetContentWritten,
    "asset list": shapes.Page[shapes.Asset],
    "asset points": cli_shapes.AssetPointsWritten,
    "asset releases": shapes.Page[shapes.Release],
    "asset show": shapes.Asset,
    "asset thumbnail": cli_shapes.AssetThumbnailWritten,
    "backfill-thumbnails": shapes.ThumbnailBackfill,
    "background-job artifact": cli_shapes.JobArtifactWritten,
    "background-job list": shapes.Page[shapes.BackgroundJob],
    "background-job show": shapes.BackgroundJob,
    "batch add-assets": mcp_batches.BatchMembershipChanged,
    "batch approve": shapes.Batch,
    "batch assets": shapes.Page[shapes.BatchAsset],
    "batch complete": shapes.Batch | cli_shapes.CompletedBatch,
    "batch correct": shapes.Batch,
    "batch create": mcp_batches.BatchWithJobs,
    "batch delete": mcp_batches.BatchDeleted,
    "batch finish": cli_shapes.FinishedBatch,
    "batch list": shapes.Page[shapes.Batch],
    "batch pre-label": Unpinned(
        "undeclared", "cli/batches.py report_wire assembles it from dataclasses; no type yet"
    ),
    "batch profile": wire_profile.IngestBatchProfile,
    "batch promote": shapes.Page[shapes.Asset],
    "batch remove-assets": mcp_batches.BatchMembershipChanged,
    "batch rename": mcp_batches.BatchWithJobs,
    "batch repin": mcp_batches.BatchWithJobs,
    "batch show": mcp_batches.BatchWithJobs,
    "batch start": shapes.Batch,
    "calibration clear": shapes.SourceCalibration | shapes.AssetCalibration,
    "calibration set": shapes.SourceCalibration | shapes.AssetCalibration,
    "calibration show": shapes.SourceCalibration | shapes.AssetCalibration,
    "dataset annotations": shapes.Page[shapes.Annotation],
    "dataset assets": shapes.Page[shapes.DatasetAsset],
    "dataset changes": shapes.Page[shapes.DatasetChange],
    "dataset embeddings": shapes.EmbeddingEvidence,
    "dataset analytics-refresh": shapes.AnalyticsRefreshStatus,
    "dataset image-measurements": shapes.ImageMeasurementStatus,
    "dataset image-signals": shapes.ImageSignalReport,
    "dataset measure-images": shapes.ImageMeasurementRun,
    "dataset refresh-analytics": shapes.AnalyticsRefreshRun,
    "dataset outliers": shapes.EmbeddingOutlierReport,
    "dataset representativeness": shapes.EmbeddingRepresentativenessReport,
    "dataset quality": shapes.QualityReport,
    "dataset remove-asset": shapes.DatasetAssetRemoval,
    "dataset projection": shapes.EmbeddingProjectionReport,
    "dataset subset": shapes.EmbeddingSubsetReport,
    "dataset missing-annotations": shapes.MissingAnnotationReport,
    "dataset review-queue": shapes.ReviewQueue,
    "dataset compare-vectors": shapes.VectorComparisonRun,
    "dataset suspect-annotations": shapes.SuspectAnnotationReport,
    "dataset vector-comparison": shapes.VectorComparisonStatus,
    "dataset show": shapes.Dataset,
    "dataset stats": shapes.DatasetStats,
    "depth clear": shapes.DepthRemoval,
    "depth estimate": shapes.DepthAttachment,
    "depth export": shapes.AssetDepth,
    "depth set": shapes.DepthAttachment,
    "depth show": shapes.AssetDepth,
    "embed list": shapes.EmbeddingList,
    "embed run": shapes.EmbeddingRun,
    "embed near-duplicates": shapes.NearDuplicates,
    "embed search": shapes.SimilaritySearch,
    "export": shapes.ExportResult | shapes.ExportCompatibility,
    "format list": shapes.Page[shapes.ExportFormat],
    "format matrix": shapes.FormatMatrix,
    "geometry list": shapes.Page[mcp_schemas.Geometry],
    "import": shapes.ImportRun | shapes.ImportPlan,
    "inference accept": shapes.ProposalAcceptance,
    "inference check-integrity": mcp_inference.IntegrityCounts,
    "inference create": shapes.Connection,
    "inference delete": mcp_inference.ConnectionDeleted,
    "inference download": shapes.Connection,
    "inference list": shapes.Page[shapes.Connection],
    "inference plan": shapes.PreLabelPlan,
    "inference propose": shapes.ProposalSet,
    "inference pipeline validate": shapes.PipelineValidation,
    "inference providers": shapes.ProviderListing,
    "inference show": shapes.Connection,
    "inference size": shapes.DownloadSize,
    "inference test-endpoint": shapes.Connection,
    "inference update": shapes.Connection,
    "ingest": shapes.IngestOutcome | shapes.VideoIngest | shapes.Batch,
    "job abandon-pre-label": shapes.Job,
    "job assign": shapes.Job,
    "job cancel-pre-label": shapes.Job,
    "job complete": shapes.Job,
    "job confirm-pre-labeled": shapes.PreLabelConfirmation,
    "job list": shapes.Page[shapes.Job],
    "job mark": shapes.AssetProgress,
    "job next": shapes.Page[shapes.Asset],
    "job pre-label": Unpinned(
        "undeclared", "cli/batches.py report_wire assembles it from dataclasses; no type yet"
    ),
    "job progress": shapes.ProgressCounts,
    "job show": mcp_jobs.JobDetail,
    "job start": shapes.Job,
    "project create": shapes.Project,
    "project dataset": shapes.Dataset,
    "project delete": mcp_projects.ProjectDeleted,
    "project list": shapes.Page[shapes.ProjectListItem],
    "project pre-label": Unpinned(
        "undeclared", "cli/batches.py report_wire assembles it from dataclasses; no type yet"
    ),
    "project progress": shapes.ProgressCounts,
    "project show": shapes.Project,
    "project stats": shapes.ProjectStats,
    "project update": shapes.Project,
    "recipe assess": shapes.RecipeAssessment,
    "recipe create": shapes.PreprocessingRecipe,
    "recipe delete": mcp_preprocessing.RecipeDeleted,
    "recipe list": shapes.Page[shapes.PreprocessingRecipe],
    "recipe operations": shapes.Page[shapes.AugmentOperation],
    "recipe presets": shapes.Page[shapes.RecipePreset],
    "recipe preview": Reshaped(
        shapes.PreprocessingPreview, omit=("image_base64",), extend=cli_shapes.FileWritten
    ),
    "recipe replay": shapes.ExportReplay,
    "recipe show": shapes.PreprocessingRecipe,
    "recipe update": shapes.PreprocessingRecipe,
    "release assignment": shapes.SplitAssignment,
    "release list": shapes.Page[shapes.Release],
    "release manifest": Unpinned(
        "transport", "the frozen manifest's own bytes; --json only shapes a refusal"
    ),
    "release publish": shapes.Release,
    "release quality": shapes.QualityReport,
    "release show": shapes.Release,
    "release split-leakage": shapes.SplitLeakage,
    "release split-preview": shapes.SplitPreview,
    "release split-preview-members": shapes.SplitPreviewMemberPage,
    "release split-report": shapes.SplitReport,
    "release verify": shapes.ReleaseVerification,
    "schema apply": shapes.SchemaPublication,
    "schema blocking-assets": shapes.Page[shapes.BlockingAsset],
    "schema compare": shapes.SchemaDiff,
    "schema draft clear": cli_shapes.SchemaDraftCleared,
    "schema draft publish": shapes.SchemaPublication,
    "schema draft set": shapes.SchemaDraft,
    "schema draft show": shapes.SchemaDraft,
    "schema list": shapes.Page[shapes.SchemaVersion],
    "schema preview": shapes.SchemaChangePreview,
    "schema show": shapes.SchemaVersion,
    "sequence accept": shapes.ProposalAcceptance,
    "sequence cancel": wire_sequence.SequenceRunShape,
    "sequence propose": wire_sequence.SequenceRunShape,
    "sequence refresh": wire_sequence.SequenceRunShape,
    "sequence review": wire_sequence.SequenceReview,
    "sequence show": wire_sequence.SequenceRunShape,
    "settings": shapes.WorkspaceSettings,
    "source ingest-inputs": wire_profile.IngestInputPage,
    "source ingest-profile": wire_profile.IngestAttemptProfile,
    "source list": shapes.Page[shapes.Source],
    "source show": shapes.Source,
    "target list": shapes.Page[shapes.ExportTarget],
    "token create": cli_shapes.IssuedToken,
    "token list": shapes.Page[shapes.Token],
    "track accept-proposals": shapes.TrackProposalAcceptance,
    "track create": shapes.Track,
    "track delete": shapes.TrackDeletion,
    "track list": shapes.Page[shapes.Track],
    "track merge": shapes.Track,
    "track observe": shapes.Track,
    "track occurrences": shapes.Page[shapes.FrameOccurrence],
    "track proposals": shapes.TrackProposalRun,
    "track propose": shapes.TrackProposalRun,
    "track set-class": shapes.Track,
    "track show": shapes.Track,
    "track split": shapes.TrackSplit,
    "track start": shapes.Track,
    "track status": shapes.TrackStatus,
    "track unobserve": shapes.Track,
    "workspace backup": shapes.BackupSummary,
    "workspace check": shapes.WorkspaceCheck,
    "workspace recover": shapes.RecoverySummary,
    "workspace restore": shapes.RestoreSummary,
    "workspace verify": shapes.WorkspaceVerification,
}
"""Each command offering `--json`, and the existing type its document is, or why it has none.

A type here is the projection's own declaration (`visionset.wire.shapes`, an MCP tool's result
type, or `visionset.cli._shapes`), never a copy of its fields: the pinned contract is derived
from it. A command added with `--json` must be added here, or generation fails.
"""

CLI_REFUSAL = cli_shapes.Refusal


class UnaccountedCommands(Exception):
    """A `--json` command missing from `CLI_JSON`, or an entry naming no such command."""


def json_commands() -> list[str]:
    """Every command path that offers `--json`, walked from the live Typer tree."""
    found: list[str] = []

    def walk(command: Any, path: tuple[str, ...]) -> None:
        if path and any("--json" in getattr(p, "opts", ()) for p in command.params):
            found.append(" ".join(path))
        for name, child in sorted(getattr(command, "commands", {}).items()):
            walk(child, (*path, name))

    walk(typer.main.get_command(app), ())
    return found


def _reshaped(shape: Reshaped, schemas: dict[Any, Any], defs: dict[str, Any]) -> dict[str, Any]:
    def resolved(schema: dict[str, Any]) -> dict[str, Any]:
        ref = schema.get("$ref")
        return defs[ref[len(DEFS) :]] if ref else schema

    base = resolved(schemas[shape.base])
    extend = resolved(schemas[shape.extend])
    properties = {
        name: value for name, value in base["properties"].items() if name not in shape.omit
    }
    properties.update(extend["properties"])
    required = [name for name in base.get("required", []) if name not in shape.omit]
    return {
        "additionalProperties": False,
        "properties": properties,
        "required": [*required, *extend.get("required", [])],
        "type": "object",
    }


def cli_json() -> dict[str, Any]:
    """Every `--json` document's contract, derived from the types `CLI_JSON` names."""
    offered = set(json_commands())
    missing = sorted(offered - set(CLI_JSON))
    stray = sorted(set(CLI_JSON) - offered)
    if missing or stray:
        raise UnaccountedCommands(
            f"--json commands missing from CLI_JSON: {missing}; entries naming no such "
            f"command: {stray}. Name the projection each one prints in "
            "scripts/export_public_surface.py, or classify it with Unpinned and a reason."
        )
    types = {CLI_REFUSAL}
    for shape in CLI_JSON.values():
        if isinstance(shape, Reshaped):
            types |= {shape.base, shape.extend}
        elif not isinstance(shape, Unpinned):
            types.add(shape)
    ordered = sorted(types, key=repr)
    generated, definitions = TypeAdapter.json_schemas(
        [(index, "serialization", TypeAdapter(shape)) for index, shape in enumerate(ordered)],
        ref_template=DEFS + "{model}",
    )
    schemas = {shape: generated[(index, "serialization")] for index, shape in enumerate(ordered)}
    defs = definitions.get("$defs", {})
    commands: dict[str, Any] = {}
    for name, shape in sorted(CLI_JSON.items()):
        if isinstance(shape, Unpinned):
            commands[name] = {"unpinned": shape.kind, "reason": shape.reason}
        elif isinstance(shape, Reshaped):
            commands[name] = {"result": _normalize(_reshaped(shape, schemas, defs))}
        else:
            commands[name] = {"result": _normalize(schemas[shape])}
    return {
        "$defs": {name: _normalize(body) for name, body in sorted(defs.items())},
        "refusal": _normalize(schemas[CLI_REFUSAL]),
        "commands": commands,
    }


EXPANDED_DEPTH = {"sdk": 4, "cli": 2, "mcp": 2, "mcp_outputs": 2, "cli_json": 2}


def _dump(value: Any, depth: int, indent: int = 0) -> str:
    """Pretty-print down to `depth`, then one line per value, so a diff names what changed."""
    if depth == 0 or not isinstance(value, dict | list) or not value:
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    pad = "  " * (indent + 1)
    if isinstance(value, dict):
        rows = [
            f"{pad}{json.dumps(key, ensure_ascii=False)}: {_dump(item, depth - 1, indent + 1)}"
            for key, item in sorted(value.items())
        ]
        return "{\n" + ",\n".join(rows) + f"\n{'  ' * indent}}}"
    rows = [f"{pad}{_dump(item, depth - 1, indent + 1)}" for item in value]
    return "[\n" + ",\n".join(rows) + f"\n{'  ' * indent}]"


def render(surface: str) -> str:
    snapshot = {
        "sdk": sdk,
        "cli": cli,
        "mcp": mcp,
        "mcp_outputs": mcp_outputs,
        "cli_json": cli_json,
    }[surface]()
    return _dump(snapshot, EXPANDED_DEPTH[surface]) + "\n"


def main(argv: list[str]) -> int:
    check = "--check" in argv
    stale = []
    for surface in SURFACES:
        path = OUTPUT_DIR / f"{surface}.json"
        try:
            rendered = render(surface)
        except UnaccountedCommands as exc:
            print(exc, file=sys.stderr)
            return 1
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != rendered:
                stale.append(path.relative_to(REPO_ROOT))
        else:
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            path.write_text(rendered, encoding="utf-8")
            print(f"wrote {path.relative_to(REPO_ROOT)}")
    if stale:
        print(
            f"stale: {', '.join(map(str, stale))} - run "
            "`uv run python scripts/export_public_surface.py` and commit the result.",
            file=sys.stderr,
        )
        return 1
    if check:
        print("the public surface snapshots match.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
