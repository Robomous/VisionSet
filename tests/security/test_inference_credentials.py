# usage: uv run pytest tests/security/test_inference_credentials.py
"""The bearer token an http connection reads from the environment reaches the
endpoint the connection names and nowhere else."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from tests.fixtures.endpoint import serving_endpoint

from visionset.inference.http_provider import describe
from visionset.kernel.domain import ConnectionType, InferenceConnection
from visionset.kernel.errors import InferenceEndpointUnavailable

SECRET = "s3cret-value-9f2"


def hosted(url: str) -> InferenceConnection:
    return InferenceConnection(
        name="hosted",
        connection_type=ConnectionType.HTTP,
        model_id="acme/model",
        model_revision="v1",
        endpoint_url=url,
        credential_env="ACME_TOKEN",
    )


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_a_redirect_to_another_origin_never_carries_the_credential(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    monkeypatch.setenv("ACME_TOKEN", SECRET)
    with serving_endpoint() as elsewhere, serving_endpoint() as endpoint:
        endpoint.describe_status = status
        endpoint.describe_location = elsewhere.url
        with pytest.raises(InferenceEndpointUnavailable, match=f"answered {status}"):
            describe(hosted(endpoint.url))
        assert elsewhere.authorizations == []


def test_a_redirect_to_another_host_name_never_carries_the_credential(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ACME_TOKEN", SECRET)
    with serving_endpoint() as elsewhere, serving_endpoint() as endpoint:
        endpoint.describe_status = 302
        endpoint.describe_location = elsewhere.url.replace("127.0.0.1", "localhost")
        with pytest.raises(InferenceEndpointUnavailable):
            describe(hosted(endpoint.url))
        assert elsewhere.authorizations == []


def test_a_redirect_to_another_host_on_the_same_port_never_carries_the_credential(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ACME_TOKEN", SECRET)
    with serving_endpoint() as endpoint:
        endpoint.describe_status = 302
        endpoint.describe_location = endpoint.url.replace("127.0.0.1", "localhost")
        assert endpoint.describe_location != endpoint.url
        with pytest.raises(InferenceEndpointUnavailable, match="answered 302"):
            describe(hosted(endpoint.url))
        assert endpoint.authorizations == [f"Bearer {SECRET}"]


@contextmanager
def _redirecting_within_one_origin() -> Iterator[tuple[str, list[str | None]]]:
    seen: list[str | None] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/a":
                self.send_response(302)
                self.send_header("Location", "/b")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            seen.append(self.headers.get("Authorization"))
            payload = json.dumps({"model_ref": "acme/model@v1", "capability": "detect"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/a", seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_a_same_origin_redirect_is_followed_with_the_credential(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ACME_TOKEN", SECRET)
    with _redirecting_within_one_origin() as (url, seen):
        answer = describe(hosted(url))
    assert answer.model_ref == "acme/model@v1"
    assert seen == [f"Bearer {SECRET}"]


def test_no_refusal_prints_the_credential_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACME_TOKEN", SECRET)
    with serving_endpoint() as endpoint:
        endpoint.describe_status = 401
        endpoint.describe_body = "denied"
        with pytest.raises(InferenceEndpointUnavailable) as refused:
            describe(hosted(endpoint.url))
    assert SECRET not in str(refused.value)
