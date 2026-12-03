# usage: from visionset.inference.compat import assess
"""Whether a connection answers a question, and the three verdicts read beside it.

The relation is the kernel's (:func:`~visionset.kernel.domain.resolve_compatibility`);
this composes it for one connection: the family its row records, read from the
installed drivers' declarations, an optional checkpoint narrowing, its admission,
and — reported, never folded in — the runtime's decision and the weights cache.

**Loads nothing and downloads nothing.** The family is the one the row recorded
when its weights arrived or its endpoint was asked; nothing is read from a config,
no runtime is imported, no device is probed, and the cache is read offline. A
connection nobody has set up is therefore ``undeclared``, which is the honest
answer before anything has looked.
"""

from __future__ import annotations

from pathlib import Path

from visionset.inference.families import legacy_capability
from visionset.inference.http_provider import HTTP_PROVIDER_ID
from visionset.inference.registry import declared, registered
from visionset.inference.runtime import catalog_decision, listed
from visionset.inference.weights import weights_cache_of
from visionset.kernel.domain import (
    AdmissionVerdict,
    CompatibilityQuestion,
    CompatibilityReport,
    ConnectionType,
    InferenceConnection,
    OfferKey,
    RuntimeVerdict,
    ServedFamily,
    resolve_compatibility,
)
from visionset.kernel.domain.compatibility import UNREVIEWED

__all__ = ["assess", "declared_for"]


def declared_for(connection: InferenceConnection) -> ServedFamily | None:
    """What the installed drivers declare for this connection's recorded family.

    The driver the row names, when it names one, and no other: a recorded driver
    that is not installed declares nothing, rather than letting another driver
    serving the same family speak for it. ``None`` when nothing is recorded yet.
    """
    family = connection.model_family or ""
    if not family:
        return None
    providers = registered().providers
    named = connection.provider_id or (
        HTTP_PROVIDER_ID if connection.connection_type is ConnectionType.HTTP else None
    )
    if named is None:
        return declared(providers, family)
    driver = providers.get(named)
    return None if driver is None else driver.families.get(family)


def assess(
    connection: InferenceConnection,
    question: CompatibilityQuestion,
    *,
    workspace_root: Path,
    narrowing: frozenset[OfferKey] | None = None,
    admission: AdmissionVerdict = UNREVIEWED,
) -> CompatibilityReport:
    """The offers of this connection that answer ``question``, with every verdict beside them.

    ``narrowing`` is the checkpoint's verified offers, when a manifest names them;
    ``None`` narrows nothing. ``admission`` is carried beside the offers and decides
    none of them; it defaults to ``unreviewed``, which is what a connection is until
    a caller holding a verdict for its exact revision passes one.

    The runtime verdict is the listing's: platform and versions, with
    ``device_checked`` false, because probing a device imports the runtime. Whether
    the device is present is refused when a run asks for it.

    ``workspace_root`` is part of the agreed signature so a caller passes the
    workspace the connection belongs to. Nothing here reads it today: a
    connection's declaration and its weights live outside any workspace.
    """
    family = declared_for(connection)
    report = resolve_compatibility(family, question, narrowing=narrowing, admission=admission)
    decision = catalog_decision(
        connection.provider_id
        or (HTTP_PROVIDER_ID if connection.connection_type is ConnectionType.HTTP else ""),
        connection.model_family or "",
        profile=listed(),
        capability=None if family is None else legacy_capability(family).value,
        model_id=connection.model_id,
        revision=connection.model_revision,
    )
    cache = weights_cache_of(connection)
    return report.model_copy(
        update={
            "runtime": RuntimeVerdict(
                supported=decision.supported,
                device_checked=False,
                code=decision.code,
                reason=decision.reason,
            ),
            "weights": None if cache is None else cache.status,
        }
    )
