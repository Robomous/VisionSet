"""A REST-authored mask survives edit, release and export, read by spec-written decoders."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

import pytest
from fastapi.testclient import TestClient
from tests.formats.test_segmentation_png import _decode_grey_png
from tests.server._api import api_client
from tests.server._flow import dataset_of, open_job
from tests.server._jobs import InlineDispatcher

ROAD: Final[dict[str, Any]] = {"name": "road", "geometries": ["mask"]}
CAR: Final[dict[str, Any]] = {"name": "car", "geometries": ["mask"]}

Grid = list[list[bool]]


def _blank(height: int, width: int) -> Grid:
    return [[False] * width for _ in range(height)]


def _fill(grid: Grid, rows: range, columns: range, value: bool = True) -> None:
    for y in rows:
        for x in columns:
            grid[y][x] = value


def _frame_with_hole_and_islands(height: int, width: int) -> Grid:
    grid = _blank(height, width)
    _fill(grid, range(height), range(width))
    _fill(grid, range(3, height - 3), range(3, width - 3), False)
    _fill(grid, range(height // 2 - 1, height // 2 + 1), range(width // 2 - 1, width // 2 + 1))
    return grid


def _brushed(grid: Grid) -> Grid:
    edited = [row[:] for row in grid]
    _fill(edited, range(4, 7), range(4, 9))
    _fill(edited, range(0, 2), range(0, 5), False)
    return edited


def _overlapping(height: int, width: int) -> Grid:
    grid = _blank(height, width)
    _fill(grid, range(height - 6, height), range(width - 8, width))
    _fill(grid, range(0, 4), range(width // 2, width // 2 + 3))
    return grid


def _column_major(grid: Grid) -> list[bool]:
    height, width = len(grid), len(grid[0])
    return [grid[y][x] for x in range(width) for y in range(height)]


def _coco_string(grid: Grid) -> str:
    """The compressed RLE of the COCO API (`rleToString`), written from its description."""
    pixels = _column_major(grid)
    runs: list[int] = []
    previous, length = False, 0
    for pixel in pixels:
        if pixel != previous:
            runs.append(length)
            previous, length = pixel, 0
        length += 1
    runs.append(length)
    out = []
    for index, run in enumerate(runs):
        value = run - runs[index - 2] if index > 2 else run
        more = True
        while more:
            piece = value & 0x1F
            value >>= 5
            more = value != -1 if piece & 0x10 else value != 0
            out.append(chr((piece | (0x20 if more else 0)) + 48))
    return "".join(out)


def _from_coco_string(counts: str, height: int, width: int) -> Grid:
    """The inverse (`rleFrString`), then runs laid down column by column, zeros first."""
    runs: list[int] = []
    position = 0
    while position < len(counts):
        value, shift, more = 0, 0, True
        while more:
            piece = ord(counts[position]) - 48
            value |= (piece & 0x1F) << (5 * shift)
            more = bool(piece & 0x20)
            position += 1
            shift += 1
            if not more and piece & 0x10:
                value |= -1 << (5 * shift)
        if len(runs) > 2:
            value += runs[-2]
        runs.append(value)
    assert sum(runs) == height * width
    flat: list[bool] = []
    for index, run in enumerate(runs):
        flat.extend([index % 2 == 1] * run)
    grid = _blank(height, width)
    for offset, pixel in enumerate(flat):
        grid[offset % height][offset // height] = pixel
    return grid


def _body(asset: str, label: str, grid: Grid) -> dict[str, Any]:
    return {
        "asset_id": asset,
        "label_class": label,
        "geometry": {
            "type": "mask",
            "size": [len(grid), len(grid[0])],
            "counts": _coco_string(grid),
        },
        "attributes": {},
        "provenance": "human",
    }


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


def _export(client: TestClient, release: str, format_name: str) -> zipfile.ZipFile:
    launched = client.post(
        f"/releases/{release}/export", params={"format": format_name, "allow_lossy": "true"}
    )
    assert launched.status_code == 202, launched.text
    job_id = launched.json()["id"]
    assert client.get(f"/background-jobs/{job_id}").json()["state"] == "succeeded"
    artifact = client.get(f"/background-jobs/{job_id}/artifact")
    assert artifact.status_code == 200, artifact.text
    return zipfile.ZipFile(io.BytesIO(artifact.content))


def test_a_mask_survives_edit_release_and_both_exports_pixel_for_pixel(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> None:
    batch_id, job_id = open_job(client, runner, tmp_path, images=1, classes=[ROAD, CAR])
    (asset,) = client.get(f"/batches/{batch_id}/assets").json()["items"]
    height, width = asset["height"], asset["width"]
    road = _frame_with_hole_and_islands(height, width)
    car = _overlapping(height, width)
    stored_url = f"/jobs/{job_id}/assets/{asset['id']}/annotations"

    written = client.post(
        f"/jobs/{job_id}/annotations",
        json=[_body(asset["id"], "road", road), _body(asset["id"], "car", car)],
    )
    assert written.status_code == 201, written.text
    ids = {one["label_class"]: one["id"] for one in written.json()["items"]}

    brushed = _brushed(road)
    patched = client.patch(
        f"/jobs/{job_id}/annotations",
        json=[
            {
                "id": ids["road"],
                "label_class": "road",
                "geometry": _body(asset["id"], "road", brushed)["geometry"],
                "provenance": "human",
            }
        ],
    )
    assert patched.status_code == 200, patched.text

    stored = {one["label_class"]: one for one in client.get(stored_url).json()["items"]}
    assert {name: one["id"] for name, one in stored.items()} == ids
    for name, expected in (("road", brushed), ("car", car)):
        geometry = stored[name]["geometry"]
        assert geometry["size"] == [height, width]
        assert _from_coco_string(geometry["counts"], height, width) == expected
        assert geometry["counts"] == _coco_string(expected)
    assert brushed != road

    assert client.post(f"/jobs/{job_id}/complete").status_code == 200
    assert client.post(f"/batches/{batch_id}/complete").status_code == 200
    assert client.post(f"/batches/{batch_id}/promote").status_code == 200
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    published = client.post(
        f"/datasets/{dataset_of(client, project_id)}/releases", json={"tag": "v1"}
    )
    assert published.status_code == 201, published.text
    release = published.json()["id"]

    coco = _export(client, release, "coco")
    (instances,) = [
        name for name in coco.namelist() if name.endswith(".json") and "instances" in name
    ]
    document = json.loads(coco.read(instances))
    categories = {one["id"]: one["name"] for one in document["categories"]}
    exported = {categories[row["category_id"]]: row for row in document["annotations"]}
    assert set(exported) == {"road", "car"}
    for name, expected in (("road", brushed), ("car", car)):
        segmentation = exported[name]["segmentation"]
        assert segmentation["size"] == [height, width]
        assert _from_coco_string(segmentation["counts"], height, width) == expected
        assert exported[name]["area"] == sum(map(sum, expected))

    semantic = _export(client, release, "segmentation-png")
    descriptor = json.loads(semantic.read("segmentation.json"))
    class_ids = {name: int(key) for key, name in descriptor["classes"].items()}
    (mask_name,) = [
        name for name in semantic.namelist() if name.startswith("masks/") and name.endswith(".png")
    ]
    (png_width, png_height), values = _decode_grey_png(semantic.read(mask_name))
    assert (png_height, png_width) == (height, width)
    lower, higher = sorted(("road", "car"), key=class_ids.__getitem__)
    layers = {"road": brushed, "car": car}
    overlap = 0
    for y in range(height):
        for x in range(width):
            both = layers[lower][y][x] and layers[higher][y][x]
            overlap += both
            expected_id = (
                class_ids[lower]
                if layers[lower][y][x]
                else class_ids[higher]
                if layers[higher][y][x]
                else 0
            )
            assert values[y * width + x] == expected_id, (y, x)
    assert overlap > 0
    assert [one["pixels"] for one in descriptor["visionset"]["overlaps"]] == [overlap]
