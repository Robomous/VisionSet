# usage: from visionset.server.runtime_models import RuntimeProfileOut, decided
"""The wire models of this machine's local inference runtime, beside ``models.py``.

A module of their own only because ``models.py`` is at the repository's
tracked-file size limit; ``models.py`` re-exports them.
"""

from __future__ import annotations

from typing import Self

from pydantic import BaseModel

from visionset.inference.runtime import RuntimeDecision, RuntimeProfile, catalog_decision


class RuntimeDecisionOut(BaseModel):
    """Whether a model may run on this machine's local runtime, and if not why."""

    supported: bool
    #: The code a local run would be refused with, or `null` when supported.
    #: Branch on this, never on `reason`.
    code: str | None
    #: The refusal's own sentence, naming the platform and the alternatives.
    reason: str | None

    @classmethod
    def of(cls, decision: RuntimeDecision) -> Self:
        return cls(supported=decision.supported, code=decision.code, reason=decision.reason)


class RuntimeReasonOut(BaseModel):
    """Why the runtime is in its tier: a refusal code and its sentence."""

    code: str
    message: str


class RuntimeProfileOut(BaseModel):
    """This machine's local inference runtime.

    `tier` is `modern`, `legacy`, `unsupported` or `absent`, read from installed
    package metadata without loading the runtime; only `modern` runs a model, and
    `reasons` says why any other tier does not. `devices` is what a local
    connection may name here, or `null` until a local run in this process has
    probed them: a listing never loads the runtime to find out.
    """

    tier: str
    #: The operating system, lower case: `linux`, `darwin` or `windows`.
    platform: str
    #: The interpreter's architecture, e.g. `x86_64` or `arm64`.
    architecture: str
    #: The platform as a person names it, e.g. `macOS Intel (x86_64)`.
    platform_label: str
    python: str
    implementation: str
    #: Installed version of each runtime package, `null` when absent.
    versions: dict[str, str | None]
    devices: list[str] | None
    reasons: list[RuntimeReasonOut]

    @classmethod
    def of(cls, profile: RuntimeProfile) -> Self:
        return cls(
            tier=profile.tier,
            platform=profile.system,
            architecture=profile.machine,
            platform_label=profile.label,
            python=profile.python_version,
            implementation=profile.implementation,
            versions=dict(profile.versions),
            devices=None if profile.devices is None else list(profile.devices),
            reasons=[
                RuntimeReasonOut(code=one.code, message=one.message) for one in profile.reasons
            ],
        )


def decided(
    provider_id: str,
    family: str,
    profile: RuntimeProfile,
    capability: str,
    model_id: str | None = None,
    revision: str | None = None,
) -> RuntimeDecisionOut:
    """The listing's decision for one family or curated checkpoint."""
    return RuntimeDecisionOut.of(
        catalog_decision(
            provider_id,
            family,
            profile=profile,
            capability=capability,
            model_id=model_id,
            revision=revision,
        )
    )
