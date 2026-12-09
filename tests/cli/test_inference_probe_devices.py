# usage: pytest tests/cli/test_inference_probe_devices.py
"""``inference providers --probe-devices``: opt-in device discovery, truthful on every outcome."""

from __future__ import annotations

import json
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from tests.cli._flow import runner
from tests.fixtures.runtime_profiles import LEGACY_VERSIONS, MODERN_VERSIONS, NO_RUNTIME, profile

from visionset.cli.main import app
from visionset.inference import runtime
from visionset.inference.runtime import (
    NO_ACCELERATOR,
    NOT_PROBED,
    PROBE_FAILED,
    PROBED,
    RUNTIME_NOT_INSTALLED,
    UNSUPPORTED_PLATFORM,
)


class _Torch(SimpleNamespace):
    """Hashable, because the MPS probe is cached on the library it is handed."""

    __hash__ = object.__hash__  # type: ignore[assignment]


def fake_torch(
    *,
    gpus: tuple[tuple[str, int], ...] = (),
    mps: bool = False,
    version: str = MODERN_VERSIONS["torch"],
) -> SimpleNamespace:
    def properties(index: int) -> SimpleNamespace:
        return SimpleNamespace(
            total_memory=gpus[index][1], uuid=f"00000000-0000-0000-0000-00000000000{index}"
        )

    return _Torch(
        __version__=version,
        cuda=SimpleNamespace(
            is_available=lambda: bool(gpus),
            device_count=lambda: len(gpus),
            get_device_name=lambda index: gpus[index][0],
            get_device_properties=properties,
        ),
        backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda: mps)),
        zeros=lambda *_, **__: SimpleNamespace(),
    )


def providers(*flags: str) -> Any:
    return runner.invoke(app, ["inference", "providers", *flags])


def runtime_of(result: Any) -> dict[str, Any]:
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)["runtime"]


@pytest.fixture()
def torch_stub(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    """Installs a modern, unprobed profile; the box holds the torch the probe will import."""
    box: list[Any] = [fake_torch()]
    runtime.install(profile(devices=None))
    monkeypatch.setattr(runtime, "import_module", lambda name: box[0])
    yield box
    runtime.reset()


def test_a_plain_listing_never_imports_the_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(name: str) -> None:
        raise AssertionError(f"a listing imported {name}")

    runtime.install(profile(devices=None))
    try:
        monkeypatch.setattr(runtime, "import_module", refuse)
        result = providers("--json")
        info = runtime_of(result)
        assert info["devices"] is None
        assert info["device_probe"] == {
            "status": NOT_PROBED,
            "cuda_visible_devices": None,
            "devices": [],
        }
        assert "--probe-devices" in providers().stderr
    finally:
        runtime.reset()


def test_two_cuda_gpus_are_listed_with_logical_ids_names_and_uuids(
    torch_stub: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "1,0")
    torch_stub[0] = fake_torch(gpus=(("GPU A", 8 * 2**30), ("GPU B", 16 * 2**30)))
    info = runtime_of(providers("--probe-devices", "--json"))
    assert info["devices"] == ["cpu", "cuda", "cuda:1"]
    probe = info["device_probe"]
    assert probe["status"] == PROBED
    assert probe["cuda_visible_devices"] == "1,0"
    first, second = probe["devices"][1:]
    assert (first["id"], first["index"], first["name"]) == ("cuda", 0, "GPU A")
    assert (second["id"], second["index"], second["name"], second["memory_bytes"]) == (
        "cuda:1",
        1,
        "GPU B",
        16 * 2**30,
    )
    assert second["uuid"] == "00000000-0000-0000-0000-000000000001"


def test_the_text_names_each_device_argument_and_the_readiness_caveat(
    torch_stub: list[Any],
) -> None:
    torch_stub[0] = fake_torch(gpus=(("GPU A", 2**30), ("GPU B", 2**30)), mps=True)
    err = providers("--probe-devices").stderr
    assert "devices: cpu, cuda, cuda:1, mps" in err
    assert "  cuda  (index 0; also cuda:0; GPU A; GPU-" in err
    assert "  cuda:1  (index 1; GPU B" in err
    assert "  mps" in err
    assert "not model readiness" in err


def test_apple_mps_is_listed_when_the_runtime_offers_it(torch_stub: list[Any]) -> None:
    torch_stub[0] = fake_torch(mps=True)
    probe = runtime_of(providers("--probe-devices", "--json"))["device_probe"]
    assert [one["id"] for one in probe["devices"]] == ["cpu", "mps"]
    assert probe["status"] == PROBED


def test_a_machine_with_no_accelerator_says_so_and_is_not_unprobed(
    torch_stub: list[Any],
) -> None:
    info = runtime_of(providers("--probe-devices", "--json"))
    assert info["devices"] == ["cpu"]
    assert info["device_probe"]["status"] == NO_ACCELERATOR
    assert "devices: cpu (no GPU found)" in providers("--probe-devices").stderr


def test_a_driver_failure_is_a_failed_probe_not_a_cpu_only_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def explode(name: str) -> None:
        raise OSError("libcuda.so.1: cannot open shared object file")

    runtime.install(profile(devices=None))
    try:
        monkeypatch.setattr(runtime, "import_module", explode)
        info = runtime_of(providers("--probe-devices", "--json"))
        assert info["devices"] is None
        assert info["device_probe"]["status"] == PROBE_FAILED
        assert info["device_probe"]["devices"] == []
        assert info["tier"] == "unsupported"
        assert info["reasons"][0]["code"] == "BROKEN_RUNTIME_DEPENDENCY"
        assert "devices: probe failed" in providers("--probe-devices").stderr
    finally:
        runtime.reset()


def test_a_cuda_enumeration_error_after_import_is_a_failed_probe(
    torch_stub: list[Any],
) -> None:
    broken = fake_torch(gpus=(("GPU A", 1),))

    def refuse(_: int) -> str:
        raise RuntimeError("CUDA error: unknown error")

    broken.cuda.get_device_name = refuse
    torch_stub[0] = broken
    assert runtime_of(providers("--probe-devices", "--json"))["device_probe"]["status"] == (
        PROBE_FAILED
    )


def test_a_missing_runtime_is_reported_without_importing_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(name: str) -> None:
        raise AssertionError(f"imported {name}")

    runtime.install(profile(versions=NO_RUNTIME, devices=None))
    try:
        monkeypatch.setattr(runtime, "import_module", refuse)
        info = runtime_of(providers("--probe-devices", "--json"))
        assert info["tier"] == "absent"
        assert info["devices"] is None
        assert info["device_probe"]["status"] == RUNTIME_NOT_INSTALLED
        assert "runtime is not installed" in providers("--probe-devices").stderr
    finally:
        runtime.reset()


def test_an_unsupported_platform_keeps_its_refusal_and_is_not_probed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(name: str) -> None:
        raise AssertionError(f"imported {name}")

    runtime.install(profile("Darwin", "x86_64", versions=LEGACY_VERSIONS, devices=None))
    try:
        monkeypatch.setattr(runtime, "import_module", refuse)
        result = providers("--probe-devices", "--json")
        info = runtime_of(result)
        assert info["tier"] == "legacy"
        assert info["device_probe"]["status"] == UNSUPPORTED_PLATFORM
        assert info["reasons"]
        assert "INFERENCE_SECURITY_RESTRICTED" in providers("--probe-devices").stdout
    finally:
        runtime.reset()


def test_a_visible_cpu_does_not_admit_a_model_that_needs_a_gpu(torch_stub: list[Any]) -> None:
    providers("--probe-devices")
    decision = runtime.device_decision(runtime.current(), "cuda")
    assert not decision.supported
    assert decision.code == "INFERENCE_DEVICE_UNAVAILABLE"


def test_probing_downloads_nothing_and_needs_no_workspace(
    torch_stub: list[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    import huggingface_hub

    def refuse(*_: object, **__: object) -> None:
        raise AssertionError("a device probe reached the network")

    monkeypatch.setattr(huggingface_hub, "snapshot_download", refuse)
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", refuse)
    monkeypatch.chdir(tmp_path)
    assert providers("--probe-devices").exit_code == 0
    assert list(tmp_path.iterdir()) == []
