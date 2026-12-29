"""The annotation schema endpoints, against a real workspace on disk.

Versions are 1..N and none is ever edited, so the only write here is appending
the next one. The rest is reading, plus the two gates on narrowing the contract.
"""

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client

from visionset.kernel.domain import GeometryType
from visionset.kernel.services import schema_service


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws") as made:
        yield made


@pytest.fixture()
def project(client: TestClient) -> str:
    """A project id to hang schema versions off."""
    response = client.post("/projects", json={"name": "road-signs"})
    assert response.status_code == 201, response.text
    project_id: str = response.json()["id"]
    return project_id


def post_version(client: TestClient, project: str, *classes: dict[str, Any], **query: Any) -> Any:
    return client.post(
        f"/projects/{project}/schema/versions", json={"classes": list(classes)}, params=query
    )


def version_of(response: Any) -> Any:
    """The version out of a publication response.

    `POST /schema/versions` answers `{version, advanced_batches}` since #381 — the
    version plus the open batches that moved onto it. The reads still answer a
    bare version, so this is deliberately *not* applied to them: a helper used on
    both would hide which shape a route actually returns.
    """
    return response.json()["published"]


def a_class(name: str = "sign", **overrides: Any) -> dict[str, Any]:
    return {"name": name, "geometries": ["bbox"], **overrides}


# --- the empty start ---------------------------------------------------------


def test_a_project_with_no_schema_lists_nothing_and_has_no_active_version(
    client: TestClient, project: str
) -> None:
    """Schema-less is the ordinary starting state, so listing is not a refusal."""
    active = client.get(f"/projects/{project}/schema")
    assert active.status_code == 404
    assert active.json()["code"] == "SCHEMA_NOT_FOUND"

    listing = client.get(f"/projects/{project}/schema/versions")
    assert listing.status_code == 200
    assert listing.json() == {"items": [], "total": 0}


# --- appending versions ------------------------------------------------------


def test_versions_are_numbered_from_one_and_none_is_ever_edited(
    client: TestClient, project: str
) -> None:
    """Sending the classes already in force writes nothing, and is a 201 all the same: the
    contract declares one 2xx response per operation — `scripts/generate_client.mjs`
    enforces it — and the version a client holds afterwards is the one in force either way.

    A colour-only change does write one: identity is the stored classes, not the diff.
    """
    first = post_version(client, project, a_class())
    assert first.status_code == 201
    assert version_of(first)["version"] == 1
    assert version_of(first)["project_id"] == project

    again = post_version(client, project, a_class())
    assert again.status_code == 201
    assert again.json() == first.json()
    assert client.get(f"/projects/{project}/schema/versions").json()["total"] == 1

    coloured = post_version(client, project, a_class(color="#eb5a47"))
    assert coloured.status_code == 201
    assert version_of(coloured)["version"] == 2
    post_version(client, project, a_class(), a_class("lane", geometries=("polygon",)))

    active = client.get(f"/projects/{project}/schema").json()
    assert active["version"] == 3
    assert [c["name"] for c in active["classes"]] == ["sign", "lane"]
    old = client.get(f"/projects/{project}/schema/versions/1").json()
    assert old["version"] == 1
    assert [c["name"] for c in old["classes"]] == ["sign"]
    listed = client.get(f"/projects/{project}/schema/versions").json()
    assert [item["version"] for item in listed["items"]] == [1, 2, 3]
    assert listed["total"] == 3

    # `ge=1` mirrors the domain's own bound: without it, `0` would come back as a 404
    # about a version that could not have existed.
    unknown = client.get(f"/projects/{project}/schema/versions/7")
    zero = client.get(f"/projects/{project}/schema/versions/0")
    assert (unknown.status_code, unknown.json()["code"]) == (404, "SCHEMA_NOT_FOUND")
    assert (zero.status_code, zero.json()["code"]) == (422, "VALIDATION_ERROR")


# --- what a version may contain ----------------------------------------------


def test_a_class_with_an_unimplemented_geometry_is_422_unsupported_geometry(
    client: TestClient, project: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A member in the enum with no implementation gets a precise refusal.

    The wire model keeps every member deliberately, so naming one gets this
    rather than "not a valid enumeration member". Every member is implemented
    today, so the set is narrowed to keep the guard reachable.
    """
    monkeypatch.setattr(
        schema_service,
        "IMPLEMENTED_GEOMETRIES",
        frozenset(GeometryType) - {GeometryType.KEYPOINTS},
    )
    response = post_version(client, project, a_class(geometries=("keypoints",)))

    assert response.status_code == 422
    assert response.json()["code"] == "UNSUPPORTED_GEOMETRY"


def test_classes_the_contract_or_the_kernel_refuses_are_422_and_write_nothing(
    client: TestClient, project: str
) -> None:
    select = {"name": "weather", "kind": "select"}
    mistyped = {"name": "occluded", "kind": "boolean", "default": "yes"}
    refusals: list[tuple[list[dict[str, Any]], str, str]] = [
        ([a_class(geometries=("hexagon",))], "VALIDATION_ERROR", ""),
        # A cross-class rule, so it belongs to the service and not to `LabelClass`.
        ([a_class("Sign"), a_class("sign")], "INVALID_SCHEMA", ""),
        ([a_class(attributes=[select])], "VALIDATION_ERROR", "needs at least one option"),
        ([a_class(attributes=[mistyped])], "VALIDATION_ERROR", ""),
    ]
    for classes, code, said in refusals:
        response = post_version(client, project, *classes)
        assert response.status_code == 422
        assert response.json()["code"] == code
        assert said in response.text
    assert client.get(f"/projects/{project}/schema/versions").json()["total"] == 0


def test_a_blank_class_name_is_422_validation_error_not_500(
    client: TestClient, project: str
) -> None:
    """The trap this whole design turns on.

    `LabelClass` refuses a blank name with a `pydantic.ValidationError`. Built in
    the route body that is neither a domain error nor a request-validation
    failure, so it reaches the catch-all handler and answers 500 to a plainly
    malformed payload. `LabelClassBody` builds the domain object during parsing
    instead, which puts the domain's own message on the offending field.

    The `loc` reaches all the way to `name` rather than stopping at the class:
    pydantic merges a `ValidationError` raised *inside* a validator into the
    outer path, so the domain's field-level location survives the conversion.
    """
    response = post_version(client, project, a_class(" "))

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    error = response.json()["detail"]["errors"][0]
    assert error["loc"] == ["body", "classes", 0, "name"]
    assert "at least one non-blank character" in error["msg"]


def test_attributes_and_colors_survive_the_round_trip(client: TestClient, project: str) -> None:
    attribute = {
        "name": "weather",
        "kind": "select",
        "required": True,
        "options": ["sun", "rain"],
        "default": "sun",
    }
    label_class = a_class(color="#ff0000", attributes=[attribute])

    post_version(client, project, label_class)
    body = client.get(f"/projects/{project}/schema").json()

    assert body["classes"] == [
        {
            "name": "sign",
            "geometries": ["bbox"],
            "color": "#ff0000",
            "attributes": [attribute],
            "keypoints": None,
            "text": None,
        }
    ]


# --- the gate on narrowing ---------------------------------------------------


def test_removing_a_class_is_409_until_the_retry_consents(client: TestClient, project: str) -> None:
    """Retrying is the identical body plus one query parameter."""
    post_version(client, project, a_class("sign"), a_class("lane"))

    refused = post_version(client, project, a_class("sign"))
    assert refused.status_code == 409
    assert refused.json()["code"] == "DESTRUCTIVE_SCHEMA_CHANGE"

    response = post_version(client, project, a_class("sign"), allow_destructive=True)
    assert response.status_code == 201
    assert [c["name"] for c in version_of(response)["classes"]] == ["sign"]


# --- an unknown project ------------------------------------------------------


def test_every_schema_route_refuses_an_unknown_project_and_a_missing_token(
    client: TestClient, project: str
) -> None:
    """`PROJECT_NOT_FOUND`: a different code from `SCHEMA_NOT_FOUND`, at the same status."""
    for method, suffix in (
        ("POST", "/versions"),
        ("GET", "/versions"),
        ("GET", "/versions/1"),
        ("GET", ""),
        ("GET", "/compare?from=1&to=2"),
    ):
        unknown = client.request(
            method, f"/projects/{uuid4()}/schema{suffix}", json={"classes": []}
        )
        assert unknown.status_code == 404, f"{method} {suffix}"
        assert unknown.json()["code"] == "PROJECT_NOT_FOUND"
        anonymous = client.request(
            method,
            f"/projects/{project}/schema{suffix}",
            json={"classes": []},
            headers={"Authorization": ""},
        )
        assert anonymous.status_code == 401, f"{method} {suffix}"
        assert anonymous.json()["code"] == "UNAUTHORIZED"


# --- the commit message, and when it was written ------------------------------


def test_a_version_carries_what_was_said_about_it_and_a_server_stamped_moment(
    client: TestClient, project: str
) -> None:
    """The commit message and the kind of work, each version's own in the listing.

    Omitting either is legal and answers null: the server does not choose on the client's
    behalf, and an empty message is not a name. A version is immutable, so its message is
    too — by having no door. A provenance outside the enum is refused in request parsing,
    because the column is plain text and nothing below this layer would refuse it.
    """
    names = ("sign", "lane", "kiosk")
    stated: list[dict[str, Any]] = [
        {"description": "the first contract", "provenance": "curated"},
        {"description": "   ", "provenance": "annotation"},
        {},
    ]
    for upto, extra in enumerate(stated, start=1):
        response = client.post(
            f"/projects/{project}/schema/versions",
            json={"classes": [a_class(name) for name in names[:upto]], **extra},
        )
        assert response.status_code == 201
        # Parsed rather than pattern-matched: the claim is that it is a real UTC
        # instant, not that it looks like one.
        assert datetime.fromisoformat(version_of(response)["created_at"]).tzinfo is not None

    invented = client.post(
        f"/projects/{project}/schema/versions",
        json={"classes": [a_class("other")], "provenance": "invented"},
    )
    assert invented.status_code == 422
    assert invented.json()["code"] == "VALIDATION_ERROR"
    for method in (client.patch, client.put):
        edited = method(
            f"/projects/{project}/schema/versions/1", json={"description": "second thoughts"}
        )
        assert edited.status_code in (404, 405), edited.status_code

    listed = client.get(f"/projects/{project}/schema/versions").json()["items"]
    assert [v["description"] for v in listed] == ["the first contract", None, None]
    assert [v["provenance"] for v in listed] == ["curated", "annotation", None]
    assert all(v["created_at"] for v in listed)


# --- comparing two versions ---------------------------------------------------


def compare(client: TestClient, project: str, **query: Any) -> Any:
    return client.get(f"/projects/{project}/schema/compare", params=query)


def test_a_comparison_is_the_kernel_classifiers_answer(client: TestClient, project: str) -> None:
    """One additive change and one destructive one, end to end over HTTP."""
    post_version(client, project, a_class("sign"), a_class("lane"))
    post_version(client, project, a_class("sign"), a_class("crossing"), allow_destructive=True)

    response = compare(client, project, **{"from": 1, "to": 2})

    assert response.status_code == 200
    body = response.json()
    assert body["is_destructive"] is True
    assert body["destructive_classes"] == ["lane"]
    kinds = {(c["label_class"], c["kind"]) for c in body["changes"]}
    assert ("crossing", "additive") in kinds
    assert ("lane", "destructive") in kinds


def test_the_order_of_the_two_versions_is_the_question(client: TestClient, project: str) -> None:
    """`from=2&to=1` asks what going *back* would cost, and it is a different answer."""
    post_version(client, project, a_class("sign"))
    post_version(client, project, a_class("sign"), a_class("lane"))

    forward = compare(client, project, **{"from": 1, "to": 2}).json()
    backward = compare(client, project, **{"from": 2, "to": 1}).json()
    itself = compare(client, project, **{"from": 1, "to": 1}).json()

    assert forward["is_destructive"] is False
    assert forward["destructive_classes"] == []
    assert [c["kind"] for c in forward["changes"]] == ["additive"]
    assert backward["is_destructive"] is True
    assert backward["destructive_classes"] == ["lane"]
    assert itself == {"is_destructive": False, "destructive_classes": [], "changes": []}


def test_an_attribute_level_change_names_the_attribute(client: TestClient, project: str) -> None:
    """The field exists so a diff can say *which* attribute, not just which class."""
    post_version(
        client,
        project,
        a_class("sign", attributes=[{"name": "occluded", "kind": "boolean"}]),
    )
    post_version(client, project, a_class("sign"), allow_destructive=True)

    body = compare(client, project, **{"from": 1, "to": 2}).json()

    assert [(c["label_class"], c["attribute"]) for c in body["changes"]] == [("sign", "occluded")]


def test_a_comparison_that_names_no_two_versions_is_refused(
    client: TestClient, project: str
) -> None:
    """The standing trap: mirror the domain's own bound in the Query bound. Without `ge=1`
    a zero comes back as a 404 about a version that could never have existed — which reads
    as "not yet" rather than as "never"."""
    post_version(client, project, a_class("sign"))

    unknown = compare(client, project, **{"from": 1, "to": 9})
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "SCHEMA_NOT_FOUND"
    for query in ({"from": 0, "to": 1}, {"from": 1, "to": 0}, {"from": 1}, {"to": 1}):
        response = compare(client, project, **query)
        assert response.status_code == 422, query
        assert response.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"classes": [{"name": "x\ud800", "geometries": ["bbox"]}]}, "VALIDATION_ERROR"),
        (
            {"classes": [{"name": "x", "geometries": ["bbox"]}], "description": "x\ud800"},
            "INVALID_SCHEMA",
        ),
    ],
    ids=["class", "description"],
)
def test_text_utf8_cannot_encode_publishes_no_version(
    client: TestClient, body: dict[str, object], code: str
) -> None:
    project = client.post("/projects", json={"name": "half"}).json()["id"]
    response = client.post(
        f"/projects/{project}/schema/versions",
        content=json.dumps(body),
        headers={"Content-Type": "application/json"},
    )
    assert (response.status_code, response.json()["code"]) == (422, code)
    assert client.get(f"/projects/{project}/schema").json()["code"] == "SCHEMA_NOT_FOUND"
