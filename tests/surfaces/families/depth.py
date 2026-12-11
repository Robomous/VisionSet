"""Behavioral parity scenarios for an image asset's depth map (#1714).

Attaching one from each input the build reads, reading its descriptor and its bytes, and
clearing it. The same file is offered on every surface, so a content hash that agrees is the
same stored metres.
"""

from __future__ import annotations

import hashlib
import struct
from io import BytesIO
from math import nan
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from PIL import Image
from tests.inference.test_depth_estimation import (
    FAMILY,
    MODEL,
    REVISION,
    DepthDriver,
    Estimator,
    Pool,
    declaration,
)
from tests.surfaces._scenario import ALL, NO_MCP, NO_SDK, Scenario
from tests.surfaces._surfaces import PROJECT, Outcome, ok, plain
from tests.surfaces._world import World
from tests.surfaces.families.sources import ref, with_calibration, with_scans

from visionset import wire
from visionset.inference import registry
from visionset.inference.registry import Discovery
from visionset.kernel.domain import (
    DEPTH_MAGIC,
    ConnectionSetupState,
    ConnectionType,
    DepthConvention,
    DepthLoss,
    DepthLossKind,
    DepthOrigin,
    InferenceConnection,
    decode_depth,
    encode_depth,
)
from visionset.kernel.services import DepthService, WorkspaceService

WIDTH, HEIGHT = 32, 24


def _samples(width: int, height: int, *, zero: bool = False) -> list[float]:
    values = [1.0 + 0.25 * (i % 17) for i in range(width * height)]
    values[3] = nan
    if zero:
        values[5] = 0.0
    return values


def depth_file(kind: str) -> tuple[str, bytes]:
    """The file a scenario offers, by kind: its name and its bytes."""
    if kind in ("vsdepth", "wrong-size", "zero"):
        width, height = (WIDTH + 1, HEIGHT) if kind == "wrong-size" else (WIDTH, HEIGHT)
        values = _samples(width, height, zero=kind == "zero")
        return "depth.vsdepth", struct.pack("<8sII", DEPTH_MAGIC, width, height) + struct.pack(
            f"<{len(values)}f", *values
        )
    out = BytesIO()
    if kind == "tiff":
        values = _samples(WIDTH, HEIGHT)
        Image.frombytes("F", (WIDTH, HEIGHT), struct.pack(f"<{len(values)}f", *values)).save(
            out, format="TIFF"
        )
        return "depth.tiff", out.getvalue()
    assert kind == "png16", kind
    counts = [0 if i == 3 else 1000 + 37 * (i % 29) for i in range(WIDTH * HEIGHT)]
    Image.frombytes("I;16", (WIDTH, HEIGHT), struct.pack(f"<{len(counts)}H", *counts)).save(
        out, format="PNG"
    )
    return "depth.png", out.getvalue()


def with_depth(world: World) -> None:
    _, data = depth_file("vsdepth")
    with WorkspaceService.open(world.root) as workspace:
        DepthService(workspace).attach(world.project_id, world.assets[0], data, source="stereo")


def with_measured_depth(world: World) -> None:
    with_depth_connections(world)
    _, data = depth_file("vsdepth")
    with WorkspaceService.open(world.root) as workspace:
        DepthService(workspace).attach(
            world.project_id, world.assets[0], data, source="lidar", origin=DepthOrigin.MEASURED
        )


def with_estimated_and_measured_depth(world: World) -> None:
    """The first asset holds a model's estimate, the second a sensor's measurement."""
    _, data = depth_file("vsdepth")
    raster = decode_depth(data)
    with WorkspaceService.open(world.root) as workspace:
        depths = DepthService(workspace)
        depths.attach_estimate(
            world.project_id, world.assets[0], raster, source=f"{MODEL}@{REVISION}"
        )
        depths.attach(world.project_id, world.assets[1], data, origin=DepthOrigin.MEASURED)


def with_depth_connections(world: World) -> None:
    """A connection the curated checkpoint admits for depth, and one pinned to another revision."""
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        for key, revision in (("depth", REVISION), ("not-offered", "0" * 40)):
            world.named[key] = uow.inference_connections.add(
                InferenceConnection(
                    name=key,
                    connection_type=ConnectionType.LOCAL,
                    model_id=MODEL,
                    model_revision=revision,
                    model_family=FAMILY,
                    setup_state=ConnectionSetupState.READY,
                    device="cpu",
                    precision="fp32",
                )
            ).id


def serve_depth_estimator(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand in for the registered drivers and the resident pool with a metric depth model."""
    monkeypatch.setattr(
        registry,
        "_REGISTERED",
        [Discovery(providers={"test-depth": DepthDriver(declaration())}, skipped=())],
    )
    resampled = DepthLoss(kind=DepthLossKind.MODEL_RESAMPLED, reason="answered at 2 by 2")
    pool = Pool(Estimator(WIDTH, HEIGHT, conversions=(resampled,)))
    monkeypatch.setattr("visionset.inference.depth.resident", lambda: pool)


def _descriptor(value: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in value.items() if k != "created_at"}


def _attached(surface: Any, value: dict[str, Any]) -> Outcome:
    return ok(
        depth=surface._scrub(_descriptor(value["depth"])),
        losses=[loss["kind"] for loss in value["losses"]],
    )


def _bytes(surface: Any, asset_id: str, data: bytes) -> Outcome:
    return ok(
        asset_id=surface._scrub(asset_id),
        sha256=hashlib.sha256(data).hexdigest(),
        size=len(data),
    )


def _cleared(surface: Any, answer: Outcome, asset: int | str) -> Outcome:
    """A clear answers nothing to compare; what the asset carries after it is the outcome."""
    if "refused" in answer:
        return answer
    return ok(after=surface.depth_get(asset))


class _Options:
    @staticmethod
    def options(
        convention: str, scale: float | None, invalid_value: int | None, source: str | None
    ) -> dict[str, Any]:
        return {
            "convention": convention,
            "scale": scale,
            "invalid_value": invalid_value,
            "source": source,
        }


class SdkVerbs:
    def depth_get(self: Any, asset: int | str = 0) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = DepthService(ws).get(self.world.project_id, ref(self.world, asset))
            return ok(depth=self._scrub(_descriptor(plain(wire.asset_depth(found)))))

        return self._try(act)

    def depth_set(
        self: Any,
        file: str,
        asset: int | str = 0,
        convention: str = "z",
        scale: float | None = None,
        invalid_value: int | None = None,
        source: str | None = None,
        measured: bool = False,
    ) -> Outcome:
        _, data = depth_file(file)

        def act(ws: WorkspaceService) -> Outcome:
            attached = DepthService(ws).attach(
                self.world.project_id,
                ref(self.world, asset),
                data,
                convention=DepthConvention(convention),
                scale=scale,
                invalid_value=invalid_value,
                source=source,
                origin=DepthOrigin.MEASURED if measured else DepthOrigin.IMPORTED,
            )
            return _attached(self, plain(wire.depth_attachment(attached)))

        return self._try(act)

    def depth_clear(self: Any, asset: int | str = 0) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            DepthService(ws).remove(self.world.project_id, ref(self.world, asset))
            return ok()

        return _cleared(self, self._try(act), asset)

    def depth_data(self: Any, asset: int | str = 0) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            one = ref(self.world, asset)
            raster = DepthService(ws).read(self.world.project_id, one)
            return _bytes(self, str(one), encode_depth(raster))

        return self._try(act)


class RestVerbs:
    def _depth_url(self: Any, one: UUID) -> str:
        return f"/projects/{self.world.project_id}/assets/{one}/depth"

    def depth_get(self: Any, asset: int | str = 0) -> Outcome:
        answer = self._answer(self.client.get(self._depth_url(ref(self.world, asset))), 200)
        return self._fold(answer, lambda found: ok(depth=self._scrub(_descriptor(found))))

    def depth_set(
        self: Any,
        file: str,
        asset: int | str = 0,
        convention: str = "z",
        scale: float | None = None,
        invalid_value: int | None = None,
        source: str | None = None,
        measured: bool = False,
    ) -> Outcome:
        name, data = depth_file(file)
        form = {
            key: str(value)
            for key, value in _Options.options(convention, scale, invalid_value, source).items()
            if value is not None
        }
        if measured:
            form["measured"] = "true"
        response = self.client.put(
            self._depth_url(ref(self.world, asset)),
            files={"file": (name, data, "application/octet-stream")},
            data=form,
        )
        return self._fold(self._answer(response, 200), lambda value: _attached(self, value))

    def depth_estimate(
        self: Any, connection: str = "depth", asset: int | str = 0, replace_supplied: bool = False
    ) -> Outcome:
        body: dict[str, Any] = {"connection_id": str(self.world.named[connection])}
        if replace_supplied:
            body["replace_supplied"] = True
        response = self.client.post(
            f"{self._depth_url(ref(self.world, asset))}/estimate", json=body
        )
        return self._fold(self._answer(response, 200), lambda value: _attached(self, value))

    def depth_clear(self: Any, asset: int | str = 0) -> Outcome:
        answer = self._answer(self.client.delete(self._depth_url(ref(self.world, asset))), 204)
        return _cleared(self, self._fold(answer, lambda _: ok()), asset)

    def depth_data(self: Any, asset: int | str = 0) -> Outcome:
        one = ref(self.world, asset)
        response = self.client.get(f"{self._depth_url(one)}/data")
        if response.status_code != 200:
            return self._answer(response, 200)
        assert response.headers["content-type"] == "application/octet-stream"
        assert response.headers["etag"] == f'"{hashlib.sha256(response.content).hexdigest()}"'
        return _bytes(self, str(one), response.content)


class CliVerbs:
    def depth_get(self: Any, asset: int | str = 0) -> Outcome:
        code, body = self._run(
            "depth", "show", "--project", PROJECT, "--asset", str(ref(self.world, asset))
        )
        return self._fold(code, body, lambda found: ok(depth=self._scrub(_descriptor(found))))

    def depth_set(
        self: Any,
        file: str,
        asset: int | str = 0,
        convention: str = "z",
        scale: float | None = None,
        invalid_value: int | None = None,
        source: str | None = None,
        measured: bool = False,
    ) -> Outcome:
        name, data = depth_file(file)
        path = Path(self.scratch) / name
        path.write_bytes(data)
        flags = ["--convention", convention]
        if scale is not None:
            flags += ["--scale", str(scale)]
        if invalid_value is not None:
            flags += ["--invalid-value", str(invalid_value)]
        if source is not None:
            flags += ["--source", source]
        if measured:
            flags.append("--measured")
        code, body = self._run(
            "depth",
            "set",
            str(path),
            "--project",
            PROJECT,
            "--asset",
            str(ref(self.world, asset)),
            *flags,
        )
        return self._fold(code, body, lambda value: _attached(self, value))

    def depth_estimate(
        self: Any, connection: str = "depth", asset: int | str = 0, replace_supplied: bool = False
    ) -> Outcome:
        code, body = self._run(
            "depth",
            "estimate",
            str(self.world.named[connection]),
            "--project",
            PROJECT,
            "--asset",
            str(ref(self.world, asset)),
            *(["--replace-supplied"] if replace_supplied else []),
        )
        return self._fold(code, body, lambda value: _attached(self, value))

    def depth_clear(self: Any, asset: int | str = 0) -> Outcome:
        code, body = self._run(
            "depth", "clear", "--project", PROJECT, "--asset", str(ref(self.world, asset))
        )
        return _cleared(self, self._fold(code, body, lambda _: ok()), asset)

    def depth_data(self: Any, asset: int | str = 0) -> Outcome:
        one = ref(self.world, asset)
        out = Path(self.scratch) / "exported.vsdepth"
        code, body = self._run(
            "depth", "export", str(out), "--project", PROJECT, "--asset", str(one)
        )
        return self._fold(code, body, lambda _: _bytes(self, str(one), out.read_bytes()))


class McpVerbs:
    def depth_get(self: Any, asset: int | str = 0) -> Outcome:
        return self._fold(
            "get_depth",
            lambda found: ok(depth=self._scrub(_descriptor(found))),
            project=PROJECT,
            asset_id=str(ref(self.world, asset)),
        )

    def depth_set(
        self: Any,
        file: str,
        asset: int | str = 0,
        convention: str = "z",
        scale: float | None = None,
        invalid_value: int | None = None,
        source: str | None = None,
        measured: bool = False,
    ) -> Outcome:
        name, data = depth_file(file)
        path = Path(self.scratch) / name
        path.write_bytes(data)
        return self._fold(
            "set_depth",
            lambda value: _attached(self, value),
            project=PROJECT,
            asset_id=str(ref(self.world, asset)),
            path=str(path),
            measured=measured,
            **_Options.options(convention, scale, invalid_value, source),
        )

    def depth_estimate(
        self: Any, connection: str = "depth", asset: int | str = 0, replace_supplied: bool = False
    ) -> Outcome:
        return self._fold(
            "estimate_depth",
            lambda value: _attached(self, value),
            project=PROJECT,
            asset_id=str(ref(self.world, asset)),
            connection=str(self.world.named[connection]),
            replace_supplied=replace_supplied,
        )

    def depth_clear(self: Any, asset: int | str = 0) -> Outcome:
        answer = self._fold(
            "clear_depth", lambda _: ok(), project=PROJECT, asset_id=str(ref(self.world, asset))
        )
        return _cleared(self, answer, asset)


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("depth-get-none", "open", "depth_get", {}, ALL, refusal="DEPTH_NOT_FOUND"),
    Scenario(
        "depth-get-stated",
        "open",
        "depth_get",
        {},
        ALL,
        prepare=with_depth,
        expected={
            "depth.valid_pixel_count": WIDTH * HEIGHT - 1,
            "depth.source": "stereo",
            "depth.origin": "imported",
        },
    ),
    Scenario(
        "depth-get-unknown-asset",
        "open",
        "depth_get",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "depth-set-stored-encoding",
        "open",
        "depth_set",
        {"file": "vsdepth", "source": "stereo"},
        ALL,
        expected={
            "losses": [],
            "depth.min_depth_m": 1.0,
            "depth.max_depth_m": 5.0,
            "depth.origin": "imported",
        },
    ),
    Scenario(
        "depth-set-declared-measured",
        "open",
        "depth_set",
        {"file": "tiff", "measured": True},
        ALL,
        expected={"losses": [], "depth.origin": "measured"},
    ),
    Scenario(
        "depth-set-float-tiff",
        "open",
        "depth_set",
        {"file": "tiff"},
        ALL,
        expected={"losses": [], "depth.valid_pixel_count": WIDTH * HEIGHT - 1},
    ),
    Scenario(
        "depth-set-16-bit-counts",
        "open",
        "depth_set",
        {"file": "png16", "scale": 0.001, "invalid_value": 0},
        ALL,
        expected={"losses": ["integer_counts"], "depth.valid_pixel_count": WIDTH * HEIGHT - 1},
    ),
    Scenario(
        "depth-set-16-bit-without-a-scale",
        "open",
        "depth_set",
        {"file": "png16"},
        ALL,
        refusal="DEPTH_MAP_INVALID",
    ),
    Scenario(
        "depth-set-holding-zero",
        "open",
        "depth_set",
        {"file": "zero"},
        ALL,
        refusal="DEPTH_MAP_INVALID",
    ),
    Scenario(
        "depth-set-another-size",
        "open",
        "depth_set",
        {"file": "wrong-size"},
        ALL,
        refusal="DEPTH_RESOLUTION_MISMATCH",
    ),
    Scenario(
        "depth-set-along-the-ray",
        "open",
        "depth_set",
        {"file": "vsdepth", "convention": "ray"},
        ALL,
        prepare=with_calibration(),
        expected={"losses": ["ray_to_z"]},
    ),
    Scenario(
        "depth-set-along-the-ray-uncalibrated",
        "open",
        "depth_set",
        {"file": "vsdepth", "convention": "ray"},
        ALL,
        refusal="CALIBRATION_MISSING",
    ),
    Scenario(
        "depth-set-on-a-scan",
        "open",
        "depth_set",
        {"file": "vsdepth", "asset": "scan-0"},
        ALL,
        prepare=with_scans,
        refusal="DEPTH_NOT_APPLICABLE",
    ),
    Scenario(
        "depth-estimate",
        "open",
        "depth_estimate",
        {},
        NO_SDK,
        prepare=with_depth_connections,
        expected={
            "losses": ["model_resampled"],
            "depth.source": f"{MODEL}@{REVISION}",
            "depth.origin": "estimated",
            "depth.width": WIDTH,
            "depth.height": HEIGHT,
        },
    ),
    Scenario(
        "depth-estimate-over-a-measured-map",
        "open",
        "depth_estimate",
        {},
        NO_SDK,
        prepare=with_measured_depth,
        refusal="DEPTH_WOULD_REPLACE_SUPPLIED",
    ),
    Scenario(
        "depth-estimate-replacing-a-measured-map",
        "open",
        "depth_estimate",
        {"replace_supplied": True},
        NO_SDK,
        prepare=with_measured_depth,
        expected={"depth.origin": "estimated", "depth.source": f"{MODEL}@{REVISION}"},
    ),
    Scenario(
        "depth-publish-excluding-estimates",
        "promoted",
        "release_publish",
        {"tag": "measured-only", "exclude_estimated_depth": True},
        ALL,
        prepare=with_estimated_and_measured_depth,
        expected={"asset_count": 3, "excluded_estimated_depth_count": 1},
    ),
    Scenario(
        "depth-publish-keeping-estimates",
        "promoted",
        "release_publish",
        {"tag": "with-estimates"},
        ALL,
        prepare=with_estimated_and_measured_depth,
        expected={"excluded_estimated_depth_count": 0},
    ),
    Scenario(
        "depth-estimate-connection-not-offered-depth",
        "open",
        "depth_estimate",
        {"connection": "not-offered"},
        NO_SDK,
        prepare=with_depth_connections,
        refusal="UNSUPPORTED_TASK",
    ),
    Scenario(
        "depth-clear",
        "open",
        "depth_clear",
        {},
        ALL,
        prepare=with_depth,
        expected={"after.refused.code": "DEPTH_NOT_FOUND"},
    ),
    Scenario(
        "depth-clear-none",
        "open",
        "depth_clear",
        {},
        ALL,
        expected={"after.refused.code": "DEPTH_NOT_FOUND"},
    ),
    Scenario(
        "depth-clear-unknown-asset",
        "open",
        "depth_clear",
        {"asset": "unknown"},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "depth-data",
        "open",
        "depth_data",
        {},
        NO_MCP,
        prepare=with_depth,
        expected={"size": 16 + 4 * WIDTH * HEIGHT},
    ),
    Scenario("depth-data-none", "open", "depth_data", {}, NO_MCP, refusal="DEPTH_NOT_FOUND"),
)
