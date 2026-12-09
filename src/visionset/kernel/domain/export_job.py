# usage: from visionset.kernel.domain import EXPORT_JOB_TYPE, export_job_payload, recipe_usage
"""The background export job's payload, and what a recipe's usage is read from.

The handler lives in ``visionset.jobs.export``, which the kernel may not import,
and the payload has a second reader: a recipe answers which exports ran it, and
the only record of that is the recipe snapshot a succeeded export job carries.
So the type and the payload's keys are named here, once, and the handler names
them back — the ``PRE_LABEL_JOB_TYPE`` arrangement.

**A recipe is matched to its exports by name.** The snapshot is a value, not a
reference: it keeps the name the recipe had when the export was asked for. A
renamed recipe therefore loses the exports it ran under its old name, and a new
recipe created under a deleted one's name inherits that one's. Only queued
exports leave a job behind; an export written straight to a directory by the
CLI or MCP leaves no row, and no usage.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Final, TypeGuard
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from visionset.kernel.domain.class_selection import ClassSelection
from visionset.kernel.domain.job import BackgroundJob, BackgroundJobState
from visionset.kernel.domain.preprocessing import RecipeSpec
from visionset.kernel.domain.release import Release
from visionset.kernel.errors import InvalidClassSelection

EXPORT_JOB_TYPE: Final = "export.release"
"""The background job that writes a release through a format plugin."""

EXPORT_RELEASE_KEY: Final = "release_id"
EXPORT_FORMAT_KEY: Final = "format"
EXPORT_TARGET_KEY: Final = "target"
EXPORT_ALLOW_LOSSY_KEY: Final = "allow_lossy"
EXPORT_RECIPE_KEY: Final = "recipe"
EXPORT_RECIPE_NAME_KEY: Final = "name"
EXPORT_RECIPE_SPEC_KEY: Final = "spec"
EXPORT_CLASS_SELECTION_KEY: Final = "class_selection"


def export_job_payload(
    release_id: UUID,
    format_name: str,
    *,
    target: str | None,
    allow_lossy: bool,
    recipe: tuple[str | None, RecipeSpec] | None = None,
    class_selection: ClassSelection | None = None,
) -> dict[str, JsonValue]:
    """The payload an export job carries. Built here, read here.

    ``format`` is the resolved format's own name even when the caller addressed
    a target, so the worker resolves the same plugin the request was refused or
    accepted against. ``recipe`` is a **snapshot** — the stored recipe's name
    beside the spec as it stood at the request — never a name to look up again:
    an edit or a delete between the request and the worker's run must not change
    what the worker applies.

    ``class_selection`` is carried by value too, as the normalized ``include``
    and ``exclude`` names, and the key is left out of an export of every class,
    so such a payload is the one it always was.
    """
    payload: dict[str, JsonValue] = {
        EXPORT_RELEASE_KEY: str(release_id),
        EXPORT_FORMAT_KEY: format_name,
        EXPORT_TARGET_KEY: target,
        EXPORT_ALLOW_LOSSY_KEY: allow_lossy,
        EXPORT_RECIPE_KEY: None
        if recipe is None
        else {
            EXPORT_RECIPE_NAME_KEY: recipe[0],
            EXPORT_RECIPE_SPEC_KEY: recipe[1].model_dump(mode="json"),
        },
    }
    if class_selection is not None and not class_selection.is_unfiltered:
        payload[EXPORT_CLASS_SELECTION_KEY] = {
            "include": list(class_selection.include),
            "exclude": list(class_selection.exclude),
        }
    return payload


def export_class_selection(payload: Mapping[str, JsonValue]) -> ClassSelection | None:
    """The class selection an export payload carries, or ``None`` for every class.

    A payload written before selections existed has no key and reads as ``None``.

    Raises:
        InvalidClassSelection: the recorded selection is not one an export accepts.
    """
    recorded = payload.get(EXPORT_CLASS_SELECTION_KEY)
    if recorded is None:
        return None
    if not isinstance(recorded, dict):
        raise InvalidClassSelection("an export payload's class selection must be an object")
    include, exclude = recorded.get("include") or [], recorded.get("exclude") or []
    if not _names(include) or not _names(exclude):
        raise InvalidClassSelection("an export payload's class selection lists class names")
    return ClassSelection.of(include=include, exclude=exclude)


def _names(value: JsonValue) -> TypeGuard[list[str]]:
    return isinstance(value, list) and all(isinstance(one, str) for one in value)


class RecipeUsage(BaseModel):
    """How many succeeded exports ran a recipe, and the newest of them.

    ``target`` is null for an export that named a format rather than a target;
    ``format`` is always the format that wrote it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    export_count: int = Field(ge=1)
    release_id: UUID
    release_tag: str
    target: str | None
    format: str


def recipe_usage(
    jobs: Iterable[BackgroundJob], releases: Mapping[UUID, Release]
) -> dict[str, RecipeUsage]:
    """Every recipe name a succeeded export over ``releases`` ran, keyed by name.

    ``jobs`` is read newest first — the queue's own order — so the first match
    for a name is its newest export. A job that did not succeed, is not an
    export, ran no named recipe, or names a release outside ``releases`` — or
    no readable release id at all — is skipped: the release filter is how a
    project's usage stays the project's own, and a recipe listing is the wrong
    place to discover a malformed row.
    """
    counts: dict[str, int] = {}
    newest: dict[str, tuple[Release, str | None, str]] = {}
    for job in jobs:
        if job.type != EXPORT_JOB_TYPE or job.state is not BackgroundJobState.SUCCEEDED:
            continue
        snapshot = job.payload.get(EXPORT_RECIPE_KEY)
        if not isinstance(snapshot, dict):
            continue
        name = snapshot.get(EXPORT_RECIPE_NAME_KEY)
        release_id = job.payload.get(EXPORT_RELEASE_KEY)
        if not isinstance(name, str) or not isinstance(release_id, str):
            continue
        try:
            release = releases.get(UUID(release_id))
        except ValueError:
            continue
        if release is None:
            continue
        counts[name] = counts.get(name, 0) + 1
        if name not in newest:
            target = job.payload.get(EXPORT_TARGET_KEY)
            newest[name] = (
                release,
                target if isinstance(target, str) else None,
                str(job.payload.get(EXPORT_FORMAT_KEY)),
            )
    return {
        name: RecipeUsage(
            export_count=counts[name],
            release_id=release.id,
            release_tag=release.tag,
            target=target,
            format=format_name,
        )
        for name, (release, target, format_name) in newest.items()
    }
