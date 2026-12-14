# usage: from visionset.inference.hub_cache import hub_cache_dir, digest_records_dir, metadata_dir
"""Where local model weights live: the runtime user's Hugging Face Hub cache.

Weights are a recoverable runtime dependency rather than workspace content, so every
local operation — download, load, family discovery, size and integrity inspection —
uses the cache the installed ``huggingface_hub`` resolves, honouring ``HF_HUB_CACHE``,
``HF_HOME`` and ``XDG_CACHE_HOME``. There is no workspace fallback and no second cache.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Final

from visionset.inference._extra import imported

METADATA_DIRNAME: Final = "visionset-meta"
"""VisionSet's own records, beside the Hub cache and never inside a ``models--*`` folder."""

_LOCAL_ONLY: Final[ContextVar[bool]] = ContextVar("visionset_local_only", default=False)


@contextmanager
def local_only() -> Iterator[None]:
    """Run the block as ``HF_HUB_OFFLINE=1`` would, for this context alone.

    A context variable rather than the library's process-wide flag, so a server
    thread setting a connection up from the cache never takes the network away
    from a download running beside it.
    """
    token = _LOCAL_ONLY.set(True)
    try:
        yield
    finally:
        _LOCAL_ONLY.reset(token)


def local_only_active() -> bool:
    """Whether the current context runs inside :func:`local_only`."""
    return _LOCAL_ONLY.get()


def hub_cache_dir() -> Path:
    """The Hub cache the installed library resolves, read at call time.

    Raises:
        LocalInferenceUnavailable: ``huggingface_hub`` is not installed.
    """
    return Path(imported("huggingface_hub.constants").HF_HUB_CACHE)


def metadata_dir() -> Path:
    """VisionSet's own records for the current Hub cache, outside every Hub-managed folder.

    Keyed by the cache's absolute path, so two caches that share a parent never
    share records.

    Raises:
        LocalInferenceUnavailable: ``huggingface_hub`` is not installed.
    """
    cache = Path(os.path.abspath(hub_cache_dir()))
    key = hashlib.sha256(os.fsencode(cache)).hexdigest()[:16]
    return cache.parent / METADATA_DIRNAME / key


def digest_records_dir() -> Path:
    """Where published-digest records live for the current Hub cache.

    Raises:
        LocalInferenceUnavailable: ``huggingface_hub`` is not installed.
    """
    return metadata_dir() / "digests"
