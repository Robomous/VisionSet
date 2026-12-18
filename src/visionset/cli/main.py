"""Console script entry point: `visionset` (see [project.scripts] in pyproject.toml)."""

from __future__ import annotations

from typing import Annotated, Any

import typer
from typer.core import TyperGroup

from visionset import __version__
from visionset.cli._errors import unexpected_failure
from visionset.cli._output import document, reset_json_requested
from visionset.cli._shapes import Refusal
from visionset.cli.analytics import analytics_app
from visionset.cli.annotations import annotation_app
from visionset.cli.assets import asset_app
from visionset.cli.background_jobs import background_job_app
from visionset.cli.batches import batch_app
from visionset.cli.calibration import calibration_app
from visionset.cli.curation import curation_app
from visionset.cli.datasets import dataset_app
from visionset.cli.depth import depth_app
from visionset.cli.embed import embed_app
from visionset.cli.export import export
from visionset.cli.formats import format_app
from visionset.cli.geometries import geometry_app
from visionset.cli.imports import import_dataset
from visionset.cli.inference import inference_app
from visionset.cli.ingest import backfill_thumbnails, ingest
from visionset.cli.init import init
from visionset.cli.jobs import job_app
from visionset.cli.mcp import mcp
from visionset.cli.preprocessing import recipe_app
from visionset.cli.projects import project_app
from visionset.cli.proposals import (
    inference_accept,
    inference_plan,
    inference_propose,
    pipeline_app,
)
from visionset.cli.releases import release_app
from visionset.cli.schemas import schema_app
from visionset.cli.sequences import sequence_app
from visionset.cli.server import server
from visionset.cli.settings import settings
from visionset.cli.sources import source_app
from visionset.cli.targets import target_app
from visionset.cli.tokens import token_app
from visionset.cli.tracks import track_app
from visionset.cli.workspaces import workspace_app


class _Root(TyperGroup):
    """The root group: the one place every command's unexpected failure passes."""

    # `Any`: the base's `Context` is Typer's vendored Click, which it does not export.
    def invoke(self, ctx: Any) -> Any:
        # Read before Click consumes them: the group empties the list to hand
        # the tokens to the subcommand it resolves.
        asked_for_json = "--json" in ctx.args
        try:
            return super().invoke(ctx)
        except typer.TyperException as exc:
            # Exit 2 with Click's own message, as ever - and, when the caller asked
            # for ``--json``, the refusal on stdout too, so a program reads one
            # shape for every failure instead of an empty stream. (Typer vendors
            # Click, so a usage error is recognised by name, not by ``click``'s class.)
            usage = any(c.__name__ == "UsageError" for c in type(exc).__mro__)
            if asked_for_json and usage:
                typer_exc: Any = exc
                typer_exc.show()
                message = typer_exc.format_message()
                refusal: Refusal = {
                    "error": {"code": "USAGE_ERROR", "message": message, "detail": None}
                }
                document(refusal)
                raise typer.Exit(code=typer_exc.exit_code) from exc
            raise
        except (typer.Exit, typer.Abort):
            raise
        except Exception as exc:
            raise unexpected_failure(exc) from exc


app = typer.Typer(
    name="visionset",
    help="Robomous VisionSet — local-first dataset creation for computer vision.",
    no_args_is_help=True,
    cls=_Root,
)

# Registration is in cycle order — make a workspace, make a project, give it a
# schema, put images in it, work through them, publish, export — and ``--help``
# keeps it, because Typer preserves declaration order rather than sorting. It
# keeps it *within each kind*: bare commands are listed before groups, so the
# listing reads as two passes over the cycle rather than one. That is Typer's
# own layout and not worth fighting; ``docs/content/cli.md``'s synopsis is where the
# cycle is shown in one sequence.
#
# Bare commands are registered here rather than decorated at their definition
# site: a ``@app.command()`` in ``server.py`` would have to import this module,
# which imports ``server.py``. Typer reads a command's annotations out of its
# *defining* module's globals either way, which is what lets the shared ``WorkspaceOption``
# and ``JsonOption`` aliases resolve there. The name is spelled out rather than
# derived from the function, so ``backfill-thumbnails`` is not a guess.
inference_app.command("plan")(inference_plan)
inference_app.command("propose")(inference_propose)
inference_app.command("accept")(inference_accept)
inference_app.add_typer(pipeline_app, name="pipeline")
app.command("init")(init)
app.add_typer(project_app, name="project")
app.add_typer(schema_app, name="schema")
app.command("ingest")(ingest)
app.add_typer(source_app, name="source")
app.add_typer(asset_app, name="asset")
app.command("import")(import_dataset)
app.add_typer(calibration_app, name="calibration")
app.add_typer(depth_app, name="depth")
app.add_typer(embed_app, name="embed")
app.add_typer(batch_app, name="batch")
app.add_typer(job_app, name="job")
app.add_typer(background_job_app, name="background-job")
app.add_typer(annotation_app, name="annotation")
app.add_typer(track_app, name="track")
app.add_typer(sequence_app, name="sequence")
app.add_typer(dataset_app, name="dataset")
app.add_typer(release_app, name="release")
app.add_typer(analytics_app, name="analytics")
app.add_typer(curation_app, name="curation")
app.command("export")(export)
app.add_typer(format_app, name="format")
app.add_typer(geometry_app, name="geometry")
app.add_typer(target_app, name="target")
app.add_typer(recipe_app, name="recipe")
app.command("backfill-thumbnails")(backfill_thumbnails)
app.add_typer(token_app, name="token")
app.add_typer(workspace_app, name="workspace")
app.add_typer(inference_app, name="inference")
app.command("settings")(settings)
app.command()(server)
app.command()(mcp)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Print the version and exit.",
            callback=_version_callback,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Robomous VisionSet CLI."""
    reset_json_requested()
