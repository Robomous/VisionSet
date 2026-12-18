"""Dataset embeddings over HTTP: embed whole images, embed confirmed regions, list them (#1769)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.embeddings import (
    MODEL,
    FakeEmbedder,
    FakeTextEncoder,
    session_of,
    text_session_of,
)
from tests.kernel.test_text_search import EDGE_REFUSALS
from tests.server._api import api_client
from tests.server._flow import a_box, annotated_batch, asset_ids, open_job
from tests.server._jobs import InlineDispatcher

from visionset.kernel.domain import Annotation, AssetProgress, BboxGeometry
from visionset.kernel.services import AnnotationService, BatchService, JobService, WorkspaceService
from visionset.server.routes import embeddings as routes


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture()
def embedder(monkeypatch: pytest.MonkeyPatch) -> FakeEmbedder:
    fake = FakeEmbedder()
    monkeypatch.setattr(routes, "workspace_embedder", lambda workspace: fake)
    monkeypatch.setattr(routes, "embedding_session", session_of(fake))
    return fake


@pytest.fixture()
def confirmed(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> tuple[str, str, list[str]]:
    project_id, batch_id = annotated_batch(client, runner, tmp_path, images=3, lanes=1)
    return project_id, batch_id, asset_ids(client, batch_id)


def _regions(client: TestClient, project: str, **body: Any) -> Any:
    return client.post(f"/projects/{project}/embeddings/regions", json=body)


def test_the_regions_of_a_confirmed_batch_are_embedded_and_a_second_run_reuses_them(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, batch, _ = confirmed

    first = _regions(client, project, batch_id=batch)
    again = _regions(client, project, batch_id=batch)

    assert first.status_code == 200, first.text
    done = first.json()
    assert (done["computed"], done["reused"], done["excluded"]) == (4, 0, 0)
    assert {one["kind"] for one in done["outcomes"]} == {"region"}
    assert all(one["status"] == "computed" and one["key"] for one in done["outcomes"])
    assert done["model"] == {
        "model_id": MODEL.model_id,
        "revision": MODEL.revision,
        "preprocessing_hash": MODEL.preprocessing_hash,
    }
    assert (again.json()["computed"], again.json()["reused"]) == (0, 4)
    assert len(embedder.requests) == 1


def test_whole_images_are_embedded_by_id(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, _, assets = confirmed

    response = client.post(f"/projects/{project}/embeddings/assets", json={"asset_ids": assets[:2]})

    assert response.status_code == 200, response.text
    body = response.json()
    assert [(one["kind"], one["asset_id"], one["status"]) for one in body["outcomes"]] == [
        ("asset", assets[0], "computed"),
        ("asset", assets[1], "computed"),
    ]
    assert body["computed"] == 2


def test_the_regions_of_an_unconfirmed_asset_are_left_out(
    client: TestClient, runner: InlineDispatcher, embedder: FakeEmbedder, tmp_path: Path
) -> None:
    batch, job = open_job(client, runner, tmp_path, images=1)
    (asset,) = asset_ids(client, batch)
    client.post(f"/jobs/{job}/annotations", json=[a_box(asset)])
    client.put(f"/jobs/{job}/assets/{asset}/progress", json={"progress": "unannotated"})
    project = client.get(f"/batches/{batch}").json()["project_id"]

    response = _regions(client, project, asset_ids=[asset])

    assert response.status_code == 200, response.text
    assert response.json()["outcomes"] == []
    assert embedder.requests == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"batch_id": str(uuid4()), "asset_ids": [str(uuid4())]},
    ],
)
def test_naming_both_or_neither_of_a_batch_and_assets_is_refused(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]], body: Any
) -> None:
    project, *_ = confirmed

    response = _regions(client, project, **body)

    assert response.status_code == 422
    assert response.json()["code"] == "EMBEDDING_INVALID"
    assert embedder.requests == []


def test_no_asset_is_refused_and_an_out_of_range_rule_is_a_validation_error(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, *_ = confirmed

    empty = client.post(f"/projects/{project}/embeddings/assets", json={"asset_ids": []})
    wide = _regions(client, project, batch_id=str(uuid4()), context_margin=99)

    assert empty.status_code == 422
    assert empty.json()["code"] == "EMBEDDING_INVALID"
    assert wide.status_code == 422
    assert wide.json()["code"] == "VALIDATION_ERROR"


def test_an_unknown_project_asset_or_batch_is_404(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, *_ = confirmed

    no_project = client.post(
        f"/projects/{uuid4()}/embeddings/assets", json={"asset_ids": [str(uuid4())]}
    )
    no_asset = client.post(
        f"/projects/{project}/embeddings/assets", json={"asset_ids": [str(uuid4())]}
    )
    no_batch = _regions(client, project, batch_id=str(uuid4()))

    assert no_project.json()["code"] == "PROJECT_NOT_FOUND"
    assert no_asset.json()["code"] == "ASSET_NOT_FOUND"
    assert no_batch.json()["code"] == "BATCH_NOT_FOUND"
    assert {no_project.status_code, no_asset.status_code, no_batch.status_code} == {404}


def test_weights_that_are_not_cached_are_refused_and_nothing_is_stored(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    confirmed: tuple[str, str, list[str]],
) -> None:
    project, batch, assets = confirmed
    monkeypatch.setattr(routes, "embedding_session", session_of(FakeEmbedder(missing_weights=True)))

    response = _regions(client, project, batch_id=batch)

    assert response.status_code == 409
    assert response.json()["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
    listing = client.get(f"/projects/{project}/assets/{assets[0]}/embeddings")
    assert listing.json()["items"] == []


def test_a_listing_says_which_vectors_are_current_under_the_rule_asked(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, batch, assets = confirmed
    _regions(client, project, batch_id=batch, mask_outside=True)
    client.post(f"/projects/{project}/embeddings/assets", json={"asset_ids": [assets[0]]})
    path = f"/projects/{project}/assets/{assets[0]}/embeddings"

    now = client.get(path, params={"mask_outside": True})
    other = client.get(path)

    assert now.status_code == 200, now.text
    held = now.json()
    assert held["model"]["model_id"] == MODEL.model_id
    assert sorted((one["kind"], one["current"]) for one in held["items"]) == [
        ("asset", True),
        ("region", True),
        ("region", True),
    ]
    assert all(one["dimension"] == 4 and one["content_hash"] for one in held["items"])
    assert sorted((one["kind"], one["current"]) for one in other.json()["items"]) == [
        ("asset", True),
        ("region", False),
        ("region", False),
    ]


def test_listing_refuses_an_unknown_asset_and_a_rule_out_of_range(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, _, assets = confirmed

    missing = client.get(f"/projects/{project}/assets/{uuid4()}/embeddings")
    wide = client.get(f"/projects/{project}/assets/{assets[0]}/embeddings?min_side=0")

    assert missing.json()["code"] == "ASSET_NOT_FOUND"
    assert wide.status_code == 422


def _second_batch(root: Path, project: str, asset: str, *, clear: bool = False) -> tuple[Any, Any]:
    workspace = WorkspaceService.open(root)
    if clear:
        with workspace.unit_of_work() as uow:
            for held in uow.annotations.list(UUID(asset)):
                uow.annotations.delete(held.id)
    batches = BatchService(workspace)
    batch = batches.create(UUID(project), f"again-{asset}", [UUID(asset)])
    batches.approve(batch.id)
    batches.start(batch.id)
    (job,) = batches.jobs(batch.id)
    JobService(workspace).start(job.id)
    return workspace, job


def test_an_asset_a_model_labeled_after_its_confirmation_is_left_out_until_reviewed(
    client: TestClient,
    embedder: FakeEmbedder,
    tmp_path: Path,
    confirmed: tuple[str, str, list[str]],
) -> None:
    project, batch, assets = confirmed
    workspace, job = _second_batch(tmp_path / "ws", project, assets[1], clear=True)
    AnnotationService(workspace).enter_unreviewed(
        job.id,
        [
            Annotation(
                asset_id=UUID(assets[1]),
                label_class="sign",
                schema_version=1,
                geometry=BboxGeometry(x=1.0, y=2.0, width=5.0, height=5.0),
                attributes={"occluded": False},
                provenance="model",
                model_ref="acme/det@abc",
            )
        ],
    )

    held = _regions(client, project, batch_id=batch).json()
    JobService(workspace).mark(job.id, UUID(assets[1]), AssetProgress.ANNOTATED)
    workspace.close()
    reviewed = _regions(client, project, batch_id=batch).json()

    assert assets[1] not in {one["asset_id"] for one in held["outcomes"]}
    assert held["computed"] == 3
    assert assets[1] in {one["asset_id"] for one in reviewed["outcomes"]}


def test_an_asset_written_to_in_another_batch_after_its_confirmation_is_left_out(
    client: TestClient,
    embedder: FakeEmbedder,
    tmp_path: Path,
    confirmed: tuple[str, str, list[str]],
) -> None:
    project, batch, assets = confirmed
    workspace, job = _second_batch(tmp_path / "ws", project, assets[2])
    JobService(workspace).mark(job.id, UUID(assets[2]), AssetProgress.SKIPPED)
    workspace.close()

    done = _regions(client, project, batch_id=batch).json()

    assert assets[2] not in {one["asset_id"] for one in done["outcomes"]}
    assert done["computed"] == 3


def test_an_asset_of_another_project_is_not_found(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, _, assets = confirmed
    stranger = client.post("/projects", json={"name": "elsewhere"}).json()["id"]

    embedded = client.post(
        f"/projects/{stranger}/embeddings/assets", json={"asset_ids": [assets[0]]}
    )
    regions = _regions(client, stranger, asset_ids=[assets[0]])
    listed = client.get(f"/projects/{stranger}/assets/{assets[0]}/embeddings")

    assert [r.json()["code"] for r in (embedded, regions, listed)] == ["ASSET_NOT_FOUND"] * 3
    assert embedder.requests == []


def test_an_empty_list_of_assets_is_refused_for_regions(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, *_ = confirmed

    response = _regions(client, project, asset_ids=[])

    assert response.status_code == 422
    assert response.json()["code"] == "EMBEDDING_INVALID"


def test_an_asset_request_takes_no_region_rule(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, _, assets = confirmed

    response = client.post(
        f"/projects/{project}/embeddings/assets",
        json={"asset_ids": [assets[0]], "mask_outside": True},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_embedding_evidence_refuses_an_unknown_dataset_and_a_rule_out_of_range(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, _, _ = confirmed
    dataset = client.get(f"/projects/{project}/dataset").json()["id"]

    missing = client.get(f"/datasets/{uuid4()}/embeddings")
    wide = client.get(f"/datasets/{dataset}/embeddings?context_margin=-1")
    served = client.get(f"/datasets/{dataset}/embeddings")

    assert (missing.status_code, missing.json()["code"]) == (404, "DATASET_NOT_FOUND")
    assert wide.status_code == 422
    assert served.status_code == 200 and served.json()["model"]["model_id"] == MODEL.model_id


def _search(client: TestClient, project: str, **body: Any) -> Any:
    return client.post(f"/projects/{project}/embeddings/search", json=body)


def test_a_search_answers_the_index_it_ranked_with_and_reads_no_weights(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, _, assets = confirmed
    client.post(f"/projects/{project}/embeddings/assets", json={"asset_ids": assets})
    asked = len(embedder.requests)

    response = _search(client, project, asset_id=assets[0], exclude_self=False)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["metric"], body["version"], body["subject_kind"]) == ("cosine", 1, "asset")
    assert body["scope"]["kind"] == "dataset" and body["extraction"] is None
    assert body["size"] == 3 and len(body["identity"]) == 64
    assert len(embedder.requests) == asked


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"limit": 0}, 422, "VALIDATION_ERROR"),
        ({"limit": 201}, 422, "VALIDATION_ERROR"),
        ({"min_side": 0}, 422, "VALIDATION_ERROR"),
        ({"query": "a"}, 422, "VALIDATION_ERROR"),
        ({"annotation_id": "both"}, 422, "EMBEDDING_INVALID"),
        ({"asset_id": None}, 422, "EMBEDDING_INVALID"),
        ({"asset_id": "unknown"}, 404, "ASSET_NOT_FOUND"),
        ({"release_id": "unknown"}, 404, "RELEASE_NOT_FOUND"),
        ({"cursor": "garbage"}, 422, "ANALYTICS_TOKEN_INVALID"),
        ({"asset_id": "bare"}, 404, "EMBEDDING_NOT_FOUND"),
    ],
)
def test_a_search_refuses_what_it_cannot_answer(
    client: TestClient,
    embedder: FakeEmbedder,
    confirmed: tuple[str, str, list[str]],
    body: dict[str, Any],
    status: int,
    code: str,
) -> None:
    project, _, assets = confirmed
    client.post(f"/projects/{project}/embeddings/assets", json={"asset_ids": assets[:1]})
    named = {"both": None, "unknown": str(uuid4()), "bare": assets[1]}
    sent = {"asset_id": assets[0]} | {
        key: named.get(value, value) if isinstance(value, str) else value
        for key, value in body.items()
    }
    if body.get("annotation_id") == "both":
        sent["annotation_id"] = str(uuid4())

    response = _search(client, project, **sent)

    assert (response.status_code, response.json()["code"]) == (status, code), response.text


@pytest.fixture()
def text_encoder(monkeypatch: pytest.MonkeyPatch) -> FakeTextEncoder:
    fake = FakeTextEncoder()
    monkeypatch.setattr(
        "visionset.inference.siglip_text_encoder.text_session", text_session_of(fake)
    )
    return fake


def test_a_text_search_ranks_every_image_and_echoes_the_text_it_encoded(
    client: TestClient,
    embedder: FakeEmbedder,
    text_encoder: FakeTextEncoder,
    confirmed: tuple[str, str, list[str]],
) -> None:
    project, batch, assets = confirmed
    assert client.post(f"/batches/{batch}/promote").status_code == 200
    client.post(f"/projects/{project}/embeddings/assets", json={"asset_ids": assets})
    asked = len(embedder.requests)

    response = _search(client, project, text="  A red car ")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["subject_kind"] == "asset" and body["considered"] == 3
    assert {hit["asset_id"] for hit in body["hits"]} == set(assets)
    assert body["text"]["text"] == "A red car"
    assert body["text"]["model"] == text_encoder.pair.text.model_dump()
    assert body["text"]["language"] == "en"
    assert body["model"] == text_encoder.pair.image.model_dump()
    assert text_encoder.asked == ["A red car"]
    assert len(embedder.requests) == asked
    assert _search(client, project, asset_id=assets[0]).json()["text"] is None


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"text": ""}, "TEXT_QUERY_INVALID"),
        ({"text": "a\u0000car"}, "TEXT_QUERY_INVALID"),
        *(({"text": text}, "TEXT_QUERY_INVALID") for _, text in EDGE_REFUSALS),
        ({"text": "x" * 301}, "TEXT_QUERY_INVALID"),
        ({"text": " ".join(["car"] * 64)}, "TEXT_QUERY_INVALID"),
        ({"text": 5}, "VALIDATION_ERROR"),
        ({"text": "a car", "asset_id": "first"}, "EMBEDDING_INVALID"),
        ({"text": "a car", "kind": "frame"}, "VALIDATION_ERROR"),
        ({"kind": "region", "asset_id": "first"}, "EMBEDDING_INVALID"),
    ],
)
def test_a_text_search_refuses_an_unsupported_text(
    client: TestClient,
    embedder: FakeEmbedder,
    text_encoder: FakeTextEncoder,
    confirmed: tuple[str, str, list[str]],
    body: dict[str, Any],
    code: str,
) -> None:
    project, _, assets = confirmed
    client.post(f"/projects/{project}/embeddings/assets", json={"asset_ids": assets})
    sent = {key: assets[0] if value == "first" else value for key, value in body.items()}

    response = _search(client, project, **sent)

    assert (response.status_code, response.json()["code"]) == (422, code), response.text


def test_a_search_of_an_unknown_project_is_not_found(
    client: TestClient, embedder: FakeEmbedder
) -> None:
    response = _search(client, str(uuid4()), asset_id=str(uuid4()))

    assert (response.status_code, response.json()["code"]) == (404, "PROJECT_NOT_FOUND")


def test_a_search_by_a_subject_of_another_project_is_not_found(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, batch, assets = confirmed
    client.post(f"/projects/{project}/embeddings/assets", json={"asset_ids": assets})
    _regions(client, project, batch_id=batch)
    job = client.get(f"/batches/{batch}/jobs").json()["items"][0]["id"]
    label = client.get(f"/jobs/{job}/assets/{assets[0]}/annotations").json()["items"][0]["id"]
    stranger = client.post("/projects", json={"name": "elsewhere"}).json()["id"]

    by_asset = _search(client, stranger, asset_id=assets[0])
    by_region = _search(client, stranger, annotation_id=label)

    assert [(r.status_code, r.json()["code"]) for r in (by_asset, by_region)] == [
        (404, "ASSET_NOT_FOUND"),
        (404, "ANNOTATION_NOT_FOUND"),
    ]


def _near(client: TestClient, project: str, **body: Any) -> Any:
    return client.post(f"/projects/{project}/embeddings/near-duplicates", json=body)


def test_near_duplicates_answer_what_judged_them_and_read_no_weights(
    client: TestClient, embedder: FakeEmbedder, confirmed: tuple[str, str, list[str]]
) -> None:
    project, batch, assets = confirmed
    assert client.post(f"/batches/{batch}/promote").status_code == 200
    client.post(f"/projects/{project}/embeddings/assets", json={"asset_ids": assets})
    asked = len(embedder.requests)

    response = _near(client, project, threshold=0.5)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["metric"], body["version"], body["subject_kind"]) == ("cosine", 1, "asset")
    assert (body["vectors"], body["unembedded"], body["exact"]) == (3, 0, [])
    assert body["scope"]["kind"] == "dataset" and body["extraction"] is None
    assert all(pair["score"] >= 0.5 for group in body["groups"] for pair in group["pairs"])
    assert len(embedder.requests) == asked


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"threshold": 0.49}, 422, "VALIDATION_ERROR"),
        ({"threshold": 1.5}, 422, "VALIDATION_ERROR"),
        ({"candidates": 0}, 422, "VALIDATION_ERROR"),
        ({"limit": 201}, 422, "VALIDATION_ERROR"),
        ({"kind": "frame"}, 422, "VALIDATION_ERROR"),
        ({"delete": True}, 422, "VALIDATION_ERROR"),
        ({"release_id": "unknown"}, 404, "RELEASE_NOT_FOUND"),
    ],
)
def test_near_duplicates_refuse_what_they_cannot_answer(
    client: TestClient,
    embedder: FakeEmbedder,
    confirmed: tuple[str, str, list[str]],
    body: dict[str, Any],
    status: int,
    code: str,
) -> None:
    project, _, _ = confirmed
    sent = {k: str(uuid4()) if v == "unknown" else v for k, v in body.items()}

    response = _near(client, project, **sent)

    assert (response.status_code, response.json()["code"]) == (status, code), response.text


def test_near_duplicates_of_an_unknown_project_are_not_found(
    client: TestClient, embedder: FakeEmbedder
) -> None:
    response = _near(client, str(uuid4()))

    assert (response.status_code, response.json()["code"]) == (404, "PROJECT_NOT_FOUND")
