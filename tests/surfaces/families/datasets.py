"""Behavioral parity scenarios for the `datasets` operation family (#1627)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import uuid4

from tests.surfaces._scenario import ALL, KERNEL_AND_HTTP, NO_MCP, Scenario
from tests.surfaces._surfaces import Outcome, ok
from tests.surfaces._world import PROJECT, World
from tests.surfaces.families._read import (
    SPLIT_TAG,
    add_lane_label,
    release_id,
    remove_first,
    shape,
    two_releases,
)

from visionset import wire
from visionset.kernel.services import (
    AnalyticsRefreshService,
    DatasetService,
    ImageMeasurementService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)

CLI_AND_MCP = ("cli", "mcp")
GHOST = "ghost"


_DATASET = {"id": "<dataset>", "project_id": "<project>", "name": PROJECT, "description": None}

SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "project-dataset-read",
        "project",
        "project_dataset_read",
        {"missing": False},
        NO_MCP,
        expected={"dataset": _DATASET},
    ),
    Scenario(
        "project-dataset-unknown-project",
        "project",
        "project_dataset_read",
        {"missing": True},
        NO_MCP,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "dataset-read",
        "project",
        "dataset_read",
        {"missing": None},
        NO_MCP,
        expected={"dataset": _DATASET},
    ),
    Scenario(
        "dataset-read-unknown-dataset",
        "project",
        "dataset_read",
        {"missing": "dataset"},
        KERNEL_AND_HTTP,
        refusal="DATASET_NOT_FOUND",
    ),
    Scenario(
        "dataset-read-unknown-project",
        "project",
        "dataset_read",
        {"missing": "project"},
        ("cli",),
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "dataset-stats-promoted",
        "promoted",
        "dataset_stats_read",
        {"missing": None},
        ALL,
        expected={
            "stats": {
                "dataset_id": "<dataset>",
                "asset_count": 3,
                "annotated_asset_count": 3,
                "annotation_count": 3,
                "sequenced_asset_count": 0,
                "group_labelled_asset_count": 0,
                "classes": [{"label_class": "sign", "annotations": 3, "assets": 3}],
            }
        },
    ),
    Scenario(
        "dataset-stats-counts-the-trunk-not-the-batch",
        "open",
        "dataset_stats_read",
        {"missing": None},
        ALL,
        expected={
            "stats": {
                **{"dataset_id": "<dataset>"},
                "asset_count": 0,
                "annotated_asset_count": 0,
                "annotation_count": 0,
                "sequenced_asset_count": 0,
                "group_labelled_asset_count": 0,
                "classes": [],
            }
        },
    ),
    Scenario(
        "dataset-stats-per-class",
        "promoted",
        "dataset_stats_read",
        {"missing": None},
        ALL,
        prepare=add_lane_label,
        expected={
            "stats": {
                "dataset_id": "<dataset>",
                "asset_count": 3,
                "annotated_asset_count": 3,
                "annotation_count": 4,
                "sequenced_asset_count": 0,
                "group_labelled_asset_count": 0,
                "classes": [
                    {"label_class": "lane", "annotations": 1, "assets": 1},
                    {"label_class": "sign", "annotations": 3, "assets": 3},
                ],
            }
        },
    ),
    Scenario(
        "dataset-stats-unknown-dataset",
        "project",
        "dataset_stats_read",
        {"missing": "dataset"},
        KERNEL_AND_HTTP,
        refusal="DATASET_NOT_FOUND",
    ),
    Scenario(
        "dataset-stats-unknown-project",
        "project",
        "dataset_stats_read",
        {"missing": "project"},
        CLI_AND_MCP,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario("dataset-assets-all", "promoted", "dataset_assets_read", {}, NO_MCP),
    Scenario("dataset-assets-empty-trunk", "schema", "dataset_assets_read", {}, NO_MCP),
    Scenario(
        "dataset-assets-a-page",
        "promoted",
        "dataset_assets_read",
        {"limit": 2, "offset": 1},
        NO_MCP,
    ),
    Scenario(
        "dataset-assets-offset-past-the-end",
        "promoted",
        "dataset_assets_read",
        {"offset": 7},
        NO_MCP,
    ),
    Scenario(
        "dataset-assets-by-file-name",
        "promoted",
        "dataset_assets_read",
        {"name": "STILL-1"},
        NO_MCP,
    ),
    Scenario(
        "dataset-assets-by-class",
        "promoted",
        "dataset_assets_read",
        {"label_classes": ["lane"]},
        NO_MCP,
        prepare=add_lane_label,
    ),
    Scenario(
        "dataset-assets-by-class-and-name",
        "promoted",
        "dataset_assets_read",
        {"label_classes": ["sign", "lane"], "name": "still-2"},
        NO_MCP,
        prepare=add_lane_label,
    ),
    Scenario(
        "dataset-assets-by-release",
        "promoted",
        "dataset_assets_read",
        {"release": "v1"},
        NO_MCP,
        prepare=two_releases,
    ),
    Scenario(
        "dataset-assets-by-the-other-release",
        "promoted",
        "dataset_assets_read",
        {"release": SPLIT_TAG},
        NO_MCP,
        prepare=two_releases,
    ),
    Scenario(
        "dataset-assets-unknown-release",
        "released",
        "dataset_assets_read",
        {"release": "nope"},
        NO_MCP,
        refusal="RELEASE_NOT_FOUND",
    ),
    Scenario(
        "dataset-assets-unknown-dataset",
        "project",
        "dataset_assets_read",
        {"missing": "dataset"},
        KERNEL_AND_HTTP,
        refusal="DATASET_NOT_FOUND",
    ),
    Scenario(
        "dataset-assets-unknown-project",
        "project",
        "dataset_assets_read",
        {"missing": "project"},
        ("cli",),
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "dataset-annotations-of-a-member",
        "promoted",
        "dataset_annotations_read",
        {"asset": 0},
        NO_MCP,
    ),
    Scenario(
        "dataset-annotations-of-another-member",
        "promoted",
        "dataset_annotations_read",
        {"asset": 2},
        NO_MCP,
    ),
    Scenario(
        "dataset-annotations-in-the-order-added",
        "promoted",
        "dataset_annotations_read",
        {"asset": 0},
        NO_MCP,
        prepare=add_lane_label,
    ),
    Scenario(
        "dataset-annotations-of-a-removed-member",
        "promoted",
        "dataset_annotations_read",
        {"asset": 0},
        NO_MCP,
        prepare=remove_first,
        refusal="ASSET_NOT_IN_DATASET",
    ),
    Scenario(
        "dataset-annotations-of-a-stranger",
        "promoted",
        "dataset_annotations_read",
        {"asset": None},
        NO_MCP,
        refusal="ASSET_NOT_IN_DATASET",
    ),
    Scenario(
        "dataset-annotations-unknown-dataset",
        "promoted",
        "dataset_annotations_read",
        {"asset": 0, "missing": "dataset"},
        KERNEL_AND_HTTP,
        refusal="DATASET_NOT_FOUND",
    ),
    Scenario(
        "dataset-annotations-unknown-project",
        "promoted",
        "dataset_annotations_read",
        {"asset": 0, "missing": "project"},
        ("cli",),
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "analytics-refresh-before-a-run",
        "promoted",
        "analytics_refresh_read",
        {},
        ALL,
        expected={"status": {"dataset_id": "<dataset>", "kept": 0, "current": False}},
    ),
    Scenario(
        "analytics-refresh-unknown-dataset",
        "project",
        "analytics_refresh_read",
        {"missing": "dataset"},
        KERNEL_AND_HTTP,
        refusal="DATASET_NOT_FOUND",
    ),
    Scenario(
        "analytics-refresh-computes-then-reuses-and-answers-alike",
        "promoted",
        "analytics_refresh_run",
        {},
        ALL,
        expected={
            "after.current": True,
            "all_kept": True,
            "runs.0.reused": 0,
            "runs.1.computed": 0,
            "rows": [["sign", 3, 3]],
        },
    ),
    Scenario(
        "analytics-refresh-run-unknown-dataset",
        "project",
        "analytics_refresh_run",
        {"missing": "dataset"},
        KERNEL_AND_HTTP,
        refusal="DATASET_NOT_FOUND",
    ),
    Scenario(
        "analytics-refresh-run-unknown-project",
        "project",
        "analytics_refresh_run",
        {"missing": "project"},
        CLI_AND_MCP,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario("image-measurements-before-a-pass", "promoted", "image_measurements_read", {}, ALL),
    Scenario(
        "image-measurements-unknown-dataset",
        "project",
        "image_measurements_read",
        {"missing": "dataset"},
        KERNEL_AND_HTTP,
        refusal="DATASET_NOT_FOUND",
    ),
    Scenario(
        "image-measurement-measures-then-reuses", "promoted", "image_measurement_run", {}, ALL
    ),
    Scenario(
        "image-measurement-unknown-dataset",
        "project",
        "image_measurement_run",
        {"missing": "dataset"},
        KERNEL_AND_HTTP,
        refusal="DATASET_NOT_FOUND",
    ),
    Scenario(
        "image-measurement-unknown-project",
        "project",
        "image_measurement_run",
        {"missing": "project"},
        CLI_AND_MCP,
        refusal="PROJECT_NOT_FOUND",
    ),
)


def _label_filters(
    limit: int | None, offset: int, name: str | None, label_classes: Sequence[str]
) -> dict[str, Any]:
    chosen: dict[str, Any] = {"limit": limit, "offset": offset, "q": name}
    chosen["label_class"] = list(label_classes)
    return {k: v for k, v in chosen.items() if v not in (None, [])}


def _unknown_dataset(world: World, missing: str | None) -> Any:
    return uuid4() if missing == "dataset" else world.dataset_id


def _status(surface: Any, body: Any) -> Any:
    """A status without its job: only REST queues one, the other surfaces measure inline."""
    return shape({k: v for k, v in body.items() if k != "job"}, surface.names)


def _refresh_status(surface: Any, body: Any) -> Any:
    """A status without its job, which only REST has, or its clock."""
    kept = {k: v for k, v in body.items() if k not in ("job", "computed_at", "answers")}
    return shape(kept, surface.names)


def _refreshed(surface: Any, runs: list[Any], after: Any) -> Outcome:
    answered = surface.analytics_query(metric="class_counts")
    return ok(
        runs=shape([{**run, "revision": "<revision>"} for run in runs], surface.names),
        after=_refresh_status(surface, after),
        all_kept=after["kept"] == after["answers"],
        rows=answered["ok"]["rows"],
    )


class SdkVerbs:
    def analytics_refresh_read(self, *, missing: str | None = None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = AnalyticsRefreshService(ws).status(_unknown_dataset(self.world, missing))
            return ok(status=_refresh_status(self, wire.analytics_refresh_status(found)))

        return self._try(act)

    def analytics_refresh_run(self, *, missing: str | None = None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            service = AnalyticsRefreshService(ws)
            dataset = _unknown_dataset(self.world, missing)
            runs = [wire.analytics_refresh_run(service.refresh(dataset)) for _ in range(2)]
            return _refreshed(self, runs, wire.analytics_refresh_status(service.status(dataset)))

        return self._try(act)

    def image_measurements_read(self, *, missing: str | None = None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = ImageMeasurementService(ws).status(_unknown_dataset(self.world, missing))
            return ok(status=_status(self, wire.image_measurement_status(found)))

        return self._try(act)

    def image_measurement_run(self, *, missing: str | None = None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            service = ImageMeasurementService(ws)
            dataset = _unknown_dataset(self.world, missing)
            runs = [wire.image_measurement_run(service.measure(dataset)) for _ in range(2)]
            return ok(runs=shape(runs, self.names))

        return self._try(act)

    def project_dataset_read(self, *, missing: bool) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            project = uuid4() if missing else self.world.project_id
            found = ProjectService(ws).get_dataset(project)
            return ok(dataset=shape(wire.dataset(found), self.names))

        return self._try(act)

    def dataset_read(self, *, missing: str | None) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI"

        def act(ws: WorkspaceService) -> Outcome:
            found = DatasetService(ws).get(_unknown_dataset(self.world, missing))
            return ok(dataset=shape(wire.dataset(found), self.names))

        return self._try(act)

    def dataset_stats_read(self, *, missing: str | None) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI"

        def act(ws: WorkspaceService) -> Outcome:
            found = DatasetService(ws).stats(_unknown_dataset(self.world, missing))
            return ok(stats=shape(wire.dataset_stats(found), self.names))

        return self._try(act)

    def dataset_assets_read(
        self,
        *,
        limit: int | None = None,
        offset: int = 0,
        name: str | None = None,
        label_classes: Sequence[str] = (),
        release: str | None = None,
        missing: str | None = None,
    ) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI"

        def act(ws: WorkspaceService) -> Outcome:
            dataset_id = _unknown_dataset(self.world, missing)
            datasets, releases = DatasetService(ws), ReleaseService(ws)
            datasets.get(dataset_id)
            only = (
                None
                if release is None
                else releases.member_asset_ids(dataset_id, release_id(self.world, release))
            )
            found, total = datasets.asset_page(
                dataset_id,
                limit=limit,
                offset=offset,
                name=name,
                label_classes=label_classes,
                only=only,
            )
            tags = releases.tags_naming(dataset_id, [one.asset.id for one in found])
            items = [
                wire.dataset_asset(
                    one.asset,
                    annotation_count=one.annotation_count,
                    label_classes=one.label_classes,
                    class_counts=one.class_counts,
                    promoted_at=one.promoted_at,
                    promoted_by_batch_id=one.promoted_by_batch_id,
                    release_tags=tags.get(one.asset.id, ()),
                )
                for one in found
            ]
            return ok(page=shape({"items": items, "total": total}, self.names))

        return self._try(act)

    def dataset_annotations_read(self, *, asset: int | None, missing: str | None = None) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI"

        def act(ws: WorkspaceService) -> Outcome:
            asset_id = uuid4() if asset is None else self._asset(asset)
            found = DatasetService(ws).annotations_for(
                _unknown_dataset(self.world, missing), asset_id
            )
            page = wire.page([wire.annotation(one) for one in found])
            return ok(page=shape(page, self.names))

        return self._try(act)


class RestVerbs:
    def analytics_refresh_read(self, *, missing: str | None = None) -> Outcome:
        dataset = _unknown_dataset(self.world, missing)
        response = self.client.get(f"/datasets/{dataset}/analytics-refresh")
        return self._fold(
            self._answer(response, 200), lambda body: ok(status=_refresh_status(self, body))
        )

    def analytics_refresh_run(self, *, missing: str | None = None) -> Outcome:
        url = f"/datasets/{_unknown_dataset(self.world, missing)}"
        runs = []
        for _ in range(2):
            launched = self._answer(self.client.post(f"{url}/analytics-refresh-jobs"), 202)
            if "refused" in launched:
                return launched
            job = self.client.get(f"/background-jobs/{launched['id']}").json()
            assert job["state"] == "succeeded", job
            runs.append(job["result"])
        return _refreshed(self, runs, self.client.get(f"{url}/analytics-refresh").json())

    def image_measurements_read(self, *, missing: str | None = None) -> Outcome:
        dataset = _unknown_dataset(self.world, missing)
        response = self.client.get(f"/datasets/{dataset}/image-measurements")
        return self._fold(self._answer(response, 200), lambda body: ok(status=_status(self, body)))

    def image_measurement_run(self, *, missing: str | None = None) -> Outcome:
        runs = []
        for _ in range(2):
            url = f"/datasets/{_unknown_dataset(self.world, missing)}/image-measurement-jobs"
            launched = self._answer(self.client.post(url), 202)
            if "refused" in launched:
                return launched
            job = self.client.get(f"/background-jobs/{launched['id']}").json()
            assert job["state"] == "succeeded", job
            runs.append(job["result"])
        return ok(runs=shape(runs, self.names))

    def _dsread(self, path: str, key: str, **params: Any) -> Outcome:
        response = self.client.get(path, params=params)
        return self._fold(
            self._answer(response, 200), lambda body: ok(**{key: shape(body, self.names)})
        )

    def project_dataset_read(self, *, missing: bool) -> Outcome:
        project = uuid4() if missing else self.world.project_id
        return self._dsread(f"/projects/{project}/dataset", "dataset")

    def dataset_read(self, *, missing: str | None) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI"
        return self._dsread(f"/datasets/{_unknown_dataset(self.world, missing)}", "dataset")

    def dataset_stats_read(self, *, missing: str | None) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI"
        return self._dsread(f"/datasets/{_unknown_dataset(self.world, missing)}/stats", "stats")

    def dataset_assets_read(
        self,
        *,
        limit: int | None = None,
        offset: int = 0,
        name: str | None = None,
        label_classes: Sequence[str] = (),
        release: str | None = None,
        missing: str | None = None,
    ) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI"
        params = _label_filters(limit, offset, name, label_classes)
        if release is not None:
            params["release_id"] = str(release_id(self.world, release))
        dataset = _unknown_dataset(self.world, missing)
        return self._dsread(f"/datasets/{dataset}/assets", "page", **params)

    def dataset_annotations_read(self, *, asset: int | None, missing: str | None = None) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI"
        asset_id = uuid4() if asset is None else self._asset(asset)
        dataset = _unknown_dataset(self.world, missing)
        return self._dsread(f"/datasets/{dataset}/assets/{asset_id}/annotations", "page")


class CliVerbs:
    def analytics_refresh_read(self, *, missing: str | None = None) -> Outcome:
        code, body = self._run(
            "dataset", "analytics-refresh", "--project", self._dsproject(missing)
        )
        return self._fold(code, body, lambda document: ok(status=_refresh_status(self, document)))

    def analytics_refresh_run(self, *, missing: str | None = None) -> Outcome:
        project = self._dsproject(missing)
        argv = ("dataset", "refresh-analytics", "--project", project)
        code, first = self._run(*argv)

        def rest(run: Any) -> Outcome:
            runs = [run, self._run(*argv)[1]]
            return _refreshed(
                self, runs, self._run("dataset", "analytics-refresh", "--project", project)[1]
            )

        return self._fold(code, first, rest)

    def image_measurements_read(self, *, missing: str | None = None) -> Outcome:
        code, body = self._run(
            "dataset", "image-measurements", "--project", self._dsproject(missing)
        )
        return self._fold(code, body, lambda document: ok(status=_status(self, document)))

    def image_measurement_run(self, *, missing: str | None = None) -> Outcome:
        argv = ("dataset", "measure-images", "--project", self._dsproject(missing))
        code, first = self._run(*argv)
        return self._fold(
            code, first, lambda run: ok(runs=shape([run, self._run(*argv)[1]], self.names))
        )

    def _dsread(self, key: str, *argv: str) -> Outcome:
        code, body = self._run(*argv)
        return self._fold(code, body, lambda document: ok(**{key: shape(document, self.names)}))

    def project_dataset_read(self, *, missing: bool) -> Outcome:
        return self._dsread("dataset", "project", "dataset", GHOST if missing else PROJECT)

    def dataset_read(self, *, missing: str | None) -> Outcome:
        assert missing != "dataset", "the CLI addresses the dataset through its project"
        return self._dsread("dataset", "dataset", "show", "--project", self._dsproject(missing))

    def dataset_stats_read(self, *, missing: str | None) -> Outcome:
        assert missing != "dataset", "the CLI addresses the dataset through its project"
        return self._dsread("stats", "dataset", "stats", "--project", self._dsproject(missing))

    def _dsproject(self, missing: str | None) -> str:
        return GHOST if missing == "project" else PROJECT

    def dataset_assets_read(
        self,
        *,
        limit: int | None = None,
        offset: int = 0,
        name: str | None = None,
        label_classes: Sequence[str] = (),
        release: str | None = None,
        missing: str | None = None,
    ) -> Outcome:
        assert missing != "dataset", "the CLI addresses the dataset through its project"
        flags = [
            *([] if limit is None else ["--limit", str(limit)]),
            "--offset",
            str(offset),
            *([] if name is None else ["--name", name]),
            *(arg for one in label_classes for arg in ("--label-class", one)),
            *([] if release is None else ["--release", release]),
        ]
        return self._dsread(
            "page", "dataset", "assets", "--project", self._dsproject(missing), *flags
        )

    def dataset_annotations_read(self, *, asset: int | None, missing: str | None = None) -> Outcome:
        assert missing != "dataset", "the CLI addresses the dataset through its project"
        asset_id = uuid4() if asset is None else self._asset(asset)
        return self._dsread(
            "page",
            "dataset",
            "annotations",
            str(asset_id),
            "--project",
            self._dsproject(missing),
        )


class McpVerbs:
    def analytics_refresh_read(self, *, missing: str | None = None) -> Outcome:
        return self._fold(
            "get_analytics_refresh",
            lambda body: ok(status=_refresh_status(self, body)),
            project=GHOST if missing == "project" else PROJECT,
        )

    def analytics_refresh_run(self, *, missing: str | None = None) -> Outcome:
        project = GHOST if missing == "project" else PROJECT
        runs: list[Any] = []
        outcome = self._fold(
            "refresh_analytics", lambda body: ok(run=runs.append(body)), project=project
        )
        if "refused" in outcome:
            return outcome
        self._fold("refresh_analytics", lambda body: ok(run=runs.append(body)), project=project)
        after: list[Any] = []
        self._fold("get_analytics_refresh", lambda body: ok(a=after.append(body)), project=project)
        return _refreshed(self, runs, after[0])

    def image_measurements_read(self, *, missing: str | None = None) -> Outcome:
        return self._fold(
            "get_image_measurements",
            lambda body: ok(status=_status(self, body)),
            project=GHOST if missing == "project" else PROJECT,
        )

    def image_measurement_run(self, *, missing: str | None = None) -> Outcome:
        project = GHOST if missing == "project" else PROJECT
        runs: list[Any] = []
        outcome = self._fold(
            "measure_images", lambda body: ok(run=runs.append(body)), project=project
        )
        if "refused" in outcome:
            return outcome
        self._fold("measure_images", lambda body: ok(run=runs.append(body)), project=project)
        return ok(runs=shape(runs, self.names))

    def dataset_stats_read(self, *, missing: str | None) -> Outcome:
        assert missing != "dataset", "MCP addresses the dataset through its project"
        return self._fold(
            "dataset_stats",
            lambda body: ok(stats=shape(body, self.names)),
            project=GHOST if missing == "project" else PROJECT,
        )
