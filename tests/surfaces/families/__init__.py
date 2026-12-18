"""One module per operation family: its scenarios and the verbs each surface answers them with.

A family module exposes ``SCENARIOS`` and the mixins ``SdkVerbs``, ``RestVerbs``, ``CliVerbs``
and ``McpVerbs``; a verb defined on a mixin is mixed into the matching driver in
``tests.surfaces._drivers``. A family owns its rows in ``_coverage.py`` and nothing else shared.
"""

from __future__ import annotations

from tests.surfaces.families import (
    analytics,
    assets,
    batches,
    connections,
    curation,
    datasets,
    depth,
    embeddings,
    jobs,
    labels,
    machine,
    pipelines,
    projects,
    recipes,
    releases,
    schemas,
    sequences,
    sources,
    tracks,
)

MODULES = (
    projects,
    schemas,
    sources,
    assets,
    depth,
    embeddings,
    batches,
    jobs,
    labels,
    pipelines,
    tracks,
    sequences,
    datasets,
    analytics,
    curation,
    releases,
    recipes,
    connections,
    machine,
)
