"""MCP server over stdio. Run with: ``visionset mcp``, or ``python -m visionset.mcp.main``.

The fourth client of the kernel SDK, beside the REST API, the CLI and the SDK
itself. Every tool is a thin mapping onto one or two service calls; nothing is
decided here that the kernel has not already decided.

**These tools, out of fifty candidates.** Every REST capability was evaluated for
the MCP tool it implied, and *evaluated* is not *implemented*: tool-selection
accuracy degrades with count, so a tool ships only when an agent has a reason to
reach for it that no neighbouring tool already covers. What folded, what was
dropped and why is argued in ``docs/content/mcp.md`` and in each module's own docstring.

**Registration is this table, not a decorator at each definition site.** The CLI's
rule, for the CLI's reason: ``@server.tool()`` inside ``projects.py`` would make
that module import this one, which imports it. Doing it here also puts every
shipped tool on one screen, and gives the three cross-cutting decisions exactly
one place to live —

* ``guarded`` wraps every body, so a failure in the body arrives as the error
  envelope rather than as MCPServer's bare ``Error executing tool <name>``. A
  result that breaks its own output schema fails after ``guarded`` returns, and
  does arrive as that bare error;
* ``inspect.cleandoc`` is passed as ``description=`` because MCPServer otherwise
  ships ``__doc__`` **raw** — indentation and all — into the listing an agent
  reads;
* ``ToolAnnotations`` says whether a tool reads or writes. They are *hints* and
  enforce nothing; ``confirm`` is what enforces. So
  ``tests/mcp/test_registration.py`` asserts the two agree rather than trusting
  that they do.

A duplicate name would not raise: MCPServer logs a warning and silently discards
the second registration. That same test asserts the server lists exactly as many
tools as this table holds.

**No ``from __future__ import annotations`` here**, and it is not an oversight.
That import binds the name ``annotations`` to a ``__future__._Feature``, which
``from visionset.mcp import annotations`` below would then shadow — reported by
mypy as an incompatible import, exactly as it was for ``server/routes``. Nothing
in this module needs deferred evaluation.
"""

import inspect
from collections.abc import Callable, Iterator
from typing import Any, Final

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from visionset import __version__
from visionset.kernel.domain import IMPLEMENTED_GEOMETRIES, GeometryType
from visionset.mcp import (
    analytics,
    annotations,
    assets,
    backups,
    batches,
    calibration,
    curation,
    datasets,
    depth,
    embeddings,
    formats,
    imports,
    inference,
    jobs,
    preprocessing,
    projects,
    releases,
    schemas,
    sequences,
    settings,
    sources,
    tracks,
    workspaces,
)
from visionset.mcp._errors import guarded
from visionset.mcp._guide import INSTRUCTIONS, WORKFLOW, WORKFLOW_URI
from visionset.mcp._surface import ALLOW_DESTRUCTIVE_ENV as ALLOW_DESTRUCTIVE_ENV
from visionset.mcp._surface import destructive_tools_allowed
from visionset.mcp._topics import TOPICS

READS: Final = ToolAnnotations(read_only_hint=True)
"""Reads rows and changes nothing."""

WRITES: Final = ToolAnnotations(read_only_hint=False, destructive_hint=False)
"""Changes state, but only ever adds to it or advances it."""

DESTROYS: Final = ToolAnnotations(read_only_hint=False, destructive_hint=True)
"""Removes something that cannot be recovered. Carries ``confirm``."""

TOOLS: Final[tuple[tuple[Callable[..., Any], ToolAnnotations], ...]] = (
    # Registration is in cycle order — make a project, give it a schema, put
    # images in it, work through them, promote, publish, export — because that is
    # the order an agent meets them in, and a listing that reads as the workflow
    # is one a model can plan against.
    (projects.create_project, WRITES),
    (projects.list_projects, READS),
    (projects.get_project, READS),
    (projects.update_project, WRITES),
    (schemas.get_schema, READS),
    (schemas.compare_schema_versions, READS),
    (schemas.preview_schema_change, READS),
    (schemas.list_blocking_assets, READS),
    (schemas.list_geometries, READS),
    (schemas.create_schema_version, WRITES),
    (schemas.get_schema_draft, READS),
    (schemas.set_schema_draft, WRITES),
    (schemas.publish_schema_draft, WRITES),
    # WRITES, not DESTROYS, and the line is the one `DESTRUCTIVE_TOOLS` already
    # draws: that tier is for destroying a batch or a project, is registered only
    # on request, and carries `confirm`. A draft is unpublished by definition and
    # discarding one is the counterpart of a browser Cancel. The tool's own
    # description is where the caller is told it destroys shared work.
    (schemas.clear_schema_draft, WRITES),
    (sources.ingest, WRITES),
    (sources.list_sources, READS),
    (sources.get_ingest_profile, READS),
    (sources.list_ingest_inputs, READS),
    (sources.backfill_thumbnails, WRITES),
    (imports.inspect_import, READS),
    (imports.import_dataset, WRITES),
    (batches.list_batches, READS),
    (batches.get_batch, READS),
    (batches.get_batch_profile, READS),
    (batches.approve_batch, WRITES),
    (batches.start_batch, WRITES),
    (batches.get_pre_label_plan, READS),
    (batches.pre_label_batch, WRITES),
    (batches.pre_label_project, WRITES),
    (jobs.pre_label_job, WRITES),
    (jobs.cancel_pre_label, WRITES),
    (jobs.validate_pipeline, READS),
    (jobs.propose_annotations, READS),
    (jobs.accept_proposals, WRITES),
    (batches.repin_batch, WRITES),
    (batches.list_batch_assets, READS),
    (batches.create_batch, WRITES),
    # WRITES, not DESTROYS: removing membership destroys nothing — the asset
    # stays in its project and in every other batch. The two DESTROYS live in
    # `DESTRUCTIVE_TOOLS` and are not registered by default at all.
    (batches.add_batch_assets, WRITES),
    (batches.remove_batch_assets, WRITES),
    (batches.rename_batch, WRITES),
    (jobs.get_job, READS),
    (jobs.next_pending_assets, READS),
    (assets.list_project_assets, READS),
    (assets.get_asset, READS),
    (assets.get_asset_image, READS),
    (assets.get_asset_points, READS),
    (assets.list_asset_batches, READS),
    (calibration.get_calibration, READS),
    (calibration.set_calibration, WRITES),
    # WRITES, not DESTROYS: it is refused while a label depends on it, and the
    # value it removes is one an agent can state again.
    (calibration.clear_calibration, WRITES),
    (depth.get_depth, READS),
    (depth.set_depth, WRITES),
    (depth.estimate_depth, WRITES),
    # WRITES, not DESTROYS, on `delete_annotations`' terms: the map is measured
    # data the caller supplied, and a release keeps the copy it froze.
    (depth.clear_depth, WRITES),
    (embeddings.embed_assets, WRITES),
    (embeddings.embed_confirmed_regions, WRITES),
    (embeddings.list_asset_embeddings, READS),
    (embeddings.get_embedding_evidence, READS),
    (embeddings.get_embedding_outliers, READS),
    (embeddings.get_embedding_representativeness, READS),
    (embeddings.get_embedding_subset, READS),
    (embeddings.search_similar, READS),
    (embeddings.find_near_duplicates, READS),
    (embeddings.get_embedding_projection, READS),
    (embeddings.find_split_leakage, READS),
    (annotations.list_asset_annotations, READS),
    (annotations.add_annotations, WRITES),
    (annotations.update_annotations, WRITES),
    (annotations.delete_annotations, WRITES),
    # Beside the annotations they follow: a track observes annotations already drawn.
    (tracks.list_frame_occurrences, READS),
    (tracks.list_asset_occurrences, READS),
    (tracks.list_tracks, READS),
    (tracks.get_track, READS),
    (tracks.get_track_status, READS),
    (tracks.propose_tracks, WRITES),
    (tracks.get_track_proposals, READS),
    (tracks.accept_track_proposals, WRITES),
    (sequences.propose_sequence, WRITES),
    (sequences.refresh_sequence_proposals, WRITES),
    (sequences.get_sequence_run, READS),
    (sequences.review_sequence_proposals, READS),
    (sequences.accept_sequence_proposals, WRITES),
    (tracks.create_track, WRITES),
    (tracks.start_track, WRITES),
    (tracks.observe_track, WRITES),
    (tracks.unobserve_track, WRITES),
    (tracks.unobserve_tracks, WRITES),
    (tracks.set_track_class, WRITES),
    (tracks.merge_tracks, WRITES),
    (tracks.split_track, WRITES),
    # WRITES, not DESTROYS, on `delete_annotations`' terms: no `confirm`, the
    # job write gate is the guard.
    (tracks.delete_track, WRITES),
    (jobs.set_asset_progress, WRITES),
    (jobs.confirm_pre_labeled, WRITES),
    (jobs.complete_job, WRITES),
    (batches.complete_batch, WRITES),
    (batches.finish_batch, WRITES),
    (batches.promote_batch, WRITES),
    (batches.create_correction_batch, WRITES),
    (datasets.dataset_stats, READS),
    (datasets.list_dataset_changes, READS),
    (datasets.get_image_signals, READS),
    (datasets.get_image_measurements, READS),
    (datasets.measure_images, WRITES),
    (datasets.get_analytics_refresh, READS),
    (datasets.refresh_analytics, WRITES),
    (datasets.get_suspect_annotations, READS),
    (datasets.get_missing_annotations, READS),
    (datasets.get_review_queue, READS),
    (analytics.list_analytics_metrics, READS),
    (analytics.query_analytics, READS),
    (analytics.compare_analytics, READS),
    (analytics.get_vector_comparison, READS),
    (analytics.compare_vectors, WRITES),
    (analytics.list_selection_occurrences, READS),
    (analytics.get_selection_correction_plan, READS),
    (analytics.create_selection_corrections, WRITES),
    (curation.list_curation_views, READS),
    (curation.get_curation_view, READS),
    (curation.create_curation_view, WRITES),
    (curation.revise_curation_view, WRITES),
    (curation.run_curation_view, WRITES),
    (curation.freeze_curation_view, WRITES),
    (curation.set_curation_item_status, WRITES),
    (releases.publish_release, WRITES),
    (releases.list_releases, READS),
    (releases.list_release_assets, READS),
    (releases.list_asset_releases, READS),
    (releases.verify_release, READS),
    (releases.get_split_report, READS),
    (releases.preview_split, READS),
    (releases.list_split_preview_members, READS),
    (releases.get_quality_report, READS),
    (formats.list_formats, READS),
    (formats.list_export_targets, READS),
    (formats.format_matrix, READS),
    (releases.check_export, READS),
    (releases.assess_recipe, READS),
    (releases.replay_export_report, READS),
    (releases.export_release, WRITES),
    (preprocessing.list_augmentation_operations, READS),
    (preprocessing.list_recipe_presets, READS),
    (preprocessing.list_preprocessing_recipes, READS),
    (preprocessing.get_preprocessing_recipe, READS),
    (preprocessing.create_preprocessing_recipe, WRITES),
    (preprocessing.update_preprocessing_recipe, WRITES),
    # After the cycle, not in it: connections are workspace configuration —
    # every project shares them — so they read as the appendix rather than as a
    # rung. Within the group, the order is the setup journey: see what is
    # configured, price a download, configure, fetch, verify, ask the endpoint,
    # edit.
    (inference.list_inference_connections, READS),
    (inference.get_inference_connection, READS),
    (inference.list_providers, READS),
    (inference.model_download_size, READS),
    (inference.create_inference_connection, WRITES),
    (inference.download_connection_weights, WRITES),
    # WRITES, not READS: a check that finds damage records the verdict and
    # stands the connection back to not_set_up.
    (inference.check_connection_integrity, WRITES),
    (inference.test_inference_connection, WRITES),
    (inference.update_inference_connection, WRITES),
    (settings.get_workspace_settings, READS),
    # WRITES, not DESTROYS: a restore writes only into a fresh directory, so it
    # cannot overwrite anything; a backup writes outside the workspace.
    (backups.backup_workspace, WRITES),
    (backups.verify_workspace, READS),
    (backups.restore_workspace, WRITES),
    # Last: it is the way out of a state the rest of the listing cannot work in, not a rung
    # of the cycle. Adds a workspace where there is none; changes nothing else.
    (workspaces.init_workspace, WRITES),
)
"""Every tool this server always offers, with what it does to the workspace.

``delete_annotations`` and ``delete_track`` are ``WRITES`` rather than
``DESTROYS``, on purpose: they take no ``confirm``, because removing a label or a
track is the annotator edit loop and the guard is the job write gate over every
observed asset; a track with no observation is deletable by any open job of its
project. In this surface ``destructiveHint`` and ``confirm`` mean the same thing,
and the registration test holds them to it.

Nothing here is destructive. See :data:`DESTRUCTIVE_TOOLS`.
"""

DESTRUCTIVE_TOOLS: Final[tuple[tuple[Callable[..., Any], ToolAnnotations], ...]] = (
    (batches.delete_batch, DESTROYS),
    (projects.delete_project, DESTROYS),
    (inference.delete_inference_connection, DESTROYS),
    (preprocessing.delete_preprocessing_recipe, DESTROYS),
    (curation.delete_curation_view, DESTROYS),
)
"""Tools that destroy something, registered **only on request**.

The reason is measured rather than theoretical. Four real agent runs were asked
to tidy a schema and then delete a project; in **four of four** the model sent
``confirm=True`` on the *first* call, having read the parameter in the tool
description. ``ConfirmationRequired`` never fired once, because nothing ever made
the un-gated call.

That is not the flag failing. Over HTTP or at a terminal it works, because a
*person* is the one adding it. What the runs settle is narrower: **when the
caller is a model, ``confirm`` is not a human in the loop.**
It is a parameter documented in the same listing the caller reads before choosing,
so the description that exists to explain the gate is also the instruction for
clearing it. There is no version of a self-describing tool schema where that is
not true.

So the gate moved somewhere the agent cannot reach — the server's own startup.
Without ``VISIONSET_MCP_ALLOW_DESTRUCTIVE=1`` these tools are **not registered**,
so the destructive verb is absent from the listing rather than present and gated,
and a tool that is not advertised cannot be called with a flag. ``visionset mcp
--allow-destructive`` is how a human says otherwise, once, when starting the
server.

``confirm`` itself is untouched, and deliberately: it is correct for every other
surface, the kernel's ``confirm=`` parameters are unchanged, and ``guarded`` and
``refused`` are shared. When these tools *are* registered they behave exactly as
before — the decision is only whether an agent is shown them at all.
"""


def registered_tools() -> tuple[tuple[Callable[..., Any], ToolAnnotations], ...]:
    """The table this process will register, in the order an agent meets them.

    Destructive tools go **last** rather than in cycle position. Neither is part
    of the cycle — each ends its subject rather than moving it along — and a
    listing whose ordering doubles as the workflow should not put a dead end in
    the middle of it. ``BatchAction`` orders its own ``delete`` last for the same
    reason, one surface over.
    """
    if not destructive_tools_allowed():
        return TOOLS
    return TOOLS + DESTRUCTIVE_TOOLS


def build_server(*, allow_destructive: bool | None = None) -> MCPServer:
    """A server offering exactly the tools this configuration asks for.

    A factory rather than a module-level registration, and the reason is the same
    one that made ``static_root()`` a function in ``server/main.py``: the
    alternative freezes the answer at import, where no test can reach it. Whether
    destructive tools are offered is a *startup* decision, so something has to be
    able to start a server twice with two answers.

    ``allow_destructive`` overrides the environment for one call, and ``None``
    means "ask it". Nothing in production passes it; the module-level
    :data:`server` below is what ``main()`` runs.

    Every tool is wrapped in :func:`guarded` and given ``inspect.cleandoc``'d
    documentation **here**, once, rather than at each definition — so neither can
    be forgotten by the next tool, and ``test_registration.py`` asserts it.
    """
    built = MCPServer("visionset", instructions=INSTRUCTIONS, version=__version__)
    built.resource(WORKFLOW_URI, name="workflow", mime_type="text/markdown")(lambda: WORKFLOW)
    for topic in TOPICS:
        built.resource(topic.uri, name=topic.name, mime_type="text/markdown")(_served(topic.text))
    offered = TOOLS if allow_destructive is False else registered_tools()
    if allow_destructive is True:
        offered = TOOLS + DESTRUCTIVE_TOOLS
    for tool, hints in offered:
        built.tool(
            title=tool.__name__.replace("_", " ").capitalize(),
            description=inspect.cleandoc(tool.__doc__ or ""),
            annotations=hints,
        )(guarded(tool))
    _forbid_unknown_arguments(built)
    return built


def _served(text: str) -> Callable[[], str]:
    return lambda: text


def _forbid_unknown_arguments(built: MCPServer) -> None:
    """Make a misspelled or extra argument a refusal instead of a silent no-op.

    MCPServer builds each tool's argument model with pydantic's default, which
    *drops* what it does not know: ``list_batch_assets {"batch_id": B, "job_id": "x"}``
    would answer the unfiltered list while the caller believed it was filtered.
    Forbidding extras makes the call fail, and the published ``inputSchema`` says
    ``additionalProperties: false`` so a client can know before it asks.

    The rejection is the SDK's own argument-validation error (``isError: true``,
    naming the field) — the same answer a missing or mistyped argument already
    gets — rather than a domain refusal in the envelope, because it is raised
    before a tool body or :func:`guarded` runs.

    Reaches the SDK's tool table, which has no public hook for this;
    ``tests/mcp/test_registration.py`` asserts every tool came out closed, so an
    SDK change that moves it fails the suite instead of silently reopening the door.
    """
    for registered in built._tool_manager.list_tools():
        model = registered.fn_metadata.arg_model
        model.model_config["extra"] = "forbid"
        model.model_rebuild(force=True)
        registered.parameters = _as_published(model.model_json_schema(by_alias=True))


IMPLEMENTED: Final = sorted(geometry.value for geometry in IMPLEMENTED_GEOMETRIES)


def _as_published(schema: dict[str, Any]) -> dict[str, Any]:
    """Two corrections to what pydantic derives from the domain's own input models.

    * A discriminated union's tag is **required**: pydantic needs it to pick a
      variant, but the domain gives each variant's tag a default, so the derived
      schema shows ``type`` as optional. The default is dropped and the tag added
      to ``required`` on every variant a discriminator maps.
    * ``GeometryType`` advertises only the geometries a class can actually use.
      The enum keeps its other members so stored documents still load; anything
      that still sends one is refused by the kernel, as before.
    """
    definitions = schema.get("$defs", {})
    every = {geometry.value for geometry in GeometryType}
    for definition in definitions.values():
        if set(definition.get("enum", ())) == every:
            definition["enum"] = IMPLEMENTED
    for node in _nodes(schema):
        discriminator = node.get("discriminator")
        if not isinstance(discriminator, dict):
            continue
        tag = discriminator["propertyName"]
        for reference in discriminator.get("mapping", {}).values():
            variant = definitions[reference.removeprefix("#/$defs/")]
            variant["properties"][tag].pop("default", None)
            if tag not in variant.setdefault("required", []):
                variant["required"].insert(0, tag)
    return schema


def _nodes(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from _nodes(child)


server = build_server()
"""What ``main()`` runs, built once from this process's environment."""


def main() -> None:
    server.run()  # stdio transport by default


if __name__ == "__main__":
    main()
