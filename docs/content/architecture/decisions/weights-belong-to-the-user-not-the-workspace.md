# Weights belong to the user, not the workspace

Status: **accepted** ([#1448](https://github.com/Robomous/VisionSet/issues/1448)). Implemented and
in force. Behaviour is documented in [inference](../../inference.md#fetching-weights), the shared
cache's internals in [the inference backend](../backend/inference.md#shared-weights-checks-repair-and-coordination),
and the workspace layout in [workspaces](../../workspaces.md).

This supersedes the pre-release decision that the model cache lives under the workspace, in
`<workspace>/models/`, recorded in the module docstring of `visionset/inference/weights.py` and in
[workspaces](../../workspaces.md) until 0.1.0. Its argument was that a workspace whose model
arrives with it is one that opens and works. In practice it did not: a backup already left
`models/` out, so a copied workspace arrived without its weights anyway, and every workspace
pinned to the same model paid for its own copy of gigabytes the library already caches once per
user.

## The rule

- **Model weights are a recoverable runtime dependency, not workspace content.** Every local
  operation - download, load, size, availability, integrity check and repair - uses the standard
  Hugging Face Hub cache of the user running the server or the CLI, as the installed
  `huggingface_hub` resolves it (`HF_HUB_CACHE`, `HF_HOME`, `XDG_CACHE_HOME`, then
  `~/.cache/huggingface/hub`). There is one cache, and no workspace fallback.
- **A workspace records the reference, never the bytes.** A connection keeps its model id and
  pinned revision, its configuration and whether this workspace set it up (`setup_state`);
  annotations keep the model id and revision they were made with. No weights and no symbolic
  links into the cache are written inside a workspace.
- **VisionSet's own records sit beside the cache, not in it.** Published digests, a lock per
  snapshot and damage verdicts live in `visionset-meta/<cache key>/`, the sibling of the Hub
  cache directory, keyed by the cache's absolute path, the repository and the revision. They
  share the cache's lifetime, so whatever makes the cache persistent - a home directory, a
  container volume - must hold both.
- **Usable now is read from the cache, every time.** `weights_cache` is computed from local
  evidence and never stored; `setup_state` says what this workspace did, not what the disk holds.
- **The cache is shared, so VisionSet is a careful tenant.** An integrity check is read-only;
  repair is explicit and replaces only the failing files of one snapshot; deleting a connection,
  a project or a workspace never deletes weights.

```mermaid
flowchart LR
    subgraph user["Runtime user (one machine, one cache)"]
        hub[("Hub cache<br/>hub/models--*/snapshots/&lt;commit&gt;")]
        meta[("visionset-meta/&lt;cache key&gt;<br/>digests, locks, verdicts")]
    end
    subgraph wsA["Workspace A"]
        connA["connection<br/>model id @ pinned revision<br/>setup_state"]
    end
    subgraph wsB["Workspace B"]
        connB["connection<br/>same model id @ revision"]
    end
    hfhub(["Hugging Face Hub"])
    backup[["backup / copy of a workspace<br/>metadata, blobs, exports<br/>no weights"]]
    other["another machine"]

    hfhub -->|"explicit download, network consent"| hub
    connA -->|"resolves at load"| hub
    connB -->|"reuses, no transfer"| hub
    hub --- meta
    wsA -->|"backup or transfer"| backup
    backup -->|"restore"| other
    other -->|"set up again: download,<br/>or offline from a complete<br/>snapshot already cached there"| hub
```

## Moving a workspace

A backup, a restore or a copied directory carries the references and none of the weights. On the
machine it lands on, each local connection is set up again. That set-up transfers nothing when the
cache there already holds the pinned revision, and it can run offline (`HF_HUB_OFFLINE=1`) only
when the cache holds the complete snapshot and local evidence lists every file of it - the
library's cached listing of the commit, or digests VisionSet recorded. Otherwise it needs the hub,
and for a gated model, access and a token on that machine. Nothing here promises that a
workspace's weights travel with it.

## Containers

A container's runtime user has a cache of its own. The development stack mounts one persistent
volume at the api's `HF_HOME`, owned by the uid the container runs as and separate from the
workspace mount, so `hub/` and `visionset-meta/` survive restarts and rebuilds together, and the
job workers the api spawns see the same cache. Images, wheels, backups and release artifacts never
contain weights or credentials; `HF_TOKEN` is read from the environment at run time.

## What this forbids

- writing weights, a cache, or a link into the cache anywhere under a workspace;
- a second cache, a VisionSet cache mode, or a fallback to `<workspace>/models/`;
- importing, migrating or deleting the obsolete `models/` directory of a pre-release workspace -
  removing it is the user's explicit step;
- deleting or rewriting shared cache contents from a check, a lifecycle delete or a cleanup;
- storing cache availability as workspace state;
- putting `visionset-meta/` on storage with a different lifetime than the Hub cache it describes;
- baking weights or tokens into an image, a wheel, a backup or a release artifact;
- documentation that promises a workspace's weights move with it.

## Why

The library already owns a content-addressed, revision-pinned cache with its own locking, and
every other tool a user runs reads it. A second copy per workspace cost disk and transfer for no
gain in reproducibility: reproducibility comes from the pinned revision and the recorded
provenance, which do travel with the workspace. What a shared cache costs instead is that other
writers exist, which is why checks are read-only, repair is targeted, and availability is read
rather than remembered.

## Amendment (#1506): a pinned conversion that is not a Hub snapshot

RTMPose's checkpoint is published as a PyTorch `.pth`, which VisionSet does not load, so its curated
entry is an ONNX file this project converted and publishes on `models.robomous.ai`. It is not a Hub
snapshot and cannot live in the Hub cache. Such a file is stored in `visionset-meta/<cache key>/artifacts/<model>/<revision>/`,
beside the records that already sit there. The rule above otherwise stands:

- it is the same per-user location with the same lifetime as the Hub cache, never a workspace, and
  there is no fallback or second mode;
- its checkpoint manifest pins its size and SHA-256 and names the upstream checkpoint's digest and
  the script that reproduces it, so the identity a connection records is as fixed as a Hub commit;
- downloads need the same consent, honour `HF_HUB_OFFLINE`, and accept only an `https` host
  (`VISIONSET_MODEL_HOST` may name another one) and only `https` redirects;
- a download keeps a file already in place only when its size and SHA-256 are the pinned ones;
- checks are read-only and deleting a connection deletes nothing here.

"A second cache" in the list above therefore means a second home for Hub snapshots. Pinned
conversions that are not Hub snapshots are covered by this amendment.
