"""``visionset inference`` — configuring where a model runs, from a terminal.

The SDK-first claim for this slice: a workspace can be made ready for
auto-labeling without a browser. Every rung here is reached by running commands,
never by calling the SDK — the SDK appears only to read state back.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from click.testing import Result
from tests.cli._flow import ok, payload, run, runner, workspace
from tests.fixtures.endpoint import closed_port, serving_endpoint
from tests.fixtures.local_inference import without_the_extra

from visionset.cli import inference as cli_inference
from visionset.cli.main import app
from visionset.inference import weights as weights_module
from visionset.inference.integrity import IntegrityReport
from visionset.kernel.domain import (
    INTEGRITY_CHECK_JOB_TYPE,
    WEIGHT_DOWNLOAD_JOB_TYPE,
    BackgroundJobSpec,
    DownloadSize,
    WeightsAvailability,
    WeightsCache,
    connection_job_payload,
)
from visionset.kernel.errors import WeightsDamaged
from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    InferenceConnectionService,
    WorkspaceService,
)
from visionset.server.inference_models import ProviderOut

LOCAL = (
    "inference",
    "create",
    "local-gd",
    "--type",
    "local",
    "--model",
    "some/model",
    "--revision",
    "abc123",
    "--device",
    "cpu",
    "--precision",
    "fp32",
)

HTTP = (
    "inference",
    "create",
    "remote",
    "--type",
    "http",
    "--model",
    "some/model",
    "--revision",
    "abc123",
    "--endpoint",
    "https://example.invalid/predict",
)


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


def _stored(root: Path) -> list[str]:
    with WorkspaceService.open(root) as service:
        return [one.name for one in InferenceConnectionService(service).list()]


# --- create -------------------------------------------------------------------


def test_create_writes_the_connection(root: Path) -> None:
    ok(root, *LOCAL)
    assert _stored(root) == ["local-gd"]


def test_create_records_the_driver_named_by_provider(root: Path) -> None:
    """Every surface is a client of the same SDK, so the terminal can record what
    the form records — a connection configured here is not a lesser one."""
    ok(root, *LOCAL, "--provider", "sam")
    with WorkspaceService.open(root) as service:
        (stored,) = InferenceConnectionService(service).list()
    assert stored.provider_id == "sam"


def test_create_records_no_driver_when_none_is_named(root: Path) -> None:
    ok(root, *LOCAL)
    with WorkspaceService.open(root) as service:
        (stored,) = InferenceConnectionService(service).list()
    assert stored.provider_id is None


def test_create_records_a_stated_origin_and_defaults_by_kind(root: Path) -> None:
    """The REST create's `origin`, at the terminal; omitted, the kind implies it."""
    ok(root, *LOCAL[:2], "registry", *LOCAL[3:], "--origin", "robomous")
    ok(root, *LOCAL)
    ok(root, *HTTP)
    assert payload(root, "inference", "show", "registry")["origin"] == "robomous"
    listed = {one["name"]: one["origin"] for one in payload(root, "inference", "list")["items"]}
    assert listed == {"registry": "robomous", "local-gd": "huggingface", "remote": "custom"}


def test_an_origin_outside_the_vocabulary_exits_two(root: Path) -> None:
    result = run(root, *LOCAL, "--origin", "somewhere")
    assert result.exit_code == 2, result.output
    assert _stored(root) == []


def test_the_new_id_is_the_only_thing_on_stdout(root: Path) -> None:
    result = run(root, *LOCAL)
    assert result.stdout.strip().count("\n") == 0
    assert "Created local connection" in result.stderr


def test_parameters_that_do_not_match_the_kind_exit_one(root: Path) -> None:
    result = run(
        root, "inference", "create", "x", "--type", "local", "--model", "m", "--revision", "r"
    )
    assert result.exit_code == 1, result.output
    assert result.stdout == ""
    assert "Error:" in result.stderr


def test_a_blank_name_exits_one(root: Path) -> None:
    result = run(
        root,
        "inference",
        "create",
        "   ",
        "--type",
        "http",
        "--model",
        "m",
        "--revision",
        "r",
        "--endpoint",
        "https://example.invalid",
    )
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


def test_a_taken_name_exits_one(root: Path) -> None:
    """Case-insensitively, which is the half a naive uniqueness check misses."""
    ok(root, *LOCAL)
    result = run(
        root,
        "inference",
        "create",
        "LOCAL-GD",
        "--type",
        "http",
        "--model",
        "m",
        "--revision",
        "r",
        "--endpoint",
        "https://example.invalid",
    )
    assert result.exit_code == 1, result.output
    assert "already exists" in result.stderr


# --- list ---------------------------------------------------------------------


def test_list_leads_with_the_id(root: Path) -> None:
    created = ok(root, *LOCAL)
    rows = ok(root, "inference", "list").splitlines()
    assert rows[0].split() == ["ID", "NAME", "TYPE", "MODEL", "SETUP"]
    assert rows[1].split()[0] == created


def test_an_empty_listing_still_prints_its_header(root: Path) -> None:
    result = run(root, "inference", "list")
    assert result.stdout.splitlines() == ["ID  NAME  TYPE  MODEL  SETUP"]
    assert "No inference connections" in result.stderr


def test_list_json_is_the_envelope(root: Path) -> None:
    ok(root, *LOCAL)
    ok(root, *HTTP)
    document = payload(root, "inference", "list")
    assert set(document) == {"items", "total"}
    assert document["total"] == 2
    assert [one["name"] for one in document["items"]] == ["local-gd", "remote"]


def test_json_puts_nothing_on_stdout_but_the_document(root: Path) -> None:
    result = run(root, *LOCAL, "--json")
    json.loads(result.stdout)
    assert result.stderr == ""


# --- show ---------------------------------------------------------------------


def test_show_resolves_by_name_or_by_id(root: Path) -> None:
    created = ok(root, *LOCAL)
    assert payload(root, "inference", "show", "local-gd")["id"] == created
    assert payload(root, "inference", "show", created)["name"] == "local-gd"


def test_show_declares_what_this_slice_can_perform(root: Path) -> None:
    """The declaration reaches the terminal, identical to the REST answer."""
    ok(root, *LOCAL)
    assert payload(root, "inference", "show", "local-gd")["allowed_actions"] == [
        "download_weights",
        "update",
        "update_model",
        "delete",
    ]
    ok(root, *HTTP)
    assert payload(root, "inference", "show", "remote")["allowed_actions"] == [
        "test_endpoint",
        "update",
        "delete",
    ]


def test_an_unknown_connection_exits_one(root: Path) -> None:
    result = run(root, "inference", "show", "nothing-here")
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


# --- update -------------------------------------------------------------------


def test_update_changes_only_what_is_named(root: Path) -> None:
    ok(root, *LOCAL, "--json")
    ok(root, "inference", "update", "local-gd", "--revision", "deadbeef")
    shown = payload(root, "inference", "show", "local-gd")
    assert shown["model_revision"] == "deadbeef"
    assert shown["device"] == "cpu"
    assert shown["model_id"] == "some/model"


def test_create_and_update_name_the_credential_variable(root: Path) -> None:
    ok(root, *HTTP, "--credential-env", "ACME_TOKEN")
    assert payload(root, "inference", "show", "remote")["credential_env"] == "ACME_TOKEN"
    ok(root, "inference", "update", "remote", "--credential-env", "")
    assert payload(root, "inference", "show", "remote")["credential_env"] is None


def test_an_edit_the_kind_refuses_exits_one(root: Path) -> None:
    ok(root, *LOCAL)
    result = run(root, "inference", "update", "local-gd", "--endpoint", "https://example.invalid")
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


# --- delete -------------------------------------------------------------------


def test_delete_removes_it(root: Path) -> None:
    ok(root, *LOCAL)
    ok(root, "inference", "delete", "local-gd", "--yes")
    assert _stored(root) == []


def test_delete_says_what_survives(root: Path) -> None:
    """The blast radius is stated where somebody is about to act on it."""
    ok(root, *LOCAL)
    result = run(root, "inference", "delete", "local-gd", "--yes")
    assert "Deleted connection" in result.stderr


def test_declining_the_prompt_keeps_the_connection(root: Path) -> None:
    ok(root, *LOCAL)
    result = run(root, "inference", "delete", "local-gd")
    assert result.exit_code != 0
    assert _stored(root) == ["local-gd"]


# --- download -----------------------------------------------------------------


@pytest.fixture()
def fetched(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    """Record what would have been downloaded, and download nothing.

    Patched at ``visionset.inference.weights.download``, the module global
    ``fetch_weights`` calls, so the gate above it and the write below it are the
    shipped code. The command itself is invoked for real.
    """
    seen: list[str] = []

    def _download(connection: Any, *, on_bytes: Any = None) -> Path:
        seen.append(f"{connection.model_id}@{connection.model_revision}")
        return tmp_path / "snapshot"

    monkeypatch.setattr(weights_module, "download", _download)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    # The size is a hub metadata call, and a fixture that left it real would put
    # a network request behind every one of these — on a machine with the extra
    # installed, and not otherwise, which is the worst kind of intermittent.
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


def test_download_fetches_and_marks_the_connection_ready(root: Path, fetched: list[str]) -> None:
    """The whole command, end to end, through the argv a person types."""
    ok(root, *LOCAL)
    assert ok(root, "inference", "download", "local-gd")
    assert fetched == ["some/model@abc123"]
    assert payload(root, "inference", "show", "local-gd")["setup_state"] == "ready"


def test_download_repairs_only_when_asked(
    root: Path, fetched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from visionset.cli import inference as cli_inference

    asked: list[bool] = []
    real = cli_inference.fetch_weights

    def _fetch(*args: Any, repair: bool = False, **kwargs: Any) -> Any:
        asked.append(repair)
        return real(*args, **kwargs)

    monkeypatch.setattr(cli_inference, "fetch_weights", _fetch)
    ok(root, *LOCAL)
    ok(root, "inference", "download", "local-gd")
    ok(root, "inference", "download", "local-gd", "--repair")
    assert asked == [False, True]


def test_download_says_what_it_is_doing_on_stderr(root: Path, fetched: list[str]) -> None:
    """`ingest`'s pattern: it blocks, so it narrates rather than going quiet.

    stdout carries the id alone, which is the one-datum rule every command here
    keeps — so `$(visionset inference download ...)` is a connection id and not a
    paragraph.
    """
    ok(root, *LOCAL)
    result = run(root, "inference", "download", "local-gd")
    assert result.exit_code == 0, result.output
    assert "fetching some/model at abc123" in result.stderr
    assert "is ready" in result.stderr
    assert result.stdout.strip().count("\n") == 0


def test_download_resolves_by_name_or_by_id(root: Path, fetched: list[str]) -> None:
    created = ok(root, *LOCAL)
    assert ok(root, "inference", "download", created).strip() == created


def test_download_prints_the_connection_as_json(root: Path, fetched: list[str]) -> None:
    """The same document `show` prints, so a script reads one shape."""
    ok(root, *LOCAL)
    document = payload(root, "inference", "download", "local-gd")
    assert document["setup_state"] == "ready"
    assert document["allowed_actions"] == [
        "download_weights",
        "check_integrity",
        "update",
        "delete",
    ]


def test_downloading_twice_verifies_rather_than_refusing(root: Path, fetched: list[str]) -> None:
    """The second run checks the cache it already filled, and says so.

    The command that fetches is the command that checks, because the work is the
    same work: a snapshot already on disk is found rather than transferred
    again, and only what is missing moves.
    """
    ok(root, *LOCAL)
    ok(root, "inference", "download", "local-gd")

    result = run(root, "inference", "download", "local-gd")
    assert result.exit_code == 0, result.output
    assert "is ready" in result.stderr
    assert fetched == ["some/model@abc123", "some/model@abc123"]


def test_downloading_an_http_connection_exits_one(root: Path, fetched: list[str]) -> None:
    ok(root, *HTTP)
    result = run(root, "inference", "download", "remote")
    assert result.exit_code == 1, result.output
    assert "runs elsewhere" in result.stderr or "no weights" in result.stderr
    assert fetched == []


def test_downloading_an_unknown_connection_exits_one(root: Path, fetched: list[str]) -> None:
    result = run(root, "inference", "download", "nothing-here")
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


@without_the_extra
def test_a_missing_local_runtime_exits_one_with_the_install_command(root: Path) -> None:
    """Unstubbed. A sentence naming what to run, never a traceback.

    The kernel-vocabulary translation working end to end: an `ImportError` deep
    inside a package becomes one line at a terminal and exit 1, because
    `opened_workspace` renders a `VisionSetError` and `_extra.imported` made it
    one.
    """
    ok(root, *LOCAL)
    result = run(root, "inference", "download", "local-gd")
    assert result.exit_code == 1, result.output
    assert "pip install --upgrade visionset" in result.stderr
    assert "Traceback" not in result.stderr


# --- ``size``, the one command here that opens no workspace --------------------


def sized(*argv: str) -> Result:
    """Invoke ``size`` without ``--workspace``.

    ``_flow.run`` appends the flag to everything, and this command genuinely does
    not take one: it asks about a published model, not about a configured row.
    That is the assertion as much as the helper — a ``size`` that had grown a
    workspace option would fail here rather than quietly acquiring a dependency
    on state it does not read.
    """
    return runner.invoke(app, list(argv))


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


def test_the_size_command_reads_a_listing_and_downloads_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The number to look at before running ``download``.

    ``snapshot_download`` raises, so this reds if the command ever answers by
    fetching the files it is measuring.
    """
    monkeypatch.setattr(weights_module, "imported", lambda _name: _Listing)
    weights_module.known_sizes().clear()
    result = sized("inference", "size", "some/model", "--revision", "abc123")
    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == "1024"
    assert "2 files" in result.stderr


def test_the_size_command_needs_no_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The moment the number is wanted is usually the moment before anything exists.

    With no workspace flag and no environment variable, a command that opened one
    would refuse here — which is exactly what a first-time setup would hit.
    """
    monkeypatch.setattr(weights_module, "imported", lambda _name: _Listing)
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)
    monkeypatch.chdir(tmp_path)
    weights_module.known_sizes().clear()
    result = sized("inference", "size", "some/model", "--revision", "abc123")
    assert result.exit_code == 0, result.output


def test_the_size_command_prints_the_document_on_json(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bytes as an integer: how to say "2.3 GB" is a question about a screen."""
    monkeypatch.setattr(weights_module, "imported", lambda _name: _Listing)
    weights_module.known_sizes().clear()
    result = sized("inference", "size", "some/model", "--revision", "abc123", "--json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {
        "model_id": "some/model",
        "model_revision": "abc123",
        "total_bytes": 1_024,
        "file_count": 2,
        "cached_bytes": 0,
        "needed_bytes": 1_024,
    }


@without_the_extra
def test_a_size_without_the_runtime_exits_one_with_the_install_command() -> None:
    """``size`` opens no workspace, so it carries ``domain_errors`` itself.

    Without it a missing extra would reach a terminal as a traceback rather than
    as the one line naming what to install — the translation every other command
    in this file inherits from ``opened_workspace``.
    """
    weights_module.known_sizes().clear()
    result = sized("inference", "size", "some/model", "--revision", "abc123")
    assert result.exit_code == 1, result.output
    assert "pip install --upgrade visionset" in result.stderr
    assert "Traceback" not in result.stderr


# --- checking that what is on disk is undamaged -------------------------------


@pytest.fixture()
def checked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Answer the check as intact, and record the connection it was asked about.

    Patched at ``visionset.cli.inference.check_integrity`` — the name the command
    bound at import — so the resolution, the gate and the output are the shipped
    code and only the reading of gigabytes is not.
    """
    seen: list[str] = []

    def _check(workspace: Any, connection_id: Any, **_: Any) -> IntegrityReport:
        seen.append(str(connection_id))
        return IntegrityReport(files_checked=4, bytes_read=2048)

    monkeypatch.setattr(cli_inference, "check_integrity", _check)
    return seen


def test_check_integrity_prints_what_it_read(
    root: Path, fetched: list[str], checked: list[str]
) -> None:
    """The file count on stdout, the sentence on stderr — ``size``'s shape."""
    ok(root, *LOCAL)
    ok(root, "inference", "download", "local-gd")
    assert ok(root, "inference", "check-integrity", "local-gd").strip() == "4"
    assert len(checked) == 1


def test_check_integrity_json_is_what_the_job_result_carries(
    root: Path, fetched: list[str], checked: list[str]
) -> None:
    """One projection, three surfaces. The keys agree because all call ``result``."""
    ok(root, *LOCAL)
    ok(root, "inference", "download", "local-gd")
    document = payload(root, "inference", "check-integrity", "local-gd")
    assert document == {"connection_id": checked[0], "files_checked": 4, "bytes_read": 2048}


def test_check_integrity_refuses_a_connection_with_nothing_to_read(root: Path) -> None:
    """A sentence and exit 1, never a traceback — and it names the remedy.

    **Unstubbed**, deliberately, unlike the three above. The gate lives *inside*
    ``check_integrity``, so a test that replaced the function would be asserting
    against its own stub — and this refusal reaches no network to be worth
    faking: it is answered from the row before the hub is asked anything.
    """
    ok(root, *LOCAL)
    result = run(root, "inference", "check-integrity", "local-gd")
    assert result.exit_code == 1, result.output
    assert "download them first" in result.stderr


def test_check_integrity_reports_damage_as_a_sentence(
    root: Path, fetched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The verdict reaches a terminal as prose, with the files named in it."""

    def _damaged(workspace: Any, connection_id: Any, **_: Any) -> IntegrityReport:
        raise WeightsDamaged("1 file does not match (model.safetensors)")

    monkeypatch.setattr(cli_inference, "check_integrity", _damaged)
    ok(root, *LOCAL)
    ok(root, "inference", "download", "local-gd")
    result = run(root, "inference", "check-integrity", "local-gd")
    assert result.exit_code == 1, result.output
    assert "model.safetensors" in result.stderr


def test_a_terminal_can_watch_a_transfer_the_server_is_running(
    root: Path, fetched: list[str]
) -> None:
    """The same key the REST listing publishes, from the same projection.

    A download is a background job against the workspace, so which process asked
    for it decides nothing about who can see it. A `--json` that carried the key
    as permanently null would be two surfaces disagreeing about a concept while
    a key-set contract test called them identical.
    """
    ok(root, *LOCAL)
    with WorkspaceService.open(root) as service:
        connections = InferenceConnectionService(service)
        made = connections.list()[0]
        job = service.job_queue.enqueue(
            BackgroundJobSpec(
                type=WEIGHT_DOWNLOAD_JOB_TYPE,
                payload=connection_job_payload(made.id),
                idempotent=True,
            )
        )

    shown = payload(root, "inference", "show", "local-gd")["download"]
    (listed,) = payload(root, "inference", "list")["items"]

    assert shown == listed["download"]
    assert shown == {
        "job_id": str(job.id),
        "state": "queued",
        "bytes_done": 0,
        "bytes_total": None,
        "error": None,
        "error_code": None,
    }


def test_a_connection_nobody_downloaded_publishes_a_null_download(root: Path) -> None:
    """`null` rather than a zeroed record: *nobody asked* is not *nothing has
    arrived yet*, and only the first is true here."""
    ok(root, *LOCAL)
    shown = payload(root, "inference", "show", "local-gd")
    assert shown["download"] is None
    assert shown["integrity_check"] is None


def test_a_terminal_can_watch_a_check_the_server_is_running(root: Path) -> None:
    """The check joins the download on the wire, from the same projection.

    A run started anywhere is visible everywhere, which is the whole point: before
    this, the only thing that could see a check was the tab that received its
    `202`.
    """
    ok(root, *LOCAL)
    with WorkspaceService.open(root) as service:
        made = InferenceConnectionService(service).list()[0]
        job = service.job_queue.enqueue(
            BackgroundJobSpec(
                type=INTEGRITY_CHECK_JOB_TYPE,
                payload=connection_job_payload(made.id),
                idempotent=True,
            )
        )

    shown = payload(root, "inference", "show", "local-gd")["integrity_check"]
    (listed,) = payload(root, "inference", "list")["items"]

    assert shown == listed["integrity_check"]
    assert shown == {
        "job_id": str(job.id),
        "state": "queued",
        "files_read": 0,
        "files_total": None,
        "error": None,
        "error_code": None,
    }
    # Files, never bytes: the two runs count different things and say so.
    assert listed["download"] is None


# --- test-endpoint --------------------------------------------------------------


def _hosted_at(url: str) -> tuple[str, ...]:
    """``HTTP`` with its `example.invalid` URL — the last element — replaced by a live one."""
    return HTTP[:-1] + (url,)


def test_test_endpoint_prints_what_the_endpoint_answers(root: Path) -> None:
    """The capability on stdout, the sentence on stderr — ``size``'s shape."""
    with serving_endpoint(capability="text_detect") as endpoint:
        ok(root, *_hosted_at(endpoint.url))
        assert ok(root, "inference", "test-endpoint", "remote").strip() == "text_detect"
    document = payload(root, "inference", "show", "remote")
    assert document["capabilities"] == ["text_detect"]
    assert document["provider_id"] == "http"


def test_test_endpoint_json_is_the_connection_document(root: Path) -> None:
    with serving_endpoint(capability="point_suggest") as endpoint:
        ok(root, *_hosted_at(endpoint.url))
        document = payload(root, "inference", "test-endpoint", "remote")
    assert document["capabilities"] == ["point_suggest"]
    assert "integrity_check" in document


def test_test_endpoint_refuses_a_connection_with_no_endpoint(root: Path) -> None:
    ok(root, *LOCAL)
    result = run(root, "inference", "test-endpoint", "local-gd")
    assert result.exit_code == 1, result.output
    assert "no endpoint" in result.stderr


def test_test_endpoint_reports_an_unreachable_endpoint_as_a_sentence(root: Path) -> None:
    url = closed_port()
    ok(root, *_hosted_at(url))
    result = run(root, "inference", "test-endpoint", "remote")
    assert result.exit_code == 1, result.output
    assert urlsplit(url).netloc in result.stderr


# --- ``providers``, which opens no workspace either ----------------------------


def test_providers_table_lists_the_curated_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)
    monkeypatch.chdir(tmp_path)
    result = sized("inference", "providers")
    assert result.exit_code == 0, result.output
    header, *rows = result.stdout.splitlines()
    assert header.split()[:2] == ["PROVIDER", "FAMILIES"]
    document = json.loads(sized("inference", "providers", "--json").stdout)
    curated = [entry for item in document["items"] for entry in item["curated"]]
    assert curated
    for entry in curated:
        short = f"{entry['model_id']}@{entry['model_revision'][:12]}"
        line = next(row for row in rows if short in row)
        assert line.startswith(entry["provider_id"])
        assert ("[gated]" in line) == bool(entry["access_note"])


def test_providers_json_validates_against_the_wire_model() -> None:
    result = sized("inference", "providers", "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["total"] == len(document["items"]) > 0
    for item in document["items"]:
        ProviderOut.model_validate(item)


@without_the_extra
def test_providers_needs_no_local_inference_extra() -> None:
    result = sized("inference", "providers")
    assert result.exit_code == 0, result.output
    assert "sam" in result.stdout


# --- the endpoint host policy (#1331) ------------------------------------------


@pytest.fixture()
def no_operator_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VISIONSET_INFERENCE_ALLOWED_HOSTS", raising=False)
    monkeypatch.delenv("VISIONSET_INFERENCE_CREDENTIAL_ENVS", raising=False)


@pytest.mark.parametrize(
    ("extra", "said"),
    [
        (("--endpoint", "http://169.254.169.254/latest"), "link-local"),
        (("--endpoint", "http://[fe80::1]/p"), "link-local"),
        (("--endpoint", "http://[::ffff:169.254.169.254]/p"), "link-local"),
        (("--endpoint", "http://0.0.0.0/p"), "unspecified"),
        (("--credential-env", "PATH"), "is reserved"),
        (("--credential-env", "MLFLOW_TRACKING_PASSWORD"), "is reserved"),
        (("--endpoint", "http://metadat%61.google.internal/"), "percent-encoded"),
        (("--endpoint", "http://[fd00:ec2::254]/p"), "metadata"),
        (("--endpoint", "http://[2002:a9fe:a9fe::]/p"), "link-local"),
    ],
)
@pytest.mark.usefixtures("no_operator_policy")
def test_the_host_policy_refuses_create_and_update_with_exit_one(
    root: Path, extra: tuple[str, str], said: str
) -> None:
    created = run(root, *_hosted_at(extra[1]) if extra[0] == "--endpoint" else (*HTTP, *extra))
    assert created.exit_code == 1, created.output
    assert said in created.stderr
    assert _stored(root) == []
    ok(root, *HTTP)
    edited = run(root, "inference", "update", "remote", *extra)
    assert edited.exit_code == 1, edited.output
    assert said in edited.stderr


@pytest.mark.usefixtures("no_operator_policy")
def test_a_credential_over_plain_http_to_the_lan_exits_one_unless_allowed(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lan = _hosted_at("http://192.168.1.20/p")
    refused = run(root, *lan, "--credential-env", "ACME_TOKEN")
    assert refused.exit_code == 1, refused.output
    assert "https" in refused.stderr
    ok(root, *lan)
    assert payload(root, "inference", "show", "remote")["endpoint_url"] == "http://192.168.1.20/p"
    monkeypatch.setenv("VISIONSET_INFERENCE_ALLOWED_HOSTS", "192.168.1.20")
    ok(root, "inference", "update", "remote", "--credential-env", "ACME_TOKEN")


@pytest.mark.usefixtures("no_operator_policy")
def test_test_endpoint_refuses_a_row_that_predates_the_policy(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VISIONSET_INFERENCE_ALLOWED_HOSTS", "169.254.169.254")
    ok(root, *_hosted_at("http://169.254.169.254/latest"))
    monkeypatch.delenv("VISIONSET_INFERENCE_ALLOWED_HOSTS")
    result = run(root, "inference", "test-endpoint", "remote")
    assert result.exit_code == 1, result.output
    assert "link-local" in result.stderr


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


def test_show_and_list_publish_the_cache_and_name_it_beside_the_state(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _cache_reads_damaged(monkeypatch)
    ok(root, *LOCAL)
    assert payload(root, "inference", "show", "local-gd")["weights_cache"] == DAMAGED_WIRE
    (row,) = payload(root, "inference", "list")["items"]
    assert row["weights_cache"] == DAMAGED_WIRE
    assert "not_set_up (cache: damaged)" in ok(root, "inference", "list")


@pytest.mark.usefixtures("legacy_runtime")
def test_a_refused_runtime_exits_one_with_the_code_and_details(root: Path) -> None:
    ok(root, *LOCAL)
    result = run(root, "inference", "download", "local-gd", "--json")
    assert result.exit_code == 1, result.output
    refusal = json.loads(result.stdout)["error"]
    assert refusal["code"] == "INFERENCE_SECURITY_RESTRICTED"
    assert refusal["detail"]["platform"] == "darwin"
    assert refusal["detail"]["reason"] == "torch_older_than_2_10"
    assert "CVE-2025-32434" in result.stderr


@pytest.mark.usefixtures("legacy_runtime")
def test_providers_names_the_runtime_and_why_each_model_cannot_run() -> None:
    result = sized("inference", "providers")
    assert result.exit_code == 0, result.output
    assert "INFERENCE_SECURITY_RESTRICTED" in result.stdout
    assert "Local runtime: legacy on macOS Intel (x86_64)" in result.stderr


def test_the_device_refusal_hint_is_a_command_that_works_on_an_fp16_connection(
    root: Path,
) -> None:
    import re
    import shlex

    from visionset.cli._errors import _HINTS
    from visionset.kernel.errors import InferenceDeviceUnavailable

    ok(root, *LOCAL[:-4], "--device", "cuda", "--precision", "fp16")
    (command,) = re.findall(
        r"`(visionset inference update [^`]*)`", _HINTS[InferenceDeviceUnavailable]
    )
    argv = shlex.split(command.replace("<connection>", "local-gd"))[1:]
    assert run(root, *argv).exit_code == 0, run(root, *argv).output


def test_delete_json_reports_the_removed_connection(root: Path) -> None:
    ok(root, *LOCAL)
    answer = payload(root, "inference", "delete", "local-gd", "--yes", "--json")
    assert answer["deleted"]["name"] == "local-gd"
    assert _stored(root) == []


def test_delete_json_without_yes_refuses_and_removes_nothing(root: Path) -> None:
    ok(root, *LOCAL)
    result = run(root, "inference", "delete", "local-gd", "--json")
    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "CONFIRMATION_REQUIRED"
    assert _stored(root) == ["local-gd"]
