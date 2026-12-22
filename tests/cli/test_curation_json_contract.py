"""The CLI and MCP curation-view documents are the REST API's, key for key and value for value.

The partner of ``test_json_contract.py`` for ``visionset.wire.curation``: every optional field
filled, so each nested leaf carries a value the comparison can disagree on.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import BaseModel, TypeAdapter

from visionset.cli import curation as cli_curation
from visionset.kernel.domain import (
    AnalyticsFilters,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    CurationCoverage,
    CurationEvidenceCheck,
    CurationFreshness,
    CurationItem,
    CurationItemStatus,
    CurationSort,
    CurationView,
    CurationViewDetail,
    CurationViewKind,
    CurationViewMode,
    CurationViewRevision,
    CurationViewSpec,
    CurationViewState,
    EmbeddingModel,
    GeometryType,
)
from visionset.server import curation_models
from visionset.wire import curation as wire_curation

AT = datetime(2026, 12, 1, 9, 30, 15, 123456, tzinfo=UTC)
VIEW = CurationView(project_id=uuid4(), name="queue", created_at=AT, updated_at=AT, revisions=2)
SPEC = CurationViewSpec(
    kind=CurationViewKind.NEAR_DUPLICATES,
    scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=uuid4()),
    filters=AnalyticsFilters(
        classes=("car",), geometry_kinds=(GeometryType.BBOX,), splits=("train",)
    ),
    sort=CurationSort.ASSET,
    thresholds={"similarity": 0.9},
    weights={"duplicate": 2.0},
    seed=7,
    parameters={"candidates": 3, "square": True, "subject": "asset", "evidence": ["exact"]},
    embedding_model=EmbeddingModel(model_id="m", revision="e" * 40, preprocessing_hash="p"),
)
REVISION = CurationViewRevision(
    view_id=VIEW.id,
    number=2,
    mode=CurationViewMode.FROZEN,
    spec=SPEC,
    spec_digest="a" * 64,
    evidence={"scope": "s", "algorithm": "b" * 64, "vectors": "c" * 64},
    result_digest="d" * 64,
    coverage=CurationCoverage(vectors=6, unembedded=1, saturated=2),
    items=1,
    created_at=AT,
)
ITEM = CurationItem(
    position=0,
    key="near/x",
    asset_id=uuid4(),
    occurrence_id=uuid4(),
    annotation_id=uuid4(),
    related_asset_id=uuid4(),
    group="near:1",
    score=0.97,
    status=CurationItemStatus.REVIEWED,
    status_at=AT,
)
DETAIL = CurationViewDetail(
    view=VIEW,
    revision=REVISION,
    freshness=CurationFreshness.STALE,
    evidence=(
        CurationEvidenceCheck(
            component="scope", status=CurationFreshness.STALE, stored="s", current="t"
        ),
        CurationEvidenceCheck(
            component="vectors", status=CurationFreshness.MISSING, stored=None, current=None
        ),
    ),
    counts={CurationItemStatus.REVIEWED: 1},
    items=(ITEM,),
    total=1,
)
UNRUN = REVISION.model_copy(
    update={"evidence": None, "result_digest": None, "coverage": None, "items": 0}
)

PAIRS: list[tuple[str, Mapping[str, Any], type[BaseModel], Any, Any]] = [
    (
        "view",
        wire_curation.view(VIEW),
        curation_models.CurationViewOut,
        wire_curation.CurationView,
        curation_models.CurationViewOut.of(VIEW),
    ),
    (
        "view_page",
        wire_curation.view_page([VIEW]),
        curation_models.CurationViewPage,
        wire_curation.CurationViewPage,
        curation_models.CurationViewPage(items=[curation_models.CurationViewOut.of(VIEW)], total=1),
    ),
    (
        "revision",
        wire_curation.revision(REVISION),
        curation_models.CurationRevisionOut,
        wire_curation.CurationRevision,
        curation_models.CurationRevisionOut.of(REVISION),
    ),
    (
        "revision_unrun",
        wire_curation.revision(UNRUN),
        curation_models.CurationRevisionOut,
        wire_curation.CurationRevision,
        curation_models.CurationRevisionOut.of(UNRUN),
    ),
    (
        "state",
        wire_curation.state(CurationViewState(view=VIEW, revision=REVISION)),
        curation_models.CurationViewStateOut,
        wire_curation.CurationViewState,
        curation_models.CurationViewStateOut.of(CurationViewState(view=VIEW, revision=REVISION)),
    ),
    (
        "item",
        wire_curation.item(ITEM),
        curation_models.CurationItemOut,
        wire_curation.CurationItem,
        curation_models.CurationItemOut.of(ITEM),
    ),
    (
        "detail",
        wire_curation.detail(DETAIL),
        curation_models.CurationViewDetailOut,
        wire_curation.CurationViewDetail,
        curation_models.CurationViewDetailOut.of(DETAIL),
    ),
]
IDS = [label for label, *_ in PAIRS]


@pytest.mark.parametrize(("label", "payload", "model", "shape", "served"), PAIRS, ids=IDS)
def test_the_projection_is_the_rest_document_value_for_value(
    label: str, payload: Mapping[str, Any], model: type[BaseModel], shape: Any, served: BaseModel
) -> None:
    assert set(payload) == set(model.model_fields)
    model.model_validate(payload)
    TypeAdapter(shape).validate_python(payload)
    assert json.loads(json.dumps(payload)) == served.model_dump(mode="json")


def test_a_detail_counts_every_status_even_one_with_no_items() -> None:
    assert wire_curation.detail(DETAIL)["counts"] == {"pending": 0, "reviewed": 1, "skipped": 0}


def test_the_input_spec_fills_the_curated_model_only_where_it_is_read() -> None:
    model = SPEC.embedding_model
    scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=uuid4())
    given = wire_curation.CurationSpecInput()

    assert given.to_spec(CurationViewKind.NEAR_DUPLICATES, scope, model).embedding_model == model
    assert given.to_spec(CurationViewKind.REVIEW_QUEUE, scope, model).embedding_model is None
    asked = wire_curation.CurationSpecInput.model_validate({"embedding_model": "curated"})
    assert asked.to_spec(CurationViewKind.SPLIT_LEAKAGE, scope, model).embedding_model == model


def test_the_table_says_what_was_not_compared(capsys: pytest.CaptureFixture[str]) -> None:
    cli_curation._print_detail(DETAIL)

    assert "coverage: 6 vector(s) compared, 1 without one, 2 at the" in capsys.readouterr().out
