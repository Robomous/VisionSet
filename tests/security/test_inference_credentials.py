# usage: uv run pytest tests/security/test_inference_credentials.py
"""The bearer token an http connection reads from the environment reaches the
endpoint the connection names and nowhere else."""

from __future__ import annotations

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


def test_no_refusal_prints_the_credential_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACME_TOKEN", SECRET)
    with serving_endpoint() as endpoint:
        endpoint.describe_status = 401
        endpoint.describe_body = "denied"
        with pytest.raises(InferenceEndpointUnavailable) as refused:
            describe(hosted(endpoint.url))
    assert SECRET not in str(refused.value)
