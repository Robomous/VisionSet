"""Behavioral parity scenarios for dataset embeddings (#1769), their evidence (#1844), their
outliers (#1776), their representativeness (#1775), their diverse subsets (#1777), similarity
search (#1771), text search (#1772), near-duplicate evidence (#1774) and split leakage (#1778).

Embedding whole images, embedding the regions of confirmed assets, listing what an asset
carries, and searching by an embedded asset or region, with the same stand-in for the SigLIP 2
driver on every surface. A region's key holds its annotation's id, which differs per workspace,
so an outcome says whether it has a key and never what it is; for the same reason a region
search's scores and order differ per workspace, and its hits are compared as a set; near-duplicate
members and pairs are compared as sets too.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from tests.fixtures.embeddings import (
    MODEL,
    FakeEmbedder,
    FakeTextEncoder,
    session_of,
    text_session_of,
)
from tests.surfaces._scenario import ALL, NO_CLI, NO_REST, Scenario
from tests.surfaces._surfaces import PROJECT, Outcome, ok, plain, refused
from tests.surfaces._world import TAG, World
from tests.surfaces.families._read import SPLIT_TAG, publish_split, release_id
from tests.surfaces.families.sources import ref

from visionset import wire
from visionset.kernel.domain import (
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    NearDuplicateQuery,
    OutlierParameters,
    ProjectionParameters,
    RegionExtraction,
    RepresentativenessParameters,
    SimilarityQuery,
    SplitLeakageQuery,
    SubsetParameters,
)
from visionset.kernel.services import (
    EmbeddingService,
    ProjectService,
    QualityService,
    VectorIndexService,
    WorkspaceService,
)

MISSING_WEIGHTS = "embed-weights-missing"
TEXT_WEIGHTS_MISSING = "embed-search-by-text-weights-missing"
FOREIGN_TEXT_ENCODER = "embed-search-by-text-of-another-space"


_SERVED: list[FakeEmbedder] = [FakeEmbedder()]
_SERVED_TEXT: list[FakeTextEncoder] = [FakeTextEncoder()]


def _fake() -> FakeEmbedder:
    return _SERVED[0]


def serve_embedder(
    monkeypatch: pytest.MonkeyPatch, *, missing_weights: bool = False, foreign_encoder: bool = False
) -> None:
    fake = FakeEmbedder(missing_weights=missing_weights)
    _SERVED[0] = fake
    image = MODEL.model_copy(update={"preprocessing_hash": "other"}) if foreign_encoder else MODEL
    text = FakeTextEncoder(image=image, missing_weights=missing_weights)
    _SERVED_TEXT[0] = text
    monkeypatch.setattr(
        "visionset.inference.siglip_text_encoder.text_session", text_session_of(text)
    )
    session = session_of(fake)
    for module in ("visionset.server.routes.embeddings", "visionset.mcp.embeddings"):
        monkeypatch.setattr(f"{module}.workspace_embedder", lambda ws: fake)
        monkeypatch.setattr(f"{module}.embedding_session", session)
    monkeypatch.setattr("visionset.cli.datasets.workspace_embedder", lambda ws: fake)
    monkeypatch.setattr("visionset.cli.embed.workspace_embedder", lambda ws: fake)
    monkeypatch.setattr("visionset.cli.releases.workspace_embedder", lambda ws: fake)
    monkeypatch.setattr("visionset.cli.embed.SiglipEmbedder", lambda read, **options: fake)


def _embedded(world: World, *, regions: bool = False, assets: bool = False) -> None:
    fake = FakeEmbedder()
    with WorkspaceService.open(world.root) as workspace:
        service = EmbeddingService(workspace)
        if regions:
            service.embed_confirmed(world.project_id, MODEL, fake, batch_id=world.batch_id)
        if assets:
            service.embed(
                world.project_id,
                [EmbeddingSubject.of_asset(world.assets[0])],
                MODEL,
                fake,
            )


def with_everything_embedded(world: World) -> None:
    """Every asset whole and every confirmed region, each asset's label named ``label-<i>``."""
    fake = FakeEmbedder()
    with WorkspaceService.open(world.root) as workspace:
        service = EmbeddingService(workspace)
        service.embed_confirmed(world.project_id, MODEL, fake, batch_id=world.batch_id)
        service.embed(
            world.project_id, [EmbeddingSubject.of_asset(one) for one in world.assets], MODEL, fake
        )
        with workspace.unit_of_work() as uow:
            for index, asset_id in enumerate(world.assets):
                (label,) = uow.annotations.list(asset_id)
                world.named[f"label-{index}"] = label.id


def with_a_split_embedded(world: World) -> None:
    """``v2`` published with a train/val/test recipe, then every asset and region embedded."""
    publish_split(world)
    with_everything_embedded(world)


def with_embedded_assets(world: World) -> None:
    _embedded(world, assets=True)


def with_embedded_regions_and_assets(world: World) -> None:
    _embedded(world, regions=True, assets=True)


def with_every_asset_embedded(world: World) -> None:
    with WorkspaceService.open(world.root) as workspace:
        EmbeddingService(workspace).embed(
            world.project_id,
            [EmbeddingSubject.of_asset(one) for one in world.assets],
            MODEL,
            FakeEmbedder(),
        )


def _run(surface: Any, value: dict[str, Any]) -> Outcome:
    return ok(
        model=value["model"],
        computed=value["computed"],
        reused=value["reused"],
        excluded=value["excluded"],
        outcomes=[
            surface._scrub({**one, "key": one["key"] is not None}) for one in value["outcomes"]
        ],
    )


def _listed(surface: Any, value: dict[str, Any]) -> Outcome:
    dropped = {"key", "content_hash", "created_at"}
    items = sorted(value["items"], key=lambda one: one["kind"])
    return ok(
        model=value["model"],
        items=[surface._scrub({k: v for k, v in one.items() if k not in dropped}) for one in items],
    )


def _evidence(surface: Any, value: dict[str, Any]) -> Outcome:
    stale = [
        surface._scrub(
            {
                **{k: v for k, v in one.items() if k not in {"key", "annotation_id"}},
                "annotation_id": one["annotation_id"] is not None,
            }
        )
        for one in value["stale"]
    ]
    return ok(
        **{k: v for k, v in value.items() if k not in {"subject_id", "stale"}},
        stale=sorted(stale, key=lambda one: json.dumps(one, sort_keys=True)),
    )


def _outliers(surface: Any, value: dict[str, Any]) -> Outcome:
    """A region's key and so its vector hold its annotation's id, so only an asset vector's
    scores compare across workspaces; the digest names keys and is dropped for the same reason."""
    rows = [
        surface._scrub({k: v for k, v in one.items() if k != "key"}) for one in value["outliers"]
    ]
    return ok(
        **{k: v for k, v in value.items() if k not in {"subject_id", "digest", "outliers"}},
        outliers=rows,
    )


def _represented(surface: Any, value: dict[str, Any]) -> Outcome:
    """Only the counts, statuses and parameters compare across workspaces: every row names an
    asset, and a region's key holds its annotation id."""
    groups = [
        {
            "label": one["label"],
            "status": one["status"],
            "compared": one["compared"],
            "missing": one["missing"],
            "clusters": len(one["clusters"]),
        }
        for one in value["groups"]
    ]
    return ok(
        **{
            k: v
            for k, v in value.items()
            if k not in {"subject_id", "digest", "groups", "truncated"}
        },
        groups=groups,
    )


def _subset(surface: Any, value: dict[str, Any]) -> Outcome:
    """Only counts, statuses, parameters and the class table compare across workspaces: every pick
    names an asset, and a region's key holds its annotation id."""
    return ok(
        **{
            k: v
            for k, v in value.items()
            if k not in {"subject_id", "digest", "picks", "quality", "baselines"}
        },
        picked=[pick["rank"] for pick in value["picks"]],
        measured=[one["name"] for one in (value["quality"] or {}, *value["baselines"]) if one],
    )


def _searched(surface: Any, value: dict[str, Any]) -> Outcome:
    region = value["subject_kind"] == "region"
    dropped = {"identity", "evidence_revision", "next_cursor", "hits"}
    hits = [
        surface._scrub(
            {k: v for k, v in one.items() if k not in {"key", "score", "annotation_id"}}
            | {"annotation_id": one["annotation_id"] is not None}
            if region
            else one
        )
        for one in value["hits"]
    ]
    return ok(
        **surface._scrub({k: v for k, v in value.items() if k not in dropped}),
        identity=len(value["identity"]),
        paged=value["next_cursor"] is not None,
        hits=sorted(hits, key=lambda one: json.dumps(one, sort_keys=True)) if region else hits,
    )


def _near(surface: Any, value: dict[str, Any]) -> Outcome:
    """Asset ids differ per workspace and break ties, so members and pairs compare as sets.

    A region's vector is drawn from its key, which holds a per-workspace annotation id, so a
    region report is compared by what was compared, never by what was found.
    """
    dropped = {"identity", "evidence_revision", "groups", "bridges"}
    if value["subject_kind"] == "region":
        found = {"saturated", "groups_total", "bridges_total", "truncated"}
        kept = {k: v for k, v in value.items() if k not in dropped | found}
        return ok(**surface._scrub(kept), identity=len(value["identity"]))

    def canonical(items: list[Any]) -> list[Any]:
        return sorted(items, key=lambda one: json.dumps(one, sort_keys=True))

    def subject(one: dict[str, Any]) -> Any:
        return surface._scrub({k: v for k, v in one.items() if k != "key"})

    def pair(one: dict[str, Any]) -> dict[str, Any]:
        ends = canonical([subject(one["left"]), subject(one["right"])])
        return {"ends": ends, "score": one["score"]}

    groups = [
        {
            **{k: v for k, v in group.items() if k not in {"members", "pairs"}},
            "members": canonical([subject(one) for one in group["members"]]),
            "pairs": canonical([pair(one) for one in group["pairs"]]),
        }
        for group in value["groups"]
    ]
    return ok(
        **surface._scrub({k: v for k, v in value.items() if k not in dropped}),
        identity=len(value["identity"]),
        groups=canonical(groups),
        bridges=canonical([pair(one) for one in value["bridges"]]),
    )


def _leaked(surface: Any, value: dict[str, Any]) -> Outcome:
    """Asset ids differ per workspace and break ties, so findings compare as a set."""
    findings = sorted(
        (surface._scrub(one) for one in value["findings"]),
        key=lambda one: json.dumps(one, sort_keys=True),
    )
    return ok(
        **surface._scrub({k: v for k, v in value.items() if k not in {"identity", "findings"}}),
        identity=None if value["identity"] is None else len(value["identity"]),
        findings=findings,
        listed=len(findings),
    )


def _validation(outcome: Outcome) -> Outcome:
    """A shape refusal compared by its code: each surface words the fields its own way."""
    found = outcome.get("refused")
    if found is not None and found["code"] == "VALIDATION_ERROR":
        return refused("VALIDATION_ERROR", None)
    return outcome


def _subject(world: World, subject: str) -> dict[str, str | None]:
    """``asset-<i>``, ``label-<i>``, ``unknown`` for an asset nobody holds, ``both`` or ``none``."""
    if subject == "none":
        return {"asset_id": None, "annotation_id": None}
    if subject == "both":
        return {"asset_id": str(world.assets[0]), "annotation_id": str(world.named["label-0"])}
    kind, _, index = subject.partition("-")
    if kind == "label":
        return {"asset_id": None, "annotation_id": str(world.named[subject])}
    asset = ref(world, "unknown" if kind == "unknown" else int(index))
    return {"asset_id": str(asset), "annotation_id": None}


def _projection(surface: Any, value: dict[str, Any]) -> Outcome:
    """Counts, statuses, parameters and the quality settings compare across workspaces, and so do
    the coordinates of whole-image vectors, which depend on the content alone: every point names an
    asset, and a region's key holds its annotation id. ``selected`` is what a selection on the plot
    opens: the stored asset, annotation and occurrence of each point, under the world's names."""
    quality = value["quality"] or {}
    selected = sorted(
        (
            surface._scrub({k: one[k] for k in ("asset_id", "annotation_id", "label_class")})
            | {"occurrence": one["occurrence_id"] is not None}
            for one in value["points"]
        ),
        key=lambda one: json.dumps(one, sort_keys=True),
    )
    coordinates = (
        sorted((one["x"], one["y"]) for one in value["points"]) if value["kind"] == "asset" else []
    )
    return ok(
        **{
            k: v
            for k, v in value.items()
            if k not in {"subject_id", "digest", "points", "quality", "classes"}
        },
        plotted=len(value["points"]),
        selected=selected,
        classes=[(one["label"], one["members"], one["projected"]) for one in value["classes"]],
        coordinates=coordinates,
        k=quality.get("k"),
        converged=quality.get("converged"),
    )


def with_a_moved_region(world: World) -> None:
    _embedded(world, regions=True, assets=True)
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        (moved, *_) = uow.annotations.list(world.assets[0])
        geometry = moved.geometry.model_copy(update={"x": moved.geometry.x + 1})
        uow.annotations.update(moved.model_copy(update={"geometry": geometry}))


def _assets(world: World, assets: list[int | str]) -> list[UUID]:
    return [ref(world, one) for one in assets]


def _extraction(mask_outside: bool) -> RegionExtraction:
    return RegionExtraction(mask_outside=mask_outside)


class SdkVerbs:
    def embed_assets(self: Any, assets: list[int | str]) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            report = EmbeddingService(ws).embed(
                self.world.project_id,
                [EmbeddingSubject.of_asset(one) for one in _assets(self.world, assets)],
                MODEL,
                _fake(),
            )
            return _run(self, plain(wire.embedding_run(MODEL, report)))

        return self._try(act)

    def embed_confirmed_regions(
        self: Any, by: str = "batch", assets: list[int] | None = None
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            named = _assets(self.world, assets or [])
            report = EmbeddingService(ws).embed_confirmed(
                self.world.project_id,
                MODEL,
                _fake(),
                asset_ids=named if by in ("assets", "both") else None,
                batch_id=self.world.batch_id if by in ("batch", "both") else None,
            )
            return _run(self, plain(wire.embedding_run(MODEL, report)))

        return self._try(act)

    def embed_list(self: Any, asset: int | str = 0, mask_outside: bool = False) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = EmbeddingService(ws).listing(
                self.world.project_id, ref(self.world, asset), MODEL, _extraction(mask_outside)
            )
            return _listed(self, plain(wire.embedding_list(MODEL, found)))

        return self._try(act)

    def embed_evidence(self: Any, mask_outside: bool = False) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            dataset = ProjectService(ws).get_dataset(self.world.project_id)
            evidence = QualityService(ws).assess_embeddings(
                dataset.id, MODEL, _extraction(mask_outside)
            )
            return _evidence(self, plain(wire.embedding_evidence(evidence)))

        return self._try(act)

    def embed_outliers(self: Any, kind: str = "asset", k: int | None = None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            dataset = ProjectService(ws).get_dataset(self.world.project_id)
            report = QualityService(ws).assess_embedding_outliers(
                dataset.id,
                MODEL,
                OutlierParameters.overriding(k=k),
                kind=EmbeddingSubjectKind(kind),
            )
            return _outliers(self, plain(wire.embedding_outlier_report(report)))

        return self._try(act)

    def embed_representativeness(
        self: Any, kind: str = "asset", k: int | None = None, group_by: str | None = None
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            dataset = ProjectService(ws).get_dataset(self.world.project_id)
            report = QualityService(ws).assess_embedding_representativeness(
                dataset.id,
                MODEL,
                RepresentativenessParameters.overriding(k=k, group_by=group_by, min_group_size=2),
                kind=EmbeddingSubjectKind(kind),
            )
            return _represented(self, plain(wire.embedding_representativeness_report(report)))

        return self._try(act)

    def embed_subset(
        self: Any,
        budget: int = 2,
        kind: str = "asset",
        method: str | None = None,
        min_per_class: int | None = None,
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            dataset = ProjectService(ws).get_dataset(self.world.project_id)
            report = QualityService(ws).preview_embedding_subset(
                dataset.id,
                MODEL,
                SubsetParameters.overriding(
                    budget=budget, method=method, min_per_class=min_per_class
                ),
                kind=EmbeddingSubjectKind(kind),
            )
            return _subset(self, plain(wire.embedding_subset_report(report)))

        return self._try(act)

    def embed_search(
        self: Any,
        subject: str = "asset-0",
        release: bool = False,
        classes: list[str] | None = None,
        splits: list[str] | None = None,
        exclude_self: bool = True,
        limit: int = 50,
        cursor: str | None = None,
        project: str = "known",
        min_side: int = 32,
        text: str | None = None,
        kind: str | None = None,
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            try:
                query = SimilarityQuery.checked(
                    **{k: v and UUID(v) for k, v in _subject(self.world, subject).items()},
                    text=text,
                    kind=None if kind is None else EmbeddingSubjectKind(kind),
                    scope=AnalyticsScopeRef(
                        kind=AnalyticsScopeKind.RELEASE, id=self.world.release_id
                    )
                    if release
                    else None,
                    filters={"classes": classes or [], "splits": splits or []},
                    exclude_self=exclude_self,
                    extraction={"min_side": min_side},
                    limit=limit,
                    cursor=cursor,
                )
            except ValidationError:
                return refused("VALIDATION_ERROR", None)
            project_id = uuid4() if project == "unknown" else self.world.project_id
            encoder = None if text is None else _SERVED_TEXT[0]
            found = VectorIndexService(ws).search(project_id, query, MODEL, encoder=encoder)
            return _searched(self, plain(wire.similarity_search(found)))

        return _validation(self._try(act))

    def embed_near_duplicates(
        self: Any,
        kind: str = "asset",
        release: bool = False,
        threshold: float = 0.5,
        candidates: int = 10,
        project: str = "known",
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            try:
                query = NearDuplicateQuery.model_validate(
                    {"kind": kind, "threshold": threshold, "candidates": candidates}
                )
            except ValidationError:
                return refused("VALIDATION_ERROR", None)
            if release:
                scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=self.world.release_id)
                query = query.model_copy(update={"scope": scope})
            project_id = uuid4() if project == "unknown" else self.world.project_id
            report = QualityService(ws).assess_near_duplicates(project_id, query, MODEL)
            return _near(self, plain(wire.near_duplicates(report)))

        return _validation(self._try(act))

    def embed_projection(
        self: Any,
        kind: str = "asset",
        limit: int | None = None,
        k: int | None = 1,
        min_per_class: int | None = None,
        method: str | None = None,
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            dataset = ProjectService(ws).get_dataset(self.world.project_id)
            report = QualityService(ws).project_embeddings(
                dataset.id,
                MODEL,
                ProjectionParameters.overriding(
                    method=method, limit=limit, k=k, min_per_class=min_per_class
                ),
                kind=EmbeddingSubjectKind(kind),
            )
            return _projection(self, plain(wire.embedding_projection_report(report)))

        return self._try(act)

    def release_split_leakage(
        self: Any,
        tag: str = SPLIT_TAG,
        threshold: float = 0.5,
        candidates: int = 10,
        project: str = "known",
        limit: int = 50,
        evidence: list[str] | None = None,
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            scope = {"kind": "release", "id": str(release_id(self.world, tag))}
            try:
                query = SplitLeakageQuery.model_validate(
                    {
                        "scope": scope,
                        "threshold": threshold,
                        "candidates": candidates,
                        "limit": limit,
                        **({} if evidence is None else {"evidence": evidence}),
                    }
                )
            except ValidationError:
                return refused("VALIDATION_ERROR", None)
            project_id = uuid4() if project == "unknown" else self.world.project_id
            report = QualityService(ws).assess_split_leakage(project_id, query, MODEL)
            return _leaked(self, plain(wire.split_leakage(report)))

        return _validation(self._try(act))


class RestVerbs:
    def embed_assets(self: Any, assets: list[int | str]) -> Outcome:
        response = self.client.post(
            f"/projects/{self.world.project_id}/embeddings/assets",
            json={"asset_ids": [str(one) for one in _assets(self.world, assets)]},
        )
        return self._fold(self._answer(response, 200), lambda value: _run(self, value))

    def embed_confirmed_regions(
        self: Any, by: str = "batch", assets: list[int] | None = None
    ) -> Outcome:
        body: dict[str, Any] = {}
        if by in ("batch", "both"):
            body["batch_id"] = str(self.world.batch_id)
        if by in ("assets", "both"):
            body["asset_ids"] = [str(one) for one in _assets(self.world, assets or [])]
        response = self.client.post(
            f"/projects/{self.world.project_id}/embeddings/regions", json=body
        )
        return self._fold(self._answer(response, 200), lambda value: _run(self, value))

    def embed_list(self: Any, asset: int | str = 0, mask_outside: bool = False) -> Outcome:
        response = self.client.get(
            f"/projects/{self.world.project_id}/assets/{ref(self.world, asset)}/embeddings",
            params={"mask_outside": mask_outside},
        )
        return self._fold(self._answer(response, 200), lambda value: _listed(self, value))

    def embed_evidence(self: Any, mask_outside: bool = False) -> Outcome:
        response = self.client.get(
            f"/datasets/{self.world.dataset_id}/embeddings",
            params={"mask_outside": mask_outside},
        )
        return self._fold(self._answer(response, 200), lambda value: _evidence(self, value))

    def embed_outliers(self: Any, kind: str = "asset", k: int | None = None) -> Outcome:
        params: dict[str, Any] = {"kind": kind}
        if k is not None:
            params["k"] = k
        response = self.client.get(f"/datasets/{self.world.dataset_id}/outliers", params=params)
        return self._fold(self._answer(response, 200), lambda value: _outliers(self, value))

    def embed_representativeness(
        self: Any, kind: str = "asset", k: int | None = None, group_by: str | None = None
    ) -> Outcome:
        params: dict[str, Any] = {"kind": kind, "min_group_size": 2}
        if k is not None:
            params["k"] = k
        if group_by is not None:
            params["group_by"] = group_by
        response = self.client.get(
            f"/datasets/{self.world.dataset_id}/representativeness", params=params
        )
        return self._fold(self._answer(response, 200), lambda value: _represented(self, value))

    def embed_subset(
        self: Any,
        budget: int = 2,
        kind: str = "asset",
        method: str | None = None,
        min_per_class: int | None = None,
    ) -> Outcome:
        params: dict[str, Any] = {"budget": budget, "kind": kind}
        if method is not None:
            params["method"] = method
        if min_per_class is not None:
            params["min_per_class"] = min_per_class
        response = self.client.get(f"/datasets/{self.world.dataset_id}/subset", params=params)
        return self._fold(self._answer(response, 200), lambda value: _subset(self, value))

    def embed_projection(
        self: Any,
        kind: str = "asset",
        limit: int | None = None,
        k: int | None = 1,
        min_per_class: int | None = None,
        method: str | None = None,
    ) -> Outcome:
        given = {"limit": limit, "k": k, "min_per_class": min_per_class, "method": method}
        params = {"kind": kind, **{name: v for name, v in given.items() if v is not None}}
        response = self.client.get(f"/datasets/{self.world.dataset_id}/projection", params=params)
        return self._fold(self._answer(response, 200), lambda value: _projection(self, value))

    def embed_search(
        self: Any,
        subject: str = "asset-0",
        release: bool = False,
        classes: list[str] | None = None,
        splits: list[str] | None = None,
        exclude_self: bool = True,
        limit: int = 50,
        cursor: str | None = None,
        project: str = "known",
        min_side: int = 32,
        text: str | None = None,
        kind: str | None = None,
    ) -> Outcome:
        body: dict[str, Any] = {
            k: v for k, v in _subject(self.world, subject).items() if v is not None
        }
        body |= {
            "filters": {"classes": classes or [], "splits": splits or []},
            "exclude_self": exclude_self,
            "limit": limit,
            "cursor": cursor,
            "min_side": min_side,
        }
        if release:
            body["release_id"] = str(self.world.release_id)
        if text is not None:
            body["text"] = text
        if kind is not None:
            body["kind"] = kind
        project_id = uuid4() if project == "unknown" else self.world.project_id
        response = self.client.post(f"/projects/{project_id}/embeddings/search", json=body)
        return _validation(
            self._fold(self._answer(response, 200), lambda value: _searched(self, value))
        )

    def embed_near_duplicates(
        self: Any,
        kind: str = "asset",
        release: bool = False,
        threshold: float = 0.5,
        candidates: int = 10,
        project: str = "known",
    ) -> Outcome:
        body: dict[str, Any] = {"kind": kind, "threshold": threshold, "candidates": candidates}
        if release:
            body["release_id"] = str(self.world.release_id)
        project_id = uuid4() if project == "unknown" else self.world.project_id
        response = self.client.post(f"/projects/{project_id}/embeddings/near-duplicates", json=body)
        return _validation(
            self._fold(self._answer(response, 200), lambda value: _near(self, value))
        )


class CliVerbs:
    def embed_assets(self: Any, assets: list[int | str]) -> Outcome:
        flags = [f"--asset={one}" for one in _assets(self.world, assets)]
        code, body = self._run("embed", "run", "--project", PROJECT, "--assets", *flags)
        return self._fold(code, body, lambda value: _run(self, value))

    def embed_confirmed_regions(
        self: Any, by: str = "batch", assets: list[int] | None = None
    ) -> Outcome:
        flags = (
            [f"--batch={self.world.batch_id}"]
            if by == "batch"
            else [f"--asset={one}" for one in _assets(self.world, assets or [])]
        )
        code, body = self._run("embed", "run", "--project", PROJECT, *flags)
        return self._fold(code, body, lambda value: _run(self, value))

    def embed_list(self: Any, asset: int | str = 0, mask_outside: bool = False) -> Outcome:
        code, body = self._run(
            "embed",
            "list",
            "--project",
            PROJECT,
            "--asset",
            str(ref(self.world, asset)),
            *(["--mask-outside"] if mask_outside else []),
        )
        return self._fold(code, body, lambda value: _listed(self, value))

    def embed_evidence(self: Any, mask_outside: bool = False) -> Outcome:
        code, body = self._run(
            "dataset",
            "embeddings",
            "--project",
            PROJECT,
            *(["--mask-outside"] if mask_outside else []),
        )
        return self._fold(code, body, lambda value: _evidence(self, value))

    def embed_outliers(self: Any, kind: str = "asset", k: int | None = None) -> Outcome:
        extra = [] if k is None else ["--k", str(k)]
        code, body = self._run("dataset", "outliers", "--project", PROJECT, "--kind", kind, *extra)
        return self._fold(code, body, lambda value: _outliers(self, value))

    def embed_representativeness(
        self: Any, kind: str = "asset", k: int | None = None, group_by: str | None = None
    ) -> Outcome:
        extra = ["--min-group-size", "2"]
        if k is not None:
            extra += ["--k", str(k)]
        if group_by is not None:
            extra += ["--group-by", group_by]
        code, body = self._run(
            "dataset", "representativeness", "--project", PROJECT, "--kind", kind, *extra
        )
        return self._fold(code, body, lambda value: _represented(self, value))

    def embed_subset(
        self: Any,
        budget: int = 2,
        kind: str = "asset",
        method: str | None = None,
        min_per_class: int | None = None,
    ) -> Outcome:
        extra = ["--method", method] if method is not None else []
        if min_per_class is not None:
            extra += ["--min-per-class", str(min_per_class)]
        code, body = self._run(
            "dataset",
            "subset",
            "--project",
            PROJECT,
            "--budget",
            str(budget),
            "--kind",
            kind,
            *extra,
        )
        return self._fold(code, body, lambda value: _subset(self, value))

    def embed_search(
        self: Any,
        subject: str = "asset-0",
        release: bool = False,
        classes: list[str] | None = None,
        splits: list[str] | None = None,
        exclude_self: bool = True,
        limit: int = 50,
        cursor: str | None = None,
        project: str = "known",
        min_side: int = 32,
        text: str | None = None,
        kind: str | None = None,
    ) -> Outcome:
        named = _subject(self.world, subject)
        flags = [
            *(["--asset", named["asset_id"]] if named["asset_id"] else []),
            *(["--annotation", named["annotation_id"]] if named["annotation_id"] else []),
            *(["--text", text] if text is not None else []),
            *(["--regions"] if kind == "region" else []),
            *(["--release", TAG] if release else []),
            *(f"--class={one}" for one in classes or []),
            *(f"--split={one}" for one in splits or []),
            *([] if exclude_self else ["--include-self"]),
            *([] if cursor is None else ["--cursor", cursor]),
            *("--limit", str(limit), "--min-side", str(min_side)),
        ]
        named_project = "no-such-project" if project == "unknown" else PROJECT
        code, body = self._run("embed", "search", "--project", named_project, *flags)
        return _validation(self._fold(code, body, lambda value: _searched(self, value)))

    def embed_near_duplicates(
        self: Any,
        kind: str = "asset",
        release: bool = False,
        threshold: float = 0.5,
        candidates: int = 10,
        project: str = "known",
    ) -> Outcome:
        flags = [
            *(["--regions"] if kind == "region" else []),
            *(["--release", TAG] if release else []),
            *("--threshold", str(threshold), "--candidates", str(candidates)),
        ]
        named_project = "no-such-project" if project == "unknown" else PROJECT
        code, body = self._run("embed", "near-duplicates", "--project", named_project, *flags)
        return _validation(self._fold(code, body, lambda value: _near(self, value)))

    def embed_projection(
        self: Any,
        kind: str = "asset",
        limit: int | None = None,
        k: int | None = 1,
        min_per_class: int | None = None,
        method: str | None = None,
    ) -> Outcome:
        extra = [] if limit is None else ["--limit", str(limit)]
        extra += [] if method is None else ["--method", method]
        extra += [] if k is None else ["--k", str(k)]
        if min_per_class is not None:
            extra += ["--min-per-class", str(min_per_class)]
        code, body = self._run(
            "dataset", "projection", "--project", PROJECT, "--kind", kind, *extra
        )
        return self._fold(code, body, lambda value: _projection(self, value))

    def release_split_leakage(
        self: Any,
        tag: str = SPLIT_TAG,
        threshold: float = 0.5,
        candidates: int = 10,
        project: str = "known",
        limit: int = 50,
        evidence: list[str] | None = None,
    ) -> Outcome:
        named_project = "no-such-project" if project == "unknown" else PROJECT
        code, body = self._run(
            "release",
            "split-leakage",
            tag,
            "--project",
            named_project,
            *("--threshold", str(threshold), "--candidates", str(candidates)),
            *("--limit", str(limit)),
            *(f"--evidence={one}" for one in evidence or []),
        )
        return _validation(self._fold(code, body, lambda value: _leaked(self, value)))


class McpVerbs:
    def embed_assets(self: Any, assets: list[int | str]) -> Outcome:
        return self._fold(
            "embed_assets",
            lambda value: _run(self, value),
            project=PROJECT,
            asset_ids=[str(one) for one in _assets(self.world, assets)],
        )

    def embed_confirmed_regions(
        self: Any, by: str = "batch", assets: list[int] | None = None
    ) -> Outcome:
        arguments: dict[str, Any] = {}
        if by in ("batch", "both"):
            arguments["batch_id"] = str(self.world.batch_id)
        if by in ("assets", "both"):
            arguments["asset_ids"] = [str(one) for one in _assets(self.world, assets or [])]
        return self._fold(
            "embed_confirmed_regions",
            lambda value: _run(self, value),
            project=PROJECT,
            **arguments,
        )

    def embed_list(self: Any, asset: int | str = 0, mask_outside: bool = False) -> Outcome:
        return self._fold(
            "list_asset_embeddings",
            lambda value: _listed(self, value),
            project=PROJECT,
            asset_id=str(ref(self.world, asset)),
            mask_outside=mask_outside,
        )

    def embed_evidence(self: Any, mask_outside: bool = False) -> Outcome:
        return self._fold(
            "get_embedding_evidence",
            lambda value: _evidence(self, value),
            project=PROJECT,
            mask_outside=mask_outside,
        )

    def embed_outliers(self: Any, kind: str = "asset", k: int | None = None) -> Outcome:
        extra = {} if k is None else {"k": k}
        return self._fold(
            "get_embedding_outliers",
            lambda value: _outliers(self, value),
            project=PROJECT,
            kind=kind,
            **extra,
        )

    def embed_representativeness(
        self: Any, kind: str = "asset", k: int | None = None, group_by: str | None = None
    ) -> Outcome:
        extra: dict[str, Any] = {} if k is None else {"k": k}
        if group_by is not None:
            extra["group_by"] = group_by
        return self._fold(
            "get_embedding_representativeness",
            lambda value: _represented(self, value),
            project=PROJECT,
            kind=kind,
            min_group_size=2,
            **extra,
        )

    def embed_subset(
        self: Any,
        budget: int = 2,
        kind: str = "asset",
        method: str | None = None,
        min_per_class: int | None = None,
    ) -> Outcome:
        extra: dict[str, Any] = {} if method is None else {"method": method}
        if min_per_class is not None:
            extra["min_per_class"] = min_per_class
        return self._fold(
            "get_embedding_subset",
            lambda value: _subset(self, value),
            project=PROJECT,
            budget=budget,
            kind=kind,
            **extra,
        )

    def embed_search(
        self: Any,
        subject: str = "asset-0",
        release: bool = False,
        classes: list[str] | None = None,
        splits: list[str] | None = None,
        exclude_self: bool = True,
        limit: int = 50,
        cursor: str | None = None,
        project: str = "known",
        min_side: int = 32,
        text: str | None = None,
        kind: str | None = None,
    ) -> Outcome:
        named = {k: v for k, v in _subject(self.world, subject).items() if v is not None}
        return _validation(
            self._fold(
                "search_similar",
                lambda value: _searched(self, value),
                project="no-such-project" if project == "unknown" else PROJECT,
                min_side=min_side,
                **named,
                **({} if text is None else {"text": text}),
                **({} if kind is None else {"kind": kind}),
                **({"tag": TAG} if release else {}),
                classes=classes or [],
                splits=splits or [],
                exclude_self=exclude_self,
                limit=limit,
                **({} if cursor is None else {"cursor": cursor}),
            )
        )

    def embed_near_duplicates(
        self: Any,
        kind: str = "asset",
        release: bool = False,
        threshold: float = 0.5,
        candidates: int = 10,
        project: str = "known",
    ) -> Outcome:
        return _validation(
            self._fold(
                "find_near_duplicates",
                lambda value: _near(self, value),
                project="no-such-project" if project == "unknown" else PROJECT,
                kind=kind,
                **({"tag": TAG} if release else {}),
                threshold=threshold,
                candidates=candidates,
            )
        )

    def embed_projection(
        self: Any,
        kind: str = "asset",
        limit: int | None = None,
        k: int | None = 1,
        min_per_class: int | None = None,
        method: str | None = None,
    ) -> Outcome:
        given = {"limit": limit, "k": k, "min_per_class": min_per_class, "method": method}
        return self._fold(
            "get_embedding_projection",
            lambda value: _projection(self, value),
            project=PROJECT,
            kind=kind,
            **{name: value for name, value in given.items() if value is not None},
        )

    def release_split_leakage(
        self: Any,
        tag: str = SPLIT_TAG,
        threshold: float = 0.5,
        candidates: int = 10,
        project: str = "known",
        limit: int = 50,
        evidence: list[str] | None = None,
    ) -> Outcome:
        return _validation(
            self._fold(
                "find_split_leakage",
                lambda value: _leaked(self, value),
                project="no-such-project" if project == "unknown" else PROJECT,
                tag=tag,
                threshold=threshold,
                candidates=candidates,
                limit=limit,
                **({} if evidence is None else {"evidence": evidence}),
            )
        )


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "embed-assets",
        "promoted",
        "embed_assets",
        {"assets": [0, 1]},
        ALL,
        expected={"computed": 2, "reused": 0, "excluded": 0},
    ),
    Scenario(
        "embed-assets-reuses-what-is-stored",
        "promoted",
        "embed_assets",
        {"assets": [0, 1]},
        ALL,
        prepare=with_embedded_assets,
        expected={"computed": 1, "reused": 1},
    ),
    Scenario(
        "embed-assets-none",
        "promoted",
        "embed_assets",
        {"assets": []},
        ("sdk", "rest", "mcp"),
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        "embed-assets-unknown-asset",
        "promoted",
        "embed_assets",
        {"assets": ["unknown"]},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "embed-regions-of-a-batch",
        "promoted",
        "embed_confirmed_regions",
        {},
        ALL,
        expected={"computed": 3, "reused": 0, "excluded": 0},
    ),
    Scenario(
        "embed-regions-of-named-assets",
        "promoted",
        "embed_confirmed_regions",
        {"by": "assets", "assets": [0]},
        ALL,
        expected={"computed": 1},
    ),
    Scenario(
        "embed-regions-of-an-unconfirmed-batch",
        "open",
        "embed_confirmed_regions",
        {},
        ALL,
        expected={"computed": 0, "outcomes": []},
    ),
    Scenario(
        "embed-regions-naming-batch-and-assets",
        "promoted",
        "embed_confirmed_regions",
        {"by": "both", "assets": [0]},
        NO_CLI,
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        "embed-regions-naming-neither",
        "promoted",
        "embed_confirmed_regions",
        {"by": "neither"},
        NO_CLI,
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        MISSING_WEIGHTS,
        "promoted",
        "embed_confirmed_regions",
        {},
        ALL,
        refusal="INFERENCE_CONNECTION_NOT_SET_UP",
    ),
    Scenario(
        "embed-list",
        "promoted",
        "embed_list",
        {},
        ALL,
        prepare=with_embedded_regions_and_assets,
        expected={"items.0.current": True, "items.1.current": True},
    ),
    Scenario(
        "embed-list-under-another-region-rule",
        "promoted",
        "embed_list",
        {"mask_outside": True},
        ALL,
        prepare=with_embedded_regions_and_assets,
        expected={"items.0.current": True, "items.1.current": False},
    ),
    Scenario(
        "embed-list-unknown-asset",
        "promoted",
        "embed_list",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "embed-evidence-before-any-vector",
        "promoted",
        "embed_evidence",
        {},
        ALL,
        expected={"vectors_stored": 0, "regions_current": 0, "stale": []},
    ),
    Scenario(
        "embed-evidence-of-a-moved-region",
        "promoted",
        "embed_evidence",
        {},
        ALL,
        prepare=with_a_moved_region,
        expected={"vectors_stale": 1, "stale.0.reason": "region_changed", "truncated": False},
    ),
    Scenario(
        "embed-evidence-under-another-region-rule",
        "promoted",
        "embed_evidence",
        {"mask_outside": True},
        ALL,
        prepare=with_embedded_regions_and_assets,
        expected={"extraction.mask_outside": True, "assets_current": 1},
    ),
    Scenario(
        "embed-outliers-before-any-vector",
        "promoted",
        "embed_outliers",
        {},
        ALL,
        expected={"status": "not_enough_vectors", "current": 0, "outliers": []},
    ),
    Scenario(
        "embed-outliers-judged",
        "promoted",
        "embed_outliers",
        {"k": 2},
        ALL,
        prepare=with_every_asset_embedded,
        expected={"status": "judged", "stale": 0, "parameters.k": 2, "reason": None},
    ),
    Scenario(
        "embed-outliers-of-regions-too-few-to-judge",
        "promoted",
        "embed_outliers",
        {"kind": "region"},
        ALL,
        prepare=with_embedded_regions_and_assets,
        expected={"kind": "region", "current": 3, "status": "not_enough_vectors"},
    ),
    Scenario(
        "embed-outliers-a-moved-region-is-stale",
        "promoted",
        "embed_outliers",
        {"kind": "region", "k": 1},
        ALL,
        prepare=with_a_moved_region,
        expected={"current": 2, "stale": 1, "status": "judged"},
    ),
    Scenario(
        "embed-outliers-invalid-k",
        "promoted",
        "embed_outliers",
        {"k": 0},
        ALL,
        refusal="INVALID_OUTLIER_PARAMETERS",
    ),
    Scenario(
        "embed-representativeness-before-any-vector",
        "promoted",
        "embed_representativeness",
        {},
        ALL,
        expected={"status": "not_enough_vectors", "current": 0, "missing": 3},
    ),
    Scenario(
        "embed-representativeness-judged",
        "promoted",
        "embed_representativeness",
        {"k": 1},
        ALL,
        prepare=with_every_asset_embedded,
        expected={"status": "judged", "stale": 0, "missing": 0, "parameters.k": 1},
    ),
    Scenario(
        "embed-representativeness-of-regions-by-class",
        "promoted",
        "embed_representativeness",
        {"kind": "region", "k": 1, "group_by": "label_class"},
        ALL,
        prepare=with_embedded_regions_and_assets,
        expected={
            "kind": "region",
            "current": 3,
            "status": "judged",
            "parameters.group_by": "label_class",
        },
    ),
    Scenario(
        "embed-representativeness-by-class-needs-regions",
        "promoted",
        "embed_representativeness",
        {"group_by": "label_class"},
        ALL,
        refusal="INVALID_REPRESENTATIVENESS_PARAMETERS",
    ),
    Scenario(
        "embed-representativeness-invalid-k",
        "promoted",
        "embed_representativeness",
        {"k": 0},
        ALL,
        refusal="INVALID_REPRESENTATIVENESS_PARAMETERS",
    ),
    Scenario(
        "embed-subset-before-any-vector",
        "promoted",
        "embed_subset",
        {},
        ALL,
        expected={"status": "not_enough_vectors", "current": 0, "missing": 3, "selected": 0},
    ),
    Scenario(
        "embed-subset-previewed",
        "promoted",
        "embed_subset",
        {"budget": 2},
        ALL,
        prepare=with_every_asset_embedded,
        expected={
            "status": "judged",
            "preview": True,
            "selected": 2,
            "picked": [1, 2],
            "measured": ["kcenter", "random"],
            "parameters.method": "kcenter",
        },
    ),
    Scenario(
        "embed-subset-by-facility-location",
        "promoted",
        "embed_subset",
        {"budget": 1, "method": "facility"},
        ALL,
        prepare=with_every_asset_embedded,
        expected={"status": "judged", "selected": 1, "parameters.method": "facility"},
    ),
    Scenario(
        "embed-subset-of-regions-protects-each-class",
        "promoted",
        "embed_subset",
        {"budget": 2, "kind": "region"},
        ALL,
        prepare=with_embedded_regions_and_assets,
        expected={
            "kind": "region",
            "status": "judged",
            "selected": 2,
            "parameters.min_per_class": 1,
            "measured": ["kcenter", "random", "stratified"],
        },
    ),
    Scenario(
        "embed-subset-class-minimum-needs-regions",
        "promoted",
        "embed_subset",
        {"min_per_class": 1},
        ALL,
        refusal="INVALID_SUBSET_PARAMETERS",
    ),
    Scenario(
        "embed-subset-budget-above-the-vectors",
        "promoted",
        "embed_subset",
        {"budget": 50},
        ALL,
        prepare=with_every_asset_embedded,
        refusal="INVALID_SUBSET_PARAMETERS",
    ),
    Scenario(
        "embed-search-by-asset",
        "promoted",
        "embed_search",
        {},
        ALL,
        prepare=with_everything_embedded,
        expected={"subject_kind": "asset", "considered": 2, "size": 3, "paged": False},
    ),
    Scenario(
        "embed-search-keeping-the-subject",
        "promoted",
        "embed_search",
        {"exclude_self": False},
        ALL,
        prepare=with_everything_embedded,
        expected={"considered": 3, "hits.0.asset_id": "<asset-0>"},
    ),
    Scenario(
        "embed-search-one-page",
        "promoted",
        "embed_search",
        {"limit": 1},
        ALL,
        prepare=with_everything_embedded,
        expected={"considered": 2, "paged": True},
    ),
    Scenario(
        "embed-search-by-region",
        "promoted",
        "embed_search",
        {"subject": "label-1"},
        ALL,
        prepare=with_everything_embedded,
        expected={"subject_kind": "region", "considered": 2, "extraction.square": True},
    ),
    Scenario(
        "embed-search-a-class-no-candidate-holds",
        "promoted",
        "embed_search",
        {"classes": ["lane"]},
        ALL,
        prepare=with_everything_embedded,
        expected={"considered": 0, "hits": []},
    ),
    Scenario(
        "embed-search-a-release-by-asset",
        "released",
        "embed_search",
        {"release": True},
        ALL,
        prepare=with_everything_embedded,
        expected={"scope.kind": "release", "scope.id": "<release>", "considered": 2},
    ),
    Scenario(
        "embed-search-a-release-by-region",
        "released",
        "embed_search",
        {"subject": "label-0", "release": True},
        ALL,
        prepare=with_everything_embedded,
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        "embed-search-splits-of-the-trunk",
        "promoted",
        "embed_search",
        {"splits": ["train"]},
        ALL,
        prepare=with_everything_embedded,
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        "embed-search-naming-asset-and-annotation",
        "promoted",
        "embed_search",
        {"subject": "both"},
        ALL,
        prepare=with_everything_embedded,
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        "embed-search-without-a-vector",
        "promoted",
        "embed_search",
        {"subject": "asset-1"},
        ALL,
        prepare=with_embedded_assets,
        refusal="EMBEDDING_NOT_FOUND",
    ),
    Scenario(
        "embed-search-unknown-asset",
        "promoted",
        "embed_search",
        {"subject": "unknown-asset"},
        ALL,
        prepare=with_everything_embedded,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "embed-search-a-cursor-of-nothing",
        "promoted",
        "embed_search",
        {"cursor": "garbage"},
        ALL,
        prepare=with_everything_embedded,
        refusal="ANALYTICS_TOKEN_INVALID",
    ),
    Scenario(
        "embed-search-by-text",
        "promoted",
        "embed_search",
        {"subject": "none", "text": "A red car"},
        ALL,
        prepare=with_everything_embedded,
        expected={
            "subject_kind": "asset",
            "considered": 3,
            "size": 3,
            "text.text": "A red car",
            "text.language": "en",
            "text.model.preprocessing_hash": "text-p",
        },
    ),
    Scenario(
        "embed-search-regions-by-text",
        "promoted",
        "embed_search",
        {"subject": "none", "text": "a red car", "kind": "region"},
        ALL,
        prepare=with_everything_embedded,
        expected={"subject_kind": "region", "considered": 3, "extraction.square": True},
    ),
    Scenario(
        "embed-search-a-release-by-text",
        "released",
        "embed_search",
        {"subject": "none", "text": "a red car", "release": True},
        ALL,
        prepare=with_everything_embedded,
        expected={"scope.kind": "release", "considered": 3},
    ),
    Scenario(
        "embed-search-by-text-one-class",
        "promoted",
        "embed_search",
        {"subject": "none", "text": "a red car", "classes": ["lane"]},
        ALL,
        prepare=with_everything_embedded,
        expected={"considered": 0, "hits": []},
    ),
    Scenario(
        "embed-search-by-a-blank-text",
        "promoted",
        "embed_search",
        {"subject": "none", "text": "   "},
        ALL,
        prepare=with_everything_embedded,
        refusal="TEXT_QUERY_INVALID",
    ),
    Scenario(
        "embed-search-by-a-text-with-a-control-character",
        "promoted",
        "embed_search",
        {"subject": "none", "text": "a red\tcar"},
        ALL,
        prepare=with_everything_embedded,
        refusal="TEXT_QUERY_INVALID",
    ),
    Scenario(
        "embed-search-by-a-text-over-the-token-window",
        "promoted",
        "embed_search",
        {"subject": "none", "text": " ".join(["car"] * 64)},
        ALL,
        prepare=with_everything_embedded,
        refusal="TEXT_QUERY_INVALID",
    ),
    Scenario(
        "embed-search-by-text-beside-an-asset",
        "promoted",
        "embed_search",
        {"text": "a red car"},
        ALL,
        prepare=with_everything_embedded,
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        "embed-search-a-kind-without-text",
        "promoted",
        "embed_search",
        {"kind": "region"},
        ALL,
        prepare=with_everything_embedded,
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        FOREIGN_TEXT_ENCODER,
        "promoted",
        "embed_search",
        {"subject": "none", "text": "a red car"},
        ALL,
        prepare=with_everything_embedded,
        refusal="TEXT_ENCODER_UNSUPPORTED",
    ),
    Scenario(
        TEXT_WEIGHTS_MISSING,
        "promoted",
        "embed_search",
        {"subject": "none", "text": "a red car"},
        ALL,
        prepare=with_everything_embedded,
        refusal="INFERENCE_CONNECTION_NOT_SET_UP",
    ),
    Scenario(
        "embed-search-unknown-project-naming-no-subject",
        "promoted",
        "embed_search",
        {"project": "unknown", "subject": "none"},
        ALL,
        prepare=with_everything_embedded,
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        "embed-search-unknown-project-with-limit-zero",
        "promoted",
        "embed_search",
        {"project": "unknown", "limit": 0},
        ALL,
        prepare=with_everything_embedded,
        refusal="VALIDATION_ERROR",
    ),
    Scenario(
        "embed-search-unknown-project-with-min-side-zero",
        "promoted",
        "embed_search",
        {"project": "unknown", "min_side": 0},
        ALL,
        prepare=with_everything_embedded,
        refusal="VALIDATION_ERROR",
    ),
    Scenario(
        "embed-search-unknown-project",
        "promoted",
        "embed_search",
        {"project": "unknown"},
        ALL,
        prepare=with_everything_embedded,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "embed-near-duplicates-of-images",
        "promoted",
        "embed_near_duplicates",
        {},
        ALL,
        prepare=with_everything_embedded,
        expected={
            "subject_kind": "asset",
            "vectors": 3,
            "unembedded": 0,
            "exact": [],
            "groups_total": 1,
            "bridges_total": 0,
        },
    ),
    Scenario(
        "embed-near-duplicates-at-a-strict-threshold",
        "promoted",
        "embed_near_duplicates",
        {"threshold": 1.0},
        ALL,
        prepare=with_everything_embedded,
        expected={"groups": [], "bridges": [], "threshold": 1.0},
    ),
    Scenario(
        "embed-near-duplicates-of-regions",
        "promoted",
        "embed_near_duplicates",
        {"kind": "region", "candidates": 1},
        ALL,
        prepare=with_everything_embedded,
        expected={"subject_kind": "region", "vectors": 3, "extraction.square": True},
    ),
    Scenario(
        "embed-near-duplicates-before-any-vector",
        "promoted",
        "embed_near_duplicates",
        {},
        ALL,
        expected={"vectors": 0, "unembedded": 3, "groups": []},
    ),
    Scenario(
        "embed-near-duplicates-of-a-release",
        "released",
        "embed_near_duplicates",
        {"release": True},
        ALL,
        prepare=with_everything_embedded,
        expected={"scope.kind": "release", "scope.id": "<release>", "vectors": 3},
    ),
    Scenario(
        "embed-near-duplicates-of-a-release-by-region",
        "released",
        "embed_near_duplicates",
        {"kind": "region", "release": True},
        ALL,
        prepare=with_everything_embedded,
        refusal="EMBEDDING_INVALID",
    ),
    Scenario(
        "embed-near-duplicates-unknown-project-with-a-loose-threshold",
        "promoted",
        "embed_near_duplicates",
        {"project": "unknown", "threshold": 0.2},
        ALL,
        prepare=with_everything_embedded,
        refusal="VALIDATION_ERROR",
    ),
    Scenario(
        "embed-near-duplicates-unknown-project-with-no-candidates",
        "promoted",
        "embed_near_duplicates",
        {"project": "unknown", "candidates": 0},
        ALL,
        prepare=with_everything_embedded,
        refusal="VALIDATION_ERROR",
    ),
    Scenario(
        "embed-near-duplicates-unknown-project",
        "promoted",
        "embed_near_duplicates",
        {"project": "unknown"},
        ALL,
        prepare=with_everything_embedded,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "embed-projection-before-any-vector",
        "promoted",
        "embed_projection",
        {},
        ALL,
        expected={"status": "not_enough_vectors", "current": 0, "missing": 3, "plotted": 0},
    ),
    Scenario(
        "embed-projection-of-assets",
        "promoted",
        "embed_projection",
        {},
        ALL,
        prepare=with_every_asset_embedded,
        expected={
            "status": "projected",
            "read_only": True,
            "current": 3,
            "sampled": 3,
            "compared": 3,
            "plotted": 3,
            "parameters.method": "pca",
            "k": 1,
            "selected": [
                {"asset_id": f"<asset-{n}>", "annotation_id": None, "label_class": None}
                | {"occurrence": False}
                for n in range(3)
            ],
        },
    ),
    Scenario(
        "embed-projection-with-a-limit-equal-to-the-vectors-samples-nothing",
        "promoted",
        "embed_projection",
        {"limit": 3, "k": 1},
        ALL,
        prepare=with_every_asset_embedded,
        expected={"status": "projected", "current": 3, "sampled": 3, "plotted": 3},
    ),
    Scenario(
        "embed-projection-of-regions-keeps-each-class",
        "promoted",
        "embed_projection",
        {"kind": "region"},
        ALL,
        prepare=with_everything_embedded,
        expected={
            "kind": "region",
            "status": "projected",
            "parameters.min_per_class": 1,
            "plotted": 3,
            "selected": [
                {"asset_id": f"<asset-{n}>", "annotation_id": f"<label-{n}>", "label_class": "sign"}
                | {"occurrence": False}
                for n in range(3)
            ],
        },
    ),
    Scenario(
        "embed-projection-class-minimum-needs-regions",
        "promoted",
        "embed_projection",
        {"min_per_class": 1},
        ALL,
        refusal="INVALID_PROJECTION_PARAMETERS",
    ),
    Scenario(
        "embed-projection-limit-below-the-bound",
        "promoted",
        "embed_projection",
        {"limit": 2},
        ALL,
        refusal="INVALID_PROJECTION_PARAMETERS",
    ),
    Scenario(
        "release-split-leakage",
        "released",
        "release_split_leakage",
        {},
        NO_REST,
        prepare=with_a_split_embedded,
        expected={"near_duplicate_status": "computed", "assets": 3, "vectors": 3},
    ),
    Scenario(
        "release-split-leakage-cut-to-one",
        "released",
        "release_split_leakage",
        {"limit": 1},
        NO_REST,
        prepare=with_a_split_embedded,
        expected={"listed": 1, "findings_total": 3, "truncated": True},
    ),
    Scenario(
        "release-split-leakage-of-near-duplicates-only",
        "released",
        "release_split_leakage",
        {"evidence": ["near_duplicate"]},
        NO_REST,
        prepare=with_a_split_embedded,
        expected={"evidence": ["near_duplicate"], "listed": 3, "near_duplicate_total": 3},
    ),
    Scenario(
        "release-split-leakage-at-a-strict-threshold",
        "released",
        "release_split_leakage",
        {"threshold": 1.0, "candidates": 1},
        NO_REST,
        prepare=with_a_split_embedded,
        expected={"findings": [], "near_duplicate_total": 0, "threshold": 1.0},
    ),
    Scenario(
        "release-split-leakage-before-any-vector",
        "released",
        "release_split_leakage",
        {},
        NO_REST,
        prepare=publish_split,
        expected={"near_duplicate_status": "no_vectors", "vectors": 0, "unembedded": 3},
    ),
    Scenario(
        "release-split-leakage-without-a-recipe",
        "released",
        "release_split_leakage",
        {"tag": TAG},
        NO_REST,
        prepare=with_everything_embedded,
        refusal="NO_SPLIT_RECIPE",
    ),
    Scenario(
        "release-split-leakage-unknown-tag",
        "released",
        "release_split_leakage",
        {"tag": "nope"},
        NO_REST,
        refusal="RELEASE_NOT_FOUND",
    ),
    Scenario(
        "release-split-leakage-unknown-project",
        "released",
        "release_split_leakage",
        {"project": "unknown"},
        NO_REST,
        prepare=publish_split,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "release-split-leakage-unknown-project-with-a-loose-threshold",
        "released",
        "release_split_leakage",
        {"project": "unknown", "threshold": 0.2},
        NO_REST,
        prepare=publish_split,
        refusal="VALIDATION_ERROR",
    ),
    Scenario(
        "embed-projection-unknown-method",
        "promoted",
        "embed_projection",
        {"method": "umap"},
        ALL,
        prepare=with_every_asset_embedded,
        refusal="INVALID_PROJECTION_PARAMETERS",
    ),
    Scenario(
        "embed-projection-names-its-method",
        "promoted",
        "embed_projection",
        {"method": "pca"},
        ALL,
        prepare=with_every_asset_embedded,
        expected={"status": "projected", "parameters.method": "pca"},
    ),
)
