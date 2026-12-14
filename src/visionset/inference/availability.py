# usage: from visionset.inference.availability import snapshot_inventory, offline
"""What the shared Hub cache holds of one pinned snapshot, answered without a network.

The evidence, in order: the artifact manifest of a curated revision
(``inference.manifests``), the library's own cached tree listing for the commit
(``get_cached_repo_tree``, the ``trees/<commit>.json`` a snapshot download writes),
then the digests VisionSet recorded at download. Each lists every file of the
revision a load needs, so a snapshot holding all of them is complete. With neither, files that
are present cannot be called complete, and the answer says so rather than guessing.
A damage verdict (``snapshot_guard``) outranks everything.

Reads only: no network, no write, no lock. The answer is advisory for display and
for the post-condition of an explicit set-up, which holds the snapshot lock itself.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Any, Final

from visionset.inference._extra import imported
from visionset.inference.checkpoints import (
    SAFETENSORS_WEIGHTS,
    fetched,
    refusal,
    require_safetensors,
)
from visionset.inference.digests import recorded_digests
from visionset.inference.hub_cache import digest_records_dir, hub_cache_dir, local_only_active
from visionset.inference.manifests import manifest_for
from visionset.inference.snapshot_guard import recorded_damage
from visionset.kernel.domain import WeightsAvailability, WeightsCache
from visionset.kernel.errors import LocalInferenceUnavailable

_logger: Final = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ListedFile:
    path: str
    size: int | None


def offline(hub: Any) -> bool:
    """Whether the library is in offline mode (``HF_HUB_OFFLINE``), or this context is."""
    if local_only_active():
        return True
    check = getattr(hub, "is_offline_mode", None)
    if callable(check):
        return bool(check())
    return bool(getattr(getattr(hub, "constants", None), "HF_HUB_OFFLINE", False))


def cached_tree(hub: Any, model_id: str, commit: str) -> tuple[ListedFile, ...] | None:
    """The library's cached listing of that commit, or ``None`` where it has none.

    ``None`` too on a library too old to keep one.
    """
    read = getattr(hub, "get_cached_repo_tree", None)
    if read is None:
        return None
    try:
        files = read(model_id, revision=commit, cache_dir=str(hub_cache_dir()))
    except Exception as exc:  # noqa: BLE001 — no listing is an answer, not a failure
        _logger.debug("no cached tree listing for %s at %s: %s", model_id, commit, exc)
        return None
    return tuple(ListedFile(str(one.path), getattr(one, "size", None)) for one in files)


def local_listing(hub: Any, model_id: str, commit: str) -> tuple[ListedFile, ...] | None:
    """Every file of the revision a download fetches, from local evidence only, or ``None``.

    A curated revision's manifest lists exactly the files it is fetched and loaded
    from. Otherwise files :func:`checkpoints.fetched` excludes are left out, so a
    snapshot that holds every fetched file is complete whether or not it also
    holds them.
    """
    manifest = manifest_for(model_id, commit)
    if manifest is not None:
        return tuple(ListedFile(one.path, one.size) for one in manifest.files)
    tree = cached_tree(hub, model_id, commit)
    if tree:
        return tuple(one for one in tree if fetched(one.path))
    record = recorded_digests(digest_records_dir(), model_id, commit)
    if record is not None and record.files:
        return tuple(ListedFile(one.path, None) for one in record.files)
    return None


def snapshot_inventory(model_id: str, commit: str, *, hub: Any = None) -> WeightsCache:
    """What the shared cache holds of that snapshot, from local evidence only.

    ``hub`` is the caller's ``huggingface_hub``, so the answer comes from the same
    library the caller downloads with.

    Raises:
        LocalInferenceUnavailable: ``huggingface_hub`` is not installed, or cannot
            say what its cache holds.
    """
    hub = _inspecting(hub)
    damaged = recorded_damage(model_id, commit)
    listing = local_listing(hub, model_id, commit)

    if listing is None:
        folder = _snapshot_folder(hub, model_id, commit)
        held = [
            path
            for path in _files_under(folder)
            if folder is not None and fetched(path.relative_to(folder).as_posix())
        ]
        cached = sum(_size(one) for one in held)
        if damaged:
            status = WeightsAvailability.DAMAGED
        elif held:
            status = WeightsAvailability.UNVERIFIED
        else:
            status = WeightsAvailability.MISSING
        return WeightsCache(status=status, files_damaged=len(damaged), bytes_cached=cached)

    missing = 0
    cached = 0
    for one in listing:
        found = _cached_file(hub, model_id, one.path, commit)
        if found is None:
            missing += 1
        else:
            cached += _size(found)
    sizes = [one.size for one in listing]
    total = sum(size for size in sizes if size is not None) if None not in sizes else None
    if damaged:
        status = WeightsAvailability.DAMAGED
    elif missing == 0:
        status = WeightsAvailability.AVAILABLE
    elif missing == len(listing):
        status = WeightsAvailability.MISSING
    else:
        status = WeightsAvailability.INCOMPLETE
    return WeightsCache(
        status=status,
        files_expected=len(listing),
        files_missing=missing,
        files_damaged=len(damaged),
        bytes_cached=cached if total is None else min(cached, total),
        bytes_total=total,
    )


def missing_files(model_id: str, commit: str, *, hub: Any = None) -> tuple[str, ...]:
    """The listed files of that snapshot the cache does not hold, from local evidence.

    Empty where nothing lists the revision. Raises what :func:`snapshot_inventory` does.
    """
    hub = _inspecting(hub)
    listing = local_listing(hub, model_id, commit) or ()
    return tuple(
        sorted(one.path for one in listing if _cached_file(hub, model_id, one.path, commit) is None)
    )


def require_safetensors_snapshot(model_id: str, commit: str, *, hub: Any = None) -> None:
    """Refuse a load whose cached snapshot holds no safetensors weights, on local evidence.

    The load itself passes ``use_safetensors=True`` and would refuse such a snapshot
    too; this names the reason. A snapshot with no local evidence at all is left to
    the load, which reports it as not set up.

    Raises:
        InferenceSecurityRestricted: the revision lists no safetensors weights, or
            the snapshot holds a checkpoint in another format and none in safetensors.
        LocalInferenceUnavailable: ``huggingface_hub`` cannot say what its cache holds.
    """
    directory = Path(model_id)
    if directory.is_dir():
        _require_safetensors_in(directory, model_id, commit)
        return
    hub = _inspecting(hub)
    try:
        if any(_cached_file(hub, model_id, name, commit) for name in SAFETENSORS_WEIGHTS):
            return
    except ValueError:
        # Not a repository id the library accepts; the load reports that itself.
        return
    listing = local_listing(hub, model_id, commit)
    if listing is not None:
        require_safetensors((one.path for one in listing), model_id, commit)
        return
    folder = _snapshot_folder(hub, model_id, commit)
    if folder is not None:
        _require_safetensors_in(folder, model_id, commit)


def _require_safetensors_in(folder: Path, model_id: str, commit: str) -> None:
    held = [path.relative_to(folder).as_posix() for path in _files_under(folder)]
    if not any(name in SAFETENSORS_WEIGHTS for name in held) and not all(
        fetched(name) for name in held
    ):
        raise refusal(model_id, commit)


def _cached_file(hub: Any, model_id: str, filename: str, commit: str) -> Path | None:
    found = hub.try_to_load_from_cache(
        repo_id=model_id,
        filename=filename,
        cache_dir=str(hub_cache_dir()),
        revision=commit,
    )
    if not isinstance(found, str):
        return None
    path = Path(found)
    return path if path.is_file() else None


def _inspecting(hub: Any) -> Any:
    found = imported("huggingface_hub") if hub is None else hub
    if not callable(getattr(found, "try_to_load_from_cache", None)):
        raise LocalInferenceUnavailable("this huggingface_hub cannot say what its cache holds")
    return found


def _snapshot_folder(hub: Any, model_id: str, commit: str) -> Path | None:
    """Where the library keeps that commit's snapshot, or ``None`` if it cannot say."""
    if not isinstance(hub, ModuleType):
        return None
    try:
        name = import_module(f"{hub.__name__}.file_download").repo_folder_name(
            repo_id=model_id, repo_type="model"
        )
    except (ImportError, AttributeError):
        return None
    return hub_cache_dir() / name / "snapshots" / commit


def _files_under(folder: Path | None) -> list[Path]:
    held: list[Path] = []
    if folder is None:
        return held
    try:
        for base, _dirs, names in os.walk(folder):
            held.extend(path for name in names if (path := Path(base) / name).is_file())
    except OSError:
        return held
    return held


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0
