# usage: uv run pytest tests/inference/test_http_provider.py
"""The http driver against a real endpoint: what it sends, what it reads back,
and the one sentence every failure becomes."""

from __future__ import annotations

import base64
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from tests.fixtures.endpoint import closed_port, mask_png, serving_endpoint
from tests.fixtures.media import write_image

from visionset.inference import http_provider
from visionset.inference.families import offers_of
from visionset.inference.http_provider import (
    HTTP_PROVIDER_ID,
    MAX_RESPONSE_BYTES,
    HttpProvider,
    RemoteDetector,
    RemoteSegmenter,
    ask_endpoint,
    describe,
)
from visionset.inference.providers import ProviderPool
from visionset.kernel.domain import (
    ALLOWED_HOSTS_ENV_VAR,
    CREDENTIAL_ENVS_ENV_VAR,
    BboxGeometry,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    PointPrompt,
    PredictionRequest,
    PredictionTarget,
    ServedCapability,
    Task,
    TextPrompt,
)
from visionset.kernel.errors import (
    InferenceConnectionNotTestable,
    InferenceEndpointUnavailable,
    UnsupportedPrompt,
)
from visionset.kernel.ports import ModelProvider, PointSegmenter, Provider, WeightsSource
from visionset.kernel.services import InferenceConnectionService, WorkspaceService


@pytest.fixture()
def workspace(tmp_path: Path) -> Iterator[WorkspaceService]:
    made = WorkspaceService.init(tmp_path / "ws", name="http")
    try:
        yield made
    finally:
        made.close()


def hosted(url: str, **overrides: object) -> InferenceConnection:
    fields: dict[str, object] = {
        "name": "hosted",
        "connection_type": ConnectionType.HTTP,
        "model_id": "acme/model",
        "model_revision": "v1",
        "endpoint_url": url,
    }
    return InferenceConnection(**(fields | overrides))  # type: ignore[arg-type]


def a_request(
    tmp_path: Path,
    prompt: PointPrompt | TextPrompt,
    *,
    targets: int = 1,
    minimum_confidence: float = 0.0,
    orientation: int | None = None,
) -> PredictionRequest:
    path = write_image(tmp_path / "t.png", size=(20, 16), orientation=orientation)
    content = path.read_bytes()
    return PredictionRequest(
        targets=tuple(
            PredictionTarget(asset_id=uuid4(), content=content, media_type="image/png")
            for _ in range(targets)
        ),
        prompt=prompt,
        minimum_confidence=minimum_confidence,
    )


POINT, TEXT = ModelCapability.POINT_SUGGEST, ModelCapability.TEXT_DETECT
POINTS = PointPrompt(positive=((3.0, 3.0),))
WORDS = TextPrompt(phrases=("cat",))


# --- what the driver declares --------------------------------------------------


def test_the_driver_serves_both_capabilities_and_fetches_nothing() -> None:
    driver = HttpProvider()
    assert isinstance(driver, Provider)
    assert not isinstance(driver, WeightsSource)
    assert set(driver.families) == {"point_suggest", "text_detect"}
    assert driver.curated == ()


def test_build_picks_the_port_the_family_implies(tmp_path: Path) -> None:
    driver = HttpProvider()
    connection = hosted("http://127.0.0.1:9/predict")
    assert isinstance(
        driver.build(connection, family="point_suggest", workspace_root=tmp_path), PointSegmenter
    )
    assert isinstance(
        driver.build(connection, family="text_detect", workspace_root=tmp_path), ModelProvider
    )


# --- describe ---------------------------------------------------------------


def test_describe_reads_the_endpoint_declaration() -> None:
    with serving_endpoint(capability="text_detect", model_ref="acme/detector@9") as endpoint:
        answer = describe(hosted(endpoint.url))
    assert (answer.model_ref, answer.capability) == ("acme/detector@9", "text_detect")


def test_a_describe_outside_the_contract_names_the_endpoint_and_the_failure() -> None:
    with serving_endpoint() as endpoint:
        for status, body, said in (
            (500, None, "answered 500"),
            (200, "not json", "not JSON"),
            (200, {"capability": "point_suggest"}, "model_ref"),
            (200, {"model_ref": "x", "capability": ""}, "capability"),
        ):
            endpoint.describe_status, endpoint.describe_body = status, body
            with pytest.raises(InferenceEndpointUnavailable) as refused:
                describe(hosted(endpoint.url))
            assert urlsplit(endpoint.url).netloc in str(refused.value)
            assert said in str(refused.value)


def test_an_endpoint_nothing_listens_on_is_unreachable_not_a_traceback() -> None:
    url = closed_port()
    with pytest.raises(InferenceEndpointUnavailable, match="could not be reached") as refused:
        describe(hosted(url))
    assert urlsplit(url).netloc in str(refused.value)


def test_an_unparseable_ipv6_url_is_unreachable_not_a_traceback() -> None:
    url = "http://[::1"
    with pytest.raises(InferenceEndpointUnavailable, match="could not be parsed") as refused:
        describe(hosted(url))
    assert "'hosted'" in str(refused.value)


def test_a_key_in_the_query_string_never_reaches_a_message() -> None:
    """Accepted, but only the host is ever printed (#961)."""
    with serving_endpoint() as endpoint:
        endpoint.describe_status = 500
        with pytest.raises(InferenceEndpointUnavailable, match="answered 500") as refused:
            describe(hosted(f"{endpoint.url}?api_key=NOT-A-REAL-SECRET"))
    assert "NOT-A-REAL-SECRET" not in str(refused.value)
    assert urlsplit(endpoint.url).netloc in str(refused.value)


def test_a_stored_endpoint_with_a_credential_is_refused_without_echoing_it() -> None:
    """#961: a row written before the write-time rule can still hold one."""
    with pytest.raises(InferenceEndpointUnavailable, match="credential_env") as refused:
        describe(hosted("https://someone:not-a-real-secret@example.invalid/"))
    assert "not-a-real-secret" not in str(refused.value)


def test_a_stalled_error_body_times_out_rather_than_hanging(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(http_provider, "DESCRIBE_TIMEOUT", 0.5)
    with serving_endpoint() as endpoint:
        endpoint.describe_status = 500
        endpoint.stall_error_body = True
        started = time.monotonic()
        with pytest.raises(InferenceEndpointUnavailable, match="answered 500") as refused:
            describe(hosted(endpoint.url))
        elapsed = time.monotonic() - started
    assert urlsplit(endpoint.url).netloc in str(refused.value)
    assert elapsed < 1.5


def test_a_response_over_the_ceiling_is_refused_not_buffered_whole() -> None:
    with serving_endpoint() as endpoint:
        endpoint.describe_body = "x" * (MAX_RESPONSE_BYTES + 10)
        with pytest.raises(InferenceEndpointUnavailable, match="more than") as refused:
            describe(hosted(endpoint.url))
    assert urlsplit(endpoint.url).netloc in str(refused.value)


def test_only_http_and_https_are_ever_opened() -> None:
    with pytest.raises(InferenceEndpointUnavailable, match="http or https"):
        describe(hosted("file:///etc/hosts"))


def test_a_redirect_to_a_foreign_scheme_is_refused_not_followed() -> None:
    """A followed redirect would try to open the ftp URL and fail there
    instead — "answered 302" is only true of the refusal, before anything
    followed it."""
    with serving_endpoint() as endpoint:
        endpoint.describe_status = 302
        endpoint.describe_location = "ftp://127.0.0.1/x"
        with pytest.raises(InferenceEndpointUnavailable, match="answered 302") as refused:
            describe(hosted(endpoint.url))
    assert urlsplit(endpoint.url).netloc in str(refused.value)


def test_a_body_shorter_than_its_declared_length_is_one_sentence_not_a_traceback() -> None:
    with serving_endpoint() as endpoint:
        endpoint.truncate_body = True
        with pytest.raises(InferenceEndpointUnavailable) as refused:
            describe(hosted(endpoint.url))
    assert urlsplit(endpoint.url).netloc in str(refused.value)


# --- predict ----------------------------------------------------------------


def test_a_text_prompt_comes_back_as_regions_in_the_domain_vocabulary(tmp_path: Path) -> None:
    with serving_endpoint(capability="text_detect") as endpoint:
        runner = RemoteDetector(hosted(endpoint.url))
        request = a_request(tmp_path, WORDS)
        (answer,) = list(runner.predict(request))
        sent = endpoint.requests[0]
    assert answer.asset_id == request.targets[0].asset_id
    assert answer.model_ref == "fake/remote@1"
    assert answer.regions[0].label == "cat"
    assert isinstance(answer.regions[0].geometry, BboxGeometry)
    assert sent["prompt"] == {"kind": "text", "phrases": ["cat"]}
    assert sent["minimum_confidence"] == 0.0
    assert base64.b64decode(sent["targets"][0]["content"]) == request.targets[0].content
    assert sent["targets"][0]["media_type"] == "image/png"


def test_a_below_threshold_region_is_dropped_and_an_at_or_above_one_kept(tmp_path: Path) -> None:
    """The fixture answers one region at confidence 0.8: a threshold above it
    drops it, and a threshold at or below it keeps it."""
    with serving_endpoint(capability="text_detect") as endpoint:
        runner = RemoteDetector(hosted(endpoint.url))
        (dropped,) = list(runner.predict(a_request(tmp_path, WORDS, minimum_confidence=0.85)))
        (kept,) = list(runner.predict(a_request(tmp_path, WORDS, minimum_confidence=0.8)))
    assert dropped.regions == ()
    assert len(kept.regions) == 1


def test_a_point_prompt_comes_back_as_a_mask_of_zeros_and_ones(tmp_path: Path) -> None:
    with serving_endpoint() as endpoint:
        runner = RemoteSegmenter(hosted(endpoint.url))
        request = a_request(tmp_path, POINTS)
        (answer,) = list(runner.segment(request))
    (segment,) = answer.segments
    rows = segment.mask
    assert len(rows) == 16 and all(len(row) == 20 for row in rows)
    assert segment.score == 0.9
    # The fixture lights (2,2)-(10,10): a lit pixel is exactly 1, a dark one 0.
    assert rows[3][3] == 1 and rows[0][0] == 0
    assert rows[3].index(True) == 2, "the pipeline scans with index(True), so lit must be 1"


def test_a_below_threshold_segment_is_dropped_and_an_at_or_above_one_kept(tmp_path: Path) -> None:
    """The fixture answers one segment at score 0.9: a threshold above it drops
    it, and a threshold at or below it keeps it."""
    with serving_endpoint() as endpoint:
        runner = RemoteSegmenter(hosted(endpoint.url))
        (dropped,) = list(runner.segment(a_request(tmp_path, POINTS, minimum_confidence=0.95)))
        (kept,) = list(runner.segment(a_request(tmp_path, POINTS, minimum_confidence=0.9)))
    assert dropped.segments == ()
    assert len(kept.segments) == 1


def test_answers_are_yielded_in_target_order_whatever_order_they_arrived(tmp_path: Path) -> None:
    with serving_endpoint(capability="text_detect") as endpoint:
        runner = RemoteDetector(hosted(endpoint.url))
        request = a_request(tmp_path, WORDS, targets=3)
        ids = [str(target.asset_id) for target in request.targets]
        endpoint.predict_body = {
            "answers": [
                {"asset_id": asset_id, "model_ref": "r", "regions": []}
                for asset_id in reversed(ids)
            ]
        }
        answers = list(runner.predict(request))
    assert [str(answer.asset_id) for answer in answers] == ids


OUTSIDE_THE_CONTRACT: list[tuple[dict[str, object], str]] = [
    ({"answers": []}, "0 of 2"),
    (
        {
            "answers": [
                {
                    "asset_id": "00000000-0000-0000-0000-000000000000",
                    "model_ref": "r",
                    "regions": [],
                }
            ]
            * 2
        },
        "targets it was not asked about",
    ),
    ({"nope": []}, "answers"),
    ({"answers": [{"asset_id": "x"}]}, "cannot read"),
]


def test_an_answer_outside_the_contract_is_one_sentence_naming_the_endpoint(
    tmp_path: Path,
) -> None:
    with serving_endpoint(capability="text_detect") as endpoint:
        runner = RemoteDetector(hosted(endpoint.url))
        for body, said in OUTSIDE_THE_CONTRACT:
            endpoint.predict_body = body
            with pytest.raises(InferenceEndpointUnavailable) as refused:
                list(runner.predict(a_request(tmp_path, WORDS, targets=2)))
            assert urlsplit(endpoint.url).netloc in str(refused.value)
            assert said in str(refused.value)


def test_a_mask_for_a_turned_picture_is_the_size_it_is_displayed_at(tmp_path: Path) -> None:
    """Stored 20 x 16 with orientation 6, so the asset is 16 x 20."""
    with serving_endpoint() as endpoint:
        runner = RemoteSegmenter(hosted(endpoint.url))
        request = a_request(tmp_path, POINTS, orientation=6)

        def answered(mask: str) -> dict[str, object]:
            asset_id = str(request.targets[0].asset_id)
            segments = [{"score": 0.5, "mask": mask}]
            return {"answers": [{"asset_id": asset_id, "model_ref": "r", "segments": segments}]}

        endpoint.predict_body = answered(mask_png(16, 20, lit=(0, 0, 2, 2)))
        (answer,) = list(runner.segment(request))
        endpoint.predict_body = answered(mask_png(20, 16, lit=(0, 0, 2, 2)))
        with pytest.raises(InferenceEndpointUnavailable, match="16 by 20"):
            list(runner.segment(request))
    rows = answer.segments[0].mask
    assert (len(rows[0]), len(rows)) == (16, 20)


def test_a_mask_of_the_wrong_size_or_not_base64_is_refused(tmp_path: Path) -> None:
    with serving_endpoint() as endpoint:
        runner = RemoteSegmenter(hosted(endpoint.url))
        request = a_request(tmp_path, POINTS)
        for mask, said in (
            (mask_png(5, 5, lit=(0, 0, 2, 2)), "20 by 16"),
            ("not base64", "cannot decode"),
        ):
            endpoint.predict_body = {
                "answers": [
                    {
                        "asset_id": str(request.targets[0].asset_id),
                        "model_ref": "r",
                        "segments": [{"score": 0.5, "mask": mask}],
                    }
                ]
            }
            with pytest.raises(InferenceEndpointUnavailable, match=said):
                list(runner.segment(request))


def test_the_wrong_prompt_kind_is_refused_here_and_never_sent(tmp_path: Path) -> None:
    with serving_endpoint() as endpoint:
        segmenter = RemoteSegmenter(hosted(endpoint.url))
        detector = RemoteDetector(hosted(endpoint.url))
        with pytest.raises(UnsupportedPrompt, match="point prompts"):
            list(segmenter.segment(a_request(tmp_path, WORDS)))
        with pytest.raises(UnsupportedPrompt, match="text prompts"):
            list(detector.predict(a_request(tmp_path, POINTS)))
        assert endpoint.requests == []


def test_a_runner_says_what_is_configured_until_an_answer_says_what_ran() -> None:
    runner = RemoteSegmenter(hosted("http://127.0.0.1:9/predict"))
    assert runner.model_ref == "acme/model@v1"


# --- the credential: read from the environment, sent as a bearer token -----------


def test_the_credential_travels_as_a_bearer_token_on_both_verbs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ACME_TOKEN", "s3cret")
    with serving_endpoint() as endpoint:
        connection = hosted(endpoint.url, credential_env="ACME_TOKEN")
        describe(connection)
        list(RemoteSegmenter(connection).segment(a_request(tmp_path, POINTS)))
        assert endpoint.authorizations == ["Bearer s3cret", "Bearer s3cret"]


def test_a_connection_naming_no_variable_sends_no_authorization() -> None:
    with serving_endpoint() as endpoint:
        describe(hosted(endpoint.url))
        assert endpoint.authorizations == [None]


@pytest.mark.parametrize("value", [None, ""], ids=["unset", "empty"])
def test_a_variable_nobody_set_is_refused_before_any_request_is_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    """The remedy is in the environment, not at the endpoint, and the message
    says which variable — a request sent without the credential would be
    refused by the other end with a status that names nothing."""
    if value is None:
        monkeypatch.delenv("ACME_TOKEN", raising=False)
    else:
        monkeypatch.setenv("ACME_TOKEN", value)
    with serving_endpoint() as endpoint:
        connection = hosted(endpoint.url, credential_env="ACME_TOKEN")
        with pytest.raises(InferenceEndpointUnavailable, match="ACME_TOKEN"):
            describe(connection)
        with pytest.raises(InferenceEndpointUnavailable, match="ACME_TOKEN"):
            list(RemoteDetector(connection).predict(a_request(tmp_path, WORDS)))
        assert endpoint.authorizations == []


# --- test_endpoint: asking and recording -----------------------------------------


def test_asking_records_the_capability_and_the_driver(workspace: WorkspaceService) -> None:
    connections = InferenceConnectionService(workspace)
    with serving_endpoint(capability="point_suggest") as endpoint:
        made = connections.create(
            "hosted",
            connection_type=ConnectionType.HTTP,
            model_id="acme/model",
            model_revision="v1",
            endpoint_url=endpoint.url,
        )
        answered = ask_endpoint(workspace, made.id)
    assert (answered.model_family, answered.provider_id) == ("point_suggest", HTTP_PROVIDER_ID)


def test_asking_keeps_a_driver_the_row_already_named(workspace: WorkspaceService) -> None:
    connections = InferenceConnectionService(workspace)
    with serving_endpoint(capability="text_detect") as endpoint:
        made = connections.create(
            "hosted",
            connection_type=ConnectionType.HTTP,
            model_id="acme/model",
            model_revision="v1",
            endpoint_url=endpoint.url,
            provider_id="acme-hosted",
        )
        answered = ask_endpoint(workspace, made.id)
    assert (answered.model_family, answered.provider_id) == ("text_detect", "acme-hosted")


def test_a_capability_this_build_does_not_know_is_refused_and_nothing_is_recorded(
    workspace: WorkspaceService,
) -> None:
    connections = InferenceConnectionService(workspace)
    with serving_endpoint(capability="telepathy") as endpoint:
        made = connections.create(
            "hosted",
            connection_type=ConnectionType.HTTP,
            model_id="acme/model",
            model_revision="v1",
            endpoint_url=endpoint.url,
        )
        with pytest.raises(InferenceEndpointUnavailable, match="telepathy"):
            ask_endpoint(workspace, made.id)
    again = connections.get(made.id)
    assert (again.model_family, again.provider_id) == (None, None)


def test_a_local_connection_has_no_endpoint_to_ask(workspace: WorkspaceService) -> None:
    connections = InferenceConnectionService(workspace)
    made = connections.create(
        "local",
        connection_type=ConnectionType.LOCAL,
        model_id="acme/model",
        model_revision="v1",
        device="cpu",
        precision="fp32",
    )
    with pytest.raises(InferenceConnectionNotTestable):
        ask_endpoint(workspace, made.id)


# --- the host policy at call time (#1331) -----------------------------------------


@pytest.fixture()
def no_operator_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ALLOWED_HOSTS_ENV_VAR, raising=False)
    monkeypatch.delenv(CREDENTIAL_ENVS_ENV_VAR, raising=False)


def resolving(monkeypatch: pytest.MonkeyPatch, names: dict[str, str]) -> list[str]:
    """``getaddrinfo`` answering ``names`` from a table and the rest as usual."""
    real = socket.getaddrinfo
    asked: list[str] = []

    def fake(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        asked.append(host)
        return real(names.get(host, host), port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    return asked


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data",
        "http://[fe80::1]/predict",
        "http://[::ffff:169.254.169.254]/predict",
        "http://0.0.0.0:9/predict",
    ],
)
@pytest.mark.usefixtures("no_operator_policy")
def test_a_stored_row_that_predates_the_policy_is_refused_and_never_contacted(
    url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[object] = []
    monkeypatch.setattr(http_provider._OPENER, "open", lambda *a, **k: opened.append(a))
    with pytest.raises(InferenceEndpointUnavailable, match="hosted"):
        describe(hosted(url))
    assert opened == []


@pytest.mark.usefixtures("no_operator_policy")
def test_a_name_resolving_to_link_local_is_refused_at_call_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = resolving(monkeypatch, {"metadata.test": "169.254.169.254"})
    opened: list[object] = []
    monkeypatch.setattr(http_provider._OPENER, "open", lambda *a, **k: opened.append(a))
    with pytest.raises(InferenceEndpointUnavailable, match="resolves to .*link-local"):
        describe(hosted("https://metadata.test/predict"))
    assert asked == ["metadata.test"]
    assert opened == []


@pytest.mark.usefixtures("no_operator_policy")
def test_a_name_that_does_not_resolve_fails_as_unreachable_not_as_policy() -> None:
    with pytest.raises(InferenceEndpointUnavailable, match="could not be reached"):
        describe(hosted("https://example.invalid/predict"))


@pytest.mark.usefixtures("no_operator_policy")
def test_a_credential_over_plain_http_to_another_host_is_refused_unless_allowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolving(monkeypatch, {"endpoint.test": "127.0.0.1"})
    monkeypatch.setenv("ACME_TOKEN", "s3cret")
    with serving_endpoint() as endpoint:
        url = endpoint.url.replace("127.0.0.1", "endpoint.test")
        connection = hosted(url, credential_env="ACME_TOKEN")
        with pytest.raises(InferenceEndpointUnavailable, match="https") as refused:
            describe(connection)
        assert "s3cret" not in str(refused.value)
        assert endpoint.authorizations == []

        monkeypatch.setenv(ALLOWED_HOSTS_ENV_VAR, "endpoint.test")
        describe(connection)
        assert endpoint.authorizations == ["Bearer s3cret"]


@pytest.mark.usefixtures("no_operator_policy")
def test_an_allowed_host_is_not_resolved_or_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = resolving(monkeypatch, {})
    monkeypatch.setenv(ALLOWED_HOSTS_ENV_VAR, "169.254.169.254,metadata.test")
    assert http_provider._url_of(hosted("http://169.254.169.254/x")) == "http://169.254.169.254/x"
    assert http_provider._url_of(hosted("http://metadata.test/x")) == "http://metadata.test/x"
    assert asked == []


@pytest.mark.usefixtures("no_operator_policy")
def test_a_malformed_allow_list_refuses_the_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ALLOWED_HOSTS_ENV_VAR, "*.example.com")
    with serving_endpoint() as endpoint:
        with pytest.raises(InferenceEndpointUnavailable, match=ALLOWED_HOSTS_ENV_VAR):
            describe(hosted(endpoint.url))
        assert endpoint.authorizations == []


@pytest.fixture()
def no_metadata_connections(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Connections to anything but loopback are recorded and refused, so a
    regression cannot reach a real metadata service."""
    real = socket.create_connection
    attempted: list[object] = []

    def guarded(address: Any, *args: Any, **kwargs: Any) -> Any:
        if address[0] not in ("127.0.0.1", "localhost", "::1"):
            attempted.append(address)
            raise OSError("test stub: only loopback is reachable")
        return real(address, *args, **kwargs)

    monkeypatch.setattr(socket, "create_connection", guarded)
    return attempted


REFUSED_REDIRECTS = [
    "http://169.254.169.254/latest/meta-data",
    "http://%31%36%39.254.169.254/latest/meta-data",
    "http://metadat%61.google.internal/",
    "http://100.100.100.200/latest/meta-data",
]


@pytest.mark.usefixtures("no_operator_policy")
def test_a_redirect_to_a_refused_host_is_not_followed(
    no_metadata_connections: list[object],
) -> None:
    with serving_endpoint() as endpoint:
        endpoint.describe_status = 302
        for location in REFUSED_REDIRECTS:
            endpoint.describe_location = location
            with pytest.raises(InferenceEndpointUnavailable, match="answered 302"):
                describe(hosted(endpoint.url))
            assert no_metadata_connections == [], location


@pytest.mark.parametrize(
    "url",
    [
        "http://%31%36%39.254.169.254/latest/meta-data",
        "http://metadat%61.google.internal/",
        "http://[64:ff9b::a9fe:a9fe]/",
        "http://[2002:a9fe:a9fe::]/",
        "http://[fd00:ec2::254]/",
        "http://100.100.100.200/",
    ],
)
@pytest.mark.usefixtures("no_operator_policy")
def test_a_stored_row_the_widened_policy_refuses_is_never_contacted(
    url: str, no_metadata_connections: list[object]
) -> None:
    with pytest.raises(InferenceEndpointUnavailable, match="hosted"):
        describe(hosted(url))
    assert no_metadata_connections == []


@pytest.mark.usefixtures("no_operator_policy")
def test_a_percent_encoded_loopback_port_trick_is_refused_at_call_time() -> None:
    with serving_endpoint() as endpoint:
        port = urlsplit(endpoint.url).port
        with pytest.raises(InferenceEndpointUnavailable, match="percent-encoded"):
            describe(hosted(f"http://%30.0.0.0:{port}/predict"))
        assert endpoint.authorizations == []


def test_a_proxy_in_the_environment_is_not_used() -> None:
    """In a fresh process, because urllib reads the proxy variables when the
    opener is built at import."""
    with serving_endpoint() as proxy, serving_endpoint() as endpoint:
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.lower().endswith("_proxy") and not key.startswith("VISIONSET_INFERENCE_")
        }
        proxy_url = proxy.url.removesuffix("/predict")
        env |= {"http_proxy": proxy_url, "HTTPS_PROXY": proxy_url, "ACME_TOKEN": "s3cret"}
        script = (
            "import sys\n"
            "from visionset.inference.http_provider import describe\n"
            "from visionset.kernel.domain import ConnectionType, InferenceConnection\n"
            "describe(InferenceConnection(name='h', connection_type=ConnectionType.HTTP,"
            " model_id='a/b', model_revision='v1', endpoint_url=sys.argv[1],"
            " credential_env='ACME_TOKEN'))\n"
        )
        url = endpoint.url.replace("127.0.0.1", "localhost")
        done = subprocess.run(
            [sys.executable, "-c", script, url],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        assert proxy.authorizations == []
        assert endpoint.authorizations == ["Bearer s3cret"]


@pytest.mark.usefixtures("no_operator_policy")
def test_a_process_variable_is_refused_before_it_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with serving_endpoint() as endpoint:
        connection = hosted(endpoint.url, credential_env="HOME")
        with pytest.raises(InferenceEndpointUnavailable, match="is reserved") as refused:
            describe(connection)
        assert str(Path.home()) not in str(refused.value)
        with pytest.raises(InferenceEndpointUnavailable, match="is reserved"):
            list(RemoteDetector(connection).predict(a_request(tmp_path, WORDS)))
        assert endpoint.authorizations == []


@pytest.mark.usefixtures("no_operator_policy")
def test_the_operator_list_of_credential_variables_holds_at_call_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ACME_TOKEN", "s3cret")
    monkeypatch.setenv("STRAY_TOKEN", "s3cret")
    monkeypatch.setenv(CREDENTIAL_ENVS_ENV_VAR, "ACME_TOKEN")
    with serving_endpoint() as endpoint:
        with pytest.raises(InferenceEndpointUnavailable, match=CREDENTIAL_ENVS_ENV_VAR):
            describe(hosted(endpoint.url, credential_env="STRAY_TOKEN"))
        describe(hosted(endpoint.url, credential_env="ACME_TOKEN"))
        assert endpoint.authorizations == ["Bearer s3cret"]
        monkeypatch.setenv(CREDENTIAL_ENVS_ENV_VAR, "ACME_TOKEN,not valid")
        with pytest.raises(InferenceEndpointUnavailable, match=CREDENTIAL_ENVS_ENV_VAR):
            describe(hosted(endpoint.url, credential_env="ACME_TOKEN"))


# --- test_endpoint: negotiating offers -------------------------------------------

TWO_OFFERS: list[dict[str, Any]] = [
    {"task": "segment", "prompt": "text_detect", "produces": ["mask"]},
    {"task": "detect", "prompt": "text_detect", "produces": ["bbox"]},
]


def asked(workspace: WorkspaceService, body: dict[str, Any]) -> InferenceConnection:
    connections = InferenceConnectionService(workspace)
    with serving_endpoint() as endpoint:
        endpoint.describe_body = {"model_ref": "acme/two@1", **body}
        made = connections.create(
            "hosted",
            connection_type=ConnectionType.HTTP,
            model_id="acme/model",
            model_revision="v1",
            endpoint_url=endpoint.url,
        )
        return ask_endpoint(workspace, made.id)


def test_an_endpoint_declaring_several_offers_under_one_prompt_records_them(
    workspace: WorkspaceService, tmp_path: Path
) -> None:
    answered = asked(workspace, {"offers": TWO_OFFERS})

    assert answered.model_family == "detect/text_detect:bbox;segment/text_detect:mask"
    assert offers_of(answered.model_family) == (
        ServedCapability(task=Task.DETECT, prompt=TEXT, produces=frozenset({GeometryType.BBOX})),
        ServedCapability(task=Task.SEGMENT, prompt=TEXT, produces=frozenset({GeometryType.MASK})),
    )
    runner = ProviderPool().get(answered, workspace_root=tmp_path)
    assert isinstance(runner, ModelProvider) and not isinstance(runner, PointSegmenter)


def test_offers_equal_to_a_single_capability_record_its_name(
    workspace: WorkspaceService,
) -> None:
    answered = asked(
        workspace,
        {
            "capability": "text_detect",
            "offers": [
                {"task": "detect", "prompt": "text_detect", "produces": ["bbox"]},
                {"task": "segment", "prompt": "text_detect", "produces": ["polygon"]},
            ],
        },
    )

    assert answered.model_family == "text_detect"


UNSERVABLE_OFFERS: list[tuple[dict[str, Any], str]] = [
    (
        {"offers": [{"task": "tracking", "prompt": "point_suggest", "produces": ["bbox"]}]},
        "task",
    ),
    ({"offers": [{"task": "detect", "prompt": "box_prompt", "produces": ["bbox"]}]}, "prompt"),
    ({"offers": [{"task": "detect", "prompt": "text_detect", "produces": ["mask"]}]}, "detect"),
    ({"offers": [{"task": "depth", "prompt": "text_detect", "produces": ["mask"]}]}, "depth"),
    ({"offers": [{**TWO_OFFERS[1], "modality": "sequence"}]}, "modality"),
    ({"offers": [TWO_OFFERS[1], {**TWO_OFFERS[1], "produces": ["bbox"]}]}, "once"),
    ({"offers": []}, "offers"),
    ({"capability": "point_suggest", "offers": [TWO_OFFERS[1]]}, "agree"),
    (
        {
            "offers": [
                {"task": "detect", "prompt": "text_detect", "produces": ["bbox"]},
                {"task": "segment", "prompt": "point_suggest", "produces": ["polygon"]},
            ]
        },
        "several prompts",
    ),
    (
        {"offers": [{"task": "segment", "prompt": "point_suggest", "produces": ["mask"]}]},
        "cannot be turned into",
    ),
    (
        {"offers": [{"task": "pose", "prompt": "text_detect", "produces": ["keypoints"]}]},
        "cannot be turned into",
    ),
    (
        {"offers": [{"task": "semantic", "prompt": "text_detect", "produces": ["mask"]}]},
        "cannot be turned into",
    ),
    (
        {"offers": [{"task": "depth", "prompt": "unprompted", "produces": []}]},
        "cannot be turned into",
    ),
]


def test_an_offer_this_build_cannot_serve_is_refused_and_nothing_is_recorded(
    workspace: WorkspaceService,
) -> None:
    connections = InferenceConnectionService(workspace)
    with serving_endpoint() as endpoint:
        made = connections.create(
            "hosted",
            connection_type=ConnectionType.HTTP,
            model_id="acme/model",
            model_revision="v1",
            endpoint_url=endpoint.url,
        )
        for body, said in UNSERVABLE_OFFERS:
            endpoint.describe_body = {"model_ref": "acme/two@1", **body}
            with pytest.raises(InferenceEndpointUnavailable, match=said):
                ask_endpoint(workspace, made.id)
            row = connections.get(made.id)
            assert (row.model_family, row.provider_id) == (None, None), body


NOT_CANONICAL = [
    "segment/point_suggest:mask;detect/text_detect:bbox",
    "detect/text_detect:bbox,mask",
    "detect/telepathy:bbox",
    "detect/text_detect",
    "detect/text_detect:bbox;segment/point_suggest:polygon",
    "segment/point_suggest:mask",
    "",
]


def test_a_recorded_family_outside_the_canonical_spelling_is_not_served() -> None:
    for family in NOT_CANONICAL:
        assert family not in http_provider.HTTP_FAMILIES, family
        assert offers_of(family) == (), family


def test_a_detector_answering_in_a_shape_it_did_not_declare_is_refused(tmp_path: Path) -> None:
    with serving_endpoint(capability="text_detect") as endpoint:
        runner = RemoteDetector(hosted(endpoint.url), answers_in=frozenset({GeometryType.POLYGON}))
        with pytest.raises(InferenceEndpointUnavailable, match="did not declare"):
            list(runner.predict(a_request(tmp_path, WORDS)))


def test_offers_under_one_prompt_are_served_exactly_as_the_runner_can_deliver() -> None:
    assert {
        POINT: {Task.DETECT: {GeometryType.BBOX}, Task.SEGMENT: {GeometryType.POLYGON}},
        TEXT: {
            Task.DETECT: {GeometryType.BBOX},
            Task.SEGMENT: {GeometryType.POLYGON, GeometryType.MASK},
            Task.OBB: {GeometryType.OBB},
        },
    } == http_provider.DELIVERABLE


def obb_answer(request: PredictionRequest) -> dict[str, Any]:
    return {
        "answers": [
            {
                "asset_id": str(target.asset_id),
                "model_ref": "m",
                "regions": [
                    {
                        "label": "cat",
                        "confidence": 0.9,
                        "geometry": {
                            "type": "obb",
                            "cx": 5,
                            "cy": 5,
                            "width": 2,
                            "height": 2,
                            "angle": 0,
                        },
                    }
                ],
            }
            for target in request.targets
        ]
    }


def test_a_single_capability_endpoint_answering_an_undeclared_shape_still_answers(
    tmp_path: Path,
) -> None:
    """The region reaches the run, which drops and counts it; the call never fails."""
    with serving_endpoint(capability="text_detect") as endpoint:
        runner = HttpProvider().build(
            hosted(endpoint.url), family="text_detect", workspace_root=tmp_path
        )
        request = a_request(tmp_path, WORDS)
        endpoint.predict_body = obb_answer(request)
        assert isinstance(runner, ModelProvider)
        (answer,) = list(runner.predict(request))

    assert [region.geometry.type for region in answer.regions] == [GeometryType.OBB]


@pytest.mark.parametrize(
    ("declared", "refused"),
    [("detect/text_detect:bbox", True), ("obb/text_detect:obb", False)],
)
def test_an_endpoint_that_declared_offers_is_held_to_them(
    tmp_path: Path, declared: str, refused: bool
) -> None:
    with serving_endpoint(capability="text_detect") as endpoint:
        runner = HttpProvider().build(
            hosted(endpoint.url), family=declared, workspace_root=tmp_path
        )
        request = a_request(tmp_path, WORDS)
        endpoint.predict_body = obb_answer(request)
        assert isinstance(runner, ModelProvider)
        if refused:
            with pytest.raises(InferenceEndpointUnavailable, match="did not declare"):
                list(runner.predict(request))
        else:
            (answer,) = list(runner.predict(request))
            assert answer.regions[0].geometry.type is GeometryType.OBB
