# Workspaces written by the published betas

One pair per tag, read by `tests/kernel/test_workspace_upgrade.py` through
`tests/fixtures/released_workspaces.py`:

- `<tag>.sql` is the workspace's `visionset.db` as `sqlite3`'s `iterdump()` text, taken after a
  WAL checkpoint, so it holds every row the tag wrote and loads with `executescript`.
- `<tag>.json` is what the workspace has to read back as: stamp, project, assets, dataset members,
  annotations, releases, the seeds its images were drawn from, and the release manifests'
  text keyed by digest.

No blob is committed. The images are `png(seed)` from `released_workspaces.py`, which is pure
standard library, so the test draws them again and checks their digests first.

## How they were made

For each of `v0.0.1-beta.1` … `v0.0.1-beta.6`, `v0.1.0`, `v0.2.0`, `v0.3.0` and `v0.3.1`, `git archive <tag> src` was extracted outside the
repository and a one-off script ran **that tag's own SDK** (`PYTHONPATH=<tag>/src`, on the
current lockfile's dependencies, which every tag accepted):

1. `WorkspaceService.init`, `ProjectService.create("upgrade-matrix")`, and schema version 1 with
   one bbox class `sign` carrying an optional boolean `occluded`.
2. `SourceService.register_images` and `IngestService.ingest` over three `png(seed)` files,
   seeds 1–3.
3. Approve and start the batch (`BatchService.start`; a job start is refused before it), then start and work the one job: two boxes on seed 1, one on seed 2, all marked
   `annotated`; seed 3 marked `skipped`. Complete the job and the batch, promote it, and
   publish release `v1.0`.

Two things were not left to the tag's defaults:

- Workspaces were initialized with an image processor whose `thumbnail` raises
  `UnsupportedMedia`, the soft failure ingest already tolerates, so every `thumbnail_hash` is
  NULL. A thumbnail is a JPEG from the installed libjpeg, which no test could redraw.
- The images and workspace were bind-mounted at `/mnt/fixture/` (beta.1 to beta.5) or created
  under `/dev/shm/fixture/` where no mount was possible (beta.6, v0.1.0, v0.2.0, v0.3.0, v0.3.1), so the paths the
  database and manifests record name no developer's machine.

The only API difference between the tags was `LabelClass(geometry=...)` in beta.1 and beta.2
against `geometries=(...)` from beta.3. beta.1 and beta.2 stamp 12 of the numbering the generation-1
baseline replaced before 0.0.1b3, which this build converts when it opens them; beta.3
stamps 18, beta.4 20, beta.5 26, beta.6 30, v0.1.0 31, v0.2.0 37, and v0.3.0 and v0.3.1 45.

beta.6, v0.1.0, v0.2.0, v0.3.0 and v0.3.1 also hold one `http` inference connection (`fixture-endpoint`,
an unresolvable `.invalid` URL, no credential), so its dump covers that table; the expectations
file does not read it back. `test_every_published_tag_has_a_fixture` compares `git tag` with the
fixtures, so a new release needs its pair here before the suite passes in a checkout that has
tags.

Never regenerate a fixture to make a failing test pass: the point of each one is that a
released build wrote it.
