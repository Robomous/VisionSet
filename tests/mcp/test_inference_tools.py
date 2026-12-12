"""Model-connection tools: an agent makes a workspace auto-label-ready.

The SDK-first claim of the Inference section (#421), at its third surface. Every
rung is reached by calling tools over the real protocol, never by reaching past
them into the SDK — the SDK appears only to read state back.

The network is stubbed where the CLI's own suite stubs it, at the same seams:
``weights_module.download`` under a real ``fetch_weights``, and the importing
module's bound ``check_integrity`` name — so the resolution, the gates and the
projections are the shipped code and only the gigabytes are not.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from tests.fixtures.endpoint import serving_endpoint
from tests.fixtures.local_inference import without_the_extra
from tests.mcp._flow import (
    call,
    call_destructive,
    call_with_progress,
    error,
    payload,
    workspace,
)

from visionset.inference import weights as weights_module
from visionset.inference.integrity import IntegrityReport
from visionset.kernel.domain import DownloadSize, WeightsAvailability, WeightsCache
from visionset.kernel.errors import WeightsDamaged
from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    InferenceConnectionService,
    WorkspaceService,
)
from visionset.mcp import _progress
from visionset.mcp import inference as mcp_inference

LOCAL: dict[str, Any] = {
    "name": "local-gd",
    "connection_type": "local",
    "model_id": "some/model",
    "model_revision": "abc123",
    "device": "cpu",
    "precision": "fp32",
}

HTTP: dict[str, Any] = {
    "name": "remote",
    "connection_type": "http",
    "model_id": "some/model",
    "model_revision": "abc123",
    "endpoint_url": "https://example.invalid/predict",
}


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.setenv(WORKSPACE_ENV_VAR, "")


@pytest.fixture()
def root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    return workspace(monkeypatch, tmp_path)


@pytest.fixture()
def fetched(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    """Record what would have been downloaded, and download nothing.

    The CLI suite's fixture, verbatim in spirit: patched at
    ``visionset.inference.weights.download``, the module global ``fetch_weights``
    calls, so the gate above it and the write below it are the shipped code.
    """
    seen: list[str] = []

    def _download(connection: Any, *, on_bytes: Any = None) -> Path:
        seen.append(f"{connection.model_id}@{connection.model_revision}")
        return tmp_path / "snapshot"

    monkeypatch.setattr(weights_module, "download", _download)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    monkeypatch.setattr(
        weights_module,
        "download_size",
        lambda model_id, model_revision: DownloadSize(
            model_id=model_id,
            model_revision=model_revision,
            total_bytes=4_000_000_000,
            file_count=2,
        ),
    )
    return seen


# --- providers ----------------------------------------------------------------


def test_list_providers_publishes_the_curated_catalog(root: Path) -> None:
    listing = payload(call("list_providers"))
    assert listing["runtime"]["tier"] in {"modern", "legacy", "unsupported", "absent"}
    items = listing["items"]
    by_id = {row["provider_id"]: row for row in items}
    assert items == sorted(items, key=lambda row: row["provider_id"])
    curated = [entry for row in items for entry in row["curated"]]
    assert "sam" in by_id
    assert "grounding-dino" in {entry["family"] for entry in curated}
    assert any(entry["provider_id"] == "sam" for entry in curated)
    for entry in curated:
        assert set(entry) == {
            "provider_id",
            "model_id",
            "model_revision",
            "family",
            "capability",
            "hint",
            "access_note",
            "access_url",
            "runtime",
            "admission",
            "weights_cache",
            "bytes_needed",
        }
        assert set(entry["admission"]) == {"state", "reason"}
        assert set(entry["runtime"]) == {"supported", "code", "reason"}
        assert entry["capability"] == by_id[entry["provider_id"]]["families"][entry["family"]]


@without_the_extra
def test_list_providers_needs_no_local_inference_extra(root: Path) -> None:
    items = payload(call("list_providers"))["items"]
    assert any(row["curated"] for row in items)


# --- create -------------------------------------------------------------------


def test_create_records_the_driver_an_agent_names(root: Path) -> None:
    """An agent reads `list_providers` and hands back a `provider_id` from it, so
    the tool surface configures a connection as completely as the form does."""
    document = payload(call("create_inference_connection", **LOCAL, provider_id="sam"))
    assert document["provider_id"] == "sam"


def test_create_and_update_name_the_credential_variable(root: Path) -> None:
    made = payload(call("create_inference_connection", **HTTP, credential_env="ACME_TOKEN"))
    assert made["credential_env"] == "ACME_TOKEN"
    edited = payload(call("update_inference_connection", connection=made["id"], credential_env=""))
    assert edited["credential_env"] is None


def test_create_records_a_stated_origin_and_defaults_by_kind(root: Path) -> None:
    """The REST create's `origin`, reached by an agent; omitted, the kind implies it."""
    stated = payload(
        call("create_inference_connection", **{**LOCAL, "name": "registry"}, origin="robomous")
    )
    assert stated["origin"] == "robomous"
    payload(call("create_inference_connection", **LOCAL))
    payload(call("create_inference_connection", **HTTP))
    listed = {
        one["name"]: one["origin"] for one in payload(call("list_inference_connections"))["items"]
    }
    assert listed == {"registry": "robomous", "local-gd": "huggingface", "remote": "custom"}


def test_an_origin_outside_the_vocabulary_is_refused(root: Path) -> None:
    result = call("create_inference_connection", **LOCAL, origin="somewhere")
    assert result.is_error
    assert payload(call("list_inference_connections"))["total"] == 0


def test_create_answers_the_connection_document(root: Path) -> None:
    document = payload(call("create_inference_connection", **LOCAL))
    assert document["name"] == "local-gd"
    assert document["connection_type"] == "local"
    assert document["setup_state"] == "not_set_up"
    assert "download_weights" in document["allowed_actions"]


def test_an_http_connection_is_born_ready(root: Path) -> None:
    # No weights of its own, so there is nothing to set up — and no
    # `download_weights` in its actions, because the offer would be one the
    # kernel refuses.
    document = payload(call("create_inference_connection", **HTTP))
    assert document["setup_state"] == "ready"
    assert "download_weights" not in document["allowed_actions"]


def test_a_taken_name_is_a_refusal_not_a_protocol_error(root: Path) -> None:
    payload(call("create_inference_connection", **LOCAL))
    refusal = error(call("create_inference_connection", **LOCAL))
    assert "local-gd" in refusal["message"]


def test_parameters_that_do_not_match_the_kind_are_refused(root: Path) -> None:
    refusal = error(call("create_inference_connection", **{**LOCAL, "endpoint_url": "https://x"}))
    assert refusal["message"]


# --- list, which is also get --------------------------------------------------


def test_an_empty_workspace_lists_an_empty_page(root: Path) -> None:
    assert payload(call("list_inference_connections")) == {"items": [], "total": 0}


def test_the_listing_carries_the_whole_document(root: Path) -> None:
    """`get` folded into `list`: the page row is the same projection `create` answers."""
    created = payload(call("create_inference_connection", **LOCAL))
    page = payload(call("list_inference_connections"))
    assert page["total"] == 1
    (row,) = page["items"]
    assert row == created


def test_get_answers_the_listing_row_by_name_or_id(root: Path) -> None:
    created = payload(call("create_inference_connection", **LOCAL))
    assert payload(call("get_inference_connection", connection="LOCAL-GD")) == created
    assert payload(call("get_inference_connection", connection=created["id"])) == created
    (row,) = payload(call("list_inference_connections"))["items"]
    assert row == created
    for key in ("origin", "model_revision", "setup_state", "allowed_actions", "capabilities"):
        assert key in created


def test_get_refuses_an_unknown_connection(root: Path) -> None:
    assert error(call("get_inference_connection", connection="ghost"))["code"] == (
        "INFERENCE_CONNECTION_NOT_FOUND"
    )
    assert error(call("get_inference_connection", connection=str(uuid4())))["code"] == (
        "INFERENCE_CONNECTION_NOT_FOUND"
    )


# --- update -------------------------------------------------------------------


def test_update_renames_and_answers_the_edited_document(root: Path) -> None:
    payload(call("create_inference_connection", **LOCAL))
    edited = payload(call("update_inference_connection", connection="local-gd", name="gd"))
    assert edited["name"] == "gd"
    assert [row["name"] for row in payload(call("list_inference_connections"))["items"]] == ["gd"]


def test_update_resolves_by_id_as_well_as_by_name(root: Path) -> None:
    created = payload(call("create_inference_connection", **LOCAL))
    edited = payload(call("update_inference_connection", connection=created["id"], name="gd"))
    assert edited["id"] == created["id"]


def test_update_names_the_driver_and_persists_it(root: Path) -> None:
    created = payload(call("create_inference_connection", **LOCAL))
    edited = payload(
        call("update_inference_connection", connection=created["id"], provider_id="sam")
    )
    assert edited["provider_id"] == "sam"
    listed = payload(call("list_inference_connections"))["items"]
    assert [row["provider_id"] for row in listed] == ["sam"]


def test_update_moving_the_model_forgets_the_driver_unless_one_is_named(root: Path) -> None:
    created = payload(call("create_inference_connection", **LOCAL, provider_id="sam"))
    moved = payload(
        call("update_inference_connection", connection=created["id"], model_id="acme/other")
    )
    assert moved["provider_id"] is None
    renamed = payload(
        call(
            "update_inference_connection",
            connection=created["id"],
            model_id="acme/third",
            provider_id="sam",
        )
    )
    assert renamed["provider_id"] == "sam"


def test_updating_an_unknown_connection_is_a_refusal(root: Path) -> None:
    refusal = error(call("update_inference_connection", connection="nothing-here", name="x"))
    assert "nothing-here" in refusal["message"]


# --- download -----------------------------------------------------------------


def test_download_fetches_and_answers_the_ready_connection(root: Path, fetched: list[str]) -> None:
    payload(call("create_inference_connection", **LOCAL))
    document = payload(call("download_connection_weights", connection="local-gd"))
    assert document["setup_state"] == "ready"
    assert fetched == ["some/model@abc123"]


def test_a_download_repairs_only_when_asked(
    root: Path, fetched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[bool] = []
    real = mcp_inference.fetch_weights

    def _fetch(*args: Any, repair: bool = False, **kwargs: Any) -> Any:
        asked.append(repair)
        return real(*args, **kwargs)

    monkeypatch.setattr(mcp_inference, "fetch_weights", _fetch)
    payload(call("create_inference_connection", **LOCAL))
    payload(call("download_connection_weights", connection="local-gd"))
    payload(call("download_connection_weights", connection="local-gd", repair=True))
    assert asked == [False, True]


def test_a_download_reports_its_bytes_against_the_published_total(
    root: Path, fetched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    payload(call("create_inference_connection", **LOCAL))
    monkeypatch.setattr(_progress, "INTERVAL", 0.0)

    result, heard = call_with_progress("download_connection_weights", connection="local-gd")

    assert payload(result)["setup_state"] == "ready"
    assert heard == [
        (0, 4_000_000_000, "downloaded 0 of 4,000 MB"),
        (4_000_000_000, 4_000_000_000, "downloaded 4,000 of 4,000 MB"),
    ]


def test_bytes_sampled_on_a_thread_of_the_download_s_own_reach_the_client(
    root: Path, fetched: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The real sampler is a plain thread, not one anyio handed the tool."""

    def _download(connection: Any, *, on_bytes: Any = None) -> Path:
        def sample() -> None:
            for done in (1_000_000_000, 2_000_000_000, 3_000_000_000):
                on_bytes(done)

        sampler = threading.Thread(target=sample)
        sampler.start()
        sampler.join()
        return tmp_path / "snapshot"

    monkeypatch.setattr(weights_module, "download", _download)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    payload(call("create_inference_connection", **LOCAL))
    monkeypatch.setattr(_progress, "INTERVAL", 0.0)

    result, heard = call_with_progress("download_connection_weights", connection="local-gd")

    assert payload(result)["setup_state"] == "ready"
    assert [progress for progress, _, _ in heard] == [
        0,
        1_000_000_000,
        2_000_000_000,
        3_000_000_000,
        4_000_000_000,
    ]
    assert heard[-1][1] == 4_000_000_000


def test_downloading_an_http_connection_is_a_refusal(root: Path, fetched: list[str]) -> None:
    payload(call("create_inference_connection", **HTTP))
    refusal = error(call("download_connection_weights", connection="remote"))
    assert "runs elsewhere" in refusal["message"] or "no weights" in refusal["message"]
    assert fetched == []


def test_downloading_an_unknown_connection_is_a_refusal(root: Path, fetched: list[str]) -> None:
    refusal = error(call("download_connection_weights", connection="nothing-here"))
    assert refusal["message"]
    assert fetched == []


@without_the_extra
def test_a_missing_local_runtime_refuses_with_the_install_command(root: Path) -> None:
    """Unstubbed: the `ImportError` deep inside a package becomes one envelope."""
    payload(call("create_inference_connection", **LOCAL))
    refusal = error(call("download_connection_weights", connection="local-gd"))
    assert "pip install --upgrade visionset" in refusal["message"]


# --- size, the one tool here that reads no workspace --------------------------


class _Sibling:
    def __init__(self, rfilename: str, size: int) -> None:
        self.rfilename = rfilename
        self.size = size


class _Listing:
    """A hub that lists files and fails the test if asked to fetch one."""

    siblings = [_Sibling("config.json", 24), _Sibling("model.safetensors", 1_000)]

    @classmethod
    def model_info(cls, _repo_id: str, **_: object) -> type[_Listing]:
        return cls

    @staticmethod
    def snapshot_download(**_: object) -> str:
        raise AssertionError("reading a size must not download anything")


def test_the_size_tool_reads_a_listing_and_downloads_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No workspace fixture on purpose: the tool must not open one to answer."""
    monkeypatch.setattr(weights_module, "imported", lambda _name: _Listing)
    weights_module.known_sizes().clear()
    document = payload(call("model_download_size", model_id="some/model", model_revision="abc123"))
    assert document == {
        "model_id": "some/model",
        "model_revision": "abc123",
        "total_bytes": 1_024,
        "file_count": 2,
        "cached_bytes": 0,
        "needed_bytes": 1_024,
    }


@without_the_extra
def test_a_size_without_the_runtime_refuses_with_the_install_command() -> None:
    weights_module.known_sizes().clear()
    refusal = error(call("model_download_size", model_id="some/model", model_revision="abc123"))
    assert "pip install --upgrade visionset" in refusal["message"]


# --- check integrity ----------------------------------------------------------


@pytest.fixture()
def checked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Answer the check as intact, patched at the name this surface bound at import."""
    seen: list[str] = []

    def _check(workspace: Any, connection_id: Any, **_: Any) -> IntegrityReport:
        seen.append(str(connection_id))
        return IntegrityReport(files_checked=4, bytes_read=2048)

    monkeypatch.setattr(mcp_inference, "check_integrity", _check)
    return seen


def test_check_integrity_answers_what_the_job_result_carries(
    root: Path, fetched: list[str], checked: list[str]
) -> None:
    """One projection, three surfaces: the keys agree because all call ``result``."""
    made = payload(call("create_inference_connection", **LOCAL))
    payload(call("download_connection_weights", connection="local-gd"))
    assert payload(call("check_connection_integrity", connection="local-gd")) == {
        "connection_id": made["id"],
        "files_checked": 4,
        "bytes_read": 2048,
    }
    assert len(checked) == 1


def test_check_integrity_refuses_a_connection_with_nothing_to_read(root: Path) -> None:
    """Unstubbed: the gate lives inside ``check_integrity`` and reaches no network."""
    payload(call("create_inference_connection", **LOCAL))
    refusal = error(call("check_connection_integrity", connection="local-gd"))
    assert "download them first" in refusal["message"]


def test_check_integrity_reports_damage_in_the_envelope(
    root: Path, fetched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def _damaged(workspace: Any, connection_id: Any, **_: Any) -> IntegrityReport:
        raise WeightsDamaged("1 file does not match (model.safetensors)")

    monkeypatch.setattr(mcp_inference, "check_integrity", _damaged)
    payload(call("create_inference_connection", **LOCAL))
    payload(call("download_connection_weights", connection="local-gd"))
    refusal = error(call("check_connection_integrity", connection="local-gd"))
    assert "model.safetensors" in refusal["message"]


# --- delete, offered only on request ------------------------------------------


def _stored(root: Path) -> list[str]:
    with WorkspaceService.open(root) as service:
        return [one.name for one in InferenceConnectionService(service).list()]


def test_delete_without_confirm_changes_nothing_and_names_the_remedy(root: Path) -> None:
    payload(call("create_inference_connection", **LOCAL))
    refusal = error(call_destructive("delete_inference_connection", connection="local-gd"))
    assert refusal["retry_with"] == "confirm"
    assert "provenance" in refusal["message"]
    assert _stored(root) == ["local-gd"]


def test_delete_with_confirm_removes_the_configuration(root: Path) -> None:
    payload(call("create_inference_connection", **LOCAL))
    answered = payload(
        call_destructive("delete_inference_connection", connection="local-gd", confirm=True)
    )
    assert answered["deleted"]["name"] == "local-gd"
    assert _stored(root) == []


def test_deleting_an_unknown_connection_is_a_refusal_with_or_without_confirm(
    root: Path,
) -> None:
    for confirm in (False, True):
        refusal = error(
            call_destructive("delete_inference_connection", connection="ghost", confirm=confirm)
        )
        assert "ghost" in refusal["message"]


# --- test_inference_connection --------------------------------------------------


def test_test_inference_connection_records_what_the_endpoint_answers(root: Path) -> None:
    with serving_endpoint(capability="point_suggest") as endpoint:
        payload(call("create_inference_connection", **{**HTTP, "endpoint_url": endpoint.url}))
        document = payload(call("test_inference_connection", connection="remote"))
    assert document["capabilities"] == ["point_suggest"]
    assert document["provider_id"] == "http"


def test_test_inference_connection_refuses_a_local_connection(root: Path) -> None:
    payload(call("create_inference_connection", **LOCAL))
    refusal = error(call("test_inference_connection", connection="local-gd"))
    assert "no endpoint" in refusal["message"]


# --- not set up: the refusal names this surface's tools ------------------------


def test_a_connection_not_set_up_is_told_to_call_the_download_tool(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from tests.mcp._flow import open_batch

    _, batch_id, _job = open_batch(monkeypatch, tmp_path, count=1)
    payload(call("create_inference_connection", **LOCAL))

    for refusal in (
        error(call("get_pre_label_plan", batch_id=batch_id, connection="local-gd")),
        error(call("pre_label_batch", batch_id=batch_id, connection="local-gd")),
    ):
        assert refusal["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
        assert "call `download_connection_weights` first" in refusal["message"]
        assert "download_weights" not in refusal["message"]
        assert refusal["hint"] is None


def test_an_http_connection_not_set_up_is_told_to_call_the_test_tool() -> None:
    from types import SimpleNamespace

    from visionset.inference import not_set_up_message
    from visionset.kernel import InferenceConnectionNotSetUp
    from visionset.kernel.domain import ConnectionType
    from visionset.mcp._errors import _envelope

    kernel = not_set_up_message(
        SimpleNamespace(name="remote", connection_type=ConnectionType.HTTP)  # type: ignore[arg-type]
    )
    spoken = _envelope(InferenceConnectionNotSetUp(kernel))["error"]["message"]

    assert "run its test_endpoint action" in kernel
    assert "call `test_inference_connection` first" in spoken
    assert "test_endpoint" not in spoken


# --- the endpoint host policy (#1331) ------------------------------------------


@pytest.fixture()
def no_operator_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VISIONSET_INFERENCE_ALLOWED_HOSTS", raising=False)
    monkeypatch.delenv("VISIONSET_INFERENCE_CREDENTIAL_ENVS", raising=False)


@pytest.mark.parametrize(
    ("fields", "said"),
    [
        ({"endpoint_url": "http://169.254.169.254/latest"}, "link-local"),
        ({"endpoint_url": "http://[fe80::1]/p"}, "link-local"),
        ({"endpoint_url": "http://[::ffff:169.254.169.254]/p"}, "link-local"),
        ({"endpoint_url": "http://0.0.0.0/p"}, "unspecified"),
        ({"credential_env": "SSH_AUTH_SOCK"}, "is reserved"),
        ({"credential_env": "VISIONSET_INFERENCE_ALLOWED_HOSTS"}, "is reserved"),
        ({"endpoint_url": "http://%30.0.0.0:8000/p"}, "percent-encoded"),
        ({"endpoint_url": "http://100.100.100.200/p"}, "metadata"),
    ],
)
@pytest.mark.usefixtures("no_operator_policy")
def test_the_host_policy_refuses_create_and_update(
    root: Path, fields: dict[str, str], said: str
) -> None:
    refusal = error(call("create_inference_connection", **{**HTTP, **fields}))
    assert refusal["code"] == "INFERENCE_CONNECTION_INVALID"
    assert said in refusal["message"]
    payload(call("create_inference_connection", **HTTP))
    refusal = error(call("update_inference_connection", connection="remote", **fields))
    assert said in refusal["message"]


@pytest.mark.usefixtures("no_operator_policy")
def test_a_credential_over_plain_http_to_the_lan_is_refused_unless_allowed(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lan = {**HTTP, "endpoint_url": "http://192.168.1.20/p"}
    refusal = error(call("create_inference_connection", **lan, credential_env="ACME_TOKEN"))
    assert "https" in refusal["message"]
    monkeypatch.setenv("VISIONSET_INFERENCE_ALLOWED_HOSTS", "192.168.1.20")
    made = payload(call("create_inference_connection", **lan, credential_env="ACME_TOKEN"))
    assert made["credential_env"] == "ACME_TOKEN"


@pytest.mark.usefixtures("no_operator_policy")
def test_test_inference_connection_refuses_a_row_that_predates_the_policy(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VISIONSET_INFERENCE_ALLOWED_HOSTS", "169.254.169.254")
    payload(
        call(
            "create_inference_connection",
            **{**HTTP, "endpoint_url": "http://169.254.169.254/latest"},
        )
    )
    monkeypatch.delenv("VISIONSET_INFERENCE_ALLOWED_HOSTS")
    refusal = error(call("test_inference_connection", connection="remote"))
    assert refusal["code"] == "INFERENCE_ENDPOINT_UNAVAILABLE"
    assert "link-local" in refusal["message"]


DAMAGED_CACHE = WeightsCache(
    status=WeightsAvailability.DAMAGED,
    files_expected=3,
    files_damaged=1,
    bytes_cached=2_048,
    bytes_total=2_048,
)
DAMAGED_WIRE = {
    "status": "damaged",
    "files_expected": 3,
    "files_missing": 0,
    "files_damaged": 1,
    "bytes_cached": 2_048,
    "bytes_total": 2_048,
}


def _cache_reads_damaged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        weights_module.HuggingFaceWeights, "inventory", lambda _self, _connection: DAMAGED_CACHE
    )


def test_the_tools_publish_what_the_shared_cache_holds(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _cache_reads_damaged(monkeypatch)
    created = payload(call("create_inference_connection", **LOCAL))
    assert created["weights_cache"] == DAMAGED_WIRE
    (row,) = payload(call("list_inference_connections"))["items"]
    assert row["weights_cache"] == DAMAGED_WIRE


@pytest.mark.usefixtures("legacy_runtime")
def test_a_refused_runtime_is_an_ordinary_result_with_code_and_details(root: Path) -> None:
    payload(call("create_inference_connection", **LOCAL))
    refusal = error(call("download_connection_weights", connection="local-gd"))
    assert refusal["code"] == "INFERENCE_SECURITY_RESTRICTED"
    assert refusal["detail"]["platform"] == "darwin"
    assert refusal["detail"]["reason"] == "torch_older_than_2_10"
    assert refusal["hint"]


def test_the_device_refusal_hint_names_precision_an_fp16_connection_needs(root: Path) -> None:
    from visionset.kernel.errors import InferenceDeviceUnavailable
    from visionset.mcp._errors import _HINTS

    payload(call("create_inference_connection", **{**LOCAL, "device": "cuda", "precision": "fp16"}))
    alone = call("update_inference_connection", connection="local-gd", device="cpu")
    assert "error" in (alone.structured_content or {})
    assert "`precision` `fp32`" in _HINTS[InferenceDeviceUnavailable]
    payload(
        call("update_inference_connection", connection="local-gd", device="cpu", precision="fp32")
    )
