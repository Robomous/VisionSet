# usage: from visionset.inference.runtime import current, decide, profile_of
"""Which local inference runtime this machine has, and whether it may run anything.

The one place that answers "can this model run here?" before anything is
downloaded, loaded or enqueued. Everything else in this package asks it rather
than discovering the answer inside a worker or a forward pass.

**Versions are read from metadata, never by importing.** ``importlib.metadata``
answers what is installed without loading two gigabytes of wheels, so building
a profile is cheap and safe on the import path of every surface. The array
library is imported only when a device is asked about.

**Four tiers, one of them runnable.** ``modern`` is torch 2.10 or newer (not
2.14.x) with transformers 5.17 or newer, and is the only tier that runs a model.
Below those floors, and in 2.14.x, a published advisory against model loading
applies (CVE-2025-32434 and CVE-2026-24747 in ``torch.load``'s ``weights_only``
loader, GHSA-v32g-mr63-3j83 in torch 2.14, and the transformers advisories in
:data:`TRANSFORMERS_ADVISORIES`), so the runtime is refused with
``InferenceSecurityRestricted`` even though only safetensors weights are loaded.
``legacy`` is the last runtime PyTorch published for Intel Macs (torch 2.2,
transformers 4.57): it is recognised so the refusal can name it, and refused on
those grounds. ``absent`` is no torch at all; anything else present is
``unsupported``, with the reason.

**The platform is the interpreter's.** ``platform.machine()`` is what decided
which wheels were installed, so an x86_64 Python running under Rosetta on an
Apple Silicon Mac is profiled as an Intel Mac, and the message says so.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
import threading
from collections.abc import Mapping
from dataclasses import dataclass, replace
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from typing import Any, Final

from packaging.version import InvalidVersion, Version

from visionset.inference import _device
from visionset.kernel.domain import CPU, CUDA, MPS, InferenceConnection
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.errors import (
    BrokenRuntimeDependency,
    InferenceDeviceUnavailable,
    InferenceSecurityRestricted,
    LocalInferenceUnavailable,
    RuntimeRefusal,
    UnsupportedPlatform,
    UnsupportedRuntimeVersion,
)

MODERN: Final = "modern"
LEGACY: Final = "legacy"
UNSUPPORTED: Final = "unsupported"
ABSENT: Final = "absent"

NOT_PROBED: Final = "not_probed"
PROBED: Final = "probed"
NO_ACCELERATOR: Final = "no_accelerator"
RUNTIME_NOT_INSTALLED: Final = "runtime_not_installed"
UNSUPPORTED_PLATFORM: Final = "unsupported_platform"
PROBE_FAILED: Final = "probe_failed"
CUDA_VISIBLE_DEVICES: Final = "CUDA_VISIBLE_DEVICES"
TIERS: Final = (MODERN, LEGACY, UNSUPPORTED, ABSENT)

DISTRIBUTIONS: Final[tuple[str, ...]] = (
    "torch",
    "torchvision",
    "transformers",
    "accelerate",
    "huggingface_hub",
    "safetensors",
    "numpy",
)
"""What a profile reports. Every one is required once torch is present."""

INSTALL_COMMAND: Final = "pip install --upgrade visionset"
"""The runtime is a default dependency, so reinstalling the product restores it."""

SAFE_TORCH: Final = Version("2.10")
"""The first torch fixed for CVE-2026-24747 (and, since 2.6, for CVE-2025-32434)."""
UNSAFE_TORCH_SERIES: Final[Mapping[tuple[int, int], str]] = {
    (2, 14): "GHSA-v32g-mr63-3j83",
}
"""Releases at or above the floor with an unfixed ``torch.load`` advisory, by series."""
FIXED_TORCH: Final = "2.15.0"
MODERN_TRANSFORMERS: Final = 5
SAFE_TRANSFORMERS: Final = Version("5.17")
"""The first transformers that contains the fixes for every model-loading advisory below it."""
TRANSFORMERS_ADVISORIES: Final[tuple[str, ...]] = (
    "CVE-2026-4372",
    "CVE-2026-5241",
    "CVE-2026-9856",
    "CVE-2026-80047",
)
LEGACY_TORCH: Final = (2, 2)
LEGACY_TRANSFORMERS: Final = (4, 57)

RECOMMENDED_ENVIRONMENTS: Final[tuple[str, ...]] = (
    "an Apple Silicon Mac",
    "a Linux or Windows PC with an NVIDIA CUDA-compatible GPU",
)
ALTERNATIVES: Final[tuple[str, ...]] = (
    "an http connection to a remote inference endpoint",
    "the in-browser model",
    "manual labeling",
)
_ELSEWHERE: Final = (
    "Use an Apple Silicon Mac or a Linux or Windows PC with an NVIDIA CUDA-compatible GPU, "
    "or select a supported model or inference runtime."
)
_REMOTE: Final = (
    "Use an Apple Silicon Mac or a Linux or Windows PC with an NVIDIA CUDA-compatible GPU, "
    "or an http inference connection or the in-browser model."
)


@dataclass(frozen=True)
class RuntimeReason:
    """Why a profile is in its tier: the code a refusal would carry, and a sentence."""

    code: str
    message: str
    slug: str | None = None
    """The refusal's ``details.reason`` where it is narrower than the code's own."""


@dataclass(frozen=True)
class DeviceInfo:
    """One device the installed runtime reported it can put a tensor on."""

    id: str
    """What a connection's ``device`` takes."""
    kind: str
    index: int | None = None
    """For CUDA, the index torch exposes, which ``CUDA_VISIBLE_DEVICES`` renumbers."""
    name: str | None = None
    memory_bytes: int | None = None
    uuid: str | None = None
    """The GPU's UUID, which ``nvidia-smi -L`` prints as ``GPU-<uuid>``: the physical identity."""


@dataclass(frozen=True)
class RuntimeProfile:
    """This interpreter, its platform, the inference runtime installed, and its tier."""

    system: str
    machine: str
    python_version: str
    implementation: str
    versions: tuple[tuple[str, str | None], ...]
    tier: str
    reasons: tuple[RuntimeReason, ...] = ()
    devices: tuple[str, ...] | None = None
    translated: bool = False
    probe: str = NOT_PROBED
    device_details: tuple[DeviceInfo, ...] = ()
    cuda_visible_devices: str | None = None

    @property
    def enumerated(self) -> tuple[str, ...] | None:
        """The devices to publish: ``None`` unless a probe actually completed."""
        return None if self.probe == PROBE_FAILED else self.devices

    def version_of(self, name: str) -> str | None:
        return dict(self.versions).get(name)

    @property
    def runnable(self) -> bool:
        return self.tier == MODERN

    @property
    def label(self) -> str:
        """The platform as a person names it, e.g. ``macOS Intel (x86_64)``."""
        if self.system == "darwin":
            if self.machine == "arm64":
                return "macOS on Apple Silicon (arm64)"
            if self.machine == "x86_64":
                return "macOS Intel (x86_64)" + (" under Rosetta" if self.translated else "")
            return f"macOS ({self.machine})"
        if self.system == "linux":
            return f"Linux ({self.machine})"
        if self.system == "windows":
            return f"Windows ({self.machine})"
        return f"{self.system or 'an unknown system'} ({self.machine or 'unknown'})"


@dataclass(frozen=True)
class RuntimeDecision:
    """Whether one model, capability and device may run on a profile, and if not why."""

    supported: bool
    tier: str
    code: str | None = None
    reason: str | None = None
    refusal: RuntimeRefusal | None = None

    def raise_if_refused(self) -> None:
        if self.refusal is not None:
            raise self.refusal


_MACHINES: Final[Mapping[str, str]] = {"amd64": "x86_64", "x64": "x86_64"}


def _machine(raw: str) -> str:
    lowered = raw.strip().lower()
    return _MACHINES.get(lowered, lowered)


def _system(raw: str) -> str:
    lowered = raw.strip().lower()
    return "windows" if lowered.startswith(("win", "cygwin", "msys")) else lowered


def published_for(system: str, machine: str, implementation: str) -> bool:
    """Whether ``pip install visionset`` brings an inference runtime on this platform.

    The allowlist ``pyproject.toml`` declares with markers, restated: an install
    command is only a remedy where it would install something.
    """
    if implementation.lower() != "cpython":
        return False
    system, machine = _system(system), _machine(machine)
    if system == "linux":
        return machine in ("x86_64", "aarch64")
    if system == "darwin":
        return machine == "arm64"
    if system == "windows":
        return machine == "x86_64"
    return False


def _parsed(raw: str | None) -> Version | None:
    if raw is None:
        return None
    try:
        return Version(raw)
    except InvalidVersion:
        return None


def _code(cls: type[RuntimeRefusal]) -> str:
    return ERROR_CODES[cls]  # type: ignore[index]


def _reason(cls: type[RuntimeRefusal], message: str, *, slug: str | None = None) -> RuntimeReason:
    return RuntimeReason(code=_code(cls), message=message, slug=slug)


def profile_of(
    *,
    system: str,
    machine: str,
    python_version: str,
    implementation: str,
    versions: Mapping[str, str | None],
    devices: tuple[str, ...] | None = None,
    translated: bool = False,
) -> RuntimeProfile:
    """Tier a platform and a set of installed versions. Pure: nothing is imported."""
    base = RuntimeProfile(
        system=_system(system),
        machine=_machine(machine),
        python_version=python_version,
        implementation=implementation.lower(),
        versions=tuple((name, versions.get(name)) for name in DISTRIBUTIONS),
        tier=ABSENT,
        devices=devices,
        translated=translated,
    )
    tier, reasons = _tiered(base)
    return replace(base, tier=tier, reasons=reasons)


def _tiered(profile: RuntimeProfile) -> tuple[str, tuple[RuntimeReason, ...]]:
    label = profile.label
    published = published_for(profile.system, profile.machine, profile.implementation)
    if profile.version_of("torch") is None:
        if published:
            return ABSENT, (
                _reason(
                    LocalInferenceUnavailable,
                    "running a model locally needs VisionSet's inference runtime, and torch is "
                    f"not installed in this environment. Install it with: {INSTALL_COMMAND}",
                ),
            )
        return ABSENT, (_reason(UnsupportedPlatform, _platform_sentence(profile)),)
    missing = [name for name in DISTRIBUTIONS if profile.version_of(name) is None]
    if missing:
        return UNSUPPORTED, (
            _reason(
                BrokenRuntimeDependency,
                f"the local inference runtime on {label} is incomplete: torch is installed but "
                f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} not. "
                f"Reinstall it with: {INSTALL_COMMAND}",
            ),
        )
    parsed = {name: _parsed(profile.version_of(name)) for name in DISTRIBUTIONS}
    unreadable = [name for name, value in parsed.items() if value is None]
    if unreadable:
        return UNSUPPORTED, (
            _reason(
                BrokenRuntimeDependency,
                f"the local inference runtime on {label} reports versions that cannot be read "
                f"for {', '.join(unreadable)}. Reinstall it with: {INSTALL_COMMAND}",
            ),
        )
    torch, transformers = parsed["torch"], parsed["transformers"]
    assert torch is not None and transformers is not None
    if torch.release[:2] < SAFE_TORCH.release[:2]:
        legacy = (
            profile.system == "darwin"
            and profile.machine == "x86_64"
            and torch.release[:2] == LEGACY_TORCH
            and transformers.release[:2] == LEGACY_TRANSFORMERS
        )
        return (LEGACY if legacy else UNSUPPORTED), (
            _reason(
                InferenceSecurityRestricted,
                _unsafe_sentence(profile, torch),
                slug="torch_older_than_2_10",
            ),
        )
    advisory = UNSAFE_TORCH_SERIES.get((torch.major, torch.minor))
    if advisory is not None:
        return UNSUPPORTED, (
            _reason(
                InferenceSecurityRestricted,
                f"Local inference is refused on {label}: the installed torch {torch} is affected "
                f"by {advisory}, which lets torch.load with weights_only=True read files on this "
                f"machine named by a crafted checkpoint; it is fixed in torch {FIXED_TORCH}. "
                f"{_remedy(profile)}",
                slug="torch_load_advisory",
            ),
        )
    if transformers.major >= MODERN_TRANSFORMERS:
        if transformers.release[:2] >= SAFE_TRANSFORMERS.release[:2]:
            return MODERN, ()
        return UNSUPPORTED, (
            _reason(
                InferenceSecurityRestricted,
                f"Local inference is refused on {label}: the installed transformers "
                f"{transformers} is older than {SAFE_TRANSFORMERS}, the first release that "
                f"contains the fixes for {', '.join(TRANSFORMERS_ADVISORIES)}, published "
                f"advisories against loading models. {_remedy(profile)}",
                slug="transformers_older_than_5_17",
            ),
        )
    if not published:
        return UNSUPPORTED, (_reason(UnsupportedPlatform, _platform_sentence(profile)),)
    return UNSUPPORTED, (
        _reason(
            UnsupportedRuntimeVersion,
            f"the local inference runtime installed on {label} (torch {torch}, transformers "
            f"{transformers}) is not one VisionSet supports: it needs torch {SAFE_TORCH} or newer "
            f"(not {_excluded_series()}) with transformers {SAFE_TRANSFORMERS} or newer. "
            f"Reinstall it with: {INSTALL_COMMAND}",
        ),
    )


def _excluded_series() -> str:
    return ", ".join(f"{major}.{minor}.x" for major, minor in UNSAFE_TORCH_SERIES)


def _remedy(profile: RuntimeProfile) -> str:
    if published_for(profile.system, profile.machine, profile.implementation):
        return f"Upgrade it with: {INSTALL_COMMAND}"
    return _REMOTE


def _platform_sentence(profile: RuntimeProfile) -> str:
    if profile.system == "darwin" and profile.machine == "x86_64":
        rosetta = (
            " This Python runs under Rosetta; a native arm64 Python on this Mac gets the runtime."
            if profile.translated
            else ""
        )
        return (
            "Local inference for this model is not supported on macOS Intel (x86_64) with the "
            f"installed runtime. {_ELSEWHERE}{rosetta}"
        )
    return (
        f"Local inference is not supported on {profile.label} with Python "
        f"{profile.python_version} ({profile.implementation}): no supported inference runtime "
        f"is published for it. {_ELSEWHERE}"
    )


def _unsafe_sentence(profile: RuntimeProfile, torch: Version) -> str:
    intel = (
        " PyTorch publishes no newer build for Intel Macs."
        if profile.system == "darwin" and profile.machine == "x86_64"
        else ""
    )
    advisories = (
        "CVE-2025-32434, which lets torch.load run code from a crafted model file even with "
        "weights_only=True, and CVE-2026-24747, memory corruption in that same weights_only "
        "loader that a crafted checkpoint can trigger"
        if torch.release[:2] < (2, 6)
        else "CVE-2026-24747, memory corruption in torch.load's weights_only loader that a "
        "crafted checkpoint can trigger and that may allow code execution"
    )
    return (
        f"Local inference is refused on {profile.label}: the installed torch {torch} is older "
        f"than {SAFE_TORCH} and affected by {advisories}. VisionSet loads only "
        "safetensors weights, but runs no model on a runtime with a known model-loading "
        f"advisory.{intel} {_remedy(profile)}"
    )


# --- the live profile -----------------------------------------------------------


_lock: Final = threading.Lock()
_cached: RuntimeProfile | None = None


def _installed_versions() -> dict[str, str | None]:
    found: dict[str, str | None] = {}
    for name in DISTRIBUTIONS:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def _rosetta() -> bool:
    if sys.platform != "darwin" or _machine(platform.machine()) != "x86_64":
        return False
    try:
        answer = subprocess.run(
            ["sysctl", "-n", "sysctl.proc_translated"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return answer.stdout.strip() == "1"


def current(*, devices: bool = False) -> RuntimeProfile:
    """This process's profile, built once. ``devices`` also probes them, importing torch.

    The probe runs outside the lock: importing torch and asking CUDA can take
    seconds, and every other reader of the profile would wait behind it.
    """
    global _cached
    with _lock:
        if _cached is None:
            _cached = profile_of(
                system=platform.system(),
                machine=platform.machine(),
                python_version=platform.python_version(),
                implementation=platform.python_implementation(),
                versions=_installed_versions(),
                translated=_rosetta(),
            )
        base = _cached
    if not devices or base.devices is not None or not base.runnable:
        return base
    probed = _probed(base)
    with _lock:
        if _cached is base:
            _cached = probed
        return _cached


def listed() -> RuntimeProfile:
    """The profile a provider listing publishes, which never imports torch or asks CUDA.

    ``devices`` is ``None`` (not probed) until a run in this process has probed them.
    """
    return current()


def reset() -> None:
    """Forget the cached profile. What a test does after injecting one."""
    global _cached
    with _lock:
        _cached = None


def install(profile: RuntimeProfile) -> None:
    """Make ``profile`` this process's answer. For tests, which inject fake platforms."""
    global _cached
    with _lock:
        _cached = profile


def _probed(profile: RuntimeProfile) -> RuntimeProfile:
    try:
        torch = import_module("torch")
        loaded = _as_loaded(profile, torch)
        if not loaded.runnable:
            return loaded
        details = enumerate_devices(torch)
    except Exception as exc:  # noqa: BLE001 — any import failure is the broken-runtime answer
        return replace(
            profile,
            tier=UNSUPPORTED,
            devices=(CPU,),
            probe=PROBE_FAILED,
            reasons=(
                _reason(
                    BrokenRuntimeDependency,
                    f"the local inference runtime on {profile.label} is installed but torch "
                    f"failed to import ({type(exc).__name__}). Reinstall it with: "
                    f"{INSTALL_COMMAND}",
                ),
            ),
        )
    found = tuple(one.id for one in details)
    return replace(
        profile,
        devices=found,
        probe=PROBED if len(found) > 1 else NO_ACCELERATOR,
        device_details=details,
        cuda_visible_devices=os.environ.get(CUDA_VISIBLE_DEVICES),
    )


def probe_devices() -> RuntimeProfile:
    """The profile with devices enumerated on request; the only caller that must opt in.

    Never raises: a runtime that is absent, unsupported or fails to import is the
    answer, carried in ``probe``. Loads no model and needs no workspace.
    """
    profile = current(devices=True)
    if profile.probe != NOT_PROBED:
        return profile
    if profile.runnable:
        found = profile.devices
        if found is None:
            return profile
        return replace(
            profile,
            probe=PROBED if len(found) > 1 else NO_ACCELERATOR,
            device_details=tuple(_described(one) for one in found),
        )
    status = RUNTIME_NOT_INSTALLED if profile.tier == ABSENT else UNSUPPORTED_PLATFORM
    return replace(profile, probe=status)


def _described(device: str) -> DeviceInfo:
    kind, _, ordinal = device.partition(":")
    if kind == CUDA:
        return DeviceInfo(device, kind, int(ordinal) if ordinal else 0)
    return DeviceInfo(device, kind)


def _as_loaded(profile: RuntimeProfile, torch: Any) -> RuntimeProfile:
    """The profile re-tiered on the torch that actually imported.

    Metadata names the distribution pip installed; an older torch earlier on
    ``sys.path`` shadows it and is the one that would load a model.
    """
    loaded = _parsed(getattr(torch, "__version__", None))
    declared = _parsed(profile.version_of("torch"))
    if loaded is None or loaded == declared:
        return profile
    versions = {**dict(profile.versions), "torch": str(loaded)}
    return profile_of(
        system=profile.system,
        machine=profile.machine,
        python_version=profile.python_version,
        implementation=profile.implementation,
        versions=versions,
        devices=profile.devices,
        translated=profile.translated,
    )


def loaded_refusal(torch: Any) -> RuntimeRefusal | None:
    """The refusal the torch that actually imported earns, where metadata named another."""
    return tier_decision(_as_loaded(current(), torch)).refusal


def offered(torch: Any) -> tuple[str, ...]:
    """The devices that array library can put a tensor on, ``cpu`` first."""
    found = [CPU]
    if torch.cuda.is_available():
        count = int(torch.cuda.device_count())
        found.append(CUDA)
        found.extend(f"{CUDA}:{ordinal}" for ordinal in range(1, count))
    if _device._present(torch, MPS):
        found.append(MPS)
    return tuple(found)


def _uuid_of(properties: Any) -> str | None:
    found = getattr(properties, "uuid", None)
    return None if found is None else str(found)


def enumerate_devices(torch: Any) -> tuple[DeviceInfo, ...]:
    """What :func:`offered` names, with the name and memory torch reports for each GPU."""
    found: list[DeviceInfo] = []
    for device in offered(torch):
        info = _described(device)
        if info.kind == CUDA:
            index = info.index or 0
            properties = torch.cuda.get_device_properties(index)
            info = replace(
                info,
                name=str(torch.cuda.get_device_name(index)),
                memory_bytes=int(properties.total_memory),
                uuid=_uuid_of(properties),
            )
        found.append(info)
    return tuple(found)


# --- decisions ------------------------------------------------------------------


def details_of(
    profile: RuntimeProfile,
    *,
    reason: str,
    model: str | None = None,
    revision: str | None = None,
    task: str | None = None,
    device: str | None = None,
) -> dict[str, object]:
    """The structure every runtime refusal carries, as JSON-ready primitives."""
    return {
        "platform": profile.system,
        "architecture": profile.machine,
        "platform_label": profile.label,
        "python": profile.python_version,
        "implementation": profile.implementation,
        "runtime": {"tier": profile.tier, "versions": dict(profile.versions)},
        "available_devices": None if profile.devices is None else list(profile.devices),
        "model": model,
        "revision": revision,
        "task": task,
        "device": device,
        "reason": reason,
        "alternatives": list(ALTERNATIVES),
        "recommended_environments": list(RECOMMENDED_ENVIRONMENTS),
    }


_TIER_REFUSALS: Final[Mapping[str, tuple[type[RuntimeRefusal], str]]] = {
    _code(cls): (cls, slug)
    for cls, slug in (
        (LocalInferenceUnavailable, "runtime_absent"),
        (UnsupportedPlatform, "platform_not_published"),
        (UnsupportedRuntimeVersion, "runtime_version_unsupported"),
        (BrokenRuntimeDependency, "runtime_broken"),
        (InferenceSecurityRestricted, "runtime_security_advisory"),
    )
}


def _refused(
    cls: type[RuntimeRefusal], profile: RuntimeProfile, message: str, **context: Any
) -> RuntimeDecision:
    return RuntimeDecision(
        supported=False,
        tier=profile.tier,
        code=_code(cls),
        reason=message,
        refusal=cls(message, details=details_of(profile, **context)),
    )


def tier_decision(profile: RuntimeProfile, **context: Any) -> RuntimeDecision:
    """Whether this runtime can run anything at all."""
    if profile.runnable:
        return RuntimeDecision(supported=True, tier=profile.tier)
    first = profile.reasons[0]
    cls, slug = _TIER_REFUSALS[first.code]
    return _refused(cls, profile, first.message, reason=first.slug or slug, **context)


def device_decision(
    profile: RuntimeProfile, device: str, *, connection_name: str | None = None, **context: Any
) -> RuntimeDecision:
    """Whether an explicitly requested device exists here. The CPU always does."""
    wanted = device.strip().lower()
    if wanted == CPU or profile.devices is None:
        return RuntimeDecision(supported=True, tier=profile.tier)
    here = set(profile.devices)
    if wanted in here or (wanted == f"{CUDA}:0" and CUDA in here):
        return RuntimeDecision(supported=True, tier=profile.tier)
    return _device_refused(profile, wanted, connection_name=connection_name, **context)


def _device_refused(
    profile: RuntimeProfile, wanted: str, *, connection_name: str | None, **context: Any
) -> RuntimeDecision:
    who = f"connection {connection_name!r} asks" if connection_name else "this request asks"
    offered_here = ", ".join(profile.devices or (CPU,))
    return _refused(
        InferenceDeviceUnavailable,
        profile,
        f"{who} for device {wanted!r}, which this machine ({profile.label}) does not offer; "
        f"it offers {offered_here}. Change the connection's device to one of those, or run "
        f"it where {wanted} is available. It does not fall back to the CPU.",
        reason="device_absent",
        device=wanted,
        **context,
    )


def device_refusal(
    device: str, *, offered: tuple[str, ...], connection_name: str | None = None
) -> RuntimeRefusal:
    """The refusal for a device the array library in hand says is absent."""
    profile = replace(current(), devices=offered)
    decision = _device_refused(profile, device.strip().lower(), connection_name=connection_name)
    assert decision.refusal is not None
    return decision.refusal


def decide(
    *,
    capability: str | None = None,
    device: str | None = None,
    model_id: str | None = None,
    revision: str | None = None,
    connection_name: str | None = None,
    profile: RuntimeProfile | None = None,
) -> RuntimeDecision:
    """The decision for one model and device. Never raises.

    ``capability`` is carried into the refusal's details; it decides nothing,
    because a family's capability is the driver's declaration and the prompt
    that does not match it is ``UnsupportedPrompt``'s refusal.
    """
    wants_device = device is not None and device.strip().lower() != CPU
    resolved = profile or current(devices=wants_device)
    context = {"model": model_id, "revision": revision}
    tier = tier_decision(resolved, device=device, task=capability, **context)
    if not tier.supported:
        return tier
    if device is not None:
        placed = device_decision(
            resolved, device, connection_name=connection_name, task=capability, **context
        )
        if not placed.supported:
            return placed
    return RuntimeDecision(supported=True, tier=resolved.tier)


def admit(connection: InferenceConnection) -> RuntimeDecision:
    """Whether one local connection's device is present here.

    The tier is :func:`visionset.inference.require`'s question and is not asked
    again here; the device is, because a run on a device that is not present is
    refused rather than moved to the CPU.

    Raises:
        InferenceDeviceUnavailable: the connection's device is not present.
    """
    device = (connection.device or CPU).strip().lower()
    profile = current(devices=device != CPU)
    decision = device_decision(
        profile,
        device,
        connection_name=connection.name,
        model=connection.model_id,
        revision=connection.model_revision,
    )
    decision.raise_if_refused()
    return decision


def catalog_decision(
    provider_id: str,
    family: str,
    *,
    profile: RuntimeProfile,
    capability: str | None = None,
    model_id: str | None = None,
    revision: str | None = None,
) -> RuntimeDecision:
    """What a provider listing says about one family or curated checkpoint.

    A remote driver and this build's stand-in need no local runtime, so they are
    always supported here; everything else is :func:`decide` without a device.
    """
    from visionset.inference.http_provider import HTTP_PROVIDER_ID
    from visionset.inference.stub_provider import STUB_FAMILIES

    if provider_id == HTTP_PROVIDER_ID or family in STUB_FAMILIES:
        return RuntimeDecision(supported=True, tier=profile.tier)
    return decide(
        capability=capability,
        model_id=model_id,
        revision=revision,
        profile=profile,
    )


def import_refusal(name: str, exc: BaseException) -> RuntimeRefusal:
    """The refusal for an optional module that would not import."""
    profile = current()
    try:
        version(name.split(".")[0])
    except PackageNotFoundError:
        decision = tier_decision(profile)
        if decision.refusal is not None and not isinstance(
            decision.refusal, BrokenRuntimeDependency
        ):
            return decision.refusal
        return LocalInferenceUnavailable(
            f"running a model locally needs VisionSet's inference runtime, and {name!r} is not "
            f"installed here. Install it with: {INSTALL_COMMAND}",
            details=details_of(profile, reason="runtime_absent"),
        )
    return BrokenRuntimeDependency(
        f"the local inference runtime on {profile.label} is broken: {name!r} is installed but "
        f"failed to import ({type(exc).__name__}). Reinstall it with: {INSTALL_COMMAND}",
        details=details_of(profile, reason="import_failed"),
    )
