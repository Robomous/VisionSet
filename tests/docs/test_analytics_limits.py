"""The bounds `docs/content/analytics.md` states, held against the constants that enforce them.

Each phrase is built from the code's value and must appear in the page, so a number edited on one
side and not the other fails here. Whitespace is folded, because the prose wraps mid-sentence.
"""

from __future__ import annotations

import pytest
from tests.docs._fences import REPO

from visionset.kernel.domain.analytics import (
    ANALYTICS_DEFAULT_BINS,
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_BACKGROUND_VECTORS,
    ANALYTICS_MAX_BINS,
    ANALYTICS_MAX_COMPARED_VECTORS,
    ANALYTICS_MAX_DECODED_IMAGES,
    ANALYTICS_MAX_FILTER_CLASSES,
    ANALYTICS_MAX_LIMIT,
    ANALYTICS_MAX_QUANTILE_ROWS,
    ANALYTICS_MAX_SELECTION_DEPTH,
    ANALYTICS_MAX_TOKEN_LENGTH,
    ANALYTICS_MIN_BINS,
    ANALYTICS_NEAR_DUPLICATE_COSINE,
    ANALYTICS_SCHEMA_VERSION,
    GEOMETRY_FRAME_TOLERANCE_PX,
    GeometryThresholds,
)
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.domain.suspect_annotations import SuspicionThresholds

PAGE = REPO / "docs" / "content" / "analytics.md"

_DEPTH = ANALYTICS_MAX_SELECTION_DEPTH

STATED: dict[str, str] = {
    "filter classes": (
        f"At most {ANALYTICS_MAX_FILTER_CLASSES} classes of 1 to {NAME_MAX_LENGTH} characters"
    ),
    "bins": f"{ANALYTICS_MIN_BINS} to {ANALYTICS_MAX_BINS}, default {ANALYTICS_DEFAULT_BINS}",
    "limit": f"1 to {ANALYTICS_MAX_LIMIT}, default {ANALYTICS_DEFAULT_LIMIT}",
    "decoded images": f"`ANALYTICS_MAX_DECODED_IMAGES`, {ANALYTICS_MAX_DECODED_IMAGES:,} images",
    "decoded images refusal": (
        f"images exceed the {ANALYTICS_MAX_DECODED_IMAGES} an analytics query decodes; "
        "narrow it with class, geometry or split filters"
    ),
    "compared vectors": f"`ANALYTICS_MAX_COMPARED_VECTORS` is {ANALYTICS_MAX_COMPARED_VECTORS}",
    "compared vectors refusal": (
        f"vectors exceed the {ANALYTICS_MAX_COMPARED_VECTORS} an analytics query compares, "
        "and their comparison is not kept or could not be read just now; narrow it with class, "
        "geometry or split filters, or compare the scope's vectors first"
    ),
    "vectors compared beforehand": (
        f"up to {ANALYTICS_MAX_BACKGROUND_VECTORS:,} vectors (`ANALYTICS_MAX_BACKGROUND_VECTORS`)"
    ),
    "near-duplicate cosine": (
        f"at least {ANALYTICS_NEAR_DUPLICATE_COSINE} (`ANALYTICS_NEAR_DUPLICATE_COSINE`)"
    ),
    "selection depth": f"nests at most {_DEPTH} tokens (`ANALYTICS_MAX_SELECTION_DEPTH`)",
    "comparison side depth": f"a comparison side's token at most {_DEPTH - 1}",
    "selection depth refusal": f"nests more than {_DEPTH} tokens",
    "token length": f"is at most {ANALYTICS_MAX_TOKEN_LENGTH} characters",
    "minted token length": f"would exceed {ANALYTICS_MAX_TOKEN_LENGTH} characters",
    "duplicate overlap": f"overlap at IoU {SuspicionThresholds().duplicate_iou} or more",
    "low confidence": f"reporting a confidence below {SuspicionThresholds().min_confidence}",
    "quantile rows": f"`ANALYTICS_MAX_QUANTILE_ROWS`, {ANALYTICS_MAX_QUANTILE_ROWS} rows",
    "tiny": f"`min_relative_area`, default {GeometryThresholds().min_relative_area}",
    "extreme aspect ratio": (
        f"`max_aspect_ratio`, default {GeometryThresholds().max_aspect_ratio:g}"
    ),
    "frame tolerance": f"by more than {GEOMETRY_FRAME_TOLERANCE_PX} px",
    "schema version": f"`schema_version` is {ANALYTICS_SCHEMA_VERSION}.",
}


def _folded() -> str:
    return " ".join(PAGE.read_text(encoding="utf-8").split())


@pytest.mark.parametrize("bound", sorted(STATED))
def test_the_page_states_the_bound_the_code_enforces(bound: str) -> None:
    assert STATED[bound] in _folded(), (bound, STATED[bound])
