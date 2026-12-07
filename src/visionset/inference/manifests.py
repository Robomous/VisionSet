# usage: from visionset.inference.manifests import manifest_for, manifest_digests
"""The artifact manifests of the curated checkpoints, read from this package's data files.

One JSON file per checkpoint revision under ``checkpoint_manifests/``, in
:class:`~visionset.kernel.domain.ArtifactManifest`'s shape less ``evidence``. The
evidence is the curated entry's own (``CuratedModel.evidence``), so what was read
about a revision is stated once, beside the entry that offers it, and the file
states what the revision is, byte for byte. A manifest is composed only for a
revision an installed driver curates; a data file nobody curates describes
nothing VisionSet offers.

Every consumer of a curated revision's files reads them here: the files a download
fetches, the size it is quoted at, the listing that decides whether a cached
snapshot is complete, the digests an integrity check compares against, and the
file set a load checks before it reads anything. A revision with no manifest keeps
the Hub-listing path those consumers had before.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any, Final

from visionset.inference.digests import Digest, PublishedDigest
from visionset.kernel.domain import ArtifactKind, ArtifactManifest, CuratedModel

MANIFESTS_DIR: Final = Path(__file__).with_name("checkpoint_manifests")


@cache
def _declared() -> dict[tuple[str, str], dict[str, Any]]:
    declared: dict[tuple[str, str], dict[str, Any]] = {}
    for path in sorted(MANIFESTS_DIR.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        key = (raw["model_id"], raw["revision"])
        if key in declared:
            raise ValueError(f"{path.name} declares {key[0]} at {key[1]} a second time")
        declared[key] = raw
    return declared


def _curated(model_id: str, revision: str) -> CuratedModel | None:
    from visionset.inference.registry import registered

    for provider in registered().providers.values():
        for entry in provider.curated:
            if entry.model_id == model_id and entry.model_revision == revision:
                return entry
    return None


def compose(raw: dict[str, Any], entry: CuratedModel) -> ArtifactManifest:
    """One data file and the curated entry it describes, as the kernel value.

    Raises:
        ValueError: the file is not a checkpoint manifest of that entry, its
            adapter is not the entry's family, or it claims ``curated`` while the
            entry's evidence does not admit it.
    """
    if entry.evidence is None:
        raise ValueError(f"{entry.model_id} is curated without evidence; it has no manifest")
    manifest = ArtifactManifest.model_validate({**raw, "evidence": entry.evidence})
    if (manifest.model_id, manifest.revision) != (entry.model_id, entry.model_revision):
        raise ValueError(f"{manifest.model_id}: the manifest is not of the curated revision")
    if entry.source_revision is not None:
        if manifest.kind is not ArtifactKind.ONNX:
            raise ValueError(f"{manifest.model_id}: a curated conversion's manifest is onnx")
        if manifest.source.revision != entry.source_revision:
            raise ValueError(f"{manifest.model_id}: the manifest converts another source commit")
    elif manifest.kind is not ArtifactKind.CHECKPOINT:
        raise ValueError(f"{manifest.model_id}: a curated checkpoint's manifest is a checkpoint")
    elif manifest.source.repository != f"https://huggingface.co/{entry.model_id}":
        raise ValueError(f"{manifest.model_id}: the source is the Hub repository of the model")
    if manifest.adapter.name != entry.family:
        raise ValueError(
            f"{manifest.model_id}: the adapter {manifest.adapter.name!r} is not the "
            f"entry's family {entry.family!r}"
        )
    return manifest


def manifest_for(model_id: str, revision: str) -> ArtifactManifest | None:
    """The manifest of that exact revision, when an installed driver curates it.

    Raises:
        ValueError: a shipped data file does not describe its entry; see :func:`compose`.
    """
    raw = _declared().get((model_id, revision))
    if raw is None:
        return None
    entry = _curated(model_id, revision)
    return None if entry is None else compose(raw, entry)


def manifest_digests(manifest: ArtifactManifest) -> tuple[PublishedDigest, ...]:
    """What an integrity check compares the snapshot against: every listed file's SHA-256."""
    return tuple(
        PublishedDigest(path=one.path, digest=Digest.SHA256, value=one.sha256)
        for one in manifest.files
    )
