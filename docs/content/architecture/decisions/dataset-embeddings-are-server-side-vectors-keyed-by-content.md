# Dataset embeddings are server-side vectors keyed by content

Status: **accepted** ([#1769](https://github.com/Robomous/VisionSet/issues/1769)). The kernel
half is in force: the domain, the port, the table and the service. No route, CLI command or MCP
tool exposes it yet.

The server may persist a float vector for an image asset, or for one region of it, and keep it
beside the asset. A vector is a derived value, never a label: it is stored, never edited, and
nothing that writes one can change an annotation, an asset or a stored vector.

## The boundary with the browser tensor

[The image embedding stays in the worker](the-image-embedding-stays-in-the-worker.md) forbids the
*browser's* SAM encoder tensor from crossing the worker boundary or outliving one prepared image.
That rule is about an interactive, per-click intermediate that is 4 MiB, valid for one image in one
tab, and worthless once the next image is prepared. It says nothing about the server. A dataset
embedding is a different object: a model's descriptor of an asset or region, computed in batch,
reused across sessions, and kept so the same input is never embedded twice. Neither rule relaxes
the other: the worker's tensor is still never returned to a caller, and a dataset vector is still
never sent to a browser worker or derived from one.

## The rule

- **The key is the identity.** A vector is addressed by a SHA-256 over domain-separated canonical
  bytes of the subject kind, the asset's content hash, for a region the annotation id, the
  occurrence and a hash of the geometry, and the model's id, revision and preprocessing hash. A
  changed asset, model revision, preprocessing or region geometry is a different key, so only the
  affected subjects are recomputed.
- **A region is keyed on its annotation and its occurrence.** Two occurrences of one track never
  share a vector, and a later per-occurrence feature can build on the key without changing it.
- **Stale is not deleted.** A vector whose key no longer matches anything stays, listed with the
  rest, and goes only when its asset does. There is no update and no delete on the repository.
- **The vector is a blob; the row is the descriptor.** The bytes are the self-describing
  little-endian `float32` encoding in
  [`embedding.py`](../../../../src/visionset/kernel/domain/embedding.py), stored in the
  content-addressed blob store, so equal vectors share one blob, and read back with a hash check.
  The table is `asset_embedding`, added by migration 39
  ([persistence](../../persistence.md)).
- **A provider never writes.** The `EmbeddingProvider` port takes a request that names each asset
  once with the regions wanted of it, and yields one vector per requested input in request order.
  It is its own port, not a variant of `predict`: what comes back is a vector, not a label.
- **The kernel has no numpy.** Values are held in a stdlib `array` of `float32`.

## What it rules out

A vector written into an annotation's attributes or any label table; a vector cached for a
browser; a service that deletes or transfers vectors when an asset or label changes; a key that
omits the model revision or the preprocessing hash, which would serve a vector the current model
would not produce.

## The capability value lands with the wire

`ModelCapability` is a closed enum that the OpenAPI document and the generated client both carry.
Adding an embedding capability to it changes those generated artifacts, so it is not added here.
It lands with the REST route that needs it, in a later change, together with the regenerated
contract.
