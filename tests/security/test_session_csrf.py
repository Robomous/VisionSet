"""A session cookie authenticates a page, so an unsafe request it rides must come from that page.

``SameSite=Strict`` ignores the port: a page on ``http://localhost:9999`` is
same-site with the app on ``http://localhost:8000`` and its cross-origin
body-less POSTs carry the cookie without a preflight. Bearer tokens are
presented deliberately and are not subject to this.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.server._probe import KNOWN_TOKEN, StubAuthProvider, handle_for, probe_app

from visionset.kernel.services import WorkspaceService
from visionset.server.dependencies import (
    TokenDep,
    get_auth_provider,
    protected_router,
)
from visionset.server.session import COOKIE_NAME, MODE_ENV_VAR

MUTATE: Final = "/csrf/mutate"
UNSAFE: Final = ("POST", "PUT", "PATCH", "DELETE")


@pytest.fixture()
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(root))
    monkeypatch.delenv(MODE_ENV_VAR, raising=False)
    yield root


def _app(root: Path) -> FastAPI:
    app = probe_app()
    router = protected_router(prefix="/csrf", tags=["csrf"])

    @router.api_route("/mutate", methods=[*UNSAFE, "GET", "HEAD"])
    def mutate(token: TokenDep) -> dict[str, str]:
        return {"ok": "yes"}

    app.include_router(router)
    app.state.workspace_handle = handle_for(root)
    app.dependency_overrides[get_auth_provider] = lambda: StubAuthProvider()
    return app


@pytest.fixture()
def client(workspace: Path) -> Iterator[TestClient]:
    with TestClient(
        _app(workspace), client=("127.0.0.1", 5000), base_url="http://localhost:8000"
    ) as c:
        assert c.get("/session").json()
        assert COOKIE_NAME in c.cookies
        yield c


@pytest.mark.parametrize("method", UNSAFE)
@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "http://localhost:9999"},
        {"Origin": "http://evil.example"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Origin": "http://localhost:8000", "Sec-Fetch-Site": "same-site"},
    ],
)
def test_a_cookie_request_from_another_origin_is_refused(
    client: TestClient, method: str, headers: dict[str, str]
) -> None:
    answer = client.request(method, MUTATE, headers=headers)
    assert answer.status_code == 403
    assert answer.json()["code"] == "FORBIDDEN"


@pytest.mark.parametrize("method", UNSAFE)
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": "http://localhost:8000"},
        {"Sec-Fetch-Site": "same-origin"},
        {"Sec-Fetch-Site": "none"},
        {"Origin": "http://localhost:5173", "Sec-Fetch-Site": "same-origin"},
    ],
)
def test_a_cookie_request_from_this_origin_is_served(
    client: TestClient, method: str, headers: dict[str, str]
) -> None:
    assert client.request(method, MUTATE, headers=headers).status_code == 200


@pytest.mark.parametrize("method", UNSAFE)
@pytest.mark.parametrize(
    ("host", "headers", "status"),
    [
        ("machine.lan:8080", {"Origin": "http://machine.lan:8080"}, 200),
        ("machine.lan:8080", {"Origin": "http://machine.lan"}, 403),
        ("machine.lan:8080", {"Origin": "https://machine.lan:8080"}, 403),
        ("machine.lan", {"Origin": "https://machine.lan"}, 403),
        (
            "machine.lan",
            {"Origin": "https://machine.lan", "X-Forwarded-Proto": "https"},
            200,
        ),
        (
            "machine.lan",
            {"Origin": "http://machine.lan", "X-Forwarded-Proto": "https"},
            403,
        ),
        (
            "machine.lan",
            {"Origin": "https://evil.example", "X-Forwarded-Proto": "https"},
            403,
        ),
    ],
)
def test_origin_is_compared_with_host_scheme_and_port(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    host: str,
    headers: dict[str, str],
    status: int,
) -> None:
    monkeypatch.setenv(MODE_ENV_VAR, "always")
    with TestClient(
        _app(workspace), client=("127.0.0.1", 5000), base_url="http://machine.lan"
    ) as c:
        assert c.get("/session").json()
        answer = c.request(method, MUTATE, headers={"Host": host, **headers})
    assert answer.status_code == status


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_safe_methods_are_not_checked(client: TestClient, method: str) -> None:
    headers = {"Origin": "http://localhost:9999", "Sec-Fetch-Site": "cross-site"}
    assert client.request(method, MUTATE, headers=headers).status_code == 200


@pytest.mark.parametrize("method", UNSAFE)
def test_a_bearer_token_ignores_origin(workspace: Path, method: str) -> None:
    headers = {
        "Authorization": f"Bearer {KNOWN_TOKEN}",
        "Origin": "http://evil.example",
        "Sec-Fetch-Site": "cross-site",
    }
    with TestClient(_app(workspace), base_url="http://localhost:8000") as plain:
        assert plain.request(method, MUTATE, headers=headers).status_code == 200


def test_always_mode_issues_a_session_to_any_peer(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(MODE_ENV_VAR, "always")
    with TestClient(
        _app(workspace), client=("192.168.1.42", 5000), base_url="http://machine.lan"
    ) as c:
        assert c.get("/session").json()
        assert COOKIE_NAME in c.cookies
