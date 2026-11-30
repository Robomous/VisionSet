# usage: uv run pytest tests/security/test_inference_credentials_never_logged.py
"""The bearer token an http connection reads from the environment appears in no log
record, no output stream and no error text — on a call that succeeds, and on every
way a call can fail."""

from __future__ import annotations

import logging
import traceback
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest
from tests.fixtures.endpoint import Endpoint, closed_port, serving_endpoint
from tests.fixtures.media import write_image

from visionset.inference import http_provider
from visionset.inference.http_provider import RemoteDetector, RemoteSegmenter, describe
from visionset.kernel.domain import (
    ConnectionType,
    InferenceConnection,
    PointPrompt,
    PredictionRequest,
    PredictionTarget,
    TextPrompt,
)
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


def a_request(tmp_path: Path, prompt: PointPrompt | TextPrompt) -> PredictionRequest:
    content = write_image(tmp_path / "t.png", size=(20, 16)).read_bytes()
    target = PredictionTarget(asset_id=uuid4(), content=content, media_type="image/png")
    return PredictionRequest(targets=(target,), prompt=prompt)


def assert_nothing_carries_the_secret(
    caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    for record in caplog.records:
        assert SECRET not in record.getMessage()
        assert SECRET not in repr(record.args)
        assert SECRET not in (record.exc_text or "")
    out, err = capfd.readouterr()
    assert SECRET not in out + err


def assert_no_error_text_carries_the_secret(raised: BaseException) -> None:
    assert SECRET not in str(raised)
    assert SECRET not in repr(raised)
    assert SECRET not in "".join(traceback.format_exception(raised))


@pytest.fixture(autouse=True)
def _credential(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setenv("ACME_TOKEN", SECRET)
    caplog.set_level(logging.DEBUG)


def test_successful_calls_leave_the_credential_out_of_every_log_and_stream(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    with serving_endpoint() as endpoint:
        connection = hosted(endpoint.url)
        describe(connection)
        list(
            RemoteSegmenter(connection).segment(
                a_request(tmp_path, PointPrompt(positive=((3.0, 3.0),)))
            )
        )
        list(RemoteDetector(connection).predict(a_request(tmp_path, TextPrompt(phrases=("cat",)))))
        assert endpoint.authorizations == [f"Bearer {SECRET}"] * 3
    assert_nothing_carries_the_secret(caplog, capfd)


def _unreachable(endpoint: Endpoint) -> str:
    return closed_port()


def _refused(endpoint: Endpoint) -> str:
    endpoint.describe_status = 401
    endpoint.describe_body = "denied"
    return endpoint.url


def _echoing_the_token_in_a_refusal(endpoint: Endpoint) -> str:
    endpoint.describe_status = 403
    endpoint.describe_body = f"invalid bearer token {SECRET} for this model"
    return endpoint.url


def _echoing_the_whole_header(endpoint: Endpoint) -> str:
    endpoint.describe_status = 500
    endpoint.describe_body = f"upstream failed handling Authorization: Bearer {SECRET}"
    return endpoint.url


def _echoing_the_token_across_the_cut(endpoint: Endpoint) -> str:
    endpoint.describe_status = 403
    endpoint.describe_body = "x" * (200 - len(SECRET) // 2) + SECRET + " trailing"
    return endpoint.url


def _not_json(endpoint: Endpoint) -> str:
    endpoint.describe_body = "not json at all"
    return endpoint.url


def _truncated(endpoint: Endpoint) -> str:
    endpoint.truncate_body = True
    return endpoint.url


FAILURES: list[Callable[[Endpoint], str]] = [
    _unreachable,
    _refused,
    _echoing_the_token_in_a_refusal,
    _echoing_the_whole_header,
    _echoing_the_token_across_the_cut,
    _not_json,
    _truncated,
]


@pytest.mark.parametrize("failure", FAILURES, ids=lambda one: one.__name__.strip("_"))
def test_a_failed_call_leaves_the_credential_out_of_the_error_and_every_log(
    failure: Callable[[Endpoint], str],
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    with serving_endpoint() as endpoint:
        url = failure(endpoint)
        with pytest.raises(InferenceEndpointUnavailable) as raised:
            describe(hosted(url))
    assert_no_error_text_carries_the_secret(raised.value)
    assert_nothing_carries_the_secret(caplog, capfd)


def test_a_refused_run_leaves_the_credential_out_of_the_error(tmp_path: Path) -> None:
    with serving_endpoint() as endpoint:
        endpoint.predict_status = 500
        endpoint.predict_body = f"rejected {SECRET}"
        connection = hosted(endpoint.url)
        with pytest.raises(InferenceEndpointUnavailable) as segmented:
            list(
                RemoteSegmenter(connection).segment(
                    a_request(tmp_path, PointPrompt(positive=((3.0, 3.0),)))
                )
            )
        with pytest.raises(InferenceEndpointUnavailable) as detected:
            list(
                RemoteDetector(connection).predict(
                    a_request(tmp_path, TextPrompt(phrases=("cat",)))
                )
            )
    assert_no_error_text_carries_the_secret(segmented.value)
    assert_no_error_text_carries_the_secret(detected.value)


@pytest.mark.parametrize("padding", ["\n", "\r", "\r\n", " ", "\t", "x\ny"])
def test_a_credential_a_header_cannot_carry_is_refused_naming_only_the_variable(
    padding: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("ACME_TOKEN", f"{SECRET}{padding}")
    with serving_endpoint() as endpoint:
        with pytest.raises(InferenceEndpointUnavailable) as raised:
            describe(hosted(endpoint.url))
        assert endpoint.authorizations == []
    assert "ACME_TOKEN" in str(raised.value)
    assert_no_error_text_carries_the_secret(raised.value)
    assert_nothing_carries_the_secret(caplog, capfd)


def test_a_whitespace_only_credential_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACME_TOKEN", "   ")
    with serving_endpoint() as endpoint:
        with pytest.raises(InferenceEndpointUnavailable, match="ACME_TOKEN"):
            describe(hosted(endpoint.url))
        assert endpoint.authorizations == []


def test_an_unexpected_transport_error_that_quotes_the_token_is_redacted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def quoting(*_: object, **__: object) -> None:
        raise ValueError(f"Invalid header value b'Bearer {SECRET}'")

    monkeypatch.setattr(http_provider._OPENER, "open", quoting)
    with pytest.raises(InferenceEndpointUnavailable) as raised:
        describe(hosted("https://example.test/v1"))
    assert SECRET not in str(raised.value)


def test_a_token_straddling_the_cut_leaves_no_fragment_of_itself() -> None:
    half = len(SECRET) // 2
    with serving_endpoint() as endpoint:
        endpoint.describe_status = 403
        endpoint.describe_body = "x" * (200 - half) + SECRET + " trailing"
        with pytest.raises(InferenceEndpointUnavailable) as raised:
            describe(hosted(endpoint.url))
    assert SECRET[:half] not in str(raised.value)
