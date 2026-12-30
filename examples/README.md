# VisionSet examples

Runnable examples. Never commit example media — every image here is generated at runtime,
and `**/workspace-data/` is git-ignored by design.

The SDK and ingest examples drive the SDK. The HTTP, CLI and MCP ones drive the same cycle over each
of the three surfaces, which is M3's exit criterion: one kernel, reachable three ways.
`thirty_minute_flow.py` is **M6's gate** — the vision document's success metric, run against the installed wheel.

| Example | What it shows |
| --- | --- |
| [`sdk_end_to_end.py`](sdk_end_to_end.py) | The whole cycle in one pass: workspace → project → schema → synthetic frames → batch → jobs → annotations → curated trunk → verified release |
| [`ingest_end_to_end.py`](ingest_end_to_end.py) | Where assets come from: a folder of 50 photographs → 50 deduplicated assets → approved batch of 2 jobs, plus a re-run that creates nothing, a second folder that overlaps it, and a stray file that is not an image. |
| [`http_end_to_end.py`](http_end_to_end.py) | The same cycle over HTTP, against a real server on a real port with a bearer token — including the multipart upload and the launch-and-poll ingest. `urllib` only: no `httpx`, no `requests`, no `curl`. |
| [`cli_end_to_end.sh`](cli_end_to_end.sh) | The same cycle from a shell, using nothing but the `visionset` command: init → project → schema → ingest → batch → jobs → release → export, with the `--json` shapes asserted and one deliberate refusal. No media binary, no `jq`, no server. |
| [`thirty_minute_flow.py`](thirty_minute_flow.py) | The promise, executable: 50 photographs → 50 boxes → a verified release → a YOLO dataset `ultralytics` agrees to load. Every stage named, timed, and asserted against a wall-clock ceiling. `ultralytics` optional. CI runs it from the wheel in an empty venv. |
| [`task_workflows.py`](task_workflows.py) | Nine labeling tasks, each from generated media through review, curation, a grouped split, a recipe where allowed and a preflight to an export that a tool other than VisionSet reads: `ultralytics`, `pycocotools`, `motmetrics`, `torch` and `pykitti` when installed, the example's own readers otherwise. A tenth run, `augmentation`, exports imbalanced detection through a preset, a class balance and a label-reading crop, refused without consent and checked train-only against a plain export. |
| [`mcp_end_to_end.py`](mcp_end_to_end.py) | The same cycle over MCP stdio, spawning `visionset mcp` and speaking JSON-RPC down its pipe — including looking at a preview and scaling the box back into the asset's own pixels. |
| [`analytics_workflows.ipynb`](analytics_workflows.ipynb) | Five analytics questions through the SDK, in a notebook: profile a dataset, compare its folds, inspect small objects, check your own limits, trace an export. |
| [`analytics_workflows.sh`](analytics_workflows.sh) | The same five questions through the CLI with `--json`. |

## Running the SDK end-to-end example

```bash
uv run python examples/sdk_end_to_end.py            # into examples/workspace-data/sdk-e2e
uv run python examples/sdk_end_to_end.py ./scratch  # or wherever you like
```

It needs nothing but the package: no server, no CLI, no file the repository had to ship. The
six 64×48 frames come from a short PNG encoder built out of `zlib` and `struct` — fixed bytes,
so the release's split folds are the same on every machine.

With no argument it writes into `examples/workspace-data/sdk-e2e` and clears a previous run
first — but only after confirming that directory holds nothing except a workspace. A
destination you name yourself is never removed automatically.

The workspace is left on disk when the run ends, so you can open it again and look around:

```python
from visionset.kernel.services import ProjectService, ReleaseService, WorkspaceService

with WorkspaceService.open("examples/workspace-data/sdk-e2e") as workspace:
    projects = ProjectService(workspace)
    dataset = projects.get_dataset(projects.list()[0].id)
    for release in ReleaseService(workspace).list(dataset.id):
        print(release.tag, release.asset_count, release.manifest_hash)
```

## Running the ingest example

```bash
uv run python examples/ingest_end_to_end.py            # into examples/workspace-data/ingest-e2e
uv run python examples/ingest_end_to_end.py ./scratch  # or wherever you like
```

Same destination rules as above. It needs no media binary at all: video import is a browser
capability now ([`docs/content/ingest.md`](../docs/content/ingest.md)), so an ingest example has
nothing left to shell out to and generates only stills, with Pillow.

It leaves a project holding 58 assets: 50 photographs from `incoming/` into an approved batch of
two jobs — where a stray file in that same folder is deliberately not an image, so the run's
per-file report has something in it — plus 8 new assets from a second folder, `incoming-2/`, whose
other 2 files are byte-identical to ones already ingested and collapse into what is already known.

```python
from visionset.kernel.services import IngestService, ProjectService, SourceService, WorkspaceService

with WorkspaceService.open("examples/workspace-data/ingest-e2e") as workspace:
    project = ProjectService(workspace).list()[0]
    ingest = IngestService(workspace)
    for source in SourceService(workspace).list(project.id):
        for job in ingest.list(source.id):
            print(source.kind.value, job.state.value, job.processed, job.total, job.failures)
```

## Running the HTTP end-to-end example

```bash
uv run python examples/http_end_to_end.py            # into examples/workspace-data/http-e2e
uv run python examples/http_end_to_end.py ./scratch  # or wherever you like
```

Same destination rules as above. It creates a workspace, mints one token, then starts
`visionset server` on an unused loopback port and does everything else through `urllib` — four
images uploaded as multipart, an ingest launched with 202 and polled to completion, two jobs
annotated, a release published and verified, an archive downloaded, and one request sent
without the token to prove it is refused.

It leaves a workspace at `<destination>/ws` and two downloads at `<destination>/downloads/`:
the release manifest, whose bytes hash to the release's own `manifest_hash`, and the export
archive. Serve it again yourself and keep going:

```bash
visionset server --workspace examples/workspace-data/http-e2e/ws
curl -s -H "Authorization: Bearer $(visionset token create --name scratch \
  --workspace examples/workspace-data/http-e2e/ws)" localhost:8000/projects
```

## Running the CLI end-to-end example

```bash
uv run bash examples/cli_end_to_end.sh            # into examples/workspace-data/cli-e2e
uv run bash examples/cli_end_to_end.sh ./scratch  # or wherever you like
```

Same destination rules as above. `uv run bash` rather than plain `bash` is the one requirement: it
puts the virtualenv's `bin/` on `PATH`, so `visionset` and `python3` are the same installation.

It leaves a workspace at `<destination>/ws` — beside its inputs rather than over them, because
`init` refuses a directory that already holds something — with one project, one schema version, six
assets in a completed batch, and a verified `v1.0` release carrying no annotations.

```bash
export VISIONSET_WORKSPACE=examples/workspace-data/cli-e2e/ws
visionset release list --project road-signs --json | python3 -m json.tool
visionset release verify v1.0 --project road-signs && echo "still intact"
```

## Running the MCP end-to-end example

```bash
uv run python examples/mcp_end_to_end.py            # into examples/workspace-data/mcp-e2e
uv run python examples/mcp_end_to_end.py ./scratch  # or wherever you like
```

Same destination rules as above, and the same one requirement as the CLI example: `visionset`
has to be on `PATH`, because this spawns `visionset mcp --workspace <root>` — the exact command
you would put in an MCP client's configuration — and talks to it over its stdin and stdout.

The frames are 640×480 on purpose. `get_asset_image` sends a preview capped at 256 pixels on
its long edge, so what the client sees is 256×192 and the `scale` it gets back is 2.5. Every
box the example submits is multiplied by it; a client that skipped that step would write
annotations that are individually plausible and uniformly wrong.

It leaves a workspace at `<destination>/ws`, its inputs at `<destination>/incoming/` and the
export at `<destination>/export/`. Point a real agent at it:

```bash
visionset mcp --workspace examples/workspace-data/mcp-e2e/ws
```

[`docs/content/examples.md`](../docs/content/examples.md) walks through what each stage of these examples does
and why.

## Running the thirty-minute flow

```bash
uv run python examples/thirty_minute_flow.py            # into ./thirty-minute-flow
uv run python examples/thirty_minute_flow.py ./scratch  # or wherever you like
```

This is the one example that is also a **gate**. CI's `30-minute flow (wheel, end to end)` job
builds the wheel, installs it into an empty virtual environment together with `ultralytics`, and
runs this file from a working directory that is not the repository — so what it exercises is what
`pip install visionset` gives somebody, entry points and plugin discovery included.

Locally it runs against the source tree and skips the `ultralytics` check when the library is not
installed, saying so. `tests/examples/test_thirty_minute_flow.py` runs the same file in process on
every push, which is the cheap half; the wheel half is the expensive one and lives in CI.

## Running the task workflows

```bash
uv run python examples/task_workflows.py            # into examples/workspace-data/task-workflows
uv run python examples/task_workflows.py ./scratch --only tracking,point-cloud
uv run python examples/task_workflows.py ./scratch --only augmentation --train
uv run python examples/task_workflows.py ./scratch --train
```

One project per task: classification, detection, instance and semantic segmentation, oriented
boxes, pose, 2D lanes, video tracking and point-cloud cuboids, plus `augmentation`: detection
exported through the `detection` preset, an `object_safe_crop` and a `uniform` balance. Stills, clip frames and PCD scans
are generated at run time. Each third-party reader that is not installed is reported as
`skipped`; `VISIONSET_REQUIRE_READERS=1` makes that a failure. `--train` adds one CPU epoch per
`ultralytics` task and a short `torch` loop over the semantic masks.
[`docs/content/examples.md`](../docs/content/examples.md#every-task-end-to-end) says how to install
the readers, what each one checks and what a recorded run showed.

## Running the analytics workflows

```bash
uv run bash examples/analytics_workflows.sh            # into examples/workspace-data/analytics-workflows-cli
uv run bash examples/analytics_workflows.sh ./scratch  # or wherever you like
```

Same destination rules as above. Open `analytics_workflows.ipynb` from this folder in any notebook
editor whose kernel has `visionset` installed; it writes to
`examples/workspace-data/analytics-workflows`. Commit it without outputs.

Both use [`analytics_fixture.py`](analytics_fixture.py), which draws 20 images, labels them and
publishes a release. It states its counts, so the examples can check every answer. The script leaves
each `--json` answer in `<destination>/answers/` and the export in `<destination>/export/`.
[`docs/content/analytics-workflows.md`](../docs/content/analytics-workflows.md) explains each
workflow, its costs and its limits.
