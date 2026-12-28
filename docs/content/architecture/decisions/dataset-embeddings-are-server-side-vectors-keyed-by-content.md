# Dataset embeddings are server-side vectors keyed by content

Status: **accepted** ([#1769](https://github.com/Robomous/VisionSet/issues/1769), amended by
[#1747](https://github.com/Robomous/VisionSet/issues/1747)). The kernel half is in force: the
domain, the port, the table and the service, the SigLIP 2 driver, the
`visionset embed` commands, three REST routes and three MCP tools. The wire serves descriptors
only, and computes inside the request: one request names or resolves at most
`MAX_EMBEDDING_SUBJECTS` subjects, one process-wide embedder of the curated checkpoint serves
REST and MCP, and a lock lets one run use it at a time, so concurrent requests queue rather than
each loading the weights. The groups of a request are stored as each completes, so a failure
part way can leave earlier groups stored. It never downloads weights.

The server may persist a float vector for an image asset, or for one region of it, and keep it
beside the asset. A vector is a derived value, never a label: it is stored, never edited, and
nothing that writes one can change an annotation, an asset or a stored vector.

## The boundary with the browser tensor

[The image embedding stays in the worker](the-image-embedding-stays-in-the-worker.md) forbids the
*browser's* SAM encoder tensor from crossing the worker boundary or outliving the worker's bounded cache of prepared images.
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

## Region embeddings from confirmed labels (#1747)

- **The extraction rule is declared and keyed.** A `RegionExtraction` says how a region becomes
  model input: `context_margin` (a share of the region's width and height added on each side,
  default 0.1), `min_side` (pixels, default 32), `square` (default true) and `mask_outside`
  (default false). Its canonical hash is folded into the preprocessing identity of a region's key,
  so a changed rule is a new key and nothing stored is rewritten. Asset keys are unaffected.
- **The crop is computed once, in the kernel.** `region_crop` is pure and deterministic. The
  extent of the geometry grows by the margin, then to `min_side`, then to a square, each time
  around its centre; that span is rounded outwards to whole pixels, and the window is then slid
  inward to sit inside the asset (shrunk only when the asset is smaller), which can move the
  rounded edges. `RegionTarget.crop` hands the provider that window and, when `mask_outside` is
  set, the geometry's pixels inside it as column-major runs (first run background). Keypoints and
  polylines enclose no area and carry no mask, and their unlabeled vertices (visibility 0) are not
  part of the extent. A tag, an empty mask, a mask of another size than its asset, a path with no
  labeled vertex and an asset with no recorded size are refused with `EmbeddingInvalid`. Resizing
  and normalising stay the driver's and are declared by the model's `preprocessing_hash`.
- **Only confirmed labels are embedded.** A region is embedded only when a person confirmed the
  asset it is drawn on and nobody has written to it since. A confirmation is a job holding the
  asset at a `CONFIRMED_PROGRESS` state (`annotated`, `review_pending`, `accepted`) that a person
  moved it to (the move is stamped) or that its batch's completion settled. The asset is excluded
  when any job holds it `pre_labeled`, or when another job's stamped move is at least as new as
  every confirmation (an unstamped confirmation counts as oldest), the same ordering
  `confirmed_elsewhere` applies with its `_written_after`. `skipped`, `unannotated` and a state
  seeded at approval and never moved are not confirmations. The rule is about the asset, not each
  label's provenance: a model's label on an asset a person confirmed and nobody wrote to since is
  eligible. It inherits the unsettled gaps of the dataset-lifecycle-safety skill: annotations
  carry no timestamps, so a label added or edited in a batch without moving the asset's progress
  is invisible, and a seeded `annotated` state in a completed batch counts as confirmed, as it
  does in `confirmed_elsewhere`. Any other region is reported `excluded` with reason
  `not_confirmed`, never reaches the provider and stores nothing, so a bulk request can mix both.
  A whole-asset subject reads no label and is not subject to it. `EmbeddingService.embed_confirmed`
  embeds every eligible region of named assets or of a batch, in turns of at most 10,000; a
  region with no pixels to crop is reported `excluded` with reason `no_pixels` and does not stop
  the rest.
- **Invalidation is observable.** `listing` marks each stored vector of an asset `current` or
  stale against a model and an extraction rule: current means its key is one the asset or one of
  its annotations would get now. A moved box, a changed image, another model or rule and a deleted
  annotation all leave the old vector stale; it stays stored.
- **The tolerance is declared.** Identical inputs reproduce a vector within `EMBEDDING_TOLERANCE`
  (1e-5), applied as an absolute and a relative bound at once, `|a - b| <= tol + tol * |b|`, so
  vectors are not assumed to be normalised. The absolute term is the repeat-parity bound the
  repository's scripts use. `embeddings_within_tolerance` compares two vectors. The service
  stays exact: a stored key is reused, never recomputed and compared.

## The SigLIP 2 driver

`SiglipEmbedder` (`visionset.inference`) implements the port for the one curated, admitted
checkpoint, `google/siglip2-base-patch16-224` at its pinned commit. Any other id or revision, or an
entry whose admission is not `admitted`, is refused before a file is read. It loads through the
same local-cache-only path as classification, so missing weights are the usual not-set-up refusal
and nothing is ever downloaded.

- **The vector is the raw pooled image feature**, `get_image_features(...).pooler_output` in
  float32, not L2-normalised: the stored value is the model's own output, cosine similarity does
  not depend on its length, and a consumer wanting unit vectors divides by the norm. The model runs
  in `eval` mode under `torch.inference_mode`, never in half precision, on the device asked for.
- **What the model sees.** The image is decoded, turned upright by its EXIF orientation and
  converted to RGB. A 16-bit greyscale PNG is first scaled to 8 bits over its full range,
  `round(v / 257)`, so 65535 is white and a dark image stays dark; nothing is clipped, and there
  is no per-image contrast stretch, so the vector depends on the pixels alone. A 16-bit RGB or
  RGBA PNG is converted by Pillow itself, which drops the low byte. Bytes that decode to Pillow
  mode `I` or `F` have no defined white and are refused with `UNSUPPORTED_MEDIA`, and the
  request stores nothing; no stored asset decodes that way, so this is a safeguard. A region is exactly `RegionTarget.crop`, cut from that same 8-bit image: where the
  crop carries mask runs the pixels outside the region become mid grey (128), and a window that
  is not square is padded to a square with the same grey, centred. The checkpoint's image
  processor then resizes to 224 px and normalises. A whole asset reaches the processor as it is.
  A window outside the image, a mask of another size than its window and bytes that do not
  decode are refusals, not crashes.
- **The preprocessing hash** is the SHA-256 of the canonical JSON of the rules above (with a
  `scheme` version) and of the SHA-256 the curated manifest pins for the checkpoint's
  `preprocessor_config.json`. It needs no weights, so `embed list` works on a machine without
  them, and a changed rule or processor configuration is a new key. Scaling 16-bit greyscale
  instead of clipping it is scheme `visionset.siglip-embedder.v2`; a vector stored under v1 is
  under another key, so a request under v2 never reuses it and computes the vector again.
- **The device is not part of the key (#1845).** `EMBEDDING_TOLERANCE` is the repeat bound:
  the same request on the same device gives the same bytes. Another device, or the same
  subject in another batch on one GPU, gives a vector within a looser cross-device bound,
  cosine distance at most 1e-4 and `|a - b| / |b|` at most 1e-2, that
  `scripts/verify_real_embedding.py` measures on the real checkpoint and real photographs.
  The drift is PyTorch's default TF32 for cuDNN convolutions, which the embedder does not
  change: it reaches the patch embedding for some GPUs and batch shapes and not others, so a
  device in the key would not separate it, and it is three orders of magnitude below the
  distance between two different subjects. Vectors from another library version are not
  compared.

## Device drift, measured (#1845)

On 2026-12-12, `scripts/verify_real_embedding.py` embedded twelve frames of a 854 x 480 video
as 36 subjects (each frame whole, a box region under the default rule, a polygon region under
a masking rule) on the CPU, an RTX 4070 (`cuda:0`) and an RTX 5070 Ti (`cuda:1`): torch
2.15.0+cu132, CUDA 13.2, cuDNN 9.26, transformers 5.26.0, Python 3.13, float32, matmul
precision `highest` (no matmul TF32), cuDNN TF32 on (PyTorch's default), `cudnn.benchmark`
off. Each figure is the largest over the 36 vectors of 768 values; *tol used* is the largest
share of `EMBEDDING_TOLERANCE` a component uses under its rule, and norm-relative is
`|a - b| / |b|` over the whole vector.

| Compared | Max abs | Max norm-relative | Max cosine distance | Tol used |
| --- | --- | --- | --- | --- |
| a repeat on any one device | 0 | 0 | 2.2e-16 (rounding) | 0 |
| one image alone vs in the batch, CPU | 5.3e-6 | 7.7e-7 | 2.3e-13 | 0.18 |
| one image alone vs in the batch, `cuda:0` | 4.0e-3 | 2.8e-3 | 3.8e-6 | 348 |
| one image alone vs in the batch, `cuda:1` | 1.2e-5 | 5.8e-6 | 1.6e-11 | 0.72 |
| CPU vs `cuda:0` | 1.8e-5 | 7.0e-6 | 2.3e-11 | 0.84 |
| CPU vs `cuda:1` | 4.0e-3 | 2.8e-3 | 3.8e-6 | 349 |
| `cuda:0` vs `cuda:1` | 4.0e-3 | 2.8e-3 | 3.8e-6 | 350 |

The two closest different subjects were 8.3e-3 apart in cosine distance, and every vector's
nearest neighbour on the other side of every comparison was itself. With
`--cudnn-tf32 off` every row stays below 1.9e-5 absolute and 1e-10 in cosine distance, at most
1.53 times the tolerance, which names TF32 convolution as the cause. The embedder keeps PyTorch's default and does not turn cuDNN TF32 off: that would change the
vectors new GPU runs produce under unchanged keys, so it would need a preprocessing scheme bump
and stale every stored vector, and the flag is global to the process, so it would also change
every other model running in it. The opt-in test
`tests/inference/test_siglip_embedder_real.py` runs the same check on four frames when
`VISIONSET_REAL_WEIGHTS_CACHE` and `VISIONSET_EMBEDDING_FRAMES` are set.

## Accepted limits

Negative zero is written as zero and an equivalent run-length encoding of a mask is a different
geometry hash, so a vector is recomputed for either; both are cheap and neither is wrong.

Only a 16-bit greyscale PNG reaches the embedder with its 16 bits: ingest keeps PNG and JPEG as
they are, converts every other format to JPEG and refuses a converted file with
[greyscale deeper than 8 bits](../../media.md#greyscale-deeper-than-8-bits). Gallery thumbnails,
the pre-processing drivers and every other local provider scale a 16-bit greyscale PNG by the
same rule as the embedder. An HTTP connection's endpoint is sent the stored bytes and
decodes them itself, so what it makes of a 16-bit PNG is its own.

## What it rules out

A vector written into an annotation's attributes or any label table; a vector cached for a
browser; a service that deletes or transfers vectors when an asset or label changes; a key that
omits the model revision or the preprocessing hash, which would serve a vector the current model
would not produce.

## The capability value lands with the wire

`ModelCapability` is a closed enum that the OpenAPI document and the generated client both carry.
Adding an embedding capability to it changes those generated artifacts, so it is not added here.
No route needed it: the wire takes no model, since only the curated checkpoint is embedded, so
the value is still not added.
