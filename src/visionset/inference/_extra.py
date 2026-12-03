# usage: from visionset.inference._extra import require, imported
"""The one place that knows the optional runtime is optional.

Everything heavy in this package — torch, torchvision, transformers, accelerate,
huggingface_hub — arrives through here, and it arrives **inside a function**.
That is the sanctioned exception ("to keep an optional
dependency optional") and it is load-bearing rather than tidy: ``visionset.jobs``
imports its handler modules at package import to populate the registry, and the
API process imports ``visionset.jobs`` in its lifespan. A module-level ``import
torch`` anywhere under this package would therefore make two gigabytes of CUDA
wheels a condition of starting the server, on a machine that may have no
intention of running a model at all.

``tests/architecture/test_optional_runtime.py`` holds that line from the other
side: it imports the whole product in a fresh interpreter and fails if any of
them is in ``sys.modules`` afterwards.

**The decision is the runtime layer's.** Whether the runtime is absent,
broken, the wrong versions or unpublished for this platform is answered by
:mod:`visionset.inference.runtime`; this module only keeps the imports lazy and
names what the base import graph must stay clear of. The runtime is a default
dependency now, and ``local-inference`` survives only as an empty alias extra.
"""

from __future__ import annotations

from importlib import import_module
from types import ModuleType
from typing import Final

from visionset.inference import runtime

EXTRA: Final = "local-inference"
"""The alias extra older releases and documents name. It installs nothing extra."""

INSTALL_COMMAND: Final = runtime.INSTALL_COMMAND

MODULES: Final[tuple[str, ...]] = (
    "torch",
    "torchvision",
    "transformers",
    "accelerate",
    "huggingface_hub",
)
"""Everything the extra brings, named so one test can walk the whole set.

Declared here rather than only in ``pyproject.toml`` because the two say
different things: the metadata says what gets installed, and this says what the
base import graph must stay clear of.

``torchvision`` is the one nothing in this package ever imports by name.
It is here because ``transformers`` imports it for us — ``Sam2ImageProcessor``
refuses to construct without it — and because both jobs this tuple does still
want it: it is as heavy as the rest and must stay off the base import graph, and
:func:`require` refusing early for it is the difference between this package's
install command and a ``transformers`` ``ImportError`` naming a library the
caller never asked for.
"""


def imported(name: str) -> ModuleType:
    """Import one of the optional modules, or refuse in the kernel's vocabulary.

    A plain ``ImportError`` escaping this package would reach a route as a 500
    with no code and a traceback naming a library the caller never asked for.

    Raises:
        LocalInferenceUnavailable: the module is not installed.
        UnsupportedPlatform: it is not installed, and no runtime is published here.
        BrokenRuntimeDependency: it is installed and failed to import.
        InferenceSecurityRestricted: the torch that imported is older than 2.10 or is
            2.14.x, whatever the metadata says.
        UnsupportedRuntimeVersion: the torch that imported is not a supported one.
    """
    try:
        module = import_module(name)
    except ImportError as exc:
        raise runtime.import_refusal(name, exc) from exc
    if name == "torch":
        refusal = runtime.loaded_refusal(module)
        if refusal is not None:
            raise refusal
    return module


def require() -> None:
    """Refuse now if this runtime can run nothing, so nothing else has to check.

    Called by a surface *before* it commits to work — the route before it
    enqueues, the command before it opens anything. Whether the connection's
    device is here is :func:`visionset.inference.runtime.admit`'s finer question.

    Raises:
        LocalInferenceUnavailable: no runtime is installed, on a platform that has one.
        UnsupportedPlatform: no runtime is published for this platform.
        UnsupportedRuntimeVersion: the installed versions are not a supported combination.
        BrokenRuntimeDependency: a runtime package is missing beside the others.
        InferenceSecurityRestricted: the installed torch or transformers carries a
            model-loading advisory.
    """
    runtime.tier_decision(runtime.current()).raise_if_refused()
