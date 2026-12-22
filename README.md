<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Robomous/VisionSet/main/docs/src/assets/visionset-logo-white.svg">
  <img src="https://raw.githubusercontent.com/Robomous/VisionSet/main/docs/src/assets/visionset-logo.svg" alt="VisionSet" width="360">
</picture>

### AI-assisted image annotation and reproducible computer vision datasets.

[![CI](https://img.shields.io/github/actions/workflow/status/Robomous/VisionSet/ci.yml?branch=main&logo=github&label=CI)](https://github.com/Robomous/VisionSet/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/visionset.svg?logo=pypi&logoColor=white)](https://pypi.org/project/visionset/)
[![Python versions](https://img.shields.io/badge/python-3.11_%7C_3.12_%7C_3.13_%7C_3.14_%7C_3.15-3776AB.svg?logo=python&logoColor=white)](https://pypi.org/project/visionset/)
[![Downloads](https://img.shields.io/pypi/dm/visionset.svg)](https://pypistats.org/packages/visionset)
[![License](https://img.shields.io/pypi/l/visionset.svg)](https://github.com/Robomous/VisionSet/blob/main/LICENSE)

[Website](https://www.visionset.org/) · [Quick start](#quick-start) · [AI agents](#use-visionset-from-your-coding-agent) · [Documentation](https://github.com/Robomous/VisionSet/blob/main/docs/content/README.md) · [Tutorial](https://github.com/Robomous/VisionSet/blob/main/docs/content/tutorial.md) · [PyPI](https://pypi.org/project/visionset/)

</div>

VisionSet is an open-source, local-first toolkit for building training datasets for computer
vision. Automatically label images with AI models, review and refine annotations, publish versioned
datasets, and export to formats such as YOLO and COCO. Run the workflow on your own machine without
requiring a cloud account.

VisionSet is built by [Robomous](https://robomous.ai) and ships as a single `pip` package.

## Demo

A 1-minute demo of the 0.2.0 release, in which an AI agent drives the workflow:

**raw street footage → auto-labeling → click-assisted review → versioned release → export for
YOLO26 training**

[![Play the VisionSet 0.2.0 quick demo on YouTube](https://raw.githubusercontent.com/Robomous/VisionSet/6c35d0f78f2ca8bf8ebb3a0b23f425f83e027951/docs/public/screenshots/demo-video-0.2.0.jpg)](https://youtu.be/NkKd8r91XZo)

**[▶ Watch the demo on YouTube](https://youtu.be/NkKd8r91XZo)**

## Why VisionSet

1. **Label images with AI assistance.** Pre-label a whole batch or ask for suggestions while you
   annotate, using supported models such as Grounding DINO (boxes from your class prompts) and
   SAM 2 (boxes or polygons from your clicks). Pre-labels are proposals for you to review.
2. **Keep your data local.** A workspace is a directory on your machine: SQLite for metadata and a
   folder for the media. Local inference needs no cloud account; model weights are downloaded only
   when you ask, and [not every platform can run a local model](https://github.com/Robomous/VisionSet/blob/main/docs/content/install.md#running-a-model-on-this-machine).
3. **Prepare complete training datasets.** Import media, annotate, review, curate and export in one
   workflow.
4. **Build reproducible datasets.** Releases are immutable and hash-verified, every label records
   the schema version it was validated against, and seeded splits are deterministic.
5. **Export without silent information loss.** A compatibility report lists the annotations or
   assets a format would drop before any file is written.
6. **Automate with Python and AI agents.** A Python SDK, CLI, REST API, MCP server and
   [coding-agent plugins](#use-visionset-from-your-coding-agent).

## Quick start

```bash
uv tool install visionset                # or: python -m pip install visionset

visionset init ~/datasets/road-signs     # create a workspace
cd ~/datasets/road-signs
visionset server                         # API at http://127.0.0.1:8000, app at /app
```

Open <http://127.0.0.1:8000/app> and follow the [tutorial](https://github.com/Robomous/VisionSet/blob/main/docs/content/tutorial.md), which goes
from source images to a YOLO export.

The documentation follows `main`, which may be ahead of the published release; the
[installation guide](https://github.com/Robomous/VisionSet/blob/main/docs/content/install.md) shows how to build a wheel from the current
checkout. The install includes the local inference runtime wherever a supported stack
exists (no weights are downloaded until you ask); the 0.1.0 release needs
`python -m pip install "visionset[local-inference]"` to add it. See
[running a model on this machine](https://github.com/Robomous/VisionSet/blob/main/docs/content/install.md#running-a-model-on-this-machine).

## Use VisionSet from your coding agent

The [agent plugin](https://github.com/Robomous/VisionSet/blob/main/agent-plugins/README.md) gives Claude Code, Codex CLI and Gemini CLI the
VisionSet MCP server and a set of workflow skills. Run `visionset init` first.

| Agent | Install |
| --- | --- |
| Claude Code | `claude plugin marketplace add Robomous/VisionSet`<br>`claude plugin install visionset@visionset` |
| Codex CLI | `codex plugin marketplace add Robomous/VisionSet`<br>`codex plugin add visionset@visionset` |
| Gemini CLI | `gemini extensions install https://github.com/Robomous/VisionSet --ref v<version>` |

For example, to go from raw images to labels awaiting your review, ask:

> Use VisionSet to start a YOLO detection dataset from the raw images in `/path/to/images`. Label
> cars, trucks and pedestrians. Pre-label the batch with Grounding DINO, then stop so I can review.
> Do not confirm, promote or release anything.

The agent creates the project and class schema, ingests the images, approves the batch, sets up a
model connection (asking before it downloads weights) and runs pre-labeling. You then correct and
accept the labels in the browser (`visionset server`, then `/app`). After that, ask it to finish
the batch, publish a release, check the export for losses and write the YOLO files.

Human review is what the workflow skills ask of the agent, not a lock: MCP also has tools that
confirm pre-labels and publish releases, so say where it should stop. Platform support varies; see
the [plugin guide](https://github.com/Robomous/VisionSet/blob/main/agent-plugins/README.md) and the [support matrix](https://github.com/Robomous/VisionSet/blob/main/docs/content/support-matrix.md).

## Features

| | |
| --- | --- |
| **AI-assisted labeling** | [Batch pre-labeling](https://github.com/Robomous/VisionSet/blob/main/docs/content/inference.md) of unlabeled images for human review, and interactive click suggestions in the browser and REST API, from a local or HTTP model connection. Accepted suggestions record which model made them. |
| **Annotate** | Boxes, oriented boxes, polygons, polylines, masks, keypoints and class tags on images and video frames; 3D cuboids and paths on point clouds. See [geometries](https://github.com/Robomous/VisionSet/blob/main/docs/content/annotations.md). |
| **Ingest** | Folders of images, PCD and PLY scans, and video frames imported in the browser or decoded with an installed FFmpeg. Identical media is stored once. |
| **Import labels** | Bring in an existing dataset as an approved batch with provenance, ready to review. See [supported formats](https://github.com/Robomous/VisionSet/blob/main/docs/content/import.md#formats). |
| **Version and split** | Publish immutable releases with seeded train/validation/test splits that keep identical assets together. See [releases](https://github.com/Robomous/VisionSet/blob/main/docs/content/releases.md). |
| **Pre-process** | Resize images and create augmented training variants with a [recipe](https://github.com/Robomous/VisionSet/blob/main/docs/content/preprocessing.md). |
| **Export** | COCO, YOLO, Pascal VOC, CVAT, KITTI and more, or a [training target](https://github.com/Robomous/VisionSet/blob/main/docs/content/releases.md#export-targets) such as YOLO11. |

## Use it your way

| Surface | Start with |
| --- | --- |
| **Browser app** | `visionset server`, then open `/app` |
| **CLI** | `visionset --help` and the [CLI reference](https://github.com/Robomous/VisionSet/blob/main/docs/content/cli.md) |
| **REST API** | The same `visionset server`; see the [API guide](https://github.com/Robomous/VisionSet/blob/main/docs/content/api.md) |
| **MCP** | `visionset mcp`; see the [MCP setup guide](https://github.com/Robomous/VisionSet/blob/main/docs/content/mcp.md) |
| **Python SDK** | [`examples/sdk_end_to_end.py`](https://github.com/Robomous/VisionSet/blob/main/examples/sdk_end_to_end.py) and the [examples guide](https://github.com/Robomous/VisionSet/blob/main/docs/content/examples.md) |

What each surface can and cannot do is in the [surface comparison](https://github.com/Robomous/VisionSet/blob/main/docs/content/surfaces.md).

### A full cycle from the terminal

```bash
visionset project create road-signs
visionset schema apply schema.json --project road-signs
BATCH=$(visionset ingest ./incoming --project road-signs)
visionset batch approve "$BATCH" --jobs-of 100 --start
# …label in the app, then…
visionset batch finish "$BATCH" --promote
visionset release publish --tag v1.0 --project road-signs --split 0.7,0.15,0.15
visionset export --project road-signs --release v1.0 --target yolo11 --check
visionset export --project road-signs --release v1.0 --target yolo11 --out ../road-signs-yolo --allow-lossy
```

`--check` reports what the export would lose. Pass `--allow-lossy` only after reading that report.

### Connect an MCP client

```json
{ "mcpServers": { "visionset": {
    "command": "visionset", "args": ["mcp"],
    "env": { "VISIONSET_WORKSPACE": "/path/to/workspace" } } } }
```

See the [tool reference](https://github.com/Robomous/VisionSet/blob/main/docs/content/mcp-tools.md) and the
[end-to-end walkthrough](https://github.com/Robomous/VisionSet/blob/main/docs/content/mcp-walkthrough.md).

## Project status

VisionSet is in the 0.x series and does not yet promise stable compatibility. Bounding-box
detection, instance segmentation, keypoints and pose, classification and video tracking are rated
Stable on Linux and Chromium; other tasks and platforms are Conditional or unverified. The
[support matrix](https://github.com/Robomous/VisionSet/blob/main/docs/content/support-matrix.md) rates every task, surface and platform with the
evidence behind it, and [limitations](https://github.com/Robomous/VisionSet/blob/main/docs/content/limitations.md) lists what is not supported.
VisionSet prepares data for training; it does not train models.

## Documentation

- [Installation](https://github.com/Robomous/VisionSet/blob/main/docs/content/install.md) and [tutorial](https://github.com/Robomous/VisionSet/blob/main/docs/content/tutorial.md)
- [Documentation index](https://github.com/Robomous/VisionSet/blob/main/docs/content/README.md), one page per subsystem
- [Architecture](https://github.com/Robomous/VisionSet/blob/main/docs/content/architecture/README.md)
- [Changelog](https://github.com/Robomous/VisionSet/blob/main/CHANGELOG.md)

## Contributing

Contributions are welcome. To set up a development environment:

```bash
uv sync         # Python environment and dev tools
pnpm install    # frontend workspace
```

Or run the whole stack in containers with `docker compose -f docker/compose.yaml up` and open
<http://localhost:8080>. [CONTRIBUTING.md](https://github.com/Robomous/VisionSet/blob/main/CONTRIBUTING.md) covers the checks, the dependency
policy, commits and pull requests.

Report a bug or a workflow gap through the
[issue forms](https://github.com/Robomous/VisionSet/issues/new/choose); see
[reporting](https://github.com/Robomous/VisionSet/blob/main/docs/content/reporting.md) for what to include. Report a suspected vulnerability
privately, as described in [SECURITY.md](https://github.com/Robomous/VisionSet/blob/main/SECURITY.md).

## License

Apache-2.0, copyright [Robomous](https://robomous.ai). See [LICENSE](https://github.com/Robomous/VisionSet/blob/main/LICENSE) and
[THIRD-PARTY-NOTICES.md](https://github.com/Robomous/VisionSet/blob/main/THIRD-PARTY-NOTICES.md) for the notices of the bundled browser app.

---

<p align="center">
  Built and maintained by <a href="https://robomous.ai">Robomous</a>.<br>
  <a href="https://robomous.ai"><img src="https://cdn.robomous.ai/public-images/robomous-banner.svg" alt="Robomous.ai" width="120"></a>
</p>
