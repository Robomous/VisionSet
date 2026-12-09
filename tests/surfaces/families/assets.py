"""Behavioral parity scenarios for the `assets` operation family (#1627).

What a project has ingested, read four ways: the listing, one asset, the batches and sequence
occurrences that hold it, its bytes, its preview, a scan's points, and the pass that renders the
previews an asset is missing.
"""

from __future__ import annotations

import base64
import hashlib
import struct
from typing import Any
from uuid import uuid4

from tests.fixtures.media import write_image
from tests.fixtures.point_clouds import pcd_ascii
from tests.mcp._flow import call as mcp_call
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import PROJECT, Outcome, _envelope, ok, plain
from tests.surfaces._world import DRAFT, World, write_folder
from tests.surfaces.families import _ingest_runs as runs
from tests.surfaces.families.sources import project_ref, ref, with_scans

from visionset import wire
from visionset.kernel.domain import Asset, ImageFormat, ScanFrame, media_type_of
from visionset.kernel.ports import THUMBNAIL_FORMAT
from visionset.kernel.services import (
    DatasetService,
    IngestService,
    JobService,
    ProjectService,
    SourceService,
    WorkspaceService,
)

CLOCKS = {"ingested_at", "registered_at"}
DENSE = 1500
BUDGET = 1000


def _doc(value: Any) -> Any:
    """A wire document without the clocks the surfaces stamp."""
    if isinstance(value, dict):
        return {k: _doc(v) for k, v in value.items() if k not in CLOCKS}
    if isinstance(value, list):
        return [_doc(v) for v in value]
    return value


def _batches(value: dict[str, Any]) -> dict[str, Any]:
    """The batches without `delete`, which MCP leaves out of `allowed_actions`.

    `allowed_actions` lists `delete` only where a delete tool is registered (docs/content/mcp.md),
    which is not the case for the default MCP server this scenario drives.
    """
    return {
        **value,
        "items": [
            {**item, "allowed_actions": [a for a in item["allowed_actions"] if a != "delete"]}
            for item in value["items"]
        ],
    }


def with_other_project(world: World) -> None:
    """A second project with an asset of its own: ``<other>`` and ``<other-asset>``."""
    directory = write_folder(world.root.parent / "elsewhere", "fresh")
    with WorkspaceService.open(world.root) as workspace:
        other = ProjectService(workspace).create("other")
        source = SourceService(workspace).register_images(other.id, directory, display_name="far")
        ingest = IngestService(workspace)
        ingest.ingest(source.id, batch_name="far-batch")
        (asset, *_) = ingest.assets(other.id)
    world.named["other"] = other.id
    world.named["other-source"] = source.id
    world.named["other-asset"] = asset.id


def with_named_source(world: World) -> None:
    runs.named_run(world)


def with_unrendered(world: World) -> None:
    """Two assets holding bytes and no preview and one whose bytes are gone, in no batch."""
    assert world.project_id is not None
    runs.named_run(world)
    gone: str | None = None
    with WorkspaceService.open(world.root) as workspace:
        for name, seed in (("planted-0", 21), ("planted-1", 22), ("planted-gone", 23)):
            path = write_image(world.root.parent / "planted" / f"{name}.png", seed=seed)
            with workspace.unit_of_work() as uow, path.open("rb") as handle:
                asset = uow.assets.add(
                    Asset(
                        project_id=world.project_id,
                        content_hash=workspace.blob_store.put(handle),
                        uri=str(path),
                        format=ImageFormat.PNG,
                        width=32,
                        height=24,
                    )
                )
            world.named[name] = asset.id
            if name == "planted-gone":
                gone = asset.content_hash
    assert gone is not None
    (world.root / "blobs" / gone[:2] / gone[2:4] / gone).unlink()


def with_dense_scan(world: World) -> None:
    """Scans and one dense scan that a budget of 1000 has to thin: ``<dense-0>``."""
    with_scans(world)
    assert world.project_id is not None
    directory = world.root.parent / "dense"
    directory.mkdir(parents=True, exist_ok=True)
    points = tuple((float(i % 97), float(i % 31), float(i % 7) / 2) for i in range(DENSE))
    (directory / "all.pcd").write_bytes(pcd_ascii(points))
    with WorkspaceService.open(world.root) as workspace:
        source = SourceService(workspace).register_point_clouds(
            world.project_id, directory, frame=ScanFrame.LIDAR_FLU, display_name="dense"
        )
        ingest = IngestService(workspace)
        ingest.ingest(source.id, batch_name="dense")
        (asset,) = ingest.assets(world.project_id, source_id=source.id)
    world.named["dense-0"] = asset.id


def _name_frames(world: World) -> None:
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        found = [
            a
            for a in IngestService(workspace).assets(world.project_id)
            if a.frame_index is not None
        ]
    for asset in found:
        world.named[f"frame-{asset.frame_index}"] = asset.id


def with_clip(world: World) -> None:
    runs.with_session(frames=(0, 1, 2, 3), end="commit")(world)
    _name_frames(world)


def with_two_clips(world: World) -> None:
    """Two clips with the same four frames: each frame is one asset at an occurrence of both."""
    runs.with_session(frames=(0, 1, 2, 3), end="commit")(world)
    first = world.named["import-source"]
    runs.with_session(frames=(0, 1, 2, 3), end="commit")(world)
    world.named["first-clip"] = first
    _name_frames(world)


def _vspc(buffer: bytes) -> dict[str, Any]:
    """A VSPC buffer as the rows and columns MCP answers: absolute positions, then the extras."""
    magic, version, count, flags = struct.unpack("<4sIII", buffer[:16])
    assert (magic, version) == (b"VSPC", 1)
    offset = 16
    origin = (0.0, 0.0, 0.0)
    if flags & 4:
        origin = struct.unpack("<3d", buffer[offset : offset + 24])
        offset += 24
    positions = struct.unpack(f"<{3 * count}f", buffer[offset : offset + 12 * count])
    offset += 12 * count
    intensity = None
    if flags & 1:
        intensity = struct.unpack(f"<{count}f", buffer[offset : offset + 4 * count])
        offset += 4 * count
    rgb = buffer[offset : offset + 3 * count] if flags & 2 else None
    rows = []
    for i in range(count):
        row = [origin[0] + positions[3 * i], origin[1] + positions[3 * i + 1]]
        row.append(origin[2] + positions[3 * i + 2])
        if intensity is not None:
            row.append(intensity[i])
        if rgb is not None:
            row.extend(float(c) for c in rgb[3 * i : 3 * i + 3])
        rows.append(row)
    columns = [
        "x",
        "y",
        "z",
        *(["intensity"] if intensity else []),
        *(["r", "g", "b"] if rgb else []),
    ]
    return {"columns": columns, "returned": count, "points": rows}


def _bytes_outcome(
    surface: Any, asset_id: str, media_type: str, data: bytes, content_hash: str | None
) -> Outcome:
    return ok(
        asset_id=surface._scrub(asset_id),
        media_type=media_type,
        bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        content_hash=content_hash,
    )


def _page(surface: Any, found: dict[str, Any]) -> Outcome:
    return ok(page=surface._scrub(_doc(found)))


_SOURCE = {"source": "source"}
_FROM = (with_named_source,)

SCENARIOS: tuple[Scenario, ...] = (
    Scenario("asset-list", "open", "asset_list", {}, ALL, prepare=with_named_source),
    Scenario(
        "asset-list-images-and-scans",
        "open",
        "asset_list",
        {},
        ALL,
        prepare=with_scans,
    ),
    Scenario(
        "asset-list-of-one-source",
        "open",
        "asset_list",
        {"source": "scans"},
        ALL,
        prepare=with_scans,
    ),
    Scenario(
        "asset-list-a-window",
        "open",
        "asset_list",
        {"limit": 2, "offset": 1},
        ALL,
        prepare=with_scans,
    ),
    Scenario(
        "asset-list-past-the-end",
        "open",
        "asset_list",
        {"limit": 5, "offset": 9},
        ALL,
        prepare=with_named_source,
    ),
    Scenario("asset-list-none", "project", "asset_list", {}, ALL),
    Scenario(
        "asset-list-unknown-project",
        "open",
        "asset_list",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "asset-list-unknown-source",
        "open",
        "asset_list",
        {"source": "unknown"},
        ALL,
        refusal="SOURCE_NOT_FOUND",
    ),
    Scenario(
        "asset-list-of-another-projects-source",
        "open",
        "asset_list",
        {"source": "other-source"},
        ALL,
        prepare=with_other_project,
        refusal="SOURCE_NOT_FOUND",
    ),
    Scenario("asset-get", "open", "asset_get", {}, ALL, prepare=with_named_source),
    Scenario("asset-get-a-scan", "open", "asset_get", {"asset": "scan-1"}, ALL, prepare=with_scans),
    Scenario(
        "asset-get-a-frame",
        "open",
        "asset_get",
        {"asset": "frame-2"},
        ALL,
        prepare=with_clip,
    ),
    Scenario(
        "asset-get-unknown",
        "open",
        "asset_get",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "asset-get-in-an-unknown-project",
        "open",
        "asset_get",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "asset-get-another-projects-asset",
        "open",
        "asset_get",
        {"asset": "other-asset"},
        ALL,
        prepare=with_other_project,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario("asset-batches", "open", "asset_batches", {}, ALL),
    Scenario("asset-batches-of-a-draft-and-its-source-batch", DRAFT, "asset_batches", {}, ALL),
    Scenario("asset-batches-promoted", "promoted", "asset_batches", {}, ALL),
    Scenario("asset-batches-of-a-correction", "messy", "asset_batches", {}, ALL),
    Scenario(
        "asset-batches-none",
        "open",
        "asset_batches",
        {"asset": "planted-0"},
        ALL,
        prepare=with_unrendered,
    ),
    Scenario(
        "asset-batches-unknown",
        "open",
        "asset_batches",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "asset-batches-another-projects-asset",
        "open",
        "asset_batches",
        {"asset": "other-asset"},
        ALL,
        prepare=with_other_project,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "asset-occurrences-of-a-frame",
        "open",
        "asset_occurrences",
        {"asset": "frame-1"},
        ALL,
        prepare=with_clip,
    ),
    Scenario(
        "asset-occurrences-in-two-sequences",
        "open",
        "asset_occurrences",
        {"asset": "frame-3"},
        ALL,
        prepare=with_two_clips,
    ),
    Scenario("asset-occurrences-none", "open", "asset_occurrences", {}, ALL),
    Scenario(
        "asset-occurrences-unknown",
        "open",
        "asset_occurrences",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario("asset-content", "open", "asset_content", {}, ALL),
    Scenario(
        "asset-content-of-a-frame",
        "open",
        "asset_content",
        {"asset": "frame-0"},
        ALL,
        prepare=with_clip,
    ),
    Scenario(
        "asset-content-unknown",
        "open",
        "asset_content",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "asset-content-in-an-unknown-project",
        "open",
        "asset_content",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "asset-content-another-projects-asset",
        "open",
        "asset_content",
        {"asset": "other-asset"},
        ALL,
        prepare=with_other_project,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario("asset-thumbnail", "open", "asset_thumbnail", {}, ALL),
    Scenario(
        "asset-thumbnail-of-a-scan",
        "open",
        "asset_thumbnail",
        {"asset": "scan-0"},
        ALL,
        prepare=with_scans,
    ),
    Scenario(
        "asset-thumbnail-never-rendered",
        "open",
        "asset_thumbnail",
        {"asset": "planted-0"},
        ALL,
        prepare=with_unrendered,
        refusal="THUMBNAIL_NOT_CACHED",
    ),
    Scenario(
        "asset-thumbnail-unknown",
        "open",
        "asset_thumbnail",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "asset-thumbnail-another-projects-asset",
        "open",
        "asset_thumbnail",
        {"asset": "other-asset"},
        ALL,
        prepare=with_other_project,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario("asset-points", "open", "asset_points", {"asset": "scan-0"}, ALL, prepare=with_scans),
    Scenario(
        "asset-points-thinned-to-the-budget",
        "open",
        "asset_points",
        {"asset": "dense-0"},
        ALL,
        prepare=with_dense_scan,
    ),
    Scenario(
        "asset-points-of-an-image",
        "open",
        "asset_points",
        {"asset": 0},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "asset-points-unknown",
        "open",
        "asset_points",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "asset-points-another-projects-asset",
        "open",
        "asset_points",
        {"asset": "other-asset"},
        ALL,
        prepare=with_other_project,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "thumbnail-backfill-renders-what-is-missing",
        "open",
        "thumbnail_backfill",
        {},
        ALL,
        prepare=with_unrendered,
    ),
    Scenario("thumbnail-backfill-of-a-healthy-project", "open", "thumbnail_backfill", {}, ALL),
    Scenario("thumbnail-backfill-of-an-empty-project", "project", "thumbnail_backfill", {}, ALL),
    Scenario(
        "thumbnail-backfill-unknown-project",
        "open",
        "thumbnail_backfill",
        {"project": "unknown"},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
)


def _previews(world: World) -> list[Any]:
    """Which assets hold a preview after the pass, by name."""
    assert world.project_id is not None
    names = {str(a): f"asset-{i}" for i, a in enumerate(world.assets)}
    names.update({str(v): k for k, v in world.named.items()})
    with WorkspaceService.open(world.root) as workspace:
        found = IngestService(workspace).assets(world.project_id)
    return sorted((names.get(str(a.id), "?"), a.thumbnail_hash is not None) for a in found)


def _backfill(surface: Any, report: dict[str, Any]) -> Outcome:
    return ok(
        report=surface._scrub({**report, "unreadable": sorted(map(str, report["unreadable"]))}),
        previews=_previews(surface.world),
    )


class SdkVerbs:
    def _sdk_asset(self: Any, ws: WorkspaceService, project: str | None, one: Any) -> Asset:
        return IngestService(ws).asset(project_ref(self.world, project), ref(self.world, one))

    def asset_list(
        self: Any,
        *,
        project: str | None = None,
        source: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = IngestService(ws).assets(
                project_ref(self.world, project),
                source_id=None if source is None else ref(self.world, source),
            )
            # The kernel lists every asset; REST, the CLI and MCP each cut the window themselves.
            shown = found[offset : None if limit is None else offset + limit]
            return _page(
                self, {"items": [plain(wire.asset(a)) for a in shown], "total": len(found)}
            )

        return self._try(act)

    def asset_get(self: Any, asset: int | str = 0, *, project: str | None = None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            return ok(
                asset=self._scrub(_doc(plain(wire.asset(self._sdk_asset(ws, project, asset)))))
            )

        return self._try(act)

    def asset_batches(self: Any, asset: int | str = 0) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = self._sdk_asset(ws, None, asset)
            promoted = DatasetService(ws).promoted_asset_ids(self.world.project_id)
            held = JobService(ws).batches_holding(self.world.project_id, found.id)
            page = wire.page(
                [
                    wire.batch(
                        one.batch,
                        one.progress,
                        promoted=promoted,
                        pre_labeled=one.pre_label_run,
                        modalities=one.modalities,
                    )
                    for one in held
                ]
            )
            return ok(page=self._scrub(_batches(plain(page))))

        return self._try(act)

    def asset_occurrences(self: Any, asset: int | str = 0) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = self._sdk_asset(ws, None, asset)
            seen = SourceService(ws).asset_occurrences(found.id)
            return ok(page=self._scrub(plain(wire.page([wire.frame_occurrence(o) for o in seen]))))

        return self._try(act)

    def asset_content(self: Any, asset: int | str = 0, *, project: str | None = None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = self._sdk_asset(ws, project, asset)
            with IngestService(ws).open_content(found) as handle:
                data = handle.read()
            return _bytes_outcome(
                self, str(found.id), media_type_of(found.format), data, found.content_hash
            )

        return self._try(act)

    def asset_thumbnail(self: Any, asset: int | str = 0) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = self._sdk_asset(ws, None, asset)
            with IngestService(ws).open_thumbnail(found) as handle:
                data = handle.read()
            return _bytes_outcome(self, str(found.id), media_type_of(THUMBNAIL_FORMAT), data, None)

        return self._try(act)

    def asset_points(self: Any, asset: int | str = 0) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = ref(self.world, asset)
            sample = IngestService(ws).points(self.world.project_id, found, max_points=BUDGET)
            return ok(asset_id=self._scrub(str(found)), **_vspc(sample.encode()))

        return self._try(act)

    def thumbnail_backfill(self: Any, *, project: str | None = None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            report = IngestService(ws).backfill_thumbnails(project_ref(self.world, project))
            return _backfill(self, plain(wire.thumbnail_backfill(report)))

        return self._try(act)


class RestVerbs:
    def _assets_url(self: Any, project: str | None) -> str:
        return f"/projects/{project_ref(self.world, project)}/assets"

    def asset_list(
        self: Any,
        *,
        project: str | None = None,
        source: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> Outcome:
        params: dict[str, Any] = {"offset": offset}
        if limit is not None:
            params["limit"] = limit
        if source is not None:
            params["source_id"] = str(ref(self.world, source))
        answer = self._answer(self.client.get(self._assets_url(project), params=params), 200)
        return self._fold(answer, lambda page: _page(self, page))

    def asset_get(self: Any, asset: int | str = 0, *, project: str | None = None) -> Outcome:
        answer = self._answer(
            self.client.get(f"{self._assets_url(project)}/{ref(self.world, asset)}"), 200
        )
        return self._fold(answer, lambda one: ok(asset=self._scrub(_doc(one))))

    def asset_batches(self: Any, asset: int | str = 0) -> Outcome:
        answer = self._answer(
            self.client.get(f"{self._assets_url(None)}/{ref(self.world, asset)}/batches"), 200
        )
        return self._fold(answer, lambda page: ok(page=self._scrub(_batches(page))))

    def asset_occurrences(self: Any, asset: int | str = 0) -> Outcome:
        answer = self._answer(
            self.client.get(f"{self._assets_url(None)}/{ref(self.world, asset)}/occurrences"), 200
        )
        return self._fold(answer, lambda page: ok(page=self._scrub(page)))

    def _served(
        self: Any, route: str, asset: int | str, project: str | None, *, hashed: bool
    ) -> Outcome:
        one = ref(self.world, asset)
        response = self.client.get(f"{self._assets_url(project)}/{one}/{route}")
        if response.status_code != 200:
            return _envelope(response.json(), self.names)
        return _bytes_outcome(
            self,
            str(one),
            response.headers["content-type"],
            response.content,
            response.headers["etag"].strip('"') if hashed else None,
        )

    def asset_content(self: Any, asset: int | str = 0, *, project: str | None = None) -> Outcome:
        return self._served("content", asset, project, hashed=True)

    def asset_thumbnail(self: Any, asset: int | str = 0) -> Outcome:
        return self._served("thumbnail", asset, None, hashed=False)

    def asset_points(self: Any, asset: int | str = 0) -> Outcome:
        one = ref(self.world, asset)
        response = self.client.get(
            f"{self._assets_url(None)}/{one}/points", params={"max_points": BUDGET}
        )
        if response.status_code != 200:
            return _envelope(response.json(), self.names)
        return ok(asset_id=self._scrub(str(one)), **_vspc(response.content))

    def thumbnail_backfill(self: Any, *, project: str | None = None) -> Outcome:
        launched = self._answer(
            self.client.post(
                f"/projects/{project_ref(self.world, project)}/thumbnail-backfill-jobs"
            ),
            202,
        )
        if "refused" in launched:
            return launched
        job = self.client.get(f"/background-jobs/{launched['id']}").json()
        assert job["state"] == "succeeded", job
        return _backfill(self, job["result"])


class CliVerbs:
    def _project_flag(self: Any, project: str | None) -> str:
        return PROJECT if project is None else str(project_ref(self.world, project))

    def asset_list(
        self: Any,
        *,
        project: str | None = None,
        source: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> Outcome:
        flags = ["--offset", str(offset)]
        if limit is not None:
            flags += ["--limit", str(limit)]
        if source is not None:
            flags += ["--source", str(ref(self.world, source))]
        code, body = self._run("asset", "list", self._project_flag(project), *flags)
        return self._fold(code, body, lambda page: _page(self, page))

    def asset_get(self: Any, asset: int | str = 0, *, project: str | None = None) -> Outcome:
        code, body = self._run(
            "asset", "show", self._project_flag(project), str(ref(self.world, asset))
        )
        return self._fold(code, body, lambda one: ok(asset=self._scrub(_doc(one))))

    def asset_batches(self: Any, asset: int | str = 0) -> Outcome:
        code, body = self._run("asset", "batches", PROJECT, str(ref(self.world, asset)))
        return self._fold(code, body, lambda page: ok(page=self._scrub(_batches(page))))

    def asset_occurrences(self: Any, asset: int | str = 0) -> Outcome:
        code, body = self._run("track", "occurrences", "--asset", str(ref(self.world, asset)))
        return self._fold(code, body, lambda page: ok(page=self._scrub(page)))

    def _written(self: Any, command: str, asset: int | str, project: str | None, *more: str) -> Any:
        one = ref(self.world, asset)
        out = self.scratch / f"{command}-{uuid4().hex[:6]}"
        code, body = self._run(
            "asset", command, self._project_flag(project), str(one), "--output", str(out), *more
        )
        return one, out, code, body

    def asset_content(self: Any, asset: int | str = 0, *, project: str | None = None) -> Outcome:
        one, out, code, body = self._written("content", asset, project)
        return self._fold(
            code,
            body,
            lambda r: _bytes_outcome(
                self, r["asset_id"], r["media_type"], out.read_bytes(), r["content_hash"]
            ),
        )

    def asset_thumbnail(self: Any, asset: int | str = 0) -> Outcome:
        one, out, code, body = self._written("thumbnail", asset, None)
        return self._fold(
            code,
            body,
            lambda r: _bytes_outcome(self, r["asset_id"], r["media_type"], out.read_bytes(), None),
        )

    def asset_points(self: Any, asset: int | str = 0) -> Outcome:
        one, out, code, body = self._written("points", asset, None, "--max-points", str(BUDGET))
        return self._fold(
            code,
            body,
            lambda r: ok(asset_id=self._scrub(r["asset_id"]), **_vspc(out.read_bytes())),
        )

    def thumbnail_backfill(self: Any, *, project: str | None = None) -> Outcome:
        code, body = self._run("backfill-thumbnails", "--project", self._project_flag(project))
        return self._fold(code, body, lambda report: _backfill(self, report))


class McpVerbs:
    def _mcp_project(self: Any, project: str | None) -> str:
        return PROJECT if project is None else str(project_ref(self.world, project))

    def asset_list(
        self: Any,
        *,
        project: str | None = None,
        source: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> Outcome:
        return self._fold(
            "list_project_assets",
            lambda page: _page(self, page),
            project=self._mcp_project(project),
            source_id=None if source is None else str(ref(self.world, source)),
            limit=limit,
            offset=offset,
        )

    def asset_get(self: Any, asset: int | str = 0, *, project: str | None = None) -> Outcome:
        return self._fold(
            "get_asset",
            lambda one: ok(asset=self._scrub(_doc(one))),
            project=self._mcp_project(project),
            asset_id=str(ref(self.world, asset)),
        )

    def asset_batches(self: Any, asset: int | str = 0) -> Outcome:
        return self._fold(
            "list_asset_batches",
            lambda page: ok(page=self._scrub(_batches(page))),
            project=PROJECT,
            asset_id=str(ref(self.world, asset)),
        )

    def asset_occurrences(self: Any, asset: int | str = 0) -> Outcome:
        return self._fold(
            "list_asset_occurrences",
            lambda page: ok(page=self._scrub(page)),
            asset_id=str(ref(self.world, asset)),
        )

    def _seen(self: Any, asset: int | str, project: str | None, *, full: bool) -> Outcome:
        one = ref(self.world, asset)
        result = mcp_call(
            "get_asset_image",
            project=self._mcp_project(project),
            asset_id=str(one),
            full=full,
        )
        assert not result.is_error, result.content
        body = result.structured_content
        assert body is not None
        if "error" in body:
            return _envelope(body, self.names)
        image = result.content[0]
        return _bytes_outcome(
            self,
            body["asset_id"],
            image.mime_type,
            base64.b64decode(image.data),
            body["content_hash"] if full else None,
        )

    def asset_content(self: Any, asset: int | str = 0, *, project: str | None = None) -> Outcome:
        return self._seen(asset, project, full=True)

    def asset_thumbnail(self: Any, asset: int | str = 0) -> Outcome:
        return self._seen(asset, None, full=False)

    def asset_points(self: Any, asset: int | str = 0) -> Outcome:
        one = ref(self.world, asset)

        def shape(body: dict[str, Any]) -> Outcome:
            return ok(
                asset_id=self._scrub(body["asset_id"]),
                columns=body["columns"],
                returned=body["returned_points"],
                points=body["points"],
            )

        return self._fold(
            "get_asset_points",
            shape,
            project=PROJECT,
            asset_id=str(one),
            max_points=BUDGET,
        )

    def thumbnail_backfill(self: Any, *, project: str | None = None) -> Outcome:
        return self._fold(
            "backfill_thumbnails",
            lambda report: _backfill(self, report),
            project=self._mcp_project(project),
        )
