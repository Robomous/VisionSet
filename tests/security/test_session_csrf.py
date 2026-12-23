"""A session cookie authenticates a page, so an unsafe request it rides must come from that page.

``SameSite=Strict`` ignores the port: a page on ``http://localhost:9999`` is
same-site with the app on ``http://localhost:8000`` and its cross-origin
body-less POSTs carry the cookie without a preflight. Bearer tokens are
presented deliberately and are not subject to this.
"""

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


@pytest.fixture(scope="module")
def app(tmp_path_factory: pytest.TempPathFactory) -> FastAPI:
    """One application for the module: no request here changes anything it serves."""
    root = tmp_path_factory.mktemp("csrf") / "ws"
    WorkspaceService.init(root).close()
    return _app(root)


@pytest.fixture(autouse=True)
def served_workspace(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(app.state.served_root))
    monkeypatch.delenv(MODE_ENV_VAR, raising=False)


def _app(root: Path) -> FastAPI:
    app = probe_app()
    router = protected_router(prefix="/csrf", tags=["csrf"])

    @router.api_route("/mutate", methods=[*UNSAFE, "GET", "HEAD"])
    def mutate(token: TokenDep) -> dict[str, str]:
        return {"ok": "yes"}

    app.include_router(router)
    app.state.workspace_handle = handle_for(root)
    app.dependency_overrides[get_auth_provider] = lambda: StubAuthProvider()
    app.state.served_root = root
    return app


@pytest.fixture()
def client(app: FastAPI) -> TestClient:
    made = TestClient(app, client=("127.0.0.1", 5000), base_url="http://localhost:8000")
    assert made.get("/session").json()
    assert COOKIE_NAME in made.cookies
    return made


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
    client: TestClient, headers: dict[str, str]
) -> None:
    for method in UNSAFE:
        answer = client.request(method, MUTATE, headers=headers)
        assert answer.status_code == 403, method
        assert answer.json()["code"] == "FORBIDDEN"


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
    client: TestClient, headers: dict[str, str]
) -> None:
    for method in UNSAFE:
        assert client.request(method, MUTATE, headers=headers).status_code == 200, method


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
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    host: str,
    headers: dict[str, str],
    status: int,
) -> None:
    monkeypatch.setenv(MODE_ENV_VAR, "always")
    c = TestClient(app, client=("127.0.0.1", 5000), base_url="http://machine.lan")
    assert c.get("/session").json()
    for method in UNSAFE:
        answer = c.request(method, MUTATE, headers={"Host": host, **headers})
        assert answer.status_code == status, method


def test_safe_methods_are_not_checked(client: TestClient) -> None:
    headers = {"Origin": "http://localhost:9999", "Sec-Fetch-Site": "cross-site"}
    for method in ("GET", "HEAD"):
        assert client.request(method, MUTATE, headers=headers).status_code == 200, method


def test_a_bearer_token_ignores_origin(app: FastAPI) -> None:
    headers = {
        "Authorization": f"Bearer {KNOWN_TOKEN}",
        "Origin": "http://evil.example",
        "Sec-Fetch-Site": "cross-site",
    }
    plain = TestClient(app, base_url="http://localhost:8000")
    for method in UNSAFE:
        assert plain.request(method, MUTATE, headers=headers).status_code == 200, method


def test_always_mode_issues_a_session_to_any_peer(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(MODE_ENV_VAR, "always")
    c = TestClient(app, client=("192.168.1.42", 5000), base_url="http://machine.lan")
    assert c.get("/session").json()
    assert COOKIE_NAME in c.cookies
