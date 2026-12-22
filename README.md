<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Robomous/VisionSet/main/docs/src/assets/visionset-logo-white.svg">
  <img src="https://raw.githubusercontent.com/Robomous/VisionSet/main/docs/src/assets/visionset-logo.svg" alt="VisionSet" width="360">
</picture>

# VisionSet: AI-assisted image annotation and reproducible computer vision datasets

[![CI](https://img.shields.io/github/actions/workflow/status/Robomous/VisionSet/ci.yml?branch=main&logo=github&label=CI)](https://github.com/Robomous/VisionSet/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/visionset.svg?logo=pypi&logoColor=white)](https://pypi.org/project/visionset/)
[![Python versions](https://img.shields.io/badge/python-3.11_%7C_3.12_%7C_3.13_%7C_3.14_%7C_3.15-3776AB.svg?logo=python&logoColor=white)](https://pypi.org/project/visionset/)
[![Downloads](https://img.shields.io/pypi/dm/visionset.svg)](https://pypistats.org/packages/visionset)
[![License](https://img.shields.io/pypi/l/visionset.svg)](https://github.com/Robomous/VisionSet/blob/main/LICENSE)

[Website](https://www.visionset.org/) · [Quick start](#quick-start) · [Formats](#supported-dataset-formats) · [AI agents](#use-visionset-from-your-coding-agent) · [Documentation](https://github.com/Robomous/VisionSet/blob/main/docs/content/README.md) · [Tutorial](https://github.com/Robomous/VisionSet/blob/main/docs/content/tutorial.md) · [PyPI](https://pypi.org/project/visionset/)

</div>

VisionSet is an open-source image annotation tool and dataset manager for computer vision. It runs
on your own computer, and you don't need a cloud account. A model can draw the first labels for you
to correct in the browser. When the dataset is ready, you publish a fixed version and export it for
your training framework. VisionSet does not train models itself.

VisionSet 0.2.0 exports to 26 dataset formats, including COCO, Pascal VOC, CVAT, TFRecord, KITTI for
3D boxes, and YOLO (v3 to v10, 11, 12 and 26). See the [full list](#supported-dataset-formats).

VisionSet is built by [Robomous](https://robomous.ai) and installs as a single `pip` package.

## Demo

In this one-minute video, an AI agent takes raw street footage through VisionSet 0.2.0. A model
pre-labels the frames, the labels are corrected with click suggestions, and the dataset is published
as a release. The video exports for YOLO26. The same release can also be exported to COCO, Pascal
VOC and any other format that supports its labels.

[![Play the VisionSet 0.2.0 quick demo on YouTube](https://raw.githubusercontent.com/Robomous/VisionSet/6c35d0f78f2ca8bf8ebb3a0b23f425f83e027951/docs/public/screenshots/demo-video-0.2.0.jpg)](https://youtu.be/NkKd8r91XZo)

**[▶ Watch the demo on YouTube](https://youtu.be/NkKd8r91XZo)**

## Why VisionSet

- Models can propose labels for you to review. Grounding DINO finds objects from your class names
  and draws boxes across a whole batch. With SAM 2 you click an object in the browser and get a box
  or a polygon.
- Your images stay on your disk. A workspace is a folder with a SQLite database and your media.
  Models can run locally too, on [supported platforms](https://github.com/Robomous/VisionSet/blob/main/docs/content/install.md#running-a-model-on-this-machine),
  and their weights are downloaded only when you ask for them.
- You can start from raw images or from a dataset that is already labeled, then correct, curate and
  export it in VisionSet. Labeled datasets are imported from the command line, Python or an AI agent.
- A published release never changes. Its contents are hashed, its train/validation/test split comes
  from a seed, and you can check months later that nothing was altered.
- Dataset formats don't all store the same things. Before writing any files, VisionSet can tell you
  which labels the format you picked would drop or simplify.
- You can automate the work from Python, the command line or a REST API. AI agents can use VisionSet
  through MCP or the [coding-agent plugins](#use-visionset-from-your-coding-agent).

## Quick start

```bash
uv tool install visionset                # or: python -m pip install visionset

visionset init ~/datasets/road-signs     # create a workspace
cd ~/datasets/road-signs
visionset server                         # API at http://127.0.0.1:8000, app at /app
```

Open <http://127.0.0.1:8000/app> and follow the [tutorial](https://github.com/Robomous/VisionSet/blob/main/docs/content/tutorial.md), which starts
with a folder of images and ends with an exported dataset. It uses YOLO as its example.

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
| **Auto-labeling** | [Batch pre-labeling](https://github.com/Robomous/VisionSet/blob/main/docs/content/inference.md) of unlabeled images for human review, and interactive click suggestions in the browser and REST API, from a local or HTTP model connection. Accepted suggestions record which model made them. |
| **Data labeling** | Boxes, oriented boxes, polygons, polylines, masks, keypoints and class tags on images and video frames; 3D cuboids and paths on point clouds. See [geometries](https://github.com/Robomous/VisionSet/blob/main/docs/content/annotations.md). |
| **Ingest** | Folders of images, PCD and PLY scans, and video frames imported in the browser or decoded with an installed FFmpeg. Identical media is stored once. |
| **Import labels** | Import an existing labeled dataset from the CLI, Python or MCP, and review its labels before adding them to your dataset. See [supported formats](https://github.com/Robomous/VisionSet/blob/main/docs/content/import.md#formats). |
| **Dataset versioning** | Publish immutable releases with seeded train/validation/test splits. Duplicate files stay in one split, and video frames can be grouped by sequence. See [releases](https://github.com/Robomous/VisionSet/blob/main/docs/content/releases.md). |
| **Pre-process** | Resize images and create augmented training variants with a [recipe](https://github.com/Robomous/VisionSet/blob/main/docs/content/preprocessing.md). |
| **Export** | Write a release in any of 26 [dataset formats](#supported-dataset-formats), or pick the model you plan to train and let VisionSet choose the format. See [export targets](https://github.com/Robomous/VisionSet/blob/main/docs/content/releases.md#export-targets). |

## Supported dataset formats

VisionSet 0.2.0 has 26 export formats, listed here by task. YOLO counts as three of them because
YOLO versions use different file layouts, and YOLO OBB is a fourth.

| Computer vision task | Export formats |
| --- | --- |
| Object detection | COCO, YOLO, Pascal VOC, CVAT, LabelMe, Create ML, Open Images, TFRecord |
| Oriented object detection | YOLO OBB, DOTA, CVAT |
| Segmentation | COCO, COCO panoptic, YOLO, CVAT, LabelMe, PNG masks |
| Keypoints and pose | COCO, YOLO |
| Image classification | Class folders, CSV, YOLO, CVAT |
| Object tracking | MOTChallenge, CVAT video, OpenLane 2D (lanes) |
| Lane detection | TuSimple, CULane, CurveLanes, BDD100K, OpenLane 2D |
| 3D object detection | KITTI |
| Depth | TIFF depth maps, KITTI depth |

For object detection, YOLO exports cover YOLOv3 to YOLOv10, YOLO11, YOLO12 and YOLO26. Segmentation
is available for v5, v8, v9, 11, 12 and 26, classification for v5, v8, 11, 12 and 26, and pose and
oriented boxes for v8, 11, 12 and 26. Run `visionset format list` to see the formats in your
installation and `visionset target list` to see the models you can export for.

Most of these formats can be imported too, and so can nuScenes. The [import guide](https://github.com/Robomous/VisionSet/blob/main/docs/content/import.md#formats)
says what each one reads. TuSimple, CULane, CurveLanes and BDD100K lanes are export only.

## Browser, CLI, REST API, MCP and Python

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
