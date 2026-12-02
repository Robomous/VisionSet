# Installing VisionSet

A VisionSet wheel includes the Python SDK, REST API, CLI, MCP server, and compiled browser app. The
base install needs Python 3.11 or newer and disk space for the workspace database and stored copies
of your assets. Use a browser to open the app or import video. The package classifiers list
Python 3.11 to 3.14. Python 3.15 is built and installed by CI's wheel job only. The full test suite runs on
one interpreter, and the `mlflow` extra does not install on 3.15; see the
[support matrix](support-matrix.md#platforms-and-runtimes).

## Install

Install the published release from [PyPI](https://pypi.org/project/visionset/):

```bash
uv tool install visionset
```

To install into an active Python environment, use `python -m pip install visionset`.

This documentation follows `main`, which includes changes after the published release. To use the
features documented here, build the wheel from the current checkout. The source build also needs
`uv`, pnpm, and the Node version in [`.nvmrc`](../../.nvmrc).

```bash
git clone https://github.com/Robomous/VisionSet
cd VisionSet
uv sync --locked
pnpm install --frozen-lockfile
bash scripts/build_dist.sh
uv tool install --reinstall dist/visionset-*.whl
```

The [build script](../../scripts/build_dist.sh) compiles and bundles the browser app before building
the Python wheel. A plain `pip install git+https://github.com/Robomous/VisionSet`, or an install
straight from the checkout without the build script, has **no browser app**: the SDK, CLI, REST API
and MCP server work, but `/app/` answers a page saying the app is not bundled, and `visionset server`
logs the same at startup. See the [distribution build guide](../../CONTRIBUTING.md#building-the-distribution).

## Check it

```bash
visionset --version
visionset format list
```

`format list` reads installed entry points, including any third-party formats you have installed.
To see the available training targets, run `visionset target list`.

## Video, and where it is decoded

Video import in the browser uses WebCodecs. VisionSet sends the selected frames and their
provenance to the server, while the original clip stays in the browser. Supported codecs depend
on the browser and platform. See [ingest](ingest.md#in-the-browser).

The CLI, MCP and REST can also ingest a clip on the server, decoding with an FFmpeg 6.1 or newer
that you install yourself. VisionSet never bundles or installs it, and the browser import needs
none of it. See [server-side video ingest](ingest.md#server-side-video-ingest).

## Running a model on this machine

For a `local` inference connection, install the `local-inference` extra in the same environment
as VisionSet. For example, to install the published release with local inference in an active Python
environment:

```bash
python -m pip install 'visionset[local-inference]'
```

This installs the inference runtime, including PyTorch and Transformers. It is not supported on macOS
Intel (x86_64), where PyTorch has no wheel; use an HTTP connection there. Use
`visionset inference download CONNECTION` to fetch the weights for a configured connection. Weights go to
the standard Hugging Face cache of the user running VisionSet (`HF_HUB_CACHE`, `HF_HOME`, or
`~/.cache/huggingface`), never into the workspace, so every workspace on the machine shares one copy
and a second workspace pinned to the same model sets up without downloading it again. See
[inference](inference.md) for model configuration, browser inference, and HTTP connections.

Without the extra, everything outside suggesting, pre-labeling and downloading weights still works,
including labeling by hand; see [what the extra gates](inference.md#running-a-model-here-needs-the-local-inference-extra),
which also gives its approximate size and the Docker override files for NVIDIA and CPU hosts.
Only the download needs the network: once the weights are in the cache, loads read it and do not
reach the hub, and a connection can be set up offline from a complete snapshot already cached
([fetching weights](inference.md#fetching-weights)). A copied or restored workspace carries its
connections' pinned model and revision, not the weights: on another machine, set each one up again. Models behind an access
gate, such as SAM 3, also need an `HF_TOKEN` ([details](inference.md#fetching-weights)).

## Recording runs on MLflow

Tracking is optional and off by default. To use it, install the `mlflow` extra in the same
environment as VisionSet, then turn it on; the base install never imports the client:

```bash
python -m pip install 'visionset[mlflow]'
```

The extra requires `mlflow-skinny` 3.18.0 or newer. See [experiment tracking](tracking.md) for
turning it on, the supported setups and what is sent.

## Optional extras, for checking exports

Contributors can use the `yolo`, `coco` and `mot` dependency groups to check exports with
Ultralytics 8.4.220, pycocotools 2.0.11 and motmetrics 1.4.0. This is the `format-smoke` CI job and
a set of pytest files, not a `visionset` command. See
[reproducing the evidence](examples.md#reproduce-the-independent-consumer-evidence) for the
commands and what each reader checks.

## Where your data goes

Create a workspace, then start the server from that directory:

```bash
visionset init ~/datasets/road-signs
cd ~/datasets/road-signs
visionset server
```

Open `http://127.0.0.1:8000/app`. The workspace holds `visionset.db` for metadata and `blobs/` for
content-addressed media. VisionSet creates additional directories for uploads and exports as
needed; model weights are kept outside it, in your Hugging Face cache. See [workspaces](workspaces.md) for the full layout and how VisionSet resolves
`--workspace`, `VISIONSET_WORKSPACE`, and the working directory.

## Upgrading

Stop the server, then upgrade with `python -m pip install --upgrade visionset`. The first
time a newer VisionSet opens a workspace written by an older one, it checks on a temporary copy
that the workspace can be upgraded, backs it up into
`backups/pre-migration-v<old>-to-v<new>-<time>-<suffix>/`, and then migrates it in place; the older
VisionSet can no longer open the migrated workspace, but it can open that backup once restored.
Workspaces written by 0.0.1b1 to 0.0.1b5 are tested to upgrade.

To keep a copy on another disk as well, run `visionset workspace backup DEST` after installing the
new version and before anything opens the workspace: `workspace backup` does not open or migrate
it, and builds before this command existed do not have it. Rolling an upgrade back, and what to do
when the new version refuses a workspace, are in [Recovering a workspace](recovery.md#upgrading).

## Next

- [Create your first dataset](tutorial.md).
- [Use the command line](cli.md).
- [Configure an MCP client](mcp.md).
