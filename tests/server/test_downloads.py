"""Reaching an asset's bytes: content, preview, media types and caching.

The API's first non-JSON responses. Two things are worth asserting past "it came
back": the `Content-Type` is what the ingest actually probed rather than a guess,
and the bytes are the ones that went in — a route that re-encoded on the way out
would pass a length check and fail this.

The caching pair is asserted together because it is one claim: identity is
content, so the URL's bytes cannot change, so `immutable` is honest and the hash
is the right `ETag`.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.media import write_image
from tests.server._api import api_client
from tests.server._flow import batch_from_ingest, project_with_schema
from tests.server._jobs import InlineDispatcher

from visionset.kernel.domain import MEDIA_TYPES, ImageFormat
from visionset.kernel.ports import THUMBNAIL_FORMAT


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture()
def ingested(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> tuple[str, str, bytes]:
    """``(project_id, asset_id, the bytes that were uploaded)`` for one still."""
    project_id = project_with_schema(client)
    written = write_image(tmp_path / "one.png", seed=7).read_bytes()
    source_id = client.post(
        f"/projects/{project_id}/sources/images",
        files=[("files", ("one.png", written, "image/png"))],
    ).json()["id"]
    job = client.post(f"/sources/{source_id}/ingest-jobs").json()
    runner.wait()
    batch_id = client.get(f"/ingest-jobs/{job['id']}").json()["batch_id"]
    asset_id = client.get(f"/batches/{batch_id}/assets").json()["items"][0]["id"]
    return project_id, asset_id, written


# --- the media-type table -----------------------------------------------------


def test_every_image_format_has_a_media_type() -> None:
    """Indexed directly by every reader, so a new member must arrive with its type.

    Read off the enum rather than restated, the `ProgressCounts` bargain: adding
    a format without a media type fails here instead of quietly degrading every
    download of it.

    The table lives in the domain rather than in this route since the inference
    adapters became its second reader — a provider has to be told what the bytes
    it is handed are — so this asserts a domain fact from the surface that first
    needed it.
    """
    assert set(MEDIA_TYPES) == set(ImageFormat)


def test_the_thumbnail_format_is_one_of_them() -> None:
    """The route indexes the table with it, so it cannot be a format nobody mapped."""
    assert THUMBNAIL_FORMAT in MEDIA_TYPES


# --- the asset itself ---------------------------------------------------------


def test_an_asset_and_its_bytes_are_readable_under_its_project(
    client: TestClient, ingested: tuple[str, str, bytes]
) -> None:
    """The preview is a re-encode at a pinned size, so it is not the source bytes."""
    project_id, asset_id, written = ingested
    url = f"/projects/{project_id}/assets/{asset_id}"

    body = client.get(url).json()
    assert body["id"] == asset_id
    assert body["project_id"] == project_id
    assert body["format"] == "png"
    assert len(body["content_hash"]) == 64

    content = client.get(f"{url}/content")
    assert content.status_code == 200
    assert content.content == written
    assert content.headers["content-type"] == "image/png"
    assert content.headers["etag"] == f'"{body["content_hash"]}"'
    assert content.headers["cache-control"] == "public, max-age=31536000, immutable"

    thumbnail = client.get(f"{url}/thumbnail")
    assert thumbnail.status_code == 200
    assert thumbnail.headers["content-type"] == "image/jpeg"
    assert thumbnail.content.startswith(b"\xff\xd8\xff")
    assert thumbnail.content != written
    assert thumbnail.headers["etag"] == f'"{body["thumbnail_hash"]}"'
    assert "immutable" in thumbnail.headers["cache-control"]


def test_a_read_the_project_does_not_hold_is_refused_the_same_way_on_every_route(
    client: TestClient, ingested: tuple[str, str, bytes]
) -> None:
    project_id, asset_id, _ = ingested
    elsewhere = client.post("/projects", json={"name": "elsewhere"}).json()["id"]

    for url, code in (
        *(
            (f"/projects/{project_id}/assets/{uuid4()}{suffix}", "ASSET_NOT_FOUND")
            for suffix in ("", "/content", "/thumbnail")
        ),
        (f"/projects/{elsewhere}/assets/{asset_id}", "ASSET_NOT_FOUND"),
        (f"/projects/{uuid4()}/assets/{uuid4()}", "PROJECT_NOT_FOUND"),
        (f"/projects/{uuid4()}/assets", "PROJECT_NOT_FOUND"),
    ):
        response = client.get(url)
        assert response.status_code == 404
        assert response.json()["code"] == code, url


def test_a_content_blob_that_is_gone_is_damage_rather_than_a_404(
    client: TestClient, tmp_path: Path, ingested: tuple[str, str, bytes]
) -> None:
    """A recorded hash with no blob is a guarantee failing, and 5xx stays opaque."""
    project_id, asset_id, _ = ingested
    digest = client.get(f"/projects/{project_id}/assets/{asset_id}").json()["content_hash"]
    (tmp_path / "ws" / "blobs" / digest[:2] / digest[2:4] / digest).unlink()

    with TestClient(client.app, headers=client.headers, raise_server_exceptions=False) as opaque:
        response = opaque.get(f"/projects/{project_id}/assets/{asset_id}/content")

    assert response.status_code == 500
    assert response.json()["code"] == "WORKSPACE_CORRUPT"
    assert digest not in response.text


def test_an_asset_with_no_cached_preview_is_refused_by_its_own_code(
    client: TestClient, tmp_path: Path, ingested: tuple[str, str, bytes]
) -> None:
    """NULL is an ordinary state with a real remedy, so it gets a code of its own."""
    project_id, asset_id, _ = ingested
    from sqlalchemy import create_engine, text

    engine = create_engine(f"sqlite:///{tmp_path / 'ws' / 'visionset.db'}")
    with engine.begin() as connection:
        connection.execute(text("UPDATE asset SET thumbnail_hash = NULL"))
    engine.dispose()

    response = client.get(f"/projects/{project_id}/assets/{asset_id}/thumbnail")

    assert response.status_code == 404
    assert response.json()["code"] == "THUMBNAIL_NOT_CACHED"
    assert "backfill" in response.json()["message"]


# --- the contract these routes declare ----------------------------------------


def test_the_binary_routes_declare_their_content_type_in_the_spec(client: TestClient) -> None:
    """Left alone, FastAPI documents a 200 as `application/json` for all of them."""
    spec = client.app.openapi()

    content = spec["paths"]["/projects/{project_id}/assets/{asset_id}/content"]["get"]
    assert set(content["responses"]["200"]["content"]) == {
        "image/jpeg",
        "image/png",
        # An asset ingested before the pipeline probed formats really is served this way, and a
        # generated client believes exactly what the contract declares.
        "application/octet-stream",
    }

    thumbnail = spec["paths"]["/projects/{project_id}/assets/{asset_id}/thumbnail"]["get"]
    assert set(thumbnail["responses"]["200"]["content"]) == {"image/jpeg"}


def test_the_binary_routes_are_protected_like_every_other(client: TestClient) -> None:
    with TestClient(client.app) as anonymous:
        response = anonymous.get(f"/projects/{uuid4()}/assets/{uuid4()}/content")

    assert response.status_code == 401


# --- the project's own asset listing ------------------------------------------
#
# The third asset listing, and the one that had been missing: the other two
# window a batch and the curated trunk. What is asserted here is the wire — the
# envelope, the window, and that `total` counts the project rather than the page.


def test_a_project_with_no_assets_answers_an_empty_page_rather_than_404(
    client: TestClient,
) -> None:
    project_id = client.post("/projects", json={"name": "empty"}).json()["id"]

    response = client.get(f"/projects/{project_id}/assets")

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}
    assert client.get(f"/projects/{project_id}/assets", params={"limit": 0}).status_code == 422


def test_a_window_is_a_slice_of_one_stable_listing_and_total_counts_the_project(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    """What the Overview's six tiles and its `+N` overflow are computed from.

    Nothing records arrival order, so this cannot assert recency — but a listing that
    reshuffled between polls would make the tiles jump under a cursor. The thumbnail hash
    travels because a NULL one is a placeholder tile, not a broken image.
    """
    project_id = project_with_schema(client)
    batch_from_ingest(client, runner, tmp_path, project_id, images=5)
    url = f"/projects/{project_id}/assets"

    whole = client.get(url).json()
    windowed = client.get(url, params={"limit": 2, "offset": 1}).json()
    past = client.get(url, params={"offset": 99})

    assert (len(whole["items"]), whole["total"]) == (5, 5)
    assert client.get(url).json() == whole
    assert (windowed["items"], windowed["total"]) == (whole["items"][1:3], 5)
    assert past.status_code == 200
    assert past.json() == {"items": [], "total": 5}
    for asset in whole["items"]:
        assert "thumbnail_hash" in asset
        assert (asset["width"], asset["height"]) != (None, None)


def test_a_source_narrows_the_listing_and_its_total(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    """What the Images page's source filter pages and counts with."""
    project_id = project_with_schema(client)
    batch_from_ingest(client, runner, tmp_path, project_id, images=3)
    # Distinct bytes for the second drop: identical images would be the same
    # assets, content-addressed, and the second source would own none of them.
    second = [
        (
            "files",
            (
                f"late-{seed}.png",
                write_image(tmp_path / f"late-{seed}.png", seed=seed).read_bytes(),
                "image/png",
            ),
        )
        for seed in (101, 102)
    ]
    source_id = client.post(f"/projects/{project_id}/sources/images", files=second).json()["id"]
    client.post(f"/sources/{source_id}/ingest-jobs")
    runner.wait()
    sources = client.get(f"/projects/{project_id}/sources").json()["items"]
    assert len(sources) == 2

    totals = sorted(
        client.get(
            f"/projects/{project_id}/assets", params={"source_id": source["id"], "limit": 1}
        ).json()["total"]
        for source in sources
    )
    one = client.get(
        f"/projects/{project_id}/assets", params={"source_id": sources[0]["id"]}
    ).json()

    assert totals == [2, 3]
    assert {asset["source_id"] for asset in one["items"]} == {sources[0]["id"]}
    assert client.get(f"/projects/{project_id}/assets").json()["total"] == 5

    other = client.post("/projects", json={"name": "other"}).json()["id"]
    assert client.get(f"/projects/{other}/assets").json()["total"] == 0
    foreign = client.get(f"/projects/{other}/assets", params={"source_id": source_id})
    assert foreign.status_code == 404
    assert foreign.json()["code"] == "SOURCE_NOT_FOUND"
