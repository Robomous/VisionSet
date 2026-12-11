"""A class's text designation over HTTP: published, read back, refused and drafted."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client

ATTRIBUTES: Final = [
    {"name": "text", "kind": "string"},
    {"name": "legible", "kind": "boolean"},
    {"name": "order", "kind": "number"},
]
TEXT: Final[dict[str, Any]] = {
    "transcription": "text",
    "legibility": "legible",
    "reading_order": "order",
}
WORD: Final[dict[str, Any]] = {
    "name": "word",
    "geometries": ["obb"],
    "attributes": ATTRIBUTES,
    "text": TEXT,
}
SIGN: Final[dict[str, Any]] = {"name": "sign", "geometries": ["bbox"]}


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws") as made:
        yield made


@pytest.fixture()
def project(client: TestClient) -> str:
    return str(client.post("/projects", json={"name": "words"}).json()["id"])


def _publish(client: TestClient, project: str, classes: list[dict[str, Any]], **params: str) -> Any:
    return client.post(
        f"/projects/{project}/schema/versions", json={"classes": classes}, params=params
    )


def test_a_designation_is_published_and_read_back_verbatim(
    client: TestClient, project: str
) -> None:
    assert _publish(client, project, [WORD, SIGN]).status_code == 201

    classes = {
        one["name"]: one for one in client.get(f"/projects/{project}/schema").json()["classes"]
    }

    assert classes["word"]["text"] == TEXT
    assert classes["sign"]["text"] is None


def test_the_transcription_alone_reads_back_with_the_other_roles_null(
    client: TestClient, project: str
) -> None:
    word = {**WORD, "text": {"transcription": "text"}}

    _publish(client, project, [word])

    (read,) = client.get(f"/projects/{project}/schema").json()["classes"]
    assert read["text"] == {"transcription": "text", "legibility": None, "reading_order": None}


@pytest.mark.parametrize(
    ("label_class", "wording"),
    [
        ({**WORD, "text": {"transcription": "missing"}}, "declares no such attribute"),
        ({**WORD, "text": {"transcription": "legible"}}, "must be string and is a boolean"),
        (
            {**WORD, "text": {"transcription": "text", "legibility": "order"}},
            "must be boolean and is a number",
        ),
        (
            {
                **WORD,
                "attributes": [
                    *ATTRIBUTES,
                    {"name": "quality", "kind": "select", "options": ["a"]},
                ],
                "text": {"transcription": "text", "legibility": "quality"},
            },
            "which a select cannot say",
        ),
        (
            {**WORD, "text": {"transcription": "text", "reading_order": "legible"}},
            "must be number",
        ),
        (
            {**WORD, "text": {"transcription": "text", "legibility": "text"}},
            "three different attributes",
        ),
        ({**WORD, "text": {"transcription": " "}}, "blank name is none"),
        ({**WORD, "text": {}}, "transcription"),
        ({**WORD, "geometries": ["obb", "mask"]}, "bbox, obb or polygon only"),
        ({**WORD, "geometries": ["keypoints"]}, "bbox, obb or polygon only"),
    ],
    ids=[
        "missing",
        "wrong-transcription-kind",
        "wrong-legibility-kind",
        "select-legibility",
        "wrong-order-kind",
        "shared",
        "blank",
        "no-transcription",
        "mask",
        "keypoints",
    ],
)
def test_an_invalid_designation_is_422_and_publishes_nothing(
    client: TestClient, project: str, label_class: dict[str, Any], wording: str
) -> None:
    response = _publish(client, project, [label_class])

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert wording in response.text
    assert client.get(f"/projects/{project}/schema/versions").json()["total"] == 0


def test_a_text_designation_cannot_be_sent_with_an_unknown_role(
    client: TestClient, project: str
) -> None:
    response = _publish(client, project, [{**WORD, "text": {**TEXT, "language": "lang"}}])

    assert response.status_code == 422, response.text


def test_dropping_the_designation_needs_no_destructive_flag(
    client: TestClient, project: str
) -> None:
    _publish(client, project, [WORD])
    bare = {**WORD, "text": None}

    dropped = _publish(client, project, [bare])

    assert dropped.status_code == 201, dropped.text
    assert dropped.json()["published"]["classes"][0]["text"] is None


def test_a_draft_holds_an_unfinished_designation_and_publish_refuses_it(
    client: TestClient, project: str
) -> None:
    unfinished = {**WORD, "text": {"transcription": "", "legibility": "legible"}}

    saved = client.put(f"/projects/{project}/schema/drafts/curated", json={"classes": [unfinished]})

    assert saved.status_code == 200, saved.text
    read = client.get(f"/projects/{project}/schema/drafts/curated").json()
    assert read["classes"][0]["text"] == {
        "transcription": "",
        "legibility": "legible",
        "reading_order": None,
    }
    refused = client.post(
        f"/projects/{project}/schema/drafts/curated/publish", json={"revision": read["revision"]}
    )
    assert refused.status_code == 422, refused.text
    assert refused.json()["code"] == "INVALID_SCHEMA"


def test_a_draft_designation_round_trips_and_publishes(client: TestClient, project: str) -> None:
    saved = client.put(f"/projects/{project}/schema/drafts/curated", json={"classes": [WORD]})
    assert saved.json()["classes"][0]["text"] == TEXT

    published = client.post(
        f"/projects/{project}/schema/drafts/curated/publish",
        json={"revision": saved.json()["revision"]},
    )

    assert published.status_code == 201, published.text
    assert published.json()["published"]["classes"][0]["text"] == TEXT


def test_a_draft_class_without_a_designation_answers_null(client: TestClient, project: str) -> None:
    saved = client.put(f"/projects/{project}/schema/drafts/curated", json={"classes": [SIGN]})

    assert saved.json()["classes"][0]["text"] is None
