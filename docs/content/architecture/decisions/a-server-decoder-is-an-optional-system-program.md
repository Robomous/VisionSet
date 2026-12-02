# A server decoder is an optional system program

Status: **accepted** ([#1456](https://github.com/Robomous/VisionSet/issues/1456),
[#1469](https://github.com/Robomous/VisionSet/issues/1469), amended by
[#1471](https://github.com/Robomous/VisionSet/issues/1471) on 2026-12-02). It replaces the rule that VisionSet
decodes video in the browser and nowhere else
([#967](https://github.com/Robomous/VisionSet/issues/967)).

A clip can now be ingested on the machine that runs VisionSet, as well as in the browser. The server
decodes it with the system's own FFmpeg, run as a separate program behind one port. FFmpeg is
optional, never bundled and never installed by VisionSet, and the browser import stays a complete
workflow of its own.

## The rule

- **One port, one adapter.** The kernel declares `VideoDecoder`
  (`src/visionset/kernel/ports/video_decoder.py`): `identity()`, `probe(path)` and
  `extract(request, should_stop)`. The only implementation is `FfmpegDecoder` in
  `src/visionset/video/ffmpeg_decoder.py`, the one module that may name or start `ffmpeg` and
  `ffprobe`. The kernel never imports it; a surface hands a decoder to `VideoIngestService`.
- **A subprocess, never a library.** The adapter runs the programs with an argument list, never a
  shell. No Python binding to a decoding library is a dependency, and none may become one.
- **Optional and found, never shipped.** The programs come from `PATH`, or from the paths in
  `VISIONSET_FFMPEG` and `VISIONSET_FFPROBE`. FFmpeg 6.1 or newer is required. When they are
  missing the ingest is refused with `VIDEO_DECODER_UNAVAILABLE` before anything is written, and the
  message names what is missing, how to install it and the override variables.
- **Started only when asked.** Importing VisionSet, building the server, and constructing a decoder
  start no program. A program starts when a person asks for a video ingest.
- **The same session as the browser.** A server ingest is another client of the video-import
  session: `start` with the probed metadata and the decoder's identity, `append_frames`, then
  `commit`, under every check that session already makes. Any failure or cancellation after `start`
  aborts the session, so no frame reaches the project.

## Why the rule changed

Browser-only decoding left the CLI, MCP and REST with no way to ingest a clip, and so no way to
produce frame positions for a sequence split
([A sequence split cuts contiguous blocks](a-sequence-split-cuts-contiguous-blocks.md)) without a
browser in the loop. A subprocess behind a port gives those surfaces a path without making a decoder
a dependency of the distribution.

## Options not chosen

- **A Python binding (PyAV or similar).** A native decoding library in the dependency graph, with
  wheels that bundle their own codec builds, and every update held by the dependency cool-down. It
  would also make decoding a condition of installing VisionSet.
- **Bundling FFmpeg.** Large platform-specific artifacts, and licence obligations that depend on how
  the build was configured. The installed system program carries its own.
- **A decoder plugin interface.** The port is that seam. A second decoder is a second adapter behind
  `VideoDecoder`, added when one is needed.

## Determinism

The promise is **same decoder identity and same configuration give the same frames and hashes**,
not byte-identical output across decoders or versions. `DecoderIdentity` is the program name, its
reported version and the fixed settings (frame selection, scaler, JPEG quantizer, thread count, pixel
format, bit-exact output). It is stored as `VideoProvenance.materializer`, beside the
`policy_version`, exactly where the browser records its own decoder. Two imports of one clip by two
FFmpeg builds can differ in bytes; the provenance says why.

Frame selection matches the browser's: ordinal `k` is the grid point `k / extraction_fps` seconds
after the first frame, drawn as the last frame presented at or before it, compared in exact
rationals. `source_timestamp` is that frame's real presentation time, read back from the decoder
rather than computed. The grid and the expected count are the kernel's own functions, so the session
accepts every frame and counts the import complete only when every grid point arrived.

## Amendment, 2026-12-02: selective sampling

A server ingest can now take several ranges, or exact counts, instead of one window at a rate
([#1471](https://github.com/Robomous/VisionSet/issues/1471)). The port, the adapter, the security
model and the resource bounds above are unchanged; one session and one batch still hold the whole
selection. What is added:

- **Ranges at a rate.** A list of half-open `[start, end)` ranges is canonicalized as the browser's
  is (clamped to the clip, sorted, overlapping and touching ranges merged) and sampled on the same
  global `k / extraction_fps` grid, so a point inside two spellings of one range is drawn once.
- **Exact counts.** A range may instead carry a count `n`, or a whole clip a `sample_count`. Sample
  `i` of `n` in `[a, b)` is requested at `a + i * (b - a) / n`, in exact rationals, and `b` itself
  is never requested. Counted ranges are never clamped or merged, must be disjoint and must lie
  inside the clip, because either change would alter the count asked for. Every range carries a
  count or none does, and a count source takes no rate.
- **Requested and actual times are both kept.** The decoder draws the last frame presented at or
  before each requested time, as on the grid. `requested_timestamp` is the asked-for time and
  `source_timestamp` the presentation time actually drawn, so a variable-frame-rate clip shows the
  difference rather than hiding it.
- **Positions keep their gaps.** An exact-count source numbers samples on a lattice at each range's
  own spacing, never compacted: a gap between ranges leaves positions unused and position order is
  time order, which is what sequence grouping and splitting read. For a count source,
  `block_size` therefore counts positions at that range's spacing, not a fixed span of seconds.
- **Refused, not invented.** Two requests that resolve to the same decoded frame, or a count the
  clip cannot supply with distinct frames, fail with `VIDEO_DECODE_FAILED` and abort the session. No
  frame is repeated or synthesized to reach a count.
- **Counts are occurrences, not unique assets.** Identical pixels in different frames collapse to
  one asset with one occurrence per request, as any content-addressed ingest does.
- **Provenance.** A count source stores `extraction_fps: null` and `sample_counts` beside its
  ranges. `SAMPLING_POLICY_VERSION` is unchanged: the grid rule did not change, and a count source
  is told apart by its own field. Determinism is the same promise as above: same decoder identity
  and same request give the same frames, and nothing across decoders or versions.

Blocks do not remove temporal leakage. A split on blocks keeps each block in one fold, but adjacent
frames can still fall either side of a block boundary, as `sequence_boundaries` reports; closer
samples (a high count in a short range) make that worse.

Exact counts are a server-ingest capability only. The browser's timeline still offers ranges at a
common rate and no counts, and no browser control for exact counts is provided.

## Security model

The input is a file path the surface has already decided may be read; authorizing a path is each
surface's concern, not the decoder's.

- The path must resolve to an existing **regular file**. URLs and protocol spellings (`pipe:`,
  `concat:`, `http://`), directories, FIFOs and devices are refused before a program starts. The
  file is passed as `file:<absolute path>`, which no option parser or protocol prefix can claim.
- `-protocol_whitelist file` and a fixed `-format_whitelist` of video containers: no network
  protocol, no playlist, concat list or image sequence that would open further files.
- `-nostdin`, and audio, subtitle and data streams are dropped.
- The program runs in its own process group. On cancellation, error, timeout or an abandoned
  iterator the group is killed and the process reaped; its temporary directory is always removed.
- Error messages name the file by its basename, never its absolute path.

## Resource bounds

- The existing session limits apply unchanged: `MAX_IMPORT_FRAMES`, `MAX_FRAME_PIXELS` and
  `MAX_OPEN_IMPORTS`, all checked at `start` before a frame is drawn.
- Each frame is capped at the session's byte ceiling while it is still being read.
- Frames stream from the program's output and are staged in chunks of 16, so memory stays bounded
  whatever the clip's length. Stderr is kept to a bounded tail.
- A wall-clock bound of two minutes plus ten seconds for each second of clip decoded, after which
  the program is killed and the ingest fails with `VIDEO_DECODE_FAILED`.

## What this forbids

- importing a decoding library, or adding one as a dependency or extra;
- bundling or installing FFmpeg in the distribution, an image or a workflow;
- starting a decoder program from any module other than the adapter, or at import time;
- a server ingest that writes assets outside the video-import session, or that leaves an open
  session or staged frames behind when it fails;
- promising byte-identical frames across decoder builds.

## What would go wrong without it

A library binding would make every installation carry a decoder and wait on its releases. A second
ingest path beside the session would need its own grid, completeness and cleanup rules, and would
drift from the browser's. Without the identity in provenance, two batches of one clip that differ in
bytes would have no recorded reason to. Without the path and protocol limits, a crafted file name or
playlist could make the decoder read files or URLs nobody named.

The `test_no_server_video_decoder.py` and `no_server_video_decode.test.mjs` guards enforce the
import-time and naming parts of this rule.
