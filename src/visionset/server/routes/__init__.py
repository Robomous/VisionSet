# usage: from visionset.server.routes import ROUTERS
"""The resource routers.

``main.create_app`` includes every one of them, so adding a route module is one
import here and no edit to ``main.py``. A route module imports from
``dependencies``, ``errors`` and ``models`` — never from ``main``, which is the
cycle ``dependencies.py`` exists to prevent.

Every router in here is built with ``protected_router()``. ``/health`` is the one
public operation and it lives on ``main``'s own router;
``tests/server/_openapi.py`` keeps the list of public operations and the spec
walk that enforces it.

**No ``from __future__ import annotations`` here, and that is not an oversight.**
This package has a module called ``annotations``, and the future import binds
that very name to a ``__future__._Feature`` — so importing the submodule shadows
it and mypy reports the collision. Nothing in this file needs the deferred
evaluation anyway.
"""

from typing import Final

from fastapi import APIRouter

from visionset.server.routes import (
    analytics,
    annotations,
    assets,
    background_jobs,
    batches,
    curation_views,
    datasets,
    depth,
    embeddings,
    formats,
    geometries,
    home,
    inference,
    ingest,
    jobs,
    preprocessing_recipes,
    projects,
    providers,
    releases,
    schemas,
    settings,
    sources,
    tracks,
    video_imports,
    video_ingests,
)

# A module may contribute more than one router: ``sources``, ``batches``,
# ``datasets`` and ``releases`` each have a collection under an owning resource
# and a resource of their own, which is two prefixes.
#
# Order follows the shape of the data rather than the alphabet — a project, then
# what is registered into it, then what is cut out of it, then what is curated and
# frozen — so reading this list reads the pipeline. It has no effect on routing:
# every prefix here is distinct.
ROUTERS: Final[tuple[APIRouter, ...]] = (
    projects.router,
    schemas.router,
    # What a schema may declare, beside it: a property of the build, not of any project.
    geometries.router,
    sources.project_router,
    sources.router,
    ingest.router,
    ingest.attempts_router,
    # Beside the sources they produce: a video import or a video ingest *is* how
    # a video source is registered — frames a client decoded, or a clip uploaded
    # for this server to decode. See ``routes/video_imports.py`` and
    # ``routes/video_ingests.py``.
    video_imports.project_router,
    video_imports.router,
    video_ingests.project_router,
    assets.router,
    assets.project_router,
    depth.router,
    embeddings.router,
    embeddings.dataset_router,
    batches.project_router,
    batches.router,
    jobs.router,
    annotations.router,
    # Beside the annotations they follow: a track's writes go through a job too.
    tracks.source_router,
    tracks.router,
    tracks.job_router,
    datasets.project_router,
    datasets.router,
    releases.project_router,
    releases.router,
    analytics.dataset_router,
    analytics.release_router,
    analytics.router,
    curation_views.router,
    formats.router,
    formats.targets_router,
    preprocessing_recipes.router,
    preprocessing_recipes.preview_router,
    preprocessing_recipes.operations_router,
    preprocessing_recipes.presets_router,
    # Outside the pipeline order too, and for its own reason: a connection is not
    # a stage of the data's life but a piece of this workspace's configuration,
    # which the pipeline reads rather than produces.
    inference.router,
    inference.beside_connections,
    # Beside the connections and not inside them: this says what the
    # installation could run, which is true before any connection exists.
    providers.router,
    # The process's own configuration, read-only, beside the connections for the
    # same reason they sit outside the pipeline order.
    settings.router,
    # Last, and outside the pipeline order above on purpose: a background job is
    # not a stage of the data's life, it is how some of those stages run. Reading
    # it into the sequence would suggest a place it does not have.
    background_jobs.router,
    # Last of all, and the only router that is not a resource: a composed,
    # read-only projection of everything above, for the page a person lands on.
    # It is placed here because it *reads* the whole pipeline rather than owning
    # any stage of it, so it cannot sit anywhere inside the order.
    home.router,
)

__all__ = [
    "ROUTERS",
    "annotations",
    "background_jobs",
    "assets",
    "batches",
    "datasets",
    "formats",
    "geometries",
    "home",
    "inference",
    "ingest",
    "jobs",
    "projects",
    "providers",
    "releases",
    "schemas",
    "sources",
    "video_imports",
    "video_ingests",
]
