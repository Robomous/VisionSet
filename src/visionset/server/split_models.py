# usage: from visionset.server.split_models import SplitPreviewOut, SplitReportOut
"""Split reports, previews and their members on the wire.

Beside ``models.py`` for the reason ``signal_models.py`` is. A class docstring ships
verbatim in ``openapi.json``.
"""

from __future__ import annotations

from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from visionset.kernel.domain import (
    PreviewMemberPage,
    SplitFold,
    SplitFoldReport,
    SplitPreview,
    SplitPreviewUnit,
    SplitReport,
    SplitWarning,
)
from visionset.server.models import SplitRecipeBody
from visionset.server.page import Page


class SplitFoldReportOut(BaseModel):
    """One fold of a cut: how much it holds, and what is labelled in it."""

    assets: int
    units: int
    # Distinct group labels in the fold; zero for a recipe that does not group.
    groups: int
    # Every class the release labels, zero included, so folds compare key for key.
    annotations: dict[str, int]
    requested: float
    actual: float

    @classmethod
    def of(cls, fold: SplitFoldReport) -> Self:
        return cls(
            assets=fold.assets,
            units=fold.units,
            groups=fold.groups,
            annotations=dict(fold.annotations),
            requested=fold.requested,
            actual=fold.actual,
        )


# ``code`` is a plain string rather than an enum: the vocabulary is open, and a
# client must tolerate a code a later build raises.
class SplitWarningOut(BaseModel):
    """Something about a cut worth a person's attention; it never refuses a publish."""

    code: str
    message: str

    @classmethod
    def of(cls, warning: SplitWarning) -> Self:
        return cls(code=warning.code, message=warning.message)


class SplitClassCellOut(BaseModel):
    """`prevalence` is `assets` over the fold's `eligible`; null when that is 0, never 0."""

    annotations: int
    assets: int
    prevalence: float | None


class SplitClassBalanceOut(BaseModel):
    """One class across the folds. `declared` false is a label the schema does not name."""

    name: str
    declared: bool
    train: SplitClassCellOut
    val: SplitClassCellOut
    test: SplitClassCellOut


class SplitImbalanceOut(BaseModel):
    """Largest support over smallest. `ratio` is null once a declared class is `absent`."""

    ratio: float | None
    present_ratio: float | None
    absent: list[str]
    reason: str | None


class SplitFoldPopulationOut(BaseModel):
    """A fold's assets. `unreviewed` ones are neither positive nor negative, so not `eligible`.

    `negatives` are unlabelled and not named by the publish's consent; that is not proof that a
    person judged them empty.
    """

    assets: int
    labeled: int
    negatives: int
    unreviewed: int
    eligible: int
    reason: str | None
    annotation_imbalance: SplitImbalanceOut
    asset_imbalance: SplitImbalanceOut


class SplitBalanceOut(BaseModel):
    """The support of every declared or labelled class in each fold, by name."""

    classes: list[SplitClassBalanceOut]
    train: SplitFoldPopulationOut
    val: SplitFoldPopulationOut
    test: SplitFoldPopulationOut


class SplitReportOut(BaseModel):
    """What a release's recipe cut, per fold, and what to watch for in it."""

    recipe: SplitRecipeBody
    assets: int
    train: SplitFoldReportOut
    val: SplitFoldReportOut
    test: SplitFoldReportOut
    merged_by_content: int
    bridged_labels: int
    unlabelled_assets: int
    warnings: list[SplitWarningOut]
    balance: SplitBalanceOut

    @classmethod
    def of(cls, report: SplitReport) -> Self:
        return cls(
            recipe=SplitRecipeBody(
                train=report.recipe.train,
                val=report.recipe.val,
                test=report.recipe.test,
                seed=report.recipe.seed,
                group_by=report.recipe.group_by,
                block_size=report.recipe.block_size,
            ),
            assets=report.assets,
            train=SplitFoldReportOut.of(report.train),
            val=SplitFoldReportOut.of(report.val),
            test=SplitFoldReportOut.of(report.test),
            merged_by_content=report.merged_by_content,
            bridged_labels=report.bridged_labels,
            unlabelled_assets=report.unlabelled_assets,
            warnings=[SplitWarningOut.of(one) for one in report.warnings],
            balance=SplitBalanceOut.model_validate(report.balance.model_dump(mode="json")),
        )


class SplitPreviewBody(BaseModel):
    """The cut to try, as `POST /datasets/{dataset_id}/releases` takes it."""

    model_config = ConfigDict(extra="forbid")

    split: SplitRecipeBody
    allow_unreviewed: bool = False


class SplitPreviewOut(BaseModel):
    """What publishing now would cut: provisional, and not a release.

    `token` names the members counted; null when the request is too large, `token_reason` says so.
    """

    dataset_id: UUID
    project_id: UUID
    schema_version: int
    asset_count: int
    annotation_count: int
    unreviewed_asset_count: int
    report: SplitReportOut
    evidence_revision: str
    token: str | None
    token_reason: str | None

    @classmethod
    def of(cls, preview: SplitPreview) -> Self:
        return cls(
            dataset_id=preview.dataset_id,
            project_id=preview.project_id,
            schema_version=preview.schema_version,
            asset_count=preview.asset_count,
            annotation_count=preview.annotation_count,
            unreviewed_asset_count=preview.unreviewed_asset_count,
            report=SplitReportOut.of(preview.report),
            evidence_revision=preview.evidence_revision,
            token=preview.token,
            token_reason=preview.token_reason,
        )


class SplitPreviewMemberOut(BaseModel):
    """One member; the ids its unit does not have are null."""

    asset_id: UUID
    fold: SplitFold | None
    annotation_id: UUID | None = None
    label_class: str | None = None
    occurrence_id: UUID | None = None
    source_id: UUID | None = None
    position: int | None = None


class SplitPreviewMemberPage(Page[SplitPreviewMemberOut]):
    """One page of the members of `unit`; `total` counts them all."""

    unit: SplitPreviewUnit

    @classmethod
    def of(cls, page: PreviewMemberPage) -> Self:
        named = set(SplitPreviewMemberOut.model_fields)
        return cls.model_validate(
            {
                "unit": page.unit,
                "items": [one.model_dump(include=named) for one in page.items],
                "total": page.total,
            }
        )
