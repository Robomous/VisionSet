"""Fetching weights: where they land, what order it happens in, and what a
failure leaves behind.

The download itself is faked — a real one is gigabytes over a network, which is
neither a unit test nor a thing CI should do — but everything around it is the
shipped code: the gate, the ordering that makes a crash safe, the write that
records the connection ready, and the translation of a library's exception into
one the kernel owns.

`tests/server/test_inference.py` drives the same sequence through the background
job and the route; this file is the sequence itself.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any
from uuid import uuid4

import pytest
from tests.fixtures.local_inference import require_local_inference, without_the_extra

from visionset.inference import fetch_weights, with_families
from visionset.inference import weights as weights_module
from visionset.inference.digests import Digest, recorded_digests
from visionset.inference.hub_cache import digest_records_dir
from visionset.inference.registry import Discovery
from visionset.inference.weights import (
    HuggingFaceWeights,
    _model_missing,
    curated_cache_of,
    download,
    weights_source_for,
)
from visionset.kernel.domain import (
    ConnectionSetupState,
    ConnectionType,
    CuratedModel,
    DownloadSize,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    ServedFamily,
    WeightsCache,
)
from visionset.kernel.errors import (
    InferenceConnectionNotDownloadable,
    InferenceConnectionNotFound,
    LocalInferenceUnavailable,
    ModelNotFound,
)
from visionset.kernel.services import InferenceConnectionService, WorkspaceService


@pytest.fixture()
def workspace(tmp_path: Path) -> Iterator[WorkspaceService]:
    made = WorkspaceService.init(tmp_path / "ws", name="weights")
    try:
        yield made
    finally:
        made.close()


@pytest.fixture()
def connections(workspace: WorkspaceService) -> InferenceConnectionService:
    return InferenceConnectionService(workspace)


def a_local(
    connections: InferenceConnectionService,
    name: str = "local-gd",
    *,
    provider_id: str | None = None,
) -> Any:
    return connections.create(
        name,
        connection_type=ConnectionType.LOCAL,
        model_id="some/model",
        model_revision="abc123",
        device="cuda",
        precision="fp16",
        provider_id=provider_id,
    )


def an_http(connections: InferenceConnectionService, name: str = "remote") -> Any:
    return connections.create(
        name,
        connection_type=ConnectionType.HTTP,
        model_id="some/model",
        model_revision="abc123",
        endpoint_url="https://example.invalid/predict",
    )


#: What the faked config declares. A real family rather than a placeholder,
#: because the point of recording it is that a client can act on it.
DOWNLOADED_FAMILY = "sam2"

#: What the faked revision weighs. Big enough that halving it is a distinct
#: number, so a test can tell a mid-transfer report from the final one.
FETCHED_BYTES = 4_000_000_000


@pytest.fixture()
def fetched(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    """Record the download's arguments and write nothing.

    The config read that follows the download is faked here too: the real one
    pulls in the whole optional runtime to answer a question none of these tests
    ask, against a snapshot the faked download never wrote.
    """
    seen: list[str] = []

    def _download(
        connection: InferenceConnection,
        *,
        on_bytes: Callable[[int], None] | None = None,
    ) -> Path:
        seen.append(f"{connection.model_id}@{connection.model_revision}")
        if on_bytes is not None:
            on_bytes(FETCHED_BYTES // 2)
        return tmp_path / "snapshot"

    monkeypatch.setattr(weights_module, "download", _download)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    monkeypatch.setattr(weights_module, "family_of", lambda *_, **__: DOWNLOADED_FAMILY)
    return seen


@pytest.fixture(autouse=True)
def _the_size_lookup_is_faked(monkeypatch: pytest.MonkeyPatch) -> None:
    """A download reads its total from the hub; here it does not.

    Autouse rather than part of `fetched`, because the tests that break the
    download take neither — and a metadata call is a metadata call whether or not
    the transfer after it is going to succeed. Left real, it would reach the
    network on a machine carrying the extra and not on one without it, which is
    the worst kind of intermittent.
    """
    monkeypatch.setattr(
        weights_module,
        "download_size",
        lambda model_id, model_revision: DownloadSize(
            model_id=model_id,
            model_revision=model_revision,
            total_bytes=FETCHED_BYTES,
            file_count=2,
        ),
    )


# --- where the cache lives ----------------------------------------------------


class _RecordingHub:
    """A hub client that records which cache each transfer was pointed at."""

    def __init__(self) -> None:
        self.caches: list[str] = []
        self.ignored: list[list[str]] = []
        self.requested: list[tuple[str, str]] = []

    def snapshot_download(
        self, *, repo_id: str, revision: str, cache_dir: str, ignore_patterns: list[str]
    ) -> str:
        self.caches.append(cache_dir)
        self.ignored.append(ignore_patterns)
        self.requested.append((repo_id, revision))
        return str(Path(cache_dir) / "snapshot")

    def model_info(self, *_: object, **__: object) -> object:
        raise RuntimeError("no listing here")

    @staticmethod
    def try_to_load_from_cache(**_: object) -> None:
        return None


def test_every_workspace_downloads_into_the_one_hub_cache(
    tmp_path: Path, hub_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Weights are the runtime user's, not a workspace's: two workspaces, one cache,
    and neither workspace grows a weights directory or a link into the cache."""
    hub = _RecordingHub()
    monkeypatch.setattr(weights_module, "imported", lambda _name: hub)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    monkeypatch.setattr(weights_module, "family_of", lambda *_, **__: DOWNLOADED_FAMILY)
    roots = []
    for name in ("first", "second"):
        with WorkspaceService.init(tmp_path / name, name=name) as workspace:
            fetch_weights(workspace, a_local(InferenceConnectionService(workspace)).id)
            roots.append(workspace.root)

    assert hub.caches == [str(hub_cache)] * 2
    for root in roots:
        assert not (root / "models").exists()
        assert not [one for one in root.rglob("*") if one.is_symlink()]


def test_two_connections_on_one_checkpoint_are_two_rows_over_one_cache(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    hub_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A connection is a configuration, not a checkpoint: one checkpoint may back several."""
    hub = _RecordingHub()
    monkeypatch.setattr(weights_module, "imported", lambda _name: hub)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    monkeypatch.setattr(weights_module, "family_of", lambda *_, **__: DOWNLOADED_FAMILY)
    first = a_local(connections, "gpu")
    second = connections.create(
        "cpu",
        connection_type=ConnectionType.LOCAL,
        model_id=first.model_id,
        model_revision=first.model_revision,
        device="cpu",
        precision="fp32",
    )

    fetch_weights(workspace, first.id)
    fetch_weights(workspace, second.id)

    assert first.id != second.id
    assert hub.requested == [("some/model", "abc123")] * 2
    assert hub.caches == [str(hub_cache)] * 2
    ready = {one.name: one for one in connections.list()}
    assert {name: (one.device, one.setup_state) for name, one in ready.items()} == {
        "gpu": ("cuda", ConnectionSetupState.READY),
        "cpu": ("cpu", ConnectionSetupState.READY),
    }


# --- the sequence -------------------------------------------------------------


def test_a_finished_download_leaves_the_connection_ready(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    made = a_local(connections)
    assert made.setup_state is ConnectionSetupState.NOT_SET_UP

    ready = fetch_weights(workspace, made.id)
    assert ready.setup_state is ConnectionSetupState.READY
    assert connections.get(made.id).setup_state is ConnectionSetupState.READY
    assert fetched == ["some/model@abc123"]


def test_a_finished_download_records_what_kind_of_model_arrived(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    """The first moment the answer exists without reaching a network.

    A connection is born knowing a model id and nothing about the model. The
    config that says what it is arrives with the weights, so this is where it
    becomes knowable — and reading it here is what lets a client be told what
    this connection can be asked for instead of finding out one refusal at a
    time.
    """
    made = a_local(connections)
    assert made.model_family is None

    assert fetch_weights(workspace, made.id).model_family == DOWNLOADED_FAMILY
    assert connections.get(made.id).model_family == DOWNLOADED_FAMILY


def test_a_build_that_cannot_read_a_config_still_finishes_the_download(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The bytes are here; a question about them must not undo the transfer.

    Letting the config read's refusal out left the connection `not_set_up` beside
    a full cache — and the remedy on offer was the download that had just
    succeeded. It shipped green locally and failed on CI, where the optional
    runtime genuinely is absent: every test that downloads through a faked
    `download` reached the *real* config read.

    Not knowing is recoverable. The row records nothing rather than nothing-found,
    and the next read of the connection asks again.
    """

    def _no_runtime(*_: object, **__: object) -> str:
        raise LocalInferenceUnavailable("'transformers' is not installed here")

    monkeypatch.setattr(weights_module, "family_of", _no_runtime)
    made = a_local(connections)

    ready = fetch_weights(workspace, made.id)
    assert ready.setup_state is ConnectionSetupState.READY
    assert ready.model_family is None
    assert connections.get(made.id).setup_state is ConnectionSetupState.READY


def test_a_re_download_records_a_family_a_row_was_missing(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The remedy for a row that predates the column, and it is the ordinary action.

    ``download_weights`` is legal at ``ready``, and a run there used to be a
    no-op on the row. It is still idempotent — but *idempotent* now means "the
    row ends up saying what is true", not "the row is never written", which is
    why the early return compares the fields rather than the state.
    """
    made = a_local(connections)
    fetch_weights(workspace, made.id)
    # A row written before a connection recorded any of this.
    monkeypatch.setattr(weights_module, "family_of", lambda *_, **__: "")
    assert fetch_weights(workspace, made.id).model_family == ""

    monkeypatch.setattr(weights_module, "family_of", lambda *_, **__: DOWNLOADED_FAMILY)
    assert fetch_weights(workspace, made.id).model_family == DOWNLOADED_FAMILY


def test_the_pinned_revision_is_what_is_asked_for(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    """Never defaulted to a branch. Quietly fetching `main` when a pin does not
    resolve would produce weights whose identity the row now misdescribes."""
    made = connections.create(
        "pinned",
        connection_type=ConnectionType.LOCAL,
        model_id="org/model",
        model_revision="0f1e2d3c",
        device="cpu",
        precision="fp32",
    )
    fetch_weights(workspace, made.id)
    assert fetched[0] == "org/model@0f1e2d3c"


def test_a_failed_download_leaves_the_connection_exactly_where_it_was(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """**Never a half-ready state**, and it is an ordering rather than a guard.

    The state flip is the last statement of `fetch_weights`, so a run that dies
    before it has written nothing at all — which is what makes the failure safe
    without a rollback, a sentinel state, or a version column.
    """

    def _explode(connection: InferenceConnection, **_: object) -> Path:
        raise OSError("the disk filled")

    monkeypatch.setattr(weights_module, "download", _explode)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    made = a_local(connections)

    with pytest.raises(OSError, match="the disk filled"):
        fetch_weights(workspace, made.id)
    assert connections.get(made.id).setup_state is ConnectionSetupState.NOT_SET_UP


def test_the_phases_are_reported_in_order(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    """A phase and not a count, because a count over files nobody asked about is
    a number that looks like progress without being any."""
    said: list[str] = []
    fetch_weights(workspace, a_local(connections).id, on_progress=said.append)
    assert said == [
        "fetching some/model at abc123",
        "reading what kind of model arrived",
        "recording the connection as ready",
    ]


def test_reporting_is_optional(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    """Neither callback is obliged to be supplied, and one call shows both.

    ``on_progress`` and ``on_bytes`` are independent — the CLI wants phases and
    the job wants bytes, and neither is obliged to want both — so omitting the
    pair is what demonstrates each is omissible on its own.
    """
    assert fetch_weights(workspace, a_local(connections).id).setup_state is (
        ConnectionSetupState.READY
    )


# --- the gate -----------------------------------------------------------------


def test_a_connection_that_is_already_set_up_is_verified_rather_than_refused(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    """The second run is the repair action, not a mistake to catch.

    `download_weights` is legal at `ready`, so this reaches the download again
    — and the download against a full cache is a hash check rather than a
    transfer, which is what makes running it the way to answer "are the weights
    still there?" on a machine where a disk filled or a cache was pruned.
    """
    made = a_local(connections)
    ready = fetch_weights(workspace, made.id)

    verified = fetch_weights(workspace, made.id)
    assert verified.setup_state is ConnectionSetupState.READY
    # Nothing moved: the record is a no-op on a row that is already ready, so a
    # verification does not age the connection it verified.
    assert verified.updated_at == ready.updated_at
    assert len(fetched) == 2


def test_an_http_connection_is_refused_before_anything_is_fetched(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    with pytest.raises(InferenceConnectionNotDownloadable, match="runs elsewhere|no weights"):
        fetch_weights(workspace, an_http(connections).id)
    assert fetched == []


def test_an_unknown_connection_is_not_found(workspace: WorkspaceService, fetched: list) -> None:
    with pytest.raises(InferenceConnectionNotFound):
        fetch_weights(workspace, uuid4())
    assert fetched == []


def test_recording_a_ready_connection_ready_again_changes_nothing(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    """The idempotency the job handler's registration claims.

    A crash after the commit and before the row settled means a retry arrives at
    a connection a previous attempt already finished; refusing that would fail a
    job whose work is done.
    """
    made = a_local(connections)
    ready = fetch_weights(workspace, made.id)
    again = connections.record_weights_ready(made.id)
    assert again.setup_state is ConnectionSetupState.READY
    assert again.updated_at == ready.updated_at


def test_recording_an_unknown_connection_ready_is_not_found(
    connections: InferenceConnectionService,
) -> None:
    with pytest.raises(InferenceConnectionNotFound):
        connections.record_weights_ready(uuid4())


# --- whose weights they are ---------------------------------------------------
#
# A recorded provider is asked for its own `price`/`fetch`/`family_of` rather
# than the hub module's: the shipped drivers implement those by delegating, and
# until a connection could record one, nothing ever called them.


POINT = ServedFamily(
    capability=ModelCapability.POINT_SUGGEST,
    produces=frozenset({GeometryType.POLYGON, GeometryType.BBOX}),
)


class _SourceDriver:
    """A driver that is its own weights source, recording what the download asks."""

    def __init__(self, provider_id: str = "acme", family: str = DOWNLOADED_FAMILY) -> None:
        self.provider_id = provider_id
        self.families: Mapping[str, ServedFamily] = {family: POINT}
        self.curated: tuple[CuratedModel, ...] = ()
        self._family = family
        self.asked: list[str] = []

    def build(self, connection: object, *, family: str, workspace_root: Path) -> object:
        raise NotImplementedError

    def price(self, model_id: str, model_revision: str) -> DownloadSize:
        self.asked.append("price")
        return DownloadSize(
            model_id=model_id,
            model_revision=model_revision,
            total_bytes=FETCHED_BYTES,
            file_count=1,
        )

    def family_of(self, connection: InferenceConnection) -> str:
        self.asked.append("family_of")
        return self._family

    def fetch(
        self,
        connection: InferenceConnection,
        *,
        on_bytes: Callable[[int], None] | None = None,
    ) -> Path | None:
        self.asked.append("fetch")
        return None


class _Hosted:
    """A driver that declares no weights source: its model answers from elsewhere."""

    def __init__(self, provider_id: str, families: Mapping[str, ServedFamily]) -> None:
        self.provider_id = provider_id
        self.families = families
        self.curated: tuple[CuratedModel, ...] = ()

    def build(self, connection: object, *, family: str, workspace_root: Path) -> object:
        raise NotImplementedError


def _installed(monkeypatch: pytest.MonkeyPatch, *drivers: Any) -> None:
    """Pretend discovery found exactly these drivers."""
    found = Discovery(providers={one.provider_id: one for one in drivers}, skipped=())
    monkeypatch.setattr(weights_module, "registered", lambda: found)


def test_a_download_asks_the_recorded_drivers_own_weights_source(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`price`, `fetch` and `family_of` are the driver's, not the hub module's.

    The family is different on purpose from what the faked hub read would say,
    so reaching the wrong source shows in the row and not only in the counters.
    """
    driver = _SourceDriver(family="acme-net")
    _installed(monkeypatch, driver)
    made = a_local(connections, provider_id="acme")

    ready = fetch_weights(workspace, made.id)

    assert driver.asked == ["price", "fetch", "family_of"]
    assert ready.model_family == "acme-net"
    assert fetched == []


def test_a_connection_recording_no_provider_downloads_through_the_hub_as_before(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    made = a_local(connections)
    assert isinstance(weights_source_for(made), HuggingFaceWeights)

    fetch_weights(workspace, made.id)
    assert fetched == ["some/model@abc123"]


def test_a_pinned_onnx_revision_recording_no_provider_downloads_through_its_driver(
    connections: InferenceConnectionService,
) -> None:
    from visionset.inference.rtmpose_provider import (
        RTMPOSE_MODEL_ID,
        RTMPOSE_REVISION,
        RtmPoseProvider,
    )

    made = connections.create(
        "pose",
        connection_type=ConnectionType.LOCAL,
        model_id=RTMPOSE_MODEL_ID,
        model_revision=RTMPOSE_REVISION,
        device="cpu",
        precision="fp32",
    )

    assert isinstance(weights_source_for(made), RtmPoseProvider)


def test_a_download_records_the_driver_that_served_a_row_naming_none(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An observation rather than a guess: the download just used this driver,
    and writing it down is how a row that predates the column acquires one."""
    _installed(monkeypatch, _Hosted("acme", {DOWNLOADED_FAMILY: POINT}))
    made = a_local(connections)
    assert made.provider_id is None

    assert fetch_weights(workspace, made.id).provider_id == "acme"
    assert connections.get(made.id).provider_id == "acme"


def test_a_download_leaves_an_already_recorded_provider_as_it_is(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """That recorded answer is what chose the source these files came from;
    deriving over it would hand the row to whoever else claims the family."""
    _installed(monkeypatch, _SourceDriver("acme"), _Hosted("zeta", {DOWNLOADED_FAMILY: POINT}))
    made = a_local(connections, provider_id="acme")

    assert fetch_weights(workspace, made.id).provider_id == "acme"
    assert connections.get(made.id).provider_id == "acme"


def test_a_recorded_provider_with_no_weights_source_is_refused(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A hosted driver has nothing to fetch, and saying so beats fetching nothing."""
    _installed(monkeypatch, _Hosted("hosted", {DOWNLOADED_FAMILY: POINT}))
    made = a_local(connections, provider_id="hosted")

    with pytest.raises(InferenceConnectionNotDownloadable, match="no weights of its own"):
        fetch_weights(workspace, made.id)
    assert fetched == []


# --- the library boundary -----------------------------------------------------


def test_downloading_for_an_http_connection_refuses_rather_than_fetching_nothing() -> None:
    """`download` is public, so a caller reaching it directly gets the sentence.

    Unreachable through `fetch_weights` — the gate refuses first — and kept
    because a public function that quietly did nothing for half its inputs is a
    worse answer than one that says so.
    """
    remote = InferenceConnection(
        name="remote",
        connection_type=ConnectionType.HTTP,
        model_id="some/model",
        model_revision="abc123",
        endpoint_url="https://example.invalid/predict",
        setup_state=ConnectionSetupState.READY,
    )
    with pytest.raises(LocalInferenceUnavailable, match="runs its model elsewhere"):
        download(remote)


@without_the_extra
def test_a_missing_hub_client_names_the_install_command(tmp_path: Path) -> None:
    """The translation, unstubbed: an `ImportError` becomes a kernel error whose
    message is the remedy."""
    made = InferenceConnection(
        name="local-gd",
        connection_type=ConnectionType.LOCAL,
        model_id="some/model",
        model_revision="abc123",
        device="cpu",
        precision="fp32",
    )
    with pytest.raises(LocalInferenceUnavailable) as raised:
        download(made)
    assert "pip install --upgrade visionset" in str(raised.value)


def test_a_catalog_entry_reads_as_null_where_the_hub_client_cannot_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Offering:
        provider_id = "acme"
        families = {
            "acme_seg": ServedFamily(
                capability=ModelCapability.POINT_SUGGEST,
                produces=frozenset({GeometryType.POLYGON}),
            )
        }
        curated = (
            CuratedModel(
                model_id="acme/segmenter", model_revision="a" * 40, family="acme_seg", hint="x"
            ),
        )

        def inventory(self, connection: InferenceConnection) -> WeightsCache:
            return HuggingFaceWeights().inventory(connection)

    for name in ("huggingface_hub", "huggingface_hub.constants"):
        monkeypatch.setitem(sys.modules, name, None)
    assert curated_cache_of(Offering(), Offering.curated[0]) is None  # type: ignore[arg-type]


def test_a_download_failure_arrives_in_the_kernels_vocabulary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Every way a fetch can fail is a different class in the hub client, and a
    caller must not have to know any of them.

    The same translation `_built` does for pydantic: nothing from outside the
    kernel's vocabulary escapes, so a failed job carries a sentence rather than a
    library traceback.
    """

    class FakeHub:
        @staticmethod
        def snapshot_download(**_: object) -> str:
            raise ValueError("404 Client Error: Repository Not Found")

    monkeypatch.setattr(weights_module, "imported", lambda name: FakeHub)
    made = InferenceConnection(
        name="local-gd",
        connection_type=ConnectionType.LOCAL,
        model_id="some/model",
        model_revision="abc123",
        device="cpu",
        precision="fp32",
    )
    with pytest.raises(LocalInferenceUnavailable) as raised:
        download(made)
    assert "could not fetch some/model at abc123" in str(raised.value)
    assert "Repository Not Found" in str(raised.value)


class _HubErrors:
    """The hub client's exception tree, in the shape the real one has.

    The inheritance is the point rather than scenery. ``GatedRepoError`` really
    does derive from ``RepositoryNotFoundError``, so a handler naming the parent
    first swallows the gated case; a flat pair of unrelated classes here would let
    that mistake pass every test in this file.
    """

    class RepositoryNotFoundError(OSError):
        pass

    class GatedRepoError(RepositoryNotFoundError):
        pass


def _refusing(raised: BaseException) -> type:
    """A hub whose every call fails that way, with its error tree attached."""

    class FakeHub:
        errors = _HubErrors

        @staticmethod
        def snapshot_download(**_: object) -> str:
            raise raised

        @staticmethod
        def model_info(*_: object, **__: object) -> object:
            raise raised

    return FakeHub


def _a_connection() -> InferenceConnection:
    return InferenceConnection(
        name="local-gated",
        connection_type=ConnectionType.LOCAL,
        model_id="somebody/gated-model",
        model_revision="abc123",
        device="cpu",
        precision="fp32",
    )


GATED = _HubErrors.GatedRepoError(
    "401 Client Error. (Request ID: Root=1-6a8074a4-3bc3584f53a6fc7333db2091)\n\n"
    "Cannot access gated repo for url https://huggingface.co/somebody/gated-model/resolve/"
    "main/config.json.\nAccess to model somebody/gated-model is restricted. You must have "
    "access to it and be authenticated to access it. Please log in."
)
"""The real thing, kept verbatim: this is what an unauthenticated fetch raises."""


def test_a_model_behind_an_access_gate_says_so_and_names_the_remedy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """What happened and what to do, with none of the transport in between.

    The library's own text opens with a status line and a request id, and the
    general translation would carry both into the sentence a person reads on a
    failed job. Neither is actionable, and a status code in particular invites the
    reader to go and look up a number instead of clearing the gate.
    """
    monkeypatch.setattr(weights_module, "imported", lambda name: _refusing(GATED))
    with pytest.raises(LocalInferenceUnavailable) as raised:
        download(_a_connection())

    message = str(raised.value)
    assert "have to be accepted" in message
    assert "https://huggingface.co/somebody/gated-model" in message
    assert "HF_TOKEN" in message
    assert "401" not in message, "no status code reaches a reader"
    assert "Request ID" not in message
    assert "Client Error" not in message


def test_reading_a_size_behind_the_gate_gives_the_same_remedy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The other call that reaches the hub, and the same answer.

    A gate is on the files rather than on the listing, so this is unreachable for
    a merely gated repository and is the private-repository path. It is asserted
    because the two call sites translate separately, and one of them having the
    sentence is what makes the other's absence invisible.
    """
    monkeypatch.setattr(weights_module, "imported", lambda name: _refusing(GATED))
    with pytest.raises(LocalInferenceUnavailable) as raised:
        weights_module.measure("somebody/gated-model", "abc123")

    assert "have to be accepted" in str(raised.value)
    assert "Request ID" not in str(raised.value)


def test_a_repository_that_is_not_there_is_not_reported_as_a_licence_to_accept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The discrimination the whole translation turns on.

    A gated repository and a mistyped one both answer **401** to an
    unauthenticated caller, so a branch on the status code would send somebody
    whose model id has a typo to a page that does not exist, to ask for access to
    a model nobody publishes. Only the exception's class separates them, and this
    is the case that proves the class is what is being read.
    """
    missing = _HubErrors.RepositoryNotFoundError("401 Client Error. Repository Not Found")
    monkeypatch.setattr(weights_module, "imported", lambda name: _refusing(missing))
    with pytest.raises(ModelNotFound) as raised:
        download(_a_connection())

    # Its own error, not "the extra is not installed": nothing here is missing.
    assert not isinstance(raised.value, LocalInferenceUnavailable)
    message = str(raised.value)
    assert "no model 'somebody/gated-model' at revision 'abc123'" in message
    assert "have to be accepted" not in message
    assert "401" not in message


def test_a_client_too_old_to_name_the_error_still_reports_the_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The floor is a floor rather than a pin, so the class may not be there.

    An installation predating the name answers with the general translation, which
    is what every release did before this one. Looking the class up defensively is
    what keeps that a degraded message rather than an ``AttributeError`` raised
    while handling the original failure.
    """

    class OldHub:
        @staticmethod
        def snapshot_download(**_: object) -> str:
            raise OSError("something went wrong")

    monkeypatch.setattr(weights_module, "imported", lambda name: OldHub)
    with pytest.raises(LocalInferenceUnavailable) as raised:
        download(_a_connection())
    assert "could not fetch somebody/gated-model at abc123" in str(raised.value)


def test_the_download_answers_with_the_snapshot_the_library_resolved(
    monkeypatch: pytest.MonkeyPatch, hub_cache: Path
) -> None:
    """The library creates and owns the cache layout; nothing is made beside it."""
    hub = _RecordingHub()
    monkeypatch.setattr(weights_module, "imported", lambda name: hub)
    made = InferenceConnection(
        name="local-gd",
        connection_type=ConnectionType.LOCAL,
        model_id="some/model",
        model_revision="abc123",
        device="cpu",
        precision="fp32",
    )
    assert download(made) == hub_cache / "snapshot"
    assert hub.caches == [str(hub_cache)]


_PINNED = "de431c4043854a71d8101e17995dfe596bf101a5"


class _DigestingHub:
    """A hub whose snapshot arrives and whose listing digests two files."""

    lfs_sha = "ab" * 32
    config_oid = "cd" * 20
    fail: Exception | None = None

    @staticmethod
    def snapshot_download(*, cache_dir: str, **_: object) -> str:
        return str(Path(cache_dir) / "snapshot")

    @staticmethod
    def try_to_load_from_cache(**_: object) -> None:
        return None

    @classmethod
    def model_info(cls, model_id: str, *, revision: str, files_metadata: bool = False) -> object:
        if cls.fail is not None:
            raise cls.fail
        assert files_metadata
        weights = type("S", (), {"rfilename": "model.safetensors", "lfs": {"sha256": cls.lfs_sha}})
        config = type("S", (), {"rfilename": "config.json", "lfs": None, "blob_id": cls.config_oid})
        return type("I", (), {"sha": revision, "siblings": [weights, config]})()


def _pinned() -> InferenceConnection:
    return InferenceConnection(
        name="local-pinned",
        connection_type=ConnectionType.LOCAL,
        model_id="acme/sam",
        model_revision=_PINNED,
        device="cpu",
        precision="fp32",
    )


def test_a_download_records_the_published_digests_outside_the_hub_cache(
    monkeypatch: pytest.MonkeyPatch, hub_cache: Path
) -> None:
    monkeypatch.setattr(weights_module, "imported", lambda name: _DigestingHub)
    download(_pinned())

    records = digest_records_dir()
    assert not records.is_relative_to(hub_cache)
    record = recorded_digests(records, "acme/sam", _PINNED)
    assert record is not None
    assert record.commit == _PINNED
    assert {(d.path, d.digest, d.value) for d in record.files} == {
        ("model.safetensors", Digest.SHA256, _DigestingHub.lfs_sha),
        ("config.json", Digest.GIT_OID, _DigestingHub.config_oid),
    }


def test_a_download_whose_digests_cannot_be_read_still_succeeds(
    monkeypatch: pytest.MonkeyPatch, hub_cache: Path
) -> None:
    monkeypatch.setattr(_DigestingHub, "fail", RuntimeError("listing unavailable"))
    monkeypatch.setattr(weights_module, "imported", lambda name: _DigestingHub)
    assert download(_pinned()) == hub_cache / "snapshot"
    assert recorded_digests(digest_records_dir(), "acme/sam", _PINNED) is None


# --- the backfill -------------------------------------------------------------
#
# Every row written before a connection recorded what kind of model it holds has
# to acquire one somewhere, and a migration cannot do it: the answer is in a
# model config in the Hub cache, and the kernel — where migrations run — is
# forbidden from reaching one. So it happens here, on the read path, and these
# are the bounds that make that defensible.


class _Resolver:
    """A stand-in for reading a config, counting how often it is asked."""

    def __init__(self, answer: str | Exception = "sam2") -> None:
        self.answer = answer
        self.calls = 0

    def __call__(self, *_: object, **__: object) -> str:
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_a_set_up_row_with_no_family_acquires_one_and_keeps_it(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The backfill itself, and the bound that makes it cost once."""
    made = a_local(connections)
    _set_up_without_looking(workspace, connections, made.id, monkeypatch)

    resolver = _Resolver("sam2")
    monkeypatch.setattr(weights_module, "family_of", resolver)
    (resolved,) = with_families(workspace, [connections.get(made.id)])
    assert resolved.model_family == "sam2"
    assert connections.get(made.id).model_family == "sam2"
    assert resolver.calls == 1

    # Read again: the row has an answer, so nothing looks a second time.
    with_families(workspace, [connections.get(made.id)])
    assert resolver.calls == 1


def test_a_config_that_declared_nothing_is_recorded_and_not_asked_again(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The empty string is a finding, which is why it is worth storing.

    Folding it into NULL would make every read of that connection re-open a
    config that has already answered — for the life of the workspace.
    """
    made = a_local(connections)
    _set_up_without_looking(workspace, connections, made.id, monkeypatch)

    resolver = _Resolver("")
    monkeypatch.setattr(weights_module, "family_of", resolver)
    with_families(workspace, [connections.get(made.id)])
    assert connections.get(made.id).model_family == ""

    with_families(workspace, [connections.get(made.id)])
    assert resolver.calls == 1


def test_a_build_that_cannot_look_records_nothing(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A build without the optional runtime has not looked, and must not say it did.

    Recording the empty string here would put "this model declares nothing" on
    the row on the strength of never having checked — and a machine that later
    installs the runtime would go on believing it, because a row with an answer
    is never asked again.
    """
    made = a_local(connections)
    _set_up_without_looking(workspace, connections, made.id, monkeypatch)

    monkeypatch.setattr(
        weights_module, "family_of", _Resolver(LocalInferenceUnavailable("no runtime"))
    )
    (resolved,) = with_families(workspace, [connections.get(made.id)])
    assert resolved.model_family is None
    assert connections.get(made.id).model_family is None


def test_nothing_that_has_no_config_here_is_ever_asked(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An http connection keeps its model elsewhere; an unfetched one has no files.

    Both would send the resolver looking for a config that cannot be there, and
    the empty string it came back with would be recorded as a finding about a
    model nobody has ever read.
    """
    resolver = _Resolver("sam2")
    monkeypatch.setattr(weights_module, "family_of", resolver)
    rows = [an_http(connections), a_local(connections)]

    assert [one.model_family for one in with_families(workspace, rows)] == [None, None]
    assert resolver.calls == 0


def _set_up_without_looking(
    workspace: WorkspaceService,
    connections: InferenceConnectionService,
    connection_id: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reach `ready` with nothing recorded about what kind of model it holds.

    The state the backfill exists for, produced the way a shipped build produces
    it. Two things reach it: a migration, over a row that predates the column,
    and a machine without the optional runtime, which downloads successfully and
    records that it could not look. The second is the one a test can drive, and
    it lands on the same row.

    Not an edit. Pointing a connection at a different model does clear the
    family, but it now clears the setup state with it — the weights on disk
    belong to the model it no longer names — so an edited row is `not_set_up`
    and the backfill correctly never looks at it.
    """
    monkeypatch.setattr(
        weights_module, "family_of", _Resolver(LocalInferenceUnavailable("no runtime"))
    )
    fetch_weights(workspace, connection_id)
    settled = connections.get(connection_id)
    assert settled.setup_state is ConnectionSetupState.READY
    assert settled.model_family is None


def test_a_row_naming_a_missing_provider_does_not_break_the_listing(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One bad row costs that row and nothing else.

    `with_families` runs over a whole listing, so the refusal the download path
    raises for a missing driver is swallowed here: the orphan is returned as it
    was, never asked for a config, and its neighbours still resolve.
    """
    _installed(monkeypatch)
    orphan = a_local(connections, "orphan", provider_id="ghost")
    connections.record_weights_ready(orphan.id)
    plain = a_local(connections, "plain")
    connections.record_weights_ready(plain.id)

    resolver = _Resolver("sam2")
    monkeypatch.setattr(weights_module, "family_of", resolver)
    resolved = with_families(workspace, [connections.get(orphan.id), connections.get(plain.id)])

    assert [one.model_family for one in resolved] == [None, "sam2"]
    assert connections.get(orphan.id).model_family is None
    assert resolver.calls == 1


# --- how far it has got -------------------------------------------------------


def test_the_progress_is_bytes_and_starts_before_the_first_one(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    """Zero of the total, immediately, then whatever the transfer reports.

    The leading report is not decoration. A row that said nothing until the first
    sample landed would look queued for as long as that took, next to a button
    somebody had just pressed.
    """
    said: list[tuple[int, int | None]] = []

    fetch_weights(workspace, a_local(connections).id, on_bytes=lambda *pair: said.append(pair))

    assert said == [
        (0, FETCHED_BYTES),
        (FETCHED_BYTES // 2, FETCHED_BYTES),
        (FETCHED_BYTES, FETCHED_BYTES),
    ]


def test_a_finished_transfer_reports_the_whole_of_it(
    connections: InferenceConnectionService, workspace: WorkspaceService, fetched: list
) -> None:
    """A sample cannot say this, and a bar left short beside a finished job reads
    as a stall: the last sample landed up to an interval before the end, and a
    snapshot sharing a blob between two files sits permanently under its total."""
    said: list[tuple[int, int | None]] = []

    fetch_weights(workspace, a_local(connections).id, on_bytes=lambda *pair: said.append(pair))

    assert said[-1] == (FETCHED_BYTES, FETCHED_BYTES)


def test_a_size_that_cannot_be_read_does_not_stop_the_download(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sizing reaches the hub's listing and the transfer reaches its files.

    The two fail independently, so a metadata call that dies must not cancel a
    download that would have run. `None` travels instead, which is what a bar
    renders as indeterminate — and the number that *is* knowable, how far the
    transfer has got, is still reported.
    """

    def _no_size(model_id: str, model_revision: str) -> Any:
        raise LocalInferenceUnavailable("the hub could not be reached")

    monkeypatch.setattr(weights_module, "download_size", _no_size)
    said: list[tuple[int, int | None]] = []
    made = a_local(connections)

    ready = fetch_weights(workspace, made.id, on_bytes=lambda *pair: said.append(pair))

    assert ready.setup_state is ConnectionSetupState.READY
    assert [total for _, total in said] == [None, None]
    assert said[-1][0] == FETCHED_BYTES // 2


def test_a_sample_above_the_total_is_held_at_it(
    connections: InferenceConnectionService,
    workspace: WorkspaceService,
    fetched: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The two numbers are measured and published respectively, so they can
    disagree — and the way that shows is a bar filling past its own end."""

    def _overshoots(connection: Any, *, on_bytes: Any = None) -> Path:
        on_bytes(FETCHED_BYTES * 2)
        return Path("snapshot")

    monkeypatch.setattr(weights_module, "download", _overshoots)
    monkeypatch.setattr(weights_module, "require", lambda: None)
    said: list[tuple[int, int | None]] = []

    fetch_weights(workspace, a_local(connections).id, on_bytes=lambda *pair: said.append(pair))

    assert max(done for done, _ in said) == FETCHED_BYTES


# --- what a transfer in flight looks like on the disk -------------------------


def test_bytes_on_disk_counts_the_blobs_a_transfer_is_filling(tmp_path: Path) -> None:
    """Including `.incomplete`, which is the whole reason this is measured here.

    `scan_cache_dir`'s own `size_on_disk` counts only blobs a snapshot already
    points at, so it reads zero for the entire duration of a first download —
    which is exactly the window a progress bar exists for.
    """
    require_local_inference()
    cache = tmp_path / "hub"
    blobs = cache / "models--some--model" / "blobs"
    blobs.mkdir(parents=True)
    (cache / "models--some--model" / "snapshots" / "abc123").mkdir(parents=True)
    (blobs / "already-here").write_bytes(b"x" * 400)
    (blobs / "still-arriving.incomplete").write_bytes(b"y" * 600)

    assert weights_module._bytes_on_disk("some/model", cache_dir=cache) == 1000


def test_bytes_on_disk_is_zero_for_a_cache_that_is_not_there_yet(tmp_path: Path) -> None:
    """A sample that cannot be taken is a bar that does not move for a second.

    Never an exception: losing a download to a failed directory read would be
    trading the work for the commentary on it.
    """
    require_local_inference()
    assert weights_module._bytes_on_disk("some/model", cache_dir=tmp_path / "nothing") == 0


def test_the_sampler_does_nothing_when_nobody_asked(tmp_path: Path) -> None:
    """No thread, no walk, no cost, for the caller that wants no progress."""
    with weights_module._watching_bytes("some/model", cache_dir=tmp_path, on_bytes=None):
        pass


def test_the_sampler_reports_the_cache_growing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The mechanism itself: a thread that measures while the transfer blocks.

    `snapshot_download` is one blocking call that reports nothing a caller can
    use, so the only honest source is the disk — and the only way to read it
    during a transfer is beside one.
    """
    require_local_inference()
    monkeypatch.setattr(weights_module, "SAMPLE_INTERVAL_S", 0.02)
    cache = tmp_path / "hub"
    blobs = cache / "models--some--model" / "blobs"
    blobs.mkdir(parents=True)
    (cache / "models--some--model" / "snapshots" / "abc123").mkdir(parents=True)
    said: list[int] = []

    with weights_module._watching_bytes("some/model", cache_dir=cache, on_bytes=said.append):
        for step in range(1, 4):
            (blobs / f"part-{step}.incomplete").write_bytes(b"x" * 100)
            time.sleep(0.08)

    assert said, "the sampler reported nothing at all"
    assert said == sorted(said), f"progress went backwards: {said}"
    assert said[-1] == 300


def test_the_sampler_never_moves_backwards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A transfer that retries re-reads bytes it already had, and a purge between
    attempts shrinks the cache. Either way a bar that fell back would read as a
    defect in the product rather than as a property of the network."""
    require_local_inference()
    monkeypatch.setattr(weights_module, "SAMPLE_INTERVAL_S", 0.02)
    cache = tmp_path / "hub"
    blobs = cache / "models--some--model" / "blobs"
    blobs.mkdir(parents=True)
    (cache / "models--some--model" / "snapshots" / "abc123").mkdir(parents=True)
    said: list[int] = []

    with weights_module._watching_bytes("some/model", cache_dir=cache, on_bytes=said.append):
        (blobs / "big.incomplete").write_bytes(b"x" * 500)
        time.sleep(0.08)
        (blobs / "big.incomplete").unlink()
        time.sleep(0.08)

    assert said and max(said) == 500
    assert said == sorted(said), f"progress went backwards: {said}"


def test_bytes_the_cache_already_held_are_not_counted_as_transferred(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cache hit is no transfer, so a bar over one must not read as a full download."""
    require_local_inference()
    monkeypatch.setattr(weights_module, "SAMPLE_INTERVAL_S", 0.02)
    cache = tmp_path / "hub"
    blobs = cache / "models--some--model" / "blobs"
    blobs.mkdir(parents=True)
    (cache / "models--some--model" / "snapshots" / "abc123").mkdir(parents=True)
    (blobs / "held").write_bytes(b"x" * 500)
    said: list[int] = []

    with weights_module._watching_bytes("some/model", cache_dir=cache, on_bytes=said.append):
        time.sleep(0.06)
        (blobs / "arriving.incomplete").write_bytes(b"x" * 120)
        time.sleep(0.06)

    assert said and said[0] == 0
    assert max(said) == 120


def test_hub_without_attached_errors_still_classifies_a_missing_model(monkeypatch):
    package = ModuleType("fakehub")
    errors = ModuleType("fakehub.errors")
    errors.RepositoryNotFoundError = _HubErrors.RepositoryNotFoundError
    errors.GatedRepoError = _HubErrors.GatedRepoError
    monkeypatch.setitem(sys.modules, "fakehub", package)
    monkeypatch.setitem(sys.modules, "fakehub.errors", errors)
    missing = _HubErrors.RepositoryNotFoundError("404 Client Error. (Request ID: Root=1)")
    assert _model_missing(package, missing)
    assert not _model_missing(package, ValueError("x"))
