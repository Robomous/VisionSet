# Prompt examples: from a video to a YOLO dataset

Three prompts for a coding agent with the [VisionSet plugin](../../agent-plugins/README.md) or the
[MCP server](mcp.md), each taking a video to a YOLO dataset. They differ only in which part of
the clip is sampled and how. Replace the paths, class names and numbers with your own.

A video is decoded on the machine that runs VisionSet by the FFmpeg installed there (see
[server-side video ingest](ingest.md#server-side-video-ingest)). The agent's `ingest` tool and the
CLI take the same sampling options:

| Sampling | CLI | MCP `ingest` argument |
| --- | --- | --- |
| Frames per second | `--fps 2` | `fps` |
| A window of the clip | `--start-seconds 30 --end-seconds 60` | `start_seconds`, `end_seconds` |
| Several clips of one video | `--range 10:25 --range 80:95` | `ranges` |
| An exact number of frames | `--count 200`, or `--range 10:25@40` | `sample_count`, or a count in each range |
| Smaller stored frames | `--scale 50` | `scale` |

Every frame keeps its position and timestamp in the video, which is what makes the split in
scenario 3 possible.

## Before you start

Run `visionset init` once so a workspace exists, and set up an inference connection to a
text-capable model if the agent should pre-label (see [model-assisted labeling](inference.md)).
Pre-labels are model output: the prompts below stop for your review before anything is released.

## Scenario 1: the full video at a chosen frame rate

Use it when the whole clip matters and neighbouring frames are close to duplicates, so a low rate
is enough.

> Use VisionSet to build a YOLO dataset from `/data/videos/street.mp4`. Create a new project
> `street-traffic` with the bbox classes car, motorcycle, truck, bus and pedestrian. Ingest the
> whole video at 2 frames per second, then pre-label every frame with a text-detection model.
> Stop there and tell me how many frames and boxes you got, and start the web app so I can review
> them. When I confirm, complete the batch, publish release `v1` split 70/15/15, and export it for
> YOLO11 into `/data/exports/street-yolo11`.

The CLI equivalent of the ingest step:

```bash
visionset ingest /data/videos/street.mp4 --project street-traffic --fps 2 --start
```

A 48-second clip at 2 fps becomes 96 frames. A random split can put near-identical consecutive
frames in different folds, so validation scores look better than they are. Scenario 3 avoids that.

## Scenario 2: only some clips of the video

Use it when most of the video is empty road, or you want to label specific events. Give the agent
the time ranges in seconds.

> Use VisionSet to build a YOLO dataset from `/data/videos/street.mp4`, using only the stretches
> 12 to 25 seconds and 80 to 95 seconds. Sample 3 frames per second inside those stretches and
> nothing outside them. Create a new project `street-events` with the bbox classes car, truck, bus
> and pedestrian, ingest the clips as one batch, and pre-label them. Stop and let me review the
> boxes in the web app. Afterwards publish release `v1` and export it for YOLO11.

The CLI equivalent of the ingest step:

```bash
visionset ingest /data/videos/street.mp4 --project street-events \
  --fps 3 --range 12:25 --range 80:95 --start
```

For one stretch, `--start-seconds 12 --end-seconds 25` does the same.

## Scenario 3: an exact number of frames, split without leakage

Use it when you want a fixed labeling budget, and honest validation numbers from a single video.

> Use VisionSet to build a YOLO dataset from `/data/videos/street.mp4`. Create a new project
> `street-budget` with the bbox classes car, motorcycle, truck, bus and pedestrian. Ingest exactly
> 200 frames spread evenly over the whole video, scaled to 50 percent, and pre-label them. Stop and
> let me review in the web app. When I confirm, publish release `v1` split 70/15/15 grouped by
> sequence with a block size of 8, so neighbouring frames stay in one fold, and read me the split
> report before exporting for YOLO11.

The CLI equivalent:

```bash
visionset ingest /data/videos/street.mp4 --project street-budget --count 200 --scale 50 --start
visionset release publish --tag v1 --project street-budget \
  --split 0.7,0.15,0.15 --group-by sequence --block-size 8
```

`--group-by sequence` needs `--block-size`; without it the release is refused. The split report
lists the blocks per fold, the block boundaries that fall between folds, and any class missing from
a fold. On a short clip a rare class can be missing from validation or test, so read it before you
train. Choose the block size so one block covers a few seconds of video at your frame rate.

## What the agent does in each scenario

The plugin's skills run the same steps each time, so the prompt does not need to name tools:

1. `ingest`: create the project and schema, and ingest the video with the sampling you described.
2. `annotate`: approve and start the batch, pre-label, and stop for your review.
3. `release`: confirm the pre-labeled jobs, finish the batch with promotion, and publish the split.
4. `export`: write the release as YOLO. Per-box confidence and provenance have no YOLO field, so the
   export names the loss and needs your consent (`--allow-lossy` on the CLI). Say in the prompt that
   the loss is acceptable if you want the agent to proceed without asking.

The `yolo11` and `yolo26` targets read the same Ultralytics format, so one export serves both.

## Tips for writing the prompt

- Name the classes and their shape (bbox) in the prompt; the agent creates the schema from them.
- Say where to stop. An agent that is not told to stop after pre-labeling will carry on and release
  labels nobody has reviewed.
- Give times in seconds of the clip, and say whether they are ranges or a single window.
- Ask for the counts after each step. They are the cheapest check that the sampling did what you meant.
- For the full tool list, see the [tool reference](mcp-tools.md) and the
  [MCP walkthrough](mcp-walkthrough.md).
