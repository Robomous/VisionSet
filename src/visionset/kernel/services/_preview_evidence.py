"""What a preview token is bound to, shared by the services that mint one.

Apart from ``preview_scope_service`` because ``release_service`` mints a split's token too, and
the first imports the second.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Iterable
from typing import Any, Final
from uuid import UUID

from visionset.kernel.domain import (
    ANALYTICS_MAX_TOKEN_LENGTH,
    SPLIT_ASSIGNMENT_VERSION,
    Manifest,
    OccurrenceRef,
    PreviewScopeKind,
    PreviewScopeRequest,
    PreviewTokenPayload,
    SplitScopeRequest,
    canonical_bytes,
    preview_token,
)
from visionset.kernel.ports import UnitOfWork

#: Part of every revision. Raise it when equal evidence would be counted or paged differently.
_DERIVATION_VERSION: Final = 1


def placed_occurrences(
    uow: UnitOfWork, project_id: UUID, asset_ids: Collection[UUID]
) -> list[OccurrenceRef]:
    """Every occurrence of ``asset_ids``, by source in registration order, then position."""
    sources = sorted(uow.sources.list(project_id), key=lambda one: (one.registered_at, str(one.id)))
    rank = {source.id: place for place, source in enumerate(sources)}
    shown = uow.occurrences_showing(list(asset_ids))
    shown_here = [one for one in shown if one.source_id in rank]
    return [
        OccurrenceRef(
            asset_id=one.asset_id,
            occurrence_id=one.id,
            source_id=one.source_id,
            position=one.position,
        )
        for one in sorted(shown_here, key=lambda one: (rank[one.source_id], one.position))
    ]


def occurrence_lines(placed: Iterable[OccurrenceRef]) -> list[list[str | int | None]]:
    return [
        [str(one.occurrence_id), str(one.asset_id), str(one.source_id), one.position]
        for one in placed
    ]


def revision_of(kind: PreviewScopeKind, document: dict[str, Any]) -> str:
    whole = {"scope": kind, "derivation": _DERIVATION_VERSION, **document}
    return hashlib.sha256(
        json.dumps(whole, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def split_revision(
    request: SplitScopeRequest, manifest: Manifest, placed: Iterable[OccurrenceRef]
) -> str:
    """The revision of a proposed split whose ``manifest`` and ``placed`` one read gave."""
    return revision_of(
        PreviewScopeKind.SPLIT,
        {
            "dataset": str(request.dataset_id),
            "allow_unreviewed": request.allow_unreviewed,
            "assignment": SPLIT_ASSIGNMENT_VERSION,
            "manifest": hashlib.sha256(canonical_bytes(manifest)).hexdigest(),
            "occurrences": occurrence_lines(placed),
        },
    )


def split_versions() -> tuple[str, ...]:
    """The versions a :func:`split_revision` binds and a token does not name."""
    return (str(_DERIVATION_VERSION), str(SPLIT_ASSIGNMENT_VERSION))


def minted(revision: str, request: PreviewScopeRequest) -> tuple[str | None, str | None]:
    """The token naming ``request`` at ``revision``, or ``None`` and why there is none."""
    token = preview_token(PreviewTokenPayload(revision=revision, request=request))
    if len(token) <= ANALYTICS_MAX_TOKEN_LENGTH:
        return token, None
    return None, (
        f"the request is too large for a token of {ANALYTICS_MAX_TOKEN_LENGTH} "
        "characters, so its members cannot be paged; shorten the class selection or the "
        "recipe"
    )
