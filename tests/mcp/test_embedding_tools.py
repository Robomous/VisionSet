"""The embedding tools: dataset vectors for an agent (#1769)."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from tests.fixtures.embeddings import MODEL, FakeEmbedder, session_of
from tests.mcp._flow import BBOX, call, error, open_batch, payload

from visionset.mcp import embeddings as tools


@pytest.fixture()
def embedder(monkeypatch: pytest.MonkeyPatch) -> FakeEmbedder:
    fake = FakeEmbedder()
    monkeypatch.setattr(tools, "workspace_embedder", lambda workspace: fake)
    monkeypatch.setattr(tools, "embedding_session", session_of(fake))
    return fake


@pytest.fixture()
def rig(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, embedder: FakeEmbedder
) -> tuple[str, str, str, list[str]]:
    """A started batch of three stills; the first carries one human box and is confirmed."""
    named, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=3)
    assets = [
        str(one["id"]) for one in payload(call("list_batch_assets", batch_id=batch_id))["items"]
    ]
    payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": assets[0],
                    "label_class": "sign",
                    "geometry": BBOX,
                    "provenance": "human",
                }
            ],
        )
    )
    payload(call("set_asset_progress", job_id=job_id, asset_id=assets[0], progress="annotated"))
    return named, batch_id, job_id, assets


def test_the_regions_of_a_batch_are_embedded_and_a_second_call_reuses_them(
    rig: tuple[str, str, str, list[str]], embedder: FakeEmbedder
) -> None:
    named, batch_id, _, assets = rig

    first = payload(call("embed_confirmed_regions", project=named, batch_id=batch_id))
    again = payload(call("embed_confirmed_regions", project=named, batch_id=batch_id))

    assert (first["computed"], first["reused"], first["excluded"]) == (1, 0, 0)
    (outcome,) = first["outcomes"]
    assert (outcome["kind"], outcome["asset_id"], outcome["status"]) == (
        "region",
        assets[0],
        "computed",
    )
    assert first["model"] == {
        "model_id": MODEL.model_id,
        "revision": MODEL.revision,
        "preprocessing_hash": MODEL.preprocessing_hash,
    }
    assert (again["computed"], again["reused"]) == (0, 1)
    assert len(embedder.requests) == 1


def test_whole_images_are_embedded_by_id(rig: tuple[str, str, str, list[str]]) -> None:
    named, _, _, assets = rig

    done = payload(call("embed_assets", project=named, asset_ids=assets[:2]))

    assert [(one["kind"], one["asset_id"]) for one in done["outcomes"]] == [
        ("asset", assets[0]),
        ("asset", assets[1]),
    ]
    assert done["computed"] == 2


def test_an_asset_nobody_confirmed_is_left_out(
    rig: tuple[str, str, str, list[str]], embedder: FakeEmbedder
) -> None:
    named, _, job_id, assets = rig
    payload(call("set_asset_progress", job_id=job_id, asset_id=assets[0], progress="unannotated"))

    done = payload(call("embed_confirmed_regions", project=named, asset_ids=assets))

    assert done["outcomes"] == []
    assert embedder.requests == []


@pytest.mark.parametrize("both", [True, False])
def test_naming_both_or_neither_of_a_batch_and_assets_is_refused(
    rig: tuple[str, str, str, list[str]], embedder: FakeEmbedder, both: bool
) -> None:
    named, batch_id, _, assets = rig
    named_both = {"batch_id": batch_id, "asset_ids": assets} if both else {}

    refusal = error(call("embed_confirmed_regions", project=named, **named_both))

    assert refusal["code"] == "EMBEDDING_INVALID"
    assert embedder.requests == []


def test_no_asset_and_a_malformed_or_unknown_id_are_refused(
    rig: tuple[str, str, str, list[str]],
) -> None:
    named, *_ = rig

    assert error(call("embed_assets", project=named, asset_ids=[]))["code"] == "EMBEDDING_INVALID"
    assert (
        error(call("embed_confirmed_regions", project=named, asset_ids=[]))["code"]
        == "EMBEDDING_INVALID"
    )
    assert error(call("embed_assets", project=named, asset_ids=["nope"]))["message"]
    assert (
        error(call("embed_assets", project=named, asset_ids=[str(uuid4())]))["code"]
        == "ASSET_NOT_FOUND"
    )
    assert (
        error(call("embed_confirmed_regions", project=named, batch_id=str(uuid4())))["code"]
        == "BATCH_NOT_FOUND"
    )


def test_weights_that_are_not_cached_are_refused_and_nothing_is_stored(
    monkeypatch: pytest.MonkeyPatch, rig: tuple[str, str, str, list[str]]
) -> None:
    named, batch_id, _, assets = rig
    monkeypatch.setattr(tools, "embedding_session", session_of(FakeEmbedder(missing_weights=True)))

    refusal = error(call("embed_confirmed_regions", project=named, batch_id=batch_id))

    assert refusal["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
    assert payload(call("list_asset_embeddings", project=named, asset_id=assets[0]))["items"] == []


def test_a_listing_says_which_vectors_are_current_under_the_rule_asked(
    rig: tuple[str, str, str, list[str]],
) -> None:
    named, batch_id, _, assets = rig
    payload(call("embed_confirmed_regions", project=named, batch_id=batch_id, mask_outside=True))
    payload(call("embed_assets", project=named, asset_ids=[assets[0]]))

    now = payload(
        call("list_asset_embeddings", project=named, asset_id=assets[0], mask_outside=True)
    )
    other = payload(call("list_asset_embeddings", project=named, asset_id=assets[0]))

    assert sorted((one["kind"], one["current"]) for one in now["items"]) == [
        ("asset", True),
        ("region", True),
    ]
    assert sorted((one["kind"], one["current"]) for one in other["items"]) == [
        ("asset", True),
        ("region", False),
    ]
    assert error(call("list_asset_embeddings", project=named, asset_id=str(uuid4())))["code"] == (
        "ASSET_NOT_FOUND"
    )
