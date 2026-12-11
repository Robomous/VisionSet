"""Depth maps over HTTP: attach by upload, read the descriptor and the bytes, clear (#1714)."""

from __future__ import annotations

import hashlib
import struct
from collections.abc import Iterator
from math import isnan, nan, sqrt
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.media import write_image
from tests.server._api import api_client

from visionset.kernel.domain import DEPTH_MAGIC
from visionset.kernel.services import IngestService, WorkspaceService

WIDTH, HEIGHT = 32, 24


class Rig:
    def __init__(self, client: TestClient, project: str, asset: str) -> None:
        self.client, self.project, self.asset = client, project, asset

    @property
    def path(self) -> str:
        return f"/projects/{self.project}/assets/{self.asset}/depth"

    def put(self, data: bytes, **form: Any) -> Any:
        return self.client.put(
            self.path,
            files={"file": ("depth.bin", data, "application/octet-stream")},
            data={key: str(value) for key, value in form.items()},
        )


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[Rig]:
    root = tmp_path / "ws"
    with api_client(root) as client:
        project = client.post("/projects", json={"name": "rig"}).json()["id"]
        image = write_image(tmp_path / "made" / "a.png").read_bytes()
        source = client.post(
            f"/projects/{project}/sources/images", files=[("files", ("a.png", image, "image/png"))]
        ).json()["id"]
        opened = WorkspaceService.open(root)
        IngestService(opened).ingest(UUID(source))
        opened.close()
        asset = client.get(f"/projects/{project}/assets").json()["items"][0]["id"]
        yield Rig(client, project, asset)


def _encoded(values: list[float], width: int = WIDTH, height: int = HEIGHT) -> bytes:
    return struct.pack("<8sII", DEPTH_MAGIC, width, height) + struct.pack(
        f"<{len(values)}f", *values
    )


def _decoded(data: bytes) -> tuple[int, int, list[float]]:
    magic, width, height = struct.unpack_from("<8sII", data)
    assert magic == DEPTH_MAGIC
    return width, height, list(struct.unpack_from(f"<{width * height}f", data, 16))


def test_a_depth_map_round_trips(rig: Rig) -> None:
    values = [2.0] * (WIDTH * HEIGHT)
    values[0] = nan
    values[-1] = 7.5

    attached = rig.put(_encoded(values), source="lidar")

    assert attached.status_code == 200, attached.text
    body = attached.json()
    assert body["losses"] == []
    depth = body["depth"]
    assert depth["asset_id"] == rig.asset
    assert (depth["width"], depth["height"], depth["valid_pixel_count"]) == (32, 24, 767)
    assert (depth["min_depth_m"], depth["max_depth_m"], depth["source"]) == (2.0, 7.5, "lidar")
    assert rig.client.get(rig.path).json() == depth

    data = rig.client.get(f"{rig.path}/data")
    assert data.status_code == 200
    assert data.headers["content-type"] == "application/octet-stream"
    assert data.headers["etag"] == f'"{depth["content_hash"]}"'
    assert hashlib.sha256(data.content).hexdigest() == depth["content_hash"]
    width, height, stored = _decoded(data.content)
    assert (width, height) == (WIDTH, HEIGHT)
    assert isnan(stored[0])
    assert stored[1:] == values[1:]

    assert rig.client.delete(rig.path).status_code == 204
    assert rig.client.delete(rig.path).status_code == 204
    missing = rig.client.get(rig.path)
    assert (missing.status_code, missing.json()["code"]) == (404, "DEPTH_NOT_FOUND")
    assert rig.client.get(f"{rig.path}/data").status_code == 404


def test_the_bytes_are_not_sent_again_to_a_client_holding_them(rig: Rig) -> None:
    content_hash = rig.put(_encoded([3.0] * (WIDTH * HEIGHT))).json()["depth"]["content_hash"]

    held = rig.client.get(f"{rig.path}/data", headers={"If-None-Match": f'"{content_hash}"'})
    stale = rig.client.get(f"{rig.path}/data", headers={"If-None-Match": '"another"'})

    assert (held.status_code, held.content) == (304, b"")
    assert held.headers["etag"] == f'"{content_hash}"'
    assert stale.status_code == 200
    assert held.headers["cache-control"] == stale.headers["cache-control"] == "private, no-cache"


def test_a_ray_map_comes_back_as_z_with_the_conversion_listed(rig: Rig) -> None:
    calibration = {
        "intrinsics": {"fx": 16.0, "fy": 16.0, "cx": 16.0, "cy": 12.0, "width": 32, "height": 24},
        "extrinsics": {
            "rotation": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
            "translation": [0.0, 0.0, 0.0],
        },
    }
    assert rig.client.put(f"{rig.path[:-6]}/calibration", json=calibration).status_code == 200

    attached = rig.put(_encoded([10.0] * (WIDTH * HEIGHT)), convention="ray")

    assert attached.status_code == 200, attached.text
    assert [loss["kind"] for loss in attached.json()["losses"]] == ["ray_to_z"]
    _, _, stored = _decoded(rig.client.get(f"{rig.path}/data").content)
    # Pixel (0, 0): centre (0.5, 0.5), ray ((0.5 - 16) / 16, (0.5 - 12) / 16, 1).
    a, b = -15.5 / 16, -11.5 / 16
    assert stored[0] == pytest.approx(10.0 / sqrt(1 + a * a + b * b), rel=1e-6)


@pytest.mark.parametrize(
    ("form", "values", "status", "code"),
    [
        ({}, [0.0] * (WIDTH * HEIGHT), 422, "DEPTH_MAP_INVALID"),
        ({"scale": 0.001}, [1.0] * (WIDTH * HEIGHT), 422, "DEPTH_MAP_INVALID"),
        ({"convention": "ray"}, [1.0] * (WIDTH * HEIGHT), 409, "CALIBRATION_MISSING"),
        ({"convention": "sideways"}, [1.0] * (WIDTH * HEIGHT), 422, "VALIDATION_ERROR"),
    ],
    ids=["zero", "scale-for-metres", "ray-uncalibrated", "unknown-convention"],
)
def test_a_refused_attach_stores_nothing(
    rig: Rig, form: dict[str, Any], values: list[float], status: int, code: str
) -> None:
    refused = rig.put(_encoded(values), **form)

    assert (refused.status_code, refused.json()["code"]) == (status, code)
    assert rig.client.get(rig.path).status_code == 404


def test_a_map_of_another_size_is_422(rig: Rig) -> None:
    refused = rig.put(_encoded([1.0] * 12, width=4, height=3))

    assert (refused.status_code, refused.json()["code"]) == (422, "DEPTH_RESOLUTION_MISMATCH")


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (_encoded([1.0] * (WIDTH * HEIGHT))[:-2], "DEPTH_MAP_INVALID"),
        (
            struct.pack("<8sII", DEPTH_MAGIC, 0xFFFFFFFF, 0xFFFFFFFF) + bytes(8),
            "DEPTH_RESOLUTION_MISMATCH",
        ),
    ],
    ids=["cut-mid-sample", "huge-header"],
)
def test_a_malformed_map_is_422_not_a_server_error(rig: Rig, data: bytes, code: str) -> None:
    refused = rig.put(data)

    assert (refused.status_code, refused.json()["code"]) == (422, code)
    assert rig.client.get(rig.path).status_code == 404


def test_a_ray_map_under_a_lens_that_cannot_be_undone_is_422(rig: Rig) -> None:
    calibration = {
        "intrinsics": {"fx": 16.0, "fy": 16.0, "cx": 16.0, "cy": 12.0, "width": 32, "height": 24},
        "extrinsics": {
            "rotation": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
            "translation": [0.0, 0.0, 0.0],
        },
        "distortion": {"k1": -1.0, "k2": 0.0, "p1": 0.0, "p2": 0.0, "k3": 0.0},
    }
    assert rig.client.put(f"{rig.path[:-6]}/calibration", json=calibration).status_code == 200

    refused = rig.put(_encoded([10.0] * (WIDTH * HEIGHT)), convention="ray")

    assert (refused.status_code, refused.json()["code"]) == (422, "DEPTH_MAP_INVALID")
    assert rig.client.get(rig.path).status_code == 404


def test_an_unknown_asset_is_404(rig: Rig) -> None:
    path = f"/projects/{rig.project}/assets/{uuid4()}/depth"

    assert rig.client.get(path).json()["code"] == "ASSET_NOT_FOUND"
    assert rig.client.delete(path).json()["code"] == "ASSET_NOT_FOUND"


def test_an_attach_without_a_file_is_422(rig: Rig) -> None:
    refused = rig.client.put(rig.path, data={"convention": "z"})

    assert (refused.status_code, refused.json()["code"]) == (422, "VALIDATION_ERROR")


def test_every_asset_listing_says_which_images_carry_a_depth_map(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    with api_client(root) as client:
        project = client.post("/projects", json={"name": "two"}).json()["id"]
        files = [
            ("files", (name, write_image(tmp_path / "made" / name, seed=seed).read_bytes()))
            for seed, name in enumerate(("a.png", "b.png"))
        ]
        source = client.post(f"/projects/{project}/sources/images", files=files).json()["id"]
        opened = WorkspaceService.open(root)
        batch = IngestService(opened).ingest(UUID(source), batch_name="b").batch_id
        opened.close()
        listed = client.get(f"/projects/{project}/assets").json()["items"]
        assert len(listed) == 2
        carrier, other = listed[0]["id"], listed[1]["id"]
        path = f"/projects/{project}/assets/{carrier}/depth"

        def flags() -> dict[str, list[bool]]:
            project_page = client.get(f"/projects/{project}/assets").json()["items"]
            batch_page = client.get(f"/batches/{batch}/assets").json()["items"]
            return {
                one["id"]: [
                    one["has_depth"],
                    *(b["has_depth"] for b in batch_page if b["id"] == one["id"]),
                ]
                + [client.get(f"/projects/{project}/assets/{one['id']}").json()["has_depth"]]
                for one in project_page
            }

        assert flags() == {carrier: [False] * 3, other: [False] * 3}

        attached = client.put(
            path,
            files={
                "file": ("d.bin", _encoded([3.0] * (WIDTH * HEIGHT)), "application/octet-stream")
            },
        )
        assert attached.status_code == 200, attached.text
        assert flags() == {carrier: [True] * 3, other: [False] * 3}

        assert client.delete(path).status_code == 204
        assert flags() == {carrier: [False] * 3, other: [False] * 3}
