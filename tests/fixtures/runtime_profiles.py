# usage: from tests.fixtures.runtime_profiles import LEGACY_VERSIONS, legacy_runtime, profile
"""Injected runtime profiles, so every tier is exercised on a machine that has one."""

from __future__ import annotations

import sys
from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING, Final

import pytest

if TYPE_CHECKING:
    from visionset.inference.runtime import RuntimeProfile

MODERN_VERSIONS: Final[Mapping[str, str]] = {
    "torch": "2.15.0",
    "torchvision": "0.29.2",
    "transformers": "5.24.1",
    "accelerate": "1.16.0",
    "huggingface_hub": "2.5.0",
    "safetensors": "0.8.0",
    "numpy": "2.5.3",
}

LEGACY_VERSIONS: Final[Mapping[str, str]] = {
    "torch": "2.2.2",
    "torchvision": "0.17.2",
    "transformers": "4.57.6",
    "accelerate": "1.10.1",
    "huggingface_hub": "0.35.3",
    "safetensors": "0.6.2",
    "numpy": "1.26.4",
}


def profile(
    system: str = "Linux",
    machine: str = "x86_64",
    python_version: str = "3.12.4",
    implementation: str = "CPython",
    versions: Mapping[str, str | None] = MODERN_VERSIONS,
    devices: tuple[str, ...] | None = ("cpu",),
    translated: bool = False,
) -> RuntimeProfile:
    from visionset.inference import runtime

    return runtime.profile_of(
        system=system,
        machine=machine,
        python_version=python_version,
        implementation=implementation,
        versions=versions,
        devices=devices,
        translated=translated,
    )


@pytest.fixture()
def legacy_runtime() -> Iterator[RuntimeProfile]:
    """This process answers as an Intel Mac carrying the last runtime published for it."""
    from visionset.inference import runtime

    installed = profile("Darwin", "x86_64", versions=LEGACY_VERSIONS)
    runtime.install(installed)
    try:
        yield installed
    finally:
        runtime.reset()


@pytest.fixture()
def modern_runtime() -> Iterator[RuntimeProfile]:
    """This process answers as a Linux machine carrying the supported runtime."""
    from visionset.inference import runtime

    installed = profile()
    runtime.install(installed)
    try:
        yield installed
    finally:
        runtime.reset()


NO_RUNTIME: Final[Mapping[str, str | None]] = dict.fromkeys(MODERN_VERSIONS)


@pytest.fixture()
def unpublished_platform(monkeypatch: pytest.MonkeyPatch) -> Iterator[RuntimeProfile]:
    """This process answers as an Intel Mac where PyPI published no runtime at all.

    The profile alone is not enough: this machine does carry the runtime, so its
    modules are also made unimportable and their metadata absent, which is what
    such a platform looks like to every lazy import.
    """
    from importlib.metadata import PackageNotFoundError

    from visionset.inference import runtime
    from visionset.inference._extra import MODULES

    for name in (*MODULES, "huggingface_hub.constants"):
        monkeypatch.setitem(sys.modules, name, None)
    real_version = runtime.version

    def _version(name: str) -> str:
        if name.replace("-", "_") in MODERN_VERSIONS:
            raise PackageNotFoundError(name)
        return real_version(name)

    monkeypatch.setattr(runtime, "version", _version)
    installed = profile("Darwin", "x86_64", versions=NO_RUNTIME, devices=None)
    runtime.install(installed)
    try:
        yield installed
    finally:
        runtime.reset()
