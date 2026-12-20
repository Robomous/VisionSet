"""Resolution and residency: which adapter answers, and how often one is built.

The refusals here are the ones a caller can act on, and each names what to do.
The pool is what makes the embedding cache inside a provider worth anything —
a provider rebuilt per request carries an empty cache into every click.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from visionset.inference import providers as providers_module
from visionset.inference.http_provider import (
    HTTP_FAMILIES,
    HTTP_PROVIDER_ID,
    RemoteDetector,
    RemoteSegmenter,
)
from visionset.inference.providers import ProviderPool, driver_for, provider_for, resident
from visionset.inference.registry import families_served, registered, serving
from visionset.inference.sam_provider import LocalSamProvider
from visionset.inference.transformers_provider import LocalTransformersProvider
from visionset.kernel.domain import (
    ConnectionType,
    CuratedModel,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    ServedFamily,
)
from visionset.kernel.errors import (
    InferenceConnectionNotRunnable,
    InferenceConnectionNotSetUp,
    LocalInferenceUnavailable,
)
from visionset.kernel.ports import Provider
from visionset.kernel.services import InferenceConnectionService, WorkspaceService


@pytest.fixture()
def workspace(tmp_path: Path) -> Iterator[WorkspaceService]:
    made = WorkspaceService.init(tmp_path / "ws", name="providers")
    try:
        yield made
    finally:
        made.close()


@pytest.fixture()
def connections(workspace: WorkspaceService) -> InferenceConnectionService:
    return InferenceConnectionService(workspace)


def a_local(
    connections: InferenceConnectionService,
    name: str = "seg",
    *,
    ready: bool = True,
    provider_id: str | None = None,
) -> InferenceConnection:
    made = connections.create(
        name,
        connection_type=ConnectionType.LOCAL,
        model_id="some/segmenter",
        model_revision="abc123",
        device="cpu",
        precision="fp32",
        provider_id=provider_id,
    )
    return connections.record_weights_ready(made.id) if ready else made


def an_http(connections: InferenceConnectionService) -> InferenceConnection:
    return connections.create(
        "hosted",
        connection_type=ConnectionType.HTTP,
        model_id="some/model",
        model_revision="v1",
        endpoint_url="https://example.invalid/predict",
    )


def no_extra_needed(monkeypatch: pytest.MonkeyPatch, family: str) -> None:
    """Pretend the optional runtime is installed and declares that family."""
    monkeypatch.setattr(providers_module, "require", lambda: None)
    monkeypatch.setattr(providers_module, "admit", lambda *_, **__: None)
    monkeypatch.setattr(providers_module, "family_of", lambda *_, **__: family)


def test_the_recorded_runtime_is_the_row_s_driver_and_never_a_resolved_one(
    connections: InferenceConnectionService,
) -> None:
    hosted = an_http(connections)
    assert [
        a_local(connections, "sam", provider_id="sam").recorded_runtime,
        a_local(connections, "unrecorded").recorded_runtime,
        hosted.recorded_runtime,
        hosted.model_copy(update={"provider_id": "remote-sam"}).recorded_runtime,
    ] == ["sam", None, HTTP_PROVIDER_ID, "remote-sam"]


# --- refusals -----------------------------------------------------------------


def test_a_connection_without_weights_is_told_which_action_fixes_it(
    connections: InferenceConnectionService, tmp_path: Path
) -> None:
    connection = a_local(connections, ready=False)
    with pytest.raises(InferenceConnectionNotSetUp, match="download_weights"):
        provider_for(connection, workspace_root=tmp_path)


def test_an_http_connection_nobody_asked_is_told_which_action_fixes_it(
    connections: InferenceConnectionService, tmp_path: Path
) -> None:
    with pytest.raises(InferenceConnectionNotSetUp, match="test_endpoint"):
        provider_for(an_http(connections), workspace_root=tmp_path)


def test_an_http_connection_that_declared_resolves_to_the_http_driver(
    connections: InferenceConnectionService, tmp_path: Path
) -> None:
    made = an_http(connections)
    declared = connections.record_endpoint_answer(
        made.id, model_family="point_suggest", provider_id="http"
    )
    runner = provider_for(declared, workspace_root=tmp_path)
    assert isinstance(runner, RemoteSegmenter)


def test_an_http_connection_recording_no_driver_is_served_by_the_built_in_one(
    connections: InferenceConnectionService, tmp_path: Path
) -> None:
    made = an_http(connections)
    # A family recorded with no driver beside it, the way a row written by an
    # older build looks: the family was read, the provider column did not exist.
    redeclared = connections.record_weights_ready(made.id, model_family="text_detect")
    assert redeclared.provider_id is None
    assert isinstance(provider_for(redeclared, workspace_root=tmp_path), RemoteDetector)


def test_an_http_connection_declaring_a_family_its_driver_does_not_serve_is_refused(
    connections: InferenceConnectionService, tmp_path: Path
) -> None:
    made = an_http(connections)
    declared = connections.record_endpoint_answer(
        made.id, model_family="telepathy", provider_id="http"
    )
    with pytest.raises(InferenceConnectionNotRunnable, match="telepathy"):
        provider_for(declared, workspace_root=tmp_path)


def test_an_http_connection_naming_a_driver_nobody_has_is_refused_by_name(
    connections: InferenceConnectionService, tmp_path: Path
) -> None:
    made = an_http(connections)
    declared = connections.record_endpoint_answer(
        made.id, model_family="point_suggest", provider_id="acme-hosted"
    )
    with pytest.raises(InferenceConnectionNotRunnable, match="acme-hosted"):
        provider_for(declared, workspace_root=tmp_path)


def test_a_missing_runtime_is_reported_after_the_connections_own_state(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Order matters: "your weights are not here" is fixable from where the caller stands."""

    def absent() -> None:
        raise LocalInferenceUnavailable('install it with: pip install "visionset[local-inference]"')

    monkeypatch.setattr(providers_module, "require", absent)
    with pytest.raises(LocalInferenceUnavailable, match="local-inference"):
        provider_for(a_local(connections), workspace_root=tmp_path)

    # ...and the not-set-up connection still gets its own answer rather than this one.
    with pytest.raises(InferenceConnectionNotSetUp):
        provider_for(a_local(connections, "other", ready=False), workspace_root=tmp_path)


# --- which family answers -----------------------------------------------------


def test_a_segmenter_config_resolves_to_the_point_prompt_adapter(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_extra_needed(monkeypatch, "sam2")
    assert isinstance(provider_for(a_local(connections), workspace_root=tmp_path), LocalSamProvider)


def test_the_video_variant_of_the_architecture_resolves_to_the_point_prompt_adapter(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The spelling the suggested default actually declares.

    The published SAM 2 checkpoints — the connection form's own pre-filled model
    among them — say ``sam2_video``. Reading that as a detector refused a click
    with a sentence about text prompts, which is not merely unhelpful: it
    describes some other model.
    """
    no_extra_needed(monkeypatch, "sam2_video")
    assert isinstance(provider_for(a_local(connections), workspace_root=tmp_path), LocalSamProvider)


def test_a_detector_config_resolves_to_the_text_prompt_adapter(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The older and more common case — and now a named family rather than the fallback."""
    no_extra_needed(monkeypatch, "grounding-dino")
    assert isinstance(
        provider_for(a_local(connections), workspace_root=tmp_path), LocalTransformersProvider
    )


def test_an_unknown_model_type_is_refused_rather_than_handed_to_a_family(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second half: a guess produces a message that lies about the model.

    The refusal names the type that was declared — so a reader can see what their
    config says — and lists what this build does run, which is the only thing
    they can act on.
    """
    no_extra_needed(monkeypatch, "totally-unknown-net")
    with pytest.raises(InferenceConnectionNotRunnable) as raised:
        provider_for(a_local(connections), workspace_root=tmp_path)

    message = str(raised.value)
    assert "totally-unknown-net" in message
    assert all(family in message for family in families_served(registered().providers))


def test_a_config_that_declares_no_type_is_refused_too(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The unreadable-config case reaches the same rule by the same route.

    ``family_of`` answers ``""`` when it cannot read a config, and ``""`` is not
    a family. Resolving it to one would pick an adapter by coin toss and report
    the loss as that adapter's prompt kind.
    """
    no_extra_needed(monkeypatch, "")
    with pytest.raises(InferenceConnectionNotRunnable) as raised:
        provider_for(a_local(connections), workspace_root=tmp_path)

    message = str(raised.value)
    assert "some/segmenter" in message
    assert all(family in message for family in families_served(registered().providers))


def test_an_unsupported_model_leaves_nothing_behind_for_the_next_request(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pool's rule holds for this refusal as it does for the others."""
    no_extra_needed(monkeypatch, "totally-unknown-net")
    pool = ProviderPool()
    with pytest.raises(InferenceConnectionNotRunnable):
        pool.get(a_local(connections), workspace_root=tmp_path)
    assert len(pool) == 0
    assert pool.builds == 0


# --- which driver answers, once one is recorded --------------------------------


POINT = ServedFamily(
    capability=ModelCapability.POINT_SUGGEST,
    produces=frozenset({GeometryType.POLYGON, GeometryType.BBOX}),
)
TEXT = ServedFamily(capability=ModelCapability.TEXT_DETECT, produces=frozenset({GeometryType.BBOX}))


class _Driver:
    """A provider built by hand, so a test needs no installed distribution."""

    def __init__(self, provider_id: str, families: Mapping[str, ServedFamily]) -> None:
        self.provider_id = provider_id
        self.families = families
        self.curated: tuple[CuratedModel, ...] = ()

    def build(self, connection: object, *, family: str, workspace_root: Path) -> object:
        raise NotImplementedError


def test_a_recorded_provider_wins_over_another_driver_serving_the_same_family(
    connections: InferenceConnectionService,
) -> None:
    """A recorded provider is an answer somebody gave, not one worked out.

    ``serving`` refuses a contested family outright, so a connection over these
    two drivers is resolvable at all only *because* one was recorded.
    """
    drivers: dict[str, Provider] = {
        "acme": _Driver("acme", {"sam2": POINT}),
        "zeta": _Driver("zeta", {"sam2": POINT}),
    }
    with pytest.raises(InferenceConnectionNotRunnable):
        serving(drivers, "sam2")

    connection = a_local(connections, provider_id="zeta")
    assert driver_for(connection, family="sam2", drivers=drivers) is drivers["zeta"]


def test_a_recorded_provider_nobody_installed_is_refused_naming_both_sides(
    connections: InferenceConnectionService,
) -> None:
    """Never a fallback to whoever else serves the family: that would run the
    connection through a driver nobody chose, and quietly."""
    drivers: dict[str, Provider] = {"acme": _Driver("acme", {"sam2": POINT})}
    connection = a_local(connections, provider_id="ghost")

    with pytest.raises(InferenceConnectionNotRunnable) as raised:
        driver_for(connection, family="sam2", drivers=drivers)

    message = str(raised.value)
    assert "ghost" in message
    assert "acme" in message


def test_a_recorded_provider_that_does_not_serve_the_declared_family_is_refused(
    connections: InferenceConnectionService,
) -> None:
    """Recording a driver does not retire the config's declaration: the family
    check is what still catches a connection pointed at the wrong kind of model."""
    drivers: dict[str, Provider] = {"acme": _Driver("acme", {"sam2": POINT})}
    connection = a_local(connections, provider_id="acme")

    with pytest.raises(InferenceConnectionNotRunnable) as raised:
        driver_for(connection, family="grounding-dino", drivers=drivers)

    message = str(raised.value)
    assert "acme" in message
    assert "grounding-dino" in message


def test_a_connection_recording_no_provider_still_resolves_by_family(
    connections: InferenceConnectionService,
) -> None:
    """Every row written before there was anywhere to record one."""
    drivers: dict[str, Provider] = {
        "acme": _Driver("acme", {"sam2": POINT}),
        "dino": _Driver("dino", {"grounding-dino": TEXT}),
    }
    assert driver_for(a_local(connections), family="sam2", drivers=drivers) is drivers["acme"]


# --- residency ----------------------------------------------------------------


def test_asking_twice_for_the_same_connection_builds_one_provider(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_extra_needed(monkeypatch, "sam2")
    connection = a_local(connections)
    pool = ProviderPool()

    first = pool.get(connection, workspace_root=tmp_path)
    second = pool.get(connection, workspace_root=tmp_path)

    assert first is second
    assert pool.builds == 1


def test_editing_a_connection_builds_a_new_provider(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Changing the model id, the device or the precision must not keep serving the old one."""
    no_extra_needed(monkeypatch, "sam2")
    connection = a_local(connections)
    pool = ProviderPool()
    pool.get(connection, workspace_root=tmp_path)

    edited = connections.update(connection.id, device="cuda")
    pool.get(edited, workspace_root=tmp_path)

    assert pool.builds == 2


def test_the_pool_is_bounded(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_extra_needed(monkeypatch, "sam2")
    pool = ProviderPool(capacity=1)
    pool.get(a_local(connections, "one"), workspace_root=tmp_path)
    pool.get(a_local(connections, "two"), workspace_root=tmp_path)
    assert len(pool) == 1


def test_a_refused_connection_leaves_nothing_behind_for_the_next_request(
    connections: InferenceConnectionService, tmp_path: Path
) -> None:
    pool = ProviderPool()
    with pytest.raises(InferenceConnectionNotSetUp):
        pool.get(a_local(connections, ready=False), workspace_root=tmp_path)
    assert len(pool) == 0
    assert pool.builds == 0


def test_the_process_wide_pool_is_one_object() -> None:
    assert resident() is resident()


# --- what the pool answers about a family, without building ------------------


def test_the_pool_answers_the_declaration_a_connection_resolves_to(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Through the same resolution that builds the runner — a recorded http
    connection resolves on its recorded capability, and that family's declaration
    is what comes back."""
    connection = connections.create(
        "remote",
        connection_type=ConnectionType.HTTP,
        model_id="acme/detector",
        model_revision="abc",
        endpoint_url="http://localhost:9",
    )
    connection = connections.record_endpoint_answer(
        connection.id, model_family="text_detect", provider_id=HTTP_PROVIDER_ID
    )
    pool = ProviderPool()
    declared = pool.served(connection, workspace_root=tmp_path)
    assert declared == HTTP_FAMILIES["text_detect"]
    assert pool.builds == 0


def test_a_recorded_provider_resolving_to_no_family_is_refused_not_keyerror(
    connections: InferenceConnectionService, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A recorded provider tolerates a family of ``""`` — ``driver_for``'s own
    check only fires when family is truthy — so a ready connection whose
    snapshot config went missing resolves to a family no driver declares, and
    ``served`` must refuse it rather than index ``driver.families[""]``."""
    no_extra_needed(monkeypatch, "")
    connection = a_local(connections, provider_id="sam")
    with pytest.raises(InferenceConnectionNotRunnable):
        ProviderPool().served(connection, workspace_root=tmp_path)


def test_no_inference_module_resolves_a_pool_by_truthiness() -> None:
    inference = Path(providers_module.__file__).parent
    offenders = [
        path.name
        for path in inference.glob("*.py")
        if "pool or resident()" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_a_supplied_empty_pool_is_not_replaced_by_the_resident_one() -> None:
    from visionset.inference.prelabel import pool_of

    empty = ProviderPool()

    assert pool_of(empty) is empty
    assert pool_of(None) is resident()
