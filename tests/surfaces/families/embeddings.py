"""Behavioral parity scenarios for dataset embeddings (#1769), their evidence (#1844) and their
outliers (#1776), their representativeness (#1775) and their diverse subsets (#1777).

Embedding whole images, embedding the regions of confirmed assets, and listing what an asset
carries, with the same stand-in for the SigLIP 2 driver on every surface. A region's key holds
its annotation's id, which differs per workspace, so an outcome says whether it has a key and
never what it is.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
from tests.fixtures.embeddings import MODEL, FakeEmbedder, session_of
from tests.surfaces._scenario import ALL, NO_CLI, Scenario
from tests.surfaces._surfaces import PROJECT, Outcome, ok, plain
from tests.surfaces._world import World
from tests.surfaces.families.sources import ref

from visionset import wire
from visionset.kernel.domain import (
    EmbeddingSubject,
    EmbeddingSubjectKind,
    OutlierParameters,
    RegionExtraction,
    RepresentativenessParameters,
    SubsetParameters,
)
from visionset.kernel.services import (
    EmbeddingService,
    ProjectService,
    QualityService,
    WorkspaceService,
)

MISSING_WEIGHTS = "embed-weights-missing"


_SERVED: list[FakeEmbedder] = [FakeEmbedder()]


def _fake() -> FakeEmbedder:
    return _SERVED[0]


def serve_embedder(monkeypatch: pytest.MonkeyPatch, *, missing_weights: bool = False) -> None:
    fake = FakeEmbedder(missing_weights=missing_weights)
    _SERVED[0] = fake
    session = session_of(fake)
    for module in ("visionset.server.routes.embeddings", "visionset.mcp.embeddings"):
        monkeypatch.setattr(f"{module}.workspace_embedder", lambda ws: fake)
        monkeypatch.setattr(f"{module}.embedding_session", session)
    monkeypatch.setattr("visionset.cli.datasets.workspace_embedder", lambda ws: fake)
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
)
