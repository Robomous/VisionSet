"""The runtime compatibility layer: tiers, refusals, and that a refusal touches nothing.

Every profile here is injected, so each tier and platform is exercised on a
machine that has only one of them.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tests.fixtures.runtime_profiles import (
    LEGACY_VERSIONS,
    MODERN_VERSIONS,
    profile,
)

from visionset.inference import _extra, fetch_weights, provider_for, runtime
from visionset.inference import providers as providers_module
from visionset.inference import weights as weights_module
from visionset.inference.runtime import RuntimeProfile
from visionset.kernel.domain import ConnectionSetupState, ConnectionType
from visionset.kernel.error_codes import error_code, error_detail
from visionset.kernel.errors import (
    BrokenRuntimeDependency,
    InferenceDeviceUnavailable,
    InferenceSecurityRestricted,
    LocalInferenceUnavailable,
    UnsupportedModelRuntime,
    UnsupportedPlatform,
    UnsupportedRuntimeVersion,
)
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

INTEL_SAMPLE = (
    "Local inference for this model is not supported on macOS Intel (x86_64) with the "
    "installed runtime. Use an Apple Silicon Mac or a Linux or Windows PC with an NVIDIA "
    "CUDA-compatible GPU, or select a supported model or inference runtime."
)


@pytest.fixture(autouse=True)
def _fresh_profile() -> Iterator[None]:
    runtime.reset()
    yield
    runtime.reset()


# --- tiers ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("system", "machine", "label"),
    [
        ("Linux", "x86_64", "Linux (x86_64)"),
        ("Linux", "aarch64", "Linux (aarch64)"),
        ("Darwin", "arm64", "macOS on Apple Silicon (arm64)"),
        ("Windows", "AMD64", "Windows (x86_64)"),
    ],
)
def test_a_modern_runtime_on_a_published_platform_is_runnable(
    system: str, machine: str, label: str
) -> None:
    found = profile(system, machine)
    assert (found.tier, found.runnable, found.reasons) == ("modern", True, ())
    assert found.label == label
    assert runtime.decide(family="sam2_video", profile=found).supported


def test_the_intel_mac_legacy_runtime_is_recognised_and_refused_on_security_grounds() -> None:
    found = profile("Darwin", "x86_64", versions=LEGACY_VERSIONS)
    assert (found.tier, found.runnable) == ("legacy", False)
    decision = runtime.decide(family="sam", profile=found)
    assert decision.code == "INFERENCE_SECURITY_RESTRICTED"
    assert decision.reason is not None
    assert "CVE-2025-32434" in decision.reason
    assert "safetensors" in decision.reason
    assert "macOS Intel (x86_64)" in decision.reason


@pytest.mark.parametrize("family", ["sam", "sam2_video", "grounding-dino", "sam3_video", "x"])
def test_every_family_is_refused_on_the_legacy_runtime(family: str) -> None:
    found = profile("Darwin", "x86_64", versions=LEGACY_VERSIONS)
    with pytest.raises(InferenceSecurityRestricted):
        runtime.assess(family=family, profile=found)


def test_any_torch_older_than_2_6_is_refused_on_security_grounds_on_any_platform() -> None:
    found = profile("Linux", "x86_64", versions={**MODERN_VERSIONS, "torch": "2.4.1"})
    assert found.tier == "unsupported"
    with pytest.raises(InferenceSecurityRestricted, match="CVE-2025-32434"):
        runtime.assess(profile=found)


def test_an_intel_mac_with_nothing_installed_gets_the_issue_wording() -> None:
    found = profile("Darwin", "x86_64", versions={})
    assert found.tier == "absent"
    with pytest.raises(UnsupportedPlatform) as refused:
        runtime.assess(profile=found)
    assert str(refused.value) == INTEL_SAMPLE


def test_rosetta_is_profiled_by_the_interpreter_and_named() -> None:
    found = profile("Darwin", "x86_64", versions={}, translated=True)
    assert found.machine == "x86_64"
    assert found.label == "macOS Intel (x86_64) under Rosetta"
    with pytest.raises(UnsupportedPlatform, match="native arm64 Python"):
        runtime.assess(profile=found)


@pytest.mark.parametrize(
    ("system", "machine", "implementation"),
    [("Linux", "armv7l", "CPython"), ("FreeBSD", "amd64", "CPython"), ("Linux", "x86_64", "PyPy")],
)
def test_an_unpublished_platform_without_a_runtime_is_refused_as_a_platform(
    system: str, machine: str, implementation: str
) -> None:
    found = profile(system, machine, implementation=implementation, versions={})
    with pytest.raises(UnsupportedPlatform, match="no supported inference runtime"):
        runtime.assess(profile=found)


def test_a_published_platform_without_a_runtime_gets_the_install_command() -> None:
    with pytest.raises(LocalInferenceUnavailable, match="pip install --upgrade visionset"):
        runtime.assess(profile=profile(versions={}))


def test_new_torch_with_old_transformers_is_an_unsupported_combination() -> None:
    found = profile(versions={**MODERN_VERSIONS, "transformers": "4.57.6"})
    with pytest.raises(UnsupportedRuntimeVersion, match="transformers 4.57.6"):
        runtime.assess(profile=found)


@pytest.mark.parametrize(
    "versions",
    [
        {**MODERN_VERSIONS, "transformers": None},
        {**MODERN_VERSIONS, "safetensors": None},
        {**MODERN_VERSIONS, "numpy": "not-a-version"},
    ],
)
def test_a_partial_or_unreadable_runtime_is_broken(versions: dict[str, str | None]) -> None:
    with pytest.raises(BrokenRuntimeDependency):
        runtime.assess(profile=profile(versions=versions))


def test_an_installed_module_that_will_not_import_is_broken() -> None:
    refusal = runtime.import_refusal("torch", ImportError("libc10.so"))
    assert isinstance(refusal, BrokenRuntimeDependency)


def test_a_capability_the_family_does_not_answer_is_an_unsupported_model_runtime() -> None:
    with pytest.raises(UnsupportedModelRuntime, match="text_detect"):
        runtime.assess(family="sam2_video", capability="text_detect", profile=profile())


@pytest.mark.parametrize("device", ["cuda:1", "mps"])
def test_an_absent_device_is_refused_and_never_moved_to_the_cpu(device: str) -> None:
    with pytest.raises(InferenceDeviceUnavailable, match="does not fall back") as refused:
        runtime.assess(device=device, profile=profile(devices=("cpu", "cuda")))
    assert refused.value.details is not None
    assert refused.value.details["device"] == device


def test_a_present_device_and_the_cpu_are_admitted() -> None:
    offered = profile(devices=("cpu", "cuda", "cuda:1"))
    for device in ("cpu", "cuda", "cuda:0", "cuda:1"):
        assert runtime.decide(device=device, profile=offered).supported


def test_a_refusal_carries_structured_details_on_every_surface_shape() -> None:
    found = profile("Darwin", "x86_64", versions=LEGACY_VERSIONS)
    decision = runtime.decide(
        family="sam", capability="point_suggest", model_id="m/x", revision="r1", profile=found
    )
    assert decision.refusal is not None
    detail = error_detail(decision.refusal)
    assert detail is not None
    json.dumps(detail)
    assert error_code(decision.refusal) == "INFERENCE_SECURITY_RESTRICTED"
    assert {
        "platform": "darwin",
        "architecture": "x86_64",
        "model": "m/x",
        "revision": "r1",
        "task": "point_suggest",
        "reason": "torch_older_than_2_6",
    }.items() <= detail.items()
    assert detail["runtime"] == {"tier": "legacy", "versions": dict(LEGACY_VERSIONS)}
    assert detail["recommended_environments"]
    assert detail["alternatives"]


def test_the_profile_reads_metadata_without_importing_the_runtime() -> None:
    import subprocess
    import sys

    probe = (
        "import sys\n"
        "from visionset.inference import runtime\n"
        "runtime.current()\n"
        "assert 'torch' not in sys.modules and 'transformers' not in sys.modules\n"
    )
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_the_profile_is_cached_per_process_until_reset() -> None:
    assert runtime.current() is runtime.current()
    first = runtime.current()
    runtime.reset()
    assert runtime.current() is not first


def test_require_is_the_tier_decision(legacy_runtime: RuntimeProfile) -> None:
    with pytest.raises(InferenceSecurityRestricted):
        _extra.require()


# --- a refusal touches nothing -------------------------------------------------


@pytest.fixture()
def workspace(tmp_path: Path) -> Iterator[WorkspaceService]:
    made = WorkspaceService.init(tmp_path / "ws", name="runtime")
    try:
        yield made
    finally:
        made.close()


def _never(*_: Any, **__: Any) -> Any:
    raise AssertionError("reached past the runtime refusal")


def test_a_refused_runtime_downloads_nothing_and_leaves_the_connection_unset(
    workspace: WorkspaceService,
    monkeypatch: pytest.MonkeyPatch,
    legacy_runtime: RuntimeProfile,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(weights_module, "weights_source_for", _never)
    monkeypatch.setattr(weights_module, "imported", _never)
    connections = InferenceConnectionService(workspace)
    made = connections.create(
        "seg",
        connection_type=ConnectionType.LOCAL,
        model_id="facebook/sam2.1-hiera-tiny",
        model_revision="de431c4043854a71d8101e17995dfe596bf101a5",
        device="cpu",
        precision="fp32",
    )
    with pytest.raises(InferenceSecurityRestricted):
        fetch_weights(workspace, made.id)
    assert connections.get(made.id).setup_state is ConnectionSetupState.NOT_SET_UP


def test_a_refused_runtime_resolves_no_model(
    workspace: WorkspaceService,
    monkeypatch: pytest.MonkeyPatch,
    legacy_runtime: RuntimeProfile,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(providers_module, "family_of", _never)
    connections = InferenceConnectionService(workspace)
    made = connections.create(
        "seg",
        connection_type=ConnectionType.LOCAL,
        model_id="some/segmenter",
        model_revision="abc123",
        device="cpu",
        precision="fp32",
    )
    ready = connections.record_weights_ready(made.id)
    with pytest.raises(InferenceSecurityRestricted):
        provider_for(ready, workspace_root=tmp_path)


def test_an_absent_device_is_refused_before_a_model_is_built(
    workspace: WorkspaceService, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runtime.install(profile(devices=("cpu",)))
    monkeypatch.setattr(providers_module, "family_of", lambda *_, **__: "sam2_video")
    monkeypatch.setattr(providers_module, "driver_for", _never)
    connections = InferenceConnectionService(workspace)
    made = connections.create(
        "seg",
        connection_type=ConnectionType.LOCAL,
        model_id="some/segmenter",
        model_revision="abc123",
        device="cuda",
        precision="fp32",
    )
    ready = connections.record_weights_ready(made.id)
    with pytest.raises(InferenceDeviceUnavailable, match="'seg'"):
        provider_for(ready, workspace_root=tmp_path)


def test_a_remote_driver_is_always_supported_in_the_catalog() -> None:
    found = profile("Darwin", "x86_64", versions={})
    assert runtime.catalog_decision("http", "point_suggest", profile=found).supported
    assert not runtime.catalog_decision("sam", "sam", profile=found).supported


def test_the_device_probe_reads_the_array_library_it_is_handed() -> None:
    torch = SimpleNamespace(
        cuda=SimpleNamespace(is_available=lambda: True, device_count=lambda: 2),
        backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda: False)),
    )
    assert runtime.offered(torch) == ("cpu", "cuda", "cuda:1")


def _fake_torch(version: str) -> SimpleNamespace:
    return SimpleNamespace(
        __version__=version,
        cuda=SimpleNamespace(is_available=lambda: False, device_count=lambda: 0),
        backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda: False)),
    )


def test_an_older_torch_shadowing_the_installed_one_is_refused_on_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime.install(profile(devices=None))
    try:
        monkeypatch.setattr(_extra, "import_module", lambda name: _fake_torch("2.2.2"))
        with pytest.raises(InferenceSecurityRestricted, match="torch 2.2.2"):
            _extra.imported("torch")
    finally:
        runtime.reset()


def test_the_matching_torch_imports_as_it_always_did(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime.install(profile(devices=None))
    try:
        fake = _fake_torch(MODERN_VERSIONS["torch"])
        monkeypatch.setattr(_extra, "import_module", lambda name: fake)
        assert _extra.imported("torch") is fake
    finally:
        runtime.reset()


def test_a_device_probe_re_tiers_on_the_torch_that_loaded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime.install(profile(devices=None))
    try:
        monkeypatch.setattr(runtime, "import_module", lambda name: _fake_torch("2.4.1"))
        probed = runtime.current(devices=True)
        assert not probed.runnable
        assert probed.version_of("torch") == "2.4.1"
        assert probed.reasons[0].code == "INFERENCE_SECURITY_RESTRICTED"
    finally:
        runtime.reset()


def test_the_device_probe_runs_outside_the_profile_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    held: list[bool] = []

    def _import(name: str) -> SimpleNamespace:
        held.append(runtime._lock.locked())
        return _fake_torch(MODERN_VERSIONS["torch"])

    runtime.install(profile(devices=None))
    try:
        monkeypatch.setattr(runtime, "import_module", _import)
        assert runtime.current(devices=True).devices == ("cpu",)
        assert held == [False]
    finally:
        runtime.reset()


def test_a_provider_listing_never_probes_devices(monkeypatch: pytest.MonkeyPatch) -> None:
    def _refuse(name: str) -> None:
        raise AssertionError(f"a listing imported {name}")

    runtime.install(profile(devices=None))
    try:
        monkeypatch.setattr(runtime, "import_module", _refuse)
        assert runtime.listed().devices is None
    finally:
        runtime.reset()
