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
- **The revision pins.** A model revision is a 40-digit lowercase hex commit or a 64-digit
  lowercase hex SHA-256, the repository's own rule for naming weights; `main`, `latest` or a tag is
  refused with `EmbeddingInvalid`, because it would name different weights under the same key.
- **A region is keyed on its annotation and its occurrence.** An annotation a track observes is
  keyed on the occurrence of that observation, derived when the request names none; naming any other
  occurrence is `AnnotationNotAtOccurrence`, and an annotation on no track takes none. A later
  per-occurrence feature can build on the key without changing it.
- **Only pixels are embedded.** A subject must be on an image asset, and a region must not be a 3D
  geometry (a cuboid or a 3D polyline), which has no region of pixels without a calibration.
- **A vector is bounded and checked twice.** At most 16,384 values, at most 10,000 subjects in a
  request, and one dimension per model within a request. The provider's arrays are copied and
  validated again before anything is written, so a vector changed after it was built cannot store a
  non-finite value. A provider exception that is not a `VisionSetError` propagates, with nothing
  written.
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
- **The row is `(key, asset_id)`.** Within one project an asset's content hash is unique, so two
  assets share a key only across projects, and each keeps its own descriptor.

## Accepted limits

Negative zero is written as zero and an equivalent run-length encoding of a mask is a different
geometry hash, so a vector is recomputed for either; both are cheap and neither is wrong.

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
